from pathlib import Path
import hashlib,json,os,sys,time,subprocess
from types import SimpleNamespace
D=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def put(p,v):p.write_text(json.dumps(v,separators=(',',':')),encoding='utf8')
def phase(script,args,extra,timeout):
    sys.path.insert(0,os.environ['R01_TARGET_ARCHIVE'])
    from worker_group import Job
    job=Job();clock=time.perf_counter()
    try:
        with subprocess.Popen([sys.executable,'-B',str(D/script),*map(str,args)],env=dict(os.environ,**extra),stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
            try:
                job.assign(SimpleNamespace(sentinel=p._handle));p.communicate(b'go\n',timeout=timeout)
            finally:
                if p.poll() is None:job.cancel();p.wait()
            if p.returncode:raise RuntimeError(f'{script} exited {p.returncode}')
        stats=job.status();assert not stats['active'];return dict(wall=time.perf_counter()-clock,job=stats)
    finally:job.close()
def ints(v,count,limit):
    return isinstance(v,list) and len(v)==count and all(type(k)==int and 0<=k<limit for k in v)
def online(req):
    name=req.get('name','controller')
    if not isinstance(name,str) or not name.isascii() or not name.isalnum() or len(name)>32:raise ValueError('Invalid controller name')
    episodes=req['stream']
    if not ints(req['policy'],256,16) or not ints(req['plant'],4096,16) or len(episodes)!=128 or not all(ints(w,16,16) for w in episodes):raise ValueError('Expected policy[256], plant[4096] and 128 sixteen-tick sensor programs')
    f=D/name;f.mkdir();put(f/'stream.json',episodes);put(D/'feedback-table.json',[req['policy'],req['plant']])
    t=time.perf_counter();end=t+30
    a=phase('trainer.py',[name],dict(R01_ONLINE_PHASE='A'),31)
    def timed(data,file):
        data.update(combined_wall=time.perf_counter()-t,sha=hashlib.sha256((f/file).read_bytes()).hexdigest())
        return data
    put(f/'timing.json',timed(a,'final.json'))
    if time.perf_counter()+.75>=end:
        return dict(status='budget_exhausted',artifact=read(f/'final.json')['chains'],proof=[],episodes=128,initial_examples=0)
    b=phase('closure_train.py',[name,end-.45],dict(R01_ONLINE_PHASE='B'),max(1,end-time.perf_counter()+1))
    put(f/'btiming.json',timed(b,'closure.json'))
    if time.perf_counter()>end:raise RuntimeError('Online learning exceeded 30 seconds')
    r=read(f/'closure.json');z=r['checks'][-1]['verdicts'] if r['checks'] and r['last_checked']==r['revision'] else []
    return dict(status='unsat_reachable' if z==['unsat']*4 else 'unproven',artifact=r['chains'],proof=z,episodes=128,initial_examples=0,training_time_z3_calls=0,wall=time.perf_counter()-t)
def perbit(req):
    if 'component' in req:
        from bankload import load
        component=load(req['component']);return dict(status='certified_component',artifact=component,training_runs=0)
    tab=req['machine'];pub=req['trajectories'];seed=req['motor_seed']
    if type(seed)!=int or not 0<seed<2**31 or not 1<=len(tab)<=16:raise ValueError('Invalid seed or state count')
    size=len(tab[0]);m=size.bit_length()-1
    if m not in (1,2,3,4) or size!=2**m or any(len(row)!=size or any(not isinstance(v,list) or len(v)!=2 or v[0] not in (0,1) or type(v[1])!=int or not 0<=v[1]<len(tab) for v in row) for row in tab):raise ValueError('Invalid binary-output 4-bit register machine')
    if not 1<=len(pub)<=256 or any(not 1<=len(w)<=64 or not ints(w,len(w),size) for w in pub):raise ValueError('Invalid trajectory exam')
    f=D/'machine';f.mkdir();labels=[]
    for word in pub:
        q=0;row=[]
        for x in word:y,q=tab[q][x];row.append(y|(q<<1))
        labels.append(row)
    put(f/'reference.json',tab);put(f/'aux-labels.json',labels);put(f/'publicB.json',dict(m=m,w=pub,motor=seed))
    t=time.perf_counter()
    stats=phase('train.py',[t],dict(R01_INPUTS=str(m)),31)
    r=read(f/'run/result.json');z=[]
    if r['rounds'] and r['rounds'][-1]['chains']==r['chains']:z=[r['rounds'][-1][k]['verdict'] for k in ('scalar','five')]
    return dict(status='unsat_exact' if z==['unsat']*2 else 'unproven',artifact=r['chains'],proof=z,wall=stats['wall'],training=stats,input_pins=m,exposed_state_pins=0)
def compose(req):
    from bankload import load
    from verify import verify
    n=req['width']
    if type(n)!=int or n not in (8,16,32):raise ValueError('Expected width 8, 16 or 32')
    ids=[req.get('bottom','bottom_glue'),req.get('slice','slice')]
    if ids!=['bottom_glue','slice']:raise ValueError('Expected opcode mode gate and programmable slice')
    models=[]
    for name in ids:
        comp=load(name);models.append(comp['chains']);f=D/name/'run';f.mkdir(parents=True);put(f/'result.json',{'chains':comp['chains']})
    (D/str(n)).mkdir();verify(n);proof=read(D/str(n)/'proof.json')
    native = (D / "program.dll").is_file()
    if native:
        from execute_programs import execute
    else:
        from execute_python import execute
    traces=execute(n,*models,req.get('programs',[]))
    return dict(execution_backend='native' if native else 'python', **({'native_words':traces} if native else {'python_words':traces}),status='unsat_exact' if all(proof[k]['verdict']=='unsat' for k in ('word','flag')) else 'unproven',artifact=dict(width=n,components=ids,instances=n//4,manifest=read(D/'bank/manifest.json'),register_reset=0),proof=proof,training_runs=0,exposed_state_pins=0)
if __name__=='__main__':
    assert sys.stdin.buffer.readline()==b'go\n'
    mode,path=sys.argv[1:];put(D/'result.json',{'online':online,'perbit':perbit,'compose':compose}[mode](read(Path(path))))