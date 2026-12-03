from pathlib import Path
import runpy, sys
H=Path(__file__).resolve().parent

B=H.parent

P=B/'sparse-recall-msg0239'

K=B/'binder-msg0245'

sys.path.insert(0,str(P))

exp=runpy.run_path(str(P/'experiment.py'))

binder=runpy.run_path(str(K/'bind.py'))

old=exp['old']

encode=binder['encode']
