"""One isolated search. All acting elections use the loaded native R01 roles."""
import ctypes as ct
import json, os, sys
from pathlib import Path
from time import perf_counter,process_time
from contextlib import nullcontext

def save(path,value):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value,separators=(',',':'),allow_nan=False),encoding='utf8')
    os.replace(tmp,path)

def work(slot,folder,request,width,index,start,cap,ready,first,latest,record,carry):
    ready.wait()
    def exhausted_start():
        if first.get_obj().value>=0 or perf_counter()-start>=cap-.24:
            save(folder/f'{index}.json',dict(skipped=True,reason='Cancelled or exhausted during worker initialization'))
            os._exit(0)
    exhausted_start()
    sys.path.insert(0,str(slot/'cegis-msg0300'))
    import trial300
    from trial300 import live,scoring,t
    from setup292 import bind
    from probe288 import B,U,I
    from parallel_scalar import segment
    from word_adapter import DecisionStream
    from run274 import checker
    exhausted_start()
    lib,_=live.load_native_executor(live.IDE/'windows/native/rbc_sparse_executor.dll')
    motor=live.Motor(lib);api,owner=bind(lib,motor)
    for name,outs in [('grade',[U,I]),('neighbors',[U,U,I])]:
        func=getattr(api,name);func.restype=None
        func.argtypes=[U,ct.POINTER(B),ct.POINTER(I),ct.POINTER(B),I]+[ct.POINTER(k) for k in outs]
    scoring.dll=api
    t.lib=lib;t.apis={'A':api};t.model=t.tab=None
    words,answers,spec,roots,ids,starter,motor_seed,stream,start_hash=request
    labels=sum((y&1)<<i for i,y in enumerate(answers))
    t.public=[dict(words=words,labels=labels,start=starter,motor=motor_seed,stream_seed=stream,start_hash=start_hash)]
    exhausted_start()
    def publish(k,score):
        # A single naturally aligned 64-bit write publishes a coherent score/key
        # on the project's 64-bit Windows runtime. There is one writer per slot.
        latest[index]=((score+1)<<49)|k
    def clock():
        return float('inf') if first.get_obj().value>=0 else perf_counter()-start
    def claim(k,proof):
        # Persist proof and identity before notifying peers, including on forced cleanup.
        save(folder/f'proof-{index}.json',dict(key=k,proof=proof))
        with first.get_lock():
            if first.value<0 and perf_counter()-start<=cap:first.value=index
    limit=max(0.,cap-min(.18,cap*.12)) if cap!=float('inf') else sys.float_info.max
    with ((folder/f'{index}.bin').open('xb') if record else nullcontext(None)) as f:
        if width==1:
            begin=process_time()
            verify=checker(spec)
            exhausted_start()
            carried=[]
            def compare(model):
                proof,answer=verify(model)
                if carry and proof['witness'] is not None:
                    carried.append(dict(proof=proof,expected=answer))
                    save(folder/f'carry-{index}.json',carried)
                return proof,answer
            part,_=segment(0,api,roots,ids,words,answers,limit,clock,compare,publish,claim,DecisionStream(f))
            part.update(choice=None,incoming=0,cpu_s=process_time()-begin)
        else:
            import parallel_word as engine
            engine.api=api;engine.control=live.Restless(lib,1);engine.publish=publish;engine.claim=claim
            part=engine.search(dict(w=words,y=answers),roots,stream,spec,list(range(width)),list(range(4,4-width,-1)),
                               clock,limit,[],DecisionStream(f))
    save(folder/f'{index}.json',part)
    # The process owns no outstanding children or open trace streams here.
    # Exit immediately after durable metadata, including on cooperative cancel.
    os._exit(0)
