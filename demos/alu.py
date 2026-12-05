"""Compose eight copies of the saved slice and prove the resulting 32-bit core."""
import hashlib

import z3

from .cells import ROOT, as_word, bits, cascade, checked_json, compare, flags, pack, read, require


def check_bank(components, binders):
    proved = set()
    for name, component in components.items():
        state_pairs = [(0, 0)]
        seen = set(state_pairs)
        for state, reference in state_pairs:
            for x, (flag, next_reference) in enumerate(component["reference"][reference]):
                pins = bits(x, 4) + bits(state, 4)
                word = pack(cascade(component["chains"], pins, binders))
                require(word == (next_reference << 1 | flag), f"{name}: transition mismatch")
                next_state = pack(word >> pin & 1 for pin in component["feedback_bits"])
                pair = next_state, next_reference
                if pair not in seen:
                    state_pairs.append(pair)
                    seen.add(pair)
        for digest in set(component["proofs"].values()) - proved:
            proof = (ROOT / "bank" / (digest + ".smt2")).read_bytes()
            require(hashlib.sha256(proof).hexdigest() == digest, f"{name}: archived proof hash mismatch")
            fixedpoint = z3.Fixedpoint()
            fixedpoint.set(timeout=30_000, engine="spacer")
            query, = fixedpoint.parse_string(proof.decode("utf-8"))
            require(fixedpoint.query(query) == z3.unsat, f"{name}: archived proof failed")
            proved.add(digest)
    print(f"Verified bank: {len(components)} components, {len(proved)} archived proofs rerun.", flush=True)


def run():
    request = read(ROOT / "examples/alu32.json")
    width = request["width"]
    limit = (1 << width) - 1
    manifest = read(ROOT / "bank/manifest.json")
    components = {name: checked_json(ROOT / "bank", name + ".json", digest)
                  for name, digest in manifest.items()}
    bank = read(ROOT / "demo_data/arithmetic.json")["binders"]
    check_bank(components, bank)
    bottom = components[request["bottom"]]["chains"]
    slice_chains = components[request["slice"]]["chains"]

    def tick(opcode, reset, old, broken=False, symbolic=False):
        zero = z3.BoolVal(False) if symbolic else 0
        link, = cascade(bottom, opcode + [zero] * 6, bank, symbolic)
        new = []
        for offset in range(0, width, 4):
            incoming = zero if broken and offset == 4 else link
            link, *nibble = cascade(slice_chains, opcode + [reset, incoming] + old[offset:offset + 4],
                                    bank, symbolic)
            new.extend(nibble)
        return link, new

    register = z3.BitVec("register", width)
    op = z3.BitVec("opcode", 2)
    rst = z3.Bool("reset")
    desired_word = z3.If(rst, 0, z3.If(op == 0, register, z3.If(op == 1, register + 1,
                         z3.If(op == 2, register - 1, register << 1))))
    desired_flag = z3.And(z3.Not(rst), z3.Or(z3.And(op == 1, register == limit),
                          z3.And(op == 2, register == 0),
                          z3.And(op == 3, z3.Extract(width - 1, width - 1, register) == 1)))
    for broken in (False, True):
        flag, word = tick(flags(op, 2)[::-1], rst, flags(register, width), broken, True)
        label = "Cut ripple link" if broken else "Intact core"
        expected = z3.sat if broken else z3.unsat
        # At zero, DEC propagates a borrow across every slice.
        witness = z3.And(op == 2, register == 0, z3.Not(rst)) if broken else True
        flag_result = compare(z3.And(witness, flag != desired_flag), expected, label + " flag")
        word_result = compare(z3.And(witness, as_word(word) != desired_word), expected, label + " word")
        print(f"{label}: flag {flag_result}, register {word_result}", flush=True)

    count = 0
    for program in request["programs"]:
        state = expected = 0
        for command in program:
            raw = 0 if command & 4 else (expected, expected + 1, expected - 1, expected << 1)[command & 3]
            expected = raw & limit
            flag, word = tick(bits(command, 2)[::-1], command >> 2, bits(state, width))
            state = pack(word)
            require(state == expected and flag == (raw < 0 or raw > limit), "ALU trace mismatch")
            count += 1
    print(f"{width}-bit core: {count}/{count} ticks matched; zero retraining.")
