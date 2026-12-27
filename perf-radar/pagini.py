import json,subprocess as sp,collections,statistics as st
from datetime import datetime as D,timedelta as T
z=lambda s:D.fromisoformat(s.replace('Z','')); L={}; a=D(2026,12,24,6)
while a<D(2026,12,27,18,30):
    k=1
    while True:
        r=sp.run(['gh','api','repos/Ionutbordeianu/harti-observatii/actions/runs?event=dynamic&per_page=100&page=%d&created=%sZ..%sZ'%(k,a.isoformat(),(a+T(hours=2)-T(seconds=1)).isoformat())],capture_output=True)
        x=json.loads(r.stdout)['workflow_runs']; L.update({q['id']:q for q in x}); k+=1
        if len(x)<100: break
    a+=T(hours=2)
json.dump(list(L.values()),open('pagini.json','w')); V=sorted(L.values(),key=lambda r:r['created_at']); print(len(V),collections.Counter((r['name'],r['conclusion']) for r in V)); 
