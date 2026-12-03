"""Validate the black-box contract, build the public exam, and isolate proof inputs."""
from model import *
from random import Random
def table(rows,alphabet,outputs):
    if not isinstance(rows,list) or not rows:raise ValueError('Expected a nonempty Mealy state table with reset state 0.')
    for row in rows:
        if len(row)!=alphabet:raise ValueError('Wrong transition-table alphabet.')
        for y,q in row:
            if type(y) is not int or not 0<=y<1<<outputs or type(q) is not int or not 0<=q<len(rows):raise ValueError('Invalid output or next state.')
    return rows
def sequence(w,m):
    if not isinstance(w,list) or not w or any(type(x) is not int or not 0<=x<1<<m for x in w):raise ValueError('Expected a nonempty sequence of input vectors.')
    return w
def intake(request,m,bits):
    r=read(request)
    start=r.get('start_seed',1);motor=r.get('motor_seed',2)
    if any(type(v) is not int or not 0<v<2**31 for v in (start,motor)):raise ValueError('Seeds must be positive 31-bit integers.')
    excluded=[sequence(w,m) for w in r.get('exclude_words',[])]
    seen=set(map(tuple,excluded))
    if 'machine' in r:
        spec=table(r['machine'],1<<m,bits)
        answer=lambda w:response(spec,w)
        refs=[dict(machine=spec,channel=c) for c in range(bits)]
    elif m==8:
        from logic import small_tree
        refs=r['channels']
        if len(refs)!=bits:raise ValueError('Need one reference controller per output.')
        for ch in refs:
            if len(ch['tabs'])!=4 or len(ch['ops'])!=3 or any(type(o) is not int or not 1<=o<=14 for o in ch['ops']):raise ValueError('Invalid four-motif reference tree.')
            for t in ch['tabs']:
                table(t,4,1)
                if t[0][0][1]!=0:raise ValueError('Factored references require a zero-input reset self-loop. Use machine for other contracts.')
        answer=lambda w:sum(small_tree(ch['tabs'],ch['ops'],w)<<c for c,ch in enumerate(refs))
        spec=None
    else:raise ValueError('Missing reference machine.')
    examples=r.get('examples',[])
    if len(examples)>256:raise ValueError('Public bank exceeds 256 examples.')
    words=[];labels=[]
    for e in examples:
        w=sequence(e['word'],m);k=tuple(w)
        if k in seen:raise ValueError('Duplicate or excluded public sequence.')
        seen.add(k);y=answer(w)
        if e.get('value',y)!=y:raise ValueError('Inconsistent public label.')
        words.append(w);labels.append(y)
    rng=Random(f'msg0482:density:v1:{m}:{r.get("exam_seed",start)}')
    while len(words)<256:
        length=rng.choice([9] if len(words)<160 else range(1,14))
        w=[rng.randrange(1<<m) for _ in range(length)]
        if tuple(w) not in seen:seen.add(tuple(w));words.append(w);labels.append(answer(w))
    p=dict(i=0,m=m,bits=bits,start=start,motor=motor,w=words,y=labels)
    save(D/'public.json',[p])
    if m==8:
        from contexts import contexts,NODES
        (D/'private').mkdir()
        for c,ch in enumerate(refs):save(D/'private'/f'{c}.json',ch)
        probes=r.get('probes')
        if probes is None:probes=[contexts(start+c,excluded) for c in range(bits)]
        if len(probes)!=bits:raise ValueError('Expected one bank of clamped contexts per channel.')
        for bank in probes:
            if len(bank)!=6:raise ValueError('Expected six node probe banks.')
            for (lo,width),q in zip(NODES,bank):
                if len(q['words'])!=256 or any(len(sequence(w,width))!=9 for w in q['words']):raise ValueError('Invalid clamped trajectories.')
                if len(set(q['contexts']))!=16 or len(q['shift'])!=9 or any(type(v) is not int or not 0<=v<1<<(8-width) for v in q['contexts']+q['shift']):raise ValueError('Invalid clamped contexts.')
                if len(q['keep'])!=2 or any(not set(times)<=set(range(1,10)) or 9 not in times for times in q['keep']):raise ValueError('Invalid tick mask.')
        save(D/'probes.json',probes)
        save(D/'exclude.json',[[digest(w) for w in excluded] for _ in refs])
    return p,spec
