"""Replay both frozen compiler panels, their causal cuts, and the proof chain."""
from collections import Counter
from hashlib import sha256
from json import loads

import z3
from z3.z3core import Z3_eval_smtlib2_string

from . import stack_cpu
from .cells import DATA, require
from .compiler_stack_runtime import circuit, expression, expression_packet, statement, statement_packet
from .stack_cpu_runtime import OUTCOME, execute

HERE = DATA / "compiler_stack"
TITLES = {"expr": "Infix", "statement": "Structured"}
CUTS = {"expr": {"op-stack-cut", "cpu-cut"}, "statement": {"block-cut", "expression-cut", "cpu-cut"}}


def verified(root, file, digest):
    raw = (root / file).read_bytes()
    require(sha256(raw).hexdigest() == digest, f"Hash mismatch for {file}")
    return raw


def layers(manifest):
    docs = {name: loads(verified(HERE, spec["weights"], spec["weights_sha256"]))
            for name, spec in manifest["suites"].items()}
    cpu_manifest = loads(verified(stack_cpu.HERE, "manifest.json", manifest["cpu_manifest_sha256"]))
    cpu_hash = cpu_manifest["files"]["controller.json"]
    require(docs["statement"]["frozen"]["expr.json"] == manifest["suites"]["expr"]["weights_sha256"]
            and docs["statement"]["frozen"]["cpu.json"] == docs["expr"]["provenance"]["cpu.json"] == cpu_hash,
            "The statement, expression, and CPU lineage hashes disagree")
    for name, digest in cpu_manifest["organs"].items():
        require(docs["expr"]["provenance"][name] == docs["statement"]["frozen"]["frozen/isolated-organs/" + name]
                == digest, f"The math lineage hashes disagree for {name}")
    cpu, organs = stack_cpu.load_cpu(cpu_manifest)
    return circuit(docs["expr"], True), circuit(docs["statement"], False), cpu, organs, cpu_manifest


def load_panel(spec, families):
    rows = []
    by_family = {name: Counter() for name in spec["families"]}
    stamps = bytearray()
    for line in verified(HERE, spec["panel"], spec["panel_sha256"]).decode("ascii").splitlines():
        group, answer, native, program = line.split()
        require(len(program) % 5 == 0 and len(native) == 64, "Malformed sealed record")
        family = families[int(group)]
        want = None if answer == "-" else int(answer, 16)
        trace = bytes.fromhex(native)
        source = [(int(program[i], 16), int(program[i + 1:i + 5], 16))
                  for i in range(0, len(program), 5)]
        rows.append((want, trace, source))
        by_family[family]["malformed" if want is None else "valid"] += 1
        stamps.extend(trace)
    require(len(rows) == spec["panel_cases"] == 4096 and by_family == spec["families"],
            "Sealed panel count or family balance changed")
    require(sha256(stamps).hexdigest() == spec["replays"]["full"]["trace_sha256"],
            "Sealed per-program digests disagree with the native aggregate")
    return rows


def pipeline(kind, source, models, variant):
    infix, structured, core, math, _ = models
    if kind == "expr":
        compiled = expression(source, infix, operator_stack=variant != "op-stack-cut")
        code, _, _, halted, valid, fault = compiled
        first = expression_packet(compiled)
    else:
        compiled = statement(source, structured, infix, variant)
        code, _, _, _, _, halted, valid, fault = compiled
        first = statement_packet(compiled)
    complete = halted and valid and not fault
    cpu, tail = (execute(code, core, math) if complete and variant != "cpu-cut" else
                 (dict(halted=False, valid=False, fault=False, value=0, ticks=0), bytes(OUTCOME.size)))
    return halted, valid, fault, first, tail, cpu


def replay(kind, entries, models, variant):
    trace = sha256()
    compiler_trace = sha256()
    valid = malformed = cpu_ticks = 0
    for i, (want, native, source) in enumerate(entries):
        halt, accepted, fault, stage, downstream, cpu = pipeline(kind, source, models, variant)
        stamp = sha256(stage + downstream).digest()
        if variant == "full":
            require(stamp == native, f"{kind} program {i} differs from its archived bytecode or native trace")
            require(want is not None or cpu["ticks"] == 0, "Malformed input reached the CPU")
        trace.update(stamp)
        compiler_trace.update(sha256(stage).digest())
        cpu_ticks += cpu["ticks"]
        if want is None:
            malformed += bool(halt and not accepted and not fault)
        else:
            valid += bool(halt and accepted and not fault and cpu["halted"] and not cpu["fault"]
                          and cpu["valid"] and cpu["value"] == want)
    return dict(trace_sha256=trace.hexdigest(), assembly_sha256=compiler_trace.hexdigest(),
                counts=dict(exact=valid + malformed, valid=valid, malformed=malformed, cpu_ticks=cpu_ticks))


def prove(name, spec):
    script = verified(HERE, spec["path"], spec["sha256"]).decode("utf-8")
    context = z3.Context()
    actual = Z3_eval_smtlib2_string(context.ref(), "(set-option :timeout 30000)\n" + script).split()
    require(actual == [spec["status"]], f"{name} gave unexpected Z3 results")


def run():
    manifest = loads((HERE / "manifest.json").read_bytes())
    require(manifest["format"] == "r01.compiler-stack-demo.v1", "Unknown compiler-stack fixture format")
    ready = layers(manifest)
    cases = {name: load_panel(spec, manifest["typed_families"])
             for name, spec in manifest["suites"].items()}
    for name, spec in manifest["suites"].items():
        require(set(spec["replays"]) == {"full", *CUTS[name]}
                and {p for p, check in spec["proofs"].items() if check["status"] == "sat"} == CUTS[name],
                f"Incomplete {name} proof or replay fixtures")
        for variant, expected in spec["replays"].items():
            result = replay(name, cases[name], ready, variant)
            require(result == expected, f"{name} {variant} differs from the archived experiment")
            if variant == "full":
                require(result["counts"]["valid"] == result["counts"]["malformed"] == 2048,
                        f"Incomplete {name} end-to-end replay")
                print(f"{TITLES[name]} panel: 4,096/4,096 results and native trace hashes match")
            else:
                require(result["counts"]["valid"] == 0, f"{name} {variant} solved a valid sealed input")
        for n, check in spec["proofs"].items():
            prove(spec["receipt"] + " " + n, check)
        print(f"{TITLES[name]} unbounded-depth modeled step: UNSAT · {len(CUTS[name])} causal cuts: SAT")
    cpu_checks = stack_cpu.prove(ready[-1])
    print(f"Frozen CPU and arithmetic: {cpu_checks} archived Z3 checks match, including six SAT cuts")
    reloaded = layers(manifest)
    for name, spec in manifest["suites"].items():
        require(replay(name, cases[name], reloaded, "full") == spec["replays"]["full"],
                f"Fresh JSON reload changed the {name} pipeline")
    print("Fresh JSON reload matches all 8,192 sealed programs across the four frozen layers")
