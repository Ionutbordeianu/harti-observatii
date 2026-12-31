# Prognoza la +4, +5 și +6 h: protocolul, fixat înaintea oricărui rezultat

Scris pe 27.12.2026, înainte de calculul primului scor. Orice abatere se trece la „Abateri”, la sfârșit, cu motivul ei.

## Datele

| Ce | Sursa | Perioada |
|---|---|---|
| Adevărul | OPERA ACRR, cumul radar pe 1 h, 2 km | 26.09–11.11.2026 (ultima zi din arhivă) |
| Radar la emitere | OPERA RATE la 0, −15, −30 min | aceeași |
| Satelit | H40B, la −30 și −60 min; numai predictor experimental | aceeași |
| Modele | rulările individuale ALADIN 2,3 km, ICON-EU, ECMWF 0,25° | aceeași |

47 de zile, 8 emiteri pe zi, 2 385 de puncte (rețea de 10 km în România). Lipsa rămâne lipsă; un caz intră numai dacă au valoare și adevărul, și algoritmul existent.

**Ploaie** = cel puțin 0,5 mm în ora care se încheie la +L. Adevărul din punct este mediana a 3 × 3 pixeli (6 km), ca un ecou parazit izolat să nu conteze.

## Algoritmul existent (referința)

Replica îmbinării operaționale, cu funcțiile originale din `radar_galati.py`: corecția de poziție, potrivirea distribuției pe radarul de acum, estomparea cu τ = 3 h (varianta activă în producție pe 27.12), ultimele două rulări 00/12 UTC cu întârzierea reală a site-ului, rularea veche cu pondere 0,5. La +4…+6 h producția folosește modelele 100 %.

## Algoritmul nou

1. Consensul modelelor, ponderat după priceperea lor verificată în ultimele 5 zile, separat pe termen.
2. Trăsături: ploaia prognozată în vecinătate de 25 și 55 km și ±1 h, umiditate, instabilitate, ascendență, convergență, nori pe etaje, radarul și satelitul la originea aerului.
3. Probabilitate: media logiților dintre o regresie logistică și arbori cu gradient.
4. **Formare fără ecou:** model separat pentru punctele fără ecou radar la 50 km la emitere, mediat cu modelul general.
5. Un prag pe termen.

- **Varianta A (principală):** exact aceleași rulări ca algoritmul existent.
- **Varianta B (secundară):** toate rulările, după ora reală a apariției.

## Calibrare și validare

- **Principală, înainte în timp:** validare 12.10–11.11.2026, 31 de zile, în 8 blocuri de 4 zile (ultimul de 3). Pentru fiecare bloc se antrenează numai pe zilele de dinainte, cu o zi liberă între ele.
- **Secundară:** toate cele 47 de zile, în blocuri de 4 zile; antrenare pe restul, fără ziua dinainte și cea de după.
- **Pragul:** ales numai pe predicții încrucișate din calibrare, cel mai mic prag la care alarmele false sunt cel mult 85 % din cele ale referinței pe aceleași zile. Nu se modifică după validare.

## Acceptarea, la fiecare dintre +4, +5, +6 h

POD cu cel puțin 10 puncte peste referință; alarme false ≤ referința, ca număr; FAR ≤; CSI și ETS mai mari; POD mai mare la formarea fără ecou, fără mai multe alarme false acolo. Sub +4 h și peste +6 h algoritmul nou nu se aplică, deci rezultatul rămâne identic.

Intervale de încredere de 95 %: reeșantionare pereche pe blocuri de 2 zile, 2 000 de repetări, toate punctele unei zile împreună.

## Categoriile

- Intensitate: 0,5–1; 1–2,5; ≥ 2,5 mm/h.
- Convectivă: maximul orar la 10 km ≥ 5 mm/h; altfel stratiformă. Slabă: 0,5–1 mm/h.
- Zi uscată: sub 0,1 % din cazuri cu ploaie.

## Limite cunoscute dinainte

- Perioada este toamnă; convecția de vară nu este reprezentată.
- Radarul este OPERA, nu compozitul ANM al producției; adevărul radar poate rata ploaia slabă departe de radar și poate exagera local.
- IMGW, ALARO și dezvoltarea verticală din volume nu au arhivă folosită aici.
- Factorul mediu al referinței este refăcut din ultimele emiteri la 3 h, nu la 30 min.

## Abateri

Protocolul a fost publicat în `138afd4`, înaintea primului scor (rularea 52172090357, `d0bdb8d`). După `138afd4` s-au schimbat numai:

- mecanica: descărcarea fișierelor întregi, ordinea fixă a trăsăturilor când lipsește satelitul, scoaterea coloanelor goale din arbori;
- a fost adăugată verificarea la pluviometre, scrisă înaintea rezultatelor.

Nu s-au schimbat datele, trăsăturile, regula pragului, marja, împărțirea sau criteriile. `diagnostic.py` și ablația sunt făcute după validare și nu intră în verdict.
