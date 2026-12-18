# -*- coding: utf-8 -*-
import os
import numpy as np
from PIL import Image

PRECIP_PALETTE = [
    (40.0, (168, 85, 247, 250)),
    (20.0, (239, 68, 68, 245)),
    (10.0, (234, 179, 8, 240)),
    (5.0,  (34, 197, 94, 235)),
    (2.0,  (37, 99, 235, 225)),
    (0.5,  (56, 189, 248, 210)),
    (0.1,  (125, 211, 252, 185)),
]

ROAD_RGBA = {
    "dry":  (34, 197, 94, 155),
    "wet":  (56, 189, 248, 205),
    "warn": (245, 158, 11, 220),
    "ice":  (239, 68, 68, 245),
    "snow": (168, 85, 247, 235),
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

def render_precip_frames(frames, lat_2d, lon_2d, frames_dir, prefix, leads=None, replace_fn=None):
    os.makedirs(frames_dir, exist_ok=True)
    selected = sorted(frames) if leads is None else [lead for lead in leads if lead in frames]
    saved = []
    for lead_min in selected:
        rgba = precip_to_rgba(np.asarray(frames[lead_min]), lat_2d, lon_2d)
        path = os.path.join(frames_dir, f"{prefix}_{int(lead_min):03d}.png")
        _save_rgba_atomic(rgba, path, replace_fn=replace_fn)
        saved.append(int(lead_min))
    return saved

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
    render_precip_frames(res_3v.get("V1_radar_2h", {}), lat_wide, lon_wide, frames_dir, "v1", replace_fn=replace_fn)
    render_precip_frames(res_3v.get("V2_hybrid_6h", {}), lat_wide, lon_wide, frames_dir, "v2", replace_fn=replace_fn)
    render_precip_frames(res_3v.get("V3_synoptic_12h", {}), lat_wide, lon_wide, frames_dir, "v3", replace_fn=replace_fn)
    g5_bounds = None
    if road_500m and g500_info is not None:
        lat5, lon5 = g500_info["lat"], g500_info["lon"]
        g5_bounds = compute_grid_bounds(lat5, lon5)
        dom_mask = g500_info.get("road_mask")
        for lead_min, step_dict in sorted(road_500m.items()):
            rgba = road500_to_rgba(step_dict, lat5, lon5, domain_mask=dom_mask)
            _save_rgba_atomic(rgba, os.path.join(frames_dir, f"drum500_{int(lead_min):03d}.png"), replace_fn=replace_fn)
    return {"wide_bounds": wide_bounds, "g500_bounds": g5_bounds}

def auto_render_from_locals(ns):
    res_3v = ns.get("res_3v")
    if not isinstance(res_3v, dict):
        for v in ns.values():
            if isinstance(v, dict) and ("V1_radar_2h" in v or "V2_hybrid_6h" in v):
                res_3v = v
                break
    if not isinstance(res_3v, dict):
        return None
    road_500m = ns.get("road_500m")
    lat_wide = ns.get("GL") if ns.get("GL") is not None else ns.get("lat_wide")
    lon_wide = ns.get("GO") if ns.get("GO") is not None else ns.get("lon_wide")
    if lat_wide is None or lon_wide is None:
        return None
    g500_info = ns.get("g500_info")
    if g500_info is None and "_load_g500" in ns and callable(ns["_load_g500"]):
        try:
            g500_info = ns["_load_g500"]()
        except Exception:
            g500_info = None
    out_dir = ns.get("out_dir") or ns.get("OUT_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "_cloud", "harti-observatii", "drumuri")
    replace_fn = ns.get("put") if callable(ns.get("put")) else None
    frames_dir = os.path.join(out_dir, "frames")
    info = render_all_leaflet_frames(
        res_3v=res_3v,
        road_500m=road_500m,
        lat_wide=lat_wide,
        lon_wide=lon_wide,
        g500_info=g500_info,
        frames_dir=frames_dir,
        replace_fn=replace_fn,
    )
    g5_meta = ns.get("grid_500m_meta")
    if isinstance(g5_meta, dict) and info.get("g500_bounds") is not None:
        g5_meta["bounds"] = info["g500_bounds"]
    return info
