# -*- coding: utf-8 -*-
"""Pericolul de viituri rapide pe văi și de inundații din ploaie în orașe, pe toată România (celule de 1 km),
pentru următoarele 12 ore. Aceeași metodă ca harta Galațiului (drumuri_inundatii.py), pe grila de 1 km a paginii radar:

  1. Relieful: Copernicus DEM GLO-90 (ESA/Airbus, copia publică de pe AWS), media celor ~120 de puncte de 90 m din
     fiecare celulă de 1 km (grila de 1 km e și cea a sistemului european EFAS). Depresiunile se umplu cu
     Priority-Flood (Barnes, Lehman & Mulla, 2014), scurgerea pe direcția celei mai mari pante (D8, O'Callaghan &
     Mark, 1984). Rezultă rețeaua de văi, suprafața bazinului din amonte, lungimea și panta cursului principal.
     Se păstrează și panta versanților (media și partea cu pante ≥ 15° și ≥ 25° din fiecare celulă), pentru
     stratul de versanți.
  2. Timpul de concentrare: formula Témez (norma spaniolă 5.2-IC), Tc = 0,3·(L/J^0,25)^0,76 (ore; L în km, J în
     m/m); durata ploii luate în calcul = Tc rotunjită în sus la 1, 2, 3, 4, 6, 9 sau 12 h.
  3. Pericolul de viitură rapidă ca în metoda ERICHA (Corral et al., 2019, Journal of Hydrology 572; sistemul de
     viituri rapide al EFAS): ploaia medie pe tot bazinul din amonte, pe durata Tc, comparată cu ploaia care revine
     o dată la 5, 10, 20, 50 și 100 de ani pentru aceeași durată, mediată la fel pe bazin. Ploile de referință:
     curbele IDF ale României (Sîrbu, Racovițeanu & Drobot, 2026, Climate 14(1):7), cu zona fiecărui punct
     (idf_ro.py). Văile luate în calcul: bazin între 10 și 1000 km² (râurile mari: GloFAS, pe aceeași pagină).
  4. În orașe (gradul de urbanizare Eurostat din GHSL, GHS-SMOD R2023A v2, 1 km: orașe și suburbii, codurile
     21–30): ploaia din fiecare celulă în 1 h și 3 h, comparată cu aceleași praguri (canalizarea pluvială se
     dimensionează, după EN 752, pentru ploi de 1:1–1:10 ani, după tipul zonei).
  5. Ploaia: cea măsurată (radarele ANM corectate cu pluviometrele) în ultimele 12 ore și prognoza hărții de drumuri
     pe țară (prognoza radar îmbinată cu modelele 0–6 h, apoi modelele, până la 12 h): drumuri.py (DRUM_ZONA=tara)
     scrie drumuri_date/tara/ploaie_flux_tara.npz.
Ce NU intră: umiditatea solului, solul înghețat și topirea zăpezii, capacitatea reală a albiilor și a canalizării,
reducerea areală a ploii pe bazinele mari (curbele IDF sunt pentru un punct, deci pericolul pe bazinele mari poate
fi subestimat). Ieșiri: inundatii/tara/ (index.js, static.dat, f_LLL.dat), publicate de radar_galati.py."""
import io
import os
import sys
import json
import math
import time
import zipfile
import logging
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import radar_galati as rg          # noqa: E402  fereastra implicită = pagina radar (toată țara), ca drumurile pe țară
import drumuri_inundatii as dfl     # noqa: E402
import idf_ro                       # noqa: E402

log = logging.getLogger("inundatii_tara")
DIR = os.path.join(HERE, "inundatii")
OUT = os.path.join(DIR, "tara")
STATIC = os.path.join(DIR, "hidro_tara.npz")
FLUX = os.path.join(HERE, "drumuri_date", "tara", "ploaie_flux_tara.npz")
VERSION = 1
GL, GO = rg.GLAT[rg.PSL], rg.GLON[rg.PSL]
NY, NX = GL.shape
N = NY * NX
A_MIN, A_MAX = 10.0, 1000.0
DURS = dfl.DURS
TS = dfl.TS
MAX_AGE_H = 2.0                    # ploaia prognozată mai veche de atât nu se mai folosește
COP_URL = dfl.COP_URL
SMOD_URL = ("https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_SMOD_GLOBE_R2023A/"
            "GHS_SMOD_E2020_GLOBE_R2023A_54009_1000/V2-0/tiles/GHS_SMOD_E2020_GLOBE_R2023A_54009_1000_V2_0_R%d_C%d.zip")
SMOD_TILES = [(r, c) for r in (3, 4, 5) for c in (19, 20, 21, 22)]
URBAN_MIN = 21                     # GHS-SMOD nivelul 2: 21 suburban, 22–23 orașe mici, 30 centru urban
UA = {"User-Agent": "HartiMeteo-Inundatii/1.0 (pagina publica de informare)"}


def _get(url, tries=3, timeout=120):
    for i in range(tries):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                raise
            if i == tries - 1:
                raise
        except Exception:
            if i == tries - 1:
                raise
        time.sleep(3 * (i + 1))


# ---------------- datele statice (o singură dată) ----------------
def dem_1km():
    """media altitudinii (m) și pantele versanților din punctele de 90 m ale fiecărei celule de 1 km"""
    import tifffile
    KX, KY = rg.KX, rg.KY
    g0la, g0lo = float(GL[0, 0]), float(GO[0, 0])
    la_n = g0la + 0.5 / KY; la_s = float(GL[-1, 0]) - 0.5 / KY
    lo_w = g0lo - 0.5 / KX; lo_e = float(GO[0, -1]) + 0.5 / KX
    tiles = [(la, lo) for la in range(int(math.floor(la_s)), int(math.floor(la_n)) + 1)
             for lo in range(int(math.floor(lo_w)), int(math.floor(lo_e)) + 1)]
    zs = np.zeros(N); cnt = np.zeros(N); ss = np.zeros(N); s15 = np.zeros(N); s25 = np.zeros(N)
    missing = []

    def dl(t):
        la, lo = t
        n = "Copernicus_DSM_COG_30_%s%02d_00_%s%03d_00_DEM" % ("N" if la >= 0 else "S", abs(la), "E" if lo >= 0 else "W", abs(lo))
        try:
            return t, _get(COP_URL.format(n=n))
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):          # placă fără uscat (mare): nu există în arhivă
                return t, None
            raise

    with ThreadPoolExecutor(6) as ex:
        for (la, lo), data in ex.map(dl, tiles):
            if data is None:
                missing.append("%d,%d" % (la, lo)); continue
            t = tifffile.TiffFile(io.BytesIO(data))
            pg = t.pages[0]
            sc = pg.tags[33550].value; tp = pg.tags[33922].value
            a = pg.asarray().astype(np.float64)
            if abs(tp[3] - lo) > 1e-6 or abs(tp[4] - (la + 1)) > 1e-6 or abs(sc[0] - 1.0 / a.shape[1]) > 1e-9 \
                    or abs(sc[1] - 1.0 / a.shape[0]) > 1e-9:
                raise ValueError("placa %d,%d are altă geometrie decât cea așteptată" % (la, lo))
            nr, nc = a.shape
            lat = la + 1 - np.arange(nr) * sc[1]; lon = lo + np.arange(nc) * sc[0]
            r = np.rint((g0la - lat) * KY).astype(np.int64); c = np.rint((lon - g0lo) * KX).astype(np.int64)
            okr = (r >= 0) & (r < NY); okc = (c >= 0) & (c < NX)
            if not okr.any() or not okc.any():
                continue
            valid = np.isfinite(a) & (a > -1000)
            a0 = np.where(valid, a, 0.0)
            dy = sc[1] * 111132.0
            dx = sc[0] * 111320.0 * np.cos(np.radians(lat))[:, None]
            gy = np.gradient(a0, axis=0) / dy; gx = np.gradient(a0, axis=1) / dx
            slope = np.degrees(np.arctan(np.hypot(gx, gy)))
            idx = (r[okr][:, None] * NX + c[okc][None, :])
            m = valid[np.ix_(okr, okc)]
            ii = idx[m]
            zs += np.bincount(ii, weights=a[np.ix_(okr, okc)][m], minlength=N)
            cnt += np.bincount(ii, minlength=N)
            sl = slope[np.ix_(okr, okc)][m]
            ss += np.bincount(ii, weights=sl, minlength=N)
            s15 += np.bincount(ii, weights=(sl >= 15.0).astype(np.float64), minlength=N)
            s25 += np.bincount(ii, weights=(sl >= 25.0).astype(np.float64), minlength=N)
    with np.errstate(invalid="ignore", divide="ignore"):
        z = np.where(cnt > 0, zs / cnt, 0.0)
        smean = np.where(cnt > 0, ss / cnt, 0.0); f15 = np.where(cnt > 0, s15 / cnt, 0.0); f25 = np.where(cnt > 0, s25 / cnt, 0.0)
    log.info("relief: %d plăci Copernicus citite, %d fără uscat (%s)", len(tiles) - len(missing), len(missing), " ".join(missing))
    return z.reshape(NY, NX), (cnt > 0).reshape(NY, NX), smean.reshape(NY, NX), f15.reshape(NY, NX), f25.reshape(NY, NX)


def romania_mask():
    """celulele de 1 km din România (reuniunea județelor, INS: romania_contur.py), par / impar pe fiecare contur"""
    from romania_contur import INELE as rings
    la, lo = GL, GO
    inside = np.zeros((NY, NX), bool)
    for r in rings:
        x = np.array([q[0] for q in r]); y = np.array([q[1] for q in r]); c = np.zeros((NY, NX), bool)
        for i in range(len(r) - 1):
            x0, y0, x1, y1 = x[i], y[i], x[i + 1], y[i + 1]
            if y0 == y1:
                continue
            c ^= ((y0 > la) != (y1 > la)) & (lo < (x1 - x0) * (la - y0) / (y1 - y0) + x0)
        inside |= c
    return inside


def mollweide(lat, lon):
    """proiecția Mollweide pe sferă cu raza 6 378 137 m (ESRI:54009, grila GHSL)"""
    R = 6378137.0
    phi = np.radians(lat); lam = np.radians(lon)
    th = phi.copy()
    for _ in range(30):
        th = th - (2 * th + np.sin(2 * th) - np.pi * np.sin(phi)) / (2 + 2 * np.cos(2 * th))
    return R * 2 * math.sqrt(2) / math.pi * lam * np.cos(th), R * math.sqrt(2) * np.sin(th)


def smod_1km():
    """gradul de urbanizare GHS-SMOD (JRC, R2023A v2, anul 2020) în centrul fiecărei celule de 1 km"""
    import tifffile
    x, y = mollweide(GL, GO)
    out = np.full((NY, NX), -200, np.int16)
    for r, c in SMOD_TILES:
        try:
            data = _get(SMOD_URL % (r, c))
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                continue
            raise
        z = zipfile.ZipFile(io.BytesIO(data))
        nm = [n for n in z.namelist() if n.lower().endswith(".tif")]
        if not nm:
            continue
        t = tifffile.TiffFile(io.BytesIO(z.read(nm[0])))
        pg = t.pages[0]
        if 33550 in pg.tags and 33922 in pg.tags:
            sc = pg.tags[33550].value; tp = pg.tags[33922].value
            x0, y0, sx, sy = tp[3] - tp[0] * sc[0], tp[4] + tp[1] * sc[1], sc[0], sc[1]
        else:                                           # ModelTransformationTag: matrice 4×4, fără rotație
            m = pg.tags[34264].value
            x0, y0, sx, sy = m[3], m[7], m[0], -m[5]
        a = pg.asarray()
        col = np.floor((x - x0) / sx).astype(np.int64); row = np.floor((y0 - y) / sy).astype(np.int64)
        ok = (col >= 0) & (col < a.shape[1]) & (row >= 0) & (row < a.shape[0])
        out[ok] = a[row[ok], col[ok]]
    return out


def build_static():
    t0 = time.time()
    z, has, smean, f15, f25 = dem_1km()
    ro = romania_mask()
    if (ro & ~has).sum() > 0.001 * ro.sum():
        raise RuntimeError("relieful lipsește în %d celule din România" % int((ro & ~has).sum()))
    smod = smod_1km()
    nurb = int(((smod >= URBAN_MIN) & ro).sum())
    if nurb < 2000 or (smod[ro] == -200).mean() > 0.01:
        raise RuntimeError("gradul de urbanizare (GHS-SMOD) nu a putut fi citit corect (%d celule urbane)" % nurb)
    dy_m = 110570.0 / rg.KY                               # 1 km
    lats = GL[:, 0]
    dx_m = 111320.0 / rg.KX * np.cos(np.radians(lats))
    zf = dfl.priority_flood(z)
    rec = dfl.d8(zf, dy_m, dx_m)
    order = np.argsort(-zf.ravel(), kind="stable")
    cell_km2 = (dy_m * dx_m / 1e6)[:, None] * np.ones((1, NX))
    area = cell_km2.ravel().copy()
    z0 = z.ravel()
    ii, jj = np.divmod(np.arange(N), NX)
    Lk = np.zeros(N); ztop = z0.copy(); lvl = np.zeros(N, np.int32)
    edge = (ii == 0) | (ii == NY - 1) | (jj == 0) | (jj == NX - 1)
    for c in order:
        d = rec[c]
        if d < 0:
            continue
        step = math.hypot((ii[d] - ii[c]) * dy_m, (jj[d] - jj[c]) * dx_m[ii[c]]) / 1000.0
        if Lk[c] + step > Lk[d]:
            Lk[d] = Lk[c] + step; ztop[d] = ztop[c]
        area[d] += area[c]
        if lvl[c] + 1 > lvl[d]:
            lvl[d] = lvl[c] + 1
        if edge[c]:
            edge[d] = True
    J = np.maximum((ztop - z0) / np.maximum(Lk * 1000.0, 1.0), 1e-4)
    tc = 0.3 * (np.maximum(Lk, 0.2) / J ** 0.25) ** 0.76
    os.makedirs(DIR, exist_ok=True)
    np.savez_compressed(STATIC + ".tmp.npz", v=VERSION, shape=np.array([NY, NX]), pr0=rg.PR0, pc0=rg.PC0,
                        z=z.astype(np.float32), rec=rec.astype(np.int32), area=area.astype(np.float32),
                        Lk=Lk.astype(np.float32), J=J.astype(np.float32), tc=tc.astype(np.float32), edge=edge, lvl=lvl,
                        ro=ro, smod=smod, slope=smean.astype(np.float32), f15=f15.astype(np.float32),
                        f25=f25.astype(np.float32), src="Copernicus DEM GLO-90; GHS-SMOD R2023A v2 (2020)")
    os.replace(STATIC + ".tmp.npz", STATIC)
    log.info("date statice: relief, rețeaua de văi și orașele calculate (%d×%d celule de 1 km, %d urbane în România), %.0f s",
             NY, NX, nurb, time.time() - t0)


class HidroTara:
    def __init__(self):
        try:
            S = np.load(STATIC)
            ok = int(S["v"]) == VERSION and tuple(S["shape"]) == (NY, NX) and int(S["pr0"]) == rg.PR0 and int(S["pc0"]) == rg.PC0
        except Exception:
            ok = False
        if not ok:
            build_static()
            S = np.load(STATIC)
        self.src = str(S["src"])
        self.rec = S["rec"].astype(np.int64); self.area = S["area"].astype(np.float64); self.tc = S["tc"].astype(np.float64)
        self.edge = S["edge"]; self.ro = S["ro"].ravel(); self.smod = S["smod"].ravel()
        self.slope, self.f15, self.f25 = S["slope"].ravel(), S["f15"].ravel(), S["f25"].ravel()
        self.w = np.cos(np.radians(GL)).ravel()
        self.urb = (self.smod >= URBAN_MIN) & self.ro
        self.chan = (self.area >= A_MIN) & (self.area <= A_MAX) & ~self.edge
        self.dur = np.array([next((d for d in DURS if d >= t), DURS[-1]) for t in self.tc])
        lvl = S["lvl"].astype(np.int64)
        has = self.rec >= 0
        o = np.argsort(lvl, kind="stable"); o = o[has[o]]
        cut = np.nonzero(np.diff(lvl[o]))[0] + 1
        self.groups = [(g, self.rec[g]) for g in np.split(o, cut)]
        self.wacc = self.accumulate(self.w[:, None])[:, 0]
        self.zone = idf_ro.zone_at(GL, GO).ravel()
        pt = np.stack([np.stack([dfl.idf_depth(T, d, self.zone) for T in TS], axis=-1) for d in DURS], axis=1)
        nk = len(DURS) * len(TS)
        self.thr = (self.accumulate(pt.reshape(N, nk) * self.w[:, None]) / self.wacc[:, None]).reshape(
            N, len(DURS), len(TS)).astype(np.float32)
        del pt
        self.thr_pt = {d: np.stack([dfl.idf_depth(T, d, self.zone) for T in TS], axis=-1) for d in (1, 3)}

    def accumulate(self, x):
        y = np.array(x, dtype=np.float64, copy=True)
        for g, d in self.groups:
            np.add.at(y, d, y[g])
        return y


# ---------------- pericolul ----------------
def _t(s):
    return datetime.strptime(str(s), "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)


def read_flux():
    F = np.load(FLUX)
    if tuple(F["shape"]) != (NY, NX):
        raise RuntimeError("ploaia drumurilor pe țară e pe altă grilă")
    obs = [(_t(t), np.nan_to_num(F["obs"][k].astype(np.float64)).ravel()) for k, t in enumerate(F["obs_t"])]
    fc = [(_t(t), np.nan_to_num(F["fc"][k].astype(np.float64)).ravel()) for k, t in enumerate(F["fc_t"])]
    return _t(F["tf"]), obs, fc, str(F["src"])


def hazard_at(H, pts, pts_b, t):
    """pe celulele de 1 km: clasa (0 sub ploaia de 5 ani … 5 peste ploaia de 100 de ani), raportul față de ploaia de
       5 ani pe aceeași durată, ploaia pe bazin (văi) și ploaia în 1 h / 3 h (orașe)"""
    ratio = np.full(N, np.nan); dep = np.full(N, np.nan); cls = np.zeros(N, np.int8)
    for kd, d in enumerate(DURS):
        sel = H.chan & (H.dur == d)
        if not sel.any():
            continue
        bm = dfl.accum(pts_b, t, d)[sel]
        thr = H.thr[sel, kd, :]
        ratio[sel] = bm / thr[:, 0]; dep[sel] = bm
        cls[sel] = dfl.classify_thr(bm, thr)
    a1 = dfl.accum(pts, t, 1); a3 = dfl.accum(pts, t, 3)
    u = H.urb
    ucls = np.zeros(N, np.int8)
    ucls[u] = np.maximum(dfl.classify_thr(a1[u], H.thr_pt[1][u]), dfl.classify_thr(a3[u], H.thr_pt[3][u]))
    return cls, ratio, dep, ucls, a1, a3


def main():
    t_start = time.time()
    os.makedirs(OUT, exist_ok=True)
    now = datetime.now(timezone.utc)
    tf, obs, fc, src = read_flux()
    if not fc or (now - tf).total_seconds() > MAX_AGE_H * 3600:
        log.warning("ploaia prognozată lipsește sau e veche (%s); nu calculez", tf.strftime("%d.%m %H:%M"))
        return
    H = HidroTara()
    t_h = time.time()
    pts = dfl.cumulative(None, obs, fc)
    X = np.stack([p[1] for p in pts], axis=1)
    Cb = H.accumulate(X * H.w[:, None]) / H.wacc[:, None]
    pts_b = [(pts[k][0], Cb[:, k]) for k in range(len(pts))]
    del X
    show_v = H.chan & H.ro
    leads = []
    files = []
    for t, _ in fc:
        L = int(round((t - tf).total_seconds() / 60.0))
        if L % 60 == 0 and 0 <= L <= 720:
            leads.append((L, t))
    rez = []
    for L, t in leads:
        cls, ratio, dep, ucls, a1, a3 = hazard_at(H, pts, pts_b, t)

        def f(v, m):
            a = np.full(N, np.nan, np.float32); a[m] = v[m]; return a.reshape(NY, NX)
        fields = [("ff", f(cls.astype(np.float32), show_v), 1), ("ffr", f(np.minimum(np.round(ratio * 100.0), 9999), show_v), 1),
                  ("ffp", f(dep, show_v), 10), ("pl", f(ucls.astype(np.float32), H.urb), 1),
                  ("plp", f(a1, H.urb), 10), ("pl3", f(a3, H.urb), 10)]
        nm = "f_%03d.dat" % L
        open(os.path.join(OUT, nm + ".tmp"), "wb").write(rg.pack(fields, 0, 0, NY, NX))
        os.replace(os.path.join(OUT, nm + ".tmp"), os.path.join(OUT, nm))
        files.append({"L": L, "t": t.strftime("%Y-%m-%dT%H:%MZ"), "f": nm})
        top = np.flatnonzero(show_v & (cls >= 1))
        top = top[np.argsort(-ratio[top])][:20]
        rez.append({"L": L, "vai": np.bincount(cls[show_v], minlength=6).tolist(),
                    "orase": np.bincount(ucls[H.urb], minlength=6).tolist(),
                    "r_max": int(np.nanmax(np.r_[ratio[show_v], 0]) * 100),
                    "top": [[round(float(GL.ravel()[k]), 3), round(float(GO.ravel()[k]), 3), int(cls[k]), int(round(ratio[k] * 100)),
                             int(round(H.area[k])), int(H.dur[k]), round(float(dep[k]), 1), int(H.zone[k])] for k in top]})
    for nm in os.listdir(OUT):
        if nm.startswith("f_") and nm.endswith(".dat") and nm not in {x["f"] for x in files}:
            try:
                os.remove(os.path.join(OUT, nm))
            except OSError:
                pass
    # câmpurile care nu se schimbă: bazinul și durata (văi), zona IDF, orașele
    st = [("ffa", np.where(show_v, np.round(H.area), np.nan).reshape(NY, NX), 1),
          ("ffd", np.where(show_v, H.dur, np.nan).reshape(NY, NX), 1),
          ("zona", np.where(H.ro, H.zone, np.nan).reshape(NY, NX), 1),
          ("urb", np.where(H.urb, H.smod, np.nan).reshape(NY, NX), 1)]
    open(os.path.join(OUT, "static.dat.tmp"), "wb").write(rg.pack(st, 0, 0, NY, NX))
    os.replace(os.path.join(OUT, "static.dat.tmp"), os.path.join(OUT, "static.dat"))
    KX, KY = rg.KX, rg.KY
    north = float(GL[0, 0]) + 0.5 / KY; west = float(GO[0, 0]) - 0.5 / KX
    meta = {"updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "frame": tf.strftime("%Y-%m-%dT%H:%MZ"),
            "obs": [obs[0][0].strftime("%Y-%m-%dT%H:00Z"), obs[-1][0].strftime("%Y-%m-%dT%H:00Z")] if obs else None,
            "ploaie": src, "leads": files, "h": NY, "w": NX, "north": north, "west": west, "kx": KX, "ky": KY,
            "bounds": [west, north - NY / KY, west + NX / KX, north], "durate": DURS, "T": TS,
            "a_min": A_MIN, "a_max": A_MAX, "vai_n": int(show_v.sum()), "orase_n": int(H.urb.sum()),
            "relief": H.src, "rezumat": rez}
    with open(os.path.join(OUT, "index.js.tmp"), "w", encoding="utf-8") as fh:
        fh.write("window.INUNDT=" + json.dumps(meta, ensure_ascii=False) + ";\n")
    os.replace(os.path.join(OUT, "index.js.tmp"), os.path.join(OUT, "index.js"))
    log.info("inundații pe țară: %d termene, %d celule de vale, %d urbane; static %.0f s, pericol %.0f s; acum: văi %s, orașe %s",
             len(files), int(show_v.sum()), int(H.urb.sum()), t_h - t_start, time.time() - t_h,
             rez[0]["vai"] if rez else "-", rez[0]["orase"] if rez else "-")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(),
                                  logging.FileHandler(os.path.join(HERE, "inundatii_tara.log"), encoding="utf-8")])
    ok, msg = True, ""
    try:
        main()
    except Exception as e:
        log.exception("inundații pe țară: eroare (%s)", e)
        ok, msg = False, "%s: %s" % (type(e).__name__, e)
    # starea ultimei rulări (publicată lângă hartă, ca o eroare să se vadă și de pe pagină)
    try:
        os.makedirs(OUT, exist_ok=True)
        with open(os.path.join(OUT, "stare.js.tmp"), "w", encoding="utf-8") as fh:
            fh.write("window.INUNDT_STARE=" + json.dumps({"t": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                                                         "ok": ok, "msg": msg[:400]}, ensure_ascii=False) + ";\n")
        os.replace(os.path.join(OUT, "stare.js.tmp"), os.path.join(OUT, "stare.js"))
    except Exception:
        pass
    sys.exit(0 if ok else 1)
