import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent

PRIOR = HERE.parent / 'hierarchical-recall-msg0026'

sys.path.insert(0, str(PRIOR))

from routing import Graph, Sparse, bits, port, transport, compare_pairs, rank_test
from experiment import old
WORDS = old.PROBES + [format(j,'09b') for j in range(512)]
