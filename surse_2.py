"""Doar citește: poligoanele nowcasting ANM, RDT/CTH/LI ca valori, EUMETNET pe stație, câmpurile ALARO vechi și noi, vijelii în arhivă."""
import collections, glob, json, os, re, sys, time, urllib.parse, urllib.request, urllib.error, tempfile
from datetime import datetime, timedelta, timezone
U = timezone.utc; acum = datetime.now(U)
def ia(u, t=90):
    r = urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "harti-observatii (github.com/Ionutbordeianu/harti-observatii)"}), timeout=t); return r.read(), r.headers
def P(*a): print("S2|", *a, flush=True)
def sec(n, f):
    P("=====", n)
    try: f()
    except Exception as e: P("EROARE", n, type(e).__name__, str(e)[:300])
def anm():
    for u in ("avertizari-nowcasting-xml-gis.php", "avertizari-nowcasting-xml.php", "avertizari-xml.php", "robots.txt"):
        try: b, h = ia("https://www.meteoromania.ro/" + u); s = b.decode("utf-8", "replace"); P(u, len(b), h.get("Content-Type"), "etichete/atribute", collections.Counter(re.findall(r"\b(\w+)=\"", s)).most_common(16), "elemente", collections.Counter(re.findall(r"<(\w+)", s)).most_common(8)); P("   început:", re.sub(r"\s+", " ", s[:1100])); m = re.search(r'(coord\w*|polig\w*|geom\w*)="([^"]{0,400})', s, re.I); m and P("   geometrie:", m[1], m[2][:400], "număr", len(re.findall(re.escape(m[1]) + '="', s)))
        except Exception as e: P(u, "→", e)
def eum():
    G = "https://view.eumetsat.int/geoserver/"
    try: s = ia(G + "wfs?service=WFS&version=2.0.0&request=GetCapabilities")[0].decode("utf-8", "replace"); P("WFS, tipuri:", re.findall(r"<FeatureType[^>]*>\s*<Name>([^<]+)", s)[:60])
    except Exception as e: P("WFS →", e)
    try: s = ia(G + "wcs?service=WCS&version=2.0.1&request=GetCapabilities")[0].decode("utf-8", "replace"); L = re.findall(r"<wcs:CoverageId>([^<]+)", s); P("WCS, acoperiri:", len(L), [x for x in L if re.search("mtg|cth|li_|h40|h60|rdt|ir1", x)][:60])
    except Exception as e: P("WCS →", e)
    for tip in ("msg_fes:rdt",):
        try: b, h = ia(G + "wfs?service=WFS&version=2.0.0&request=GetFeature&typeNames=%s&count=3&outputFormat=application/json" % tip); P(tip, h.get("Content-Type"), b[:1200].decode("utf-8", "replace"))
        except Exception as e: P(tip, "WFS →", e)
    for l in ("msg_fes:cth", "mtg_fd:ir105_hrfi", "mtg_fd:li_afa", "mtg_fd:h40b", "msg_fes:h60b", "msg_fes:rdt", "msg_fes:gii_kindex"):
        try: b, h = ia(G + "wms?service=WMS&version=1.1.1&request=GetFeatureInfo&layers=%s&query_layers=%s&srs=EPSG:4326&bbox=20,43,30,49&width=500&height=300&x=350&y=170&info_format=application/json" % (l, l)); j = json.loads(b); P("valoare în punct (27E 45,6N)", l, [f["properties"] for f in j["features"]][:2])
        except Exception as e: P("valoare", l, "→", str(e)[:100])
def eumetnet():
    for B in ("https://api.meteogate.eu/eu-eumetnet-surface-observations/collections/observations", "https://observations.meteogate.eu/collections/observations"):
        for id_ in ("0-20000-0-15310", "0-20000-0-10381", "0-20000-0-06260", "0-20000-0-12843", "0-20000-0-11035"):
            try:
                b = ia(B + "/locations/%s?datetime=%s/%s" % (id_, (acum - timedelta(hours=23)).strftime("%Y-%m-%dT%H:%M:%SZ"), acum.strftime("%Y-%m-%dT%H:%M:%SZ")))[0]; j = json.loads(b); C = j.get("coverages", [j]); r = {}
                for c in C:
                    t = c["domain"]["axes"]["t"]["values"]
                    for k in c.get("ranges", {}): r[k] = (len(t), t[-1])
                P(B[8:32], id_, len(r), r)
            except Exception as e: P(B[8:32], id_, "→", str(e)[:120])
def alaro():
    import eccodes as ec
    B = "https://opendata.geo.meteoromania.ro/nwp/alaro4/"; h = ia(B)[0].decode("latin-1"); F = {}
    for run in ("2026120900", "2026122300"):
        n = "alaro4_grib_%s_06" % run; n in h or P("lipsă", n); b = ia(B + n)[0]; S = collections.defaultdict(set); i = 0; k = 0
        while (i := b.find(b"GRIB", i)) >= 0:
            ed = b[i + 7]; L = int.from_bytes(b[i + 8:i + 16], "big") if ed == 2 else int.from_bytes(b[i + 4:i + 7], "big")
            if L < 50 or b[i + L - 4:i + L] != b"7777": i += 4; continue
            g = ec.codes_new_from_message(b[i:i + L]); q = lambda x: ec.codes_get(g, x, str); S[q("shortName") if q("shortName") != "unknown" else "p%s.%s" % (q("indicatorOfParameter") if ed == 1 else q("parameterCategory") + "-" + q("parameterNumber"), q("indicatorOfTypeOfLevel") if ed == 1 else q("typeOfFirstFixedSurface"))].add((q("typeOfLevel"), int(ec.codes_get(g, "level")))); ec.codes_release(g); i += L; k += 1
        F[run] = {(a, l) for a, s in S.items() for l in s}; P(run, "octeți", len(b), "mesaje", k, {a: "%s %s" % (sorted({x[0] for x in s}), sorted(x[1] for x in s)) for a, s in S.items()})
    a, b = F["2026120900"], F["2026122300"]; P("numai în rularea veche:", len(a - b), "; numai în cea nouă:", len(b - a)); d = collections.defaultdict(list); [d[x].append(l[1]) for x, l in sorted(a - b)]; P(dict(d))
def vijelii():
    import csv, gzip; P("fișiere obs în main", [x for x in glob.glob("_main/**/*", recursive=True) if re.search(r"obs|arhiva", x) and os.path.isfile(x)][:20])
sec("ANM nowcasting GIS", anm); sec("EUMETView ca valori", eum); sec("EUMETNET pe stație", eumetnet); sec("ALARO câmpuri", alaro)
