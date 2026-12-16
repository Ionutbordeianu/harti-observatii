# Verificare experimentală la 2,5–6 ore

În fluxul radar separat, la cadrele de minut 00 și 30, după publicare și dacă procesul radar a consumat sub 180 s până la acea verificare, se compară trei semnale binare de ploaie. Rezultatele rămân în radar_cache/fuziune_v1. Harta publică și avertizările nu folosesc aceste rezultate.

* Referința este acordul a cel puțin trei din cinci scenarii radar. La cel mult 240 minute se folosește evoluția când există, ulterior transportul.
* Candidatul folosește observații EUMETSAT de la −60 și −30 minute pe traiectoria din amonte și profilele NOWCAST PRO la destinație, interpolate la ora de valabilitate. Sunt admise doar produse atmosferice actualizate până la ora cadrului, cu emisiune veche de cel mult trei ore. Datele provin din modele numerice, fără utilizarea precipitațiilor lor prognozate.
* Testul adaptiv alege candidatul numai la mai multe detecții și mai puține alarme false, pe ultimele 24 de ore de emiteri verificate la termen. Sunt necesare șase emiteri, minimum trei cu ploaie și 20 de puncte umede cumulate. Selecția se salvează la emitere, separat pe termen și zonă. Nu se antrenează un model statistic.

Pragurile din fuziune.py sunt ipoteze de test. Răcirea folosește o variație de luminozitate în imaginea infraroșie, iar înălțimea norilor se estimează din clasele de culoare. Semnalele puternice de dezvoltare verticală, umiditate, convergență și instabilitate pot introduce ploaie pe un punct inițial uscat chiar fără voturi radar, dacă există o traiectorie validă. Când nu există câmp de mișcare, experimentul poate verifica prognoze anterioare, dar nu produce o emisiune nouă. Lipsa unui ingredient la un punct păstrează referința. Lipsa unei surse întregi poate exclude o emisiune sau un termen.

Verificarea compară punctele comune cu radarul la cel puțin 0,1 mm/h, la pas spațial de 8 km, în discul de 60 km din jurul Galațiului și separat în restul ferestrei radar. D/F înseamnă detecții și alarme false. Aparițiile, încetările și dublările se referă la schimbări la punct fix. Aceste măsurători includ mișcarea precipitațiilor. Ele nu dovedesc singure formarea fizică a unei celule sau precizia cantității prognozate.

Se curăță prognozele mai vechi de șase ore și scorurile emisiunilor de cel puțin 24 de ore la următoarea rulare eligibilă. Copiile din GitHub Actions și jurnalele au retenție separată. Pentru verificare locală se rulează python -m unittest test_fuziune test_tendinta test_satelit_nori.

## Stratiform și strat rece

Experimentul compară separat propunerea inițială cu o variantă pentru benzi extinse de precipitații. Ambele folosesc aceeași referință radar la 0,1 mm/h. Doar propunerea inițială intră în selectorul adaptiv. Comparația se face după publicare, pe grila de verificare la 8 km.

La două voturi din cinci, cel puțin patru dintre cei opt vecini trebuie să aibă cel puțin două voturi. Se cer umiditate la 850 și 700 hPa, convergență nenegativă, CAPE sub 100 J/kg și două valori IR valide, fără variații mari. În lipsa unei perechi de înălțimi se cer praguri mai stricte de umiditate și luminozitate IR. Înălțimile lipsă rămân necunoscute. Un semnal izolat poate fi retras numai la uscare, divergență, încălzire și coborâre a vârfului noros.

Pragul experimental WBZ de 800 m pentru nivelul de zero al temperaturii de bulb umed permite și nori mai joși în aer umed, cu două măsurători ale înălțimii. Este un indicator de mediu rece. Tipul precipitației la sol și grosimea zăpezii nu se deduc din el.

În jurnal, total, rece și IR sunt grupe suprapuse. Fiecare raportează numărul valid, punctele umede, detecțiile și alarmele false ale propunerii inițiale, apoi ale variantei stratiforme. Acoperirea extinsă măsoară punctele evaluabile, inclusiv cele fără modificări. Rezultatele se păstrează în aceleași fișiere temporare ca experimentul de fuziune.
