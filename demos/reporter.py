"""Check the frozen Lesson 240 reporter selectors with finite-state reachability."""
from collections import deque
from hashlib import sha256
from itertools import product
import json
from pathlib import Path


DATA = Path(__file__).resolve().parents[1] / "demo_data" / "reporter.json"
DATA_SHA256 = "54ed1c0b32769795dafd7980c124381f71ad4074cd1f7113f6dfc4f30dc87b97"
PORTS = tuple(product(range(3), repeat=3))
RESET = (0, 0, 0, 0, 0)


def step(bank, layout, state, word):
    """Replay the saved component tables. A packed entry is 2 * next_state + bit."""
    left, right, path, flip = layout
    q0, q1, latch, prev0, prev1 = state
    pins = (prev0, prev1, word >> 2)

    def component(port, q):
        record, i, j = PORTS[port]
        return bank["binary"][record][q][pins[i] + 2 * pins[j]]

    u, v = component(left, q0), component(right, q1)
    command = bank["inputs"][path][(u & 1) + 2 * (v & 1)]
    result = bank["leaf"][path][latch][command]
    next_state = (u >> 1, v >> 1, result >> 1, word & 1, (word >> 1) & 1)
    return next_state, (result & 1) ^ flip


def reference(history, initial):
    """Independent specification. Only previous reports have an audit yet."""
    choice = initial
    for previous, current in zip(history, history[1:]):
        reports = (previous & 1, (previous >> 1) & 1)
        if reports[0] != reports[1]:
            choice = reports.index(current >> 2)
    return choice


def verify(name, bank, case):
    # The specification needs the last pair and the last choice. Visit each
    # reachable (machine state, specification state) once, in native trace order.
    layout = case["layout"]
    initial = layout[3]
    queue = deque([(RESET, ())])
    seen = {(RESET, 0, initial)}
    address_bytes = bytearray()
    edges = 0
    while queue:
        state, prefix = queue.popleft()
        for word in range(8):
            history = prefix + (word,)
            after, selected = step(bank, layout, state, word)
            expected = reference(history, initial)
            if selected != expected:
                raise ValueError(f"{name} on {history}: got {selected}, expected {expected}")
            key = (after, word & 3, expected)
            if key not in seen:
                seen.add(key)
                queue.append((after, history))
            # The original native executor reset for every witness prefix.
            replay = RESET
            for frame in history:
                replay, bit = step(bank, layout, replay, frame)
                address_bytes.append(bit)
            edges += 1
    if (edges != case["edges"] or len(address_bytes) != case["ticks"]
            or sha256(address_bytes).hexdigest() != case["address_sha256"]):
        raise ValueError(f"{name}: saved native address trace mismatch")
    return edges, len(address_bytes)


def run():
    raw = DATA.read_bytes()
    if sha256(raw).hexdigest() != DATA_SHA256:
        raise ValueError("Unexpected reporter fixture")
    data = json.loads(raw)
    cases = data["cases"]
    edges = ticks = 0
    for name, case in cases.items():
        bank = data["banks"][name.split("/")[0]]
        count, length = verify(name, bank, case)
        edges += count
        ticks += length
    print(f"{len(cases)} frozen selectors, {edges:,} reachable transitions, "
          f"{ticks:,} native address bytes matched.")
    print("All input histories satisfy the reporter choice rule, including bad audits.")
    print("Following that rule does not guarantee the selected report is true.")
    print("\nArchived tests (percent correct, no training or blind rerun)")
    print(f"{'Condition':<22} {'Reports':>9} {'Disputes':>10} {'Forecasts':>11}")
    for label, row in data["counts"].items():
        dispute = row["report_disagreements"]
        accuracy = f"{100 * row['report_correct_disagreement'] / dispute:.3f}" if dispute else "n/a"
        print(f"{label:<22} {100 * row['report_correct'] / row['ticks']:9.3f} "
              f"{accuracy:>10} {100 * row['forecast_correct'] / row['ticks']:11.3f}")


if __name__ == "__main__":
    run()
