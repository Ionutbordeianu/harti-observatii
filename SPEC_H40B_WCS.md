# H40B: grila WCS comprimată, pentru paleta comună

27.12.2026. Specificație pentru interfață. Nimic nu este publicat sau activat. Pentru citirea la un punct rămâne WMS GetFeatureInfo.

Fișiere: `exemple/h40b_decodor.js` (decodor de referință, browser și Node), `exemple/h40b_wcs_20261224T1250Z.tif` (răspuns real), `exemple/h40b_test_asteptat.json`, `exemple/h40b_test.cjs`. Testul `node exemple/h40b_test.cjs` trece: 37 de puncte și toți cei 214 762 de pixeli, față de o citire independentă cu `tifffile`, plus 52 fișiere modificate intenționat, toate refuzate.

## Cererea

```
https://view.eumetsat.int/geoserver/mtg_fd/ows?service=WCS&version=2.0.1&request=GetCoverage
 &coverageId=mtg_fd__h40b&format=image/tiff&geotiff:compression=DEFLATE
 &subset=Lat(43.4,48.6)&subset=Long(20.0,30.0)
 &subset=time(%222026-12-24T12:50:00.000Z%22)
```

- Ghilimelele se scriu `%22`; altfel serverul întoarce 400.
- `geotiff:compression=DEFLATE` este obligatoriu: 19–48 kB. Fără el, 5,5 MB și până la 214 s.
- Termenele sunt din 10 în 10 minute. Ultimul se ia din GetCapabilities al stratului `mtg_fd/h40b`, nu din ceas. Întârziere obișnuită 24–31 min; maxim văzut 44.
- Fără cont. CORS: `*`.

## Răspunsul

|Element|Valoare|
|---|---|
|Tip|GeoTIFF, **big-endian** în probele citite, 643 × 334; decodorul acceptă ambele ordini *(corectat 27.12: scria little-endian)*|
|Valori|două benzi float64, **intercalate pe pixel** (intensitate, calitate)|
|Blocuri|dale de 512 × 336, comprimare 32946 (zlib), fără predictor; ultimele rânduri și coloane ale dalei sunt umplutură|
|Banda 1|`Instantaneous rain rate`, mm/h, multipli de 0,1|
|Banda 2|`Quality index`, %; **nu** este probabilitate de ploaie|
|Lipsă|−99, în eticheta `GDAL_NODATA`; devine `NaN`, niciodată 0|
|Sistem|EPSG:4326|
|Pas|0,015555555555555555° pe ambele axe|
|Originea|**marginea** de nord-vest a pixelului (0,0): 20,00444444° E, 48,59555556° N; rândul 0 = nord|
|Centrul pixelului (i, j)|lon = vest + (i + 0,5)·pas; lat = nord − (j + 0,5)·pas|

Marginea depinde de decupajul cerut, deci geometria se citește din etichete, nu se scrie fix în cod. Fiecare margine a răspunsului este la cel mult o jumătate de pixel de decupajul cerut.

**Ce verifică decodorul** (B43-3); la prima abatere aruncă eroare și nu se desenează nimic:

- GeoKeys: model geografic (1024 = 2), pixel ca suprafață (1025 = 1), EPSG:4326 (2048), unitate grad; orice cheie proiectată sau necunoscută se refuză;
- transformarea: fără rotație, pasul exact pe ambele axe, nordul sus, aliniere la grila H40B, un singur fel de georeferențiere;
- două benzi float64 IEEE, comprimare cunoscută, o singură imagine, dale complete, dimensiuni potrivite cu decupajul cerut;
- intensitate 0–500 mm/h, multiplu de 0,1; calitate 0–100, obligatorie unde există intensitate; valorile nefinite se refuză.

Dacă EUMETSAT schimbă legitim formatul, produsul devine „date indisponibile” până la actualizarea specificației. Atenție: descrierea serverului dă pentru origine **centrul** pixelului, iar fișierul dă **marginea**.

## Desenarea

1. Valoarea se rotunjește la 0,1, apoi se aplică regula comună `praguri[i] <= valoare < praguri[i+1]`, cu paleta de intensitate `OM.pr`.
2. Un pixel de grilă = o culoare, cu cel mai apropiat vecin. Fără netezire: pixelul real are 2 km sub satelit și este mai mare în România, iar grila serverului este deja eșantionată din el.
3. Grila este în grade. Pe hartă Web Mercator fiecare rând se așază după latitudinea lui; întinderea imaginii ca un singur dreptunghi deplasează valorile în mijloc.
4. Lipsă = hașură. Sub primul prag = transparent, cu textul „satelitul nu estimează ploaie”.
5. Calitatea nu schimbă culoarea. La sub 50 % se scrie „calitate scăzută”.
6. Lângă hartă: „estimat din satelit; poate rata ploaia slabă”, ora termenului și „© EUMETSAT 2026”.
7. Imaginea WMS și grila nu se afișează suprapuse: au palete diferite.

## Erori

Codul HTTP nu spune dacă un termen există. La probe, o oră între termene a dat 500, iar unele termene reale 503. Mesajul se alege din lista de termene din GetCapabilities, cu funcția `H40B.mesaj`:

|Situație|Afișare|
|---|---|
|termenul nu este în lista serverului|„termen inexistent”; cererea nici nu se trimite|
|termenul este în listă, dar vine 4xx, 5xx sau expiră timpul (60 s)|o reîncercare, apoi „termen anunțat, dar indisponibil acum”|
|lista nu a putut fi citită|„date indisponibile”|
|XML în loc de TIFF, fișier trunchiat, altă structură|„date indisponibile”|

Un termen lipsă **nu** se înlocuiește cu cel vecin sub aceeași oră.

## Încărcarea serverului

Antetul `x-rate-limit-limit` este 75 la WCS. Se cere un termen o dată, la alegerea utilizatorului, și se păstrează în memorie ultimele 6. Animația directă din browser nu este recomandată.

Pentru animație și pentru mulți utilizatori propun decodarea pe server, o dată la 10 minute: întregi de 16 biți, 9–27 kB pe termen. Cere un flux nou, deci aprobare separată.

## Ce nu se face cu această grilă

Fără cumule. Fără corectarea prognozelor sau a cumulelor radar, până la validarea pe episoade reprezentative, inclusiv convecție de vară. Fără completarea golurilor radar.
