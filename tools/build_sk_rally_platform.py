#!/usr/bin/env python3
r"""
Build Film-Reference AAA First Order Starkiller Base Rally / Parade Cliff Platform
(Star Wars: Episode VII - The Force Awakens, Hux Speech Rally Platform).

Exports:
  - C:\Users\roese\Documents\godot-squadrons\assets\env\sk_rally_platform_aaa.glb
    (Y-up glTF 2.0, origin centered in X/Y, upper parade deck at exact Z=0.0 -> Godot Y=0.0,
     ~220m wide X, ~170m deep Y, 85m deep battered cliff-retaining substructure skirt).

Renders 2 Blender 5.3 EEVEE verification shots (re-importing the exported GLB):
  - agent03_rally_platform_hero.png
  - agent03_rally_platform_closeup.png

Strictly 7-bit ASCII. Requires Blender 5.3+ (bundled numpy & PIL).
"""

import json
import math
import os
import sys
import time

import bpy
import bmesh
import numpy as np
from mathutils import Euler, Matrix, Vector
from PIL import Image


REPO_ROOT = r"C:\Users\roese\Documents\godot-squadrons"
OUT_GLB = os.path.join(REPO_ROOT, "assets", "env", "sk_rally_platform_aaa.glb")
SCRATCH_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\starkiller_v273"
)
TEX_DIR = os.path.join(SCRATCH_DIR, "tex_rally_platform")

# Material indices
MAT_CONCRETE = 0
MAT_DECK = 1
MAT_STEEL = 2
MAT_GRATE = 3
MAT_SNOW = 4
MAT_BEACON_AMBER = 5
MAT_SLIT_RED = 6


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ===========================================================================
# 1. Procedural 2K / 1K PBR Texture Suite (NumPy + PIL, Saved Before Packing)
# ===========================================================================

def _hash2(ix, iy, seed=0):
    n = (
        ix.astype(np.int64) * 374761393
        + iy.astype(np.int64) * 668265263
        + int(seed) * 1442695041
    ) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n = n ^ (n >> 16)
    return n.astype(np.float32) / 4294967295.0


def _tileable_noise(size, period, seed=0):
    coords = np.linspace(0.0, float(period), size, endpoint=False, dtype=np.float32)
    gy, gx = np.meshgrid(coords, coords, indexing="ij")
    ix = np.floor(gx).astype(np.int64) % period
    iy = np.floor(gy).astype(np.int64) % period
    ix1 = (ix + 1) % period
    iy1 = (iy + 1) % period
    fx = gx - np.floor(gx)
    fy = gy - np.floor(gy)
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    a = _hash2(ix, iy, seed)
    b = _hash2(ix1, iy, seed)
    c = _hash2(ix, iy1, seed)
    d = _hash2(ix1, iy1, seed)
    return (a * (1.0 - ux) + b * ux) * (1.0 - uy) + (c * (1.0 - ux) + d * ux) * uy


def _fbm_tileable(size, base_period=4, octaves=5, seed=11, persistence=0.5):
    out = np.zeros((size, size), dtype=np.float32)
    amp = 0.5
    tot = 0.0
    p = base_period
    for o in range(octaves):
        out += amp * _tileable_noise(size, p, seed + o * 37)
        tot += amp
        amp *= persistence
        p = min(size // 2, p * 2)
    return np.clip(out / max(1e-6, tot), 0.0, 1.0)


def _ridged_tileable(size, base_period=6, octaves=4, seed=71, persistence=0.52):
    out = np.zeros((size, size), dtype=np.float32)
    amp = 0.5
    tot = 0.0
    p = base_period
    for o in range(octaves):
        n = _tileable_noise(size, p, seed + o * 43)
        r = 1.0 - np.abs(n * 2.0 - 1.0)
        out += amp * (r * r)
        tot += amp
        amp *= persistence
        p = min(size // 2, p * 2)
    return np.clip(out / max(1e-6, tot), 0.0, 1.0)


def _height_to_normal(height_map, strength=3.2):
    gx = (
        np.roll(height_map, -1, axis=1)
        - np.roll(height_map, 1, axis=1)
        + 0.5
        * (
            np.roll(np.roll(height_map, -1, axis=1), -1, axis=0)
            - np.roll(np.roll(height_map, 1, axis=1), -1, axis=0)
        )
        + 0.5
        * (
            np.roll(np.roll(height_map, -1, axis=1), 1, axis=0)
            - np.roll(np.roll(height_map, 1, axis=1), 1, axis=0)
        )
    ) * 0.5
    gy = (
        np.roll(height_map, -1, axis=0)
        - np.roll(height_map, 1, axis=0)
        + 0.5
        * (
            np.roll(np.roll(height_map, -1, axis=0), -1, axis=1)
            - np.roll(np.roll(height_map, 1, axis=0), -1, axis=1)
        )
        + 0.5
        * (
            np.roll(np.roll(height_map, -1, axis=0), 1, axis=1)
            - np.roll(np.roll(height_map, 1, axis=0), 1, axis=1)
        )
    ) * 0.5
    nx = -gx * strength
    ny = gy * strength
    nz = np.ones_like(height_map, dtype=np.float32)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    rgb = np.stack(
        [nx / ln * 0.5 + 0.5, ny / ln * 0.5 + 0.5, nz / ln * 0.5 + 0.5], axis=-1
    )
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def _make_vertical_streaks(size, freq_x=36, seed=901):
    s_small = size // 4
    n = _fbm_tileable(s_small, freq_x, 4, seed=seed)
    v_blur = (
        np.roll(n, -3, axis=0)
        + np.roll(n, -2, axis=0)
        + np.roll(n, -1, axis=0)
        + n
        + np.roll(n, 1, axis=0)
        + np.roll(n, 2, axis=0)
        + np.roll(n, 3, axis=0)
    ) / 7.0
    col_mean = np.mean(v_blur, axis=0, keepdims=True)
    mix = 0.62 * col_mean + 0.38 * v_blur
    im = Image.fromarray(np.clip(mix * 255.0, 0, 255).astype(np.uint8), mode="L")
    return np.asarray(im.resize((size, size), Image.BILINEAR), dtype=np.float32) / 255.0


def _save_jpg(arr_u8, path, quality=86):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    assert arr_u8.ndim == 3 and arr_u8.shape[2] == 3, "Expected RGB uint8 array"
    assert float(np.std(arr_u8)) > 0.1 or float(np.mean(arr_u8)) > 1.0, "Zero texture detected: " + path
    Image.fromarray(arr_u8, mode="RGB").save(path, format="JPEG", quality=quality, optimize=True)


def _build_panel_grid(
    size, seed=2015, row_range=(220, 380), col_range=(260, 460),
    pvar_amp=0.032, drip_amp=0.72
):
    S = size
    rng = np.random.default_rng(seed)
    seam = np.zeros((S, S), dtype=np.float32)
    bevel = np.zeros((S, S), dtype=np.float32)
    pvar = np.zeros((S, S), dtype=np.float32)
    pheight = np.zeros((S, S), dtype=np.float32)
    tie_holes = np.zeros((S, S), dtype=np.float32)
    drip_mask = np.zeros((S, S), dtype=np.float32)

    y_cuts = [0]
    cy = 0
    while cy < S - row_range[0]:
        cy += int(rng.integers(row_range[0], row_range[1]))
        if cy < S - 80:
            y_cuts.append(cy)
    y_cuts.append(S)

    sw = 3 if S >= 2048 else 2
    for iy in range(len(y_cuts) - 1):
        y0, y1 = y_cuts[iy], y_cuts[iy + 1]
        row_h = y1 - y0
        seam[y0 : min(S, y0 + sw), :] = 1.0
        if y0 + sw * 2 < S:
            bevel[y0 + sw : min(S, y0 + sw * 2), :] += 0.55
        if y0 - sw >= 0:
            bevel[y0 - sw : y0, :] -= 0.30

        # Meltwater / frost-grime weathering streaks below horizontal expansion joints
        drip_len = min(row_h, max(36, int(row_h * 0.62)))
        dy = np.linspace(0.0, 1.0, drip_len, dtype=np.float32)[:, None]
        drip_mask[y0 : y0 + drip_len, :] = np.maximum(
            drip_mask[y0 : y0 + drip_len, :], np.exp(-dy * 2.8) * drip_amp
        )

        x_cuts = [0]
        cx = 0
        while cx < S - col_range[0]:
            cx += int(rng.integers(col_range[0], col_range[1]))
            if cx < S - 80:
                x_cuts.append(cx)
        x_cuts.append(S)

        for ix in range(len(x_cuts) - 1):
            x0, x1 = x_cuts[ix], x_cuts[ix + 1]
            seam[y0:y1, x0 : min(S, x0 + sw)] = 1.0
            if x0 + sw * 2 < S:
                bevel[y0:y1, x0 + sw : min(S, x0 + sw * 2)] += 0.40
            pvar[y0:y1, x0:x1] = float(rng.uniform(-pvar_amp, pvar_amp))
            pheight[y0:y1, x0:x1] = float(rng.uniform(-0.045, 0.055))

            # Subtle architectural formwork tie-rod dimples on large cast concrete slabs
            pw = x1 - x0
            if pw > 100 and row_h > 100:
                off = max(22, sw * 6)
                r_dot = 3 if S >= 2048 else 2
                for ty in (y0 + off, y1 - off):
                    for tx in (x0 + off, x1 - off):
                        tie_holes[
                            max(0, ty - r_dot) : min(S, ty + r_dot),
                            max(0, tx - r_dot) : min(S, tx + r_dot),
                        ] = 1.0

    return seam, bevel, pvar, pheight, tie_holes, drip_mask


def generate_pbr_textures(tex_dir):
    t0 = time.time()
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}

    # -----------------------------------------------------------------------
    # 1. 2048x2048 MONUMENTAL FIRST ORDER BRUTALIST POURED CONCRETE
    #    Cohesive monolithic slabs, subtle formwork lift grain, meltwater
    #    weathering streaks & icy wind-rime (NO brick-like checkerboard!).
    # -----------------------------------------------------------------------
    S = 2048
    seam, bevel, pvar, pheight, tie_holes, drip_mask = _build_panel_grid(
        S, seed=7701, row_range=(240, 420), col_range=(280, 520), pvar_amp=0.026, drip_amp=0.76
    )
    fbm_macro = _fbm_tileable(S, base_period=4, octaves=5, seed=101)
    fbm_med = _fbm_tileable(S, base_period=14, octaves=4, seed=157)
    fbm_hi = _fbm_tileable(S, base_period=44, octaves=4, seed=207)
    streaks = _make_vertical_streaks(S, freq_x=48, seed=309)
    frost_n = _fbm_tileable(S, base_period=8, octaves=5, seed=419)

    # Subtle brutalist poured-concrete horizontal formwork lift grain
    yy = np.arange(S, dtype=np.float32)[:, None]
    board_rib = (np.sin(yy * (2.0 * math.pi * 48.0 / S)) * 0.5 + 0.5) * 0.032
    grime = drip_mask * np.clip((streaks - 0.28) * 1.85, 0.0, 1.0)
    frost_rime = (
        np.clip((frost_n - 0.54) * 2.2, 0.0, 1.0)
        * (1.0 - seam * 0.7)
        * (0.28 + 0.72 * drip_mask)
    )

    # Film-accurate Starkiller cool architectural slate concrete (matching 33823.webp)
    base_c = (
        0.375
        + pvar
        + (fbm_macro - 0.5) * 0.12
        + (fbm_med - 0.5) * 0.065
        + (fbm_hi - 0.5) * 0.045
        + board_rib
    )
    base_c = base_c - seam * 0.145 - tie_holes * 0.085 - grime * 0.115 + bevel * 0.035
    r_c = np.clip(base_c * 0.94 + frost_rime * 0.28, 0.06, 0.92)
    g_c = np.clip(base_c * 0.98 + frost_rime * 0.31, 0.07, 0.94)
    b_c = np.clip(base_c * 1.05 + frost_rime * 0.35, 0.08, 0.97)
    alb_c = np.stack([r_c, g_c, b_c], axis=-1)

    h_c = (
        0.50
        + pheight * 0.20
        + (fbm_macro - 0.5) * 0.06
        + (fbm_med - 0.5) * 0.06
        + (fbm_hi - 0.5) * 0.055
        + board_rib * 0.55
        - seam * 0.40
        - tie_holes * 0.30
        + bevel * 0.12
        + frost_rime * 0.035
    )
    nrm_c = _height_to_normal(h_c, strength=3.6)
    orm_c = np.stack([
        np.clip(1.0 - seam * 0.48 - tie_holes * 0.34 - grime * 0.26, 0.28, 1.0),
        np.clip(0.82 + (fbm_hi - 0.5) * 0.10 + grime * 0.08 + frost_rime * 0.07 - bevel * 0.05, 0.62, 0.96),
        np.clip(0.05 + (1.0 - frost_rime) * 0.05 - seam * 0.03, 0.01, 0.15),
    ], axis=-1)

    paths["conc_alb"] = os.path.join(tex_dir, "sk_rally_concrete_alb.jpg")
    paths["conc_nrm"] = os.path.join(tex_dir, "sk_rally_concrete_nrm.jpg")
    paths["conc_orm"] = os.path.join(tex_dir, "sk_rally_concrete_orm.jpg")
    _save_jpg(np.clip(alb_c * 255.0, 0, 255).astype(np.uint8), paths["conc_alb"], 86)
    _save_jpg(nrm_c, paths["conc_nrm"], 86)
    _save_jpg(np.clip(orm_c * 255.0, 0, 255).astype(np.uint8), paths["conc_orm"], 84)

    # -----------------------------------------------------------------------
    # 2. 2048x2048 HIGH-CONTRAST SNOW-DUSTED FIRST ORDER PARADE DECK PLATING
    #    Dark brutalist armored concrete-steel parade slabs contrasted with
    #    crisp wind-blown arctic snow drifts & weathered parade lane borders!
    # -----------------------------------------------------------------------
    Sd = 2048
    d_seam, d_bevel, d_pvar, d_ph, d_tie, _ = _build_panel_grid(
        Sd, seed=7709, row_range=(180, 320), col_range=(180, 320), pvar_amp=0.035, drip_amp=0.22
    )
    d_fbm = _fbm_tileable(Sd, base_period=6, octaves=5, seed=511)
    d_micro = _fbm_tileable(Sd, base_period=40, octaves=4, seed=613)
    d_wind = _fbm_tileable(Sd, base_period=4, octaves=5, seed=719)
    d_ridge = _ridged_tileable(Sd, base_period=10, octaves=4, seed=821)

    # Subtle weathered geometric parade/launch lane border paint
    u_d = np.linspace(0.0, 1.0, Sd, endpoint=False, dtype=np.float32)
    v_d = np.linspace(0.0, 1.0, Sd, endpoint=False, dtype=np.float32)
    gu, gv = np.meshgrid(u_d, v_d)
    lane_u = ((gu * 2.0) % 1.0 < 0.015).astype(np.float32)
    lane_v = ((gv * 2.0) % 1.0 < 0.015).astype(np.float32)
    deck_stripe = np.maximum(lane_u, lane_v)

    # Dramatic wind-swept snow blanket patches over dark charcoal-slate deck (matches 33823.webp!)
    wind_field = d_wind * 0.72 + d_ridge * 0.28 + (d_micro - 0.5) * 0.08
    snow_dust = np.clip((wind_field - 0.44) * 3.4, 0.0, 1.0)
    snow_dust = np.clip(snow_dust + d_seam * 0.38 * (d_wind > 0.34), 0.0, 0.96)
    snow_dust = snow_dust * (1.0 - deck_stripe * 0.45)

    # Darker Starkiller deck concrete/steel so snow patches & parade grids POP!
    slab_v = 0.235 + d_pvar + (d_fbm - 0.5) * 0.075 + (d_micro - 0.5) * 0.04
    slab_v = slab_v - d_seam * 0.12 - d_tie * 0.07 + d_bevel * 0.04
    slab_r = slab_v * 0.93 + deck_stripe * 0.22
    slab_g = slab_v * 0.97 + deck_stripe * 0.24
    slab_b = slab_v * 1.05 + deck_stripe * 0.26

    # Crisp icy glacial snow dusting
    sn_r = 0.80 + (d_micro - 0.5) * 0.05 + 0.05 * d_ridge
    sn_g = 0.85 + (d_micro - 0.5) * 0.04 + 0.04 * d_ridge
    sn_b = 0.92 + (d_micro - 0.5) * 0.04 + 0.03 * d_ridge

    dk_r = np.clip(slab_r * (1.0 - snow_dust) + sn_r * snow_dust, 0.05, 0.96)
    dk_g = np.clip(slab_g * (1.0 - snow_dust) + sn_g * snow_dust, 0.06, 0.97)
    dk_b = np.clip(slab_b * (1.0 - snow_dust) + sn_b * snow_dust, 0.07, 0.99)
    alb_dk = np.stack([dk_r, dk_g, dk_b], axis=-1)

    h_dk = (
        0.50
        + d_ph * 0.18
        + (d_micro - 0.5) * 0.045
        - d_seam * 0.36
        - d_tie * 0.18
        + d_bevel * 0.10
        + snow_dust * (0.12 + 0.06 * d_ridge)
    )
    nrm_dk = _height_to_normal(h_dk, strength=3.4)
    orm_dk = np.stack([
        np.clip(1.0 - d_seam * 0.45 - d_tie * 0.24, 0.32, 1.0),
        np.clip((0.58 + (d_micro - 0.5) * 0.12) * (1.0 - snow_dust) + 0.90 * snow_dust, 0.38, 0.96),
        np.clip((0.26 - d_seam * 0.08) * (1.0 - snow_dust), 0.0, 0.38),
    ], axis=-1)

    paths["deck_alb"] = os.path.join(tex_dir, "sk_rally_deck_alb.jpg")
    paths["deck_nrm"] = os.path.join(tex_dir, "sk_rally_deck_nrm.jpg")
    paths["deck_orm"] = os.path.join(tex_dir, "sk_rally_deck_orm.jpg")
    _save_jpg(np.clip(alb_dk * 255.0, 0, 255).astype(np.uint8), paths["deck_alb"], 86)
    _save_jpg(nrm_dk, paths["deck_nrm"], 86)
    _save_jpg(np.clip(orm_dk * 255.0, 0, 255).astype(np.uint8), paths["deck_orm"], 84)

    # -----------------------------------------------------------------------
    # 3. 1024x1024 FIRST ORDER DARK GUNMETAL STRUCTURAL STEEL & TRUSSES
    # -----------------------------------------------------------------------
    Ss = 1024
    s_seam, s_bev, s_pvar, s_ph, s_riv, _ = _build_panel_grid(
        Ss, seed=7717, row_range=(96, 176), col_range=(96, 192), pvar_amp=0.032, drip_amp=0.35
    )
    s_fbm = _fbm_tileable(Ss, base_period=8, octaves=5, seed=911)
    s_mic = _fbm_tileable(Ss, base_period=44, octaves=3, seed=941)
    s_frost = np.clip((_fbm_tileable(Ss, base_period=12, octaves=4, seed=977) - 0.68) * 2.6, 0.0, 0.45)

    st_v = 0.165 + s_pvar + (s_fbm - 0.5) * 0.06 + (s_mic - 0.5) * 0.03 - s_seam * 0.08 + s_bev * 0.045
    st_r = np.clip(st_v * 0.92 + s_frost * 0.30, 0.04, 0.72)
    st_g = np.clip(st_v * 0.98 + s_frost * 0.33, 0.05, 0.76)
    st_b = np.clip(st_v * 1.07 + s_frost * 0.38, 0.06, 0.82)
    alb_st = np.stack([st_r, st_g, st_b], axis=-1)

    h_st = 0.50 + s_ph * 0.22 - s_seam * 0.38 + s_riv * 0.22 + s_bev * 0.14 + (s_mic - 0.5) * 0.04
    nrm_st = _height_to_normal(h_st, strength=3.6)
    orm_st = np.stack([
        np.clip(1.0 - s_seam * 0.48, 0.36, 1.0),
        np.clip(0.36 + (s_fbm - 0.5) * 0.12 + s_seam * 0.18 + s_frost * 0.38, 0.22, 0.86),
        np.clip(0.76 - s_seam * 0.20 - s_frost * 0.52, 0.18, 0.92),
    ], axis=-1)

    paths["steel_alb"] = os.path.join(tex_dir, "sk_rally_steel_alb.jpg")
    paths["steel_nrm"] = os.path.join(tex_dir, "sk_rally_steel_nrm.jpg")
    paths["steel_orm"] = os.path.join(tex_dir, "sk_rally_steel_orm.jpg")
    _save_jpg(np.clip(alb_st * 255.0, 0, 255).astype(np.uint8), paths["steel_alb"], 86)
    _save_jpg(nrm_st, paths["steel_nrm"], 86)
    _save_jpg(np.clip(orm_st * 255.0, 0, 255).astype(np.uint8), paths["steel_orm"], 84)

    # -----------------------------------------------------------------------
    # 4. 1024x1024 INDUSTRIAL BLAST-DEFLECTOR GRATES & EXHAUST LOUVERS
    # -----------------------------------------------------------------------
    Sg = 1024
    yg, xg = np.mgrid[0:Sg, 0:Sg].astype(np.float32) / float(Sg)
    bar_x = ((xg * 28.0) % 1.0 < 0.26).astype(np.float32)
    bar_y = ((yg * 14.0) % 1.0 < 0.22).astype(np.float32)
    grate_metal = np.maximum(bar_x, bar_y)
    g_n = _fbm_tileable(Sg, base_period=16, octaves=4, seed=1103)

    gr_v = 0.042 + grate_metal * (0.155 + (g_n - 0.5) * 0.05)
    alb_gr = np.stack([gr_v * 0.94, gr_v * 0.98, gr_v * 1.06], axis=-1)
    h_gr = 0.12 + grate_metal * 0.72 + (g_n - 0.5) * 0.05
    nrm_gr = _height_to_normal(h_gr, strength=4.2)
    orm_gr = np.stack([
        np.clip(0.18 + grate_metal * 0.78, 0.15, 1.0),
        np.clip(0.58 - grate_metal * 0.18 + (g_n - 0.5) * 0.10, 0.26, 0.78),
        np.clip(0.16 + grate_metal * 0.62, 0.12, 0.86),
    ], axis=-1)

    paths["grate_alb"] = os.path.join(tex_dir, "sk_rally_grate_alb.jpg")
    paths["grate_nrm"] = os.path.join(tex_dir, "sk_rally_grate_nrm.jpg")
    paths["grate_orm"] = os.path.join(tex_dir, "sk_rally_grate_orm.jpg")
    _save_jpg(np.clip(alb_gr * 255.0, 0, 255).astype(np.uint8), paths["grate_alb"], 86)
    _save_jpg(nrm_gr, paths["grate_nrm"], 86)
    _save_jpg(np.clip(orm_gr * 255.0, 0, 255).astype(np.uint8), paths["grate_orm"], 84)

    # -----------------------------------------------------------------------
    # 5. 1024x1024 WIND-SCULPTED GLACIAL ILUM SNOW DRIFTS (STRICTLY MATTE!)
    # -----------------------------------------------------------------------
    Ssn = 1024
    sn_lo = _fbm_tileable(Ssn, base_period=6, octaves=5, seed=1301)
    sn_rg = _ridged_tileable(Ssn, base_period=10, octaves=4, seed=1367)
    sn_hi = _fbm_tileable(Ssn, base_period=44, octaves=3, seed=1423)

    ysn, xsn = np.mgrid[0:Ssn, 0:Ssn].astype(np.float32) / float(Ssn)
    sastrugi = np.sin((xsn * 8.0 + ysn * 2.0 + sn_lo * 1.4) * 2.0 * math.pi) * 0.5 + 0.5
    sn_h = 0.45 + 0.24 * sn_lo + 0.16 * sn_rg + 0.10 * sastrugi + 0.05 * sn_hi

    alb_sn = np.stack([
        np.clip(0.76 + 0.14 * sn_lo + 0.05 * sastrugi + 0.03 * sn_hi, 0.66, 0.96),
        np.clip(0.82 + 0.12 * sn_lo + 0.04 * sastrugi + 0.02 * sn_hi, 0.72, 0.97),
        np.clip(0.90 + 0.08 * sn_lo + 0.03 * sastrugi + 0.02 * sn_hi, 0.80, 0.99),
    ], axis=-1)
    nrm_sn = _height_to_normal(sn_h, strength=2.6)
    orm_sn = np.stack([
        np.clip(0.84 + 0.14 * sn_lo, 0.72, 1.0),
        np.clip(0.87 + 0.08 * sn_hi, 0.82, 0.96),
        np.zeros((Ssn, Ssn), dtype=np.float32),
    ], axis=-1)

    paths["snow_alb"] = os.path.join(tex_dir, "sk_rally_snow_alb.jpg")
    paths["snow_nrm"] = os.path.join(tex_dir, "sk_rally_snow_nrm.jpg")
    paths["snow_orm"] = os.path.join(tex_dir, "sk_rally_snow_orm.jpg")
    _save_jpg(np.clip(alb_sn * 255.0, 0, 255).astype(np.uint8), paths["snow_alb"], 86)
    _save_jpg(nrm_sn, paths["snow_nrm"], 86)
    _save_jpg(np.clip(orm_sn * 255.0, 0, 255).astype(np.uint8), paths["snow_orm"], 84)

    # -----------------------------------------------------------------------
    # 6. 1024x512 AMBER / WARM-WHITE DECK FLOODLIGHTS & PIER BEACONS
    # -----------------------------------------------------------------------
    Sw, Sh = 1024, 512
    yw, xw = np.mgrid[0:Sh, 0:Sw].astype(np.float32)
    u_w = xw / float(Sw)
    v_w = yw / float(Sh)
    mull_x = ((u_w * 12.0) % 1.0 < 0.14).astype(np.float32)
    mull_y = ((v_w * 3.0) % 1.0 < 0.18).astype(np.float32)
    mull = np.maximum(mull_x, mull_y)
    core = np.exp(-((v_w - 0.5) / 0.34) ** 2)
    cell_r = _hash2(np.floor(u_w * 12.0).astype(np.int64), np.floor(v_w * 3.0).astype(np.int64), seed=1553)
    lit_a = np.clip(0.65 + 0.35 * cell_r, 0.50, 1.0) * (1.0 - mull) * (0.48 + 0.52 * core)

    amb_alb = np.stack([
        np.clip(0.10 + lit_a * 0.88, 0.0, 1.0),
        np.clip(0.08 + lit_a * 0.76, 0.0, 1.0),
        np.clip(0.05 + lit_a * 0.48, 0.0, 1.0),
    ], axis=-1)
    amb_emi = np.stack([
        np.clip(lit_a * 1.00, 0.0, 1.0),
        np.clip(lit_a * 0.78, 0.0, 1.0),
        np.clip(lit_a * 0.42, 0.0, 1.0),
    ], axis=-1)
    amb_orm = np.stack([
        np.clip(1.0 - mull * 0.35, 0.50, 1.0),
        np.clip(0.18 + mull * 0.48, 0.14, 0.72),
        np.clip(0.24 + mull * 0.52, 0.18, 0.82),
    ], axis=-1)

    paths["amber_alb"] = os.path.join(tex_dir, "sk_rally_amber_alb.jpg")
    paths["amber_emi"] = os.path.join(tex_dir, "sk_rally_amber_emi.jpg")
    paths["amber_orm"] = os.path.join(tex_dir, "sk_rally_amber_orm.jpg")
    _save_jpg(np.clip(amb_alb * 255.0, 0, 255).astype(np.uint8), paths["amber_alb"], 86)
    _save_jpg(np.clip(amb_emi * 255.0, 0, 255).astype(np.uint8), paths["amber_emi"], 86)
    _save_jpg(np.clip(amb_orm * 255.0, 0, 255).astype(np.uint8), paths["amber_orm"], 84)

    # -----------------------------------------------------------------------
    # 7. 1024x512 FIRST ORDER RECESSED CRIMSON WALL SLITS & HAZARD BEACONS
    # -----------------------------------------------------------------------
    rm_x = ((u_w * 8.0) % 1.0 < 0.14).astype(np.float32)
    rm_y = ((v_w * 4.0) % 1.0 < 0.22).astype(np.float32)
    rmull = np.maximum(rm_x, rm_y)
    rcore = np.exp(-((u_w - 0.5) / 0.42) ** 2) * 0.35 + 0.65
    lit_r = (1.0 - rmull) * rcore

    red_alb = np.stack([
        np.clip(0.08 + lit_r * 0.84, 0.0, 1.0),
        np.clip(0.02 + lit_r * 0.10, 0.0, 1.0),
        np.clip(0.02 + lit_r * 0.08, 0.0, 1.0),
    ], axis=-1)
    red_emi = np.stack([
        np.clip(lit_r * 1.00, 0.0, 1.0),
        np.clip(lit_r * 0.11, 0.0, 1.0),
        np.clip(lit_r * 0.07, 0.0, 1.0),
    ], axis=-1)
    red_orm = np.stack([
        np.clip(1.0 - rmull * 0.38, 0.50, 1.0),
        np.clip(0.16 + rmull * 0.50, 0.12, 0.72),
        np.clip(0.28 + rmull * 0.46, 0.20, 0.80),
    ], axis=-1)

    paths["red_alb"] = os.path.join(tex_dir, "sk_rally_red_alb.jpg")
    paths["red_emi"] = os.path.join(tex_dir, "sk_rally_red_emi.jpg")
    paths["red_orm"] = os.path.join(tex_dir, "sk_rally_red_orm.jpg")
    _save_jpg(np.clip(red_alb * 255.0, 0, 255).astype(np.uint8), paths["red_alb"], 86)
    _save_jpg(np.clip(red_emi * 255.0, 0, 255).astype(np.uint8), paths["red_emi"], 86)
    _save_jpg(np.clip(red_orm * 255.0, 0, 255).astype(np.uint8), paths["red_orm"], 84)

    print("Generated 7 procedural PBR texture sets in %.2fs" % (time.time() - t0))
    return paths


# ===========================================================================
# 2. Blender 5.3 Principled BSDF + glTF 2.0 ORM Material Wiring
# ===========================================================================

def _get_gltf_occlusion_group():
    name = "glTF Material Output"
    grp = bpy.data.node_groups.get(name)
    if grp is None:
        grp = bpy.data.node_groups.new(name, "ShaderNodeTree")
        grp.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    return grp


def make_pbr_mat(
    name,
    alb_path=None,
    nrm_path=None,
    orm_path=None,
    emi_path=None,
    nrm_strength=1.15,
    emi_str=0.0,
    double_sided=False,
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat.use_backface_culling = not double_sided
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    if alb_path:
        tex_alb = nt.nodes.new("ShaderNodeTexImage")
        img_alb = bpy.data.images.load(alb_path, check_existing=True)
        img_alb.pack()
        tex_alb.image = img_alb
        nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    if orm_path:
        tex_orm = nt.nodes.new("ShaderNodeTexImage")
        img_orm = bpy.data.images.load(orm_path, check_existing=True)
        img_orm.colorspace_settings.name = "Non-Color"
        img_orm.pack()
        tex_orm.image = img_orm
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

        gltf_ao = nt.nodes.new("ShaderNodeGroup")
        gltf_ao.node_tree = _get_gltf_occlusion_group()
        nt.links.new(sep.outputs["Red"], gltf_ao.inputs["Occlusion"])

    if nrm_path:
        tex_nrm = nt.nodes.new("ShaderNodeTexImage")
        img_nrm = bpy.data.images.load(nrm_path, check_existing=True)
        img_nrm.colorspace_settings.name = "Non-Color"
        img_nrm.pack()
        tex_nrm.image = img_nrm
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = nrm_strength
        nt.links.new(tex_nrm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if emi_path and emi_str > 0.0:
        tex_emi = nt.nodes.new("ShaderNodeTexImage")
        img_emi = bpy.data.images.load(emi_path, check_existing=True)
        img_emi.pack()
        tex_emi.image = img_emi
        nt.links.new(tex_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emi_str

    return mat


def build_materials(tex_paths):
    return [
        make_pbr_mat(
            "SK_RallyConcrete",
            alb_path=tex_paths["conc_alb"],
            nrm_path=tex_paths["conc_nrm"],
            orm_path=tex_paths["conc_orm"],
            nrm_strength=1.20,
        ),
        make_pbr_mat(
            "SK_RallyDeckSnow",
            alb_path=tex_paths["deck_alb"],
            nrm_path=tex_paths["deck_nrm"],
            orm_path=tex_paths["deck_orm"],
            nrm_strength=1.18,
        ),
        make_pbr_mat(
            "SK_RallySteel",
            alb_path=tex_paths["steel_alb"],
            nrm_path=tex_paths["steel_nrm"],
            orm_path=tex_paths["steel_orm"],
            nrm_strength=1.20,
        ),
        make_pbr_mat(
            "SK_RallyGrate",
            alb_path=tex_paths["grate_alb"],
            nrm_path=tex_paths["grate_nrm"],
            orm_path=tex_paths["grate_orm"],
            nrm_strength=1.35,
        ),
        make_pbr_mat(
            "SK_RallySnow",
            alb_path=tex_paths["snow_alb"],
            nrm_path=tex_paths["snow_nrm"],
            orm_path=tex_paths["snow_orm"],
            nrm_strength=0.95,
        ),
        make_pbr_mat(
            "SK_RallyBeaconAmber",
            alb_path=tex_paths["amber_alb"],
            orm_path=tex_paths["amber_orm"],
            emi_path=tex_paths["amber_emi"],
            emi_str=5.8,
        ),
        make_pbr_mat(
            "SK_RallySlitRed",
            alb_path=tex_paths["red_alb"],
            orm_path=tex_paths["red_orm"],
            emi_path=tex_paths["red_emi"],
            emi_str=6.8,
        ),
    ]


# ===========================================================================
# 3. Hard-Surface Architectural BMesh Utilities
# ===========================================================================

def _apply_local_box_uv(faces, uv_layer, inv_xform, uv_scale=0.014):
    for f in faces:
        if not f.is_valid:
            continue
        f.normal_update()
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            p = inv_xform @ lp.vert.co
            if az >= ax and az >= ay:
                lp[uv_layer].uv = (p.x * uv_scale, p.y * uv_scale)
            elif ax >= ay:
                lp[uv_layer].uv = (p.y * uv_scale, p.z * uv_scale)
            else:
                lp[uv_layer].uv = (p.x * uv_scale, p.z * uv_scale)


def _apply_world_box_uv(faces, uv_layer, uv_scale=0.014):
    for f in faces:
        if not f.is_valid:
            continue
        f.normal_update()
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            p = lp.vert.co
            if az >= ax and az >= ay:
                lp[uv_layer].uv = (p.x * uv_scale, p.y * uv_scale)
            elif ax >= ay:
                lp[uv_layer].uv = (p.y * uv_scale, p.z * uv_scale)
            else:
                lp[uv_layer].uv = (p.x * uv_scale, p.z * uv_scale)


def add_beveled_box(
    bm, uv_layer, size_xyz, xform, mat_idx=0, bevel_w=0.18, segs=2, uv_scale=0.016, smooth=False
):
    sx, sy, sz = size_xyz
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    local_pts = [
        (-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
        (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz),
    ]
    verts = [bm.verts.new(xform @ Vector(p)) for p in local_pts]
    idx_faces = [
        (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
        (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    ]
    faces = []
    for fi in idx_faces:
        f = bm.faces.new([verts[k] for k in fi])
        f.material_index = mat_idx
        f.smooth = smooth
        faces.append(f)
    if bevel_w > 0.0:
        edges = list({e for f in faces for e in f.edges})
        bw = min(bevel_w, min(sx, sy, sz) * 0.34)
        res = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bw,
            offset_type="OFFSET",
            segments=segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        for nf in res.get("faces", []):
            nf.material_index = mat_idx
            nf.smooth = smooth
            faces.append(nf)
    _apply_local_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale)
    return faces


def add_tapered_prism(
    bm, uv_layer, bot_xy, top_xy, z0, z1, xform,
    mat_idx=0, bevel_w=0.22, segs=2, uv_scale=0.014,
    x_shift_top=0.0, y_shift_top=0.0, smooth=False
):
    bx, by = bot_xy[0] * 0.5, bot_xy[1] * 0.5
    tx, ty = top_xy[0] * 0.5, top_xy[1] * 0.5
    pts = [
        (-bx, -by, z0), (bx, -by, z0), (bx, by, z0), (-bx, by, z0),
        (-tx + x_shift_top, -ty + y_shift_top, z1),
        (tx + x_shift_top, -ty + y_shift_top, z1),
        (tx + x_shift_top, ty + y_shift_top, z1),
        (-tx + x_shift_top, ty + y_shift_top, z1),
    ]
    verts = [bm.verts.new(xform @ Vector(p)) for p in pts]
    idx_faces = [
        (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
        (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    ]
    faces = []
    for fi in idx_faces:
        f = bm.faces.new([verts[k] for k in fi])
        f.material_index = mat_idx
        f.smooth = smooth
        faces.append(f)
    if bevel_w > 0.0:
        edges = list({e for f in faces for e in f.edges})
        min_dim = min(bot_xy[0], bot_xy[1], top_xy[0], top_xy[1], abs(z1 - z0))
        bw = min(bevel_w, min_dim * 0.30)
        res = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bw,
            offset_type="OFFSET",
            segments=segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        for nf in res.get("faces", []):
            nf.material_index = mat_idx
            nf.smooth = smooth
            faces.append(nf)
    _apply_local_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale)
    return faces


def add_beam_between(
    bm, uv_layer, p0, p1, width, depth, mat_idx=MAT_STEEL, bevel_w=0.10, segs=1, uv_scale=0.032
):
    v0 = Vector(p0)
    v1 = Vector(p1)
    delta = v1 - v0
    length = delta.length
    if length < 1e-4:
        return []
    z_axis = delta.normalized()
    up_ref = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    x_axis = up_ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    rot = Matrix((
        (x_axis.x, y_axis.x, z_axis.x, 0.0),
        (x_axis.y, y_axis.y, z_axis.y, 0.0),
        (x_axis.z, y_axis.z, z_axis.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    mid = (v0 + v1) * 0.5
    xf = Matrix.Translation(mid) @ rot
    return add_beveled_box(
        bm, uv_layer, (width, depth, length), xf,
        mat_idx=mat_idx, bevel_w=bevel_w, segs=segs, uv_scale=uv_scale
    )


def add_cylinder_between(
    bm, uv_layer, p0, p1, r0, r1, segs=24, mat_idx=MAT_STEEL, cap_ends=True, uv_scale=0.055
):
    v0 = Vector(p0)
    v1 = Vector(p1)
    delta = v1 - v0
    length = delta.length
    if length < 1e-4:
        return []
    z_axis = delta.normalized()
    up_ref = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    x_axis = up_ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()

    ring0 = []
    ring1 = []
    for s in range(segs):
        a = (2.0 * math.pi * s) / float(segs)
        ca, sa = math.cos(a), math.sin(a)
        dir_r = x_axis * ca + y_axis * sa
        ring0.append(bm.verts.new(v0 + dir_r * r0))
        ring1.append(bm.verts.new(v1 + dir_r * r1))

    faces = []
    for s in range(segs):
        s1 = (s + 1) % segs
        f = bm.faces.new((ring0[s], ring0[s1], ring1[s1], ring1[s]))
        f.material_index = mat_idx
        f.smooth = True
        u0 = (float(s) / float(segs)) * 2.0
        u1 = (float(s + 1) / float(segs)) * 2.0
        f.loops[0][uv_layer].uv = (u0, 0.0)
        f.loops[1][uv_layer].uv = (u1, 0.0)
        f.loops[2][uv_layer].uv = (u1, length * uv_scale)
        f.loops[3][uv_layer].uv = (u0, length * uv_scale)
        faces.append(f)

    if cap_ends and r0 > 1e-4:
        f0 = bm.faces.new(list(reversed(ring0)))
        f0.material_index = mat_idx
        f0.smooth = False
        for lp in f0.loops:
            lp[uv_layer].uv = (0.5, 0.5)
        faces.append(f0)
    if cap_ends and r1 > 1e-4:
        f1 = bm.faces.new(ring1)
        f1.material_index = mat_idx
        f1.smooth = False
        for lp in f1.loops:
            lp[uv_layer].uv = (0.5, 0.5)
        faces.append(f1)
    return faces


def add_extruded_poly_slab(
    bm, uv_layer, poly_xy, z_bot, z_top, mat_idx=MAT_DECK,
    bevel_top=0.055, uv_scale=0.015, smooth=False
):
    if len(poly_xy) < 3:
        return []
    clean = []
    for pt in poly_xy:
        if not clean or math.hypot(pt[0] - clean[-1][0], pt[1] - clean[-1][1]) > 0.05:
            clean.append((float(pt[0]), float(pt[1])))
    if len(clean) >= 2 and math.hypot(clean[0][0] - clean[-1][0], clean[0][1] - clean[-1][1]) <= 0.05:
        clean.pop()
    if len(clean) < 3:
        return []

    area2 = 0.0
    n = len(clean)
    for i in range(n):
        x0, y0 = clean[i]
        x1, y1 = clean[(i + 1) % n]
        area2 += x0 * y1 - x1 * y0
    if abs(area2) < 0.04:
        return []
    if area2 < 0.0:
        clean = list(reversed(clean))

    vb = [bm.verts.new(Vector((x, y, z_bot))) for (x, y) in clean]
    vt = [bm.verts.new(Vector((x, y, z_top))) for (x, y) in clean]
    faces = []
    f_bot = bm.faces.new(list(reversed(vb)))
    f_bot.material_index = mat_idx
    f_bot.smooth = smooth
    faces.append(f_bot)

    f_top = bm.faces.new(vt)
    f_top.material_index = mat_idx
    f_top.smooth = smooth
    faces.append(f_top)

    for i in range(n):
        j = (i + 1) % n
        fs = bm.faces.new((vb[i], vb[j], vt[j], vt[i]))
        fs.material_index = mat_idx
        fs.smooth = smooth
        faces.append(fs)

    if bevel_top > 0.0:
        top_edges = list(f_top.edges)
        res = bmesh.ops.bevel(
            bm,
            geom=top_edges,
            offset=min(bevel_top, abs(z_top - z_bot) * 0.40),
            offset_type="OFFSET",
            segments=1,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        for nf in res.get("faces", []):
            nf.material_index = mat_idx
            nf.smooth = smooth
            faces.append(nf)

    _apply_world_box_uv(faces, uv_layer, uv_scale=uv_scale)
    return faces


def offset_poly_ccw(poly_xy, dist, miter_limit=1.75):
    if abs(dist) < 1e-6:
        return [(float(x), float(y)) for (x, y) in poly_xy]
    n = len(poly_xy)
    out = []
    for i in range(n):
        p_prev = Vector((poly_xy[(i - 1) % n][0], poly_xy[(i - 1) % n][1]))
        p_curr = Vector((poly_xy[i][0], poly_xy[i][1]))
        p_next = Vector((poly_xy[(i + 1) % n][0], poly_xy[(i + 1) % n][1]))
        e0 = (p_curr - p_prev).normalized()
        e1 = (p_next - p_curr).normalized()
        n0 = Vector((e0.y, -e0.x))
        n1 = Vector((e1.y, -e1.x))
        bis = n0 + n1
        blen = bis.length
        if blen < 1e-4:
            miter = n0 * dist
        else:
            bis /= blen
            denom = max(0.35, bis.dot(n0))
            scale = min(miter_limit, 1.0 / denom)
            miter = bis * (dist * scale)
        np_v = p_curr + miter
        out.append((float(np_v.x), float(np_v.y)))
    return out


def clip_poly_to_convex(subject_poly, clip_poly_ccw):
    output = list(subject_poly)
    nc = len(clip_poly_ccw)
    for i in range(nc):
        if not output:
            return []
        ax, ay = clip_poly_ccw[i]
        bx, by = clip_poly_ccw[(i + 1) % nc]
        ex, ey = bx - ax, by - ay

        def inside(px, py):
            return (ex * (py - ay) - ey * (px - ax)) >= -1e-6

        def intersect(p1, p2):
            x1, y1 = p1
            x2, y2 = p2
            dx, dy = x2 - x1, y2 - y1
            denom = ex * dy - ey * dx
            if abs(denom) < 1e-9:
                return p2
            t = ((ax - x1) * ey - (ay - y1) * ex) / (-denom)
            t = max(0.0, min(1.0, t))
            return (x1 + t * dx, y1 + t * dy)

        inp = output
        output = []
        s = inp[-1]
        for e in inp:
            if inside(e[0], e[1]):
                if not inside(s[0], s[1]):
                    output.append(intersect(s, e))
                output.append(e)
            elif inside(s[0], s[1]):
                output.append(intersect(s, e))
            s = e
    return output


def add_lofted_poly_hull(
    bm, uv_layer, base_poly_ccw, tier_specs, mat_by_band=None,
    cap_top=True, cap_bot=True, uv_scale=0.011
):
    specs = sorted(tier_specs, key=lambda t: t[0])
    n = len(base_poly_ccw)
    rings = []
    for z_val, off in specs:
        pts = offset_poly_ccw(base_poly_ccw, off)
        rings.append([bm.verts.new(Vector((x, y, z_val))) for (x, y) in pts])

    perim_u = [0.0]
    for i in range(n):
        p0 = base_poly_ccw[i]
        p1 = base_poly_ccw[(i + 1) % n]
        perim_u.append(perim_u[-1] + math.hypot(p1[0] - p0[0], p1[1] - p0[1]) * uv_scale)

    v_coords = [0.0]
    for r in range(1, len(specs)):
        dz = specs[r][0] - specs[r - 1][0]
        doff = specs[r][1] - specs[r - 1][1]
        v_coords.append(v_coords[-1] + math.hypot(dz, doff) * uv_scale)

    faces = []
    for r in range(len(rings) - 1):
        r0, r1 = rings[r], rings[r + 1]
        v0, v1 = v_coords[r], v_coords[r + 1]
        m_idx = MAT_CONCRETE
        if mat_by_band is not None and r < len(mat_by_band):
            m_idx = mat_by_band[r]
        for i in range(n):
            j = (i + 1) % n
            f = bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
            f.material_index = m_idx
            f.smooth = False
            u0, u1 = perim_u[i], perim_u[i + 1]
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)
            faces.append(f)

    if cap_bot:
        fb = bm.faces.new(list(reversed(rings[0])))
        fb.material_index = MAT_CONCRETE
        fb.smooth = False
        for lp in fb.loops:
            lp[uv_layer].uv = (lp.vert.co.x * uv_scale, lp.vert.co.y * uv_scale)
        faces.append(fb)

    if cap_top:
        ft = bm.faces.new(rings[-1])
        ft.material_index = MAT_STEEL
        ft.smooth = False
        for lp in ft.loops:
            lp[uv_layer].uv = (lp.vert.co.x * uv_scale, lp.vert.co.y * uv_scale)
        faces.append(ft)

    return faces


# ===========================================================================
# 4. Architectural Component Builders (Starkiller Brutalism & Piers)
# ===========================================================================

def _wall_frame(p0, p1):
    v0 = Vector((p0[0], p0[1], 0.0))
    v1 = Vector((p1[0], p1[1], 0.0))
    d = v1 - v0
    length = d.length
    t = d.normalized()
    n_out = Vector((t.y, -t.x, 0.0))
    rot = Matrix((
        (t.x, n_out.x, 0.0, 0.0),
        (t.y, n_out.y, 0.0, 0.0),
        (0.0, 0.0, 1.0, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    return (v0 + v1) * 0.5, t, n_out, length, rot


def add_brutalist_buttress(
    bm, uv_layer, base_xy, rot_z_mat, width=4.6, proj_top=3.2, proj_bot=8.2,
    z_top=-3.4, z_bot=-85.0, include_slit=False
):
    """
    Monumental First Order brutalist battered retaining buttress fin plunging to Z=-85m.
    Broad trapezoidal concrete massing (not thin castle columns), dark gunmetal spine
    trim, stepped setback belt collar, snow-capped ledge, and upper deck corbel.
    """
    xf_base = Matrix.Translation((base_xy[0], base_xy[1], 0.0)) @ rot_z_mat

    # Upper angled deck-support corbel head (-0.32..-6.4m)
    add_tapered_prism(
        bm, uv_layer,
        (width * 1.04, proj_top * 0.90),
        (width * 1.18, proj_top * 1.16),
        z_top - 3.6, -0.32,
        xf_base @ Matrix.Translation((0.0, proj_top * 0.34, 0.0)),
        mat_idx=MAT_CONCRETE, bevel_w=0.22, segs=2, uv_scale=0.012,
        y_shift_top=proj_top * 0.14
    )

    # Tier 1: Broad monumental battered concrete buttress (-3.8 .. -31.5m)
    t1_b = proj_top * 1.52
    t1_t = proj_top * 1.00
    add_tapered_prism(
        bm, uv_layer,
        (width * 1.14, t1_b),
        (width * 0.96, t1_t),
        -31.5, z_top,
        xf_base @ Matrix.Translation((0.0, t1_b * 0.34, 0.0)),
        mat_idx=MAT_CONCRETE, bevel_w=0.28, segs=2, uv_scale=0.011,
        y_shift_top=-(t1_b - t1_t) * 0.34
    )

    # Recessed dark steel vertical armor spine & reveal on outer buttress face
    add_tapered_prism(
        bm, uv_layer,
        (width * 0.36, 1.05),
        (width * 0.32, 0.88),
        -31.0, z_top - 0.6,
        xf_base @ Matrix.Translation((0.0, t1_b * 0.78, 0.0)),
        mat_idx=MAT_STEEL, bevel_w=0.14, segs=1, uv_scale=0.032,
        y_shift_top=-(t1_b - t1_t) * 0.64
    )

    # Mid-cliff collar flange locking into belt gallery (-31.0 .. -37.2m)
    add_beveled_box(
        bm, uv_layer, (width * 1.24, t1_b * 1.16, 6.2),
        xf_base @ Matrix.Translation((0.0, t1_b * 0.45, -34.1)),
        mat_idx=MAT_STEEL, bevel_w=0.22, segs=2, uv_scale=0.028
    )

    # Tier 2: Mid-lower monolithic battered pier (-37.0 .. -62.0m)
    t2_b = proj_bot * 0.86
    t2_t = t1_b * 1.06
    add_tapered_prism(
        bm, uv_layer,
        (width * 1.32, t2_b),
        (width * 1.14, t2_t),
        -62.0, -36.8,
        xf_base @ Matrix.Translation((0.0, t2_b * 0.36, 0.0)),
        mat_idx=MAT_CONCRETE, bevel_w=0.30, segs=2, uv_scale=0.011,
        y_shift_top=-(t2_b - t2_t) * 0.36
    )

    # Tier 3: Deep chasm foundation splayed footing (-61.5 .. -85.0m)
    add_tapered_prism(
        bm, uv_layer,
        (width * 1.50, proj_bot),
        (width * 1.34, t2_b * 1.04),
        z_bot, -61.2,
        xf_base @ Matrix.Translation((0.0, proj_bot * 0.38, 0.0)),
        mat_idx=MAT_CONCRETE, bevel_w=0.32, segs=2, uv_scale=0.011,
        y_shift_top=-(proj_bot - t2_b * 1.04) * 0.38
    )

    # Snow drift cap resting atop the mid-cliff collar ledge (-31.0m)
    add_tapered_prism(
        bm, uv_layer,
        (width * 1.12, t1_b * 0.65),
        (width * 0.66, t1_b * 0.24),
        -31.05, -29.70,
        xf_base @ Matrix.Translation((0.0, t1_b * 0.70, 0.0)),
        mat_idx=MAT_SNOW, bevel_w=0.24, segs=2, uv_scale=0.045, smooth=True
    )

    if include_slit:
        add_beveled_box(
            bm, uv_layer, (0.48, 0.44, 15.0),
            xf_base @ Matrix.Translation((0.0, t1_b * 0.66, -18.2)),
            mat_idx=MAT_SLIT_RED, bevel_w=0.04, segs=1, uv_scale=0.08
        )


def add_ventilation_grille_bay(
    bm, uv_layer, center_xyz, rot_z_mat, width=8.6, height=11.5, depth=1.9, slats=8, add_red_slit=False
):
    """Deep beveled concrete/steel exhaust alcove with true 3D angled louver slats."""
    xf = Matrix.Translation(center_xyz) @ rot_z_mat
    frame_t = 0.72

    add_beveled_box(
        bm, uv_layer, (width + frame_t * 2.0, depth, frame_t),
        xf @ Matrix.Translation((0.0, depth * 0.22, height * 0.5 + frame_t * 0.4)),
        mat_idx=MAT_STEEL, bevel_w=0.14, segs=1, uv_scale=0.036
    )
    add_beveled_box(
        bm, uv_layer, (width + frame_t * 2.0, depth, frame_t),
        xf @ Matrix.Translation((0.0, depth * 0.22, -height * 0.5 - frame_t * 0.4)),
        mat_idx=MAT_STEEL, bevel_w=0.14, segs=1, uv_scale=0.036
    )
    for sgn in (-1.0, 1.0):
        add_beveled_box(
            bm, uv_layer, (frame_t, depth, height),
            xf @ Matrix.Translation((sgn * (width * 0.5 + frame_t * 0.4), depth * 0.22, 0.0)),
            mat_idx=MAT_STEEL, bevel_w=0.14, segs=1, uv_scale=0.036
        )

    add_beveled_box(
        bm, uv_layer, (width * 0.96, 0.35, height * 0.96),
        xf @ Matrix.Translation((0.0, -depth * 0.16, 0.0)),
        mat_idx=MAT_GRATE, bevel_w=0.0, segs=1, uv_scale=0.06
    )

    for si in range(slats):
        frac = (float(si) + 0.5) / float(slats) - 0.5
        sz = frac * (height * 0.88)
        slat_xf = (
            xf
            @ Matrix.Translation((0.0, depth * 0.32, sz))
            @ Matrix.Rotation(math.radians(-32.0), 4, "X")
        )
        add_beveled_box(
            bm, uv_layer, (width * 0.94, 0.85, 0.24),
            slat_xf, mat_idx=MAT_STEEL, bevel_w=0.04, segs=1, uv_scale=0.045
        )

    add_beveled_box(
        bm, uv_layer, (0.44, depth * 0.82, height * 0.96),
        xf @ Matrix.Translation((0.0, depth * 0.28, 0.0)),
        mat_idx=MAT_STEEL, bevel_w=0.08, segs=1, uv_scale=0.045
    )

    if add_red_slit:
        add_beveled_box(
            bm, uv_layer, (width * 0.72, 0.28, 0.38),
            xf @ Matrix.Translation((0.0, depth * 0.40, height * 0.5 + frame_t * 0.95)),
            mat_idx=MAT_SLIT_RED, bevel_w=0.03, segs=1, uv_scale=0.12
        )


def add_recessed_armor_alcove(
    bm, uv_layer, center_xyz, rot_z_mat, width=10.5, height=18.0, add_pipes=True, add_red_slit=True
):
    """Deep beveled cliffside armor alcove with blast shutter, catwalk balcony & coolant pipes."""
    xf = Matrix.Translation(center_xyz) @ rot_z_mat

    add_tapered_prism(
        bm, uv_layer, (width + 1.8, 2.4), (width + 2.4, 3.2),
        height * 0.5, height * 0.5 + 1.8,
        xf @ Matrix.Translation((0.0, 0.9, 0.0)),
        mat_idx=MAT_CONCRETE, bevel_w=0.20, segs=2, uv_scale=0.014
    )
    add_beveled_box(
        bm, uv_layer, (width + 2.2, 2.8, 1.3),
        xf @ Matrix.Translation((0.0, 1.0, -height * 0.5 - 0.6)),
        mat_idx=MAT_STEEL, bevel_w=0.16, segs=1, uv_scale=0.032
    )

    for sgn in (-1.0, 1.0):
        add_beveled_box(
            bm, uv_layer, (width * 0.44, 0.95, height * 0.90),
            xf @ Matrix.Translation((sgn * width * 0.24, 0.20, 0.0)),
            mat_idx=MAT_STEEL, bevel_w=0.14, segs=1, uv_scale=0.030
        )
        for rz in (-height * 0.26, 0.0, height * 0.26):
            add_beveled_box(
                bm, uv_layer, (width * 0.40, 0.58, 0.72),
                xf @ Matrix.Translation((sgn * width * 0.24, 0.80, rz)),
                mat_idx=MAT_CONCRETE, bevel_w=0.10, segs=1, uv_scale=0.018
            )

    if add_pipes:
        for px in (-width * 0.44, width * 0.44):
            p_bot = xf @ Vector((px, 1.25, -height * 0.48))
            p_top = xf @ Vector((px, 1.25, height * 0.48))
            add_cylinder_between(bm, uv_layer, p_bot, p_top, 0.42, 0.42, segs=24, mat_idx=MAT_STEEL)
            for cz in (-height * 0.30, 0.0, height * 0.30):
                c0 = xf @ Vector((px, 1.25, cz - 0.32))
                c1 = xf @ Vector((px, 1.25, cz + 0.32))
                add_cylinder_between(bm, uv_layer, c0, c1, 0.58, 0.58, segs=24, mat_idx=MAT_CONCRETE)

    if add_red_slit:
        add_beveled_box(
            bm, uv_layer, (0.42, 0.35, height * 0.72),
            xf @ Matrix.Translation((0.0, 0.68, 0.0)),
            mat_idx=MAT_SLIT_RED, bevel_w=0.04, segs=1, uv_scale=0.10
        )

    rail_z = -height * 0.5 + 1.15
    add_beveled_box(
        bm, uv_layer, (width + 1.4, 0.14, 0.14),
        xf @ Matrix.Translation((0.0, 2.20, rail_z)),
        mat_idx=MAT_STEEL, bevel_w=0.02, segs=1, uv_scale=0.08
    )
    for si in range(6):
        sx = -width * 0.48 + (width * 0.96) * (float(si) / 5.0)
        add_beveled_box(
            bm, uv_layer, (0.14, 0.14, 1.25),
            xf @ Matrix.Translation((sx, 2.20, -height * 0.5 + 0.55)),
            mat_idx=MAT_STEEL, bevel_w=0.02, segs=1, uv_scale=0.08
        )


def add_diagonal_concrete_ribs(
    bm, uv_layer, p0, p1, z_top=-36.5, z_bot=-81.0, off_top=1.55, off_bot=4.95, pairs=2
):
    """
    Monumental diagonal brutalist concrete shear ribs seated FLUSH against the
    battered lower retaining wall (zero floating tips!), anchored into heavy
    concrete-steel gusset blocks at top belt and lower foundation footing.
    """
    mid, t_vec, n_out, length, rot = _wall_frame(p0, p1)
    if length < 13.0:
        return
    seg_len = length / float(pairs)
    v0 = Vector((p0[0], p0[1], 0.0))
    for i in range(pairs):
        a0 = v0 + t_vec * (i * seg_len + 2.2) + n_out * off_top
        a1 = v0 + t_vec * ((i + 1) * seg_len - 2.2) + n_out * off_top
        b0 = v0 + t_vec * (i * seg_len + 2.2) + n_out * off_bot
        b1 = v0 + t_vec * ((i + 1) * seg_len - 2.2) + n_out * off_bot

        # Twin crossing brutalist concrete shear beams flush along wall batter
        add_beam_between(
            bm, uv_layer,
            Vector((a0.x, a0.y, z_top)), Vector((b1.x, b1.y, z_bot)),
            width=2.2, depth=2.8, mat_idx=MAT_CONCRETE, bevel_w=0.22, segs=1, uv_scale=0.013
        )
        add_beam_between(
            bm, uv_layer,
            Vector((a1.x, a1.y, z_top)), Vector((b0.x, b0.y, z_bot)),
            width=2.2, depth=2.8, mat_idx=MAT_CONCRETE, bevel_w=0.22, segs=1, uv_scale=0.013
        )
        # Solid anchor gusset pads locking top ends into mid-cliff belt & bottom into cliff base
        for pt_anc, z_anc in ((a0, z_top), (a1, z_top), (b0, z_bot), (b1, z_bot)):
            add_beveled_box(
                bm, uv_layer, (3.4, 3.6, 3.6),
                Matrix.Translation((pt_anc.x - n_out.x * 0.4, pt_anc.y - n_out.y * 0.4, z_anc)) @ rot,
                mat_idx=MAT_STEEL, bevel_w=0.20, segs=1, uv_scale=0.032
            )
        # Central junction armor boss where diagonal concrete ribs intersect
        jx = (a0.x + a1.x + b0.x + b1.x) * 0.25
        jy = (a0.y + a1.y + b0.y + b1.y) * 0.25
        jz = (z_top + z_bot) * 0.5
        add_beveled_box(
            bm, uv_layer, (4.4, 3.4, 4.4),
            Matrix.Translation((jx, jy, jz)) @ rot,
            mat_idx=MAT_STEEL, bevel_w=0.24, segs=2, uv_scale=0.030
        )


def add_cantilevered_pier(
    bm, uv_layer, x_center, width_root, width_tip, y_root=-42.0, y_blade_end=-64.0, y_tip=-85.0
):
    """
    Build one of the TWO iconic Starkiller Base cantilevered flight/turbolaser piers:
      - Deep battered armored concrete blade foundation plunging to Z=-85m
      - Sculpted multi-ribbed overhanging flight prow cantilevered 21m over the snow abyss
      - Precision-anchored twin diagonal box-girder trusses + K-bracing + 24-seg hydraulics
        (EVERY member locked solidly into both the prow keel and blade wall shoes!)
      - Bold heavy twin-rail steel edge bumpers (iconic double-bar look from 33823.webp)
      - Stepped two-tier cantilevered steel service catwalks with stanchions, rails & stairways
      - Flush octagonal turbolaser hardpoint ring framed cleanly in a square steel apron pad
    """
    hr = width_root * 0.5
    ht = width_tip * 0.5

    # 1. Deep Battered Concrete-and-Steel Blade Pier Foundation (Y=y_root .. y_blade_end, Z=-85..0)
    blade_poly_ccw = [
        (x_center - hr, y_root + 2.5),
        (x_center - hr, y_blade_end + 4.5),
        (x_center - ht * 1.04, y_blade_end),
        (x_center + ht * 1.04, y_blade_end),
        (x_center + hr, y_blade_end + 4.5),
        (x_center + hr, y_root + 2.5),
    ]
    blade_tiers = [
        (-85.0, 5.2),
        (-60.0, 3.0),
        (-37.2, 1.5),
        (-36.0, 2.9),
        (-31.8, 2.9),
        (-30.5, 1.1),
        (-5.8, 0.2),
        (-4.5, -1.1),
        (-3.6, 0.4),
        (-0.26, 0.0),
    ]
    blade_mats = [
        MAT_CONCRETE, MAT_CONCRETE, MAT_STEEL, MAT_STEEL, MAT_STEEL,
        MAT_CONCRETE, MAT_STEEL, MAT_STEEL, MAT_CONCRETE
    ]
    add_lofted_poly_hull(
        bm, uv_layer, blade_poly_ccw, blade_tiers, mat_by_band=blade_mats,
        cap_top=True, cap_bot=True, uv_scale=0.011
    )

    # Vertical brutalist retaining buttresses & exhaust grilles on blade pier flanks
    for sgn in (-1.0, 1.0):
        rot_flank = Matrix.Rotation(math.radians(90.0 if sgn > 0 else -90.0), 4, "Z")
        for by in (y_root - 7.5, y_blade_end + 6.5):
            add_brutalist_buttress(
                bm, uv_layer, (x_center + sgn * hr, by), rot_flank,
                width=3.6, proj_top=2.6, proj_bot=6.8, z_top=-4.2, z_bot=-85.0,
                include_slit=(by < y_root - 12.0)
            )
        add_ventilation_grille_bay(
            bm, uv_layer, (x_center + sgn * (hr + 0.55), (y_root + y_blade_end) * 0.5, -18.5), rot_flank,
            width=6.8, height=11.0, depth=1.7, slats=7, add_red_slit=True
        )
        # Flush lower diagonal concrete shear ribs anchored into belt & foundation
        if sgn > 0:
            add_diagonal_concrete_ribs(
                bm, uv_layer,
                (x_center + hr, y_blade_end + 5.0), (x_center + hr, y_root - 1.5),
                z_top=-36.5, z_bot=-81.0, off_top=1.45, off_bot=4.75, pairs=1
            )
        else:
            add_diagonal_concrete_ribs(
                bm, uv_layer,
                (x_center - hr, y_root - 1.5), (x_center - hr, y_blade_end + 5.0),
                z_top=-36.5, z_bot=-81.0, off_top=1.45, off_bot=4.75, pairs=1
            )

    # Front sheer face of blade pier beneath the cantilevered prow (faces -Y)
    rot_front = Matrix.Rotation(math.radians(180.0), 4, "Z")
    add_ventilation_grille_bay(
        bm, uv_layer, (x_center, y_blade_end - 0.55, -20.0), rot_front,
        width=width_tip * 0.56, height=13.5, depth=1.9, slats=9, add_red_slit=True
    )
    add_recessed_armor_alcove(
        bm, uv_layer, (x_center, y_blade_end - 2.25, -52.5), rot_front,
        width=width_tip * 0.52, height=20.0, add_pipes=True, add_red_slit=True
    )

    # 2. Sculpted Multi-Ribbed Cantilevered Flight Prow Hull (Y=y_blade_end+5 .. y_tip, Z=-7.2..-0.24)
    prow_y0 = y_blade_end + 5.0
    prow_len = abs(y_tip - prow_y0)
    prow_mid_y = (y_tip + prow_y0) * 0.5

    # Upper sleek cantilevered armored concrete deck box (-3.2 .. -0.24)
    add_tapered_prism(
        bm, uv_layer,
        (width_tip * 0.96, prow_len * 0.95),
        (width_tip * 1.04, prow_len),
        -3.2, -0.24,
        Matrix.Translation((x_center, prow_mid_y, 0.0)),
        mat_idx=MAT_CONCRETE, bevel_w=0.26, segs=2, uv_scale=0.014,
        y_shift_top=-prow_len * 0.02
    )
    # Lower stepped dark-gunmetal armored keel belly (-6.8 .. -3.0)
    add_tapered_prism(
        bm, uv_layer,
        (width_tip * 0.72, prow_len * 0.66),
        (width_tip * 0.92, prow_len * 0.92),
        -6.8, -3.0,
        Matrix.Translation((x_center, prow_mid_y + prow_len * 0.06, 0.0)),
        mat_idx=MAT_STEEL, bevel_w=0.22, segs=2, uv_scale=0.028,
        y_shift_top=-prow_len * 0.08
    )

    # Longitudinal armored keel spine ribs under cantilevered prow belly
    for r_frac in (-0.34, 0.0, 0.34):
        rx = x_center + width_tip * r_frac
        add_tapered_prism(
            bm, uv_layer,
            (1.35, prow_len * 0.60),
            (1.55, prow_len * 0.88),
            -7.5, -2.8,
            Matrix.Translation((rx, prow_mid_y + prow_len * 0.08, 0.0)),
            mat_idx=MAT_CONCRETE, bevel_w=0.14, segs=1, uv_scale=0.022,
            y_shift_top=-prow_len * 0.10
        )

    # Sculpted dark gunmetal prow nose armor fascia & recessed machinery louver bay at Y = y_tip
    add_tapered_prism(
        bm, uv_layer,
        (width_tip * 0.84, 3.2),
        (width_tip * 1.02, 4.2),
        -4.2, -0.24,
        Matrix.Translation((x_center, y_tip + 1.8, 0.0)),
        mat_idx=MAT_STEEL, bevel_w=0.20, segs=2, uv_scale=0.032,
        y_shift_top=-0.35
    )
    # Recessed prow nose vent grate bay
    add_beveled_box(
        bm, uv_layer, (width_tip * 0.56, 0.65, 1.55),
        Matrix.Translation((x_center, y_tip + 0.12, -2.35)),
        mat_idx=MAT_GRATE, bevel_w=0.06, segs=1, uv_scale=0.07
    )
    # Heavy vertical armored prow nose bumper fangs framing the vent bay
    for sgn in (-1.0, 1.0):
        add_beveled_box(
            bm, uv_layer, (1.45, 1.35, 3.4),
            Matrix.Translation((x_center + sgn * (width_tip * 0.36), y_tip + 0.25, -1.95)),
            mat_idx=MAT_STEEL, bevel_w=0.12, segs=1, uv_scale=0.04
        )

    # 3. Precision-Anchored Angled Underside Support Trusses & K-Bracing!
    #    Every single beam starts strictly INSIDE the solid prow keel above
    #    and terminates strictly INSIDE the solid blade wall anchor shoes below!
    truss_xs = [-ht * 0.56, ht * 0.56]
    p_top_y = y_tip + 4.8          # Solidly inside prow keel belly!
    p_top_z = -5.4                 # Embedded inside prow keel box (-6.8..-3.0)
    p_bot_y = y_blade_end + 1.2    # Embedded cleanly inside blade wall front (-64 + 1.2)
    p_bot_z = -46.5                # Solidly inside armored anchor shoe at Z=-46.5m!

    for tx in truss_xs:
        px = x_center + tx
        p_tip_top = Vector((px, p_top_y, p_top_z))
        p_wall_deep = Vector((px, p_bot_y, p_bot_z))

        # Primary colossal diagonal steel box-girder chord
        add_beam_between(
            bm, uv_layer, p_tip_top, p_wall_deep,
            width=2.1, depth=2.7, mat_idx=MAT_STEEL, bevel_w=0.18, segs=1, uv_scale=0.030
        )

        # Secondary inner diagonal concrete compression strut (from mid-keel into upper blade wall!)
        p_mid_keel = Vector((px, (p_top_y + y_blade_end) * 0.5 + 1.5, -5.2))
        p_wall_mid = Vector((px, y_blade_end + 1.5, -26.5))
        add_beam_between(
            bm, uv_layer, p_mid_keel, p_wall_mid,
            width=1.45, depth=1.80, mat_idx=MAT_CONCRETE, bevel_w=0.14, segs=1, uv_scale=0.020
        )
        # Concrete anchor shoe for secondary strut at Z=-26.5m
        add_beveled_box(
            bm, uv_layer, (3.2, 4.2, 4.4),
            Matrix.Translation((px, y_blade_end + 0.2, -26.5)),
            mat_idx=MAT_STEEL, bevel_w=0.18, segs=1, uv_scale=0.032
        )

        # Vertical steel web post locking chord to prow keel directly underneath prow center
        p_chord_v = p_tip_top.lerp(p_wall_deep, 0.30)
        p_keel_v = Vector((px, p_chord_v.y, -4.4))
        add_beam_between(
            bm, uv_layer, p_chord_v, p_keel_v,
            width=1.10, depth=1.10, mat_idx=MAT_STEEL, bevel_w=0.08, segs=1
        )
        # Horizontal compression tie locking chord at Z=-22m cleanly back into blade pier wall!
        p_chord_h = p_tip_top.lerp(p_wall_deep, 0.42)
        p_wall_h = Vector((px, y_blade_end + 1.2, p_chord_h.z))
        add_beam_between(
            bm, uv_layer, p_chord_h, p_wall_h,
            width=1.15, depth=1.25, mat_idx=MAT_STEEL, bevel_w=0.08, segs=1
        )

        # Heavy 24-segment hydraulic stabilizer piston from outer prow keel into mid-blade shoe
        p_hyd_a = Vector((px, p_top_y + 2.5, -5.0))
        p_hyd_b = Vector((px, y_blade_end + 1.0, -25.5))
        add_cylinder_between(bm, uv_layer, p_hyd_a, p_hyd_b, 0.56, 0.68, segs=24, mat_idx=MAT_STEEL)

        # Massive armored concrete-steel wall anchor shoe at Z=-46.5m
        add_beveled_box(
            bm, uv_layer, (3.8, 5.4, 6.8),
            Matrix.Translation((px, y_blade_end - 0.8, p_bot_z)),
            mat_idx=MAT_CONCRETE, bevel_w=0.24, segs=2, uv_scale=0.016
        )

    # Transverse steel crossbeams & K-truss X-bracing tying twin underside trusses together
    fracs = (0.18, 0.44, 0.72)
    for frac in fracs:
        ya = p_top_y * (1.0 - frac) + p_bot_y * frac
        za = p_top_z * (1.0 - frac) + p_bot_z * frac
        pl = Vector((x_center + truss_xs[0], ya, za))
        pr = Vector((x_center + truss_xs[1], ya, za))
        add_beam_between(bm, uv_layer, pl, pr, width=1.15, depth=1.30, mat_idx=MAT_STEEL, bevel_w=0.10, segs=1)
    # Cross-X ties between bay 0->1 and bay 1->2
    for f0, f1 in ((0.18, 0.44), (0.44, 0.72)):
        y0, z0 = p_top_y * (1.0 - f0) + p_bot_y * f0, p_top_z * (1.0 - f0) + p_bot_z * f0
        y1, z1 = p_top_y * (1.0 - f1) + p_bot_y * f1, p_top_z * (1.0 - f1) + p_bot_z * f1
        add_beam_between(
            bm, uv_layer,
            Vector((x_center + truss_xs[0], y0, z0)),
            Vector((x_center + truss_xs[1], y1, z1)),
            width=0.72, depth=0.72, mat_idx=MAT_STEEL, bevel_w=0.06, segs=1
        )
        add_beam_between(
            bm, uv_layer,
            Vector((x_center + truss_xs[1], y0, z0)),
            Vector((x_center + truss_xs[0], y1, z1)),
            width=0.72, depth=0.72, mat_idx=MAT_STEEL, bevel_w=0.06, segs=1
        )

    # 4. Bold Iconic Twin-Rail Heavy Steel Edge Bumpers (unmistakable 33823.webp detail!)
    for sgn in (-1.0, 1.0):
        pts_edge = [
            Vector((x_center + sgn * (hr + 0.60), y_root - 1.2, 0.0)),
            Vector((x_center + sgn * (hr + 0.60), y_blade_end + 4.5, 0.0)),
            Vector((x_center + sgn * (ht + 0.60), y_tip + 0.8, 0.0)),
        ]
        for seg_i in range(2):
            ep0, ep1 = pts_edge[seg_i], pts_edge[seg_i + 1]
            # Upper bold beveled gunmetal bumper beam (Z = +0.58m)
            add_beam_between(
                bm, uv_layer,
                Vector((ep0.x, ep0.y, 0.58)), Vector((ep1.x, ep1.y, 0.58)),
                width=1.08, depth=1.08, mat_idx=MAT_STEEL, bevel_w=0.16, segs=2, uv_scale=0.042
            )
            # Lower heavy parallel crash bumper beam (Z = -1.28m)
            add_beam_between(
                bm, uv_layer,
                Vector((ep0.x + sgn * 0.28, ep0.y, -1.28)), Vector((ep1.x + sgn * 0.28, ep1.y, -1.28)),
                width=0.92, depth=0.82, mat_idx=MAT_STEEL, bevel_w=0.12, segs=1, uv_scale=0.042
            )
            seg_l = (ep1 - ep0).length
            n_brk = max(3, int(seg_l / 4.2))
            for bi in range(n_brk + 1):
                f = float(bi) / float(n_brk)
                bp = ep0.lerp(ep1, f)
                add_beveled_box(
                    bm, uv_layer, (1.75, 0.72, 2.55),
                    Matrix.Translation((bp.x - sgn * 0.40, bp.y, -0.35)),
                    mat_idx=MAT_CONCRETE, bevel_w=0.08, segs=1, uv_scale=0.032
                )
                if bi % 2 == 1:
                    add_beveled_box(
                        bm, uv_layer, (0.36, 1.45, 0.36),
                        Matrix.Translation((bp.x + sgn * 0.26, bp.y, -0.34)),
                        mat_idx=MAT_BEACON_AMBER, bevel_w=0.03, segs=1, uv_scale=0.12
                    )

    # Front prow heavy twin-rail steel bumper wrap & guidance beacons at Y = y_tip
    add_beveled_box(
        bm, uv_layer, (width_tip + 1.8, 1.20, 1.04),
        Matrix.Translation((x_center, y_tip - 0.15, 0.58)),
        mat_idx=MAT_STEEL, bevel_w=0.18, segs=2, uv_scale=0.042
    )
    add_beveled_box(
        bm, uv_layer, (width_tip + 2.2, 0.96, 0.78),
        Matrix.Translation((x_center, y_tip - 0.35, -1.28)),
        mat_idx=MAT_STEEL, bevel_w=0.14, segs=1, uv_scale=0.042
    )
    add_beveled_box(
        bm, uv_layer, (width_tip * 0.54, 0.40, 0.44),
        Matrix.Translation((x_center, y_tip - 0.45, -0.35)),
        mat_idx=MAT_BEACON_AMBER, bevel_w=0.04, segs=1, uv_scale=0.10
    )
    for sgn in (-1.0, 1.0):
        add_beveled_box(
            bm, uv_layer, (1.25, 0.56, 0.52),
            Matrix.Translation((x_center + sgn * (ht - 1.1), y_tip - 0.46, -0.35)),
            mat_idx=MAT_SLIT_RED, bevel_w=0.05, segs=1, uv_scale=0.12
        )
        bx = x_center + sgn * (ht - 0.9)
        by = y_tip + 2.5
        add_cylinder_between(
            bm, uv_layer, Vector((bx, by, 0.0)), Vector((bx, by, 1.42)),
            0.60, 0.48, segs=24, mat_idx=MAT_STEEL
        )
        add_cylinder_between(
            bm, uv_layer, Vector((bx, by, 1.22)), Vector((bx, by, 1.60)),
            0.70, 0.64, segs=24, mat_idx=MAT_STEEL
        )

    # 5. Stepped Cantilevered Service Catwalks (2 Levels: Z=-3.6m & Z=-8.8m) along Pier Flanks
    for sgn in (-1.0, 1.0):
        cw_x = x_center + sgn * (hr + 1.95)
        cw_y0 = y_root - 2.0
        cw_y1 = y_blade_end + 4.8
        cw_len = abs(cw_y0 - cw_y1)
        cw_mid_y = (cw_y0 + cw_y1) * 0.5

        for lvl_i, z_cw in enumerate((-3.6, -8.8)):
            lx = cw_x + sgn * (0.0 if lvl_i == 0 else 0.75)
            ly_len = cw_len if lvl_i == 0 else cw_len * 0.76
            ly_mid = cw_mid_y + (0.0 if lvl_i == 0 else 2.2)
            add_beveled_box(
                bm, uv_layer, (2.4, ly_len, 0.34),
                Matrix.Translation((lx, ly_mid, z_cw)),
                mat_idx=MAT_GRATE, bevel_w=0.05, segs=1, uv_scale=0.06
            )
            rx = lx + sgn * 1.12
            add_beveled_box(
                bm, uv_layer, (0.24, ly_len, 0.46),
                Matrix.Translation((rx, ly_mid, z_cw + 0.16)),
                mat_idx=MAT_STEEL, bevel_w=0.04, segs=1
            )
            for rz_off in (0.72, 1.28):
                add_beveled_box(
                    bm, uv_layer, (0.12, ly_len, 0.12),
                    Matrix.Translation((rx, ly_mid, z_cw + rz_off)),
                    mat_idx=MAT_STEEL, bevel_w=0.02, segs=1
                )
            n_st = max(5, int(ly_len / 3.8))
            for si in range(n_st + 1):
                sy = (ly_mid - ly_len * 0.5) + ly_len * (float(si) / float(n_st))
                add_beveled_box(
                    bm, uv_layer, (0.14, 0.14, 1.32),
                    Matrix.Translation((rx, sy, z_cw + 0.68)),
                    mat_idx=MAT_STEEL, bevel_w=0.02, segs=1
                )
                if si % 2 == 0:
                    add_beam_between(
                        bm, uv_layer,
                        Vector((x_center + sgn * (hr - 0.3), sy, z_cw - 2.6)),
                        Vector((rx, sy, z_cw - 0.15)),
                        width=0.34, depth=0.42, mat_idx=MAT_STEEL, bevel_w=0.04, segs=1
                    )

        p_st0 = Vector((cw_x + sgn * 0.35, cw_mid_y - cw_len * 0.36, -3.6))
        p_st1 = Vector((cw_x + sgn * 0.70, cw_mid_y - cw_len * 0.10, -8.8))
        add_beam_between(bm, uv_layer, p_st0, p_st1, width=1.15, depth=0.35, mat_idx=MAT_GRATE, bevel_w=0.04, segs=1)
        add_beam_between(
            bm, uv_layer, p_st0 + Vector((sgn * 0.55, 0.0, 1.15)), p_st1 + Vector((sgn * 0.55, 0.0, 1.15)),
            width=0.12, depth=0.12, mat_idx=MAT_STEEL, bevel_w=0.02, segs=1
        )

    # 6. Clean Flush-Framed Turbolaser / Flight-Control Hardpoint Ring at Pier Tip (Z=-0.05..0.0)
    pad_y = y_tip + 11.5
    pad_r_out = min(7.2, width_tip * 0.32)
    pad_r_in = pad_r_out * 0.68
    # Clean flush beveled dark steel apron square around ring (Z = -0.22..-0.015 so zero seam crossing!)
    apron_sz = pad_r_out * 2.15
    add_beveled_box(
        bm, uv_layer, (apron_sz, apron_sz, 0.22),
        Matrix.Translation((x_center, pad_y, -0.125)),
        mat_idx=MAT_STEEL, bevel_w=0.04, segs=1, uv_scale=0.04
    )
    segs_ring = 24
    for s in range(segs_ring):
        a0 = (2.0 * math.pi * s) / float(segs_ring)
        a1 = (2.0 * math.pi * (s + 1)) / float(segs_ring)
        v_ib0 = bm.verts.new(Vector((x_center + pad_r_in * math.cos(a0), pad_y + pad_r_in * math.sin(a0), -0.18)))
        v_ib1 = bm.verts.new(Vector((x_center + pad_r_in * math.cos(a1), pad_y + pad_r_in * math.sin(a1), -0.18)))
        v_ob0 = bm.verts.new(Vector((x_center + pad_r_out * math.cos(a0), pad_y + pad_r_out * math.sin(a0), -0.18)))
        v_ob1 = bm.verts.new(Vector((x_center + pad_r_out * math.cos(a1), pad_y + pad_r_out * math.sin(a1), -0.18)))
        v_it0 = bm.verts.new(Vector((x_center + pad_r_in * math.cos(a0), pad_y + pad_r_in * math.sin(a0), 0.0)))
        v_it1 = bm.verts.new(Vector((x_center + pad_r_in * math.cos(a1), pad_y + pad_r_in * math.sin(a1), 0.0)))
        v_ot0 = bm.verts.new(Vector((x_center + pad_r_out * math.cos(a0), pad_y + pad_r_out * math.sin(a0), 0.0)))
        v_ot1 = bm.verts.new(Vector((x_center + pad_r_out * math.cos(a1), pad_y + pad_r_out * math.sin(a1), 0.0)))
        ring_fs = [
            bm.faces.new((v_it0, v_ot0, v_ot1, v_it1)),
            bm.faces.new((v_ib0, v_ib1, v_it1, v_it0)),
            bm.faces.new((v_ob0, v_ot0, v_ot1, v_ob1)),
        ]
        for rf in ring_fs:
            rf.material_index = MAT_STEEL
            rf.smooth = False
        _apply_world_box_uv(ring_fs, uv_layer, uv_scale=0.05)

    add_cylinder_between(
        bm, uv_layer,
        Vector((x_center, pad_y, -0.22)), Vector((x_center, pad_y, -0.04)),
        pad_r_in * 0.96, pad_r_in * 0.96, segs=24, mat_idx=MAT_GRATE
    )


def add_recessed_blast_grate(bm, uv_layer, cx, cy, sx, sy, rot_deg=0.0):
    xf = Matrix.Translation((cx, cy, 0.0)) @ Matrix.Rotation(math.radians(rot_deg), 4, "Z")
    ft = 0.44
    for sgn in (-1.0, 1.0):
        add_beveled_box(
            bm, uv_layer, (sx + ft * 2.0, ft, 0.24),
            xf @ Matrix.Translation((0.0, sgn * (sy * 0.5 + ft * 0.5), -0.12)),
            mat_idx=MAT_STEEL, bevel_w=0.04, segs=1, uv_scale=0.06
        )
        add_beveled_box(
            bm, uv_layer, (ft, sy, 0.24),
            xf @ Matrix.Translation((sgn * (sx * 0.5 + ft * 0.5), 0.0, -0.12)),
            mat_idx=MAT_STEEL, bevel_w=0.04, segs=1, uv_scale=0.06
        )
    add_beveled_box(
        bm, uv_layer, (sx, sy, 0.08),
        xf @ Matrix.Translation((0.0, 0.0, -0.24)),
        mat_idx=MAT_GRATE, bevel_w=0.0, segs=1, uv_scale=0.08
    )
    n_bars = max(5, int(sy / 0.85))
    for bi in range(n_bars):
        by = -sy * 0.46 + sy * 0.92 * (float(bi) / max(1.0, float(n_bars - 1)))
        bar_xf = (
            xf
            @ Matrix.Translation((0.0, by, -0.09))
            @ Matrix.Rotation(math.radians(24.0), 4, "X")
        )
        add_beveled_box(
            bm, uv_layer, (sx * 0.96, 0.24, 0.14),
            bar_xf, mat_idx=MAT_STEEL, bevel_w=0.02, segs=1, uv_scale=0.08
        )
    for sgn in (-0.30, 0.0, 0.30):
        add_beveled_box(
            bm, uv_layer, (0.20, sy * 0.96, 0.12),
            xf @ Matrix.Translation((sx * sgn, 0.0, -0.08)),
            mat_idx=MAT_STEEL, bevel_w=0.02, segs=1, uv_scale=0.08
        )


def add_perimeter_parapet_run(bm, uv_layer, p0, p1, inset_inward=0.95, height=1.35, add_floodlights=True):
    mid, t_vec, n_out, length, rot = _wall_frame(p0, p1)
    if length < 3.0:
        return
    c_pos = mid - n_out * inset_inward
    add_tapered_prism(
        bm, uv_layer,
        (length - 0.6, 1.58),
        (length - 0.9, 1.14),
        -0.06, height * 0.68,
        Matrix.Translation((c_pos.x, c_pos.y, 0.0)) @ rot,
        mat_idx=MAT_CONCRETE, bevel_w=0.14, segs=1, uv_scale=0.024
    )
    add_tapered_prism(
        bm, uv_layer,
        (length - 0.8, 1.26),
        (length - 1.0, 0.90),
        height * 0.66, height,
        Matrix.Translation((c_pos.x, c_pos.y, 0.0)) @ rot,
        mat_idx=MAT_STEEL, bevel_w=0.10, segs=1, uv_scale=0.045
    )

    n_pods = max(1, int(length / 20.0))
    v0 = Vector((p0[0], p0[1], 0.0)) - n_out * inset_inward
    for i in range(n_pods):
        frac = (float(i) + 0.5) / float(n_pods)
        pp = v0 + t_vec * (length * frac)
        add_beveled_box(
            bm, uv_layer, (2.8, 2.08, height + 0.36),
            Matrix.Translation((pp.x, pp.y, (height + 0.36) * 0.5 - 0.04)) @ rot,
            mat_idx=MAT_STEEL, bevel_w=0.12, segs=1, uv_scale=0.045
        )
        if add_floodlights:
            fl_xf = (
                Matrix.Translation((pp.x - n_out.x * 0.65, pp.y - n_out.y * 0.65, height + 0.44))
                @ rot
                @ Matrix.Rotation(math.radians(-18.0), 4, "X")
            )
            add_beveled_box(
                bm, uv_layer, (2.25, 1.15, 0.72),
                fl_xf, mat_idx=MAT_STEEL, bevel_w=0.08, segs=1, uv_scale=0.055
            )
            add_beveled_box(
                bm, uv_layer, (1.80, 0.18, 0.44),
                fl_xf @ Matrix.Translation((0.0, -0.54, -0.02)),
                mat_idx=MAT_BEACON_AMBER, bevel_w=0.02, segs=1, uv_scale=0.16
            )


def add_edge_snow_drift(bm, uv_layer, p0, p1, inset_inward=2.0, drift_width=8.5, max_h=1.45, seed=101):
    """
    Organic multi-segment wind-sculpted edge snow bank tucked snugly inside
    outer perimeter parapets & corners (strictly outside central parade snap zone!).
    """
    mid, t_vec, n_out, length, rot = _wall_frame(p0, p1)
    if length < 6.0:
        return
    segs_u = max(10, int(length / 2.8))
    segs_v = 6
    rng = np.random.default_rng(seed)
    v0 = Vector((p0[0], p0[1], 0.0)) - n_out * inset_inward

    grid_verts = []
    for iu in range(segs_u + 1):
        fu = float(iu) / float(segs_u)
        end_taper = math.sin(fu * math.pi) ** 0.52
        row = []
        for iv in range(segs_v + 1):
            fv = float(iv) / float(segs_v)
            prof = ((1.0 - fv) ** 1.38) * (0.28 + 0.72 * math.sin(min(1.0, fv * 2.8) * math.pi * 0.5))
            if iv == segs_v or iu == 0 or iu == segs_u:
                zh = -0.025
            else:
                ripple = 0.80 + 0.34 * math.sin(fu * 11.0 + seed * 0.7) * math.cos(fv * 4.0)
                zh = max(0.015, max_h * end_taper * prof * ripple * float(rng.uniform(0.92, 1.10)))
            pos = v0 + t_vec * (length * fu) - n_out * (fv * drift_width) + Vector((0.0, 0.0, zh))
            row.append(bm.verts.new(pos))
        grid_verts.append(row)

    faces = []
    for iu in range(segs_u):
        for iv in range(segs_v):
            a = grid_verts[iu][iv]
            b = grid_verts[iu + 1][iv]
            c = grid_verts[iu + 1][iv + 1]
            d = grid_verts[iu][iv + 1]
            f = bm.faces.new((a, b, c, d))
            f.material_index = MAT_SNOW
            f.smooth = True
            faces.append(f)
    _apply_world_box_uv(faces, uv_layer, uv_scale=0.045)


def add_chasm_catwalk_bridge(bm, uv_layer, x0, x1, y_pos, z_elev):
    span = abs(x1 - x0)
    cx = (x0 + x1) * 0.5
    add_beveled_box(
        bm, uv_layer, (span + 2.0, 3.2, 0.42),
        Matrix.Translation((cx, y_pos, z_elev)),
        mat_idx=MAT_GRATE, bevel_w=0.06, segs=1, uv_scale=0.06
    )
    for sgn in (-1.0, 1.0):
        add_beveled_box(
            bm, uv_layer, (span + 2.4, 0.34, 1.15),
            Matrix.Translation((cx, y_pos + sgn * 1.65, z_elev - 0.35)),
            mat_idx=MAT_STEEL, bevel_w=0.06, segs=1, uv_scale=0.05
        )
        add_beveled_box(
            bm, uv_layer, (span + 1.6, 0.14, 0.14),
            Matrix.Translation((cx, y_pos + sgn * 1.62, z_elev + 1.18)),
            mat_idx=MAT_STEEL, bevel_w=0.02, segs=1
        )
        n_st = max(5, int(span / 4.0))
        for si in range(n_st + 1):
            sx = x0 + span * (float(si) / float(n_st))
            add_beveled_box(
                bm, uv_layer, (0.16, 0.16, 1.25),
                Matrix.Translation((sx, y_pos + sgn * 1.62, z_elev + 0.62)),
                mat_idx=MAT_STEEL, bevel_w=0.02, segs=1
            )
    for sgn_end, ex in ((-1.0, x0), (1.0, x1)):
        for sgn_y in (-1.0, 1.0):
            add_beam_between(
                bm, uv_layer,
                Vector((ex - sgn_end * 0.8, y_pos + sgn_y * 1.4, z_elev - 6.8)),
                Vector((ex - sgn_end * 6.5, y_pos + sgn_y * 1.4, z_elev - 0.5)),
                width=0.58, depth=0.65, mat_idx=MAT_STEEL, bevel_w=0.06, segs=1
            )
    for frac in (0.30, 0.70):
        lx = x0 + span * frac
        add_beveled_box(
            bm, uv_layer, (1.8, 0.55, 0.32),
            Matrix.Translation((lx, y_pos - 1.55, z_elev - 0.52)),
            mat_idx=MAT_BEACON_AMBER, bevel_w=0.03, segs=1, uv_scale=0.14
        )


# ===========================================================================
# 5. Master Assembly: First Order Starkiller Rally / Parade Cliff Platform
# ===========================================================================

def build_sk_rally_platform():
    t0 = time.time()
    clear_scene()

    tex_paths = generate_pbr_textures(TEX_DIR)
    mats = build_materials(tex_paths)

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # -----------------------------------------------------------------------
    # A. MAIN CONTINUOUS BATTERED CLIFF-RETAINING HULL (Z=-85.0m .. Z=-0.26m)
    #    12-point CCW architectural planform matching 33823.webp:
    #      Upper deck: 212m wide X (-106..+106), 166m deep Y (-83..+83)
    #      Full battered cliff base & buttresses: ~224m X, ~172m Y, 85m skirt!
    # -----------------------------------------------------------------------
    main_hull_ccw = [
        (-92.0, 83.0),     # 0: Rear-left chamfer
        (-106.0, 66.0),    # 1: Left flank rear
        (-106.0, -34.0),   # 2: Left flank front
        (-96.0, -52.0),    # 3: Port stepped bastion wing prow
        (-80.0, -52.0),    # 4: Port bastion inner corner (meets Pier 1)
        (-80.0, -42.0),    # 5: Recessed central chasm wall start
        (36.0, -42.0),     # 6: Recessed right chasm notch corner
        (45.0, -62.0),     # 7: Massive Right Cliff Bastion inner prow
        (86.0, -57.0),     # 8: Right Cliff Bastion outer diagonal prow
        (106.0, -36.0),    # 9: Right flank front
        (106.0, 66.0),     # 10: Right flank rear
        (92.0, 83.0),      # 11: Rear-right chamfer
    ]
    hull_tiers = [
        (-85.0, 5.4),      # Deep mountain chasm skirt flare (locks into cliff!)
        (-60.0, 3.2),      # Mid-lower batter
        (-37.2, 1.5),      # Below horizontal cornice belt
        (-36.0, 3.0),      # Protruding mid-cliff horizontal armored belt
        (-31.8, 3.0),      # Mid-cliff belt gallery top
        (-30.5, 1.1),      # Upper retaining wall foot
        (-5.8, 0.2),       # Upper retaining wall top
        (-4.5, -1.2),      # Deep architectural shadow soffit reveal
        (-3.6, 0.6),       # Overhanging upper deck fascia crown
        (-0.26, 0.0),      # Sub-deck seat under exact Z=0.0 parade slabs
    ]
    hull_band_mats = [
        MAT_CONCRETE, MAT_CONCRETE, MAT_STEEL, MAT_STEEL, MAT_STEEL,
        MAT_CONCRETE, MAT_STEEL, MAT_STEEL, MAT_CONCRETE
    ]
    add_lofted_poly_hull(
        bm, uv, main_hull_ccw, hull_tiers, mat_by_band=hull_band_mats,
        cap_top=True, cap_bot=True, uv_scale=0.011
    )

    # Snow ledges resting atop the protruding mid-cliff belt gallery (Z=-31.8m)
    belt_snow_edges = [
        (main_hull_ccw[2], main_hull_ccw[3]),
        (main_hull_ccw[3], main_hull_ccw[4]),
        (main_hull_ccw[6], main_hull_ccw[7]),
        (main_hull_ccw[7], main_hull_ccw[8]),
        (main_hull_ccw[8], main_hull_ccw[9]),
    ]
    for p0, p1 in belt_snow_edges:
        mid, t_vec, n_out, length, rot = _wall_frame(p0, p1)
        add_tapered_prism(
            bm, uv,
            (length - 2.0, 2.0), (length - 3.6, 0.7),
            -31.85, -30.50,
            Matrix.Translation((mid.x + n_out.x * 2.0, mid.y + n_out.y * 2.0, 0.0)) @ rot,
            mat_idx=MAT_SNOW, bevel_w=0.20, segs=2, uv_scale=0.045, smooth=True
        )

    # -----------------------------------------------------------------------
    # B. TWIN FORWARD CANTILEVERED FLIGHT / TURBOLASER PIERS (Y -> -83.5m!)
    #    Matching the iconic left & center-left protruding arms in 33823.webp!
    # -----------------------------------------------------------------------
    # Pier 1 (Port Cantilevered Arm): X = -80 .. -48 (width 32m root -> 22m tip)
    add_cantilevered_pier(
        bm, uv, x_center=-64.0, width_root=32.0, width_tip=22.0,
        y_root=-42.0, y_blade_end=-63.0, y_tip=-83.5
    )
    # Pier 2 (Center-Hero Cantilevered Arm): X = -22 .. +14 (width 36m root -> 25m tip)
    add_cantilevered_pier(
        bm, uv, x_center=-4.0, width_root=36.0, width_tip=25.0,
        y_root=-42.0, y_blade_end=-65.0, y_tip=-83.5
    )

    # Suspended armored chasm catwalk bridges spanning both chasm notches
    add_chasm_catwalk_bridge(bm, uv, -48.0, -22.0, y_pos=-46.5, z_elev=-12.0)
    add_chasm_catwalk_bridge(bm, uv, -48.0, -22.0, y_pos=-48.0, z_elev=-28.0)
    add_chasm_catwalk_bridge(bm, uv, 14.0, 38.0, y_pos=-46.5, z_elev=-13.5)
    add_chasm_catwalk_bridge(bm, uv, 14.0, 39.5, y_pos=-49.0, z_elev=-29.5)

    # -----------------------------------------------------------------------
    # C. MONUMENTAL VERTICAL BRUTALIST RETAINING BUTTRESSES, DIAGONAL RIBS,
    #    RECESSED ARMOR ALCOVES & VENTILATION GRILLES AROUND ENTIRE CLIFFSIDE
    # -----------------------------------------------------------------------
    # 1. Right Cliff Bastion Front & Diagonal Faces (sweeping monumental brutalism!)
    right_bastion_edges = [
        (main_hull_ccw[6], main_hull_ccw[7], 2, True),
        (main_hull_ccw[7], main_hull_ccw[8], 3, True),
        (main_hull_ccw[8], main_hull_ccw[9], 2, True),
    ]
    for p0, p1, n_but, do_ribs in right_bastion_edges:
        mid, t_vec, n_out, length, rot = _wall_frame(p0, p1)
        v0 = Vector((p0[0], p0[1], 0.0))
        for bi in range(n_but):
            f = (float(bi) + 0.5) / float(n_but)
            bp = v0 + t_vec * (length * f)
            add_brutalist_buttress(
                bm, uv, (bp.x, bp.y), rot,
                width=4.8, proj_top=3.4, proj_bot=8.4, z_top=-3.6, z_bot=-85.0,
                include_slit=(bi % 2 == 0)
            )
        for bi in range(n_but - 1):
            f_mid = (float(bi) + 1.0) / float(n_but)
            ap = v0 + t_vec * (length * f_mid)
            if bi % 2 == 0:
                add_recessed_armor_alcove(
                    bm, uv, (ap.x + n_out.x * 0.7, ap.y + n_out.y * 0.7, -18.0), rot,
                    width=min(10.0, (length / n_but) * 0.62), height=17.0, add_pipes=True, add_red_slit=True
                )
            else:
                add_ventilation_grille_bay(
                    bm, uv, (ap.x + n_out.x * 0.7, ap.y + n_out.y * 0.7, -18.5), rot,
                    width=min(9.0, (length / n_but) * 0.58), height=12.5, depth=2.0, slats=8, add_red_slit=True
                )
        if do_ribs:
            add_diagonal_concrete_ribs(
                bm, uv, p0, p1, z_top=-36.5, z_bot=-81.0, off_top=1.55, off_bot=4.95, pairs=max(1, n_but - 1)
            )

    # 2. Central & Right Chasm Alcove Walls (Y=-42m)
    rot_neg_y = Matrix.Rotation(math.radians(180.0), 4, "Z")
    for bx in (-42.0, -28.0):
        add_brutalist_buttress(
            bm, uv, (bx, -42.0), rot_neg_y,
            width=3.6, proj_top=2.8, proj_bot=7.2, z_top=-3.8, z_bot=-85.0, include_slit=True
        )
    add_ventilation_grille_bay(
        bm, uv, (-35.0, -42.6, -18.5), rot_neg_y,
        width=8.0, height=13.5, depth=2.0, slats=9, add_red_slit=True
    )
    add_recessed_armor_alcove(
        bm, uv, (-35.0, -44.6, -54.0), rot_neg_y,
        width=9.6, height=22.0, add_pipes=True, add_red_slit=True
    )

    for bx in (19.5, 31.0):
        add_brutalist_buttress(
            bm, uv, (bx, -42.0), rot_neg_y,
            width=3.6, proj_top=2.8, proj_bot=7.2, z_top=-3.8, z_bot=-85.0, include_slit=False
        )
    add_ventilation_grille_bay(
        bm, uv, (25.2, -42.6, -18.5), rot_neg_y,
        width=7.4, height=13.0, depth=2.0, slats=8, add_red_slit=True
    )
    add_recessed_armor_alcove(
        bm, uv, (25.2, -44.6, -54.0), rot_neg_y,
        width=8.8, height=22.0, add_pipes=True, add_red_slit=True
    )

    # 3. Port Stepped Wing Bastion & Left/Right Mountain Flanks (-X and +X walls)
    flank_edges = [
        (main_hull_ccw[2], main_hull_ccw[3], 2, True),
        (main_hull_ccw[3], main_hull_ccw[4], 1, False),
        (main_hull_ccw[1], main_hull_ccw[2], 4, True),
        (main_hull_ccw[9], main_hull_ccw[10], 4, True),
    ]
    for p0, p1, n_but, do_ribs in flank_edges:
        mid, t_vec, n_out, length, rot = _wall_frame(p0, p1)
        v0 = Vector((p0[0], p0[1], 0.0))
        for bi in range(n_but):
            f = (float(bi) + 0.5) / float(n_but)
            bp = v0 + t_vec * (length * f)
            add_brutalist_buttress(
                bm, uv, (bp.x, bp.y), rot,
                width=4.6, proj_top=3.2, proj_bot=7.8, z_top=-3.8, z_bot=-85.0,
                include_slit=(bi % 2 == 1)
            )
        for bi in range(n_but - 1):
            f_mid = (float(bi) + 1.0) / float(n_but)
            ap = v0 + t_vec * (length * f_mid)
            if bi % 2 == 0:
                add_ventilation_grille_bay(
                    bm, uv, (ap.x + n_out.x * 0.65, ap.y + n_out.y * 0.65, -18.0), rot,
                    width=min(9.2, (length / n_but) * 0.54), height=11.5, depth=1.8, slats=7, add_red_slit=False
                )
            else:
                add_recessed_armor_alcove(
                    bm, uv, (ap.x + n_out.x * 0.65, ap.y + n_out.y * 0.65, -18.0), rot,
                    width=min(9.6, (length / n_but) * 0.54), height=16.5, add_pipes=True, add_red_slit=True
                )
        if do_ribs and length > 20.0:
            add_diagonal_concrete_ribs(
                bm, uv, p0, p1, z_top=-36.5, z_bot=-81.0, off_top=1.55, off_bot=4.95, pairs=max(1, n_but - 1)
            )

    # Rear mountain-anchoring retaining buttresses (+Y back edge)
    rot_pos_y = Matrix.Identity(4)
    for bx in (-68.0, -34.0, 0.0, 34.0, 68.0):
        add_brutalist_buttress(
            bm, uv, (bx, 83.0), rot_pos_y,
            width=4.6, proj_top=2.4, proj_bot=6.2, z_top=-4.2, z_bot=-85.0, include_slit=False
        )

    # -----------------------------------------------------------------------
    # D. SNOW-DUSTED UPPER PARADE DECK AT EXACT Z = 0.000m!
    #    Beveled geometric armor slabs divided by real 3D recessed parade/launch
    #    grid channels (Z = -0.22..0.0) so ZERO z-fighting and crisp grazing light!
    # -----------------------------------------------------------------------
    deck_zone_main = [
        (-92.0, 83.0), (-106.0, 66.0), (-106.0, -34.0),
        (-101.0, -42.0), (100.0, -42.0), (106.0, -36.0),
        (106.0, 66.0), (92.0, 83.0),
    ]
    deck_zone_port_wing = [
        (-106.0, -34.0), (-96.0, -52.0), (-80.0, -52.0), (-80.0, -42.0), (-101.0, -42.0),
    ]
    deck_zone_pier1 = [
        (-80.0, -42.0), (-80.0, -58.5), (-75.0, -83.5),
        (-53.0, -83.5), (-48.0, -58.5), (-48.0, -42.0),
    ]
    deck_zone_pier2 = [
        (-22.0, -42.0), (-22.0, -60.5), (-16.5, -83.5),
        (8.5, -83.5), (14.0, -60.5), (14.0, -42.0),
    ]
    deck_zone_right_bastion = [
        (36.0, -42.0), (45.0, -62.0), (86.0, -57.0), (106.0, -36.0), (100.0, -42.0),
    ]

    x_splits = [-106.0, -90.0, -74.0, -54.0, -36.0, -16.0, 0.0, 16.0, 36.0, 54.0, 74.0, 90.0, 106.0]
    y_splits = [-83.5, -69.0, -56.0, -42.0, -24.0, -6.0, 12.0, 30.0, 48.0, 65.0, 83.0]
    groove_half = 0.24

    grate_bays = [
        (-64.0, -49.5, 13.0, 5.2, 0.0),
        (-4.0, -49.5, 15.5, 5.6, 0.0),
        (-35.0, -34.0, 11.5, 4.4, 0.0),
        (25.0, -34.0, 11.5, 4.4, 0.0),
        (66.0, -49.0, 13.5, 4.8, 6.0),
        (-83.0, -14.0, 5.2, 13.0, 0.0),
        (83.0, -14.0, 5.2, 13.0, 0.0),
        (-83.0, 38.0, 5.2, 13.0, 0.0),
        (83.0, 38.0, 5.2, 13.0, 0.0),
    ]

    # Square cutouts for Pier 1 & Pier 2 flush turbolaser mounting apron pads (zero seam clipping!)
    pad_cutouts = [
        (-64.0, -72.0, 15.6, 15.6),
        (-4.0, -72.0, 16.2, 16.2),
    ]

    def _tile_overlaps_boxes(x0, x1, y0, y1, boxes):
        for bx, by, bsx, bsy in boxes:
            if not (x1 < bx - bsx * 0.5 - 0.35 or x0 > bx + bsx * 0.5 + 0.35
                    or y1 < by - bsy * 0.5 - 0.35 or y0 > by + bsy * 0.5 + 0.35):
                return True
        return False

    grate_boxes = [(g[0], g[1], g[2], g[3]) for g in grate_bays]
    all_cutouts = grate_boxes + pad_cutouts

    all_deck_zones = [
        (deck_zone_main, 0.015),
        (deck_zone_port_wing, 0.016),
        (deck_zone_pier1, 0.018),
        (deck_zone_pier2, 0.018),
        (deck_zone_right_bastion, 0.016),
    ]

    for zone_poly, uvs in all_deck_zones:
        for ix in range(len(x_splits) - 1):
            tx0 = x_splits[ix] + groove_half
            tx1 = x_splits[ix + 1] - groove_half
            if tx1 - tx0 < 0.8:
                continue
            for iy in range(len(y_splits) - 1):
                ty0 = y_splits[iy] + groove_half
                ty1 = y_splits[iy + 1] - groove_half
                if ty1 - ty0 < 0.8:
                    continue
                rect = [(tx0, ty0), (tx1, ty0), (tx1, ty1), (tx0, ty1)]
                clipped = clip_poly_to_convex(rect, zone_poly)
                if len(clipped) < 3:
                    continue

                if _tile_overlaps_boxes(tx0, tx1, ty0, ty1, all_cutouts):
                    mx = (tx0 + tx1) * 0.5
                    my = (ty0 + ty1) * 0.5
                    for sx0, sx1 in ((tx0, mx - 0.14), (mx + 0.14, tx1)):
                        for sy0, sy1 in ((ty0, my - 0.14), (my + 0.14, ty1)):
                            sub_c = clip_poly_to_convex(
                                [(sx0, sy0), (sx1, sy0), (sx1, sy1), (sx0, sy1)], zone_poly
                            )
                            if len(sub_c) >= 3:
                                is_cut = _tile_overlaps_boxes(sx0, sx1, sy0, sy1, all_cutouts)
                                z_sub = -0.25 if is_cut else 0.0
                                add_extruded_poly_slab(
                                    bm, uv, sub_c, z_bot=-0.28, z_top=z_sub,
                                    mat_idx=MAT_DECK if z_sub == 0.0 else MAT_STEEL,
                                    bevel_top=0.05 if z_sub == 0.0 else 0.0, uv_scale=uvs
                                )
                    continue

                add_extruded_poly_slab(
                    bm, uv, clipped, z_bot=-0.28, z_top=0.0,
                    mat_idx=MAT_DECK, bevel_top=0.055, uv_scale=uvs
                )

    # Embed the 9 recessed 3D Blast-Deflector Grate Bays cleanly at Z=-0.26..0.0
    for gx, gy, gsx, gsy, grot in grate_bays:
        add_recessed_blast_grate(bm, uv, gx, gy, gsx, gsy, rot_deg=grot)

    # Flush-embedded recessed deck runway / parade guidance beacons (Z=-0.03..0.0!)
    for by in range(-76, 66, 12):
        for sgn in (-1.0, 1.0):
            bx = -4.0 + sgn * 8.0 if by < -42 else sgn * 15.6
            add_beveled_box(
                bm, uv, (0.56, 2.3, 0.06),
                Matrix.Translation((bx, float(by), -0.03)),
                mat_idx=MAT_BEACON_AMBER, bevel_w=0.01, segs=1, uv_scale=0.18
            )
    for by in range(-76, -42, 10):
        for sgn in (-1.0, 1.0):
            bx = -64.0 + sgn * 6.8
            add_beveled_box(
                bm, uv, (0.50, 2.1, 0.06),
                Matrix.Translation((bx, float(by), -0.03)),
                mat_idx=MAT_BEACON_AMBER, bevel_w=0.01, segs=1, uv_scale=0.18
            )

    # -----------------------------------------------------------------------
    # E. LOW ARMORED PERIMETER PARAPET WALLS & EMBEDDED FLOODLIGHT HOUSINGS
    # -----------------------------------------------------------------------
    parapet_runs = [
        (main_hull_ccw[0], main_hull_ccw[1], True),
        (main_hull_ccw[1], main_hull_ccw[2], True),
        (main_hull_ccw[2], main_hull_ccw[3], True),
        (main_hull_ccw[3], main_hull_ccw[4], True),
        ((-48.0, -42.0), (-22.0, -42.0), True),
        ((14.0, -42.0), (36.0, -42.0), True),
        (main_hull_ccw[6], main_hull_ccw[7], True),
        (main_hull_ccw[7], main_hull_ccw[8], True),
        (main_hull_ccw[8], main_hull_ccw[9], True),
        (main_hull_ccw[9], main_hull_ccw[10], True),
        (main_hull_ccw[10], main_hull_ccw[11], True),
    ]
    for p0, p1, do_fl in parapet_runs:
        add_perimeter_parapet_run(
            bm, uv, p0, p1, inset_inward=1.05, height=1.36, add_floodlights=do_fl
        )

    shoulder_coords = [
        (-80.5, -43.0, -145.0),
        (-47.5, -43.0, -35.0),
        (-22.5, -43.0, -145.0),
        (14.5, -43.0, -35.0),
        (45.5, -60.5, -135.0),
        (85.2, -55.8, -45.0),
        (-95.2, -50.8, -135.0),
    ]
    for sx, sy, srot in shoulder_coords:
        sxf = Matrix.Translation((sx, sy, 0.0)) @ Matrix.Rotation(math.radians(srot), 4, "Z")
        add_tapered_prism(
            bm, uv, (3.6, 3.6), (2.8, 2.8), -0.10, 2.15, sxf,
            mat_idx=MAT_CONCRETE, bevel_w=0.18, segs=2, uv_scale=0.025
        )
        add_beveled_box(
            bm, uv, (2.25, 1.5, 0.82),
            sxf @ Matrix.Translation((0.0, 0.2, 2.38)) @ Matrix.Rotation(math.radians(-16.0), 4, "X"),
            mat_idx=MAT_STEEL, bevel_w=0.10, segs=1, uv_scale=0.055
        )
        add_beveled_box(
            bm, uv, (1.76, 0.20, 0.44),
            sxf @ Matrix.Translation((0.0, -0.56, 2.36)) @ Matrix.Rotation(math.radians(-16.0), 4, "X"),
            mat_idx=MAT_BEACON_AMBER, bevel_w=0.02, segs=1, uv_scale=0.16
        )

    # -----------------------------------------------------------------------
    # F. SCULPTED WIND-BLOWN EDGE SNOW DRIFTS ALONG OUTER PERIMETER CURBS
    #    Bold glacial snow banks hugging outer cliff edges & corners (central
    #    parade plaza & rear Citadel footprint remain flat & clean at Z=0.0!)
    # -----------------------------------------------------------------------
    snow_drift_runs = [
        (main_hull_ccw[1], main_hull_ccw[2], 1.8, 9.5, 1.55, 201),
        (main_hull_ccw[2], main_hull_ccw[3], 1.8, 8.2, 1.45, 202),
        (main_hull_ccw[3], main_hull_ccw[4], 1.8, 6.8, 1.35, 203),
        ((-47.0, -42.0), (-23.0, -42.0), 1.8, 5.8, 1.15, 204),
        ((15.0, -42.0), (35.0, -42.0), 1.8, 5.8, 1.15, 205),
        (main_hull_ccw[6], main_hull_ccw[7], 1.8, 7.2, 1.35, 211),
        (main_hull_ccw[7], main_hull_ccw[8], 1.8, 9.5, 1.55, 206),
        (main_hull_ccw[8], main_hull_ccw[9], 1.8, 9.0, 1.50, 207),
        (main_hull_ccw[9], main_hull_ccw[10], 1.8, 9.5, 1.55, 208),
        (main_hull_ccw[0], main_hull_ccw[1], 1.8, 7.5, 1.35, 209),
        (main_hull_ccw[10], main_hull_ccw[11], 1.8, 7.5, 1.35, 210),
    ]
    for p0, p1, ins, dw, mh, sd in snow_drift_runs:
        add_edge_snow_drift(bm, uv, p0, p1, inset_inward=ins, drift_width=dw, max_h=mh, seed=sd)

    # -----------------------------------------------------------------------
    # Finalize Mesh, Crisp Edge-Split Normals & Export glTF 2.0 GLB
    # -----------------------------------------------------------------------
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("SKRallyPlatformAAA")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("SKRallyPlatformAAA", mesh)
    for m in mats:
        obj.data.materials.append(m)
    bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)

    mod_es = obj.modifiers.new(name="EdgeSplit", type="EDGE_SPLIT")
    mod_es.use_edge_angle = True
    mod_es.split_angle = math.radians(38.0)
    mod_es.use_edge_sharp = False
    bpy.ops.object.modifier_apply(modifier="EdgeSplit")

    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    tris = sum(max(0, len(p.vertices) - 2) for p in obj.data.polygons)
    verts_co = np.array([v.co[:] for v in obj.data.vertices], dtype=np.float32)
    bmin = verts_co.min(axis=0).tolist()
    bmax = verts_co.max(axis=0).tolist()
    bsize = (verts_co.max(axis=0) - verts_co.min(axis=0)).tolist()

    # Exact glTF Y-up conversion: (x_gl, y_gl, z_gl) = (x_bl, z_bl, -y_bl)
    gmin = [bmin[0], bmin[2], -bmax[1]]
    gmax = [bmax[0], bmax[2], -bmin[1]]
    gsize = [gmax[0] - gmin[0], gmax[1] - gmin[1], gmax[2] - gmin[2]]

    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_jpeg_quality=85,
    )
    size_kb = os.path.getsize(OUT_GLB) / 1024.0
    stats = {
        "glb": OUT_GLB,
        "tris": int(tris),
        "verts": int(len(obj.data.vertices)),
        "materials": len(mats),
        "size_kb": round(size_kb, 1),
        "bbox_min_blender": [round(x, 3) for x in bmin],
        "bbox_max_blender": [round(x, 3) for x in bmax],
        "bbox_size_blender": [round(x, 3) for x in bsize],
        "bbox_min_gltf_yup": [round(x, 3) for x in gmin],
        "bbox_max_gltf_yup": [round(x, 3) for x in gmax],
        "bbox_size_gltf_yup": [round(x, 3) for x in gsize],
        "parade_deck_y_gltf": 0.0,
        "build_sec": round(time.time() - t0, 2),
    }
    os.makedirs(SCRATCH_DIR, exist_ok=True)
    with open(os.path.join(SCRATCH_DIR, "agent03_rally_platform_stats.json"), "w", encoding="ascii") as f:
        json.dump(stats, f, indent=2)
    print("SK_RALLY_PLATFORM_AAA_STATS=" + json.dumps(stats))
    return OUT_GLB, stats


# ===========================================================================
# 6. Blender 5.3 EEVEE Verification Studio (Re-Imports Exported GLB!)
# ===========================================================================

def render_eevee_verification(glb_path, scratch_dir):
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=glb_path)

    img_count = 0
    for img in bpy.data.images:
        if img.size[0] > 0 and img.size[1] > 0:
            img_count += 1
    print("REIMPORTED_GLB_IMAGES=%d" % img_count)

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 900
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"

    # Crisp cold arctic Starkiller Base winter atmosphere (matching 33823.webp)
    world = bpy.data.worlds.new("StarkillerArcticWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out_w = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    if hasattr(sky, "sun_disc"):
        sky.sun_disc = False
    sky.sun_elevation = math.radians(15.0)
    sky.sun_rotation = math.radians(138.0)
    if hasattr(sky, "air_density"):
        sky.air_density = 1.35
    if hasattr(sky, "dust_density"):
        sky.dust_density = 1.65
    bg.inputs["Strength"].default_value = 0.52
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out_w.inputs["Surface"])

    # Raking crisp cold winter key sunlight carving brutalist buttress shadows
    sun_d = bpy.data.lights.new("IlumWinterSun", type="SUN")
    sun_d.energy = 2.95
    sun_d.color = (0.94, 0.97, 1.00)
    sun = bpy.data.objects.new("IlumWinterSun", sun_d)
    sun.rotation_euler = (math.radians(62.0), math.radians(8.0), math.radians(-126.0))
    bpy.context.collection.objects.link(sun)

    # Glacial blue snow-chasm bounce fill from below/opposite side
    fill_d = bpy.data.lights.new("ChasmSnowBounce", type="SUN")
    fill_d.energy = 0.68
    fill_d.color = (0.56, 0.72, 0.95)
    fill = bpy.data.objects.new("ChasmSnowBounce", fill_d)
    fill.rotation_euler = (math.radians(112.0), 0.0, math.radians(46.0))
    bpy.context.collection.objects.link(fill)

    # Lower arctic snow-chasm reference floor at Z=-85.0m (NOT in GLB; verifies zero floating gap!)
    bpy.ops.mesh.primitive_plane_add(size=2600.0, location=(0.0, 0.0, -85.0))
    floor_obj = bpy.context.active_object
    floor_obj.name = "ArcticChasmFloor"
    f_mat = bpy.data.materials.new("ChasmFloorMat")
    f_mat.use_nodes = True
    f_bsdf = f_mat.node_tree.nodes.get("Principled BSDF")
    f_bsdf.inputs["Base Color"].default_value = (0.56, 0.64, 0.74, 1.0)
    f_bsdf.inputs["Roughness"].default_value = 0.90
    f_bsdf.inputs["Metallic"].default_value = 0.0
    floor_obj.data.materials.append(f_mat)

    cam_d = bpy.data.cameras.new("VerifyCam")
    cam_d.clip_start = 0.5
    cam_d.clip_end = 5000.0
    cam = bpy.data.objects.new("VerifyCam", cam_d)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam

    shots = [
        # 1. Dramatic 3/4 Full-Platform Hero Angle matching 33823.webp!
        (
            "agent03_rally_platform_hero.png",
            (-196.0, -242.0, 38.0),
            (0.0, -14.0, -24.0),
            34.0,
        ),
        # 2. Dramatic Close-Up on Twin Cantilevered Piers, Anchored Trusses, Catwalks, Grates & Beacons!
        (
            "agent03_rally_platform_closeup.png",
            (-118.0, -144.0, 11.0),
            (-22.0, -58.0, -18.0),
            42.0,
        ),
    ]

    os.makedirs(scratch_dir, exist_ok=True)
    for fname, cpos, ctgt, lens_mm in shots:
        cam_d.lens = lens_mm
        cam.location = Vector(cpos)
        direction = Vector(ctgt) - cam.location
        cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        out_png = os.path.join(scratch_dir, fname)
        scene.render.filepath = out_png
        bpy.ops.render.render(write_still=True)
        print("RENDERED_VERIFY=" + out_png)


def main():
    glb_path, _stats = build_sk_rally_platform()
    render_eevee_verification(glb_path, SCRATCH_DIR)
    print("BUILD_SK_RALLY_PLATFORM_AAA=DONE")


if __name__ == "__main__":
    main()
