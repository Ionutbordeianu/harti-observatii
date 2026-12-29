"""Instantaneu separat pentru produsele lente. Observațiile ANM se publică separat."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import re
import shutil
import time

MAX_ORE = 6                          # un set mai vechi nu se mai preia (22.12.2026: a fost preluat unul din 18.12)
APLICAT = "radar_cache/_produse_aplicat.txt"

# Nu suprascrie cadrele, arhiva QPE sau obs_conv_* primite de la radar.
PRODUCTS = ("data", "arhiva_orara.json", "rezultate_precipitatii", "radar_ore2", "drumuri",
            "drumuri_date", "inundatii", "_ultima_obs.txt", "_ultima_drum.txt",
            "_ultima_inund.txt", "radar_cache/_ultima_inst.txt",
            "radar_cache/inst_pagina", "radar_cache/inst_v*.npz",
            "radar_cache/inst_calibrare.json", "radar_cache/inst_antrenare.npz",
            "radar_cache/instf_*.npz", "radar_cache/conv_*.npz",
            "radar_cache/statii_citite.txt", "radar_cache/obs_pornit.txt")


def fisa_carantina(q):
    """fișa analizei q din carantină, verificată: numele, ora, data mutării și SHA-256 al fișierului. ValueError sau OSError dacă ceva nu se potrivește.
       Singura definiție a unui exemplar valabil: aceeași la mutare, restaurare, raportare (obs_harti.py) și la schimbul dintre rulări (mai jos)"""
    q = Path(q); m = re.fullmatch(r"ora_([0-9]{10})_([0-9a-f]{12})\.npz", q.name)
    if not m:
        raise ValueError("nume necunoscut")
    datetime.strptime(m.group(1), "%Y%m%d%H")
    j = json.loads(q.with_name(q.name + ".json").read_text(encoding="utf-8"))
    if not isinstance(j, dict) or j.get("ora") != m.group(1) or not re.fullmatch("[0-9a-f]{64}", str(j.get("sha256"))) or not j["sha256"].startswith(m.group(2)):
        raise ValueError("fișa nu corespunde numelui")
    t = datetime.strptime(str(j.get("mutat")), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    if hashlib.sha256(q.read_bytes()).hexdigest() != j["sha256"]:
        raise ValueError("conținutul nu are SHA-256 din fișă")
    return j, t


def _carantina_ok(q):
    try:
        fisa_carantina(q); return True
    except (OSError, ValueError):
        return False


REZULTATE, SALVATA = "rezultate_precipitatii", "carantina_salvata"      # SALVATA: carantina unui set abandonat, când starea nu are (încă) dosarul analizelor
REVALIDARI = "revalidari.json"       # {ora: {sha256, la, …}}: analizele orare scrise sau verificate cu cel puțin 12 perechi după ce ora a fost în carantină


def _citeste_json(p):
    try:
        j = json.loads(Path(p).read_text(encoding="utf-8")); return j if isinstance(j, dict) else {}
    except (OSError, ValueError):
        return {}


def _scrie(p, b):
    t = p.with_name(p.name + ".tmp")
    with open(t, "wb") as fh:
        fh.write(b); fh.flush(); os.fsync(fh.fileno())
    t.replace(p)


def _moment(s):
    """ora din fișe și din revalidări, cu sau fără fracțiuni de secundă; None dacă nu este o oră"""
    for f in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S.%fZ"):
        try:
            return datetime.strptime(str(s), f).replace(tzinfo=timezone.utc)
        except ValueError:
            pass
    return None


def ore_invalidate(rp):
    """{ora: (momentul ultimei invalidări, generația ei)}, din exemplarele valabile. Generația este amprenta fișelor cu acel moment: o invalidare nouă, chiar a
       aceleiași analize și chiar în aceeași secundă, are altă generație"""
    r = {}
    def pune(ora, t, b):
        m, g = r.get(ora, (t, set())); h = {hashlib.sha256(b).hexdigest()}
        r[ora] = (t, h) if t > m else (m, g | h) if t == m else (m, g)
    d = Path(rp) / "carantina"
    for q in sorted(d.glob("ora_*.npz")):
        try:
            j, t = fisa_carantina(q); pune(j["ora"], t, q.with_name(q.name + ".json").read_bytes())
        except (OSError, ValueError):
            continue
    for q in sorted(d.glob("ora_*.npz.anterior_*.json")):          # cealaltă invalidare a aceleiași analize: contează dacă este din aceeași secundă
        b = q.read_bytes(); j = _citeste_json(q); t = _moment(j.get("mutat"))
        if t and j.get("ora") == q.name[4:14]:
            pune(j["ora"], t, b)
    return {k: (m, hashlib.sha256("|".join(sorted(g)).encode()).hexdigest()[:16]) for k, (m, g) in r.items()}


def _aprobata(rp, ora, inv, sha):
    """revalidarea este pentru exact această analiză, pentru exact ultima invalidare a orei și strict după ea"""
    v = _citeste_json(rp / REVALIDARI).get(ora)
    if not isinstance(v, dict) or v.get("sha256") != sha or v.get("generatie") != inv[1]:
        return False
    la = _moment(v.get("la")); return la is not None and la > inv[0]


def _uneste_revalidari(vechi, nou):
    """după unirea carantinelor: la fiecare oră rămâne revalidarea legată de ultima invalidare; dintre două la fel, cea mai recentă"""
    a, b = _citeste_json(vechi / REVALIDARI), _citeste_json(nou / REVALIDARI); r = dict(b); inv = ore_invalidate(nou); zero = datetime.min.replace(tzinfo=timezone.utc)
    def rang(k, x):
        return (isinstance(x, dict) and k in inv and x.get("generatie") == inv[k][1], (_moment(x.get("la")) if isinstance(x, dict) else None) or zero)
    for k, v in a.items():
        if rang(k, v) > rang(k, r.get(k)):
            r[k] = v
    if r != b:
        _scrie(nou / REVALIDARI, json.dumps(r, ensure_ascii=False).encode())


def revalideaza(cale, **detalii):
    """de chemat după ce analiza ora_AAAALLZZHH.npz a fost recalculată ori regăsită identică din cel puțin 12 perechi (sau readusă la cerere). Scrie numai dacă ora
       a fost în carantină; fără această dovadă, retrage_invalidate() o scoate din nou"""
    cale = Path(cale); ora = cale.name[4:14]; inv = ore_invalidate(cale.parent).get(ora)
    if inv is None:
        return False
    sha = hashlib.sha256(cale.read_bytes()).hexdigest()
    if not _aprobata(cale.parent, ora, inv, sha):
        r = _citeste_json(cale.parent / REVALIDARI); r[ora] = {**detalii, "sha256": sha, "la": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ"), "generatie": inv[1]}
        _scrie(cale.parent / REVALIDARI, json.dumps(dict(sorted(r.items())[-240:]), ensure_ascii=False).encode())
    return True


def retrage_invalidate(rp):
    """o analiză activă a unei ore invalidate, venită dintr-un set sau dintr-o stare mai veche, nu ajunge la radar: rămâne activă numai cu o revalidare a ei,
       strict ulterioară ultimei invalidări a orei și legată de ea. Cea scoasă nu se pierde: se mută în carantină. Ora se recalculează singură când are din nou perechile"""
    rp = Path(rp); scoase = []
    for ora, inv in ore_invalidate(rp).items():
        p = rp / ("ora_%s.npz" % ora)
        if not p.is_file():
            continue
        sha = hashlib.sha256(p.read_bytes()).hexdigest()
        if _aprobata(rp, ora, inv, sha):
            continue
        q = rp / "carantina" / ("ora_%s_%s.npz" % (ora, sha[:12]))
        if _carantina_ok(q):
            p.unlink()
        else:
            if q.exists():
                q.replace(q.with_name("%s.incert_%s" % (q.name, hashlib.sha256(q.read_bytes()).hexdigest()[:12])))
            p.replace(q)                                       # întâi iese din uz; dacă fișa nu poate fi scrisă, exemplarul rămâne aici fără fișă
            _scrie(q.with_name(q.name + ".json"), json.dumps({"ora": ora, "sha256": sha, "mutat": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "id": os.urandom(8).hex(), "motiv": "reapărută dintr-un set mai vechi, fără revalidare"}, ensure_ascii=False).encode())
        scoase.append(ora)
    if scoase:
        print("Analize orare invalidate, reapărute dintr-un set mai vechi, scoase din uz: " + ", ".join(scoase), flush=True)
    return scoase


def pastreaza_carantina(vechi, nou):
    """înainte ca dosarul `vechi` să fie înlocuit cu `nou`: exemplarele din vechi/carantina care lipsesc din `nou` se copiază în el. Dacă același nume are alt
       conținut sau altă fișă în cele două părți, rămâne exemplarul valabil. Dintre două fișe valabile ale aceleiași analize rămâne cea a invalidării mai recente,
       oricare parte ar avea-o; cealaltă se păstrează ca „.anterior_<sha12>.json”. Perechea nevalabilă, analiză și fișă, rămâne ca „.incert_<sha12>”. Se adună, nu se scade; la eroare se oprește înlocuirea."""
    a, b = vechi / "carantina", nou / "carantina"
    if a.is_dir():
        _uneste_carantina(a, b)
    if (vechi / REVALIDARI).is_file():
        nou.mkdir(parents=True, exist_ok=True); _uneste_revalidari(vechi, nou)


def _uneste_carantina(a, b):
    b.mkdir(parents=True, exist_ok=True)
    fisa = lambda x: x.with_name(x.name + ".json")
    citeste = lambda x: x.read_bytes() if x.is_file() else None

    def copie(x, y):
        t = y.with_name(y.name + ".copie"); shutil.copy2(x, t); t.replace(y)

    def pereche(x, y):
        for p, q in ((x, y), (fisa(x), fisa(y))):
            if p.is_file():
                copie(p, q)

    def alaturi(x):
        c = [citeste(x), citeste(fisa(x))]; h = hashlib.sha256(b"".join(b"-" if k is None else b"%d:" % len(k) + k for k in c)).hexdigest()[:12]
        pereche(x, b / ("%s.incert_%s" % (x.name, h)))     # același conținut primește același nume: nu se adună la fiecare rulare
    N = {x.name[:-5] if x.name.endswith(".json") else x.name for x in a.iterdir() if not x.name.endswith((".tmp", ".copie"))}
    for n in sorted(N):
        x, y = a / n, b / n
        if not y.exists() and not fisa(y).exists():
            pereche(x, y)
        elif (citeste(x), citeste(fisa(x))) != (citeste(y), citeste(fisa(y))):
            bx, by = _carantina_ok(x), _carantina_ok(y)
            if bx and by:                                  # aceeași analiză, invalidată de două ori: ultima invalidare nu se pierde
                fx, fy = citeste(fisa(x)), citeste(fisa(y)); nou_ = (fisa_carantina(x)[1], fx) > (fisa_carantina(y)[1], fy); vechea = fisa(y) if nou_ else fisa(x)
                copie(vechea, b / ("%s.anterior_%s.json" % (n, hashlib.sha256(citeste(vechea)).hexdigest()[:12])))
                if nou_:
                    copie(fisa(x), fisa(y))
            elif bx:
                alaturi(y); pereche(x, y)
            else:
                alaturi(x)


def confirma_carantina(vechi, nou):
    """fiecare exemplar din vechi/carantina se regăsește, citit de pe disc, în nou/carantina: cu același conținut; cel valabil, valabil sub același nume.
       Ultima invalidare a fiecărei ore nu poate fi mai veche decât în sursă. OSError dacă nu; abia după această confirmare sursa poate fi eliminată"""
    a, b = Path(vechi) / "carantina", Path(nou) / "carantina"
    if not a.is_dir():
        return
    sha = lambda x: hashlib.sha256(x.read_bytes()).hexdigest(); are = {sha(x) for x in b.iterdir() if x.is_file()} if b.is_dir() else set()
    for x in a.iterdir():
        if not x.is_file() or x.name.endswith((".tmp", ".copie")):
            continue
        if sha(x) not in are:
            raise OSError("carantina: %s nu se regăsește după copiere" % x.name)
        if not x.name.endswith(".json") and _carantina_ok(x) and not (_carantina_ok(b / x.name) and fisa_carantina(b / x.name)[1] >= fisa_carantina(x)[1]):
            raise OSError("carantina: %s ar avea o invalidare mai veche decât sursa" % x.name)
    inv = ore_invalidate(nou)
    for ora, (m, _) in ore_invalidate(vechi).items():
        if ora not in inv or inv[ora][0] < m:
            raise OSError("carantina: ultima invalidare a orei %s s-ar pierde" % ora)


def salveaza_carantina(pachet, tinta):
    """aduce în dosarul analizelor `tinta` carantina unui pachet care urmează să fie eliminat; numai carantina, nu și produsele lui"""
    for d in (pachet / REZULTATE, pachet / SALVATA):
        if (d / "carantina").is_dir() or (d / REVALIDARI).is_file():
            pastreaza_carantina(d, tinta); confirma_carantina(d, tinta)


def _inlocuieste(path, dest):
    """dosarul nou ia locul celui vechi prin redenumiri; o întrerupere între ele se repară la pornirea următoare (termina_inlocuirile)"""
    v, g = dest.with_name(dest.name + ".inlocuit"), dest.with_name(dest.name + ".gata")
    dest.rename(v); path.rename(dest); v.rename(g); shutil.rmtree(g)


def termina_inlocuirile(root):
    for x in PRODUCTS:
        if "*" in x:
            continue
        dest = root / x; v, g = dest.with_name(dest.name + ".inlocuit"), dest.with_name(dest.name + ".gata")
        if g.exists():
            shutil.rmtree(g)
        if v.exists():
            if not dest.exists():
                v.rename(dest); continue
            if x == REZULTATE:
                pastreaza_carantina(v, dest); confirma_carantina(v, dest)
            v.rename(g); shutil.rmtree(g)


def move_selected(source, target):
    for pattern in PRODUCTS:
        for path in source.glob(pattern):
            dest = target / path.relative_to(source)
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.is_dir():
                pastreaza_carantina(dest, path); confirma_carantina(dest, path)
                _inlocuieste(path, dest)
            else:
                path.replace(dest)


def stage(root):
    root = Path(root)
    package = root / "_produse"
    termina_inlocuirile(root)
    if package.exists():
        # Setul dinainte poate avea singurul exemplar al unei analize din carantină. La eroare se oprește aici: și setul vechi, și starea rămân întregi.
        # Fără dosarul analizelor în stare, carantina merge separat: un dosar numai cu ea ar înlocui la preluare analizele adevărate.
        salveaza_carantina(package, root / (REZULTATE if (root / REZULTATE).is_dir() else SALVATA))
        shutil.rmtree(package)
    package.mkdir()
    move_selected(root, package)
    if (root / SALVATA).exists():
        (root / SALVATA).replace(package / SALVATA)
    (package / "complet").write_text("%.0f" % time.time())


def apply_products(root):
    root = Path(root)
    package = root / "_produse"
    # Setul trebuie să aibă dată, să fie recent și să nu fie mai vechi decât ultimul preluat.
    marcat = (package / "complet").is_file()
    try:
        stamp = float((package / "complet").read_text())
    except (OSError, ValueError):
        stamp = 0.0
    mark = root / APLICAT
    try:
        last = float(mark.read_text())
    except (OSError, ValueError):
        last = 0.0
    bun = marcat and stamp >= last and -300 < time.time() - stamp < MAX_ORE * 3600
    # Înainte de orice ștergere sau înlocuire, carantina este adusă și confirmată acolo unde rămâne: în stare, la un set respins sau fără marcaj; în set, la unul
    # bun. La eroare (disc plin, citire) nu se preia și nu se șterge nimic: starea rămâne cea dinainte, iar radarul merge mai departe cu ea.
    rez, nou = root / REZULTATE, package / REZULTATE
    try:
        termina_inlocuirile(root)
        if bun and nou.is_dir():
            if (package / SALVATA).is_dir():
                pastreaza_carantina(package / SALVATA, nou); confirma_carantina(package / SALVATA, nou)
            pastreaza_carantina(rez, nou); confirma_carantina(rez, nou); retrage_invalidate(nou)
        elif package.is_dir():
            salveaza_carantina(package, rez)
        retrage_invalidate(rez)
    except OSError as e:
        print("Setul de produse nu a fost preluat și rămâne pe disc: carantina nu a putut fi confirmată (%s)" % e, flush=True)
        return False
    if not marcat:
        return False
    if not bun:
        print("Set de produse respins: prea vechi sau fără dată", flush=True)
        shutil.rmtree(package)
        return False
    # O singură versiune privată pentru verificarea la ora observației.
    current = root/"radar_cache/inst_pagina"
    incoming = package/"radar_cache/inst_pagina"
    previous = root/"radar_cache/inst_anterior"
    if (current/"index.js").is_file() and (incoming/"index.js").is_file():
        try:
            if (current/"index.js").read_bytes() != (incoming/"index.js").read_bytes():
                if previous.exists():
                    shutil.rmtree(previous)
                current.replace(previous)
        except OSError:
            # Eșecul rezervei nu oprește aplicarea produselor curente.
            pass
    # Elimină prognozele expirate și cele deja verificate în procesul secundar.
    for pattern in PRODUCTS:
        if "*" in pattern:
            for path in root.glob(pattern):
                path.unlink()
    move_selected(package, root)
    if (package / SALVATA).exists():
        shutil.rmtree(package / SALVATA)                       # confirmată mai sus în stare
    (package / "complet").unlink()
    mark.parent.mkdir(parents=True, exist_ok=True)
    mark.write_text("%.0f" % stamp)
    return True
