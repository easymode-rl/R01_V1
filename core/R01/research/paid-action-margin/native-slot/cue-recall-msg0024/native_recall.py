import ctypes as ct
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from shadow_arbiter import Graph, port
from shadow_chooser import bits
def arr(t,items):return (t*len(items))(*items)

class Sparse:
    def __init__(self,lib,g):
        rec=[0];ins=[0];rs=[];rw=[];ps=[];pw=[]
        for edges,_ in g.rows:
            for src,w in edges.items():
                if src<0:ps.append(-1-src);pw.append(w)
                else:rs.append(src);rw.append(w)
            rec.append(len(rs));ins.append(len(ps))
        self.n=len(g.rows);self.ports=g.ports
        self.args=[arr(t,v) for t,v in zip((ct.c_int32,ct.c_size_t,ct.c_uint32,ct.c_int32,ct.c_size_t,ct.c_uint32,ct.c_int32),
                                            ([h for _,h in g.rows],rec,rs,rw,ins,ps,pw))]
        self.lib=lib;self.zero=(ct.c_uint8*self.n)()
    def run(self,state,raw):
        assert len(raw)%self.ports==0
        data=(ct.c_uint8*len(raw)).from_buffer_copy(raw);out=(ct.c_uint8*self.n)()
        rc=self.lib.rbc_sparse_run_final(self.n,self.ports,len(raw)//self.ports,*self.args,state,data,out)
        if rc:raise RuntimeError(rc)
        return out
