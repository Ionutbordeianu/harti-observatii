


pictograma MD
ghid-publicare-github-pages
# Ghid de Publicare în GitHub Pages (`harti-observatii`)

Pași rapizi pentru încărcarea și actualizarea fișierelor în repository-ul `https://github.com/Ionutbordeianu/harti-observatii`.

## Varianta 1: Direct din browser (GitHub Web)
1. Deschide `https://github.com/Ionutbordeianu/harti-observatii` (asigură-te că ești autentificat).
2. Pe tab-ul **Code**, apasă **Add file → Upload files**.
3. Trage fișierele în fereastră:
   * `portal.html`
   * `ghid.html`
   * `satelit.html`
   * `top-cb-sandwich.html`
   * `ghiduri-analiza-meteorologica.md`
   * `ghid-vara-convec-eumetnet.md`
4. Scrie un mesaj de commit (ex. `Actualizare portal, satelit si ghiduri`), lasă bifat **Commit directly to the main branch** și apasă **Commit changes**.
5. Verifică tab-ul **Actions** (așteaptă bifa verde pe `pages-build-deployment`, 1–2 min).
6. Deschide site-ul cu refresh forțat (`Ctrl + F5`):
   * `https://ionutbordeianu.github.io/harti-observatii/portal.html`
   * `https://ionutbordeianu.github.io/harti-observatii/ghid.html`
   * `https://ionutbordeianu.github.io/harti-observatii/top-cb-sandwich.html`

## Varianta 2: Din terminal (Git CLI)
```bash
git status
git add .
git commit -m "Actualizare portal si documentatie satelit"
git push origin main
```
Investigating download failures within browser environments
