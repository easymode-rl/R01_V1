import ctypes as C
from pathlib import Path
from tree import Graph, Sparse
H=Path(__file__).resolve().parent

U=C.c_uint8

I=C.c_int

Q=C.c_uint64

class Physical:
    def __init__(self,lib,bank,reader=None):
        self.lib=lib;self.bank=bank
        self.combined,self.taps=self.net(range(16));self.single={k:self.net([k]) for k in range(16)}
        self.ataps=(I*16)(*self.taps)
        self.helper=C.CDLL(str(H/'transport.dll'))
        self.helper.words64.argtypes=[Q,Q,C.POINTER(U)]
        self.helper.tally.argtypes=[C.POINTER(U),I,C.POINTER(I),Q,C.POINTER(I)]
        self.helper.pulse_stream.argtypes=[C.POINTER(U),I,I,I,C.POINTER(U),I,I,I,I,C.POINTER(U)]
        from shadow_chooser import sparse_args
        from practice_wiring import Chooser
        self.reader=reader if reader is not None else Chooser(lib).read
        self.reader_args=sparse_args(self.reader)
        self.helper.polarity_frames.argtypes=[C.POINTER(U),I,I,I,I,C.POINTER(U)]
        self.frames=(U*256)();self.trace=(U*(128*self.combined.n))();self.scores=(I*16)()
    def net(self,keys):
        g=Graph(2);taps=[]
        for key in keys:
            th,rows,outs=self.bank[str(key)]['graph'];base=len(g.rows)
            for t,row in zip(th,rows):g.gate([((base+s if s>=0 else s),w) for s,w in row],t)
            taps.append(base+outs[0])
        return Sparse(self.lib,g),taps
    def public(self,a,b,y):
        net=self.combined
        self.helper.words64(a,b,self.frames)
        if self.lib.rbc_sparse_run_sequence(net.n,2,128,*net.args,net.zero,self.frames,self.trace):raise RuntimeError('public binder sequence')
        self.helper.tally(self.trace,net.n,self.ataps,y,self.scores)
        return tuple(self.scores)
    def bodytrace(self,b,seq):
        n=len(seq.frames)//2;output=(U*(n*b.n))()
        if self.lib.rbc_sparse_run_sequence(b.n,2,n,*b.args,b.zero,seq.frames,output):raise RuntimeError('native donor')
        return output
    def apply_orientation(self,raw,width,pin,count,flip):
        if not flip:return raw,width,pin
        frames=(U*(2*(count+1)))();out=(U*(3*(count+1)))()
        self.helper.polarity_frames(raw,width,pin,count,flip,frames)
        if self.lib.rbc_sparse_run_sequence(3,2,count+1,*self.reader_args,(U*3)(),frames,out):raise RuntimeError('native polarity read')
        # Role 13's tap at t+1 reports the preceding donor output in its requested polarity.
        return out,3,5
    def word(self,bodies,seq,ids,sign,tab,clock=None):
        # All donor outputs are transported after every raw input bit and at each explicit native reset tick.
        a=bodies[ids[0]];ta=self.bodytrace(a,seq)
        b=bodies[ids[1]] if len(ids)>1 else None
        tb=self.bodytrace(b,seq) if b is not None else None
        if b is None:tab=10 # The emitted unary projection uses the learned A gate with B permanently low.
        net,(tap,)=self.single[tab];n=len(seq.frames)//2
        frames=(U*(4*n))();output=(U*(2*n*net.n))()
        da,na,ia=self.apply_orientation(ta,a.n,a.n-1,n,sign[0]);db,nb,ib=self.apply_orientation(tb,b.n,b.n-1,n,sign[1]) if b else (None,0,0)
        started=clock() if clock else 0
        self.helper.pulse_stream(da,na,ia,0,db,nb,ib,0,n,frames)
        if self.lib.rbc_sparse_run_sequence(net.n,2,2*n,*net.args,net.zero,frames,output):raise RuntimeError('native bound donor execution')
        pred=sum(output[(2*j+1)*net.n+tap]<<i for i,j in enumerate(seq.ends))
        self.last_bind_cycles=clock()-started if clock else None
        return pred
