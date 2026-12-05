"""Replay two outcome-trained policies and rerun their independent proofs."""
from collections import deque

import z3

from .cells import DATA, Circuit, as_word, compare, flags, read, require
from .worlds import disturbance, sense, transition


def rollout(circuit, world, program):
    state, q = (4 if world == "shield" else 2 * (program + 1)), 0
    events = program if world == "shield" else [0] * 32
    for event in events:
        q = circuit.step(q, sense(world, state, event))
        state, crash, win, _ = transition(world, state, event, q >> (circuit.cells - 2))
        if crash or win:
            return win
    return world == "shield"


def shield_step(circuit, energy, phase, memory, cue):
    pins = [cue, energy <= 1]
    next_memory = circuit.symbolic(flags(memory, 4), pins)
    on = next_memory[2]
    crash = z3.Or(z3.And(phase == 2, z3.Not(on)), z3.And(on, energy == 0))
    next_energy = z3.If(on, energy - 1, z3.If(energy == 4, 4, energy + 1))
    next_phase = z3.If(phase == 0, z3.If(cue, 1, 0), (phase + 1) % 4)
    return crash, (next_energy, next_phase, as_word(next_memory))


def shield_proof(circuit, ablated):
    initial = (4, 0, 0)
    history = {initial: ()}
    queue = deque([initial])
    witness = None
    while queue and witness is None:
        state = queue.popleft()
        energy, phase, memory = state
        for event, next_phase in disturbance("shield", phase):
            q = circuit.step(memory, sense("shield", energy, event))
            nxt, crash, _, _ = transition("shield", energy, event, q >> 2)
            cue_path = history[state] + (bool(event & 1),)
            if crash:
                witness = cue_path
                break
            after = nxt, next_phase, q
            if after not in history:
                history[after] = cue_path
                queue.append(after)
    if ablated:
        require(witness, "Feedback cut did not expose a shield failure")
        state = z3.IntVal(4), z3.IntVal(0), z3.BitVecVal(0, 4)
        constraints = []
        for index, cue in enumerate(witness):
            if cue:
                constraints.append(state[1] == 0)
            crash, state = shield_step(circuit, *state, z3.BoolVal(cue))
            constraints.append(crash if index + 1 == len(witness) else z3.Not(crash))
        return compare(z3.And(*constraints), z3.sat, "shield feedback cut")
    require(witness is None, "Shield safety counterexample")

    def member(state):
        return z3.Or(*(z3.And(*(x == y for x, y in zip(state, key, strict=True))) for key in history))

    energy, phase = z3.Ints("energy phase")
    memory = z3.BitVec("memory", 4)
    cue = z3.Bool("cue")
    crash, after = shield_step(circuit, energy, phase, memory, cue)
    query = z3.Or(z3.Not(member(initial)), z3.And(member((energy, phase, memory)),
                  z3.Or(z3.Not(cue), phase == 0), z3.Or(crash, z3.Not(member(after)))))
    return compare(query, z3.unsat, "shield unbounded safety")


def key_proof(circuit, ablated):
    start = z3.Int("start")
    pos, key, memory = start, z3.BoolVal(False), z3.BitVecVal(0, 6)
    won = z3.BoolVal(False)
    constraints = [start >= 1, start <= 3]
    for index in range(32):
        pins = [pos == 0, pos == 4, z3.And(pos > 0, pos < 4)]
        next_memory = circuit.symbolic(flags(memory, 6), pins)
        left, right = next_memory[4:]
        dest = z3.If(won, pos, z3.If(z3.And(left, z3.Not(right), pos > 0), pos - 1,
                                   z3.If(z3.And(right, z3.Not(left), pos < 4), pos + 1, pos)))
        next_pos = z3.Int(f"position_{index}")
        next_key = z3.Bool(f"key_{index}")
        next_q = z3.BitVec(f"state_{index}", 6)
        next_won = z3.Bool(f"win_{index}")
        constraints.extend([next_pos == dest, next_key == z3.Or(key, next_pos == 0),
                            next_q == as_word(next_memory), next_won == z3.Or(won, z3.And(key, next_pos == 4))])
        pos, key, memory, won = next_pos, next_key, next_q, next_won
    return compare(z3.And(*constraints, z3.Not(won)), z3.sat if ablated else z3.unsat, "key and door")


def run():
    for world, label, inputs, cells, proof in (
        ("shield", "Delayed-Cue Shield", 2, 4, shield_proof),
        ("key", "Key-and-Door", 3, 6, key_proof),
    ):
        saved = read(DATA / f"{world}.json")
        circuit = Circuit(saved["weights"], inputs, cells)
        print(f"{label}: {cells} cells, trained from episode outcomes with zero tick-level answers",
              flush=True)
        for cut in (False, True):
            tested = circuit.cut_feedback() if cut else circuit
            wins = sum(rollout(tested, world, row) for row in saved["sealed"])
            require(wins == (0 if cut else 256), f"Unexpected {world} playback")
            verdict = proof(tested, cut)
            print(f"  {'Feedback cut' if cut else 'Intact'}: {wins}/{len(saved['sealed'])} passed, Z3 {verdict}")
