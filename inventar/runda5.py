from comun import *
R = "https://danepubliczne.imgw.pl/pl/datastore/"
def L(p): return ia(R + "getFilesList", 120, P.urlencode(dict(productType="oper", path=p)).encode())[2].decode("utf8", "replace")
S("README", ia(R + "getfiledown/Oper/COSMO/COSMO_HVD_00/00/readme.txt")[2].decode("utf8", "replace")[:1800])
t = L("/Oper/COSMO/DanePubliczne_HVD/i2k5/12"); S("i2k5", len(t), re.sub(r"\s+", " ", t)[:900])
from modele import citeste
for u in re.findall(r"(?:href|data-[a-z]+)=[\"']([^\"']*i2k5_01000000[^\"']*)", t)[:3]:
    w = u if u.startswith("http") else "https://danepubliczne.imgw.pl/" + u.lstrip("/") if "datastore" in u else R + "getfiledown/" + u.lstrip("/"); s, h, b, _ = ia(w, 240, n=1); S("D", w, s, h.get("content-type"), len(b), b[:8])
    if b[:4] == b"GRIB": citeste(b, "i2k5 +24", 60); break
for u in ("https://danepubliczne.imgw.pl/", "https://danepubliczne.imgw.pl/regulations"): x = re.sub(r"\s+", " ", re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", ia(u)[2].decode("utf8", "replace"), flags=re.S)); i = [m.start() for m in re.finditer(r"Źródł|przetworzon|licenc|CC BY", x)]; S("LICENȚĂ IMGW", u, [x[max(0, k - 160):k + 260] for k in i[:3]])
