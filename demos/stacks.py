"""Replay six stack controllers and rerun their inductive Z3 checks."""
from hashlib import sha256
from json import loads

import z3

from . import stack_dual_proof, stack_marker_proof, stack_single_proof
from .cells import DATA, read, require
from .stack_runtime import dual_step, load_weights, run_dual, run_single, single_step

DIRECTORY = DATA / 'stacks'
PORTS = {'intact': 3, 'cut-A': 2, 'cut-B': 1, 'stack-cut': 0}


def check(raw, stamp, expected, label):
    require(sha256(raw).hexdigest() == stamp, f'{label} differs from the archived proof')
    solver = z3.Solver()
    solver.set(timeout=20_000)
    solver.from_string(raw.decode('utf-8'))
    actual = str(solver.check())
    require(actual == expected, f'{label} expected {expected}, got {actual}')
    return actual.upper()


def board(spec, frozen):
    weights = load_weights(frozen, spec['dual'])
    if spec['dual']:
        table = [dual_step(weights, pins, spec['task']) for pins in range(512)]
    else:
        table = [single_step(weights, pins) for pins in range(64)]
    return weights, table


def replay(spec, words, table, active):
    execute = run_dual if spec['dual'] else run_single
    trace = sha256()
    wins = 0
    for word in words:
        correct, packed = execute(table, spec['task'], active, word)
        trace.update(packed)
        if len(word) >= spec['min_unseen']:
            wins += correct
    return wins, trace.hexdigest()


def miter(spec, weights, variant, detail):
    active = PORTS[variant]
    task = spec['task']
    if not spec['dual']:
        return stack_single_proof.miter(task, weights, bool(active), detail['encoding'], detail['marker'])[0]
    if task == 2:
        return stack_marker_proof.count_miter(weights, active)[0]
    return stack_dual_proof.miter(task, weights, active, detail['encoding'])[0]


def verified_inputs(spec):
    circuit = DIRECTORY / spec['circuit']
    data = (DIRECTORY / spec['panel']).read_bytes()
    require(sha256(data).hexdigest() == spec['panel_sha256'], f"Panel hash mismatch for {spec['panel']}")
    words = [[spec['alphabet'].index(symbol) for symbol in line] for line in data.decode('ascii').splitlines()]
    require(len(words) == spec['total_cases'] and max(map(len, words)) == 64,
            'Unexpected panel size or maximum length')
    require(sum(len(w) >= spec['min_unseen'] for w in words) == spec['unseen_cases'], 'Unseen panel size differs')

    def load():
        raw = circuit.read_bytes()
        require(sha256(raw).hexdigest() == spec['circuit_sha256'], f'Circuit hash mismatch for {circuit.name}')
        return loads(raw)

    return load, words


def run():
    manifest = read(DIRECTORY / 'manifest.json')
    require(manifest['format'] == 'r01.stack-demo.v1', 'Unknown stack demo fixture format')
    lemmas = {
        'single': stack_single_proof.depth_script(None),
        'single-marker': stack_single_proof.depth_script(0),
        'dual': stack_dual_proof.depth_script(),
        'dual-marker': stack_marker_proof.marker_depth_script(),
    }
    for name, raw in lemmas.items():
        check(raw, manifest[name], 'unsat', name + ' arbitrary-depth lemma')
    for name, spec in manifest['tasks'].items():
        load, words = verified_inputs(spec)
        weights, table = board(spec, load())
        report = []
        for variant, detail in spec['variants'].items():
            ports = PORTS[variant]
            outcomes = replay(spec, words, table, ports)
            require(outcomes == (detail['exact'], detail['trace_sha256']), f'{name} {variant} native trace mismatch')
            new_weights, new_table = board(spec, load())
            require(new_weights == weights and replay(spec, words, new_table, ports) == outcomes,
                    f'{name} {variant} changed after fresh JSON reload')
            status = check(miter(spec, weights, variant, detail), detail['miter_sha256'], detail['status'],
                           f'{name} {variant} transition contract')
            total = spec['unseen_cases']
            require((outcomes[0] == total) == (variant == 'intact'), f'{name} invalid ablation result')
            report.append(f'{variant} {outcomes[0]:,}/{total:,} {status}')
        print(f'{name} · ' + ' · '.join(report) + ' · native trace and JSON reload match')
