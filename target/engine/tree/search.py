from model import *
import os
import struct
from time import perf_counter
from multiprocessing import get_context
from time import process_time

sys.path.insert(0,str(S/'cegis-msg0292'))
from setup292 import live,bind,independent_sample
from run290 import scoring
CAP=20.0
WIDTH=int(os.environ.get('R01_STUDY_0512_WIDTH','5'))
assert WIDTH in (2,3,4,5)
MASK=(1<<64)-1
REC=struct.Struct(f'<{WIDTH}QQhhHBBBhh')
PYZ=Path(os.environ['R01_TARGET_ARCHIVE'])
sys.path.insert(0,str(PYZ))
from worker_group import Job

def draw_key(draw,m):
    # 15-trit chunks keep all 35/45 weights; no uint64 circuit-key truncation.
    value=0
    for j in range(0,WIDTH*(WIDTH+m),15):
        size=min(15,WIDTH*(WIDTH+m)-j);value+=(draw()%3**size)*3**j
    rows=[]
    for _ in range(WIDTH):value,b=divmod(value,3**(WIDTH+m));rows.append(b)
    return tuple(rows)

def lifted(key,m):
    result=[]
    for _ in range(5):
        key,row=divmod(key,729);rw,x=divmod(row,3)
        result.append(x+sum(3**j for j in range(1,m))+rw*3**m)
    if WIDTH<5:
        keep=tuple(range(WIDTH-1))+(4,)
        pos=list(range(m))+[m+j for j in keep]
        return tuple(sum((result[i]//3**src%3)*3**j for j,src in enumerate(pos)) for i in keep)
    return tuple(result)

class Native:
    def __init__(self):
        self.lib=native_init()
        self.api,self.owners=bind(self.lib,live.Motor(self.lib))
        self.ctrl=live.Restless(self.lib,1)
    def start(self,seed):
        self.api.start(seed);self.ctrl.start(0)
    def slots(self,n):
        self.api.scan_begin(n)
        for j in range(n):
            s=self.api.scan_slot();assert 0<=s<n
            yield s
            assert self.api.scan_next()==int(j==n-1)
    def higher(self,a,b):return self.api.higher(a,b)
    def draw(self):return self.api.generator_sample()
    def route(self,improved):
        lane=self.ctrl.choose([improved,0,0])
        return (lane,-1) if improved else (4+lane,[self.api.motor_word()%30 for _ in range(3)][lane])

class Evaluator:
    def __init__(self,m,w,y,engine='grade.cjs'):
        self.p=subprocess.Popen(['node',str(D/engine)],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        assert self.call(['init',m,w,y,WIDTH])
    def call(self,msg):
        self.p.stdin.write(pack(msg)+b'\n');self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())
    def close(self):
        self.p.stdin.close();assert self.p.wait(timeout=3)==0;self.p.stdout.close()

def search(p,roots,seed,spec,control,judge,room,submit_ok,on_win):
    m=p['m'];w=list(p['w']);ys=list(p['y'])
    control.start(seed);best=-1;champ=None;win=None;steps=restarts=fresh=0;seen=set(roots)
    stream=bytearray();events=[];deferred=False
    def mark(raw,k):
        nonlocal best,champ
        if control.higher(raw+1,best+1):best=raw;champ=k
    def submit(k,kind):
        nonlocal win,deferred
        if not submit_ok(steps,kind):
            deferred=True;events.append(dict(step=steps,kind=kind,k=k,deferred=True));return
        proof=spec(k)
        events.append(dict(step=steps,kind=kind,k=k,proof=proof))
        if proof['result']=='unsat':win=k;on_win();return
        if proof['result']=='unknown' or proof.get('no_witness'):deferred=True;return
        word=proof['w'];assert word not in w
        label=proof['label'];w.append(word);ys.append(label);judge.call(['add',word,label])
    while True:
        top=-1;center=None
        for k,(score,raw) in zip(roots,judge.call(['batch',roots]),strict=True):
            mark(raw,k)
            if control.higher(score+1,top+1):top,center=score,k
        if top!=len(w)*p.get("bits",1):break
        submit(center,'initial')
        if win or deferred:break
    remain=[j for j in range(30) if j!=roots.index(center)]
    while win is None and not deferred and room(steps):
        grades=judge.call(['scan',center]);base=grades[0][0];top=base;slot=-1;peak=-1;pub=-1;h=1469598103934665603
        action=nom=-1;n=0
        for s in control.slots(2*WIDTH*(WIDTH+m)):
            score,raw=grades[1+s];n+=1
            if control.higher(raw+1,peak+1):peak,pub=raw,s
            take=control.higher(score,top)
            if take:top,slot=score,s
            h=((h^(s+128*(score+1024*(raw+128*take))))*1099511628211)&MASK
            if score==len(w)*p.get("bits",1):action=255;slot=s;break
        if action!=255:action,nom=control.route(control.higher(top,base))
        mark(peak,move(center,pub,m));steps+=1
        stream.extend(REC.pack(*center,h,slot,pub,n,action,nom+1,0,top,peak))
        if action==255:submit(move(center,slot,m),'neighbor')
        elif action>=4:
            restarts+=1
            if remain:center=roots[remain.pop(nom%len(remain))]
            else:
                if len(seen)==3**(WIDTH*(WIDTH+m)):
                    break
                while True:
                    center=draw_key(control.draw,m)
                    if center not in seen:break
                seen.add(center);fresh+=1
                (score,raw),=judge.call(['batch',[center]]);mark(raw,center)
                if score==len(w)*p.get("bits",1):submit(center,'fresh')
        else:
            assert action==0 and slot>=0
            center=move(center,slot,m)
    return dict(winner=win,body=win if win is not None else champ,raw=best,steps=steps,restarts=restarts,
                fresh=fresh,events=events,trace_sha256=sha256(stream).hexdigest()),stream

def worker(folder,j,p,roots,seed,spec,start,ready,claim):
    ready.wait()
    actor=Native();engine=Evaluator(p['m'],p['w'],p['y'],'mono-grade.cjs');stamp=None
    def latch():
        nonlocal stamp
        with claim.get_lock():
            stamp=perf_counter()-start
            if claim.value<0 and stamp<CAP:claim.value=j
    def room(_):return claim.get_obj().value<0 and perf_counter()-start<CAP-.27
    def submit_ok(*_):return claim.get_obj().value<0 and perf_counter()-start<CAP-.48
    z,log=search(p,roots,seed,spec,actor,engine,room,submit_ok,latch)
    engine.close()
    (folder/f'{j}.bin').write_bytes(log)
    save(folder/f'{j}.json',dict(part=z,pid=os.getpid(),proof_wall=stamp))
    os._exit(0)

def init_bank():
    sys.path.insert(0,str(S/'cegis-msg0300'))
    from trial300 import t
    old=t.read;index=S/'cegis-msg0301/index.json'
    t.read=lambda p:old(index) if p==t.H/'index.json' else ([] if p.name in ('public.json','examiner.json') else old(p))
    try:t.init()
    finally:t.read=old
    return t

def prepare(t,p,n):
    from native_workers import choose_six
    m=p['m'];ix=[8+int(''.join(str(x&1) for x in w),2) for w in p['w'][:32]]
    cue=sum((v&1)<<j for j,v in enumerate(p['y'][:32]))
    ids=list(choose_six(t.bank,'B',cue,ix,None)[0])
    wakes=[lifted(scoring.key(t.bank.docs[i]),m) for i in ids]
    seeds=[];pools=[];api=t.apis['A']
    for j in range(n):
        if j:
            api.start((p['motor']-1+j*2654435761)%2147483647+1)
            starter,motor=api.generator_sample(),api.generator_sample()
        else:starter,motor=p['start'],p['motor']
        api.start(starter)
        unique={}
        while len(unique)<24:
            unique[draw_key(api.generator_sample,m)]=None
        pool=list(unique)+wakes
        assert len(set(pool[:24]))==24
        pools.append(pool);seeds.append([starter,motor])
    assert len({b for a,b in seeds})==n
    return ids,seeds,pools

def trial(t,p,spec,n,folder):
    folder.mkdir(parents=True);ctx=get_context('spawn')
    cpu=process_time();start=perf_counter()
    ids,seeds,pools=prepare(t,p,n)
    job=Job();procs=[]
    try:
        ready=ctx.Event();claim=ctx.Value('i',-1)
        for j in range(n):
            proc=ctx.Process(target=worker,args=(folder,j,p,pools[j],seeds[j][1],spec,start,ready,claim))
            proc.start();procs.append(proc);job.assign(proc)
        ready.set()
        for child in procs:child.join(max(0,start+CAP-.035-perf_counter()))
        forced=[j for j,child in enumerate(procs) if child.is_alive()]
        if forced:job.cancel()
        for child in procs:child.join()
        status=job.status();codes=[v.exitcode for v in procs];assert status['active']==0
        reports=[read(folder/f'{j}.json') for j in range(n)]
        choice=claim.value;votes=[];solved=choice>=0
        if not solved:
            high=-1
            for j,r in enumerate(reports):
                raw=r['part']['raw'];take=t.apis['A'].higher(raw+1,high+1)
                votes.append([j,raw,high,take])
                if take:high,choice=raw,j
        emitted=reports[choice]['part']['body'];artifact=doc(emitted,p['m'])
        proof_time=reports[choice]['proof_wall'] if solved else None
    finally:
        job.close()
        for proc in procs:
            if proc.is_alive():proc.terminate();proc.join()
            proc.close()
    elapsed=perf_counter()-start
    save(folder/'result.json',dict(i=p['i'],m=p['m'],n=n,wall=elapsed,cpu=process_time()-cpu+status['cpu'],
         job=status,codes=codes,forced=forced,ids=ids,seeds=seeds,pools=pools,choice=choice,votes=votes,artifact=artifact,
         key=emitted,claimed=claim.value,proof_wall=proof_time,solved=solved and elapsed<=CAP,
         reached=any(any('proof' in e for e in r['part']['events']) for r in reports)))
