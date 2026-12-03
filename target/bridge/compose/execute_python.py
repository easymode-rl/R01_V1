"""Source-only evaluator for the verified feed-forward clauses and recurrent register."""

def evaluate(chains, pins):
    word = 0
    for bit, chain in enumerate(chains):
        value = 0
        for operator, weights in chain:
            if len(weights) != 10 or weights[8] != 0:
                raise ValueError("Expected an eight-input clause with zero self-feedback")
            total = sum(weight * pin for weight, pin in zip(weights[:8], pins, strict=True))
            clause = int(total > weights[9])
            value = clause if operator < 0 else (operator >> (value + 2 * clause)) & 1
        word |= value << bit
    return word

def execute(width, gate, slice_chains, programs):
    if width not in (8, 16, 32):
        raise ValueError("Expected an 8-, 16- or 32-bit register")
    traces = []
    for commands in programs:
        if not commands or any(type(c) != int or not 0 <= c <= 7 for c in commands):
            raise ValueError("Expected nonempty opcode/reset programs")
        register = 0
        words = []
        for command in commands:
            opcode = [(command >> 1) & 1, command & 1]
            link = evaluate(gate, opcode + [0] * 6)
            next_register = 0
            for offset in range(0, width, 4):
                old = [(register >> (offset + k)) & 1 for k in range(4)]
                output = evaluate(slice_chains, opcode + [command >> 2, link] + old)
                link = output & 1
                next_register |= (output >> 1) << offset
            register = next_register
            words.append((register << 1) | link)
        traces.append(words)
    return traces
