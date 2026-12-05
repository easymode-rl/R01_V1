"""Native graph compiler and episode readback."""
import ctypes as ct
from collections import defaultdict
from bank_graph import bank_entry,cell,port_indices
from compose_runtime import D

U=ct.c_uint8
I=ct.c_int


class Descriptor(ct.Structure):
    _fields_=[(part,ct.c_size_t) for part in ("n","m","tap")]+[
        (part,ct.c_void_p) for part in ("th","ro","rs","rw","io","ii","iw")
    ]


class NativeGraph:
    def __init__(self,lib,gates,node,channels):
        self.lib=lib
        components=[bank_entry(g["component_hash"]) for g in node]
        self.count=len(components)
        outs=[len(part["chains"]) for part in components]
        ports=[p for i,g in enumerate(node) for p in port_indices(g,i)]
        feedback=[j for part in components for j in part["feedback_bits"]]
        self.outputs=(I*len(outs))(*outs)
        self.ports=(I*len(ports))(*ports)
        self.private=(I*len(feedback))(*feedback)
        widths=[]
        desc=[]
        self.owners=[]
        self.sizes=[]

        def add(net,args,k,m,tap):
            counts[0]+=k
            counts[1]+=int(args[1][k]+args[4][k])
            self.owners.extend((net,args))
            desc.append(Descriptor(k,m,tap,*[ct.cast(p,ct.c_void_p) for p in args]))

        for group in [*(part["chains"] for part in components),channels]:
            counts=[0,0]
            for ch in group:
                widths.append(len(ch))
                for _,key in ch:
                    net,args=cell.native_cell(lib,key)
                    add(net,args,1,8,0)
                for op,_ in ch[1:]:
                    net,tap,_=gates[op]
                    add(net,net.args,net.n,2,tap)
            self.sizes.append(counts)
        assert len(desc)<256 and all(d.n<=5 for d in desc)
        self.widths=(I*len(widths))(*widths)
        self.desc=(Descriptor*len(desc))(*desc)
        self.loader=ct.CDLL(str(D/"bank_native.dll"))
        self.fn=self.loader.rollout657
        self.fn.argtypes=[ct.c_void_p,ct.POINTER(Descriptor),ct.POINTER(I),I,ct.POINTER(I),
                          ct.POINTER(I),ct.POINTER(I),I,I,ct.POINTER(U),ct.POINTER(U)]
        self.fn.restype=I

    def run(self,episodes,length,words,output):
        assert self.fn(self.lib.rbc_sparse_step,self.desc,self.widths,self.count,self.outputs,self.private,
                       self.ports,episodes,length,words,output)==0



def native_predictions(nodes,channels,programs):
    ctl=cell.Native()
    execution=NativeGraph(ctl.lib,cell.gates(ctl.lib),nodes,channels)
    by_length=defaultdict(list)
    for index,words in enumerate(programs):
        by_length[len(words)].append((index,words))
    outputs=[None]*len(programs)
    for length,episodes in by_length.items():
        total=length*len(episodes)
        words=(U*total)(*(w for _,episode in episodes for w in episode))
        result=(U*total)()
        execution.run(len(episodes),length,words,result)
        for slot,(index,_) in enumerate(episodes):
            outputs[index]=list(result[slot*length:(slot+1)*length])
    return outputs,execution.sizes
