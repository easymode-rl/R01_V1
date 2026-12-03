from model import *

OPS=(8,14,6,2)
LABEL={8:'AND',14:'OR',6:'XOR',2:'A & ~B'}

# Existing bank entries reachable by polarity changes of the four requested ops.
BIND_OPS=OPS+(1,4,7,9,11,13)
LABEL.update({1:'NOR',4:'~A & B',7:'NAND',9:'XNOR',11:'A | ~B',13:'~A | B'})
def gates(lib):
    sys.path.insert(0,str(S/'sparse-recall-phase-full-msg0030'))
    from tree import Graph,Sparse
    bank=read(S/'binder-msg0252/bank-U3.json')
    nets={}
    for op in BIND_OPS:
        gate=bank[str(op)]
        assert gate['z3']=='unsat'
        th,rows,(tap,)=gate['graph']
        graph=Graph(2)
        for threshold,row in zip(th,rows,strict=True):graph.gate(row,threshold)
        net=Sparse(lib,graph)
        values=[net.run(net.zero,bytes([x&1,x>>1])*2)[tap] for x in range(4)]
        assert sum(v<<j for j,v in enumerate(values))==op
        nets[op]=(net,tap,values)
    return nets

def product(left,right,table):
    pairs=[(0,0)]
    ids={pairs[0]:0}
    out=[]
    for a,b in pairs:
        row=[]
        for x in range(16):
            u,c=left[a][x&3]
            v,d=right[b][x>>2]
            if (c,d) not in ids:
                ids[c,d]=len(pairs)
                pairs.append((c,d))
            row.append([table[u+2*v],ids[c,d]])
        out.append(row)
    return minimize(out)

def compiled(k,tables,lib=None):
    op,a,b=k
    def make(key):
        return native_machine(lib,key,2) if lib else machine(key,2)
    return product(make(a),make(b),tables[op])
