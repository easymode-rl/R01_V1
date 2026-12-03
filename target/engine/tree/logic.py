from model import *
from itertools import product
from time import perf_counter
OPS=(8,14,6,2)
NODES=[(2*a,2) for a in range(4)]+[(0,4),(4,4),(0,8)]
def gate(op,a,b):return op>>(a+2*b)&1
def merge(bits,ops):
    layer=list(bits);k=0
    while len(layer)>1:
        layer=[gate(ops[k+j],layer[2*j],layer[2*j+1]) for j in range(len(layer)//2)];k+=len(layer)
    return layer[0]
def small_tree(tabs,ops,w):
    bits=[response(t,[(x>>(2*a))&3 for x in w]) for a,t in enumerate(tabs)]
    return merge(bits,ops)
def ctxword(w,lo,width,c,shifts):
    mask=(1<<lo)-1
    return [(c^s)&mask | (x<<lo) | (((c^s)&~mask)<<width) for x,s in zip(w,shifts)]
def drawbanks(rng,n,width,lengths,seen):
    out=[]
    while len(out)<n:
        w=tuple(rng.randrange(1<<width) for _ in range(rng.choice(lengths)))
        if w not in seen:out.append(list(w));seen.add(w)
    return out
def z3src(smt,timeout):
    st=perf_counter()
    try:
        out=subprocess.run([__import__('os').environ['R01_Z3'],'-in','-smt2'],input=smt.encode(),capture_output=True,check=True,timeout=max(.01,timeout))
        verdict=out.stdout.decode().strip().splitlines()[0]
    except subprocess.TimeoutExpired:verdict='unknown'
    assert verdict in ('sat','unsat','unknown'),verdict
    return dict(result=verdict,z3_seconds=perf_counter()-st,certificate=sha256(smt.encode()).hexdigest())
def expr(op,a,b):
    terms=['(and '+(a if j&1 else '(not '+a+')')+' '+(b if j&2 else '(not '+b+')')+')' for j in range(4) if op>>j&1]
    return '(or '+' '.join(terms)+')'
def term(names,ops):
    vals=list(names);k=0
    while len(vals)>1:
        vals=[expr(ops[k+j],vals[2*j],vals[2*j+1]) for j in range(len(vals)//2)];k+=len(vals)
    return vals[0]
def relations(refs,cands):
    # Exact local equal-input synchronous product. Reset is a zero-input self-loop,
    # so any finite local witness can be aligned to a common length by a zero prefix.
    out=[];sizes=[]
    for ref,cand in zip(refs,cands,strict=True):
        states=[(0,0)];seen=set(states);bits=set()
        assert ref[0][0][1]==cand[0][0][1]==0
        for r,c in states:
            for (y,r1),(z,c1) in zip(ref[r],cand[c],strict=True):
                bits.add((y,z))
                if (r1,c1) not in seen:states.append((r1,c1));seen.add((r1,c1))
        out.append(sorted(bits));sizes.append(len(seen))
    return out,sizes
def allhistory(refs,cands,refops,ops,timeout=5):
    rel,st=relations(refs,cands);lines=['(set-logic QF_UF)'];r=[];c=[]
    for j,allowed in enumerate(rel):
        a,b=f'a{j}',f'b{j}';r.append(a);c.append(b)
        lines += [f'(declare-const {a} Bool)',f'(declare-const {b} Bool)']
        allowedop=sum(1<<(x+2*y) for x,y in allowed)
        lines.append('(assert '+expr(allowedop,a,b)+')')
    lines+=['(assert (xor '+term(r,refops)+' '+term(c,ops)+'))','(check-sat)']
    ans=z3src('\n'.join(lines),timeout);ans['local_pairs']=st
    return ans
def mono_y(key,w):
    rows=[digits(k,13) for k in key];s=0
    for x in w:
        u=x|(s<<8);s=sum(int(sum(v for j,v in enumerate(row) if u>>j&1)>0)<<a for a,row in enumerate(rows))
    return sum(((s>>j)&1)<<i for i,j in enumerate((4,3,2,1)))
