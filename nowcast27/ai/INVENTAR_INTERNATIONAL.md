# Soluțiile internaționale, inventar la 31.12.2026

„Demonstrat” înseamnă rulat de noi. Restul vine din documentația sau codul autorilor.

|Soluție|Ce este|Orizont propriu|Cod / ponderi|Stare|
|---|---|---|---|---|
|IRENE|rețea pe radar, 10 membri|+60|BSD-2 / publice|demonstrat pe radar ANM; 13 zile inferate|
|DGMR|rețea generativă pe radar|+90|Apache-2.0 / publice|demonstrat; 13 zile inferate; 12,5 GB|
|RainNet|rețea pe radar|+60|MIT / publice|demonstrat pe un caz|
|**NowcastNet**|evoluție fizică și rețea generativă, 9 cadre la 10 min|**+200**|Apache-2.0 la PaddleScience / publice; licența ponderilor nu este scrisă pe pagină|adaptor scris, proba pregătită|
|**STEPS cu model** (pySTEPS-BE)|amestec pe scări, ponderi după performanță|+6 h|BSD-3 / nu are|adaptor scris și testat pe câmpuri construite; proba pregătită|
|EF4INCA (Austria)|transformer pe radar, satelit, fulgere, CAPE, relief|+90|GPL-3.0 / CC BY-**NC** 4.0|proba pregătită|
|MW-Nowcast (Microsoft)|ansamblu generativ pe radar, 256×256 km la 2 km|**+6 h**|publicat pe GitHub; ponderile SUA, 1,2 GB|se citesc întâi codul și licența|
|StormScope Meteosat EU (NVIDIA)|evoluția a 16 canale FCI, pas de 10 min|autoregresiv|OpenMDW 1.1 / publice|neprobat; autorii l-au testat pe H100, B200 și B300, noi nu avem placă grafică|
|Global MetNet|satelit și model, 5 km|+12 h|cod da, ponderi **nu**; prognoze în Earth Engine|acces neacordat|
|INLINE (FMI, UPC, ECMWF)|SimVP pe OPERA, calibrare, ansamblu|+3 h, 2 km|cod și ponderi negăsite|platformă cu autentificare; autorii scriu că nu prevede nașterea celulelor|
|NWC SAF GEO v2025|CI, RDT-CW, CRR, CMIC din FCI|–|gratuit, licență semnată; nu se redistribuie|cererea este a proprietarului|
|SCENE, MERGE, RainGRS (IMGW)|extrapolare; contopire cu modelul; estimare radar–satelit–pluviometre|–|cod negăsit|numai metoda publicată|

## P1. STEPS cu model: a fost deja testat?

**Nu.** În `banc_0_3.py` s-au judecat S-PROG, ANVIL și STEPS **fără model** (`steps_med`), toate respinse. Portalul are o contopire proprie, liniară, după termen. `pysteps.blending.steps.forecast` nu a fost rulat niciodată aici. Diferența de metodă: fiecare scară primește ponderea ei, după cât de bine se potrivește modelul cu radarul la emitere, iar ploaia modelului are propriul câmp de deplasare.

Ce ploaie de model există pentru vara 2026, cu ora publicării:

|Model cerut|Vara 2026|Consecință|
|---|---|---|
|ALARO-4 ANM|nu|numai prospectiv|
|AROME și ALARO IMGW|nu|numai prospectiv|
|ALADIN 2,3 km|numai puncte la Galați|câmpul nu mai este în arhiva publică (90 de zile)|
|ECMWF 9 km|numai puncte la Galați|la fel|
|ECMWF 0,25°|da, la 3 ore|prea rar în timp; rezervă|
|**ICON-EU, 7 km**|**da, orar, validat**|**singurul folosit la proba de vară**|

Pe vară se poate judeca deci **metoda**, cu ICON-EU, nu contribuția ALARO sau AROME. Contribuția lor se judecă pe ce se strânge de acum înainte.

**Limită găsită înaintea probei**, pe câmpuri construite (`test_steps_model.py`): cu ponderile „bps”, implicite, o celulă care există numai în model, lângă un ecou radar persistent, **nu** apare în prognoză nici la +120. Cu „spn” apare între +60 și +150, apoi dispare. Metoda nu promite deci inițiere. Pagina belgiană nu precizează ce ponderi folosește. Proba ia varianta implicită; nu se alege alta după scor.

## P2. EF4INCA: se poate aduce în România fără antrenare?

|Intrare|Austria|La noi|
|---|---|---|
|precipitații INCA și radar, 1 km, 5 min, 19 cadre|două câmpuri diferite|unul singur, radarul ANM, pus în ambele|
|SEVIRI 6,2; 7,3; 8,7; 10,8 µm, 5 min|scanare rapidă|FCI la 10 minute, alt senzor; canalele brute nu au putut fi citite încă|
|fulgere, 5 min, 1 km|numărul descărcărilor pe pixel|LI din satelit, altă sensibilitate|
|CAPE INCA|media 41 J/kg|altă definiție|
|relief, latitudine, longitudine|longitudinea medie 12,9°, abaterea 2,7°|Galațiul este la **5,6 abateri** spre est, mult în afara învățării|

Concluzie provizorie: exemplul autorilor se poate reproduce; aducerea la noi cere cel puțin reglare fină, iar licența ponderilor este necomercială. Relieful lipsește probabil din setul demonstrativ; proba o spune.

## P5. StormScope

Punct tare: autorii au învățat pe noiembrie 2024 – mai 2026, deci iulie–august 2026 este în afara învățării. Puncte slabe: cere 16 canale FCI în 6 pași și plăci grafice pe care nu le avem gratuit; rețeaua europeană are 306 milioane de parametri pe 1120×2432 pixeli. Prevede nori, nu ploaie. Nu se pornește nimic până nu se măsoară pe o fereastră mică.
