from search import *
from blackbox import *
from composition import gates
from multiprocessing import get_context
from tick_grade import TickEvaluator
def stream_from_payload(folder,a,j,payload,start,ready,barrier,claim,limit):
    p,roots,seed=read(payload)
    return stream(folder,a,j,p,roots,seed,start,ready,barrier,claim,limit)

def stream(folder,a,j,p,roots,seed,start,ready,barrier,claim,limit):
    ready.wait();ctl=Native();judge=TickEvaluator(p,ctl);stamp=None;last=None
    try:
        barrier.wait(timeout=7);begin=perf_counter()-start
        def room(_):
            nonlocal last
            with claim.get_lock():
                now=perf_counter()-start
                if claim.value<0 and now<limit-.43:last=now;return True
            return False
        def latch(*_):
            nonlocal stamp
            if p['w']:
                with claim.get_lock():
                    stamp=perf_counter()-start
                    if claim.value<0 and stamp<limit-.18:claim.value=j
            return False
        part,log=search(p,list(map(tuple,roots)),seed,None,ctl,judge,room,latch,lambda:None)
        end=perf_counter()-start
    finally:judge.close()
    (folder/f'{a}-{j}.bin').write_bytes(log)
    save(folder/f'{a}-{j}.json',dict(part=part,pid=os.getpid(),begin=begin,end=end,last=last,stamp=stamp,polarity=judge.receipt()))
def choose(vals,claim,ctl):
    if claim>=0:return claim,[]
    best=-1;votes=[]
    for j,v in enumerate(vals):
        take=ctl.higher(v+1,best+1);votes.append([j,v,best,take])
        if take:choice=j;best=v
    return choice,votes
def wave(f,first,bank,ctl,p,probes,oracle,inv):
    start=perf_counter();ctx=get_context('spawn');ready=ctx.Event();bar=ctx.Barrier(8);claims=[];children=[];groups=[];keys=[]
    try:
        for a in range(first,first+4):
            c=ctx.Value('i',-1);claims.append(c)
            cue,paper,meta=ask(p,a,probes[a],oracle,ctl);ids,seeds,pools=prepare(bank,cue,2)
            groups.append(dict(meta=meta,ids=ids,seeds=seeds,pools=pools,n=2))
            for j in (0,1):
                lesson=paper if not j else dict(paper,y=[inv[y] for y in paper['y']])
                proc=ctx.Process(target=stream,args=(f,a,j,lesson,pools[j],seeds[j][1],start,ready,bar,c));proc.start();children.append(proc)
        ready.set()
        for proc in children:proc.join(max(0,start+7.48-perf_counter()))
        assert all(proc.exitcode==0 for proc in children)
        for a,g,c in zip(range(first,first+4),groups,claims):
            rs=[read(f/f'{a}-{j}.json') for j in (0,1)]
            choice,votes=choose([r['part']['raw'] for r in rs],c.value,ctl)
            keys.append(rs[choice]['part']['body'])
            g.update(claim=c.value,choice=choice,votes=votes)
    finally:
        for proc in children:
            if proc.is_alive():proc.terminate()
            proc.join();proc.close()
    elapsed=perf_counter()-start;assert elapsed<=7.5,elapsed
    return keys,groups,elapsed
def tree(f,p,probes,bank,ctl,start):
    i=p['i'];oracle=Oracle(i);nets=gates(ctl.lib);inv=nets[1][2][:2];assert inv==[1,0]
    groups=[];keys=[];times=[];binds=[];ops=[];event=None;stamp=None
    try:
        for first in (0,4):
            k,g,t=wave(f,first,bank,ctl,p,probes,oracle,inv);keys+=k;groups+=g;times.append(t)
        st=perf_counter();tabs=[minimize(native_machine(ctl.lib,k,2)) for k in keys]
        for node in range(8,15):
            if node==14:paper=p;meta=None
            else:_,paper,meta=ask(p,node,probes[node],oracle,ctl)
            b=bindnode(paper,node,tabs,ops,nets,ctl);b['meta']=meta;ops.append(b['op']);binds.append(b)
        if binds[-1]['score']==256:
            event=request_proof(i,dict(arm='tree',tabs=tabs,ops=ops),min(st+5,start+20)-perf_counter()-.13)
            if event['result']=='unsat':stamp=perf_counter()-start
        bt=perf_counter()-st;assert bt<=5,bt
    finally:oracle.close()
    return dict(keys=keys,ops=ops,groups=groups,waves=times,binds=binds,bind_time=bt,event=event,proof_wall=stamp,solved=stamp is not None)
def mono(f,p,bank,ctl,start):
    ids,seeds,pools=prepare(bank,p,1);judge=Evaluator(8,p['w'],p['y'],'mono-grade.cjs')
    end=start+32;stamp=None;events=[]
    def examiner(key):
        v=request_proof(p['i'],dict(arm='mono',key=key),min(1.0,end-perf_counter()-.18));events.append(v);return v
    def win():
        nonlocal stamp
        stamp=perf_counter()-start
    try:part,log=search(p,list(map(tuple,pools[0])),seeds[0][1],examiner,ctl,judge,lambda _:perf_counter()<end-.38,lambda *_:perf_counter()<end-.42,win)
    finally:judge.close()
    (f/'0.bin').write_bytes(log);v=ctl.higher(part['raw']+1,0) if not part['winner'] else None
    assert v is None or v==1
    return dict(ids=ids,seeds=seeds,pools=pools,n=1,part=part,events=events,vote=v,proof_wall=stamp,solved=stamp is not None)
def coordinator(f,arm,i,ready,go):
    ready.wait();ctl=Native();bank=init_bank();p=read(D/'public.json')[i];probes=read(D/'probes.json')[4*i:4*i+4] if arm=='tree' else None
    (f/'ready').touch();go.wait();start=perf_counter()
    r=tree(f,p,probes,bank,ctl,start) if arm=='tree' else mono(f,p,bank,ctl,start)
    r['wall']=perf_counter()-start
    save(f/'answer.json',r)
def trial(arm,i):
    ctx=get_context('spawn');f=D/f'w{WIDTH}'/f'{i:02}';f.mkdir(parents=True)
    ready=ctx.Event();go=ctx.Event();job=Job();proc=ctx.Process(target=coordinator,args=(f,arm,i,ready,go))
    try:
        proc.start();job.assign(proc);ready.set()
        setup=perf_counter()
        while not (f/'ready').exists():
            if proc.exitcode is not None or perf_counter()-setup>60:raise RuntimeError('failed warm caller')
            __import__('time').sleep(.005)
        cpu0=job.status()['cpu'];start=perf_counter();pc=process_time();go.set()
        # Answer returned through a closed file. Charge through caller receipt and job drain.
        proc.join(max(0,start+32-perf_counter()));assert proc.exitcode==0,('missed deadline',arm,i)
        wall=perf_counter()-start;status=job.status();assert status['active']==0 and wall<=32,(wall,status)
        r=read(f/'answer.json');r.update(wall=wall,cpu=status['cpu']-cpu0+process_time()-pc,active=status['active']);save(f/'result.json',r)
    finally:
        if proc.is_alive():job.cancel()
        proc.join();proc.close();job.close()
if __name__=='__main__':trial(sys.argv[1],int(sys.argv[2]))
