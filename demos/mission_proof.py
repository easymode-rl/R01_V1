"""Exhaustive product-state exploration with Z3 transition and failure checks."""
from collections import defaultdict
from functools import lru_cache
from itertools import permutations

import z3

from .cells import as_word, compare, flags, require
from .switchboard import HARVEST_GOAL, REACTOR_GOAL, bus, complete, plant_transition, reset, route, router_pins
from .worlds import disturbance

WORLDS = ("shield", "fetch", "harvest", "reactor")


def explore(routers, skills, mode):
    router_edges, skill_edges, world_edges = defaultdict(set), defaultdict(set), defaultdict(set)

    @lru_cache(None)
    def stage(env, start, board):
        plant = reset(env, [0, 0, 0, 0, start])
        running = {(plant, 0, 0, 0, board, -1): ()}
        exits = {}
        for age in range(32):
            frontier = {}
            for (state, timing, memory, progress, (top, shelves), address), prefix in running.items():
                for event, next_timing in disturbance(WORLDS[env], timing):
                    raw = bus(env, state, event)
                    next_board, chosen = (top, shelves), address
                    readings = []
                    if address < 0:
                        new_shelves = list(shelves)
                        pins = router_pins(raw)
                        new_top, shelf, chosen = route(routers, pins, top, new_shelves, mode)
                        shelf_pins = pins & ((1 << routers[shelf + 1].inputs) - 1)
                        readings = [(0, top, pins, new_top),
                                    (shelf + 1, shelves[shelf], shelf_pins, new_shelves[shelf])]
                        next_board = new_top, tuple(new_shelves)
                        for index, *edge in readings:
                            router_edges[index].add(tuple(edge))
                    skill = skills[chosen]
                    pins = skill.project(raw)
                    next_memory = skill.circuit.step(memory, pins)
                    skill_edges[chosen].add((memory, pins, next_memory))
                    action = skill.action(next_memory)
                    nxt, bad, _, gain = plant_transition(env, state, event, action)
                    total = min(REACTOR_GOAL if env == 3 else HARVEST_GOAL, progress + gain)
                    done = complete(env, age, bad, total)
                    turn = state, event, action, age, progress, nxt, bad, gain, done
                    world_edges[env].add(turn)
                    trace = prefix + ((readings, (chosen, memory, pins, next_memory), env, turn),)
                    if bad or (age == 31 and not done):
                        return exits, trace
                    if done:
                        exits.setdefault(next_board, trace)
                    else:
                        frontier.setdefault((nxt, next_timing, next_memory, total, next_board, chosen), trace)
            running = frontier
        return exits, None

    cases = 0
    for order in permutations(range(len(WORLDS))):
        for start in range(3):
            boards = {(0, (0,) * 8): ()}
            cases += 1
            for env in order:
                successors = {}
                for board, prefix in boards.items():
                    exits, failure = stage(env, start, board)
                    if failure:
                        return cases, prefix + failure, router_edges, skill_edges, world_edges
                    for state, trace in exits.items():
                        successors.setdefault(state, prefix + trace)
                require(successors, "Stage has no completing history")
                boards = successors
    return cases, None, router_edges, skill_edges, world_edges


def circuit_check(circuit, rows):
    memory = z3.BitVec("memory", circuit.state_bits)
    pins = z3.BitVec("pins", circuit.inputs)
    expected = z3.BitVec("expected", circuit.state_bits)
    region = z3.Or(*(z3.And(memory == m, pins == p, expected == n) for m, p, n in rows))
    calculated = as_word(circuit.symbolic(flags(memory, circuit.state_bits), flags(pins, circuit.inputs)))
    return z3.And(region, calculated != expected)


def world_step(env, state, event, action, age, progress):
    if env == 0:
        on = action % 2 == 1
        strike = event >= 2
        bad = z3.Or(z3.And(strike, z3.Not(on)), z3.And(on, state == 0))
        nxt = z3.If(bad, state, z3.If(on, state - 1, z3.If(state == 4, 4, state + 1)))
        return nxt, bad, z3.If(z3.And(strike, z3.Not(bad)), 1, 0), z3.And(z3.Not(bad), age == 31)
    if env == 1:
        pos, carrying = state / 2, state % 2 == 1
        pos = z3.If(z3.And(action == 1, pos > 0), pos - 1,
                    z3.If(z3.And(action == 2, pos < 4), pos + 1, pos))
        delivered = z3.And(carrying, pos == 4)
        nxt = 2 * pos + z3.If(z3.And(z3.Not(delivered), z3.Or(carrying, pos == 0)), 1, 0)
        gain = z3.If(delivered, 1, 0)
        return nxt, z3.BoolVal(False), gain, progress + gain >= 2
    if env == 3:
        fire = action % 2 == 1
        bad = z3.And(fire, state > 0)
        nxt = z3.If(bad, state, z3.If(fire, 2, z3.If(state > 0, state - 1, 0)))
        gain = z3.If(z3.And(fire, z3.Not(bad)), 1, 0)
        return nxt, bad, gain, z3.And(z3.Not(bad), age == 31, progress + gain >= REACTOR_GOAL)
    harvest, deposit = action % 2 == 1, action >= 2
    bad = z3.And(harvest, z3.Or(deposit, event == 1))
    nxt = z3.If(bad, state, z3.If(deposit, 0, z3.If(z3.And(harvest, state < 3), state + 1, state)))
    gain = z3.If(z3.And(deposit, z3.Not(bad)), state, 0)
    return nxt, bad, gain, z3.And(z3.Not(bad), age == 31, progress + gain >= HARVEST_GOAL)


def world_check(env, rows):
    args = z3.Ints("plant event action age progress")
    out = [z3.Int("nxt"), z3.Bool("bad"), z3.Int("gain"), z3.Bool("done")]
    region = z3.Or(*(z3.And(*(v == n for v, n in zip(args + out, row, strict=True))) for row in rows))
    nxt, bad, gain, done = world_step(env, *args)
    diff = z3.Or(nxt != out[0], bad != out[1], gain != out[2], done != out[3],
                 bad, z3.And(args[3] == 31, z3.Not(done)))
    return z3.And(region, diff)


def observed(circuit, old, pins, after):
    args = [z3.BoolVal(bool(pins >> i & 1)) for i in range(circuit.inputs)]
    state = [z3.BoolVal(bool(old >> i & 1)) for i in range(circuit.state_bits)]
    return [bit == bool(after >> i & 1) for i, bit in enumerate(circuit.symbolic(state, args))]


def witness_check(routers, skills, trace, mode):
    checks = []
    for router_values, skill_values, env, turn in trace:
        for index, old, pins, after in router_values:
            if (index == 0 and mode == "cut-top") or (index > 0 and mode == "cut-shelf"):
                checks.append(z3.BoolVal(after == 0))
            else:
                checks.extend(observed(routers[index], old, pins, after))
        index, old, pins, after = skill_values
        checks.extend(observed(skills[index].circuit, old, pins, after))
        state, event, action, age, progress, nxt, bad, gain, done = turn
        ref = world_step(env, *[z3.IntVal(x) for x in turn[:5]])
        checks.extend(expr == value for expr, value in zip(ref, (nxt, bad, gain, done), strict=True))
    checks.append(z3.Or(ref[1], z3.And(age == 31, z3.Not(ref[3]))))
    return compare(z3.And(*checks), z3.sat, mode)


def prove(routers, skills, mode):
    cases, failure, router_edges, skill_edges, world_edges = explore(routers, skills, mode)
    if mode != "sparse":
        require(failure, "Missing router ablation witness")
        return witness_check(routers, skills, failure, mode), cases
    require(not failure, "The exhaustive mission graph reached a failure")
    require(set(skill_edges) == {21, 43, 52, 58}, "A distractor was reachable during the mission proof")
    for index, rows in router_edges.items():
        compare(circuit_check(routers[index], rows), z3.unsat, f"router {index}")
    for index, rows in skill_edges.items():
        compare(circuit_check(skills[index].circuit, rows), z3.unsat, f"skill {index}")
    for env, rows in world_edges.items():
        compare(world_check(env, rows), z3.unsat, WORLDS[env])
    return "UNSAT", cases
