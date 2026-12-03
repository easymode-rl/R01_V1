"""Expose the confirmed shared-state solver through the goal-directed caller."""
import hashlib,json,time
from contextlib import nullcontext
from random import Random
from budget_options import limit_json
import word_engine as engine

class DecisionStream:
    def __init__(self,file):
        self.file=file
        self.digest=hashlib.sha256()
    def extend(self,record):
        self.digest.update(record)
        if self.file is not None:
            self.file.write(record)

def run(args,t,p,spec,ids,roots,clock,wall,supplied):
    engine.api=t.apis['A']
    engine.scoring.dll=engine.api
    engine.control=engine.live.Restless(t.lib,1)
    lanes=list(range(args.outputs))
    taps=list(range(4,4-args.outputs,-1))
    seed=Random(p['motor']).randrange(1,1<<31)
    dest=args.audit_dir
    with ((dest/'sweeps.bin').open('xb') if dest else nullcontext(None)) as file:
        part=engine.search(p,roots,seed,spec,lanes,taps,clock,args.budget_seconds,[],DecisionStream(file))
    used=clock()
    exact=part['winner'] is not None
    if dest:
        (dest/'decisions.json').write_text(json.dumps(dict(ids=ids,roots=roots,motor=seed,part=part),separators=(',',':')),encoding='utf8')
    print(json.dumps(dict(status='unsat_exact' if exact else 'budget_exhausted',outputs=args.outputs,
        artifact=dict(kind='single',circuit=engine.scoring.document(part['emitted']),output_taps=taps,ticks=1),
        proof=part['events'][-1]['proof'] if exact else None,public_score=part['best_public'],
        public_bits=64*args.outputs,public_examples=64,supplied_examples=supplied,donor_ids=ids,starter_seed=p['starter'],motor_seed=p['motor'],
        single_cpu_seconds=used,single_budget=limit_json(args.budget_seconds),single_solved=exact,
        binder_enabled=False,binder_ran=False,post_cpu_seconds=0.,post_budget=0.,search_cpu_seconds=used,
        wall_seconds=time.perf_counter()-wall),separators=(',',':'),allow_nan=False))
    return 0

