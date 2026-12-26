# Parametrii extinși din WIS2 (experimental)

Nimic din producție nu folosește acest cod. `wis2.py`, `WIS2_MOD: produse`, arhiva și ponderile sunt neschimbate.

`wis2_parametri.py` citește, din aceleași mesaje orare ANM pe care le descarcă deja `wis2.py`, toți parametrii ceruți: temperatura, punctul de rouă, umiditatea, presiunea la stație și la nivelul mării, tendința pe 3 h și variația pe 24 h, vizibilitatea, fenomenul prezent și trecut, nebulozitatea, straturile și baza norilor, zăpada, starea solului, radiația, durata de strălucire, vântul, rafalele și precipitațiile pe 1, 3, 6, 12 și 24 h.

## Reguli stabilite

|Situație|Tratare|
|---|---|
|Cod 508|„fără fenomen semnificativ”: s-a observat, nu e nimic de raportat|
|Cod 509|„neobservat”: **nu** înseamnă vreme fără fenomen|
|Cod 510, 511|lipsă|
|Ploaie −0,1|urme, sub 0,1 mm: cantitate 0, marcată separat|
|Zăpadă −0,01 / −0,02 m|sub 0,5 cm / strat discontinuu; niciodată grosime sau „fără zăpadă”|
|Nebulozitate 113|cer invizibil; nu este 113 %|
|Interval absent|ploaia, rafala, radiația și soarele nu se folosesc|
|Mesaj corectat|ultima versiune înlocuiește întreg mesajul, inclusiv cu lipsuri|
|Valoare imposibilă|respinsă și numărată|

Codurile vin din tabelele OMM, prin definițiile ecCodes (ECMWF).

## Verificare

`verifica_parametri.py` decodează fiecare mesaj de două ori: cu acest cod și cu ecCodes, prin interpretare scrisă separat. Compară apoi cu buletinul ANM și cu sumele de precipitații raportate. Rezultatele sunt în jurnalul fluxului „Parametrii WIS2, verificare independentă”. Acoperirea pe fiecare stație: [ACOPERIRE_WIS2.md](ACOPERIRE_WIS2.md).

## De reținut la integrare

- `parametri(b)` se cheamă pe mesajul deja descărcat, deci fără cereri suplimentare.
- Presiunea din buletinul ANM este presiunea **la stație**. Nu se afișează ca presiune la nivelul mării.
- Presiunea la nivelul mării lipsește la o parte din stații. Nu se completează prin calcul fără o decizie separată.
- Sumele pe 3–24 h se pot calcula în orice oră cu `suma()`, numai dacă există toate valorile orare. Rotunjirile dau diferențe de până la 0,2 mm față de suma raportată.
