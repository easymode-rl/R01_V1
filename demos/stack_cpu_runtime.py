"""Compiler-free executor for the frozen stored-program stack CPU."""
from functools import lru_cache
from itertools import product
from struct import Struct

from .cells import require
from .ladder import Multiplier

NUM, DUP, BEGIN, END, SWAP, ADD, SUB, MUL, CALL, RET, LOAD, STORE, JZ = range(13)
EOS, END_JUMP, JZ_JUMP, NO_ACTION = 15, 19, 28, 31
RAM_WORDS = 32
LIMIT = 8192
PINS = ("op0", "op1", "op2", "op3", "eos", "data_empty", "data_has_one",
        "data_has_two_plus", "top_is_zero", "ctrl_empty", "ram_addr_valid",
        "previous_memory", *(f"feature{i}" for i in range(8)))
CELLS = (*PINS[12:], "memory", "action0", "action1", "action2", "action3",
         "modifier", "valid", "done")
OPCODES = ("NUM", "DUP", "LOOP_BEGIN", "LOOP_END_NZ", "SWAP", "ADD", "SUB", "MUL",
           "CALL", "RET", "LOAD", "STORE", "JZ", "reserved", "reserved", "EOS")
EVENT = Struct("<7H8B")
OUTCOME = Struct("<12H3B")
CUT_ARITHMETIC = {"adder-cut": ADD, "subtractor-cut": SUB, "multiplier-cut": MUL}


def rows(doc):
    require(doc["schema"] == "r01.stored-program-ram-cpu" and doc["version"] == 1
            and doc["reset_memory"] == 0 and doc["mode"] == 2
            and tuple(doc["opcode"]) == OPCODES, "Unexpected CPU circuit format")
    cells = doc["cells"]
    require(tuple(row["name"] for row in cells) == CELLS, "Unexpected CPU cell layout")
    selected = []
    for i, row in enumerate(cells):
        pins = PINS[:12] if i < 8 else PINS
        wires = dict(row["wires"])
        require(len(wires) == len(row["wires"]) and set(wires) <= set(pins),
                "Unexpected CPU wire source")
        require(all(type(n) is int and -7 <= n <= 7 for n in (*wires.values(), row["threshold"])),
                "Unexpected CPU weight or threshold")
        selected.append((row["threshold"], tuple((1 << PINS.index(pin), w)
                                                for pin, w in wires.items())))
    require(sum(len(wires) for _, wires in selected) == 51, "Unexpected CPU wire count")
    return selected


def conductor(doc):
    gates = rows(doc)

    @lru_cache(maxsize=4096)
    def activate(pins):
        decision = 0
        for i, (threshold, weights) in enumerate(gates):
            bit = sum(w for mask, w in weights if pins & mask) > threshold
            if i < 8:
                pins |= bit << (12 + i)
            else:
                decision |= bit << (i - 8)
        return decision

    return activate


def nibble_table(graph):
    require(graph["readout"] == [13, 14, 15, 16, 12] and len(graph["rows"]) == 8,
            "Unexpected slice layout")
    table = []
    for carry, left, right in product(range(2), range(16), range(16)):
        bits = [carry, *((n >> i) & 1 for i in range(4) for n in (left, right))]
        for row in graph["rows"]:
            bits.append(sum(bits[i] * w for i, w in row["wires"]) > row["threshold"])
        table.append(sum(bits[source] << bit for bit, source in enumerate(graph["readout"])))
    return table


class WordMath:
    def __init__(self, slices, byte_product):
        require(slices["schema"] == "r01-nibble-carry-lookahead" and slices["version"] == 1
                and byte_product["circuit"]["width"] == 8, "Unexpected saved math organ format")
        self.slices = {ADD: nibble_table(slices["add"]), SUB: nibble_table(slices["subtract"])}
        self.serial = Multiplier(byte_product["circuit"])
        self.byte = lru_cache(maxsize=65536)(self.serial.multiply)

    def apply(self, op, left, right):
        if op == MUL:
            low_a, high_a = left & 255, left >> 8
            low_b, high_b = right & 255, right >> 8
            cross = self.serial.add(self.byte(high_a, low_b), self.byte(low_a, high_b), 16)
            return self.serial.add(self.byte(low_a, low_b), (cross << 8) & 65535, 16)
        table = self.slices[op]
        word = carry = 0
        for shift in range(0, 16, 4):
            index = (carry << 8) | (((left >> shift) & 15) << 4) | ((right >> shift) & 15)
            value = table[index]
            carry = value >> 4
            word |= (value & 15) << shift
        return word


def execute(code, activate, math, cut=None):
    """Execute only the action emitted by the saved threshold graph."""
    require(len(code) < 128 and all(0 <= payload <= 65535 and
            (token in range(13) or token == EOS) and
            (token not in (CALL, JZ) or payload <= len(code)) for token, payload in code),
            "Unsupported ROM encoding")
    data, control = [], []
    ram = [0] * RAM_WORDS
    trace = bytearray()
    pc = memory = halt_pc = jumps = calls = returns = reads = writes = operations = 0
    max_data = max_control = max_calls = call_depth = 0
    control_active = cut != "control-pc-cut"
    data_active = cut != "data-stack-cut"
    ram_active = data_active and cut != "ram-cut"
    cut_op = CUT_ARITHMETIC.get(cut)
    for ticks in range(1, LIMIT + 1):
        token, operand = code[pc] if pc < len(code) else (EOS, 0)
        eos = token == EOS
        depth = len(data)
        address_valid = ((token == LOAD and depth and data[-1] < RAM_WORDS) or
                         (token == STORE and depth >= 2 and data[-2] < RAM_WORDS))
        pins = ((0 if eos else token) | (eos << 4) | (32 << min(depth, 2)) |
                (int(bool(depth) and data[-1] == 0) << 8) | (int(not control) << 9) |
                (int(address_valid) << 10) | (memory << 11))
        decision = activate(pins)
        memory = decision & 1
        op = decision >> 1 & 31
        done, valid = decision >> 7, decision >> 6 & 1
        next_pc, action = pc, NO_ACTION
        fault = arithmetic = ram_kind = ram_index = ram_value = 0
        if done:
            halt_pc = pc
        elif eos or (op > JZ and op not in (END_JUMP, JZ_JUMP)):
            fault = 1
        else:
            next_pc, action = pc + 1, op
            if op in (BEGIN, CALL):
                if control_active:
                    control.append((next_pc, int(op == CALL)))
                    if op == CALL:
                        if operand > len(code):
                            fault = 1
                        else:
                            next_pc = operand
                            calls += 1
                            call_depth += 1
            elif op in (END, RET, END_JUMP):
                if not control or (op != RET and not depth):
                    fault = 1
                else:
                    if op != RET and data_active:
                        data.pop()
                    if op == END_JUMP:
                        next_pc = control[-1][0]
                        jumps += 1
                    else:
                        address, frame = control.pop()
                        call_depth -= frame
                        if op == RET:
                            next_pc = address
                            returns += 1
            elif op in (JZ, JZ_JUMP):
                if not depth or (op == JZ_JUMP and operand > len(code)):
                    fault = 1
                elif op == JZ_JUMP and control_active:
                    next_pc = operand
            elif op in (LOAD, STORE):
                if ram_active:
                    required = 1 if op == LOAD else 2
                    if depth < required or data[-required] >= RAM_WORDS:
                        fault = 1
                    elif op == LOAD:
                        ram_kind, ram_index = 1, data[-1]
                        ram_value = ram[ram_index]
                        data[-1] = ram_value
                        reads += 1
                    else:
                        ram_kind, ram_value, ram_index = 2, data.pop(), data.pop()
                        ram[ram_index] = ram_value
                        writes += 1
            elif data_active:
                if (op == DUP and not depth) or (op >= SWAP and depth < 2):
                    fault = 1
                elif op == NUM:
                    data.append(operand)
                elif op == DUP:
                    data.append(data[-1])
                elif op == SWAP:
                    data[-2], data[-1] = data[-1], data[-2]
                else:
                    rhs, lhs = data.pop(), data.pop()
                    if op == cut_op:
                        data.append(0)
                    else:
                        data.append(math.apply(op, lhs, rhs))
                        operations += 1
                        arithmetic = 1
        output = data[-1] if data else 0
        anchor = control[-1][0] if control else 0
        max_data = max(max_data, len(data))
        max_control = max(max_control, len(control))
        max_calls = max(max_calls, call_depth)
        trace.extend(EVENT.pack(pc, next_pc, len(data), len(control), output, anchor, ram_value,
                                action, done, valid, arithmetic, decision, fault, ram_kind, ram_index))
        if done or fault:
            break
        pc = next_pc
    result = dict(value=output, ticks=ticks, halt_pc=halt_pc, loop_jumps=jumps, calls=calls,
                  returns=returns, reads=reads, writes=writes, math=operations, data_depth=max_data,
                  control_depth=max_control, call_depth=max_calls, valid=valid,
                  halted=bool(done), fault=bool(fault))
    return result, OUTCOME.pack(*result.values()) + trace
