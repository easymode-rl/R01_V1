from worker600 import *
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from time import perf_counter as now
from collections import Counter

QUIET=.25
RESERVE=.14
MIN_RUN=.08

def search(task,folder,bits,started,window):

 ctl=Native();ctl.start(task['motor']);bank=gates(ctl.lib)
 ops=[sum(b<<j for j,b in enumerate(bank[k][2])) for k in (8,14,6,2)]
 deadline=started+window;allocations=[];rows=[]
 for c in range(bits):
  w,y=(list(task['w']),[v>>c&1 for v in task['y']])
  rows.append(dict(c=c,chain=[],w=w,y=y,proved=False,stages=[]))
 def advance(c,phase,cut,pool):
  r=rows[c];w,y=r['w'],r['y'];start=now();count=len(r['stages'])
  budget=dict(channel=c,phase=phase,start=start-started,cut=cut-started,initial_K=len(r['chain']),initial_exam=len(w))
  while not r['proved'] and len(r['chain'])<K and cut-now()>RESERVE+MIN_RUN:
   chain=r['chain'];st=now();attempt=len(r['stages'])+1
   end=min(cut,st+1.5)-RESERVE
   ds=[]
   for j in range(8):
    d=folder/f'c{c}-k{attempt}'/str(j);d.mkdir(parents=True)
    op=ops[j//2] if chain else -1
    dump(d/'work.json',dict(c=c,j=j,chain=chain,w=w,y=y,seed=ctl.draw(),op=op,end=end,quiet=QUIET))
    ds.append(d)
   jobs=[pool.submit(perform,str(d/'work.json')) for d in ds];outs=[job.result() for job in jobs]
   for report in outs:
    for _,_,ev in report['events']:
     if ev['verdict']=='sat' and ev['w'] not in w:w.append(ev['w']);y.append(ev['label'])
   ex=Exam(w,y,chain);top=grade(chain,w,y) if chain else -1;new=chain;votes=[]
   for j,report in enumerate(outs):
    op=ops[j//2] if chain else -1;val=ex.score(report['body'],op,0)
    merit=val+int(report['solved']);take=ctl.higher(merit+1,top+1);votes.append([j,val,top,take])
    if take:top=merit;new=chain+[[op,list(report['body'])]]
   r['chain']=new;cert=None
   if top>=len(w):
    cert=verify(new,c,folder/'election-proofs',cut);r['proved']=cert['verdict']=='unsat'
    if cert['verdict']=='sat' and cert['w'] not in w:w.append(cert['w']);y.append(cert['label'])
   reasons=Counter(v['reason'] for v in outs)
   label='proof' if r['proved'] else 'plateau' if reasons['plateau']==8 else 'deadline'
   r['stages'].append(dict(phase=phase,start=st-started,stop=now()-started,worker_deadline=end-started,votes=votes,body=new,active=len(w),proof=cert,worker_stops=reasons,stop_reason=label))
  budget.update(stop=now()-started,attempts=len(r['stages'])-count,final_K=len(r['chain']),final_exam=len(w),proved=r['proved'])
  allocations.append(budget)
 with ProcessPoolExecutor(8,mp_context=get_context('spawn'),initializer=start) as pool:
  for c in range(bits):
   advance(c,1,min(started+.6*window,now()+.6*window/bits),pool)
  p1=now()-started
  for r in rows:
   r['pass1']=dict(proved=r['proved'],K=len(r['chain']),exam=len(r['w']),attempts=len(r['stages']))
  while deadline-now()>RESERVE+MIN_RUN:
   active=[r['c'] for r in rows if not r['proved'] and len(r['chain'])<K]
   if not active:break
   old_count=sum(len(r['stages']) for r in rows)
   for j,c in enumerate(active):
    st=now();cut=st+(deadline-st)/(len(active)-j)
    advance(c,2,cut,pool)
   if sum(len(r['stages']) for r in rows)==old_count:break
 for r in rows:
  r.pop('w');r.pop('y')
 return rows
