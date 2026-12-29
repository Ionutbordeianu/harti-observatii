"""Client WCS Météo-France pentru proba ARPEGE 0,05°. Numai biblioteca standard: pasul care vede cheia nu încarcă niciun pachet străin.
   Cheia se citește din mediu și pleacă numai într-un antet (`apikey` sau, la un token OAuth2, `Authorization`), numai către public-api.meteofrance.fr; niciodată în adresă, jurnal sau fișier."""
import base64, collections, contextlib, fcntl, json, os, threading, time, urllib.error, urllib.parse, urllib.request
GAZDA = "public-api.meteofrance.fr"
BAZA = "https://" + GAZDA + "/public/arpege/1.0/wcs/%s/%s"
S005, S01 = "MF-NWP-GLOBAL-ARPEGE-005-EURAT-WCS", "MF-NWP-GLOBAL-ARPEGE-01-EUROPE-WCS"
PE_MINUT = 80                                        # limita Météo-France: 100 de cereri pe minut
RITM = "/tmp/arpege005_ritm.json"                    # comun tuturor proceselor de pe aceeași mașină; între mașini, fluxurile cu cheie au același grup concurrency


class Ritm:
    """cel mult pe_minut cereri în orice 60 s, pentru toate procesele care folosesc același fișier; fiecare încercare se numără, și reluările, și 429"""
    def __init__(self, cale=RITM, pe_minut=PE_MINUT, ceas=time.time, somn=time.sleep):
        self.cale, self.pe_minut, self.ceas, self.somn = cale, pe_minut, ceas, somn; self.maxim = 0; self.lacat = threading.Lock()

    @contextlib.contextmanager
    def _fisier(self):
        with self.lacat, open(self.cale, "a+") as f:
            fcntl.flock(f, fcntl.LOCK_EX); f.seek(0); t = f.read()
            try: L = [float(x) for x in json.loads(t)]
            except (ValueError, TypeError): L = []
            yield L
            f.seek(0); f.truncate(); f.write(json.dumps(L)); f.flush()

    def rand(self):
        while True:
            with self._fisier() as L:
                t = self.ceas(); L[:] = sorted(x for x in L if -1 < t - x < 60); a = None
                if len(L) < self.pe_minut: L.append(t); self.maxim = max(self.maxim, len(L)); return
                a = 60.05 - (t - L[0])
            self.somn(max(a, .05))


class FaraRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None                                  # antetul cu cheia nu poate ajunge la altă gazdă


class Client:
    def __init__(self, cheie=None, ritm=None, somn=time.sleep, deschide=None):
        self._k = (os.environ.get("METEOFRANCE_API_KEY", "") if cheie is None else cheie).strip()
        self.ritm, self.somn = ritm or Ritm(), somn
        self.cereri = self.octeti = 0; self.coduri = collections.Counter(); self.erori = collections.Counter(); self._d = deschide or urllib.request.build_opener(FaraRedirect).open

    def __repr__(self):
        return "Client(cheie %s)" % ("prezentă" if self._k else "absentă")

    @property
    def fel(self):
        """„API Key” a portalului este un JWT cu lista API-urilor abonate (subscribedAPIs) și merge în antetul apikey; tokenul OAuth2, valabil circa o oră, nu
           o are și merge ca Bearer (verificat pe serviciu la 29.12.2026: apikey 401, Bearer 200)"""
        try: q = json.loads(base64.urlsafe_b64decode(self._k.split(".")[1] + "=="))
        except Exception: return "cheie"
        return "cheie" if "subscribedAPIs" in q else "oauth2"

    def curat(self, b):
        """un text primit de la server, fără cheie, chiar dacă serverul ar repeta-o"""
        s = b.decode("utf-8", "replace") if isinstance(b, bytes) else str(b)
        return s.replace(self._k, "***") if self._k else s

    def cere(self, serviciu, operatie, q=None, cu_cheie=True, incercari=4, termen=120):
        """(cod, conținut, secunde). 4xx se întoarce imediat, în afară de 429; 5xx și erorile de rețea se reîncearcă"""
        if cu_cheie and not self._k: raise RuntimeError("lipsește METEOFRANCE_API_KEY")
        u = BAZA % (serviciu, operatie) + "?" + urllib.parse.urlencode([("service", "WCS"), ("version", "2.0.1")] + list(q or []), safe="(),:")
        r = urllib.request.Request(u, headers={"User-Agent": "harti-observatii arpege005 (proba)", "Accept": "*/*"})
        if urllib.parse.urlsplit(u).hostname != GAZDA or (self._k and self._k in u): raise RuntimeError("adresă nepermisă")
        if cu_cheie: r.add_unredirected_header(*(("Authorization", "Bearer " + self._k) if self.fel == "oauth2" else ("apikey", self._k)))
        rez = (0, "")
        for n in range(incercari):
            self.ritm.rand(); self.cereri += 1; t = time.monotonic()
            try:
                with self._d(r, timeout=termen) as x: b = x.read(); cod = x.status
            except urllib.error.HTTPError as e: cod, b = e.code, e.read()[:2000]
            except Exception as e: cod, b = 0, type(getattr(e, "reason", e)).__name__.encode(); self.erori[b.decode()] += 1
            s = time.monotonic() - t; self.coduri[cod] += 1; self.octeti += len(b); rez = (cod, b, s)
            if 200 <= cod < 300 or (400 <= cod < 500 and cod != 429): return rez
            if n + 1 < incercari or cod == 429: self.somn(61 if cod == 429 else 5 * (n + 1))
        return rez
