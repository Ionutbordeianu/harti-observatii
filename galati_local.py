"""Observație și prognoză radar la Galați, cu tendință regională separată."""
import json
import os
from pathlib import Path
import numpy as np

RADIUS = 60
SIDE = 2*RADIUS+1
Y, X = np.ogrid[-RADIUS:RADIUS+1, -RADIUS:RADIUS+1]
DISK = X**2+Y**2 <= RADIUS**2


def crop(field, i, j):
    a = np.asarray(field)[i-RADIUS:i+RADIUS+1, j-RADIUS:j+RADIUS+1]
    if a.shape != (SIDE, SIDE):
        raise ValueError("Grila nu include fereastra Galați")
    return np.where(DISK & np.isfinite(a) & (a >= 0), np.rint(a * 100), -1).astype(int).ravel().tolist()


def export(out, frame, state, rate, forecasts, trend=None):
    i, j = state["gi"], state["gj"]
    layers = {"0": crop(rate, i, j)}
    for minutes, values in forecasts:
        if 0 < minutes <= 120 and minutes % 5 == 0:
            layers[str(minutes)] = crop(values, i, j)
    payload = dict(t=frame["t"], key=frame["key"], why=frame.get("nc_why"),
                   center=state["center"], kx=state["kx"], ky=state["ky"],
                   w=SIDE, h=SIDE, grids=layers, trend=trend or {},
                   region=dict(i=i, j=j, w=rate.shape[1], h=rate.shape[0]))
    dest = Path(out) / "galati.js"
    tmp = dest.with_suffix(".tmp")
    tmp.write_text("window.GL_RADAR=" + json.dumps(payload, allow_nan=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    os.replace(tmp, dest)
