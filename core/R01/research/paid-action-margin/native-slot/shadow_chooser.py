import ctypes as ct
import json
from random import Random
from ide_component_discovery import NativeSparseNetwork, behavior, column
from engine.runtime.addressable_recurrent_memory import _pointer
from shadow_arbiter import Graph, port
def bits(value, width):
    return bytes((value >> i) & 1 for i in range(width))

def sparse_args(net):
    return [_pointer(a,t) for a,t in (
        (net.thresholds,ct.c_int32),(net.recurrent_offsets,ct.c_size_t),
        (net.recurrent_sources,ct.c_uint32),(net.recurrent_weights,ct.c_int32),
        (net.input_offsets,ct.c_size_t),(net.input_sources,ct.c_uint32),(net.input_weights,ct.c_int32))]

class WordPanel:
    def __init__(self, words):
        raw = bytearray()
        self.ends = []
        for word in words:
            raw.extend((0,1))
            for bit in word:
                raw.extend((int(bit),0))
            self.ends.append(len(raw)//2-1)
        self.frames = (ct.c_uint8*len(raw)).from_buffer_copy(raw)

    def measure(self, lib, doc):
        # Native reset pulse between words. Its inhibition exceeds the largest
        # possible positive recurrent sum in these zero-threshold references.
        n = len(doc["thresholds"])
        assert doc["thresholds"] == [0]*n
        reset = [-1-sum(max(0,w) for w in row) for row in doc["weights"]]
        net = NativeSparseNetwork(lib,dict(doc,input_weights=[*doc["input_weights"],reset]))
        count = len(self.frames)//2
        trace = (ct.c_uint8*(n*count))()
        status = lib.rbc_sparse_run_sequence(n,2,count,*sparse_args(net),(ct.c_uint8*n)(),
                                              self.frames,trace)
        if status:
            raise RuntimeError(f"Native component replay returned {status}")
        return sum(trace[n*t+n-1]<<i for i,t in enumerate(self.ends))

class Chooser:
    def __init__(self, lib):
        g = Graph(136)  # 64 observations, 64 public labels, 8-bit component address.
        reg = [g.gate() for _ in range(41)]  # 32 unary confidence bits, address, polarity
        delay = reg
        delayed = []
        for _ in range(3):
            delay = [g.gate([(b,1)]) for b in delay]
            delayed.append(delay)
        diff = []
        for i in range(64):
            diff += [g.gate([(port(i),1),(port(64+i),-1)]),
                     g.gate([(port(i),-1),(port(64+i),1)])]
        polarity = g.gate([(b,1) for b in diff],32)
        good = []
        for accuracy in range(33,65):
            normal = g.gate([(b,-1) for b in diff],-(65-accuracy))
            inverse = g.gate([(b,1) for b in diff],accuracy-1)
            good.append((normal,inverse))
        win = g.gate([(b,1) for pair in good for b in pair]+[(b,-1) for b in delayed[1][:32]])
        values = [list(pair) for pair in good] + [[port(128+i)] for i in range(8)] + [[polarity]]
        for i,new in enumerate(values):
            keep = g.gate([(delayed[2][i],1),(win,-1)])
            take = g.gate([(b,1) for b in new]+[(win,1)],1)
            g.rows[reg[i]][0].update({take:1,keep:1})
        self.graph = g.compile(lib)
        self.args = sparse_args(self.graph)
        self.read = NativeSparseNetwork(lib,{'thresholds': [0, -2, 1], 'weights': [[0, 0, 0], [0, 0, 0], [1, 1, 0]], 'input_weights': [[1, -1, 0], [1, -1, 0]]})

    def choose(self, calibration, labels):
        assert 1 <= len(calibration) <= 256
        frames = b"".join((bits(v,64)+bits(labels,64)+bits(i,8))*5 for i,v in enumerate(calibration))
        n = self.graph.cell_count
        out = (ct.c_uint8*n)()
        status = self.graph.lib.rbc_sparse_run_final(n,136,5*len(calibration),*self.args,
            (ct.c_uint8*n)(), (ct.c_uint8*len(frames)).from_buffer_copy(frames), out)
        if status:
            raise RuntimeError(f"Native chooser returned {status}")
        return sum(out[32+j]<<j for j in range(8)), out[40]

    def predict(self, selected, invert):
        # The address is already latched. Transport its binary output and the
        # latched polarity; the last cell supplies the scored answers.
        frames = [[(selected>>i)&1, invert] for i in range(256)]
        trace = self.read.run_sequence([0]*self.read.cell_count, frames+[frames[-1]])
        return sum(row[-1]<<i for i,row in enumerate(trace[1:]))

    def exam(self, searches, teachers, seed, exclude=()):
        rng = Random(seed)
        train = [format(x,'09b') for x in rng.sample(range(512),64)]
        test = [format(x,'015b') for x in rng.sample(range(1<<15),256)]
        libraries = {name:[e["doc"] for e in s["entries"]] for name,s in searches.items()}
        libraries["initial"] = libraries["learned"][:searches["learned"]["initial"]]
        seen = {behavior(doc) for docs in libraries.values() for doc in docs}
        panel = WordPanel(train+test)
        cache = {}
        def measured(doc):
            key = json.dumps(doc,sort_keys=True)
            if key not in cache:
                value = panel.measure(self.graph.lib,doc)
                cache[key] = (value & ((1<<64)-1), value>>64)
            return cache[key]
        base = [(0,0),tuple(sum(int(w[-1])<<i for i,w in enumerate(words)) for words in (train,test))]
        from shadow_retention import sha
        tasks = []
        for doc in teachers:
            sig = behavior(doc)
            if sig in seen or sha(json.dumps(sig).encode()) in exclude:
                continue
            labels = column(sig,train)
            if not 12 <= labels.bit_count() <= 52:
                continue
            seen.add(sig)
            truth = column(sig,test)
            scores = {}
            for name,features in libraries.items():
                choices = base+[measured(doc) for doc in features]
                i, inv = self.choose([c for c,_ in choices], labels)
                output = self.predict(choices[i][1],inv)
                scores[name] = dict(feature=i-2,invert=inv,correct=256-(output^truth).bit_count())
            tasks.append(dict(target=doc,signature=sig,scores=scores))
            if len(tasks)==12:
                break
        assert len(tasks)==12
        return dict(tasks=tasks,train=train,test=test)
