"""Isolated entry point for outcome synthesis and verified library operation."""
from contextlib import contextmanager
from hashlib import sha256
import json
from math import isfinite
import os
from pathlib import Path
import shutil
import subprocess
import sys
from time import perf_counter
from types import SimpleNamespace

from runtime import Native, install_guard
from worker_group import Job
from plant import HERE, TARGET, NAMES, cache_outcomes, generate, load_library, put, read, sha

install_guard()
AUDIT=HERE/"audit"
FIXTURES=HERE/"fixtures"


@contextmanager
def training():
    previous=os.environ.get("R01_OUTCOME_PHASE")
    os.environ["R01_OUTCOME_PHASE"]="training"
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop("R01_OUTCOME_PHASE",None)
        else:
            os.environ["R01_OUTCOME_PHASE"]=previous


def phase(script,task,arm,cap,seed,search=None,replay=False):
    job=Job()
    start=perf_counter()
    command=[sys.executable,"-B",str(HERE/script),str(task),arm,str(start)]
    if replay:
        command.append("--replay")
    extra={"R01_SEED":str(seed)}
    if search is not None:
        extra["R01_SEARCH_SECONDS"]=str(search)
    try:
        with training():
            with subprocess.Popen(command,stdin=subprocess.PIPE,env=dict(os.environ,**extra)) as p:
                try:
                    job.assign(SimpleNamespace(sentinel=p._handle))
                    p.communicate(b"go\n",timeout=60 if replay else cap)
                finally:
                    if p.poll() is None:
                        job.cancel()
                        p.wait()
                if p.returncode:
                    raise RuntimeError(f"Synthesis worker exited {p.returncode}")
        result=dict(wall=perf_counter()-start,job=job.status())
        if result["job"]["active"]:
            raise RuntimeError("Synthesis job did not drain")
        return result
    finally:
        job.close()


def vote_reserve(task,seed):
    from outcome_search import evaluator
    actor=Native()
    actor.start(seed)
    with training():
        slots,_,_,grade=evaluator(task,"B")
        votes=[]
        high=-1
        for _ in range(8):
            key=[0]*28
            for j in slots:
                key[j]=actor.draw()%(9 if j%7==6 else 5)-(4 if j%7==6 else 2)
            score=grade(key,False)
            take=bool(actor.higher(score+1,high+1))
            votes.append(dict(key=key,score=score,previous=high,elected=take))
            if take:
                winner,high=key,score
    return dict(weights=winner,score=high,votes=votes)


def get_seed(request):
    seed=request.get("seed",651043)
    if type(seed)!=int or not 1<=seed<2**31-10_000:
        raise ValueError("seed must be a positive 31-bit integer")
    return seed


def outcome(request):
    from skill_verify import evaluate
    world=request.get("world","shield")
    if world not in ("shield","reactor"):
        raise ValueError("world must be shield or reactor")
    seconds=request.get("budget_seconds",10.0)
    if type(seconds) not in (int,float) or not isfinite(seconds) or not 0<seconds<=15:
        raise ValueError("budget_seconds must be greater than zero and at most 15")
    seed=get_seed(request)
    task=NAMES.index(world)
    public=generate(task,32,seed+1)
    put(HERE/"lessons"/f"{world}-public.json",public)
    reserve=vote_reserve(task,seed)
    put(AUDIT/"reserve.json",reserve)
    fallback=dict(status="budget_exhausted",election="startup-role12",proof=None,
                  artifact=dict(world=world,weights=reserve["weights"],cells=4),
                  zero_action_labels=True,training_time_z3_calls=0)
    if seconds<1.5:
        return fallback
    try:
        trained=phase("outcome_search.py",task,"B",seconds,seed,max(.1,seconds-.8))
    except subprocess.TimeoutExpired:
        return fallback
    folder=HERE/world/"B"
    result=read(folder/"training.json")
    if request.get("replay",False):
        replay_job=phase("outcome_search.py",task,"B",seconds,seed,max(.1,seconds-.8),True)
        replay=read(folder/"replay.json")
    else:
        replay_job=replay=None
    shutil.copytree(folder,AUDIT/"workers",dirs_exist_ok=True)
    sealed=generate(task,256,seed+2,public)
    put(AUDIT/"sealed.json",sealed)
    weights=result["weights"]
    cut=[0 if 2<=j%7<6 else v for j,v in enumerate(weights)]
    lib=Native().lib
    final=evaluate(task,weights,lib,sealed)
    ablation=evaluate(task,cut,lib,sealed,ablated=True)
    for row in (final,ablation):
        put(AUDIT/("intact-native.json" if row is final else "cut-native.json"),row.pop("trace"))
    return dict(status="unsat_exact" if final["wins"]==256 and all(
                    proof["verdict"]=="unsat" for proof in final["proof"].values() if isinstance(proof,dict))
                else "unproven", artifact=dict(world=world,weights=weights,cells=4),
                sealed=final,ablation=ablation,replay=replay,replay_job=replay_job,training=trained,
                zero_action_labels=True,training_time_z3_calls=0)


def extended_board(models, request):
    from skill_verify import evaluate
    policy=request.get("policy")
    if not isinstance(policy,dict) or policy.get("world")!="reactor" or policy.get("cells")!=4:
        raise ValueError("Extend requires a four-cell reactor policy from --outcome-learn")
    weights=policy.get("weights")
    if not isinstance(weights,list) or len(weights)!=28 or any(
            type(w)!=int or abs(w)>(64 if i%7==6 else 8) for i,w in enumerate(weights)):
        raise ValueError("Invalid reactor weights")
    slot=request.get("slot",2)
    if type(slot)!=int or slot not in range(8):
        raise ValueError("slot must be in 0..7")
    # The initial library is the exact 64-skill #0649 board before the reactor.
    models=list(models)
    models[TARGET]=read(FIXTURES/"original-slot.json")
    lib=Native().lib
    proof=evaluate(0,weights,lib,generate(0,256,650))
    if proof["wins"]!=256 or any(v["verdict"]!="unsat" for v in proof["proof"].values() if isinstance(v,dict)):
        raise ValueError("Reactor policy failed independent admission verification")
    address=56+slot
    model=dict(task="reactor",source="outcome-learn",weights=weights,cells=4,projection=[8,10],
               kind="coupled",inputs=2,action_shift=2,action_bits=1,address=address,shelf=7,slot=slot)
    models[address]=model
    source=read(FIXTURES/"old-board.json")
    put(HERE/"old-top.json",source[0])
    cache_outcomes(models,read(FIXTURES/"public.json"))
    seed=get_seed(request)
    timing1=phase("board_search.py",7,"shelf-7",3,seed)
    new_shelf=read(HERE/"shelf-7/training.json")["weights"]
    shelves=[*source[1:8],new_shelf]
    put(HERE/"frozen-shelves.json",shelves)
    timing2=phase("board_search.py",-1,"top",15,seed)
    replays={}
    if request.get("replay",False):
        for task,name,cap in ((7,"shelf-7",3),(-1,"top",15)):
            replay=phase("board_search.py",task,name,cap,seed,replay=True)
            replays[name]=dict(replay,**read(HERE/name/"replay.json"))
    for name in ("top","shelf-7"):
        shutil.copytree(HERE/name,AUDIT/name,dirs_exist_ok=True)
    return models,[read(HERE/"top/training.json")["weights"],*shelves],address,dict(
        shelf=timing1,top=timing2,replay=replays)


def fingerprint(payload):
    return sha256(json.dumps(payload,separators=(",",":"),sort_keys=True).encode()).hexdigest()


def frozen(models,board):
    orig=read(FIXTURES/"old-board.json")
    manifest=read(FIXTURES/"library/manifest.json")
    for i in range(56):
        name=f"address-{i:02}.json"
        assert models[i]==read(FIXTURES/"library"/name) and sha(FIXTURES/"library"/name)==manifest[name]
    if board[1:8]!=orig[1:8]:
        raise ValueError("Protected shelf routers differ")
    return dict(skills=56,routers=7,skill_hashes=[manifest[f"address-{i:02}.json"] for i in range(56)],
                router_hashes=list(map(fingerprint,board[1:8])))


def load_candidate(path, original):
    candidate=read(path)
    board,models=candidate["board"],candidate["models"]
    if not isinstance(board,list) or len(board)!=9 or not isinstance(models,list) or len(models)!=64:
        raise ValueError("Invalid candidate geometry")
    for key,width in zip(board,(102,90,90,90,90,90,90,90,102),strict=True):
        if not isinstance(key,list) or len(key)!=width or any(type(w)!=int or abs(w)>64 for w in key):
            raise ValueError("Invalid router weight array")
    if fingerprint([board,models])!=candidate["sha256"]:
        raise ValueError("Candidate bank hash mismatch")
    reactor=[m for m in models if m.get("task")=="reactor"]
    if len(reactor)!=1:
        raise ValueError("Expected one reactor skill")
    model=reactor[0]
    address=model["address"]
    if type(address)!=int or address not in range(56,64) or models[address]!=model:
        raise ValueError("Reactor must occupy Shelf 7")
    weights=model.get("weights")
    if not isinstance(weights,list) or len(weights)!=28 or any(type(w)!=int or abs(w)>64 for w in weights):
        raise ValueError("Invalid archived reactor policy")
    fixed=dict(cells=4,projection=[8,10],kind="coupled",inputs=2,action_shift=2,
               action_bits=1,shelf=7,slot=address-56)
    if any(model.get(k)!=v for k,v in fixed.items()):
        raise ValueError("Invalid archived reactor port layout")
    orig=list(original)
    orig[TARGET]=read(FIXTURES/"original-slot.json")
    if any(m!=orig[i] for i,m in enumerate(models) if i!=address):
        raise ValueError("Candidate changed a frozen skill")
    return models,board,address


def switchboard(request):
    from board_native import assemble, measure
    from proof import certify
    models=load_library()
    seed=read(FIXTURES/"seed.json")
    board=read(FIXTURES/"board.json")
    if sha(FIXTURES/"board.json")!=seed["board_sha256"]:
        raise ValueError("Router SHA-256 mismatch")
    if sha(FIXTURES/"sealed.json")!=seed["sealed_sha256"]:
        raise ValueError("Sealed panel SHA-256 mismatch")
    operation=request.get("action","run")
    updates={}
    address=TARGET
    if operation=="extend":
        models,board,address,updates=extended_board(models,request)
    elif operation=="run":
        if "bank" in request:
            models,board,address=load_candidate(Path(request["bank"]).resolve(),models)
    else:
        raise ValueError("action must be run or extend")
    audit=frozen(models,board)
    proof=certify(board,models)
    lib=Native().lib
    native=assemble(lib,board,models)
    suite=read(FIXTURES/"sealed.json")
    sparse=measure(lib,native,board,models,1,suite)
    always=measure(lib,native,board,models,2,suite)
    if always["trace"]!=sparse["trace"]:
        raise RuntimeError("Sparse execution changed the selected trace")
    calls={str(i):n for i,n in enumerate(sparse["calls"]) if n}
    decoys=sum(n for i,n in enumerate(sparse["calls"]) if i not in (21,43,52,address))
    pass_all=proof["proof"]["verdict"]=="unsat" and sparse["wins"]==len(suite) and decoys==0
    put(AUDIT/"sparse-native.json",sparse.pop("trace"))
    put(AUDIT/"always-native.json",always.pop("trace"))
    if updates and pass_all:
        put(AUDIT/"candidate-bank.json",dict(board=board,models=models,freeze=audit,
            sha256=fingerprint([board,models]),verified=proof["proof"]))
    return dict(status="unsat_exact" if pass_all else "unproven", proof=proof, sparse=sparse,always=always,
                savings=1-sparse["cycles"]/always["cycles"], distractor_calls=decoys,skill_calls=calls,
                stored_skills=len(models),stored_cells=sum(m["cells"] for m in models),freeze=audit,
                training_runs=2 if updates else 0,training=updates,zero_teacher_labels=True,
                training_time_z3_calls=0,sealed_missions=len(suite),source=seed["provenance"])


if __name__=="__main__":
    if sys.stdin.buffer.readline()!=b"go\n":
        raise SystemExit("Required launcher handshake missing")
    mode,path=sys.argv[1:]
    AUDIT.mkdir()
    request=read(Path(path))
    if not isinstance(request,dict):
        raise ValueError("Use a JSON object")
    result={"outcome":outcome,"switchboard":switchboard}[mode](request)
    put(HERE/"result.json",result)
