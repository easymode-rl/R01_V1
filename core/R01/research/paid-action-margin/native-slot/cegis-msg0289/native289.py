"""Load the production R01 role graphs into the research-only in-process adapter."""
import ctypes as c
import json
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
S=HERE.parent
sys.path.insert(0,str(S/'cegis-msg0288'))
import probe288 as scoring
from replay288 import live, column, digest, prev
from shadow_arbiter import Graph as Builder

class Descriptor(c.Structure):
    _fields_=[('cells',c.c_size_t),('inputs',c.c_size_t)]+[(field,c.c_void_p) for field in
        ('thresholds','recurrent_offsets','recurrent_sources','recurrent_weights','input_offsets','input_sources','input_weights')]

def bind(lib,motor):
    global owners,api
    control=live.Restless(lib,1)
    assert type(control).__module__=='practice_ballot_0201.installed_restless199'
    assert type(control.ballot).__module__=='practice_ballot_0201.owned_arbiter199'
    cut,edges,taps=json.loads((S/'ownership-msg0219/comparator/bank-U3.json').read_bytes())['graph']
    actual=json.loads((S/'owned_component_choice_0220.json').read_bytes())
    [(idx,threshold,wiring)]=[(i,t,row) for i,(t,row) in enumerate(actual) if len(row)==96]
    assert idx==484 and threshold==cut[0] and len({src for src,w in wiring})==96
    assert taps==[0] and [w for src,w in wiring]==[w for src,w in edges[0]]==[1]*96
    comp=Builder(96);comp.gate(edges[0],cut[0])
    header=(S.parents[2]/'native-source/workbench_lesson_control.h').read_text()
    def arr(name):
        return list(map(int,re.search(name+r'\[\]=\{([^}]+)\}',header)[1].split(',')))
    cuts=arr('cr21_t');connections=arr('cr21_e');cursor=Builder(13)
    assert len(cuts)==74 and arr('cr21_taps')==list(range(13))
    for t in cuts:cursor.gate([],t)
    for src,dst,w in zip(*[iter(connections)]*3,strict=True):cursor.rows[dst][0][src]=w
    owners=[motor.noise,motor.driver,comp.compile(lib),control.ballot.network,control.graph,cursor.compile(lib)]
    desc=(Descriptor*6)(*[Descriptor(net.cell_count,net.input_count,*[getattr(net,k).buffer_info()[0] for k,t in Descriptor._fields_[2:]]) for net in owners])
    api=c.CDLL(str(HERE/'bridge.dll'))
    api.bind_graphs.argtypes=[c.c_void_p,c.POINTER(Descriptor),c.POINTER(c.c_int),c.POINTER(c.c_int),c.c_int,c.c_int]
    api.bind_graphs.restype=None
    api.bind_graphs(lib.rbc_sparse_run_sequence,desc,(c.c_int*4)(*control.ballot.output),(c.c_int*4)(*control.output),control.ballot.tokens[0],control.tokens[0])
    if hasattr(api,'role21_bind_0667'):
        api.role21_bind_0667.argtypes=[c.c_void_p]
        api.role21_bind_0667.restype=None
        api.role21_bind_0667(lib.rbc_sparse_step)
    if hasattr(api,'role12_bind_0662'):
        from role12_0662 import bind_bridge
        bind_bridge(api,lib)
    return api

def verify_contract(lib,motor,api):
    for a in range(130):
        for b in range(130):assert api.higher(a,b)==int(a>b)
    for seed in [1,6194737,15979369]:
        api.start(seed)
        expected=motor.emit(seed,150)
        for row in expected:assert api.motor_word()==sum(v<<j for j,v in enumerate(row))
    control=live.Restless(lib,1);control.start(0);api.start(1);stall=0
    for bits in [7,4,1,2,5,6,3]+[0]*49+[2]+[0]*101+[7]*8:
        token=control.choose([(bits>>i)&1 for i in range(3)])
        stall=0 if bits else stall+1
        result=api.route(bits)
        want=token if bits else 4+token if stall==50 else 3
        assert result==want,(stall,bits,result,want)
        if stall==50:stall=0

