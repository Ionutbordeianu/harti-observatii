"""Când devine vizibilă imaginea: prima desfășurare GitHub Pages reușită, pornită după publicare. Plus: dublarea calculului de riscuri în modul WIS2."""
import json,gzip,re,statistics as st,collections
from datetime import datetime as D
z=lambda s:D.fromisoformat(s.replace('Z','')); q=lambda v,p:sorted(v)[min(len(v)-1,int(p*len(v)))]
ev=[(z(a),z(b),c) for a,b,c in json.load(open('imagini.json'))]; V=sorted((z(r['created_at']),z(r['updated_at']),r['conclusion']) for r in json.load(open('pagini.json')))
o=[]
for c,p,_ in ev:
    k=[u for a,u,s in V if s=='success' and a.timestamp()>=p.timestamp()-8]
    if k: o.append((c,min(k)))
# o imagine mai nouă poate deveni vizibilă odată cu cea dinainte: se numără momentele distincte de schimbare
m={}
for c,u in o: m[u]=max(c,m.get(u,c))
m=sorted((u,c) for u,c in m.items()); n=[]; 
for u,c in m:
    if not n or c>n[-1][1]: n.append((u,c))
def rap(n,et):
    i=[(b[0]-a[0]).total_seconds()/60 for a,b in zip(n,n[1:])]; v=[(u-c).total_seconds()/60 for u,c in n]; w=[(b[0]-a[1]).total_seconds()/60 for a,b in zip(n,n[1:])]
    for t,x in (('interval între schimbările vizibile',i),('vârsta la apariție',v),('vârsta maximă',w)): print('%s | %s | n %d | mediana %.1f | p95 %.1f | max %.1f | >5: %d >10: %d >15: %d'%(et,t,len(x),st.median(x),q(x,.95),max(x),sum(k>5.01 for k in x),sum(k>10.01 for k in x),sum(k>15.01 for k in x)))
rap(n,'84 h'); [rap([x for x in n if str(x[0].date())==d],d) for d in ('2026-12-24','2026-12-25','2026-12-26','2026-12-27')]
print('imagini publicate',len(ev),'momente vizibile',len(n)); g=sorted(((b[0]-a[0]).total_seconds()/60,str(a[0]),str(b[0])) for a,b in zip(n,n[1:])); print(g[-6:])
R,_=json.load(open('perf.json')); G=collections.defaultdict(list); tl=lambda s:z(s).timestamp()
for r in R:
    if r['concl']!='success' or 'p03' not in r or 'obs' not in r: continue
    x=gzip.open('log/%d_radar.gz'%r['id'],'rt',errors='replace').read(); G[len(re.findall('INFO riscuri 0–6 h: analiza',x)),r['creat']>='2026-12-26T14:00'].append((tl(r['obs'])-tl(r['p03']),r['durata']))
for k,v in sorted(G.items()): print('riscuri calculate de',k[0],'ori; după activarea WIS2:',k[1],'n',len(v),'etapa mediană %.1f s'%st.median(a for a,_ in v),'job %.0f s'%st.median(b for _,b in v))
