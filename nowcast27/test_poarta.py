"""ADV-03, ADV-08 … ADV-16 și regulile porții. Numai date construite: niciun lot, niciun scor de candidat."""
import datetime as dt, json, math, os, sys, unittest
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import evaluator as ev, poarta as p
from unittest import mock
import copy, hashlib, tempfile
import dosar as ds
C0 = p.config(); n_ = np.nan
PRIM = ("galati_60", 120, 5.); CONF = [tuple(x) for x in C0["celule"]["confirmare"]]; NER = [(d, t, q) for d in ("galati_60", "galati_100") for t in (120, 180) for q in (.5, 2.)]; STRATE = [PRIM] + CONF + NER
REPETARI = dict(repetari=400, simulari_putere=60)              # numai pentru viteza testelor; valorile aprobate se verifică în test_valorile_aprobate
def setUpModule(): q = mock.patch.dict(p.APROBATE["statistica"], REPETARI); q.start(); unittest.addModuleCleanup(q.stop)
def inghetat(f=None):
    """o configurație construită, înghețată numai în memorie; nu este cea din depozit"""
    D = json.loads(C0.octeti); D["stare"] = "inghetat"; D["alarme"]["pofd_referinta_calibrare"] = {"|".join(map(str, x)): 2. for x in STRATE}; D["abatere_episod_calibrare_pp"] = 15.; D["statistica"].update(REPETARI); D["efect_alternativ"] = {"castig_pod_pp": 20., "neregresie_pp": 3., "reducere_fa": .1}; D["lot"] = {"pas_emitere_min": 60, "episoade_planificate": 40}
    if f: f(D)
    return p.Config(json.dumps(D).encode())
def tabele(pod_a=.4, pod_b=.6, fa_a=100, fa_b=90, n=40, umezi=200, sam=1):
    r = np.random.default_rng(sam); z = r.normal(0, .05, n); A = []; B = []
    for k in range(n): h = lambda q: int(round(umezi * min(max(q + z[k], 0), 1))); A.append([h(pod_a), umezi - h(pod_a), fa_a, 5000 - fa_a]); B.append([h(pod_b), umezi - h(pod_b), fa_b, 5000 - fa_b])
    return np.array(A), np.array(B)
Z0 = dt.datetime(2027, 4, 2); iso = lambda x: x.strftime("%Y-%m-%dT%H:%M:%SZ"); sha = lambda b: hashlib.sha256(b).hexdigest(); ora = lambda h: Z0 + dt.timedelta(hours=h)
def calibrari(n=40, sam=9, zgomot=.02):
    """perechi pe episoade, cu orele uscate de după fiecare episod cuprinse în numitor, ca în lot; abaterea are o parte comună tuturor straturilor și una proprie"""
    r = np.random.default_rng(sam); T = {}; z = r.normal(0, zgomot, n)
    for k in STRATE: A, B = tabele(n=n, sam=3); A[:, 3] += 62400; B[:, 3] += 62400; q = np.clip(A[:, 0] / 200 + .1 + z + r.normal(0, zgomot / 2, n), 0, 1); B[:, 0] = np.rint(200 * q); B[:, 1] = 200 - B[:, 0]; T["|".join(map(str, k))] = {"referinta": A.tolist(), "comparator": B.tolist()}
    return T
def lume(S=None, n=40, pas=13):
    """un lot construit întreg: o oră umedă la fiecare 13 ore, câte o emitere pe oră. Întoarce obiectele, încă nescrise"""
    S = {**{x: tabele(n=n) for x in STRATE}, **(S or {})}; H = n * pas + 4; W = {5 + pas * k: k for k in range(n)}; E = []; zero = [0, 0, 0, 0]
    for h in range(H - 3):
        cz = {}
        for d, l in sorted({x[:2] for x in STRATE}):
            k = W.get(h + l // 60); g = {}
            for q in (.5, 2., 5.):
                A, B = ([0, 0, 0, 5200],) * 2 if k is None else ([float(v) if v != int(v) else int(v) for v in X[k]] for X in S[d, l, q]); N, u = sum(A), A[0] + A[1]; g[repr(q)] = {"referinta": list(A), "candidat": list(B), "acoperire": {"toti": [N, N], "ploaie": [u, u], "halou": [1000, 1000] if u else [0, 0]}}
            cz["%s|%d" % (d, l)] = {"valabil": iso(ora(h) + dt.timedelta(minutes=l)), "praguri": g}
        E.append({"T0": iso(ora(h)), "intrari": ["r%04d" % h], "cazuri": cz})
    cal = calibrari(); ce = [Z0 - dt.timedelta(days=100 - k) for k in range(40)]
    return {"config": json.loads(inghetat().octeti), "calibrare": {"sursa": "construit", "socoteala": ds.SOCOTEALA, "perioada": [iso(ce[0]), iso(Z0 - dt.timedelta(days=50))], "episoade": [{"id": "c%d" % k, "inceput": iso(x), "sfarsit": iso(x + dt.timedelta(hours=9))} for k, x in enumerate(ce)], "tabele": cal}, "adevar": {"sursa": "construit", "perioada": [iso(ce[0]), iso(ce[-1])], "perechi": 500},
            "intrari": {"fisiere": {"r%04d" % h: {"sha256": sha(b"%d" % h), "vazut": iso(ora(h) - dt.timedelta(minutes=9)), "prelucrat": iso(ora(h) - dt.timedelta(minutes=5)), "reprocesat": False} for h in range(H - 3)}}, "emiteri": {"lot": {"inceput": iso(Z0), "sfarsit": iso(ora(H - 4))}, "emiteri": E},
            "ore": {"inceput": iso(Z0), "umed": [h in W for h in range(H)], "acoperire": [[99, 100]] * H, "sinoptic": {iso(ora(h)): "s%d" % k for h, k in W.items()}}, "dovezi": {"s%d" % k: "analiza %d" % k for k in range(n)}, "candidat": "cod B", "referinta": "cod A", "pre": {}, "date": "construite", "martor": {}}
def leaga(L):
    """completează amprentele și mărimile din calibrare, ca la o înghețare corectă"""
    C = L["config"]; o = lambda x: json.dumps(x).encode(); K = {x: [np.array(v[q], float) for q in ("referinta", "comparator")] for x in STRATE for v in [L["calibrare"]["tabele"]["|".join(map(str, x))]]}
    C["alarme"]["pofd_referinta_calibrare"] = {"|".join(map(str, x)): float(p.masuri(a.sum(0))["POFD"]) for x, (a, _) in K.items()}; C["abatere_episod_calibrare_pp"] = p.abatere_pod(*K[PRIM], C0); C["calibrare_referinta"] = {"sha256": sha(o(L["calibrare"])), "perioada": L["calibrare"]["perioada"]}; C["adevar"] = {"sursa": L["adevar"]["sursa"], "calibrare_sha256": sha(o(L["adevar"])), "calibrare_perioada": L["adevar"]["perioada"]}; return L
def verdict(L, f=None, brut=None, martor=True):
    """scrie dosarul pe disc și îl judecă. f schimbă lucrurile după înghețare; brut schimbă octeții după calculul amprentelor"""
    L = leaga(L); f and f(L); o = lambda x: json.dumps(x).encode()
    with tempfile.TemporaryDirectory() as d:
        B = {"configuratie": o(L["config"]), "calibrare": o(L["calibrare"]), "adevar": o(L["adevar"]), "intrari": o(L["intrari"]), "emiteri": o(L["emiteri"]), "ore": o(L["ore"]), "candidat": L["candidat"].encode(), "referinta": L["referinta"].encode()}
        B["preinregistrare"] = o({"config_sha256": sha(B["configuratie"]), "candidat_sha256": sha(B["candidat"]), "referinta_sha256": sha(B["referinta"]), "calibrare_sha256": sha(B["calibrare"]), "adevar_sha256": sha(B["adevar"]), "lot_inceput": L["emiteri"]["lot"]["inceput"], "commit": "c" * 40, **L["pre"]})
        D = {"schema": 1, "date": L["date"], "fisiere": {k: {"cale": k + ".json", "sha256": sha(b)} for k, b in B.items()}, "dovezi": {k: {"cale": "dovezi/" + k, "sha256": sha(v.encode())} for k, v in L["dovezi"].items()}}; os.mkdir(os.path.join(d, "dovezi")); B.update({"dovezi/" + k: v.encode() for k, v in L["dovezi"].items()}); pre = sha(B["preinregistrare"]); brut and brut(D, B)
        for k, b in B.items(): open(os.path.join(d, k if "/" in k else k + ".json"), "wb").write(b)
        open(os.path.join(d, "dosar.json"), "wb").write(D if isinstance(D, bytes) else json.dumps(D).encode()); return ds.judeca(d, martor if callable(martor) else (lambda c: {"momentul": iso(Z0 - dt.timedelta(days=1)), "preinregistrare_sha256": pre, **L["martor"]}) if martor else None)
_L = {}
def nou(n=40, S=None):
    if S is None: _L.setdefault(n, json.dumps(lume(n=n))); return json.loads(_L[n])
    return lume(S, n)
def patrat(n, r, c, l, v=6., l2=None): X = np.zeros((n, n)); X[r:r + l, c:c + (l2 or l)] = v; return X


class Configuratia(unittest.TestCase):
    def test_amprenta_si_nehotarate(s):
        b = open(os.path.join(p.AICI, "poarta.json"), "rb").read(); s.assertEqual(C0.sha256, hashlib.sha256(b).hexdigest()); s.assertTrue({"abatere_episod_calibrare_pp", "alarme.pofd_referinta_calibrare", "adevar.sursa", "calibrare_referinta.sha256", "lot.pas_emitere_min"} <= set(p.nehotarate(C0))); s.assertEqual(C0["stare"], "propunere")
        def f(L): L["config"] = {**json.loads(C0.octeti), "lot": L["config"]["lot"], "statistica": L["config"]["statistica"]}
        v, m, _ = verdict(nou(), f); s.assertEqual(v, p.NECONCLUDENT); s.assertIn("„propunere”", " ".join(m)); s.assertIn("nehotărâte", " ".join(m))
    def test_schema_stricta(s):
        D = json.loads(C0.octeti); D["altceva"] = 1
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f: json.dump(D, f); f.flush(); s.assertRaises(ValueError, p.config, f.name)
        for b in (b'{"a":1,"a":2}', b'{"a":NaN}', b'{"a":-Infinity}'): s.assertRaises(ValueError, p.json_strict, b)
    def test_valorile_aprobate(s):
        s.assertEqual((C0["celule"]["primara"], C0["episoade"]["minim"], C0["episoade"]["ore_uscate"], C0["obiecte"]["arie_min"], C0["obiecte"]["iou_min"], C0["pod_csi_pierdere_pp"], C0["statistica"]["repetari"], C0["alarme"]["marja_pp"], C0["alarme"]["marja_parte_din_referinta"]), (["galati_60", 120, 5.], 30, 12., .5, .2, 1., 10000, .25, .05))
        with mock.patch.dict(p.APROBATE["statistica"], dict(repetari=10000, simulari_putere=400)): ds.config_valida(C0)
    def test_R52_1_reguli_relaxate(s):
        """nicio regulă aprobată nu se poate schimba, nici cu amprentele refăcute"""
        def sc(*c): return lambda L: [L["config"]] and _pune(L["config"], c[:-1], c[-1])
        for c in (("castig_pod_pp", -100), ("castig_pod_pp", 9.9), ("castig_pod_pp", True), ("statistica", "alfa", .2), ("statistica", "putere", 0), ("episoade", "minim", 3), ("acoperire", "toti", 0), ("alarme", "marja_pp", 5.), ("alarme", "marja_parte_din_referinta", 1), ("pod_csi_pierdere_pp", 50), ("obiecte", "iou_min", 0), ("celule", "confirmare", []), ("efect_alternativ", "castig_pod_pp", 5), ("lot", "episoade_planificate", 3), ("lot", "pas_emitere_min", 0), ("abatere_episod_calibrare_pp", 0), ("alarme", "pofd_referinta_calibrare", {}), ("adevar", "calibrare_sha256", "x")):
            v, m, _ = verdict(nou(), sc(*c)); s.assertEqual(v, p.NECONCLUDENT, c); s.assertTrue(m[0].startswith("dosar nevalid"), (c, m[:1]))
def _pune(D, c, v):
    for k in c[:-1]: D = D[k]
    D[c[-1]] = v


class Judecata(unittest.TestCase):
    def j(s, S=None, f=None, n=40, **k): return verdict(nou(n, S), f, **k)
    def nec(s, q, f=None, **k): v, m, _ = s.j(f=f, **k); s.assertEqual(v, p.NECONCLUDENT, q); s.assertIn(q, " ".join(m)); return m
    def test_pozitiv_numai_pe_date_construite(s):
        v, m, d = s.j(); s.assertEqual((v, m), (ds.ADMIS_CONSTRUIT, [])); s.assertNotEqual(v, p.ADMIS); s.assertEqual(d["episoade"], 40); s.assertGreater(d["putere"]["jos"], .8); print("DOSAR| puterea pe date construite:", d["putere"])
        m = s.nec("martorul real", lambda L: L.update(date="reale")); s.assertEqual(len(m), 1, "aceleași fișiere, numite reale, nu pot fi ADMISE")
    def test_A1_fiecare_lipsa_din_dosar_opreste(s):
        for r in ds.ROLURI: s.nec("dosar nevalid", brut=lambda D, B: D["fisiere"].pop(r)); s.nec("dosar nevalid", brut=lambda D, B: B.pop(r)); s.nec("amprenta", brut=lambda D, B: B.update({r: B[r] + b" "}))
        s.nec("amprenta", brut=lambda D, B: B.update({"dovezi/s3": b"altceva"})); s.assertEqual(ds.judeca("/nu/exista")[0], p.NECONCLUDENT); s.nec("în afara dosarului", brut=lambda D, B: D["fisiere"]["ore"].update(cale="../ore.json"))
    def test_R52_1_acoperirea(s):
        caz = lambda L: L["emiteri"]["emiteri"][3]["cazuri"]["galati_60|120"]["praguri"]["5.0"]
        for w in ({"toti": n_, "ploaie": n_, "halou": n_}, {"toti": 2, "ploaie": 2, "halou": 2}, {"toti": [1, 1], "ploaie": [1, 1]}, {"toti": [10400, 5200], "ploaie": [200, 200], "halou": [1000, 1000]}, {"toti": [5300, 5300], "ploaie": [200, 200], "halou": [0, 0]}, {"toti": [5200, 5200], "ploaie": [0, 0], "halou": [1000, 1000]}, {"toti": [5200, 5200], "ploaie": [200, 200], "halou": [0, 0]}, {"toti": [5200., 5200], "ploaie": [200, 200], "halou": [1, 1]}, {"toti": [True, 5200], "ploaie": [0, 200], "halou": [0, 1]}, {"toti": [5200, 5200], "ploaie": [200, 200], "halou": None}): s.nec("dosar nevalid", lambda L: caz(L).update(acoperire=w))
        def slab(L):
            for e in L["emiteri"]["emiteri"]:
                w = e["cazuri"]["galati_60|120"]["praguri"]["5.0"]["acoperire"]
                if w["ploaie"][1]: w["ploaie"][0] = 100; w["toti"][0] -= 100
        s.nec("nu se poate atribui candidatului", slab)
    def test_R52_1_emiterile(s):
        def dub(L): L["emiteri"]["emiteri"] = [L["emiteri"]["emiteri"][0]] * 100
        s.nec("repetate", dub); s.nec("așteptate", lambda L: L["emiteri"].update(emiteri=L["emiteri"]["emiteri"][:400])); e = lambda L: L["emiteri"]["emiteri"][7]
        for f in (lambda L: e(L).update(T0="a"), lambda L: e(L).update(T0="2027-02-30T00:00:00Z"), lambda L: e(L).update(T0="2027-04-02T07:30:00Z"), lambda L: e(L).update(T0=7), lambda L: e(L)["cazuri"].pop("galati_60|120"), lambda L: e(L)["cazuri"]["galati_60|120"].update(valabil=iso(ora(8))), lambda L: e(L).update(intrari=[]), lambda L: e(L).update(intrari=["x"]), lambda L: e(L).update(intrari=["r0007"] * 2), lambda L: L["emiteri"]["lot"].update(inceput="b"), lambda L: L["emiteri"]["lot"].update(sfarsit="2020-01-01T00:00:00Z"), lambda L: e(L).update(putere=1)): s.nec("dosar nevalid", f)
    def test_R52_2_puterea_declarata_nu_exista(s):
        for w in (1, 9): s.nec("dosar nevalid", brut=lambda D, B: D.update(putere=w))
        def zg(L): L["calibrare"]["tabele"] = calibrari(zgomot=.3); leaga(L)
        s.nec("puterea porții întregi", zg)
    def test_R52_2_scurgeri_si_provenienta(s):
        i = lambda L: L["intrari"]["fisiere"]["r0009"]
        for q, f in (("după emiterea", lambda L: i(L).update(prelucrat=iso(ora(9) + dt.timedelta(seconds=1)))), ("înainte de a fi văzută", lambda L: i(L).update(vazut=iso(ora(9)))), ("NON_NRT", lambda L: i(L).update(reprocesat=True)), ("sha256", lambda L: i(L).update(sha256="x")), ("același fișier", lambda L: L.update(candidat="cod A")), ("preînregistrat", lambda L: L["pre"].update(candidat_sha256="d" * 64)), ("preînregistrat", lambda L: L["pre"].update(config_sha256="d" * 64)), ("preînregistrat", lambda L: L["pre"].update(lot_inceput="2027-04-03T00:00:00Z")),
                     ("înaintea lotului", lambda L: L["martor"].update(momentul=iso(Z0))), ("după calibrare", lambda L: L["martor"].update(momentul="2027-01-01T00:00:00Z")), ("altă preînregistrare", lambda L: L["martor"].update(preinregistrare_sha256="e" * 64)), ("dosar nevalid", lambda L: L["martor"].update(momentul="a"))): s.nec(q, f)
        s.nec("lipsește martorul", martor=None)
        def pica(c): raise OSError("fără rețea")
        s.nec("eroare neprevăzută", martor=pica)
    def test_R52_2_calibrarea(s):
        def peste(L): L["adevar"]["perioada"][1] = iso(ora(50)); leaga(L)
        s.nec("anterioară lotului", peste); s.nec("calibrarea nu este cea din configurație", lambda L: L["calibrare"].update(sursa="alta")); s.nec("adevărul nu este cel calibrat", lambda L: L["adevar"].update(perechi=3)); s.nec("abaterea între episoade", lambda L: L["config"].update(abatere_episod_calibrare_pp=1.)); s.nec("POFD de referință", lambda L: L["config"]["alarme"]["pofd_referinta_calibrare"].update({"galati_60|120|5.0": 90.}))
        def sup(L): L["calibrare"]["episoade"][4]["sfarsit"] = L["calibrare"]["episoade"][5]["sfarsit"]; leaga(L)
        def dub(L): L["calibrare"]["episoade"][4]["id"] = "c5"; leaga(L)
        s.nec("suprapuse", sup); s.nec("repetate", dub)
    def test_R52_2_episoadele_din_dosar(s):
        o = lambda h: iso(ora(h))
        def fara(L):
            for k in range(12): L["ore"]["sinoptic"].pop(o(5 + 13 * k)); L["dovezi"].pop("s%d" % k)
        s.nec("episoade umede din 30", fara); s.nec("dovadă sinoptică lipsă", lambda L: L["dovezi"].pop("s3")); s.nec("repetate", lambda L: L["dovezi"].update(s3="analiza 4")); s.nec("declarată uscată", lambda L: L["ore"]["umed"].__setitem__(18, False)); s.nec("dosar nevalid", lambda L: L["ore"]["umed"].__setitem__(18, "da")); s.nec("dosar nevalid", lambda L: L["ore"]["acoperire"].__setitem__(18, [3, 2])); s.nec("grila episoadelor", lambda L: [L["ore"][k].pop() for k in ("umed", "acoperire")])
    def test_alarme_in_ore_uscate(s):
        def f(L): y = L["emiteri"]["emiteri"][10]["cazuri"]["galati_60|120"]["praguri"]["5.0"]; y["candidat"] = [0, 0, 900, 4300]; y["acoperire"]["halou"] = [100, 100]
        v, m, _ = s.j(f=f); s.assertEqual(v, p.RESPINS); s.assertIn("mai multe alarme false", m[0])
    def test_alarme_intr_un_singur_strat(s): v, m, _ = s.j({NER[3]: tabele(fa_b=101)}); s.assertEqual(v, p.RESPINS); s.assertIn("mai multe alarme false", m[0])
    def test_alarme_resping_si_la_putine_episoade(s): v, _, _ = s.j({x: tabele(fa_b=120, n=6) for x in STRATE}, n=6); s.assertEqual(v, p.RESPINS)
    def test_castig_prea_mic(s): v, m, _ = s.j({PRIM: tabele(pod_b=.45)}); s.assertEqual(v, p.RESPINS); s.assertIn("celula primară", m[0])
    def test_regresie_la_prag_mic(s): v, m, _ = s.j({NER[0]: tabele(pod_b=.39)}); s.assertEqual(v, p.RESPINS); s.assertTrue(any("scade" in x for x in m))
    def test_putine_episoade(s): s.nec("29 episoade umede din 30", n=29)
    def test_strat_lipsa(s): s.nec("dosar nevalid", lambda L: [e["cazuri"]["galati_60|120"]["praguri"].pop("2.0") for e in L["emiteri"]["emiteri"]])
    def test_identic_cu_referinta(s):
        A, _ = tabele(); v, m, d = s.j({x: (A, A) for x in STRATE}); s.assertEqual(v, p.RESPINS); s.assertEqual([x for x in m if "alarme" in x or "scade" in x], [], "fără câștig, dar nu este regresie")
    def test_pixeli_umezi_putini(s):
        A, B = tabele(); A[0, :2] = (0, 10); B[0, :2] = (10, 0); d = p.diferente(A, B, inghetat()); A2, B2 = A.copy(), B.copy(); A2[0, :2] = B2[0, :2] = (5, 5); s.assertEqual(d["POD"][0], p.diferente(A2, B2, inghetat())["POD"][0], "nu intră la POD"); B[0, 2:] = (1000, 4000); s.assertGreater(p.diferente(A, B, inghetat())["FA"][0], d["FA"][0], "dar intră la alarme")
    def test_tabele_nevalide(s):
        A, B = tabele(); X = B.astype(float); X[0, 1] += 5; Y = B.astype(float); Y[0, 0] = -1; Z = B.astype(float); Z[0, 0] = n_
        for q in (X, Y, Z, B[:5], B[:0]): s.assertRaises(ValueError, p.diferente, A, q, inghetat())
        for q in ([1, 2, 3], [1, 2, 3, n_], [1.5, 198.5, 90, 4910], [-1, 201, 90, 4910], [80, 125, 90, 4905], ["80", 120, 90, 4910]): s.nec("dosar nevalid", lambda L: L["emiteri"]["emiteri"][3]["cazuri"]["galati_60|120"]["praguri"]["5.0"].update(candidat=q))
    def test_holm(s): s.assertEqual(p.holm({"a": .01, "b": .02, "c": .04}, .05), {"a": True, "b": True, "c": True}); s.assertEqual(p.holm({"a": .01, "b": .03, "c": .04}, .05), {"a": True, "b": False, "c": False})
    def test_un_singur_episod(s): A, B = tabele(pod_b=.4); B[0, 0] = 200; B[0, 1] = 0; a, b = p.fara_un_episod(A, B); s.assertLess(a, .01); s.assertGreater(b, .5)
    def test_marja_alarmelor(s): A, B = tabele(fa_b=100); B[:20, 2] -= 90; B[:20, 3] += 90; B[20:, 2] += 90; B[20:, 3] -= 90; v, m, _ = s.j({PRIM: (A, B)}); s.assertEqual(v, p.NECONCLUDENT); s.assertIn("limita de sus a POFD", " ".join(m))
    def test_A2_puterea_portii_intregi(s):
        """la un efect real de exact +10 pp, cerința „câștig punctual ≥ 10 pp” ține singură puterea la cel mult jumătate, deși testul simplu pare suficient"""
        s.assertAlmostEqual(p.putere(15., 30, C0), .9774, 2); C = inghetat(lambda D: D["statistica"].update(repetari=200)); K = lambda z: {x: tuple(np.array(v[q]) for q in ("referinta", "comparator")) for x in STRATE for v in [calibrari(zgomot=z)["|".join(map(str, x))]]}; M = K(.03); R = {(a, b): p.putere_poarta(M, 30, C, a, b, .1) for a, b in ((10., 3.), (20., 3.), (20., 0.))}; print("PUTERE| (efect la 5 mm/h, la 0,5 și 2 mm/h):", R)
        s.assertLess(R[10., 3.]["putere"], .7); s.assertGreater(R[20., 3.]["putere"], .9); s.assertLess(R[20., 0.]["putere"], .8, "fără un câștig real la pragurile mici, regula «Δ ≥ 0 în fiecare strat» lasă puterea mică"); s.assertLess(R[20., 3.]["jos"], R[20., 3.]["putere"])
    def test_R52_3_abaterea_intre_episoade_conteaza(s):
        K = {x: tuple(np.array(v[q]) for q in ("referinta", "comparator")) for x in STRATE for v in [calibrari(zgomot=.05)["|".join(map(str, x))]]}; C = inghetat(lambda D: D["statistica"].update(repetari=200)); R = [p.putere_poarta(K, 30, C, 15., 3., .1, factor=f)["putere"] for f in (0., 1., 3.)]; print("PUTERE| abaterea înmulțită cu 0, 1, 3:", R); s.assertEqual(R[0], 1.); s.assertGreater(R[0], R[1]); s.assertGreater(R[1], R[2])


class Episoade(unittest.TestCase):
    def e(s, pauza, ac=1., doc=True):
        o = list(range(40)); u = [x < 3 or x >= 3 + pauza for x in o]; return p.episoade(o, u, [1. if x else ac for x in u], C0, {3 + pauza: "f" * 64} if doc else None)
    def test_separare(s):
        s.assertEqual(max(s.e(12)), 1); s.assertEqual(max(s.e(11)), 0, "11 ore uscate nu ajung (A2)"); s.assertEqual(max(s.e(12, ac=.9)), 0, "date lipsă: se unesc"); s.assertEqual(max(s.e(12, ac=None)), 0); s.assertEqual(max(s.e(12, doc=False)), 0, "fără documentare sinoptică: se unesc"); s.assertEqual(s.e(12)[5], -1)
    def test_A2_grila_cu_goluri(s):
        s.assertRaises(ValueError, p.episoade, [0, 24], [True, True], [1, 1], C0, {24: "f" * 64}); s.assertRaises(ValueError, p.episoade, [1, 0], [True, True], [1, 1], C0); s.assertRaises(ValueError, p.episoade, [0, 1], [True], [1, 1], C0)
        u = [True] + [False] * 6 + [None] + [False] * 6 + [True]; s.assertEqual(max(p.episoade(list(range(15)), u, [1.] * 15, C0, {14: "f" * 64})), 0, "o oră nemăsurată în pauză unește")

    def test_R52_2_ora_noua_trebuie_masurata(s):
        d = {13: "f" * 64}; o = list(range(14)); u = [True] + [False] * 12
        for x, a, r in ((n_, 1., -1), (None, 1., -1), (True, 0., 0), (True, .94, 0), (True, None, -1), (True, n_, -1), (True, 1., 1), (np.bool_(True), .95, 1)): s.assertEqual(p.episoade(o, u + [x], [1.] * 13 + [a], C0, d)[-1], r, (x, a))
        for doc in (None, {13}, {13: "x"}, {13: None}, {12: "f" * 64}): s.assertEqual(p.episoade(o, u + [True], [1.] * 14, C0, doc)[-1], 0, "fără dovadă nu se deschide episod")
        for x, a in (("True", 1.), (1, 1.), (1., 1.), ([], 1.), (True, 2.), (True, -1.), (True, "1"), (True, True), (True, math.inf)): s.assertRaises(ValueError, p.episoade, o, u + [x], [1.] * 13 + [a], C0, d)
        s.assertRaises(ValueError, p.episoade, [float(x) for x in o], u + [True], [1.] * 14, C0, d); s.assertEqual(p.episoade([0, 1], [True, True], [.5, 1.], C0), [-1, 0], "nici primul episod nu se deschide pe o oră slab acoperită")


class Obiecte(unittest.TestCase):
    M = np.ones((60, 60), bool)
    def c(s, O, F): return p.celule(F, O, s.M, 5., 1., C0)
    def test_arii(s):
        a4, a8, a16 = patrat(60, 20, 20, 2), patrat(60, 20, 20, 2, l2=4), patrat(60, 19, 19, 4)
        for O, F, l in ((a4, a4, 1), (a4, a16, 0), (a16, a4, 0), (a4, a8, 1), (a8, a4, 1)): s.assertEqual(s.c(O, F)["lovite"], l)
    def test_deplasare_disjunct_alungit(s):
        O = patrat(60, 20, 20, 10); s.assertEqual(s.c(O, patrat(60, 20, 24, 10))["lovite"], 1); r = s.c(O, patrat(60, 20, 27, 10)); s.assertEqual((r["lovite"], r["ratate"], r["false"]), (0, 1, 1))
        L1, L2 = patrat(60, 20, 5, 3, l2=40), patrat(60, 24, 5, 3, l2=40); r = s.c(L1, L2); s.assertEqual((r["lovite"], r["aproape"]), (0, 1), "centre apropiate, dar fără suprapunere: aproape, nu lovit")
    def test_divizat_unit(s):
        O = patrat(60, 20, 10, 10, l2=30); F = O.copy(); F[:, 30:32] = 0; r = s.c(O, F); s.assertEqual((r["lovite"], r["false"], r["divizate"]), (1, 1, 1)); s.assertEqual(s.c(F, O)["unite"], 1)
    def test_sub_4_km2(s): O = np.zeros((60, 60)); O[5, 5:8] = 6; s.assertEqual(s.c(O, O)["lovite"], 0)


class Adversariale(unittest.TestCase):
    def test_ADV_03_rezerva(s):
        O = patrat(60, 20, 20, 10); F = O.copy(); F[20:25, 20:30] = n_; a = p.acoperire(O, F, np.ones(O.shape, bool), 5., 1., C0); s.assertEqual((a["rezerva_pe_ploaie"], a["eticheta"]), (.5, "FALLBACK_DOMINATED"))
        s.assertEqual(p.acoperire(O * n_, O, np.ones(O.shape, bool), 5., 1., C0)["eticheta"], "FARA_ADEVAR"); G = np.where(np.isfinite(F), F, 0.); G[0, 0] = n_; s.assertEqual(p.acoperire(O, G, np.ones(O.shape, bool), 5., 1., C0)["eticheta"], "propriu")
    def test_ADV_08_totul_uscat(s):
        O = np.zeros((100, 20, 20)); O[95:, 5:9, 5:9] = 8; M = np.ones((20, 20), bool); pr = np.zeros((20, 20)); b = [ev.brier(pr, o, M, 5.) for o in O]; cl = (O >= 5).mean(); br = sum(x[0] for x in b) / sum(x[1] for x in b); s.assertLess(br, .01, "Brier brut pare foarte bun"); s.assertLess(1 - br / (cl * (1 - cl)), 0, "dar BSS față de climatologie este negativ")
        T = sum(ev.contingenta(np.zeros((20, 20)), o, M, 5.) for o in O); r = ev.scoruri(T); s.assertEqual((r["POD"], r["CSI"]), (0, 0)); v, m, _ = verdict(nou(S={x: tabele(pod_b=0, fa_b=0) for x in STRATE})); s.assertEqual(v, p.RESPINS, "zero alarme nu ajunge"); s.assertEqual(p.scari_efective(1., (5, 10, 20, 40, 80)), {5: 5, 10: 11, 20: 21, 40: 41, 80: 81})
    def test_ADV_09_fss(s):
        r = np.random.default_rng(3); O = np.zeros((80, 80)); O[30:42, 30:42] = 6; F = np.roll(O, 3, 1); M = np.ones(O.shape, bool); X = p.fss(F, O, M, 5., 1., (1, 5, 11)); v = [p.fss_val(X[k]) for k in (1, 5, 11)]; s.assertTrue(v[0] < v[1] < v[2])
        try: from pysteps.verification.spatialscores import fss as ps
        except ImportError: ps = None; s.assertNotEqual(os.environ.get("CERE_PYSTEPS"), "1", "pysteps lipsește din probă")
        if ps: [s.assertAlmostEqual(a, float(ps(F, O, 5., k)), delta=1e-6) for a, k in zip(v, (1, 5, 11))]; print("ADV-09| comparat cu pysteps:", v)
        def lent(k): h = k // 2; g = lambda Y, i, j: (Y[max(i - h, 0):i + h + 1, max(j - h, 0):j + h + 1]); N = D = 0.; B = np.where(np.isfinite(F2) & np.isfinite(O), 1, 0); W = lambda Y: np.array([[g((np.nan_to_num(Y, nan=-1) >= 5) * B, i, j).sum() / max(g(B, i, j).sum(), 1e-9) for j in range(80)] for i in range(80)]); f, o = W(F2), W(O); return 1 - ((f - o) ** 2)[B > 0].sum() / (f ** 2 + o ** 2)[B > 0].sum()
        F2 = F.copy(); F2[r.random(F.shape) < .1] = n_; s.assertAlmostEqual(p.fss_val(p.fss(F2, O, M, 5., 1., (5,))[5]), lent(5), delta=1e-9); Z = np.zeros_like(O); s.assertIsNone(p.fss_val(p.fss(Z, Z, M, 5., 1., (5,))[5])); s.assertEqual(p.fss_val(p.fss(F, Z, M, 5., 1., (5,))[5]), 0); s.assertAlmostEqual(p.fss_uniform(O, M, 5.), .5 + 144 / 6400 / 2)
    def test_ADV_10_initiere(s):
        V = patrat(100, 10, 10, 10); e = [np.roll(V, -k, 1) for k in (2, 1, 0)]; N, G = patrat(100, 60, 60, 6), patrat(100, 60, 20, 6); M = np.ones((100, 100), bool); O = np.roll(V, 4, 1) + N; r = p.initiere(np.roll(V, 4, 1) + N + G, O, M, e, 5., 1., C0); s.assertEqual((r["lovite"], r["ratate"], r["false"], r["POD"], r["FAR"], r["CSI"], r["bias_arie"]), (1, 0, 1, 1., .5, .5, 2.)); r = p.initiere(np.roll(V, 4, 1), O, M, e, 5., 1., C0); s.assertEqual(r["POD"], 0, "advecția perfectă nu ascunde nașterea ratată")
    def test_ADV_11_episoade(s):
        r = np.random.default_rng(5); ep = np.repeat(np.arange(10), 50); bine = [0, 0]; L = [[], []]; C = inghetat(lambda D: D["statistica"].update(repetari=400))
        for k in range(60):
            x = 2 + math.sqrt(.9) * r.normal(size=10)[ep] + math.sqrt(.1) * r.normal(size=500)
            for q, f in enumerate((True, False)): a, b = p.interval_medie(x, ep, C, f); bine[q] += a <= 2 <= b; L[q].append(b - a)
        s.assertGreater(np.mean(L[0]), 4 * np.mean(L[1])); s.assertGreater(bine[0], 48); s.assertLess(bine[1], 25); print("ADV-11| acoperirea reală: episoade %d din 60, naiv %d din 60" % tuple(bine))
    def test_ADV_12_lipsuri(s): x = p.limite_lipsa(1000, 12672, 1893); s.assertEqual(round(x["acoperire"], 3), .87); s.assertTrue(x["jos"] < x["masurat"] < x["sus"]); s.assertIn("stații–zile", x["ce"])
    def test_ADV_13_miscare(s): r = np.random.default_rng(1); from scipy.ndimage import gaussian_filter as g; A = np.maximum(g(r.normal(size=(128, 128)), 4) * 40, 0); B = np.roll(A, (3, -5), (0, 1)); s.assertEqual(p.deplasare(A, 2.21 * B), (3, -5)); s.assertAlmostEqual((2.21 * B).mean() / A.mean(), 2.21, 6)
    def test_ADV_14_15_viitorul(s):
        u = lambda h, m=0: dt.datetime(2026, 12, 29, h, m); z = dt.timedelta(minutes=5)
        with s.assertRaises(p.Scurgere): p.disponibil(u(6), u(12, 52), z, scris_pe_server=u(5, 50), valabil=u(8))
        with s.assertRaises(p.Scurgere): p.disponibil(u(6), None, z, scris_pe_server=u(5, 50))
        scan = u(11, 55); v = scan + dt.timedelta(minutes=14)
        with s.assertRaises(p.Scurgere): p.disponibil(u(12), v, dt.timedelta(minutes=2))
        s.assertTrue(p.disponibil(u(12, 11), v, dt.timedelta(minutes=2)))
        with s.assertRaisesRegex(p.Scurgere, "NON_NRT_WARNING"): p.disponibil(u(13), v, dt.timedelta(minutes=2), reprocesat=True)
    def test_ADV_16_cumul(s):
        a = dict(rulare="00", de=0, pana=3, unitate="kg m-2", val=[1., 4.]); b = dict(a, pana=6, val=[3., 4.5]); s.assertEqual(p.cumul_intre(a, b).tolist(), [2., .5]); np.testing.assert_allclose(p.cumul_intre(a, dict(b, unitate="m", val=[.003, .0045])), [2., .5]); s.assertEqual(p.cumul_intre(a, dict(b, de=3, val=[2., .5])).tolist(), [2., .5], "contor resetat")
        for x in (dict(b, unitate="mm/h"), dict(b, unitate="unknown"), dict(b, rulare="06"), dict(b, de=1), dict(b, val=[.5, 4.5]), dict(b, pana=3), dict(b, de=3, pana=2), dict(b, de=3, val=[-4., 1.]), dict(b, val=[n_, 1.]), dict(b, val=[3.]), dict(b, val=[])): s.assertRaises(p.Ambiguu, p.cumul_intre, a, x)
    def test_sal(s):
        O = patrat(60, 20, 20, 10); M = np.ones(O.shape, bool); x = p.sal(O, O, M, 5., 1., C0); s.assertEqual((x["S"], x["A"], x["L"]), (0, 0, 0)); x = p.sal(np.roll(O, 10, 1), O, M, 5., 1., C0); s.assertEqual((x["S"], x["A"]), (0, 0)); s.assertAlmostEqual(x["L"], 10 / math.hypot(59, 59)); Z = np.zeros_like(O); s.assertEqual(p.sal(O, Z, M, 5., 1., C0), {"S": None, "A": 2., "L": None}); s.assertEqual(p.sal(Z, Z, M, 5., 1., C0)["A"], None); s.assertEqual(p.sal(O, O, M & False, 5., 1., C0), {"S": None, "A": None, "L": None}); s.assertAlmostEqual(p.sal(2 * O, O, M, 5., 1., C0)["A"], 2 / 3)


if __name__ == "__main__": unittest.main()
