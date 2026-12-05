"""Native Role 12 election using only scalar outcomes from complete simulations."""
import ctypes as ct
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context
import os
import sys
from time import perf_counter

from plant import HERE, NAMES, RESET, LIMIT, read, put, sense, transition

from runtime import Native, install_guard
install_guard()

U,I,W = ct.c_uint8,ct.c_int,ct.c_uint16
DLL = ct.CDLL(str(HERE/"skill.dll"))
SIZES = {"A":(2,2,4,4),"B":(6,6,6,6)}
STEPS = (-1,1,-2,2,-4,4)

def world(task):
    sensors = [(sense(task,s,x)) for s in range(LIMIT[task]) for x in range(4)]
    rows = []
    for s in range(LIMIT[task]):
        for x in range(4):
            for action in range(4):
                dest,goal,crash = transition(task,s,x,action)
                rows.append(dest|int(crash)<<7|goal<<8)
    return (U*len(sensors))(*sensors),(W*len(rows))(*rows)

def evaluator(task,arm):
    words = read(HERE/"lessons"/f"{NAMES[task]}-public.json")
    tapes = (U*1024)(*[x for w in words for x in w])
    sensors,rows = world(task)
    args = (int(arm=="B"),task,RESET[task],tapes,sensors,rows)
    slots = [row*7+j for row,n in enumerate(SIZES[arm]) for j in (*range(n),6)]
    edits = [slot*6+step for slot in slots for step in range(6)]
    packed = (U*len(edits))(*edits)
    buf = (I*len(edits))()
    def scan(key,replay):
        DLL.scan((I*28)(*key),*args,int(replay),packed,len(edits),buf)
        return list(buf)
    return slots,edits,scan,lambda k,r:DLL.grade((I*28)(*k),*args,int(r))

def init(task,arm):
    global actor, search_data
    actor = Native()
    search_data = evaluator(task,arm)

def edit(key,token):
    index,step = divmod(token,6)
    limit = 64 if index%7==6 else 8
    out = key[:]
    out[index] = min(limit,max(-limit,out[index]+STEPS[step]))
    return out

def stream(payload):
    task,arm,seed,deadline,expected = payload
    slots,edits,scan,grade = search_data
    actor.start(seed)
    def starter():
        weights = [0]*28
        for j in slots:
            weights[j] = actor.draw()%(9 if j%7==6 else 5)-(4 if j%7==6 else 2)
        return weights
    candidate = best = starter()
    replay = expected is not None
    value = best_score = grade(candidate,replay)
    trace = []
    while len(trace)<len(expected["trace"]) if replay else perf_counter()<deadline:
        values = scan(candidate,replay)
        winner,high,elections = -1,value,bytearray()
        for slot in actor.slots(len(edits)):
            score = values[slot]
            take = actor.higher(score,high)
            elections.extend(score.to_bytes(2,"little")+bytes([slot,take]))
            if take:
                winner,high = slot,score
        new = edit(candidate,edits[winner]) if winner>=0 else candidate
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
    folder = HERE/NAMES[task]/arm
    path = folder/"training.json"
    stored = read(path) if replay else None
    ctl = Native()
    ctl.start(int(os.environ["R01_SEED"]))
    seeds = [ctl.draw() for _ in range(8)]
    # Six sequential arms at this internal search limit leave room inside
    # the combined CPU budget even if all eight workers stay saturated.
    deadline = start+float(os.environ["R01_SEARCH_SECONDS"])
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
    print(NAMES[task],arm,"replay" if replay else "train",best,
          sum(len(r["trace"]) for r in results),len({r["pid"] for r in results}),flush=True)

if __name__=="__main__":
    assert sys.stdin.buffer.readline()==b"go\n"
    coordinate(int(sys.argv[1]),sys.argv[2],float(sys.argv[3]),"--replay" in sys.argv)
