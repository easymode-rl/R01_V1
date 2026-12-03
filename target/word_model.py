"""Independent transition model and whole-word equivalence referee."""
from pathlib import Path
from collections import deque
from functools import lru_cache
import hashlib,json,subprocess
D=Path(__file__).resolve().parent
ROOT=Path(__import__('os').environ['R01_RELEASE_CORE'])
S=ROOT/'R01/research/paid-action-margin/native-slot'
def dump(p,v):p.write_text(json.dumps(v,separators=(',',':')),encoding='utf8')
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def doc_key(d):return sum((v+1)*3**j for j,v in enumerate(v for u,r in zip(d['input_weights'][0],d['weights']) for v in [u,*r]))
@lru_cache(729)
def local(k):
    w=[]
    for _ in range(6):k,d=divmod(k,3);w.append(d-1)
    return int.from_bytes(bytes(int(w[0]*x+sum(w[1+j]*(s>>j&1) for j in range(5))>0) for s in range(32) for x in (0,1)),'little')
def tab(k):
    t=0
    for i in range(5):k,r=divmod(k,729);t|=local(r)<<i
    return t.to_bytes(64,'little')
def out(state,taps):return sum((state>>s&1)<<i for i,s in enumerate(taps))
def words_eval(k,words,taps):
    t=tab(k);zs=[out(i,taps) for i in range(32)];ys=[]
    for w in words:
        s=0
        for x in w:s=t[2*s+int(x)]
        ys.append(zs[s])
    return ys
def machine(k,taps):
    t=tab(k);states=[0];seen={0:0};m=[]
    for s in states:
        row=[]
        for x in (0,1):
            n=t[2*s+x]
            if n not in seen:seen[n]=len(states);states.append(n)
            row.append((out(n,taps),seen[n]))
        m.append(row)
    return m
def response(m,w):
    s=y=0
    for x in w:y,s=m[s][int(x)]
    return y
def prove(lanes,spec):
    # Each relation pairs one emitted machine with the reference machine.
    # A single common bad predicate is the disjunction of all word/bit disagreements.
    width=max(5,(len(spec)-1).bit_length())
    src=['(set-option :fp.engine datalog)',f'(define-sort S () (_ BitVec {width}))','(declare-rel bad ())','(declare-var s S)','(declare-var t S)','(declare-var u S)','(declare-var v S)','(declare-var y (_ BitVec 4))','(declare-var z (_ BitVec 4))']
    witness=None
    for i,(m,inds) in enumerate(lanes):
        pick=lambda v:out(v,inds)
        def triple(prefix,model,extract):
            for x in (0,1):
                fn=f'{prefix}{i}x{x}'
                src.append(f'(declare-rel {fn} (S S (_ BitVec 4)))')
                src.extend(f'(rule ({fn} (_ bv{a} {width}) (_ bv{r[x][1]} {width}) (_ bv{extract(r[x][0])} 4)))' for a,r in enumerate(model))
        triple('m',m,lambda v:v);triple('t',spec,pick)
        reset='#b00000' if width==5 else f'(_ bv0 {width})'
        reach=f'r{i}';src.extend([f'(declare-rel {reach} (S S))',f'(rule ({reach} {reset} {reset}))'])
        for x in (0,1):
            cond=f'({reach} s t) (m{i}x{x} s u y) (t{i}x{x} t v z)'
            src.extend([f'(rule (=> (and {cond}) ({reach} u v)))',f'(rule (=> (and {cond} (distinct y z)) bad))'])
        q=deque([(0,0,'')]);seen={(0,0)}
        while q:
            a,b,w=q.popleft()
            for x in (0,1):
                y,c=m[a][x];z,d=spec[b][x];word=w+str(x)
                if y!=pick(z):
                    if witness is None or (len(word),word)<(len(witness),witness):witness=word
                    q.clear();break
                if (c,d) not in seen:seen.add((c,d));q.append((c,d,word))
    src.append('(query bad)');raw='\n'.join(src)
    ans=subprocess.run([__import__('os').environ['R01_Z3'],'-in','-smt2'],input=raw,text=True,capture_output=True,check=True,timeout=4).stdout.strip()
    assert ans==('unsat' if witness is None else 'sat')
    return dict(result=ans,w=witness,query=hashlib.sha256(raw.encode()).hexdigest())

