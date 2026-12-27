# nowcast-proba

Proba de 7 zile pentru dimensionarea infrastructurii NOWCAST PRO. **Conține numai măsurători: durate, mărimi, întârzieri, erori. Nu este un produs meteo și nu trebuie folosită pentru decizii.** Fișierele din `cdn/`, de pe ramura `rezultate`, sunt generate aleator.

- **Limite:** 8 GB descărcați pe zi, cel mult două joburi simultan, 20 de minute fiecare; perioada este scrisă în `proba.json`.
- **Oprire automată:** un gol nou de peste 10 minute în radarul public sau creșterea medianei jobului radar cu peste 10 %. O sursă care răspunde de două ori la rând cu 429 nu mai este cerută.
- **Oprire manuală:** Actions → „Proba de 7 zile” → „···” → „Disable workflow”, sau `"oprit": true` în `proba.json`.
- Nu are chei și nu scrie în alt depozit. Datele sursă nu sunt păstrate.
- Rezultatele: ramura `rezultate`, `randuri/<zi>/`, câte un fișier pe rulare.

Surse: ANM, EUMETSAT, EUMETNET OPERA, ČHMÚ, DWD, ECMWF, IMGW, aviationweather.gov.
