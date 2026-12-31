"""Ce deschide cheia IMS (Israel)? Numai citește. Cheia merge numai în antet, numai către gazdele ims.gov.il, și nu se scrie nicăieri: nici ea, nici lungimea ei, nici bucăți din ea."""
import json, os, re, urllib.error as E, urllib.parse as P, urllib.request as U
S = lambda *a: print("IM|", *[cur(str(x)) for x in a], flush=True); C = {k: v.strip() for k, v in os.environ.items() if k.startswith("IMS_") or k.startswith("ICON_IL")}; C = {k: v for k, v in C.items() if v}
def cur(s):
    for v in C.values(): s = s.replace(v, "***").replace(P.quote(v), "***")
    return s
class Nu(U.HTTPRedirectHandler):
    def redirect_request(s, *a): return None                  # nicio redirecționare cu cheia în antet
def ia(u, h=None, n=400000):
    assert P.urlparse(u).hostname.endswith("ims.gov.il")
    try: r = (U.build_opener(Nu) if h else U.build_opener()).open(U.Request(u, headers={"User-Agent": "Mozilla/5.0 (cercetare personala)", "Accept": "*/*", **(h or {})}), timeout=60); return r.status, r.headers.get("Content-Type"), r.read(n)
    except E.HTTPError as x: return x.code, x.headers.get("Content-Type"), x.read(600)
    except Exception as x: return None, repr(x)[:120], b""
if __name__ == "__main__":
    S("secrete găsite, numai numele:", sorted(C) or "NICIUNUL")
    for k, v in C.items():
        for nume, h in (("ApiToken", {"Authorization": "ApiToken " + v}),):
            s, t, b = ia("https://api.ims.gov.il/v1/envista/stations", h); S(k, nume, "api stații:", s, t, len(b), "octeți")
            try: J = json.loads(b); S("   stații", len(J), [x.get("name") for x in J[:4]])
            except Exception: S("   ", b[:200])
        A = J if isinstance(J, list) else []; h = {"Authorization": "ApiToken " + v}; la = [(x["location"].get("latitude"), x["location"].get("longitude")) for x in A if x.get("location")]; la = [x for x in la if None not in x and x[0]]; S("   latitudini %.2f … %.2f, longitudini %.2f … %.2f" % (min(x[0] for x in la), max(x[0] for x in la), min(x[1] for x in la), max(x[1] for x in la)), "| active", sum(bool(x.get("active")) for x in A))
        import collections; S("   mărimi măsurate (câte stații):", dict(collections.Counter(m["name"] for x in A for m in x.get("monitors", [])).most_common(40)))
        for x in [x for x in A if x.get("active")][:2]: s, t, b = ia("https://api.ims.gov.il/v1/envista/stations/%d/data/latest" % x["stationId"], h); S("   ultima măsurătoare,", x["name"], s, b[:700].decode("utf8", "replace"))
        s, t, b = ia("https://api.ims.gov.il/v1/envista/regions", h); S("   regiuni:", s, b[:300].decode("utf8", "replace"))
        s, t, b = ia("https://api.ims.gov.il/", h); S("   rădăcina API:", s, t, b[:300].decode("utf8", "replace"))
    s, t, b = ia("https://ims.gov.il/en/node/179"); x = b.decode("utf8", "replace"); J = sorted({P.urljoin("https://ims.gov.il/", l) for l in re.findall(r"""src=["']([^"']+[.]js[^"']*)""", x) if "imst/app" in l}); T = set()
    for u in J: T |= set(re.findall(r"""["'`](/?[a-z_{}$./+-]*(?:content|node|page|download|file|model|data)[a-zA-Z_{}$./+-]*)["'`]""", ia(u)[2].decode("utf8", "replace")))
    S("scripturi", len(J), "adrese din ele:", sorted(T)[:80])
    for u in ("https://ims.gov.il/en/page_content/179", "https://ims.gov.il/node/179?_format=json"): s, t, b = ia(u); S(u, s, t, re.sub(r"\\s+", " ", b[:1500].decode("utf8", "replace")))
