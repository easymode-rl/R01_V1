"""Replay and prove the frozen autonomous self-wiring and compounding results."""
from dataclasses import replace
from functools import lru_cache
from hashlib import sha256
from json import loads

import z3

from .cells import DATA, require
from .skill_library_runtime import Graph, PINS, SHAPES, normalized, projection, reference, trace

HERE = DATA / "skill_library"
TITLES = {
    "serial": "8-bit Detector â†’ Mod-5 â†’ Mod-6",
    "skill-065": "Skill #65 Â· 1011 Detector â†’ Mod-5",
    "skill-066": "Skill #66 Â· Skill #65 â†’ Mod-16 â†’ Mod-6",
}
NODES = {
    "serial": ("detector-8bit", "mod5", "mod6"),
    "skill-065": ("detector-1011", "mod5"),
    "skill-066": ("skill-065", "mod16", "mod6"),
}


def checked(name, digest):
    data = (HERE / name).read_bytes()
    require(sha256(data).hexdigest() == digest, f"SHA-256 mismatch for {name}")
    return data


def mount(manifest):
    ordered = manifest["order"]
    require(len(ordered) == len(set(ordered)) == 66 and ordered[-2:] == ["skill-065", "skill-066"],
            "Expected 64 frozen originals and two registered additions")
    require(manifest["protected"] == ordered[:65], "Protected library inventory changed")
    library = {}
    names = {}
    for name in ordered:
        meta = manifest["skills"][name]
        chart = loads(checked(meta["file"], meta["sha256"]))
        require(chart["schema"] == "r01.frozen-port-skill" and chart["version"] == 1
                and chart["name"] == name and chart["reset"] == 0
                and chart["source_sha256"] == meta["source_sha256"], "Skill header or lineage differs")
        n = chart["archived_states"]
        require(len(chart["table"]) == 4 * n and all(0 <= row < 2 * n for row in chart["table"]),
                "Invalid frozen transition table")
        library[name] = chart
        names[meta["sha256"]] = name
    require(len(names) == 66, "Duplicate frozen skill hash")
    return library, names


def graph_for(case, record, library, names):
    graph = Graph.load(loads(checked(record["graph"], record["graph_sha256"])), library, names)
    require(graph.names == NODES[case], "Elected nodes differ from the archived result")
    if case != "serial":
        chart = library[case]
        require(chart["kind"] == "composite" and record["graph_sha256"] == chart["source_sha256"],
                "Registered graph and reusable view have different lineage")
        pins = tuple(PINS.index(pin) for pin in chart["original_pins"])
        require(projection(graph, pins) == tuple(chart["table"]), "Registered view differs from its source graph")
    return graph


def bv(value):
    return z3.BitVecVal(value, 16)


def symbolic_table(table, state, a, b):
    width = (len(table) // 4 - 1).bit_length()
    values = table + (0,) * (4 * (1 << width) - len(table))
    signals = [a, b, *(z3.Extract(j, j, state) == 1 for j in range(width))]

    @lru_cache(maxsize=None)
    def column(bits, level):
        if bits.count(bits[0]) == len(bits):
            return z3.BoolVal(bool(bits[0]))
        half = len(bits) // 2
        return z3.simplify(z3.If(signals[level], column(bits[half:], level - 1),
                                 column(bits[:half], level - 1)))

    fields = [column(tuple(v >> j & 1 for v in values), len(signals) - 1) for j in range(width + 1)]
    after = bv(0)
    for j, bit in enumerate(fields[1:]):
        after = after | z3.If(bit, bv(1 << j), bv(0))
    return fields[0], after


def symbolic_graph(graph, states, pins, cut=None):
    wires = list(pins)
    after = []
    for j, ((a, b), table) in enumerate(zip(graph.ports, graph.tables, strict=True)):
        aa = z3.BoolVal(False) if cut == ("port", j, 0) else wires[a]
        bb = z3.BoolVal(False) if cut == ("port", j, 1) else wires[b]
        output, following = symbolic_table(table, states[j], aa, bb)
        after.append(following)
        wires.append(z3.BoolVal(False) if cut == ("node", j) else output)
    values = tuple(z3.Sum([z3.If(wires[k], w, 0) for k, w in row]) > threshold
                   for threshold, row in graph.heads)
    return tuple(after), values


def symbolic_reference(case, state, pins):
    p0, p1, p2, p3 = pins
    a, b, *tail = state

    def shift(r, enable, reset, bits):
        return z3.If(reset, bv(0), ((r << 1) | z3.If(enable, bv(1), bv(0))) & ((1 << bits) - 1))

    def count(r, enable, reset, width):
        return z3.If(reset, bv(0), z3.URem(r + z3.If(enable, bv(1), bv(0)), bv(width)))

    if case == "serial":
        a = shift(a, p2, p0, 8)
        pulse = a == 181
        b = count(b, pulse, p3, 5)
        c = count(tail[0], b == 0, p1, 6)
        return (a, b, c), (pulse, z3.Or(b == 0, c == 0))
    a = shift(a, p0, p1, 4)
    pulse = a == 11
    b = count(b, pulse, p1, 5)
    if case == "skill-065":
        return (a, b), (b == 0, pulse)
    c = count(tail[0], b == 0, p1, 16)
    d = count(tail[1], c == 0, p1, 6)
    return (a, b, c, d), (b == 0, z3.Or(c == 0, d == 0))


def solve(name, expected, *clauses):
    solver = z3.Solver()
    solver.set(timeout=20000)
    solver.add(*clauses)
    actual = solver.check()
    require(actual == expected, f"{name} expected {expected}, observed {actual}")


def whole(case, graph):
    dimensions = SHAPES[case]
    q = tuple(z3.BitVec(f"r{j}", 16) for j in range(len(dimensions)))
    pins = tuple(z3.Bools("p0 p1 p2 p3"))
    domain = [z3.ULT(a, bound) for a, bound in zip(q, dimensions, strict=True)]
    next_ref, want = symbolic_reference(case, q, pins)
    next_graph, got = symbolic_graph(graph, normalized(case, q), pins)
    reference_state = normalized(case, next_ref)
    mismatches = [a != b for a, b in zip(got, want, strict=True)]
    relation = [a != b for a, b in zip(reference_state, next_graph, strict=True)]
    invariant = [z3.UGE(a, bound) for a, bound in zip(next_ref, dimensions, strict=True)]
    solve(case + " reset", z3.unsat, *[a == 0 for a in q],
          z3.Or(*(a != b for a, b in zip(normalized(case, q), map(bv, graph.reset), strict=True))))
    solve(case + " inductive whole circuit", z3.unsat, *domain, z3.Or(*(mismatches + relation + invariant)))


def cut_modes(case):
    if case == "serial":
        return {
            "brick1": ("node", 0), "brick2": ("node", 1), "brick3": ("node", 2),
            "brick1->brick2.signal": ("port", 1, 0), "brick2->brick3.signal": ("port", 2, 0),
        }
    if case == "skill-065":
        return {"detector-1011": ("node", 0), "mod5": ("node", 1), "link-1-to-2-port0": ("port", 1, 0)}
    return {
        "skill-065": ("node", 0), "mod16": ("node", 1), "mod6": ("node", 2),
        "link-1-to-2-port0": ("port", 1, 0), "link-2-to-3-port0": ("port", 2, 0),
        "inner-A": ("inner", ("node", 0)), "inner-B": ("inner", ("node", 1)),
        "inner-link-A-B": ("inner", ("port", 1, 0)),
    }


def cut_proof(case, label, graph, cut, record):
    words = record["inputs"]
    origin = (0,) * len(SHAPES[case])
    expected = origin
    for word in words:
        expected, y = reference(case, expected, word)
    actual = list(graph.run(words, cut))[-1][1]
    require((y, actual) == (record["expected"], record["cut_output"]) and y != actual,
            f"{label} failed to reproduce its archived causal counterexample")

    ideal = tuple(map(bv, origin))
    state = tuple(map(bv, graph.reset))
    terms = []
    for tick, word in enumerate(words):
        pins = tuple(z3.Bools(" ".join(f"input_{tick}_{j}" for j in range(4))))
        terms.extend(v == bool(word >> j & 1) for j, v in enumerate(pins))
        a, want = symbolic_reference(case, ideal, pins)
        b, got = symbolic_graph(graph, state, pins, cut)
        ideal = tuple(z3.BitVec(f"oracle_{tick}_{j}", 16) for j in range(len(a)))
        state = tuple(z3.BitVec(f"impl_{tick}_{j}", 16) for j in range(len(b)))
        terms.extend(v == w for v, w in zip((*ideal, *state), (*a, *b), strict=True))
    solve(label, z3.sat, *terms, z3.Or(*(a != b for a, b in zip(want, got, strict=True))))


def execute(case, graph, panel, record):
    digest = sha256()
    n = 0
    counts = {"s": 0, "t": 0}
    for group, words in panel:
        values = [int(word, 16) for word in words]
        digest.update(trace(case, graph, values, record["native_state_bits"]))
        counts[group] += 1
        n += len(values)
    require(counts == {"s": 256, "t": 64} and n == record["ticks"], "Sealed panel inventory changed")
    require(digest.hexdigest() == record["archived_native_trace_sha256"], "Archived native trace hash differs")
    return digest.digest()


def run():
    manifest = loads((HERE / "manifest.json").read_bytes())
    require(manifest["schema"] == "r01-hierarchical-demo-v1", "Unknown demo manifest")
    library, names = mount(manifest)
    graphs = {case: graph_for(case, record, library, names) for case, record in manifest["suites"].items()}
    require(set(graphs) == set(TITLES), "Unexpected demo suites")
    new_library, new_names = mount(loads((HERE / "manifest.json").read_bytes()))
    total = 0
    for case, title in TITLES.items():
        row = manifest["suites"][case]
        panel = [line.split() for line in checked(row["panel"], row["panel_sha256"]).decode("ascii").splitlines()]
        graph = graphs[case]
        whole(case, graph)
        saved = execute(case, graph, panel, row)
        reloaded = graph_for(case, row, new_library, new_names)
        require(execute(case, reloaded, panel, row) == saved, "Fresh JSON reload differs")
        cuts = cut_modes(case)
        require(set(cuts) == set(row["cuts"]), "Causal cut inventory changed")
        for name, mode in cuts.items():
            variant = graph
            if mode[0] == "inner":
                inner = graphs["skill-065"]
                pins = tuple(PINS.index(p) for p in library["skill-065"]["original_pins"])
                variant = replace(graph, tables=(projection(inner, pins, mode[1]), *graph.tables[1:]))
                mode = None
            cut_proof(case, name, variant, mode, row["cuts"][name])
        total += row["ticks"]
        print(f"  {title}: 320/320 sealed, {row['reachable_states']:,} states, whole UNSAT, "
              f"{len(cuts)}/{len(cuts)} cuts SAT, zero distractors")
    print(f"  65/65 protected SHA-256 hashes, 66/66 images, {total:,} exact native trace ticks after JSON reload")
