"""evalueaza.py PRED IESIRE: compararea pereche, pe aceleași cazuri, a referinței și a algoritmului nou; intervale din blocuri de 2 zile. Scrie CSV și RAPORT.md."""
import csv, glob, os, sys, warnings
import numpy as np
warnings.filterwarnings("ignore"); PR, IES = (sys.argv + ["", "."])[1:3] if len(sys.argv) < 4 else (sys.argv[1], sys.argv[3]); os.makedirs(IES, exist_ok=True); REP = 2000


def scor(h, m, f, c):
    h, m, f, c = (np.asarray(x, float) for x in (h, m, f, c)); n = h + m + f + c; r = (h + m) * (h + f) / n
    return {"POD": h / (h + m), "FAR": f / (h + f), "CSI": h / (h + m + f), "ETS": (h - r) / (h + m + f - r), "BIAS": (h + f) / (h + m)}


def tabel(o, p, z, nz):
    """[zi, 4]: lovituri, ratări, alarme false, corecte uscate"""
    return np.stack([np.bincount(z[k], minlength=nz) for k in (o & p, o & ~p, ~o & p, ~o & ~p)], 1).astype(float)


def boot(A, B):
    """diferența pereche B − A pe blocuri mobile de 2 zile (toate punctele zilei împreună)"""
    n = A.shape[0]; rg = np.random.default_rng(46); s = rg.integers(0, max(n - 1, 1), (REP, (n + 1) // 2)); i = np.minimum(np.stack([s, s + 1], -1).reshape(REP, -1)[:, :n], n - 1); a, b = scor(*A[i].sum(1).T), scor(*B[i].sum(1).T)
    d = {k: np.nanpercentile(b[k] - a[k], [2.5, 97.5]) for k in a}; fa = B[i].sum(1)[:, 2] - A[i].sum(1)[:, 2]; d["alarme"] = np.percentile(fa, [2.5, 97.5]); d["p_POD10"] = float(np.nanmean(b["POD"] - a["POD"] >= .10)); d["p_alarme"] = float((fa <= 0).mean()); return d


def incarca(pat):
    P = sorted(glob.glob(f"{PR}/**/{pat}_[0-9][0-9].npz", recursive=True)); Z = [np.load(p) for p in P]
    return {k: np.concatenate([z[k] for z in Z]) for k in Z[0].files if not k.startswith("prag")}, [(p[-6:-4], z["praguri"].round(4).tolist()) for p, z in zip(P, Z)]


def main():
    W = csv.writer(open(f"{IES}/rezultate.csv", "w", newline="")); W.writerow("test,varianta,prag_mm,categorie,termen,algoritm,lovituri,ratari,alarme_false,corecte_uscate,POD,FAR,CSI,ETS,BIAS,dPOD,dPOD_lo,dPOD_hi,dCSI_lo,dCSI_hi,dETS_lo,dETS_hi,dFAR_lo,dFAR_hi,d_alarme,d_alarme_lo,d_alarme_hi,zile,zile_cu_ploaie".split(","))
    WZ = csv.writer(open(f"{IES}/pe_zile.csv", "w", newline="")); WZ.writerow("test,varianta,prag_mm,termen,zi,algoritm,lovituri,ratari,alarme_false,corecte_uscate".split(",")); R = []; ACC = []
    teste = sorted({"_".join(os.path.basename(p).split("_")[1:-1]) for p in glob.glob(f"{PR}/**/pr_*.npz", recursive=True)})
    for te in teste:
        D, pr = incarca("pr_" + te); var, sch, mm, gr = te.split("_", 3); mm = float(mm); nume = f"{sch}{'' if gr == 'tot' else ' fără ' + gr}"; zi = np.array([s[:8] for s in D["t"]]); u, z = np.unique(zi, return_inverse=True); o = D["y"] >= mm; F = {"existent": D["ref"] >= mm, "nou": D["da"]}
        ALT = {"existent, calibrare păstrată": D["refK"] >= mm, "modele brute": D["brut"] >= mm, "numai consens": D["simplu"]}; fe = D["ecou"] > 50; ploz = np.bincount(z, o, len(u)) / np.bincount(z); usc = ploz[z] < .001
        CAT = {"toate": np.ones(o.size, bool), "formare fără ecou": fe, "cu ecou la emitere": ~fe, "zile uscate": usc, "zile cu ploaie": ~usc}
        CO = {"0,5–1 mm/h (slabă)": (D["y"] >= .5) & (D["y"] < 1), "1–2,5 mm/h": (D["y"] >= 1) & (D["y"] < 2.5), "≥ 2,5 mm/h": D["y"] >= 2.5, "convectivă": o & (D["mx"] >= 5), "stratiformă": o & (D["mx"] < 5), "convectivă, fără ecou": o & (D["mx"] >= 5) & fe, "stratiformă, fără ecou": o & (D["mx"] < 5) & fe}
        R.append(f"\n## {nume}, varianta {var}, prag {mm} mm/h\n\n{len(u)} zile ({int((ploz >= .001).sum())} cu ploaie), {o.size:,} cazuri. Praguri pe blocuri: {pr}\n\n|Categorie|Termen|Algoritm|Lovituri|Ratări|Alarme false|POD|FAR|CSI|ETS|BIAS|\n|---|---|---|---|---|---|---|---|---|---|---|")
        for cat, k in {**CAT, **CO}.items():
            for L in (4, 5, 6):
                q = k & (D["L"] == L)
                if not (q & o).any() and cat != "zile uscate": continue
                T = {n: tabel(o[q], f[q], z[q], len(u)) for n, f in {**F, **(ALT if cat in ("toate", "formare fără ecou") else {})}.items()}; b = boot(T["existent"], T["nou"])
                for n, t in T.items():
                    s = t.sum(0); c = scor(*s); obs = cat in CO; x = [f"{c[a]:.4f}" if not obs or a == "POD" else "" for a in ("POD", "FAR", "CSI", "ETS", "BIAS")]; ex = [""] * 12
                    if n == "nou": d = c["POD"] - scor(*T["existent"].sum(0))["POD"]; ex = [f"{d:.4f}"] + [f"{v:.4f}" for v in b["POD"]] + ([""] * 6 if obs else [f"{v:.4f}" for a in ("CSI", "ETS", "FAR") for v in b[a]]) + ([""] * 3 if obs else [int(s[2] - T["existent"].sum(0)[2])] + [int(v) for v in b["alarme"]])
                    W.writerow([nume, var, mm, cat, L, n] + [int(s[0]), int(s[1])] + (["", ""] if obs else [int(s[2]), int(s[3])]) + x + ex + [len(u), int((t[:, 0] + t[:, 1] > 0).sum())])
                    R.append(f"|{cat}|+{L} h|{n}|{int(s[0])}|{int(s[1])}|{'' if obs else int(s[2])}|" + "|".join(x) + "|")
                    if cat == "toate" and n in F:
                        for i, zz in enumerate(u): WZ.writerow([nume, var, mm, L, zz, n] + t[i].astype(int).tolist())
                if cat in ("toate", "formare fără ecou"):
                    A, B = T["existent"].sum(0), T["nou"].sum(0); a, c = scor(*A), scor(*B); dp = c["POD"] - a["POD"]
                    cr = [("ΔPOD ≥ +10 pp", dp >= .10), ("alarme ≤", B[2] <= A[2]), ("FAR ≤", c["FAR"] <= a["FAR"]), ("CSI ↑", c["CSI"] > a["CSI"]), ("ETS ↑", c["ETS"] > a["ETS"])] if cat == "toate" else [("POD ↑", dp > 0), ("alarme ≤", B[2] <= A[2])]
                    ACC.append((nume, var, mm, cat, L, f"{a['POD']:.3f} → {c['POD']:.3f}", f"{100 * dp:+.1f} [{100 * b['POD'][0]:+.1f}; {100 * b['POD'][1]:+.1f}]", f"{int(A[2])} → {int(B[2])} [{int(b['alarme'][0]):+d}; {int(b['alarme'][1]):+d}]", f"{a['FAR']:.3f} → {c['FAR']:.3f}", f"{a['CSI']:.3f} → {c['CSI']:.3f}", f"{a['ETS']:.3f} → {c['ETS']:.3f}", "; ".join(f"{n} {'DA' if v else 'NU'}" for n, v in cr), "ÎNDEPLINIT" if all(v for _, v in cr) else "NEÎNDEPLINIT"))
    h = ["# Rezultate: +4, +5, +6 h\n", "Generat de `evalueaza.py`. Referința este replica algoritmului existent. Intervale de 95 %, blocuri de 2 zile.\n", "|Test|Var.|mm/h|Categorie|Termen|POD|ΔPOD (pp)|Alarme false|FAR|CSI|ETS|Criterii|Verdict|", "|" + "---|" * 13] + ["|" + "|".join(str(x) if i != 4 else f"+{x} h" for i, x in enumerate(r)) + "|" for r in ACC]
    open(f"{IES}/RAPORT.md", "w", encoding="utf-8").write("\n".join(h + R) + "\n")
    for l in h[2:]: print("EV|", l)


if __name__ == "__main__": main()
