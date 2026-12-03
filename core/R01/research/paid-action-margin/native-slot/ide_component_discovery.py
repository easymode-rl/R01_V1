import json
from ide_cpu_revision_exam import IDE, NativeSparseNetwork, load_native_executor, run_native
from ide_five_cell_transfer_exam import NATIVE, weights_from_code
from ide_open_repair_exam import Motor
from challenger_curriculum import behavior
def components(seed, count):
    text = run_native(NATIVE, '--sample-practice', str(seed), str(count), commands=())
    docs = []
    for line in text.splitlines():
        wires = weights_from_code(json.loads(line)['code'], 30)
        docs.append(dict(weights=[wires[i+1:i+6] for i in range(0, 30, 6)],
                         thresholds=[0]*5, input_weights=[wires[::6]]))
    assert len(docs) == count
    return docs

def final_bit(sig, raw):
    state = 0
    for bit in raw:
        out, state = sig[state][int(bit)]
    return out

def column(sig, words):
    return sum(final_bit(sig, raw) << i for i, raw in enumerate(words))
