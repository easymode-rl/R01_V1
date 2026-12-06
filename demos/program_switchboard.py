"""Replay the complete sixteen-slot board against its archived native run."""
from collections import Counter
from functools import lru_cache
from hashlib import sha256
from struct import Struct

import z3

from .cells import as_word, compare, flags, pack, require
from .math_suite import Bundle, Serial, emit
from .program_contracts import COUNTS, SOURCES, WORKBENCHES, terminal


FRAME = Struct("<4H16s")


def cut_feedback(rows):
    return [[t, [(src, w) for src, w in edges if src < 0]] for t, edges in rows]


def threshold_table(rows, inputs):
    masks = [[(1 << (~src if src < 0 else src + inputs), w) for src, w in edges]
             for _, edges in rows]
    require(all(mask < 1 << (len(rows) + inputs) for row in masks for mask, _ in row),
            "The graph references a wire outside its input or state")
    return [pack(sum(w for mask, w in edges if value & mask) > row[0]
                 for edges, row in zip(masks, rows, strict=True))
            for value in range(1 << (len(rows) + inputs))]


def symbolic_tick(rows, pins, state):
    return [z3.Sum([z3.If(pins[~src] if src < 0 else state[src], weight, 0)
                    for src, weight in edges]) > limit for limit, edges in rows]


class WordOrgan:
    """Cache four-digit state transitions derived from the frozen serial graph."""
    def __init__(self, graphs):
        single = Serial(graphs).table
        digits = []
        for q in range(8):
            for left in range(16):
                for right in range(16):
                    state, out = q, 0
                    for j in range(4):
                        state = single[(state << 3) | ((left >> j) & 1) | (((right >> j) & 1) << 1)]
                        out |= (state & 1) << j
                    digits.append(out | (state << 4))
        self.digits = digits
        self.sentinel = [single[q << 3] & 1 for q in range(8)]

    def evaluate(self, a, b):
        d = self.digits
        lo = d[((a & 15) << 4) | (b & 15)]
        middle = d[((lo & 112) << 4) | (a & 240) | ((b >> 4) & 15)]
        high = d[((middle & 112) << 4) | ((a >> 4) & 240) | ((b >> 8) & 15)]
        top = d[((high & 112) << 4) | ((a >> 8) & 240) | (b >> 12)]
        result = (lo & 15) | ((middle & 15) << 4) | ((high & 15) << 8) | ((top & 15) << 12)
        return result, self.sentinel[top >> 4]


def serial_rows(doc):
    [(kind, values)] = doc["chain"]
    require(doc["solved"] and kind == -1 and len(values) == 51,
            "Unexpected frozen serial organ")
    return [dense([values[i:i+7] for i in range(0,21,7)]),
            dense([values[i:i+10] for i in range(21,51,10)])]


def dense(rows):
    return {"rows": [(row[-1], [(~i, w) for i,w in enumerate(row[:-1]) if w]) for row in rows]}


class Arithmetic:
    def __init__(self, bundle, manifest):
        adder = WordOrgan(serial_rows(bundle.load(manifest["adder"]["file"])))
        subtractor = WordOrgan(serial_rows(bundle.load(manifest["subtractor"]["file"])))
        self.add = lru_cache(maxsize=65536)(lambda a,b: adder.evaluate(a,b)[0])
        subtract = lru_cache(maxsize=65536)(subtractor.evaluate)
        self.sub = lambda a,b: subtract(a,b)[0]
        self.ge = lambda a,b: not subtract(a,b)[1]
        mult = bundle.load(manifest["byte-multiplier"]["file"])
        thresholds, edges, (tap,) = mult["gate_graph"]
        gate = dict(rows=list(zip(thresholds,edges,strict=True)), tap=tap, ticks=2)
        table = [emit(gate, i) for i in range(4)]
        require(mult["width"] == 8 and mult["arithmetic_name"] == "add", "Unexpected byte multiplier")
        require([dense(mult["features"]),dense(mult["recurrent"])] ==
                serial_rows(bundle.load(manifest["adder"]["file"])), "Multiplier adder lineage differs")
        partial = [[sum(table[((a >> j) & 1) | (b << 1)] << j for j in range(8))
                    for b in range(2)] for a in range(256)]

        @lru_cache(maxsize=65536)
        def multiply_byte(a,b):
            acc = 0
            row = partial[a]
            for j in range(8):
                acc = self.add(acc, row[(b >> j) & 1] << j)
            return acc

        @lru_cache(maxsize=65536)
        def multiply(a,b):
            return self.add(multiply_byte(a & 255,b), (multiply_byte(a >> 8,b) << 8) & 65535)

        self.operations = (None,self.add,self.sub,multiply)


class Program:
    def __init__(self, description, program, arithmetic, disconnected):
        self.initial_b = description["b_initial"]
        self.horizon = description.get("fixed_horizon",0)
        rows = program["threshold_rows"]
        require(program["initial_state"] == [0]*len(rows), "Expected a zero-state Conductor")
        require(program["ticks"] == (self.horizon or 16), "Conductor horizon differs from its fixture")
        if self.horizon:
            low, high = program.get("opcode_readout_lsb_first", program.get("readout_lsb_first"))
            self.readout = dict(op0=low, op1=high)
        else:
            self.readout = program["readout"]
        if disconnected:
            rows = [[0,[]] for _ in rows]
        self.sensors = description["sensors"]
        self.width = 1 + len(self.sensors)
        require(self.width == len(program.get("pins",["run_enable"])), "Fixture pin count mismatch")
        self.table = threshold_table(rows, self.width)
        self.actions = description["ops"] + [[0,0,0,0]]*(8-len(description["ops"]))
        self.arithmetic = arithmetic
        readout = self.readout
        self.outputs = [(
            (state >> readout["done"]) & 1 if "done" in readout else 0,
            ((state >> readout["op0"]) & 1) + 2*((state >> readout["op1"]) & 1) +
            (4*((state >> readout["op2"]) & 1) if "op2" in readout else 0))
            for state in range(1 << len(rows))]

    def execute(self,x,y):
        variables = [x,y if self.initial_b else 0,x,y,1]
        table, width, outputs = self.table,self.width,self.outputs
        sensors, actions, arithmetic = self.sensors,self.actions,self.arithmetic
        state = 0
        trace = bytearray(16)
        limit = self.horizon or 16
        for j in range(limit):
            observed = 0
            for i,(kind,left,right,threshold) in enumerate(sensors):
                a,b = variables[left],variables[right]
                if kind == 1: flag = arithmetic.ge(a,b)
                elif kind == 2: flag = a == 0
                elif kind == 3: flag = a >= threshold
                else: flag = a >= threshold or b >= threshold
                observed |= flag << i
            state = table[(state << width) | (observed << 1) | 1]
            done, op = outputs[state]
            trace[j] = (observed << 4) | (done << 3) | op
            if done:
                return variables[0],variables[1],j,trace,j+1
            engine,dest,left,right = actions[op]
            if engine:
                variables[dest] = arithmetic.operations[engine](variables[left],variables[right])
        return variables[0],variables[1],limit,trace,limit


class Switchboard:
    def __init__(self, bundle, disconnected=None, router_cut=False):
        self.bundle = bundle
        self.mount = bundle.load("mount-C.json")
        old = bundle.load("mount-B.json")
        self.evidence = bundle.load("native-evidence.json")
        require(self.mount["programs"][:10] == old["programs"][:10] and
                self.mount["organs"] == old["organs"], "The expansion changed a protected definition")
        protected = {r["file"]: sha256(bundle.raw(r["file"])).hexdigest()
                     for r in old["programs"][:10]+list(old["organs"].values())}
        require(len(protected) == 13 and protected == self.evidence["protected"],
                "Protected Stage B hashes differ")
        router = bundle.load("router-C.json")
        require(router["bound_mount_sha256"] == bundle.manifest["data"]["mount-C.json"],
                "Router is bound to a different board")
        self.router = router["threshold_rows"]
        require(len(self.router) == 4 and router["readout"] == list(range(4)) and
                router["launch_clocks"] == ["id","blank"], "Unexpected router ABI")
        table = threshold_table(cut_feedback(self.router) if router_cut else self.router,4)
        self.addresses = [table[table[i] << 4] for i in range(16)]
        arithmetic = Arithmetic(bundle,self.mount["organs"])
        self.programs = []
        self.calls = Counter()
        for slot,fixture in enumerate(self.mount["programs"]):
            b,sensors,operations = WORKBENCHES[slot]
            require(fixture["slot"] == slot and fixture["b_initial"] == b
                    and fixture["sensors"] == [list(r) for r in sensors]
                    and fixture["ops"] == [list(r) for r in operations]
                    and fixture["cases"] == COUNTS[slot], f"Slot {slot} fixture differs from its contract")
            require(fixture["sha256"] == bundle.manifest["data"][fixture["file"]],
                    f"Slot {slot} circuit digest differs")
            self.programs.append(Program(fixture,bundle.load(fixture["file"]),arithmetic,
                                         disconnected == slot))
        require(len(self.programs) == 16, "The board must fill all sixteen slots")

    def query(self, requested,x,y):
        chosen = self.addresses[requested]
        a,b,h,trace,calls = self.programs[chosen].execute(x,y)
        self.calls[requested,chosen] += calls
        return (a,b,h,chosen),trace


def archive_proofs(bundle, mount):
    total = 0
    # The SMT-LIB evaluator preserves each push, pop, check-sat, and reset.
    # The byte multiplication certificate uses independent scoped queries.
    fingerprints = set()
    for name,count in bundle.manifest["proof_queries"].items():
        text = bundle.raw(name).decode("utf-8")
        ctx = z3.Context()
        output = z3.z3core.Z3_eval_smtlib2_string(ctx.ref(),text).split()
        require(output == ["unsat"]*count, f"Z3 archive proof failed for {name}")
        fingerprints.add(bundle.manifest["data"][name])
        total += count
    require(set(bundle.manifest["shared_proofs"]) <= fingerprints, "Missing arithmetic proofs")
    for slot,fixture in enumerate(mount["programs"]):
        record = bundle.manifest["proofs_by_slot"][str(slot)]
        require(record["skill_sha256"] == fixture["sha256"] and record["obligations"] and
                set(record["obligations"]) <= fingerprints, f"Missing proof for slot {slot}")
    return total


def select(address, words):
    result = words[-1]
    for i in range(14,-1,-1):
        result = z3.If(address == i, words[i], result)
    return result


def proofs(board):
    requested = z3.BitVec("requested",4)
    zeros = [z3.BoolVal(False)]*4
    first = symbolic_tick(board.router,flags(requested,4),zeros)
    held = symbolic_tick(board.router,zeros,first)
    route = as_word(held)
    next_blank = symbolic_tick(board.router,zeros,held)
    compare(z3.Or(route != requested, as_word(next_blank) != route),
            z3.unsat, "Stable-hold and address proof")

    # Each archived certificate establishes register/terminal equality on
    # that slot's valid inputs. Compose those verified premises with routing.
    valid = [z3.Bool(f"domain_{i}") for i in range(16)]
    actual = [z3.BitVecs(f"a_{i} b_{i} tick_{i}",16) for i in range(16)]
    wanted = [z3.BitVecs(f"expected_a_{i} expected_b_{i} expected_tick_{i}",16)
              for i in range(16)]
    obligations = []
    for i,(observed,expected) in enumerate(zip(actual,wanted,strict=True)):
        time = observed[2] == 4 if board.programs[i].horizon else z3.ULT(observed[2],16)
        obligations.append(z3.Implies(valid[i],z3.And(time,*[a == b for a,b in zip(observed,expected,strict=True)])))
    in_domain = z3.Or(*[z3.And(requested == i,v) for i,v in enumerate(valid)])
    dispatched = z3.Sum([z3.If(route == i,1,0) for i in range(16)])
    expected = [select(requested,[r[k] for r in wanted]) for k in range(3)]

    def mismatch(values):
        return z3.Or(*[select(route,[r[k] for r in values]) != expected[k] for k in range(3)])

    compare(z3.And(*obligations,in_domain,z3.Or(route != requested,dispatched != 1,mismatch(actual))),
            z3.unsat, "Whole switchboard")
    broken = as_word(symbolic_tick(cut_feedback(board.router),zeros,first))
    compare(broken != requested,z3.sat,"Router feedback cut")
    for key,(x,y,want) in board.evidence["cut_samples"].items():
        slot = int(key)
        fixed = board.programs[slot].horizon or 16
        after = list(actual)
        after[slot] = [z3.BitVecVal(k,16) for k in (x,y if board.programs[slot].initial_b else 0,fixed)]
        compare(z3.And(requested == slot,valid[slot],*obligations,
                       *[q == v for q,v in zip(wanted[slot],want,strict=True)],mismatch(after)),
                z3.sat, f"Cut slot {slot}")
        compare(z3.And(in_domain,requested != slot,*obligations,mismatch(after)),
                z3.unsat, f"Other slots with slot {slot} cut")


def replay_all(board):
    archived = board.evidence["native"]
    hashes = {}
    whole = sha256()
    for slot in range(16):
        trace = sha256()
        count = 0
        for x in range(256):
            for y in range(256):
                expected = terminal(slot,x,y)
                if expected is None:
                    continue
                out,tape = board.query(slot,x,y)
                if out != (*expected,slot):
                    raise RuntimeError(f"Slot {slot} disagreed at ({x}, {y})")
                record = FRAME.pack(*out,tape)
                trace.update(record)
                whole.update(record)
                count += 1
        require(count == COUNTS[slot], f"Slot {slot} domain size differs")
        row = dict(exact=count,total=count,sha256=trace.hexdigest())
        require(row == archived["programs"][str(slot)], f"Slot {slot} differs from native readback")
        if slot < 10:
            require(row == board.evidence["old_traces"][str(slot)], f"Stage B slot {slot} changed")
        hashes[slot] = row["sha256"]
    require(whole.hexdigest() == archived["characters_sha256"], "Full native trace hash differs")
    matrix = [[board.calls[i,j] for j in range(16)] for i in range(16)]
    require(matrix == archived["call_matrix"] and
            all(not n for (i,j),n in board.calls.items() if i != j), "Sleeping call or missing active tick")
    return hashes


def cuts(bundle, board):
    router_cut = Switchboard(bundle,router_cut=True)
    require(router_cut.addresses == [0]*16, "Router cut should alias every ID to slot zero")
    for key,(x,y,want) in board.evidence["cut_samples"].items():
        slot = int(key)
        cut = Switchboard(bundle,disconnected=slot)
        result,_ = cut.query(slot,x,y)
        require(result != (*want,slot), f"Cut slot {slot} still matches its witness")
        for other in range(16):
            if other == slot:
                continue
            a,b = next((a,b) for a in range(256) for b in range(256) if terminal(other,a,b) is not None)
            require(cut.query(other,a,b) == board.query(other,a,b),
                    f"Cutting slot {slot} changed slot {other}")
        name = SOURCES[slot][0]
        print(f"Cut {slot} ({name}): SAT in its own slot, 15/15 other-slot samples exact.")


def run():
    bundle = Bundle("program_switchboard")
    board = Switchboard(bundle)
    obligations = archive_proofs(bundle,board.mount)
    proofs(board)
    print(f"Z3: {obligations:,} frozen obligations rerun. Whole-board and stable hold UNSAT.",flush=True)
    first = replay_all(board)
    print(f"16/16 slots, {sum(COUNTS):,}/{sum(COUNTS):,} exact registers and halt ticks. "
          "Complete archived native traces matched. Sleeping Conductor calls: 0/15.",flush=True)
    fresh = Switchboard(Bundle("program_switchboard"))
    require(replay_all(fresh) == first, "Fresh JSON reload differs")
    print("Fresh JSON reload matched all queries. Stage B: 13/13 frozen hashes and all old traces matched.")
    cuts(bundle,board)
    print("Router feedback cut: SAT. All 16 IDs now select slot zero.")
    native = board.evidence["benchmarks"]
    control, full = native["routing_and_conductor"], native["end_to_end"]
    print(f"Archived matched native runs: {control['percent_saved']:.2f}% fewer Router/Conductor cycles, "
          f"{full['percent_saved']:.2f}% fewer end-to-end cycles.")
