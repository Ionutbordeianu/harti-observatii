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


if __name__ == '__main__':
    if os.environ.get('MODEL') == 'page':
        from pathlib import Path
        html = Path('imgw.html').read_text(encoding='utf-8')
        commit_pages([dict(path='imgw.html',mode='100644',type='blob',content=html)], 'Pagina IMGW')
    else:
        publish(os.environ['MODEL'])
