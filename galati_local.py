"""Decupaj de 81 × 55 km din grila radar. Nu interpolăm termene lipsă."""
import json
import os
from pathlib import Path
import numpy as np


def crop(field, i, j):
    a = np.asarray(field)[i-27:i+28, j-40:j+41]
    if a.shape != (55, 81):
        raise ValueError("Grila nu include fereastra Galați")
    return np.where(np.isfinite(a) & (a >= 0), np.rint(a * 100), -1).astype(int).ravel().tolist()


def export(out, frame, state, rate, forecasts):
    i, j = state["gi"], state["gj"]
    layers = {"0": crop(rate, i, j)}
    for minutes, values in forecasts:
        if 0 < minutes <= 180:
            layers[str(minutes)] = crop(values, i, j)
    payload = dict(t=frame["t"], key=frame["key"], why=frame.get("nc_why"),
                   center=state["center"], kx=state["kx"], ky=state["ky"],
                   w=81, h=55, grids=layers)
    dest = Path(out) / "galati.js"
    tmp = dest.with_suffix(".tmp")
    tmp.write_text("window.GL_RADAR=" + json.dumps(payload, allow_nan=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    os.replace(tmp, dest)
