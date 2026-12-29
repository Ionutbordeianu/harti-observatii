# Experiment BOLAM: protocol, scris înaintea rezultatelor (29.12.2026)

Separat de producție: numai citește, nimic nu intră în portal, ponderi, evaluarea oficială sau hărți.

- **Întrebarea:** la ploaie, este BOLAM (CNR-ISAC, 0,075°, inițializat din GFS) cel puțin la fel de bun ca modelele folosite deja, la stațiile din România?
- **Rulări:** toate cele de la 00 UTC pe care sursa le mai are și pentru care există măsurători.
- **Modele:** BOLAM (GRIB, cel mai apropiat punct); ALADIN 2,3 km, ICON-EU, ECMWF 9 km (Open-Meteo, aceeași rulare 00 UTC, fără corecție de altitudine); ALARO-4 (GRIB ANM, neajustat după relief).
- **Măsurători:** pluviometrele din arhiva portalului. O zi intră numai cu cel puțin 20 din 24 de ore măsurate; modelul se adună pe exact aceleași ore. Lipsa nu este zero.
- **Comparație pereche:** numai cazurile (stație, rulare, zi) pe care le au toate modelele.
- **Scoruri:** abatere, MAE, RMSE, corelație; ETS, POD, FAR la 1, 5 și 10 mm pe 24 h; separat ziua 1, 2 și 3; separat zona Galați (100 km).
- **Incertitudine:** rulările se suprapun și sunt puține, deci intervalul de 90 % vine din reeșantionarea zilelor întregi, nu a stațiilor.
- **Criteriu pentru continuarea experimentului (nu pentru activare):** în ziua 1, MAE nu mai mare decât mediana celorlalte patru modele și ETS la 1 mm nu mai mic decât mediana lor.
- **Limite știute:** 8 rulări dintr-o singură perioadă de iarnă; publicat în jur de 05:10 UTC, o dată pe zi. Un rezultat bun nu este o validare; una serioasă cere câteva luni.

## Modificare din 29.12.2026, înainte de a vedea vreun scor

Între 24 și 28 decembrie arhiva orară nu are ploaie măsurată (pana EUMETNET). Referința devine **ploaia zilnică oficială ANM**, numai valorile validate (qc = 0). Data D înseamnă 06 UTC D – 06 UTC D+1 (verificat anterior, vezi `obs_harti.py`; acum nu a putut fi reverificat, fiindcă nu există cazuri cu toate orele necesare). Ferestrele prognozei: ziua 1 = orele 7–30, ziua 2 = orele 31–54, dacă totalul zilnic se încheie la 06 UTC. Ziua 3 nu încape în cele 72 h ale BOLAM. Restul protocolului rămâne neschimbat; ALADIN are orizontul lui și intră numai unde are toate orele.

## Încheiere

Experimentul a fost oprit la cererea proprietarului, 29.12.2026, înainte de calculul scorurilor față de pluviometre. S-au extras numai prognozele la stații. Nu există deci un rezultat de verificare, nici bun, nici slab.
