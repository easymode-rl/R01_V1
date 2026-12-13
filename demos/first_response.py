"""Replay ten physical menus from R01 research receipt #3782."""
from .cells import Circuit, DATA, checked_json, require


DIRECTORY = DATA / "first_response"
HASHES = {
    "A31": "f884727307bf406b0fb954ff5594cf6772397f50434ae35c8e780a0afc8ca2d4",
    "A35": "81abbe35f55657aa6dccc4a90f8eeaa8917124236f9fc8e5d157c4d265f7591f",
}
TRACES = "fce022684fa4fc4c0166fd89ea0d7256d3c66fa8d609065ed10324bef5b7a6ef"


def introduction(case):
    left, right = case["options"]
    return 1024 | ((right[0] & 1) << 9) | ((left[0] & 1) << 8) | (case["goal"] << 3)


def replay(net, case):
    """Run from reset. Only the circuit can select an option and commit a slot."""
    state = net.step(0, introduction(case))
    states = [state]
    require(state & 64 and not state & 1, "Expected a single request at reset")
    address = (state >> 7) & 1
    symbols = case["options"][address]
    left, right = case["replies"][address]
    samples = {tick: index for index, tick in enumerate(case["ticks"])}
    for tick in range(case["opening"] + 1):
        frame = case["goal"] << 3
        if tick == case["opening"]:
            frame |= 16
        elif tick in samples:
            # Marks are indexed by sample. A blank consumes a tick but no sample.
            index = samples[tick]
            frame |= (symbols[index] << 6) | 32 | left[index] | (right[index] << 1)
            if index in case["marks"]:
                frame |= 4
        state = net.step(state, frame)
        states.append(state)
        if state & 64:
            return address, "repeated request", states
        if state & 1:
            require(tick == case["opening"], "Early commitment")
            return address, (state >> 1) & 1, states
    raise RuntimeError("No commitment by the deadline")


def run():
    cases = checked_json(DIRECTORY, "traces.json", TRACES)
    require(len(cases) == 10 and len({introduction(c) for c in cases[:8]}) == 8,
            "Incomplete introduction coverage")
    for label, digest in HASHES.items():
        doc = checked_json(DIRECTORY, label + ".json", digest)
        weights = [weight for row in doc["graph"] for weight in row]
        net = Circuit(weights, inputs=11, cells=8)
        for i, case in enumerate(cases):
            address, action, states = replay(net, case)
            name = case["name"]
            require(states == case["native_states"][label], f"{label} {name}: native trace mismatch")
            # The reference is computed only after the actor has stopped.
            index = case["marks"][-1]
            answers = [slot[index] for slot in case["replies"][address]]
            require(answers[0] != answers[1], "Ambiguous marked observation")
            expected = answers.index(case["goal"])
            if i < 8:
                require(action == expected, f"{label} {name}: wrong control answer")
            else:
                print(f"{label} {name}: probe {address}, states {states}, "
                      f"required {expected}, observed {action}")
                if label == "A31":
                    require(action == ("repeated request" if name == "leading_blank" else 1),
                            "Expected the archived failure")
                else:
                    require(action == expected, "Expected the archived correct response")
    print("All 20 native state traces matched, including both A31 failures.")
