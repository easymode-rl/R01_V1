import runpy
from pathlib import Path
H=Path(__file__).resolve().parent

B=H.parent

P=B/'binder-msg0250'

route=runpy.run_path(str(P/'routes250.py'))

exp=route['exp']

def support(t):
    # Function labels are used for stable simplicity ties; output predictions and grades use actual U3 tap states.
    return int(any((t>>i^t>>(i^1))&1 for i in range(4)))+int(any((t>>i^t>>(i^2))&1 for i in range(4)))
