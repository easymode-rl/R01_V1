import runpy
from panel274 import S, column
def checker(spec):
    proof=runpy.run_path(str(S/'binder-msg0245/prove_selected.py'))['z3_nonempty']
    def compare(model):
        result=proof([model,spec],2)
        assert result['reset_matches']
        w=result['witness']
        answer=None if w is None else column(spec,[w])
        return result,answer
    return compare
