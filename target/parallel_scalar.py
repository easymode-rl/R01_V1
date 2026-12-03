from solver296 import *
from trial300 import impossible
def segment(i,api,roots,ids,base_words,base_labels,deadline,cpu,verify,publish=lambda k,v:None,claim=lambda k,v:None,stream_log=None):
    p=t.public[i];words=list(base_words);labels=list(base_labels);dead=False
    seed=Random(p['motor']).randrange(1,1<<31);seed=p.get('stream_seed',seed);api.start(seed)
    frame=t.Frame(words,labels);events=[];trace=[];log=bytearray() if stream_log is None else stream_log;seen_score=-1
    winner=None;deferred=False;evals=0;restarts=0;ascents=0;sweeps=0
    def mark(score,k):
        nonlocal seen_score
        if api.higher(score+1,seen_score+1):seen_score=score;trace.append([evals,score,k]);publish(k,score)
    def proof(k,kind):
        nonlocal winner,deferred,frame,dead
        if cpu()>deadline-.16:deferred=True;return
        result,bit=verify(t.composed(live.behavior(scoring.document(k))))
        events.append(dict(kind=kind,edit=evals,key=k,visible=len(words),proof=result,expected=bit))
        if result['nonempty_z3']=='unsat':winner=k;claim(k,result);return
        assert result['witness'] not in words
        words.append(result['witness']);labels.append(bit);dead=impossible(t.model,t.tab,words[-1],bit);frame=t.Frame(words,labels)
    while True:
        center=roots[0];base=frame.grade(center)[1]
        for k in roots:
            col,s=frame.grade(k);mark(64-(col^p['labels']).bit_count(),k)
            if api.higher(s,base):center,base=k,s
        if base!=len(words):break
        proof(center,"initial")
        if dead or deferred or winner is not None:break
    remaining=[j for j in range(30) if j!=roots.index(center)]
    starter_keys=set(roots);fresh_count=0;collisions=0;generated=sha256()
    out=Sweep()
    while winner is None and not deferred and not dead and cpu()<deadline-.025:
        api.neighborhood(center,*frame.args,p['labels'],c.byref(out))
        sweeps+=1;evals+=out.count;peak=out.raw_score
        if api.higher(peak+1,seen_score+1):
            frame.sweep(center)
            best_raw=-1; elected=None
            for j in range(out.count):
                value=64-(frame.pub[j]^p['labels']).bit_count()
                if api.higher(value+1,best_raw+1):best_raw=value;elected=frame.keys[j]
            assert best_raw==peak and elected==out.raw_key
            mark(best_raw,elected)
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
    return dict(i=i,roots=roots,ids=list(ids),randoms=p['start_hash'],stream_seed=seed,motor_seed=p['motor'],decision_hash=(sha256(log).hexdigest() if stream_log is None else stream_log.digest.hexdigest()),cpu_s=cpu(),trace=trace,best=seen_score,deferred=deferred,dead=dead,winner=winner,edits=evals,events=events,sweeps=sweeps,restarts=restarts,remaining=len(remaining),fresh=fresh_count,collisions=collisions,generator_sha=generated.hexdigest()),log
