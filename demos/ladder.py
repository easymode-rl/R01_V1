"""Run the saved compounding ladder from one-bit gates to a latched MAC guard."""
import hashlib
from itertools import product

import z3

from .cells import (DATA, Circuit, as_word, binder, bits, cascade, checked_json,
                    compare, flags, read, require)


class Multiplier:
    def __init__(self, spec):
        self.graph = spec["gate_graph"]
        weights = [w for row in spec["features"] + spec["recurrent"] for w in row]
        self.adder = Circuit(weights, 3, 6, two_layer=True)
        self.transition = [[self.adder.step(q, p) for p in range(4)] for q in range(8)]
        self.gate = [[int(binder(self.graph, [a, b])) for b in range(2)] for a in range(2)]

    def add(self, left, right, width):
        word = state = 0
        for index in range(width):
            pins = (left >> index & 1) | (right >> index & 1) << 1
            state = self.transition[state][pins]
            word |= (state & 1) << index
        return word

    def multiply(self, a, b):
        word = 0
        for column in range(8):
            selected = b >> column & 1
            partial = sum(self.gate[a >> index & 1][selected] << (column + index) for index in range(8))
            word = self.add(word, partial, 16)
        return word

    def prove_primitives(self):
        a, b, carry = z3.Bools("a b carry")
        q = z3.BitVec("q", 3)
        compare(binder(self.graph, [a, b], True) != z3.And(a, b), z3.unsat, "AND gate")
        relation = [(0, 0)]
        for state, c in relation:
            for x, y in product(range(2), repeat=2):
                after = self.transition[state][x | y << 1], (x + y + c) // 2
                if after not in relation:
                    relation.append(after)

        def member(state, value):
            return z3.Or(*(z3.And(state == s, value == bool(c)) for s, c in relation))

        nxt = self.adder.symbolic(flags(q, 3), [a, b, z3.BoolVal(False)])
        carry_next = z3.Or(z3.And(a, b), z3.And(a, carry), z3.And(b, carry))
        compare(z3.And(member(q, carry),
                       z3.Or(nxt[0] != z3.Xor(a, z3.Xor(b, carry)),
                             z3.Not(member(as_word(nxt), carry_next)))),
                z3.unsat, "serial-adder invariant")

    def symbolic_add(self, left, right, width):
        # The checked transition table comes directly from the threshold rows.
        left, right = flags(left, width), flags(right, width)
        state = z3.BitVecVal(0, 3)
        out = []
        for a, b in zip(left, right, strict=True):
            next_state = z3.BitVecVal(0, 3)
            for q, row in enumerate(self.transition):
                for pins, dest in enumerate(row):
                    if dest:
                        next_state = z3.If(z3.And(state == q, a == bool(pins & 1), b == bool(pins >> 1)),
                                           z3.BitVecVal(dest, 3), next_state)
            state = next_state
            out.append(z3.Extract(0, 0, state) == 1)
        return as_word(out)


def prove_mac(model):
    acc, value = z3.BitVecs("accumulator product", 16)
    rst = z3.Bool("reset")
    left, right = z3.ZeroExt(1, acc), z3.ZeroExt(1, value)
    output = z3.If(rst, 0, model.symbolic_add(left, right, 17))
    want = z3.If(rst, 0, left + right)
    compare(output != want, z3.unsat, "MAC register and carry")
    return want, rst


def guard_proof(guard, bank, full, reset):
    enable, latched = z3.Bools("enable prior_alert")
    pins = flags(full, 17)[12:] + [enable, reset, latched]
    safe, alert = cascade(guard, pins, bank, True)
    want_alert = z3.And(z3.Not(reset), z3.Or(latched, z3.UGE(full, 4096)))
    want_safe = z3.And(enable, z3.Not(reset), z3.Not(want_alert))
    return compare(z3.Or(alert != want_alert, safe != want_safe), z3.unsat, "threshold guard")


def play(model, guard, bank, programs):
    ticks = 0
    for program in programs:
        acc = ref_acc = 0
        alert = ref_alert = False
        for a, b, enable, rst in program:
            result = 0 if rst else model.add(acc, model.multiply(a, b), 17)
            safe, alert = cascade(guard, bits(result >> 12, 5) + [enable, rst, alert], bank)
            acc = result & 65535
            ref_full = 0 if rst else ref_acc + a * b
            ref_acc = ref_full & 65535
            ref_alert = not rst and (ref_alert or ref_full >= 4096)
            ref_safe = bool(enable and not rst and not ref_alert)
            require((result, safe, alert) == (ref_full, ref_safe, ref_alert), "Guard program mismatch")
            ticks += 1
    return ticks


def binder_sizes(guard, bank):
    cells = wires = 0
    for chain in guard:
        for op, weights in chain:
            cells += 1
            wires += sum(w != 0 for w in weights[:-1])
            if op >= 0:
                cuts, rows, _ = bank[str(op)]
                cells += len(cuts)
                wires += sum(w != 0 for row in rows for _, w in row)
    return cells, wires


def run():
    data = read(DATA / "arithmetic.json")
    saved = checked_json(DATA, "byte_multiplier.json", data["byte_multiplier_sha256"])
    mac = checked_json(DATA, "mac16.json", data["mac16_sha256"])
    require(saved["parents"] == ["AND", "add"] and mac["components"] == ["byte_multiplier", "add"]
            and mac["member_hashes"]["toolbox/byte_multiplier.json"] == data["byte_multiplier_sha256"],
            "Unexpected registered component chain")
    model = Multiplier(saved["circuit"])
    bank, guard = data["binders"], data["guard"]
    model.prove_primitives()
    print("L1: saved AND and serial adder primitives, Z3 UNSAT", flush=True)

    # The adder invariant lifts to each serial word update. The AND theorem
    # equates each partial-product word to either zero or a shifted byte.
    a = z3.ZeroExt(8, z3.BitVec("byte", 8))
    solver = z3.SolverFor("QF_BV")
    solver.set(timeout=30_000)
    for i in range(8):
        require(solver.check((a << i) != a * (1 << i)) == z3.unsat, f"Shift proof failed at {i}")
    for constant in range(256):
        # Substitute the proved shift lemmas and normalize the ring sum.
        shifted = sum((a * (1 << i) for i in range(8) if constant >> i & 1), z3.BitVecVal(0, 16))
        mismatch = z3.simplify(shifted != a * constant, som=True)
        require(solver.check(mismatch) == z3.unsat, f"Multiplier proof failed at {constant}")
    digest = hashlib.sha256()
    for x, y in product(range(256), repeat=2):
        value = model.multiply(x, y)
        require(value == x * y, f"Multiplier mismatch at {x}, {y}")
        digest.update(value.to_bytes(2, "little"))
    require(digest.hexdigest() == data["products_sha256"], "Archived output digest mismatch")
    print(f"L2: byte multiplier, 255 x 255 = {model.multiply(255, 255):,}; 65,536/65,536 pairs, Z3 UNSAT",
          flush=True)

    full, rst = prove_mac(model)
    print(f"L3: {mac['cells']}-cell 16-bit MAC, Z3 UNSAT for next register and carry", flush=True)
    verdict = guard_proof(guard, bank, full, rst)
    guard_cells, guard_wires = binder_sizes(guard, bank)
    require((mac["cells"] + guard_cells, mac["signed_wires"] + guard_wires) == (38, 197),
            "Unexpected guard footprint")
    print(f"L4: 38-cell latched threshold guard, Z3 {verdict} for both outputs", flush=True)
    suite = read(DATA / "guard_sealed.json")
    ticks = play(model, guard, bank, suite)
    print(f"Guard playback: {len(suite)}/{len(suite)} programs, {ticks:,}/{ticks:,} ticks.")
