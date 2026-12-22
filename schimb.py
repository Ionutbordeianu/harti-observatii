"""Instantaneu separat pentru produsele lente. Observațiile ANM se publică separat."""
from pathlib import Path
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


def move_selected(source, target):
    for pattern in PRODUCTS:
        for path in source.glob(pattern):
            dest = target / path.relative_to(source)
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.is_dir():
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
