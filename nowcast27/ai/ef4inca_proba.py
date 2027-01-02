"""EF4INCA (Küçük et al., 2024; GeoSphere Austria; codul GPL-3.0, ponderile și datele CC BY-NC 4.0): reproducerea exemplului autorilor pe procesor. python ef4inca_proba.py DOSAR_COD [CÂTE]. Nimic românesc aici."""
import glob, hashlib, inspect, json, os, resource, sys, tarfile, time, urllib.request as U, zipfile
import numpy as np
S = lambda *a: print("AI|", *a, flush=True); ram = lambda: "%.1f GB" % (resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6); C = os.path.abspath(sys.argv[1]); N = int(sys.argv[2]) if len(sys.argv) > 2 else 6
J = json.load(U.urlopen("https://zenodo.org/api/records/13768229", timeout=60)); S("licența", J["metadata"].get("license"))
for x in J["files"]:
    if x["key"].startswith("ms_supp"): continue
    U.urlretrieve(x["links"]["self"], x["key"]); b = open(x["key"], "rb").read(); assert "md5:" + hashlib.md5(b).hexdigest() == x["checksum"]; S(x["key"], len(b), x["checksum"], "sha256", hashlib.sha256(b).hexdigest()[:16])
zipfile.ZipFile("ef_inca_multisource2precip.zip").extractall("pond"); os.makedirs("set", exist_ok=True); tarfile.open("test_sample.tar.gz").extractall("set", filter="data"); P = glob.glob("pond/**/*.pt", recursive=True); H = sorted(glob.glob("set/**/*.h5", recursive=True)); S("ponderi", P, "| fișiere", len(H), H[:3], "| auxiliare", [h for h in H if "Aux" in h or "dem" in h or "coord" in h])
sys.path.insert(0, C + "/ef4inca"); import h5py, torch; from omegaconf import OmegaConf; from earthformer.cuboid_transformer.cuboid_transformer import CuboidTransformerModel as M
torch.set_num_threads(os.cpu_count()); cfg = OmegaConf.to_container(OmegaConf.load(C + "/ef4inca/cfgs/cfg4inca.yaml"))["model"]; nb = len(cfg["enc_depth"]); cfg.update(enc_attn_patterns=[cfg.pop("self_pattern")] * nb, dec_self_attn_patterns=[cfg.pop("cross_self_pattern")] * nb, dec_cross_attn_patterns=[cfg.pop("cross_pattern")] * nb); A = inspect.signature(M.__init__).parameters; S("în configurație, dar nu în rețea:", [k for k in cfg if k not in A]); m = M(**{k: v for k, v in cfg.items() if k in A}); r = m.load_state_dict(torch.load(P[0], map_location="cpu", weights_only=True)); m.eval(); S("ponderi încărcate", r, "parametri %.1f M" % (sum(p.numel() for p in m.parameters()) / 1e6), "RAM", ram())
D = C + "/data/Aux"; os.makedirs(D, exist_ok=True); ax = {os.path.basename(h): h for h in H}; exact = all(k in ax for k in ("matched_eu_dem.h5", "INCA_coords.h5"))
if exact: [os.path.exists(D + "/" + k) or os.symlink(os.path.abspath(ax[k]), D + "/" + k) for k in ("matched_eu_dem.h5", "INCA_coords.h5")]
else:                                                         # relieful stă numai în setul complet de 130 GB; coordonatele se pot calcula
    import pyproj; from utils.fixedValues import NORM_DICT_TOTAL as nd; x, y = np.meshgrid(20000 + 500 + 1000 * np.arange(701), 220000 + 500 + 1000 * np.arange(401)); lo, la = pyproj.Transformer.from_crs(31287, 4326, always_xy=True).transform(x, y); f = h5py.File(D + "/INCA_coords.h5", "w"); f["lat"], f["lon"] = la[::-1], lo[::-1]; f.close(); f = h5py.File(D + "/matched_eu_dem.h5", "w"); f["raster_data"] = np.full((400, 700), nd["dem"]["mean"]); f.close()
S("REPRODUCERE EXACTĂ" if exact else "NU ESTE REPRODUCERE EXACTĂ: relieful lipsește din setul demonstrativ și intră ca medie", "| intrarea unui exemplu:")
E = [h for h in H if os.path.basename(h) not in ("matched_eu_dem.h5", "INCA_coords.h5")]; f = h5py.File(E[0]); S({k: (f[k].shape, str(f[k].dtype)) for k in f})
from utils.dataUtils_flex import kucukINCAdataset; ds = kucukINCAdataset(E[:N], nt_start=5, nt_future=18); T = []; tab = {}
for i in range(len(ds)):
    s = ds[i]; t = time.time()
    with torch.no_grad(): y = 10 ** m(s["sample_past"][None]).numpy()[0, ..., 0]
    T.append(time.time() - t); o = 10 ** s["sample_future"].numpy()[..., 0]; p0 = 10 ** s["sample_past"].numpy()[-1, ..., 5]
    for L in (30, 60, 90):
        for n, q in (("EF4INCA", y[L // 5 - 1]), ("persistența", p0)):
            for p in (.6, 2.7, 5.): a, b = q >= p, o[L // 5 - 1] >= p; k = (n, L, p); tab[k] = tab.get(k, np.zeros(3, int)) + [(a & b).sum(), (~a & b).sum(), (a & ~b).sum()]
    S(os.path.basename(s["name"]), "%.0f s" % T[-1], "RAM", ram(), y.shape, "maxim prognozat %.0f, observat %.0f mm/h" % (y.max(), o.max()))
for (n, L, p), (h, mi, fa) in sorted(tab.items(), key=str): S("exemplele autorilor, Austria |", n, "+%d ≥ %g" % (L, p), "POD %.3f FA %d CSI %.3f" % (h / max(h + mi, 1), fa, h / max(h + mi + fa, 1)))
S("GATA secunde: median %.0f" % np.median(T), "RAM", ram())
