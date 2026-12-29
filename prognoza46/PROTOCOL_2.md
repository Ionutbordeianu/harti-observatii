# Prognoza la +4, +5 și +6 h: protocolul 2, fixat înaintea oricărui scor nou

Scris pe 29.12.2026, după auditul 8159931144. Înlocuiește protocolul 1 pentru probele noi; rezultatele vechi rămân cum sunt, neatinse. Orice abatere se trece la sfârșit, cu dată și motiv.

## 1. Ce se prognozează

- Ora valabilă pentru termenul L este intervalul (t+L−1, t+L]. Radarul și pluviometrele se citesc pe acest interval.
- Referința se calculează pe **același** interval, ca medie a cadrelor motorului operațional din acea oră, nu din intervalul următor. Aceasta corectează nepotrivirea semnalată la audit.
- Pragul principal: 0,5 mm într-o oră. Raportate și 0,1; 0,2; 1; 2,5 mm.

## 2. Poarta 1: fidelitatea referinței

Nicio afirmație despre „față de producție” fără aceasta.

- Se rulează funcțiile motorului neschimbat din `radar_galati.py` (commit fixat), cu aceleași intrări, și se compară numeric cu prognozele chiar publicate și păstrate din 23.12.2026 încoace.
- Trece dacă: diferența mediană ≤ 0,02 mm/h și aceeași clasă (ploaie / fără ploaie la 0,5) în cel puțin 99 % din puncte.
- **Limită cunoscută:** pentru iulie–septembrie nu există arhivă ALARO ANM, ALARO IMGW sau AROME IMGW. Referința de vară va fi motorul cu trei modele din patru și se va numi **referință aproximativă**. Câștigul pe vară nu poate fi prezentat drept câștig față de producție.

## 3. Poarta 2: numai informație disponibilă la emitere

Fiecare intrare are `issue_time`, `run_time`, `valid_start`, `valid_end`, `first_available_at`. Se folosește numai dacă `first_available_at ≤ issue_time`; excluderile se numără.

Ora reală de apariție nu se păstrează pentru rulările de vară. Se folosesc întârzieri fixe, din maximul observat pe 90 de zile (vezi `INVENTAR_VARA.md`), plus 15 minute:

|Model|00 UTC|06|12|18|
|---|---|---|---|---|
|ECMWF 9 km|7,50 h|7,00 h|7,50 h|7,00 h|
|ICON-EU|4,50 h|4,50 h|4,50 h|4,50 h|
|ALADIN CHMI|6,75 h|8,00 h|6,75 h|7,00 h|

Radar: 15 minute; satelit H40B: 45 minute; ACRR se folosește numai pentru orele încheiate de cel puțin 15 minute. Sensibilitate obligatorie: aceleași scoruri cu întârzieri +1 h și +3 h la modele.

## 4. Adevărul

- Principal: OPERA ACRR în punct. Sensibilitate: mediana 3 × 3, maximul 3 × 3, FSS pe 10 și 20 km. Concluzia se dă numai dacă semnul câștigului este același la toate.
- Clase la emitere: **cu ecou**, **fără ecou confirmat** (cel puțin 95 % acoperire validă, cu indice de calitate, pe 50 km), **necunoscut**. Necunoscut nu intră la „fără ecou”.
- Pluviometre: GHCNh, numai rapoarte cu durata cumulului cunoscută (cod de măsurare) și control de calitate; plus totalul zilnic oficial ANM, 156–160 de stații, ca verificare a bilanțului pe zi.

## 5. Împărțirea

- Calibrare: 01.07–31.08. O zi liberă la mijloc.
- Alegerea variantei și pragurile, pe termen: numai prin validare încrucișată pe zile, în calibrare.
- **Test final, folosit o singură dată:** 02.09–30.09.2026 și 12.10–11.11.2026. A doua perioadă a mai fost văzută în protocolul 1, deci se raportează separat și nu poate decide singură.
- Iarna: numai prospectiv, din datele care se strâng de acum.

## 6. Variantele, testate separat și apoi combinat

R referința; V1 ponderi dinamice; V2 cele mai recente rulări disponibile; V3 consens cu dependență între modele; V4 corecție de poziție și timp; V5 model separat pentru formare fără ecou; V6 mediu: umezeală, CAPE, CIN, ascendență, convergență, nori; V7 tendințe radar și satelit; V8 calibrarea probabilităților; VF combinația aleasă pe calibrare; VC varianta conservatoare, care revine la R când lipsesc date sau când calibrarea nu este bună. „Toate modelele de acord” se testează numai ca să se vadă câtă ploaie reală ar elimina.

GFS, GEFS, GEM, GSM, AIFS sunt excluse. BOLAM: renunțat de proprietar la 29.12.2026.

## 7. Acceptarea, la fiecare dintre +4, +5, +6 h

POD cu cel puțin 10 puncte peste referință; alarme false ≤ referința, ca număr absolut; FAR ≤; CSI și ETS mai mari; POD mai mare fără ecou, cu limita inferioară a intervalului peste zero și fără mai multe alarme false acolo; câștig confirmat la pluviometre; fără regresie la ≥ 2,5 mm/h; celelalte termene neschimbate. Un singur criteriu neîndeplinit la un singur termen înseamnă **respins**.

Intervale de 95 %: reeșantionare pereche pe blocuri de 2 zile, 2 000 de repetări. România și Galați (100 km) separat.

## Abateri

Niciuna.
