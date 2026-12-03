from pathlib import Path
import ctypes as ct
import sys
from struct import Struct
D=Path(__file__).resolve().parent

S=D.parent

P=S/'binder-msg0313'

sys.path.insert(0,str(P))

from slice313 import t, x, scoring, live, read, digest
from setup292 import HALF
from run290 import Sweep
from probe288 import U, I
OPS=(8,14,6,2)

RECORD=Struct('<QQBQQHBB')

def grade(api,frame,key):
    bits=U();score=I()
    api.grade(key,*frame.args,ct.byref(bits),ct.byref(score))
    return bits.value,score.value

class Exam:
    def __init__(self,words,ys):
        self.raw=[scoring.Frame(words[j:j+64],ys[j:j+64]) for j in range(0,len(words),64)]
        self.port=scoring.Frame(words,ys)
    def bind(self,fixed,axis,op,ys):
        outputs=sum(grade(t.apis['A'],chunk,fixed)[0]<<(64*j) for j,chunk in enumerate(self.raw))
        table=t.tables[op]
        for j,y in enumerate(ys):
            f=(outputs>>j)&1
            index0=f if axis==1 else 2*f
            index1=index0+(2 if axis==1 else 1)
            self.port.args[2][j]=y|(((table>>index0)&1)<<1)|(((table>>index1)&1)<<2)

def fixed(first,p,words,ys,verify,clock,tmp,i):
    roots,ids=first['roots'],first['ids']
    left=x.ranked(roots,ids,p,t.apis['B'].higher);order=left.copy();seen=set();segments=[];skips=[]
    while left and len(segments)<6 and clock()<1.475:
        best=0
        for j in range(1,len(left)):
            if t.apis['B'].higher(int(left[j][0] not in seen),int(left[best][0] not in seen)):best=j
        c=left.pop(best);begin=clock();end=min(1.5,begin+.25)
        x.configure(c);w=next((w for w,y in zip(words[64:],ys[64:]) if x.impossible(t.model,t.tab,w,y)),None)
        if w is not None:skips.append([len(segments),c,w]);continue
        if clock()>=end-.025:break
        r,log=x.segment(i,t.apis['B'],roots,ids,words,ys,end,clock,verify)
        r.update(choice=c,incoming=len(words)-64,begin=begin,end=clock(),deadline=end)
        assert r['end']<=end
        (tmp/f'F{len(segments)}_{i}.bin').write_bytes(log)
        seen.add(c[0]);segments.append(r)
        for e in r['events']:
            if e['proof']['witness'] is not None:words.append(e['proof']['witness']);ys.append(e['expected'])
        if r['winner'] is not None:break
    return order,segments,skips

def alternating(op,seed,donor,words,ys,exam,clock,deadline,public,verify):
    api=t.apis['B'];api.start(seed)
    def draw():return api.generator_sample()%HALF + HALF*(api.generator_sample()%HALF)
    pair=[donor,draw()];axis=1;prior_stall=False;refresh=True
    out=Sweep();log=bytearray();events=[];n=0;fresh=0;winner=None;deferred=False;begin=clock()
    while clock()<deadline-.025:
        if refresh:
            exam.bind(pair[1-axis],axis,op,ys);refresh=False
        perfect=grade(api,exam.port,pair[axis])[1]==len(ys)
        chosen=pair.copy()
        if not perfect:
            api.neighborhood(pair[axis],*exam.port.args,public,ct.byref(out))
            log.extend(RECORD.pack(*pair,axis,out.path,out.best_key,out.count,out.action,out.root_index+1));n+=1
            if out.action==255:chosen[axis]=out.best_key
            elif out.action>=4:
                net,(tap,)=joint_gate
                restart=net.run(net.zero,bytes([int(prior_stall),1])*2)[tap]
                if restart:pair=[draw(),draw()];axis=1;fresh+=1;prior_stall=False
                else:axis=1-axis;prior_stall=True
                refresh=True;continue
            else:
                pair[axis]=out.best_key;prior_stall=False;continue
        if clock()>4.1-.16:
            events.append(dict(n=n,pair=chosen,center=perfect,deferred=True));deferred=True;break
        model=t.product(*(live.behavior(scoring.document(k)) for k in chosen),op)
        proof,bit=verify(model)
        events.append(dict(n=n,pair=chosen,center=perfect,proof=proof,expected=bit))
        if proof['nonempty_z3']=='unsat':winner=chosen;break
        w=proof['witness'];assert w not in words
        words.append(w);ys.append(bit);exam=Exam(words,ys);refresh=True;prior_stall=False
    return dict(op=op,begin=begin,end=clock(),deadline=deadline,sweeps=n,fresh=fresh,events=events,winner=winner,deferred=deferred),log,exam
