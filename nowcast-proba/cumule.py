"""Arhiva orară de precipitații și cumulele de 1–72 h (EXPERIMENTAL: niciun flux operațional nu importă acest modul).

O oră = un fișier, numit după ora de SFÂRȘIT în UTC (AAAALLZZHH) și acoperind intervalul (ora−1 h, ora]. O versiune nouă a orei
ÎNLOCUIEȘTE fișierul întreg, nu se adună la el, deci nicio oră nu poate fi numărată de două ori. Cumulele nu se păstrează: se
calculează mereu din orele aflate în arhivă, deci o corecție întârziată apare în toate cumulele care conțin ora.

Ordinea versiunilor este perechea (stare, momentul analizei), aceeași oricare ar fi ordinea sosirii:
  • corectat > necorectat, oricând ar sosi; la aceeași stare câștigă analiza mai nouă;
  • date identice dintr-o analiză mai nouă mută momentul înainte („confirmat”), deci o analiză intermediară întârziată nu mai trece;
  • două rezultate DIFERITE cu aceeași stare și același moment = conflict: ora devine LIPSĂ până la o analiză strict mai nouă.
NaN = lipsă; 0 = analiza spune că nu a plouat. Lipsa nu devine zero. O arhivă are o singură sursă și o singură grilă, identificată prin
geometrie, nu prin dimensiuni; OPERA și H40B nu pot intra în arhiva radarului ANM."""
import hashlib, io, json, os, re
from datetime import datetime, timedelta, timezone
import numpy as np
from blocaj import scriitor, scrie_atomic

INTERVALE = (1, 3, 6, 12, 24, 48, 72)
PASTRARE_H = 74                     # 72 h + două ore pentru închiderea întârziată a ultimei ore
STARI = ("necorectat", "corectat")
SURSE = ("anm", "opera")            # H40B nu are cumule: nu măsoară lipsa ploii
SCHEMA = 2
DECALAJ_CEAS = timedelta(minutes=5)
GRILA = ("nume", "h", "w", "lat0", "lon0", "dlat", "dlon")


class Refuz(ValueError):
    """scriere sau însumare interzisă"""


def ora_utc(o):
    if isinstance(o, str):
        if not re.fullmatch(r"\d{10}", o):
            raise Refuz("oră greșită: %r" % o)
        try:
            return datetime.strptime(o, "%Y%m%d%H").replace(tzinfo=timezone.utc)
        except ValueError:
            raise Refuz("oră greșită: %r" % o) from None
    if o.tzinfo is None:
        raise Refuz("ora trebuie să aibă fus orar")
    o = o.astimezone(timezone.utc)
    if o.minute or o.second or o.microsecond:
        raise Refuz("sfârșitul intervalului trebuie să fie oră fixă")
    return o


def cheie(o):
    return ora_utc(o).strftime("%Y%m%d%H")


def _canonic(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def _amprenta(mm):
    a = np.where(np.isfinite(mm), mm, np.nan).astype("<f4")      # un singur fel de NaN
    a = a + np.float32(0)                                        # −0,0 și 0,0 sunt aceeași valoare
    return hashlib.sha256(str(a.shape).encode() + a.tobytes()).hexdigest()


def grid_id(g):
    """identificatorul geometriei: două grile cu aceleași dimensiuni, dar altă origine sau alt pas, au identificatori diferiți"""
    if set(g) != set(GRILA) or not all(type(g[k]) is int and 0 < g[k] <= 20000 for k in ("h", "w")) or not isinstance(g["nume"], str) or not g["nume"] \
            or not all(isinstance(g[k], (int, float)) and np.isfinite(g[k]) for k in GRILA[3:]) or not g["dlat"] or not g["dlon"]:
        raise Refuz("grilă descrisă greșit")
    return hashlib.sha256(_canonic({k: g[k] if k in ("nume", "h", "w") else "%.9f" % g[k] for k in GRILA})).hexdigest()


def _proveniente(p):
    """codul, rularea și metoda care au produs ora; obligatorii"""
    if not isinstance(p, dict) or not re.fullmatch(r"[0-9a-f]{40}", str(p.get("commit", ""))) or not re.fullmatch(r"\d{1,20}", str(p.get("rulare", ""))) \
            or not isinstance(p.get("metoda"), str) or not p["metoda"] or set(p) - {"commit", "rulare", "metoda", "date"} or not isinstance(p.get("date", ""), str):
        raise Refuz("proveniența cere commit (40 de caractere), rulare și metodă")
    return {k: str(v) for k, v in p.items()}


class Arhiva:
    def __init__(self, dosar, sursa, grila, ceas=lambda: datetime.now(timezone.utc)):
        if sursa not in SURSE:
            raise Refuz("sursă fără cumule: %s" % sursa)
        self.dosar, self.sursa, self.grila, self.grid_id, self.ceas = dosar, sursa, dict(grila), grid_id(grila), ceas
        self.forma = (grila["h"], grila["w"])
        with scriitor(dosar):                                    # sub blocaj: altfel s-ar putea șterge fișierul provizoriu al altui scriitor
            for f in os.listdir(dosar):
                if f.endswith(".tmp"):
                    os.remove(os.path.join(dosar, f))

    def _cale(self, o):
        return os.path.join(self.dosar, "%s_%s.npz" % (self.sursa, cheie(o)))

    def ore(self):
        r = re.compile(re.escape(self.sursa) + r"_(\d{10})\.npz$")
        return sorted(m.group(1) for m in map(r.match, os.listdir(self.dosar)) if m)

    def _citeste(self, o):
        """(mm, meta) verificate, inclusiv orele în conflict; None = fișier absent sau orice abatere"""
        try:
            with open(self._cale(o), "rb") as f:
                b = f.read()
            with np.load(io.BytesIO(b), allow_pickle=False) as d:
                if set(d.files) != {"mm", "meta"}:
                    return None
                mm, meta = d["mm"], json.loads(str(d["meta"]))
            sm = meta.pop("sha256_meta")
            if hashlib.sha256(_canonic(meta)).hexdigest() != sm:
                return None
            c = datetime.fromisoformat(meta["calculat"])
            bun = (meta["schema"] == SCHEMA and meta["sursa"] == self.sursa and meta["ora"] == cheie(o) and meta["grid_id"] == self.grid_id
                   and meta["stare"] in STARI and type(meta["revizie"]) is int and meta["revizie"] >= 1 and type(meta["conflict"]) is bool
                   and c.tzinfo is not None and ora_utc(meta["ora"]) <= c and mm.dtype == np.float32 and mm.shape == self.forma
                   and not np.isinf(mm).any() and not (mm[np.isfinite(mm)] < 0).any() and _amprenta(mm) == meta["sha256"]
                   and (not meta["conflict"] or not np.isfinite(mm).any()))
            _proveniente(meta["proveniente"])
            return (mm, meta) if bun else None
        except Exception:                                        # orice metadate sau date nevalide înseamnă LIPSĂ, niciodată excepție sau valori
            return None

    def citeste(self, o):
        """(mm, meta), sau None dacă ora lipsește, fișierul nu e întreg și conform ori ora e în conflict"""
        r = self._citeste(o)
        return None if r is None or r[1]["conflict"] else r

    def pune(self, o, mm, stare, calculat, sursa, grila, proveniente):
        """„nou”, „inlocuit”, „confirmat”, „identic”, „ignorat”, „conflict” sau „reparat” (fișierul vechi era nevalid);
        `calculat` = momentul UTC al analizei care a produs câmpul, nu al copierii"""
        k = cheie(o)
        if sursa != self.sursa:
            raise Refuz("arhiva %s nu primește date %s" % (self.sursa, sursa))
        if grila != self.grid_id:
            raise Refuz("altă grilă")
        if stare not in STARI:
            raise Refuz("stare necunoscută: %r" % stare)
        pv = _proveniente(proveniente)
        if calculat.tzinfo is None or calculat < ora_utc(k):
            raise Refuz("ora %s nu era încheiată la momentul calculului" % k)
        calculat = calculat.astimezone(timezone.utc)
        if calculat > self.ceas() + DECALAJ_CEAS:                # un moment din viitor ar bloca toate corecțiile reale
            raise Refuz("moment al calculului din viitor")
        mm = np.asarray(mm, np.float32)
        if mm.shape != self.forma:
            raise Refuz("grilă %s în loc de %s" % (mm.shape, self.forma))
        if np.isinf(mm).any() or (mm[np.isfinite(mm)] < 0).any():
            raise Refuz("valori negative sau infinite")
        with scriitor(self.dosar):
            exista = os.path.exists(self._cale(k)); vechi = self._citeste(k); conflict = False; rez = "reparat" if exista else "nou"; rev = 1
            if vechi:
                v = vechi[1]; tv = datetime.fromisoformat(v["calculat"]); a, b = STARI.index(stare), STARI.index(v["stare"])
                acelasi = _amprenta(mm) == v["sha256"] and not v["conflict"]
                if a < b or (a == b and calculat < tv):
                    return "ignorat"
                rev, rez = v["revizie"] + 1, "inlocuit"
                if a == b and calculat == tv:
                    if v["conflict"]:
                        return "conflict"
                    if acelasi and _canonic(pv) >= _canonic(v["proveniente"]):
                        return "identic"                         # aceleași date, același moment: se păstrează mereu aceeași proveniență, în orice ordine
                    if acelasi:
                        rev, rez = v["revizie"], "confirmat"
                    else:
                        conflict, rez, mm = True, "conflict", np.full(self.forma, np.nan, np.float32)
                elif a == b and acelasi:
                    rev, rez = v["revizie"], "confirmat"
            meta = {"schema": SCHEMA, "sursa": sursa, "grid_id": self.grid_id, "ora": k, "stare": stare, "calculat": calculat.isoformat(), "sha256": _amprenta(mm),
                    "conflict": conflict, "revizie": rev, "proveniente": pv}
            meta["sha256_meta"] = hashlib.sha256(_canonic(meta)).hexdigest()
            f = io.BytesIO(); np.savez_compressed(f, mm=mm, meta=np.array(json.dumps(meta, ensure_ascii=False)))
            scrie_atomic(self._cale(k), f.getvalue())
        return rez

    def curata(self, acum):
        lim = (acum - timedelta(hours=PASTRARE_H)).astimezone(timezone.utc).strftime("%Y%m%d%H")
        with scriitor(self.dosar):
            n = [k for k in self.ore() if k < lim]
            for k in n:
                os.remove(self._cale(k))
        return n

    def cumul(self, sfarsit, n):
        """cumulul (sfarsit−n h, sfarsit]. mm = NaN oriunde lipsește măcar o oră; `minim` = suma orelor cunoscute (doar pentru „cel puțin
        X mm”, niciodată afișată drept cumul), NaN unde nu se cunoaște nicio oră; `ore_valide` = câte ore are fiecare punct.
        `versiune` se schimbă la orice schimbare a ceea ce se afișează: valori, stare, metodă, cod, ore lipsă sau în conflict, interval,
        sursă, grilă. Nu se schimbă la simpla reconfirmare a acelorași date (alt moment sau altă rulare)."""
        if n not in INTERVALE:
            raise Refuz("interval nepermis: %r" % n)
        h = ora_utc(sfarsit); suma = np.zeros(self.forma, np.float64); ok = np.zeros(self.forma, np.uint8)
        lipsa, nec, conf, ver = [], [], [], []
        for i in range(n - 1, -1, -1):
            k = cheie(h - timedelta(hours=i)); r = self._citeste(k)
            if r is None or r[1]["conflict"]:
                lipsa.append(k); ver.append([k, "conflict" if r else "lipsă"])
                if r:
                    conf.append(k)
                continue
            mm, meta = r; f = np.isfinite(mm)
            suma[f] += mm[f]; ok += f
            ver.append([k, meta["sha256"], meta["stare"], meta["proveniente"]["metoda"], meta["proveniente"]["commit"]])
            if meta["stare"] == "necorectat":
                nec.append(k)
        plin = ok == n
        d = {"schema": SCHEMA, "sursa": self.sursa, "grid_id": self.grid_id, "unitate": "mm", "interval_h": n, "sfarsit": cheie(h), "ore": ver}
        return {"sursa": self.sursa, "grid_id": self.grid_id, "grila": self.grila, "interval_h": n, "sfarsit": cheie(h), "inceput": cheie(h - timedelta(hours=n)),
                "mm": np.where(plin, suma, np.nan), "minim": np.where(ok > 0, suma, np.nan), "ore_valide": ok, "ore_cerute": n,
                "ore_corectate": n - len(lipsa) - len(nec), "ore_lipsa": lipsa, "ore_necorectate": nec, "ore_conflict": conf,
                "acoperire": "lipsă" if not plin.any() else "incomplet" if not plin.all() else "complet", "provizoriu": bool(nec),
                "versiune": hashlib.sha256(_canonic(d)).hexdigest()}


def verifica_monotonia(cumule, eps=1e-6):
    """Cumulul mai lung nu poate fi mai mic decât cel mai scurt. Se compară NUMAI cumule ale aceleiași surse și grile, cu aceeași oră de
    sfârșit, și numai punctele în care toate cumulele comparate sunt complete. Întoarce (puncte comparate, puncte greșite)."""
    c = sorted(cumule, key=lambda x: x["interval_h"])
    if len({x["sfarsit"] for x in c}) > 1:
        raise Refuz("ore de sfârșit diferite: cumulele nu se compară")
    if len({(x["sursa"], x["grid_id"]) for x in c}) > 1:
        raise Refuz("surse sau grile diferite: cumulele nu se compară")
    ok = np.logical_and.reduce([np.isfinite(x["mm"]) for x in c]); rau = np.zeros_like(ok)
    for a, b in zip(c, c[1:]):
        rau |= ok & (np.nan_to_num(b["mm"]) < np.nan_to_num(a["mm"]) - eps)
    return int(ok.sum()), int(rau.sum())
