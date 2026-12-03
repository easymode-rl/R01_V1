from pathlib import Path
import sys, inspect
H=Path(__file__).resolve().parent

S=H.parent

sys.path.insert(0,str(S/'cegis-msg0296'))

import trial296 as t
import solver296 as original
from setup292 import prev, live, scoring, digest
from native289 import column
def segment_function():
    """Specialize only the segment interface, deadline and contradiction exit."""
    code=inspect.getsource(original.systematic)
    start=code.index('    bank,panel,')
    end=code.index('    seed=Random')
    code='def segment(i,api,roots,ids,base_words,base_labels,deadline,cpu,verify):\n    p=t.public[i];words=list(base_words);labels=list(base_labels);dead=False\n'+code[end:]
    code=code.replace('nonlocal winner,deferred,frame','nonlocal winner,deferred,frame,dead')
    code=code.replace('cpu()>5.96','cpu()>deadline-.16')
    code=code.replace("words.append(result['witness']);labels.append(bit);frame=t.Frame(words,labels)","words.append(result['witness']);labels.append(bit);dead=impossible(t.model,t.tab,words[-1],bit);frame=t.Frame(words,labels)")
    code=code.replace('if deferred or winner is not None','if dead or deferred or winner is not None')
    code=code.replace('and cpu()<6.078','and not dead and cpu()<deadline-.025')
    code=code[:code.index('    cpu_s=cpu();')]+'''    return dict(i=i,roots=roots,ids=list(ids),randoms=p['start_hash'],stream_seed=seed,motor_seed=p['motor'],decision_hash=sha256(log).hexdigest(),cpu_s=cpu(),trace=trace,best=seen_score,deferred=deferred,dead=dead,winner=winner,edits=evals,events=events,sweeps=sweeps,restarts=restarts,remaining=len(remaining),fresh=fresh_count,collisions=collisions,generator_sha=generated.hexdigest()),log
'''
    ns=dict(original.__dict__,impossible=impossible)
    exec(code,ns);return ns['segment']

def impossible(model,tab,w,y):
    if model is None:return False
    a=column(model,[w])
    return (tab>>a&1)==(tab>>(a+2)&1)!=y

def ranked(roots,ids,p,compare):
    _,options=t.choose(roots,ids,p['words'],p['labels'],compare)
    # Same zero-reset interface as #0296. XNOR uses the complementary donor tap.
    # Its actual four native outputs equal XOR on the original donor stream.
    xnor=sum(((t.tables[9]>>((x^1)&3))&1)<<x for x in range(4));assert xnor==6
    items=[]
    for addr,op,peak,free,donor in options:
        rank=((int(op!=6)*65+peak)*65+free)*65+donor
        items.append((addr,op,rank))
        if op==6:items.append((addr,9,rank))
    result=[]
    while items:
        best=0
        for j in range(1,len(items)):
            if compare(items[j][2],items[best][2]):best=j
        addr,op,_=items.pop(best)
        result.append([addr,op,roots[24+ids.index(addr)]])
    return result

def configure(choice):
    if choice is None:t.model=None;t.tab=None;t.scoring.dll=t.apis['A'];return
    addr,op,k=choice
    t.model=live.behavior(scoring.document(k));t.tab=6 if op==9 else op;t.scoring.dll=t.apis['B']
