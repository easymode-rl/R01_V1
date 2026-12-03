import ctypes as ct, json, hashlib,subprocess
from pathlib import Path
from functools import lru_cache
from ctypes import c_int as I,c_uint8 as U,c_uint64 as Q
from cell import trans,grade,Native,gates
from model import transitions
P=Path(__file__).resolve().parent
class Node(ct.Structure):
 _fields_=[(x,I) for x in ('m','off','mask','tap','shift','a','b','op')]+[('tab',U*512)]
vm=ct.CDLL(str(P/'vm.dll'));vm.step.argtypes=[ct.POINTER(Node),I,Q,I,ct.POINTER(Q),ct.POINTER(I)]
@lru_cache(1)
def bank():return json.loads((P/'blind.json').read_bytes())
def instructions(chain):
 nodes=[]
 def add(**kw):
  nodes.append(kw);return len(nodes)-1
 def gate(op,a,b):return add(op=op,a=a,b=b)
 def cascade(ch,prev=None):
  for op,key in ch:
   i=add(key=key,pair=-1);prev=i if op<0 else gate(op,prev,i)
  return prev
 if len(chain[0][1])==2:
  idx,inv=chain[0][1];d=bank()[idx]
  if 'chain' in d:b=cascade(d['chain'])
  else:
   v=[add(key=k,pair=j) for j,k in enumerate(d['keys'])]
   for j,op in enumerate(d['ops']):v.append(gate(op,v[2*j],v[2*j+1]))
   b=v[-1]
  if inv:b=gate(7,b,b)
  cascade(chain[1:],b)
 else:cascade(chain)
 return nodes
def compile_net(chain):
 nodes=instructions(chain);out=(Node*len(nodes))();off=0
 for p,d in zip(out,nodes):
  if 'op' in d:p.op=d['op'];p.a=d['a'];p.b=d['b'];continue
  key=tuple(d['key']);pair=d['pair']
  if pair<0:m,n,t=8,1,trans(key);shift=0
  else:m,n,t=2,len(key),transitions(key,2);shift=pair*2
  p.m=m;p.off=off;p.mask=(1<<n)-1;p.tap=n-1;p.shift=shift;p.tab[:len(t)]=t;off+=n
 assert off<=64
 return out
@lru_cache(32)
def donor_vm(i,b):return compile_net([[-1,[i,b]]])
@lru_cache(150000)
def donor_word(i,b,w):
 nodes=donor_vm(i,b);q=Q(0)
 for x in w:y=vm.step(nodes,len(nodes),q,x,ct.byref(q),None)
 return y
def screen(ctl,w,y):
 ops=gates(ctl.lib);assert ops[7][2]==[1,1,1,0]
 best=-1;win=None;votes=[]
 for i in range(len(bank())):
  vals=[donor_word(i,0,tuple(word)) for word in w]
  for b in (0,1):
   score=sum((v^b)==t for v,t in zip(vals,y));take=ctl.higher(score+1,best+1)
   votes.append([i,b,score,best,take])
   if take:best,win=score,[-1,[i,b]]
 return win,best,votes
def proof_bridge(chain,truth,c,folder):
 from cell import Z3
 nodes=compile_net(chain);ce=(U*65536)();depth=I();possible=(U*256)();labels=[v>>c&1 for v in truth]
 verdict=vm.witness(nodes,len(nodes),(U*256)(*labels),ce,ct.byref(depth),possible)
 if verdict<0:return dict(verdict='unknown')
 w=list(ce[:depth.value])[::-1]
 assert bool(w)==bool(verdict)
 # Solver receives the reachable input/output relation, independently checked again on finalists.
 values=[i for i in range(256) if possible[i] & 1<<(1-labels[i])]
 if w:assert w[-1] in values
 cond='(or '+' '.join(f'(= x #x{i:02x})' for i in values)+')' if values else 'false'
 script='(set-logic QF_BV)\n(declare-const x (_ BitVec 8))\n(assert '+cond+')\n(check-sat)\n'
 raw=script.encode();h=hashlib.sha256(raw).hexdigest()
 ans=subprocess.run([str(Z3),'-in'],input=raw,capture_output=True,check=True).stdout.decode().strip()
 assert ans==('sat' if w else 'unsat');folder.mkdir(parents=True,exist_ok=True);(folder/(h+'.smt2')).write_bytes(raw)
 return dict(verdict=ans,w=w,sha256=h,label=labels[w[-1]] if w else None)
