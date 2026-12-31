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
    for u in ("https://ims.gov.il/en/node/179", "https://ims.gov.il/en/ObservationDataAPI", "https://ims.gov.il/en/ICON_LAM", "https://ims.gov.il/en/data_gov", "https://ims.gov.il/en/node/2264"):
        s, t, b = ia(u); x = b.decode("utf8", "replace"); L = sorted({P.urljoin(u, l) for l in re.findall(r"""(?:href|src)=["']([^"']+)""", x) if re.search(r"(?i)pdf|doc|zip|grib|icon|api|model|data|\.py|s3|amazonaws", l)}); S("PAGINA", u, s, t, len(b)); [S("   ", l[:200]) for l in L[:45]]; y = re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", x, flags=re.S); [S("    text:", re.sub(r"\s+", " ", y[max(m.start() - 160, 0):m.end() + 260])) for m in list(re.finditer(r"(?i)GRIB|ICON-IL|API key|access key|s3://|bucket", y))[:6]]
