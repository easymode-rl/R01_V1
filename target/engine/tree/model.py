from collections import deque
from pathlib import Path
from hashlib import sha256
from functools import lru_cache
import ctypes as ct
import json
import subprocess
import sys

D=Path(__file__).resolve().parent
ROOT=Path(__import__('os').environ['R01_RELEASE_CORE'])
S=ROOT/'R01/research/paid-action-margin/native-slot'
def pack(v):return json.dumps(v,separators=(',',':')).encode()
def read(p):return json.loads(p.read_bytes())
def save(p,v):p.write_bytes(pack(v))
def sha(p):return sha256(p.read_bytes()).hexdigest()
def digest(v):return sha256(pack(v)).hexdigest()

def digits(row,n):
    out=[]
    for _ in range(n):row,v=divmod(row,3);out.append(v-1)
    assert not row
    return out

def doc(k,m):
    d=[digits(row,m+len(k)) for row in k]
    return dict(thresholds=[0]*len(k),weights=[r[m:] for r in d],input_weights=[[r[j] for r in d] for j in range(m)])

def move(k,slot,m):
    cell,j=divmod(slot//2,m+len(k));p=3**j;v=k[cell]//p%3
    out=list(k);out[cell]+=(((v+1+slot%2)%3)-v)*p
    return tuple(out)

@lru_cache(40000)
def rowbits(row,m,n):
    # Bit planes of all state/symbol transitions. Kept independent of the JS evaluator.
    w=digits(row,m+n);a=1<<m
    b=bytes(int(sum(w[j] for j in range(m+n) if u>>j&1)>0) for u in range((1<<n)*a))
    return int.from_bytes(b,'little')

@lru_cache(8000)
def transitions(k,m):
    return sum(rowbits(r,m,len(k))<<j for j,r in enumerate(k)).to_bytes(1<<(len(k)+m),'little')

def machine(k,m):
    t=transitions(tuple(k),m);a=1<<m
    return [[(t[s*a+x]>>(len(k)-1),t[s*a+x]) for x in range(a)] for s in range(1<<len(k))]

def minimize(full):
    states=[0];seen={0}
    for s in states:
        for y,q in full[s]:
            if q not in seen:seen.add(q);states.append(q)
    partition={s:0 for s in states}
    while True:
        keys={};nxt={}
        for s in states:
            sig=tuple((y,partition[q]) for y,q in full[s])
            nxt[s]=keys.setdefault(sig,len(keys))
        if nxt==partition:break
        partition=nxt
    rep={partition[s]:s for s in states}
    order=[partition[0]];ids={order[0]:0};out=[]
    for part in order:
        row=[]
        for y,q in full[rep[part]]:
            c=partition[q]
            if c not in ids:ids[c]=len(order);order.append(c)
            row.append([y,ids[c]])
        out.append(row)
    return out

def response(spec,w):
    y=s=0
    for x in w:y,s=spec[s][x]
    return y

def prove(candidate,target,m):
    # All reachable equal-history pairs. The two transition relations are separately
    # encoded. The common symbol is a simultaneous m-bit input, never serialized.
    width=max(5,(max(len(candidate),len(target))-1).bit_length())
    src=['(set-option :fp.engine datalog)',f'(define-sort S () (_ BitVec {width}))',
         f'(define-sort X () (_ BitVec {m}))','(declare-rel bad ())','(declare-rel reach (S S))']
    for pre,mat in [('c',candidate),('t',target)]:
        src.append(f'(declare-rel {pre} (S X S (_ BitVec 1)))')
        for i,row in enumerate(mat):
            for x,(y,q) in enumerate(row):
                src.append(f'(rule ({pre} (_ bv{i} {width}) (_ bv{x} {m}) (_ bv{q} {width}) #b{y}))')
    src+=['(declare-var s S)','(declare-var t0 S)','(declare-var u S)','(declare-var v S)','(declare-var x X)',
          '(declare-var y (_ BitVec 1))','(declare-var z (_ BitVec 1))',f'(rule (reach (_ bv0 {width}) (_ bv0 {width})))',
          '(rule (=> (and (reach s t0) (c s x u y) (t t0 x v z)) (reach u v)))',
          '(rule (=> (and (reach s t0) (c s x u y) (t t0 x v z) (distinct y z)) bad))','(query bad)']
    smt='\n'.join(src)
    verdict=subprocess.run([__import__('os').environ['R01_Z3'],'-in','-smt2'],input=smt,text=True,capture_output=True,check=True,timeout=4).stdout.strip()
    q=deque([(0,0,())]);seen={(0,0)};w=None
    while q and w is None:
        a,b,path=q.popleft()
        for x,((y,c),(z,d)) in enumerate(zip(candidate[a],target[b],strict=True)):
            if y!=z:w=list(path+(x,));break
            if (c,d) not in seen:seen.add((c,d));q.append((c,d,path+(x,)))
    assert verdict==('unsat' if w is None else 'sat')
    return dict(result=verdict,w=w,smt=sha256(smt.encode()).hexdigest())

def native_init():
    sys.path.insert(0,str(S/'cegis-msg0292'))
    from setup292 import live
    return live.load_native_executor(live.IDE/'windows/native/rbc_sparse_executor.dll')[0]

def body(lib,k,m,reset=False):
    from ide_component_discovery import NativeSparseNetwork
    from shadow_chooser import sparse_args
    d=doc(k,m)
    if reset:d['input_weights'].append([-1-sum(max(0,w) for w in row) for row in d['weights']])
    net=NativeSparseNetwork(lib,d)
    return net,sparse_args(net)

def native_machine(lib,k,m):
    net,args=body(lib,k,m);a=1<<m
    ins=[(ct.c_uint8*m)(*[(x>>j)&1 for j in range(m)]) for x in range(a)]
    n=len(k);out=(ct.c_uint8*n)();rows=[]
    for s in range(1<<len(k)):
        initial=(ct.c_uint8*n)(*[(s>>j)&1 for j in range(n)]);row=[]
        for x in range(a):
            assert lib.rbc_sparse_run_sequence(n,m,1,*args,initial,ins[x],out)==0
            row.append((out[n-1],sum(b<<j for j,b in enumerate(out))))
        rows.append(row)
    return rows
