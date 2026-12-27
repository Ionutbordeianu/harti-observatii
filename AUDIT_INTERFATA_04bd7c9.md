# Reaudit independent: interfața NOWCAST PRO 2.0

Commit auditat: `04bd7c9c8e13fab0db21f66674655998e516f055`. 27.12.2026. Interfața nu a fost modificată. Înlocuiește verdictul din `AUDIT_INTERFATA_c3a10dc.md`.

**Verdict: B1, B2, B3, B4 și R1 sunt rezolvate. Nu mai există valori greșite sau afirmații false despre sincronizare. Rămân două efecte noi ale corecției B2 (N1, N2), de corectat înainte de integrare.**

Rularea 52080240509, pe date din 27.12, 08:05 UTC, și pe instantaneul cu 3 celule reale: 73 de verificări trec, 5 pică, 12 măsurători. Cele 5: N1 (1), N2 (3), R2 (1, cunoscut). Testele autorului trec pe calculator și pe telefon simulat.

## Punctele reverificate

|Punct|Rezultat|Dovezi|
|---|---|---|
|B1|Rezolvat|1 552 290 de celule din 3 cadre, 0 stări greșite: 103 203 lipsă, 1 320 842 fără ecou, 30 699 excluse, 97 546 cu precipitații; 300 de puncte alese, 0 diferențe|
|B2 vechime|Rezolvat|pragurile 30/120/30 min, verificate la un minut înainte și după; prognoza expiră la minutul ei; deschiderea la primul termen viitor|
|B2 reîmprospătare|Rezolvat, cu N1 și N2|cadru nou preluat singur; cadrul mai vechi, punctul ales și mărirea se păstrează; server oprit: datele rămân cu avertizare, apoi revin; cererile nu se suprapun; fila ascunsă nu cere date|
|B3 descărcări|Rezolvat|două parcurgeri: 37 de descărcări, câte una pe cadru (29 MB o singură dată)|
|B3 corectitudine|Confirmat|28 de cadre comune între două publicări: niciun conținut schimbat sub aceeași cheie, deci păstrarea după cheie este sigură|
|B4|Rezolvat|404, fișier stricat și cadru în încărcare: „NESINCRONĂ”; 547 de cadre de ecran în animație, 0 etichete greșite|
|R1|Rezolvat|testul așteaptă eticheta butonului|

## Memoria: concludent

`audit_memorie.cjs` măsoară fără interceptarea cererilor, cu un server local (telefon simulat, viteză normală, 3 minute, circa 5 bucle).

|Versiune|Început|După eliberare, la 1, 2, 3 min|La oprire|
|---|---|---|---|
|c3a10dc, local|215 MB|401, 417, 462|403 MB|
|04bd7c9, local|223 MB|347, 353, 414|295 MB|
|04bd7c9, GitHub Actions|251 MB|374, 374, 377|320 MB|

Proba decisivă: după 199 de cadre desenate și după 1 248 de cadre (animație accelerată), memoria la oprire este aceeași, 295 MB. Nu există acumulare. În timpul animației accelerate a urcat temporar până la 638 MB. Pe un telefon real nu s-a măsurat.

## De corectat înainte de integrare

**N1. Istoricul radar este anunțat drept „DATE VECHI” când sursa este proaspătă.** 33 din 37 de cadre primesc avertizarea, pentru că vârsta se socotește de la cadrul ales, nu de la ultimul cadru publicat. În animație avertizarea este aproape permanentă, deci nu mai deosebește o pană reală. În plus, banda apare și dispare la fiecare buclă și mută harta: radar 37 px pe calculator și 24 px pe telefon; prognoză 38 și 57 px.
Propunere: vechimea radarului se judecă după ultimul cadru din `frames.js`; cadrele mai vechi se marchează neutru, „istoric”; banda are loc rezervat sau stă peste hartă.

**N2. La sosirea datelor noi se pierde ce a ales utilizatorul.** Cine se uită la prognoza de la +300 min este mutat la +20 min la fiecare emitere nouă (ora afișată este corectă, dar schimbarea nu este anunțată). La stratul „Calitate estimată”, de la +180 la +30 min. Animația radar se oprește la fiecare cadru nou.
Propunere: se păstrează cel mai apropiat termen după **ora valabilă**, nu după numărul de minute; animația se reia de la același cadru.

## Recomandări

- **R2–R9** au rămas, cum a anunțat autorul. R2 (`dir: null` afișat „lipsă”) este singura abatere de la contract dintre ele.
- **R10. Trafic.** O reîmprospătare cere toate cele 7 fișiere, circa 225 kB comprimat pe minut, adică 13,5 MB pe oră, chiar dacă nimic nu s-a schimbat. `harta_ro.js` (84 kB) se poate cere o singură dată, iar `stations.js` (76 kB) la 10 minute.

## Ce nu s-a verificat

Telefon fizic, Safari/iOS și rețea mobilă reală. Celulele active: numai pe cele 3 celule reale din 26.12.
