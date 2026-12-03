from base522 import *
from multicontext import selection
from composition import BIND_OPS
from random import Random
class Driver:
    def __init__(self,f,i,ctl,nets,oracle,replay=None):
        self.f=f;self.i=i;self.ctl=ctl;self.nets=nets;self.oracle=oracle;self.replay=replay;self.cache={};self.votes=[];self.phases=[];self.times=[];self.allow=[];self.zs=[];self.waveargs=[]
        self.protected=set(read(D/'exclude.json')[i])
    def permit(self,minimum):
        v=self.replay['allow'][len(self.allow)] if self.replay else (self.budget-.28)-(perf_counter()-self.start)
        self.allow.append(v);return v>=minimum
    def answers(self,words):
        # Only the final output of a non-held-out sequence is released.
        allowed=[(k,w) for k,w in enumerate(words) if digest(w) not in self.protected]
        out=[None]*len(words)
        if allowed:
            result=self.oracle.call(dict(mode='last',words=[w for _,w in allowed]))
            for (k,_),y in zip(allowed,result,strict=True):out[k]=y
        return out
    def proof(self,keys,tabs,ops):
        req=dict(arm='tree',tabs=tabs,ops=ops)
        if self.replay:
            e=self.replay['zs'][len(self.zs)]
            assert e['artifact']==digest([keys,ops]);z=e['result']
        else:z=request_proof(self.i,req,min(1.5,max(.02,(self.budget-.28)-(perf_counter()-self.start))))
        if z['result']=='sat':
            assert self.answers([z['w']])==[z['label']] and small_tree(tabs,ops,z['w'])!=z['label']
        self.zs.append(dict(artifact=digest([keys,ops]),phase=len(self.phases)-1,result=z))
        return z
    def prep(self,p,probes):
        self.primary=[];self.cues=[];self.internal=[];self.ctxlog=[];self.extra=[];self.repairs=[[] for _ in range(4)]
        for node in range(4,6):
            _,paper,meta=selection(p,node,probes[node],self.oracle,self.ctl)
            self.internal.append((paper,meta,probes[node]));self.ctxlog.append(meta);self.extra.append([[] for _ in paper['cols']])
    def expand(self,w):
        # Add CE-local projection and single-lane variations to the four existing contexts.
        for j,(paper,meta,prob) in enumerate(self.internal):
            lo,width=NODES[4+j];part=[(x>>lo)&((1<<width)-1) for x in w]
            variants=[part]+[part[:-1]+[part[-1]^(1<<k)] for k in range(width)]
            for h,ctx in enumerate(meta['selected']):
                shifts=[prob['shift'][t%9] if ctx>=16 else 0 for t in range(len(w))]
                words=[ctxword(v,lo,width,prob['contexts'][ctx%16],shifts) for v in variants]
                labels=self.answers(words)
                if 0 in labels and 1 in labels:
                    bucket=self.extra[j][h]
                    for v,y in zip(variants,labels):
                        if y is not None and [v,y] not in bucket:bucket.append([v,y])
    def bind(self,keys,exam,kind):
        ctl=self.ctl;nets=self.nets
        tabs=[minimize(machine(tuple(k),2) if self.replay else native_machine(ctl.lib,k,2)) for k in keys]
        ops=[];binds=[]
        for j,(paper,meta,prob) in enumerate(self.internal):
            node=4+j;lo,width=NODES[node];base=lo//2;num=width//2
            children=ops.copy()
            ck=(j,tuple(tuple(k) for k in keys[base:base+num]),tuple(children))
            if ck not in self.cache:
                cache={};groups=[]
                for cols in paper['cols']:
                    bins=[[0,0] for _ in range(4)]
                    for tick,mask in cols:
                        if tick not in cache:cache[tick]=[nodebits(tabs,ops,node,w[:tick]) for w in paper['probes']]
                        for idx,(a,b) in enumerate(cache[tick]):bins[a+2*b][mask>>idx&1]+=1
                    groups.append(bins)
                self.cache[ck]=groups
            groups=[[v.copy() for v in group] for group in self.cache[ck]]
            for group,more in zip(groups,self.extra[j]):
                for w,y in more:
                    a,b=nodebits(tabs,ops,node,w);group[a+2*b][y]+=1
            votes=[];best=-1;pv=[]
            for o in BIND_OPS:
                score=0;row=[];den=0
                for bins in groups:
                    n=sum(sum(v) for v in bins);tab=nets[o][2]
                    h=sum((bins[u][0] if not tab[u] else bins[u][1]) for u in range(4))
                    flip=ctl.higher(n-h,h);score+=n-h if flip else h;den+=n;row.append([h,n,flip])
                take=ctl.higher(score+1,best+1);votes.append([o,score,best,take]);pv.append(row)
                if take:best=score;op=o
            if self.replay:
                from multicontext import multi_bind
                baseproof=multi_bind(paper,node,tabs,ops,nets,ctl,True)
                for ix,o in enumerate(BIND_OPS):
                    for h,more in enumerate(self.extra[j]):
                        h0,n0,_=baseproof['parities'][ix][h]
                        for seq,label in more:
                            a,b=nodebits(tabs,ops,node,seq);h0+=nets[o][2][a+2*b]==label;n0+=1
                        assert [h0,n0]==pv[ix][h][:2]
            ops.append(op);binds.append(dict(op=op,score=best,denom=den,votes=votes,parities=pv))
        root=bindnode(exam,6,tabs,ops,nets,ctl,bool(self.replay));ops.append(root['op']);binds.append(root)
        ys=[small_tree(tabs,ops,w) for w in exam['w']]
        misses=[k for k,(y,z) in enumerate(zip(ys,exam['y'])) if y!=z]
        assert root['score']==len(ys)-len(misses)
        phase=dict(kind=kind,keys=list(keys),ops=ops,binds=binds,misses=misses,public=256-sum(j<256 for j in misses),exam=digest([exam['w'],exam['y']]))
        self.phases.append(phase);return phase,tabs
    def locate(self,w,keys,pol,roundno):
        logs=[];lessons=[];scores=[]
        for a,key in enumerate(keys):
            lo=2*a;path=[(x>>lo)&3 for x in w];variants=[path]
            for t in range(len(w)):
                for x in range(4):
                    if x!=path[t]:variants.append(path[:t]+[x]+path[t+1:])
            rng=Random(f'0522-{self.i}-{roundno}-{a}')
            variants+= [[rng.randrange(4) for _ in w] for j in range(64)]
            variants=list(dict.fromkeys(map(tuple,variants)))
            tab=machine(tuple(key),2) if self.replay else native_machine(self.ctl.lib,key,2)
            total=0;rows=[];votes=[]
            for tick in range(1,len(w)+1):
                prefixes=list(dict.fromkeys(v[:tick] for v in variants))
                full=[[(u&~(3<<lo))|(x<<lo) for u,x in zip(w,v)] for v in prefixes]
                ys=self.answers(full);valid=[(list(v),y) for v,y in zip(prefixes,ys) if y is not None]
                if len({y for _,y in valid})<2:continue
                n=len(valid);hits=sum(response(tab,v)==y for v,y in valid)
                flip=self.ctl.higher(n-hits,hits);mis=hits if flip else n-hits
                votes.append([tick,n,hits,flip,mis]);total+=mis
                rows.extend([v,y^flip^pol[a]] for v,y in valid)
            scores.append(total);lessons.append(rows);logs.append(votes)
        left=[a for a,v in enumerate(scores) if v];selected=[];ranks=[]
        for _ in range(min(4,len(left))):
            best=-1;vv=[]
            for a in left:
                take=self.ctl.higher(scores[a]+1,best+1);vv.append([a,take])
                if take:best=scores[a];pick=a
            left.remove(pick);selected.append(pick);ranks.append(vv)
        return selected,lessons,dict(scores=scores,selected=selected,ticks=logs,ranking=ranks)
    def wave(self,axes,keys,initial,roundno,limit):
        tag=f'g{len(self.waveargs)}';folder=self.f/tag;prepared=[];groups=[]
        ws=perf_counter()
        per_axis=4 if os.environ.get("R01_DAG")=="1" and not initial and len(axes)==1 else 2
        for a in axes:
            if initial:
                cue,paper,meta=ask(self.p,a,self.probes[a],self.oracle,self.ctl);self.primary.append(paper);self.cues.append((cue,meta))
            cue,meta=self.cues[a];paper=dict(self.primary[a],primary_size=meta['denom'])
            extra=self.repairs[a]
            if extra:
                uniq=set();rows=[]  # CE rows carry fixed polarity; primary rows carry per-tick polarity.
                for w,y in extra:
                    item=(tuple(w),y)
                    if item not in uniq:rows.append([w,y]);uniq.add(item)
                paper=dict(paper,w=paper['w']+[w for w,y in rows],y=paper['y']+[y for w,y in rows])
            g=dict(axis=a,meta=meta,lesson=digest([paper['w'],paper['y']]),n=per_axis)
            if not self.replay:
                ids,seeds,pools=prepare(self.bank,cue,per_axis);g.update(ids=ids,seeds=seeds,pools=pools)
            else:
                frozen=self.replay['waveargs'][len(self.waveargs)]['groups'][len(groups)]
                for k in ('ids','seeds','pools'):g[k]=frozen[k]
                import audit
                audit.check_seed_roots(g,cue)
            # Retain the incumbent as a starter on both repair streams.
            pools=[[list(key) for key in pool] for pool in g['pools']]
            if not initial:
                for pool in pools:pool[0]=list(keys[a])
            groups.append(g);prepared.append((a,paper,pools,g['seeds']))
        if self.replay:
            rec=self.replay['waveargs'][len(self.waveargs)];elapsed=rec['wall']
            claims=self.replay_streams(folder,prepared,rec,limit)
        else:
            folder.mkdir();ctx=get_context('spawn');ready=ctx.Event();bar=ctx.Barrier(per_axis*len(axes));children=[];shared=[]
            try:
                for a,paper,pools,seeds in prepared:
                    c=ctx.Value('i',-1);shared.append(c)
                    for j in range(per_axis):
                        lesson=paper if not j%2 else dict(paper,y=[self.inv[y] for y in paper['y']])
                        payload=folder/f'input-{a}-{j}.json'
                        save(payload,[lesson,pools[j],seeds[j][1]])
                        proc=ctx.Process(target=stream_from_payload,args=(folder,a,j,payload,ws,ready,bar,c,limit))
                        proc.start();children.append(proc)
                ready.set()
                for pr in children:pr.join(max(0,ws+limit-.01-perf_counter()))
                assert all(pr.exitcode==0 for pr in children),[(pr.pid,pr.exitcode) for pr in children]
                claims=[c.value for c in shared]
            finally:
                for pr in children:
                    if pr.is_alive():pr.terminate()
                    pr.join();pr.close()
            elapsed=perf_counter()-ws
        assert elapsed<=limit,(elapsed,limit)
        for a,g,claim in zip(axes,groups,claims):
            parts=[read(folder/f'{a}-{j}.json')['part'] for j in range(per_axis)]
            pick,votes=choose([z['raw'] for z in parts],claim,self.ctl)
            keys[a]=parts[pick]['body'];self.pol[a]=pick%2;g.update(claim=claim,choice=pick,votes=votes)
        self.waveargs.append(dict(tag=tag,axes=axes,initial=initial,limit=limit,wall=elapsed,groups=groups))
    def perform(self,p,probes,bank,start):
        self.start=start;self.bank=bank;self.p=p;self.probes=probes;keys=[None]*4;self.pol=[0]*4
        self.primary=[];self.cues=[];self.repairs=[[] for _ in range(4)];self.inv=self.nets[1][2][:2]
        self.wave(list(range(4)),keys,True,0,min(9.5,self.budget*.56))
        # Internal four-context lessons are constant throughout this task.
        cues,primary=self.cues,self.primary;self.prep(p,probes);self.cues=cues;self.primary=primary
        exam=dict(p,w=list(p['w']),y=list(p['y']));phase,tabs=self.bind(keys,exam,'initial');rounds=[];solved=False;stamp=None;tried=set()
        def verify(phase,tabs):
            if phase['misses']:return None
            return self.proof(phase['keys'],tabs,phase['ops'])
        z=verify(phase,tabs)
        for rnd in range(1,5):
            if z and z['result']!='sat' or len(phase['misses'])>32 or not self.permit(.75):break
            if z:w=z['w'];label=z['label'];origin='Z3'
            else:
                misses=phase['misses'];idx=next((j for j in misses if tuple(exam['w'][j]) not in tried),misses[0])
                w=exam['w'][idx];label=exam['y'][idx];origin='public'
            tried.add(tuple(w))
            if w not in exam['w']:exam['w'].append(w);exam['y'].append(label)
            rr=dict(round=rnd,source=origin,w=w,label=label,axes=[],changed=[])
            st=perf_counter();self.expand(w);phase,tabs=self.bind(keys,exam,'rebind')
            dur=self.replay['times'][len(self.times)] if self.replay else perf_counter()-st
            self.times.append(dur);rr['rebind_fixed']=small_tree(tabs,phase['ops'],w)==label;rounds.append(rr)
            z=verify(phase,tabs)
            if z or rr['rebind_fixed']:continue
            axes,lessons,local=self.locate(w,keys,self.pol,rnd);rr['loc']=local
            if not axes:continue
            if not self.permit(2.0):break
            limit=min(2.5,self.allow[-1]-.8);old=keys.copy()
            for a in axes:self.repairs[a].extend(lessons[a])
            self.wave(axes,keys,False,rnd,limit);rr['axes']=axes;rr['changed']=[a for a in axes if old[a]!=keys[a]]
            phase,tabs=self.bind(keys,exam,'repair');z=verify(phase,tabs)
        solved=bool(z and z['result']=='unsat')
        if solved:
            stamp=self.replay['proof_wall'] if self.replay else perf_counter()-start
            pick=len(self.phases)-1;votes=[]
        else:
            # All alternatives face the same original and augmented examples; original bank is primary.
            best=-1;votes=[]
            for j,ph in enumerate(self.phases):
                ts=[machine(tuple(k),2) for k in ph['keys']]
                extra=sum(small_tree(ts,ph['ops'],w)==y for w,y in zip(exam['w'][256:],exam['y'][256:]))
                score=ph['public']*(len(exam['w'])-255)+extra
                take=self.ctl.higher(score+1,best+1);votes.append([j,score,best,take])
                if take:best=score;pick=j
        winner=self.phases[pick]
        return dict(keys=winner['keys'],ops=winner['ops'],solved=solved,proof_wall=stamp,phases=self.phases,zs=self.zs,ctxlog=self.ctxlog,waveargs=self.waveargs,allow=self.allow,times=self.times,rounds=rounds,pick=pick,votes=votes)
def tree(f,p,probes,bank,ctl,start):
    o=Oracle(p['i'])
    try:return Driver(f,p['i'],ctl,gates(ctl.lib),o).perform(p,probes,bank,start)
    finally:o.close()
