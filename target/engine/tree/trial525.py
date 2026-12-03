def channel(p,c):
    return dict(p,i=4*p['i']+c,y=[(word>>c)&1 for word in p['y']],bits=1)
