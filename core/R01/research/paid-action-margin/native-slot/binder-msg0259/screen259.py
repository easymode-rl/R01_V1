from pathlib import Path
import ctypes as ct
H=Path(__file__).resolve().parent

class Member(ct.Structure):
    _fields_=[('id',ct.c_int),('score',ct.c_int),('column',ct.c_uint32)]

class Pair(ct.Structure):
    _fields_=[('a',ct.c_int),('b',ct.c_int),('op',ct.c_int),('score',ct.c_int)]

def native():
    dll=ct.CDLL(str(H/'keypool259.dll'))
    dll.project259.argtypes=[ct.c_int,ct.c_char_p,ct.POINTER(ct.c_uint32)];dll.project259.restype=None
    dll.screen259.argtypes=[ct.c_uint32,ct.c_int,ct.POINTER(ct.c_int),ct.POINTER(ct.c_uint32),ct.POINTER(Member),ct.POINTER(Pair)]
    dll.screen259.restype=ct.c_int
    return dll
