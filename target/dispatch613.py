"""Route cascade calls while leaving the promoted CLI intact."""
import argparse,json,math,os,runpy,shutil,subprocess,sys,tempfile,time,zipfile
from pathlib import Path
from types import SimpleNamespace

def main():
    argv=sys.argv[1:]
    flags={item.partition('=')[0] for item in argv}
    if not flags.intersection({'--cascade','--weight-bound','--max-clauses'}):
        if flags.intersection({'--help','-h'}):print('Residual cascade: --cascade [--weight-bound 1..8] [--max-clauses 1..16]')
        return runpy.run_module('dispatch592',run_name='__main__')
    from dispatch592 import budget_value
    par=argparse.ArgumentParser(allow_abbrev=False)
    par.add_argument('--target',required=True,type=Path)
    par.add_argument('--cascade',action='store_true',required=True)
    par.add_argument('--inputs',type=int,choices=(8,),default=8)
    par.add_argument('--outputs',type=int,choices=(1,2,4),default=4)
    par.add_argument('--workers',type=int,choices=(8,),default=8)
    par.add_argument('--weight-bound',type=int,choices=range(1,9),default=2)
    par.add_argument('--max-clauses',type=int,choices=range(1,17),default=6)
    par.add_argument('--budget-seconds',type=budget_value,default=30.)
    par.add_argument('--audit-dir',type=Path)
    args=par.parse_args(argv)
    audit=args.audit_dir
    if audit:
        audit=audit.resolve()
        if audit.exists() and (not audit.is_dir() or any(audit.iterdir())):par.error('Use a new or empty audit directory.')
    from worker_group import Job
    archive=Path(sys.argv[0]).resolve()
    cap=args.budget_seconds
    env=dict(os.environ,R01_TARGET_ARCHIVE=str(archive),R01_CASCADE_W=str(args.weight_bound),R01_CASCADE_K=str(args.max_clauses),R01_STUDY_0512_WIDTH='4')
    with tempfile.TemporaryDirectory(prefix='r01-cascade-') as tmp:
        d=Path(tmp)
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():
                if name.startswith('engine/cascade/') or name in ('engine/tree/model.py','engine/tree/search.py','engine/tree/composition.py','engine/tree/logic.py'):
                    (d/Path(name).name).write_bytes(z.read(name))
        command=[sys.executable,'-B',str(d/'runner.py'),str(args.target.resolve()),str(args.outputs),str(cap)]
        start=time.perf_counter();job=Job()
        try:
            with subprocess.Popen(command,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as child:
                try:
                    job.assign(SimpleNamespace(sentinel=child._handle))
                    data=child.communicate(b'go\n',timeout=cap+15 if math.isfinite(cap) else None)[0]
                finally:
                    if child.poll() is None:job.cancel();child.wait()
                if child.returncode:raise SystemExit(child.returncode)
            state=job.status()
            if state['active']:raise RuntimeError('Cascade worker group did not drain.')
            result=json.loads(data)
            result.update(process_job=state,command_wall_seconds=time.perf_counter()-start)
            if audit:shutil.copytree(d/'run',audit/'run');shutil.copyfile(d/'public.json',audit/'public.json')
            print(json.dumps(result,separators=(',',':')))
        finally:job.close()
if __name__=='__main__':main()
