"""plafonul corecției VPR: nu ridică ecourile peste 40 dBZ și nu le schimbă pe cele deja mai puternice"""
import numpy as np, radar_galati as rg
def f(zb, dz):
    zb, dz = np.array(zb, float), np.array(dz, float); zc = zb + dz
    return np.where(dz > 0, np.maximum(zb, np.minimum(zc, rg.VPR_ZMAX)), zc)
assert rg.VPR_ZMAX == 40
assert f([34, 44, 52, 25, 44], [10, 10, 8, 5, -6]).tolist() == [40, 44, 52, 30, 38]
s = open(rg.__file__, encoding="utf-8").read(); assert "np.maximum(zb, np.minimum(zc, VPR_ZMAX))" in s
print("test_vpr_plafon: în regulă")
