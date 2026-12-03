CONTRACT_ERRORS = {'State circuit must activate one transition bank cell',
                   'State circuit must return to one active state cell'}

def transitions(circuit):
    start=(0,)*circuit.cell_count
    states=[start]
    ids={start:0}
    edges=[]
    for state in states:
        row=[]
        for bit in (0,1):
            try:
                after=tuple(circuit.step(state,[bit])) if state is not None else None
            except ValueError as error:
                if str(error) not in CONTRACT_ERRORS:
                    raise
                after=None
            if after not in ids:
                ids[after]=len(states)
                states.append(after)
            row.append(ids[after])
        edges.append(row)
    return edges,[2 if state is None else state[-1] for state in states]
