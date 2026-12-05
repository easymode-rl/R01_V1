"""Verify the saved serial and parallel bank graphs from their signed weights."""
from collections import deque
import hashlib

import z3

from .cells import DATA, ROOT, binder, bits, cascade, checked_json, gates, pack, read, require, symbolic_gates

PINS = [f"p{i}" for i in range(4)]
ASSETS = DATA / "wiring"


class BankGraph:
    def __init__(self, document):
        require((document.get("format"), document.get("version"), document.get("inputs")) ==
                ("r01.threshold_graph", 3, PINS), "Expected a four-input version 3 bank graph")
        self.binders = read(DATA / "arithmetic.json")["binders"]
        names = {h: name for name, h in read(ROOT / "bank/manifest.json").items()}
        sources = set(PINS)
        self.bricks = []
        for node in document["bank_nodes"]:
            name = node["id"]
            ports = node["input_pins"]
            component_hash = node["component_hash"]
            require(node["type"] == "bank_component" and name not in sources and
                    node["initial_state"] == "zero" and len(ports) == 2 and
                    set(ports) <= sources and component_hash in names, "Invalid bank node or port order")
            component = checked_json(ROOT / "bank", names[component_hash] + ".json", component_hash)
            require(len(component.get("feedback_bits", [])) == 4 and
                    all(not (row[2] or row[3] or row[8])
                        for ch in component["chains"] for _, row in ch), "Unsupported bank layout")
            table = []
            for state in range(16):
                for word in range(4):
                    out = cascade(component["chains"], bits(word, 4) + bits(state, 4), self.binders)
                    table.append((out[0], pack(out[j] for j in component["feedback_bits"])))
            self.bricks.append((name, ports, component, table))
            sources.add(name)
        self.nodes = []
        self.width = 4 * len(self.bricks)
        for node in document["nodes"]:
            name = node["id"]
            kind = node["type"]
            require(name not in sources, "Duplicate graph node")
            if kind == "threshold":
                wires = list(node["weights"].items())
                limit = node["threshold"]
                feedback = node["feedback_weight"]
                require(all(src in sources and type(w) is int and -8 <= w <= 8 for src, w in wires)
                        and type(limit) is int and type(feedback) is int and -8 <= feedback <= 8,
                        "Invalid threshold coefficients")
                old = self.width if feedback else None
                self.width += int(bool(feedback))
                self.nodes.append((name, kind, [src for src, _ in wires],
                                   [w for _, w in wires], limit, feedback, old))
            else:
                ports = node["input_pins"]
                key = str(node["truth_table"])
                require(kind == "role23" and key in self.binders and len(ports) == 2
                        and set(ports) <= sources, "Invalid Role #23 binder")
                self.nodes.append((name, kind, ports, key))
            sources.add(name)
        self.outputs = [document["outputs"][f"y{i}"] for i in range(2)]
        require(all(wire in sources or wire is None for wire in self.outputs), "Invalid graph output")

    def step(self, state, inputs, cut=None, symbolic=False):
        signals = dict(zip(PINS, inputs, strict=True))
        following = []
        zero = z3.BoolVal(False) if symbolic else 0
        evaluate = symbolic_gates if symbolic else gates
        for index, (name, ports, component, table) in enumerate(self.bricks):
            pins = [zero if cut == (name, j) else signals[port] for j, port in enumerate(ports)]
            old = state[4*index:4*index+4]
            if symbolic:
                out = cascade(component["chains"], pins + [zero, zero] + old, self.binders, True)
                signals[name] = out[0]
                following.extend(out[j] for j in component["feedback_bits"])
            else:
                signals[name], updated = table[4 * pack(old) + pack(pins)]
                following.extend(bits(updated, 4))
        for name, kind, ports, *body in self.nodes:
            pins = [signals[port] for port in ports]
            if kind == "role23":
                signals[name] = binder(self.binders[body[0]], pins, symbolic)
            else:
                weights, limit, feedback, old = body
                if old is not None:
                    pins.append(state[old])
                    weights = weights + [feedback]
                signals[name], = evaluate([weights + [limit]], pins)
                if old is not None:
                    following.append(signals[name])
        return following, [signals.get(wire, zero) for wire in self.outputs]

    def tick(self, state, word, cut=None):
        following, output = self.step(bits(state, self.width), bits(word, 4), cut)
        return pack(following), pack(output)


def validate_machine(rows):
    require(isinstance(rows, list) and 1 <= len(rows) <= 256, "Expected 1 to 256 reference states")
    for row in rows:
        require(isinstance(row, list) and len(row) == 16, "Reference rows must cover 16 input words")
        for transition in row:
            require(isinstance(transition, list) and len(transition) == 2 and
                    all(type(v) is int for v in transition) and
                    0 <= transition[0] < len(rows) and 0 <= transition[1] < 4,
                    "Reference transitions must contain a next-state number and a two-bit output")


def select(pins, values):
    if all(values):
        return z3.BoolVal(True)
    if not any(values):
        return z3.BoolVal(False)
    half = len(values) // 2
    first = select(pins[:-1], values[:half])
    second = select(pins[:-1], values[half:])
    return z3.If(pins[-1], second, first)


def prove(graph, reference, cut=None):
    validate_machine(reference)
    initial = (0, 0)
    states = {initial: None}
    queue = deque([initial])
    mismatches = [None, None]
    while queue:
        current = queue.popleft()
        q, state = current
        for word in range(16):
            q2, expected = reference[q][word]
            s2, actual = graph.tick(state, word, cut)
            d = expected ^ actual
            for j in range(2):
                if d >> j & 1 and mismatches[j] is None:
                    trace = [word]
                    parent = current
                    while states[parent] is not None:
                        parent, last = states[parent]
                        trace.append(last)
                    mismatches[j] = trace[::-1]
            if (q2, s2) not in states:
                states[q2, s2] = current, word
                queue.append((q2, s2))

    ref_width = max(1, (len(reference)-1).bit_length())
    src = [z3.Bool(f"state_{i}") for i in range(ref_width+graph.width)]
    inputs = [z3.Bool(f"pin_{i}") for i in range(4)]
    qbits, sbits = src[:ref_width], src[ref_width:]
    graph_next, actual = graph.step(sbits, inputs, cut, symbolic=True)
    flat = [edge for row in reference for edge in row]
    flat.extend([(0, 0)] * ((16 << ref_width) - len(flat)))
    ref_next = [select(inputs + qbits, [q >> j & 1 for q, _ in flat])
                for j in range(ref_width)]
    expected = [select(inputs + qbits, [y >> j & 1 for _, y in flat]) for j in range(2)]

    def reachable(pins):
        return z3.Or(*[z3.And(*[x if b else z3.Not(x) for x, b in
                               zip(pins, bits(q, ref_width)+bits(s, graph.width), strict=True)])
                       for q, s in states])

    solver = z3.Solver()
    solver.set(timeout=30_000)

    def check(condition, wanted):
        solver.push()
        solver.add(condition)
        answer = solver.check()
        solver.pop()
        require(answer == wanted, f"Unexpected proof result {answer}, expected {wanted}")
        return str(answer).upper()

    check(z3.Not(reachable([z3.BoolVal(False)] * len(src))), z3.unsat)
    solver.add(reachable(src))
    check(z3.Not(reachable(ref_next + graph_next)), z3.unsat)
    results = [check(a != b, z3.sat if ce is not None else z3.unsat)
               for a, b, ce in zip(actual, expected, mismatches, strict=True)]
    return results, mismatches, len(states)


def replay(graph, reference, programs, cut=None):
    native_words = []
    survival = matches = 0
    for words in programs:
        require(isinstance(words, list) and words and all(type(x) is int and 0 <= x < 16 for x in words),
                "Programs must be lists of four-bit inputs")
        q = state = 0
        row = []
        exact = 0
        for word in words:
            q, expected = reference[q][word]
            state, actual = graph.tick(state, word, cut)
            row.append(actual)
            exact += actual == expected
        native_words.append(row)
        matches += exact
        survival += exact == len(words)
    return native_words, matches, survival



def reload_saved(document, reference, programs):
    graph = BankGraph(document)
    results, counterexamples, states = prove(graph, reference)
    outputs, correct, survival = replay(graph, reference, programs)
    proofs = [{"verdict": result.lower(), "ce": ce or [], "reachable_states": states}
              for result, ce in zip(results, counterexamples, strict=True)]
    return dict(status="unsat_exact" if results == ["UNSAT", "UNSAT"] else "unproven",
                architecture="bank_compose", action="reload", artifact=document,
                proofs=proofs, outputs=outputs, ticks=sum(map(len, outputs)),
                exact_ticks=correct, exact_episodes=survival, training_runs=0,
                execution="python")


def demo_reference(task):
    def transition(state, word):
        a, b = state & 15, state >> 4
        p0, p1, p2, p3 = bits(word, 4)
        if task == "packet":
            a = 0 if p3 else (2*a + p1) % 16
            sync = a == 11
            b = 0 if p3 else (b + sync) % 10
            return [a | b << 4, pack([sync, b == 0 and not p3])]
        a = 0 if p0 else (2*a + p1) % 16
        b = 0 if p0 else 5 if b == 5 else min(b+1, 5) if p2 else 0
        return [a | b << 4, pack([a == 11 and b != 5, a == 11 and b == 5])]

    return [[transition(q, x) for x in range(16)] for q in range(256)]


def run():
    manifest = read(ASSETS / "manifest.json")["controllers"]
    for task, title in (("packet", "Packet-Batch Counter"), ("guard", "Parallel Code Gate")):
        data = manifest[task]
        graph = BankGraph(checked_json(ASSETS, task + ".json", data["circuit_sha256"]))
        reference = demo_reference(task)
        results, _, states = prove(graph, reference)
        require(results == ["UNSAT", "UNSAT"], "Intact graph proof failed")
        print(f"{title}: {states} reachable product states, y0 {results[0]}, y1 {results[1]}")
        for suite, meta in data["suites"].items():
            programs = checked_json(ASSETS, f"{task}-{suite}.json", meta["sha256"])
            words, ticks, survival = replay(graph, reference, programs)
            trace = bytes(value for row in words for value in row)
            require(hashlib.sha256(trace).hexdigest() == meta["native_trace_sha256"],
                    "Saved trace differs from the live native run")
            require(ticks == meta["ticks"] and survival == meta["episodes"] == len(programs),
                    "Sealed survival changed")
            print(f"  {suite}: {survival}/{len(programs)} episodes, {ticks:,}/{len(trace):,} ticks")
        if task == "packet":
            require(graph.bricks[1][1][0] == "brick1_out", "Serial link missing from archive")
            results, witnesses, _ = prove(graph, reference, cut=("brick2_out", 0))
            require(results == ["UNSAT", "SAT"], "Serial ablation did not isolate y1")
            words, _, _ = replay(graph, reference, [witnesses[1]], cut=("brick2_out", 0))
            q = 0
            for word in witnesses[1]:
                q, expected = reference[q][word]
            print(f"  Cut brick1_out -> BCD signal: y0 UNSAT, y1 SAT on tick {len(witnesses[1])}. "
                  f"Expected y1 {expected >> 1}, got {words[0][-1] >> 1}.")
