# Galați · radar local și tendința precipitațiilor

Pagina nowcast_galati.html folosește un singur cadru de referință pentru grilele radar. Secțiunea rutieră se actualizează separat. Un termen la fiecare cinci minute descrie grila temporală a prognozei. Ora observației depinde de sursa ANM și de momentul publicării. La peste 25 de minute pagina marchează cadrul ca neactualizat.

## 0–120 minute

Grilă nominală de 1 km, cu centrul la 45,4353 N și 28,0080 E. Din pătratul de 121 × 121 puncte se păstrează discul de 60 km în coordonatele grilei (11 289 celule). Sunt folosite observația și cel mult 24 de prognoze succesive ale motorului lagrangian, fără completarea termenelor lipsă. Filtrul național existent poate scurta intervalul. Termenele intermediare de cinci minute folosesc pașii calculați de motor. Filtrul evaluează treptele de zece minute.

## Peste două ore și până la șase ore

Sunt opt termene experimentale între +150 și +360 minute la intervale de 30 de minute, pentru Galați și fereastra radar națională. Condiția inițială este ca filtrul radar să accepte +120 minute. Modelul integrează înapoi traiectoriile pe grila extinsă cu pas de cinci minute. Se interpolează deplasarea de la o grilă de calcul de 4 km. Intensitatea inițială se filtrează într-o vecinătate de 3 × 3 celule. Cinci scenarii folosesc deplasarea centrală, două variații de viteză (±15%) și două de direcție (aproximativ ±10°). Valorile sunt ipoteze de lucru.

Harta numără scenariile cu cel puțin 0,1 mm/h. Un punct fără acoperire în oricare dintre scenarii este marcat fără date. Acordul nu este o probabilitate calibrată. Nucleele care se formează după emitere pot lipsi. Nu se introduc câmpuri de precipitații prognozate numeric în acest calcul. Analiza radar de plecare poate utiliza nivelul de îngheț din ICON, corecția evaporării și pluviometre. Produsul hibrid din merge.html rămâne separat.

## Verificare continuă

La :00 și :30 UTC se păstrează numai câte un punct la 8 km pentru verificare, timp de 24 h de la ora cadrului. Fișierele expirate se curăță la următoarea rulare a modulului. Se compară cu radarul la termenul exact, pe aceleași puncte. Scorurile se calculează separat pe fereastra națională și pe disc. Fereastra națională include și zone de peste graniță.

- Sunt ascunse termenele cu acoperire sub 75% local sau sub 50% pe fereastra extinsă.
- Cu mai puțin de șase verificări informative, interfața indică lipsa verificărilor suficiente. După șase verificări, eroarea pătratică medie a fracției de scenarii trebuie să fie sub cea a persistenței și a ipotezei de vreme uscată.
- La cel puțin 20 de puncte umede cumulate, minimum 25% trebuie detectate de trei sau mai multe scenarii. Acesta este un prag experimental de excludere, nu o garanție de fiabilitate. Dacă nu există suficiente puncte umede se păstrează marcajul de test.

## Test retrospectiv înainte de filtrare

51 de emisiuni din arhiva din 10–14 decembrie 2026 cu date disponibile la termene comune și fără nivel de îngheț ICON în cadrele folosite. Pragul este de 0,1 mm/h la momentul verificării. Referința este radarul ulterior. Pentru rezultatele naționale am eșantionat pozițiile celor 160 de stații. În discul local am folosit toate celulele. Punctele apropiate nu sunt evenimente independente.

|Zonă|Termen|Puncte valide|Detectare la cel puțin 3/5|Proporția alarmelor false|Eroare pătratică scenarii|Eroare pătratică persistență|
|---|---:|---:|---:|---:|---:|---:|
|Galați|3 h|575 739|12,8%|65,7%|0,1054|0,1567|
|Galați|6 h|575 739|8,7%|27,2%|0,1597|0,2504|
|România|3 h|8 120|49,7%|55,3%|0,1483|0,1868|
|România|6 h|7 046|46,4%|66,5%|0,1758|0,2065|

La Galați eroarea a scăzut față de persistență, dar majoritatea scenariilor a ratat multe zone cu ploaie. Nu folosiți tendința drept avertizare. Pragurile au fost stabilite după această analiză și trebuie testate pe alte episoade. Nu există validare pe furtuni de vară.

## Extindere · evoluția precipitațiilor pe traseu

Se calculează în paralel un al doilea set de cinci scenarii. Pentru această variantă se folosesc cel puțin două compozite radar anterioare dintre cele de la −10, −30 și −60 de minute. Dacă lipsesc, rămâne transportul simplu. Schimbările temporale sunt estimate pe compozite comparabile, înainte de ajustarea cu stațiile. Câmpul de mișcare de la emitere aproximează traseul anterior al ecourilor. Astfel, un nucleu care se deplasează nu este interpretat automat drept apariția unei ploi la o poziție fixă.

- Dezvoltarea și diminuarea ecourilor sunt măsurate în vecinătăți de 17, 51 și 101 km. Semnalul este limitat pentru a nu multiplica tendința observată pe termen scurt timp de șase ore.
- Contează intensitatea la origine, aria de precipitații din jur, vecinătatea destinației și trei puncte de pe coridorul dintre origine și destinație. Pentru celulele deja umede cerem un semnal mai puternic de continuare. Coeficienții sunt experimentali.
- O intensificare observată poate ridica peste prag un ecou inițial slab. Într-un câmp complet uscat nu se inventează precipitații. Acest mecanism nu poate anticipa în mod fiabil inițierea convecției fără precursori radar.
- Rezultatul este un vot la pragul 0,1 mm/h. Nu se estimează cantitatea viitoare și nu se clasifică explicit dublarea intensității. Datele lipsă rămân lipsă. La discontinuități de-a lungul coridorului se folosește votul original.
- La 00 și 30 de minute se păstrează ambele prognoze eșantionate la 8 km pentru comparații pereche, cu expirare la 24 de ore. Nu există dependențe software suplimentare, servicii plătite sau arhive pe calculatorul utilizatorului.

### Rezultate înainte de filtrele de afișare

Reconstituire la 13 decembrie 2026 00 UTC – 14 decembrie 05 UTC, cu 390 de combinații de oră de emitere și termen. Cele opt termene merg de la +150 până la +360 min. S-au folosit pozițiile a 160 de stații și, separat, 709 puncte la 4 km în discul Galați. Referința este intensitatea radar la termen, nu cantitatea măsurată de pluviometru. Aceleași puncte valide intră în ambele variante. Pentru un semnal pozitiv cerem minimum trei din cinci scenarii.

|Zonă|Interval|Puncte cu ploaie|Detecții transport → evoluție|False transport → evoluție|
|---|---|---:|---:|---:|
|Galați|+150…240 min|10 130|1 344 → 1 685|2 926 → 1 914|
|Galați|+270…360 min|10 267|661 → 477|9 505 → 5 216|
|Rețea națională|+150…240 min|3 697|959 → 1 033|2 370 → 2 263|
|Rețea națională|+270…360 min|2 413|487 → 481|2 071 → 1 825|

Pe toate termenele, la Galați, semnalele corecte pe puncte inițial uscate au crescut de la 2 005 la 2 162 din 20 180. La încetarea ploii au rămas 654 de alarme eronate în loc de 1 763 din 12 884. În cele 42 de puncte unde intensitatea deja pozitivă a fost cel puțin dublă la verificare, niciuna dintre variante nu a dat semnal majoritar. Pe rețeaua națională, din 408 astfel de puncte, semnalul de ploaie a fost prezent în 188 față de 180 inițial. O trecere de la uscat la umed poate indica și deplasarea unui ecou existent.

Aceste valori sunt exploratorii. Aceleași zile de iarnă au fost consultate la reglarea pragurilor. Punctele apropiate și termenele succesive nu sunt evenimente independente. Pe întreaga arhivă de 630 de cadre, schimbarea are și dezavantaje. În discul local, la punctele inițial uscate urmate de ploaie, semnalele corecte pe toate termenele scad de la 11 107 la 10 518. Pe rețeaua națională, la încetarea ploii, alarmele rămase cresc de la 2 924 la 3 107. Sunt necesare episoade noi, inclusiv convective.

Pentru reproducere folosiți aceleași fișiere ca în [validarea la stații](VALIDARE_PLOAIE.md). Orele sunt UTC.

```bash
python replay_evolutie.py bank stations.js 202612130000 202612140500
python -m unittest -v test_evolutie test_tendinta
```

Zona 0 reprezintă pozițiile stațiilor, zona 1 discul Galați. Termenul 0 din CSV reprezintă totalul peste toate termenele. Scriptul compară metodele înainte de suspendarea unor termene pentru scoruri slabe sau acoperire insuficientă. Nu simulează întârzierile de publicare sau toate corecțiile operative.

### Alegerea metodei

Tabelul de mai sus arată varianta experimentală aplicată la toate termenele, inclusiv în testul paralel. Pentru afișare folosim evoluția la +150, +180, +210 și +240 minute, dacă istoricul o permite. La +270…360 minute verificăm ambele metode, dar păstrăm transportul simplu. Se aplică separat în fiecare zonă filtrele de acoperire și de performanță pentru metoda utilizată. Alegerea după interval se regăsește în rândurile „interval” din CSV. Coloana suspendari_scor numără cazurile oprite de testul de performanță și este un diagnostic separat de comparația brută.

Pe intervalul din 13–14 decembrie, înainte de filtrele de afișare, această combinație dă în total 2 346 detecții și 11 419 alarme false în discul local față de 2 005 și 12 431 prin transport. La pozițiile stațiilor dă 1 520 și 4 334 față de 1 446 și 4 441. La încetarea ploii persistă la nivel național 683 de semnale greșite față de 670 anterior, chiar dacă totalul alarmelor false scade. În discul local rămân 1 454 față de 1 763. În afara intervalului de test câștigurile nu sunt demonstrate.

O selecție automată după performanța ultimelor 24 de ore a fost testată și eliminată. Pe același eșantion aceasta a produs 4 472 alarme false pe rețeaua națională și doar 1 990 de detecții în discul local. Jurnalul operativ păstrează comparațiile pentru a putea evalua episoade noi. Ferestrele succesive se suprapun.

## Experiment satelitar la 4–6 ore

Sursa este [EUMETSAT EUMETView](https://view.eumetsat.int/), prin [WMS public](https://view.eumetsat.int/geoserver/ows?service=WMS&version=1.3.0&request=GetCapabilities). Folosim canalul infraroșu MTG FCI 10,5 µm (mtg_fd:ir105_hrfi) și produsul MSG pentru înălțimea vârfului norilor (msg_fes:cth). Nu cerem o cheie API și nu adăugăm un serviciu plătit. Imaginile sunt folosite intern. Pagina publică și pragurile ei rămân neschimbate.

La minutele 00 și 30, dacă există traiectorii radar, comparăm imaginile de acum 30 și 60 de minute în UTC. Decalajul lasă timp pentru publicare. Ignorăm substituțiile de oră semnalate de server, transparența și culorile nerecunoscute. Un eșec al experimentului nu oprește radarul. În radar_cache/nori_v1 păstrăm imaginile pentru două ore, perechile de predicții până la șase ore și scorurile timp de 24 de ore de la emitere. Curățarea are loc la rulările eligibile. Este suficient fluxul existent din GitHub Actions.

Urmărim sursa ecoului cu viteza medie a traiectoriei radar. O vecinătate de 5 × 5 pixeli WMS limitează fluctuațiile. La două voturi pentru ploaie din cinci, un vârf de cel puțin 6 km care urcă cu cel puțin 1 km și se răcește poate adăuga un vot. Cerem un nivel de gri de minimum 120 și o creștere cu minimum 10 unități. La trei voturi, un vârf sub 6 km care coboară cu cel puțin 1 km și se încălzește poate retrage un vot dacă nivelul scade cu cel puțin 10 unități și ajunge sub 120. Aceste praguri sunt ipoteze. Valorile vin din legenda și stilul WMS. Nu măsurăm direct viteza ascensională, grosimea norului sau temperatura exactă. Deplasarea norilor înalți poate fi diferită de cea a ecourilor radar. O celulă izolată fără suport radar nu poate declanșa ploaie prin această regulă.

Jurnalul compară la pas spațial de 8 km metoda utilizată înainte de filtrele de afișare și varianta cu satelit. Lipsa locală a semnalului păstrează decizia radar. La lipsa unei imagini întregi nu se emite perechea. Pentru reevaluare separată, directorul sat_test păstrează imaginile descărcate pentru perioada cerută, fără curățarea automată din fluxul operațional.

```sh
python replay_satelit.py bank stations.js sat_test 202612130000 202612140500
python -m unittest -v test_satelit_nori
```

Reevaluarea folosește pozițiile a 160 de stații (zona 0) și 709 puncte la pas de 4 km în discul Galați (zona 1). Referința este observația radar la termen, cu prag de 0,1 mm/h. Fiecare pereche punct–termen cu date valide intră în comparație, inclusiv revenirea la radar. Emiterile se suprapun. Nu simulăm disponibilitatea efectivă la momentul publicării, toate corecțiile operative sau suspendarea termenelor.

### Rezultate din 13 decembrie 2026, ora 00 UTC, până la 14 decembrie, ora 05 UTC

49 de emiteri, 237 de perechi emitere–termen. Fiecare coloană de rezultate arată detecții / alarme false. Observațiile sunt puncte radar corelate spațial și temporal, nu evenimente independente sau notificări.

| Termen | Radar la pozițiile stațiilor | Cu satelit la pozițiile stațiilor | Galați radar | Galați cu satelit |
|---|---:|---:|---:|---:|
| 4 h | 194 / 530 | 194 / 534 | 159 / 400 | 159 / 400 |
| 4 h 30 | 152 / 548 | 154 / 550 | 124 / 1460 | 128 / 1455 |
| 5 h | 133 / 526 | 133 / 523 | 169 / 2155 | 163 / 2147 |
| 5 h 30 | 103 / 511 | 103 / 505 | 194 / 2854 | 194 / 2835 |
| 6 h | 99 / 486 | 100 / 485 | 174 / 3036 | 173 / 3017 |
| Total | 681 / 2601 | 684 / 2597 | 820 / 9905 | 817 / 9854 |

Dintre 31 289 comparații la pozițiile stațiilor, 3 254 aveau precipitații observate și 21 826 aveau semnal satelitar complet. La Galați au fost 168 017 comparații, 12 833 cu precipitații și 133 973 cu semnal complet. În testul suplimentar din 12 decembrie ora 12 UTC – 13 decembrie ora 05 UTC, cu 27 de emiteri, local nu s-a observat ploaie și au rămas 536 de alarme false în ambele variante. La stații numărul detecțiilor a scăzut de la 17 la 16 și al alarmelor false de la 328 la 326. Cele două intervale se suprapun parțial.

Nu activăm corecția în harta publică. La Galați rata de detecție rămâne mică și scade la 5 ore. Un singur episod cu ploaie locală nu justifică alegerea unor termene după rezultat. Sunt necesare verificări independente pe mai multe episoade, inclusiv convecție și ploi stratiforme.
