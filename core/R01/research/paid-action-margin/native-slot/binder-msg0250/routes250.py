from pathlib import Path
import sys, runpy
H=Path(__file__).resolve().parent

B=H.parent

P=B/'binder-msg0248'

sys.path.insert(0,str(P))

v=runpy.run_path(str(P/'replay248.py'))

r=v['r']

old=v['old']

Router=v['Router']

Cues=v['Cues']

exp=v['exp']

encode=v['encode']
