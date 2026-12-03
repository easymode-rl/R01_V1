from ide_trial_experiment import IDE, ROOT
PALETTE = (0, 1, -1)

def weights_from_code(code, width):
    weights = []
    for _ in range(width):
        code, slot = divmod(code, 3)
        weights.append(PALETTE[slot])
    assert code == 0
    return weights
