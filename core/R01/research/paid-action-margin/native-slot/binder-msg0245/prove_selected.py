from collections import deque
import hashlib
import subprocess
import sys
from pathlib import Path
HERE = Path(__file__).resolve().parent

SLOT = HERE.parent

sys.path.insert(0,str(SLOT/"cue-recall-msg0024"))

Z3 = __import__('os').environ['R01_Z3']

def value(table, values):
    return (table >> sum(bit<<j for j,bit in enumerate(values))) & 1

def answer(models, table, word):
    state=[0]*len(models)
    out=[0]*len(models)
    for bit in word:
        for i, model in enumerate(models):out[i],state[i]=model[state[i]][int(bit)]
    return value(table,out)

def product_witness(models, table):
    reset=(0,)*len(models)
    seen={reset}
    todo=deque([(reset,"")])
    while todo:
        state,word=todo.popleft()
        for b in (0,1):
            trans=[model[s][b] for model,s in zip(models,state)]
            if value(table,[out for out,_ in trans[:-1]])!=trans[-1][0]:return word+str(b),len(seen)
            nxt=tuple(x[1] for x in trans)
            if nxt not in seen:
                seen.add(nxt);todo.append((nxt,word+str(b)))
    return None,len(seen)

def z3_nonempty(models, table):
    n=len(models)
    width=max(1,(max(map(len,models))-1).bit_length())
    bv=lambda x:f"(_ bv{x} {width})"
    prog=["(set-option :fp.engine datalog)",f"(define-sort S () (_ BitVec {width}))",
          "(declare-rel bad ())","(declare-rel reach ("+" ".join(["S"]*n)+"))"]
    for j,model in enumerate(models):
        for bit in (0,1):
            prog.append(f"(declare-rel M{j}b{bit} (S S Bool))")
            for s,edges in enumerate(model):
                out,dest=edges[bit]
                prog.append(f"(rule (M{j}b{bit} {bv(s)} {bv(dest)} {str(bool(out)).lower()}))")
        prog.extend([f"(declare-var a{j} S)",f"(declare-var b{j} S)",f"(declare-var o{j} Bool)"])
    def reach(v):return "(reach "+" ".join(v)+")"
    prog.append("(rule "+reach([bv(0)]*n)+")")
    def expr(j,base):
        if j==n-1:return str(bool((table>>base)&1)).lower()
        lo,hi=expr(j+1,base),expr(j+1,base|1<<j)
        return lo if lo==hi else f"(ite o{j} {hi} {lo})"
    formula=expr(0,0)
    for bit in (0,1):
        body=reach([f"a{j}" for j in range(n)])+" "+" ".join(f"(M{j}b{bit} a{j} b{j} o{j})" for j in range(n))
        prog.append("(rule (=> (and "+body+") "+reach([f"b{j}" for j in range(n)])+"))")
        prog.append(f"(rule (=> (and {body} (distinct {formula} o{n-1})) bad))")
    prog.append("(query bad)")
    proc=subprocess.run([str(Z3),"-in","-smt2"],input="\n".join(prog),text=True,capture_output=True,timeout=60,check=True)
    verdict=proc.stdout.strip()
    if verdict not in ("sat","unsat"):raise RuntimeError(verdict+" "+proc.stderr)
    witness,states=product_witness(models,table)
    assert (witness is None)==(verdict=="unsat")
    if witness is not None:
        assert answer(models[:-1],table,witness)!=answer(models[-1:],2,witness)
    return dict(nonempty_z3=verdict,reset_matches=not bool(table&1),witness=witness,
                product_states_seen=states,model_states=list(map(len,models)),
                smt_sha256=hashlib.sha256("\n".join(prog).encode()).hexdigest())
