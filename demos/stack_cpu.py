"""Replay #0710 bytecode, reload the frozen CPU, and rerun its Z3 proofs."""
from collections import Counter
from hashlib import sha256
from json import loads

import z3
from z3.z3core import Z3_eval_smtlib2_string

from .cells import DATA, require
from .stack_cpu_runtime import WordMath, conductor, execute

HERE = DATA / "stack_cpu"
FAMILIES = ("recursive", "fibonacci", "array-sum", "combined")
CUTS = ("ram-cut", "data-stack-cut", "control-pc-cut", "adder-cut", "subtractor-cut", "multiplier-cut")


def verified_bytes(name, digest):
    raw = (HERE / name).read_bytes()
    require(sha256(raw).hexdigest() == digest, f"Hash mismatch for {name}")
    return raw


def verified_json(manifest, name):
    return loads(verified_bytes(name, manifest["files"][name]))


def load_cpu(manifest):
    graph = verified_json(manifest, "controller.json")
    for organ, digest in manifest["organs"].items():
        require(graph["organs"][organ]["sha256"] == digest == manifest["files"][organ],
                f"CPU provenance mismatch for {organ}")
    return conductor(graph), WordMath(verified_json(manifest, "slice-organs.json"),
                                     verified_json(manifest, "byte-multiplier.json"))


def load_panel(manifest):
    text = verified_bytes("sealed-programs.txt", manifest["files"]["sealed-programs.txt"]).decode("ascii")
    entries = []
    archived = bytearray()
    for line in text.splitlines():
        family, result, stamp, packed = line.split()
        require(len(packed) % 5 == 0 and len(stamp) == 64, "Invalid sealed program record")
        code = [(int(packed[i], 16), int(packed[i + 1:i + 5], 16))
                for i in range(0, len(packed), 5)]
        expected = None if result == "-" else int(result, 16)
        digest = bytes.fromhex(stamp)
        entries.append((FAMILIES[int(family)], expected, digest, code))
        archived.extend(digest)
    require(len(entries) == manifest["panel"]["cases"] == 4096, "Unexpected sealed program count")
    require(sha256(archived).hexdigest() == manifest["archived_trace_digest"],
            "The supplied per-program hashes do not reproduce the #0710 native digest")
    return entries


def replay(panel, cpu, math):
    matched = bytearray()
    counts = Counter()
    ticks = max_calls = 0
    for index, (family, expected, native, code) in enumerate(panel):
        result, trace = execute(code, cpu, math)
        require(result["halted"] and not result["fault"] and bool(result["valid"]) == (expected is not None)
                and (expected is None or result["value"] == expected), f"Wrong result on {family} program {index}")
        observed = sha256(trace).digest()
        require(observed == native, f"Native PC/call/RAM/stack/math trace mismatch on program {index}")
        matched.extend(observed)
        counts[family, "valid" if expected is not None else "malformed"] += 1
        ticks += result["ticks"]
        max_calls = max(max_calls, result["call_depth"])
    require(all(counts[kind, verdict] == 512 for kind in FAMILIES for verdict in ("valid", "malformed")),
            "Sealed family balance changed")
    return sha256(matched).hexdigest(), ticks, max_calls


def prove(manifest):
    names = manifest["proofs"]
    require({k for k, spec in names.items() if spec["status"] == "sat"} == set(CUTS)
            and names["whole-cpu"]["status"] == names["reset"]["status"] == "unsat",
            "Unexpected proof obligations")
    for name, spec in names.items():
        script = verified_bytes(spec["file"], spec["sha256"]).decode("utf-8")
        context = z3.Context()
        actual = Z3_eval_smtlib2_string(context.ref(), "(set-option :timeout 30000)\n" + script).split()
        require(actual == [spec["status"]] * spec["checks"], f"{name} gave unexpected Z3 results")
    return sum(spec["checks"] for spec in names.values())


def run():
    manifest = loads((HERE / "manifest.json").read_bytes())
    require(manifest["format"] == "r01.stack-cpu-demo.v1" and manifest["provenance"]["receipt"] == "0710",
            "Unknown CPU demo manifest")
    panel = load_panel(manifest)
    cpu, math = load_cpu(manifest)
    full = replay(panel, cpu, math)
    require(full == (manifest["archived_trace_digest"], manifest["panel"]["ticks"], 19),
            "CPU replay disagrees with archived aggregate results")
    print(f"4,096/4,096 sealed programs match the archived native results and all {full[1]:,} trace steps")
    print("512 valid and 512 malformed per family · recursive, Fibonacci, array sum, and combined")
    for cut, example in verified_json(manifest, "cut-witnesses.json").items():
        intact, _ = execute(example["code"], cpu, math)
        ablated, _ = execute(example["code"], cpu, math, cut=cut)
        require(intact == example["intact"] and ablated == example["cut"] and intact != ablated,
                f"Native causal witness changed for {cut}")
    checks = prove(manifest)
    print(f"Arbitrary modeled stack depths and 32-word RAM: UNSAT · six cuts: SAT · {checks} Z3 checks")
    reloaded = replay(panel, *load_cpu(manifest))
    require(reloaded == full, "Fresh JSON reload changed the CPU replay")
    print("Fresh JSON reload matches all 4,096 archived program traces")
