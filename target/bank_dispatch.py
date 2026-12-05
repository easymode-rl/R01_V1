"""Extract generic bank composition and invoke it in a guarded worker job."""
import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from zipfile import ZipFile


PREFIX="bridge/bank-compose/"
CORE=("cell.py","engine.dll","oracle.py","worker600.py")
TREE=("model.py","search.py","composition.py","logic.py")
LAYOUT="external LSB first at pins 0..3, previous register at pins 4..7"


def unpack(archive,folder):
    with ZipFile(archive) as bundle:
        for member in bundle.namelist():
            if member.startswith(PREFIX):
                name=member.removeprefix(PREFIX)
                if name!=Path(name).name or not name or name in (".",".."):
                    raise ValueError("Invalid mode archive entry")
                (folder/name).write_bytes(bundle.read(member))
        library=folder/"lib"
        library.mkdir()
        for prefix,names in (("engine/cascade/",CORE),("engine/tree/",TREE)):
            for name in names:
                (library/name).write_bytes(bundle.read(prefix+name))
        shutil.move(folder/"screen_worker.py",library/"screen_worker.py")
        bank=folder/"bank"
        bank.mkdir()
        accepted={}
        manifest=json.loads(bundle.read("bridge/bank/manifest.json"))
        for name,h in sorted(manifest.items()):
            raw=bundle.read("bridge/bank/"+name+".json")
            if sha256(raw).hexdigest()!=h:
                raise ValueError("Bank SHA-256 mismatch")
            entry=json.loads(raw)
            if (entry.get("format")!=1 or entry.get("pin_layout")!=LAYOUT
                    or len(entry.get("feedback_bits",[]))!=4
                    or any(k[2] or k[3] or k[8] for ch in entry["chains"] for _,k in ch)):
                continue
            (bank/(h+".json")).write_bytes(raw)
            accepted[h]={"name":name,"proofs":entry["proofs"],"provenance":entry["provenance"]}
        if not accepted:
            raise ValueError("No compatible two-port bank components")
        (bank/"manifest.json").write_text(json.dumps(accepted),encoding="utf-8")


def main():
    parser=argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--bank-compose",action="store_true",required=True)
    parser.add_argument("--target",type=Path,required=True)
    parser.add_argument("--audit-dir",type=Path)
    parser.add_argument("--budget-seconds",type=float,default=60.0)
    parser.add_argument("--workers",type=int,choices=(8,),default=8)
    opt=parser.parse_args()
    if not math.isfinite(opt.budget_seconds) or not .25<=opt.budget_seconds<=60:
        parser.error("--budget-seconds must be in [0.25, 60]")
    if opt.audit_dir and opt.audit_dir.exists() and (
            not opt.audit_dir.is_dir() or any(opt.audit_dir.iterdir())):
        parser.error("Use an empty audit directory.")
    archive=Path(sys.argv[0]).resolve()
    from worker_group import Job
    env=dict(os.environ,R01_TARGET_ARCHIVE=str(archive),PYTHONDONTWRITEBYTECODE="1")
    with tempfile.TemporaryDirectory(prefix="r01-bank-compose-") as temp:
        folder=Path(temp)
        unpack(archive,folder)
        job=Job()
        try:
            cmd=[sys.executable,"-B",str(folder/"bank_runner.py"),str(opt.target.resolve()),
                 str(opt.budget_seconds)]
            with subprocess.Popen(cmd,cwd=folder,env=env,stdin=subprocess.PIPE,stdout=subprocess.DEVNULL) as p:
                try:
                    job.assign(SimpleNamespace(sentinel=p._handle))
                    p.communicate(b"go\n",timeout=opt.budget_seconds+8)
                finally:
                    if p.poll() is None:
                        job.cancel()
                        p.wait()
                if p.returncode:
                    raise SystemExit(p.returncode)
            result=json.loads((folder/"result.json").read_bytes())
            result["process_job"]=job.status()
            if result["process_job"]["active"]:
                raise RuntimeError("Bank workers failed to drain")
            if opt.audit_dir:
                shutil.copytree(folder/"audit",opt.audit_dir,dirs_exist_ok=True)
            print(json.dumps(result,separators=(",",":")))
        finally:
            job.close()
