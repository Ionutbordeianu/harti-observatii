"""Trecerea stării evaluării înapoi la codul dinainte de pasul 1 (commit 40db793). Se cheamă la începutul lui main din evaluare.py cel vechi.
   Codul vechi nu cunoaște evidența pe stații și variabile: ar număra din nou termenele numărate parțial. Aici, perechile deja numărate sau închise
   primesc „fără prognoză” (NaN), pe care codul vechi le sare; celelalte rămân în așteptare. Sumele (zile.json, ore.json) nu se ating.
   Funcțiile de citire sunt copiate întocmai din evaluare.py, pasul 1. Se poate relua după o oprire: evidența se șterge abia la sfârșit."""
import base64
import hashlib
import json
import logging
import os
import re
import shutil
import zlib
from datetime import datetime, timezone

import numpy as np

ED = ""
VARS = ("T", "W", "G", "P")
EVID = ("evidenta.json", "evidenta_copie.json")
EVID_SEMN = "evidenta_activa.json"
OBS_DELAY_H = 2
PIERDUTA = []
log = logging.getLogger("revenire")


def load_json(p, default):
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def stare(d):
    """starea verificării, separat pe (termen, variabilă, stație): True = numărată sau renunțată, nu se mai atinge.
       Fișierele salvate înainte de 24.12.2026 au doar „done” pe termen: un termen încheiat atunci rămâne încheiat (nu se
       știe ce stații au fost numărate, deci reluarea lui ar număra dublu)"""
    K, NS = len(d["vt"]), len(d["ids"])
    g = d.get("gata")
    g = g.copy() if g is not None and g.shape == (K, len(VARS), NS) else np.zeros((K, len(VARS), NS), bool)
    g[np.asarray(d["done"], bool)] = True
    return g


def rulare(nm):
    """rularea din numele fișierului p_<sursa>_<numele>_<rularea>[_<primul termen>].npz. Primul termen nu face parte din
       identitate: aceeași rulare reținută mai târziu poate începe de la alt termen, deci are alt nume de fișier"""
    return re.sub(r"_\d{3}$", "", nm[2:-4])


def citeste(p):
    """un fișier de prognoze; cele scrise înainte de 24.12.2026 nu au momentul reținerii: se ia data fișierului"""
    with np.load(p) as z:
        d = {k: z[k] for k in z.files}
    forma = (len(d["vt"]), len(VARS), len(d["ids"]))
    if "cand" not in d or d["cand"].shape != forma:
        d["cand"] = np.full(forma, os.stat(p).st_mtime_ns, np.int64)
    stare(d)
    return d


def uneste(L):
    """fișierele aceleiași rulări într-unul, fără dubluri: fiecare (ora, termen) și fiecare ID de stație apare o singură dată,
       oricare ar fi ordinea lor. O pereche încheiată undeva rămâne încheiată. Pentru fiecare pereche rămâne valoarea reținută
       prima în timp („cand”), nu cea din primul fișier după nume; cele de mai târziu completează doar ce lipsea"""
    for d in L:
        d["ids"] = np.array([str(x) for x in d["ids"]]); d["gata"] = stare(d)
    if len(L) == 1 and len(set(L[0]["ids"])) == len(L[0]["ids"]) and len(set(zip(L[0]["vt"].tolist(), L[0]["lead"].tolist()))) == len(L[0]["vt"]):
        return dict(L[0])
    ids = list(dict.fromkeys(x for d in L for x in d["ids"].tolist())); col = {i: n for n, i in enumerate(ids)}
    ter = sorted({(int(a), int(b)) for d in L for a, b in zip(d["vt"], d["lead"])}); rand = {t: n for n, t in enumerate(ter)}
    K, NS = len(ter), len(ids)
    o = {"ids": np.array(ids), "vt": np.array([t[0] for t in ter], np.int64), "lead": np.array([t[1] for t in ter], np.int32),
         "pdur": np.ones(K, np.int16), "gata": np.zeros((K, len(VARS), NS), bool), "cand": np.zeros((K, len(VARS), NS), np.int64)}
    loc = [(np.array([rand[(int(a), int(b))] for a, b in zip(d["vt"], d["lead"])], int)[:, None], np.array([col[x] for x in d["ids"].tolist()], int)[None, :]) for d in L]
    for d, (r, c) in zip(L, loc):
        o["pdur"][r[:, 0]] = d.get("pdur", 1)
    for iv, v in enumerate(VARS):
        ix, val, cand = [], [], []
        for d, (r, c) in zip(L, loc):
            np.logical_or.at(o["gata"], (r, iv, c), d["gata"][:, iv])
            x = np.asarray(d[v], np.float32); f = np.isfinite(x)
            ix.append((r * NS + c)[f]); val.append(x[f]); cand.append(d["cand"][:, iv][f])
        ix, val, cand = np.concatenate(ix), np.concatenate(val), np.concatenate(cand)
        q = np.argsort(cand, kind="stable")           # cronologic; la egalitate, ordinea din listă
        u, prima = np.unique(ix[q], return_index=True)   # prima apariție a fiecărei perechi
        o[v] = np.full(K * NS, np.nan, np.float32); o[v][u] = val[q][prima]; o[v] = o[v].reshape(K, NS)
        m = np.zeros(K * NS, np.int64); m[u] = cand[q][prima]; o["cand"][:, iv] = m.reshape(K, NS)
    o["done"] = o["gata"].all(axis=(1, 2))
    return o


def evid_scoate(E, rl):
    """(stațiile, termenele, gata) din evidența unei rulări încheiate, sau None"""
    r = E["rulari"].get(rl)
    if r is None:
        return None
    ids, ter = E["statii"][r["s"]], [(int(a), int(b)) for a, b in r["t"]]; n = len(ter) * len(VARS) * len(ids)
    b = np.unpackbits(np.frombuffer(zlib.decompress(base64.b64decode(r["b"])), np.uint8))
    if len(b) < n or len(b) - n > 7:
        raise ValueError("evidența rulării %s are altă mărime" % rl)
    return ids, ter, b[:n].astype(bool).reshape(len(ter), len(VARS), len(ids))


def evid_pune(G, ids, ter, ev):
    """închide în G (termene × variabile × stații) perechile încheiate din ev, potrivite după termen și ID"""
    ids2, ter2, G2 = ev; c2, r2 = {i: n for n, i in enumerate(ids2)}, {t: n for n, t in enumerate(ter2)}
    c = [(n, c2[i]) for n, i in enumerate(ids) if i in c2]; r = [(n, r2[t]) for n, t in enumerate(ter) if t in r2]
    if c and r:
        a, b = np.array(r).T, np.array(c).T
        G[np.ix_(a[0], range(len(VARS)), b[0])] |= G2[np.ix_(a[1], range(len(VARS)), b[1])]


def evid_semn():
    """semnul de activare: None = evidența nu a fost pornită niciodată aici; altfel dict (gol, dacă semnul e stricat)"""
    p = os.path.join(ED, EVID_SEMN)
    if not os.path.exists(p):
        return None
    d = load_json(p, {})
    return d if isinstance(d, dict) else {}


def evid_citeste():
    """Evidența rulărilor încheiate. Se acceptă doar versiunea salvată ultima (amprenta din semnul de activare), din fișierul
       principal sau din copie. Fără semn și fără fișiere = prima pornire: evidență goală. Cu semn, dar fără o versiune bună
       = evidență pierdută: orele care puteau fi deja numărate nu se mai numără (mai bine lipsă decât dublu)."""
    semn, motive = evid_semn(), []
    for nm in EVID:
        p = os.path.join(ED, nm)
        try:
            with open(p, "rb") as fh:
                b = fh.read()
            if semn and semn.get("sha256") and hashlib.sha256(b).hexdigest() != semn["sha256"]:
                raise ValueError("nu e versiunea salvată ultima")
            E = json.loads(b.decode("utf-8"))
            if set(E) != {"rulari", "statii"}:
                raise ValueError("altă structură")
            E["statii"].items()
            for rl in E["rulari"]:
                evid_scoate(E, rl)
        except FileNotFoundError:
            motive.append(nm + " lipsește")
        except Exception as e:
            motive.append("%s: %s" % (nm, e))
        else:
            if motive:
                log.warning("evidența rulărilor încheiate citită din copie (%s)", "; ".join(motive))
            return E
    if semn is not None or any(os.path.exists(os.path.join(ED, nm)) for nm in EVID):
        log.error("evidența rulărilor încheiate s-a pierdut (%s): orele de până acum nu se mai numără", "; ".join(motive))
        PIERDUTA.append(1)
    return {"rulari": {}, "statii": {}}


def lim_refacere():
    """dacă arhiva zilnică a fost refăcută de pe site (memoria rulărilor pierdută), orele care puteau fi deja numărate în ea nu
       se mai numără: rulările din ultimele zile se rețin atunci din nou, iar evidența s-a pierdut și ea"""
    return load_json(os.path.join(ED, "refacut.json"), {}).get("lim", 0)


def aplica_tranzactia():
    """Duce la capăt salvarea întreruptă sau aruncă una neîncheiată. Se poate relua oricând: ce s-a mutat deja se sare.
       Se cheamă înainte de citirea zile.json și a evidenței."""
    T, M = os.path.join(ED, "_tranzactie"), os.path.join(ED, "tranzactie.json")
    if os.path.exists(M):
        with open(M, encoding="utf-8") as fh:
            tr = json.load(fh)
        for nm in tr["scrie"]:
            if os.path.exists(os.path.join(T, nm)):
                os.replace(os.path.join(T, nm), os.path.join(ED, nm))
        for nm in tr["sterge"]:
            if os.path.exists(os.path.join(ED, nm)):
                os.remove(os.path.join(ED, nm))
        os.remove(M)
    if os.path.isdir(T):
        shutil.rmtree(T)


def converteste(dosar):
    """întoarce câte rulări au fost trecute la forma veche; 0 dacă starea nu a fost scrisă de pasul 1"""
    global ED
    ED = dosar; PIERDUTA.clear()
    aplica_tranzactia()
    if evid_semn() is None and not any(os.path.exists(os.path.join(ED, nm)) for nm in EVID):
        return 0
    E = evid_citeste(); lim = lim_refacere()
    if PIERDUTA:                                      # evidența nu se poate citi: orele care puteau fi numărate se închid
        lim = max(lim, int(datetime.now(timezone.utc).timestamp() // 3600) - OBS_DELAY_H)
    grupe, n = {}, 0
    for nm in sorted(os.listdir(ED)):
        if nm.startswith("p_") and nm.endswith(".tmp.npz"):
            os.remove(os.path.join(ED, nm))
        elif nm.startswith("p_") and nm.endswith(".npz"):
            grupe.setdefault(rulare(nm), []).append(nm)
    for rl, nume in grupe.items():
        L, bune = [], []
        for nm in nume:
            try:
                L.append(citeste(os.path.join(ED, nm))); bune.append(nm)
            except Exception as e:
                log.warning("%s nu poate fi citit (%s); îl lasă codului vechi", nm, e)
        if not L:
            continue
        d = uneste(L); G = d["gata"]; ev = evid_scoate(E, rl)
        if ev:
            evid_pune(G, d["ids"].tolist(), list(zip(d["vt"].tolist(), d["lead"].tolist())), ev)
        G[d["vt"] <= lim] = True
        for iv, v in enumerate(VARS):
            d[v] = np.where(G[:, iv], np.nan, d[v]).astype(np.float32)
        ramas = np.isfinite(np.stack([d[v] for v in VARS], 1)).any(axis=(1, 2))
        p = os.path.join(ED, bune[0])
        np.savez_compressed(p + ".tmp.npz", ids=d["ids"], vt=d["vt"], lead=d["lead"], pdur=d.get("pdur", np.ones(len(d["vt"]), np.int16)), done=~ramas,
                            gata=G, **{v: d[v] for v in VARS})   # „gata” e ignorat de codul vechi; ajută la reluarea după o oprire
        os.replace(p + ".tmp.npz", p)
        for nm in bune[1:]:
            os.remove(os.path.join(ED, nm))
        if not ramas.any():
            os.remove(p)
        n += 1
    # semnul primul, evidența bună ultima: la orice oprire, reluarea o mai poate citi
    for nm in (EVID_SEMN,) + EVID[::-1] + ("refacut.json",):
        if os.path.exists(os.path.join(ED, nm)):
            os.remove(os.path.join(ED, nm))
    log.info("starea evaluării a fost trecută la codul dinainte de pasul 1: %d rulări", n)
    return n
