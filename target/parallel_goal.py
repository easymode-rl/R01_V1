from budget_options import seconds, limit_json, alternating_rounds
"""Exact-target mode for the Challenger command. Runs on public observations and a Mealy examiner."""
def goal_directed_main(argv, workers=1, started_at=None):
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
    from worker_group import run
    return run(args,workers,slot,words,answers,spec,ix,cue,starts,motor,supplied,started_at)
