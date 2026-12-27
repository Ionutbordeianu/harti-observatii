# Audit integral: interfața NOWCAST PRO 2.0

Commit auditat: `c1e6666b1818690162fe11cff6d271a6d3483972`, ramura `interfata-nowcast-pro-2`. 27.12.2026. Interfața nu a fost modificată.

**Verdict: datele afișate sunt corecte; N1, N2, R2 și R10 sunt rezolvate. Refacerea aduce două defecte de corectat înainte de integrare: derularea blocată pe telefon (N3) și limite de județ desenate drept frontieră (N4).**

## Rezultate

Rularea 52108144848, Chrome 159, date publicate la 27.12 (gh-pages `7c76365`) și instantaneul cu 3 celule reale.

|Suită|Calculator și telefon simulat|
|---|---|
|Testele autorului: Node și Playwright, neschimbate|trec|
|Auditul integral (`audit_nowcast.cjs`)|**82 trec, 0 pică**, 8 măsurători|
|Auditul refacerii (`audit_refacere.cjs`), 1440 × 900, 393 × 852, 320 × 568|45 trec, 8 pică (N3, R11, R12, pe mai multe ecrane)|
|Memoria, 3 minute de animație|277 MB la început, 327 MB la oprire, 194 de cadre desenate, 37 de descărcări|

## Punctele cerute

|Punct|Rezultat|
|---|---|
|N1 istoric anunțat drept vechi|Rezolvat: vechimea se judecă după ultimul cadru publicat; harta nu se mai mișcă (0 px)|
|N2 alegerea pierdută|Rezolvat: se păstrează ora valabilă, iar animația continuă|
|R2 `dir: null`|Rezolvat: „stă pe loc”|
|R10 trafic|Rezolvat: 52 kB comprimat pe reîmprospătare, 3,1 MB pe oră, față de 13,5|
|B1–B4|Rămân rezolvate; fără regresii|

## Refacerea: ce este corect

- Tot conturul României (8 038 de puncte) este vizibil la deschidere, pe toate cele trei ecrane.
- Atingerea citește exact pixelul de sub deget, la 4 niveluri de apropiere, în 4 orașe.
- Tragerea, apropierea cu două degete și rotița sunt ancorate corect și nu schimbă punctul ales sau valoarea.
- Toate cele 3 181 de localități se găsesc după nume, și fără diacritice; numele repetate se deosebesc prin coordonate.
- Sute de etichete, în 48 de vederi: nicio suprapunere.
- Culorile contururilor: preferință stricată, memorie blocată sau harta României lipsă, fără erori.

## De corectat înainte de integrare

**N3. Pe telefon, pagina nu se poate derula cu degetul pe hartă.** `#map{touch-action:none}` oprește derularea și la vederea întregii țări, când harta oricum nu se poate trage. Harta ocupă 48 % din ecran la 393 × 852 și 57 % la 320 × 568. Același gest în afara hărții derulează pagina, deci proba este valabilă.
Propunere: `touch-action: pan-y` cât timp `zoom === 1` și `none` numai la apropiere; la `pointercancel` gestul se abandonează, cum face deja codul.

**N4. 489 km de limite de județ sunt desenate cu culoarea și grosimea frontierei.** Funcția `boundaries()` consideră frontieră orice segment care apare o singură dată. La 169 de segmente din interiorul țării, vârfurile celor două județe nu coincid, deci segmentul nu se împerechează. Se văd ca liniuțe închise la culoare în toată țara și mai tare la alegerea a două culori diferite.
Propunere: frontiera să fie dată de un strat propriu, calculat o singură dată pe server (pot pregăti eu fișierul), nu dedusă în browser.

## Recomandări

- **R11.** Butonul „Reîncarcă” nu cere stațiile dacă ultima cerere are sub 10 minute, fără să spună. La cererea explicită a utilizatorului, limita ar trebui ocolită.
- **R12.** Harta apropiată se poate trage oricât, până în afara Europei. Butonul „România” o aduce înapoi. O limită la dreptunghiul țării este suficientă.
- **R13. Paleta.** Cerința proprietarului a fost ca ploaia și cumulele să aibă culorile hărților de modele (`OM.pr`, `OM.ps`). Straturile „Ploaie 0–8 h” și „Cumul” folosesc palete proprii. Nu este o eroare de date; decizia aparține proprietarului.
- **R14.** Pe telefon simulat, cu procesor de 4 ori mai lent, un desen la tragere durează circa 100 ms la zoom național și 35–50 ms la apropiere. La apropiere este acceptabil.
- Din lista veche: R7 rezolvat; R4 redus de la 17 % la 3 %; R3, R5, R6, R8 și R9 rămân recomandări.

## Ce nu s-a verificat

Telefon fizic, Safari/iOS, cititor de ecran, rețea mobilă reală, vreme convectivă de vară. Celulele: numai cele 3 reale din 26.12.
