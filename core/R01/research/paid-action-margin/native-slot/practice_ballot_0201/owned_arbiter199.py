from pathlib import Path
import json
from shadow_arbiter import Graph, Arbiter as StockArbiter
class Arbiter(StockArbiter):
    def __init__(self,lib):
        layout=json.loads(Path(__file__).with_name('arbiter-layout.json').read_bytes())
        graph=Graph(3)
        for threshold,edges in layout['rows']:
            graph.gate(edges,threshold)
        self.network=graph.compile(lib)
        self.output=layout['outputs']
        self.tokens=layout['tokens']
        self.start(0)

    def start(self,token):
        self.state=[0]*self.network.cell_count
        self.state[self.tokens[token]]=1
