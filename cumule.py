"""Arhiva orară de precipitații și cumulele de 1–72 h (EXPERIMENTAL: niciun flux operațional nu importă acest modul).

O oră = un fișier, numit după ora de SFÂRȘIT în UTC (AAAALLZZHH) și acoperind intervalul (ora−1 h, ora]. O versiune nouă a orei
ÎNLOCUIEȘTE fișierul întreg, nu se adună la el, deci nicio oră nu poate fi numărată de două ori. Cumulele nu se păstrează: se
calculează mereu din orele aflate în arhivă, deci o corecție întârziată apare în toate cumulele care conțin ora.

Reguli de înlocuire: corectat > necorectat (oricând ar sosi); la aceeași stare câștigă calculul mai nou; conținut identic = nimic de
făcut; necorectatul nu înlocuiește niciodată corectatul. NaN = lipsă; 0 = analiza spune că nu a plouat. Lipsa nu devine zero.
Fiecare arhivă are o singură sursă; OPERA și H40B nu pot intra în arhiva radarului ANM."""
import hashlib, json, os, re
from datetime import datetime, timedelta, timezone
import numpy as np

INTERVALE = (1, 3, 6, 12, 24, 48, 72)
PASTRARE_H = 74                     # 72 h + două ore pentru închiderea întârziată a ultimei ore
STARI = ("necorectat", "corectat")
SURSE = ("anm", "opera")            # H40B nu are cumule: nu măsoară lipsa ploii


class Refuz(ValueError):
    """scriere sau însumare interzisă"""


def ora_utc(o):
    if isinstance(o, str):
        if not re.fullmatch(r"\d{10}", o):
            raise Refuz("oră greșită: %r" % o)
        return datetime.strptime(o, "%Y%m%d%H").replace(tzinfo=timezone.utc)
    if o.tzinfo is None:
        raise Refuz("ora trebuie să aibă fus orar")
    o = o.astimezone(timezone.utc)
    if o.minute or o.second or o.microsecond:
        raise Refuz("sfârșitul intervalului trebuie să fie oră fixă")
    return o


def cheie(o):
    return ora_utc(o).strftime("%Y%m%d%H")


def _amprenta(mm):
    a = np.where(np.isfinite(mm), mm, np.nan).astype("<f4")      # un singur fel de NaN
    a = a + np.float32(0)                                        # −0,0 și 0,0 sunt aceeași valoare
    return hashlib.sha256(str(a.shape).encode() + a.tobytes()).hexdigest()


class Arhiva:
    def __init__(self, dosar, sursa, forma):
        if sursa not in SURSE:
            raise Refuz("sursă fără cumule: %s" % sursa)
        self.dosar, self.sursa, self.forma = dosar, sursa, tuple(forma)
        os.makedirs(dosar, exist_ok=True)
        for f in os.listdir(dosar):                              # rest al unei scrieri întrerupte
            if f.endswith(".tmp.npz"):
                os.remove(os.path.join(dosar, f))

    def _cale(self, o):
        return os.path.join(self.dosar, "%s_%s.npz" % (self.sursa, cheie(o)))

    def ore(self):
        r = re.compile(re.escape(self.sursa) + r"_(\d{10})\.npz$")
        return sorted(m.group(1) for m in map(r.match, os.listdir(self.dosar)) if m)

    def citeste(self, o):
        """(mm, meta) sau None dacă ora lipsește ori fișierul nu e întreg (atunci ora e LIPSĂ, nu zero)"""
        p = self._cale(o)
        if not os.path.exists(p):
            return None
        try:
            with np.load(p, allow_pickle=False) as d:
                mm, meta = d["mm"], json.loads(str(d["meta"]))
        except Exception:
            return None
        if mm.shape != self.forma or meta.get("sursa") != self.sursa or meta.get("ora") != cheie(o) or _amprenta(mm) != meta.get("sha256"):
            return None
        return mm, meta

    def pune(self, o, mm, stare, calculat, sursa, detalii=None):
        """„nou”, „inlocuit”, „identic” sau „ignorat”; `calculat` = momentul UTC al analizei care a produs câmpul"""
        k = cheie(o)
        if sursa != self.sursa:
            raise Refuz("arhiva %s nu primește date %s" % (self.sursa, sursa))
        if stare not in STARI:
            raise Refuz("stare necunoscută: %r" % stare)
        if calculat.tzinfo is None or calculat < ora_utc(k):
            raise Refuz("ora %s nu era încheiată la momentul calculului" % k)
        mm = np.asarray(mm, np.float32)
        if mm.shape != self.forma:
            raise Refuz("grilă %s în loc de %s" % (mm.shape, self.forma))
        if np.isinf(mm).any() or (mm[np.isfinite(mm)] < 0).any():
            raise Refuz("valori negative sau infinite")
        meta = {"sursa": sursa, "ora": k, "stare": stare, "calculat": calculat.astimezone(timezone.utc).isoformat(), "sha256": _amprenta(mm),
                "detalii": detalii or {}}
        vechi = self.citeste(k)
        if vechi:
            v = vechi[1]
            if v["sha256"] == meta["sha256"] and v["stare"] == stare:
                return "identic"
            a, b = STARI.index(stare), STARI.index(v["stare"])
            if a < b or (a == b and calculat <= datetime.fromisoformat(v["calculat"])):
                return "ignorat"
        meta["revizie"] = vechi[1]["revizie"] + 1 if vechi else 1
        p = self._cale(k); t = p[:-4] + ".tmp.npz"
        with open(t, "wb") as f:
            np.savez_compressed(f, mm=mm, meta=np.array(json.dumps(meta, ensure_ascii=False)))
            f.flush(); os.fsync(f.fileno())
        os.replace(t, p)
        return "inlocuit" if vechi else "nou"

    def curata(self, acum):
        lim = (acum - timedelta(hours=PASTRARE_H)).astimezone(timezone.utc).strftime("%Y%m%d%H")
        n = [k for k in self.ore() if k < lim]
        for k in n:
            os.remove(self._cale(k))
        return n

    def cumul(self, sfarsit, n):
        """cumulul (sfarsit−n h, sfarsit]. mm = NaN oriunde lipsește măcar o oră; `minim` = suma orelor cunoscute (doar pentru „cel puțin
        X mm”, niciodată afișată drept cumul), NaN unde nu se cunoaște nicio oră; `ore_valide` = câte ore are fiecare punct"""
        if n not in INTERVALE:
            raise Refuz("interval nepermis: %r" % n)
        h = ora_utc(sfarsit); suma = np.zeros(self.forma, np.float64); ok = np.zeros(self.forma, np.uint8)
        lipsa, nec, ver = [], [], []
        for i in range(n - 1, -1, -1):
            k = cheie(h - timedelta(hours=i)); r = self.citeste(k)
            if r is None:
                lipsa.append(k); continue
            mm, meta = r; f = np.isfinite(mm)
            suma[f] += mm[f]; ok += f
            ver.append(k + ":" + meta["sha256"])
            if meta["stare"] == "necorectat":
                nec.append(k)
        plin = ok == n
        return {"sursa": self.sursa, "n": n, "sfarsit": cheie(h), "inceput": cheie(h - timedelta(hours=n)), "mm": np.where(plin, suma, np.nan),
                "minim": np.where(ok > 0, suma, np.nan), "ore_valide": ok, "ore_lipsa": lipsa, "ore_necorectate": nec,
                "stare": "indisponibil" if not plin.any() else "partial" if not plin.all() else "complet", "provizoriu": bool(nec),
                "versiune": hashlib.sha256("|".join(ver).encode()).hexdigest()[:16]}


def verifica_monotonia(cumule, eps=1e-6):
    """Cumulul mai lung nu poate fi mai mic decât cel mai scurt. Se compară NUMAI cumule ale aceleiași surse, cu aceeași oră de sfârșit, și
    numai punctele în care toate cumulele comparate sunt complete. Întoarce (puncte comparate, puncte greșite)."""
    c = sorted(cumule, key=lambda x: x["n"])
    if len({x["sfarsit"] for x in c}) > 1:
        raise Refuz("ore de sfârșit diferite: cumulele nu se compară")
    if len({x["sursa"] for x in c}) > 1:
        raise Refuz("surse diferite: cumulele nu se compară")
    ok = np.logical_and.reduce([np.isfinite(x["mm"]) for x in c]); rau = np.zeros_like(ok)
    for a, b in zip(c, c[1:]):
        rau |= ok & (np.nan_to_num(b["mm"]) < np.nan_to_num(a["mm"]) - eps)
    return int(ok.sum()), int(rau.sum())
