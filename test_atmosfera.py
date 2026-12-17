import unittest
import numpy as np
from instabilitate import convergence
import conv_fizica as cf


class Atmosfera(unittest.TestCase):
    def test_convergenta(self):
        lat=np.array([44,45,46])
        lon=np.array([23,24,25])
        x=np.deg2rad(lon)[None,:]*6371000*np.cos(np.deg2rad(lat))[:,None]
        np.testing.assert_allclose(convergence(-x*1e-5,0*x,lat,lon),1)
        np.testing.assert_allclose(convergence(x*1e-5,0*x,lat,lon),-1)

    def test_profil(self):
        p=np.arange(1000,99,-50)
        z=-8200*np.log(p/1013)
        T=np.maximum(290-0.006*z,200)
        pair=lambda v: np.broadcast_to(v[:,None],(len(p),2))
        a=np.array([1013.,800.])
        profiles=cf.build_profiles(a,np.array([290.,278.]),np.array([285.,273.]),
                                  np.array([0.,1900.]),0*a,0*a,p,pair(T),pair(T-5),pair(z),pair(z*0),pair(z*0))
        out=cf.compute(profiles)
        for k in ('rh850','rh700','rh500'):
            self.assertTrue(0<out[k][0]<100)
        self.assertTrue(np.isnan(out['rh850'][1]))
        self.assertTrue(np.isfinite(out['rh700'][1]))
