"""Client WCS Météo-France pentru proba ARPEGE 0,05°. Numai biblioteca standard: pasul care vede cheia nu încarcă niciun pachet străin.
   Cheia se citește din mediu și pleacă numai într-un antet (`apikey` sau, la un token OAuth2, `Authorization`), numai către public-api.meteofrance.fr; niciodată în adresă, jurnal sau fișier."""
import base64, collections, json, os, threading, time, urllib.error, urllib.parse, urllib.request
GAZDA = "public-api.meteofrance.fr"
BAZA = "https://" + GAZDA + "/public/arpege/1.0/wcs/%s/%s"
S005, S01 = "MF-NWP-GLOBAL-ARPEGE-005-EURAT-WCS", "MF-NWP-GLOBAL-ARPEGE-01-EUROPE-WCS"
PE_MINUT = 80                                        # limita Météo-France: 100 de cereri pe minut


class FaraRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None                                  # antetul cu cheia nu poate ajunge la altă gazdă


class Client:
    def __init__(self, cheie=None, pe_minut=PE_MINUT, ceas=time.monotonic, somn=time.sleep, deschide=None):
        self._k = (os.environ.get("METEOFRANCE_API_KEY", "") if cheie is None else cheie).strip()
        self.pe_minut, self.ceas, self.somn = pe_minut, ceas, somn; self.trimise = collections.deque(); self.lacat = threading.Lock()
        self.cereri = self.octeti = 0; self.coduri = collections.Counter(); self._d = deschide or urllib.request.build_opener(FaraRedirect).open

    def __repr__(self):
        return "Client(cheie %s)" % ("prezentă" if self._k else "absentă")

    @property
    def fel(self):
        """„API Key” a portalului este un JWT cu lista API-urilor abonate (subscribedAPIs) și merge în antetul apikey; tokenul OAuth2, valabil circa o oră, nu
           o are și merge ca Bearer (verificat pe serviciu la 29.12.2026: apikey 401, Bearer 200)"""
        try: q = json.loads(base64.urlsafe_b64decode(self._k.split(".")[1] + "=="))
        except Exception: return "cheie"
        return "cheie" if "subscribedAPIs" in q else "oauth2"

    def _rand(self):
        with self.lacat:
            while True:
                t = self.ceas()
                while self.trimise and t - self.trimise[0] >= 60: self.trimise.popleft()
                if len(self.trimise) < self.pe_minut: self.trimise.append(t); self.cereri += 1; return
                self.somn(60.05 - (t - self.trimise[0]))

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
            self._rand(); t = time.monotonic()
            try:
                with self._d(r, timeout=termen) as x: b = x.read(); cod = x.status
            except urllib.error.HTTPError as e: cod, b = e.code, e.read()[:2000]
            except Exception as e: cod, b = 0, type(e).__name__.encode()
            s = time.monotonic() - t; self.coduri[cod] += 1; self.octeti += len(b); rez = (cod, b, s)
            if 200 <= cod < 300 or (400 <= cod < 500 and cod != 429): return rez
            self.somn(61 if cod == 429 else 5 * (n + 1))
        return rez
