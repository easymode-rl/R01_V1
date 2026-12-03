from pathlib import Path
import json, sys, runpy
H=Path(__file__).resolve().parent

S=H.parent

sys.path.insert(0,str(S/'cegis-msg0292'))

from setup292 import scoring, live, prev
from native289 import column
def read(p):return json.loads(p.read_bytes())
