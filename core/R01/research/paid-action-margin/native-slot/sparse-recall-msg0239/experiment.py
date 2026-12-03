import json, sys
from pathlib import Path
H=Path(__file__).resolve().parent

B=H.parent

sys.path.insert(0,str(B/'coarse-routing-msg0060'))

from routes60 import Tree, Variant, WORDS
from benchmark import old
def encode(o):return json.dumps(o,sort_keys=True,separators=(',',':')).encode()
