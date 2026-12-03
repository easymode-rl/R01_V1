from pathlib import Path
import json, sys
D=Path(__file__).resolve().parent

S=D.parent

H=S/'cegis-msg0300'

sys.path.insert(0,str(H))

import trial300 as x
from trial300 import t, scoring, live, digest
def read(p):return json.loads(p.read_bytes())
