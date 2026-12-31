"""Pagina de sine stătătoare, deschisă ca fișier local în Google Chrome adevărat: python test_browser.py FISIER.html IESIRE
   Trei ferestre: 1440×900 (mouse), 390×844 și 360×800 (atingere, emularea Chrome pentru Android: NU este un telefon fizic). Fără rețea la a doua trecere. Orice eroare JavaScript, lățime care depășește ecranul, hartă goală sau buton fără efect oprește testul."""
import json, os, sys, time
from playwright.sync_api import sync_playwright
F = "file://" + os.path.abspath(sys.argv[1]); I = sys.argv[2]; os.makedirs(I, exist_ok=True); R = []; rau = 0
VED = """() => [...document.querySelectorAll('canvas')].map(c => { const a = c.getContext('2d').getImageData(0, 0, c.width, c.height).data, s = new Set(); for (let i = 0; i < a.length; i += 4 * 97) s.add(a[i] << 16 | a[i + 1] << 8 | a[i + 2]); return [c.id, c.width, s.size] })"""
SUMA = """() => ['ma', 'm0', 'm1', 'm2'].map(i => { const c = document.getElementById(i), a = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let h = c.width; for (let k = 0; k < a.length; k += 4 * 31) h = (h * 33 + a[k] * 65536 + a[k + 1] * 256 + a[k + 2]) >>> 0; return h })"""
def cere(ok, ce):
    global rau
    if not ok: rau += 1; print("BR| GREȘIT:", ce)
    R.append({"test": ce, "bun": bool(ok)})
with sync_playwright() as p:
    B = p.chromium.launch(channel="chrome"); print("BR| Google Chrome", B.version)
    for nume, w, h, mob in (("1440x900", 1440, 900, False), ("390x844", 390, 844, True), ("360x800", 360, 800, True)):
        for retea in (True, False):
            C = B.new_context(viewport={"width": w, "height": h}, is_mobile=mob, has_touch=mob, device_scale_factor=2 if mob else 1, locale="ro-RO", offline=not retea); g = C.new_page(); E = []; g.on("pageerror", lambda e: E.append(str(e))); g.on("console", lambda m: m.type == "error" and "ERR_" not in m.text and E.append(m.text)); g.goto(F); g.wait_for_function("document.querySelectorAll('#car tr').length > 5"); g.wait_for_timeout(900); et = nume + (" cu rețea" if retea else " fără rețea"); ap = (lambda s: g.tap(s)) if mob else (lambda s: g.click(s))
            cere(g.evaluate("document.documentElement.scrollWidth") <= w, et + ": fără derulare orizontală a paginii"); V = g.evaluate(VED); cere(len(V) == 6 and all(x[2] > 3 for x in V), et + ": toate cele 6 hărți au conținut %s" % V)
            mic = g.evaluate("() => [...document.querySelectorAll('button')].filter(b => { const r = b.getBoundingClientRect(); return r.height < 43.5 || r.right > innerWidth + 1 || r.left < 0 }).map(b => b.id)"); cere(not mic, et + ": butoanele au cel puțin 44 px și încap pe ecran %s" % mic); cere(g.evaluate("[...document.querySelectorAll('button')].every(b => b.innerText.trim())") and g.evaluate("[...document.querySelectorAll('canvas')].every(c => c.getAttribute('aria-label'))"), et + ": butoanele și hărțile au nume pentru cititoarele de ecran")
            g.screenshot(path="%s/%s%s_sus.png" % (I, nume, "" if retea else "_fara_retea"))
            if not retea: cere(not E, et + ": fără erori JavaScript %s" % E[:3]); C.close(); continue
            n = 0
            for a in range(5):
                ap("#s-caz-%d" % a)
                for z in range(3):
                    ap("#s-zona-%d" % z); u = {}
                    for t in range(4): ap("#s-ter-%d" % t); g.wait_for_timeout(120); u[t] = tuple(g.evaluate(SUMA)); n += 1
                    cere(len(set(x[1:] for x in u.values())) == 4 and len({x[0] for x in u.values()}) == 1, et + ": cazul %d, zona %d: hărțile se schimbă cu termenul, radarul la emitere nu" % (a, z)); cere(g.evaluate("i => [...document.querySelectorAll('#s-zona button')].map(b => b.getAttribute('aria-pressed') == 'true').indexOf(true) == i", z), et + ": butonul zonei %d rămâne apăsat" % z)
            ap("#s-caz-0"); ap("#s-zona-0"); ap("#s-ter-1"); g.wait_for_timeout(200); x = g.evaluate(SUMA); ap("#s-pr-2"); g.wait_for_timeout(200); y = g.evaluate(SUMA); cere(x[2:] != y[2:], et + ": pragul schimbă hărțile lovit–ratat"); ap("#s-mod-1"); g.wait_for_timeout(200); cere(g.evaluate(SUMA)[2:] != y[2:], et + ": intensitatea schimbă hărțile"); cere("Galați 60 km" in g.inner_text("#c1"), et + ": scorul din hartă este cel de la 60 km"); g.locator(".maps").first.screenshot(path="%s/%s_galati60_intensitate.png" % (I, nume)); ap("#s-mod-0")
            for s, k in (("s-dom", "car"), ("s-ct", "car"), ("s-sd", "str"), ("s-st", "str"), ("s-wt", "wt")):
                T = set(); m = g.locator("#%s button" % s).count()
                for q in range(m): ap("#%s-%d" % (s, q)); g.wait_for_timeout(60); T.add(g.inner_text("#" + k) + g.inner_text("#wc")); n += 1
                cere(len(T) == m, et + ": %s, %d opțiuni, %d rezultate diferite" % (s, m, len(T)))
            cere([q.split("\n")[0] for q in g.locator("#init h3").all_inner_texts()] == ["Galați 60 km", "Galați 100 km", "România"], et + ": inițierea are cele trei domenii"); cere(g.locator("#init tbody tr").count() == 54, et + ": 3 domenii × 3 clase × 6 termene"); lat = g.evaluate("() => [...document.querySelectorAll('.scroll')].map(d => [d.clientWidth, d.scrollWidth, getComputedStyle(d).overflowX])"); cere(all(a >= b or c == "auto" for a, b, c in lat), et + ": tabelele late se derulează în caseta lor"); cere(all(g.evaluate("k => { const d = document.getElementById(k).parentElement; return d.scrollWidth <= d.clientWidth + 1 }", k) for k in ("car", "str", "evo")), et + ": coloana candidatului se vede fără derulare în tabelele de comparație"); cere("NaN" not in g.inner_text("body") and "undefined" not in g.inner_text("body"), et + ": niciun NaN sau undefined"); cere(not E, et + ": %d schimbări, fără erori JavaScript %s" % (n, E[:3]))
            for i, s in enumerate(("#verdict", "#str-t", "#init-t", "#iarna")): g.locator(s).scroll_into_view_if_needed(); g.wait_for_timeout(150); g.screenshot(path="%s/%s_%d.png" % (I, nume, i + 1))
            g.screenshot(path="%s/%s_intreaga.png" % (I, nume), full_page=True); C.close()
    B.close()
print("BR| teste", len(R), "| greșite", rau); json.dump(R, open(I + "/rezultate.json", "w"), ensure_ascii=False, indent=1); sys.exit(1 if rau else 0)
