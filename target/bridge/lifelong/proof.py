"""All-history composition check and two independent router refutations."""
import itertools
import subprocess
from collections import defaultdict
from functools import lru_cache
from time import perf_counter

from plant import (HERE, SOLVER, HARVEST_GOAL, REACTOR_GOAL, bus, completed, load_library,
                   older, plant_transition, project, put, read, router_pins, sha, skill_step)
from board_native import route

def solve(name,doc):
    path=HERE/"audit"/(name+".smt2")
    path.write_text("\n".join(doc+["(check-sat)"])+"\n",encoding="utf-8")
    start=perf_counter()
    result=subprocess.run([str(SOLVER),"-smt2",str(path)],capture_output=True,text=True,check=True,timeout=30)
    ans=result.stdout.strip()
    assert ans in ("sat","unsat"),ans
    return dict(verdict=ans,wall_s=perf_counter()-start,sha256=sha(path))

def bits(word,n):
    return ["true" if word>>j&1 else "false" for j in range(n)]

def threshold(weights,inputs,states):
    stride=len(inputs)+len(states)+1
    terms=[]
    for i in range(0,len(weights),stride):
        row=weights[i:i+stride]
        linear=" ".join(f"(ite {x} {w} 0)" for x,w in zip(inputs+states,row[:-1]) if w)
        terms.append(f"(> (+ 0 {linear}) {row[-1]})")
    return terms

def skill_equations(model,p,q):
    w=model["weights"]
    n=model["inputs"]
    if model["kind"]=="coupled":
        return threshold(w,p,q)
    cut=3*(n+4)
    h=threshold(w[:cut],p,q)
    return threshold(w[cut:],p+q+h,[])

def circuit(name,memory,inputs,expression,edges):
    q,p=[f"q{i}" for i in range(memory)],[f"p{i}" for i in range(inputs)]
    doc=[f"(declare-const {v} Bool)" for v in q+p]+["(declare-const expected Int)"]
    relation=[]
    for old,x,nxt in sorted(edges):
        parts=[v if b=="true" else f"(not {v})" for v,b in zip(q+p,bits(old,memory)+bits(x,inputs))]
        relation.append(f"(and {' '.join(parts)} (= expected {nxt}))")
    doc += [f"(assert (or {' '.join(relation)}))"]
    term=" ".join(f"(ite {eq} {1<<j} 0)" for j,eq in enumerate(expression(p,q)))
    doc.append(f"(assert (distinct (+ {term}) expected))")
    return solve(name,doc)

def environment(env):
    if env==0:
        return [
            "(define-fun on () Bool (= (mod act 2) 1))",
            "(define-fun bad () Bool (or (and (>= x 2) (not on)) (and on (= s 0))))",
            "(define-fun dest () Int (ite bad s (ite on (- s 1) (ite (= s 4) 4 (+ s 1)))))",
            "(define-fun gain () Int (ite (and (not bad) (>= x 2)) 1 0))",
            "(define-fun pick () Int 0)",
            "(define-fun complete () Bool (and (not bad) (= age 31)))",
        ]
    if env==1:
        return [
            "(define-fun pos () Int (div s 2))",
            "(define-fun carrying () Bool (= (mod s 2) 1))",
            "(define-fun pos1 () Int (ite (and (= act 1) (> pos 0)) (- pos 1)"
            " (ite (and (= act 2) (< pos 4)) (+ pos 1) pos)))",
            "(define-fun drop () Bool (and carrying (= pos1 4)))",
            "(define-fun collect () Bool (and (not carrying) (= pos1 0)))",
            "(define-fun dest () Int (+ (* 2 pos1) (ite (and (not drop) (or carrying collect)) 1 0)))",
            "(define-fun bad () Bool false)",
            "(define-fun gain () Int (ite drop 1 0))",
            "(define-fun pick () Int (ite collect 1 0))",
            "(define-fun complete () Bool (>= (+ stock gain) 2))",
        ]
    if env==3:
        return [
            "(define-fun fire () Bool (= (mod act 2) 1))",
            "(define-fun bad () Bool (and fire (> s 0)))",
            "(define-fun dest () Int (ite bad s (ite fire 2 (ite (> s 0) (- s 1) 0))))",
            "(define-fun gain () Int (ite (and fire (not bad)) 1 0))",
            "(define-fun pick () Int 0)",
            f"(define-fun complete () Bool (and (not bad) (= age 31) (>= (+ stock gain) {REACTOR_GOAL})))",
        ]
    return [
        "(define-fun h () Bool (= (mod act 2) 1))",
        "(define-fun d () Bool (>= act 2))",
        "(define-fun bad () Bool (and h (or d (= (mod x 2) 1))))",
        "(define-fun dest () Int (ite bad s (ite d 0 (ite (and h (< s 3)) (+ s 1) s))))",
        "(define-fun gain () Int (ite (and (not bad) d) s 0))",
        "(define-fun pick () Int 0)",
        f"(define-fun complete () Bool (and (not bad) (= age 31) (>= (+ stock gain) {HARVEST_GOAL})))",
    ]

def world_check(env,edges):
    symbols=("s","x","act","age","stock","expected","alarm","pickup","unit","exitflag")
    doc=[f"(declare-const {v} Int)" for v in symbols]+environment(env)
    rows=["(and "+" ".join(f"(= {v} {int(x)})" for v,x in zip(symbols,row))+")" for row in sorted(edges)]
    doc.append("(assert (or "+" ".join(rows)+"))")
    doc.append("(assert (or (distinct dest expected) (distinct bad (= alarm 1)) (distinct pick pickup)"
               " (distinct gain unit) (distinct complete (= exitflag 1)) bad (and (= age 31) (not complete))))")
    return solve(f"world-{env}",doc)

def explore(key,models,mode):
    routers=defaultdict(set)
    skills=defaultdict(set)
    plants=defaultdict(set)
    selected=[set() for _ in range(4)]
    checked=0

    @lru_cache(None)
    def stage(env,start,top,shelves):
        initial=4 if env==0 else 2*(start+1) if env==1 else 0
        running={(initial,0,0,0,top,shelves,-1):[]}
        exits={}
        for age in range(32):
            pending={}
            for (s,dist,local,goals,top_old,shelf_old,address),prefix in running.items():
                for x,next_dist in (older.disturbance(2,dist) if env==0 else
                                    older.disturbance(1,dist) if env==2 else [(0,0)]):
                    raw=bus(env,s,x)
                    entry=address<0
                    new_shelves=list(shelf_old)
                    next_top=top_old
                    if entry:
                        pins=router_pins(raw)
                        next_top,shelf,current=route(key,pins,top_old,new_shelves,mode)
                        routers[0].add((top_old,pins,next_top))
                        routers[shelf+1].add((shelf_old[shelf],pins&(1023 if shelf==7 else 255),new_shelves[shelf]))
                        selected[env].add(current)
                    else:
                        shelf=current=address
                        shelf//=8
                    skill=models[current]
                    state=skill_step(skill,local,raw)
                    skills[current].add((local,project(skill,raw),state))
                    act=(state>>skill["action_shift"])&((1<<skill["action_bits"])-1)
                    nxt,bad,pick,goal=plant_transition(env,s,x,act)
                    total=min(REACTOR_GOAL if env==3 else HARVEST_GOAL,goals+goal)
                    done=completed(env,age,bad,total)
                    plants[env].add((s,x,act,age,goals,nxt,bad,pick,goal,done))
                    record=dict(stage=env,age=age,state=s,x=x,address=current,input=raw,
                                top_old=top_old,top=next_top,shelf_old=shelf_old[shelf],shelf=new_shelves[shelf],
                                skill_old=local,skill_next=state,action=act,goals=goals,bad=bool(bad),finish=done)
                    if bad or (age==31 and not done):
                        return exits,prefix+[record]
                    after=(next_top,tuple(new_shelves))
                    if done:
                        exits.setdefault(after,prefix+[record])
                    else:
                        pending.setdefault((nxt,next_dist,state,total,*after,current),prefix+[record])
            running=pending
        return exits,None

    for order in itertools.permutations(range(4)):
        for start in range(3):
            current={(0,(0,)*8):[]}
            checked+=1
            for env in order:
                successors={}
                for (q,local),prefix in current.items():
                    exits,fail=stage(env,start,q,local)
                    if fail:
                        return dict(cases=checked,failure=dict(order=order,start=start,trace=prefix+fail),
                                    selected=[sorted(s) for s in selected]),routers,skills,plants
                    for state,tail in exits.items():
                        successors.setdefault(state,prefix+tail)
                assert successors
                current=successors
    return dict(cases=checked,failure=None,selected=[sorted(s) for s in selected]),routers,skills,plants

def verify_witness(name,key,models,failure,mode):
    trace=failure["trace"]
    doc=[]
    for e in trace:
        if e["age"]==0:
            shelf=e["address"]//8
            p=bits(router_pins(e["input"]),10)
            a=["false"]*6 if mode==3 else threshold(key[0],p,bits(e["top_old"],6))
            b=["false"]*6 if mode==4 else threshold(key[shelf+1],p[:10 if shelf==7 else 8],bits(e["shelf_old"],6))
            doc.extend(f"(assert (= {term} {v}))" for term,v in zip(a+b,bits(e["top"],6)+bits(e["shelf"],6)))
        m=models[e["address"]]
        n=3 if m["kind"]=="two-layer" else m["cells"]
        output=skill_equations(m,bits(project(m,e["input"]),m["inputs"]),bits(e["skill_old"],n))
        doc.extend(f"(assert (= {term} {v}))" for term,v in zip(output,bits(e["skill_next"],n)))
    stop=trace[-1]
    for k,v in dict(s=stop["state"],x=stop["x"],act=stop["action"],age=stop["age"],stock=stop["goals"]).items():
        doc.append(f"(define-fun {k} () Int {v})")
    doc+=environment(stop["stage"])
    doc.append("(assert (or bad (and (= age 31) (not complete))))")
    out=solve(name,doc)
    assert out["verdict"]=="sat"
    return out

def certify(key,models):
    row,routers,skills,world=explore(key,models,1)
    if row["failure"]:
        row["proof"]=verify_witness("board-failure",key,models,row["failure"],1)
        return row
    checks=[]
    for index,edges in sorted(routers.items()):
        weights=key[index]
        checks.append(circuit(f"router-{index}",6,len(weights)//6-7,
                              lambda p,q:threshold(weights,p,q),edges))
    for address,edges in sorted(skills.items()):
        model=models[address]
        n=3 if model["kind"]=="two-layer" else model["cells"]
        checks.append(circuit(f"skill-{address}",n,model["inputs"],lambda p,q:skill_equations(model,p,q),edges))
    checks.extend(world_check(env,edges) for env,edges in sorted(world.items()))
    if any(p["verdict"]!="unsat" for p in checks):
        raise RuntimeError("Proof transition discrepancies")
    row["proof"]=dict(verdict="unsat",wall_s=sum(v["wall_s"] for v in checks),checks=checks)
    return row
