# -*- coding: utf-8 -*-
"""Descărcarea o singură dată a datelor fixe pentru hărțile de drumuri (pornit de radar_galati.py cât timp lipsesc):
   - OpenStreetMap (Overpass): toate străzile din Municipiul Galați (cu poduri), limita municipiului, clădirile;
     drumurile principale (autostradă … drum terțiar) pe zona de 250 km, pe plăci;
   - relieful Copernicus GLO-30 (30 m) pentru Galați și împrejurimi;
   - acoperirea solului ESA WorldCover 2021 (10 m), placa N45E027.
   Fișierele ajung în drumuri_date/brut/. Adresele sunt fixe (nu vin din date externe)."""
import os
import sys
import time
import json
import logging
import urllib.request
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "drumuri_date", "brut")
log = logging.getLogger("drumuri_descarca")

OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
GL_BBOX = "45.36,27.86,45.53,28.14"          # sud, vest, nord, est — Municipiul Galați cu margine
Q = {
    "osm_galati_strazi.json": "[out:json][timeout:300];way[\"highway\"](%s);out tags geom;" % GL_BBOX,
    "osm_galati_limita.json": "[out:json][timeout:300];rel[\"boundary\"=\"administrative\"][\"admin_level\"=\"8\"][\"name\"~\"^Galați$|^Galaţi$\"](%s);out geom;" % GL_BBOX,
    "osm_galati_cladiri.json": "[out:json][timeout:300];way[\"building\"](%s);out tags geom;" % GL_BBOX,
    "osm_galati_apa.json": "[out:json][timeout:300];(way[\"natural\"=\"water\"](%s);rel[\"natural\"=\"water\"](%s);way[\"waterway\"=\"riverbank\"](%s););out geom;" % (GL_BBOX, GL_BBOX, GL_BBOX),
}
# drumurile principale pe zona de 250 km, pe plăci de 1,5° × 1,5°
for i, la in enumerate((43.2, 44.7, 46.2)):
    for j, lo in enumerate((24.8, 26.3, 27.8, 29.3)):
        bb = "%.1f,%.1f,%.1f,%.1f" % (la, lo, la + 1.5, lo + 1.5)
        Q["osm_zona_%d%d.json" % (i, j)] = ("[out:json][timeout:600];way[\"highway\"~\"^(motorway|trunk|primary|secondary|tertiary)(_link)?$\"](%s);out tags geom;" % bb)
FILES = {
    "dem_N45E027.tif": "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N45_00_E027_00_DEM/Copernicus_DSM_COG_10_N45_00_E027_00_DEM.tif",
    "dem_N45E028.tif": "https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N45_00_E028_00_DEM/Copernicus_DSM_COG_10_N45_00_E028_00_DEM.tif",
    "worldcover_N45E027.tif": "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/ESA_WorldCover_10m_2021_v200_N45E027_Map.tif",
}


def get(url, data=None, timeout=900):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "HartiMeteo-Drumuri/1.0 (Galati)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def main():
    os.makedirs(OUT, exist_ok=True)
    lock = os.path.join(OUT, "ruleaza.txt")
    if os.path.exists(lock) and time.time() - os.path.getmtime(lock) < 3 * 3600:
        log.info("descărcarea rulează deja")
        return
    open(lock, "w").write(str(os.getpid()))
    ok = True
    try:
        for nm, url in FILES.items():
            p = os.path.join(OUT, nm)
            if os.path.exists(p) and os.path.getsize(p) > 1000:
                continue
            try:
                b = get(url)
                open(p + ".part", "wb").write(b)
                os.replace(p + ".part", p)
                log.info("%s: %d MB", nm, len(b) // 1000000)
            except Exception as e:
                ok = False
                log.warning("%s nu a putut fi descărcat (%s)", nm, e)
        for nm, q in Q.items():
            p = os.path.join(OUT, nm)
            if os.path.exists(p) and os.path.getsize(p) > 100:
                continue
            done = False
            for srv in OVERPASS:
                try:
                    b = get(srv, urllib.parse.urlencode({"data": q}).encode())
                    json.loads(b.decode("utf-8"))          # răspuns valid
                    open(p + ".part", "wb").write(b)
                    os.replace(p + ".part", p)
                    log.info("%s: %d kB de la %s", nm, len(b) // 1000, srv)
                    done = True
                    break
                except Exception as e:
                    log.warning("%s: %s a eșuat (%s)", nm, srv, e)
                    time.sleep(20)
            ok = ok and done
            time.sleep(5)
        if ok:
            open(os.path.join(OUT, "gata.txt"), "w").write(time.strftime("%Y-%m-%d %H:%M:%S"))
            log.info("toate datele fixe au fost descărcate")
    finally:
        try:
            os.remove(lock)
        except OSError:
            pass


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(os.path.join(HERE, "drumuri_descarca.log"), encoding="utf-8")])
    try:
        main()
    except Exception:
        log.exception("descărcarea a eșuat")
