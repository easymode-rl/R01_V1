from common import *
class Block:
    def __init__(self,lib,width,signatures,keep):
        self.width=width
        self.lookups=[bytes((s>>i)&1 for s in signatures) for i in range(len(WORDS))]
        self.count=0
        self.n=len(signatures)
        strobe=width*(1+self.n)
        g=Graph(strobe+1+self.n)
        half=width//2
        self.weights=[4]*half+[1]*3
        self.scores=[]
        for j in range(self.n):
            diff=[]
            for i in range(width):
                key=port(width+i*self.n+j)
                cue=port(i)
                diff.extend([g.gate([(key,1),(cue,-1)]),g.gate([(cue,1),(key,-1)])])
            close=[]
            for q in range(half+1,width+1):
                a=g.gate([(x,-1) for x in diff],-(width-q)-1)
                b=g.gate([(x,1) for x in diff],q-1)
                close.append(g.gate([(a,1),(b,1)]))
            reads=[[],[],[]]
            for level in range(half+1):
                terms=[(close[level-1],1)] if level else []
                if level<half:terms.append((close[level],-1))
                match=g.gate(terms,0 if level else -1)
                write=g.gate([(match,1),(port(strobe),1)],1)
                last=port(strobe+1+j)
                for col in reads:
                    mem=g.gate()
                    setbit=g.gate([(write,1),(last,1)],1)
                    clear=g.gate([(write,1),(last,-1)])
                    g.rows[mem][0].update({mem:1,setbit:1,clear:-1})
                    col.append(g.gate([(match,1),(mem,1)],1))
                    last=mem
            self.scores.append(close+[g.gate([(x,1) for x in col]) for col in reads])
        pairs=compare_pairs(g,[list(zip(row,self.weights)) for row in self.scores])
        self.wake=[rank_test(g,pairs,j,self.n,keep) for j in range(self.n)]
        self.net=Sparse(lib,g)
        self.state=self.net.zero

    def frame(self,cue,indices):
        return bits(cue,self.width)+b''.join(self.lookups[i] for i in indices)

    def read(self,cue,indices,fresh):
        self.count+=self.n
        raw=self.frame(cue,indices)+bytes(1+self.n)
        out=self.net.run(self.net.zero if fresh else self.state,raw*9)
        awake=transport(out,self.wake)
        return awake,[bytes(out[r] for r in self.scores[j]) for j in awake]

    def train(self,cue,indices,rewards):
        raw=self.frame(cue,indices)
        quiet=raw+b'\x00'+bytes(rewards)
        pulse=raw+b'\x01'+bytes(rewards)
        self.state=self.net.run(self.state,quiet*9+pulse+quiet*4)
