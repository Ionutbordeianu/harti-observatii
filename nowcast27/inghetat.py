"""Fiecare citire verifică din nou mărimea și SHA-256 ale fișierului înghețat (reauditul 8223879833, B47-6a); un .dat stricat dă Stricat, nu octeți. Stările de eroare rămân distincte: "http" (cu codul), "rețea", "stricat", "așteptare".
   B47-6: intrări înghețate. Prima cerere a unui fișier de model, la o emitere, îl aduce și îl scrie pe disc; toate combinațiile, din ambele procese, citesc aceiași octeți. Se notează ora recepției, Last-Modified și SHA-256; o eroare se îngheață și ea.
   Volumele radar nu trec pe aici (motorul le ia pe altă cale și nu se rescriu); lista lor se îngheață prin lista()."""
import datetime as dt, email.message, hashlib, io, json, os, re, time, urllib.error, urllib.request as U
UTC = dt.timezone.utc


class Raspuns(io.BytesIO):
    def __init__(s, b, h): super().__init__(b); s.headers = email.message.Message(); [s.headers.__setitem__(k, v) for k, v in h.items()]; s.status = 200
    def getheader(s, k, d=None): return s.headers.get(k, d)


class Stricat(IOError): """fișierul înghețat nu mai este cel scris"""


class Inghetat:
    def __init__(s, dosar, deschide=None, somn=time.sleep, incercari=3): s.baza, s.f, s.somn, s.n = dosar, deschide or U.urlopen, somn, incercari; s.m = None; s.citit = {}; s.stari = {}
    def emitere(s, m): s.m = m; s.citit = {}; s.stari = {}; os.makedirs(os.path.join(s.baza, m), exist_ok=True)
    @staticmethod
    def cheie(url, data=None): u = re.sub(r"\?(x|t|_)=\d+$", "", url); return u, hashlib.sha256(u.encode() + b"|" + (data or b"")).hexdigest()[:32]

    def o_data(s, nume, fa):
        """fa() → (octeți, antete), chemată de un singur proces; ceilalți așteaptă rezultatul lui"""
        p = os.path.join(s.baza, s.m, nume)
        try: os.close(os.open(p + ".lacat", os.O_CREAT | os.O_EXCL)); al_meu = True
        except FileExistsError: al_meu = False
        if al_meu:
            t0 = dt.datetime.now(UTC).isoformat()
            try: b, h = fa(); d = {"ok": 1, "stare": "bine", "antete": h, "sha256": hashlib.sha256(b).hexdigest(), "octeti": len(b)}
            except urllib.error.HTTPError as e: b, d = b"", {"ok": 0, "stare": "http", "cod": e.code}
            except Exception as e: b, d = b"", {"ok": 0, "stare": "rețea", "cod": 0, "er": repr(e)[:150]}
            open(p + ".dat", "wb").write(b); json.dump({**d, "cerut": t0, "receptie": dt.datetime.now(UTC).isoformat()}, open(p + ".tmp", "w")); os.replace(p + ".tmp", p + ".json")
        for _ in range(4000):
            if os.path.exists(p + ".json"):
                d, b = json.load(open(p + ".json")), open(p + ".dat", "rb").read()
                if d["ok"] and (len(b) != d["octeti"] or hashlib.sha256(b).hexdigest() != d["sha256"]): s.stari[nume] = "stricat"; raise Stricat("intrarea înghețată %s nu mai are conținutul scris" % nume)
                s.stari[nume] = d["stare"]; return d, b
            s.somn(.1)
        s.stari[nume] = "așteptare"; raise TimeoutError("intrarea înghețată nu a apărut: " + nume)

    def urlopen(s, req, data=None, timeout=60, **k):
        url = req if isinstance(req, str) else req.full_url; data = data if data is not None else getattr(req, "data", None); u, q = s.cheie(url, data)
        def fa():
            for i in range(s.n):
                try:
                    with s.f(req, data=data, timeout=timeout) as r: return r.read(), {a: r.headers[a] for a in ("Last-Modified", "ETag", "Content-Type") if r.headers.get(a)}
                except urllib.error.HTTPError as e:
                    if e.code < 500 or i == s.n - 1: raise
                except Exception:
                    if i == s.n - 1: raise
                s.somn(3 * (i + 1))
        d, b = s.o_data(q, fa); s.citit[u + ("|" + hashlib.sha256(data).hexdigest()[:12] if data else "")] = [d.get("sha256"), d["receptie"], (d.get("antete") or {}).get("Last-Modified")]
        if d["ok"]: return Raspuns(b, d["antete"])
        if d["cod"]: raise urllib.error.HTTPError(url, d["cod"], "înghețat", None, None)
        raise urllib.error.URLError(d["er"])

    def lista(s, fa): d, b = s.o_data("lista_radar", lambda: (json.dumps(fa()).encode(), {})); return json.loads(b) if d["ok"] else {}
