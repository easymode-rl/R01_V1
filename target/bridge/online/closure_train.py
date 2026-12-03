from trainer import *
from cell import read,grade
def repair(pool,engine,ops,f,c,words,labels,chain,score,limit,phase,stages,max_stages=None):
 first=len(stages)
 while (max_stages is None or len(stages)-first<max_stages) and len(chain)<16 and score<len(words) and now()+.22<limit:
  start_at=now();exam=Exam(words,labels,chain);parent=f/'repairs'/str(len(stages));jobs=[]
  for j in range(8):
   p=parent/str(j);p.mkdir(parents=True);op=ops[j//2] if chain else -1
   dump(p/'work.json',dict(j=j,c=c,seed=engine.draw(),chain=chain,w=words,y=labels,op=op,end=min(limit,start_at+1.5)-.14,quiet=.25,warm=None))
   jobs.append(pool.submit(perform,str(p/'work.json')))
  winner=chain;votes=[]
  for j,future in enumerate(jobs):
   a=future.result();op=ops[j//2] if chain else -1;k=a['body'];v=exam.score(k,op,0);take=engine.higher(v+1,score+1);votes.append([v,score,take])
   if take:score=v;winner=chain+[[op,k]]
  stages.append(dict(c=c,phase=phase,prefix=chain,winner=winner,votes=votes));chain=winner
 return chain,score
def main(n,end):
 assert sys.stdin.buffer.readline()==b'go\n'
 f=D/n;fin=read(f/'final.json');assert len(fin['history'])==128 and len(fin['blocks'])==8
 memory=[{tuple(w):v for w,v,_ in m} for m in fin['buffers']];chains=fin['chains'].copy()
 ctl=Native();seed=int.from_bytes(hashlib.sha256(('0622 closure '+n).encode()).digest()[:4],'little')%2147483646+1;ctl.start(seed)
 bank=gates(ctl.lib);ops=[sum(b<<i for i,b in enumerate(bank[o][2])) for o in (8,14,6,2)];assert ops==[8,14,6,2]
 stages=[];checks=[];attempts=[];ce=[{} for _ in range(4)];rev=0;prev=-1;spent=[0.]*4;visits=[0]*4;verdicts=None
 (f/'proofs').mkdir()
 with subprocess.Popen([sys.executable,'-B',str(D/'oracle.py'),n],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as oracle,ProcessPoolExecutor(8,mp_context=get_context('spawn'),initializer=start) as pool:
  try:
   for job in [pool.submit(ready) for _ in range(8)]:job.result()
   while now()<end-.07:
    if rev!=prev:
     oracle.stdin.write(json.dumps([chains,len(checks),end])+'\n');oracle.stdin.flush();z=json.loads(oracle.stdout.readline())
     if z is None:break
     prev=rev;verdicts=z['verdicts'];checks.append(dict(rev=rev,chains=chains.copy(),**z))
     for c,w in enumerate(z['witnesses']):
      if w:
       key,v=w;key=tuple(key)
       if key in memory[c]:assert memory[c][key]==v
       ce[c].setdefault(key,dict(label=v,first_check=len(checks)-1,new=key not in memory[c]))
       memory[c][key]=v
    active=[c for c in range(4) if verdicts[c]=='sat']
    if not active or now()+.26>=end:break
    c=min(active,key=lambda i:(spent[i],visits[i],i));t=now();limit=t+(end-t)/len(active)
    if limit-t<.24:limit=min(end,t+.25)
    m=memory[c];words=list(m);labels=list(m.values());old=chains[c];inc=grade(old,words,labels);lo=len(stages)
    patch,pv=old,inc
    if len(old)<16:
     patch,pv=repair(pool,ctl,ops,f,c,words,labels,old,inc,limit,0,stages,max_stages=2)
    patch_end=len(stages);mid=patch_end;ch,v=patch,pv
    rebuild=None
    if pv<len(words):
     rt=now()
     fresh,fv=repair(pool,ctl,ops,f,c,words,labels,[],-1,rt+.6*max(0.,limit-rt),1,stages);mid=len(stages)
     fresh,fv=repair(pool,ctl,ops,f,c,words,labels,fresh,fv,limit,2,stages)
     use=bool(fresh) and bool(ctl.higher(fv+1,pv+1))
     rebuild=dict(score=fv,chain=fresh,selected=use)
     if use:ch,v=fresh,fv
    take=bool(ch) and bool(ctl.higher(v+1,inc+1));assert not ch or grade(ch,words,labels)==v
    if take:chains[c]=ch;rev+=1
    elapsed=now()-t;spent[c]+=elapsed;visits[c]+=1
    attempts.append(dict(revision=prev,c=c,inc=inc,score=v,exam=len(words),take=take,challenger=ch,patch=patch,patch_score=pv,rebuild=rebuild,stages=[lo,patch_end,mid,len(stages)],seconds=elapsed))
    if lo==len(stages) and now()+.26>=end:break
  finally:oracle.stdin.close();oracle.wait(timeout=2);assert oracle.returncode==0
 dump(f/'closure.json',dict(chains=chains,seed=seed,stages=stages,checks=checks,attempts=attempts,added=[[[list(k),v] for k,v in x.items()] for x in ce],final_sizes=list(map(len,memory)),revision=rev,last_checked=prev))
if __name__=='__main__':main(sys.argv[1],float(sys.argv[2]))
