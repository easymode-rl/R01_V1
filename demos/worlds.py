"""Plant mechanics shared by the saved-policy demos."""


def disturbance(world, state):
    if world == "shield":
        if state == 0:
            return [(0, 0), (1, 1)]
        return [(2 if state == 2 else 0, (state + 1) % 4)]
    if world == "harvest":
        return [(0, 0)] + ([(1, state + 1)] if state < 3 else [])
    return [(0, 0)]


def sense(world, state, event):
    if world == "shield":
        return (event & 1) | ((state <= 1) << 1)
    if world == "harvest":
        return (event & 1) | ((state == 3) << 1)
    pos = state // 2
    return int(pos == 0) | ((pos == 4) << 1) | ((0 < pos < 4) << 2)


def transition(world, state, event, action):
    """Return the next plant state, crash, terminal win and goal increment."""
    if world == "reactor":
        if action & 1:
            return (state, True, False, 0) if state else (2, False, False, 1)
        return max(0, state - 1), False, False, 0
    if world == "shield":
        on, strike = action & 1, event >> 1
        crash = (strike and not on) or (on and state == 0)
        nxt = state if crash else state - 1 if on else min(4, state + 1)
        return nxt, bool(crash), False, 0 if crash else strike
    if world == "harvest":
        harvest, deposit = action & 1, action >> 1
        crash = harvest and (deposit or event & 1)
        nxt = state if crash else 0 if deposit else min(3, state + harvest)
        return nxt, bool(crash), False, state if deposit and not crash else 0
    pos, carrying = divmod(state, 2)
    nxt = max(0, pos - 1) if action == 1 else min(4, pos + 1) if action == 2 else pos
    delivery = nxt == 4 and bool(carrying)
    lo = (carrying or nxt == 0) and not (delivery and world == "fetch")
    return 2 * nxt + int(lo), False, delivery and world == "key", int(delivery and world == "fetch")
