"""Coordinate one validated opt-in target. Spawned workers receive file paths."""
from request_data import intake
from search import *
from time import perf_counter
from math import isfinite
from random import Random

def fallback(p,nout,ctl,tree,shared):
    # Draw two complete legal starters before allocating a worker window. All
    # readouts use registered Role 23 tables, and Role 12 elects on the full bank.
    ctl.start(p['start']);rows=[];best=-1;votes=[]
    if tree:
        from composition import gates,BIND_OPS
        from logic import gate
        nets=gates(ctl.lib)
    for j in range(2):
        ch=[];ys=[0]*len(p['w']);layer=None
        for c in range(nout):
            if tree:
                if c==0 or not shared:
                    layer=[draw_key(ctl.draw,2) for _ in range(4)]
                    tabs=[minimize(native_machine(ctl.lib,k,2)) for k in layer]
                    bits=[[response(tab,[(v>>(2*a))&3 for v in w]) for w in p['w']] for a,tab in enumerate(tabs)]
                ops=[BIND_OPS[ctl.draw()%len(BIND_OPS)] for _ in range(3)]
                tables=[nets[o][2] for o in ops]
                for k,(a,b,l,r) in enumerate(zip(*bits)):
                    y=tables[2][tables[0][a+2*b]+2*tables[1][l+2*r]];ys[k]|=y<<c
                ch.append(dict(keys=layer,ops=ops,solved=False))
            else:
                key=draw_key(ctl.draw,2);tab=native_machine(ctl.lib,key,2);ys=[response(tab,w) for w in p['w']]
        score=sum(nout-(y^v).bit_count() for y,v in zip(ys,p['y']))
        take=ctl.higher(score+1,best+1);votes.append([j,score,best,take])
        if take:best=score;pick=j
        rows.append(dict(channels=ch) if tree else dict(key=key,artifact=doc(key,2)))
    return dict(rows=rows,votes=votes,choice=pick,seed=p['start'])

def main():
    if sys.stdin.buffer.readline()!=b'go\n':raise ValueError('Missing job assignment.')
    req,m,bits,n=sys.argv[1:];m,bits,n=map(int,(m,bits,n))
    boot=perf_counter();p,spec=intake(Path(req),m,bits)
    ctl=Native();bank=init_bank();f=D/'run';f.mkdir()
    shared=os.environ['R01_DAG']=='1'
    cap=float(os.environ['R01_SEARCH_CAP'])
    reserve=fallback(p,bits,ctl,m==8,shared)
    save(f/'startup-fallback.json',reserve)
    selected=reserve['rows'][reserve['choice']]
    checkpoint=artifact(selected['channels'],shared) if m==8 else dict(kind='single',key=selected['key'],circuit=selected['artifact'])
    warm=perf_counter()-boot
    save(f/'ready.json',dict(artifact=checkpoint,initialization_wall_seconds=warm))
    start=perf_counter()
    solved=False;proofs=[];proof_wall=None;forced=[]
    attempt=0;root=f
    # Unlimited tree runs repeat the same bounded engine with fresh native seeds.
    while True:
        if attempt:
            ctl.start(p['motor'])
            p=dict(p,start=ctl.draw(),motor=ctl.draw())
            f=root/f'restart-{attempt}';f.mkdir()
        run_start=perf_counter()
        if m==8 and not isfinite(cap):os.environ['R01_SEARCH_CAP']='32.0'
        proofs=[]
        if m==2 and (not isfinite(cap) or cap>=1.2):
            # The wake index addresses the original nine-tick scalar cue bank.
            # Arbitrary public lengths get a separate deterministic nine-tick cue.
            if any(len(w)!=9 for w in p['w'][:32]):
                rng=Random(p['start']);w=[[rng.randrange(4) for _ in range(9)] for _ in range(32)]
                p=dict(p,cue=dict(p,w=w,y=[response(spec,x) for x in w]))
            trial(bank,p,spec,n,f/'search')
            v=read(f/'search/result.json');art=dict(kind='single',circuit=v['artifact'],key=v['key'])
            solved=v['solved'];forced=v['forced'];proof_wall=v['proof_wall'];decision='search'
            if solved:
                part=read(f/'search'/f"{v['choice']}.json")['part']
                proofs=[next(e['proof'] for e in part['events'] if e.get('proof',{}).get('result')=='unsat')]
        elif m==8 and cap>=(8.0 if shared else 3.5*bits):
            from solver522 import Driver,Oracle,gates
            from trial525 import channel
            probes=read(D/'probes.json')
            if shared:
                from dag573 import tree
                v=tree(f,p,probes,bank,ctl,run_start)
            else:
                channels=[];nets=gates(ctl.lib)
                for c in range(bits):
                    st=perf_counter()
                    # A finite pass also supplies cooperative retry points when uncapped.
                    deadline=run_start+(cap if isfinite(cap) else 32)*(c+1)/bits-.22
                    cf=f/f'c{c}';cf.mkdir();o=Oracle(c)
                    try:
                        driver=Driver(cf,c,ctl,nets,o);driver.budget=deadline-st
                        z=driver.perform(channel(p,c),probes[c],bank,st)
                        z['budget']=driver.budget;channels.append(z)
                    finally:o.close()
                v=dict(channels=channels,solved=all(ch['solved'] for ch in channels))
            solved=v['solved'];proof_wall=perf_counter()-start if solved else None;decision='search'
            for ch in v['channels']:
                proofs.append(next((ev['result'] for ev in ch['zs'] if ev['phase']==ch['pick'] and ev['result']['result']=='unsat'),None))
            save(f/'result.json',v);art=artifact(v['channels'],shared)
        else:
            pick=reserve['rows'][reserve['choice']];decision='startup-role12'
            art=artifact(pick['channels'],shared) if m==8 else dict(kind='single',key=pick['key'],circuit=pick['artifact'])
        if solved or isfinite(cap) or m==2:break
        attempt+=1
    wall=perf_counter()-start
    if isfinite(cap) and wall>cap:raise RuntimeError(f'Worker schedule exceeded {cap} seconds ({wall:.3f})')
    started=len(list(root.rglob('input-*.json')))
    print(json.dumps(dict(inputs=m,outputs=bits,requested_workers=n,worker_streams_started=started,status='unsat_exact' if solved else 'budget_exhausted',artifact=art,proof=proofs if solved else None,channel_proofs=proofs,wall_seconds=wall,initialization_wall_seconds=warm,proof_wall=proof_wall,wall_budget=cap if isfinite(cap) else None,forced_workers=forced,election=decision,restarts=attempt,leaf_width=WIDTH if m==8 else None)))

def artifact(channels,shared):
    leaves=[];readouts=[]
    for c,ch in enumerate(channels):
        if c==0 or not shared:
            indexes=list(range(len(leaves),len(leaves)+4));leaves.extend(doc(k,2) for k in ch['keys'])
        elif ch['keys']!=channels[0]['keys']:raise RuntimeError('Invalid DAG fan-out')
        readouts.append(dict(leaves=indexes,role23_tables=ch['ops']))
    return dict(kind='shared-dag' if shared else 'forest',leaves=leaves,channels=readouts)
if __name__=='__main__':main()
