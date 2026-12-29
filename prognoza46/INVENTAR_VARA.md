# Inventarul datelor autentice, 01.07–30.09.2026

Verificat direct pe 29.12.2026: rularea 52477543550 (`inventar_vara.py`), rulările modelelor în 52490651224, radarul în 52480777253. Numai citire; niciun scor. Prognozele sunt rulări individuale, nu serii asamblate și nu reanalize.

## Acoperire

|Date|Sursa|Găsit în 92 de zile|Acoperire|
|---|---|---|---|
|OPERA ACRR, cumul pe 1 h, la 15 min|`openradar-archive`, CC BY 4.0|8 829 din 8 832|99,97 %|
|OPERA RATE, la 15 min|aceeași|8 828 din 8 832|99,95 %|
|OPERA DBZH, la 5 min|aceeași|26 385 din 26 496|99,6 %; 07.08 are 186 din 288|
|Volume radar ANM: Bârnova, Bobohalma, București, Craiova, Medgidia, Oradea, Timișoara|aceeași, `RO/<radar>/PVOL`|câte 64 368–65 535 de fișiere pe radar|92 din 92 de zile; București 91|
|ICON-EU GRIB2, rulările 00/06/12/18|`source.coop/dynamical`|368 din 368 de rulări|100 % ca dosare de rulare și variabilă|
|Totaluri zilnice oficiale ANM, qc = 0|portalul ANM|92 de zile, 156–160 de stații|circa 100 %|
|Pluviometre orare GHCNh|NOAA|9 stații cu ≥ 90 % din ore; 56 cu ≥ 50 %; 106 cu ceva|parțială|
|Pluviometre orare în 100 km de Galați|NOAA|9 stații, 333–1 833 din 2 208 ore|15–83 %|
|Rulări ECMWF 9 km, 00/06/12/18, la Galați|Open-Meteo `single-runs-api`|368 din 368, câte 48 de ore de ploaie|100 %|
|Rulări ICON-EU, la Galați|același|368 din 368|100 %|
|Rulări ALADIN CHMI, la Galați|același|366 din 368; lipsesc 29.07, 18 UTC, și 22.09, 06 UTC|99,5 %|

Arhiva OPERA și volumele se opresc pe **11.11.2026**. Arhiva ICON-EU de la source.coop ajunge acum la 03.12.2026.

## Colectat deja

Radarul pentru toată România, 30.06–30.09: ACRR orar și RATE la emitere, −15 și −30 min, plus indicele de calitate. 93 de zile, **niciun termen lipsă** din cele cerute, 0,24 GB în artefactele `p46_vara_radar_*` (90 de zile). Partea cu acoperire validă a ferestrei: 62 % în cea mai slabă zi, 70 % median; restul este în afara razei radarelor și rămâne „necunoscut”, nu zero.

## Predictori

- **ICON-EU, GRIB:** toți cei necesari la suprafață există în toate cele 368 de rulări: precipitații (totală, convectivă), CAPE, CIN, baza și vârful norilor convectivi, nori pe etaje, apa precipitabilă, umezeala și vântul. Umezeala și ascendența în altitudine sunt pe nivelurile modelului și cer conversie.
- **În API, la probele făcute:** ALADIN nu dă CIN; ICON-EU nu dă ascendența; ECMWF 9 km nu dă niveluri de presiune. CIN lipsește la ECMWF în unele ore; motivul nu este verificat, deci lipsa rămâne lipsă.
- **ECMWF 9 km:** fără niveluri de presiune. Fișierul are 45 de variabile de suprafață, inclusiv CAPE, CIN și apa precipitabilă. Umezeala și ascendența în altitudine există numai la 0,25°. Dacă se folosesc, se etichetează separat, ca predictor, nu ca ploaia ECMWF.
- **ALADIN:** niveluri de presiune, CAPE, nori.

## Ora reală de apariție

Pentru vară **nu se poate recupera**. `created_at` se păstrează numai circa 95 de zile. Măsurat la Open-Meteo pe rulările 25.09–28.12, ore de la începutul rulării (median / maxim):

|Model|00|06|12|18|n pe rulare|
|---|---|---|---|---|---|
|ECMWF 9 km|6,53 / 7,25|6,07 / 6,58|6,54 / 7,08|6,02 / 6,77|94–95|
|ICON-EU|3,65 / 3,76|3,67 / 4,21|3,68 / 3,78|3,68 / 3,74|65–66|
|ALADIN|4,63 / 6,03|5,46 / 7,65|4,35 / 6,42|5,47 / 6,60|92–94|

ICON-EU are numai 65–66 de rulări păstrate din circa 94, deci și distribuția lui este incompletă. Portalul publică mai târziu decât aceste ore; varianta „aceleași rulări” folosește întârzierea portalului.

## ALARO și AROME: nu există pentru vară

|Model|Ce există|
|---|---|
|ALARO ANM 4 km|serverul ANM are rulări de la 17.11.2026; pe portal, numai ultimele 4|
|ALARO IMGW, AROME IMGW|nicio arhivă de vară; depozitele proprii au fost create pe 17 și 20.11.2026, iar primul artefact este din 13.12.2026|

**Consecință:** motorul operațional complet nu poate fi reprodus pentru iulie–septembrie. Referința de vară va fi aproximativă. Fidelitatea față de producție se poate proba numai pe prognozele păstrate din 23.12 încoace.

## Rezoluția ECMWF

Verificată direct, pe 12 puncte cerute la 0,05° distanță, pe 0,55° de longitudine: `ecmwf_ifs` întoarce 7 longitudini distincte (28,028; 28,072; 28,169; 28,213; 28,310; 28,354; 28,495), iar `ecmwf_ifs025` numai 3 (28,00; 28,25; 28,50). Deci `ecmwf_ifs` este grila nativă, neregulată, nu cea de 0,25°. Punctul folosit la Galați este 45,448 N, 28,072 E.

Predictorii ceruți au valori în toate rulările găsite, cu o excepție: CIN de la ECMWF nu are nicio valoare în 61 din 368 de rulări. Motivul nu este verificat; lipsa rămâne lipsă.

## Consum estimat

|Ce|Transfer|Păstrat, numai România|
|---|---|---|
|Radar OPERA, iul–sep|făcut|0,24 GB|
|Volume ANM, toate cele 7 radare, întregi|358 GB|**nu încap** pe D: (circa 200 GB)|
|Volume Medgidia și Bârnova, întregi|98 GB|98 GB; mai bine numai la orele de emitere: circa 6 GB|
|ICON-EU, o rulare întreagă|57 GB|nu se descarcă întreagă|
|ICON-EU, 16 câmpuri de suprafață, până la +30 h, 00/12 UTC|circa 80 GB|circa 2 GB|
|ECMWF și ALADIN prin API, Galați (80 de puncte), 00/12 UTC|circa 29 000 de unități|sub 0,1 GB|

Limita Open-Meteo este 10 000 de unități pe zi. Pentru Galați înseamnă circa 4 zile, cu 9 000 pe zi. Pentru toată România, la 20 km, cu toți predictorii, ar fi peste 200 de zile. De aceea extinderea la România folosește fișierele GRIB unde există, iar la ECMWF și ALADIN o rețea mai rară, numai ploaia.

## Planul

1. **Făcut:** protocolul 2 (`PROTOCOL_2.md`), publicat înaintea oricărui scor; radarul de vară.
2. **În curs:** lotul pilot Galați, 100 km, toate cele 92 de zile, fără selecție, în ordine calendaristică: ECMWF, ALADIN prin API; ICON-EU din GRIB.
3. Poarta 1: fidelitatea motorului pe prognozele păstrate din 23.12 încoace.
4. Volumele Medgidia și Bârnova, numai la orele de emitere: vârful ecoului și VIL.
5. Calibrare pe iulie–august; test final o singură dată.
6. România, după ce lotul pilot arată că merită.
7. Colectare prospectivă: ALARO ANM, IMGW, radar ANM, cu ora reală de apariție. Fără ea, iarna și modelele IMGW nu pot fi validate.

## Datele protocolului 2, după auditul 8183625274 (29.12.2026)

Numărate din manifestele fișierelor, nu din jurnale (rularea 52517658752). Niciun scor.

|Ce|Cerut|Valid|
|---|---|---|
|ICON-EU, 23.06–30.09, 00/06/12/18 UTC|400 de rulări, 77 200 de câmpuri|toate; ploaia întreagă, +1…+42 h, în toate cele 400|
|Radar ACRR orar, 25.06–01.10|2 376|2 376|
|Radar ACRR la emitere −15 min|792|792|
|Radar RATE la emitere −15, −30, −45 min|2 376|2 374; lipsesc 04.08, 20:15, și 10.09, 14:15|

Fiecare câmp ICON-EU a fost verificat: rulare, parametru, unitate, statistică, interval 0–h, geometrie, lipsuri, limite. Cumulul nu are nicio reluare; scăderile sunt numai de rotunjire, sub 0,01 mm. La toate cele 736 de emiteri sunt disponibile două rulări, și cu întârzieri mărite cu 1 și 3 ore. Adevărul la +4, +5 și +6 h există pentru toate emiterile.

Rulările: 52512557246 (toate), 52516491064 (CIN). La prima, 4 720 de câmpuri CIN au fost respinse de o limită prea strânsă: zero se decodează −0,03 din împachetare. Limita a fost corectată și CIN a fost luat din nou.

### Clasele la emitere, cu indicele de calitate

Părți din toate punctele și emiterile, 25.06–01.10:

|Domeniu|QI minim|Cu ecou în 50 km|Fără ecou, confirmat|Necunoscut|
|---|---|---|---|---|
|România|0,3|29,6 %|4,9 %|65,5 %|
|România|**0,5**|29,4 %|**3,7 %**|66,9 %|
|România|0,7|27,6 %|2,7 %|69,7 %|
|Galați, 100 km|0,3|28,8 %|15,3 %|55,9 %|
|Galați, 100 km|**0,5**|28,8 %|**13,7 %**|57,6 %|
|Galați, 100 km|0,7|28,4 %|13,2 %|58,4 %|

**Limită serioasă.** Cu regula cerută, 95 % din disc văzut cu QI bun, absența ecoului se poate confirma rar. Ce se numea înainte „fără ecou” era în cea mai mare parte necunoscut. Regula nu se relaxează; dacă nu rămân destule cazuri, criteriul „fără ecou inițial” este neconcludent, deci variantele sunt respinse.

### OPERA nu poate fi singurul adevăr

Pe aceeași vară, OPERA dă de 2,21 ori (1,97–2,52) mai multă ploaie decât totalurile zilnice oficiale ANM, pe 12 672 de perechi stație–zi (PR #47, `nowcast27/RAPORT.md`). Protocolul 2 folosește OPERA ACRR ca adevăr principal, deci trebuie schimbat **înaintea** oricărui scor nou. Propunerea: radarul ANM din volume, pluviometrele separat, OPERA numai diagnostic.

### Ce lipsește încă

ECMWF 9 km și ALADIN pe toate cele patru cicluri, până la +42 h: colectorul este gata și testat; limita API-ului cere circa 8 zile.
