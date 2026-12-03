from pathlib import Path
import sys
H=Path(__file__).resolve().parent

S=H.parent

PRE=S/'recall-msg0271'

sys.path.insert(0,str(PRE))

import trial271 as prev
from trial271 import live, column, digest
from ide_component_discovery import NativeSparseNetwork
from circuit_check import transitions
def native_machine(lib,doc):
    edges,outputs=transitions(NativeSparseNetwork(lib,doc))
    assert outputs[0]==0
    return [[(outputs[j],j) for j in row] for row in edges]
