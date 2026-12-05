"""All-history checker expands the serialized bank and raw weights independently."""
from functools import lru_cache
import itertools, subprocess,sys
from bank_graph import bank_entry, load, port_indices
from compose_runtime import Z3,put,digest,read
from bank_reference import Machine


def bit(value):
    return "true" if value else "false"


def app(op,*args):
    return f"({op} {' '.join(args)})"


def mux(sel,t,f):
    return t if t==f else sel if (t,f)==("true","false") else app("ite",sel,t,f)


def lookup(pins,table):
    if len(set(table))==1:
        return bit(table[0])
    half=len(table)//2
    return mux(pins[-1],lookup(pins[:-1],table[half:]),lookup(pins[:-1],table[:half]))


def invariant(pins,states):
    if not states:
        return "false"
    if len(states)==1<<len(pins):
        return "true"
    half=1<<(len(pins)-1)
    return mux(pins[-1],invariant(pins[:-1],{v-half for v in states if v>=half}),
               invariant(pins[:-1],{v for v in states if v<half}))


@lru_cache(None)
def truth(key):
    return tuple(int(sum(v*(mask>>i&1) for i,v in enumerate(key[:9]))>key[9])
                 for mask in range(512))


def evaluate(chain,word,feedback):
    out=following=0
    for i,(op,key) in enumerate(chain):
        b=truth(tuple(key))[word|((feedback>>i&1)<<8)]
        if key[8]:
            following |= b<<i
        out=b if op<0 else op>>(out+2*b)&1
    return out,following


def enabled(nodes,cut,cut_link):
    return [(i,bank_entry(node["component_hash"]),
             tuple(-1 if (i,j)==cut_link else pin for j,pin in enumerate(port_indices(node,i))))
            for i,node in enumerate(nodes) if i!=cut]


def reachable(machine,chain,nodes,channel,cut,cut_link=None):
    organs=enabled(nodes,cut,cut_link)
    parents={(0,0,0):None}
    pending=[(0,0,0)]
    for source in pending:
        q,private,local=source
        for word in range(16):
            nq,y=machine.step(q,word)
            p=word
            np=0
            for index,entry,(a,b) in organs:
                signal=(p>>a&1) if a>=0 else 0
                reset=(p>>b&1) if b>=0 else 0
                pins=signal|(reset<<1)|((private>>(4*index)&15)<<4)
                bits=[evaluate(chunk,pins,0)[0] for chunk in entry["chains"]]
                p |= bits[0]<<(4+index)
                np |= sum(bits[j]<<i for i,j in enumerate(entry["feedback_bits"]))<<(4*index)
            value,nl=evaluate(chain,p,local)
            if value!=y>>channel&1:
                prefix=[word]
                cur=source
                while parents[cur] is not None:
                    cur,word=parents[cur]
                    prefix.append(word)
                return pending,prefix[::-1]
            state=(nq,np,nl)
            if state not in parents:
                parents[state]=(source,word)
                pending.append(state)
    return pending,[]


def certify(machine,chain,nodes,channel,path,cut=None,cut_link=None):
    states,ce=reachable(machine,chain,nodes,channel,cut,cut_link)
    organs=enabled(nodes,cut,cut_link)
    local=[i for i,(_,key) in enumerate(chain) if key[8]]
    rwidth=8
    pwidth=4*len(organs)
    width=rwidth+pwidth+len(local)
    lines=["(set-logic QF_UF)"]
    variable=itertools.count()
    oracle=[machine.step(q,word) for q in range(256) for word in range(16)]

    def wire(expr):
        var=f"w{next(variable)}"
        lines.append(f"(define-fun {var} () Bool {expr})")
        return var

    def rail(cells,pins,before):
        out="false"
        after=[]
        for i,(op,key) in enumerate(cells):
            connections=[(p,v) for p,v in zip(pins+[before[i]],key[:9],strict=True)
                         if p!="false" and v]
            mask_table=[sum(v*(mask>>j&1) for j,(_,v) in enumerate(connections))>key[9]
                        for mask in range(1<<len(connections))]
            b=wire(lookup([p for p,_ in connections],mask_table))
            out=b if op<0 else wire(lookup([out,b],[op>>j&1 for j in range(4)]))
            after.append(b)
        return out,after

    def step(st,x):
        p=x+["false"]*4
        nxt_private=[]
        for position,(index,entry,(a,b)) in enumerate(organs):
            offset=rwidth+4*position
            arg=[p[a] if a>=0 else "false",p[b] if b>=0 else "false","false","false"]+st[offset:offset+4]
            vals=[rail(ch,arg,["false"]*len(ch))[0] for ch in entry["chains"]]
            p[4+index]=vals[0]
            nxt_private.extend(vals[j] for j in entry["feedback_bits"])
        old=["false"]*len(chain)
        for i,j in enumerate(local):
            old[j]=st[rwidth+pwidth+i]
        actual,pstate=rail(chain,p,old)
        pins=x+st[:rwidth]
        nq=[wire(lookup(pins,[q>>j&1 for q,_ in oracle])) for j in range(rwidth)]
        want=wire(lookup(pins,[y>>channel&1 for _,y in oracle]))
        return nq+nxt_private+[pstate[j] for j in local],app("xor",actual,want)

    if ce:
        state=["false"]*width
        for word in ce:
            state,bad=step(state,[bit(word>>j&1) for j in range(4)])
        lines.extend([app("assert",bad),"(check-sat)"])
        expected=["sat"]
    else:
        def pack(q,r,s):
            private=sum((r>>(4*j)&15)<<(4*i) for i,(j,_,_) in enumerate(organs))
            feedback=sum((s>>j&1)<<i for i,j in enumerate(local))
            return q|(private<<rwidth)|(feedback<<(rwidth+pwidth))
        vals={pack(*state) for state in states}
        assert len(vals)==len(states) and 0 in vals
        state=[f"q{j}" for j in range(width)]
        x=[f"p{j}" for j in range(4)]
        lines.extend(f"(declare-const {name} Bool)" for name in state+x)
        nstate,bad=step(state,x)
        lines.extend(["(push)",app("assert",app("not",invariant(["false"]*width,vals))),"(check-sat)","(pop)",
                      app("assert",invariant(state,vals)),"(push)",
                      app("assert",app("not",invariant(nstate,vals))),"(check-sat)","(pop)",
                      app("assert",bad),"(check-sat)"])
        expected=["unsat"]*3
    raw=("\n".join(lines)+"\n").encode()
    path.write_bytes(raw)
    answers=subprocess.run([str(Z3),str(path)],check=True,capture_output=True,timeout=5).stdout.decode().split()
    assert answers==expected,(path,answers,expected)
    return dict(verdict=answers[-1],queries=answers,reachable_states=len(states),
                ce=ce,targets=machine.targets(ce),sha256=digest(raw),smt=path.name)


if __name__=="__main__":
    request,channel,prefix,output=sys.argv[1:]
    from pathlib import Path
    channel=int(channel)
    path=Path(output)
    node,channels=load(Path(prefix))
    put(path,certify(Machine(read(Path(request))["machine"]),channels[channel],node,channel,path.with_suffix(".smt2")))


