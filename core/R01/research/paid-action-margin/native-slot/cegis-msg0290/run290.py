from pathlib import Path
from struct import Struct
import ctypes as c
import sys
H=Path(__file__).resolve().parent

S=H.parent

sys.path.insert(0,str(S/'cegis-msg0289'))

import native289
from native289 import scoring, prev
class Sweep(c.Structure):
    _fields_=[(key,c.c_uint64) for key in ['path','best_key','raw_key']]+[(key,c.c_int) for key in ['count','action','raw_score','root_index']]

record=Struct('<QQQHBB')  # parent, path checksum, best key, count, action, restart address+1

def bind(lib,motor):
    global api
    # The previous binder sources all six graphs from fixed absolute production paths.
    # Override only the adapter DLL path in a private copy of its module globals.
    from types import FunctionType
    namespace=dict(native289.bind.__globals__,HERE=H)
    binder=FunctionType(native289.bind.__code__,namespace)
    api=binder(lib,motor)
    api.initialize_tables()
    api.neighborhood.argtypes=[c.c_uint64,c.c_void_p,c.c_void_p,c.c_void_p,c.c_int,c.c_uint64,c.POINTER(Sweep)]
    api.neighborhood.restype=None
    return api,namespace  # owns the backing CSR arrays
