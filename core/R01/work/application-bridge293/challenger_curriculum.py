def behavior(reference):
    """Minimize reachable states by *future* outputs, ignoring past outputs."""
    rows = reference['weights']
    inputs = reference['input_weights'][0]
    start = (0,) * len(rows)
    states = [start]
    indices = {start: 0}
    edges = []
    for state in states:
        totals = [sum(w for w, bit in zip(row, state) if bit) for row in rows]
        pair = []
        for stimulus in (0, 1):
            after = tuple(int(total + stimulus*w > 0) for total, w in zip(totals, inputs))
            if after not in indices:
                indices[after] = len(states)
                states.append(after)
            pair.append((after[-1], indices[after]))
        edges.append(pair)
    blocks = [0] * len(states)
    while True:
        keys = {}
        refined = [keys.setdefault(tuple((out, blocks[dest]) for out, dest in pair), len(keys))
                   for pair in edges]
        if refined == blocks:
            # Reachable states were enumerated breadth-first in input order.
            # Block numbers therefore follow their shortest access words.
            return tuple(keys)
        blocks = refined
