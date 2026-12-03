import ctypes
import sys
from pathlib import Path
H=Path(__file__).resolve().parent

S=H.parent

sys.path.insert(0,str(S/'binder-msg0261'))

import run261 as prior
from ide_component_discovery import column
sys.path.insert(0,str(S/'binder-msg0259'))

from screen259 import native
live=prior.live

exp=prior.starts.p.exp

def legal(d):
    return (d['thresholds']==[0]*5 and len(d['weights'])==5 and len(d['input_weights'])==1
            and all(len(row)==5 and all(w in (-1,0,1) for w in row) for row in d['weights']+d['input_weights'])
            and d.get('ticks',1)==1)

def shortlist(bank,arm,cue,ix,world):
    if arm=='A':return tuple(range(len(world['docs']))),(),()
    if arm=='D':return tuple(range(6)),(),()
    router=bank.router
    if arm=='C':return router.route(cue,ix,True)
    roots,_=router.root.read(cue,ix,True)
    ids=[];scores=[]
    for root in roots:
        slots,values=router.middle[root].read(cue,ix,True)
        ids.extend(16*root+i for i in slots)
        scores.extend(values)
    leaves=router.leafmerge.select(ids,scores)
    ranked=[]
    for leaf in leaves:
        addresses=bank.scalar.leaves[leaf]
        n=len(addresses)
        projected=(ctypes.c_uint32*n)()
        table=router.tree.bottom[leaf].lookups
        bank.dll.project259(n,b''.join(table[k] for k in ix),projected)
        for address,value in zip(addresses,projected):
            distance=(cue^value).bit_count()
            ranked.append((min(distance,32-distance),address))
    return tuple(sorted(j for _,j in sorted(ranked)[:6])),roots,leaves
