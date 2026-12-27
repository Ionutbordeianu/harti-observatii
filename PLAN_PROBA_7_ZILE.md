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
|**Cloudflare R2**|10 GB, 1 mil. scrieri, 10 mil. citiri, trafic gratuit|0,015 $ pe GB pe lună|hărți și istoric public|**adresa gratuită `r2.dev` nu este pentru producție; trebuie domeniu propriu**|
|**Backblaze B2**|10 GB, trafic de 3 ori cât stocarea|6,95 $ pe TB pe lună; 0,01 $ pe GB trafic|arhivă de episoade, copie de siguranță|traficul public depășește ușor limita, fără CDN|
|**Hetzner Object Storage**|nimic|6,49 € pe lună, 1 TB și 1 TB trafic|arhivă mare, preț fix|un singur centru de date|
|**Server Hetzner CX23**|nimic|5,99 € pe lună, 40 GB, 20 TB trafic|calcul la ore exacte|administrare și actualizări în sarcina noastră; disponibilitatea variază|

Cost lunar estimat al stocării, calculat din prețurile de mai sus:

|Arhivă păstrată|R2|B2|Hetzner|
|---|---|---|---|
|10 GB|0|0|6,49 €|
|100 GB|1,35 $|0,63 $|6,49 €|
|500 GB|7,35 $|3,41 $|6,49 €|

La R2 se adaugă domeniul, dacă nu există deja unul; prețul lui nu a fost verificat.

**Ordinea propusă, dacă proba confirmă estimarea:** întâi al doilea depozit cu GitHub Pages, gratuit; apoi R2, numai dacă arhiva trebuie să fie publică; B2 pentru arhiva care nu se servește public. Un server numai dacă GitHub Actions nu poate ține orele.

### Bugetul proprietarului: cel mult 3 € pe lună

Comunicat la 27.12. Este o limită de cost, nu aprobarea unui serviciu anume; contractarea se aprobă separat, după raportul probei.

- **Intră în buget:** al doilea depozit GitHub (0); R2 cu cel mult 100 GB (circa 1,35 $), plus domeniul, al cărui preț trebuie verificat; B2 cu 100 GB (circa 0,63 $).
- **Nu intră:** Hetzner Object Storage (6,49 €) și serverul CX23 (5,99 €). Dacă GitHub Actions nu ține orele, se reduce frecvența produselor, nu se ia server.
- **Prag tehnic propus:** 100 GB. La 80 GB se anunță proprietarul; la 100 GB scrierea se oprește și se șterg întâi datele cele mai vechi, după o regulă aprobată. La 15–22 GB pe lună, 100 GB înseamnă circa 4,5–6,5 luni de istoric.
- Prețurile sunt fără TVA. Nu s-a verificat dacă furnizorii au o limită automată de cheltuieli, deci limita se aplică în codul nostru.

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

Ora programată și ora reală a pornirii; commit și ID; sursa, ora datelor și întârzierea; cereri, octeți, coduri de eroare; secunde de descărcare și de prelucrare; memorie maximă; mărimea rezultatului; SHA-256; motivul opririi.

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
|întârzieri la pornire de peste 10 min în peste 5 % din cazuri|server mic pentru produsele cu oră fixă|
|un produs depășește bugetul|se reduce frecvența sau numărul de câmpuri; produsul rămâne în obiectiv|

Raportul va avea mediană, p95 și maxim pe fiecare reprezentant, numărul de rulări și produsele rămase nedimensionate. Șapte zile de iarnă nu arată mărimile din episoadele convective; acestea se măsoară din nou vara.

## 9. Aprobări necesare de la proprietar

1. Crearea depozitului de probă.
2. Pornirea probei, cu bugetele de mai sus.
3. Opțional, cheia EUMETSAT ca secret în noul depozit.
4. Separat, după raport: orice serviciu nou, gratuit sau cu plată.

Până la fiecare aprobare nu se creează și nu se pornește nimic.

Surse pentru prețuri și limite: [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits), [GitHub Actions](https://docs.github.com/en/billing/concepts/product-billing/github-actions), [Cloudflare Pages](https://developers.cloudflare.com/pages/platform/limits/), [Cloudflare R2](https://developers.cloudflare.com/r2/pricing/), [R2, adrese publice](https://developers.cloudflare.com/r2/buckets/public-buckets/), [Backblaze B2](https://www.backblaze.com/cloud-storage/pricing), Hetzner: [prezentare din noiembrie 2026](https://betterstack.com/community/guides/web-servers/hetzner-cloud-review/) (sursă terță; prețul oficial se verifică înainte de decizie).
