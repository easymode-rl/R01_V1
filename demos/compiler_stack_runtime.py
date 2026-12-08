"""Compiler-free replay of the frozen expression and statement controllers."""
from functools import lru_cache
from struct import Struct

from .cells import require

HALT_ERROR, EMIT, PUSH, POP, DISCARD, FINISH = range(6)
NUM, PLUS, MINUS, TIMES, LEFT, RIGHT, EOS = range(7)
S_NUM, VAR, S_ADD, S_SUB, S_MUL, S_LP, S_RP, EQ, SEMI, LOOP, LB, RB, WHILE, RETURN, END = range(15)
B_NUM, B_BEGIN, B_END, B_SWAP, B_LOAD, B_STORE, B_EOS = 0, 2, 3, 4, 10, 11, 15
ASSIGN, OPEN, CLOSE, RETURN_EXPR, DONE = range(1, 6)
EXPR_HEAD = Struct("<3H3B")
STATEMENT_HEAD = Struct("<5H3B")
INSTRUCTION = Struct("<BH")
EXPR_STEP = Struct("<I")
STATEMENT_STEP = Struct("<Q")

EXPR_PINS = ("num", "low_operator", "multiply", "left_paren", "right_paren", "eos", "is_sub",
             "op_empty", "op_top_is_lparen", "op_top_is_add_sub", "op_top_is_mul", "previous_memory",
             *(f"feature{i}" for i in range(7)),
             "emit_num", "push_op", "pop_emit_op", "pop_discard_lparen", "emit_eos_done")
STATEMENT_PINS = ("var", "loop", "close", "return", "eof", "other", "eq_ahead", "left_brace_ahead",
                  "while_ahead", "footer_lparen", "footer_var", "footer_rparen", "footer_semi",
                  "block_empty", "previous_return", *(f"feature{i}" for i in range(9)),
                  "assign", "open", "close_loop", "return_expr", "finish")


def circuit(doc, expressions):
    """Map the saved threshold DAG and its one private feedback bit."""
    if expressions:
        schema, pins, raw_count, features, memory, wires = (
            "r01.infix-compiler", EXPR_PINS, 12, 7, "memory", 38)
        actions = ("HALT_ERR", "EMIT_NUM", "PUSH_OP", "POP_EMIT_OP", "POP_DISCARD_LPAREN", "EMIT_EOS_DONE")
        reset = "reset_memory"
    else:
        schema, pins, raw_count, features, memory, wires = (
            "r01.statement-compiler", STATEMENT_PINS, 15, 9, "return_memory", 16)
        actions = ("HALT_ERR", "ASSIGN", "OPEN_LOOP", "CLOSE_LOOP", "RETURN_EXPR", "FINISH")
        reset = "returned_initial"
    heads = features + 5
    names = (*pins[raw_count:], memory, "suppress")
    require(doc["schema"] == schema and doc["version"] == 1 and doc["mode"] == 1
            and doc[reset] == 0 and tuple(doc["actions"]) == actions, "Unexpected compiler format")
    require(tuple(row["name"] for row in doc["cells"]) == names, "Unexpected compiler row layout")
    rows = []
    for index, row in enumerate(doc["cells"]):
        active = raw_count if index < features else raw_count + features if index < heads else len(pins)
        taps = dict(row["wires"])
        require(len(taps) == len(row["wires"]) and set(taps) <= set(pins[:active])
                and all(type(v) is int and -7 <= v <= 7 for v in (*taps.values(), row["threshold"])),
                "Invalid compiler threshold or wire")
        rows.append((row["threshold"], tuple((1 << pins.index(pin), w) for pin, w in taps.items())))
    require(sum(len(taps) for _, taps in rows) == wires, "Unexpected compiler wire count")

    @lru_cache(maxsize=4096)
    def decide(packed):
        action = 0
        for index, (threshold, taps) in enumerate(rows):
            bit = sum(w for mask, w in taps if packed & mask) > threshold
            if index < heads:
                packed |= bit << (raw_count + index)
            if index >= features:
                action |= bit << (index - features)
        return action

    return decide


def decoded(raw):
    mask = raw & 31
    if raw & 64 or not mask:
        return HALT_ERROR
    return 255 if mask & (mask - 1) else mask.bit_length()


def encode_program(program):
    return b"".join(INSTRUCTION.pack(token, payload) for token, payload in program)


def expression(source, decide, operator_stack=True):
    """Run the frozen expression compiler and preserve its native record layout."""
    stack, code, trace = [], [], []
    cursor = state = peak = 0
    halted = valid = fault = 0
    for _ in range(64):
        token, payload = source[cursor] if cursor < len(source) else (EOS, 0)
        category = PLUS if token == MINUS else token - (token > MINUS)
        top = (0 if not stack else 1 if stack[-1] == LEFT else 3 if stack[-1] == TIMES else 2)
        previous = state
        pins = (1 << category) | ((token == MINUS) << 6) | (1 << (7 + top)) | (previous << 11)
        raw = decide(pins)
        state = raw >> 5 & 1
        action = decoded(raw)
        if action == HALT_ERROR:
            halted = 1
        elif action == FINISH:
            halted = valid = 1
            code.append((B_EOS, 0))
        elif action == EMIT and token == NUM:
            code.append((B_NUM, payload))
            cursor += 1
        elif action == PUSH and PLUS <= token <= LEFT:
            if operator_stack:
                stack.append(token)
            cursor += 1
        elif action == POP and top >= 2:
            code.append(((0, 5, 6, 7)[stack.pop()], 0))
        elif action == DISCARD and top == 1 and token == RIGHT:
            stack.pop()
            cursor += 1
        else:
            fault = 1
        peak = max(peak, len(stack))
        trace.append(raw | token << 7 | top << 10 | previous << 12 | cursor << 13 |
                     len(stack) << 19 | len(code) << 24 | fault << 30)
        if halted or fault:
            break
    return code, trace, peak, halted, valid, fault


def expression_packet(replay):
    code, trace, depth, halt, valid, fault = replay
    header = EXPR_HEAD.pack(len(trace), len(code), depth, halt, valid, fault)
    return header + encode_program(code) + b"".join(EXPR_STEP.pack(event) for event in trace)


def observe(source, start):
    def token(delta):
        i = start + delta
        return source[i][0] if i < len(source) else END
    first = token(0)
    if first == VAR:
        return 0, int(token(1) == EQ)
    if first == LOOP:
        return 1, (token(1) == LB) << 1
    if first == RB:
        flags = sum((token(j) == expected) << (j + 1)
                    for j, expected in enumerate((WHILE, S_LP, VAR, S_RP, SEMI), start=1))
        return 2, flags
    return {RETURN: 3, END: 4}.get(first, 5), 0


def delegate(source, cursor, child):
    """Use #0711 on an expression delimited by the next semicolon."""
    end = cursor
    while end < len(source) and source[end][0] != SEMI:
        end += 1
    raw = source[cursor:end]
    if end == len(source) or len(raw) > 31 or any(kind > S_RP or (kind == VAR and word >= 8)
                                                 for kind, word in raw):
        return None, cursor, None
    translated = [((0, 0, 1, 2, 3, 4, 5)[kind], word) for kind, word in raw]
    code, trace, _, halt, valid, fault = expression(translated, child)
    if not (halt and valid and not fault and code and code[-1][0] == B_EOS):
        return None, cursor, trace
    atoms = iter((kind, word) for kind, word in raw if kind in (S_NUM, VAR))
    result = []
    for token, payload in code[:-1]:
        result.append((token, payload))
        if token == B_NUM:
            kind, word = next(atoms)
            require(word == payload, "The expression compiler changed operand order")
            if kind == VAR:
                result.append((B_LOAD, 0))
    require(next(atoms, None) is None, "The expression compiler dropped an operand")
    return result, end + 1, trace


def statement(source, decide, child, cut):
    """Run the #0712 controller and record the actual #0711 subcalls."""
    cursor = state = halted = valid = fault = peak = invoked = 0
    block, code, trace, child_trace = [], [], [], []
    for _ in range(225):
        leading, flags = observe(source, cursor)
        empty = not block
        pins = (1 << leading) | flags << 6 | empty << 13 | state << 14
        raw = decide(pins)
        action = decoded(raw)
        state = raw >> 5 & 1
        start = cursor
        tag = 65535
        if action == HALT_ERROR:
            halted = 1
        elif action == DONE and leading == 4:
            code.append((B_EOS, 0))
            halted = valid = 1
        elif (action == ASSIGN and leading == 0 and flags == 1) or (action == RETURN_EXPR and leading == 3):
            address = source[cursor][1]
            cursor += 2 if action == ASSIGN else 1
            if cut == "expression-cut":
                halted = 1
            else:
                fragment, cursor, steps = delegate(source, cursor, child)
                if steps is not None:
                    child_trace.extend(steps)
                    invoked += 1
                if fragment is None:
                    halted = 1
                else:
                    code.extend(fragment)
                    if action == ASSIGN:
                        require(address < 8, "Invalid assignment payload")
                        code.extend(((B_NUM, address), (B_SWAP, 0), (B_STORE, 0)))
                        tag = address
        elif action == OPEN and leading == 1 and flags == 2:
            code.append((B_BEGIN, 0))
            if cut != "block-cut":
                block.append(len(code))
            cursor += 2
        elif action == CLOSE and leading == 2 and flags == 124 and block:
            address = source[cursor + 3][1]
            require(address < 8, "Invalid loop condition payload")
            code.extend(((B_NUM, address), (B_LOAD, 0), (B_END, 0)))
            tag = block.pop() << 3 | address
            cursor += 6
        else:
            fault = 1
        require(len(code) < 128, "Bytecode exceeded the archived ROM width")
        peak = max(peak, len(block))
        trace.append(pins | raw << 15 | cursor << 22 | len(block) << 30 | len(code) << 38 |
                     tag << 45 | fault << 61 | halted << 62 | valid << 63)
        if halted or fault or cursor == start:
            break
    return code, trace, child_trace, peak, invoked, halted, valid, fault


def statement_packet(replay):
    code, trace, child, depth, invoked, halt, valid, fault = replay
    header = STATEMENT_HEAD.pack(len(trace), len(child), len(code), depth, invoked, valid, halt, fault)
    return (header + encode_program(code) + b"".join(STATEMENT_STEP.pack(event) for event in trace)
            + b"".join(EXPR_STEP.pack(event) for event in child))
