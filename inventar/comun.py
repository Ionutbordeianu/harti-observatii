import datetime as dt, io, json, re, time, urllib.request as U, urllib.parse as P, urllib.error
UTC = dt.timezone.utc; ACUM = dt.datetime.now(UTC)
def S(*a): print("IV|", *a, flush=True)
def ia(u, t=60, data=None, h=None, n=2, cap=None):
    for k in range(n):
        t0 = time.time()
        try:
            with U.urlopen(U.Request(u, data=data, headers={"User-Agent": "harti-observatii (inventar, o singura rulare)", "Origin": "https://ionutbordeianu.github.io", **(h or {})}), timeout=t) as r: b = r.read(cap) if cap else r.read(); return r.status, {k_.lower(): v for k_, v in r.headers.items()}, b, time.time() - t0
        except Exception as e:
            c = getattr(e, "code", 0); b = (getattr(e, "read", lambda: b"")() or str(e).encode()) if c else str(e).encode()
            if c in (400, 401, 403, 404): break
            time.sleep(2)
    return c, {}, b, time.time() - t0
def leg(u, **k): s, h, b, d = ia(u, **k); return s, re.findall(r'href="([^"?][^"]*)"', b.decode("utf8", "replace")), b.decode("utf8", "replace")
def sigur(f):
    try: f()
    except Exception as e: import traceback; S("EROARE", f.__name__, repr(e)[:300], traceback.format_exc().splitlines()[-3][:200])
