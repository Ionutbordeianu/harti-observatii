# Inventarul datelor pentru prognoza la +4…+6 h

Verificat direct pe 27.12.2026 (`sonda.py`, rulările 52152776785, 52153859565, 52155553574, 52156145716, 52162509435).

|Date|Unde|Perioadă reală|Folosit|Observații|
|---|---|---|---|---|
|Radar OPERA: ACRR, RATE, DBZH|arhiva publică `openradar-archive` (CC BY 4.0)|14.04–11.11.2026; după 11.11 lipsește|da|31 de fișiere lipsă în 26.09–11.11, mai ales 21–22.10|
|Volume radar ANM|aceeași arhivă, `RO/…/PVOL`|văzut 15.07.2026; probabil aceeași oprire|nu|ar permite înălțimea ecoului și VIL|
|ECMWF 0,25°, ICON-EU, ALADIN 2,3 km: rulări individuale|Open-Meteo, arhiva publică AWS `data_run`|numai ultimele 90 de zile: de la 24–25.09.2026; se șterge zilnic|da|ora reală a apariției este în fișier|
|Aceleași rulări, la puncte|Open-Meteo `single-runs-api`|de la ~15.04.2026; ALADIN din iulie|nu încă|limită 10 000 de unități pe zi; singura cale pentru convecția de vară|
|Satelit H40B|EUMETView WCS, fără cont|de la 23.07.2026|da, numai predictor experimental|numeric, nu din culori|
|Înălțimea norilor, IR numeric|EUMETSAT Data Store|–|nu|cere cont și cheie|
|IMGW, ALARO 4 km|site-ul lor|numai rulările curente|nu|fără arhivă; ALARO nu are la ANM nicio rulare validă după 23.12|
|Pluviometre orare|NOAA GHCNh 2026, 110 fișiere pentru România|până la 25.12.2026|da, a doua verificare|circa jumătate au raport orar; la 00, 06, 12, 18 UTC cumulul poate fi pe 6 h, deci orele sunt excluse|
|Meteostat 2026|`data.meteostat.net`|2026|nu|majoritatea valorilor sunt model, nu măsurători|
|Prognozele reale ale site-ului|artefactele GitHub|23–27.12.2026|nu|prea puține zile|

**Consecința:** radarul (până pe 11.11) și rulările (de pe 24.09) se suprapun 48 de zile. Aceasta este limita validării, nu o alegere.
