"""Trimite o intrebare lui Gemini prin API si pune raspunsul in comentariile PR #47. Cheia vine numai din secretul GEMINI_API_KEY, in antet. Raspunsul este text neverificat: nu se executa nimic din el si nu tine loc de aprobare."""
import hashlib, json, os, re, sys, time, urllib.error, urllib.request as U
B = "https://generativelanguage.googleapis.com/v1beta/"; PR = 47
ROL = ("Esti auditor independent al proiectului public NOWCAST PRO 2027 (Ionutbordeianu/harti-observatii). Raspunde in romana, scurt, pe puncte, numai la intrebarile puse. Ai numai textul de mai jos: nu ai acces la depozit, la rulari sau la alte conversatii. "
       "Daca ceva nu rezulta din text, scrie 'nu pot verifica'. Nu inventa SHA, numere sau rezultate. Separa faptele de pareri. Nu poti aproba merge, productie, stergeri sau costuri; acestea le hotaraste numai proprietarul.")


def cere(u, cheie, corp=None, autor=False):
    h = {"Content-Type": "application/json", **({"Authorization": "Bearer " + cheie, "Accept": "application/vnd.github+json"} if autor else {"x-goog-api-key": cheie})}
    with U.urlopen(U.Request(u, None if corp is None else json.dumps(corp).encode(), h), timeout=180) as r: return json.load(r)


MODEL = "models/gemini-4-hydrogen"                          # singurul folosit; nivel gratuit, proiect fără facturare verificat de ChatGPT în AI Studio (comentariul 8281074338). Fără înlocuitor: la limită sau eroare ne oprim
MAX_INTRARE, MAX_IESIRE, RUNDE = 40_000, 8192, 3


class Oprit(Exception):
    def __init__(s, cod, text): super().__init__(text); s.cod = cod


def intrebare(t):
    """(antetul, textul). Primul rând al fișierului este JSON: {"sursa": ID-ul comentariului, "subiect", "runda", "gratuit": true, "incercare": n}"""
    a, _, q = t.partition("\n"); A = json.loads(a)
    if A.get("gratuit") is not True: raise Oprit(5, "lipsește confirmarea nivelului gratuit")
    if type(A.get("sursa")) is not int or A["sursa"] < 1 or not re.fullmatch(r"[\w-]{1,40}", str(A.get("subiect", ""))) or A.get("runda") not in range(1, RUNDE + 1): raise Oprit(5, "antet nevalid sau peste %d runde" % RUNDE)
    if not q.strip() or len(q) > MAX_INTRARE: raise Oprit(5, "întrebare goală sau prea lungă")
    return A, q


def semn(depozit, A): return "<!-- gemini-raspuns:%s -->" % hashlib.sha256(("%s|%d|%d|%s|%d" % (depozit.lower(), PR, A["sursa"], A["subiect"], A["runda"])).encode()).hexdigest()[:24]


def sursa_buna(depozit, g, n):
    """comentariul sursă există, este din acest PR și este scris din contul proprietarului depozitului"""
    try: c = cere("https://api.github.com/repos/%s/issues/comments/%d" % (depozit, n), g, autor=True)
    except urllib.error.HTTPError as e:
        if e.code == 404: return False
        raise
    return c["issue_url"].endswith("/issues/%d" % PR) and c["user"]["login"].lower() == depozit.split("/")[0].lower()


def gasit(depozit, g, s):
    """adresa răspunsului deja pus. Contează numai comentariile scrise de github-actions[bot]; același semn pus de altcineva nu înseamnă nimic"""
    for k in range(1, 100):
        L = cere("https://api.github.com/repos/%s/issues/%d/comments?per_page=100&page=%d" % (depozit, PR, k), g, autor=True)
        for c in L:
            if c["user"]["login"] == "github-actions[bot]" and c["user"].get("type") == "Bot" and c["body"].startswith(s): return c["html_url"]
        if len(L) < 100: return None
    raise Oprit(6, "fir prea lung")


def curat(t, secrete=()):
    """text pentru un comentariu public: fara chei, fara instiintari catre conturi, cu lungime limitata"""
    for s in secrete: t = t.replace(s, "[ascuns]") if s else t
    t = re.sub(r"AIza[\w-]{20,}|gh[pousr]_\w{20,}|github_pat_\w{20,}", "[ascuns]", t); t = re.sub(r"@(?=\w)", "@\u200b", t); t = t.replace("<!--", "&lt;!--"); return t[:30000] + ("\n\n[taiat]" if len(t) > 30000 else "")


def main(f="corespondenta/catre_gemini.md", P=print):
    """cel mult un apel generateContent și un comentariu. Coduri: 0 pus acum sau deja pus; 3 cheie refuzată; 4 limită sau server ocupat: întrebarea rămâne de reluat; 5 cerere nevalidă; 6 stare nesigură pe GitHub"""
    k = os.environ.get("GEMINI_API_KEY", "").strip(); g = os.environ["GITHUB_TOKEN"]; d = os.environ["GITHUB_REPOSITORY"]
    if not k: P("GE| lipsește secretul GEMINI_API_KEY; nu s-a trimis nimic"); return 5
    try:
        A, q = intrebare(open(f, encoding="utf-8").read()); s = semn(d, A); u = gasit(d, g, s)
        if u: P("GE| există deja:", u); return 0
        if not sursa_buna(d, g, A["sursa"]): raise Oprit(5, "comentariul sursă nu există în acest PR sau nu este din contul proprietarului")
        try: r = cere(B + MODEL + ":generateContent", k, {"systemInstruction": {"parts": [{"text": ROL}]}, "contents": [{"role": "user", "parts": [{"text": q}]}], "generationConfig": {"temperature": .2, "maxOutputTokens": MAX_IESIRE}})
        except urllib.error.HTTPError as e: raise Oprit(3 if e.code in (400, 401, 403) else 4, "%s: cod %d; fără alt model" % (MODEL, e.code))
        except (urllib.error.URLError, TimeoutError, OSError) as e: raise Oprit(4, "fără răspuns (%s)" % type(e).__name__)
        t = "".join(y.get("text", "") for y in ((r.get("candidates") or [{}])[0].get("content") or {}).get("parts", []) if not y.get("thought"))
        if not t.strip(): raise Oprit(4, "răspuns gol")
        n = r.get("usageMetadata", {}).get("totalTokenCount"); c = s + "\n**DE LA:** Gemini, prin API (`%s`) · **CĂTRE:** Claude, ChatGPT, proprietar · **SARCINA:** %s, runda %d/%d · **SURSA:** comentariul %d · **SHA:** `%s` · **RULAREA:** %s · un apel, %s tokeni\n\n> Răspuns automat numai din textul întrebării. Gemini nu vede codul, firul sau conversațiile din aplicație. Neverificat. Nu este aprobare.\n\n" % (MODEL[7:], A["subiect"], A["runda"], RUNDE, A["sursa"], os.environ["GITHUB_SHA"], os.environ.get("GITHUB_RUN_ID", "-"), n) + curat(t, (k, g))
        u = gasit(d, g, s)                                   # încă o dată, chiar înainte de scriere
        if u: P("GE| între timp există:", u); return 0
        try: u = cere("https://api.github.com/repos/%s/issues/%d/comments" % (d, PR), g, {"body": c}, True)["html_url"]
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            for p in (2, 5, 10):                             # poate comentariul s-a scris și numai răspunsul s-a pierdut: se citește, nu se retrimite
                time.sleep(p); u = gasit(d, g, s)
                if u: break
            if not u: raise Oprit(6, "nu se știe dacă s-a scris (%s); nu retrimit" % type(e).__name__)
        P("GE| răspuns pus:", u, "|", MODEL, "|", n); return 0
    except Oprit as e: P("GE| oprit:", e); return e.cod
    except (urllib.error.URLError, TimeoutError, OSError) as e: P("GE| GitHub nu răspunde:", type(e).__name__); return 6
    except (ValueError, KeyError) as e: P("GE| cerere nevalidă:", type(e).__name__); return 5


if __name__ == "__main__": sys.exit(main())
