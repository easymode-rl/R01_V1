"""Opt-in wall-clock primary group and elected scalar #0314 handoff."""
import ctypes as ct
from contextlib import nullcontext, redirect_stdout
import io, json, math, os, tempfile, time
from multiprocessing import get_context
from pathlib import Path
from random import Random
from budget_options import limit_json
from worker_search import work,save

class Job:
    def __init__(self):
        self.k=ct.WinDLL('kernel32',use_last_error=True)
        self.k.CreateJobObjectW.restype=ct.c_void_p
        self.handle=ct.c_void_p(self.k.CreateJobObjectW(None,None))
        if not self.handle:raise ct.WinError(ct.get_last_error())
        # JOBOBJECT_EXTENDED_LIMIT_INFORMATION, 64-bit Windows ABI.
        limits=ct.create_string_buffer(144)
        ct.c_uint32.from_buffer(limits,16).value=0x2000
        if not self.k.SetInformationJobObject(self.handle,9,limits,len(limits)):
            self.k.CloseHandle(self.handle);raise ct.WinError(ct.get_last_error())
    def assign(self,p):
        if not self.k.AssignProcessToJobObject(self.handle,ct.c_void_p(p.sentinel)):raise ct.WinError(ct.get_last_error())
    def cancel(self):
        if not self.k.TerminateJobObject(self.handle,1):raise ct.WinError(ct.get_last_error())
    def status(self):
        raw=ct.create_string_buffer(48)
        if not self.k.QueryInformationJobObject(self.handle,1,raw,48,None):raise ct.WinError(ct.get_last_error())
        return dict(active=int.from_bytes(raw[40:44],'little'),total=int.from_bytes(raw[36:40],'little'),cpu=sum((ct.c_int64*2).from_buffer(raw))/1e7)
    def close(self):self.k.CloseHandle(self.handle)

def prepare(t,ix,cue,starter,motor,n,deadline=math.inf):
    from trial300 import live,scoring,digest
    from native_workers import choose_six
    ids=list(choose_six(t.bank,'B',cue,ix,None)[0])
    wakes=[scoring.key(t.bank.docs[i]) for i in ids]
    base=Random(motor).randrange(1,1<<31)
    seeds=[];api=t.apis['A'];pools=[];used={base};domain=0
    for j in range(n):
        if j and deadline-time.perf_counter()<.20:break
        a,b=starter,base
        if j:
            while True:
                domain+=1
                api.start((base-1+domain*2654435761)%2147483647+1)
                a,b=api.generator_sample(),api.generator_sample()
                if b not in used:break
            used.add(b)
        seeds.append((a,b))
        docs=live.components(a,24)
        pools.append(([scoring.key(d) for d in docs]+wakes,digest(docs)))
    return ids,seeds,pools

def run(args,n,slot,words,answers,spec,ix,cue,starts,motor,supplied,entry):
    import trial300
    from trial300 import t,scoring
    from word_model import words_eval
    width=args.outputs;cap=args.budget_seconds
    if ct.sizeof(ct.c_void_p)!=8:raise RuntimeError('Parallel search requires the 64-bit Windows runtime')
    if n>2147483647:raise ValueError('Requested count exceeds the Role 1 seed space')
    ctx=get_context('spawn')
    holder=nullcontext(args.audit_dir) if args.audit_dir else tempfile.TemporaryDirectory(prefix='r01-workers-')
    with holder as folder:
        folder=Path(folder)
        before=t.job.seconds();entry_wall,entry_cpu=entry
        start=time.perf_counter()
        init_cpu=time.process_time()-entry_cpu
        # As in #0457 the primary budget starts with a validated request and
        # initialized coordinator. Credit cold-start cost against the search
        # when enough wall time remains, and report both elapsed intervals.
        deadline=min(start+cap,max(start,entry_wall+cap))
        effective_cap=deadline-start
        # All unstarted workers have the stock short-window circuit available.
        # A genuine finalist always supersedes its worker's unstarted state.
        sentinel=scoring.key(t.bank.docs[0])
        launchable=effective_cap>=.075
        latest=ctx.RawArray('Q',n) if launchable else [0]*n
        first=ctx.Value('i',-1) if launchable else None
        ready=ctx.Event() if launchable else None
        jobs=[];ids=[];seeds=[];pools=[];forced=[];group=Job() if launchable else None
        try:
            if deadline-time.perf_counter()>=.075:ids,seeds,pools=prepare(t,ix,cue,starts,motor,n,deadline)
            for j,(a,b) in enumerate(seeds):
                if deadline-time.perf_counter()<.18:break
                roots,h=pools[j]
                request=(words,answers,spec,roots,ids,a,motor,b,h)
                proc=ctx.Process(target=work,args=(slot,folder,request,width,j,start,effective_cap,ready,first,latest,bool(args.audit_dir),args.post_budget_binder))
                proc.start();jobs.append(proc);group.assign(proc)
            if ready:ready.set()
            while any(p.is_alive() for p in jobs):
                if any(p.exitcode not in (None,0) for p in jobs):raise RuntimeError('A search worker failed')
                if time.perf_counter()>=deadline-.035:
                    forced=[j for j,p in enumerate(jobs) if p.is_alive()]
                    if forced:group.cancel()
                    break
                time.sleep(.001)
            for p in jobs:p.join()
            if any(p.exitcode and j not in forced for j,p in enumerate(jobs)):raise RuntimeError('Worker exited without a valid result')
            status=group.status() if group else dict(active=0,total=0,cpu=0.)
            if status['active']:raise RuntimeError('Unexpected remaining search descendant')
        finally:
            if group:group.close()
            for p in jobs:
                if p.is_alive():p.terminate();p.join()
                p.close()
        claimed=first.get_obj().value if first else -1
        proof=None;votes=[];chosen=claimed
        if claimed>=0:
            win=json.loads((folder/f'proof-{claimed}.json').read_bytes())
            body=win['key'];proof=win['proof'];grade=64*width
        else:
            best=-1;sentinel_grade=None
            for j,bits in enumerate(latest):
                if bits:
                    k=bits%2**49;v=(bits>>49)-1
                else:
                    k=sentinel
                    if sentinel_grade is None:
                        pred=words_eval(k,words,list(range(4,4-width,-1)))
                        sentinel_grade=sum(width-(a^b).bit_count() for a,b in zip(pred,answers))
                    v=sentinel_grade
                take=int(t.apis['A'].higher(v+1,best+1));votes.append([j,k,v,best,take])
                if take:chosen=j;best=v;body=k
            grade=best
        artifact=dict(kind='single',circuit=scoring.document(body))
        if width>1:artifact.update(output_taps=list(range(4,4-width,-1)),ticks=1)
        wall=time.perf_counter()-start;cpu=t.job.seconds()-before
        receipt=dict(workers=n,workers_started=len(jobs),selected_worker=chosen,forced_workers=forced,worker_job=status,
                     primary_wall_seconds=wall,wall_budget=limit_json(cap),wall_budget_met=wall<=cap,primary_cpu_seconds=cpu,
                     binder_enabled=args.post_budget_binder,binder_ran=False,post_cpu_seconds=0.,
                     post_budget=limit_json(args.binder_budget_seconds) if args.post_budget_binder else 0.,
                     status='unsat_exact' if proof else 'budget_exhausted',outputs=width,artifact=artifact,proof=proof,
                     public_score=grade,public_bits=64*width,public_examples=64,supplied_examples=supplied,donor_ids=ids,
                     starter_seed=starts,motor_seed=motor,single_solved=bool(proof),single_budget=limit_json(cap),single_cpu_seconds=cpu)
        if args.audit_dir:
            save(folder/'group.json',dict(ids=ids,seeds=seeds,roots=[v[0] for v in pools],checkpoints=list(latest),election=votes,claimed=claimed,selected=chosen,body=body,job=status,forced=forced))
        postwall=0.
        if not proof and args.post_budget_binder and args.binder_budget_seconds>=.075:
            from extended_goal import emit_post_budget
            from parallel_scalar import segment
            poststart=t.job.seconds();posttime=time.perf_counter()
            if chosen>=len(pools):ids,seeds,pools=prepare(t,ix,cue,starts,motor,chosen+1)
            roots,h=pools[chosen];a,b=seeds[chosen]
            t.public[0].update(start=a,motor=motor,stream_seed=b,start_hash=h)
            selected=folder/f'{chosen}.json'
            partial=json.loads(selected.read_bytes()) if selected.exists() else None
            if partial is None or partial.get('skipped'):
                journal=folder/f'carry-{chosen}.json'
                partial=dict(trace=[[0,grade,body]],roots=roots,ids=ids,events=json.loads(journal.read_bytes()) if journal.exists() else [],stream_seed=b,winner=None)
            partial['cpu_s']=cpu
            if partial['trace'][-1][2]!=body:raise RuntimeError('Elected scalar handoff disagrees with trace')
            logpath=folder/f'{chosen}.bin'
            trace=logpath.read_bytes() if args.audit_dir and logpath.exists() else b''
            output=io.StringIO()
            with redirect_stdout(output):
                emit_post_budget(args,slot,partial,trace,segment,t.checker(spec),cpu,poststart,start,supplied,a,motor)
            result=json.loads(output.getvalue());postwall=time.perf_counter()-posttime
            for k in ('status','proof','artifact','public_score','binder_ran','post_policy','post_stage','post_cpu_seconds'):
                receipt[k]=result[k]
            receipt['donor_ids']=ids
        receipt.update(initialization_wall_seconds=start-entry_wall,initialization_cpu_seconds=init_cpu,
                       command_wall_seconds=time.perf_counter()-entry_wall,post_wall_seconds=postwall,wall_seconds=time.perf_counter()-start,
                       search_cpu_seconds=cpu+receipt['post_cpu_seconds'],summed_cpu_seconds=init_cpu+t.job.seconds()-before)
        print(json.dumps(receipt,separators=(',',':'),allow_nan=False))
    return 0
