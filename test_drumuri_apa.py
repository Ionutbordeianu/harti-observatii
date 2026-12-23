"""Apa pe carosabil: limitele de uzură RoadSurf și ceața (23.12.2026). Rulează fără date externe."""
import numpy as np, drumuri_model as dm


def ruleaza(ore, ploaie_h, dep, ts0=8.0, ta=8.0, u=2.0, fog=False, vechi=False, cl=1.0, sw=0.0):
    r = dm.Road(1, "teren", ts0, 357); o = np.ones(1); out = []
    film = dm.W_FILM, dm.DAMP_WEAR
    if vechi:
        dm.W_FILM, dm.DAMP_WEAR = 0.0, 1.0
    try:
        for k in range(ore * 6):
            pl = 2.0 if k < ploaie_h * 6 else 0.0
            r.step(600.0, ta * o, (ta - dep) * o, u * o, cl * o, sw * o, pl * o, 0 * o, np.zeros(1, bool),
                   fog=np.array([fog and not vechi]))
            out.append(float(r.W[0]))
    finally:
        dm.W_FILM, dm.DAMP_WEAR = film
    return np.array(out), r


def ore_umed(w, ploaie_h):
    return float((w[ploaie_h * 6:] > 0.02).sum()) / 6


def test():
    v = ore_umed(ruleaza(14, 2, 0.1, vechi=True)[0], 2); n = ore_umed(ruleaza(14, 2, 0.1, fog=True)[0], 2)
    print("aer saturat, după ploaie: umed %.1f h înainte, %.1f h acum" % (v, n)); assert v <= 1.5 and n == 12
    s = ore_umed(ruleaza(14, 2, 4.0, u=4.0)[0], 2)
    print("aer uscat (T−Td 4 °C, vânt 4 m/s): umed %.1f h" % s); assert s < 3
    w, r = ruleaza(12, 0, 0.1, fog=True); assert w.max() < 0.1     # ceața fără ploaie nu inventează apă multă
    w, r = ruleaza(12, 2, 0.1, fog=True); assert w.min() >= 0 and w.max() <= dm.OPT["wmax"] + 1e-9
    st = dm.road_state(np.array([8.0]), np.zeros(1), np.zeros(1), np.zeros(1), np.zeros(1), np.zeros(1, bool), None, np.array([True]))
    assert st[0] == 1
    # pelicula rămasă îngheață când carosabilul scade sub 0 °C
    r.T[:] = -3.0; o = np.ones(1)
    for _ in range(6):
        r.step(600.0, -4 * o, -4.1 * o, 1 * o, 0 * o, 0 * o, 0 * o, 0 * o, np.zeros(1, bool), fog=np.array([True]))
    print("după răcire: apă %.2f, gheață %.2f mm" % (r.W[0], r.I[0])); assert r.I[0] > 0.02

    # sub 0 °C nicio stare nu rămâne „umed”: ceață fără apă → risc (2); cu apă → înghețat (3)
    z = np.zeros(6); Ts = np.array([-1.1, -0.3, 0.0, 0.5, 1.5, 3.0]); f = np.ones(6, bool); nu = np.zeros(6, bool)
    assert dm.road_state(Ts, z, z, z, z, nu, f, f).tolist() == [2, 2, 2, 2, 2, 1]
    assert dm.road_state(Ts, z + 0.1, z, z, z, nu, f, f).tolist() == [3, 3, 3, 2, 2, 1]
    assert dm.road_state(Ts, z, z, z, z, nu, nu, nu).tolist() == [0] * 6


if __name__ == "__main__":
    test(); print("OK")
