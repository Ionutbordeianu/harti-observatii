"""Aduce jurnalele joburilor actualizare.yml dintr-un interval (numai citire). python aduna.py <de la> <pana la> <dosar>"""
import gzip,json,os,subprocess as sp,sys,time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime as D,timedelta as T
R='repos/Ionutbordeianu/harti-observatii/actions/'; a,b,O=D.fromisoformat(sys.argv[1]),D.fromisoformat(sys.argv[2]),sys.argv[3]
def g(p,js=True):
    for i in range(5):
        r=sp.run(['gh','api',p],capture_output=True)
        if r.returncode==0: return json.loads(r.stdout) if js else r.stdout
        if b'rate limit' in r.stderr+r.stdout: time.sleep(60)
        else: time.sleep(2+3*i)
    return None
L={}
q=a
while q<b:
    e=min(q+T(hours=6),b); k=1
    while True:
        x=g(R+'workflows/actualizare.yml/runs?per_page=100&page=%d&created=%sZ..%sZ'%(k,q.isoformat(),(e-T(seconds=1)).isoformat()))['workflow_runs']; L.update({r['id']:r for r in x}); k+=1
        if len(x)<100: break
    q=e
def f(r):
    p='%s/%d.json'%(O,r['id'])
    if os.path.exists(p): return
    J=g(R+'runs/%d/jobs?per_page=50&filter=all'%r['id'])
    if J is None: return print('LIPSA',r['id'])
    o=[]
    for j in J['jobs']:
        n=j['name'].split()[0]; l=g(R+'jobs/%d/logs'%j['id'],False) if j['conclusion'] in('success','failure') else None
        if l: gzip.open('%s/%d_%s.gz'%(O,r['id'],n),'wb').write(l)
        o.append({k:j[k] for k in('id','name','conclusion','created_at','started_at','completed_at')}|{'pasi':[(s['name'],s['started_at'],s['completed_at'],s['conclusion']) for s in j['steps']],'jurnal':l is not None})
    json.dump({'id':r['id'],'creat':r['created_at'],'sha':r['head_sha'],'event':r['event'],'concluzie':r['conclusion'],'joburi':o},open(p,'w'))
print(len(L)); 
with ThreadPoolExecutor(8) as P: list(P.map(f,L.values()))
print('gata')
