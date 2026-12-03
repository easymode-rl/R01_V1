from blackbox import *
def selection(p,node,prob,oracle,ctl):
    lo,width=NODES[node];words=prob['words'];pool=[];trace=[];rankscores=[]
    for dyn in range(2):
        keep=prob['keep'][dyn]
        obs=oracle.call(dict(mode='slice',lo=lo,width=width,words=words,contexts=prob['contexts'],shift=prob['shift'] if dyn else [0]*9))
        for idx,row in enumerate(obs):
            cols=[]
            for t in reversed(keep):
                mask=sum((v>>(t-1)&1)<<j for j,v in enumerate(row));n=mask.bit_count()
                if 0<n<256:cols.append((t,mask))
            counts=[min(m.bit_count(),256-m.bit_count())/256 for _,m in cols]
            score=fsum(-a*log2(a)-(1-a)*log2(1-a) for a in counts)
            rankscores.append(score);pool.append((cols,row))
    ranks=sorted(set(rankscores));selected=[];left=[j for j,(c,_) in enumerate(pool) if c]
    for _ in range(min(4,len(left))):
        high=-1;votes=[]
        for j in left:
            rank=ranks.index(rankscores[j]);take=ctl.higher(rank+1,high+1);votes.append([j,rank,take])
            if take:high=rank;pick=j
        selected.append(pick);left.remove(pick);trace.append(votes)
    cols=[pool[j][0] for j in selected]
    head=cols[0] if cols else [];obs=pool[selected[0] if selected else 0][1]
    cue=dict(p,m=width,w=words,y=[v>>8&1 for v in obs])
    paper=dict(cue,w=[w[:t] for t,_ in head for w in words],y=[mask>>j&1 for _,mask in head for j in range(256)],probes=words,cols=cols)
    meta=dict(selected=selected,ranks=[ranks.index(s) for s in rankscores],votes=trace,denom=len(paper['w']),all_denom=256*sum(map(len,cols)),exam=digest(cols))
    return cue,paper,meta
def predictions(key,words,ctl):
    t=native_machine(ctl.lib,key,2) if hasattr(ctl,'lib') else machine(tuple(key),2)
    masks=[0]*10
    for j,w in enumerate(words):
        s=0
        for tick,x in enumerate(w,1):
            y,s=t[s][x];masks[tick]|=y<<j
    return masks
def validate(key,p,ctl,expand):
    pred=predictions(key,p['probes'],ctl);total=0;votes=[];updates=[]
    for j,cols in enumerate(p['cols']):
        n=len(cols)*256;direct=n-sum((m^pred[t]).bit_count() for t,m in cols)
        flip=ctl.higher(n-direct,direct) if j else p['polarity']
        hits=n-direct if flip else direct;total+=hits
        votes.append([direct,n,flip,hits])
        if expand and j and hits<n:
            for t,m in cols:
                expected=m^(((1<<256)-1) if flip else 0);errors=expected^pred[t]
                while errors:
                    bit=errors&-errors;index=bit.bit_length()-1
                    updates.append((p['probes'][index][:t],(expected>>index)&1));errors^=bit
    return total,votes,updates
def multi_bind(p,node,tabs,ops,nets,ctl,independent=False):
    if node==6:return bindnode(p,node,tabs,ops,nets,ctl,independent)
    words=p['probes'];groups=[];cache={};den=0
    for cols in p['cols']:
        obs=[];bins=[[0,0] for _ in range(4)]
        for t,mask in cols:
            if t not in cache:cache[t]=[nodebits(tabs,ops,node,w[:t]) for w in words]
            for j,(a,b) in enumerate(cache[t]):
                y=mask>>j&1;bins[a+2*b][y]+=1
                if independent:obs.append((a+2*b,y))
        groups.append((bins,obs,256*len(cols)));den+=256*len(cols)
    allvotes=[];parities=[];best=-1
    for o in BIND_OPS:
        tab=nets[o][2];score=0;pv=[]
        for bins,obs,n in groups:
            raw=sum(tab[x]==y for x,y in obs) if independent else sum(b[tab[k]] for k,b in enumerate(bins))
            flip=ctl.higher(n-raw,raw);score+=n-raw if flip else raw;pv.append([raw,n,flip])
        take=ctl.higher(score+1,best+1);allvotes.append([o,score,best,take]);parities.append(pv)
        if take:op=o;best=score
    return dict(op=op,score=best,denom=den,votes=allvotes,parities=parities)
def runleaf(p,roots,seed,control,judge,room,latch):
    from search import search
    examined=[]
    def check(k):
        total,votes,adds=validate(k,p,control,True)
        examined.append((k,total))
        return votes,adds
    part,log=search(p,roots,seed,check,control,judge,room,lambda *_:True,latch)
    body=part['winner'] or part['body']
    total,votes,_=validate(body,p,control,False);election=[]
    for k,score in examined:
        take=control.higher(score+1,total+1);election.append([score,total,take])
        if take:body=k;total=score
    part.update(final_body=body,full_score=total,final_votes=votes,final_election=election)
    return part,log
