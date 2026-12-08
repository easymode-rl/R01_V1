"""Inductive two-stack step and termination checks."""


from collections import deque
from itertools import product

from .stack_runtime import dual_step as raw_step


EOS=4
SEP=3


def form(op,items,empty):
    return f'({op} '+ ' '.join(items)+')' if items else empty


def conj(*items):return form('and',items,'true')


def disj(*items):return form('or',items,'false')


def neg(item):return f'(not {item})'


def value(name,k):return f'(= {name} {k})'


def alphabet(task,phase):
    if task==0:
        return (0,1,EOS) if phase==0 else (EOS,)
    if task==1:
        return (0,1,SEP) if phase==0 else (SEP,) if phase==1 else (0,1,EOS)
    return (0,1,2,EOS)


def updated(view,op,powered):
    if not powered or not op:
        return (view,)
    if op==1:
        return (0,1,2) if view else (0,)
    return (op-1,)


def ref(task,phase,token,a,b,codes):
    pa,pb=codes
    if task==0:
        if token!=EOS:
            return False,0,dict(A=2+(token^pa),B=0,done=0,emit=0)
        if a:
            bit=(a-1)^pa
            return False,1,dict(A=1,B=2+(bit^pb),done=0,emit=0)
        if b:
            return False,1,dict(A=0,B=1,done=0,emit=1,value=(b-1)^pb)
        return True,1,dict(done=1)
    if task==1:
        if token==SEP:
            if a:
                bit=(a-1)^pa
                return False,None,dict(A=1,B=2+(bit^pb),done=0)
            return False,2,dict(A=0,B=0,done=0)
        if token==EOS:
            return True,phase,dict(done=1,value=int(phase==2 and not a and not b))
        if phase==0:
            return False,0,dict(A=2+(token^pa),B=0,done=0)
        if phase==2 and b and (b-1)^pb==token:
            return False,2,dict(A=0,B=1,done=0)
        return False,3,dict(done=0)
    if token==EOS:
        return True,phase,dict(done=1,value=int(phase==3 and not a and not b))
    if token==0 and phase in (0,1):
        return False,1,dict(A=(2,3),B=0,done=0)
    if token==1 and phase in (1,2) and a:
        return False,2,dict(A=1,B=(2,3),done=0)
    if token==2 and phase in (2,3) and not a and b:
        return False,3,dict(A=0,B=1,done=0)
    return False,4,dict(done=0)


def nextphase(expected,a):
    return expected if expected is not None else 1 if a else 2


def input_panel(task,phase,b,codes,valid_only):
    if valid_only and task==1 and phase==2:
        return (((b-1)^codes[1]),) if b else (EOS,)
    return alphabet(task,phase)


def reachable(task,key,ports,codes,valid_only=False):
    init=(0,0,0,0)
    out={init}
    work=deque([init])
    while work:
        phase,h,a,b=work.popleft()
        for token in input_panel(task,phase,b,codes,valid_only):
            stop,new_phase,pins=ref(task,phase,token,a,b,codes)
            if stop:
                continue
            action=raw_step(key,token|(a<<3)|(b<<5)|(h<<7),task)
            for na,nb in product(updated(a,(action>>2)&3,ports&1),updated(b,(action>>4)&3,ports&2)):
                q=(nextphase(new_phase,na),action&3,na,nb)
                if q not in out:
                    out.add(q)
                    work.append(q)
    return sorted(out)


def network(key,task):
    regs=('token','h','a','b','phase')
    lines=[f'(declare-const {name} Int)' for name in regs]
    s=[value('token',i) for i in range(5)]+[value('a',0),value('a',2),value('b',0),value('b',2),
        '(= (mod h 2) 1)','(>= h 2)']
    for i in range(10):
        row=key[i*21:i*21+21]
        integer=lambda k: str(k) if k>=0 else f'(- {-k})'
        terms=[f'(ite {pin} {integer(w)} 0)' for pin,w in zip(s,row) if w]
        score=form('+',['0',*terms],'0')
        lines.append(f'(define-fun y{i} () Bool (> {score} {integer(row[20])}))')
        s.append(f'y{i}')
    alo,ahi,blo,bhi=key[210:]
    lines+=[f'(define-fun A () Int (+ (ite y{ahi} 2 0) (ite y{alo} 1 0)))',
            f'(define-fun B () Int (+ (ite y{bhi} 2 0) (ite y{blo} 1 0)))',
            '(define-fun done () Int (ite y9 1 0))','(define-fun value () Int (ite y8 1 0))',
            f"(define-fun emit () Int (ite {'y3' if task==0 else 'false'} 1 0))",
            f"(define-fun next_h () Int (+ (ite y2 1 0) (ite {'false' if task==0 else 'y3'} 2 0)))"]
    return lines


def miter(task,key,ports,codes,valid_only=False):
    closure=reachable(task,key,ports,codes,valid_only)
    rules=[]
    for phase,h,a,b in closure:
        for token in input_panel(task,phase,b,codes,valid_only):
            stop,new_phase,expected=ref(task,phase,token,a,b,codes)
            required=[]
            for name,desired in expected.items():
                desired=desired if isinstance(desired,tuple) else (desired,)
                if name in ('A','B') and (a if name=='A' else b)==0 and 0 in desired:
                    # Empty POP is a no-op on this physical port.
                    desired=(*desired,1)
                if name in ('A','B') and not (ports&(1 if name=='A' else 2)):
                    required.append('true' if 0 in desired else 'false')
                else:
                    required.append(disj(*(value(name,k) for k in desired)))
            if not stop:
                for op_a,op_b in product(range(4),repeat=2):
                    futures=list(product(updated(a,op_a,ports&1),updated(b,op_b,ports&2)))
                    possible=[value('next_h',j) for j in range(2 if task==0 else 4) if
                              all((nextphase(new_phase,na),j,na,nb) in closure for na,nb in futures)]
                    if len(possible)<(2 if task==0 else 4):
                        guard=conj(value('A',op_a),value('B',op_b))
                        required.append(f'(=> {guard} {disj(*possible)})')
            guard=[value(k,v) for k,v in zip(('phase','h','a','b','token'),(phase,h,a,b,token),strict=True)]
            rules.append(conj(*guard,neg(conj(*required))))
    raw=network(key,task)+['(assert '+disj(*rules)+')','(check-sat)']
    return ('\n'.join(raw)+'\n').encode(),closure


def depth_script():
    # A legal pop exposes either previous stack element or empty, independently of the other stack.
    terms=[]
    for label in ('a','b'):
        terms += [f'(declare-const {label} Int)',f'(declare-const op{label} Int)',
                  f'(declare-const top{label} Int)',f'(declare-const tail{label} Int)',
                  f'(assert (and (>= {label} 0) (>= op{label} 0) (<= op{label} 3) '
                  f'(>= top{label} 1) (<= top{label} 2) (>= tail{label} 1) (<= tail{label} 2)))',
                  f'(define-fun view{label} () Int (ite (= {label} 0) 0 top{label}))',
                  f'(define-fun n{label} () Int (+ {label} (ite (>= op{label} 2) 1 '
                  f'(ite (and (= op{label} 1) (> {label} 0)) (- 1) 0))))',
                  f'(define-fun v{label} () Int (ite (= n{label} 0) 0 '
                  f'(ite (>= op{label} 2) (- op{label} 1) (ite (= op{label} 1) tail{label} top{label}))))']
    wrong=[]
    for label in ('a','b'):
        for v,op in product(range(3),range(4)):
            wrong.append(conj(value('view'+label,v),value('op'+label,op),
                              neg(disj(*(value('v'+label,new) for new in updated(v,op,True))))))
    # With no new input, 2*A+B decreases on either a paired transfer or an emission pop.
    wrong.append(conj('(or (and (> a 0) (= opa 1) (>= opb 2)) '
                      '(and (= a 0) (> b 0) (= opa 0) (= opb 1)))',
                      '(>= (+ (* 2 na) nb) (+ (* 2 a) b))'))
    raw=('\n'.join(terms+['(assert '+disj(*wrong)+')','(check-sat)'])+'\n').encode()
    return raw
