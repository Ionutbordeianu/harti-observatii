# Arhiva orelor-stație

Măsurători orare ANM salvate înainte de a ieși din fereastra de circa 12 zile a arhivei vii. **Nu este un produs meteo și nu alimentează site-ul.**

- `ore/<zi UTC>.json.gz`: stație → oră → rând; ordinea coloanelor este în fișier și în `MANIFEST.json`.
- `provenienta/`: însemnările interne despre felul în care s-a obținut ploaia orară.
- `null` înseamnă lipsă, `0` înseamnă zero măsurat. Dacă sursele au avut valori diferite, sunt păstrate toate, la `variante`.
- `MANIFEST.json`: SHA-256 pe fișier și sursele, cu amprentele lor.

Datele provin de la Administrația Națională de Meteorologie, prin EUMETNET.
