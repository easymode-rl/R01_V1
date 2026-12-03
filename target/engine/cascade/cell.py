from pathlib import Path
import os,sys,json,ctypes as ct,subprocess,hashlib,time
from functools import lru_cache
D=Path(__file__).resolve().parent
from search import Native,draw_key,move,doc,native_init,body
from composition import gates
U=ct.c_uint8;I=ct.c_int;DLL=ct.CDLL(str(D/'engine.dll'))
ROOT=Path(__import__('os').environ['R01_RELEASE_CORE']);Z3=__import__('os').environ['R01_Z3']
BOUND=int(os.environ['R01_CASCADE_W']);K=int(os.environ['R01_CASCADE_K'])
STEPS=(-1,1) if BOUND<=2 else (-1,1,-2,2,-4,4)
SLOTS=10*len(STEPS)
read=lambda p:json.loads(p.read_bytes())
def dump(p,v):p.write_text(json.dumps(v,separators=(',',':')),encoding='utf8')
def hashfile(p):return hashlib.sha256(p.read_bytes()).hexdigest()
@lru_cache(4096)
def trans(key):
 out=(U*512)();DLL.transition((I*10)(*key),out);return bytes(out)
def predict(chain,word):
 b=0
 for op,key in chain:
  mat=trans(tuple(key));s=0
  for x in word:s=mat[256*s+x]
  v=s;b=v if op<0 else op>>(b+2*v)&1
 return b
def grade(chain,words,labels):
 return sum(predict(chain,w)==v for w,v in zip(words,labels))
def draw_cell(draw):
    # Nine independent five-level weights, followed by a near-origin starting threshold.
    seed=draw()%5**9;weights=[]
    for j in range(9):
        seed,v=divmod(seed,5);weights.append(min(BOUND,max(-BOUND,v-2)))
    return tuple(weights+[draw()%9-4])
def edit(key,slot):
    j,d=divmod(slot,len(STEPS));lo,hi=((-19,18) if BOUND<=2 else (-8*BOUND,8*BOUND)) if j==9 else (-BOUND,BOUND)
    v=list(key);v[j]=min(hi,max(lo,v[j]+STEPS[d]));return tuple(v)
def neuron(key):
    return dict(thresholds=[key[9]],weights=[[key[8]]],input_weights=[[w] for w in key[:8]])
def native_cell(lib,key):
    from ide_component_discovery import NativeSparseNetwork
    from shadow_chooser import sparse_args
    net=NativeSparseNetwork(lib,neuron(key))
    return net,sparse_args(net)
class Exam:
 def __init__(self,w,y,chain):
  import itertools
  self.n=len(w);flat=b''.join(bytes(x) for x in w)
  self.args=(self.n,(I*self.n)(*itertools.accumulate(map(len,w))),(U*len(flat)).from_buffer_copy(flat),(U*self.n)(*y),(U*self.n)(*(predict(chain,x) for x in w)))
 def score(self,k,op,alt):return DLL.grade((I*10)(*k),*self.args,op,alt)
 def scan(self,k,op,alt):
  out=(I*(SLOTS+1))();DLL.grades((I*10)(*k),*self.args,op,alt,out,BOUND);return list(out)
def proof(chain,target,c,folder):
 # Certified reachable-output relation for UNSAT; one reachable trace suffices for SAT.
 k=len(chain);tab=b''.join(trans(tuple(key)) for _,key in chain);labels=bytes(v>>c&1 for v in target)
 ce=(U*65537)();length=I(0);possible=(U*256)()
 sat=DLL.check(k,(U*len(tab)).from_buffer_copy(tab),(I*k)(*(op for op,key in chain)),(U*256).from_buffer_copy(labels),ce,ct.byref(length),possible)
 w=list(ce[:length.value])[::-1]
 if sat:assert predict(chain,w)!=labels[w[-1]]
 def disj(xs):return '(or '+' '.join(f'(= x #x{i:02x})' for i in xs)+')' if xs else 'false'
 if sat:
  x=w[-1];expr=f'(assert (= x #x{x:02x}))\n(assert (= y {str(bool(predict(chain,w))).lower()}))'
 else:
  expr='\n'.join('(assert (=> '+('y' if bit else '(not y)')+' '+disj([i for i,v in enumerate(possible) if v&(1<<bit)])+'))' for bit in (0,1))
 smt='(set-logic QF_BV)\n(declare-const x (_ BitVec 8))\n(declare-const y Bool)\n'+expr+'\n(assert (distinct y '+disj([i for i,v in enumerate(labels) if v])+'))\n(check-sat)'
 ans=subprocess.run([str(Z3),'-in'],input=smt,text=True,capture_output=True,timeout=.7,check=True).stdout.strip()
 assert ans==('sat' if sat else 'unsat')
 folder.mkdir(parents=True,exist_ok=True);digest=hashlib.sha256(smt.encode()).hexdigest();(folder/(digest+'.smt2')).write_text(smt)
 return dict(verdict=ans,w=w,sha256=digest,label=labels[w[-1]] if w else None)

