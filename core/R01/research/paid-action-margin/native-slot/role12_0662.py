"""Role #12 native chooser and unsigned ballot bridge for the deployed caller ABIs."""
import atexit
import ctypes as ct
import json
import os
from pathlib import Path

HERE=Path(__file__).resolve().parent
B=ct.c_uint8
U=ct.c_uint32
I=ct.c_int32
Q=ct.c_uint64
Z=ct.c_size_t
P=ct.c_void_p

class Net(ct.Structure):
    _fields_=[("n",Z),("m",Z)]+[(k,P) for k in ("th","ro","rs","rw","io","is","iw")]

class Chain(ct.Structure):
    _fields_=[("first",U),("width",U)]

class Ballot(ct.Structure):
    _fields_=[("value",Q),("label",Q),("address",U),("reset",U)]

class Runtime:
    def __init__(self,lib):
        self.lib=lib
        path=HERE/"role12_0662.json"
        doc=json.loads(path.read_bytes())
        assert doc["format"]=="framed-sparse-role12-v1"
        assert (doc["pins"],doc["output_rails"],doc["held_clocks"],doc["score_api_bits"])==(136,41,5,32)
        self.cells=doc["chooser"]["cells"]
        self.document=doc
        self.arrays=[]
        self.parts=[]
        self.taps=[]
        nets=[]
        labels=("xor","xnor","union","set","clear","latch-lesson","unsigned-digit","bit-lesson",
                "cutoffs","strict","41 recurrent saved rails")
        definitions=doc["graphs"]
        for name in labels:
            raw=[g for g in definitions if g["name"]==name or g["name"].startswith(name+":")]
            assert raw
            self.parts.append(Chain(len(nets),sum(":raw:" in g["name"] for g in raw)))
            for graph in raw:
                nets.append(self.compile(graph["pins"],graph["rows"]))
                # The certified v1 artifact uses cell zero at every local tap.
                self.taps.append(0)
        self.nets=(Net*len(nets))(*nets)
        self.chains=(Chain*len(self.parts))(*self.parts)
        self.outputs=(U*len(self.taps))(*self.taps)
        self.dll=ct.CDLL(str(HERE/"role12_0662.dll"))
        self.run=self.dll.choose_batch
        self.run.argtypes=[P,P,P,ct.POINTER(Net),ct.POINTER(Chain),ct.POINTER(U),
                           ct.POINTER(Ballot),Z,ct.POINTER(Q)]
        self.vote=self.dll.score_vote
        self.vote.argtypes=[P,ct.POINTER(Net),ct.POINTER(Chain),ct.POINTER(U),U,U]
        self.vote.restype=U
        self.score_batch=self.dll.score_batch
        self.score_batch.argtypes=[P,ct.POINTER(Net),ct.POINTER(Chain),ct.POINTER(U),P,
                                   ct.POINTER(U),Z,ct.POINTER(B)]
        self.chooser_scans=self.chooser_ballots=0
        self.apis=[]
        self.bound_paths=[]

    def compile(self,inputs,rows):
        arrays=[(I*len(rows))(*(limit for limit,_ in rows))]
        for external in (False,True):
            offsets,sources,weights=[0],[],[]
            for _,terms in rows:
                for source,weight in sorted(terms):
                    if (source<0)==external and weight:
                        index=-source-1 if external else source
                        if index>=(inputs if external else len(rows)):
                            raise ValueError("Invalid Role 12 source")
                        sources.append(index)
                        weights.append(weight)
                offsets.append(len(sources))
            arrays.extend(((Z*len(offsets))(*offsets),(U*len(sources))(*sources),(I*len(weights))(*weights)))
        self.arrays.extend(arrays)
        return Net(len(rows),inputs,*[ct.cast(x,P) for x in arrays])

    def commits(self,ballots,output):
        if self.run(self.lib.rbc_sparse_step,self.lib.rbc_sparse_run_final,None,
                    self.nets,self.chains,self.outputs,ballots,len(ballots),output):
            raise RuntimeError("Native Role 12 chooser execution failed")

    def choose(self,observations,labels):
        if not 1<=len(observations)<=256:
            raise ValueError("Expected one through 256 calibration candidates")
        panel=(Ballot*len(observations))(*(Ballot(v,labels,j,0) for j,v in enumerate(observations)))
        out=(Q*len(panel))()
        self.commits(panel,out)
        self.chooser_scans+=1
        self.chooser_ballots+=len(panel)
        selected=out[-1]
        return (selected>>32)&255,(selected>>40)&1

    def bind(self,api):
        setter=api.role12_bind_0662
        setter.argtypes=[P,P,P,P,P]
        setter.restype=None
        setter(self.vote,self.lib.rbc_sparse_step,self.nets,self.chains,self.outputs)
        api.role12_votes_0662.argtypes=[]
        api.role12_votes_0662.restype=Q
        self.apis.append(api)
        self.bound_paths.append(str(api._name))

_loaded={}

def get(lib):
    key=lib._handle
    if key not in _loaded:
        _loaded[key]=Runtime(lib)
    return _loaded[key]

def bind_bridge(api,lib):
    get(lib).bind(api)

def report():
    """Emit native use evidence only in an explicitly enabled verification process."""
    root=os.environ.get("R01_ROLE12_AUDIT")
    if not root or not _loaded:
        return
    rows=[]
    for rt in _loaded.values():
        apis={api._handle:api for api in rt.apis}
        rows.append(dict(cells=rt.cells,scans=rt.chooser_scans,ballots=rt.chooser_ballots,
                         engines={str(a._name):a.role12_votes_0662() for a in apis.values()}))
    (Path(root)/f"{os.getpid()}.json").write_text(json.dumps(rows),encoding="utf-8")

atexit.register(report)
