"""Small reference executor for the saved signed threshold-cell circuits."""
import hashlib
import json
from pathlib import Path

import z3

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "demo_data"


def read(path):
    return json.loads(path.read_bytes())


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def checked_json(directory, name, sha256):
    raw = (directory / name).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == sha256, f"Hash mismatch for {name}")
    return json.loads(raw)


def bits(word, width):
    return [(word >> index) & 1 for index in range(width)]


def pack(values):
    return sum(int(value) << index for index, value in enumerate(values))


def flags(value, width):
    return [z3.Extract(index, index, value) == 1 for index in range(width)]


def gates(rows, pins):
    return [sum(weight * pin for weight, pin in zip(row[:-1], pins, strict=True)) > row[-1]
            for row in rows]


def symbolic_gates(rows, pins):
    return [z3.PbGe([(pin if w > 0 else z3.Not(pin), abs(w))
                     for w, pin in zip(row[:-1], pins, strict=True) if w],
                    row[-1] + 1 - sum(w for w in row[:-1] if w < 0))
            if any(row[:-1]) else z3.BoolVal(0 > row[-1]) for row in rows]


class Circuit:
    def __init__(self, weights, inputs, cells, two_layer=False):
        self.inputs = inputs
        self.cells = cells
        self.state_bits = cells // 2 if two_layer else cells
        stride = inputs + self.state_bits + 1
        cut = self.state_bits * stride
        self.first = [weights[i:i + stride] for i in range(0, cut, stride)]
        stride += self.state_bits
        self.second = [weights[i:i + stride] for i in range(cut, len(weights), stride)]
        require(len(weights) == cut + (self.state_bits * stride if two_layer else 0),
                "Invalid circuit dimensions")
        self.sparse_first = self.sparse_rows(self.first)
        self.sparse_second = self.sparse_rows(self.second)

    @staticmethod
    def sparse_rows(rows):
        return [(row[-1], [(1 << i, w) for i, w in enumerate(row[:-1]) if w]) for row in rows]

    @staticmethod
    def fire(rows, word):
        return pack(sum(w for mask, w in wires if word & mask) > limit for limit, wires in rows)

    def step(self, state, pins):
        word = pins | state << self.inputs
        first = self.fire(self.sparse_first, word)
        if self.second:
            return self.fire(self.sparse_second, word | first << (self.inputs + self.state_bits))
        return first

    def symbolic(self, state, pins):
        word = pins + state
        first = symbolic_gates(self.first, word)
        return symbolic_gates(self.second, word + first) if self.second else first

    def cut_feedback(self):
        weights = [w if i < self.inputs or i == len(row) - 1 else 0
                   for row in self.first for i, w in enumerate(row)]
        require(not self.second, "Feedback ablation expects a coupled block")
        return Circuit(weights, self.inputs, self.cells)


def compare(condition, expected, label):
    solver = z3.Solver()
    solver.set(timeout=30_000)
    solver.add(condition)
    result = solver.check()
    require(result == expected, f"{label}: Z3 returned {result}, expected {expected}")
    return str(result).upper()


def as_word(values):
    return z3.Concat(*[z3.If(value, z3.BitVecVal(1, 1), z3.BitVecVal(0, 1))
                       for value in reversed(values)])


def binder(graph, pins, symbolic=False):
    cuts, wires, (tap,) = graph
    old = [z3.BoolVal(False) if symbolic else False] * len(cuts)
    for _ in range(2):
        rows = []
        for cutoff, connections in zip(cuts, wires, strict=True):
            row = [0] * (len(pins) + len(cuts))
            for source, weight in connections:
                row[-1 - source if source < 0 else len(pins) + source] += weight
            rows.append(row + [cutoff])
        old = (symbolic_gates if symbolic else gates)(rows, pins + old)
    return old[tap]


def cascade(chains, pins, binders, symbolic=False):
    evaluate = symbolic_gates if symbolic else gates
    output = []
    for chain in chains:
        value = None
        for op, weights in chain:
            require(len(weights) == 10 and weights[8] == 0, "Unexpected clause format")
            clause, = evaluate([weights[:8] + [weights[9]]], pins)
            value = clause if op < 0 else binder(binders[str(op)], [value, clause], symbolic)
        output.append(value)
    return output
