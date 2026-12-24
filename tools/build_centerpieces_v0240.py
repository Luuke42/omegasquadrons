#!/usr/bin/env python3
"""
Build 5 Film-Reference AAA Centerpiece & Megastructure GLB Assets for Omega Squadrons v0.24.0:
  1. assets/env/cloud_city_aaa.glb              (Episode V Bespin Cloud City megastructure, ~34-42k tris)
  2. assets/env/tibanna_silo_aaa.glb            (Pressurized Tibanna Gas Sphere Tank & Cryo-Manifold, ~10-14k tris)
  3. assets/env/steadfast_nav_spire_aaa.glb     (Episode IX Sith Eternal Navigation Signal Spire, ~16-20k tris)
  4. assets/env/imperial_void_shield_gen_aaa.glb (Dark Empire World Devastator Void-Shield Dome Array, ~10-14k tris)
  5. assets/env/rakatan_solar_stabilizer_aaa.glb (KOTOR Ancient Rakatan Solar Collector Pylon, ~10-14k tris)

All 5 assets are exported as self-contained Y-up glTF 2.0 GLBs with packed 2K/1K procedural PBR
JPEG textures (Albedo, Normal, ORM, Emissive) and ZERO loose external texture files left in assets/env/.

Also re-imports all 5 exported GLBs into Blender 5.3 EEVEE and renders a 10-panel (2x5)
high-resolution studio verification contact sheet (Hero 3/4 + Close-Up Detail per asset).

Usage:
  blender --background --python tools/build_centerpieces_v0240.py -- [--out-root <repo>] [--studio-out <png>] [--skip-render]

Strictly 7-bit ASCII. Requires Blender 5.3+ (bundled numpy & PIL).
"""

import json
import math
import os
import random
import shutil
import struct
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Euler, Matrix, Vector
from PIL import Image, ImageDraw, ImageFont


DEFAULT_STUDIO_OUT = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0240_centerpieces_sheet.png"
)


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    studio_out = DEFAULT_STUDIO_OUT
    skip_render = False
    only_assets = None
    i = 0
    while i < len(argv):
        if argv[i] == "--out-root" and i + 1 < len(argv):
            repo_root = os.path.abspath(argv[i + 1])
            i += 2
        elif argv[i] == "--studio-out" and i + 1 < len(argv):
            studio_out = os.path.abspath(argv[i + 1])
            i += 2
        elif argv[i] == "--skip-render":
            skip_render = True
            i += 1
        elif argv[i] == "--only" and i + 1 < len(argv):
            only_assets = set(x.strip() for x in argv[i + 1].split(",") if x.strip())
            i += 2
        else:
            i += 1
    return repo_root, studio_out, skip_render, only_assets


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ===========================================================================
# 1. Vectorized 2K/1K Procedural PBR Texture Engine (NumPy + PIL)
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
        out += amp * _tileable_noise(size, p, seed + o * 29)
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
    nz = np.ones_like(height_map)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    rgb = np.stack([nx / ln * 0.5 + 0.5, ny / ln * 0.5 + 0.5, nz / ln * 0.5 + 0.5], axis=-1)
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def _save_jpg(arr_u8, path, quality=88):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(arr_u8, mode="RGB").save(path, format="JPEG", quality=quality, optimize=True)


def _make_vertical_streaks(size, freq_x=28, seed=901):
    s_small = max(64, size // 4)
    n = _fbm_tileable(s_small, freq_x, 4, seed=seed)
    v_blur = (
        np.roll(n, -2, axis=0)
        + np.roll(n, -1, axis=0)
        + n
        + np.roll(n, 1, axis=0)
        + np.roll(n, 2, axis=0)
    ) * 0.2
    col_mean = np.mean(v_blur, axis=0, keepdims=True)
    mix = 0.56 * col_mean + 0.44 * v_blur
    im = Image.fromarray(np.clip(mix * 255.0, 0, 255).astype(np.uint8), mode="L")
    return np.asarray(im.resize((size, size), Image.BILINEAR), dtype=np.float32) / 255.0


def _build_panel_grid(size, seed=2002, row_range=(90, 180), col_range=(100, 220), hatch_prob=0.18, rivets=True):
    S = size
    rng = np.random.default_rng(seed)
    seam = np.zeros((S, S), dtype=np.float32)
    bevel = np.zeros((S, S), dtype=np.float32)
    pvar = np.zeros((S, S), dtype=np.float32)
    pheight = np.zeros((S, S), dtype=np.float32)
    rivet = np.zeros((S, S), dtype=np.float32)
    drip_mask = np.zeros((S, S), dtype=np.float32)

    y_cuts = [0]
    cy = 0
    while cy < S - row_range[0]:
        cy += int(rng.integers(row_range[0], row_range[1]))
        if cy < S - 32:
            y_cuts.append(cy)
    y_cuts.append(S)

    sw = 3 if S >= 2048 else 2
    for iy in range(len(y_cuts) - 1):
        y0, y1 = y_cuts[iy], y_cuts[iy + 1]
        row_h = y1 - y0
        seam[y0 : min(S, y0 + sw), :] = 1.0
        if y0 + sw * 2 < S:
            bevel[y0 + sw : min(S, y0 + sw * 2), :] += 0.50
        if y0 - sw >= 0:
            bevel[y0 - sw : y0, :] -= 0.30

        drip_len = min(row_h, max(16, int(row_h * 0.40)))
        dy = np.linspace(0.0, 1.0, drip_len, dtype=np.float32)[:, None]
        drip_mask[y0 : y0 + drip_len, :] = np.maximum(
            drip_mask[y0 : y0 + drip_len, :], np.exp(-dy * 4.2)
        )

        brng = np.random.default_rng(seed + 1700 + iy * 37)
        x_cuts = [0]
        cx = 0
        while cx < S - col_range[0]:
            cx += int(brng.integers(col_range[0], col_range[1]))
            if cx < S - 36:
                x_cuts.append(cx)
        x_cuts.append(S)

        for ix in range(len(x_cuts) - 1):
            x0, x1 = x_cuts[ix], x_cuts[ix + 1]
            pw = x1 - x0
            v = float(brng.uniform(-0.08, 0.08))
            pvar[y0:y1, x0:x1] = v
            pheight[y0:y1, x0:x1] += v * 1.8
            seam[y0:y1, x0 : min(S, x0 + sw)] = np.maximum(seam[y0:y1, x0 : min(S, x0 + sw)], 0.92)
            if x0 + sw * 2 < S:
                bevel[y0:y1, x0 + sw : min(S, x0 + sw * 2)] += 0.38
            if rivets and row_h >= 50 and pw >= 56:
                step_y = max(20, row_h // 4)
                step_x = max(24, pw // 4)
                r_sz = 3 if S >= 2048 else 2
                pad = 10 if S >= 2048 else 6
                for ry in range(y0 + pad, y1 - pad, step_y):
                    rivet[ry : ry + r_sz, x0 + pad : x0 + pad + r_sz] = 1.0
                    rivet[ry : ry + r_sz, x1 - pad - r_sz : x1 - pad] = 1.0
                for rx in range(x0 + pad * 2, x1 - pad * 2, step_x):
                    rivet[y0 + pad : y0 + pad + r_sz, rx : rx + r_sz] = 1.0
                    rivet[y1 - pad - r_sz : y1 - pad, rx : rx + r_sz] = 1.0
            if brng.random() < hatch_prob and row_h >= 76 and pw >= 84:
                hy0 = y0 + int(row_h * 0.24)
                hy1 = y1 - int(row_h * 0.24)
                hx0 = x0 + int(pw * 0.22)
                hx1 = x1 - int(pw * 0.22)
                pheight[hy0:hy1, hx0:hx1] -= 0.26
                seam[hy0 : hy0 + sw, hx0:hx1] = 1.0
                seam[hy1 - sw : hy1, hx0:hx1] = 1.0
                seam[hy0:hy1, hx0 : hx0 + sw] = 1.0
                seam[hy0:hy1, hx1 - sw : hx1] = 1.0
    return seam, bevel, pvar, pheight, rivet, drip_mask


# ---------------------------------------------------------------------------
# Texture Set 1: Bespin Cloud City (Ivory/Pearl Art-Deco, Gunmetal, Windows, Pad, Beacons)
# ---------------------------------------------------------------------------

def generate_cloud_city_textures(tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}

    # 1A. 2K Bespin Ivory/Pearl Art-Deco Architectural Panels
    S = 2048
    seam, bevel, pvar, pheight, rivet, drip = _build_panel_grid(
        S, seed=4101, row_range=(96, 172), col_range=(120, 240), hatch_prob=0.14, rivets=False
    )
    fbm_m = _fbm_tileable(S, 8, 5, seed=4111)
    fbm_f = _fbm_tileable(S, 48, 3, seed=4123)
    streaks = _make_vertical_streaks(S, freq_x=32, seed=4139)

    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    flute_bands = 0.5 + 0.5 * np.sin(xx * math.pi * 2.0 * 32.0) * 0.25
    arch_trim = (np.abs(np.sin(yy * math.pi * 16.0)) > 0.96).astype(np.float32)

    base = np.array([0.87, 0.83, 0.76], dtype=np.float32)
    cream_tint = np.array([0.93, 0.87, 0.78], dtype=np.float32)
    dust_tint = np.array([0.66, 0.58, 0.50], dtype=np.float32)

    alb = base[None, None, :] * (1.0 - fbm_m[..., None] * 0.35) + cream_tint[None, None, :] * (fbm_m[..., None] * 0.35)
    alb += pvar[..., None] * 0.42
    alb += bevel[..., None] * 0.055
    alb *= (1.0 - seam[..., None] * 0.28)
    weather = np.clip(drip * streaks * 0.34 + (1.0 - fbm_f) * 0.06, 0.0, 0.36)
    alb = alb * (1.0 - weather[..., None]) + dust_tint[None, None, :] * weather[..., None]
    alb *= (1.0 - arch_trim[..., None] * 0.09)
    alb *= (0.95 + 0.10 * fbm_f[..., None])

    h = 0.55 + pheight * 0.20 + bevel * 0.24 - seam * 0.48 + flute_bands * 0.08 - arch_trim * 0.22 + (fbm_f - 0.5) * 0.06
    nrm = _height_to_normal(h, strength=3.1)
    ao = np.clip(0.95 - seam * 0.42 - arch_trim * 0.14 - weather * 0.18 + bevel * 0.05, 0.38, 1.0)
    rgh = np.clip(0.38 + (fbm_m - 0.5) * 0.16 + weather * 0.28 + seam * 0.22 - bevel * 0.08, 0.24, 0.82)
    met = np.clip(0.14 + arch_trim * 0.26 - weather * 0.08 + pvar * 0.2, 0.05, 0.45)
    orm = np.stack([ao, rgh, met], axis=-1)

    paths["ivory_alb"] = os.path.join(tex_dir, "cc_ivory_alb.jpg")
    paths["ivory_nrm"] = os.path.join(tex_dir, "cc_ivory_nrm.jpg")
    paths["ivory_orm"] = os.path.join(tex_dir, "cc_ivory_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 12, 248).astype(np.uint8), paths["ivory_alb"], 88)
    _save_jpg(nrm, paths["ivory_nrm"], 88)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), paths["ivory_orm"], 86)

    # 1B. 1K Bespin Under-Hull Warm Gunmetal & Bronze-Steel Industrial Plating
    S1 = 1024
    seam1, bevel1, pvar1, pheight1, rivet1, drip1 = _build_panel_grid(
        S1, seed=4201, row_range=(48, 96), col_range=(56, 120), hatch_prob=0.24, rivets=True
    )
    fbm1 = _fbm_tileable(S1, 10, 4, seed=4217)
    fbm1f = _fbm_tileable(S1, 40, 3, seed=4231)
    str1 = _make_vertical_streaks(S1, freq_x=28, seed=4243)

    c_gun = np.array([0.24, 0.24, 0.27], dtype=np.float32)
    c_brz = np.array([0.38, 0.34, 0.30], dtype=np.float32)
    galb = c_gun[None, None, :] * (1.0 - fbm1[..., None] * 0.48) + c_brz[None, None, :] * (fbm1[..., None] * 0.48)
    galb += pvar1[..., None] * 0.32 + bevel1[..., None] * 0.08 + rivet1[..., None] * 0.06
    galb *= (1.0 - seam1[..., None] * 0.44)
    galb *= (0.90 + 0.16 * (fbm1f[..., None] - 0.5) - drip1[..., None] * str1[..., None] * 0.22)

    gh = 0.52 + pheight1 * 0.22 + bevel1 * 0.28 + rivet1 * 0.32 - seam1 * 0.56 + (fbm1f - 0.5) * 0.10
    gnrm = _height_to_normal(gh, strength=3.6)
    gao = np.clip(0.92 - seam1 * 0.48 - drip1 * 0.16 + bevel1 * 0.06, 0.30, 1.0)
    grgh = np.clip(0.42 + (fbm1 - 0.5) * 0.18 + drip1 * str1 * 0.24 - bevel1 * 0.10, 0.22, 0.84)
    gmet = np.clip(0.72 + pvar1 * 0.35 - drip1 * 0.22 + rivet1 * 0.12, 0.42, 0.90)
    gorm = np.stack([gao, grgh, gmet], axis=-1)

    paths["gun_alb"] = os.path.join(tex_dir, "cc_gunmetal_alb.jpg")
    paths["gun_nrm"] = os.path.join(tex_dir, "cc_gunmetal_nrm.jpg")
    paths["gun_orm"] = os.path.join(tex_dir, "cc_gunmetal_orm.jpg")
    _save_jpg(np.clip(galb * 255.0, 8, 236).astype(np.uint8), paths["gun_alb"], 88)
    _save_jpg(gnrm, paths["gun_nrm"], 88)
    _save_jpg(np.clip(gorm * 255.0, 0, 255).astype(np.uint8), paths["gun_orm"], 86)

    # 1C. 1K Bespin Warm Golden-Amber Recessed Window Ribbons & Skylights
    SW = 1024
    yyw, xxw = np.mgrid[0:SW, 0:SW].astype(np.float32) / float(SW)
    # 8 horizontal window gallery strips per tile, 32 mullions around
    row_cell = (yyw * 8.0) % 1.0
    col_cell = (xxw * 32.0) % 1.0
    row_id = np.floor(yyw * 8.0).astype(np.int64)
    col_id = np.floor(xxw * 32.0).astype(np.int64)
    cell_rnd = _hash2(col_id, row_id, seed=4307)
    cell_warm = _hash2(col_id + 13, row_id + 7, seed=4319)

    in_pane = ((row_cell > 0.18) & (row_cell < 0.82) & (col_cell > 0.12) & (col_cell < 0.88)).astype(np.float32)
    lit_mask = (cell_rnd > 0.20).astype(np.float32) * in_pane
    dim_mask = (cell_rnd <= 0.20).astype(np.float32) * in_pane
    v_grad = np.clip(1.0 - np.abs(row_cell - 0.50) * 2.2, 0.25, 1.0)
    brightness = (0.52 + 0.48 * cell_rnd) * v_grad

    c_frame = np.array([0.16, 0.15, 0.14], dtype=np.float32)
    c_glass = np.array([0.08, 0.10, 0.14], dtype=np.float32)
    c_gold_a = np.array([1.00, 0.72, 0.30], dtype=np.float32)
    c_gold_b = np.array([1.00, 0.86, 0.56], dtype=np.float32)
    c_lit = c_gold_a[None, None, :] * (1.0 - cell_warm[..., None]) + c_gold_b[None, None, :] * cell_warm[..., None]

    walb = c_frame[None, None, :] * (1.0 - in_pane[..., None]) + c_glass[None, None, :] * dim_mask[..., None] + c_lit * (lit_mask[..., None] * brightness[..., None] * 0.85)
    wemi = c_lit * (lit_mask[..., None] * brightness[..., None]) + np.array([0.22, 0.16, 0.08], dtype=np.float32) * dim_mask[..., None] * 0.25
    wh = 0.65 * (1.0 - in_pane) + 0.25 * in_pane
    wnrm = _height_to_normal(wh, strength=3.4)
    wao = np.clip(0.92 - in_pane * 0.22, 0.5, 1.0)
    wrgh = np.clip(0.55 * (1.0 - in_pane) + 0.14 * in_pane, 0.10, 0.75)
    wmet = np.clip(0.55 * (1.0 - in_pane) + 0.10 * in_pane, 0.05, 0.70)
    worm = np.stack([wao, wrgh, wmet], axis=-1)

    paths["win_alb"] = os.path.join(tex_dir, "cc_windows_alb.jpg")
    paths["win_nrm"] = os.path.join(tex_dir, "cc_windows_nrm.jpg")
    paths["win_orm"] = os.path.join(tex_dir, "cc_windows_orm.jpg")
    paths["win_emi"] = os.path.join(tex_dir, "cc_windows_emi.jpg")
    _save_jpg(np.clip(walb * 255.0, 4, 252).astype(np.uint8), paths["win_alb"], 88)
    _save_jpg(wnrm, paths["win_nrm"], 88)
    _save_jpg(np.clip(worm * 255.0, 0, 255).astype(np.uint8), paths["win_orm"], 86)
    _save_jpg(np.clip(wemi * 255.0, 0, 255).astype(np.uint8), paths["win_emi"], 88)

    # 1D. 1K Bespin Circular Landing Platform 327 Deck Texture (Polar UV [0..1]x[0..1], center (0.5,0.5))
    SP = 1024
    yyp, xxp = np.mgrid[0:SP, 0:SP].astype(np.float32) / float(SP)
    dx = (xxp - 0.5) * 2.0
    dy = (yyp - 0.5) * 2.0
    rad = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    fbm_p = _fbm_tileable(SP, 12, 4, seed=4401)
    fbm_pf = _fbm_tileable(SP, 48, 3, seed=4419)

    # Concentric deck expansion joints & radial concrete seams
    ring_seam = (
        (np.abs(rad - 0.24) < 0.008)
        | (np.abs(rad - 0.48) < 0.008)
        | (np.abs(rad - 0.72) < 0.008)
        | (np.abs(rad - 0.90) < 0.010)
    ).astype(np.float32)
    rad_seam = ((np.abs(np.sin(ang * 12.0)) < 0.025) & (rad > 0.24)).astype(np.float32)
    pseam = np.maximum(ring_seam, rad_seam)

    # Iconic Bespin landing pad markings: bold ochre-gold & charcoal concentric target rings + approach lanes
    ochre_ring = (
        ((np.abs(rad - 0.62) < 0.026) & (np.abs(np.sin(ang * 4.0)) > 0.14))
        | (np.abs(rad - 0.32) < 0.018)
    ).astype(np.float32)
    dark_ring = ((np.abs(rad - 0.78) < 0.045) | (rad < 0.14)).astype(np.float32)
    guide_lane = (
        (np.abs(dx) < 0.028) & (rad > 0.34) & (rad < 0.88)
        | (np.abs(dy) < 0.028) & (rad > 0.34) & (rad < 0.88)
    ).astype(np.float32)
    # Perimeter landing guide lights around r = 0.86 (24 dashed amber/gold emitter ticks)
    perim_light = (
        (np.abs(rad - 0.86) < 0.016) & (np.cos(ang * 24.0) > 0.48)
    ).astype(np.float32)
    inner_light = (
        (np.abs(rad - 0.20) < 0.010) & (np.cos(ang * 12.0) > 0.55)
    ).astype(np.float32)
    scorch = np.exp(-((rad / 0.38) ** 2)) * (0.22 + 0.16 * fbm_p)

    c_deck = np.array([0.74, 0.71, 0.66], dtype=np.float32)
    c_dark = np.array([0.34, 0.34, 0.36], dtype=np.float32)
    c_ochre = np.array([0.86, 0.58, 0.24], dtype=np.float32)
    c_lane = np.array([0.92, 0.88, 0.78], dtype=np.float32)
    c_plight = np.array([1.00, 0.74, 0.28], dtype=np.float32)

    palb = c_deck[None, None, :] * (0.90 + 0.20 * fbm_p[..., None])
    palb = palb * (1.0 - dark_ring[..., None] * 0.72) + c_dark * (dark_ring[..., None] * 0.72)
    palb = palb * (1.0 - ochre_ring[..., None] * 0.85) + c_ochre * (ochre_ring[..., None] * 0.85)
    palb = palb * (1.0 - guide_lane[..., None] * 0.65) + c_lane * (guide_lane[..., None] * 0.65)
    palb *= (1.0 - scorch[..., None] * 0.45)
    palb *= (1.0 - pseam[..., None] * 0.42)
    pl_all = np.maximum(perim_light, inner_light)
    palb = palb * (1.0 - pl_all[..., None]) + c_plight * pl_all[..., None]
    pemi = c_plight[None, None, :] * pl_all[..., None]

    ph = 0.55 - pseam * 0.42 + (fbm_pf - 0.5) * 0.12 - pl_all * 0.15
    pnrm = _height_to_normal(ph, strength=3.0)
    pao = np.clip(0.94 - pseam * 0.42 - scorch * 0.18, 0.35, 1.0)
    prgh = np.clip(0.56 + (fbm_p - 0.5) * 0.18 + scorch * 0.20 - pl_all * 0.40, 0.16, 0.88)
    pmet = np.clip(0.18 + dark_ring * 0.22 - scorch * 0.10, 0.06, 0.50)
    porm = np.stack([pao, prgh, pmet], axis=-1)

    paths["pad_alb"] = os.path.join(tex_dir, "cc_pad_alb.jpg")
    paths["pad_nrm"] = os.path.join(tex_dir, "cc_pad_nrm.jpg")
    paths["pad_orm"] = os.path.join(tex_dir, "cc_pad_orm.jpg")
    paths["pad_emi"] = os.path.join(tex_dir, "cc_pad_emi.jpg")
    _save_jpg(np.clip(palb * 255.0, 8, 250).astype(np.uint8), paths["pad_alb"], 88)
    _save_jpg(pnrm, paths["pad_nrm"], 88)
    _save_jpg(np.clip(porm * 255.0, 0, 255).astype(np.uint8), paths["pad_orm"], 86)
    _save_jpg(np.clip(pemi * 255.0, 0, 255).astype(np.uint8), paths["pad_emi"], 88)

    # 1E. 512 Dual-Zone Accent Beacon / Repulsor Glow Texture
    # Left half (u < 0.5): Warm Golden-Amber Bespin beacons; Right half (u >= 0.5): Pale Cyan Repulsor Vent Glow
    SB = 512
    yyb, xxb = np.mgrid[0:SB, 0:SB].astype(np.float32) / float(SB)
    is_cyan = (xxb >= 0.5).astype(np.float32)
    rib = 0.72 + 0.28 * np.sin(yyb * math.pi * 24.0)
    c_amb = np.array([1.00, 0.76, 0.34], dtype=np.float32)
    c_cyn = np.array([0.46, 0.88, 1.00], dtype=np.float32)
    balb = (c_amb[None, None, :] * (1.0 - is_cyan[..., None]) + c_cyn[None, None, :] * is_cyan[..., None]) * rib[..., None]
    bemi = balb.copy()
    bnrm = _height_to_normal(rib * 0.5 + 0.25, strength=2.2)
    borm = np.stack([np.full((SB, SB), 0.95, np.float32), np.full((SB, SB), 0.22, np.float32), np.full((SB, SB), 0.15, np.float32)], axis=-1)

    paths["bcn_alb"] = os.path.join(tex_dir, "cc_beacon_alb.jpg")
    paths["bcn_nrm"] = os.path.join(tex_dir, "cc_beacon_nrm.jpg")
    paths["bcn_orm"] = os.path.join(tex_dir, "cc_beacon_orm.jpg")
    paths["bcn_emi"] = os.path.join(tex_dir, "cc_beacon_emi.jpg")
    _save_jpg(np.clip(balb * 255.0, 0, 255).astype(np.uint8), paths["bcn_alb"], 88)
    _save_jpg(bnrm, paths["bcn_nrm"], 86)
    _save_jpg(np.clip(borm * 255.0, 0, 255).astype(np.uint8), paths["bcn_orm"], 86)
    _save_jpg(np.clip(bemi * 255.0, 0, 255).astype(np.uint8), paths["bcn_emi"], 88)

    return paths


# ---------------------------------------------------------------------------
# Texture Set 2: Tibanna Gas Silo (2K Pressure Hull, 1K Dark Steel, 1K Cyan Plasma Gauge)
# ---------------------------------------------------------------------------

def generate_tibanna_silo_textures(tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}

    # 2A. 2K Pressurized Bespin Industrial Tank Plating (warm cream-steel + Bespin ochre band + rivets)
    S = 2048
    seam, bevel, pvar, pheight, rivet, drip = _build_panel_grid(
        S, seed=5101, row_range=(110, 190), col_range=(110, 220), hatch_prob=0.18, rivets=True
    )
    fbm_m = _fbm_tileable(S, 10, 5, seed=5119)
    fbm_f = _fbm_tileable(S, 48, 3, seed=5137)
    streaks = _make_vertical_streaks(S, freq_x=36, seed=5153)
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)

    # Industrial ochre-orange pressure identification band around middle latitude of sphere (v ~ 0.44..0.56)
    band_main = ((yy > 0.43) & (yy < 0.57)).astype(np.float32)
    band_edge = ((np.abs(yy - 0.43) < 0.012) | (np.abs(yy - 0.57) < 0.012)).astype(np.float32)
    chevron = (((((xx * 18.0 + yy * 18.0) % 1.0) > 0.5)).astype(np.float32)) * band_edge

    c_hull_a = np.array([0.78, 0.75, 0.69], dtype=np.float32)
    c_hull_b = np.array([0.66, 0.64, 0.60], dtype=np.float32)
    c_ochre = np.array([0.82, 0.44, 0.16], dtype=np.float32)
    c_grime = np.array([0.36, 0.31, 0.27], dtype=np.float32)

    alb = c_hull_a[None, None, :] * (1.0 - fbm_m[..., None] * 0.45) + c_hull_b[None, None, :] * (fbm_m[..., None] * 0.45)
    alb = alb * (1.0 - band_main[..., None] * 0.78) + c_ochre * (band_main[..., None] * 0.78)
    alb = alb * (1.0 - chevron[..., None] * 0.65) + np.array([0.16, 0.15, 0.14], dtype=np.float32) * (chevron[..., None] * 0.65)
    alb += pvar[..., None] * 0.36 + bevel[..., None] * 0.07 + rivet[..., None] * 0.06
    alb *= (1.0 - seam[..., None] * 0.38)
    wear = np.clip(drip * streaks * 0.42 + (1.0 - fbm_m) * 0.08, 0.0, 0.44)
    alb = alb * (1.0 - wear[..., None]) + c_grime * wear[..., None]
    alb *= (0.94 + 0.12 * fbm_f[..., None])

    h = 0.54 + pheight * 0.22 + bevel * 0.26 + rivet * 0.34 - seam * 0.54 + (fbm_f - 0.5) * 0.08
    nrm = _height_to_normal(h, strength=3.5)
    ao = np.clip(0.94 - seam * 0.46 - wear * 0.20 + bevel * 0.05, 0.32, 1.0)
    rgh = np.clip(0.40 + (fbm_m - 0.5) * 0.18 + wear * 0.26 + band_main * 0.06 - rivet * 0.10, 0.22, 0.84)
    met = np.clip(0.32 + pvar * 0.30 - band_main * 0.16 + rivet * 0.35 - wear * 0.14, 0.10, 0.78)
    orm = np.stack([ao, rgh, met], axis=-1)

    paths["hull_alb"] = os.path.join(tex_dir, "tib_hull_alb.jpg")
    paths["hull_nrm"] = os.path.join(tex_dir, "tib_hull_nrm.jpg")
    paths["hull_orm"] = os.path.join(tex_dir, "tib_hull_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 8, 246).astype(np.uint8), paths["hull_alb"], 88)
    _save_jpg(nrm, paths["hull_nrm"], 88)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), paths["hull_orm"], 86)

    # 2B. 1K Heavy Dark Industrial Steel (Ribs, Pipes, Radiators, Catwalk)
    S1 = 1024
    seam1, bevel1, pvar1, pheight1, rivet1, drip1 = _build_panel_grid(
        S1, seed=5203, row_range=(48, 96), col_range=(54, 110), hatch_prob=0.22, rivets=True
    )
    fbm1 = _fbm_tileable(S1, 12, 4, seed=5221)
    fbm1f = _fbm_tileable(S1, 44, 3, seed=5237)
    str1 = _make_vertical_streaks(S1, freq_x=30, seed=5249)

    c_st1 = np.array([0.21, 0.23, 0.26], dtype=np.float32)
    c_st2 = np.array([0.32, 0.34, 0.37], dtype=np.float32)
    salb = c_st1[None, None, :] * (1.0 - fbm1[..., None] * 0.45) + c_st2[None, None, :] * (fbm1[..., None] * 0.45)
    salb += pvar1[..., None] * 0.30 + bevel1[..., None] * 0.08 + rivet1[..., None] * 0.07
    salb *= (1.0 - seam1[..., None] * 0.44 - drip1[..., None] * str1[..., None] * 0.18)

    sh = 0.52 + pheight1 * 0.22 + bevel1 * 0.28 + rivet1 * 0.34 - seam1 * 0.55 + (fbm1f - 0.5) * 0.10
    snrm = _height_to_normal(sh, strength=3.6)
    sao = np.clip(0.92 - seam1 * 0.48 - drip1 * 0.16, 0.28, 1.0)
    srgh = np.clip(0.38 + (fbm1 - 0.5) * 0.18 + drip1 * str1 * 0.22 - bevel1 * 0.09, 0.20, 0.80)
    smet = np.clip(0.76 + pvar1 * 0.25 - drip1 * 0.18 + rivet1 * 0.10, 0.48, 0.92)
    sorm = np.stack([sao, srgh, smet], axis=-1)

    paths["steel_alb"] = os.path.join(tex_dir, "tib_steel_alb.jpg")
    paths["steel_nrm"] = os.path.join(tex_dir, "tib_steel_nrm.jpg")
    paths["steel_orm"] = os.path.join(tex_dir, "tib_steel_orm.jpg")
    _save_jpg(np.clip(salb * 255.0, 8, 232).astype(np.uint8), paths["steel_alb"], 88)
    _save_jpg(snrm, paths["steel_nrm"], 88)
    _save_jpg(np.clip(sorm * 255.0, 0, 255).astype(np.uint8), paths["steel_orm"], 86)

    # 2C. 1K Cyan-Teal Tibanna Plasma Level-Gauge & Caution Beacon Map
    # Left 75% (u < 0.75): Cyan-teal pressurized Tibanna plasma sight-glass with calibration rungs
    # Right 25% (u >= 0.75): Warm amber safety beacon strip
    SG = 1024
    yyg, xxg = np.mgrid[0:SG, 0:SG].astype(np.float32) / float(SG)
    is_amber = (xxg >= 0.75).astype(np.float32)
    fbm_g = _fbm_tileable(SG, 14, 4, seed=5303)
    rung = ((np.abs(np.sin(yyg * math.pi * 16.0)) > 0.92)).astype(np.float32)
    side_bezel = ((xxg < 0.08) | ((xxg > 0.67) & (xxg < 0.75))).astype(np.float32)
    # Plasma fill intensity with bright hot core
    u_local = np.clip((xxg - 0.08) / 0.59, 0.0, 1.0)
    core_prof = np.exp(-(((u_local - 0.5) * 2.2) ** 2))
    plasma_wave = 0.76 + 0.24 * fbm_g
    c_cyn_lo = np.array([0.04, 0.68, 0.84], dtype=np.float32)
    c_cyn_hi = np.array([0.52, 0.98, 1.00], dtype=np.float32)
    c_plasma = (c_cyn_lo[None, None, :] * (1.0 - core_prof[..., None]) + c_cyn_hi * core_prof[..., None]) * plasma_wave[..., None]
    c_amb = np.array([1.00, 0.66, 0.18], dtype=np.float32) * (0.80 + 0.20 * np.sin(yyg * math.pi * 12.0))[..., None]
    c_bzl = np.array([0.14, 0.16, 0.18], dtype=np.float32)

    bar_mask = (1.0 - np.maximum(rung, side_bezel)) * (1.0 - is_amber)
    galb = c_bzl[None, None, :] * (1.0 - bar_mask[..., None] - is_amber[..., None]) + c_plasma * bar_mask[..., None] + c_amb * is_amber[..., None]
    gemi = c_plasma * bar_mask[..., None] + c_amb * is_amber[..., None]

    gh = 0.68 * np.maximum(rung, side_bezel) + 0.24 * (1.0 - np.maximum(rung, side_bezel))
    gnrm = _height_to_normal(gh, strength=3.2)
    gao = np.clip(0.95 - rung * 0.25, 0.5, 1.0)
    grgh = np.clip(0.14 * bar_mask + 0.45 * (1.0 - bar_mask), 0.10, 0.65)
    gmet = np.clip(0.12 * bar_mask + 0.65 * (1.0 - bar_mask), 0.08, 0.78)
    gorm = np.stack([gao, grgh, gmet], axis=-1)

    paths["gauge_alb"] = os.path.join(tex_dir, "tib_gauge_alb.jpg")
    paths["gauge_nrm"] = os.path.join(tex_dir, "tib_gauge_nrm.jpg")
    paths["gauge_orm"] = os.path.join(tex_dir, "tib_gauge_orm.jpg")
    paths["gauge_emi"] = os.path.join(tex_dir, "tib_gauge_emi.jpg")
    _save_jpg(np.clip(galb * 255.0, 0, 255).astype(np.uint8), paths["gauge_alb"], 88)
    _save_jpg(gnrm, paths["gauge_nrm"], 88)
    _save_jpg(np.clip(gorm * 255.0, 0, 255).astype(np.uint8), paths["gauge_orm"], 86)
    _save_jpg(np.clip(gemi * 255.0, 0, 255).astype(np.uint8), paths["gauge_emi"], 88)

    return paths


# ---------------------------------------------------------------------------
# Texture Set 3: Steadfast Navigation Signal Spire (Obsidian-Gunmetal, Truss, Electric-Cyan)
# ---------------------------------------------------------------------------

def generate_steadfast_textures(tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}

    # 3A. 2K Brutalist Obsidian-Gunmetal First Order / Sith Eternal Armor Plating
    S = 2048
    seam, bevel, pvar, pheight, rivet, drip = _build_panel_grid(
        S, seed=6101, row_range=(84, 168), col_range=(96, 210), hatch_prob=0.22, rivets=True
    )
    fbm_m = _fbm_tileable(S, 8, 5, seed=6117)
    fbm_f = _fbm_tileable(S, 48, 3, seed=6133)
    streaks = _make_vertical_streaks(S, freq_x=38, seed=6149)

    c_obs1 = np.array([0.145, 0.165, 0.205], dtype=np.float32)
    c_obs2 = np.array([0.235, 0.260, 0.310], dtype=np.float32)
    c_wet = np.array([0.095, 0.115, 0.150], dtype=np.float32)

    alb = c_obs1[None, None, :] * (1.0 - fbm_m[..., None] * 0.52) + c_obs2 * (fbm_m[..., None] * 0.52)
    alb += pvar[..., None] * 0.34 + bevel[..., None] * 0.085 + rivet[..., None] * 0.055
    alb *= (1.0 - seam[..., None] * 0.48)
    rain = np.clip(drip * streaks * 0.45, 0.0, 0.45)
    alb = alb * (1.0 - rain[..., None]) + c_wet * rain[..., None]
    alb *= (0.93 + 0.14 * fbm_f[..., None])

    h = 0.52 + pheight * 0.24 + bevel * 0.30 + rivet * 0.28 - seam * 0.58 + (fbm_f - 0.5) * 0.07
    nrm = _height_to_normal(h, strength=3.8)
    ao = np.clip(0.92 - seam * 0.50 - rain * 0.16 + bevel * 0.07, 0.28, 1.0)
    # Wet Exegol storm specular sheen on angled obsidian panels!
    rgh = np.clip(0.36 + (fbm_m - 0.5) * 0.16 - rain * 0.14 - bevel * 0.10 + seam * 0.24, 0.18, 0.78)
    met = np.clip(0.58 + pvar * 0.32 + bevel * 0.12 - seam * 0.20, 0.34, 0.84)
    orm = np.stack([ao, rgh, met], axis=-1)

    paths["armor_alb"] = os.path.join(tex_dir, "sf_armor_alb.jpg")
    paths["armor_nrm"] = os.path.join(tex_dir, "sf_armor_nrm.jpg")
    paths["armor_orm"] = os.path.join(tex_dir, "sf_armor_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 8, 224).astype(np.uint8), paths["armor_alb"], 88)
    _save_jpg(nrm, paths["armor_nrm"], 88)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), paths["armor_orm"], 86)

    # 3B. 1K Titanium-Steel Structural Trusses & Sensor Dish Alloy
    S1 = 1024
    seam1, bevel1, pvar1, pheight1, rivet1, drip1 = _build_panel_grid(
        S1, seed=6203, row_range=(42, 84), col_range=(48, 96), hatch_prob=0.16, rivets=True
    )
    fbm1 = _fbm_tileable(S1, 14, 4, seed=6219)
    yy1, xx1 = np.mgrid[0:S1, 0:S1].astype(np.float32) / float(S1)
    radial_ribs = 0.5 + 0.5 * np.sin(xx1 * math.pi * 2.0 * 24.0)

    c_t1 = np.array([0.24, 0.27, 0.32], dtype=np.float32)
    c_t2 = np.array([0.38, 0.42, 0.48], dtype=np.float32)
    talb = c_t1[None, None, :] * (1.0 - fbm1[..., None] * 0.50) + c_t2 * (fbm1[..., None] * 0.50)
    talb += pvar1[..., None] * 0.28 + bevel1[..., None] * 0.08 + radial_ribs[..., None] * 0.04
    talb *= (1.0 - seam1[..., None] * 0.42)

    th = 0.52 + pheight1 * 0.22 + bevel1 * 0.28 + radial_ribs * 0.12 - seam1 * 0.52
    tnrm = _height_to_normal(th, strength=3.5)
    tao = np.clip(0.92 - seam1 * 0.46, 0.32, 1.0)
    trgh = np.clip(0.32 + (fbm1 - 0.5) * 0.14 - bevel1 * 0.08, 0.18, 0.68)
    tmet = np.clip(0.78 + pvar1 * 0.20, 0.56, 0.94)
    torm = np.stack([tao, trgh, tmet], axis=-1)

    paths["truss_alb"] = os.path.join(tex_dir, "sf_truss_alb.jpg")
    paths["truss_nrm"] = os.path.join(tex_dir, "sf_truss_nrm.jpg")
    paths["truss_orm"] = os.path.join(tex_dir, "sf_truss_orm.jpg")
    _save_jpg(np.clip(talb * 255.0, 10, 236).astype(np.uint8), paths["truss_alb"], 88)
    _save_jpg(tnrm, paths["truss_nrm"], 88)
    _save_jpg(np.clip(torm * 255.0, 0, 255).astype(np.uint8), paths["truss_orm"], 86)

    # 3C. 1K Electric-Cyan Navigation Signal Emitter Slits & Control Gallery
    SE = 1024
    yye, xxe = np.mgrid[0:SE, 0:SE].astype(np.float32) / float(SE)
    # Crisp segmented electric-cyan phased-array navigation slits
    slit_x = ((xxe * 12.0) % 1.0)
    slit_y = ((yye * 16.0) % 1.0)
    in_slit = ((slit_x > 0.14) & (slit_x < 0.86) & (slit_y > 0.20) & (slit_y < 0.80)).astype(np.float32)
    core_c = np.exp(-(((slit_x - 0.5) * 2.4) ** 2)) * np.exp(-(((slit_y - 0.5) * 2.2) ** 2))
    c_dark = np.array([0.08, 0.10, 0.14], dtype=np.float32)
    c_cyan = np.array([0.14, 0.78, 1.00], dtype=np.float32)
    c_hot = np.array([0.74, 0.97, 1.00], dtype=np.float32)
    glow_rgb = c_cyan[None, None, :] * (1.0 - core_c[..., None] * 0.7) + c_hot * (core_c[..., None] * 0.7)

    ealb = c_dark[None, None, :] * (1.0 - in_slit[..., None]) + glow_rgb * in_slit[..., None]
    eemi = glow_rgb * in_slit[..., None] * (0.65 + 0.35 * core_c[..., None])
    eh = 0.72 * (1.0 - in_slit) + 0.22 * in_slit
    enrm = _height_to_normal(eh, strength=3.4)
    eao = np.clip(0.94 - in_slit * 0.20, 0.5, 1.0)
    ergh = np.clip(0.42 * (1.0 - in_slit) + 0.12 * in_slit, 0.10, 0.65)
    emet = np.clip(0.68 * (1.0 - in_slit) + 0.10 * in_slit, 0.08, 0.82)
    eorm = np.stack([eao, ergh, emet], axis=-1)

    paths["emi_alb"] = os.path.join(tex_dir, "sf_emit_alb.jpg")
    paths["emi_nrm"] = os.path.join(tex_dir, "sf_emit_nrm.jpg")
    paths["emi_orm"] = os.path.join(tex_dir, "sf_emit_orm.jpg")
    paths["emi_emi"] = os.path.join(tex_dir, "sf_emit_emi.jpg")
    _save_jpg(np.clip(ealb * 255.0, 0, 255).astype(np.uint8), paths["emi_alb"], 88)
    _save_jpg(enrm, paths["emi_nrm"], 88)
    _save_jpg(np.clip(eorm * 255.0, 0, 255).astype(np.uint8), paths["emi_orm"], 86)
    _save_jpg(np.clip(eemi * 255.0, 0, 255).astype(np.uint8), paths["emi_emi"], 88)

    return paths


# ---------------------------------------------------------------------------
# Texture Set 4: Imperial Void-Shield Generator (World Devastator Gunmetal, KDY Dome, Cyan Emitter)
# ---------------------------------------------------------------------------

def generate_imp_shield_textures(tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}

    # 4A. 2K Imperial World Devastator / ISD Gunmetal Bunker Armor
    S = 2048
    seam, bevel, pvar, pheight, rivet, drip = _build_panel_grid(
        S, seed=7101, row_range=(92, 176), col_range=(100, 210), hatch_prob=0.24, rivets=True
    )
    fbm_m = _fbm_tileable(S, 10, 5, seed=7121)
    fbm_f = _fbm_tileable(S, 52, 3, seed=7139)
    streaks = _make_vertical_streaks(S, freq_x=34, seed=7151)

    c_imp1 = np.array([0.22, 0.24, 0.27], dtype=np.float32)
    c_imp2 = np.array([0.34, 0.37, 0.41], dtype=np.float32)
    c_soot = np.array([0.12, 0.13, 0.15], dtype=np.float32)

    alb = c_imp1[None, None, :] * (1.0 - fbm_m[..., None] * 0.50) + c_imp2 * (fbm_m[..., None] * 0.50)
    alb += pvar[..., None] * 0.38 + bevel[..., None] * 0.08 + rivet[..., None] * 0.06
    alb *= (1.0 - seam[..., None] * 0.46)
    wear = np.clip(drip * streaks * 0.38, 0.0, 0.40)
    alb = alb * (1.0 - wear[..., None]) + c_soot * wear[..., None]
    alb *= (0.93 + 0.14 * fbm_f[..., None])

    h = 0.52 + pheight * 0.24 + bevel * 0.30 + rivet * 0.32 - seam * 0.58 + (fbm_f - 0.5) * 0.08
    nrm = _height_to_normal(h, strength=3.7)
    ao = np.clip(0.92 - seam * 0.50 - wear * 0.18 + bevel * 0.06, 0.28, 1.0)
    rgh = np.clip(0.40 + (fbm_m - 0.5) * 0.16 + wear * 0.22 - bevel * 0.10, 0.22, 0.82)
    met = np.clip(0.64 + pvar * 0.28 + rivet * 0.12 - wear * 0.16, 0.38, 0.88)
    orm = np.stack([ao, rgh, met], axis=-1)

    paths["armor_alb"] = os.path.join(tex_dir, "imp_armor_alb.jpg")
    paths["armor_nrm"] = os.path.join(tex_dir, "imp_armor_nrm.jpg")
    paths["armor_orm"] = os.path.join(tex_dir, "imp_armor_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 8, 232).astype(np.uint8), paths["armor_alb"], 88)
    _save_jpg(nrm, paths["armor_nrm"], 88)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), paths["armor_orm"], 86)

    # 4B. 1K KDY Geodesic Shield Projector Dome Alloy (Triangulated Facet Grid Normal & Metallic Sheen)
    SD = 1024
    yyd, xxd = np.mgrid[0:SD, 0:SD].astype(np.float32) / float(SD)
    fbm_d = _fbm_tileable(SD, 12, 4, seed=7211)
    # Crisp geodesic triangular/diamond sensor grid engraved into the dome skin!
    u_g = xxd * 16.0
    v_g = yyd * 8.0
    l1 = np.abs(np.sin(u_g * math.pi))
    l2 = np.abs(np.sin(v_g * math.pi))
    l3 = np.abs(np.sin((u_g + v_g) * math.pi))
    l4 = np.abs(np.sin((u_g - v_g) * math.pi))
    rib_grid = ((l1 < 0.08) | (l2 < 0.09) | (l3 < 0.07) | (l4 < 0.07)).astype(np.float32)
    cell_dot = ((np.abs(np.sin((u_g + 0.5) * math.pi)) < 0.18) & (np.abs(np.sin((v_g + 0.5) * math.pi)) < 0.18)).astype(np.float32)

    c_d1 = np.array([0.36, 0.40, 0.45], dtype=np.float32)
    c_d2 = np.array([0.50, 0.55, 0.61], dtype=np.float32)
    c_rib = np.array([0.24, 0.27, 0.31], dtype=np.float32)
    dalb = c_d1[None, None, :] * (1.0 - fbm_d[..., None] * 0.45) + c_d2 * (fbm_d[..., None] * 0.45)
    dalb = dalb * (1.0 - rib_grid[..., None] * 0.55) + c_rib * (rib_grid[..., None] * 0.55)
    dalb *= (1.0 - cell_dot[..., None] * 0.25)

    dh = 0.50 + rib_grid * 0.36 - cell_dot * 0.26 + (fbm_d - 0.5) * 0.10
    dnrm = _height_to_normal(dh, strength=4.0)
    dao = np.clip(0.92 - cell_dot * 0.30 - rib_grid * 0.12, 0.38, 1.0)
    drgh = np.clip(0.32 + (fbm_d - 0.5) * 0.14 + rib_grid * 0.10, 0.18, 0.66)
    dmet = np.clip(0.70 + rib_grid * 0.14 - cell_dot * 0.18, 0.44, 0.90)
    dorm = np.stack([dao, drgh, dmet], axis=-1)

    paths["dome_alb"] = os.path.join(tex_dir, "imp_dome_alb.jpg")
    paths["dome_nrm"] = os.path.join(tex_dir, "imp_dome_nrm.jpg")
    paths["dome_orm"] = os.path.join(tex_dir, "imp_dome_orm.jpg")
    _save_jpg(np.clip(dalb * 255.0, 12, 238).astype(np.uint8), paths["dome_alb"], 88)
    _save_jpg(dnrm, paths["dome_nrm"], 88)
    _save_jpg(np.clip(dorm * 255.0, 0, 255).astype(np.uint8), paths["dome_orm"], 86)

    # 4C. 1K Imperial Cyan-Blue Void-Shield Emitter Strips & Heat-Sink Plasma Baffle
    SE = 1024
    yye, xxe = np.mgrid[0:SE, 0:SE].astype(np.float32) / float(SE)
    bars = ((np.sin(yye * math.pi * 24.0) > -0.45) & (np.sin(xxe * math.pi * 16.0) > -0.60)).astype(np.float32)
    core = np.clip(0.55 + 0.45 * np.sin(xxe * math.pi * 8.0), 0.25, 1.0)
    c_fr = np.array([0.11, 0.13, 0.16], dtype=np.float32)
    c_b1 = np.array([0.10, 0.62, 1.00], dtype=np.float32)
    c_b2 = np.array([0.58, 0.92, 1.00], dtype=np.float32)
    eglow = c_b1[None, None, :] * (1.0 - core[..., None] * 0.6) + c_b2 * (core[..., None] * 0.6)
    ealb = c_fr[None, None, :] * (1.0 - bars[..., None]) + eglow * bars[..., None]
    eemi = eglow * bars[..., None]
    enrm = _height_to_normal(0.70 * (1.0 - bars) + 0.25 * bars, strength=3.0)
    eorm = np.stack([
        np.clip(0.92 - bars * 0.18, 0.5, 1.0),
        np.clip(0.45 * (1.0 - bars) + 0.12 * bars, 0.10, 0.65),
        np.clip(0.68 * (1.0 - bars) + 0.12 * bars, 0.08, 0.80),
    ], axis=-1)

    paths["emi_alb"] = os.path.join(tex_dir, "imp_emit_alb.jpg")
    paths["emi_nrm"] = os.path.join(tex_dir, "imp_emit_nrm.jpg")
    paths["emi_orm"] = os.path.join(tex_dir, "imp_emit_orm.jpg")
    paths["emi_emi"] = os.path.join(tex_dir, "imp_emit_emi.jpg")
    _save_jpg(np.clip(ealb * 255.0, 0, 255).astype(np.uint8), paths["emi_alb"], 88)
    _save_jpg(enrm, paths["emi_nrm"], 88)
    _save_jpg(np.clip(eorm * 255.0, 0, 255).astype(np.uint8), paths["emi_orm"], 86)
    _save_jpg(np.clip(eemi * 255.0, 0, 255).astype(np.uint8), paths["emi_emi"], 88)

    return paths


# ---------------------------------------------------------------------------
# Texture Set 5: Rakatan Solar Stabilizer (2K Chiseled Obsidian + Gold Runes, 1K Bronze, 1K Molten Gold)
# ---------------------------------------------------------------------------

def generate_rakatan_textures(tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}

    # 5A. 2K Ancient Rakatan Dark-Obsidian Stone-Metal Masonry with Carved Gold Energy Circuits
    S = 2048
    seam, bevel, pvar, pheight, _, drip = _build_panel_grid(
        S, seed=8101, row_range=(96, 180), col_range=(110, 220), hatch_prob=0.22, rivets=False
    )
    fbm_m = _fbm_tileable(S, 8, 5, seed=8117)
    fbm_f = _fbm_tileable(S, 56, 3, seed=8131)
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)

    # Stepped ancient geometric Rakatan chevron/stepped frieze grooves
    step_wave = np.abs(((xx * 8.0) % 1.0) - 0.5) * 2.0
    frieze_y = (yy * 6.0) % 1.0
    carved_line = (
        (np.abs(frieze_y - (0.28 + 0.14 * np.floor(step_wave * 3.0) / 3.0)) < 0.014)
        | (np.abs(frieze_y - 0.80) < 0.011)
    ).astype(np.float32)
    rune_glow = (
        (np.abs(frieze_y - 0.80) < 0.008) & (np.sin(xx * math.pi * 2.0 * 16.0) > -0.35)
    ).astype(np.float32)

    c_obs1 = np.array([0.11, 0.105, 0.125], dtype=np.float32)
    c_obs2 = np.array([0.20, 0.185, 0.210], dtype=np.float32)
    c_brz_edge = np.array([0.52, 0.38, 0.20], dtype=np.float32)
    c_gold_rune = np.array([1.00, 0.72, 0.18], dtype=np.float32)

    alb = c_obs1[None, None, :] * (1.0 - fbm_m[..., None] * 0.55) + c_obs2 * (fbm_m[..., None] * 0.55)
    alb += pvar[..., None] * 0.26 + bevel[..., None] * 0.075
    alb = alb * (1.0 - carved_line[..., None] * 0.45) + c_brz_edge * (carved_line[..., None] * 0.45)
    alb *= (1.0 - seam[..., None] * 0.48)
    alb = alb * (1.0 - rune_glow[..., None]) + c_gold_rune * rune_glow[..., None]
    alb *= (0.92 + 0.16 * fbm_f[..., None])

    emi = c_gold_rune[None, None, :] * rune_glow[..., None]
    h = 0.54 + pheight * 0.22 + bevel * 0.28 - seam * 0.56 - carved_line * 0.44 + (fbm_f - 0.5) * 0.12
    nrm = _height_to_normal(h, strength=4.2)
    ao = np.clip(0.92 - seam * 0.50 - carved_line * 0.28 + bevel * 0.07, 0.26, 1.0)
    rgh = np.clip(0.42 + (fbm_m - 0.5) * 0.20 - bevel * 0.12 - rune_glow * 0.28, 0.16, 0.84)
    met = np.clip(0.38 + carved_line * 0.36 + bevel * 0.14 - seam * 0.18, 0.18, 0.84)
    orm = np.stack([ao, rgh, met], axis=-1)

    paths["obs_alb"] = os.path.join(tex_dir, "rak_obsidian_alb.jpg")
    paths["obs_nrm"] = os.path.join(tex_dir, "rak_obsidian_nrm.jpg")
    paths["obs_orm"] = os.path.join(tex_dir, "rak_obsidian_orm.jpg")
    paths["obs_emi"] = os.path.join(tex_dir, "rak_obsidian_emi.jpg")
    _save_jpg(np.clip(alb * 255.0, 6, 248).astype(np.uint8), paths["obs_alb"], 88)
    _save_jpg(nrm, paths["obs_nrm"], 88)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), paths["obs_orm"], 86)
    _save_jpg(np.clip(emi * 255.0, 0, 255).astype(np.uint8), paths["obs_emi"], 88)

    # 5B. 1K Ancient Weathered Rakatan Bronze Trim & Relief Alloy
    S1 = 1024
    seam1, bevel1, pvar1, pheight1, _, drip1 = _build_panel_grid(
        S1, seed=8207, row_range=(48, 96), col_range=(56, 112), hatch_prob=0.18, rivets=False
    )
    fbm1 = _fbm_tileable(S1, 10, 4, seed=8221)
    fbm1f = _fbm_tileable(S1, 44, 3, seed=8237)
    yy1, xx1 = np.mgrid[0:S1, 0:S1].astype(np.float32) / float(S1)
    flute = 0.5 + 0.5 * np.sin(xx1 * math.pi * 2.0 * 16.0)

    c_b1 = np.array([0.46, 0.33, 0.17], dtype=np.float32)
    c_b2 = np.array([0.74, 0.56, 0.28], dtype=np.float32)
    c_pat = np.array([0.22, 0.20, 0.16], dtype=np.float32)
    balb = c_b1[None, None, :] * (1.0 - fbm1[..., None] * 0.55) + c_b2 * (fbm1[..., None] * 0.55)
    balb += pvar1[..., None] * 0.28 + bevel1[..., None] * 0.10 + flute[..., None] * 0.05
    pat = np.clip(drip1 * 0.35 + seam1 * 0.55, 0.0, 0.65)
    balb = balb * (1.0 - pat[..., None]) + c_pat * pat[..., None]

    bh = 0.52 + pheight1 * 0.20 + bevel1 * 0.28 + flute * 0.18 - seam1 * 0.54 + (fbm1f - 0.5) * 0.08
    bnrm = _height_to_normal(bh, strength=3.6)
    bao = np.clip(0.92 - seam1 * 0.48 - pat * 0.22, 0.28, 1.0)
    brgh = np.clip(0.32 + (fbm1 - 0.5) * 0.16 + pat * 0.30 - bevel1 * 0.10, 0.18, 0.78)
    bmet = np.clip(0.82 - pat * 0.34 + bevel1 * 0.08, 0.44, 0.94)
    borm = np.stack([bao, brgh, bmet], axis=-1)

    paths["brz_alb"] = os.path.join(tex_dir, "rak_bronze_alb.jpg")
    paths["brz_nrm"] = os.path.join(tex_dir, "rak_bronze_nrm.jpg")
    paths["brz_orm"] = os.path.join(tex_dir, "rak_bronze_orm.jpg")
    _save_jpg(np.clip(balb * 255.0, 8, 244).astype(np.uint8), paths["brz_alb"], 88)
    _save_jpg(bnrm, paths["brz_nrm"], 88)
    _save_jpg(np.clip(borm * 255.0, 0, 255).astype(np.uint8), paths["brz_orm"], 86)

    # 5C. 1K Blazing Molten-Gold Solar Plasma Siphon Core & Energy Rings
    SM = 1024
    yym, xxm = np.mgrid[0:SM, 0:SM].astype(np.float32) / float(SM)
    fbm_s1 = _fbm_tileable(SM, 8, 5, seed=8301)
    fbm_s2 = _fbm_tileable(SM, 24, 4, seed=8317)
    warp = (fbm_s1 - 0.5) * 0.28
    filaments = np.power(0.5 + 0.5 * np.sin((xxm * 14.0 + warp * 8.0) * math.pi * 2.0), 0.72)
    pulse = 0.65 + 0.35 * np.sin((yym * 8.0 + fbm_s2 * 2.0) * math.pi * 2.0)
    heat = np.clip(0.32 + 0.52 * filaments + 0.24 * pulse + (fbm_s2 - 0.5) * 0.20, 0.0, 1.0)

    c_deep = np.array([0.82, 0.24, 0.03], dtype=np.float32)
    c_gold = np.array([1.00, 0.64, 0.10], dtype=np.float32)
    c_white = np.array([1.00, 0.96, 0.72], dtype=np.float32)
    malb = c_deep[None, None, :] * np.clip(1.0 - heat[..., None] * 1.8, 0.0, 1.0)
    malb += c_gold[None, None, :] * np.clip(1.0 - np.abs(heat[..., None] - 0.55) * 2.2, 0.0, 1.0)
    malb += c_white[None, None, :] * np.clip((heat[..., None] - 0.58) * 2.4, 0.0, 1.0)
    malb = np.clip(malb, 0.0, 1.0)
    memi = malb.copy()
    mnrm = _height_to_normal(heat, strength=2.6)
    morm = np.stack([
        np.full((SM, SM), 1.0, np.float32),
        np.clip(0.28 - heat * 0.14, 0.12, 0.38),
        np.full((SM, SM), 0.12, np.float32),
    ], axis=-1)

    paths["sol_alb"] = os.path.join(tex_dir, "rak_solar_alb.jpg")
    paths["sol_nrm"] = os.path.join(tex_dir, "rak_solar_nrm.jpg")
    paths["sol_orm"] = os.path.join(tex_dir, "rak_solar_orm.jpg")
    paths["sol_emi"] = os.path.join(tex_dir, "rak_solar_emi.jpg")
    _save_jpg(np.clip(malb * 255.0, 0, 255).astype(np.uint8), paths["sol_alb"], 88)
    _save_jpg(mnrm, paths["sol_nrm"], 86)
    _save_jpg(np.clip(morm * 255.0, 0, 255).astype(np.uint8), paths["sol_orm"], 86)
    _save_jpg(np.clip(memi * 255.0, 0, 255).astype(np.uint8), paths["sol_emi"], 88)

    return paths


# ===========================================================================
# 2. Blender 5.3 PBR + glTF 2.0 ORM Material Builder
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
    base_color=(0.75, 0.75, 0.75),
    metallic=0.10,
    roughness=0.60,
    nrm_strength=1.15,
    emi_color=None,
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
    else:
        bsdf.inputs["Base Color"].default_value = (base_color[0], base_color[1], base_color[2], 1.0)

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
    else:
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness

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
    elif emi_color is not None and emi_str > 0.0:
        bsdf.inputs["Emission Color"].default_value = (emi_color[0], emi_color[1], emi_color[2], 1.0)
        bsdf.inputs["Emission Strength"].default_value = emi_str

    return mat


# ===========================================================================
# 3. Shared High-Craft BMesh Architectural Kit (All Round >= 24..48 Segs)
# ===========================================================================

def _apply_local_box_uv(faces, uv_layer, inv_xform, uv_scale=0.04, uv_offset=(0.0, 0.0), u_clamp=None):
    uo, vo = uv_offset
    for f in faces:
        if not f.is_valid:
            continue
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            p = inv_xform @ lp.vert.co
            if az >= ax and az >= ay:
                u, v = p.x * uv_scale + uo, p.y * uv_scale + vo
            elif ax >= ay:
                u, v = p.y * uv_scale + uo, p.z * uv_scale + vo
            else:
                u, v = p.x * uv_scale + uo, p.z * uv_scale + vo
            if u_clamp is not None:
                u = u_clamp[0] + (u % 1.0) * (u_clamp[1] - u_clamp[0])
            lp[uv_layer].uv = (u, v)


def add_beveled_box(
    bm,
    uv_layer,
    size_xyz,
    xform,
    mat_idx=0,
    bevel_w=0.20,
    segs=1,
    uv_scale=0.04,
    u_clamp=None,
):
    sx, sy, sz = size_xyz
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    pts = [
        (-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
        (-hx, -hy, hz),  (hx, -hy, hz),  (hx, hy, hz),  (-hx, hy, hz),
    ]
    verts = [bm.verts.new(xform @ Vector(p)) for p in pts]
    idx_faces = [
        (0, 3, 2, 1), (4, 5, 6, 7),
        (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    ]
    faces = []
    for fi in idx_faces:
        f = bm.faces.new([verts[k] for k in fi])
        f.material_index = mat_idx
        f.smooth = True
        faces.append(f)
    if bevel_w > 0.0:
        edges = list({e for f in faces for e in f.edges})
        res = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=min(bevel_w, min(sx, sy, sz) * 0.36),
            offset_type="OFFSET",
            segments=segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        for nf in res.get("faces", []):
            nf.material_index = mat_idx
            nf.smooth = True
            faces.append(nf)
    inv_xf = xform.inverted_safe()
    _apply_local_box_uv(faces, uv_layer, inv_xf, uv_scale=uv_scale, u_clamp=u_clamp)
    return faces


def add_tapered_prism(
    bm,
    uv_layer,
    bot_xy,
    top_xy,
    z0,
    z1,
    xform,
    mat_idx=0,
    bevel_w=0.22,
    segs=1,
    uv_scale=0.035,
    top_shift_xy=(0.0, 0.0),
    u_clamp=None,
):
    bx, by = bot_xy[0] * 0.5, bot_xy[1] * 0.5
    tx, ty = top_xy[0] * 0.5, top_xy[1] * 0.5
    dx, dy = top_shift_xy
    pts = [
        (-bx, -by, z0), (bx, -by, z0), (bx, by, z0), (-bx, by, z0),
        (-tx + dx, -ty + dy, z1), (tx + dx, -ty + dy, z1), (tx + dx, ty + dy, z1), (-tx + dx, ty + dy, z1),
    ]
    verts = [bm.verts.new(xform @ Vector(p)) for p in pts]
    idx_faces = [
        (0, 3, 2, 1), (4, 5, 6, 7),
        (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    ]
    faces = []
    for fi in idx_faces:
        f = bm.faces.new([verts[k] for k in fi])
        f.material_index = mat_idx
        f.smooth = True
        faces.append(f)
    if bevel_w > 0.0:
        edges = list({e for f in faces for e in f.edges})
        min_d = min(bot_xy[0], bot_xy[1], top_xy[0], top_xy[1], abs(z1 - z0))
        res = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=min(bevel_w, max(0.01, min_d * 0.32)),
            offset_type="OFFSET",
            segments=segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        for nf in res.get("faces", []):
            nf.material_index = mat_idx
            nf.smooth = True
            faces.append(nf)
    inv_xf = xform.inverted_safe()
    _apply_local_box_uv(faces, uv_layer, inv_xf, uv_scale=uv_scale, u_clamp=u_clamp)
    return faces


def add_revolved_profile(
    bm,
    uv_layer,
    rz_profile,
    segs=36,
    mat_idx=0,
    xform=None,
    cap_bot=True,
    cap_top=True,
    u_tiles=4.0,
    v_scale=0.03,
    phase_rad=0.0,
    flute_n=0,
    flute_amp=0.0,
    scale_xy=(1.0, 1.0),
    u_range=(0.0, 1.0),
    cap_top_planar=False,
):
    if xform is None:
        xform = Matrix.Identity(4)
    rings = []
    v_acc = [0.0]
    for i in range(1, len(rz_profile)):
        dr = rz_profile[i][0] - rz_profile[i - 1][0]
        dz = rz_profile[i][1] - rz_profile[i - 1][1]
        v_acc.append(v_acc[-1] + math.hypot(dr, dz) * v_scale)

    sx, sy = scale_xy
    for r_base, z in rz_profile:
        ring = []
        for s in range(segs):
            a = phase_rad + (2.0 * math.pi * s) / float(segs)
            r = r_base
            if flute_n > 0 and flute_amp != 0.0:
                r *= 1.0 + flute_amp * math.cos(float(flute_n) * (a - phase_rad))
            p = xform @ Vector((r * sx * math.cos(a), r * sy * math.sin(a), z))
            ring.append(bm.verts.new(p))
        rings.append(ring)

    faces = []
    u0_r, u1_r = u_range
    u_span = u1_r - u0_r
    for ri in range(len(rings) - 1):
        r0 = rings[ri]
        r1 = rings[ri + 1]
        v0 = v_acc[ri]
        v1 = v_acc[ri + 1]
        for s in range(segs):
            s1 = (s + 1) % segs
            f = bm.faces.new((r0[s], r0[s1], r1[s1], r1[s]))
            f.material_index = mat_idx
            f.smooth = True
            u0 = u0_r + ((float(s) / float(segs)) * u_tiles % 1.0) * u_span if u_span < 0.999 else (float(s) / float(segs)) * u_tiles
            u1 = u0_r + (((float(s + 1) / float(segs)) * u_tiles) % 1.0) * u_span if u_span < 0.999 else (float(s + 1) / float(segs)) * u_tiles
            if u_span < 0.999 and u1 <= u0:
                u1 = u1_r
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)
            faces.append(f)

    if cap_bot and rz_profile[0][0] > 1e-4:
        c_bot = bm.verts.new(xform @ Vector((0.0, 0.0, rz_profile[0][1])))
        rb = rings[0]
        r_ref = max(1e-4, rz_profile[0][0])
        for s in range(segs):
            s1 = (s + 1) % segs
            f = bm.faces.new((c_bot, rb[s1], rb[s]))
            f.material_index = mat_idx
            f.smooth = True
            a0 = phase_rad + (2.0 * math.pi * s) / float(segs)
            a1 = phase_rad + (2.0 * math.pi * (s + 1)) / float(segs)
            f.loops[0][uv_layer].uv = (0.5, 0.5)
            f.loops[1][uv_layer].uv = (0.5 + 0.45 * math.cos(a1), 0.5 + 0.45 * math.sin(a1))
            f.loops[2][uv_layer].uv = (0.5 + 0.45 * math.cos(a0), 0.5 + 0.45 * math.sin(a0))
            faces.append(f)

    if cap_top and rz_profile[-1][0] > 1e-4:
        c_top = bm.verts.new(xform @ Vector((0.0, 0.0, rz_profile[-1][1])))
        rt = rings[-1]
        for s in range(segs):
            s1 = (s + 1) % segs
            f = bm.faces.new((c_top, rt[s], rt[s1]))
            f.material_index = mat_idx
            f.smooth = True
            a0 = phase_rad + (2.0 * math.pi * s) / float(segs)
            a1 = phase_rad + (2.0 * math.pi * (s + 1)) / float(segs)
            rad_uv = 0.495 if cap_top_planar else 0.45
            f.loops[0][uv_layer].uv = (0.5, 0.5)
            f.loops[1][uv_layer].uv = (0.5 + rad_uv * math.cos(a0), 0.5 + rad_uv * math.sin(a0))
            f.loops[2][uv_layer].uv = (0.5 + rad_uv * math.cos(a1), 0.5 + rad_uv * math.sin(a1))
            faces.append(f)
    return faces


def add_annular_ring(
    bm,
    uv_layer,
    r_inner,
    r_outer,
    z0,
    z1,
    segs=36,
    mat_idx=0,
    xform=None,
    bevel_frac=0.14,
    u_tiles=6.0,
    v_scale=0.05,
    u_range=(0.0, 1.0),
):
    """Build a closed beveled annular ring / collar / catwalk around local Z."""
    if xform is None:
        xform = Matrix.Identity(4)
    dr = (r_outer - r_inner) * bevel_frac
    dz = (z1 - z0) * bevel_frac
    prof = [
        (r_inner + dr, z0),
        (r_outer - dr, z0),
        (r_outer, z0 + dz),
        (r_outer, z1 - dz),
        (r_outer - dr, z1),
        (r_inner + dr, z1),
        (r_inner, z1 - dz),
        (r_inner, z0 + dz),
    ]
    rings = []
    v_acc = [0.0]
    for i in range(1, len(prof) + 1):
        p0 = prof[i - 1]
        p1 = prof[i % len(prof)]
        v_acc.append(v_acc[-1] + math.hypot(p1[0] - p0[0], p1[1] - p0[1]) * v_scale)

    for r, z in prof:
        ring = []
        for s in range(segs):
            a = (2.0 * math.pi * s) / float(segs)
            ring.append(bm.verts.new(xform @ Vector((r * math.cos(a), r * math.sin(a), z))))
        rings.append(ring)

    n_p = len(prof)
    u0_r, u1_r = u_range
    u_span = u1_r - u0_r
    faces = []
    for pi in range(n_p):
        r0 = rings[pi]
        r1 = rings[(pi + 1) % n_p]
        v0, v1 = v_acc[pi], v_acc[pi + 1]
        for s in range(segs):
            s1 = (s + 1) % segs
            f = bm.faces.new((r0[s], r0[s1], r1[s1], r1[s]))
            f.material_index = mat_idx
            f.smooth = True
            if u_span < 0.999:
                u0 = u0_r + ((float(s) / float(segs)) * u_tiles % 1.0) * u_span
                u1 = u0_r + (((float(s + 1) / float(segs)) * u_tiles) % 1.0) * u_span
                if u1 <= u0:
                    u1 = u1_r
            else:
                u0 = (float(s) / float(segs)) * u_tiles
                u1 = (float(s + 1) / float(segs)) * u_tiles
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)
            faces.append(f)
    return faces


def add_tube_along_path(
    bm,
    uv_layer,
    points,
    radii,
    segs=24,
    mat_idx=0,
    cap_start=True,
    cap_end=True,
    uv_scale=0.12,
    u_range=(0.0, 1.0),
):
    """Sweep a circular cross-section (segs >= 24) along a 3D polyline with parallel-transport frames."""
    pts = [Vector(p) for p in points]
    if isinstance(radii, (int, float)):
        rads = [float(radii)] * len(pts)
    else:
        rads = [float(r) for r in radii]
    n = len(pts)
    if n < 2:
        return []

    tangents = []
    for i in range(n):
        if i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        if t.length < 1e-6:
            t = Vector((0.0, 0.0, 1.0))
        tangents.append(t.normalized())

    ref = Vector((0.0, 0.0, 1.0)) if abs(tangents[0].z) < 0.90 else Vector((1.0, 0.0, 0.0))
    n_vec = tangents[0].cross(ref).normalized()
    b_vec = tangents[0].cross(n_vec).normalized()

    rings = []
    v_acc = [0.0]
    for i in range(n):
        if i > 0:
            v_acc.append(v_acc[-1] + (pts[i] - pts[i - 1]).length * uv_scale)
            # Parallel transport frame to prevent twist kinks
            t_prev, t_cur = tangents[i - 1], tangents[i]
            axis = t_prev.cross(t_cur)
            if axis.length > 1e-6:
                angle = math.acos(max(-1.0, min(1.0, t_prev.dot(t_cur))))
                rot = Matrix.Rotation(angle, 3, axis.normalized())
                n_vec = (rot @ n_vec).normalized()
                b_vec = t_cur.cross(n_vec).normalized()
        ring = []
        r = rads[i]
        for s in range(segs):
            a = (2.0 * math.pi * s) / float(segs)
            p = pts[i] + (n_vec * math.cos(a) + b_vec * math.sin(a)) * r
            ring.append(bm.verts.new(p))
        rings.append(ring)

    u0_r, u1_r = u_range
    u_span = u1_r - u0_r
    faces = []
    for i in range(n - 1):
        r0, r1 = rings[i], rings[i + 1]
        v0, v1 = v_acc[i], v_acc[i + 1]
        for s in range(segs):
            s1 = (s + 1) % segs
            f = bm.faces.new((r0[s], r0[s1], r1[s1], r1[s]))
            f.material_index = mat_idx
            f.smooth = True
            u0 = u0_r + (float(s) / float(segs)) * u_span
            u1 = u0_r + (float(s + 1) / float(segs)) * u_span
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)
            faces.append(f)

    if cap_start:
        c0 = bm.verts.new(pts[0])
        for s in range(segs):
            s1 = (s + 1) % segs
            f = bm.faces.new((c0, rings[0][s1], rings[0][s]))
            f.material_index = mat_idx
            f.smooth = True
            for lp in f.loops:
                lp[uv_layer].uv = (0.5, 0.5)
            faces.append(f)
    if cap_end:
        c1 = bm.verts.new(pts[-1])
        for s in range(segs):
            s1 = (s + 1) % segs
            f = bm.faces.new((c1, rings[-1][s], rings[-1][s1]))
            f.material_index = mat_idx
            f.smooth = True
            for lp in f.loops:
                lp[uv_layer].uv = (0.5, 0.5)
            faces.append(f)
    return faces


def add_beam_between(bm, uv_layer, p0, p1, width, thickness, mat_idx=0, bevel_w=0.06, uv_scale=0.06):
    """Build a crisp beveled structural girder / strut between two 3D points."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    d = v1 - v0
    L = d.length
    if L < 1e-4:
        return []
    z_ax = d.normalized()
    up = Vector((0.0, 0.0, 1.0)) if abs(z_ax.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    x_ax = up.cross(z_ax).normalized()
    y_ax = z_ax.cross(x_ax).normalized()
    mid = (v0 + v1) * 0.5
    xf = Matrix((
        (x_ax.x, y_ax.x, z_ax.x, mid.x),
        (x_ax.y, y_ax.y, z_ax.y, mid.y),
        (x_ax.z, y_ax.z, z_ax.z, mid.z),
        (0.0, 0.0, 0.0, 1.0),
    ))
    return add_beveled_box(bm, uv_layer, (width, thickness, L), xf, mat_idx=mat_idx, bevel_w=bevel_w, segs=1, uv_scale=uv_scale)


def add_curved_rib_strip(
    bm,
    uv_layer,
    center_pts,
    normal_vecs,
    widths,
    depths,
    mat_idx=0,
    uv_scale=0.06,
    u_range=(0.0, 1.0),
    chamfer=0.22,
):
    """
    Loft a beveled 6-point architectural rib / fin / blade along a 3D spine curve.
    Each station has (center_pt, outward_normal, half_width, half_depth).
    Creates crisp beveled chamfered cross-section with capped ends!
    """
    n = len(center_pts)
    if n < 2:
        return []
    pts = [Vector(p) for p in center_pts]
    nrms = [Vector(v).normalized() for v in normal_vecs]

    rings = []
    v_acc = [0.0]
    for i in range(n):
        if i > 0:
            v_acc.append(v_acc[-1] + (pts[i] - pts[i - 1]).length * uv_scale)
        if i == 0:
            tang = (pts[1] - pts[0]).normalized()
        elif i == n - 1:
            tang = (pts[-1] - pts[-2]).normalized()
        else:
            tang = (pts[i + 1] - pts[i - 1]).normalized()
        out_n = nrms[i]
        side = tang.cross(out_n)
        if side.length < 1e-5:
            side = Vector((1.0, 0.0, 0.0))
        else:
            side.normalize()
        out_n = side.cross(tang).normalized()
        hw = widths[i] * 0.5
        hd = depths[i] * 0.5
        cw = hw * (1.0 - chamfer)
        cd = hd * (1.0 - chamfer)
        # 8-point chamfered rectangle cross-section
        profile = [
            (-cw, -hd), (cw, -hd),
            (hw, -cd),  (hw, cd),
            (cw, hd),   (-cw, hd),
            (-hw, cd),  (-hw, -cd),
        ]
        ring = [bm.verts.new(pts[i] + side * sx + out_n * sy) for sx, sy in profile]
        rings.append(ring)

    np_c = 8
    u0_r, u1_r = u_range
    u_span = u1_r - u0_r
    faces = []
    for i in range(n - 1):
        r0, r1 = rings[i], rings[i + 1]
        v0, v1 = v_acc[i], v_acc[i + 1]
        for k in range(np_c):
            k1 = (k + 1) % np_c
            f = bm.faces.new((r0[k], r0[k1], r1[k1], r1[k]))
            f.material_index = mat_idx
            f.smooth = True
            u0 = u0_r + (float(k) / float(np_c)) * u_span
            u1 = u0_r + (float(k + 1) / float(np_c)) * u_span
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)
            faces.append(f)

    # Cap ends cleanly
    c_start = bm.verts.new(pts[0])
    for k in range(np_c):
        k1 = (k + 1) % np_c
        f = bm.faces.new((c_start, rings[0][k1], rings[0][k]))
        f.material_index = mat_idx
        f.smooth = True
        for lp in f.loops:
            lp[uv_layer].uv = (0.5, 0.5)
        faces.append(f)
    c_end = bm.verts.new(pts[-1])
    for k in range(np_c):
        k1 = (k + 1) % np_c
        f = bm.faces.new((c_end, rings[-1][k], rings[-1][k1]))
        f.material_index = mat_idx
        f.smooth = True
        for lp in f.loops:
            lp[uv_layer].uv = (0.5, 0.5)
        faces.append(f)
    return faces


def add_uv_sphere_solid(
    bm,
    uv_layer,
    center,
    radius,
    segs=36,
    rings=20,
    mat_idx=0,
    u_tiles=2.0,
    v_tiles=1.0,
    u_range=(0.0, 1.0),
):
    """Build a crisp high-segment UV-mapped solid sphere (>=36 segs)."""
    c = Vector(center)
    lat_rings = []
    for ri in range(1, rings):
        phi = -math.pi * 0.5 + math.pi * (float(ri) / float(rings))
        r_lat = radius * math.cos(phi)
        z_lat = radius * math.sin(phi)
        ring = []
        for s in range(segs):
            a = (2.0 * math.pi * s) / float(segs)
            ring.append(bm.verts.new(c + Vector((r_lat * math.cos(a), r_lat * math.sin(a), z_lat))))
        lat_rings.append((ring, float(ri) / float(rings)))

    v_south = bm.verts.new(c + Vector((0.0, 0.0, -radius)))
    v_north = bm.verts.new(c + Vector((0.0, 0.0, radius)))
    u0_r, u1_r = u_range
    u_span = u1_r - u0_r
    faces = []

    def _u(sf):
        if u_span < 0.999:
            return u0_r + ((sf * u_tiles) % 1.0) * u_span
        return sf * u_tiles

    # South cap
    r0, v0 = lat_rings[0]
    for s in range(segs):
        s1 = (s + 1) % segs
        f = bm.faces.new((v_south, r0[s1], r0[s]))
        f.material_index = mat_idx
        f.smooth = True
        f.loops[0][uv_layer].uv = (_u((s + 0.5) / segs), 0.0)
        f.loops[1][uv_layer].uv = (_u((s + 1.0) / segs), v0 * v_tiles)
        f.loops[2][uv_layer].uv = (_u(float(s) / segs), v0 * v_tiles)
        faces.append(f)

    # Middle bands
    for ri in range(len(lat_rings) - 1):
        ra, va = lat_rings[ri]
        rb, vb = lat_rings[ri + 1]
        for s in range(segs):
            s1 = (s + 1) % segs
            f = bm.faces.new((ra[s], ra[s1], rb[s1], rb[s]))
            f.material_index = mat_idx
            f.smooth = True
            u0 = _u(float(s) / segs)
            u1 = _u(float(s + 1) / segs)
            if u_span < 0.999 and u1 <= u0:
                u1 = u1_r
            f.loops[0][uv_layer].uv = (u0, va * v_tiles)
            f.loops[1][uv_layer].uv = (u1, va * v_tiles)
            f.loops[2][uv_layer].uv = (u1, vb * v_tiles)
            f.loops[3][uv_layer].uv = (u0, vb * v_tiles)
            faces.append(f)

    # North cap
    rn, vn = lat_rings[-1]
    for s in range(segs):
        s1 = (s + 1) % segs
        f = bm.faces.new((v_north, rn[s], rn[s1]))
        f.material_index = mat_idx
        f.smooth = True
        f.loops[0][uv_layer].uv = (_u((s + 0.5) / segs), v_tiles)
        f.loops[1][uv_layer].uv = (_u(float(s) / segs), vn * v_tiles)
        f.loops[2][uv_layer].uv = (_u((s + 1.0) / segs), vn * v_tiles)
        faces.append(f)
    return faces


def add_parabolic_dish(bm, uv_layer, xform, radius=3.6, depth=1.15, segs=32, mat_dish=1, mat_glow=2):
    """Build a multi-layered beveled parabolic radar/nav dish with tripod feed horn & gimbal hub."""
    # Dish shell profile (front concave + thick beveled rim + sloped armored back housing)
    prof = [
        (radius * 0.20, -depth * 0.65),
        (radius * 0.58, -depth * 0.55),
        (radius * 0.94, -depth * 0.14),
        (radius * 1.00, 0.0),
        (radius * 1.00, 0.22),
        (radius * 0.92, 0.22),
        (radius * 0.65, -depth * 0.36),
        (radius * 0.30, -depth * 0.72),
        (radius * 0.08, -depth * 0.78),
    ]
    add_revolved_profile(bm, uv_layer, prof, segs=segs, mat_idx=mat_dish, xform=xform, cap_bot=True, cap_top=True, u_tiles=3.0, v_scale=0.14)

    # Central emitter feed horn spike & glowing focal lens
    horn_tip = xform @ Vector((0.0, 0.0, depth * 1.35))
    horn_base = xform @ Vector((0.0, 0.0, -depth * 0.68))
    add_tube_along_path(bm, uv_layer, [horn_base, horn_tip], [radius * 0.11, radius * 0.055], segs=24, mat_idx=mat_dish)
    add_uv_sphere_solid(bm, uv_layer, horn_tip, radius * 0.12, segs=24, rings=12, mat_idx=mat_glow)

    # 3 crisp tripod feed support struts from dish rim to feed horn collar
    horn_mid = xform @ Vector((0.0, 0.0, depth * 1.05))
    for k in range(3):
        a = (2.0 * math.pi * k) / 3.0 + 0.35
        rim_p = xform @ Vector((radius * 0.88 * math.cos(a), radius * 0.88 * math.sin(a), 0.06))
        add_beam_between(bm, uv_layer, rim_p, horn_mid, radius * 0.055, radius * 0.055, mat_idx=mat_dish, bevel_w=0.015)

    # Rear armored gimbal yoke block
    add_beveled_box(
        bm, uv_layer, (radius * 0.42, radius * 0.42, depth * 0.65),
        xform @ Matrix.Translation((0.0, 0.0, -depth * 0.92)),
        mat_idx=mat_dish, bevel_w=radius * 0.04, segs=1, uv_scale=0.14
    )


# ===========================================================================
# 4. Asset 1: Episode V Bespin Cloud City Megastructure (cloud_city_aaa.glb)
#    Target: ~34-42k tris | Deck Datum Z=0 | Span ~256m | Height Z=-196..+84m
# ===========================================================================

def _add_cloud_city_landing_platform(
    bm,
    uv,
    az_deg,
    dist_r,
    pad_r,
    deck_z,
    mat_ivory,
    mat_gun,
    mat_win,
    mat_pad,
    mat_bcn,
    is_hero_pad=False,
):
    """
    Build a cantilevered Bespin circular landing platform (e.g. Platform 327 or East Platform)
    with twin sweeping cantilever trusses, planar-UV landing deck markings, curved Art-Deco
    blast deflector shields, boarding airlock gateway, underside repulsor pod & amber rim beacons.
    """
    az = math.radians(az_deg)
    ca, sa = math.cos(az), math.sin(az)
    rad_dir = Vector((ca, sa, 0.0))
    tan_dir = Vector((-sa, ca, 0.0))
    pad_c = Vector((ca * dist_r, sa * dist_r, deck_z))
    rot_z = Matrix.Rotation(az, 4, "Z")
    xf_pad = Matrix.Translation(pad_c) @ rot_z

    # 1. Multi-tiered beveled circular platform hull (36 segments)
    hull_prof = [
        (pad_r * 0.24, -pad_r * 0.44),
        (pad_r * 0.42, -pad_r * 0.36),
        (pad_r * 0.68, -pad_r * 0.24),
        (pad_r * 0.90, -pad_r * 0.14),
        (pad_r * 1.00, -pad_r * 0.06),
        (pad_r * 1.04, 0.0),
        (pad_r * 1.04, 0.85),
        (pad_r * 0.97, 1.15),
        (pad_r * 0.91, 1.15),
        (pad_r * 0.90, 0.35),
    ]
    add_revolved_profile(
        bm, uv, hull_prof, segs=36, mat_idx=mat_ivory, xform=xf_pad,
        cap_bot=True, cap_top=False, u_tiles=6.0, v_scale=0.05
    )

    # 2. Recessed Circular Landing Deck Disc with crisp Bespin Pad 327 planar UV markings
    pad_disc_prof = [
        (pad_r * 0.905, 0.05),
        (pad_r * 0.905, 0.42),
    ]
    add_revolved_profile(
        bm, uv, pad_disc_prof, segs=36, mat_idx=mat_pad, xform=xf_pad,
        cap_bot=False, cap_top=True, u_tiles=4.0, v_scale=0.06, cap_top_planar=True
    )

    # 3. Underside Dark Gunmetal Structural Cradle Ring & Central Repulsor Stabilizer Pod
    under_prof = [
        (pad_r * 0.08, -pad_r * 0.56),
        (pad_r * 0.24, -pad_r * 0.50),
        (pad_r * 0.30, -pad_r * 0.40),
        (pad_r * 0.56, -pad_r * 0.28),
        (pad_r * 0.84, -pad_r * 0.17),
    ]
    add_revolved_profile(
        bm, uv, under_prof, segs=24, mat_idx=mat_gun, xform=xf_pad,
        cap_bot=True, cap_top=False, u_tiles=4.0, v_scale=0.06
    )
    # Recessed pale-cyan repulsor glow emitter ring under pad center
    add_annular_ring(
        bm, uv, pad_r * 0.14, pad_r * 0.23, -pad_r * 0.53, -pad_r * 0.48,
        segs=24, mat_idx=mat_bcn, xform=xf_pad, u_range=(0.55, 0.95)
    )

    # 4. Perimeter Warm-Amber Approach Light Housings (10 around outer pad curb)
    n_lights = 10 if is_hero_pad else 8
    for li in range(n_lights):
        la = -math.pi * 0.72 + (math.pi * 1.44) * (float(li) / float(n_lights - 1))
        lp_local = Vector((math.cos(la) * pad_r * 0.975, math.sin(la) * pad_r * 0.975, 1.38))
        l_xf = xf_pad @ Matrix.Translation(lp_local) @ Matrix.Rotation(la, 4, "Z")
        add_beveled_box(bm, uv, (0.95, 1.35, 0.75), l_xf, mat_idx=mat_gun, bevel_w=0.14, segs=1, uv_scale=0.08)
        add_beveled_box(
            bm, uv, (0.55, 0.95, 0.48),
            l_xf @ Matrix.Translation((0.28, 0.0, 0.22)),
            mat_idx=mat_bcn, bevel_w=0.08, segs=1, uv_scale=0.12, u_clamp=(0.05, 0.45)
        )

    # 5. Curved Art-Deco Blast Deflector Walls flanking inner side of pad
    for side_s in (-1.0, 1.0):
        b_pts = []
        b_nrm = []
        b_w = []
        b_d = []
        for k in range(6):
            t = float(k) / 5.0
            ba = math.pi + side_s * (0.28 + t * 0.52)
            r_b = pad_r * 0.94
            p_b = xf_pad @ Vector((math.cos(ba) * r_b, math.sin(ba) * r_b, 2.35 + (1.0 - t) * 1.15))
            n_b = (rot_z @ Vector((-math.cos(ba), -math.sin(ba), 0.28))).normalized()
            b_pts.append(p_b)
            b_nrm.append(n_b)
            b_w.append(2.85 + (1.0 - t) * 1.2)
            b_d.append(1.15)
        add_curved_rib_strip(bm, uv, b_pts, b_nrm, b_w, b_d, mat_idx=mat_gun, uv_scale=0.07)

    # 6. Covered Cantilevered Walkway Bridge & Boarding Airlock Gateway connecting pad to saucer
    bridge_inner_r = 86.0
    bridge_outer_r = dist_r - pad_r * 0.74
    bridge_len = max(10.0, bridge_outer_r - bridge_inner_r + 6.0)
    bridge_mid_r = 0.5 * (bridge_inner_r + bridge_outer_r)
    bw = pad_r * 0.44 if is_hero_pad else pad_r * 0.38
    bh = 4.6 if is_hero_pad else 3.8
    br_xf = Matrix.Translation(rad_dir * bridge_mid_r + Vector((0.0, 0.0, deck_z + bh * 0.42))) @ rot_z
    add_beveled_box(bm, uv, (bridge_len, bw, bh), br_xf, mat_idx=mat_ivory, bevel_w=0.45, segs=1, uv_scale=0.035)
    # Recessed amber window ribbon along both sides of walkway bridge
    add_beveled_box(
        bm, uv, (bridge_len * 0.84, bw + 0.35, bh * 0.36),
        br_xf @ Matrix.Translation((0.0, 0.0, bh * 0.10)),
        mat_idx=mat_win, bevel_w=0.08, segs=1, uv_scale=0.055
    )
    # Curved Art-Deco Boarding Airlock Terminal Pavilion at pad entrance
    gate_xf = xf_pad @ Matrix.Translation((-pad_r * 0.86, 0.0, bh * 0.65))
    add_tapered_prism(
        bm, uv, (pad_r * 0.36, bw * 1.48), (pad_r * 0.26, bw * 1.12),
        -bh * 0.5, bh * 0.85, gate_xf, mat_idx=mat_ivory, bevel_w=0.40, segs=1, uv_scale=0.04
    )
    add_beveled_box(
        bm, uv, (pad_r * 0.22, bw * 0.92, bh * 0.46),
        gate_xf @ Matrix.Translation((pad_r * 0.11, 0.0, bh * 0.05)),
        mat_idx=mat_win, bevel_w=0.08, segs=1, uv_scale=0.06
    )

    # 7. Twin Heavy Sweeping Cantilever Support Trusses anchoring pad deeply into under-hull!
    for side_s in (-1.0, 1.0):
        off_y = side_s * bw * 0.58
        p_hull_lo = rad_dir * 72.0 + tan_dir * (off_y * 1.25) + Vector((0.0, 0.0, -18.5))
        p_hull_hi = rad_dir * 86.0 + tan_dir * off_y + Vector((0.0, 0.0, -4.5))
        p_pad_mid = rad_dir * (dist_r - pad_r * 0.38) + tan_dir * (off_y * 0.95) + Vector((0.0, 0.0, deck_z - pad_r * 0.32))
        p_pad_far = rad_dir * (dist_r + pad_r * 0.12) + tan_dir * (off_y * 0.52) + Vector((0.0, 0.0, deck_z - pad_r * 0.24))
        add_beam_between(bm, uv, p_hull_lo, p_pad_mid, 2.2, 2.8, mat_idx=mat_gun, bevel_w=0.22)
        add_beam_between(bm, uv, p_hull_hi, p_pad_far, 1.8, 2.2, mat_idx=mat_ivory, bevel_w=0.18)
        add_beam_between(bm, uv, p_hull_hi, p_pad_mid, 1.35, 1.35, mat_idx=mat_gun, bevel_w=0.14)


def build_cloud_city_aaa(repo_root, cc_tex):
    clear_scene()
    MAT_IVORY = 0
    MAT_GUN = 1
    MAT_WIN = 2
    MAT_PAD = 3
    MAT_BCN = 4

    mats = [
        make_pbr_mat("Mat_CloudCity_Ivory", cc_tex["ivory_alb"], cc_tex["ivory_nrm"], cc_tex["ivory_orm"], nrm_strength=1.18),
        make_pbr_mat("Mat_CloudCity_Gunmetal", cc_tex["gun_alb"], cc_tex["gun_nrm"], cc_tex["gun_orm"], nrm_strength=1.22),
        make_pbr_mat("Mat_CloudCity_Windows", cc_tex["win_alb"], cc_tex["win_nrm"], cc_tex["win_orm"], cc_tex["win_emi"], nrm_strength=1.05, emi_str=4.4),
        make_pbr_mat("Mat_CloudCity_Pad327", cc_tex["pad_alb"], cc_tex["pad_nrm"], cc_tex["pad_orm"], cc_tex["pad_emi"], nrm_strength=1.12, emi_str=3.8),
        make_pbr_mat("Mat_CloudCity_Beacons", cc_tex["bcn_alb"], cc_tex["bcn_nrm"], cc_tex["bcn_orm"], cc_tex["bcn_emi"], nrm_strength=0.90, emi_str=5.2),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # -----------------------------------------------------------------------
    # 1. MAIN SAUCER SUPERSTRUCTURE & TERRACED PROMENADE RINGS (48 segments!)
    #    Deck datum Z = 0.0 | Saucer rim R = 100.0 | Dome up to Z = +42
    # -----------------------------------------------------------------------
    saucer_upper_prof = [
        (98.5, -2.6),
        (100.6, -1.2),
        (100.8, 1.4),
        (99.2, 2.8),
        (95.0, 3.0),
        (94.6, 5.8),
        (96.4, 6.6),
        (96.0, 7.6),
        (88.0, 7.8),
        (86.2, 11.4),
        (88.0, 12.2),
        (87.4, 13.2),
        (76.5, 13.5),
        (74.8, 17.4),
        (76.6, 18.2),
        (75.8, 19.2),
        (63.5, 19.6),
        (61.5, 23.4),
        (63.0, 24.2),
        (61.8, 25.2),
        (53.0, 25.8),
        # Sweeping Art-Deco Promenade Dome curve
        (46.5, 29.8),
        (38.0, 33.8),
        (28.5, 37.2),
        (19.5, 39.6),
        (14.5, 41.0),
    ]
    add_revolved_profile(
        bm, uv, saucer_upper_prof, segs=48, mat_idx=MAT_IVORY,
        cap_bot=False, cap_top=True, u_tiles=16.0, v_scale=0.024
    )

    # Warm Golden-Amber Recessed Perimeter Window Ribbons around ALL 4 Promenade Tiers + Rim Belt!
    window_ring_specs = [
        (99.7, -0.6, 1.1, 24.0),   # Outer rim beacon gallery
        (95.1, 3.3, 5.5, 22.0),    # Tier 1 promenade window ribbon
        (86.8, 8.2, 11.1, 20.0),   # Tier 2 plaza gallery
        (75.4, 13.9, 17.1, 18.0),  # Tier 3 casino/hotel gallery
        (62.2, 19.9, 23.1, 14.0),  # Tier 4 inner promenade gallery
        (48.2, 27.6, 29.5, 12.0),  # Lower dome skylight ring
        (35.0, 34.0, 35.8, 10.0),  # Upper dome skylight ring
    ]
    for r_w, z0_w, z1_w, ut_w in window_ring_specs:
        add_revolved_profile(
            bm, uv, [(r_w, z0_w), (r_w, z1_w)], segs=48, mat_idx=MAT_WIN,
            cap_bot=False, cap_top=False, u_tiles=ut_w, v_scale=0.14
        )

    # 24 Radial Art-Deco Buttress Piers & 24 Secondary Cornice Fins wrapping the terraced promenade
    for i in range(24):
        a = (2.0 * math.pi * i) / 24.0
        rot_z = Matrix.Rotation(a, 4, "Z")
        # Outer tier colonnade pier
        add_tapered_prism(
            bm, uv, (4.8, 2.2), (3.4, 1.5), 2.5, 13.6,
            rot_z @ Matrix.Translation((92.0, 0.0, 0.0)),
            mat_idx=MAT_IVORY, bevel_w=0.28, segs=1, uv_scale=0.04
        )
        # Inner tier curved rib sweeping up onto promenade dome!
        if i % 2 == 0:
            rib_pts = [
                rot_z @ Vector((74.0, 0.0, 18.0)),
                rot_z @ Vector((61.5, 0.0, 24.8)),
                rot_z @ Vector((47.5, 0.0, 30.2)),
                rot_z @ Vector((33.0, 0.0, 35.8)),
                rot_z @ Vector((18.5, 0.0, 40.4)),
            ]
            rib_nrm = [
                (rot_z @ Vector((0.35, 0.0, 0.94))).normalized(),
                (rot_z @ Vector((0.32, 0.0, 0.95))).normalized(),
                (rot_z @ Vector((0.28, 0.0, 0.96))).normalized(),
                (rot_z @ Vector((0.22, 0.0, 0.97))).normalized(),
                (rot_z @ Vector((0.16, 0.0, 0.98))).normalized(),
            ]
            add_curved_rib_strip(
                bm, uv, rib_pts, rib_nrm,
                [2.4, 2.2, 1.9, 1.6, 1.3],
                [2.2, 2.1, 1.9, 1.6, 1.4],
                mat_idx=MAT_IVORY, uv_scale=0.04
            )

    # -----------------------------------------------------------------------
    # 2. BESPIN ART-DECO PLAZA SKYLINE TOWERS & PAVILIONS (16 sculpted towers!)
    # -----------------------------------------------------------------------
    tower_specs = [
        # (az_deg, radial_dist, base_z, radius_or_w, height, style)
        (12.0,  34.0, 32.0, 6.2, 28.0, "fluted_dome"),
        (78.0,  36.0, 31.0, 5.8, 25.0, "fluted_dome"),
        (142.0, 33.0, 32.5, 6.4, 29.0, "fluted_dome"),
        (208.0, 35.0, 31.5, 5.6, 24.5, "fluted_dome"),
        (274.0, 34.0, 32.0, 6.0, 26.5, "fluted_dome"),
        (332.0, 37.0, 30.5, 5.4, 23.0, "fluted_dome"),
        # Mid-ring stepped Art-Deco terrace towers
        (45.0,  55.0, 24.0, 7.6, 19.5, "art_deco_block"),
        (110.0, 56.0, 24.0, 7.2, 18.0, "art_deco_block"),
        (178.0, 54.0, 24.2, 8.0, 20.5, "art_deco_block"),
        (242.0, 55.0, 24.0, 7.4, 18.5, "art_deco_block"),
        (305.0, 54.0, 24.2, 7.8, 19.0, "art_deco_block"),
        # Outer promenade domed pavilions (cloud-car docks & plazas)
        (18.0,  71.0, 18.0, 6.0, 12.5, "pavilion"),
        (96.0,  70.0, 18.0, 5.8, 12.0, "pavilion"),
        (192.0, 71.0, 18.0, 6.2, 13.0, "pavilion"),
        (282.0, 70.0, 18.0, 5.8, 12.0, "pavilion"),
    ]
    for az_d, rd, bz, tr, th, style in tower_specs:
        a = math.radians(az_d)
        tx, ty = math.cos(a) * rd, math.sin(a) * rd
        rot_t = Matrix.Translation((tx, ty, bz)) @ Matrix.Rotation(a, 4, "Z")
        if style == "fluted_dome":
            prof = [
                (tr * 1.14, 0.0),
                (tr * 1.04, th * 0.14),
                (tr * 0.90, th * 0.18),
                (tr * 0.80, th * 0.66),
                (tr * 0.94, th * 0.70),
                (tr * 0.94, th * 0.76),
                (tr * 0.76, th * 0.80),
                (tr * 0.56, th * 0.91),
                (tr * 0.24, th * 0.98),
                (tr * 0.06, th * 1.00),
            ]
            add_revolved_profile(
                bm, uv, prof, segs=24, mat_idx=MAT_IVORY, xform=rot_t,
                cap_bot=True, cap_top=True, u_tiles=4.0, v_scale=0.05, flute_n=8, flute_amp=0.035
            )
            # Warm recessed golden atrium ribbon
            add_revolved_profile(
                bm, uv, [(tr * 0.86, th * 0.26), (tr * 0.83, th * 0.58)],
                segs=24, mat_idx=MAT_WIN, xform=rot_t, cap_bot=False, cap_top=False, u_tiles=4.0, v_scale=0.14
            )
            # Slender antenna finial
            add_tube_along_path(
                bm, uv, [rot_t @ Vector((0, 0, th * 0.96)), rot_t @ Vector((0, 0, th + 5.5))],
                [0.45, 0.14], segs=24, mat_idx=MAT_GUN
            )
        elif style == "art_deco_block":
            add_tapered_prism(
                bm, uv, (tr * 1.45, tr * 1.10), (tr * 1.18, tr * 0.88),
                0.0, th * 0.62, rot_t, mat_idx=MAT_IVORY, bevel_w=0.42, segs=1, uv_scale=0.04
            )
            add_tapered_prism(
                bm, uv, (tr * 1.02, tr * 0.78), (tr * 0.76, tr * 0.58),
                th * 0.60, th, rot_t, mat_idx=MAT_IVORY, bevel_w=0.35, segs=1, uv_scale=0.04
            )
            # Recessed window bands on mid & upper tier
            add_beveled_box(
                bm, uv, (tr * 1.34, tr * 1.02, th * 0.20),
                rot_t @ Matrix.Translation((0.0, 0.0, th * 0.34)),
                mat_idx=MAT_WIN, bevel_w=0.08, segs=1, uv_scale=0.07
            )
            add_beveled_box(
                bm, uv, (tr * 0.92, tr * 0.70, th * 0.16),
                rot_t @ Matrix.Translation((0.0, 0.0, th * 0.78)),
                mat_idx=MAT_WIN, bevel_w=0.08, segs=1, uv_scale=0.07
            )
        else:
            # Rounded civic pavilion dome
            prof = [
                (tr * 1.08, 0.0),
                (tr * 1.00, th * 0.42),
                (tr * 0.88, th * 0.68),
                (tr * 0.62, th * 0.88),
                (tr * 0.28, th * 0.98),
                (tr * 0.05, th * 1.00),
            ]
            add_revolved_profile(
                bm, uv, prof, segs=24, mat_idx=MAT_IVORY, xform=rot_t,
                cap_bot=True, cap_top=True, u_tiles=4.0, v_scale=0.06
            )
            add_revolved_profile(
                bm, uv, [(tr * 1.02, th * 0.16), (tr * 0.99, th * 0.38)],
                segs=24, mat_idx=MAT_WIN, xform=rot_t, cap_bot=False, cap_top=False, u_tiles=4.0, v_scale=0.14
            )

    # -----------------------------------------------------------------------
    # 3. CENTRAL ADMINISTRATION TOWER SPIRE (Z = +36 .. +84, 36 segments)
    # -----------------------------------------------------------------------
    admin_prof = [
        (18.5, 36.0),
        (16.2, 41.5),
        (17.4, 42.5),
        (16.8, 44.0),
        (13.2, 45.2),
        (11.6, 58.0),
        (13.8, 59.5),
        (14.4, 61.5),
        (14.4, 65.2),
        (13.2, 66.8),
        (9.4, 68.0),
        (8.2, 72.5),
        (6.4, 75.5),
        (3.8, 77.5),
        (1.8, 78.6),
        (1.2, 83.2),
        (0.45, 84.5),
    ]
    add_revolved_profile(
        bm, uv, admin_prof, segs=36, mat_idx=MAT_IVORY,
        cap_bot=True, cap_top=True, u_tiles=8.0, v_scale=0.04, flute_n=12, flute_amp=0.028
    )
    # Admin Tower vertical atrium golden windows & panoramic control deck ribbon
    add_revolved_profile(
        bm, uv, [(12.2, 46.2), (11.7, 57.2)], segs=36, mat_idx=MAT_WIN,
        cap_bot=False, cap_top=False, u_tiles=8.0, v_scale=0.12
    )
    add_revolved_profile(
        bm, uv, [(14.55, 61.9), (14.55, 64.9)], segs=36, mat_idx=MAT_WIN,
        cap_bot=False, cap_top=False, u_tiles=10.0, v_scale=0.16
    )
    # 8 Sweeping Flying-Buttress Fins on the Admin Tower shaft!
    for fi in range(8):
        fa = (2.0 * math.pi * fi) / 8.0
        rf = Matrix.Rotation(fa, 4, "Z")
        add_tapered_prism(
            bm, uv, (5.2, 1.65), (2.2, 1.10), 39.0, 59.5,
            rf @ Matrix.Translation((14.2, 0.0, 0.0)),
            mat_idx=MAT_IVORY, bevel_w=0.22, segs=1, top_shift_xy=(-2.0, 0.0), uv_scale=0.045
        )
    # Glowing pearl-gold beacon crown collar near spire apex
    add_annular_ring(
        bm, uv, 3.6, 4.6, 76.6, 77.4, segs=24, mat_idx=MAT_BCN, u_range=(0.05, 0.45)
    )

    # -----------------------------------------------------------------------
    # 4. FOUR CANTILEVERED CIRCULAR LANDING PLATFORMS (Platform 327 & East Pad!)
    # -----------------------------------------------------------------------
    pad_configs = [
        (-28.0,  109.0, 22.0, 3.2, True),   # Platform 327 (Wide hero pad)
        (148.0,  107.0, 20.5, 3.2, True),   # East Platform (Slave I pad)
        (62.0,   104.0, 16.0, 2.4, False),  # North Auxiliary Platform
        (-118.0, 104.0, 16.0, 2.4, False),  # South Auxiliary Platform
    ]
    for az_d, dr, pr, dz, is_h in pad_configs:
        _add_cloud_city_landing_platform(
            bm, uv, az_d, dr, pr, dz,
            MAT_IVORY, MAT_GUN, MAT_WIN, MAT_PAD, MAT_BCN, is_hero_pad=is_h
        )

    # -----------------------------------------------------------------------
    # 5. DEEP FLUTED UNDER-HULL & REPULSORLIFT BAY (Z = -2.6 down to -58, 48 segs)
    # -----------------------------------------------------------------------
    under_hull_prof = [
        (17.5, -56.0),
        (21.5, -52.0),
        (26.0, -47.5),
        (33.5, -42.0),
        (45.0, -35.5),
        (59.0, -28.0),
        (73.5, -20.5),
        (86.0, -13.0),
        (94.5, -7.2),
        (98.8, -2.6),
    ]
    add_revolved_profile(
        bm, uv, under_hull_prof, segs=48, mat_idx=MAT_IVORY,
        cap_bot=True, cap_top=False, u_tiles=16.0, v_scale=0.025, flute_n=24, flute_amp=0.016
    )

    # Concentric dark gunmetal industrial machinery collars recessed around the under-hull
    for r_in, r_out, z_lo, z_hi in [
        (76.0, 81.5, -18.5, -15.5),
        (54.0, 60.5, -31.0, -27.2),
        (30.0, 36.5, -44.2, -40.5),
        (18.5, 25.0, -54.5, -48.5),
    ]:
        add_annular_ring(bm, uv, r_in, r_out, z_lo, z_hi, segs=48, mat_idx=MAT_GUN, u_tiles=12.0, v_scale=0.05)

    # 24 Sweeping Curved Beveled Keel Ribs / Flutes sculpting the Episode V bowl underside!
    for ki in range(24):
        ka = (2.0 * math.pi * ki) / 24.0
        rk = Matrix.Rotation(ka, 4, "Z")
        k_pts = [
            rk @ Vector((94.0, 0.0, -7.6)),
            rk @ Vector((78.0, 0.0, -18.2)),
            rk @ Vector((58.5, 0.0, -29.2)),
            rk @ Vector((38.5, 0.0, -40.0)),
            rk @ Vector((22.0, 0.0, -51.2)),
        ]
        k_nrm = [
            (rk @ Vector((0.36, 0.0, -0.93))).normalized(),
            (rk @ Vector((0.46, 0.0, -0.89))).normalized(),
            (rk @ Vector((0.52, 0.0, -0.85))).normalized(),
            (rk @ Vector((0.58, 0.0, -0.81))).normalized(),
            (rk @ Vector((0.68, 0.0, -0.73))).normalized(),
        ]
        rib_mat = MAT_GUN if (ki % 2 == 1) else MAT_IVORY
        add_curved_rib_strip(
            bm, uv, k_pts, k_nrm,
            [2.6, 2.4, 2.1, 1.8, 1.5],
            [2.6, 2.8, 2.9, 2.7, 2.2],
            mat_idx=rib_mat, uv_scale=0.045
        )

    # Glowing Pale-Cyan Repulsorlift Vent Collar & Warm Amber Maintenance Slits in Lower Bay
    add_annular_ring(
        bm, uv, 21.8, 26.8, -51.8, -49.2, segs=36, mat_idx=MAT_BCN, u_tiles=8.0, u_range=(0.55, 0.95)
    )
    add_annular_ring(
        bm, uv, 46.5, 51.0, -34.2, -32.4, segs=48, mat_idx=MAT_WIN, u_tiles=14.0
    )

    # -----------------------------------------------------------------------
    # 6. TAPERED RIBBED VERTICAL REACTOR SHAFT (Z = -54 down to -160, 36 segs)
    # -----------------------------------------------------------------------
    shaft_prof = [
        (3.8, -160.0),
        (6.4, -156.5),
        (7.2, -152.0),
        (5.4, -148.0),
        (6.2, -135.0),
        (7.8, -118.0),
        (9.6, -100.0),
        (11.6, -82.0),
        (14.0, -65.0),
        (17.2, -54.0),
    ]
    add_revolved_profile(
        bm, uv, shaft_prof, segs=36, mat_idx=MAT_IVORY,
        cap_bot=True, cap_top=False, u_tiles=6.0, v_scale=0.035, flute_n=12, flute_amp=0.03
    )

    # 12 Continuous Tapered Vertical Spine Ribs + 6 Flanged Gunmetal Gas Conduit Pipes down the shaft!
    for ri in range(12):
        ra = (2.0 * math.pi * ri) / 12.0
        rr = Matrix.Rotation(ra, 4, "Z")
        p_top = rr @ Vector((15.4, 0.0, -56.0))
        p_bot = rr @ Vector((5.8, 0.0, -149.0))
        add_beam_between(bm, uv, p_top, p_bot, 1.35, 1.85, mat_idx=MAT_GUN if (ri % 2 == 0) else MAT_IVORY, bevel_w=0.14)
        if ri % 2 == 1:
            pc0 = rr @ Vector((16.8, 0.0, -55.0))
            pc1 = rr @ Vector((12.4, 0.0, -84.0))
            pc2 = rr @ Vector((8.8, 0.0, -118.0))
            pc3 = rr @ Vector((6.8, 0.0, -148.0))
            add_tube_along_path(bm, uv, [pc0, pc1, pc2, pc3], [0.75, 0.65, 0.56, 0.50], segs=24, mat_idx=MAT_GUN)

    # 6 Protruding Beveled Stabilizer Service Collars & Amber Beacon Belts along the Reactor Shaft
    collar_specs = [
        (-66.0, 13.8, 18.6, 3.6, True),
        (-84.0, 11.4, 15.8, 3.2, True),
        (-102.0, 9.5, 13.4, 2.8, False),
        (-120.0, 7.7, 11.4, 2.6, True),
        (-138.0, 6.1, 9.6,  2.4, False),
        (-153.5, 5.8, 9.8,  3.2, True),
    ]
    for zc, rin_c, rout_c, hc, has_glow in collar_specs:
        add_annular_ring(bm, uv, rin_c, rout_c, zc - hc * 0.5, zc + hc * 0.5, segs=36, mat_idx=MAT_IVORY, u_tiles=6.0)
        add_annular_ring(bm, uv, rin_c - 0.3, rout_c * 0.90, zc - hc * 0.82, zc - hc * 0.45, segs=36, mat_idx=MAT_GUN, u_tiles=6.0)
        if has_glow:
            add_annular_ring(
                bm, uv, rout_c - 0.35, rout_c + 0.15, zc - hc * 0.22, zc + hc * 0.22,
                segs=36, mat_idx=MAT_BCN, u_tiles=6.0, u_range=(0.05, 0.45)
            )

    # 8 Stabilizer Diffuser Fins around the Lower Reactor Bulb (Z = -148 .. -160)
    for fi in range(8):
        fa = (2.0 * math.pi * fi) / 8.0
        rf = Matrix.Rotation(fa, 4, "Z")
        add_tapered_prism(
            bm, uv, (3.2, 0.95), (1.4, 0.65), -160.5, -147.0,
            rf @ Matrix.Translation((7.2, 0.0, 0.0)),
            mat_idx=MAT_GUN, bevel_w=0.14, segs=1, top_shift_xy=(-1.2, 0.0), uv_scale=0.08
        )

    # -----------------------------------------------------------------------
    # 7. ICONIC THIN UNDERSIDE WEATHER-VANE ANTENNA SPIRE (Z = -159 .. -196)
    #    Luke Skywalker's Episode V climax weather-vane!
    # -----------------------------------------------------------------------
    vane_prof = [
        (0.32, -196.0),
        (0.55, -192.5),
        (0.92, -184.0),
        (1.25, -183.2),
        (1.05, -176.0),
        (1.55, -175.0),
        (1.45, -167.5),
        (2.15, -166.5),
        (2.35, -159.0),
    ]
    add_revolved_profile(
        bm, uv, vane_prof, segs=24, mat_idx=MAT_GUN,
        cap_bot=True, cap_top=True, u_tiles=4.0, v_scale=0.08
    )
    # Cruciform horizontal weather-vane arms + vertical blade fins + sensor tip bulbs!
    for arm_z, arm_len, arm_r, az_off in [
        (-171.0, 8.8, 0.36, 0.0),
        (-181.5, 11.4, 0.32, 45.0),
        (-190.0, 6.2, 0.24, 0.0),
    ]:
        for k in range(4):
            aa = math.radians(az_off + k * 90.0)
            p0 = Vector((0.0, 0.0, arm_z))
            p1 = Vector((math.cos(aa) * arm_len, math.sin(aa) * arm_len, arm_z))
            add_tube_along_path(bm, uv, [p0, p1], [arm_r * 1.35, arm_r * 0.72], segs=24, mat_idx=MAT_GUN)
            # Small vertical weather-vane fin blade near arm tip
            rf = Matrix.Translation(p0.lerp(p1, 0.76)) @ Matrix.Rotation(aa, 4, "Z")
            add_beveled_box(bm, uv, (arm_len * 0.28, 0.26, 1.95), rf, mat_idx=MAT_IVORY, bevel_w=0.05, segs=1, uv_scale=0.14)
            # Spherical sensor bulb at arm tip
            add_uv_sphere_solid(bm, uv, p1, arm_r * 1.95, segs=24, rings=12, mat_idx=MAT_IVORY)
    # Glowing amber aviation strobe tip at very bottom of weather-vane (Z = -196.4)
    add_uv_sphere_solid(bm, uv, (0.0, 0.0, -196.4), 0.78, segs=24, rings=12, mat_idx=MAT_BCN, u_range=(0.05, 0.45))

    obj = finalize_mesh_obj("CloudCity_AAA", bm, mats, split_angle_deg=35.0)
    out_glb = os.path.join(repo_root, "assets", "env", "cloud_city_aaa.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 5. Asset 2: Pressurized Tibanna Gas Silo & Cryo-Manifold (tibanna_silo_aaa.glb)
#    Target: ~10-14k tris | Base Z=0 | Width ~28m | Height ~34.5m
# ===========================================================================

def build_tibanna_silo_aaa(repo_root, tib_tex):
    clear_scene()
    MAT_HULL = 0
    MAT_STEEL = 1
    MAT_GAUGE = 2

    mats = [
        make_pbr_mat("Mat_Tibanna_Hull", tib_tex["hull_alb"], tib_tex["hull_nrm"], tib_tex["hull_orm"], nrm_strength=1.22),
        make_pbr_mat("Mat_Tibanna_Steel", tib_tex["steel_alb"], tib_tex["steel_nrm"], tib_tex["steel_orm"], nrm_strength=1.25),
        make_pbr_mat("Mat_Tibanna_PlasmaGauge", tib_tex["gauge_alb"], tib_tex["gauge_nrm"], tib_tex["gauge_orm"], tib_tex["gauge_emi"], nrm_strength=1.08, emi_str=5.2),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    SPHERE_Z = 16.4
    SPHERE_R = 9.2

    # -----------------------------------------------------------------------
    # 1. HEAVY BEVELED INDUSTRIAL MOUNTING PLINTH & SUMP MANIFOLD (Z = 0..7.8)
    # -----------------------------------------------------------------------
    plinth_prof = [
        (11.6, 0.0),
        (11.6, 1.35),
        (10.8, 1.95),
        (10.2, 2.25),
        (9.6, 3.60),
        (7.8, 4.10),
        (6.4, 5.80),
        (5.2, 7.60),
    ]
    add_revolved_profile(
        bm, uv, plinth_prof, segs=36, mat_idx=MAT_STEEL,
        cap_bot=True, cap_top=True, u_tiles=6.0, v_scale=0.06, flute_n=8, flute_amp=0.025
    )
    # 8 Heavy Canted Beveled Steel Cradle Support Legs gripping lower hemisphere of sphere!
    for i in range(8):
        a = (2.0 * math.pi * i) / 8.0 + math.pi / 8.0
        rot_z = Matrix.Rotation(a, 4, "Z")
        # Anchor gusset pad on base plinth
        add_tapered_prism(
            bm, uv, (3.2, 2.2), (2.2, 1.6), 0.0, 3.4,
            rot_z @ Matrix.Translation((9.8, 0.0, 0.0)),
            mat_idx=MAT_STEEL, bevel_w=0.18, segs=1, top_shift_xy=(-0.6, 0.0), uv_scale=0.08
        )
        # Main canted box girder leg climbing from plinth to equatorial compression ring
        p_foot = rot_z @ Vector((9.4, 0.0, 2.4))
        p_knee = rot_z @ Vector((10.3, 0.0, 10.6))
        p_grip = rot_z @ Vector((9.55, 0.0, 15.6))
        add_beam_between(bm, uv, p_foot, p_knee, 1.55, 1.75, mat_idx=MAT_STEEL, bevel_w=0.14)
        add_beam_between(bm, uv, p_knee, p_grip, 1.35, 1.45, mat_idx=MAT_STEEL, bevel_w=0.12)
        # Inner diagonal bracing strut tying knee back into lower sump core
        p_sump = rot_z @ Vector((5.8, 0.0, 5.2))
        add_beam_between(bm, uv, p_sump, p_knee, 0.95, 1.05, mat_idx=MAT_STEEL, bevel_w=0.08)

    # Lower structural cradle bracing collar ring at Z = 9.8
    add_annular_ring(bm, uv, 8.8, 10.6, 9.4, 10.7, segs=36, mat_idx=MAT_STEEL, u_tiles=8.0, v_scale=0.07)

    # -----------------------------------------------------------------------
    # 2. 36-SEGMENT ARMORED SPHERICAL PRESSURE VESSEL (R = 9.2, Z = 16.4)
    # -----------------------------------------------------------------------
    add_uv_sphere_solid(
        bm, uv, (0.0, 0.0, SPHERE_Z), SPHERE_R, segs=36, rings=22,
        mat_idx=MAT_HULL, u_tiles=3.0, v_tiles=1.0
    )

    # 8 Beveled Steel Geodesic Meridian Containment Ribs hugging the sphere tightly!
    for i in range(8):
        a = (2.0 * math.pi * i) / 8.0
        ca, sa = math.cos(a), math.sin(a)
        rib_pts = []
        rib_nrm = []
        rib_w = []
        rib_d = []
        n_st = 15
        for k in range(n_st):
            phi = math.radians(-62.0 + 130.0 * (float(k) / float(n_st - 1)))
            r_rib = SPHERE_R + 0.28
            pt = Vector((r_rib * math.cos(phi) * ca, r_rib * math.cos(phi) * sa, SPHERE_Z + r_rib * math.sin(phi)))
            nm = Vector((math.cos(phi) * ca, math.cos(phi) * sa, math.sin(phi))).normalized()
            rib_pts.append(pt)
            rib_nrm.append(nm)
            rib_w.append(0.92 if (i % 2 == 0) else 0.72)
            rib_d.append(0.76 if (i % 2 == 0) else 0.60)
        add_curved_rib_strip(bm, uv, rib_pts, rib_nrm, rib_w, rib_d, mat_idx=MAT_STEEL, uv_scale=0.08)

    # 3 Heavy Flanged Horizontal Compression Belts clamping the pressure sphere
    for lat_deg, belt_h, belt_t in [(-28.0, 1.05, 0.65), (0.0, 1.35, 0.78), (34.0, 0.95, 0.58)]:
        phi = math.radians(lat_deg)
        r_b = SPHERE_R * math.cos(phi)
        z_b = SPHERE_Z + SPHERE_R * math.sin(phi)
        add_annular_ring(
            bm, uv, r_b - 0.15, r_b + belt_t, z_b - belt_h * 0.5, z_b + belt_h * 0.5,
            segs=36, mat_idx=MAT_STEEL, u_tiles=8.0, v_scale=0.08
        )

    # -----------------------------------------------------------------------
    # 3. FOUR RECESSED GLOWING CYAN-TEAL TIBANNA PLASMA LEVEL-GAUGE SLITS
    #    Embedded cleanly into curved armored bezels on all 4 cardinal quadrants!
    # -----------------------------------------------------------------------
    for qi in range(4):
        a = (math.pi * 0.5) * qi
        ca, sa = math.cos(a), math.sin(a)
        # Outer armored bezel frame ribs left & right of sight-glass
        for side_deg in (-5.5, 5.5):
            sa_rad = a + math.radians(side_deg)
            cs, ss = math.cos(sa_rad), math.sin(sa_rad)
            f_pts, f_nrm, f_w, f_d = [], [], [], []
            for k in range(10):
                phi = math.radians(-26.0 + 58.0 * (float(k) / 9.0))
                rr = SPHERE_R + 0.55
                f_pts.append(Vector((rr * math.cos(phi) * cs, rr * math.cos(phi) * ss, SPHERE_Z + rr * math.sin(phi))))
                f_nrm.append(Vector((math.cos(phi) * cs, math.cos(phi) * ss, math.sin(phi))).normalized())
                f_w.append(0.46)
                f_d.append(0.75)
            add_curved_rib_strip(bm, uv, f_pts, f_nrm, f_w, f_d, mat_idx=MAT_STEEL, uv_scale=0.10)

        # Glowing curved cyan-teal Tibanna plasma level-gauge column recessed inside bezel!
        g_pts, g_nrm, g_w, g_d = [], [], [], []
        for k in range(10):
            phi = math.radians(-24.0 + 54.0 * (float(k) / 9.0))
            rr = SPHERE_R + 0.42
            g_pts.append(Vector((rr * math.cos(phi) * ca, rr * math.cos(phi) * sa, SPHERE_Z + rr * math.sin(phi))))
            g_nrm.append(Vector((math.cos(phi) * ca, math.cos(phi) * sa, math.sin(phi))).normalized())
            g_w.append(1.22)
            g_d.append(0.42)
        add_curved_rib_strip(
            bm, uv, g_pts, g_nrm, g_w, g_d, mat_idx=MAT_GAUGE, uv_scale=0.12, u_range=(0.08, 0.66)
        )

    # -----------------------------------------------------------------------
    # 4. CATWALK GANTRY COLLAR & HANDRAILS (Z = 15.8 .. 17.8, R = 10.1 .. 12.6)
    # -----------------------------------------------------------------------
    add_annular_ring(bm, uv, 10.0, 12.6, 15.7, 16.45, segs=36, mat_idx=MAT_STEEL, u_tiles=10.0, v_scale=0.09)
    # Top & mid tubular safety guardrails (36 segments)
    add_annular_ring(bm, uv, 12.32, 12.52, 17.55, 17.78, segs=36, mat_idx=MAT_STEEL, u_tiles=12.0)
    add_annular_ring(bm, uv, 12.34, 12.50, 16.95, 17.12, segs=36, mat_idx=MAT_STEEL, u_tiles=12.0)
    # 16 vertical stanchions + 8 under-catwalk diagonal brackets + 4 amber caution beacons
    for si in range(16):
        sa_r = (2.0 * math.pi * si) / 16.0
        rot_s = Matrix.Rotation(sa_r, 4, "Z")
        add_beveled_box(
            bm, uv, (0.22, 0.22, 1.45),
            rot_s @ Matrix.Translation((12.42, 0.0, 17.12)),
            mat_idx=MAT_STEEL, bevel_w=0.04, segs=1, uv_scale=0.15
        )
        if si % 2 == 0:
            add_beam_between(
                bm, uv,
                rot_s @ Vector((10.0, 0.0, 13.6)),
                rot_s @ Vector((12.2, 0.0, 15.8)),
                0.38, 0.34, mat_idx=MAT_STEEL, bevel_w=0.05
            )
        if si % 4 == 1:
            # Small amber safety beacon lantern perched on outer catwalk stanchion
            add_uv_sphere_solid(
                bm, uv, rot_s @ Vector((12.42, 0.0, 18.08)), 0.38,
                segs=24, rings=10, mat_idx=MAT_GAUGE, u_range=(0.78, 0.96)
            )

    # -----------------------------------------------------------------------
    # 5. FOUR RADIATOR FIN BANKS (at 45, 135, 225, 315 deg flanking lower/mid sphere)
    # -----------------------------------------------------------------------
    for ri in range(4):
        ra = math.radians(45.0 + ri * 90.0)
        rot_r = Matrix.Rotation(ra, 4, "Z")
        # Beveled header frame mounted cleanly outside lower-mid tank
        rad_base = rot_r @ Matrix.Translation((11.2, 0.0, 10.6))
        add_beveled_box(bm, uv, (2.2, 5.4, 0.65), rad_base @ Matrix.Translation((0, 0, -2.8)), mat_idx=MAT_STEEL, bevel_w=0.10, segs=1, uv_scale=0.10)
        add_beveled_box(bm, uv, (2.2, 5.4, 0.65), rad_base @ Matrix.Translation((0, 0, 2.8)), mat_idx=MAT_STEEL, bevel_w=0.10, segs=1, uv_scale=0.10)
        # 7 crisp vertical cooling radiator fins
        for fi in range(7):
            fy = -2.25 + float(fi) * 0.75
            add_beveled_box(
                bm, uv, (2.05, 0.22, 5.2),
                rad_base @ Matrix.Translation((0.10, fy, 0.0)),
                mat_idx=MAT_HULL if (fi % 2 == 0) else MAT_STEEL, bevel_w=0.04, segs=1, uv_scale=0.12
            )

    # -----------------------------------------------------------------------
    # 6. CRYO-MANIFOLD CROWN & FOUR HEAVY FLANGED INTAKE/EXHAUST PIPES (Z = 25..34.5)
    # -----------------------------------------------------------------------
    crown_prof = [
        (5.6, 24.4),
        (5.8, 25.4),
        (4.8, 26.2),
        (4.4, 28.4),
        (4.9, 29.0),
        (4.9, 29.8),
        (3.6, 30.6),
        (3.2, 32.0),
        (2.2, 33.4),
        (0.95, 34.4),
    ]
    add_revolved_profile(
        bm, uv, crown_prof, segs=36, mat_idx=MAT_STEEL,
        cap_bot=True, cap_top=True, u_tiles=6.0, v_scale=0.08
    )
    # Glowing cyan cryo-pressure indicator ring encircling top manifold collar!
    add_annular_ring(
        bm, uv, 4.35, 4.78, 27.0, 27.95, segs=36, mat_idx=MAT_GAUGE, u_tiles=4.0, u_range=(0.12, 0.62)
    )
    # Twin vertical pressure relief vent stacks flanking the crown apex
    for sx in (-2.2, 2.2):
        add_tube_along_path(
            bm, uv, [Vector((sx, 0.0, 29.5)), Vector((sx, 0.0, 34.0))],
            [0.52, 0.36], segs=24, mat_idx=MAT_STEEL
        )
        add_annular_ring(
            bm, uv, 0.34, 0.68, 33.2, 33.8, segs=24, mat_idx=MAT_STEEL,
            xform=Matrix.Translation((sx, 0.0, 0.0))
        )

    # 4 Heavy Curved Flanged Cryo-Transfer Pipes arcing from top manifold down into base collectors!
    for pi in range(4):
        pa = math.radians(22.5 + pi * 90.0)
        rot_p = Matrix.Rotation(pa, 4, "Z")
        pipe_local = [
            Vector((4.2, 0.0, 28.8)),
            Vector((6.8, 0.0, 28.6)),
            Vector((9.2, 0.0, 26.8)),
            Vector((10.9, 0.0, 23.2)),
            Vector((11.4, 0.0, 17.8)),
            Vector((11.4, 0.0, 11.2)),
            Vector((10.8, 0.0, 5.2)),
            Vector((9.6, 0.0, 2.2)),
        ]
        pipe_world = [rot_p @ pt for pt in pipe_local]
        add_tube_along_path(bm, uv, pipe_world, 0.72, segs=24, mat_idx=MAT_STEEL, uv_scale=0.14)

        # Bolted circular flange collars at key pipe joints!
        for fi_idx in (1, 3, 5, 6):
            p_cur = pipe_world[fi_idx]
            tang = (pipe_world[fi_idx + 1] - pipe_world[fi_idx - 1]).normalized()
            q_rot = Vector((0.0, 0.0, 1.0)).rotation_difference(tang).to_matrix().to_4x4()
            fl_xf = Matrix.Translation(p_cur) @ q_rot
            add_annular_ring(bm, uv, 0.68, 1.06, -0.26, 0.26, segs=24, mat_idx=MAT_HULL, xform=fl_xf, u_tiles=3.0)

    obj = finalize_mesh_obj("TibannaSilo_AAA", bm, mats, split_angle_deg=35.0)
    out_glb = os.path.join(repo_root, "assets", "env", "tibanna_silo_aaa.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 6. Asset 3: Episode IX Steadfast Navigation Signal Spire (steadfast_nav_spire_aaa.glb)
#    Target: ~16-20k tris | Base Z=0 | Footprint ~35x28m | Height ~58.5m
# ===========================================================================

def build_steadfast_nav_spire_aaa(repo_root, sf_tex):
    clear_scene()
    MAT_ARMOR = 0
    MAT_TRUSS = 1
    MAT_GLOW = 2

    mats = [
        make_pbr_mat("Mat_Steadfast_ObsidianArmor", sf_tex["armor_alb"], sf_tex["armor_nrm"], sf_tex["armor_orm"], nrm_strength=1.25),
        make_pbr_mat("Mat_Steadfast_TrussAlloy", sf_tex["truss_alb"], sf_tex["truss_nrm"], sf_tex["truss_orm"], nrm_strength=1.22),
        make_pbr_mat("Mat_Steadfast_CyanEmitter", sf_tex["emi_alb"], sf_tex["emi_nrm"], sf_tex["emi_orm"], sf_tex["emi_emi"], nrm_strength=1.05, emi_str=6.4),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    I4 = Matrix.Identity(4)

    # -----------------------------------------------------------------------
    # 1. BRUTALIST ANGLED OBSIDIAN-GUNMETAL ARMORED FORTRESS BASE (Z = 0..16.0)
    # -----------------------------------------------------------------------
    # Tier 1 massive sloped Resurgent-style armored bunker plinth
    add_tapered_prism(bm, uv, (31.0, 23.0), (24.5, 17.5), 0.0, 8.2, I4, mat_idx=MAT_ARMOR, bevel_w=0.65, segs=1, uv_scale=0.032)
    # Tier 2 stepped fortress deck & armored collar
    add_tapered_prism(bm, uv, (22.5, 16.0), (18.4, 13.0), 7.8, 14.5, I4, mat_idx=MAT_ARMOR, bevel_w=0.52, segs=1, uv_scale=0.035)
    # Recessed dark gunmetal perimeter vent trench between Tier 1 and Tier 2
    add_beveled_box(bm, uv, (23.6, 17.0, 1.4), Matrix.Translation((0.0, 0.0, 8.2)), mat_idx=MAT_TRUSS, bevel_w=0.14, segs=1, uv_scale=0.06)

    # 4 Sloped Heavy Corner Armored Glacis Bastions
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            ang = math.atan2(sy * 0.78, sx)
            xf_c = Matrix.Translation((sx * 12.2, sy * 9.0, 0.0)) @ Matrix.Rotation(ang, 4, "Z")
            add_tapered_prism(
                bm, uv, (7.6, 5.4), (4.2, 3.4), 0.0, 11.4,
                xf_c, mat_idx=MAT_ARMOR, bevel_w=0.35, segs=1, top_shift_xy=(-1.8, 0.0), uv_scale=0.04
            )
            # Armored cooling louver stack set into corner bastion
            for li in range(4):
                add_beveled_box(
                    bm, uv, (0.65, 3.0, 0.42),
                    xf_c @ Matrix.Translation((2.4 - li * 0.25, 0.0, 2.2 + li * 1.45)),
                    mat_idx=MAT_TRUSS, bevel_w=0.06, segs=1, uv_scale=0.10
                )

    # Fore & Aft Armored Blast-Door Casemates with recessed cyan status strips
    for sy in (-1.0, 1.0):
        xf_d = Matrix.Translation((0.0, sy * 10.6, 0.0))
        add_tapered_prism(
            bm, uv, (8.6, 4.4), (6.6, 2.6), 0.0, 7.6,
            xf_d, mat_idx=MAT_ARMOR, bevel_w=0.32, segs=1, top_shift_xy=(0.0, -sy * 0.9), uv_scale=0.045
        )
        add_beveled_box(
            bm, uv, (5.2, 0.65, 1.25),
            Matrix.Translation((0.0, sy * 11.9, 5.4)),
            mat_idx=MAT_GLOW, bevel_w=0.08, segs=1, uv_scale=0.08
        )

    # -----------------------------------------------------------------------
    # 2. FOUR TIERED TRAPEZOID SENSOR BUTTRESSES (Z = 5.0 .. 34.0)
    # -----------------------------------------------------------------------
    # Port & Starboard Sweeping Monumental Trapezoid Wing Buttresses (X = +/-)
    for sx in (-1.0, 1.0):
        # Lower broad sloped buttress wing
        add_tapered_prism(
            bm, uv, (9.4, 9.8), (5.6, 6.8), 4.5, 22.0,
            Matrix.Translation((sx * 12.2, 0.0, 0.0)),
            mat_idx=MAT_ARMOR, bevel_w=0.40, segs=1, top_shift_xy=(-sx * 2.8, 0.0), uv_scale=0.04
        )
        # Upper stepped sensor buttress shoulder feeding into the twin pylons
        add_tapered_prism(
            bm, uv, (5.2, 6.2), (3.0, 4.2), 20.5, 33.5,
            Matrix.Translation((sx * 9.8, 0.0, 0.0)),
            mat_idx=MAT_ARMOR, bevel_w=0.28, segs=1, top_shift_xy=(-sx * 1.8, 0.0), uv_scale=0.045
        )
        # Recessed vertical glowing cyan signal channel embedded in outer wing face
        add_tapered_prism(
            bm, uv, (0.8, 1.85), (0.8, 1.25), 9.5, 29.5,
            Matrix.Translation((sx * 14.5, 0.0, 0.0)),
            mat_idx=MAT_GLOW, bevel_w=0.08, segs=1, top_shift_xy=(-sx * 4.2, 0.0), uv_scale=0.07
        )
        # Heavy angled structural brace struts & armored conduit pipes climbing wing flanks
        for sy in (-1.0, 1.0):
            add_beam_between(
                bm, uv,
                Vector((sx * 15.8, sy * 4.2, 5.2)),
                Vector((sx * 10.6, sy * 3.1, 22.8)),
                1.05, 1.15, mat_idx=MAT_TRUSS, bevel_w=0.10
            )
            add_tube_along_path(
                bm, uv,
                [
                    Vector((sx * 13.6, sy * 4.8, 4.0)),
                    Vector((sx * 11.4, sy * 3.8, 16.0)),
                    Vector((sx * 8.6, sy * 2.8, 29.0)),
                ],
                0.55, segs=24, mat_idx=MAT_TRUSS
            )

    # Fore & Aft Sharp Armored Keel Buttresses (Y = +/-)
    for sy in (-1.0, 1.0):
        add_tapered_prism(
            bm, uv, (6.2, 7.6), (3.6, 3.8), 6.5, 28.5,
            Matrix.Translation((0.0, sy * 8.6, 0.0)),
            mat_idx=MAT_ARMOR, bevel_w=0.32, segs=1, top_shift_xy=(0.0, -sy * 3.2), uv_scale=0.04
        )
        # Glowing vertical telemetry slit along fore/aft keel spine
        add_tapered_prism(
            bm, uv, (1.45, 0.65), (0.95, 0.65), 11.0, 26.8,
            Matrix.Translation((0.0, sy * 11.2, 0.0)),
            mat_idx=MAT_GLOW, bevel_w=0.06, segs=1, top_shift_xy=(0.0, -sy * 3.4), uv_scale=0.07
        )

    # -----------------------------------------------------------------------
    # 3. CENTRAL SIGNAL CORE & NAVIGATION CONTROL GALLERY (Z = 14.0 .. 31.5)
    # -----------------------------------------------------------------------
    add_tapered_prism(bm, uv, (15.0, 11.2), (12.8, 9.2), 14.0, 24.5, I4, mat_idx=MAT_ARMOR, bevel_w=0.42, segs=1, uv_scale=0.04)
    # Recessed wrap-around glowing electric-cyan navigation control gallery band (Z = 17.5..20.5)
    add_beveled_box(bm, uv, (14.4, 10.6, 2.8), Matrix.Translation((0.0, 0.0, 19.0)), mat_idx=MAT_GLOW, bevel_w=0.08, segs=1, uv_scale=0.08)
    # 10 Heavy Vertical Armored Window Mullion Pillars framing the control gallery!
    for mx in (-5.6, -2.8, 0.0, 2.8, 5.6):
        for sy in (-1.0, 1.0):
            add_beveled_box(
                bm, uv, (0.85, 0.95, 3.4),
                Matrix.Translation((mx, sy * 5.2, 19.0)),
                mat_idx=MAT_ARMOR, bevel_w=0.10, segs=1, uv_scale=0.08
            )
    # Overhanging armored bridge deck brow & tactical parapet
    add_tapered_prism(bm, uv, (16.4, 12.4), (14.8, 10.8), 23.6, 26.2, I4, mat_idx=MAT_ARMOR, bevel_w=0.35, segs=1, uv_scale=0.04)

    # -----------------------------------------------------------------------
    # 4. TWIN TALL TAPERED SIGNAL PYLONS & CROSS-BRACING CONDUIT TRUSSES (Z = 24..55.5)
    # -----------------------------------------------------------------------
    for sx in (-1.0, 1.0):
        px = sx * 6.4
        # Lower pylon monolith shaft (Z = 24..41)
        add_tapered_prism(
            bm, uv, (5.2, 6.2), (3.6, 4.4), 24.0, 41.0,
            Matrix.Translation((px, 0.0, 0.0)),
            mat_idx=MAT_ARMOR, bevel_w=0.30, segs=1, top_shift_xy=(-sx * 0.65, 0.0), uv_scale=0.045
        )
        # Upper tapered pylon spire (Z = 40.5..55.2)
        add_tapered_prism(
            bm, uv, (3.6, 4.3), (1.85, 2.65), 40.5, 55.2,
            Matrix.Translation((px - sx * 0.65, 0.0, 0.0)),
            mat_idx=MAT_ARMOR, bevel_w=0.22, segs=1, top_shift_xy=(-sx * 0.55, 0.0), uv_scale=0.05
        )
        # 3 Protruding Armored Sensor Collars wrapping each pylon!
        for z_col, cw, cd, x_sh in [(31.5, 5.1, 5.9, 0.30), (41.0, 4.2, 5.0, 0.65), (49.2, 3.1, 3.9, 0.95)]:
            add_beveled_box(
                bm, uv, (cw, cd, 1.35),
                Matrix.Translation((px - sx * x_sh, 0.0, z_col)),
                mat_idx=MAT_TRUSS, bevel_w=0.16, segs=1, uv_scale=0.07
            )
        # Vertical glowing electric-cyan emitter groove on outer face of each pylon!
        add_tapered_prism(
            bm, uv, (0.55, 1.15), (0.45, 0.72), 27.5, 52.5,
            Matrix.Translation((px + sx * 2.15, 0.0, 0.0)),
            mat_idx=MAT_GLOW, bevel_w=0.06, segs=1, top_shift_xy=(-sx * 1.95, 0.0), uv_scale=0.08
        )
        # Twin vertical armored power busbar pipes flanking fore & aft of each pylon
        for sy in (-1.0, 1.0):
            add_tube_along_path(
                bm, uv,
                [
                    Vector((px, sy * 3.15, 25.0)),
                    Vector((px - sx * 0.65, sy * 2.35, 41.0)),
                    Vector((px - sx * 1.10, sy * 1.60, 53.5)),
                ],
                [0.42, 0.36, 0.28], segs=24, mat_idx=MAT_TRUSS
            )
        # Sharp top Sith Eternal whip-blade antenna fin atop each pylon!
        add_tapered_prism(
            bm, uv, (1.1, 1.8), (0.28, 0.48), 54.8, 58.6,
            Matrix.Translation((px - sx * 1.20, 0.0, 0.0)),
            mat_idx=MAT_TRUSS, bevel_w=0.06, segs=1, uv_scale=0.10
        )

    # Multi-level Cross-Bracing Armored Bridge Decks & X-Truss Girders spanning between the Twin Pylons!
    truss_z_levels = [(28.0, 5.8), (35.5, 5.5), (43.0, 5.1), (50.2, 4.7)]
    for idx_t, (zt, half_span) in enumerate(truss_z_levels):
        # Horizontal bridge deck box
        add_beveled_box(bm, uv, (half_span * 2.0, 3.2 - idx_t * 0.35, 1.05), Matrix.Translation((0.0, 0.0, zt)), mat_idx=MAT_TRUSS, bevel_w=0.12, segs=1, uv_scale=0.08)
        if idx_t < len(truss_z_levels) - 1:
            z_next, hs_next = truss_z_levels[idx_t + 1]
            # Crisp front & rear X-bracing diagonal truss struts!
            for sy in (-1.0, 1.0):
                y_tr = sy * (1.25 - idx_t * 0.14)
                add_beam_between(bm, uv, Vector((-half_span, y_tr, zt)), Vector((hs_next, y_tr, z_next)), 0.42, 0.42, mat_idx=MAT_TRUSS, bevel_w=0.05)
                add_beam_between(bm, uv, Vector((half_span, y_tr, zt)), Vector((-hs_next, y_tr, z_next)), 0.42, 0.42, mat_idx=MAT_TRUSS, bevel_w=0.05)

    # -----------------------------------------------------------------------
    # 5. FOUR HIGH-DETAIL 32-SEGMENT PARABOLIC SENSOR DISH ARRAYS
    # -----------------------------------------------------------------------
    dish_mounts = [
        # (pos, rot_euler_deg, radius, depth)
        ((-8.8, -3.6, 35.5), (72.0, 0.0, -34.0), 3.6, 1.15),
        ((8.8,  -3.6, 35.5), (72.0, 0.0, 34.0),  3.6, 1.15),
        ((-7.6,  3.0, 45.2), (-68.0, 0.0, -24.0), 2.5, 0.85),
        ((7.6,   3.0, 45.2), (-68.0, 0.0, 24.0),  2.5, 0.85),
    ]
    for dpos, drot, drad, ddep in dish_mounts:
        d_xf = Matrix.Translation(dpos) @ Euler(tuple(math.radians(a) for a in drot), "XYZ").to_matrix().to_4x4()
        add_parabolic_dish(bm, uv, d_xf, radius=drad, depth=ddep, segs=32, mat_dish=MAT_TRUSS, mat_glow=MAT_GLOW)
        # Mounting boom arm connecting dish hub cleanly into pylon
        pylon_anchor = Vector((math.copysign(5.6, dpos[0]), 0.0, dpos[2] - 1.2))
        add_beam_between(bm, uv, pylon_anchor, Vector(dpos), 0.72, 0.72, mat_idx=MAT_TRUSS, bevel_w=0.08)

    # -----------------------------------------------------------------------
    # 6. CENTRAL ELECTRIC-CYAN NAVIGATION EMITTER SPINE & BEACON CROWN (Z = 26..58.5)
    # -----------------------------------------------------------------------
    # Central armored waveguide core suspended between the twin pylons
    add_revolved_profile(
        bm, uv,
        [(2.6, 26.0), (2.2, 34.0), (1.9, 44.0), (1.5, 52.0), (1.1, 56.0), (0.35, 58.2)],
        segs=24, mat_idx=MAT_TRUSS, cap_bot=True, cap_top=True, u_tiles=4.0, v_scale=0.06
    )
    # Blazing electric-cyan navigation transmitter cylinder segments visible between stacked emitter fins!
    add_revolved_profile(
        bm, uv,
        [(2.15, 29.0), (1.95, 39.0), (1.72, 49.0), (1.42, 54.8)],
        segs=24, mat_idx=MAT_GLOW, cap_bot=True, cap_top=True, u_tiles=4.0, v_scale=0.10
    )
    # 9 Stacked Beveled Octagonal Phased-Array Emitter Radiator Fins around central spine!
    for fi in range(9):
        zf = 30.2 + float(fi) * 2.75
        rf_out = 3.45 - float(fi) * 0.14
        add_annular_ring(bm, uv, 1.75, rf_out, zf - 0.36, zf + 0.36, segs=24, mat_idx=MAT_ARMOR, u_tiles=4.0)

    # Dramatic Sith Eternal Navigation Beacon Crown Orb & Prongs (Z = 53.5..58.4)
    add_uv_sphere_solid(bm, uv, (0.0, 0.0, 55.6), 1.85, segs=32, rings=16, mat_idx=MAT_GLOW)
    for pi in range(4):
        pa = math.radians(45.0 + pi * 90.0)
        rot_p = Matrix.Rotation(pa, 4, "Z")
        p_pts = [
            rot_p @ Vector((2.6, 0.0, 51.4)),
            rot_p @ Vector((3.2, 0.0, 54.2)),
            rot_p @ Vector((2.3, 0.0, 57.0)),
            rot_p @ Vector((1.2, 0.0, 58.4)),
        ]
        p_nrm = [
            (rot_p @ Vector((0.8, 0.0, 0.6))).normalized(),
            (rot_p @ Vector((1.0, 0.0, 0.0))).normalized(),
            (rot_p @ Vector((0.8, 0.0, -0.6))).normalized(),
            (rot_p @ Vector((0.6, 0.0, -0.8))).normalized(),
        ]
        add_curved_rib_strip(bm, uv, p_pts, p_nrm, [0.78, 0.68, 0.48, 0.28], [0.95, 0.85, 0.62, 0.35], mat_idx=MAT_ARMOR, uv_scale=0.12)

    obj = finalize_mesh_obj("SteadfastNavSpire_AAA", bm, mats, split_angle_deg=35.0)
    out_glb = os.path.join(repo_root, "assets", "env", "steadfast_nav_spire_aaa.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 7. Asset 4: Imperial Armored Void-Shield Dome & Heat-Sink Array
#    (imperial_void_shield_gen_aaa.glb)
#    Target: ~10-14k tris | Base Z=0 | Drop-in unit-radius scale (~2.12 x 1.76 x 1.40)
#    Built cleanly at 10x meters then scaled by 0.1 before finalization!
# ===========================================================================

def _add_kdy_geodesic_dome(bm, uv, center_xyz, radius, mat_armor, mat_dome, mat_emit):
    """
    Build an iconic Kuat Drive Yards (ISD Bridge Tower style) faceted geodesic shield projector dome:
    - 32-segment textured geodesic projector sphere
    - 8 raised beveled structural meridian ribs + 3 beveled latitude ring cages
    - Octagonal armored polar sensor hub & emitter spike
    - Armored octagonal neck collar with 8 diagonal brace struts & recessed cyan-blue base emitter ring
    """
    cx, cy, cz = center_xyz
    # 1. Heavy beveled octagonal armored neck pedestal beneath the dome (Z = cz - radius*1.38 .. cz - radius*0.72)
    neck_xf = Matrix.Translation((cx, cy, cz - radius * 1.45))
    neck_prof = [
        (radius * 0.88, 0.0),
        (radius * 0.86, radius * 0.22),
        (radius * 0.72, radius * 0.34),
        (radius * 0.66, radius * 0.56),
        (radius * 0.74, radius * 0.68),
        (radius * 0.68, radius * 0.82),
    ]
    add_revolved_profile(
        bm, uv, neck_prof, segs=24, mat_idx=mat_armor, xform=neck_xf,
        cap_bot=True, cap_top=True, u_tiles=4.0, v_scale=0.14, flute_n=8, flute_amp=0.04
    )
    # Recessed glowing cyan-blue shield-emitter collar ring at base of dome neck!
    add_annular_ring(
        bm, uv, radius * 0.64, radius * 0.75, cz - radius * 1.05, cz - radius * 0.88,
        segs=24, mat_idx=mat_emit, xform=Matrix.Translation((cx, cy, 0.0)), u_tiles=4.0
    )
    # 8 Angled Structural Strut Buttresses supporting the dome neck collar
    for bi in range(8):
        ba = (2.0 * math.pi * bi) / 8.0
        p0 = Vector((cx + math.cos(ba) * radius * 0.96, cy + math.sin(ba) * radius * 0.96, cz - radius * 1.42))
        p1 = Vector((cx + math.cos(ba) * radius * 0.72, cy + math.sin(ba) * radius * 0.72, cz - radius * 0.76))
        add_beam_between(bm, uv, p0, p1, 0.34, 0.38, mat_idx=mat_armor, bevel_w=0.05)

    # 2. Geodesic Projector Sphere (32 segs x 16 rings, textured with KDY triangular grid normal map)
    add_uv_sphere_solid(
        bm, uv, (cx, cy, cz), radius, segs=32, rings=16,
        mat_idx=mat_dome, u_tiles=2.0, v_tiles=1.0
    )

    # 3. 8 Raised Beveled Geodesic Meridian Frame Ribs wrapping the KDY projector dome!
    for mi in range(8):
        ma = (2.0 * math.pi * mi) / 8.0
        ca, sa = math.cos(ma), math.sin(ma)
        pts, nrms, ws, ds = [], [], [], []
        for k in range(11):
            phi = math.radians(-52.0 + 130.0 * (float(k) / 10.0))
            rr = radius + 0.08
            pts.append(Vector((cx + rr * math.cos(phi) * ca, cy + rr * math.cos(phi) * sa, cz + rr * math.sin(phi))))
            nrms.append(Vector((math.cos(phi) * ca, math.cos(phi) * sa, math.sin(phi))).normalized())
            ws.append(0.32 if (mi % 2 == 0) else 0.24)
            ds.append(0.28 if (mi % 2 == 0) else 0.22)
        add_curved_rib_strip(bm, uv, pts, nrms, ws, ds, mat_idx=mat_armor, uv_scale=0.16)

    # 4. 3 Raised Beveled Latitude Ring Cages (equatorial & +/-35 deg)
    for lat_d, rh, rt in [(-32.0, 0.30, 0.20), (0.0, 0.38, 0.25), (38.0, 0.28, 0.18)]:
        phi = math.radians(lat_d)
        r_lat = radius * math.cos(phi)
        z_lat = cz + radius * math.sin(phi)
        add_annular_ring(
            bm, uv, r_lat - 0.06, r_lat + rt, z_lat - rh * 0.5, z_lat + rh * 0.5,
            segs=32, mat_idx=mat_armor, xform=Matrix.Translation((cx, cy, 0.0)), u_tiles=6.0
        )

    # 5. Polar Cap Sensor Hub & Central Emitter Tip
    hub_xf = Matrix.Translation((cx, cy, cz + radius * 0.88))
    add_revolved_profile(
        bm, uv,
        [(radius * 0.34, 0.0), (radius * 0.30, 0.36), (radius * 0.16, 0.58), (radius * 0.05, 1.15)],
        segs=24, mat_idx=mat_armor, xform=hub_xf, cap_bot=True, cap_top=True, u_tiles=3.0, v_scale=0.22
    )
    add_annular_ring(
        bm, uv, radius * 0.17, radius * 0.25, cz + radius * 0.96, cz + radius * 1.04,
        segs=24, mat_idx=mat_emit, xform=Matrix.Translation((cx, cy, 0.0)), u_tiles=3.0
    )


def build_imperial_void_shield_gen_aaa(repo_root, imp_tex):
    clear_scene()
    MAT_ARMOR = 0
    MAT_DOME = 1
    MAT_EMIT = 2

    mats = [
        make_pbr_mat("Mat_ImpShield_Armor", imp_tex["armor_alb"], imp_tex["armor_nrm"], imp_tex["armor_orm"], nrm_strength=1.25),
        make_pbr_mat("Mat_ImpShield_KDYDome", imp_tex["dome_alb"], imp_tex["dome_nrm"], imp_tex["dome_orm"], nrm_strength=1.28),
        make_pbr_mat("Mat_ImpShield_CyanEmitter", imp_tex["emi_alb"], imp_tex["emi_nrm"], imp_tex["emi_orm"], imp_tex["emi_emi"], nrm_strength=1.05, emi_str=5.6),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    I4 = Matrix.Identity(4)

    # Build in clean 10x meters (X in [-10.5..10.5], Y in [-8.6..8.6], Z in [0..14.0])
    # then scale vertices by 0.1 before finalize so it matches cis_shield_generator.glb scale!

    # -----------------------------------------------------------------------
    # 1. HEAVY BEVELED GUNMETAL OCTAGONAL BUNKER PLINTH (Z = 0.0 .. 5.2)
    # -----------------------------------------------------------------------
    plinth_prof = [
        (9.6, 0.0),
        (9.6, 1.05),
        (9.0, 1.55),
        (8.6, 3.30),
        (7.8, 4.10),
        (7.4, 5.15),
    ]
    add_revolved_profile(
        bm, uv, plinth_prof, segs=8, mat_idx=MAT_ARMOR,
        cap_bot=True, cap_top=True, u_tiles=4.0, v_scale=0.08,
        phase_rad=math.pi / 8.0, scale_xy=(1.10, 0.88)
    )
    # Upper stepped armored mounting deck plate bridging both KDY dome bases
    add_tapered_prism(bm, uv, (16.4, 10.6), (14.6, 9.0), 4.6, 5.65, I4, mat_idx=MAT_ARMOR, bevel_w=0.32, segs=1, uv_scale=0.07)

    # 8 Heavy Sloped Armored Corner Buttress Piers reinforcing the octagonal bunker
    for bi in range(8):
        ba = (2.0 * math.pi * bi) / 8.0 + math.pi / 8.0
        rx, ry = math.cos(ba) * 9.5, math.sin(ba) * 7.6
        rot_b = Matrix.Translation((rx, ry, 0.0)) @ Matrix.Rotation(ba, 4, "Z")
        add_tapered_prism(
            bm, uv, (3.2, 2.2), (1.8, 1.5), 0.0, 4.85,
            rot_b, mat_idx=MAT_ARMOR, bevel_w=0.20, segs=1, top_shift_xy=(-0.95, 0.0), uv_scale=0.09
        )

    # -----------------------------------------------------------------------
    # 2. TWIN KDY-STYLE FACETED GEODESIC SHIELD PROJECTOR DOMES (ISD style!)
    # -----------------------------------------------------------------------
    for sx in (-1.0, 1.0):
        _add_kdy_geodesic_dome(bm, uv, (sx * 4.65, 0.0, 9.75), 3.35, MAT_ARMOR, MAT_DOME, MAT_EMIT)

    # -----------------------------------------------------------------------
    # 3. CENTRAL ARMORED CAPACITOR SPINE & RECESSED CYAN EMITTER STRIPS
    # -----------------------------------------------------------------------
    add_tapered_prism(bm, uv, (3.8, 7.6), (2.8, 5.8), 5.2, 11.4, I4, mat_idx=MAT_ARMOR, bevel_w=0.25, segs=1, uv_scale=0.08)
    # Recessed dorsal sensor crest & armored ridge cap
    add_tapered_prism(bm, uv, (2.2, 5.2), (1.2, 3.6), 11.2, 12.8, I4, mat_idx=MAT_ARMOR, bevel_w=0.18, segs=1, uv_scale=0.09)
    # Front & rear recessed glowing cyan-blue shield-emitter strips along central capacitor spine!
    for sy in (-1.0, 1.0):
        add_beveled_box(
            bm, uv, (1.45, 0.45, 4.4),
            Matrix.Translation((0.0, sy * 3.35, 8.35)),
            mat_idx=MAT_EMIT, bevel_w=0.06, segs=1, uv_scale=0.14
        )
        # Heavy beveled armor cheek shields framing each glowing emitter strip
        for sx in (-1.0, 1.0):
            add_beveled_box(
                bm, uv, (0.55, 0.82, 4.8),
                Matrix.Translation((sx * 1.05, sy * 3.35, 8.35)),
                mat_idx=MAT_ARMOR, bevel_w=0.08, segs=1, uv_scale=0.12
            )

    # Twin horizontal armored crossbar power conduits linking central spine into both KDY dome collars!
    for sy in (-1.0, 1.0):
        add_tube_along_path(
            bm, uv,
            [Vector((-4.4, sy * 1.45, 6.6)), Vector((0.0, sy * 1.85, 7.2)), Vector((4.4, sy * 1.45, 6.6))],
            0.46, segs=24, mat_idx=MAT_ARMOR
        )

    # -----------------------------------------------------------------------
    # 4. FOUR RADIATING HEAT-SINK LOUVER BANKS (Fore, Aft, Port, Starboard)
    # -----------------------------------------------------------------------
    louver_banks = [
        # (pos, rot_z_deg, bank_w, bank_d, n_fins)
        ((0.0, -7.8, 2.55), 0.0,   7.2, 2.2, 9),
        ((0.0,  7.8, 2.55), 180.0, 7.2, 2.2, 9),
        ((-9.8, 0.0, 2.55), -90.0, 5.4, 2.1, 7),
        ((9.8,  0.0, 2.55), 90.0,  5.4, 2.1, 7),
    ]
    for lpos, lrot, lw, ld, nf in louver_banks:
        l_xf = Matrix.Translation(lpos) @ Matrix.Rotation(math.radians(lrot), 4, "Z")
        # Beveled armored outer protective cowl box (top, bottom, left, right frames)
        add_beveled_box(bm, uv, (lw + 0.8, ld, 0.52), l_xf @ Matrix.Translation((0, 0, 1.72)), mat_idx=MAT_ARMOR, bevel_w=0.09, segs=1, uv_scale=0.10)
        add_beveled_box(bm, uv, (lw + 0.8, ld, 0.52), l_xf @ Matrix.Translation((0, 0, -1.72)), mat_idx=MAT_ARMOR, bevel_w=0.09, segs=1, uv_scale=0.10)
        for sx in (-1.0, 1.0):
            add_beveled_box(bm, uv, (0.52, ld, 3.6), l_xf @ Matrix.Translation((sx * (lw * 0.5 + 0.15), 0, 0)), mat_idx=MAT_ARMOR, bevel_w=0.08, segs=1, uv_scale=0.10)
        # Deep recessed glowing cyan-blue plasma exhaust baffle plate inside the louver bay
        add_beveled_box(bm, uv, (lw * 0.92, 0.32, 2.85), l_xf @ Matrix.Translation((0, ld * 0.24, 0)), mat_idx=MAT_EMIT, bevel_w=0.04, segs=1, uv_scale=0.15)
        # Crisp parallel radiating heat-sink cooling louver fins!
        for fi in range(nf):
            fx = -lw * 0.44 + (lw * 0.88) * (float(fi) / max(1.0, float(nf - 1)))
            add_beveled_box(
                bm, uv, (0.24, ld * 0.82, 2.95),
                l_xf @ Matrix.Translation((fx, -ld * 0.06, 0.0)),
                mat_idx=MAT_DOME if (fi % 2 == 0) else MAT_ARMOR, bevel_w=0.04, segs=1, uv_scale=0.12
            )

    # -----------------------------------------------------------------------
    # 5. ARMORED CONDUIT PIPES SNAKING FROM BUNKER PLINTH INTO DOME NECKS
    # -----------------------------------------------------------------------
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            pipe_pts = [
                Vector((sx * 7.8, sy * 4.6, 1.6)),
                Vector((sx * 8.2, sy * 4.2, 4.4)),
                Vector((sx * 6.8, sy * 2.8, 5.8)),
                Vector((sx * 5.2, sy * 1.9, 6.4)),
            ]
            add_tube_along_path(bm, uv, pipe_pts, 0.44, segs=24, mat_idx=MAT_ARMOR, uv_scale=0.18)
            # Bolted collar ring on pipe elbow
            add_uv_sphere_solid(bm, uv, pipe_pts[1], 0.56, segs=24, rings=10, mat_idx=MAT_DOME)

    # Scale cleanly by 0.1 to match exact cis_shield_generator.glb unit-radius convention!
    bmesh.ops.scale(bm, vec=(0.1, 0.1, 0.1), verts=bm.verts)

    obj = finalize_mesh_obj("ImperialVoidShieldGen_AAA", bm, mats, split_angle_deg=35.0)
    out_glb = os.path.join(repo_root, "assets", "env", "imperial_void_shield_gen_aaa.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 8. Asset 5: KOTOR Ancient Rakatan Solar Collector Pylon
#    (rakatan_solar_stabilizer_aaa.glb)
#    Target: ~10-14k tris | Centered Orbital Sculpt Z=-24..+27.5m | Span ~34m
# ===========================================================================

def build_rakatan_solar_stabilizer_aaa(repo_root, rak_tex):
    clear_scene()
    MAT_OBS = 0
    MAT_BRZ = 1
    MAT_SOL = 2

    mats = [
        make_pbr_mat("Mat_Rakatan_Obsidian", rak_tex["obs_alb"], rak_tex["obs_nrm"], rak_tex["obs_orm"], rak_tex["obs_emi"], nrm_strength=1.28, emi_str=3.8),
        make_pbr_mat("Mat_Rakatan_Bronze", rak_tex["brz_alb"], rak_tex["brz_nrm"], rak_tex["brz_orm"], nrm_strength=1.22),
        make_pbr_mat("Mat_Rakatan_SolarPlasma", rak_tex["sol_alb"], rak_tex["sol_nrm"], rak_tex["sol_orm"], rak_tex["sol_emi"], nrm_strength=0.95, emi_str=6.8),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # -----------------------------------------------------------------------
    # 1. CENTRAL VERTICAL MOLTEN-GOLD PLASMA SIPHON CORE (Z = -18.5 .. +21.0)
    # -----------------------------------------------------------------------
    core_prof = [
        (1.6, -18.5),
        (2.8, -14.0),
        (3.4, -7.0),
        (4.0, 0.0),
        (3.5, 8.0),
        (2.9, 15.5),
        (1.8, 21.0),
    ]
    add_revolved_profile(
        bm, uv, core_prof, segs=36, mat_idx=MAT_SOL,
        cap_bot=True, cap_top=True, u_tiles=4.0, v_scale=0.05
    )

    # 12 Curved Beveled Armored Containment Louvers framing the blazing molten core!
    for li in range(12):
        la = (2.0 * math.pi * li) / 12.0
        ca, sa = math.cos(la), math.sin(la)
        l_pts, l_nrm, l_w, l_d = [], [], [], []
        for k in range(11):
            t = float(k) / 10.0
            z_k = -16.5 + 34.5 * t
            # Bulges gracefully around equator following plasma siphon pinch profile
            r_k = 3.9 + 1.55 * math.sin(t * math.pi)
            l_pts.append(Vector((r_k * ca, r_k * sa, z_k)))
            l_nrm.append(Vector((ca, sa, 0.0)))
            l_w.append(0.95 if (li % 3 == 0) else 0.62)
            l_d.append(1.15 if (li % 3 == 0) else 0.78)
        add_curved_rib_strip(
            bm, uv, l_pts, l_nrm, l_w, l_d,
            mat_idx=MAT_BRZ if (li % 3 == 0) else MAT_OBS, uv_scale=0.06
        )

    # -----------------------------------------------------------------------
    # 2. STEPPED DARK-OBSIDIAN & WEATHERED-BRONZE MONUMENTAL CORE TIERS
    #    With Glowing Golden Energy Rings Carved Deeply Into the Masonry!
    # -----------------------------------------------------------------------
    tier_specs = [
        # (z_center, r_outer, height, bronze_trim)
        (-13.5, 6.4, 5.2, True),   # Lower Solar Anchor Bastion
        (0.0,   7.8, 7.6, True),   # Central Equatorial Monolith Stabilizer Ring
        (13.8,  6.2, 5.0, True),   # Upper Focusing Crown Bastion
    ]
    for zc, ro, th, _ in tier_specs:
        # Stepped ziggurat dark obsidian core ring (12-fold fluted ancient masonry)
        t_prof = [
            (ro * 0.62, zc - th * 0.56),
            (ro * 0.88, zc - th * 0.42),
            (ro * 1.00, zc - th * 0.24),
            (ro * 0.92, zc - th * 0.14),  # Carved groove rebate for golden energy ring!
            (ro * 0.92, zc + th * 0.14),
            (ro * 1.00, zc + th * 0.24),
            (ro * 0.86, zc + th * 0.44),
            (ro * 0.60, zc + th * 0.56),
        ]
        add_revolved_profile(
            bm, uv, t_prof, segs=36, mat_idx=MAT_OBS,
            cap_bot=True, cap_top=True, u_tiles=6.0, v_scale=0.06, flute_n=8, flute_amp=0.045
        )
        # Glowing Molten-Gold Carved Energy Ring seated right inside the recessed masonry groove!
        add_annular_ring(
            bm, uv, ro * 0.84, ro * 0.96, zc - th * 0.13, zc + th * 0.13,
            segs=36, mat_idx=MAT_SOL, u_tiles=6.0
        )
        # Weathered-Bronze stepped chamfer trim bands framing the energy ring above & below
        add_annular_ring(
            bm, uv, ro * 0.88, ro * 1.04, zc + th * 0.16, zc + th * 0.28,
            segs=36, mat_idx=MAT_BRZ, u_tiles=6.0
        )
        add_annular_ring(
            bm, uv, ro * 0.88, ro * 1.04, zc - th * 0.28, zc - th * 0.16,
            segs=36, mat_idx=MAT_BRZ, u_tiles=6.0
        )
        # 8 Chiseled Geometric Rakatan Bronze Relief Pilaster Ribs around each monolith bastion!
        for pi in range(8):
            pa = (2.0 * math.pi * pi) / 8.0 + math.pi / 8.0
            rot_p = Matrix.Rotation(pa, 4, "Z")
            add_tapered_prism(
                bm, uv, (1.65, 1.35), (1.10, 0.95), zc - th * 0.48, zc + th * 0.48,
                rot_p @ Matrix.Translation((ro * 0.96, 0.0, 0.0)),
                mat_idx=MAT_BRZ, bevel_w=0.14, segs=1, uv_scale=0.09
            )

    # -----------------------------------------------------------------------
    # 3. FOUR SWEEPING CURVED RAKATAN SOLAR COLLECTOR FINS / SCYTHE BLADES
    #    Iconic Star Forge curved crescent spires arcing outward to R = 16.5m!
    # -----------------------------------------------------------------------
    for fi in range(4):
        fa = (math.pi * 0.5) * fi
        ca, sa = math.cos(fa), math.sin(fa)
        rot_f = Matrix.Rotation(fa, 4, "Z")

        # Main sweeping dark-obsidian scythe fin blade (15 curved stations from Z=-21 to Z=+24)
        fin_pts, fin_nrm, fin_w, fin_d = [], [], [], []
        n_f = 15
        for k in range(n_f):
            t = float(k) / float(n_f - 1)
            # Sweeping crescent profile: curves inward at top & bottom tips, arches wide at center!
            z_k = -20.8 + 44.6 * t
            arch = math.sin(t * math.pi)
            r_k = 6.2 + 10.4 * (arch ** 0.72) + 1.4 * math.sin(t * math.pi * 2.0) * 0.25
            fin_pts.append(Vector((r_k * ca, r_k * sa, z_k)))
            fin_nrm.append(Vector((ca, sa, 0.0)))
            fin_w.append(1.15 + 1.85 * arch)
            fin_d.append(1.45 + 3.25 * arch)
        add_curved_rib_strip(bm, uv, fin_pts, fin_nrm, fin_w, fin_d, mat_idx=MAT_OBS, uv_scale=0.045)

        # Stepped weathered-bronze outer armored spine crest hugging the outside of the curved blade!
        sp_pts, sp_nrm, sp_w, sp_d = [], [], [], []
        for k in range(1, n_f - 1):
            t = float(k) / float(n_f - 1)
            z_k = -20.8 + 44.6 * t
            arch = math.sin(t * math.pi)
            r_k = 6.2 + 10.4 * (arch ** 0.72) + (0.85 + 1.55 * arch)
            sp_pts.append(Vector((r_k * ca, r_k * sa, z_k)))
            sp_nrm.append(Vector((ca, sa, 0.0)))
            sp_w.append(0.75 + 0.95 * arch)
            sp_d.append(0.85 + 0.95 * arch)
        add_curved_rib_strip(bm, uv, sp_pts, sp_nrm, sp_w, sp_d, mat_idx=MAT_BRZ, uv_scale=0.06)

        # Glowing Molten-Gold Solar Collector Channel inlaid along the inner concave edge facing the core!
        gl_pts, gl_nrm, gl_w, gl_d = [], [], [], []
        for k in range(2, n_f - 2):
            t = float(k) / float(n_f - 1)
            z_k = -20.8 + 44.6 * t
            arch = math.sin(t * math.pi)
            r_k = 6.2 + 10.4 * (arch ** 0.72) - (0.75 + 1.35 * arch)
            gl_pts.append(Vector((r_k * ca, r_k * sa, z_k)))
            gl_nrm.append(Vector((-ca, -sa, 0.0)))
            gl_w.append(0.55 + 0.45 * arch)
            gl_d.append(0.55)
        add_curved_rib_strip(bm, uv, gl_pts, gl_nrm, gl_w, gl_d, mat_idx=MAT_SOL, uv_scale=0.07)

        # 3 Heavy Stepped Bronze Radial Cantilever Arms locking the curved collector fin into the core tiers!
        arm_specs = [
            (Vector((5.8, 0.0, -13.5)), Vector((11.6, 0.0, -12.0)), 1.55, 1.95),
            (Vector((6.8, 0.0, 0.0)),   Vector((15.4, 0.0, 0.5)),   1.85, 2.45),
            (Vector((5.6, 0.0, 13.8)),  Vector((11.8, 0.0, 14.5)),  1.50, 1.85),
        ]
        for p0_l, p1_l, aw, at in arm_specs:
            add_beam_between(bm, uv, rot_f @ p0_l, rot_f @ p1_l, aw, at, mat_idx=MAT_BRZ, bevel_w=0.16)
        # Diagonal secondary struts forming triangular Rakatan truss arches
        add_beam_between(bm, uv, rot_f @ Vector((6.6, 0.0, 2.8)), rot_f @ Vector((12.4, 0.0, 12.2)), 0.95, 1.15, mat_idx=MAT_OBS, bevel_w=0.10)
        add_beam_between(bm, uv, rot_f @ Vector((6.6, 0.0, -2.8)), rot_f @ Vector((12.4, 0.0, -10.8)), 0.95, 1.15, mat_idx=MAT_OBS, bevel_w=0.10)

    # -----------------------------------------------------------------------
    # 4. UPPER OBELISK CROWN SPIRE (Z = +18 .. +27.5) & LOWER INTAKE FINIAL (Z = -24 .. -16)
    # -----------------------------------------------------------------------
    # Upper stepped obsidian-bronze crown pedestal
    add_revolved_profile(
        bm, uv,
        [(5.2, 16.5), (4.6, 19.2), (3.6, 20.6), (3.8, 21.6), (2.4, 22.8), (1.4, 23.6)],
        segs=24, mat_idx=MAT_OBS, cap_bot=True, cap_top=True, u_tiles=4.0, v_scale=0.07, flute_n=8, flute_amp=0.05
    )
    # Blazing Molten-Gold Solar Focal Sphere suspended inside 4 inward-curving bronze claw prongs!
    add_uv_sphere_solid(bm, uv, (0.0, 0.0, 24.8), 2.15, segs=32, rings=16, mat_idx=MAT_SOL)
    for ci in range(4):
        ca = math.radians(45.0 + ci * 90.0)
        rc = Matrix.Rotation(ca, 4, "Z")
        c_pts = [
            rc @ Vector((4.2, 0.0, 19.5)),
            rc @ Vector((4.8, 0.0, 23.2)),
            rc @ Vector((3.4, 0.0, 26.2)),
            rc @ Vector((1.6, 0.0, 27.6)),
        ]
        c_nrm = [
            (rc @ Vector((0.85, 0.0, 0.52))).normalized(),
            (rc @ Vector((1.0, 0.0, 0.0))).normalized(),
            (rc @ Vector((0.75, 0.0, -0.66))).normalized(),
            (rc @ Vector((0.55, 0.0, -0.83))).normalized(),
        ]
        add_curved_rib_strip(bm, uv, c_pts, c_nrm, [1.15, 0.95, 0.65, 0.32], [1.25, 1.05, 0.72, 0.38], mat_idx=MAT_BRZ, uv_scale=0.09)

    # Lower tapered fluted obsidian-bronze solar siphon intake funnel (Z = -24.0 .. -16.0)
    add_revolved_profile(
        bm, uv,
        [(1.2, -24.0), (2.6, -21.8), (3.9, -19.2), (5.2, -16.4)],
        segs=24, mat_idx=MAT_OBS, cap_bot=True, cap_top=True, u_tiles=4.0, v_scale=0.07, flute_n=8, flute_amp=0.05
    )
    add_annular_ring(bm, uv, 1.8, 3.0, -22.2, -21.2, segs=24, mat_idx=MAT_SOL, u_tiles=4.0)
    for ci in range(4):
        ca = math.radians(45.0 + ci * 90.0)
        rc = Matrix.Rotation(ca, 4, "Z")
        c_pts = [
            rc @ Vector((4.6, 0.0, -16.5)),
            rc @ Vector((5.2, 0.0, -19.8)),
            rc @ Vector((3.6, 0.0, -22.6)),
            rc @ Vector((2.2, 0.0, -24.2)),
        ]
        c_nrm = [
            (rc @ Vector((0.85, 0.0, -0.52))).normalized(),
            (rc @ Vector((1.0, 0.0, 0.0))).normalized(),
            (rc @ Vector((0.75, 0.0, 0.66))).normalized(),
            (rc @ Vector((0.55, 0.0, 0.83))).normalized(),
        ]
        add_curved_rib_strip(bm, uv, c_pts, c_nrm, [1.10, 0.90, 0.62, 0.34], [1.20, 0.98, 0.68, 0.38], mat_idx=MAT_BRZ, uv_scale=0.09)

    obj = finalize_mesh_obj("RakatanSolarStabilizer_AAA", bm, mats, split_angle_deg=38.0)
    out_glb = os.path.join(repo_root, "assets", "env", "rakatan_solar_stabilizer_aaa.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 9. Mesh Finalization, glTF 2.0 Export & Binary GLB Inspector
# ===========================================================================

def finalize_mesh_obj(name, bm, mats, split_angle_deg=35.0):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)
    if split_angle_deg > 0.0:
        mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        mod.use_edge_angle = True
        mod.split_angle = math.radians(split_angle_deg)
        mod.use_edge_sharp = True
    return obj


def export_glb_and_inspect(objs, out_glb):
    if not isinstance(objs, (list, tuple)):
        objs = [objs]
    os.makedirs(os.path.dirname(out_glb), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]

    bpy.ops.export_scene.gltf(
        filepath=out_glb,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_jpeg_quality=88,
    )

    with open(out_glb, "rb") as f:
        magic, ver, length = struct.unpack("<4sII", f.read(12))
        jlen, jtype = struct.unpack("<II", f.read(8))
        gltf = json.loads(f.read(jlen).decode("utf-8"))

    accessors = gltf.get("accessors", [])
    meshes = gltf.get("meshes", [])
    images = gltf.get("images", [])
    materials = gltf.get("materials", [])
    total_tris = 0
    gmin = [1e9, 1e9, 1e9]
    gmax = [-1e9, -1e9, -1e9]
    for m in meshes:
        for prim in m.get("primitives", []):
            if "indices" in prim:
                total_tris += accessors[prim["indices"]]["count"] // 3
            else:
                total_tris += accessors[prim["attributes"]["POSITION"]]["count"] // 3
            pa = accessors[prim["attributes"]["POSITION"]]
            pmin = pa.get("min", [0, 0, 0])
            pmax = pa.get("max", [0, 0, 0])
            for k in range(3):
                gmin[k] = min(gmin[k], pmin[k])
                gmax[k] = max(gmax[k], pmax[k])

    size_bytes = os.path.getsize(out_glb)
    size_mb = size_bytes / (1024.0 * 1024.0)
    stats = {
        "name": os.path.basename(out_glb),
        "path": out_glb,
        "meshes": len(meshes),
        "primitives": sum(len(m.get("primitives", [])) for m in meshes),
        "tris": total_tris,
        "images": len(images),
        "materials": [m.get("name", "") for m in materials],
        "size_bytes": size_bytes,
        "size_mb": round(size_mb, 2),
        "bbox_min": [round(v, 3) for v in gmin],
        "bbox_max": [round(v, 3) for v in gmax],
        "bbox_size": [round(gmax[k] - gmin[k], 3) for k in range(3)],
    }
    print(
        f"EXPORTED {stats['name']}: tris={stats['tris']:,}, mats={len(materials)}, "
        f"imgs={stats['images']}, size={stats['size_mb']:.2f} MB, "
        f"Godot_BBox_min={stats['bbox_min']}, max={stats['bbox_max']}, size={stats['bbox_size']}"
    )
    return stats


# ===========================================================================
# 10. 10-Panel (2x5) High-Resolution Studio Verification Contact Sheet Renderer
#     Re-imports every exported GLB fresh into Blender 5.3 EEVEE!
# ===========================================================================

def _setup_studio_lighting(sky_col, key_col, key_e, fill_col, fill_e, rim_col, rim_e, ground_size=0.0, ground_col=(0.14, 0.16, 0.19)):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 960
    scene.render.resolution_y = 540
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.15

    world = bpy.data.worlds.new("CenterpieceStudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (sky_col[0], sky_col[1], sky_col[2], 1.0)
        bg.inputs["Strength"].default_value = 0.85

    def add_sun(name, rot_deg, energy, col):
        ldata = bpy.data.lights.new(name, type="SUN")
        ldata.energy = energy
        ldata.color = col
        ldata.angle = math.radians(2.5)
        lobj = bpy.data.objects.new(name, ldata)
        lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lobj)

    add_sun("KeySun",  (42, 0, -40), key_e,  key_col)
    add_sun("FillSun", (62, 0, 125), fill_e, fill_col)
    add_sun("RimSun",  (110, 0, 48), rim_e,  rim_col)

    if ground_size > 0.0:
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=ground_size)
        for v in bm.verts:
            v.co.z = 0.0
        me = bpy.data.meshes.new("StudioFloor")
        bm.to_mesh(me)
        bm.free()
        mat_g = bpy.data.materials.new("StudioFloorMat")
        mat_g.use_nodes = True
        bsdf = mat_g.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (ground_col[0], ground_col[1], ground_col[2], 1.0)
        bsdf.inputs["Roughness"].default_value = 0.72
        bsdf.inputs["Metallic"].default_value = 0.25
        me.materials.append(mat_g)
        gobj = bpy.data.objects.new("StudioFloor", me)
        bpy.context.collection.objects.link(gobj)


def render_centerpieces_studio_sheet(all_stats, studio_out, tmp_dir):
    os.makedirs(tmp_dir, exist_ok=True)
    os.makedirs(os.path.dirname(studio_out), exist_ok=True)

    # Each row = 1 asset: [Left: Hero 3/4 Full Silhouette, Right: Intimate Architectural & Emissive Close-Up]
    # Note: glTF re-import restores Blender Z-up coordinates cleanly!
    cc = all_stats["cloud_city"]
    ts = all_stats["tibanna_silo"]
    sn = all_stats["steadfast_nav"]
    iv = all_stats["imperial_shield"]
    rk = all_stats["rakatan_stab"]

    panel_specs = [
        # Row 1: Cloud City AAA
        (
            f"1A. CLOUD CITY AAA HERO ({cc['tris']:,}t | {cc['size_mb']:.2f} MB | Full Silhouette + Weather-Vane)",
            cc["path"],
            (315.0, -345.0, 52.0), (0.0, 0.0, -48.0), 42.0,
            ((0.18, 0.22, 0.30), (1.00, 0.86, 0.68), 3.6, (0.62, 0.78, 0.98), 1.5, (1.00, 0.76, 0.50), 1.4, 0.0, (0, 0, 0)),
        ),
        (
            "1B. CLOUD CITY CLOSE-UP: PROMENADE DOME, ADMIN SPIRE, PLATFORM 327 & AMBER WINDOWS",
            cc["path"],
            (168.0, -172.0, 82.0), (22.0, -14.0, 24.0), 46.0,
            ((0.18, 0.22, 0.30), (1.00, 0.86, 0.68), 3.6, (0.62, 0.78, 0.98), 1.5, (1.00, 0.76, 0.50), 1.4, 0.0, (0, 0, 0)),
        ),
        # Row 2: Tibanna Silo AAA
        (
            f"2A. TIBANNA SILO AAA HERO ({ts['tris']:,}t | {ts['size_mb']:.2f} MB | Base Y=0)",
            ts["path"],
            (38.0, -44.0, 24.0), (0.0, 0.0, 16.5), 44.0,
            ((0.16, 0.22, 0.30), (1.00, 0.95, 0.86), 3.4, (0.66, 0.84, 1.00), 1.6, (0.95, 0.82, 0.64), 1.3, 180.0, (0.14, 0.16, 0.19)),
        ),
        (
            "2B. TIBANNA SILO CLOSE-UP: GEODESIC RIBS, CYAN PLASMA GAUGE SLITS & CRYO-MANIFOLD",
            ts["path"],
            (21.0, -25.0, 22.5), (0.0, 0.0, 18.8), 48.0,
            ((0.16, 0.22, 0.30), (1.00, 0.95, 0.86), 3.4, (0.66, 0.84, 1.00), 1.6, (0.95, 0.82, 0.64), 1.3, 180.0, (0.14, 0.16, 0.19)),
        ),
        # Row 3: Steadfast Nav Spire AAA
        (
            f"3A. STEADFAST NAV SPIRE AAA HERO ({sn['tris']:,}t | {sn['size_mb']:.2f} MB | Base Y=0)",
            sn["path"],
            (58.0, -76.0, 38.0), (0.0, 0.0, 28.5), 42.0,
            ((0.08, 0.11, 0.17), (0.86, 0.93, 1.00), 3.6, (0.48, 0.72, 1.00), 1.9, (0.72, 0.90, 1.00), 1.6, 260.0, (0.10, 0.12, 0.15)),
        ),
        (
            "3B. STEADFAST CLOSE-UP: TWIN PYLONS, PARABOLIC DISHES, TRUSSES & CYAN BEACON CROWN",
            sn["path"],
            (29.0, -40.0, 44.0), (0.0, 0.0, 41.0), 46.0,
            ((0.08, 0.11, 0.17), (0.86, 0.93, 1.00), 3.6, (0.48, 0.72, 1.00), 1.9, (0.72, 0.90, 1.00), 1.6, 260.0, (0.10, 0.12, 0.15)),
        ),
        # Row 4: Imperial Void Shield Gen AAA (unit-radius scale ~2.12 wide x 1.40 tall)
        (
            f"4A. IMPERIAL VOID SHIELD GEN AAA HERO ({iv['tris']:,}t | {iv['size_mb']:.2f} MB | Unit-Radius Y=0)",
            iv["path"],
            (2.45, -3.25, 1.62), (0.0, 0.0, 0.68), 44.0,
            ((0.10, 0.14, 0.20), (0.94, 0.96, 1.00), 3.6, (0.58, 0.78, 0.98), 1.8, (0.80, 0.90, 1.00), 1.5, 14.0, (0.12, 0.14, 0.17)),
        ),
        (
            "4B. IMPERIAL SHIELD GEN CLOSE-UP: TWIN KDY GEODESIC DOMES, LOUVERS & CYAN EMITTERS",
            iv["path"],
            (1.38, -2.05, 1.24), (0.0, 0.0, 0.78), 48.0,
            ((0.10, 0.14, 0.20), (0.94, 0.96, 1.00), 3.6, (0.58, 0.78, 0.98), 1.8, (0.80, 0.90, 1.00), 1.5, 14.0, (0.12, 0.14, 0.17)),
        ),
        # Row 5: Rakatan Solar Stabilizer AAA (Orbital Z=-24..+27.5)
        (
            f"5A. RAKATAN SOLAR STABILIZER AAA HERO ({rk['tris']:,}t | {rk['size_mb']:.2f} MB | Orbital 360 Sculpt)",
            rk["path"],
            (52.0, -64.0, 18.0), (0.0, 0.0, 1.5), 42.0,
            ((0.08, 0.07, 0.10), (1.00, 0.88, 0.68), 3.8, (0.70, 0.76, 0.96), 1.6, (1.00, 0.74, 0.36), 1.8, 0.0, (0, 0, 0)),
        ),
        (
            "5B. RAKATAN STABILIZER CLOSE-UP: CURVED COLLECTOR FINS, BRONZE RELIEF & MOLTEN CORE",
            rk["path"],
            (27.0, -33.0, 14.0), (0.0, 0.0, 6.5), 48.0,
            ((0.08, 0.07, 0.10), (1.00, 0.88, 0.68), 3.8, (0.70, 0.76, 0.96), 1.6, (1.00, 0.74, 0.36), 1.8, 0.0, (0, 0, 0)),
        ),
    ]

    rendered = []
    for idx, (label, glb_p, cam_pos, target, lens, light_cfg) in enumerate(panel_specs):
        clear_scene()
        bpy.ops.import_scene.gltf(filepath=glb_p)
        _setup_studio_lighting(*light_cfg)

        scene = bpy.context.scene
        cam_d = bpy.data.cameras.new("StudioCam")
        cam_d.clip_start = 0.05
        cam_d.clip_end = 5000.0
        cam_d.lens = lens
        cam_o = bpy.data.objects.new("StudioCam", cam_d)
        bpy.context.collection.objects.link(cam_o)
        scene.camera = cam_o

        cam_o.location = Vector(cam_pos)
        cam_o.rotation_euler = (Vector(target) - Vector(cam_pos)).to_track_quat("-Z", "Y").to_euler()
        png_p = os.path.join(tmp_dir, f"centerpiece_panel_{idx:02d}.png")
        scene.render.filepath = png_p
        bpy.ops.render.render(write_still=True)
        rendered.append((label, png_p))

    tile_w, tile_h = 960, 540
    cols, rows = 2, 5
    hdr_h = 54
    sheet = Image.new("RGB", (tile_w * cols, tile_h * rows + hdr_h), (12, 16, 22))
    draw = ImageDraw.Draw(sheet)
    try:
        font_hdr = ImageFont.truetype("arial.ttf", 22)
        font_lbl = ImageFont.truetype("arial.ttf", 16)
    except Exception:
        font_hdr = ImageFont.load_default()
        font_lbl = ImageFont.load_default()

    total_tris = sum(all_stats[k]["tris"] for k in all_stats)
    total_mb = sum(all_stats[k]["size_mb"] for k in all_stats)
    hdr_txt = (
        f"OMEGA SQUADRONS v0.24.0 FILM-REFERENCE AAA CENTERPIECES (5 GLBs)  |  "
        f"Total: {total_tris:,} tris, {total_mb:.2f} MB  |  Re-Imported Blender 5.3 EEVEE Studio Verification"
    )
    draw.rectangle([0, 0, sheet.width, hdr_h], fill=(10, 16, 24))
    draw.text((18, 15), hdr_txt, fill=(230, 244, 255), font=font_hdr)

    for idx, (lbl, png_p) in enumerate(rendered):
        r = idx // cols
        c = idx % cols
        im = Image.open(png_p).convert("RGB").resize((tile_w, tile_h), Image.LANCZOS)
        x0 = c * tile_w
        y0 = hdr_h + r * tile_h
        sheet.paste(im, (x0, y0))
        draw.rectangle([x0, y0, x0 + tile_w, y0 + 30], fill=(10, 15, 22))
        draw.text((x0 + 10, y0 + 6), lbl, fill=(230, 244, 255), font=font_lbl)
        draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + tile_h - 1], outline=(58, 86, 112), width=2)

    sheet.save(studio_out, format="PNG", optimize=True)
    print(f"RENDERED 10-PANEL STUDIO CONTACT SHEET: {studio_out} ({sheet.width}x{sheet.height})")


def main():
    repo_root, studio_out, skip_render, only_assets = parse_args()
    tmp_dir = os.path.join(repo_root, "tools", "_tmp_centerpieces_v0240")
    os.makedirs(tmp_dir, exist_ok=True)

    all_stats = {}

    if only_assets is None or "cloud_city" in only_assets:
        cc_tex = generate_cloud_city_textures(os.path.join(tmp_dir, "tex_cloud_city"))
        all_stats["cloud_city"] = build_cloud_city_aaa(repo_root, cc_tex)

    if only_assets is None or "tibanna_silo" in only_assets:
        tib_tex = generate_tibanna_silo_textures(os.path.join(tmp_dir, "tex_tibanna_silo"))
        all_stats["tibanna_silo"] = build_tibanna_silo_aaa(repo_root, tib_tex)

    if only_assets is None or "steadfast_nav" in only_assets:
        sf_tex = generate_steadfast_textures(os.path.join(tmp_dir, "tex_steadfast"))
        all_stats["steadfast_nav"] = build_steadfast_nav_spire_aaa(repo_root, sf_tex)

    if only_assets is None or "imperial_shield" in only_assets:
        imp_tex = generate_imp_shield_textures(os.path.join(tmp_dir, "tex_imp_shield"))
        all_stats["imperial_shield"] = build_imperial_void_shield_gen_aaa(repo_root, imp_tex)

    if only_assets is None or "rakatan_stab" in only_assets:
        rak_tex = generate_rakatan_textures(os.path.join(tmp_dir, "tex_rakatan"))
        all_stats["rakatan_stab"] = build_rakatan_solar_stabilizer_aaa(repo_root, rak_tex)

    if not skip_render and len(all_stats) == 5:
        render_centerpieces_studio_sheet(all_stats, studio_out, os.path.join(tmp_dir, "renders"))

    summary_json = os.path.splitext(studio_out)[0] + "_stats.json"
    os.makedirs(os.path.dirname(summary_json), exist_ok=True)
    with open(summary_json, "w", encoding="utf-8") as f:
        json.dump(all_stats, f, indent=2)

    if os.path.isdir(tmp_dir):
        shutil.rmtree(tmp_dir, ignore_errors=True)
    print("CENTERPIECES_V0240_AAA_OK")


if __name__ == "__main__":
    main()
