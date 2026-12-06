"""Independent terminal contracts for the sixteen frozen programs."""
from math import gcd

SOURCES=(
    ("remainder","0674","remainder-B"),
    ("additive","0674","additive-B"),
    ("power","0674","power-B"),
    ("gcd","0675","gcd-3"),
    ("divmod","0675","divmod-3"),
    ("fibonacci","0675","fibonacci-3"),
    ("mod-double","0676","mod-double-3"),
    ("divmod-double-a","0677","divmod-double-a-3"),
    ("sawtooth","0677","sawtooth-3"),
    ("fib-unwind","0677","fib-unwind-3"),
    ("square-plus","0672","square-plus-B"),
    ("square-minus","0672","square-minus-B"),
    ("sum-product-minus","0672","sum-product-minus-B"),
    ("input-branch","0673","input-branch-B"),
    ("result-branch","0673","result-branch-B"),
    ("conditional-loop","0673","conditional-loop-B"),
)
COUNTS=(61440,60928,65024,38093,61312,65025,61057,60126,10063,2848)+(65536,)*6


def euclid_steps(a,b):
    if a<b:
        a,b=b,a
    n=0
    while b:
        count,r=divmod(a,b)
        n+=count
        a,b=b,r
    return n-1


def climb(a,b,threshold):
    tick=0
    while max(a,b)<threshold:
        if tick&1: b+=a
        else: a+=b
        tick+=1
    return a,b,tick


def terminal(slot,x,y):
    if slot==0:
        if y<16: return None
        return x%y,y,x//y
    if slot==1:
        if y<18: return None
        n=(255-x+y)//y
        return x+n*y,y,n
    if slot==2:
        if x<2: return None
        a=x
        n=0
        while a<256:
            a*=x
            n+=1
        return a,y,n
    if slot==3:
        if not x or not y: return None
        n=euclid_steps(x,y)
        g=gcd(x,y)
        return (g,g,n) if n<=15 else None
    if slot==4:
        if not y: return None
        q,r=divmod(x,y)
        return (r,q,2*q) if q<=7 else None
    if slot==5:
        return climb(x,y,256) if x and y else None
    if slot in (6,7,8):
        if not y or (slot!=7 and not x) or (slot==8 and y>63): return None
        q,r=divmod(x,y)
        if slot==6 and q>7: return None
        if slot==8:
            if not r: return (0,y,q) if q<=15 else None
            up=max(0,7-r.bit_length())
            crest=r<<up
            down=(crest-32)//y+1
            result=crest-down*y
            return (result,y,q+up+down) if result>=0 and q+up+down<=15 else None
        up=max(0,8-r.bit_length()) if r else 0
        n=(2*q if slot==7 else q)+up
        return (r<<up,q if slot==7 else y,n) if n<=15 else None
    if slot==9:
        if not (1<=x<=63 and 1<=y<=63): return None
        a,b,h=climb(x,y,64)
        n=h+euclid_steps(a,b)
        g=gcd(x,y)
        return (g,g,n) if n<=15 else None
    if slot==10: a=x*x+y
    elif slot==11: a=x*x-y
    elif slot==12: a=(x+y)*x-y
    elif slot==13: a=(x-y if x>=y else x+y)*x
    elif slot==14:
        square=x*x
        a=square-y if square>=256 else square+y
    else:
        assert slot==15
        first=x-y if x>=y else x+y
        a=first-y if first>=y else first+y
    return a&65535,y,4


# Stable numeric ABI loaded by the native table. Operands 0..4 are A,B,x,y,1.
# Sensors are (kind, lhs, rhs, bound) and ops are (engine, destination, lhs, rhs).
GE, ZERO, HIGH, EITHER=1,2,3,4
ADD,SUB,MUL=1,2,3
HOLD=(0,0,0,0)
SCALAR=(HOLD,(ADD,0,0,3),(SUB,0,0,3),(MUL,0,0,2))
DIVMOD=(HOLD,(SUB,0,0,3),(ADD,1,1,4))
MODDOUBLE=(HOLD,(SUB,0,0,3),(ADD,0,0,0))
BORROW=((GE,0,3,0),)
HIGH256=((HIGH,0,0,256),)
COMPARE=((GE,0,1,0),(GE,1,0,0))
LATCHFLAGS=(*BORROW,(ZERO,0,0,0),(HIGH,0,0,128))

WORKBENCHES=(
    (1,BORROW,SCALAR),
    (1,HIGH256,SCALAR),
    (1,HIGH256,SCALAR),
    (1,COMPARE,(HOLD,(SUB,0,0,1),(SUB,1,1,0))),
    (0,BORROW,DIVMOD),
    (1,((EITHER,0,1,256),),(HOLD,(ADD,0,0,1),(ADD,1,1,0))),
    (1,LATCHFLAGS,MODDOUBLE),
    (0,LATCHFLAGS,(*DIVMOD,(ADD,0,0,0))),
    (1,(*BORROW,(ZERO,0,0,0),(HIGH,0,0,32),(HIGH,0,0,64)),MODDOUBLE),
    (1,(*COMPARE,(EITHER,0,1,64)),(HOLD,HOLD,HOLD,(SUB,0,0,1),HOLD,
                                     (ADD,1,1,0),(ADD,0,0,1),(SUB,1,1,0))),
    (1,(),SCALAR),
    (1,(),SCALAR),
    (1,(),SCALAR),
    (1,BORROW,SCALAR),
    (1,HIGH256,SCALAR),
    (1,BORROW,SCALAR),
)
