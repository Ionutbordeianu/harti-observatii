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
