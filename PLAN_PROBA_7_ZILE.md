# Proba de șapte zile: dimensionarea infrastructurii

27.12.2026. **Numai plan.** Nimic nu este pornit, creat sau contractat. Obiectivul celor 134 de produse rămâne neschimbat.

## 1. Ce trebuie să aflăm

1. Cât durează, cât descarcă și cât ocupă fiecare **clasă** de produse, în medie și în cel mai rău caz.
2. Cât de des lipsesc sursele.
3. Dacă extinderea poate rula fără să atingă radarul de 5 minute.
4. Ce soluție de stocare ajunge pentru toate produsele și cât costă.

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

Concluzie provizorie: pe GitHub Pages extinderea încape la limită, fără istoric. Orice arhivă de peste câteva zile cere altă stocare (15–22 GB pe lună).

## 3. Soluțiile de stocare

Prețuri citite la 27.12.2026, fără TVA; se recitesc înaintea oricărei decizii.

|Soluție|Gratuit|Peste limită|Potrivită pentru|Limitare importantă|
|---|---|---|---|---|
|**GitHub Pages**, site actual|1 GB, 100 GB trafic pe lună (orientativ)|nu se extinde|interfața, ultimele hărți|1 GB fix; interzis scopul comercial|
|**GitHub Pages, al doilea depozit**|încă 1 GB|nu se extinde|produsele noi, separate de radar|aceleași limite; altă adresă|
|**GitHub Actions cache**|10 GB pe depozit, șters după 7 zile de nefolosire|circa 0,07 $ pe GB pe lună|starea de lucru|nu este arhivă; poate fi evacuată|
|**Cloudflare Pages**|500 de publicări pe lună, 20 000 de fișiere|abonament|numai interfața|la 5 min ar trebui 8 640 de publicări|
|**Cloudflare R2**|10 GB, 1 mil. scrieri, 10 mil. citiri, trafic gratuit|0,0185 $ pe GB pe lună, la abonamentele noi din 01.01.2027|hărți și istoric public|**adresa gratuită `r2.dev` nu este pentru producție; trebuie domeniu propriu**|
|**Backblaze B2**|10 GB, trafic de 3 ori cât stocarea|6,95 $ pe TB pe lună; 0,01 $ pe GB trafic|arhivă de episoade, copie de siguranță|traficul public depășește ușor limita, fără CDN|

Soluțiile Hetzner (stocare 6,49 €, server 5,99 € pe lună) au fost eliminate: depășesc bugetul aprobat.

Cost lunar estimat al stocării, calculat din prețurile de mai sus:

|Arhivă păstrată|R2, tariful din 2027|B2|
|---|---|---|
|10 GB|0|0|
|50 GB|0,74 $|0,28 $|
|60 GB|0,93 $|0,35 $|
|70 GB|1,11 $|0,42 $|

La R2 se adaugă domeniul, dacă nu există deja unul: `.ro` 12 € + TVA pe an, direct la RoTLD, sau `.com` 11,17 $ pe an la Cloudflare Registrar, înaintea taxelor. Un abonament R2 pornit înainte de 01.01.2027 ar păstra 0,015 $ numai până la 15.03.2027; nu este un motiv de grabă.

**Ordinea propusă, dacă proba confirmă estimarea:** întâi al doilea depozit cu GitHub Pages, gratuit; apoi R2, numai dacă arhiva trebuie să fie publică; B2 pentru arhiva care nu se servește public. Dacă GitHub Actions nu poate ține orele, se reduce frecvența produselor.

### Decizia proprietarului, 27.12: arhiva pe laptop

**Varianta principală:** GitHub păstrează hărțile recente, iar laptopul proprietarului păstrează istoricul. Cost de abonament: 0; nu este necesar un domeniu. **R2 rămâne rezervă**, numai dacă istoricul lung trebuie să fie public; secțiunile despre R2 de mai jos se aplică numai atunci.

- Colectarea rulează pe GitHub și nu depinde de laptop. Laptopul numai **citește** fișiere publice, fără chei și fără drept de scriere.
- La pornire descarcă ce lipsește, verifică SHA-256 din manifest și reia o descărcare întreruptă. Un fișier greșit nu înlocuiește unul bun.
- **Fereastra de recuperare** (estimare, la 1 GB): 1–2 zile pentru toate produsele; circa 20 de zile pentru ore și cumule, dacă au spațiul numai pentru ele. Propunere: orele, cumulele, episoadele și validarea au loc rezervat separat, ca o zi fără laptop să nu le atingă.
- Ce expiră înainte de descărcare se notează ca **gol**, cu interval; nu se completează și nu se ascunde.
- Laptopul arată data ultimei descărcări reușite și avertizează după 24 h.
- Spațiu: circa 50 GB în primul an. Datele protejate se copiază și pe un disc extern; fără a doua copie, defectarea discului pierde arhiva.
- Laptopul nu servește date publicului și nu rulează nimic operațional.

Programul de descărcare **nu este scris**. Se scrie și se testează după proba de 7 zile, pe mărimile reale. Teste necesare: laptop oprit câteva zile, conexiune întreruptă, disc plin, fișier corupt, fereastră depășită.

### Bugetul proprietarului: cel mult 3 € pe lună, în total

Este o limită de cost, nu aprobarea unui serviciu. Contractarea se aprobă separat, după raportul probei.

Costul lunar al R2, calculat prudent: lună de 31 de zile, TVA 21 % la toate, domeniul împărțit la 12, **1 $ socotit drept 1 €**:

|Ocupare|cu `.ro`|cu `.com`|
|---|---|---|
|50 GB|2,16 €|2,07 €|
|60 GB|2,38 €|2,30 €|
|70 GB|**2,63 €**|**2,54 €**|

Domeniul se plătește însă o dată pe an: circa 14,5 € cu TVA într-o singură lună. Bugetul este respectat ca medie, nu în luna plății; proprietarul trebuie să confirme că acceptă aceasta. Tratamentul TVA pentru PFA nu a fost verificat.

### Praguri de capacitate

|Prag|Ce se întâmplă|
|---|---|
|50 GB|avertizare către proprietar|
|60 GB|curățare controlată, până la 55 GB, cel mult 500 de ștergeri pe rulare|
|70 GB|orice scriere care ar depăși se refuză **înainte** de trimitere|

- Între 69 și 70 GB scriu numai clasele protejate. Altfel, un depozit plin ar împiedica manifestul și corecțiile.
- R2 facturează media vârfurilor zilnice. Curățarea nu scade costul zilelor deja trecute, deci pragul contează la fiecare scriere.
- 1 GB = 10⁹ octeți.

### Retenție diferențiată

|Clasă|Protejată|Expiră normal|La 60 GB se poate șterge după|
|---|---|---|---|
|manifeste și tot ce folosesc|da|nu|niciodată|
|ore de precipitații și cumule|da|nu|niciodată|
|episoade importante|da|nu|niciodată|
|date de validare|da|nu|niciodată|
|istoric radar|nu|60 de zile|14 zile|
|satelit|nu|30 de zile|7 zile|
|modele|nu|14 zile|3 zile|

Ordinea la curățare: întâi expiratele, apoi modele, satelit, radar, de la vechi la nou. Un fișier folosit de un manifest păstrat nu se șterge, chiar dacă a expirat. Dacă un manifest nu se poate citi, nu se șterge nimic.

**Cât ar ocupa după un an**, din estimarea de la punctul 2:

|Parte|GB|
|---|---|
|date rotative (radar, satelit, modele)|18–23, constant|
|ore de precipitații|3,1 pe an|
|hărțile cumulelor 3–72 h|15,3 pe an|
|episoade: ipoteză, 20 pe an × 2 zile, radar și cumule|11 pe an|
|**total după un an**|**circa 48–52**|

Datele protejate cresc cu circa 30 GB pe an și nu se șterg singure. În mai puțin de doi ani ar ocupa ele limita, iar curățarea nu ar mai avea ce șterge. **Propunere pentru audit:** pe termen lung se protejează orele, nu hărțile cumulelor, care se recalculează exact din ele. Creșterea scade la circa 14 GB pe an, iar pragul de 50 GB se atinge după circa doi ani. Până la decizie, codul le protejează pe ambele.

### Operațiuni facturabile

**Riscul mare nu este spațiul.** Peste limita gratuită, R2 rotunjește în sus la milion: o singură scriere peste 1 000 000 pe lună costă 4,50 $, mai mult decât tot bugetul.

|Operațiuni|Gratuit pe lună|Avertizare|Restrângere|Oprire|
|---|---|---|---|---|
|Clasa A: scrieri, copieri, **liste**|1 milion|600 000|800 000: scriu numai clasele protejate|950 000: nu mai scrie nimeni|
|Clasa B: citiri|10 milioane|5 milioane|8 milioane: se restrânge accesul|9 milioane: se oprește accesul public|

- Se numără încercările. Și cererile respinse după autentificare se pot factura. Ștergerile sunt gratuite.
- Estimare: circa 2 000 de scrieri pe zi, adică 62 000 pe lună, dacă un câmp de model este un singur fișier pe rulare. Cu un fișier pentru fiecare termen ar fi circa 360 000.
- **Citirile publice nu trec prin codul nostru.** Un val de cereri poate aduce cost fără nicio scriere. Sunt necesare memoria CDN, limitarea cererilor și statistica furnizorului, citită zilnic. Dacă statistica lipsește peste 26 de ore, starea este „necunoscut”, nu „normal”.
- Oprirea accesului public nu este scrisă: cere contul furnizorului. Nu s-a verificat dacă Cloudflare oferă o limită fixă de cheltuieli.

### Codul și testele

`retentie.py`, ramura `retentie-stocare`, commit `cb4b176ecf7d171549ea33b3534600038e1fc0d4`, neconectat la niciun serviciu. 28 de teste noi; împreună cu cele ale PR #43, 72 trec.

|Situație cerută|Rezultat|
|---|---|
|depășirea pragurilor|nivel corect la 50, 60 și 69 GB; scrierea respinsă nu ajunge la depozit și nu consumă operațiuni|
|publicări simultane|4 procese, 160 de încercări a câte 1 GB: intră exact 69, niciodată mai mult|
|întreruperi|scriere fără răspuns: spațiul rămâne rezervat până la verificare; curățare oprită la mijloc: registrul arată mai mult, nu mai puțin|
|eșecul ștergerii|obiectul rămâne socotit; se încearcă altul; alertă|
|lipsa datelor eligibile|nu se forțează nimic; alertă; scrierile se opresc la limită|

Testele folosesc un depozit imitat. Comportamentul real R2 rămâne de verificat după o eventuală aprobare. În proba de 7 zile, modulul rulează numai în umbră: calculează ce ar scrie, ce ar șterge și cât ar costa.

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
|0,7–1 GB sau istoric de peste 7 zile|R2 sau B2, cu buget stabilit de proprietar|
|întârzieri la pornire de peste 10 min în peste 5 % din cazuri|frecvență mai mică sau altă oră de pornire; fără server|
|un produs depășește bugetul|se reduce frecvența sau numărul de câmpuri; produsul rămâne în obiectiv|

Raportul va avea mediană, p95 și maxim pe fiecare reprezentant, numărul de rulări și produsele rămase nedimensionate. Șapte zile de iarnă nu arată mărimile din episoadele convective; acestea se măsoară din nou vara.

## 9. Aprobări necesare de la proprietar

1. Crearea depozitului de probă.
2. Pornirea probei, cu bugetele de mai sus.
3. Opțional, cheia EUMETSAT ca secret în noul depozit.
4. Separat, după raport: orice serviciu nou, gratuit sau cu plată.

Până la fiecare aprobare nu se creează și nu se pornește nimic.

Surse pentru prețuri și limite: [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits), [GitHub Actions](https://docs.github.com/en/billing/concepts/product-billing/github-actions), [Cloudflare Pages](https://developers.cloudflare.com/pages/platform/limits/), [Cloudflare R2](https://developers.cloudflare.com/r2/pricing/), [R2, adrese publice](https://developers.cloudflare.com/r2/buckets/public-buckets/), [Backblaze B2](https://www.backblaze.com/cloud-storage/pricing), [RoTLD](https://forms.rotld.ro/register_domain/). Prețul `.com` la Cloudflare este confirmat numai din surse terțe, de exemplu [aceasta](https://costgoat.com/pricing/cloudflare-domains); cel oficial se vede în cont, înainte de cumpărare.
