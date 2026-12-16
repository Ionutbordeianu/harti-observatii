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
    fields, planes = [], []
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
                lo, hi = (float(a[ok].min()), float(a[ok].max())) if ok.any() else (0.,0.)
                q = np.full(a.shape, 65535, dtype='<u2')
                q[ok] = np.rint((a[ok]-lo)*65534/(hi-lo or 1))
                planes.append(q.tobytes())
                fields.append([get('indicatorOfParameter'),get('typeOfLevel'),get('level'),unit,
                               get('stepRange'),lo,hi])
            finally:
                ec.codes_release(g)
    if len(fields) < 36:
        raise ValueError('Prea puține câmpuri')
    header = json.dumps(dict(run=run,hour=hour,grid=grid,fields=fields)).encode()
    return gzip.compress(header+b'\n'+b''.join(planes), compresslevel=3, mtime=0)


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
        if json.loads(base64.b64decode(index['content']))['run'] >= run:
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
        result = encode(raw, run, hour)
        print(model, run, hour, len(result), flush=True)
        return blob(f'{hour}.bin', result)

    with ThreadPoolExecutor(max_workers=2) as pool:
        items = list(pool.map(convert, HOURS[model]))
    items.append(blob('index.json',json.dumps(dict(run=run,hours=HOURS[model])).encode()))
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
