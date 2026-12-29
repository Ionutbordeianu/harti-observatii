"""Diagnostic fără a arăta cheia: numai răspunsuri da/nu despre formă și codurile serverului. Niciun fragment, nicio lungime exactă."""
import base64, json, os, re, time, urllib.error, urllib.request
from client import BAZA, FaraRedirect, S005
k0 = os.environ.get("METEOFRANCE_API_KEY", ""); k = k0.strip(); P = lambda *a: print("AF|", *a, flush=True); dn = lambda x: "da" if x else "nu"
P("spații sau rânduri la capete:", dn(k != k0), "| spații sau rânduri în interior:", dn(re.search(r"\s", k)), "| ghilimele:", dn(re.search(r"[\"'`]", k)), "| începe cu „apikey” sau „Bearer” sau „Basic”:", dn(re.match(r"(?i)(apikey|bearer|basic)\b", k)))
P("numai caractere de cheie:", dn(re.fullmatch(r"[A-Za-z0-9_\-.=+/]+", k)), "| caractere non-ASCII:", dn(not k.isascii()), "| ordinul lungimii:", "sub 60" if len(k) < 60 else "60–300" if len(k) < 300 else "300–1000" if len(k) < 1000 else "peste 1000", "| are formă de JWT (trei părți):", dn(k.count(".") == 2))
if k.count(".") == 2:
    try:
        q = json.loads(base64.urlsafe_b64decode(k.split(".")[1] + "==")); e = q.get("exp"); P("JWT valid ca format: da | tip:", q.get("token_type", q.get("keytype", "nespecificat")), "| expirat:", "fără termen" if not e else dn(e < time.time()), "| zile până la expirare:", "-" if not e else int((e - time.time()) // 86400))
        a = q.get("subscribedAPIs"); P("are lista API-urilor abonate:", dn(a), "| include ARPEGE:", "-" if not a else dn(any("arpege" in json.dumps(x).lower() for x in a)), "| număr:", len(a or []))
    except Exception as x: P("JWT care nu se poate citi:", type(x).__name__, "(posibil trunchiat)")
def cere(h):
    r = urllib.request.Request(BAZA % (S005, "GetCapabilities") + "?service=WCS&version=2.0.1&language=eng", headers={"User-Agent": "harti-observatii arpege005 (proba)"}); [r.add_unredirected_header(*x) for x in h.items()]
    try:
        with urllib.request.build_opener(FaraRedirect).open(r, timeout=90) as x: return x.status, len(x.read())
    except urllib.error.HTTPError as e:
        t = e.read()[:400].decode("utf8", "replace").replace(k, "***"); m = re.search(r'"code":"?(\d+)', t); return e.code, m and m[1]
    except Exception as e: return type(e).__name__
if k and not re.search(r"\s", k) and k.isascii(): P("antet apikey:", cere({"apikey": k}), "| antet Authorization Bearer:", cere({"Authorization": "Bearer " + k}))
