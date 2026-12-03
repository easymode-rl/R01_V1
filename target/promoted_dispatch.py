"""Target-mode dispatch. Legacy invocations enter the archived production script unchanged."""
import runpy
import sys
from pathlib import Path

options = {'--outputs', '--budget-seconds', '--binder-budget-seconds'}
if any(arg.partition('=')[0] in options or arg in ('--help', '-h') for arg in sys.argv[1:]):
    from extended_goal import goal_directed_main
    raise SystemExit(goal_directed_main(sys.argv[1:]))
legacy = Path(sys.argv[0]).with_name('r01_goal_synthesis.py')
runpy.run_path(str(legacy), run_name='__main__')
