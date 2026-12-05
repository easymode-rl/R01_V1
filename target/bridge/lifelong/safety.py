"""Exact reachable-state induction over the plant and disturbance automata."""
from collections import deque
import hashlib
import subprocess
from time import perf_counter

from plant import SOLVER, RESET, disturbance, sense, transition

def py_policy(weights,recurrent,q,pins):
    def gate(i,inputs):
        row = weights[7*i:7*(i+1)]
        return int(sum(v for j,v in enumerate(row[:6]) if inputs>>j&1)>row[-1])
    if recurrent:
        return sum(gate(i,pins|(q<<2))<<i for i in range(4))
    features = pins|(gate(0,pins)<<2)|(gate(1,pins)<<3)
    return gate(2,features)<<2|gate(3,features)<<3

def reachable(task,policy):
    root = (RESET[task],0,0)
    work = deque([root])
    previous = {root:None}
    witness = None
    checked = 0
    while work:
        start = work.popleft()
        state,ext,q = start
        options = disturbance(task,ext)
        for i,(x,dest_ext) in enumerate(options):
            dest_q = policy(q,sense(task,state,x))
            dest,_,crash = transition(task,state,x,dest_q>>2)
            checked += 1
            if crash:
                if witness is None:
                    witness = [bool(i)]
                    cursor = start
                    while previous[cursor] is not None:
                        cursor,choice = previous[cursor]
                        witness.append(choice)
                    witness.reverse()
            else:
                edge = (dest,dest_ext,dest_q)
                if edge not in previous:
                    previous[edge] = start,bool(i)
                    work.append(edge)
    return sorted(previous),witness,checked

def definitions(task,weights,recurrent):
    if task==0:
        common = """
(define-fun legal ((d Int)(b Bool)) Bool (or (not b) (< d 2)))
(define-fun dnext ((d Int)(b Bool)) Int (ite b (+ d 1) 0))
(define-fun pin0 ((s Int)(d Int)(b Bool)) Bool (>= (div s 7) 3))
(define-fun pin1 ((s Int)(d Int)(b Bool)) Bool (<= (mod s 7) 2))
(define-fun heat ((s Int)(b Bool)) Int (+ (div s 7) (ite b 2 1)))
(define-fun crash ((s Int)(d Int)(b Bool)(on Bool)(unused Bool)) Bool
    (ite on (= (mod s 7) 0) (>= (heat s b) 6)))
(define-fun snext ((s Int)(d Int)(b Bool)(on Bool)(unused Bool)) Int
    (ite on (+ (* 7 (ite (= (div s 7) 0) 0 (- (div s 7) 1))) (- (mod s 7) 1))
            (+ (* 7 (heat s b)) (ite (= (mod s 7) 6) 6 (+ (mod s 7) 1)))))
"""
    elif task==1:
        common = """
(define-fun legal ((d Int)(b Bool)) Bool (or (not b) (< d 3)))
(define-fun dnext ((d Int)(b Bool)) Int (ite b (+ d 1) 0))
(define-fun pin0 ((s Int)(d Int)(b Bool)) Bool b)
(define-fun pin1 ((s Int)(d Int)(b Bool)) Bool (= s 3))
(define-fun crash ((s Int)(d Int)(b Bool)(h Bool)(deposit Bool)) Bool (and h (or b deposit)))
(define-fun snext ((s Int)(d Int)(b Bool)(h Bool)(deposit Bool)) Int
    (ite deposit 0 (ite (and h (< s 3)) (+ s 1) s)))
"""
    else:
        common = """
(define-fun legal ((d Int)(b Bool)) Bool (or (not b) (= d 0)))
(define-fun dnext ((d Int)(b Bool)) Int (ite (= d 0) (ite b 1 0) (ite (= d 3) 0 (+ d 1))))
(define-fun pin0 ((s Int)(d Int)(b Bool)) Bool (and (= d 0) b))
(define-fun pin1 ((s Int)(d Int)(b Bool)) Bool (<= s 1))
(define-fun crash ((s Int)(d Int)(b Bool)(on Bool)(unused Bool)) Bool
    (or (and (= d 2) (not on)) (and on (= s 0))))
(define-fun snext ((s Int)(d Int)(b Bool)(on Bool)(unused Bool)) Int
    (ite on (- s 1) (ite (= s 4) 4 (+ s 1))))
"""
    lines = [common]
    state = ("s","d","q","b")
    ports = ["(pin0 s d b)","(pin1 s d b)"]
    bind = "((s Int)(d Int)(q Int)(b Bool))"
    args = "s d q b"
    old = [f"(= (mod (div q {1<<i}) 2) 1)" for i in range(4)]
    for i in range(4):
        row = weights[7*i:7*(i+1)]
        pins = ports+old if recurrent else ports+([f"(cell0 {args})",f"(cell1 {args})"] if i>=2 else [])
        expr = "(+ 0 "+" ".join(f"(ite {p} {v} 0)" for p,v in zip(pins,row[:6]) if v)+")"
        lines.append(f"(define-fun cell{i} {bind} Bool (> {expr} {row[6]}))")
    terms = " ".join(f"(ite (cell{i} {args}) {1<<i} 0)" for i in (range(4) if recurrent else (2,3)))
    lines += [f"(define-fun qnext {bind} Int (+ {terms}))",
              f"(define-fun bad {bind} Bool (crash s d b (cell2 {args}) (cell3 {args})))",
              f"(define-fun step {bind} Int (snext s d b (cell2 {args}) (cell3 {args})))"]
    return "\n".join(lines)

def safety(task,weights,recurrent,folder,name="safety"):
    policy = lambda q,p:py_policy(weights,recurrent,q,p)
    states,witness,edges = reachable(task,policy)
    decl = definitions(task,weights,recurrent)
    if witness is None:
        region = " ".join(f"(and (= s {s}) (= d {d}) (= q {q}))" for s,d,q in states)
        query = f"""
(define-fun member ((s Int)(d Int)(q Int)) Bool (or {region}))
(declare-const s Int)
(declare-const d Int)
(declare-const q Int)
(declare-const b Bool)
(assert (or (not (member {RESET[task]} 0 0))
   (and (member s d q) (legal d b)
      (or (bad s d q b) (not (member (step s d q b) (dnext d b) (qnext s d q b)))))))
"""
    else:
        lines = []
        s,d,q = str(RESET[task]),"0","0"
        for i,value in enumerate(witness):
            b = "true" if value else "false"
            lines += [f"(assert (legal {d} {b}))"]
            bad = f"(bad {s} {d} {q} {b})"
            lines.append(f"(assert {bad})" if i+1==len(witness) else f"(assert (not {bad}))")
            lines += [f"(define-fun s{i} () Int (step {s} {d} {q} {b}))",
                      f"(define-fun d{i} () Int (dnext {d} {b}))",
                      f"(define-fun q{i} () Int (qnext {s} {d} {q} {b}))"]
            s,d,q = f"s{i}",f"d{i}",f"q{i}"
        query = "\n".join(lines)
    raw = (decl+"\n"+query+"\n(check-sat)\n").encode()
    (folder/(name+".smt2")).write_bytes(raw)
    start = perf_counter()
    verdict = subprocess.run([str(SOLVER),"-in"],input=raw,capture_output=True,check=True,
                             timeout=30).stdout.decode().strip()
    assert verdict == ("sat" if witness is not None else "unsat"),verdict
    replay = []
    if witness is not None:
        s,d,q = RESET[task],0,0
        for choice in witness:
            x,d = disturbance(task,d)[int(choice)]
            x0,x1 = s,q
            q = policy(q,sense(task,s,x))
            s,_,crash = transition(task,s,x,q>>2)
            replay.append(dict(plant_before=x0,policy_before=x1,disturbance=x,
                               action=q>>2,plant_after=s,crash=crash))
        assert replay[-1]["crash"]
    return dict(verdict=verdict,checked_states=len(states),checked_edges=edges,witness=replay,
                wall_s=perf_counter()-start,sha256=hashlib.sha256(raw).hexdigest())

def thermal_capacity():
    # Give a hypothetical controller both hidden state and the current
    # disturbance. Removing reset even with this advantage proves no policy
    # under the experiment's sensor restrictions could guarantee safety.
    region = {(s,d) for s in range(42) for d in range(3)}
    horizon = 0
    while (RESET[0],0) in region:
        surviving = {(s,d) for s,d in region if all(
            any(not crash and (dest,nxt) in region for dest,_,crash in
                [transition(0,s,x,y) for y in (0,1)]) for x,nxt in disturbance(0,d))}
        horizon += 1
        if surviving==region:
            return None
        region = surviving
    return horizon

def memoryless_capacity():
    return sum(reachable(2,lambda _,x:(rule>>x&1)<<2)[1] is None for rule in range(16))
