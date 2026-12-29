# ARPEGE 0,05°: protocolul validării meteorologice

Scris pe 29.12.2026, înaintea oricărui scor nou. Scorurile din `RAPORT.md`, secțiunea 5, rămân **numai exploratorii** și nu se folosesc la decizie.

1. **Întrebarea.** Înlocuirea sursei ARPEGE din portal (Open-Meteo, `meteofrance_arpege_europe`, 0,1°) cu ARPEGE oficial 0,05° îmbunătățește prognoza la +4, +5, +6 h **de la ora emiterii**?
2. **Părțile comparate:** (A) produsul chiar folosit de portal; (B) 0,1° oficial, din WCS; (C) 0,05° oficial. Decide C față de A. B arată dacă diferența vine din rezoluție sau din prelucrarea Open-Meteo.
3. **Perioada:** cel puțin 30 de zile consecutive cu rulări păstrate de monitor. Se fixează înainte: primele 30 de zile complete de după pornirea colectării continue. Nu se prelungește după vederea scorurilor.
4. **Ora emiterii:** la fiecare 3 ore, 00…21 UTC. Se folosește cea mai nouă rulare al cărei câmp cerut era disponibil la emitere: ora din manifest, nu ora rulării. Pentru produsul A, ora la care Open-Meteo dă rularea. Lipsa orei de apariție exclude cazul la toate părțile.
5. **Aceleași cazuri:** un caz intră numai dacă adevărul, A, B și C există. Excluderile se numără pe motive. Nicio valoare nu se taie la zero și nu se completează: valoarea nevalidă este lipsă.
6. **Verificări la intrare:** parametru, rulare, interval de o oră, unitate, geometrie, lipsuri, limite (`cerut.py`). Cea mai apropiată celulă, aceeași regulă la toate părțile.
7. **Adevărul:** pluviometre orare cu durata cumulului cunoscută și control de calitate; separat, radarul orar.
8. **Praguri:** 0,1; 0,5 (decide); 1; 2,5 mm. **Domenii:** România și 100 km în jurul Galațiului. **Clase la emitere:** cu ecou, fără ecou confirmat, necunoscut.
9. **Măsuri:** lovituri, ratări, alarme false ca număr absolut, POD, FAR, CSI, ETS. Interval de 95 %: reeșantionare pereche pe episoade. Un episod este un șir de zile cu ploaie observată, despărțit de cel puțin o zi uscată; zilele uscate formează blocuri proprii.
10. **Acceptare, la fiecare termen și în ambele domenii:** alarme false ≤ A; CSI și ETS mai mari, cu limita inferioară peste zero; POD nu scade; fără regresie la ≥ 2,5 mm. Un criteriu neîndeplinit sau nemăsurat înseamnă **respins**. Rezoluția nu este argument.

Regulile 4, 5, 9 și 10 sunt în `reguli.py`, cu teste.
