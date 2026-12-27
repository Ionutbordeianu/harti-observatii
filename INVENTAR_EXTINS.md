# Inventarul extins de produse

27.12.2026. Generat de `inventar/genereaza.py`. Toate cele 14 coloane cerute sunt în `INVENTAR_EXTINS.csv`; aici sunt numai cele de decizie.

134 de produse: **A 70**, **B 38**, **C 20**, **D 6**.

- **A**: date citite efectiv în probele din 27.12 sau produs deja verificat în portal sau în PR-urile #39–#41.
- **B**: se calculează riguros din date A.
- **C**: experimental, sau datele nu au fost citite (de exemplu, H SAF și LSA SAF, care au înregistrare proprie).
- **D**: indisponibil, respins sau suspendat.
- Prioritate: 1 = prima, 4 = ultima.

## 1. Modele

|Produs|Identificator|Sursă|Clasă|Prior.|În portal|Limite|
|---|---|---|---|---|---|---|
|Precipitații 1, 3, 6, 12, 24, 48, 72 h|SURFPREC_TOTAL|CHMI, ALADIN Lambert 2,3 km|B|1|există|antetul spune „instant”, deși este cumul: nu se citește stepType orbește; 72 h numai pentru 0–72|
|Precipitații 1–72 h|61, accum 0–h|ANM, ALARO-4|B|1|există; fără date din 24.12|rulările recente sunt goale|
|Precipitații 3, 6, 12, 24, 48, 72 h|tp, accum 0–h|ECMWF, IFS Open Data|B|1|există|**1 h nu se poate**: pasul este de 3 h până la +144 h, apoi 6 h|
|Precipitații 1–72 h|TOT_PREC, accum 0–h|DWD, ICON-EU|B|1|există prin Open-Meteo|din 30.11.2026 numai grila nativă: citirea directă cere reproiectare|
|Precipitații 3–72 h, nord|62 + 63, accum 0–h|IMGW, ALARO|B|3|există parțial (IMGW)|fără 1 h; numai nordul țării|
|Precipitații 1–24 h, nord|150 (tabel local), accum 0–h|IMGW, AROME|B|3|există parțial (IMGW)|48 și 72 h imposibile (orizont 42 h); codul 150 nu este documentat, dedus prin comparație|
|Precipitații 1–48 h, nord|tp, accum 0–h|IMGW, dosarul COSMO_HVD|B|4|nu|numai nordul; volum foarte mare; README-ul sursei descrie altă grilă decât fișierul|
|ICON IMGW, toate câmpurile|i2k5_*.grb|IMGW, ICON 2,5 km (dosarul i2k5)|D|—|numai imagini|fișierele sunt listate, dar nu se descarcă; valorile nu se citesc din culori|
|Tipul precipitațiilor|PRECIP_TYPE, PRECIP_TYPESEV|CHMI, ALADIN Lambert 2,3 km|A|2|nu|semnificația codurilor trebuie luată din gribtab CHMI|
|Tipul și intensitatea precipitațiilor|ptype, tprate|ECMWF, IFS Open Data|A|2|nu|valori instantanee, la 3 h|
|Fenomenul prognozat|WW|DWD, ICON-EU|A|2|există parțial|codul descrie vremea, nu cantitatea|
|Ninsoare și rezerva de apă din zăpadă|SURFSNOWFALL, SURFRESERV_NEIGE|CHMI, ALADIN Lambert 2,3 km|A|1|există|este apă, nu grosime|
|Grosimea stratului de zăpadă|H_SNOW, RHO_SNOW|DWD, ICON-EU|A|2|nu|strat prognozat, nu măsurat|
|Grosimea stratului de zăpadă|sd, rsn|ECMWF, IFS Open Data|B|3|nu|rezoluție 0,25°|
|Rafala maximă pe 1–72 h|CLSU_RAF, CLSV_RAF|CHMI, ALADIN Lambert 2,3 km|B|1|există|documentația CHMI: maximul în cursul fiecărei ore, pe componente u și v|
|Rafala maximă|10fg, max|ECMWF, IFS Open Data|A|1|există|până la +90 h acoperă **numai ultima oră din trei**; +93…+144 h: `10fg3`, 3 h; de la +150 h: 6 h. Maximul pe intervale până la +90 h nu se poate calcula|
|Rafala maximă|VMAX_10M, max 23–24|DWD, ICON-EU|A|1|există prin Open-Meteo|după +78 h se verifică intervalul în antet|
|Rafala ANM|163, 164 (documentate)|ANM, ALARO-4|D|—|nu acum|câmpurile sunt în documentație, dar lipsesc din fișierele din 20 și 23.12|
|Vântul mediu și maxim pe intervale|CLSWIND_SPEED, CLSWIND_DIREC|CHMI, ALADIN Lambert 2,3 km|B|2|există|media din valori orare nu este media continuă|
|Direcția predominantă|u, v pe termene|calcul propriu, din produsele portalului|B|2|nu|nu se mediază gradele aritmetic|
|Durata depășirii pragurilor de vânt și rafală|serii orare|calcul propriu, din produsele portalului|B|2|nu|precizie de o oră; la ECMWF, 3 h|
|Forfecarea verticală 0–6 km și 0–1 km|u, v pe niveluri, geopotențial|calcul propriu, din produsele portalului|B|2|nu|ALADIN 17 niveluri, ECMWF 14, ICON-EU 20; **ALARO numai 4, insuficient**|
|Temperatura, minima și maxima|CLSTEMPERATURE, CLSMINI, CLSMAXI|CHMI, ALADIN Lambert 2,3 km|A|1|există|extremele sunt la 6 termene (+6, +18, +30 …); fereastra lor trebuie documentată|
|Temperatura, minima și maxima|T_2M, TMAX_2M, TMIN_2M|DWD, ICON-EU|A|1|există prin Open-Meteo|maxima la +24 h acoperă 18–24 h|
|Temperatura, minima și maxima|2t, mx2t3, mn2t3|ECMWF, IFS Open Data|A|1|există|extreme pe 3 h|
|Temperatura medie pe interval|temperatura orară|calcul propriu, din produsele portalului|B|3|nu|ECMWF: numai din valori la 3 h|
|Temperatura resimțită|T, umiditate, vânt|calcul propriu, din produsele portalului|B|2|există|nu este mărime măsurată; formulele diferă|
|Punct de rouă, umiditate, presiune, nebulozitate|CLSDEW_P, CLSHUMI, MSLPRESSURE, SURFNEBUL_*|CHMI, ALADIN Lambert 2,3 km|A|1|există|—|
|Temperatura la sol și a zăpezii|T_G, T_SNOW, T_SO|DWD, ICON-EU|A|2|nu|6,5 km nu descrie un drum|
|Vizibilitate|CLS_VISICLD, CLS_VISIPRE|CHMI, ALADIN Lambert 2,3 km|A|2|există|maximul câmpului este circa 7 484 m; peste el înseamnă „bună”, nu 7,5 km|
|Vizibilitate ICON-EU|VIS|DWD, ICON-EU|D|—|—|**DWD a eliminat câmpul în noiembrie 2026**; Open-Meteo întoarce null|
|CAPE și CIN|SURFCAPE_POS_F00, SURFCIEN_POS_F00|CHMI, ALADIN Lambert 2,3 km|A|2|există|stratul cel mai instabil (documentația CHMI); produs separat de alte modele|
|CAPE și CIN|CAPE_ML, CAPE_CON, CIN_ML|DWD, ICON-EU|A|2|CAPE există|CAPE_ML: strat mediu; CAPE_CON: din schema de convecție, nu se amestecă; produs separat|
|CAPE|mucape|ECMWF, IFS Open Data|A|2|CAPE există|cea mai instabilă parcelă până la 350 hPa, cu temperatură virtuală; CIN nu este în date; produs separat|
|K Index|T850, T500, Td850, T700, Td700|calcul propriu, din produsele portalului|B|2|nu|cere punct de rouă din umiditate; se poate face și din ALARO|
|Lifted Index și Showalter|T, umiditate 850 și 500 hPa|calcul propriu, din produsele portalului|B|2|nu|LI depinde de parcelă; se publică varianta|
|Helicicitatea 0–3 km și 0–1 km|u, v pe niveluri|calcul propriu, din produsele portalului|C|3|nu|puține niveluri în stratul de jos; eroarea trebuie măsurată față de sondaj|
|Apa precipitabilă|tcwv (ICON-EU: TQV)|ECMWF, IFS Open Data|A|2|nu|—|
|Câmpuri la altitudine|17 niveluri, 100–1000 hPa|CHMI, ALADIN Lambert 2,3 km|A|1|există|volum mare: 8,4 GB pe rulare dacă se iau toate|
|Câmpuri la altitudine|14 niveluri, 10–1000 hPa|ECMWF, IFS Open Data|A|1|există|0,25°|
|Câmpuri la altitudine|20 de niveluri de presiune|DWD, ICON-EU|A|2|există prin Open-Meteo|grilă nativă|
|Câmpuri la altitudine|500, 700, 850, 1000 hPa|ANM, ALARO-4|A|2|există; redus|numai 4 din cele 12 niveluri documentate|
|Sondaj prognozat, Skew-T, hodograf, LCL, LFC, EL|profilul modelului la punct|calcul propriu, din produsele portalului|B|2|nu|ALARO insuficient; se scrie numărul de niveluri|
|Izoterma de 0 °C, limita ninsorii, plafonul|HZEROCL, SNOWLMT, CEILING|DWD, ICON-EU|A|2|există parțial|—|
|Reflectivitate simulată și fulgere prognozate|MAXSIM_REFLECTI, SURFDIAG_FLASH|CHMI, ALADIN Lambert 2,3 km|A|2|nu|se afișează „prognozat”, separat de radar|
|Radiație și durata de strălucire|SURFRF_SHORT_DO, SURF_RAYT_DIR, SUNSHINE_DUR|CHMI, ALADIN Lambert 2,3 km|A|3|nu|unitatea lipsește din antet; se ia din gribtab|
|Înălțimea stratului limită și indicele de ventilație|CLPVEIND_MOD_XFU|CHMI, ALADIN Lambert 2,3 km|A|3|nu|semnificația trebuie confirmată la CHMI|
|Model independent suplimentar și ansamblul GEFS|index citit: 743 de câmpuri GFS|NOAA, GFS și GEFS|C|4|nu|s-a citit numai indexul, nu și datele; util doar dacă îmbunătățește multimodelul|

## 2. Satelit

|Produs|Identificator|Sursă|Clasă|Prior.|În portal|Limite|
|---|---|---|---|---|---|---|
|Natural Colour RGB|msg_fes:rgb_natural, rgb_naturalenhncd|EUMETSAT, EUMETView|A|2|există|**la punct nu există mărime fizică**; se scrie interpretarea, nu o valoare|
|True Colour și GeoColour|mtg_fd:rgb_truecolour, rgb_geocolour|EUMETSAT, EUMETView|A|2|există|**la punct nu există mărime fizică**; se scrie interpretarea, nu o valoare|
|Air Mass RGB|msg_fes:rgb_airmass|EUMETSAT, EUMETView|A|2|există|**la punct nu există mărime fizică**; se scrie interpretarea, nu o valoare|
|Day Microphysics RGB|msg_fes:rgb_microphysics; RSS la 5 min|EUMETSAT, EUMETView|A|2|există|**la punct nu există mărime fizică**; se scrie interpretarea, nu o valoare|
|Night Microphysics RGB|de calculat din FCI IR 3,8; 10,5; 12,3|EUMETSAT Data Store|B|3|nu|**nu există strat gata în EUMETView**; canalele se citesc cu cheia existentă; circa 1 GB pe ciclu dacă nu se aleg numai porțiunile României|
|Ceață și nori joși RGB|mtg_fd:rgb_fog|EUMETSAT, EUMETView|A|2|există|**la punct nu există mărime fizică**; se scrie interpretarea, nu o valoare|
|Fază și tip de nor, zăpadă, praf, convecție, foc|mtg_fd:rgb_cloudphase, _cloudtype, _snow, _dust, _firetemperature; msg_fes:rgb_convection|EUMETSAT, EUMETView|A|2|există|**la punct nu există mărime fizică**; se scrie interpretarea, nu o valoare|
|Cenușă vulcanică RGB|msg_fes:rgb_ash|EUMETSAT, EUMETView|A|4|nu|**la punct nu există mărime fizică**; se scrie interpretarea, nu o valoare|
|Infraroșu 10,5 µm, imagine|mtg_fd:ir105_hrfi|EUMETSAT, EUMETView|A|1|există|valoarea întoarsă este nuanța de gri, nu temperatura|
|Vapori de apă 6,2 µm, imagine|msg_fes:wv062|EUMETSAT, EUMETView|A|2|există|fără valoare fizică la punct|
|Temperatura vârfului norilor, valori|EO:EUM:DAT:0681 (MTG CTTH)|EUMETSAT Data Store|A|1|nu|citit la 27.12: temperatură, înălțime, presiune, nebulozitate și calitate; 87,5 MB pe ciclu; deplasarea de paralaxă este în fișier|
|Altitudinea vârfului norilor, imagine|msg_fes:cth|EUMETSAT, EUMETView|A|2|există|la punct întoarce culoarea, nu metrii; nu se convertește|
|Dezvoltarea verticală și inițierea convecției|tendința IR 10,5 pe 10–30 min|calcul propriu, din produsele portalului|C|3|test nepublic|advecția norului trebuie separată de răcirea lui|
|H40B, intensitatea precipitațiilor|P-IN-FCI, mtg_fd:h40b|EUMETSAT H SAF|A|1|imagine, da; valori, nu|în ploaia de iarnă: POD 0,03, FAR 0,74|
|H42B, cumul oficial 1 h și 24 h|P-AC-FCI|EUMETSAT H SAF, FTP|C|4|nu|aceleași limite ca H40B; cere cont|
|Cumule satelitare 1–72 h|din H40B|EUMETSAT H SAF|D|—|—|respinse acum: subestimează de circa 11 ori cumulul de 12 h din 24.12; date lipsă|
|Furtuni în dezvoltare rapidă, celule urmărite|msg_fes:rdt|EUMETSAT, RDT (NWC SAF)|A|1|imagine, da; date, nu|−9999 înseamnă lipsă; întârziere mare pentru primele minute|
|Activitatea electrică, imagine|mtg_fd:li_afa|EUMETSAT, EUMETView|A|1|există|la punct întoarce culoarea; numărul de fulgere nu este public aici|
|Fulgere LI, fiecare fulger (LFL)|EO:EUM:DAT:0691|EUMETSAT Data Store|A|1|nu|în fișier **0 = încredere mare**; nu deosebește nor–sol de nor–nor; 72 % față de GLD360; neprobat pe o furtună în România|
|Fulgere LI, suprafață atinsă (AFA) și evenimente (AF)|EO:EUM:DAT:0687, 0686|EUMETSAT Data Store|A|2|nu|**pixelii nu se adună**: un fulger atinge mai mulți; AF nu are sens fizic absolut|
|Zăpada pe sol, satelit și analiză|IMS 1 km|NOAA/NSIDC, IMS G02156|A|2|nu|da/nu, fără grosime; o hartă pe zi|
|Temperatura suprafeței|LSA-007 MTLST|EUMETSAT LSA SAF, LSA-007 MTLST|C|3|nu|la Galați, sub nori, a întors −26,84 și incertitudine −300: **codul de lipsă trebuie înțeles înainte de folosire**|
|Radiația solară la sol|MTDSSFTD|EUMETSAT LSA SAF|C|3|nu|cere cont gratuit|
|Evapotranspirația de referință|MTETREF|EUMETSAT LSA SAF|C|3|nu|cere cont gratuit|
|Umiditatea solului din satelit|ASCAT; EO:EUM:DAT:METOP:SOMO12|EUMETSAT H SAF, FTP|C|3|nu|colecția nu a întors niciun produs în ultimele 14 h la probă; sol înghețat sau înzăpezit: fără valoare|
|Focare active și puterea radiativă|mtg_fd:frp|EUMETSAT, MTG FRP|A|3|nu|lipsa focarului sub nori nu înseamnă lipsa focului|
|Indicele K și Lifted Index din satelit, imagine|msg_fes:gii_kindex, gii_liftedindex|EUMETSAT, EUMETView|A|3|există|numai în zone fără nori; fără valoare la punct|
|Instabilitate globală MTG, valori|EO:EUM:DAT:0683|EUMETSAT Data Store|A|2|nu|citit la 27.12: K, Lifted Index și apa precipitabilă pe straturi; numai în zone fără nori, 22 % din disc valid|

## 3. Radar

|Produs|Identificator|Sursă|Clasă|Prior.|În portal|Limite|
|---|---|---|---|---|---|---|
|Reflectivitate, 5 min|dBZ|ANM, volume radar|A|1|există|ecoul nemeteorologic este exclus, clasa 1–2|
|Intensitatea precipitațiilor|rate|ANM, volume radar|B|1|există|estimare, nu măsurare|
|Istoric vizual|37 de cadre|calcul propriu, din produsele portalului|A|1|există|**24 h la 5 min ar cere 289 de cadre × 0,8 MB = 230 MB pe site**; propunere: 3 h la 5 min, apoi 10–15 min, cu mai puține câmpuri|
|Cumul 1 h și 24 h|a1, a24|calcul propriu, din produsele portalului|A|1|există|calitate mai slabă la munte|
|Cumul 3, 6, 12, 48, 72 h|a3 … a72|calcul propriu, din produsele portalului|B|1|nu|48 și 72 h cer o arhivă numerică nouă; orele de peste 26 h nu se păstrează azi|
|Cumul de rezervă și control 1–24 h|ACRR|EUMETNET OPERA, compozite NIMBUS|B|2|nu|folosește aceleași radare: **nu se adună cu ANM**; r = 0,75 la 24 h|
|Celule: identificare, urmărire, deplasare|celule.js|calcul propriu, din produsele portalului|A|1|există|—|
|Intensificarea și disiparea celulelor|istoric VIL, vârf, POH pe celulă|calcul propriu, din produsele portalului|B|1|parțial (numai dBZ)|trebuie păstrate valorile pe celulă|
|Prognoza radar 0–3 h|frames, _N.dat|calcul propriu, din produsele portalului|B|1|există|calitatea scade repede cu termenul|
|Prognoza combinată 2–6 h (0–8 h)|mg_ultima.dat|calcul propriu, din produsele portalului|C|1|există|scorul „2–6 h” verifică azi numai 2–3 h; media modelelor șterge ploaia ≥ 1 mm la 4–8 h (PR #41, 3 zile)|
|Vârful ecourilor|etop, et18|ANM, volume radar|B|1|există|trepte între elevații; con mort deasupra radarului|
|VIL|vil|ANM, volume radar|B|1|există|subestimat aproape de radar|
|Grindină: MESH și probabilitate|mesh, poh|ANM, volume radar|B|2|există|**necalibrat în România**: 0 evenimente|
|Viteza radială Doppler|V (VRADH), 12 elevații|ANM, volume radar|A|2|există, pe radar|numai pe un radar, spre și dinspre el; ambiguitate la viteze mari|
|Polarizare duală: ZDR, KDP, RhoHV|ZDR, KDP, RhoHV, 12 elevații|ANM, volume radar|A|2|există|volumele din OPERA nu au aceste mărimi: se iau numai de la ANM|
|Secțiuni verticale|dBZ, ZDR, RhoHV pe 12 elevații|ANM, volume radar|B|2|nu|se arată golurile dintre fascicule; **nu se umplu**; cere calcul la cerere sau secțiuni prestabilite|
|Clasificarea hidrometeorilor|hail, wx, cls|ANM, volume radar|B|2|există|fără confirmare la sol pentru grindină|
|Radarele din Ungaria pentru vest|DBZH, VRAD|EUMETNET OPERA, volume Ungaria|C|4|nu|schimbă algoritmul operațional, deci cere audit separat; Serbia, Bulgaria, Moldova, Ucraina nu au volume publice|
|Compozitul oficial ANM|DBZH, RATE, HGHT|ANM, compozit radar|A|4|nu (avem compozit propriu)|util numai pentru control|

## 4. Stații

|Produs|Identificator|Sursă|Clasă|Prior.|În portal|Limite|
|---|---|---|---|---|---|---|
|Temperatură, minimă, maximă, medie|temperatura|ANM prin OMM WIS2|A|1|există parțial|extreme oficiale și din valori orare diferă|
|Precipitații 1, 3, 6, 12, 24 h|ploaie_1h … 24h|ANM prin OMM WIS2|A|1|există parțial|totalurile SYNOP nu se adună la valorile orare|
|Vânt, direcție, rafală|vant, directie, rafala_1h|ANM prin OMM WIS2|A|1|există parțial|—|
|Presiune la nivelul mării și tendință|presiune_mare, tendinta_3h|ANM prin OMM WIS2|A|1|gata în PR #40, nepublicat|numai 116 stații; nu se reduce presiunea la munte|
|Umiditate și punct de rouă|umiditate, punct_roua|ANM prin OMM WIS2|A|1|gata în PR #40, nepublicat|—|
|Vizibilitate și nebulozitate|vizibilitate, nebulozitate|ANM prin OMM WIS2|A|1|gata în PR #40, nepublicat|nebulozitate la 118 stații|
|Grosimea stratului de zăpadă|zapada_cm|ANM prin OMM WIS2|A|1|gata în PR #40, nepublicat|„strat discontinuu” nu înseamnă 0|
|Fenomene observate|fenomen|ANM prin OMM WIS2|A|1|gata în PR #40, nepublicat|multe coduri înseamnă „nimic semnificativ”|
|Radiație și durata de strălucire|radiatie_1h, soare_1h|ANM prin OMM WIS2|A|2|gata în PR #40, nepublicat|numărul de stații se scrie pe hartă|
|Cumule la stații 1–72 h|exemple/cumule_statii.json|calcul propriu, din produsele portalului|B|1|nu|100 din 160 de stații aveau toate cele 72 de ore|
|Observații orare EUMETNET|E-SOH|EUMETNET E-SOH|C|1|sursă de bază, oprită la origine|PR #42 limitează așteptarea; nu depinde de noi|
|METAR și TAF|LRCL, LROP, LRIA …|METAR și TAF, aviationweather.gov|A|2|nu|aeroporturi, nu orașe; vizibilitatea „6+” nu este un număr|
|Stațiile IMGW|synop, meteo|IMGW, stații|A|4|nu|**fără utilitate directă pentru România**; numai pentru verificarea modelelor IMGW|
|Sondajul București|15420|Univ. Wyoming, București 15420|A|2|există (Drumuri)|un singur punct; licența trebuie clarificată|
|Temperatura și umiditatea solului, măsurate|—|fără sursă gratuită verificată|D|—|—|nu apar în mesajele WIS2 românești verificate; rămân din model, marcate „prognozat”|
|Istoric individual pe stație|serii orare|calcul propriu, din produsele portalului|B|1|parțial (72 h)|crește depozitul; trebuie compactată|
|Istoric climatic pe stație și abateri față de normal|climate_daily.parquet|ANM, serii climatice zilnice și grile de 1 km|A|2|nu|numai valori zilnice|
|Controlul automat al calității|reguli OMM|calcul propriu, din produsele portalului|B|1|parțial|valoarea suspectă se marchează, nu se șterge și nu se înlocuiește|
|Ogimet|getsynop|fără sursă gratuită verificată|D|—|suspendată de proprietar|condiții de utilizare neclare; rămâne dezactivat|

## 5. Combinate

|Produs|Identificator|Sursă|Clasă|Prior.|În portal|Limite|
|---|---|---|---|---|---|---|
|Precipitații combinate radar–satelit–stații|—|calcul propriu, din produsele portalului|C|3|nu|acoperirea radar este 99,8–100 %, iar H40B are POD 0,03: **câștigul așteptat acum este nul**|
|Prognoza multimodel: mediană și interval|ALADIN, ICON, ECMWF, ALARO|calcul propriu, din produsele portalului|B|1|parțial|la ploaie media șterge vârfurile; nu se numește probabilitate|
|Probabilități: ploaie și rafală|tpg1, tpg5, tpg10, tpg20, tpg25, tpg50, tpg100; 10fgg10, 15, 25|ECMWF, IFS ENS Open Data|A|1|nu|ferestre de 24 h, 19 termene; 0,25°|
|Probabilități din ICON-EU-EPS|TOT_PREC, VMAX_10M, 40 de membri|DWD, ICON-EU-EPS|B|2|nu|grilă nativă; reproiectare|
|Debite prognozate|GloFAS|Copernicus GloFAS|A|2|există (Inundații)|râuri mari; nu acoperă viiturile pe pâraie|
|Risc de viitură rapidă|cumul radar, IDF, relief|calcul propriu, din produsele portalului|C|2|există (experimental)|fără debite publice la scară mică; pragurile nu sunt calibrate|
|Riscuri rutiere: gheață, zăpadă, viscol|model de drum|calcul propriu, din produsele portalului|C|1|există (Drumuri)|fără temperatura măsurată a drumului|
|Polei și ploaie înghețată|faza.py, WW, ptype|calcul propriu, din produsele portalului|C|1|parțial|evenimente rare; trebuie arhivate|
|Furtună, grindină, vânt sever|instabilitate|calcul propriu, din produsele portalului|C|1|există|furtuna: Brier Skill 0,043 la +1 h și −0,009 la +12 h; grindina și vijelia sunt necalibrate|
|Ceață și vizibilitate redusă|CLS_VISI*, Fog RGB, WIS2|calcul propriu, din produsele portalului|C|2|parțial|satelitul nu deosebește ceața de norii joși|
|Îngheț|temperatura minimă, T_G|calcul propriu, din produsele portalului|B|2|nu|—|
|Stres termic: ITU, wind chill, UTCI|T, umiditate, vânt, radiație|calcul propriu, din produsele portalului|B|3|nu|nu este sfat medical|
|Seceta meteorologică: SPI pe 1, 3, 6, 12 luni|precipitații zilnice, grilă de 1 km din 1961|ANM, serii climatice zilnice și grile de 1 km|B|3|nu|anul curent este provizoriu|
|Seceta agricolă|CDI, anomalia umidității|Copernicus, Observatorul European al Secetei|C|3|nu|datele nu au putut fi citite; adresa serviciului trebuie găsită|
|Umiditatea și temperatura solului, model|vsw, sot, 4 straturi (ICON-EU: W_SO, T_SO)|ECMWF, IFS Open Data|A|2|nu|model, nu măsurare; 0,25°|
|Pericolul de incendiu FWI|mf010.fwi|Copernicus EFFIS|C|3|nu|valoarea la punct este refuzată; calculul propriu cere serie continuă|
|Calitatea aerului: PM10, PM2,5, O3, NO2, SO2, praf, polen|CAMS Europa|Copernicus CAMS, prin Open-Meteo|A|2|nu|prognoză de fond la circa 10 km, nu stație; Open-Meteo numai necomercial|
|Formarea precipitațiilor înaintea ecoului|formare.py|calcul propriu, din produsele portalului|C|2|test nepublic|pe datele testate, fără câștig demonstrat la 4–6 h|
|Avertizările oficiale ANM|current.geojson|ANM, avertizări|A|1|parțial (MeteoAlarm)|strat oficial separat; `source_status` deosebește „nicio avertizare” de „sursă căzută”|
|Jurnalul de prospețime al surselor|ora sursei, ora prelucrării|calcul propriu, din produsele portalului|B|1|parțial|—|

## Sursele

|Sursă|Acces|Licență|Acoperire|Rezoluție|Pas și orizont|Actualizare|Operațional la 27.12|Istoric descărcabil|
|---|---|---|---|---|---|---|---|---|
|[CHMI, ALADIN Lambert 2,3 km](https://opendata.chmi.cz/meteorology/weather/nwp_aladin/)|da, fără cont|de confirmat; documentul CHMI (Popis_obsahu.xlsx) descrie câmpurile, nu licența|România 99 % din dreptunghi (38,6–57,2 N; 4,7 V–34,4 E)|2,325 km, 1053 × 837|1 h, până la +72 h|4 rulări; 00 UTC scrisă la 03:35–03:41 (circa 3 h 40)|da, citit la 27.12|neverificat|
|[ANM, ALARO-4](https://opendata.geo.meteoromania.ro/stac/collections/ro.anm.nwp.alaro4.json)|da, fără cont|CC BY 4.0, verificat|România 99 % (38,0–51,0 N; 16,5–41,5 E)|0,05° × 0,035°, 501 × 373|1 h, până la +78 h|o rulare, 00 UTC; **rulările 24–26.12 sunt goale (0 octeți)**, 27.12 lipsă la probă|NU: rulările 24–26.12 goale, 27.12 lipsă|dosare existente, fișiere de 0 octeți|
|[ECMWF, IFS Open Data](https://data.ecmwf.int/forecasts/)|da, fără cont; citire pe porțiuni după index|CC BY 4.0|globală|0,25°|3 h până la +144 h, apoi 6 h până la +360 h|00 și 12 UTC (rulările lungi)|da, citit la 27.12|2 zile da, 7 zile nu|
|[ECMWF, IFS ENS Open Data](https://data.ecmwf.int/forecasts/)|da, fără cont|CC BY 4.0|globală|0,25°|3 h, apoi 6 h|00 și 12 UTC|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[DWD, ICON-EU](https://www.dwd.de/DE/leistungen/opendata/neuigkeiten/opendata_september2026_1.html)|da, fără cont|CC BY 4.0|Europa, cu România|circa 6,5 km, 768 608 celule|1 h; 00/06/12/18: până la +120 h (apoi 3 h); 03/09/15/21: +51 h|8 rulări; ultimul fișier la circa 3 h 10 (rulările lungi), 2 h 50 (cele scurte)|da, citit la 27.12|circa o zi|
|[DWD, ICON-EU-EPS](https://opendata.dwd.de/weather/nwp/v1/m/icon-eu-eps/)|da, fără cont|CC BY 4.0|Europa, cu România|circa 13 km (de confirmat din antet)|până la +120 h|4 rulări păstrate: 00/06/12/18; 40 de membri|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[IMGW, ALARO](https://danepubliczne.imgw.pl/)|da, fără cont|liberă, cu menționarea IMGW-PIB și a prelucrării|**numai nordul României**: lat. ≥ 47,13, lon. ≤ 26,31 (19 % din dreptunghi)|0,059° × 0,036°|3 h, până la +99 h|00, 12, 18 UTC găsite la probă|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[IMGW, AROME](https://danepubliczne.imgw.pl/)|da, fără cont|liberă, cu menționarea IMGW-PIB și a prelucrării|**numai nordul României**: lat. ≥ 47,02, lon. ≤ 25,77 (18 %)|0,028° × 0,018°|1 h, până la +42 h|00, 06, 12, 18 UTC|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[IMGW, dosarul COSMO_HVD](https://danepubliczne.imgw.pl/)|da, fără cont|liberă, cu menționarea IMGW-PIB și a prelucrării|**numai nordul României**: lat. ≥ 46,6, lon. ≤ 28,4 (18 %)|0,025°, 380 × 405, 50 de niveluri|1 h, până la +60 h|rularea din 26.12 găsită la probă|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[IMGW, ICON 2,5 km (dosarul i2k5)](https://danepubliczne.imgw.pl/)|**nu: descărcarea a întors o pagină HTML, nu GRIB**|liberă, cu menționarea IMGW-PIB|neverificată|2,5 km (din nume)|fișiere listate până la +96 h|00, 06, 12, 18 listate|NU: descărcarea nu dă GRIB|neverificat|
|[NOAA, GFS și GEFS](https://registry.opendata.aws/noaa-gfs-bdp-pds/)|da, fără cont|domeniu public SUA|globală|0,25°|3 h la probă (+24 h)|rularea de 00 UTC citită|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[EUMETSAT, EUMETView](https://view.eumetsat.int/)|da, fără cont|politica EUMETSAT; serverul declară fără taxe și fără restricții; mențiune © EUMETSAT|România integral|0,5–3 km sub satelit|10 min (MTG), 15 min (MSG), 5 min (RSS)|întârziere 10–44 min la probă|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[EUMETSAT H SAF](https://user.eumetsat.int/s3/ope-eup-strapi-media/SAF_HSAF_PUM_H40_B_1_3f_c2e477fe85.pdf)|da, fără cont|politica SAF EUMETSAT, gratuit, mențiune © EUMETSAT|România integral|2 km sub satelit; grila servită 0,0156°|10 min|24–44 min în probe|da, cu 13–16 termene lipsă din 432|din 23.07.2026|
|[EUMETSAT Data Store](https://data.eumetsat.int/)|cont gratuit; **cheia proprietarului există ca secret și funcționează**|politica EUMETSAT|discul întreg, cu România|2 km sub satelit; instabilitatea 6 km|10 min|ultimul ciclu disponibil la 0–10 min după încheiere|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[EUMETSAT H SAF, FTP](https://hsaf.meteoam.it/)|**cont gratuit; date neverificate**|politica SAF EUMETSAT, gratuit|discul întreg|2 km sub satelit|1 h și 24 h|circa 30 min, după manual|neverificat|neverificat|
|[EUMETSAT, RDT (NWC SAF)](https://view.eumetsat.int/)|da, fără cont|politica EUMETSAT, mențiune © EUMETSAT|România integral|poligoane|15 min|26–54 min|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[EUMETSAT, MTG FRP](https://view.eumetsat.int/)|da, fără cont|politica EUMETSAT, mențiune © EUMETSAT|România integral|pixel MTG|10 min|44 min|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[EUMETSAT LSA SAF](https://lsa-saf.eumetsat.int/data/data-access/)|**fișierele cer cont gratuit (401 fără cont)**|CC BY 4.0|discul întreg|pixel MTG sau MSG|10–30 min sau zilnic|ultimul fișier listat la circa 10–30 min|neverificat fără cont|neverificat|
|[EUMETSAT LSA SAF, LSA-007 MTLST](https://lsa-saf.eumetsat.int/data/map-service/)|da, fără cont|CC BY 4.0|discul întreg|pixel MTG|1 h|circa 1–2 h|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[NOAA/NSIDC, IMS G02156](https://nsidc.org/data/g02156)|da, fără cont|acces liber; condițiile NSIDC de confirmat|emisfera nordică|1 km|zilnic|scris la 14:10 în ziua următoare|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[ANM, volume radar](https://opendata.geo.meteoromania.ro/stac/collections/ro.anm.radar.volumes.json)|da, fără cont|CC BY 4.0, verificat|7 radare, rază 230 km; România 99,8–100 %|250 m × 1°|5 min|4,4–6,6 min la sursă; 12,2 min până la afișare|da, folosit în producție la 5 min|circa 60 h la probă|
|[ANM, compozit radar](https://opendata.geo.meteoromania.ro/stac/collections/ro.anm.radar.composite.json)|da, fără cont|CC BY 4.0, verificat|România|nemăsurată|10 min|circa 5 min|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[EUMETNET OPERA, compozite NIMBUS](https://eumetnet.eu/wp-content/uploads/2024/06/NIMBUS_datasheet_composites_1.0_13062024.pdf)|da, fără cont|CC BY 4.0, scris în fișier|Europa; România 99,5 %|2 km|RATE și ACRR 15 min; DBZH 5 min|mediană 13 min; DBZH 4–8 min|da, citit la 27.12|circa o zi; după două zile 404|
|[EUMETNET OPERA, volume Ungaria](https://s3.r1.cloud.eumetsat.int/openradar-24h/)|da, fără cont|CC BY 4.0 la compozite; de confirmat la volume|vestul României|după radar|5 min|3–4 min|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[ANM prin OMM WIS2](https://opendata.geo.meteoromania.ro/stac/collections/ro.anm.obs.surface.hourly.json)|da, fără cont|date de bază OMM; catalogul ANM: CC BY 4.0|160 de stații|puncte|1 h|11 min|da, în producție, modul „produse”|neverificat|
|[EUMETNET E-SOH](https://api.meteogate.eu/eu-eumetnet-surface-observations)|da, dar **serviciul nu răspunde acum**|CC BY 4.0|158 de stații|puncte|1 h|nemăsurabilă acum|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[ANM, serii climatice zilnice și grile de 1 km](https://opendata.geo.meteoromania.ro/stac/collections/ro.anm.grid.daily.nc.json)|da, fără cont|CC BY 4.0, verificat|România|0,01°; circa 160 de stații|zilnic; precipitații din 1961, zăpadă și soare din 2023|fișierele 2026 scrise azi|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[ANM, avertizări](https://opendata.geo.meteoromania.ro/data/warnings/current.geojson)|da, fără cont; permis din browser|CC BY 4.0, verificat|România|județe și poligoane|la fiecare schimbare|fișierul scrie ora ultimei verificări a sursei (la probă: 10:09:28 UTC)|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[METAR și TAF, aviationweather.gov](https://aviationweather.gov/data/api/)|da, fără cont|domeniu public SUA|14 aeroporturi românești cu METAR, plus vecini|puncte|30 min|circa 4–5 min|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[Univ. Wyoming, București 15420](https://weather.uwyo.edu/upperair/sounding.html)|da, fără cont|condițiile de reutilizare nu sunt scrise la sursă; de clarificat|un singur punct în România|profil|00 și 12 UTC, când se lansează|câteva ore|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[IMGW, stații](https://danepubliczne.imgw.pl/apiinfo)|da, fără cont|liberă, cu menționarea IMGW-PIB|**numai Polonia** (62 SYNOP, 788 automate)|puncte|1 h; 10 min|sub 1 h|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[Copernicus CAMS, prin Open-Meteo](https://ads.atmosphere.copernicus.eu/datasets/cams-europe-air-quality-forecasts)|da, fără cont|date Copernicus; Open-Meteo gratuit **numai necomercial**, sub 10 000 de cereri pe zi|România integral|0,1°|1 h, 4 zile|o emitere pe zi, după documentația CAMS|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[Copernicus GloFAS](https://ows.globalfloods.eu/glofas-ows/ows.py)|da, fără cont|Copernicus, cu mențiune|râurile mari|0,05°|zilnic|zilnic|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[Copernicus EFFIS](https://effis.emergency.copernicus.eu/)|imagine da; **valoarea la punct a fost refuzată**|Copernicus, cu mențiune|România integral|circa 10 km|zilnic|zilnic|citit cel puțin o dată; continuitate nemăsurată|neverificat|
|[Copernicus, Observatorul European al Secetei](https://drought.emergency.copernicus.eu/)|pagina de descărcare răspunde; **datele nu au fost citite**|Copernicus, cu mențiune|Europa|5 km sau 1 km|10 zile|neverificată|neverificat|neverificat|
