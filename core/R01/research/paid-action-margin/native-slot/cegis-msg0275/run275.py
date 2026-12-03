import sys
from pathlib import Path
OUT = Path(__file__).resolve().parent

OLD = OUT.parent / 'cegis-msg0274'

sys.path.insert(0, str(OLD))

from panel274 import digest, live, prev
