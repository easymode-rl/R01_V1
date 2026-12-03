from trial525 import channel
import solver522
from solver522 import *
from math import fsum, log2
from collections import Counter

def entropy(n):
    a=min(n,256-n)/256
    return -a*log2(a)-(1-a)*log2(1-a) if a else 0.

def run(f,p,probes,bank,ctl,nets,oracles,start,replay=None):
    if replay:from replay import Replay
    cls=Replay if replay else Driver
    qs=[channel(p,c) for c in range(4)]
    ds=[cls(f,q['i'],ctl,nets,o,replay['channels'][c] if replay else None) for c,(q,o) in enumerate(zip(qs,oracles))]
    leaf=cls(f,qs[0]['i'],ctl,nets,oracles[0],replay['leaf'] if replay else None)
    leaf.p=qs[0];leaf.probes=probes[0];leaf.primary=[];leaf.cues=[]
    leaf.bank=bank;leaf.inv=nets[1][2][:2];leaf.pol=[0]*4
    leaf.repairs=[[] for _ in range(4)];leaf.count=Counter()
    pool=[];view_cache={};expanded=set()
    original=solver522.ask
    def pooled(_,a,prob,oracle,role):
        records=[original(q,a,probes[c][a],oracles[c],role) for c,q in enumerate(qs)]
        scores=[]
        for cue,paper,meta in records:
            rec=meta['rounds'][-1]
            scores.append(fsum(entropy(n) for n in rec['sums'][rec['context']]))
        ranks=sorted(set(scores));best=-1;votes=[]
        for c,s in enumerate(scores):
            rank=ranks.index(s);take=role.higher(rank+1,best+1);votes.append([rank,best,take])
            if take:best=rank;pick=c
        pool.append(dict(c=pick,scores=scores,votes=votes,contexts=[r[2] for r in records]))
        view_cache[a]=(pick,records)
        return records[pick]

    def repair_exam(a):
        if a in expanded:return
        pick,records=view_cache[a]
        # Use the original cue for wakes even after expansion.
        cue,anchor,meta=records[pick]
        groups=[];words=[];labels=[]
        for c,(_,view,m) in enumerate(records):
            ticks=list(reversed(m['rounds'][-1]['active']))
            assert len(view['y'])==256*len(ticks)
            groups.extend([c,t] for t in ticks)
            words.extend(view['w']);labels.extend(view['y'])
        paper=dict(anchor,w=words,y=labels,view_ticks=groups)
        lesson_meta=dict(meta,denom=len(labels),exam=digest([words,labels]),view_ticks=groups)
        leaf.primary[a]=paper;leaf.cues[a]=(cue,lesson_meta);expanded.add(a)
    keys=[None]*4
    try:
        solver522.ask=pooled
        limit=replay['leaf']['waveargs'][0]['limit'] if replay else min(8,float(os.environ["R01_SEARCH_CAP"])/4)-(perf_counter()-start)-.03
        leaf.wave(list(range(4)),keys,True,0,limit)
    finally:solver522.ask=original
    exams=[dict(q,w=list(q['w']),y=list(q['y'])) for q in qs]
    for c,d in enumerate(ds):
        d.start=start;d.budget=float(os.environ["R01_SEARCH_CAP"])-1
        d.prep(qs[c],probes[c])
    def bind(c,k,kind):
        d=ds[c];ph,ts=d.bind(k,exams[c],kind)
        z=d.proof(k,ts,ph['ops']) if not ph['misses'] else None
        return len(d.phases)-1,z
    wins=[bind(c,keys,'initial') for c in range(4)]
    def perfect(pair):return bool(pair[1] and pair[1]['result']=='unsat')
    pass1=[perfect(v) for v in wins]
    def rank(c,w):
        ph=ds[c].phases[w[0]]
        return (int(perfect(w)),ph['public'],-len(ph['misses']))
    def prefers(old,new):
        # Lexicographic choice via native Role 12. Encodings for scores fit the caller.
        votes=[]
        for left,right in zip(old,new):
            offset=max(0,-min(left,right))
            a,b=left+offset,right+offset
            up=ctl.higher(b,a);down=ctl.higher(a,b);votes.append([a,b,up,down])
            if up or down:return bool(up),votes
        return False,votes
    tried=[set() for _ in ds];rounds=[];allow=[];pos=0
    def room(need):
        remaining=replay['allow'][len(allow)] if replay else float(os.environ["R01_SEARCH_CAP"])-1-(perf_counter()-start)
        allow.append(remaining)
        return remaining>=need
    # Cycle across unproved output channels; each confirmed channel stays locked.
    for rnd in range(1,17):
        if all(map(perfect,wins)) or not room(4):break
        chosen=None
        for offset in range(4):
            c=(pos+offset)%4;idx,z=wins[c];ph=ds[c].phases[idx]
            if perfect(wins[c]):continue
            todo=[(z['w'],z['label'])] if z and z['result']=='sat' else []
            todo += [(exams[c]['w'][j],exams[c]['y'][j]) for j in ph['misses']]
            chosen=next(((c,w,y) for w,y in todo if tuple(w) not in tried[c]),None)
            if chosen:break
        if chosen is None:break
        c,w,y=chosen;pos=(c+1)%4;tried[c].add(tuple(w));d=ds[c];exam=exams[c]
        if w not in exam['w']:exam['w'].append(w);exam['y'].append(y)
        rr=dict(channel=c,word=w,y=y,axes=[]);rounds.append(rr)
        d.expand(w);new=bind(c,keys,'fixed')
        # Compare against incumbent on the same augmented bank (one new CE at most).
        old=wins[c];oldph=d.phases[old[0]];ts=[machine(tuple(k),2) for k in keys]
        oldmiss=sum(small_tree(ts,oldph['ops'],ww)!=yy for ww,yy in zip(exam['w'],exam['y']))
        take,rr['fixed_votes']=prefers((int(perfect(old)),oldph['public'],-oldmiss),rank(c,new))
        if take:wins[c]=new
        if perfect(wins[c]) or small_tree(ts,d.phases[wins[c][0]]['ops'],w)==y:continue
        axes,lessons,rr['local']=d.locate(w,keys,leaf.pol,rnd)
        if not axes or not room(4.6):continue
        rr['axes']=axes;oldpol=leaf.pol.copy();candidate=keys.copy()
        for a in axes:
            repair_exam(a)
            leaf.repairs[a].extend(lessons[a])
        # Leave two seconds for joint rebinding and proof; the controller's
        # outer clock also reserves a second for final verification and drain.
        if not room(3.8):break
        leaf.wave(axes,candidate,False,rnd,allow[-1]-2.0)
        assert all(candidate[j]==keys[j] for j in range(4) if j not in axes)
        if candidate==keys:continue
        trial=[bind(j,candidate,'shared repair') for j in range(4)]
        # A global candidate may replace the shared layer only if every locked proof survives.
        locked=all(not perfect(a) or perfect(b) for a,b in zip(wins,trial))
        def score(items):
            return (sum(map(perfect,items)),sum(rank(j,v)[1] for j,v in enumerate(items)))
        take,rr['global_votes']=prefers(score(wins),score(trial))
        rr['preserves']=locked;rr['accepted']=locked and take
        if locked and take:keys,wins=candidate,trial
        else:leaf.pol=oldpol
    solved=all(map(perfect,wins))
    stamp=(replay['proof_wall'] if replay else perf_counter()-start) if solved else None
    out=[]
    for c,(d,(pick,z)) in enumerate(zip(ds,wins)):
        ph=d.phases[pick];assert ph['keys']==keys
        out.append(dict(keys=keys,ops=ph['ops'],pick=pick,solved=perfect(wins[c]),phases=d.phases,zs=d.zs,ctxlog=d.ctxlog))
    return dict(pass1=pass1,channels=out,leaf=dict(waveargs=leaf.waveargs),pool=pool,rounds=rounds,allow=allow,solved=solved,proof_wall=stamp),leaf.count

def tree(f,p,probes,bank,ctl,start):
    oracles=[Oracle(4*p['i']+c) for c in range(4)]
    try:return run(f,p,probes,bank,ctl,gates(ctl.lib),oracles,start)[0]
    finally:
        for o in oracles:o.close()

