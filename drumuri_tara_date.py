# -*- coding: utf-8 -*-
"""Rețeaua de drumuri a României pentru harta de drumuri pe toată țara (drumuri.py, DRUM_ZONA=tara), o singură dată:
   OpenStreetMap, extrasul Geofabrik pentru România (romania-latest.osm.pbf), citit cu pyosmium; se păstrează doar
   drumurile autostradă / drum expres (1), principale (2), secundare (3), terțiare (4) — în România, aproximativ
   drumurile naționale (DN) și județene (DJ) — trecute pe grila de 1 km a paginii radar (aceeași cu toate hărțile).
   Rezultat: drumuri_date/tara/drumuri_tara_1km.npz (clasa drumului pe celulă, 0 = fără drum). Fișierul OSM se șterge."""
import os
import sys
import time
import logging
import subprocess
import urllib.request
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
log = logging.getLogger("drumuri_tara_date")
DT = os.path.join(HERE, "drumuri_date", "tara")
OUTP = os.path.join(DT, "drumuri_tara_1km_v2.npz")   # v2 (13.12.2026): și drumurile comunale (unclassified)
PBF_URL = "https://download.geofabrik.de/europe/romania-latest.osm.pbf"
CLS = {"motorway": 1, "trunk": 1, "primary": 2, "secondary": 3, "tertiary": 4, "unclassified": 5}
# 13.12.2026: + drumurile comunale (OSM „unclassified”), ca pagina să poată colora după stare și drumurile mici la zoom mare


def need():
    return not os.path.exists(OUTP)


def rasterize(ways, GL0, GO0, KX, KY, NY, NX):
    """ways: (clasa, lat[], lon[]); celula de 1 km atinsă de drum (puncte la ~200 m de-a lungul lui), clasa cea mai mare"""
    road = np.zeros((NY, NX), np.uint8)
    km = 0.0
    for c, la, lo in ways:
        ys = (GL0 - la) * KY; xs = (lo - GO0) * KX
        seg = np.hypot(np.diff(ys), np.diff(xs))
        km += float(seg.sum())
        k = np.maximum(1, np.ceil(seg / 0.2).astype(int))
        # punctele intermediare ale tuturor segmentelor, vectorizat
        rep = np.repeat(np.arange(seg.size), k)
        t = (np.arange(rep.size) - np.repeat(np.cumsum(k) - k, k) + 1) / np.repeat(k, k)
        py = np.r_[ys[:1], ys[rep] + (ys[rep + 1] - ys[rep]) * t]
        px = np.r_[xs[:1], xs[rep] + (xs[rep + 1] - xs[rep]) * t]
        py = np.round(py).astype(int); px = np.round(px).astype(int)
        ok = (py >= 0) & (py < NY) & (px >= 0) & (px < NX)
        py, px = py[ok], px[ok]
        cur = road[py, px]
        road[py, px] = np.where((cur == 0) | (cur > c), c, cur)
    return road, km


def read_pbf(path):
    import osmium

    class H(osmium.SimpleHandler):
        def __init__(self):
            super().__init__()
            self.ways = []

        def way(self, w):
            hw = w.tags.get("highway")
            if not hw:
                return
            c = CLS.get(hw[:-5] if hw.endswith("_link") else hw)
            if not c:
                return
            la, lo = [], []
            for n in w.nodes:
                if n.location.valid():
                    la.append(n.location.lat); lo.append(n.location.lon)
            if len(la) >= 2:
                self.ways.append((c, np.array(la), np.array(lo)))

    h = H()
    h.apply_file(path, locations=True, idx="flex_mem")
    return h.ways


def main():
    import radar_galati as rg
    os.makedirs(DT, exist_ok=True)
    if not need():
        return 0
    t0 = time.time()
    try:
        import osmium  # noqa: F401
    except ImportError:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", "osmium"])
    import tempfile
    tmp = os.path.join(tempfile.gettempdir(), "romania-latest.osm.pbf")      # în afara memoriei rulărilor (e mare)
    if not (os.path.exists(tmp) and os.path.getsize(tmp) > 50e6):
        req = urllib.request.Request(PBF_URL, headers={"User-Agent": "HartiMeteo-Drumuri/1.0 (Galati)"})
        with urllib.request.urlopen(req, timeout=600) as r, open(tmp + ".part", "wb") as f:
            while True:
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
        os.replace(tmp + ".part", tmp)
    log.info("OSM România descărcat: %.0f MB în %.0f s", os.path.getsize(tmp) / 1e6, time.time() - t0)
    ways = read_pbf(tmp)
    log.info("drumuri citite: %d (%.0f s)", len(ways), time.time() - t0)
    GL, GO = rg.GLAT[rg.PSL], rg.GLON[rg.PSL]
    NY, NX = GL.shape
    road, km = rasterize(ways, float(GL[0, 0]), float(GO[0, 0]), rg.KX, rg.KY, NY, NX)
    np.savez_compressed(OUTP + ".tmp.npz", road=road, pr0=rg.PR0, pc0=rg.PC0, ph=NY, pw=NX)
    os.replace(OUTP + ".tmp.npz", OUTP)
    try:
        os.remove(tmp)
    except OSError:
        pass
    log.info("rețeaua de drumuri a României: %d drumuri, %.0f km, %d celule de 1 km (pe clase %s), %.0f s", len(ways), km,
             int((road > 0).sum()), {int(k): int(v) for k, v in zip(*np.unique(road[road > 0], return_counts=True))},
             time.time() - t0)
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    sys.exit(main())
