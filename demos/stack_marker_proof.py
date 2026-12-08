"""Track a stack marker even when other bits cover it."""


from collections import deque
from itertools import product

from .stack_dual_proof import alphabet, conj, disj, neg, network, ref, value
from .stack_runtime import dual_step as raw_step


PROJECT=(0,1,1,2)


def successors(view,op,enabled):
    if not enabled or op==0:
        return (view,)
    if op==1:
        return ((0,),(0,1),(2,3),(0,1,2,3))[view]
    if op==2:
        return (2,) if view>=2 else (1,)
    return (3,)


def closure(key,ports):
    start=(0,0,0,0)
    seen={start}
    queue=deque([start])
    while queue:
        p,h,a,b=queue.popleft()
        oa,ob=PROJECT[a],PROJECT[b]
        for token in alphabet(2,p):
            stop,new_p,_=ref(2,p,token,oa,ob,(0,0))
            if stop:
                continue
            action=raw_step(key,token|(oa<<3)|(ob<<5)|(h<<7),2)
            for aa,bb in product(successors(a,action>>2&3,ports&1),successors(b,action>>4&3,ports&2)):
                node=(new_p,action&3,aa,bb)
                if node not in seen:
                    seen.add(node)
                    queue.append(node)
    return seen


def count_miter(key,ports):
    states=closure(key,ports)
    checks=[]
    for p,h,a,b in sorted(states):
        for token in alphabet(2,p):
            stop,next_p,expect=ref(2,p,token,PROJECT[a],PROJECT[b],(0,0))
            claim=[]
            for k,v in expect.items():
                options=v if isinstance(v,tuple) else (v,)
                if k in ('A','B'):
                    bit,old=(1,a) if k=='A' else (2,b)
                    if not old and 0 in options:
                        options=(*options,1)
                    if not ports&bit:
                        claim.append('true' if 0 in options else 'false')
                        continue
                claim.append(disj(*(value(k,n) for n in options)))
            if not stop:
                for oa,ob in product(range(4),repeat=2):
                    choices=list(product(successors(a,oa,ports&1),successors(b,ob,ports&2)))
                    hs=[value('next_h',n) for n in range(4) if all((next_p,n,aa,bb) in states for aa,bb in choices)]
                    if len(hs)<4:
                        claim.append(f'(=> {conj(value("A",oa),value("B",ob))} {disj(*hs)})')
            guard=(value('phase',p),value('h',h),value('shape_a',a),value('shape_b',b),value('token',token))
            checks.append(conj(*guard,neg(conj(*claim))))
    raw=network(key,2)+['(declare-const shape_a Int)','(declare-const shape_b Int)']
    for sensor in ('a','b'):
        raw.append('(assert '+disj(*(conj(value('shape_'+sensor,i),value(sensor,v)) for i,v in enumerate(PROJECT)))+')')
    raw.extend(['(assert '+disj(*checks)+')','(check-sat)'])
    data=('\n'.join(raw)+'\n').encode()
    return data, sorted(states)


def marker_depth_script():
    rows=['(declare-const size Int)','(declare-const ones Int)','(declare-const top Int)',
          '(declare-const tail Int)','(declare-const op Int)',
          '(define-fun legal ((n Int) (k Int) (t Int)) Bool (and (>= n 0) (>= k 0) (<= k n) '
          '(or (and (= n 0) (= t 0)) (and (> n 0) (or (and (= t 1) (> k 0)) (and (= t 0) (< k n)))))))',
          '(define-fun shape ((n Int) (k Int) (t Int)) Int (ite (= n 0) 0 (ite (= t 1) 3 (ite (= k 0) 1 2))))',
          '(assert (and (legal size ones top) (>= op 0) (<= op 3)))',
          '(define-fun n () Int (+ size (ite (>= op 2) 1 (ite (and (= op 1) (> size 0)) (- 1) 0))))',
          '(define-fun k () Int (+ ones (ite (= op 3) 1 (ite (and (= op 1) (> size 0)) (- top) 0))))',
          '(define-fun t () Int (ite (= n 0) 0 (ite (>= op 2) (- op 2) (ite (= op 1) tail top))))',
          '(assert (legal n k t))','(define-fun old () Int (shape size ones top))',
          '(define-fun new () Int (shape n k t))']
    wrong=[]
    for view,op in product(range(4),repeat=2):
        wrong.append(conj(value('old',view),value('op',op),
                          neg(disj(*(value('new',n) for n in successors(view,op,True))))))
    rows.extend(['(assert '+disj(*wrong)+')','(check-sat)'])
    raw=('\n'.join(rows)+'\n').encode()
    return raw
