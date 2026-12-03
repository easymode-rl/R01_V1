from logic import *
from random import Random
def contexts(i,held):
    prob=[]
    for node,(lo,width) in enumerate(NODES[:-1]):
        rng=Random(f'0525-context-{i}-{node}');outside=8-width
        cols=rng.sample(range(1,16),4)+[rng.randrange(1,16) for _ in range(outside-4)]
        # Require the 16 balanced context codewords to be distinct.
        while True:
            cs=[sum(((x&c).bit_count()%2)<<j for j,c in enumerate(cols)) for x in range(16)]
            if len(set(cs))==16:break
            cols[:4]=[1,2,4,8]
        sh=rng.sample(range(1<<outside),9);words=drawbanks(rng,256,width,[9],set())
        keep=[]
        for shift in ([0]*9,sh):
            drop=set()
            for w in held:
                if len(w)>9:continue
                mask=(1<<lo)-1
                outs=[(x&mask)|((x>>(lo+width))<<lo) for x in w]
                c=outs[0]^shift[0]
                if c in cs and all(v==c^s for v,s in zip(outs,shift)):
                    inner=[(x>>lo)&((1<<width)-1) for x in w]
                    if any(z[:len(w)]==inner for z in words):drop.add(len(w))
            # The seed cue uses tick 9; ensure its observations are also disjoint.
            assert 9 not in drop
            keep.append(sorted(set(range(1,10))-drop))
        prob.append(dict(words=words,contexts=cs,shift=sh,keep=keep))
    return prob
