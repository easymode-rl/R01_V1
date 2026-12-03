from tree import Graph, Sparse, bits, port, compare_pairs, rank_test, transport
class Block:
    def __init__(self,lib,n,top):
        self.n=n;g=Graph(64+64*n)
        self.score=[]
        for j in range(n):
            terms=[]
            for i in range(32):
                cue=port(i);active=port(32+i);key=port(64+i*n+j);reliable=port(64+32*n+i*n+j)
                gate=g.gate([(active,1),(reliable,1)],1)
                a=g.gate([(gate,1),(key,1),(cue,-1)],1)
                b=g.gate([(gate,1),(key,-1),(cue,1)],1)
                terms.extend([(gate,1),(a,-2),(b,-2)])
            row=[]
            for k in range(1,33):
                hi=g.gate(terms,k-1);lo=g.gate([(i,-v) for i,v in terms],k-1)
                row.append(g.gate([(hi,1),(lo,1)]))
            self.score.append(row)
        comp=compare_pairs(g,[[(rail,1) for rail in r] for r in self.score])
        self.win=[rank_test(g,comp,j,n,top) for j in range(n)];self.net=Sparse(lib,g)
    def read(self,cue,active,ix,cols,consensus):
        n=self.n
        frame=bits(cue,32)+bits(active,32)+b''.join(cols[i] for i in ix)+(b''.join(consensus[i] for i in ix) if consensus is not None else b'\x01'*(32*n))
        state=self.net.run(self.net.zero,frame*6);ids=transport(state,self.win)
        return ids,[bytes(state[r] for r in self.score[j]) for j in ids]

class Merge:
    def __init__(self,lib,n,keep,address_width):
        self.w=address_width;scale=1<<self.w
        weights=[scale]*32+[-(1<<i) for i in range(self.w)]
        g=Graph(n*len(weights));rows=[[(port(j*len(weights)+i),v) for i,v in enumerate(weights)] for j in range(n)]
        pairs=compare_pairs(g,rows);self.win=[rank_test(g,pairs,i,n,keep) for i in range(n)];self.net=Sparse(lib,g)
    def take(self,ids,score):
        f=b''.join(s+bits(a,self.w) for a,s in zip(ids,score))
        state=self.net.run(self.net.zero,f*2)
        return tuple(sorted(ids[j] for j in transport(state,self.win)))

class Router:
    def __init__(self,b):
        self.b=b;self.coarse=Block(b.lib,16,3)
        self.fine={n:Block(b.lib,n,4) for n in set(map(len,b.leaves))}
        self.midmerge=Merge(b.lib,9,3,8);self.endmerge=Merge(b.lib,12,4,14)
    def route(self,cue,active,ix):
        base=self.b.router
        roots,_=self.coarse.read(cue,active,ix,base.root.lookups,base.root.masks)
        ids=[];score=[]
        for r in roots:
            mid=base.middle[r];parts,ss=self.coarse.read(cue,active,ix,mid.lookups,mid.masks)
            ids.extend(16*r+j for j in parts);score.extend(ss)
        leaves=self.midmerge.take(ids,score)
        ids=[];score=[]
        for l in leaves:
            members=self.b.leaves[l]
            parts,ss=self.fine[len(members)].read(cue,active,ix,base.tree.bottom[l].lookups,None)
            ids.extend(members[j] for j in parts);score.extend(ss)
        return self.endmerge.take(ids,score),roots,leaves
    def scalar(self,cue,active,ix):
        b=self.b.scalar
        def score(j,keys,masks):
            return abs(sum((1 if (keys[j]>>k)&1==(cue>>i)&1 else -1)
                           for i,k in enumerate(ix) if (active>>i)&1 and (masks is None or (masks[j]>>k)&1)))
        def best(js,keys,masks,n):return tuple(sorted(sorted(js,key=lambda j:(-score(j,keys,masks),j))[:n]))
        roots=best(range(16),b.bk,b.bm,3)
        leaves=best([r*16+j for r in roots for j in range(16)],b.lk,b.lm,3)
        ids=best([j for l in leaves for j in b.leaves[l]],b.sigs,None,4)
        return ids,roots,leaves

class Cues:
    def __init__(self,lib):
        g=Graph(2);target=port(0);first=port(1)
        self.t=g.gate([(target,1)]);self.m=g.gate([(first,1)]);self.n=g.gate([(first,-1)],-1)
        a=g.gate([(target,1),(first,-1)]);b=g.gate([(first,1),(target,-1)])
        self.x=g.gate([(a,1),(b,1)]);self.net=Sparse(lib,g)
    def form(self,t,m):
        targets=up=dn=x=0
        for i in range(32):
            f=bytes([(t>>i)&1,(m>>i)&1]);s=self.net.run(self.net.zero,f*2)
            targets|=s[self.t]<<i;up|=s[self.m]<<i;dn|=s[self.n]<<i;x|=s[self.x]<<i
        mask=(1<<32)-1
        assert (targets,up,dn,x)==(t&mask,m&mask,(~m)&mask,(t^m)&mask)
        return {'AND':(targets,up),'OR':(targets,dn),'XOR':(x,mask)}
