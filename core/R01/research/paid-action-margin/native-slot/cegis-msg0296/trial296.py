from panel296 import *
from types import SimpleNamespace, FunctionType
import ctypes as c
from control260 import Job
from setup292 import bind
mask=(1<<64)-1

def cue(words):return list(range(8))+[8+int(w,2) for w in words[8:32]]

def apply(a,b,op,m):
    regions=((~a&~b)&m,a&~b,~a&b,a&b)
    return sum(v for j,v in enumerate(regions) if op>>j&1)

def init():
    global lib,bank,job,public,exam,product,checker,apis,owners,tables,raw_dll
    from probe288 import B,U,I
    from run274 import checker
    from panel274 import prev as route
    exp=route.exp
    from control260 import Job
    lib,_=live.load_native_executor(live.IDE/'windows/native/rbc_sparse_executor.dll')
    idx=read(H/'index.json');leaves=idx['leaves'];lk,bk=idx['lk'],idx['bk']
    tree=exp['Tree'](lib,idx['sigs'],leaves,lk,bk)
    router=exp['Variant'](lib,tree,lk,bk,(idx['lm'],idx['bm']),3,True)
    bank=SimpleNamespace(docs=[scoring.document(k) for k in idx['keys']],router=router,scalar=SimpleNamespace(leaves=leaves),dll=route.previous.native())
    public=read(H/'public.json');exam=read(H/'examiner.json')
    product=runpy.run_path(str(S/'binder-msg0246/prove246.py'))['build_mealy']
    sys.path.insert(0,str(S/'binder-msg0252'))
    from physical252 import Physical
    phy=Physical(lib,read(S/'binder-msg0252/bank-U3.json'))
    tables=[]
    for j in range(16):
        net,(tap,)=phy.single[j]
        observed=sum(int(net.run(net.zero,bytes([x&1,x>>1])*2)[tap])<<x for x in range(4))
        assert observed==j
        tables.append(observed)
    motor=live.Motor(lib)
    apis={};owners={}
    apis['A'],owners['A']=bind(lib,motor)
    binder=FunctionType(prev.bind.__code__,dict(prev.bind.__globals__,H=H))
    apis['B'],owners['B']=binder(lib,motor)
    for dll in apis.values():
        dll.generator_sample.argtypes=[];dll.generator_sample.restype=c.c_uint32
        for name,outs in [('grade',[U,I]),('neighbors',[U,U,I])]:
            fn=getattr(dll,name);fn.restype=None
            fn.argtypes=[U,c.POINTER(B),c.POINTER(I),c.POINTER(B),I]+[c.POINTER(t) for t in outs]
    job=Job()

def choose(roots,ids,words,y,compare):
    """Maximum attainable public starter grade, then maximum free rows, then raw donor grade."""
    frame=scoring.Frame(words,[(y>>i)&1 for i in range(64)])
    scoring.dll=apis['A']
    cols=[frame.grade(k)[0] for k in roots]
    best=None;best_rank=-1;options=[]
    for d,(addr,a) in enumerate(zip(ids,cols[24:])):
        for op in tables:
            if op&1 or op in (0,10,12):continue  # known common reset zero and both operands must matter
            p0=apply(a,0,op,mask);p1=apply(a,mask,op,mask)
            if (p0^y)&~(p0^p1)&mask:continue
            peak=0
            for b in cols:
                s=64-(apply(a,b,op,mask)^y).bit_count()
                if compare(s,peak):peak=s
            free=64-(p0^p1).bit_count();donor=64-(a^y).bit_count()
            rank=(peak*65+free)*65+donor
            options.append([addr,op,peak,free,donor])
            if best is None or compare(rank,best_rank):
                best=[addr,op,roots[24+d]];best_rank=rank
    assert best
    return best,options

def policy(arm,i,roots,ids,words,y):
    global selected,options,model,tab
    selected=None;options=[];model=None;tab=None
    if arm=='B':
        selected,options=choose(roots,ids,words,y,apis['B'].higher)
        addr,tab,k=selected;model=live.behavior(scoring.document(k))
    scoring.dll=apis[arm]

def Frame(words,labels):
    if model is None:return scoring.Frame(words,labels)
    a=column(model,words)
    packed=[]
    for j,y in enumerate(labels):
        x=a>>j&1
        packed.append(y|((tab>>x&1)<<1)|((tab>>(2+x)&1)<<2))
    return scoring.Frame(words,packed)

def composed(m):
    return m if model is None else product(model,m,tab)
