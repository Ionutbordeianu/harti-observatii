import sys,json,collections
def cit(f):
    X=collections.defaultdict(dict)
    for l in open(f,errors='replace'):
        if l.startswith('VZB|'): _,n,i,x=l.rstrip('\n').split('|',3) ; X[n][int(i)]=x
    return {n:''.join(v[i] for i in range(len(v))) for n,v in X.items()}
