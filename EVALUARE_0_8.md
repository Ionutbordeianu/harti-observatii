# Evaluarea comparativă 0–8 h: ce s-a găsit

Experiment izolat, 27.12.2026. Nicio pondere, pagină sau evaluare oficială nu a fost modificată. Tabelele complete: [REZULTATE_0_8.md](REZULTATE_0_8.md).

## Datele

- Prognozele sunt cele **emise și reținute** de producție între 23 și 26.12.2026, nu recalculări: extrapolarea paginii Radar, precipitațiile de la Drumuri, ALADIN, ICON, ECMWF și modelele IMGW.
- Adevărul: ploaia orară WIS2, 24.12 03 UTC – 26.12 20 UTC. EUMETNET era oprit, deci observațiile de verificare nu au intrat în prognozele evaluate.
- Fiecare prognoză este comparată pe aceleași stații și ore. Pentru modele se ia ultima rulare reținută înainte de emitere.
- Incertitudinea: 2 000 de reeșantionări pe blocuri de 6 ore.

## Limite

- **Sunt trei zile, practic un singur regim: ploaie slabă de iarnă, stratiformă.** WIS2 nu a raportat niciun oraj, deci nu există caz convectiv și nu se poate face o separare.
- ≥ 2 mm are cel mult 22 de perechi, iar ≥ 5 mm niciuna. Pentru aceste praguri nu există concluzie.
- Emiterile succesive verifică aceleași ore. Numărul de perechi nu este număr de evenimente independente.
- ALARO (ANM) lipsește: în perioadă, rulările au fost goale. Modelele IMGW acoperă aici numai nordul țării, unde există simultan toate; precipitațiile lor sunt clase, nu valori exacte, deci MAE și RMSE sunt aproximative.
- 0–1 h are 3 ore. Pagina „Precipitații 0–8 h” are 6 emiteri. Eșantioanele sunt orientative.

## Constatări demonstrate pe aceste date

1. **Scorul „2–6 h” al evaluării oficiale nu descrie pagina 0–8 h.** În cele 67 de emiteri reținute, prognoza radar se oprește la +180 min, deci se verifică numai ora care se încheie între 2 și 3 h. Prognoza de la 3 la 8 h, afișată pe „Precipitații 0–8 h”, nu este verificată la stații de evaluarea oficială. POD 23 %, FAR 68 % și CSI 15 % nu pot fi atribuite întregului interval 2–6 h.
2. **O parte mare din limită vine din măsurare.** Estimarea radar a orei deja încheiate, fără pluviometre, are la ≥ 1 mm POD 0,35, FAR 0,67 și CSI 0,21. O prognoză a aceleiași mărimi, cu CSI 0,15–0,18, este deja aproape de cât vede radarul în acest tip de vreme.
3. **La 4–8 h, media modelelor taie ploaia de ≥ 1 mm.** La Drumuri, BIAS-ul de frecvență este 0,03 la 4–6 h: se prognozează 3 cazuri la 100 observate. CSI este 0,02.
4. **La 2–3 h, extrapolarea radar este mai slabă decât modelele la ≥ 0,5 mm:** CSI 0,27 față de 0,37 la media modelelor, diferență 0,10 [0,02; 0,15].
5. **Lipsurile tratate ca zero nu explică problema.** La stații lipsesc cel mult 1,4 % din valorile prognozei radar, la +180 min.

## Varianta experimentală

„Media, distribuția membrilor” păstrează locul ploii din media modelelor și redă intensitățile din distribuția lor (*probability-matched mean*, Ebert 2001). Nu are parametri reglați pe aceste date.

România, ≥ 1 mm, față de prognoza de la Drumuri, aceleași perechi:

|Termen|POD actual → variantă|FAR|CSI|ΔCSI, interval 95 %|MAE|
|---|---|---|---|---|---|
|2–4 h|0,13 → 0,22|0,79 → 0,63|0,09 → 0,16|+0,07 [−0,06; 0,14]|0,166 → 0,133|
|4–6 h|0,02 → 0,23|0,43 → 0,65|0,02 → 0,16|+0,14 [0,03; 0,22]|0,149 → 0,128|
|6–8 h|0,02 → 0,22|0,00 → 0,68|0,02 → 0,15|+0,13 [0,01; 0,24]|0,146 → 0,129|

CSI crește la 4–8 h în fiecare dintre cele trei zile. **FAR crește**, pentru că prognoza actuală aproape nu anunță acest prag. ICON singur are un CSI asemănător (0,17 și 0,14), deci câștigul față de cel mai bun model nu este demonstrat.

Pentru 1–3 h, media radarului cu modelele, cu aceeași păstrare a distribuției, are față de extrapolarea radar la ≥ 1 mm: CSI 0,13 → 0,20 la 2–3 h, diferență 0,07 [0,01; 0,11].

În zona Galați (14 stații, 100 km), la 4–6 h, CSI trece de la 0,01 la 0,14; intervalul diferenței este [−0,01; 0,27], deci **neconcludent**.

Probabilitățile din trei modele au BSS 0,05 la 4–6 h și −0,01 la 6–8 h pentru ≥ 1 mm. Nu sunt încă utile la acest prag.

## Ce rămâne ipoteză

- Că varianta ajută și în convecție, zăpadă sau ploaie puternică.
- Că pagina „Precipitații 0–8 h” pierde ploaia de ≥ 1 mm la fel ca Drumuri. Folosește tot o medie a modelelor, dar are prea puține emiteri păstrate aici. Arhiva episoadelor le adună de acum.
- Că ICON IMGW merită o pondere: are cel mai bun CSI la 0,1 și 0,5 mm în nord, însă numai pe acest episod.

## Reproducere

```
python -m unittest -v test_evaluare_0_8
python evaluare_0_8.py date_proba/prognoze_0_8.npz.xz REZULTATE_0_8.md
```

`extrage_0_8.py` a scos datele din copiile stării, numai prin citire (rularea 52010388927).
