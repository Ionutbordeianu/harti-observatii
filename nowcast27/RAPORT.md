# NOWCAST PRO 2027: raportul etapei 1, 29.12.2026

Nicio modificare în producție. Încă **niciun scor comparativ al unui algoritm nou**.

## 1. Constatările din mandat, refăcute (secțiunea 6)

`reproduce.py`, pe `radar_galati.py` de la `178aeffc`:

|Constatare|Rezultat|
|---|---|
|199 de pixeli umezi: fără deplasare și fără prognoză radar; 200: cu|confirmat. O celulă singură cu raza sub 8 km cade sub prag|
|Câmpul de mișcare netezit trage o celulă izolată spre mișcarea grupului|confirmat pe o scenă sintetică: eroare de 32 km/h, adică 64 km la +2 h|
|Produsul 0–3 h nu creează ploaie și nu o întărește|confirmat: din câmp gol rezultă câmp gol la toate cele 36 de termene|
|`nl_verify` exclude cazurile uscate|confirmat: 400 de pixeli prognozați greșit nu intră în scor|
|**Nou:** `nl_verify` exclude și o celulă reală de 49 de pixeli, ratată complet|confirmat; cere cel puțin 50 de pixeli umezi observați sau la emitere|
|**Nou:** în verificarea îmbinării, extrapolarea lipsă este numărată ca „fără ploaie”|în cod, `radar_galati.py:3087` și `3888`|
|**Nou:** `sm_verify` exclude cazurile cu sub 0,2 % suprafață umedă|în cod, `radar_galati.py:3893–3894`|

Consecință: verificările operaționale nu văd tocmai celulele mici și alarmele false de pe zone uscate. Producția nu a fost schimbată.

## 2. Evaluatorul experimental

`evaluator.py`, 13 teste, și `dovada.py`, 13 teste. Aceleași două cazuri de mai sus sunt acum numărate: 400 de alarme false, 49 de ratări.

După auditul 8186838595:

- **Lipsa selectivă (B47-1).** Acoperirea se măsoară pe caz, pe variantă și separat pe pixelii cu ploaie observată, la fiecare prag; sub 95 % cazul nu intră în pereche, dar rămâne numărat. Serviciul complet se socotește separat, cu referința pusă unde varianta lipsește. Contraexemplul 2 × 2 al auditului dă acum „acoperire insuficientă”, iar ratarea referinței rămâne.
- **Obiectele (B47-2).** `min_pix` se aplică și măștilor de potrivire. Potrivirea este unu la unu: atingere sau distanță maximă, raport al ariilor de cel puțin 0,25, ordine după suprapunere. Divizările și unirile se numără separat și rămân la alarme false, respectiv ratări.
- **Acumulate acum:** obiecte, Brier și intervale pentru FSS, Brier și obiecte, pe aceleași episoade ca pixelii.
- **Trei răspunsuri:** admis, respins, neconcludent. `dovada.py` este același fișier în PR #45, #46 și #47.

## 3. OPERA supraestimează: măsurat

OPERA ACRR față de totalurile zilnice oficiale ANM, 01.07–30.09.2026. 12 672 de perechi stație–zi, 160 de stații, numai zile cu toate cele 24 de ore radar.

|Grup|Cantitate OPERA / ANM, cu interval 95 %|Frecvența stație–zi ≥ 1 mm|Zile ≥ 25 mm: ANM → OPERA|
|---|---|---|---|
|Toate|**2,21** (1,97–2,52)|× 1,51|99 → 306|
|Toate, mediana pe 6 km|1,88 (1,72–2,07)|× 1,52|99 → 252|
|QI mediu ≥ 0,8|1,76 (1,61–2,05)|× 1,36|14 → 35|
|Sub 300 m altitudine|1,93 (1,67–2,27)|× 1,56|53 → 117|
|Peste 800 m|2,97 (2,53–3,59)|× 1,46|26 → 113|
|Galați, 100 km|1,79 (1,52–2,51)|× 1,65|18 → 32|

- În 6,2 % din zilele fără ploaie la pluviometru, OPERA arată cel puțin 1 mm.
- Observația proprietarului este susținută, la frecvența depășirilor și la cantitate, în fiecare lună. **Suprafața geografică nu a fost măsurată**, numai stații; nici eroarea orară sau pe convecție. Raportul nu se schimbă de fond și la orice distanță de radarele ANM.
- **Un coeficient unic nu ajunge:** raportul se schimbă cu altitudinea, luna și calitatea.
- **Limite:** radarul vede 2 × 2 km, pluviometrul un punct, deci frecvența zilelor umede iese mai mare și fără eroare. Aceasta nu explică dublarea cantității. Pluviometrele pierd și ele câteva procente la vânt. Cauza nu este stabilită. Comparația cu radarul ANM nu este încă făcută.

**Intervalul este cel corect.** Aceleași totaluri au fost comparate cu ferestre radar mutate: potrivirea maximă este la 06–06 UTC (corelație de rang 0,715; la ±3 h scade la 0,690 și 0,680). Raportul rămâne 2,0–2,5 la orice fereastră, deci nu vine din nepotrivirea orelor.

Rulările: 52519704951 și 52521719101.

**Completări după audit** (52537449479 și 52536587317):

- Interval pe episoade, nu pe zile: toate 2,21 (1,99–2,69), 15 episoade umede și 15 uscate; QI ≥ 0,8: 1,76 (1,61–2,13); Galați 1,79 (1,48–2,81).
- Ferestrele mutate, pe exact aceleași 10 765 de perechi: maximul rămâne la 06–06 UTC (0,707; vecinele 0,681 și 0,672).
- Mediana 3 × 3: toți cei 9 pixeli valizi în 97,0 % din perechi, cel puțin 5 în 98,8 %.

**Urmarea pentru rezultatele vechi:** scorurile calculate numai față de OPERA, inclusiv cele din PR #45 și din experimentul preliminar, au un adevăr prea umed. POD și alarmele false din ele nu descriu ploaia de la sol.

## 4. MTG: arhiva există

Căutare publică în Data Store, fără cheie (rularea 52519704951):

|Produs|Zile cu date, vara 2026|Pe zi|Mărime|Întârziere după sfârșitul intervalului (median / p95)|
|---|---|---|---|---|
|0681, vârful norilor|92 din 92|146|90 MB|9,1 / 11,4 min|
|0684, analiza norilor|92 din 92|146|200 MB|8,6 / 10,1 min|
|0687, fulgere acumulate|92 din 92; patru zile incomplete|146|0,3 MB|0,7 / 0,8 min|

- Ora reală a publicării se păstrează și pentru vară, deci se poate simula corect ce era disponibil la emitere.
- **Fulgerele** pentru toată vara: circa 4 GB, fezabil integral.
- **Vârful norilor:** circa 1,2 TB pentru toată vara. Se poate numai pe episoade, cu decupare imediată.
- Descărcarea cere cheia EUMETSAT, care există deja ca secret; nu a fost folosită în această etapă. NWCSAF CI și RDT: neverificate încă.

## 5. Arhive

|Sursă|Vara 2026|Ce lipsește|
|---|---|---|
|Volume radar ANM, 7 radare|92 din 92 de zile, București 91; 358 GB|se iau numai pe episoade|
|OPERA|completă; se oprește pe 11.11.2026||
|Totaluri zilnice ANM|92 de zile, 160 de stații|nu sunt orare|
|Pluviometre orare|9 stații cu peste 90 % din ore|referința orară este slabă|
|ICON-EU, ECMWF 9 km, ALADIN CHMI|368, 368 și 366 de rulări din 368||
|ARPEGE 0,05°|serviciul păstrează circa 4 zile|fără vară|
|ALARO, AROME, ICON IMGW|**fără arhivă de vară**|numai prospectiv, din decembrie 2026|
|ALARO-4 ANM|**fără arhivă de vară**; orar 17.11–09.12 (+6…+21 h) și din 23.12.2026 (+0…+78 h)|vezi mai jos|
|Iarnă, primăvară, toamnă|OPERA și volume ANM cel puțin până la 11.11.2026|inventarul pe episoade nu este făcut|

### ALARO-4 ANM, verificat pe serverul oficial (rularea 52525677890)

|Ce|Găsit la 29.12.2026, 12:59 UTC|
|---|---|
|Rulări|42, numai 00 UTC, 17.11–29.12; lipsește 07.12|
|17.11–09.12|28 de termene pe rulare: **orar de la +6 la +21 h**, apoi la 3 și 6 ore|
|10.12–22.12|14 termene pe rulare, la 6 ore|
|**23.12–29.12**|**79 de termene, orar, +0…+78 h**|
|Grila|0,05° × 0,035°, circa 4 km; 38–51 N, 16,5–41,5 E: acoperă și Moldova, Bulgaria și vestul Ucrainei|
|Conținut|26 de câmpuri: vânt, temperatură, umezeală, geopotențial la 500, 700, 850, 1000 hPa; ploaie cumulată; nori; vânt la 10 m; temperatură și umezeală la 2 m|
|Lipsesc din fișiere|CAPE, CIN, viteza verticală, rafala, zăpada, tipul precipitațiilor|
|Ora scrierii pe server|28.12: +12,3 h; 29.12: +12,8 h de la rulare. Rulările 11–27.12 au fost republicate, deci ora lor inițială nu se mai vede|

**Ce înseamnă:**
- După-amiaza, când apar furtunile, ALARO-4 are cel puțin 12 ore vechime. Dimineața este disponibilă numai rularea din ziua precedentă. Orizontul de +78 h acoperă oricum +8 h.
- Pentru +15…+180 min nu poate înlocui radarul și satelitul. Poate ajuta la zona și ora probabilă a dezvoltării. **Aceasta este ipoteza de testat, nu un rezultat.**
- Pe vara 2026 nu se poate testa: fișierele lipsesc de pe server. Testul pe convecție începe în primăvara 2027, ANM a comunicat pe 29.12.2026 că nu va publica arhiva istorică.
- Pentru sezonul rece sunt acum 7 rulări orare complete și 22 orare între +6 și +21 h (17.11–09.12, fără 07.12). Se pot folosi la probe, nu ajung pentru o validare.

**Corectură, 29.12.2026:** versiunea precedentă spunea că rulările din 17.11–09.12 nu sunt orare. Greșit: lista termenelor (rularea 52529374103) arată pas orar între +6 și +21 h.

**Întrebarea „care model IMGW vede primul furtuna” nu are răspuns posibil din vara 2026.** Se poate răspunde numai din datele strânse până în mai–august 2027.

## 6. Modelele noi ANM: dosarele există deja (29.12.2026)

ANM a anunțat publicarea de la 04.01.2027. Pe serverul oficial, sub `nwp/`, sunt deja dosare cu fișiere scrise pe 28.12. Rulările: 52529374103, 52529589014. **Sunt probabil fișiere de probă; continuitatea nu este dovedită.**

|Model|Rulări văzute|Termene|Format|Cercul de 100 / 400 km de la Galați|
|---|---|---|---|---|
|ICON 2,8 km (pas 0,025°)|27.12, 12 UTC citită; dosare 00, 12|orar, 0–78 h și 0–174 h|GRIB2, 28 câmpuri|100 % / 85 %|
|COSMO 2,8 km|27.12, 18 UTC citită; dosare 06, 18|orar, 0–48 și 0–54 h|GRIB1, 32 câmpuri|100 % / 65 %|
|COSMO 7 km|27.12, 12 UTC citită; dosare 00–18|orar, până la 184 h|GRIB1, 32 câmpuri|100 % / 100 %|
|WRF 3 km|28.12, 00 UTC|orar, 0–78 h|NetCDF|100 % / 47 %|
|WRF 7 km|28.12, 00 UTC|orar, 0–78 h|NetCDF|100 % / 100 %|
|WRF 1 km|28.12, 00 UTC|orar, 0–48 h|NetCDF|**28 % / 0 %**|

Procentele sunt partea din circumferința cercului acoperită de grilă.

- **WRF 1 km nu acoperă bine Galațiul:** domeniul lui se oprește la 46,0° N și 28,17° E, imediat lângă oraș.
- **COSMO are viteza verticală** la 500, 700, 850 și 1000 hPa. În fișierele citite, niciun model nou nu are CAPE sau CIN.
- WRF are nori pe 34 de niveluri și, la sol, ploaie, temperatură, umezeală, vânt și presiune; nu are temperatură și vânt în altitudine.
- **Numele fișierelor nu conțin data rulării**, în afară de ALARO-4. O rulare nouă o înlocuiește pe cea veche, deci ce nu este salvat la timp se pierde.
- Licența este scrisă în catalog (CC BY 4.0) numai la ALARO-4. Pentru modelele noi trebuie verificată.
- Niciunul nu intră în producție. Sunt candidați de cercetare. `COSMO-LEPS`, exclus prin mandat, este alt produs, un ansamblu; dacă excluderea trebuie să cuprindă și COSMO 2,8 și 7 km, hotărăște proprietarul.

## 7. Fidelitatea ALARO-4: A, B, C din perechea nativă

Perechea păstrată: rularea 52535409739, artefactul `nowcast27_alaro_pereche` (2,1 GB, până la 29.03.2027). 4 rulări × 79 de fișiere GRIB, octeții nativi comprimați fără pierderi, decodate toate cu ecCodes; plus produsul publicat, cu SHA-256. Tabelele: 52538377654, `fidelitate_alaro.py`, generatorul la `0b734141829761b52a9123d909b97fa927f7f440`.

- **A:** GRIB nativ, numai remapat. **B:** publicat. **C:** experiment, așezare după relief cu apa păstrată pe 3 km.
- **Identități, la toate cele 4 rulări:** decodorul paginii = ecCodes; publicatul = ajustarea refăcută, în limita rotunjirii, la ploaie, temperatură, umezeală, vânt, presiune și nori. Deci diferența B − A vine numai din ajustare și rotunjire.

Ploaia medie în 78 h, B față de A:

|Rularea|România|Galați 100 km|400 km|Peste 800 m|Sub 300 m|
|---|---|---|---|---|---|
|25.12|−1,4 %|−0,5 %|−1,3 %|**−4,5 %**|−0,6 %|
|27.12|**−4,6 %**|−2,2 %|**−4,3 %**|**−7,9 %**|−2,5 %|
|28.12|**−4,9 %**|−13,7 % (0,19 mm)|**−5,3 %**|**−7,7 %**|−2,8 %|
|29.12|**−6,3 %**|0,025 → 0,006 mm|**−7,6 %**|**−8,4 %**|**−3,4 %**|

- Îngroșat: peste toleranța de ±3 % fixată dinainte. Este „de investigat”, nu motiv de corecție.
- **Primele 8 ore:** în România −0,6 %, −1,6 %, −3,5 %, −5,7 %; la Galați, unde a plouat, −0,2 % și −0,4 %.
- **Galați:** pierderea mare în procente apare numai la ploaie foarte slabă și vine din rotunjirea la 0,02 mm pe oră.
- **C păstrează totalul** (cel mult ±0,2 % în România), dar schimbă altceva: netezește maximele orare din câmpie (25.12: 4,5 → 1,9 mm) și ridică vârfurile de munte (28.12: 37 → 57 mm în 78 h, față de 53 la B).
- **Celule intense:** la 2,5 mm/h, în România, ajustarea adaugă 31–87 de celule × ore și scoate 2–4, din 25–88 (rulările 27–29.12). La 5 și 10 mm/h nu există destule cazuri iarna: **neconcludent**.
- **Cumulul ANM scade uneori de la o oră la alta:** 245–393 de celule × ore cu peste 0,1 mm pe rulare, până la 4,6 mm; în total 0,15–0,16 % din apă. Decodorul paginii tratează cazul prin maximul de până atunci. Este o întrebare pentru ANM.
- **Temperatura la 2 m:** în câmpie diferența medie absolută este 0,05 °C; peste 800 m, circa 0,26 °C, cu maxime de 2,6 °C, din corecția de altitudine.
- **Limite:** patru rulări de iarnă, apropiate. Cercul de 400 km este numai 46 % pe hartă. Meteogramele sunt identice cu harta la toate cele 4 rulări (52541911851). Intrarea nowcastingului nu este încă verificată separat. Care variantă este mai bună se hotărăște numai pe observații.

## 8. Referința operațională pe vara 2026: nu se poate reface exact

Rulările 52573732683 (episoade, volume) și 52574197711 (mărimi, 14.04–11.11.2026).

- **Volumele există:** 7 radare, de regulă câte 288 de momente pe zi. Pentru episoadele alese: 109 GB, citiți din arhivă în GitHub Actions, nu pe laptop.
- **Lipsește dubla polarizare.** Inventarul reluat cu toate paginile (52618083775): 1 074 532 de chei, 1 484 de combinații radar × zi, nicio cheie atipică, 243 de fișiere deschise la întâmplare, toate cu mărimea din nume. Combinații radar × zi: 1 229 cu DBZH, TH, VRADH; 246 numai DBZH, în 36 de date (în 35 dintre ele, la toate cele 7 radare); 1 numai TH și VRADH; 8 fără fișiere. ZDR, KDP și RhoHV nu apar în **această** arhivă; despre alte arhive nu spune nimic. Motorul operațional le cere pe toate trei: fără ele nu prelucrează momentul.
- **Urmarea:** motorul neschimbat nu poate rula pe vara 2026. Orice referință de vară este o aproximare, din două motive: fără dublă polarizare și fără ALARO și IMGW (PR #45, 52544029628). Se folosește numai la calibrare. Comparația cu producția reală se poate face numai prospectiv.

**Episoadele, alese numai din pluviometrele zilnice ANM**, cu reguli scrise înaintea citirii radarului (`volume_anm.py`), 01.07–31.08.2026, la cel puțin 2 zile între ele:

- intense în țară: 01.07, 03.07, 19.07, 22.07, 25.08, 27.08;
- Galați: 12.07. Regula cerea patru zile, dar s-a găsit una singură cu cel puțin o stație la 10 mm care să nu fie lângă un episod deja ales; 01.07, 03.07, 22.07 și 25.08 au și ele ploaie de peste 10 mm în zonă;
- moderate, la întâmplare: 09.07, 27.07, 06.08;
- uscate, la întâmplare: 04.08, 20.08, 22.08.

În 12–13.07 și 19–20.07 există numai câte un fișier pe moment. În 07.08 sunt circa 186 de momente din 288. Lipsurile rămân lipsuri.

**Stratul local.** Selecția originală rămâne. Cele cinci zile cu cel puțin o stație la 10 mm în 100 km de Galați se raportează separat, suprapuse peste celelalte straturi: **01.07, 03.07, 12.07, 22.07, 25.08**. Nu sunt dovedite ca episoade independente, iar totalul pe 24 h nu dovedește singur convecția.

## 9. Cât se pierde fără polarimetrie: primul rezultat, numai iarna

Rularea 52618397075, `ablatie_radar.py`. A = dBZ, V, ZDR, KDP, RhoHV; B = dBZ și V; C = numai dBZ. Aceleași volume, aceiași coeficienți, aceeași izotermă din ICON, fără corecția cu pluviometrele. Trei blocuri de câte 9 ore, alese numai din pluviometre: 28.12 18 UTC, 29.12 00 și 06 UTC. Este o singură noapte de iarnă.

- **B și C sunt identice:** viteza nu intră în calculul intensității.
- **Radarul însuși, România.** Aria cu cel puțin 2 mm/h crește cu 45–85 %; la 5 mm/h, cu 15–145 %. La 0,1 mm/h aria scade cu 1–23 %, iar 26–29 % din ce arată B nu este în A. Cauza probabilă: fără ZDR și RhoHV se schimbă clasa hidrometeorilor, deci și relația de intensitate; nu este demonstrată.
- **Față de pluviometre** (4 001 stație × oră, România), A nu este adevărul:

|Prag, 1 h|Evenimente|A: POD / FAR / alarme false|B: POD / FAR / alarme false|
|---|---|---|---|
|0,1 mm|594|0,34 / 0,36 / 113|0,37 / 0,33 / 107|
|0,5 mm|154|0,21 / 0,57 / 44|0,42 / 0,55 / **77**|
|2 mm|20|0 / 1 / 7|0,50 / 0,77 / **34**|

  Media: pluviometre 0,057 mm, A 0,039, B 0,071. În noaptea aceea A a subestimat și B a supraestimat. Deci lipsa polarimetriei **nu** înseamnă aici numai pierdere, dar aduce alarme false la ploaia mai mare.
- **Prognoza prin extrapolare, față de radarul A** (35 de emiteri, dependente): la +60 min și 0,5 mm/h, CSI 0,165 la A și 0,147 la B; la 2 mm/h, alarme false cu 66 % mai multe la B.
- **Galați:** niciun eveniment la pluviometre în cele trei blocuri. **Neconcludent.**
- **Limite.** Nu spune nimic despre vară sau convecție. Pluviometrele pot subestima ninsoarea. Tipul precipitației folosește stațiile de la ora probei, la fel în toate variantele. Un cadru (28.12, 23:55) este incomplet chiar la ANM.

## 10. Referința aproximativă de vară: prima zi

22.07.2026 (52619794152): 4 207 volume, 301 cadre din 301, 7 radare la fiecare cadru. Totalul 06–06 UTC față de 157 de pluviometre: raport 1,15, corelație 0,79. La 100 km de Galați, 14 stații: raport 1,28, corelație −0,06: cantitatea totală este apropiată, dar așezarea ei între stații nu este prinsă. B și C dau aceleași totaluri. Adaptările sunt scrise în `vara_referinta.py`.

## 11. Vara 2026: cele 13 zile și prima rundă a bancului 0–3 h (numai calibrare)

Rularea 52626452141. Radarul: 301 cadre din 301 în 12 zile, 300 în 25.08.

**Radarul aproximativ supraestimează ploaia.** Raportul radar / pluviometre în România, în zilele cu ploaie: 1,15–2,45 (22.08, cu 0,16 mm în medie: 8,1); corelație 0,79–0,95. În cele cinci zile de la Galați:

|Ziua|Pluviometre, mm|Radar, mm|Raport|Corelație|
|---|---|---|---|---|
|01.07|3,40|7,81|2,30|1,00|
|03.07|9,71|22,67|2,34|0,96|
|12.07|4,27|8,27|1,94|0,87|
|22.07|27,44|35,03|1,28|−0,06|
|25.08|2,19|7,70|3,52|0,98|

12–14 stații pe zi. Posibile cauze, nedemonstrate: ecouri neploioase necurățate fără polarimetrie, grindină, evaporare sub nor. Deci pragurile în mm/h nu se pot muta de aici în producție.

**Prognoza 0–3 h**, 443 de emiteri convective și 89 slabe; adevărul este același radar B. Extrapolarea paginii față de S-PROG-ul care există deja în motor, România:

|Termen, prag|Extrapolare: POD / CSI / alarme false|S-PROG: POD / CSI / alarme false|
|---|---|---|
|+60, 0,5 mm/h|0,561 / 0,400 / 971 958|0,584 / 0,437 / 808 701 (−17 %)|
|+60, 5 mm/h|0,303 / 0,182 / 423 398|0,339 / 0,216 / 367 360 (−13 %)|
|+120, 0,5 mm/h|0,380 / 0,250 / 1 249 781|0,411 / 0,284 / 1 072 310 (−14 %)|
|+120, 5 mm/h|0,163 / 0,094 / 465 582|0,176 / 0,107 / 416 240 (−11 %)|

La Galați semnul este același: la +60 și 5 mm/h, POD 0,371 → 0,462, alarme false −5 %.

- **S-PROG este primul candidat:** prinde mai mult și greșește mai puțin. Nu este încă o dovadă: fără intervale, zile alese pentru calibrare, adevăr aproximativ. Câștigul de POD este mic, 1–4 puncte în România.
- **ANVIL** prinde mai mult la 5 mm/h (0,365 la +60), dar cu mai multe alarme false: singur, nu îndeplinește condiția.
- **STEPS, media membrilor:** alarme false de peste 3 ori la 0,5 mm/h. Respins în această formă.
- **LINDA nu a rulat** (lipsea o bibliotecă). Cifrele ei din rularea 52626452141, ca și cele ale S-PROG la +150 și +180, vin numai din emiterile fără deplasare și **nu se folosesc**.
- **Celule noi, fără ecou la 20 km la emitere:** la +30 min toate prind sub 3 %, în afară de STEPS (7 %, cu alarme false foarte multe). Extrapolarea nu rezolvă inițierea; aici trebuie altă sursă (satelit MTG, modele).

**[Runda 2 a fost oprită, vezi secțiunea 13.]** A doua rundă compară pereche, cu intervale pe zile și cu cele cinci zile de la Galați separat, și adaugă S-PROG până la +180, LINDA, mediana STEPS și un hibrid S-PROG + ANVIL. Hibridul a fost gândit după prima rundă, pe aceleași zile: se poate judeca numai prospectiv.

## 12. Ce urmează

1. Referința **aproximativă** pe vara 2026, numai din DBZH și VRADH (secțiunea 8), pe episoadele alese. Întâi se măsoară cât se pierde: motorul actual, pe volume de azi, cu și fără dublă polarizare.
2. ANM față de OPERA și de pluviometre, pe aceleași episoade.
3. Fidelitatea 0–8 h, inclusiv +7 și +8 h.
4. Primul test: referința, S-PROG, LINDA, STEPS și ANVIL, la +15…+180.
5. Fulgerele pe toată vara; vârful norilor pe episoade.
6. ALARO-4 ANM: păstrarea zilnică a decupajului de 400 km, cu ora reală a scrierii; aportul în referință, prin scoatere.

**De adăugat la întrebările pentru ANM, 11 ianuarie:** există o arhivă istorică de volume radar cu dublă polarizare (ZDR, KDP, RhoHV) pentru vara 2026 și în ce condiții de acces? Este altă întrebare decât arhiva de prognoze numerice, pe care ANM a spus că nu o publică.

## 13. Răspuns la reauditul 8211205200 (30.12.2026)

**Constatare lipsă din rezumatul rundei 1.** În precipitații slabe, S-PROG dă MAI MULTE alarme false decât extrapolarea paginii, la 0,5 mm/h: Galați +60: 208 → 643 (+209 %), POD 0,138 → 0,135; +120: 227 → 878 (+287 %), POD 0,064 → 0,061; România +60: 5 813 → 7 907. S-PROG este deci candidat numai pentru ecouri intense, nu înlocuitor general. La +120 câștigul național de POD este de 1,3 puncte, mult sub cele 10 cerute.

**B47-7, colectorul de pe D.** Ora nu mai este „finală” cât timp îi lipsește ceva: stările sunt *complet*, *incomplet* (se cer din nou numai lipsurile) și *incomplet definitiv* (sursa a expirat). Se așteaptă 12 × 5 fișiere, inclusiv momentele absente; mărimea și momentul se verifică în fișier; fără h5py radarul se oprește și spune de ce. Fișele vechi se reexaminează cât timp volumele mai sunt pe server.

- *Triajul pe 00 și 30 față de toate cele 12 scanări*, circa 3 zile de iarnă, 4 radare (rularea 52693981621): la ≥ 20 dBZ pe 500 km² ratează 2 ore din 12 la Barnova, 3 din 10 la Medgidia, 1 din 10 la București, 0 din 6 la Bobohalma. Cost: 160–200 MB pe zi și radar, descărcați, nu păstrați. S-au ales toate cele 12. În aceste zile nu a fost convecție la Barnova și Medgidia: recuperarea celulelor rapide de vară nu este măsurată.
- Praguri noi, înainte de sezon: „celulă mică” = 10 km² cu ≥ 40 dBZ oriunde sau 4 km² la 100 km de Galați. „Fără ecou” este numai o clasă a măsurătorii.
- Eșantion martor: o oră pe zi la un radar, aleasă după dată, independent de ecou. Istoric: 2 ore înaintea episodului, complet; reflectivitatea de la −3 la +8 ore.
- **Găsit acum:** la 23:55 ANM pune, sub numele volumului, o imagine de 700 × 700 la 500 m. Așa este în fiecare dintre zilele verificate, la toate cele 4 radare. Volumul de la 23:55 nu există la sursă. Este notat separat, nu ține ora incompletă. De întrebat la ANM.

**B47-4.** Bancul, runda 3: domeniul întreg, fără tăiere după extrapolare; varianta absentă este `None`; adevărul cere și `qvalid`; ieșirile pysteps își păstrează NaN; fiecare candidat este comparat separat cu extrapolarea, pe aceiași pixeli. Runda 2 (52686699999) a fost oprită și nu se folosește.

**B47-5.** `regim.py`: regimul pixelului țintă ține de termen și de deplasare (10 km + 18 km/h × termen), cere 90 % acoperire validă, altfel „necunoscut”; ecoul slab este separat. Convectiv = criteriul Steiner (1995), nu maximul țării. „Moderat” ține loc de stratiform numai prin excludere.

**Alegerea adaptivă.** Pe regim și termen, cu ziua judecată lăsată afară: un algoritm înlocuiește extrapolarea numai dacă pe celelalte zile nu dă mai multe alarme false la niciunul dintre praguri și nu pierde POD. Altfel rămâne extrapolarea. Regula este în `alege()`, scrisă înaintea scorurilor.

**Inițierea fără ecou.** `geneza.py`: fulgerele LI și răcirea vârfului norilor (FCI), numai ce era publicat la emitere, pe cele 13 zile. Modelele nu au câmpuri arhivate pentru vara 2026 în afara punctelor de la Galați: aportul lor se poate măsura numai prospectiv, din colectarea pe D.

**B47-6.** Ablația nouă, cu intrări înghețate (`inghetat.py`): cele 8 combinații citesc aceiași octeți, cu ora recepției și SHA-256. Cumulul orei h este media termenelor h−60 și h−30; media h−30 și h, folosită înainte, era decalată cu o jumătate de oră. Teste cu rampă și cu impuls. Se dau separat valoarea la termen și cumulul, iar fidelitatea față de pagina publicată se măsoară înainte de orice concluzie. Sub 5 zile: numai diagnostic.

**Totalurile zilnice**, numai stații cu 24 din 24 de ore: raport radar / pluviometre la Galați 2,28; 2,34; 1,94; 1,28; 3,52 (01.07, 03.07, 12.07, 22.07, 25.08), aproape egal cu cel anunțat; în România 1,15–2,49 în zilele cu ploaie (fără 22.08: 0,16 mm la pluviometre, raport fără înțeles). Acoperirea: 150–157 din 157–159 de stații. Raportul nu este eroarea absolută a radarului fără polarimetrie.

## 14. Bancul 0–3 h, runda 3, și apariția ploii (30.12.2026)

Rulările 52700287515 și 52705692001: 13 zile din iulie–august 2026, 546 de emiteri, referință aproximativă, numai calibrare. Intervale 95 % pe zile, fără corecție pentru comparații multiple. „Serviciu” = candidatul completat cu extrapolarea unde lipsește. În România, 1–8 % din ploaia observată nu are nicio extrapolare (+15 … +180); la Galați, sub 1 %. În perechea strictă, la +120 rămân în România 81 din 545 de cazuri; tabelele de mai jos sunt deci cele de serviciu.

**S-PROG față de extrapolarea paginii**

|Loc, termen, prag|POD|CSI|Alarme false|
|---|---|---|---|
|România +60, 0,5 mm/h|0,556 → 0,579|0,394 → 0,431|−17 % [−20, −11]|
|România +60, 5 mm/h|0,299 → 0,335|0,179 → 0,211|−13 % [−15, −10]|
|România +120, 2 mm/h|0,273 → 0,300|0,168 → 0,192|−11 % [−14, −9]|
|Galați +60, 0,5 mm/h|0,674 → 0,715|0,492 → 0,533|−8 % [−23, −1]|
|Galați +60, 5 mm/h|0,368 → 0,457 [−0,045, +0,128]|0,219 → 0,278|−6 % [−37, +9]|
|Galați +120, 2 mm/h|0,415 → 0,474|0,250 → 0,291|−4 % [−19, +3]|

- **Criteriul de la +120 nu este îndeplinit:** câștigul de POD la 2 și 5 mm/h este de 1,3–2,7 puncte în România și de 5,9–6,6 la Galați, față de 10 cerute. Verdict față de secțiunea 7: **negativ**.
- **Regimul fără nucleu convectiv, România:** S-PROG dă mai multe alarme false: +34 % la 2 mm/h și +108 % la 5 mm/h (+60), +47 % și +242 % la 0,5 și 2 mm/h (+120). În regim slab, extrapolarea nu dă nicio alarmă, S-PROG dă 1 025 de pixeli la +60, fără nicio lovitură. La Galați, regimul moderat scade (−40 % la +60), cel slab are 12 pixeli.
- **S-PROG cu distribuția extrapolării:** nu rezolvă regimul slab (735 de pixeli), iar la Galați alarmele false cresc până la +12 % (+180, 5 mm/h).
- **ANVIL:** alarme false +3 … +5 % la 2 și 5 mm/h în România. **Hibridul:** +11 … +29 %. **LINDA** (ore fixe, convectiv): +107 … +111 % la 2 mm/h. **Mediana STEPS:** POD sub jumătate. Niciuna nu respectă condiția alarmelor false.

**Alegerea adaptivă.** În afara zilei judecate, regula a ales mereu același lucru până la +120: S-PROG cu distribuția extrapolării în convectiv, extrapolarea în rest. România: alarme false −2 … −8 % (+30 … +120). Galați: +1 … +2 % la +60, +1 … +9 % la +120, +3 … +10 % la +180, cu intervale care includ zero. **La Galați condiția „fără alarme false în plus” nu este îndeplinită.** Regula învață pe toată țara; diferența față de Galați este tocmai limita ei.

**Apariția ploii unde nu era ecou.** Datele sunt coerente: 94 % din descărcări sunt la cel mult 15 km de un ecou de 35 dBZ. Ca prognoză însă, **rezultat negativ**:

- fulgerele: în regim „fără ecou” prind 0,1–1 % în România la +30 și practic nimic la Galați; ele apar când ecoul există deja;
- răcirea vârfului norilor: la Galați prinde 5–24 %, dar reușita este de 0,3–1,5 ori rata de bază, adică aproape de întâmplare, cu sute de mii de pixeli de alarme false.

Regula simplă pe pixel nu merge. Rămân de încercat, cu alt protocol: obiecte urmărite pe imaginile FCI de 10 minute și modelele numerice, prospectiv.

**Ablația cu intrări înghețate:** prima pornire (52701751199) a căzut la un import inutil; nu a produs nicio emitere. Repornită în 30.12.2026, 11:34 UTC.

**De adăugat la întrebările pentru ANM, 11 ianuarie:** la 23:55 UTC, fișierele de volum ale radarelor conțin o imagine (obiect IMAGE, 700 × 700, 500 m), nu volumul. Este intenționat? Se poate publica și volumul?

## 15. Reauditul din 30.12.2026 (după `e748493`): corecții și bancul, runda 4

**Colectorul (B47-7).** La fiecare pornire se verifică existența și mărimea tuturor fișierelor din manifest și, prin rotație, SHA-256. Un fișier dispărut sau stricat este notat „defect”, nu se atinge și se cere din nou cât timp este pe server. Imaginea în loc de volum este acceptată numai la 23:55; în rest este fișier nevalid și se recere. Codul 1 = mai este ceva de recuperat; 0 = totul complet. Proba Windows 52745657751: 21 + 17 teste, 235 de fișiere recitite, 0 nepotriviri. **Raportul real de pe laptop rămâne neverificat.**

**Regimul (B47-5).** Folosește `qvalid`, atât pentru acoperire, cât și pentru ecouri; amândouă pe același disc euclidian. 10 teste.

**Evaluatorul (B47-4).** 0 → 0 alarme nu mai apare ca „−100 %”. Domenii: cercul de 400 km, România, Galați 100 km, Galați 60 km. Până la runda 3, „România” din tabele însemna cercul de 400 km.

**Ablația (B47-6).** Identitatea se verifică pe reuniunea cheilor; singura diferență permisă sunt volumele ZDR, KDP și RhoHV, citite numai de A. Emiterile nevalidate nu intră în scoruri. `cumul_ora` este verificată față de `sm_rate`, funcția neschimbată a motorului, cu emitere la fix și la jumătate. Asta arată aceeași convenție de timp; fidelitatea față de pagina publicată se măsoară pe emiteri reale, la judecată. Pornită din nou: 52744647792, cu eccodes verificat și testele rulate înainte.

**Bancul, runda 4** (52744647741), aceleași 13 zile de calibrare. Candidatul principal înghețat, S-PROG numai în regim convectiv, față de extrapolarea paginii:

|Loc, termen, prag|POD|CSI|Alarme false|
|---|---|---|---|
|România +60, 5 mm/h|0,251 → 0,288|0,146 → 0,180|−15 % [−23, −9]|
|România +120, 2 mm/h|0,241 → 0,260|0,145 → 0,167|−16 % [−24, −8]|
|România +120, 5 mm/h|0,135 → 0,150|0,076 → 0,090|−15 % [−25, −7]|
|Galați 100 km +60, 5 mm/h|0,368 → 0,457 [−0,044, +0,125]|0,219 → 0,278|−6 % [−37, +8]|
|Galați 100 km +120, 2 mm/h|0,415 → 0,474|0,250 → 0,291|−4 % [−19, +4]|
|Galați 100 km +120, 5 mm/h|0,229 → 0,295 [−0,010, +0,086]|0,125 → 0,162|−2 % [−35, +14]|
|Galați 100 km +180, 5 mm/h|0,169 → 0,202|0,090 → 0,107|−0 % [−33, +16]|

- În România și la Galați 100 km, alarmele false nu cresc la niciun termen afișat (+30, +60, +120, +180) și niciun prag, iar CSI crește. La Galați intervalele includ creșteri, deci scăderea nu este dovedită.
- **Galați 60 km, 5 mm/h:** alarme false +6 % la +120 și +8 % la +180. Se raportează, nu se ascunde.
- **Obiectivul de +10 puncte de POD nu este atins:** cel mult 2,0 puncte în România și 6,6 la Galați, la +120.
- Varianta cu distribuția extrapolării (`sprog_cdf`) crește alarmele la Galați, până la +12 %. Regula adaptivă o alege pe aceasta, fiindcă învață pe tot cercul.
- Verificarea pe mai–iunie este în curs (52744647722). Prima pornire a fost oprită înaintea oricărui scor, ca să intre corecția de regim.

## 16. CI-Guard și CAPE Sharpening: inventarul surselor

Protocolul: `PROTOCOL_CI.md`, scris înaintea oricărui scor. Rularea 52743532257.

|Sursa|Vara 2026|Întârziere azi, median / p95|MB pe produs|
|---|---|---|---|
|0683 GII|143–146 pe zi|7,2 / 8,2 min|13|
|0681 CTTH|143–146|9,0 / 10,6|82|
|0678 mască de nori|143–146|7,3 / 8,2|6|
|0680 tip de nor|143–146|7,5 / 8,4|20|
|0684 OCA|142–146|8,9 / 9,9|193|
|0687 și 0691 LI|137–146|0,8 / 0,9|0,3 și 0,1|
|0662 FCI L1c|141–144|4,8 / 5,7|854|
|1121 TCWV Sentinel-3|treceri în toate cele 92 de zile, 215 fișiere|2,1 h (până la 24,6 h)|circa 360|

Disponibilitatea pe vară este dintr-un eșantion de o zi din 4. Trecerile Sentinel-3 sunt între 07 și 09 UTC și se publică în jur de 10–11:30 UTC: pot ajuta numai de la prânz. TCWV este o valoare pe zi, nu o urmărire.

- **ECMWF 0,25°** (oglinda AWS) are toate rulările verii, cu temperatură, umezeală, vânt și înălțimi pe niveluri și MUCAPE, la pas de 3 ore. Publicat acolo la 6,5–7,6 ore după rulare. **Nu este ECMWF 9 km** și se etichetează ca atare. Corectez secțiunea 13: câmpuri de model arhivate pentru vara 2026 există, dar numai la 0,25°.
- **Modelele ANM:** în fișierele citite pe 28–29.12, niciunul nu are CAPE sau CIN. ALARO-4 are patru niveluri; COSMO are viteza verticală la patru niveluri.
- **ICON-IL:** după ECMWF Newsletter (2022), 2,5 km, domeniul 4–45,5° E, 25,5–53° N, două rulări pe zi, condiții din IFS și precipitații OPERA asimilate prin latent heat nudging din noiembrie 2021. Dependent deci și de ECMWF, și de OPERA. Accesul nu este confirmat. Instrumentul de primă citire este gata: `fidelitate_grib.py`, 7 teste.
- **CAPE Sharpening (Carbajal Henken și colab.):** patru zile din Germania și împrejurimi, profiluri ERA5, o singură rescalare a umezelii după diferența TCWV, aceeași formă a profilului. Autorii spun că distribuția pe verticală nu se corectează și că cerul trebuie să fie senin. ERA5 nu este prognoză operațională. Este o metodă promițătoare pe studii de caz, nu o dovadă pentru Galați.
- **MTG TCWV 0,9 µm (El Kassar și colab., AMT 2026):** numai ziua și cu cer senin; verificarea pe FCI este preliminară.
- **Autentificarea EUMETSAT:** API v1, cel cu cheie și secret, se oprește la sfârșitul lunii ianuarie 2027. V2 cere contul de utilizator. Privește sondele de cercetare și fluxul manual de verificare din `main`; paginile portalului folosesc WMS public.

În curs: decodarea TCWV și profilurile (52745503836), nașterile de celule pe cele 13 zile (52750294265). Până la rezultatul lor, verdictul etapei 1 este **neconcludent**.

**Stocare pe D, estimare numai pentru decupajul de 400 km**, de măsurat înainte de orice descărcare mare: se propune GII, mască, tip, CTTH și LI, decupate la primire, plus TCWV; fără FCI L1c complet (circa 120 GB pe zi) și fără OCA. Bugetul satelitar rămâne 30 GB.

## 17. Răspuns la reauditul 8223879833 (30.12.2026, după-amiaza)

Pe scurt: sistemul combinat cu S-PROG nu crește alarmele în România și la Galați 100 km, pe niciun lot. La Galați 60 km le crește în 5 din 21 de combinații, pe iulie–august. **Candidatul nu este admis.** Nașterile corectate sunt prea puține la Galați ca să se poată judeca un detector.

### 17.1 Ce s-a corectat

|Punct|Corecția|Dovada|
|---|---|---|
|B47-7a, coduri|Codul întors este cel mai grav: 2 disc sau dosar, 4 spațiu, 5 date pierdute sau stricate, 3 server, 1 rămase de adus, 6 emiteri pierdute în 24 h, 0 bine. „Incomplet definitiv” și defectele nerefăcute dau 5|`test_codul_cel_mai_grav`, `test_defect_dupa_expirare`|
|B47-7a, versiuni|Raportul și `--verifica` judecă numai versiunea activă; versiunile stricate și deja refăcute se numără separat, ca istoric|`test_refacut_nu_mai_este_defect`|
|B47-7a, dincolo de eșantion|Existența și mărimea se verifică pentru tot manifestul, nu pentru 20 de fișiere. Prognozele publicate au acum aceeași verificare|`test_defect_dincolo_de_esantion` (60 de fișiere), `test_prognoza_stricata_si_emiteri_pierdute`|
|B47-8|Acoperirea pe vecinătatea întregii celule, înainte și după; aceeași celulă urmărită unu la unu; clasa pentru toate cutiile, fără locul sau ora evenimentului|7 teste noi, între care cazul auditorului: 100 × 100, celulă de 2 × 25|
|B47-9|Acoperirea pe grila de 3 km; ora reală a publicării; geolocalizarea verificată|`tcwv_grila.py`, 5 teste|
|Evaluatorul (P2)|Sistemul combinat pe masca observației; poartă locală în alegerea adaptivă; diferența absolută a alarmelor; cazurile rare se tipăresc „NECONCLUDENT”|`test_sistemul_combinat`, `test_poarta_locala`|
|B47-6a|SHA-256 și mărimea verificate la fiecare citire; stări de eroare distincte; amprenta volumelor radar comune A și B; termenul efectiv tipărit lângă cel nominal|`test_dat_stricat`; ablația repornită, 52775312102|

Ablația 52744647792, pornită fără aceste corecții, a fost oprită. Nu are scoruri.

### 17.2 Candidatul 0–3 h înghețat, pe mai–iunie (52744647722), cu socoteala veche

16 zile, 672 de emiteri. În România, la Galați 100 km și la Galați 60 km: **0 din 63 de combinații cu mai multe alarme false, 0 din 63 cu CSI mai mic**. La +120 min, 5 mm/h:

|Domeniu|POD|Alarme false|
|---|---|---|
|România|0,163 → 0,184 [+0,008; +0,031]|393 739 → 372 605 (−5 %) [−14; +1]|
|Galați 100 km|0,161 → 0,177 [−0,012; +0,040]|32 463 → 27 378 (−16 %) [−37; +2]|
|Galați 60 km|0,160 → 0,168 [−0,022; +0,036]|9 036 → 5 231 (−42 %) [−60; −25]|

Ce nu arată bine: POD scade la +15 min; la Galați 100 km și la +180 min, 5 mm/h; la Galați 60 km la +150 și +180 min, 5 mm/h. Câștigul de la +120 și +180 min este de cel mult 4 puncte, față de cele 10 cerute. Intervalele POD de la Galați includ zero. Referința este aproximativă.

**Verdict: neadmis.** Pe lotul de calibrare iulie–august, același candidat are la Galați 60 km, 5 mm/h, alarme false +6 % la +120 și +8 % la +180. Regula proprietarului nu permite compensarea între loturi sau domenii. Mai–iunie nu mai poate fi folosit pentru reglaj.

### 17.3 Vaporii de apă Sentinel-3, acoperirea corectată (52775312549)

- 25 de zile, 1121. Acoperirea veche ajungea la 112 % pe 400 km și 129 % pe 100 km.
- Utilizabil = fără nor, cu convergență și incertitudine ≤ 6 kg/m². La Galați 100 km, din ce era **deja publicat** la ora 12 UTC: ≥ 50 % în 14 zile din 25, median 63 %. La 10 UTC: nimic, în nicio zi. Pe cercul de 400 km: ≥ 50 % în 8 zile din 25.
- Geolocalizarea: în 33 din 33 de treceri, anticorelația cu relieful este cea mai puternică la deplasare zero (pas 3 km). Limită: algoritmul TCWV folosește și el un model al terenului, deci proba nu este complet independentă.
- Urmare: TCWV poate ajuta numai după circa 10:15–11:30 UTC, o singură dată pe zi.

### 17.4 Profilurile, etapa 2

|Model|Profil în vara 2026|Observație|
|---|---|---|
|ECMWF 9 km (Open-Meteo)|nu|are CAPE, apă totală, strat limită; CIN pe 22.07: 18 ore din 24|
|ECMWF 0,25°|da, 8 niveluri|nu se prezintă drept 9 km|
|ALADIN 2,3 km (CHMI)|da, 8 niveluri, orar|fără CIN și fără apă totală: se calculează din profil|
|ALARO-4 ANM|12 niveluri, dar nu există arhivă pentru vară|numai prospectiv; corectează secțiunea 16, care spunea patru niveluri|
|ICON și COSMO ANM, 2,8 km|4 niveluri|prea puține pentru CIN|
|WRF ANM|numai la sol și nebulozitate|fără profil|

MODIS (MOD05, MYD05): granule în toate zilele verii; publicate, după catalog, la 12–78 h (mediane pe lună): numai verificare, nu intrare.

`cape_ajustat.py` calculează CAPE și CIN din profil, cu umezeala ajustată în trei feluri și masa păstrată. Pe un profil construit, +3 kg/m² schimbă CAPE cu +889 J/kg dacă umezeala se pune jos și cu −21 J/kg dacă se pune sus. TCWV singur nu spune care este cazul. Proba pe treceri reale: secțiunea 17.6.

### 17.5 Arhivarea

- **Produsele noi ANM, de la 4 ianuarie:** cele 7 modele cunoscute se aduc automat la 30 de minute. Un model nou apărut este descoperit singur, inventariat o dată pe zi și arhivat cu fișiere întregi, cel mult 400 MB pe zi și model și 8 GB în total, în cei 30 GB aprobați. Înainte se luau numai 3 fișiere. Limită: se caută numai în dosarul `nwp` al ANM.
- **Zilele uscate:** din 8 în 8 zile, de la 4 ianuarie 2027 (dată fixă, independentă de vreme), reflectivitatea celor 24 de ore la Barnova și Medgidia. Cost: 0,32–0,40 GB pe zi; circa 6 GB până la 1 mai, în limita de 15 GB, și circa 8 GB din mai până în septembrie, în limita de 45 GB. Rezerva de 50 GB nu se schimbă.
- Raportul real de pe laptop nu a fost primit încă. B47-7 nu se poate închide fără el.

### 17.6 CAPE Sharpening, proba pe treceri reale

`nowcast27_cape.yml`, rularea 52777766363, în curs la scrierea raportului. Nu citește nașterile, deci nu dă niciun scor. Până la rezultat și până la validare: **NECONCLUDENT**.

### 17.7 Sistemul combinat, ambele loturi (runda 5, 52775312549)

Masca este numai observația. Alarmele din afara extrapolării se numără, iar ploaia fără nicio emisie este ratată. Candidatul înghețat, neschimbat; 21 de combinații de termen și prag pe domeniu. CSI nu scade în niciuna.

|Domeniu|Iulie–august, 13 zile|Mai–iunie, 16 zile|
|---|---|---|
|România|fără creștere, 0 din 21|fără creștere, 0 din 21|
|Galați 100 km|fără creștere, 0 din 21|fără creștere, 0 din 21|
|Galați 60 km|**creștere în 5 din 21**|fără creștere, 0 din 21|

Creșterile de la Galați 60 km: 5 mm/h la +90 (22 073 → 23 162), +120 (23 202 → 24 482), +150 (23 433 → 25 495) și +180 (22 939 → 24 829); 2 mm/h la +150 (38 826 → 38 980).

Câștigul de POD, puncte procentuale:

|Domeniu, termen|Iul–aug: 0,5 / 2 / 5 mm/h|Mai–iun: 0,5 / 2 / 5 mm/h|
|---|---|---|
|România +120|+2,8 / +1,8 / +1,5|+3,2 / +3,6 / +2,0|
|România +180|+1,9 / +0,2 / −0,2|+2,9 / +2,6 / +0,6|
|Galați 100 km +120|+5,8 / +5,9 / +6,6|+1,9 / +2,1 / +1,5|
|Galați 100 km +180|+5,6 / +3,5 / +3,3|+1,4 / +1,0 / −0,3|
|Galați 60 km +120|+6,8 / +6,7 / +8,4|+3,6 / +1,4 / +0,7|
|Galați 60 km +180|+7,9 / +4,5 / +5,7|+2,2 / +0,4 / −0,7|

- **Verdict: NEADMIS.** Regula alarmelor cade la Galați 60 km pe un lot, iar +10 puncte nu se ating nicăieri. Varianta secundară `inghetat_cdf` crește alarmele în 21 din 21 de combinații la Galați, la 60 și la 100 km, pe iulie–august: respinsă.
- Socoteala nouă schimbă puțin cifrele, fiindcă extrapolarea acoperă aproape tot. Ploaia ≥ 2 mm/h fără nicio emisie, la +180 min: România 0,8 % și 7,0 % din observat; Galați 100 km 0,2 % și 1,8 %.
- **Lângă golurile de măsurare S-PROG strică.** Iulie–august, Galați 100 km, 5 mm/h, originea la cel mult 20 km de un gol: POD 0,121 → 0,050 la +120 și 0,056 → 0,009 la +180. Golurile umplute cu zero sting ploaia. Ipoteză pentru un candidat nou, de înghețat separat: extrapolare, nu S-PROG, în aceste zone. Nu s-a încercat.
- Fondul Steiner calculat numai din pixeli măsurați ar schimba regimul la sub 0,05 % din pixelii convectivi: fără urmări practice.
- **Alegerea adaptivă, chiar cu poarta locală, nu garantează nimic în ziua nevăzută.** Iulie–august, 5 mm/h: la Galați 100 km alarme +10 % la +60 și +9 % la +120; la 60 km +16 % și +14 %. Respinsă. Pe mai–iunie alegerea învață chiar din acele zile: cifrele ei sunt numai diagnostic și nu se folosesc.

### 17.8 Nașterile corectate (52775312061)

|Domeniu|Sigure, înainte|Sigure, acum|Nesigure|Zile cu naștere|
|---|---|---|---|---|
|Cercul de 400 km|242|225|63|12 din 13|
|România|158|151|8, din care 4 contopiri|11|
|Galați 100 km|8|8|0|4|
|Galați 60 km|2|2|0|1|

Clasa „nouă”, cutii × emiteri fără ≥ 35 dBZ la emitere:

|Termen|România: nașteri din cutii (zile)|Galați 100 km|
|---|---|---|
|+60|42 din 154 013 (10)|2 din 22 669 (2)|
|+120|28 din 93 185 (8)|4 din 14 460 (3)|
|+180|17 din 52 592 (6)|2 din 8 931 (2)|

La Galați 60 km: o singură cutie cu naștere în clasa „nouă” la +30 și niciuna la +60 … +180.

- La +120, o cutie din circa 3 300 are o naștere. Un detector care anunță greșit 1 % din cutii ar da circa 930 de avertizări false pentru cel mult 28 de nașteri.
- Protocolul cere cel puțin 10 zile cu nașteri din clasa „nouă” în domeniu. La Galați sunt cel mult 3, în România 8 la +120 și 6 la +180. **Pe aceste 13 zile, detectorul CI-1 sau CI-2 ar fi neconcludent la +120 și +180 oriunde.** Nu l-am antrenat.
- Pasul următor: același inventar pe toate zilele din iulie și august care au date radar, inclusiv cele uscate, înaintea antrenării. Mai–iunie rămâne neatins.
- Vântul modelului ca deplasare de rezervă nu este încercat. Emiterile fără deplasare din clasa „nouă” sunt cel mult una la fiecare termen.

## 18. Răspuns la reauditul 8227615205 (30.12.2026, seara)

### 18.1 Colectorul (P1)

- Arhiva goală dă acum codul 8, „nimic păstrat încă”, nu 0. O emitere stricată se reface alături cât timp este publicată; originalul rămâne neatins. După aceea este marcată nerecuperabilă.
- Incidentele trecătoare se tipăresc separat de starea finală și rămân în manifest. Codurile 2 și 4 nu se mai pot pierde pe drum.
- Plafonul modelelor noi (400 MB pe zi și model, 8 GB în total) se judecă după mărimea reală anunțată la descărcare, înaintea primului octet. Testat cu mărime lipsă și subestimată în index.
- `VEZI_RAPORT.cmd` se termină cu un rezumat pentru poză: versiunea și amprentele programului, spațiul liber, starea celor două sarcini Windows, prima și ultima emitere, ultima oră radar completă, prognozele ANM, defectele, codul.
- Proba pe Windows 52798470741: 29 + 19 teste. **Partiția D reală nu este verificată:** laptopul nu este legat la această sesiune. B47-7a rămâne deschis.
- Zilele martor nu refac adevărul polarimetric complet al României: păstrează numai DBZH la Barnova și Medgidia.

### 18.2 Nașterile (B47-8a)

Acoperirea de după naștere se măsoară în jurul urmașului, în fiecare cadru. Contraexemplul auditorului (4 × 4 pixeli, 6 km pe cadru, 52 % măsurat) dă acum „nesigură”. Teste noi: contopire când câștigă celula nouă, despărțire, salt al centrului, margine, zile lipite. „Fără naștere” cere tot istoricul măsurat pe cutie și pe 15 km în jur; altfel cutia este nemăsurată.

Inventarul pe toate cele 62 de zile, cu ziua următoare lipită: 52798633841, în curs. Până la el, cifrele din 17.8 sunt numai ale etichetatorului vechi. Detectorul nu este antrenat.

### 18.3 TCWV (B47-9a)

Momentul publicării se ia din catalog, întreg, după produsul exact. Toate trecerile din lot au moment dovedit, deci eroarea nu a atins acest lot. Pragul de 6 kg/m² folosește acum mediana, cu cel puțin 3 pixeli: 63 de celule din 782 889 nu mai sunt utilizabile. Rularea 52798633709. Rezultatul la Galați 100 km nu se schimbă: la 12 UTC, ≥ 50 % utilizabil în 14 din cele 25 de zile ale eșantionului, median 63 %; la 10 UTC în niciuna. Eșantionul nu este o frecvență anuală. `qi` lipsește din decupajele vechi.

### 18.4 Testul controlat al golurilor (52798633709)

256 de teste în 13 zile. Același gol de 30 km, în câmpuri întregi. Regula a fost scrisă înaintea rezultatelor (`8dfe486`).

|≥ 2 mm/h, distanța de la gol|S-PROG, ploaia totală|Net POD la +60|Net POD la +120|
|---|---|---|---|
|0–10 km|× 0,55–0,57|−0,005 [−0,012; +0,003]|+0,005 [−0,007; +0,017]|
|10–20 km|× 0,86–0,90|−0,004 [−0,009; +0,001]|−0,005 [−0,018; +0,005]|
|20–40 km|× 0,98–0,99|−0,003 [−0,005; −0,001]|−0,006 [−0,009; −0,003]|
|40–160 km|× 1,00–1,01|sub 0,001|sub 0,001|

Golul chiar slăbește ploaia S-PROG în primii 10–20 km, dar nicio fâșie nu ajunge la pierderea cerută de 0,03. La 5 mm/h, cea mai mare pierdere netă este −0,013 la +120 (10–20 km). **După regula preînregistrată nu există candidat nou.** Scăderea POD din 17.7 nu este explicată de umplerea cu zero; probabil ține de locul golurilor și de ploaia de acolo, ceea ce nu este demonstrat. Ipoteza se închide.

### 18.5 Ablația (B47-6a)

Validarea cere reuniunea volumelor radar; numai ZDR, KDP și RhoHV pot fi citite doar de A. O emitere cu volume diferite scoate și emiterile din următoarele 3 ore, fiindcă izoterma și profilul au memorie. Se tipărește termenul efectiv de la prognoza gata. Rularea 52775312102 **nu s-a repornit**: datele ei păstrează deja amprentele, iar judecata se reface cu programul nou. Rularea veche 52619240056, numai diagnostic, a fost oprită ca să rămână loc fluxului radar.

### 18.6 CAPE și CIN

Programul raportează acum și CIN, interpolează între ore și este comparat cu MetPy pe 57 de profile construite: raportul CAPE 1,020, corelație 0,9998; CIN diferență medie −0,1 J/kg, eroare medie pătratică 6,2 J/kg, corelație 0,999. Trei profile din 60 au fost excluse, fiindcă MetPy sau noi nu găsim convecție liberă. Ora publicării ALADIN din vară nu este dovedită. Proba pe treceri reale: 52798470957, în curs. **NECONCLUDENT.** Prima rulare, 52777766363, a fost oprită: nu raporta CIN.

### 18.7 Evaluatorul

Adevărul pierdut prin emiteri excluse se numără de acum pe domeniu, termen și prag. În runda 5 au fost excluse la +120: 1 emitere din 546 pe iulie–august și 15 din 672 pe mai–iunie, în fiecare dintre cele trei domenii. Masa de ploaie pierdută nu s-a păstrat în acele rezultate. Zilele complet uscate se tipăresc cu 0→0. Intervalul relativ al alarmelor este nedefinit când referința reeșantionată are zero.

## 19. Răspuns la reauditul 8230396098 (30.12.2026, noaptea)

### 19.1 Corecții

- **B47-6b.** Istoricul se judecă pe grila așteptată a fiecărui proces, nu pe emiterile rămase. O emitere absentă, fără pereche sau cu orice neconcordanță le compromite pe **toate** cele de după ea din același proces: profilul vertical se adună recursiv, deci trei ore nu ajung ca să fie uitată. Un proces nou pornește curat. Sub 3 ore de istoric comun: „istoric scurt”, numai diagnostic. Încălzirea este de acum 3 ore, dar numai pentru loturi viitoare. Teste la 30, 180 și 185 de minute, plus cazul auditorului (`radar.cadre` diferite).
- **B47-8b.** Ancora de 05:00 UTC vine din data fișierului. Un cadru din altă zi este eroare. Toate cele 13 zile de calibrare au primul cadru. Celelalte zile: se verifică la închiderea inventarului; primele 16 au 301 cadre din 301. Lipsurile găsite până acum sunt interioare (25.08, 09:00), deci nu mută emiterile. Inventarul în curs nu se repornește.
- **B47-7b.** Un fișier se reface numai cu aceiași octeți (SHA-256). Dacă serverul republică aceeași cheie cu alt conținut, perechea nouă se păstrează întreagă, ca revizie separată, cu identificator comun, cele două SHA și momentul capturii. Originalul rămâne neatins și nerecuperabil.
- **B47-7c.** Codul 0 cere o pereche întreagă pe disc și un volum radar recitit. O oră triată fără fișier de păstrat nu mai este dovadă. Rezumatul dă ultima captură, vechimea și SHA. SHA-256 se recitește la ultimele 48 de emiteri; la cele vechi, mărimea la fiecare pornire și SHA pe rând.
- **Plafonul modelelor noi** se verifică și pe octeții primiți. Răspuns fără mărime sau prea mare: refuz controlat, fără fișiere temporare. *Corectat, vezi 20.4: un transfer trunchiat își păstrează partea adusă, pentru reluare.*
- **B47-9b.** Se tipăresc ambele sensuri, separat pentru medie → mediană și pentru numărul minim de pixeli, plus sfârșitul observării și produsul întreg. Pragul de 6 nu se schimbă. Cifrele noi pe lot nu sunt încă rulate.
- Windows, 52813962473: 31 + 20 teste. **D reală: tot neverificată.**

Corecție la 18.4: ipoteza golurilor este **neconfirmată de acest test**, care judecă numai pixeli comuni. Nu este infirmată în general.

### 19.2 CAPE și CIN (52798470957)

|Model|Treceri|Puncte cu CAPE ≥ 100 în vreo variantă, ajustabile|Semnul CAPE depinde de distribuție|Semnul CIN depinde de distribuție|
|---|---|---|---|---|
|ECMWF 0,25°|23|599|85 %|29 %|
|ALADIN 2,3 km|11|262|86 %|40 %|

Cu incertitudinea satelitului inclusă, semnul CAPE este nesigur în toate punctele. Abaterea satelit − model (2,5–3,3 kg/m²) este mai mică decât incertitudinea satelitului (3,8 kg/m²). „Depinde” înseamnă aici că o distribuție schimbă clar CAPE, iar alta nu îl schimbă sau îl schimbă invers.

**Verdict: NECONCLUDENT**, fără aport dovedit. Ajustarea CAPE cu TCWV nu intră în CI-4 C pe acest lot. TCWV poate rămâne predictor simplu, de testat. 12 treceri ALADIN au eșuat (puncte în afara domeniului sau timp depășit); completarea lor, 52815323058, este în curs.

### 19.3 Ablația

- Lotul vechi, 52619240056, rejudecat (52818281769): 0 emiteri validate din 39. Nu are intrări înghețate și nici proveniență radar. Rămâne diagnostic.
- Lotul înghețat, prima parte (52829161399): 2 emiteri din 3 trec de validare; prima are numai 60 de minute de istoric. Ora recepției volumelor radar nu s-a păstrat, deci validarea cauzală completă nu se poate susține pe acest lot. Termenul nominal +180 min are efectiv 158 de minute de la prognoza gata. Lotul durează până în jurul datei de 4 ianuarie; sub 5 zile nu se dă niciun scor.
- Fidelitatea față de fișierul publicat: peste 99 % pixeli identici, dar cantitatea diferă de la 0,65 la 1,18. Vremea este aproape uscată.

### 19.4 Comparația vizuală (52814596029, 52798633841 pentru inventar)

**RETRASĂ (B47-10, B47-11).** Câmpul nu era candidatul exact, iar inițierea se judeca la alt termen. Rămâne scrisă numai ca urmă. Valabilă este secțiunea 20.1.

Pagina: `nowcast27/pagina_31_12/`. Vara: metoda 0–3 h refăcută și candidatul înghețat, aceleași 13 zile, aceleași emiteri. Iarna: fișierul real al portalului, 37 de emiteri, 29–30.12. Pixeli de 4 km²; unde nu există prognoză, ploaia este ratată.

|Galați 100 km|+60, operațional → candidat|+120, operațional → candidat|
|---|---|---|
|POD ≥ 5 mm/h|0,368 → 0,456|0,229 → 0,295|
|Alarme false ≥ 5 mm/h|46 198 → 43 352|56 877 → 55 648|
|Structura fină (1 = radar)|1,01 → 0,47|1,08 → 0,35|
|Percentila 99, mm/h (radar 13)|14,6 → 10,2|17,1 → 9,8|
|Celule ≥ 2 mm/h găsite|582 → 300 din 1 395|392 → 170 din 1 434|
|Celule false|809 → 208|1 060 → 231|
|FSS la 42 km|0,877 → 0,865|0,718 → 0,696|

- **Câștigul de POD vine împreună cu o netezire puternică.** Candidatul pierde mai mult de jumătate din celulele găsite de metoda actuală la +120 min. Aceasta nu se vedea în scorurile pe pixeli.
- Galați 60 km, ≥ 5 mm/h: alarme false +5 % la +120, +8 % la +180. NEADMIS, neschimbat.
- **Inițierea fără ecou:** în România, 0 din 50 de celule la +60 și 0 din 35 la +120, la amândouă (≥ 2 mm/h la cel mult 10 km). La celulele de lângă o furtună existentă, +60: 8 din 38 la metoda actuală, 3 din 38 la candidat.
- **Portalul real, iarna:** la ≥ 0,5 mm/h în România, 929 lovite, 2 561 ratate și 1 588 false la +30; de la +180 înainte, aproape nicio lovitură și de 2,9–3,8 ori mai multă cantitate decât radarul. Aproape uscat: nu se generalizează. Pentru 4–8 h nu există candidat.

## 20. Răspuns la reauditul 8234746144 (31.12.2026)

### 20.1 Comparația exactă (52845289817 și 52859541135)

**B47-10.** O singură definiție a candidatului, `candidat.py`, folosită și de banc, și de hărți. Contraexemplul auditorului este test: acum dă 1, nu 5 mm/h. Dovada pe date: lovitele, ratatele, falsele și corectele sunt **identice cu runda 5 în 1 404 tabele din 1 404** (13 zile × 3 domenii × 6 termene × 2 variante × 3 praguri). Prima trecere avea 1 296: lipsea o emitere din 25.08 fără cadru la 09:00, care trebuie numărată la ratate. Structura folosește același câmp desfășurat la 1 km; media lui pe 2 km este câmpul înghețat.

Pagina: `nowcast27/pagina/`, construită în rulare numai din fișierele publicate, și ca fișier de sine stătător. Are radarul la emitere, radarul la valabilitate și ambele prognoze; „nemăsurat” și „fără prognoză” sunt separate de „uscat”.

Celule = arii de ≥ 10 km² cu ≥ 5 mm/h, la 1 km; pereche = aceeași oră, centre la ≤ 20 km (distanță euclidiană), arii comparabile (≥ 0,25), unu la unu:

|România|Radar|Metoda paginii|Candidat|
|---|---|---|---|
|Celule la +60|12 069|11 731|2 811|
|… cu pereche||4 504|1 302|
|Celule la +120|11 966|11 258|1 917|
|… cu pereche||2 555|450|
|Maximul celulei față de radar, +60||1,03|0,60|
|Se despart / se contopesc, % pe 5 min|18,1 / 17,7|16,8 / 16,8|6,6 / 7,9|
|Apar / dispar, % pe 5 min|12,7 / 13,9|2,8 / 3,4|2,2 / 11,0|

|Galați 100 km|+60, pagină → candidat|+120, pagină → candidat|
|---|---|---|
|POD ≥ 5 mm/h|0,368 → 0,456|0,229 → 0,295|
|Alarme false ≥ 5 mm/h|46 198 → 43 418|56 877 → 55 748|
|Celule cu pereche|594 → 171 din 1 590|438 → 71 din 1 628|
|FSS la 1 km / 41 km|0,538 / 0,879 → 0,591 / 0,865|0,394 / 0,721 → 0,447 / 0,696|

- **Verdict: NEADMIS, iar netezirea este acum motiv de sine stătător.** Candidatul pierde trei din patru celule la +60. La scara de 41 km este mai slab decât pagina, cu intervalul pe zile sub zero în toate trei domeniile la +60.
- Galați 60 km, ≥ 5 mm/h: alarme false +5,4 % la +120 și +8,4 % la +180.
- Deplasarea perechilor nu are abatere sistematică mare la niciuna (sub 1,4 km la +60 și +120, Galați 100 km și România). Perechile sunt însă numai celulele regăsite.
- „fin” este energia abaterii log-ratei de la media pe 21 km, relativă la radar, fără marginile măștii: nu este „procent de structură”.
- Percentila 99 se dă numai pe emiterile comune; separat, emiterile cu ploaie observată unde prognoza nu are nicio ploaie.
- S-PROG nu se mai reglează pe aceste 13 zile.

**B47-11.** Fiecare naștere se judecă la timpul efectiv emitere → naștere, din 5 în 5 minute; clasa se calculează pentru același termen și aceeași origine. Emiterile fără deplasare sau fără prognoză rămân la ratate, numărate separat. În România, clasa „nouă”: 247 de perechi emitere–naștere, **0 prinse** de amândouă, la ≥ 2 și ≥ 5 mm/h. Cutii negative măsurate în aceeași clasă: 652 572; dintre ele au primit ≥ 2 mm/h 74 (pagina) și 29 (candidatul). Clasa „adusă”, +120: 10 din 56 pagina, 6 din 56 candidatul; cu ≥ 2 mm/h în 25 715, respectiv 11 558 din 62 039 de cutii fără naștere. Raza de 10 km este numai toleranță de loc, nu performanță.

### 20.2 Ablația (B47-6c, 52846561932)

Planul se citește din manifestul procesului (`plan.json`, de acum înainte) sau, pentru lotul în curs, din jurnalul fiecărui job; niciodată din fișierele existente. Absența simultană A și B se vede la mijloc, la început și la sfârșit. Plan necunoscut: nimic validat. Ora recepției lipsă: numai diagnostic.

**Consecință: lotul înghețat trece de la 2 validate din 3 la 0 din 3** (una cu istoric scurt, toate fără ora recepției radarului). Lotul nu se repornește și nu va putea da o validare cauzală, oricâte zile strânge.

### 20.3 Inventarul nașterilor, 62 de zile (52798633841, închis)

**B47-8b, controlul final:** 57 de zile au 301 cadre din 301. Lipsesc: 29.07 09:15; 13.08 20:30; 24.08 21:55; 25.08 09:00; 07.08, 102 cadre de la 13:15. Niciunul nu este cadrul de la 05:00, deci nicio zi nu se reface.

|Nașteri sigure|Total|Zile|Zile cu clasa „nouă”, +60 / +120 / +180|
|---|---|---|---|
|România|362|41|34 / 27 / 26|
|Galați 100 km|32|17|8 / 6 / 6|
|Galați 60 km|14|11|5 / 2 / 2|

**La Galați sunt sub 10 zile: NECONCLUDENT acolo, oricare ar fi scorul CI-Guard.** În România se poate face prima probă.

### 20.4 Colectorul local

- Oprire între cele două scrieri ale unei revizii: numărul se alege liber pe disc și în manifest; perechea cere același identificator; prima captură întreruptă se încheie numai cu aceiași octeți; reviziile întrerupte apar separat în raport și nu se șterg. Test cu procesul oprit în 16 situații.
- **Corecție la 19.1:** la epuizarea reîncercărilor, fișierele `.part` și `.etag` rămân, pentru reluare. Se numără acum în spațiul folosit și apar în raport.
- Windows, 52845370390: 33 + 21 de teste. Amprente `5b23f37d`, `9534a1dc`. **D reală: tot neverificată.**

### 20.5 CAPE Sharpening

**52815323058 s-a oprit la limita jobului de 120 de minute**, nu din cauza datelor: cereri Open-Meteo cu așteptare de 180 s, repetate la înjumătățirea punctelor din afara domeniului. Trecuseră 9 din cele 12 treceri; celelalte 3 au fost rulate separat (52845289784), cu același calcul și aceleași criterii.

ALADIN, acum complet, 23 de treceri: semnul CAPE depinde de distribuția umezelii în 577 din 657 de puncte (88 %) și, cu incertitudinea satelitului, în 614 din 614; CIN în 228 din 606 (38 %), respectiv 297 din 468 (63 %). **Verdict neschimbat: NECONCLUDENT.**

TCWV, ambele sensuri (52851770730): medie → mediană pierde 63 și câștigă 2 468 de celule; minimul de 3 pixeli pierde 249; total utilizabil 785 294. Pragul de 6 nu se schimbă. Galați 100 km, utilizabil ≥ 50 %: 0 din 25 de zile la 10 UTC, 13 la 11 UTC, 14 la 12 UTC.

### 20.6 CI-Guard, prima probă

Protocolul (PROTOCOL_CI, secțiunea 10) este înghețat în `bc63934`, înaintea oricărui scor. Predictorii se adună pentru toate cele 62 de zile (52848644878 și 52856045419): vârfurile norilor, masca, indicii de instabilitate, fulgerele și ECMWF 0,25°, fiecare numai dacă era publicat la emitere. **Niciun rezultat încă.**

## 21. Răspuns la reauditul 8244878610 și la cele trei cereri din 31.12.2026

### 21.1 B47-12, B47-13, B47-14, înaintea oricărui scor

- **B47-12.** `ci_ecmwf.py`: un fișier vine întreg de la o singură oglindă; fiecare bucată trebuie să aibă exact Content-Range-ul cerut, aceeași mărime totală și același ETag; fiecare mesaj GRIB se verifică (parametru, nivel, rulare, termen, cumul, grilă, unități). Ora rulării = maximul orelor indexului și ale tuturor bucăților; fără oră, rularea nu intră. 11 teste, cu mesaje GRIB adevărate. **Lotul: 62 de zile din 62, 5 rulări din 5, toate câmpurile (85 250), 0 respinse** (52907901876). Datele aduse înainte, fără aceste verificări, nu au fost folosite.
- **B47-13.** Nicio oportunitate nu mai iese din tabel. Se numără planificatele, nașterile, nesigurele, nemăsuratele și lipsurile, pe termen și domeniu. Masca comună și sistemul întreg se dau separat, cu rezerva scrisă dinainte. CI-2 citea satelitul cu vântul modelului: se numește CI-2V, iar varianta numai din satelit este CI-2F.
- **B47-14.** Blocuri de 3 zile cu zi tampon; separat, varianta cronologică. „La FA egal cu numărul nașterilor” se tipărește ca oracol, numai diagnostic. Toate variantele, pe aceleași cutii. Protocolul (secțiunea 11) și CI-Guard Next sunt înghețate în `d554bb9`, înaintea rulării.
- Ablația: „emiteri validate” este acum separat de „intră numai ca diagnostic”.

### 21.2 CI-Guard, prima probă (52912084575): poarta NU este trecută

România, masca comună, blocuri de 3 zile. Diagnostic de dezvoltare: ora publicării modelului este un proxy.

|Termen|Nașteri|CI-3: prinse|CI-3: alarme false|CI-3, Brier față de CI-0|N1 față de CI-3|
|---|---|---|---|---|---|
|+60|55|2|1 441|−0,0055 [−0,013; +0,001]|+0,0038 [−0,002; +0,010]|
|+120|47|2|513|−0,0074 [−0,018; +0,0002]|−0,045 [−0,109; +0,001]|

- Poarta cerea ca CI-3 să bată CI-0 la +60 **și** la +120. Nu o face la niciunul. **Nu se trece la câmpul de intensitate.**
- Există semnal, dar slab: la +120, precizia–detectarea este 0,0015 față de o frecvență de 0,0001. Pentru avertizare nu folosește: 257 de alarme false la o celulă prinsă.
- **N1 (CIN, evoluția lui, convergența, fluxul de umezeală) nu îl bate pe CI-3.** Aceasta infirmă aportul ECMWF 0,25° pe acest lot, nu mecanismul.
- Varianta cronologică (august, 22 de nașteri la +120): aceeași concluzie.
- Galați 100 km: 6 zile cu nașteri la +120; Galați 60 km: 2. **Fără verdict.**
- Predictorii nu se mai reglează pe acest lot.

### 21.3 CI-Guard Next, pasul N2

- Norii la rezoluția nativă (CTTH, tip, fază, mască), din 10 în 10 minute, pentru cele 13 zile: 52915227448, în curs. Circa 1 MB pe scanare, fără mediere.
- `nori.py`: întâi deplasarea, apoi legarea norului după poziția mutată. **Controlul cerut:** o scenă numai mutată, cu 78 km/h, dă creștere zero (mediană sub 0,5 K); judecată pe loc, aceeași scenă arată la un sfert din pixelii cu nor o răcire de peste 8 K, care nu există. O răcire de 8 K se regăsește în mișcare. Sunt scene făcute de noi: dovedesc metoda, nu vremea.
- OCA (160 MB pe scanare) rămâne pentru câteva zile alese. 
- **Recuperarea datelor din iunie–august 2026 (52907901920):**

|Colecția|Zile fără nimic|Zile incomplete|Probă de descărcare|
|---|---|---|---|
|0662, 0665 (FCI L1c)|0 din 92|24.06, 12.08|fâșiile se descarcă separat; **încă nu se deschid** cu biblioteca folosită|
|0678, 0680, 0681, 0683, 0684|0 din 92|24.06, 12.08|bună, 4–167 MB pe scanare|
|0691 (fulgere)|0 din 92|19.07, 12.08|bună|
|1121, 1122 (TCWV)|1–15 iunie lipsesc din catalog|16.06, 5–6.07 și altele|bună, 461 și 331 MB|

Catalogul spune ce există acum, nu cât se păstrează.

### 21.4 Pagina și Chrome

- Galați 60 km se alege separat în hărți, în tabele și la inițiere; termenele +90 și +150; numărul zilelor; intervalele POD și ale alarmelor false; „fără prognoză” separat de „nemăsurat”.
- Textul despre deplasare este corectat: distanța medie până la pereche (10,5 și 11,1 km la +60) nu este abaterea sistematică.
- **Potrivirea globală** (număr maxim de perechi) dă 4 716 și 1 319 în loc de 4 504 și 1 302: concluzia nu se schimbă. Cu **toate** perechile de margini ≤ 3 km, contopirile în România sunt 23,0 % în radar, 27,4 % la pagină, 12,3 % la candidat.
- Test în Google Chrome adevărat, la 1440×900, 390×844 și 360×800, cu și fără rețea: `test_browser.py`. Ferestrele de telefon sunt emulate cu atingere; **nu este un telefon fizic**. Capturile: `nowcast27/pagina/dovezi/`.

### 21.5 EUMETSAT și MTG-S1 IRS

`MTG_S1_IRS.md`. API 2 cu OAuth2: catalog identic în 20 din 20, octeți identici în 8 din 8 (52913739255). IRS nivel 1 este în catalog (0737 și 0741); **nivelul 2 nu este încă**. Colectorul de pe D: nu folosește EUMETSAT.

### 21.6 Ce rămâne deschis

Raportul real de pe D:; IRS nivel 2; aportul fiecărui model de înaltă rezoluție (fără arhivă de vară pentru IMGW, ALARO-4 și ARPEGE 0,05°); 4–8 h: lotul continuă în PR #45, fără candidat; CAPE Sharpening: NECONCLUDENT; candidatul 0–3 h: NEADMIS.

## 22. Modele AI preantrenate pe radarul ANM; reauditul din 31.12.2026, 09:04 și 09:39

### 22.1 Ce rulează, demonstrat

|Model|Ponderi|Intrare → ieșire|Resurse măsurate, GitHub, 4 procesoare|
|---|---|---|---|
|IRENE (FBK, BSD-2)|HF 6a37e54c, SHA-256 58df5c2d…|6 cadre → +60 min, 10 membri|28–67 s pe emitere, 3,2 GB|
|DGMR (DeepMind, cod Météo-France, Apache-2.0)|1536×1280, SHA-256 f08e1548…|4 cadre → +90 min, z = 0|54–104 s pe emitere, 12,5 GB; fără memorie de schimb cade (52920926901)|
|RainNet v1.0 (MIT)|Zenodo 3630429, SHA-256 0a511fbf…|4 cadre → +60 min, determinist|54 s pe emitere|

Fără placă grafică, fără reantrenare, fără servicii cu plată. DGMR cu mai mulți membri nu încape în timpul unei emiteri din 5 în 5 minute pe aceste mașini; nu este propunere operațională.

### 22.2 Primul caz: 27.08.2026, 16:00 UTC (rularea 52926131495, cod fe98dff)

Un singur caz, ales înaintea scorurilor dintre cele cinci emiteri fixe ale paginii. **Nu este verdict.** +60 min, ≥ 2 mm/h, pixeli de 2 km:

|Produs|România POD|FA|CSI|Galați 100 km POD|FA|CSI|
|---|---|---|---|---|---|---|
|metoda portalului|0,463|2.068|0,286|0,628|1.280|0,358|
|candidatul înghețat|0,472|1.829|0,305|0,738|1.525|0,389|
|IRENE, media|0,582|1.266|0,421|0,649|567|0,487|
|IRENE, PMM|0,500|1.011|0,383|0,534|394|0,434|
|IRENE, un membru|0,353|603|0,298|0,601|439|0,477|
|DGMR|0,755|3.921|0,346|0,858|1.575|0,445|
|RainNet|0,493|1.308|0,354|0,721|902|0,471|

Contra: la ≥ 5 mm/h, +60, România, media IRENE are POD 0,212 față de 0,253 la portal; percentila 99 este 12 mm/h față de 103 măsurat; cantitatea este 43 % din cea măsurată; din 29 de celule observate prognozează 5, iar portalul 33. DGMR umple golul dintre benzi cu ploaie care nu a existat. Singura naștere nouă din România la +60 nu a fost prinsă de niciun produs. IRENE și RainNet se opresc la +60, DGMR la +90: **niciunul nu poate îndeplini singur criteriul de la +120 și +180**.

### 22.3 Golurile de măsurare și prognozele indisponibile

Proba golului (52927310589): un disc de 60 km cu ploaie măsurată se șterge din intrare. În disc, la +60 și ≥ 0,5 mm/h:

|Model|Cazuri|POD|FA|În inelul 0–30 km, FA|
|---|---|---|---|---|
|IRENE, un membru|9|0,524 → 0,017|4.609 → 27|−4 %|
|DGMR|4|0,826 → 0,167|5.541 → 282|−23 %|
|RainNet|7|0,659 → 0,000|3.828 → 0|−30 %|

**Observația auditului este confirmată:** un gol nemarcat arată ca o scădere falsă de 95–100 % a alarmelor false, iar la DGMR și RainNet efectul iese și în afara lui. Dincolo de 60 km este mic, cu excepții la ≥ 5 mm/h, unde cazurile sunt puține. Regula, scrisă înaintea scorurilor pe 13 zile: fără măsurătoare în ultima imagine = fără prognoză, nu „fără ploaie”. Judecătorul raportează separat *toate emiterile planificate*, *comun*, *departe de goluri* (peste 50 km), *lângă goluri* și *necomun*, cu pixelii fără prognoză și ploaia de sub ei.

În primul caz, la +60 în România: 281 de pixeli necomuni, 122 fără prognoză la portal, niciunul cu ploaie; cifrele de mai sus sunt practic aceleași pe masca comună. Departe de goluri, ≥ 2 mm/h: portal POD 0,459, FA 1.928; media IRENE POD 0,604, FA 1.160. Lângă goluri: 0,471 și 140, față de 0,542 și 106. Primul caz a fost judecat înaintea regulii, deci golurile din intrare erau încă zerouri.

### 22.4 B47-15 … B47-19

- **B47-15, B47-16:** `nori.py` rescris: lipsă, invalid, senin măsurat, nor măsurat; fiecare nor vechi se mută cu numele lui. 16 teste. Niciun scor N2.
- **B47-17:** numărătorile folosesc condiția de alegere. La +120 în România: 73.458 nemăsurate pe loc + 41.396 nemăsurate la locul mutat = **114.854**, exact rezerva CI-1; scanări lipsă 0; 15 dintre ele sunt nașteri.
- **B47-18:** abaterea este scrisă în `PROTOCOL_CI_NEXT.md`; rezultatul original rămâne; varianta corectată ar fi N1b și nu s-a rulat.
- **B47-19:** diagnosticul limitează alarmele în total. La +120 în România, sistemul întreg: 0 nașteri din 62 de alarme.
- Rularea repetată (52922040278) dă scoruri identice pe toate cele 314 rânduri; s-au schimbat numai numărătorile și diagnosticul.

CI-Guard la +120, ≥ pragul învățat, România:

|Judecata|Nimerite|Nașteri|Alarme false|
|---|---|---|---|
|mască comună, CI-3, blocuri|2|47|513|
|sistemul întreg, blocuri|**4**|62|**1.608**|
|sistemul întreg, cronologic|**0**|29|**479**|

CI-Guard rămâne respins. Cele 310 înregistrări ECMWF = 249 de inițializări distincte.

### 22.5 Soluțiile externe

|Soluție|Cod|Ponderi|Produs peste România|Ce o blochează|
|---|---|---|---|---|
|Global MetNet|da|**nu**|**da**: prognoze refăcute din 2020, din 3 în 3 ore, și în timp real din 30 în 30 de minute; 5 km, 15 min, 12 ore; `projects/global-precipitation-nowcast/assets/metnet_nowcast`|contul Earth Engine și formularul de condiții, ale proprietarului|
|NWC SAF GEO v2025.2 (GEO-CI 3.0, RDT-CW 6.0)|da, după licență|nu este rețea|se rulează local din FCI L1c; are mod de reprocesare|licența semnată; mașini testate cu 32 GB RAM; circa 75 GB la instalare și cel puțin 500 GB recomandați la operare|
|DDMS|da, MIT|da, 349 MB|nu; învățat pe FY-4A, 4 km, 15 min|recalibrarea canalelor FCI; netestat|
|FMI-PPN|da, MIT|nu are|nu|aduce pysteps, pe care îl avem deja|
|SINFONY, KONRAD3D (DWD)|nu am găsit cod public|nu|numai grila germană|fără România|
|MEANDER (Ungaria)|nu am găsit|nu|date deschise, grila pornește la 48,8°N, 15,7°E și are 220 × 355 puncte la circa 2 km|acoperă cel mult vestul țării; Galațiul nu|
|INCA-CE|proiect încheiat în 2013|nu|România nu a fost între țările partenere|numai metoda|
|INCA-PL, SCENE (Polonia)|nu am găsit|nu|sistem național polonez, până la 8 ore; nicio acoperire a României găsită|–|

### 22.6 Producția, afectată de cercetare

Între 07:57 și 08:27 UTC, prea multe rulări de cercetare simultane au ocupat mașinile GitHub. Lucrările radar au așteptat până la 13 minute, 4 rulări au fost înlocuite de următoarele, iar două actualizări reușite au stat la 16 minute una de alta în loc de 5. Am oprit RainNet pe 13 zile și judecata abia pornită; rularea de la 08:31 a pornit în 6 secunde. Limita este de acum **12 lucrări de cercetare simultane**.

## 23. Reauditul din 31.12.2026, ora 12:18: producția, judecătorul, protocolul

### 23.1 Producția: limita de 12, măsurată (`nowcast27/garda.py monitor 24`)

Ultimele 24 de ore până la 10:20 UTC, 539 de lucrări ale fluxului radar care au primit mașină. Se numără numai așteptarea unei mașini, nu rândul propriu al producției.

|Lucrări de cercetare în același timp|Lucrări radar|Mediana|p95|Maxim|Peste 60 s|
|---|---|---|---|---|---|
|0–8|165|7 s|17 s|22 s|0|
|9–12|244|6 s|18 s|22 s|0|
|peste 12|130|8 s|542 s|**916 s**|**23**|

Limita de 12 este deci susținută de date: 0 întârzieri din 409. **Raportul din secțiunea 22 era incomplet:** au mai fost întârzieri și în 30.12, mai mari, la 12:02 (916 s), 15:02 (759 s) și 15:17 UTC (603 s), cu 17–18 lucrări de cercetare. Cel mai lung gol dintre două actualizări reușite a fost de 31 de minute, 30.12, 12:02–12:33 UTC. Nu fuseseră observate atunci. Vârful a fost de 20 de lucrări simultane.

Garda este primul pas al fluxurilor noi: numără lucrările din **toate** fluxurile de cercetare și se oprește înainte de orice calcul dacă sunt peste 12 sau dacă o lucrare radar a așteptat peste 60 s în ultimele 16 minute. 6 teste. Limita ei: fluxurile pornite înainte (IRENE-180, arhiva N2, ablația, ARPEGE) nu o au; ele au numai plafonul propriu, împreună cel mult 8. Verificarea de după limitare este mai jos.

**Verificarea după limitare** (`garda.py monitor 22`, 31.12.2026 10:30 – 01.01.2027 08:30 UTC), 534 de lucrări ale fluxului: 267 „radar”, 267 „produse”.

|Lucrări de cercetare în același timp|Lucrări|Mediana|p95|Maxim|Peste 60 s|Anulate înainte de pornire|
|---|---|---|---|---|---|---|
|0–8|478|2 s|18 s|23 s|0|14|
|9–12|56|6 s|21 s|22 s|0|2|

- **Vârful:** 12 lucrări, 31.12, 10:42 UTC; 0 minute peste 12.
- **Anulările:** 16, toate fără niciun pas pornit: 15 „produse” și una „radar” (31.12, 22:15 UTC). Fiecare a fost înlocuită cât aștepta la rândul propriu al producției.
- **Imaginile noi pe site, estimate din punerile Pages:** 262; intervalul median 4,9 minute, p95 7,4, maxim **10,4 minute** (01.01, 07:02–07:12 UTC), singurul peste 10. De la ora imaginii la site: median 12,2, p95 14,6, maxim 17,9 minute.
- **Ce nu arată:** încărcarea de 9–12 a cuprins numai 56 de lucrări; după trecerea la cel mult 2 lucrări în grupul `cercetare`, încărcarea a fost mică. Perioada este deci o dovadă pentru funcționarea limitei, dar slabă pentru pragul de 12 în sine. Legătura cu întârzierile din 30–31.12 este o asociere.
- **Judecata v2 (52949988245):** încheiată cu eroare, 8 zile din 13; scorurile nu se folosesc.
- **IRENE +180 (52945725759):** încheiată, 13 zile din 13, 31.12, 21:34 UTC. Prognozele nu sunt judecate.

### 23.2 Judecătorul, versiunea 2

Masca Brier comună, nașterile și cutiile fără naștere până la +180, zile și produse lipsă explicite cu judecată pereche, clase de intensitate care nu se suprapun, POD, FA și CSI la ≥ 10 și ≥ 20 mm/h, structura și celulele la +120 și +180. Rularea 52934431903 a fost oprită; din ea nu se citează niciun scor. Un control: proba locală a găsit o eroare de cheie la controlul de identitate, după adăugarea pragurilor noi; corectată înainte de rulare.

### 23.3 Cronologia și Global MetNet

Formularea cronologică este corectată în `PROTOCOL_AI.md`. MetNet: trei întârzieri fixate dinainte (60, 90, 120 de minute), emiteri comune, sistemul complet cu revenire la portal, grila nativă de 0,05° cu mediere conservativă. Accesul la colecție **nu** este obținut.

### 23.4 ICON-IL: cheia primită nu deschide modelul

Rularea 52949106139, numai citire, cheia numai în antet. Cheia este bună, dar pentru API-ul de observații: 196 de stații, 175 active, între 29,55–33,24° N și 34,39–35,80° E, adică numai Israelul. Date la 10 minute și la un minut: ploaie, temperatură, umezeală, vânt, radiație, la câteva stații presiune. Niciun GRIB, niciun punct din România.

Pagina publică a produselor (52949420340) listează fișierele ICON-IL, 2,8 km, 90 de ore, dar nu dă nicio adresă de descărcare; accesul se dă după semnarea condițiilor, la cerere, iar datele acoperă numai ultima lună. Rămâne ca proprietarul să ceară explicit accesul la fișierele de model. Dacă îl primește, arhivarea trebuie pornită imediat; vara 2026 nu se poate recupera de acolo.

## 24. Reauditul 9907b5a și soluțiile internaționale (31.12.2026, 12:45–13:15)

### 24.1 Producția: garda versiunea 2 și drumul imaginii până pe site

`garda.py`, 11 teste. Monitorul cuprinde acum toate ramurile (în 24 de ore: 527 de lucrări pe `nowcast-2027-research`, 5 pe `arpege-005-test`, 2 pe `prognoza-4-6h`), lucrările anulate înainte de pornire, suprapunerile și vârful exact. Fereastra: 30.12, 10:50 – 31.12, 10:50 UTC.

|Lucrări de cercetare|Lucrări radar|Peste 60 s|Maxim|Anulate înainte de pornire|
|---|---|---|---|---|
|0–8|160|0|22 s|7|
|9–12|268|0|22 s|12|
|peste 12|156|31|916 s|26|

Plafonul a fost depășit 382 de minute din 24 de ore, cu vârful de 20. Suprapuneri între lucrări de producție cu același nume: niciuna.

**Efectul asupra vizitatorului a fost mai mare decât am raportat.** O imagine radar este „pe site” când se termină punerea GitHub Pages, nu când se trimite. Din 276 de imagini noi: mediana de la ora imaginii la site 11,8 minute; între două imagini noi mediana 5,0 minute, p95 7,8. Dar au fost trei goluri mari, toate cu peste 12 lucrări de cercetare:

|Fără imagine nouă pe site, UTC|Durata|
|---|---|
|30.12, 14:56 – 15:52|**56 de minute**|
|31.12, 07:47 – 08:26|**39 de minute**|
|30.12, 11:51 – 12:24|**33 de minute**|

În aceste intervale punerile pe site au fost anulate una după alta, fiindcă fiecare aștepta o mașină și era înlocuită de următoarea. Cifra de „31 de minute” din secțiunea 23 măsura rulările, nu site-ul, și se înlocuiește cu acestea.

**Porniri simultane.** Fiecare lucrare își află locul din aceeași listă, ordonată după ora pornirii; trec exact primele 12. Verificat pe 300 de simulări cu liste întârziate. Limita: fluxurile pornite înainte folosesc garda veche sau niciuna. Verdictul pe 24 de ore se dă numai pe intervalul de după reducere.

### 24.2 Judecata

`valideaza.py` (8 teste) verifică, înaintea scorurilor, toate cele 13 zile, ponderile, membrii, pașii, forma, marcajele de lipsă, probabilitățile între 0 și numărul membrilor și faptul că nu cresc cu pragul. Judecătorul refuză probabilitățile nevalide, iar produsele cerute și lipsă din toate zilele nu mai pot trece neobservate. Judecata în curs, 52949988245, a pornit înaintea acestor verificări; intrările ei se validează separat, înainte de a citi scorurile.

**+120 și +180.** DGMR se oprește la +90 prin construcție și **nu** se prelungește. IRENE la +120 și +180 există numai ca extrapolare (52945725759). Comparația cerută la +120 și +180 se face deci cu IRENE-180, NowcastNet și STEPS cu model, nu cu DGMR.

### 24.3 Soluțiile noi

Inventarul complet: `nowcast27/ai/INVENTAR_INTERNATIONAL.md`. Probele minimale (STEPS cu ICON-EU, NowcastNet, EF4INCA, citirea codului MW-Nowcast, validarea intrărilor) stau pe rând într-o singură lucrare și **nu au pornit**: plafonul de 12 era plin. Nu s-a oprit nimic ca să li se facă loc.

ICON-IL rămâne indisponibil. Raportul colectorului real de pe D: lipsește încă.

## 25. Reauditurile independente 8252131797 și 8252443225 (31.12.2026)

Toate defectele au fost reproduse și corectate înainte de a porni vreo probă nouă. Fiecare contraexemplu al auditului este acum un test.

|Defect|Corectură|Test|
|---|---|---|
|NaN → 0 și infinit → 600 mm/h la NowcastNet; aceeași scriere era și la DGMR, IRENE, RainNet|`codare.py`: emiterea devine nevalidă|`test_codare.py`|
|12 mm/h dădea 11 mm la pas de 10 minute; se acceptau 10 din 12 pași|`prima_ora`: pașii proprii, toți prezenți|`test_rata_constanta_da_ploaia_orei`|
|golul la t−60 nu se vedea la NowcastNet|istoric pe model, straturi comune și native|proba pe câmpuri construite|
|13 zile cu una străină treceau drept complet|manifest fix de zile, produse, emiteri|`test_zi_straina_nu_tine_locul`|
|garda poate lăsa 13 din 13 la liste incomplete|grup de concurență „cercetare”: un singur flux nou, cel mult 2 lucrări; garda este a doua barieră și se închide dacă nu se găsește pe ea însăși|`test_contraexemplul_auditului`|
|așteptare 0 la suprapunere|„nesigură”, cu timpul brut separat|`test_peste_alta_nu_se_poate_desparti`|
|modelul lipsă devenea ploaie sau uscat; interpolarea muta ploaia|NaN păstrat, mască 2D, rată constantă pe oră|trei teste în `test_steps_model.py`|
|probabilități −1, zi fără nicio prognoză, ponderi nefixate treceau|respinse; amprenta ponderilor este obligatorie|`test_valideaza.py`|

**Ce rămâne nesigur.** Prognozele DGMR pe 13 zile au fost scrise cu vechea codare. Jurnalele au numărat valorile NaN la 78 din 624 de emiteri și au găsit 0; la celelalte 546 nu s-a numărat. La IRENE, 0 la probă; pe 13 zile nu s-a numărat. O valoare infinită ar apărea ca 60000 și validatorul o caută; un NaN deja scris ca 0 nu mai poate fi recuperat.

**Formulări corectate.** „0 din 428, 31 din 156” se referă la **toate** lucrările fluxului radar, nu numai la cele numite „radar”, și arată o asociere, nu o cauză dovedită. Golurile de 56, 39 și 33 de minute sunt **estimate** din punerile GitHub Pages, nu măsurate prin cereri la `frames.js`.

**Diagnosticul de iarnă al auditului** (26.12, 07:00 UTC, produsul portalului, ≥ 0,5 mm/h): Galați 60 km, +120: 15 lovite, 348 ratate, 94 false. Este măsurătoarea auditului, nu a noastră; confirmă că +120 este slab și în producție, pe un singur caz.
