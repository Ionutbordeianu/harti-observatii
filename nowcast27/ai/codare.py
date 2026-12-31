"""Scrierea unui câmp prognozat (reauditul 8252131797): mm/h × 100, uint16. 65535 = fără prognoză. NaN nu devine niciodată ploaie zero, iar infinitul nu devine 600 mm/h."""
import numpy as np
LIPSA = 65535; MAXIM = 600.
class Nevalid(ValueError): """ieșirea rețelei nu este un câmp de ploaie: emiterea se declară nevalidă, nu se repară"""
def cod(a, lipsa_permisa=False):
    a = np.asarray(a, np.float64); n = np.isnan(a)
    if np.isinf(a).any(): raise Nevalid("%d valori infinite" % np.isinf(a).sum())
    if n.any() and not lipsa_permisa: raise Nevalid("%d valori NaN" % n.sum())
    if (a[~n] > MAXIM).any(): raise Nevalid("%d valori peste %d mm/h, maxim %.0f" % ((a[~n] > MAXIM).sum(), MAXIM, a[~n].max()))
    return np.where(n, LIPSA, np.round(np.maximum(np.where(n, 0, a), 0) * 100)).astype(np.uint16)
def taiata(c):
    """ieșire arhivată cu vechea scriere, unde infinitul sau peste 600 mm/h s-a tăiat la 60000: după regula din protocol, emiterea este nevalidă"""
    return bool(((np.asarray(c) >= 60000) & (np.asarray(c) != LIPSA)).any())
def decod(c): return np.where(c == LIPSA, np.nan, c / 100.).astype(np.float32)
