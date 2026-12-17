"""Run a source-only demonstration with archived R01 circuits."""
import argparse
import importlib
from time import perf_counter

DEMOS = {
    "alu": "32-bit core assembled from one 4-bit slice",
    "switchboard": "64-skill lifelong switchboard",
    "memory": "Outcome-trained recurrent memory",
    "ladder": "Four-level compounding ladder",
    "wiring": "Serial and parallel bank self-wiring",
    "math_suite": "Arithmetic, geometry, and signed PID",
    "vulcan": "Real-estate form consistency checks",
    "program_switchboard": "Sixteen-program on-demand switchboard",
    "stacks": "External binary stack and two-stack memory",
    "stack_cpu": "Evolved stored-program stack CPU",
    "compiler_stack": "Four-layer evolved compiler-to-CPU stack",
    "skill_library": "Autonomous self-wiring and lifelong skill growth",
    "first_response": "Eight-cell controllers under two different response timings",
    "reporter": "Which reporter should R01 trust after a delayed check?",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("demo", nargs="?", default="alu", choices=[*DEMOS, "all"])
    args = parser.parse_args()
    try:
        import z3
    except ImportError:
        parser.exit(1, "Install the verifier with python -m pip install -r requirements.txt\n")
    if not hasattr(z3, "Solver"):
        parser.exit(1, "This demo needs the z3-solver package from PyPI.\n")
    for name in (DEMOS if args.demo == "all" else [args.demo]):
        print(f"\n{DEMOS[name]} (Z3 {z3.get_version_string()})", flush=True)
        started = perf_counter()
        importlib.import_module(f"demos.{name}").run()
        print(f"PASS {name} in {perf_counter() - started:.3f} s", flush=True)


if __name__ == "__main__":
    main()
