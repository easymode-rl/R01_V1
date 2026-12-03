from copy import copy
from pathlib import Path
import sys
HERE = Path(__file__).resolve().parent

sys.path.insert(0,str(HERE.parent/'wide-recall-msg0027'))

from native_wide import Block
from common import Graph, Sparse, port, bits, transport, compare_pairs, rank_test, WORDS, old
class Merge:
    def __init__(self,lib,count,keep):
        weights=[4*8192]*16+[8192]*3+[-(1<<i) for i in range(13)]
        graph=Graph(len(weights)*count)
        scores=[[(port(j*len(weights)+i),w) for i,w in enumerate(weights)] for j in range(count)]
        pairs=compare_pairs(graph,scores)
        self.rails=[rank_test(graph,pairs,j,count,keep) for j in range(count)]
        self.net=Sparse(lib,graph)
    def select(self,addresses,scorebits):
        frame=b''.join(s+bits(j,13) for j,s in zip(addresses,scorebits))
        state=self.net.run(self.net.zero,frame*2)
        return tuple(sorted(addresses[j] for j in transport(state,self.rails)))

class Tree:
    def __init__(self,lib,sigs,leaves,leaf_keys,branch_keys):
        shapes={}
        def block(keys,keep):
            size=len(keys)
            if (size,keep) not in shapes:
                shapes[size,keep]=Block(lib,32,keys,keep)
            result=copy(shapes[size,keep])
            result.lookups=[bytes((key>>i)&1 for key in keys) for i in range(len(WORDS))]
            result.state=result.net.zero
            result.count=0
            return result
        self.leaves=leaves
        self.root=block(branch_keys,2)
        self.middle=[block(leaf_keys[j:j+16],2) for j in range(0,256,16)]
        self.bottom=[block([sigs[j] for j in ids],4) for ids in leaves]
        self.blocks=[self.root,*self.middle,*self.bottom]
        self.pick_leaf=Merge(lib,4,2)
        self.pick_body=Merge(lib,8,4)
    def reset(self):
        for b in self.blocks:
            b.state=b.net.zero
            b.count=0
    def route(self,cue,indices,fresh=False):
        branches=self.root.read(cue,indices,fresh)[0]
        ids=[];scores=[]
        for group in branches:
            local,rails=self.middle[group].read(cue,indices,fresh)
            ids.extend(16*group+i for i in local)
            scores.extend(rails)
        leaves=self.pick_leaf.select(ids,scores)
        ids=[];scores=[]
        for leaf in leaves:
            local,rails=self.bottom[leaf].read(cue,indices,fresh)
            ids.extend(self.leaves[leaf][i] for i in local)
            scores.extend(rails)
        return self.pick_body.select(ids,scores),branches,leaves
    def train(self,cue,indices,scores):
        def upper_quarter(values):
            threshold=sorted(values,reverse=True)[(len(values)-1)//4]
            return bytes(v>=threshold for v in values)
        feedback=upper_quarter(scores)
        leaf_best=[max(scores[j] for j in ids) for ids in self.leaves]
        branch_best=[max(leaf_best[j:j+16]) for j in range(0,256,16)]
        self.root.train(cue,indices,upper_quarter(branch_best))
        leaf_feedback=upper_quarter(leaf_best)
        for j,b in enumerate(self.middle):
            b.train(cue,indices,leaf_feedback[16*j:16*j+16])
        for ids,b in zip(self.leaves,self.bottom):
            b.train(cue,indices,bytes(feedback[i] for i in ids))
