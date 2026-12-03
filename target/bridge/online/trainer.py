import online_guard
from pathlib import Path
from time import perf_counter as now
from multiprocessing import get_context
from concurrent.futures import ProcessPoolExecutor
import sys,json,hashlib,os,subprocess
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D/'lib'))
from online_worker import Native,perform,start,gates,Exam,grade,dump
def ready():return os.getpid()
def admit(mem,key,label,wrong):
 if key in mem:
  old,tag=mem[key];assert old==label
  if wrong and not tag:mem[key]=(label,True);return 'upgrade'
  return 'repeat_error' if wrong else 'repeat_correct'
 action='new_error' if wrong else 'new_correct'
 if len(mem)==2048:
  if not wrong:return 'skip_correct'
  victim=next((k for k,(_,tag) in mem.items() if not tag),None)
  if victim is None:victim=next(iter(mem));action='evict_error'
  else:action='evict_correct'
  del mem[victim]
 mem[key]=(label,wrong)
 return action
def main(name):
 assert sys.stdin.buffer.readline()==b'go\n'
 start_wall=now();end=start_wall+29.35;f=D/name
 engine=Native();seed=int.from_bytes(hashlib.sha256(('0616 motor '+name).encode()).digest()[:4],'little')%2147483646+1
 engine.start(seed);bank=gates(engine.lib);ops=[sum(b<<i for i,b in enumerate(bank[o][2])) for o in (8,14,6,2)];assert ops==[8,14,6,2]
 chains=[[] for _ in range(4)];memory=[{} for _ in chains];history=[];blocks=[];stages=[]
 def advance(pool,b,c,phase,chain,score,limit):
  m=memory[c];words=list(m);labels=[val for val,tag in m.values()];cap=16 if b==8 else min(16,max(2,len(m)//32));first=len(stages)
  while len(chain)<cap and score<len(m) and ((b!=8 and first==len(stages)) or now()+(.22 if b==8 else .09)<limit):
   began=now();ex=Exam(words,labels,chain)
   until=min(limit,began+1.5)-.14 if b==8 else min(began+1.5,limit-.07)
   parent=f/'updates'/str(len(stages));jobs=[]
   for j in range(8):
    p=parent/str(j);p.mkdir(parents=True);op=ops[j//2] if chain else -1
    payload=dict(j=j,c=c,seed=engine.draw(),chain=chain,w=words,y=labels,op=op,end=until,quiet=.25 if b==8 else .025,warm=None)
    dump(p/'work.json',payload);jobs.append(pool.submit(perform,str(p/'work.json')))
   winner=chain;votes=[]
   for j,job in enumerate(jobs):
    actor=job.result();op=ops[j//2] if chain else -1;key=list(actor['body']);v=ex.score(key,op,0);take=engine.higher(v+1,score+1);votes.append([v,score,take])
    if take:score=v;winner=chain+[[op,key]]
   stages.append(dict(block=b,c=c,phase=phase,prefix=chain,votes=votes,winner=winner,start=began-start_wall,stop=now()-start_wall));chain=winner
  assert chain and grade(chain,words,labels)==score
  return chain,score,dict(c=c,phase=phase,cap=cap,stage_range=[first,len(stages)],score=score,cut=limit-start_wall)
 env=dict(os.environ,R01_FEEDBACK='1')
 with subprocess.Popen([sys.executable,'-B',str(D/'feedback.py'),name],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,env=env) as teacher,ProcessPoolExecutor(8,mp_context=get_context('spawn'),initializer=start) as pool:
  try:
   for job in [pool.submit(ready) for _ in range(8)]:job.result()
   for b in range(1,9):
    mask=0
    for k in range(16):
     teacher.stdin.write(json.dumps(chains)+'\n');teacher.stdin.flush();fb=json.loads(teacher.stdout.readline());w=fb['w'];events=[]
     for tick,(y,label) in enumerate(zip(fb['actions'],fb['labels']),1):
      key=tuple(w[:tick]);mask|=y^label
      events.append([admit(memory[c],key,(label>>c)&1,bool((y^label)>>c&1)) for c in range(4)])
     history.append(dict(episode=(b-1)*16+k+1,feedback=fb,events=events))
    began=now();cut=min(began+2.48,end) if b<8 else end
    flagged=[c for c in range(4) if mask>>c&1];records=[];scores={}
    for i,c in enumerate(flagged):
     st=now()
     limit=st+(cut-st)/(len(flagged)-i) if b<8 else min(began+.6*(cut-began),st+.6*(cut-began)/len(flagged))
     chains[c],scores[c],r=advance(pool,b,c,1,[],-1,limit);records.append(r)
    while b==8 and now()+.22<cut:
     active=[c for c in flagged if scores[c]<len(memory[c]) and len(chains[c])<16]
     if not active:break
     first=len(stages)
     for i,c in enumerate(active):
      st=now();limit=st+(cut-st)/(len(active)-i)
      chains[c],scores[c],r=advance(pool,b,c,2,chains[c],scores[c],limit);records.append(r)
     if len(stages)==first:break
    duration=now()-began;assert b==8 or duration<=2.5
    blocks.append(dict(block=b,duration=duration,offered=cut-began,start=began-start_wall,mask=mask,channels=records,sizes=list(map(len,memory)),chains=chains.copy()))
  finally:teacher.stdin.close();teacher.wait(timeout=3);assert teacher.returncode==0
 elapsed=now()-start_wall;assert elapsed<30
 dump(f/'final.json',dict(seed=seed,chains=chains,wall=elapsed,buffers=[[[list(w),label,tag] for w,(label,tag) in m.items()] for m in memory],history=history,blocks=blocks,stages=stages))
 print(name,round(elapsed,3),flush=True)
if __name__=='__main__':main(sys.argv[1])