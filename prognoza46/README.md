# Prognoza ploii la +4, +5 și +6 h: experiment

**Verdict: criteriile de acceptare NU sunt îndeplinite.** Algoritmul nu este propus pentru producție. Totul stă pe ramura `prognoza-4-6h`; nimic nu este legat de portal, de fluxuri sau de ponderile oficiale.

## Rezultatul principal

Test înainte în timp: 12.10–11.11.2026, 31 de zile, 8 emiteri pe zi, 2 385 de puncte, ploaie ≥ 0,5 mm/h. Referința este replica algoritmului existent, pe aceleași cazuri.

|Varianta|Termen|POD|Δ POD, interval 95 % (pp)|Alarme false|FAR|CSI|ETS|
|---|---|---|---|---|---|---|---|
|A: aceleași rulări|+4 h|0,482 → 0,524|+4,2 [−2,0; +10,4]|19 366 → 17 611|0,579 → 0,535|0,290 → 0,327|0,263 → 0,301|
|A|+5 h|0,474 → 0,488|+1,4 [−5,4; +7,8]|19 161 → 16 845|0,576 → 0,537|0,288 → 0,312|0,262 → 0,286|
|A|+6 h|0,479 → 0,468|−1,2 [−8,0; +4,9]|18 521 → 15 889|0,570 → 0,538|0,293 → 0,303|0,267 → 0,278|
|B: toate rulările disponibile|+4 h|0,482 → 0,627|+14,5 [+6,2; +21,4]|19 366 → **23 633**|0,579 → 0,563|0,290 → 0,346|0,263 → 0,318|
|B|+5 h|0,474 → 0,580|+10,6 [+2,2; +17,0]|19 161 → **22 005**|0,576 → 0,560|0,288 → 0,333|0,262 → 0,305|
|B|+6 h|0,479 → 0,566|+8,7 [−0,1; +15,0]|18 521 → **22 043**|0,570 → 0,572|0,293 → 0,322|0,267 → 0,294|

- **A**, varianta principală, scade alarmele false, dar nu câștigă 10 puncte de POD la niciun termen.
- **B** câștigă 10 puncte la +4 și +5 h, dar cu mai multe alarme false. Condiția „zero creștere” este încălcată.
- În testul secundar, pe blocuri, B îndeplinește toate criteriile generale la +4 h (POD +11,8; alarme 21 659 → 18 800), nu și la +5 h (+9,1) și +6 h (+6,0).

## Formarea fără ecou la emitere (niciun ecou la 50 km)

|Varianta|Termen|POD|Alarme false|
|---|---|---|---|
|A|+4 h|0,230 → 0,264|1 657 → 791|
|A|+5 h|0,281 → 0,262|1 858 → 1 064|
|A|+6 h|0,314 → 0,281|2 097 → 1 534|
|B|+4 h|0,230 → 0,356|1 657 → 1 129|
|B|+5 h|0,281 → 0,337|1 858 → 1 458|
|B|+6 h|0,314 → 0,339|2 097 → 2 115|

Toate intervalele de încredere ale ΔPOD includ zero, deci îmbunătățirea la formare **nu este demonstrată**.

## Verificarea la pluviometre: nu confirmă câștigul

57 de stații orare. La A, POD scade: −3,4, −6,2 și −7,0 pp. La B: +4,4, +1,3 și −0,7 pp, cu mai multe alarme. Potrivirea dintre pluviometre și radarul observat este însă slabă: 548 de ore cu ploaie la ambele, 949 numai la pluviometru, 751 numai la radar. La cele mai concordante stații concluzia rămâne aceeași (`rezultate/DIAGNOSTIC.md`).

**Consecința:** o parte din câștig poate fi învățarea felului în care vede radarul OPERA, nu a ploii de la sol.

## Regresii

- **Ploaie ≥ 2,5 mm/h:** A detectează mai puțin (−0,9, −3,3 și −5,0 pp); B mai mult (+12,1, +9,7 și +6,1).
- **Convectivă:** A −2,0, −3,4 și −5,0 pp; B +10,2, +8,5 și +5,0.
- **Zile singulare:** pe 29.10 ambele variante ratează aproape toată ploaia detectată de algoritmul existent (+4 h: 263 → 10 și 263 → 11).
- **Celelalte termene:** algoritmul nou este definit numai la +4…+6 h, deci nu le schimbă. Trecerea dintre +3 și +4 h pe hartă nu a fost testată.

## De ce nu a reușit (analiză după validare)

1. **Calibrare insuficientă.** Primul bloc a avut 15 zile de calibrare, aproape toate uscate: circa 300 de cazuri cu ploaie pe termen în punctele folosite la antrenare. B are alarme în plus mai ales în primele două blocuri (12–19.10).
2. **La număr egal de alarme** B ar fi peste referință cu +11,5, +8,1 și +5,5 pp. Pragul este ales aici pe validare, deci cifra este optimistă și nu contează la acceptare.
3. **Rulările mai noi ajută cel mai mult** (diferența A–B). Radarul la emitere ajută mai puțin. H40B nu aduce câștig măsurabil. Contribuția umidității, instabilității, ascendenței și norilor este vizibilă la formarea fără ecou, dar nedemonstrată statistic (`rezultate/ABLATIE.md`).

## Cele 170 de puncte ratate

Explicate în [`cazul170/CAZUL_170.md`](cazul170/CAZUL_170.md): 25 de perechi oră–termen dintr-o singură dimineață, 17.12.2026, aproape toate fără ecou la emitere și fără semnal în vreun model IMGW.

## Limite

- **Date:** radarul arhivat și rulările se suprapun 48 de zile, numai toamna. Convecția de vară nu este testată. Datele **nu ajung** pentru acceptare.
- **Referința este o replică**, cu funcțiile originale, dar cu radar OPERA în loc de ANM, ponderi egale între modele și factor mediu recalculat la 3 h. Nu a fost comparată cu prognozele reale păstrate (numai 23–27.12).
- **Clasa convectivă** vine din intensitatea observată, nu dintr-o clasificare a norilor.
- **Nefolosite:** IMGW, ALARO, înălțimea ecoului și VIL din volume. Motivele sunt în [`INVENTAR_DATE.md`](INVENTAR_DATE.md).
- Zilele uscate au zero alarme la ambii algoritmi, deci nu îi deosebesc.

## Fișiere

- Protocolul fixat înainte: [`PREINREGISTRARE.md`](PREINREGISTRARE.md), publicat în `138afd4`.
- Cod: `aduna_*.py`, `trasaturi.py` (referința și trăsăturile), `algoritm.py`, `antreneaza.py`, `evalueaza.py`, `pluviometre.py`; după validare: `diagnostic.py`, `ablatie.py`.
- Rezultate, în `rezultate/`: `rezultate.csv` (matricele de contingență, scorurile, intervalele, categoriile), `pe_zile.csv`, `pluviometre.csv`, `RAPORT.md`.
- Teste: `python prognoza46/test_prognoza46.py`, 11 teste: grile, lipsa care nu devine zero, potrivirea identică cu producția, nimic din viitor în ponderi, pragul.

## Reproducere

|Pas|Flux|Rulare|
|---|---|---|
|Radar, ECMWF|`prognoza46_date.yml`|52156468245 (joburile ICON și ALADIN au fost oprite; reluate mai jos)|
|Satelit|`prognoza46_satelit.yml`|52157266561|
|ICON, ALADIN|`prognoza46_rezerva.yml`|52169731582|
|Trăsături, antrenare, evaluare|`prognoza46_experiment.yml`, cu rulările din `RULARE`|52172090357, cod `d0bdb8d`|
|Ablație|`prognoza46_ablatie.yml`|52178861824 (antrenarea; evaluarea ei a eșuat la citirea unui nume de fișier și a fost înlocuită de `ablatie.py`)|
|Diagnostic|`prognoza46_diagnostic.yml`|52181316776|

Datele brute sunt păstrate ca artefacte 90 de zile. Open-Meteo șterge zilnic rulările mai vechi de 90 de zile, deci după aceea colectarea nu se mai poate repeta. Fluxurile pornesc numai la modificarea fișierelor lor pe această ramură; nu au program orar.
