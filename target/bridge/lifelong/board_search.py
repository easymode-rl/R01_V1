"""Native Role 12 election using only scalar outcomes from complete simulations."""
import ctypes as ct
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context
import os
import sys
from time import perf_counter

from plant import HERE, read, put

from runtime import Native, install_guard
install_guard()

U,I,W = ct.c_uint8,ct.c_int,ct.c_uint16
DLL = ct.CDLL(str(HERE/"board.dll"))
SIZE = 6*17
STEPS = (-1,1,-2,2,-4,4)

def evaluator(task,arm):
    rows = read(HERE/("outcome-cache.json" if task<0 else "local-cache.json"))
    unique = sorted({r[0] for r in rows})
    assert len(unique)<=16 and len(rows)==128
    pins = (W*128)(*(r[0] for r in rows))
    tags = (U*128)(*(unique.index(r[0]) for r in rows))
    gradebook = (W*(128*64))(*[v for r in rows for v in r[1]])
    frozen = [x for row in read(HERE/"frozen-shelves.json") for x in row] if task<0 else [0]*732
    args = (pins,tags,gradebook,(I*732)(*frozen),task)
    slots = list(range(SIZE))
    count = 84
    buf = (I*count)()
    def scan(key,replay,edits):
        packed = (W*count)(*edits)
        DLL.scan((I*len(key))(*key),*args,int(replay),packed,count,buf)
        return list(buf)
    return slots,count,17,scan,lambda k,r:DLL.grade((I*len(k))(*k),*args,int(r))

def init(task,arm):
    global actor, search_data
    actor = Native()
    search_data = evaluator(task,arm)

def edit(key,token,stride):
    index,step = divmod(token,6)
    limit = 64 if index%stride==stride-1 else 8
    out = key[:]
    out[index] = min(limit,max(-limit,out[index]+STEPS[step]))
    return out

def stream(payload):
    task,arm,seed,deadline,expected = payload
    slots,count,stride,scan,grade = search_data
    actor.start(seed)
    old = read(HERE/"old-top.json") if task<0 else None
    generation = 0
    def starter():
        nonlocal generation
        generation += 1
        if task<0:
            weights = old[:]
            if generation>1:
                # Random block proposals on the new sensor columns bypass
                # single-coordinate plateaus without assigning a shelf label.
                for j in (r*stride+i for r in range(6) for i in (8,9)):
                    weights[j] = actor.draw()%17-8
            return weights
        weights = [0]*len(slots)
        for j in slots:
            threshold = j%stride==stride-1
            weights[j] = actor.draw()%(9 if threshold else 5)-(4 if threshold else 2)
        return weights
    candidate = best = starter()
    replay = expected is not None
    value = best_score = grade(candidate,replay)
    trace = []
    while len(trace)<len(expected["trace"]) if replay else perf_counter()<deadline:
        origin = actor.draw()%(len(slots)*6) if count<len(slots)*6 else 0
        edits = [(origin+i)%(len(slots)*6) for i in range(count)]
        values = scan(candidate,replay,edits)
        winner,high,elections = -1,value,bytearray()
        for slot in actor.slots(len(edits)):
            score = values[slot]
            take = actor.higher(score,high)
            elections.extend(score.to_bytes(2,"little")+slot.to_bytes(2,"little")+bytes([take]))
            if take:
                winner,high = slot,score
        new = edit(candidate,edits[winner],stride) if winner>=0 else candidate
        if actor.higher(high,best_score):
            best,best_score = new,high
        route = actor.route(actor.higher(high,value))
        trace.append([sha256(elections).hexdigest()[:24],value,winner,high,list(route)])
        if route[0]>=4:
            candidate = starter()
            value = grade(candidate,replay)
            if actor.higher(value,best_score):
                best,best_score = candidate,value
        else:
            candidate,value = new,high
    result = dict(seed=seed,weights=best,score=best_score,trace=trace,pid=os.getpid())
    if replay:
        assert {k:v for k,v in result.items() if k!="pid"} == {k:v for k,v in expected.items() if k!="pid"}
    return result

def coordinate(task,arm,start,replay):
    folder = HERE/arm
    path = folder/"training.json"
    stored = read(path) if replay else None
    ctl = Native()
    ctl.start(int(os.environ["R01_SEED"])+task)
    seeds = [ctl.draw() for _ in range(8)]
    deadline = start+(2.47 if task>=0 else 14.45)
    expect = stored["streams"] if replay else [None]*8
    with ProcessPoolExecutor(8,mp_context=get_context("spawn"),initializer=init,initargs=(task,arm)) as pool:
        results = list(pool.map(stream,[(task,arm,seed,deadline,ref) for seed,ref in zip(seeds,expect)]))
    best = -1
    votes = []
    for index,row in enumerate(results):
        score = row["score"]
        take = ctl.higher(score+1,best+1)
        votes.append([score,best,take])
        if take:
            best,winner = score,index
    finals = dict(streams=results,votes=votes,winner=winner,score=best,weights=results[winner]["weights"])
    if replay:
        assert all(finals[k]==stored[k] for k in ("votes","winner","score","weights"))
        put(folder/"replay.json",dict(streams=len(results),sweeps=sum(len(r["trace"]) for r in results),
                                     coordinator_votes=len(votes)))
    else:
        put(path,finals)
    print(arm,"replay" if replay else "train",best,
          sum(len(r["trace"]) for r in results),len({r["pid"] for r in results}),flush=True)

if __name__=="__main__":
    assert sys.stdin.buffer.readline()==b"go\n"
    coordinate(int(sys.argv[1]),sys.argv[2],float(sys.argv[3]),"--replay" in sys.argv)
