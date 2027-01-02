# NOWCAST PRO 2027: protocolul 1, prognoza 0–8 ore

Scris pe 29.12.2026, înaintea oricărui scor comparativ. Referința: `main` la `178aeffc251271810e88645fa405a91f1d8b8d0a`. Mandatul aprobat: revizia 2. Separat de PR #38, #42, #45 și #46.

## 1. Ce se compară

- **Termene:** +15, 30, 45, 60, 90, 120, 150, 180, 240, 300, 360, 420, 480 min. Fiecare se judecă separat; +7 și +8 h nu se adună cu +4…+6 h.
- **Mărimi:** rata instantanee la termen și, separat, cumulul pe oră. Nu se amestecă.
- **Domenii:** Galați 60 și 100 km; 400 km numai ca analiză regională.
- **Praguri:** 0,1; 0,5; 2; 5 mm/h. La convecție decid 2 și 5 mm/h.
- **Referința:** produsul operațional la fiecare termen, refăcut cu codul neschimbat. În cod sunt cel puțin două metode: extrapolarea imaginii de acum (`nowcast_lag`, la 5 minute, până la +180) și îmbinarea cu modelele (`seamless`, până la +360, iar la :00 și :30 până la +480). Fidelitatea fiecăreia se demonstrează înainte de scor. Se compară și cu persistența și, la peste 3 h, cu fiecare model necorectat.

## 2. Evaluatorul

`evaluator.py`. Toate cazurile intră, și cele uscate, fără mișcare sau cu o singură celulă. Aceeași mască la toate variantele. Lipsa se numără separat ca „fără prognoză” sau „fără adevăr”; nu devine zero și nici „corect uscat”. H, M, FA și TN se dau ca numere absolute, pe pixel și pe obiect. Intervalele se calculează pe episoade întregi.

## 3. Adevărul

1. **Radar ANM**, unde este valid.
2. **Pluviometre**, separat. Stațiile folosite la o corecție nu se folosesc la verificarea ei.
3. **OPERA**, numai diagnostic și numai în afara acoperirii ANM. **Nu decide.** Pe vara 2026 dă de circa două ori mai multă ploaie decât totalurile oficiale ANM (`RAPORT.md`, secțiunea 3).

Scorurile față de cele trei se dau separat. Dacă referința independentă nu ajunge: **neconcludent**.

## 4. Timpul

O sursă se folosește numai dacă era publicată la emitere. La MTG, ora reală a publicării este păstrată în Data Store și pentru vara 2026. La modele se folosesc întârzierile conservatoare din protocolul 2 al PR #45. La radar, 15 minute, până când se măsoară ora reală.

## 5. Straturi

Complet uscat; celule sub 200 km²; convecție organizată; dezvoltare; disipare; stratiform; frontal; fără ecou inițial; advecție din exterior; date lipsă. Iarna: ninsoare, lapoviță, ploaie înghețată, tranziții.

**Geneză** înseamnă ploaie la termen, fără ecou la emitere în raza din care aerul putea ajunge acolo, cu toată zona văzută de radar. Altfel cazul este advecție sau necunoscut.

## 6. Împărțirea

- Calibrare: iulie–septembrie 2026. Se îngheață printr-un commit înaintea perioadei care decide.
- **Septembrie nu este test orb.** Diagnosticul OPERA de aici și experimentele anterioare l-au consultat. Se poate folosi numai ca verificare de drum.
- **Decide numai validarea prospectivă: mai–august 2027**, cu varianta înghețată înainte. Sfârșitul perioadei se hotărăște din observații, nu din scoruri.
- Iarna: numai prospectiv.

## 7. Acceptarea

- Convecția de vară, +120 și +180: POD cu cel puțin 10 puncte peste referință, la 2 și la 5 mm/h, cu limita inferioară a intervalului peste zero.
- Alarme false, ca număr absolut, cel mult cât la referință: în total, la 5 mm/h și separat în cazurile uscate.
- CSI mai mare; fără ecou inițial, POD mai mare, tot fără alarme în plus.
- +15…+60: CSI și FSS nu scad cu mai mult de 0,01, iar limita inferioară a diferenței rămâne peste −0,02.
- +7 și +8 h: CSI și FSS (21 km) mai mari decât la referință și decât la cel mai bun model necorectat, cu interval peste zero; alarme false cel mult egale. Cantitatea: MAE cel mult egal, |bias| cel mult egal.
- Stratiform și iarnă: aceeași regulă de nescădere ca la +15…+60, pe fiecare regim cu cel puțin 10 episoade. Sub 10: neconcludent.

Un criteriu neîndeplinit: **respins**. Un criteriu nemăsurabil: **neconcludent**. Nicio activare.

## 8. Resurse

Rulează numai în GitHub Actions, separat de producție. Se notează durata, memoria și discul. O sursă căzută nu oprește celelalte.

## Completare, 29.12.2026: ALARO-4 ANM

Adăugat la cererea proprietarului, înaintea oricărui scor. ALARO-4 ANM devine model de cercetare explicit, vara și în celelalte anotimpuri, până la +8 h. Este alt model decât ALARO IMGW: IMGW acoperă numai nordul României, deci la Galați contează ALARO-4 ANM.

1. **Este deja în referință.** Produsul operațional îl folosește în îmbinarea cu modelele. Aportul lui se măsoară prin scoatere: referința întreagă față de aceeași referință fără ALARO-4, pe aceleași cazuri. Nu se adaugă a doua oară.
2. **Trei probe:** singur, necorectat; ca aport în combinație; pe vârsta rulării.
3. **Vârsta contează.** Există o singură rulare pe zi, 00 UTC. Se folosește numai rularea publicată la emitere, cu prima recepție demonstrată (precizarea 5). Până atunci se folosește cea din ziua precedentă, iar cazul se raportează separat. O republicare ulterioară nu schimbă ce era disponibil.
4. **Sursa:** fișierele GRIB ale ANM, nu câmpurile rafinate ale paginii, care modifică ploaia (`alaro_ploaie/RAPORT.md`, ramura `proba-pas1`). Ploaia este cumul de la începutul rulării; se trece pe oră cu regula scăderilor din PR #45.
5. **Vara, 0–3 h:** poziția și ora ploii prognozate; divergența vântului la 10 m, 1000 și 850 hPa; temperatura și umezeala la 850, 700 și 500 hPa; indicele K. CAPE, CIN și viteza verticală nu sunt în fișiere și nu se reconstruiesc din patru niveluri.
6. **Restul anului, până la +8 h:** debutul, durata și cantitatea ploii frontale; temperatura la 850 și 1000 hPa și la 2 m pentru fază. Patru niveluri pot rata un strat cald subțire, deci riscul de ploaie înghețată nu se stabilește numai din ALARO-4.
7. **Nicio pondere fixată dinainte.** Dacă aportul nu este demonstrat pe un regim, acolo rămâne ca în referință.

## Mandat, revizia 3 (29.12.2026): fidelitatea ALARO-4 ANM

Fixat înaintea tabelelor noi pe termene și domenii. Rezultatele vechi din `alaro_ploaie/RAPORT.md` (rulările 23–28.12) sunt cunoscute, deci pragurile de mai jos nu sunt „oarbe” față de ele. `harti-meteo` se supune aceleiași interdicții: numai citire și copii. Generatorul: `main` la `0b734141829761b52a9123d909b97fa927f7f440`.

- **Etape:** GRIB cu ecCodes → oră și unități → regrilare → rafinare pe relief → rotunjire → hartă, meteogramă, intrarea nowcastingului. Fiecare diferență se dă pe etapa ei.
- **Variante:** A, GRIB nativ, numai remapat; B, produsul publicat; C, alternativă experimentală. A arată fidelitatea, nu adevărul meteorologic. Adevărul: pluviometre și radar ANM.
- **Domenii:** România, Galați 100 km, 400 km, munte (peste 800 m), câmpie (sub 300 m). **Ploaia:** +1, +3, +6, +8 h și 78 h.
- **Toleranțe, B față de A:** cantitatea medie ±3 %, când A are cel puțin 0,1 mm în medie; temperatura la 2 m, umezeala, norii și vântul, înainte de rafinare: cel mult pasul de rotunjire. Depășirea înseamnă „de investigat”, nu corecție automată.
- **Celule intense:** la 5 și 10 mm/h, câte celule apar și câte dispar între A și B.
- **Alegerea** dintre A, B și C se face numai pe observații independente, cu criteriile din secțiunea 7. Până atunci nu se schimbă nimic.

## Mandat, revizia 4 (29.12.2026): datele ANM de la 4 ianuarie 2027

- Colectorul local este în `colector-anm/`. Este separat de producție și de colecția GitHub.
- ANM nu va publica prognozele istorice. Pentru modelele ANM, orice validare este prospectivă și începe cu prima rulare salvată.
- Rularea se ia din conținutul fișierului, nu din nume. Ora disponibilității este prima recepție demonstrată; ora scrierii pe server se păstrează separat.
- Inventarul primei săptămâni: 4–10 ianuarie, raport pe 11 ianuarie.

## Precizări după auditul 8186838595 (29.12.2026), înaintea oricărui scor comparativ

1. **Acoperire:** fiecare variantă trebuie să acopere cel puțin 95 % din pixelii cu adevăr valid și 95 % din cei observați peste fiecare prag; altfel cazul are starea „acoperire insuficientă” și nu intră în pereche. Pe toată perioada, cel puțin 95 % din cazurile cu adevăr trebuie evaluate pereche.
2. **Serviciul complet:** pe tot domeniul cu adevăr valid, cu referința operațională pusă unde varianta lipsește, cel mult 5 % din pixeli. Nici acolo nu cresc alarmele false și nu scade POD.
3. **Obiecte:** 8 vecini, cel puțin 4 pixeli la ambele părți, potrivire unu la unu, margini la cel mult 5 km, centre la cel mult 20 km, raportul ariilor cel puțin 0,25. Se dau și divizările și unirile.
4. **Dovada minimă pe strat și termen:** 60 de zile, 10 episoade cu ploaie, 5 uscate, 200 de evenimente. Sub ele: neconcludent.
5. **Disponibilitatea ALARO-4:** `Last-Modified` este ora scrierii, nu prima disponibilitate. În simulări se folosește prima recepție demonstrată a colectorului; pentru rulările vechi, republicate, ora conservatoare +13,25 h (maximul observat, +12,8 h, plus 15 minute, rotunjit în sus).

## Decizia 8200259908 (29.12.2026): referința aproximativă

1. Vara 2026, din DBZH și VRADH, servește numai la calibrare și dezvoltare. Niciun rezultat nu se numește „față de producție” și nu admite un algoritm.
2. Efectele se măsoară separat: polarimetria (`ablatie_radar.py`), modelele ALARO și IMGW (`ablatie_nwp.py`, 2 × 4 combinații la aceeași emitere).
3. Ce lipsește rămâne lipsă; nu se pun valori presupuse pentru ZDR, KDP, RhoHV.
4. Adevărul: radarul ANM valid și, separat, pluviometrele care nu au intrat în corecție. Varianta A nu este adevăr.
5. Se repetă în primăvara și vara 2027, pe convecție reală. Până atunci, efectul de vară este necunoscut.
6. Bancul 0–3 h (`banc_0_3.py`): pers, extrapolarea paginii, S-PROG, ANVIL, LINDA, STEPS; +15 … +180; 0,5, 2 și 5 mm/h; România și Galați; toate, convectiv, slab, fără ecou la emitere. LINDA numai la ore fixe.

## Candidatul 0–3 h înghețat (30.12.2026), scris înaintea oricărui scor din mai–iunie 2026

1. **Principal:** S-PROG numai la pixelii în regim „convectiv” (`regim.py`), extrapolarea paginii în rest. **Secundar:** la fel, cu S-PROG adus la distribuția valorilor din extrapolare (`sprog_cdf`). Nimic nu se mai alege pe aceste zile.
2. **Zilele:** 01.05–30.06.2026, aceleași reguli de alegere, numai din pluviometre. Perioada nu a fost folosită la dezvoltarea algoritmilor.
3. **Se dau toate cifrele**, România și Galați, +15 … +180, la 0,5, 2 și 5 mm/h. Candidatul principal trece mai departe numai dacă, în România și la Galați, alarmele false nu depășesc extrapolarea la niciun prag și termen, iar CSI nu scade. Altfel rezultatul este negativ sau neconcludent.
4. Referința rămâne aproximativă: verificare de dezvoltare, nu admitere. Pragurile din secțiunea 7 nu se schimbă; +10 puncte de POD la +120 și +180 rămân cerute.

**Precizare, 30.12.2026, 14:10, tot înaintea oricărui scor din mai–iunie** (prima pornire, 52741648102, a fost oprită înaintea bancului): regimul folosește `qvalid`, iar acoperirea și căutarea au același disc. Domenii: cercul de 400 km, România, Galați 100 km, Galați 60 km. Condiția de la punctul 3 se verifică în România și la Galați 100 km; Galați 60 km se raportează.

**Precizare, 30.12.2026, după reauditul 8223879833 și decizia proprietarului (16:38), scrisă înaintea rundei 5.** Candidatul înghețat a fost judecat pe mai–iunie cu socoteala veche (52744647722). Aceasta lăsa afară pixelii fără extrapolare, deci și eventualele alarme false ale candidatului de acolo. Runda 5 (`nowcast27_combinat.yml`) repetă socoteala, nu algoritmul:

1. Definiția candidatului, regimurile, pragurile și zilele sunt aceleași. Nimic nu se reglează pe mai–iunie, oricare ar fi rezultatul.
2. Se judecă **sistemul combinat**: candidat → extrapolare → nimic, pe masca observației. Ploaia fără nicio emisie este ratată. Alarmele din afara extrapolării se numără.
3. Regula alarmelor false se aplică **separat** în România, la Galați 100 km și la Galați 60 km, la fiecare termen și prag. Nicio compensare între domenii, termene sau praguri. Galați 60 km nu mai este doar raportat.
4. Verdictul cere ambele loturi: o creștere într-unul dintre ele înseamnă că regula nu este îndeplinită. Lotul favorabil nu îl șterge pe celălalt.
5. Alegerea adaptivă are aceeași poartă, pe zilele de învățare, în toate cele trei domenii.
6. Se dau separat pixelii cu originea la cel mult 20 km de un gol de măsurare, unde filtrele spectrale primesc zero, și câți pixeli își schimbă regimul dacă fondul Steiner se face numai din pixeli măsurați. Sunt probe de sensibilitate; nu schimbă candidatul.

## Testul controlat al golurilor (30.12.2026, după reauditul 8227615205), scris înaintea oricărui rezultat

Observația din runda 5, că S-PROG pierde detectări lângă goluri, nu dovedește cauza. `goluri.py` pune același gol de 30 km în câmpuri întregi, numai pe cele 13 zile din iulie–august, și compară prognoza cu gol cu prognoza întreagă, pe aceiași pixeli. Locul golului se alege din datele emiterii, cu sămânță fixă.

1. „Net” = schimbarea POD la S-PROG minus schimbarea POD la extrapolare, când apare golul.
2. O fâșie de distanță este **afectată** dacă, la ≥ 2 mm/h, net ≤ −0,03 și limita de sus a intervalului pe zile este sub zero, la +60 sau la +120.
3. Distanța de rezervă a unui candidat nou = marginea din afară a fâșiilor afectate, luate neîntrerupt de la gol. Dacă prima fâșie nu este afectată, nu există candidat nou și cauza rămâne nedemonstrată. Cei 20 km folosiți până acum nu se reglează după scoruri.
4. Alarmele false se tipăresc, dar nu aleg distanța.
5. Candidatul nou, dacă apare: S-PROG în regim convectiv, extrapolare la origini mai aproape de un gol decât distanța de rezervă. Gol = lipsă de măsurare sau de `qvalid` în oricare dintre cadrele de intrare. Se îngheață separat și se judecă **numai prospectiv, în 2027**, cu poarta locală pe Galați 60 km, 100 km și România. Mai–iunie nu se redeschide.
6. S-PROG înghețat, varianta CDF și alegerea adaptivă sunt respinse și nu se mai optimizează.
