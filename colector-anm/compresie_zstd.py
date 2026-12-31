"""Numai masuratoare: compresia fara pierderi zstd pe fisiere ANM reale, cu verificare octet cu octet. python compresie_zstd.py DOSAR_ARHIVA. Nu schimba arhiva."""
import collections, json, os, sys, time
import zstandard as z
d = sys.argv[1]; M = [m for m in map(json.loads, filter(None, open(os.path.join(d, "manifest.jsonl"), "rb").read().split(b"\n"))) if m["fel"] == "arhivat"]; G = collections.defaultdict(list); [G[m.get("model") or "radar " + m["url"][:3]].append(m) for m in M]
for k, X in sorted(G.items()):
    X = X[::max(1, len(X) // 8)][:8]; B = [open(os.path.join(d, m["cale"]), "rb").read() for m in X]; n = sum(map(len, B))
    for nv in (3, 10, 19):
        t = time.time(); C = [z.ZstdCompressor(level=nv).compress(b) for b in B]; t = time.time() - t; assert all(z.ZstdDecompressor().decompress(c, max_output_size=len(b)) == b for b, c in zip(B, C)); print("ZS| %-12s nivel %2d: %d fisiere, %.1f MB -> %.1f MB (%.0f %%), %.1f MB/s" % (k, nv, len(B), n / 1e6, sum(map(len, C)) / 1e6, 100 * sum(map(len, C)) / n, n / 1e6 / max(t, 1e-6)), flush=True)
