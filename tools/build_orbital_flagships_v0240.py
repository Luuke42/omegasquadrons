#!/usr/bin/env python3
"""
Build 7 True Film-Miniature Accuracy Orbital Capital Ships & Death Star Kit Assets
for Omega Squadrons (v0.24.1 Film-Reference Rebuild).

Exports packed 2K/1K PBR GLB assets (glTF 2.0, Y-up, standard starship nose toward -Z):
  1. assets/env/ds_exhaust_port_aaa.glb   (12k-20k tris, <=3.5 MB, Ep IV ILM Trench Terminus & Deep Bore)
  2. assets/env/ds_trench_greeble_aaa.glb (3.5k-5.5k tris, <=1.5 MB, strictly inside [-0.5, +0.5]^3)
  3. assets/env/ds_catwalk_truss_aaa.glb  (4k-6k tris, <=1.5 MB, 96.0m heavy Imperial overhead span)
  4. assets/env/mc80_liberty_aaa.glb      (28k-38k tris, <=4.0 MB, Ep VI Mon Calamari Liberty, nose -Z)
  5. assets/env/interdictor_aaa.glb       (28k-36k tris, <=4.5 MB, 6 exact nodes: Interdictor_Hull, Sub_Bridge, Sub_GravWell_1..4)
  6. assets/env/supremacy_mega_aaa.glb    (32k-44k tris, <=6.5 MB, Ep VIII razor-thin 560m Supremacy, nose -Z)
  7. assets/env/vong_worldship_aaa.glb    (30k-40k tris, <=3.5 MB, NJO Yuuzhan Vong Yorik-Coral Worldship, nose -Z)

Re-imports every exported GLB fresh into Blender 5.3 EEVEE (AgX, dark space-navy backdrop)
and renders a 12-panel (4x3) verification contact sheet.

Strictly 7-bit ASCII. Requires Blender 5.3+ (bundled numpy & PIL).
"""

import json
import math
import os
import shutil
import struct
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Euler, Matrix, Vector
from PIL import Image, ImageDraw, ImageFont


DEFAULT_SHEET_OUT = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0241_orbital_flagships_sheet.png"
)

ALL_ASSETS = [
    "ds_exhaust_port",
    "ds_trench_greeble",
    "ds_catwalk_truss",
    "mc80_liberty",
    "interdictor",
    "supremacy_mega",
    "vong_worldship",
]


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    sheet_out = DEFAULT_SHEET_OUT
    only_set = None
    skip_render = False
    i = 0
    while i < len(argv):
        if argv[i] == "--out-root" and i + 1 < len(argv):
            repo_root = os.path.abspath(argv[i + 1])
            i += 2
        elif argv[i] == "--sheet-out" and i + 1 < len(argv):
            sheet_out = os.path.abspath(argv[i + 1])
            i += 2
        elif argv[i] == "--only" and i + 1 < len(argv):
            only_set = {x.strip() for x in argv[i + 1].split(",") if x.strip()}
            i += 2
        elif argv[i] == "--skip-render":
            skip_render = True
            i += 1
        else:
            i += 1
    return repo_root, sheet_out, only_set, skip_render


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ===========================================================================
# 1. Procedural Vectorized 2K/1K PBR Texture Synthesis Engine (NumPy + PIL)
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


def _fbm_tileable(size, base_period=4, octaves=5, seed=11, persistence=0.52):
    out = np.zeros((size, size), dtype=np.float32)
    amp = 0.5
    tot = 0.0
    p = base_period
    for o in range(octaves):
        out += amp * _tileable_noise(size, p, seed + o * 31)
        tot += amp
        amp *= persistence
        p = min(size // 2, p * 2)
    return np.clip(out / max(1e-6, tot), 0.0, 1.0)


def _ridged_tileable(size, base_period=6, octaves=5, seed=71):
    out = np.zeros((size, size), dtype=np.float32)
    amp = 0.55
    tot = 0.0
    p = base_period
    for o in range(octaves):
        n = _tileable_noise(size, p, seed + o * 43)
        r = 1.0 - np.abs(n * 2.0 - 1.0)
        out += amp * (r * r)
        tot += amp
        amp *= 0.52
        p = min(size // 2, p * 2)
    return np.clip(out / max(1e-6, tot), 0.0, 1.0)


def _height_to_normal(height_map, strength=3.4):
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


def _save_jpg(arr_u8, path, quality=85):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(arr_u8, mode="RGB").save(path, format="JPEG", quality=quality, optimize=True)


def _build_aztek_grid(size, seed=1977, row_range=(48, 128), col_range=(56, 156), hatch_prob=0.34, micro_grid=True):
    """Generates ILM-style multi-layered Aztek starship hull paneling with subtle tone contrast."""
    S = size
    rng = np.random.default_rng(seed)
    seam = np.zeros((S, S), dtype=np.float32)
    bevel = np.zeros((S, S), dtype=np.float32)
    pvar = np.zeros((S, S), dtype=np.float32)
    pheight = np.zeros((S, S), dtype=np.float32)
    rivet = np.zeros((S, S), dtype=np.float32)

    sw = max(2, S // 512)
    y_cuts = [0]
    cy = 0
    while cy < S - row_range[0]:
        cy += int(rng.integers(row_range[0], row_range[1]))
        if cy < S - row_range[0] // 2:
            y_cuts.append(cy)
    y_cuts.append(S)

    for iy in range(len(y_cuts) - 1):
        y0, y1 = y_cuts[iy], y_cuts[iy + 1]
        seam[y0 : min(S, y0 + sw), :] = 1.0
        if y0 + sw * 2 < S:
            bevel[y0 + sw : min(S, y0 + sw * 2), :] += 0.48
        if y0 - sw >= 0:
            bevel[y0 - sw : y0, :] -= 0.25

        brng = np.random.default_rng(seed + 1300 + iy * 41)
        x_cuts = [0]
        cx = 0
        while cx < S - col_range[0]:
            cx += int(brng.integers(col_range[0], col_range[1]))
            if cx < S - col_range[0] // 2:
                x_cuts.append(cx)
        x_cuts.append(S)

        for ix in range(len(x_cuts) - 1):
            x0, x1 = x_cuts[ix], x_cuts[ix + 1]
            pw, ph = x1 - x0, y1 - y0
            tone_cat = brng.choice([-0.10, -0.05, 0.0, 0.045, 0.085], p=[0.14, 0.24, 0.28, 0.22, 0.12])
            pv = float(tone_cat + brng.uniform(-0.022, 0.022))
            pvar[y0:y1, x0:x1] = pv
            pheight[y0:y1, x0:x1] = pv * 2.0

            seam[y0:y1, x0 : min(S, x0 + sw)] = np.maximum(seam[y0:y1, x0 : min(S, x0 + sw)], 0.94)
            if x0 + sw * 2 < S:
                bevel[y0:y1, x0 + sw : min(S, x0 + sw * 2)] += 0.36

            if brng.random() < hatch_prob and ph >= 36 and pw >= 44:
                hy0 = y0 + int(ph * float(brng.uniform(0.16, 0.28)))
                hy1 = y1 - int(ph * float(brng.uniform(0.16, 0.28)))
                hx0 = x0 + int(pw * float(brng.uniform(0.14, 0.26)))
                hx1 = x1 - int(pw * float(brng.uniform(0.14, 0.26)))
                if hy1 - hy0 >= 12 and hx1 - hx0 >= 14:
                    delta_h = -0.34 if brng.random() < 0.62 else 0.24
                    pheight[hy0:hy1, hx0:hx1] += delta_h
                    pvar[hy0:hy1, hx0:hx1] += delta_h * 0.14
                    seam[hy0 : hy0 + sw, hx0:hx1] = 1.0
                    seam[max(0, hy1 - sw) : hy1, hx0:hx1] = 1.0
                    seam[hy0:hy1, hx0 : hx0 + sw] = 1.0
                    seam[hy0:hy1, max(0, hx1 - sw) : hx1] = 1.0

            if ph >= 38 and pw >= 42:
                pad = max(4, sw * 3)
                for ry in (y0 + pad, max(y0, y1 - pad - sw)):
                    for rx in (x0 + pad, max(x0, x1 - pad - sw)):
                        rivet[ry : min(S, ry + sw), rx : min(S, rx + sw)] = 1.0

    if micro_grid:
        step = max(20, S // 36)
        yy = np.arange(S)
        xx = np.arange(S)
        mg_y = ((yy % step) == 0).astype(np.float32)[:, None]
        mg_x = ((xx % step) == 0).astype(np.float32)[None, :]
        seam = np.maximum(seam, np.maximum(mg_y, mg_x) * 0.30)

    return seam, bevel, pvar, pheight, rivet


def gen_imperial_armor_set(
    tex_dir,
    prefix,
    size=1024,
    base_rgb=(0.60, 0.63, 0.65),
    grime_rgb=(0.20, 0.21, 0.22),
    metallic_base=0.26,
    rough_base=0.62,
    seed=1977,
    row_range=(48, 118),
    col_range=(56, 148),
    grime_amt=0.26,
    quality=84,
):
    seam, bevel, pvar, pheight, rivet = _build_aztek_grid(
        size, seed=seed, row_range=row_range, col_range=col_range, hatch_prob=0.35, micro_grid=True
    )
    fbm1 = _fbm_tileable(size, 6, 5, seed=seed + 17)
    fbm2 = _fbm_tileable(size, 32, 3, seed=seed + 53)
    st_small = _fbm_tileable(size // 4, 16, 4, seed=seed + 91)
    st_blur = (np.roll(st_small, -1, axis=0) + st_small + np.roll(st_small, 1, axis=0)) / 3.0
    st_col = 0.58 * np.mean(st_blur, axis=0, keepdims=True) + 0.42 * st_blur
    streaks = np.asarray(
        Image.fromarray(np.clip(st_col * 255.0, 0, 255).astype(np.uint8), mode="L").resize((size, size), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0

    # Extra soot/grime pooling near panel seams like real ILM airbrushed studio miniatures
    seam_blur = (
        np.roll(seam, -2, axis=0) + np.roll(seam, 2, axis=0)
        + np.roll(seam, -2, axis=1) + np.roll(seam, 2, axis=1)
        + seam
    ) * 0.2
    grime = np.clip((fbm1 * 0.46 + streaks * 0.44 + seam_blur * 0.28 - 0.34) * 1.45, 0.0, 1.0)
    base = np.array(base_rgb, dtype=np.float32)[None, None, :]
    gcol = np.array(grime_rgb, dtype=np.float32)[None, None, :]

    alb = base * (1.0 + pvar[..., None] * 1.10 + (fbm2[..., None] - 0.5) * 0.09)
    alb *= (1.0 - seam[..., None] * 0.48) * (1.0 - rivet[..., None] * 0.26)
    alb += bevel[..., None] * 0.055
    alb = alb * (1.0 - grime[..., None] * grime_amt) + gcol * (grime[..., None] * grime_amt)

    hmap = pheight * 0.44 - seam * 0.82 - rivet * 0.38 + bevel * 0.28 + (fbm2 - 0.5) * 0.14
    nrm = _height_to_normal(hmap, strength=3.8)

    ao = np.clip(1.0 - seam * 0.52 - rivet * 0.24 - grime * 0.18, 0.30, 1.0)
    rough = np.clip(rough_base + (fbm1 - 0.5) * 0.14 + grime * 0.18 + seam * 0.14 - pvar * 0.32 - bevel * 0.08, 0.24, 0.92)
    metal = np.clip(metallic_base + pvar * 0.22 - grime * 0.14 - seam * 0.12 + bevel * 0.06, 0.06, 0.88)
    orm = np.stack([ao, rough, metal], axis=-1)

    p_alb = os.path.join(tex_dir, f"{prefix}_alb.jpg")
    p_nrm = os.path.join(tex_dir, f"{prefix}_nrm.jpg")
    p_orm = os.path.join(tex_dir, f"{prefix}_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 6, 240).astype(np.uint8), p_alb, quality)
    _save_jpg(nrm, p_nrm, quality)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), p_orm, max(80, quality - 2))
    return p_alb, p_nrm, p_orm


def gen_pinpoint_window_set(
    tex_dir,
    prefix,
    size=1024,
    base_rgb=(0.14, 0.16, 0.19),
    win_col_a=(0.94, 0.97, 1.00),
    win_col_b=(0.76, 0.89, 1.00),
    win_col_c=(1.00, 0.88, 0.66),
    density=0.58,
    micro_city=False,
    seed=2017,
    quality=84,
):
    """
    Film-accurate fiber-optic pinpoint starship deck windows / Supremacy micro-cityscape.
    Produces crisp 1-3px pinpoint light clusters in recessed mechanical rows -- ZERO neon grids!
    """
    S = size
    seam, bevel, pvar, pheight, rivet = _build_aztek_grid(
        S, seed=seed, row_range=(34, 84), col_range=(40, 108), hatch_prob=0.30, micro_grid=True
    )
    fbm1 = _fbm_tileable(S, 10, 4, seed=seed + 23)
    base = np.array(base_rgb, dtype=np.float32)[None, None, :]
    alb = base * (1.0 + pvar[..., None] * 0.85 + (fbm1[..., None] - 0.5) * 0.14)
    alb *= (1.0 - seam[..., None] * 0.48)
    alb += bevel[..., None] * 0.045

    emi = np.zeros((S, S, 3), dtype=np.float32)
    win_mask = np.zeros((S, S), dtype=np.float32)
    rng = np.random.default_rng(seed + 777)

    # Crisp horizontal miniature deck rows of tiny pinpoint windows (fiber-optic film look!)
    row_step = max(8, S // (96 if not micro_city else 112))
    win_h = max(2, S // (460 if not micro_city else 520))
    win_w_base = max(2, S // (380 if not micro_city else 460))

    for ry in range(row_step // 2, S - row_step // 2, row_step):
        if rng.random() > density:
            continue
        num_clusters = int(rng.integers(6, 18 if micro_city else 13))
        for _ in range(num_clusters):
            x0 = int(rng.integers(4, S - 24))
            seg_len = int(rng.integers(S // 40, S // 10))
            x1 = min(S - 3, x0 + seg_len)
            sub_step = max(win_w_base + 2, S // (240 if not micro_city else 300))
            pick = rng.random()
            if pick < 0.64:
                col = np.array(win_col_a, dtype=np.float32)
            elif pick < 0.88:
                col = np.array(win_col_b, dtype=np.float32)
            else:
                col = np.array(win_col_c, dtype=np.float32)
            for wx in range(x0, x1 - sub_step, sub_step):
                if rng.random() < (0.68 if micro_city else 0.62):
                    bri = float(rng.uniform(0.50, 1.0))
                    w_w = win_w_base if rng.random() < 0.68 else win_w_base + 1
                    emi[ry : min(S, ry + win_h), wx : min(S, wx + w_w)] = col * bri
                    win_mask[ry : min(S, ry + win_h), wx : min(S, wx + w_w)] = 1.0

    if micro_city:
        # Scattered orbital metropolis pinpoint clusters (tiny starlight-scale city blocks, ZERO lines!)
        for _ in range(135):
            px0 = int(rng.integers(12, S - 78))
            py0 = int(rng.integers(12, S - 58))
            pw = int(rng.integers(22, 74))
            ph = int(rng.integers(14, 48))
            step_x = int(rng.integers(6, 10))
            step_y = int(rng.integers(6, 10))
            col = np.array(win_col_a if rng.random() < 0.68 else win_col_b, dtype=np.float32)
            for gy in range(py0, min(S - 4, py0 + ph), step_y):
                for gx in range(px0, min(S - 4, px0 + pw), step_x):
                    if rng.random() < 0.58:
                        bri = float(rng.uniform(0.45, 1.0))
                        emi[gy : gy + 3, gx : gx + 4] = np.maximum(emi[gy : gy + 3, gx : gx + 4], col * bri)
                        win_mask[gy : gy + 3, gx : gx + 4] = 1.0

    alb = alb * (1.0 - win_mask[..., None] * 0.45) + emi * 0.48
    hmap = pheight * 0.40 - seam * 0.76 - win_mask * 0.42 + bevel * 0.24
    nrm = _height_to_normal(hmap, strength=3.6)
    ao = np.clip(1.0 - seam * 0.48 - win_mask * 0.12, 0.32, 1.0)
    rough = np.clip(0.50 + (fbm1 - 0.5) * 0.14 + seam * 0.14 - win_mask * 0.25, 0.18, 0.88)
    metal = np.clip(0.52 - seam * 0.14 - win_mask * 0.40, 0.10, 0.82)
    orm = np.stack([ao, rough, metal], axis=-1)

    p_alb = os.path.join(tex_dir, f"{prefix}_alb.jpg")
    p_nrm = os.path.join(tex_dir, f"{prefix}_nrm.jpg")
    p_orm = os.path.join(tex_dir, f"{prefix}_orm.jpg")
    p_emi = os.path.join(tex_dir, f"{prefix}_emi.jpg")
    _save_jpg(np.clip(alb * 255.0, 4, 245).astype(np.uint8), p_alb, quality)
    _save_jpg(nrm, p_nrm, quality)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), p_orm, max(80, quality - 2))
    _save_jpg(np.clip(emi * 255.0, 0, 255).astype(np.uint8), p_emi, quality)
    return p_alb, p_nrm, p_orm, p_emi


def gen_moncal_silver_ivory_set(tex_dir, prefix, size=2048, base_rgb=(0.74, 0.75, 0.73), seed=1983, quality=85):
    """
    Authentic Episode VI ILM Liberty Mon Calamari Cruiser paintwork:
    Pale silver-ivory / weathered battleship cream-grey mottled organic armor plating.
    """
    S = size
    fbm_big = _fbm_tileable(S, 5, 5, seed=seed)
    fbm_med = _fbm_tileable(S, 14, 4, seed=seed + 31)
    fbm_fine = _fbm_tileable(S, 48, 3, seed=seed + 67)
    seam, bevel, pvar, pheight, rivet = _build_aztek_grid(
        S, seed=seed + 101, row_range=(76, 164), col_range=(92, 204), hatch_prob=0.24, micro_grid=False
    )

    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    wave = np.sin(xx * math.tau * 3.0 + fbm_big * 1.9) * 0.035
    band = np.sin((yy + wave) * math.tau * 9.0)
    org_seam = (np.abs(band) < 0.024).astype(np.float32)
    comb_seam = np.clip(seam * 0.56 + org_seam * 0.48, 0.0, 1.0)

    # Refined pale cool-warm silver-ivory / battleship grey-cream mottling (NOT muddy beige!)
    base = np.array(base_rgb, dtype=np.float32)[None, None, :]
    mottle_cool = np.array([base_rgb[0] * 0.74, base_rgb[1] * 0.77, base_rgb[2] * 0.80], dtype=np.float32)[None, None, :]
    mottle_ivory = np.array([base_rgb[0] * 1.07, base_rgb[1] * 1.06, base_rgb[2] * 1.02], dtype=np.float32)[None, None, :]

    m_mask = np.clip((fbm_big * 0.62 + fbm_med * 0.38 - 0.40) * 2.0, 0.0, 1.0)
    w_mask = np.clip((fbm_med - 0.54) * 2.2, 0.0, 1.0)
    alb = base * (1.0 - m_mask[..., None] * 0.42) + mottle_cool * (m_mask[..., None] * 0.42)
    alb = alb * (1.0 - w_mask[..., None] * 0.24) + mottle_ivory * (w_mask[..., None] * 0.24)
    alb *= (1.0 + pvar[..., None] * 0.48 + (fbm_fine[..., None] - 0.5) * 0.07)
    alb *= (1.0 - comb_seam[..., None] * 0.34)
    alb += bevel[..., None] * 0.036

    hmap = pheight * 0.26 - comb_seam * 0.58 + (fbm_med - 0.5) * 0.16 + (fbm_fine - 0.5) * 0.10
    nrm = _height_to_normal(hmap, strength=2.8)
    ao = np.clip(1.0 - comb_seam * 0.38 - m_mask * 0.10, 0.44, 1.0)
    rough = np.clip(0.52 + m_mask * 0.14 + comb_seam * 0.12 + (fbm_fine - 0.5) * 0.10, 0.32, 0.84)
    metal = np.clip(0.24 + (1.0 - m_mask) * 0.10 - comb_seam * 0.10, 0.08, 0.44)
    orm = np.stack([ao, rough, metal], axis=-1)

    p_alb = os.path.join(tex_dir, f"{prefix}_alb.jpg")
    p_nrm = os.path.join(tex_dir, f"{prefix}_nrm.jpg")
    p_orm = os.path.join(tex_dir, f"{prefix}_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 14, 242).astype(np.uint8), p_alb, quality)
    _save_jpg(nrm, p_nrm, quality)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), p_orm, max(80, quality - 2))
    return p_alb, p_nrm, p_orm


def gen_vong_coral_set(tex_dir, prefix, size=2048, is_bone=False, seed=2500, quality=84):
    """
    Ancient fossilized bone-ash / volcanic-charcoal / dark-umber Yorik-coral bio-rock PBR.
    Menacing gothic asteroid-coral palette -- NO cartoon orange or bright tan!
    """
    S = size
    f1 = _fbm_tileable(S, 6, 5, seed=seed)
    f2 = _fbm_tileable(S, 20, 4, seed=seed + 37)
    r1 = _ridged_tileable(S, 8, 5, seed=seed + 79)
    r2 = _ridged_tileable(S, 26, 4, seed=seed + 113)
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    fibers = 0.5 + 0.5 * np.sin((xx * 26.0 + f1 * 3.1) * math.tau)
    pores = np.clip((f2 * 0.58 + (1.0 - r2) * 0.42 - 0.58) * 4.0, 0.0, 1.0)

    if is_bone:
        # Weathered fossilized bone-ash / pale stone-ivory skeletal coral ribs
        c_hi = np.array([0.48, 0.45, 0.40], dtype=np.float32)[None, None, :]
        c_mid = np.array([0.28, 0.25, 0.22], dtype=np.float32)[None, None, :]
        c_crev = np.array([0.09, 0.08, 0.08], dtype=np.float32)[None, None, :]
        t = np.clip(r1 * 0.56 + fibers * 0.28 + f1 * 0.16, 0.0, 1.0)
        alb = c_mid * (1.0 - t[..., None]) + c_hi * t[..., None]
        alb = alb * (1.0 - pores[..., None] * 0.72) + c_crev * (pores[..., None] * 0.72)
        hmap = r1 * 0.65 + fibers * 0.26 - pores * 0.74 + (f2 - 0.5) * 0.20
        nrm = _height_to_normal(hmap, strength=4.6)
        ao = np.clip(1.0 - pores * 0.56 - (1.0 - r1) * 0.30, 0.22, 1.0)
        rough = np.clip(0.56 + pores * 0.30 + (1.0 - r1) * 0.16, 0.36, 0.94)
        metal = np.clip(0.10 + r1 * 0.08 - pores * 0.08, 0.02, 0.22)
    else:
        # Volcanic-charcoal / dark-umber / weathered ash Yorik-coral bio-asteroid rock
        c_hi = np.array([0.27, 0.22, 0.19], dtype=np.float32)[None, None, :]
        c_mid = np.array([0.16, 0.13, 0.12], dtype=np.float32)[None, None, :]
        c_lo = np.array([0.07, 0.06, 0.06], dtype=np.float32)[None, None, :]
        c_ash = np.array([0.34, 0.31, 0.28], dtype=np.float32)[None, None, :]
        t = np.clip(r1 * 0.50 + f1 * 0.50, 0.0, 1.0)
        alb = c_lo * (1.0 - t[..., None]) + c_mid * t[..., None]
        ridge_m = np.clip((r1 - 0.54) * 2.5, 0.0, 1.0)
        alb = alb * (1.0 - ridge_m[..., None] * 0.62) + c_hi * (ridge_m[..., None] * 0.62)
        ash_m = np.clip((r2 * fibers - 0.60) * 2.8, 0.0, 1.0)
        alb = alb * (1.0 - ash_m[..., None] * 0.38) + c_ash * (ash_m[..., None] * 0.38)
        alb *= (1.0 - pores[..., None] * 0.62)
        hmap = r1 * 0.72 + r2 * 0.34 + fibers * 0.18 - pores * 0.88
        nrm = _height_to_normal(hmap, strength=5.2)
        ao = np.clip(1.0 - pores * 0.60 - (1.0 - r1) * 0.32, 0.20, 1.0)
        rough = np.clip(0.66 + pores * 0.24 + (1.0 - r1) * 0.14, 0.44, 0.96)
        metal = np.clip(0.08 + ridge_m * 0.08 - pores * 0.06, 0.02, 0.20)

    orm = np.stack([ao, rough, metal], axis=-1)
    p_alb = os.path.join(tex_dir, f"{prefix}_alb.jpg")
    p_nrm = os.path.join(tex_dir, f"{prefix}_nrm.jpg")
    p_orm = os.path.join(tex_dir, f"{prefix}_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 4, 236).astype(np.uint8), p_alb, quality)
    _save_jpg(nrm, p_nrm, quality)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), p_orm, max(80, quality - 2))
    return p_alb, p_nrm, p_orm


def gen_emissive_pattern_set(tex_dir, prefix, kind, size=512, quality=86):
    """Film-accurate restrained emissive textures for shafts, engines, slits, fissures, and voids."""
    S = size
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    cx, cy = xx - 0.5, yy - 0.5
    rad = np.sqrt(cx * cx + cy * cy) * 2.0
    ang = np.arctan2(cy, cx)

    p_nrm = None
    p_orm = None

    if kind == "ds_shaft_haze":
        # Restrained eerie dim pale-cyan/blue-white thermal haze deep down the dark exhaust shaft
        n = _fbm_tileable(S, 8, 4, seed=401)
        grill = (np.abs(np.sin(rad * math.pi * 6.0)) < 0.16).astype(np.float32)
        radial_falloff = np.exp(-(rad * rad) * 2.2)
        glow = np.clip(radial_falloff * (0.58 + 0.34 * n) * (1.0 - grill * 0.48), 0.0, 0.85)
        emi = np.stack([
            np.clip(glow * 0.38, 0.0, 1.0),
            np.clip(glow * 0.78, 0.0, 1.0),
            np.clip(glow * 0.96, 0.0, 1.0),
        ], axis=-1)
        alb = np.full((S, S, 3), (0.04, 0.05, 0.06), dtype=np.float32) + emi * 0.35
    elif kind == "ds_pinpoint_slits":
        # Dark recessed Death Star control gallery & micro status pinpoints (aligned cleanly at v=0 too!)
        rng = np.random.default_rng(433)
        emi = np.zeros((S, S, 3), dtype=np.float32)
        alb = np.full((S, S, 3), (0.06, 0.07, 0.08), dtype=np.float32)
        for ry in range(0, S, 18):
            for rx in range(6, S - 12, 16):
                if rng.random() < 0.64:
                    bri = float(rng.uniform(0.55, 1.0))
                    pick = rng.random()
                    if pick < 0.66:
                        c = np.array([0.98, 0.97, 0.92], dtype=np.float32)
                    elif pick < 0.92:
                        c = np.array([1.00, 0.84, 0.52], dtype=np.float32)
                    else:
                        c = np.array([0.78, 0.92, 1.00], dtype=np.float32)
                    emi[ry : min(S, ry + 5), rx : min(S, rx + 8)] = c * bri
                    alb[ry : min(S, ry + 5), rx : min(S, rx + 8)] = c * 0.55
    elif kind == "mc80_pinpoint_win":
        # Hundreds of crisp tiny pinpoint warm-white & soft-amber Mon Calamari cabin/bridge window rows!
        # Tube sweeps run v along hull length (ry) and u around circumference (rx): pack clean micro-dot rows!
        rng = np.random.default_rng(1983)
        emi = np.zeros((S, S, 3), dtype=np.float32)
        alb = np.full((S, S, 3), (0.07, 0.08, 0.09), dtype=np.float32)
        step_y = max(10, S // 86)
        step_x = max(14, S // 44)
        wh = max(4, S // 190)
        ww = max(6, S // 110)
        for ry in range(2, S - 6, step_y):
            if rng.random() < 0.16:
                continue
            for rx in range(2, S - 8, step_x):
                if rng.random() < 0.72:
                    bri = float(rng.uniform(0.55, 1.0))
                    if rng.random() < 0.62:
                        c = np.array([1.00, 0.96, 0.84], dtype=np.float32)
                    else:
                        c = np.array([1.00, 0.80, 0.46], dtype=np.float32)
                    emi[ry : min(S, ry + wh), rx : min(S, rx + ww)] = c * bri
                    alb[ry : min(S, ry + wh), rx : min(S, rx + ww)] = c * 0.58
    elif kind == "mc80_blue_engine":
        # Authentic Ep VI ROTJ Mon Calamari luminous ice-cyan-blue halo fading to hot pale blue-white core!
        n = _fbm_tileable(S, 8, 4, seed=505)
        core = np.clip(1.12 - rad * 0.72 + (n - 0.5) * 0.12, 0.12, 1.0)
        rings = 0.88 + 0.12 * np.sin(rad * math.pi * 6.0)
        g = np.clip(core * rings, 0.08, 1.0)
        # Rich pale ice-cyan outer glow + crisp blue-white hot center (reads unmistakably blue-white under AgX!)
        emi = np.stack([
            np.clip(g * 0.16 + (g ** 4) * 0.68, 0, 1),
            np.clip(g * 0.70 + (g ** 3) * 0.28, 0, 1),
            np.clip(g * 1.15, 0, 1),
        ], axis=-1)
        alb = emi * 0.68 + 0.06
    elif kind == "imp_ion_blue":
        # Authentic Imperial pale blue-white / rich ice-blue ion thruster core with dark turbine vanes
        n = _fbm_tileable(S, 8, 4, seed=601)
        vanes = (np.abs(np.sin(ang * 8.0)) < 0.09).astype(np.float32) * (rad > 0.26).astype(np.float32)
        core = np.clip(1.14 - rad * 0.68 + (n - 0.5) * 0.10, 0.16, 1.0)
        g = np.clip(core * (1.0 - vanes * 0.54), 0.10, 1.0)
        emi = np.stack([
            np.clip(g * 0.12 + (g ** 4) * 0.70, 0, 1),
            np.clip(g * 0.64 + (g ** 3) * 0.34, 0, 1),
            np.clip(g * 1.18, 0, 1),
        ], axis=-1)
        alb = emi * 0.66 + 0.05
    elif kind == "imp_grav_slit":
        # Industrial dark-titanium gravity well dome plating with ONLY subtle narrow cool ice-blue emitter slits!
        n = _fbm_tileable(S, 14, 4, seed=666)
        # Hair-thin recessed emitter slits (NOT glowing purple balls!)
        slit_a = np.exp(-((yy - 0.30) ** 2) / 0.00055)
        slit_b = np.exp(-((yy - 0.62) ** 2) / 0.00045)
        merid_bar = (np.abs(np.sin(xx * math.tau * 12.0)) < 0.22).astype(np.float32)
        slit_g = np.clip((slit_a * 0.95 + slit_b * 0.85) * (1.0 - merid_bar * 0.85) * (0.85 + 0.15 * n), 0.0, 1.0)
        emi = np.stack([
            np.clip(slit_g * 0.42, 0, 1),
            np.clip(slit_g * 0.82, 0, 1),
            np.clip(slit_g * 1.00, 0, 1),
        ], axis=-1)
        louver = (np.abs(np.sin(xx * math.tau * 24.0)) < 0.16).astype(np.float32)
        base = np.array([0.23, 0.26, 0.30], dtype=np.float32)[None, None, :] * (0.86 + 0.22 * n[..., None])
        base *= (1.0 - louver[..., None] * 0.34)
        alb = base * (1.0 - slit_g[..., None] * 0.70) + emi * 0.55
        hmap = (1.0 - louver) * 0.42 - slit_g * 0.75 + (n - 0.5) * 0.16
        nrm = _height_to_normal(hmap, strength=3.8)
        orm = np.stack([
            np.clip(1.0 - louver * 0.38 - slit_g * 0.20, 0.34, 1.0),
            np.clip(0.42 + louver * 0.14 - slit_g * 0.22, 0.18, 0.86),
            np.clip(0.68 - slit_g * 0.45, 0.16, 0.88),
        ], axis=-1)
        p_nrm = os.path.join(tex_dir, f"{prefix}_nrm.jpg")
        p_orm = os.path.join(tex_dir, f"{prefix}_orm.jpg")
        _save_jpg(nrm, p_nrm, quality)
        _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), p_orm, max(80, quality - 2))
    elif kind == "fo_throne_slit":
        # Dark obsidian anodized armor with a hair-thin restrained crimson viewport slit centered at v=0 (box center!)
        n = _fbm_tileable(S, 10, 4, seed=808)
        dy0 = np.minimum(yy, 1.0 - yy)
        slit = np.exp(-(dy0 * dy0) / 0.0028)
        g = np.clip(slit * (0.85 + 0.15 * n), 0.0, 1.0)
        emi = np.stack([np.clip(g * 0.96, 0, 1), np.clip(g * 0.06, 0, 1), np.clip(g * 0.06, 0, 1)], axis=-1)
        base = np.array([0.11, 0.12, 0.14], dtype=np.float32)[None, None, :] * (0.88 + 0.20 * n[..., None])
        alb = base * (1.0 - g[..., None] * 0.6) + emi * 0.55
    elif kind == "fo_linear_slit":
        # Iconic Ep VIII Supremacy sweeping horizontal pale-cyan/ice-blue hypermatter slit array!
        # Centered at v=0 (wrapped tileably) so beveled slit box UVs ALWAYS catch the blazing core plasma band!
        n = _fbm_tileable(S, 12, 4, seed=888)
        vane = (np.abs(np.sin(xx * math.tau * 8.0)) < 0.08).astype(np.float32)
        dy0 = np.minimum(yy, 1.0 - yy)
        vband = np.clip(np.exp(-(dy0 * dy0) / 0.035) * 1.12, 0.42, 1.0)
        g = np.clip(vband * (0.88 + 0.16 * n) * (1.0 - vane * 0.42), 0.24, 1.0)
        emi = np.stack([
            np.clip(g * 0.16 + (g ** 4) * 0.68, 0, 1),
            np.clip(g * 0.72 + (g ** 3) * 0.28, 0, 1),
            np.clip(g * 1.16, 0, 1),
        ], axis=-1)
        alb = np.full((S, S, 3), (0.06, 0.10, 0.14), dtype=np.float32) + emi * 0.76
    elif kind == "vong_ember_fissure":
        # Deep shadowed volcanic-charcoal canyon crust with thin smoldering dark crimson-amber cracks
        r = _ridged_tileable(S, 8, 5, seed=2501)
        f = _fbm_tileable(S, 16, 4, seed=2533)
        lava = np.clip((r * 0.76 + f * 0.24 - 0.58) * 3.2, 0.0, 1.0)
        hot = lava ** 2.4
        emi = np.stack([
            np.clip(lava * 0.92, 0, 1),
            np.clip(lava * 0.18 + hot * 0.34, 0, 1),
            np.clip(hot * 0.08, 0, 1),
        ], axis=-1)
        crust = np.array([0.05, 0.04, 0.04], dtype=np.float32)[None, None, :] * (0.7 + 0.5 * f[..., None])
        alb = crust * (1.0 - lava[..., None] * 0.65) + emi * 0.55
        nrm = _height_to_normal((1.0 - lava) * 0.75 + f * 0.25, strength=4.6)
        p_nrm = os.path.join(tex_dir, f"{prefix}_nrm.jpg")
        _save_jpg(nrm, p_nrm, quality)
    elif kind == "vong_void_pit":
        # Deep obsidian-black Dovin Basal gravitational singularity pit (lathe UV: v=0 outer rim -> v=1 deep center!)
        # Hair-thin eerie deep-violet/indigo event-horizon ring hugs the outer rim (yy ~ 0.16); center plunges pitch-black!
        n = _fbm_tileable(S, 12, 4, seed=2601)
        swirl = 0.5 + 0.5 * np.sin(xx * math.tau * 5.0 + yy * 18.0 + n * 3.6)
        horizon_ring = np.exp(-((yy - 0.16) ** 2) / 0.0014)
        inner_whisper = np.exp(-((yy - 0.34) ** 2) / 0.0018) * 0.26
        g = np.clip((horizon_ring * (0.76 + 0.24 * swirl) + inner_whisper * swirl), 0.0, 1.0)
        emi = np.stack([
            np.clip(g * 0.42 + (g ** 3) * 0.18, 0, 1),
            np.clip(g * 0.12 + (g ** 3) * 0.26, 0, 1),
            np.clip(g * 1.08, 0, 1),
        ], axis=-1)
        obsidian = np.array([0.010, 0.008, 0.016], dtype=np.float32)[None, None, :] * (0.75 + 0.4 * n[..., None])
        alb = obsidian * (1.0 - g[..., None] * 0.55) + emi * 0.48
        nrm = _height_to_normal(swirl * 0.28 + horizon_ring * 0.32 + n * 0.15, strength=2.6)
        orm = np.stack([
            np.clip(0.45 + horizon_ring * 0.45, 0.16, 1.0),
            np.clip(0.74 - horizon_ring * 0.38, 0.22, 0.90),
            np.clip(0.14 + horizon_ring * 0.24, 0.06, 0.46),
        ], axis=-1)
        p_nrm = os.path.join(tex_dir, f"{prefix}_nrm.jpg")
        p_orm = os.path.join(tex_dir, f"{prefix}_orm.jpg")
        _save_jpg(nrm, p_nrm, quality)
        _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), p_orm, max(80, quality - 2))
    else:
        emi = np.ones((S, S, 3), dtype=np.float32) * 0.6
        alb = emi

    p_alb = os.path.join(tex_dir, f"{prefix}_alb.jpg")
    p_emi = os.path.join(tex_dir, f"{prefix}_emi.jpg")
    _save_jpg(np.clip(alb * 255.0, 0, 255).astype(np.uint8), p_alb, quality)
    _save_jpg(np.clip(emi * 255.0, 0, 255).astype(np.uint8), p_emi, quality)
    return p_alb, p_nrm, p_orm, p_emi


# ===========================================================================
# 2. Blender 5.3 PBR + glTF 2.0 ORM + Emissive Material Builder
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
    alb_path,
    nrm_path=None,
    orm_path=None,
    emi_path=None,
    metallic=0.25,
    roughness=0.58,
    nrm_strength=1.18,
    emi_str=0.0,
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    img_alb = bpy.data.images.load(alb_path, check_existing=False)
    img_alb.pack()
    tex_alb.image = img_alb
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    if orm_path:
        tex_orm = nt.nodes.new("ShaderNodeTexImage")
        img_orm = bpy.data.images.load(orm_path, check_existing=False)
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
        img_nrm = bpy.data.images.load(nrm_path, check_existing=False)
        img_nrm.colorspace_settings.name = "Non-Color"
        img_nrm.pack()
        tex_nrm.image = img_nrm
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = nrm_strength
        nt.links.new(tex_nrm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if emi_path and emi_str > 0.0:
        tex_emi = nt.nodes.new("ShaderNodeTexImage")
        img_emi = bpy.data.images.load(emi_path, check_existing=False)
        img_emi.pack()
        tex_emi.image = img_emi
        nt.links.new(tex_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emi_str

    return mat


# ===========================================================================
# 3. High-Detail BMesh Geometry Library (All Curved Shapes >= 24-36 Segs)
# ===========================================================================

def _apply_local_box_uv(faces, uv_layer, inv_xform, uv_scale=0.04):
    for f in faces:
        if not f.is_valid:
            continue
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


def add_beveled_box(bm, uv_layer, size_xyz, xform, mat_idx=0, bevel_w=0.14, segs=1, uv_scale=0.04):
    sx, sy, sz = size_xyz
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    local_pts = [
        (-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
        (-hx, -hy, hz),  (hx, -hy, hz),  (hx, hy, hz),  (-hx, hy, hz),
    ]
    verts = [bm.verts.new(xform @ Vector(p)) for p in local_pts]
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
            bm, geom=edges, offset=bevel_w, offset_type="OFFSET",
            segments=segs, profile=0.5, affect="EDGES", clamp_overlap=True,
        )
        bfaces = res.get("faces", [])
        for f in bfaces:
            if f.is_valid:
                f.material_index = mat_idx
                f.smooth = True
        faces = [f for f in set(faces) | set(bfaces) if f.is_valid]
    _apply_local_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale=uv_scale)
    return faces


def add_tapered_prism(
    bm, uv_layer, poly_bot, poly_top, z0, z1, xform, mat_idx=0,
    side_mat_idx=None, bevel_w=0.12, segs=1, uv_scale=0.04,
):
    n = len(poly_bot)
    assert len(poly_top) == n and n >= 3
    if side_mat_idx is None:
        side_mat_idx = mat_idx
    area = 0.0
    for i in range(n):
        x0, y0 = poly_bot[i]
        x1, y1 = poly_bot[(i + 1) % n]
        area += x0 * y1 - x1 * y0
    if area < 0.0:
        poly_bot = list(reversed(poly_bot))
        poly_top = list(reversed(poly_top))

    bot_v = [bm.verts.new(xform @ Vector((x, y, z0))) for (x, y) in poly_bot]
    top_v = [bm.verts.new(xform @ Vector((x, y, z1))) for (x, y) in poly_top]
    faces = []
    f_bot = bm.faces.new(list(reversed(bot_v)))
    f_top = bm.faces.new(top_v)
    f_bot.material_index = mat_idx
    f_top.material_index = mat_idx
    f_bot.smooth = True
    f_top.smooth = True
    faces.extend([f_bot, f_top])
    for i in range(n):
        j = (i + 1) % n
        f = bm.faces.new((bot_v[i], bot_v[j], top_v[j], top_v[i]))
        f.material_index = side_mat_idx
        f.smooth = True
        faces.append(f)

    if bevel_w > 0.0:
        edges = list({e for f in faces for e in f.edges})
        res = bmesh.ops.bevel(
            bm, geom=edges, offset=bevel_w, offset_type="OFFSET",
            segments=segs, profile=0.5, affect="EDGES", clamp_overlap=True,
        )
        bfaces = res.get("faces", [])
        for f in bfaces:
            if f.is_valid:
                f.material_index = mat_idx
                f.smooth = True
        faces = [f for f in set(faces) | set(bfaces) if f.is_valid]

    _apply_local_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale=uv_scale)
    return faces


def add_lathe(
    bm, uv_layer, profile_rz, segs=28, mat_idx=0, xform=None,
    cap_bot=True, cap_top=True, u_rep=2.0, v_scale=0.05, flip_normals=False,
):
    if xform is None:
        xform = Matrix.Identity(4)
    rings = []
    v_acc = [0.0]
    for idx, (r, z) in enumerate(profile_rz):
        if idx > 0:
            pr, pz = profile_rz[idx - 1]
            v_acc.append(v_acc[-1] + math.hypot(r - pr, z - pz) * v_scale)
        ring = []
        for s in range(segs):
            a = math.tau * s / segs
            p = xform @ Vector((r * math.cos(a), r * math.sin(a), z))
            ring.append(bm.verts.new(p))
        rings.append(ring)

    faces = []
    for ri in range(len(rings) - 1):
        r0, r1 = rings[ri], rings[ri + 1]
        v0, v1 = v_acc[ri], v_acc[ri + 1]
        for s in range(segs):
            s1 = (s + 1) % segs
            u0 = u_rep * (s / segs)
            u1 = u_rep * ((s + 1) / segs)
            quad = (r0[s], r0[s1], r1[s1], r1[s]) if not flip_normals else (r0[s1], r0[s], r1[s], r1[s1])
            try:
                f = bm.faces.new(quad)
            except ValueError:
                continue
            f.material_index = mat_idx
            f.smooth = True
            uvs = ((u0, v0), (u1, v0), (u1, v1), (u0, v1)) if not flip_normals else ((u1, v0), (u0, v0), (u0, v1), (u1, v1))
            for lp, uv_val in zip(f.loops, uvs):
                lp[uv_layer].uv = uv_val
            faces.append(f)

    if cap_bot and profile_rz[0][0] > 1e-4:
        c_v = bm.verts.new(xform @ Vector((0.0, 0.0, profile_rz[0][1])))
        r0 = rings[0]
        for s in range(segs):
            s1 = (s + 1) % segs
            tri = (c_v, r0[s1], r0[s]) if not flip_normals else (c_v, r0[s], r0[s1])
            try:
                f = bm.faces.new(tri)
            except ValueError:
                continue
            f.material_index = mat_idx
            f.smooth = True
            a0 = math.tau * s / segs
            a1 = math.tau * s1 / segs
            uvs = [
                (0.5, 0.5),
                (0.5 + 0.5 * math.cos(a1), 0.5 + 0.5 * math.sin(a1)),
                (0.5 + 0.5 * math.cos(a0), 0.5 + 0.5 * math.sin(a0)),
            ]
            if flip_normals:
                uvs = [uvs[0], uvs[2], uvs[1]]
            for lp, uv_val in zip(f.loops, uvs):
                lp[uv_layer].uv = uv_val
            faces.append(f)

    if cap_top and profile_rz[-1][0] > 1e-4:
        c_v = bm.verts.new(xform @ Vector((0.0, 0.0, profile_rz[-1][1])))
        r_top = rings[-1]
        for s in range(segs):
            s1 = (s + 1) % segs
            tri = (c_v, r_top[s], r_top[s1]) if not flip_normals else (c_v, r_top[s1], r_top[s])
            try:
                f = bm.faces.new(tri)
            except ValueError:
                continue
            f.material_index = mat_idx
            f.smooth = True
            a0 = math.tau * s / segs
            a1 = math.tau * s1 / segs
            uvs = [
                (0.5, 0.5),
                (0.5 + 0.5 * math.cos(a0), 0.5 + 0.5 * math.sin(a0)),
                (0.5 + 0.5 * math.cos(a1), 0.5 + 0.5 * math.sin(a1)),
            ]
            if flip_normals:
                uvs = [uvs[0], uvs[2], uvs[1]]
            for lp, uv_val in zip(f.loops, uvs):
                lp[uv_layer].uv = uv_val
            faces.append(f)

    return faces


def add_tube_sweep(
    bm, uv_layer, points, radii, segs=24, mat_idx=0, xform=None,
    cap_start=True, cap_end=True, u_rep=1.0, v_scale=0.10, rib_amp=0.0, rib_freq=0.0,
    aspect_nb=(1.0, 1.0),
):
    if xform is None:
        xform = Matrix.Identity(4)
    pts = [Vector(p) for p in points]
    n = len(pts)
    assert n >= 2
    if isinstance(radii, (int, float)):
        rads = [float(radii)] * n
    else:
        rads = [float(r) for r in radii]

    tangents = []
    for i in range(n):
        if i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        if t.length < 1e-6:
            t = Vector((0, 0, 1))
        else:
            t.normalize()
        tangents.append(t)

    up_ref = Vector((0, 0, 1)) if abs(tangents[0].z) < 0.92 else Vector((1, 0, 0))
    normal = tangents[0].cross(up_ref).normalized()
    binorm = tangents[0].cross(normal).normalized()

    an, ab = aspect_nb
    rings = []
    v_acc = [0.0]
    for i in range(n):
        if i > 0:
            v_acc.append(v_acc[-1] + (pts[i] - pts[i - 1]).length * v_scale)
            t_prev, t_cur = tangents[i - 1], tangents[i]
            rot_ax = t_prev.cross(t_cur)
            if rot_ax.length > 1e-6:
                ang = math.acos(max(-1.0, min(1.0, t_prev.dot(t_cur))))
                q = Matrix.Rotation(ang, 3, rot_ax.normalized())
                normal = (q @ normal).normalized()
            normal = (normal - tangents[i] * normal.dot(tangents[i])).normalized()
            binorm = tangents[i].cross(normal).normalized()

        r_base = rads[i]
        if rib_amp > 0.0 and rib_freq > 0.0:
            t_frac = i / max(1, n - 1)
            r_base *= 1.0 + rib_amp * math.sin(t_frac * math.tau * rib_freq)

        ring = []
        for s in range(segs):
            a = math.tau * s / segs
            offset = (normal * (math.cos(a) * an) + binorm * (math.sin(a) * ab)) * r_base
            ring.append(bm.verts.new(xform @ (pts[i] + offset)))
        rings.append(ring)

    faces = []
    for ri in range(n - 1):
        r0, r1 = rings[ri], rings[ri + 1]
        v0, v1 = v_acc[ri], v_acc[ri + 1]
        for s in range(segs):
            s1 = (s + 1) % segs
            u0 = u_rep * (s / segs)
            u1 = u_rep * ((s + 1) / segs)
            try:
                f = bm.faces.new((r0[s], r0[s1], r1[s1], r1[s]))
            except ValueError:
                continue
            f.material_index = mat_idx
            f.smooth = True
            for lp, uv_val in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                lp[uv_layer].uv = uv_val
            faces.append(f)

    if cap_start and rads[0] > 1e-4:
        c0 = bm.verts.new(xform @ pts[0])
        for s in range(segs):
            s1 = (s + 1) % segs
            try:
                f = bm.faces.new((c0, rings[0][s1], rings[0][s]))
                f.material_index = mat_idx
                f.smooth = True
                for lp in f.loops:
                    lp[uv_layer].uv = (0.5, 0.5)
                faces.append(f)
            except ValueError:
                pass
    if cap_end and rads[-1] > 1e-4:
        c1 = bm.verts.new(xform @ pts[-1])
        for s in range(segs):
            s1 = (s + 1) % segs
            try:
                f = bm.faces.new((c1, rings[-1][s], rings[-1][s1]))
                f.material_index = mat_idx
                f.smooth = True
                for lp in f.loops:
                    lp[uv_layer].uv = (0.5, 0.5)
                faces.append(f)
            except ValueError:
                pass
    return faces


def add_sculpted_shell(
    bm, uv_layer, pos_fn, u_segs=36, v_segs=32, mat_idx=0, xform=None,
    u_rep=2.0, v_rep=2.0, cap_start=True, cap_end=True, mat_fn=None,
):
    if xform is None:
        xform = Matrix.Identity(4)

    rings = []
    v_start = 1 if cap_start else 0
    v_end = v_segs - 1 if cap_end else v_segs
    for iv in range(v_start, v_end + 1):
        tv = iv / float(v_segs)
        ring = []
        for iu in range(u_segs):
            theta = math.tau * iu / u_segs
            p = xform @ Vector(pos_fn(tv, theta))
            ring.append(bm.verts.new(p))
        rings.append((tv, ring))

    faces = []
    for ri in range(len(rings) - 1):
        tv0, r0 = rings[ri]
        tv1, r1 = rings[ri + 1]
        v0, v1 = tv0 * v_rep, tv1 * v_rep
        tm = 0.5 * (tv0 + tv1)
        for iu in range(u_segs):
            iu1 = (iu + 1) % u_segs
            u0 = u_rep * (iu / u_segs)
            u1 = u_rep * ((iu + 1) / u_segs)
            th_m = math.tau * (iu + 0.5) / u_segs
            try:
                f = bm.faces.new((r0[iu], r0[iu1], r1[iu1], r1[iu]))
            except ValueError:
                continue
            f.material_index = mat_fn(tm, th_m) if mat_fn is not None else mat_idx
            f.smooth = True
            for lp, uv_val in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                lp[uv_layer].uv = uv_val
            faces.append(f)

    if cap_start and len(rings) > 0:
        p_pole = xform @ Vector(pos_fn(0.0, 0.0))
        v_pole = bm.verts.new(p_pole)
        tv0, r0 = rings[0]
        for iu in range(u_segs):
            iu1 = (iu + 1) % u_segs
            try:
                f = bm.faces.new((v_pole, r0[iu1], r0[iu]))
                f.material_index = mat_fn(0.0, math.tau * iu / u_segs) if mat_fn else mat_idx
                f.smooth = True
                for lp in f.loops:
                    lp[uv_layer].uv = (0.5, 0.0)
                faces.append(f)
            except ValueError:
                pass

    if cap_end and len(rings) > 0:
        p_pole = xform @ Vector(pos_fn(1.0, 0.0))
        v_pole = bm.verts.new(p_pole)
        tv1, r1 = rings[-1]
        for iu in range(u_segs):
            iu1 = (iu + 1) % u_segs
            try:
                f = bm.faces.new((v_pole, r1[iu], r1[iu1]))
                f.material_index = mat_fn(1.0, math.tau * iu / u_segs) if mat_fn else mat_idx
                f.smooth = True
                for lp in f.loops:
                    lp[uv_layer].uv = (0.5, v_rep)
                faces.append(f)
            except ValueError:
                pass

    return faces


def add_louver_bank(bm, uv_layer, width, depth, height, count, xform, mat_frame, mat_fin, mat_back=None, tilt_deg=26.0, uv_scale=0.12):
    t_wall = min(width, depth, height) * 0.12
    add_beveled_box(bm, uv_layer, (width, t_wall, height), xform @ Matrix.Translation((0, depth * 0.5 - t_wall * 0.5, 0)), mat_frame, t_wall * 0.20, 1, uv_scale)
    add_beveled_box(bm, uv_layer, (width, t_wall, height), xform @ Matrix.Translation((0, -depth * 0.5 + t_wall * 0.5, 0)), mat_frame, t_wall * 0.20, 1, uv_scale)
    add_beveled_box(bm, uv_layer, (t_wall, depth, height), xform @ Matrix.Translation((width * 0.5 - t_wall * 0.5, 0, 0)), mat_frame, t_wall * 0.20, 1, uv_scale)
    add_beveled_box(bm, uv_layer, (t_wall, depth, height), xform @ Matrix.Translation((-width * 0.5 + t_wall * 0.5, 0, 0)), mat_frame, t_wall * 0.20, 1, uv_scale)
    if mat_back is not None:
        add_beveled_box(bm, uv_layer, (width - t_wall * 1.4, depth - t_wall * 1.4, height * 0.18), xform @ Matrix.Translation((0, 0, -height * 0.36)), mat_back, 0.0, 1, uv_scale)

    usable_d = depth - t_wall * 2.2
    step = usable_d / max(1, count)
    fin_t = step * 0.24
    fin_w = width - t_wall * 2.1
    fin_h = height * 0.76
    rot_m = Matrix.Rotation(math.radians(tilt_deg), 4, "X")
    for k in range(count):
        fy = -usable_d * 0.5 + (k + 0.5) * step
        add_beveled_box(
            bm, uv_layer, (fin_w, fin_t, fin_h),
            xform @ Matrix.Translation((0, fy, 0)) @ rot_m,
            mat_fin, 0.0, 1, uv_scale,
        )


def add_turbolaser_barbette(bm, uv_layer, xform, scale, mat_hull, mat_gun, twin=True):
    add_lathe(
        bm, uv_layer,
        [(1.25 * scale, 0.0), (1.15 * scale, 0.45 * scale), (0.95 * scale, 0.60 * scale)],
        segs=16, mat_idx=mat_hull, xform=xform, cap_bot=False, cap_top=True, v_scale=0.2,
    )
    add_beveled_box(
        bm, uv_layer, (1.55 * scale, 1.85 * scale, 0.85 * scale),
        xform @ Matrix.Translation((0, -0.1 * scale, 0.92 * scale)),
        mat_hull, 0.10 * scale, 1, 0.15,
    )
    offs = (-0.34 * scale, 0.34 * scale) if twin else (-0.48 * scale, -0.16 * scale, 0.16 * scale, 0.48 * scale)
    for bx in offs:
        add_tube_sweep(
            bm, uv_layer,
            [Vector((bx, 0.45 * scale, 1.05 * scale)), Vector((bx, 2.35 * scale, 1.18 * scale))],
            [0.14 * scale, 0.085 * scale],
            segs=10, mat_idx=mat_gun, xform=xform, cap_start=False, cap_end=True,
        )


def _trig_fbm3(x, y, z, seed=0.0):
    """Smooth deterministic multi-frequency 3D organic displacement for sculpted Yorik-coral crags."""
    v = 0.0
    v += 0.50 * math.sin(x * 0.048 + seed) * math.cos(y * 0.041 - seed * 0.7) * math.sin(z * 0.052 + 0.5)
    v += 0.28 * math.sin(x * 0.115 - y * 0.085 + seed * 1.4) * math.cos(z * 0.108 + x * 0.062)
    v += 0.16 * math.cos(y * 0.21 + z * 0.19 - seed * 2.1) * math.sin(x * 0.18 + 1.2)
    v += 0.08 * math.sin(x * 0.38 + y * 0.34 + z * 0.32 + seed)
    return v


def finalize_mesh_obj(name, bm, mats, split_angle_deg=36.0, location=(0.0, 0.0, 0.0)):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(name, me)
    obj.location = Vector(location)
    bpy.context.collection.objects.link(obj)
    if split_angle_deg > 0.0:
        mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        mod.use_edge_angle = True
        mod.split_angle = math.radians(split_angle_deg)
        mod.use_edge_sharp = True
    return obj


def export_glb_and_inspect(objs, out_glb, jpeg_quality=85):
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
        export_jpeg_quality=jpeg_quality,
    )

    with open(out_glb, "rb") as f:
        magic, ver, length = struct.unpack("<4sII", f.read(12))
        jlen, jtype = struct.unpack("<II", f.read(8))
        gltf = json.loads(f.read(jlen).decode("utf-8"))

    accessors = gltf.get("accessors", [])
    meshes = gltf.get("meshes", [])
    nodes = gltf.get("nodes", [])
    images = gltf.get("images", [])
    total_tris = 0
    gmin = [1e9, 1e9, 1e9]
    gmax = [-1e9, -1e9, -1e9]

    mesh_bounds = {}
    for mi, m in enumerate(meshes):
        mmin = [1e9, 1e9, 1e9]
        mmax = [-1e9, -1e9, -1e9]
        for prim in m.get("primitives", []):
            if "indices" in prim:
                total_tris += accessors[prim["indices"]]["count"] // 3
            else:
                total_tris += accessors[prim["attributes"]["POSITION"]]["count"] // 3
            pa = accessors[prim["attributes"]["POSITION"]]
            pmin = pa.get("min", [0, 0, 0])
            pmax = pa.get("max", [0, 0, 0])
            for k in range(3):
                mmin[k] = min(mmin[k], pmin[k])
                mmax[k] = max(mmax[k], pmax[k])
        mesh_bounds[mi] = (mmin, mmax)

    node_names = []
    for nd in nodes:
        if "name" in nd:
            node_names.append(nd["name"])
        if "mesh" in nd:
            tr = nd.get("translation", [0.0, 0.0, 0.0])
            mmin, mmax = mesh_bounds[nd["mesh"]]
            for k in range(3):
                gmin[k] = min(gmin[k], mmin[k] + tr[k])
                gmax[k] = max(gmax[k], mmax[k] + tr[k])

    size_mb = os.path.getsize(out_glb) / (1024.0 * 1024.0)
    stats = {
        "path": out_glb,
        "file": os.path.basename(out_glb),
        "meshes": len(meshes),
        "nodes": node_names,
        "tris": total_tris,
        "images": len(images),
        "size_mb": round(size_mb, 2),
        "bbox_min": [round(v, 3) for v in gmin],
        "bbox_max": [round(v, 3) for v in gmax],
        "bbox_size": [round(gmax[k] - gmin[k], 3) for k in range(3)],
    }
    print(
        f"EXPORTED {stats['file']}: tris={stats['tris']:,}, meshes={stats['meshes']}, "
        f"imgs={stats['images']}, size={stats['size_mb']:.2f} MB, "
        f"nodes={stats['nodes']}, bbox_size={stats['bbox_size']}, "
        f"glTF_Ymin={stats['bbox_min'][1]:.3f}, glTF_Z=[{stats['bbox_min'][2]:.1f}..{stats['bbox_max'][2]:.1f}]"
    )
    return stats


# ===========================================================================
# 4. ASSET 1: Episode IV Death Star Thermal Exhaust Port & Trench Terminus
#    Target: 12k-20k tris, <=3.5 MB, Y_min=0.0, approach facing +Z (Blender -Y)
#    ILM Film-Miniature Accuracy: deeply recessed dark circular bore with dim
#    eerie pale-cyan haze deep down the throat, dense multi-scale kitbashing,
#    layered matte weathered Aztek blast bulkhead -- ZERO disco wheel/bollards!
# ===========================================================================

def build_ds_exhaust_port(repo_root, tmp_dir):
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_ds_port")
    os.makedirs(tex_dir, exist_ok=True)

    a_alb, a_nrm, a_orm = gen_imperial_armor_set(
        tex_dir, "ds_port_light", size=1024,
        base_rgb=(0.57, 0.60, 0.62), grime_rgb=(0.17, 0.18, 0.19),
        metallic_base=0.20, rough_base=0.68, seed=1977,
        row_range=(40, 96), col_range=(46, 114), grime_amt=0.30, quality=84,
    )
    m_alb, m_nrm, m_orm = gen_imperial_armor_set(
        tex_dir, "ds_port_slate", size=1024,
        base_rgb=(0.38, 0.41, 0.44), grime_rgb=(0.13, 0.14, 0.15),
        metallic_base=0.32, rough_base=0.60, seed=1978,
        row_range=(36, 86), col_range=(42, 98), grime_amt=0.28, quality=82,
    )
    d_alb, d_nrm, d_orm = gen_imperial_armor_set(
        tex_dir, "ds_port_dark", size=512,
        base_rgb=(0.14, 0.16, 0.18), grime_rgb=(0.06, 0.07, 0.08),
        metallic_base=0.62, rough_base=0.46, seed=1979,
        row_range=(28, 60), col_range=(32, 70), grime_amt=0.22, quality=82,
    )
    h_alb, _, _, h_emi = gen_emissive_pattern_set(tex_dir, "ds_port_haze", "ds_shaft_haze", size=512, quality=84)
    w_alb, _, _, w_emi = gen_emissive_pattern_set(tex_dir, "ds_port_slit", "ds_pinpoint_slits", size=512, quality=84)

    MAT_LIGHT, MAT_SLATE, MAT_DARK, MAT_HAZE, MAT_SLIT = 0, 1, 2, 3, 4
    mats = [
        make_pbr_mat("Mat_DSPort_ArmorLight", a_alb, a_nrm, a_orm, nrm_strength=1.28),
        make_pbr_mat("Mat_DSPort_ArmorSlate", m_alb, m_nrm, m_orm, nrm_strength=1.24),
        make_pbr_mat("Mat_DSPort_DarkSteel", d_alb, d_nrm, d_orm, nrm_strength=1.20),
        make_pbr_mat("Mat_DSPort_DeepHaze", h_alb, emi_path=h_emi, metallic=0.10, roughness=0.50, emi_str=1.65),
        make_pbr_mat("Mat_DSPort_MicroLights", w_alb, emi_path=w_emi, metallic=0.18, roughness=0.36, emi_str=3.1),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # 1. Heavily Kitbashed Trench Floor Apron (Z = 0.0..2.2m, 46m x 46m, seated flush at Z_min=0.0)
    # Recessed dark sub-deck foundation carrying shadowed pipe channels (Z = 0.0..1.15m)
    add_beveled_box(bm, uv, (46.0, 46.0, 1.15), Matrix.Translation((0.0, 0.0, 0.575)), MAT_DARK, 0.14, 1, 0.05)

    # Staggered multi-scale beveled floor armor slabs around the central exhaust housing
    apron_plates = [
        # Approach apron slabs (-Y = glTF +Z approach lane)
        (-13.5, -17.5, 16.0, 10.0, 0.95, MAT_LIGHT),
        ( 13.5, -17.5, 16.0, 10.0, 0.95, MAT_LIGHT),
        (  0.0, -19.2,  9.2,  6.4, 0.72, MAT_SLATE),
        (-16.5, -6.5,  11.5, 10.5, 1.10, MAT_SLATE),
        ( 16.5, -6.5,  11.5, 10.5, 1.10, MAT_SLATE),
        (-16.8,  5.5,  11.0, 11.5, 1.25, MAT_LIGHT),
        ( 16.8,  5.5,  11.0, 11.5, 1.25, MAT_LIGHT),
        (-10.5, -13.2,  8.0,  5.2, 1.18, MAT_LIGHT),
        ( 10.5, -13.2,  8.0,  5.2, 1.18, MAT_LIGHT),
        (  0.0, -13.4,  9.6,  4.2, 0.58, MAT_SLATE),
    ]
    for px, py, pw, pd, ph, pm in apron_plates:
        add_beveled_box(bm, uv, (pw, pd, ph), Matrix.Translation((px, py, 1.12 + ph * 0.5)), pm, 0.12, 1, 0.07)

    # Raised secondary floor detail pads & expansion seams on approach apron
    for sx in (-1.0, 1.0):
        add_beveled_box(bm, uv, (5.2, 6.4, 0.42), Matrix.Translation((sx * 14.2, -17.8, 2.28)), MAT_SLATE, 0.08, 1, 0.10)
        add_beveled_box(bm, uv, (3.4, 3.8, 0.65), Matrix.Translation((sx * 18.8, -14.2, 2.38)), MAT_LIGHT, 0.08, 1, 0.10)
        # Recessed trench approach service channel guides with tiny pinpoint status slits
        add_beveled_box(bm, uv, (1.1, 8.8, 0.52), Matrix.Translation((sx * 5.2, -16.8, 1.85)), MAT_DARK, 0.06, 1, 0.12)
        for py in (-13.6, -16.8, -20.0):
            add_beveled_box(bm, uv, (0.42, 0.72, 0.24), Matrix.Translation((sx * 5.2, py, 2.15)), MAT_SLIT, 0.02, 1, 0.30)

    # 2. Stepped Chamfered Square/Octagonal Exhaust Well Armor Housing (Z = 1.1..7.6m, HOLLOW CENTER!)
    # Outer beveled stepped octagonal casing (r=12.4 down to 9.6, hollow bore inside!)
    add_lathe(
        bm, uv,
        [
            (13.2, 1.10), (12.8, 2.60), (12.2, 2.95), (11.6, 4.90),
            (10.6, 5.25), (10.2, 6.80), (9.4, 7.20), (6.6, 7.20),
            (6.2, 6.80), (6.2, 1.20),
        ],
        segs=8, mat_idx=MAT_LIGHT,
        xform=Matrix.Rotation(math.radians(22.5), 4, "Z"),
        cap_bot=False, cap_top=False, u_rep=4.0, v_scale=0.07,
    )
    # 8 heavy beveled armored corner gusset buttresses bracing the octagonal housing
    for k in range(8):
        ang = math.radians(k * 45.0 + 22.5)
        rz = Matrix.Rotation(ang, 4, "Z")
        fin_p = [(-1.4, 0.0), (4.6, 0.0), (4.6, 1.2), (1.4, 5.6), (-1.4, 5.6)]
        xf_f = rz @ Matrix.Translation((9.8, 0.0, 1.2)) @ Matrix.Rotation(math.radians(90.0), 4, "X")
        add_tapered_prism(bm, uv, fin_p, fin_p, -0.62, 0.62, xf_f, MAT_SLATE, MAT_DARK, bevel_w=0.08, segs=1, uv_scale=0.10)
        # Bolted deck armor shoulder plates between buttresses
        add_beveled_box(
            bm, uv, (3.2, 2.2, 1.45),
            Matrix.Rotation(math.radians(k * 45.0), 4, "Z") @ Matrix.Translation((10.8, 0.0, 2.55)),
            MAT_LIGHT if k % 2 == 0 else MAT_SLATE, 0.10, 1, 0.10,
        )

    # 3. Deeply Recessed, Dark Shadowed Circular 2-Meter Armored Exhaust Bore (36 segs, NO wagon wheel!)
    # Machined outer armored rim collar seated cleanly on top of the chamfered housing (Z = 6.9..8.4m)
    rim_prof = [
        (7.80, 6.85), (7.65, 7.70), (7.10, 8.15), (5.85, 8.20),
        (5.25, 7.85), (4.75, 7.25), (4.75, 5.40), (4.35, 5.05),
        (4.35, 3.20), (4.05, 2.85), (4.05, 0.65),
    ]
    add_lathe(bm, uv, rim_prof, segs=36, mat_idx=MAT_DARK, cap_bot=False, cap_top=False, u_rep=4.0, v_scale=0.10)

    # Layered armored bezel ring cap around shaft lip (crisp light-grey contrast framing the dark abyss!)
    bezel_prof = [
        (8.65, 6.95), (8.45, 7.75), (7.75, 8.10), (7.25, 8.10), (7.10, 7.65), (7.50, 7.05),
    ]
    add_lathe(bm, uv, bezel_prof, segs=36, mat_idx=MAT_LIGHT, cap_bot=False, cap_top=False, u_rep=4.0, v_scale=0.10)

    # 16 finely detailed bolted armored shaft-collar clamps around circular rim
    for k in range(16):
        a = math.tau * k / 16.0
        rz = Matrix.Rotation(a, 4, "Z")
        add_beveled_box(bm, uv, (1.15, 0.68, 0.62), rz @ Matrix.Translation((7.75, 0.0, 8.18)), MAT_SLATE, 0.06, 1, 0.16)
        # Vertical dark internal fluted thermal baffle ribs lining the DEEP shadowed shaft walls!
        add_beveled_box(bm, uv, (0.34, 0.24, 5.6), rz @ Matrix.Translation((4.52, 0.0, 4.15)), MAT_DARK, 0.03, 1, 0.14)

    # Dark shadowed inner baffle rings stepping down the deep vertical throat
    for z_step, r_in, r_out in ((6.10, 4.46, 4.82), (4.35, 4.16, 4.52), (2.65, 3.88, 4.22)):
        add_lathe(
            bm, uv, [(r_out, z_step - 0.16), (r_in, z_step - 0.10), (r_in, z_step + 0.10), (r_out, z_step + 0.16)],
            segs=36, mat_idx=MAT_SLATE, cap_bot=False, cap_top=False, u_rep=4.0, v_scale=0.22,
        )

    # Deep bottom shaft throat (Z = 0.65..1.55m): recessed dark thermal manifold emitting eerie dim pale-cyan haze!
    haze_prof = [
        (0.05, 0.72), (4.06, 0.72), (4.06, 1.38), (3.45, 1.50), (1.80, 1.56), (0.05, 1.58),
    ]
    add_lathe(bm, uv, haze_prof, segs=36, mat_idx=MAT_HAZE, cap_bot=False, cap_top=True, u_rep=1.0, v_scale=0.14)
    # Recessed dark metal inner exhaust intake collar shadowing the outer edge of the bottom throat
    add_lathe(
        bm, uv, [(4.12, 1.45), (3.40, 1.65), (3.40, 2.05), (4.12, 2.05)],
        segs=36, mat_idx=MAT_DARK, cap_bot=False, cap_top=False,
    )

    # 4. Dense Multi-Scale ILM Kitbash Greebles: Radiator Banks, Thin 24-Seg Conduits & Service Bays!
    # 4 Sunken fine cooling-fin radiator banks around the chamfered housing (DARK recessed backing, NOT glowing cyan!)
    for ang_deg in (0.0, 90.0, 180.0, 270.0):
        rz = Matrix.Rotation(math.radians(ang_deg), 4, "Z")
        xf_l = rz @ Matrix.Translation((0.0, -10.5, 4.35)) @ Matrix.Rotation(math.radians(-24.0), 4, "X")
        add_louver_bank(
            bm, uv, 6.2, 3.8, 1.15, count=9, xform=xf_l,
            mat_frame=MAT_LIGHT, mat_fin=MAT_DARK, mat_back=MAT_DARK, tilt_deg=28.0, uv_scale=0.16,
        )

    # Twin recessed floor radiator banks along the approach apron flanks
    for sx in (-1.0, 1.0):
        add_louver_bank(
            bm, uv, 4.8, 6.4, 0.85, count=10,
            xform=Matrix.Translation((sx * 9.8, -17.6, 2.05)),
            mat_frame=MAT_SLATE, mat_fin=MAT_DARK, mat_back=MAT_DARK, tilt_deg=24.0, uv_scale=0.18,
        )

    # Thin 24-seg surface conduits & pressurized cryogenic manifolds with saddle clamps
    for r_pipe, z_pipe, rad_p in ((9.2, 7.25, 0.24), (9.8, 7.05, 0.18), (12.4, 3.85, 0.30)):
        pts = []
        n_arc = 28
        for k in range(n_arc + 1):
            a = math.radians(-150.0 + 300.0 * k / n_arc)
            pts.append(Vector((r_pipe * math.cos(a), r_pipe * math.sin(a), z_pipe)))
        add_tube_sweep(bm, uv, pts, rad_p, segs=24, mat_idx=MAT_DARK, cap_start=True, cap_end=True, v_scale=0.12)
        for k in range(0, n_arc + 1, 5):
            a = math.radians(-150.0 + 300.0 * k / n_arc)
            rz = Matrix.Rotation(a, 4, "Z")
            add_beveled_box(bm, uv, (rad_p * 2.8, 0.55, rad_p * 2.8), rz @ Matrix.Translation((r_pipe, 0.0, z_pipe)), MAT_SLATE, 0.04, 1, 0.20)

    # Bundled horizontal trench floor conduits routing from approach lane into exhaust housing
    for sx in (-1.0, 1.0):
        for ox, rad_p in ((3.2, 0.26), (3.85, 0.19), (4.35, 0.15)):
            pts_c = [
                Vector((sx * ox, -22.5, 1.48)),
                Vector((sx * ox, -13.0, 1.48)),
                Vector((sx * (ox + 1.2), -10.8, 2.85)),
                Vector((sx * (ox + 1.6), -8.8, 5.20)),
            ]
            add_tube_sweep(bm, uv, pts_c, rad_p, segs=24, mat_idx=MAT_DARK, cap_start=True, cap_end=True, v_scale=0.12)

    # Twin heavy reactor umbilical pipes descending cleanly from the rear blast bulkhead into the exhaust collar
    for sx in (-1.0, 1.0):
        for ox_off, rp in ((0.0, 0.46), (1.15, 0.28)):
            umb_pts = [
                Vector((sx * (7.2 + ox_off), 15.2, 17.5)),
                Vector((sx * (6.6 + ox_off), 11.4, 15.2)),
                Vector((sx * (5.9 + ox_off),  9.2, 10.6)),
                Vector((sx * (5.5 + ox_off),  7.2,  7.6)),
            ]
            add_tube_sweep(bm, uv, umb_pts, rp, segs=24, mat_idx=MAT_DARK, cap_start=True, cap_end=True, v_scale=0.10)
        # Cylindrical pressure manifold tank & service housing on rear apron corners (NO red bollards!)
        xf_tk = Matrix.Translation((sx * 12.2, -9.2, 3.0)) @ Matrix.Rotation(math.radians(90.0), 4, "X")
        add_lathe(bm, uv, [(1.25, -2.4), (1.35, -2.0), (1.35, 2.0), (1.25, 2.4)], segs=24, mat_idx=MAT_SLATE, xform=xf_tk)
        for ky in (-1.4, 0.0, 1.4):
            add_beveled_box(bm, uv, (2.9, 0.45, 2.2), Matrix.Translation((sx * 12.2, -9.2 + ky, 2.75)), MAT_DARK, 0.04, 1, 0.16)
        # Recessed equipment service cabinet with tiny pinpoint amber/white indicator strip
        add_beveled_box(bm, uv, (3.2, 2.6, 2.8), Matrix.Translation((sx * 13.4, 9.6, 3.6)), MAT_SLATE, 0.10, 1, 0.12)
        add_beveled_box(bm, uv, (1.8, 0.22, 0.48), Matrix.Translation((sx * 13.4, 8.28, 4.1)), MAT_SLIT, 0.02, 1, 0.24)

    # 5. Heavily Kitbashed Flanking Trench Wall Returns & Towering Sloped Rear Blast Bulkhead (+Y)
    #    Every single wall face is broken up by layered Aztek armor slabs, structural ribs, louvers & micro-greebles!
    for sx in (-1.0, 1.0):
        # Main flanking trench wall mass (X = +/-15..23, Y = -14..+22, Z = 1.1..15.5)
        w_bot = [(sx * 14.8, -14.0), (sx * 23.0, -11.5), (sx * 23.0, 22.0), (sx * 14.6, 22.0)]
        w_top = [(sx * 15.8, -10.5), (sx * 22.4,  -8.5), (sx * 22.4, 21.5), (sx * 15.4, 21.5)]
        add_tapered_prism(bm, uv, w_bot, w_top, 1.1, 15.2, Matrix.Identity(4), MAT_SLATE, MAT_LIGHT, bevel_w=0.20, segs=1, uv_scale=0.055)

        # Layered overlapping Death Star armor plates along INNER trench wall face (breaking up flat faces!)
        for pi, (py, pd, pz, ph, pm) in enumerate((
            (-6.0, 8.2, 5.2, 5.4, MAT_LIGHT),
            ( 3.2, 9.2, 4.8, 6.0, MAT_SLATE),
            (11.8, 7.6, 5.6, 6.2, MAT_LIGHT),
            (-3.5, 7.4, 11.4, 4.4, MAT_LIGHT),
            ( 5.8, 9.8, 11.8, 4.8, MAT_LIGHT),
        )):
            add_beveled_box(bm, uv, (0.95, pd, ph), Matrix.Translation((sx * 14.85, py, pz)), pm, 0.08, 1, 0.08)
        # Vertical structural bulkhead ribs & recessed louver bays along inner wall
        for ry in (-9.5, -1.2, 7.8, 14.2):
            add_beveled_box(bm, uv, (1.35, 0.78, 13.6), Matrix.Translation((sx * 14.9, ry, 8.2)), MAT_DARK, 0.06, 1, 0.10)
        # Recessed fine louver cooling vent on inner trench wall
        add_louver_bank(
            bm, uv, 4.6, 3.2, 0.85, count=7,
            xform=Matrix.Translation((sx * 14.65, -2.0, 8.0)) @ Matrix.Rotation(math.radians(sx * -90.0), 4, "Y"),
            mat_frame=MAT_SLATE, mat_fin=MAT_DARK, mat_back=MAT_DARK, tilt_deg=24.0, uv_scale=0.16,
        )
        # Upper stepped armor parapet + recessed pinpoint corridor window slit + roof kitbash boxes
        add_beveled_box(bm, uv, (5.6, 18.0, 3.2), Matrix.Translation((sx * 18.8, 6.4, 16.6)), MAT_LIGHT, 0.16, 1, 0.06)
        add_beveled_box(bm, uv, (3.8, 9.4, 1.8), Matrix.Translation((sx * 19.2, 11.2, 18.9)), MAT_SLATE, 0.12, 1, 0.08)
        add_beveled_box(bm, uv, (3.4, 5.2, 1.2), Matrix.Translation((sx * 18.8, -5.6, 15.8)), MAT_SLATE, 0.10, 1, 0.09)
        add_beveled_box(bm, uv, (0.45, 11.2, 0.88), Matrix.Translation((sx * 15.95, 6.0, 16.6)), MAT_SLIT, 0.02, 1, 0.18)
        # Forward beveled blast-wall kitbash buttress plates
        add_beveled_box(bm, uv, (5.4, 1.4, 9.8), Matrix.Translation((sx * 18.8, -11.4, 7.4)) @ Matrix.Rotation(math.radians(-18.0), 4, "X"), MAT_SLATE, 0.12, 1, 0.08)
        add_beveled_box(bm, uv, (3.2, 1.2, 5.2), Matrix.Translation((sx * 19.2, -10.8, 11.0)) @ Matrix.Rotation(math.radians(-18.0), 4, "X"), MAT_LIGHT, 0.10, 1, 0.10)

    # Towering Sloped Trench Terminus Rear Blast Bulkhead (+Y = 12.6..22.8m, rising to Z = 23.6m)
    hood_bot = [(-17.8, 13.4), (17.8, 13.4), (22.6, 22.8), (-22.6, 22.8)]
    hood_top = [(-15.2, 10.6), (15.2, 10.6), (19.6, 21.8), (-19.6, 21.8)]
    add_tapered_prism(bm, uv, hood_bot, hood_top, 1.1, 22.8, Matrix.Identity(4), MAT_LIGHT, MAT_SLATE, bevel_w=0.22, segs=1, uv_scale=0.048)

    # Dense multi-scale ILM kitbash facade on the sloped rear blast bulkhead (Z = 3..22m)!
    # 5 heavy sloped structural bulkhead ribs dividing the rear blast face into deep architectural bays
    for rx in (-12.4, -6.2, 0.0, 6.2, 12.4):
        add_beveled_box(
            bm, uv, (1.15, 2.2, 19.6),
            Matrix.Translation((rx, 11.9, 12.2)) @ Matrix.Rotation(math.radians(7.6), 4, "X"),
            MAT_DARK, 0.08, 1, 0.08,
        )
    # Overlapping staggered beveled Death Star armor panels across rear bulkhead bays
    rear_panels = [
        (-9.3, 12.5,  6.2, 4.6, 5.4, MAT_LIGHT),
        (-3.1, 12.5,  6.2, 4.8, 4.8, MAT_SLATE),
        ( 3.1, 12.5,  6.2, 4.8, 5.2, MAT_LIGHT),
        ( 9.3, 12.5,  6.2, 4.6, 5.4, MAT_SLATE),
        (-9.3, 11.7, 13.2, 4.8, 5.8, MAT_SLATE),
        (-3.1, 11.7, 13.4, 4.6, 5.2, MAT_LIGHT),
        ( 3.1, 11.7, 13.4, 4.6, 5.4, MAT_SLATE),
        ( 9.3, 11.7, 13.2, 4.8, 5.8, MAT_LIGHT),
    ]
    for rx, ry, rz, rw, rh, rm in rear_panels:
        add_beveled_box(
            bm, uv, (rw, 1.05, rh),
            Matrix.Translation((rx, ry, rz)) @ Matrix.Rotation(math.radians(7.6), 4, "X"),
            rm, 0.09, 1, 0.08,
        )
    # Recessed horizontal radiator banks & armored dark service gallery slit high on rear blast wall
    for sx in (-9.3, 9.3):
        add_louver_bank(
            bm, uv, 4.2, 3.4, 0.90, count=7,
            xform=Matrix.Translation((sx, 11.3, 15.6)) @ Matrix.Rotation(math.radians(-82.4), 4, "X"),
            mat_frame=MAT_LIGHT, mat_fin=MAT_DARK, mat_back=MAT_DARK, tilt_deg=24.0, uv_scale=0.16,
        )
    # Recessed upper armored control gallery overhang + tiny pinpoint white/amber window strip
    add_beveled_box(bm, uv, (24.0, 2.6, 2.8), Matrix.Translation((0.0, 10.6, 19.6)), MAT_DARK, 0.14, 1, 0.08)
    add_beveled_box(bm, uv, (18.6, 0.35, 0.92), Matrix.Translation((0.0, 9.28, 19.5)), MAT_SLIT, 0.02, 1, 0.16)
    # Overhanging sloped upper visor armor hood + kitbash roof boxes & comms antenna array
    add_beveled_box(bm, uv, (25.6, 3.8, 1.4), Matrix.Translation((0.0, 11.4, 21.6)), MAT_LIGHT, 0.12, 1, 0.06)
    add_beveled_box(bm, uv, (15.4, 7.6, 2.0), Matrix.Translation((0.0, 16.0, 23.6)), MAT_LIGHT, 0.16, 1, 0.06)
    add_beveled_box(bm, uv, (8.2, 4.8, 1.6), Matrix.Translation((-3.4, 16.6, 25.2)), MAT_SLATE, 0.12, 1, 0.08)
    for sx in (-10.8, 10.8):
        add_beveled_box(bm, uv, (4.8, 7.2, 2.4), Matrix.Translation((sx, 16.2, 23.4)), MAT_SLATE, 0.14, 1, 0.07)
    # Asymmetric ILM sensor spire & dish cluster on starboard blast roof
    add_lathe(
        bm, uv, [(1.4, 0.0), (1.1, 1.2), (0.48, 1.5), (0.34, 4.8), (0.12, 5.2)],
        segs=24, mat_idx=MAT_DARK, xform=Matrix.Translation((10.8, 16.2, 24.5)),
    )
    add_beveled_box(bm, uv, (2.6, 0.45, 0.45), Matrix.Translation((10.8, 16.2, 28.1)), MAT_SLATE, 0.04, 1, 0.16)

    # Strictly seat bottom at Z_min = 0.0
    z_min = min(v.co.z for v in bm.verts)
    if abs(z_min) > 1e-4:
        for v in bm.verts:
            v.co.z -= z_min

    obj = finalize_mesh_obj("DS_Exhaust_Port_AAA", bm, mats, split_angle_deg=34.0)
    out_glb = os.path.join(repo_root, "assets", "env", "ds_exhaust_port_aaa.glb")
    return export_glb_and_inspect(obj, out_glb, jpeg_quality=85)


# ===========================================================================
# 5. ASSET 2: Episode IV ILM Foam-Cast Death Star Trench Wall Panel Cluster
#    Target: 3.5k-5.5k tris, <=1.5 MB, STRICTLY inside [-0.5, +0.5]^3
#    Authentic Grant McCune / Colin Cantwell razor-crisp geometric plating,
#    sunken pipe trenches, fine louver fins, low chamfered plinths -- NO dome!
# ===========================================================================

def build_ds_trench_greeble(repo_root, tmp_dir):
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_ds_greeble")
    os.makedirs(tex_dir, exist_ok=True)

    a_alb, a_nrm, a_orm = gen_imperial_armor_set(
        tex_dir, "ds_grb_armor", size=1024,
        base_rgb=(0.57, 0.60, 0.62), grime_rgb=(0.17, 0.18, 0.19),
        metallic_base=0.22, rough_base=0.66, seed=1979,
        row_range=(36, 84), col_range=(40, 96), grime_amt=0.30, quality=84,
    )
    d_alb, d_nrm, d_orm = gen_imperial_armor_set(
        tex_dir, "ds_grb_dark", size=1024,
        base_rgb=(0.19, 0.21, 0.24), grime_rgb=(0.08, 0.09, 0.10),
        metallic_base=0.58, rough_base=0.48, seed=1980,
        row_range=(30, 68), col_range=(34, 78), grime_amt=0.24, quality=83,
    )
    w_alb, _, _, w_emi = gen_emissive_pattern_set(tex_dir, "ds_grb_slit", "ds_pinpoint_slits", size=512, quality=85)

    MAT_ARMOR, MAT_DARK, MAT_SLIT = 0, 1, 2
    mats = [
        make_pbr_mat("Mat_DSGreeble_Armor", a_alb, a_nrm, a_orm, nrm_strength=1.28),
        make_pbr_mat("Mat_DSGreeble_Dark", d_alb, d_nrm, d_orm, nrm_strength=1.22),
        make_pbr_mat("Mat_DSGreeble_Slit", w_alb, emi_path=w_emi, metallic=0.16, roughness=0.34, emi_str=2.9),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # 1. Recessed dark inner structural chassis creating deep equipment shadow trenches between plates
    add_beveled_box(bm, uv, (0.86, 0.86, 0.82), Matrix.Translation((0.0, 0.0, -0.06)), MAT_DARK, 0.012, 1, 1.35)

    # 2. TOP FACE (+Z): Authentic ILM foam-cast Death Star panel mosaic (layered thin beveled L & rect plates!)
    # Tier 1 overlapping thin beveled base plates leaving cross-shaped sunken equipment trenches!
    top_plates_t1 = [
        (-0.24, -0.23, 0.44, 0.46, 0.075),
        ( 0.25, -0.24, 0.42, 0.44, 0.065),
        (-0.23,  0.24, 0.46, 0.42, 0.070),
        ( 0.24,  0.25, 0.44, 0.40, 0.080),
        # Overlapping L-shaped armor bridge plate spanning trench edge
        (-0.04, -0.34, 0.34, 0.22, 0.055),
        ( 0.32,  0.02, 0.24, 0.34, 0.060),
    ]
    for px, py, pw, pd, ph in top_plates_t1:
        add_beveled_box(bm, uv, (pw, pd, ph), Matrix.Translation((px, py, 0.35 + ph * 0.5)), MAT_ARMOR, 0.008, 1, 1.6)

    # Tier 2 crisp low-profile chamfered turret/sensor plinths & stepped ILM armor hatches (NO round helmet dome!)
    def add_chamfer_plinth(cx, cy, z0, z1, hx, hy, ch, mat_idx=MAT_ARMOR):
        p_b = [(-hx + ch, -hy), (hx - ch, -hy), (hx, -hy + ch), (hx, hy - ch), (hx - ch, hy), (-hx + ch, hy), (-hx, hy - ch), (-hx, -hy + ch)]
        p_t = [(x * 0.84, y * 0.84) for (x, y) in p_b]
        add_tapered_prism(bm, uv, p_b, p_t, z0, z1, Matrix.Translation((cx, cy, 0.0)), mat_idx, MAT_DARK, bevel_w=0.006, segs=1, uv_scale=1.8)

    add_chamfer_plinth(-0.25, -0.23, 0.42, 0.492, 0.16, 0.17, 0.042, MAT_ARMOR)
    add_beveled_box(bm, uv, (0.16, 0.18, 0.045), Matrix.Translation((-0.25, -0.23, 0.472)), MAT_DARK, 0.005, 1, 2.0)
    add_chamfer_plinth(0.24, 0.24, 0.425, 0.486, 0.15, 0.13, 0.036, MAT_ARMOR)
    # Stepped L-shaped geometric service deck on (-X, +Y) quadrant
    add_beveled_box(bm, uv, (0.34, 0.18, 0.055), Matrix.Translation((-0.26, 0.31, 0.445)), MAT_ARMOR, 0.007, 1, 1.7)
    add_beveled_box(bm, uv, (0.16, 0.30, 0.050), Matrix.Translation((-0.34, 0.22, 0.442)), MAT_ARMOR, 0.007, 1, 1.7)
    # Low-profile recessed mechanical louver cooling bank on (+X, -Y) quadrant (7 fine fins!)
    add_louver_bank(
        bm, uv, width=0.30, depth=0.28, height=0.068, count=7,
        xform=Matrix.Translation((0.25, -0.24, 0.448)),
        mat_frame=MAT_ARMOR, mat_fin=MAT_DARK, mat_back=MAT_DARK, tilt_deg=26.0, uv_scale=2.4,
    )
    # Delicate parallel 24-seg micro-piping running cleanly through the sunken top equipment trench!
    for ox in (-0.018, 0.018, 0.052):
        pts = [Vector((ox, -0.46, 0.378)), Vector((ox, 0.46, 0.378))]
        add_tube_sweep(bm, uv, pts, 0.011, segs=24, mat_idx=MAT_DARK, cap_start=True, cap_end=True, v_scale=2.6)
    for oy in (-0.020, 0.016):
        pts = [Vector((-0.46, oy, 0.376)), Vector((0.46, oy, 0.376))]
        add_tube_sweep(bm, uv, pts, 0.010, segs=24, mat_idx=MAT_DARK, cap_start=True, cap_end=True, v_scale=2.6)
    # Crisp micro flange clamps & valve boxes along top pipe trench
    for cy in (-0.30, 0.0, 0.30):
        add_beveled_box(bm, uv, (0.10, 0.032, 0.032), Matrix.Translation((0.018, cy, 0.382)), MAT_ARMOR, 0.004, 1, 2.2)

    # 3. ALL FOUR VERTICAL WALL FACES (+/-X, +/-Y): Crisp architectural Death Star canyon wall relief!
    #    Overlapping rectangular beveled armor tiles, vertical bulkhead ribs, recessed pipe slots & tiny white slits!
    for face_i, a_deg in enumerate((0.0, 90.0, 180.0, 270.0)):
        rz = Matrix.Rotation(math.radians(a_deg), 4, "Z")
        # Lower & upper staggered beveled wall armor panels
        add_beveled_box(bm, uv, (0.44, 0.055, 0.34), rz @ Matrix.Translation((-0.23, -0.458, -0.27)), MAT_ARMOR, 0.008, 1, 1.5)
        add_beveled_box(bm, uv, (0.40, 0.055, 0.30), rz @ Matrix.Translation(( 0.24, -0.458, -0.29)), MAT_ARMOR, 0.008, 1, 1.5)
        add_beveled_box(bm, uv, (0.52, 0.052, 0.24), rz @ Matrix.Translation(( 0.14, -0.460,  0.22)), MAT_ARMOR, 0.008, 1, 1.5)
        add_beveled_box(bm, uv, (0.30, 0.058, 0.26), rz @ Matrix.Translation((-0.30, -0.462,  0.20)), MAT_ARMOR, 0.008, 1, 1.5)
        # Second-layer thin chamfered accent armor plate on wall
        add_beveled_box(bm, uv, (0.28, 0.032, 0.20), rz @ Matrix.Translation((-0.24, -0.480, -0.26)), MAT_ARMOR, 0.006, 1, 1.8)
        # Structural vertical bulkhead ribs (reads razor-sharp when stretched vertically along trench walls!)
        for mx in (-0.44, -0.02, 0.44):
            add_beveled_box(bm, uv, (0.042, 0.068, 0.88), rz @ Matrix.Translation((mx, -0.460, -0.04)), MAT_ARMOR, 0.006, 1, 1.6)
        # Recessed equatorial shadow band with tiny crisp pale-white corridor window slits
        add_beveled_box(bm, uv, (0.80, 0.028, 0.058), rz @ Matrix.Translation((0.0, -0.452, 0.01)), MAT_SLIT, 0.003, 1, 2.0)
        # Fine side cooling louver bay on alternating walls, delicate vertical pipes on the other two!
        if face_i % 2 == 0:
            add_louver_bank(
                bm, uv, width=0.26, depth=0.22, height=0.058, count=6,
                xform=rz @ Matrix.Translation((0.23, -0.466, -0.26)) @ Matrix.Rotation(math.radians(90.0), 4, "X"),
                mat_frame=MAT_ARMOR, mat_fin=MAT_DARK, mat_back=MAT_DARK, tilt_deg=24.0, uv_scale=2.4,
            )
        else:
            for px in (0.14, 0.20, 0.26):
                add_tube_sweep(
                    bm, uv, [Vector((px, -0.462, -0.44)), Vector((px, -0.462, 0.08))],
                    0.011, segs=16, mat_idx=MAT_DARK, xform=rz, cap_start=True, cap_end=True, v_scale=2.6,
                )

    # Strictly clamp inside [-0.498, +0.498]^3 for clean MultiMesh drop-in!
    for v in bm.verts:
        v.co.x = max(-0.498, min(0.498, v.co.x))
        v.co.y = max(-0.498, min(0.498, v.co.y))
        v.co.z = max(-0.498, min(0.498, v.co.z))

    obj = finalize_mesh_obj("DS_Trench_Greeble_AAA", bm, mats, split_angle_deg=34.0)
    out_glb = os.path.join(repo_root, "assets", "env", "ds_trench_greeble_aaa.glb")
    return export_glb_and_inspect(obj, out_glb, jpeg_quality=85)


# ===========================================================================
# 6. ASSET 3: Episode IV Heavy Imperial Armored Trench Overhead Bridge Span
#    Target: 4k-6k tris, <=1.5 MB, spanning 96.0m along X, centered at origin
#    Monumental beveled box-girder steel beams, recessed structural bays,
#    central armored control junction with tiny white slits -- ZERO red neon!
# ===========================================================================

def build_ds_catwalk_truss(repo_root, tmp_dir):
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_ds_catwalk")
    os.makedirs(tex_dir, exist_ok=True)

    a_alb, a_nrm, a_orm = gen_imperial_armor_set(
        tex_dir, "ds_cat_armor", size=1024,
        base_rgb=(0.45, 0.48, 0.51), grime_rgb=(0.14, 0.15, 0.17),
        metallic_base=0.36, rough_base=0.58, seed=1981,
        row_range=(42, 92), col_range=(48, 108), grime_amt=0.28, quality=84,
    )
    s_alb, s_nrm, s_orm = gen_imperial_armor_set(
        tex_dir, "ds_cat_steel", size=1024,
        base_rgb=(0.18, 0.20, 0.23), grime_rgb=(0.07, 0.08, 0.09),
        metallic_base=0.72, rough_base=0.42, seed=1982,
        row_range=(36, 78), col_range=(42, 90), grime_amt=0.22, quality=83,
    )
    w_alb, _, _, w_emi = gen_emissive_pattern_set(tex_dir, "ds_cat_slit", "ds_pinpoint_slits", size=512, quality=85)

    MAT_ARMOR, MAT_STEEL, MAT_SLIT = 0, 1, 2
    mats = [
        make_pbr_mat("Mat_DSCatwalk_Armor", a_alb, a_nrm, a_orm, nrm_strength=1.24),
        make_pbr_mat("Mat_DSCatwalk_Steel", s_alb, s_nrm, s_orm, nrm_strength=1.20),
        make_pbr_mat("Mat_DSCatwalk_SlitWin", w_alb, emi_path=w_emi, metallic=0.18, roughness=0.34, emi_str=3.2),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    span = 96.0
    half_x = span * 0.5
    half_y = 5.10  # Monumental ~11.4m deep overhead bridge span
    z_top = 3.35   # Heavy ~8.2m total structural height
    z_bot = -3.15

    # 1. Monumental Deep Beveled Armored Box-Girder Main Chords (upper & lower, front & rear)
    for sy in (-half_y, half_y):
        add_beveled_box(bm, uv, (span, 1.55, 1.48), Matrix.Translation((0.0, sy, z_top)), MAT_ARMOR, 0.14, 1, 0.07)
        add_beveled_box(bm, uv, (span - 4.0, 0.45, 0.72), Matrix.Translation((0.0, sy + (0.78 if sy > 0 else -0.78), z_top + 0.18)), MAT_STEEL, 0.0, 1, 0.09)
        add_beveled_box(bm, uv, (span, 1.75, 1.65), Matrix.Translation((0.0, sy, z_bot)), MAT_ARMOR, 0.16, 1, 0.07)
        add_beveled_box(bm, uv, (span - 4.0, 0.48, 0.78), Matrix.Translation((0.0, sy + (0.86 if sy > 0 else -0.86), z_bot - 0.15)), MAT_STEEL, 0.0, 1, 0.09)

    # Heavy recessed armored upper bridge deck & lower underside structural soffit spine
    add_beveled_box(bm, uv, (span - 4.0, half_y * 1.68, 0.85), Matrix.Translation((0.0, 0.0, z_top - 0.35)), MAT_ARMOR, 0.0, 1, 0.06)
    add_beveled_box(bm, uv, (span - 4.0, half_y * 1.42, 0.78), Matrix.Translation((0.0, 0.0, z_bot + 0.48)), MAT_STEEL, 0.0, 1, 0.06)
    # Recessed dark inner web core running mid-deck (deep shadowed architectural bay voids!)
    add_beveled_box(bm, uv, (span - 8.0, 4.4, z_top - z_bot - 1.8), Matrix.Translation((0.0, 0.0, 0.10)), MAT_STEEL, 0.0, 1, 0.06)

    # 2. Recessed Structural Bay Openings, Heavy Bulkhead Frames & Industrial Cross-Bracing Ribs (10 crisp bays, ~5.0k tris!)
    n_bays = 10
    bay_w = (span - 8.0) / n_bays
    x_start = -half_x + 4.0
    for bi in range(n_bays + 1):
        bx = x_start + bi * bay_w
        for sy in (-half_y, half_y):
            add_beveled_box(bm, uv, (1.20, 1.42, z_top - z_bot), Matrix.Translation((bx, sy, 0.10)), MAT_ARMOR, 0.10, 1, 0.09)
            add_beveled_box(bm, uv, (2.2, 0.92, 0.92), Matrix.Translation((bx, sy, z_top - 0.95)), MAT_STEEL, 0.0, 1, 0.10)
            add_beveled_box(bm, uv, (2.2, 0.92, 0.92), Matrix.Translation((bx, sy, z_bot + 1.05)), MAT_STEEL, 0.0, 1, 0.10)
        add_beveled_box(bm, uv, (1.05, half_y * 2.04, 1.05), Matrix.Translation((bx, 0.0, z_bot - 0.35)), MAT_ARMOR, 0.06, 1, 0.09)
        if bi % 2 == 0:
            add_beveled_box(bm, uv, (0.95, half_y * 1.92, 0.72), Matrix.Translation((bx, 0.0, z_top + 0.55)), MAT_STEEL, 0.05, 1, 0.10)

        if bi < n_bays:
            bx_next = x_start + (bi + 1) * bay_w
            xm = 0.5 * (bx + bx_next)
            zm = 0.10
            diag_len = math.hypot(bay_w - 0.8, z_top - z_bot - 1.2)
            ang = math.atan2(z_top - z_bot - 1.2, bay_w - 0.8) * (1.0 if bi % 2 == 0 else -1.0)
            rot_y = Matrix.Rotation(-ang, 4, "Y")
            for sy in (-half_y + 0.35, half_y - 0.35):
                add_beveled_box(bm, uv, (diag_len, 0.58, 0.56), Matrix.Translation((xm, sy, zm)) @ rot_y, MAT_STEEL, 0.05, 1, 0.10)
            for py in (-2.7, 2.7):
                add_beveled_box(bm, uv, (0.65, 1.15, 1.15), Matrix.Translation((xm, py, z_bot - 0.95)), MAT_ARMOR, 0.05, 1, 0.12)

    # 3. Central Armored Equipment / Control Junction Bulkhead House (X = -8.5..+8.5m)
    jn_bot = [(-8.6, -6.2), (8.6, -6.2), (8.6, 6.2), (-8.6, 6.2)]
    jn_top = [(-7.4, -5.6), (7.4, -5.6), (7.4, 5.6), (-7.4, 5.6)]
    add_tapered_prism(bm, uv, jn_bot, jn_top, -3.5, 4.4, Matrix.Identity(4), MAT_ARMOR, MAT_ARMOR, bevel_w=0.22, segs=1, uv_scale=0.06)
    for sy in (-1.0, 1.0):
        add_beveled_box(bm, uv, (11.2, 0.72, 1.75), Matrix.Translation((0.0, sy * 5.85, 0.75)), MAT_STEEL, 0.0, 1, 0.10)
        add_beveled_box(bm, uv, (9.4, 0.24, 0.68), Matrix.Translation((0.0, sy * 6.22, 0.75)), MAT_SLIT, 0.0, 1, 0.16)
        for sx in (-6.6, 6.6):
            add_beveled_box(bm, uv, (1.8, 0.95, 4.8), Matrix.Translation((sx, sy * 5.85, 0.45)), MAT_STEEL, 0.0, 1, 0.10)
    add_beveled_box(bm, uv, (10.4, 7.6, 1.55), Matrix.Translation((0.0, 0.0, 5.15)), MAT_STEEL, 0.12, 1, 0.08)
    add_louver_bank(
        bm, uv, 6.4, 4.6, 0.95, count=6,
        xform=Matrix.Translation((0.0, 0.0, 6.05)),
        mat_frame=MAT_ARMOR, mat_fin=MAT_STEEL, mat_back=MAT_STEEL, tilt_deg=26.0, uv_scale=0.14,
    )

    # Secondary Flanking Armored Equipment Bunkers at X = +/-26m (breaking up the 96m silhouette!)
    for sx in (-26.0, 26.0):
        add_beveled_box(bm, uv, (7.4, 11.4, 6.2), Matrix.Translation((sx, 0.0, 0.20)), MAT_ARMOR, 0.18, 1, 0.07)
        for sy in (-1.0, 1.0):
            add_beveled_box(bm, uv, (4.8, 0.42, 0.56), Matrix.Translation((sx, sy * 5.74, 0.65)), MAT_SLIT, 0.0, 1, 0.18)
        add_beveled_box(bm, uv, (4.6, 6.2, 1.35), Matrix.Translation((sx, 0.0, 3.85)), MAT_STEEL, 0.0, 1, 0.09)

    # 4. Underside Slung Industrial 24-Seg Conduits (3 varied-diameter pipes spanning trench!)
    for py, pr in ((-2.7, 0.46), (0.0, 0.34), (2.7, 0.46)):
        add_tube_sweep(
            bm, uv,
            [Vector((-half_x + 1.2, py, z_bot - 1.05)), Vector((half_x - 1.2, py, z_bot - 1.05))],
            pr, segs=24, mat_idx=MAT_STEEL, cap_start=True, cap_end=True, v_scale=0.06,
        )

    # 5. Heavy Sloped Trench-Wall Anchor Abutments at X = +/-44..48m
    for sx in (-1.0, 1.0):
        ab_bot = [(sx * 43.2, -5.9), (sx * 48.0, -5.9), (sx * 48.0, 5.9), (sx * 43.2, 5.9)]
        ab_top = [(sx * 44.4, -5.6), (sx * 48.0, -5.6), (sx * 48.0, 5.6), (sx * 44.4, 5.6)]
        add_tapered_prism(bm, uv, ab_bot, ab_top, -4.4, 4.4, Matrix.Identity(4), MAT_ARMOR, MAT_STEEL, bevel_w=0.22, segs=1, uv_scale=0.06)

    obj = finalize_mesh_obj("DS_Catwalk_Truss_AAA", bm, mats, split_angle_deg=36.0)
    out_glb = os.path.join(repo_root, "assets", "env", "ds_catwalk_truss_aaa.glb")
    return export_glb_and_inspect(obj, out_glb, jpeg_quality=85)


# ===========================================================================
# 7. ASSET 4: Episode VI Mon Calamari MC80 Liberty Star Cruiser
#    Target: 28k-38k tris, <=4.0 MB, NOSE pointing -Z (Blender +Y), ~300m long
#    Sleek pale silver-ivory sculpted teardrop cruiser, sweeping blended
#    airfoil wings w/ cigar pods, pinpoint window rows, 10 shrouded blue-white
#    engine bells recessed deeply INSIDE rear armor cowl!
# ===========================================================================

def build_mc80_liberty(repo_root, tmp_dir):
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_mc80")
    os.makedirs(tex_dir, exist_ok=True)

    h_alb, h_nrm, h_orm = gen_moncal_silver_ivory_set(
        tex_dir, "mc80_hull", size=2048, base_rgb=(0.74, 0.75, 0.73), seed=1983, quality=84,
    )
    f_alb, f_nrm, f_orm = gen_moncal_silver_ivory_set(
        tex_dir, "mc80_fair", size=1024, base_rgb=(0.80, 0.81, 0.79), seed=1984, quality=84,
    )
    c_alb, c_nrm, c_orm = gen_imperial_armor_set(
        tex_dir, "mc80_cowl", size=1024,
        base_rgb=(0.20, 0.22, 0.25), grime_rgb=(0.09, 0.10, 0.11),
        metallic_base=0.60, rough_base=0.46, seed=1985,
        row_range=(44, 96), col_range=(48, 110), grime_amt=0.22, quality=83,
    )
    w_alb, _, _, w_emi = gen_emissive_pattern_set(tex_dir, "mc80_win", "mc80_pinpoint_win", size=1024, quality=86)
    e_alb, _, _, e_emi = gen_emissive_pattern_set(tex_dir, "mc80_eng", "mc80_blue_engine", size=512, quality=86)

    MAT_HULL, MAT_FAIR, MAT_COWL, MAT_WIN, MAT_ENG = 0, 1, 2, 3, 4
    mats = [
        make_pbr_mat("Mat_MC80_SilverIvory", h_alb, h_nrm, h_orm, nrm_strength=1.15),
        make_pbr_mat("Mat_MC80_Fairing", f_alb, f_nrm, f_orm, nrm_strength=1.12),
        make_pbr_mat("Mat_MC80_DarkCowl", c_alb, c_nrm, c_orm, nrm_strength=1.16),
        make_pbr_mat("Mat_MC80_PinpointWin", w_alb, emi_path=w_emi, metallic=0.12, roughness=0.30, emi_str=5.2),
        make_pbr_mat("Mat_MC80_BlueWhiteEngine", e_alb, emi_path=e_emi, metallic=0.08, roughness=0.22, emi_str=4.2),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # Helper: sleek graceful Episode VI Liberty fuselage envelope (Y = -146 at stern .. +152 at crisp prow!)
    def hull_dims(tv):
        y = -146.0 + tv * 298.0
        s_env = math.sin(max(0.0, min(1.0, tv)) * math.pi)
        # Sleek elongated nautical/aquatic teardrop: widest at tv ~ 0.38, long graceful prow taper!
        skew = (1.0 - 0.34 * tv) ** 0.78
        rx = 34.5 * (s_env ** 0.62) * (0.76 + 0.44 * skew)
        rz_d = 19.2 * (s_env ** 0.68) * (0.80 + 0.32 * skew)
        rz_v = 14.8 * (s_env ** 0.72) * (0.78 + 0.30 * skew)
        # Sculpted tapered stern shroud cowl framing the recessed engine bay (tv < 0.14)
        if tv < 0.14:
            st = tv / 0.14
            rx = max(rx, 25.5 * (0.74 + 0.26 * st))
            rz_d = max(rz_d, 13.8 * (0.78 + 0.22 * st))
            rz_v = max(rz_v, 11.2 * (0.78 + 0.22 * st))
        return y, rx, rz_d, rz_v

    # 1. Primary Sculpted Streamlined Teardrop Main Hull (48 radial x 44 longitudinal segs!)
    #    Smoothly integrated low-profile organic armor swells & recessed equatorial window groove!
    def main_hull_fn(tv, theta):
        y, rx, rzd, rzv = hull_dims(tv)
        c = math.cos(theta)
        s = math.sin(theta)
        rz = rzd if s >= 0.0 else rzv

        # Subtle smoothly blended organic sculptural swells (aerodynamic, flowing -- NOT lumpy tumors!)
        dorsal_ridge = math.exp(-((tv - 0.48) / 0.26) ** 2) * max(0.0, s) ** 2.4 * 3.8
        fwd_swell = math.exp(-((tv - 0.74) / 0.14) ** 2) * max(0.0, s) ** 2.0 * 2.1
        aft_cowl = math.exp(-((tv - 0.16) / 0.12) ** 2) * (0.5 + 0.5 * abs(c)) * 2.2
        flank_blend = math.exp(-((tv - 0.42) / 0.18) ** 2) * (abs(c) ** 2.5) * 4.2  # Wing-root fillet swell!

        # Crisp recessed equatorial viewport groove tracing both flanks
        eq_band = abs(s)
        trench_in = 0.0
        if 0.16 < tv < 0.90 and eq_band < 0.11:
            trench_in = (1.0 - eq_band / 0.11) * 1.9 * math.sin((tv - 0.16) / 0.74 * math.pi)

        # Deeply recessed stern engine bay pocket at tv < 0.05 (cowl overhangs the recessed engine cluster!)
        if tv < 0.045:
            kt = 1.0 - (tv / 0.045)
            rx *= (1.0 - 0.10 * kt)
            rz *= (1.0 - 0.12 * kt)

        x = (rx + flank_blend + aft_cowl * 0.6 - trench_in) * c
        z = (rz + dorsal_ridge + fwd_swell + aft_cowl * 0.35) * s
        # Subtle regal upward prow camber
        z += 2.6 * math.sin(tv * math.pi) * (tv - 0.38)
        return (x, y, z)

    def main_hull_mat(tv, theta):
        if 0.17 < tv < 0.89 and abs(math.sin(theta)) < 0.068:
            return MAT_COWL
        return MAT_HULL

    # Open stern end (cap_start=False) so we build a DEEP recessed shadowed stern engine cavern!
    add_sculpted_shell(
        bm, uv, main_hull_fn, u_segs=48, v_segs=44, mat_idx=MAT_HULL,
        u_rep=4.0, v_rep=5.0, cap_start=False, cap_end=True, mat_fn=main_hull_mat,
    )

    # Recessed dark shadowed stern engine bay interior cavity wall (Y = -146 inward to -130!)
    def stern_cavity_fn(tv, theta):
        # tv=0 at cowl lip (Y=-146), tv=1 at recessed engine bulkhead (Y=-131)
        y0, rx0, rzd0, rzv0 = hull_dims(0.0)
        c = math.cos(theta)
        s = math.sin(theta)
        rz0 = rzd0 if s >= 0.0 else rzv0
        shrink = 0.86 - 0.14 * tv
        y = -146.0 + tv * 15.0
        if tv > 0.88:
            # Close recessed bulkhead cleanly
            st = (1.0 - tv) / 0.12
            shrink *= st
        return (rx0 * shrink * c, y, rz0 * shrink * s - 0.8)

    add_sculpted_shell(
        bm, uv, stern_cavity_fn, u_segs=40, v_segs=10, mat_idx=MAT_COWL,
        u_rep=3.0, v_rep=1.5, cap_start=False, cap_end=True,
    )

    # Delicate pinpoint warm-white/amber equatorial & upper-shoulder window ribbons tracing contour recesses!
    for sx in (-1.0, 1.0):
        pts_w = []
        pts_hi = []
        for k in range(28):
            tv = 0.16 + 0.74 * (k / 27.0)
            y, rx, rzd, _ = hull_dims(tv)
            flank_b = math.exp(-((tv - 0.42) / 0.18) ** 2) * 4.2
            z_cam = 2.6 * math.sin(tv * math.pi) * (tv - 0.38)
            pts_w.append(Vector((sx * (rx + flank_b - 0.35), y, z_cam)))
            if 0.22 < tv < 0.88:
                ang_sh = math.radians(32.0)
                pts_hi.append(Vector((sx * ((rx + flank_b * 0.5) * math.cos(ang_sh) + 0.35), y, rzd * math.sin(ang_sh) + z_cam + 0.55)))
        add_tube_sweep(bm, uv, pts_w, 1.45, segs=10, mat_idx=MAT_WIN, cap_start=True, cap_end=True, u_rep=1.0, v_scale=0.018)
        add_tube_sweep(bm, uv, pts_hi, 1.05, segs=8, mat_idx=MAT_WIN, cap_start=True, cap_end=True, u_rep=1.0, v_scale=0.018)

    # 2. Integrated Sweeping Midship Lateral Airfoil Wing-Fins & Sleek Cigar Wingtip Pods!
    #    Generous smooth organic root-fairing fillet blending wing cleanly out of mid-hull flanks!
    for sx in (-1.0, 1.0):
        def wing_fn(tv, theta, side=sx):
            # tv=0 deeply embedded inside mid-hull (X=18), sweeping gracefully out to X=96!
            ax = 18.0 + tv * 78.0
            # Graceful swept planform like 1983 ILM Liberty studio miniature
            y_center = -8.0 - tv * 36.0 - 5.0 * (tv ** 2)
            # Wide flared organic root fairing smoothly narrowing to sleek mid-wing airfoil
            root_flare = 16.0 * math.exp(-((tv / 0.24) ** 2))
            chord_half = 26.0 * (1.0 - 0.42 * tv) + root_flare
            thick_root = 5.2 * math.exp(-((tv / 0.22) ** 2))
            thick_half = 5.8 * (1.0 - 0.56 * tv) + thick_root
            c = math.cos(theta)
            s = math.sin(theta)
            # True sculpted airfoil section: rounded leading edge (+c), sleeker trailing edge (-c)
            y = y_center + chord_half * c
            airfoil_t = thick_half * s * (0.92 + 0.22 * c - 0.10 * (c * c))
            z = -1.2 - tv * 3.8 + airfoil_t
            return (side * ax, y, z)

        add_sculpted_shell(
            bm, uv, wing_fn, u_segs=32, v_segs=20, mat_idx=MAT_HULL,
            u_rep=3.0, v_rep=2.5, cap_start=False, cap_end=True,
        )

        # Delicate leading-edge contour window strip tucked into dark wing leading groove
        w_le_pts = []
        for k in range(12):
            tv = 0.18 + 0.72 * (k / 11.0)
            ax = 18.0 + tv * 78.0
            yc = -8.0 - tv * 36.0 - 5.0 * (tv ** 2)
            ch = 26.0 * (1.0 - 0.42 * tv) + 16.0 * math.exp(-((tv / 0.24) ** 2))
            w_le_pts.append(Vector((sx * ax, yc + ch * 0.94, -1.2 - tv * 3.8)))
        add_tube_sweep(bm, uv, w_le_pts, 0.58, segs=10, mat_idx=MAT_WIN, cap_start=True, cap_end=True, v_scale=0.18)

        # Smoothly blended streamlined mid-wing armor fairing spine (low-profile, integrated!)
        def mid_fair_fn(tv, theta, side=sx):
            s_env = math.sin(tv * math.pi)
            y = -62.0 + tv * 66.0
            rx = 8.4 * (s_env ** 0.65)
            rz = 5.2 * (s_env ** 0.70)
            return (side * (58.0 + rx * math.cos(theta)), y, -2.2 + rz * math.sin(theta))

        add_sculpted_shell(
            bm, uv, mid_fair_fn, u_segs=24, v_segs=14, mat_idx=MAT_FAIR,
            u_rep=2.0, v_rep=2.0, cap_start=True, cap_end=True,
        )

        # Sleek Streamlined Cigar-Shaped Wingtip Weapon/Sensor Pod (X = +/-97m, length 86m!)
        def wingpod_fn(tv, theta, side=sx):
            s_env = math.sin(tv * math.pi)
            y = -88.0 + tv * 86.0
            # Sleek tapered torpedo/cigar profile (NOT chunky ovoid stub!)
            rx = 6.8 * (s_env ** 0.58) * (0.86 + 0.20 * (1.0 - tv))
            rz = 6.0 * (s_env ** 0.62) * (0.86 + 0.20 * (1.0 - tv))
            return (side * (97.0 + rx * math.cos(theta)), y, -5.0 + rz * math.sin(theta))

        add_sculpted_shell(
            bm, uv, wingpod_fn, u_segs=28, v_segs=20, mat_idx=MAT_FAIR,
            u_rep=2.5, v_rep=2.5, cap_start=True, cap_end=True,
        )
        # Forward tapered sensor needle & dark recessed emitter collar on wingtip pod
        xf_wp_fwd = Matrix.Translation((sx * 97.0, -3.5, -5.0)) @ Matrix.Rotation(math.radians(-90.0), 4, "X")
        add_lathe(bm, uv, [(3.2, 0.0), (2.4, 3.2), (1.2, 5.2), (0.35, 6.2)], segs=24, mat_idx=MAT_COWL, xform=xf_wp_fwd, cap_bot=False, cap_top=True)
        # Delicate recessed pinpoint sensor ring around pod nose
        add_lathe(bm, uv, [(3.9, -6.2), (4.0, -4.6), (3.8, -3.8)], segs=24, mat_idx=MAT_WIN, xform=xf_wp_fwd, cap_bot=False, cap_top=False)
        # Shrouded wingtip aft pale blue-white vernier thruster recessed inside tapered pod tail!
        xf_wp_aft = Matrix.Translation((sx * 97.0, -84.0, -5.0)) @ Matrix.Rotation(math.radians(90.0), 4, "X")
        add_lathe(bm, uv, [(4.2, -1.5), (3.8, 2.2), (3.2, 3.6), (2.6, 2.2)], segs=24, mat_idx=MAT_COWL, xform=xf_wp_aft, cap_bot=False, cap_top=False)
        add_lathe(bm, uv, [(2.6, 1.4), (2.4, 2.4), (0.8, 2.8)], segs=24, mat_idx=MAT_ENG, xform=xf_wp_aft, cap_bot=False, cap_top=True)

    # 3. Smoothly Blended, Low-Profile Organic Armor Fairings / Blisters (Aerodynamic, hugging hull!)
    def add_low_fairing(cx, cy, cz, rx, ry, rz, mat_idx=MAT_FAIR, add_win=False, segs_u=26, segs_v=14):
        def b_fn(tv, theta):
            s_env = math.sin(tv * math.pi)
            y = cy - ry + tv * (2.0 * ry)
            # Sleek flattened teardrop blend tapering smoothly into hull contour
            r_x = rx * (s_env ** 0.64)
            r_z = rz * (s_env ** 0.68)
            return (cx + r_x * math.cos(theta), y, cz + r_z * math.sin(theta))
        add_sculpted_shell(bm, uv, b_fn, u_segs=segs_u, v_segs=segs_v, mat_idx=mat_idx, u_rep=2.0, v_rep=2.0)
        if add_win:
            w_pts = []
            for k in range(13):
                u_a = math.radians(-58.0 + 116.0 * k / 12.0)
                w_pts.append(Vector((cx + rx * 0.94 * math.sin(u_a), cy + ry * 0.80 * math.cos(u_a), cz + rz * 0.22)))
            add_tube_sweep(bm, uv, w_pts, min(rx, rz) * 0.16, segs=10, mat_idx=MAT_WIN, cap_start=True, cap_end=True, v_scale=0.032)

    # Sleek dorsal contour fairings (hugging the hull, smoothly tapered aft without sharp step edges!)
    add_low_fairing(0.0,  94.0, 10.6, 12.2, 38.0, 4.4, MAT_FAIR, add_win=True, segs_u=28, segs_v=14)
    add_low_fairing(0.0,  38.0, 16.5, 17.5, 48.0, 5.0, MAT_FAIR, add_win=True, segs_u=28, segs_v=14)
    add_low_fairing(0.0, -18.0, 18.0, 18.5, 48.0, 5.2, MAT_HULL, add_win=True, segs_u=28, segs_v=14)
    add_low_fairing(0.0, -82.0, 13.8, 16.0, 46.0, 4.4, MAT_FAIR, add_win=False, segs_u=28, segs_v=14)

    # Flanking low-profile sleek shoulder & belly armor fairings
    for sx in (-1.0, 1.0):
        add_low_fairing(sx * 14.5,  64.0,  7.8,  8.6, 32.0, 4.2, MAT_FAIR, add_win=True)
        add_low_fairing(sx * 21.0,  16.0, 10.2, 10.0, 38.0, 4.6, MAT_FAIR, add_win=False)
        add_low_fairing(sx * 19.5, -58.0,  9.2, 10.2, 34.0, 4.5, MAT_FAIR, add_win=True)
        add_low_fairing(sx * 13.5,  28.0, -11.0,  9.4, 34.0, 4.4, MAT_FAIR, add_win=False)
        add_low_fairing(sx * 16.0, -48.0, -10.5, 10.5, 36.0, 4.6, MAT_FAIR, add_win=False)

    # Central ventral keel fairing + recessed illuminated docking bay slot
    add_low_fairing(0.0,  16.0, -13.6, 14.5, 48.0, 4.8, MAT_HULL, add_win=False, segs_u=28, segs_v=14)
    add_low_fairing(0.0, -64.0, -12.4, 13.5, 36.0, 4.6, MAT_FAIR, add_win=False, segs_u=24, segs_v=12)
    add_beveled_box(bm, uv, (11.0, 24.0, 2.8), Matrix.Translation((0.0, 22.0, -17.2)), MAT_COWL, 0.35, 1, 0.08)
    add_beveled_box(bm, uv, (7.6, 18.5, 0.55), Matrix.Translation((0.0, 22.0, -17.6)), MAT_WIN, 0.08, 1, 0.14)

    # 4. Authentic Aft-Dorsal Command Bridge Tower / Pod (Regal streamlined Liberty dorsal bridge!)
    # Sculpted streamlined raked bridge dorsal pylon blending cleanly from hull
    def bridge_pylon_fn(tv, theta):
        # tv=0 at base (Z=18.5), tv=1 at bridge pod seat (Z=28.5)
        z = 18.5 + tv * 10.2
        yc = -44.0 + tv * 4.5
        rx = 9.2 * (1.0 - 0.36 * tv)
        ry = 22.0 * (1.0 - 0.38 * tv)
        return (rx * math.cos(theta), yc + ry * math.sin(theta), z)

    add_sculpted_shell(bm, uv, bridge_pylon_fn, u_segs=28, v_segs=10, mat_idx=MAT_HULL, u_rep=2.5, v_rep=1.5, cap_start=False, cap_end=True)
    # Sculpted oval command bridge pod crown with recessed wrap-around illuminated viewport strip!
    add_low_fairing(0.0, -39.5, 29.2, 8.6, 15.5, 4.4, MAT_FAIR, add_win=False, segs_u=28, segs_v=14)
    # Recessed dark bridge viewport groove + wrap-around pinpoint illuminated panoramic strip
    br_pts = []
    for k in range(17):
        a = math.radians(-82.0 + 164.0 * k / 16.0)
        br_pts.append(Vector((8.35 * math.sin(a), -39.5 + 14.6 * math.cos(a), 29.4)))
    add_tube_sweep(bm, uv, br_pts, 0.85, segs=10, mat_idx=MAT_COWL, cap_start=True, cap_end=True)
    br_win_pts = []
    for k in range(17):
        a = math.radians(-82.0 + 164.0 * k / 16.0)
        br_win_pts.append(Vector((8.65 * math.sin(a), -39.5 + 15.1 * math.cos(a), 29.4)))
    add_tube_sweep(bm, uv, br_win_pts, 0.78, segs=10, mat_idx=MAT_WIN, cap_start=True, cap_end=True, v_scale=0.045)

    # Subtle low-profile organic turbolaser emplacements (12 sleek hull blisters with fine twin barrels)
    gun_sites = [
        (0.0, 114.0, 10.8, 1.0),
        (-12.0, 82.0, 12.2, 1.0), (12.0, 82.0, 12.2, 1.0),
        (-20.0, 32.0, 14.8, 1.0), (20.0, 32.0, 14.8, 1.0),
        (-48.0, -14.0, 4.2, 1.0), (48.0, -14.0, 4.2, 1.0),
        (-18.0, -84.0, 14.0, 1.0), (18.0, -84.0, 14.0, 1.0),
        (0.0, 74.0, -12.0, -1.0),
        (-16.0, 14.0, -13.6, -1.0), (16.0, 14.0, -13.6, -1.0),
    ]
    for gx, gy, gz, dir_z in gun_sites:
        rot_x = Matrix.Identity(4) if dir_z > 0 else Matrix.Rotation(math.pi, 4, "X")
        xf_g = Matrix.Translation((gx, gy, gz)) @ rot_x
        add_lathe(
            bm, uv, [(2.8, -0.5), (2.6, 0.7), (2.0, 1.5), (1.1, 1.9), (0.2, 2.0)],
            segs=16, mat_idx=MAT_FAIR, xform=xf_g, cap_bot=False, cap_top=True,
        )
        for bx in (-0.65, 0.65):
            add_tube_sweep(
                bm, uv, [Vector((bx, 0.6, 1.2)), Vector((bx, 3.6, 1.35))],
                [0.28, 0.16], segs=10, mat_idx=MAT_COWL, xform=xf_g, cap_start=False, cap_end=True,
            )

    # 5. Film-Accurate Deeply Shrouded Stern Engine Cluster (10 varied-diameter bells RECESSED INSIDE cowl!)
    #    Bright pale blue-white / soft ice-cyan-white incandescent inner cores (authentic ROTJ Mon Cal look!)
    def add_shrouded_mc80_bell(nx, ny, nz, radius, depth, segs=28):
        xf_n = Matrix.Translation((nx, ny, nz)) @ Matrix.Rotation(math.radians(90.0), 4, "X")
        # Dark recessed outer shroud bell seated cleanly INSIDE the sculpted rear armor cowl (NOT protruding cans!)
        bell_prof = [
            (radius * 1.08, -3.5),
            (radius * 1.04, 0.0),
            (radius * 0.96, depth * 0.72),
            (radius * 0.88, depth),
            (radius * 0.78, depth),
            (radius * 0.72, depth * 0.50),
        ]
        add_lathe(bm, uv, bell_prof, segs=segs, mat_idx=MAT_COWL, xform=xf_n, cap_bot=False, cap_top=False, u_rep=2.0, v_scale=0.12)
        # Bright pale blue-white incandescent recessed inner engine core
        add_lathe(
            bm, uv, [(radius * 0.73, depth * 0.42), (radius * 0.70, depth * 0.68), (radius * 0.25, depth * 0.78)],
            segs=segs, mat_idx=MAT_ENG, xform=xf_n, cap_bot=False, cap_top=True, u_rep=1.0, v_scale=0.16,
        )

    # Asymmetric, varied-diameter 10-engine cluster nestled deeply inside the stern cowl (Y = -140..-134!)
    stern_cluster = [
        # 3 primary varied main drives deeply recessed in central stern cavity
        (  0.0, -138.0,  2.2, 5.6, 6.2, 32),
        (-10.2, -137.0, -3.2, 4.9, 5.8, 28),
        ( 10.6, -137.5, -2.4, 5.1, 6.0, 28),
        # 4 medium asymmetric mid-ring thrusters tucked cleanly inside stern shroud
        (-10.8, -136.5,  6.2, 3.6, 5.2, 24),
        (  9.8, -136.0,  6.6, 3.4, 5.0, 24),
        (-18.4, -134.5, -0.4, 3.9, 5.4, 24),
        ( 18.8, -134.8,  0.6, 3.7, 5.2, 24),
        # 3 smaller auxiliary stern vernier bells completing the iconic 10-bell cluster
        ( -2.2, -136.5, -7.8, 3.0, 4.8, 24),
        (  6.4, -135.8, -8.0, 2.7, 4.6, 24),
        (-17.2, -133.5, -6.2, 2.5, 4.5, 24),
    ]
    for ex, ey, ez, er, ed, es in stern_cluster:
        add_shrouded_mc80_bell(ex, ey, ez, er, ed, segs=es)

    obj = finalize_mesh_obj("MC80_Liberty_Hull", bm, mats, split_angle_deg=54.0)
    out_glb = os.path.join(repo_root, "assets", "env", "mc80_liberty_aaa.glb")
    return export_glb_and_inspect(obj, out_glb, jpeg_quality=85)


# ===========================================================================
# 8. ASSET 5: Imperial KDY Interdictor-Class Star Destroyer
#    Target: 28k-36k tris, <=4.5 MB, NOSE pointing -Z (Blender +Y), ~310m long
#    EXACT 6 NAMED MESHES: Interdictor_Hull, Sub_Bridge, Sub_GravWell_1..4
#    Broad menacing pale-cool-white KDY dagger, tall commanding ISD bridge
#    tower, industrial dark-gunmetal armored gravity wells w/ subtle ice-blue
#    emitter slits (NO purple disco balls!), bright blue-white ion bank!
# ===========================================================================

def build_interdictor(repo_root, tmp_dir):
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_interdictor")
    os.makedirs(tex_dir, exist_ok=True)

    h_alb, h_nrm, h_orm = gen_imperial_armor_set(
        tex_dir, "imp_hull", size=2048,
        base_rgb=(0.76, 0.78, 0.81), grime_rgb=(0.35, 0.38, 0.42),
        metallic_base=0.22, rough_base=0.58, seed=197704,
        row_range=(48, 116), col_range=(58, 146), grime_amt=0.18, quality=81,
    )
    t_alb, t_nrm, t_orm, t_emi = gen_pinpoint_window_set(
        tex_dir, "imp_trench", size=1024,
        base_rgb=(0.20, 0.23, 0.27),
        win_col_a=(0.94, 0.97, 1.00), win_col_b=(0.76, 0.88, 1.00), win_col_c=(1.00, 0.92, 0.76),
        density=0.68, micro_city=False, seed=197705, quality=82,
    )
    g_alb, g_nrm, g_orm = gen_imperial_armor_set(
        tex_dir, "imp_gun", size=1024,
        base_rgb=(0.22, 0.25, 0.29), grime_rgb=(0.09, 0.10, 0.12),
        metallic_base=0.68, rough_base=0.42, seed=197706,
        row_range=(38, 86), col_range=(44, 98), grime_amt=0.20, quality=80,
    )
    gw_alb, gw_nrm, gw_orm, gw_emi = gen_emissive_pattern_set(tex_dir, "imp_gravslit", "imp_grav_slit", size=1024, quality=80)
    e_alb, _, _, e_emi = gen_emissive_pattern_set(tex_dir, "imp_ion", "imp_ion_blue", size=512, quality=84)

    MAT_HULL, MAT_TRENCH, MAT_GUN, MAT_GRAV, MAT_ION = 0, 1, 2, 3, 4
    mats = [
        make_pbr_mat("Mat_Imp_KDY_Hull", h_alb, h_nrm, h_orm, nrm_strength=1.22),
        make_pbr_mat("Mat_Imp_TrenchPinpoint", t_alb, t_nrm, t_orm, emi_path=t_emi, nrm_strength=1.18, emi_str=3.6),
        make_pbr_mat("Mat_Imp_DarkTitanium", g_alb, g_nrm, g_orm, nrm_strength=1.18),
        make_pbr_mat("Mat_Imp_GravSlit", gw_alb, gw_nrm, gw_orm, emi_path=gw_emi, nrm_strength=1.24, emi_str=3.0),
        make_pbr_mat("Mat_Imp_IonThruster", e_alb, emi_path=e_emi, metallic=0.08, roughness=0.20, emi_str=4.2),
    ]

    # --- A. Main Hull Mesh (Interdictor_Hull) ---
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # Broad, menacing KDY Star Destroyer dagger envelope (Length 310m, broad aft beam ~190m!)
    def wedge_hw(y):
        if y >= 155.0:
            return 2.6
        if y >= -118.0:
            t = (155.0 - y) / 273.0
            return 2.6 + 92.4 * (t ** 0.96)
        # Classic KDY stern transom chamfer tuck from Y=-118 to -146
        t2 = (-118.0 - y) / 28.0
        return 95.0 - 12.5 * t2

    # 1. Sculpted Broad-Shouldered Upper & Lower Beveled KDY Dagger Hulls w/ Deep Notched Side Brim Trenches!
    y_stations = [155.0, 128.0, 90.0, 46.0, 4.0, -40.0, -82.0, -118.0, -146.0]
    hull_rings = []
    for y in y_stations:
        t = (155.0 - y) / 301.0
        hw = wedge_hw(y)
        z_top_c = 2.0 + 18.8 * (t ** 0.90)
        z_top_e = 1.1 + 5.2 * t
        z_tr_t = 0.72 + 4.0 * t
        z_tr_b = -0.72 - 4.0 * t
        z_bot_e = -1.1 - 5.2 * t
        z_bot_c = -2.0 - 17.6 * (t ** 0.90)
        in_tr = max(1.0, hw * 0.095)  # Deep iconic notched side brim trench!
        pts_ring = [
            Vector((0.0, y, z_top_c)),
            Vector((hw * 0.54, y, 0.5 * (z_top_c + z_top_e) + 1.0 * t)),
            Vector((hw, y, z_top_e)),
            Vector((hw - in_tr, y, z_tr_t)),
            Vector((hw - in_tr, y, z_tr_b)),
            Vector((hw, y, z_bot_e)),
            Vector((hw * 0.54, y, 0.5 * (z_bot_c + z_bot_e) - 1.0 * t)),
            Vector((0.0, y, z_bot_c)),
            Vector((-hw * 0.54, y, 0.5 * (z_bot_c + z_bot_e) - 1.0 * t)),
            Vector((-hw, y, z_bot_e)),
            Vector((-(hw - in_tr), y, z_tr_b)),
            Vector((-(hw - in_tr), y, z_tr_t)),
            Vector((-hw, y, z_top_e)),
            Vector((-hw * 0.54, y, 0.5 * (z_top_c + z_top_e) + 1.0 * t)),
        ]
        hull_rings.append([bm.verts.new(p) for p in pts_ring])

    m_ring = len(hull_rings[0])
    trench_edges = {3, 10}
    brim_walls = {2, 4, 9, 11}
    for si in range(len(y_stations) - 1):
        r0, r1 = hull_rings[si], hull_rings[si + 1]
        for k in range(m_ring):
            k1 = (k + 1) % m_ring
            f = bm.faces.new((r0[k], r0[k1], r1[k1], r1[k]))
            if k in trench_edges:
                f.material_index = MAT_TRENCH
            elif k in brim_walls:
                f.material_index = MAT_GUN
            else:
                f.material_index = MAT_HULL
            f.smooth = True
            for lp in f.loops:
                p = lp.vert.co
                if k in trench_edges or k in brim_walls:
                    lp[uv].uv = (p.y * 0.024, p.z * 0.068)
                else:
                    lp[uv].uv = (p.x * 0.015, p.y * 0.015)

    # Cap crisp bow nose & recessed stern transom
    c_bow = bm.verts.new(Vector((0.0, 156.0, 0.0)))
    for k in range(m_ring):
        k1 = (k + 1) % m_ring
        f = bm.faces.new((c_bow, hull_rings[0][k1], hull_rings[0][k]))
        f.material_index = MAT_HULL
        f.smooth = True
        for lp in f.loops:
            lp[uv].uv = (lp.vert.co.x * 0.02, lp.vert.co.z * 0.02)

    c_aft = bm.verts.new(Vector((0.0, -146.5, 0.0)))
    for k in range(m_ring):
        k1 = (k + 1) % m_ring
        f = bm.faces.new((c_aft, hull_rings[-1][k], hull_rings[-1][k1]))
        f.material_index = MAT_GUN
        f.smooth = True
        for lp in f.loops:
            lp[uv].uv = (lp.vert.co.x * 0.02, lp.vert.co.z * 0.02)

    # 2. Richly Greebled Notched Side Brim Trenches & Iconic Stepped KDY Arrowhead Hull Deck Terraces!
    for sx in (-1.0, 1.0):
        # 18 staggered mechanical bay modules & structural truss ribs lining both deep side brim trenches
        for gi in range(18):
            gy = 122.0 - gi * 14.5
            hw = wedge_hw(gy)
            t = (155.0 - gy) / 301.0
            in_x = hw - max(1.2, hw * 0.072)
            h_tr = 1.6 + 6.4 * t
            add_beveled_box(
                bm, uv, (2.8 + 2.4 * t, 8.2 + (gi % 3) * 2.2, h_tr * 0.72),
                Matrix.Translation((sx * in_x, gy, 0.0)) @ Matrix.Rotation(math.radians(sx * -18.5), 4, "Z"),
                MAT_TRENCH if gi % 2 == 0 else MAT_GUN, 0.16, 1, 0.05,
            )
            # Crisp vertical structural rib mullions framing brim trench bays
            if gi % 2 == 1:
                add_beveled_box(
                    bm, uv, (3.6 + 2.0 * t, 1.25, h_tr * 0.96),
                    Matrix.Translation((sx * (hw - max(0.8, hw * 0.04)), gy - 4.8, 0.0)) @ Matrix.Rotation(math.radians(sx * -18.5), 4, "Z"),
                    MAT_HULL, 0.12, 1, 0.08,
                )

        # Crisp KDY stepped upper-hull flanking armor plate reliefs
        plate_bot = [
            (sx * 4.0, 134.0), (sx * 18.5, 96.0), (sx * 62.0, -24.0),
            (sx * 74.0, -116.0), (sx * 12.0, -116.0), (sx * 4.0, 108.0),
        ]
        plate_top = [
            (sx * 5.0, 130.0), (sx * 17.5, 94.0), (sx * 59.0, -24.0),
            (sx * 70.0, -112.0), (sx * 13.0, -112.0), (sx * 5.0, 106.0),
        ]
        add_tapered_prism(
            bm, uv, plate_bot, plate_top, 0.0, 2.5,
            Matrix.Translation((0.0, 0.0, 7.6)) @ Matrix.Rotation(math.radians(-4.6), 4, "X"),
            MAT_HULL, MAT_TRENCH, bevel_w=0.28, segs=1, uv_scale=0.018,
        )

    # Central raised KDY dorsal armored spine ridge running from superstructure toward bow!
    spine_bot = [(-6.5, 136.0), (6.5, 136.0), (16.5, -50.0), (-16.5, -50.0)]
    spine_top = [(-4.2, 132.0), (4.2, 132.0), (12.2, -50.0), (-12.2, -50.0)]
    add_tapered_prism(
        bm, uv, spine_bot, spine_top, 0.0, 5.2,
        Matrix.Translation((0.0, 0.0, 10.2)) @ Matrix.Rotation(math.radians(-4.4), 4, "X"),
        MAT_HULL, MAT_TRENCH, bevel_w=0.30, segs=1, uv_scale=0.022,
    )

    # 3. Heavy Octagonal Armored Gravity-Well Deck Collars seated deeply in hull (2 dorsal + 2 ventral!)
    gw_specs = [
        ("Sub_GravWell_1", -32.5, -14.0,  14.2,  1.0),  # Dorsal Port
        ("Sub_GravWell_2",  32.5, -14.0,  14.2,  1.0),  # Dorsal Starboard
        ("Sub_GravWell_3", -32.5, -14.0, -14.2, -1.0),  # Ventral Port
        ("Sub_GravWell_4",  32.5, -14.0, -14.2, -1.0),  # Ventral Starboard
    ]
    for _, gx, gy, gz, sgn_z in gw_specs:
        rot_x = Matrix.Identity(4) if sgn_z > 0 else Matrix.Rotation(math.pi, 4, "X")
        xf_c = Matrix.Translation((gx, gy, gz - sgn_z * 2.8)) @ rot_x
        # Heavy stepped OCTAGONAL armored deck collar housing cradling the gravity well projector
        add_lathe(
            bm, uv,
            [(23.2, -2.5), (22.6, 1.8), (21.2, 3.8), (19.6, 5.2), (18.0, 5.2), (17.5, 1.0)],
            segs=8, mat_idx=MAT_HULL,
            xform=xf_c @ Matrix.Rotation(math.radians(22.5), 4, "Z"),
            cap_bot=False, cap_top=False, u_rep=4.0, v_scale=0.05,
        )
        # Recessed dark titanium mechanical cradle ring + 8 bolted clamp buttresses
        add_lathe(
            bm, uv, [(18.8, 4.2), (17.8, 5.4), (16.8, 3.8)],
            segs=32, mat_idx=MAT_GUN, xform=xf_c, cap_bot=False, cap_top=False,
        )
        for k in range(8):
            a = math.radians(k * 45.0 + 22.5)
            add_beveled_box(
                bm, uv, (3.6, 2.4, 3.6),
                xf_c @ Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((20.4, 0.0, 3.4)),
                MAT_GUN, 0.16, 1, 0.08,
            )

    # 4. Classic 3-Tier Stepped Terraced Imperial Superstructure (Bold ISD silhouette! Y = -46..-144m, Z = 15..39m!)
    t1_bot = [(-22.0, -46.0), (22.0, -46.0), (64.0, -118.0), (56.0, -144.0), (-56.0, -144.0), (-64.0, -118.0)]
    t1_top = [(-19.0, -50.0), (19.0, -50.0), (57.0, -116.0), (50.0, -140.0), (-50.0, -140.0), (-57.0, -116.0)]
    add_tapered_prism(bm, uv, t1_bot, t1_top, 14.5, 24.0, Matrix.Identity(4), MAT_HULL, MAT_TRENCH, bevel_w=0.38, segs=1, uv_scale=0.022)

    t2_bot = [(-16.0, -60.0), (16.0, -60.0), (44.0, -116.0), (38.0, -138.0), (-38.0, -138.0), (-44.0, -116.0)]
    t2_top = [(-13.5, -64.0), (13.5, -64.0), (38.5, -114.0), (33.5, -134.0), (-33.5, -134.0), (-38.5, -114.0)]
    add_tapered_prism(bm, uv, t2_bot, t2_top, 23.6, 31.8, Matrix.Identity(4), MAT_HULL, MAT_TRENCH, bevel_w=0.34, segs=1, uv_scale=0.026)

    t3_bot = [(-11.5, -76.0), (11.5, -76.0), (27.0, -114.0), (23.5, -132.0), (-23.5, -132.0), (-27.0, -114.0)]
    t3_top = [(-9.8, -80.0), (9.8, -80.0), (23.0, -112.0), (20.0, -128.0), (-20.0, -128.0), (-23.0, -112.0)]
    add_tapered_prism(bm, uv, t3_bot, t3_top, 31.4, 38.6, Matrix.Identity(4), MAT_HULL, MAT_TRENCH, bevel_w=0.30, segs=1, uv_scale=0.030)

    # Heavy Turbolaser Battery Barbettes flanking the terraced superstructure + bow deck + deck greeble blocks!
    for sx in (-1.0, 1.0):
        for by in (-72.0, -86.0, -100.0, -114.0):
            bx = sx * (22.0 + (-72.0 - by) * 0.44)
            add_turbolaser_barbette(
                bm, uv, Matrix.Translation((bx, by, 24.0)) @ Matrix.Rotation(math.radians(sx * -22.0), 4, "Z"),
                2.5, MAT_HULL, MAT_GUN, twin=False,
            )
        for by, bx, bz in ((76.0, 16.0, 10.6), (40.0, 25.0, 12.2)):
            add_turbolaser_barbette(bm, uv, Matrix.Translation((sx * bx, by, bz)), 2.1, MAT_HULL, MAT_GUN, twin=True)
        # Superstructure deck mechanical radiator banks & armored generator bunkers
        add_louver_bank(bm, uv, 9.5, 16.0, 2.4, count=7, xform=Matrix.Translation((sx * 28.0, -106.0, 32.0)), mat_frame=MAT_HULL, mat_fin=MAT_GUN, mat_back=MAT_GUN, uv_scale=0.10)
        add_beveled_box(bm, uv, (8.0, 14.0, 3.2), Matrix.Translation((sx * 44.0, -124.0, 24.8)), MAT_HULL, 0.24, 1, 0.05)

    # 5. Rich Ventral Imperial Architecture: Stepped Belly Armor, Recessed Hangar Bay, Reactor Dome & Turrets
    for sx in (-1.0, 1.0):
        vp_bot = [
            (sx * 4.8, 130.0), (sx * 18.0, 92.0), (sx * 60.0, -24.0),
            (sx * 70.0, -116.0), (sx * 13.0, -116.0), (sx * 4.8, 106.0),
        ]
        vp_top = [
            (sx * 4.0, 132.0), (sx * 17.0, 93.0), (sx * 57.0, -24.0),
            (sx * 66.0, -112.0), (sx * 14.0, -112.0), (sx * 4.0, 108.0),
        ]
        add_tapered_prism(
            bm, uv, vp_bot, vp_top, -2.5, 0.0,
            Matrix.Translation((0.0, 0.0, -7.4)) @ Matrix.Rotation(math.radians(4.6), 4, "X"),
            MAT_HULL, MAT_TRENCH, bevel_w=0.28, segs=1, uv_scale=0.018,
        )
        for by, bx, bz in ((64.0, 17.0, -11.2), (-74.0, 38.0, -15.8)):
            add_turbolaser_barbette(
                bm, uv, Matrix.Translation((sx * bx, by, bz)) @ Matrix.Rotation(math.pi, 4, "X"),
                2.2, MAT_HULL, MAT_GUN, twin=True,
            )
        add_louver_bank(
            bm, uv, 10.5, 18.0, 2.4, count=6,
            xform=Matrix.Translation((sx * 28.0, -96.0, -17.6)) @ Matrix.Rotation(math.pi, 4, "X"),
            mat_frame=MAT_HULL, mat_fin=MAT_GUN, mat_back=MAT_GUN, uv_scale=0.09,
        )

    vk_bot = [(-15.5, -50.0), (15.5, -50.0), (6.0, 134.0), (-6.0, 134.0)]
    vk_top = [(-12.0, -50.0), (12.0, -50.0), (4.2, 130.0), (-4.2, 130.0)]
    add_tapered_prism(
        bm, uv, vk_bot, vk_top, -4.8, 0.0,
        Matrix.Translation((0.0, 0.0, -9.8)) @ Matrix.Rotation(math.radians(4.2), 4, "X"),
        MAT_HULL, MAT_TRENCH, bevel_w=0.28, segs=1, uv_scale=0.022,
    )
    # Recessed iconic Star Destroyer ventral hangar bay + faint pinpoint interior light strip & gantry ribs
    add_beveled_box(bm, uv, (24.0, 42.0, 5.2), Matrix.Translation((0.0, 56.0, -12.6)), MAT_GUN, 0.35, 1, 0.05)
    add_beveled_box(bm, uv, (18.0, 34.0, 1.2), Matrix.Translation((0.0, 56.0, -14.8)), MAT_TRENCH, 0.14, 1, 0.05)
    for hy in (42.0, 56.0, 70.0):
        add_beveled_box(bm, uv, (20.0, 1.6, 1.8), Matrix.Translation((0.0, hy, -15.0)), MAT_HULL, 0.12, 1, 0.08)

    # Iconic Star Destroyer ventral main reactor dome bulge + retaining collar & 8 radial ribs
    xf_rv = Matrix.Translation((0.0, -88.0, -16.6)) @ Matrix.Rotation(math.pi, 4, "X")
    add_lathe(
        bm, uv, [(22.5, -1.5), (21.8, 2.4), (20.0, 3.2), (19.4, 4.2), (16.2, 7.6), (10.2, 9.8), (2.4, 10.6)],
        segs=32, mat_idx=MAT_HULL, xform=xf_rv, cap_bot=False, cap_top=True, u_rep=3.0, v_scale=0.06,
    )
    for rk in range(8):
        ra = math.radians(rk * 45.0)
        add_beveled_box(
            bm, uv, (3.4, 2.4, 4.8),
            xf_rv @ Matrix.Rotation(ra, 4, "Z") @ Matrix.Translation((19.8, 0.0, 3.2)),
            MAT_GUN, 0.16, 1, 0.08,
        )

    # 6. Recessed Dark Armored Aft Ion Engine Bank (3 Large + 4 Small Bright Imperial Blue-White Thrusters!)
    add_beveled_box(bm, uv, (132.0, 12.0, 28.0), Matrix.Translation((0.0, -142.0, 0.0)), MAT_GUN, 0.45, 1, 0.03)
    add_beveled_box(bm, uv, (138.0, 15.0, 3.8), Matrix.Translation((0.0, -145.5, 14.5)), MAT_HULL, 0.30, 1, 0.03)
    add_beveled_box(bm, uv, (138.0, 15.0, 3.8), Matrix.Translation((0.0, -145.5, -14.5)), MAT_HULL, 0.30, 1, 0.03)
    for sx in (-67.5, 67.5):
        add_beveled_box(bm, uv, (4.2, 15.0, 30.0), Matrix.Translation((sx, -145.5, 0.0)), MAT_HULL, 0.28, 1, 0.04)

    def add_imp_engine(ex, ey, ez, radius, length, segs=32):
        xf_e = Matrix.Translation((ex, ey, ez)) @ Matrix.Rotation(math.radians(90.0), 4, "X")
        bell_prof = [
            (radius * 1.12, -2.5), (radius * 1.08, 0.0), (radius * 1.00, length * 0.65),
            (radius * 0.92, length), (radius * 0.82, length), (radius * 0.76, length * 0.50),
        ]
        add_lathe(bm, uv, bell_prof, segs=segs, mat_idx=MAT_GUN, xform=xf_e, cap_bot=False, cap_top=False, u_rep=3.0, v_scale=0.10)
        for rib_z in (length * 0.28, length * 0.66):
            add_lathe(bm, uv, [(radius * 1.04, rib_z - 0.5), (radius * 1.12, rib_z), (radius * 1.04, rib_z + 0.5)], segs=segs, mat_idx=MAT_HULL, xform=xf_e, cap_bot=False, cap_top=False)
        add_lathe(bm, uv, [(radius * 0.78, length * 0.44), (radius * 0.74, length * 0.70), (radius * 0.26, length * 0.82)], segs=segs, mat_idx=MAT_ION, xform=xf_e, cap_bot=False, cap_top=True, u_rep=1.0, v_scale=0.14)

    # 3 primary large KDY ion thrusters + 4 flanking secondary thrusters recessed cleanly in stern bank!
    add_imp_engine(  0.0, -144.5, -0.5, 11.4, 9.2, segs=32)
    add_imp_engine(-28.5, -144.5, -0.5,  9.6, 8.6, segs=32)
    add_imp_engine( 28.5, -144.5, -0.5,  9.6, 8.6, segs=32)
    add_imp_engine(-51.5, -143.0, -0.5,  6.2, 7.6, segs=24)
    add_imp_engine( 51.5, -143.0, -0.5,  6.2, 7.6, segs=24)
    add_imp_engine(-15.5, -143.0,  9.4,  4.0, 6.8, segs=24)
    add_imp_engine( 15.5, -143.0,  9.4,  4.0, 6.8, segs=24)

    hull_obj = finalize_mesh_obj("Interdictor_Hull", bm, mats, split_angle_deg=34.0)

    # --- B. Named Sub-Object: Sub_Bridge (TALL Commanding Iconic KDY Bridge Tower + Twin Geodesic Domes!) ---
    bm_br = bmesh.new()
    uv_br = bm_br.loops.layers.uv.new("UVMap")
    br_origin = Vector((0.0, -108.0, 56.0))

    # Tall, commanding sloped armored KDY bridge tower neck (local Z = -19.5 .. +5.5 -> world Z = 36.5..61.5m!)
    nk_bot = [(-9.2, 11.5), (9.2, 11.5), (11.8, -12.5), (-11.8, -12.5)]
    nk_top = [(-5.6,  6.2), (5.6,  6.2), ( 7.8,  -9.5), ( -7.8,  -9.5)]
    add_tapered_prism(bm_br, uv_br, nk_bot, nk_top, -19.5, 5.8, Matrix.Identity(4), MAT_HULL, MAT_TRENCH, bevel_w=0.30, segs=1, uv_scale=0.036)
    # Armored front cheek armor plates + aft sloped structural spine buttress on tall bridge neck
    add_beveled_box(bm_br, uv_br, (6.2, 9.6, 23.0), Matrix.Translation((0.0, -10.8, -7.2)) @ Matrix.Rotation(math.radians(-12.0), 4, "X"), MAT_GUN, 0.24, 1, 0.05)
    for sx in (-1.0, 1.0):
        add_beveled_box(bm_br, uv_br, (2.2, 12.5, 22.0), Matrix.Translation((sx * 7.8, -1.0, -7.2)) @ Matrix.Rotation(math.radians(sx * -9.0), 4, "Y"), MAT_HULL, 0.18, 1, 0.05)

    # Wide Commanding T-Shaped KDY Bridge Head (54m wide x 14.5m deep x 10.6m tall! world Z = 61..71.6m!)
    hd_bot = [(-25.5, 6.8), (25.5, 6.8), (21.5, -7.6), (-21.5, -7.6)]
    hd_top = [(-27.0, 4.6), (27.0, 4.6), (22.8, -6.8), (-22.8, -6.8)]
    add_tapered_prism(bm_br, uv_br, hd_bot, hd_top, 5.2, 15.4, Matrix.Identity(4), MAT_HULL, MAT_HULL, bevel_w=0.34, segs=1, uv_scale=0.036)
    # Recessed dark command bridge viewport bay + crisp illuminated pinpoint bridge window strip (+Y face)
    add_beveled_box(bm_br, uv_br, (38.0, 1.8, 3.6), Matrix.Translation((0.0, 5.8, 9.8)), MAT_GUN, 0.12, 1, 0.08)
    add_beveled_box(bm_br, uv_br, (34.5, 0.65, 2.2), Matrix.Translation((0.0, 6.55, 9.8)), MAT_TRENCH, 0.06, 1, 0.10)
    # Central forward bridge armored visor overhang & observation prow
    add_beveled_box(bm_br, uv_br, (16.5, 4.4, 2.8), Matrix.Translation((0.0, 6.4, 13.0)), MAT_HULL, 0.20, 1, 0.05)
    # Flanking bridge wing mechanical extensions & sensor pods
    for sx in (-1.0, 1.0):
        add_beveled_box(bm_br, uv_br, (5.2, 8.6, 5.8), Matrix.Translation((sx * 26.8, -0.8, 10.2)), MAT_HULL, 0.22, 1, 0.06)

    # Iconic Tall Central KDY Tractor/Comms Targeting Lattice Spire Mast (rising 14m between the two shield domes!)
    add_beveled_box(bm_br, uv_br, (2.2, 3.4, 14.2), Matrix.Translation((0.0, -0.4, 22.0)), MAT_GUN, 0.12, 1, 0.09)
    add_beveled_box(bm_br, uv_br, (13.4, 1.5, 1.6), Matrix.Translation((0.0, -0.4, 25.4)), MAT_GUN, 0.08, 1, 0.10)
    add_beveled_box(bm_br, uv_br, (8.6, 1.3, 1.3), Matrix.Translation((0.0, -0.4, 21.2)), MAT_GUN, 0.08, 1, 0.10)
    for sx in (-5.6, 5.6):
        add_beveled_box(bm_br, uv_br, (0.95, 1.2, 4.8), Matrix.Translation((sx, -0.4, 25.4)), MAT_HULL, 0.06, 1, 0.12)

    # Twin 32-Segment KDY ISD-72x Lattice Geodesic Deflector Shield Domes on Bridge Roof!
    for sx in (-18.8, 18.8):
        xf_sd = Matrix.Translation((sx, -0.6, 15.2))
        add_lathe(bm_br, uv_br, [(3.6, 0.0), (2.7, 3.4), (3.3, 4.2)], segs=24, mat_idx=MAT_GUN, xform=xf_sd, cap_bot=False, cap_top=False)
        r_sd = 5.85
        sp_prof = []
        for k in range(15):
            phi = -math.pi * 0.46 + (math.pi * 0.92) * (k / 14.0)
            sp_prof.append((max(0.18, r_sd * math.cos(phi)), 9.4 + r_sd * math.sin(phi)))
        add_lathe(bm_br, uv_br, sp_prof, segs=32, mat_idx=MAT_HULL, xform=xf_sd, cap_bot=True, cap_top=True, u_rep=3.0, v_scale=0.14)
        # Geodesic lattice bands (equatorial + 4 diagonal/meridional geodesic steel ribs!)
        add_lathe(bm_br, uv_br, [(r_sd * 1.04, 9.0), (r_sd * 1.07, 9.4), (r_sd * 1.04, 9.8)], segs=32, mat_idx=MAT_GUN, xform=xf_sd, cap_bot=False, cap_top=False)
        for ri in range(4):
            ang = math.tau * ri / 8.0
            rz = xf_sd @ Matrix.Translation((0.0, 0.0, 9.4)) @ Matrix.Rotation(ang, 4, "Z") @ Matrix.Rotation(math.radians(90.0), 4, "X")
            add_lathe(bm_br, uv_br, [(r_sd * 1.03, -0.28), (r_sd * 1.06, 0.0), (r_sd * 1.03, 0.28)], segs=24, mat_idx=MAT_GUN, xform=rz, cap_bot=False, cap_top=False)

    bridge_obj = finalize_mesh_obj("Sub_Bridge", bm_br, mats, split_angle_deg=36.0, location=br_origin)

    # --- C. Four Named Industrial Dark-Gunmetal Gravity Well Projector Domes (Sub_GravWell_1..4) ---
    #        Heavy matte-titanium armored hemispheres w/ finely ribbed meridian louvers & ONLY subtle cool ice-blue slits!
    gw_objs = []
    for gw_name, gx, gy, gz, sgn_z in gw_specs:
        bm_gw = bmesh.new()
        uv_gw = bm_gw.loops.layers.uv.new("UVMap")
        rot_x = Matrix.Identity(4) if sgn_z > 0 else Matrix.Rotation(math.pi, 4, "X")

        r_gw = 17.6
        # Inner slightly recessed matte-titanium emitter core carrying ONLY the subtle narrow ice-blue slits
        gw_prof = []
        n_lat = 18
        for k in range(n_lat + 1):
            phi = (math.pi * 0.49) * (k / n_lat)
            r_k = max(0.2, r_gw * math.cos(phi))
            z_k = r_gw * 0.84 * math.sin(phi)
            if k in (5, 6, 11, 12):
                r_k *= 0.962
            gw_prof.append((r_k, z_k))
        add_lathe(
            bm_gw, uv_gw, gw_prof, segs=32, mat_idx=MAT_GRAV,
            xform=rot_x, cap_bot=True, cap_top=True, u_rep=2.0, v_scale=0.042,
        )

        # Heavy armored dark-titanium equatorial collar shroud band hugging the lower third
        add_lathe(
            bm_gw, uv_gw,
            [(r_gw * 1.03, 0.0), (r_gw * 1.02, 2.8), (r_gw * 0.97, 4.4), (r_gw * 0.94, 4.4)],
            segs=32, mat_idx=MAT_GUN, xform=rot_x, cap_bot=False, cap_top=False,
        )

        # 12 heavy finely ribbed industrial dark-gunmetal meridian armor louver ribs arching across the dome!
        for ri in range(12):
            ang = math.tau * ri / 12.0
            rz = rot_x @ Matrix.Rotation(ang, 4, "Z")
            rib_pts = []
            for k in range(11):
                phi = 0.04 + 0.40 * math.pi * (k / 10.0)
                rib_pts.append(Vector(((r_gw + 0.36) * math.cos(phi), 0.0, (r_gw * 0.84 + 0.36) * math.sin(phi))))
            add_tube_sweep(
                bm_gw, uv_gw, rib_pts, [1.28] * 11, segs=8, mat_idx=MAT_GUN, xform=rz,
                cap_start=True, cap_end=True, aspect_nb=(0.55, 1.35),
            )

        # Heavy stepped industrial dark-titanium polar armored emitter crown & recessed louver cap
        add_lathe(
            bm_gw, uv_gw,
            [(7.2, 12.4), (7.0, 14.2), (5.8, 15.2), (3.8, 15.4), (3.2, 14.5)],
            segs=32, mat_idx=MAT_GUN, xform=rot_x, cap_bot=False, cap_top=True,
        )
        # Subtle recessed narrow pale-cyan emitter aperture slit ring tucked under the polar cap
        add_lathe(
            bm_gw, uv_gw,
            [(7.35, 12.2), (7.10, 12.8), (7.35, 13.4)],
            segs=32, mat_idx=MAT_GRAV, xform=rot_x, cap_bot=False, cap_top=False, u_rep=2.0, v_scale=0.12,
        )

        gw_obj = finalize_mesh_obj(gw_name, bm_gw, mats, split_angle_deg=38.0, location=(gx, gy, gz))
        gw_objs.append(gw_obj)

    all_objs = [hull_obj, bridge_obj] + gw_objs
    out_glb = os.path.join(repo_root, "assets", "env", "interdictor_aaa.glb")
    return export_glb_and_inspect(all_objs, out_glb, jpeg_quality=81)


# ===========================================================================
# 9. ASSET 6: Episode VIII First Order Mega-Class Star Dreadnought Supremacy
#    Target: 32k-44k tris, <=6.5 MB, NOSE pointing -Z (Blender +Y), ~560m wide
#    RAZOR-THIN monumental swept flying-wing blade, brutalist dark gunmetal
#    microscopic cityscape trench terraces lit ONLY by tiny pinpoint white
#    micro-windows (ZERO Tron cyan grid lines!), low-profile central spire,
#    cavernous ventral Resurgent drydocks, AND iconic continuous razor-thin
#    horizontal linear cyan-white hypermatter engine slit array across stern!
# ===========================================================================

def build_supremacy_mega(repo_root, tmp_dir):
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_supremacy")
    os.makedirs(tex_dir, exist_ok=True)

    # Brutalist dark gunmetal-slate / titanium-charcoal First Order matte hull (1K crisp Aztek tiling)
    h_alb, h_nrm, h_orm = gen_imperial_armor_set(
        tex_dir, "fo_hull", size=1024,
        base_rgb=(0.24, 0.27, 0.31), grime_rgb=(0.09, 0.10, 0.12),
        metallic_base=0.46, rough_base=0.48, seed=201701,
        row_range=(42, 104), col_range=(48, 126), grime_amt=0.20, quality=84,
    )
    # Shadowed deep mechanical canyon charcoal-obsidian armor (1K)
    d_alb, d_nrm, d_orm = gen_imperial_armor_set(
        tex_dir, "fo_dark", size=1024,
        base_rgb=(0.12, 0.14, 0.17), grime_rgb=(0.05, 0.06, 0.07),
        metallic_base=0.58, rough_base=0.44, seed=201703,
        row_range=(34, 78), col_range=(38, 92), grime_amt=0.22, quality=83,
    )
    # 2K Ultra-Fine Microscopic Metropolis Cityscape Texture (tiny 1-3px pinpoint cool-white windows, ZERO Tron lines!)
    c_alb, c_nrm, c_orm, c_emi = gen_pinpoint_window_set(
        tex_dir, "fo_microcity2k", size=2048,
        base_rgb=(0.14, 0.16, 0.20),
        win_col_a=(0.94, 0.97, 1.00), win_col_b=(0.74, 0.89, 1.00), win_col_c=(0.86, 0.94, 1.00),
        density=0.72, micro_city=True, seed=201702, quality=84,
    )
    # Iconic Ep VIII Continuous Linear Pale-Cyan / Ice-Blue Hypermatter Exhaust Slit Array (512)
    e_alb, _, _, e_emi = gen_emissive_pattern_set(tex_dir, "fo_hyperslit", "fo_linear_slit", size=512, quality=86)
    # Subtle hair-thin dark crimson throne viewport slit ONLY on Snoke's central spire (512)
    r_alb, _, _, r_emi = gen_emissive_pattern_set(tex_dir, "fo_throne", "fo_throne_slit", size=512, quality=86)

    MAT_HULL, MAT_DARK, MAT_CITY, MAT_SLIT, MAT_THRONE = 0, 1, 2, 3, 4
    mats = [
        make_pbr_mat("Mat_FO_GunmetalHull", h_alb, h_nrm, h_orm, nrm_strength=1.24),
        make_pbr_mat("Mat_FO_ShadowSteel", d_alb, d_nrm, d_orm, nrm_strength=1.20),
        make_pbr_mat("Mat_FO_MicroCity2K", c_alb, c_nrm, c_orm, emi_path=c_emi, nrm_strength=1.22, emi_str=4.4),
        make_pbr_mat("Mat_FO_HyperSlit", e_alb, emi_path=e_emi, metallic=0.08, roughness=0.18, emi_str=5.6),
        make_pbr_mat("Mat_FO_ThroneSlit", r_alb, emi_path=r_emi, metallic=0.50, roughness=0.30, emi_str=3.8),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # True Ep VIII Razor-Thin Monumental Flying Wing Planform (560m span x ~148m central chord -> 3.8:1 aspect!)
    def le_y(ax):
        return 92.0 - 0.457 * ax  # Apex (0, +92) -> wingtip (+/-280, -36)

    def te_y(ax):
        return -56.0 - 0.136 * ax  # Center aft (0, -56) -> wingtip (+/-280, -94)

    # 1. Razor-Thin Swept Flying-Wing Primary Hull (Central thickness ONLY Z = -8.5..+8.5m -> wingtip +/-1.8m!)
    x_stations = [0.0, 28.0, 66.0, 114.0, 168.0, 224.0, 264.0, 280.0]
    for sx in (-1.0, 1.0):
        wing_rings = []
        for ax in x_stations:
            t = ax / 280.0
            y_f = le_y(ax)
            y_b = te_y(ax)
            y_m = 0.50 * y_f + 0.50 * y_b
            # RAZOR-THIN ultra-sleek wedge profile (true Episode VIII Supremacy thinness!)
            zt_c = 8.4 * (1.0 - 0.76 * (t ** 0.88))
            zt_e = 3.6 * (1.0 - 0.55 * t)
            zb_e = -3.6 * (1.0 - 0.55 * t)
            zb_c = -8.8 * (1.0 - 0.76 * (t ** 0.88))
            in_le = 2.6 * (1.0 - 0.42 * t)
            in_te = 3.8 * (1.0 - 0.35 * t)
            pts = [
                Vector((sx * ax, y_f, zt_e * 0.60)),           # 0: leading upper bevel lip
                Vector((sx * ax, y_f - in_le, zt_e * 0.24)),   # 1: leading trench upper
                Vector((sx * ax, y_f - in_le, zb_e * 0.24)),   # 2: leading trench lower
                Vector((sx * ax, y_f, zb_e * 0.60)),           # 3: leading lower bevel lip
                Vector((sx * ax, y_m, zb_c)),                  # 4: ventral mid-chord spine
                Vector((sx * ax, y_b, zb_e)),                  # 5: trailing lower engine lip
                Vector((sx * ax, y_b + in_te, zb_e * 0.46)),   # 6: aft linear engine recess bot
                Vector((sx * ax, y_b + in_te, zt_e * 0.46)),   # 7: aft linear engine recess top
                Vector((sx * ax, y_b, zt_e)),                  # 8: trailing upper engine lip
                Vector((sx * ax, y_m, zt_c)),                  # 9: dorsal mid-chord ridge
            ]
            wing_rings.append([bm.verts.new(p) for p in pts])

        m = len(wing_rings[0])
        for si in range(len(wing_rings) - 1):
            r0, r1 = wing_rings[si], wing_rings[si + 1]
            for k in range(m):
                k1 = (k + 1) % m
                quad = (r0[k], r0[k1], r1[k1], r1[k]) if sx > 0 else (r0[k1], r0[k], r1[k], r1[k1])
                f = bm.faces.new(quad)
                if k == 1:
                    f.material_index = MAT_CITY
                elif k in (0, 2, 5, 6, 7):
                    f.material_index = MAT_DARK
                else:
                    f.material_index = MAT_HULL
                f.smooth = True
                for lp in f.loops:
                    p = lp.vert.co
                    if k in (0, 1, 2, 5, 6, 7):
                        lp[uv].uv = (p.x * 0.016, p.z * 0.065)
                    else:
                        lp[uv].uv = (p.x * 0.010, p.y * 0.010)

        # Razor-beveled wingtip cap
        r_tip = wing_rings[-1]
        c_tip = bm.verts.new(Vector((sx * 281.5, 0.5 * (le_y(280.0) + te_y(280.0)), 0.0)))
        for k in range(m):
            k1 = (k + 1) % m
            tri = (c_tip, r_tip[k], r_tip[k1]) if sx > 0 else (c_tip, r_tip[k1], r_tip[k])
            f = bm.faces.new(tri)
            f.material_index = MAT_DARK
            f.smooth = True
            for lp in f.loops:
                lp[uv].uv = (lp.vert.co.y * 0.025, lp.vert.co.z * 0.06)

    # 2. Multi-Tiered Ultra-Fine Microscopic Cityscape Trench Terraces (ZERO Tron grid lines!)
    sweep_deg = math.degrees(math.atan2(-128.0, 280.0))  # -24.5 deg leading sweep
    for sx in (-1.0, 1.0):
        rot_sw = Matrix.Rotation(math.radians(sx * sweep_deg), 4, "Z")

        # Swept razor-edged brutalist armor chevron decks framing recessed microscopic skyline valleys!
        for seg_i in range(8):
            ax0 = 26.0 + seg_i * 32.0
            t = ax0 / 280.0
            yf = le_y(ax0)
            yb = te_y(ax0)
            chord = yf - yb
            zt = 6.8 * (1.0 - 0.72 * t)
            zb = -6.8 * (1.0 - 0.72 * t)
            bw = 30.5
            bh = 2.5 * (1.0 - 0.58 * t)

            # Leading beveled armored chevron plate (crisp dark gunmetal)
            add_beveled_box(
                bm, uv, (bw, chord * 0.24, bh),
                Matrix.Translation((sx * ax0, yf - chord * 0.16, zt + bh * 0.30)) @ rot_sw,
                MAT_HULL, 0.28, 1, 0.018,
            )
            # Recessed dark microscopic cityscape valley deck (tiny pinpoint orbital metropolis clusters!)
            add_beveled_box(
                bm, uv, (bw * 0.98, chord * 0.38, bh * 0.52),
                Matrix.Translation((sx * ax0, yf - chord * 0.48, zt + bh * 0.14)) @ rot_sw,
                MAT_CITY, 0.14, 1, 0.015,
            )
            # Aft raised dark-gunmetal terrace deck
            add_beveled_box(
                bm, uv, (bw * 0.96, chord * 0.26, bh * 0.92),
                Matrix.Translation((sx * ax0, yb + chord * 0.20, zt + bh * 0.28)) @ rot_sw,
                MAT_HULL, 0.26, 1, 0.018,
            )
            # Sharp mechanical cross-trench viaduct ribs bridging the recessed skyline valley
            for vx_off in (-bw * 0.26, bw * 0.26):
                add_beveled_box(
                    bm, uv, (2.2, chord * 0.40, bh * 0.34),
                    Matrix.Translation((sx * (ax0 + vx_off), yf - chord * 0.48, zt + bh * 0.52)) @ rot_sw,
                    MAT_DARK, 0.10, 1, 0.03,
                )
            # Ventral stepped engineering hull plates
            add_beveled_box(
                bm, uv, (bw * 0.94, chord * 0.52, bh * 0.66),
                Matrix.Translation((sx * ax0, 0.5 * (yf + yb), zb - bh * 0.18)) @ rot_sw,
                MAT_HULL, 0.22, 1, 0.018,
            )

        # Ultra-fine Low-Profile Microscopic Skyline Terrace Blocks & Sharp Mechanical Ridges (136 per wing!)
        rng = np.random.default_rng(2017 if sx > 0 else 2018)
        for ci in range(136):
            u = (ci + 0.5) / 136.0
            ax = 24.0 + u * 244.0
            t = ax / 280.0
            yf = le_y(ax)
            yb = te_y(ax)
            chord = yf - yb
            frac = float(rng.uniform(0.16, 0.84))
            py = yf - frac * chord
            zt = 7.4 * (1.0 - 0.72 * (t ** 0.90))
            # Low, razor-crisp architectural skyline proportions (NOT chunky high towers!)
            tw = float(rng.uniform(4.2, 12.5)) * (1.0 - 0.40 * t)
            td = float(rng.uniform(3.8, 10.2)) * (1.0 - 0.36 * t)
            th = float(rng.uniform(1.6, 5.2)) * (1.0 - 0.55 * t)
            mat_b = MAT_CITY if (ci % 3 != 0) else MAT_DARK
            add_beveled_box(
                bm, uv, (tw, td, th),
                Matrix.Translation((sx * ax, py, zt + th * 0.42)) @ rot_sw,
                mat_b, 0.12, 1, 0.022,
            )
            if ci % 2 == 0:
                add_beveled_box(
                    bm, uv, (tw * 0.62, td * 0.56, th * 0.34),
                    Matrix.Translation((sx * ax, py, zt + th * 0.92)) @ rot_sw,
                    MAT_HULL, 0.09, 1, 0.028,
                )

        # Flush low-profile leading-edge First Order quad turbolaser emplacements (10 per wing)
        for ti in range(10):
            ax = 40.0 + ti * 23.0
            t = ax / 280.0
            py = le_y(ax) - 8.5 * (1.0 - 0.34 * t)
            zt = 7.2 * (1.0 - 0.70 * t) + 1.8 * (1.0 - 0.55 * t)
            add_turbolaser_barbette(
                bm, uv, Matrix.Translation((sx * ax, py, zt)) @ rot_sw,
                scale=1.65 * (1.0 - 0.38 * t), mat_hull=MAT_HULL, mat_gun=MAT_DARK, twin=False,
            )

    # 3. Sleek, Low-Profile Central Dorsal Spine & Snoke's Subtle Sharp Angular Bridge Spire!
    #    True monumental Ep VIII scale where the immense 560m wings completely dwarf the central spire!
    sp1_bot = [(-11.5, 76.0), (11.5, 76.0), (36.0, 12.0), (32.0, -52.0), (-32.0, -52.0), (-36.0, 12.0)]
    sp1_top = [(-8.8,  70.0), ( 8.8, 70.0), (30.0, 10.0), (27.0, -50.0), (-27.0, -50.0), (-30.0, 10.0)]
    add_tapered_prism(bm, uv, sp1_bot, sp1_top, 7.6, 13.0, Matrix.Identity(4), MAT_HULL, MAT_CITY, bevel_w=0.35, segs=1, uv_scale=0.020)

    sp2_bot = [(-6.8, 56.0), (6.8, 56.0), (20.5, 4.0), (18.0, -48.0), (-18.0, -48.0), (-20.5, 4.0)]
    sp2_top = [(-5.0, 50.0), (5.0, 50.0), (16.0, 2.0), (14.2, -46.0), (-14.2, -46.0), (-16.0, 2.0)]
    add_tapered_prism(bm, uv, sp2_bot, sp2_top, 12.8, 17.4, Matrix.Identity(4), MAT_HULL, MAT_CITY, bevel_w=0.28, segs=1, uv_scale=0.024)

    # Subtle Sharp Angular First Order Command / Snoke Throne Spire nestled center-aft (Z = 17.2..26.8m!)
    br_bot = [(-4.6, 16.0), (4.6, 16.0), (11.2, -12.0), (9.0, -34.0), (-9.0, -34.0), (-11.2, -12.0)]
    br_top = [(-3.2, 10.0), (3.2, 10.0), ( 7.8, -14.0), (6.2, -31.0), (-6.2, -31.0), ( -7.8, -14.0)]
    add_tapered_prism(bm, uv, br_bot, br_top, 17.2, 23.2, Matrix.Identity(4), MAT_HULL, MAT_CITY, bevel_w=0.26, segs=1, uv_scale=0.030)

    # Sleek angular bridge brow + pinpoint command viewport + razor-thin restrained crimson throne slit!
    add_beveled_box(bm, uv, (14.2, 12.5, 2.8), Matrix.Translation((0.0, -16.0, 24.4)), MAT_DARK, 0.22, 1, 0.04)
    add_beveled_box(bm, uv, (10.8, 0.65, 0.95), Matrix.Translation((0.0, -9.7, 24.2)), MAT_CITY, 0.04, 1, 0.08)
    add_beveled_box(bm, uv, (7.6, 0.50, 0.65), Matrix.Translation((0.0, -22.2, 25.8)), MAT_THRONE, 0.04, 1, 0.14)
    add_beveled_box(bm, uv, (4.8, 7.2, 2.0), Matrix.Translation((0.0, -18.5, 26.4)), MAT_HULL, 0.16, 1, 0.05)
    # Twin razor-sharp swept First Order sensor crest blades atop spire
    for sx in (-3.6, 3.6):
        add_beveled_box(bm, uv, (0.55, 5.2, 4.4), Matrix.Translation((sx, -19.5, 28.0)) @ Matrix.Rotation(math.radians(-18.0), 4, "X"), MAT_DARK, 0.06, 1, 0.08)

    # 4. Cavernous Recessed Forward/Ventral Resurgent Star Destroyer Internal Drydock Bays!
    drydock_specs = [
        (-96.0, le_y(96.0) - 26.0, -6.2, 46.0, 48.0, 6.2, -sweep_deg),
        ( 96.0, le_y(96.0) - 26.0, -6.2, 46.0, 48.0, 6.2,  sweep_deg),
        (  0.0, 12.0,              -8.8, 42.0, 56.0, 6.8, 0.0),
    ]
    for dx, dy, dz, dw, dd, dh, rot_d in drydock_specs:
        xf_d = Matrix.Translation((dx, dy, dz)) @ Matrix.Rotation(math.radians(rot_d), 4, "Z")
        wt = 3.8
        add_beveled_box(bm, uv, (wt, dd, dh), xf_d @ Matrix.Translation((-dw * 0.5, 0, 0)), MAT_HULL, 0.24, 1, 0.028)
        add_beveled_box(bm, uv, (wt, dd, dh), xf_d @ Matrix.Translation(( dw * 0.5, 0, 0)), MAT_HULL, 0.24, 1, 0.028)
        add_beveled_box(bm, uv, (dw, wt, dh), xf_d @ Matrix.Translation((0, -dd * 0.5, 0)), MAT_HULL, 0.24, 1, 0.028)
        # Shadowed drydock interior cavern with faint interior pinpoint hangar illumination & gantry ribs
        add_beveled_box(bm, uv, (dw - wt * 1.3, dd - wt * 1.1, 1.2), xf_d @ Matrix.Translation((0, 0.8, dh * 0.28)), MAT_CITY, 0.10, 1, 0.022)
        add_beveled_box(bm, uv, (1.0, dd - wt * 1.4, dh * 0.68), xf_d @ Matrix.Translation((-dw * 0.5 + wt * 0.62, 0.8, 0)), MAT_CITY, 0.08, 1, 0.030)
        add_beveled_box(bm, uv, (1.0, dd - wt * 1.4, dh * 0.68), xf_d @ Matrix.Translation(( dw * 0.5 - wt * 0.62, 0.8, 0)), MAT_CITY, 0.08, 1, 0.030)
        for gi in range(5):
            gy = -dd * 0.36 + gi * (dd * 0.18)
            add_beveled_box(bm, uv, (dw - wt * 1.5, 1.4, 1.2), xf_d @ Matrix.Translation((0, gy, -dh * 0.30)), MAT_DARK, 0.08, 1, 0.04)

    # 5. ICONIC EPISODE VIII STERN ENGINE ARRAY:
    #    Continuous Razor-Thin Sweeping Horizontal Bank of Recessed Glowing Pale-Cyan / Ice-Blue
    #    Linear Hypermatter Exhaust Slits spanning the ENTIRE 560m trailing edge + fine armored
    #    vertical thruster vanes (COMPLETELY ELIMINATING the 3 cartoonish giant round engine balls!)
    te_sweep_deg = math.degrees(math.atan2(-38.0, 280.0))  # -7.73 deg trailing edge sweep
    for sx in (-1.0, 1.0):
        rot_te = Matrix.Rotation(math.radians(sx * te_sweep_deg), 4, "Z")
        # 8 continuous abutting swept slit modules running seamlessly from centerline X=0 out to wingtip X=268m!
        n_mod = 8
        seg_span = 266.0 / n_mod
        for ei in range(n_mod):
            ax = (ei + 0.5) * seg_span
            t = ax / 280.0
            ye = te_y(ax)
            eh = 4.6 * (1.0 - 0.50 * t)  # Razor-thin horizontal exhaust slot height!
            ed = 5.4 * (1.0 - 0.32 * t)
            xf_eb = Matrix.Translation((sx * ax, ye, 0.0)) @ rot_te
            # Heavy razor-beveled overhanging dorsal & ventral dark-steel exhaust cowling lips
            add_beveled_box(bm, uv, (seg_span + 1.2, ed, 1.05), xf_eb @ Matrix.Translation((0, -0.8,  eh * 0.54)), MAT_HULL, 0.14, 1, 0.03)
            add_beveled_box(bm, uv, (seg_span + 1.2, ed, 1.05), xf_eb @ Matrix.Translation((0, -0.8, -eh * 0.54)), MAT_HULL, 0.14, 1, 0.03)
            # Continuous blazing pale-cyan/ice-blue linear hypermatter slit seated cleanly inside trailing hood!
            add_beveled_box(bm, uv, (seg_span + 0.6, 2.2, eh * 0.72), xf_eb @ Matrix.Translation((0, -2.0, 0.0)), MAT_SLIT, 0.06, 1, 0.05)
            # Fine vertical beveled dark-steel armored thruster deflector vanes subdividing the glowing linear slit!
            for vi in range(5):
                vx = -seg_span * 0.40 + vi * (seg_span * 0.20)
                add_beveled_box(bm, uv, (0.78, ed * 0.92, eh * 1.02), xf_eb @ Matrix.Translation((vx, -1.0, 0.0)), MAT_DARK, 0.06, 1, 0.05)

    # Central vertical armored dorsal/ventral stern stabilizer rudder spine splitting port & starboard engine banks
    add_beveled_box(bm, uv, (4.8, 12.0, 9.2), Matrix.Translation((0.0, -56.0, 0.0)), MAT_DARK, 0.24, 1, 0.04)

    obj = finalize_mesh_obj("Supremacy_Mega_Hull", bm, mats, split_angle_deg=34.0)
    out_glb = os.path.join(repo_root, "assets", "env", "supremacy_mega_aaa.glb")
    return export_glb_and_inspect(obj, out_glb, jpeg_quality=82)


# ===========================================================================
# 10. ASSET 7: New Jedi Order Yuuzhan Vong Koros-Strohna Worldship
#     Target: 30k-40k tris, <=3.5 MB, NOSE pointing -Z (Blender +Y), ~320m long
#     Ancient terrifying bio-engineered Yorik-coral asteroid-fortress:
#     fossilized bone-ash / volcanic-charcoal carapace w/ jagged cathedral ribs,
#     asymmetrical curved coral prow-tusks & swept bio-fins (NO octopus tentacles!),
#     deep shadowed crimson-amber fissures (NO tiger stripes!), AND deeply sunken
#     pitch-black obsidian Dovin Basal singularity pits w/ hair-thin deep-violet
#     event-horizon rim ringed by inward-curving bone ribs (NO bulging eyeballs!)
# ===========================================================================

def build_vong_worldship(repo_root, tmp_dir):
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_vong")
    os.makedirs(tex_dir, exist_ok=True)

    c_alb, c_nrm, c_orm = gen_vong_coral_set(tex_dir, "vong_coral", size=2048, is_bone=False, seed=2501, quality=84)
    b_alb, b_nrm, b_orm = gen_vong_coral_set(tex_dir, "vong_bone", size=1024, is_bone=True, seed=2502, quality=84)
    m_alb, m_nrm, _, m_emi = gen_emissive_pattern_set(tex_dir, "vong_ember", "vong_ember_fissure", size=1024, quality=84)
    d_alb, d_nrm, d_orm, d_emi = gen_emissive_pattern_set(tex_dir, "vong_void", "vong_void_pit", size=1024, quality=84)

    MAT_CORAL, MAT_BONE, MAT_EMBER, MAT_VOID = 0, 1, 2, 3
    mats = [
        make_pbr_mat("Mat_Vong_VolcanicCoral", c_alb, c_nrm, c_orm, nrm_strength=1.42),
        make_pbr_mat("Mat_Vong_FossilBone", b_alb, b_nrm, b_orm, nrm_strength=1.34),
        make_pbr_mat("Mat_Vong_DeepEmberFissure", m_alb, m_nrm, emi_path=m_emi, metallic=0.06, roughness=0.58, nrm_strength=1.28, emi_str=2.8),
        make_pbr_mat("Mat_Vong_DovinVoidPit", d_alb, d_nrm, d_orm, emi_path=d_emi, nrm_strength=1.20, emi_str=5.0),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # 1. Deeply Sculpted, Asymmetric Gnarled Yorik-Coral Asteroid-Fortress Carapace (56 radial x 44 longitudinal!)
    #    Uses true multi-frequency 3D organic displacement so it looks like an ancient living coral asteroid monolith!
    def core_asteroid_fn(tv, theta):
        y = -124.0 + tv * 234.0  # Y in [-124..+110m]
        s_env = math.sin(max(0.0, min(1.0, tv)) * math.pi)
        # Asymmetric ancient asteroid-cruiser bulk (broader mid-aft, hunched gothic fortress back!)
        asym_bulk = 0.84 + 0.30 * math.sin((tv ** 0.78) * math.pi)
        rx = 76.0 * (s_env ** 0.58) * asym_bulk
        rz_d = 54.0 * (s_env ** 0.62) * asym_bulk
        rz_v = 40.0 * (s_env ** 0.66) * asym_bulk

        c = math.cos(theta)
        s = math.sin(theta)
        rz = rz_d if s >= 0.0 else rz_v

        # Craggy gothic asteroid asymmetry + fluted volcanic-coral ridges
        x0 = rx * c
        z0 = rz * s
        crag = _trig_fbm3(x0, y, z0, seed=1.7) * 14.0 * (s_env ** 0.55)
        flute = 7.5 * math.cos(theta * 9.0 + 0.8 * math.sin(tv * math.pi * 2.2)) * (s_env ** 0.6)
        terraces = 4.8 * math.sin(tv * math.pi * 11.0 + 0.6 * math.cos(theta * 3.0)) * (s_env ** 0.5)

        # Deeply recessed tectonic/volcanic coral canyons (ONLY deep narrow shadowed fissures glow softly!)
        canyon_depth = 0.0
        if 0.14 < tv < 0.86:
            ct = math.sin((tv - 0.14) / 0.72 * math.pi)
            # Deep narrow shadowed lateral magma clefts
            w_lat = 0.18 * math.sin(tv * math.pi * 3.0)
            if abs(s - w_lat * 0.25) < 0.14:
                canyon_depth += (1.0 - abs(s - w_lat * 0.25) / 0.14) ** 1.6 * 13.5 * ct
            # Deep narrow gothic dorsal spine cleft
            if s > 0.90 and abs(c - 0.06 * math.sin(tv * 5.0)) < 0.16:
                canyon_depth += (1.0 - abs(c - 0.06 * math.sin(tv * 5.0)) / 0.16) ** 1.6 * 11.0 * ct

        # Slight asymmetric gnarled warp along spine
        x_warp = 5.5 * math.sin(tv * math.pi * 1.8) * (s_env ** 0.5)
        z_arch = 7.5 * math.sin(tv * math.pi)

        r_eff_x = max(2.0, rx + crag * 0.75 + flute + terraces * 0.5 - canyon_depth)
        r_eff_z = max(2.0, rz + crag * 0.65 + flute * 0.7 + terraces * 0.5 - canyon_depth * 0.75)
        return (r_eff_x * c + x_warp, y, r_eff_z * s + z_arch)

    def core_asteroid_mat(tv, theta):
        s = math.sin(theta)
        c = math.cos(theta)
        # Confine ember fissures STRICTLY to the deepest narrow canyon floors (NO surface stripes!)
        if 0.18 < tv < 0.82:
            w_lat = 0.18 * math.sin(tv * math.pi * 3.0)
            if abs(s - w_lat * 0.25) < 0.052:
                return MAT_EMBER
            if s > 0.955 and abs(c - 0.06 * math.sin(tv * 5.0)) < 0.058:
                return MAT_EMBER
        if tv < 0.07:
            return MAT_EMBER
        # Scattered calcified fossil-bone crest patches along highest dorsal crag ridges
        if s > 0.58 and math.cos(theta * 9.0 + 0.8 * math.sin(tv * math.pi * 2.2)) > 0.76:
            return MAT_BONE
        return MAT_CORAL

    add_sculpted_shell(
        bm, uv, core_asteroid_fn, u_segs=64, v_segs=52, mat_idx=MAT_CORAL,
        u_rep=4.0, v_rep=4.0, cap_start=True, cap_end=True, mat_fn=core_asteroid_mat,
    )

    # Layered Jagged Overlapping Bio-Chitin Armor Carapace Plates along Dorsal & Flank Ridges (~34k tris total!)
    for sx in (-1.0, 1.0):
        for pi, (py, pz, px_s, pw, pd, ph, tilt_x, tilt_y) in enumerate((
            ( 62.0,  34.0, 26.0, 20.0, 32.0, 7.5, -18.0,  26.0),
            ( 22.0,  46.0, 24.0, 24.0, 38.0, 8.2,  -8.0,  24.0),
            (-20.0,  48.0, 26.0, 26.0, 42.0, 8.8,   6.0,  28.0),
            (-64.0,  38.0, 24.0, 22.0, 36.0, 8.0,  18.0,  26.0),
            (-42.0, -24.0, 44.0, 18.0, 42.0, 7.2,   8.0, 128.0),
            ( 14.0, -28.0, 42.0, 18.0, 38.0, 7.0, -10.0, 124.0),
        )):
            xf_sc = (
                Matrix.Translation((sx * px_s, py, pz))
                @ Matrix.Rotation(math.radians(tilt_x), 4, "X")
                @ Matrix.Rotation(math.radians(sx * tilt_y), 4, "Y")
            )
            sc_bot = [(-pw * 0.5, -pd * 0.5), (pw * 0.5, -pd * 0.4), (pw * 0.38, pd * 0.52), (-pw * 0.42, pd * 0.42)]
            sc_top = [(-pw * 0.28, -pd * 0.34), (pw * 0.28, -pd * 0.26), (pw * 0.14, pd * 0.32), (-pw * 0.22, pd * 0.26)]
            add_tapered_prism(
                bm, uv, sc_bot, sc_top, -ph * 0.4, ph * 0.6, xf_sc,
                MAT_BONE if pi % 2 == 0 else MAT_CORAL, MAT_CORAL, bevel_w=0.65, segs=1, uv_scale=0.032,
            )

    # 2. Cathedral-Like Spiral Fossil-Bone Arch Ribs & Jagged Volcanic-Coral Spire Ridges!
    #    Organic gothic flying-buttress coral arches wrapping the asteroid fortress asymmetrically
    for sx in (-1.0, 1.0):
        # Twin sweeping jagged gothic cathedral dorsal keel crests framing the deep shadowed spine cleft
        crest_pts = []
        crest_rads = []
        for k in range(22):
            t = k / 21.0
            y = 88.0 - t * 204.0
            arch = math.sin(t * math.pi)
            jitter = 3.2 * math.sin(t * math.pi * 5.0 + (0.6 if sx > 0 else -0.4))
            x = sx * (12.0 + 10.5 * arch) + jitter * 0.6
            z = 26.0 + 38.0 * (arch ** 0.72) + 5.5 * math.cos(t * math.pi * 3.0)
            crest_pts.append(Vector((x, y, z)))
            crest_rads.append(2.0 + 5.2 * (arch ** 0.68))
        add_tube_sweep(
            bm, uv, crest_pts, crest_rads, segs=16, mat_idx=MAT_BONE,
            cap_start=True, cap_end=True, v_scale=0.04, rib_amp=0.22, rib_freq=13.0,
            aspect_nb=(0.30, 1.65),
        )

        # 6 Asymmetrical Cathedral Spiral Bone-Coral Buttress Ribs curving across the carapace flanks!
        rib_ys = (56.0, 26.0, -4.0, -34.0, -64.0, -92.0) if sx > 0 else (48.0, 18.0, -14.0, -44.0, -72.0, -98.0)
        for ri, y_base in enumerate(rib_ys):
            rib_pts = []
            rib_rads = []
            for k in range(16):
                u = k / 15.0
                # Keep ribs framing cleanly around the Dovin Basal pits (Y ~ +14)
                ang_lo = -68.0
                ang_hi = 88.0 if ri != 1 else 22.0
                ang = math.radians(ang_lo + u * (ang_hi - ang_lo))
                span_x = (78.0 - abs(y_base) * 0.24) * (1.02 + 0.10 * math.sin(u * math.pi))
                span_z = (54.0 - abs(y_base) * 0.16) * (1.02 + 0.08 * math.sin(u * math.pi))
                px = sx * span_x * math.cos(ang)
                pz = 7.0 + span_z * math.sin(ang)
                py = y_base - 30.0 * (u ** 1.25) + 4.5 * math.sin(u * math.pi * 2.0)
                rib_pts.append(Vector((px, py, pz)))
                rib_rads.append(1.6 + 3.8 * math.sin(u * math.pi))
            add_tube_sweep(
                bm, uv, rib_pts, rib_rads, segs=14,
                mat_idx=MAT_BONE if (ri % 2 == 0) else MAT_CORAL,
                cap_start=True, cap_end=True, v_scale=0.05, rib_amp=0.20, rib_freq=9.0,
                aspect_nb=(0.28, 1.60),
            )

        # Jagged Craggy Volcanic-Coral Fortress Spire Outcrops jutting from upper armored shoulders!
        spire_sites = [
            (sx * 34.0, -32.0, 48.0, 9.5, 28.0, sx * 22.0),
            (sx * 44.0, -68.0, 40.0, 8.2, 24.0, sx * 30.0),
            (sx * 26.0,  52.0, 38.0, 7.6, 20.0, sx * 16.0),
            (sx * 38.0, -14.0, 44.0, 7.2, 22.0, sx * 26.0),
            (sx * 54.0, -48.0, 22.0, 8.4, 24.0, sx * 42.0),
        ]
        for spx, spy, spz, spr, sph, tilt_y in spire_sites:
            sp_pts = []
            sp_rads = []
            for k in range(12):
                u = k / 11.0
                sp_pts.append(Vector((
                    spx + sx * (u ** 1.3) * 10.0,
                    spy - (u ** 1.2) * 14.0,
                    spz + u * sph,
                )))
                sp_rads.append(spr * ((1.0 - 0.90 * u) ** 0.85))
            add_tube_sweep(
                bm, uv, sp_pts, sp_rads, segs=14, mat_idx=MAT_CORAL,
                cap_start=True, cap_end=True, rib_amp=0.24, rib_freq=5.0, aspect_nb=(0.55, 1.35),
            )

    # 3. Menacing Asymmetrical Curved Coral Prow-Tusks & Swept Outer Bio-Fins (ZERO goofy octopus tentacles!)
    #    6 massive razor-keeled curved skeletal fossil-coral prow-tusks framing the forward dreadnought bow!
    prow_tusk_specs = [
        # (side, start_x, start_y, start_z, tip_x, tip_y, tip_z, arc_out_x, arc_out_z, base_r, mat)
        (-1.0, -44.0, 56.0,  16.0, -14.0, 162.0,  10.0, -24.0,  18.0, 9.4, MAT_BONE),
        ( 1.0,  46.0, 52.0,  18.0,  18.0, 156.0,  14.0,  26.0,  20.0, 9.8, MAT_BONE),
        (-1.0, -52.0, 44.0, -14.0, -22.0, 148.0,  -8.0, -22.0, -16.0, 8.2, MAT_CORAL),
        ( 1.0,  50.0, 46.0, -16.0,  20.0, 152.0, -10.0,  20.0, -18.0, 8.4, MAT_CORAL),
        (-1.0, -22.0, 72.0,  34.0,  -6.0, 144.0,  26.0, -12.0,  16.0, 6.6, MAT_BONE),
        ( 1.0,  24.0, 68.0,  32.0,   8.0, 140.0,  28.0,  14.0,  14.0, 6.2, MAT_CORAL),
    ]
    for side, x0, y0, z0, x1, y1, z1, ax_o, az_o, br, mt in prow_tusk_specs:
        pts = []
        rads = []
        n_s = 18
        for k in range(n_s):
            u = k / float(n_s - 1)
            bend = math.sin(u * math.pi)
            px = x0 + (x1 - x0) * u + ax_o * bend
            py = y0 + (y1 - y0) * (u ** 0.92)
            pz = z0 + (z1 - z0) * u + az_o * bend
            pts.append(Vector((px, py, pz)))
            rads.append(br * ((1.0 - 0.93 * (u ** 0.85))))
        # Sharp flattened gothic horn-blade cross-section (aspect_nb=(0.40, 1.55)) -- ferocious coral tusks!
        add_tube_sweep(
            bm, uv, pts, rads, segs=18, mat_idx=mt,
            cap_start=True, cap_end=True, v_scale=0.04, rib_amp=0.18, rib_freq=9.0,
            aspect_nb=(0.40, 1.55),
        )

    # 4 Broad Swept Outer Organic Yorik-Coral Stabilizer Bio-Fins + Jagged Aft Tail Keels!
    for sx in (-1.0, 1.0):
        # Swept mid-aft scythe bio-wing fin sweeping organically out from armored coral shoulder
        fin_pts = []
        fin_rads = []
        for k in range(16):
            u = k / 15.0
            px = sx * (58.0 + 48.0 * math.sin(u * math.pi * 0.72))
            py = 12.0 - 118.0 * (u ** 0.95)
            pz = -4.0 + 18.0 * math.sin(u * math.pi) - 10.0 * u
            fin_pts.append(Vector((px, py, pz)))
            fin_rads.append(10.5 * (1.0 - 0.86 * (u ** 0.88)) * (0.65 + 0.35 * math.sin(u * math.pi)))
        add_tube_sweep(
            bm, uv, fin_pts, fin_rads, segs=16, mat_idx=MAT_CORAL,
            cap_start=True, cap_end=True, v_scale=0.04, rib_amp=0.16, rib_freq=8.0,
            aspect_nb=(0.26, 1.85),
        )
        # Swept aft jagged coral tail-keel spurs framing the recessed aft bio-vents (Y -> -158m)
        for z_off, b_r in ((22.0, 6.8), (-18.0, 6.2)):
            tail_pts = []
            tail_rads = []
            for k in range(14):
                u = k / 13.0
                tail_pts.append(Vector((
                    sx * (28.0 + 16.0 * math.sin(u * math.pi * 0.7) - 14.0 * u),
                    -96.0 - 62.0 * u,
                    z_off * (1.0 - 0.35 * u) + 6.0 * math.sin(u * math.pi),
                )))
                tail_rads.append(b_r * (1.0 - 0.92 * (u ** 0.85)))
            add_tube_sweep(
                bm, uv, tail_pts, tail_rads, segs=14, mat_idx=MAT_BONE if z_off > 0 else MAT_CORAL,
                cap_start=True, cap_end=True, v_scale=0.05, rib_amp=0.16, rib_freq=6.0,
                aspect_nb=(0.42, 1.50),
            )

    # 4. Ominous Deeply Recessed Dovin Basal Gravitational Singularity Cavities!
    #    DEEPLY SUNKEN CONCAVE PITCH-BLACK OBSIDIAN VORTEX PITS ringed by jagged INWARD-CURVING bone-coral ribs
    #    with ONLY a hair-thin eerie deep-violet/indigo event-horizon rim glow (ZERO glossy bulging purple eyeballs!)
    dovin_sites = [
        (-56.0,  10.0,  36.0, 23.0, (math.radians(-22.0), math.radians(-52.0), 0.0)),
        ( 56.0,   6.0,  38.0, 22.5, (math.radians(-22.0), math.radians( 52.0), 0.0)),
        (-46.0,  -4.0, -30.0, 15.5, (math.radians(156.0), math.radians(-42.0), 0.0)),
        ( 46.0,  -8.0, -28.0, 15.5, (math.radians(156.0), math.radians( 42.0), 0.0)),
    ]
    for dx, dy, dz, dr, rot_e in dovin_sites:
        xf_db = Matrix.Translation((dx, dy, dz)) @ Euler(rot_e, "XYZ").to_matrix().to_4x4()
        # Craggy elevated Yorik-coral / fossil-bone volcanic crater rim cradling the deep sunken void
        add_lathe(
            bm, uv,
            [
                (dr * 1.28, -8.5), (dr * 1.18, 0.5), (dr * 1.06, 5.4),
                (dr * 0.90,  6.8), (dr * 0.78, 3.8), (dr * 0.64, -3.8),
            ],
            segs=36, mat_idx=MAT_CORAL, xform=xf_db, cap_bot=False, cap_top=False, u_rep=3.0, v_scale=0.06,
        )
        # DEEPLY SUNKEN CONCAVE OBSIDIAN-BLACK VORTEX FUNNEL PIT (v=0 at outer event-horizon rim -> v=0.95 deep abyss!)
        pit_prof = [
            (dr * 0.88,  4.8),   # Outer event-horizon rim lip (hair-thin deep-violet ring sits cleanly inside rim!)
            (dr * 0.78,  1.6),
            (dr * 0.58, -3.4),
            (dr * 0.32, -8.2),
            (0.25,     -11.2),   # Pitch-black concave center abyss!
        ]
        add_lathe(
            bm, uv, pit_prof, segs=36, mat_idx=MAT_VOID, xform=xf_db,
            cap_bot=False, cap_top=True, u_rep=1.0, v_scale=0.92 / max(1.0, dr * 1.18), flip_normals=True,
        )
        # 10 jagged sharp INWARD-CURVING skeletal bone-coral ribs arching menacingly over the obsidian singularity pit!
        for pk in range(10):
            pa = math.tau * pk / 10.0 + (0.14 if pk % 2 else 0.0)
            rz = xf_db @ Matrix.Rotation(pa, 4, "Z")
            c_pts = [
                Vector((dr * 1.14, 0.0,  0.5)),
                Vector((dr * 1.12, 0.5,  5.8)),
                Vector((dr * 1.00, 0.6,  9.8)),
                Vector((dr * 0.80, 0.3, 11.4)),  # Curving sharply INWARD while revealing the dark obsidian vortex!
            ]
            add_tube_sweep(
                bm, uv, c_pts, [dr * 0.13, dr * 0.095, dr * 0.058, dr * 0.020],
                segs=14, mat_idx=MAT_BONE, xform=rz, cap_start=True, cap_end=True,
                aspect_nb=(0.45, 1.35),
            )

    # 5. Deeply Recessed Shadowed Forward Maw & Aft Bio-Plasma Exhaust Caverns (subtle smoldering ember glow!)
    xf_maw = Matrix.Translation((0.0, 96.0, 5.0)) @ Matrix.Rotation(math.radians(-90.0), 4, "X")
    add_lathe(
        bm, uv,
        [(24.0, -8.0), (22.0, 2.0), (18.5, 7.5), (14.5, 8.2), (11.5, 1.5), (8.5, -6.5)],
        segs=28, mat_idx=MAT_CORAL, xform=xf_maw, cap_bot=False, cap_top=False, u_rep=4.0, v_scale=0.06,
    )
    add_lathe(
        bm, uv, [(10.5, -5.5), (9.2, -1.5), (5.5, 0.2), (1.2, 0.8)],
        segs=28, mat_idx=MAT_EMBER, xform=xf_maw, cap_bot=False, cap_top=True, u_rep=2.0, v_scale=0.08,
    )

    for vx, vz, vr in ((0.0, 6.0, 15.0), (-18.0, -9.0, 11.5), (18.0, -9.0, 11.5)):
        xf_ae = Matrix.Translation((vx, -118.0, vz)) @ Matrix.Rotation(math.radians(90.0), 4, "X")
        add_lathe(
            bm, uv, [(vr * 1.24, -5.0), (vr * 1.10, 4.0), (vr * 0.90, 9.5), (vr * 0.72, 3.0)],
            segs=28, mat_idx=MAT_CORAL, xform=xf_ae, cap_bot=False, cap_top=False,
        )
        add_lathe(
            bm, uv, [(vr * 0.72, 1.8), (vr * 0.62, 4.2), (vr * 0.20, 5.2)],
            segs=28, mat_idx=MAT_EMBER, xform=xf_ae, cap_bot=False, cap_top=True,
        )

    obj = finalize_mesh_obj("Vong_Worldship_KorosStrohna", bm, mats, split_angle_deg=64.0)
    out_glb = os.path.join(repo_root, "assets", "env", "vong_worldship_aaa.glb")
    return export_glb_and_inspect(obj, out_glb, jpeg_quality=84)


# ===========================================================================
# 11. 12-Panel (4x3) High-Resolution Studio Verification Sheet Renderer
#     Re-imports every exported GLB fresh into Blender 5.3 EEVEE (AgX) with
#     authentic dark space-navy backdrop to inspect silhouettes, lighting & PBR!
# ===========================================================================

def _setup_space_studio(key_az=45.0, underside=False):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 800
    scene.render.resolution_y = 600
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.30

    world = bpy.data.worlds.new("OrbitalSpaceStudioWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if bg:
        # Deep dark space-navy backdrop so film silhouettes, pinpoint windows & engines read like real space!
        bg.inputs["Color"].default_value = (0.012, 0.017, 0.030, 1.0)
        bg.inputs["Strength"].default_value = 0.65

    def add_sun(name, rot_deg, energy, col):
        ldata = bpy.data.lights.new(name, type="SUN")
        ldata.energy = energy
        ldata.color = col
        ldata.angle = math.radians(1.8)
        lobj = bpy.data.objects.new(name, ldata)
        lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lobj)

    if underside:
        add_sun("KeyUnder", (130, 0, key_az + 42), 4.2, (1.00, 0.97, 0.93))
        add_sun("FillUnder", (118, 0, key_az - 130), 1.45, (0.68, 0.80, 1.00))
        add_sun("RimTop", (42, 0, key_az + 175), 1.75, (0.88, 0.93, 1.00))
    else:
        add_sun("KeySun", (42, 0, key_az + 40), 4.4, (1.00, 0.97, 0.93))
        add_sun("FillSun", (68, 0, key_az - 132), 1.25, (0.66, 0.78, 1.00))
        add_sun("RimSun", (114, 0, key_az + 168), 1.80, (0.86, 0.92, 1.00))


def _scene_bounds():
    bmin = Vector((1e9, 1e9, 1e9))
    bmax = Vector((-1e9, -1e9, -1e9))
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH":
            continue
        for corner in obj.bound_box:
            wc = obj.matrix_world @ Vector(corner)
            bmin.x = min(bmin.x, wc.x)
            bmin.y = min(bmin.y, wc.y)
            bmin.z = min(bmin.z, wc.z)
            bmax.x = max(bmax.x, wc.x)
            bmax.y = max(bmax.y, wc.y)
            bmax.z = max(bmax.z, wc.z)
    center = (bmin + bmax) * 0.5
    size = bmax - bmin
    radius = max(0.5, size.length * 0.5)
    return center, size, radius


def render_contact_sheet(repo_root, sheet_out, stats_map, tmp_dir):
    os.makedirs(tmp_dir, exist_ok=True)
    os.makedirs(os.path.dirname(sheet_out), exist_ok=True)
    env_dir = os.path.join(repo_root, "assets", "env")

    # After glTF Y-up export + re-import into Blender: starship nose = +Y, stern = -Y, dorsal = +Z.
    # For ds_exhaust_port: open trench approach = -Y, rear blast bulkhead = +Y.
    panels = [
        # Row 0: Episode IV Death Star Kit (4 panels)
        ("ds_exhaust_port_aaa.glb", "1. DS EXHAUST PORT (3/4 Trench Approach)", (-0.70, -1.24, 0.80), (0.0, 0.0, 0.02), 1.98, 42.0, False),
        ("ds_exhaust_port_aaa.glb", "2. DS EXHAUST PORT (Deep Bore & Kitbash)", (0.34, -0.74, 1.08), (0.0, -0.04, 0.02), 1.38, 46.0, False),
        ("ds_trench_greeble_aaa.glb", "3. DS TRENCH GREEBLE (1m ILM Panel Tile)", (0.88, -0.96, 0.82), (0.0, 0.0, 0.0), 2.12, 44.0, False),
        ("ds_catwalk_truss_aaa.glb", "4. DS CATWALK SPAN (96m Heavy Girder)", (0.58, -1.06, 0.36), (0.0, 0.0, 0.0), 1.72, 42.0, False),
        # Row 1: MC80 Liberty & Interdictor (4 panels)
        ("mc80_liberty_aaa.glb", "5. MC80 LIBERTY (3/4 Bow & Airfoil Wings)", (0.78, 1.02, 0.44), (0.0, 0.0, 0.0), 1.84, 44.0, False),
        ("mc80_liberty_aaa.glb", "6. MC80 LIBERTY (3/4 Aft Shrouded Engines)", (-0.64, -1.16, 0.32), (0.0, -0.04, 0.0), 1.78, 44.0, False),
        ("interdictor_aaa.glb", "7. INTERDICTOR (3/4 Dorsal: ISD Bridge+Wells)", (0.82, 0.94, 0.52), (0.0, -0.02, 0.04), 1.84, 44.0, False),
        ("interdictor_aaa.glb", "8. INTERDICTOR (3/4 Aft/Ventral: Ions+Wells)", (-0.72, -1.10, -0.44), (0.0, -0.04, 0.0), 1.82, 44.0, True),
        # Row 2: Supremacy & Yuuzhan Vong Worldship (4 panels)
        ("supremacy_mega_aaa.glb", "9. SUPREMACY MEGA (3/4 Dorsal Razor Wing)", (0.52, 0.98, 0.56), (0.0, 0.0, 0.0), 2.08, 42.0, False),
        ("supremacy_mega_aaa.glb", "10. SUPREMACY MEGA (3/4 Aft Linear Slit)", (-0.42, -1.24, -0.14), (0.0, -0.02, 0.0), 1.94, 42.0, True),
        ("vong_worldship_aaa.glb", "11. VONG WORLDSHIP (3/4 Bow Tusks & Pit)", (0.86, 0.96, 0.52), (0.0, 0.02, 0.02), 1.80, 44.0, False),
        ("vong_worldship_aaa.glb", "12. VONG WORLDSHIP (3/4 Aft Coral Fortress)", (-0.74, -1.06, 0.40), (0.0, -0.02, 0.02), 1.82, 44.0, False),
    ]

    rendered = []
    for pi, (glb_name, label, dir_vec, tgt_off, dist_mul, lens, under_m) in enumerate(panels):
        glb_path = os.path.join(env_dir, glb_name)
        if not os.path.isfile(glb_path):
            print(f"SKIP RENDER (missing): {glb_path}")
            continue
        clear_scene()
        bpy.ops.import_scene.gltf(filepath=glb_path)

        # Verify exact node names on re-import for interdictor_aaa.glb
        if glb_name == "interdictor_aaa.glb" and pi == 6:
            reimp_meshes = sorted(o.name for o in bpy.context.scene.objects if o.type == "MESH")
            print(f"VERIFIED RE-IMPORTED INTERDICTOR MESH NODES: {reimp_meshes}")

        center, size, rad = _scene_bounds()
        dv = Vector(dir_vec).normalized()
        az_deg = math.degrees(math.atan2(dv.y, dv.x))
        _setup_space_studio(key_az=az_deg, underside=under_m)

        target = center + Vector((tgt_off[0] * size.x, tgt_off[1] * size.y, tgt_off[2] * size.z))
        cam_pos = target + dv * (rad * dist_mul)

        scene = bpy.context.scene
        cam_d = bpy.data.cameras.new("StudioCam")
        cam_d.clip_start = max(0.02, rad * 0.005)
        cam_d.clip_end = max(500.0, rad * 40.0)
        cam_d.lens = lens
        cam_o = bpy.data.objects.new("StudioCam", cam_d)
        bpy.context.collection.objects.link(cam_o)
        scene.camera = cam_o
        cam_o.location = cam_pos
        cam_o.rotation_euler = (target - cam_pos).to_track_quat("-Z", "Y").to_euler()

        png_p = os.path.join(tmp_dir, f"panel_{pi:02d}.png")
        scene.render.filepath = png_p
        bpy.ops.render.render(write_still=True)

        st = stats_map.get(glb_name)
        sub_txt = f"{st['tris']:,} tris | {st['size_mb']:.2f} MB" if st else ""
        rendered.append((label, sub_txt, png_p))

    tile_w, tile_h = 800, 600
    cols, rows = 4, 3
    hdr_h = 46
    sheet = Image.new("RGB", (tile_w * cols, tile_h * rows + hdr_h), (8, 11, 18))
    draw = ImageDraw.Draw(sheet)
    try:
        font_hdr = ImageFont.truetype("arial.ttf", 22)
        font_lbl = ImageFont.truetype("arial.ttf", 16)
        font_sub = ImageFont.truetype("arial.ttf", 14)
    except Exception:
        font_hdr = ImageFont.load_default()
        font_lbl = ImageFont.load_default()
        font_sub = ImageFont.load_default()

    total_tris = sum(s["tris"] for s in stats_map.values())
    hdr_txt = (
        f"OMEGA SQUADRONS v0.24.1 -- FILM-MINIATURE ACCURATE ORBITAL FLAGSHIPS & DEATH STAR KIT "
        f"({len(stats_map)} GLBs | {total_tris:,} total tris | Nose: -Z glTF)"
    )
    draw.rectangle([0, 0, sheet.width, hdr_h], fill=(12, 16, 26))
    draw.text((16, 11), hdr_txt, fill=(224, 238, 255), font=font_hdr)

    for idx, (lbl, sub_txt, png_p) in enumerate(rendered):
        r = idx // cols
        c = idx % cols
        im = Image.open(png_p).convert("RGB").resize((tile_w, tile_h), Image.LANCZOS)
        x0 = c * tile_w
        y0 = hdr_h + r * tile_h
        sheet.paste(im, (x0, y0))
        draw.rectangle([x0, y0, x0 + tile_w, y0 + 28], fill=(10, 13, 20))
        draw.text((x0 + 10, y0 + 5), lbl, fill=(232, 242, 255), font=font_lbl)
        if sub_txt:
            draw.text((x0 + tile_w - 195, y0 + 6), sub_txt, fill=(142, 206, 255), font=font_sub)
        draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + tile_h - 1], outline=(48, 60, 82), width=2)

    sheet.save(sheet_out, format="PNG", optimize=True)
    print(f"RENDERED 12-PANEL STUDIO CONTACT SHEET: {sheet_out} ({sheet.width}x{sheet.height})")


def main():
    repo_root, sheet_out, only_set, skip_render = parse_args()
    tmp_dir = os.path.join(repo_root, "tools", "_tmp_orbital_v0241")
    os.makedirs(tmp_dir, exist_ok=True)

    builders = {
        "ds_exhaust_port": build_ds_exhaust_port,
        "ds_trench_greeble": build_ds_trench_greeble,
        "ds_catwalk_truss": build_ds_catwalk_truss,
        "mc80_liberty": build_mc80_liberty,
        "interdictor": build_interdictor,
        "supremacy_mega": build_supremacy_mega,
        "vong_worldship": build_vong_worldship,
    }

    summary_json = os.path.splitext(sheet_out)[0] + "_stats.json"
    stats_map = {}
    if only_set is not None and os.path.isfile(summary_json):
        try:
            with open(summary_json, "r", encoding="utf-8") as f:
                stats_map = json.load(f)
        except Exception:
            stats_map = {}

    for key in ALL_ASSETS:
        if only_set is not None and key not in only_set:
            continue
        print(f"=== BUILDING {key} ===")
        st = builders[key](repo_root, tmp_dir)
        stats_map[st["file"]] = st

    if not skip_render:
        render_contact_sheet(repo_root, sheet_out, stats_map, os.path.join(tmp_dir, "renders"))

    os.makedirs(os.path.dirname(summary_json), exist_ok=True)
    with open(summary_json, "w", encoding="utf-8") as f:
        json.dump(stats_map, f, indent=2)

    if os.path.isdir(tmp_dir):
        shutil.rmtree(tmp_dir, ignore_errors=True)
    print("ORBITAL_FLAGSHIPS_V0241_OK")


if __name__ == "__main__":
    main()
