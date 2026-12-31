"""Publică numai decupajul nordului României, separat de fluxul radar."""
import base64
import datetime as dt
import gzip
import tempfile
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import eccodes as ec
import numpy as np

ROOT = 'https://danepubliczne.imgw.pl/pl/datastore/'
API = 'https://api.github.com/repos/' + os.getenv('GITHUB_REPOSITORY', '')
HOURS = {'ALARO': list(range(0, 100, 3)), 'AROME': list(range(43))}
SERIES_ORDER = ('temperature_2m', 'wind_u_10m', 'wind_v_10m',
                'precipitation_accumulation', 'snowfall_accumulation')
ACCUMULATIONS = {
    'precipitation_accumulation': (62, 63),
    'snowfall_accumulation': (78, 79),
}
# AROME IMGW nu are componentele 62/63: totalul de precipitații e un singur câmp, codul 150 (tabel local), cumulat de la
# start. Verificat 19.12.2026 (rularea 18.12 12 UTC): corelația spațială cu precipitațiile ALARO IMGW, pe cele 4 653 de
# puncte comune, 0,81 la +24 h și 0,73 la +36 h, cu medii apropiate (0,23 / 0,29 mm și 0,68 / 1,33 mm)
SINGLE_ACCUMULATIONS = {
    'precipitation_accumulation': 150,
}


def quantize(a, valid):
    lo, hi = (float(a[valid].min()), float(a[valid].max())) if valid.any() else (0., 0.)
    q = np.full(a.shape, 65535, dtype='<u2')
    q[valid] = np.rint((a[valid]-lo)*65534/(hi-lo or 1))
    return q.tobytes(), lo, hi


def surface_series_key(code, level_type, level):
    fields = {
        (11, 'heightAboveGround', 2): 'temperature_2m',
        (33, 'heightAboveGround', 10): 'wind_u_10m',
        (34, 'heightAboveGround', 10): 'wind_v_10m',
    }
    return fields.get((code, level_type, level))


def accumulation_span(span):
    parts = str(span).split('-')
    return len(parts) == 2 and parts[0] == '0' and all(part.isdigit() for part in parts)


def combine_components(product, components):
    codes = ACCUMULATIONS[product]
    pair = components.get(product, {})
    single = SINGLE_ACCUMULATIONS.get(product)
    if single is not None and single in pair and not any(code in pair for code in codes):
        values, valid, unit, span, level_type, level = pair[single]
        return np.maximum(values, 0), valid, 'kg m**-2', span, level_type, level
    if any(code not in pair for code in codes):
        return None
    left, right = (pair[code] for code in codes)
    if left[2:] != right[2:]:
        raise ValueError(f'Componente GRIB incompatibile pentru {product}')
    values = np.maximum(left[0] + right[0], 0)
    valid = left[1] & right[1]
    return values, valid, left[2], left[3], left[4], left[5]


def source(path, data=None):
    for attempt in range(3):
        try:
            with urlopen(ROOT + path, data=data, timeout=90) as r:
                return r.read()
        except OSError:
            if attempt == 2:
                raise
            time.sleep(3)


def latest(model):
    path = 'Oper/ALADIN/' + model + '_pub'
    listing = source('getFilesList', urlencode(dict(productType='oper', path='/'+path)).encode())
    runs = {}
    for run, h in re.findall(r'fc(\d{8}_\d{2})\+(\d{3})gl', listing.decode()):
        runs.setdefault(run, set()).add(int(h))
    return max(r for r in runs if runs[r].issuperset(HOURS[model]))


def encode(raw, run, hour):
    if not raw.endswith(b'7777'):
        raise ValueError('GRIB incomplet')
    origin = dt.datetime.strptime(run, '%Y%m%d_%H')
    valid = origin + dt.timedelta(hours=hour)
    fields, planes, sampled, components = [], [], {}, {}
    grid = None
    with tempfile.TemporaryFile() as stream:
        stream.write(raw)
        stream.seek(0)
        while (g := ec.codes_grib_new_from_file(stream)):
            try:
                get = lambda key: ec.codes_get(g, key)
                for prefix, stamp in [('data', origin), ('validity', valid)]:
                    if (get(prefix+'Date'), get(prefix+'Time')) != (int(stamp.strftime('%Y%m%d')), stamp.hour*100):
                        raise ValueError('Termen GRIB incorect')
                if get('gridType') != 'regular_ll' or get('scanningMode') != 64:
                    raise ValueError('Grilă necunoscută')
                nx, ny = get('Ni'), get('Nj')
                def axis(name, n):
                    return np.linspace(*[get(name+'Of'+s+'GridPointInDegrees') for s in ('First','Last')], n)
                x, y = axis('longitude', nx), axis('latitude', ny)
                ix, iy = (x >= 19.9) & (x <= 30.1), (y >= 43.4) & (y <= 48.8)
                a = ec.codes_get_values(g).reshape(ny,nx)[np.ix_(iy,ix)]
                bounds = [x[ix][0],y[iy][0],x[ix][-1],y[iy][-1],a.shape[1],a.shape[0]]
                if grid and bounds != grid:
                    raise ValueError('Grile diferite')
                grid = bounds
                ok = np.isfinite(a)
                if get('bitmapPresent'):
                    ok &= a != get('missingValue')
                unit = get('units')
                if unit == 'K':
                    a, unit = a - 273.15, '°C'
                if unit == 'Pa':
                    a, unit = a / 100, 'hPa'
                code, level_type, level, span = (get('indicatorOfParameter'), get('typeOfLevel'),
                                                  get('level'), get('stepRange'))
                packed, lo, hi = quantize(a, ok)
                planes.append(packed)
                fields.append([code, level_type, level, unit, span, lo, hi])
                key = surface_series_key(code, level_type, level)
                if key:
                    sampled[key] = (a.copy(), ok.copy(), unit, span)
                for product, codes in ACCUMULATIONS.items():
                    if (code in codes or code == SINGLE_ACCUMULATIONS.get(product)) and accumulation_span(span):
                        components.setdefault(product, {})[code] = (
                            a.copy(), ok.copy(), unit, span, level_type, level)
            finally:
                ec.codes_release(g)
    if len(fields) < 36:
        raise ValueError('Prea puține câmpuri')

    for product in ACCUMULATIONS:
        combined = combine_components(product, components)
        if combined is None:
            continue
        a, valid, unit, span, level_type, level = combined
        packed, lo, hi = quantize(a, valid)
        fields.append([product, level_type, level, unit, span, lo, hi])
        planes.append(packed)
        sampled[product] = (a, valid, unit, span)

    header = json.dumps(dict(run=run,hour=hour,grid=grid,fields=fields)).encode()
    frame = gzip.compress(header+b'\n'+b''.join(planes), compresslevel=3, mtime=0)

    series_fields, series_planes = [], []
    if 'temperature_2m' not in sampled:
        raise ValueError('Temperatura la 2 m lipsește din seria meteogramei')
    for key in SERIES_ORDER:
        if key not in sampled:
            continue
        a, valid, unit, span = sampled[key]
        packed, lo, hi = quantize(a, valid)
        series_fields.append([key, unit, span, lo, hi])
        series_planes.append(packed)
    series_header = json.dumps(dict(run=run,hour=hour,grid=grid,fields=series_fields)).encode()
    series = gzip.compress(series_header+b'\n'+b''.join(series_planes), compresslevel=3, mtime=0)
    return frame, series


def github(path, body=None, method=None):
    req = Request(API+path, data=json.dumps(body).encode() if body else None, method=method,
                  headers={'Authorization':'Bearer '+os.environ['GH_TOKEN'], 'Content-Type':'application/json'})
    with urlopen(req, timeout=60) as response:
        return json.load(response)


def publish(model):
    run = latest(model)
    folder = 'imgw/'+model
    try:
        index = github('/contents/'+folder+'/index.json?ref=gh-pages')
        published = json.loads(base64.b64decode(index['content']))
        series_index = github('/contents/'+folder+'/series/index.json?ref=gh-pages')
        series_published = json.loads(base64.b64decode(series_index['content']))
        if published['run'] >= run and series_published['run'] >= run:
            print(model, run, 'deja disponibil')
            return
    except HTTPError as exc:
        if exc.code != 404:
            raise

    def blob(name, data):
        sha = github('/git/blobs', dict(encoding='base64', content=base64.b64encode(data).decode()))['sha']
        return dict(path=name, mode='100644', type='blob', sha=sha)

    def convert(hour):
        raw = source(f'getfiledown/Oper/ALADIN/{model}_pub/fc{run}+{hour:03d}gl')
        result, series = encode(raw, run, hour)
        print(model, run, hour, len(result), len(series), flush=True)
        return [blob(f'{hour}.bin', result), blob(f'series/{hour}.bin', series)]

    with ThreadPoolExecutor(max_workers=2) as pool:
        items = [item for result in pool.map(convert, HOURS[model]) for item in result]
    items.append(blob('index.json',json.dumps(dict(run=run,hours=HOURS[model])).encode()))
    items.append(blob('series/index.json',
                      json.dumps(dict(run=run,hours=HOURS[model])).encode()))
    tree = github('/git/trees', dict(tree=items))['sha']
    commit_pages([dict(path=folder, mode='040000', type='tree', sha=tree)], f'IMGW {model} {run}')


def commit_pages(entries, message):
    # numai ramura main publică (aceeași regulă ca publicare.verifica_sursa; aici fluxul descarcă doar imgw.py)
    if os.environ.get('GITHUB_ACTIONS') == 'true' and os.environ.get('GITHUB_REF') != 'refs/heads/main':
        raise RuntimeError('Publicare oprită: ramura %s nu este main' % os.environ.get('GITHUB_REF'))
    for attempt in range(5):
        old = github('/git/ref/heads/gh-pages')['object']['sha']
        base = github('/git/commits/'+old)['tree']['sha']
        root = github('/git/trees', dict(base_tree=base, tree=entries))['sha']
        commit = github('/git/commits',dict(tree=root,parents=[old],message=message))
        try:
            github('/git/refs/heads/gh-pages', dict(sha=commit['sha'],force=False), 'PATCH')
            return
        except HTTPError as exc:
            if exc.code not in (409,422) or attempt == 4:
                raise
            time.sleep(3)



# ======================================================================================================
# Grila comună IMGW pentru toată România (19.12.2026).
#
# Precipitațiile ALARO, AROME și ICON IMGW citite din hărțile-imagine IMGW (tilesources.imgw.pl, zoom 6), în punctele
# grilei comune de ~2,3 km. IMGW publică valori numerice (GRIB) doar pentru nordul țării; pentru restul există doar
# aceste hărți, pe clase de culoare. De aceea fiecare punct primește CLASA din legenda IMGW, nu o valoare:
#
#     0        fără precipitații (pixel gri sau alb, inclusiv cer senin)
#     1 … 9    ploaie       0,1–0,2 · 0,2–0,5 · 0,5–1 · 1–2 · 2–5 · 5–10 · 10–15 · 15–30 · > 30 mm/h
#     11 … 19  lapoviță     aceleași intervale
#     21 … 29  ninsoare     aceleași intervale (echivalent în apă)
#     255      fără date (pixel transparent = în afara domeniului modelului, culoare necunoscută sau hartă lipsă)
#
# Intervalele și culorile sunt cele din legenda IMGW folosită și de imgw.html. Valorile numerice exacte pentru nord
# rămân în imgw/<MODEL>/series/ (publicate de imgw.py).
#
# Fișierul publicat: imgw/grila/<model>.bin = gzip( antet JSON + '\n' + câte un plan uint8 ny×nx pe oră ),
# rândul 0 la sud (lat0), coloana 0 la vest (lon0).
# ======================================================================================================
A = 'https://tilesources-a.imgw.pl'
B = 'https://tilesources-b.imgw.pl'
MODELS = ('alaro4k0', 'arome2k0', 'icon2k5')
NAMES = {'alaro4k0': 'ALARO IMGW 4 km', 'arome2k0': 'AROME IMGW 2 km', 'icon2k5': 'ICON IMGW 2,5 km'}
# grila comună a paginilor ALADIN, ICON și ECMWF (meta.js: lon0 19, lat0 42,5, dlon 0,03, dlat 0,021, 367 × 334),
# ~2,3 km: IMGW se compară punct cu punct cu celelalte modele. Pixelul hărților IMGW la zoom 6 are ~1,7 km la
# latitudinea României, deci citirea la 2,3 km păstrează detaliul AROME (2 km) și ICON (2,5 km) IMGW.
LAT0, LON0, DLAT, DLON, NY, NX = 42.5, 19.0, 0.021, 0.03, 334, 367
CLASSES = [[0.1, 0.2], [0.2, 0.5], [0.5, 1], [1, 2], [2, 5], [5, 10], [10, 15], [15, 30], [30, None]]
# culorile legendei precip-0-sfc, de la clasa 1 la 9 (aceleași ca în imgw.html și imgw_shadow.py)
RAIN = ['e4f8dc', 'b2eca5', '80e06e', '4ed437', '31bf1a', '29a116', '228312', 'a60007', '7c000c']
SLEET = ['ffefff', 'ffd6f9', 'f9b0ec', 'e87dd4', 'd74bbd', 'b00793', '970984', 'b60005', '990008']
SNOW = ['dff3ff', 'bedfff', '9dcbff', '7cb7ff', '5c9ded', '3d7dcb', 'fe801b', 'fb4a00', 'f62500']
GRAY = (120, 133, 147, 161, 174, 189, 200, 214, 227, 242, 255)
ZOOM = 6


def color_codes():
    codes = {(0xff, 0xff, 0xff, 255): 0}
    for base, colors in ((1, RAIN), (11, SLEET), (21, SNOW)):
        for i, c in enumerate(colors):
            codes[(int(c[:2], 16), int(c[2:4], 16), int(c[4:], 16), 255)] = base + i
    for g in GRAY:
        codes[(g, g, g, 180 if g == 120 else 167 if g == 133 else 154)] = 0
    return codes


CODES = color_codes()


def _pil():
    try:
        from PIL import Image
    except ImportError:              # GitHub Actions instalează doar numpy și eccodes pentru imgw.py
        import subprocess, sys
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'pillow==11.3.0'], check=True)
        from PIL import Image
    return Image


def png_rgba(data):
    """PNG -> tablou (h, w, 4) uint8 (Pillow; paleta și transparența din tRNS sunt convertite exact)."""
    from io import BytesIO
    Image = _pil()
    with Image.open(BytesIO(data)) as im:
        if im.format != 'PNG':
            raise ValueError('nu e PNG')
        return np.asarray(im.convert('RGBA'))


def classify(rgba):
    """rgba: (n,4) uint8 -> coduri (vezi antetul fișierului); orice culoare din afara legendei -> 255."""
    rgba = np.asarray(rgba, np.uint32)
    packed = (rgba[:, 0] << 24) | (rgba[:, 1] << 16) | (rgba[:, 2] << 8) | rgba[:, 3]
    values, inverse = np.unique(packed, return_inverse=True)
    lut = np.array([CODES.get((int(v) >> 24, (int(v) >> 16) & 255, (int(v) >> 8) & 255, int(v) & 255), 255)
                    for v in values], np.uint8)
    return lut[inverse.ravel()] if len(values) else np.full(0, 255, np.uint8)


def grid_points():
    lat = LAT0 + DLAT * np.arange(NY)
    lon = LON0 + DLON * np.arange(NX)
    return np.meshgrid(lat, lon, indexing='ij')


def pixel_index(lat, lon, zoom=ZOOM):
    n = 256 * 2 ** zoom
    x = np.floor((lon + 180) / 360 * n).astype(np.int64)
    y = np.floor((1 - np.arcsinh(np.tan(np.radians(lat))) / np.pi) / 2 * n).astype(np.int64)
    return y, x


def fetch(url, limit=600000):
    last = None
    for attempt in range(3):
        try:
            with urlopen(url, timeout=30) as r:
                data = r.read(limit + 1)
            if len(data) > limit:
                raise ValueError('răspuns prea mare')
            return data
        except HTTPError as exc:
            if exc.code == 404:       # dală inexistentă = în afara domeniului modelului: fără reîncercări
                raise
            last = exc
            time.sleep(2 * (attempt + 1))
        except Exception as exc:   # rețea sau server; reîncercăm de 3 ori
            last = exc
            time.sleep(2 * (attempt + 1))
    raise last


def catalog():
    xml = fetch(A + '/vector/tms.xml', 20_000_000).decode('utf-8', 'replace')
    found = {m: {} for m in MODELS}
    for name in re.findall(r'title="([^"]+)"', xml):
        m = re.match(r'^(\w+)-precip-0-sfc-(\d{8}T\d{2})0000Z$', name)
        if m and m.group(1) in found:
            found[m.group(1)][dt.datetime.strptime(m.group(2), '%Y%m%dT%H')] = name
    return found


def run_of(tag):
    """(rularea, versiunea fișierului stratului): IMGW poate rescrie un strat fără să schimbe rularea; versiunea e
       gs-file-system-time (ora fișierului). last-modified NU se folosește: IMGW îl schimbă la ~10 minute și fără
       redesenare (verificat 19.12.2026: 15:34, 15:54, 16:04 pentru același fișier din 11:31)"""
    meta = json.loads(fetch(B + '/' + tag + '/metadata.json', 65536))
    if meta.get('name') != tag:
        raise ValueError('metadate pentru alt strat')
    return dt.datetime.strptime(meta['metadata-when'], '%Y-%m-%d %H:%M:%S'), str(meta.get('gs-file-system-time', ''))


def sample_hour(tag, py, px, pool):
    """Codurile clasei în fiecare punct al grilei pentru un strat (o oră a unui model)."""
    codes = np.full(py.shape, 255, np.uint8)
    keys = (py // 256) * 100000 + px // 256
    def one(key):
        ty, tx = int(key // 100000), int(key % 100000)
        sel = keys == key
        try:
            png = fetch(f'{A}/tileserver.php?/index.json?/{tag}/{ZOOM}/{ty}/{tx}.png')
            rgba = png_rgba(png)
            if rgba.shape[:2] != (256, 256):
                raise ValueError('dimensiune')
            return sel, classify(rgba[py[sel] % 256, px[sel] % 256])
        except HTTPError as exc:
            if exc.code != 404:
                print('IMGW grila: dală lipsă', tag, ty, tx, exc, flush=True)
            return sel, None
        except Exception as exc:
            print('IMGW grila: dală lipsă', tag, ty, tx, exc, flush=True)
            return sel, None
    for sel, c in pool.map(one, np.unique(keys)):
        if c is not None:
            codes[sel] = c
    return codes


def build(model, layers, now, pool):
    lat, lon = grid_points()
    py, px = pixel_index(lat.ravel(), lon.ravel())

    def one_hour(valid):
        tag = layers[valid]
        for attempt in range(2):
            try:
                run, version = run_of(tag)
            except Exception as exc:
                print('IMGW grila: fără metadate', tag, exc, flush=True)
                return None
            if run > valid:
                return None
            with ThreadPoolExecutor(9) as tiles:
                codes = sample_hour(tag, py, px, tiles)
            if not (codes != 255).any():
                return None
            try:
                same = run_of(tag) == (run, version)
            except Exception:
                same = False
            if same:
                return (dict(valid=valid.strftime('%Y%m%d%H'), run=run.strftime('%Y%m%d%H'), version=version),
                        codes.astype(np.uint8).tobytes())
            # stratul a fost redesenat în timpul citirii: dalele pot fi din versiuni diferite, se citește din nou
            print('IMGW grila: strat redesenat în timpul citirii, recitesc', tag, flush=True)
        return None

    wanted = [v for v in sorted(layers) if v >= now - dt.timedelta(hours=3)]
    hours, planes = [], []
    for res in pool.map(one_hour, wanted):
        if res:
            hours.append(res[0])
            planes.append(res[1])
    header = dict(model=model, name=NAMES[model], grid=[LAT0, LON0, DLAT, DLON, NY, NX], classes=CLASSES,
                  codes='0 fără precipitații; 1-9 ploaie, 11-19 lapoviță, 21-29 ninsoare (clasa k = classes[k-1], mm/h); '
                        '255 fără date', created=now.strftime('%Y-%m-%dT%H:%MZ'), hours=hours)
    return gzip.compress(json.dumps(header).encode() + b'\n' + b''.join(planes), 6, mtime=0), header


def build_all(now=None):
    now = now or dt.datetime.now(dt.timezone.utc).replace(tzinfo=None, minute=0, second=0, microsecond=0)
    _pil()                               # instalarea Pillow (dacă lipsește) o singură dată, înainte de fire
    found = catalog()
    out = {}
    with ThreadPoolExecutor(6) as pool:
        for model in MODELS:
            if not found[model]:
                print('IMGW grila:', model, 'nu apare în catalog', flush=True)
                continue
            data, header = build(model, found[model], now, pool)
            print('IMGW grila:', model, len(header['hours']), 'ore,', len(data), 'octeți', flush=True)
            if header['hours']:
                out[model] = (data, header)
    return out


def read(data):
    """Pentru teste și pentru alte scripturi: (antet, coduri[ore, ny, nx])."""
    raw = gzip.decompress(data)
    k = raw.index(b'\n')
    header = json.loads(raw[:k])
    ny, nx = header['grid'][4], header['grid'][5]
    planes = np.frombuffer(raw[k+1:], np.uint8).reshape(len(header['hours']), ny, nx)
    return header, planes


def interval(code):
    """(fază, minim, maxim) în mm/h pentru un cod; maxim None = deschis (> 30); None pentru 255."""
    code = int(code)
    if code == 255:
        return None
    if code == 0:
        return ('uscat', 0.0, 0.0)
    phase = 'ploaie' if code < 10 else 'lapoviță' if code < 20 else 'ninsoare'
    lo, hi = CLASSES[code % 10 - 1]
    return (phase, lo, hi)


def publish_grid():
    """Publică imgw/grila/<model>.bin și imgw/grila/index.json (fiecare rulare, independent de GRIB)."""
    built = build_all()
    if not built:
        print('IMGW grila: nimic de publicat', flush=True)
        return
    items = []
    for model, (data, header) in built.items():
        sha = github('/git/blobs', dict(encoding='base64', content=base64.b64encode(data).decode()))['sha']
        items.append(dict(path=model + '.bin', mode='100644', type='blob', sha=sha))
    index = {m: dict(name=h['name'], created=h['created'], first=h['hours'][0]['valid'], last=h['hours'][-1]['valid'],
                     runs=sorted({x['run'] for x in h['hours']}), hours=len(h['hours'])) for m, (_, h) in built.items()}
    items.append(dict(path='index.json', mode='100644', type='blob',
                      sha=github('/git/blobs', dict(encoding='utf-8', content=json.dumps(index)))['sha']))
    tree = github('/git/trees', dict(tree=items))['sha']
    commit_pages([dict(path='imgw/grila', mode='040000', type='tree', sha=tree)], 'IMGW grila comună')

if __name__ == '__main__':
    if os.environ.get('MODEL') == 'page':
        from pathlib import Path
        html = Path('imgw.html').read_text(encoding='utf-8')
        commit_pages([dict(path='imgw.html',mode='100644',type='blob',content=html)], 'Pagina IMGW')
    elif os.environ['MODEL'] == 'ALARO':
        # grila comună (toată țara, din hărțile-imagine) se publică la fiecare rulare, chiar dacă GRIB-ul nu e nou
        try:
            publish('ALARO')
        finally:
            publish_grid()
    else:
        publish(os.environ['MODEL'])
