"""1) legătura EUMETNET – anulări, prin regresie de coadă: aceleași porniri, cu și fără așteptarea EUMETNET. 2) descompunerea duratei radarului pe etape."""
import collections,json,statistics as st
from datetime import datetime as D
R,P=json.load(open('perf.json')); z=lambda s:D.fromisoformat(s.replace('Z','')); q=lambda v,p:sorted(v)[min(len(v)-1,int(p*len(v)))]
P=[p for p in P]; P.sort(key=lambda p:p['creat'])
W=[('24.12 06 – 26.12 00',D(2026,12,24,6),D(2026,12,26)),('26.12 00 – 24',D(2026,12,26),D(2026,12,27)),('27.12 00 – 18:30',D(2026,12,27),D(2026,12,28))]
for n,a,b in W:
    X=[p for p in P if a<=z(p['creat'])<b]; c=[p for p in X if p['concl']=='cancelled']; e=[p for p in X if p['eumetnet_n']]; d=[p['durata'] for p in X if p['durata']]
    print('PRODUSE',n,'rulări',len(X),'anulate',len(c),'cu așteptare EUMETNET',len(e),'așteptarea mediană pe rulare afectată',round(st.median([p['eumetnet_s'] for p in e]),0) if e else None,'max',max([p['eumetnet_s'] for p in e],default=0),'durata p95',q(d,.95),'max',max(d))
# fiecare anulare: ce rulare ținea coada?
A=[p for p in P if p['durata']]; leg=collections.Counter(); ex=[]
for p in P:
    if p['concl']!='cancelled': continue
    t=z(p['creat']); a=[k for k in A if z(k['start'])<=z(p['gata'])<=z(k['gata'])]; k=a[0] if a else None
    s='nicio rulare activă găsită' if not k else 'rularea activă aștepta EUMETNET ≥ 200 s' if k['eumetnet_s']>=200 else 'rularea activă fără așteptare EUMETNET'
    leg[s]+=1; ex.append((p['creat'][5:16],k and k['id'],k and k['durata'],k and round(k['eumetnet_s'])))
print('ANULĂRI, rularea care ținea coada:',dict(leg)); print(ex[-8:])
# simularea cozii: un job activ, unul în așteptare; cel nou îl înlocuiește pe cel din așteptare
def coada(f):
    """f(p) = durata; pentru rulările anulate (fără durată) se ia mediana rulărilor scurte"""
    liber=None; ast=None; anul=[]; 
    for p in P:
        t=z(p['creat']).timestamp()+ (8)
        while liber is not None and liber<=t:
            if ast is None: liber=None
            else: liber+=6+f(ast); ast=None
        if liber is None: liber=t+f(p)
        else:
            if ast is not None: anul.append(ast)
            ast=p
    return anul
med=st.median([p['durata'] for p in A])
for n,f in (('durate reale',lambda p:p['durata'] or med),('fără așteptarea EUMETNET',lambda p:(p['durata'] or med)-p['eumetnet_s']),('EUMETNET limitat la 20 s pe adresă',lambda p:(p['durata'] or med)-max(0,p['eumetnet_s']-20*p['eumetnet_n']))):
    a=coada(f); print('SIMULARE',n,'anulări',len(a),'pe zile',dict(collections.Counter(p['creat'][5:10] for p in a)))
print('REAL anulări pe zile',dict(collections.Counter(p['creat'][5:10] for p in P if p['concl']=='cancelled')))
# radarul
E_=[('inițializare și memorii','start','pornit'),('descărcare și procesare volume','pornit','procesate'),('verificare reflectivitate','procesate','vrefl'),('prognoza 0–6 h, îmbinare','vrefl','p06'),('prognoza 0–3 h','p06','p03'),('pluviometre → observație','p03','obs'),('scriere și publicare','obs','publ'),('salvarea stării','publ','gata')]
ok=[o for o in R if o['concl']=='success']; tt=lambda o,k:z(o[k]).timestamp() if k in o else None
for n,a,b in W+[('24 h înainte de PR #36',D(2026,12,25,17,42),D(2026,12,26,17,42)),('24 h după',D(2026,12,26,17,42),D(2026,12,27,17,42))]:
    X=[o for o in ok if a<=z(o['creat'])<b]; print('RADAR',n,'n',len(X),'mediana',st.median([o['durata'] for o in X]),'p95',q([o['durata'] for o in X],.95),'cache MB',st.median([o['cache'] for o in X if 'cache' in o]),'fișiere trimise',st.median([o['fis'] for o in X if 'fis' in o]),'aria %',st.mean([o['aria'] for o in X if 'aria' in o]).__round__(1),'momente>1:',sum(o.get('momente',1)>1 for o in X))
    for e,i,j in E_:
        v=[tt(o,j)-tt(o,i) for o in X if tt(o,i) and tt(o,j)]
        if not v: continue
        print('    %-34s n %4d mediana %6.1f medie %6.1f p95 %6.1f'%(e,len(v),st.median(v),st.mean(v),q(v,.95)))
import numpy as np
X=[o for o in ok if 'aria' in o and o.get('momente',1)==1]; a=np.array([o['aria'] for o in X],float); d=np.array([o['durata'] for o in X],float)
print('CORELAȚIE durată–aria cu precipitații r=%.2f pantă %.2f s la 1%%'%(np.corrcoef(a,d)[0,1],np.polyfit(a,d,1)[0]))
for lo,hi in ((0,3),(3,6),(6,10),(10,15),(15,60)):
    m=(a>=lo)&(a<hi); print('   aria %d–%d %%: n %d, mediana %.0f s'%(lo,hi,m.sum(),np.median(d[m]) if m.any() else float('nan')))
from datetime import timedelta as T
t=np.array([(z(o['creat'])-D(2026,12,24,6)).total_seconds()/3600 for o in X])
for h in range(0,86,6):
    m=(t>=h)&(t<h+6)
    if m.any(): y=[o for o,k in zip(X,m) if k]; print('   %s: n %d durata %.0f aria %.1f publicare %.0f cache %.0f fișiere %.0f sha %s'%((D(2026,12,24,6)+T(hours=h)).strftime('%d.%m %H'),m.sum(),np.median(d[m]),a[m].mean(),np.median([tt(o,'publ')-tt(o,'obs') for o in y if tt(o,'publ')]),np.median([o['cache'] for o in y if 'cache' in o]),np.median([o['fis'] for o in y if 'fis' in o]),sorted({o['sha'] for o in y})))
