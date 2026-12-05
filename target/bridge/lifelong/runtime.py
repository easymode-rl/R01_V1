"""Copied-archive native engine bindings and mode-level disk guards."""
import os
from pathlib import Path
import sys

ARCHIVE=Path(os.environ["R01_TARGET_ARCHIVE"]).resolve()
ROOT=Path(os.environ["R01_RELEASE_CORE"])
SOLVER=Path(os.environ["R01_Z3"])
sys.path[:0]=list(map(str,(ARCHIVE,ROOT/"RBC IDE/runtime/engine/runtime",
                         ROOT/"R01/research/paid-action-margin/native-slot")))
from search import Native


def install_guard():
    def guard(event,args):
        training=os.environ.get("R01_OUTCOME_PHASE")=="training"
        if event=="sqlite3.connect":
            raise PermissionError("Databases are unavailable to the learned-skill modes")
        if event=="open" and isinstance(args[0],(str,bytes)):
            path=os.fsdecode(args[0]).replace("\\","/").lower()
            if path.endswith((".db",".sqlite",".sqlite3")) or "training.sqlite3" in path:
                raise PermissionError("Database access blocked")
            if training and ("sealed" in Path(path).name or "fixtures/" in path):
                raise PermissionError("Certification inputs are unavailable during training")
        if training and (event=="import" and args[0].split(".")[0]=="z3" or
                         event=="subprocess.Popen" and "z3" in str(args[0]).lower()):
            raise PermissionError("Z3 is unavailable during outcome training")
    sys.addaudithook(guard)
