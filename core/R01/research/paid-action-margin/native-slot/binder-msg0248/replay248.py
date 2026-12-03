import runpy
from pathlib import Path
H=Path(__file__).resolve().parent

B=H.parent

P=B/'binder-msg0246'

r=runpy.run_path(str(P/'run246.py'))

old=r['old']

exp=r['exp']

encode=r['encode']

from masked import Router, Cues
