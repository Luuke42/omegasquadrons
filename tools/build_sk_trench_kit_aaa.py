#!/usr/bin/env python3
"""
Build Starkiller Base Equatorial Trench Wall Bastions & Overhead Fly-Through
Gantry Bridge (Omega Squadrons AAA Overhaul - Specialist Agent 7).

Exports two self-contained Y-up glTF 2.0 GLBs with packed 2K/1K procedural PBR
textures (Albedo, Normal, ORM, Emissive) saved to disk before packing:
  1. assets/env/starkiller_trench_wall_aaa.glb
     (~180m long X, ~85m tall Y, ~42m deep Z, >= 22,000 tris)
     Stepped First Order cliff-retaining trench armor wall with massive slanted
     concrete ribs, recessed armor alcoves, glowing horizontal white/red
     observation slit windows, heavy coolant pipes & heat-exchanger grilles,
     snow-draped upper cliff overhang, and armored turbolaser parapet deck.
  2. assets/env/sk_trench_bridge_aaa.glb
     (~440m total span X, ~38m wide deck Z, ~28m structural truss depth,
     massive anchored cliff abutment piers extending 95m+ down at X=+-210m,
     clear open fly-through archway ~360m wide x 85m tall underneath,
     >= 24,000 tris)
     Dramatic beveled First Order structural steel & concrete span bridge with
     glowing crimson underside guide strips, snow-dusted upper transport deck,
     overhead conduit arches, and recessed radar pods.

Also re-imports both exported GLBs into Blender 5.3 EEVEE and renders hero and
close-up verification PNGs into the Starkiller v273 scratch directory.

Usage:
  blender --background --python-exit-code 1 --python tools/build_sk_trench_kit_aaa.py

Strictly 7-bit ASCII. Requires Blender 5.3+ (bundled numpy & PIL).
"""

import json
import math
import os
import struct
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector
from PIL import Image


ROOT_DIR = r"C:\Users\roese\Documents\godot-squadrons"
ENV_DIR = os.path.join(ROOT_DIR, "assets", "env")
OUT_WALL_GLB = os.path.join(ENV_DIR, "starkiller_trench_wall_aaa.glb")
OUT_BRIDGE_GLB = os.path.join(ENV_DIR, "sk_trench_bridge_aaa.glb")

VERIFY_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\starkiller_v273"
)
TEX_DIR = os.path.join(VERIFY_DIR, "tex_agent07")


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


def _ridged_tileable(size, base_period=6, octaves=4, seed=41, persistence=0.52):
    out = np.zeros((size, size), dtype=np.float32)
    amp = 0.5
    tot = 0.0
    p = base_period
    for o in range(octaves):
        n = _tileable_noise(size, p, seed + o * 37)
        r = 1.0 - np.abs(n * 2.0 - 1.0)
        out += amp * (r * r)
        tot += amp
        amp *= persistence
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
    rgb = np.stack(
        [nx / ln * 0.5 + 0.5, ny / ln * 0.5 + 0.5, nz / ln * 0.5 + 0.5],
        axis=-1,
    )
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def _save_jpg(arr_u8, path, quality=88):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(arr_u8, mode="RGB").save(
        path, format="JPEG", quality=quality, optimize=True
    )


def _load_terrain_rgb(filename, size, fallback_rgb):
    p = os.path.join(ROOT_DIR, "assets", "terrain", filename)
    if os.path.isfile(p):
        im = Image.open(p).convert("RGB")
        if im.size != (size, size):
            im = im.resize((size, size), Image.LANCZOS)
        return np.asarray(im, dtype=np.float32) / 255.0
    return np.full((size, size, 3), fallback_rgb, dtype=np.float32)


def _make_vertical_streaks(size, freq_x=26, seed=901):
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
    mix = 0.58 * col_mean + 0.42 * v_blur
    im = Image.fromarray(np.clip(mix * 255.0, 0, 255).astype(np.uint8), mode="L")
    return np.asarray(im.resize((size, size), Image.BILINEAR), dtype=np.float32) / 255.0


def _build_panel_grid(
    size, seed=2002, row_range=(92, 184), col_range=(100, 224), hatch_prob=0.24
):
    S = size
    rng = np.random.default_rng(seed)
    seam = np.zeros((S, S), dtype=np.float32)
    bevel = np.zeros((S, S), dtype=np.float32)
    pvar = np.zeros((S, S), dtype=np.float32)
    pheight = np.zeros((S, S), dtype=np.float32)
    rivet = np.zeros((S, S), dtype=np.float32)
    ledge_frost = np.zeros((S, S), dtype=np.float32)

    y_cuts = [0]
    cy = 0
    while cy < S - row_range[0]:
        cy += int(rng.integers(row_range[0], row_range[1]))
        if cy < S - 44:
            y_cuts.append(cy)
    y_cuts.append(S)

    sw = max(2, S // 384)
    bw = max(2, S // 320)

    for iy in range(len(y_cuts) - 1):
        y0, y1 = y_cuts[iy], y_cuts[iy + 1]
        row_h = y1 - y0
        seam[y0 : min(S, y0 + sw), :] = 1.0
        if y0 + sw + bw < S:
            bevel[y0 + sw : min(S, y0 + sw + bw), :] += 0.55
        if y0 - bw >= 0:
            bevel[y0 - bw : y0, :] -= 0.34
        dband = min(row_h, max(12, S // 38))
        if dband > 3:
            ramp = np.exp(-np.linspace(0.0, 3.8, dband, dtype=np.float32))[:, None]
            ledge_frost[y0 : y0 + dband, :] = np.maximum(
                ledge_frost[y0 : y0 + dband, :], ramp
            )

        brng = np.random.default_rng(seed + 1700 + iy * 41)
        x_cuts = [0]
        cx = 0
        while cx < S - col_range[0]:
            cx += int(brng.integers(col_range[0], col_range[1]))
            if cx < S - 48:
                x_cuts.append(cx)
        x_cuts.append(S)

        for ix in range(len(x_cuts) - 1):
            x0, x1 = x_cuts[ix], x_cuts[ix + 1]
            pw = x1 - x0
            v = float(brng.uniform(-0.10, 0.10))
            pvar[y0:y1, x0:x1] = v
            pheight[y0:y1, x0:x1] += v * 1.9
            seam[y0:y1, x0 : min(S, x0 + sw)] = np.maximum(
                seam[y0:y1, x0 : min(S, x0 + sw)], 0.94
            )
            if x0 + sw + bw < S:
                bevel[y0:y1, x0 + sw : min(S, x0 + sw + bw)] += 0.44
            if row_h >= 54 and pw >= 60:
                step_r = max(18, row_h // 4)
                step_c = max(22, pw // 4)
                for ry in range(y0 + 10, y1 - 10, step_r):
                    rivet[ry : ry + 3, x0 + 9 : x0 + 12] = 1.0
                    rivet[ry : ry + 3, x1 - 12 : x1 - 9] = 1.0
                for rx in range(x0 + 16, x1 - 14, step_c):
                    rivet[y0 + 9 : y0 + 12, rx : rx + 3] = 1.0
                    rivet[y1 - 12 : y1 - 9, rx : rx + 3] = 1.0
            if brng.random() < hatch_prob and row_h >= 82 and pw >= 88:
                hy0 = y0 + int(row_h * 0.22)
                hy1 = y1 - int(row_h * 0.22)
                hx0 = x0 + int(pw * 0.20)
                hx1 = x1 - int(pw * 0.20)
                pheight[hy0:hy1, hx0:hx1] -= 0.34
                seam[hy0 : hy0 + sw, hx0:hx1] = 1.0
                seam[hy1 - sw : hy1, hx0:hx1] = 1.0
                seam[hy0:hy1, hx0 : hx0 + sw] = 1.0
                seam[hy0:hy1, hx1 - sw : hx1] = 1.0
    return seam, bevel, pvar, pheight, rivet, ledge_frost


def generate_trench_kit_textures(tex_dir):
    """Generate and save 2K/1K PBR texture sets to disk before Blender packing."""
    t0 = time.time()
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}

    snow_rgb = _load_terrain_rgb("starkiller_snow.jpg", 1024, [0.83, 0.88, 0.95])
    frost_col = np.array([0.84, 0.90, 0.97], dtype=np.float32)

    # 1. 2K First Order Cold-Gunmetal Titanium Armor Plating
    S = 2048
    seam, bevel, pvar, pheight, rivet, lfrost = _build_panel_grid(
        S, seed=7101, row_range=(96, 192), col_range=(108, 232), hatch_prob=0.25
    )
    fbm1 = _fbm_tileable(S, 8, 5, seed=7113)
    fbm2 = _fbm_tileable(S, 48, 3, seed=7129)
    streaks = _make_vertical_streaks(S, freq_x=28, seed=7147)

    c_dk = np.array([0.165, 0.182, 0.212], dtype=np.float32)
    c_lt = np.array([0.285, 0.310, 0.348], dtype=np.float32)
    m_fo = np.clip(0.50 + pvar * 2.4 + (fbm1 - 0.5) * 0.36, 0.0, 1.0)
    alb = c_dk[None, None, :] * (1.0 - m_fo[..., None]) + c_lt * m_fo[..., None]
    alb *= (1.0 - seam[..., None] * 0.52) * (1.0 - rivet[..., None] * 0.24)
    alb += bevel[..., None] * np.array([0.095, 0.106, 0.122], dtype=np.float32)
    frost = np.clip(
        lfrost * 0.34 + seam * 0.26 + np.clip(fbm1 - 0.68, 0.0, 1.0) * 0.90, 0.0, 0.32
    )
    alb = alb * (1.0 - frost[..., None]) + frost_col * frost[..., None]
    soot = np.clip((streaks * 0.58 + fbm1 * 0.42 - 0.55) * 1.45, 0.0, 0.34)
    alb *= (1.0 - soot[..., None] * 0.34)

    nrm = _height_to_normal(
        pheight * 0.36 - seam * 0.84 - rivet * 0.38 + bevel * 0.32 + (fbm2 - 0.5) * 0.15,
        strength=3.8,
    )
    orm = np.stack(
        [
            np.clip(1.0 - seam * 0.48 - rivet * 0.18 - soot * 0.20, 0.28, 1.0),
            np.clip(
                0.30 + frost * 0.42 + soot * 0.22 + seam * 0.20 - bevel * 0.10,
                0.18,
                0.88,
            ),
            np.clip(
                0.80 - frost * 0.62 - soot * 0.22 - seam * 0.18 + bevel * 0.10,
                0.10,
                0.94,
            ),
        ],
        axis=-1,
    )
    paths["armor_alb"] = os.path.join(tex_dir, "sk_fo_armor_2k_alb.jpg")
    paths["armor_nrm"] = os.path.join(tex_dir, "sk_fo_armor_2k_nrm.jpg")
    paths["armor_orm"] = os.path.join(tex_dir, "sk_fo_armor_2k_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 10, 238).astype(np.uint8), paths["armor_alb"], 88)
    _save_jpg(nrm, paths["armor_nrm"], 88)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), paths["armor_orm"], 86)

    # 2. 2K Brutalist Poured Ferrocrete (Slanted Trench Ribs & Bridge Piers)
    c_seam, c_bev, c_var, c_h, _, c_lfrost = _build_panel_grid(
        S, seed=7207, row_range=(120, 220), col_range=(160, 320), hatch_prob=0.06
    )
    cf1 = _fbm_tileable(S, 10, 5, seed=7219)
    cf2 = _fbm_tileable(S, 64, 3, seed=7237)
    crg = _ridged_tileable(S, 14, 4, seed=7253)
    c_strk = _make_vertical_streaks(S, freq_x=22, seed=7267)

    # Formwork tie-rod holes in concrete pours
    yy_c, xx_c = np.mgrid[0:S, 0:S]
    tie_y = ((yy_c % 128) >= 60) & ((yy_c % 128) <= 67)
    tie_x = ((xx_c % 128) >= 60) & ((xx_c % 128) <= 67)
    tie_hole = (tie_y & tie_x).astype(np.float32)

    fc_dk = np.array([0.215, 0.232, 0.262], dtype=np.float32)
    fc_lt = np.array([0.345, 0.368, 0.402], dtype=np.float32)
    m_fc = np.clip(0.48 + c_var * 1.8 + (cf1 - 0.5) * 0.48 + (crg - 0.5) * 0.16, 0.0, 1.0)
    calb = fc_dk[None, None, :] * (1.0 - m_fc[..., None]) + fc_lt * m_fc[..., None]
    calb *= (1.0 - c_seam[..., None] * 0.46) * (1.0 - tie_hole[..., None] * 0.45)
    calb += c_bev[..., None] * np.array([0.055, 0.060, 0.068], dtype=np.float32)
    # Frosted cold-weather streaking & horizontal ledge snow accumulation
    cfrost = np.clip(
        c_lfrost * 0.46 + c_seam * 0.24 + np.clip(cf1 - 0.64, 0.0, 1.0) * 0.85,
        0.0,
        0.44,
    )
    calb = calb * (1.0 - cfrost[..., None]) + frost_col * cfrost[..., None]
    cweather = np.clip((c_strk * 0.62 + cf1 * 0.38 - 0.52) * 1.5, 0.0, 0.38)
    calb *= (1.0 - cweather[..., None] * 0.30)

    cnrm = _height_to_normal(
        c_h * 0.24
        - c_seam * 0.86
        - tie_hole * 0.72
        + c_bev * 0.26
        + (cf1 - 0.5) * 0.30
        + (cf2 - 0.5) * 0.22,
        strength=4.2,
    )
    corm = np.stack(
        [
            np.clip(1.0 - c_seam * 0.50 - tie_hole * 0.36 - cweather * 0.20, 0.24, 1.0),
            np.clip(0.74 + (cf2 - 0.5) * 0.16 - cfrost * 0.14 + c_seam * 0.12, 0.48, 0.95),
            np.clip(0.06 + (1.0 - cfrost) * 0.04, 0.02, 0.14),
        ],
        axis=-1,
    )
    paths["conc_alb"] = os.path.join(tex_dir, "sk_fo_concrete_2k_alb.jpg")
    paths["conc_nrm"] = os.path.join(tex_dir, "sk_fo_concrete_2k_nrm.jpg")
    paths["conc_orm"] = os.path.join(tex_dir, "sk_fo_concrete_2k_orm.jpg")
    _save_jpg(np.clip(calb * 255.0, 12, 240).astype(np.uint8), paths["conc_alb"], 88)
    _save_jpg(cnrm, paths["conc_nrm"], 88)
    _save_jpg(np.clip(corm * 255.0, 0, 255).astype(np.uint8), paths["conc_orm"], 86)

    # 3. 1K Heavy Industrial Steel, Coolant Pipes, Truss Gussets & Louver Baffles
    SM = 1024
    yy_m, _ = np.mgrid[0:SM, 0:SM]
    ms, mb, mv, mh, mr, mlf = _build_panel_grid(
        SM, seed=7309, row_range=(56, 112), col_range=(64, 128), hatch_prob=0.22
    )
    mf1 = _fbm_tileable(SM, 12, 4, seed=7321)
    louv = ((yy_m % 18) < 4).astype(np.float32) * 0.58
    mg = np.clip(ms * 0.75 + louv * 0.52, 0.0, 1.0)
    malb = np.array([0.135, 0.148, 0.172], dtype=np.float32)[None, None, :] * (
        1.0 + mv[..., None] * 0.65
    )
    malb *= (1.0 - mg[..., None] * 0.46) * (1.0 - mr[..., None] * 0.22)
    malb += mb[..., None] * 0.075
    mfrost = np.clip(mlf * 0.22 + np.clip(mf1 - 0.74, 0.0, 1.0) * 0.70, 0.0, 0.20)
    malb = malb * (1.0 - mfrost[..., None]) + frost_col * mfrost[..., None]
    mnrm = _height_to_normal(
        mh * 0.30 - mg * 0.78 - mr * 0.32 + mb * 0.26 + (mf1 - 0.5) * 0.14,
        strength=3.8,
    )
    morm = np.stack(
        [
            np.clip(1.0 - mg * 0.48 - mr * 0.18, 0.24, 1.0),
            np.clip(0.30 + mg * 0.24 + mfrost * 0.32 - mb * 0.10, 0.18, 0.86),
            np.clip(0.86 - mg * 0.20 - mfrost * 0.55 + mb * 0.08, 0.18, 0.95),
        ],
        axis=-1,
    )
    paths["mach_alb"] = os.path.join(tex_dir, "sk_fo_mach_1k_alb.jpg")
    paths["mach_nrm"] = os.path.join(tex_dir, "sk_fo_mach_1k_nrm.jpg")
    paths["mach_orm"] = os.path.join(tex_dir, "sk_fo_mach_1k_orm.jpg")
    _save_jpg(np.clip(malb * 255.0, 10, 215).astype(np.uint8), paths["mach_alb"], 88)
    _save_jpg(mnrm, paths["mach_nrm"], 88)
    _save_jpg(np.clip(morm * 255.0, 0, 255).astype(np.uint8), paths["mach_orm"], 86)

    # 4. 1K Wind-Drifted Ilum Snow Cornices & Drifts
    sf1 = _fbm_tileable(SM, 6, 5, seed=7411)
    sf2 = _fbm_tileable(SM, 32, 3, seed=7433)
    sastrugi = _ridged_tileable(SM, 8, 3, seed=7451)
    salb = snow_rgb * 0.52 + np.stack(
        [
            np.clip(0.82 + sf1 * 0.14 + sastrugi * 0.04, 0.74, 0.99),
            np.clip(0.87 + sf1 * 0.11 + sastrugi * 0.03, 0.80, 0.99),
            np.clip(0.94 + sf1 * 0.05 + sastrugi * 0.02, 0.88, 1.00),
        ],
        axis=-1,
    ) * 0.48
    snrm = _height_to_normal(sf1 * 0.50 + sastrugi * 0.32 + sf2 * 0.25, strength=2.8)
    sorm = np.stack(
        [
            np.clip(0.82 + sf1 * 0.18, 0.70, 1.0),
            np.clip(0.52 + (sf2 - 0.5) * 0.20 - sastrugi * 0.08, 0.36, 0.78),
            np.full((SM, SM), 0.02, dtype=np.float32),
        ],
        axis=-1,
    )
    paths["snow_alb"] = os.path.join(tex_dir, "sk_ilum_snow_1k_alb.jpg")
    paths["snow_nrm"] = os.path.join(tex_dir, "sk_ilum_snow_1k_nrm.jpg")
    paths["snow_orm"] = os.path.join(tex_dir, "sk_ilum_snow_1k_orm.jpg")
    _save_jpg(np.clip(salb * 255.0, 0, 255).astype(np.uint8), paths["snow_alb"], 88)
    _save_jpg(snrm, paths["snow_nrm"], 88)
    _save_jpg(np.clip(sorm * 255.0, 0, 255).astype(np.uint8), paths["snow_orm"], 86)

    # 5. 1K Dark Glacial Ilum Cliff Slate Rock (frosted fissures)
    rf1 = _fbm_tileable(SM, 8, 5, seed=7507)
    rrg = _ridged_tileable(SM, 10, 4, seed=7523)
    rf2 = _fbm_tileable(SM, 44, 3, seed=7541)
    r_dk = np.array([0.13, 0.15, 0.19], dtype=np.float32)
    r_lt = np.array([0.28, 0.32, 0.38], dtype=np.float32)
    rmix = np.clip(rf1 * 0.55 + rrg * 0.45, 0.0, 1.0)
    ralb = r_dk[None, None, :] * (1.0 - rmix[..., None]) + r_lt * rmix[..., None]
    r_ice = np.clip((rrg - 0.58) * 2.4, 0.0, 0.58)
    ralb = ralb * (1.0 - r_ice[..., None]) + frost_col * r_ice[..., None]
    rnrm = _height_to_normal(rf1 * 0.45 + rrg * 0.48 + rf2 * 0.22, strength=4.6)
    rorm = np.stack(
        [
            np.clip(0.50 + rmix * 0.50, 0.30, 1.0),
            np.clip(0.84 - r_ice * 0.36 + (rf2 - 0.5) * 0.14, 0.42, 0.96),
            np.full((SM, SM), 0.04, dtype=np.float32),
        ],
        axis=-1,
    )
    paths["rock_alb"] = os.path.join(tex_dir, "sk_ilum_rock_1k_alb.jpg")
    paths["rock_nrm"] = os.path.join(tex_dir, "sk_ilum_rock_1k_nrm.jpg")
    paths["rock_orm"] = os.path.join(tex_dir, "sk_ilum_rock_1k_orm.jpg")
    _save_jpg(np.clip(ralb * 255.0, 10, 245).astype(np.uint8), paths["rock_alb"], 88)
    _save_jpg(rnrm, paths["rock_nrm"], 88)
    _save_jpg(np.clip(rorm * 255.0, 0, 255).astype(np.uint8), paths["rock_orm"], 86)

    # 6. 512 Emissive Crimson First Order Trench Guide Strips & Warning Beacons
    SE = 512
    ty, tx = np.mgrid[0:SE, 0:SE].astype(np.float32) / float(SE)
    tn = _fbm_tileable(SE, 10, 4, seed=7603)
    slats = (np.abs(((ty * 8.0) % 1.0) - 0.5) < 0.39).astype(np.float32)
    ribs = (np.abs(((tx * 6.0) % 1.0) - 0.5) < 0.43).astype(np.float32)
    hot = np.clip((0.34 + 0.66 * slats * ribs) * (0.78 + 0.22 * tn), 0.18, 1.0)
    red_emi = np.stack(
        [
            np.clip(hot * 1.28, 0.0, 1.0),
            np.clip(np.power(hot, 2.05) * 0.24, 0.0, 1.0),
            np.clip(np.power(hot, 3.20) * 0.10, 0.0, 1.0),
        ],
        axis=-1,
    )
    red_alb = (
        np.array([0.08, 0.02, 0.02], dtype=np.float32)[None, None, :]
        * (1.0 - slats[..., None] * 0.70)
        + red_emi * 0.88
    )
    paths["red_alb"] = os.path.join(tex_dir, "sk_fo_crimson_512_alb.jpg")
    paths["red_emi"] = os.path.join(tex_dir, "sk_fo_crimson_512_emi.jpg")
    _save_jpg(np.clip(red_alb * 255.0, 0, 255).astype(np.uint8), paths["red_alb"], 90)
    _save_jpg(np.clip(red_emi * 255.0, 0, 255).astype(np.uint8), paths["red_emi"], 90)

    # 7. 512 Emissive Cold-White First Order Observation Slit Windows
    wn = _fbm_tileable(SE, 12, 3, seed=7703)
    mull_x = (np.abs(((tx * 10.0) % 1.0) - 0.5) < 0.41).astype(np.float32)
    band_y = (np.abs(((ty * 4.0) % 1.0) - 0.5) < 0.36).astype(np.float32)
    lit = np.clip((0.28 + 0.72 * mull_x * band_y) * (0.76 + 0.24 * wn), 0.14, 1.0)
    wht_emi = np.stack(
        [
            np.clip(lit * 0.90, 0.0, 1.0),
            np.clip(lit * 0.96, 0.0, 1.0),
            np.clip(lit * 1.06, 0.0, 1.0),
        ],
        axis=-1,
    )
    wht_alb = (
        np.array([0.09, 0.11, 0.14], dtype=np.float32)[None, None, :]
        * (1.0 - mull_x[..., None] * 0.65)
        + wht_emi * 0.88
    )
    paths["wht_alb"] = os.path.join(tex_dir, "sk_fo_whitewin_512_alb.jpg")
    paths["wht_emi"] = os.path.join(tex_dir, "sk_fo_whitewin_512_emi.jpg")
    _save_jpg(np.clip(wht_alb * 255.0, 0, 255).astype(np.uint8), paths["wht_alb"], 90)
    _save_jpg(np.clip(wht_emi * 255.0, 0, 255).astype(np.uint8), paths["wht_emi"], 90)

    print(f"Generated 7 PBR texture sets ({len(paths)} files) in {time.time() - t0:.2f}s -> {tex_dir}")
    return paths


# ===========================================================================
# 2. Blender 5.3 PBR + glTF 2.0 ORM Material Builder
# ===========================================================================

def _get_gltf_occlusion_group():
    name = "glTF Material Output"
    grp = bpy.data.node_groups.get(name)
    if grp is None:
        grp = bpy.data.node_groups.new(name, "ShaderNodeTree")
        grp.interface.new_socket(
            name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat"
        )
    return grp


def make_pbr_mat(
    name,
    alb_path,
    nrm_path=None,
    orm_path=None,
    emi_path=None,
    metallic=0.10,
    roughness=0.65,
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

    return mat


def create_kit_materials(tp, prefix):
    """Return ordered list of 7 PBR materials:
    0=ARMOR, 1=CONC, 2=MACH, 3=SNOW, 4=ROCK, 5=RED, 6=WHITE
    """
    return [
        make_pbr_mat(f"{prefix}_FO_Armor", tp["armor_alb"], tp["armor_nrm"], tp["armor_orm"], nrm_strength=1.24),
        make_pbr_mat(f"{prefix}_FO_Concrete", tp["conc_alb"], tp["conc_nrm"], tp["conc_orm"], nrm_strength=1.28),
        make_pbr_mat(f"{prefix}_FO_Machinery", tp["mach_alb"], tp["mach_nrm"], tp["mach_orm"], nrm_strength=1.22),
        make_pbr_mat(f"{prefix}_Ilum_Snow", tp["snow_alb"], tp["snow_nrm"], tp["snow_orm"], nrm_strength=1.10),
        make_pbr_mat(f"{prefix}_Ilum_Rock", tp["rock_alb"], tp["rock_nrm"], tp["rock_orm"], nrm_strength=1.30),
        make_pbr_mat(
            f"{prefix}_Crimson_Glow", tp["red_alb"], emi_path=tp["red_emi"],
            metallic=0.18, roughness=0.26, emi_str=5.4
        ),
        make_pbr_mat(
            f"{prefix}_White_Window", tp["wht_alb"], emi_path=tp["wht_emi"],
            metallic=0.22, roughness=0.20, emi_str=4.6
        ),
    ]


MAT_ARMOR = 0
MAT_CONC = 1
MAT_MACH = 2
MAT_SNOW = 3
MAT_ROCK = 4
MAT_RED = 5
MAT_WHITE = 6


# ===========================================================================
# 3. 3D Scalar Noise & BMesh Architectural Geometry Toolkit
# ===========================================================================

def _vhash3(ix, iy, iz, seed=0):
    n = (
        ix * 374761393
        + iy * 668265263
        + iz * 2147483647
        + seed * 1442695041
    ) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n = n ^ (n >> 16)
    return float(n) / 4294967295.0


def noise3(x, y, z, seed=0):
    ix = math.floor(x)
    iy = math.floor(y)
    iz = math.floor(z)
    fx = x - ix
    fy = y - iy
    fz = z - iz
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    uz = fz * fz * (3.0 - 2.0 * fz)
    c000 = _vhash3(ix, iy, iz, seed)
    c100 = _vhash3(ix + 1, iy, iz, seed)
    c010 = _vhash3(ix, iy + 1, iz, seed)
    c110 = _vhash3(ix + 1, iy + 1, iz, seed)
    c001 = _vhash3(ix, iy, iz + 1, seed)
    c101 = _vhash3(ix + 1, iy, iz + 1, seed)
    c011 = _vhash3(ix, iy + 1, iz + 1, seed)
    c111 = _vhash3(ix + 1, iy + 1, iz + 1, seed)
    x00 = c000 + (c100 - c000) * ux
    x10 = c010 + (c110 - c010) * ux
    x01 = c001 + (c101 - c001) * ux
    x11 = c011 + (c111 - c011) * ux
    y0 = x00 + (x10 - x00) * uy
    y1 = x01 + (x11 - x01) * uy
    return y0 + (y1 - y0) * uz


def fbm3(x, y, z, octaves=3, seed=0):
    val = 0.0
    amp = 0.5
    tot = 0.0
    freq = 1.0
    for o in range(octaves):
        val += amp * (noise3(x * freq, y * freq, z * freq, seed + o * 31) * 2.0 - 1.0)
        tot += amp
        amp *= 0.5
        freq *= 2.03
    return val / max(1e-6, tot)


def ridged3(x, y, z, octaves=3, seed=17):
    val = 0.0
    amp = 0.5
    tot = 0.0
    freq = 1.0
    for o in range(octaves):
        n = noise3(x * freq, y * freq, z * freq, seed + o * 43)
        r = 1.0 - abs(n * 2.0 - 1.0)
        val += amp * (r * r)
        tot += amp
        amp *= 0.5
        freq *= 2.05
    return val / max(1e-6, tot)


def _apply_local_box_uv(faces, uv_layer, inv_xform, uv_scale=0.03):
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


def add_beveled_box(
    bm, uv_layer, size_xyz, xform, mat_idx=0, bevel_w=0.28, segs=1, uv_scale=0.025
):
    sx, sy, sz = size_xyz
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    local_pts = [
        (-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
        (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz),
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
        bw = min(bevel_w, min(sx, sy, sz) * 0.28)
        if bw > 1e-4:
            edges = list({e for f in faces for e in f.edges})
            res = bmesh.ops.bevel(
                bm, geom=edges, offset=bw, offset_type="OFFSET",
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


def add_tapered_box(
    bm, uv_layer, bot_xy, top_xy, z0, z1, xform=None, mat_idx=0,
    bevel_w=0.35, segs=1, uv_scale=0.022, top_offset_xy=(0.0, 0.0),
):
    if xform is None:
        xform = Matrix.Identity(4)
    bx, by = bot_xy[0] * 0.5, bot_xy[1] * 0.5
    tx, ty = top_xy[0] * 0.5, top_xy[1] * 0.5
    ox, oy = top_offset_xy
    pts = [
        (-bx, -by, z0), (bx, -by, z0), (bx, by, z0), (-bx, by, z0),
        (-tx + ox, -ty + oy, z1), (tx + ox, -ty + oy, z1),
        (tx + ox, ty + oy, z1), (-tx + ox, ty + oy, z1),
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
        min_d = min(bot_xy[0], bot_xy[1], top_xy[0], top_xy[1], abs(z1 - z0))
        bw = min(bevel_w, min_d * 0.25)
        if bw > 1e-4:
            edges = list({e for f in faces for e in f.edges})
            res = bmesh.ops.bevel(
                bm, geom=edges, offset=bw, offset_type="OFFSET",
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


def add_prism_extrude(
    bm, uv_layer, mat_idx, poly_2d, z0, z1, xform=None,
    bevel_w=0.22, segs=1, uv_scale=0.025,
):
    if xform is None:
        xform = Matrix.Identity(4)
    bot_v = [bm.verts.new(xform @ Vector((x, y, z0))) for (x, y) in poly_2d]
    top_v = [bm.verts.new(xform @ Vector((x, y, z1))) for (x, y) in poly_2d]
    n = len(poly_2d)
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


def add_beam_between(
    bm, uv_layer, p0, p1, width, height, mat_idx=0,
    bevel_w=0.18, segs=1, uv_scale=0.028,
):
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-4:
        return
    mid = (v0 + v1) * 0.5
    q = dv.normalized().to_track_quat("X", "Z")
    xf = Matrix.Translation(mid) @ q.to_matrix().to_4x4()
    add_beveled_box(
        bm, uv_layer, (length, width, height), xf,
        mat_idx=mat_idx, bevel_w=bevel_w, segs=segs, uv_scale=uv_scale,
    )


def add_lathe(
    bm, uv_layer, profile_rz, segs=28, mat_idx=0, xform=None,
    cap_bot=True, cap_top=True, u_rep=2.0, v_scale=0.04,
):
    segs = max(24, segs)
    if xform is None:
        xform = Matrix.Identity(4)
    arc_v = [0.0]
    for i in range(1, len(profile_rz)):
        dr = profile_rz[i][0] - profile_rz[i - 1][0]
        dz = profile_rz[i][1] - profile_rz[i - 1][1]
        arc_v.append(arc_v[-1] + math.hypot(dr, dz))

    rings = []
    for r, z in profile_rz:
        ring = []
        for s in range(segs):
            a = (2.0 * math.pi * s) / float(segs)
            co = xform @ Vector((r * math.cos(a), r * math.sin(a), z))
            ring.append(bm.verts.new(co))
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0 = rings[i]
        r1 = rings[i + 1]
        v0 = arc_v[i] * v_scale
        v1 = arc_v[i + 1] * v_scale
        for s in range(segs):
            sn = (s + 1) % segs
            u0 = (s / float(segs)) * u_rep
            u1 = ((s + 1) / float(segs)) * u_rep
            f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)

    if cap_bot and profile_rz[0][0] > 1e-4:
        c0 = bm.verts.new(xform @ Vector((0.0, 0.0, profile_rz[0][1])))
        r_cap = profile_rz[0][0]
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((c0, rings[0][sn], rings[0][s]))
            f.material_index = mat_idx
            f.smooth = False
            a0 = (2.0 * math.pi * s) / float(segs)
            a1 = (2.0 * math.pi * sn) / float(segs)
            sc = min(0.45, r_cap * 0.03)
            f.loops[0][uv_layer].uv = (0.5, 0.5)
            f.loops[1][uv_layer].uv = (0.5 + sc * math.cos(a1), 0.5 + sc * math.sin(a1))
            f.loops[2][uv_layer].uv = (0.5 + sc * math.cos(a0), 0.5 + sc * math.sin(a0))

    if cap_top and profile_rz[-1][0] > 1e-4:
        c1 = bm.verts.new(xform @ Vector((0.0, 0.0, profile_rz[-1][1])))
        r_cap = profile_rz[-1][0]
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((c1, rings[-1][s], rings[-1][sn]))
            f.material_index = mat_idx
            f.smooth = False
            a0 = (2.0 * math.pi * s) / float(segs)
            a1 = (2.0 * math.pi * sn) / float(segs)
            sc = min(0.45, r_cap * 0.03)
            f.loops[0][uv_layer].uv = (0.5, 0.5)
            f.loops[1][uv_layer].uv = (0.5 + sc * math.cos(a0), 0.5 + sc * math.sin(a0))
            f.loops[2][uv_layer].uv = (0.5 + sc * math.cos(a1), 0.5 + sc * math.sin(a1))


def add_tube_between(
    bm, uv_layer, p0, p1, r0, r1, segs=24, mat_idx=0, uv_scale=0.04, cap=True
):
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-4:
        return
    q = dv.normalized().to_track_quat("Z", "Y")
    xf = Matrix.Translation(v0) @ q.to_matrix().to_4x4()
    add_lathe(
        bm, uv_layer, [(r0, 0.0), (r1, length)],
        segs=max(24, segs), mat_idx=mat_idx, xform=xf,
        cap_bot=cap, cap_top=cap, u_rep=2.0, v_scale=uv_scale,
    )


def add_curved_pipe(
    bm, uv_layer, pts, radius, segs=24, mat_idx=0, uv_scale=0.04,
    cap_start=True, cap_end=True,
):
    segs = max(24, segs)
    vecs = [Vector(p) for p in pts]
    if len(vecs) < 2:
        return
    arc = [0.0]
    for i in range(1, len(vecs)):
        arc.append(arc[-1] + (vecs[i] - vecs[i - 1]).length)

    rings = []
    prev_n = None
    for i, p in enumerate(vecs):
        if i == 0:
            tang = (vecs[1] - vecs[0]).normalized()
        elif i == len(vecs) - 1:
            tang = (vecs[-1] - vecs[-2]).normalized()
        else:
            t0 = (vecs[i] - vecs[i - 1]).normalized()
            t1 = (vecs[i + 1] - vecs[i]).normalized()
            tang = t0 + t1
            tang = tang.normalized() if tang.length > 1e-5 else t1
        if prev_n is None:
            ref = Vector((0.0, 0.0, 1.0)) if abs(tang.z) < 0.9 else Vector((1.0, 0.0, 0.0))
            nvec = tang.cross(ref).normalized()
        else:
            nvec = prev_n - tang * prev_n.dot(tang)
            if nvec.length < 1e-5:
                ref = Vector((0.0, 0.0, 1.0)) if abs(tang.z) < 0.9 else Vector((1.0, 0.0, 0.0))
                nvec = tang.cross(ref).normalized()
            else:
                nvec.normalize()
        bvec = tang.cross(nvec).normalized()
        prev_n = nvec

        r_cur = radius[i] if isinstance(radius, (list, tuple)) else radius
        ring = []
        for s in range(segs):
            a = (2.0 * math.pi * s) / float(segs)
            co = p + (nvec * math.cos(a) + bvec * math.sin(a)) * r_cur
            ring.append(bm.verts.new(co))
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0 = rings[i]
        r1 = rings[i + 1]
        v0 = arc[i] * uv_scale
        v1 = arc[i + 1] * uv_scale
        for s in range(segs):
            sn = (s + 1) % segs
            u0 = (s / float(segs)) * 2.0
            u1 = ((s + 1) / float(segs)) * 2.0
            f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)

    if cap_start:
        c0 = bm.verts.new(vecs[0])
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((c0, rings[0][sn], rings[0][s]))
            f.material_index = mat_idx
            f.smooth = False
            for lp in f.loops:
                lp[uv_layer].uv = (0.5, 0.5)
    if cap_end:
        c1 = bm.verts.new(vecs[-1])
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((c1, rings[-1][s], rings[-1][sn]))
            f.material_index = mat_idx
            f.smooth = False
            for lp in f.loops:
                lp[uv_layer].uv = (0.5, 0.5)


def add_sculpted_organic_slab(
    bm, uv_layer, center, rad_xyz, mat_idx=MAT_SNOW, segs_u=24, segs_v=12,
    seed=101, uv_scale=0.045, tilt_deg=(0.0, 0.0, 0.0), z_floor=-5.0,
    rough_amp=0.85, flat_bottom=True,
):
    cx, cy, cz = center
    rx, ry, rz = rad_xyz
    rot = Euler(
        (math.radians(tilt_deg[0]), math.radians(tilt_deg[1]), math.radians(tilt_deg[2])),
        "XYZ",
    ).to_matrix().to_4x4()
    c_vec = Vector((cx, cy, cz))

    def eval_pt(ux, uy, uz):
        ang = math.atan2(uy, ux)
        lobe = 1.0 + 0.14 * math.cos(ang * 3.0 + seed * 0.7) + 0.09 * math.sin(ang * 5.0 - seed * 1.1)
        z_squash = uz * (0.45 if (flat_bottom and uz < 0.0) else 1.0)
        lp = Vector((ux * rx * lobe, uy * ry * lobe, z_squash * rz))
        wp = c_vec + (rot @ lp)
        d = fbm3(wp.x * 0.08, wp.y * 0.08, wp.z * 0.10, octaves=3, seed=seed) * rough_amp
        d += (ridged3(wp.x * 0.14, wp.y * 0.14, wp.z * 0.12, octaves=2, seed=seed + 19) - 0.45) * (rough_amp * 0.75)
        ndir = (rot @ Vector((ux, uy, uz))).normalized()
        wp += ndir * d
        if wp.z < z_floor:
            wp.z = z_floor
        return wp

    rings = []
    for iv in range(1, segs_v):
        phi = math.pi * (iv / float(segs_v)) - math.pi * 0.5
        cp, sp = math.cos(phi), math.sin(phi)
        row = []
        for iu in range(segs_u):
            th = 2.0 * math.pi * (iu / float(segs_u))
            row.append(bm.verts.new(eval_pt(cp * math.cos(th), cp * math.sin(th), sp)))
        rings.append(row)
    v_bot = bm.verts.new(eval_pt(0.0, 0.0, -1.0))
    v_top = bm.verts.new(eval_pt(0.0, 0.0, 1.0))

    def set_uv(f):
        for lp in f.loops:
            vc = lp.vert.co
            lp[uv_layer].uv = ((vc.x * 0.72 + vc.y * 0.69) * uv_scale, vc.z * uv_scale)

    for iu in range(segs_u):
        inext = (iu + 1) % segs_u
        fb = bm.faces.new((v_bot, rings[0][inext], rings[0][iu]))
        fb.material_index = mat_idx
        fb.smooth = True
        set_uv(fb)
        ft = bm.faces.new((v_top, rings[-1][iu], rings[-1][inext]))
        ft.material_index = mat_idx
        ft.smooth = True
        set_uv(ft)
    for iv in range(len(rings) - 1):
        r0, r1 = rings[iv], rings[iv + 1]
        for iu in range(segs_u):
            inext = (iu + 1) % segs_u
            f = bm.faces.new((r0[iu], r0[inext], r1[inext], r1[iu]))
            f.material_index = mat_idx
            f.smooth = True
            set_uv(f)


def add_turbolaser_turret(bm, uv, pos, yaw_deg=0.0, scale=1.0):
    """Build a film-reference twin-barrel First Order heavy turbolaser turret."""
    xf_t = (
        Matrix.Translation(pos)
        @ Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        @ Matrix.Scale(scale, 4)
    )
    # 32-seg stepped armored barbette pedestal + slewing gear ring
    add_lathe(
        bm, uv,
        [(7.6, 0.0), (7.1, 2.0), (6.3, 2.5), (6.3, 3.6), (5.7, 4.1)],
        segs=32, mat_idx=MAT_ARMOR, xform=xf_t, cap_bot=False, cap_top=True, u_rep=3.0,
    )
    add_lathe(
        bm, uv,
        [(6.5, 2.6), (6.5, 3.45)],
        segs=32, mat_idx=MAT_MACH, xform=xf_t, cap_bot=False, cap_top=False, u_rep=4.0,
    )
    # Faceted First Order trapezoidal casemate hood
    add_tapered_box(
        bm, uv, (10.6, 13.0), (7.6, 9.6), 3.9, 10.2,
        xf_t, mat_idx=MAT_ARMOR, bevel_w=0.36, segs=2, uv_scale=0.045,
    )
    # Rear counter-weight power pack bustle + glowing crimson heat vent
    add_tapered_box(
        bm, uv, (8.2, 4.8), (6.8, 3.6), 4.3, 9.3,
        xf_t @ Matrix.Translation((0.0, 6.4, 0.0)), mat_idx=MAT_MACH, bevel_w=0.22,
    )
    add_beveled_box(
        bm, uv, (5.4, 0.55, 1.65), xf_t @ Matrix.Translation((0.0, 8.6, 6.8)),
        mat_idx=MAT_RED, bevel_w=0.05, uv_scale=0.14,
    )
    # Flanking angled armored cheek plates
    for sx in (-1.0, 1.0):
        add_beveled_box(
            bm, uv, (1.35, 8.4, 4.2),
            xf_t @ Matrix.Translation((sx * 4.9, -0.7, 6.6))
            @ Matrix.Rotation(math.radians(sx * 14.0), 4, "Y"),
            mat_idx=MAT_ARMOR, bevel_w=0.18,
        )
    # Dorsal optical rangefinder cupola + crimson targeting slit
    add_tapered_box(
        bm, uv, (3.2, 4.0), (2.2, 2.8), 10.0, 11.8,
        xf_t @ Matrix.Translation((1.8, 0.6, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.14,
    )
    add_beveled_box(
        bm, uv, (1.7, 0.42, 0.52), xf_t @ Matrix.Translation((1.8, -1.0, 10.9)),
        mat_idx=MAT_RED, bevel_w=0.03,
    )
    # Recessed twin elevation gun-mantlet shroud facing -Y
    add_beveled_box(
        bm, uv, (6.0, 3.2, 3.6), xf_t @ Matrix.Translation((0.0, -5.6, 7.0)),
        mat_idx=MAT_MACH, bevel_w=0.16,
    )
    # Twin 28-seg elevated heavy turbolaser barrels + recoil jackets + cooling rings
    for sx in (-1.85, 1.85):
        p0 = xf_t @ Vector((sx, -5.0, 7.2))
        p1 = xf_t @ Vector((sx, -20.5, 11.4))
        add_tube_between(bm, uv, p0, p1, 0.92 * scale, 0.48 * scale, segs=28, mat_idx=MAT_MACH, uv_scale=0.08)
        add_tube_between(
            bm, uv, p0.lerp(p1, 0.04), p0.lerp(p1, 0.42),
            1.32 * scale, 1.18 * scale, segs=28, mat_idx=MAT_ARMOR, uv_scale=0.07,
        )
        for ft in (0.48, 0.56, 0.64):
            add_tube_between(
                bm, uv, p0.lerp(p1, ft), p0.lerp(p1, ft + 0.04),
                0.94 * scale, 0.94 * scale, segs=24, mat_idx=MAT_ARMOR,
            )
        add_tube_between(
            bm, uv, p0.lerp(p1, 0.88), p1, 0.74 * scale, 0.62 * scale, segs=24, mat_idx=MAT_ARMOR
        )
        add_tube_between(
            bm, uv, p0.lerp(p1, 0.94), p1 + (p1 - p0).normalized() * (0.25 * scale),
            0.38 * scale, 0.34 * scale, segs=24, mat_idx=MAT_RED,
        )


def add_recessed_radar_pod(bm, uv, center, facing_dir_y=-1.0, scale=1.0, tilt_x_deg=0.0):
    """Build a beveled First Order recessed radar/sensor pod with 28-seg dish & feed horn."""
    rot_z = 0.0 if facing_dir_y < 0.0 else 180.0
    xf = (
        Matrix.Translation(center)
        @ Matrix.Rotation(math.radians(rot_z), 4, "Z")
        @ Matrix.Rotation(math.radians(tilt_x_deg), 4, "X")
        @ Matrix.Scale(scale, 4)
    )
    # Outer beveled trapezoidal armored cowling shell
    add_tapered_box(
        bm, uv, (9.4, 7.2), (7.6, 5.8), -4.2, 4.2,
        xf, mat_idx=MAT_ARMOR, bevel_w=0.38, segs=2, uv_scale=0.04,
    )
    # Recessed dark equipment bay backing
    add_beveled_box(
        bm, uv, (6.8, 2.0, 5.8), xf @ Matrix.Translation((0.0, -2.6, 0.0)),
        mat_idx=MAT_MACH, bevel_w=0.14,
    )
    # Flanking armored blast cowling cheeks
    for sx in (-1.0, 1.0):
        add_beveled_box(
            bm, uv, (1.2, 4.4, 6.8), xf @ Matrix.Translation((sx * 3.8, -2.8, 0.0)),
            mat_idx=MAT_ARMOR, bevel_w=0.18,
        )
    # Upper visor lip + glowing crimson telemetry bar
    add_beveled_box(
        bm, uv, (8.6, 3.8, 1.0), xf @ Matrix.Translation((0.0, -3.2, 3.6)),
        mat_idx=MAT_ARMOR, bevel_w=0.15,
    )
    add_beveled_box(
        bm, uv, (5.6, 0.45, 0.55), xf @ Matrix.Translation((0.0, -3.7, 2.75)),
        mat_idx=MAT_RED, bevel_w=0.04, uv_scale=0.14,
    )
    # 28-seg lathed parabolic armored radar dish facing -Y
    xf_dish = xf @ Matrix.Translation((0.0, -3.2, -0.3)) @ Matrix.Rotation(math.radians(90.0), 4, "X")
    add_lathe(
        bm, uv,
        [(0.6, 0.0), (1.4, 0.35), (2.75, 1.15), (2.95, 1.45), (2.65, 1.55), (1.2, 0.55), (0.55, 0.25)],
        segs=28, mat_idx=MAT_MACH, xform=xf_dish, cap_bot=True, cap_top=False, u_rep=2.0,
    )
    # Precision central feed horn + emitter tip + 3 tripod support struts
    p_hub = xf @ Vector((0.0, -3.5, -0.3))
    p_tip = xf @ Vector((0.0, -6.2, -0.3))
    add_tube_between(bm, uv, p_hub, p_tip, 0.42 * scale, 0.14 * scale, segs=24, mat_idx=MAT_ARMOR)
    add_tube_between(
        bm, uv, p_tip, xf @ Vector((0.0, -6.65, -0.3)), 0.22 * scale, 0.06 * scale, segs=24, mat_idx=MAT_WHITE
    )
    for k in range(3):
        ang = math.radians(k * 120.0 + 30.0)
        p_rim = xf @ Vector((2.4 * math.cos(ang), -4.5, -0.3 + 2.4 * math.sin(ang)))
        add_beam_between(bm, uv, p_rim, p_tip, 0.16 * scale, 0.16 * scale, mat_idx=MAT_MACH, bevel_w=0.02)


def finalize_mesh_obj(name, bm, mats, split_angle_deg=34.0):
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


def inspect_glb_file(glb_path):
    with open(glb_path, "rb") as f:
        f.read(12)
        jlen, _ = struct.unpack("<II", f.read(8))
        gltf = json.loads(f.read(jlen).decode("utf-8"))
    accessors = gltf.get("accessors", [])
    meshes = gltf.get("meshes", [])
    images = gltf.get("images", [])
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
    size_kb = os.path.getsize(glb_path) / 1024.0
    return {
        "name": os.path.basename(glb_path),
        "path": glb_path,
        "meshes": len(meshes),
        "primitives": sum(len(m.get("primitives", [])) for m in meshes),
        "tris": total_tris,
        "images": len(images),
        "size_kb": round(size_kb, 1),
        "bbox_min": [round(v, 3) for v in gmin],
        "bbox_max": [round(v, 3) for v in gmax],
        "bbox_size": [round(gmax[k] - gmin[k], 3) for k in range(3)],
    }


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
    stats = inspect_glb_file(out_glb)
    print(
        f"EXPORTED {stats['name']}: tris={stats['tris']:,}, imgs={stats['images']}, "
        f"size={stats['size_kb'] / 1024.0:.2f} MB, glTF_min={stats['bbox_min']}, "
        f"glTF_max={stats['bbox_max']}, ext={stats['bbox_size']}"
    )
    return stats


# ===========================================================================
# 4. ASSET 1: STARKILLER EQUATORIAL TRENCH WALL BASTION (~180m x 85m x 42m)
# ===========================================================================

def build_starkiller_trench_wall(tp):
    """Build starkiller_trench_wall_aaa.glb.
    Blender coords (glTF Y-up swaps Z->Y, -Y->+Z):
      X: -90.0 .. +90.0m  (180.0m length along trench)
      Y: -21.0 .. +21.0m  (42.0m depth; trench face looks toward -Y -> glTF +Z)
      Z:  -5.0 .. +80.0m  (85.0m total height; -5..0m foundation skirt)
    """
    clear_scene()
    mats = create_kit_materials(tp, "SKWall")
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    Z_MIN = -5.0
    Z_DECK = 68.0

    # --- A. STEPPED CLIFF-RETAINING WALL MASSING (X=-90..+90, Y=-17.5..+20) ---
    # 1. Lower brutalist concrete glacis foundation plinth (Z = -5 .. +16.5m)
    add_tapered_box(
        bm, uv, (180.0, 36.5), (179.0, 31.5), Z_MIN, 16.5,
        Matrix.Translation((0.0, 1.5, 0.0)), mat_idx=MAT_CONC,
        bevel_w=0.65, segs=2, uv_scale=0.018, top_offset_xy=(0.0, 2.2),
    )
    # Lower beveled gunmetal armor splash trim apron along glacis shoulder (Z = 12.5 .. 16.8m)
    add_tapered_box(
        bm, uv, (178.0, 3.6), (177.5, 2.6), 12.2, 16.8,
        Matrix.Translation((0.0, -13.2, 0.0)), mat_idx=MAT_ARMOR,
        bevel_w=0.28, segs=1, uv_scale=0.025, top_offset_xy=(0.0, 0.6),
    )
    # 2. Recessed mid-height industrial core bulkhead backing the 6 alcoves (Z = 15.5 .. 48.0m)
    add_tapered_box(
        bm, uv, (176.0, 25.0), (175.0, 23.0), 15.5, 48.0,
        Matrix.Translation((0.0, 7.0, 0.0)), mat_idx=MAT_ARMOR,
        bevel_w=0.55, segs=1, uv_scale=0.020, top_offset_xy=(0.0, 0.8),
    )
    # 3. Overhanging Upper Armored Bastion Brow & Observation Gallery (Z = 47.0 .. 68.0m)
    # Lower angled cantilevered soffit skirt (Z = 47.0 .. 52.5m)
    add_tapered_box(
        bm, uv, (178.0, 24.5), (179.5, 32.5), 47.0, 52.5,
        Matrix.Translation((0.0, 6.2, 0.0)), mat_idx=MAT_CONC,
        bevel_w=0.50, segs=2, uv_scale=0.020, top_offset_xy=(0.0, -3.6),
    )
    # Upper overhanging bastion casemate fascia (Z = 52.0 .. 68.0m)
    add_tapered_box(
        bm, uv, (179.5, 32.5), (178.0, 30.0), 52.0, Z_DECK,
        Matrix.Translation((0.0, 2.6, 0.0)), mat_idx=MAT_ARMOR,
        bevel_w=0.60, segs=2, uv_scale=0.020, top_offset_xy=(0.0, 1.0),
    )
    # Heavy armored cornice belt framing top rim of trench wall (Z = 66.2 .. 68.4m)
    add_beveled_box(
        bm, uv, (180.0, 4.2, 2.2), Matrix.Translation((0.0, -12.6, 67.3)),
        mat_idx=MAT_ARMOR, bevel_w=0.28, segs=2, uv_scale=0.025,
    )

    # Rear cliff-retaining concrete anchor buttresses (Y = +15..+21m)
    for rbx in (-74.0, -44.0, -15.0, 15.0, 44.0, 74.0):
        add_tapered_box(
            bm, uv, (9.5, 10.5), (6.5, 5.5), Z_MIN, 64.0,
            Matrix.Translation((rbx, 15.8, 0.0)), mat_idx=MAT_CONC,
            bevel_w=0.40, segs=1, uv_scale=0.020, top_offset_xy=(0.0, -1.5),
        )

    # --- B. 7 MASSIVE SLANTED CONCRETE RIBS / BUTTRESSES ---
    rib_xs = [-83.0, -55.33, -27.67, 0.0, 27.67, 55.33, 83.0]
    for r_idx, rx in enumerate(rib_xs):
        is_center = (r_idx == 3)
        is_end = (r_idx == 0 or r_idx == 6)
        w_bot = 12.2 if is_center else (9.6 if is_end else 8.2)
        w_top = 8.8 if is_center else (7.0 if is_end else 5.8)

        # Monolithic slanted ferrocrete buttress rib rising from -5m to parapet crown 69.5m
        add_tapered_box(
            bm, uv, (w_bot, 17.5), (w_top, 10.2), Z_MIN, 69.4,
            Matrix.Translation((rx, -12.2, 0.0)), mat_idx=MAT_CONC,
            bevel_w=0.45, segs=2, uv_scale=0.020, top_offset_xy=(0.0, 4.4),
        )
        # Stepped armored rib spine cladding bolted to front slope
        add_tapered_box(
            bm, uv, (w_bot * 0.62, 5.2), (w_top * 0.56, 3.0), 4.0, 67.5,
            Matrix.Translation((rx, -18.0, 0.0)), mat_idx=MAT_ARMOR,
            bevel_w=0.25, segs=2, uv_scale=0.028, top_offset_xy=(0.0, 5.8),
        )
        # Base glacis armored toe-anchor wedge
        add_tapered_box(
            bm, uv, (w_bot * 1.18, 8.5), (w_bot * 0.92, 4.5), Z_MIN, 13.5,
            Matrix.Translation((rx, -16.6, 0.0)), mat_idx=MAT_CONC,
            bevel_w=0.35, segs=1, uv_scale=0.022, top_offset_xy=(0.0, 2.0),
        )
        # Upper cantilevered knee bracket gripping overhanging bastion brow (Z = 45..54m)
        add_tapered_box(
            bm, uv, (w_top * 0.84, 5.0), (w_top * 0.94, 8.6), 44.5, 53.5,
            Matrix.Translation((rx, -12.8, 0.0)), mat_idx=MAT_ARMOR,
            bevel_w=0.24, segs=1, uv_scale=0.028, top_offset_xy=(0.0, -1.2),
        )
        # Recessed vertical crimson tactical marker strip embedded in rib front spine
        add_beveled_box(
            bm, uv, (1.15 if is_center else 0.82, 0.65, 22.0),
            Matrix.Translation((rx, -17.6, 32.0)) @ Matrix.Rotation(math.radians(-6.4), 4, "X"),
            mat_idx=MAT_RED, bevel_w=0.08, uv_scale=0.10,
        )
        # Protective beveled armored rib collar fins straddling the crimson light strip
        for fz in (20.5, 32.0, 43.5):
            fy = -18.8 + (fz - 20.0) * 0.11
            add_beveled_box(
                bm, uv, (w_top * 0.78, 2.2, 1.4),
                Matrix.Translation((rx, fy, fz)), mat_idx=MAT_MACH, bevel_w=0.14,
            )

    # --- C. 6 RECESSED ARMOR ALCOVES: HEAT EXCHANGERS, COOLANT PIPES & WINDOWS ---
    bay_centers = [-69.17, -41.50, -13.83, 13.83, 41.50, 69.17]

    # 3 Massive Continuous 24-seg Horizontal Cryogenic Coolant Pipes spanning wall gallery
    trunk_specs = [
        (21.2, -9.2, 1.42),
        (28.0, -8.5, 1.78),
        (34.8, -7.8, 1.32),
    ]
    for pz, py_p, prad in trunk_specs:
        add_tube_between(
            bm, uv, (-87.5, py_p, pz), (87.5, py_p, pz),
            prad, prad, segs=24, mat_idx=MAT_MACH, uv_scale=0.045,
        )
        # Bolted 24-seg pipe expansion flanges & wall-penetration collars
        for fx in range(-80, 84, 10):
            xf_fl = Matrix.Translation((float(fx), py_p, pz)) @ Matrix.Rotation(math.radians(90.0), 4, "Y")
            add_lathe(
                bm, uv,
                [(prad * 1.02, -0.75), (prad * 1.32, -0.52), (prad * 1.32, 0.52), (prad * 1.02, 0.75)],
                segs=24, mat_idx=MAT_ARMOR, xform=xf_fl, cap_bot=False, cap_top=False,
            )

    # Mid-height cantilevered maintenance catwalk & safety railing across all 6 bays
    add_beveled_box(
        bm, uv, (172.0, 3.6, 0.85), Matrix.Translation((0.0, -12.6, 16.9)),
        mat_idx=MAT_MACH, bevel_w=0.10, uv_scale=0.045,
    )
    add_beam_between(
        bm, uv, (-84.0, -14.2, 18.8), (84.0, -14.2, 18.8),
        0.24, 0.24, mat_idx=MAT_ARMOR, bevel_w=0.04,
    )
    for sx_st in range(-82, 84, 6):
        add_beam_between(
            bm, uv, (float(sx_st), -14.2, 17.0), (float(sx_st), -14.2, 19.0),
            0.22, 0.22, mat_idx=MAT_ARMOR, bevel_w=0.03,
        )
        # Diagonal under-catwalk support knee strut every 12m
        if (sx_st + 82) % 12 == 0:
            add_beam_between(
                bm, uv, (float(sx_st), -10.8, 13.8), (float(sx_st), -14.0, 16.8),
                0.35, 0.35, mat_idx=MAT_MACH, bevel_w=0.05,
            )

    # Populate each of the 6 deep recessed armor alcoves
    for b_idx, bcx in enumerate(bay_centers):
        # 1. Stepped chamfered alcove surround bulkhead frame (Z = 18..46m)
        add_beveled_box(
            bm, uv, (19.6, 2.8, 27.5), Matrix.Translation((bcx, -5.8, 32.0)),
            mat_idx=MAT_MACH, bevel_w=0.24, uv_scale=0.03,
        )
        # Deep recessed armored baffle ribs flanking heat-exchanger grille
        for sx in (-1.0, 1.0):
            add_beveled_box(
                bm, uv, (1.4, 4.0, 26.0), Matrix.Translation((bcx + sx * 9.0, -7.2, 32.0)),
                mat_idx=MAT_ARMOR, bevel_w=0.18,
            )
        # 2. Multi-slat Armored Heat-Exchanger Louver Grille Bank (8 angled beveled blades!)
        for li in range(8):
            lz = 19.6 + li * 2.55
            add_beveled_box(
                bm, uv, (15.8, 1.9, 0.68),
                Matrix.Translation((bcx, -7.2, lz)) @ Matrix.Rotation(math.radians(24.0), 4, "X"),
                mat_idx=MAT_ARMOR, bevel_w=0.08, uv_scale=0.04,
            )
        # Central vertical blast mullion splitting the radiator grille
        add_beveled_box(
            bm, uv, (1.2, 2.6, 21.5), Matrix.Translation((bcx, -7.6, 29.0)),
            mat_idx=MAT_ARMOR, bevel_w=0.14,
        )
        # Recessed thermal exhaust crimson glow behind lower exchanger bay
        add_beveled_box(
            bm, uv, (14.2, 0.5, 2.0), Matrix.Translation((bcx, -6.9, 20.6)),
            mat_idx=MAT_RED, bevel_w=0.04, uv_scale=0.10,
        )
        # 3. Curved 24-seg Heavy Coolant Feeder Riser arcing from main manifold into glacis
        add_curved_pipe(
            bm, uv,
            [
                (bcx - 5.2, -8.5, 28.0),
                (bcx - 5.2, -11.8, 25.0),
                (bcx - 5.2, -13.2, 16.5),
                (bcx - 5.2, -14.8, 7.5),
                (bcx - 5.2, -16.0, 0.0),
            ],
            0.96, segs=24, mat_idx=MAT_MACH, uv_scale=0.045,
        )
        # Bolted valve collar on vertical riser
        add_lathe(
            bm, uv,
            [(1.0, 11.8), (1.38, 12.1), (1.38, 13.5), (1.0, 13.8)],
            segs=24, mat_idx=MAT_ARMOR, xform=Matrix.Translation((bcx - 5.2, -13.9, 0.0)),
            cap_bot=False, cap_top=False,
        )
        # 4. High-pressure 24-seg Vertical Cryogenic Accumulator Cylinder + Cross-Tie Pipe
        add_lathe(
            bm, uv,
            [(0.4, 17.5), (1.65, 18.6), (1.88, 19.5), (1.88, 37.8), (1.55, 39.0), (0.4, 39.8)],
            segs=24, mat_idx=MAT_ARMOR, xform=Matrix.Translation((bcx + 5.6, -8.2, 0.0)),
            cap_bot=True, cap_top=True,
        )
        add_tube_between(
            bm, uv, (bcx + 5.6, -8.2, 28.0), (bcx - 5.2, -8.5, 28.0),
            0.62, 0.62, segs=24, mat_idx=MAT_MACH,
        )
        # 5. Mid-Alcove Glowing Horizontal White Command/Control Observation Slit (Z = 41..45m)
        add_beveled_box(
            bm, uv, (15.6, 2.2, 4.2), Matrix.Translation((bcx, -7.8, 43.0)),
            mat_idx=MAT_ARMOR, bevel_w=0.20,
        )
        add_beveled_box(
            bm, uv, (13.6, 0.6, 2.0), Matrix.Translation((bcx, -8.8, 43.0)),
            mat_idx=MAT_WHITE, bevel_w=0.05, uv_scale=0.09,
        )
        # Slanted armored eyebrow visor hood + vertical mullions over mid-alcove window
        add_beveled_box(
            bm, uv, (16.4, 2.6, 0.85),
            Matrix.Translation((bcx, -9.2, 45.2)) @ Matrix.Rotation(math.radians(-12.0), 4, "X"),
            mat_idx=MAT_ARMOR, bevel_w=0.12,
        )
        for mx in (-4.4, 0.0, 4.4):
            add_beveled_box(
                bm, uv, (0.55, 1.1, 2.3), Matrix.Translation((bcx + mx, -8.9, 43.0)),
                mat_idx=MAT_MACH, bevel_w=0.05,
            )

        # 6. OVERHANGING UPPER BASTION BROW: GLOWING HORIZONTAL WHITE & RED OBSERVATION SLITS!
        # Lower overhanging cornice glowing crimson flight-corridor guidance bar (Z = 50.8m)
        add_beveled_box(
            bm, uv, (18.4, 1.1, 1.65), Matrix.Translation((bcx, -13.6, 51.0)),
            mat_idx=MAT_RED, bevel_w=0.08, uv_scale=0.08,
        )
        add_beveled_box(
            bm, uv, (19.6, 2.2, 0.85), Matrix.Translation((bcx, -14.2, 52.2)),
            mat_idx=MAT_ARMOR, bevel_w=0.12,
        )
        # Main Panoramic Glowing Horizontal White/Red First Order Observation Slit Gallery (Z = 56..63.5m)
        win_mat = MAT_WHITE if (b_idx % 2 == 0 or b_idx in (2, 3)) else MAT_RED
        # Recessed armored window bunker frame
        add_tapered_box(
            bm, uv, (19.4, 3.6), (18.6, 2.8), 55.2, 64.2,
            Matrix.Translation((bcx, -13.4, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.22,
        )
        # Recessed horizontal glowing viewport slit
        add_beveled_box(
            bm, uv, (16.6, 0.8, 3.0), Matrix.Translation((bcx, -14.8, 59.6)),
            mat_idx=win_mat, bevel_w=0.06, uv_scale=0.075,
        )
        # Heavy angled First Order armored visor brow overhanging the observation slit
        add_tapered_box(
            bm, uv, (20.2, 4.4), (19.6, 3.0), 62.6, 65.4,
            Matrix.Translation((bcx, -14.6, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.24,
            top_offset_xy=(0.0, 0.6),
        )
        # Angled vertical blast mullions across panoramic observation slit
        for mx in (-5.6, -1.9, 1.9, 5.6):
            add_beveled_box(
                bm, uv, (0.68, 1.4, 3.4),
                Matrix.Translation((bcx + mx, -14.9, 59.6)) @ Matrix.Rotation(math.radians(-10.0), 4, "X"),
                mat_idx=MAT_MACH, bevel_w=0.06,
            )
        # Secondary thin crimson alert slit above every white gallery (or white above red)
        sub_mat = MAT_RED if win_mat == MAT_WHITE else MAT_WHITE
        add_beveled_box(
            bm, uv, (14.4, 0.6, 0.95), Matrix.Translation((bcx, -14.5, 55.8)),
            mat_idx=sub_mat, bevel_w=0.04, uv_scale=0.10,
        )
        # Lower glacis runway warning beacon strip (Z = 10.6m)
        add_beveled_box(
            bm, uv, (15.5, 0.85, 1.45),
            Matrix.Translation((bcx, -14.8, 10.6)) @ Matrix.Rotation(math.radians(-14.0), 4, "X"),
            mat_idx=MAT_RED, bevel_w=0.06, uv_scale=0.09,
        )

    # --- D. ARMORED TURBOLASER PARAPET DECK ON TOP (Z = 68.0 .. 80.0m) ---
    # Armored deck plating floor slab
    add_beveled_box(
        bm, uv, (179.0, 26.0, 1.4), Matrix.Translation((0.0, 0.2, 67.8)),
        mat_idx=MAT_ARMOR, bevel_w=0.22, uv_scale=0.022,
    )
    # Crenellated First Order beveled blast parapet merlons along trench rim (Y = -11.5m)
    merlon_xs = [-76.0, -62.0, -41.5, -20.5, 20.5, 41.5, 62.0, 76.0]
    for mpx in merlon_xs:
        add_tapered_box(
            bm, uv, (11.2, 4.4), (9.6, 2.8), Z_DECK, 72.4,
            Matrix.Translation((mpx, -11.2, 0.0)), mat_idx=MAT_ARMOR,
            bevel_w=0.24, segs=2, uv_scale=0.03, top_offset_xy=(0.0, 0.4),
        )
        # Rear armored blast-shield reinforcement ribs
        add_beveled_box(
            bm, uv, (1.4, 2.6, 3.6), Matrix.Translation((mpx, -9.0, 69.8)),
            mat_idx=MAT_CONC, bevel_w=0.12,
        )

    # HERO Central Monumental Twin-Barrel Heavy Turbolaser Turret (Z = 68.0 .. 80.0m)
    add_tapered_box(
        bm, uv, (24.0, 20.0), (21.0, 17.5), 67.5, 70.0,
        Matrix.Translation((0.0, -2.2, 0.0)), mat_idx=MAT_CONC, bevel_w=0.35, segs=2,
    )
    add_turbolaser_turret(bm, uv, Vector((0.0, -2.5, 69.8)), yaw_deg=-12.0, scale=0.86)

    # Flanking Twin Point-Defense Anti-Starfighter Turbolaser Emplacements (X = +-55.33m)
    add_turbolaser_turret(bm, uv, Vector((-55.33, -3.2, 68.2)), yaw_deg=18.0, scale=0.66)
    add_turbolaser_turret(bm, uv, Vector((55.33, -3.2, 68.2)), yaw_deg=-22.0, scale=0.66)

    # Armored Fire-Control Observation Bunkers & Radar Arrays (X = +-27.67m)
    for sx in (-1.0, 1.0):
        bx = sx * 27.67
        add_tapered_box(
            bm, uv, (14.0, 11.5), (11.2, 8.8), Z_DECK, 75.2,
            Matrix.Translation((bx, -1.5, 0.0)), mat_idx=MAT_CONC,
            bevel_w=0.32, segs=2, uv_scale=0.03,
        )
        # Armored sloping command roof cap + glowing white observation slit
        add_tapered_box(
            bm, uv, (11.8, 9.6), (9.8, 7.6), 74.6, 76.2,
            Matrix.Translation((bx, -1.5, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.20,
        )
        add_beveled_box(
            bm, uv, (8.2, 0.65, 1.55), Matrix.Translation((bx, -6.2, 72.4)),
            mat_idx=MAT_WHITE, bevel_w=0.05, uv_scale=0.10,
        )
        if sx > 0.0:
            # Starboard parabolic tracking radar dish (28-seg) on turret yoke
            add_lathe(
                bm, uv, [(1.6, 76.0), (1.3, 77.6)], segs=24, mat_idx=MAT_MACH,
                xform=Matrix.Translation((bx, -1.5, 0.0)),
            )
            xf_rad = (
                Matrix.Translation((bx, -2.0, 78.0))
                @ Matrix.Rotation(math.radians(70.0), 4, "X")
                @ Matrix.Rotation(math.radians(-18.0), 4, "Z")
            )
            add_lathe(
                bm, uv,
                [(0.5, 0.0), (2.2, 0.45), (3.4, 1.35), (3.1, 1.48), (0.6, 0.30)],
                segs=28, mat_idx=MAT_MACH, xform=xf_rad, cap_bot=True, cap_top=False,
            )
        else:
            # Port stepped comms/sensor pylon mast + dipole crossbars + crimson beacon
            add_tube_between(
                bm, uv, (bx, -1.2, 76.0), (bx, -1.2, 80.0), 0.72, 0.24, segs=24, mat_idx=MAT_MACH
            )
            add_beveled_box(
                bm, uv, (5.2, 0.55, 1.25), Matrix.Translation((bx, -1.8, 78.4)),
                mat_idx=MAT_ARMOR, bevel_w=0.08,
            )
            add_beveled_box(
                bm, uv, (0.75, 0.75, 0.65), Matrix.Translation((bx, -1.2, 79.8)),
                mat_idx=MAT_RED, bevel_w=0.05,
            )

    # --- E. SNOW-DRAPED UPPER CLIFF OVERHANG & SCULPTED SNOW DRIFTS ---
    # Dark glacial Ilum slate rock ridge forming upper cliff back-wall overhang (Y = +9..+21m)
    cliff_rocks = [
        ((-66.0, 14.2, 70.5), (24.0, 7.2, 6.2), (6, -5, 4), 8101),
        ((-22.0, 14.8, 71.2), (26.0, 6.8, 6.8), (5, 4, -3), 8113),
        ((24.0,  14.6, 71.0), (25.0, 6.8, 6.6), (7, -4, 5), 8129),
        ((66.0,  14.0, 70.4), (24.0, 7.0, 6.0), (6, 5, -4), 8147),
        # Lower cliff rock talus shoulders anchoring the back corners
        ((-78.0, 17.5, 22.0), (12.0, 4.2, 25.0), (4, -8, 6), 8161),
        ((78.0,  17.5, 22.0), (12.0, 4.2, 25.0), (4, 8, -6), 8179),
    ]
    for cpos, rads, tilt, rseed in cliff_rocks:
        add_sculpted_organic_slab(
            bm, uv, cpos, rads, mat_idx=MAT_ROCK, segs_u=24, segs_v=12,
            seed=rseed, uv_scale=0.038, tilt_deg=tilt, z_floor=Z_MIN, rough_amp=1.25,
            flat_bottom=False,
        )

    # Heavy wind-sculpted Ilum Snow Cliff Overhang Cornices draping over the upper cliff & parapet!
    snow_cornices = [
        # Massive overhanging snow cliff crest along the upper rear ridge (spilling forward!)
        ((-68.0, 11.4, 74.8), (23.0, 8.8, 4.4), (10, -4, 3), 8201, 68.0),
        ((-26.0, 12.2, 75.6), (25.0, 8.6, 4.6), (9, 3, -4), 8219, 68.0),
        ((26.0,  12.0, 75.5), (25.0, 8.6, 4.5), (10, -3, 4), 8237, 68.0),
        ((68.0,  11.4, 74.6), (23.0, 8.8, 4.3), (9, 4, -3), 8253, 68.0),
        # Dramatic snowdrifts & overhanging snow lips along front parapet rim between turrets
        ((-70.0, -8.5, 69.0), (14.0, 5.2, 2.2), (8, -3, 5), 8271, 67.8),
        ((-41.5, -7.8, 69.2), (12.5, 5.4, 2.4), (7, 4, -3), 8291, 67.8),
        ((-14.0, -9.2, 68.9), (10.5, 4.4, 1.9), (9, -2, 2), 8311, 67.8),
        ((14.0,  -9.2, 68.9), (10.5, 4.4, 1.9), (8, 3, -3), 8329, 67.8),
        ((41.5,  -7.8, 69.2), (12.5, 5.4, 2.4), (7, -4, 4), 8353, 67.8),
        ((70.0,  -8.5, 69.0), (14.0, 5.2, 2.2), (8, 3, -5), 8377, 67.8),
        # Drifted snow pillows on lower glacis ledges & buttress shoulders
        ((-69.0, -14.8, 16.4), (9.5, 2.8, 1.4), (12, 2, -4), 8401, 15.6),
        ((-13.8, -14.8, 16.4), (9.0, 2.6, 1.3), (11, -3, 3), 8419, 15.6),
        ((13.8,  -14.8, 16.4), (9.0, 2.6, 1.3), (11, 3, -3), 8437, 15.6),
        ((69.0,  -14.8, 16.4), (9.5, 2.8, 1.4), (12, -2, 4), 8461, 15.6),
    ]
    for cpos, rads, tilt, sseed, zfl in snow_cornices:
        add_sculpted_organic_slab(
            bm, uv, cpos, rads, mat_idx=MAT_SNOW, segs_u=24, segs_v=12,
            seed=sseed, uv_scale=0.045, tilt_deg=tilt, z_floor=zfl, rough_amp=0.82,
            flat_bottom=True,
        )

    # Clamp extreme stray organic rock/snow verts cleanly inside ~180m x 85m x 42m envelope
    for v in bm.verts:
        v.co.x = max(-90.0, min(90.0, v.co.x))
        v.co.y = max(-21.0, min(21.0, v.co.y))
        v.co.z = max(Z_MIN, min(80.0, v.co.z))

    obj = finalize_mesh_obj("Starkiller_Trench_Wall_AAA", bm, mats, split_angle_deg=34.0)
    return export_glb_and_inspect(obj, OUT_WALL_GLB)


# ===========================================================================
# 5. ASSET 2: STARKILLER OVERHEAD FLY-THROUGH GANTRY BRIDGE (~440m x 38m deck)
# ===========================================================================

def _keel_z_at_x(x):
    """Subtle brutalist faceted arch camber on underside keel:
    85.0m at |X|=174m rising cleanly to 87.6m at mid-span X=0.0m!
    Guarantees >= 85.0m clear fly-through height underneath!
    """
    t = min(1.0, abs(x) / 176.0)
    return 87.6 - 2.6 * (t * t)


def build_starkiller_trench_bridge(tp):
    """Build sk_trench_bridge_aaa.glb.
    Blender coords (glTF Y-up swaps Z->Y, -Y->+Z):
      X: -220.0 .. +220.0m  (440.0m exact cliff-to-cliff span across 420m trench!)
      Y:  -19.0 ..  +19.0m  (38.0m upper transport deck width; piers flare to +-22m at footing)
      Z:   -5.0 .. +134.0m  (-5..0m anchor skirt; 0..85m clear archway; 85..113m = 28m truss depth;
                             113..133m overhead conduit arches & gatehouse towers)
    """
    clear_scene()
    mats = create_kit_materials(tp, "SKBridge")
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    Z_MIN = -5.0
    Z_DECK = 113.0
    PIER_IN = 181.0   # Clear pier-to-pier horizontal span = 362.0m!

    # --- A. MASSIVE ANCHORED CLIFF ABUTMENT PIERS AT BOTH ENDS (X = +-181..220m) ---
    for sx in (-1.0, 1.0):
        # 1. Deep stepped ferrocrete pier foundation plinth (Z = -5.0 .. +28.0m)
        add_tapered_box(
            bm, uv, (39.0, 44.0), (36.0, 40.5), Z_MIN, 28.0,
            Matrix.Translation((sx * 200.5, 0.0, 0.0)), mat_idx=MAT_CONC,
            bevel_w=0.75, segs=2, uv_scale=0.016, top_offset_xy=(sx * 1.2, 0.0),
        )
        # 2. Main monumental cliff abutment pier shaft (Z = 27.0 .. 113.0m, 95m+ drop!)
        add_tapered_box(
            bm, uv, (36.5, 40.5), (38.0, 38.0), 27.0, Z_DECK,
            Matrix.Translation((sx * 201.5, 0.0, 0.0)), mat_idx=MAT_CONC,
            bevel_w=0.70, segs=2, uv_scale=0.016, top_offset_xy=(-sx * 0.6, 0.0),
        )
        # 3. Sloped brutalist armored inner cliff-face rib pilasters facing the trench archway
        for sy in (-12.5, 0.0, 12.5):
            pw = 7.4 if sy == 0.0 else 6.0
            add_tapered_box(
                bm, uv, (7.6, pw), (4.6, pw * 0.78), Z_MIN, 82.0,
                Matrix.Translation((sx * (PIER_IN + 2.4), sy, 0.0)), mat_idx=MAT_ARMOR,
                bevel_w=0.35, segs=2, uv_scale=0.022, top_offset_xy=(sx * 1.4, 0.0),
            )
            # Vertical crimson clearance beacon strip along inner pier pilaster faces
            add_beveled_box(
                bm, uv, (0.75, 1.15, 36.0),
                Matrix.Translation((sx * (PIER_IN + 0.1), sy, 44.0)),
                mat_idx=MAT_RED, bevel_w=0.06, uv_scale=0.08,
            )

        # 4. Recessed observation & cooling louver bays on the inner pier face (Z = 28..74m)
        for sy in (-6.2, 6.2):
            add_beveled_box(
                bm, uv, (2.4, 8.0, 38.0),
                Matrix.Translation((sx * (PIER_IN + 3.2), sy, 50.0)),
                mat_idx=MAT_MACH, bevel_w=0.18,
            )
            for li in range(7):
                add_beveled_box(
                    bm, uv, (1.4, 7.0, 0.85),
                    Matrix.Translation((sx * (PIER_IN + 2.2), sy, 33.0 + li * 4.2))
                    @ Matrix.Rotation(math.radians(sx * 22.0), 4, "Y"),
                    mat_idx=MAT_ARMOR, bevel_w=0.08,
                )
            # Glowing white pier control room observation window facing into archway
            add_beveled_box(
                bm, uv, (0.85, 6.4, 2.2),
                Matrix.Translation((sx * (PIER_IN + 1.8), sy, 67.5)),
                mat_idx=MAT_WHITE, bevel_w=0.05, uv_scale=0.09,
            )

        # 5. Flanking armored stabilizer buttress fins on north/south faces of piers (Y = +-20m)
        for sy in (-1.0, 1.0):
            add_tapered_box(
                bm, uv, (18.0, 6.2), (12.0, 3.2), Z_MIN, 111.0,
                Matrix.Translation((sx * 202.0, sy * 20.4, 0.0)), mat_idx=MAT_ARMOR,
                bevel_w=0.35, segs=2, uv_scale=0.020, top_offset_xy=(0.0, -sy * 1.4),
            )
            # Heavy 24-seg vertical coolant/power riser pipes climbing each pier side!
            add_tube_between(
                bm, uv,
                (sx * 192.0, sy * 19.6, 2.0), (sx * 192.0, sy * 19.6, 112.0),
                1.35, 1.35, segs=24, mat_idx=MAT_MACH, uv_scale=0.04,
            )
            for fz in range(16, 108, 16):
                add_lathe(
                    bm, uv,
                    [(1.38, -0.65), (1.76, -0.45), (1.76, 0.45), (1.38, 0.65)],
                    segs=24, mat_idx=MAT_ARMOR,
                    xform=Matrix.Translation((sx * 192.0, sy * 19.6, float(fz))),
                    cap_bot=False, cap_top=False,
                )

        # 6. Massive Beveled Haunch Corbel Knees gripping span underside (keeps >=348m x 85m open!)
        for sy in (-15.5, 0.0, 15.5):
            kw = 5.4 if sy == 0.0 else 4.6
            add_beam_between(
                bm, uv,
                (sx * (PIER_IN + 1.0), sy, 77.5),
                (sx * 172.0, sy, 86.2),
                kw, 3.8, mat_idx=MAT_ARMOR, bevel_w=0.26, segs=2,
            )

        # 7. Sculpted Cliff-Anchor Glacial Rock & Snow Shoulders on outer pier flanks (|X|=208..220m)
        for sy in (-12.0, 12.0):
            add_sculpted_organic_slab(
                bm, uv, (sx * 214.0, sy, 44.0), (8.5, 11.0, 48.0),
                mat_idx=MAT_ROCK, segs_u=20, segs_v=12,
                seed=9101 + int((sx + 2) * 37 + (sy + 20) * 7),
                uv_scale=0.032, z_floor=Z_MIN, rough_amp=1.3, flat_bottom=False,
            )
        # Outer cliff snow cap spilling onto bridge abutment plaza
        add_sculpted_organic_slab(
            bm, uv, (sx * 213.5, 0.0, 114.2), (7.5, 18.0, 2.2),
            mat_idx=MAT_SNOW, segs_u=24, segs_v=10,
            seed=9155 + int((sx + 2) * 53), uv_scale=0.04, z_floor=112.8, rough_amp=0.65,
        )

        # 8. Twin Abutment Fortress Gatehouse Bastion Towers flanking bridge deck entrance (Z=113..134m)
        for sy in (-1.0, 1.0):
            gx = sx * 196.0
            gy = sy * 17.5
            add_tapered_box(
                bm, uv, (14.5, 7.6), (11.8, 5.8), Z_DECK, 132.5,
                Matrix.Translation((gx, gy, 0.0)), mat_idx=MAT_ARMOR,
                bevel_w=0.32, segs=2, uv_scale=0.025,
            )
            # Glowing white command watch-tower observation slits
            add_beveled_box(
                bm, uv, (0.65, 4.4, 2.0),
                Matrix.Translation((gx - sx * 6.4, gy, 126.5)),
                mat_idx=MAT_WHITE, bevel_w=0.05, uv_scale=0.10,
            )
            add_beveled_box(
                bm, uv, (8.4, 0.65, 1.8),
                Matrix.Translation((gx, gy + sy * 3.1, 126.5)),
                mat_idx=MAT_WHITE, bevel_w=0.05, uv_scale=0.10,
            )
            # Crown armor cornice + snow drift cap + crimson aviation beacon
            add_beveled_box(
                bm, uv, (12.8, 6.8, 1.5), Matrix.Translation((gx, gy, 132.6)),
                mat_idx=MAT_CONC, bevel_w=0.20,
            )
            add_beveled_box(
                bm, uv, (1.4, 1.4, 1.0), Matrix.Translation((gx, gy, 133.6)),
                mat_idx=MAT_RED, bevel_w=0.08,
            )
        # Heavy Armored Gatehouse Overhead Lintel Portal connecting the twin towers (Z=127..133m)
        add_beveled_box(
            bm, uv, (11.0, 39.0, 5.2), Matrix.Translation((sx * 196.0, 0.0, 130.0)),
            mat_idx=MAT_ARMOR, bevel_w=0.36, segs=2, uv_scale=0.025,
        )
        add_beveled_box(
            bm, uv, (0.8, 22.0, 1.3),
            Matrix.Translation((sx * 190.4, 0.0, 129.6)),
            mat_idx=MAT_RED, bevel_w=0.05, uv_scale=0.08,
        )

    # --- B. DRAMATIC 28m-DEEP BEVELED FIRST ORDER STRUCTURAL SPAN TRUSS (X=-181..+181m) ---
    n_bays = 16
    bay_xs = [-176.0 + i * (352.0 / n_bays) for i in range(n_bays + 1)]  # 22m exact bays!

    # 1. Twin Outer Deep Beveled Box-Chord Girders (Port Y=-16.6, Stbd Y=+16.6)
    for sy in (-1.0, 1.0):
        gy = sy * 16.4
        # Continuous top armored deck box chord (Z = 107.2 .. 113.0m) spanning pier to pier
        add_beveled_box(
            bm, uv, (366.0, 4.6, 5.8), Matrix.Translation((0.0, gy, 110.1)),
            mat_idx=MAT_ARMOR, bevel_w=0.38, segs=2, uv_scale=0.020,
        )
        # Beveled concrete architectural fascia belt along outer girder top
        add_beveled_box(
            bm, uv, (364.0, 1.8, 3.4), Matrix.Translation((0.0, sy * 18.4, 110.6)),
            mat_idx=MAT_CONC, bevel_w=0.24, segs=1, uv_scale=0.022,
        )
        # Segmented bottom arched box chord + beveled Warren/X structural truss webbing!
        for i in range(n_bays):
            x0, x1 = bay_xs[i], bay_xs[i + 1]
            xm = 0.5 * (x0 + x1)
            z0 = _keel_z_at_x(x0)
            z1 = _keel_z_at_x(x1)
            zm = _keel_z_at_x(xm)

            # Bottom heavy beveled box-chord segment (height 4.6m -> bottom at z0..z1 >= 85.0m!)
            add_beam_between(
                bm, uv, (x0, gy, z0 + 2.3), (x1, gy, z1 + 2.3),
                4.4, 4.6, mat_idx=MAT_ARMOR, bevel_w=0.34, segs=2, uv_scale=0.022,
            )
            # Heavy beveled diagonal First Order Warren-truss strut
            if i % 2 == 0:
                add_beam_between(
                    bm, uv, (x0, gy, z0 + 3.6), (x1, gy, 108.2),
                    2.6, 2.8, mat_idx=MAT_CONC, bevel_w=0.22, segs=1, uv_scale=0.024,
                )
                # Secondary counter-brace tension strut for dense AAA steel truss silhouette
                add_beam_between(
                    bm, uv, (x0, gy, 108.2), (x1, gy, z1 + 3.6),
                    1.35, 1.35, mat_idx=MAT_MACH, bevel_w=0.10,
                )
            else:
                add_beam_between(
                    bm, uv, (x0, gy, 108.2), (x1, gy, z1 + 3.6),
                    2.6, 2.8, mat_idx=MAT_CONC, bevel_w=0.22, segs=1, uv_scale=0.024,
                )
                add_beam_between(
                    bm, uv, (x0, gy, z0 + 3.6), (x1, gy, 108.2),
                    1.35, 1.35, mat_idx=MAT_MACH, bevel_w=0.10,
                )
            # Horizontal mid-truss stiffening stringer bar
            add_beam_between(
                bm, uv, (x0, gy, 97.8), (x1, gy, 97.8),
                1.6, 1.4, mat_idx=MAT_MACH, bevel_w=0.12,
            )
            # Glowing white telemetry observation slits recessed in upper girder fascia (every bay)
            add_beveled_box(
                bm, uv, (12.8, 0.55, 1.35),
                Matrix.Translation((xm, sy * 19.15, 110.6)),
                mat_idx=MAT_WHITE, bevel_w=0.05, uv_scale=0.09,
            )

        # Vertical beveled gusset mullions at all 17 truss nodes!
        for xi in bay_xs:
            zb = _keel_z_at_x(xi)
            add_beveled_box(
                bm, uv, (2.6, 3.8, (108.5 - zb)),
                Matrix.Translation((xi, gy, 0.5 * (zb + 108.5))),
                mat_idx=MAT_ARMOR, bevel_w=0.22, segs=1, uv_scale=0.025,
            )
            # Bolted steel gusset node plates at bottom & top chord joints
            add_beveled_box(
                bm, uv, (4.8, 5.2, 4.4),
                Matrix.Translation((xi, gy, zb + 2.4)),
                mat_idx=MAT_MACH, bevel_w=0.18,
            )

    # 2. Central Armored Utility Spine Keel & 17 Transverse Coffered Cross-Ribs!
    for i in range(n_bays):
        x0, x1 = bay_xs[i], bay_xs[i + 1]
        z0, z1 = _keel_z_at_x(x0), _keel_z_at_x(x1)
        # Central spine keel girder (Y = -4.2..+4.2m)
        add_beam_between(
            bm, uv, (x0, 0.0, z0 + 3.2), (x1, 0.0, z1 + 3.2),
            8.2, 5.8, mat_idx=MAT_ARMOR, bevel_w=0.35, segs=2, uv_scale=0.022,
        )
        # Upper central concrete box spine under transport roadway
        add_beveled_box(
            bm, uv, ((x1 - x0) + 0.4, 14.0, 6.2),
            Matrix.Translation((0.5 * (x0 + x1), 0.0, 108.5)),
            mat_idx=MAT_CONC, bevel_w=0.30, uv_scale=0.020,
        )
        # Diagonal center-to-outer transverse bracing struts underneath!
        for sy in (-1.0, 1.0):
            add_beam_between(
                bm, uv, (x0, sy * 3.8, z0 + 4.0), (x1, sy * 15.2, 106.5),
                1.35, 1.35, mat_idx=MAT_MACH, bevel_w=0.08,
            )

    # 17 Heavy Transverse Armored Cross-Beam Diaphragms (visible flying underneath!)
    for xi in bay_xs:
        zb = _keel_z_at_x(xi)
        # Lower transverse box-tie beam spanning full 34m width between outer chords
        add_beveled_box(
            bm, uv, (2.6, 33.0, 3.6),
            Matrix.Translation((xi, 0.0, zb + 2.6)),
            mat_idx=MAT_CONC, bevel_w=0.24, segs=1, uv_scale=0.022,
        )
        # Upper transverse deck floor-beam diaphragm
        add_beveled_box(
            bm, uv, (2.2, 35.0, 4.2),
            Matrix.Translation((xi, 0.0, 108.2)),
            mat_idx=MAT_ARMOR, bevel_w=0.20,
        )

    # Twin Full-Span 24-seg Flanged Under-Deck Cryogenic/Power Main Conduits (Y = +-9.5m)
    for sy in (-1.0, 1.0):
        py_c = sy * 9.6
        add_tube_between(
            bm, uv, (-184.0, py_c, 95.8), (184.0, py_c, 95.8),
            1.65, 1.65, segs=24, mat_idx=MAT_MACH, uv_scale=0.04,
        )
        for xi in bay_xs:
            xf_fl = Matrix.Translation((xi, py_c, 95.8)) @ Matrix.Rotation(math.radians(90.0), 4, "Y")
            add_lathe(
                bm, uv,
                [(1.68, -0.85), (2.15, -0.58), (2.15, 0.58), (1.68, 0.85)],
                segs=24, mat_idx=MAT_ARMOR, xform=xf_fl, cap_bot=False, cap_top=False,
            )
            # Pipe hanger collar up to deck cross-beam
            add_beam_between(
                bm, uv, (xi, py_c, 97.6), (xi, py_c, 106.4),
                0.75, 0.75, mat_idx=MAT_ARMOR, bevel_w=0.06,
            )

    # --- C. GLOWING CRIMSON UNDERSIDE FLIGHT-CORRIDOR GUIDE STRIPS (Z >= 85.0m!) ---
    for i in range(n_bays):
        x0, x1 = bay_xs[i], bay_xs[i + 1]
        xm = 0.5 * (x0 + x1)
        z0, z1 = _keel_z_at_x(x0), _keel_z_at_x(x1)
        zm = _keel_z_at_x(xm)
        # Port & Starboard underside glowing crimson beacon rails along bottom chords
        for sy in (-1.0, 1.0):
            # Recessed crimson glow strip along bottom outer chord (strictly >= 85.0m!)
            add_beam_between(
                bm, uv, (x0 + 1.8, sy * 16.4, z0 + 0.35), (x1 - 1.8, sy * 16.4, z1 + 0.35),
                1.55, 0.70, mat_idx=MAT_RED, bevel_w=0.08, uv_scale=0.07,
            )
            # Flanking central keel crimson flight-path runway strips (Y = +-3.6m)
            add_beam_between(
                bm, uv, (x0 + 1.4, sy * 3.6, z0 + 0.45), (x1 - 1.4, sy * 3.6, z1 + 0.45),
                1.30, 0.75, mat_idx=MAT_RED, bevel_w=0.08, uv_scale=0.07,
            )
        # Dramatic armored crimson guidance beacon pod on alternate bays along centerline keel
        if i % 2 == 0:
            add_tapered_box(
                bm, uv, (5.2, 4.6), (6.6, 5.8), zm + 0.0, zm + 1.4,
                Matrix.Translation((xm, 0.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.14,
            )
            add_beveled_box(
                bm, uv, (4.2, 3.2, 0.45), Matrix.Translation((xm, 0.0, zm + 0.10)),
                mat_idx=MAT_RED, bevel_w=0.04, uv_scale=0.10,
            )

    # --- D. SNOW-DUSTED UPPER TRANSPORT DECK (Z = 113.0 .. 117.6m, 38.0m wide) ---
    # Continuous heavy armored deck roadway slab (440m long x 38m wide!)
    add_beveled_box(
        bm, uv, (438.0, 38.0, 2.2), Matrix.Translation((0.0, 0.0, 112.1)),
        mat_idx=MAT_ARMOR, bevel_w=0.35, segs=2, uv_scale=0.018,
    )
    # Recessed twin armored transport traffic lane treads + central raised median barrier
    add_beveled_box(
        bm, uv, (434.0, 2.8, 1.35), Matrix.Translation((0.0, 0.0, 113.6)),
        mat_idx=MAT_CONC, bevel_w=0.22, uv_scale=0.03,
    )
    # Periodic transverse roadway expansion deck strips + white lane marker lights
    for xi in bay_xs:
        add_beveled_box(
            bm, uv, (1.4, 32.0, 0.35), Matrix.Translation((xi, 0.0, 113.25)),
            mat_idx=MAT_MACH, bevel_w=0.05,
        )
        add_beveled_box(
            bm, uv, (2.4, 0.9, 0.40), Matrix.Translation((xi, 0.0, 114.35)),
            mat_idx=MAT_WHITE, bevel_w=0.04, uv_scale=0.12,
        )

    # Flanking Stepped Beveled Armored Blast Parapets along deck edges (Y = +-17.6m)
    for sy in (-1.0, 1.0):
        # Continuous lower blast curb wall (Z = 113.0 .. 115.6m)
        add_tapered_box(
            bm, uv, (436.0, 3.2), (435.0, 2.2), 113.0, 115.8,
            Matrix.Translation((0.0, sy * 17.4, 0.0)), mat_idx=MAT_CONC,
            bevel_w=0.24, segs=1, uv_scale=0.022,
        )
        # Crenellated First Order armored parapet shield battlements every bay
        for i in range(n_bays):
            xm = 0.5 * (bay_xs[i] + bay_xs[i + 1])
            add_tapered_box(
                bm, uv, (14.0, 2.6), (12.2, 1.8), 115.4, 117.6,
                Matrix.Translation((xm, sy * 17.5, 0.0)), mat_idx=MAT_ARMOR,
                bevel_w=0.18, segs=1, uv_scale=0.03,
            )
            # Glowing crimson roadway curb marker slit inside parapet
            add_beveled_box(
                bm, uv, (6.0, 0.45, 0.55),
                Matrix.Translation((xm, sy * 16.0, 114.6)),
                mat_idx=MAT_RED, bevel_w=0.04, uv_scale=0.10,
            )

    # Sculpted Wind-Swept Snow Drifts dusting the upper transport deck curbs & shoulders!
    for idx_s, sx_d in enumerate(range(-170, 175, 28)):
        for sy in (-1.0, 1.0):
            # Vary drift sizes organically so the snow looks genuinely wind-blown
            w_x = 12.0 + ((idx_s * 7 + (3 if sy > 0 else 1)) % 5) * 1.8
            w_y = 3.6 + ((idx_s * 5 + (2 if sy > 0 else 0)) % 3) * 0.9
            h_z = 1.05 + ((idx_s * 3) % 3) * 0.35
            add_sculpted_organic_slab(
                bm, uv, (float(sx_d), sy * 14.5, 113.4), (w_x, w_y, h_z),
                mat_idx=MAT_SNOW, segs_u=18, segs_v=8,
                seed=9401 + idx_s * 19 + (11 if sy > 0 else 0),
                uv_scale=0.055, z_floor=113.05, rough_amp=0.35, flat_bottom=True,
            )

    # --- E. 7 ICONIC OVERHEAD CONDUIT ARCHES STRADDLING THE DECK (Z = 113..133m) ---
    arch_xs = [-150.0, -100.0, -50.0, 0.0, 50.0, 100.0, 150.0]
    for a_idx, ax in enumerate(arch_xs):
        is_center = (a_idx == 3)
        leg_thick = 5.4 if is_center else 4.2
        # Left & right slanted chamfered brutalist gantry portal legs
        for sy in (-1.0, 1.0):
            add_tapered_box(
                bm, uv, (leg_thick, 4.4), (leg_thick * 0.82, 3.6), 112.5, 129.0,
                Matrix.Translation((ax, sy * 17.2, 0.0)), mat_idx=MAT_ARMOR,
                bevel_w=0.28, segs=2, uv_scale=0.028, top_offset_xy=(0.0, -sy * 2.8),
            )
            # Heavy diagonal haunch knee brace inside upper arch corner
            add_beam_between(
                bm, uv, (ax, sy * 15.2, 122.0), (ax, sy * 9.5, 128.5),
                leg_thick * 0.72, 2.4, mat_idx=MAT_CONC, bevel_w=0.18,
            )
            # Glowing crimson traffic portal marker strip on inner arch leg
            add_beveled_box(
                bm, uv, (0.95, 0.55, 6.2),
                Matrix.Translation((ax, sy * 14.6, 119.5)),
                mat_idx=MAT_RED, bevel_w=0.05, uv_scale=0.10,
            )
        # Overhead beveled gantry cross-bridge beam (Z = 128.0 .. 132.4m, 15m roadway clearance!)
        add_tapered_box(
            bm, uv, (leg_thick * 0.92, 33.5), (leg_thick * 0.76, 30.5), 127.8, 132.2,
            Matrix.Translation((ax, 0.0, 0.0)), mat_idx=MAT_ARMOR,
            bevel_w=0.30, segs=2, uv_scale=0.025,
        )
        # Central overhead gantry sensor / traffic control housing + glowing white/red beacon
        add_tapered_box(
            bm, uv, (6.2 if is_center else 4.8, 7.2), (4.8 if is_center else 3.8, 5.4),
            126.2, 133.4, Matrix.Translation((ax, 0.0, 0.0)),
            mat_idx=MAT_MACH, bevel_w=0.18,
        )
        add_beveled_box(
            bm, uv, (5.2 if is_center else 4.0, 4.4, 0.9),
            Matrix.Translation((ax, 0.0, 126.5)),
            mat_idx=MAT_WHITE if is_center else MAT_RED, bevel_w=0.05, uv_scale=0.10,
        )
        # Subtle wind-swept snow cap perched atop overhead arch beam
        add_sculpted_organic_slab(
            bm, uv, (ax, 0.0, 132.4), (leg_thick * 0.45, 11.5, 0.75),
            mat_idx=MAT_SNOW, segs_u=16, segs_v=8, seed=9601 + a_idx * 29,
            uv_scale=0.055, z_floor=132.0, rough_amp=0.25, flat_bottom=True,
        )

    # 3 Continuous Full-Span 24-seg Overhead Cryogenic/Power Conduit Pipes carried across all 7 arches!
    overhead_pipes = [(-10.5, 129.6, 1.05), (0.0, 131.6, 1.25), (10.5, 129.6, 1.05)]
    for py_o, pz_o, prad_o in overhead_pipes:
        add_tube_between(
            bm, uv, (-194.0, py_o, pz_o), (194.0, py_o, pz_o),
            prad_o, prad_o, segs=24, mat_idx=MAT_MACH, uv_scale=0.045,
        )
        for ax in arch_xs:
            xf_fl = Matrix.Translation((ax, py_o, pz_o)) @ Matrix.Rotation(math.radians(90.0), 4, "Y")
            add_lathe(
                bm, uv,
                [(prad_o * 1.02, -1.6), (prad_o * 1.36, -1.2), (prad_o * 1.36, 1.2), (prad_o * 1.02, 1.6)],
                segs=24, mat_idx=MAT_ARMOR, xform=xf_fl, cap_bot=False, cap_top=False,
            )

    # --- F. RECESSED RADAR PODS & SENSOR BLISTERS (4 Side-Span + 2 Abutment + 2 Tower Domes) ---
    # 4 Recessed Tactical Radar Pods slung into armored side blisters along outer span girders
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            add_recessed_radar_pod(
                bm, uv, Vector((sx * 88.0, sy * 18.2, 99.5)),
                facing_dir_y=sy, scale=1.08, tilt_x_deg=-8.0,
            )

    # 2 Large Recessed Radar Sensor Pods embedded in inner-upper pier bastions (X = +-179m)
    for sx in (-1.0, 1.0):
        xf_pr = (
            Matrix.Translation((sx * 180.5, 0.0, 99.5))
            @ Matrix.Rotation(math.radians(90.0 if sx > 0 else -90.0), 4, "Z")
        )
        add_tapered_box(
            bm, uv, (11.0, 6.2), (9.0, 5.0), -5.0, 5.0,
            xf_pr, mat_idx=MAT_ARMOR, bevel_w=0.35, segs=2,
        )
        xf_d = xf_pr @ Matrix.Translation((0.0, -2.5, 0.0)) @ Matrix.Rotation(math.radians(90.0), 4, "X")
        add_lathe(
            bm, uv,
            [(0.7, 0.0), (2.4, 0.55), (3.8, 1.45), (3.5, 1.60), (0.8, 0.35)],
            segs=28, mat_idx=MAT_MACH, xform=xf_d, cap_bot=True, cap_top=False,
        )
        add_tube_between(
            bm, uv,
            xf_pr @ Vector((0.0, -2.8, 0.0)), xf_pr @ Vector((0.0, -6.2, 0.0)),
            0.46, 0.16, segs=24, mat_idx=MAT_ARMOR,
        )
        add_beveled_box(
            bm, uv, (7.4, 0.55, 0.75), xf_pr @ Matrix.Translation((0.0, -3.2, 3.6)),
            mat_idx=MAT_RED, bevel_w=0.04,
        )

    # 2 Armored Dorsal Sensor Radomes atop the abutment gatehouse lintels
    for sx in (-1.0, 1.0):
        add_lathe(
            bm, uv,
            [(4.4, 132.2), (4.0, 133.2), (3.2, 134.0), (1.8, 134.5), (0.3, 134.6)],
            segs=28, mat_idx=MAT_ARMOR,
            xform=Matrix.Translation((sx * 196.0, 0.0, 0.0)),
            cap_bot=False, cap_top=True,
        )

    # Clamp extreme outer rock verts strictly to +-220m X span and >= Z_MIN
    for v in bm.verts:
        v.co.x = max(-220.0, min(220.0, v.co.x))
        v.co.z = max(Z_MIN, v.co.z)

    # Compute exact verified fly-through archway clearance!
    clear_verts_under = [v.co.z for v in bm.verts if abs(v.co.x) <= 172.0 and v.co.z > 40.0]
    clear_h = min(clear_verts_under) if clear_verts_under else 0.0
    l_pier = max(v.co.x for v in bm.verts if v.co.x < 0.0 and 0.0 <= v.co.z <= 75.0)
    r_pier = min(v.co.x for v in bm.verts if v.co.x > 0.0 and 0.0 <= v.co.z <= 75.0)
    clear_w = r_pier - l_pier
    print(
        f"BRIDGE ARCHWAY CLEARANCE: clear_W={clear_w:.1f}m (X={l_pier:.1f}..{r_pier:.1f}), "
        f"clear_H_above_Z0={clear_h:.1f}m (above_footing={clear_h - Z_MIN:.1f}m)"
    )

    obj = finalize_mesh_obj("Starkiller_Trench_Bridge_AAA", bm, mats, split_angle_deg=34.0)
    return export_glb_and_inspect(obj, OUT_BRIDGE_GLB)


# ===========================================================================
# 6. Blender 5.3 EEVEE Hero & Close-Up Verification Renderer
# ===========================================================================

def _setup_starkiller_eevee_stage(ground_size=1400.0):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.28

    world = bpy.data.worlds.new("StarkillerWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.18, 0.25, 0.36, 1.0)
        bg.inputs["Strength"].default_value = 0.95

    # Crisp Ilum Arctic Sun + Cold Glacial Sky Fill + Warm-Orange Oscillator Rim!
    lights = [
        ("ArcticKey", (44, 0, 134), 3.8, (1.00, 0.95, 0.90)),
        ("GlacierFill", (66, 0, -48), 1.6, (0.64, 0.80, 1.00)),
        ("OscillatorRim", (110, 0, 22), 1.8, (1.00, 0.62, 0.38)),
    ]
    for lname, rot_deg, energy, col in lights:
        ldata = bpy.data.lights.new(lname, type="SUN")
        ldata.energy = energy
        ldata.color = col
        ldata.angle = math.radians(2.6)
        lobj = bpy.data.objects.new(lname, ldata)
        lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lobj)

    # Snow trench floor plane strictly at Z = 0.0 so -5m foundation skirts embed cleanly!
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=ground_size)
    for v in bm.verts:
        v.co.z = 0.0
    me = bpy.data.meshes.new("SnowFloorMesh")
    bm.to_mesh(me)
    bm.free()
    mat_g = bpy.data.materials.new("SnowFloorMat")
    mat_g.use_nodes = True
    bsdf = mat_g.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.62, 0.70, 0.80, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.82
    me.materials.append(mat_g)
    gobj = bpy.data.objects.new("SnowFloor", me)
    bpy.context.collection.objects.link(gobj)


def render_verify_shot(glb_path, out_png, cam_pos, target, lens=35.0, res_xy=(1600, 1000), ground_size=1400.0):
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=glb_path)
    _setup_starkiller_eevee_stage(ground_size=ground_size)

    scene = bpy.context.scene
    scene.render.resolution_x = res_xy[0]
    scene.render.resolution_y = res_xy[1]
    scene.render.resolution_percentage = 100

    cam_d = bpy.data.cameras.new("VerifyCam")
    cam_d.clip_start = 0.5
    cam_d.clip_end = 5000.0
    cam_d.lens = lens
    cam_o = bpy.data.objects.new("VerifyCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o

    cam_o.location = Vector(cam_pos)
    cam_o.rotation_euler = (Vector(target) - Vector(cam_pos)).to_track_quat("-Z", "Y").to_euler()
    os.makedirs(os.path.dirname(out_png), exist_ok=True)
    scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)
    print(f"RENDERED {out_png}")


def main():
    t0 = time.time()
    os.makedirs(VERIFY_DIR, exist_ok=True)
    tp = generate_trench_kit_textures(TEX_DIR)

    wall_stats = build_starkiller_trench_wall(tp)
    bridge_stats = build_starkiller_trench_bridge(tp)

    # Re-import BOTH exported GLBs and render Blender EEVEE verification shots!
    wall_hero_png = os.path.join(VERIFY_DIR, "agent07_trench_wall_hero.png")
    wall_close_png = os.path.join(VERIFY_DIR, "agent07_trench_wall_closeup.png")
    bridge_hero_png = os.path.join(VERIFY_DIR, "agent07_trench_bridge_hero.png")
    bridge_close_png = os.path.join(VERIFY_DIR, "agent07_trench_bridge_closeup.png")

    # 1. Trench Wall Hero 3/4 view (shows full 180m span, ribs, alcoves, pipes, windows, snow overhang & turrets)
    render_verify_shot(
        OUT_WALL_GLB, wall_hero_png,
        cam_pos=(108.0, -168.0, 74.0), target=(-4.0, -2.0, 38.0),
        lens=32.0, res_xy=(1600, 1000), ground_size=1200.0,
    )
    # 2. Trench Wall Close-up detail shot (ribs, coolant pipes, louver grilles, white/red slits, central turbolaser)
    render_verify_shot(
        OUT_WALL_GLB, wall_close_png,
        cam_pos=(36.0, -68.0, 48.0), target=(0.0, -8.0, 42.0),
        lens=36.0, res_xy=(1280, 800), ground_size=1200.0,
    )
    # 3. Trench Bridge Hero dramatic fly-through & span view (440m span, piers, crimson underside, overhead arches)
    render_verify_shot(
        OUT_BRIDGE_GLB, bridge_hero_png,
        cam_pos=(165.0, -345.0, 92.0), target=(0.0, 0.0, 78.0),
        lens=28.0, res_xy=(1600, 1000), ground_size=2200.0,
    )
    # 4. Trench Bridge Close-up view (crimson underside strips, structural truss, recessed radar pod, overhead arch)
    render_verify_shot(
        OUT_BRIDGE_GLB, bridge_close_png,
        cam_pos=(138.0, -102.0, 84.0), target=(82.0, -4.0, 106.0),
        lens=34.0, res_xy=(1280, 800), ground_size=2200.0,
    )

    summary = {
        "trench_wall": wall_stats,
        "trench_bridge": bridge_stats,
        "elapsed_sec": round(time.time() - t0, 2),
    }
    summary_path = os.path.join(VERIFY_DIR, "agent07_summary.json")
    with open(summary_path, "w", encoding="ascii") as f:
        json.dump(summary, f, indent=2)
    print("SUMMARY:", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
