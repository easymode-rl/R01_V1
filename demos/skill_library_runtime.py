"""Portable executor for frozen bank graphs and the three sealed contracts."""
from dataclasses import dataclass
from itertools import product
from math import prod
from struct import Struct

from .cells import require

PINS = ("p0", "p1", "p2", "p3", "brick1_out", "brick2_out", "brick3_out")
SHAPES = {"serial": (256, 5, 6), "skill-065": (16, 5), "skill-066": (16, 5, 16, 6)}


@dataclass(frozen=True)
class Graph:
    names: tuple
    ports: tuple
    tables: tuple
    heads: tuple
    reset: tuple

    @classmethod
    def load(cls, raw, library, names):
        require(raw["format"] == "r01.threshold_graph" and raw["version"] == 3
                and raw["bank_interface"] == "frozen-port-skill-v1", "Unknown saved graph format")
        require(raw["inputs"] == list(PINS[:4]) and raw["outputs"] == {"y0": "y0", "y1": "y1"},
                "Unexpected graph ports")
        parts = raw["bank_nodes"]
        keys = tuple(names[node["component_hash"]] for node in parts)
        require(1 <= len(parts) <= 3 and len(set(keys)) == len(parts), "Invalid component count")
        ports = []
        reset = []
        for index, node in enumerate(parts):
            require(node["id"] == PINS[4 + index] and node["type"] == "bank_component",
                    "Invalid component node")
            wires = node["input_pins"]
            require(len(wires) == 2 and all(w in PINS[:4 + index] for w in wires),
                    "Expected two backward or external inputs")
            ports.append(tuple(PINS.index(w) for w in wires))
            reset.append(node["private_reset"])
        tables = tuple(tuple(library[k]["table"]) for k in keys)
        require(all(0 <= q < len(rows) // 4 for q, rows in zip(reset, tables, strict=True)),
                "Invalid private reset")
        heads = []
        for index, node in enumerate(raw["nodes"]):
            require(node["type"] == "threshold" and node["id"] == f"y{index}", "Invalid readout")
            require(all(w in PINS[:4 + len(parts)] for w, _ in node["signed_wires"]), "Invalid readout wire")
            heads.append((node["threshold"], tuple((PINS.index(w), n) for w, n in node["signed_wires"])))
        require(len(heads) == 2, "Expected two readout channels")
        return cls(keys, tuple(ports), tables, tuple(heads), tuple(reset))

    def step(self, state, word, cut=None):
        after = []
        for j, ((a, b), table) in enumerate(zip(self.ports, self.tables, strict=True)):
            bit_a = (word >> a) & 1 if cut != ("port", j, 0) else 0
            bit_b = (word >> b) & 1 if cut != ("port", j, 1) else 0
            packed = table[4 * state[j] + bit_a + 2 * bit_b]
            after.append(packed >> 1)
            if cut != ("node", j):
                word |= (packed & 1) << (4 + j)
        result = sum((sum(weight for pin, weight in row if word >> pin & 1) > threshold) << i
                     for i, (threshold, row) in enumerate(self.heads))
        return tuple(after), result, word

    def run(self, words, cut=None):
        state = self.reset
        for word in words:
            state, answer, bus = self.step(state, word, cut)
            yield state, answer, bus


def reference(case, state, word):
    p0, p1, p2, p3 = (word >> i & 1 for i in range(4))
    a, b, *tail = state
    if case == "serial":
        a = 0 if p0 else ((a << 1) | p2) & 255
        pulse = int(a == 181)
        b = 0 if p3 else (b + pulse) % 5
        c = 0 if p1 else (tail[0] + (b == 0)) % 6
        return (a, b, c), pulse | (int(b == 0 or c == 0) << 1)
    a = 0 if p1 else ((a << 1) | p0) & 15
    pulse = int(a == 11)
    b = 0 if p1 else (b + pulse) % 5
    if case == "skill-065":
        return (a, b), int(b == 0) | (pulse << 1)
    c = 0 if p1 else (tail[0] + (b == 0)) % 16
    d = 0 if p1 else (tail[1] + (c == 0)) % 6
    return (a, b, c, d), int(b == 0) | (int(c == 0 or d == 0) << 1)


def normalized(case, state):
    return (state[0] | (state[1] << 4), *state[2:]) if case == "skill-066" else state


def trace(case, graph, words, stride):
    """Encode the same little-endian ticks as the archived native harness."""
    require(stride in (8, 16), "Unknown native state field")
    pack = Struct("<Q").pack
    state = (0,) * len(SHAPES[case])
    data = bytearray()
    for word, (actual, answer, bus) in zip(words, graph.run(words), strict=True):
        state, expected = reference(case, state, word)
        require(answer == expected and actual == normalized(case, state),
                "Sealed output or private state differs from the contract")
        packed = sum(value << (stride * i) for i, value in enumerate(actual))
        data.extend(pack(packed | (bus << (3 * stride)) | (answer << (3 * stride + 8))))
    return data


def projection(graph, pins, cut=None):
    """Recompute the two-port frozen view across the whole Cartesian state domain."""
    shape = [len(table) // 4 for table in graph.tables]
    strides = [prod(shape[:i]) for i in range(len(shape))]
    result = [0] * (4 * prod(shape))
    for state in product(*(range(width) for width in shape)):
        index = 4 * sum(q * s for q, s in zip(state, strides, strict=True))
        for x in range(4):
            word = ((x & 1) << pins[0]) | ((x >> 1) << pins[1])
            after, answer, _ = graph.step(state, word, cut)
            result[index + x] = (2 * sum(q * s for q, s in zip(after, strides, strict=True))) | (answer & 1)
    return tuple(result)
