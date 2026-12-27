# Proba de șapte zile: dimensionarea infrastructurii

27.12.2026, actualizat la 19:00, după auditurile ChatGPT 8122605816 și 8125016023. **Proba a pornit la 27.12.2026, 16:30, și se oprește singură la 03.01.2027, 16:30** (ora României), în depozitul public `nowcast-proba`, commit 028d67d39b1f9aa60ed583fbb0fed9d6dfe692b6. Primele rulări: 52123262469, 52123265129, 52123556515. **Abatere de la plan:** programările GitHub nu au pornit nicio rulare în primele două ore, deci un job ține ritmul (`lant.sh`), rămânând la cel mult două joburi simultan. Nimic nu este contractat. Obiectivul celor 134 de produse rămâne neschimbat.

## 1. Ce trebuie să aflăm

1. Cât durează, cât descarcă și cât ocupă fiecare **clasă** de produse, în medie și în cel mai rău caz.
2. Cât de des lipsesc sursele.
3. Dacă extinderea poate rula fără să atingă radarul de 5 minute.
4. Dacă toate produsele încap în resursele gratuite.

## 2. Ce știm deja

Măsurat o singură dată, la 27.12 (`RAPORT_EXTINDERE.md`, 1b), nu pe durată:

- Jobul radar folosește 206 s în mediană și 251 s cel mult, din 300.
- O copie a stării producției are **1 019 MB comprimat**. Se păstrează ultimele 3–4, dintr-o limită gratuită de 10 GB, deci extinderea nu are loc în aceeași memorie.
- Site-ul are 332 MB din limita de 1 GB a GitHub Pages.

### Estimarea de pornire

Mărimile unitare sunt măsurate. Numărul de câmpuri și păstrarea sunt **ipoteze**, de verificat.

|Clasă|Ipoteză|Scris pe zi|Păstrat pe site|
|---|---|---|---|
|Cumule 3, 6, 12, 48, 72 h|5 × 24 h × cel mult 0,35 MB|42 MB|42 MB|
|Istoric radar 24 h|289 de cadre|230 MB|230 MB|
|ALADIN|10–20 de câmpuri × 2,8 MB × 4 rulări|112–224 MB|56–112 MB|
|ICON-EU|10–20 × 1,4 MB × 4|56–112 MB|28–56 MB|
|ECMWF|15 × 10 kB × 2|sub 1 MB|sub 1 MB|
|Vârful norilor|0,84 MB la 30, respectiv 10 min|40–121 MB|40–121 MB|
|Instabilitate, H40B, fulgere|la 10 min|circa 20 MB|circa 20 MB|
|**Total nou**||**0,5–0,75 GB**|**0,42–0,58 GB**|
|**Cu site-ul actual**|||**0,75–0,91 GB din 1 GB**|

Concluzie provizorie: pe GitHub Pages extinderea încape la limită, fără istoric. Arhiva de peste câteva zile merge pe E:.

## 3. Unde stau datele, la cost zero

Decizia proprietarului, 27.12, ora 15:33: **0 € pe lună**. Bugetul de 3 € este retras. Fără domeniu, fără servicii cu plată.

|Loc|Rol|Limită|
|---|---|---|
|GitHub Pages|site-ul public și ultimele hărți|1 GB, orientativ 100 GB trafic pe lună|
|GitHub Actions|calcule|gratuit la depozite publice, pe rulatoarele standard|
|Memoria cache Actions|numai starea de lucru; **nu este arhivă**|10 GB pe depozit, se șterge după 7 zile fără folosire|
|Artefacte Actions|copii temporare, până ajung pe E:|expiră după cel mult 90 de zile|
|Cloudflare Pages|rezervă numai pentru interfață|500 de publicări pe lună, deci nu poate urma radarul de 5 minute|
|**Partiția E: a laptopului**|**arhiva pe termen lung**|100 GB, cu minimum 20 GB liberi|
|Cloudflare R2|rezervă, **neactivat**|7/8/9 GB din 10 GB gratuiți|

### Poate R2 să rămână sigur la zero?

**Nu se poate garanta acum, deci rămâne neactivat.** Verificat la 27.12.2026:

- Alertele de buget Cloudflare numai anunță; nu opresc consumul ([documentația](https://developers.cloudflare.com/billing/manage/budget-alerts/)).
- Limita fixă de cheltuieli, cu oprire automată, este documentată pentru Workers și Durable Objects. Nu am găsit R2 pe listă ([aceeași pagină](https://developers.cloudflare.com/billing/manage/budget-alerts/)).
- Codul nostru poate opri scrierile la 9 GB. Nu poate opri citirile publice, care se facturează peste 10 milioane pe lună. O singură scriere peste 1 milion costă 4,50 $.

R2 s-ar putea folosi cu cost practic zero numai **fără adresă publică**, ca a doua copie a datelor protejate. Condiția: limită fixă pentru R2 sau acordul proprietarului pentru riscul rămas.

Praguri în cod, dacă va fi aprobat: 7 GB avertizare, 8 GB curățare până la 7 GB, 9 GB refuz înainte de trimitere. Operațiuni: scrieri 600 000 avertizare, 800 000 restrângere, 950 000 oprire; citiri 5, 8 și 9 milioane.

### Partiția E:

|Situație|Ce se întâmplă|
|---|---|
|80 GB|avertizare|
|90 GB|curățare controlată, până sub 80 GB, cu lista aprobată|
|100 GB|scrierea se refuză înainte de transfer|
|ar rămâne sub 20 GB liberi|scrierea se refuză înainte de transfer, oricât ar ocupa arhiva|

Socoteala cuprinde și fișierele `.part`. 1 GB = 10⁹ octeți. Dacă partiția lipsește sau spațiul nu se poate citi, nu se scrie nimic.

Laptopul nu trebuie ținut deschis permanent. Colectarea rulează pe GitHub; la pornire, laptopul aduce ce lipsește. Ce expiră înainte se notează ca gol, nu se completează.

### Programul de copiere pe E:

`arhiva-e/`, pornit cu `porneste.cmd`. Fără comenzi de ștergere. După corecțiile B44-P1…P4:

- **Registru permanent** (`REGISTRU.json`), înlocuit atomic, cu varianta dinainte alături. Un artefact expirat sau dispărut de pe GitHub rămâne în registru. Stările de pe GitHub și de pe disc sunt separate; un exemplar pierdut apare ca gol.
- **O singură pornire pe partiție.** Spațiul se verifică înaintea fiecărei scrieri și în timpul transferului, cu 32 MB rezervați pentru registru. Pragurile se pot numai înăspri. Legăturile (junction, symlink) și căile din afara arhivei sunt refuzate.
- **Reluare reală** de la octetul ajuns; rezultatul se acceptă numai după SHA-256 pe tot fișierul.
- **Ordinea este după expirare.** O dublură se sare numai pe ID și numai dacă exemplarul ei este deja pe E:, bun.
- **Trei stări diferite:** SHA exterior, manifest intern, restaurare. `-Restaurare` probează revenirea; `-Suport2` face al doilea exemplar, pe alt disc.

Runda finală (B44-P5…P7):

- **Al doilea suport** înseamnă alt disc **fizic**, după identitatea din Windows. Se refuză altă partiție a aceluiași disc, un disc virtual, un disc fără identitate. Minimum 5 GB rămân liberi pe el. Ambele partiții sunt blocate cât timp se scrie.
- **Confirmările sunt valabile numai în rularea care le-a făcut.** Restaurarea sau copierea nereușită dă cod 1.
- **`DOVADA_STERGERE.json`:** după ce termină, programul recitește exemplarele păstrate de pe ambele discuri. Valabilă 24 h; orice pornire nouă o anulează. Nu este o autorizare.
- **Spațiul se măsoară înaintea fiecărui bloc** de cel mult 1 MB, cu 32 MB rezervați pentru registru. Temporarele restaurării intră în aceeași rezervă. Programul nu poate opri alte programe să ocupe discul; se oprește el.
- **Inventarul GitHub** se acceptă numai complet și cu toate identitățile valide; altfel nu se scrie nimic.
- **`asteptate.json`**, cu suma fixată în program: 70 de artefacte. Ce lipsește și de pe laptop, și de pe GitHub apare ca gol, cod 1. Pentru cele 10 exemplare din pachetul 17983747806 păstrează legătura ID → fișier din pachet, ca să poată fi dovedite după expirare.

Pașii pentru laptop: `arhiva-e/CITESTE.txt`.

### Retenția pe termen lung

|Clasă|Regulă|
|---|---|
|orele originale, episoade, validare, evaluare, manifeste, originale, copii de restaurare|nu se propun niciodată|
|copii complete|ultimele 2 fișiere și ultimele 2 conținuturi distincte nu apar în nicio listă; o copie mai veche numai la 90 GB și cu dovezi din ultimele 24 h: restaurare, alt exemplar pe alt disc fizic, fiecare fișier unic păstrat dublu; o dublură a ei numai cu acord|
|derivate|numai cu dovada refacerii identice: algoritm la commit fix, mediu, toate dependențele în arhivă|
|temporare|după 7 zile|
|`.part`|după 48 h de la ultima modificare și numai dacă este declarat inactiv; altfel nu apare în nicio listă|
|dubluri|rămâne un exemplar din mulțimea **finală**; dacă unul este protejat, numai cu acord|
|un rând sau metadate nevalide, inventar incomplet|niciun plan și zero octeți liberi declarați|

`retentie_locala.py`, ramura `retentie-stocare`, commit `15db12745fedb2d5435186fcdfc144c163ba3095`, **numai simulare**; rezultatul nu este o listă autorizată. 94 de teste trec (52139291337), inclusiv 3 000 de inventare aleatoare și 6 000 cu metadate stricate.

Cumulele nu se mai arhivează pe termen lung dacă refacerea lor din ore este probată identică pentru versiunea respectivă a codului.

## 4. Cum se izolează proba

- **Depozit nou, public**, de exemplu `nowcast-proba`. Motivul: programările GitHub pornesc numai de pe ramura principală, iar în depozitul actual nu punem nimic pe `main`. Rulările publice sunt gratuite.
- Nicio legătură cu depozitul actual: fără drepturi de scriere, fără starea lui, fără grupul lui `concurrency`. Citește numai surse publice.
- Cel mult **2 joburi simultan**, 20 de minute fiecare. Limita contului este comună cu producția.
- Descărcare de cel mult **8 GB pe zi**; la depășire, proba se oprește singură până a doua zi.
- Nicio pagină publică. Rezultatele: un rând de măsurători pe rulare, plus un eșantion de fișiere în artefacte șterse după o zi, sub 400 MB (gratuit: 500 MB).
- Fără chei la început. Sursele EUMETSAT cu cheie intră numai dacă proprietarul adaugă secretul în noul depozit.
- Se oprește definitiv după 7 zile sau imediat, dintr-o singură variabilă.

## 5. Ce se rulează

Reprezentanți pentru fiecare clasă, din care se calculează toate cele 134 de produse. Un produs fără reprezentant măsurat rămâne „nedimensionat”, nu se extrapolează.

|Reprezentant|Produse acoperite|Frecvență|Descărcare pe zi|
|---|---|---|---|
|ALADIN: precipitații, rafală, CAPE|13 ALADIN|4 rulări|circa 1 GB|
|ICON-EU: precipitații, rafală|10 ICON, 1 EPS prin raport de mărime, confirmat separat|4 rulări|circa 0,3 GB|
|ECMWF: 5 câmpuri|9 IFS, 1 ENS|2 rulări|circa 0,1 GB|
|ALARO ANM, modelele IMGW: numai prezența și mărimea|7|la fiecare rulare|sub 0,1 GB|
|H40B, OPERA, EUMETView (o imagine)|satelit și control|la 30 min|circa 0,2 GB|
|Radar ANM: un volum complet, 7 radare|9 produse radar|la 30 min|circa 1,1 GB|
|Stații și avertizări|19|la 1 h|sub 0,1 GB|
|Cumule 1–72 h, din ore **sintetice** cu grila reală|cumulele|la 1 h|0|
|Data Store: vârful norilor, instabilitate, fulgere (opțional, cu cheie)|5|la 1 h|circa 2,4 GB|
|Citirea manifestului prin CDN real|toate|la 30 min|sub 0,1 GB|

Cumulele folosesc ore sintetice fiindcă orele reale există numai în starea producției, iar colectarea lor nu este aprobată.

## 6. Ce se scrie la fiecare rulare

Ora programată și ora reală a pornirii; commit și ID; sursa, ora datelor și întârzierea; cereri, octeți, coduri de eroare; secunde de descărcare și de prelucrare; memorie maximă; mărimea rezultatului; numărul de obiecte și operațiunile de clasa A și B pe care le-ar consuma; SHA-256; motivul opririi.

În paralel, numai prin citire: durata joburilor de producție și golurile din `frames.js`.

## 7. Oprire imediată

- un gol nou de peste 10 minute în radarul public, în timpul probei;
- mediana jobului radar crește cu peste 10 % față de cele 24 h dinaintea probei;
- o sursă cere reducerea cererilor (429) de două ori la rând: se oprește numai acea sursă;
- 8 GB descărcați într-o zi;
- orice scriere în afara depozitului de probă.

## 8. Decizia, la final

|Rezultat|Propunere|
|---|---|
|site total sub 0,7 GB, eșecuri sub 2 %|al doilea depozit GitHub Pages, cost 0|
|0,7–1 GB|mai puțin istoric pe site; istoricul rămâne pe E:|
|peste 1 GB|se împart produsele pe două depozite Pages sau se reduce frecvența; toate cele 134 rămân în obiectiv|
|întârzieri la pornire de peste 10 min în peste 5 % din cazuri|frecvență mai mică sau altă oră de pornire; fără server|
|un produs depășește bugetul|se reduce frecvența sau numărul de câmpuri; produsul rămâne în obiectiv|

Raportul va avea mediană, p95 și maxim pe fiecare reprezentant, numărul de rulări și produsele rămase nedimensionate. Șapte zile de iarnă nu arată mărimile din episoadele convective; acestea se măsoară din nou vara.

## 9. Inventarul și curățarea

Lista completă, pe fiecare artefact: `inventar/LISTA_ARTEFACTE.csv`. Dovezi: rulările 52116720340 și 52118903184, numai citire.

### Ce ocupă spațiu în Actions, `harti-observatii`, 27.12, ora 15:40

|Ce|Bucăți|Octeți|Ce s-a verificat|
|---|---|---|---|
|copii complete|5|10 879 309 961|toate se restaurează|
|pachete github-pages|30|9 070 612 574|expiră singure în 24 h; nu se ating|
|copii de evaluare|29|193 270 217|toate întregi|
|banca de test radar|6 + 2 rezultate|264 371 788|validare; **expiră la 12–13 ianuarie**|
|restul|24|125 621 776|arhive de episoade, WIS2, dovezi, capturi|
|**total**|**96**|**20 533 186 316**||

`harti-meteo` nu are artefacte. Numărul pachetelor github-pages se schimbă la fiecare publicare.

**Memoria cache nu a putut fi inventariată:** accesul este refuzat atât sesiunii Claude, cât și conectorului ChatGPT. Proprietarul o vede la „Actions → Caches”. Nu se șterge nimic de acolo: este starea radarului.

### Orele care nu mai există în arhiva activă (B44-D1)

Arhiva activă păstrează circa 12 zile. Orele mai vechi existau numai în copii.

- **Arhivă permanentă:** ramura `arhiva-ore`, commit `4ffc8e5445df8d3983e745646e560f6dda593591`: 51 454 de ore-stație, 12–27 decembrie, circa 0,4 MB. Nu expiră și nu alimentează site-ul. Conține și cele 10 822 de înregistrări semnalate; la ora scrierii lipseau din arhiva activă 11 140, fiindcă fereastra înaintează.
- **Egalitatea valorilor:** la toate cele cinci copii complete, fiecare rând este identic cu cel din copiile de evaluare, pe toate coloanele: 0 diferite, 0 absente. Între toate cele 36 de surse: nicio oră cu două variante.
- **Ploaia la cele 11 140:** 9 248 zero măsurat, 1 057 pozitivă, 835 lipsă. Lipsa rămâne lipsă.
- **Verificare:** arhiva, citită înapoi de pe ramură, a fost comparată din nou cu toate sursele: 1 411 828 de rânduri, 0 neregăsite sau diferite (rularea 52133978550).
- Precizare: „9 989 cu ploaie” din raportul anterior însemna valoare cunoscută, nu ploaie pozitivă.

Următoarea completare: 4 ianuarie.

### Copiile complete

|Artefact|Rulare|Octeți|SHA-256 GitHub|Restaurare|Pe E:|Decizie|
|---|---|---|---|---|---|---|
|17850171253|51789159294|2 544 441 759|`590075bbb484fa5cd52ae88316bfb8cafe758a90c24331f1bd851ed34a93efe5`|da|neverificat|KEEP|
|17880928976|51870406933|2 164 580 764|`1ef1a25d10be9adabae851c15b404703f2a63f60ebef133c6b016f929e1dba3c`|da|neverificat|KEEP|
|17909168891|51942404044|2 076 227 469|`6bd56ed92f098b86d6f4280a764105e6574e975c40b9a74dd1200bc88b3fece3`|da|neverificat|KEEP|
|17915543818|51959124825|1 920 625 891|`f66e7dfc6231cff01456f1abdeff21ff06e50d518596e867f978c86d87f4279e`|da|neverificat|KEEP|
|17922561889|51975218511|2 173 434 078|`450b1afb722a05bb589391e6e02089f1767baefd374eab724a4774e9ec067377`|da|neverificat|KEEP|

„Restaurare: da” înseamnă, la fiecare: suma arhivei și manifestul intern corecte, 4 166–4 461 de fișiere identice, codul și paginile ambelor depozite refăcute identic, iar verificarea evaluării trecută.

17850171253 și 17880928976 sunt folosite direct de probele WIS2 (`integral_wis2.yml`, `izolare_wis2.yml`, `meteo3.yml`). După retragerea lor, acele probe nu se mai pot repeta de pe GitHub.

### Ștergerea aprobată de proprietar la 27.12, ora 17:14

Șapte artefacte, 30 130 054 B: 17835077627, 17917533330, 17918866233, 17919248985, 17844053709, 17845452254, 17848466970. **Condiția:** numai după salvarea și verificarea exemplarelor păstrate, conform auditului: pe E: și pe al doilea suport. Laptopul nu este disponibil, deci **condiția nu este îndeplinită și nu s-a șters nimic**. Cele trei capturi expiră singure la 28.12.

17867643365 (36 de capturi unice) și toate cele cinci copii complete rămân.

**Exemplare care ar fi expirat:** 17848242488 (28.12), 17867643365 (8.01), `banca-*` și `rezultat` (12–13.01) au fost copiate neschimbate, cu ZIP-ul original, în artefactul 17983747806, valabil până la 27.03.2027 (rularea 52128781953).

### Ordinea

1. Proprietarul rulează programul pe laptop: aducere, `-Restaurare`, `-Suport2`.
2. Trimite `INVENTAR.csv`; ChatGPT confirmă exemplarele păstrate.
3. Se șterg numai cele 7 ID-uri, nu rulările și nici jurnalele. Se verifică înainte și după.

## 10. Aprobări

Date de proprietar la 27.12: crearea depozitului de probă, pornirea probei, inventarierea și mutarea copiilor pe E:.

Încă necesare: opțional, cheia EUMETSAT ca secret în depozitul de probă; după raport și auditul final, orice activare în producție.

Surse: [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits), [GitHub Actions](https://docs.github.com/en/billing/concepts/product-billing/github-actions), [Cloudflare Pages](https://developers.cloudflare.com/pages/platform/limits/), [Cloudflare R2](https://developers.cloudflare.com/r2/pricing/), [alerte și limite Cloudflare](https://developers.cloudflare.com/billing/manage/budget-alerts/).
