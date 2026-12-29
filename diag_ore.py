import json,collections,glob,os
print("DG|",[ (p,os.path.getsize(p)) for p in ("arhiva_orara.json","_stare/arhiva_orara.json") if os.path.exists(p)])
S=json.load(open("_stare/arhiva_orara.json")); C=collections.defaultdict(collections.Counter)
for s,x in S.items():
    for t,r in x.items(): C[t[:10]][("len",len(r))]+=1; C[t[:10]][("P",len(r)>4 and r[4] is not None)]+=1
for z in sorted(C): print("DG|",z,dict(C[z]))
t=open("_stare/data/stations.js").read(); I=[str(s[0]) for s in json.loads(t[t.index("{"):].strip().rstrip(";"))["st"]]; print("DG|",len(I),len(S),len(set(I)&set(S)),sorted(set(S)-set(I))[:5]); k=sorted(S)[3]; print("DG|",k,sorted(S[k].items())[-3:],sorted(S[k].items())[:2])
import sys; sys.path.insert(0,'_proba'); import numpy as np, zilnic as z; from datetime import datetime as D, timedelta as T
A=z.zilnic(S,lambda *a:None); R={}; 
for (s,t),v in A.items(): R.setdefault((t-T(hours=24)).strftime("%Y-%m-%d"),{})[s]=v          # fereastra aleasă a fost +24 h
for d in sorted(R): print("DZ| data",d,"zilnic: medie %.2f, ≥1 mm %d din %d"%(np.mean(list(R[d].values())),sum(v>=1 for v in R[d].values()),len(R[d])))
W=json.load(open("_stare/drumuri_date/wis2/arhiva.json")); print("DZ| WIS2", len(W), str(next(iter(W[max(W)].items())))[:300])
for d in range(17,30):
    for h0 in (0,6,12,18):
        k=["2026-12-%02dT%02d"%(d,h0+i) for i in range(6)]; v=[[S[s].get(q) for q in k] for s in S if s!='_ploaie']; v=[sum(r[4] for r in x) for x in v if all(r and len(r)<=9 and len(r)>4 and r[4] is not None for r in x)]
        print("DZ| orar 12-%02d %02d–%02d: stații complete %d, medie %.2f, maxim %.1f"%(d,h0,h0+5,len(v),np.mean(v) if v else -1,max(v,default=-1)))
