from pathlib import Path
import json
from .owned_arbiter199 import Arbiter
from shadow_arbiter import Graph
from .fallback199 import Restless as StockRestless
class Restless(StockRestless):
    def __init__(self, lib, limit):
        if limit != 1:
            super().__init__(lib, limit)
            return
        self.ballot = Arbiter(lib)
        self.limit = limit
        layout = json.loads(Path(__file__).with_name("layout.json").read_bytes())
        graph = Graph(4)
        for threshold, edges in layout["rows"]:
            graph.gate(edges, threshold)
        self.graph = graph.compile(lib)
        self.output = layout["outputs"]
        self.tokens = layout["tokens"]
        self.start(0)

    def start(self, token):
        if self.limit != 1:
            return super().start(token)
        self.ballot.start(token)
        self.state = [0] * self.graph.cell_count
        self.state[self.tokens[token]] = 1
