"""Publicarea radarului și anulările, din jurnalele rulărilor (numai citire). python analiza.py <dosar cu jurnale>
Ora imaginii = ultimul cadru anunțat de radar_galati.py („Observație radar … HH:MM UTC”, momentul volumului ANM). Ora publicării = „publicat radar”."""
import collections,csv,glob,gzip,json,re,statistics as st,sys
from datetime import datetime as D,timedelta as T
z=lambda s:D.fromisoformat(s.replace('Z','')); L=[json.load(open(p)) for p in glob.glob(sys.argv[1]+'/*.json')]; L.sort(key=lambda r:r['creat'])
t_l=lambda l:D.fromisoformat(l.lstrip('\ufeff')[:26])
def jur(r,n):
    try: return gzip.open('%s/%d_%s.gz'%(sys.argv[1],r['id'],n),'rt',errors='replace').read().splitlines()
    except FileNotFoundError: return []
q=lambda v,p:sorted(v)[min(len(v)-1,int(p*len(v)))]
R=[]; P=[]
for r in L:
    for j in r['joburi']:
        n=j['name'].split()[0]
        if n=='radar':
            x=[l for l in jur(r,'radar') if '36;1m' not in l]; o={'id':r['id'],'creat':r['creat'],'sha':r['sha'][:7],'concl':j['conclusion'],'start':j['started_at'],'gata':j['completed_at'],'durata':(z(j['completed_at'])-z(j['started_at'])).total_seconds(),'asteptare':(z(j['started_at'])-z(r['creat'])).total_seconds()}; m=[]
            def pas(k,rx,ultim=False):
                c=[l for l in x if re.search(rx,l)]
                if c: o[k]=t_l(c[-1] if ultim else c[0])
            pas('pornit','INFO pornit'); pas('procesate','INFO procesate \\d+ momente'); pas('vrefl','INFO verificare reflectivitate',True); pas('p06','prognoza 0–6 h \\(îmbinare'); pas('p03','INFO prognoza 0–3 h: extrap'); pas('pluv','corecția intensității cu pluviometrele: media'); pas('anl','INFO analizor: \\d+ celule'); pas('risc','INFO riscuri 0–6 h',True); pas('obs','INFO Observație radar'); pas('publ','INFO publicat radar'); pas('sfarsit','radar_galati.py: gata')
            for l in x:
                a=re.search(r'Observație radar .*?(\d\d)\.(\d\d)\.(\d{4}) (\d\d):(\d\d) UTC',l)
                if a: o['cadru']=D(int(a[3]),int(a[2]),int(a[1]),int(a[4]),int(a[5]))
                a=re.search(r'INFO procesate (\d+) momente \((\d+) s, ([\d.]+) MB',l)
                if a: o['momente'],o['desc_s'],o['MB']=int(a[1]),int(a[2]),float(a[3])
                a=re.search(r'Precipitații pe (\d+)% din zonă',l)
                if a: o['aria']=int(a[1])
                a=re.search(r'publicat radar \((\d+) fișiere',l)
                if a: o['fis']=int(a[1])
                a=re.search(r'Cache Size: ~(\d+) MB',l)
                if a and 'cache' not in o: o['cache']=int(a[1])
            R.append(o)
        else:
            x=[l for l in jur(r,'produse') if '36;1m' not in l]; e=[(t_l(b)-t_l(a)).total_seconds() for a,b in zip(x,x[1:]) if re.search('lista stațiilor nu poate fi citită',b) and l is not None] if x else []
            P.append({'id':r['id'],'creat':r['creat'],'concl':j['conclusion'],'start':j['started_at'],'gata':j['completed_at'],'durata':(z(j['completed_at'])-z(j['started_at'])).total_seconds() if j['started_at'] and j['conclusion']!='cancelled' else None,'eumetnet_s':sum(e),'eumetnet_n':len(e)})
json.dump([R,P],open('perf.json','w'),default=str)
print('rulări',len(L),L[0]['creat'],L[-1]['creat'],'radar',len(R),collections.Counter(o['concl'] for o in R),'fără publicare',sum('publ' not in o for o in R),'fără cadru',sum('cadru' not in o for o in R))
# imaginile: prima publicare a fiecărui cadru nou
R.sort(key=lambda o:o.get('publ') or z(o['gata'])); ev=[]; ult=None
for o in R:
    if 'publ' in o and 'cadru' in o and (ult is None or o['cadru']>ult): ev.append((o['cadru'],o['publ'],o['id'])); ult=o['cadru']
json.dump([[str(a),str(b),c] for a,b,c in ev],open('imagini.json','w'))
def rap(ev,et):
    dc=[(b[0]-a[0]).total_seconds()/60 for a,b in zip(ev,ev[1:])]; dp=[(b[1]-a[1]).total_seconds()/60 for a,b in zip(ev,ev[1:])]; v=[(p-c).total_seconds()/60 for c,p,_ in ev]; w=[(b[1]-a[0]).total_seconds()/60 for a,b in zip(ev,ev[1:])]
    for n,x in (('interval între imagini (ora ANM)',dc),('interval între publicări',dp),('vârsta la publicare',v),('vârsta maximă pe site, chiar înaintea înlocuirii',w)):
        print('%s | %s | n %d | mediana %.1f | p95 %.1f | max %.1f | >5: %d >10: %d >15: %d'%(et,n,len(x),st.median(x),q(x,.95),max(x),sum(i>5.01 for i in x),sum(i>10.01 for i in x),sum(i>15.01 for i in x)))
rap(ev,'tot')
for d in sorted({e[1].date() for e in ev}): rap([e for e in ev if e[1].date()==d],str(d))
