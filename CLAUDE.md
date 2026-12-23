# harti-observatii: reguli de lucru

Portal meteo public pentru România, cu accent pe Galați. Proprietarul folosește harta Drumuri în deszăpezire: o valoare
falsă poate duce la o decizie greșită pe teren.

## Cine modifică
- Fișierele se modifică doar din discuția principală a proprietarului cu Claude (hotărârea lui, 23.12.2026).
- Orice altă sesiune sau alt AI doar verifică și raportează, în afară de cazul în care proprietarul îi cere chiar atunci
  o modificare. Atunci: `git pull` înainte, modificare minimă, fără a atinge altceva.
- O observație primită de la alt AI se verifică pe date înainte de a fi aplicată. Nu se preia pe încredere.
- Pe 21.12.2026 o versiune veche a suprascris una nouă. Compară cu `origin/main` înainte de fiecare push; fără `--force`.

## Corectitudinea datelor
- Nu inventa valori, praguri sau surse. Metodele vin din literatură, cu sursa în comentariu.
- Compară valorile afișate cu datele sursă (stații ANM, API) înainte de a spune că ceva e corectat.
- Un câmp are o singură sursă la toate termenele. Verifică salturile dintre termene consecutive.
- Datele vechi se marchează ca vechi; nu se prezintă drept „acum”.
- Datele greșite găsite pe parcurs se repară. Aspectul și ideile noi se propun proprietarului, nu se aplică.

## Tehnic
- Rularea: `.github/workflows/actualizare.yml`, la circa 5 minute. Site-ul se publică pe ramura `gh-pages`, de scripturi.
- O pagină sau un `.js` nou ajunge pe site doar dacă e în lista de publicare din `radar_galati.py` (caută `mine.append`).
- Teste: `python3 -m pytest -q test_<fișier>.py` pentru ce s-a schimbat. Unele teste cer fișiere care nu sunt în depozit.
- JavaScript în HTML: verifică sintaxa cu `node --check`.
- După publicare: verifică pagina pe site și ultima rulare din Actions.
- Niciun secret în fișiere sau jurnale (tokenuri, parole, canalul ntfy). Depozitul este public.
- Notele de teren nu se pun în depozit.

## Limba
Textele site-ului, comentariile și rapoartele sunt în română, cu diacritice, pe înțelesul tuturor.
