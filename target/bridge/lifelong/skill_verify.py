"""Standalone native runs and independent reactor safety and goal proofs."""
import ctypes as ct
import itertools
from statistics import median

from plant import HERE, RESET, read, put, sense, transition
from outcome_search import Native, U, W, DLL, world
from proof import solve, threshold
from board_native import Network, from_rows, serial_rows


def py_policy(weights, recurrent, q, pins):
    def gate(index, word):
        row = weights[7*index:7*(index+1)]
        return int(sum(w for j,w in enumerate(row[:6]) if word>>j&1)>row[6])
    if recurrent:
        return sum(gate(i,pins|(q<<2))<<i for i in range(4))
    features = pins|(gate(0,pins)<<2)|(gate(1,pins)<<3)
    return gate(2,features)<<2|gate(3,features)<<3


def definitions(weights, recurrent):
    pins=["true","(= c 2)"]
    old=[f"(= (mod (div q {1<<j}) 2) 1)" for j in range(4)]
    if recurrent:
        terms=threshold(weights,pins,old)
    else:
        features=threshold(weights[:2*7],pins+["false"]*4,[])
        terms=["false","false"]+threshold(weights[2*7:],pins+features+["false"]*2,[])
    definitions=[f"(define-fun b{j} ((c Int)(q Int)) Bool {expr})" for j,expr in enumerate(terms)]
    word=" ".join(f"(ite (b{j} c q) {1<<j} 0)" for j in range(4))
    return definitions+[
        f"(define-fun qnext ((c Int)(q Int)) Int (+ {word}))",
        "(define-fun fire ((c Int)(q Int)) Bool (b2 c q))",
        "(define-fun crash ((c Int)(q Int)) Bool (and (> c 0) (fire c q)))",
        "(define-fun cnext ((c Int)(q Int)) Int (ite (fire c q) 2 (ite (> c 0) (- c 1) 0)))",
    ]


def prove(name, weights, recurrent):
    common = definitions(weights, recurrent)
    seen=set()
    c,q=0,0
    prefix=[]
    while (c,q) not in seen:
        seen.add((c,q))
        new_q=py_policy(weights,recurrent,q,sense(0,c,0))
        nxt,gain,bad=transition(0,c,0,new_q>>2)
        prefix.append((c,q,bad))
        if bad:
            break
        c,q=nxt,new_q
    if bad:
        doc=common+[f"(assert ({'crash' if fail else 'not (crash'} {c} {q}{'' if fail else ')'}))"
                    for c,q,fail in prefix]
        safety=solve(name+"-safety",doc)
        assert safety["verdict"]=="sat"
    else:
        rows=" ".join(f"(and (= c {c}) (= q {q}))" for c,q in sorted(seen))
        doc=common+[f"(define-fun region ((c Int)(q Int)) Bool (or {rows}))",
                    "(declare-const c Int)", "(declare-const q Int)",
                    "(assert (or (not (region 0 0)) (and (region c q) "
                    "(or (crash c q) (not (region (cnext c q) (qnext c q)))))))"]
        safety=solve(name+"-safety",doc)
        assert safety["verdict"]=="unsat"
    doc=common+["(define-fun c0 () Int 0)","(define-fun q0 () Int 0)","(define-fun earned0 () Int 0)",
                "(define-fun broke0 () Bool false)"]
    for j in range(32):
        args=f"c{j} q{j}"
        i=j+1
        for label,kind,expr in (("c","Int",f"(cnext {args})"),("q","Int",f"(qnext {args})"),
                                ("broke","Bool",f"(or broke{j} (crash {args}))"),
                                ("earned","Int",f"(+ earned{j} (ite (fire {args}) 1 0))")):
            doc.extend([f"(declare-const {label}{i} {kind})",f"(assert (= {label}{i} {expr}))"])
    doc.append("(assert (or broke32 (< earned32 8)))")
    goal=solve(name+"-goal",doc)
    return dict(safety=safety,goal=goal,states=len(seen))


def descriptors(lib, weights, recurrent):
    if recurrent:
        return [from_rows(lib,*serial_rows(weights,2,4))]
    rows=[weights[j:j+7] for j in range(0,28,7)]
    return [from_rows(lib, [r[:n]+r[-1:] for r in group], [[0]*2 for _ in group])
            for group,n in ((rows[:2],2),(rows[2:],4))]


def evaluate(task, weights, lib, sealed, ablated=False):
    recurrent=True
    tapes=(U*(256*32))(*itertools.chain.from_iterable(sealed))
    expected=[]
    stats=[]
    for panel in sealed:
        q=earned=survived=0
        state=RESET[task]
        episode=[]
        for event in panel:
            q=py_policy(weights,recurrent,q,sense(task,state,event))
            state,gain,crash=transition(task,state,event,q>>2)
            episode.append(state|(int(crash)<<7)|(gain<<8)|(q<<16))
            if crash:
                break
            earned+=gain
            survived+=1
        stats.append([survived,earned,len(episode)])
        expected.extend(episode+[2**32-1]*(32-len(episode)))
    keep=descriptors(lib,weights,recurrent)
    nets=(Network*len(keep))(*(z[2] for z in keep))
    sensors,rows=world(task)
    out=(ct.c_uint32*len(expected))()
    native=DLL.rollout
    native.argtypes=[ct.c_void_p,ct.POINTER(Network),ct.c_int,ct.c_int,ct.POINTER(U),ct.POINTER(U),
                     ct.POINTER(W),ct.c_int,ct.POINTER(ct.c_uint32)]
    k32=ct.WinDLL("kernel32")
    k32.GetCurrentThread.restype=ct.c_void_p
    k32.QueryThreadCycleTime.argtypes=[ct.c_void_p,ct.POINTER(ct.c_uint64)]
    current,stamp=k32.GetCurrentThread(),ct.c_uint64()
    def timer():
        assert k32.QueryThreadCycleTime(current,ct.byref(stamp))
        return stamp.value
    ticks=sum(v[-1] for v in stats)
    samples=[]
    for rep in range(17):
        t=timer()
        assert native(lib.rbc_sparse_step,nets,recurrent,RESET[task],tapes,sensors,rows,256,out)==0
        end=timer()
        assert list(out)==expected
        if rep:
            samples.append((end-t)/ticks)
    name=("cut" if ablated else "intact")
    if task==0:
        p=prove(name,weights,recurrent)
    else:
        from safety import safety
        p=safety(2,weights,True,HERE/"audit",name)
        p=dict(safety=p)
    result=dict(survived=sum(a==32 for a,_,_ in stats),wins=sum(a==32 and (task==2 or b>=8) for a,b,_ in stats),
                mean_pulses=sum(b for _,b,_ in stats)/256,mean_score=sum(a+(10 if task==0 else 4)*b for a,b,_ in stats)/256,
                cycles=median(samples),cells=4,native_ticks=ticks,proof=p,trace=list(out))
    
    return result

