import json,collections,glob,os
print("DG|",[ (p,os.path.getsize(p)) for p in ("arhiva_orara.json","_stare/arhiva_orara.json") if os.path.exists(p)])
S=json.load(open("_stare/arhiva_orara.json")); C=collections.defaultdict(collections.Counter)
for s,x in S.items():
    for t,r in x.items(): C[t[:10]][("len",len(r))]+=1; C[t[:10]][("P",len(r)>4 and r[4] is not None)]+=1
for z in sorted(C): print("DG|",z,dict(C[z]))
t=open("_stare/data/stations.js").read(); I=[str(s[0]) for s in json.loads(t[t.index("{"):].strip().rstrip(";"))["st"]]; print("DG|",len(I),len(S),len(set(I)&set(S)),sorted(set(S)-set(I))[:5]); k=sorted(S)[3]; print("DG|",k,sorted(S[k].items())[-3:],sorted(S[k].items())[:2])
