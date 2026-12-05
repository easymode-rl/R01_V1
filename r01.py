"""Portable entry point for the released R01 target engine."""
import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parent

def find_z3():
    command = shutil.which("z3")
    if command:
        return command
    try:
        package = importlib.metadata.distribution("z3-solver")
    except importlib.metadata.PackageNotFoundError:
        return None
    for name in package.files or ():
        if name.name.lower() in ("z3", "z3.exe"):
            path = Path(package.locate_file(name)).resolve()
            if path.is_file():
                return str(path)
    return None

def engine(args, directory, solver, capture=False):
    archive = directory / "target.pyz"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted((ROOT / "target").rglob("*")):
            if path.is_file() and path.name != "mounts.json" and "__pycache__" not in path.parts:
                bundle.write(path, path.relative_to(ROOT / "target"))
        mounts = json.loads((ROOT / "target/mounts.json").read_bytes())
        for name, source in mounts.items():
            artifact = ROOT / "target" / source
            if artifact.is_file() or artifact.suffix != ".dll":
                bundle.write(artifact, name)
        for path in (ROOT / "bank").iterdir():
            bundle.write(path, "bridge/bank/" + path.name)
    shutil.copyfile(ROOT / "core/R01/work/application-bridge293/r01_goal_synthesis.py",
                    directory / "r01_goal_synthesis.py")
    env = dict(os.environ, R01_RELEASE_CORE=str(ROOT / "core"), R01_Z3=solver,
               PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONOPTIMIZE", None)
    support = [ROOT / "core/R01/work/application-bridge293", ROOT / "core/R01/research/paid-action-margin/native-slot", ROOT / "core/RBC IDE/runtime/engine/runtime"]
    env["PYTHONPATH"] = os.pathsep.join([*(str(p) for p in support), env.get("PYTHONPATH", "")])
    return subprocess.run([sys.executable, "-B", str(archive), *args], env=env,
                          text=True, capture_output=capture)


def source_switchboard(args):
    parser = argparse.ArgumentParser(description="Verify the bundled 64-skill switchboard in Python.",
                                     allow_abbrev=False)
    parser.add_argument("--skill-switchboard", action="store_true", required=True)
    parser.add_argument("--target", required=True, type=Path)
    parser.add_argument("--audit-dir", type=Path)
    options = parser.parse_args(args)
    request = json.loads(options.target.read_bytes())
    if not isinstance(request, dict) or request.get("action", "run") != "run" or "bank" in request:
        parser.error("Use build_native.py for shelf training and custom-bank execution.")
    audit = options.audit_dir
    if audit and audit.exists() and (not audit.is_dir() or any(audit.iterdir())):
        parser.error("Use a new or empty audit directory.")
    try:
        from demos.switchboard import verify_board
    except ModuleNotFoundError as error:
        if error.name != "z3":
            raise
        parser.exit(1, "Install the verifier with python -m pip install z3-solver\n")
    result = json.dumps(verify_board(), separators=(",", ":"))
    if audit:
        audit.mkdir(parents=True, exist_ok=True)
        (audit / "result.json").write_text(result + "\n", encoding="utf-8")
    print(result)
    return 0



def source_bank_compose(args):
    parser = argparse.ArgumentParser(description="Prove and replay a saved bank graph in Python.",
                                     allow_abbrev=False)
    parser.add_argument("--bank-compose", action="store_true", required=True)
    parser.add_argument("--target", required=True, type=Path)
    parser.add_argument("--audit-dir", type=Path)
    parser.add_argument("--budget-seconds", type=float, default=60.0)
    parser.add_argument("--workers", type=int, choices=(8,), default=8)
    options = parser.parse_args(args)
    if not 0.25 <= options.budget_seconds <= 60.0:
        parser.error("--budget-seconds must be in [0.25, 60].")
    request = json.loads(options.target.read_bytes())
    if not isinstance(request, dict) or request.get("action", "synthesize") != "reload":
        parser.error("For bank synthesis, build a working copy with build_native.py. "
                     "For a compiler-free walkthrough, run run_demo.py wiring.")
    if set(request) - {"action", "machine", "circuit_path", "programs"}:
        parser.error("Unknown bank reload fields.")
    audit = options.audit_dir
    if audit and audit.exists() and (not audit.is_dir() or any(audit.iterdir())):
        parser.error("Use a new or empty audit directory.")
    try:
        from demos.wiring import reload_saved
    except ModuleNotFoundError as error:
        if error.name != "z3":
            raise
        parser.exit(1, "Install the verifier with python -m pip install z3-solver\n")
    circuit = options.target.parent / request["circuit_path"]
    result = reload_saved(json.loads(circuit.read_bytes()), request["machine"], request["programs"])
    encoded = json.dumps(result, separators=(",", ":"))
    if audit:
        audit.mkdir(parents=True, exist_ok=True)
        (audit / "result.json").write_text(encoded + "\n", encoding="utf-8")
        (audit / "circuit.json").write_text(json.dumps(result["artifact"], indent=2) + "\n", encoding="utf-8")
    print(encoded)
    return 0


def main():
    args = sys.argv[1:]
    lifelong = ROOT / "target/bridge/lifelong"
    if "--bank-compose" in args and not (ROOT / "target/bridge/bank-compose/bank_native.dll").is_file():
        return source_bank_compose(args)
    if "--skill-switchboard" in args and not (lifelong / "board.dll").is_file():
        return source_switchboard(args)
    if "--outcome-learn" in args and not (lifelong / "skill.dll").is_file():
        raise SystemExit("To evolve a fresh policy, build a native working copy with build_native.py. "
                         "To replay saved outcome policies without a compiler, run run_demo.py memory.")
    if not (ROOT / "target/engine/cascade/engine.dll").is_file():
        load_only = False
        if "--per-bit-recurrent" in args and "--target" in args:
            request = Path(args[args.index("--target") + 1])
            load_only = "component" in json.loads(request.read_bytes())
        if not (load_only or "--slice-compose" in args or any(a in args for a in ("--help", "-h"))):
            raise SystemExit("For native search, build a working copy with build_native.py. "
                             "For a compiler-free circuit demo, run run_demo.cmd.")
    with tempfile.TemporaryDirectory(prefix="r01-") as folder:
        base = Path(folder)
        solver = find_z3()
        if not solver:
            raise SystemExit("Install Z3 or run python -m pip install z3-solver")
        return engine(args, base, solver).returncode

if __name__ == "__main__":
    raise SystemExit(main())



