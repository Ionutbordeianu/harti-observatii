"""Instantaneu separat pentru produsele lente. Observațiile ANM se publică separat."""
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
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


def pastreaza_carantina(vechi, nou):
    """înainte ca dosarul `vechi` să fie înlocuit cu `nou`: exemplarele din vechi/carantina care lipsesc din `nou` se copiază în el. Dacă același nume are alt
       conținut sau altă fișă în cele două părți, rămâne activ exemplarul valabil (dintre două la fel de bune, cel din `nou`), iar perechea nevalabilă, analiză și
       fișă, se păstrează alături, cu numele „.incert_<sha12>”. Se adună, nu se scade; la eroare se oprește înlocuirea."""
    a, b = vechi / "carantina", nou / "carantina"
    if not a.is_dir():
        return
    b.mkdir(exist_ok=True)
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
            if bx and not by:
                alaturi(y); pereche(x, y)
            elif not bx:
                alaturi(x)


def move_selected(source, target):
    for pattern in PRODUCTS:
        for path in source.glob(pattern):
            dest = target / path.relative_to(source)
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.is_dir():
                pastreaza_carantina(dest, path)
                shutil.rmtree(dest)
            path.replace(dest)


def stage(root):
    root = Path(root)
    package = root / "_produse"
    if package.exists():
        shutil.rmtree(package)
    package.mkdir()
    move_selected(root, package)
    (package / "complet").write_text("%.0f" % time.time())


def apply_products(root):
    root = Path(root)
    package = root / "_produse"
    if not (package / "complet").is_file():
        return False
    # Setul trebuie să aibă dată, să fie recent și să nu fie mai vechi decât ultimul preluat.
    try:
        stamp = float((package / "complet").read_text())
    except ValueError:
        stamp = 0.0
    mark = root / APLICAT
    try:
        last = float(mark.read_text())
    except (OSError, ValueError):
        last = 0.0
    if stamp < last or not -300 < time.time() - stamp < MAX_ORE * 3600:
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
    (package / "complet").unlink()
    mark.parent.mkdir(parents=True, exist_ok=True)
    mark.write_text("%.0f" % stamp)
    return True
