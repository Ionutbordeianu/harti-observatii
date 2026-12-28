"""Ce s-ar fi întâmplat cu PR #42 (lista stațiilor ≤ 20 s la fiecare adresă) și cu un job EUMETNET separat; plus vechimea copiei folosite de verificare."""
exec(open('cauze.py').read().split('# radarul')[0].replace('print(','(lambda *a:None)('))
for n,f in (('real',lambda p:p['durata'] or med),('PR #42',lambda p:(p['durata'] or med)-max(0,p['eumetnet_s']-20*p['eumetnet_n'])),('EUMETNET în job separat',lambda p:(p['durata'] or med)-p['eumetnet_s']),('separat și drumuri.py în paralel: jumătate din rest',lambda p:((p['durata'] or med)-p['eumetnet_s'])/ (2 if (p['durata'] or med)-p['eumetnet_s']>600 else 1))):
    a=coada(f); d=sorted((f(p),p['creat'][5:16]) for p in P)[-3:]; print(n,'| anulări',len(a),'| pe 27.12',sum(p['creat'][5:10]=='12-27' for p in a),'| cele mai lungi',[(round(x),t) for x,t in d])

# PR #42 @ 92e1b0f: în plus, o încercare lungă de cel mult 60 s la 1, 2, 3, 3… ore, cât timp serviciul nu răspunde
urm={}; import datetime as _d
tt=lambda p:_d.datetime.fromisoformat(p['creat'].replace('Z','+00:00')).timestamp(); k=0; nx=0
for p in sorted(P,key=lambda p:p['creat']):
    if p['eumetnet_n'] and p['eumetnet_s']>=20*p['eumetnet_n'] and p['durata'] and tt(p)>=nx: urm[p['creat']]=60; k+=1; nx=tt(p)+3600*(1,2,3)[min(k,3)-1]
f=lambda p:(p['durata'] or med)-max(0,p['eumetnet_s']-20*p['eumetnet_n'])+urm.get(p['creat'],0); a=coada(f); print('PR #42 cu încercarea lungă | anulări',len(a),'| pe 27.12',sum(p['creat'][5:10]=='12-27' for p in a),'| încercări lungi',len(urm))
