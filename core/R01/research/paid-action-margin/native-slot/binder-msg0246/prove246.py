def build_mealy(a,b,table):
    states=[(0,0)];seen={states[0]:0};edges=[]
    for u,v in states:
        row=[]
        for bit in (0,1):
            (x,na),(y,nb)=a[u][bit],b[v][bit];dest=(na,nb)
            if dest not in seen:seen[dest]=len(states);states.append(dest)
            row.append(((table>>(x|(y<<1)))&1,seen[dest]))
        edges.append(row)
    classes=[0]*len(edges)
    while True:
        codes={};new=[]
        for row in edges:
            pattern=tuple((val,classes[dst]) for val,dst in row)
            new.append(codes.setdefault(pattern,len(codes)))
        if classes==new:return tuple(codes)
        classes=new
