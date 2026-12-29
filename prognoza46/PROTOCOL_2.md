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

## Abateri și precizări

**29.12.2026, după auditul 8183625274, înaintea oricărui scor nou.** Regulile sunt acum și în cod: `p2/reguli.py`, cu teste.

1. **Perioada care decide este 02.09–25.09.2026.** 26–30.09 a intrat în protocolul 1 (`comun.py`: prima zi 26.09), deci nu mai este nevăzută; se raportează separat, ca și 12.10–11.11. Niciuna dintre ele nu poate decide. Dacă nici 02–25.09 nu ajunge pentru interval de încredere peste zero, verdictul este negativ, nu se lungește perioada.
2. **Calitatea radar.** Antetul ODIM citit direct: `gain` 1, `offset` 0, sarcina `pl.imgw.quality.qi_total`, deci valoarea brută era deja 0…1. La DBZH calitatea lipsește în cea mai mare parte (cod −9999000), deci DBZH nu se folosește pentru „fără ecou confirmat”. Prag preînregistrat: **QI ≥ 0,5**; sensibilitate raportată la 0,3 și 0,7. Pixelul cu valoare 0 și QI mai mic este nevăzut, nu uscat.
3. **Ecou:** cel puțin 2 pixeli vecini văzuți cu ≥ 0,1 mm/h în 50 km. **Absență confirmată:** niciunul și cel puțin 95 % din disc văzut. Restul, inclusiv marginea câmpului: necunoscut.
4. **Radarul la emitere** este cel de la t−15 min, nu de la t. Ponderile dinamice și calibrarea mobilă folosesc o oră observată numai după încă 15 minute.
5. **Date de încălzire:** 25–30.06. Adevărul se adună până la 01.10, 03 UTC. Rulările: toate cele patru cicluri, până la +42 h.
6. ICON-EU: CIN −999,9 și vârf convectiv −500 sunt marcaje „nedefinit”, nu valori. `tot_prec` este cumul de la începutul rulării (`stepRange` 0–h).
7. `ecmwf_ifs025` este refuzat de cod. ECMWF 9 km înseamnă `ecmwf_ifs`, grila nativă; punctele colectate la 20 km sunt un pilot, nu rezoluția produsului.
8. **Poarta 1** se raportează separat pe: cazuri umede, praguri, termen, Galați; cu P95 și maximul erorii și cu partea de cazuri și puncte acoperite. 99 % pe toate punctele nu ajunge, fiind dominat de zone uscate: aceeași clasă se cere în cel puțin 99 % din **punctele umede în cel puțin una dintre părți**.
