"""Inductive step checks for the single-stack circuits."""


from collections import deque

from .stack_runtime import single_step as raw_step


VARS=('phase','memory','typebit','closing','eos','empty','top')
OPS=('op0','op1')


def s_and(*xs):
    return 'true' if not xs else '(and '+' '.join(xs)+')'


def s_or(*xs):
    return 'false' if not xs else '(or '+' '.join(xs)+')'


def s_not(x):
    return f'(not {x})'


def lit(name,val):
    return name if val else s_not(name)


def context(h,view,symbol,enabled):
    return symbol | (int(not view or not enabled)<<3) | ((view==2 and enabled)<<4) | (h<<5)


def alphabet(task,phase):
    if task==0:
        return (0,2,4)
    if task==1:
        return (0,1,2,3,4)
    return (0,) if phase else (0,1,4)


def physical(view,op,enabled,phase=0,marker=None):
    if not enabled or op==0:
        return (view,)
    if op==1:
        # A pop can expose either bit or empty. All depths are covered by this projection.
        if marker is not None:
            ordinary=2-marker
            if phase:
                return (ordinary,marker+1) if view==ordinary else (0,)
            return (0,ordinary) if view else (0,)
        return (0,1,2) if view else (0,)
    return (op-1,)


def reference(task,view,phase,token,polarity,marker=None):
    """Return terminal flag, next phase, and reference's per-step obligations."""
    if task<2:
        if token==4:
            return True,phase,{'done':1,'value':int(not phase and not view)}
        expected={'done':0}
        if marker is not None:
            ordinary=3-marker
            if not token&2:
                expected['ops']=(ordinary,)
            elif phase and view==marker+1:
                expected['ops']=(0,)
            elif view:
                expected['ops']=(1,)
            else:
                expected['ops']=(2+marker,)
            return False,int(phase or bool(token&2 and not view)),expected
        if phase:
            return False,1,expected
        typ=token&1
        if token&2:
            healthy=view!=0 and (task==0 or (view-1)^polarity==typ)
            if healthy:
                expected['ops']=(1,)
            return False,int(not healthy),expected
        expected['ops']=(2,3) if task==0 else (2+(typ^polarity),)
        return False,0,expected
    if phase:
        if not view:
            return True,1,{'done':1}
        return False,1,{'done':0,'ops':(1,),'emit':1,'value':(view-1)^polarity}
    if token==4:
        return False,1,{'done':0,'ops':(0,),'emit':0}
    return False,0,{'done':0,'ops':(2+(token^polarity),),'emit':0}


def reachable(task,key,enabled,polarity,marker=None):
    initial=(0,0,0)
    seen={initial}
    queue=deque([initial])
    while queue:
        phase,h,view=queue.popleft()
        for token in alphabet(task,phase):
            stop,next_phase,expected=reference(task,view,phase,token,polarity,marker)
            if stop:
                continue
            nxt=raw_step(key,context(h,view,token,enabled))
            for successor in physical(view,(nxt>>1)&3,enabled,phase,marker):
                state=(next_phase,nxt&1,successor)
                if state not in seen:
                    seen.add(state)
                    queue.append(state)
    return sorted(seen)


def smt_graph(key,enabled):
    source=['typebit','closing','eos','empty' if enabled else 'true','top' if enabled else 'false',
            'memory','f0','f1']
    lines=[]
    for i,name in enumerate(('f0','f1','next_memory','op0','op1','value','emit','done')):
        row=key[9*i:9*i+9]
        signed=lambda n:str(n) if n>=0 else f'(- {-n})'
        terms=[f'(ite {pin} {signed(w)} 0)' for w,pin in zip(row[:-1],source,strict=True) if w]
        weight='(+ 0 '+' '.join(terms)+')' if terms else '0'
        lines.append(f'(define-fun {name} () Bool (> {weight} {signed(row[-1])}))')
    return lines


def op_expr(op):
    return s_and(*(lit(pin,(op>>i)&1) for i,pin in enumerate(OPS)))


def miter(task,key,enabled,polarity,marker=None):
    states=reachable(task,key,enabled,polarity,marker)
    assert (0,0,0) in states
    clauses=[]
    for phase,h,view in states:
        for token in alphabet(task,phase):
            raw=(phase,h,token&1,(token>>1)&1,(token>>2)&1,view==0,view==2)
            stop,next_phase,expected=reference(task,view,phase,token,polarity,marker)
            if marker is not None:
                proper=view in ((marker+1,2-marker) if phase else (0,2-marker))
                if not proper:
                    expected=dict(expected,shape=0)
            required=[]
            for name,bits in expected.items():
                if name=='ops':
                    required.append(s_or(*(op_expr(op) for op in bits)) if enabled else ('true' if 0 in bits else 'false'))
                else:
                    required.append(lit(name,bits))
            if not stop:
                for op in range(4):
                    destinations=physical(view,op,enabled,phase,marker)
                    legal=[lit('next_memory',nxt) for nxt in (0,1)
                           if all((next_phase,nxt,to) in states for to in destinations)]
                    required.append(f'(=> {op_expr(op)} {s_or(*legal)})')
            clauses.append(s_and(*(lit(name,bit) for name,bit in zip(VARS,raw,strict=True)),
                                 s_not(s_and(*required))))
    raws=[*(f'(declare-const {name} Bool)' for name in VARS),*smt_graph(key,enabled),
          '(define-fun shape () Bool true)','(assert '+s_or(*clauses)+')','(check-sat)']
    return '\n'.join(raws).encode()+b'\n',states


def depth_script(marker):
    """Check the stack-view projection against integer depth with no upper bound."""
    base=['(declare-const n Int)','(declare-const op Int)','(declare-const invalid Bool)',
          '(declare-const top_bit Bool)','(declare-const tail_bit Bool)',
          '(assert (and (>= n 0) (>= op 0) (<= op 3)))',
          '(define-fun next_n () Int (+ n (ite (>= op 2) 1 (ite (and (= op 1) (> n 0)) (- 1) 0))))']
    if marker is None:
        base+=['(define-fun view () Int (ite (= n 0) 0 (ite top_bit 2 1)))',
               '(define-fun next_top () Bool (ite (>= op 2) (= op 3) (ite (= op 1) tail_bit top_bit)))',
               '(define-fun next_view () Int (ite (= next_n 0) 0 (ite next_top 2 1)))']
    else:
        ordinary,marker_view=2-marker,marker+1
        base+=[f'(define-fun view () Int (ite (= n 0) 0 (ite (and invalid (= n 1)) {marker_view} {ordinary})))',
               '(assert (=> invalid (> n 0)))',
               f'(assert (=> (>= op 2) (or (= op {3-marker}) (and (not invalid) (= n 0) (= op {2+marker})))))',
               f'(assert (not (and invalid (= view {marker_view}) (= op 1))))',
               f'(define-fun next_invalid () Bool (or invalid (and (= n 0) (= op {2+marker}))))',
               f'(define-fun next_view () Int (ite (= next_n 0) 0 (ite (and next_invalid (= next_n 1)) {marker_view} {ordinary})))']
    wrong=[]
    for phase in (0,1):
        for view in range(3):
            for op in range(4):
                allowed=physical(view,op,True,phase,marker)
                wrong.append(s_and(lit('invalid',phase),f'(= view {view})',f'(= op {op})',
                                   s_not(s_or(*(f'(= next_view {out})' for out in allowed)))))
    base+=['(assert '+s_or(*wrong)+')','(check-sat)']
    raw=('\n'.join(base)+'\n').encode()
    return raw
