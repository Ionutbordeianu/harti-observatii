"""Reguli comune pentru cele două procese care publică în gh-pages."""
import os
import time

DEPOZIT, RAMURA = "ionutbordeianu/harti-observatii", "refs/heads/main"


def verifica_sursa(repo=None):
    """În GitHub Actions publică numai codul din ramura main a depozitului de producție. Orice altă ramură, cerere de
    îmbinare sau copie a depozitului este oprită înaintea primei scrieri. În afara Actions regula nu se aplică."""
    if os.environ.get("GITHUB_ACTIONS") != "true":
        return
    r, d = os.environ.get("GITHUB_REF", ""), os.environ.get("GITHUB_REPOSITORY", "")
    if r != RAMURA or d.lower() != DEPOZIT or repo is not None and repo.lower() != DEPOZIT:
        raise RuntimeError("Publicare oprită: ramura %s din %s nu este cea de producție" % (r or "necunoscută", d or "depozit necunoscut"))


def muta_ramura(gh, conf, vechi, nou, ramura="gh-pages"):
    """Mută ramura publicată de la `vechi` la `nou` printr-o singură operație la GitHub, care o refuză dacă ramura nu mai
    este la `vechi` (GraphQL updateRefs, beforeOid). Întoarce False la conflict: publicarea se reia de la versiunea nouă.
    Înainte, verificarea și mutarea forțată erau două cereri, iar ce se publica între ele se pierdea."""
    own, name = conf["repo"].split("/", 1)
    q = gh(conf, "POST", "/graphql", {"query": "query($o:String!,$n:String!){repository(owner:$o,name:$n){id}}",
                                      "variables": {"o": own, "n": name}})
    rid = ((q.get("data") or {}).get("repository") or {}).get("id")
    if not rid:
        raise RuntimeError("GitHub nu a întors identitatea depozitului: %s" % str(q.get("errors"))[:200])
    ref = "refs/heads/" + ramura
    r = gh(conf, "POST", "/graphql", {
        "query": "mutation($r:ID!,$u:[RefUpdate!]!){updateRefs(input:{repositoryId:$r,refUpdates:$u}){clientMutationId}}",
        "variables": {"r": rid, "u": [{"name": ref, "beforeOid": vechi, "afterOid": nou, "force": True}]}})
    if not r.get("errors") and (r.get("data") or {}).get("updateRefs") is not None:
        return True
    for k in range(4):                              # citirea poate întârzia câteva secunde față de mutare (văzut la proba din 31.12.2026)
        acum = ((gh(conf, "GET", "/git/" + ref, ok404=True).get("object")) or {}).get("sha")
        if acum == nou:                             # mutarea reușise, numai răspunsul s-a pierdut
            return True
        if acum and acum != vechi:
            return False
        if k < 3:
            time.sleep(2)
    raise RuntimeError("GitHub nu a mutat ramura %s: %s" % (ramura, str(r.get("errors"))[:300]))


def inventar(arbore):
    if arbore.get("truncated") or not arbore.get("tree"):
        raise RuntimeError("Arbore Git incomplet. Publicarea a fost oprită.")
    return {e["path"]: e["sha"] for e in arbore["tree"] if e["type"] == "blob"}


def pastreaza(existente, fisiere, *, observatii):
    """Înlocuiește doar produsele proprii. Nu elimina un produs absent din cache."""
    noi = {cale for cale, _ in fisiere}
    if len(noi) != len(fisiere):
        raise ValueError("Căi duplicate în publicare")
    if observatii:
        obligatorii = {"index.html", "data/meta.js", "data/stations.js"}
        directoare = ("data/",)
        noi.add(".nojekyll")
    else:
        obligatorii = {"radar.html", "radar/frames.js", "radar/harta_ro.js"}
        directoare = ["radar/"]
        if "data/meta.js" in noi and "data/stations.js" in noi and "index.html" in noi:
            directoare.append("data/")
        for prefix in ("drumuri/", "drumuri_tara/", "inundatii/tara/", "instabilitate/"):
            if prefix + "index.js" in noi:
                directoare.append(prefix)
        directoare = tuple(directoare)
    if not obligatorii <= noi:
        raise RuntimeError("Publicare incompletă: " + ", ".join(sorted(obligatorii - noi)))
    return [{"path": p, "mode": "100644", "type": "blob", "sha": sha}
            for p, sha in existente.items() if p not in noi and not p.startswith(directoare)]


def observatii_complete(root):
    from pathlib import Path
    root = Path(root)
    if not all((root / p).is_file() for p in ("data/meta.js","data/stations.js","index.html")):
        return []
    return [("index.html", str(root/"index.html"))] + [
        (p.relative_to(root).as_posix(), str(p)) for p in sorted((root/"data").rglob("*.js"))]


def incarca(files, have, upload, pauza=60, incercari=4):
    """Încarcă fișierele noi pe rând. GitHub limitează cererile simultane (22.12.2026: 403 „secondary rate limit” cu patru
    fire); la limitare se așteaptă și se reia același fișier. Un eșec oprește mutarea ramurii."""
    import base64
    import hashlib
    import time
    from pathlib import Path
    have = set(have)

    def entry(item):
        path, local = item
        data = Path(local).read_bytes()
        sha = hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
        new = sha not in have
        for k in range(incercari if new else 0):
            try:
                sha = upload({"content":base64.b64encode(data).decode(), "encoding":"base64"})
                have.add(sha)
                break
            except RuntimeError as e:
                if "rate limit" not in str(e) or k == incercari - 1:
                    raise
                print("GitHub limitează cererile; reiau peste %d s" % pauza, flush=True)
                time.sleep(pauza)
        return {"path":path, "mode":"100644", "type":"blob", "sha":sha}, new

    results = [entry(f) for f in files]
    return [item for item,_ in results],sum(new for _,new in results)
