"""Dispatch the lifecycle modes without entering the existing caller paths."""
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import runpy
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from zipfile import ZipFile

MODES = {"--outcome-learn": "outcome", "--skill-switchboard": "switchboard"}
LEGACY = {"--online-closure", "--per-bit-recurrent", "--slice-compose", "--cascade", "--shared-dag"}
PREFIX = "bridge/lifelong/"


def main():
    flags = {v.partition("=")[0] for v in sys.argv[1:]}
    if not flags.intersection(MODES):
        return runpy.run_module("dispatch637", run_name="__main__")

    parser = argparse.ArgumentParser(allow_abbrev=False)
    group = parser.add_mutually_exclusive_group(required=True)
    for flag, mode in MODES.items():
        group.add_argument(flag, dest="mode", action="store_const", const=mode)
    parser.add_argument("--target", required=True, type=Path)
    parser.add_argument("--audit-dir", type=Path)
    opt = parser.parse_args()
    if flags.intersection(LEGACY):
        parser.error("Choose one synthesis mode.")
    if opt.audit_dir and opt.audit_dir.exists() and (
            not opt.audit_dir.is_dir() or any(opt.audit_dir.iterdir())):
        parser.error("Use an empty audit directory.")

    archive = Path(sys.argv[0]).resolve()
    environment = dict(os.environ, R01_TARGET_ARCHIVE=str(archive),
                       PYTHONDONTWRITEBYTECODE="1", R01_STUDY_0512_WIDTH="4")
    with tempfile.TemporaryDirectory(prefix="r01-lifelong-") as scratch:
        folder = Path(scratch)
        with ZipFile(archive) as bundle:
            for name in bundle.namelist():
                if not name.startswith(PREFIX):
                    continue
                relative = PurePosixPath(name.removeprefix(PREFIX))
                if relative.is_absolute() or ".." in relative.parts:
                    raise ValueError("Invalid archive member")
                output = folder.joinpath(*relative.parts)
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_bytes(bundle.read(name))
            for name in ("model", "search"):
                (folder / (name + ".py")).write_bytes(bundle.read(f"engine/tree/{name}.py"))
        from worker_group import Job
        job = Job()
        try:
            command = [sys.executable, "-B", str(folder/"lifecycle.py"), opt.mode, str(opt.target.resolve())]
            with subprocess.Popen(command, cwd=folder, env=environment, stdin=subprocess.PIPE,
                                  stdout=subprocess.DEVNULL) as p:
                try:
                    job.assign(SimpleNamespace(sentinel=p._handle))
                    p.communicate(b"go\n", timeout=150)
                finally:
                    if p.poll() is None:
                        job.cancel()
                        p.wait()
                if p.returncode:
                    raise SystemExit(p.returncode)
            result = json.loads((folder/"result.json").read_bytes())
            result["process_job"] = job.status()
            if result["process_job"]["active"]:
                raise RuntimeError("Worker drain failed")
            if opt.audit_dir:
                shutil.copytree(folder/"audit",opt.audit_dir,dirs_exist_ok=True)
            print(json.dumps(result,separators=(",",":")))
        finally:
            job.close()


if __name__ == "__main__":
    main()
