# Arhiva episoadelor (experimental)

Nu este legată de producție: nu are programare, nu scrie în depozit, în `gh-pages` sau în memoria rulărilor. Rezultatul este un artefact GitHub separat, păstrat 90 de zile.

## De ce trebuie făcută acum

|Sursă|Cât rămâne la sursă|
|---|---|
|Compozitul și volumele radar ANM|71 h (măsurat)|
|WIS2|24–48 h|
|Avertizările nowcasting ANM|cât sunt active; poligonul, numai pentru ultima|
|Prognoza publicată 0–8 h|30 min, până la următoarea|
|Prognozele reținute la stații|până sunt verificate|
|RDT (EUMETSAT)|există luni în urmă|

## Ce se păstrează

|Când|Date|
|---|---|
|Mereu|mesajele WIS2 originale, cu toate versiunile; avertizările și poligoanele; prognoza 0–8 h la stații; prognozele reținute (NOWCAST, Drumuri, modele, IMGW)|
|Numai în episoade, ±3 h|compozitul radar ANM original (dBZ, dBR); RDT; prognoza 0–8 h pe toată grila|

Fiecare fișier are sursa, ora și SHA-256 în `manifest.json`. O sursă căzută se notează la „lipsuri”. O oră cu sub 80 de stații se notează ca insuficient observată, nu ca „fără episod”.

## Cum se recunoaște un episod

Din codurile de fenomen WIS2, ploaia orară, rafala orară și avertizări. Pragurile sunt în `PRAG`; sunt alese prudent și **neverificate pe episoade convective**. Ceața singură nu cere radar. Vijelia: rafală de cel puțin 20 m/s la stațiile sub 1 500 m.

## Consum măsurat

Prima probă, 6 h cu episod de precipitații (rularea 52012203865):

|Componentă|Mărime|Extrapolat la 24 h|
|---|---:|---:|
|WIS2, 9 h|0,066 MB|0,2 MB|
|Radar, 72 de fișiere|8,2 MB|33 MB, numai în episod|
|Prognoza la stații, o emitere|0,004 MB|0,2 MB|
|Grila 0–8 h, o emitere|2,1 MB|100 MB, numai în episod|
|Avertizări, două fișiere|0,17 MB|depinde de numărul lor|
|Prognozele reținute la stații, 469 de fișiere (rularea 52013459758)|14,2 MB|copie întreagă; crește cât timp EUMETNET e oprit|

Prelucrarea: 126 s la închiderea celor 6 h; circa 5 s la fiecare pas de 5 min. Rularea producției nu este prelungită, pentru că arhiva rulează separat.

## Ce nu acoperă

- Volumele polarimetrice (6,5 GB/zi) nu se păstrează. Un algoritm nou de grindină sau de tip al precipitațiilor nu se va putea reface complet din arhivă.
- Câmpurile modelelor pe grilă nu se păstrează; se păstrează valorile lor la stații.
- Dacă ANM emite două avertizări în mai puțin de 5 min, un poligon se poate pierde. Textul rămâne.
- Condițiile de reutilizare a avertizărilor ANM nu sunt clarificate. Artefactele unui depozit public pot fi descărcate de utilizatorii GitHub.

## Decizii necesare înainte de folosire

1. Locul permanent: recomand GitHub Releases, câte una pe lună, în acest depozit. Sunt separate de Pages și nu măresc istoricul Git. Artefactele expiră după 90 de zile.
2. Programarea: un flux separat, de patru ori pe zi, câte 6 h de veghe.
3. Păstrarea grilei 0–8 h la fiecare 30 min sau numai la ora fixă, ceea ce înjumătățește cea mai mare componentă.
