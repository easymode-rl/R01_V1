from pathlib import Path
import json,random,itertools
D=Path(__file__).resolve().parent
parts=['bottom_glue','slice']
def layout(n):return (2,1) if n=='bottom_glue' else (4,5)
def packed(flag,r):return int(flag)|(r<<1)
def local(n,r,x):
    op=(x&1)*2+((x>>1)&1)
    if n=='bottom_glue':return int(op in (1,2)),0
    if x&4:return 0,0
    link=x>>3&1
    if op==0:return 0,r
    if op==1:return int(r+link>15),(r+link)&15
    if op==2:return int(r<link),(r-link)&15
    return r>>3,((r<<1)|link)&15
def whole(n,r,x):
    mask=(1<<n)-1
    if x&4:return 0
    op=x&3
    raw=(r,r+1,r-1,r<<1)[op]
    return ((raw&mask)<<1)|int(raw<0 or raw>mask)
def read(p):return json.loads(p.read_bytes())
def put(p,v):p.write_text(json.dumps(v,separators=(',',':')),encoding='utf8')