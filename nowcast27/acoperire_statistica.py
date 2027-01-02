"""Cât de des cuprinde limita de 95 % valoarea adevărată și cât de des trece poarta o variantă fără câștig, la 30–120 de episoade. Date construite, cu episoade inegale și strânse în jurul câtorva foarte ploioase. Nu citește niciun lot. python3 nowcast27/acoperire_statistica.py [repetări]"""
import json, math, sys
import numpy as np, poarta as p


def lot(r, n, ef, sd=6., forma_=.6):
    """POD de referință diferit pe episod, mărimea episodului log-normală, efect cu abatere sd (pp) pe episod"""
    u = np.maximum(20, np.rint(r.lognormal(6, forma_, n))); a = np.clip(r.normal(.4, .08, n), .05, .9); h = u * a; g = u * np.clip(a + (ef + sd * r.normal(size=n)) / 100, 0, 1); f = u * .5; A = np.c_[h, u - h, f, 50 * u]; return A, np.c_[g, u - g, f * .9, A[:, 2] + A[:, 3] - f * .9]


if __name__ == "__main__":
    N = int((sys.argv + ["2000"])[1]); C = p.config(); D = json.loads(C.octeti); D["statistica"]["repetari"] = 1000; C = p.Config(json.dumps(D).encode()); r = np.random.default_rng(7)
    for forma_ in (.2, .6, 1.2):
        for n in (30, 60, 120):
            jos = sus = zero = 0
            for _ in range(N): A, B = lot(r, n, 8., forma_=forma_); d = p.diferente(A, B, C)["POD"]; jos += d[1] <= 8; sus += d[2] >= 8; A, B = lot(r, n, 0., forma_=forma_); zero += p.diferente(A, B, C)["POD"][3] <= .05
            e = lambda x: "%.3f ± %.3f" % (x / N, 1.96 * math.sqrt(x / N * (1 - x / N) / N)); print("AS| episoade %d, neegalitate %.1f: limita de jos cuprinde %s, limita de sus %s, „câștig” fals %s (nominal 0.95, 0.95, 0.05)" % (n, forma_, e(jos), e(sus), e(zero)), flush=True)
