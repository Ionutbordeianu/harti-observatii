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
- Condițiile sunt clarificate la 27.12: portalul ANM declară **CC BY 4.0**, inclusiv pentru avertizări. Vezi și sursa GeoJSON de mai jos.

### RDT (EUMETSAT)

Poligoane WFS cu `PhaseLife`, `CoolingRat`, `CTPressure`, `MvtSpeed`, `MvtDirecti`, `Duration`. Valoarea −9999 înseamnă lipsă. Întârziere observată: 26–41 min.

## Precipitații din satelit și cumule (27.12.2026)

Analiza completă și dovezile: `FEZABILITATE_PRECIPITATII.md`. Exemple reale: dosarul `exemple/`.

### H40B, intensitate estimată din satelit: disponibil direct, fără cont

|Câmp|Valoare|
|---|---|
|Sursa|EUMETSAT H SAF, P-IN-FCI, strat `mtg_fd:h40b`; mențiune obligatorie „© EUMETSAT”, cu anul|
|Tip|**estimat**, nu observat|
|Intensitate|`Instantaneous_rain_rate`, mm/h, pas 0,1|
|Calitate|`Quality_index`, 0–100 %; nu este o probabilitate de ploaie|
|Lipsă|−99. **0 înseamnă „produsul nu estimează ploaie”, nu „nu plouă”**|
|Ora|ora termenului cerut, pas de 10 min; întârziere măsurată 24–31 min|
|Rezoluție|pixel de 2 km sub satelit, mai mare în România; grila servită are pasul 0,015556°|

La un punct, din browser (pentru atingere sau cursor oprit):

```
https://view.eumetsat.int/geoserver/ows?service=WMS&version=1.1.1&request=GetFeatureInfo
 &layers=mtg_fd:h40b&query_layers=mtg_fd:h40b&styles=&srs=EPSG:4326
 &bbox=28.02,45.46,28.04,45.48&width=3&height=3&x=1&y=1
 &info_format=application/json&time=2026-12-27T08:10:00.000Z
```

Răspuns real: `{"features":[{"properties":{"Instantaneous_rain_rate":0,"Quality_index":25}}]}`

- Ultima oră se ia din `GetCapabilities` al stratului, ca în `satelit.html`. Nu se presupune.
- `time` este obligatoriu: valoarea și imaginea trebuie să aibă aceeași oră.
- Serverul limitează cererile (20 pe secundă la WMS). Se cere numai la atingere sau după o pauză a cursorului, iar cererea veche se anulează.
- Eroare sau răspuns gol: „indisponibil”, niciodată 0.
- Pentru toată grila: WCS 2.0.1, `coverageId=mtg_fd__h40b`, `format=image/tiff`, obligatoriu `geotiff:compression=DEFLATE`. Banda 1 = intensitate, banda 2 = calitate. Exemplu: `exemple/h40b_decupaj.json`, 16 × 12 celule, de la nord-vest, pe rânduri.
- **Fără cumule din H40B.** În ploaia stratiformă din 24–27.12 a găsit 3 % din orele cu ploaie. Se afișează textul: „estimare din satelit; poate rata ploaia slabă”.

### Cumule din radar și pluviometre

|Interval|Câmp|Stare|
|---|---|---|
|1 h|`a1` în `radar/<cheie>_C.dat`|publicat|
|24 h|`a24` în același fișier|publicat|
|3, 6, 12 h|`a3`, `a6`, `a12`|**propus**, nepublicat|
|72 h|`a72`|**propus**, nepublicat; după 72 h de colectare|

- mm = valoarea din fișier / 10. **−32768 = lipsă**; 0 = zero măsurat. −32767 nu apare la cumule.
- Sfârșitul intervalului: `frames[].a1`, `frames[].a24`, nu ora cadrului. Intervalul de n ore este (sfârșit − n, sfârșit].
- `frames[].n24`: câte ore sunt incluse. `frames[].q["1"]`, `q["24"]`: câte ore sunt corectate cu pluviometre. Când q este mai mic decât numărul orelor se scrie „parțial necorectat”.
- Tipul afișat: „estimat, radar corectat cu pluviometre”.
- Actualizare: o dată pe oră; ora se închide după cel puțin 20 min, corecția vine în jur de HH:30–HH:35.
- Vechi: dacă sfârșitul are peste 2 h.

Pentru câmpurile propuse, indexul va avea, pentru fiecare interval, `sfarsit`, `ore_cerute`, `ore_valide`, `ore_corectate`, `stare` („complet”, „incomplet”, „lipsă”). Interfața nu adună câmpuri și nu estimează intervale.

### Cumule la stații

Format propus și date reale: `exemple/cumule_statii.json` (cinci stații: completă, uscată, ploioasă, incompletă, fără date).

- `mm` = `null` dacă lipsește o singură oră. `minim_cunoscut_mm` este suma orelor existente și se afișează numai ca „cel puțin X mm (n din N ore)”.
- `stare`: „complet”, „incomplet”, „lipsă”. „Complet” cu 0 mm înseamnă fără ploaie măsurată.

### Paleta

Exact cea din hărțile modelelor, extrasă din cod: `exemple/palete_precipitatii.json`. Verificată identică în portal, în pagina ALARO și în pagina IMGW. Paginile separate ALADIN, ICON și ECMWF nu au putut fi citite din această sesiune; de comparat înainte de integrare.

|Mărime|Paletă|Praguri|
|---|---|---|
|mm/h și cumul 1 h|`OM.pr`|0,01; 0,055; 0,2; 1; 2; 3; 4,5; 6; 8; 10; 12; 16; 20; 25; 30|
|cumul 3 h sau mai mult|`OM.ps`|0,1; 0,5; 1; 2,5; 5; 7,5; 10; 15; 20; 25; 30; 40; 50; 75; 100|

- Prima treaptă este transparentă, deci ploaia foarte slabă nu se vede pe hartă; valoarea se scrie totuși la cursor.
- „Lipsă” primește hașură sau gri, nu transparent, ca să nu pară 0.
- Imaginea WMS H40B are paleta EUMETSAT. Pentru paleta comună, harta se desenează din valorile grilei, nu prin recolorarea imaginii.

### Cazuri de probat în interfață

zero măsurat; lipsă; incomplet; peste 100 mm; oră veche de peste 2 h; termen H40B indisponibil (503); intervalul de 72 h încă inexistent.

## Extinderea la portal profesional (27.12.2026, propunere)

Nimic din această secțiune nu este publicat. Analiza: `RAPORT_EXTINDERE.md`; lista produselor: `INVENTAR_EXTINS.csv`.

### Manifestul: `produse/index.json`

Interfața citește întâi manifestul și afișează numai ce anunță el. Exemplu: `exemple/manifest_produse.json`.

|Câmp|Înțeles|
|---|---|
|`id`, `nume`, `categorie`|identificator stabil și numele afișat|
|`stare`|„oficial”, „validat” sau „experimental”; se afișează mereu|
|`tip`|„observat”, „estimat”, „analizat” sau „prognozat”|
|`sursa`, `licenta`, `mentiune`|mențiunea se afișează lângă hartă|
|`unitate`, `scara`, `lipsa`, `paleta`|valoarea = întregul din fișier / `scara`; `lipsa` nu este 0|
|`emis`, `valabil`, `interval_h`|ora emiterii, ora valabilității, intervalul (sfârșit − n, sfârșit]|
|`vechi_dupa_min`|pragul de vechime; interfața nu îl alege singură|
|`domeniu`|conturul real; în afara lui se scrie „în afara domeniului”, nu „lipsă”|
|`fisier`, `grila`|adresa și geometria|
|`activ`, `motiv`|un produs oprit rămâne în listă, cu motivul|
|`limite`|text scurt, afișat la informații|

### Reguli pe categorii

- **Modele.** Cumulele, extremele, direcția predominantă, durata peste prag, indicii și curbele sondajului se calculează pe server. Interfața nu derivă nimic. ECMWF nu are interval de 1 h; IMGW nu are date în afara conturului propriu.
- **CAPE.** Se afișează și parcela: „strat amestecat” sau „cea mai instabilă”. Valorile a două modele nu se compară fără această precizare.
- **RGB.** La punct se afișează explicația culorilor, nu o valoare. Textele: `exemple/interpretare_rgb.json`. Culoarea citită nu se convertește în temperatură sau altitudine.
- **Radar pe elevații.** Doppler se arată numai pentru un radar ales. Secțiunile vin gata calculate, cu golurile marcate; nu se interpolează.
- **Probabilități.** Se scriu pragul și fereastra: „probabilitate de peste 10 mm în 24 h”. Împrăștierea dintre modele nu este probabilitate.
- **Vizibilitate.** Peste limita modelului se scrie „bună”, nu cifra maximă. ICON nu are vizibilitate.
- **Experimental.** Culoare și etichetă proprii, separate de avertizările oficiale.

### Avertizările ANM

`https://opendata.geo.meteoromania.ro/data/warnings/current.geojson`, permis din browser, CC BY 4.0.

- `features` gol înseamnă „nicio avertizare” **numai dacă** `source_status` arată surse verificate recent. Altfel: „starea avertizărilor este necunoscută”.
- `generated_at` și `source_status.*.checked_at` dau vechimea.
- La probă nu era nicio avertizare activă, deci câmpurile unui `feature` nu au fost încă văzute pe un caz real.

### RDT

WFS `msg_fes:rdt`. Se afișează „celulă identificată din satelit”, cu ora; nu se amestecă cu celulele radar.

### Satelit numeric, din Data Store (propunere)

Interfața nu apelează Data Store: cheia rămâne pe server. Va primi fișiere gata decupate.

- **Fulgere LI:** `lon`, `lat`, `ora`, `durata_ms`, `incredere` (0–1). Lipsa fulgerelor se afirmă numai dacă ciclul a fost citit; altfel „date indisponibile”.
- **Vârful norilor:** temperatură (K, afișată în °C), înălțime (m), presiune (hPa), calitate. Fără nor: „cer senin”, nu „lipsă”.
- **Instabilitate:** K, Lifted Index, apă precipitabilă; sub nori: „nedisponibil sub nori”.

## Împărțirea lucrului

|Infrastructură (Claude)|Interfață (ChatGPT)|
|---|---|
|colectare, decodare, arhivă, evaluare|pagini, hărți, legende, mod telefon|
|formatele din acest document|folosirea lor, fără recalcularea valorilor|

- Interfața se dezvoltă în fișiere noi, pe o ramură separată. `radar.html`, `merge.html`, `portal.html`, `satelit.html` și scripturile Python nu se modifică.
- Un câmp nou necesar interfeței se cere aici, cu unitatea și scopul lui. Nu se estimează în pagină.
- Auditul este încrucișat: ChatGPT verifică infrastructura, Claude verifică interfața.
- Nicio integrare fără aprobarea explicită a proprietarului.
