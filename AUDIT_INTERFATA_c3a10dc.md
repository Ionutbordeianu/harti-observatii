# Audit independent: interfața NOWCAST PRO 2.0

Commit auditat: `c3a10dc025544fcdd7914e8f47278f6105b05b8c`. 27.12.2026. Interfața nu a fost modificată.

**Verdict: nu este gata de integrare. 4 probleme blocante.** Afișarea valorilor, paletele, celulele și ordinea cererilor sunt corecte.

## Cum s-a verificat

- `audit_nowcast.cjs`: 60 de verificări și 8 măsurători, cu ceas controlat și defecte provocate. În rularea 52075108274: 51 trec, 9 pică. Cele 9 se grupează în 4 probleme blocante și o recomandare.
- Date reale: site-ul din 27.12 și instantaneul din 26.12, 20:20 UTC, care are **3 celule reale**.
- Pagina cu date și imagini EUMETSAT vii: rularea 52075108306; 800 de valori de la stații, 0 diferențe.
- Testele autorului, neschimbate: **pică** în GitHub Actions și local, 4 din 4 (vezi R1).

## Blocante

### B1. „Fără ecou” este afișat „lipsă”

Din 300 de puncte din România, 260 nu aveau ecou și 10 aveau ecou exclus. Toate au fost afișate „lipsă”; niciunul nu era cu adevărat nevăzut. La Galați, pagina scrie „lipsă” pe vreme uscată, deși radarul funcționează.

**Cauza principală este contractul scris de Claude**, care dădea greșit codul −32767 drept lipsă. Contractul a fost corectat. Se cer trei stări: „fără ecou”, „ecou nemeteorologic, exclus” și „lipsă”.

### B2. Datele vechi arată ca datele actuale

|Situație|Ce afișează|
|---|---|
|prognoză emisă acum 9 h, complet expirată|„Date publicate”, verde|
|radar vechi de 3 h|„Date publicate”, verde|
|fișier de celule vechi de 6 h|„Nicio celulă detectată”|
|la deschidere, stratul Ploaie|termenul +10 min, deja trecut cu 7–17 min|
|pagină lăsată deschisă, 25 de cicluri|nicio cerere de date noi|

Vechimea este scrisă corect, dar cu litere mici și fără avertizare. Se cer: stare vizibilă „date vechi” sau „prognoză expirată”; deschiderea la primul termen viitor; reîmprospătare automată sau, cel puțin, avertizare.

### B3. Animația radar descarcă de fiecare dată aceleași cadre

Un cadru are circa 0,83 MB, iar o buclă de 37 de cadre 30,7 MB. `cache: 'no-store'` le cere din nou la fiecare buclă. La viteza normală înseamnă circa 50 MB pe minut pe datele mobile. Un cadru are cheia în nume și poate fi păstrat. Memoria trebuie totuși limitată.

### B4. „SINCRONĂ · radar și satelit” când radarul lipsește

Dacă fișierul cadrului radar răspunde 404, harta radar e goală, dar eticheta verde rămâne „SINCRONĂ ca oră · radar și satelit”.

## Rezultatul pe cele 10 puncte

|Punct|Rezultat|Dovezi|
|---|---|---|
|1. Celule absente / date lipsă|Corect, cu excepția fișierului vechi (B2)|6 cazuri: gol, 404, trunchiat, `null`, fără oră, fișier gol|
|2. Temperatura|Corect|praguri la −2, −1, −0,5, 0, 0,5, 1, 2 °C; culori vecine bine distincte; 157 de stații reale|
|3. Ploaia de la 0,1 mm/h|Corect|2 587 150 de pixeli, 0 greșiți|
|4. Paleta dBZ|Corect; citirea punctului are B1|pas 0,5 dBZ; 61 de valori, 61 de culori; la mărire ×12, 0 culori interpolate|
|5. Radar–satelit|Etichetă corectă la toate cele 37 de cadre și în animație; B4|540 de cadre de ecran verificate|
|6. Pictograme|Corect; ecranul complet simulat și fără suport|vezi R3|
|7. Celulă activă|Corect pe celule **reale**|3 celule, 54 de valori, 0 diferențe; traiectoria trece prin punctele prognozate|
|8. Animații|Pauza, schimbarea stratului și ordinea cererilor sunt corecte; B3|90 de acțiuni la întâmplare, 0 hărți nepotrivite; cadru lipsă, cadru stricat, emitere nouă|
|9. Calculator și telefon|Corect|9 ecrane × 6 straturi, fără depășire; desen 55–67 ms pe cadru, la procesor de 4 ori mai lent|
|10. Contract|Neîndeplinit: B1, B2 și R2|7 fișiere lipsă pe rând, fără erori JS|

Viteza animației: 0,93 s pe cadru cu rețea rapidă; 1,3 s la 400 ms întârziere; 2,4 s la 1,5 s.

**Memoria: neconcludent.** Procesul a crescut de la 285 la 500 MB în 3 minute de animație. Obiectele JS au rămas la 5 MB. O parte poate veni din instrumentul de test, care reține răspunsurile. De remăsurat după B3, pe un telefon real.

## Recomandări

- **R1.** `tests/nowcast-pro-ui.cjs`, linia 98: testul citește eticheta butonului înainte de evenimentul `fullscreenchange`. Pagina este corectă. Cu o așteptare a etichetei, testul trece 4 din 4.
- **R2.** `dir: null` se afișează „lipsă”; contractul cere „stă pe loc”.
- **R3.** În ecran complet dispare axa de timp. Unele telefoane nu permit ecranul complet; acolo ar ajuta o mărire în pagină.
- **R4.** În animație, harta se golește și valoarea devine „lipsă” până vine cadrul: 17 % din timp la 150 ms întârziere. Păstrați cadrul vechi până la sosirea celui nou sau scrieți „se încarcă”.
- **R5.** Din 37 de cadre radar, cel mult unul poate fi sincron, pentru că se încarcă numai ultima imagine din satelit. La deschidere, comparația a fost nesincronă: radar 07:15, satelit 07:00. Se poate cere imaginea de la ora cadrului.
- **R6.** Razele de incertitudine apar numai ca text. Pe hartă ar trebui desenate ca cercuri sau con.
- **R7.** Harta mărită nu se poate trage cu degetul; se mută numai prin atingerea unui punct.
- **R8.** Legenda cumulului începe la 0,01 mm, dar cea mai mică valoare din fișier este 0,1 mm. Aliniați-o la 0,1.
- **R9.** Istoricul celulei ocupă două rânduri de fiecare moment. Graficul îl arată deja.

## Problemă a infrastructurii, nu a interfeței

„Rafală estimată 0 km/h” apare la celulele slabe pentru că Python transformă o estimare lipsă în 0. Corecția cere un PR separat, cu aprobare.
