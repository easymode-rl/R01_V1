from pathlib import Path
import sys
OUT=Path(__file__).resolve().parent

sys.path.insert(0,str(OUT.parent/'cegis-msg0275'))

from run275 import live, prev, digest
