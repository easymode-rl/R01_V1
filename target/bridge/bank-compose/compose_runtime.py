"""Runtime paths and database guard for the generic bank mode."""
from hashlib import sha256
import json
import os
from pathlib import Path
import sys

D=Path(__file__).resolve().parent
ARCHIVE=Path(os.environ["R01_TARGET_ARCHIVE"]).resolve()
ROOT=Path(os.environ["R01_RELEASE_CORE"])
Z3=os.environ["R01_Z3"]
sys.path[:0]=[str(ARCHIVE),str(ROOT/"RBC IDE/runtime/engine/runtime"),
              str(ROOT/"R01/research/paid-action-margin/native-slot")]


def read(path):
    return json.loads(path.read_bytes())


def put(path,value,pretty=False):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2 if pretty else None,
                               separators=None if pretty else (",",":"))+"\n",encoding="utf-8")


def digest(data):
    return sha256(data).hexdigest()


def install_guard():
    def guard(event,args):
        if event=="sqlite3.connect":
            raise PermissionError("Bank composition has no database access")
        if event=="open" and isinstance(args[0],(str,bytes,os.PathLike)):
            path=os.fsdecode(args[0]).lower().split("?",1)[0]
            if path.endswith((".db",".db-wal",".db-shm",".sqlite",".sqlite3",".sqlite3-wal",".sqlite3-shm")):
                raise PermissionError("Bank composition has no database access")
    sys.addaudithook(guard)
