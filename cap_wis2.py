"""Doar citește producția: codul din ramura wis2-observatii pe o copie a arhivei reale și pe toate mesajele din cache, față de ecCodes."""
import base64, collections, copy, json, logging, re, sys, time
import numpy as np, eccodes as ec
logging.basicConfig(level=logging.INFO, format="%(message)s")
import salveaza_wis2 as s
import wis2 as w, buletin, evaluare as e, obs_harti as o
from datetime import datetime, timedelta, timezone
# 1. decodorul propriu față de ecCodes, element cu element
n = dif = gol = 0; ex = []
for p in s.F:
    b = open(p, "rb").read()
    try: E = w.elemente(b)
    except Exception as x: dif += 1; ex.append((p, str(x))); continue
    h = ec.codes_new_from_message(b); ec.codes_set(h, "unpack", 1); V = ec.codes_get_array(h, "numericValues"); ec.codes_release(h)
    a = np.array([np.nan if v is None else v if x not in (1128, 1015) else 0 for x, v in E], float)
    V = np.where(np.abs(V) > 1e90, np.nan, V); ok = len(a) == len(V)
    if ok:
        k = np.array([x not in (1128, 1015) for x, _ in E]); ok = bool(((np.isnan(a) == np.isnan(V)) | ~k).all() and np.allclose(a[k], V[k], rtol=1e-9, atol=1e-7, equal_nan=True))
    n += ok; dif += not ok
    if not ok and len(ex) < 3: ex.append((p, len(a), len(V)))
print("CAP| decodor: %d mesaje identice cu ecCodes, %d diferite %s" % (n, dif, ex))
# 2. completarea pe copia arhivei
A = json.load(open("arhiva_orara.json", encoding="utf-8")); prov = o.prov_scoate(A); S = copy.deepcopy(A); st = sorted(x for x, r in S.items() if r and x.startswith("0-20000-0-15")); now = datetime.now(timezone.utc)
print("CAP| stații în arhivă %d, folosite %d, altele %s; ultima oră EUMETNET %s; ACUM %s" % (len(A), len(st), [x for x in A if x not in st], buletin.last_full(A), now)); t = time.time(); k = w.completeaza(S, st, now); print("CAP| completate %d ore-stație în %.0f s; a doua oară: %d" % (k, time.time() - t, w.completeaza(S, st, now)))
atins = sum(1 for x in A for h, r in A[x].items() if len(r) <= 9 and S[x][h] != r); pierd = sum(1 for x in A for h in A[x] if h not in S[x]); print("CAP| rânduri EUMETNET schimbate %d, ore pierdute %d" % (atins, pierd))
N = [(x, h, r, A[x].get(h)) for x in S for h, r in S[x].items() if len(r) > 9 and r[9] == "wis2"]; print("CAP| rânduri noi:", len(N), "din care în locul buletinului", sum(v is not None for *_, v in N)); d = [abs(r[2] - v[2]) for *_, r, v in N if v and v[2] is not None]; dv = [abs(r[0] - v[0]) for *_, r, v in N if v and v[0] is not None and r[0] is not None]
print("CAP| față de buletin: T dif. max %.2f (%d), vânt dif. max %.2f (%d)" % (max(d), len(d), max(dv), len(dv))); print("CAP| buletin rămas fără WIS2:", sum(1 for x in S for r in S[x].values() if len(r) > 9 and r[9] == "buletin"))
of = lambda Z: {(x, h, v): e.obs_value(Z[x], datetime.strptime(h, "%Y-%m-%dT%H").replace(tzinfo=timezone.utc), v) for x in Z for h in Z[x] for v in "TWGP"}
a, b = ({k: v for k, v in of(Z).items() if v is not None} for Z in (A, S)); print("CAP| măsurători văzute de evaluarea oficială: %d înainte, %d după, identice: %s" % (len(a), len(b), a == b))
C = collections.OrderedDict()
for h in sorted({h for _, h, *_ in N}): R = [r for _, hh, r, _ in N if hh == h]; C[h[5:]] = "%d/%d/%d" % (len(R), sum(r[4] is not None for r in R), sum(r[1] is not None for r in R))
print("CAP| pe ore, stații/ploaie/rafală:", dict(C)); g = [(h, r) for x, h, r, _ in N if x.endswith("15310")]; print("CAP| Galați:", g[-6:]); print("CAP| extreme: T %s … %s, vânt max %s, rafală max %s, ploaie max pe oră %s" % (min(r[2] for *_, r, _ in N), max(r[2] for *_, r, _ in N), max(r[0] for *_, r, _ in N if r[0] is not None), max(r[1] for *_, r, _ in N if r[1] is not None), max((r[4], x, h) for x, h, r, _ in N if r[4] is not None)))
rf = [(x, h, r[:3]) for x, h, r, _ in N if r[0] is not None and r[1] is not None and r[1] < r[0] - .051]; print("CAP| rafală sub vântul mediu:", len(rf), rf[:3])
