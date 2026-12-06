"""Replay the saved divider, square root, circle test, and signed PID."""
import hashlib
from math import isqrt
import struct

import z3

from .cells import DATA, pack, read, require


class Bundle:
    def __init__(self, directory):
        self.directory = DATA / directory
        self.manifest = read(self.directory / "manifest.json")

    def raw(self, name):
        data = (self.directory / name).read_bytes()
        require(hashlib.sha256(data).hexdigest() == self.manifest["data"][name],
                f"Hash mismatch for {name}")
        return data

    def load(self, name):
        import json
        return json.loads(self.raw(name))

    def prove(self, name):
        # These archived queries are hashed alongside the exact saved weights.
        raw = self.raw(name).decode("utf-8")
        lines = (line for line in raw.splitlines()
                 if not line.startswith(("(set-option", "(check-sat)")))
        solver = z3.Solver()
        solver.set(timeout=30_000)
        solver.from_string("\n".join(lines))
        require(solver.check() == z3.unsat, f"Proof failed for {name}")


def tick(graph, word, state=0):
    return pack(sum(w * (((word >> ~src) & 1) if src < 0 else ((state >> src) & 1))
                    for src, w in edges) > threshold for threshold, edges in graph["rows"])


def emit(graph, word):
    state = 0
    for _ in range(graph["ticks"]):
        state = tick(graph, word, state)
    return (state >> graph["tap"]) & 1


def cascade(rows, word):
    out = 0
    for row in rows:
        signal = emit(row["raw"], word)
        out = signal if row["fold"] is None else emit(row["fold"], out | (signal << 1))
    return out


class Serial:
    def __init__(self, graphs):
        features, state = graphs
        self.table = [tick(state, key | (tick(features, key) << 6)) for key in range(64)]

    def word(self, left, right, width, sentinel=None):
        table = self.table
        state = encoded = 0
        for bit in range(width):
            state = table[(state << 3) | ((left >> bit) & 1) | (((right >> bit) & 1) << 1)]
            encoded |= (state & 1) << bit
        if sentinel is not None:
            encoded |= (table[(state << 3) | sentinel] & 1) << width
        return encoded


class Selector:
    def __init__(self, rows):
        self.table = [cascade(rows, word) for word in range(8)]

    def word(self, select, left, right, width):
        # Broadcast the saved one-bit selector across a static bus.
        mask = (1 << width) - 1
        pick_left = self.table[select | 2]
        pick_right = self.table[select | 4]
        return mask & ((left & -pick_left) | (right & -pick_right))


def divider(doc, expected_hash):
    trial = Serial(doc["subtractor"]).word
    choose = Selector(doc["mux"])
    zeros = [cascade(doc["zero"], value) for value in range(256)]
    stream = hashlib.sha256()
    packed = struct.Struct("<I").pack
    for a in range(256):
        for b in range(256):
            q = r = 0
            for place in range(7, -1, -1):
                shifted = (r << 1) | ((a >> place) & 1)
                tentative = trial(shifted, b, 8, 0)
                take = choose.table[(tentative >> 8) | 4]
                r = choose.word(take, tentative, shifted, 8)
                q = (q << 1) | take
            zero = zeros[b]
            q = choose.word(zero, 0, q, 8)
            r = choose.word(zero, 0, r, 8)
            require((q, r, zero) == ((*divmod(a, b), 0) if b else (0, 0, 1)),
                    f"Divider mismatch at ({a}, {b})")
            stream.update(packed(q | (r << 8) | (zero << 16)))
    require(stream.hexdigest() == expected_hash, "Divider differs from archived native trace")
    print("Divider (10 cells): 65,536/65,536 exact, including all 256 zero divisors.")


def root_replay(doc, expected_hash):
    subtract = Serial(doc["subtractor"]).word
    choose = Selector(doc["selector"])
    stream = hashlib.sha256()
    packed = struct.Struct("<I").pack
    for n in range(65536):
        r = s = 0
        for place in range(14, -1, -2):
            shifted = (r << 2) | ((n >> place) & 3)
            trial = subtract(shifted, (s << 2) | 1, 10, 0)
            take = choose.table[(trial >> 10) | 4]
            r = choose.word(take, trial, shifted, 10)
            s = (s << 1) | take
        require(s == isqrt(n) and r == n - s * s, f"Square root mismatch at {n}")
        stream.update(packed(s | (r << 8)))
    require(stream.hexdigest() == expected_hash, "Square root differs from archived native trace")
    print("Integer square root (9 cells): 65,536/65,536 exact. 65,535 gives 255 remainder 510.")


def circle_replay(doc, panel, expected_hash):
    add = Serial(doc["adder"]).word
    compare_words = Serial(doc["comparator"]).word
    gate = [emit(doc["multiplier"]["gate"], pattern) for pattern in range(4)]
    squares = []
    for x in range(256):
        total = 0
        for col in range(8):
            right = ((x >> col) & 1) << 1
            row = sum(gate[right | ((x >> bit) & 1)] << (bit + col) for bit in range(8))
            total = add(total, row, 16)
        require(total == x * x, f"Square mismatch at {x}")
        squares.append(total)
    stream = hashlib.sha256()
    packed = struct.Struct("<I").pack
    boundaries = {}
    for case in panel:
        x, y, radius = case & 255, (case >> 8) & 255, case >> 16
        dist = add(squares[x], squares[y], 17)
        inside = compare_words(squares[radius], dist, 17, 1) >> 17
        require(dist == x * x + y * y and inside == (dist <= radius * radius),
                f"Circle mismatch at ({x}, {y}, {radius})")
        stream.update(packed(dist | (inside << 17)))
        if (x, y, radius) in ((3, 4, 5), (5, 12, 13), (8, 15, 17), (255, 255, 255)):
            boundaries[x, y, radius] = dist, inside
    require(len(panel) == 65536 and stream.hexdigest() == expected_hash,
            "Circle differs from archived sealed native trace")
    require(boundaries == {(3, 4, 5): (25, 1), (5, 12, 13): (169, 1),
                           (8, 15, 17): (289, 1), (255, 255, 255): (130050, 0)},
            "Circle boundary check failed")
    print("Circle collision (13 cells): 65,536/65,536 sealed, including 3-4-5, 5-12-13, and 8-15-17.")
    print("Maximum squared distance: 130,050. Whole proof covers 16,777,216 triples.")


def signed(word, width):
    return word - ((word >> (width - 1)) << width)


def pid_replay(doc, episodes, traces):
    add = Serial(doc["adder"]).word
    subtract = Serial(doc["subtractor"]).word
    select = Selector(doc["selector"]).word
    require(doc["gains"] == {"p": 8, "i": 1, "d": 32}, "Unexpected saved PID gains")
    packet = struct.Struct("<ii6h").pack
    counts = []
    for mode in ("full-pid", "p-only"):
        locked = 0
        stream = hashlib.sha256()
        for ep in episodes:
            x, v, target, load = (ep[key] for key in ("position", "velocity", "target", "load"))
            previous = integral = 0
            for _ in range(64):
                measured = max(-128, min(127, (x + 2048) // 4096))
                error = signed(subtract(target, measured, 9), 9)
                raw = signed(add(integral, error, 10), 10)
                low = subtract(raw, -128, 11) >> 10
                high = subtract(127, raw, 11) >> 10
                integral = signed(select(low, 128, select(high, 127, raw, 8), 8), 8)
                derivative = signed(subtract(error, previous, 10), 10)
                effort_i, effort_d = (integral, derivative << 5) if mode == "full-pid" else (0, 0)
                effort = signed(add(add(error << 3, effort_i, 16), effort_d, 16), 16)
                previous = error
                v = (27 * v + (effort - load) * 4096 + 16) // 32
                x += v
                stream.update(packet(x, v, error, integral, derivative, effort, previous, measured))
            locked += abs(x - target * 4096) <= 4096
        require(stream.hexdigest() == traces[mode], f"PID {mode} differs from archived native trace")
        counts.append(locked)
    require(len(episodes) == 256 and counts == [256, 0], "PID sealed lock results differ")
    print("Signed PID (15 cells): 256/256 lock vs 0/256 P-only on the simulated plant.")


def run():
    data = Bundle("math")
    manifest = data.manifest
    for name in sorted(manifest["data"]):
        if name.endswith(".smt2"):
            data.prove(name)
    print("Z3: raw primitive, divider, square-root, circle, and PID proof queries UNSAT.", flush=True)
    divider(data.load("divider.json"), manifest["traces"]["divider"])
    root_replay(data.load("isqrt.json"), manifest["traces"]["isqrt"])
    circle_replay(data.load("circle.json"), data.load("circle-panel.json"), manifest["traces"]["circle"])
    pid_replay(data.load("pid.json"), data.load("pid-episodes.json"), manifest["traces"]["pid"])
