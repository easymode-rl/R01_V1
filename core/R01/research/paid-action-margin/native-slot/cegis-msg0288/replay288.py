import sys
from pathlib import Path
OUT=Path(__file__).resolve().parent

sys.path.insert(0,str(OUT.parent/'cegis-msg0276'))

from profile276 import live, prev, digest
from panel274 import column
