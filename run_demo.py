"""Verify the component bank, the 32-bit ALU, and a deliberately broken carry wire."""
import json

from pathlib import Path
import tempfile
from time import perf_counter

from r01 import ROOT, engine, find_z3

def require(test, message):
    if not test:
        raise RuntimeError(message)

def expected(program):
    register = 0
    result = []
    mask = (1 << 32) - 1
    for command in program:
        if command & 4:
            raw = 0
        else:
            raw = (register, register + 1, register - 1, register << 1)[command & 3]
        register = raw & mask
        result.append((register << 1) | int(raw < 0 or raw > mask))
    return result

def run():
    started = perf_counter()
    with tempfile.TemporaryDirectory(prefix="r01-demo-") as tmp:
        folder = Path(tmp)
        solver = find_z3()
        if solver is None:
            raise SystemExit("Install the solver first: python -m pip install z3-solver")
        require(Path(solver).is_file(), "Z3 executable missing")
        work = folder / "engine"
        work.mkdir()

        # Run the same target entry point used by the command launcher.
        def call(request, mode):
            target = folder / "request.json"
            target.write_text(json.dumps(request), encoding="utf-8")
            result = engine(["--target", str(target), mode], work, solver, capture=True)
            if result.returncode:
                raise RuntimeError(result.stderr.strip() or "Target engine failed")
            return json.loads(result.stdout)

        for name in sorted(json.loads((ROOT / "bank/manifest.json").read_bytes())):
            verified = call({"component": name}, "--per-bit-recurrent")
            require(verified["status"] == "certified_component", name + " failed verification")
            print(f"  {name}: circuit hash, reachable transitions and archived Z3 checks passed", flush=True)

        request = json.loads((ROOT / "examples/alu32.json").read_bytes())
        core = call(request, "--slice-compose")
        require(core["training_runs"] == 0 and core["exposed_state_pins"] == 0, "Unexpected core interface")
        for test, want in (("flag", "unsat"), ("word", "unsat"),
                           ("disconnected_flag", "sat"), ("disconnected_word", "sat")):
            got = core["proof"][test]["verdict"]
            require(got == want, test + " returned " + got)
            print(f"  32-bit {test}: {got.upper()}", flush=True)
        words = [expected(w) for w in request["programs"]]
        backend = core["execution_backend"]
        require(words == core[backend + "_words"], "Circuit output differs from the reference")
        count = sum(map(len, words))
        print(f"PASS: {count}/{count} {backend} ticks; zero retraining; {perf_counter()-started:.2f} seconds.")

if __name__ == "__main__":
    run()


