# MTG-S1 IRS nivel 2: pregătirea integrării experimentale

31.12.2026. Exclusiv cercetare. Nimic de aici nu este rezultat meteorologic.

## 1. Ce este dovedit și ce nu

|Afirmație|Stare|
|---|---|
|IRS nivel 1 este în catalog: 0737 (300 de componente principale) și 0741 (spectre)|dovedit, din catalog, 31.12.2026|
|nivelul 1 apare în catalog la 3,2 min (0737) și 6,4 min (0741), median; 96 de produse pe zi; 535 MB și 4,6 GB pe produs|măsurat pe 24 h, 52914938232. Latența nivelului 2 nu se poate deduce de aici|
|IRS nivel 2 (IRS-2-SVP) **nu** este încă în catalog|dovedit: 203 colecții, căutate după titlu|
|LAC4 acoperă Europa la 30 de minute; formatul nivelului 2 este netCDF-4|din documentele EUMETSAT|
|SVP conține profile de temperatură și vapori, parametri de nori, coloane totale și indici de instabilitate|din specificația EUMETSAT (rezumatul din căutare; documentul întreg nu s-a putut deschide de aici)|
|numele variabilelor, CAPE/CIN/MLCAPE/MUCAPE, incertitudinile, mărimea fișierului|**neverificat de noi**; se confirmă pe specificație și pe primul fișier|
|aprilie 2027 ca dată|termen indicat, „cel mai devreme”; nu îl putem confirma|

## 2. API 2.0.0

- `mtg.py` vorbește ambele versiuni; adresa API-ului nu mai este scrisă în niciun alt modul (test).
- Autentificarea: contul EUMETSAT, prin eumdac 4.0.0 (OAuth2). Jetoanele stau într-un dosar temporar, șters la sfârșitul jobului; nimic secret în jurnale.
- **Dovada, rularea 52913739255:** pe 10 colecții, vara 2026 și acum, catalogul este identic în 20 de cazuri din 20, iar fișierele descărcate au aceiași octeți în 8 din 8.
- Perechea de secrete bună este `EUMETSAT_USER` și `EUMETSAT_PASSWORD`. `EUMDAC_USER`/`EUMDAC_PW` este refuzată de server; ar trebui ștearsă sau corectată de proprietar.

**Inventarul modulelor:**

|Modul|Vechiul API|Ce se face|
|---|---|---|
|`nowcast27/`: mtg, geneza, ci_arhiva, ci_recuperare, ci_surse, inventar_mtg, tcwv|migrat|gata|
|`test_ceata.py` (main)|încearcă întâi v2, care merge|nimic; ramura v1 devine moartă în februarie|
|`verificare_satelit.py` (main)|folosește **numai** v1, dacă există cheia veche|un rând de schimbat; cere aprobarea proprietarului, fiindcă este în main|
|`test_eumetsat.py`, `inventar/`, `proba27/` (ramuri vechi)|v1|se migrează numai dacă se mai rulează|
|paginile și `satelit_nori.py`|EUMETView (WMS), nu Data Store|nu sunt atinse de schimbare|
|colectorul de pe D:|nu folosește EUMETSAT deloc|nimic|

## 3. Supravegherea

`irs.py catalog`: cere titlul fiecărei colecții și spune dacă a apărut nivelul 2. Dacă un singur titlu nu se citește, răspunsul este „nu se știe”, nu „nu”. `irs.py latenta`: întârzierea reală și golurile, din catalog.

## 4. Citirea

`irs.py citeste` ia numai câmpurile de vedere de la cel mult 400 km de Galați. Nu presupune numele variabilelor: le caută după descriere și unități, iar dacă un rol are zero sau mai mulți candidați, se oprește și cere o hartă confirmată pe specificație. Testul folosește un fișier făcut de noi și dovedește numai decodarea.

## 5. Spațiul

Estimare, nu măsurare: cu un pas de 6–7 km sunt circa 11 000–14 000 de puncte în cercul de 400 km. Temperatura, umezeala și erorile lor, pe 60 de niveluri până la 300 hPa, pe 2 octeți: circa 6 MB la scanare, sub 300 MB pe zi, înainte de compresie. Un sezon mai–august: cel mult 37 GB. Regula: fișierul întreg LAC4 se șterge după decupare și verificarea SHA-256; plafon propriu de 40 GB din cei 200; rezerva de 50 GB rămâne.

## 6. Experimentul

1. **Întâi profilul.** IRS față de radiosondajele București și cele vecine: abatere, RMSE și cât din erori acoperă incertitudinea declarată. Fără asta, nimic mai departe.
2. **CAPE Sharpening.** Aceleași cazuri: profilul modelului; cu TCWV; cu profilul IRS; IRS singur. Fiecare cu incertitudinea propagată. Dacă semnul efectului se schimbă în interiorul incertitudinii: neconcludent.
3. **CI-Guard.** Varianta cu IRS față de aceeași variantă fără IRS, pe masca comună, și sistemul întreg cu rezerva fixată dinainte.
4. **Împreună:** IRS, FCI, radarul ANM și modelele de înaltă rezoluție, cu aportul fiecăruia prin scoatere.

Termene: +30, +60, +90, +120, +150, +180. Domenii: Galați 60 km, Galați 100 km, România. IRS vede numai printre nori: acoperirea utilizabilă se dă întâi, pe ore. O scanare intră numai dacă era publicată la emitere. Pragul rămâne cel aprobat: +10 puncte POD la +120 și +180, fără mai multe alarme false în sistemul combinat, fără compensare. Decide numai sezonul 2027.
