import online_guard
"""Post-stream black-box equivalence service. Answers contain only verdicts and concrete mismatches."""
from pathlib import Path
import sys,subprocess,json,time,hashlib,gzip
D=Path(__file__).resolve().parent;sys.path[:0]=[str(D/'lib')]
from panel import plant,policy
from finite import machine
from cell import Z3,predict
def check(name,chains,folder,deadline):
 tables=[machine(ch) for ch in chains];states=[(0,0,0,0,0)];index={states[0]:0};parents=[None];lines=[];bad=[{} for _ in chains]
 edges=[];first=[None]*4
 for i,(s,*q) in enumerate(states):
  if time.perf_counter()>deadline-.04:return None
  dest=set()
  for e in range(16):
   x=e+16*s;step=[t[u][x] for u,t in zip(q,tables)];y=sum((j&1)<<c for c,j in enumerate(step));target=policy(name,e,s)
   for c in range(4):
    if ((y^target)>>c)&1:
     bad[c][i]=True
     if first[c] is None:
      path=[x];j=i
      while j:j,p=parents[j];path.append(p)
      first[c]=[path[::-1],(target>>c)&1]
   key=(plant(name,e,s,y),*(j>>1 for j in step))
   j=index.get(key)
   if j is None:j=len(states);states.append(key);parents.append((i,x));index[key]=j
   dest.add(j)
  edges.append(dest)
 width=max(1,(len(states)-1).bit_length());bv=lambda i:f'(_ bv{i} {width})'
 lines=['(set-logic HORN)','(set-option :fp.engine datalog)',f'(declare-rel R ((_ BitVec {width})))',f'(rule (R {bv(0)}))']
 for i,row in enumerate(edges):
  for j in sorted(row):lines.append(f'(rule (=> (R {bv(i)}) (R {bv(j)})))')
 for c in range(4):
  lines.append(f'(declare-rel bad{c} ())')
  for i in bad[c]:lines.append(f'(rule (=> (R {bv(i)}) bad{c}))')
 lines += [f'(query bad{c})' for c in range(4)]
 raw=('\n'.join(lines)+'\n').encode();folder.mkdir();(folder/'reachable.smt2.gz').write_bytes(gzip.compress(raw,mtime=0))
 timeout=deadline-time.perf_counter()-.015
 if timeout<=0:return None
 try:r=subprocess.run([str(Z3),'-in'],input=raw,capture_output=True,check=True,timeout=timeout)
 except subprocess.TimeoutExpired:return None
 verdicts=r.stdout.decode().split()
 assert verdicts==['sat' if w else 'unsat' for w in first],verdicts
 for c,w in enumerate(first):
  if w:
   path,label=w;s=0
   for t,x in enumerate(path):
    assert s==x>>4
    y=sum(predict(ch,path[:t+1])<<j for j,ch in enumerate(chains));s=plant(name,x&15,s,y)
   assert label==policy(name,x&15,x>>4)>>c&1 and label!=y>>c&1
 return dict(verdicts=verdicts,witnesses=first,states=len(states),sha256=hashlib.sha256(raw).hexdigest())
if __name__=='__main__':
 n=sys.argv[1]
 for line in sys.stdin:
  ch,i,t=json.loads(line);print(json.dumps(check(n,ch,D/n/'proofs'/str(i),t)),flush=True)
