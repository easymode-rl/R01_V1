import json
from pathlib import Path
from shadow_chooser import Chooser as StockChooser, Graph, NativeSparseNetwork, sparse_args
class Chooser(StockChooser):
    def __init__(self, lib):
        graph = Graph(136)
        rows = json.loads(Path(__file__).with_suffix(".json").read_bytes())
        for threshold, terms in rows:
            graph.gate(terms, threshold)
        self.graph = graph.compile(lib)
        self.args = sparse_args(self.graph)
        self.read = NativeSparseNetwork(lib,{'thresholds': [0, -2, 1], 'weights': [[0, 0, 0], [0, 0, 0], [1, 1, 0]], 'input_weights': [[1, -1, 0], [1, -1, 0]]})
