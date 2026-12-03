import ctypes as ct
from replay288 import live
U=ct.c_uint64

I=ct.c_int

B=ct.c_uint8

def key(doc):
    return sum((v+1)*3**i for i,v in enumerate(live.WiringSensor.raw(doc)))

def document(k):
    w=[]
    for _ in range(30):
        k,d=divmod(k,3);w.append(d-1)
    return dict(thresholds=[0]*5,input_weights=[w[::6]],weights=[w[i+1:i+6] for i in range(0,30,6)])

class Frame:
    def __init__(self,words,answers):
        self.n=len(words)
        bits=[];ends=[0]
        for w in words:
            bits.extend(map(int,w));ends.append(len(bits))
        self.args=((B*len(bits))(*bits),(I*len(ends))(*ends),(B*self.n)(*answers),self.n)
        self.keys=(U*60)();self.pub=(U*60)();self.score=(I*60)()
    def grade(self,k):
        c=U();s=I()
        dll.grade(k,*self.args,ct.byref(c),ct.byref(s))
        return c.value,s.value
    def sweep(self,k):
        dll.neighbors(k,*self.args,self.keys,self.pub,self.score)
