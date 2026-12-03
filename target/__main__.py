"""Opt-in target modes for the recurrent and online engines."""
import argparse,json,os,runpy,shutil,sys,tempfile,zipfile,subprocess
from pathlib import Path
from types import SimpleNamespace

def main():
    modes=('--online-closure','--per-bit-recurrent','--slice-compose')
    if not any(s.partition('=')[0] in modes for s in sys.argv[1:]):
        return runpy.run_module('dispatch613',run_name='__main__')
    parser=argparse.ArgumentParser(allow_abbrev=False)
    group=parser.add_mutually_exclusive_group(required=True)
    for mode in modes:group.add_argument(mode,action='store_true')
    parser.add_argument('--target',required=True,type=Path)
    parser.add_argument('--audit-dir',type=Path)
    args=parser.parse_args()
    mode='online' if args.online_closure else 'perbit' if args.per_bit_recurrent else 'compose'
    audit=args.audit_dir.resolve() if args.audit_dir else None
    if audit and audit.exists() and (not audit.is_dir() or any(audit.iterdir())):parser.error('Use an empty audit directory.')
    archive=Path(sys.argv[0]).resolve()
    from worker_group import Job
    with tempfile.TemporaryDirectory(prefix='r01-target-') as tmp:
        d=Path(tmp)
        with zipfile.ZipFile(archive) as z:
            for member in z.namelist():
                prefix=next((p for p in ('bridge/'+mode+'/','bridge/common/','bridge/bank/') if member.startswith(p)),None)
                if prefix:
                    dest=d/('bank' if prefix.endswith('/bank/') else '.')/member[len(prefix):]
                    dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(z.read(member))
        env=dict(os.environ,R01_TARGET_ARCHIVE=str(archive),PYTHONDONTWRITEBYTECODE='1',R01_CASCADE_W='8',R01_CASCADE_K='16',R01_STUDY_0512_WIDTH='4',STUDY_TASK='machine',STUDY_ARM='B')
        job=Job()
        try:
            with subprocess.Popen([sys.executable,'-B',str(d/'entry.py'),mode,str(args.target.resolve())],cwd=d,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as child:
                try:
                    job.assign(SimpleNamespace(sentinel=child._handle));out=child.communicate(b'go\n',timeout=110)[0]
                finally:
                    if child.poll() is None:job.cancel();child.wait()
                if child.returncode:raise SystemExit(child.returncode)
            status=job.status()
            if status['active']:raise RuntimeError('Worker drain failed')
            result=json.loads((d/'result.json').read_bytes());result['process_job']=status
            if audit:
                audit.mkdir(parents=True,exist_ok=True)
                for f in d.iterdir():
                    if f.is_dir() and f.name not in ('lib','bank','__pycache__'):shutil.copytree(f,audit/f.name)
                    elif f.suffix in ('.json','.smt2'):shutil.copyfile(f,audit/f.name)
            print(json.dumps(result,separators=(',',':')))
        finally:job.close()
if __name__=='__main__':main()