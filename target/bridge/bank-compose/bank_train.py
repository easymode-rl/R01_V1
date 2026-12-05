"""Run the copied native cascade with optional component/pin genotype mutations."""
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from time import perf_counter as now
import ctypes as ct
import os,sys,subprocess

from bank_graph import cell,candidates,graph,lesson,ROLE23
from compose_runtime import D,put,read

import worker600
import screen_worker

SCREEN_SWEEPS=768


def mark_public(*args):
    # The stock worker's 'unsat' enum stops on public fit. Whole-circuit proof is external.
    return {"verdict":"unsat","scope":"public-exam-only"}


def configure(module,active):
    axes=list(range(active))+([8] if module is worker600 else [])+[9]
    slots=[6*i+j for i in axes for j in range(6)]
    def draw(next_seed):
        return tuple(w if i in axes else 0 for i,w in enumerate(cell.draw_cell(next_seed)))
    class ActiveExam(cell.Exam):
        def scan(self,k,op,alt):
            raw=super().scan(k,op,alt)
            return [raw[0]]+[raw[i+1] for i in slots]
    class HistogramExam:
        def __init__(self,w,y,chain):
            assert not chain
            self.n=len(w)
            self.hist=(cell.I*(2<<active))()
            for (word,),label in zip(w,y,strict=True):
                self.hist[2*word+label]+=1

        def score(self,k,op,alt):
            assert op==-1
            return SCREEN.score657((cell.I*10)(*k),self.hist,active,alt)

        def scan(self,k,op,alt):
            assert op==-1
            out=(cell.I*(len(slots)+1))()
            SCREEN.scan657((cell.I*10)(*k),self.hist,active,alt,out)
            return list(out)

    module.draw_cell=draw
    module.SLOTS=len(slots)
    module.edit=lambda k,j:cell.edit(k,slots[j])
    module.Exam=HistogramExam if module is screen_worker else ActiveExam
    module.verify=mark_public


SCREEN=ct.CDLL(str(D/"bank_native.dll"))
SCREEN.score657.argtypes=[ct.POINTER(cell.I),ct.POINTER(cell.I),cell.I,cell.I]
SCREEN.score657.restype=cell.I
SCREEN.scan657.argtypes=[*SCREEN.score657.argtypes,ct.POINTER(cell.I)]
SCREEN.scan657.restype=None


def init():
    worker600.start()
    screen_worker.actor=worker600.actor


def execute(path,mode,active,replay=False):
    module=screen_worker if mode=="screen" else worker600
    configure(module,active)
    path=Path(path)
    return module.perform(str(path),read(path.with_name("trace.json")) if replay else None)


def ready(_):
    return os.getpid()


def check_public(node,channel,chain,public,alt=False):
    w,y=lesson(public,node,channel,screen=True)
    if not chain:
        return sum(v==0 for v in y)
    op,key=chain[0]
    return cell.Exam(w,y,[]).score(key,op,int(alt))


def candidates_and_seeds(ctl,seed,locked,round_no,allow_serial=False):
    seed+=1000*(round_no-1)
    nodes=candidates(locked,allow_serial)
    seeds=[]
    for j in range(2):
        ctl.start(seed+100+j)
        seeds.append(ctl.draw())
    return nodes,seeds,seed


def nominate(pool,ctl,seed,public,folder,deadline,locked,round_no,allow_serial=False):
    nodes,seeds,seed=candidates_and_seeds(ctl,seed,locked,round_no,allow_serial)
    routes=[]
    outputs=[]
    for number,node in enumerate(nodes):
        if now()>=deadline:
            break
        paths=[]
        n=4+len(node)
        for j in range(2):
            path=folder/"screen"/f"round-{round_no}"/f"{number:02}"/f"y{j}"/"0"/"work.json"
            w,y=lesson(public,node,j,screen=True)
            put(path,dict(c=j,j=0,chain=[],w=w,y=y,seed=seeds[j],op=-1,
                          quiet=100,screen_sweeps=SCREEN_SWEEPS,end=deadline))
            paths.append(path)
            outputs.append(pool.submit(execute,str(path),"screen",n))
        routes.append(paths)
    results=[future.result() for future in outputs]
    ctl.start(seed+200)
    high=-1
    winner=None
    options=[]
    for number,(node,paths) in enumerate(zip(nodes[:len(routes)],routes,strict=True)):
        chains=[[[-1,list(results[2*number+j]["body"])]] for j in range(2)]
        points=[check_public(node,j,chain,public) for j,chain in enumerate(chains)]
        total=sum(points)
        take=ctl.higher(total+1,high+1)
        options.append(dict(index=number,node=node,chains=chains,points=points,total=total,
                            ballot=[total,high,take],paths=[p.relative_to(folder).as_posix() for p in paths]))
        if take:
            high=total
            winner=number
    put(folder/f"election-{round_no}.json",dict(round=round_no,locked=locked,winner=winner,options=options,native_seed=seed+200,allow_serial=allow_serial,complete=len(routes)==len(nodes)),
        pretty=True)
    return (options[winner] if winner is not None else None),len(routes)==len(nodes)


def gates(ctl):
    bank=cell.gates(ctl.lib)
    values=[sum(b<<j for j,b in enumerate(bank[i][2])) for i in ROLE23]
    assert tuple(values)==ROLE23
    return values


def startup(ctl,public,seed):
    ctl.start(seed)
    channels=[]
    ballots=[]
    for j in range(2):
        w,y=lesson(public,[],j,screen=True)
        ex=cell.Exam(w,y,[])
        high=-1
        for _ in range(8):
            key=tuple(value if i<4 or i in (8,9) else 0
                      for i,value in enumerate(cell.draw_cell(ctl.draw)))
            score=ex.score(key,-1,0)
            vote=ctl.higher(score+1,high+1)
            ballots.append([j,key,score,high,vote])
            if vote:
                winner=key
                high=score
        channels.append([[-1,list(winner)]])
    return channels,ballots


def train(public,seed,budget,max_nodes,allow_serial,request,folder):
    start=now()
    end=start+budget
    maximum=2*sum(len(row["targets"]) for row in public)
    ctl=cell.Native()
    ops=gates(ctl)
    fallback,ballots=startup(ctl,public,seed)
    put(folder/"startup.json",dict(seed=seed,channels=fallback,ballots=ballots))
    stages,checks=[],[]
    ceased=[False,False]
    ces=[[],[]]
    node=[]
    first=[]
    channels=fallback
    chosen=fallback
    worker_pids=[]
    second_round=False
    election="startup-role12"

    def finish():
        record=dict(node=node,first=first,second_round=second_round,maximum=maximum,
                    initial_chains=chosen,channels=channels,stages=stages,checks=checks,ces=ces,
                    proved=ceased,seed=seed,worker_pids=worker_pids,election=election)
        artifact=graph(node,channels)
        put(folder/"circuit.json",artifact,pretty=True)
        put(folder/"run.json",record)
        return dict(status="unsat_exact" if all(ceased) else "budget_exhausted",
                    architecture="bank_compose",artifact=artifact,outputs_proved=ceased,
                    proofs=[next((read(folder/c["path"]) for c in reversed(checks)
                                   if c["j"]==j and ceased[j]),None) for j in range(2)],
                    election=election,wall_budget=budget,wall_seconds=now()-start,
                    requested_workers=8,workers_started=len(worker_pids),counterexamples=ces)

    if budget<=2.0 or now()+.45>=end:
        return finish()

    with ProcessPoolExecutor(8,mp_context=get_context("spawn"),initializer=init) as pool:
        worker_pids=sorted(set(pool.map(ready,range(24))))
        winner,complete=nominate(pool,ctl,seed,public,folder,end-.6,[],1)
        if winner is not None:
            node,channels,score=winner["node"],winner["chains"],winner["total"]
            first=node
            election="screen-role12"
        if complete and max_nodes==2 and score<maximum and bool(first) and now()+.65<end:
            second_round=True
            second,_=nominate(pool,ctl,seed,public,folder,end-.6,first,2,allow_serial=allow_serial)
            if second is not None:
                node,channels=second["node"],second["chains"]
        chosen=[list(ch) for ch in channels]
        ctl.start(seed)
        exams=[lesson(public,node,j) for j in range(2)]
        def verify(j):
            w,y=exams[j]
            if not channels[j] or cell.grade(channels[j],w,y)!=len(y) or now()+.25>=end:
                return
            path=folder/f"cegis-{len(checks):03}"
            put(path.with_suffix(".circuit.json"),graph(node,channels))
            try:
                proc=subprocess.run([sys.executable,"-B",str(D/"bank_proof.py"),str(request),str(j),
                                     str(path.with_suffix(".circuit.json")),str(path.with_suffix(".json"))],
                                    timeout=max(.10,end-now()-.18),capture_output=True)
            except subprocess.TimeoutExpired:
                return
            assert not proc.returncode,proc.stderr.decode()
            result=read(path.with_suffix(".json"))
            checks.append(dict(after=len(stages),j=j,path=path.with_suffix(".json").name))
            ce=result["ce"]
            if ce:
                assert ce not in ces[j]
                ces[j].append(ce)
                wx,yx=lesson([dict(inputs=ce,targets=result["targets"])],node,j)
                w.extend(wx)
                y.extend(yx)
            else:
                ceased[j]=True

        def advance(j,cut,phase):
            while not ceased[j] and len(channels[j])<16 and now()+.50<cut:
                chain=channels[j]
                w,y=exams[j]
                stop=min(cut-.35,now()+1.36)
                path=folder/f"s{len(stages):03}"
                work=[]
                results=[]
                for k in range(8):
                    file=path/str(k)/"work.json"
                    op=ops[k//2] if chain else -1
                    put(file,dict(c=j,j=k,chain=chain,w=w,y=y,seed=ctl.draw(),op=op,end=stop,quiet=.25))
                    work.append((file,op))
                    results.append(pool.submit(execute,str(file),"finish",4+len(node)))
                exam=cell.Exam(w,y,chain)
                high=cell.grade(chain,w,y) if chain else -1
                winner=chain
                votes=[]
                for (_,op),f in zip(work,results,strict=True):
                    result=f.result()
                    val=exam.score(result["body"],op,0)
                    take=ctl.higher(val+1,high+1)
                    votes.append([val,high,take])
                    if take:
                        high=val
                        winner=chain+[[op,list(result["body"])]]
                channels[j]=winner
                stages.append(dict(j=j,phase=phase,path=path.name,votes=votes,winner=winner,high=high,n=len(y)))
                verify(j)

        for j in range(2):
            verify(j)
        for j in range(2):
            advance(j,min(start+.585*budget,now()+.29*budget),1)
        while now()+.35<end:
            active=[j for j in range(2) if not ceased[j] and len(channels[j])<16]
            if not active:
                break
            n=len(stages)
            for i,j in enumerate(active):
                advance(j,now()+(end-now())/(len(active)-i),2)
            if len(stages)==n:
                break

    return finish()
