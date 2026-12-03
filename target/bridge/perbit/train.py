from proof import *
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
now=time.perf_counter
def main(start):
    assert sys.stdin.buffer.readline()==b'go\n'
    end=start+29.3;seed,obs,ticks=initial();ctl=Native();ctl.start(seed);bank=gates(ctl.lib)
    ops=[sum(v<<i for i,v in enumerate(bank[op][2])) for op in (8,14,6,2)]
    assert ops==[8,14,6,2]
    f=BASE/'run';f.mkdir()
    stages=[];rounds=[];chains=[[] for _ in range(5)]
    patches=[dict(attempts=0,accepted=0,rebuilds=0,added=0) for _ in range(5)]
    def score(ch,j):return sum(outbit(ch,x)==y for x,y in obs[j].items()) if ch else -1
    def stage(pool,j,chain,until,kind):
        if now()+.10>=until or len(chain)>=12:return chain
        folder=f/f'stage{len(stages):03}';folder.mkdir()
        cutoff=min(until-.04,now()+1.36);jobs=[];opts=[]
        for k in range(8):
            d=folder/str(k);d.mkdir();path=d/'work.json';op=ops[k//2] if chain else -1
            dump(path,dict(j=k,c=j,seed=ctl.draw(),chain=chain,op=op,end=cutoff,quiet=.25,w=[[x] for x in obs[j]],y=list(obs[j].values())))
            jobs.append(pool.submit(worker.perform,str(path)));opts.append(op)
        reports=[job.result() for job in jobs]
        winner,high,votes=elect(ctl,chain,[(op,r['body']) for op,r in zip(opts,reports)],obs[j])
        stages.append(dict(path=folder.name,bit=j,kind=kind,prior=chain,winner=winner,votes=votes,high=high))
        return winner
    def grow(pool,j,until,kind):
        ch=[]
        while now()+.10<until and len(ch)<12 and score(ch,j)<len(obs[j]):
            ch=stage(pool,j,ch,until,kind)
        return ch
    with ProcessPoolExecutor(8,mp_context=get_context('spawn'),initializer=worker_start) as pool:
        for j in range(5):
            chains[j]=grow(pool,j,min(now()+4.5,end),'initial')
            assert chains[j]
        initial_chains=chains[:]
        while now()+.10<end:
            h=proof(chains,0,f/'proofs',end,full=True)
            scalar=proof(chains,0,f/'proofs',end,full=False)
            row=dict(chains=chains[:],five=h,scalar=scalar,repairs=[]);rounds.append(row)
            if h['verdict']!='sat':break
            t=ref();q=c=0
            for x in h['w']:
                packed=x|(q<<4);y,cn=t[c][x];want=y|(cn<<1);actual=sum(outbit(ch,packed)<<j for j,ch in enumerate(chains))
                if want!=actual:break
                q=actual>>1;c=cn
            else:raise AssertionError('counterexample has no mismatch')
            bad=[j for j in range(5) if (want^actual)>>j&1]
            for j in bad:
                bit=want>>j&1;added=packed not in obs[j]
                assert obs[j].setdefault(packed,bit)==bit
                patches[j]['added']+=int(added)
            row.update(stage_start=len(stages),x=packed,label=want,bad=bad)
            for i,j in enumerate(bad):
                cut=min(end,now()+min(4.5,(end-now())/(len(bad)-i)))
                first_stage=len(stages);incumbent=chains[j];best=incumbent
                if len(best)<12 and now()+.1<cut:
                    patches[j]['attempts']+=1
                    best=stage(pool,j,best,cut,'patch')
                    if best!=incumbent:patches[j]['accepted']+=1
                rebuild=None;vote=None
                if score(best,j)<len(obs[j]) and now()+.10<cut:
                    patches[j]['rebuilds']+=1
                    rebuild=grow(pool,j,cut,'rebuild')
                    vote=ctl.higher(score(rebuild,j)+1,score(best,j)+1)
                    if vote:best=rebuild
                chains[j]=best;row['repairs'].append(dict(first_stage=first_stage,end_stage=len(stages),bit=j,incumbent=incumbent,rebuild=rebuild,vote=vote,final=best))
    dump(f/'result.json',dict(chains=chains,initial=initial_chains,ticks=ticks,stages=stages,rounds=rounds,patches=patches))
if __name__=='__main__':main(float(sys.argv[1]))