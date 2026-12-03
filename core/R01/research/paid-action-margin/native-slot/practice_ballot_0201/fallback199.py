from .owned_arbiter199 import Arbiter
from shadow_arbiter import Graph, port
class Restless:
    """Designed instinct. Every Nth consecutive abstention tries a rotating offer."""

    def __init__(self, lib, limit):
        self.ballot = Arbiter(lib)
        self.limit = limit
        g = Graph(4)
        count = [g.gate() for _ in range(limit)]
        tokens = [g.gate() for _ in range(3)]
        none = port(3)
        advance = [g.gate([(q,1),(none,1)],1) for q in count]
        normal = g.gate([(port(i),1) for i in range(3)])
        g.rows[count[0]][0].update({normal:1, advance[-1]:1})
        for j in range(1,limit):
            g.rows[count[j]][0][advance[j-1]] = 1
        force = [g.gate([(count[-1],1),(none,1),(t,1)],2) for t in tokens]
        for j,t in enumerate(tokens):
            before_due = g.gate([(t,1),(count[-1],-1)])
            ordinary = g.gate([(t,1),(none,-1)])
            g.rows[t][0].update({before_due:1,ordinary:1,force[(j-1)%3]:1})
        waiting = g.gate([(none,1),(count[-1],-1)])
        self.output = [g.gate([(port(i),1),(force[i],1)]) for i in range(3)] + [g.gate([(waiting,1)])]
        self.graph = g.compile(lib)
        self.start(0)

    def start(self, token):
        self.ballot.start(token)
        self.state = [0]*self.graph.cell_count
        self.state[0] = self.state[self.limit+token] = 1

    def choose(self, votes):
        original = self.ballot.choose(votes)
        frame = [int(i==original) for i in range(4)]
        self.state = self.graph.run_sequence(self.state,[frame,frame])[-1]
        rails = [self.state[i] for i in self.output]
        assert sum(rails)==1
        return rails.index(1)
