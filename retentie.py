"""Capacitate, retenție și operațiuni facturabile pentru o stocare de obiecte (EXPERIMENTAL: neconectat la niciun serviciu și neimportat de
niciun flux). Nu conține chei, adrese sau apeluri de rețea; `depozit` este orice obiect cu pune(cheie, octeți), sterge(cheie) și lista().

Praguri, stabilite de proprietar la 27.12 pentru R2 ca rezervă gratuită: 7 GB avertizare, 8 GB curățare controlată, 9 GB: orice scriere care ar
depăși se refuză ÎNAINTE de trimitere. Nivelul gratuit este de 10 GB. Spațiul se rezervă sub blocaj, deci două scrieri simultane nu pot trece împreună de prag.

Reguli de siguranță:
  • se șterge numai ce are clasă cunoscută, neprotejată, vârsta minimă depășită și nu apare în niciun manifest păstrat;
  • manifest necitibil, registru stricat sau clasă necunoscută = nu se șterge nimic pe acel temei;
  • ștergerea nereușită nu se socotește spațiu eliberat; dacă nu există date eligibile, se anunță, nu se forțează;
  • o operațiune se numără la încercare, nu la reușită: și cele eșuate se pot factura."""
import hashlib, json, math, os
from datetime import datetime, timedelta, timezone
from blocaj import scriitor, scrie_atomic

GB = 10 ** 9
AVERTIZARE, CURATARE, TINTA, LIMITA = 7 * GB, 8 * GB, 7 * GB, 9 * GB
REZERVA = GB // 4                   # ultimii 0,25 GB sub limită rămân claselor protejate, ca manifestul și corecțiile să se poată scrie
A_GRATUIT, B_GRATUIT = 1_000_000, 10_000_000
A_AVERTIZARE, A_ESENTIAL, A_OPRIRE = 600_000, 800_000, 950_000
B_AVERTIZARE, B_RESTRANGE, B_OPRIRE = 5_000_000, 8_000_000, 9_000_000
CITIRI_VECHI = timedelta(hours=26)
REZERVARE_EXPIRA = timedelta(hours=2)
LOT = 200
MAX_STERGERI = 500                  # pe rulare: ștergerile țin blocajul, iar publicările așteaptă cel mult 60 s
ZI = timedelta(days=1)
# clasa: (protejată, vârsta minimă înainte de curățarea la prag, vârsta normală de expirare, ordinea la curățare)
CLASE = {
    "manifest": (True, None, None, None), "ora_cumul": (True, None, None, None), "cumul": (True, None, None, None), "episod": (True, None, None, None),
    "validare": (True, None, None, None), "model": (False, 3 * ZI, 14 * ZI, 0), "satelit": (False, 7 * ZI, 30 * ZI, 1), "radar_istoric": (False, 14 * ZI, 60 * ZI, 2)}
SCHIMBATOARE = ("produse/index.json", "produse/index.anterior.json")


LOCAL_AVERTIZARE, LOCAL_CURATARE, LOCAL_MAX, LOCAL_LIBER = 80 * GB, 90 * GB, 100 * GB, 20 * GB      # arhiva de pe E:, cu tot cu fișierele .part


def loc_local(arhiva, liber):
    """octeții care mai pot fi scriși în arhiva de pe E:: cel mult 100 GB în total și mereu minimum 20 GB liberi pe partiție. Se cheamă ÎNAINTE de
    transfer, cu mărimea întreagă a fișierului. O valoare necunoscută (partiție absentă) înseamnă 0, nu „destul loc”."""
    if arhiva is None or liber is None or arhiva < 0 or liber < 0:
        return 0
    return max(0, min(LOCAL_MAX - arhiva, liber - LOCAL_LIBER))


def nivel_local(arhiva, liber):
    if loc_local(arhiva, liber) == 0:
        return "blocare"
    return "curățare" if arhiva >= LOCAL_CURATARE else "avertizare" if arhiva >= LOCAL_AVERTIZARE else "normal"


class PreaPlin(RuntimeError):
    """scrierea ar depăși capacitatea"""


class PreaMulteOperatiuni(RuntimeError):
    """scrierea ar apropia luna de operațiunile cu plată"""


class Nesigur(RuntimeError):
    """registrul sau manifestul nu se poate citi: nu se scrie și nu se șterge"""


def cost_luna(varfuri, a, b, zile=31, tva=.21, domeniu_an=0.0, tarif=.0185):
    """costul lunii, după regulile publicate R2 Standard din 2027: media vârfurilor ZILNICE, în GB-lună de 30 de zile, rotunjită în sus; peste
    pragul gratuit, operațiunile se plătesc pe milion ÎNCEPUT. Domeniul se împarte la 12. Fără conversie: 1 $ se ia drept 1 €, prudent."""
    gb = math.ceil(sum(varfuri) / len(varfuri) * zile / 30 / GB - 1e-9) if varfuri else 0
    st = max(0, gb - 10) * tarif; oa = math.ceil(max(0, a - A_GRATUIT) / 1e6) * 4.5; ob = math.ceil(max(0, b - B_GRATUIT) / 1e6) * .36
    return {"stocare": round(st, 4), "operatiuni_A": oa, "operatiuni_B": round(ob, 2), "domeniu": round(domeniu_an / 12, 4), "total_cu_tva": math.ceil((st + oa + ob + domeniu_an / 12) * (1 + tva) * 100 - 1e-6) / 100}


class Coordonator:
    def __init__(self, dosar, depozit, ceas=lambda: datetime.now(timezone.utc)):
        self.dosar, self.depozit, self.ceas, self.cale = dosar, depozit, ceas, os.path.join(dosar, "registru.json")

    # --- registrul
    def _citeste(self):
        if not os.path.exists(self.cale):
            return {"schema": 1, "obiecte": {}, "rezervari": {}, "op": {}, "varf": {}, "citiri": None}
        try:
            with open(self.cale, encoding="utf-8") as f:
                q = json.load(f)
            r = q["registru"]
            if r["schema"] != 1 or hashlib.sha256(self._corp(r)).hexdigest() != q["sha256"]:
                raise ValueError
            return r
        except (OSError, ValueError, KeyError, TypeError):
            raise Nesigur("registrul nu se poate citi; este necesară reconstruirea din listă") from None

    @staticmethod
    def _corp(r):
        return json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()

    def _scrie(self, r):
        z = self.ceas().strftime("%Y-%m-%d"); r["varf"][z] = max(r["varf"].get(z, 0), self._ocupat(r))
        for v in sorted(r["varf"])[:-70]:
            del r["varf"][v]
        scrie_atomic(self.cale, json.dumps({"registru": r, "sha256": hashlib.sha256(self._corp(r)).hexdigest()}, ensure_ascii=False).encode())

    @staticmethod
    def _ocupat(r):
        return sum(o["octeti"] for o in r["obiecte"].values()) + sum(o["octeti"] for o in r["rezervari"].values())

    def _luna(self, r):
        return r["op"].setdefault(self.ceas().strftime("%Y-%m"), {"A": 0, "B": 0})

    # --- scrierea
    def scrie(self, cheie, b, clasa):
        """„scris” sau „exista”. Rezervă spațiul și numără operațiunea înainte de trimitere; un rezultat necunoscut rămâne rezervat."""
        if clasa not in CLASE:
            raise ValueError("clasă necunoscută: %r" % clasa)
        n, h, prot = len(b), hashlib.sha256(b).hexdigest(), CLASE[clasa][0]; rid = os.urandom(8).hex(); schimb = cheie in SCHIMBATOARE
        with scriitor(self.dosar, 60):
            r = self._citeste(); acum = self.ceas(); o = r["obiecte"].get(cheie)
            if o and not schimb:
                if o.get("sha256") != h:
                    raise ValueError("%s există cu alt conținut" % cheie)
                o["folosit"] = acum.isoformat(); self._scrie(r); return "exista"      # refolosit: vârsta se socotește de acum
            if any(x["cheie"] == cheie for x in r["rezervari"].values()) and not schimb:
                raise Nesigur("%s are o scriere neterminată; întâi reconcilierea" % cheie)
            if self._ocupat(r) + n > LIMITA - (0 if prot else REZERVA):
                raise PreaPlin("%s: %.3f GB ocupați, %.3f GB noi" % (cheie, self._ocupat(r) / GB, n / GB))
            op = self._luna(r)
            if op["A"] >= (A_OPRIRE if prot else A_ESENTIAL):
                raise PreaMulteOperatiuni("%d operațiuni de clasa A luna aceasta" % op["A"])
            op["A"] += 1; r["rezervari"][rid] = {"cheie": cheie, "octeti": n, "sha256": h, "clasa": clasa, "la": acum.isoformat()}; self._scrie(r)
        self.depozit.pune(cheie, b)                              # în afara blocajului; la eroare rezervarea rămâne până la reconciliere
        with scriitor(self.dosar, 60):
            r = self._citeste(); x = r["rezervari"].pop(rid, None)
            if x:
                r["obiecte"][cheie] = {"octeti": n, "sha256": h, "clasa": clasa, "creat": x["la"], "folosit": x["la"]}
            self._scrie(r)
        return "scris"

    # --- curățarea
    @staticmethod
    def _eligibile(r, folosite, acum, la_prag):
        L = []
        for k, o in r["obiecte"].items():
            c = CLASE.get(o["clasa"])
            if c is None or c[0] or o.get("protejat") or k in folosite or k in SCHIMBATOARE:
                continue
            v = acum - datetime.fromisoformat(o["folosit"])
            if v > c[2]:
                L.append(((-1, o["folosit"], k), k))             # expirate: primele, la orice nivel de ocupare
            elif la_prag and v > c[1]:
                L.append(((c[3], o["folosit"], k), k))
        return [k for _, k in sorted(L)]

    def curata(self, manifest):
        """`manifest()` = mulțimea cheilor folosite de TOATE manifestele păstrate, sau None dacă vreunul nu se poate citi. Rulează sub blocaj, deci
        nicio publicare prin coordonator nu se poate strecura între verificare și ștergere. Întoarce raportul."""
        with scriitor(self.dosar, 60):
            r = self._citeste(); acum = self.ceas(); inainte = self._ocupat(r); sterse, esec = [], []
            folosite = manifest()
            if folosite is None:
                return {"motiv": "manifest necitibil: nu s-a șters nimic", "alerta": True, "inainte": inainte, "dupa": inainte, "sterse": 0, "esecuri": 0}
            la_prag = inainte >= CURATARE or (bool(r.get("curatare_neterminata")) and inainte > TINTA); L = self._eligibile(r, folosite, acum, la_prag); expirate = set(self._eligibile(r, folosite, acum, False))
            rest = False
            for i, k in enumerate(L):
                if k not in expirate and self._ocupat(r) <= TINTA:
                    break
                if len(sterse) + len(esec) >= MAX_STERGERI:
                    rest = True; break
                if i and i % LOT == 0:                           # manifestul se recitește la fiecare lot, pentru scriitori din afara coordonatorului
                    f2 = manifest(); self._scrie(r)
                    if f2 is None:
                        break
                    folosite = folosite | f2
                if k in folosite:
                    continue
                try:
                    self.depozit.sterge(k)
                except Exception:                                # rezultat necunoscut: obiectul rămâne socotit
                    esec.append(k); continue
                del r["obiecte"][k]; sterse.append(k)
            r["curatare_neterminata"] = rest and la_prag; self._scrie(r); dupa = self._ocupat(r)
        if la_prag and dupa > TINTA:
            m = "ștergeri eșuate" if esec else "continuă la rularea următoare" if rest else "nu mai există date eligibile"
        else:
            m = "ținta atinsă" if la_prag else "sub prag: numai expirate" if sterse else "nimic de făcut"
        return {"motiv": m, "alerta": bool(esec) or (la_prag and dupa > TINTA and not rest), "inainte": inainte, "dupa": dupa, "sterse": len(sterse), "esecuri": len(esec)}

    def reconciliaza(self, reconstruieste=False):
        """aduce registrul la lista reală a depozitului. Obiectele necunoscute intră la ocupare, cu clasa „necunoscut”: nu se șterg niciodată singure.
        Lista costă operațiuni de clasa A (una la 1 000 de obiecte)."""
        T = self.ceas()
        with scriitor(self.dosar, 60):
            try:
                r = self._citeste()
            except Nesigur:
                if not reconstruieste:
                    raise
                r = {"schema": 1, "obiecte": {}, "rezervari": {}, "op": {T.strftime("%Y-%m"): {"A": A_ESENTIAL, "B": 0}}, "varf": {}, "citiri": None}   # numărătoarea pierdută se ia prudent
            real = self.depozit.lista(); self._luna(r)["A"] += max(1, math.ceil(len(real) / 1000)); dif = {"necunoscute": 0, "lipsa": 0, "marime": 0, "rezervari": 0}
            for i, x in list(r["rezervari"].items()):
                if x["cheie"] in real and (x["cheie"] in SCHIMBATOARE or real[x["cheie"]] == x["octeti"]):
                    r["obiecte"][x["cheie"]] = {"octeti": real[x["cheie"]], "sha256": x["sha256"], "clasa": x["clasa"], "creat": x["la"], "folosit": x["la"]}
                elif T - datetime.fromisoformat(x["la"]) <= REZERVARE_EXPIRA:
                    continue                                     # poate fi încă în curs
                del r["rezervari"][i]; dif["rezervari"] += 1
            for k in [k for k in r["obiecte"] if k not in real]:
                del r["obiecte"][k]; dif["lipsa"] += 1
            for k, n in real.items():
                if k not in r["obiecte"] and not any(x["cheie"] == k for x in r["rezervari"].values()):
                    r["obiecte"][k] = {"octeti": n, "sha256": None, "clasa": "necunoscut", "creat": T.isoformat(), "folosit": T.isoformat()}; dif["necunoscute"] += 1
                elif k in r["obiecte"] and r["obiecte"][k]["octeti"] != n:
                    r["obiecte"][k]["octeti"] = n; dif["marime"] += 1
            self._scrie(r)
        return dif

    def raporteaza_citiri(self, n, la):
        """citirile publice (clasa B) nu trec prin coordonator: vin numai din statistica furnizorului"""
        with scriitor(self.dosar, 60):
            r = self._citeste(); r["citiri"] = {"n": int(n), "la": la.isoformat(), "luna": la.strftime("%Y-%m")}; self._scrie(r)

    def protejeaza_episod(self, chei):
        """marchează obiectele unui episod important; lipsa unuia este eroare, nu tăcere"""
        with scriitor(self.dosar, 60):
            r = self._citeste(); lipsa = [k for k in chei if k not in r["obiecte"]]
            if lipsa:
                raise KeyError("obiecte lipsă din episod: %s" % lipsa[:5])
            for k in chei:
                r["obiecte"][k]["protejat"] = True
            self._scrie(r)

    def stare(self):
        """nivelul, alertele și costul estimat. Ce nu se știe apare „necunoscut”, nu zero."""
        r = self._citeste(); T = self.ceas(); n = self._ocupat(r); op = r["op"].get(T.strftime("%Y-%m"), {"A": 0}); al = []
        niv = "blocare" if n >= LIMITA - REZERVA else "curățare" if n >= CURATARE else "avertizare" if n >= AVERTIZARE else "normal"
        if niv != "normal":
            al.append("capacitate: %s, %.1f GB" % (niv, n / GB))
        prot = sum(o["octeti"] for o in r["obiecte"].values() if o.get("protejat") or CLASE.get(o["clasa"], (True,))[0])
        if prot >= AVERTIZARE:
            al.append("datele protejate ocupă singure %.1f GB" % (prot / GB))
        if op["A"] >= A_AVERTIZARE:
            al.append("scrieri și liste: %d din %d gratuite" % (op["A"], A_GRATUIT))
        c = r["citiri"]; b = c["n"] if c and c["luna"] == T.strftime("%Y-%m") and T - datetime.fromisoformat(c["la"]) <= CITIRI_VECHI else None
        act = "necunoscut" if b is None else "oprește accesul public" if b >= B_OPRIRE else "restrânge accesul" if b >= B_RESTRANGE else "avertizare" if b >= B_AVERTIZARE else "normal"
        if act != "normal":
            al.append("citiri publice: %s" % act)
        v = [x for z, x in r["varf"].items() if z.startswith(T.strftime("%Y-%m"))]
        return {"nivel": niv, "octeti": n, "protejat": prot, "A": op["A"], "B": b, "citiri": act, "alerte": al, "cost": cost_luna(v, op["A"], b) if b is not None else None}
