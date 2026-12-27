import json,gzip,re,statistics as st,collections,os
_,P=json.load(open('perf.json')); G=collections.defaultdict(lambda:collections.defaultdict(list))
for p in P:
    f='log/%d_produse.gz'%p['id']
    if p['concl']!='success' or not os.path.exists(f): continue
    x=gzip.open(f,'rt',errors='replace').read(); b=p['creat'][5:10]+' '+'%02d'%(int(p['creat'][11:13])//6*6)
    for n,s in re.findall(r'(\w+\.py): gata în (\d+) s',x): G[n][b].append(int(s))
B=sorted({b for g in G.values() for b in g}); print('%-22s'%'mediana (max)',*['%-11s'%b for b in B])
for n,g in sorted(G.items(),key=lambda k:-max(map(max,k[1].values()))): print('%-22s'%n,*['%-11s'%('%d (%d) %d'%(st.median(g[b]),max(g[b]),len(g[b])) if b in g else '') for b in B])
