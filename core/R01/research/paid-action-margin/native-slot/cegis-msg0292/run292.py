from hashlib import sha256
from random import Random
from struct import Struct
from time import perf_counter
import ctypes as c
from setup292 import Path, prev, scoring, live, digest, record, HALF
from run290 import Sweep
pair=Struct('<II')
