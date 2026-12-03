from run292 import *
import trial296 as t
def systematic(arm,i,tmp):
    bank,panel,specs=t.bank,t.public,t.exam
    p=panel[i];job=t.job;verify=t.checker(specs[i]['spec'])
    words=list(p['words']);labels=[(p['labels']>>j)&1 for j in range(64)]
    wall=perf_counter();cpu0=job.seconds()
    def cpu():return job.seconds()-cpu0
    ix=t.cue(words)
    ids,*_=prev.prev.previous.shortlist(bank,'B',p['labels']&0xffffffff,ix,None)
    starts=live.components(p['start'],24)
    assert len(set(ids))==6 and digest(starts)==p['start_hash']
    roots=[scoring.key(x) for x in starts+[bank.docs[k] for k in ids]]
    t.policy(arm,i,roots,ids,words,p['labels'])
    seed=Random(p['motor']).randrange(1,1<<31);api.start(seed)
    frame=t.Frame(words,labels);events=[];trace=[];log=bytearray();seen_score=-1
    winner=None;deferred=False;evals=0;restarts=0;ascents=0;sweeps=0
    def mark(score,k):
        nonlocal seen_score
        if score>seen_score:seen_score=score;trace.append([evals,score,k])
    def proof(k,kind):
        nonlocal winner,deferred,frame
        if cpu()>5.96:deferred=True;return
        result,bit=verify(t.composed(live.behavior(scoring.document(k))))
        events.append(dict(kind=kind,edit=evals,key=k,visible=len(words),proof=result,expected=bit))
        if result['nonempty_z3']=='unsat':winner=k;return
        assert result['witness'] not in words
        words.append(result['witness']);labels.append(bit);frame=t.Frame(words,labels)
    while True:
        center=roots[0];base=frame.grade(center)[1]
        for k in roots:
            col,s=frame.grade(k);mark(64-(col^p['labels']).bit_count(),k)
            if api.higher(s,base):center,base=k,s
        if base!=len(words):break
        proof(center,"initial")
        if deferred or winner is not None:break
    remaining=[j for j in range(30) if j!=roots.index(center)]
    starter_keys=set(roots);fresh_count=0;collisions=0;generated=sha256()
    out=Sweep()
    while winner is None and not deferred and cpu()<6.078:
        api.neighborhood(center,*frame.args,p['labels'],c.byref(out))
        sweeps+=1;evals+=out.count;mark(out.raw_score,out.raw_key)
        parent=center
        if out.action==255:
            proof(out.best_key,"neighbor")
            # A SAT witness invalidates the partial ranking. Rescan the same parent.
        elif out.action>=4:
            restarts+=1
            if remaining:
                center=roots[remaining.pop(out.root_index%len(remaining))]
            else:
                while True:
                    lo=api.generator_sample();hi=api.generator_sample()
                    generated.update(pair.pack(lo,hi))
                    center=lo%HALF+HALF*(hi%HALF)
                    if center not in starter_keys:break
                    collisions+=1
                starter_keys.add(center);fresh_count+=1
                col,score=frame.grade(center)
                mark(64-(col^p['labels']).bit_count(),center)
                if score==len(words):proof(center,"generated")

        else:
            center=out.best_key;ascents+=1
        log.extend(record.pack(parent,out.path,out.best_key,out.count,out.action,out.root_index+1,center))
    cpu_s=cpu();wall_s=perf_counter()-wall
    assert cpu_s<=6.1,(i,cpu_s)
    Path(tmp,f'{i}.bin').write_bytes(log)
    return dict(selected=t.selected,options=t.options,i=i,ids=list(ids),randoms=p['start_hash'],roots=roots,motor_seed=p['motor'],stream_seed=seed,
                fresh=fresh_count,remaining=len(remaining),collisions=collisions,generator_sha=generated.hexdigest(),winner=winner,edits=evals,sweeps=sweeps,restarts=restarts,ascents=ascents,events=events,best=seen_score,
                trace=trace,cpu_s=cpu_s,wall_s=wall_s,deferred=deferred,decision_hash=sha256(log).hexdigest())
