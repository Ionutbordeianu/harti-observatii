# -*- coding: utf-8 -*-
"""
Randare rapida in imagini PNG transparente (RGBA) pentru Leaflet L.imageOverlay:
  - v1_010.png .. v1_120.png          (Radar Nowcast 0-2 h, mm/h)
  - v2_000.png .. v2_360.png          (Hibrid Mezoscalar 0-6 h, mm/h)
  - drum500_000.png .. drum500_720.png (Stare carosabil Galati 500 m, 0-12 h)
"""
import os
import logging
import numpy as np
from PIL import Image

log = logging.getLogger("render_leaflet")

PRECIP_PALETTE = [
    (40.0, (168, 85, 247, 250)),   # #a855f7 - peste 40,0 mm/h (grindina/vijelie)
    (20.0, (239, 68, 68, 245)),    # #ef4444 - 20,0 - 40,0 mm/h (torential)
    (10.0, (234, 179, 8, 240)),    # #eab308 - 10,0 - 20,0 mm/h (aversa)
    (5.0,  (34, 197, 94, 235)),    # #22c55e - 5,0 - 10,0 mm/h
    (2.0,  (37, 99, 235, 225)),    # #2563eb - 2,0 - 5,0 mm/h
    (0.5,  (56, 189, 248, 210)),   # #38bdf8 - 0,5 - 2,0 mm/h (moderat)
    (0.1,  (125, 211, 252, 185)),  # #7dd3fc - 0,1 - 0,5 mm/h (slab)
]

ROAD_RGBA = {
    "dry":  (34, 197, 94, 155),    # #22c55e - Uscat (Ts > 0 C)
    "wet":  (56, 189, 248, 205),   # #38bdf8 - Umed (Ts > 0 C, pelicula apa)
    "warn": (245, 158, 11, 220),   # #f59e0b - Atentie inghet (Ts <= 0 C)
    "ice":  (239, 68, 68, 245),    # #ef4444 - Polei / Gheata pe carosabil
    "snow": (168, 85, 247, 235),   # #a855f7 - Zapada / Troiene
}


def compute_grid_bounds(lat_2d, lon_2d):
    lat = np.asarray(lat_2d, dtype=np.float64)
    lon = np.asarray(lon_2d, dtype=np.float64)
    dlat = abs(float(lat[1, 0] - lat[0, 0])) if lat.shape[0] > 1 else 0.005
    dlon = abs(float(lon[0, 1] - lon[0, 0])) if lon.shape[1] > 1 else 0.006
    return [
        [round(float(np.nanmin(lat)) - 0.5 * dlat, 6), round(float(np.nanmin(lon)) - 0.5 * dlon, 6)],
        [round(float(np.nanmax(lat)) + 0.5 * dlat, 6), round(float(np.nanmax(lon)) + 0.5 * dlon, 6)],
    ]


def _orient_north_up(rgba, lat_2d, lon_2d):
    if lat_2d.shape[0] > 1 and lat_2d[0, 0] < lat_2d[-1, 0]:
        rgba = np.flipud(rgba)
    if lon_2d.shape[1] > 1 and lon_2d[0, 0] > lon_2d[0, -1]:
        rgba = np.fliplr(rgba)
    return rgba


def _save_rgba_atomic(rgba, out_path, replace_fn=None):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    tmp_path = f"{out_path}.{os.getpid()}.tmp"
    img = Image.fromarray(rgba, mode="RGBA")
    with open(tmp_path, "wb") as f:
        img.save(f, format="PNG", compress_level=3)
        f.flush()
        os.fsync(f.fileno())
    if replace_fn is not None:
        replace_fn(tmp_path, out_path)
    else:
        os.replace(tmp_path, out_path)


def precip_to_rgba(rate_2d, lat_2d, lon_2d):
    ny, nx = rate_2d.shape
    rgba = np.zeros((ny, nx, 4), dtype=np.uint8)
    valid = np.isfinite(rate_2d)
    for thresh, color in reversed(PRECIP_PALETTE):
        mask = valid & (rate_2d >= thresh)
        if np.any(mask):
            rgba[mask] = color
    return _orient_north_up(rgba, lat_2d, lon_2d)


def road500_to_rgba(step_dict, lat_2d, lon_2d, domain_mask=None):
    Ts = step_dict["Ts"]
    ny, nx = Ts.shape
    rgba = np.zeros((ny, nx, 4), dtype=np.uint8)
    valid = np.isfinite(Ts)
    if domain_mask is not None:
        valid &= np.asarray(domain_mask, dtype=bool)

    ice = np.nan_to_num(step_dict.get("ice", 0.0), nan=0.0)
    water = np.nan_to_num(step_dict.get("water", 0.0), nan=0.0)
    swe = np.nan_to_num(step_dict.get("swe", 0.0), nan=0.0)
    frz = np.asarray(step_dict.get("frz", False), dtype=bool)

    rgba[valid & (Ts > 0.0) & (water <= 0.05)] = ROAD_RGBA["dry"]
    rgba[valid & (Ts > 0.0) & (water > 0.05)] = ROAD_RGBA["wet"]
    rgba[valid & (Ts <= 0.0)] = ROAD_RGBA["warn"]
    rgba[valid & (frz | (ice > 0.05))] = ROAD_RGBA["ice"]
    rgba[valid & (swe > 0.5)] = ROAD_RGBA["snow"]
    return _orient_north_up(rgba, lat_2d, lon_2d)


def render_all_leaflet_frames(res_3v, road_500m, lat_wide, lon_wide, g500_info, frames_dir, replace_fn=None):
    os.makedirs(frames_dir, exist_ok=True)
    wide_bounds = compute_grid_bounds(lat_wide, lon_wide)

    for lead_min, rate_2d in sorted(res_3v.get("V1_radar_2h", {}).items()):
        rgba = precip_to_rgba(rate_2d, lat_wide, lon_wide)
        _save_rgba_atomic(rgba, os.path.join(frames_dir, f"v1_{int(lead_min):03d}.png"), replace_fn=replace_fn)

    for lead_min, rate_2d in sorted(res_3v.get("V2_hybrid_6h", {}).items()):
        rgba = precip_to_rgba(rate_2d, lat_wide, lon_wide)
        _save_rgba_atomic(rgba, os.path.join(frames_dir, f"v2_{int(lead_min):03d}.png"), replace_fn=replace_fn)

    g5_bounds = None
    if road_500m and g500_info is not None:
        lat5, lon5 = g500_info["lat"], g500_info["lon"]
        g5_bounds = compute_grid_bounds(lat5, lon5)
        dom_mask = g500_info.get("road_mask")
        for lead_min, step_dict in sorted(road_500m.items()):
            rgba = road500_to_rgba(step_dict, lat5, lon5, domain_mask=dom_mask)
            _save_rgba_atomic(rgba, os.path.join(frames_dir, f"drum500_{int(lead_min):03d}.png"), replace_fn=replace_fn)

    return {"wide_bounds": wide_bounds, "g500_bounds": g5_bounds}
