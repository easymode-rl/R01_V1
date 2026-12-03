"""Black-box queries for the public exam and the independent equivalence service."""
from functools import lru_cache
import hashlib,json,random,subprocess,time
from pathlib import Path
from itertools import product
D=Path(__file__).resolve().parent
def validate_table(t,m,bits):
    if not isinstance(t,list) or not t:raise ValueError('Expected a nonempty Mealy table with reset state zero.')
    for row in t:
        if not isinstance(row,list) or len(row)!=1<<m:raise ValueError('Invalid Mealy input alphabet.')
        for y,q in row:
            if type(y)!=int or not 0<=y<1<<bits or type(q)!=int or not 0<=q<len(t):raise ValueError('Invalid transition.')
def prepare(r,bits):
    if 'machine' in r:
        validate_table(r['machine'],8,bits);spec={'machine':r['machine']}
    else:
        channels=r['channels']
        if len(channels)!=bits:raise ValueError('Wrong number of output channels.')
        for ch in channels:
            if len(ch['tabs'])!=4 or len(ch['ops'])!=3 or any(type(op)!=int or not 0<=op<=15 for op in ch['ops']):raise ValueError('Invalid factored reference.')
            for tab in ch['tabs']:validate_table(tab,2,1)
        spec={'channels':channels}
    (D/'reference.json').write_text(json.dumps(spec))
    def word(w):
        if not isinstance(w,list) or not w or any(type(x)!=int or not 0<=x<=255 for x in w):raise ValueError('Invalid 8-input sequence.')
        return tuple(w)
    seed,motor=r.get('start_seed',1),r.get('motor_seed',2)
    if any(type(v)!=int or not 0<v<2**31 for v in (seed,motor)):raise ValueError('Invalid seed.')
    excluded={word(w) for w in r.get('exclude_words',[])}
    words=[(x,) for x in range(256)];seen=set(words)
    if excluded&seen:raise ValueError('An excluded sequence conflicts with exhaustive reset coverage.')
    rng=random.Random(r.get('exam_seed',seed))
    for item in r.get('examples',[]):
        w=word(item['word'])
        if w in excluded or item.get('value',answer(w))!=answer(w):raise ValueError('Excluded example or invalid label.')
        # The archived #0596 bank prefixes a single reset input with a zero tick.
        if len(w)==1:w=(0,)+w
        if w in seen or w in excluded or len(words)>=512:raise ValueError('Duplicate, excluded, or excess multi-tick example.')
        seen.add(w);words.append(w)
    while len(words)<512:
        w=tuple(rng.randrange(256) for _ in range(rng.randrange(2,14)))
        if w not in seen and w not in excluded:seen.add(w);words.append(w)
    return dict(start=seed,motor=motor,w=words,y=[answer(w) for w in words])
@lru_cache(1)
def reference():
    return json.loads((D/'reference.json').read_bytes())
def reset():
    r=reference()
    return 0 if 'machine' in r else (0,)*(4*len(r['channels']))
def step(s,x):
    r=reference()
    if 'machine' in r:return r['machine'][s][x]
    out=0;state=[]
    for c,ch in enumerate(r['channels']):
        vals=[]
        for j,t in enumerate(ch['tabs']):
            v,q=t[s[4*c+j]][(x>>(2*j))&3];state.append(q);vals.append(v)
        for j,op in enumerate(ch['ops']):vals.append((op>>(vals[2*j]+2*vals[2*j+1]))&1)
        out|=vals[-1]<<c
    return out,tuple(state)
def answer(w):
    q=reset()
    for x in w:y,q=step(q,x)
    return y
def verify(chain,c,folder,until=None):
    from cell import trans,proof,Z3,predict
    r=reference()
    if 'machine' in r and len(r['machine'])==1:
        return proof(chain,[v[0] for v in r['machine'][0]],c,folder)
    # Compare the product reachable from reset for stateful references.
    mats=[(op,trans(tuple(k))) for op,k in chain]
    origin=(reset(),0);pred={origin:None};queue=[origin];ce=[];bad=False
    for cur in queue:
        if until is not None and time.perf_counter()>=until:return dict(verdict='unknown')
        s,q=cur
        for x in range(256):
            y,refnext=step(s,x);out=0;nextq=0
            for j,(op,t) in enumerate(mats):
                b=t[256*((q>>j)&1)+x];nextq|=b<<j;out=b if op<0 else op>>(out+2*b)&1
            if out!=((y>>c)&1):
                ce=[x];p=cur
                while pred[p] is not None:p,v=pred[p];ce.append(v)
                ce.reverse();bad=True;break
            dest=(refnext,nextq)
            if dest not in pred:pred[dest]=(cur,x);queue.append(dest)
        if bad:break
    # Replay a SAT witness; for exactness submit the finite reachable output-pair relation.
    if bad:
        a=predict(chain,ce);b=answer(ce)>>c&1;assert a!=b
        relation=f'(and (= a {str(bool(a)).lower()}) (= b {str(bool(b)).lower()}))'
    else:
        from stateproof import certify
        return certify(chain,c,dict.fromkeys(s for s,q in queue),folder,until)
    smt=f'(declare-const a Bool)\n(declare-const b Bool)\n(assert {relation})\n(assert (distinct a b))\n(check-sat)\n'
    z=subprocess.run([str(Z3),'-in'],input=smt,text=True,capture_output=True,check=True).stdout.strip()
    assert z==('sat' if bad else 'unsat')
    folder.mkdir(parents=True,exist_ok=True);h=hashlib.sha256(smt.encode()).hexdigest();(folder/(h+'.smt2')).write_text(smt)
    return dict(verdict=z,w=ce,sha256=h,reachable_pairs=len(pred),label=answer(ce)>>c&1 if ce else None)
