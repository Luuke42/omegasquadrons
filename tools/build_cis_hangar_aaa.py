# Build Film-Reference AAA Star Wars CIS Separatist Dreadnought Hangar Bay GLB
# Inspired by Episode III Invisible Hand / Providence-class Dreadnought & TCW
# Target: Blender 5.3.1 -> Godot 4 glTF 2.0 (GLB) for Omega Squadrons
#
# Exports:
#   C:\Users\roese\Documents\godot-squadrons\assets\hangars\cis_separatist_hangar.glb
#   C:\Users\roese\Documents\godot-squadrons\assets\hangars\textures\cis_*.jpg
#
# Coordinate convention (identical to build_hangars_v090.py):
#   Godot (gx, gy, gz)  <->  Blender (bx = gx, by = -gz, bz = gy)
#   - Flat deck strictly at gy = 0.0 (bz = 0.0)
#   - Deck extents: X = -33.0..+33.0, Z = -40.5..+37.5
#   - Open -Z space bay mouth at gz = -40.5 (48m x 17.5m, containment shield at (0, 8.8, -40.2))
#   - Enclosed back bulkhead at gz = +37.0
#   - Hero landing pad at (1.8, 0.0, 3.5), P2 splitscreen pad at (8.8, 0.0, 2.4)
#   - Strict clear zone: X -19..+19, Y 0.05..14.0, Z -41..+24
#     (also satisfies build_hangars_v090.py stricter X -22..+22, Y 0.1..16.0, Z -41.5..+28.0)
#
# Strictly 7-bit ASCII.

import json
import math
import os
import struct
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from PIL import Image

ROOT_DIR = r"C:\Users\roese\Documents\godot-squadrons"
HANGAR_DIR = os.path.join(ROOT_DIR, "assets", "hangars")
TEX_DIR = os.path.join(HANGAR_DIR, "textures")
OUT_GLB = os.path.join(HANGAR_DIR, "cis_separatist_hangar.glb")
VERIFY_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\cis_hangar_v273"
)

os.makedirs(HANGAR_DIR, exist_ok=True)
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(VERIFY_DIR, exist_ok=True)

# Deck extents in Godot world meters (matching build_hangars_v090.py)
DECK_X_MIN = -33.0
DECK_X_MAX = 33.0
DECK_GZ_MIN = -40.5
DECK_GZ_MAX = 37.5

HERO_PAD_X = 1.8
HERO_PAD_Z = 3.5
P2_PAD_X = 8.8
P2_PAD_Z = 2.4


def g2b(gx, gy, gz):
    return Vector((gx, -gz, gy))


def clamp01(arr):
    return np.clip(arr, 0.0, 1.0)


def save_jpg_rgb(path, arr_float, quality=92, subsampling=2):
    u8 = np.clip(arr_float * 255.0 + 0.5, 0, 255).astype(np.uint8)
    img = Image.fromarray(u8, mode="RGB")
    img.save(path, format="JPEG", quality=quality, optimize=True, subsampling=subsampling)
    return path


def save_jpg_gray(path, arr_float, quality=90):
    u8 = np.clip(arr_float * 255.0 + 0.5, 0, 255).astype(np.uint8)
    rgb = np.stack([u8, u8, u8], axis=-1)
    img = Image.fromarray(rgb, mode="RGB")
    img.save(path, format="JPEG", quality=quality, optimize=True, subsampling=2)
    return path


# ==============================================================================
# PROCEDURAL NOISE & HEXAGONAL / PANEL PATTERN GENERATORS
# ==============================================================================
def tileable_value_noise(h, w, gh, gw, seed):
    rng = np.random.default_rng(seed)
    grid = rng.random((gh, gw), dtype=np.float32)
    yy = np.linspace(0.0, gh, h, endpoint=False, dtype=np.float32)
    xx = np.linspace(0.0, gw, w, endpoint=False, dtype=np.float32)
    y0 = np.floor(yy).astype(np.int32) % gh
    x0 = np.floor(xx).astype(np.int32) % gw
    y1 = (y0 + 1) % gh
    x1 = (x0 + 1) % gw
    fy = yy - np.floor(yy)
    fx = xx - np.floor(xx)
    fy = fy * fy * (3.0 - 2.0 * fy)
    fx = fx * fx * (3.0 - 2.0 * fx)
    v00 = grid[np.ix_(y0, x0)]
    v10 = grid[np.ix_(y0, x1)]
    v01 = grid[np.ix_(y1, x0)]
    v11 = grid[np.ix_(y1, x1)]
    top = v00 * (1.0 - fx[None, :]) + v10 * fx[None, :]
    bot = v01 * (1.0 - fx[None, :]) + v11 * fx[None, :]
    return top * (1.0 - fy[:, None]) + bot * fy[:, None]


def fbm_tileable(h, w, base_g, octaves, seed):
    acc = np.zeros((h, w), dtype=np.float32)
    amp = 0.5
    norm = 0.0
    for i in range(octaves):
        g = base_g * (2 ** i)
        if g > min(h, w):
            break
        acc += tileable_value_noise(h, w, g, g, seed + i * 37) * amp
        norm += amp
        amp *= 0.5
    return acc / max(norm, 1e-6)


def height_to_normal(height_map, strength=3.2):
    dx = (np.roll(height_map, -1, axis=1) - np.roll(height_map, 1, axis=1)) * strength
    dy = (np.roll(height_map, 1, axis=0) - np.roll(height_map, -1, axis=0)) * strength
    nx = -dx
    ny = -dy
    nz = np.ones_like(height_map)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    rgb = np.stack([nx * inv * 0.5 + 0.5, ny * inv * 0.5 + 0.5, nz * inv * 0.5 + 0.5], axis=-1)
    return clamp01(rgb)


def deck_world_grids(h, w):
    u = np.linspace(0.0, 1.0, w, endpoint=False, dtype=np.float32) + 0.5 / w
    v_top = np.linspace(0.0, 1.0, h, endpoint=False, dtype=np.float32) + 0.5 / h
    gx = DECK_X_MIN + u[None, :] * (DECK_X_MAX - DECK_X_MIN)
    gz = DECK_GZ_MIN + v_top[:, None] * (DECK_GZ_MAX - DECK_GZ_MIN)
    return np.broadcast_to(gx, (h, w)).copy(), np.broadcast_to(gz, (h, w)).copy()


def hex_metric(gx, gz, cx, cz):
    """Flat-top regular hexagon distance (apothem metric) centered at (cx, cz)."""
    ax = np.abs(gx - cx)
    az = np.abs(gz - cz)
    return np.maximum(az, ax * 0.8660254 + az * 0.5)


def hex_ring_mask(gx, gz, cx, cz, r_in, r_out):
    d = hex_metric(gx, gz, cx, cz)
    return (d >= r_in) & (d <= r_out)


def oct_metric(gx, gz, cx, cz):
    ax = np.abs(gx - cx)
    az = np.abs(gz - cz)
    return np.maximum(np.maximum(ax, az), (ax + az) * 0.70710678)


def rect_fill_mask(gx, gz, x0, x1, z0, z1):
    return (gx >= x0) & (gx <= x1) & (gz >= z0) & (gz <= z1)


def make_hex_tile_grid(gx, gz, hex_r=2.1, seam_w=0.055, seed=811):
    """Exact analytical flat-top hexagonal tile grid in world meters."""
    s3 = 1.7320508
    qf = (2.0 / 3.0) * gx / hex_r
    rf = (-gx / 3.0 + (s3 / 3.0) * gz) / hex_r
    sf = -qf - rf

    qi = np.round(qf)
    ri = np.round(rf)
    si = np.round(sf)

    dq = np.abs(qi - qf)
    dr = np.abs(ri - rf)
    ds = np.abs(si - sf)

    c_q = (dq > dr) & (dq > ds)
    c_r = (~c_q) & (dr > ds)
    qi = np.where(c_q, -ri - si, qi)
    ri = np.where(c_r, -qi - si, ri)

    cx = hex_r * 1.5 * qi
    cz = hex_r * s3 * (ri + 0.5 * qi)
    lx = np.abs(gx - cx)
    lz = np.abs(gz - cz)
    apothem = hex_r * (s3 * 0.5)
    hd = np.maximum(lz, lx * (s3 * 0.5) + lz * 0.5)
    edge_dist = np.maximum(apothem - hd, 0.0)
    seam = np.clip(1.0 - edge_dist / seam_w, 0.0, 1.0)
    # Inner subtle recessed hexagonal inlay groove inside each hex tile
    inner_groove = np.clip(1.0 - np.abs(edge_dist - 0.24) / 0.028, 0.0, 1.0) * 0.45

    q64 = qi.astype(np.int64)
    r64 = ri.astype(np.int64)
    hval = ((q64 * 73856093) ^ (r64 * 19349663) ^ np.int64(seed * 2654435761)) & 0xFFFF
    tint = (hval.astype(np.float32) / 65535.0) - 0.5
    # Center bolt recess
    bolt = (np.sqrt(lx * lx + lz * lz) < 0.065).astype(np.float32)
    return seam, inner_groove, tint, bolt


def make_panel_grid(gx, gz, pw, pl, seam_w=0.055, stagger=0.5, seed=907):
    row_id = np.floor(gz / pl).astype(np.int32)
    gx_s = gx + (row_id & 1).astype(np.float32) * (pw * stagger)
    col_id = np.floor(gx_s / pw).astype(np.int32)
    fx = (gx_s / pw) % 1.0
    fz = (gz / pl) % 1.0
    sx = np.minimum(fx, 1.0 - fx) * pw
    sz = np.minimum(fz, 1.0 - fz) * pl
    seam = np.clip(1.0 - np.minimum(sx, sz) / seam_w, 0.0, 1.0)
    c64 = col_id.astype(np.int64)
    r64 = row_id.astype(np.int64)
    hval = ((c64 * 73856093) ^ (r64 * 19349663) ^ np.int64(seed * 83492791)) & 0xFFFF
    tint = (hval.astype(np.float32) / 65535.0) - 0.5
    rx = np.abs(sx - 0.22)
    rz = np.abs(sz - 0.22)
    rivet = ((rx < 0.042) & (rz < 0.042)).astype(np.float32)
    return seam, tint, rivet


def make_cis_wall_texture_set(prefix, base_rgb, seam_dark, rgh_base, rgh_span, seed,
                              panel_cells=(6, 6), streak_amt=0.14, diag_accent=True):
    """1K weathered CIS Separatist durasteel wall/titanium/blue-steel PBR maps."""
    w = 1024
    h = 1024
    u = np.linspace(0.0, 1.0, w, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, h, endpoint=False, dtype=np.float32)
    uu, vv = np.meshgrid(u, v)

    cw, ch = panel_cells
    row_id = np.floor(vv * ch).astype(np.int32)
    uu_s = uu + (row_id & 1) * (0.5 / cw)
    col_id = np.floor(uu_s * cw).astype(np.int32) % cw
    fx = (uu_s * cw) % 1.0
    fy = (vv * ch) % 1.0

    seam_x = np.clip(1.0 - np.minimum(fx, 1.0 - fx) / 0.017, 0.0, 1.0)
    seam_y = np.clip(1.0 - np.minimum(fy, 1.0 - fy) / 0.017, 0.0, 1.0)
    seam = np.maximum(seam_x, seam_y)

    # CIS chamfered diagonal corner bevel seams inside panels
    if diag_accent:
        c_dist1 = np.abs((fx + fy) - 0.14)
        c_dist2 = np.abs(((1.0 - fx) + fy) - 0.14)
        c_dist3 = np.abs((fx + (1.0 - fy)) - 0.14)
        c_dist4 = np.abs(((1.0 - fx) + (1.0 - fy)) - 0.14)
        chamf = np.clip(1.0 - np.minimum(np.minimum(c_dist1, c_dist2), np.minimum(c_dist3, c_dist4)) / 0.014, 0.0, 1.0)
        sub_h = np.clip(1.0 - np.abs(fy - 0.50) / 0.009, 0.0, 1.0) * 0.42
        groove = np.maximum(seam, np.maximum(chamf * 0.72, sub_h))
    else:
        sub_x = np.clip(1.0 - np.abs(fx - 0.5) / 0.008, 0.0, 1.0) * 0.40
        sub_y = np.clip(1.0 - np.abs(fy - 0.35) / 0.008, 0.0, 1.0) * 0.35
        groove = np.maximum(seam, np.maximum(sub_x, sub_y))

    c64 = col_id.astype(np.int64)
    r64 = row_id.astype(np.int64)
    hval = ((c64 * 19349663) ^ (r64 * 73856093) ^ np.int64(seed * 2654435761)) & 0xFFFF
    ptint = (hval.astype(np.float32) / 65535.0) - 0.5

    noise_lo = fbm_tileable(h, w, 8, 4, seed + 11)
    noise_hi = fbm_tileable(h, w, 32, 3, seed + 47)
    # Brushed directional metal micro-grain
    brush = tileable_value_noise(h, w, 96, 8, seed + 71)
    # Oil / coolant vertical grime streaks
    streak_n = tileable_value_noise(h, w, 4, 48, seed + 109)
    streak = np.clip((streak_n - 0.44) * 2.1, 0.0, 1.0) * (0.45 + 0.55 * noise_lo) * streak_amt

    # Machined recessed fasteners
    bx = np.minimum(np.abs(fx - 0.08), np.abs(fx - 0.92))
    by = np.minimum(np.abs(fy - 0.08), np.abs(fy - 0.92))
    rivet = ((bx < 0.011) & (by < 0.011)).astype(np.float32)

    base = np.zeros((h, w, 3), dtype=np.float32)
    mod = 1.0 + ptint * 0.16 + (noise_lo - 0.5) * 0.18 + (noise_hi - 0.5) * 0.08 + (brush - 0.5) * 0.06 - streak
    for c in range(3):
        base[:, :, c] = base_rgb[c] * mod
    base *= (1.0 - groove[:, :, None] * (1.0 - seam_dark))
    base -= rivet[:, :, None] * 0.05
    # Crisp edge wear highlight along top bevel of armor panels
    bev = ((fy > 0.018) & (fy < 0.038)).astype(np.float32) * (0.045 + 0.03 * noise_hi)
    base += bev[:, :, None]

    rgh = (
        rgh_base
        + ptint * 0.075
        + (noise_lo - 0.5) * rgh_span
        + (noise_hi - 0.5) * 0.06
        + groove * 0.24
        + streak * 0.18
        - bev * 1.2
    )
    ht = 0.66 + ptint * 0.08 + (noise_hi - 0.5) * 0.06 + (brush - 0.5) * 0.03 - groove * 0.50 - rivet * 0.18 + bev * 0.45
    nrm = height_to_normal(clamp01(ht), strength=3.5)

    alb_p = os.path.join(TEX_DIR, f"{prefix}_alb.jpg")
    rgh_p = os.path.join(TEX_DIR, f"{prefix}_rgh.jpg")
    nrm_p = os.path.join(TEX_DIR, f"{prefix}_nrm.jpg")
    save_jpg_rgb(alb_p, clamp01(base), quality=92)
    save_jpg_gray(rgh_p, clamp01(rgh), quality=90)
    save_jpg_rgb(nrm_p, nrm, quality=95, subsampling=0)
    return {"alb": alb_p, "rgh": rgh_p, "nrm": nrm_p}


def generate_cis_textures():
    paths = {}

    # 1. 2048x2048 Hexagonal-Inlaid Metallic CIS Dreadnought Flight Deck
    w = 2048
    h = 2048
    gx, gz = deck_world_grids(h, w)

    # Hexagonal metallic inlay in central launch corridor & pads; heavy durasteel plates on flanks
    hex_seam, hex_inlay, hex_tint, hex_bolt = make_hex_tile_grid(gx, gz, hex_r=2.15, seam_w=0.058, seed=811)
    pan_seam, pan_tint, pan_rivet = make_panel_grid(gx, gz, pw=4.2, pl=4.8, seam_w=0.068, stagger=0.5, seed=823)
    sub_seam, _, _ = make_panel_grid(gx, gz, pw=2.1, pl=2.4, seam_w=0.028, stagger=0.0, seed=829)

    n_lo = fbm_tileable(h, w, 12, 4, 839)
    n_hi = fbm_tileable(h, w, 44, 3, 853)
    wear = fbm_tileable(h, w, 18, 4, 863)

    # Smooth blend zone: hex-inlaid center corridor (|gx| < 13.5), heavy durasteel flanks (|gx| > 15.0)
    hex_zone = clamp01((14.2 - np.abs(gx)) / 1.4)
    # Also add hex-inlaid bays around side fighter parking spots
    for px, pz in [(-20.5, -18.5), (20.5, -18.5), (-21.0, 5.0), (21.5, 9.0)]:
        d_park = hex_metric(gx, gz, px, pz)
        hex_zone = np.maximum(hex_zone, clamp01((6.2 - d_park) / 0.8))

    seam = hex_zone * np.maximum(hex_seam, hex_inlay) + (1.0 - hex_zone) * np.maximum(pan_seam, sub_seam * 0.55)
    ptint = hex_zone * hex_tint + (1.0 - hex_zone) * pan_tint
    rivet = hex_zone * hex_bolt + (1.0 - hex_zone) * pan_rivet

    # Base weathered dark blue-slate & gunmetal durasteel (#232B38 to #343F50)
    in_corridor = clamp01(1.0 - np.abs(gx) / 13.5)
    base = np.zeros((h, w, 3), dtype=np.float32)
    base[:, :, 0] = 0.145 + in_corridor * 0.042
    base[:, :, 1] = 0.175 + in_corridor * 0.048
    base[:, :, 2] = 0.228 + in_corridor * 0.056

    # Slightly darker armored outer flank bays (|x| > 22.5)
    flank_dark = clamp01((np.abs(gx) - 21.5) / 5.5) * 0.28
    base *= (1.0 - flank_dark[:, :, None])

    mod = 1.0 + ptint * 0.14 + (n_lo - 0.5) * 0.18 + (n_hi - 0.5) * 0.08
    base *= mod[:, :, None]

    # Subtle metallic blue-steel tint inside hero landing pad inner hexagon
    hero_d = hex_metric(gx, gz, HERO_PAD_X, HERO_PAD_Z)
    hero_plate = (hero_d < 7.25).astype(np.float32)
    base[:, :, 0] += hero_plate * 0.015
    base[:, :, 1] += hero_plate * 0.022
    base[:, :, 2] += hero_plate * 0.032

    # Oil / thruster carbon scorch wear around hero pad (1.8, 3.5), P2 pad (8.8, 2.4) & launch lane Z=-40.5..+12
    scorch_hero = np.exp(-(((gx - HERO_PAD_X) / 5.2) ** 2 + ((gz - HERO_PAD_Z) / 6.2) ** 2)) * (0.42 + 0.58 * wear)
    scorch_p2 = np.exp(-(((gx - P2_PAD_X) / 3.8) ** 2 + ((gz - P2_PAD_Z) / 4.4) ** 2)) * (0.35 + 0.65 * wear) * 0.55
    scorch_lane_l = np.exp(-(((gx - (HERO_PAD_X - 2.6)) / 2.2) ** 2 + ((gz + 16.5) / 17.0) ** 2)) * wear * 0.46
    scorch_lane_r = np.exp(-(((gx - (HERO_PAD_X + 2.6)) / 2.2) ** 2 + ((gz + 16.5) / 17.0) ** 2)) * wear * 0.46
    scorch = clamp01(scorch_hero * 0.36 + scorch_p2 * 0.24 + scorch_lane_l + scorch_lane_r)
    base *= (1.0 - scorch[:, :, None] * 0.44)

    # Dark crisp machined panel/hex grooves & bolt pits
    base *= (1.0 - seam[:, :, None] * 0.56)
    base -= rivet[:, :, None] * 0.04

    # Wear chip mask for authentic lived-in military markings
    chip = clamp01(0.62 + (wear - 0.25) * 0.85) * (0.86 + 0.14 * (1.0 - n_hi * 0.5))

    # --- CIS Tactical Blue-Steel / Cyan-White / Amber Deck Markings ---
    blue_mark = np.zeros((h, w), dtype=np.float32)
    cyan_mark = np.zeros((h, w), dtype=np.float32)
    amber_mark = np.zeros((h, w), dtype=np.float32)

    # A. Hero Landing Pad centered at (1.8, 3.5): Bold Recessed Hexagonal + Octagonal CIS Pad
    blue_mark = np.maximum(blue_mark, hex_ring_mask(gx, gz, HERO_PAD_X, HERO_PAD_Z, 7.20, 7.95).astype(np.float32))
    cyan_mark = np.maximum(cyan_mark, hex_ring_mask(gx, gz, HERO_PAD_X, HERO_PAD_Z, 6.82, 7.02).astype(np.float32))
    # Inner hexagonal docking reticle
    blue_mark = np.maximum(blue_mark, hex_ring_mask(gx, gz, HERO_PAD_X, HERO_PAD_Z, 4.35, 4.72).astype(np.float32))
    # 6 radial CIS Separatist spokes connecting inner & outer hex (60-deg symmetry like CIS roundel!)
    ang_h = np.arctan2(gz - HERO_PAD_Z, gx - HERO_PAD_X)
    spoke_dist = np.abs(np.sin(ang_h * 3.0))
    rad_h = np.sqrt((gx - HERO_PAD_X) ** 2 + (gz - HERO_PAD_Z) ** 2)
    spokes = (spoke_dist < 0.055) & (rad_h > 4.65) & (rad_h < 7.95)
    blue_mark = np.maximum(blue_mark, spokes.astype(np.float32))
    # Crisp amber docking alignment chevrons at N/S/E/W of hero hex pad
    amb_h_ns = (np.abs(gx - HERO_PAD_X) < 0.34) & (np.abs(gz - HERO_PAD_Z) > 7.85) & (np.abs(gz - HERO_PAD_Z) < 8.95)
    amb_h_ew = (np.abs(gz - HERO_PAD_Z) < 0.34) & (np.abs(gx - HERO_PAD_X) > 7.95) & (np.abs(gx - HERO_PAD_X) < 9.10)
    amber_mark = np.maximum(amber_mark, (amb_h_ns | amb_h_ew).astype(np.float32))

    # B. Interlocking P2 Splitscreen Auxiliary Hexagonal Pad at (8.8, 2.4)
    p2_outer = hex_ring_mask(gx, gz, P2_PAD_X, P2_PAD_Z, 4.15, 4.55) & (hero_d > 7.95)
    p2_inner = hex_ring_mask(gx, gz, P2_PAD_X, P2_PAD_Z, 3.85, 3.98) & (hero_d > 7.95)
    blue_mark = np.maximum(blue_mark, p2_outer.astype(np.float32) * 0.85)
    cyan_mark = np.maximum(cyan_mark, p2_inner.astype(np.float32) * 0.78)

    # C. Flanking Side Fighter Hexagonal Parking Bays
    for px, pz, pr in [(-20.5, -18.5, 5.1), (20.5, -18.5, 5.1), (-21.0, 5.0, 4.8), (21.5, 9.0, 4.8)]:
        blue_mark = np.maximum(blue_mark, hex_ring_mask(gx, gz, px, pz, pr - 0.45, pr).astype(np.float32))
        cyan_mark = np.maximum(cyan_mark, hex_ring_mask(gx, gz, px, pz, pr - 1.35, pr - 1.22).astype(np.float32))

    # D. Launch Corridor Perimeter Runway Guide Strips (X = +-11.6m, Z = -37.5..+31.0m)
    lane_l = rect_fill_mask(gx, gz, -12.15, -11.45, -37.2, 31.5)
    lane_r = rect_fill_mask(gx, gz, 11.45, 12.15, -37.2, 31.5)
    blue_mark = np.maximum(blue_mark, (lane_l | lane_r).astype(np.float32))
    # Crisp inner cyan-steel edge line & dashed amber caution stripe along runway
    c_l = rect_fill_mask(gx, gz, -11.25, -11.02, -36.5, 30.5)
    c_r = rect_fill_mask(gx, gz, 11.02, 11.25, -36.5, 30.5)
    cyan_mark = np.maximum(cyan_mark, (c_l | c_r).astype(np.float32))
    a_dash = (
        (rect_fill_mask(gx, gz, -12.55, -12.32, -36.5, 29.5) | rect_fill_mask(gx, gz, 12.32, 12.55, -36.5, 29.5))
        & (((gz * 0.25) % 1.0) < 0.45)
    )
    amber_mark = np.maximum(amber_mark, a_dash.astype(np.float32))

    # E. Forward Launch Corridor Chevrons pointing cleanly out -Z
    for cz in (-9.5, -16.5, -23.5, -30.5):
        chev = (np.abs(np.abs(gx - 0.0) * 0.56 + (gz - cz)) < 0.34) & (np.abs(gx) < 5.0) & (gz <= cz + 0.35)
        blue_mark = np.maximum(blue_mark, chev.astype(np.float32))
        chev_tip = (np.abs(np.abs(gx - 0.0) * 0.56 + (gz - (cz - 0.58))) < 0.14) & (np.abs(gx) < 3.6) & (gz <= cz - 0.2)
        cyan_mark = np.maximum(cyan_mark, chev_tip.astype(np.float32) * 0.85)

    # Subtle centerline launch dashes
    cl_dash = (np.abs(gx) < 0.16) & (gz > -36.5) & (gz < -6.0) & (((gz * 0.40) % 1.0) < 0.50)
    cyan_mark = np.maximum(cyan_mark, cl_dash.astype(np.float32) * 0.65)

    # F. Bay Mouth Mag-Field Containment Threshold Hazard Chevrons (Z = -38.8..-37.4)
    haz_band = rect_fill_mask(gx, gz, -23.8, 23.8, -38.8, -37.4)
    haz_diag = ((np.floor((np.abs(gx) + gz) * 0.65) % 2) == 0)
    amber_mark = np.maximum(amber_mark, (haz_band & haz_diag).astype(np.float32) * 0.88)

    # Composite painted markings with realistic wear & groove recessing
    bm_w = clamp01(blue_mark * 0.90 * chip * (1.0 - seam * 0.45))
    cm_w = clamp01(cyan_mark * 0.88 * chip * (1.0 - seam * 0.48))
    am_w = clamp01(amber_mark * 0.92 * chip * (1.0 - seam * 0.45))

    col_blue = np.array([0.23, 0.38, 0.55], dtype=np.float32)[None, None, :]
    col_cyan = np.array([0.36, 0.72, 0.88], dtype=np.float32)[None, None, :]
    col_amber = np.array([0.86, 0.58, 0.14], dtype=np.float32)[None, None, :]

    base = base * (1.0 - bm_w[:, :, None]) + col_blue * bm_w[:, :, None]
    base = base * (1.0 - cm_w[:, :, None]) + col_cyan * cm_w[:, :, None]
    base = base * (1.0 - am_w[:, :, None]) + col_amber * am_w[:, :, None]

    # Dark armored trench along Z = -40.5..-39.0
    lip_dark = (gz < -39.0).astype(np.float32)
    base *= (1.0 - lip_dark[:, :, None] * 0.58)

    # Semi-gloss metallic CIS deck roughness (0.28..0.48) so vertical cyan columns reflect cleanly without blowing out
    rgh = (
        0.355
        + ptint * 0.065
        + (n_lo - 0.5) * 0.13
        + (n_hi - 0.5) * 0.05
        + seam * 0.24
        - scorch * 0.05
        + (bm_w + am_w) * 0.07
        - hero_plate * 0.025
    )
    ht_full = 0.68 + ptint * 0.035 + (n_hi - 0.5) * 0.03 - seam * 0.36 - rivet * 0.14 + (bm_w + am_w) * 0.015
    ht_1k = ht_full.reshape(1024, 2, 1024, 2).mean(axis=(1, 3))
    rgh_1k = rgh.reshape(1024, 2, 1024, 2).mean(axis=(1, 3))
    nrm_1k = height_to_normal(clamp01(ht_1k), strength=2.4)

    paths["deck_alb"] = save_jpg_rgb(os.path.join(TEX_DIR, "cis_deck_alb.jpg"), clamp01(base), quality=92)
    paths["deck_rgh"] = save_jpg_gray(os.path.join(TEX_DIR, "cis_deck_rgh.jpg"), clamp01(rgh_1k), quality=90)
    paths["deck_nrm"] = save_jpg_rgb(os.path.join(TEX_DIR, "cis_deck_nrm.jpg"), nrm_1k, quality=95, subsampling=0)

    # 2. Weathered Dark Blue-Slate CIS Wall Durasteel (#252E3C - #343F50)
    paths["wall"] = make_cis_wall_texture_set(
        "cis_wall",
        base_rgb=(0.185, 0.228, 0.295),
        seam_dark=0.38,
        rgh_base=0.40,
        rgh_span=0.18,
        seed=911,
        panel_cells=(6, 6),
        streak_amt=0.15,
        diag_accent=True,
    )

    # 3. Darker Brushed CIS Gunmetal Titanium Structural Ribs & Frames
    paths["titanium"] = make_cis_wall_texture_set(
        "cis_titanium",
        base_rgb=(0.115, 0.142, 0.185),
        seam_dark=0.42,
        rgh_base=0.32,
        rgh_span=0.14,
        seed=929,
        panel_cells=(8, 8),
        streak_amt=0.10,
        diag_accent=False,
    )

    # 4. CIS Separatist Cobalt-Slate Accent Hull Plating (Blast Doors, Bay Teeth, Headers)
    paths["bluesteel"] = make_cis_wall_texture_set(
        "cis_bluesteel",
        base_rgb=(0.175, 0.275, 0.395),
        seam_dark=0.40,
        rgh_base=0.36,
        rgh_span=0.15,
        seed=947,
        panel_cells=(6, 4),
        streak_amt=0.12,
        diag_accent=True,
    )

    # 5. Tall Vertical Cyan-Blue Separatist Light Column Texture (512x1024)
    lw, lh = 512, 1024
    u = np.linspace(0.0, 1.0, lw, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, lh, endpoint=False, dtype=np.float32)
    uu, vv = np.meshgrid(u, v)
    # Recessed bright plasma-cyan vertical core with dark titanium side edges & micro horizontal ribs
    cx_d = np.abs(uu - 0.5)
    core_x = clamp01(1.0 - np.maximum(cx_d - 0.14, 0.0) / 0.26)
    rib_v = (vv * 18.0) % 1.0
    louver = clamp01((rib_v - 0.14) * 14.0) * clamp01((0.94 - rib_v) * 14.0)
    top_bot = clamp01(vv * 16.0) * clamp01((1.0 - vv) * 16.0)
    # Hot ice-cyan center + rich Separatist electric blue halo
    glow = core_x * louver * top_bot
    hot = (core_x ** 2.6) * louver * top_bot

    lc_alb = np.zeros((lh, lw, 3), dtype=np.float32)
    lc_alb[:, :, 0] = 0.06 + glow * 0.28 + hot * 0.58
    lc_alb[:, :, 1] = 0.09 + glow * 0.68 + hot * 0.28
    lc_alb[:, :, 2] = 0.13 + glow * 0.85 + hot * 0.06

    lc_emi = np.zeros((lh, lw, 3), dtype=np.float32)
    lc_emi[:, :, 0] = glow * 0.18 + hot * 0.65
    lc_emi[:, :, 1] = glow * 0.72 + hot * 0.26
    lc_emi[:, :, 2] = glow * 0.98 + hot * 0.02

    paths["lightcol_alb"] = save_jpg_rgb(os.path.join(TEX_DIR, "cis_lightcol_alb.jpg"), clamp01(lc_alb), quality=92)
    paths["lightcol_emi"] = save_jpg_rgb(os.path.join(TEX_DIR, "cis_lightcol_emi.jpg"), clamp01(lc_emi), quality=92)

    # 6. Vaulted Ceiling Coffer Glowing Cyan-White Panels (1024x1024)
    cw, ch = 1024, 1024
    u = np.linspace(0.0, 1.0, cw, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, ch, endpoint=False, dtype=np.float32)
    uu, vv = np.meshgrid(u, v)
    fx = (uu * 4.0) % 1.0
    fy = (vv * 8.0) % 1.0
    # Octagonal/chamfered glowing light bay panels inside dark titanium coffers
    ax = np.abs(fx - 0.5)
    ay = np.abs(fy - 0.5)
    oct_d = np.maximum(np.maximum(ax / 0.30, ay / 0.30), (ax + ay) / 0.48)
    core = clamp01((1.0 - oct_d) * 6.0)
    rim = clamp01((1.12 - oct_d) * 9.5) * (1.0 - core)
    # Soft gradient center hotspot
    center_hot = clamp01(1.0 - np.sqrt(ax * ax + ay * ay) * 2.4) * core

    cl_alb = np.zeros((ch, cw, 3), dtype=np.float32)
    cl_alb[:, :, 0] = 0.08 + core * 0.64 + center_hot * 0.16 + rim * 0.10
    cl_alb[:, :, 1] = 0.10 + core * 0.78 + center_hot * 0.12 + rim * 0.52
    cl_alb[:, :, 2] = 0.14 + core * 0.86 + center_hot * 0.08 + rim * 0.80

    cl_emi = np.zeros((ch, cw, 3), dtype=np.float32)
    cl_emi[:, :, 0] = core * 0.58 + center_hot * 0.24 + rim * 0.08
    cl_emi[:, :, 1] = core * 0.80 + center_hot * 0.14 + rim * 0.56
    cl_emi[:, :, 2] = core * 0.94 + rim * 0.86

    paths["ceillight_alb"] = save_jpg_rgb(os.path.join(TEX_DIR, "cis_ceillight_alb.jpg"), clamp01(cl_alb), quality=92)
    paths["ceillight_emi"] = save_jpg_rgb(os.path.join(TEX_DIR, "cis_ceillight_emi.jpg"), clamp01(cl_emi), quality=92)

    # 7. Tactical Control Alcove Glowing Cyan Holo-Console Readout (512x512)
    hw, hh = 512, 512
    u = np.linspace(0.0, 1.0, hw, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, hh, endpoint=False, dtype=np.float32)
    uu, vv = np.meshgrid(u, v)
    # Scanlines + hexagonal tactical radar ring + flanking telemetry bars
    scan = 0.78 + 0.22 * np.sin(vv * 160.0)
    r_c = np.sqrt((uu - 0.5) ** 2 + (vv - 0.5) ** 2)
    ang = np.arctan2(vv - 0.5, uu - 0.5)
    ring1 = (np.abs(r_c - 0.28) < 0.012).astype(np.float32)
    ring2 = (np.abs(r_c - 0.17) < 0.008).astype(np.float32)
    ring3 = (np.abs(r_c - 0.08) < 0.006).astype(np.float32)
    cross = ((np.abs(uu - 0.5) < 0.005) | (np.abs(vv - 0.5) < 0.005)) & (r_c < 0.30)
    hex_radar = (np.abs(np.sin(ang * 3.0)) < 0.03) & (r_c > 0.08) & (r_c < 0.28)
    # Flanking telemetry columns
    bar_l = (uu > 0.06) & (uu < 0.17) & (((vv * 14.0) % 1.0) > 0.32)
    bar_r = (uu > 0.83) & (uu < 0.94) & (((vv * 10.0) % 1.0) > 0.38)
    border = (uu < 0.03) | (uu > 0.97) | (vv < 0.04) | (vv > 0.96)
    cyan_ui = np.clip(ring1 + ring2 + ring3 + cross.astype(np.float32) * 0.7 + hex_radar.astype(np.float32) * 0.6 + bar_l.astype(np.float32) * 0.75 + border.astype(np.float32) * 0.55, 0.0, 1.0)
    amber_ui = (bar_r & (vv > 0.55)).astype(np.float32) * 0.9 + ((np.abs(r_c - 0.22) < 0.012) & (ang > 0.4) & (ang < 1.3)).astype(np.float32)
    bg_glow = clamp01(0.24 - r_c * 0.32)

    ho_alb = np.zeros((hh, hw, 3), dtype=np.float32)
    ho_alb[:, :, 0] = (0.04 + bg_glow * 0.12 + cyan_ui * 0.25 + amber_ui * 0.95) * scan
    ho_alb[:, :, 1] = (0.12 + bg_glow * 0.45 + cyan_ui * 0.82 + amber_ui * 0.62) * scan
    ho_alb[:, :, 2] = (0.18 + bg_glow * 0.65 + cyan_ui * 0.98 + amber_ui * 0.12) * scan

    ho_emi = clamp01(ho_alb * 1.15)
    paths["holo_alb"] = save_jpg_rgb(os.path.join(TEX_DIR, "cis_holo_alb.jpg"), clamp01(ho_alb), quality=92)
    paths["holo_emi"] = save_jpg_rgb(os.path.join(TEX_DIR, "cis_holo_emi.jpg"), clamp01(ho_emi), quality=92)

    return paths


# ==============================================================================
# MATERIAL BUILDERS (Blender 5.3 + glTF 2.0 PBR)
# ==============================================================================
def load_img(path, colorspace="sRGB"):
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = colorspace
    return img


def make_mat_tex(name, tex_set=None, alb_path=None, rgh_path=None, nrm_path=None, emi_path=None,
                 base_col=(1.0, 1.0, 1.0), metallic=0.45, roughness=0.40, nrm_str=0.80,
                 emi_col=None, emi_str=0.0, alpha=1.0):
    if tex_set is not None:
        alb_path = tex_set.get("alb", alb_path)
        rgh_path = tex_set.get("rgh", rgh_path)
        nrm_path = tex_set.get("nrm", nrm_path)

    mat = bpy.data.materials.new(name=name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (*base_col, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Alpha"].default_value = alpha

    if alpha < 0.999:
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "BLENDED"
        elif hasattr(mat, "blend_method"):
            mat.blend_method = "BLEND"

    if alb_path is not None:
        t_alb = nt.nodes.new("ShaderNodeTexImage")
        t_alb.image = load_img(alb_path, "sRGB")
        nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    if rgh_path is not None:
        t_rgh = nt.nodes.new("ShaderNodeTexImage")
        t_rgh.image = load_img(rgh_path, "Non-Color")
        nt.links.new(t_rgh.outputs["Color"], bsdf.inputs["Roughness"])

    if nrm_path is not None:
        t_nrm = nt.nodes.new("ShaderNodeTexImage")
        t_nrm.image = load_img(nrm_path, "Non-Color")
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = nrm_str
        nt.links.new(t_nrm.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    if emi_path is not None:
        t_emi = nt.nodes.new("ShaderNodeTexImage")
        t_emi.image = load_img(emi_path, "sRGB")
        nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emi_str
    elif emi_col is not None and emi_str > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emi_col, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emi_str

    return mat


# ==============================================================================
# AAA BEVELED & CURVED GEOMETRY PRIMITIVES (ZERO NAKED PRIMITIVE BOXES!)
# ==============================================================================
def assign_box_uvs(bm, faces, uv_layer, uv_scale=0.14):
    for f in faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            co = lp.vert.co
            if az >= ax and az >= ay:
                lp[uv_layer].uv = (co.x * uv_scale, co.y * uv_scale)
            elif ax >= ay:
                lp[uv_layer].uv = (co.y * uv_scale, co.z * uv_scale)
            else:
                lp[uv_layer].uv = (co.x * uv_scale, co.z * uv_scale)


def add_quad_g(bm, p0_g, p1_g, p2_g, p3_g, mat_idx=0, uv_layer=None, uvs=None, desired_normal_g=None, uv_scale=0.14):
    pts = [g2b(*p0_g), g2b(*p1_g), g2b(*p2_g), g2b(*p3_g)]
    verts = [bm.verts.new(p) for p in pts]
    if desired_normal_g is not None:
        dn = g2b(*desired_normal_g).normalized()
        n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
        if n.dot(dn) < 0.0:
            verts.reverse()
            if uvs is not None:
                uvs = list(reversed(uvs))
    f = bm.faces.new(verts)
    f.material_index = mat_idx
    f.smooth = False
    f.normal_update()
    if uv_layer is not None:
        if uvs is not None:
            for lp, uv_c in zip(f.loops, uvs):
                lp[uv_layer].uv = uv_c
        else:
            assign_box_uvs(bm, [f], uv_layer, uv_scale=uv_scale)
    return f


def add_beveled_box_g(bm, center_g, size_g, bevel=0.055, rot_x=0.0, rot_y=0.0, rot_z=0.0,
                      mat_idx=0, uv_layer=None, uv_scale=0.14):
    """Beveled solid block in Godot world coordinates (world-space uniform bevel!)."""
    sx, sy, sz = size_g
    # Clamp bevel so thin plates never invert
    b_eff = min(bevel, sx * 0.24, sy * 0.24, sz * 0.24)
    # Build in Blender local coordinates: bx=sx, by=sz, bz=sy
    m_scl = Matrix.Diagonal((sx, sz, sy, 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m_scl)
    verts = list(ret["verts"])
    vset = set(verts)
    edges = list({e for v in verts for e in v.link_edges})

    if b_eff >= 0.005:
        bev_ret = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=b_eff,
            offset_type="OFFSET",
            segments=1,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        all_verts = [v for v in vset.union(bev_ret["verts"]) if v.is_valid]
    else:
        all_verts = [v for v in verts if v.is_valid]

    faces = list({f for v in all_verts for f in v.link_faces if f.is_valid})

    bc = g2b(*center_g)
    m_rot = Matrix.Rotation(rot_z, 4, "Z") @ Matrix.Rotation(rot_y, 4, "Y") @ Matrix.Rotation(rot_x, 4, "X")
    xf = Matrix.Translation(bc) @ m_rot
    bmesh.ops.transform(bm, matrix=xf, verts=all_verts)
    bmesh.ops.recalc_face_normals(bm, faces=faces)

    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
        f.normal_update()
    if uv_layer is not None:
        assign_box_uvs(bm, faces, uv_layer, uv_scale=uv_scale)
    return faces


def add_crisp_box_g(bm, center_g, size_g, rot_x=0.0, rot_y=0.0, rot_z=0.0,
                    mat_idx=0, uv_layer=None, uv_scale=0.14):
    """Lightweight crisp 12-tri box strictly for small slats, louver fins, LED strips & recessed backing."""
    sx, sy, sz = size_g
    bc = g2b(*center_g)
    m_rot = Matrix.Rotation(rot_z, 4, "Z") @ Matrix.Rotation(rot_y, 4, "Y") @ Matrix.Rotation(rot_x, 4, "X")
    m_scl = Matrix.Diagonal((sx, sz, sy, 1.0))
    xf = Matrix.Translation(bc) @ m_rot @ m_scl
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=xf)
    verts = ret["verts"]
    faces = list({f for v in verts for f in v.link_faces})
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
        f.normal_update()
    if uv_layer is not None:
        assign_box_uvs(bm, faces, uv_layer, uv_scale=uv_scale)
    return faces


def add_slim_beam_g(bm, p0_g, p1_g, width_a, width_b, mat_idx=0, uv_layer=None, uv_scale=0.16):
    """Lightweight 4-sided structural rod strictly for thin guardrails, stanchions & louver slats."""
    v0 = g2b(*p0_g)
    v1 = g2b(*p1_g)
    diff = v1 - v0
    length = diff.length
    if length < 0.01:
        return []
    d = diff / length
    ref = Vector((0.0, 0.0, 1.0)) if abs(d.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    side_a = d.cross(ref).normalized()
    side_b = d.cross(side_a).normalized()
    ha = width_a * 0.5
    hb = width_b * 0.5
    corners = [
        -side_a * ha - side_b * hb,
        side_a * ha - side_b * hb,
        side_a * ha + side_b * hb,
        -side_a * ha + side_b * hb,
    ]
    r0 = [bm.verts.new(v0 + c) for c in corners]
    r1 = [bm.verts.new(v1 + c) for c in corners]
    faces = []
    for i in range(4):
        ni = (i + 1) % 4
        faces.append(bm.faces.new((r0[i], r0[ni], r1[ni], r1[i])))
    faces.append(bm.faces.new((r0[3], r0[2], r0[1], r0[0])))
    faces.append(bm.faces.new((r1[0], r1[1], r1[2], r1[3])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
        f.normal_update()
    if uv_layer is not None:
        assign_box_uvs(bm, faces, uv_layer, uv_scale=uv_scale)
    return faces


def add_beveled_beam_g(bm, p0_g, p1_g, width_a, width_b, bevel=0.045, mat_idx=0, uv_layer=None, uv_scale=0.14):
    """Octagonal-chamfered structural strut running from Godot point p0_g to p1_g."""
    v0 = g2b(*p0_g)
    v1 = g2b(*p1_g)
    diff = v1 - v0
    length = diff.length
    if length < 0.01:
        return []
    d = diff / length
    ref = Vector((0.0, 0.0, 1.0)) if abs(d.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    side_a = d.cross(ref).normalized()
    side_b = d.cross(side_a).normalized()
    ha = width_a * 0.5
    hb = width_b * 0.5
    ch = min(bevel, ha * 0.36, hb * 0.36)

    # 8-point beveled rectangle cross-section
    pts_2d = [
        (-ha + ch, -hb),
        (ha - ch, -hb),
        (ha, -hb + ch),
        (ha, hb - ch),
        (ha - ch, hb),
        (-ha + ch, hb),
        (-ha, hb - ch),
        (-ha, -hb + ch),
    ]
    r0 = [bm.verts.new(v0 + side_a * ua + side_b * ub) for ua, ub in pts_2d]
    r1 = [bm.verts.new(v1 + side_a * ua + side_b * ub) for ua, ub in pts_2d]
    n_p = len(pts_2d)
    faces = []
    for i in range(n_p):
        ni = (i + 1) % n_p
        faces.append(bm.faces.new((r0[i], r0[ni], r1[ni], r1[i])))
    faces.append(bm.faces.new(tuple(reversed(r0))))
    faces.append(bm.faces.new(tuple(r1)))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
        f.normal_update()
    if uv_layer is not None:
        assign_box_uvs(bm, faces, uv_layer, uv_scale=uv_scale)
    return faces


def add_beveled_cyl_g(bm, p0_g, p1_g, r0, r1, segs=24, bevel=0.03, mat_idx=0, uv_layer=None, smooth=True, cap=True):
    """High-segment (>=24) smooth cylinder with beveled end-lip chamfers and crisp cap normals."""
    v0 = g2b(*p0_g)
    v1 = g2b(*p1_g)
    diff = v1 - v0
    length = diff.length
    if length < 0.01:
        return []
    d = diff / length
    ref = Vector((0.0, 0.0, 1.0)) if abs(d.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    side_a = d.cross(ref).normalized()
    side_b = d.cross(side_a).normalized()

    b_len = min(bevel, length * 0.16, r0 * 0.25, r1 * 0.25)
    use_bev = cap and b_len >= 0.004

    if use_bev:
        stations = [
            (0.0, max(r0 - b_len, r0 * 0.5)),
            (b_len, r0),
            (length - b_len, r1),
            (length, max(r1 - b_len, r1 * 0.5)),
        ]
    else:
        stations = [(0.0, r0), (length, r1)]

    rings = []
    for dist_s, rad_s in stations:
        ring = []
        base_p = v0 + d * dist_s
        for si in range(segs):
            a = (si / float(segs)) * math.tau
            radial = side_a * math.cos(a) + side_b * math.sin(a)
            ring.append(bm.verts.new(base_p + radial * rad_s))
        rings.append(ring)

    faces = []
    side_faces = []
    for ri in range(len(rings) - 1):
        ra = rings[ri]
        rb = rings[ri + 1]
        is_main = (not use_bev) or (ri == 1)
        for si in range(segs):
            sn = (si + 1) % segs
            f = bm.faces.new((ra[si], ra[sn], rb[sn], rb[si]))
            f.material_index = mat_idx
            f.smooth = smooth if is_main else False
            side_faces.append((f, si, ri))
            faces.append(f)

    cap_faces = []
    if cap:
        vc0 = bm.verts.new(v0)
        vc1 = bm.verts.new(v1)
        for si in range(segs):
            sn = (si + 1) % segs
            f0 = bm.faces.new((rings[0][sn], rings[0][si], vc0))
            f0.material_index = mat_idx
            f0.smooth = False
            f1 = bm.faces.new((rings[-1][si], rings[-1][sn], vc1))
            f1.material_index = mat_idx
            f1.smooth = False
            cap_faces.extend([f0, f1])
            faces.extend([f0, f1])

    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.normal_update()

    if uv_layer is not None:
        uv_len = max(length * 0.14, 0.25)
        for f, si, ri in side_faces:
            u0 = si / float(segs)
            u1 = (si + 1) / float(segs)
            vv0 = (stations[ri][0] / max(length, 1e-4)) * uv_len
            vv1 = (stations[ri + 1][0] / max(length, 1e-4)) * uv_len
            for lp, uv_c in zip(f.loops, [(u0, vv0), (u1, vv0), (u1, vv1), (u0, vv1)]):
                lp[uv_layer].uv = uv_c
        assign_box_uvs(bm, cap_faces, uv_layer, uv_scale=0.25)
    return faces


def add_beveled_ring_g(bm, center_g, axis, r_in, r_out, thickness, segs=24, bevel=0.02, mat_idx=0, uv_layer=None):
    """High-segment (>=24) machined hollow collar ring along Godot axis ('x', 'y', 'z')."""
    cx, cy, cz = center_g
    ht = thickness * 0.5

    # Crisp 4-point machined collar cross-section (smooth 24-seg circumference, sharp axial flange faces)
    prof = [
        (r_in, -ht),
        (r_out, -ht),
        (r_out, ht),
        (r_in, ht),
    ]
    n_p = len(prof)
    rings = []
    for i in range(segs):
        a = (i / float(segs)) * math.tau
        ca, sa = math.cos(a), math.sin(a)
        ring = []
        for rr, ax_v in prof:
            if axis == "y":
                p = g2b(cx + ca * rr, cy + ax_v, cz + sa * rr)
            elif axis == "z":
                p = g2b(cx + ca * rr, cy + sa * rr, cz + ax_v)
            else:
                p = g2b(cx + ax_v, cy + ca * rr, cz + sa * rr)
            ring.append(bm.verts.new(p))
        rings.append(ring)

    faces = []
    for i in range(segs):
        ni = (i + 1) % segs
        for p in range(n_p):
            np_i = (p + 1) % n_p
            f = bm.faces.new((rings[i][p], rings[ni][p], rings[ni][np_i], rings[i][np_i]))
            f.material_index = mat_idx
            f.smooth = p in (1, 3)
            faces.append(f)

    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.normal_update()
    if uv_layer is not None:
        assign_box_uvs(bm, faces, uv_layer, uv_scale=0.30)
    return faces


def add_hex_frame_g(bm, center_g, axis, rx_out, ry_out, rx_in, ry_in, depth, mat_idx=0, uv_layer=None, uv_scale=0.16):
    """Iconic CIS Separatist chamfered hexagonal doorway/window surround frame."""
    cx, cy, cz = center_g
    hd = depth * 0.5
    # Elongated CIS hexagonal silhouette (flat top/bottom, angled chamfered sides)
    def hex_pts(rx, ry):
        return [
            (-rx * 0.62, -ry),
            (rx * 0.62, -ry),
            (rx, -ry * 0.42),
            (rx, ry * 0.42),
            (rx * 0.62, ry),
            (-rx * 0.62, ry),
            (-rx, ry * 0.42),
            (-rx, -ry * 0.42),
        ]

    po = hex_pts(rx_out, ry_out)
    pi = hex_pts(rx_in, ry_in)
    n = len(po)

    def to_pt(u_v, v_v, w_v):
        if axis == "z":
            return g2b(cx + u_v, cy + v_v, cz + w_v)
        elif axis == "x":
            return g2b(cx + w_v, cy + v_v, cz + u_v)
        else:
            return g2b(cx + u_v, cy + w_v, cz + v_v)

    o_f = [bm.verts.new(to_pt(u, v, -hd)) for u, v in po]
    o_b = [bm.verts.new(to_pt(u, v, hd)) for u, v in po]
    i_f = [bm.verts.new(to_pt(u, v, -hd)) for u, v in pi]
    i_b = [bm.verts.new(to_pt(u, v, hd)) for u, v in pi]

    faces = []
    for k in range(n):
        nk = (k + 1) % n
        faces.append(bm.faces.new((o_f[k], o_f[nk], o_b[nk], o_b[k])))
        faces.append(bm.faces.new((i_f[nk], i_f[k], i_b[k], i_b[nk])))
        faces.append(bm.faces.new((o_f[k], i_f[k], i_f[nk], o_f[nk])))
        faces.append(bm.faces.new((o_b[nk], i_b[nk], i_b[k], o_b[k])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
        f.normal_update()
    if uv_layer is not None:
        assign_box_uvs(bm, faces, uv_layer, uv_scale=uv_scale)
    return faces


# ==============================================================================
# SWEEPING CURVED SEPARATIST ARCH RIB & VAULTED HULL SHELL GENERATORS
# ==============================================================================
def compute_cis_arch_spine(wall_x_bot=26.1, wall_x_haunch=24.9, haunch_y=12.6, crown_y=22.8, arc_segs=20):
    """Return 29 Godot (gx, gy) points sweeping from port floor over vaulted ceiling to starboard floor."""
    pts = []
    # Port canted armored lower wall (4 segs -> 5 pts)
    for i in range(4):
        t = i / 4.0
        gx = -(wall_x_bot + (wall_x_haunch - wall_x_bot) * t)
        gy = haunch_y * t
        pts.append((gx, gy))
    # Smooth elliptic Separatist vaulted arch (>= 20 curved segs from port haunch to starboard haunch)
    ry = crown_y - haunch_y
    for i in range(arc_segs + 1):
        theta = math.pi * (1.0 - i / float(arc_segs))
        gx = wall_x_haunch * math.cos(theta)
        gy = haunch_y + ry * math.sin(theta)
        pts.append((gx, gy))
    # Starboard canted armored lower wall (4 segs -> 4 pts)
    for i in range(1, 5):
        t = i / 4.0
        gx = wall_x_haunch + (wall_x_bot - wall_x_haunch) * t
        gy = haunch_y * (1.0 - t)
        pts.append((gx, gy))
    return pts


def arch_inward_normals(pts_xy):
    n = len(pts_xy)
    norms = []
    for i in range(n):
        if i == 0:
            tx = pts_xy[1][0] - pts_xy[0][0]
            ty = pts_xy[1][1] - pts_xy[0][1]
        elif i == n - 1:
            tx = pts_xy[-1][0] - pts_xy[-2][0]
            ty = pts_xy[-1][1] - pts_xy[-2][1]
        else:
            tx = pts_xy[i + 1][0] - pts_xy[i - 1][0]
            ty = pts_xy[i + 1][1] - pts_xy[i - 1][1]
        ln = max(math.hypot(tx, ty), 1e-6)
        tx /= ln
        ty /= ln
        # Right-hand normal points inward toward bay center (0, 8)
        norms.append((ty, -tx))
    return norms


def add_swept_arch_rib(bm, gz, spine_xy, normals_xy, profile_nz, mat_idx, uv_layer, uv_scale=0.14):
    """Sweep a beveled 2D cross-section profile (n_in, z_off) along the full curved arch spine."""
    n_st = len(spine_xy)
    n_pr = len(profile_nz)
    rings = []
    for i in range(n_st):
        sx, sy = spine_xy[i]
        nx, ny = normals_xy[i]
        ring = []
        for n_in, z_off in profile_nz:
            px = sx + nx * n_in
            py = max(0.0, sy + ny * n_in) if (i == 0 or i == n_st - 1) else (sy + ny * n_in)
            pz = gz + z_off
            ring.append(bm.verts.new(g2b(px, py, pz)))
        rings.append(ring)

    faces = []
    for i in range(n_st - 1):
        ra = rings[i]
        rb = rings[i + 1]
        for p in range(n_pr):
            np_i = (p + 1) % n_pr
            f = bm.faces.new((ra[p], ra[np_i], rb[np_i], rb[p]))
            f.material_index = mat_idx
            f.smooth = False
            faces.append(f)

    # Cap floor start and end cleanly
    faces.append(bm.faces.new(tuple(reversed(rings[0]))))
    faces.append(bm.faces.new(tuple(rings[-1])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
        f.normal_update()
    if uv_layer is not None:
        assign_box_uvs(bm, faces, uv_layer, uv_scale=uv_scale)
    return faces


def add_vaulted_hull_shell(bm, z_stations, spine_xy, normals_xy, mat_inner, mat_outer, uv_layer):
    """Build the continuous curved Separatist barrel-vault interior & exterior hull shell."""
    # Offset spine outward to form the deep recessed alcove walls & curved vault roof
    inner_pts = []
    outer_pts = []
    for sx, sy in spine_xy:
        # Deeper alcove recess along lower side walls (|X| ~ 30.8), snugger along vaulted crown (Y ~ 23.5)
        if sy < 13.0:
            side = -1.0 if sx < 0.0 else 1.0
            ix = side * 30.8
            iy = sy
            ox = side * 32.8
            oy = sy
        else:
            # Smooth outer vault offset from ellipse
            ix = sx * 1.135 if abs(sx) > 20.0 else sx * 1.08
            ix = max(-30.8, min(30.8, ix))
            iy = 12.6 + (sy - 12.6) * 1.075
            ox = max(-32.8, min(32.8, sx * 1.24))
            oy = 12.6 + (sy - 12.6) * 1.15
        inner_pts.append((ix, iy))
        outer_pts.append((ox, oy))

    n_st = len(inner_pts)
    n_z = len(z_stations)
    in_grid = []
    out_grid = []
    for gz in z_stations:
        in_grid.append([bm.verts.new(g2b(px, py, gz)) for px, py in inner_pts])
        out_grid.append([bm.verts.new(g2b(px, py, gz)) for px, py in outer_pts])

    # Interior vault skin (normals strictly pointing INWARD toward hangar center!)
    in_faces = []
    for zi in range(n_z - 1):
        for si in range(n_st - 1):
            v00 = in_grid[zi][si]
            v01 = in_grid[zi][si + 1]
            v11 = in_grid[zi + 1][si + 1]
            v10 = in_grid[zi + 1][si]
            # Check normal against inward reference
            nx, ny = normals_xy[si]
            dn = g2b(nx, ny, 0.0)
            n_cur = (v01.co - v00.co).cross(v11.co - v00.co)
            if n_cur.dot(dn) >= 0.0:
                f = bm.faces.new((v00, v01, v11, v10))
            else:
                f = bm.faces.new((v00, v10, v11, v01))
            f.material_index = mat_inner
            f.smooth = False
            f.normal_update()
            in_faces.append(f)

    # Exterior armored hull skin (normals strictly OUTWARD!)
    out_faces = []
    for zi in range(n_z - 1):
        for si in range(n_st - 1):
            v00 = out_grid[zi][si]
            v01 = out_grid[zi][si + 1]
            v11 = out_grid[zi + 1][si + 1]
            v10 = out_grid[zi + 1][si]
            nx, ny = normals_xy[si]
            dn = g2b(-nx, -ny, 0.0)
            n_cur = (v01.co - v00.co).cross(v11.co - v00.co)
            if n_cur.dot(dn) >= 0.0:
                f = bm.faces.new((v00, v01, v11, v10))
            else:
                f = bm.faces.new((v00, v10, v11, v01))
            f.material_index = mat_outer
            f.smooth = False
            f.normal_update()
            out_faces.append(f)

    if uv_layer is not None:
        assign_box_uvs(bm, in_faces, uv_layer, uv_scale=0.11)
        assign_box_uvs(bm, out_faces, uv_layer, uv_scale=0.09)
    return inner_pts


def add_deck_slab(bm, deck_mat_idx, edge_mat_idx, uv_layer, sub_x=20, sub_z=24, slab_bottom_y=-1.2):
    """Exact flat UV-mapped hangar deck strictly at gy = 0.0 plus thick solid armor skirt."""
    xs = [DECK_X_MIN + (DECK_X_MAX - DECK_X_MIN) * (i / float(sub_x)) for i in range(sub_x + 1)]
    gzs = [DECK_GZ_MIN + (DECK_GZ_MAX - DECK_GZ_MIN) * (j / float(sub_z)) for j in range(sub_z + 1)]
    grid = []
    for gz in gzs:
        grid.append([bm.verts.new(g2b(gx, 0.0, gz)) for gx in xs])

    for j in range(sub_z):
        v0 = 1.0 - (j / float(sub_z))
        v1 = 1.0 - ((j + 1) / float(sub_z))
        for i in range(sub_x):
            u0 = i / float(sub_x)
            u1 = (i + 1) / float(sub_x)
            f = bm.faces.new((grid[j + 1][i], grid[j + 1][i + 1], grid[j][i + 1], grid[j][i]))
            f.material_index = deck_mat_idx
            f.smooth = False
            f.normal_update()
            for lp, uv_c in zip(f.loops, [(u0, v1), (u1, v1), (u1, v0), (u0, v0)]):
                lp[uv_layer].uv = uv_c

    # Solid deck underside & thick hull skirts
    add_quad_g(
        bm,
        (DECK_X_MIN, slab_bottom_y, DECK_GZ_MIN),
        (DECK_X_MAX, slab_bottom_y, DECK_GZ_MIN),
        (DECK_X_MAX, slab_bottom_y, DECK_GZ_MAX),
        (DECK_X_MIN, slab_bottom_y, DECK_GZ_MAX),
        mat_idx=edge_mat_idx,
        uv_layer=uv_layer,
        desired_normal_g=(0.0, -1.0, 0.0),
    )
    add_quad_g(
        bm,
        (DECK_X_MIN, slab_bottom_y, DECK_GZ_MIN),
        (DECK_X_MAX, slab_bottom_y, DECK_GZ_MIN),
        (DECK_X_MAX, 0.0, DECK_GZ_MIN),
        (DECK_X_MIN, 0.0, DECK_GZ_MIN),
        mat_idx=edge_mat_idx,
        uv_layer=uv_layer,
        desired_normal_g=(0.0, 0.0, -1.0),
    )
    add_quad_g(
        bm,
        (DECK_X_MAX, slab_bottom_y, DECK_GZ_MAX),
        (DECK_X_MIN, slab_bottom_y, DECK_GZ_MAX),
        (DECK_X_MIN, 0.0, DECK_GZ_MAX),
        (DECK_X_MAX, 0.0, DECK_GZ_MAX),
        mat_idx=edge_mat_idx,
        uv_layer=uv_layer,
        desired_normal_g=(0.0, 0.0, 1.0),
    )
    add_quad_g(
        bm,
        (DECK_X_MIN, slab_bottom_y, DECK_GZ_MAX),
        (DECK_X_MIN, slab_bottom_y, DECK_GZ_MIN),
        (DECK_X_MIN, 0.0, DECK_GZ_MIN),
        (DECK_X_MIN, 0.0, DECK_GZ_MAX),
        mat_idx=edge_mat_idx,
        uv_layer=uv_layer,
        desired_normal_g=(-1.0, 0.0, 0.0),
    )
    add_quad_g(
        bm,
        (DECK_X_MAX, slab_bottom_y, DECK_GZ_MIN),
        (DECK_X_MAX, slab_bottom_y, DECK_GZ_MAX),
        (DECK_X_MAX, 0.0, DECK_GZ_MAX),
        (DECK_X_MAX, 0.0, DECK_GZ_MIN),
        mat_idx=edge_mat_idx,
        uv_layer=uv_layer,
        desired_normal_g=(1.0, 0.0, 0.0),
    )


# ==============================================================================
# SIGNATURE CIS ARCHITECTURAL ASSEMBLIES
# ==============================================================================
def add_vulture_droid_clamp_rack(bm, gx, rail_y, gz, mat_ti, mat_wall, mat_blue, mat_cyan, mat_amber, uv):
    """Detailed overhead Vulture Droid / Tri-Fighter mechanical ceiling clamp rack (all Y >= 17.0m)."""
    # 1. Beveled armored trolley carriage gripping the twin overhead rails
    add_beveled_box_g(bm, (gx, rail_y + 0.10, gz), (2.45, 0.72, 2.35), bevel=0.09, mat_idx=mat_ti, uv_layer=uv)
    add_crisp_box_g(bm, (gx, rail_y + 0.50, gz), (1.75, 0.24, 1.85), mat_idx=mat_blue, uv_layer=uv)
    # 2. Machined 24-segment circular rotary docking turret collar
    add_beveled_ring_g(bm, (gx, rail_y - 0.44, gz), "y", 0.54, 0.96, 0.42, segs=24, bevel=0.03, mat_idx=mat_wall, uv_layer=uv)
    add_beveled_cyl_g(bm, (gx, rail_y - 0.22, gz), (gx, rail_y - 0.72, gz), 0.52, 0.46, segs=24, bevel=0.0, mat_idx=mat_ti, uv_layer=uv, cap=True)

    # 3. Twin angled articulated suspension struts + hydraulic pistons descending to docking cradle
    y_yoke = rail_y - 1.75
    for sx in (-1.0, 1.0):
        add_slim_beam_g(bm, (gx + sx * 0.65, rail_y - 0.55, gz - 0.62), (gx + sx * 1.08, y_yoke, gz - 0.72), 0.22, 0.26, mat_idx=mat_ti, uv_layer=uv)
        add_slim_beam_g(bm, (gx + sx * 0.65, rail_y - 0.55, gz + 0.62), (gx + sx * 1.08, y_yoke, gz + 0.72), 0.22, 0.26, mat_idx=mat_ti, uv_layer=uv)
        # Hydraulic cylindrical damper piston
        add_beveled_cyl_g(bm, (gx + sx * 0.88, rail_y - 0.35, gz), (gx + sx * 1.12, y_yoke + 0.08, gz), 0.11, 0.09, segs=12, bevel=0.0, mat_idx=mat_wall, uv_layer=uv, cap=False)

    # 4. Iconic CIS Vulture/Tri-Fighter magnetic wing-clamp cradle yoke
    add_beveled_box_g(bm, (gx, y_yoke + 0.12, gz), (2.48, 0.38, 1.88), bevel=0.07, mat_idx=mat_ti, uv_layer=uv)
    add_crisp_box_g(bm, (gx, y_yoke + 0.18, gz), (1.42, 0.46, 1.25), mat_idx=mat_blue, uv_layer=uv)
    # Curved/angled magnetic claw jaws gripping forward/aft droid wings
    for sx in (-1.0, 1.0):
        add_slim_beam_g(bm, (gx + sx * 1.10, y_yoke, gz - 0.68), (gx + sx * 0.88, y_yoke - 0.58, gz - 0.68), 0.24, 0.32, mat_idx=mat_ti, uv_layer=uv)
        add_slim_beam_g(bm, (gx + sx * 1.10, y_yoke, gz + 0.68), (gx + sx * 0.88, y_yoke - 0.58, gz + 0.68), 0.24, 0.32, mat_idx=mat_ti, uv_layer=uv)
        # Glowing cyan magnetic-lock contact strips on inner clamp jaws
        add_crisp_box_g(bm, (gx + sx * 0.90, y_yoke - 0.26, gz), (0.08, 0.16, 1.18), mat_idx=mat_cyan, uv_layer=uv)
    # Amber standby beacon facing into bay corridor
    add_crisp_box_g(bm, (gx, y_yoke + 0.12, gz - 0.98), (0.42, 0.14, 0.08), mat_idx=mat_amber, uv_layer=uv)
    add_crisp_box_g(bm, (gx, y_yoke + 0.12, gz + 0.98), (0.42, 0.14, 0.08), mat_idx=mat_amber, uv_layer=uv)


def add_mag_field_emitter(bm, pos_g, aim_axis, mat_ti, mat_blue, mat_cyan, uv):
    """24-segment machined cylindrical CIS Mag-Field Containment Projector Emitter."""
    px, py, pz = pos_g
    if aim_axis == "inward_l":
        add_beveled_box_g(bm, (px - 0.65, py, pz), (1.35, 1.65, 1.75), bevel=0.12, mat_idx=mat_ti, uv_layer=uv)
        add_beveled_cyl_g(bm, (px - 0.10, py, pz), (px + 0.72, py, pz), 0.56, 0.44, segs=24, bevel=0.04, mat_idx=mat_blue, uv_layer=uv)
        add_beveled_ring_g(bm, (px + 0.28, py, pz), "x", 0.46, 0.66, 0.22, segs=24, bevel=0.025, mat_idx=mat_ti, uv_layer=uv)
        add_beveled_cyl_g(bm, (px + 0.56, py, pz), (px + 0.80, py, pz), 0.38, 0.24, segs=24, bevel=0.02, mat_idx=mat_cyan, uv_layer=uv)
    elif aim_axis == "inward_r":
        add_beveled_box_g(bm, (px + 0.65, py, pz), (1.35, 1.65, 1.75), bevel=0.12, mat_idx=mat_ti, uv_layer=uv)
        add_beveled_cyl_g(bm, (px + 0.10, py, pz), (px - 0.72, py, pz), 0.56, 0.44, segs=24, bevel=0.04, mat_idx=mat_blue, uv_layer=uv)
        add_beveled_ring_g(bm, (px - 0.28, py, pz), "x", 0.46, 0.66, 0.22, segs=24, bevel=0.025, mat_idx=mat_ti, uv_layer=uv)
        add_beveled_cyl_g(bm, (px - 0.56, py, pz), (px - 0.80, py, pz), 0.38, 0.24, segs=24, bevel=0.02, mat_idx=mat_cyan, uv_layer=uv)
    else:
        add_beveled_box_g(bm, (px, py + 0.55, pz), (1.85, 1.15, 1.85), bevel=0.12, mat_idx=mat_ti, uv_layer=uv)
        add_beveled_cyl_g(bm, (px, py + 0.08, pz), (px, py - 0.56, pz), 0.54, 0.42, segs=24, bevel=0.035, mat_idx=mat_blue, uv_layer=uv)
        add_beveled_ring_g(bm, (px, py - 0.22, pz), "y", 0.44, 0.62, 0.18, segs=24, bevel=0.02, mat_idx=mat_ti, uv_layer=uv)
        add_beveled_cyl_g(bm, (px, py - 0.44, pz), (px, py - 0.64, pz), 0.36, 0.22, segs=24, bevel=0.02, mat_idx=mat_cyan, uv_layer=uv)


def add_tactical_control_alcove(bm, cx, cy, z_front, width_x, height_y, depth_z,
                                mat_ti, mat_wall, mat_blue, mat_dark, mat_holo, mat_glass, mat_cyan, uv):
    """Armored CIS tactical observation control alcove with sloped dark glass & glowing 3D holo-consoles inside!"""
    # 1. Heavy chamfered hexagonal armored window surround jutting proud from back bulkhead
    add_hex_frame_g(
        bm,
        (cx, cy, z_front),
        "z",
        rx_out=width_x * 0.54,
        ry_out=height_y * 0.58,
        rx_in=width_x * 0.45,
        ry_in=height_y * 0.42,
        depth=1.45,
        mat_idx=mat_ti,
        uv_layer=uv,
    )
    # Recessed CIS blue-steel inner bezel lip
    add_hex_frame_g(
        bm,
        (cx, cy, z_front - 0.42),
        "z",
        rx_out=width_x * 0.47,
        ry_out=height_y * 0.46,
        rx_in=width_x * 0.43,
        ry_in=height_y * 0.39,
        depth=0.45,
        mat_idx=mat_blue,
        uv_layer=uv,
    )

    # 2. Recessed 3D interior control chamber behind the sloped viewport
    z_back = z_front + depth_z
    in_w = width_x * 0.88
    in_h = height_y * 0.82
    # Interior back wall, floor, ceiling, left/right walls (normals facing inward toward -Z)
    add_quad_g(
        bm,
        (cx - in_w * 0.5, cy - in_h * 0.5, z_back),
        (cx + in_w * 0.5, cy - in_h * 0.5, z_back),
        (cx + in_w * 0.5, cy + in_h * 0.5, z_back),
        (cx - in_w * 0.5, cy + in_h * 0.5, z_back),
        mat_idx=mat_dark,
        uv_layer=uv,
        desired_normal_g=(0.0, 0.0, -1.0),
    )
    add_quad_g(
        bm,
        (cx - in_w * 0.5, cy - in_h * 0.5, z_front - 0.1),
        (cx + in_w * 0.5, cy - in_h * 0.5, z_front - 0.1),
        (cx + in_w * 0.5, cy - in_h * 0.5, z_back),
        (cx - in_w * 0.5, cy - in_h * 0.5, z_back),
        mat_idx=mat_dark,
        uv_layer=uv,
        desired_normal_g=(0.0, 1.0, 0.0),
    )
    add_quad_g(
        bm,
        (cx - in_w * 0.5, cy + in_h * 0.5, z_front - 0.1),
        (cx + in_w * 0.5, cy + in_h * 0.5, z_front - 0.1),
        (cx + in_w * 0.5, cy + in_h * 0.5, z_back),
        (cx - in_w * 0.5, cy + in_h * 0.5, z_back),
        mat_idx=mat_dark,
        uv_layer=uv,
        desired_normal_g=(0.0, -1.0, 0.0),
    )

    # 3. 3D Glowing Cyan Holo-Consoles & Tactical Command Screens INSIDE the chamber
    desk_y = cy - in_h * 0.34
    add_beveled_box_g(bm, (cx, desk_y, z_front + 0.58), (in_w * 0.84, 0.72, 0.85), bevel=0.06, mat_idx=mat_ti, uv_layer=uv)
    # Angled glowing cyan holo-console screen strips on console desk
    n_screens = max(2, int(width_x // 3.4))
    sp = (in_w * 0.76) / float(n_screens)
    for si in range(n_screens):
        sx = cx - in_w * 0.38 + (si + 0.5) * sp
        sw = sp * 0.78
        # Tilted glowing holo readout monitor facing out into hangar
        add_quad_g(
            bm,
            (sx - sw * 0.5, desk_y + 0.38, z_front + 0.42),
            (sx + sw * 0.5, desk_y + 0.38, z_front + 0.42),
            (sx + sw * 0.5, desk_y + 1.18, z_front + 0.78),
            (sx - sw * 0.5, desk_y + 1.18, z_front + 0.78),
            mat_idx=mat_holo,
            uv_layer=uv,
            uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
            desired_normal_g=(0.0, 0.4, -0.9),
        )
        # Rear wall vertical tactical display screen inside alcove
        add_quad_g(
            bm,
            (sx - sw * 0.44, cy - 0.15, z_back - 0.08),
            (sx + sw * 0.44, cy - 0.15, z_back - 0.08),
            (sx + sw * 0.44, cy + in_h * 0.36, z_back - 0.08),
            (sx - sw * 0.44, cy + in_h * 0.36, z_back - 0.08),
            mat_idx=mat_holo,
            uv_layer=uv,
            uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
            desired_normal_g=(0.0, 0.0, -1.0),
        )

    # Subtle glowing cyan ceiling trim light inside control chamber
    add_crisp_box_g(bm, (cx, cy + in_h * 0.44, z_front + 0.70), (in_w * 0.72, 0.10, 0.24), mat_idx=mat_cyan, uv_layer=uv)

    # 4. Sloped Dark Reflective Observation Glass Pane (tilted 14 deg downward toward deck!)
    glass_w = width_x * 0.44
    glass_h = height_y * 0.41
    add_quad_g(
        bm,
        (cx - glass_w, cy - glass_h, z_front - 0.18),
        (cx + glass_w, cy - glass_h, z_front - 0.18),
        (cx + glass_w, cy + glass_h, z_front - 0.56),
        (cx - glass_w, cy + glass_h, z_front - 0.56),
        mat_idx=mat_glass,
        uv_layer=uv,
        uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
        desired_normal_g=(0.0, -0.24, -0.97),
    )

    # 5. Crisp Beveled Angled Viewport Mullion Struts
    n_mul = max(2, int(width_x // 4.0))
    for mi in range(1, n_mul):
        mx = cx - glass_w + (2.0 * glass_w) * (mi / float(n_mul))
        add_slim_beam_g(
            bm,
            (mx, cy - glass_h - 0.05, z_front - 0.24),
            (mx, cy + glass_h + 0.05, z_front - 0.62),
            0.22,
            0.26,
            mat_idx=mat_ti,
            uv_layer=uv,
        )


# ==============================================================================
# MAIN CIS SEPARATIST DREADNOUGHT HANGAR BAY BUILDER
# ==============================================================================
def build_cis_hangar(tex):
    mats = [
        make_mat_tex("CISDeck", alb_path=tex["deck_alb"], rgh_path=tex["deck_rgh"], nrm_path=tex["deck_nrm"], metallic=0.42, nrm_str=0.68),  # 0
        make_mat_tex("CISWallSlate", tex_set=tex["wall"], metallic=0.46, nrm_str=0.84),  # 1
        make_mat_tex("CISTitanium", tex_set=tex["titanium"], metallic=0.66, nrm_str=0.78),  # 2
        make_mat_tex("CISBlueSteel", tex_set=tex["bluesteel"], metallic=0.50, nrm_str=0.72),  # 3
        make_mat_tex("CISLightCol", alb_path=tex["lightcol_alb"], emi_path=tex["lightcol_emi"], roughness=0.20, metallic=0.10, emi_str=5.2),  # 4
        make_mat_tex("CISCeilLight", alb_path=tex["ceillight_alb"], emi_path=tex["ceillight_emi"], roughness=0.24, metallic=0.14, emi_str=3.0),  # 5
        make_mat_tex("CISCyanGlow", base_col=(0.24, 0.86, 1.0), roughness=0.16, metallic=0.08, emi_col=(0.14, 0.78, 1.0), emi_str=5.8),  # 6
        make_mat_tex("CISAmberGlow", base_col=(1.0, 0.68, 0.18), roughness=0.20, metallic=0.10, emi_col=(1.0, 0.56, 0.10), emi_str=4.6),  # 7
        make_mat_tex("CISHoloScreen", alb_path=tex["holo_alb"], emi_path=tex["holo_emi"], roughness=0.18, metallic=0.08, emi_str=5.2),  # 8
        make_mat_tex("CISControlGlass", base_col=(0.05, 0.14, 0.22), roughness=0.09, metallic=0.22, alpha=0.32),  # 9
        make_mat_tex("CISDarkTrim", base_col=(0.06, 0.08, 0.11), roughness=0.44, metallic=0.56),  # 10
    ]

    M_DECK, M_WALL, M_TI, M_BLUE, M_LCOL, M_CEIL, M_CYAN, M_AMB, M_HOLO, M_GLASS, M_DARK = range(11)

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # 1. Exact flat UV-mapped hexagonal-inlaid metallic deck strictly at gy = 0.0
    add_deck_slab(bm, deck_mat_idx=M_DECK, edge_mat_idx=M_TI, uv_layer=uv, sub_x=16, sub_z=20, slab_bottom_y=-1.2)

    # Flush ultra-low runway perimeter guide light housings (Y <= 0.032m, strictly below Y=0.05m clear zone!)
    for side in (-1.0, 1.0):
        for gz in range(-36, 30, 4):
            is_amber = (gz % 12 == 0)
            add_crisp_box_g(bm, (side * 11.80, 0.012, float(gz)), (0.34, 0.024, 1.15), mat_idx=M_TI, uv_layer=uv)
            add_crisp_box_g(
                bm,
                (side * 11.80, 0.022, float(gz)),
                (0.15, 0.012, 0.84),
                mat_idx=M_AMB if is_amber else M_CYAN,
                uv_layer=uv,
            )
    # Flush hexagonal hero pad docking markers aligned cleanly at all 6 flat-edge midpoints of outer hex!
    for k in range(6):
        ang = (k + 0.5) * (math.pi / 3.0)
        hx = HERO_PAD_X + math.cos(ang) * 8.22
        hz = HERO_PAD_Z + math.sin(ang) * 8.22
        add_crisp_box_g(bm, (hx, 0.010, hz), (0.26, 0.020, 0.92), rot_z=-ang, mat_idx=M_TI, uv_layer=uv)
        add_crisp_box_g(bm, (hx, 0.019, hz), (0.12, 0.010, 0.64), rot_z=-ang, mat_idx=M_CYAN if k % 2 == 0 else M_AMB, uv_layer=uv)

    # 2. Continuous Sweeping Curved Separatist Vaulted Hull Shell (28-segment curved arch!)
    spine_xy = compute_cis_arch_spine(wall_x_bot=26.1, wall_x_haunch=24.9, haunch_y=12.6, crown_y=22.8, arc_segs=20)
    norms_xy = arch_inward_normals(spine_xy)
    rib_zs = [-34.0, -24.5, -15.0, -5.5, 4.0, 13.5, 23.0, 32.5]
    shell_zs = [-40.5] + rib_zs + [37.5]
    add_vaulted_hull_shell(bm, shell_zs, spine_xy, norms_xy, mat_inner=M_WALL, mat_outer=M_TI, uv_layer=uv)

    # Solid outer side backup walls closing deck perimeter at X = +-32.6
    for side in (-1.0, 1.0):
        add_beveled_box_g(bm, (side * 32.5, 6.4, -1.5), (1.0, 13.2, 78.2), bevel=0.08, mat_idx=M_TI, uv_layer=uv, uv_scale=0.10)

    # 3. Eight Monumental Sweeping Curved & Faceted Separatist Arched Bulkhead Ribs!
    # Multi-stepped beveled I-girder arch cross-section (n_in, z_off)
    arch_profile_main = [
        (-2.85, -1.12),
        (-2.85, 1.12),
        (-0.45, 1.12),
        (-0.22, 0.88),
        (-0.22, 0.68),
        (0.14, 0.84),
        (0.36, 0.64),
        (0.36, -0.64),
        (0.14, -0.84),
        (-0.22, -0.68),
        (-0.22, -0.88),
        (-0.45, -1.12),
    ]
    # Narrow CIS Blue-Steel raised center spine strip inlaid along each sweeping arch rib
    arch_profile_accent = [
        (0.32, -0.34),
        (0.32, 0.34),
        (0.46, 0.24),
        (0.46, -0.24),
    ]

    for rz in rib_zs:
        add_swept_arch_rib(bm, rz, spine_xy, norms_xy, arch_profile_main, mat_idx=M_TI, uv_layer=uv, uv_scale=0.13)
        add_swept_arch_rib(bm, rz, spine_xy, norms_xy, arch_profile_accent, mat_idx=M_BLUE, uv_layer=uv, uv_scale=0.16)

        # Heavy beveled armored floor buttress feet & angled haunch knee-gussets on both sides
        for side in (-1.0, 1.0):
            # Stepped beveled pier foot anchoring sweeping arch into deck (|X| >= 25.2)
            add_beveled_box_g(bm, (side * 28.0, 1.45, rz), (4.6, 2.9, 2.65), bevel=0.16, mat_idx=M_TI, uv_layer=uv)
            add_beveled_box_g(bm, (side * 26.2, 0.62, rz), (1.85, 1.24, 3.10), bevel=0.12, mat_idx=M_WALL, uv_layer=uv)
            add_beveled_box_g(bm, (side * 25.42, 1.95, rz), (0.48, 2.40, 1.65), bevel=0.07, mat_idx=M_BLUE, uv_layer=uv)
            # Subtle glowing cyan vertical status accent strip on inner rib cheek
            add_crisp_box_g(bm, (side * 25.15, 2.15, rz), (0.08, 1.45, 0.16), mat_idx=M_CYAN, uv_layer=uv)
            # Angled armored knee-brace gusset at shoulder haunch (Y = 9.5..14.5)
            add_beveled_beam_g(bm, (side * 26.4, 9.2, rz), (side * 24.9, 13.8, rz), 1.35, 1.55, bevel=0.12, mat_idx=M_WALL, uv_layer=uv)
            # Machined collar anchor pads flanking rib base
            for oz in (-1.15, 1.15):
                add_beveled_box_g(bm, (side * 25.75, 0.28, rz + oz), (0.95, 0.56, 0.44), bevel=0.06, mat_idx=M_TI, uv_layer=uv)

    # Longitudinal structural vault purlins tying all 8 curved arch ribs into a cohesive dreadnought hull
    for st_idx in (6, 9, 12, 16, 19, 22):
        px, py = spine_xy[st_idx]
        nx, ny = norms_xy[st_idx]
        add_slim_beam_g(
            bm,
            (px - nx * 0.45, py - ny * 0.45, -39.2),
            (px - nx * 0.45, py - ny * 0.45, 36.2),
            0.52,
            0.58,
            mat_idx=M_TI,
            uv_layer=uv,
        )

    # 4. Side Wall Bays (7 deep architectural bays per side between the 8 sweeping arch ribs!)
    for side in (-1.0, 1.0):
        # Cantilevered side-wall maintenance catwalk strictly IN FRONT of recessed light columns (|X| = 26.7..28.4, Y = 7.95m)
        # Leaves a crisp 1.0m architectural light-well behind the catwalk so glowing vertical cyan columns never intersect!
        add_beveled_box_g(bm, (side * 27.55, 7.95, -0.75), (1.72, 0.36, 70.0), bevel=0.05, mat_idx=M_TI, uv_layer=uv, uv_scale=0.18)
        add_crisp_box_g(bm, (side * 26.68, 8.02, -0.75), (0.16, 0.24, 70.0), mat_idx=M_BLUE, uv_layer=uv)
        # Cantilevered beveled catwalk knee-brackets anchoring catwalk cleanly to every arch rib
        for rz in rib_zs:
            add_slim_beam_g(bm, (side * 26.85, 7.82, rz), (side * 29.2, 5.65, rz), 0.30, 0.36, mat_idx=M_TI, uv_layer=uv)
        # Sleek canted Separatist catwalk guardrails + stanchions
        add_slim_beam_g(bm, (side * 26.74, 8.98, -35.0), (side * 26.74, 8.98, 33.5), 0.08, 0.08, mat_idx=M_WALL, uv_layer=uv)
        add_slim_beam_g(bm, (side * 26.74, 8.50, -35.0), (side * 26.74, 8.50, 33.5), 0.06, 0.06, mat_idx=M_WALL, uv_layer=uv)
        for pz in range(-34, 34, 4):
            add_slim_beam_g(bm, (side * 26.74, 8.05, float(pz)), (side * 26.74, 9.02, float(pz)), 0.08, 0.08, mat_idx=M_TI, uv_layer=uv)

        for zi in range(len(rib_zs) - 1):
            z0 = rib_zs[zi]
            z1 = rib_zs[zi + 1]
            zm = 0.5 * (z0 + z1)

            # A. TWIN Recessed Tall Vertical Cyan-Blue Separatist Light Columns flanking each bay!
            for loff in (-2.75, 2.75):
                lz = zm + loff
                # Deep recessed dark-titanium vertical light-column housing frame
                add_crisp_box_g(bm, (side * 30.22, 6.8, lz), (1.15, 11.4, 1.95), mat_idx=M_TI, uv_layer=uv)
                add_crisp_box_g(bm, (side * 29.74, 6.8, lz - 0.86), (0.52, 11.2, 0.24), mat_idx=M_BLUE, uv_layer=uv)
                add_crisp_box_g(bm, (side * 29.74, 6.8, lz + 0.86), (0.52, 11.2, 0.24), mat_idx=M_BLUE, uv_layer=uv)
                # Glowing vertical cyan-blue light column diffuser face (facing inward, 100% clear behind catwalk!)
                add_quad_g(
                    bm,
                    (side * 29.60, 1.35, lz - 0.68),
                    (side * 29.60, 1.35, lz + 0.68),
                    (side * 29.60, 12.25, lz + 0.68),
                    (side * 29.60, 12.25, lz - 0.68),
                    mat_idx=M_LCOL,
                    uv_layer=uv,
                    uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
                    desired_normal_g=(-side, 0.0, 0.0),
                )
                # Physical 3D horizontal louver fins for rich parallax depth (lean crisp slats)
                for li in range(9):
                    ly = 2.15 + li * 1.18
                    add_crisp_box_g(bm, (side * 29.46, ly, lz), (0.22, 0.11, 1.48), mat_idx=M_TI, uv_layer=uv)

            # B. Central Diagonal Ribbed Separatist Wall Vents (Upper Bay Y = 5.6..12.2)
            add_crisp_box_g(bm, (side * 30.38, 9.6, zm), (0.82, 5.2, 3.6), mat_idx=M_DARK, uv_layer=uv)
            add_hex_frame_g(bm, (side * 29.98, 9.6, zm), "x", rx_out=1.85, ry_out=2.65, rx_in=1.42, ry_in=2.15, depth=0.72, mat_idx=M_TI, uv_layer=uv)
            # 7 crisp 45-degree DIAGONAL ribbed Separatist louver vent blades!
            for vi in range(-3, 4):
                vz = zm + vi * 0.42
                add_slim_beam_g(
                    bm,
                    (side * 29.82, 7.65, vz - 0.32),
                    (side * 29.82, 11.55, vz + 0.32),
                    0.12,
                    0.34,
                    mat_idx=M_WALL,
                    uv_layer=uv,
                )
            add_crisp_box_g(bm, (side * 29.96, 11.78, zm), (0.14, 0.16, 2.2), mat_idx=M_CYAN, uv_layer=uv)

            # C. Lower Armored Maintenance Alcove with Hexagonal Blast Hatch (Y = 0.0..5.4)
            if zi % 2 == 0:
                add_hex_frame_g(bm, (side * 30.08, 2.85, zm), "x", rx_out=1.95, ry_out=2.65, rx_in=1.45, ry_in=2.05, depth=0.82, mat_idx=M_TI, uv_layer=uv)
                add_crisp_box_g(bm, (side * 30.28, 2.85, zm), (0.38, 4.1, 2.9), mat_idx=M_WALL, uv_layer=uv)
                add_crisp_box_g(bm, (side * 30.04, 2.85, zm), (0.22, 1.45, 2.65), mat_idx=M_BLUE, uv_layer=uv)
                add_crisp_box_g(bm, (side * 29.90, 2.85, zm), (0.14, 3.8, 0.20), mat_idx=M_TI, uv_layer=uv)
                add_crisp_box_g(bm, (side * 29.84, 4.65, zm), (0.10, 0.14, 0.65), mat_idx=M_AMB, uv_layer=uv)
            else:
                # Heavy twin 24-segment vertical coolant/power trunk conduits with machined collar rings!
                add_crisp_box_g(bm, (side * 30.38, 3.2, zm), (0.55, 6.2, 3.6), mat_idx=M_DARK, uv_layer=uv)
                for pz_off in (-0.72, 0.72):
                    add_beveled_cyl_g(bm, (side * 29.80, 0.15, zm + pz_off), (side * 29.80, 6.8, zm + pz_off), 0.28, 0.28, segs=24, bevel=0.0, mat_idx=M_WALL, uv_layer=uv, cap=False)
                    for fy in (2.0, 4.8):
                        add_beveled_ring_g(bm, (side * 29.80, fy, zm + pz_off), "y", 0.27, 0.39, 0.24, segs=24, bevel=0.02, mat_idx=M_TI, uv_layer=uv)

            # D. Upper Curved Shoulder Haunch Diagonal Vent Grille & Glowing Cyan-White Vault Light Panels
            add_beveled_box_g(bm, (side * 25.0, 15.2, zm), (0.55, 2.85, 6.2), bevel=0.07, rot_y=side * 0.42, mat_idx=M_TI, uv_layer=uv)
            for vi in range(-3, 4):
                add_crisp_box_g(bm, (side * 24.65, 15.2, zm + vi * 0.78), (0.28, 2.45, 0.16), rot_y=side * 0.42, mat_idx=M_BLUE, uv_layer=uv)

            # Upper curved ceiling vault glowing cyan-white coffer panels (X = +-13.5..+-19.8, Y = 19.3..21.5)
            p_lo_x, p_lo_y = spine_xy[8 if side < 0 else 20]
            p_hi_x, p_hi_y = spine_xy[11 if side < 0 else 17]
            add_quad_g(
                bm,
                (p_lo_x, p_lo_y + 0.12, z0 + 1.35),
                (p_lo_x, p_lo_y + 0.12, z1 - 1.35),
                (p_hi_x, p_hi_y + 0.12, z1 - 1.35),
                (p_hi_x, p_hi_y + 0.12, z0 + 1.35),
                mat_idx=M_CEIL,
                uv_layer=uv,
                uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 0.5), (0.0, 0.5)],
                desired_normal_g=(-side * 0.48, -0.88, 0.0),
            )

            # Low-profile armored service pylons tucked strictly along outer side walls (|X| >= 25.8)
            add_beveled_box_g(bm, (side * 26.8, 0.52, zm), (1.25, 1.04, 1.85), bevel=0.09, mat_idx=M_TI, uv_layer=uv)
            add_crisp_box_g(bm, (side * 26.18, 0.62, zm), (0.10, 0.22, 0.92), mat_idx=M_AMB if zi % 2 == 0 else M_CYAN, uv_layer=uv)

    # 5. Central Vaulted Crown Glowing Cyan-White Ceiling Light Coffer Bays (Y = 22.85)
    for zi in range(len(rib_zs) - 1):
        z0 = rib_zs[zi] + 1.25
        z1 = rib_zs[zi + 1] - 1.25
        for sx in (-1.0, 1.0):
            add_quad_g(
                bm,
                (sx * 1.65, 22.86, z0),
                (sx * 6.85, 22.58, z0),
                (sx * 6.85, 22.58, z1),
                (sx * 1.65, 22.86, z1),
                mat_idx=M_CEIL,
                uv_layer=uv,
                uvs=[(0.0, 0.0), (0.5, 0.0), (0.5, 1.0), (0.0, 1.0)],
                desired_normal_g=(0.0, -1.0, 0.0),
            )
    # Central armored vaulted dorsal spine ridge + crisp cyan trim rails
    add_beveled_box_g(bm, (0.0, 22.42, -0.75), (2.6, 0.95, 72.0), bevel=0.10, mat_idx=M_TI, uv_layer=uv)
    add_crisp_box_g(bm, (0.0, 21.92, -0.75), (1.05, 0.18, 70.5), mat_idx=M_BLUE, uv_layer=uv)
    for sx in (-1.0, 1.0):
        add_crisp_box_g(bm, (sx * 1.38, 22.15, -0.75), (0.12, 0.14, 70.0), mat_idx=M_CYAN, uv_layer=uv)

    # 6. OVERHEAD VULTURE DROID / TRI-FIGHTER CEILING SUSPENSION GANTRY RAILS (Y = 17.0..22.2m!)
    track_specs = [
        (-15.6, 19.65, [-29.2, -19.7, -10.2, 8.8, 18.3]),
        (15.6, 19.65, [-29.2, -19.7, -10.2, 8.8, 18.3]),
        (-7.4, 20.95, [-29.2, -10.2, 8.8, 27.8]),
        (7.4, 20.95, [-29.2, -10.2, 8.8, 27.8]),
    ]
    for tx, ty, rack_zs in track_specs:
        for ox in (-0.72, 0.72):
            add_beveled_box_g(bm, (tx + ox, ty, -1.0), (0.36, 0.62, 68.5), bevel=0.05, mat_idx=M_TI, uv_layer=uv)
        add_crisp_box_g(bm, (tx, ty + 0.36, -1.0), (1.88, 0.24, 68.5), mat_idx=M_WALL, uv_layer=uv)
        add_beveled_cyl_g(bm, (tx, ty - 0.18, -35.0), (tx, ty - 0.18, 33.0), 0.13, 0.13, segs=24, bevel=0.0, mat_idx=M_BLUE, uv_layer=uv, cap=False)

        for rz in rib_zs:
            vault_y = 12.6 + 10.2 * math.sqrt(max(0.02, 1.0 - (tx / 24.9) ** 2))
            if vault_y > ty + 0.45:
                for ox in (-0.72, 0.72):
                    add_slim_beam_g(bm, (tx + ox, ty + 0.35, rz), (tx + ox * 1.35, vault_y + 0.2, rz), 0.24, 0.28, mat_idx=M_TI, uv_layer=uv)

        for rkz in rack_zs:
            add_vulture_droid_clamp_rack(bm, tx, ty - 0.18, rkz, M_TI, M_WALL, M_BLUE, M_CYAN, M_AMB, uv)

    # Transverse overhead structural maintenance catwalk bridges spanning the vaulted ceiling (Y = 20.1..21.3m)
    for bz in (-24.5, -5.5, 13.5):
        add_beveled_box_g(bm, (0.0, 20.45, bz), (33.5, 0.34, 1.65), bevel=0.05, mat_idx=M_TI, uv_layer=uv)
        add_crisp_box_g(bm, (0.0, 20.24, bz), (32.8, 0.14, 0.38), mat_idx=M_BLUE, uv_layer=uv)
        for oz in (-0.78, 0.78):
            add_slim_beam_g(bm, (-16.2, 21.35, bz + oz), (16.2, 21.35, bz + oz), 0.08, 0.08, mat_idx=M_WALL, uv_layer=uv)
            for px in range(-15, 16, 3):
                add_slim_beam_g(bm, (float(px), 20.60, bz + oz), (float(px), 21.38, bz + oz), 0.08, 0.08, mat_idx=M_TI, uv_layer=uv)
                if px < 15:
                    add_slim_beam_g(bm, (float(px), 20.62, bz + oz), (float(px + 3), 21.34, bz + oz), 0.06, 0.06, mat_idx=M_TI, uv_layer=uv)

    # Upper flanking ceiling service catwalks (X = +-20.2, Y = 18.8m)
    for side in (-1.0, 1.0):
        add_beveled_box_g(bm, (side * 20.4, 18.95, -1.0), (2.2, 0.32, 68.0), bevel=0.05, mat_idx=M_TI, uv_layer=uv)
        add_slim_beam_g(bm, (side * 19.35, 19.85, -34.5), (side * 19.35, 19.85, 32.5), 0.08, 0.08, mat_idx=M_WALL, uv_layer=uv)
        for pz in range(-34, 33, 4):
            add_slim_beam_g(bm, (side * 19.35, 19.05, float(pz)), (side * 19.35, 19.88, float(pz)), 0.07, 0.07, mat_idx=M_TI, uv_layer=uv)

    # 7. WIDE OPEN -Z SPACE BAY MOUTH (Z = -40.5m, 48m x 17.5m opening)
    # Framed by heavy beveled Separatist armor teeth & 24-seg Mag-Field Containment Projectors!
    ap_z = -40.0
    for side in (-1.0, 1.0):
        # Monumental beveled outer aperture piers (X = +-24.5..+-33.0, leaving X = -24.1..+24.1 100% OPEN!)
        add_beveled_box_g(bm, (side * 28.8, 11.4, ap_z - 0.1), (8.6, 23.6, 2.6), bevel=0.18, mat_idx=M_TI, uv_layer=uv, uv_scale=0.11)
        add_beveled_box_g(bm, (side * 26.8, 10.6, ap_z + 1.12), (2.4, 19.5, 0.55), bevel=0.10, mat_idx=M_BLUE, uv_layer=uv)
        # Subtle canted upper aperture corner chamfer armor fairing (starts above Y=14.4 so 48x17.5 shield fits clean!)
        add_beveled_beam_g(bm, (side * 24.6, 14.3, ap_z + 0.1), (side * 21.9, 17.95, ap_z + 0.1), 2.2, 2.6, bevel=0.14, mat_idx=M_WALL, uv_layer=uv)

        # Heavy Beveled Interlocking Separatist Armor Teeth lining vertical bay jambs
        for ty in (1.2, 4.5, 8.3, 12.1):
            add_beveled_box_g(bm, (side * 24.55, ty, ap_z + 0.35), (1.35, 1.65, 2.25), bevel=0.14, mat_idx=M_WALL, uv_layer=uv)
            add_beveled_box_g(bm, (side * 24.22, ty, ap_z + 0.85), (0.38, 1.05, 0.85), bevel=0.06, mat_idx=M_BLUE, uv_layer=uv)

        # 4 Cylindrical 24-seg Mag-Field Containment Projector Emitters on each vertical jamb!
        for ey in (2.8, 6.4, 10.2, 13.8):
            add_mag_field_emitter(
                bm,
                (side * 24.62, ey, ap_z + 0.25),
                "inward_l" if side < 0 else "inward_r",
                M_TI,
                M_BLUE,
                M_CYAN,
                uv,
            )

        # Continuous glowing cyan magnetic containment emitter bar recessed along vertical & chamfered aperture jamb
        add_crisp_box_g(bm, (side * 24.32, 7.2, ap_z - 0.18), (0.22, 14.2, 0.26), mat_idx=M_CYAN, uv_layer=uv)
        add_slim_beam_g(bm, (side * 24.30, 14.3, ap_z - 0.18), (side * 21.85, 17.72, ap_z - 0.18), 0.24, 0.26, mat_idx=M_CYAN, uv_layer=uv)
        # Floor corner amber clearance warning beacon tucked safely at |X| = 24.2
        add_beveled_box_g(bm, (side * 24.2, 0.32, -38.8), (0.95, 0.64, 0.72), bevel=0.08, mat_idx=M_TI, uv_layer=uv)
        add_crisp_box_g(bm, (side * 23.75, 0.42, -38.8), (0.12, 0.26, 0.44), mat_idx=M_AMB, uv_layer=uv)

    # Sweeping Heavy Beveled Upper Bay Lintel Fascia (Y = 17.7..23.8, keeping Y = 0..17.6 100% OPEN!)
    add_beveled_box_g(bm, (0.0, 20.85, ap_z - 0.1), (66.2, 5.9, 2.6), bevel=0.18, mat_idx=M_TI, uv_layer=uv, uv_scale=0.10)
    add_beveled_box_g(bm, (0.0, 19.65, ap_z + 1.18), (46.0, 1.65, 0.48), bevel=0.09, mat_idx=M_BLUE, uv_layer=uv)
    # Interlocking beveled Separatist armor teeth & 6 downward-facing 24-seg Mag-Field Emitters along upper bay lip!
    for tx in (-21.0, -14.0, -7.0, 0.0, 7.0, 14.0, 21.0):
        add_beveled_box_g(bm, (tx, 18.25, ap_z + 0.35), (3.1, 1.35, 2.35), bevel=0.14, mat_idx=M_WALL, uv_layer=uv)
        add_crisp_box_g(bm, (tx, 17.72, ap_z + 0.88), (1.8, 0.32, 0.92), mat_idx=M_BLUE, uv_layer=uv)
    for ex in (-17.5, -10.5, -3.5, 3.5, 10.5, 17.5):
        add_mag_field_emitter(bm, (ex, 18.18, ap_z + 0.22), "down", M_TI, M_BLUE, M_CYAN, uv)
    # Continuous glowing cyan upper & flush lower bay containment threshold strips
    add_crisp_box_g(bm, (0.0, 17.72, ap_z - 0.18), (44.8, 0.24, 0.32), mat_idx=M_CYAN, uv_layer=uv)
    add_crisp_box_g(bm, (0.0, 0.018, -39.92), (48.4, 0.036, 0.42), mat_idx=M_CYAN, uv_layer=uv)
    add_crisp_box_g(bm, (0.0, 0.014, -40.32), (49.2, 0.028, 0.28), mat_idx=M_TI, uv_layer=uv)

    # 8. ENCLOSED BACK BULKHEAD WALL (Z = +37.0m)
    # Solid curved-crown rear armor wall sealing entire hangar back
    add_beveled_box_g(bm, (0.0, 11.8, 37.35), (66.4, 24.4, 1.4), bevel=0.12, mat_idx=M_WALL, uv_layer=uv, uv_scale=0.10)
    # Heavy rear structural buttress ribs framing back bulkhead into vaulted ceiling
    for sx in (-1.0, 1.0):
        add_beveled_beam_g(bm, (sx * 24.6, 0.0, 35.8), (sx * 24.2, 12.6, 35.8), 2.2, 2.2, bevel=0.14, mat_idx=M_TI, uv_layer=uv)
        add_beveled_beam_g(bm, (sx * 24.2, 12.6, 35.8), (sx * 16.5, 20.6, 35.8), 2.1, 2.1, bevel=0.14, mat_idx=M_TI, uv_layer=uv)
        add_beveled_box_g(bm, (sx * 12.2, 11.4, 36.2), (1.85, 22.8, 1.35), bevel=0.12, mat_idx=M_TI, uv_layer=uv)

    # A. MASSIVE ARMORED SEPARATIST HEXAGONAL BLAST DOORS (X = -10.4..+10.4, Y = 0.0..10.4, Z = +35.6m)
    # Massive chamfered hexagonal outer blast frame
    add_hex_frame_g(bm, (0.0, 5.2, 35.65), "z", rx_out=11.0, ry_out=5.65, rx_in=8.85, ry_in=4.75, depth=1.75, mat_idx=M_TI, uv_layer=uv)
    add_hex_frame_g(bm, (0.0, 5.2, 34.85), "z", rx_out=9.35, ry_out=5.05, rx_in=8.55, ry_in=4.55, depth=0.45, mat_idx=M_BLUE, uv_layer=uv)
    # Twin massive vertical 24-segment hydraulic blast-door locking pistons flanking the hex frame
    for sx in (-1.0, 1.0):
        add_beveled_cyl_g(bm, (sx * 10.65, 0.25, 34.95), (sx * 10.65, 9.85, 34.95), 0.52, 0.44, segs=24, bevel=0.04, mat_idx=M_WALL, uv_layer=uv)
        for ry in (1.4, 3.8, 6.2, 8.6):
            add_beveled_ring_g(bm, (sx * 10.65, ry, 34.95), "y", 0.46, 0.68, 0.34, segs=24, bevel=0.03, mat_idx=M_TI, uv_layer=uv)

    # Left & Right Beveled Interlocking Hexagonal Blast Door Leaves
    for sx in (-1.0, 1.0):
        add_beveled_box_g(bm, (sx * 4.45, 4.95, 35.72), (8.45, 9.65, 0.92), bevel=0.12, mat_idx=M_WALL, uv_layer=uv, uv_scale=0.12)
        # Raised stepped CIS blue-steel diagonal armor plates on each blast leaf
        add_beveled_box_g(bm, (sx * 4.65, 5.10, 35.22), (6.40, 6.80, 0.36), bevel=0.10, mat_idx=M_BLUE, uv_layer=uv)
        add_beveled_box_g(bm, (sx * 4.95, 5.10, 35.02), (4.20, 4.20, 0.28), bevel=0.08, mat_idx=M_TI, uv_layer=uv)
        # Heavy horizontal hydraulic locking ribs across each door leaf
        for by in (1.8, 5.1, 8.2):
            add_beveled_box_g(bm, (sx * 4.55, by, 35.08), (7.80, 0.56, 0.44), bevel=0.06, mat_idx=M_TI, uv_layer=uv)
        # Interlocking chevron teeth along central vertical blast seam
        for cy in (2.2, 4.4, 6.6, 8.4):
            add_beveled_box_g(bm, (sx * 0.46, cy, 35.06), (1.05, 0.72, 0.42), bevel=0.07, rot_y=sx * 0.35, mat_idx=M_TI, uv_layer=uv)
        # Crisp glowing cyan & amber Separatist blast-door status chevrons!
        for dy, is_amb in ((3.4, False), (6.7, False), (5.1, True)):
            add_slim_beam_g(
                bm,
                (sx * 2.25, dy - 0.55, 34.86),
                (sx * 3.15, dy, 34.86),
                0.18,
                0.14,
                mat_idx=M_AMB if is_amb else M_CYAN,
                uv_layer=uv,
            )
            add_slim_beam_g(
                bm,
                (sx * 2.25, dy + 0.55, 34.86),
                (sx * 3.15, dy, 34.86),
                0.18,
                0.14,
                mat_idx=M_AMB if is_amb else M_CYAN,
                uv_layer=uv,
            )

    # B. FLANKING TACTICAL OBSERVATION CONTROL ALCOVES (Port & Starboard + Upper Central Command Gallery!)
    # Cleanly spaced at X = +-17.0 (width 8.2) with breathing room before the rear vertical light columns at X = +-22.5!
    for sx in (-1.0, 1.0):
        add_tactical_control_alcove(
            bm,
            cx=sx * 17.0,
            cy=7.8,
            z_front=35.45,
            width_x=8.2,
            height_y=4.2,
            depth_z=1.55,
            mat_ti=M_TI,
            mat_wall=M_WALL,
            mat_blue=M_BLUE,
            mat_dark=M_DARK,
            mat_holo=M_HOLO,
            mat_glass=M_GLASS,
            mat_cyan=M_CYAN,
            uv=uv,
        )
        # Lower armored service bulkhead & diagonal vent below each flanking control alcove
        add_hex_frame_g(bm, (sx * 17.0, 2.55, 35.95), "z", rx_out=3.4, ry_out=2.15, rx_in=2.7, ry_in=1.55, depth=0.72, mat_idx=M_TI, uv_layer=uv)
        for vi in range(-3, 4):
            add_slim_beam_g(bm, (sx * (17.0 + vi * 0.66) - 0.24, 1.15, 35.82), (sx * (17.0 + vi * 0.66) + 0.24, 3.95, 35.82), 0.14, 0.30, mat_idx=M_WALL, uv_layer=uv)

        # Flanking tall vertical cyan-blue Separatist light columns on back wall (cleanly clear of corner rib!)
        add_beveled_box_g(bm, (sx * 22.55, 6.2, 36.15), (1.75, 10.2, 0.95), bevel=0.09, mat_idx=M_TI, uv_layer=uv)
        add_quad_g(
            bm,
            (sx * 22.55 - 0.62, 1.35, 35.62),
            (sx * 22.55 + 0.62, 1.35, 35.62),
            (sx * 22.55 + 0.62, 11.05, 35.62),
            (sx * 22.55 - 0.62, 11.05, 35.62),
            mat_idx=M_LCOL,
            uv_layer=uv,
            uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
            desired_normal_g=(0.0, 0.0, -1.0),
        )
        for li in range(9):
            add_crisp_box_g(bm, (sx * 22.55, 1.95 + li * 1.05, 35.50), (1.38, 0.11, 0.20), mat_idx=M_TI, uv_layer=uv)

    # Upper Central Tactical Command Gallery overlooking the blast doors & launch corridor!
    add_tactical_control_alcove(
        bm,
        cx=0.0,
        cy=14.1,
        z_front=35.40,
        width_x=19.2,
        height_y=4.1,
        depth_z=1.60,
        mat_ti=M_TI,
        mat_wall=M_WALL,
        mat_blue=M_BLUE,
        mat_dark=M_DARK,
        mat_holo=M_HOLO,
        mat_glass=M_GLASS,
        mat_cyan=M_CYAN,
        uv=uv,
    )
    # Armored stepped bulkhead lintel hood crowning the upper command gallery (segmented glowing status strip)
    add_beveled_box_g(bm, (0.0, 17.95, 35.85), (22.6, 1.10, 0.85), bevel=0.10, mat_idx=M_TI, uv_layer=uv)
    add_beveled_box_g(bm, (0.0, 17.95, 35.45), (18.8, 0.65, 0.32), bevel=0.06, mat_idx=M_BLUE, uv_layer=uv)
    for gx_seg in (-6.5, -2.2, 2.2, 6.5):
        add_crisp_box_g(bm, (gx_seg, 17.95, 35.28), (3.2, 0.22, 0.10), mat_idx=M_CYAN, uv_layer=uv)

    # Finalize single clean triangulated multi-material mesh (ensures 100% clean glTF MikkTSpace tangents!)
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.002)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.normal_update()
    mesh = bpy.data.meshes.new("CISSeparatistHangarMesh")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("CISSeparatistHangar", mesh)
    for m in mats:
        obj.data.materials.append(m)
    bpy.context.collection.objects.link(obj)
    return obj


# ==============================================================================
# CLEARANCE VALIDATION, GLB EXPORT & GLB INSPECTION
# ==============================================================================
def validate_clearance_and_stats(obj, label):
    mesh = obj.data
    mesh.calc_loop_triangles()
    tri_count = len(mesh.loop_triangles)
    xs, ys, zs = [], [], []
    strict_prompt_viol = 0
    cam_v090_viol = 0
    launch_v090_viol = 0
    for v in mesh.vertices:
        gx, gy, gz = v.co.x, v.co.z, -v.co.y
        xs.append(gx)
        ys.append(gy)
        zs.append(gz)
        if abs(gx) < 19.0 and 0.05 < gy < 14.0 and -41.0 < gz < 24.0:
            strict_prompt_viol += 1
        if abs(gx) < 22.0 and 0.5 < gy < 14.0 and 6.0 < gz < 28.0:
            cam_v090_viol += 1
        if abs(gx) < 22.0 and 0.1 < gy < 16.0 and -41.5 < gz < 6.0:
            launch_v090_viol += 1

    aabb = ((min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs)))
    size = (aabb[1][0] - aabb[0][0], aabb[1][1] - aabb[0][1], aabb[1][2] - aabb[0][2])
    print(
        f"[CHECK] {label}: tris={tri_count} verts={len(mesh.vertices)} "
        f"strict_prompt_viol={strict_prompt_viol} cam_v090_viol={cam_v090_viol} launch_v090_viol={launch_v090_viol}"
    )
    print(
        f"[AABB]  {label} min=({aabb[0][0]:.2f}, {aabb[0][1]:.2f}, {aabb[0][2]:.2f}) "
        f"max=({aabb[1][0]:.2f}, {aabb[1][1]:.2f}, {aabb[1][2]:.2f}) "
        f"size=({size[0]:.2f}, {size[1]:.2f}, {size[2]:.2f})"
    )
    return tri_count, aabb, strict_prompt_viol, cam_v090_viol, launch_v090_viol


def export_obj_glb(obj, out_path):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_yup=True,
        export_texcoords=True,
        export_normals=True,
        export_tangents=False,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_image_quality=92,
    )


def inspect_glb(glb_path):
    size_bytes = os.path.getsize(glb_path)
    with open(glb_path, "rb") as f:
        magic, version, length = struct.unpack("<4sII", f.read(12))
        chunk_len, chunk_type = struct.unpack("<II", f.read(8))
        gltf = json.loads(f.read(chunk_len).decode("utf-8"))
    imgs = gltf.get("images", [])
    texs = gltf.get("textures", [])
    mats = gltf.get("materials", [])
    mimes = {}
    for im in imgs:
        mt = im.get("mimeType", "?")
        mimes[mt] = mimes.get(mt, 0) + 1
    mins = [1e9, 1e9, 1e9]
    maxs = [-1e9, -1e9, -1e9]
    tris = 0
    accessors = gltf.get("accessors", [])
    for m in gltf.get("meshes", []):
        for p in m.get("primitives", []):
            acc = accessors[p["attributes"]["POSITION"]]
            for k in range(3):
                mins[k] = min(mins[k], acc["min"][k])
                maxs[k] = max(maxs[k], acc["max"][k])
            if "indices" in p:
                tris += accessors[p["indices"]]["count"] // 3
    print(
        f"[GLB] {os.path.basename(glb_path)}: {size_bytes:,} bytes ({size_bytes / 1048576.0:.2f} MB) | "
        f"tris={tris} | mats={len(mats)} texs={len(texs)} imgs={len(imgs)} mimes={mimes} | "
        f"AABB min=({mins[0]:.2f}, {mins[1]:.2f}, {mins[2]:.2f}) max=({maxs[0]:.2f}, {maxs[1]:.2f}, {maxs[2]:.2f})"
    )
    return size_bytes, tris, (mins, maxs)


# ==============================================================================
# BLENDER 5.3 EEVEE VISUAL VERIFICATION (IMPORTS ACTUAL EXPORTED GLB!)
# ==============================================================================
def render_verification_shots(glb_path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb_path)

    # Restore translucent blend mode on imported CISControlGlass for Eevee preview
    for mat in bpy.data.materials:
        if "CISControlGlass" in mat.name:
            if hasattr(mat, "surface_render_method"):
                mat.surface_render_method = "BLENDED"
            elif hasattr(mat, "blend_method"):
                mat.blend_method = "BLEND"

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.25

    if hasattr(scene.eevee, "use_raytracing"):
        scene.eevee.use_raytracing = True
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 64

    # Deep space backdrop outside open -Z bay mouth
    world = bpy.data.worlds.new("CISDeepSpace")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = (0.015, 0.032, 0.058, 1.0)
    bg.inputs["Strength"].default_value = 0.35

    def add_point_g(name, pos_g, energy, col, radius=1.5, shadow=False):
        ld = bpy.data.lights.new(name, "POINT")
        ld.energy = energy
        ld.color = col
        ld.shadow_soft_size = radius
        ld.use_shadow = shadow
        lo = bpy.data.objects.new(name, ld)
        lo.location = g2b(*pos_g)
        scene.collection.objects.link(lo)

    def add_spot_g(name, pos_g, tgt_g, energy, col, spot_deg=65.0, blend=0.45, radius=1.2, shadow=True):
        ld = bpy.data.lights.new(name, "SPOT")
        ld.energy = energy
        ld.color = col
        ld.spot_size = math.radians(spot_deg)
        ld.spot_blend = blend
        ld.shadow_soft_size = radius
        ld.use_shadow = shadow
        lo = bpy.data.objects.new(name, ld)
        p0 = g2b(*pos_g)
        p1 = g2b(*tgt_g)
        lo.location = p0
        lo.rotation_euler = (p1 - p0).to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(lo)

    # Match Godot main_menu.gd dramatic CIS dreadnought hangar lighting (shadows on 2 hero spots only -> zero shadow buffer overflow!)
    add_spot_g("HeroKeySpot", (-5.5, 16.8, 10.5), (1.8, 0.5, 2.0), 40000.0, (0.86, 0.94, 1.0), spot_deg=72.0, blend=0.45, radius=2.0, shadow=True)
    add_spot_g("BayMouthRimSpot", (10.0, 12.5, -34.0), (0.0, 3.0, 6.0), 32000.0, (0.28, 0.78, 1.0), spot_deg=76.0, blend=0.50, radius=2.2, shadow=True)
    add_point_g("BayCyanBounce", (0.0, 8.5, -34.5), 22000.0, (0.20, 0.72, 1.0), radius=3.0, shadow=False)
    add_point_g("SideFillPort", (-19.5, 9.0, -6.0), 10500.0, (0.32, 0.76, 1.0), radius=2.5, shadow=False)
    add_point_g("SideFillStbd", (19.5, 9.0, -6.0), 10500.0, (0.32, 0.76, 1.0), radius=2.5, shadow=False)
    add_point_g("RearFillLeft", (-11.0, 9.5, 23.0), 9500.0, (0.58, 0.80, 1.0), radius=1.8, shadow=False)
    add_point_g("RearFillRight", (11.0, 9.5, 23.0), 9500.0, (0.58, 0.80, 1.0), radius=1.8, shadow=False)
    add_point_g("OverheadVaultFill", (0.0, 18.5, -8.0), 12000.0, (0.68, 0.88, 1.0), radius=3.5, shadow=False)
    add_point_g("RearDoorAccent", (0.0, 5.2, 29.5), 7200.0, (0.40, 0.82, 1.0), radius=1.6, shadow=False)

    cam_d = bpy.data.cameras.new("VerifyCam")
    cam_d.clip_start = 0.2
    cam_d.clip_end = 400.0
    cam_o = bpy.data.objects.new("VerifyCam", cam_d)
    scene.collection.objects.link(cam_o)
    scene.camera = cam_o

    def render_shot(filename, pos_g, tgt_g, lens=24.0):
        p0 = g2b(*pos_g)
        p1 = g2b(*tgt_g)
        cam_o.location = p0
        cam_d.lens = lens
        cam_o.rotation_euler = (p1 - p0).to_track_quat("-Z", "Y").to_euler()
        out_p = os.path.join(VERIFY_DIR, filename)
        scene.render.filepath = out_p
        bpy.ops.render.render(write_still=True)
        print(f"[RENDER] Saved {out_p}")
        return out_p

    # Shot 1: Main menu hero camera perspective looking across hero pad (1.8, 0, 3.5) toward open -Z bay mouth
    p1 = render_shot("cis_hangar_hero_cam.png", (-10.5, 4.7, 17.8), (1.8, 4.4, -12.0), lens=23.0)
    # Shot 2: Rear bay view looking back toward massive hexagonal blast doors, control alcoves & overhead droid racks
    p2 = render_shot("cis_hangar_rear_bay.png", (7.5, 6.2, -18.0), (0.0, 8.2, 35.0), lens=22.0)
    return p1, p2


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    print("=== Generating CIS Dreadnought Hangar PBR textures in", TEX_DIR, "===")
    tex = generate_cis_textures()

    print("=== Building CIS Separatist Dreadnought Hangar Bay ===")
    obj = build_cis_hangar(tex)
    tri_count, aabb, v_strict, v_cam, v_launch = validate_clearance_and_stats(obj, "cis_separatist_hangar.glb")
    if v_strict > 0 or v_cam > 0 or v_launch > 0:
        raise RuntimeError(
            f"Clearance violation detected! strict={v_strict} cam_v090={v_cam} launch_v090={v_launch}"
        )

    export_obj_glb(obj, OUT_GLB)
    inspect_glb(OUT_GLB)

    print("=== Rendering Blender 5.3 Eevee Verification PNGs ===")
    render_verification_shots(OUT_GLB)
    print("=== CIS SEPARATIST HANGAR BUILD & VERIFICATION COMPLETE ===")


if __name__ == "__main__":
    main()
