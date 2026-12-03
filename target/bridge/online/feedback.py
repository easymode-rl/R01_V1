import online_guard
"""Streaming black-box feedback. The plant consumes the candidate's action at every tick."""
from pathlib import Path
import sys,json
D=Path(__file__).resolve().parent
sys.path[:0]=[str(D/'lib')]
from cell import predict
from panel import plant,policy
name=sys.argv[1]
for episode,packet in zip(json.loads((D/name/'stream.json').read_bytes()),sys.stdin):
 chains=json.loads(packet);state=0;word=[];labels=[];actions=[]
 for sensor in episode:
  x=sensor|(state<<4);word.append(x)
  action=sum(predict(ch,word)<<c for c,ch in enumerate(chains))
  labels.append(policy(name,sensor,state));actions.append(action)
  state=plant(name,sensor,state,action)
 print(json.dumps(dict(w=word,labels=labels,actions=actions),separators=(',',':')),flush=True)