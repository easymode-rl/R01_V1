"""Return a legal, explicitly ungraded artifact when no search work can fit."""
import json
from budget_options import limit_json

def exhausted(args,t,scoring,starts,motor,supplied):
    # First pinned library member is a deterministic existing circuit requiring no search.
    artifact=dict(kind='single',circuit=t.bank.docs[0])
    if args.outputs>1:
        artifact.update(ticks=1,output_taps=list(range(4,4-args.outputs,-1)))
    result=dict(status='budget_exhausted',outputs=args.outputs,artifact=artifact,proof=None,
        public_score=None,public_examples=64,supplied_examples=supplied,donor_ids=[],
        starter_seed=starts,motor_seed=motor,single_solved=False,single_cpu_seconds=0.,single_budget=limit_json(args.budget_seconds),
        binder_enabled=args.post_budget_binder,binder_ran=False,post_cpu_seconds=0.,
        post_budget=limit_json(args.binder_budget_seconds) if args.post_budget_binder else 0.,
        search_cpu_seconds=0.,wall_seconds=0.,reason='Insufficient CPU window for the first native search operation')
    if args.audit_dir:
        (args.audit_dir/'decisions.json').write_text(json.dumps(dict(sweeps=0,proof_calls=0,reason=result['reason'])),encoding='utf8')
    print(json.dumps(result,separators=(',',':')))
    return 0

