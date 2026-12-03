from pathlib import Path
import sys
H=Path(__file__).resolve().parent

PRE=H.parent/'binder-msg0260'

sys.path.insert(0,str(PRE))

from control260 import live
import starts260 as starts
