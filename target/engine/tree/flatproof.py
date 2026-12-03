"""All-history product for a flat eight-input Mealy target and four learned leaves."""
from logic import *
from collections import deque

def flatcheck(ref,channel,tabs,ops,timeout):
    start=perf_counter()
    width=max(1,(len(ref)-1).bit_length())
    widths=[max(1,(len(t)-1).bit_length()) for t in tabs]
    bs=lambda n:f'(_ BitVec {n})'
    lit=lambda v,n:f'(_ bv{v} {n})'
    sorts=[width]+widths
    lines=['(set-option :fp.engine datalog)','(declare-rel bad ())','(declare-rel reach ('+' '.join(map(bs,sorts))+'))']
    for j,n in enumerate(sorts):
        xwidth=8 if j==0 else 2
        lines.extend([f'(declare-rel edge{j} ({bs(n)} {bs(xwidth)} {bs(n)} Bool))',f'(declare-var a{j} {bs(n)})',f'(declare-var b{j} {bs(n)})',f'(declare-var y{j} Bool)'])
        for s,row in enumerate(([ref]+tabs)[j]):
            for x,(y,q) in enumerate(row):
                bit=(y>>channel)&1 if j==0 else y
                lines.append(f'(rule (edge{j} {lit(s,n)} {lit(x,xwidth)} {lit(q,n)} {str(bool(bit)).lower()}))')
    lines+=['(declare-var x (_ BitVec 8))','(rule (reach '+' '.join(lit(0,n) for n in sorts)+'))']
    rel='(and (reach a0 a1 a2 a3 a4) (edge0 a0 x b0 y0) '+' '.join(f'(edge{j} a{j} ((_ extract {2*j-1} {2*j-2}) x) b{j} y{j})' for j in range(1,5))+')'
    lines.extend(['(rule (=> '+rel+' (reach b0 b1 b2 b3 b4)))','(rule (=> (and '+rel+' (xor y0 '+term(['y1','y2','y3','y4'],ops)+')) bad))','(query bad)'])
    z=z3src('\n'.join(lines),timeout-(perf_counter()-start))
    if z['result']!='sat':return z
    queue=deque([((0,0,0,0,0),[])]);seen={(0,0,0,0,0)}
    while queue and perf_counter()-start<timeout:
        states,path=queue.popleft()
        for x,(v,s) in enumerate(ref[states[0]]):
            steps=[tab[q][(x>>(2*j))&3] for j,(tab,q) in enumerate(zip(tabs,states[1:]))]
            y=(v>>channel)&1
            if y!=merge([k for k,q in steps],ops):return dict(z,w=path+[x],label=y)
            other=(s,*(q for k,q in steps))
            if other not in seen:seen.add(other);queue.append((other,path+[x]))
    return dict(result='unknown',reason='counterexample extraction timed out')
