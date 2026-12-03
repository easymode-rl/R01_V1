from logic import *
from math import log2,fsum
from composition import BIND_OPS
class Oracle:
    def __init__(self,i):self.p=subprocess.Popen(['node',str(D/'oracle.cjs'),str(D/'private'/f'{i}.json')],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    def call(self,msg):
        self.p.stdin.write(pack(msg)+b'\n');self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())
    def close(self):
        self.p.stdin.close();assert self.p.wait(timeout=2)==0;self.p.stdout.close()
def request_proof(i,req,limit):
    st=perf_counter()
    try:
        v=subprocess.run([sys.executable,'-B',str(D/'referee.py'),str(i)],input=pack(dict(req,timeout=max(.01,limit-.08))),capture_output=True,check=True,timeout=max(.01,limit))
        out=json.loads(v.stdout)
    except subprocess.TimeoutExpired:out=dict(result='unknown',reason='wall timeout')
    out['wall']=perf_counter()-st;return out
def ask(p,node,prob,oracle,control):
    lo,width=NODES[node];w=prob['words'];contexts=prob['contexts'];rounds=[]
    for dyn in (0,1):
        keep=prob['keep'][dyn];obs=oracle.call(dict(mode='slice',lo=lo,width=width,words=w,contexts=contexts,shift=prob['shift'] if dyn else [0]*9))
        sums=[[sum((v>>(t-1))&1 for v in row) for t in keep] for row in obs]
        def ent(n):
            a=min(n,256-n)/256;return -a*log2(a)-(1-a)*log2(1-a) if a else 0.
        scores=[fsum(ent(v) for v in row) for row in sums];ranks=sorted(set(scores));best=-1;votes=[]
        for j,score in enumerate(scores):
            rank=ranks.index(score);take=control.higher(rank+1,best+1);votes.append(take)
            if take:best=rank;idx=j
        ticks=[t for t,v in zip(keep,sums[idx]) if 0<v<256]
        rounds.append(dict(sums=sums,context=idx,votes=votes,active=ticks))
        if ticks:break
    cue=dict(p,m=width,w=w,y=[v>>8&1 for v in obs[idx]])
    paper=dict(cue,w=[word[:t] for t in reversed(ticks) for word in w],y=[v>>(t-1)&1 for t in reversed(ticks) for v in obs[idx]])
    return cue,paper,dict(rounds=rounds,denom=len(paper['y']),exam=digest([paper['w'],paper['y']]))
def nodebits(tabs,ops,node,w):
    size=NODES[node][1]//2;left=NODES[node][0]//2
    def recur(n,s):
        if n<4:return response(tabs[n],[(x>>(2*(n-left)))&3 for x in w])
        return gate(ops[n-4],recur(2*(n-4),s//2),recur(2*(n-4)+1,s//2))
    j=node-4
    return (recur(2*j,size//2),recur(2*j+1,size//2))
def bindnode(paper,node,tabs,ops,nets,ctl,independent=False):
    pairs=[nodebits(tabs,ops,node,w) for w in paper['w']]
    counts=[[0,0] for _ in range(4)]
    for (a,b),y in zip(pairs,paper['y']):counts[a+2*b][y]+=1
    votes=[];best=-1
    for o in BIND_OPS:
        table=nets[o][2]
        score=sum(table[a+2*b]==y for (a,b),y in zip(pairs,paper['y'])) if independent else sum(row[table[k]] for k,row in enumerate(counts))
        take=ctl.higher(score+1,best+1);votes.append([o,score,best,take])
        if take:best=score;op=o
    return dict(op=op,score=best,denom=len(pairs),votes=votes)
