import ctypes as c
import sys
from pathlib import Path
from types import FunctionType
H=Path(__file__).resolve().parent

S=H.parent

P=S/'cegis-msg0290'

sys.path.insert(0,str(P))

import run290 as prev
from native289 import live, scoring, digest
from struct import Struct
record=Struct('<QQQHBBQ')

HALF=3**15

def bind(lib,motor):
    fn=FunctionType(prev.bind.__code__,dict(prev.bind.__globals__,H=H))
    api,owner=fn(lib,motor)
    api.generator_sample.argtypes=[];api.generator_sample.restype=c.c_uint32
    return api,owner

def independent_sample(word):
    for _ in range(31):
        word=(word>>1)|(((word^(word>>3))&1)<<30)
    return word
