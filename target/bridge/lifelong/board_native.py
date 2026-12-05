"""Native playback with explicit counters for both router levels and all skills."""
import ctypes as ct
import os
from statistics import median

from plant import (HERE, TARGET, WIDTH, bus, load_library, outside, plant_transition,
                   previous, put, read, reset, router_pins, score_tick, sha, skill_step, tables)
from board_search import DLL, Native, U, W

def route(key,p,top,shelves,mode):
    top=0 if mode==3 else previous.features(key[0],6,10,top,p)
    shelf=top&7
    width=10 if shelf==7 else 8
    shelves[shelf]=0 if mode==4 else previous.features(key[shelf+1],6,width,shelves[shelf],p&((1<<width)-1))
    return top,shelf,8*shelf+(shelves[shelf]&7)

def mission(key,models,row,mode,stages=4):
    top=0
    shelves=[0]*8
    calls=[0]*73
    path=[]
    cleared=[]
    total=100
    for env in row[:stages]:
        plant=reset(env,row)
        initial=router_pins(bus(env,plant,outside(env,0,row)))
        top,shelf,address=route(key,initial,top,shelves,mode)
        calls[64]+=int(mode!=3)
        calls[65+shelf]+=int(mode!=4)
        model=models[address]
        local=progress=0
        for age in range(32):
            x=outside(env,age,row)
            local=skill_step(model,local,bus(env,plant,x))
            for j in (range(64) if mode==2 else (address,)):
                calls[j]+=1
            action=(local>>model["action_shift"])&((1<<model["action_bits"])-1)
            plant,bad,pick,goal=plant_transition(env,plant,x,action)
            points,progress,done=score_tick(env,age,bad,pick,goal,progress)
            total+=points
            val=plant|(bad<<4)|(pick<<5)|(goal<<6)
            path.append(val|(action<<9)|(address<<11)|(local<<17)|(env<<23)|(int(done)<<25)|
                        (int(age==0)<<26)|(shelf<<27))
            if done:
                cleared.append(env)
                break
            if bad or age==31:
                return cleared,total,path,calls
    return cleared,total,path,calls

class Network(ct.Structure):
    _fields_=[(k,ct.c_size_t) for k in ("n","m")]+[(k,ct.c_void_p) for k in
                 ("th","ro","rs","rw","io","ii","iw")]

class Skill(ct.Structure):
    _fields_=[(k,ct.c_uint) for k in ("first","second","projection","input_width","tap","bits")]

def from_rows(lib,rows,weights):
    from addressable_recurrent_memory import NativeSparseNetwork
    from shadow_chooser import sparse_args
    n=len(rows)
    p=len(rows[0])-1
    net=NativeSparseNetwork(lib,dict(thresholds=[r[-1] for r in rows],weights=weights,
                                    input_weights=list(zip(*(r[:-1] for r in rows)))))
    args=sparse_args(net)
    return net,args,Network(n,p,*[ct.cast(x,ct.c_void_p) for x in args])

def serial_rows(weights,m,n):
    stride=m+n+1
    rows=[weights[i:i+stride] for i in range(0,len(weights),stride)]
    assert len(rows)==n
    return [r[:m]+r[-1:] for r in rows],[r[m:-1] for r in rows]

def assemble(lib,key,models):
    keep=[]
    for i in range(9):
        keep.append(from_rows(lib,*serial_rows(key[i],10 if i in (0,8) and len(key[i])==102 else 8,6)))
    dispatch=[]
    for m in models:
        first=len(keep)
        n=m["inputs"]
        w=m["weights"]
        if m["kind"]=="coupled":
            keep.append(from_rows(lib,*serial_rows(w,n,m["cells"])))
            second=0
        else:
            boundary=3*(n+4)
            features=[w[i:i+n+4] for i in range(0,boundary,n+4)]
            keep.append(from_rows(lib,features,[[0]*3 for _ in range(3)]))
            layers=[w[i:i+n+7] for i in range(boundary,len(w),n+7)]
            second=len(keep)
            keep.append(from_rows(lib,[r[:n]+r[n+3:] for r in layers],[r[n:n+3] for r in layers]))
        projection=[11 if pin==9 and m["address"]!=TARGET else pin for pin in m["projection"]]+[15]*3
        packed=sum(p<<(4*i) for i,p in enumerate(projection[:3]))
        dispatch.append(Skill(first,second,packed,n,m["action_shift"],m["action_bits"]))
    return keep,(Network*len(keep))(*(r[2] for r in keep)),(Skill*64)(*dispatch)

def measure(lib,table,key,models,mode,sealed,stages=4):
    simulated=[mission(key,models,row,mode,stages) for row in sealed]
    expected=[x for _,_,path,_ in simulated for x in path+[2**32-1]*(128-len(path))]
    counts=[sum(t[3][i] for t in simulated) for i in range(73)]
    _,nets,slots=table
    matrix=(U*(len(sealed)*WIDTH))(*[x for row in sealed for x in row])
    out=(ct.c_uint32*len(expected))()
    calls=(ct.c_uint64*73)()
    sensor,world=tables()
    pins,edges=(W*len(sensor))(*sensor),(W*len(world))(*world)
    rollout=DLL.rollout
    rollout.argtypes=[ct.c_void_p,ct.POINTER(Network),ct.POINTER(Skill),ct.c_int,
                        ct.POINTER(U),ct.POINTER(W),ct.POINTER(W),ct.c_uint,ct.c_uint,
                      ct.POINTER(ct.c_uint32),ct.POINTER(ct.c_uint64)]
    k32=ct.WinDLL("kernel32")
    k32.GetCurrentThread.restype=ct.c_void_p
    k32.QueryThreadCycleTime.argtypes=[ct.c_void_p,ct.POINTER(ct.c_uint64)]
    thread,ctr=k32.GetCurrentThread(),ct.c_uint64()
    def clock():
        assert k32.QueryThreadCycleTime(thread,ct.byref(ctr))
        return ctr.value
    ticks=sum(len(a[2]) for a in simulated)
    samples=[]
    for j in range(13):
        begin=clock()
        assert rollout(lib.rbc_sparse_step,nets,slots,mode,matrix,pins,edges,len(sealed),stages,out,calls)==0
        end=clock()
        assert list(out)==expected and list(calls)==counts
        if j:
            samples.append((end-begin)/ticks)
    return dict(wins=sum(len(x[0])==stages for x in simulated),
                by_stage=[sum(i in x[0] for x in simulated) for i in range(stages)],
                ticks=ticks,trace=list(out),calls=counts[:64],top_calls=counts[64],shelf_calls=counts[65:],
                cycles=median(samples),samples=samples,
                mean_cells=(sum(x*m["cells"] for x,m in zip(counts,models))+6*sum(counts[64:]))/ticks)
