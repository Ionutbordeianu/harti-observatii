"""Ce deschide cheia IMS (Israel)? Numai citește. Cheia merge numai în antet, numai către gazdele ims.gov.il, și nu se scrie nicăieri: nici ea, nici lungimea ei, nici bucăți din ea."""
import json, os, re, urllib.error as E, urllib.parse as P, urllib.request as U
S = lambda *a: print("IM|", *[cur(str(x)) for x in a], flush=True); C = {k: v for k, v in {"IMS_KEY": os.environ.get("IMS_KEY", "").strip()}.items() if v}   # un singur nume, scris explicit; mediul nu se mai parcurge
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
if __name__ == "__main__":                                    # proba 3: numai paginile publice, fără cheie
    for u in ["https://ims.gov.il/%s/%s" % (l, x) for l in ("en", "he") for x in ("info_page_data/179", "info_page_data/2264", "info_page_data/ObservationDataAPI")]:
        s, t, b = ia(u); x = b.decode("utf8", "replace")
        try: x = json.dumps(json.loads(x), ensure_ascii=False)
        except ValueError: pass
        S(u, s, t, len(b)); S("   adrese:", sorted(set(re.findall(r"""(?:href|src)=\\*["']([^"'\\]+)|(https?:[^\s"'<>]+)""", x)))[:30]); S("   text:", re.sub(r"\s+", " ", re.sub(r"<[^>]+>|&nbsp;", " ", x))[:3800] if s == 200 and t and "json" in t else "")
