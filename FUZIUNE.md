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

## Precipitații slabe și tipul la sol, în test

La +150…+360 minute, din 30 în 30 de minute, comparăm cu testul stratiform pe aceeași grilă de verificare de 8 km. Candidatul extinde benzile umede cu două scenarii radar și cel puțin doi vecini favorabili, cu sprijin satelitar și atmosferic. Fără înălțimea norilor cerem trei vecini și praguri mai stricte de umiditate și infraroșu. Retrage unele semnale izolate în aer uscat cu încălzirea vârfului noros. Aceste praguri sunt experimentale. Nu estimăm o intensitate nouă.

Pentru fiecare membru atmosferic folosim temperatura la 2 m, temperatura de termometru umed la sol și profilul umed până la 3 km deasupra terenului. Integrăm separat aria pozitivă și aria negativă de sub primul strat cald (°C m). Golurile verticale peste 400 m invalidează profilul. Interpolăm parametrii între termenele modelului înainte de clasificare. Cerem majoritate strictă și acord între orele adiacente pentru jumătățile de oră. Ploaia care îngheață necesită minimum două voturi, inclusiv din cicluri ale aceluiași model. Nu reprezintă o confirmare a poleiului. Profilurile ambigue, inclusiv cele cu posibilă reînghețare în cădere, rămân neclasificate.

Fișierul faza.npz din inst_pagina este folosit doar dacă marcajul updated coincide cu indexul atmosferic. Memoria veche se reînnoiește natural, fără redescărcări forțate. Lipsa voturilor produce tip necunoscut. În fuziune_v1, w<minute> conține semnalul binar și tipul condiționat de prezența precipitațiilor. Codurile 0…4 înseamnă nedeterminat, ploaie, lapoviță, ninsoare, posibilă ploaie care îngheață.

În istoricul de 24 h adăugăm numărul observațiilor slabe [0,1 până la sub 1 mm/h], detecțiile anterioare și noi, apoi alarmele false anterioare și noi sub 0,1 mm/h. Observațiile mai intense nu sunt alarme false. Dacă este disponibilă, urmează matricea 4 × 5 pe cazurile cu precipitații observate și semnal nou pozitiv. Liniile sunt clasele radar estimate 1…4, coloanele sunt clasele prognozate 0…4. Acordul cu radarul nu măsoară independent tipul la sol. Sunt necesare observații de stație și episoade distincte înainte de utilizarea publică. Nu schimbăm selectorul adaptiv, hărțile sau avertizările.

## Verificare la stații după publicare

Comparăm prognozele salvate la +150…+360 minute cu rapoarte valabile la ora întreagă UTC. Folosim punctul cel mai apropiat de pe grila de test la 8 km. Regiunea depinde de coordonatele stației față de centrul Galați, cu raza de 60 km. În radar_cache/fuziune_v1/statii.json păstrăm termenele viitoare și ultimele 24 de ore de valabilitate. O raportare întârziată recalculează aceeași cheie (oră, anticipație, zonă).

* Fenomenul observat provine din [ANM](https://www.meteoromania.ro/wp-json/meteoapi/v2/starea-vremii), cel mult o cerere pe rulare eligibilă. Ora stației trebuie să coincidă cu ora buletinului. Potrivim numele și poziția în limita a 5 km sau poziția unică la sub 100 m. Matricea are liniile ploaie, lapoviță, ninsoare, ploaie care îngheață, burniță și burniță cu polei. Coloanele sunt semnal absent, tip incert și clasele prognozate 1…4. Codurile necunoscute, ceața și transportul de zăpadă nu decid dacă a precipitat. Rândurile nule sunt omise din jurnal.
* Cantitatea pe ora încheiată provine din arhiva orară a stațiilor (include ore reconstituite din acumulări la 3 ore). Comparăm cu existența semnalului la cel puțin unul dintre cele trei momente de la începutul, mijlocul și sfârșitul orei. Sunt obligatorii toate trei, deci prima comparație orară e la +210 minute. Este o aproximare a prezenței, nu o prognoză de acumulare. În jurnal, vectorul orar conține perechi valide, cazuri slabe [0,1 până la sub 1 mm], detecții stratiforme și noi, cazuri sub 0,1 mm, apoi alarme false stratiforme și noi. Un total nul nu dovedește evaporarea în cădere.
* Nu adunăm rezultatele repetate din jurnale. Se folosește ultima versiune a fiecărei chei. Nu ajustăm automat pragurile și nu schimbăm prognoza afișată.

## Formare locală fără ecou inițial

Experimentul de la +150…+360 minute cere o rată radar inițială exact zero la punctul evaluat, zero voturi de transport și absența semnalului din testul precedent. Un pixel lipsă sau o traiectorie invalidă nu înseamnă zero. Grila de verificare are pasul de 8 km. O apariție la un punct nu dovedește mecanismul fizic de formare.

Se compară imaginile EUMETSAT de la −60 și −30 minute la coordonate fixe, fără extrapolarea vectorului radar. Umiditatea la 850 și 700 hPa și convergența trebuie să fie favorabile atât la termen cât și în prognoza pentru ora anterioară, din aceeași emisiune atmosferică. Sunt necesari cel puțin doi membri în ansamblu, posibil cicluri ale aceluiași model. Nu completăm nivelurile atmosferice lipsă sub relief. Analizăm separat norii stratiformi, dezvoltarea convectivă și cazul fără pereche de înălțimi, cu suport obligatoriu din vecinătate.

În instantanee, i<minute> conține 0 pentru puncte excluse, 1 pentru puncte candidate fără semnal nou, 2 pentru stratiform, 3 pentru convectiv, 4 pentru confirmare doar în infraroșu și câmpurile atmosferice. În istoricul radar se adaugă patru grupuri de câte patru valori (total, precipitații ≥0,1 mm/h, slabe, uscat). Primul grup descrie toate punctele candidate, următoarele trei descriu semnalele adăugate pe ramuri. Nu însumăm observațiile slabe cu totalul umed.

Dacă nu există traiectorii pentru întregul cadru, se încearcă încărcarea imaginilor prin aceeași sursă EUMETSAT, inclusiv descărcarea cadrelor lipsă. Rezultatul independent are chei distincte, fără comparație cu transportul sau cu stațiile și fără efect asupra selectorului automat.

La stații, în câmpul onset, pentru exterior și Galați, salvăm perechi orare eligibile fără semnal anterior, ore umede, detecții adăugate, dintre ele slabe, alarme false adăugate, fenomene la ora exactă în puncte eligibile și fenomene detectate. Cifrele sunt suplimentare, fără schimbări în clasificarea tipului la sol. Testul nu generează alerte sau produse publice.

Pragurile stratiforme de 97% și 90% au fost selectate exploratoriu pe emisiunea din 16 decembrie 2026 06:30 UTC, termenele +150, +180 și +210. Aceste trei comparații nu reprezintă validare independentă. Se cer episoade noi, mai ales pentru 4–6 ore.
