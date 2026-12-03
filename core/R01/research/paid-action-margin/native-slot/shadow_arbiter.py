from ide_component_discovery import NativeSparseNetwork
class Graph:
    def __init__(self, ports):
        self.ports = ports
        self.rows = []

    def gate(self, terms=(), threshold=0):
        self.rows.append((dict(terms),threshold))
        return len(self.rows)-1

    def compile(self, lib):
        n = len(self.rows)
        wires = [[0]*n for _ in range(n)]
        inputs = [[0]*n for _ in range(self.ports)]
        for j,(edges,_) in enumerate(self.rows):
            for s,w in edges.items():
                if s < 0:
                    inputs[-s-1][j] = w
                else:
                    wires[j][s] = w
        return NativeSparseNetwork(lib,dict(weights=wires,input_weights=inputs,
                                             thresholds=[t for _,t in self.rows]))

def port(i):
    return -i-1

class Arbiter:
    def __init__(self, lib):
        g = Graph(3)
        for i in range(3):
            g.gate([((i-1)%3,1)])
        per_choice = [[],[],[]]
        for token in range(3):
            earlier = []
            for offset in range(3):
                j = (token+offset)%3
                node = g.gate([(token,1),(port(j),1),*[(port(k),-1) for k in earlier]],1)
                per_choice[j].append(node)
                earlier.append(j)
        none = g.gate([(port(i),-1) for i in range(3)],-1)
        self.output = [g.gate([(v,1) for v in group]) for group in per_choice] + [g.gate([(none,1)])]
        assert len(g.rows) == 17 and sum(len(row) for row,_ in g.rows) == 43
        self.network = g.compile(lib)
        self.start(0)

    def start(self, token):
        self.state = [int(i==token) for i in range(self.network.cell_count)]

    def choose(self, votes):
        self.state = self.network.run_sequence(self.state,[votes,votes])[-1]
        rails = [self.state[j] for j in self.output]
        assert sum(rails)==1
        return rails.index(1)
