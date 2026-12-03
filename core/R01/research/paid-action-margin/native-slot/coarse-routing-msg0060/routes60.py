from copy import copy
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'sparse-recall-phase-full-msg0030'))

from tree import Graph, Sparse, port, bits, transport, compare_pairs, rank_test, WORDS, Block, Merge, Tree
class MaskedBlock:
    """Score absolute signed agreement over reliable coordinates, neutral on masked coordinates."""
    def __init__(self,lib,n,keep):
        width=32;self.n=n
        g=Graph(width+2*width*n)
        self.scores=[]
        for j in range(n):
            signs=[]
            for i in range(width):
                key=port(width+i*n+j); mask=port(width+width*n+i*n+j); cue=port(i)
                # Two mutually exclusive mismatch rails. Only masked-in rails can fire.
                x=g.gate([(mask,1),(key,1),(cue,-1)],1)
                y=g.gate([(mask,1),(key,-1),(cue,1)],1)
                signs.extend([(mask,1),(x,-2),(y,-2)])
            row=[]
            for q in range(1,width+1):
                p=g.gate(signs,q-1)
                m=g.gate([(a,-w) for a,w in signs],q-1)
                row.append(g.gate([(p,1),(m,1)]))
            self.scores.append(row)
        pairs=compare_pairs(g,[[(s,1) for s in row] for row in self.scores])
        self.wake=[rank_test(g,pairs,j,n,keep) for j in range(n)]
        self.net=Sparse(lib,g)
    def read(self,cue,indices,fresh):
        frame=bits(cue,32)+b''.join(self.lookups[i] for i in indices)+b''.join(self.masks[i] for i in indices)
        out=self.net.run(self.net.zero,frame*5)
        awake=transport(out,self.wake)
        return awake,[bytes(out[r] for r in self.scores[j]) for j in awake]

class MaskMerge:
    def __init__(self,lib,n,keep):
        g=Graph(n*45)
        weights=[8192]*32+[-(1<<i) for i in range(13)]
        rows=[[(port(j*45+i),w) for i,w in enumerate(weights)] for j in range(n)]
        pairs=compare_pairs(g,rows)
        self.wake=[rank_test(g,pairs,j,n,keep) for j in range(n)]
        self.net=Sparse(lib,g)
    def select(self,ids,scores):
        raw=b''.join(s+bits(j,13) for j,s in zip(ids,scores))
        out=self.net.run(self.net.zero,raw*2)
        return tuple(sorted(ids[j] for j in transport(out,self.wake)))

class Variant:
    def __init__(self,lib,tree,leafkeys,branchkeys,mask_groups,beam,masked):
        self.tree=tree;self.beam=beam
        leafmasks,branchmasks=mask_groups
        proto=MaskedBlock(lib,16,beam) if masked else Block(lib,32,branchkeys,beam)
        def transplanted(keys,masks):
            part=copy(proto)
            part.lookups=[bytes((key>>i)&1 for key in keys) for i in range(len(WORDS))]
            if masked:part.masks=[bytes((m>>i)&1 for m in masks) for i in range(len(WORDS))]
            return part
        self.root=transplanted(branchkeys,branchmasks)
        self.middle=[transplanted(leafkeys[i:i+16],leafmasks[i:i+16]) for i in range(0,256,16)]
        self.leafmerge=(MaskMerge if masked else Merge)(lib,beam*beam,beam)
        self.bodymerge=Merge(lib,4*beam,4)
    def route(self,cue,indices,fresh=True):
        roots=self.root.read(cue,indices,True)[0]
        ids=[];scores=[]
        for root in roots:
            js,rails=self.middle[root].read(cue,indices,True)
            ids.extend(16*root+j for j in js);scores.extend(rails)
        leaves=self.leafmerge.select(ids,scores)
        ids=[];scores=[]
        for leaf in leaves:
            js,rails=self.tree.bottom[leaf].read(cue,indices,True)
            ids.extend(self.tree.leaves[leaf][j] for j in js);scores.extend(rails)
        return self.bodymerge.select(ids,scores),roots,leaves
