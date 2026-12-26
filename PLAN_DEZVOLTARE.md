# Meteo România · NOWCAST PRO: analiză tehnică și plan de dezvoltare

26.12.2026. Analiză independentă, făcută prin descărcări reale. Producția, ponderile și `main` nu au fost modificate.

**Limită importantă:** fișierul cu cele 253 de poziții nu a ajuns la mine. Concluziile de mai jos sunt independente de el, iar pozițiile din inventar nu au fost verificate una câte una. Secțiunea 8 arată afirmațiile pe care le-aș contesta dacă apar în el.

Notare: **[D]** demonstrat prin măsurare sau cod; **[I]** ipoteză, trebuie testată.

## 1. Concluzii

1. **[D] WIS2 acoperă aproape toate observațiile cerute, gratuit:** 160 de stații, în fiecare oră, disponibile la circa 11 minute după ora observației. O mare parte vine în mesajele pe care le descărcăm deja.
2. **[D] ANM publică gratuit poligoane nowcasting.** Portalul nu le are. La momentul testului, MeteoAlarm avea 0 mesaje pentru România, în timp ce ANM avea 4 atenționări nowcasting active.
3. **[D] ALARO-4: câmpurile lipsesc la sursă.** ANM a redus fișierele de la 78 la 26 de mesaje, iar rulările din 24, 25 și 26.12 sunt complet goale.
4. **[D] Radarul poate fi publicat cu cel mult 1–2 minute mai devreme.** Aproape jumătate din întârziere este la ANM.
5. **[D] Grindina și vijelia nu se pot calibra acum:** nu există evenimente. ANM ține volumele radar numai 71 de ore, deci fiecare episod nearhivat se pierde.
6. **[D] Satelitul, așa cum l-am testat, nu a îmbunătățit prognoza la 4–6 h.** O detecție mai bună la acest termen rămâne un obiectiv, nu un rezultat.

## 2. Finalizarea stabilizării

| Subiect | Stare |
|---|---|
| PR #36 | Integrat. Bilanțul pe 24 h se face pe 27.12, la 19:50. Referința este 13 erori din 292 de rulări. |
| PR #38 | Draft, commit `861ce1a`. 216 teste trecute, proba 51997868408 trecută. Decizia vine după bilanțul PR #36. |
| EUMETNET | Tot nefuncțional. Cererile pentru stații din România, Germania, Olanda, Spania și Austria răspund 404, pe ambele adrese. Nu este o problemă doar românească. |

### Întârzierea radarului

Măsurată pe 72 de rulări reușite, 26.12, 14:27–20:22 UTC.

| Etapă | Mediană | Observație |
|---|---:|---|
| Observație → pornirea rulării | 7,1 min | include așteptarea fișierelor ANM |
| Așteptarea mașinii | 0,1 min | |
| Calcul și publicare | 3,3 min | maxim 5,7 |
| Afișare prin GitHub Pages | 1,6 min | maxim 4,3 |
| **Observație → vizibil** | **12,2 min** | 90% sub 13,3; maxim 16,8 |

Primul fișier al unui moment nou apare la ANM după 4,4–6,6 min, mediana 4,8 (22 de apariții, numai trei momente radar). Ultimele fișiere sunt scrise la circa 6 min. Pornirea mai devreme ar câștiga cel mult un minut, cu riscul unor volume incomplete. **Recomand să nu schimbăm programul acum.**

### ALARO-4 și cele 48 de câmpuri

Am comparat mesajele GRIB din rulările 09.12 și 23.12, același termen (+6 h).

| | 09.12 | 23.12 |
|---|---:|---:|
| Mărime | 23,4 MB | 7,7 MB |
| Mesaje | 78 | 26 |
| Niveluri de presiune | 12 | 4 (500, 700, 850, 1000) |

Lipsesc la sursă 52 de câmpuri:

- 40: geopotențial, u, v, temperatură și umiditate la 200, 300, 400, 600, 900, 925, 950 și 975 hPa;
- 8: nebulozitatea totală, joasă, medie și înaltă, ploaia convectivă (`crain`), `mocon`, `ug` și `vg`;
- 4: presiunea la nivelul mării și la sol, zăpada pe scară mare și altitudinea. Pagina le reconstituie, de aceea marchează 48, nu 52.

Schimbarea apare la rularea din 10.12. Codul marchează corect lipsurile și nu le tratează ca zero. **Nu există nimic de reparat la noi.** Cele trei rulări goale au câte 79 de fișiere de 0 octeți, scrise în jurul orei 12:00. Merită un mesaj către ANM, trimis de tine.

## 3. Observații: comparația surselor

Descărcări din 26.12, pe 24 h.

| | WIS2 (ANM prin OMM) | Buletin ANM | DWD | EUMETNET |
|---|---|---|---|---|
| Stații românești | **160** | 162 | 6 | 0 în prezent |
| Frecvență | orar | orar | la 3 ore | orar, când merge |
| Mesaje găsite | 4 000 | 162 pe oră | 14 | 0 |
| Întârziere | 10,9 min; 90% sub 11,4 | nemăsurată | circa 7 min; maxim 442 | nemăsurabilă acum |
| Istoric | 24–48 h | doar ora curentă | 24 h | 24 h |

La DWD am numărat mesajele BUFR. Există și rapoarte text (192 de rânduri românești), fără numărare de stații distincte. DWD nu poate înlocui WIS2.

### Parametrii ceruți, în WIS2

| Parametru | Stații | Din mesaje | Orele |
|---|---:|---:|---|
| Umiditate relativă, punct de rouă | 159 | 99% | toate |
| Presiune la stație, tendință 3 h, variație 24 h | 159 | 99% | toate |
| Rafală pe 10 min și pe 1 h | 159 | 99% | toate |
| Vizibilitate | 156 | 97% | toate |
| Precipitații 1 h | 158 | 97% | toate |
| Fenomen prezent | 160 | 100% | toate; multe coduri înseamnă „nimic semnificativ” |
| Strat de zăpadă | 149 | 74% | toate |
| Presiune la nivelul mării | **116** | 72% | toate |
| Nebulozitate | **118** | 51% | toate |
| Precipitații 3 h | 158 | 32% | la 3 ore |
| Precipitații 6 h | 158 | 16% | 00, 06, 12, 18 |
| Precipitații 12 h | 158 | 8% | 06, 18 |
| Precipitații 24 h | 159 | 4% | 06 |

Precizări:

- **[D] Presiunea din buletinul ANM pare să fie presiunea la stație, fără să fie etichetată.** La Galați, 20 UTC: buletin 1016,4; WIS2 la stație 1016,4; WIS2 la nivelul mării 1025,3 hPa. Verificat la o singură stație. Afișarea ei drept presiune la nivelul mării ar fi o eroare de circa 9 hPa.
- Lipsa presiunii la nivelul mării este probabil firească la stațiile de munte **[I]**. Nu recomand completarea ei prin calcul la altitudini mari.
- Sumele la 3, 6, 12 și 24 h se pot calcula în fiecare oră din valorile orare. Condiția este ca toate orele să existe. Se verifică cu sumele raportate.
- Sursa trebuie păstrată la fiecare valoare. WIS2 rămâne în afara evaluării oficiale și a ponderilor.

## 4. Nowcasting 0–8 h

Scoruri publicate, 30 de zile, precipitații orare față de stații:

| Produs | Termen | POD ≥0,1 | FAR | CSI | CSI ≥1 mm |
|---|---|---:|---:|---:|---:|
| NOWCAST PRO | 0–2 h | 0,41 | 0,34 | 0,34 | 0,21 |
| NOWCAST PRO | 2–6 h | 0,41 | 0,47 | 0,30 | 0,15 |
| ALADIN | 1–6 h | 0,75 | 0,55 | 0,39 | 0,32 |
| ICON | 1–6 h | 0,70 | 0,55 | 0,38 | 0,34 |

**Atenție: rândurile nu au aceleași ore și perechi**, deci nu dovedesc că modelele sunt mai bune. Arată unde trebuie făcută prima comparație pereche: la 2–6 h și mai ales la ≥1 mm.

| Cerință | Ce există deja | Ce lipsește | Verdict |
|---|---|---|---|
| Precipitații înainte de ecou | test nepublic `formare.py` | validare pe episoade noi | fezabil ca semnal probabilistic **[I]** |
| Temperatura și înălțimea norilor | imagini EUMETSAT în teste | valori fizice: public primim doar culori sau nuanțe de gri | tendințe acum; valori exacte cu cont gratuit Data Store |
| Intensificare, disipare | `evolutie.py`, celule cu istoric dBZ | istoric VIL, vârf, POH pe celulă; faza RDT | **cel mai bun raport câștig/efort** |
| VIL | hartă și valoare curentă pe celulă | numai evoluția în timp | datele sunt deja calculate |
| Activitate electrică | strat LI afișat | legarea fulgerelor de celule | fezabil; numărul exact de fulgere cere cont gratuit |
| Ploi slabe, stratiforme | test `stratiform.py` | dovadă la stații | continuă testul |
| Ploaie, lapoviță, ninsoare, înghețată | `faza.py`, produsul de riscuri | verificare la stații | fezabil acum cu fenomenul din WIS2 |
| 4–6 h fără alarme în plus | cinci scenarii și modele | câștig demonstrat | nedemonstrat |

**[D] Satelitul la 4–6 h**, 13–14.12, la pozițiile stațiilor: 681 de detecții și 2 601 alarme false fără satelit, 684 și 2 597 cu satelit. Practic, nicio diferență. Este un singur episod de iarnă.

**[D] RDT (furtuni în dezvoltare, EUMETSAT) este descărcabil ca date, fără cont.** Fiecare poligon are faza (creștere, maturitate, disipare), răcirea, presiunea la vârf, deplasarea și durata. Arhiva conține peste România mii de poligoane din vara 2026 (de exemplu 3 746 între 1 și 14 iulie). Noi îl afișăm doar ca imagine. Întârziere observată: 26–41 min, deci ajută la 1–3 h, nu la primele minute.

## 5. Avertizări ANM nowcasting

- **[D]** Lista text conține toate atenționările active: `avertizari-nowcasting-xml.php`.
- **[D]** Poligonul exact: `avertizari-nowcasting-xml-gis.php`, format MULTIPOLYGON, coordonate Web Mercator (EPSG:3857).
- **[D] Fișierul cu poligon conține numai ultima atenționare**, nu toate. La test: 1 poligon față de 4–6 în listă. Trebuie citit la fiecare ciclu și păstrat până la expirare. Două atenționări emise în același interval de 5 min pot pierde un poligon; atunci afișăm doar textul.
- **[D] Sursa are și erori.** Am primit sfârșitul „2026-12-27T50:00”. O oră invalidă trebuie respinsă, nu ghicită.
- Fișierul conține numele meteorologilor. Nu le stocăm și nu le afișăm.
- `robots.txt` permite accesul. **Condițiile de reutilizare nu le-am verificat**; trebuie clarificate înainte de publicare.

Evaluarea retrospectivă: pentru fiecare poligon se compară cu radarul, rafalele, fenomenele și vizibilitatea din interval. Rezultat: confirmat, neconfirmat sau **fără date suficiente**. Lipsa unei stații în poligon nu înseamnă alarmă falsă.

## 6. Validarea algoritmilor

| | Furtună | Grindină ≥2 cm | Vijelie ≥90 km/h |
|---|---|---|---|
| Calibrare | activă | inactivă | inactivă |
| Evenimente acumulate | 274, în 6 zile | 0 | nu se verifică |
| Prag din cod | atins | 3 zile și 50 cazuri | nu există cod |
| Adevăr folosit | radar ≥46 dBZ | radar ≥55 dBZ, aproximare | propus: rafala 1 h WIS2 |

**[D] Nici furtuna nu este rezolvată.** Brier Skill Score față de climatologie: 0,043 la +1 h, 0,011 la +6 h, **−0,009 la +12 h**. Când prognoza medie era 44%, evenimentul s-a produs în 23% din cazuri; la 54%, în 28%. Probabilitățile mari sunt supraestimate. Sunt date de iarnă.

**[D] Vijelie:** în 7 224 de ore-stație WIS2, rafala a atins 20 m/s de 5 ori și 25 m/s niciodată. Nu a apărut niciun cod de grindină sau oraj.

Consecințe:

1. Probabilitățile de grindină și vijelie rămân marcate „necalibrat”.
2. Arhivarea episoadelor trebuie să pornească înainte de primăvară.
3. Stațiile sunt rare. O vijelie care nu lovește o stație nu este „neprodusă”.

### Protocol obligatoriu de acceptare

- Versiunea nouă rulează în paralel, nepublic, pe exact aceleași ore, puncte și episoade ca versiunea actuală.
- Reglarea și verificarea folosesc episoade diferite.
- Da/nu: POD, FAR, CSI, BIAS de frecvență, la 0,1, 1 și 5 mm. Cantități: MAE și BIAS. Probabilități: Brier Score, BSS și fiabilitate.
- Incertitudinea se calculează pe episoade, nu pe pixeli.
- Propunere de prag: minimum 10 episoade, CSI mai mare cu intervalul de încredere peste zero și FAR nu mai mare decât acum.

## 7. Propuneri și ordine

### Tabel general

| # | Propunere | Cost de procesare și stocare (estimat) | Impact asupra preciziei |
|---|---|---|---|
| 1 | Arhivă de episoade | 2–10 MB/zi; compozit brut 43 MB/zi | indirect, condiție pentru tot restul |
| 2 | Observații extinse | sub 2 MB/zi brut, câteva secunde | zero direct; verificare mai bună |
| 3 | Poligoane ANM | sub 1 MB/zi, 2 cereri pe ciclu | zero asupra prognozei; informație oficială |
| 4 | Tipul precipitației, verificat | neglijabil | mediu iarna **[I]** |
| 5 | Evoluția celulelor + RDT | sub 5 MB/zi, sub 10 s | mediu la 0–2 h **[I]** |
| 6 | Comparație pereche la 2–6 h | rulare separată, câteva minute | potențial cel mai mare la ≥1 mm **[I]** |
| 7 | Vijelie și grindină | mic | necunoscut până la sezonul convectiv |
| 8 | Interfața NOWCAST PRO | doar în pagină | zero asupra preciziei; decizie mai rapidă |

Volumele radar brute au **6,5 GB/zi** și nu pot fi arhivate în GitHub. Ramura publicată are deja 404 MB, față de limita recomandată de 1 GB la GitHub Pages. Arhiva trebuie să conțină doar extrase și să stea separat de pagini.

### Detalii

**1. Arhivă de episoade.** *Există:* arhiva orară de stații, cache-uri de 24 h, comparații nepublice. *Lipsește:* păstrarea episoadelor. *Gratuit:* radar ANM (71 h), WIS2, RDT, avertizări. *Calculăm:* câmpuri reduse și celule, numai la episoade. *Prima*, pentru că datele nesalvate nu se mai pot recupera.

**2. Observații extinse.** *Există:* temperatură, umiditate, vânt, rafală, ploaie; decodor WIS2. *Lipsește:* presiunile, tendința, vizibilitatea, norii, zăpada și fenomenul din WIS2. *Gratuit:* toate, din aceeași sursă. *Calculăm:* sumele de ploaie la 3–24 h. Primul pas este doar afișare și arhivare, fără ponderi.

**3. Poligoane ANM.** *Există:* avertizări pe județe prin MeteoAlarm. *Lipsește:* nowcasting și poligoane. *Gratuit:* cele două adrese din secțiunea 5. *Calculăm:* suprapunerea peste radar și confirmarea.

**4. Tipul precipitației.** *Există:* `faza.py` și potrivirea cu buletinul. *Lipsește:* eșantion mare. *Gratuit:* fenomenul WIS2; în circa 45 h am găsit 774 de rapoarte de ploaie, 197 burniță, 80 ninsoare, 6 lapoviță și 0 precipitații înghețate. *Calculăm:* matricea de confuzie. Iarna este momentul potrivit.

**5. Evoluția celulelor.** *Există:* urmărire, istoric dBZ, VIL, grindină și vârf curente. *Lipsește:* tendința lor. *Gratuit:* RDT; fulgere LI ca imagine. *Calculăm:* variația pe 15 și 30 min. Mai întâi test nepublic.

**6. Prognoza la 2–6 h.** *Există:* îmbinarea radar–modele, cu ponderi continue. *Lipsește:* comparația pe aceleași perechi cu modelele calibrate. *Gratuit:* date deja descărcate. *Calculăm:* scorurile pereche și, dacă se confirmă, o regulă nouă în paralel. **Orice schimbare de pondere cere aprobarea ta separată.**

**7. Vijelie și grindină.** *Există:* formulele și predictorii. *Lipsește:* verificarea vijeliei și evenimentele. *Gratuit:* rafala WIS2, RDT. *Calculăm:* calibrarea, după pragurile minime. Realist: primăvara–vara 2027.

**8. Interfața.** Secțiunea 9.

### Etape

- **Etapa 1**, după bilanțul PR #36 și decizia pentru #38: propunerile 1 și 2, în PR-uri separate.
- **Etapa 2:** propunerea 3, după clarificarea condițiilor ANM; propunerea 4.
- **Etapa 3:** propunerile 5 și 6, numai ca teste nepublice.
- **Etapa 4:** interfața, când datele noi sunt stabile.
- **Etapa 5:** propunerea 7, în sezonul convectiv.

Fiecare PR: o singură temă, oprire printr-un comutator, comparație cu producția, aprobare explicită.

**Conturi:** nimic din etapele 1–3 nu cere cont sau plată. Contul gratuit EUMETSAT Data Store devine util doar pentru temperaturi și fulgere exacte. Cheia ar sta în GitHub Secrets.

## 8. Ce aș contesta în inventar, dacă apare

| Afirmație | Dovada contrară |
|---|---|
| „Lipsesc VIL, vârful ecourilor, POH, MESH” | există în `radar.html` și `celule.js`; lipsește numai istoricul pe celulă |
| „Lipsește RDT, LI sau înălțimea norilor” | RDT și înălțimea sunt în `satelit.html`, la fel fulgerele LI; lipsește folosirea lor ca date |
| „Cele 48 de câmpuri ALARO sunt o eroare a platformei” | lipsesc din fișierele ANM |
| „DWD poate înlocui EUMETNET pentru România” | 6 stații, la 3 ore |
| „ANM nu oferă poligoane nowcasting” | le oferă, câte unul |
| „Avertizările sunt deja complete prin MeteoAlarm” | 0 mesaje față de 4 atenționări ANM active |
| „Presiunea din buletin este la nivelul mării” | contrazis la Galați |
| „Satelitul îmbunătățește prognoza la 4–6 h” | nedemonstrat; diferență practic nulă |
| „Grindina și vijelia pot fi calibrate acum” | 0 evenimente |

## 9. Interfața NOWCAST PRO

Nu propun o platformă nouă, ci un ecran care leagă paginile existente. Toate paginile actuale rămân.

**Calculator**

- Centru: harta radar actuală, cu suprapuneri: satelit, RDT, fulgere, stații, poligoane ANM, modele. Fiecare are comutator și transparență.
- Jos: o singură axă de timp, de la −2 h la +8 h, cu observația și prognoza marcate diferit.
- Dreapta: fișa punctului sau a celulei: evoluția VIL și dBZ, observația apropiată, modelele, riscurile.
- Sus: vechimea fiecărei surse. O sursă întârziată devine vizibil „veche”.
- Opțional: două hărți sincronizate, de exemplu radar și satelit.

**Telefon**

- Harta pe tot ecranul, axa de timp jos și cel mult două straturi simultan.
- Fișa punctului se ridică de jos, cu filele: Acum, 0–8 h, Riscuri, Observații.
- Satelitul și modelele se descarcă doar când sunt alese.

**Reguli:** sursa și ora la fiecare valoare; „necalibrat” afișat lângă probabilitate; „lipsă” niciodată afișat ca zero; avertizarea oficială ANM separată vizual de estimarea noastră.

## 10. Dovezi

Scripturi numai de citire, pe ramura `proba-pas1`:

| Subiect | Script | Rulare |
|---|---|---|
| WIS2, buletin, EUMETNET | `surse_obs.py` (prima versiune) | 52004837014 |
| DWD, apariția fișierelor radar, ALARO, satelit | `surse_obs.py`, `surse_now.py` | 52005307084 |
| Poligoane ANM, câmpuri GRIB | `surse_2.py` | 52007288471 |
| Rafale, fenomene, RDT recent | `surse_3.py` | 52007454778 |
| RDT vara 2026, retenția radarului | `surse_4.py` | 52007662907 |

Limitele măsurătorilor: o singură zi, de iarnă, fără convecție. Întârzierile și disponibilitatea trebuie reconfirmate pe câteva zile. Estimările de stocare ale propunerilor nu sunt măsurate, cu excepția volumelor radar.
