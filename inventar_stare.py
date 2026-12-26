import os,glob,json,collections,re,sys
def P(*a): print("INV|",*a,flush=True)
for d,_,F in os.walk("."):
    if ".git" in d or not F or d.count("/")>4: continue
    s=sum(os.path.getsize(os.path.join(d,f)) for f in F); g=collections.Counter(re.sub(r"\d{4,}","#",re.sub(r"\d{4}-\d\d-\d\dT\d\d","@",f)) for f in F)
    if s>2e4 : F.sort(); P(d,len(F),"%.1f MB"%(s/1e6),dict(g.most_common(12)),F[0],F[-1])
A=json.load(open("arhiva_orara.json")); T=sorted({t for s in A.values() for t in s}); P("arhiva orara",len(A),T[0],T[-1],len(T)); 
c=collections.Counter(t[:10] for s in A.values() for t,r in s.items() if len(r)>4 and r[4] is not None); P("ploaie/zi",sorted(c.items())); c=collections.Counter(t[:10] for s in A.values() for t,r in s.items() if len(r)>4 and (r[4] or 0)>=1); P("ploaie>=1/zi",sorted(c.items())); c=collections.Counter(t[:10] for s in A.values() for t,r in s.items() if len(r)>4 and (r[4] or 0)>=.1); P(">=0.1",sorted(c.items()))
