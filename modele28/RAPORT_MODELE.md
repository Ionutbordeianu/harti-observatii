# Surse de modele: verificare din 28.12.2026

Rulări: 52376618177, 52378669938, 52378995448, 52379335250, 52388313815. S-a citit numai ce este public, fără cont. Nimic nu a fost integrat.
Excluse la cererea proprietarului: GFS, GEFS, GEM, GSM, AIFS, AIFS ENS.
Distanța până la Galați: din antetele GRIB sau din conturul publicat, față de 45,43 N, 28,05 E.

|Sursă|Acces gratuit, efectiv|Rezoluție|Galați / România|Parametri și pas|Licență|Concluzie|
|---|---|---|---|---|---|---|
|ALADIN ANM 6,5 km|**negăsit**: portalul ANM, reverificat la 28.12, 21:25 UTC, după revenire, publică la prognoze numai ALARO-4; dosarele probate `nwp/alaro`, `alaro6`, `alaro65`, `aladin` dau 404|—|—|—|—|nu se poate folosi; ar trebui cerut de la ANM|
|ALADIN HungaroMet 8 km|**nu**: dosarul nu există (404). Portalul are AROME 2,5 km și WRF|2,5 km (AROME)|Galați **nu**: AROME se oprește la 24,3 E (293 km), WRF la 24,5 E (276 km). România: numai vestul|AROME: orar, 48 h, 4 rulări|liber, cu menționarea sursei|nu, pentru Galați|
|BOLAM CNR-ISAC|**da**, pachet complet fără cont (282 MB pe rulare)|0,075°, circa 8,3 km|**da / integral** (nod la 4,5 km)|orar, 0–72 h, o rulare (00 UTC, publicată 05:07–05:21 UTC); 8 câmpuri de suprafață: vânt 10 m (2), temperatură și punct de rouă 2 m, precipitații, nebulozitate, temperatura solului, apa din zăpadă. Fără CAPE, rafală, presiune, niveluri|CC BY-SA 4.0|tehnic posibil; **lanțul pornește din analiza GFS**, deci cere decizia proprietarului|
|MOLOCH ISAC 1,2 km; MOLOCH-AIM 1,5 km|da|1,2 / 1,5 km|**nu**: domeniul se termină la circa 22,3 E|—|CC BY-SA 4.0 (ISAC); AIM necitită separat|nu|
|ICON-2I|da|2,2 km|**nu**: până la 22 E|—|necitită|nu|
|ALADIN SHMÚ 4,5 km|da|4,5 km|**nu**: până la 22,6 E|—|necitită|nu|
|ALADIN ARSO|da|—|**nu**: până la 17,9 E|—|necitită|nu|
|ALADIN CHMI 2,3 km|da|2,3 km|da / integral|—|—|deja folosit|
|ICON-EU|da|circa 6,5 km|da / integral|—|—|deja folosit|
|ALARO-4 ANM|**da, revenit**: rulările 23–28.12 sunt complete, 79 de termene fiecare; republicate la 28.12|circa 4 km|da / 99 %|orar, 78 h|CC BY 4.0|deja integrat; rularea 28.12, 00 UTC este publicată pe portal|
|ECMWF IFS 0,1°, date deschise|**da**, din 20.10.2026|0,1°; nod la 5,1 km de Galați (0,25°: 8,7 km)|da / integral|aceiași parametri și pași ca la 0,25°: 3 h până la 144 h, 6 h până la 360 h; rulări 00/06/12/18|CC BY 4.0|**candidatul principal**|

GeoSphere Austria (AROME) și RMI Belgia (ALARO): domeniul nu a fost măsurat în fișiere. NOA (Grecia), BOLAM/WRF: am găsit numai hărți, nu GRIB.

## ECMWF: ce folosim de fapt

- Pagina ECMWF, evaluarea și pagina Drumuri cer de la Open-Meteo `ecmwf_ifs`: grila nativă, circa 9 km, orar. **Nu** folosesc 0,25°.
- Experimentul 4–6 h (PR #45) a folosit `ecmwf_ifs025`, adică 0,25°. Este o nepotrivire reală cu portalul. Rezultatele lui nu descriu modelul de 9 km.
- Fișierele deschise de 0,1° sunt o grilă regulată apropiată de cea nativă, nu grila nativă. Pentru precipitații au pas de 3 h; valorile orare de 9 km vin numai prin Open-Meteo.
- La probă, 0,1° a fost publicat cu circa 2 h după 0,25°: rularea 00 la 09:34 UTC, rularea 12 la 21:34 UTC.
- Volum: 40,6 GB pe rulare, global. Nu se descarcă întreg: un câmp se citește separat, prin interval de octeți (precipitațiile, un pas: 1,34 MB). Oglinda AWS dă uneori 503 și cere reîncercare.

## Recomandare

1. ECMWF 0,1°: probă separată, numai câmpurile necesare. Nu înlocuiește 9 km orar; dă date sursă directe, CAPE și niveluri de presiune.
2. PR #45: orice reluare folosește `ecmwf_ifs`, nu `ecmwf_ifs025`.
3. BOLAM: numai dacă proprietarul acceptă dependența de GFS și condiția „distribuire în condiții identice” din CC BY-SA.
4. ANM 6,5 km: numai printr-o cerere către ANM; nu există un punct public de descărcare găsit.

## Limite

O singură zi de probă; continuitatea surselor nu este dovedită. Calitatea față de pluviometre nu a fost evaluată pentru nicio sursă nouă.
