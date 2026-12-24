#!/usr/bin/env python3
"""
Build 7 Film-Reference AAA Orbital Capital Ships & Death Star Assets for Omega Squadrons v0.24.0.

Exports packed 2K/1K PBR GLB assets (glTF 2.0, Y-up, standard starship nose toward -Z):
  1. assets/env/ds_exhaust_port_aaa.glb   (~12-16k tris, Ep IV Thermal Exhaust Port & Trench Terminus)
  2. assets/env/ds_trench_greeble_aaa.glb (~3.5-5k tris, unit 1x1x1m modular ILM trench greeble cluster)
  3. assets/env/ds_catwalk_truss_aaa.glb  (~2.5-3.5k tris, 96m beveled skeletal Imperial girder bridge)
  4. assets/env/mc80_liberty_aaa.glb      (~26-32k tris, Ep VI Mon Calamari MC80 Liberty, nose -Z)
  5. assets/env/interdictor_aaa.glb       (~28-34k tris, Rebels Immobilizer 418 w/ Sub_Bridge & Sub_GravWell_1..4, nose -Z)
  6. assets/env/supremacy_mega_aaa.glb    (~38-48k tris, Ep VIII First Order Supremacy flying-wing, nose -Z)
  7. assets/env/vong_worldship_aaa.glb    (~32-40k tris, NJO Yuuzhan Vong Koros-Strohna Worldship, nose -Z)

Also re-imports every exported GLB and renders a 12-panel (4x3) high-resolution EEVEE studio
verification contact sheet showing all 7 GLBs (bow, aft, ventral & detail angles).

Usage:
  blender --background --python tools/build_orbital_flagships_v0240.py -- \
    [--out-root <repo>] [--sheet-out <png>] [--only <csv>] [--skip-render]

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
    r"\scratch\v0240_orbital_flagships_sheet.png"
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


def _save_jpg(arr_u8, path, quality=88):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(arr_u8, mode="RGB").save(path, format="JPEG", quality=quality, optimize=True)


def _build_aztek_grid(size, seed=1977, row_range=(64, 148), col_range=(72, 180), hatch_prob=0.28, micro_grid=True):
    """Generates ILM-style multi-layered Aztek starship hull paneling."""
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
            bevel[y0 + sw : min(S, y0 + sw * 2), :] += 0.52
        if y0 - sw >= 0:
            bevel[y0 - sw : y0, :] -= 0.28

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
            # Multi-tone Aztek variation (distinct light/mid/dark plates)
            tone_cat = brng.choice([-0.11, -0.055, 0.0, 0.045, 0.095], p=[0.14, 0.24, 0.28, 0.22, 0.12])
            pv = float(tone_cat + brng.uniform(-0.025, 0.025))
            pvar[y0:y1, x0:x1] = pv
            pheight[y0:y1, x0:x1] = pv * 2.2

            seam[y0:y1, x0 : min(S, x0 + sw)] = np.maximum(seam[y0:y1, x0 : min(S, x0 + sw)], 0.94)
            if x0 + sw * 2 < S:
                bevel[y0:y1, x0 + sw : min(S, x0 + sw * 2)] += 0.38

            # Access hatches & recessed sub-panels
            if brng.random() < hatch_prob and ph >= 48 and pw >= 56:
                hy0 = y0 + int(ph * float(brng.uniform(0.18, 0.28)))
                hy1 = y1 - int(ph * float(brng.uniform(0.18, 0.28)))
                hx0 = x0 + int(pw * float(brng.uniform(0.16, 0.26)))
                hx1 = x1 - int(pw * float(brng.uniform(0.16, 0.26)))
                if hy1 - hy0 >= 14 and hx1 - hx0 >= 16:
                    delta_h = -0.34 if brng.random() < 0.65 else 0.26
                    pheight[hy0:hy1, hx0:hx1] += delta_h
                    pvar[hy0:hy1, hx0:hx1] += delta_h * 0.16
                    seam[hy0 : hy0 + sw, hx0:hx1] = 1.0
                    seam[max(0, hy1 - sw) : hy1, hx0:hx1] = 1.0
                    seam[hy0:hy1, hx0 : hx0 + sw] = 1.0
                    seam[hy0:hy1, max(0, hx1 - sw) : hx1] = 1.0

            # Corner fastener bolts
            if ph >= 44 and pw >= 48:
                pad = max(4, sw * 3)
                for ry in (y0 + pad, max(y0, y1 - pad - sw)):
                    for rx in (x0 + pad, max(x0, x1 - pad - sw)):
                        rivet[ry : min(S, ry + sw), rx : min(S, rx + sw)] = 1.0

    if micro_grid:
        step = max(24, S // 32)
        yy = np.arange(S)
        xx = np.arange(S)
        mg_y = ((yy % step) == 0).astype(np.float32)[:, None]
        mg_x = ((xx % step) == 0).astype(np.float32)[None, :]
        seam = np.maximum(seam, np.maximum(mg_y, mg_x) * 0.32)

    return seam, bevel, pvar, pheight, rivet


def gen_imperial_armor_set(
    tex_dir,
    prefix,
    size=2048,
    base_rgb=(0.66, 0.69, 0.72),
    grime_rgb=(0.24, 0.26, 0.28),
    metallic_base=0.38,
    rough_base=0.52,
    seed=1977,
    row_range=(56, 136),
    col_range=(68, 172),
    grime_amt=0.22,
    quality=86,
):
    seam, bevel, pvar, pheight, rivet = _build_aztek_grid(
        size, seed=seed, row_range=row_range, col_range=col_range, hatch_prob=0.32, micro_grid=True
    )
    fbm1 = _fbm_tileable(size, 6, 5, seed=seed + 17)
    fbm2 = _fbm_tileable(size, 32, 3, seed=seed + 53)
    # Subtle longitudinal exhaust/space weathering streaks
    st_small = _fbm_tileable(size // 4, 16, 4, seed=seed + 91)
    st_blur = (np.roll(st_small, -1, axis=0) + st_small + np.roll(st_small, 1, axis=0)) / 3.0
    st_col = 0.55 * np.mean(st_blur, axis=0, keepdims=True) + 0.45 * st_blur
    streaks = np.asarray(
        Image.fromarray(np.clip(st_col * 255.0, 0, 255).astype(np.uint8), mode="L").resize((size, size), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0

    grime = np.clip((fbm1 * 0.52 + streaks * 0.48 - 0.38) * 1.45, 0.0, 1.0)
    base = np.array(base_rgb, dtype=np.float32)[None, None, :]
    gcol = np.array(grime_rgb, dtype=np.float32)[None, None, :]

    alb = base * (1.0 + pvar[..., None] * 1.15 + (fbm2[..., None] - 0.5) * 0.09)
    alb *= (1.0 - seam[..., None] * 0.44) * (1.0 - rivet[..., None] * 0.28)
    alb += bevel[..., None] * 0.068
    alb = alb * (1.0 - grime[..., None] * grime_amt) + gcol * (grime[..., None] * grime_amt)

    hmap = pheight * 0.42 - seam * 0.78 - rivet * 0.38 + bevel * 0.28 + (fbm2 - 0.5) * 0.14
    nrm = _height_to_normal(hmap, strength=3.6)

    ao = np.clip(1.0 - seam * 0.48 - rivet * 0.22 - grime * 0.16, 0.34, 1.0)
    rough = np.clip(rough_base + (fbm1 - 0.5) * 0.16 + grime * 0.18 + seam * 0.14 - pvar * 0.42 - bevel * 0.10, 0.20, 0.90)
    metal = np.clip(metallic_base + pvar * 0.32 - grime * 0.16 - seam * 0.14 + bevel * 0.08, 0.08, 0.92)
    orm = np.stack([ao, rough, metal], axis=-1)

    p_alb = os.path.join(tex_dir, f"{prefix}_alb.jpg")
    p_nrm = os.path.join(tex_dir, f"{prefix}_nrm.jpg")
    p_orm = os.path.join(tex_dir, f"{prefix}_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 8, 242).astype(np.uint8), p_alb, quality)
    _save_jpg(nrm, p_nrm, quality)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), p_orm, max(82, quality - 2))
    return p_alb, p_nrm, p_orm


def gen_trench_city_window_set(
    tex_dir,
    prefix,
    size=2048,
    base_rgb=(0.14, 0.16, 0.19),
    win_col_a=(0.86, 0.94, 1.00),
    win_col_b=(0.56, 0.84, 1.00),
    win_col_c=(1.00, 0.82, 0.52),
    density=0.52,
    city_grid=False,
    seed=2017,
    quality=86,
):
    """Generates dark steel industrial trench / megacity plating + crisp 2K emissive window grids."""
    S = size
    seam, bevel, pvar, pheight, rivet = _build_aztek_grid(
        S, seed=seed, row_range=(40, 96), col_range=(48, 128), hatch_prob=0.26, micro_grid=True
    )
    fbm1 = _fbm_tileable(S, 10, 4, seed=seed + 23)
    base = np.array(base_rgb, dtype=np.float32)[None, None, :]
    alb = base * (1.0 + pvar[..., None] * 0.9 + (fbm1[..., None] - 0.5) * 0.16)
    alb *= (1.0 - seam[..., None] * 0.45)
    alb += bevel[..., None] * 0.055

    emi = np.zeros((S, S, 3), dtype=np.float32)
    win_mask = np.zeros((S, S), dtype=np.float32)
    rng = np.random.default_rng(seed + 777)

    # Dense horizontal strips of architectural starship/megacity windows
    row_step = max(12, S // (76 if not city_grid else 64))
    win_h = max(3, S // (420 if not city_grid else 290))
    for ry in range(row_step // 2, S - row_step // 2, row_step):
        if rng.random() > density:
            continue
        num_seg = int(rng.integers(6, 18 if city_grid else 14))
        for _ in range(num_seg):
            x0 = int(rng.integers(0, S - 32))
            seg_len = int(rng.integers(S // 36, S // 8))
            x1 = min(S - 2, x0 + seg_len)
            sub_step = max(5, S // (220 if not city_grid else 170))
            pick = rng.random()
            if pick < 0.58:
                col = np.array(win_col_a, dtype=np.float32)
            elif pick < 0.90:
                col = np.array(win_col_b, dtype=np.float32)
            else:
                col = np.array(win_col_c, dtype=np.float32)
            for wx in range(x0, x1 - sub_step, sub_step):
                if rng.random() < (0.80 if city_grid else 0.72):
                    bri = float(rng.uniform(0.62, 1.0))
                    w_w = max(3, sub_step - max(1, sub_step // 4))
                    emi[ry : min(S, ry + win_h), wx : min(S, wx + w_w)] = col * bri
                    win_mask[ry : min(S, ry + win_h), wx : min(S, wx + w_w)] = 1.0
        if rng.random() < (0.55 if city_grid else 0.35) and ry + win_h * 3 < S:
            ry2 = ry + win_h * 2 + 1
            x0 = int(rng.integers(0, S - 64))
            x1 = min(S - 2, x0 + int(rng.integers(S // 20, S // 7)))
            sub_step = max(5, S // 190)
            col = np.array(win_col_a, dtype=np.float32)
            for wx in range(x0, x1 - sub_step, sub_step):
                if rng.random() < 0.72:
                    bri = float(rng.uniform(0.55, 0.98))
                    w_w = max(3, sub_step - max(1, sub_step // 4))
                    emi[ry2 : min(S, ry2 + win_h), wx : min(S, wx + w_w)] = col * bri
                    win_mask[ry2 : min(S, ry2 + win_h), wx : min(S, wx + w_w)] = 1.0

    # Vertical glowing elevator/reactor light shafts + megacity glowing avenue grids for Supremacy
    num_v = max(24, S // (32 if city_grid else 64))
    for _ in range(num_v):
        vx = int(rng.integers(8, S - 8))
        vy0 = int(rng.integers(0, S - S // 6))
        vy1 = min(S - 2, vy0 + int(rng.integers(S // 24, S // 6)))
        vw = max(3, S // (320 if city_grid else 512))
        col = np.array(win_col_b if rng.random() < 0.65 else win_col_a, dtype=np.float32) * float(rng.uniform(0.6, 1.0))
        emi[vy0:vy1, vx : min(S, vx + vw)] = np.maximum(emi[vy0:vy1, vx : min(S, vx + vw)], col)
        win_mask[vy0:vy1, vx : min(S, vx + vw)] = 1.0

    if city_grid:
        # Illuminated megacity canyon avenues & plaza light clusters (crisp at orbital distance!)
        for _ in range(42):
            px0 = int(rng.integers(16, S - 128))
            py0 = int(rng.integers(16, S - 96))
            pw = int(rng.integers(32, 110))
            ph = int(rng.integers(20, 72))
            col = np.array(win_col_b if rng.random() < 0.55 else win_col_a, dtype=np.float32)
            for gy in range(py0, min(S - 4, py0 + ph), 12):
                for gx in range(px0, min(S - 4, px0 + pw), 14):
                    if rng.random() < 0.78:
                        bri = float(rng.uniform(0.60, 1.0))
                        emi[gy : gy + 5, gx : gx + 9] = np.maximum(emi[gy : gy + 5, gx : gx + 9], col * bri)
                        win_mask[gy : gy + 5, gx : gx + 9] = 1.0

    alb = alb * (1.0 - win_mask[..., None] * 0.45) + emi * 0.55
    hmap = pheight * 0.38 - seam * 0.72 - win_mask * 0.55 + bevel * 0.24
    nrm = _height_to_normal(hmap, strength=3.4)
    ao = np.clip(1.0 - seam * 0.44 - win_mask * 0.15, 0.35, 1.0)
    rough = np.clip(0.42 + (fbm1 - 0.5) * 0.16 + seam * 0.16 - win_mask * 0.28, 0.14, 0.88)
    metal = np.clip(0.68 - seam * 0.16 - win_mask * 0.50, 0.12, 0.92)
    orm = np.stack([ao, rough, metal], axis=-1)

    p_alb = os.path.join(tex_dir, f"{prefix}_alb.jpg")
    p_nrm = os.path.join(tex_dir, f"{prefix}_nrm.jpg")
    p_orm = os.path.join(tex_dir, f"{prefix}_orm.jpg")
    p_emi = os.path.join(tex_dir, f"{prefix}_emi.jpg")
    _save_jpg(np.clip(alb * 255.0, 4, 248).astype(np.uint8), p_alb, quality)
    _save_jpg(nrm, p_nrm, quality)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), p_orm, max(82, quality - 2))
    _save_jpg(np.clip(emi * 255.0, 0, 255).astype(np.uint8), p_emi, quality)
    return p_alb, p_nrm, p_orm, p_emi


def gen_moncal_organic_hull_set(tex_dir, prefix, size=2048, base_rgb=(0.68, 0.65, 0.60), seed=1983, quality=86):
    """Generates mottled organic-industrial Mon Calamari curved armor plating (Episode VI Liberty)."""
    S = size
    fbm_big = _fbm_tileable(S, 5, 5, seed=seed)
    fbm_med = _fbm_tileable(S, 14, 4, seed=seed + 31)
    fbm_fine = _fbm_tileable(S, 48, 3, seed=seed + 67)
    seam, bevel, pvar, pheight, rivet = _build_aztek_grid(
        S, seed=seed + 101, row_range=(78, 168), col_range=(96, 210), hatch_prob=0.22, micro_grid=False
    )

    # Curvilinear organic panel bands modulated by smooth wave
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    wave = np.sin(xx * math.tau * 3.0 + fbm_big * 2.2) * 0.04
    band = np.sin((yy + wave) * math.tau * 8.0)
    org_seam = (np.abs(band) < 0.032).astype(np.float32)
    comb_seam = np.clip(seam * 0.68 + org_seam * 0.58, 0.0, 1.0)

    # Iconic Mon Calamari warm cream-grey + muted oceanic taupe-grey organic mottling
    base = np.array(base_rgb, dtype=np.float32)[None, None, :]
    mottle_dark = np.array([base_rgb[0] * 0.68, base_rgb[1] * 0.67, base_rgb[2] * 0.65], dtype=np.float32)[None, None, :]
    mottle_warm = np.array([base_rgb[0] * 1.08, base_rgb[1] * 1.03, base_rgb[2] * 0.94], dtype=np.float32)[None, None, :]

    m_mask = np.clip((fbm_big * 0.65 + fbm_med * 0.35 - 0.36) * 2.1, 0.0, 1.0)
    w_mask = np.clip((fbm_med - 0.52) * 2.4, 0.0, 1.0)
    alb = base * (1.0 - m_mask[..., None] * 0.55) + mottle_dark * (m_mask[..., None] * 0.55)
    alb = alb * (1.0 - w_mask[..., None] * 0.28) + mottle_warm * (w_mask[..., None] * 0.28)
    alb *= (1.0 + pvar[..., None] * 0.58 + (fbm_fine[..., None] - 0.5) * 0.08)
    alb *= (1.0 - comb_seam[..., None] * 0.38)
    alb += bevel[..., None] * 0.042

    hmap = pheight * 0.28 - comb_seam * 0.64 + (fbm_med - 0.5) * 0.22 + (fbm_fine - 0.5) * 0.12
    nrm = _height_to_normal(hmap, strength=3.0)
    ao = np.clip(1.0 - comb_seam * 0.42 - m_mask * 0.14, 0.40, 1.0)
    rough = np.clip(0.46 + m_mask * 0.18 + comb_seam * 0.14 + (fbm_fine - 0.5) * 0.12, 0.28, 0.84)
    metal = np.clip(0.28 + (1.0 - m_mask) * 0.14 - comb_seam * 0.12, 0.10, 0.52)
    orm = np.stack([ao, rough, metal], axis=-1)

    p_alb = os.path.join(tex_dir, f"{prefix}_alb.jpg")
    p_nrm = os.path.join(tex_dir, f"{prefix}_nrm.jpg")
    p_orm = os.path.join(tex_dir, f"{prefix}_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 14, 240).astype(np.uint8), p_alb, quality)
    _save_jpg(nrm, p_nrm, quality)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), p_orm, max(82, quality - 2))
    return p_alb, p_nrm, p_orm


def gen_vong_coral_set(tex_dir, prefix, size=2048, is_chitin=False, seed=2500, quality=86):
    """Generates organic pitted Yorik-coral bio-rock or calcified bone-chitin exoskeleton PBR textures."""
    S = size
    f1 = _fbm_tileable(S, 6, 5, seed=seed)
    f2 = _fbm_tileable(S, 18, 4, seed=seed + 37)
    r1 = _ridged_tileable(S, 8, 5, seed=seed + 79)
    r2 = _ridged_tileable(S, 24, 4, seed=seed + 113)
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    # Organic longitudinal fibrous bone/coral striations
    fibers = 0.5 + 0.5 * np.sin((xx * 28.0 + f1 * 2.8) * math.tau)
    pores = np.clip((f2 * 0.6 + (1.0 - r2) * 0.4 - 0.60) * 3.8, 0.0, 1.0)

    if is_chitin:
        # Calcified bone-ochre / warm ivory-umber skeletal chitin
        c_hi = np.array([0.66, 0.56, 0.42], dtype=np.float32)[None, None, :]
        c_mid = np.array([0.44, 0.34, 0.25], dtype=np.float32)[None, None, :]
        c_crev = np.array([0.18, 0.12, 0.09], dtype=np.float32)[None, None, :]
        t = np.clip(r1 * 0.58 + fibers * 0.28 + f1 * 0.14, 0.0, 1.0)
        alb = c_mid * (1.0 - t[..., None]) + c_hi * t[..., None]
        alb = alb * (1.0 - pores[..., None] * 0.65) + c_crev * (pores[..., None] * 0.65)
        hmap = r1 * 0.62 + fibers * 0.26 - pores * 0.68 + (f2 - 0.5) * 0.18
        nrm = _height_to_normal(hmap, strength=4.2)
        ao = np.clip(1.0 - pores * 0.52 - (1.0 - r1) * 0.26, 0.28, 1.0)
        rough = np.clip(0.42 + pores * 0.36 + (1.0 - r1) * 0.18, 0.26, 0.92)
        metal = np.clip(0.14 + r1 * 0.10 - pores * 0.10, 0.04, 0.28)
    else:
        # Deep volcanic burnt-umber / obsidian-crimson porous Yorik-coral
        c_hi = np.array([0.38, 0.20, 0.15], dtype=np.float32)[None, None, :]
        c_mid = np.array([0.23, 0.13, 0.11], dtype=np.float32)[None, None, :]
        c_lo = np.array([0.10, 0.07, 0.07], dtype=np.float32)[None, None, :]
        c_vein = np.array([0.48, 0.24, 0.14], dtype=np.float32)[None, None, :]
        t = np.clip(r1 * 0.52 + f1 * 0.48, 0.0, 1.0)
        alb = c_lo * (1.0 - t[..., None]) + c_mid * t[..., None]
        ridge_m = np.clip((r1 - 0.55) * 2.4, 0.0, 1.0)
        alb = alb * (1.0 - ridge_m[..., None] * 0.65) + c_hi * (ridge_m[..., None] * 0.65)
        vein_m = np.clip((r2 * fibers - 0.55) * 2.5, 0.0, 1.0)
        alb = alb * (1.0 - vein_m[..., None] * 0.35) + c_vein * (vein_m[..., None] * 0.35)
        alb *= (1.0 - pores[..., None] * 0.55)
        hmap = r1 * 0.68 + r2 * 0.32 + fibers * 0.18 - pores * 0.85
        nrm = _height_to_normal(hmap, strength=4.8)
        ao = np.clip(1.0 - pores * 0.58 - (1.0 - r1) * 0.30, 0.24, 1.0)
        rough = np.clip(0.58 + pores * 0.28 + (1.0 - r1) * 0.16, 0.36, 0.94)
        metal = np.clip(0.10 + ridge_m * 0.12 - pores * 0.08, 0.02, 0.26)

    orm = np.stack([ao, rough, metal], axis=-1)
    p_alb = os.path.join(tex_dir, f"{prefix}_alb.jpg")
    p_nrm = os.path.join(tex_dir, f"{prefix}_nrm.jpg")
    p_orm = os.path.join(tex_dir, f"{prefix}_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 4, 240).astype(np.uint8), p_alb, quality)
    _save_jpg(nrm, p_nrm, quality)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), p_orm, max(82, quality - 2))
    return p_alb, p_nrm, p_orm


def gen_emissive_pattern_set(tex_dir, prefix, kind, size=512, quality=88):
    """Generates rich textured emissive + albedo (+ optional normal/ORM) maps for engines, windows, vents, singularities."""
    S = size
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    cx, cy = xx - 0.5, yy - 0.5
    rad = np.sqrt(cx * cx + cy * cy) * 2.0
    ang = np.arctan2(cy, cx)

    p_nrm = None
    p_orm = None

    if kind == "ds_port_cyan":
        # Intense glowing cyan-white thermal exhaust bore with radial plasma grid & radiant center
        n = _fbm_tileable(S, 8, 4, seed=401)
        rings = 0.5 + 0.5 * np.sin(rad * math.pi * 8.0)
        spokes = 0.5 + 0.5 * np.cos(ang * 12.0)
        baffle = np.clip((rings * 0.55 + spokes * 0.45 - 0.68) * 2.6, 0.0, 0.36)
        core = np.clip(1.22 - rad * 0.55 + (n - 0.5) * 0.14, 0.35, 1.0)
        glow = np.clip(core * (1.0 - baffle * 0.36), 0.28, 1.0)
        emi = np.stack([
            np.clip(glow * 0.36 + (glow ** 3) * 0.62, 0.0, 1.0),
            np.clip(glow * 0.90 + (glow ** 2) * 0.14, 0.0, 1.0),
            np.clip(glow * 1.08, 0.0, 1.0),
        ], axis=-1)
        alb = emi * 0.85 + 0.12
    elif kind == "red_strobe":
        n = _fbm_tileable(S, 6, 3, seed=419)
        louver = (np.sin(yy * math.tau * 10.0) > -0.35).astype(np.float32)
        glow = (0.68 + 0.32 * n) * (0.45 + 0.55 * louver)
        emi = np.stack([np.clip(glow * 1.05, 0, 1), np.clip(glow * 0.10, 0, 1), np.clip(glow * 0.05, 0, 1)], axis=-1)
        alb = np.stack([0.42 + glow * 0.5, 0.05 + glow * 0.06, 0.04 + glow * 0.04], axis=-1)
    elif kind == "ds_slit_win":
        # Warm-white / pale-amber Imperial control room slits
        rng = np.random.default_rng(433)
        emi = np.zeros((S, S, 3), dtype=np.float32)
        alb = np.full((S, S, 3), (0.08, 0.09, 0.10), dtype=np.float32)
        for ry in range(18, S - 18, 36):
            for rx in range(14, S - 28, 26):
                if rng.random() < 0.76:
                    bri = float(rng.uniform(0.55, 1.0))
                    c = np.array([1.0, 0.94, 0.82], dtype=np.float32) if rng.random() < 0.7 else np.array([0.82, 0.92, 1.0], dtype=np.float32)
                    emi[ry : ry + 10, rx : rx + 16] = c * bri
                    alb[ry : ry + 10, rx : rx + 16] = c * 0.8
    elif kind == "mc80_amber_win":
        # Iconic Mon Calamari curved warm-amber viewport ribbons
        rng = np.random.default_rng(1983)
        emi = np.zeros((S, S, 3), dtype=np.float32)
        alb = np.full((S, S, 3), (0.14, 0.12, 0.10), dtype=np.float32)
        for ry in range(14, S - 14, 24):
            if rng.random() < 0.25:
                continue
            for rx in range(8, S - 16, 14):
                if rng.random() < 0.82:
                    bri = float(rng.uniform(0.58, 1.0))
                    c = np.array([1.00, 0.74, 0.32], dtype=np.float32) if rng.random() < 0.75 else np.array([1.00, 0.88, 0.58], dtype=np.float32)
                    emi[ry : ry + 9, rx : rx + 9] = c * bri
                    alb[ry : ry + 9, rx : rx + 9] = c * 0.78
    elif kind == "mc80_coral_engine":
        # Coral-orange / amber-gold Mon Calamari plasma engine nozzles
        n = _fbm_tileable(S, 8, 4, seed=505)
        core = np.clip(1.12 - rad * 0.62 + (n - 0.5) * 0.16, 0.15, 1.0)
        rings = 0.82 + 0.18 * np.sin(rad * math.pi * 6.0)
        g = np.clip(core * rings, 0.10, 1.0)
        emi = np.stack([
            np.clip(g * 1.10, 0, 1),
            np.clip(g * 0.58 + (g ** 3) * 0.36, 0, 1),
            np.clip(g * 0.22 + (g ** 4) * 0.42, 0, 1),
        ], axis=-1)
        alb = emi * 0.85 + 0.08
    elif kind == "imp_ion_blue":
        # Saturated Imperial blue-cyan ion engine core with turbine baffle vanes (rich under AgX!)
        n = _fbm_tileable(S, 8, 4, seed=601)
        vanes = (np.abs(np.sin(ang * 8.0)) < 0.10).astype(np.float32) * (rad > 0.28).astype(np.float32)
        core = np.clip(1.16 - rad * 0.54 + (n - 0.5) * 0.12, 0.28, 1.0)
        g = np.clip(core * (1.0 - vanes * 0.42), 0.16, 1.0)
        emi = np.stack([
            np.clip(g * 0.14 + (g ** 4) * 0.68, 0, 1),
            np.clip(g * 0.62 + (g ** 3) * 0.36, 0, 1),
            np.clip(g * 1.12, 0, 1),
        ], axis=-1)
        alb = emi * 0.82 + 0.06
    elif kind == "gravwell_ring":
        # Recessed electric cyan-violet gravity well projector emitter plating + bold concentric rings
        n = _fbm_tileable(S, 12, 4, seed=666)
        ring_a = np.exp(-((yy - 0.25) ** 2) / 0.0042)
        ring_b = np.exp(-((yy - 0.55) ** 2) / 0.0034)
        ring_c = np.exp(-((yy - 0.82) ** 2) / 0.0032)
        merid = (np.abs(np.sin(xx * math.tau * 12.0)) < 0.08).astype(np.float32)
        ring_g = np.clip((ring_a * 1.0 + ring_b * 0.92 + ring_c * 0.84) * (0.82 + 0.18 * n) * (1.0 - merid * 0.45), 0.0, 1.0)
        # Electric cyan-violet blend (cyan center + vivid violet-indigo rim)
        emi = np.stack([
            np.clip(ring_g * 0.48 + (ring_g ** 2) * 0.18, 0, 1),
            np.clip(ring_g * 0.36 + (ring_g ** 3) * 0.62, 0, 1),
            np.clip(ring_g * 1.12, 0, 1),
        ], axis=-1)
        base = np.array([0.46, 0.50, 0.56], dtype=np.float32)[None, None, :] * (0.85 + 0.25 * n[..., None])
        base *= (1.0 - merid[..., None] * 0.32)
        alb = base * (1.0 - ring_g[..., None] * 0.65) + emi * 0.85
        hmap = (1.0 - merid) * 0.35 - ring_g * 0.60 + (n - 0.5) * 0.18
        nrm = _height_to_normal(hmap, strength=3.5)
        orm = np.stack([
            np.clip(1.0 - merid * 0.35 - ring_g * 0.15, 0.4, 1.0),
            np.clip(0.38 + merid * 0.15 - ring_g * 0.24, 0.14, 0.82),
            np.clip(0.58 - ring_g * 0.38, 0.12, 0.85),
        ], axis=-1)
        p_nrm = os.path.join(tex_dir, f"{prefix}_nrm.jpg")
        p_orm = os.path.join(tex_dir, f"{prefix}_orm.jpg")
        _save_jpg(nrm, p_nrm, quality)
        _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), p_orm, max(82, quality - 2))
    elif kind == "fo_crimson":
        # First Order obsidian anodized armor with crisp crimson-red throne/bridge accent strips
        n = _fbm_tileable(S, 10, 4, seed=808)
        strip = ((yy > 0.28) & (yy < 0.72)).astype(np.float32)
        edge = np.exp(-((yy - 0.50) ** 2) / 0.024)
        g = np.clip(strip * (0.76 + 0.24 * edge) * (0.88 + 0.12 * n), 0.0, 1.0)
        emi = np.stack([np.clip(g * 1.10, 0, 1), np.clip(g * 0.05, 0, 1), np.clip(g * 0.05, 0, 1)], axis=-1)
        base = np.array([0.09, 0.095, 0.11], dtype=np.float32)[None, None, :] * (0.88 + 0.22 * n[..., None])
        alb = base * (1.0 - strip[..., None] * 0.7) + emi * 0.78
    elif kind == "fo_engine_bank":
        # Sweeping First Order vivid blue-white hypermatter engine bank with vertical thruster baffles
        n = _fbm_tileable(S, 12, 4, seed=888)
        baffle = (np.abs(np.sin(xx * math.tau * 8.0)) < 0.12).astype(np.float32)
        vband = np.clip(1.0 - np.abs(yy - 0.5) * 1.65, 0.28, 1.0)
        g = np.clip(vband * (0.86 + 0.18 * n) * (1.0 - baffle * 0.58), 0.12, 1.0)
        emi = np.stack([
            np.clip(g * 0.18 + (g ** 3) * 0.68, 0, 1),
            np.clip(g * 0.68 + (g ** 2) * 0.30, 0, 1),
            np.clip(g * 1.12, 0, 1),
        ], axis=-1)
        alb = emi * 0.85 + 0.06
    elif kind == "vong_magma":
        # Molten volcanic orange-gold plasma-vent cavern fissures over cracked obsidian crust
        r = _ridged_tileable(S, 7, 5, seed=2501)
        f = _fbm_tileable(S, 14, 4, seed=2533)
        lava = np.clip((r * 0.72 + f * 0.28 - 0.32) * 2.1, 0.0, 1.0)
        hot = lava ** 2.2
        emi = np.stack([
            np.clip(lava * 1.15, 0, 1),
            np.clip(lava * 0.38 + hot * 0.56, 0, 1),
            np.clip(hot * 0.38, 0, 1),
        ], axis=-1)
        crust = np.array([0.08, 0.05, 0.05], dtype=np.float32)[None, None, :] * (0.7 + 0.6 * f[..., None])
        alb = crust * (1.0 - lava[..., None] * 0.7) + emi * 0.85
        nrm = _height_to_normal((1.0 - lava) * 0.7 + f * 0.25, strength=4.2)
        p_nrm = os.path.join(tex_dir, f"{prefix}_nrm.jpg")
        _save_jpg(nrm, p_nrm, quality)
    elif kind == "vong_dovin":
        # Pulsing obsidian-violet Dovin Basal gravitational singularity vortex
        n = _fbm_tileable(S, 10, 4, seed=2601)
        swirl = 0.5 + 0.5 * np.sin(ang * 5.0 + rad * 11.0 + n * 4.5)
        event_ring = np.exp(-((rad - 0.58) ** 2) / 0.048)
        outer_arc = np.exp(-((rad - 0.88) ** 2) / 0.025) * 0.65
        void_core = np.clip((rad - 0.24) * 3.5, 0.0, 1.0)
        g = np.clip((event_ring * (0.65 + 0.35 * swirl) + outer_arc * swirl) * void_core, 0.0, 1.0)
        emi = np.stack([
            np.clip(g * 0.68 + (g ** 2) * 0.28, 0, 1),
            np.clip(g * 0.18 + (g ** 3) * 0.45, 0, 1),
            np.clip(g * 1.10, 0, 1),
        ], axis=-1)
        obsidian = np.array([0.05, 0.03, 0.08], dtype=np.float32)[None, None, :] * (0.7 + 0.5 * n[..., None])
        alb = obsidian * (1.0 - g[..., None] * 0.5) + emi * 0.75
        nrm = _height_to_normal(swirl * 0.45 + event_ring * 0.35 + n * 0.2, strength=3.6)
        orm = np.stack([
            np.clip(0.85 - (1.0 - void_core) * 0.5, 0.25, 1.0),
            np.clip(0.14 + (1.0 - event_ring) * 0.22, 0.08, 0.55),
            np.clip(0.45 + (1.0 - void_core) * 0.45, 0.20, 0.92),
        ], axis=-1)
        p_nrm = os.path.join(tex_dir, f"{prefix}_nrm.jpg")
        p_orm = os.path.join(tex_dir, f"{prefix}_orm.jpg")
        _save_jpg(nrm, p_nrm, quality)
        _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), p_orm, max(82, quality - 2))
    else:
        emi = np.ones((S, S, 3), dtype=np.float32) * 0.8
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
    roughness=0.52,
    nrm_strength=1.15,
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
    """Builds a beveled tapered polygon prism (e.g. dagger wedges, flying wings, sloped decks)."""
    n = len(poly_bot)
    assert len(poly_top) == n and n >= 3
    if side_mat_idx is None:
        side_mat_idx = mat_idx
    # Ensure CCW winding for outward normals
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
    side_faces = []
    for i in range(n):
        j = (i + 1) % n
        f = bm.faces.new((bot_v[i], bot_v[j], top_v[j], top_v[i]))
        f.material_index = side_mat_idx
        f.smooth = True
        faces.append(f)
        side_faces.append(f)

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
        rb = profile_rz[0][0]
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
    """Smooth Bishop-frame parallel-transport tube/blade sweep along 3D polyline."""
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
    bm, uv_layer, pos_fn, u_segs=32, v_segs=28, mat_idx=0, xform=None,
    u_rep=2.0, v_rep=2.0, cap_start=True, cap_end=True, mat_fn=None,
):
    """
    Lofts a closed tubular organic surface from pos_fn(tv, theta) -> Vector.
    tv in [0, 1], theta in [0, tau). Automatically caps both poles cleanly.
    """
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


def add_louver_bank(bm, uv_layer, width, depth, height, count, xform, mat_frame, mat_fin, mat_back=None, tilt_deg=32.0, uv_scale=0.12):
    """Builds a recessed armored radiator frame containing angled beveled cooling louvers."""
    t_wall = min(width, depth, height) * 0.10
    # Outer perimeter bezel walls (4 sides + recessed back)
    add_beveled_box(bm, uv_layer, (width, t_wall, height), xform @ Matrix.Translation((0, depth * 0.5 - t_wall * 0.5, 0)), mat_frame, t_wall * 0.25, 1, uv_scale)
    add_beveled_box(bm, uv_layer, (width, t_wall, height), xform @ Matrix.Translation((0, -depth * 0.5 + t_wall * 0.5, 0)), mat_frame, t_wall * 0.25, 1, uv_scale)
    add_beveled_box(bm, uv_layer, (t_wall, depth, height), xform @ Matrix.Translation((width * 0.5 - t_wall * 0.5, 0, 0)), mat_frame, t_wall * 0.25, 1, uv_scale)
    add_beveled_box(bm, uv_layer, (t_wall, depth, height), xform @ Matrix.Translation((-width * 0.5 + t_wall * 0.5, 0, 0)), mat_frame, t_wall * 0.25, 1, uv_scale)
    if mat_back is not None:
        add_beveled_box(bm, uv_layer, (width - t_wall * 1.4, depth - t_wall * 1.4, height * 0.18), xform @ Matrix.Translation((0, 0, -height * 0.36)), mat_back, 0.0, 1, uv_scale)

    usable_d = depth - t_wall * 2.2
    step = usable_d / max(1, count)
    fin_t = step * 0.24
    fin_w = width - t_wall * 2.1
    fin_h = height * 0.72
    rot_m = Matrix.Rotation(math.radians(tilt_deg), 4, "X")
    for k in range(count):
        fy = -usable_d * 0.5 + (k + 0.5) * step
        add_beveled_box(
            bm, uv_layer, (fin_w, fin_t, fin_h),
            xform @ Matrix.Translation((0, fy, 0)) @ rot_m,
            mat_fin, fin_t * 0.22, 1, uv_scale,
        )


def add_turbolaser_barbette(bm, uv_layer, xform, scale, mat_hull, mat_gun, twin=True):
    """Compact armored Imperial/First Order heavy turbolaser turret barbette."""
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


def export_glb_and_inspect(objs, out_glb, jpeg_quality=86):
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

    # Compute world-space bbox accounting for node translations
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
        f"glTF_Z=[{stats['bbox_min'][2]:.1f}..{stats['bbox_max'][2]:.1f}]"
    )
    return stats


# ===========================================================================
# 4. ASSET 1: Episode IV Death Star Thermal Exhaust Port & Trench Terminus
#    Target: 12-16k tris, glTF Y-up seated at Y=0, approach from +Z -> -Z
#    (Blender: open approach at -Y, towering rear blast hood at +Y, up = +Z)
# ===========================================================================

def build_ds_exhaust_port(repo_root, tmp_dir):
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_ds_port")
    os.makedirs(tex_dir, exist_ok=True)

    a_alb, a_nrm, a_orm = gen_imperial_armor_set(
        tex_dir, "ds_port_armor", size=2048,
        base_rgb=(0.64, 0.66, 0.68), grime_rgb=(0.24, 0.25, 0.24),
        metallic_base=0.34, rough_base=0.56, seed=1977, grime_amt=0.25, quality=86,
    )
    g_alb, g_nrm, g_orm = gen_imperial_armor_set(
        tex_dir, "ds_port_gun", size=1024,
        base_rgb=(0.22, 0.24, 0.27), grime_rgb=(0.10, 0.11, 0.12),
        metallic_base=0.76, rough_base=0.40, seed=1978,
        row_range=(44, 96), col_range=(52, 112), grime_amt=0.20, quality=86,
    )
    c_alb, _, _, c_emi = gen_emissive_pattern_set(tex_dir, "ds_port_cyan", "ds_port_cyan", size=512)
    r_alb, _, _, r_emi = gen_emissive_pattern_set(tex_dir, "ds_port_red", "red_strobe", size=512)
    w_alb, _, _, w_emi = gen_emissive_pattern_set(tex_dir, "ds_port_win", "ds_slit_win", size=512)

    MAT_ARMOR, MAT_GUN, MAT_CYAN, MAT_RED, MAT_WIN = 0, 1, 2, 3, 4
    mats = [
        make_pbr_mat("Mat_DSPort_Armor", a_alb, a_nrm, a_orm, nrm_strength=1.22),
        make_pbr_mat("Mat_DSPort_Gunmetal", g_alb, g_nrm, g_orm, nrm_strength=1.18),
        make_pbr_mat("Mat_DSPort_ThermalCore", c_alb, emi_path=c_emi, metallic=0.10, roughness=0.20, emi_str=6.5),
        make_pbr_mat("Mat_DSPort_RedStrobe", r_alb, emi_path=r_emi, metallic=0.15, roughness=0.22, emi_str=5.5),
        make_pbr_mat("Mat_DSPort_SlitWin", w_alb, emi_path=w_emi, metallic=0.20, roughness=0.28, emi_str=3.2),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # 1. Heavy stepped octagonal armored base deck (Z = 0..3.4m, ~46m wide)
    def oct_poly(r, cut=0.40):
        c = r * cut
        return [
            (-r, -c), (-c, -r), (c, -r), (r, -c),
            (r, c), (c, r), (-c, r), (-r, c),
        ]

    add_tapered_prism(
        bm, uv, oct_poly(23.5, 0.48), oct_poly(22.2, 0.48), 0.0, 2.2,
        Matrix.Identity(4), MAT_ARMOR, MAT_GUN, bevel_w=0.35, segs=1, uv_scale=0.045,
    )
    # Recessed dark deck perimeter apron panels & approach guide runway (-Y side = glTF +Z approach!)
    add_beveled_box(bm, uv, (24.0, 12.0, 2.6), Matrix.Translation((0.0, -16.5, 1.3)), MAT_ARMOR, 0.30, 1, 0.05)
    add_beveled_box(bm, uv, (14.5, 10.5, 0.55), Matrix.Translation((0.0, -16.8, 2.75)), MAT_GUN, 0.12, 1, 0.07)
    # Recessed approach hazard marker slits on ramp
    for sx in (-5.6, 5.6):
        for py in (-13.5, -16.5, -19.5):
            add_beveled_box(bm, uv, (0.9, 1.8, 0.32), Matrix.Translation((sx, py, 2.96)), MAT_RED, 0.05, 1, 0.25)

    # 2. Tier 2 HOLLOW stepped octagonal fortress housing (Z = 2.0..6.8m, open central shaft bore!)
    # Built as 8-sided outer wall ring around open bore so the central shaft plunges openly to Z=2.6m!
    add_lathe(
        bm, uv,
        [(16.8, 2.0), (14.6, 6.8), (10.8, 6.8), (10.8, 2.0)],
        segs=8, mat_idx=MAT_ARMOR,
        xform=Matrix.Rotation(math.radians(22.5), 4, "Z"),
        cap_bot=False, cap_top=False, u_rep=4.0, v_scale=0.06,
    )
    # 8 heavy radial structural gusset buttresses bracing the octagonal collar
    for k in range(8):
        ang = math.radians(k * 45.0 + 22.5)
        rz = Matrix.Rotation(ang, 4, "Z")
        fin_p = [(-1.8, 0.0), (5.8, 0.0), (5.8, 1.6), (1.8, 6.2), (-1.8, 6.2)]
        xf_fin = rz @ Matrix.Translation((12.4, 0.0, 1.8)) @ Matrix.Rotation(math.radians(90.0), 4, "X")
        add_tapered_prism(bm, uv, fin_p, fin_p, -0.78, 0.78, xf_fin, MAT_ARMOR, MAT_GUN, bevel_w=0.12, segs=1, uv_scale=0.08)

    # 3. Upper 36-segment armored exhaust shaft collar & deeply recessed BLAZING cyan-white 2m-scale bore!
    outer_collar_prof = [
        (11.4, 6.2), (11.2, 8.0), (10.4, 8.4), (10.4, 9.6),
        (9.6, 10.1), (8.6, 10.1), (8.2, 9.8), (7.0, 9.8),
        (6.4, 9.2), (6.4, 7.6), (5.8, 7.2), (5.8, 5.2),
        (5.4, 4.8), (5.4, 2.4),
    ]
    add_lathe(bm, uv, outer_collar_prof, segs=36, mat_idx=MAT_ARMOR, cap_bot=False, cap_top=False, u_rep=4.0, v_scale=0.08)

    # Recessed glowing cyan-white reactor thermal bore floor + tiered plasma throat walls (closed solid so normals ALWAYS point up!)
    core_prof = [
        (0.05, 2.3), (5.38, 2.3), (5.38, 4.4), (5.05, 4.75),
        (4.20, 4.95), (2.20, 5.15), (0.05, 5.25),
    ]
    add_lathe(bm, uv, core_prof, segs=36, mat_idx=MAT_CYAN, cap_bot=False, cap_top=True, u_rep=2.0, v_scale=0.12)
    # Glowing upper inner thermal shaft energy diffuser rings visible from steep AND oblique trench approaches!
    for z_ring, r_in, r_out in ((6.15, 5.28, 5.72), (7.55, 5.56, 6.08), (8.70, 6.12, 6.52)):
        ring_prof = [(r_out, z_ring - 0.35), (r_in, z_ring - 0.25), (r_in, z_ring + 0.25), (r_out, z_ring + 0.35)]
        add_lathe(bm, uv, ring_prof, segs=36, mat_idx=MAT_CYAN, cap_bot=False, cap_top=False, u_rep=4.0, v_scale=0.22)
    # Dark gunmetal louvered thermal baffle ring collars alternating with the cyan plasma bands
    for z_rib, r_in, r_out in ((5.35, 5.25, 5.75), (6.85, 5.45, 5.95), (8.15, 5.85, 6.38)):
        rib_prof = [(r_out, z_rib - 0.26), (r_in, z_rib - 0.18), (r_in, z_rib + 0.18), (r_out, z_rib + 0.26)]
        add_lathe(bm, uv, rib_prof, segs=36, mat_idx=MAT_GUN, cap_bot=False, cap_top=False, u_rep=4.0, v_scale=0.18)
    # Crossed armored thermal baffle grille bars suspended over the glowing cyan-white abyss
    for ang_deg in (0.0, 60.0, 120.0):
        rz = Matrix.Rotation(math.radians(ang_deg), 4, "Z")
        add_beveled_box(bm, uv, (11.2, 0.44, 0.58), rz @ Matrix.Translation((0.0, 0.0, 6.65)), MAT_GUN, 0.06, 1, 0.14)
    # Central glowing diffuser hub suspended at bar intersection
    add_lathe(bm, uv, [(1.65, 6.25), (1.88, 6.65), (1.65, 7.05), (1.20, 7.05), (1.20, 6.25)], segs=24, mat_idx=MAT_GUN, cap_bot=True, cap_top=False)
    add_lathe(bm, uv, [(0.05, 6.85), (1.22, 6.85), (1.22, 7.22), (0.05, 7.28)], segs=24, mat_idx=MAT_CYAN, cap_bot=False, cap_top=True)

    # 18 armored rim fastener clamp blocks around the circular shaft lip
    for k in range(18):
        a = math.tau * k / 18.0
        rz = Matrix.Rotation(a, 4, "Z")
        add_beveled_box(bm, uv, (1.35, 0.92, 0.95), rz @ Matrix.Translation((8.85, 0.0, 10.05)), MAT_GUN, 0.10, 1, 0.12)

    # 4. Four Quadrant Louvered Thermal Heat-Exchanger Baffle Bays (28 beveled fins!)
    for ang_deg in (0.0, 90.0, 180.0, 270.0):
        rz = Matrix.Rotation(math.radians(ang_deg), 4, "Z")
        xf_l = rz @ Matrix.Translation((0.0, -11.4, 5.4)) @ Matrix.Rotation(math.radians(-26.0), 4, "X")
        add_louver_bank(bm, uv, 7.4, 4.4, 1.5, count=7, xform=xf_l, mat_frame=MAT_ARMOR, mat_fin=MAT_GUN, mat_back=MAT_CYAN, tilt_deg=28.0, uv_scale=0.14)

    # 5. Perimeter 24-seg Cryogenic Conduit Pipes & Bolted Pressure Manifolds
    for r_pipe, z_pipe, rad_p in ((12.0, 7.4, 0.58), (14.4, 4.4, 0.72)):
        pts = []
        n_arc = 28
        for k in range(n_arc + 1):
            a = math.radians(-145.0 + 290.0 * k / n_arc)
            pts.append(Vector((r_pipe * math.cos(a), r_pipe * math.sin(a), z_pipe)))
        add_tube_sweep(bm, uv, pts, rad_p, segs=24, mat_idx=MAT_GUN, cap_start=True, cap_end=True, v_scale=0.09)
        # Flanged clamp collars every 5 segments
        for k in range(0, n_arc + 1, 4):
            a = math.radians(-145.0 + 290.0 * k / n_arc)
            rz = Matrix.Rotation(a, 4, "Z")
            add_beveled_box(bm, uv, (rad_p * 2.5, 0.85, rad_p * 2.5), rz @ Matrix.Translation((r_pipe, 0.0, z_pipe)), MAT_ARMOR, 0.08, 1, 0.14)

    # Twin overhead reactor umbilical pipes sweeping down from rear blast wall into shaft collar
    for sx in (-6.2, 6.2):
        umb_pts = [
            Vector((sx * 1.45, 16.5, 19.5)),
            Vector((sx * 1.35, 12.2, 16.8)),
            Vector((sx * 1.15, 9.6, 12.6)),
            Vector((sx, 7.6, 9.4)),
        ]
        add_tube_sweep(bm, uv, umb_pts, [0.95, 0.88, 0.82, 0.80], segs=24, mat_idx=MAT_GUN, cap_start=True, cap_end=True)
        # Pressure expansion cylinder drum mid-pipe
        add_lathe(
            bm, uv, [(1.45, -1.2), (1.58, -0.9), (1.58, 0.9), (1.45, 1.2)],
            segs=24, mat_idx=MAT_ARMOR,
            xform=Matrix.Translation((sx * 1.25, 11.0, 14.8)) @ Matrix.Rotation(math.radians(38.0), 4, "X"),
        )

    # 6. Four Corner Armored Red Warning Strobe Stanchions
    for sx in (-12.8, 12.8):
        for sy in (-12.8, 12.8):
            xf_st = Matrix.Translation((sx, sy, 2.0))
            add_lathe(
                bm, uv,
                [(1.55, 0.0), (1.35, 1.6), (0.95, 2.2), (0.95, 5.2), (1.28, 5.6), (1.28, 6.2)],
                segs=24, mat_idx=MAT_GUN, xform=xf_st, cap_bot=False, cap_top=True,
            )
            # Glowing crimson strobe dome
            add_lathe(
                bm, uv,
                [(0.96, 6.2), (1.02, 6.9), (0.78, 7.55), (0.28, 7.82)],
                segs=24, mat_idx=MAT_RED, xform=xf_st, cap_bot=False, cap_top=True,
            )
            # Armored cage ribs around beacon
            for a_deg in (0.0, 90.0, 180.0, 270.0):
                add_beveled_box(
                    bm, uv, (0.22, 0.28, 1.75),
                    xf_st @ Matrix.Rotation(math.radians(a_deg), 4, "Z") @ Matrix.Translation((1.08, 0.0, 7.0)),
                    MAT_ARMOR, 0.04, 1, 0.2,
                )

    # 7. Flanking Trench Deflector Buttresses & Towering Sloped Rear Blast Hood (+Y = glTF -Z rear!)
    for sx in (-1.0, 1.0):
        # Swept armored deflector wing buttress flanking the trench floor
        wing_bot = [(sx * 14.5, -14.5), (sx * 23.8, -11.0), (sx * 24.4, 18.0), (sx * 14.2, 18.0)]
        wing_top = [(sx * 15.8, -9.5), (sx * 22.8, -7.0), (sx * 23.4, 17.2), (sx * 15.2, 17.2)]
        add_tapered_prism(bm, uv, wing_bot, wing_top, 1.8, 14.8, Matrix.Identity(4), MAT_ARMOR, MAT_ARMOR, bevel_w=0.32, segs=1, uv_scale=0.045)
        # Upper stepped armor turret deck + recessed slit window strip facing inward toward trench
        add_beveled_box(bm, uv, (6.2, 18.5, 4.2), Matrix.Translation((sx * 19.2, 6.2, 16.5)), MAT_ARMOR, 0.25, 1, 0.05)
        add_beveled_box(bm, uv, (0.65, 12.5, 1.65), Matrix.Translation((sx * 15.9, 5.8, 16.4)), MAT_WIN, 0.04, 1, 0.14)
        # Heavy angled blast shield fin on front face of buttress
        add_beveled_box(
            bm, uv, (5.2, 2.2, 10.5),
            Matrix.Translation((sx * 18.8, -9.6, 8.8)) @ Matrix.Rotation(math.radians(-22.0), 4, "X"),
            MAT_GUN, 0.18, 1, 0.06,
        )

    # Towering sloped rear trench terminus blast hood (behind port at +Y = +13..+22m, rising to Z = 23.5m)
    hood_bot = [(-18.5, 12.8), (18.5, 12.8), (22.5, 22.8), (-22.5, 22.8)]
    hood_top = [(-15.5, 9.2), (15.5, 9.2), (19.5, 21.8), (-19.5, 21.8)]
    add_tapered_prism(bm, uv, hood_bot, hood_top, 2.0, 22.6, Matrix.Identity(4), MAT_ARMOR, MAT_ARMOR, bevel_w=0.36, segs=1, uv_scale=0.042)
    # Recessed dark blast overhang soffit + control gallery slit windows overlooking the exhaust bore
    add_beveled_box(bm, uv, (22.0, 2.6, 3.6), Matrix.Translation((0.0, 10.8, 19.8)), MAT_GUN, 0.18, 1, 0.06)
    add_beveled_box(bm, uv, (18.4, 0.55, 1.85), Matrix.Translation((0.0, 9.45, 19.8)), MAT_WIN, 0.04, 1, 0.12)
    # Top armored visor cowls + comms sensor array on blast hood roof
    add_beveled_box(bm, uv, (16.5, 8.2, 2.2), Matrix.Translation((0.0, 15.8, 23.4)), MAT_ARMOR, 0.22, 1, 0.05)
    for sx in (-10.5, 10.5):
        add_beveled_box(bm, uv, (4.8, 7.6, 2.8), Matrix.Translation((sx, 16.0, 23.2)), MAT_GUN, 0.18, 1, 0.06)
    # Sensor dish + comms spire on starboard hood
    add_lathe(
        bm, uv, [(1.9, 0.0), (1.4, 1.6), (0.65, 2.0), (0.45, 5.4), (0.18, 5.6)],
        segs=24, mat_idx=MAT_GUN, xform=Matrix.Translation((11.2, 16.5, 24.4)),
    )

    obj = finalize_mesh_obj("DS_Exhaust_Port_AAA", bm, mats, split_angle_deg=34.0)
    out_glb = os.path.join(repo_root, "assets", "env", "ds_exhaust_port_aaa.glb")
    return export_glb_and_inspect(obj, out_glb, jpeg_quality=86)


# ===========================================================================
# 5. ASSET 2A: Modular ILM Death Star Stepped Surface/Trench Greeble Cluster
#    Target: 3.5-5k tris, strictly inside unit [-0.5, +0.5]^3 MultiMesh volume!
# ===========================================================================

def build_ds_trench_greeble(repo_root, tmp_dir):
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_ds_greeble")
    os.makedirs(tex_dir, exist_ok=True)

    a_alb, a_nrm, a_orm = gen_imperial_armor_set(
        tex_dir, "ds_grb_armor", size=1024,
        base_rgb=(0.62, 0.65, 0.67), grime_rgb=(0.24, 0.25, 0.24),
        metallic_base=0.35, rough_base=0.56, seed=1979,
        row_range=(42, 92), col_range=(48, 108), grime_amt=0.26, quality=86,
    )
    g_alb, g_nrm, g_orm = gen_imperial_armor_set(
        tex_dir, "ds_grb_gun", size=1024,
        base_rgb=(0.23, 0.25, 0.28), grime_rgb=(0.11, 0.12, 0.13),
        metallic_base=0.72, rough_base=0.42, seed=1980,
        row_range=(36, 76), col_range=(40, 88), grime_amt=0.22, quality=85,
    )
    w_alb, _, _, w_emi = gen_emissive_pattern_set(tex_dir, "ds_grb_win", "ds_slit_win", size=512)

    MAT_ARMOR, MAT_GUN, MAT_WIN = 0, 1, 2
    mats = [
        make_pbr_mat("Mat_DSGreeble_Armor", a_alb, a_nrm, a_orm, nrm_strength=1.25),
        make_pbr_mat("Mat_DSGreeble_Gunmetal", g_alb, g_nrm, g_orm, nrm_strength=1.20),
        make_pbr_mat("Mat_DSGreeble_SlitWin", w_alb, emi_path=w_emi, metallic=0.18, roughness=0.28, emi_str=3.0),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # Core stepped hull block staying inside [-0.48..+0.48] so surface features top out cleanly at +/-0.50!
    add_beveled_box(bm, uv, (0.94, 0.94, 0.62), Matrix.Translation((0.0, 0.0, -0.17)), MAT_ARMOR, 0.025, 1, 1.15)
    # Recessed equatorial shadow slot + dark inner machinery band
    add_beveled_box(bm, uv, (0.86, 0.86, 0.14), Matrix.Translation((0.0, 0.0, 0.15)), MAT_GUN, 0.014, 1, 1.35)
    # Glowing recessed Imperial corridor window slits around all 4 sides of the shadow slot!
    for a_deg in (0.0, 90.0, 180.0, 270.0):
        rz = Matrix.Rotation(math.radians(a_deg), 4, "Z")
        add_beveled_box(bm, uv, (0.66, 0.03, 0.075), rz @ Matrix.Translation((0.0, -0.445, 0.15)), MAT_WIN, 0.004, 1, 1.8)
        # Flanking armored vertical rib mullions framing the window slit
        for mx in (-0.36, -0.12, 0.12, 0.36):
            add_beveled_box(bm, uv, (0.045, 0.065, 0.18), rz @ Matrix.Translation((mx, -0.448, 0.15)), MAT_ARMOR, 0.008, 1, 1.5)

    # Upper stepped asymmetric ILM kitbash armor plates (Z = +0.18..+0.48)
    add_beveled_box(bm, uv, (0.56, 0.88, 0.22), Matrix.Translation((-0.18, 0.0, 0.31)), MAT_ARMOR, 0.022, 1, 1.25)
    add_beveled_box(bm, uv, (0.34, 0.54, 0.16), Matrix.Translation((-0.26, -0.14, 0.41)), MAT_ARMOR, 0.018, 1, 1.35)
    add_beveled_box(bm, uv, (0.36, 0.42, 0.14), Matrix.Translation((0.26, 0.22, 0.27)), MAT_ARMOR, 0.018, 1, 1.35)
    # Side vertical stepped buttress plates (so tall wall buttresses have deep facade relief)
    for sx in (-1.0, 1.0):
        add_beveled_box(bm, uv, (0.07, 0.62, 0.44), Matrix.Translation((sx * 0.46, 0.06, -0.18)), MAT_ARMOR, 0.014, 1, 1.35)
        add_beveled_box(bm, uv, (0.05, 0.24, 0.38), Matrix.Translation((sx * 0.47, -0.28, -0.20)), MAT_GUN, 0.010, 1, 1.45)
    for sy in (-1.0, 1.0):
        add_beveled_box(bm, uv, (0.64, 0.065, 0.42), Matrix.Translation((-0.08, sy * 0.46, -0.18)), MAT_ARMOR, 0.014, 1, 1.35)

    # 24-segment Imperial sensor dome + bolted retaining collar on upper starboard terrace
    dome_prof = [
        (0.175, 0.22), (0.175, 0.27), (0.145, 0.29),
        (0.142, 0.34), (0.128, 0.39), (0.098, 0.44), (0.052, 0.475), (0.012, 0.49),
    ]
    add_lathe(bm, uv, dome_prof, segs=24, mat_idx=MAT_ARMOR, xform=Matrix.Translation((0.24, -0.21, 0.0)), cap_bot=False, cap_top=True, u_rep=2.0, v_scale=2.2)
    add_lathe(bm, uv, [(0.185, 0.22), (0.185, 0.265), (0.152, 0.28)], segs=24, mat_idx=MAT_GUN, xform=Matrix.Translation((0.24, -0.21, 0.0)), cap_bot=False, cap_top=False)

    # Louvered radiator cooling fin stack (6 angled beveled fins) on upper aft deck
    add_louver_bank(
        bm, uv, width=0.34, depth=0.32, height=0.11, count=6,
        xform=Matrix.Translation((0.25, 0.22, 0.385)),
        mat_frame=MAT_ARMOR, mat_fin=MAT_GUN, mat_back=None, tilt_deg=26.0, uv_scale=2.0,
    )

    # Twin 24-segment bent conduit manifold pipes wrapping across terrace & down side wall
    for ox in (-0.02, 0.06):
        pts = [
            Vector((ox, -0.45, -0.34)),
            Vector((ox, -0.45, 0.43)),
            Vector((ox, 0.32, 0.43)),
            Vector((ox + 0.14, 0.38, 0.36)),
        ]
        add_tube_sweep(bm, uv, pts, 0.024, segs=24, mat_idx=MAT_GUN, cap_start=True, cap_end=True, v_scale=2.0)

    # Secondary side sensor blister dome on +X face (visible when mounted on vertical canyon walls!)
    add_lathe(
        bm, uv, [(0.13, 0.0), (0.125, 0.03), (0.105, 0.065), (0.062, 0.09), (0.015, 0.10)],
        segs=24, mat_idx=MAT_GUN,
        xform=Matrix.Translation((0.39, 0.12, -0.16)) @ Matrix.Rotation(math.radians(90.0), 4, "Y"),
        cap_bot=False, cap_top=True,
    )
    # Secondary recessed louvered cooling bay on -X flank + pressure cylinders & turret flange (~4.1k tris total!)
    add_louver_bank(
        bm, uv, width=0.28, depth=0.30, height=0.09, count=5,
        xform=Matrix.Translation((-0.44, 0.06, -0.18)) @ Matrix.Rotation(math.radians(-90.0), 4, "Y"),
        mat_frame=MAT_ARMOR, mat_fin=MAT_GUN, mat_back=None, tilt_deg=24.0, uv_scale=2.2,
    )
    for oy in (-0.36, -0.24):
        add_lathe(
            bm, uv, [(0.048, -0.18), (0.056, -0.15), (0.056, 0.15), (0.048, 0.18)],
            segs=24, mat_idx=MAT_GUN,
            xform=Matrix.Translation((-0.26, oy, 0.455)) @ Matrix.Rotation(math.radians(90.0), 4, "Y"),
        )
    # Additional stepped upper penthouse cupola + bolted clamps on -X/+Y deck
    add_beveled_box(bm, uv, (0.28, 0.24, 0.12), Matrix.Translation((-0.24, 0.28, 0.42)), MAT_ARMOR, 0.014, 1, 1.5)
    add_lathe(
        bm, uv, [(0.075, 0.46), (0.070, 0.49), (0.045, 0.495)],
        segs=24, mat_idx=MAT_GUN, xform=Matrix.Translation((-0.24, 0.28, 0.0)), cap_bot=False, cap_top=True,
    )
    for cx in (-0.34, -0.16, 0.16, 0.34):
        add_beveled_box(bm, uv, (0.05, 0.05, 0.06), Matrix.Translation((cx, -0.45, -0.34)), MAT_ARMOR, 0.006, 1, 2.0)

    # Strictly verify & clamp inside [-0.50, +0.50]^3 for clean MultiMesh instancing!
    for v in bm.verts:
        v.co.x = max(-0.498, min(0.498, v.co.x))
        v.co.y = max(-0.498, min(0.498, v.co.y))
        v.co.z = max(-0.498, min(0.498, v.co.z))

    obj = finalize_mesh_obj("DS_Trench_Greeble_AAA", bm, mats, split_angle_deg=34.0)
    out_glb = os.path.join(repo_root, "assets", "env", "ds_trench_greeble_aaa.glb")
    return export_glb_and_inspect(obj, out_glb, jpeg_quality=86)


# ===========================================================================
# 6. ASSET 2B: Death Star Overhead Catwalk Truss Bridge
#    Target: 2.5-3.5k tris, 96.0m (X) x 6.4m (Y) x 9.6m (Z) centered at (0,0,0)
# ===========================================================================

def build_ds_catwalk_truss(repo_root, tmp_dir):
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_ds_catwalk")
    os.makedirs(tex_dir, exist_ok=True)

    a_alb, a_nrm, a_orm = gen_imperial_armor_set(
        tex_dir, "ds_cat_armor", size=1024,
        base_rgb=(0.56, 0.59, 0.62), grime_rgb=(0.20, 0.21, 0.22),
        metallic_base=0.48, rough_base=0.50, seed=1981,
        row_range=(44, 96), col_range=(48, 112), grime_amt=0.22, quality=86,
    )
    g_alb, g_nrm, g_orm = gen_imperial_armor_set(
        tex_dir, "ds_cat_steel", size=1024,
        base_rgb=(0.22, 0.24, 0.27), grime_rgb=(0.09, 0.10, 0.11),
        metallic_base=0.78, rough_base=0.38, seed=1982,
        row_range=(36, 80), col_range=(42, 92), grime_amt=0.18, quality=85,
    )
    r_alb, _, _, r_emi = gen_emissive_pattern_set(tex_dir, "ds_cat_beacon", "red_strobe", size=512)

    MAT_ARMOR, MAT_STEEL, MAT_BEACON = 0, 1, 2
    mats = [
        make_pbr_mat("Mat_DSCatwalk_Armor", a_alb, a_nrm, a_orm, nrm_strength=1.20),
        make_pbr_mat("Mat_DSCatwalk_Steel", g_alb, g_nrm, g_orm, nrm_strength=1.18),
        make_pbr_mat("Mat_DSCatwalk_Beacon", r_alb, emi_path=r_emi, metallic=0.15, roughness=0.25, emi_str=5.2),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    span = 96.0
    half_x = span * 0.5
    half_y = 4.35  # Blender Y -> glTF Z (bridge depth ~9.6m)
    z_top = 2.65   # Blender Z -> glTF Y (bridge height ~6.4m)
    z_bot = -2.45

    # 1. Four main longitudinal beveled box-chord girders (upper & lower, front & back)
    for sy in (-half_y, half_y):
        add_beveled_box(bm, uv, (span, 0.85, 0.92), Matrix.Translation((0.0, sy, z_top)), MAT_ARMOR, 0.10, 1, 0.08)
        add_beveled_box(bm, uv, (span, 0.96, 1.05), Matrix.Translation((0.0, sy, z_bot)), MAT_ARMOR, 0.12, 1, 0.08)

    # 2. Skeletal Warren/Pratt diagonal steel trusses + vertical stanchions across 10 crisp bays (~3.1k tris!)
    n_bays = 10
    bay_w = (span - 6.0) / n_bays
    x_start = -half_x + 3.0
    for bi in range(n_bays + 1):
        bx = x_start + bi * bay_w
        # Vertical side posts & transverse floor/ceiling crossbeams
        for sy in (-half_y, half_y):
            add_beveled_box(bm, uv, (0.64, 0.68, z_top - z_bot), Matrix.Translation((bx, sy, 0.5 * (z_top + z_bot))), MAT_STEEL, 0.06, 1, 0.10)
        add_beveled_box(bm, uv, (0.65, half_y * 2.0, 0.62), Matrix.Translation((bx, 0.0, z_bot + 0.15)), MAT_STEEL, 0.0, 1, 0.10)
        if bi % 2 == 0:
            add_beveled_box(bm, uv, (0.56, half_y * 2.0, 0.52), Matrix.Translation((bx, 0.0, z_top)), MAT_STEEL, 0.0, 1, 0.10)

        # Diagonal Warren brace struts on both front & rear truss faces (beveled for crisp specular edges!)
        if bi < n_bays:
            bx_next = x_start + (bi + 1) * bay_w
            xm = 0.5 * (bx + bx_next)
            zm = 0.5 * (z_top + z_bot)
            diag_len = math.hypot(bay_w, z_top - z_bot) - 0.5
            ang = math.atan2(z_top - z_bot, bay_w) * (1.0 if bi % 2 == 0 else -1.0)
            rot_y = Matrix.Rotation(-ang, 4, "Y")
            for sy in (-half_y, half_y):
                add_beveled_box(bm, uv, (diag_len, 0.48, 0.46), Matrix.Translation((xm, sy, zm)) @ rot_y, MAT_STEEL, 0.05, 1, 0.10)
            # Underside conduit pipe hanger brackets per bay
            for py in (-2.4, 2.4):
                add_beveled_box(bm, uv, (0.55, 1.05, 0.95), Matrix.Translation((xm, py, z_bot - 0.52)), MAT_ARMOR, 0.06, 1, 0.14)

    # 3. Recessed central walkway deck + safety handrails + midspan control junction pod
    add_beveled_box(bm, uv, (span - 4.0, 4.6, 0.45), Matrix.Translation((0.0, 0.0, z_bot + 0.65)), MAT_ARMOR, 0.06, 1, 0.08)
    for ry in (-2.15, 2.15):
        add_beveled_box(bm, uv, (span - 6.0, 0.16, 0.16), Matrix.Translation((0.0, ry, z_bot + 2.05)), MAT_STEEL, 0.0, 1, 0.15)
        add_beveled_box(bm, uv, (span - 6.0, 0.14, 0.14), Matrix.Translation((0.0, ry, z_bot + 1.35)), MAT_STEEL, 0.0, 1, 0.15)

    # Midspan utility junction housing & armor shroud
    add_beveled_box(bm, uv, (8.6, 9.5, 4.4), Matrix.Translation((0.0, 0.0, 0.25)), MAT_ARMOR, 0.22, 1, 0.08)
    add_beveled_box(bm, uv, (6.4, 9.7, 1.8), Matrix.Translation((0.0, 0.0, 0.25)), MAT_STEEL, 0.12, 1, 0.10)

    # 4. Twin 24-segment pressurized conduit pipes slung underneath walkway
    for py in (-2.4, 2.4):
        add_tube_sweep(
            bm, uv,
            [Vector((-half_x + 1.0, py, z_bot - 0.52)), Vector((half_x - 1.0, py, z_bot - 0.52))],
            0.38, segs=24, mat_idx=MAT_STEEL, cap_start=True, cap_end=True, v_scale=0.06,
        )

    # 5. Heavy chamfered trench-wall anchor abutments at X = +/-46..48m
    for sx in (-1.0, 1.0):
        add_beveled_box(bm, uv, (4.2, 9.6, 6.2), Matrix.Translation((sx * (half_x - 2.1), 0.0, 0.10)), MAT_ARMOR, 0.22, 1, 0.08)
        add_beveled_box(bm, uv, (2.4, 8.2, 1.6), Matrix.Translation((sx * (half_x - 5.2), 0.0, z_bot - 0.15)), MAT_STEEL, 0.14, 1, 0.10)

    # 6. Six high-visibility red Imperial flight-clearance warning beacons (underside & flanks)
    for bx in (-26.0, 0.0, 26.0):
        for sy in (-half_y - 0.42, half_y + 0.42):
            add_beveled_box(bm, uv, (1.6, 0.42, 0.72), Matrix.Translation((bx, sy, z_bot - 0.10)), MAT_BEACON, 0.06, 1, 0.25)

    obj = finalize_mesh_obj("DS_Catwalk_Truss_AAA", bm, mats, split_angle_deg=36.0)
    out_glb = os.path.join(repo_root, "assets", "env", "ds_catwalk_truss_aaa.glb")
    return export_glb_and_inspect(obj, out_glb, jpeg_quality=86)


# ===========================================================================
# 7. ASSET 3: Episode VI Mon Calamari MC80 Liberty-Type Star Cruiser
#    Target: 26-32k tris, Length 300m, Wingspan 176m, Nose toward -Z (Blender +Y)
# ===========================================================================

def build_mc80_liberty(repo_root, tmp_dir):
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_mc80")
    os.makedirs(tex_dir, exist_ok=True)

    h_alb, h_nrm, h_orm = gen_moncal_organic_hull_set(
        tex_dir, "mc80_hull", size=2048, base_rgb=(0.68, 0.66, 0.62), seed=1983, quality=86,
    )
    b_alb, b_nrm, b_orm = gen_moncal_organic_hull_set(
        tex_dir, "mc80_blister", size=1024, base_rgb=(0.74, 0.70, 0.64), seed=1984, quality=86,
    )
    t_alb, t_nrm, t_orm = gen_imperial_armor_set(
        tex_dir, "mc80_trim", size=1024,
        base_rgb=(0.25, 0.25, 0.24), grime_rgb=(0.12, 0.11, 0.10),
        metallic_base=0.68, rough_base=0.44, seed=1985,
        row_range=(44, 96), col_range=(48, 112), grime_amt=0.22, quality=85,
    )
    w_alb, _, _, w_emi = gen_emissive_pattern_set(tex_dir, "mc80_win", "mc80_amber_win", size=1024, quality=88)
    e_alb, _, _, e_emi = gen_emissive_pattern_set(tex_dir, "mc80_eng", "mc80_coral_engine", size=512, quality=88)

    MAT_HULL, MAT_BLISTER, MAT_TRIM, MAT_WIN, MAT_ENG = 0, 1, 2, 3, 4
    mats = [
        make_pbr_mat("Mat_MC80_Hull", h_alb, h_nrm, h_orm, nrm_strength=1.18),
        make_pbr_mat("Mat_MC80_Blister", b_alb, b_nrm, b_orm, nrm_strength=1.15),
        make_pbr_mat("Mat_MC80_Trim", t_alb, t_nrm, t_orm, nrm_strength=1.18),
        make_pbr_mat("Mat_MC80_AmberWin", w_alb, emi_path=w_emi, metallic=0.15, roughness=0.26, emi_str=5.2),
        make_pbr_mat("Mat_MC80_CoralEngine", e_alb, emi_path=e_emi, metallic=0.10, roughness=0.20, emi_str=5.8),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # Helper for organic teardrop radius envelope along Y (tv=0 at stern Y=-142, tv=1 at bow Y=+150)
    def hull_dims(tv):
        y = -142.0 + tv * 292.0
        # Asymmetric teardrop: plump mid-aft (tv ~ 0.36), long graceful sleek bow taper
        s_env = math.sin(max(0.0, min(1.0, tv)) * math.pi)
        skew = (1.0 - 0.38 * tv) ** 0.72
        rx = 41.5 * (s_env ** 0.66) * (0.72 + 0.50 * skew)
        rz_dorsal = 23.0 * (s_env ** 0.72) * (0.78 + 0.36 * skew)
        rz_ventral = 18.5 * (s_env ** 0.74) * (0.75 + 0.35 * skew)
        # Flatten stern cleanly for engine transom
        if tv < 0.08:
            st = tv / 0.08
            rx = 26.0 * (0.55 + 0.45 * st)
            rz_dorsal = 14.5 * (0.62 + 0.38 * st)
            rz_ventral = 12.0 * (0.62 + 0.38 * st)
        return y, rx, rz_dorsal, rz_ventral

    # 1. Primary Sculpted Organic Teardrop Fuselage (36 radial x 32 longitudinal segs!)
    # Includes an authentic equatorial recessed viewport trench around the waist!
    def main_hull_fn(tv, theta):
        y, rx, rzd, rzv = hull_dims(tv)
        c = math.cos(theta)
        s = math.sin(theta)
        rz = rzd if s >= 0.0 else rzv
        # Organic soft-blistered hull modulation
        bulge = 1.0 + 0.035 * math.cos(theta * 4.0) * math.sin(tv * math.pi)
        bulge += 0.025 * math.sin(tv * math.pi * 6.0) * (1.0 - abs(c) * 0.4)
        # Recessed equatorial trench notch along sides (|sin(theta)| < 0.16)
        eq_band = abs(s)
        trench_in = 0.0
        if 0.14 < tv < 0.88 and eq_band < 0.14:
            trench_in = (1.0 - eq_band / 0.14) * 2.6 * math.sin((tv - 0.14) / 0.74 * math.pi)
        x = (rx * bulge - trench_in) * c
        z = (rz * bulge) * s
        # Subtle upward nose camber like Episode VI Liberty studio model
        z += 2.2 * math.sin(tv * math.pi) * (tv - 0.35)
        return (x, y, z)

    def main_hull_mat(tv, theta):
        if 0.15 < tv < 0.87 and abs(math.sin(theta)) < 0.085:
            return MAT_TRIM
        return MAT_HULL

    add_sculpted_shell(
        bm, uv, main_hull_fn, u_segs=36, v_segs=32, mat_idx=MAT_HULL,
        u_rep=4.0, v_rep=5.0, cap_start=True, cap_end=True, mat_fn=main_hull_mat,
    )

    # Recessed glowing warm-amber equatorial viewport ribbons running down both flanks!
    for sx in (-1.0, 1.0):
        pts_w = []
        for k in range(22):
            tv = 0.16 + 0.68 * (k / 21.0)
            y, rx, _, _ = hull_dims(tv)
            z_cam = 2.2 * math.sin(tv * math.pi) * (tv - 0.35)
            # Seated visibly inside equatorial trench notch so warm amber portholes glow clearly!
            px = sx * (rx - 0.55)
            pts_w.append(Vector((px, y, z_cam)))
        add_tube_sweep(bm, uv, pts_w, 1.35, segs=12, mat_idx=MAT_WIN, cap_start=True, cap_end=True, u_rep=1.0, v_scale=0.14)

    # 2. Iconic Swept Midship Wing Pods (Signature MC80 Liberty Silhouette!)
    for sx in (-1.0, 1.0):
        # Swept organic airfoil wing lofting smoothly from fuselage flank (X=24) to wingtip pod (X=92)
        def wing_fn(tv, theta, side=sx):
            ax = 24.0 + tv * 68.0
            y_center = -12.0 - tv * 32.0 - 4.5 * (tv ** 2)
            chord_half = 32.5 * (1.0 - 0.44 * tv) + 5.5 * math.sin(tv * math.pi)
            thick_half = 9.4 * (1.0 - 0.56 * tv)
            c = math.cos(theta)
            s = math.sin(theta)
            y = y_center + chord_half * c
            z = -1.0 - tv * 4.2 + thick_half * s * (0.85 + 0.25 * c)
            return (side * ax, y, z)

        add_sculpted_shell(
            bm, uv, wing_fn, u_segs=28, v_segs=14, mat_idx=MAT_HULL,
            u_rep=3.0, v_rep=2.5, cap_start=False, cap_end=True,
        )
        # Curved warm-amber viewport ribbon embedded along wing leading edge!
        w_le_pts = []
        for k in range(9):
            tv = 0.14 + 0.72 * (k / 8.0)
            ax = 24.0 + tv * 68.0
            yc = -12.0 - tv * 32.0 - 4.5 * (tv ** 2)
            ch = 32.5 * (1.0 - 0.44 * tv) + 5.5 * math.sin(tv * math.pi)
            w_le_pts.append(Vector((sx * ax, yc + ch * 0.92, -1.0 - tv * 4.2)))
        add_tube_sweep(bm, uv, w_le_pts, 1.05, segs=10, mat_idx=MAT_WIN, cap_start=True, cap_end=True)

        # Mid-wing sculpted ovoid blister housing + forward amber viewport strip
        def mid_blister_fn(tv, theta, side=sx):
            s_env = math.sin(tv * math.pi)
            y = -64.0 + tv * 70.0
            rx = 12.2 * (s_env ** 0.65)
            rz = 8.8 * (s_env ** 0.70)
            return (side * (60.0 + rx * math.cos(theta)), y, -2.0 + rz * math.sin(theta))

        add_sculpted_shell(
            bm, uv, mid_blister_fn, u_segs=24, v_segs=14, mat_idx=MAT_BLISTER,
            u_rep=2.0, v_rep=2.0, cap_start=True, cap_end=True,
        )

        # Iconic Wingtip Elongated Ovoid Weapon / Sensor Pod (X = +/-91m, length 72m!)
        def wingpod_fn(tv, theta, side=sx):
            s_env = math.sin(tv * math.pi)
            y = -80.0 + tv * 72.0
            rx = 9.6 * (s_env ** 0.62) * (0.85 + 0.22 * (1.0 - tv))
            rz = 8.6 * (s_env ** 0.66) * (0.85 + 0.22 * (1.0 - tv))
            return (side * (91.0 + rx * math.cos(theta)), y, -5.0 + rz * math.sin(theta))

        add_sculpted_shell(
            bm, uv, wingpod_fn, u_segs=28, v_segs=18, mat_idx=MAT_BLISTER,
            u_rep=2.5, v_rep=2.5, cap_start=True, cap_end=True,
        )
        # Forward recessed dark emitter muzzle + glowing amber sensor ring on wingtip pod
        xf_wp_fwd = Matrix.Translation((sx * 91.0, -9.5, -5.0)) @ Matrix.Rotation(math.radians(-90.0), 4, "X")
        add_lathe(bm, uv, [(4.4, 0.0), (3.8, 2.2), (2.5, 2.6)], segs=24, mat_idx=MAT_TRIM, xform=xf_wp_fwd, cap_bot=False, cap_top=True)
        add_lathe(bm, uv, [(4.6, -4.4), (4.8, -2.6), (4.4, -1.8)], segs=24, mat_idx=MAT_WIN, xform=xf_wp_fwd, cap_bot=False, cap_top=False)
        # Wingtip pod aft coral-orange vernier thruster nozzle!
        xf_wp_aft = Matrix.Translation((sx * 91.0, -77.0, -5.0)) @ Matrix.Rotation(math.radians(90.0), 4, "X")
        add_lathe(bm, uv, [(5.4, 0.0), (4.8, 3.8), (3.9, 4.4)], segs=24, mat_idx=MAT_TRIM, xform=xf_wp_aft, cap_bot=False, cap_top=False)
        add_lathe(bm, uv, [(3.8, 3.2), (3.5, 4.2)], segs=24, mat_idx=MAT_ENG, xform=xf_wp_aft, cap_bot=False, cap_top=True)

    # 3. Overlapping Sculpted Ovoid Armor Blisters (Dorsal, Ventral & Flanks!)
    def add_ovoid_blister(cx, cy, cz, rx, ry, rz, mat_idx=MAT_BLISTER, add_win=False, segs_u=24, segs_v=12):
        def b_fn(tv, theta):
            s_env = math.sin(tv * math.pi)
            y = cy - ry + tv * (2.0 * ry)
            r_x = rx * (s_env ** 0.68)
            r_z = rz * (s_env ** 0.72)
            return (cx + r_x * math.cos(theta), y, cz + r_z * math.sin(theta))
        add_sculpted_shell(bm, uv, b_fn, u_segs=segs_u, v_segs=segs_v, mat_idx=mat_idx, u_rep=2.0, v_rep=2.0)
        if add_win:
            # Recessed curving amber viewport strip along blister equator
            w_pts = []
            for k in range(11):
                u_a = math.radians(-55.0 + 110.0 * k / 10.0)
                w_pts.append(Vector((cx + rx * 0.96 * math.sin(u_a), cy + ry * 0.86 * math.cos(u_a), cz + rz * 0.22)))
            add_tube_sweep(bm, uv, w_pts, min(rx, rz) * 0.14, segs=10, mat_idx=MAT_WIN, cap_start=True, cap_end=True)

    # Central dorsal spine overlapping blister cascade (bow to aft)
    add_ovoid_blister(0.0, 96.0, 12.5, 14.0, 34.0, 7.8, MAT_BLISTER, add_win=True, segs_u=28, segs_v=14)
    add_ovoid_blister(0.0, 46.0, 18.2, 20.5, 42.0, 9.6, MAT_BLISTER, add_win=True, segs_u=28, segs_v=14)
    add_ovoid_blister(0.0, -4.0, 20.5, 23.0, 44.0, 10.4, MAT_HULL, add_win=False, segs_u=28, segs_v=14)
    add_ovoid_blister(0.0, -76.0, 16.5, 19.5, 38.0, 9.2, MAT_BLISTER, add_win=False, segs_u=28, segs_v=14)

    # Sculpted Aft-Dorsal Command Bridge Tower (iconic Liberty curved dorsal fin-bridge!)
    add_ovoid_blister(0.0, -40.0, 26.8, 12.2, 24.5, 8.8, MAT_BLISTER, add_win=True, segs_u=28, segs_v=14)
    add_ovoid_blister(0.0, -44.0, 31.8, 7.6, 13.5, 5.2, MAT_HULL, add_win=True, segs_u=24, segs_v=12)
    # Bridge panoramic curved amber observation ribbon
    br_pts = []
    for k in range(13):
        a = math.radians(-70.0 + 140.0 * k / 12.0)
        br_pts.append(Vector((7.5 * math.sin(a), -36.5 + 8.5 * math.cos(a), 32.2)))
    add_tube_sweep(bm, uv, br_pts, 1.05, segs=12, mat_idx=MAT_WIN, cap_start=True, cap_end=True)

    # Flanking dorsal & ventral shoulder blisters
    for sx in (-1.0, 1.0):
        add_ovoid_blister(sx * 16.5, 68.0, 9.5, 10.2, 28.0, 6.8, MAT_BLISTER, add_win=True)
        add_ovoid_blister(sx * 24.5, 22.0, 12.2, 11.8, 32.0, 7.6, MAT_BLISTER, add_win=False)
        add_ovoid_blister(sx * 22.0, -56.0, 11.0, 11.5, 30.0, 7.2, MAT_BLISTER, add_win=True)
        # Ventral sculpted armored belly blisters & hangar bulges
        add_ovoid_blister(sx * 15.5, 32.0, -13.2, 11.0, 32.0, 6.8, MAT_BLISTER, add_win=False)
        add_ovoid_blister(sx * 18.0, -42.0, -12.6, 12.2, 34.0, 7.2, MAT_BLISTER, add_win=False)

    # Central ventral main keel blister & recessed glowing hangar bay alcove
    add_ovoid_blister(0.0, 14.0, -16.8, 16.5, 44.0, 7.6, MAT_HULL, add_win=False, segs_u=28, segs_v=14)
    add_ovoid_blister(0.0, -58.0, -15.2, 14.5, 32.0, 7.2, MAT_BLISTER, add_win=False, segs_u=24, segs_v=12)
    # Recessed illuminated ventral docking bay slot
    add_beveled_box(bm, uv, (12.0, 26.0, 3.4), Matrix.Translation((0.0, 24.0, -21.8)), MAT_TRIM, 0.45, 1, 0.08)
    add_beveled_box(bm, uv, (8.6, 21.0, 0.8), Matrix.Translation((0.0, 24.0, -22.2)), MAT_WIN, 0.12, 1, 0.12)

    # 4. Dorsal & Ventral Mon Calamari Turbolaser Bumps (14 sculpted organic gun blisters!)
    gun_sites = [
        (0.0, 118.0, 13.5, 1.0),
        (-13.5, 84.0, 14.5, 1.0), (13.5, 84.0, 14.5, 1.0),
        (-22.0, 38.0, 17.5, 1.0), (22.0, 38.0, 17.5, 1.0),
        (-48.0, -14.0, 6.2, 1.0), (48.0, -14.0, 6.2, 1.0),
        (-20.0, -82.0, 16.5, 1.0), (20.0, -82.0, 16.5, 1.0),
        (0.0, 78.0, -14.8, -1.0),
        (-18.0, 18.0, -16.8, -1.0), (18.0, 18.0, -16.8, -1.0),
        (-48.0, -18.0, -9.2, -1.0), (48.0, -18.0, -9.2, -1.0),
    ]
    for gx, gy, gz, dir_z in gun_sites:
        rot_x = Matrix.Identity(4) if dir_z > 0 else Matrix.Rotation(math.pi, 4, "X")
        xf_g = Matrix.Translation((gx, gy, gz)) @ rot_x
        add_lathe(
            bm, uv, [(3.6, -0.6), (3.4, 1.0), (2.7, 2.2), (1.6, 2.8), (0.3, 3.0)],
            segs=16, mat_idx=MAT_BLISTER, xform=xf_g, cap_bot=False, cap_top=True,
        )
        # Twin recessed emitter barrels pointing forward (+Y)
        for bx in (-0.85, 0.85):
            add_tube_sweep(
                bm, uv,
                [Vector((bx, 0.8, 1.6)), Vector((bx, 4.6, 1.8))],
                [0.42, 0.24], segs=10, mat_idx=MAT_TRIM, xform=xf_g, cap_start=False, cap_end=True,
            )

    # 5. 11 Clustered Glowing Coral-Orange/Amber Aft Engine Nozzles (13 total incl. wingtip pods!)
    def add_mc80_nozzle(nx, ny, nz, radius, length, segs=28):
        xf_n = Matrix.Translation((nx, ny, nz)) @ Matrix.Rotation(math.radians(90.0), 4, "X")
        # Smooth organic flared hull cowl housing -> recessed dark baffle -> blazing coral-orange core!
        cowl_prof = [
            (radius * 1.24, -length * 0.45),
            (radius * 1.18, 0.0),
            (radius * 1.08, length * 0.55),
            (radius * 0.96, length * 0.92),
            (radius * 0.84, length),
            (radius * 0.78, length * 0.72),
        ]
        add_lathe(bm, uv, cowl_prof, segs=segs, mat_idx=MAT_HULL, xform=xf_n, cap_bot=False, cap_top=False, u_rep=2.0, v_scale=0.10)
        # Dark interior nozzle lip ring
        add_lathe(bm, uv, [(radius * 0.95, length * 0.88), (radius * 0.82, length * 1.02), (radius * 0.76, length * 0.65)], segs=segs, mat_idx=MAT_TRIM, xform=xf_n, cap_bot=False, cap_top=False)
        # Glowing coral-orange/amber recessed plasma thruster cone
        add_lathe(bm, uv, [(radius * 0.75, length * 0.55), (radius * 0.72, length * 0.82), (radius * 0.32, length * 0.92)], segs=segs, mat_idx=MAT_ENG, xform=xf_n, cap_bot=False, cap_top=True, u_rep=1.0, v_scale=0.14)

    # 3 primary large central engine cowls
    add_mc80_nozzle(0.0, -138.0, 2.2, 7.6, 12.0, segs=32)
    add_mc80_nozzle(-11.8, -135.5, -4.4, 6.8, 11.5, segs=32)
    add_mc80_nozzle(11.8, -135.5, -4.4, 6.8, 11.5, segs=32)
    # 4 medium dorsal/ventral flanking stern engines
    add_mc80_nozzle(-13.2, -131.0, 8.2, 4.9, 10.5, segs=24)
    add_mc80_nozzle(13.2, -131.0, 8.2, 4.9, 10.5, segs=24)
    add_mc80_nozzle(-22.8, -124.0, -1.6, 5.2, 11.0, segs=24)
    add_mc80_nozzle(22.8, -124.0, -1.6, 5.2, 11.0, segs=24)
    # 4 outer stern/wing-root cluster thrusters (11 stern + 2 wingtip = 13 total glowing nozzles!)
    add_mc80_nozzle(-31.5, -112.0, -2.8, 4.1, 10.0, segs=24)
    add_mc80_nozzle(31.5, -112.0, -2.8, 4.1, 10.0, segs=24)
    add_mc80_nozzle(-8.5, -128.0, -11.5, 4.0, 9.5, segs=24)
    add_mc80_nozzle(8.5, -128.0, -11.5, 4.0, 9.5, segs=24)

    obj = finalize_mesh_obj("MC80_Liberty_Hull", bm, mats, split_angle_deg=56.0)
    out_glb = os.path.join(repo_root, "assets", "env", "mc80_liberty_aaa.glb")
    return export_glb_and_inspect(obj, out_glb, jpeg_quality=86)


# ===========================================================================
# 8. ASSET 4: Rebels Imperial Immobilizer 418 / Interdictor-Class Star Destroyer
#    Target: 28-34k tris, Length 310m, Nose toward -Z (Blender +Y)
#    Named Sub-Objects: Interdictor_Hull, Sub_Bridge, Sub_GravWell_1..Sub_GravWell_4
# ===========================================================================

def build_interdictor(repo_root, tmp_dir):
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_interdictor")
    os.makedirs(tex_dir, exist_ok=True)

    h_alb, h_nrm, h_orm = gen_imperial_armor_set(
        tex_dir, "imp_hull", size=2048,
        base_rgb=(0.72, 0.75, 0.79), grime_rgb=(0.30, 0.33, 0.37),
        metallic_base=0.34, rough_base=0.48, seed=197704,
        row_range=(52, 128), col_range=(64, 160), grime_amt=0.18, quality=86,
    )
    t_alb, t_nrm, t_orm, t_emi = gen_trench_city_window_set(
        tex_dir, "imp_trench", size=1024,
        base_rgb=(0.24, 0.27, 0.31),
        win_col_a=(0.88, 0.95, 1.00), win_col_b=(0.56, 0.84, 1.00), win_col_c=(1.00, 0.88, 0.62),
        density=0.62, seed=197705, quality=86,
    )
    g_alb, g_nrm, g_orm = gen_imperial_armor_set(
        tex_dir, "imp_gun", size=1024,
        base_rgb=(0.24, 0.26, 0.30), grime_rgb=(0.11, 0.12, 0.14),
        metallic_base=0.76, rough_base=0.38, seed=197706,
        row_range=(42, 92), col_range=(48, 104), grime_amt=0.18, quality=85,
    )
    gw_alb, gw_nrm, gw_orm, gw_emi = gen_emissive_pattern_set(tex_dir, "imp_gravwell", "gravwell_ring", size=1024, quality=86)
    e_alb, _, _, e_emi = gen_emissive_pattern_set(tex_dir, "imp_ion", "imp_ion_blue", size=512, quality=88)

    MAT_HULL, MAT_TRENCH, MAT_GUN, MAT_GRAV, MAT_ION = 0, 1, 2, 3, 4
    mats = [
        make_pbr_mat("Mat_Imp_Hull", h_alb, h_nrm, h_orm, nrm_strength=1.22),
        make_pbr_mat("Mat_Imp_TrenchWin", t_alb, t_nrm, t_orm, emi_path=t_emi, nrm_strength=1.18, emi_str=3.4),
        make_pbr_mat("Mat_Imp_Gunmetal", g_alb, g_nrm, g_orm, nrm_strength=1.16),
        make_pbr_mat("Mat_Imp_GravWell", gw_alb, gw_nrm, gw_orm, emi_path=gw_emi, nrm_strength=1.24, emi_str=5.6),
        make_pbr_mat("Mat_Imp_IonEngine", e_alb, emi_path=e_emi, metallic=0.10, roughness=0.20, emi_str=5.2),
    ]

    # --- A. Main Hull Mesh (Interdictor_Hull) ---
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # Helper: dagger wedge X half-width at Blender Y in [-144..+155] (notched mid-aft KDY profile!)
    def wedge_hw(y):
        if y >= 155.0:
            return 2.2
        if y >= -120.0:
            t = (155.0 - y) / 275.0
            return 2.2 + 80.8 * (t ** 0.96)
        # Slight aft transom chamfer tuck from Y=-120 to -144
        t2 = (-120.0 - y) / 24.0
        return 83.0 - 11.5 * t2

    # 1. Sculpted Upper & Lower Beveled Imperial Dagger Wedge Hulls (separated by notched side brim trench!)
    # Upper dorsal armored wedge shell (with dorsal central spine slope)
    y_stations = [155.0, 128.0, 92.0, 48.0, 6.0, -38.0, -82.0, -120.0, -144.0]
    n_st = len(y_stations)
    # Build upper & lower sculpted hard-edged hull decks via crisp multi-station cross-sections
    # Cross-section per station (8 verts around perimeter: dorsal centerline, dorsal mid, upper brim outer,
    # trench recess top, trench recess bot, lower brim outer, ventral mid, ventral keel)
    hull_rings = []
    for yi, y in enumerate(y_stations):
        t = (155.0 - y) / 299.0
        hw = wedge_hw(y)
        z_top_c = 1.6 + 15.8 * (t ** 0.92)
        z_top_e = 1.0 + 4.2 * t
        z_tr_t = 0.65 + 3.2 * t
        z_tr_b = -0.65 - 3.2 * t
        z_bot_e = -1.0 - 4.2 * t
        z_bot_c = -1.6 - 15.2 * (t ** 0.92)
        in_tr = max(0.8, hw * 0.085)  # Deep notched brim trench recess!
        pts_ring = [
            Vector((0.0, y, z_top_c)),
            Vector((hw * 0.52, y, 0.5 * (z_top_c + z_top_e) + 0.8 * t)),
            Vector((hw, y, z_top_e)),
            Vector((hw - in_tr, y, z_tr_t)),
            Vector((hw - in_tr, y, z_tr_b)),
            Vector((hw, y, z_bot_e)),
            Vector((hw * 0.52, y, 0.5 * (z_bot_c + z_bot_e) - 0.8 * t)),
            Vector((0.0, y, z_bot_c)),
            Vector((-hw * 0.52, y, 0.5 * (z_bot_c + z_bot_e) - 0.8 * t)),
            Vector((-hw, y, z_bot_e)),
            Vector((-(hw - in_tr), y, z_tr_b)),
            Vector((-(hw - in_tr), y, z_tr_t)),
            Vector((-hw, y, z_top_e)),
            Vector((-hw * 0.52, y, 0.5 * (z_top_c + z_top_e) + 0.8 * t)),
        ]
        hull_rings.append([bm.verts.new(p) for p in pts_ring])

    m_ring = len(hull_rings[0])
    # Indices around cross section that belong to the recessed glowing brim trench: (2-3, 3-4, 4-5) & (9-10, 10-11, 11-12)
    trench_edges = {3, 10}
    brim_walls = {2, 4, 9, 11}
    for si in range(n_st - 1):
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
                    lp[uv].uv = (p.y * 0.022, p.z * 0.065)
                else:
                    lp[uv].uv = (p.x * 0.016, p.y * 0.016)

    # Cap bow nose & aft stern transom cleanly
    c_bow = bm.verts.new(Vector((0.0, 155.8, 0.0)))
    for k in range(m_ring):
        k1 = (k + 1) % m_ring
        f = bm.faces.new((c_bow, hull_rings[0][k1], hull_rings[0][k]))
        f.material_index = MAT_HULL
        f.smooth = True
        for lp in f.loops:
            lp[uv].uv = (lp.vert.co.x * 0.02, lp.vert.co.z * 0.02)

    c_aft = bm.verts.new(Vector((0.0, -144.8, 0.0)))
    for k in range(m_ring):
        k1 = (k + 1) % m_ring
        f = bm.faces.new((c_aft, hull_rings[-1][k], hull_rings[-1][k1]))
        f.material_index = MAT_GUN
        f.smooth = True
        for lp in f.loops:
            lp[uv].uv = (lp.vert.co.x * 0.02, lp.vert.co.z * 0.02)

    # 2. Dense Side Brim Trench Greebles, Notched Armor Plates & Recessed Docking Alcoves
    for sx in (-1.0, 1.0):
        for gi in range(14):
            gy = 112.0 - gi * 17.5
            hw = wedge_hw(gy)
            t = (155.0 - gy) / 299.0
            in_x = hw - max(1.0, hw * 0.065)
            h_tr = 1.6 + 4.8 * t
            # Stepped beveled trench mechanical block + conduit rib
            add_beveled_box(
                bm, uv, (2.6 + 2.0 * t, 9.5 + (gi % 3) * 2.5, h_tr * 0.72),
                Matrix.Translation((sx * in_x, gy, 0.0)) @ Matrix.Rotation(math.radians(sx * -16.0), 4, "Z"),
                MAT_TRENCH if gi % 2 == 0 else MAT_GUN, 0.18, 1, 0.05,
            )
        # Signature KDY upper-hull flanking armored armor-plate reliefs (stepped dorsal armor deck!)
        plate_bot = [
            (sx * 3.5, 134.0), (sx * 16.0, 96.0), (sx * 54.0, -24.0),
            (sx * 64.0, -118.0), (sx * 10.0, -118.0), (sx * 3.5, 108.0),
        ]
        plate_top = [
            (sx * 4.5, 130.0), (sx * 15.0, 94.0), (sx * 51.0, -24.0),
            (sx * 60.0, -114.0), (sx * 11.0, -114.0), (sx * 4.5, 106.0),
        ]
        add_tapered_prism(
            bm, uv, plate_bot, plate_top, 0.0, 2.2,
            Matrix.Translation((0.0, 0.0, 6.2)) @ Matrix.Rotation(math.radians(-4.2), 4, "X"),
            MAT_HULL, MAT_TRENCH, bevel_w=0.26, segs=1, uv_scale=0.02,
        )

    # Central raised dorsal armored spine ridge running forward from superstructure to bow!
    spine_bot = [(-5.8, 136.0), (5.8, 136.0), (14.5, -52.0), (-14.5, -52.0)]
    spine_top = [(-3.6, 132.0), (3.6, 132.0), (10.5, -52.0), (-10.5, -52.0)]
    add_tapered_prism(
        bm, uv, spine_bot, spine_top, 0.0, 4.6,
        Matrix.Translation((0.0, 0.0, 8.6)) @ Matrix.Rotation(math.radians(-4.0), 4, "X"),
        MAT_HULL, MAT_TRENCH, bevel_w=0.30, segs=1, uv_scale=0.024,
    )

    # 3. Four Recessed Armored Gravity-Well Housing Collars on Hull (2 dorsal + 2 ventral!)
    # Exact centers matching Sub_GravWell_1..4 below:
    gw_specs = [
        ("Sub_GravWell_1", -27.5, -16.0, 12.2, 1.0),   # Dorsal Port
        ("Sub_GravWell_2",  27.5, -16.0, 12.2, 1.0),   # Dorsal Starboard
        ("Sub_GravWell_3", -27.5, -16.0, -12.2, -1.0), # Ventral Port
        ("Sub_GravWell_4",  27.5, -16.0, -12.2, -1.0), # Ventral Starboard
    ]
    for _, gx, gy, gz, sgn_z in gw_specs:
        rot_x = Matrix.Identity(4) if sgn_z > 0 else Matrix.Rotation(math.pi, 4, "X")
        xf_c = Matrix.Translation((gx, gy, gz - sgn_z * 2.4)) @ rot_x
        # Heavy stepped octagonal-circular armor housing collar cradling the gravity well dome
        add_lathe(
            bm, uv,
            [(21.2, -2.0), (20.8, 1.6), (19.6, 3.2), (18.2, 4.6), (16.8, 4.6), (16.4, 1.2)],
            segs=32, mat_idx=MAT_HULL, xform=xf_c, cap_bot=False, cap_top=False, u_rep=4.0, v_scale=0.05,
        )
        # Dark recessed mechanical cradle ring + 8 armored clamping lugs around collar
        add_lathe(
            bm, uv, [(17.4, 3.8), (16.6, 4.8), (15.8, 3.6)],
            segs=32, mat_idx=MAT_GUN, xform=xf_c, cap_bot=False, cap_top=False,
        )
        for k in range(8):
            a = math.radians(k * 45.0 + 22.5)
            add_beveled_box(
                bm, uv, (3.2, 2.2, 3.2),
                xf_c @ Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((19.0, 0.0, 3.2)),
                MAT_GUN, 0.16, 1, 0.08,
            )

    # 4. Terraced 3-Tier Imperial Superstructure Decks (Y = -56..-142m, aft of dorsal GravWells!)
    # Tier 1 wide beveled citadel terrace (Z = 13.5..21.5)
    t1_bot = [(-18.0, -48.0), (18.0, -48.0), (54.0, -118.0), (48.0, -142.0), (-48.0, -142.0), (-54.0, -118.0)]
    t1_top = [(-15.5, -52.0), (15.5, -52.0), (48.0, -116.0), (43.0, -138.0), (-43.0, -138.0), (-48.0, -116.0)]
    add_tapered_prism(bm, uv, t1_bot, t1_top, 12.5, 21.2, Matrix.Identity(4), MAT_HULL, MAT_TRENCH, bevel_w=0.36, segs=1, uv_scale=0.024)

    # Tier 2 stepped command terrace (Z = 21.0..28.0)
    t2_bot = [(-13.5, -62.0), (13.5, -62.0), (36.5, -116.0), (32.0, -136.0), (-32.0, -136.0), (-36.5, -116.0)]
    t2_top = [(-11.5, -66.0), (11.5, -66.0), (31.5, -114.0), (28.0, -132.0), (-28.0, -132.0), (-31.5, -114.0)]
    add_tapered_prism(bm, uv, t2_bot, t2_top, 20.8, 27.6, Matrix.Identity(4), MAT_HULL, MAT_TRENCH, bevel_w=0.32, segs=1, uv_scale=0.028)

    # Tier 3 upper bridge foundation deck (Z = 27.4..33.0)
    t3_bot = [(-9.5, -78.0), (9.5, -78.0), (22.0, -114.0), (19.5, -130.0), (-19.5, -130.0), (-22.0, -114.0)]
    t3_top = [(-8.2, -82.0), (8.2, -82.0), (18.5, -112.0), (16.5, -126.0), (-16.5, -126.0), (-18.5, -112.0)]
    add_tapered_prism(bm, uv, t3_bot, t3_top, 27.2, 32.8, Matrix.Identity(4), MAT_HULL, MAT_TRENCH, bevel_w=0.28, segs=1, uv_scale=0.032)

    # Flanking Heavy Turbolaser Barbettes & Superstructure Sensor Greebles
    for sx in (-1.0, 1.0):
        for by, bz in ((-74.0, 21.2), (-92.0, 21.2), (-108.0, 21.2)):
            bx = sx * (18.0 + (-74.0 - by) * 0.42)
            add_turbolaser_barbette(bm, uv, Matrix.Translation((bx, by, bz)) @ Matrix.Rotation(math.radians(sx * -20.0), 4, "Z"), 2.4, MAT_HULL, MAT_GUN, twin=False)
        # Forward bow deck heavy twin turbolasers
        for by, bx, bz in ((68.0, 14.5, 9.2), (34.0, 22.0, 10.6)):
            add_turbolaser_barbette(bm, uv, Matrix.Translation((sx * bx, by, bz)), 1.9, MAT_HULL, MAT_GUN, twin=True)
        # Superstructure deck armored generator boxes & radiator louvers
        add_louver_bank(bm, uv, 8.5, 14.0, 2.2, count=6, xform=Matrix.Translation((sx * 24.0, -104.0, 27.8)), mat_frame=MAT_HULL, mat_fin=MAT_GUN, uv_scale=0.10)

    # 5. Rich Ventral Imperial Architecture: Stepped Belly Armor, Lit Hangar Bays, Reactor Collar & Turrets!
    for sx in (-1.0, 1.0):
        # Stepped ventral armor relief decks mirroring the dorsal KDY armor terraces!
        vp_bot = [
            (sx * 4.5, 130.0), (sx * 16.0, 92.0), (sx * 52.0, -24.0),
            (sx * 60.0, -116.0), (sx * 12.0, -116.0), (sx * 4.5, 106.0),
        ]
        vp_top = [
            (sx * 3.8, 132.0), (sx * 15.2, 93.0), (sx * 49.5, -24.0),
            (sx * 57.0, -112.0), (sx * 13.0, -112.0), (sx * 3.8, 108.0),
        ]
        add_tapered_prism(
            bm, uv, vp_bot, vp_top, -2.2, 0.0,
            Matrix.Translation((0.0, 0.0, -6.2)) @ Matrix.Rotation(math.radians(4.2), 4, "X"),
            MAT_HULL, MAT_TRENCH, bevel_w=0.26, segs=1, uv_scale=0.02,
        )
        # Ventral flanking heavy twin turbolaser barbettes & cooling louver bays
        for by, bx, bz in ((62.0, 15.0, -9.6), (-74.0, 34.0, -13.6)):
            add_turbolaser_barbette(
                bm, uv, Matrix.Translation((sx * bx, by, bz)) @ Matrix.Rotation(math.pi, 4, "X"),
                2.0, MAT_HULL, MAT_GUN, twin=True,
            )
        add_louver_bank(
            bm, uv, 9.5, 18.0, 2.2, count=6,
            xform=Matrix.Translation((sx * 24.0, -96.0, -15.4)) @ Matrix.Rotation(math.pi, 4, "X"),
            mat_frame=MAT_HULL, mat_fin=MAT_GUN, uv_scale=0.09,
        )

    # Central raised beveled ventral keel spine + cavernous illuminated Star Destroyer ventral hangar bay!
    vk_bot = [(-13.5, -52.0), (13.5, -52.0), (5.5, 134.0), (-5.5, 134.0)]
    vk_top = [(-10.5, -52.0), (10.5, -52.0), (3.8, 130.0), (-3.8, 130.0)]
    add_tapered_prism(
        bm, uv, vk_bot, vk_top, -4.4, 0.0,
        Matrix.Translation((0.0, 0.0, -8.4)) @ Matrix.Rotation(math.radians(3.8), 4, "X"),
        MAT_HULL, MAT_TRENCH, bevel_w=0.28, segs=1, uv_scale=0.024,
    )
    # Recessed ventral docking hangar perimeter frame + illuminated hangar deck & bay gantry ribs
    add_beveled_box(bm, uv, (22.0, 38.0, 4.6), Matrix.Translation((0.0, 56.0, -10.8)), MAT_GUN, 0.35, 1, 0.05)
    add_beveled_box(bm, uv, (16.5, 31.0, 1.2), Matrix.Translation((0.0, 56.0, -12.6)), MAT_TRENCH, 0.14, 1, 0.05)
    for hy in (44.0, 56.0, 68.0):
        add_beveled_box(bm, uv, (18.5, 1.4, 1.6), Matrix.Translation((0.0, hy, -12.8)), MAT_HULL, 0.12, 1, 0.08)

    # Iconic Imperial ventral main reactor dome bulge + stepped armored retaining collar & 8 ribs!
    xf_rv = Matrix.Translation((0.0, -88.0, -14.2)) @ Matrix.Rotation(math.pi, 4, "X")
    add_lathe(
        bm, uv, [(21.0, -1.2), (20.4, 2.2), (18.8, 3.0), (18.2, 3.8), (15.2, 6.8), (9.6, 8.8), (2.4, 9.6)],
        segs=32, mat_idx=MAT_HULL, xform=xf_rv, cap_bot=False, cap_top=True, u_rep=3.0, v_scale=0.06,
    )
    for rk in range(8):
        ra = math.radians(rk * 45.0)
        add_beveled_box(
            bm, uv, (3.2, 2.2, 4.4),
            xf_rv @ Matrix.Rotation(ra, 4, "Z") @ Matrix.Translation((18.6, 0.0, 2.8)),
            MAT_GUN, 0.16, 1, 0.08,
        )

    # 6. Aft Ion Engine Transom Bank (3 Main KDY Nozzles + 4 Secondary Verniers, 32-seg!)
    # Recessed dark stern engine housing bulkhead
    add_beveled_box(bm, uv, (112.0, 10.0, 24.0), Matrix.Translation((0.0, -141.0, 0.0)), MAT_GUN, 0.45, 1, 0.03)
    # Upper & lower armored stern overhang cowls
    add_beveled_box(bm, uv, (118.0, 12.0, 3.4), Matrix.Translation((0.0, -143.0, 12.2)), MAT_HULL, 0.30, 1, 0.03)
    add_beveled_box(bm, uv, (118.0, 12.0, 3.4), Matrix.Translation((0.0, -143.0, -12.2)), MAT_HULL, 0.30, 1, 0.03)

    def add_imp_engine(ex, ey, ez, radius, length, segs=32):
        xf_e = Matrix.Translation((ex, ey, ez)) @ Matrix.Rotation(math.radians(90.0), 4, "X")
        bell_prof = [
            (radius * 1.12, -2.5),
            (radius * 1.10, 0.0),
            (radius * 1.02, length * 0.65),
            (radius * 0.94, length),
            (radius * 0.84, length),
            (radius * 0.78, length * 0.55),
        ]
        add_lathe(bm, uv, bell_prof, segs=segs, mat_idx=MAT_GUN, xform=xf_e, cap_bot=False, cap_top=False, u_rep=3.0, v_scale=0.10)
        # External cooling ribs around bell
        for rib_z in (length * 0.25, length * 0.62):
            add_lathe(bm, uv, [(radius * 1.05, rib_z - 0.5), (radius * 1.14, rib_z), (radius * 1.05, rib_z + 0.5)], segs=segs, mat_idx=MAT_HULL, xform=xf_e, cap_bot=False, cap_top=False)
        # Blazing blue-cyan ion core disk + inner emitter cone
        add_lathe(bm, uv, [(radius * 0.80, length * 0.50), (radius * 0.76, length * 0.76), (radius * 0.28, length * 0.88)], segs=segs, mat_idx=MAT_ION, xform=xf_e, cap_bot=False, cap_top=True, u_rep=1.0, v_scale=0.14)

    # 3 primary large KDY ion engines
    add_imp_engine(0.0, -144.0, -0.5, 10.6, 11.2, segs=32)
    add_imp_engine(-25.5, -144.0, -0.5, 8.8, 10.4, segs=32)
    add_imp_engine(25.5, -144.0, -0.5, 8.8, 10.4, segs=32)
    # 4 flanking secondary engines
    add_imp_engine(-45.5, -142.5, -0.5, 5.8, 9.2, segs=24)
    add_imp_engine(45.5, -142.5, -0.5, 5.8, 9.2, segs=24)
    add_imp_engine(-14.2, -142.5, 8.2, 3.6, 7.6, segs=24)
    add_imp_engine(14.2, -142.5, 8.2, 3.6, 7.6, segs=24)

    hull_obj = finalize_mesh_obj("Interdictor_Hull", bm, mats, split_angle_deg=34.0)

    # --- B. Named Sub-Object: Sub_Bridge (KDY Command Tower + Twin Shield Domes) ---
    bm_br = bmesh.new()
    uv_br = bm_br.loops.layers.uv.new("UVMap")
    br_origin = Vector((0.0, -108.0, 44.0))

    # Sloped armored KDY bridge tower neck (local Z = -12.0 .. +2.0)
    nk_bot = [(-7.2, 9.5), (7.2, 9.5), (9.5, -10.5), (-9.5, -10.5)]
    nk_top = [(-4.8, 5.5), (4.8, 5.5), (6.8, -8.5), (-6.8, -8.5)]
    add_tapered_prism(bm_br, uv_br, nk_bot, nk_top, -12.0, 2.2, Matrix.Identity(4), MAT_HULL, MAT_TRENCH, bevel_w=0.28, segs=1, uv_scale=0.04)
    # Aft sloped dorsal buttress fin behind bridge neck
    add_beveled_box(bm_br, uv_br, (5.2, 8.2, 13.5), Matrix.Translation((0.0, -9.2, -5.0)) @ Matrix.Rotation(math.radians(-14.0), 4, "X"), MAT_GUN, 0.22, 1, 0.06)

    # Wide horizontal T-shaped KDY Bridge Head (38m wide x 12m deep x 8.6m tall)
    hd_bot = [(-18.5, 5.6), (18.5, 5.6), (15.5, -6.2), (-15.5, -6.2)]
    hd_top = [(-19.5, 3.8), (19.5, 3.8), (16.5, -5.6), (-16.5, -5.6)]
    add_tapered_prism(bm_br, uv_br, hd_bot, hd_top, 1.8, 9.6, Matrix.Identity(4), MAT_HULL, MAT_HULL, bevel_w=0.30, segs=1, uv_scale=0.04)
    # Recessed glowing forward Command Bridge Viewport Window Strip (+Y face)
    add_beveled_box(bm_br, uv_br, (27.5, 1.4, 3.2), Matrix.Translation((0.0, 4.9, 5.4)), MAT_TRENCH, 0.12, 1, 0.08)
    # Central forward bridge observation bay overhang visor
    add_beveled_box(bm_br, uv_br, (12.0, 3.4, 2.2), Matrix.Translation((0.0, 5.4, 7.8)), MAT_HULL, 0.18, 1, 0.06)
    # Iconic central KDY tractor/comms sensor crest mast (tall thin X-frame spire between shield domes)
    add_beveled_box(bm_br, uv_br, (1.6, 2.8, 8.8), Matrix.Translation((0.0, 0.0, 13.4)), MAT_GUN, 0.10, 1, 0.10)
    add_beveled_box(bm_br, uv_br, (8.6, 1.2, 1.4), Matrix.Translation((0.0, 0.0, 15.8)), MAT_GUN, 0.08, 1, 0.10)
    add_beveled_box(bm_br, uv_br, (5.2, 1.0, 1.1), Matrix.Translation((0.0, 0.0, 13.0)), MAT_GUN, 0.08, 1, 0.10)

    # Twin 32-Segment KDY ISD-72x Geodesic Deflector Shield Domes on Bridge Roof!
    for sx in (-13.6, 13.6):
        xf_sd = Matrix.Translation((sx, -0.4, 9.4))
        # Armored pedestal neck
        add_lathe(bm_br, uv_br, [(2.8, 0.0), (2.2, 2.6), (2.6, 3.2)], segs=24, mat_idx=MAT_GUN, xform=xf_sd, cap_bot=False, cap_top=False)
        # 32-seg spherical shield generator globe (radius 4.6m)
        sp_prof = []
        r_sd = 4.65
        for k in range(13):
            phi = -math.pi * 0.46 + (math.pi * 0.92) * (k / 12.0)
            sp_prof.append((max(0.15, r_sd * math.cos(phi)), 7.2 + r_sd * math.sin(phi)))
        add_lathe(bm_br, uv_br, sp_prof, segs=32, mat_idx=MAT_HULL, xform=xf_sd, cap_bot=True, cap_top=True, u_rep=3.0, v_scale=0.14)
        # Equatorial + meridional geodesic structural bands on shield globe
        add_lathe(bm_br, uv_br, [(r_sd * 1.05, 6.8), (r_sd * 1.08, 7.2), (r_sd * 1.05, 7.6)], segs=32, mat_idx=MAT_GUN, xform=xf_sd, cap_bot=False, cap_top=False)

    bridge_obj = finalize_mesh_obj("Sub_Bridge", bm_br, mats, split_angle_deg=36.0, location=br_origin)

    # --- C. Four Named Gravity Well Projector Domes (Sub_GravWell_1..Sub_GravWell_4) ---
    gw_objs = []
    for gw_name, gx, gy, gz, sgn_z in gw_specs:
        bm_gw = bmesh.new()
        uv_gw = bm_gw.loops.layers.uv.new("UVMap")
        rot_x = Matrix.Identity(4) if sgn_z > 0 else Matrix.Rotation(math.pi, 4, "X")

        # 32-segment armored projector hemisphere (r=16.5m) with glowing cyan-violet emitter rings!
        r_gw = 16.5
        gw_prof = []
        n_lat = 16
        for k in range(n_lat + 1):
            phi = (math.pi * 0.49) * (k / n_lat)
            r_k = max(0.2, r_gw * math.cos(phi))
            z_k = r_gw * 0.86 * math.sin(phi)
            # Carve two physical recessed channel steps for the cyan-violet emitter rings!
            if k in (4, 5, 9, 10):
                r_k *= 0.965
            gw_prof.append((r_k, z_k))
        add_lathe(
            bm_gw, uv_gw, gw_prof, segs=32, mat_idx=MAT_GRAV,
            xform=rot_x, cap_bot=True, cap_top=True, u_rep=2.0, v_scale=0.040,
        )

        # 8 curved beveled armored meridional ribs arching from collar to polar emitter ring!
        for ri in range(8):
            ang = math.tau * ri / 8.0
            rz = rot_x @ Matrix.Rotation(ang, 4, "Z")
            rib_pts = []
            for k in range(10):
                phi = 0.04 + 0.41 * math.pi * (k / 9.0)
                rib_pts.append(Vector(((r_gw + 0.42) * math.cos(phi), 0.0, (r_gw * 0.86 + 0.42) * math.sin(phi))))
            add_tube_sweep(bm_gw, uv_gw, rib_pts, [0.95] * 10, segs=8, mat_idx=MAT_HULL, xform=rz, cap_start=True, cap_end=True)

        # Stepped dark-armored polar emitter crown ring + glowing cyan-violet vortex aperture!
        add_lathe(
            bm_gw, uv_gw,
            [(5.8, 12.6), (5.5, 14.3), (4.5, 14.6), (3.8, 13.8)],
            segs=32, mat_idx=MAT_GUN, xform=rot_x, cap_bot=False, cap_top=False,
        )
        add_lathe(
            bm_gw, uv_gw,
            [(3.9, 13.6), (3.6, 14.2), (1.2, 14.5)],
            segs=32, mat_idx=MAT_GRAV, xform=rot_x, cap_bot=False, cap_top=True, u_rep=1.0, v_scale=0.14,
        )

        gw_obj = finalize_mesh_obj(gw_name, bm_gw, mats, split_angle_deg=42.0, location=(gx, gy, gz))
        gw_objs.append(gw_obj)

    all_objs = [hull_obj, bridge_obj] + gw_objs
    out_glb = os.path.join(repo_root, "assets", "env", "interdictor_aaa.glb")
    return export_glb_and_inspect(all_objs, out_glb, jpeg_quality=86)


# ===========================================================================
# 9. ASSET 5: Episode VIII First Order Mega-Class Star Dreadnought Supremacy
#    Target: 38-48k tris, Wingspan 560m, Length 174m, Nose toward -Z (Blender +Y)
# ===========================================================================

def build_supremacy_mega(repo_root, tmp_dir):
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_supremacy")
    os.makedirs(tex_dir, exist_ok=True)

    # Sleek First Order gunmetal-obsidian Aztek hull plating (2K -- readable specular contrast in orbit!)
    h_alb, h_nrm, h_orm = gen_imperial_armor_set(
        tex_dir, "fo_steel", size=2048,
        base_rgb=(0.33, 0.36, 0.41), grime_rgb=(0.14, 0.16, 0.19),
        metallic_base=0.52, rough_base=0.40, seed=201701,
        row_range=(48, 118), col_range=(56, 144), grime_amt=0.18, quality=85,
    )
    # Full 2K First Order megacity trench & glowing white/cyan window grids (2K Emissive + city_grid!)
    c_alb, c_nrm, c_orm, c_emi = gen_trench_city_window_set(
        tex_dir, "fo_city2k", size=2048,
        base_rgb=(0.15, 0.18, 0.22),
        win_col_a=(0.92, 0.97, 1.00), win_col_b=(0.38, 0.84, 1.00), win_col_c=(0.74, 0.92, 1.00),
        density=0.84, city_grid=True, seed=201702, quality=85,
    )
    # First Order crimson-accented bridge spire trim (512)
    r_alb, _, _, r_emi = gen_emissive_pattern_set(tex_dir, "fo_crimson", "fo_crimson", size=512, quality=88)
    # Sweeping pale blue-white aft engine bank (512)
    e_alb, _, _, e_emi = gen_emissive_pattern_set(tex_dir, "fo_engine", "fo_engine_bank", size=512, quality=88)

    MAT_STEEL, MAT_CITY, MAT_CRIMSON, MAT_ENG = 0, 1, 2, 3
    mats = [
        make_pbr_mat("Mat_FO_DarkSteel", h_alb, h_nrm, h_orm, nrm_strength=1.24),
        make_pbr_mat("Mat_FO_Cityscape2K", c_alb, c_nrm, c_orm, emi_path=c_emi, nrm_strength=1.22, emi_str=5.2),
        make_pbr_mat("Mat_FO_CrimsonSpire", r_alb, emi_path=r_emi, metallic=0.58, roughness=0.26, emi_str=6.2),
        make_pbr_mat("Mat_FO_EngineBank", e_alb, emi_path=e_emi, metallic=0.10, roughness=0.20, emi_str=5.6),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # Swept flying-wing geometry helper:
    # Leading edge sweeps linearly back from apex (0, +86) to wingtip (+/-280, -34) -> slope dy/dx = -120/280 = -0.4286
    # Trailing edge sweeps from central aft notch (0, -32) to wingtip trailing (+/-280, -88) -> slope -0.20
    def le_y(ax):
        return 86.0 - 0.4286 * ax

    def te_y(ax):
        return -32.0 - 0.20 * ax

    # 1. Colossal Swept Flying-Wing Primary Hull (built as symmetric swept port & starboard faceted wing slabs
    #    with deep notched leading-edge brim trench so city windows blaze right along the swept edges!)
    x_stations = [0.0, 26.0, 62.0, 112.0, 168.0, 224.0, 264.0, 280.0]
    for sx in (-1.0, 1.0):
        wing_rings = []
        for ax in x_stations:
            t = ax / 280.0
            y_f = le_y(ax)
            y_b = te_y(ax)
            y_m = 0.52 * y_f + 0.48 * y_b
            # Taper thickness gracefully from massive central hull (Z = -15..+14) to razor wingtips (-3.2..+3.2)
            zt_c = 13.5 * (1.0 - 0.72 * (t ** 0.90))
            zt_e = 6.2 * (1.0 - 0.58 * t)
            zb_e = -5.8 * (1.0 - 0.56 * t)
            zb_c = -14.8 * (1.0 - 0.72 * (t ** 0.90))
            # Recessed leading-edge & trailing-edge luminous cityscape trench notches
            in_le = 3.2 * (1.0 - 0.4 * t)
            in_te = 4.2 * (1.0 - 0.3 * t)
            # 10-point cross section at station X = sx * ax
            pts = [
                Vector((sx * ax, y_f, zt_e * 0.65)),             # 0: leading edge upper lip
                Vector((sx * ax, y_f - in_le, zt_e * 0.30)),     # 1: leading trench upper inner
                Vector((sx * ax, y_f - in_le, zb_e * 0.30)),     # 2: leading trench lower inner
                Vector((sx * ax, y_f, zb_e * 0.65)),             # 3: leading edge lower lip
                Vector((sx * ax, y_m, zb_c)),                    # 4: ventral mid-chord ridge
                Vector((sx * ax, y_b, zb_e)),                    # 5: trailing lower lip
                Vector((sx * ax, y_b + in_te, zb_e * 0.55)),     # 6: aft engine trench lower
                Vector((sx * ax, y_b + in_te, zt_e * 0.55)),     # 7: aft engine trench upper
                Vector((sx * ax, y_b, zt_e)),                    # 8: trailing upper lip
                Vector((sx * ax, y_m, zt_c)),                    # 9: dorsal mid-chord ridge
            ]
            wing_rings.append([bm.verts.new(p) for p in pts])

        m = len(wing_rings[0])
        for si in range(len(wing_rings) - 1):
            r0, r1 = wing_rings[si], wing_rings[si + 1]
            for k in range(m):
                k1 = (k + 1) % m
                quad = (r0[k], r0[k1], r1[k1], r1[k]) if sx > 0 else (r0[k1], r0[k], r1[k], r1[k1])
                f = bm.faces.new(quad)
                if k in (0, 1, 2, 6):
                    f.material_index = MAT_CITY
                else:
                    f.material_index = MAT_STEEL
                f.smooth = True
                for lp in f.loops:
                    p = lp.vert.co
                    if k in (0, 1, 2, 6):
                        lp[uv].uv = (p.x * 0.015, p.z * 0.055)
                    else:
                        lp[uv].uv = (p.x * 0.0085, p.y * 0.0085)

        # Cap outer wingtip cleanly with recessed cityscape trench panel
        r_tip = wing_rings[-1]
        c_tip = bm.verts.new(Vector((sx * 281.5, 0.5 * (le_y(280.0) + te_y(280.0)), 0.0)))
        for k in range(m):
            k1 = (k + 1) % m
            tri = (c_tip, r_tip[k], r_tip[k1]) if sx > 0 else (c_tip, r_tip[k1], r_tip[k])
            f = bm.faces.new(tri)
            f.material_index = MAT_CITY
            f.smooth = True
            for lp in f.loops:
                lp[uv].uv = (lp.vert.co.y * 0.025, lp.vert.co.z * 0.05)

    # 2. Layered Terraced Dark-Steel Wing Armor Slabs & Sweeping Megacity Trenches!
    # Build sweeping stepped dorsal & ventral armor slabs leaving glowing recessed megacity canyons between them!
    sweep_deg = math.degrees(math.atan2(-120.0, 280.0))  # -23.2 deg leading edge sweep
    for sx in (-1.0, 1.0):
        rot_sw = Matrix.Rotation(math.radians(sx * sweep_deg), 4, "Z")

        # Swept Dorsal & Ventral Armor Deck Tiers + Illuminated Megacity Canyons (~43k tris total!)
        for seg_i in range(7):
            ax0 = 28.0 + seg_i * 35.0
            t = ax0 / 280.0
            ym_le = le_y(ax0) - 20.0 * (1.0 - 0.34 * t)
            zt = 10.6 * (1.0 - 0.66 * t)
            zb = -10.8 * (1.0 - 0.66 * t)
            bw = 32.5
            bd = 28.0 * (1.0 - 0.36 * t)
            bh = 4.6 * (1.0 - 0.52 * t)
            # Forward beveled armored chevron slab
            add_beveled_box(
                bm, uv, (bw, bd * 0.86, bh),
                Matrix.Translation((sx * ax0, ym_le, zt + bh * 0.35)) @ rot_sw,
                MAT_STEEL, 0.45, 1, 0.015,
            )
            # Wide recessed illuminated 2K megacity trench floor gleaming with white/cyan urban grids!
            ym_city = ym_le - bd * 0.80
            add_beveled_box(
                bm, uv, (bw * 0.98, bd * 0.78, bh * 0.68),
                Matrix.Translation((sx * ax0, ym_city, zt + bh * 0.20)) @ rot_sw,
                MAT_CITY, 0.24, 1, 0.018,
            )
            # Aft raised dark-steel superstructure terrace + secondary illuminated sub-trench
            ym_aft = ym_city - bd * 0.80
            add_beveled_box(
                bm, uv, (bw * 0.95, bd * 0.64, bh * 0.96),
                Matrix.Translation((sx * ax0, ym_aft, zt + bh * 0.32)) @ rot_sw,
                MAT_STEEL, 0.40, 1, 0.015,
            )
            # Cross-trench armored skybridge viaduct spanning the glowing megacity canyon
            add_beveled_box(
                bm, uv, (5.2, bd * 0.84, bh * 0.38),
                Matrix.Translation((sx * ax0, ym_city, zt + bh * 0.68)) @ rot_sw,
                MAT_STEEL, 0.20, 1, 0.025,
            )
            # Ventral stepped engineering armor plates & illuminated service bays (adds rich ventral relief!)
            add_beveled_box(
                bm, uv, (bw * 0.92, bd * 0.90, bh * 0.72),
                Matrix.Translation((sx * ax0, ym_city, zb - bh * 0.20)) @ rot_sw,
                MAT_STEEL, 0.36, 1, 0.016,
            )
            add_beveled_box(
                bm, uv, (bw * 0.65, bd * 0.38, bh * 0.45),
                Matrix.Translation((sx * ax0, ym_aft, zb - bh * 0.34)) @ rot_sw,
                MAT_CITY, 0.18, 1, 0.022,
            )

        # Dense Terraced First Order Megacity Skyscraper Clusters & Glowing City Towers (142 per wing -> ~42k tris!)
        rng = np.random.default_rng(2017 if sx > 0 else 2018)
        for ci in range(142):
            u = (ci + 0.5) / 142.0
            ax = 24.0 + u * 244.0
            t = ax / 280.0
            yf = le_y(ax)
            yb = te_y(ax)
            band = ci % 4
            if band == 0:
                py = yf - (11.0 + float(rng.uniform(3.0, 20.0))) * (1.0 - 0.30 * t)
            elif band == 1:
                py = 0.58 * yf + 0.42 * yb + float(rng.uniform(-9.0, 9.0)) * (1.0 - 0.34 * t)
            elif band == 2:
                py = 0.34 * yf + 0.66 * yb + float(rng.uniform(-8.0, 8.0)) * (1.0 - 0.34 * t)
            else:
                py = yb + (9.5 + float(rng.uniform(3.0, 16.0))) * (1.0 - 0.34 * t)
            zt = 11.4 * (1.0 - 0.65 * (t ** 0.92))
            tw = float(rng.uniform(5.2, 13.8)) * (1.0 - 0.36 * t)
            td = float(rng.uniform(4.8, 12.2)) * (1.0 - 0.34 * t)
            th = float(rng.uniform(3.2, 10.2)) * (1.0 - 0.50 * t)
            # Glowing 2K megacity skyscraper body (full glowing sides + roof grids!)
            add_beveled_box(
                bm, uv, (tw, td, th),
                Matrix.Translation((sx * ax, py, zt + th * 0.48)) @ rot_sw,
                MAT_CITY, 0.20, 1, 0.022,
            )
            # Stepped narrower upper steel armor crown leaving glowing city ledges exposed!
            if ci % 2 == 0:
                add_beveled_box(
                    bm, uv, (tw * 0.58, td * 0.58, th * 0.38),
                    Matrix.Translation((sx * ax, py, zt + th * 1.04)) @ rot_sw,
                    MAT_STEEL, 0.16, 1, 0.028,
                )

        # Sweeping Luminous Dorsal Megacity Trench Avenue Channels (crisp glowing ice-cyan light veins across wings!)
        for ch_off in (0.34, 0.64):
            for seg_i in range(6):
                ax = 42.0 + seg_i * 39.0
                t = ax / 280.0
                py = le_y(ax) * (1.0 - ch_off) + te_y(ax) * ch_off
                zt = 11.2 * (1.0 - 0.65 * (t ** 0.92)) + 2.4 * (1.0 - 0.50 * t)
                add_beveled_box(
                    bm, uv, (35.5, 2.2 * (1.0 - 0.32 * t), 1.4),
                    Matrix.Translation((sx * ax, py, zt)) @ rot_sw,
                    MAT_ENG, 0.10, 1, 0.04,
                )

        # Heavy Wing-Edge First Order Quad Turbolaser Batteries (12 per wing) + Armored Sensor Domes (3 per wing)
        for ti in range(12):
            ax = 38.0 + ti * 19.5
            t = ax / 280.0
            py = le_y(ax) - 9.5 * (1.0 - 0.3 * t)
            zt = 10.6 * (1.0 - 0.65 * t) + 3.2 * (1.0 - 0.5 * t)
            add_turbolaser_barbette(
                bm, uv, Matrix.Translation((sx * ax, py, zt)) @ rot_sw,
                scale=2.2 * (1.0 - 0.34 * t), mat_hull=MAT_STEEL, mat_gun=MAT_CITY, twin=False,
            )
        for di in range(3):
            ax = 72.0 + di * 62.0
            t = ax / 280.0
            py = 0.45 * le_y(ax) + 0.55 * te_y(ax)
            zt = 12.2 * (1.0 - 0.64 * t)
            r_d = 6.2 * (1.0 - 0.32 * t)
            add_lathe(
                bm, uv, [(r_d, 0.0), (r_d * 0.92, 2.4), (r_d * 0.62, 4.2), (r_d * 0.18, 4.8)],
                segs=24, mat_idx=MAT_STEEL, xform=Matrix.Translation((sx * ax, py, zt)),
                cap_bot=False, cap_top=True,
            )

    # 3. Central Armored Dorsal Spine & Crimson-Accented Bridge Spire (Snoke's Throne Tower!)
    # Tier 1 wide swept central command citadel (X = -46..+46, Y = -36..+68)
    sp1_bot = [(-14.0, 74.0), (14.0, 74.0), (48.0, 16.0), (44.0, -34.0), (-44.0, -34.0), (-48.0, 16.0)]
    sp1_top = [(-11.0, 68.0), (11.0, 68.0), (41.0, 14.0), (38.0, -32.0), (-38.0, -32.0), (-41.0, 14.0)]
    add_tapered_prism(bm, uv, sp1_bot, sp1_top, 11.5, 19.8, Matrix.Identity(4), MAT_STEEL, MAT_CITY, bevel_w=0.55, segs=1, uv_scale=0.018)

    # Tier 2 stepped central obsidian spine ridge (Z = 19.6..26.5)
    sp2_bot = [(-8.5, 58.0), (8.5, 58.0), (28.0, 8.0), (24.0, -30.0), (-24.0, -30.0), (-28.0, 8.0)]
    sp2_top = [(-6.5, 52.0), (6.5, 52.0), (22.0, 6.0), (19.0, -28.0), (-19.0, -28.0), (-22.0, 6.0)]
    add_tapered_prism(bm, uv, sp2_bot, sp2_top, 19.4, 26.2, Matrix.Identity(4), MAT_STEEL, MAT_CITY, bevel_w=0.45, segs=1, uv_scale=0.022)

    # Tier 3 Angular Swept First Order Command Bridge Spire & Snoke's Throne Chamber (Z = 26.0..39.5!)
    br_bot = [(-5.8, 30.0), (5.8, 30.0), (14.5, -2.0), (11.5, -24.0), (-11.5, -24.0), (-14.5, -2.0)]
    br_top = [(-4.2, 22.0), (4.2, 22.0), (10.5, -4.0), (8.2, -22.0), (-8.2, -22.0), (-10.5, -4.0)]
    add_tapered_prism(bm, uv, br_bot, br_top, 26.0, 34.5, Matrix.Identity(4), MAT_STEEL, MAT_CITY, bevel_w=0.38, segs=1, uv_scale=0.028)

    # Sloped upper armored command bridge brow & dorsal spire crest
    add_beveled_box(bm, uv, (18.5, 16.0, 4.2), Matrix.Translation((0.0, -6.0, 36.2)), MAT_STEEL, 0.35, 1, 0.03)
    # Recessed glowing panoramic white-cyan command viewport slit
    add_beveled_box(bm, uv, (14.5, 1.8, 2.0), Matrix.Translation((0.0, 2.2, 35.8)), MAT_CITY, 0.10, 1, 0.06)
    # Iconic First Order Crimson-Red Throne & Bridge Spire Accent Strips!
    for sx in (-1.0, 1.0):
        # Sweeping crimson flank accent ribbons along Tier 2 & Bridge Spire cheeks
        add_beveled_box(
            bm, uv, (1.1, 36.0, 1.65),
            Matrix.Translation((sx * 16.5, 14.0, 26.4)) @ Matrix.Rotation(math.radians(sx * -21.0), 4, "Z"),
            MAT_CRIMSON, 0.08, 1, 0.08,
        )
        add_beveled_box(
            bm, uv, (0.95, 18.0, 1.45),
            Matrix.Translation((sx * 9.8, -6.0, 35.6)) @ Matrix.Rotation(math.radians(sx * -12.0), 4, "Z"),
            MAT_CRIMSON, 0.08, 1, 0.08,
        )
    # Glowing crimson throne chamber dorsal slit crown atop bridge spire
    add_beveled_box(bm, uv, (11.5, 1.4, 1.25), Matrix.Translation((0.0, -14.2, 38.4)), MAT_CRIMSON, 0.06, 1, 0.12)
    add_beveled_box(bm, uv, (6.4, 8.8, 2.8), Matrix.Translation((0.0, -10.5, 39.2)), MAT_STEEL, 0.20, 1, 0.04)
    # Twin First Order dorsal sensor/comms fin blades atop bridge spire
    for sx in (-4.8, 4.8):
        add_beveled_box(bm, uv, (0.85, 6.5, 6.2), Matrix.Translation((sx, -11.5, 41.2)) @ Matrix.Rotation(math.radians(-16.0), 4, "X"), MAT_STEEL, 0.10, 1, 0.06)

    # 4. Cavernous Illuminated Forward/Ventral Star Destroyer Internal Drydock Bays!
    # 2 massive flanking internal Star Destroyer drydocks + 1 central ventral dreadnought bay
    drydock_specs = [
        (-102.0, le_y(102.0) - 24.0, -9.8, 52.0, 48.0, 9.6, -sweep_deg),
        ( 102.0, le_y(102.0) - 24.0, -9.8, 52.0, 48.0, 9.6,  sweep_deg),
        (   0.0, 20.0,               -14.8, 48.0, 56.0, 10.4, 0.0),
    ]
    for dx, dy, dz, dw, dd, dh, rot_d in drydock_specs:
        xf_d = Matrix.Translation((dx, dy, dz)) @ Matrix.Rotation(math.radians(rot_d), 4, "Z")
        wt = 4.4
        add_beveled_box(bm, uv, (wt, dd, dh), xf_d @ Matrix.Translation((-dw * 0.5, 0, 0)), MAT_STEEL, 0.30, 1, 0.025)
        add_beveled_box(bm, uv, (wt, dd, dh), xf_d @ Matrix.Translation(( dw * 0.5, 0, 0)), MAT_STEEL, 0.30, 1, 0.025)
        add_beveled_box(bm, uv, (dw, wt, dh), xf_d @ Matrix.Translation((0, -dd * 0.5, 0)), MAT_STEEL, 0.30, 1, 0.025)
        # Brightly illuminated recessed drydock ceiling & gantry light bays (readable from ventral approach!)
        add_beveled_box(bm, uv, (dw - wt * 1.4, dd - wt * 1.2, 1.4), xf_d @ Matrix.Translation((0, 1.0, dh * 0.25)), MAT_CITY, 0.14, 1, 0.024)
        add_beveled_box(bm, uv, (dw * 0.42, dd - wt * 1.8, 0.8), xf_d @ Matrix.Translation((0, 1.0, -dh * 0.02)), MAT_ENG, 0.08, 1, 0.03)
        add_beveled_box(bm, uv, (1.2, dd - wt * 1.4, dh * 0.72), xf_d @ Matrix.Translation((-dw * 0.5 + wt * 0.65, 0.8, 0)), MAT_CITY, 0.10, 1, 0.030)
        add_beveled_box(bm, uv, (1.2, dd - wt * 1.4, dh * 0.72), xf_d @ Matrix.Translation(( dw * 0.5 - wt * 0.65, 0.8, 0)), MAT_CITY, 0.10, 1, 0.030)
        for gi in range(5):
            gy = -dd * 0.36 + gi * (dd * 0.18)
            add_beveled_box(bm, uv, (dw - wt * 1.5, 1.8, 1.6), xf_d @ Matrix.Translation((0, gy, -dh * 0.28)), MAT_STEEL, 0.12, 1, 0.04)
        for sx_m in (-dw * 0.44, dw * 0.44):
            add_beveled_box(bm, uv, (1.6, 3.8, 1.4), xf_d @ Matrix.Translation((sx_m, dd * 0.46, -dh * 0.38)), MAT_CRIMSON, 0.08, 1, 0.12)

    # 5. Massive Sweeping Blue-White Aft Engine Bank (Continuous Trailing Wing Galleries + Central Ion Drives!)
    te_sweep_deg = math.degrees(math.atan2(-56.0, 280.0))  # -11.3 deg trailing edge sweep
    for sx in (-1.0, 1.0):
        rot_te = Matrix.Rotation(math.radians(sx * te_sweep_deg), 4, "Z")
        for ei in range(6):
            ax = 42.0 + ei * 38.0
            t = ax / 280.0
            ye = te_y(ax) + 0.6
            ew = 33.5 * (1.0 - 0.12 * t)
            eh = 8.8 * (1.0 - 0.48 * t)
            ed = 6.8 * (1.0 - 0.30 * t)
            xf_eb = Matrix.Translation((sx * ax, ye, 0.0)) @ rot_te
            add_beveled_box(bm, uv, (ew + 2.4, ed, 1.5), xf_eb @ Matrix.Translation((0, -0.8,  eh * 0.52)), MAT_STEEL, 0.18, 1, 0.03)
            add_beveled_box(bm, uv, (ew + 2.4, ed, 1.5), xf_eb @ Matrix.Translation((0, -0.8, -eh * 0.52)), MAT_STEEL, 0.18, 1, 0.03)
            for bx in (-ew * 0.48, -ew * 0.16, ew * 0.16, ew * 0.48):
                add_beveled_box(bm, uv, (1.4, ed * 0.95, eh), xf_eb @ Matrix.Translation((bx, -0.8, 0)), MAT_STEEL, 0.12, 1, 0.04)
            # Prominent blazing blue-white recessed thruster gallery extending clearly past trailing notch!
            add_beveled_box(bm, uv, (ew * 0.94, 2.2, eh * 0.82), xf_eb @ Matrix.Translation((0, -2.4, 0)), MAT_ENG, 0.14, 1, 0.06)

    # 6 Colossal Central Rear Ion Drive Nozzles (28-seg beveled cowls nestled in central aft notch!)
    central_engs = [
        (0.0, -33.5, 0.5, 8.6),
        (-18.5, -36.5, 0.5, 7.6),
        ( 18.5, -36.5, 0.5, 7.6),
        (-9.5, -34.5, -8.5, 4.4),
        ( 9.5, -34.5, -8.5, 4.4),
        (0.0, -33.5, 9.2, 4.2),
    ]
    for ex, ey, ez, er in central_engs:
        xf_ce = Matrix.Translation((ex, ey, ez)) @ Matrix.Rotation(math.radians(90.0), 4, "X")
        add_lathe(
            bm, uv,
            [(er * 1.15, -2.5), (er * 1.08, 2.0), (er * 0.96, 7.2), (er * 0.84, 7.2), (er * 0.78, 3.8)],
            segs=28, mat_idx=MAT_STEEL, xform=xf_ce, cap_bot=False, cap_top=False, u_rep=3.0, v_scale=0.10,
        )
        add_lathe(
            bm, uv, [(er * 0.78, 3.6), (er * 0.74, 5.8), (er * 0.28, 6.6)],
            segs=28, mat_idx=MAT_ENG, xform=xf_ce, cap_bot=False, cap_top=True, u_rep=1.0, v_scale=0.15,
        )

    obj = finalize_mesh_obj("Supremacy_Mega_Hull", bm, mats, split_angle_deg=34.0)
    out_glb = os.path.join(repo_root, "assets", "env", "supremacy_mega_aaa.glb")
    return export_glb_and_inspect(obj, out_glb, jpeg_quality=80)


# ===========================================================================
# 10. ASSET 6: New Jedi Order Yuuzhan Vong Koros-Strohna Worldship
#     Target: 32-40k tris, Length 320m, Organic Yorik-Coral Bio-Monolith, Nose -Z
# ===========================================================================

def build_vong_worldship(repo_root, tmp_dir):
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_vong")
    os.makedirs(tex_dir, exist_ok=True)

    c_alb, c_nrm, c_orm = gen_vong_coral_set(tex_dir, "vong_coral", size=2048, is_chitin=False, seed=2501, quality=85)
    b_alb, b_nrm, b_orm = gen_vong_coral_set(tex_dir, "vong_chitin", size=1024, is_chitin=True, seed=2502, quality=86)
    m_alb, m_nrm, _, m_emi = gen_emissive_pattern_set(tex_dir, "vong_magma", "vong_magma", size=1024, quality=86)
    d_alb, d_nrm, d_orm, d_emi = gen_emissive_pattern_set(tex_dir, "vong_dovin", "vong_dovin", size=1024, quality=86)

    MAT_CORAL, MAT_CHITIN, MAT_MAGMA, MAT_DOVIN = 0, 1, 2, 3
    mats = [
        make_pbr_mat("Mat_Vong_YorikCoral", c_alb, c_nrm, c_orm, nrm_strength=1.35),
        make_pbr_mat("Mat_Vong_BoneChitin", b_alb, b_nrm, b_orm, nrm_strength=1.28),
        make_pbr_mat("Mat_Vong_MoltenVent", m_alb, m_nrm, emi_path=m_emi, metallic=0.10, roughness=0.42, nrm_strength=1.20, emi_str=6.2),
        make_pbr_mat("Mat_Vong_DovinBasal", d_alb, d_nrm, d_orm, emi_path=d_emi, nrm_strength=1.25, emi_str=5.8),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # 1. Sculpted Organic Ribbed Yorik-Coral Bio-Monolith Core Shell (40 radial x 34 longitudinal segs!)
    # Runs from stern Y = -114m to volcanic prow cavern rim Y = +92m (tendrils sweep forward to +162m!)
    def core_monolith_fn(tv, theta):
        y = -114.0 + tv * 206.0
        s_env = math.sin(max(0.0, min(1.0, tv)) * math.pi)
        # Muscular nautiloid / crustacean carapace profile: broad muscular chest around tv=0.58
        chest = 0.78 + 0.34 * math.sin((tv ** 0.85) * math.pi)
        rx = 82.0 * (s_env ** 0.62) * chest
        rz_d = 56.0 * (s_env ** 0.66) * chest
        rz_v = 44.0 * (s_env ** 0.68) * chest

        c = math.cos(theta)
        s = math.sin(theta)
        rz = rz_d if s >= 0.0 else rz_v

        # Organic fluted Yorik-coral longitudinal carapace lobes & thoracic segment ripples!
        rib_lobe = 1.0 + 0.095 * math.cos(theta * 8.0 + 0.45 * math.sin(tv * math.pi * 2.0)) * (s_env ** 0.5)
        thorax = 1.0 + 0.065 * math.sin(tv * math.pi * 9.0) * (0.65 + 0.35 * abs(s))

        # Deep carved lateral molten plasma-vent gill fissures along mid-flanks (|sin(theta)| ~ 0.12..0.28)
        # and dorsal glowing spine fissure (|cos(theta)| < 0.14, sin(theta) > 0)
        fissure_in = 0.0
        if 0.16 < tv < 0.86:
            ft = math.sin((tv - 0.16) / 0.70 * math.pi)
            if abs(s) < 0.22:
                fissure_in += (1.0 - abs(s) / 0.22) * 11.5 * ft
            if s > 0.88 and abs(c) < 0.26:
                fissure_in += (1.0 - abs(c) / 0.26) * 8.5 * ft

        # Slight gaping volcanic maw recess at bow pole (tv > 0.90)
        if tv > 0.90:
            mt = (tv - 0.90) / 0.10
            y -= mt * 12.0 * (1.0 - s_env)

        x = max(0.0, rx * rib_lobe * thorax - fissure_in) * c
        z = max(0.0, rz * rib_lobe * thorax - fissure_in * 0.6) * s
        # Subtle organic arch along spine
        z += 6.0 * math.sin(tv * math.pi)
        return (x, y, z)

    def core_monolith_mat(tv, theta):
        s = math.sin(theta)
        c = math.cos(theta)
        if tv > 0.91 or tv < 0.09:
            return MAT_MAGMA
        if 0.18 < tv < 0.84:
            if abs(s) < 0.12:
                return MAT_MAGMA
            if s > 0.92 and abs(c) < 0.15:
                return MAT_MAGMA
        if s > 0.55 and abs(math.cos(theta * 8.0)) > 0.72:
            return MAT_CHITIN
        return MAT_CORAL

    add_sculpted_shell(
        bm, uv, core_monolith_fn, u_segs=48, v_segs=38, mat_idx=MAT_CORAL,
        u_rep=4.0, v_rep=4.0, cap_start=True, cap_end=True, mat_fn=core_monolith_mat,
    )

    # 2. Razor-Swept Calcified Bone-Chitin Dorsal Crest Fin Blades & Fluted Carapace Ridges!
    # Built as sharp bladed organic ridges (aspect_nb=(0.34, 1.52)) parted cleanly around BOTH Dovin Basal sockets!
    for sx in (-1.0, 1.0):
        # Sweeping jagged dorsal crest fin-blade framing the glowing volcanic dorsal spine fissure
        crest_pts = []
        crest_rads = []
        for k in range(20):
            t = k / 19.0
            y = 74.0 - t * 186.0
            arch = math.sin(t * math.pi)
            x = sx * (13.0 + 11.0 * arch + 3.5 * math.sin(t * math.pi * 2.5))
            z = 24.0 + 44.0 * (arch ** 0.74) + 5.0 * math.cos(t * math.pi * 2.0)
            crest_pts.append(Vector((x, y, z)))
            crest_rads.append(1.8 + 5.6 * (arch ** 0.70))
        add_tube_sweep(
            bm, uv, crest_pts, crest_rads, segs=20, mat_idx=MAT_CHITIN,
            cap_start=True, cap_end=True, v_scale=0.04, rib_amp=0.18, rib_freq=11.0,
            aspect_nb=(0.38, 1.55),
        )

        # 4 Swept Fluted Carapace Exoskeleton Fin-Blades positioned aft & below Dovin Basal (NEVER occluding it!)
        for ri, y_base in enumerate((48.0, -16.0, -48.0, -80.0)):
            rib_pts = []
            rib_rads = []
            for k in range(16):
                u = k / 15.0
                # For forward blade (y_base=48), keep arc below the dorsal Dovin Basal socket; aft blades sweep high!
                ang_hi = 28.0 if ri == 0 else 84.0
                ang = math.radians(-62.0 + u * (ang_hi + 62.0))
                span_x = (82.0 - abs(y_base) * 0.25) * (1.03 + 0.08 * math.sin(u * math.pi))
                span_z = (55.0 - abs(y_base) * 0.15) * (1.03 + 0.07 * math.sin(u * math.pi))
                px = sx * span_x * math.cos(ang)
                pz = 6.0 + span_z * math.sin(ang)
                py = y_base - 28.0 * (u ** 1.30)
                rib_pts.append(Vector((px, py, pz)))
                rib_rads.append(1.4 + 4.0 * math.sin(u * math.pi))
            add_tube_sweep(
                bm, uv, rib_pts, rib_rads, segs=16, mat_idx=MAT_CHITIN if ri % 2 == 0 else MAT_CORAL,
                cap_start=True, cap_end=True, v_scale=0.05, rib_amp=0.16, rib_freq=8.0,
                aspect_nb=(0.34, 1.48),
            )

    # 3. Twelve Graceful Spiraling Tentacular Prow Tendrils (Flaring around Blazing Maw -> Sharp Barbed Tips!)
    for ti in range(12):
        base_ang = math.tau * ti / 12.0 + math.radians(15.0)
        is_long = (ti % 2 == 0)
        reach = 88.0 if is_long else 64.0
        twist_dir = 1.0 if (ti % 2 == 0) else -1.0
        t_pts = []
        t_rads = []
        n_seg = 20
        for k in range(n_seg):
            u = k / float(n_seg - 1)
            # Wide flared collar around glowing prow maw (r ~ 28..44m) so magma cavern stays exposed, then spiral forward!
            ang = base_ang + twist_dir * (0.58 * u + 0.22 * math.sin(u * math.pi * 1.4))
            r_flare = (28.0 + 26.0 * math.sin(u * math.pi * 0.78)) * (1.0 - 0.50 * (u ** 1.7))
            px = r_flare * 1.18 * math.cos(ang)
            pz = 4.0 + r_flare * 0.85 * math.sin(ang)
            py = 74.0 + reach * (u ** 0.90)
            t_pts.append(Vector((px, py, pz)))
            # Sleeker muscular coral base tapering razor-sharp to calcified fang tip!
            t_rads.append((6.2 if is_long else 4.8) * ((1.0 - 0.92 * (u ** 0.84))))
        add_tube_sweep(
            bm, uv, t_pts, t_rads, segs=24,
            mat_idx=MAT_CHITIN if is_long else MAT_CORAL,
            cap_start=True, cap_end=True, v_scale=0.045, rib_amp=0.14, rib_freq=10.0,
            aspect_nb=(0.76, 1.18),
        )

    # Six Sweeping Aft Yorik-Coral Stabilizer Tail Spurs (Sweeping back to Y = -160m!)
    for ti in range(6):
        ang = math.tau * ti / 6.0 + math.radians(30.0)
        a_pts = []
        a_rads = []
        for k in range(16):
            u = k / 15.0
            a_cur = ang + 0.30 * math.sin(u * math.pi)
            rad = (30.0 + 20.0 * math.sin(u * math.pi * 0.7)) * (1.0 - 0.48 * u)
            a_pts.append(Vector((rad * 1.15 * math.cos(a_cur), -96.0 - 64.0 * u, 2.0 + rad * 0.82 * math.sin(a_cur))))
            a_rads.append(6.4 * (1.0 - 0.90 * (u ** 0.88)))
        add_tube_sweep(
            bm, uv, a_pts, a_rads, segs=20, mat_idx=MAT_CORAL,
            cap_start=True, cap_end=True, v_scale=0.05, rib_amp=0.14, rib_freq=7.0,
            aspect_nb=(0.72, 1.24),
        )

    # 4. Deep Glowing Molten-Orange Plasma-Vent Caverns (Prow Maw, Lateral Yaret-Kor Vents, Aft Thrusters!)
    # Sculpted volcanic prow maw crater ring & molten core
    xf_maw = Matrix.Translation((0.0, 82.0, 4.0)) @ Matrix.Rotation(math.radians(-90.0), 4, "X")
    add_lathe(
        bm, uv,
        [(26.0, -8.0), (24.5, 2.0), (21.5, 8.5), (17.5, 10.0), (14.5, 4.5), (12.0, -4.0)],
        segs=32, mat_idx=MAT_CORAL, xform=xf_maw, cap_bot=False, cap_top=False, u_rep=4.0, v_scale=0.06,
    )
    add_lathe(
        bm, uv, [(14.2, -3.5), (13.8, 2.5), (9.5, 5.2), (1.8, 6.2)],
        segs=32, mat_idx=MAT_MAGMA, xform=xf_maw, cap_bot=False, cap_top=True, u_rep=2.0, v_scale=0.08,
    )

    # 6 Lateral Sculpted Volcanic Plasma-Vent Crater Caverns along the flanks!
    for sx in (-1.0, 1.0):
        for vy, vr in ((32.0, 11.5), (-14.0, 13.2), (-58.0, 10.4)):
            ax_surf = (74.0 - abs(vy) * 0.24)
            xf_vc = (
                Matrix.Translation((sx * ax_surf, vy, 3.0))
                @ Matrix.Rotation(math.radians(sx * 90.0), 4, "Y")
            )
            # Gnarled organic volcanic crater lip
            add_lathe(
                bm, uv,
                [(vr * 1.25, -4.0), (vr * 1.15, 2.5), (vr * 0.94, 5.8), (vr * 0.72, 2.8)],
                segs=24, mat_idx=MAT_CORAL, xform=xf_vc, cap_bot=False, cap_top=False,
            )
            # Deep blazing molten-orange magma cavern floor
            add_lathe(
                bm, uv, [(vr * 0.76, 2.2), (vr * 0.68, 4.2), (vr * 0.22, 4.9)],
                segs=24, mat_idx=MAT_MAGMA, xform=xf_vc, cap_bot=False, cap_top=True,
            )

    # Aft Tri-Lobed Glowing Bio-Plasma Propulsion Vents
    for vx, vz, vr in ((0.0, 6.0, 16.5), (-18.0, -10.0, 12.0), (18.0, -10.0, 12.0)):
        xf_ae = Matrix.Translation((vx, -108.0, vz)) @ Matrix.Rotation(math.radians(90.0), 4, "X")
        add_lathe(
            bm, uv, [(vr * 1.22, -4.0), (vr * 1.08, 6.0), (vr * 0.90, 11.5), (vr * 0.76, 6.5)],
            segs=28, mat_idx=MAT_CORAL, xform=xf_ae, cap_bot=False, cap_top=False,
        )
        add_lathe(
            bm, uv, [(vr * 0.78, 5.5), (vr * 0.72, 8.8), (vr * 0.24, 10.2)],
            segs=28, mat_idx=MAT_MAGMA, xform=xf_ae, cap_bot=False, cap_top=True,
        )

    # 5. Twin Recessed Pulsing Obsidian-Violet Dovin Basal Singularity Cavities (UNOBSTRUCTED & BOLD!)
    dovin_sites = [
        (-52.0, 20.0,  38.0, 21.0, (math.radians(-20.0), math.radians(-38.0), 0.0)),
        ( 52.0, 20.0,  38.0, 21.0, (math.radians(-20.0), math.radians( 38.0), 0.0)),
        (-46.0,  6.0, -34.0, 14.5, (math.radians(156.0), math.radians(-38.0), 0.0)),
        ( 46.0,  6.0, -34.0, 14.5, (math.radians(156.0), math.radians( 38.0), 0.0)),
    ]
    for dx, dy, dz, dr, rot_e in dovin_sites:
        xf_db = Matrix.Translation((dx, dy, dz)) @ Euler(rot_e, "XYZ").to_matrix().to_4x4()
        # Sculpted calcified bone-chitin socket crater rim cradling the gravitational singularity
        add_lathe(
            bm, uv,
            [(dr * 1.24, -6.5), (dr * 1.16, 1.5), (dr * 1.06, 6.2), (dr * 0.88, 7.6), (dr * 0.76, 4.2), (dr * 0.72, -1.5)],
            segs=32, mat_idx=MAT_CHITIN, xform=xf_db, cap_bot=False, cap_top=False, u_rep=3.0, v_scale=0.06,
        )
        # 6 outward-flared organic chitin fang-petals framing (never hiding!) the obsidian-violet singularity!
        for pk in range(6):
            pa = math.tau * pk / 6.0
            rz = xf_db @ Matrix.Rotation(pa, 4, "Z")
            c_pts = [
                Vector((dr * 1.08, 0.0, 2.0)),
                Vector((dr * 1.14, 1.2, 6.8)),
                Vector((dr * 1.06, 1.6, 10.6)),
                Vector((dr * 0.90, 0.8, 12.2)),
            ]
            add_tube_sweep(bm, uv, c_pts, [dr * 0.13, dr * 0.10, dr * 0.065, dr * 0.025], segs=12, mat_idx=MAT_CHITIN, xform=rz, cap_start=True, cap_end=True)

        # Recessed Pulsing Obsidian-Violet Singularity Sphere & Gravitational Accretion Vortex!
        orb_r = dr * 0.72
        orb_prof = []
        for k in range(13):
            phi = -math.pi * 0.44 + math.pi * 0.88 * (k / 12.0)
            orb_prof.append((max(0.2, orb_r * math.cos(phi)), 2.8 + orb_r * math.sin(phi)))
        add_lathe(bm, uv, orb_prof, segs=32, mat_idx=MAT_DOVIN, xform=xf_db, cap_bot=True, cap_top=True, u_rep=1.0, v_scale=0.032)
        # Flared glowing violet event-horizon vortex disc recessed around singularity waist
        add_lathe(
            bm, uv,
            [(dr * 0.84, 4.8), (dr * 0.78, 6.0), (dr * 0.48, 6.6), (dr * 0.44, 5.4)],
            segs=32, mat_idx=MAT_DOVIN, xform=xf_db, cap_bot=False, cap_top=False, u_rep=1.0, v_scale=0.06,
        )

    obj = finalize_mesh_obj("Vong_Worldship_KorosStrohna", bm, mats, split_angle_deg=68.0)
    out_glb = os.path.join(repo_root, "assets", "env", "vong_worldship_aaa.glb")
    return export_glb_and_inspect(obj, out_glb, jpeg_quality=85)


# ===========================================================================
# 11. 12-Panel (4x3) High-Resolution Studio Verification Sheet Renderer
#     Re-imports every exported GLB into Blender 5.3 EEVEE to verify packed PBR!
# ===========================================================================

def _setup_space_studio(key_az=45.0, underside=False):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 800
    scene.render.resolution_y = 600
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.25

    world = bpy.data.worlds.new("OrbitalStudioWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if bg:
        # Deep cinematic orbital charcoal-indigo backdrop so both bright armor & glowing emissives pop!
        bg.inputs["Color"].default_value = (0.042, 0.050, 0.068, 1.0)
        bg.inputs["Strength"].default_value = 0.85

    def add_sun(name, rot_deg, energy, col):
        ldata = bpy.data.lights.new(name, type="SUN")
        ldata.energy = energy
        ldata.color = col
        ldata.angle = math.radians(2.4)
        lobj = bpy.data.objects.new(name, ldata)
        lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lobj)

    if underside:
        add_sun("KeyUnder", (132, 0, key_az + 40), 3.6, (1.00, 0.96, 0.90))
        add_sun("FillUnder", (122, 0, key_az - 130), 1.8, (0.76, 0.86, 1.00))
        add_sun("RimTop", (46, 0, key_az + 180), 1.5, (0.90, 0.94, 1.00))
    else:
        add_sun("KeySun", (46, 0, key_az + 38), 3.8, (1.00, 0.97, 0.92))
        add_sun("FillSun", (68, 0, key_az - 135), 1.45, (0.74, 0.85, 1.00))
        add_sun("RimSun", (118, 0, key_az + 165), 1.55, (0.92, 0.95, 1.00))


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

    # Note: After glTF Y-up export + re-import into Blender, nose is +Y, stern is -Y, up is +Z, right is +X.
    # For ds_exhaust_port: open approach is -Y, rear blast hood is +Y!
    panels = [
        # Row 0: Death Star Set (4 panels)
        ("ds_exhaust_port_aaa.glb", "1. DS EXHAUST PORT (3/4 Approach)", (-0.72, -1.22, 0.82), (0.0, 0.0, 0.02), 2.02, 42.0, False),
        ("ds_exhaust_port_aaa.glb", "2. DS EXHAUST PORT (Bore & Louvers Close-Up)", (0.34, -0.76, 1.02), (0.0, 0.0, 0.04), 1.44, 46.0, False),
        ("ds_trench_greeble_aaa.glb", "3. DS TRENCH GREEBLE (1m Unit Cluster)", (0.90, -0.96, 0.82), (0.0, 0.0, 0.0), 2.15, 44.0, False),
        ("ds_catwalk_truss_aaa.glb", "4. DS CATWALK TRUSS (96m Girder Bridge)", (0.62, -1.04, 0.44), (0.0, 0.0, 0.0), 1.82, 42.0, False),
        # Row 1: MC80 Liberty & Interdictor (4 panels)
        ("mc80_liberty_aaa.glb", "5. MC80 LIBERTY (3/4 Bow & Wing Pods)", (0.80, 1.00, 0.46), (0.0, 0.0, 0.0), 1.88, 44.0, False),
        ("mc80_liberty_aaa.glb", "6. MC80 LIBERTY (3/4 Aft Coral Engines)", (-0.68, -1.12, 0.36), (0.0, -0.02, 0.0), 1.82, 44.0, False),
        ("interdictor_aaa.glb", "7. INTERDICTOR (3/4 Dorsal: Bridge + GravWells)", (0.80, 0.96, 0.56), (0.0, -0.02, 0.02), 1.86, 44.0, False),
        ("interdictor_aaa.glb", "8. INTERDICTOR (3/4 Ventral/Aft: GravWells + Ions)", (-0.76, -1.06, -0.46), (0.0, -0.04, 0.0), 1.84, 44.0, True),
        # Row 2: Supremacy & Yuuzhan Vong Worldship (4 panels)
        ("supremacy_mega_aaa.glb", "9. SUPREMACY MEGA (3/4 Dorsal Cityscape & Spire)", (0.54, 0.96, 0.58), (0.0, 0.0, 0.0), 2.15, 42.0, False),
        ("supremacy_mega_aaa.glb", "10. SUPREMACY MEGA (3/4 Aft Engines & Drydocks)", (-0.60, -1.04, -0.36), (0.0, 0.0, 0.0), 2.02, 42.0, True),
        ("vong_worldship_aaa.glb", "11. VONG WORLDSHIP (3/4 Bow Tendrils & Dovin Basals)", (0.78, 1.04, 0.52), (0.0, 0.02, 0.02), 1.84, 44.0, False),
        ("vong_worldship_aaa.glb", "12. VONG WORLDSHIP (3/4 Aft/Flank Plasma Caverns)", (-0.76, -1.04, 0.38), (0.0, -0.02, 0.0), 1.84, 44.0, False),
    ]

    rendered = []
    for pi, (glb_name, label, dir_vec, tgt_off, dist_mul, lens, under_m) in enumerate(panels):
        glb_path = os.path.join(env_dir, glb_name)
        if not os.path.isfile(glb_path):
            print(f"SKIP RENDER (missing): {glb_path}")
            continue
        clear_scene()
        bpy.ops.import_scene.gltf(filepath=glb_path)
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
    sheet = Image.new("RGB", (tile_w * cols, tile_h * rows + hdr_h), (14, 16, 22))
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
        f"OMEGA SQUADRONS v0.24.0 -- FILM-REFERENCE AAA ORBITAL CAPITAL SHIPS & DEATH STAR PACK "
        f"({len(stats_map)} GLBs | {total_tris:,} total tris | Nose: -Z glTF)"
    )
    draw.rectangle([0, 0, sheet.width, hdr_h], fill=(18, 22, 32))
    draw.text((16, 11), hdr_txt, fill=(224, 238, 255), font=font_hdr)

    for idx, (lbl, sub_txt, png_p) in enumerate(rendered):
        r = idx // cols
        c = idx % cols
        im = Image.open(png_p).convert("RGB").resize((tile_w, tile_h), Image.LANCZOS)
        x0 = c * tile_w
        y0 = hdr_h + r * tile_h
        sheet.paste(im, (x0, y0))
        draw.rectangle([x0, y0, x0 + tile_w, y0 + 28], fill=(12, 15, 22))
        draw.text((x0 + 10, y0 + 5), lbl, fill=(232, 242, 255), font=font_lbl)
        if sub_txt:
            draw.text((x0 + tile_w - 195, y0 + 6), sub_txt, fill=(142, 206, 255), font=font_sub)
        draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + tile_h - 1], outline=(54, 66, 86), width=2)

    sheet.save(sheet_out, format="PNG", optimize=True)
    print(f"RENDERED 12-PANEL STUDIO CONTACT SHEET: {sheet_out} ({sheet.width}x{sheet.height})")


def main():
    repo_root, sheet_out, only_set, skip_render = parse_args()
    tmp_dir = os.path.join(repo_root, "tools", "_tmp_orbital_v0240")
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
    print("ORBITAL_FLAGSHIPS_V0240_OK")


if __name__ == "__main__":
    main()
