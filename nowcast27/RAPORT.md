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

`evaluator.py`, 9 teste. Aceleași două cazuri de mai sus sunt acum numărate: 400 de alarme false, 49 de ratări.

## 3. OPERA supraestimează: măsurat

OPERA ACRR față de totalurile zilnice oficiale ANM, 01.07–30.09.2026. 12 672 de perechi stație–zi, 160 de stații, numai zile cu toate cele 24 de ore radar.

|Grup|Cantitate OPERA / ANM, cu interval 95 %|Suprafața ≥ 1 mm|Zile ≥ 25 mm: ANM → OPERA|
|---|---|---|---|
|Toate|**2,21** (1,97–2,52)|× 1,51|99 → 306|
|Toate, mediana pe 6 km|1,88 (1,72–2,07)|× 1,52|99 → 252|
|QI mediu ≥ 0,8|1,76 (1,61–2,05)|× 1,36|14 → 35|
|Sub 300 m altitudine|1,93 (1,67–2,27)|× 1,56|53 → 117|
|Peste 800 m|2,97 (2,53–3,59)|× 1,46|26 → 113|
|Galați, 100 km|1,79 (1,52–2,51)|× 1,65|18 → 32|

- În 6,2 % din zilele fără ploaie la pluviometru, OPERA arată cel puțin 1 mm.
- Observația proprietarului se confirmă, și la extindere, și la intensitate, în fiecare lună și la orice distanță de radarele ANM.
- **Un coeficient unic nu ajunge:** raportul se schimbă cu altitudinea, luna și calitatea.
- **Limite:** radarul vede 2 × 2 km, pluviometrul un punct, deci suprafața umedă iese mai mare și fără eroare. Aceasta nu explică dublarea cantității. Pluviometrele pierd și ele câteva procente la vânt. Cauza nu este stabilită. Comparația cu radarul ANM nu este încă făcută.

**Intervalul este cel corect.** Aceleași totaluri au fost comparate cu ferestre radar mutate: potrivirea maximă este la 06–06 UTC (corelație de rang 0,715; la ±3 h scade la 0,690 și 0,680). Raportul rămâne 2,0–2,5 la orice fereastră, deci nu vine din nepotrivirea orelor.

Rulările: 52519704951 și 52521719101.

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
|ALARO, AROME, ICON IMGW; ALARO ANM|**fără arhivă de vară**|numai prospectiv, din noiembrie și decembrie 2026|
|Iarnă, primăvară, toamnă|OPERA și volume ANM cel puțin până la 11.11.2026|inventarul pe episoade nu este făcut|

**Întrebarea „care model IMGW vede primul furtuna” nu are răspuns posibil din vara 2026.** Se poate răspunde numai din datele strânse până în mai–august 2027.

## 6. Ce urmează

1. Referința operațională pe vara 2026: motorul neschimbat, alimentat cu volumele ANM, pe episoade alese după pluviometre, nu după scor.
2. ANM față de OPERA și de pluviometre, pe aceleași episoade.
3. Fidelitatea 0–8 h, inclusiv +7 și +8 h.
4. Primul test: referința, S-PROG, LINDA, STEPS și ANVIL, la +15…+180.
5. Fulgerele pe toată vara; vârful norilor pe episoade.
