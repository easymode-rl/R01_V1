from budget_options import seconds, limit_json, alternating_rounds
"""Exact-target mode for the Challenger command. Runs on public observations and a Mealy examiner."""
def goal_directed_main(argv):
    import argparse
    import hashlib
    import json
    import sys
    import time
    from pathlib import Path
    from random import Random

    parser=argparse.ArgumentParser(prog='Train Challenger --target')
    parser.add_argument('--target',type=Path,required=True,help='JSON with machine or reference, and optional public examples')
    parser.add_argument('--post-budget-binder',action='store_true',help='Allow 4.1 additional CPU seconds after the full 6.1-second single search')
    parser.add_argument('--seed',type=int,default=1)
    parser.add_argument('--audit-dir',type=Path,help='Create a new directory for per-sweep replay evidence')
    parser.add_argument('--outputs',type=int,choices=(1,2,4),default=1,help='Number of bits in each output word (default 1)')
    parser.add_argument('--budget-seconds',type=seconds,default=6.1,help='Single search CPU seconds; 0/none to search until proof (default 6.1)')
    parser.add_argument('--binder-budget-seconds',type=seconds,default=4.1,help='Extra CPU seconds with --post-budget-binder; 0/none for unlimited (default 4.1)')
    args=parser.parse_args(argv)
    if args.outputs>1 and args.post_budget_binder:
        parser.error('--post-budget-binder supports one output; multi-bit search emits one shared circuit')
    from word_model import machine, response

    root=(Path(__import__('os').environ['R01_RELEASE_CORE'])/'R01')
    slot=root/'research/paid-action-margin/native-slot'
    sys.path.insert(0,str(slot/'cegis-msg0300'))
    import trial300 as solver
    from native289 import column
    from panel274 import prev as routing
    from setup292 import live,scoring,digest
    from test264 import legal
    t=solver.t
    def integer(v):return type(v) is int
    try:
        request=json.loads(args.target.read_bytes())
        if not isinstance(request,dict) or set(request)-{'machine','reference','examples','start_seed','motor_seed'}:raise ValueError('Unsupported request fields')
        if ('machine' in request)==('reference' in request):raise ValueError('Supply exactly one machine or reference')
        if 'machine' in request:spec=request['machine']
        else:
            doc=request['reference']
            if not legal(doc):raise ValueError('A reference must be a legal five-cell, one-tick circuit')
            spec=live.behavior(doc) if args.outputs==1 else machine(scoring.key(doc),list(range(4,4-args.outputs,-1)))
        if not isinstance(spec,(list,tuple)) or not 1<=len(spec)<=256:raise ValueError('Use 1 to 256 Mealy states')
        for row in spec:
            if len(row)!=2 or any(len(e)!=2 or not all(map(integer,e)) or not 0<=e[0]<(1<<args.outputs) or not 0<=e[1]<len(spec) for e in row):raise ValueError('Invalid output bit or destination in the Mealy table')
        allowed={w:j for j,w in enumerate(routing.exp['WORDS'])}
        examples=request.get('examples',[])
        if not isinstance(examples,list) or len(examples)>64:raise ValueError('Supply up to 64 distinct public examples')
        words=[];answers=[]
        for entry in examples:
            w=entry['word'];y=entry['value'] if 'value' in entry else entry['bit']
            if 'value' in entry and 'bit' in entry and entry['value']!=entry['bit']:raise ValueError('Conflicting public outputs')
            if not isinstance(w,str) or not 1<=len(w)<=1024 or set(w)-{'0','1'} or w in words or not integer(y) or not 0<=y<(1<<args.outputs):raise ValueError('Invalid public example')
            words.append(w);answers.append(y)
        supplied=len(words)
        for w in Random(args.seed).sample([format(i,'09b') for i in range(512)],512):
            if len(words)==64:break
            if w not in words:words.append(w);answers.append(response(spec,w))
        labels=sum((y&1)<<j for j,y in enumerate(answers))
        if any(response(spec,w)!=v for w,v in zip(words,answers)):raise ValueError('A public example disagrees with the exact spec')
        positions=[j for j,w in enumerate(words) if w in allowed][:32]
        if len(positions)<32:raise ValueError('The recall index needs 32 public keys among its probe and nine-bit words')
        ix=[allowed[words[j]] for j in positions]
        cue=sum((answers[j]&1)<<b for b,j in enumerate(positions))
        starts=request.get('start_seed',Random(f'goal/start/{args.seed}').randrange(1,1<<30))
        motor=request.get('motor_seed',Random(f'goal/motor/{args.seed}').randrange(1,1<<30))
        if not all(integer(v) and 0<=v<2**32 for v in (starts,motor)):raise ValueError('Seeds must be unsigned 32-bit integers')
    except (ValueError,KeyError,TypeError,OSError,IndexError) as exc:parser.error(str(exc))
    if args.audit_dir:args.audit_dir.mkdir(parents=True,exist_ok=False)
    # Populate the certified adapter with the pinned six-parent index. Its historical
    # panel loader is bypassed; this invocation supplies the entire active exam.
    index=slot/'cegis-msg0301/index.json'
    pin='3e72b76fcf69309b25dbd08e4ac4f82fbdbc393ad7d065d03f446fa98b247000'
    if hashlib.sha256(index.read_bytes()).hexdigest()!=pin:raise RuntimeError('Goal-directed donor index hash mismatch')
    saved_read=t.read
    def load(p):
        if p.parent==t.H:
            if p.name=='index.json':return saved_read(index)
            if p.name in ('public.json','examiner.json'):return []
        return saved_read(p)
    t.read=load
    try:t.init()
    finally:t.read=saved_read
    t.public=[dict(words=words,labels=labels,start=starts,motor=motor)]
    short_single=args.budget_seconds<.075
    use_binder=args.post_budget_binder and args.binder_budget_seconds>=.075
    if short_single and not use_binder:
        from short_budget import exhausted
        return exhausted(args,t,scoring,starts,motor,supplied)
    run_segment=solver.segment_function()
    verify=t.checker(spec)
    began=t.job.seconds();wall=time.perf_counter()
    def cost():return t.job.seconds()-began
    ids=list(solver.prev.prev.previous.shortlist(t.bank,'B',cue,ix,None)[0])
    starters=live.components(starts,24);t.public[0]['start_hash']=digest(starters)
    roots=[scoring.key(d) for d in starters+[t.bank.docs[j] for j in ids]]
    assert len(set(ids))==6 and len(roots)==30
    if args.outputs>1:
        from word_adapter import run
        return run(args,t,dict(w=words,y=answers,starter=starts,motor=motor),spec,ids,roots,cost,wall,supplied)
    cases=list(words);bits=list(answers);segments=[];logs=[];ranked=[];skipped=[]
    def search(choice,budget,clock):
        solver.configure(choice)
        r,log=run_segment(0,t.apis['A' if choice is None else 'B'],roots,ids,cases,bits,budget,clock,verify)
        r.update(choice=choice,incoming=len(cases)-64)
        for ev in r['events']:
            w=ev['proof']['witness']
            if w is not None:
                assert w not in cases
                cases.append(w);bits.append(ev['expected'])
        segments.append(r);logs.append(log)
        return r
    first=search(None,0. if short_single else args.budget_seconds,cost);single_end=0. if short_single else cost()
    result=first;extra=0.;single_solved=first['winner'] is not None
    if use_binder and not single_solved:
        return emit_post_budget(args,slot,first,logs[0],run_segment,verify,single_end,began+single_end,wall,supplied,starts,motor)
    total=cost();elapsed=time.perf_counter()-wall
    solved=result['winner'] is not None
    key=result['winner'] if solved else first['trace'][-1][2]
    choice=result['choice'];candidate=scoring.document(key)
    artifact=dict(kind='single',circuit=candidate)
    if choice:
        addr,op,fixed=choice
        binder=saved_read(slot/'binder-msg0252/bank-U3.json')[str(op)]
        artifact=dict(kind='bound_pair',fixed=scoring.document(fixed),partner=candidate,table=op,complement_fixed=op==9,binder=binder['graph'],fixed_address=addr)
    telemetry=dict(i=0,segments=segments,ranked=ranked,skipped=skipped,emitted=key,choice=choice,solved=solved,cpu=total,wall=elapsed)
    if args.audit_dir:
        for j,log in enumerate(logs):(args.audit_dir/f'segment{j}.bin').write_bytes(log)
        (args.audit_dir/'decisions.json').write_text(json.dumps(telemetry,separators=(',',':')))
    print(json.dumps(dict(status='unsat_exact' if solved else 'budget_exhausted',artifact=artifact,
        proof=result['events'][-1]['proof'] if solved else None,public_score=64 if solved else first['best'],
        supplied_examples=supplied,public_examples=64,donor_ids=ids,starter_seed=starts,motor_seed=motor,
        single_cpu_seconds=single_end,single_budget=limit_json(args.budget_seconds),single_solved=single_solved,
        binder_enabled=args.post_budget_binder,binder_ran=bool(ranked),post_cpu_seconds=extra,post_budget=limit_json(args.binder_budget_seconds) if args.post_budget_binder else 0.,
        search_cpu_seconds=total,wall_seconds=elapsed),separators=(',',':')))
    return 0




def run_certified_post(policy,first,verify,tmp,start,limit):
    # Certified #0314 scheduling body. The caller supplies the first-stage result,
    # verifier and charged CPU start for the deployed 6.1 + 4.1 second contract.
    from coevolve314 import digest, Exam, grade, OPS
    from budget_policy import fixed, alternating
    i=0
    t=policy.t
    p=t.public[i]
    result=dict(i=i,stage1=digest(first),ranked=[],fixed=[],skips=[],alternating=[],best_donor=None,emitted=[first['trace'][-1][2]],op=None,orientation=False,stage='fallback')
    def clock():return t.job.seconds()-start
    words=list(p['words']);ys=[(p['labels']>>j)&1 for j in range(64)]
    for e in first['events']:
        if e['proof']['witness'] is not None:words.append(e['proof']['witness']);ys.append(e['expected'])
    order,ss,skips=fixed(first,p,words,ys,verify,clock,tmp,i,min(limit,1.5))
    result.update(ranked=order,fixed=ss,skips=skips,fixed_cpu=clock())
    if ss and ss[-1]['winner'] is not None:
        addr,op,k=ss[-1]['choice'];result.update(stage='fixed',emitted=[k,ss[-1]['winner']],op=op,orientation=op==9)
    else:
        exam=Exam(words,ys);api=t.apis['A'];donors=first['roots'][24:]
        best=0;score=-1
        for j,k in enumerate(donors):
            hits=grade(api,exam.raw[0],k)[1]
            if api.higher(hits+1,score+1):best=j;score=hits
        result['best_donor']=best
        stream=first['stream_seed']
        for epoch,end in enumerate(alternating_rounds(limit,clock)):
            for j,op in enumerate(OPS):
                now=clock()
                if now>=end-.025:break
                deadline=now+(end-now)/(len(OPS)-j)
                rr,log,exam=alternating(op,stream,donors[best],words,ys,exam,clock,deadline,p['labels'],verify,limit)
                (tmp/f'J{len(result["alternating"])}_{i}.bin').write_bytes(log)
                result['alternating'].append(rr)
                if rr['winner'] is not None:
                    result.update(stage='alternating',emitted=rr['winner'],op=op);break
                if rr['deferred']:break
            if result['stage']=='alternating' or clock()>=limit-.025:break
            if limit==float('inf'):stream=t.apis['B'].generator_sample()
    post=clock();result.update(cpu=first['cpu_s']+post,post=post)
    return result

def emit_post_budget(args,slot,first,primary_log,run_segment,verify,single_end,post_start,wall,supplied,starts,motor):
    """Resume the certified post stage on the actual six wakes and carried witnesses."""
    from contextlib import nullcontext
    import json,sys,tempfile,time
    from pathlib import Path
    sys.path.insert(0,str(slot/'binder-msg0314'))
    import coevolve314 as policy
    from physical252 import Physical
    policy.x.segment=run_segment
    bank=policy.read(slot/'binder-msg0252/bank-U3.json')
    policy.joint_gate=Physical(policy.t.lib,bank).single[8]
    traces=nullcontext(args.audit_dir) if args.audit_dir else tempfile.TemporaryDirectory(prefix='r01-target-post-')
    with traces as destination:
        post=run_certified_post(policy,first,verify,Path(destination),post_start,args.binder_budget_seconds)
        elapsed=time.perf_counter()-wall
        keys=post['emitted'];stage=post['stage'];solved=stage in ('fixed','alternating')
        artifact=dict(kind='single',circuit=policy.scoring.document(keys[0]))
        proof=None
        if solved:
            winner=post[stage][-1]
            proof=winner['events'][-1]['proof']
            if proof['nonempty_z3']!='unsat' or not proof['reset_matches']:
                raise RuntimeError('Post-budget proof did not certify the returned pair')
            address=winner['choice'][0] if stage=='fixed' else next((addr for addr,k in zip(first['ids'],first['roots'][24:]) if k==keys[0]),None)
            artifact=dict(kind='bound_pair',fixed=policy.scoring.document(keys[0]),partner=policy.scoring.document(keys[1]),
                          table=post['op'],complement_fixed=post['orientation'],binder=bank[str(post['op'])]['graph'],fixed_address=address)
        if args.audit_dir:
            (args.audit_dir/'segment0.bin').write_bytes(primary_log)
            (args.audit_dir/'decisions.json').write_text(json.dumps(dict(segments=[first],post=post),separators=(',',':')))
        print(json.dumps(dict(status='unsat_exact' if solved else 'budget_exhausted',artifact=artifact,proof=proof,
                              public_score=64 if solved else first['best'],supplied_examples=supplied,public_examples=64,
                              donor_ids=first['ids'],starter_seed=starts,motor_seed=motor,single_cpu_seconds=single_end,
                              single_budget=limit_json(args.budget_seconds),single_solved=False,binder_enabled=True,binder_ran=True,post_policy='0314',
                              post_stage=stage,post_cpu_seconds=post['post'],post_budget=limit_json(args.binder_budget_seconds),
                              search_cpu_seconds=single_end+post['post'],wall_seconds=elapsed),separators=(',',':')))
    return 0


if __name__=='__main__':
    import sys
    raise SystemExit(goal_directed_main(sys.argv[1:]))
