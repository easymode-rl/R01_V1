from logic import *
import re
def check(i,candidate,ops,timeout):
    start=perf_counter();private=read(D/'private'/f'{i}.json') 
    if "machine" in private:
        from flatproof import flatcheck
        return flatcheck(private['machine'],private['channel'],candidate,ops,timeout)
    rt=private['tabs'];ro=private['ops'];paths=[]
    lines=['(set-logic QF_UF)'];left=[];right=[]
    for j,(ref,can) in enumerate(zip(rt,candidate,strict=True)):
        queue=[(0,0)];history={(0,0):[]};ways={}
        for r,c in queue:
            for x,((y,u),(z,v)) in enumerate(zip(ref[r],can[c])):
                w=history[r,c]+[x];ways.setdefault((y,z),w)
                if (u,v) not in history:history[u,v]=w;queue.append((u,v))
        paths.append(ways);a,b=f'a{j}',f'b{j}';left.append(a);right.append(b)
        lines += [f'(declare-const {a} Bool)',f'(declare-const {b} Bool)','(assert '+expr(sum(1<<(y+2*z) for y,z in ways),a,b)+')']
    lines+=['(assert (xor '+term(left,ro)+' '+term(right,ops)+'))','(check-sat)']
    smt='\n'.join(lines);z=z3src(smt,timeout)
    if z['result']!='sat':return z
    model=smt+'\n(get-value ('+' '.join(left+right)+'))'
    st=perf_counter()
    try:
        m=subprocess.run([__import__('os').environ['R01_Z3'],'-in','-smt2'],input=model.encode(),capture_output=True,check=True,timeout=max(.01,timeout-(st-start))).stdout.decode()
    except subprocess.TimeoutExpired:return dict(result='unknown',reason='model timeout',z3_seconds=z['z3_seconds']+perf_counter()-st)
    z['z3_seconds']+=perf_counter()-st;vals={k:int(v=='true') for k,v in re.findall(r'\(([ab]\d+) (true|false)\)',m)}
    words=[p[vals[a],vals[b]] for p,a,b in zip(paths,left,right)]
    n=max(map(len,words));w=[sum((local[t-n+len(local)] if t>=n-len(local) else 0)<<(2*j) for j,local in enumerate(words)) for t in range(n)]
    while digest(w) in read(D/'exclude.json')[i]:w=[0]+w
    y=small_tree(rt,ro,w);assert y!=small_tree(candidate,ops,w)
    z.update(w=w,label=y);return z
if __name__=='__main__':
    q=json.load(sys.stdin);i=int(sys.argv[1])
    if q['arm']=='mono':
        from monoproof import mono_proof
        result=mono_proof(i,q['key'],q['timeout'])
    else:result=check(i,q['tabs'],q['ops'],q['timeout'])
    print(json.dumps(result))
