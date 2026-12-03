"""Run a composed core with private zero-initialized registers in the native sparse executor."""
import ctypes as ct
from pathlib import Path
import sys
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D/'lib'))
from cell import Native,gates,native_cell
class Descriptor(ct.Structure):
    _fields_=[(s,ct.c_size_t) for s in ('n','m','tap')]+[(s,ct.c_void_p) for s in ('th','ro','rs','rw','io','ii','iw')]
def execute(width,gate,slice_chains,programs):
    if not isinstance(programs,list) or any(not isinstance(w,list) or not w or any(type(i)!=int or not 0<=i<=7 for i in w) for w in programs):raise ValueError('Programs require nonempty lists of opcode/reset words in 0..7')
    lib=Native().lib;bank=gates(lib);owners=[];nodes=[];ks=[]
    def add(net,args,m,tap):
        owners.extend((net,args));nodes.append(Descriptor(net.n if hasattr(net,'n') else 1,m,tap,*[ct.cast(v,ct.c_void_p) for v in args]))
    for chain in [*gate,*slice_chains]:
        ks.append(len(chain))
        for _,key in chain:
            net,args=native_cell(lib,key);add(net,args,8,0)
        for op,_ in chain[1:]:
            net,tap,_=bank[op];add(net,net.args,2,tap)
    if len(nodes)>160 or len(ks)!=6:raise ValueError('Invalid slice geometry')
    ns=(Descriptor*len(nodes))(*nodes);widths=(ct.c_int*6)(*ks);u=ct.c_uint8;q=ct.c_uint64
    dll=ct.CDLL(str(D/'program.dll'));fn=dll.execute
    fn.argtypes=[ct.c_void_p,ct.POINTER(Descriptor),ct.POINTER(ct.c_int),ct.c_int,ct.c_int,ct.c_int,ct.POINTER(u),ct.POINTER(q)]
    result=[]
    for w in programs:
        inputs=(u*len(w))(*w);words=(q*len(w))()
        if fn(lib.rbc_sparse_step,ns,widths,width//4,1,len(w),inputs,words):raise RuntimeError('Native execution failed')
        result.append(list(words))
    return result