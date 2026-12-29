# De ce ploaia ALARO publicată este mai mică decât la ANM (29.12.2026)

Rulări ALARO: 23–28.12, 00 UTC, câte 78 de ore. Probe: 52469891021 (etapele), 52472805846 (pluviometrele). Cod: `alaro_etape.py`. Numai citire; producția nu s-a schimbat.

## Unde apare pierderea (28.12, media hărții, mm în 78 h)

|Etapa|mm|Diferență|
|---|---|---|
|1. GRIB ANM decodat cu ecCodes, interpolat|3,545|–|
|2. Interpolarea portalului|3,545|0|
|3. Ploaia pe oră|3,545|0|
|4. `refine_fields` (ajustarea după relief)|3,407|**−0,138**|
|5. Rotunjirea la 0,02 mm pe oră|3,385|−0,022|
|6. Fișierul publicat|3,385|0 (identic cu etapa 5)|

Decodorul portalului și ecCodes dau valori identice la toate cele 6 rulări.

## Cauza, demonstrată

`refine_fields` înmulțește ploaia cu `w / netezire(w)`, unde `w` crește spre versanții expuși vântului. Codul presupune că așa se păstrează cantitatea pe zonă. Nu se păstrează:

- la ploaie uniformă de 1 mm, factorul mediu este 0,981 pe hartă și 0,940 în România peste 800 m (28.12);
- 94 % din pierdere vine din media locală a factorului, sub 1; restul, din așezarea ploii;
- numai termenul „vânt pe pantă” o produce (−0,139 mm); termenul de altitudine are +0,002 mm;
- crește cu vântul la 850 hPa: în România, 28.12, −0,9 % sub 8 m/s, −4,2 % la 8–15 m/s, −7,0 % peste 15 m/s.

## Pe rulări (etapa 4 față de 3)

|Rularea|Toată harta|România|România peste 800 m|Galați, 40 km|
|---|---|---|---|---|
|23.12|−1,6 %|−0,6 %|−3,5 %|−0,2 %|
|24.12|−1,4 %|−0,7 %|−3,6 %|−0,1 %|
|25.12|−1,5 %|−0,8 %|−3,5 %|−0,2 %|
|26.12|−2,6 %|−2,7 %|−6,4 %|−0,4 %|
|27.12|−3,3 %|−3,7 %|−7,5 %|−0,3 %|
|28.12|−3,9 %|−4,3 %|−7,4 %|0,0 %|

**Galați** nu este afectat de ajustarea după relief. Acolo contează numai rotunjirea, și numai la ploaie foarte slabă: 28.12, 0,08 mm în 78 h devin 0,02 mm.

## Maximele: 39,5 față de 52,9 mm

Nu este același punct. 39,5 mm era în Ucraina (48,17 N, 24,01 E). 52,9 mm este în Făgăraș (45,59 N, 24,55 E, 1 986 m), unde ALARO dă 37,1 mm, iar ajustarea adaugă 43 %. Pe 15 km în jur, media scade însă de la 18,9 la 17,7 mm. Deci ajustarea ridică vârfurile și pierde apă în jur.

## Ce spun pluviometrele

Totalul zilnic oficial ANM (06–06 UTC, qc = 0), 1 907 cazuri, 5 zile (23–27.12). MAE, mm:

|Altitudine|Neajustat (3)|Publicat (5)|C, păstrează exact totalul|D, echilibrat pe 9 km|
|---|---|---|---|---|
|sub 300 m|1,76|1,74|1,75|1,75|
|300–800 m|0,78|0,77|0,79|0,78|
|peste 800 m|1,06|1,10|1,13|1,14|

- ALARO dă deja prea multă ploaie față de pluviometre: +0,67 mm pe zi. Pierderea ascunde o parte din acest exces, din întâmplare.
- La munte, ajustarea nu ajută în această perioadă: +0,04 mm eroare (interval 90 %: 0,00 … +0,07).
- C și D repară totalul, dar ridică vârfurile și cresc puțin eroarea la munte.

## Recomandare

Nicio corecție acum, și în niciun caz un factor uniform. Defectul de conservare este real, dar reparat singur nu îmbunătățește prognoza. Întrebarea corectă este dacă termenul de vânt este prea puternic; ea cere mai multe zile, cu vânt tare și ploaie multă la munte.

## Limite

Cinci zile, rulări suprapuse; numai iarnă. Pluviometrele de munte prind prea puțină zăpadă la vânt, deci excesul de acolo poate fi supraestimat. Fereastra 06–06 UTC a totalului zilnic este cea verificată anterior în `obs_harti.py`; acum nu a putut fi reverificată, fiindcă între 24 și 28.12 lipsesc orele EUMETNET.
