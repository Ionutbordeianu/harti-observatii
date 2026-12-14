# -*- coding: utf-8 -*-
"""Grila de 500 m a paginii Drumuri Galați (o singură dată; datele brute descărcate de drumuri_descarca.py).
   - centrul: centroidul poligonului Municipiului Galați (OpenStreetMap, relația administrativă admin_level 8);
   - grila: celule de 500 m aliniate cu grila de 1 km a radarului (fiecare celulă de 1 km = 2 × 2 celule de 500 m),
     pe pătratul care cuprinde cercul de R500_KM; celulele calculate: centrul la cel mult R500_KM de centrul orașului;
   - drumurile: străzile din municipiu și drumurile principale din zonă (OSM), carosabile (fără alei, poteci, trepte,
     piste de biciclete, drumuri de serviciu, șantiere), rasterizate la fiecare 25 m pe traseu; podurile: drumurile
     carosabile marcate bridge=* (pe ele rulează modelul de pod);
   - relieful: media punctelor Copernicus DEM GLO-30 din fiecare celulă;
   - municipiul: celulele cu centrul în poligonul municipiului (rezumatul și alertele pentru Galați).
   Ieșire: drumuri_date/drumuri_500m.npz: road (clasa: 1 autostradă/drum expres, 2 principal, 3 secundar, 4 terțiar,
   5 stradă — ca grila de 1 km), bridge, z (m), mun, inside, lat, lon, y1/x1 (poziția în grila de 1 km a ferestrei,
   pentru interpolarea câmpurilor) și geometria (north, west, dlat, dlon, centrul, raza)."""
import os
import sys
import json
import math
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import radar_galati as rg          # noqa: E402

rg.set_window(-250, 250, -250, 250)           # aceeași fereastră ca drumuri.py
R500_KM = 10.0
DD = os.environ.get("DRUM_DD", os.path.join(HERE, "drumuri_date"))
BRUT = os.path.join(DD, "brut")
CLS = {"motorway": 1, "motorway_link": 1, "trunk": 1, "trunk_link": 1, "primary": 2, "primary_link": 2,
       "secondary": 3, "secondary_link": 3, "tertiary": 4, "tertiary_link": 4,
       "residential": 5, "unclassified": 5, "living_street": 5, "road": 5}


def rings_of(rel):
    """inelele exterioare ale relației (căile membrilor „outer”, unite cap la cap)"""
    segs = [[(p["lon"], p["lat"]) for p in m["geometry"]] for m in rel.get("members", []) if m.get("role") == "outer" and m.get("geometry")]
    rings = []
    while segs:
        cur = segs.pop(0)
        changed = True
        while changed and cur[0] != cur[-1]:
            changed = False
            for k, s in enumerate(segs):
                if s[0] == cur[-1]:
                    cur = cur + s[1:]
                elif s[-1] == cur[-1]:
                    cur = cur + s[::-1][1:]
                elif s[-1] == cur[0]:
                    cur = s + cur[1:]
                elif s[0] == cur[0]:
                    cur = s[::-1] + cur[1:]
                else:
                    continue
                segs.pop(k); changed = True
                break
        rings.append(cur)
    return rings


def centroid(rings):
    """centroidul ponderat cu aria (proiecție locală echidistantă), pe inelul cel mai mare"""
    ring = max(rings, key=len)
    lo = np.array([p[0] for p in ring]); la = np.array([p[1] for p in ring])
    la0 = la.mean(); kx = 111.32 * math.cos(math.radians(la0)); ky = 110.57
    x = (lo - lo[0]) * kx; y = (la - la[0]) * ky
    a = x[:-1] * y[1:] - x[1:] * y[:-1]
    A = a.sum() / 2.0
    cx = ((x[:-1] + x[1:]) * a).sum() / (6 * A); cy = ((y[:-1] + y[1:]) * a).sum() / (6 * A)
    return float(la[0] + cy / ky), float(lo[0] + cx / kx), abs(A)


def inside(ring, la, lo):
    """punct în poligon (regula par-impar), vectorizat pe puncte"""
    px = np.array([p[0] for p in ring]); py = np.array([p[1] for p in ring])
    res = np.zeros(la.shape, bool)
    j = len(px) - 1
    for i in range(len(px)):
        c = ((py[i] > la) != (py[j] > la)) & (lo < (px[j] - px[i]) * (la - py[i]) / (py[j] - py[i] + 1e-15) + px[i])
        res ^= c
        j = i
    return res


STRAZI = "osm_galati_500m_strazi.json"        # străzile carosabile pe pătratul cercului de 10 km (descărcat aici)


def ensure(names):
    """fișierele brute care lipsesc: limita și relieful cu adresele din drumuri_descarca.py"""
    import drumuri_descarca as dd
    os.makedirs(BRUT, exist_ok=True)
    for nm in names:
        p = os.path.join(BRUT, nm)
        if os.path.exists(p) and os.path.getsize(p) > 1000:
            continue
        if nm in dd.FILES:
            b = dd.get(dd.FILES[nm])
        else:
            b = overpass(dd, dd.Q[nm])
        open(p + ".part", "wb").write(b)
        os.replace(p + ".part", p)
        print("%s descărcat: %d kB" % (nm, len(b) // 1000))


def overpass(dd, q):
    err = None
    for srv in dd.OVERPASS:
        try:
            import urllib.parse
            b = dd.get(srv, urllib.parse.urlencode({"data": q}).encode())
            j = json.loads(b.decode("utf-8"))
            if "elements" not in j:
                raise ValueError("răspuns fără elemente")
            return b
        except Exception as e:
            err = e
    raise RuntimeError("Overpass a eșuat (%s)" % err)


def main():
    ensure(["osm_galati_limita.json", "dem_N45E027.tif", "dem_N45E028.tif"])
    L = json.load(open(os.path.join(BRUT, "osm_galati_limita.json"), encoding="utf-8"))
    rel = [e for e in L["elements"] if e["type"] == "relation"][0]
    rings = rings_of(rel)
    latc, lonc, area = centroid(rings)
    print("centrul municipiului: %.5f N %.5f E (aria %.1f km², %d inele)" % (latc, lonc, area, len(rings)))
    GL, GO = rg.GLAT[rg.PSL], rg.GLON[rg.PSL]
    KX, KY = rg.KX, rg.KY
    lat00, lon00 = float(GL[0, 0]), float(GO[0, 0])          # centrul celulei de 1 km (0, 0) a ferestrei
    # celula de 1 km în care cade centrul și blocul de 1 km care cuprinde cercul
    rc = int(round((lat00 - latc) * KY)); cc = int(round((lonc - lon00) * KX))
    n1 = int(math.ceil(R500_KM)) + 1
    r0, c0 = rc - n1, cc - n1                                  # colțul NV al blocului, în celule de 1 km
    H = W = 2 * (2 * n1 + 1)
    # centrul celulei de 500 m (i, j): la ±0,25 km de centrul celulei de 1 km din care face parte
    ii, jj = np.mgrid[0:H, 0:W]
    lat5 = lat00 - (r0 + ii // 2) / KY + 0.25 / KY * np.where(ii % 2 == 0, 1, -1)
    lon5 = lon00 + (c0 + jj // 2) / KX + 0.25 / KX * np.where(jj % 2 == 0, -1, 1)
    dist = np.hypot((lat5 - latc) * KY, (lon5 - lonc) * KX)
    ins = dist <= R500_KM
    north = lat00 - r0 / KY + 0.5 / KY; west = lon00 + c0 / KX - 0.5 / KX
    dlat, dlon = 0.5 / KY, 0.5 / KX

    def cell(la, lo):
        i = np.floor((north - la) / dlat).astype(int); j = np.floor((lo - west) / dlon).astype(int)
        ok = (i >= 0) & (i < H) & (j >= 0) & (j < W)
        return i, j, ok
    road = np.zeros((H, W), np.uint8); bridge = np.zeros((H, W), bool)
    ways = []
    # străzile: pătratul cercului, cu 1 km margine, rotunjit în afară la 0,01°
    S_, N_ = math.floor((latc - (R500_KM + 1) / KY) * 100) / 100, math.ceil((latc + (R500_KM + 1) / KY) * 100) / 100
    W_, E_ = math.floor((lonc - (R500_KM + 1) / KX) * 100) / 100, math.ceil((lonc + (R500_KM + 1) / KX) * 100) / 100
    p = os.path.join(BRUT, STRAZI)
    if not (os.path.exists(p) and os.path.getsize(p) > 1000):
        import drumuri_descarca as dd
        q = ('[out:json][timeout:300];way["highway"~"^(motorway|trunk|primary|secondary|tertiary|residential|unclassified|'
             'living_street|road)(_link)?$"](%.2f,%.2f,%.2f,%.2f);out tags geom;' % (S_, W_, N_, E_))
        b = overpass(dd, q)
        open(p + ".part", "wb").write(b); os.replace(p + ".part", p)
        print("%s descărcat (%.2f,%.2f,%.2f,%.2f): %d kB" % (STRAZI, S_, W_, N_, E_, len(b) // 1000))
    for fn in (STRAZI,):
        for e in json.load(open(os.path.join(BRUT, fn), encoding="utf-8"))["elements"]:
            if e.get("type") == "way" and e.get("geometry") and e.get("tags", {}).get("highway") in CLS:
                ways.append(e)
    seen = set()
    nw = 0
    for e in ways:
        if e["id"] in seen:
            continue
        seen.add(e["id"]); nw += 1
        g = e["geometry"]; br = e["tags"].get("bridge") not in (None, "no"); c = CLS[e["tags"]["highway"]]
        for a, b in zip(g[:-1], g[1:]):
            dk = math.hypot((b["lon"] - a["lon"]) * KX, (b["lat"] - a["lat"]) * KY)
            n = max(1, int(math.ceil(dk / 0.025)))
            t = (np.arange(n + 1) / n)
            la = a["lat"] + (b["lat"] - a["lat"]) * t; lo = a["lon"] + (b["lon"] - a["lon"]) * t
            i, j, ok = cell(la, lo)
            i, j = i[ok], j[ok]
            cur = road[i, j]
            road[i, j] = np.where((cur == 0) | (cur > c), c, cur)
            if br:
                bridge[i, j] = True
    # relieful: media GLO-30 pe celulă
    import tifffile
    zs = np.zeros((H, W)); zn = np.zeros((H, W))
    for fn in ("dem_N45E027.tif", "dem_N45E028.tif"):
        p = os.path.join(BRUT, fn)
        if not os.path.exists(p):
            continue
        t = tifffile.TiffFile(p); pg = t.pages[0]
        sx, sy = pg.tags["ModelPixelScaleTag"].value[:2]; tp = pg.tags["ModelTiepointTag"].value
        Z = pg.asarray().astype(np.float64)
        la = tp[4] - (np.arange(Z.shape[0]) + 0.5) * sy; lo = tp[3] + (np.arange(Z.shape[1]) + 0.5) * sx
        rs = (la >= north - H * dlat - 0.01) & (la <= north + 0.01); cs = (lo >= west - 0.01) & (lo <= west + W * dlon + 0.01)
        if not rs.any() or not cs.any():
            continue
        Zs = Z[np.ix_(rs, cs)]; LA, LO = np.meshgrid(la[rs], lo[cs], indexing="ij")
        i, j, ok = cell(LA.ravel(), LO.ravel())
        v = Zs.ravel(); ok &= np.isfinite(v) & (v > -500)
        np.add.at(zs, (i[ok], j[ok]), v[ok]); np.add.at(zn, (i[ok], j[ok]), 1)
    z = np.where(zn > 0, zs / np.maximum(zn, 1), np.nan)
    mun = np.zeros((H, W), bool)
    for ring in rings:
        mun |= inside(ring, lat5, lon5)
    y1 = (lat00 - lat5) * KY; x1 = (lon5 - lon00) * KX          # coordonate în grila de 1 km a ferestrei (rând, coloană)
    os.makedirs(DD, exist_ok=True)
    np.savez_compressed(os.path.join(DD, "drumuri_500m.npz"), road=road, bridge=bridge, z=z.astype(np.float32), mun=mun,
                        inside=ins, lat=lat5, lon=lon5, y1=y1, x1=x1,
                        geo=np.array([north, west, dlat, dlon, H, W, latc, lonc, R500_KM], np.float64))
    print("grila %d × %d (500 m), %d celule în cercul de %.0f km: %d cu drumuri (%d cu poduri), %d în municipiu; "
          "căi carosabile citite: %d; relieful %.0f…%.0f m" % (H, W, int(ins.sum()), R500_KM, int(((road > 0) & ins).sum()),
                                                            int((bridge & ins).sum()), int((mun & ins).sum()), nw,
                                                            np.nanmin(z[ins]), np.nanmax(z[ins])))


if __name__ == "__main__":
    main()
