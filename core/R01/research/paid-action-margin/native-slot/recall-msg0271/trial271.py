from hashlib import sha256
from pathlib import Path
import json
import sys
H=Path(__file__).resolve().parent

S=H.parent

sys.path.insert(0,str(S/'recall-msg0264'))

import test264 as previous
from test264 import live, exp, column
def dump(obj):
    return json.dumps(obj,separators=(',',':'),sort_keys=True).encode()

def digest(obj):
    return sha256(dump(obj)).hexdigest()
