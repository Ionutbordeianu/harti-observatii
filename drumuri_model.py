# -*- coding: utf-8 -*-
"""Model de bilanț energetic al carosabilului, după principiile modelului METRo (Crevier & Delage 2001,
   J. Appl. Meteor. 40, 2026–2037) și ale modelului danez de drum (Sass 1992, 1997):
   - conducția căldurii pe verticală în straturile drumului (implicit, Euler înapoi, algoritmul Thomas vectorizat);
   - la suprafață: radiația solară (Kasten & Czeplak 1980 pentru nori), radiația infraroșie a atmosferei
     (Brutsaert 1975, cu nori după Crawford & Duchon 1999), emisia drumului, fluxurile turbulente de căldură
     sensibilă și latentă (Monin-Obukhov ca în RoadSurf, Karsisto et al. 2016/2024), căldura precipitațiilor, căldura din trafic;
   - rezervoarele de pe carosabil (mm apă echivalentă): apă, gheață, zăpadă; înghețarea / topirea cu căldura latentă,
     evaporarea / sublimarea, roua și bruma (depunere când suprafața e sub punctul de rouă);
   - două construcții: drum pe teren (asfalt 10 cm, fundație de piatră spartă, pământ până la 2 m, temperatura de
     la 2 m din climatologie) și pod (asfalt 7 cm peste o placă de beton de 25 cm, aer dedesubt).
   - uzura de trafic a zăpezii (55,6% devine gheață bătătorită), a gheții, a brumei și a apei (RoadSurf 1.1).
   Toate mărimile sunt vectori pe puncte (celule de grilă). Modelul descrie un drum netratat (fără sare)."""
import math
import numpy as np

SIG = 5.670e-8
LV, LS, LF = 2.501e6, 2.834e6, 0.334e6
RHO_A, CP_A = 1.25, 1005.0
KARM = 0.4
HMIN = 4.0                       # W/m2/K
# variante de formulare (verificate pe setul FMI „RoadSurf library evaluation study dataset”, Karsisto 2023,
# 61 de stații rutiere finlandeze, decembrie 2022, 163 421 de perechi model–măsurătoare):
#   flux "mo": Monin-Obukhov ca în RoadSurf 1.1 (zm 0,4 m, zh 0,001 m)  — RMSE 2,25 → 1,85 °C
#   traffic: căldura din trafic 10 W/m2 ziua, 5 W/m2 noaptea (RoadSurf)   — împreună cu "mo": 1,67 °C
#   wear "full": uzura de trafic a zăpezii, gheții, brumei și apei (RoadSurf, Cond.f90) — 1,65 °C
#   le_cap 30: rezistența pentru vapori ≤ 30 s/m (RoadSurf, BoundaryLayer.f90) — 1,59 °C; roua și bruma se formează și pe vânt calm
OPT = dict(flux="mo", alb=0.08, wmax=0.5, wear="full", traffic=10.0, tdeep=None, hmin=4.0, le_cap=30.0)


# Uzura apei de către trafic, cu limitele din RoadSurf 1.1 (Storage.f90, WaterStorage; manualul, tabelul parametrilor:
# MaxPormms 1 mm, WWearLim = 0,1, WWetLim = 0,9, DampWearF = 0,5): sub 0,9 mm uzura e la jumătate, iar sub 0,1 mm
# traficul nu mai scoate apa; pelicula aceasta dispare numai prin evaporare. 23.12.2026: limitele lipseau, de aceea
# după ploaie carosabilul ieșea „uscat” în mai puțin de o oră și în aer saturat (observație de teren Galați–Liești:
# ceață densă, carosabil ud și alunecos, harta arăta „uscat”). În ceață pelicula nici nu se evaporă (aerul e saturat,
# iar modelul are carosabilul cu 1–2 °C mai cald decât aerul și ar usca-o).
W_FILM, W_WETLIM, DAMP_WEAR = 0.1, 0.9, 0.5


def layers(kind):
    """grosimi (m), conductivitate (W/m/K), capacitate volumică (J/m3/K) pe straturi"""
    if kind == "pod":
        dz = [0.005, 0.01, 0.015, 0.02, 0.02] + [0.025] * 10        # 0,07 asfalt + 0,25 beton (total 0,32)
        z = np.cumsum(dz)
        lam = np.where(z <= 0.07, 1.0, 1.7); cap = np.where(z <= 0.07, 1.9e6, 2.1e6)
    else:
        dz = [0.005, 0.01, 0.015, 0.02, 0.025, 0.025, 0.05, 0.05, 0.1, 0.1, 0.15, 0.2, 0.25, 0.3, 0.3, 0.4]
        z = np.cumsum(dz)                                                 # până la 2,0 m
        lam = np.where(z <= 0.10, 1.0, np.where(z <= 0.45, 1.6, 1.3))
        cap = np.where(z <= 0.10, 1.9e6, np.where(z <= 0.45, 2.0e6, 2.4e6))
    return np.array(dz), lam.astype(float), cap.astype(float)


def t_deep(doy):
    """temperatura solului la ~2 m (°C), climatologie pentru câmpia Dunării de Jos (amplitudine 8,5 °C,
       maxim la sfârșitul lui august)"""
    return 12.5 + 8.5 * math.cos(2 * math.pi * (doy - 238) / 365.0)


def esat(t, ice=False):
    """presiunea de saturație (hPa), Magnus (Alduchov & Eskridge 1996)"""
    return np.where(ice, 6.1121 * np.exp(22.587 * t / (t + 273.86)), 6.1094 * np.exp(17.625 * t / (t + 243.04)))


def qsat(t, p=1013.0, ice=False):
    e = esat(t, ice)
    return 0.622 * e / (p - 0.378 * e)


def solar_cos(lat, lon, t):
    """cosinusul unghiului zenital (t în UTC, datetime)"""
    doy = t.timetuple().tm_yday
    g = 2 * math.pi / 365.0 * (doy - 1 + (t.hour - 12 + t.minute / 60.0) / 24.0)
    dec = (0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
           + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g))
    eqt = 229.18 * (0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g) - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g))
    tst = t.hour * 60 + t.minute + eqt + 4 * lon
    ha = np.radians(tst / 4.0 - 180.0)
    la = np.radians(lat)
    return np.clip(np.sin(la) * math.sin(dec) + np.cos(la) * math.cos(dec) * np.cos(ha), 0, 1)


class Road:
    """starea modelului pentru n puncte, o construcție (teren / pod)"""

    def __init__(self, n, kind, t_init, doy):
        self.kind = kind
        self.dz, self.lam, self.cap = layers(kind)
        nl = self.dz.size
        self.T = np.repeat(np.asarray(t_init, float)[:, None], nl, 1) if np.ndim(t_init) else np.full((n, nl), float(t_init))
        if kind != "pod":                       # profil inițial: de la aer spre temperatura de adâncime
            z = np.cumsum(self.dz) - self.dz / 2
            td = t_deep(doy)
            w = np.clip(z / 2.0, 0, 1)[None, :]
            self.T = self.T * (1 - w) + td * w
        self.W = np.zeros(n); self.I = np.zeros(n); self.S = np.zeros(n)     # mm apă echivalentă
        self.frost = np.zeros(n)                                              # gheață depusă (brumă) din I
        self.doy = doy

    def state_dict(self):
        return {"T": self.T.astype(np.float32), "W": self.W.astype(np.float32), "I": self.I.astype(np.float32),
                "S": self.S.astype(np.float32), "frost": self.frost.astype(np.float32)}

    def load(self, d):
        self.T = d["T"].astype(float); self.W = d["W"].astype(float); self.I = d["I"].astype(float)
        self.S = d["S"].astype(float); self.frost = d["frost"].astype(float)

    @property
    def Ts(self):
        return self.T[:, 0]

    def step(self, dt, ta, td, u, cloud, sw_cs, rain, snow, frz, p=1013.0, sw_in=None, lw_in=None, day=True, fogdep=None, fog=None):
        """un pas de dt secunde. ta, td (°C), u vânt la 10 m (m/s), cloud 0–1, sw_cs radiația solară la cer senin
           (W/m2), rain/snow (mm/h ploaie/zăpadă), frz (bool: ploaia cade suprapusă, adică ploaie care îngheață)"""
        n = ta.size
        Ts = self.T[:, 0].copy()
        # radiația
        snowcov = self.S > 0.5
        alb = np.where(snowcov, 0.6, np.where(self.I > 0.1, 0.3, OPT['alb']))
        sw = (sw_cs * (1 - 0.75 * np.clip(cloud, 0, 1) ** 3.4) if sw_in is None else sw_in) * (1 - alb)
        ea = esat(td)
        tak = ta + 273.15
        e_clr = 1.24 * (ea / tak) ** (1.0 / 7.0)
        eps_a = e_clr * (1 - cloud) + cloud
        lwd = eps_a * SIG * tak ** 4 if lw_in is None else lw_in
        ue = np.maximum(u, 1.0)
        if OPT["flux"] in ("louis", "louis_h"):
            z, z0 = 10.0, 0.01
            cn = (KARM / math.log(z / z0)) ** 2
            rib = 9.81 * z * (ta - Ts) / (tak * ue ** 2)
            rp = np.maximum(rib, 0.0); rn = np.minimum(rib, 0.0)
            if OPT["flux"] == "louis":
                fst = np.where(rib > 0, 1.0 / (1 + 10 * rp / np.sqrt(1 + 5 * rp)), 1 - 10 * rn / (1 + 75 * cn * np.sqrt(z / z0 * np.abs(rn))))
            else:   # funcțiile Louis (1979) pentru căldură
                fst = np.where(rib > 0, 1.0 / (1 + 15 * rp * np.sqrt(1 + 5 * rp)), 1 - 15 * rn / (1 + 75 * cn * np.sqrt(z / z0 * np.abs(rn))))
            ch = cn * np.clip(fst, 0.05, 3.0)
        else:       # Monin-Obukhov ca în RoadSurf (zm 0,4 m, zh 0,001 m, vânt la 10 m, temperatură la 2 m)
            zw, zt, zm, zh = 10.0, 2.0, 0.4, 0.001
            lm = math.log((zw + zm) / zm); lc = math.log((zw + zh) / zh)
            psim = np.zeros(n); psih = np.zeros(n)
            for _ in range(8):
                us = KARM * ue / (lm + psim)
                g = RHO_A * CP_A * KARM * us / (lc + psih)
                stab = np.minimum(-KARM * zt * 9.81 * g * (Ts - ta) / (RHO_A * CP_A * tak * us ** 3), 1.0)
                psih = np.where(stab > 0, 4.7 * stab, -2.0 * np.log((1.0 + np.sqrt(np.maximum(1.0 - 16.0 * stab, 1.0))) / 2.0))
                psim = np.where(stab > 0, psih, 0.6 * psih)
            ch = g / (RHO_A * CP_A * ue)
        ch = np.maximum(ch, OPT["hmin"] / (RHO_A * CP_A * ue))
        hcoef = RHO_A * CP_A * ch * ue                             # W/m2/K
        wet = (self.W > 0.01) | (self.I > 0.01) | (self.S > 0.01)
        icy = (self.I > 0.01) | (self.S > 0.01)
        qa = qsat(td, p)
        # liniarizare în jurul lui Ts: flux net spre drum F(Ts) = A − B·Ts
        eps_s = 0.95
        lw_up0 = eps_s * SIG * (Ts + 273.15) ** 4
        dlw = 4 * eps_s * SIG * (Ts + 273.15) ** 3
        qs0 = qsat(Ts, p, ice=icy | (Ts < 0))
        dq = (qsat(Ts + 0.1, p, ice=icy | (Ts < 0)) - qs0) / 0.1
        Lx = np.where(icy | (Ts < 0), LS, LV)
        ce = ch * ue                                              # viteza de schimb pentru vapori (m/s)
        if OPT.get("le_cap"):                                     # RoadSurf: rezistența aerodinamică pentru vapori ≤ 30 s/m
            ce = np.maximum(ce, 1.0 / OPT["le_cap"])
        le0 = RHO_A * Lx * ce * (qs0 - qa)                        # pozitiv = evaporare (pierdere)
        # evaporarea doar cât e apă / gheață; condensarea (rouă/brumă) oricând suprafața e sub punctul de rouă
        evap_ok = wet | (le0 < 0)
        le0 = np.where(evap_ok, le0, 0.0); dle = np.where(evap_ok, RHO_A * Lx * ce * dq, 0.0)
        # căldura precipitațiilor (picături / fulgi la temperatura umedă ≈ aerului)
        hp = (rain * 4186.0 + snow * 2100.0) / 3600.0 * (ta - Ts)
        F0 = sw + eps_s * lwd - lw_up0 - hcoef * (Ts - ta) - le0 + hp + OPT['traffic'] * (1.0 if day else 0.5)
        dF = -(dlw + hcoef + dle)                                  # dF/dTs
        # conducție implicită: stratul 0 primește F0 + dF·(Ts_nou − Ts)
        dz, lam, cap = self.dz, self.lam, self.cap
        nl = dz.size
        kint = 2 * lam[:-1] * lam[1:] / (lam[:-1] * dz[1:] + lam[1:] * dz[:-1])   # conductanță între straturi (W/m2/K)
        C = cap * dz / dt                                                         # J/m2/K / s
        a = np.zeros((n, nl)); b = np.zeros((n, nl)); c = np.zeros((n, nl)); d = np.zeros((n, nl))
        b[:] = C[None, :]
        d[:] = C[None, :] * self.T
        b[:, :-1] += kint[None, :]; c[:, :-1] = -kint[None, :]
        b[:, 1:] += kint[None, :]; a[:, 1:] = -kint[None, :]
        b[:, 0] += -dF; d[:, 0] += F0 - dF * Ts
        if self.kind == "pod":                                  # fața de jos: aer (convecție + radiație spre sol ≈ aer)
            hb = 6.0 + 4 * 0.95 * SIG * (ta + 273.15) ** 3
            b[:, -1] += hb; d[:, -1] += hb * ta
        else:                                                    # jos: temperatura de adâncime (la 2 m)
            kb = lam[-1] / (dz[-1] / 2)
            b[:, -1] += kb; d[:, -1] += kb * (t_deep(self.doy) if OPT['tdeep'] is None else OPT['tdeep'])
        # Thomas
        cp_ = np.zeros((n, nl)); dp_ = np.zeros((n, nl))
        cp_[:, 0] = c[:, 0] / b[:, 0]; dp_[:, 0] = d[:, 0] / b[:, 0]
        for i in range(1, nl):
            m = b[:, i] - a[:, i] * cp_[:, i - 1]
            cp_[:, i] = c[:, i] / m
            dp_[:, i] = (d[:, i] - a[:, i] * dp_[:, i - 1]) / m
        Tn = np.zeros((n, nl)); Tn[:, -1] = dp_[:, -1]
        for i in range(nl - 2, -1, -1):
            Tn[:, i] = dp_[:, i] - cp_[:, i] * Tn[:, i + 1]
        # bilanțul de masă pe carosabil (mm = kg/m2)
        LE = le0 + dle * (Tn[:, 0] - Ts)
        flux = LE / Lx * dt                                     # kg/m2 pierduți (+) sau depuși (−)
        cold = Tn[:, 0] <= 0.0
        dep = np.maximum(-flux, 0.0); loss = np.maximum(flux, 0.0)
        self.I += np.where(cold, dep, 0.0); self.frost += np.where(cold, dep, 0.0)
        self.W += np.where(cold, 0.0, dep)
        # pierderile: întâi apa, apoi gheața, apoi zăpada
        if fog is not None:                                       # în ceață pelicula rămasă nu se usucă (vezi W_FILM)
            keep = np.where(np.asarray(fog, bool), np.minimum(self.W, W_FILM), 0.0)
            loss = np.where(keep > 0, np.minimum(loss, self.W - keep), loss)
        for res in ("W", "I", "S"):
            v = getattr(self, res); take = np.minimum(v, loss); setattr(self, res, v - take); loss = loss - take
        self.frost = np.minimum(self.frost, self.I)
        h = dt / 3600.0
        self.W += rain * h
        if fogdep is not None:                                   # apa depusă din ceață (îngheață mai jos, sub 0 °C)
            self.W += np.maximum(np.nan_to_num(fogdep), 0.0) * h
        self.S += snow * h
        # schimbările de fază, cu căldura latentă (stratul de suprafață: C0 = cap·dz)
        C0 = cap[0] * dz[0]
        # înghețarea apei când suprafața e sub 0 °C
        frz_pot = np.where(Tn[:, 0] < 0, -Tn[:, 0] * C0 / LF, 0.0)           # kg/m2 care pot îngheța
        fr = np.minimum(self.W, frz_pot)
        self.W -= fr; self.I += fr; Tn[:, 0] += fr * LF / C0
        # topirea gheții și a zăpezii când suprafața e peste 0 °C
        mlt_pot = np.where(Tn[:, 0] > 0, Tn[:, 0] * C0 / LF, 0.0)
        for res in ("I", "S"):
            v = getattr(self, res); mm = np.minimum(v, mlt_pot); setattr(self, res, v - mm); self.W += mm
            Tn[:, 0] -= mm * LF / C0; mlt_pot -= mm
        self.frost = np.minimum(self.frost, self.I)
        # scurgerea: pe carosabil rămân cel mult 0,5 mm de apă (pantă, trafic)
        self.W = np.minimum(self.W, OPT['wmax'])
        # zăpada se tasează / e împrăștiată de trafic: pierdere lentă de 2%/h peste 1 mm (fără trafic intens, lent)
        if OPT["wear"]:   # uzura de trafic ca în RoadSurf 1.1 (Cond.f90, pe oră)
            ws = np.minimum(self.S, np.where(self.S < 0.2, 3.0, 1.0) * np.maximum(0.45 * self.S, 0.01) * h)
            self.S -= ws; self.I += np.where(Tn[:, 0] <= 0, 0.556 * ws, 0.0); self.W += np.where(Tn[:, 0] > 0, 0.556 * ws, 0.0)
            fw = np.minimum(self.frost, np.maximum(1.16 * self.frost, 0.01) * h)
            iw = np.minimum(self.I - fw, np.maximum(0.319 * (self.I - self.frost), 0.01) * h).clip(0)
            self.I -= fw + iw; self.frost -= fw
            if OPT["wear"] == "full":
                rate = np.maximum(1.45 * self.W, 0.6) * np.where(self.W > W_WETLIM, 1.0, DAMP_WEAR)
                self.W -= np.minimum(np.maximum(self.W - W_FILM, 0.0), rate * h)
            else:
                self.W -= 0.145 * self.W * h
            self.frost = np.clip(self.frost, 0, self.I)
        else:
            self.S = np.maximum(self.S - np.where(self.S > 1, 0.02 * self.S * h, 0.0), 0.0)
        self.T = Tn
        return Tn[:, 0]


# ---------------- starea carosabilului ----------------
STARI = ["uscat", "umed", "umed, alunecos, risc de îngheț (sub +1 °C; cu ceață / burniță sub +2 °C)", "carosabil înghețat / gheață",
         "brumă (gheață depusă)", "polei (ploaie care îngheață)", "zăpadă topită / lapoviță pe carosabil", "zăpadă depusă"]
STARI_COL = ["#b9b9b9", "#4f8fe8", "#f2c200", "#ff6a00", "#9b3fc4", "#e0007a", "#22b5a6", "#0b2f8a"]


def road_state(Ts, W, I, S, frost, frz_now, wsrc=None, rain_now=None):
    """wsrc: ceață sau burniță în acel moment (carosabil umed și alunecos până la +2 °C, AND 525-2013 §4.1.1–4.1.2);
       rain_now: plouă / burnițează acum (carosabilul e umed cât cade apă, chiar dacă traficul o îndepărtează repede)"""
    st = np.zeros(Ts.shape, np.uint8)
    wet = W > 0.02
    if rain_now is not None:
        wet = wet | np.asarray(rain_now, bool)
    st[wet] = 1
    st[wet & (Ts <= 1.0) & (Ts > 0.0)] = 2
    if wsrc is not None:
        st[wet & (Ts <= 2.0) & (Ts > 0.0) & np.asarray(wsrc, bool)] = 2
    # umed numai din ceață sau precipitație de moment (fără apă calculată pe carosabil), la ≤ 0 °C: risc de îngheț, nu
    # „umed” (23.12.2026: Ditrău și Toplița apăreau „umed” la −0,3…−1,1 °C)
    st[wet & (Ts <= 0.0)] = 2
    st[((I > 0.02) | ((W > 0.02) & (Ts <= 0.0)))] = 3
    st[(I > 0.02) & (frost >= 0.5 * I) & (st == 3)] = 4
    st[(S > 0.05) & (Ts > 0.0)] = 6
    st[frz_now & (Ts <= 0.0)] = 5
    st[(S >= 1.0) & (Ts <= 0.5)] = 7                     # ≥ 1 mm apă ≈ 1 cm zăpadă proaspătă
    return st


RECOM = ["fără intervenție", "monitorizare (carosabil umed sub +4 °C)", "sare preventiv", "sare / material antiderapant (sub −7 °C: clorură de calciu)",
         "plug + sare"]
RECOM_COL = ["#00000000", "#9fd0ff", "#ffd24d", "#ff7a1a", "#d0302a"]
