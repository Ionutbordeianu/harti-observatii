# CI-Guard: inițierea convectivă fără ecou radar. Protocol

Scris la 30.12.2026, înaintea oricărui scor al variantelor CI-1 … CI-5. Cerut prin trei mandate din aceeași zi (CI-Guard, reauditul, CAPE Sharpening). Se adaugă la `PROTOCOL.md`; nu îi schimbă pragurile. Nimic din vara 2026 nu admite un algoritm.

## 1. Întrebarea

Se pot anticipa, la +30 … +180 min, celulele care nu există încă pe radar, fără să crească numărul total de alarme false al sistemului?

## 2. Domenii și termene

Cercul de 400 km (date și context). Judecate separat: România, Galați 100 km, Galați 60 km. Termene: +30, +60, +90, +120, +150, +180. Praguri: 0,5, 2 și 5 mm/h.

## 3. Ce este o naștere (`initiere.py`)

1. O arie de cel puțin 10 km² cu ≥ 35 dBZ.
2. Niciun pixel ≥ 35 dBZ la cel mult 15 km în cele 10 minute dinainte și la cel mult 5 km în cele 30 de minute dinainte. Pragul și această regulă urmează definiția folosită în literatură (Colbert și colab., 2019; Fan și colab.), cu 10 în loc de 11 minute, fiindcă avem un cadru la 5 minute.
3. Persistă în următoarele două cadre, la cel mult 10 km. Aria și persistența sunt alegerea noastră.
4. Dacă istoricul vecinătății de 15 km este măsurat sub 90 %, cu `qvalid`: „naștere nesigură”, numărată separat.

**Clasa, la fiecare emitere**, pe discul din care poate veni aerul (10 km + 18 km/h × termen):

|Clasa|În disc, la emitere|
|---|---|
|nouă (a)|niciun ecou ≥ 0,1 mm/h|
|intensificare (b)|ecou slab, sub 35 dBZ|
|adusă (c)|exista deja ≥ 35 dBZ|
|necunoscută|sub 90 % măsurat, sau aer din afara domeniului|

Numai clasa (a) este inițiere fără ecou. (b) și (c) se dau separat.

## 4. Unitatea judecată

Cutii de 20 × 20 km, la fiecare emitere :00 și :30. Observat = o naștere sigură din clasa (a) în ultimele 30 de minute ale termenului. Prognozat = probabilitatea peste un prag ales numai pe zilele de învățare. Se dau și potrivirea exactă, și cea cu o cutie vecină. Cutiile cu ≥ 35 dBZ la emitere nu intră aici: acolo lucrează 0–3 h.

## 5. Variantele

|Varianta|Intrări|Stare|
|---|---|---|
|CI-0|extrapolarea paginii și climatologia orei, pe zilele de învățare|se poate|
|CI-1|numai modele|vara 2026: vezi secțiunea 7|
|CI-2|numai evoluția norilor (FCI, CTTH, tip, mască, LI)|se poate|
|CI-3|modele + satelit + stații|se poate, cu limitele din secțiunea 7|
|CI-4 B|CI-3 + diferența TCWV satelit − model, ca predictor|după dovada TCWV|
|CI-4 C|CI-3 + CAPE/CIN recalculate cu umiditatea ajustată|cere profiluri|
|CI-4 D|CI-4 C + convergență, urcare, scăderea CIN, nori|cere profiluri|
|CI-5|CI-4 + ICON-IL|așteaptă datele|

Metode: întâi regresia logistică, apoi gradient boosting sau Random Forest. O metodă mai complexă rămâne numai dacă bate regresia logistică pe zilele lăsate afară. Semnalele satelitare intră ca factori de probabilitate, nu ca declanșatoare de sine stătătoare.

## 6. Reguli pentru date

- O sursă intră numai dacă era **publicată** la emitere. Ora publicării se ia din catalog; dacă lipsește, întârzierea p95 măsurată.
- **Lipsa nu este senin.** Cer senin = masca de nori (0678) spune senin, cu calitate bună. Fără mască: necunoscut. `geneza.py` punea 300 K la orice lipsă; rezultatul lui rămâne valabil numai ca probă a unei reguli simple.
- Paralaxa se corectează cu deplasările din produsul CTTH. Ziua, noaptea și norii înalți care acoperă convecția sunt straturi separate.
- Emiterile fără satelit nu se scot. Se dau: masca comună și sistemul întreg, cu varianta de rezervă.
- TCWV este o coloană, nu un profil. Ajustarea se face întâi ca în studiu (aceeași formă a profilului), apoi cu trei distribuții diferite ale umezelii și cu ± incertitudinea satelitului. Dacă semnul efectului asupra CAPE sau CIN depinde de alegere, cazul este „nesigur”.
- ERA5 numai diagnostic, etichetat. ECMWF 0,25° nu se prezintă drept ECMWF 9 km.
- ICON-IL pleacă din IFS, la margini și la început, și asimilează precipitațiile OPERA (din noiembrie 2021, după ECMWF Newsletter): nu este independent nici de ECMWF, nici de OPERA. Aportul lui se măsoară numai prin scoatere, fără pondere dinainte.

## 7. Învățare și judecată

- **Dezvoltare:** zilele din iulie–august deja alese. Zi lăsată afară, niciodată emiteri ale aceleiași zile de ambele părți.
- **Verificare de drum:** zilele din mai–iunie, o singură dată, cu varianta înghețată prin commit.
- **Decide numai mai–august 2027**, prospectiv, cu emiterile salvate înaintea observațiilor.
- Blocul statistic este ziua. Pixelii și cutiile nu sunt observații independente. Sub 10 zile cu nașteri din clasa (a) într-un domeniu: neconcludent acolo.

## 8. Ce se raportează

H, M, FA, TN, POD, FAR, CSI, FSS, Brier și calibrarea probabilităților; numere absolute; separat nașterile (a) și zilele fără ploaie; radarul ANM și pluviometrele separat; OPERA numai diagnostic. Față de referință: detectări câștigate, detectări pierdute, alarme false adăugate, alarme false eliminate.

## 9. Pragul de acceptare, neschimbat

POD cu cel puțin 10 puncte mai mare la +120 și +180, limita inferioară a intervalului peste zero, fără creșterea numărului absolut de alarme false și fără scădere la Galați.

**Observație, înaintea scorurilor.** În clasa (a) extrapolarea nu prognozează nimic, deci are aproape zero alarme false. Orice sistem care anunță ceva acolo adaugă alarme. Condiția se judecă de aceea pe **sistemul întreg**: alarmele adăugate de CI-Guard trebuie acoperite de cele eliminate în altă parte. Cifra din clasa (a) se dă separat, oricum ar ieși. Dacă auditorul consideră că pragul trebuie aplicat numai în clasa (a), criteriul este practic de neatins și trebuie spus de pe acum.
