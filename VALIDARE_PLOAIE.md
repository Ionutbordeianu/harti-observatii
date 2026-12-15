# Prognoza precipitațiilor la 0–120 minute

Experiment în paralel, fără modificarea hărților, probabilităților ori avertizărilor. Se compară advecția existentă cu două ajustări ale intensității. Folosim aceleași traiectorii pentru toate variantele. Mediile rădăcinii intensității în pătrate de 13 și 31 km reduc influența ecourilor izolate. Un termen separat păstrează nucleele susținute de vecinătatea apropiată. Pragurile și ponderile sunt empirice. Varianta B ridică sensibilitatea sub 1 mm/h față de A.

## Ce arată observațiile

Reconstituire pentru 13 decembrie 2026 00 UTC – 14 decembrie 05 UTC. Cele 11 822 de comparații valide la stații provin din prognoze cu ore de încheiere la +60, +90 și +120 minute. O aceeași oră la aceeași stație se poate repeta la termene diferite. Datele nu reprezintă 11 822 de evenimente independente.

|Acumulare într-o oră|Metodă|Detectate|Ratate|Alarme false|POD|FAR|CSI|
|---|---|---:|---:|---:|---:|---:|---:|
|≥ 0,1 mm|Referință|675|477|1 047|58,6%|60,8%|30,7%|
|≥ 0,1 mm|A|657|495|919|57,0%|58,3%|31,7%|
|≥ 0,1 mm|B|679|473|973|58,9%|58,9%|32,0%|
|≥ 1 mm|Referință|65|107|252|37,8%|79,5%|15,3%|
|≥ 1 mm|A și B|68|104|194|39,5%|74,0%|18,6%|

POD este proporția cazurilor observate detectate. FAR este proporția prognozelor pozitive care au fost false. CSI împarte detecțiile la suma detecțiilor, ratărilor și alarmelor false. Eroarea absolută medie a acumulării a fost 0,0956 mm la referință, 0,0801 la A și 0,0812 la B.

La +60 minute, pentru intensitatea instantanee radar ≥ 0,1 mm/h, POD și FAR au fost 57,2% și 45,3% la referință, 61,7% și 44,2% la A, respectiv 63,3% și 45,5% la B. La ≥ 1 mm/h ambele variante au trecut de la 28,9% la 32,6% POD și de la 70,7% la 65,6% FAR. Acest test folosește un punct din patru pe fiecare axă a hărții. Radarul și precipitația orară la sol sunt ținte diferite.

La stația Galați (15310) au existat 81 de perechi valide și nicio acumulare observată de minimum 0,1 mm. Alarmele false au scăzut de la 7 la 5 pentru ambele variante. FAR rămâne 100%, iar POD nu se poate calcula. Eroarea absolută medie locală a crescut de la 0,0269 la 0,0280 mm pentru B.

## Limite și decizie

- Am folosit prima parte a arhivei pentru reglaje și ziua de 12 decembrie pentru verificări intermediare. A a fost fixată înaintea intervalului final. B a fost ajustată după examinarea rezultatelor finale. Avantajul B este exploratoriu.
- Prognozele pornesc din compozitul arhivat, fără toate corecțiile operative. Sunt incluse numai emisiunile eligibile la minutul 00 sau 30 cu ecouri și câmp de deplasare disponibil. Valorile lipsă sunt excluse în comun. Unele observații orare provin din diferența față de totalul pe trei ore. Eșantionul este național și scurt, insuficient pentru concluzii specifice Galațiului sau furtunilor de vară.
- B pierde două detecții la +60 minute la pragul orar mic și crește ușor FAR pe radar la același termen. La pragul orar de 1 mm rămân 104 ratări. Nu se activează automat nicio variantă.
- După integrare, la rulările eligibile, comparația folosește câmpul corectat din fluxul operațional. Reține prima prognoză calculată înainte de începutul orei verificate, la +90 și +120 minute, inclusiv pentru termene ascunse de filtrul de calitate. Exclude +60 deoarece ora ar fi început deja. Citește observațiile după încă trei ore și recalculează scorurile din ultimele 24 de ore în sumarul GitHub Actions. Datele intermediare rămân în radar_cache. Scorurile din ferestre suprapuse nu trebuie însumate.
- Înainte de activare, verificați pe episoade noi și distincte dacă POD crește și FAR scade la fiecare prag și termen. Urmăriți separat intensitățile mari, zonele slab acoperite și Galațiul.

## Reproducere

Extrageți arhivele banca-0, banca-1 și banca-2 din [rularea de test](https://github.com/Ionutbordeianu/harti-observatii/actions/runs/49216768971) în același director bank (630 de fișiere). GitHub păstrează artefactele temporar. Folosiți [stations.js din arhiva observațiilor](https://github.com/Ionutbordeianu/harti-observatii/blob/0f355d8406aed2ffd4afdd1c211b9602c62978ba/data/stations.js). Termenele sunt UTC. Sunt necesare NumPy și SciPy.

```bash
python replay_ploaie.py bank stations.js 2026-12-13 2026-12-14T05
python -m unittest -v test_precipitatii
```

## Memorie și calibrare pe 24 de ore

Se păstrează în GitHub Actions maximum 48 de emisiuni la stații, cu un plafon de 1 MiB pentru fișierul activ. Înregistrările expirate sunt eliminate la următoarea rulare eligibilă a experimentului. În lipsa cadrelor eligibile pot rămâne pe disc până la reluare. Calculul filtrează independent după ora UTC. Copiile de cache ale GitHub și rezumatele rulărilor pot exista mai mult. Bugetul se referă exclusiv la experiment. Harta își păstrează fereastra de trei ore. Experimentul nu adaugă volume radar și nu necesită colector pe laptop.

Coloana adaptiv arată o alegere experimentală făcută înainte de ora prognozată, separat la +90 și +120 de minute, folosind numai observațiile naționale disponibile și maturate. Alegerea se salvează la emitere. După trei ore distincte cu cel puțin o observație validă ≥ 1 mm și minimum 20 de cazuri pozitive la fiecare prag, A sau B devine eligibilă dacă detectează mai mult și produce mai puține alarme false la ambele praguri. Departajarea folosește suma câștigurilor CSI. Altfel se păstrează referința. Pragurile sunt experimentale. Nu există reantrenare de la zero și nici schimbare a prognozei publice. O zi uscată nu poate valida detecția. Rezultatele istorice de mai sus nu evaluează selectorul adaptiv.

Simulare exploratorie a selectorului pe aceleași date, cu istoric din 12 decembrie de la 08 UTC, emisiuni presupuse la 5 minute după observația radar și rezultate numărate din 13 decembrie 00 UTC până la 14 decembrie 05 UTC. Cele 54 de emisiuni la +90 și +120 minute au dat 7 875 de comparații valide. Selectorul a folosit referința de 50 de ori și B de 4 ori. La 0,1 mm, detecțiile au crescut de la 426 la 432, iar alarmele false au scăzut de la 730 la 726. La 1 mm au rămas 41 de detecții, cu 162 de alarme false în loc de 167. În această simulare B fix a avut mai puține alarme false decât selectorul. S-au folosit observațiile arhivate, fără istoricul exact al întârzierilor de raportare. Maximul măsurat pentru starea serializată a fost 525 628 octeți.
