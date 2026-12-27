# NOWCAST PRO 2.0: datele pentru interfață

27.12.2026. Pentru cine lucrează la interfață. Descrie fișierele existente și formatele propuse, ca să nu fie nevoie de presupuneri. Nu schimbă nimic în producție.

## Reguli comune

- `null`, `NaN` sau, în fișierele `.dat`, **−32768** înseamnă **lipsă**: punct nevăzut. Se afișează „lipsă”, niciodată 0.
- În fișierele `.dat`, **−32767** înseamnă **fără ecou**: radarul vede punctul și nu detectează nimic. Se afișează „fără ecou”, nu „lipsă”. *(Corectat 27.12.2026: versiunea `7efd591` spunea greșit că −32767 înseamnă lipsă.)*
- Pentru reflectivitate contează și clasa `cls`: 0 = fără ecou; 1 sau 2 = ecou nemeteorologic, exclus; 3 sau mai mult = precipitații. `radar.html` face deja aceste deosebiri.
- Orele sunt UTC. Se afișează și ora României.
- Vechimea se calculează din ora observației sau a emiterii, nu din `updated`, care este ora prelucrării.
- Fiecare valoare arată sursa, ora și tipul: observat, prognozat sau estimat.

## Disponibile acum, publicate

Prefix: `https://ionutbordeianu.github.io/harti-observatii/`

|Fișier|Conținut|Ora de referință|
|---|---|---|
|`radar/frames.js`|cadrele radar; geometria grilei: `ph`, `pw`, `gi`, `gj`, `kx`, `ky`, `bounds`|`frames[].t`|
|`radar/<cheie>_C.dat`, `_N.dat`|observația și prognoza radar pe grilă|`frames[].t`|
|`radar/celule.js`|celulele convective|`t`|
|`radar/mg_index.js`, `mg_ultima.dat`|precipitații 0–8 h, la fiecare 30 min|`issue`|
|`radar/trenuri.js`|celule care trec repetat prin același loc|`t`|
|`instabilitate/index.js`|parametri convectivi și probabilități|`issue`|
|`data/stations.js`|stațiile `[id, nume, lon, lat, altitudine]` și orele|cheia orei|
|`radar/avertizari.js`|avertizări pe județe, prin MeteoAlarm|`updated`|

### Celule: `CELULE.cells[]`

`id`, `lat`, `lon`, `area` (km²), `zmax` (dBZ), `vil` (kg/m²), `mesh` (**mm**; stratul de pe hartă folosește cm), `poh` (%), `et` (vârful ecourilor, km), `wg` (rafală estimată, km/h), `kmh`, `dir` (grade, direcția **spre care** se deplasează; `null` dacă stă pe loc), `contur` (`[lon, lat]`). `wg` = 0 apare și când rafala nu s-a putut estima (VIL sub 10 kg/m²), deci nu trebuie citit ca „fără vânt”; corecția ține de infrastructură.

- `hist`: `[ora, lat, lon, dBZ]`. **Numai reflectivitatea are istoric.** VIL, vârful, POH și MESH au doar valoarea curentă. Evoluția lor nu trebuie desenată până nu este furnizată.
- `fc`: `[minute, lat, lon, raza de incertitudine în km]`, la 15–60 min. `cone` arată numărul de cazuri din spatele razei.

### Precipitații 0–8 h

- `f10` … `f480`: intensitatea, mm/h. `a60`, `a180`, `a360`, `a480`: cumulul de la emitere, mm. `q30` … `q480`: indicele de calitate, %.
- Valoarea din fișier se împarte la scara din antet.
- **Indicele de calitate nu este o probabilitate de ploaie.** Provine din scorurile față de radar.
- `w[termen].m`: ponderea modelelor față de radar.

## Capcane

1. Prognoza radar de precipitații se oprește la 180 min (`frames[].pl`), chiar dacă `leads` conține termene mai mari, pentru alte mărimi. După 3 h se folosește `mg_ultima.dat`.
2. `INST.calibrat`: furtună `true`, grindină și vijelie `false`. Ultimele două se afișează cu „necalibrat”.
3. Presiunea din buletinul ANM este **la stație**, nu la nivelul mării.
4. `AVERT.w` gol nu înseamnă „nicio avertizare ANM”: avertizările nowcasting nu sunt în acest fișier.
5. Prognoza de la 3 la 8 h nu este verificată la stații de evaluarea oficială. „Încrederea” nu se poate prezenta ca verificată la pluviometre.

## Propuse, încă nepublicate

Pentru prototip se pot folosi exemplele. Până la integrare, interfața trebuie să funcționeze și fără aceste date.

### Observații extinse (PR #40)

Exemplu real, Galați, decodat cu `wis2_parametri.py`:

```json
{"statie":"15310","ora":"2026-12-24T12","temperatura":7.3,"punct_roua":7.3,"umiditate":100.0,"presiune_statie":1010.0,"presiune_mare":1018.7,"tendinta_3h":-2.3,"variatie_24h":-1.1,"vizibilitate":3110,"fenomen":63,"fenomen_text":"raportat","nebulozitate":100.0,"nori_josi_optimi":5,"baza_norilor":300,"zapada_cm":0.0,"zapada_text":null,"stare_sol":null,"vant":2.4,"directie":20,"rafala_10min":6.1,"rafala_1h":6.1,"soare_1h":0,"radiatie_1h":132.0,"ploaie_1h":1.6,"ploaie_3h":4.5,"ploaie_6h":6.3,"ploaie_12h":null,"ploaie_24h":null}
```

- Vântul este în m/s, radiația în kJ/m², vizibilitatea și baza norilor în m.
- `fenomen_text`: „raportat”, „fără fenomen semnificativ”, „neobservat”, „lipsă” sau „neraportat”. Numai al doilea înseamnă vreme fără fenomen.
- `zapada_text` poate fi „strat discontinuu” când `zapada_cm` lipsește.
- Presiunea la nivelul mării există la 116 stații, iar nebulozitatea la 118. Interfața trebuie să suporte absența lor.

### Avertizări nowcasting ANM (PR #39)

Câmpuri utile: `dataInceput`, `dataSfarsit` (ora României), `avertizareNivelDenumire`, `fenomenAvertizat`, `coordsGis` (MULTIPOLYGON, EPSG:3857).

- O avertizare poate avea text fără poligon. Atunci se afișează textul și zona, fără contur inventat.
- O oră imposibilă, precum „T50:00”, se marchează ca nevalidă.
- Stratul oficial are culori și legendă proprii, separate de estimările NOWCAST PRO.
- Publicarea așteaptă clarificarea condițiilor de reutilizare.

### RDT (EUMETSAT)

Poligoane WFS cu `PhaseLife`, `CoolingRat`, `CTPressure`, `MvtSpeed`, `MvtDirecti`, `Duration`. Valoarea −9999 înseamnă lipsă. Întârziere observată: 26–41 min.

## Împărțirea lucrului

|Infrastructură (Claude)|Interfață (ChatGPT)|
|---|---|
|colectare, decodare, arhivă, evaluare|pagini, hărți, legende, mod telefon|
|formatele din acest document|folosirea lor, fără recalcularea valorilor|

- Interfața se dezvoltă în fișiere noi, pe o ramură separată. `radar.html`, `merge.html`, `portal.html`, `satelit.html` și scripturile Python nu se modifică.
- Un câmp nou necesar interfeței se cere aici, cu unitatea și scopul lui. Nu se estimează în pagină.
- Auditul este încrucișat: ChatGPT verifică infrastructura, Claude verifică interfața.
- Nicio integrare fără aprobarea explicită a proprietarului.
