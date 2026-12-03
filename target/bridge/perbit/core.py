from pathlib import Path
import sys,os,time,json,hashlib,itertools,subprocess
D=Path(__file__).resolve().parent
os.environ.update(R01_CASCADE_W='8',R01_CASCADE_K='12',STUDY_ARM='B',R01_STUDY_0512_WIDTH='4',R01_TARGET_ARCHIVE=os.environ['R01_TARGET_ARCHIVE'])
sys.path.insert(0,str(D/'lib'))
import cell,worker600 as worker
from cell import read,dump,Native,gates
TASK=os.environ['STUDY_TASK']; M=int(os.environ['R01_INPUTS'])
BASE=D/TASK;PINS=[*range(M),4,5,6,7,9]
SLOTS=[6*p+i for p in PINS for i in range(6)]
def draw(source):
    v=cell.draw_cell(source)
    return tuple(x if i in PINS else 0 for i,x in enumerate(v))
def edit(key,idx):return cell.edit(key,SLOTS[idx])
class SubsetExam(cell.Exam):
    def scan(self,key,op,alt):
        scores=super().scan(key,op,alt)
        return [scores[0]]+[scores[i+1] for i in SLOTS]
def public_fit(chain,c,folder,until):
    # Worker has already scored all observed transitions. This is a local stop signal only.
    return dict(verdict='unsat',scope='observed-transition-table')
worker.draw_cell=draw;worker.Exam=SubsetExam;worker.edit=edit;worker.SLOTS=len(SLOTS);worker.verify=public_fit
def worker_start():
    def restrict(event,args):
        if event=='open' and isinstance(args[0],str) and Path(args[0]).name in ('reference.json','sealed.json','stress.json','aux-labels.json','publicB.json'):
            raise PermissionError('Worker may read only its extracted one-bit lesson')
    sys.addaudithook(restrict)
    worker.start()
def initial():
    pub=read(BASE/'publicB.json');labels=read(BASE/'aux-labels.json')
    obs={};total=0
    for word,row in zip(pub['w'],labels,strict=True):
        prev=0
        for x,after in zip(word,row,strict=True):
            key=x|(prev<<4);assert obs.setdefault(key,after)==after
            prev=after>>1;total+=1
    return pub['motor'],[{key:v>>j&1 for key,v in obs.items()} for j in range(5)],total
def outbit(chain,x):
    v=0
    for op,key in chain:
        assert key[8]==0 and all(not key[j] for j in range(M,4))
        b=int(sum(key[j] for j in range(8) if x>>j&1)>key[9])
        v=b if op<0 else op>>(v+2*b)&1
    return v
def stepper(chains):
    table=[[sum(outbit(ch,x|(q<<4))<<i for i,ch in enumerate(chains)) for x in range(1<<M)] for q in range(16)]
    def step(q,x):
        after=table[q>>1][x];return after,after&1
    return step
def elect(ctl,chain,options,obs):
    def score(ch):return sum(outbit(ch,x)==y for x,y in obs.items())
    high=score(chain) if chain else -1;winner=chain;votes=[]
    for op,body in options:
        new=chain+[[op,body]];value=score(new);take=ctl.higher(value+1,high+1);votes.append([value,high,take])
        if take:high=value;winner=new
    return winner,high,votes
def bb(x,j):return f'(= ((_ extract {j} {j}) {x}) #b1)'
def bv(v,n):return f'(_ bv{v} {n})'
def lut(vals,x,n):
    if all(v==vals[0] for v in vals):return vals[0]
    half=len(vals)//2
    return f'(ite {bb(x,n-1)} {lut(vals[half:],x,n-1)} {lut(vals[:half],x,n-1)})'
def ref():return read(BASE/'reference.json')
W=5;ARM='B'
