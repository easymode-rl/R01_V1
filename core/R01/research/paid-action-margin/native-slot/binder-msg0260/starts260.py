import sys
from pathlib import Path
H=Path(__file__).resolve().parent

B=H.parent

sys.path.insert(0,str(B/'binder-msg0252'))

import runner252 as p
