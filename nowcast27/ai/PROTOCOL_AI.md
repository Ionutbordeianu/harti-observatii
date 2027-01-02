# Modele internaționale preantrenate. Protocol, înaintea oricărui scor

31.12.2026, după mandatul proprietarului de la 09:00. Nu schimbă nicio regulă și niciun rezultat din `PROTOCOL.md`. Nimic de aici nu admite un algoritm; cele 13 zile de vară sunt numai comparație exploratorie.

## Modelele, așa cum au fost publicate, fără reantrenare

|Model|Antrenat pe|Intrare|Ieșire|Termen maxim din proiectare|Licența|
|---|---|---|---|---|---|
|IRENE (FBK, IT4LIA)|radar Italia, 1 km, 5 min|6 câmpuri, mm/h; intern dBZ cu Z = 200 R^1,6, tăiat la 0–60 dBZ|ansamblu, 12 pași|**+60 min**|BSD-2|
|DGMR (DeepMind, implementarea Météo-France)|radar Marea Britanie, 1 km, 5 min|4 câmpuri, mm/h|18 pași|**+90 min**|codul Apache-2.0, ponderile CC BY 4.0|

Peste termenul din proiectare, IRENE poate fi continuat (+90 … +180); rezultatul se dă separat, cu eticheta „în afara antrenării”.

## Intrările radar românești

Compozitul B, mm/h, 590 × 877 pixeli de circa 1 km (grilă regulată în latitudine și longitudine; pixelul are 1,00 km pe nord–sud și 0,97–1,03 km pe est–vest). Aceleași cadre ca în banc, din 5 în 5 minute. Lipsă într-un cadru de intrare: emiterea este „fără prognoză”, nu zero. Pixelii nemăsurați intră în rețea ca 0, fiindcă altceva rețelele nu primesc, iar ieșirea se păstrează numai în acoperirea radarului. Nicio transformare a intensităților pentru a semăna cu radarul de antrenare: distribuțiile se compară și se raportează.

## Ce se judecă, fixat acum

- IRENE, 10 membri, sămânța 27: **primul membru**; **media**; **media cu distribuția membrilor** (PMM). Probabilitatea = fracția membrilor.
- DGMR: **z = 0**, cum îl rulează Météo-France; dacă încape în timp, 6 membri cu sămânța 27, pentru probabilitate.
- Referințe, pe aceleași emiteri: metoda paginii 0–3 h; candidatul înghețat; persistența.
- Aceleași 42 de emiteri pe zi, 13 zile; pixeli de 2 km; praguri 0,5, 2, 5 mm/h; Galați 60 km, Galați 100 km, România.
- Termene: +15, +30, +45, +60, +90, +120, +150, +180, numai unde modelul permite.
- POD, alarme false în număr absolut, FAR, CSI, FSS la 1–41 km, cantitatea, percentila 99, celulele la 1 km cu potrivirea globală, nașterile fără ecou, fiabilitatea și scorul Brier. Pluviometrele: separat, pe cumulul orar, unde există o oră întreagă de prognoză.
- Un pixel fără prognoză este ratat, nu uscat. Emiterile fără prognoză rămân.
- Intervale: trageri pe zile.
- Controlul comparației: metoda paginii și candidatul trebuie să dea aceleași tabele ca runda 5.

Pragul de acceptare rămâne neschimbat: POD +10 puncte la +120 și +180, fără mai multe alarme false, separat pe domenii. IRENE și DGMR nu ajung la +120 din proiectare, deci **nu îl pot îndeplini singure**; pot fi cel mult o componentă pentru 0–90 de minute.

## Completare, înaintea oricărui scor (31.12.2026, 09:26)

- DGMR rulează pe instantaneul 1536×1280, cel folosit de Météo-France, numai cu memorie de schimb: 102–104 s pe emitere, 12,5 GB. Cei 6 membri ar cere circa 8 ore pe zi de date, deci se judecă **numai z = 0** (un membru).
- Instantaneul 256×256 merge (1,4 s, 3 GB), dar ar cere lipirea bucăților; nu se folosește la scoruri.
- IRENE: 1 membru, media, PMM și probabilitatea din 10 membri.
- Referința „persistență” = ultima imagine, nemișcată.
- **RainNet v1.0** (DWD RY, 1 km, 5 minute, MIT pentru cod, ponderile pe Zenodo 3630429) se adaugă ca al treilea model AI, determinist, până la +60 min, cu preprelucrarea autorului. Aceleași scoruri, același lot.

## Golurile și indisponibilitatea, înaintea oricărui scor (mesajul proprietarului din 31.12.2026, 09:39)

Rețelele nu au cod pentru „nemăsurat”; golul intră ca 0. Efectul se măsoară, nu se presupune:

- **Lângă goluri** = pixelul stă la cel mult 50 km de un pixel nemăsurat în vreunul din cele 6 cadre de intrare (marginea acoperirii radar este și ea gol). **Departe** = restul.
- **Comun** = pixelii și emiterile unde **toate** produsele au prognoză. Numai aici se compară cinstit numărul alarmelor false. **Necomun** = restul.
- **Toate** = departe + lângă + necomun = toate emiterile planificate. Fără prognoză = ploaie ratată, nu zero ploaie și nu caz scos.
- La fiecare produs se scriu: pixelii fără prognoză, câți dintre ei au avut ploaie și alarmele false făcute de celelalte produse exact acolo. Aceasta este reducerea artificială a FA.
- **Proba golului**: pe cadre cu acoperire plină se șterge un disc cunoscut și se compară cu prognoza din cadrele întregi.

Proba golului pentru IRENE (52927310589, 9 cazuri): în discul șters, la +60 și ≥ 0,5 mm/h, POD scade de la 0,524 la 0,017, iar alarmele false de la 4.609 la 27. Un gol nemarcat ar arăta deci ca o reducere de 99 % a alarmelor false. De aceea, **înaintea scorurilor pe 13 zile**: unde ultima imagine nu are măsurătoare, modelul AI se socotește **fără prognoză** (strat „necomun”), nu „fără ploaie”.

## IRENE dincolo de +60 și Global MetNet, scris la 31.12.2026, 11:46 (commit 5f69f9a)

### IRENE-180 (`irene36`): prelungire în afara antrenării

- Aceleași ponderi, aceiași 10 membri, aceeași sămânță, 36 de pași în loc de 12. Rețeaua a fost învățată până la +60; +90 … +180 este **extrapolare** și se scrie așa peste tot.
- Se judecă media și PMM (membrul singur nu se păstrează, din cauza memoriei). Două variante, nu una aleasă după rezultat.
- Lotul, emiterile, măștile, straturile și pragurile rămân cele de mai sus. Criteriul: la +120 și +180, POD cu cel puțin 10 puncte peste metoda portalului, fără mai multe alarme false, separat în Galați 60 km, Galați 100 km și România, pe „toate” și pe „comun”.
- Nicio reglare: nici prag, nici corecție de cantitate. Dacă nu trece, rămâne NEADMIS în forma aceasta.
- Dacă trece pe aceste zile, tot nu se admite: sunt zile de calibrare. Urmează validarea prospectivă.

### Global MetNet

Colecția `projects/global-precipitation-nowcast/assets/metnet_nowcast` nu este încă accesibilă contului proprietarului. Regulile, dinainte:

- Întâi se citesc numai descrierile: benzi, unități, ora inițializării, termene, praguri de probabilitate. Nicio unitate nu se presupune.
- **Ora emiterii.** Articolul modelului dă circa o oră întârziere a mozaicului de satelit. Până la o oră de publicare dovedită, o inițializare se folosește numai la emiterile de la cel puțin 60 de minute după ea. Prognoza la +120 folosește deci termenul de cel puțin +180 al modelului.
- Arhiva refăcută este din 3 în 3 ore. Se judecă numai emiterile cu inițializarea la cel mult 90 de minute în urmă; restul se numără ca indisponibile. Portalul se judecă pe **aceleași** emiteri.
- 5 km față de 2 km: adevărul se mediază pe 0,05° și scorurile se dau pe aceeași grilă pentru toate produsele; separat, la 2 km, ca să se vadă pierderea.
- Pragurile de probabilitate sunt cele publicate de Google, nu reglate pe lotul nostru.
- Prognozele refăcute pot folosi intrări care în timp real nu ar fi ajuns la timp. Scorul lor este un **maxim posibil**, nu performanța operațională.
- Înregistrarea este personală și necomercială: datele rămân în testele izolate, nu intră în portal și nu se folosesc la serviciu.

## Completări după reauditul din 31.12.2026, 12:18

**Cronologia, corectată.** Protocolul 5f69f9a este anterior oricărui rezultat IRENE-180 și Global MetNet. **Nu** este anterior tuturor rezultatelor IRENE până la +60: scorurile primului caz (27.08, 16:00 UTC) au fost citite în jurul orei 10:12, iar judecata zilelor 19.07 și 27.08 se terminase la 11:19, cu 27 de minute înainte. Tabelele acelor două zile nu fuseseră citite, dar existau. Regulile pentru +60 sunt cele din comiterile anterioare rulării 52934431903.

**Judecătorul, versiunea 2** (rularea 52934431903 a fost oprită; zilele ei gata rămân numai ca probă de identitate):

- **Brier:** aceeași mască pentru rețea și pentru portal: pixel măsurat la intrare și la termen, prognozat de toate produsele, domeniu acoperit cel puțin pe jumătate. Pixelii scoși se numără.
- **Nașterile și cutiile fără naștere:** până la +180, la toate cele șase termene. Un produs care nu ajunge la termen nu are scor acolo, nu are zero.
- **Zile și produse lipsă:** se judecă numai zilele în care există toate produsele, aceleași pentru toate. Lista lipsurilor se scrie; sub 13 zile rezultatul este „INCOMPLET”, fără verdict. O zi dublă oprește programul.
- **Intensitatea, pe clase care nu se suprapun**, pe pixeli de 2 km: slabă 0,5–2,5 mm/h, moderată 2,5–10, puternică 10–50, violentă peste 50. Pentru fiecare: câtă se prinde deloc, câtă în aceeași clasă, câtă se prognozează fără ploaie. În plus, POD, FA și CSI la ≥ 10 și ≥ 20 mm/h.
- **Structura și celulele:** și la +120 și +180.

**Global MetNet, întârzierea.** Cele „circa 60 de minute” din articol sunt vârsta mozaicului de satelit, **nu** ora publicării prognozei. Înlocuiește regula de mai sus: se judecă trei întârzieri, **60, 90 și 120 de minute** de la inițializare, toate trei raportate, niciuna aleasă după scor. Ora publicării se dovedește numai prin urmărire în timp real, cu patru ore scrise separat: inițializarea, publicarea, primirea, valabilitatea.

- Pereche: numai emiterile unde există și MetNet, și portalul. Separat, **sistemul complet**: MetNet unde există, altfel portalul, pe toate emiterile planificate.
- Grila nativă de 0,05° are la Galați 3,9 × 5,6 km. Radarul se aduce la ea prin mediere conservativă, pe același interval de timp ca prognoza. Trecerea la 2 km nu adaugă detaliu și nu se prezintă ca rezoluție.
- Înregistrarea necomercială a proiectului nu înseamnă acces la colecție. Accesul se consideră obținut numai când prima imagine se citește.

## NowcastNet și celelalte soluții internaționale, scris la 31.12.2026, 13:00, înaintea oricărei rulări

- **NowcastNet:** ponderile MRMS publicate, 9 cadre la 10 minute, 1024×1024 la 1 km, 20 de pași de 10 minute, până la +200. Este primul model din lot al cărui orizont propriu cuprinde +120 și +180.
- **Proba tehnică:** un caz, 27.08.2026, 16:00 UTC, cu două scenarii. Trece dacă ponderile se potrivesc fără lipsuri, ieșirea nu are NaN, este în mm/h și încape sub 5 minute pe emitere pe patru procesoare. Nu se citește ca scor.
- **Dacă trece:** aceleași 13 zile, aceleași emiteri, măști, straturi, clase și praguri. Un scenariu cu sămânța 27 și, dacă timpul permite, media a patru. Fără reantrenare și fără prag reglat. Emiterea de la 06:00 nu are cadrele de la 04:40: se numără ca indisponibilă, nu se scoate.
- Între pașii de 10 minute nu se interpolează: +15 și +45 nu au scor; la nașteri ține ultima imagine.
- Criteriul: +120 și +180, POD +10 puncte, fără mai multe alarme false, în fiecare din cele trei domenii; inițierea separat; pluviometrele separat.
- **Amestecul pe scări cu modele numerice (varianta belgiană, STEPS):** se deosebește de S-PROG, respins, prin adăugarea unui model numeric cu ponderi pe fiecare scară. Pe vara 2026 singurul model numeric arhivat cu ora publicării este ECMWF 0,25°; ALARO-4 ANM și IMGW nu au arhivă de vară. Deci nu se judecă acum pe vară cu ele; se pregătește pentru datele strânse din 2027.

## Corecturi înaintea oricărei probe NowcastNet sau STEPS (reauditurile 8252131797 și 8252443225, 31.12.2026)

- **Valori nevalide.** NaN, infinit sau peste 600 mm/h în ieșirea unei rețele = emiterea este nevalidă, se declară în `nevalide` și se judecă ratată. Nu se repară. Codul unic: `codare.py`; 65535 = fără prognoză.
- **Ploaia orei**, la pluviometre: suma pașilor proprii ai modelului, fiecare cu durata lui. Un pas lipsă = cumul lipsă. Regula este aceeași pentru portal; înainte se acceptau 10 pași din 12.
- **Golurile.** Straturile comune folosesc reuniunea istoriilor tuturor modelelor, deci și t−80 pentru NowcastNet. În plus, fiecare rețea are straturile ei native, cu portalul judecat pe aceiași pixeli.
- **Manifestul** se fixează înainte: cele 13 zile, produsele și cele 48 de emiteri. Fără manifest nu există „complet”. O zi străină se scoate.
- **STEPS cu model.** Rata este constantă pe ora modelului și păstrează exact ploaia ei; alegerea este făcută înaintea scorurilor. În afara domeniului ICON-EU și la ore lipsă nu există prognoză. Ora publicării este regula nominală, rulare + 4,5 h: **cronologie aproximată retrospectiv**. Sensibilitatea: +60 și +120 de minute.
- **EF4INCA:** numai exemplul autorilor. Radarul pus de două ori nu ține loc de INCA.
- **Cazul de iarnă 26.12, 07:00 UTC** este diagnostic. Nu schimbă nimic la candidați.

### NowcastNet, varianta N128 (31.12.2026, scrisă înaintea oricărui scor NowcastNet)

La singurul caz rulat (27.08, 16:00 UTC; rularea 52960943961), rețeaua a dat 2 pixeli-pași peste 600 mm/h, maximum 797. După regula de mai sus, emiterea este nevalidă și **rămâne așa** la `nowcastnet`. Se judecă separat `nowcastnet128`: valorile **finite** peste 128 mm/h se opresc la 128, marginea la care codul autorilor taie intrarea. NaN și infinitul rămân nevalide. Pragurile judecate merg până la 20 mm/h, deci oprirea nu schimbă POD și FA; schimbă numai maximul și percentilele. Se publică ambele, cu numărul valorilor oprite. Verdictul strict este al lui `nowcastnet`.
