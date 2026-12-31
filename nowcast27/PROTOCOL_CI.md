# CI-Guard: inițierea convectivă fără ecou radar. Protocol

Scris la 30.12.2026, înaintea oricărui scor al variantelor CI-1 … CI-5. Cerut prin trei mandate din aceeași zi (CI-Guard, reauditul, CAPE Sharpening). Se adaugă la `PROTOCOL.md`; nu îi schimbă pragurile. Nimic din vara 2026 nu admite un algoritm.

## 1. Întrebarea

Se pot anticipa, la +30 … +180 min, celulele care nu există încă pe radar, fără să crească numărul total de alarme false al sistemului?

## 2. Domenii și termene

Cercul de 400 km (date și context). Judecate separat: România, Galați 100 km, Galați 60 km. Termene: +30, +60, +90, +120, +150, +180. Praguri: 0,5, 2 și 5 mm/h.

## 3. Ce este o naștere (`initiere.py`)

1. O arie de cel puțin 10 km² cu ≥ 35 dBZ.
2. Niciun pixel ≥ 35 dBZ la cel mult 15 km în cele 10 minute dinainte și la cel mult 5 km în cele 30 de minute dinainte. Pragul și această regulă urmează definiția folosită în literatură (Colbert și colab., 2019; Fan și colab.), cu 10 în loc de 11 minute, fiindcă avem un cadru la 5 minute.
3. **Aceeași celulă** persistă în următoarele două cadre: urmașul se alege unu la unu față de toate celulele cadrului, cu marginile la cel mult 6 km (72 km/h). Dacă și altă celulă ajunge în același urmaș, este contopire: „nesigură”, oricare ar fi aleasă. Dacă centrul sare peste 10 km într-un cadru, asocierea este „nesigură”. Aria și persistența sunt alegerea noastră.
4. „Sigură” numai dacă este măsurat (`qvalid`) cel puțin 90 % din vecinătatea **întregii** celule: 15 km și, separat, 5 km în fiecare din cele 6 cadre dinainte; 10 km în jurul **urmașului**, în fiecare din cele două de după (B47-8a). Ce iese din grilă este nemăsurat. Altfel: „nesigură”, cu motivul, numărată separat.

*Corectat la 30.12.2026 (B47-8), înaintea oricărui scor: acoperirea se măsura într-un pătrat în jurul centrului, iar persistența accepta orice celulă vecină. Inventarul 52750294265 (158 de nașteri sigure în România, 8 la Galați) este retras.*

**Clasa, la fiecare emitere**, pe discul din care poate veni aerul (10 km + 18 km/h × termen):

|Clasa|În disc, la emitere|
|---|---|
|nouă (a)|niciun ecou ≥ 0,1 mm/h|
|intensificare (b)|ecou slab, sub 35 dBZ|
|adusă (c)|exista deja ≥ 35 dBZ|
|necunoscută|sub 90 % măsurat, sau aer din afara domeniului|

Clasa se calculează pentru **toate** cutiile, la toate emiterile și termenele, din datele emiterii și din termenul nominal (mijlocul ferestrei de 30 de minute). Locul și ora nașterii observate nu intră nicăieri în predictori; ele sunt numai adevărul. Emiterile fără deplasare, mai ales cele fără ecou, rămân în tabel, socotite pe loc, și se numără separat. Alternativă de cercetat: advecția cu vântul modelului.

„Fără naștere” este un adevăr numai dacă, pentru toată fereastra, cele 6 cadre dinainte și cele 2 de după sunt măsurate ≥ 90 % pe cutie și pe 15 km în jurul ei. Altfel cutia este „nemăsurată” și nu intră la negative. Ferestrele de la capătul zilei primesc cadrele zilei următoare.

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

- O sursă intră numai dacă era **publicată** la emitere. Ora publicării se ia din catalog, pentru fiecare fișier. Dacă lipsește, cazul nu intră în acceptare; întârzierea p95 se folosește numai ca probă de sensibilitate.
- **Lipsa nu este senin.** Cer senin = masca de nori (0678) spune senin, cu calitate bună. Fără mască: necunoscut. `geneza.py` punea 300 K la orice lipsă; rezultatul lui rămâne valabil numai ca probă a unei reguli simple.
- Paralaxa se corectează cu deplasările din produsul CTTH. Ziua, noaptea și norii înalți care acoperă convecția sunt straturi separate.
- Emiterile fără satelit nu se scot. Se dau: masca comună și sistemul întreg, cu varianta de rezervă.
- TCWV este o coloană, nu un profil. CAPE Sharpening se judecă factorial, pe aceleași cazuri: (0) fără TCWV; (1) TCWV numai ca predictor; (2) CAPE și CIN din profilul neajustat; (3) din profilul ajustat, cu trei distribuții ale umezelii (forma studiului; numai stratul limită; numai deasupra lui), fiecare la TCWV − σ, TCWV, TCWV + σ. Aportul lui (3) se măsoară față de (1) și (2), nu numai față de (0). Dacă semnul efectului asupra CAPE sau CIN depinde de distribuție sau de σ, cazul este „nesigur”. Dacă lipsesc profilurile: neconcludent.
- Acoperirea TCWV se dă pe grila de 3 km, fără pixeli numărați de două ori (`tcwv_grila.py`): văzut, fără nor, utilizabil. „Utilizabil” cere mediana incertitudinii ≤ 6 kg/m², ca ipoteză de calibrare fixată înaintea scorurilor; pragul nu se alege după POD sau alarme. Momentul publicării este cel din catalog, întreg; fără el, trecerea nu intră în validarea cauzală (B47-9a).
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

**Confirmat de proprietar la 30.12.2026, 16:38, după opinia auditorului:**

1. Condiția alarmelor false se aplică **sistemului combinat** (0–3 h plus CI-Guard, ca un singur câmp publicat), separat pentru Galați 60 km, Galați 100 km și România, la fiecare termen și prag.
2. Nicio compensare: nici între domenii, nici între termene, nici între praguri. O pierdere la Galați nu se acoperă cu un câștig în țară.
3. Cutiile de 20 × 20 km nu se adună la pixeli. CI-Guard scrie un **câmp de intensitate** pe aceiași pixeli; sistemul combinat = maximul dintre el și câmpul de bază, numai în clasa „nouă”. Scorul pe cutii descrie detectorul; verdictul îl dă câmpul combinat.
4. Se dau: detectări câștigate și pierdute, alarme adăugate și eliminate, POD, FAR, CSI, FPR; rata avertizărilor false ale detectorului; potrivirea unu la unu a evenimentelor; zilele uscate separat.
5. Bugetul de alarme al CI-Guard, adică pragul probabilității, se fixează numai pe zilele de calibrare: cel mult câte alarme elimină câmpul de bază față de extrapolare, **în același domeniu, la același termen și prag**. Unde baza nu elimină nimic, bugetul este zero și CI-Guard tace.
6. Totul se îngheață prin commit înaintea primului scor de verificare.

În clasa „nouă” extrapolarea nu anunță aproape nimic, deci are aproape zero alarme. Cifra din această clasă se dă oricum ar ieși.

## 10. Prima probă a detectorului: predictorii și judecata, înghețate înaintea scorurilor (31.12.2026)

Scris înainte ca vreun predictor să fie alăturat vreunei nașteri. Codul: `ci_arhiva.py` (predictorii), `ci_antrenare.py` (judecata).

1. **Lotul:** toate cele 62 de zile din iulie–august 2026. Numai cutiile din clasa „nouă”, fără ≥ 35 dBZ în cutie. Adevărul „nesigur” sau „nemăsurat” nu se învață și nu se judecă; se numără.
2. **Locul din care se citește satelitul:** cutia, mutată înapoi cu vântul mediu 700–500 hPa al modelului, pe durata de la emitere la mijlocul ferestrei. Radarul nu are ce urmări în clasa „nouă”.
3. **CI-0:** ora (sinus și cosinus). **CI-1:** CI-0 și ECMWF 0,25° la ora valabilității: √MUCAPE, apa precipitabilă, ploaia modelului, deficitul de saturație la 2 m, T850 − T500, umezeala la 700 și 500 hPa, forfecarea 925–500, divergența la 925, mișcarea verticală la 700. **CI-2:** CI-0 și satelitul pe 3 × 3 celule de 10 km: fracția norilor sub 0 °C și sub −20 °C, creșterea primei în 30 de minute, fracția acoperită după mască, fulgerele din 30 de minute pe 30 km și pe 70 km, K și LI din GII. **CI-3:** toate.
4. Un predictor lipsă primește media zilelor de învățare și un indicator de lipsă. O celulă cu nori după mască, dar fără temperatură în CTTH, este necunoscută, nu caldă.
5. **Metoda:** regresie logistică cu penalizare L2, C = 1, câte una pe termen. Apoi, numai pentru comparație, gradient boosting cu parametri ficși. O zi lăsată afară pe rând.
6. **Pragul probabilității:** cel cu CSI maxim pe zilele de învățare. Se dă și POD la un număr de alarme egal cu numărul nașterilor.
7. **Se raportează**, pe România, Galați 100 km și Galați 60 km: zile cu nașteri, H, M, FA, TN, scorul Brier față de CI-0, aria sub curba precizie–detectare, calibrarea; intervale prin tragerea zilelor.
8. **Continuarea** spre câmpul de intensitate (secțiunea 9, punctul 3) numai dacă CI-3 bate CI-0 la Brier, cu limita inferioară peste zero, la +60 și la +120, în România. Altfel: neconcludent sau negativ, scris ca atare. Sub 10 zile cu nașteri într-un domeniu: neconcludent acolo.
9. Orice schimbare a predictorilor după primul scor este o variantă nouă, cu alt nume, și nu înlocuiește rezultatul de aici.

## 11. Versiunea 2 a primei probe, după reauditul 8244878610 (31.12.2026), înaintea oricărui scor

Secțiunea 10 nu a produs niciun scor. Predictorii variantelor CI-1 și CI-3 rămân cei de acolo; se schimbă numai ce urmează.

1. **Modelul (B47-12):** `ci_ecmwf.py`. O rulare intră numai dacă are toate câmpurile la toate cele 5 termene, verificate mesaj cu mesaj, și ora publicării cunoscută. Ora este Last-Modified: un proxy retrospectiv, nu un jurnal de recepție. De aceea întreaga probă este **diagnostic de dezvoltare**, chiar dacă scorul ar fi bun.
2. **Eșantionul (B47-13):** nicio oportunitate nu se scoate fiindcă lipsește o sursă. Se dau două scoruri, separat: **masca comună** (cutiile unde există și model, și satelit; toate variantele pe aceleași cutii) și **sistemul întreg** (toate cutiile), cu rezerva fixată aici: CI-3 → CI-1, dacă lipsește satelitul → CI-2F, dacă lipsește modelul → CI-0. Se numără, pe termen și domeniu: planificate, cu naștere, fără, nesigure, nemăsurate, fără model, fără satelit, fără deplasare.
3. **CI-2 nu era independentă de model**, fiindcă își muta locul cu vântul lui. Se numește acum CI-2V. Varianta numai din satelit este **CI-2F**: aceiași predictori, citiți pe cutie, fără mutare.
4. **Învățarea (B47-14):** blocuri de 3 zile calendaristice lăsate afară, fără ziua dinainte și fără cea de după bloc. Zilele de după bloc intră în învățare, deci rezultatul este retrospectiv. Se dă separat și varianta **cronologică**: se învață numai din trecut, de la 1 august încolo.
5. Pentru învățare se păstrează toate nașterile și o cutie negativă din 20, aleasă fără legătură cu datele, cu ponderea 20. Judecata folosește toate cutiile.
6. **Pragul operațional** se alege numai din zilele de învățare (CSI maxim). „POD la un număr de alarme egal cu numărul nașterilor” folosește adevărul zilelor judecate: este **oracol, numai diagnostic**, și se tipărește ca atare.
7. Intervalele: trageri pe blocurile de 3 zile. Se dau Brier, precizie–detectare, calibrare, H, M, FA, TN, POD.
8. Mai–iunie 2026 rămâne neatins, pentru o singură verificare cu varianta înghețată. Decide numai 2027, prospectiv. Poarta Brier este una de cercetare; secțiunea 9 rămâne neschimbată pentru sistemul întreg, fără compensare între domenii, termene sau praguri. Sub 10 zile cu nașteri: niciun verdict.
