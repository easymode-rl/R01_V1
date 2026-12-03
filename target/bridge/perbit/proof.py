from core import *
def proof(chain,c,folder,until=None,exclude=(),full=None):
 # Tracking the exam-prefix trie permits the shortest previously unseen
 # distinguishing word even when every shorter counterexample is already stored.
 if full is None:full=ARM=='B'
 t=ref();advance=stepper(chain);trie=[{}];term=set()
 for w in exclude:
  at=0
  for x in w:
   if x not in trie[at]:trie[at][x]=len(trie);trie.append({})
   at=trie[at][x]
  term.add(at)
 start=(0,0,0);prev={start:None};states=[start];word=None
 for q,s,node in states:
  if until is not None and time.perf_counter()>=until:return dict(verdict='unknown')
  for x,(y,next_s) in enumerate(t[s]):
   dest_node=trie[node].get(x,-1) if node>=0 else -1
   r,b=advance(q,x)
   if ((y|(next_s<<1))!=r if full else y!=b) and dest_node not in term:
    at=(q,s,node);word=[x]
    while prev[at] is not None:at,z=prev[at];word.append(z)
    word.reverse();break
   dest=(r,next_s,dest_node)
   if dest not in prev:prev[dest]=((q,s,node),x);states.append(dest)
  if word is not None:break
 if exclude and word is None:
  return proof(chain,c,folder,until,full=full)
 n=W
 Q=f'(_ BitVec {n})';X=f'(_ BitVec {M})';key=None
 lines=[];base=[bb('x',j) for j in range(M)]+['false']*(4-M)+[bb('q',j) for j in range(1,n)]
 def expr(weights,pins):
  lits=[p if v>0 else f'(not {p})' for p,v in zip(pins,weights[:-1]) for _ in range(abs(v))]
  need=1+weights[-1]+sum(-v for v in weights[:-1] if v<0)
  return 'true' if need<=0 else 'false' if need>len(lits) else f'((_ at-least {need}) '+' '.join(lits)+')'
 bs=[]
 for j,channel in enumerate(chain):
  last=None
  for i,(op,weights) in enumerate(channel):
   assert weights[8]==0
   term=expr(weights[:8]+weights[9:],base)
   if op!=-1:
    term={8:f'(and {last} {term})',14:f'(or {last} {term})',6:f'(xor {last} {term})',2:f'(and {last} (not {term}))'}[op]
   name=f'b{j}c{i}'
   lines.append(f'(define-fun {name} ((q {Q})(x {X})) Bool {term})');last=f'({name} q x)'
  bs.append(f'(ite {last} #b1 #b0)')
 packed='(concat '+' '.join(bs[::-1])+')';act=bb('q',3 if False else 0)
 lines.extend([f'(define-fun nxt ((q {Q})(x {X})) {Q} {packed})',f'(define-fun act ((q {Q})) Bool {act})'])
 width=max(1,(len(t)-1).bit_length());T=f'(_ BitVec {width})';zero=bv(0,width)
 for name,k,typ in [('target',0,'Bool'),('advance',1,T)]:
  vals=[lut([str(bool(e[k])).lower() if k==0 else bv(e[k],width) for e in row],'x',M) for row in t];vals+=vals[:1]*((1<<width)-len(vals));lines+=[f'(define-fun {name} ((s {T})(x {X})) {typ} '+lut(vals,'s',width)+')']
 if full:
  vals=[lut([bv(y|(r<<1),5) for y,r in row],'x',M) for row in t];vals+=vals[:1]*((1<<width)-len(vals))
  lines.append(f'(define-fun want ((s {T})(x {X})) {Q} '+lut(vals,'s',width)+')')
 def mismatch(q,s,x):
  return f'(distinct {q} (want {s} {x}))' if full else f'(xor (act {q}) (target {s} {x}))'
 if word:
  q=bv(0,n);s=zero;a=0
  for j,x in enumerate(word):
   Xv=bv(x,M);lines+=[f'(define-fun q{j} () {Q} (nxt {q} {Xv}))',f'(define-fun s{j} () {T} (advance {s} {Xv}))'];prior=s;q=f'q{j}';s=f's{j}';label,a=t[a][x]
  if full:label|=a<<1
  lines+=[f'(assert {mismatch(q,prior,Xv)})','(check-sat)']
 else:
  lines=['(set-option :fp.engine spacer)']+lines+[f'(declare-rel R ({Q} {T}))',f'(declare-var q {Q})',f'(declare-var x {X})',f'(declare-var s {T})','(declare-rel bad ())',f'(rule (R {bv(0,n)} {zero}))','(rule (=> (R q s) (R (nxt q x) (advance s x))))',f"(rule (=> (and (R q s) {mismatch('(nxt q x)','s','x')}) bad))",'(query bad)'];label=None
 raw=('\n'.join(lines)+'\n').encode();h=hashlib.sha256(raw).hexdigest();folder.mkdir(exist_ok=True,parents=True);(folder/(h+'.smt2')).write_bytes(raw)
 try:v=subprocess.run([str(cell.Z3),'-in'],input=raw,capture_output=True,check=True,timeout=60 if until is None else max(.001,until-time.perf_counter())).stdout.decode().strip()
 except subprocess.TimeoutExpired:return dict(verdict='unknown')
 assert v==('sat' if word else 'unsat'),v
 return dict(verdict=v,w=word or [],label=label,sha256=h)
