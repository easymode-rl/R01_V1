"""Built-in finite worlds and scoring rules for the lifecycle modes."""
import hashlib
import json
from pathlib import Path
import random
from types import SimpleNamespace

from runtime import SOLVER

HERE=Path(__file__).resolve().parent
WIDTH,TARGET,HARVEST_GOAL,REACTOR_GOAL=70,58,3,8
NAMES=("reactor","harvester","shield")
RESET,LIMIT=(0,0,4),(3,4,5)


def read(path):
    return json.loads(path.read_bytes())


def put(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes((json.dumps(value,separators=(",",":"))+"\n").encode())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def disturbance(task,state):
    if task==1:
        return [(0,0)]+([(1,state+1)] if state<3 else [])
    if task==2:
        if state==0:
            return [(0,0),(1,1)]
        return [(2 if state==2 else 0,(state+1)%4)]
    return [(0,0)]


older=SimpleNamespace(disturbance=disturbance)


def generate(task,count,seed,excluded=()):
    if task==0:
        return [[0]*32 for _ in range(count)]
    used={tuple(w) for w in excluded}
    rng=random.Random(seed)
    rows=[]
    while len(rows)<count:
        state=0
        tape=[]
        probs=(.18,.35,.60,.88) if task==2 else (.15,.35,.55,.77)
        for _ in range(32):
            options=disturbance(task,state)
            event,state=options[-1] if rng.random()<probs[len(rows)%4] else options[0]
            tape.append(event)
        if tuple(tape) not in used:
            rows.append(tape)
            used.add(tuple(tape))
    return rows


def sense(task,state,event):
    if task==0:
        return 1 | (state==2)<<1
    return (event&1)|((state==3 if task==1 else state<=1)<<1)


def transition(task,state,event,act):
    on=act&1
    if task==0:
        if on:
            return (state,0,True) if state else (2,1,False)
        return max(0,state-1),0,False
    if task==1:
        deposit=act>>1
        if on and (deposit or event&1):
            return state,0,True
        return (0,state,False) if deposit else (min(3,state+on),0,False)
    strike=event>>1
    if (strike and not on) or (on and not state):
        return state,0,True
    return (state-1 if on else min(4,state+1)),strike,False


def reset(env,panel):
    return 4 if env==0 else 2*(panel[4]+1) if env==1 else 0


def outside(env,age,panel):
    return panel[6+age] if env==0 else panel[38+age] if env==2 else 0


def bus(env,state,event):
    if env==0:
        return (event&1)|(state>0)<<1|(state<=1)<<11
    if env==1:
        pos=state//2
        return (pos==0)<<2|(pos==4)<<3|(0<pos<4)<<4
    if env==2:
        return sense(1,state,event)<<5|128
    return 256|(state==2)<<10


def router_pins(raw):
    return (raw&511)|((raw>>10)&1)<<9


def project(model,raw):
    pins=[11 if p==9 and model["task"]!="reactor" else p for p in model["projection"]]
    return sum((raw>>j&1)<<i for i,j in enumerate(pins))


def features(weights,cells,width,q,pins):
    word=pins|(q<<width)
    stride=1+width+cells
    rows=[weights[i:i+stride] for i in range(0,len(weights),stride)]
    return sum((sum(w for j,w in enumerate(row[:-1]) if word>>j&1)>row[-1])<<i
               for i,row in enumerate(rows))


previous=SimpleNamespace(features=features)


def skill_step(model,q,raw):
    pins=project(model,raw)
    width=model["inputs"]
    weights=model["weights"]
    if model["kind"]=="coupled":
        return features(weights,model["cells"],width,q,pins)
    cut=3*(width+4)
    h=features(weights[:cut],3,width,q,pins)
    return features(weights[cut:],0,width+6,0,pins|(q<<width)|(h<<(width+3)))


def plant_transition(env,state,event,action):
    if env!=1:
        dest,gain,bad=transition((2,0,1,0)[env],state,event,action)
        return dest,int(bad),0,gain
    pos,carrying=divmod(state,2)
    nxt=max(0,pos-1) if action==1 else min(4,pos+1) if action==2 else pos
    deliver=int(nxt==4 and bool(carrying))
    take=int(nxt==0 and not carrying)
    return 2*nxt+int((carrying or take) and not deliver),0,take,deliver


def completed(env,age,bad,total):
    return not bad and ((env==0 and age==31) or (env==1 and total>=2)
                         or (env==2 and age==31 and total>=HARVEST_GOAL)
                         or (env==3 and age==31 and total>=REACTOR_GOAL))


def score_tick(env,age,bad,pick,gain,progress):
    total=progress+gain
    done=completed(env,age,bad,total)
    score=(2*gain if env==0 else 5*pick+6*gain if env==1 else
           2*(min(total,HARVEST_GOAL)-min(progress,HARVEST_GOAL)) if env==2 else 10*gain)
    return score+100*done-100*bad,total,done


def load_library():
    directory=HERE/"fixtures/library"
    manifest=read(directory/"manifest.json")
    data=[]
    for name,digest in sorted(manifest.items()):
        path=directory/name
        if sha(path)!=digest:
            raise ValueError(f"Skill hash mismatch: {name}")
        data.append(read(path))
    if [m["address"] for m in data]!=list(range(64)):
        raise ValueError("Incomplete bank")
    return data


def tables():
    sensors,world=[],[]
    for env in range(4):
        for state in range(16):
            for event in range(4):
                sensors.append(bus(env,state,event))
                for action in range(4):
                    nxt,bad,pick,gain=plant_transition(env,state,event,action)
                    world.append(nxt|bad<<4|pick<<5|gain<<6)
    return sensors,world


def score_stage(model,env,panel):
    state=reset(env,panel)
    q=total=score=0
    for age in range(32):
        event=outside(env,age,panel)
        q=skill_step(model,q,bus(env,state,event))
        action=q>>model["action_shift"]&((1<<model["action_bits"])-1)
        state,bad,pick,gain=plant_transition(env,state,event,action)
        points,total,done=score_tick(env,age,bad,pick,gain,total)
        score+=points
        if done or bad:
            return 100+score+512*done
    return 100+score


def cache_outcomes(models,public):
    full,local=[],[]
    for panel in public:
        for env in panel[:4]:
            row=[router_pins(bus(env,reset(env,panel),outside(env,0,panel))),
                 [score_stage(m,env,panel) for m in models]]
            full.append(row)
            if env==3:
                local.extend([row]*4)
    put(HERE/"outcome-cache.json",full)
    put(HERE/"local-cache.json",local)
