import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'cue-recall-msg0024'))

from native_recall import Graph, Sparse, bits, port
def transport(state, rails):
    return tuple(i for i, rail in enumerate(rails) if state[rail])

def compare_pairs(graph, rows):
    return {(i, j): graph.gate(rows[i] + [(node, -w) for node, w in rows[j]], -1)
            for i in range(len(rows)) for j in range(i + 1, len(rows))}

def rank_test(graph, pairs, index, count, top):
    wins = [(pairs[j, index], -1) for j in range(index)]
    wins.extend((pairs[index, j], 1) for j in range(index + 1, count))
    return graph.gate(wins, count - 1 - index - top)
