# NOWCAST PRO 2.0: studiu de fezabilitate pentru extindere

27.12.2026. Numai analiză și descărcări de probă. Nimic implementat, nimic schimbat în producție. Pentru auditul independent al ChatGPT, înainte de orice implementare.

Inventarul: `INVENTAR_EXTINS.md` (decizie) și `INVENTAR_EXTINS.csv` (toate coloanele cerute).

## 1. Concluzii

1. **Cele mai multe produse cerute se pot obține gratuit.** Limitarea reală este validarea, nu lipsa datelor.
2. **ANM publică acum toate datele sub CC BY 4.0**, inclusiv avertizările, cu GeoJSON și starea sursei. Condiția nelămurită din PR #39 este rezolvată.
3. **DWD a închis la 30.11.2026 vechea structură ICON.** ICON-EU este acum numai pe grila nativă, iar câmpul de vizibilitate a fost eliminat. Portalul ia ICON prin Open-Meteo, deci funcționează, dar vizibilitatea ICON întoarce `null`.
4. **ALARO ANM nu are date noi:** rulările din 24, 25 și 26.12 au 0 octeți, iar cea din 27.12 lipsea la probă. Rafala și 8 niveluri sunt în documentație, dar nu în fișiere.
5. **Modelele IMGW acoperă numai nordul României**, circa 18–19 % din dreptunghiul țării. Nu se extrapolează.
6. **Contul EUMETSAT al proprietarului există și funcționează.** *(Corectat 27.12: versiunea `b8e9b9c` îl trecea greșit drept de creat.)* Cu el s-au citit valori numerice pentru temperatura și înălțimea vârfului norilor, fulgere LI și indicii de instabilitate MTG. Fără cont, serverul public dă aproape numai imagini.
7. **Radarul ANM are toate datele brute** pentru Doppler, polarizare duală și secțiuni verticale: 12 elevații, la 5 minute.
8. **Spațiul este limita tehnică:** site-ul are 332 MB din 1 GB. Depozitul are 2,2 GB, peste recomandarea GitHub de 1 GB.

## 2. Ce s-a verificat efectiv

|Rulare|Conținut|
|---|---|
|52090963074|toate sursele: liste, câmpuri, licențe, 116 straturi EUMETView|
|52091839493|structura nouă DWD, radar ANM, CHMI, coduri IMGW|
|52092340176|catalogul ANM, ALARO, LSA SAF, ansambluri, IMS, sondaj|
|52092713833|orizonturi ICON-EU, dosarul COSMO IMGW, avertizări ANM|
|52092923073|identitatea modelului IMGW și licența|
|52093958283|EUMETSAT Data Store, cu cheia existentă: 0681, 0683, 0684, 0686, 0691, 0678|
|52088156277, 52088786104|H40B și OPERA față de pluviometre|

Scripturile sunt în `inventar/`, pe `proba-pas1`. Toate numai citesc.

**Ce nu s-a verificat:** datele H SAF și LSA SAF, care au înregistrare proprie; umiditatea solului ASCAT, fără produse în ultimele 14 h; EDO; serverul Copernicus Land, care a refuzat conexiunea; ICON IMGW, ale cărui fișiere sunt listate, dar nu se descarcă; conținutul GFS, din care am citit numai indexul.

## 3. Modele numerice

Câmpurile au fost citite din GRIB. Detaliile pe produs sunt în inventar.

|Model|România|Pas|Orizont|Precipitații în fișier|Cumule posibile|
|---|---|---|---|---|---|
|ALADIN CHMI 2,3 km|integral|1 h|72 h|cumul de la start, deși antetul spune „instant”|1, 3, 6, 12, 24, 48 h oriunde; 72 h numai 0–72|
|ALARO ANM 4 km|integral|1 h|78 h|accum, 0–h|toate, când există date|
|ECMWF 0,25°|integral|3 h, apoi 6 h|360 h|accum, 0–h, metri|3–72 h; **1 h imposibil**|
|ICON-EU 6,5 km|integral|1 h până la 78 h, apoi 3 h|120 h; 51 h la rulările intermediare|accum, 0–h|toate; 1 h numai până la +78 h|
|ALARO IMGW|numai nordul|3 h|99 h|accum, în două câmpuri|3–72 h|
|AROME IMGW|numai nordul|1 h|42 h|accum, cod local 150|1–24 h|
|COSMO IMGW|numai nordul|1 h|60 h|accum, 0–h|1–48 h|
|ICON IMGW|numai imagini|—|—|nedescărcabil|**niciunul**|

Capcane demonstrate:

- **`stepType` nu este de încredere la ALADIN.** Precipitațiile sunt marcate „instant”, dar maximul crește de la 4,74 la 92,95 și la 198.
- **Rafala ECMWF la +24 h este marcată 23–24 h**, deși pasul este de 3 h. Maximul pe 24 h făcut din aceste câmpuri poate rata rafale. Trebuie lămurit înainte de a fi numit „maximul intervalului”.
- **Două produse cu același nume nu sunt neapărat comparabile:** CAPE folosește parcele diferite la ALADIN, ICON și ECMWF.
- **ALARO are numai 4 niveluri.** Ajung pentru K Index, nu pentru forfecare, helicicitate sau sondaj.

## 4. Satelit

- Compozițiile RGB sunt disponibile. La un punct serverul întoarce culoarea; interfața afișează interpretarea, niciodată o valoare fizică.
- Night Microphysics nu există ca strat gata. Se poate calcula din canalele FCI, accesibile cu cheia existentă.
- **Date numerice citite din Data Store:**

|Produs|Mărime pe ciclu de 10 min|Întârziere după încheierea ciclului|Conținut|
|---|---|---|---|
|Fulgere LI (0691)|0,12 MB|sub 1 min|poziție, oră, durată, amprentă, încredere|
|Fulgere cumulate (0686)|0,27 MB|sub 1 min|fulgere pe pixel|
|Instabilitate (0683)|12 MB|10 min|K, Lifted Index, apă precipitabilă, numai în zone fără nori|
|Vârful norilor (0681)|87,5 MB|10 min|temperatură, înălțime, presiune, calitate|
|Analiza optimă a norilor (0684)|216 MB|10 min|fază, grosime optică, înălțime|

- Întârzierile sunt dintr-o singură citire, la 10:20 UTC. Fulgerele sunt cel mai bun raport între folos și cost.
- H40B: vezi `FEZABILITATE_PRECIPITATII.md`. Cumulele satelitare 1–72 h sunt respinse acum.
- RDT se descarcă ca poligoane, cu fază, răcire, presiune la vârf, viteză și direcție.
- Zăpada: analiza IMS, 1 km, zilnic, fără cont.
- Temperatura suprafeței (LSA SAF) se poate citi la punct, dar la Galați a întors −26,84 cu incertitudinea −300, cel mai probabil un cod de lipsă. **Nu se folosește până nu este înțeles.**

## 5. Radar

- Reflectivitatea, intensitatea, celulele, vârful ecourilor, VIL, grindina, Doppler pe radar și polarizarea duală există deja. Nu se dublează.
- Lipsesc: cumulele 3, 6, 12, 48 și 72 h; istoricul VIL, vârf și POH pe celulă; secțiunile verticale.
- **Istoric de 24 h:** 289 de cadre la 5 min înseamnă circa 230 MB pe site. Propun 3 h la 5 min, apoi 10 min până la 12 h și 15 min până la 24 h, numai cu reflectivitatea și clasa. Mărimea exactă se măsoară înainte de decizie.
- Volumele din OPERA nu au polarizare duală. Sursa rămâne ANM.
- Secțiunile verticale se fac din volumul original; golurile dintre fascicule rămân goale.

## 6. Stații

- PR #40 acoperă aproape toți parametrii ceruți, la 160 de stații, fără reactivarea vreunei surse suspendate.
- **WIS2 nu este suspendat în configurația actuală:** funcționează în modul „produse”, aprobat pe 26.12. Nu schimb nimic; dacă decizia este alta, trebuie comunicată explicit.
- Ogimet rămâne dezactivat.
- Temperatura și umiditatea solului, măsurate, nu există în mesajele românești verificate. Din model există și se marchează „prognozat”.
- METAR: 14 aeroporturi românești, la 30 min.
- Climatologia zilnică ANM, din secolul al XIX-lea la unele stații, permite abateri față de normal și indicele de secetă SPI.

## 7. Produse combinate

|Produs|Verdict|
|---|---|
|Radar–satelit–stații|fără câștig așteptat acum: radarul acoperă 99,8 % din țară, iar satelitul are POD 0,03|
|Multimodel|fezabil; se arată mediana și împrăștierea, fără a le numi probabilitate|
|Probabilități|ECMWF le publică gata calculate: ploaie peste 1, 5, 10, 20, 25, 50, 100 mm și rafală peste 10, 15, 25 m/s, pe 24 h|
|Drumuri, polei, viscol|experimentale: lipsește temperatura măsurată a drumului|
|Viituri rapide|experimentale: lipsesc debitele la scară mică|
|Secetă|SPI calculabil din grila ANM din 1961|
|Calitatea aerului|disponibilă, circa 10 km, numai pentru uz necomercial prin Open-Meteo|
|Incendii|imagine EFFIS; valoarea la punct este refuzată|

## 8. Evaluarea

Codul are deja RMSE, POD, FAR, CSI, FSS și Brier în diferite module. PR #41 are comparația pereche 0–8 h.

|Cerință|Cum se adaugă, în modul separat, nepublic|
|---|---|
|MAE, RMSE, BIAS|pe model, parametru și termen; BIAS de cantitate și BIAS de frecvență, separat|
|ETS|(H − H_întâmplător) / (H + M + F − H_întâmplător), H_întâmplător = (H + M)(H + F) / N|
|FSS|la 0,1; 1; 5 mm și 5, 25, 50 km, față de grila corectată, cu mențiunea că aceasta nu este independentă de pluviometre|
|Brier, fiabilitate|pentru probabilitățile ECMWF și ICON-EU-EPS; pe clase, cu numărul de cazuri|
|Intensitate|slabă 0,1–1, moderată 1–5, puternică peste 5 mm/h (praguri de propus spre aprobare)|
|Regiune, sezon|numai unde există cel puțin 10 episoade; altfel „date insuficiente”|
|Comparația algoritmilor|aceleași ore, puncte și lipsuri; interval de încredere pe episoade|

Evaluarea oficială și ponderile rămân neatinse.

## 9. Arhitectura propusă

```
colectori (câte un modul pe sursă)
   → fișier brut verificat: mărime, oră, semnătură, unitate
   → produs normalizat: grilă comună, unități SI, −32768 = lipsă
   → control: limite, monotonia cumulelor, ore complete, vechime
   → publicare atomică + manifest (produse/index.json)
   → interfața citește numai manifestul și fișierele anunțate de el
```

|Regulă|Motiv|
|---|---|
|Lanțul radar de 5 minute rămâne separat și neschimbat|nicio extindere nu îl poate întârzia|
|Fiecare grup are fluxul lui, cu propria limită de timp și grup de concurență|o sursă căzută nu oprește altele, cum s-a întâmplat cu EUMETNET|
|Produsele noi se scriu într-un depozit și un site separat|depozitul actual are 2,2 GB; site-ul are limită de 1 GB|
|Descărcare pe porțiuni, unde există index (ECMWF)|0,3–1 MB pe câmp în loc de 102 MB pe termen|
|Decupaj pe România imediat după descărcare|un câmp ALADIN are 881 361 de puncte pentru toată Europa Centrală|
|Fiecare produs are starea „validat”, „experimental” sau „oficial”|cerința 5; vizibilă în interfață|
|Oprire individuală prin manifest|retragere fără modificarea paginii|
|Fără istoric Git pentru datele binare|depozitul nu mai crește|

Limite GitHub citite azi: site de cel mult 1 GB, circa 100 GB trafic pe lună, publicare sub 10 minute, 10 publicări pe oră ca limită orientativă, 10 GB cache pe depozit, 6 h pe job. Lanțul radar publică deja de circa 12 ori pe oră; **modulele noi trebuie să publice rar și grupat**.

Traficul: o oră cu interfața nouă înseamnă circa 45 MB (o parcurgere a istoricului și reîmprospătarea). 100 GB ajung pentru circa 2 200 de ore de utilizare pe lună. R10 din auditul interfeței trebuie rezolvat înainte de lansare.

## 10. Ordinea de implementare

|Etapă|Conținut|Condiție|
|---|---|---|
|**0. Închiderea celor deschise**|bilanțul PR #36, decizia PR #38, auditurile PR #39–#42, N1 și N2 din interfață|în curs|
|**1. Folos mare, risc mic**|manifestul și jurnalul de prospețime; avertizările ANM din GeoJSON; observațiile extinse; cumulele la stații; cumulele radar 3, 6, 12 h și colectarea pentru 48 și 72 h; poligoanele RDT; H40B la punct; **fulgerele LI ca date**|aprobare după audit|
|**2. Prognoză mai bogată**|vânt pe intervale și durata peste praguri; tipul precipitațiilor; probabilitățile ECMWF; multimodel; K, LI, Showalter, forfecare; sondaj prognozat|verificarea câmpurilor cu semnificație neclară|
|**3. Analiză avansată**|secțiuni radar; istoricul VIL pe celulă; zăpadă IMS; calitatea aerului; stres termic; SPI; climatologie|spațiu separat pregătit|
|**4. Satelit numeric**|temperatura și înălțimea norilor, instabilitatea; inițierea convecției|spațiu separat; frecvență aleasă după volum (12,6 GB pe zi la vârful norilor)|
|**5. Experimentale**|helicicitate, viituri, incendii, combinarea cu satelitul|minimum 10 episoade și câștig demonstrat|

Fiecare produs trece prin: ramură, test, rulare paralelă, audit ChatGPT, aprobare, activare, retragere pregătită.

## 11. Decizii care aparțin proprietarului

1. Aprobă etapa 1, după auditul ChatGPT.
2. Depozit separat pentru produsele noi. Recomand da.
3. Folosirea regulată a cheii EUMETSAT existente, în module separate. Cheia rămâne numai ca secret GitHub și nu ajunge în interfață.
4. Portalul rămâne necomercial? Open-Meteo este gratuit numai așa.
5. Confirmarea modului WIS2.

## 12. Cereri pentru auditul ChatGPT

- Verificați independent cele patru capcane din secțiunea 3.
- Contestați orice produs marcat A pe care nu îl puteți reproduce din jurnale.
- Verificați licențele marcate „de confirmat”: CHMI, NSIDC, Wyoming.
- Confirmați că interfața poate funcționa numai din manifest.
