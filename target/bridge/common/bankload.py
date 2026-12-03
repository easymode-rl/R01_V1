from entry import D,read
import hashlib,subprocess
from pathlib import Path
def load(name):
    root=D/'bank';manifest=read(root/'manifest.json')
    if not isinstance(name,str) or name not in manifest:raise ValueError('Unknown verified component')
    raw=(root/(name+'.json')).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=manifest[name]:raise ValueError('Component hash mismatch')
    import json
    c=json.loads(raw);t=c['reference'];seen={(0,0)};queue=[(0,0)]
    for r,s in queue:
        for x,(flag,nxt) in enumerate(t[s]):
            word=0
            for j,chain in enumerate(c['chains']):
                v=0;key=x|(r<<4)
                for op,k in chain:
                    assert k[8]==0
                    b=int(sum(w for i,w in enumerate(k[:8]) if key>>i&1)>k[9]);v=b if op<0 else op>>(v+2*b)&1
                word|=v<<j
            if word!=(flag|(nxt<<1)):raise ValueError('Mismatch against archived transition contract')
            nr=sum(((word>>pin)&1)<<i for i,pin in enumerate(c['feedback_bits']));pair=(nr,nxt)
            if pair not in seen:seen.add(pair);queue.append(pair)
    for h in set(c['proofs'].values()):
        b=(root/(h+'.smt2')).read_bytes();assert hashlib.sha256(b).hexdigest()==h
        res=subprocess.run([__import__('os').environ['R01_Z3'],'-in'],input=b,capture_output=True,timeout=15,check=True)
        if res.stdout.strip()!=b'unsat':raise ValueError('Archived all-history proof failed')
    return c