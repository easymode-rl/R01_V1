"""Versioned threshold-cascade graph and SHA-256-addressed private bank state."""
from functools import lru_cache
from itertools import product
import sys,os

from compose_runtime import D,ARCHIVE,digest,read,install_guard

os.environ.update(R01_CASCADE_W="8",R01_CASCADE_K="16",R01_STUDY_0512_WIDTH="4",
                  R01_TARGET_ARCHIVE=str(ARCHIVE))
sys.path.insert(0,str(D/"lib"))
install_guard()
import cell

PINS=tuple(f"p{i}" for i in range(4))
ROLE23=(8,14,6,2)
SCHEMA="r01.threshold_graph"
VERSION=3


@lru_cache(None)
def bank_entry(component_hash):
    manifest=read(D/"bank/manifest.json")
    if component_hash not in manifest:
        raise ValueError("Unknown bank SHA-256")
    path=D/"bank"/(component_hash+".json")
    raw=path.read_bytes()
    if digest(raw)!=component_hash:
        raise ValueError("Component SHA-256 mismatch")
    entry=read(path)
    if entry["format"]!=1 or len(entry["feedback_bits"])!=4:
        raise ValueError("Unsupported bank component format")
    if any(key[2] or key[3] or key[8] for chain in entry["chains"] for _,key in chain):
        raise ValueError("Unsupported dormant or feedback weights in component")
    return entry


def source_names(upstream=0):
    return (*PINS,*(f"brick{i+1}_out" for i in range(upstream)))


def port_indices(node,index):
    names=source_names(index)
    return tuple(names.index(p) for p in node["input_pins"])


def candidates(locked=(),allow_serial=False):
    """Enumerate the full legal next-node domain without task knowledge."""
    taken={n["component_hash"] for n in locked}
    wires=source_names(len(locked)) if allow_serial else PINS
    options=[[*locked,{"component_hash":h,"input_pins":[a,b]}]
             for h in sorted(read(D/"bank/manifest.json")) if h not in taken
             for a,b in product(wires,repeat=2)]
    return options if locked else [[]]+options


def graph(wiring,chains):
    bank_nodes=[dict(id=f"brick{i+1}_out",type="bank_component",**node,initial_state="zero")
                for i,node in enumerate(wiring)]
    nodes=[]
    sources=[*PINS,*(node["id"] for node in bank_nodes)]
    outputs={}
    for j,chain in enumerate(chains):
        root=None
        for i,(op,key) in enumerate(chain):
            name=f"y{j}_cell{i}"
            nodes.append(dict(id=name,type="threshold",threshold=key[9],
                              weights={p:key[k] for k,p in enumerate(sources) if key[k]},
                              feedback_weight=key[8]))
            if i:
                gate=f"y{j}_bind{i}"
                nodes.append(dict(id=gate,type="role23",input_pins=[root,name],truth_table=op))
                root=gate
            else:
                root=name
        outputs[f"y{j}"]=root
    return dict(format=SCHEMA,version=VERSION,inputs=list(PINS),bank_nodes=bank_nodes,nodes=nodes,outputs=outputs)


def require(condition,reason):
    if not condition:
        raise ValueError(reason)


def decode(doc):
    """Validate the supported graph and compile its source names into native pins."""
    require(doc.get("format")==SCHEMA and doc.get("inputs")==list(PINS)
            and doc.get("version") in (1,2,VERSION),"Unsupported circuit schema or external inputs")
    if doc["version"]==1:
        parts=[n for n in doc["nodes"] if n["type"]=="bank_component"]
        policy=[n for n in doc["nodes"] if n["type"]!="bank_component"]
    else:
        parts=doc["bank_nodes"]
        policy=doc["nodes"]
    entries={node["id"]:node for node in policy}
    names={part["id"] for part in parts}
    require(len(entries)==len(policy) and len(names)==len(parts) and
            not (set(entries)&names or (set(entries)|names)&set(PINS)),"Duplicate node identifier")
    require(len(PINS)+len(parts)<=8,"Bank graph exceeds current external-plus-bank pin width")
    require(len({part["component_hash"] for part in parts})==len(parts),"Repeated component")
    sources=list(PINS)
    used=set()
    wiring=[]
    for i,part in enumerate(parts):
        ports=part["input_pins"]
        allowed=source_names(i) if doc["version"]>=3 else PINS
        if doc["version"]>=3:
            require(part["id"]==f"brick{i+1}_out","Invalid bank output identifier")
        require(part["type"]=="bank_component" and len(ports)==2 and all(p in allowed for p in ports),
                "Invalid primitive port wiring")
        require(part["initial_state"]=="zero","Primitive must start at zero")
        bank_entry(part["component_hash"])
        wiring.append({name:part[name] for name in ("component_hash","input_pins")})
        sources.append(part["id"])

    def threshold(name):
        require(name not in used,"Cycle or shared threshold in cascade")
        used.add(name)
        unit=entries[name]
        require(unit["type"]=="threshold" and set(unit["weights"])<=set(sources),"Invalid threshold inputs")
        row=[unit["weights"].get(p,0) for p in sources]
        row += [0]*(8-len(row))+[unit["feedback_weight"],unit["threshold"]]
        require(all(type(v) is int and -8<=v<=8 for v in row[:9]) and
                type(row[9]) is int and -64<=row[9]<=64,"Invalid threshold coefficients")
        return row

    def chain(name,depth=0):
        if name is None:
            return []
        require(name in entries and name not in used and depth<16,"Invalid cascade topology")
        unit=entries[name]
        if unit["type"]=="threshold":
            return [[-1,threshold(name)]]
        require(unit["type"]=="role23" and unit["truth_table"] in ROLE23,"Invalid Role #23 binder")
        used.add(name)
        left,right=unit["input_pins"]
        prior=chain(left,depth+1)
        require(bool(prior),"Missing left binder input")
        return prior+[[unit["truth_table"],threshold(right)]]

    require(set(doc["outputs"])=={"y0","y1"},"Invalid output names")
    channels=[chain(doc["outputs"][f"y{j}"]) for j in range(2)]
    require(used==set(entries),"Unused or unknown graph nodes")
    return wiring,channels


def load(path):
    doc=read(path)
    return decode(doc)


def bank_step(component_hash):
    return bank_table(component_hash)


@lru_cache(None)
def bank_table(component_hash):
    entry=bank_entry(component_hash)
    table=[]
    for state in range(16):
        for symbol in range(4):
            bits=[cell.predict(chain,[symbol|(state<<4)]) for chain in entry["chains"]]
            following=sum(bits[i]<<j for j,i in enumerate(entry["feedback_bits"]))
            table.append((following,bits[0]))
    return tuple(table)


def lower_primitives(nodes):
    return [(bank_table(node["component_hash"]),port_indices(node,i)) for i,node in enumerate(nodes)]


def prepare_word(primitives,state,word):
    following=0
    packed=word
    for i,(table,(a,b)) in enumerate(primitives):
        symbol=(packed>>a&1)|((packed>>b&1)<<1)
        nxt,out=table[((state>>(4*i)&15)<<2)|symbol]
        following |= nxt<<(4*i)
        packed |= out<<(len(PINS)+i)
    return following,packed


def lesson(prepared,node,channel,screen=False):
    words=[]
    labels=[]
    primitives=lower_primitives(node)
    for trajectory in prepared:
        state=0
        prefix=[]
        for word,y in zip(trajectory["inputs"],trajectory["targets"],strict=True):
            state,p=prepare_word(primitives,state,word)
            prefix.append(p)
            words.append([p] if screen else prefix.copy())
            labels.append(y>>channel&1)
    return words,labels


