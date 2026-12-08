"""Portable interpreter and native-format trace packing for saved stack controllers."""
from struct import Struct

from .cells import require

EOS = 4
SEPARATOR = 3
SINGLE = Struct('<5B65s130H')
DUAL = Struct('<8H196s196I')
OPERATIONS = {'0': 'HOLD', '1': 'POP', '2': 'PUSH_0', '3': 'PUSH_1'}
SINGLE_INPUTS = ('symbol_type_or_bit', 'closing_bracket', 'eos', 'stack_empty',
                 'stack_top', 'previous_memory', 'feature_a', 'feature_b')
SINGLE_CELLS = ('feature_a', 'feature_b', 'memory', 'op0', 'op1', 'value', 'emit', 'done')
DUAL_INPUTS = ('symbol_0', 'symbol_1', 'symbol_2', 'separator', 'eos', 'stackA_empty',
               'stackA_top', 'stackB_empty', 'stackB_top', 'previous_memory0', 'previous_memory1')
DUAL_CELLS = ('feature_a', 'feature_b', 'memory0', 'memory1_or_emit', 'A_op1', 'A_op0',
              'B_op1', 'B_op0', 'value', 'done')


def load_weights(doc, dual):
    require(doc['reset_memory'] == 0 and doc['opcode'] == OPERATIONS, 'Unexpected stack interface')
    cells = DUAL_CELLS if dual else SINGLE_CELLS
    inputs = DUAL_INPUTS + DUAL_CELLS[:-1] if dual else SINGLE_INPUTS
    require(tuple(row['name'] for row in doc['cells']) == cells, 'Unexpected cell order')
    schema = 'r01.external-two-binary-stack-conductor' if dual else 'r01.external-binary-stack-conductor'
    require(doc['schema'] == schema and doc['version'] in ((1, 2) if dual else (1,)), 'Unexpected circuit format')
    weights = []
    for index, row in enumerate(doc['cells']):
        wires = dict(row['wires'])
        permitted = inputs[:11 + index] if dual else inputs[:6 if index < 2 else 8]
        require(len(wires) == len(row['wires']) and wires.keys() <= set(permitted), 'Invalid circuit wire')
        values = [wires.get(name, 0) for name in inputs] + [row['threshold']]
        require(all(type(w) is int and -7 <= w <= 7 for w in values), 'Weight or threshold out of range')
        weights.extend(values)
    if dual:
        taps = [cells.index(n) for n in doc['op_readout']] if doc['version'] == 2 else [5, 4, 7, 6]
        require(len(taps) == 4, 'Expected four stack opcode bits')
        weights.extend(taps)
    return weights


def single_step(weights, pins):
    values = [(pins >> i) & 1 for i in range(6)] + [0, 0]
    output = 0
    for index in range(8):
        row = weights[9 * index:9 * index + 9]
        bit = int(sum(w * v for w, v in zip(row[:8], values, strict=True)) > row[-1])
        if index < 2:
            values[6 + index] = bit
        else:
            output |= bit << (index - 2)
    return output


def dual_step(weights, packed, task):
    token = packed & 7
    a, b, memory = (packed >> 3) & 3, (packed >> 5) & 3, packed >> 7
    values = [int(token == i) for i in range(5)]
    values += [int(a == 0), int(a == 2), int(b == 0), int(b == 2), memory & 1, memory >> 1]
    outputs = []
    for index in range(10):
        row = weights[index * 21:index * 21 + 21]
        bit = int(sum(w * v for w, v in zip(row, values)) > row[20])
        values.append(bit)
        outputs.append(bit)
    op_a_lo, op_a_hi, op_b_lo, op_b_hi = (outputs[i] for i in weights[210:])
    next_state = outputs[2] + (2 * outputs[3] if task else 0)
    emitter = 0 if task else outputs[3]
    return (next_state + 4 * op_a_lo + 8 * op_a_hi + 16 * op_b_lo + 32 * op_b_hi +
            64 * outputs[8] + 128 * outputs[9] + 256 * emitter)


def apply_op(stack, op):
    if op >= 2:
        stack.append(op - 2)
    elif op == 1 and stack:
        stack.pop()


def view(stack):
    return stack[-1] + 1 if stack else 0


def bracket_reference(word):
    pending = []
    for symbol in word:
        if symbol & 2:
            if not pending or pending.pop() != (symbol & 1):
                return 0
        else:
            pending.append(symbol & 1)
    return int(not pending)


def run_single(table, task, enabled, word):
    n = len(word)
    stack, emitted, trace = [], [], []
    memory, early, halt = 0, 0, 255
    for tick in range(2 * n + 2 if task == 2 else n + 1):
        token = word[tick] if tick < n else EOS if tick == n else 0
        top = view(stack)
        pins = token | ((top == 0) << 3) | ((top == 2) << 4) | (memory << 5)
        action = table[pins]
        trace.append((pins << 6) | action)
        memory = action & 1
        value = (action >> 3) & 1
        if action & 32:
            halt = tick
            break
        if task == 2 and action & 16:
            emitted.append(value)
            early += tick <= n
        if enabled:
            apply_op(stack, (action >> 1) & 3)
    if task == 2:
        correct = not early and halt == 2 * n + 1 and emitted == list(reversed(word))
    else:
        correct = halt == n and value == bracket_reference(word)
    return correct, SINGLE.pack(len(trace), halt, len(emitted), value, early, bytes(emitted[:65]),
                                *trace, *([0] * (130 - len(trace))))


def dual_reference(task, word):
    if task == 1:
        separator = word.index(SEPARATOR)
        return int(word[:separator] == word[separator + 1:])
    count, tail = divmod(len(word), 3)
    return int(not tail and count > 0 and word == [0] * count + [1] * count + [2] * count)


def run_dual(table, task, ports, word):
    n = len(word)
    a, b, emitted, trace = [], [], [], []
    position, memory, early, eos, halt = 0, 0, 0, 65535, 65535
    limit = (3 * n + 1, 2 * n + 2, n + 1)[task]
    for tick in range(limit):
        token = word[position] if position < n else EOS
        if token == EOS and eos == 65535:
            eos = tick
        pins = token | (view(a) << 3) | (view(b) << 5) | (memory << 7)
        action = table[pins]
        trace.append((pins << 9) | action)
        memory = action & 3
        value = (action >> 6) & 1
        if action & 128:
            halt = tick
            break
        if task == 0 and action & 256:
            emitted.append(value)
            early += token != EOS
        if ports & 1:
            apply_op(a, (action >> 2) & 3)
        if ports & 2:
            apply_op(b, (action >> 4) & 3)
        # Keep the delimiter asserted until the controller has emptied A.
        if token != EOS and (task != 1 or token != SEPARATOR or not a):
            position += 1
    if task == 0:
        correct = halt == 3 * n and not early and not a and not b and emitted == word
    else:
        correct = halt == eos != 65535 and value == dual_reference(task, word)
    return correct, DUAL.pack(len(trace), halt, len(emitted), value, early, eos, len(a), len(b),
                              bytes(emitted), *trace, *([0] * (196 - len(trace))))
