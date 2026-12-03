"""Portable entry point for the released R01 target engine."""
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

def main():
    if not (ROOT / "target/engine/cascade/engine.dll").is_file():
        args = sys.argv[1:]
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
        return engine(sys.argv[1:], base, solver).returncode

if __name__ == "__main__":
    raise SystemExit(main())



