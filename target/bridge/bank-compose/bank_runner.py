"""Generic CLI child for synthesis or saved-circuit verification."""
import sys
from pathlib import Path

from bank_graph import load
from bank_native import native_predictions
from bank_proof import certify
from bank_reference import Machine,programs,seed
from bank_train import train
from compose_runtime import D,put,read


def run(request,budget):
    data=read(request)
    machine=Machine(data["machine"])
    audit=D/"audit"
    audit.mkdir(exist_ok=True)
    action=data.get("action","synthesize")
    if action=="synthesize":
        allowed={"action","machine","public","seed","max_nodes","allow_serial"}
        if set(data)-allowed:
            raise ValueError("Unknown synthesis fields")
        max_nodes=data.get("max_nodes",2)
        allow_serial=data.get("allow_serial",True)
        if type(max_nodes) is not int or max_nodes not in (1,2) or type(allow_serial) is not bool:
            raise ValueError("max_nodes is 1 or 2 and allow_serial is Boolean")
        public=[dict(inputs=w,targets=machine.targets(w)) for w in programs(data["public"])]
        return train(public,seed(data["seed"]),budget,max_nodes,allow_serial,request,audit)
    if action=="reload":
        if set(data)-{"action","machine","circuit_path","programs"}:
            raise ValueError("Unknown reload fields")
        artifact=request.parent/data["circuit_path"]
        nodes,channels=load(artifact)
        ws=programs(data["programs"],tick_limit=1048576)
        native,sizes=native_predictions(nodes,channels,ws)
        wanted=[machine.targets(w) for w in ws]
        proofs=[certify(machine,ch,nodes,j,audit/f"reload-y{j}.smt2") for j,ch in enumerate(channels)]
        put(audit/"circuit.json",read(artifact),pretty=True)
        return dict(status="unsat_exact" if all(x["verdict"]=="unsat" for x in proofs) else "unproven",
                    architecture="bank_compose",action="reload",artifact=read(artifact),proofs=proofs,
                    native=native,native_ticks=sum(map(len,ws)),
                    exact_ticks=sum(a==b for x,y in zip(native,wanted,strict=True) for a,b in zip(x,y,strict=True)),
                    exact_episodes=sum(a==b for a,b in zip(native,wanted,strict=True)),sizes=sizes,training_runs=0)
    raise ValueError("action must be synthesize or reload")


if __name__=="__main__":
    assert sys.stdin.buffer.readline()==b"go\n"
    put(D/"result.json",run(Path(sys.argv[1]),float(sys.argv[2])))
