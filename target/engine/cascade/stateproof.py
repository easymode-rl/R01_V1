"""Inductive all-history miter for a flat or factored stateful black-box reference."""
import hashlib,math,subprocess,time
def integer(v,width):return f'(_ bv{v} {width})'
def lookup(values,selector,width):
    if len(set(values))==1:return values[0]
    half=len(values)//2
    return (f'(ite (= ((_ extract {width-1} {width-1}) {selector}) #b1) '
            f'{lookup(values[half:],selector,width-1)} {lookup(values[:half],selector,width-1)})')
def certify(chain,c,states,folder,until):
    from cell import Z3
    from oracle import step
    ids={s:j for j,s in enumerate(states)}
    n=len(chain);w=max(1,(len(ids)-1).bit_length());R=f'(_ BitVec {w})';Q=f'(_ BitVec {n})'
    lines=['(set-option :fp.engine spacer)'];outs=[];nexts=[]
    for s in ids:
        if until is not None and time.perf_counter()>=until:return dict(verdict='unknown')
        row=[step(s,x) for x in range(256)]
        outs.append(lookup(['true' if y>>c&1 else 'false' for y,_ in row],'x',8))
        nexts.append(lookup([integer(ids[nextstate],w) for _,nextstate in row],'x',8))
    for name,vals,kind in [('spec',outs,'Bool'),('advance',nexts,R)]:
        vals=vals+[vals[0]]*((1<<w)-len(ids))
        lines.append(f'(define-fun {name} ((s {R})(x (_ BitVec 8))) {kind} {lookup(vals,"s",w)})')
    bits=[];output=None
    for j,(op,key) in enumerate(chain):
        pins=[f'(= ((_ extract {i} {i}) x) #b1)' for i in range(8)]+[f'(= ((_ extract {j} {j}) q) #b1)']
        literals=[pin if v>0 else f'(not {pin})' for pin,v in zip(pins,key[:9]) for _ in range(abs(v))]
        need=1+key[9]+sum(-v for v in key[:9] if v<0)
        expr='true' if need<=0 else 'false' if need>len(literals) else f'((_ at-least {need}) '+' '.join(literals)+')'
        bits.append(f'(ite {expr} #b1 #b0)')
        new=f'(= ((_ extract {j} {j}) r) #b1)'
        output=new if j==0 else {8:f'(and {output} {new})',14:f'(or {output} {new})',6:f'(xor {output} {new})',2:f'(and {output} (not {new}))'}[op]
    packed=bits[0] if n==1 else '(concat '+' '.join(bits[::-1])+')'
    lines += [f'(define-fun move ((q {Q})(x (_ BitVec 8))) {Q} {packed})',f'(define-fun act ((r {Q})) Bool {output})',
        f'(declare-rel reach ({Q} {R}))',f'(declare-var q {Q})',f'(declare-var s {R})','(declare-var x (_ BitVec 8))','(declare-rel bad ())',
        f'(rule (reach {integer(0,n)} {integer(0,w)}))','(rule (=> (reach q s) (reach (move q x) (advance s x))))','(rule (=> (and (reach q s) (xor (act (move q x)) (spec s x))) bad))','(query bad)']
    raw='\n'.join(lines)+'\n';left=None if until is None else max(.001,until-time.perf_counter())
    try:r=subprocess.run([str(Z3),'-in'],input=raw,text=True,capture_output=True,check=True,timeout=left)
    except subprocess.TimeoutExpired:return dict(verdict='unknown')
    if r.stdout.strip()=='unknown':return dict(verdict='unknown')
    if r.stdout.strip()!='unsat':raise RuntimeError('Reachability enumeration and independent Z3 miter disagree.')
    h=hashlib.sha256(raw.encode()).hexdigest();folder.mkdir(exist_ok=True,parents=True);(folder/(h+'.smt2')).write_text(raw)
    return dict(verdict='unsat',w=[],sha256=h,label=None)
