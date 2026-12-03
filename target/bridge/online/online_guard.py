"""Keep the online learner on observed feedback until its stream ends."""
import os,sys
from pathlib import Path
def guard(event,args):
    if event=='subprocess.Popen' and os.environ.get('R01_ONLINE_PHASE')=='A' and Path(str(args[0])).stem.lower()=='z3':
        raise PermissionError('Z3 unavailable during the online stream')
    if event=='open' and args and isinstance(args[0],str) and Path(args[0]).name=='feedback-table.json' and Path(sys.argv[0]).name not in ('oracle.py','feedback.py'):
        raise PermissionError('Only the feedback and post-stream equivalence services may read the controller tables')
sys.addaudithook(guard)