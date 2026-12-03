from word_model import *
import struct
from trial300 import live,scoring
REC=struct.Struct('<QQQHBBQHH')
MASK=(1<<64)-1
P3=[3**j for j in range(30)]
def make_perm(tap):
    p=list(range(5));p[4],p[tap]=p[tap],p[4]
    digits=[(6*p[i//6]+(0 if i%6==0 else 1+p[i%6-1])) for i in range(30)]
    return digits,[2*digits[j//2]+j%2 for j in range(60)]
PM=[make_perm(j) for j in range(5)]
@lru_cache(40000)
def perm(k,tap):
    if tap==4:return k
    ret=0
    for target in PM[tap][0]:
        k,d=divmod(k,3);ret+=d*P3[target]
    return ret
def move(k,j):
    p=P3[j//2];d=k//p%3;return k+(((d+1+j%2)%3)-d)*p
class Grader:
    def __init__(self,words,ys,taps):
        self.taps=taps;self.frames=[scoring.Frame(words,[(y>>j)&1 for y in ys]) for j in range(len(taps))]
        self.truth=[sum(((y>>j)&1)<<u for u,y in enumerate(ys[:64])) for j in range(len(taps))]
    def one(self,k):
        v=r=0
        for tap,f,truth in zip(self.taps,self.frames,self.truth):
            col,h=f.grade(perm(k,tap));v+=h;r+=64-(col^truth).bit_count()
        return v,r
    def sweep(self,k):
        scores=[0]*60;raw=[0]*60
        for tap,f,truth in zip(self.taps,self.frames,self.truth):
            f.sweep(perm(k,tap))
            for j,index in enumerate(PM[tap][1]):
                scores[j]+=f.score[index];raw[j]+=64-(f.pub[index]^truth).bit_count()
        return scores,raw
def search(p,roots,seed,spec,lanes,taps,clock,cap,previous,log):
    # Same comparison, move, nomination, remaining-root and fresh-restart
    # schedule as run292. Proof, public grading and timers are referee functions.
    raw_targets=p['y'];wanted=lambda y:out(y,lanes)
    words=p['w'][:];ys=list(map(wanted,raw_targets));m=len(taps)
    labels=sum((y&1)<<j for j,y in enumerate(ys[:64]))
    judge=Grader(words,ys,taps);api.start(seed);control.start(0)
    best=-1;champ=None;events=[];won=None;seen=set(roots);fresh=rest=steps=0;stop=False
    def mark(v,k):
        nonlocal best,champ
        if api.higher(v+1,best+1):best,champ=v,k;publish(k,v)
    def submit(k,kind):
        nonlocal won,judge,stop
        if clock()>cap-.18:stop=True;return
        proof=prove(previous+[(machine(k,taps),lanes)],spec)
        w=proof['w'];events.append(dict(step=steps,k=k,kind=kind,proof=proof))
        if w is None:won=k;claim(k,proof);return
        assert w not in words
        words.append(w);ys.append(wanted(response(spec,w)));judge=Grader(words,ys,taps)
    while True:
        base=-1;center=None
        for k in roots:
            v,r=judge.one(k);mark(r,k)
            if api.higher(v+1,base+1):base,center=v,k
        if base!=len(words)*m:break
        submit(center,'initial')
        if won is not None or stop:break
    remaining=[j for j in range(30) if j!=roots.index(center)]
    while won is None and not stop and clock()<cap-.045:
        parent=center;base,_=judge.one(parent);scores,raw=judge.sweep(parent)
        best_score=base;chosen=parent;high=-1;rawkey=None;h=1469598103934665603;nom=-1
        api.scan_begin(60);count=0
        while True:
            slot=api.scan_slot();assert 0<=slot<60 and count<60
            k=move(parent,slot);s=scores[slot];r=raw[slot]
            if api.higher(r+1,high+1):high,rawkey=r,k
            better=api.higher(s,best_score)
            if better:best_score,chosen=s,k
            h=((h^(slot+64*(s+1024*better)))*1099511628211)&MASK;count+=1
            if s==len(words)*m:action=255;break
            if api.scan_next():
                mask=api.higher(best_score,base);lane=control.choose([mask,0,0])
                action=lane if mask else 4+lane
                if not mask:nom=[api.motor_word()%30 for _ in range(3)][lane]
                break
        mark(high,rawkey);steps+=1
        log.extend(REC.pack(parent,chosen,rawkey,count,action,nom+1,h,best_score,high))
        if action==255:submit(chosen,'neighbor')
        elif action>=4:
            rest+=1
            if remaining:center=roots[remaining.pop(nom%len(remaining))]
            else:
                while True:
                    center=api.generator_sample()%(3**15)+(3**15)*(api.generator_sample()%(3**15))
                    if center not in seen:break
                seen.add(center);fresh+=1
                v,r=judge.one(center);mark(r,center)
                if v==len(words)*m:submit(center,'generated')
        else:center=chosen
    return dict(winner=won,emitted=won if won is not None else champ,best_public=best,events=events,sweeps=steps,fresh=fresh,restarts=rest,lanes=lanes,taps=taps,logsha=log.digest.hexdigest())
