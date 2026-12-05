"""Replay the #0652 lifelong board and check the #0649 regression panel."""
from collections import Counter
import hashlib
import json
from time import process_time

from .cells import DATA, Circuit, checked_json, pack, read, require
from .worlds import sense, transition

HARVEST_GOAL = 3
REACTOR_GOAL = 8
FIXTURES = DATA.parent / "target/bridge/lifelong/fixtures"


def reset(env, panel):
    return (4, 2 * (panel[4] + 1), 0, 0)[env]


def outside(env, age, panel):
    return panel[6 + age] if env == 0 else panel[38 + age] if env == 2 else 0


def bus(env, state, event):
    if env == 0:
        return (event & 1) | (state > 0) << 1 | (state <= 1) << 11
    if env == 1:
        return sense("fetch", state, event) << 2
    if env == 2:
        return sense("harvest", state, event) << 5 | 128
    return (1 << 8) | (state == 2) << 10


def router_pins(raw):
    return (raw & 511) | (raw >> 10 & 1) << 9


def plant_transition(env, state, event, action):
    if env == 0:
        nxt, bad, _, gain = transition("shield", state, event, action)
        return nxt, bad, 0, gain
    if env == 1:
        nxt, bad, _, gain = transition("fetch", state, event, action)
        return nxt, bad, int(nxt == 1 and not state & 1), gain
    nxt, bad, _, gain = transition("harvest" if env == 2 else "reactor", state, event, action)
    return nxt, bad, 0, gain


def complete(env, age, bad, goals):
    return not bad and ((env == 0 and age == 31) or (env == 1 and goals >= 2) or
                        (env == 2 and age == 31 and goals >= HARVEST_GOAL) or
                        (env == 3 and age == 31 and goals >= REACTOR_GOAL))


def route(routers, pins, top, shelves, mode):
    top = 0 if mode == "cut-top" else routers[0].step(top, pins)
    shelf = top & 7
    router = routers[shelf + 1]
    masked = pins & ((1 << router.inputs) - 1)
    shelves[shelf] = 0 if mode == "cut-shelf" else router.step(shelves[shelf], masked)
    return top, shelf, 8 * shelf + (shelves[shelf] & 7)


class Skill:
    def __init__(self, spec):
        self.circuit = Circuit(spec["weights"], spec["inputs"], spec["cells"], spec["kind"] == "two-layer")
        self.projection = [11 if pin == 9 else pin for pin in spec["projection"]]
        self.mask = (1 << spec["action_bits"]) - 1
        self.shift = spec["action_shift"]
        self.task = spec["task"]

    def project(self, raw):
        return pack(raw >> pin & 1 for pin in self.projection)

    def action(self, state):
        return state >> self.shift & self.mask


def load():
    library = FIXTURES / "library"
    manifest = read(library / "manifest.json")
    models = [checked_json(library, name, manifest[name]) for name in sorted(manifest)]
    require([m["address"] for m in models] == list(range(64)), "Incomplete library")
    evidence = read(DATA / "switchboard.json")
    seed = read(FIXTURES / "seed.json")
    board = checked_json(FIXTURES, "board.json", seed["board_sha256"])
    suite = checked_json(FIXTURES, "sealed.json", seed["sealed_sha256"])
    prior = read(FIXTURES / "old-board.json")
    require(len(evidence["protected_skills"]) == 56 and len(evidence["protected_routers"]) == 7,
            "Incomplete freeze audit")
    for i in range(56):
        name = f"address-{i:02}.json"
        require(manifest[name] == evidence["protected_skills"][name], f"Frozen skill changed at {name}")
    for i, expected in enumerate(evidence["protected_routers"], 1):
        ending = evidence["router_line_ending"]
        old = (json.dumps(prior[i], separators=(",", ":")) + ending).encode()
        new = (json.dumps(board[i], separators=(",", ":")) + ending).encode()
        require(hashlib.sha256(old).hexdigest() == hashlib.sha256(new).hexdigest() == expected,
                f"Frozen router changed on shelf {i-1}")
    routers = [Circuit(row, 10 if i in (0, 8) else 8, 6) for i, row in enumerate(board)]
    return routers, [Skill(m) for m in models], suite, evidence


def rollout(routers, skills, suite, mode, stages=4):
    calls = Counter()
    traces = []
    wins = ticks = cells = router_ticks = 0
    started = process_time()
    for panel in suite:
        top, shelves, trace = 0, [0] * 8, []
        cleared = 0
        for env in panel[:stages]:
            state = reset(env, panel)
            pins = router_pins(bus(env, state, outside(env, 0, panel)))
            top, shelf, address = route(routers, pins, top, shelves, mode)
            router_ticks += 1
            cells += 6 * (2 - (mode in ("cut-top", "cut-shelf")))
            skill = skills[address]
            local = goals = 0
            for age in range(32):
                event = outside(env, age, panel)
                raw = bus(env, state, event)
                if mode == "always":
                    # Match the benchmark control: advance the chosen skill,
                    # evaluate the others from zero and discard their outputs.
                    outputs = [item.circuit.step(local if i == address else 0, item.project(raw))
                               for i, item in enumerate(skills)]
                    local = outputs[address]
                    calls.update(range(len(skills)))
                    cells += sum(item.circuit.cells for item in skills)
                else:
                    local = skill.circuit.step(local, skill.project(raw))
                    calls[address] += 1
                    cells += skill.circuit.cells
                ticks += 1
                action = skill.action(local)
                state, bad, pickup, gain = plant_transition(env, state, event, action)
                goals += gain
                done = complete(env, age, bad, goals)
                plant = state | (bad << 4) | (pickup << 5) | (gain << 6)
                trace.append(plant | action << 9 | address << 11 | local << 17 | env << 23 |
                             done << 25 | (age == 0) << 26 | shelf << 27)
                if bad or done:
                    break
            if not done:
                break
            cleared += 1
        wins += cleared == stages
        traces.append(trace)
    return wins, ticks, cells, router_ticks, calls, traces, process_time() - started


def trace_hash(traces):
    return hashlib.sha256(b"".join(tick.to_bytes(4, "little") for row in traces for tick in row)).hexdigest()


def verify_board(log=None):
    from .mission_proof import prove

    routers, skills, suite, evidence = load()
    stored = sum(s.circuit.cells for s in skills)
    require(len(suite) == 256 and stored == 322, "Unexpected #0652 fixtures")
    sparse = rollout(routers, skills, suite, "sparse")
    always = rollout(routers, skills, suite, "always")
    wins, ticks, cells, entry, calls, traces, elapsed = sparse
    require(wins == always[0] == len(suite) and traces == always[5]
            and trace_hash(traces) == evidence["native_trace_sha256"], "Four-stage readback mismatch")
    require(ticks == 28415 and sorted(calls) == [21, 43, 52, 58] and sum(calls.values()) == ticks,
            "Unexpected skill dispatch")
    original = [r[:3] + [255] + r[3:] for r in read(DATA / "switchboard_sealed.json")]
    regression = rollout(routers, skills, original, "sparse", stages=3)
    require(regression[0] == 256 and regression[1] == 20223
            and trace_hash(regression[5]) == evidence["prior_trace_sha256"], "Original mission trace changed")
    verdict, cases = prove(routers, skills, "sparse")
    require(cases == 72, "Missing mission proof cases")
    native = evidence["native_cycles_per_tick"]
    savings = 1 - native[0] / native[1]
    if log:
        log(f"Frozen library: {len(skills)} skills, {stored} cells")
        log(f"Four-stage sealed: {wins}/{len(suite)} wins, {ticks:,} ticks, {100*(1-entry/ticks):.2f}% router sleep")
        log(f"Executed cells/tick: {cells/ticks:.4f} sparse vs {always[2]/ticks:.4f} always-on")
        log("Skill calls: " + ", ".join(f"{i} {skills[i].task}={calls[i]:,}" for i in sorted(calls)))
        log("Distractors called: 0/60")
        log(f"Archived #0652 native CPU: {native[0]:.1f} vs {native[1]:,.1f} cycles/tick ({savings:.2%} saved)")
        log(f"This Python replay: {elapsed:.3f} vs {always[6]:.3f} CPU seconds")
        log(f"Whole mission over 24 stage orders, all valid starts and legal histories: {verdict}")
        log("Zero forgetting: 56/56 skill hashes and 7/7 router hashes; 20,223/20,223 original native ticks reproduced.")
    ablations = {}
    for mode in ("cut-top", "cut-shelf"):
        cut_verdict, _ = prove(routers, skills, mode)
        cut = rollout(routers, skills, suite, mode)
        require(cut[0] == 0, "Router ablation unexpectedly finished a mission")
        ablations[mode] = {"wins": cut[0], "proof": cut_verdict.lower()}
        if log:
            log(f"Freeze {mode[4:]} router output: {cut[0]}/{len(suite)} wins, Z3 {cut_verdict}")
    return dict(status="unsat_exact",execution_backend="python",stored_skills=len(skills),stored_cells=stored,
                wins=wins,sealed_missions=len(suite),ticks=ticks,proof=verdict.lower(),proof_cases=cases,
                mean_active_cells=cells/ticks,always_on_active_cells=always[2]/ticks,distractor_calls=0,
                skill_calls=dict(calls),native_baseline_cycles=native,native_baseline_savings=savings,
                prior_trace_ticks=regression[1],freeze=dict(skills=56,routers=7),ablations=ablations)


def run():
    verify_board(lambda message: print(message, flush=True))
