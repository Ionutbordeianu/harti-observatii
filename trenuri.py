"""Efectul de tren (train effect): celule convective noi care se formează mereu în același loc și trec una după alta peste
aceeași zonă — ploi foarte mari, viituri rapide.

Metoda (EUMeTrain, Cumulonimbus & MCS, „Special Investigation: The Train Effect Or Train Mechanism”):
  - radar: celulele ≥ 40 dBZ ale analizorului (radar/celule.js). O celulă e „nouă” la prima apariție (istoric cu o singură
    poziție). Zonă de tren: cel puțin TR_N celule noi la cel mult TR_R km una de alta în ultimele TR_WIN minute, apărute
    succesiv (între prima și ultima naștere cel puțin TR_SPAN minute; celulele apărute toate deodată nu sunt tren).
  - modele: vectorii Corfidi (Corfidi et al. 1996, Wea. Forecasting 11, 41–46; Corfidi 2003, Wea. Forecasting 18, 997–1017):
        V_mediu = media vântului la 850, 700, 500 și 300 hPa (stratul norului, 850–300 hPa)
        V_jos   = vântul la 850 hPa (jetul de nivel jos; propagarea P = −V_jos)
        V_amonte (back-building) = V_mediu − V_jos      V_aval (downwind) = V_mediu + V_amonte
    Sistem cvasi-staționar (efect de tren posibil) când |V_amonte| < TR_VSTAT m/s.
  - cumulul de precipitații pe 3 ore din radar (cel mai mare din zonă), ca măsură a efectului.
Vântul vine din Open-Meteo (ICON / modelul cel mai bun pe zonă), pe o grilă de 1° peste România, păstrat o oră.
Ieșire: radar/trenuri.js (window.TRENURI). Stare: radar_cache/trenuri_stare.json (nașterile din ultimele 2 ore)."""
import os, json, math, logging, urllib.request
from datetime import datetime, timedelta, timezone

log = logging.getLogger("trenuri")

TR_WIN = 120           # min: fereastra în care se numără celulele noi
TR_R = 10.0            # km: celulele noi din aceeași zonă
TR_N = 3               # câte celule noi fac un „tren”
TR_SPAN = 20           # min: între prima și ultima naștere (succesiune, nu apariție simultană)
TR_VSTAT = 5.0         # m/s: |V_amonte| sub acest prag = sistem cvasi-staționar (~10 kt, pragul folosit operativ)
LEV = (850, 700, 500, 300)
GRID_D = 1.0                                         # grilă de 1° (66 de puncte): sub limitele API-ului gratuit Open-Meteo
GRID_LAT = [43.5 + GRID_D * i for i in range(6)]     # 43,5 … 48,5
GRID_LON = [20.0 + GRID_D * j for j in range(11)]    # 20 … 30


def _km(la1, lo1, la2, lo2):
    return math.hypot((lo2 - lo1) * 111.32 * math.cos(math.radians((la1 + la2) / 2)), (la2 - la1) * 111.32)


def _uv(spd, d_from):
    r = math.radians(d_from)
    return -spd * math.sin(r), -spd * math.cos(r)


def _dir_to(u, v):
    return (math.degrees(math.atan2(u, v)) + 360) % 360


def winds(t, cache, fetch=None):
    """vântul la 850/700/500/300 hPa pe grila de 1°, ora lui t: {"hour", "u": [[[nivel]...]], "v": ...}; cache 1 oră"""
    hour = t.strftime("%Y-%m-%dT%H:00")
    p = os.path.join(cache, "trenuri_vant.json")
    try:
        j = json.load(open(p, encoding="utf-8"))
        if j.get("hour") == hour:
            return j
    except Exception:
        pass
    pts = [(a, b) for a in GRID_LAT for b in GRID_LON]
    hv = ",".join("wind_speed_%dhPa,wind_direction_%dhPa" % (L, L) for L in LEV)
    U = [[None] * len(GRID_LON) for _ in GRID_LAT]; V = [[None] * len(GRID_LON) for _ in GRID_LAT]
    for k in range(0, len(pts), 60):
        ch = pts[k:k + 60]
        url = ("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s&hourly=%s&wind_speed_unit=ms"
               "&forecast_days=1&timezone=GMT" % (",".join("%.2f" % a for a, _ in ch), ",".join("%.2f" % b for _, b in ch), hv))
        if fetch is not None:
            data = fetch(url)
        else:
            req = urllib.request.Request(url, headers={"User-Agent": "HartiMeteo/2.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read().decode())
        if isinstance(data, dict):
            data = [data]
        for (la, lo), d in zip(ch, data):
            h = d["hourly"]
            if hour not in h["time"]:
                continue
            i = h["time"].index(hour)
            uu, vv = [], []
            for L in LEV:
                s, dd = h["wind_speed_%dhPa" % L][i], h["wind_direction_%dhPa" % L][i]
                if s is None or dd is None:
                    uu = None; break
                a_, b_ = _uv(float(s), float(dd)); uu.append(a_); vv.append(b_)
            if uu is None:
                continue
            ia, jb = GRID_LAT.index(la), GRID_LON.index(lo)
            U[ia][jb] = uu; V[ia][jb] = vv
    out = {"hour": hour, "u": U, "v": V}
    try:
        with open(p + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(out, fh)
        os.replace(p + ".tmp", p)
    except OSError:
        pass
    return out


def corfidi_at(W, la, lo):
    """vectorii Corfidi în punctul (la, lo), interpolare biliniară pe grila de 1°; None în afara grilei sau fără date"""
    fi = (la - GRID_LAT[0]) / GRID_D; fj = (lo - GRID_LON[0]) / GRID_D
    i0, j0 = int(math.floor(fi)), int(math.floor(fj))
    if i0 < 0 or j0 < 0 or i0 + 1 >= len(GRID_LAT) or j0 + 1 >= len(GRID_LON):
        return None
    a, b = fi - i0, fj - j0
    acc = [[0.0] * len(LEV), [0.0] * len(LEV)]; ws = 0.0
    for di, dj, w in ((0, 0, (1 - a) * (1 - b)), (0, 1, (1 - a) * b), (1, 0, a * (1 - b)), (1, 1, a * b)):
        uu, vv = W["u"][i0 + di][j0 + dj], W["v"][i0 + di][j0 + dj]
        if uu is None or w <= 0:
            continue
        for k in range(len(LEV)):
            acc[0][k] += w * uu[k]; acc[1][k] += w * vv[k]
        ws += w
    if ws < 0.5:
        return None
    u = [x / ws for x in acc[0]]; v = [x / ws for x in acc[1]]
    um, vm = sum(u) / len(LEV), sum(v) / len(LEV)          # media 850–300 hPa
    ul, vl = u[0], v[0]                                    # 850 hPa
    ub, vb = um - ul, vm - vl                              # amonte (back-building)
    ud, vd = um + ub, vm + vb                              # aval
    f = lambda x, y: {"ms": round(math.hypot(x, y), 1), "spre": round(_dir_to(x, y))}
    return {"mediu": f(um, vm), "jos850": f(ul, vl), "amonte": f(ub, vb), "aval": f(ud, vd),
            "stationar": math.hypot(ub, vb) < TR_VSTAT}


def zones(births, t):
    """zonele de tren din nașterile [t_iso, lat, lon, zmax, id] din fereastră"""
    lim = t - timedelta(minutes=TR_WIN)
    B = [b for b in births if datetime.fromisoformat(b[0].replace("Z", "+00:00")) >= lim]
    used = set(); out = []
    while True:
        best = None
        for i, b in enumerate(B):
            if i in used:
                continue
            grp = [k for k, c in enumerate(B) if k not in used and _km(b[1], b[2], c[1], c[2]) <= TR_R]
            if best is None or len(grp) > len(best):
                best = grp
        if not best or len(best) < TR_N:
            break
        g = [B[k] for k in best]
        tt = sorted(datetime.fromisoformat(x[0].replace("Z", "+00:00")) for x in g)
        used.update(best)
        if (tt[-1] - tt[0]).total_seconds() / 60.0 < TR_SPAN or len({x[4] for x in g}) < TR_N:
            continue
        la = sum(x[1] for x in g) / len(g); lo = sum(x[2] for x in g) / len(g)
        out.append({"lat": round(la, 4), "lon": round(lo, 4), "n": len(g), "zmax": max(x[3] for x in g),
                    "prima": tt[0].strftime("%Y-%m-%dT%H:%MZ"), "ultima": tt[-1].strftime("%Y-%m-%dT%H:%MZ"),
                    "celule": sorted({int(x[4]) for x in g}), "nasteri": [[x[0], x[1], x[2]] for x in g]})
    return out


def run(t, out_dir, cache, a3_at=None, fetch=None):
    """după urmărirea celulelor: citește radar/celule.js, actualizează nașterile, scrie radar/trenuri.js; întoarce
       numărul de zone de tren"""
    tk = t.strftime("%Y-%m-%dT%H:%MZ")
    txt = open(os.path.join(out_dir, "celule.js"), encoding="utf-8").read()
    C = json.loads(txt[txt.index("=") + 1:].rstrip().rstrip(";"))
    sp = os.path.join(cache, "trenuri_stare.json")
    try:
        S = json.load(open(sp, encoding="utf-8"))
    except Exception:
        S = {"births": []}
    lim = t - timedelta(minutes=TR_WIN)
    births = [b for b in S.get("births", []) if datetime.fromisoformat(b[0].replace("Z", "+00:00")) >= lim]
    seen = {(b[0], b[4]) for b in births}
    for c in C.get("cells", []):
        if len(c.get("hist", [])) == 1 and (tk, c["id"]) not in seen:     # prima apariție a celulei
            births.append([tk, c["lat"], c["lon"], c["zmax"], c["id"]])
    Z = zones(births, t)
    W = None
    if Z or C.get("cells"):
        try:
            W = winds(t, cache, fetch)
        except Exception as e:
            log.warning("efect de tren: vântul la nivelurile de presiune nu poate fi citit (%s)", e)
    for z in Z:
        z["corfidi"] = corfidi_at(W, z["lat"], z["lon"]) if W else None
        z["a3"] = None
        if a3_at is not None:
            try:
                v = a3_at(z["lat"], z["lon"], TR_R)
                z["a3"] = round(float(v), 1) if v is not None and math.isfinite(v) else None
            except Exception:
                pass
        z["nivel"] = "ridicat" if (z["corfidi"] and z["corfidi"]["stationar"]) else "observat"
    # câmpul Corfidi lângă celulele de acum (unde sistemul ar sta pe loc), pentru pagina radar
    cel = []
    if W:
        for c in C.get("cells", []):
            k = corfidi_at(W, c["lat"], c["lon"])
            if k:
                cel.append({"id": c["id"], "lat": c["lat"], "lon": c["lon"], "amonte": k["amonte"], "stationar": k["stationar"]})
    out = {"t": tk, "vant": W["hour"] if W else None, "praguri": {"win_min": TR_WIN, "r_km": TR_R, "n": TR_N, "span_min": TR_SPAN,
           "vstat_ms": TR_VSTAT}, "zone": Z, "celule": cel}
    with open(os.path.join(out_dir, "trenuri.js.tmp"), "w", encoding="utf-8") as fh:
        fh.write("window.TRENURI=" + json.dumps(out, ensure_ascii=False) + ";\n")
    os.replace(os.path.join(out_dir, "trenuri.js.tmp"), os.path.join(out_dir, "trenuri.js"))
    with open(sp + ".tmp", "w", encoding="utf-8") as fh:
        json.dump({"births": births}, fh)
    os.replace(sp + ".tmp", sp)
    return len(Z)
