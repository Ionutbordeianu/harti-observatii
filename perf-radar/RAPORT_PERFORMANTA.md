# Durata rulărilor, anulările și frecvența reală a imaginilor radar

27.12.2026. Numai citire. Fereastra: **24.12, 06:02 – 27.12, 18:27 UTC (84 h, 1 029 de rulări)**. Producția nu a fost modificată.

## 1. EUMETNET și anulările: legătura este demonstrată

- Până la 26–27.12, serviciul oprit răspundea cu eroare în circa 3 s. Din 27.12, 00:14 UTC, ține conexiunea deschisă: **457 s pierdute la fiecare rulare orară**.
- `produse` acceptă un job activ și unul în așteptare. Orice pornire nouă îl înlocuiește pe cel din așteptare, care apare „anulat” fără să fi pornit.
- Din cele 47 de anulări din 84 h, la **36** jobul activ aștepta EUMETNET; la 11 nu (`cauze.txt`). Cele 36 din fereastra PR #36 sunt alt număr, egal din întâmplare.
- Coada, simulată cu aceleași porniri:

|Situație|Anulări, 84 h|Numai 27.12|
|---|---|---|
|real|47|38|
|simulare, durate reale|45|37|
|fără așteptarea EUMETNET|17|9|
|PR #42: lista stațiilor cel mult 20 s la fiecare adresă|19|11|

EUMETNET explică deci circa trei sferturi din anulările de la 27.12. Restul vine din rulări orare lungi și fără el (`drumuri.py` până la 5–6 minute, plus `obs_harti.py`).

O anulare nu pierde observații: rularea următoare le ia. Se pierde prospețime la produsele secundare.

## 2. Durata radarului: nu vine de la PR #36

- Comparația „189 → 209 s” avea o bază neobișnuit de joasă. În 24–25.12 mediana era deja **210 s**.
- Toată creșterea este într-o singură etapă: corecția intensității cu pluviometrele. Ea lipsea cât timp nu existau pluviometre și a revenit la **activarea WIS2** (26.12, 14:12 UTC). Bilanțul pașilor, pe 231 și 262 de rulări: +13,5 s pe acest traseu (`etapa_wis2.txt`).
- Descărcarea, îmbinarea și publicarea nu s-au schimbat.
- Aria cu precipitații contează puțin: 192 s sub 3 % din zonă, 209–214 s peste.
- Cele mai lungi rulări au etapa de scriere și publicare lungă: mediana 34–38 s, p95 114–128 s. Era la fel și înainte de PR #36; cauza ei nu a fost analizată.

## 3–4. Imaginile radar, după ora volumului ANM

995 de imagini noi publicate. „Vizibil” înseamnă terminarea desfășurării GitHub Pages.

|Mărime (minute)|Mediană|p95|Maxim|>5|>10|>15|
|---|---|---|---|---|---|---|
|interval între orele imaginilor ANM|5,0|5,0|15,0|15|4|0|
|interval între publicări|5,0|6,8|16,6|467|11|4|
|**interval între schimbările vizibile pe site**|**5,0**|**7,3**|**17,1**|476|**18**|**4**|
|vârsta imaginii când apare pe site|12,3|14,0|16,9|toate|toate|14|
|vârsta maximă, chiar înaintea înlocuirii|17,4|19,5|28,9|toate|toate|toate|

- Jumătate dintre intervale depășesc 5 minute cu puțin, fiindcă fluctuează în jurul lui 5; p95 este 7,3.
- **Cele 4 intervale vizibile peste 15 minute sunt din 25–26.12, înainte de PR #36.** În 27.12: maxim 11,6, două peste 10, niciunul peste 15.
- Pe zile: `intervale_vizibile.txt`. Fiecare imagine: `imagini.csv`.
- „Radar la 5 minute” este corect ca frecvență. Nu înseamnă imagine de acum 5 minute: ea are 12 minute când apare și circa 17 chiar înaintea înlocuirii.

## 5. „Instantaneul vechi de 14 minute”

Nu era pe site. Era în verificarea mea: ea a luat starea la 17:52:34 UTC, apoi a așteptat EUMETNET și a citit paginile la 18:06:09, adică 13 min 35 s mai târziu. A doua oară: 18:10:49 și 18:24:10. Controlul compara cadre mai noi cu o stare mai veche. Formularea din raportul precedent a fost neclară.

## 6. PR #38 @ 861ce1a

- **Nu rezolvă** anulările, durata radarului sau așteptarea EUMETNET. Rezolvă altceva: o analiză orară veche, rămasă în uz după ce ora coboară sub 12 perechi pluviometru–radar.
- Teste peste `main` actual: 102 trec. Împreună cu PR #42: fără conflict, 136 trec.
- Nu atinge fișierele evaluării. Poate schimba însă estimarea radar **de bază** a orelor afectate, deci prognozele evaluate de atunci înainte. Este efectul dorit, nu o modificare a comparațiilor existente.
- Riscuri: ștergerea este definitivă pentru acea oră; protecțiile sunt cel puțin 12 stații cu radar și 20 cu temperatură. Costul de timp nu a fost măsurat în producție.
- **Recomandare:** PR #42 întâi, fiindcă rezolvă problema demonstrată; PR #38 separat, după 24 h.

## 7. Izolarea EUMETNET

|Variantă|Efect simulat|Observații|
|---|---|---|
|PR #42, gata și testat|38 → 11 anulări la 27.12|lista ≤ 20 s la fiecare adresă; arhiva rămâne neschimbată la eșec|
|job separat numai pentru EUMETNET|→ 9|cere o predare atomică a răspunsului brut; `obs_harti.py` îl unește cu aceleași reguli de prioritate|
|job separat și `drumuri.py` împărțit|→ 0|ipoteză de calcul, nu un cod probat|

Pentru izolarea completă fără pierderi: jobul separat numai **descarcă** și salvează răspunsul brut, cu oră și SHA-256; unirea, proveniența și evaluarea rămân în fluxul actual. Răspunsul acoperă 24 h, deci o întârziere de câteva ore nu pierde observații. Nu este implementat.

## 8. Comparațiile oficiale

12 964 943 înainte și după, 0 adăugate, 0 dispărute, ponderi identice, în rulările 52147994798 și 52150220031.

## Limite

O singură fereastră de 84 h, cu EUMETNET oprit tot timpul. Ora publicării este din jurnal; ora vizibilă este a desfășurării Pages, fără memoria cache a browserului. Simularea aproximează pornirile cu mediana rulărilor pentru joburile anulate.

## Reproducere

`python aduna.py 2026-12-24T06:00:00 2026-12-27T18:30:00 log`, apoi `analiza.py log`, `cauze.py`, `etapa.py`, `produse.py`, `pagini.py`, `vizibil.py`, `sim42.py`.
