"""Reguli comune pentru cele două procese care publică în gh-pages."""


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
        for prefix in ("drumuri/", "drumuri_tara/", "inundatii/tara/", "instabilitate/"):
            if prefix + "index.js" in noi:
                directoare.append(prefix)
        directoare = tuple(directoare)
    if not obligatorii <= noi:
        raise RuntimeError("Publicare incompletă: " + ", ".join(sorted(obligatorii - noi)))
    return [{"path": p, "mode": "100644", "type": "blob", "sha": sha}
            for p, sha in existente.items() if p not in noi and not p.startswith(directoare)]
