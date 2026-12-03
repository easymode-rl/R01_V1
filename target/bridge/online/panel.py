from pathlib import Path
import json
t=json.loads((Path(__file__).resolve().parent/'feedback-table.json').read_bytes())
def policy(name,e,s):return t[0][s*16+e]
def plant(name,e,s,y):return t[1][s*256+y*16+e]
