"""Verify the saved form-consistency gate against its eight binary predicates."""
import z3

from .cells import binder, bits, compare, pack, require, symbolic_gates
from .math_suite import Bundle


def expected(x):
    land, bed, bath, garage, spaces, date, price, signed = bits(x, 8)
    structural = (land and (bed or bath or garage or spaces)) or (
        not land and (not bed or not bath)) or garage != spaces
    date_price = not (date and price)
    disclosure = not land and not signed
    return pack((not (structural or date_price or disclosure), structural, date_price, disclosure))


def reference(pins):
    land, bed, bath, garage, spaces, date, price, signed = pins
    structural = z3.Or(z3.And(land, z3.Or(bed, bath, garage, spaces)),
                       z3.And(z3.Not(land), z3.Or(z3.Not(bed), z3.Not(bath))), z3.Xor(garage, spaces))
    date_price = z3.Not(z3.And(date, price))
    disclosure = z3.And(z3.Not(land), z3.Not(signed))
    return z3.Not(z3.Or(structural, date_price, disclosure)), structural, date_price, disclosure


class Channel:
    def __init__(self, chain, gates):
        self.rows = []
        self.width = 0
        self.gates = gates
        self.tables = {op: [binder(graph, bits(word, 2)) for word in range(4)]
                       for op, graph in gates.items()}
        for op, weights in chain:
            slot = self.width if weights[8] else None
            if slot is not None:
                self.width += 1
            data = [sum(w * ((x >> j) & 1) for j, w in enumerate(weights[:8])) for x in range(256)]
            values = [int(y + q * weights[8] > weights[9]) for q in (0, 1) for y in data]
            self.rows.append((op, weights, slot, values))

    def step(self, state, word):
        next_state = out = 0
        for op, _, slot, values in self.rows:
            old = ((state >> slot) & 1) if slot is not None else 0
            bit = values[word | (old << 8)]
            if slot is not None:
                next_state |= bit << slot
            out = bit if op < 0 else self.tables[str(op)][out | (bit << 1)]
        return next_state, out

    def reach(self):
        reached = [0]
        seen = {0}
        for state in reached:
            for word in range(256):
                following, _ = self.step(state, word)
                if following not in seen:
                    reached.append(following)
                    seen.add(following)
        return reached

    def symbolic(self, pins, state):
        following = []
        out = z3.BoolVal(False)
        for op, weights, slot, _ in self.rows:
            old = state[slot] if slot is not None else z3.BoolVal(False)
            bit, = symbolic_gates([weights], pins + [old])
            if slot is not None:
                following.append(bit)
            out = bit if op < 0 else binder(self.gates[str(op)], [out, bit], True)
        return following, out

    def prove(self, channel):
        states = self.reach()
        pins = [z3.Bool(f"pin_{j}") for j in range(8)]
        state = [z3.Bool(f"state_{j}") for j in range(self.width)]

        def invariant(q):
            return z3.Or(*(z3.And(*(bit if (n >> i) & 1 else z3.Not(bit) for i, bit in enumerate(q)))
                           for n in states))

        following, out = self.symbolic(pins, state)
        want = reference(pins)
        compare(z3.Not(invariant([z3.BoolVal(False)] * self.width)), z3.unsat, "Vulcan reset")
        compare(z3.And(invariant(state), z3.Not(invariant(following))), z3.unsat, "Vulcan invariant")
        compare(z3.And(invariant(state), out != want[channel]), z3.unsat, f"Vulcan output {channel}")
        if channel == 0:
            compare(z3.And(invariant(state), out, z3.Or(*want[1:])), z3.unsat, "Invalid approval")
            compare(z3.And(invariant(state), z3.Not(out), want[0]), z3.unsat, "False rejection")


def word(channels, state, inputs):
    pairs = [model.step(q, inputs) for model, q in zip(channels, state, strict=True)]
    return [q for q, _ in pairs], pack(out for _, out in pairs)


def run():
    folder = Bundle("vulcan")
    doc = folder.load("cascade.json")
    require(doc["version"] == 1 and doc["reset_state"] == 0, "Unexpected Vulcan skill format")
    gates = doc["role23_binders"]
    channels = [Channel(chain, gates) for chain in doc["channels"]]
    cells = sum(1 + (len(gates[str(op)][0]) if op >= 0 else 0)
                for chain in doc["channels"] for op, _ in chain)
    require(cells == 29 and len(channels) == 4, "Unexpected Vulcan footprint")
    for index, channel in enumerate(channels):
        channel.prove(index)
    zero = [0] * 4
    for inputs in range(256):
        _, actual = word(channels, zero, inputs)
        require(actual == expected(inputs), f"Vulcan exhaustive mismatch at {inputs}")
    stress = folder.load("stress.json")
    require(len(stress) == 1000, "Unexpected stress panel size")
    for valid, corrupt in stress:
        first, accept = word(channels, zero, valid)
        second, reject = word(channels, first, corrupt)
        _, corrected = word(channels, second, valid)
        require(accept == corrected == expected(valid) == 1, "Vulcan falsely rejected a valid form")
        require(reject == expected(corrupt) and (reject & 1) == 0, "Vulcan approved an invalid form")
    print("Vulcan Gatekeeper (29 cells): 256/256 field combinations exact.")
    print("1,000/1,000 simulated extraction errors caught. Zero false passes or rejections.")
    print("Z3: all four outputs, invalid approval, and false rejection checks UNSAT.")
