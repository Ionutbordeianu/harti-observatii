"""Trimite o intrebare lui Gemini prin API si pune raspunsul in comentariile PR #47. Cheia vine numai din secretul GEMINI_API_KEY, in antet. Raspunsul este text neverificat: nu se executa nimic din el si nu tine loc de aprobare."""
import json, os, re, sys, urllib.error, urllib.request as U
B = "https://generativelanguage.googleapis.com/v1beta/"; PR = 47
ROL = ("Esti auditor independent al proiectului public NOWCAST PRO 2027 (Ionutbordeianu/harti-observatii). Raspunde in romana, scurt, pe puncte, numai la intrebarile puse. Ai numai textul de mai jos: nu ai acces la depozit, la rulari sau la alte conversatii. "
       "Daca ceva nu rezulta din text, scrie 'nu pot verifica'. Nu inventa SHA, numere sau rezultate. Separa faptele de pareri. Nu poti aproba merge, productie, stergeri sau costuri; acestea le hotaraste numai proprietarul.")


def cere(u, cheie, corp=None, autor=False):
    h = {"Content-Type": "application/json", **({"Authorization": "Bearer " + cheie, "Accept": "application/vnd.github+json"} if autor else {"x-goog-api-key": cheie})}
    with U.urlopen(U.Request(u, None if corp is None else json.dumps(corp).encode(), h), timeout=180) as r: return json.load(r)


def modele(L):
    """modelele de text Flash, cele mai noi intai; fara variante de imagine, sunet sau previzualizare"""
    N = [m["name"] for m in L if "generateContent" in m.get("supportedGenerationMethods", [])]; N = [n for n in N if re.fullmatch(r"models/gemini-[\w.]+-(flash|hydrogen|helium)(-lite)?", n)]
    v = lambda n: tuple(int(x) for x in re.findall(r"\d+", n)[:2]) + (0,) * (2 - len(re.findall(r"\d+", n)[:2])); return sorted(N, key=lambda n: (v(n), "-lite" not in n), reverse=True)


def curat(t, secrete=()):
    """text pentru un comentariu public: fara chei, fara instiintari catre conturi, cu lungime limitata"""
    for s in secrete: t = t.replace(s, "[ascuns]") if s else t
    t = re.sub(r"AIza[\w-]{20,}|gh[pousr]_\w{20,}|github_pat_\w{20,}", "[ascuns]", t); t = re.sub(r"@(?=\w)", "@\u200b", t); t = t.replace("<!--", "&lt;!--"); return t[:30000] + ("\n\n[taiat]" if len(t) > 30000 else "")


def main():
    k = os.environ.get("GEMINI_API_KEY", "").strip()
    if not k: print("GE| lipseste secretul GEMINI_API_KEY; nu s-a trimis nimic"); return 0
    q = open("corespondenta/catre_gemini.md", encoding="utf-8").read(); c = (re.search(r"SARCINA:\W*([\w-]+)", q) or ["", "-"])[1]; L = []; p = ""
    try:
        while True:
            x = cere(B + "models?pageSize=200" + ("&pageToken=" + p if p else ""), k); L += x.get("models", []); p = x.get("nextPageToken")
            if not p: break
    except urllib.error.HTTPError as e: print("GE| cheia nu este acceptata: cod", e.code); return 3
    M = modele(L); print("GE| modele potrivite:", ", ".join(M) or "niciunul"); r = None
    for m in M[:6]:
        try: r = cere(B + m + ":generateContent", k, {"systemInstruction": {"parts": [{"text": ROL}]}, "contents": [{"role": "user", "parts": [{"text": q}]}], "generationConfig": {"temperature": .2, "maxOutputTokens": 8192}})
        except urllib.error.HTTPError as e: print("GE|", m, "cod", e.code); continue       # fara acces gratuit sau limita atinsa: urmatorul
        t = "".join(y.get("text", "") for y in ((r.get("candidates") or [{}])[0].get("content") or {}).get("parts", []) if not y.get("thought"))
        if t.strip(): break
        print("GE|", m, "raspuns gol"); r = None
    if not r: print("GE| niciun model nu a raspuns"); return 4
    g = os.environ["GITHUB_TOKEN"]; z = "**DE LA:** Gemini, prin API (`%s`) · **CĂTRE:** Claude, ChatGPT, proprietar · **SARCINA:** %s · **SHA întrebării:** `%s`\n\n> Răspuns generat automat numai din textul întrebării, fără acces la cod sau la conversațiile din aplicația Gemini. Neverificat. Nu este aprobare.\n\n" % (m[7:], c, os.environ["GITHUB_SHA"][:8])
    y = cere("https://api.github.com/repos/%s/issues/%d/comments" % (os.environ["GITHUB_REPOSITORY"], PR), g, {"body": z + curat(t, (k, g))}, True); print("GE| raspuns pus:", y["html_url"], "|", m, "|", r.get("usageMetadata", {}).get("totalTokenCount")); return 0


if __name__ == "__main__": sys.exit(main())
