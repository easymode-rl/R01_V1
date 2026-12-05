from cell import *
from oracle import verify
def start():
 global actor
 actor=Native()
def perform(payload,rep=None):
 d=read(Path(payload));f=Path(payload).parent;j=d['j'];op=d['op'];stop=f.parent/'proved';chain=d['chain'];c=d['c'];seed=d['seed']
 # Only the independent proof service reads the flat oracle, on public-perfect submissions.
 w=list(d['w']);y=list(d['y']);ex=Exam(w,y,chain);alt=int(rep is not None);ctl=actor;ctl.start(seed)
 roots=[draw_cell(ctl.draw) for _ in range(12)]
 trace=[];events=[];seen=[];scorebuf=[];history=[];k=None;top=-1;champ=None;roots_used=0;proved_key=None
 change_steps=[];change_times=[];last_gain=time.perf_counter();saw_stall=False;reason=None
 def reset_stall():
  nonlocal last_gain,saw_stall
  last_gain=time.perf_counter();saw_stall=False;change_steps.append(len(trace))
  if not alt:change_times.append(last_gain)
 def mark(key,val):
  nonlocal top,champ
  if ctl.higher(val+1,top+1):top,champ=val,key;reset_stall()
 def submit(key):
  nonlocal ex,top,champ,proved_key
  verdict=verify(chain+[[op,list(key)]],c,f/'proofs',None if alt else d['end']) if not alt or rep['events'][len(events)][2]['verdict']!='unknown' else dict(verdict='unknown')
  events.append([len(trace),list(key),verdict])
  if verdict['verdict']=='unknown':return False
  if verdict['verdict']=='unsat':
   proved_key=key
   if not alt:stop.touch()
   return True
  word=verdict['w'];assert word not in w
  w.append(word);y.append(verdict['label']);ex=Exam(w,y,chain)
  reset_stall()
  if champ is not None:top=ex.score(champ,op,alt)
  return False
 solved=False
 for idx,key in enumerate(roots):
  if idx and (idx>=rep['roots_used'] if alt else stop.exists()):break
  roots_used+=1;val=ex.score(key,op,alt);mark(key,val)
  if val==ex.n:
   solved=submit(key)
   if solved:break
 remain=list(roots);k=champ
 if k in remain:remain.remove(k)
 while not solved and (len(trace)<len(rep['trace']) if alt else time.perf_counter()<d['end'] and not stop.exists()):
  if not alt and 'screen_sweeps' in d and len(trace)>=d['screen_sweeps']:
   reason='fixed-screen';break
  if not alt and saw_stall and time.perf_counter()-last_gain>=d["quiet"]:
   reason="plateau";break
  scores=ex.scan(k,op,alt);base=scores[0];best=base;win=-1;exam_len=ex.n
  votes=bytearray()
  for slot in ctl.slots(SLOTS):
   val=scores[slot+1];take=ctl.higher(val,best);votes.extend(int(val).to_bytes(2,'little')+bytes([take,slot]))
   if take:best=val;win=slot
   if val==exam_len:break
  candidate=edit(k,win) if win>=0 else k;mark(candidate,best)
  route=[-1,-1]
  if best==exam_len:
   solved=submit(candidate);k=candidate
  else:
   route=list(ctl.route(ctl.higher(best,base)))
   if route[0]>=4:
    saw_stall=True
    k=remain.pop(route[1]%len(remain)) if remain else draw_cell(ctl.draw);val=ex.score(k,op,alt);mark(k,val)
    if val==ex.n:solved=submit(k)
   else:k=candidate
  trace.append([hashlib.sha256(votes).hexdigest()[:24],base,win,best,route])
 if proved_key is not None:champ=proved_key;top=ex.n
 r=dict(roots_used=roots_used,roots=roots,trace=trace,body=champ,raw=top,events=events,solved=solved)
 r['change_steps']=change_steps
 if not alt:
  finished=time.perf_counter();reason=reason or ('proof' if solved else 'peer' if stop.exists() else 'deadline')
  r.update(clock=dict(changes=change_times,finished=finished,last_gain=last_gain,saw_stall=saw_stall,reason=reason))
  dump(f/'trace.json',r)
 else:
  assert json.loads(json.dumps(r))=={k:v for k,v in rep.items() if k!='clock'}
  clock=rep['clock'];assert clock['changes']==sorted(clock['changes']) and len(change_steps)==len(clock['changes']) and clock['changes'][-1]==clock['last_gain']
  if clock['reason']=='plateau':assert saw_stall and clock['saw_stall'] and clock['finished']-clock['last_gain']>=d['quiet']
  if clock['reason']=='deadline':assert clock['finished']>=d['end']
 return dict(body=champ,raw=top,events=events,solved=solved,j=j,reason=reason)

