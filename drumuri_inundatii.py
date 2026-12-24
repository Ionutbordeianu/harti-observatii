# -*- coding: utf-8 -*-
"""Inundații locale și viituri rapide (zona Galați, aceeași fereastră și aceleași ore ca pagina de drumuri).

Metoda (pe scurt, fiecare pas din literatură):
  1. Rețeaua de văi: direcțiile de scurgere HydroSHEDS v1.1 la 15" (Lehner, Verdin & Jarvis, 2008: relieful SRTM
     condiționat hidrologic, cu râurile cartate „arse”), decupate din rețeaua pe țară (inundatii_tara.py), cu
     suprafața bazinului din amonte și lungimea și panta cursului principal (cotele: Copernicus DEM GLO-90). Până la
     13.12.2026 rețeaua se calcula aici cu D8 pe relieful Copernicus (~220 m, depresiunile umplute cu Priority-Flood,
     Barnes et al., 2014), dar în câmpie (Brăila, Siretul inferior) ieșeau văi drepte care nu există; varianta veche
     se folosește doar dacă rețeaua pe țară nu e încă gata.
  2. Timpul de concentrare al fiecărui bazin: formula Témez (norma spaniolă 5.2-IC), Tc = 0,3·(L/J^0,25)^0,76
     (ore; L în km, J pantă în m/m). Durata ploii luate în calcul = Tc (rotunjită la 1, 2, 3, 4, 6, 9 sau 12 h).
  3. Pericolul de viitură rapidă ca în metoda ERICHA (Corral et al., 2019, Journal of Hydrology 572 — sistemul
     folosit în EFAS pentru viituri rapide): ploaia medie pe tot bazinul din amonte, pe durata Tc (observată radar +
     pluviometre, apoi prognoza radar și modelele, ca la drumuri), comparată cu ploaia care revine o dată la
     5, 10, 20, 50 și 100 de ani pentru aceeași durată.
  4. Ploile de referință: curbele intensitate–durată–frecvență actualizate pentru România (Sîrbu, Racovițeanu &
     Drobot, 2026, Climate 14(1):7, ecuația Sherman I = a/(D+b)^c, I în mm/min, D în minute, 5–1440 min), cu zona
     fiecărui punct din harta regiunilor din articol (fig. 15b, digitizată în idf_ro.py; în fereastra Galațiului
     sunt zonele III, IV, V și VI — stația Galați e în zona V, centrul orașului la limita zonelor IV și V). Pentru o
     vale, pragul e media pragurilor punctuale pe tot bazinul din amonte (la fel ca ploaia). În afara României
     (Moldova, Ucraina) se folosește zona celui mai apropiat punct din țară. Curbele sunt pentru un punct: ploaia
     medie pe un bazin mare e în mod natural mai mică, deci la bazinele mari pericolul poate fi subestimat (nu se
     aplică un factor de reducere areală).
  5. În oraș (municipiul Galați): ploaia din fiecare punct (1 km) în 15 min, 30 min, 1 h și 3 h, comparată cu aceleași praguri
     (NP 133-2022: canalizarea pluvială se dimensionează la ploaia de 5 ani în localitățile sub 100.000 de locuitori
     și la cea de 10 ani peste; durata de calcul pornește de la 5–15 minute, de aceea și duratele sub o oră).
Ce NU intră: umiditatea solului, solul înghețat și topirea zăpezii, capacitatea reală a albiilor și a canalizării;
râurile mari (Dunărea, Siretul, Prutul, Bârladul) au bazinele mult în afara zonei și sunt excluse (vezi pagina
Inundații: AFDJ, GloFAS, INHGA)."""
import io
import os
import math
import heapq
import logging
import urllib.request
import numpy as np
import idf_ro

log = logging.getLogger("drumuri")

VERSION = 2                         # 2: rețeaua HydroSHEDS 15" (din inundatii_tara.py), în locul D8 pe relief
TILE_URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
COP_URL = "https://copernicus-dem-90m.s3.amazonaws.com/{n}/{n}.tif"
Z = 10
DLAT, DLON = 0.002, 0.0028          # ~222 m × ~219 m la 45,4° N
R_DOM_KM = 85.0                     # bazinele se calculează pe 85 km în jurul Galațiului
A_MIN, A_MAX = 2.0, 1000.0          # văile luate în calcul: bazin între 2 și 1000 km²
DURS = [1, 2, 3, 4, 6, 9, 12]       # ore
URB_D = (0.25, 0.5, 1, 3)           # duratele pentru orașe (ore); IDF: 5 min – 24 h
# Sîrbu, Racovițeanu & Drobot (2026), Climate 14(1):7, tabelele 5–9 și harta zonelor (idf_ro.py)
TS = list(idf_ro.TS)


def idf_depth(T, d_h, zone):
    """ploaia (mm) care revine o dată la T ani pe durata d_h ore, în zona dată (1..10, poate fi tablou)"""
    return idf_ro.depth(zone, T, d_h)


def classify_thr(depth, thr):
    """thr: pragurile (…, 5) pentru 5 / 10 / 20 / 50 / 100 ani. 0 = sub ploaia de 5 ani; 1..5 = peste ploaia de
       5 / 10 / 20 / 50 / 100 ani"""
    d = np.asarray(depth)
    k = np.zeros(d.shape, np.int8)
    for m in range(len(TS)):
        k += (d >= thr[..., m]).astype(np.int8)
    return k


def classify(depth, d_h, zone):
    thr = np.stack([idf_depth(T, d_h, zone) for T in TS], axis=-1)
    return classify_thr(depth, thr)


# ---------------- relieful ----------------
def _merc(lat, lon, z):
    n = 256.0 * 2 ** z
    x = (np.asarray(lon) + 180.0) / 360.0 * n
    y = (1.0 - np.arcsinh(np.tan(np.radians(lat))) / math.pi) / 2.0 * n
    return x, y


def download_dem(lat_n, lat_s, lon_w, lon_e, get=None):
    """mozaicul de dale Terrarium (elevație = R·256 + G + B/256 − 32768) și eșantionarea pe grila lat/lon"""
    from PIL import Image
    x0, y0 = _merc(lat_n, lon_w, Z); x1, y1 = _merc(lat_s, lon_e, Z)
    tx0, tx1, ty0, ty1 = int(x0 // 256), int(x1 // 256), int(y0 // 256), int(y1 // 256)
    W, H = (tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256
    mos = np.zeros((H, W), np.float32)
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            url = TILE_URL.format(z=Z, x=tx, y=ty)
            data = get(url) if get else urllib.request.urlopen(
                urllib.request.Request(url, headers={"User-Agent": "HartiMeteo/1.0"}), timeout=60).read()
            im = np.asarray(Image.open(io.BytesIO(data)).convert("RGB")).astype(np.float64)
            e = im[..., 0] * 256.0 + im[..., 1] + im[..., 2] / 256.0 - 32768.0
            mos[(ty - ty0) * 256:(ty - ty0 + 1) * 256, (tx - tx0) * 256:(tx - tx0 + 1) * 256] = e
    lats = lat_n - (np.arange(int(round((lat_n - lat_s) / DLAT)) + 1) * DLAT)
    lons = lon_w + np.arange(int(round((lon_e - lon_w) / DLON)) + 1) * DLON
    LA, LO = np.meshgrid(lats, lons, indexing="ij")
    px, py = _merc(LA, LO, Z)
    px -= tx0 * 256 + 0.5; py -= ty0 * 256 + 0.5
    i0 = np.clip(np.floor(py).astype(int), 0, H - 2); j0 = np.clip(np.floor(px).astype(int), 0, W - 2)
    fy = np.clip(py - i0, 0, 1); fx = np.clip(px - j0, 0, 1)
    z = (mos[i0, j0] * (1 - fy) * (1 - fx) + mos[i0 + 1, j0] * fy * (1 - fx) + mos[i0, j0 + 1] * (1 - fy) * fx
         + mos[i0 + 1, j0 + 1] * fy * fx)
    return lats, lons, z.astype(np.float64)


def _fetch(url, get):
    if get:
        return get(url)
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "HartiMeteo/1.0"}), timeout=120).read()


def download_dem_cop(lat_n, lat_s, lon_w, lon_e, get=None):
    """Copernicus GLO-90: plăci de 1°×1°, GeoTIFF (pixel = punct; prima linie = latitudinea de sus a plăcii)"""
    import tifffile
    la0, la1 = int(math.floor(lat_s)), int(math.floor(lat_n))
    lo0, lo1 = int(math.floor(lon_w)), int(math.floor(lon_e))
    tiles = {}
    npd = None
    for la in range(la0, la1 + 1):
        for lo in range(lo0, lo1 + 1):
            n = "Copernicus_DSM_COG_30_%s%02d_00_%s%03d_00_DEM" % ("N" if la >= 0 else "S", abs(la), "E" if lo >= 0 else "W", abs(lo))
            t = tifffile.TiffFile(io.BytesIO(_fetch(COP_URL.format(n=n), get)))
            pg = t.pages[0]
            sc = pg.tags[33550].value; tp = pg.tags[33922].value
            a = pg.asarray().astype(np.float32)
            if abs(tp[3] - lo) > 1e-6 or abs(tp[4] - (la + 1)) > 1e-6 or abs(sc[0] - 1.0 / a.shape[1]) > 1e-9 \
                    or abs(sc[1] - 1.0 / a.shape[0]) > 1e-9 or a.shape[0] != a.shape[1]:
                raise ValueError("placa %s are altă geometrie decât cea așteptată" % n)
            npd = npd or a.shape[0]
            if a.shape[0] != npd:
                raise ValueError("plăci cu rezoluții diferite")
            tiles[(la, lo)] = a
    H, W = (la1 - la0 + 1) * npd, (lo1 - lo0 + 1) * npd
    mos = np.zeros((H, W), np.float32)
    for (la, lo), a in tiles.items():
        r = (la1 - la) * npd; c = (lo - lo0) * npd
        mos[r:r + npd, c:c + npd] = np.where(np.isfinite(a) & (a > -1000), a, 0.0)
    lats = lat_n - (np.arange(int(round((lat_n - lat_s) / DLAT)) + 1) * DLAT)
    lons = lon_w + np.arange(int(round((lon_e - lon_w) / DLON)) + 1) * DLON
    LA, LO = np.meshgrid(lats, lons, indexing="ij")
    py = (la1 + 1 - LA) * npd; px = (LO - lo0) * npd
    i0 = np.clip(np.floor(py).astype(int), 0, H - 2); j0 = np.clip(np.floor(px).astype(int), 0, W - 2)
    fy = np.clip(py - i0, 0, 1); fx = np.clip(px - j0, 0, 1)
    z = (mos[i0, j0] * (1 - fy) * (1 - fx) + mos[i0 + 1, j0] * fy * (1 - fx) + mos[i0, j0 + 1] * (1 - fy) * fx
         + mos[i0 + 1, j0 + 1] * fy * fx)
    return lats, lons, z.astype(np.float64)


NB = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def priority_flood(z, eps=1e-3):
    """Barnes et al. (2014): umple depresiunile, cu o pantă mică (eps m) ca să nu rămână zone plate"""
    ny, nx = z.shape
    zf = z.copy()
    seen = np.zeros(z.shape, bool)
    h = []
    for i in range(ny):
        for j in (0, nx - 1):
            if not seen[i, j]:
                seen[i, j] = True; heapq.heappush(h, (zf[i, j], i, j))
    for j in range(1, nx - 1):
        for i in (0, ny - 1):
            if not seen[i, j]:
                seen[i, j] = True; heapq.heappush(h, (zf[i, j], i, j))
    while h:
        zc, i, j = heapq.heappop(h)
        for di, dj in NB:
            a, b = i + di, j + dj
            if 0 <= a < ny and 0 <= b < nx and not seen[a, b]:
                seen[a, b] = True
                if zf[a, b] <= zc:
                    zf[a, b] = zc + eps
                heapq.heappush(h, (zf[a, b], a, b))
    return zf


def d8(zf, dy_m, dx_m):
    """receptorul fiecărei celule (indice plat; −1 = iese din domeniu), pe panta cea mai mare"""
    ny, nx = zf.shape
    best = np.zeros(zf.shape); rec = np.full(zf.shape, -1, np.int64)
    ii, jj = np.mgrid[0:ny, 0:nx]
    for di, dj in NB:
        a = ii + di; b = jj + dj
        ok = (a >= 0) & (a < ny) & (b >= 0) & (b < nx)
        za = np.full(zf.shape, np.inf); za[ok] = zf[a[ok], b[ok]]
        dist = np.hypot(di * dy_m, dj * dx_m[:, None] * np.ones((1, nx)))
        s = (zf - za) / dist
        upd = ok & (s > best)
        best = np.where(upd, s, best)
        rec = np.where(upd, a * nx + b, rec)
    # celulele de pe margine fără vecin mai jos ies din domeniu
    return rec.ravel()


def build_static(center, path, get=None):
    """relieful și rețeaua de scurgere: se calculează o singură dată și se păstrează în path"""
    lat_c, lon_c = center
    dlat = R_DOM_KM / 110.57; dlon = R_DOM_KM / (111.32 * math.cos(math.radians(lat_c)))
    src = "Copernicus DEM GLO-90"
    try:
        lats, lons, z = download_dem_cop(lat_c + dlat, lat_c - dlat, lon_c - dlon, lon_c + dlon, get=get)
    except Exception as e:
        log.warning("inundații locale: Copernicus DEM indisponibil (%s); folosesc AWS Terrain Tiles", e)
        lats, lons, z = download_dem(lat_c + dlat, lat_c - dlat, lon_c - dlon, lon_c + dlon, get=get)
        src = "AWS Terrain Tiles (Mapzen)"
    ny, nx = z.shape
    dy_m = DLAT * 110570.0
    dx_m = DLON * 111320.0 * np.cos(np.radians(lats))
    zf = priority_flood(z)
    rec = d8(zf, dy_m, dx_m)
    n = ny * nx
    order = np.argsort(-zf.ravel(), kind="stable")             # de la cel mai înalt la cel mai jos
    cell_km2 = (dy_m * dx_m / 1e6)[:, None] * np.ones((1, nx))
    area = cell_km2.ravel().copy()
    z0 = z.ravel()
    ii, jj = np.divmod(np.arange(n), nx)
    dxr = dx_m[ii]
    # lungimea cursului cel mai lung (km) și cota la izvorul lui, apoi suprafața și „atinge marginea”
    Lk = np.zeros(n); ztop = z0.copy(); lvl = np.zeros(n, np.int32)
    edge = np.zeros(n, bool)
    edge_cell = (ii == 0) | (ii == ny - 1) | (jj == 0) | (jj == nx - 1)
    edge |= edge_cell
    for c in order:
        d = rec[c]
        if d < 0:
            continue
        di = ii[d] - ii[c]; dj = jj[d] - jj[c]
        step = math.hypot(di * dy_m, dj * dxr[c]) / 1000.0
        if Lk[c] + step > Lk[d]:
            Lk[d] = Lk[c] + step; ztop[d] = ztop[c]
        area[d] += area[c]
        if lvl[c] + 1 > lvl[d]:
            lvl[d] = lvl[c] + 1
        if edge[c]:
            edge[d] = True
    J = np.maximum((ztop - z0) / np.maximum(Lk * 1000.0, 1.0), 1e-4)
    tc = 0.3 * (np.maximum(Lk, 0.2) / J ** 0.25) ** 0.76
    np.savez_compressed(path, v=VERSION, center=np.array(center), lats=lats, lons=lons, z=z.astype(np.float32),
                        rec=rec.astype(np.int32), area=area.astype(np.float32), Lk=Lk.astype(np.float32),
                        J=J.astype(np.float32), tc=tc.astype(np.float32), edge=edge, lvl=lvl, src=src)
    log.info("inundații locale: relieful (%s) și rețeaua de scurgere calculate (%d×%d celule)", src, ny, nx)


NAT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "inundatii", "hidro_tara.npz")


def build_static_hs(center, path, nat=None):
    """rețeaua de scurgere a zonei Galațiului decupată din rețeaua pe țară (inundatii_tara.py): direcțiile HydroSHEDS
       la 15" (relieful SRTM condiționat, cu râurile cartate „arse”, deci văile urmează râurile reale și în câmpie,
       unde D8 pe relieful Copernicus dădea văi drepte și false), cu suprafața bazinelor și timpul de concentrare
       Témez calculate pe toată rețeaua; bazinele care încep în afara decupajului sunt marcate"""
    nat = nat or NAT
    S = np.load(nat)
    HYn, HXn = (int(v) for v in S["hshape"]); top = float(S["top"]); left = float(S["left"])
    hs = 240
    lat_c, lon_c = center
    dlat = R_DOM_KM / 110.57; dlon = R_DOM_KM / (111.32 * math.cos(math.radians(lat_c)))
    r0 = max(0, int(math.floor((top - (lat_c + dlat)) * hs))); r1 = min(HYn, int(math.ceil((top - (lat_c - dlat)) * hs)))
    c0 = max(0, int(math.floor((lon_c - dlon - left) * hs))); c1 = min(HXn, int(math.ceil((lon_c + dlon - left) * hs)))
    ny, nx = r1 - r0, c1 - c0
    G = ((r0 + np.arange(ny))[:, None] * HXn + (c0 + np.arange(nx))[None, :]).ravel()
    rec_g = S["rec"].astype(np.int64); lvl_g = S["lvl"].astype(np.int64)
    loc = np.full(rec_g.size, -1, np.int64); loc[G] = np.arange(G.size)
    rg_ = rec_g[G]
    rec = np.where(rg_ >= 0, loc[np.maximum(rg_, 0)], -1)
    edge = S["edge"][G].copy()
    src_out = np.flatnonzero((loc < 0) & (rec_g >= 0))
    tgt = loc[rec_g[src_out]]
    edge[tgt[tgt >= 0]] = True
    lvl = lvl_g[G]
    has = (rec >= 0) & (lvl >= 0)
    o = np.argsort(lvl, kind="stable"); o = o[has[o]]
    for g in np.split(o, np.nonzero(np.diff(lvl[o]))[0] + 1):
        np.logical_or.at(edge, rec[g], edge[g])
    lats = top - (r0 + np.arange(ny) + 0.5) / hs
    lons = left + (c0 + np.arange(nx) + 0.5) / hs
    np.savez_compressed(path + ".tmp.npz", v=VERSION, center=np.array(center), lats=lats, lons=lons, rec=rec.astype(np.int32),
                        area=S["area"][G], tc=S["tc"][G], edge=edge, lvl=lvl.astype(np.int32),
                        src="HydroSHEDS v1.1 15\" (rețeaua pe țară)", nat_mtime=os.path.getmtime(nat))
    os.replace(path + ".tmp.npz", path)
    log.info("inundații locale: rețeaua HydroSHEDS decupată din cea pe țară (%d×%d celule de 15\")", ny, nx)


class Hidro:
    def __init__(self, path, GL, GO, center, get=None):
        hs = os.path.exists(NAT)
        try:
            S = np.load(path)
            ok = int(S["v"]) == VERSION and np.allclose(S["center"], center, atol=1e-3)
            if hs:
                ok = ok and "nat_mtime" in S.files and abs(float(S["nat_mtime"]) - os.path.getmtime(NAT)) < 1.0
        except Exception:
            ok = False
        if not ok:
            if hs:
                build_static_hs(center, path)
            else:                      # rețeaua pe țară nu e încă gata: relieful Copernicus și D8, ca înainte
                build_static(center, path, get=get)
            S = np.load(path)
        self.lats, self.lons = S["lats"], S["lons"]
        self.src = str(S["src"]) if "src" in S.files else "AWS Terrain Tiles (Mapzen)"
        self.rec = S["rec"].astype(np.int64); self.area = S["area"].astype(np.float64)
        self.tc = S["tc"].astype(np.float64); self.edge = S["edge"]
        ny, nx = len(self.lats), len(self.lons)
        self.n = ny * nx
        LA, LO = np.meshgrid(self.lats, self.lons, indexing="ij")
        # celula de 1 km a ferestrei (rândurile = latitudine, coloanele = longitudine, grilă regulată)
        lat0, dla = float(GL[0, 0]), float(GL[1, 0] - GL[0, 0])
        lon0, dlo = float(GO[0, 0]), float(GO[0, 1] - GO[0, 0])
        r = np.round((LA - lat0) / dla).astype(np.int64); c = np.round((LO - lon0) / dlo).astype(np.int64)
        self.inside = (r >= 0) & (r < GL.shape[0]) & (c >= 0) & (c < GL.shape[1])
        self.win = np.where(self.inside, r * GL.shape[1] + c, 0).ravel()
        self.w = np.cos(np.radians(LA)).ravel()                 # aria celulei ∝ cos(lat)
        self.chan = ((self.area >= A_MIN) & (self.area <= A_MAX) & ~self.edge & self.inside.ravel())
        self.dur = np.array([next((d for d in DURS if d >= t), DURS[-1]) for t in self.tc])
        # acumularea pe rețea, nivel cu nivel (nivelul = cel mai lung drum de celule din amonte): la fiecare nivel
        # toate celulele din amonte sunt deja complete
        lvl = S["lvl"].astype(np.int64)
        has = (self.rec >= 0) & (lvl >= 0)
        o = np.argsort(lvl, kind="stable"); o = o[has[o]]
        lv = lvl[o]
        cut = np.nonzero(np.diff(lv))[0] + 1
        self.groups = [(g, self.rec[g]) for g in np.split(o, cut)]
        self.wacc = self.accumulate(self.w[:, None])[:, 0]
        # zona IDF a fiecărui punct al reliefului și a fiecărei celule de 1 km a ferestrei
        self.zone = idf_ro.zone_at(LA, LO).ravel()
        self.zone_win = idf_ro.zone_at(GL, GO).ravel()
        # pragul unei văi = media pragurilor punctuale pe bazinul din amonte (aceeași medie ca pentru ploaie):
        # thr[:, k, m] = durata DURS[k], probabilitatea 1:TS[m]
        pt = np.stack([np.stack([idf_depth(T, d, self.zone) for T in TS], axis=-1) for d in DURS], axis=1)
        nk = len(DURS) * len(TS)
        self.thr = (self.accumulate(pt.reshape(self.n, nk) * self.w[:, None]) / self.wacc[:, None]).reshape(
            self.n, len(DURS), len(TS)).astype(np.float32)
        del pt
        # în oraș: pragurile punctuale de 1 h și 3 h ale fiecărei celule de 1 km
        self.thr_win = {d: np.stack([idf_depth(T, d, self.zone_win) for T in TS], axis=-1) for d in URB_D}

    def accumulate(self, x):
        y = np.array(x, dtype=np.float64, copy=True)
        for g, d in self.groups:
            np.add.at(y, d, y[g])
        return y

    def basin_mean(self, X):
        """X: (celule fereastră, k) ploaia pe celulele de 1 km → media pe bazinul din amonte, (n, k)"""
        x = X[self.win] * self.w[:, None]
        return self.accumulate(x) / self.wacc[:, None]


# ---------------- ploaia în timp ----------------
def cumulative(times, rates_obs, frames):
    """curba ploii cumulate (mm) pe celulele ferestrei.
       rates_obs: [(H, mm în ora încheiată la H)] orare, crescător; frames: [(t, intensitate mm/h)] prognoza (de la acum)
       întoarce (timpii, C) cu C[k] = mm cumulați până la timpii[k]"""
    pts = []                                   # (t, C)
    if rates_obs:
        from datetime import timedelta
        t0 = rates_obs[0][0] - timedelta(hours=1)
        C = np.zeros_like(rates_obs[0][1], dtype=np.float64)
        pts.append((t0, C.copy()))
        for H, a in rates_obs:
            C = C + np.nan_to_num(a); pts.append((H, C.copy()))
    if frames:
        tA, CA = pts[-1] if pts else (frames[0][0], np.zeros_like(frames[0][1], dtype=np.float64))
        # golul dintre ultima oră analizată și „acum”: intensitatea ultimei ore, apoi cea de acum (liniar)
        r_last = np.nan_to_num(rates_obs[-1][1]) if rates_obs else np.nan_to_num(frames[0][1])
        prev_t, prev_r, C = tA, r_last, CA
        for t, r in frames:
            if t <= prev_t:
                prev_r = np.nan_to_num(r); continue
            dt = (t - prev_t).total_seconds() / 3600.0
            r = np.nan_to_num(r)
            # gol lung între ultima oră analizată și prima imagine: intensitatea unui singur moment nu se întinde pe tot golul
            m = np.minimum(prev_r, r) if (rates_obs and prev_t is tA and dt > 1 / 3) else 0.5 * (prev_r + r)
            C = C + m * dt
            pts.append((t, C.copy())); prev_t, prev_r = t, r
    return pts


def accum(pts, t, d_h):
    """ploaia (mm) căzută în intervalul (t − d_h, t], din curba cumulată (interpolare liniară)"""
    from datetime import timedelta

    def at(tt):
        if tt <= pts[0][0]:
            return pts[0][1]
        for k in range(1, len(pts)):
            if tt <= pts[k][0]:
                t0, c0 = pts[k - 1]; t1, c1 = pts[k]
                f = (tt - t0).total_seconds() / max((t1 - t0).total_seconds(), 1.0)
                return c0 + (c1 - c0) * f
        return pts[-1][1]
    return np.maximum(at(t) - at(t - timedelta(hours=d_h)), 0.0)


def hazard(H, pts, t, show_mask, urban_mask):
    """câmpurile pe celulele ferestrei (1 km) la momentul t:
       ff  clasa viiturii rapide (0–5, maxim pe văile din celulă), ffp ploaia medie pe bazin (mm), ffd durata (h),
       ffa bazinul (km²), ffr raportul față de ploaia de 5 ani (%), pl clasa ploii în oraș (0–5), plp / pl3 ploaia
       în 1 h / 3 h (mm)"""
    nwin = show_mask.size
    out = {k: np.full(nwin, np.nan, np.float32) for k in ("ff", "ffp", "ffd", "ffa", "ffr", "pl", "plp", "pl3")}
    ratio = np.full(H.n, -1.0); dep = np.zeros(H.n); cls = np.zeros(H.n, np.int8)
    for kd, d in enumerate(DURS):
        sel = H.chan & (H.dur == d)
        if not sel.any():
            continue
        A = accum(pts, t, d)
        bm = H.basin_mean(A[:, None])[:, 0]
        thr = H.thr[:, kd, :]
        r = bm / thr[:, 0]
        ratio = np.where(sel, r, ratio); dep = np.where(sel, bm, dep)
        cls = np.where(sel, classify_thr(bm, thr), cls)
    # pe fiecare celulă de 1 km: valea cu raportul cel mai mare
    idx = np.nonzero(H.chan & show_mask[H.win])[0]
    if idx.size:
        wv = H.win[idx]
        o = np.lexsort((ratio[idx], wv))                   # după celulă, apoi după raport (crescător)
        last = np.r_[wv[o][1:] != wv[o][:-1], True]        # ultima din fiecare celulă = raportul maxim
        sel = idx[o][last]; w = H.win[sel]
        out["ff"][w] = cls[sel]; out["ffp"][w] = dep[sel]; out["ffd"][w] = H.dur[sel]
        out["ffa"][w] = H.area[sel]; out["ffr"][w] = np.round(ratio[sel] * 100.0)
    # în oraș: ploaia din fiecare punct, 15 min – 3 h
    a1 = accum(pts, t, 1); a3 = accum(pts, t, 3)
    k = np.max([classify_thr(accum(pts, t, d), H.thr_win[d]) for d in URB_D], axis=0)
    um = urban_mask & show_mask
    out["pl"][um] = k[um]; out["plp"][um] = a1[um]; out["pl3"][um] = a3[um]
    return out
