import json,gzip,re,statistics as st,collections
from datetime import datetime as D
R,_=json.load(open('perf.json')); S={False:collections.defaultdict(list),True:collections.defaultdict(list)}; A={}
for r in R:
    if r['concl']!='success' or not('2026-12-25T18'<=r['creat']<'2026-12-27T12') : continue
    a=r['creat']>='2026-12-26T14:30'
    if '2026-12-26T14:00'<=r['creat']<'2026-12-26T14:30': continue
    x=[l.lstrip('\ufeff') for l in gzip.open('log/%d_radar.gz'%r['id'],'rt',errors='replace') if ' INFO ' in l and '36;1m' not in l]; ok=False; p=None
    for l in x:
        t=D.fromisoformat(l[:26]).timestamp(); k=re.sub(r'[\d.,:–…+-]+','#',re.sub(r'\(.*?\)','',l.split(' INFO ')[1]))[:52]
        if p and ok: S[a][p[1]+' → '+k].append(t-p[0])
        if k.startswith('prognoza # h: extrap') or 'extrapolare lagrang' in k: ok=True
        if k.startswith('Observație radar'): ok=False
        p=(t,k)
    A[r['id']]=a
n={k:sum(v==k for v in A.values()) for k in S}; print(n)
T={k for s in S.values() for k in s}
def me(s,k,n): return sum(s.get(k,[]))/n
for k in sorted(T,key=lambda k:-abs(me(S[True],k,n[True])-me(S[False],k,n[False])))[:14]: print('%+6.1f s/rulare | înainte %.1f (în %d) | după %.1f (în %d) | %s'%(me(S[True],k,n[True])-me(S[False],k,n[False]),me(S[False],k,n[False]),len(S[False].get(k,[])),me(S[True],k,n[True]),len(S[True].get(k,[])),k))
