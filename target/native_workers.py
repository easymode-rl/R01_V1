import ctypes
from trial300 import t
def choose_six(bank,arm,cue,ix,world):
    assert arm=='B'
    router=bank.router
    roots,_=router.root.read(cue,ix,True)
    ids=[];scores=[]
    for root in roots:
        slots,values=router.middle[root].read(cue,ix,True)
        ids.extend(16*root+j for j in slots);scores.extend(values)
    leaves=router.leafmerge.select(ids,scores)
    candidates=[]
    for leaf in leaves:
        addrs=bank.scalar.leaves[leaf];table=router.tree.bottom[leaf].lookups
        projections=(ctypes.c_uint32*len(addrs))()
        bank.dll.project259(len(addrs),b''.join(table[j] for j in ix),projections)
        for addr,value in zip(addrs,projections):
            distance=(value^cue).bit_count()
            candidates.append((addr,abs(32-2*distance)))
    # Stable address order is the filed tie rule. Each election uses Role 12.
    candidates.sort(key=lambda item:item[0])
    picked=[]
    for _ in range(6):
        top=0
        for j in range(1,len(candidates)):
            if t.apis['A'].higher(candidates[j][1],candidates[top][1]):top=j
        picked.append(candidates.pop(top)[0])
    return tuple(sorted(picked)),roots,leaves
