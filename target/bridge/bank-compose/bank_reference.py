"""Generic reset-state-zero, four-input, two-output Mealy lesson."""
from functools import lru_cache


class Machine:
    def __init__(self,rows):
        if not isinstance(rows,list) or not 1<=len(rows)<=256:
            raise ValueError("machine must contain 1 to 256 states")
        size=len(rows)
        for row in rows:
            if not isinstance(row,list) or len(row)!=16:
                raise ValueError("machine rows must cover all 16 input words")
            for edge in row:
                if (not isinstance(edge,list) or len(edge)!=2 or any(type(x) is not int for x in edge)
                    or not 0<=edge[0]<size or not 0<=edge[1]<4):
                    raise ValueError("edges are [next_state, packed_output] with valid states and two output bits")
        self.rows=rows

    def step(self,q,word):
        return self.rows[q][word] if q<len(self.rows) else (0,0)

    def targets(self,words):
        outputs=[]
        q=0
        for word in words:
            q,y=self.step(q,word)
            outputs.append(y)
        return outputs


def programs(rows,required=True,tick_limit=16383):
    if not isinstance(rows,list) or (required and not rows):
        raise ValueError("programs must be a list of input histories")
    count=0
    for row in rows:
        if not isinstance(row,list) or not row or any(type(v) is not int or not 0<=v<16 for v in row):
            raise ValueError("each input history must contain four-bit words")
        count+=len(row)
    if count>tick_limit:
        raise ValueError("programs exceed the current tick limit")
    return rows


def seed(value):
    if type(value) is not int or not 1<=value<=2147481000:
        raise ValueError("seed must be an integer in [1, 2147481000]")
    return value
