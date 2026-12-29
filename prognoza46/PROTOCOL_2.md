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

- **Decide radarul ANM**, unde este valid: cumulul pe oră din produsele ANM, cu masca de acoperire. Un pixel nevăzut este lipsă, nu zero.
- **Pluviometrele, separat.** Nu se amestecă cu radarul; stațiile folosite la o corecție nu se folosesc la verificarea ei.
- **OPERA, numai diagnostic.** Nu decide. Pe vara 2026 depășește pragurile zilnice de 2,21 ori mai des decât pluviometrele oficiale (PR #47).
- Sensibilitate: mediana 3 × 3, maximul 3 × 3, FSS pe 10 și 20 km. Concluzia se dă numai dacă semnul câștigului este același la toate.
- Clase la emitere: **cu ecou**, **fără ecou confirmat**, **necunoscut** (abaterea 9). Necunoscut nu intră la „fără ecou”.
- Pluviometre: GHCNh, numai rapoarte cu durata cumulului cunoscută (cod de măsurare) și control de calitate; plus totalul zilnic oficial ANM, 156–160 de stații, ca verificare a bilanțului pe zi.

## 5. Împărțirea

- Calibrare: 01.07–31.08.2026. Alegerea variantei și a pragurilor, pe termen: numai prin validare încrucișată pe zile, în calibrare.
- 02.09–11.11.2026: numai verificare de drum. Toate aceste zile au fost consultate, în protocolul 1 sau în diagnosticele OPERA din PR #47. **Niciuna nu decide.**
- **Decide numai o perioadă viitoare**, începută după înghețarea variantei printr-un commit (`INGHETAT` în `reguli.py`). Se încheie după numărul de zile, episoade și evenimente **observate** (`dovada.sfarsit`), cel târziu la 120 de zile, niciodată după scoruri. Vara se judecă din mai 2027, iarna separat.

## 6. Variantele, testate separat și apoi combinat

R referința; V1 ponderi dinamice; V2 cele mai recente rulări disponibile; V3 consens cu dependență între modele; V4 corecție de poziție și timp; V5 model separat pentru formare fără ecou; V6 mediu: umezeală, CAPE, CIN, ascendență, convergență, nori; V7 tendințe radar și satelit; V8 calibrarea probabilităților; VF combinația aleasă pe calibrare; VC varianta conservatoare, care revine la R când lipsesc date sau când calibrarea nu este bună. „Toate modelele de acord” se testează numai ca să se vadă câtă ploaie reală ar elimina.

GFS, GEFS, GEM, GSM, AIFS sunt excluse. BOLAM: renunțat de proprietar la 29.12.2026.

## 7. Acceptarea, la fiecare dintre +4, +5, +6 h

POD cu cel puțin 10 puncte peste referință; alarme false ≤ referința, ca număr absolut; FAR ≤; CSI și ETS mai mari; POD mai mare fără ecou, cu limita inferioară a intervalului peste zero și fără mai multe alarme false acolo; câștig confirmat la pluviometre; fără regresie la ≥ 2,5 mm/h; celelalte termene neschimbate. Un singur criteriu neîndeplinit la un singur termen înseamnă **respins**; un criteriu fără destulă dovadă înseamnă **neconcludent**. Ambele înseamnă: nu se activează.

Intervale de 95 %: reeșantionare pereche pe episoade întregi, 2 000 de repetări. România și Galați (100 km) separat.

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

**29.12.2026, după auditul 8186865661, înaintea oricărui scor nou.** Punctele 1, 3 și 8 de mai sus se citesc cu aceste schimbări:

9. **Fără ecou confirmat** cere acum ca în 50 km să nu fie nicio valoare ≥ 0,1 mm/h, nici izolată, nici cu calitate mică. Un pixel singur, de exemplu 20 mm/h cu QI 1, poate fi începutul unei celule: cazul este **necunoscut**. Strat de sensibilitate: același pixel socotit ecou.
10. **Intrările.** Se cere `run_time ≤ first_available_at ≤ issue_time`, intervalul de valabilitate egal cu cel al termenului și fus orar la fiecare oră. Observațiile au câmpurile lor, `obs_start` și `obs_end`, separate de valabilitatea prognozelor.
11. **Dovada minimă, pe fiecare domeniu, strat și termen:** 60 de zile; 10 episoade cu ploaie (8 la 2,5 mm) și 5 uscate; 200 de evenimente observate (100 la fără ecou, la pluviometre și la 2,5 mm); cel puțin 95 % din cazurile cu adevăr evaluate pereche, și tot 95 % din cele cu ploaie; cel mult 5 % servite din rezervă. O zi este „cu ploaie” dacă cel puțin 1 % din cazurile ei trec pragul (0,1 % la 2,5 mm). Sub acestea: **neconcludent**.
12. **Serviciul complet** se judecă separat: unde varianta lipsește se pune referința. Nici acolo nu are voie să crească numărul alarmelor false sau să scadă POD.
13. Pluviometrele, ploaia intensă și celelalte termene intră ca tabele și diferențe numerice, nu ca „da / nu”.
