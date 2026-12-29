# ARPEGE 0,05° (Météo-France, WCS): raportul probei, 29.12.2026

Ramură separată, `arpege-005-test`. Portalul, `main`, ponderile și evaluarea oficială nu s-au schimbat. Testarea tehnică și validarea meteorologică sunt raportate separat.

## Pe scurt

- **Tehnic, serviciul funcționează:** grilă reală de 0,05°, România și Galați acoperite, termene orare până la +48 h.
- **Ploaia la 0,1° este aceeași prognoză, luată din două în două puncte.** În cele 216 câmpuri comparate, punctele comune diferă cu cel mult 0,0095 mm. Varianta de 0,05° adaugă numai punctele dintre ele.
- **Nu se vede un câștig la +4, +5, +6 h.** Eșantionul este însă foarte mic; nu este o validare.
- **Produsul din portal este chiar ARPEGE 0,1° oficial**, luat prin Open-Meteo (secțiunea 6).
- **Monitorizarea de 72 h a pornit** pe 29.12.2026, 11:22 UTC (rularea 52509974784). Rezultatele se adaugă la final.

## 1. Autentificarea

|Încercare|Răspuns|
|---|---|
|fără cheie|401, cod 900902|
|cheie greșită|401|
|secretul, în antetul `apikey`|401, cod 900901|
|secretul, în `Authorization: Bearer`|**200**|

La 29.12.2026, 11:09 UTC, proprietarul a înlocuit tokenul cu o cheie „API Key” (rularea 52507782330): în antetul `apikey` răspunsul este 200, ca `Bearer` este 401. Cheia **expiră după 10 zile**, pe 8 ianuarie: ajunge pentru 72 h, nu și pentru validarea de 30 de zile.

**Protecția cheii:** o vede un singur pas, care folosește numai biblioteca standard Python; pleacă numai către `public-api.meteofrance.fr`, într-un antet, niciodată în adresă; redirecționările sunt refuzate; răspunsurile se verifică înainte de scriere. Decodarea și comparația sunt în joburi fără cheie. Jurnalele celor cinci rulări au fost căutate: niciun fragment de cheie. Setările mediului `arpege-test` (ramurile permise) nu au putut fi citite de aici; proprietarul trebuie să verifice că este permisă numai `arpege-005-test`.

## 2. Serviciul (rularea 52499837142)

| |0,05° EURAT|0,1° EUROPE|
|---|---|---|
|Grila, din DescribeCoverage|1481 × 1041, pas 0,05°|741 × 521, pas 0,1°|
|Domeniul|32 V–42 E, 20–72 N|același|
|Parametri|50|94|
|Rulări păstrate|18, circa 4 zile|18|
|Ploaia pe o oră|+1…+48 h|+1…+102 h|

Domeniul 0,05° este dedus din pas și numărul de puncte; colțurile din DescribeCoverage (−100…100, −10…80) sunt ale unui cadru general, nu ale grilei.

**Decodare independentă:** antetul GRIB2 citit direct din octeți și, separat, ecCodes dau același pas: 0,05°. Fereastra 43–49 N, 19–31 E are 29 161 de puncte, fără lipsuri; 1 450 sunt în 100 km de Galați, față de 366 la 0,1°.

**Atenție:** 0,05° este pasul grilei publicate, nu rezoluția modelului peste tot. ARPEGE are ochiuri variabile, de circa 5 km în Franța și mai mari cu distanța. Valoarea exactă la Galați nu am verificat-o.

## 3. Variabile

|Variabila|0,05°|0,1°|Observații|
|---|---|---|---|
|Precipitații, 1 h|da|da|și convectivă, stratiformă, zăpadă|
|Temperatură, umiditate 2 m|da|da||
|Vânt 10 m, rafale|da|da||
|Presiune la nivelul mării|da|da||
|Nebulozitate totală și pe etaje|da|da||
|CAPE|`CAPE_MAX`|`CAPE`|**nu sunt aceeași mărime**; nu se compară direct|
|CIN|în listă|în listă|în câmpul citit are peste tot −1100, adică marcaj, nu valoare: **nefolosibil**|
|Tipul precipitațiilor|la 60 min|la 60 min||
|Niveluri de presiune|numai temperatura pseudoadiabatică|da|pentru vânt și umezeală în altitudine rămâne necesar 0,1°|

Deci 0,05° nu poate înlocui singur 0,1° dacă sunt necesare câmpuri în altitudine.

## 4. Aceeași prognoză? (rularea 52503611965)

|Câmp|Puncte comune: diferența maximă|Puncte noi față de interpolarea grilei 0,1°: RMS|Abaterea standard a câmpului|
|---|---|---|---|
|Ploaie, mm/h|0,0095|0,017 (maxim 1,05)|0,14|
|Temperatură 2 m, °C|3,1 (RMS 0,20)|0,37|2,5|
|Umiditate 2 m, %|14,9 (RMS 0,15)|1,40|8,6|
|Rafală, m/s|2,5 (RMS 0,03)|0,49|3,1|
|Nori, %|0|4,8|33|

La ploaie, punctele noi conțin puțină informație peste o simplă interpolare. La temperatură și vânt, unele puncte comune diferă local; cauza nu este stabilită.

## 5. Scoruri vechi, numai exploratorii

Pe termenul de la începutul rulării, nu pe ora emiterii. Nu se folosesc la decizie; regulile noi sunt în `PROTOCOL.md`.

Aceleași 18 rulări (25–29.12), aceleași ore. Termenul este de la începutul rulării. Pluviometrele EUMETNET lipsesc 24–28.12, deci sunt numai 3–4 rulări pe termen; radarul orar ANM are 8–9. La ≥ 0,5 mm:

|Adevărul|Termen|POD 0,1° → 0,05°|FAR|CSI|Alarme false|
|---|---|---|---|---|---|
|Pluviometre|+4|0,565 → 0,565|0,567 → 0,567|0,325 → 0,325|17 → 17|
|Pluviometre|+5|0,650 → 0,550|0,500 → 0,542|0,394 → 0,333|13 → 13|
|Pluviometre|+6|0,458 → 0,458|0,593 → 0,607|0,275 → 0,268|16 → 17|
|Radar, România|+4|0,164 → 0,166|0,852 → 0,853|0,084 → 0,085|5 032 → 5 117|
|Radar, România|+5|0,182 → 0,190|0,886 → 0,883|0,075 → 0,078|5 078 → 5 139|
|Radar, România|+6|0,171 → 0,176|0,922 → 0,920|0,057 → 0,058|6 312 → 6 341|

Toate intervalele de 95 % pentru diferența de POD includ zero sau îl ating. La +5, scăderea la pluviometre înseamnă două stații. Lângă Galați nu a fost ploaie suficientă pentru un scor la 0,5 mm.

**Ce înseamnă +4…+6 h în practică:** rularea de la 06 UTC era încă incompletă la 10:20 UTC (208 din 219 acoperiri). Pentru o prognoză emisă acum, +4…+6 h cer deci termene ARPEGE mai mari, de circa +8…+17 h. Validarea se va face pe ora emiterii, nu pe începutul rulării.

## 6. Ce folosește portalul de fapt (rularea 52513480160)

Open-Meteo `meteofrance_arpege_europe`, aceleași două rulări (29.12, 00 și 06 UTC), 16 stații, față de fișierele oficiale. În celula pe care Open-Meteo declară că a folosit-o:

|Mărime|Diferența maximă față de 0,1° oficial|
|---|---|
|Ploaie|0,05 mm|
|Umiditate|0,5 %|
|Rafală|0,06 m/s|
|Presiune|0,05 hPa|
|Nori|0,5 %|
|Temperatură, fără altitudine|0,07 °C|

Toate sunt de ordinul rotunjirii. Două deosebiri vin din felul cerut de portal, cu altitudinea stației:

- **Altă celulă.** Open-Meteo alege la munte o celulă vecină, mai apropiată ca altitudine. Ploaia diferă atunci de celula cea mai apropiată cu până la 0,22 mm.
- **Temperatura este corectată cu altitudinea**, până la 7,7 °C la munte. Înlocuirea trebuie să păstreze această corecție.

**La o eventuală înlocuire:** 0,05° are ploaie orară numai până la +48 h, iar portalul folosește ARPEGE până la +72 h, deci 0,1° rămâne necesar după +48 h. ARPEGE trebuie înlocuit, nu adăugat: ambele rezoluții sunt aceeași prognoză și ar primi pondere dublă. Întoarcerea la Open-Meteo trebuie să fie automată când lipsește cheia, un câmp sau o rulare. În portal, ARPEGE nu intră în motorul radar 0–8 h; apare în meteograme și în evaluare.

## 7. Colectarea și monitorul, după auditul 8183130417

- **Setul cerut este scris explicit** (`cerut.py`): 102 câmpuri pe rulare. Fiecare fișier este verificat: parametru, rulare, interval, statistică, nivel, geometrie, lipsuri, limite. Ce nu trece rămâne lipsă și se cere din nou.
- **Manifest pe câmp, scriere atomică, SHA-256.** Un set este complet numai când toate cele 102 sunt valide.
- **Completitudinea listei** se compară cu numele exacte ale celor 219 și 268 de acoperiri (`acoperiri.json`), nu cu rularea precedentă. Toate cele 18 rulări din listă aveau exact aceleași nume. O listă trunchiată este respinsă.
- **Un singur plafon, 80 de cereri pe minut,** comun proceselor; fluxurile cu cheie au același grup și nu rulează deodată.
- **31 de teste**, cele mai multe pe un server HTTP real, local: redirecționare, cheie repetată de server, 401, 429, 5xx, întrerupere, fișier corupt, termen lipsă, cazul 5-3-3 din audit.
- **Proba reală (52508905797):** rularea 00 UTC, 102 din 102. Rularea 06 UTC, 101 din 102, din cauza unei conexiuni refuzate: manifestul spune incomplet, iar jobul iese cu cod 3, cum trebuie. Toate cele 203 câmpuri au valori identice în ecCodes. Cel mult 61 de cereri în 60 s. 25 din 228 de cereri au avut conexiune refuzată.
- Colectarea veche 52500405743, care declarase greșit 0,05° drept absent, rămâne cu cauza nestabilită. Acum un răspuns trunchiat sau o conexiune refuzată nu mai pot fi luate drept absență.

## 8. Arhivarea pe D:

|Varianta|Pe zi, 4 rulări|Pe an|
|---|---|---|
|Selecția probei: ploaie +1…+12, restul +4…+6, ambele rezoluții|circa 10 MB|circa 4 GB|
|0,05°, 11 variabile, +1…+48, fereastra României|circa 95 MB|circa 35 GB|

Estimări din mărimile reale ale fișierelor. Se recomandă prima variantă. Arhiva existentă nu a fost atinsă; adăugarea cere aprobarea proprietarului.

## 9. Validarea meteorologică: ce trebuie

- Cel puțin 30 de zile cu rulări păstrate, pe ora emiterii, cu ora reală de apariție.
- Pluviometre orare fără goluri și radar; praguri 0,1, 0,5, 1 și 2,5 mm; România și Galați (100 km).
- Înlocuirea se propune numai dacă numărul de alarme false nu crește și CSI crește la fiecare termen, cu interval peste zero. Dată fiind identitatea din punctele comune, un câștig mare la ploaie este puțin probabil.

Reproducere: `test_client.py`, `test_tehnic.py`, `test_reguli.py`; fluxurile `arpege005_proba`, `arpege005_monitor`, `arpege005_produs`, `arpege005_compara`.
