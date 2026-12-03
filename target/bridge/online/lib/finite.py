import ctypes as ct
from bridge import compile_net,Node,Q,P
dll=ct.CDLL(str(P/'graph.dll'));dll.graph.argtypes=[ct.POINTER(Node),ct.c_int,Q,ct.c_int,ct.POINTER(ct.c_uint32),ct.POINTER(Q)]
def machine(ch):
 if not ch:return [[0]*256]
 ns=compile_net(ch);mask=0
 for p in ns:
  if p.m and any(p.tab[x]!=p.tab[x+256] for x in range(256)):mask|=1<<p.off
 cap=2**min(15,mask.bit_count());rows=(ct.c_uint32*(cap*256))();states=(Q*cap)()
 size=dll.graph(ns,len(ns),mask,cap,rows,states);assert size>0
 tab=[rows[256*j:256*j+256] for j in range(size)]
 part=[0]*size
 while True:
  equivalence={};nxt=[]
  for row in tab:
   key=tuple(2*part[v>>1]+(v&1) for v in row);nxt.append(equivalence.setdefault(key,len(equivalence)))
  if nxt==part:return list(equivalence)
  part=nxt
