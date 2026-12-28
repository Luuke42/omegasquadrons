# Build AAA Star Wars Hangar GLBs for Godot Squadrons v0.9.0 in Blender 5.3.1
# Exports:
#   assets/hangars/rebel_home_one_hangar.glb
#   assets/hangars/venator_republic_hangar.glb
#   assets/hangars/imperial_isd_hangar.glb
#   assets/hangars/textures/*.jpg
#
# Coordinate convention (Blender Z-up -> glTF Y-up default export_yup=True):
#   Godot (gx, gy, gz)  <->  Blender (bx = gx, by = -gz, bz = gy)
#   - Hero pad centered at (0, 0, 0), flat deck at gy = 0.0 (bz = 0.0)
#   - Open space bay aperture at -Z (gz = -40m -> by = +40m)
#   - Enclosed back wall at +Z (gz = +37m -> by = -37m)
#   - Clear zone: X -22..+22, Y 0.5..14, Z +6..+28 (plus launch lane Z -42..+6)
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

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
HANGAR_DIR = os.path.join(ROOT_DIR, "assets", "hangars")
TEX_DIR = os.path.join(HANGAR_DIR, "textures")
os.makedirs(HANGAR_DIR, exist_ok=True)
os.makedirs(TEX_DIR, exist_ok=True)

# Deck extents in Godot world meters (mapped via bx = gx, by = -gz)
DECK_X_MIN = -33.0
DECK_X_MAX = 33.0
DECK_GZ_MIN = -40.5  # open space bay edge (Blender +Y = +40.5)
DECK_GZ_MAX = 37.5   # back wall edge (Blender -Y = -37.5)


def g2b(gx, gy, gz):
    return Vector((gx, -gz, gy))


def clamp01(arr):
    return np.clip(arr, 0.0, 1.0)


def save_jpg_rgb(path, arr_float, quality=92, subsampling=2):
    u8 = np.clip(arr_float * 255.0 + 0.5, 0, 255).astype(np.uint8)
    img = Image.fromarray(u8, mode="RGB")
    img.save(path, format="JPEG", quality=quality, optimize=True, subsampling=subsampling)
    return path


def save_jpg_gray(path, arr_float, quality=92):
    u8 = np.clip(arr_float * 255.0 + 0.5, 0, 255).astype(np.uint8)
    rgb = np.stack([u8, u8, u8], axis=-1)
    img = Image.fromarray(rgb, mode="RGB")
    img.save(path, format="JPEG", quality=quality, optimize=True, subsampling=2)
    return path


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
        acc += tileable_value_noise(h, w, g, g, seed + i * 31) * amp
        norm += amp
        amp *= 0.5
    return acc / max(norm, 1e-6)


def height_to_normal(height_map, strength=3.5):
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
    # row 0 = top of image = v_blender 1.0 = by +40.5 = gz -40.5 (open bay)
    v_top = np.linspace(0.0, 1.0, h, endpoint=False, dtype=np.float32) + 0.5 / h
    gx = DECK_X_MIN + u[None, :] * (DECK_X_MAX - DECK_X_MIN)
    gz = DECK_GZ_MIN + v_top[:, None] * (DECK_GZ_MAX - DECK_GZ_MIN)
    gx = np.broadcast_to(gx, (h, w)).copy()
    gz = np.broadcast_to(gz, (h, w)).copy()
    return gx, gz


def rect_border_mask(gx, gz, x0, x1, z0, z1, width):
    in_outer = (gx >= x0) & (gx <= x1) & (gz >= z0) & (gz <= z1)
    in_inner = (gx >= x0 + width) & (gx <= x1 - width) & (gz >= z0 + width) & (gz <= z1 - width)
    return in_outer & (~in_inner)


def rect_fill_mask(gx, gz, x0, x1, z0, z1):
    return (gx >= x0) & (gx <= x1) & (gz >= z0) & (gz <= z1)


def ring_mask(gx, gz, cx, cz, r_in, r_out):
    d = np.sqrt((gx - cx) ** 2 + (gz - cz) ** 2)
    return (d >= r_in) & (d <= r_out)


def make_panel_grid(gx, gz, pw, pl, seam_w=0.055, stagger=0.5, seed=101):
    row_id = np.floor(gz / pl).astype(np.int32)
    gx_s = gx + (row_id & 1).astype(np.float32) * (pw * stagger)
    col_id = np.floor(gx_s / pw).astype(np.int32)
    fx = (gx_s / pw) % 1.0
    fz = (gz / pl) % 1.0
    sx = np.minimum(fx, 1.0 - fx) * pw
    sz = np.minimum(fz, 1.0 - fz) * pl
    seam = np.clip(1.0 - np.minimum(sx, sz) / seam_w, 0.0, 1.0)
    # Deterministic per-panel tint
    c64 = col_id.astype(np.int64)
    r64 = row_id.astype(np.int64)
    hval = ((c64 * 73856093) ^ (r64 * 19349663) ^ np.int64(seed * 83492791)) & 0xFFFF
    tint = (hval.astype(np.float32) / 65535.0) - 0.5
    # Corner rivets / bolt indentations
    rx = np.abs(sx - 0.20)
    rz = np.abs(sz - 0.20)
    rivet = (rx < 0.045) & (rz < 0.045)
    return seam, tint, rivet.astype(np.float32)


def make_wall_texture_set(prefix, base_rgb, seam_dark, rgh_base, rgh_span, seed, panel_cells=(8, 8), streak_amt=0.14):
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
    seam_x = np.clip(1.0 - np.minimum(fx, 1.0 - fx) / 0.018, 0.0, 1.0)
    seam_y = np.clip(1.0 - np.minimum(fy, 1.0 - fy) / 0.018, 0.0, 1.0)
    seam = np.maximum(seam_x, seam_y)

    # Sub-panel groove lines
    sub_x = np.clip(1.0 - np.abs(fx - 0.5) / 0.008, 0.0, 1.0) * 0.45
    sub_y = np.clip(1.0 - np.abs(fy - 0.34) / 0.008, 0.0, 1.0) * 0.35
    groove = np.maximum(seam, np.maximum(sub_x, sub_y))

    c64 = col_id.astype(np.int64)
    r64 = row_id.astype(np.int64)
    hval = ((c64 * 19349663) ^ (r64 * 73856093) ^ np.int64(seed * 2654435761)) & 0xFFFF
    ptint = (hval.astype(np.float32) / 65535.0) - 0.5

    noise_lo = fbm_tileable(h, w, 8, 4, seed + 7)
    noise_hi = fbm_tileable(h, w, 32, 3, seed + 41)
    # Vertical oil/rain grime streaks
    streak_n = tileable_value_noise(h, w, 4, 48, seed + 93)
    streak = np.clip((streak_n - 0.42) * 2.2, 0.0, 1.0) * (0.45 + 0.55 * noise_lo) * streak_amt

    # Bolt dots near panel corners
    bx = np.minimum(np.abs(fx - 0.06), np.abs(fx - 0.94))
    by = np.minimum(np.abs(fy - 0.06), np.abs(fy - 0.94))
    rivet = ((bx < 0.011) & (by < 0.011)).astype(np.float32)

    base = np.zeros((h, w, 3), dtype=np.float32)
    mod = 1.0 + ptint * 0.14 + (noise_lo - 0.5) * 0.18 + (noise_hi - 0.5) * 0.08 - streak
    for c in range(3):
        base[:, :, c] = base_rgb[c] * mod
    base *= (1.0 - groove[:, :, None] * (1.0 - seam_dark))
    base -= rivet[:, :, None] * 0.055
    # Subtle bevel highlight along top/left edges of panels
    bev = ((fy > 0.018) & (fy < 0.036)).astype(np.float32) * 0.055
    base += bev[:, :, None]

    rgh = rgh_base + ptint * 0.08 + (noise_lo - 0.5) * rgh_span + (noise_hi - 0.5) * 0.07 + groove * 0.22 + streak * 0.20
    ht = 0.65 + ptint * 0.08 + (noise_hi - 0.5) * 0.07 - groove * 0.48 - rivet * 0.16 + bev * 0.4
    nrm = height_to_normal(clamp01(ht), strength=3.4)

    alb_p = os.path.join(TEX_DIR, f"{prefix}_alb.jpg")
    rgh_p = os.path.join(TEX_DIR, f"{prefix}_rgh.jpg")
    nrm_p = os.path.join(TEX_DIR, f"{prefix}_nrm.jpg")
    save_jpg_rgb(alb_p, clamp01(base), quality=92)
    save_jpg_gray(rgh_p, clamp01(rgh), quality=90)
    save_jpg_rgb(nrm_p, nrm, quality=95, subsampling=0)
    return {"alb": alb_p, "rgh": rgh_p, "nrm": nrm_p}


def generate_rebel_textures():
    paths = {}
    # 1. Rebel 2048x2048 deck with crisp painted yellow pad ring, side pads, taxi lanes
    w = 2048
    h = 2048
    gx, gz = deck_world_grids(h, w)
    seam, ptint, rivet = make_panel_grid(gx, gz, pw=4.0, pl=4.8, seam_w=0.075, stagger=0.5, seed=303)
    seam_sm, _, _ = make_panel_grid(gx, gz, pw=2.0, pl=2.4, seam_w=0.032, stagger=0.0, seed=309)
    n_lo = fbm_tileable(h, w, 10, 4, 311)
    n_hi = fbm_tileable(h, w, 40, 3, 337)
    wear = fbm_tileable(h, w, 18, 4, 353)

    # Medium-dark weathered battleship steel deck (slightly lighter/warmer along launch runway like Ref 2)
    in_runway = np.clip(1.0 - np.abs(gx) / 14.5, 0.0, 1.0)
    base = np.zeros((h, w, 3), dtype=np.float32)
    base[:, :, 0] = 0.21 + in_runway * 0.055
    base[:, :, 1] = 0.225 + in_runway * 0.055
    base[:, :, 2] = 0.255 + in_runway * 0.045
    mod = 1.0 + ptint * 0.12 + (n_lo - 0.5) * 0.22 + (n_hi - 0.5) * 0.10
    base *= mod[:, :, None]

    # Oil / scorch grime under hero pad & launch tracks
    scorch_c = np.exp(-((gx / 6.2) ** 2 + (gz / 7.5) ** 2)) * (0.35 + 0.65 * wear)
    scorch_l = np.exp(-(((gx + 3.2) / 2.2) ** 2 + ((gz + 16.0) / 14.0) ** 2)) * wear * 0.45
    scorch_r = np.exp(-(((gx - 3.2) / 2.2) ** 2 + ((gz + 16.0) / 14.0) ** 2)) * wear * 0.45
    scorch = clamp01(scorch_c * 0.30 + scorch_l + scorch_r)
    base *= (1.0 - scorch[:, :, None] * 0.42)

    # Dark outer edge framing near alcoves and bay lip
    edge_dark = clamp01((np.abs(gx) - 21.5) / 6.0) * 0.32
    base *= (1.0 - edge_dark[:, :, None])

    # Grime panel grooves
    groove = np.maximum(seam, seam_sm * 0.55)
    base *= (1.0 - groove[:, :, None] * 0.52)
    base -= rivet[:, :, None] * 0.045

    # Paint wear mask (crisp yet lived-in scuffed yellow paint like Ref 1 & 2!)
    chip = clamp01(0.55 + (wear - 0.30) * 0.95) * (0.82 + 0.18 * (1.0 - n_hi * 0.6))

    yellow = np.zeros_like(base)
    yellow_mask = np.zeros((h, w), dtype=np.float32)

    # Hero circular landing pad ring around (0, 0)
    r_hero_main = ring_mask(gx, gz, 0.0, 0.0, 8.15, 8.75)
    r_hero_in = ring_mask(gx, gz, 0.0, 0.0, 5.85, 6.08)
    ang = np.arctan2(gx, -gz)
    dash_in = (np.sin(ang * 12.0) > -0.15)
    hero_ticks = ((np.abs(gx) < 0.22) & (np.abs(gz) > 6.1) & (np.abs(gz) < 9.4)) | (
        (np.abs(gz) < 0.22) & (np.abs(gx) > 6.1) & (np.abs(gx) < 9.4)
    )
    yellow_mask = np.maximum(yellow_mask, (r_hero_main | (r_hero_in & dash_in) | hero_ticks).astype(np.float32))

    # Flanking parking pad rings (like Ref 1 & 2!)
    for px, pz, pr in [(-18.5, -18.5, 5.5), (18.5, -18.5, 5.5), (-18.5, 13.0, 5.2), (18.5, 13.0, 5.2)]:
        yellow_mask = np.maximum(yellow_mask, ring_mask(gx, gz, px, pz, pr - 0.36, pr).astype(np.float32))
        yellow_mask = np.maximum(yellow_mask, ring_mask(gx, gz, px, pz, pr - 1.6, pr - 1.48).astype(np.float32))
        # Rectangular pad apron line
        yellow_mask = np.maximum(
            yellow_mask,
            rect_border_mask(gx, gz, px - pr - 1.2, px + pr + 1.2, pz - pr - 1.2, pz + pr + 1.2, 0.24).astype(np.float32),
        )

    # Taxi lane borders running along launch corridor
    lane_l = rect_fill_mask(gx, gz, -11.35, -10.85, -36.5, 31.5)
    lane_r = rect_fill_mask(gx, gz, 10.85, 11.35, -36.5, 31.5)
    inner_l = rect_fill_mask(gx, gz, -10.45, -10.22, -35.0, 28.0) & (np.sin(gz * 1.1) > -0.3)
    inner_r = rect_fill_mask(gx, gz, 10.22, 10.45, -35.0, 28.0) & (np.sin(gz * 1.1) > -0.3)
    # Crossbay taxi connectors
    cross_1 = rect_fill_mask(gx, gz, -25.0, -11.2, -2.5, -2.18) | rect_fill_mask(gx, gz, 11.2, 25.0, -2.5, -2.18)
    cross_2 = rect_fill_mask(gx, gz, -25.0, -11.2, 2.18, 2.5) | rect_fill_mask(gx, gz, 11.2, 25.0, 2.18, 2.5)
    yellow_mask = np.maximum(yellow_mask, (lane_l | lane_r | inner_l | inner_r | cross_1 | cross_2).astype(np.float32))

    # Forward bay launch chevrons guiding toward -Z
    for cz in (-13.5, -20.5, -27.5):
        chev = (np.abs(np.abs(gx) * 0.55 + (gz - cz)) < 0.28) & (np.abs(gx) < 4.2) & (gz <= cz + 0.3)
        yellow_mask = np.maximum(yellow_mask, chev.astype(np.float32))

    # Hazard stripe threshold just inside the -Z open space bay lip
    haz_band = rect_fill_mask(gx, gz, -24.2, 24.2, -38.8, -37.2)
    haz_diag = ((np.floor((gx + gz) * 0.72) % 2) == 0)
    yellow_mask = np.maximum(yellow_mask, (haz_band & haz_diag).astype(np.float32))

    # Subtle faded grey-white centerline dashes from hero pad out to space bay
    cl_dash = (np.abs(gx) < 0.20) & (gz > -36.0) & (gz < -9.2) & (((gz * 0.45) % 1.0) < 0.48)
    cl_mask = cl_dash.astype(np.float32) * (0.58 * chip)
    base = base * (1.0 - cl_mask[:, :, None]) + np.array([0.74, 0.76, 0.78], dtype=np.float32)[None, None, :] * cl_mask[:, :, None]

    # Painted Rebel yellow (bold crisp weathered gold-yellow!)
    paint_w = clamp01(yellow_mask * (0.94 * chip) * (1.0 - groove * 0.42))
    yellow[:, :, 0] = 0.92 - n_hi * 0.07
    yellow[:, :, 1] = 0.66 - n_hi * 0.08
    yellow[:, :, 2] = 0.11 - n_hi * 0.02
    base = base * (1.0 - paint_w[:, :, None]) + yellow * paint_w[:, :, None]

    # Dark mechanical lip border along Z = -40.5..-38.9
    lip_dark = (gz < -38.9).astype(np.float32)
    base *= (1.0 - lip_dark[:, :, None] * 0.55)

    rgh = 0.44 + ptint * 0.09 + (n_lo - 0.5) * 0.18 + groove * 0.24 - scorch * 0.10 + paint_w * 0.06
    # Downsample height map to 1024x1024 for rgh/nrm to stay crisp and flush
    ht_full = 0.66 + ptint * 0.04 + (n_hi - 0.5) * 0.04 - groove * 0.34 - rivet * 0.12 + paint_w * 0.02
    ht_1k = ht_full.reshape(1024, 2, 1024, 2).mean(axis=(1, 3))
    rgh_1k = rgh.reshape(1024, 2, 1024, 2).mean(axis=(1, 3))
    nrm_1k = height_to_normal(clamp01(ht_1k), strength=2.2)

    paths["rebel_deck_alb"] = save_jpg_rgb(os.path.join(TEX_DIR, "rebel_deck_alb.jpg"), clamp01(base), quality=92)
    paths["rebel_deck_rgh"] = save_jpg_gray(os.path.join(TEX_DIR, "rebel_deck_rgh.jpg"), clamp01(rgh_1k), quality=90)
    paths["rebel_deck_nrm"] = save_jpg_rgb(os.path.join(TEX_DIR, "rebel_deck_nrm.jpg"), nrm_1k, quality=95, subsampling=0)

    # 2. Rebel battleship-grey wall & bulkhead plates
    paths["rebel_wall"] = make_wall_texture_set(
        "rebel_wall", base_rgb=(0.30, 0.33, 0.37), seam_dark=0.38, rgh_base=0.52, rgh_span=0.22, seed=401, panel_cells=(8, 6), streak_amt=0.18
    )
    # 3. Rebel lighter industrial steel for catwalks/lattice trusses
    paths["rebel_truss"] = make_wall_texture_set(
        "rebel_truss", base_rgb=(0.50, 0.52, 0.53), seam_dark=0.42, rgh_base=0.44, rgh_span=0.20, seed=419, panel_cells=(6, 6), streak_amt=0.10
    )
    # 4. ROTJ Home One overhead ceiling rectangular light-panel grid (emission)
    cw, ch = 1024, 1024
    u = np.linspace(0.0, 1.0, cw, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, ch, endpoint=False, dtype=np.float32)
    uu, vv = np.meshgrid(u, v)
    cols = 10
    rows = 14
    fx = (uu * cols) % 1.0
    fy = (vv * rows) % 1.0
    # Crisp rectangular glowing coffers inside dark battleship-grey structural dividers
    cell = (fx > 0.20) & (fx < 0.80) & (fy > 0.24) & (fy < 0.76)
    soft_x = np.clip(1.0 - np.abs(fx - 0.5) / 0.30, 0.0, 1.0)
    soft_y = np.clip(1.0 - np.abs(fy - 0.5) / 0.26, 0.0, 1.0)
    core = cell.astype(np.float32) * (0.65 + 0.35 * np.sqrt(soft_x * soft_y))
    # Subtle alternating dimming on 6% of tiles for authentic lived-in OT look
    cid = np.floor(uu * cols).astype(np.int32)
    rid = np.floor(vv * rows).astype(np.int32)
    mask_off = ((((cid * 37 + rid * 17) ^ 13) % 29) == 0).astype(np.float32)
    core *= (1.0 - mask_off * 0.72)

    ceil_alb = np.zeros((ch, cw, 3), dtype=np.float32)
    ceil_alb[:, :, 0] = 0.14 + core * 0.80
    ceil_alb[:, :, 1] = 0.16 + core * 0.82
    ceil_alb[:, :, 2] = 0.20 + core * 0.80
    ceil_emi = np.zeros((ch, cw, 3), dtype=np.float32)
    ceil_emi[:, :, 0] = core * 0.86
    ceil_emi[:, :, 1] = core * 0.94
    ceil_emi[:, :, 2] = core * 1.00
    paths["rebel_ceil_alb"] = save_jpg_rgb(os.path.join(TEX_DIR, "rebel_ceiling_alb.jpg"), clamp01(ceil_alb), quality=92)
    paths["rebel_ceil_emi"] = save_jpg_rgb(os.path.join(TEX_DIR, "rebel_ceiling_emi.jpg"), clamp01(ceil_emi), quality=92)
    return paths


def generate_venator_textures():
    paths = {}
    w = 2048
    h = 2048
    gx, gz = deck_world_grids(h, w)
    seam, ptint, rivet = make_panel_grid(gx, gz, pw=3.5, pl=4.2, seam_w=0.055, stagger=0.5, seed=503)
    seam_lg, _, _ = make_panel_grid(gx, gz, pw=7.0, pl=8.4, seam_w=0.095, stagger=0.0, seed=509)
    n_lo = fbm_tileable(h, w, 12, 4, 521)
    n_hi = fbm_tileable(h, w, 40, 3, 541)
    wear = fbm_tileable(h, w, 16, 4, 563)

    # Clean warm-light-grey naval Republic flight deck (matches Ep III ref!)
    base = np.zeros((h, w, 3), dtype=np.float32)
    base[:, :, 0] = 0.50
    base[:, :, 1] = 0.495
    base[:, :, 2] = 0.485
    # Darker gunmetal flank maintenance apron zones (|x| > 16)
    flank = clamp01((np.abs(gx) - 13.5) / 2.5)
    base[:, :, 0] -= flank * 0.21
    base[:, :, 1] -= flank * 0.19
    base[:, :, 2] -= flank * 0.16
    # Subtle cooler steel tint approaching the magnetic bay shield at -Z
    bay_cool = clamp01((-gz - 28.0) / 11.0)
    base[:, :, 0] -= bay_cool * 0.08
    base[:, :, 1] -= bay_cool * 0.03
    base[:, :, 2] += bay_cool * 0.04

    mod = 1.0 + ptint * 0.09 + (n_lo - 0.5) * 0.14 + (n_hi - 0.5) * 0.07
    base *= mod[:, :, None]

    # Mild hero pad blast/service scuff
    scuff = np.exp(-((gx / 6.0) ** 2 + (gz / 6.5) ** 2)) * wear * 0.18
    base *= (1.0 - scuff[:, :, None])

    groove = np.maximum(seam * 0.72, seam_lg)
    base *= (1.0 - groove[:, :, None] * 0.46)
    base -= rivet[:, :, None] * 0.03

    # Lighter cream-silver recessed landing pad plate inside the crimson border (Ref 3!)
    hero_inner = rect_fill_mask(gx, gz, -8.8, 8.8, -8.8, 8.8)
    base = np.where(hero_inner[:, :, None], base * 1.12, base)

    # Iconic deep crimson-maroon borders, lane stripes & bay pad outlines
    crimson_mask = np.zeros((h, w), dtype=np.float32)
    # Hero pad thick crimson border with chamfered outer corners
    hero_box = rect_border_mask(gx, gz, -9.85, 9.85, -9.85, 9.85, 0.92)
    chamfer = (np.abs(gx) + np.abs(gz)) < 17.8
    crimson_mask = np.maximum(crimson_mask, (hero_box & chamfer).astype(np.float32))
    # Subtle inner thin crimson ring inside the hero pad
    crimson_mask = np.maximum(crimson_mask, ring_mask(gx, gz, 0.0, 0.0, 6.2, 6.46).astype(np.float32))
    # Side parking pads framed in crimson
    for px, pz, hw, hl in [(-19.5, -18.0, 5.4, 7.0), (19.5, -18.0, 5.4, 7.0), (-19.5, 13.0, 5.2, 6.8), (19.5, 13.0, 5.2, 6.8)]:
        crimson_mask = np.maximum(crimson_mask, rect_border_mask(gx, gz, px - hw, px + hw, pz - hl, pz + hl, 0.65).astype(np.float32))
        inner_pad = rect_fill_mask(gx, gz, px - hw + 0.72, px + hw - 0.72, pz - hl + 0.72, pz + hl - 0.72)
        base = np.where(inner_pad[:, :, None], base * 1.24, base)

    # Primary Republic longitudinal crimson runway lane borders
    lane_l = rect_fill_mask(gx, gz, -12.3, -11.45, -36.5, 33.5)
    lane_r = rect_fill_mask(gx, gz, 11.45, 12.3, -36.5, 33.5)
    crimson_mask = np.maximum(crimson_mask, (lane_l | lane_r).astype(np.float32))
    # Forward launch lane center stripes
    dash_c = (np.abs(gx) < 0.34) & (gz < -10.8) & (gz > -36.5) & (((gz * 0.35) % 1.0) < 0.55)
    crimson_mask = np.maximum(crimson_mask, dash_c.astype(np.float32))
    # Transverse crimson stripes at back & front of launch runway
    trans_b = rect_fill_mask(gx, gz, -23.5, 23.5, 28.5, 29.35)
    trans_f = rect_fill_mask(gx, gz, -24.0, -11.4, -36.8, -36.0) | rect_fill_mask(gx, gz, 11.4, 24.0, -36.8, -36.0)
    crimson_mask = np.maximum(crimson_mask, (trans_b | trans_f).astype(np.float32))

    # Subtle white-silver flanking trim lines next to crimson borders
    trim_mask = (
        rect_fill_mask(gx, gz, -11.35, -11.12, -36.5, 33.5)
        | rect_fill_mask(gx, gz, 11.12, 11.35, -36.5, 33.5)
        | (rect_border_mask(gx, gz, -8.85, 8.85, -8.85, 8.85, 0.16) & ((np.abs(gx) + np.abs(gz)) < 16.6))
    ).astype(np.float32) * (1.0 - groove * 0.5)
    base = base * (1.0 - trim_mask[:, :, None] * 0.72) + np.array([0.82, 0.84, 0.86], dtype=np.float32)[None, None, :] * (trim_mask[:, :, None] * 0.72)

    # Apply rich deep Republic crimson-maroon (never washed out under bright lighting!)
    paint_chip = clamp01(0.45 + (wear - 0.18) * 1.15)
    cm = clamp01(crimson_mask * (0.96 * (0.86 + 0.14 * paint_chip)) * (1.0 - groove * 0.35))
    crim_rgb = np.zeros_like(base)
    crim_rgb[:, :, 0] = 0.41 - n_hi * 0.04
    crim_rgb[:, :, 1] = 0.052 - n_hi * 0.010
    crim_rgb[:, :, 2] = 0.082 - n_hi * 0.014
    base = base * (1.0 - cm[:, :, None]) + crim_rgb * cm[:, :, None]

    # Dark gunmetal magnetic shield containment trench along -Z lip
    lip_mask = (gz < -38.6).astype(np.float32)
    base = base * (1.0 - lip_mask[:, :, None] * 0.70)

    rgh = 0.34 + ptint * 0.06 + (n_lo - 0.5) * 0.12 + groove * 0.22 - cm * 0.04 + scuff * 0.08
    ht_full = 0.68 + ptint * 0.03 + (n_hi - 0.5) * 0.03 - groove * 0.30 - rivet * 0.08
    ht_1k = ht_full.reshape(1024, 2, 1024, 2).mean(axis=(1, 3))
    rgh_1k = rgh.reshape(1024, 2, 1024, 2).mean(axis=(1, 3))
    nrm_1k = height_to_normal(clamp01(ht_1k), strength=1.9)

    paths["ven_deck_alb"] = save_jpg_rgb(os.path.join(TEX_DIR, "venator_deck_alb.jpg"), clamp01(base), quality=92)
    paths["ven_deck_rgh"] = save_jpg_gray(os.path.join(TEX_DIR, "venator_deck_rgh.jpg"), clamp01(rgh_1k), quality=90)
    paths["ven_deck_nrm"] = save_jpg_rgb(os.path.join(TEX_DIR, "venator_deck_nrm.jpg"), nrm_1k, quality=95, subsampling=0)

    # Clean Republic naval slate-blue-grey walls & darker structural trim
    paths["ven_wall"] = make_wall_texture_set(
        "venator_wall", base_rgb=(0.35, 0.39, 0.44), seam_dark=0.45, rgh_base=0.40, rgh_span=0.16, seed=577, panel_cells=(8, 6), streak_amt=0.09
    )
    paths["ven_dark"] = make_wall_texture_set(
        "venator_dark", base_rgb=(0.17, 0.21, 0.26), seam_dark=0.48, rgh_base=0.38, rgh_span=0.15, seed=587, panel_cells=(6, 6), streak_amt=0.08
    )
    paths["ven_crimson"] = make_wall_texture_set(
        "venator_crimson", base_rgb=(0.48, 0.09, 0.13), seam_dark=0.52, rgh_base=0.36, rgh_span=0.12, seed=599, panel_cells=(6, 4), streak_amt=0.06
    )

    # Republic angular ceiling bank lights
    cw, ch = 1024, 512
    u = np.linspace(0.0, 1.0, cw, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, ch, endpoint=False, dtype=np.float32)
    uu, vv = np.meshgrid(u, v)
    fx = (uu * 8.0) % 1.0
    fy = (vv * 4.0) % 1.0
    skew = (fy - 0.5) * 0.22
    panel = (fx > 0.22 + skew) & (fx < 0.78 + skew) & (fy > 0.26) & (fy < 0.74)
    trim = (fx > 0.18 + skew) & (fx < 0.82 + skew) & (fy > 0.21) & (fy < 0.79) & (~panel)
    alb = np.zeros((ch, cw, 3), dtype=np.float32)
    emi = np.zeros((ch, cw, 3), dtype=np.float32)
    alb[:, :, 0] = 0.14
    alb[:, :, 1] = 0.17
    alb[:, :, 2] = 0.22
    alb[panel] = [0.94, 0.97, 1.0]
    alb[trim] = [0.18, 0.58, 0.96]
    emi[panel] = [0.92, 0.96, 1.0]
    emi[trim] = [0.12, 0.52, 1.0]
    paths["ven_ceil_alb"] = save_jpg_rgb(os.path.join(TEX_DIR, "venator_ceil_alb.jpg"), clamp01(alb), quality=92)
    paths["ven_ceil_emi"] = save_jpg_rgb(os.path.join(TEX_DIR, "venator_ceil_emi.jpg"), clamp01(emi), quality=92)
    return paths


def generate_imperial_textures():
    paths = {}
    w = 2048
    h = 2048
    gx, gz = deck_world_grids(h, w)
    seam, ptint, _ = make_panel_grid(gx, gz, pw=4.0, pl=4.0, seam_w=0.048, stagger=0.0, seed=701)
    seam_lg, _, _ = make_panel_grid(gx, gz, pw=8.0, pl=8.0, seam_w=0.085, stagger=0.0, seed=709)
    n_lo = fbm_tileable(h, w, 12, 3, 727)
    n_hi = fbm_tileable(h, w, 48, 2, 743)

    # Glossy charcoal-obsidian Imperial specular deck (roughness ~0.18-0.22!)
    base = np.zeros((h, w, 3), dtype=np.float32)
    tone = 1.0 + ptint * 0.10 + (n_lo - 0.5) * 0.14 + (n_hi - 0.5) * 0.05
    base[:, :, 0] = 0.085 * tone
    base[:, :, 1] = 0.092 * tone
    base[:, :, 2] = 0.105 * tone

    # Subtle crisp slate reflection grid seams
    groove = np.maximum(seam * 0.65, seam_lg)
    seam_rgb = np.array([0.16, 0.18, 0.21], dtype=np.float32)
    base = base * (1.0 - groove[:, :, None] * 0.55) + seam_rgb[None, None, :] * (groove[:, :, None] * 0.28)

    # Minimalist crisp silver-white Imperial geometric landing markings
    mark = np.zeros((h, w), dtype=np.float32)
    mark = np.maximum(mark, ring_mask(gx, gz, 0.0, 0.0, 7.6, 7.88).astype(np.float32))
    # Octagonal chamfer corners framing hero pad
    oct_m = rect_border_mask(gx, gz, -9.8, 9.8, -9.8, 9.8, 0.22) & ((np.abs(gx) + np.abs(gz)) < 16.5)
    mark = np.maximum(mark, oct_m.astype(np.float32))
    # Razor-straight runway edge lines
    mark = np.maximum(mark, rect_fill_mask(gx, gz, -11.0, -10.72, -37.2, 32.0).astype(np.float32))
    mark = np.maximum(mark, rect_fill_mask(gx, gz, 10.72, 11.0, -37.2, 32.0).astype(np.float32))
    # Bay edge crisp double hash ticks
    ticks = (np.abs(gx) < 23.0) & (gz > -38.4) & (gz < -37.6) & ((np.floor(gx * 0.6) % 2) == 0)
    mark = np.maximum(mark, ticks.astype(np.float32) * 0.72)

    mcol = np.array([0.68, 0.73, 0.78], dtype=np.float32)
    mm = mark * (1.0 - groove * 0.45)
    base = base * (1.0 - mm[:, :, None] * 0.78) + mcol[None, None, :] * (mm[:, :, None] * 0.78)

    # Specular glossy roughness map strictly centered around ~0.18-0.22 (slightly rougher in seams)
    rgh = 0.19 + ptint * 0.025 + (n_lo - 0.5) * 0.035 + (n_hi - 0.5) * 0.02 + groove * 0.19 + mm * 0.09
    ht_full = 0.70 + ptint * 0.025 - groove * 0.28
    ht_1k = ht_full.reshape(1024, 2, 1024, 2).mean(axis=(1, 3))
    rgh_1k = rgh.reshape(1024, 2, 1024, 2).mean(axis=(1, 3))
    nrm_1k = height_to_normal(clamp01(ht_1k), strength=1.8)

    paths["imp_deck_alb"] = save_jpg_rgb(os.path.join(TEX_DIR, "imperial_deck_alb.jpg"), clamp01(base), quality=92)
    paths["imp_deck_rgh"] = save_jpg_gray(os.path.join(TEX_DIR, "imperial_deck_rgh.jpg"), clamp01(rgh_1k), quality=92)
    paths["imp_deck_nrm"] = save_jpg_rgb(os.path.join(TEX_DIR, "imperial_deck_nrm.jpg"), nrm_1k, quality=95, subsampling=0)

    # Crisp dark gunmetal Imperial bulkheads & TIE rack steel
    paths["imp_wall"] = make_wall_texture_set(
        "imperial_wall", base_rgb=(0.16, 0.175, 0.195), seam_dark=0.45, rgh_base=0.35, rgh_span=0.12, seed=761, panel_cells=(6, 6), streak_amt=0.05
    )
    paths["imp_dark"] = make_wall_texture_set(
        "imperial_dark", base_rgb=(0.095, 0.105, 0.12), seam_dark=0.48, rgh_base=0.28, rgh_span=0.10, seed=773, panel_cells=(8, 8), streak_amt=0.04
    )

    # Imperial tall bright white vertical light-slit texture with horizontal black louvers
    lw, lh = 256, 1024
    u = np.linspace(0.0, 1.0, lw, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, lh, endpoint=False, dtype=np.float32)
    uu, vv = np.meshgrid(u, v)
    in_bar = (uu > 0.14) & (uu < 0.86)
    louver = ((vv * 16.0) % 1.0) > 0.22
    lit = (in_bar & louver).astype(np.float32)
    # Slight vertical glow falloff at louver edges
    fv = ((vv * 16.0) % 1.0)
    edge_soft = np.clip((fv - 0.22) * 8.0, 0.0, 1.0) * np.clip((1.0 - fv) * 8.0, 0.0, 1.0)
    lit *= (0.72 + 0.28 * edge_soft)
    slit_alb = np.zeros((lh, lw, 3), dtype=np.float32)
    slit_alb[:, :, 0] = 0.07 + lit * 0.90
    slit_alb[:, :, 1] = 0.08 + lit * 0.91
    slit_alb[:, :, 2] = 0.09 + lit * 0.91
    slit_emi = np.zeros((lh, lw, 3), dtype=np.float32)
    slit_emi[:, :, 0] = lit * 0.94
    slit_emi[:, :, 1] = lit * 0.97
    slit_emi[:, :, 2] = lit * 1.00
    paths["imp_slit_alb"] = save_jpg_rgb(os.path.join(TEX_DIR, "imperial_slit_alb.jpg"), clamp01(slit_alb), quality=92)
    paths["imp_slit_emi"] = save_jpg_rgb(os.path.join(TEX_DIR, "imperial_slit_emi.jpg"), clamp01(slit_emi), quality=92)
    return paths


def load_img(path, colorspace="sRGB"):
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = colorspace
    return img


def make_mat_tex(name, tex_set=None, alb_path=None, rgh_path=None, nrm_path=None, emi_path=None,
                 base_col=(1.0, 1.0, 1.0), metallic=0.35, roughness=0.45, nrm_str=0.85,
                 emi_col=None, emi_str=0.0):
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


def add_box_g(bm, center_g, size_g, rot_x=0.0, rot_y=0.0, rot_z=0.0, mat_idx=0, uv_layer=None, uv_scale=0.14):
    """Add a solid box specified in Godot world coordinates (center_g = (gx, gy, gz), size_g = (sx, sy, sz))."""
    bc = g2b(*center_g)
    # In Blender: sx = gx, sy = gz, sz = gy
    m_rot = Matrix.Rotation(rot_z, 4, "Z") @ Matrix.Rotation(rot_y, 4, "Y") @ Matrix.Rotation(rot_x, 4, "X")
    m_scl = Matrix.Diagonal((size_g[0], size_g[2], size_g[1], 1.0))
    xf = Matrix.Translation(bc) @ m_rot @ m_scl
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=xf)
    vset = set(ret["verts"])
    faces = [f for f in bm.faces if all(v in vset for v in f.verts)]
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
        f.normal_update()
    if uv_layer is not None:
        assign_box_uvs(bm, faces, uv_layer, uv_scale=uv_scale)
    return faces


def add_quad_g(bm, p0_g, p1_g, p2_g, p3_g, mat_idx=0, uv_layer=None, uvs=None, desired_normal_g=None):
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
            assign_box_uvs(bm, [f], uv_layer, uv_scale=0.14)
    return f


def add_beam_g(bm, p0_g, p1_g, thickness_x, thickness_y, mat_idx=0, uv_layer=None, uv_scale=0.16):
    """Add a rectangular structural strut running from Godot point p0_g to p1_g."""
    v0 = g2b(*p0_g)
    v1 = g2b(*p1_g)
    diff = v1 - v0
    length = diff.length
    if length < 0.01:
        return
    d = diff / length
    ref = Vector((0.0, 0.0, 1.0)) if abs(d.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    side_a = d.cross(ref).normalized()
    side_b = d.cross(side_a).normalized()
    ha = thickness_x * 0.5
    hb = thickness_y * 0.5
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
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
        f.normal_update()
    if uv_layer is not None:
        assign_box_uvs(bm, faces, uv_layer, uv_scale=uv_scale)


def add_cyl_g(bm, p0_g, p1_g, r0, r1, segs=12, mat_idx=0, uv_layer=None, smooth=True, cap=True):
    v0 = g2b(*p0_g)
    v1 = g2b(*p1_g)
    diff = v1 - v0
    length = diff.length
    if length < 0.01:
        return
    d = diff / length
    ref = Vector((0.0, 0.0, 1.0)) if abs(d.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    side_a = d.cross(ref).normalized()
    side_b = d.cross(side_a).normalized()
    ring0 = []
    ring1 = []
    for si in range(segs):
        a = (si / float(segs)) * math.tau
        rad = side_a * math.cos(a) + side_b * math.sin(a)
        ring0.append(bm.verts.new(v0 + rad * r0))
        ring1.append(bm.verts.new(v1 + rad * r1))
    faces = []
    for si in range(segs):
        sn = (si + 1) % segs
        f = bm.faces.new((ring0[si], ring0[sn], ring1[sn], ring1[si]))
        f.material_index = mat_idx
        f.smooth = smooth
        if uv_layer is not None:
            u0 = si / float(segs)
            u1 = (si + 1) / float(segs)
            for lp, uv_c in zip(f.loops, [(u0, 0.0), (u1, 0.0), (u1, 1.0), (u0, 1.0)]):
                lp[uv_layer].uv = uv_c
        faces.append(f)
    if cap:
        vc0 = bm.verts.new(v0)
        vc1 = bm.verts.new(v1)
        for si in range(segs):
            sn = (si + 1) % segs
            f0 = bm.faces.new((ring0[sn], ring0[si], vc0))
            f0.material_index = mat_idx
            f1 = bm.faces.new((ring1[si], ring1[sn], vc1))
            f1.material_index = mat_idx


def add_ring_g(bm, center_g, axis, r_in, r_out, thickness, segs=12, mat_idx=0, uv_layer=None):
    """Add a 3D hollow collar ring oriented along axis ('x', 'y', or 'z') in Godot coordinates."""
    cx, cy, cz = center_g
    ht = thickness * 0.5
    outer_a, outer_b, inner_a, inner_b = [], [], [], []
    for i in range(segs):
        a = (i / float(segs)) * math.tau
        ca, sa = math.cos(a), math.sin(a)
        if axis == "y":
            outer_a.append(bm.verts.new(g2b(cx + ca * r_out, cy - ht, cz + sa * r_out)))
            outer_b.append(bm.verts.new(g2b(cx + ca * r_out, cy + ht, cz + sa * r_out)))
            inner_a.append(bm.verts.new(g2b(cx + ca * r_in, cy - ht, cz + sa * r_in)))
            inner_b.append(bm.verts.new(g2b(cx + ca * r_in, cy + ht, cz + sa * r_in)))
        elif axis == "z":
            outer_a.append(bm.verts.new(g2b(cx + ca * r_out, cy + sa * r_out, cz - ht)))
            outer_b.append(bm.verts.new(g2b(cx + ca * r_out, cy + sa * r_out, cz + ht)))
            inner_a.append(bm.verts.new(g2b(cx + ca * r_in, cy + sa * r_in, cz - ht)))
            inner_b.append(bm.verts.new(g2b(cx + ca * r_in, cy + sa * r_in, cz + ht)))
        else:
            outer_a.append(bm.verts.new(g2b(cx - ht, cy + ca * r_out, cz + sa * r_out)))
            outer_b.append(bm.verts.new(g2b(cx + ht, cy + ca * r_out, cz + sa * r_out)))
            inner_a.append(bm.verts.new(g2b(cx - ht, cy + ca * r_in, cz + sa * r_in)))
            inner_b.append(bm.verts.new(g2b(cx + ht, cy + ca * r_in, cz + sa * r_in)))
    faces = []
    for i in range(segs):
        ni = (i + 1) % segs
        faces.append(bm.faces.new((outer_a[i], outer_a[ni], outer_b[ni], outer_b[i])))
        faces.append(bm.faces.new((inner_a[ni], inner_a[i], inner_b[i], inner_b[ni])))
        faces.append(bm.faces.new((outer_b[i], outer_b[ni], inner_b[ni], inner_b[i])))
        faces.append(bm.faces.new((outer_a[ni], outer_a[i], inner_a[i], inner_a[ni])))
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
        f.normal_update()
    if uv_layer is not None:
        assign_box_uvs(bm, faces, uv_layer, uv_scale=0.35)


def add_deck_slab(bm, deck_mat_idx, edge_mat_idx, uv_layer, sub_x=12, sub_z=14, slab_bottom_y=-1.0):
    """Create the flat UV-mapped hangar deck at gy = 0.0 plus solid thick perimeter skirt."""
    xs = [DECK_X_MIN + (DECK_X_MAX - DECK_X_MIN) * (i / float(sub_x)) for i in range(sub_x + 1)]
    gzs = [DECK_GZ_MIN + (DECK_GZ_MAX - DECK_GZ_MIN) * (j / float(sub_z)) for j in range(sub_z + 1)]
    grid = []
    for j, gz in enumerate(gzs):
        row = []
        for i, gx in enumerate(xs):
            row.append(bm.verts.new(g2b(gx, 0.0, gz)))
        grid.append(row)
    for j in range(sub_z):
        v0 = 1.0 - (j / float(sub_z))
        v1 = 1.0 - ((j + 1) / float(sub_z))
        for i in range(sub_x):
            u0 = i / float(sub_x)
            u1 = (i + 1) / float(sub_x)
            # Counter-clockwise looking down from +Y (Blender +Z)
            f = bm.faces.new((grid[j + 1][i], grid[j + 1][i + 1], grid[j][i + 1], grid[j][i]))
            f.material_index = deck_mat_idx
            f.smooth = False
            f.normal_update()
            for lp, uv_c in zip(f.loops, [(u0, v1), (u1, v1), (u1, v0), (u0, v0)]):
                lp[uv_layer].uv = uv_c

    # Solid deck underside & exterior apron walls (keeps silhouette thick from outside!)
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
    # Front space-bay deck edge face (-Z)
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
    # Rear, left, right skirt faces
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


def add_lattice_truss_z(bm, x_center, y_bot, y_top, z_start, z_end, width_x, bays, chord_t, mat_idx, uv_layer):
    """Build a crisp 3D open-steelwork longitudinal lattice gantry truss along Z."""
    hx = width_x * 0.5
    # 4 longitudinal chords
    for sx in (-hx, hx):
        for sy in (y_bot, y_top):
            add_beam_g(bm, (x_center + sx, sy, z_start), (x_center + sx, sy, z_end), chord_t, chord_t, mat_idx, uv_layer)
    dz = (z_end - z_start) / float(bays)
    diag_t = chord_t * 0.62
    for i in range(bays + 1):
        z = z_start + i * dz
        # Vertical posts & cross rungs
        for sx in (-hx, hx):
            add_beam_g(bm, (x_center + sx, y_bot, z), (x_center + sx, y_top, z), diag_t, diag_t, mat_idx, uv_layer)
        add_beam_g(bm, (x_center - hx, y_bot, z), (x_center + hx, y_bot, z), diag_t, diag_t, mat_idx, uv_layer)
        add_beam_g(bm, (x_center - hx, y_top, z), (x_center + hx, y_top, z), diag_t, diag_t, mat_idx, uv_layer)
        if i < bays:
            zn = z + dz
            for sx in (-hx, hx):
                if i % 2 == 0:
                    add_beam_g(bm, (x_center + sx, y_bot, z), (x_center + sx, y_top, zn), diag_t, diag_t, mat_idx, uv_layer)
                else:
                    add_beam_g(bm, (x_center + sx, y_top, z), (x_center + sx, y_bot, zn), diag_t, diag_t, mat_idx, uv_layer)
            add_beam_g(bm, (x_center - hx, y_bot, z), (x_center + hx, y_bot, zn), diag_t * 0.85, diag_t * 0.85, mat_idx, uv_layer)


def add_lattice_span_x(bm, x_start, x_end, y_bot, y_top, z_center, width_z, bays, chord_t, mat_idx, uv_layer):
    hz = width_z * 0.5
    for sz in (-hz, hz):
        for sy in (y_bot, y_top):
            add_beam_g(bm, (x_start, sy, z_center + sz), (x_end, sy, z_center + sz), chord_t, chord_t, mat_idx, uv_layer)
    dx = (x_end - x_start) / float(bays)
    dt = chord_t * 0.62
    for i in range(bays + 1):
        x = x_start + i * dx
        for sz in (-hz, hz):
            add_beam_g(bm, (x, y_bot, z_center + sz), (x, y_top, z_center + sz), dt, dt, mat_idx, uv_layer)
        add_beam_g(bm, (x, y_bot, z_center - hz), (x, y_bot, z_center + hz), dt, dt, mat_idx, uv_layer)
        add_beam_g(bm, (x, y_top, z_center - hz), (x, y_top, z_center + hz), dt, dt, mat_idx, uv_layer)
        if i < bays:
            xn = x + dx
            for sz in (-hz, hz):
                if i % 2 == 0:
                    add_beam_g(bm, (x, y_bot, z_center + sz), (xn, y_top, z_center + sz), dt, dt, mat_idx, uv_layer)
                else:
                    add_beam_g(bm, (x, y_top, z_center + sz), (xn, y_bot, z_center + sz), dt, dt, mat_idx, uv_layer)


def add_arched_rib_side(bm, side, z, inner_pts_xy, width_z, depth_x, mat_idx, uv_layer):
    """Extrude a canted/arched structural rib segment list along a side wall (side = -1 or +1)."""
    for i in range(len(inner_pts_xy) - 1):
        ax, ay = inner_pts_xy[i]
        bx, by = inner_pts_xy[i + 1]
        p0 = (side * (ax + depth_x * 0.5), ay, z)
        p1 = (side * (bx + depth_x * 0.5), by, z)
        add_beam_g(bm, p0, p1, width_z, depth_x, mat_idx=mat_idx, uv_layer=uv_layer, uv_scale=0.14)


def finalize_object(name, bm, mats):
    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.002)
    bm.normal_update()
    mesh = bpy.data.meshes.new(name + "Mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    for m in mats:
        obj.data.materials.append(m)
    bpy.context.collection.objects.link(obj)
    return obj


def validate_clearance_and_stats(obj, label):
    """Validate corridor clearance, triangle count, and Godot-space AABB."""
    mesh = obj.data
    mesh.calc_loop_triangles()
    tri_count = len(mesh.loop_triangles)
    xs, ys, zs = [], [], []
    cam_violations = 0
    launch_violations = 0
    for v in mesh.vertices:
        # Convert Blender (x, y, z) -> Godot (x, z, -y)
        gx, gy, gz = v.co.x, v.co.z, -v.co.y
        xs.append(gx)
        ys.append(gy)
        zs.append(gz)
        if abs(gx) < 22.0 and 0.5 < gy < 14.0 and 6.0 < gz < 28.0:
            cam_violations += 1
        if abs(gx) < 22.0 and 0.1 < gy < 16.0 and -41.5 < gz < 6.0:
            launch_violations += 1
    aabb = ((min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs)))
    size = (aabb[1][0] - aabb[0][0], aabb[1][1] - aabb[0][1], aabb[1][2] - aabb[0][2])
    print(f"[CHECK] {label}: tris={tri_count} verts={len(mesh.vertices)} cam_viol={cam_violations} launch_viol={launch_violations}")
    print(f"[AABB]  {label} min=({aabb[0][0]:.2f}, {aabb[0][1]:.2f}, {aabb[0][2]:.2f}) max=({aabb[1][0]:.2f}, {aabb[1][1]:.2f}, {aabb[1][2]:.2f}) size=({size[0]:.2f}, {size[1]:.2f}, {size[2]:.2f})")
    return tri_count, aabb, cam_violations, launch_violations


# ==============================================================================
# HANGAR 1: REBEL HOME ONE / ROGUE ONE BAY
# ==============================================================================
def build_rebel_hangar(tex):
    mats = [
        make_mat_tex("RebelDeck", alb_path=tex["rebel_deck_alb"], rgh_path=tex["rebel_deck_rgh"], nrm_path=tex["rebel_deck_nrm"], metallic=0.22, nrm_str=0.65),  # 0
        make_mat_tex("RebelWall", tex_set=tex["rebel_wall"], metallic=0.38, nrm_str=0.88),  # 1
        make_mat_tex("RebelTruss", tex_set=tex["rebel_truss"], metallic=0.44, nrm_str=0.65),  # 2
        make_mat_tex("RebelDarkMetal", base_col=(0.14, 0.16, 0.19), metallic=0.58, roughness=0.48),  # 3
        make_mat_tex("RebelCeilLight", alb_path=tex["rebel_ceil_alb"], emi_path=tex["rebel_ceil_emi"], roughness=0.30, metallic=0.15, emi_str=3.8),  # 4
        make_mat_tex("RebelArchLED", base_col=(0.94, 0.98, 1.0), roughness=0.20, metallic=0.05, emi_col=(0.88, 0.95, 1.0), emi_str=5.2),  # 5
        make_mat_tex("RebelCyanRim", base_col=(0.28, 0.72, 1.0), roughness=0.22, metallic=0.10, emi_col=(0.18, 0.65, 1.0), emi_str=4.2),  # 6
        make_mat_tex("RebelAmberLamp", base_col=(1.0, 0.64, 0.16), roughness=0.25, metallic=0.10, emi_col=(1.0, 0.56, 0.12), emi_str=4.6),  # 7
        make_mat_tex("RebelControlGlass", base_col=(0.24, 0.36, 0.44), roughness=0.14, metallic=0.45, emi_col=(0.95, 0.72, 0.36), emi_str=2.35),  # 8
        make_mat_tex("RebelYellowPaint", base_col=(0.82, 0.60, 0.12), roughness=0.52, metallic=0.12),  # 9
    ]
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # 1. Flat UV-mapped deck at y = 0.0
    add_deck_slab(bm, deck_mat_idx=0, edge_mat_idx=3, uv_layer=uv, sub_x=12, sub_z=14, slab_bottom_y=-1.0)

    # 2. Outer armored walls & ceiling shell (enclosed left, right, back, roof)
    # Left & Right outer walls (X = +-32.5)
    for side in (-1.0, 1.0):
        add_box_g(bm, (side * 32.8, 11.4, -1.5), (1.2, 24.4, 79.0), mat_idx=1, uv_layer=uv, uv_scale=0.10)
    # Solid exterior roof shell (Y = 22.8, top at 23.6)
    add_box_g(bm, (0.0, 23.0, -1.5), (66.8, 1.2, 79.0), mat_idx=1, uv_layer=uv, uv_scale=0.10)

    # 3. Massive -Z open space bay aperture (clear opening: X -24.5..+24.5, Y 0.0..17.6 at Z = -40.0)
    ap_z = -40.0
    # Left & Right thick armored aperture piers
    for side in (-1.0, 1.0):
        add_box_g(bm, (side * 29.1, 11.3, ap_z - 0.1), (9.2, 23.8, 2.8), mat_idx=1, uv_layer=uv, uv_scale=0.11)
        # Canted lower buttress gusset inside aperture corners (strictly |X| >= 24.6!)
        add_beam_g(bm, (side * 26.2, 0.0, ap_z + 0.5), (side * 26.2, 11.0, ap_z + 0.5), 2.4, 2.8, mat_idx=3, uv_layer=uv)
        add_beam_g(bm, (side * 25.8, 10.6, ap_z + 0.5), (side * 23.2, 18.2, ap_z + 0.5), 2.3, 2.8, mat_idx=1, uv_layer=uv)
        # Subtle glowing amber bay corner guide marker beacons
        add_box_g(bm, (side * 23.7, 0.28, -38.7), (0.85, 0.42, 0.55), mat_idx=7, uv_layer=uv)
        add_box_g(bm, (side * 23.7, 0.12, -38.7), (1.15, 0.24, 0.85), mat_idx=3, uv_layer=uv)

        # Signature triple-stripe Rogue One / Rebels glowing white arched LED strips proud on the INNER aperture face!
        add_beam_g(bm, (side * 24.78, 0.8, ap_z + 1.0), (side * 24.78, 10.6, ap_z + 1.0), 2.55, 0.36, mat_idx=3, uv_layer=uv)
        add_beam_g(bm, (side * 24.78, 10.6, ap_z + 1.0), (side * 22.35, 17.65, ap_z + 1.0), 2.55, 0.36, mat_idx=3, uv_layer=uv)
        for k in range(3):
            off_z = 0.25 + k * 0.82
            pts = [
                (side * 24.48, 0.9, ap_z + off_z),
                (side * 24.48, 10.45, ap_z + off_z),
                (side * 22.02, 17.75, ap_z + off_z),
            ]
            for pi in range(len(pts) - 1):
                add_beam_g(bm, pts[pi], pts[pi + 1], 0.26, 0.28, mat_idx=5, uv_layer=uv)

    # Top aperture lintel fascia (leaving Y: 0..17.6 completely open!)
    add_box_g(bm, (0.0, 20.6, ap_z - 0.1), (66.8, 6.0, 2.8), mat_idx=1, uv_layer=uv, uv_scale=0.10)
    # Angled upper aperture bevel soffit with ROTJ segmented glowing blue-white light ribs!
    add_box_g(bm, (0.0, 18.2, ap_z + 0.9), (47.0, 1.1, 2.2), mat_idx=3, uv_layer=uv, uv_scale=0.12)
    for lx in range(-21, 22, 3):
        add_box_g(bm, (float(lx), 17.68, ap_z + 1.0), (1.35, 0.22, 1.85), mat_idx=5, uv_layer=uv)
    # Lower subtle glowing cyan/blue rim along outer bay threshold (flush for clean ship launch!)
    add_box_g(bm, (0.0, 0.02, -39.95), (49.2, 0.06, 0.36), mat_idx=6, uv_layer=uv)
    add_box_g(bm, (0.0, 0.01, -40.35), (49.8, 0.06, 0.24), mat_idx=3, uv_layer=uv)
    # Rogue One heavy bridge gantry beam near upper aperture (Y = 18.9, Z = -36.5) with twin drum housings
    add_box_g(bm, (0.0, 19.0, -36.6), (52.0, 1.45, 1.25), mat_idx=1, uv_layer=uv, uv_scale=0.12)
    for dx in (-10.5, 10.5):
        add_cyl_g(bm, (dx, 18.6, -37.2), (dx, 18.6, -35.8), 1.35, 1.35, segs=16, mat_idx=3, uv_layer=uv)
        add_cyl_g(bm, (dx, 18.6, -35.85), (dx, 18.6, -35.65), 0.72, 0.72, segs=12, mat_idx=2, uv_layer=uv)

    # 4. Side bays: 9 angled arched battleship-grey steel ribs + deeply recessed alcoves
    rib_zs = [-33.0, -25.0, -17.0, -9.0, -1.0, 7.0, 15.0, 23.0, 31.0]
    rib_profile = [(27.2, 0.0), (26.6, 7.4), (25.4, 14.5), (21.6, 21.8)]
    for side in (-1.0, 1.0):
        for zi, rz in enumerate(rib_zs):
            add_arched_rib_side(bm, side, rz, rib_profile, width_z=1.75, depth_x=2.2, mat_idx=1, uv_layer=uv)
            # Flared base foot flange anchoring rib into deck + dark inner armor flange
            add_box_g(bm, (side * 28.4, 1.4, rz), (3.4, 2.8, 2.4), mat_idx=3, uv_layer=uv)
            add_box_g(bm, (side * 27.2, 4.1, rz), (0.6, 5.2, 2.05), mat_idx=3, uv_layer=uv)
            add_box_g(bm, (side * 26.5, 11.2, rz), (0.6, 5.6, 2.05), mat_idx=3, uv_layer=uv)
            # Bolt collar pads on rib base
            for off_z in (-0.8, 0.8):
                add_box_g(bm, (side * 26.6, 0.5, rz + off_z), (0.45, 0.9, 0.35), mat_idx=2, uv_layer=uv)
            # Upper haunch gusset wedge & cross brace
            add_beam_g(bm, (side * 27.6, 14.8, rz), (side * 25.0, 21.6, rz), 1.35, 1.6, mat_idx=3, uv_layer=uv)
            add_beam_g(bm, (side * 25.0, 14.5, rz), (side * 22.4, 21.2, rz), 0.36, 0.42, mat_idx=2, uv_layer=uv)

        # Recessed alcove doors, vent louvers, conduit pipes & amber lamps between ribs
        for zi in range(len(rib_zs) - 1):
            zm = 0.5 * (rib_zs[zi] + rib_zs[zi + 1])
            # Recessed heavy blast bay door frame (every other bay)
            if zi % 2 == 1:
                add_box_g(bm, (side * 31.9, 3.2, zm), (0.55, 6.2, 5.2), mat_idx=3, uv_layer=uv)
                add_box_g(bm, (side * 31.6, 3.0, zm), (0.35, 5.4, 4.4), mat_idx=1, uv_layer=uv)
                add_box_g(bm, (side * 31.4, 6.1, zm), (0.32, 0.45, 4.6), mat_idx=9, uv_layer=uv)
                # Horizontal blast door reinforcement bars
                for dy in (1.2, 2.4, 3.6, 4.8):
                    add_box_g(bm, (side * 31.38, dy, zm), (0.16, 0.22, 4.3), mat_idx=3, uv_layer=uv)
            else:
                # Industrial wall armor panel + vertical vent pipes with flange collars
                add_box_g(bm, (side * 31.7, 3.4, zm), (0.45, 6.4, 5.8), mat_idx=1, uv_layer=uv)
                for pz in (zm - 1.5, zm - 0.5, zm + 0.5, zm + 1.5):
                    add_cyl_g(bm, (side * 31.1, 0.3, pz), (side * 31.1, 6.5, pz), 0.16, 0.16, segs=8, mat_idx=3, uv_layer=uv)
                    for fy in (1.4, 3.2, 5.0):
                        add_ring_g(bm, (side * 31.1, fy, pz), "y", 0.16, 0.24, 0.16, segs=8, mat_idx=2, uv_layer=uv)
            # Upper alcove panel above catwalk with louver slats
            add_box_g(bm, (side * 30.8, 11.2, zm), (0.6, 5.6, 5.6), mat_idx=1, uv_layer=uv)
            for ly in (9.0, 9.7, 10.4, 11.1, 11.8, 12.5):
                add_box_g(bm, (side * 30.45, ly, zm), (0.22, 0.14, 4.8), rot_z=side * 0.3, mat_idx=3, uv_layer=uv)
            # Amber recessed alcove strip lamp
            add_box_g(bm, (side * 30.3, 13.1, zm), (0.18, 0.34, 2.6), mat_idx=7, uv_layer=uv)
            # Horizontal conduit pipe bundles along upper wall soffit
            add_cyl_g(bm, (side * 28.8, 13.4, rib_zs[zi] + 0.8), (side * 28.8, 13.4, rib_zs[zi + 1] - 0.8), 0.24, 0.24, segs=8, mat_idx=3, uv_layer=uv)
            add_cyl_g(bm, (side * 28.8, 14.0, rib_zs[zi] + 0.8), (side * 28.8, 14.0, rib_zs[zi + 1] - 0.8), 0.16, 0.16, segs=8, mat_idx=2, uv_layer=uv)
            # Hanging equipment cable catenary loop tucked high near wall (Ref 1!)
            if zi in (0, 2, 4, 6):
                p0 = (side * 27.6, 13.6, rib_zs[zi] + 1.0)
                pm1 = (side * 27.7, 12.5, zm - 1.2)
                pm2 = (side * 27.7, 12.5, zm + 1.2)
                p1 = (side * 27.6, 13.6, rib_zs[zi + 1] - 1.0)
                add_cyl_g(bm, p0, pm1, 0.10, 0.10, segs=6, mat_idx=3, uv_layer=uv)
                add_cyl_g(bm, pm1, pm2, 0.10, 0.10, segs=6, mat_idx=3, uv_layer=uv)
                add_cyl_g(bm, pm2, p1, 0.10, 0.10, segs=6, mat_idx=3, uv_layer=uv)

        # Raised steel catwalk gantries & guardrails (X = +-25.2..+-27.6, Y = 7.2)
        add_box_g(bm, (side * 26.8, 7.2, -1.0), (3.4, 0.42, 69.0), mat_idx=3, uv_layer=uv, uv_scale=0.20)
        # Yellow safety lip along walkway front edge
        add_box_g(bm, (side * 25.05, 7.26, -1.0), (0.18, 0.30, 69.0), mat_idx=9, uv_layer=uv)
        # Top and mid guardrails + tighter stanchion posts every 2.5m
        add_beam_g(bm, (side * 25.12, 8.28, -35.0), (side * 25.12, 8.28, 33.0), 0.08, 0.08, mat_idx=2, uv_layer=uv)
        add_beam_g(bm, (side * 25.12, 7.78, -35.0), (side * 25.12, 7.78, 33.0), 0.07, 0.07, mat_idx=2, uv_layer=uv)
        for pz in range(-34, 34, 2):
            add_beam_g(bm, (side * 25.12, 7.28, float(pz)), (side * 25.12, 8.32, float(pz)), 0.08, 0.08, mat_idx=2, uv_layer=uv)
        # Industrial access stairwell tucked along far rear outer flank (|X| = 29.0..30.6, Z = 16..27)
        for si in range(14):
            t = si / 13.0
            add_box_g(bm, (side * 29.6, 0.25 + t * 6.8, 17.0 + t * 9.5), (1.8, 0.16, 0.56), mat_idx=2, uv_layer=uv)
        add_beam_g(bm, (side * 28.75, 0.8, 17.0), (side * 28.75, 7.8, 26.5), 0.10, 0.10, mat_idx=9, uv_layer=uv)
        # Angled knee-braces supporting catwalk back to wall ribs
        for rz in rib_zs:
            add_beam_g(bm, (side * 25.6, 7.05, rz), (side * 29.5, 4.2, rz), 0.30, 0.34, mat_idx=3, uv_layer=uv)

        # Low-profile side hangar props (strictly |X| >= 25.0, never obstructing cameras!)
        for cz, sx, sy, sz in [(-28.0, 2.2, 1.4, 3.0), (-21.0, 1.8, 1.1, 2.2), (10.5, 2.2, 1.5, 2.8), (19.0, 1.6, 1.0, 2.0)]:
            add_box_g(bm, (side * 26.8, sy * 0.5, cz), (sx, sy, sz), mat_idx=2, uv_layer=uv, uv_scale=0.35)
            add_box_g(bm, (side * 26.8, sy + 0.06, cz), (sx * 0.8, 0.12, sz * 0.8), mat_idx=3, uv_layer=uv)
        for fz in (-13.0, 2.5, 27.0):
            add_cyl_g(bm, (side * 26.4, 0.0, fz), (side * 26.4, 1.55, fz), 0.52, 0.52, segs=10, mat_idx=9, uv_layer=uv)
            add_cyl_g(bm, (side * 27.8, 0.0, fz + 0.4), (side * 27.8, 1.55, fz + 0.4), 0.52, 0.52, segs=10, mat_idx=2, uv_layer=uv)

        # Overhead lattice crane trusses along flanks (Y = 17.6..19.2, X = +-22.8)
        add_lattice_truss_z(bm, side * 22.8, 17.5, 19.3, -35.0, 32.0, width_x=1.45, bays=16, chord_t=0.14, mat_idx=2, uv_layer=uv)
        # Cantilevered side service hoist cranes (strictly |X| >= 20.0, Y >= 16.4!)
        for hz in (-19.0, 9.0):
            add_box_g(bm, (side * 21.8, 17.15, hz), (2.8, 0.65, 2.2), mat_idx=3, uv_layer=uv)
            add_cyl_g(bm, (side * 20.6, 16.7, hz), (side * 19.6, 16.7, hz), 0.34, 0.24, segs=10, mat_idx=2, uv_layer=uv)

    # Transverse overhead lattice truss spans (Y = 19.8..21.2, high above camera/flight corridor!)
    for tz in (-24.0, -4.0, 16.0):
        add_lattice_span_x(bm, -22.2, 22.2, 19.7, 21.1, tz, width_z=1.15, bays=12, chord_t=0.13, mat_idx=2, uv_layer=uv)

    # 5. Iconic ROTJ Home One glowing overhead rectangular ceiling light-panel grid (Y = 21.85)
    add_quad_g(
        bm,
        (-21.8, 21.95, -36.5),
        (21.8, 21.95, -36.5),
        (21.8, 21.95, 34.5),
        (-21.8, 21.95, 34.5),
        mat_idx=4,
        uv_layer=uv,
        uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.4), (0.0, 1.4)],
        desired_normal_g=(0.0, -1.0, 0.0),
    )
    # Dark structural transverse & longitudinal ceiling beams framing the grid
    for bz in (-33.0, -25.0, -17.0, -9.0, -1.0, 7.0, 15.0, 23.0, 31.0):
        add_box_g(bm, (0.0, 21.65, bz), (44.4, 0.72, 1.05), mat_idx=3, uv_layer=uv)
    for bx in (-14.5, -7.2, 0.0, 7.2, 14.5):
        add_box_g(bm, (bx, 21.75, -1.0), (0.62, 0.50, 71.2), mat_idx=3, uv_layer=uv)

    # 6. Enclosed back wall behind camera (+Z = 37.0)
    add_box_g(bm, (0.0, 11.4, 37.2), (66.8, 24.4, 1.4), mat_idx=1, uv_layer=uv, uv_scale=0.10)
    # Heavy rear armored blast door framing
    add_box_g(bm, (0.0, 3.8, 36.2), (18.4, 7.6, 0.85), mat_idx=3, uv_layer=uv)
    add_box_g(bm, (-4.5, 3.5, 35.95), (8.6, 7.0, 0.55), mat_idx=1, uv_layer=uv)
    add_box_g(bm, (4.5, 3.5, 35.95), (8.6, 7.0, 0.55), mat_idx=1, uv_layer=uv)
    add_box_g(bm, (0.0, 7.55, 35.9), (18.8, 0.42, 0.72), mat_idx=9, uv_layer=uv)
    # Elevated flight-control observation window strip (Y = 9.0..11.4, proud of frame!)
    add_box_g(bm, (0.0, 10.2, 36.05), (38.0, 3.1, 0.9), mat_idx=3, uv_layer=uv)
    add_box_g(bm, (0.0, 10.2, 35.48), (35.0, 2.05, 0.24), mat_idx=8, uv_layer=uv)
    for mx in range(-15, 16, 5):
        add_box_g(bm, (float(mx), 10.2, 35.34), (0.38, 2.45, 0.28), mat_idx=3, uv_layer=uv)
    add_box_g(bm, (0.0, 11.45, 35.36), (36.8, 0.34, 0.36), mat_idx=3, uv_layer=uv)
    add_box_g(bm, (0.0, 8.95, 35.36), (36.8, 0.34, 0.36), mat_idx=3, uv_layer=uv)
    # Rear flanking buttress columns
    for side in (-1.0, 1.0):
        add_beam_g(bm, (side * 24.5, 0.0, 35.6), (side * 24.5, 15.0, 35.6), 2.4, 2.6, mat_idx=1, uv_layer=uv)
        add_beam_g(bm, (side * 24.2, 14.8, 35.6), (side * 21.0, 22.0, 35.6), 2.2, 2.4, mat_idx=3, uv_layer=uv)
        add_box_g(bm, (side * 24.0, 10.2, 34.4), (0.35, 1.8, 0.28), mat_idx=7, uv_layer=uv)
    # Rear white light strip crowning upper bulkhead
    add_box_g(bm, (0.0, 17.5, 36.05), (38.0, 0.55, 0.35), mat_idx=5, uv_layer=uv)

    return finalize_object("RebelHomeOneHangar", bm, mats)


# ==============================================================================
# HANGAR 2: VENATOR REPUBLIC HANGAR (Ep III)
# ==============================================================================
def build_venator_hangar(tex):
    mats = [
        make_mat_tex("VenatorDeck", alb_path=tex["ven_deck_alb"], rgh_path=tex["ven_deck_rgh"], nrm_path=tex["ven_deck_nrm"], metallic=0.28, nrm_str=0.62),  # 0
        make_mat_tex("VenatorWall", tex_set=tex["ven_wall"], metallic=0.40, nrm_str=0.78),  # 1
        make_mat_tex("VenatorDark", tex_set=tex["ven_dark"], metallic=0.52, nrm_str=0.75),  # 2
        make_mat_tex("VenatorCrimson", tex_set=tex["ven_crimson"], metallic=0.28, nrm_str=0.60),  # 3
        make_mat_tex("VenatorCeilLight", alb_path=tex["ven_ceil_alb"], emi_path=tex["ven_ceil_emi"], roughness=0.28, metallic=0.22, emi_str=3.9),  # 4
        make_mat_tex("VenatorBlueField", base_col=(0.18, 0.72, 1.0), roughness=0.14, metallic=0.05, emi_col=(0.10, 0.58, 1.0), emi_str=6.2),  # 5
        make_mat_tex("VenatorWhiteSlit", base_col=(0.94, 0.98, 1.0), roughness=0.20, metallic=0.05, emi_col=(0.90, 0.96, 1.0), emi_str=4.8),  # 6
        make_mat_tex("VenatorGreenPip", base_col=(0.24, 0.96, 0.45), roughness=0.22, metallic=0.10, emi_col=(0.18, 0.95, 0.38), emi_str=4.0),  # 7
        make_mat_tex("VenatorGlass", base_col=(0.20, 0.34, 0.48), roughness=0.14, metallic=0.45, emi_col=(0.28, 0.68, 1.0), emi_str=2.45),  # 8
    ]
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # 1. Flat UV-mapped Republic deck with crisp crimson-maroon pad borders & stripes
    add_deck_slab(bm, deck_mat_idx=0, edge_mat_idx=2, uv_layer=uv, sub_x=12, sub_z=14, slab_bottom_y=-1.0)

    # Subtle green floor marker status LEDs flanking the hero pad corners (just like Ep III ref!)
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            add_box_g(bm, (sx * 10.6, 0.03, sz * 10.4), (0.34, 0.06, 0.16), mat_idx=7, uv_layer=uv)
            add_box_g(bm, (sx * 10.6, 0.03, sz * 9.8), (0.34, 0.06, 0.16), mat_idx=7, uv_layer=uv)

    # 2. Outer armored shell (enclosed sides, roof)
    for side in (-1.0, 1.0):
        add_box_g(bm, (side * 32.8, 11.4, -1.5), (1.2, 24.4, 79.0), mat_idx=2, uv_layer=uv, uv_scale=0.10)
    add_box_g(bm, (0.0, 23.0, -1.5), (66.8, 1.2, 79.0), mat_idx=2, uv_layer=uv, uv_scale=0.10)

    # 3. Massive -Z open space bay aperture (X: -25..+25 = 50m wide, Y: 0..18.0m tall)
    ap_z = -40.0
    for side in (-1.0, 1.0):
        add_box_g(bm, (side * 29.2, 11.4, ap_z - 0.1), (8.6, 24.0, 2.6), mat_idx=2, uv_layer=uv, uv_scale=0.11)
        # Sleek canted Venator upper-corner chamfer fairing
        add_beam_g(bm, (side * 25.4, 13.5, ap_z), (side * 22.4, 18.6, ap_z), 2.2, 2.6, mat_idx=1, uv_layer=uv)
        # Crimson-maroon naval accent stripe flanking aperture pier
        add_box_g(bm, (side * 27.6, 10.0, ap_z + 1.28), (1.2, 18.5, 0.28), mat_idx=3, uv_layer=uv)
    # Upper aperture lintel fascia
    add_box_g(bm, (0.0, 20.8, ap_z - 0.1), (66.8, 5.6, 2.6), mat_idx=1, uv_layer=uv, uv_scale=0.10)
    # Electric-blue magnetic shield emitter perimeter framing the open -Z bay aperture (flush floor lip!)
    add_box_g(bm, (0.0, 0.02, -39.92), (50.0, 0.08, 0.44), mat_idx=5, uv_layer=uv)
    add_box_g(bm, (0.0, 0.01, -39.32), (50.4, 0.06, 0.24), mat_idx=2, uv_layer=uv)
    add_box_g(bm, (0.0, 18.02, ap_z + 0.9), (47.0, 0.36, 0.46), mat_idx=5, uv_layer=uv)
    add_box_g(bm, (0.0, 18.42, ap_z + 0.9), (48.0, 0.44, 1.05), mat_idx=2, uv_layer=uv)

    # 4. Signature tall glowing electric-blue vertical containment-field emitter stanchions!
    stanchion_zs = [-39.0, -28.5, -17.5, -6.5, 4.5, 15.5, 26.5]
    for side in (-1.0, 1.0):
        for sz in stanchion_zs:
            # Heavy chamfered dark gunmetal pylon housing with stepped inner armor cheek
            add_box_g(bm, (side * 26.3, 9.2, sz), (2.3, 18.4, 2.2), mat_idx=2, uv_layer=uv, uv_scale=0.14)
            add_box_g(bm, (side * 25.55, 9.2, sz), (0.95, 18.0, 1.32), mat_idx=1, uv_layer=uv, uv_scale=0.16)
            add_box_g(bm, (side * 25.4, 9.2, sz - 0.85), (0.55, 17.6, 0.26), mat_idx=2, uv_layer=uv)
            add_box_g(bm, (side * 25.4, 9.2, sz + 0.85), (0.55, 17.6, 0.26), mat_idx=2, uv_layer=uv)
            # Twin bright electric-blue glowing vertical containment-field emitter tubes (cylindrical!)
            add_cyl_g(bm, (side * 24.98, 0.5, sz - 0.36), (side * 24.98, 17.9, sz - 0.36), 0.14, 0.14, segs=10, mat_idx=5, uv_layer=uv)
            add_cyl_g(bm, (side * 24.98, 0.5, sz + 0.36), (side * 24.98, 17.9, sz + 0.36), 0.14, 0.14, segs=10, mat_idx=5, uv_layer=uv)
            # Machined horizontal emitter cooling collar rings every 2.0m along each stanchion!
            for cy in (1.6, 3.6, 5.6, 7.6, 9.6, 11.6, 13.6, 15.6, 17.4):
                add_box_g(bm, (side * 25.15, cy, sz), (0.68, 0.20, 1.56), mat_idx=2, uv_layer=uv)
                add_box_g(bm, (side * 24.84, cy, sz), (0.10, 0.10, 0.92), mat_idx=1, uv_layer=uv)
            # Sloped upper naval structural rib sweeping inward toward ceiling vault
            add_beam_g(bm, (side * 25.8, 17.8, sz), (side * 21.8, 22.0, sz), 1.85, 1.85, mat_idx=1, uv_layer=uv)
            add_beam_g(bm, (side * 25.2, 16.5, sz), (side * 21.2, 21.0, sz), 0.48, 0.52, mat_idx=2, uv_layer=uv)
            # Base mounting collar & tiny green diagnostic indicator pips
            add_box_g(bm, (side * 25.9, 0.65, sz), (3.0, 1.3, 2.7), mat_idx=2, uv_layer=uv)
            add_box_g(bm, (side * 24.75, 0.35, sz), (0.55, 0.65, 1.65), mat_idx=1, uv_layer=uv)
            add_box_g(bm, (side * 24.72, 2.2, sz - 0.18), (0.10, 0.22, 0.18), mat_idx=7, uv_layer=uv)
            add_box_g(bm, (side * 24.72, 2.2, sz + 0.18), (0.10, 0.22, 0.18), mat_idx=7, uv_layer=uv)

        # Open side alcove bays (LAAT / ARC-170 / Eta-2 bays) between stanchions
        for zi in range(len(stanchion_zs) - 1):
            zm = 0.5 * (stanchion_zs[zi] + stanchion_zs[zi + 1])
            # Upper crimson-maroon naval header stripe spanning each side alcove!
            add_box_g(bm, (side * 27.6, 12.6, zm), (1.1, 1.05, 8.6), mat_idx=3, uv_layer=uv)
            add_box_g(bm, (side * 27.4, 13.5, zm), (1.4, 0.75, 8.8), mat_idx=2, uv_layer=uv)
            add_box_g(bm, (side * 27.4, 11.8, zm), (1.3, 0.36, 8.8), mat_idx=2, uv_layer=uv)
            # Canted clean upper bulkhead wall sloping inward to ceiling
            add_quad_g(
                bm,
                (side * 27.8, 13.6, stanchion_zs[zi]),
                (side * 27.8, 13.6, stanchion_zs[zi + 1]),
                (side * 22.4, 21.8, stanchion_zs[zi + 1]),
                (side * 22.4, 21.8, stanchion_zs[zi]),
                mat_idx=1,
                uv_layer=uv,
                desired_normal_g=(-side * 0.85, -0.52, 0.0),
            )
            # Angled white side light banks with dark recessed bezel housings (Ref 3 background!)
            for loff in (-2.6, 0.0, 2.6):
                add_box_g(bm, (side * 25.15, 17.5, zm + loff), (0.34, 1.65, 1.25), rot_y=side * 0.56, mat_idx=2, uv_layer=uv)
                add_box_g(bm, (side * 24.98, 17.5, zm + loff), (0.18, 1.25, 0.88), rot_y=side * 0.56, mat_idx=6, uv_layer=uv)
            # Deeply recessed clean bay back door, vertical frame ribs & horizontal vent louvers
            add_box_g(bm, (side * 31.8, 6.0, zm), (0.6, 12.0, 8.2), mat_idx=1, uv_layer=uv, uv_scale=0.12)
            for dx in (-1.6, 0.0, 1.6):
                add_box_g(bm, (side * 31.42, 4.0, zm + dx), (0.28, 7.2, 0.30), mat_idx=2, uv_layer=uv)
            for ly in (8.0, 8.6, 9.2, 9.8, 10.4, 11.0):
                add_box_g(bm, (side * 31.32, ly, zm), (0.28, 0.16, 5.2), rot_z=side * 0.25, mat_idx=2, uv_layer=uv)
            # Recessed side alcove upper service catwalk & slim guardrail (|X| >= 28.6!)
            add_box_g(bm, (side * 30.1, 7.2, zm), (2.8, 0.32, 8.8), mat_idx=2, uv_layer=uv)
            add_beam_g(bm, (side * 28.75, 8.22, stanchion_zs[zi] + 0.8), (side * 28.75, 8.22, stanchion_zs[zi + 1] - 0.8), 0.07, 0.07, mat_idx=1, uv_layer=uv)
            add_beam_g(bm, (side * 28.75, 7.76, stanchion_zs[zi] + 0.8), (side * 28.75, 7.76, stanchion_zs[zi + 1] - 0.8), 0.06, 0.06, mat_idx=1, uv_layer=uv)
            for p_off in (-3.2, -1.6, 0.0, 1.6, 3.2):
                add_beam_g(bm, (side * 28.75, 7.25, zm + p_off), (side * 28.75, 8.25, zm + p_off), 0.07, 0.07, mat_idx=1, uv_layer=uv)
            # Fuel/coolant conduit pipes with collars along alcove ceiling soffit
            for py in (10.6, 11.1):
                add_cyl_g(bm, (side * 29.2, py, stanchion_zs[zi] + 0.9), (side * 29.2, py, stanchion_zs[zi + 1] - 0.9), 0.18, 0.18, segs=8, mat_idx=2, uv_layer=uv)
            # Subtle twin vertical white wall light-slits inside each alcove with 3D louvers
            for loff in (-3.2, 3.2):
                add_box_g(bm, (side * 31.35, 6.5, zm + loff), (0.18, 8.4, 0.34), mat_idx=6, uv_layer=uv)
                add_box_g(bm, (side * 31.42, 6.5, zm + loff), (0.12, 8.8, 0.62), mat_idx=2, uv_layer=uv)
                for ly in (3.2, 4.4, 5.6, 6.8, 8.0, 9.2):
                    add_box_g(bm, (side * 31.22, ly, zm + loff), (0.10, 0.14, 0.50), mat_idx=2, uv_layer=uv)
            # Horizontal recessed floor cable conduit trench lip
            add_box_g(bm, (side * 26.2, 0.18, zm), (0.85, 0.36, 8.2), mat_idx=2, uv_layer=uv)

        # Open-steelwork overhead longitudinal Venator lattice crane rail (Y = 18.4..20.2, X = +-20.8)
        add_lattice_truss_z(bm, side * 20.8, 18.5, 20.2, -36.5, 34.0, width_x=1.25, bays=18, chord_t=0.13, mat_idx=2, uv_layer=uv)
        add_box_g(bm, (side * 20.8, 18.35, -1.0), (0.55, 0.22, 71.0), mat_idx=3, uv_layer=uv)
        # Electric-blue longitudinal ceiling haunch trim strip
        add_box_g(bm, (side * 22.0, 21.55, -1.0), (0.28, 0.24, 71.0), mat_idx=5, uv_layer=uv)

        # Sculpted hanging Republic docking arms / overhead maintenance cranes (6 per side! Y >= 16.05 -> launch_viol=0!)
        for cz in (-30.0, -19.0, -8.0, 3.0, 14.0, 25.0):
            add_box_g(bm, (side * 20.8, 18.15, cz), (2.4, 0.95, 2.8), mat_idx=2, uv_layer=uv)
            add_ring_g(bm, (side * 20.8, 17.55, cz), "y", 0.55, 0.92, 0.36, segs=12, mat_idx=1, uv_layer=uv)
            # Twin angled articulated hydraulic arms + pistons
            for oz in (-0.82, 0.82):
                add_beam_g(bm, (side * 20.9, 17.6, cz + oz), (side * 20.2, 16.45, cz + oz), 0.36, 0.42, mat_idx=1, uv_layer=uv)
                add_cyl_g(bm, (side * 21.5, 17.7, cz + oz), (side * 20.6, 16.55, cz + oz), 0.11, 0.11, segs=8, mat_idx=2, uv_layer=uv)
            # Lower sculpted maintenance cradle yoke & crimson claw tips (all Y >= 16.05!)
            add_box_g(bm, (side * 20.2, 16.38, cz), (1.35, 0.42, 2.2), mat_idx=2, uv_layer=uv)
            add_beam_g(bm, (side * 19.7, 16.25, cz - 0.82), (side * 19.2, 16.12, cz - 0.82), 0.22, 0.22, mat_idx=3, uv_layer=uv)
            add_beam_g(bm, (side * 19.7, 16.25, cz + 0.82), (side * 19.2, 16.12, cz + 0.82), 0.22, 0.22, mat_idx=3, uv_layer=uv)
            add_box_g(bm, (side * 19.5, 16.52, cz), (0.14, 0.14, 0.72), mat_idx=6, uv_layer=uv)

        # Low sleek deck edge canisters & Republic service crates strictly at |X| >= 25.5
        for pz in (-23.0, -12.0, -1.0, 10.0, 21.0):
            add_box_g(bm, (side * 27.9, 0.65, pz), (1.6, 1.3, 2.2), mat_idx=2, uv_layer=uv)
            add_box_g(bm, (side * 27.9, 1.35, pz), (1.3, 0.14, 1.8), mat_idx=3, uv_layer=uv)
            add_cyl_g(bm, (side * 26.8, 0.0, pz + 1.8), (side * 26.8, 1.35, pz + 1.8), 0.36, 0.36, segs=10, mat_idx=1, uv_layer=uv)
            add_ring_g(bm, (side * 26.8, 1.15, pz + 1.8), "y", 0.34, 0.42, 0.14, segs=10, mat_idx=3, uv_layer=uv)

    # 5. Vaulted Republic ceiling with recessed angular light banks & transverse arch ribs
    add_quad_g(
        bm,
        (-22.2, 22.05, -38.5),
        (22.2, 22.05, -38.5),
        (22.2, 22.05, 36.0),
        (-22.2, 22.05, 36.0),
        mat_idx=2,
        uv_layer=uv,
        desired_normal_g=(0.0, -1.0, 0.0),
    )
    # Recessed twin angular glowing bank strips running the full hangar length
    for sx in (-1.0, 1.0):
        add_quad_g(
            bm,
            (sx * 4.5, 21.82, -36.5),
            (sx * 16.5, 21.82, -36.5),
            (sx * 16.5, 21.82, 33.5),
            (sx * 4.5, 21.82, 33.5),
            mat_idx=4,
            uv_layer=uv,
            uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 2.5), (0.0, 2.5)],
            desired_normal_g=(0.0, -1.0, 0.0),
        )
    # Central sleek naval dorsal spine ridge
    add_box_g(bm, (0.0, 21.35, -1.5), (3.8, 1.35, 74.5), mat_idx=1, uv_layer=uv, uv_scale=0.12)
    add_box_g(bm, (0.0, 20.62, -1.5), (1.0, 0.18, 72.0), mat_idx=3, uv_layer=uv)
    # Transverse overhead lattice crane bridges linking rails (high above Y = 19.8!)
    for bz in (-23.0, -1.0, 21.0):
        add_lattice_span_x(bm, -20.2, 20.2, 19.6, 20.8, bz, width_z=0.95, bays=12, chord_t=0.11, mat_idx=2, uv_layer=uv)

    # Transverse structural ceiling ribs aligned with the emitter stanchions
    for sz in stanchion_zs:
        add_box_g(bm, (0.0, 21.25, sz), (44.4, 1.45, 1.65), mat_idx=1, uv_layer=uv, uv_scale=0.12)
        add_box_g(bm, (0.0, 20.48, sz), (34.0, 0.18, 0.42), mat_idx=5, uv_layer=uv)

    # 6. Enclosed back wall behind camera (+Z = 37.0) with crimson Republic band & control gallery
    add_box_g(bm, (0.0, 11.4, 37.2), (66.8, 24.4, 1.4), mat_idx=1, uv_layer=uv, uv_scale=0.10)
    # Wide central deep crimson-maroon Republic horizontal heraldic stripe
    add_box_g(bm, (0.0, 14.5, 36.25), (52.0, 2.1, 0.45), mat_idx=3, uv_layer=uv)
    # Heavy rear armored blast door
    add_box_g(bm, (0.0, 3.9, 36.15), (19.6, 7.8, 0.90), mat_idx=2, uv_layer=uv)
    add_box_g(bm, (-4.7, 3.6, 35.92), (9.0, 7.2, 0.50), mat_idx=1, uv_layer=uv)
    add_box_g(bm, (4.7, 3.6, 35.92), (9.0, 7.2, 0.50), mat_idx=1, uv_layer=uv)
    add_box_g(bm, (0.0, 3.6, 35.62), (0.38, 7.2, 0.25), mat_idx=3, uv_layer=uv)
    # Elevated bridge observation gallery (Y = 8.6..11.2, proud of frame!)
    add_box_g(bm, (0.0, 10.0, 36.05), (42.0, 3.0, 0.95), mat_idx=2, uv_layer=uv)
    add_box_g(bm, (0.0, 10.0, 35.46), (38.2, 1.95, 0.24), mat_idx=8, uv_layer=uv)
    for mx in range(-16, 17, 4):
        add_box_g(bm, (float(mx), 10.0, 35.32), (0.36, 2.30, 0.28), mat_idx=2, uv_layer=uv)
    add_box_g(bm, (0.0, 11.20, 35.34), (40.2, 0.34, 0.38), mat_idx=2, uv_layer=uv)
    add_box_g(bm, (0.0, 8.80, 35.34), (40.2, 0.34, 0.38), mat_idx=2, uv_layer=uv)
    # Flanking rear electric-blue emitter stanchions framing the back wall
    for side in (-1.0, 1.0):
        add_box_g(bm, (side * 23.6, 9.2, 35.6), (2.2, 18.4, 1.8), mat_idx=2, uv_layer=uv)
        add_box_g(bm, (side * 23.0, 9.2, 34.62), (0.28, 17.6, 0.28), mat_idx=5, uv_layer=uv)

    return finalize_object("VenatorRepublicHangar", bm, mats)


# ==============================================================================
# HANGAR 3: IMPERIAL ISD HANGAR (Obsidian Glossy Deck, White Slits, TIE Racks)
# ==============================================================================
def build_imperial_hangar(tex):
    mats = [
        make_mat_tex("ImperialDeck", alb_path=tex["imp_deck_alb"], rgh_path=tex["imp_deck_rgh"], nrm_path=tex["imp_deck_nrm"], metallic=0.48, nrm_str=0.55),  # 0
        make_mat_tex("ImperialWall", tex_set=tex["imp_wall"], metallic=0.52, nrm_str=0.82),  # 1
        make_mat_tex("ImperialDark", tex_set=tex["imp_dark"], metallic=0.62, nrm_str=0.72),  # 2
        make_mat_tex("ImperialSlit", alb_path=tex["imp_slit_alb"], emi_path=tex["imp_slit_emi"], roughness=0.20, metallic=0.10, emi_str=5.2),  # 3
        make_mat_tex("ImperialForcefieldEdge", base_col=(0.66, 0.90, 1.0), roughness=0.14, metallic=0.05, emi_col=(0.48, 0.84, 1.0), emi_str=5.8),  # 4
        make_mat_tex("ImperialWhiteCeil", base_col=(0.96, 0.98, 1.0), roughness=0.20, metallic=0.05, emi_col=(0.94, 0.97, 1.0), emi_str=4.5),  # 5
        make_mat_tex("ImperialRedPip", base_col=(1.0, 0.16, 0.12), roughness=0.22, metallic=0.10, emi_col=(1.0, 0.10, 0.08), emi_str=4.4),  # 6
        make_mat_tex("ImperialGlass", base_col=(0.14, 0.18, 0.22), roughness=0.10, metallic=0.45, emi_col=(0.76, 0.88, 1.0), emi_str=2.55),  # 7
    ]
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # 1. Flat glossy charcoal-obsidian UV-mapped specular deck
    add_deck_slab(bm, deck_mat_idx=0, edge_mat_idx=2, uv_layer=uv, sub_x=12, sub_z=14, slab_bottom_y=-1.0)

    # 2. Outer armored shell
    for side in (-1.0, 1.0):
        add_box_g(bm, (side * 32.8, 11.4, -1.5), (1.2, 24.4, 79.0), mat_idx=2, uv_layer=uv, uv_scale=0.10)
    add_box_g(bm, (0.0, 23.0, -1.5), (66.8, 1.2, 79.0), mat_idx=2, uv_layer=uv, uv_scale=0.10)

    # 3. Massive -Z open space bay aperture (X: -24.5..+24.5, Y: 0..17.8) with glowing cyan-white perimeter
    ap_z = -40.0
    for side in (-1.0, 1.0):
        add_box_g(bm, (side * 29.0, 11.4, ap_z - 0.1), (9.0, 24.0, 2.8), mat_idx=2, uv_layer=uv, uv_scale=0.11)
        # Sharp Imperial angular upper corner chamfer
        add_beam_g(bm, (side * 25.2, 12.6, ap_z), (side * 22.0, 18.6, ap_z), 2.4, 2.8, mat_idx=1, uv_layer=uv)
        # Continuous glowing cyan-white forcefield frame jamb
        add_beam_g(bm, (side * 24.55, 0.1, ap_z + 1.05), (side * 24.55, 12.4, ap_z + 1.05), 0.34, 0.42, mat_idx=4, uv_layer=uv)
        add_beam_g(bm, (side * 24.55, 12.4, ap_z + 1.05), (side * 21.8, 17.85, ap_z + 1.05), 0.34, 0.42, mat_idx=4, uv_layer=uv)
    add_box_g(bm, (0.0, 20.8, ap_z - 0.1), (66.8, 5.8, 2.8), mat_idx=2, uv_layer=uv, uv_scale=0.10)
    # Glowing cyan-white top & flush bottom forcefield perimeter bands
    add_box_g(bm, (0.0, 17.85, ap_z + 1.05), (44.0, 0.34, 0.42), mat_idx=4, uv_layer=uv)
    add_box_g(bm, (0.0, 0.02, -39.92), (49.2, 0.08, 0.40), mat_idx=4, uv_layer=uv)

    # 4. Crisp angular Imperial canted bulkheads + tall bright white vertical wall light-slits
    bay_zs = [-35.5, -28.0, -20.5, -13.0, -5.5, 2.0, 9.5, 17.0, 24.5, 32.0]
    for side in (-1.0, 1.0):
        for zi, bz in enumerate(bay_zs):
            # Monolithic canted lower bulkhead pier with stepped armor cheeks
            add_beam_g(bm, (side * 26.8, 0.0, bz), (side * 27.6, 12.8, bz), 3.6, 2.8, mat_idx=1, uv_layer=uv, uv_scale=0.14)
            add_beam_g(bm, (side * 25.4, 0.0, bz - 1.35), (side * 26.2, 12.8, bz - 1.35), 0.38, 0.65, mat_idx=2, uv_layer=uv)
            add_beam_g(bm, (side * 25.4, 0.0, bz + 1.35), (side * 26.2, 12.8, bz + 1.35), 0.38, 0.65, mat_idx=2, uv_layer=uv)
            # Canted upper Death-Star / ISD inward slope panel
            add_beam_g(bm, (side * 27.6, 12.4, bz), (side * 22.8, 21.6, bz), 3.4, 2.6, mat_idx=1, uv_layer=uv, uv_scale=0.14)
            add_beam_g(bm, (side * 26.2, 12.2, bz), (side * 21.6, 21.1, bz), 0.52, 0.58, mat_idx=2, uv_layer=uv)
            # Sharp black bevel armor flange edge + lower armored plinth
            add_beam_g(bm, (side * 25.35, 0.0, bz), (side * 26.15, 12.8, bz), 0.72, 0.55, mat_idx=2, uv_layer=uv)
            add_box_g(bm, (side * 26.2, 0.65, bz), (2.8, 1.3, 4.1), mat_idx=2, uv_layer=uv)

            if zi < len(bay_zs) - 1:
                zm = 0.5 * (bz + bay_zs[zi + 1])
                # Recessed dark channel wall between monoliths
                add_box_g(bm, (side * 28.9, 6.5, zm), (0.8, 13.0, 4.4), mat_idx=2, uv_layer=uv)
                # Iconic tall bright white vertical Imperial wall light-slits (with black louvers!)
                add_quad_g(
                    bm,
                    (side * 28.42, 1.4, zm - 1.35),
                    (side * 28.42, 1.4, zm + 1.35),
                    (side * 28.42, 11.4, zm + 1.35),
                    (side * 28.42, 11.4, zm - 1.35),
                    mat_idx=3,
                    uv_layer=uv,
                    uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
                    desired_normal_g=(-side, 0.0, 0.0),
                )
                # Recessed dark center mullion + physical 3D horizontal louver slats for crisp parallax depth!
                add_box_g(bm, (side * 28.32, 6.4, zm), (0.28, 10.6, 0.65), mat_idx=2, uv_layer=uv)
                for li in range(12):
                    ly = 1.9 + li * 0.84
                    add_box_g(bm, (side * 28.26, ly, zm), (0.18, 0.14, 2.75), mat_idx=2, uv_layer=uv)
                # Upper canted haunch narrow white light-slit framed in dark steel
                add_beam_g(bm, (side * 26.52, 14.2, zm), (side * 23.32, 20.1, zm), 1.85, 0.36, mat_idx=2, uv_layer=uv)
                add_beam_g(bm, (side * 26.35, 14.2, zm), (side * 23.15, 20.1, zm), 1.25, 0.22, mat_idx=5, uv_layer=uv)

        # Minimalist recessed Imperial side walkway shelf at Y = 7.4 (tucked inside X = +-26.5..28.3)
        add_box_g(bm, (side * 27.6, 7.35, -1.5), (2.2, 0.34, 71.0), mat_idx=2, uv_layer=uv)
        add_beam_g(bm, (side * 26.55, 8.25, -36.0), (side * 26.55, 8.25, 33.0), 0.08, 0.08, mat_idx=1, uv_layer=uv)
        add_beam_g(bm, (side * 26.55, 7.78, -36.0), (side * 26.55, 7.78, 33.0), 0.06, 0.06, mat_idx=1, uv_layer=uv)
        for pz in range(-35, 34, 3):
            add_beam_g(bm, (side * 26.55, 7.38, float(pz)), (side * 26.55, 8.28, float(pz)), 0.07, 0.07, mat_idx=1, uv_layer=uv)

        # Overhead side TIE launch racks along flanks (centered X = +-23.9, inside X +-20..26, Y 14..19, launch_viol=0!)
        for rx in (22.8, 25.0):
            add_box_g(bm, (side * rx, 19.2, -1.5), (0.58, 0.92, 67.0), mat_idx=2, uv_layer=uv)
        # Overhead rack power busbar & conduit rails
        add_box_g(bm, (side * 23.9, 19.45, -1.5), (2.1, 0.38, 66.0), mat_idx=1, uv_layer=uv)
        add_cyl_g(bm, (side * 23.9, 19.0, -34.5), (side * 23.9, 19.0, 31.5), 0.16, 0.16, segs=8, mat_idx=2, uv_layer=uv)
        for rz in (-29.5, -18.5, -7.5, 3.5, 14.5, 25.5):
            # TIE launch rack structural hanger frame (6 per side = 12 total magnetic docking bays!)
            add_box_g(bm, (side * 23.9, 18.6, rz), (3.3, 0.72, 2.8), mat_idx=2, uv_layer=uv)
            for oz in (-0.98, 0.98):
                add_beam_g(bm, (side * 22.9, 18.4, rz + oz), (side * 22.9, 15.65, rz + oz), 0.32, 0.36, mat_idx=2, uv_layer=uv)
                add_beam_g(bm, (side * 24.9, 18.4, rz + oz), (side * 24.9, 15.65, rz + oz), 0.32, 0.36, mat_idx=2, uv_layer=uv)
                add_beam_g(bm, (side * 22.9, 16.4, rz + oz), (side * 24.9, 18.4, rz + oz), 0.18, 0.18, mat_idx=1, uv_layer=uv)
                add_beam_g(bm, (side * 24.9, 16.4, rz + oz), (side * 22.9, 18.4, rz + oz), 0.18, 0.18, mat_idx=1, uv_layer=uv)
            # Hydraulic vertical damper pistons on outer corners
            for ox in (-0.85, 0.85):
                add_cyl_g(bm, (side * (23.9 + ox), 18.4, rz), (side * (23.9 + ox), 15.7, rz), 0.12, 0.10, segs=8, mat_idx=1, uv_layer=uv)
            # Iconic circular 12-sided magnetic TIE docking collar ring + center hatch!
            add_ring_g(bm, (side * 23.9, 15.5, rz), "y", 0.68, 1.28, 0.42, segs=12, mat_idx=1, uv_layer=uv)
            add_cyl_g(bm, (side * 23.9, 15.58, rz), (side * 23.9, 15.88, rz), 0.66, 0.66, segs=12, mat_idx=2, uv_layer=uv)
            # Twin chamfered lower magnetic launch clamp jaws (|X| >= 22.4, Y >= 14.4!)
            add_box_g(bm, (side * 22.8, 14.95, rz), (0.50, 0.90, 1.48), mat_idx=2, uv_layer=uv)
            add_box_g(bm, (side * 25.0, 14.95, rz), (0.50, 0.90, 1.48), mat_idx=2, uv_layer=uv)
            add_beam_g(bm, (side * 22.8, 14.55, rz - 0.55), (side * 23.2, 14.32, rz - 0.55), 0.18, 0.18, mat_idx=1, uv_layer=uv)
            add_beam_g(bm, (side * 22.8, 14.55, rz + 0.55), (side * 23.2, 14.32, rz + 0.55), 0.18, 0.18, mat_idx=1, uv_layer=uv)
            # Crisp red/white TIE release status pips facing into the bay
            add_box_g(bm, (side * 22.52, 15.5, rz + 1.02), (0.20, 0.18, 0.18), mat_idx=6, uv_layer=uv)
            add_box_g(bm, (side * 22.52, 15.5, rz - 1.02), (0.20, 0.18, 0.18), mat_idx=5, uv_layer=uv)

        # Clean minimalist low deck edge bollard lights (|X| >= 24.4)
        for pz in (-28.0, -14.0, 0.0, 14.0, 28.0):
            add_box_g(bm, (side * 24.75, 0.36, pz), (0.42, 0.72, 1.15), mat_idx=2, uv_layer=uv)
            add_box_g(bm, (side * 24.52, 0.42, pz), (0.08, 0.16, 0.72), mat_idx=4, uv_layer=uv)

    # 5. Dark gunmetal monolithic ceiling ribs & razor-sharp white light slits
    add_quad_g(
        bm,
        (-23.2, 22.05, -38.5),
        (23.2, 22.05, -38.5),
        (23.2, 22.05, 36.0),
        (-23.2, 22.05, 36.0),
        mat_idx=2,
        uv_layer=uv,
        desired_normal_g=(0.0, -1.0, 0.0),
    )
    for bz in bay_zs:
        add_box_g(bm, (0.0, 21.15, bz), (45.8, 1.85, 1.95), mat_idx=1, uv_layer=uv, uv_scale=0.12)
        add_box_g(bm, (0.0, 20.18, bz), (44.0, 0.16, 0.45), mat_idx=2, uv_layer=uv)
        # Beveled transverse rib cheek fins
        add_box_g(bm, (0.0, 20.42, bz - 1.05), (44.4, 0.36, 0.24), mat_idx=2, uv_layer=uv)
        add_box_g(bm, (0.0, 20.42, bz + 1.05), (44.4, 0.36, 0.24), mat_idx=2, uv_layer=uv)
    # Crisp geometric longitudinal white ceiling light strips with dark bezel frames & cross-louvers
    for lx in (-12.5, 0.0, 12.5):
        add_box_g(bm, (lx, 21.82, -1.5), (0.52, 0.18, 70.0), mat_idx=5, uv_layer=uv)
        add_box_g(bm, (lx - 0.36, 21.74, -1.5), (0.18, 0.34, 70.0), mat_idx=2, uv_layer=uv)
        add_box_g(bm, (lx + 0.36, 21.74, -1.5), (0.18, 0.34, 70.0), mat_idx=2, uv_layer=uv)
        for cz in range(-32, 30, 4):
            add_box_g(bm, (lx, 21.70, float(cz)), (0.86, 0.16, 0.22), mat_idx=2, uv_layer=uv)
    for lx in (-19.0, -6.2, 6.2, 19.0):
        add_box_g(bm, (lx, 21.65, -1.5), (1.15, 0.85, 72.0), mat_idx=2, uv_layer=uv)

    # 6. Enclosed back wall (+Z = 37.0) with panoramic Imperial command observation strip
    add_box_g(bm, (0.0, 11.4, 37.2), (66.8, 24.4, 1.4), mat_idx=2, uv_layer=uv, uv_scale=0.10)
    # Monolithic central vertical-split armored blast door
    add_box_g(bm, (0.0, 3.85, 36.15), (17.2, 7.7, 0.95), mat_idx=1, uv_layer=uv)
    add_box_g(bm, (0.0, 3.7, 35.62), (0.45, 7.4, 0.25), mat_idx=2, uv_layer=uv)
    # Panoramic recessed command observation strip (proud of frame!)
    add_box_g(bm, (0.0, 9.8, 36.02), (42.0, 2.9, 0.95), mat_idx=1, uv_layer=uv)
    add_box_g(bm, (0.0, 9.8, 35.42), (38.4, 1.85, 0.24), mat_idx=7, uv_layer=uv)
    for mx in range(-16, 17, 4):
        add_box_g(bm, (float(mx), 9.8, 35.28), (0.36, 2.15, 0.28), mat_idx=2, uv_layer=uv)
    add_box_g(bm, (0.0, 10.95, 35.30), (40.2, 0.34, 0.36), mat_idx=2, uv_layer=uv)
    add_box_g(bm, (0.0, 8.65, 35.30), (40.2, 0.34, 0.36), mat_idx=2, uv_layer=uv)
    # Flanking tall vertical Imperial light-slits with 3D louvers on the back wall
    for side in (-1.0, 1.0):
        for bx in (13.5, 20.5):
            add_quad_g(
                bm,
                (side * (bx - 1.1), 1.4, 36.12),
                (side * (bx + 1.1), 1.4, 36.12),
                (side * (bx + 1.1), 7.2, 36.12),
                (side * (bx - 1.1), 7.2, 36.12),
                mat_idx=3,
                uv_layer=uv,
                uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 0.6), (0.0, 0.6)],
                desired_normal_g=(0.0, 0.0, -1.0),
            )
            add_box_g(bm, (side * bx, 4.3, 36.02), (0.45, 6.2, 0.24), mat_idx=2, uv_layer=uv)
            for li in range(7):
                add_box_g(bm, (side * bx, 1.85 + li * 0.82, 35.98), (2.28, 0.14, 0.16), mat_idx=2, uv_layer=uv)
        add_beam_g(bm, (side * 24.5, 0.0, 35.5), (side * 24.5, 13.0, 35.5), 2.8, 2.8, mat_idx=1, uv_layer=uv)
        add_beam_g(bm, (side * 24.5, 12.6, 35.5), (side * 21.8, 21.8, 35.5), 2.6, 2.6, mat_idx=1, uv_layer=uv)
    # Crisp horizontal white light strip above command strip
    add_box_g(bm, (0.0, 16.5, 36.05), (38.0, 0.38, 0.25), mat_idx=5, uv_layer=uv)

    return finalize_object("ImperialISDHangar", bm, mats)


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
        export_materials="EXPORT",
        export_image_format="AUTO",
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
    # Compute global Godot-space AABB from position accessors
    mins = [1e9, 1e9, 1e9]
    maxs = [-1e9, -1e9, -1e9]
    tris = 0
    accessors = gltf.get("accessors", [])
    for m in gltf.get("meshes", []):
        for p in m.get("primitives", []):
            pos_idx = p["attributes"]["POSITION"]
            acc = accessors[pos_idx]
            for k in range(3):
                mins[k] = min(mins[k], acc["min"][k])
                maxs[k] = max(maxs[k], acc["max"][k])
            if "indices" in p:
                tris += accessors[p["indices"]]["count"] // 3
    print(
        f"[GLB] {os.path.basename(glb_path)}: {size_bytes:,} bytes | tris={tris} | "
        f"mats={len(mats)} texs={len(texs)} imgs={len(imgs)} mimes={mimes} | "
        f"AABB min=({mins[0]:.2f}, {mins[1]:.2f}, {mins[2]:.2f}) "
        f"max=({maxs[0]:.2f}, {maxs[1]:.2f}, {maxs[2]:.2f})"
    )


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    print("=== Generating PBR textures in", TEX_DIR, "===")
    rebel_tex = generate_rebel_textures()
    ven_tex = generate_venator_textures()
    imp_tex = generate_imperial_textures()

    jobs = [
        ("rebel_home_one_hangar.glb", build_rebel_hangar, rebel_tex),
        ("venator_republic_hangar.glb", build_venator_hangar, ven_tex),
        ("imperial_isd_hangar.glb", build_imperial_hangar, imp_tex),
    ]
    for fname, builder, tset in jobs:
        print(f"=== Building {fname} ===")
        obj = builder(tset)
        validate_clearance_and_stats(obj, fname)
        out_path = os.path.join(HANGAR_DIR, fname)
        export_obj_glb(obj, out_path)
        inspect_glb(out_path)
        bpy.data.objects.remove(obj, do_unlink=True)

    print("=== ALL 3 HANGARS EXPORTED SUCCESSFULLY ===")


if __name__ == "__main__":
    main()
