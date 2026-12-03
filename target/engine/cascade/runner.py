from pathlib import Path
import sys,time,json,math
from cell import D,read,dump,Native,draw_cell,grade,neuron,K,BOUND
from oracle import prepare

def reserve(task,bits):
    ctl=Native();ctl.start(task['start']);rows=[]
    for c in range(bits):
        labels=[v>>c&1 for v in task['y']];best=-1;votes=[]
        for j in range(2):
            key=draw_cell(ctl.draw);chain=[[-1,list(key)]]
            score=grade(chain,task['w'],labels);take=ctl.higher(score+1,best+1)
            votes.append(dict(key=key,score=score,previous=best,take=take))
            if take:best=score;winner=chain
        rows.append(dict(chain=winner,votes=votes))
    return rows

def main():
    if sys.stdin.buffer.readline()!=b'go\n':raise ValueError('Missing job assignment')
    boot=time.perf_counter();path,bits,cap=sys.argv[1:];bits=int(bits);cap=float(cap)
    task=prepare(read(Path(path)),bits);dump(D/'public.json',task);root=D/'run';root.mkdir()
    reserve_rows=reserve(task,bits);dump(root/'reserve.json',reserve_rows)
    wide=BOUND>2 or K>6
    if wide:from trial600 import search
    else:from trial596 import search
    start=time.perf_counter();attempt=0;archive=[]
    while True:
        window=min(30.,cap) if not math.isfinite(cap) else cap
        rows=[dict(c=c,chain=[],proved=False,stages=[]) for c in range(bits)]
        if window>=max(1.,bits*.5):
            folder=root/f'attempt-{attempt}';folder.mkdir()
            rows=search(task,folder,bits,time.perf_counter(),window)
            dump(folder/'final.json',dict(rows=rows,motor=task['motor']))
        won=all(r['proved'] for r in rows)
        if math.isfinite(cap) or won:break
        ctl=Native();ctl.start(task['motor']);task=dict(task,motor=ctl.draw());attempt+=1
    proofs=[];channels=[]
    for c,r in enumerate(rows):
        chain=r['chain'] or reserve_rows[c]['chain']
        proof=r['stages'][-1]['proof'] if r['proved'] else None
        proofs.append(proof);channels.append(dict(chain=chain,cells=[neuron(k) for _,k in chain],role23_tables=[op for op,k in chain[1:]],proved=r['proved']))
    elapsed=time.perf_counter()-start
    if math.isfinite(cap) and elapsed>cap and any(r['proved'] for r in rows):
        raise RuntimeError('Cascade completed outside the solver deadline.')
    output=dict(inputs=8,outputs=bits,requested_workers=8,architecture='residual-cascade',max_clauses=K,weight_bound=BOUND,schedule='two-pass-rollover' if wide else 'equal-clause-rollover',status='unsat_exact' if won else 'budget_exhausted',artifact=dict(kind='residual-cascade',channels=channels),proof=proofs if won else None,channel_proofs=proofs,wall_budget=cap if math.isfinite(cap) else None,initialization_wall_seconds=start-boot,wall_seconds=elapsed,proof_wall=elapsed if won else None,forced_workers=[],election='search-role12' if any(r['stages'] for r in rows) else 'startup-role12',restarts=attempt)
    dump(root/'result.json',output);print(json.dumps(output,separators=(',',':')))
if __name__=='__main__':main()
