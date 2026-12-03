from worker596 import *
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from time import perf_counter as now
def search(task,folder,bits,started,window):
 ctl=Native();ctl.start(task['motor'])
 bank=gates(ctl.lib);ops=[sum(b<<j for j,b in enumerate(bank[k][2])) for k in (8,14,6,2)]
 rows=[];deadline=started+window
 with ProcessPoolExecutor(8,mp_context=get_context('spawn'),initializer=start) as pool:
  for c in range(bits):
   cut=started+(c+1)*window/bits; chain=[];w,y=(list(task['w']),[v>>c&1 for v in task['y']]);stages=[];won=False
   for stage in range(K):
    if cut-now()<.25:break
    dirs=[];st=now();end=st+(cut-st)/(K-stage)-.10
    for j in range(8):
     d=folder/f'c{c}-k{stage+1}'/str(j);d.mkdir(parents=True);dirs.append(d)
     op=ops[j//2] if chain else -1
     dump(d/'work.json',dict(c=c,j=j,chain=chain,w=w,y=y,seed=ctl.draw(),op=op,end=end))
    fs=[pool.submit(perform,str(p/'work.json')) for p in dirs];outs=[f.result() for f in fs]
    for r in outs:
     for _,_,ev in r['events']:
      if ev['verdict']=='sat' and ev['w'] not in w:w.append(ev['w']);y.append(ev['label'])
    top=grade(chain,w,y) if chain else -1;new=chain;votes=[]
    for j,r in enumerate(outs):
     op=ops[j//2] if chain else -1;option=chain+[[op,list(r['body'])]];val=grade(option,w,y)
     merit=val+int(r["solved"]);take=ctl.higher(merit+1,top+1);votes.append([j,val,top,take])
     if take:new,top=option,merit
    chain=new
    if top>=len(w):
     proofresult=verify(chain,c,folder/'election-proofs',cut)
     won=proofresult['verdict']=='unsat'
     if proofresult['verdict']=='sat' and proofresult['w'] not in w:w.append(proofresult['w']);y.append(proofresult['label'])
    else:proofresult=None
    stages.append(dict(start=st-started,stop=now()-started,votes=votes,body=chain,active=len(w),proof=proofresult))
    if won:break
   rows.append(dict(c=c,chain=chain,proved=won,stages=stages))
 return rows
