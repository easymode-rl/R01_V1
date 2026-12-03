"""Opt-in target front end. Scalar and existing word calls retain the prior entry."""
import argparse
import json
import math
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import zipfile

def budget_value(value):
    if value.lower()=='none':return math.inf
    number=float(value)
    if not math.isfinite(number) or number<0:raise argparse.ArgumentTypeError('Use nonnegative seconds or none.')
    return number or math.inf

def main():
    argv=sys.argv[1:]
    opts=argparse.ArgumentParser(add_help=False,allow_abbrev=False)
    opts.add_argument('--inputs',type=int,choices=(1,2,8),action='append')
    opts.add_argument('--leaf-width',type=int,choices=(3,4),action='append')
    opts.add_argument('--shared-dag',action='store_true')
    a,rest=opts.parse_known_args(argv)
    if len(a.inputs or [])>1 or len(a.leaf_width or [])>1:opts.error('Specify each width once.')
    m=(a.inputs or [1])[0]
    if m==1:
        if a.leaf_width or a.shared_dag:opts.error('Leaf options require --inputs 8.')
        if '-h' in rest or '--help' in rest:print('Multi-input targets: --inputs 2|8, --leaf-width 3|4, --shared-dag (8 inputs, 4 outputs).')
        sys.argv[1:]=rest
        return runpy.run_module('prior_dispatch',run_name='__main__')
    par=argparse.ArgumentParser(allow_abbrev=False,parents=[opts])
    par.add_argument('--target',type=Path,required=True)
    par.add_argument('--outputs',type=int,choices=(1,4),default=1)
    par.add_argument('--workers',type=int)
    par.add_argument('--budget-seconds',type=budget_value)
    par.add_argument('--audit-dir',type=Path)
    b=par.parse_args(argv)
    if m==2 and (b.outputs!=1 or a.leaf_width or a.shared_dag):par.error('Two-input synthesis uses one output and the #0482 five-cell solver.')
    if a.shared_dag and b.outputs!=4:par.error('--shared-dag requires four outputs.')
    if m==8 and b.workers not in (None,8):par.error('The eight-input architecture uses eight workers; omit --workers or specify 8.')
    if b.workers is not None and b.workers<1:par.error('--workers requires a positive count.')
    cap=b.budget_seconds if b.budget_seconds is not None else (6.1 if m==2 else 8*b.outputs)
    if b.audit_dir and b.audit_dir.exists() and any(b.audit_dir.iterdir()):par.error('Use a new or empty audit directory.')
    archive=Path(sys.argv[0]).resolve()
    kind='two' if m==2 else 'tree'
    env=dict(os.environ,R01_TARGET_ARCHIVE=str(archive),R01_SEARCH_CAP=str(cap),R01_DAG=str(int(a.shared_dag)),R01_STUDY_0512_WIDTH=str((a.leaf_width or [4])[0]))
    from worker_group import Job
    with tempfile.TemporaryDirectory(prefix='r01-target-') as folder:
        d=Path(folder)
        with zipfile.ZipFile(archive) as z:
            prefix=f'engine/{kind}/'
            for n in z.namelist():
                if n.startswith(prefix):(d/Path(n).name).write_bytes(z.read(n))
        entry=time.perf_counter()
        job=Job()
        try:
            cmd=[sys.executable,'-B',str(d/'entry.py'),str(b.target.resolve()),str(m),str(b.outputs),str(b.workers or (1 if m==2 else 8))]
            with subprocess.Popen(cmd,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as child:
                try:
                    job.assign(SimpleNamespace(sentinel=child._handle))
                    child.stdin.write(b'go\n');child.stdin.flush()
                    ready=d/'run/ready.json'
                    while not ready.exists() and child.poll() is None:
                        if time.perf_counter()-entry>90:raise RuntimeError('Target initialization timed out')
                        time.sleep(.002)
                    # A ready receipt contains a native, already graded fallback. Bound
                    # even an unexpectedly slow verifier or a stalled descendant.
                    expired=False
                    timeout=cap+.12 if math.isfinite(cap) else None
                    try:output,_=child.communicate(timeout=timeout)
                    except subprocess.TimeoutExpired:
                        expired=True;job.cancel();output,_=child.communicate()
                finally:
                    if child.poll() is None:job.cancel();child.wait()
                if child.returncode and not expired:raise SystemExit(child.returncode)
            state=job.status()
            if state['active']:raise RuntimeError('Target worker group did not drain')
            if expired:
                record=json.loads(ready.read_bytes())
                result=dict(record,inputs=m,outputs=b.outputs,status='budget_exhausted',proof=None,channel_proofs=[],proof_wall=None,wall_budget=cap,wall_seconds=time.perf_counter()-entry-record['initialization_wall_seconds'],election='startup-role12',forced_workers=['deadline job cancellation'])
            else:result=json.loads(output)
            result['command_wall_seconds']=time.perf_counter()-entry

            result['process_job']=state
            if b.audit_dir:
                b.audit_dir.mkdir(parents=True,exist_ok=True)
                for item in d.iterdir():
                    if item.is_dir() and item.name=='run':shutil.copytree(item,b.audit_dir/'run')
                    elif item.name in ('public.json','probes.json','exclude.json'):shutil.copyfile(item,b.audit_dir/item.name)
            print(json.dumps(result,separators=(',',':')))
        finally:job.close()

if __name__=='__main__':main()
