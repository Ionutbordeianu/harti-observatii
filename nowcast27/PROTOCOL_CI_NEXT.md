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
