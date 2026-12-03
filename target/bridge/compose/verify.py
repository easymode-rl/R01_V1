from panel import *
ROOT=Path(__import__('os').environ['R01_RELEASE_CORE'])
import sys,time,subprocess,hashlib
def learned(name):return read(D/name/'run/result.json')['chains']
def bv(v,n):return f'(_ bv{v} {n})'
def pick(v,k):return f'(= ((_ extract {k} {k}) {v}) #b1)'
def combine(op,a,b):
    if op<0:return b
    return {8:f'(and {a} {b})',14:f'(or {a} {b})',2:f'(and {a} (not {b}))',6:f'(xor {a} {b})'}[op]
def apply(lines,label,chains,pins):
    outputs=[]
    for j,ch in enumerate(chains):
        last=None
        for i,(op,key) in enumerate(ch):
            w=key[:8];assert len(key)==10 and key[8]==0
            lits=[v if k>0 else f'(not {v})' for v,k in zip(pins,w,strict=True) for _ in range(abs(k))]
            bound=1+key[9]+sum(-k for k in w if k<0)
            term='true' if bound<=0 else 'false' if bound>len(lits) else f'((_ at-least {bound}) '+' '.join(lits)+')'
            g=f'{label}_{j}_{i}';lines.extend([f'(declare-const {g} Bool)',f'(assert (= {g} {combine(op,last,term)}))']);last=g
        outputs.append(last)
    return outputs
def make(n,broken):
    lines=['(set-logic ALL)',f'(declare-const r (_ BitVec {n}))','(declare-const op (_ BitVec 2))','(declare-const rst Bool)']
    opcode=[pick('op',1),pick('op',0)]
    link,=apply(lines,'bottom',learned('bottom_glue'),opcode+['false']*6)
    state=[]
    for j in range(n//4):
        pins=opcode+['rst','false' if broken and j==1 else link]+[pick('r',4*j+k) for k in range(4)]
        link,*s=apply(lines,'slice'+str(j),learned('slice'),pins)
        state.extend(s)
    got='(concat '+' '.join(f'(ite {v} #b1 #b0)' for v in reversed(state))+')'
    zero=bv(0,n);one=bv(1,n)
    want=f'(ite rst {zero} (ite (= op #b00) r (ite (= op #b01) (bvadd r {one}) (ite (= op #b10) (bvsub r {one}) (bvshl r {one})))))'
    flag=f'(and (not rst) (ite (= op #b01) (= r {bv((1<<n)-1,n)}) (ite (= op #b10) (= r {zero}) (and (= op #b11) {pick("r",n-1)}))))'
    return lines,[f'(distinct {link} {flag})',f'(distinct {got} {want})']
def verify(n):
    checks={}
    for broken in (False,True):
        lines,diff=make(n,broken)
        if broken:lines.extend([f'(assert (= r {bv(0,n)}))','(assert (= op #b10))','(assert (not rst))'])
        for nm,cond in [('flag',diff[0]),('word','(or '+' '.join(diff)+')')]:
            key=('disconnected_' if broken else '')+nm
            raw=('\n'.join(lines+[f'(assert {cond})','(check-sat)'])+'\n').encode()
            path=D/str(n)/(key+'.smt2');path.write_bytes(raw)
            t=time.perf_counter()
            res=subprocess.run([__import__('os').environ['R01_Z3'],'-in','-T:30'],input=raw,capture_output=True,check=True).stdout.decode().strip()
            checks[key]=dict(verdict=res,wall=time.perf_counter()-t,sha256=hashlib.sha256(raw).hexdigest())
    put(D/str(n)/'proof.json',checks)
if __name__=='__main__':
    for n in (8,16,32):verify(n)