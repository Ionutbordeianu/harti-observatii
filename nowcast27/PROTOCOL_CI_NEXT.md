# CI-Guard Next. Protocol experimental

Scris la 31.12.2026, după cererea proprietarului de la 07:18 și înaintea oricărui scor. Nu schimbă `PROTOCOL.md`, `PROTOCOL_CI.md` și niciun rezultat. Pragurile de acceptare rămân: POD +10 puncte la +120 și +180, fără creșterea numărului absolut de alarme false, separat pentru Galați 60 km, Galați 100 km și România. Domeniul de cercetare: 400 km. Termene: +30, +60, +90, +120, +150, +180, cu zilele fără precipitații incluse.

## 1. De ce o variantă nouă

- CI-Guard are MUCAPE, dar nu are CIN: energia există des, iar convecția pornește numai unde bariera cade.
- Pe celule de 10 km și vecinătăți de 30 km, un nor de 3–5 km dispare în medie, iar un nor care trece pare un nor care crește.
- Un detector care numai adaugă ploaie nu poate scoate alarmele false ale câmpului de bază.

## 2. Pasul N1: mediul din model (se judecă primul)

Se adaugă la CI-3, calculate din profilul ECMWF 0,25° (8 niveluri și solul), la ora valabilității:

|Predictor|Definiție|
|---|---|
|CAPE, CIN|parcela amestecată pe 50 hPa, pseudoadiabatic, temperatură virtuală (`cape_ajustat.py`, verificat cu MetPy)|
|există nivel de convecție liberă|0 sau 1; fără el, CIN nu este zero, ci 300 J/kg, cu indicatorul alături|
|evoluția CIN și a apei precipitabile|valoarea minus cea cu 3 ore înainte, din **aceeași** rulare|
|convergența stratului limită|minus divergența medie la 1000, 925 și 850 hPa|
|fluxul de umezeală|convergența × umezeala specifică, media la 1000, 925 și 850 hPa|
|mișcarea verticală|la 850 hPa, pe lângă cea de la 700|
|instabilitatea de altitudine|θe la 850 minus θe la 500 hPa|

N1 se compară cu CI-3 pe **aceleași** cutii. Rămâne numai dacă bate CI-3 la Brier, cu limita inferioară peste zero, la +120 și la +180, în România. Limita cunoscută: la 0,25° convergența de briză sau de relief nu se vede; un rezultat negativ nu infirmă mecanismul, ci numai acest model.

## 3. Pasul N2: norii, unul câte unul, la rezoluția nativă

1. Obiecte pe grila nativă de 2 km (CTTH, tipul norilor, OCA), din 10 în 10 minute; câmpurile vizibile de 0,5–1 km din L1c numai ziua.
2. Urmărirea: întâi se estimează deplasarea fundalului, din corelația câmpurilor vecine; norul se leagă după poziția **mutată**, nu după cea veche. Un nor nou = fără părinte după mutare.
3. Creșterea reală, pe obiect: răcirea vârfului, mărirea ariei, trecerea la gheață, creșterea grosimii optice. Deplasarea se scrie separat.
4. Controlul obligatoriu: un câmp de nori numai mutat, fără creștere, trebuie să dea creștere zero. Fără acest test, N2 nu se judecă.
5. Paralaxa din CTTH; norii înalți care acoperă convecția și noaptea sunt straturi separate.

Volumul decide lotul: întâi cele 13 zile alese, apoi restul, dacă încap.

## 4. Pasul N3: umezeala măsurată

TCWV din OLCI (1121, 1122), indicii FCI (0683) și, când apar, profilurile **MTG-S1 IRS nivel 2**. CAPE Sharpening rămâne neconcludent cât timp înălțimea umezelii este presupusă. IRS o poate măsura: când apare, se judecă întâi profilul lui față de radiosondaje, abia apoi CAPE și CIN.

## 5. FA-Guard, modul separat

- Lucrează numai pe alarmele câmpului de bază: pentru fiecare arie prognozată ≥ 2 și ≥ 5 mm/h, probabilitatea ca ea să nu existe la valabilitate.
- Predictori: vârsta și tendința celulei, distanța până la originea ecoului, incertitudinea deplasării, CIN și umezeala pe traseu, prezența norului din satelit.
- **Nicio eliminare nejustificată:** pragul se alege pe zilele de învățare astfel încât detectările pierdute să fie cel mult 1 % din detectările bazei, în fiecare domeniu, termen și prag; pe zilele judecate se dau **toate** detectările pierdute, în numere absolute. O pierdere la Galați nu se compensează nicăieri.
- FA-Guard și CI-Guard se judecă întâi separat, apoi împreună, ca un singur câmp.
- Candidatul 0–3 h respins nu intră în el.

## 6. Contribuția fiecărui model

Se măsoară prin adăugare și prin scoatere, pe aceleași emiteri, numai cu rulări dovedit publicate. Ce se poate acum:

|Model|Vara 2026|De acum înainte|
|---|---|---|
|ECMWF 0,25°|da, câmpuri și profil (N1)|da|
|ECMWF 9 km|numai puncte, prin Open-Meteo; profilul și ora publicării trebuie dovedite|da|
|ALADIN 2,3 km (CHMI)|puncte și 8 niveluri, prin Open-Meteo; ora publicării nedovedită|da|
|ALARO-4 ANM|numai ce s-a păstrat; fără arhivă publică|colectorul, din 4 ianuarie|
|AROME, ALARO, ICON (IMGW)|nu avem arhivă de vară|din rulările portalului|
|ARPEGE 0,05°|nu avem arhivă de vară|monitorizare în PR #46|
|ICON Israel 2,8 km|indisponibil|când apare|

„Nu avem arhivă” înseamnă că aportul lor de vară **nu se poate măsura înainte de sezonul 2027**.

## 7. Adevărul

Radarul ANM prioritar; pluviometrele separat; OPERA numai diagnostic. Dezvoltarea: iulie–august 2026. Mai–iunie: o singură dată, cu varianta înghețată. Decide numai 2027.

## Abateri și corecturi, după reauditul din 31.12.2026, ora 09:04

Rezultatul din rularea 52912084575 rămâne cum a ieșit. Nimic nu se reglează din nou pe același lot.

- **B47-18, abatere de la secțiunea 2.** Protocolul cere, pentru CIN și apa precipitabilă, valoarea la ora valabilității minus cea cu 3 ore înainte. Codul a folosit diferența dintre cele două termene ale modelului care cuprind valabilitatea (a → a+3 h). Cele două sunt egale numai când valabilitatea cade chiar pe a+3 h; altfel fereastra codului se întinde și după ora valabilității. Nu este informație din viitor (ambele termene vin din rularea deja publicată), dar nu este predictorul scris. Deci **N1 judecat = „N1, cu diferența pe intervalul modelului”**, nu N1 din protocol. O variantă corectată se numește **N1b**, își scrie protocolul înainte și nu se judecă pe aceste zile. Acum nu se rulează.
- **B47-17.** Numărătorile de indisponibilitate a satelitului folosesc acum aceeași condiție cu care se alege detectorul, pe trei motive care se adună exact: scanarea lipsă, norii nemăsurați pe loc, norii nemăsurați la locul mutat.
- **B47-19.** Diagnosticul cu prag ales după rezultat numără acum atâtea **alarme în total** (nimerite și false) câte nașteri sunt. Înainte limita numai alarmele false. Nu intră în niciun verdict.
- **ECMWF.** Cele 310 înregistrări verificate cuprind **249 de inițializări distincte**; restul sunt aceleași rulări cerute de două zile vecine.

### N2, regulile de stare și de identitate (înaintea oricărui scor N2; `nori.py`, `test_nori.py`)

1. Patru stări separate: observație lipsă, produs invalid, cer senin măsurat, nor măsurat (norii subțiri, fragmentați sau fără temperatură au semnul lor, `ALTNOR`).
2. Un nor este „nou” numai dacă locul lui de dinainte a fost măsurat în întregime și nu are niciun părinte. Dacă nu există deplasare măsurată în apropiere, „nou” se poate spune numai când cerul a fost senin, măsurat, pe toată distanța de căutare.
3. Fiecare nor vechi se mută cu numele lui. Legătura cere cel puțin 2 pixeli și 10 % din norul mai mic.
4. Răcirea, creșterea ariei și trecerea la gheață se scriu numai pentru „continuare”: un părinte, un urmaș, niciunul tăiat de margine sau de un gol. Divizarea și contopirea se numără, fără creștere atribuită.
5. Tot ce nu se poate spune este „nemăsurat”, cu motivul.
