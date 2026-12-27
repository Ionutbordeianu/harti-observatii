# Precipitații din satelit și cumule: analiză de fezabilitate

27.12.2026. Numai analiză și descărcări de probă. Nimic implementat, nimic schimbat în producție.

## Concluzia

|Produs|Valori numerice gratuite|Verdict|
|---|---|---|
|**H40B**, intensitate|da, fără cont|Se poate afișa ca **estimare instantanee**, cu ora și calitatea. **Nu se poate cumula acum.**|
|**Cumul 1 h**|da|**Există** în producție: radar ANM corectat cu pluviometre|
|**Cumul 3, 6, 12 h**|da|**Necesită dezvoltare**: suma orelor existente|
|**Cumul 24 h**|da|**Există** în producție|
|**Cumul 72 h**|da|**Necesită dezvoltare și timp**: orele se păstrează azi numai 26 h|
|Cumule din H40B sau H42B|da|**Nu se pot realiza corect acum**: vezi verificarea|

Harta cumulelor trebuie să vină din radar și pluviometre, nu din satelit.

## 1. H40B

**Identificatorul oficial este confirmat:** H40B, P-IN-FCI, „Precipitation rate at ground by GEO/IR supported by LEO/MW”, EUMETSAT H SAF, stare operațională. Stratul EUMETView: `mtg_fd:h40b`. Imaginea lui există deja în `satelit.html`.

**Valorile numerice sunt publice.** Nu este nevoie de citirea culorilor.

|Ce|Rezultat măsurat|
|---|---|
|Mărimi|`Instantaneous_rain_rate`, mm/h, pas 0,1; `Quality_index`, 0–100 %|
|Lipsă|−99, diferit de 0|
|Citire la un punct|WMS GetFeatureInfo, JSON, 0,4–0,8 s; permis din browser (`Access-Control-Allow-Origin: *`)|
|Citire pe grilă|WCS GetCoverage, GeoTIFF; România 334 × 643, 20–26 kB **numai cu** `geotiff:compression=DEFLATE` (fără: 5,5 MB și până la 214 s)|
|Grila|EPSG:4326, pas 0,015556°, eșantionată de server. Pixelul real are 2 km sub satelit și este mai mare la latitudinea României|
|Pas de timp|10 min|
|Întârziere|24–31 min, în 6 citiri|
|Arhivă online|din 23.07.2026|
|Goluri|13–16 termene din 432 nu s-au putut citi (eroare 503, trei încercări); o parte sunt aceleași la rulări diferite|
|Potrivire|13 puncte, WCS față de GetFeatureInfo: 0 diferențe|

O oră inexistentă întoarce eroare, nu altă imagine. Aceasta este o protecție bună.

**Limita principală.** Între treceri ale sateliților cu microunde, ploaia este dedusă din temperatura vârfului norilor. În cele trei zile, 80 % din pixeli aveau calitatea sub 50.

### Verificarea față de măsurători

24–27.12.2026, ploaie slabă, stratiformă. Pluviometre ANM, ore cu toate cele 6 termene.

|Test|POD|FAR|CSI|
|---|---|---|---|
|Orar, ≥ 0,1 mm, 1 735 de cazuri observate|0,03|0,74|0,03|
|Orar, ≥ 0,5 mm, 580 de cazuri|0,01|0,95|0,01|
|Orar, ≥ 1 mm, 181 de cazuri|0,00|1,00|0,00|
|Față de radarul OPERA, 24 h, ≥ 0,2 mm|0,02|0,79|0,02|

- 25.12, 00 UTC, cumul pe 12 h (72 din 72 de termene): observat în medie 1,80 mm, satelit 0,16 mm.
- Nu este o eroare de așezare: cu decalaje de −3 … +3 h și vecinătăți de până la circa 25 km, CSI nu trece de 0,09.
- **Limită:** trei zile de iarnă. Pentru convecția de vară nu există încă dovezi, în niciun sens. Raportul oficial H42B compară produsul cu un alt produs satelitar (H61B), nu cu pluviometre.

**Consecință:** un cumul H40B ar arăta aproape uscată o zi în care a plouat. De aceea nu îl propun.

### H42B, cumulul oficial H SAF

- 1 h la fiecare oră; 24 h la 00, 06, 12 și 18 UTC; întârziere de circa 30 min.
- **Nu este în EUMETView.** Se ia prin FTP, cu cont gratuit, deci cu o parolă păstrată ca secret.
- Este integrarea lui H40B, deci are aceleași limite. Nu merită contul acum.

### IMERG (NASA)

0,1°, întârziere de 4 h (Early) sau 14 h (Late), cont gratuit. Prea grosier și prea târziu pentru nowcasting. Netestat.

## 2. Cumulele, pe intervale

Sursa: radarele ANM la 5 minute, grila de 1 km, fiecare oră corectată cu pluviometrele. Metoda se alege orar prin validare încrucișată, ca până acum.

|Interval|Stare|Ce trebuie|Stații cu toate orele, 27.12, 08 UTC|
|---|---|---|---|
|1 h|disponibil, câmpul `a1`|nimic|145 din 160|
|3 h|dezvoltare|suma a 3 ore|134|
|6 h|dezvoltare|suma a 6 ore|133|
|12 h|dezvoltare|suma a 12 ore|132|
|24 h|disponibil, câmpul `a24`|nimic|126|
|72 h|dezvoltare și colectare|72 de ore păstrate separat|100|

- **Acoperirea României:** `a1` 100 %, `a24` 99,8 % din suprafață. Acoperire nu înseamnă calitate: în munți, fasciculul radar este sus, iar pluviometrele sunt rare.
- **Întârziere:** ora se închide după cel puțin 20 min; corecția cu pluviometrele vine în jur de HH:30–HH:35. Până atunci câmpul există, dar necorectat (`q["1"] = 0`).
- **Calitate, validare încrucișată, 27.12:** abatere pătratică 0,05–0,13 mm pe oră la 137–154 de pluviometre, metoda „kriging cu derivă radar”. Ore cu ploaie slabă; pentru ploi puternice trebuie repetată.
- Comparația dintre `a24` și aceleași pluviometre (r = 1,0) **nu este o dovadă**, pentru că sunt folosite la corecție.
- **72 h:** colectarea se poate face pe o ramură separată, din câmpurile `a1` publicate, fără a schimba producția. Prima hartă completă apare după 72 h de colectare. Orele pierdute nu se pot reface.

**La stații** toate cele șase intervale se pot calcula imediat din `data/stations.js`, care are exact 72 h. Se afișează ca puncte. O hartă interpolată numai din 160 de puncte nu este observație și nu o propun.

### Control independent: OPERA

Compozitul european `ACRR`: 1 h, 2 km, la 15 min, întârziere de 13 min, CC BY 4.0, fără cont. Suma a patru intensități instantanee, fără mențiune de corecție cu pluviometre.

|Interval|Observat, medie|OPERA|r|CSI ≥ 1 mm|
|---|---|---|---|---|
|3 h|0,07 mm|0,08|0,62|0,33|
|6 h|0,18|0,23|0,68|0,21|
|12 h|0,44|0,51|0,75|0,38|
|24 h|0,56|0,95|0,75|0,45|

Este mult mai bun decât H40B, dar mai slab decât produsul existent. Rol propus: control și rezervă marcată distinct, **niciodată adunat** cu radarul ANM: folosește aceleași radare.

## 3. Reguli pentru dezvoltare

1. **Fără dublă numărare.** Un cumul este suma unor ore distincte, (h−1, h]. Pentru o oră se folosește o singură sursă. Totalurile SYNOP pe 6, 12 sau 24 h nu se adună la valorile orare; servesc numai la verificare.
2. **Complet sau lipsă.** Dacă o singură oră lipsește într-un punct, cumulul acelui punct este „lipsă”, nu o sumă mai mică.
3. **Parțial.** Se publică separat câte ore sunt valide. Suma parțială se poate scrie numai ca „cel puțin X mm”, fără culoare din paletă.
4. **Zero este măsurat.** 0 apare numai când toate orele sunt valide și suma este 0.
5. **Expirat.** Dacă ultima oră inclusă este mai veche de 2 h, harta se marchează „veche”.
6. **Fără extrapolare** a orelor lipsă din vecini, satelit sau model.
7. **Control la fiecare rulare:** cumulul pe 24 h calculat din ore trebuie să fie egal cu `a24`; 3 h ≤ 6 h ≤ 12 h ≤ 24 h ≤ 72 h în fiecare punct complet.

## 4. Propunerea, pentru aprobare

|Pas|Conținut|Producție|
|---|---|---|
|A|Interfața citește H40B la cursor și atingere, din EUMETView, cu ora, calitatea și „estimat din satelit”|neatinsă; numai ramura interfeței|
|B|Cumule la stații, șase intervale|neatinsă|
|C|Hărți 3, 6, 12 h și colectarea pentru 72 h, pe ramură nouă, PR Draft|neatinsă|
|D|Reverificarea lui H40B la primele episoade convective, înainte de orice cumul din satelit|neatinsă|

## Reproducere

Rulările 52082807392, 52083300541, 52085796824 (oprită de o eroare a scriptului, după măsurarea vitezei), 52088156277 și 52088786104. Scripturile `fez_ploaie*.py`, pe `proba-pas1`.

Surse oficiale: [H40B, manual](https://user.eumetsat.int/s3/ope-eup-strapi-media/SAF_HSAF_PUM_H40_B_1_3f_c2e477fe85.pdf), [H42B, manual](https://user.eumetsat.int/s3/ope-eup-strapi-media/SAF_HSAF_PUM_H42_B_1_3f_bd2c1355dc.pdf), [H42B, validare](https://user.eumetsat.int/s3/ope-eup-strapi-media/saf_hsaf_pvr_42_B_v1_1_7143fdf05e.pdf), [OPERA NIMBUS](https://eumetnet.eu/wp-content/uploads/2024/06/NIMBUS_datasheet_composites_1.0_13062024.pdf).
