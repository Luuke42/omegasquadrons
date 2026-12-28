#!/usr/bin/env python3
"""
Build Episode VII: The Force Awakens - Starkiller Base Thermal Oscillator Fortress
AAA Film-Reference GLB Asset for Omega Squadrons.

Deliverables:
  1. Overwrites:
       C:/Users/roese/Documents/godot-squadrons/assets/env/starkiller_oscillator.glb
     Dimensions:
       Width  ~580.0m (Blender X in [-290.0 .. +290.0])
       Depth  ~260.0m (Blender Y in [-130.0 .. +130.0], -Y = Front/+Z Godot)
       Height ~155.0m (Blender Z in [0.0 .. +155.0], base grounded at Z = 0.0)
     Triangles: >= 55,000 tris (target ~85,000 - 115,000 tris)
     Packed 2K/1K PBR textures saved to disk before packing.
  2. Renders two Blender EEVEE verification shots (re-importing the exported GLB):
       <scratch>/starkiller_v273/agent05_oscillator_hero.png
       <scratch>/starkiller_v273/agent05_oscillator_closeup.png

Exact Live Objective Vent Bay Alignment (Godot world when seated at (0, -120, -640), scale=1.0):
  Note glTF Y-up export maps Blender (bx, by, bz) -> glTF/Godot local (bx, bz, -by):
    - Port Vent Bay:    Blender (-152, -30, +72) -> Godot local (-152, +72, +30) -> World (-152, -48, -610)
    - Central Core Bay: Blender (   0,  -5, +86) -> Godot local (   0, +86,  +5) -> World (   0, -34, -635)
    - Stbd Vent Bay:    Blender (+152, -30, +72) -> Godot local (+152, +72, +30) -> World (+152, -48, -610)
  Matching rear exhaust louver bays are also sculpted at (+-152, +30, +72) and rear dome (+78) for 360-deg fidelity.

Strictly 7-bit ASCII. Requires Blender 5.3+ (bundled numpy & PIL).
"""

import json
import math
import os
import struct
import sys
import time

import bpy
import bmesh
import numpy as np
from mathutils import Euler, Matrix, Vector
from PIL import Image


REPO_ROOT = r"C:\Users\roese\Documents\godot-squadrons"
OUT_GLB = os.path.join(REPO_ROOT, "assets", "env", "starkiller_oscillator.glb")
VERIFY_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\starkiller_v273"
)
TEX_DIR = os.path.join(VERIFY_DIR, "tex_oscillator_aaa")

# Exact Blender coordinates for the 3 primary live destructible oscillator vent cores
VENT_PORT_BL = (-152.0, -30.0, 72.0)
VENT_CENTER_BL = (0.0, -5.0, 86.0)
VENT_STBD_BL = (152.0, -30.0, 72.0)

# Seated transform in Godot (extended_theaters.gd): scale=1.0 when width >= 550m, pos=(0, -120, -640)
GODOT_SEAT_POS = (0.0, -120.0, -640.0)


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    out_glb = OUT_GLB
    verify_dir = VERIFY_DIR
    skip_render = False
    i = 0
    while i < len(argv):
        if argv[i] == "--out-glb" and i + 1 < len(argv):
            out_glb = os.path.abspath(argv[i + 1])
            i += 2
        elif argv[i] == "--verify-dir" and i + 1 < len(argv):
            verify_dir = os.path.abspath(argv[i + 1])
            i += 2
        elif argv[i] == "--skip-render":
            skip_render = True
            i += 1
        else:
            i += 1
    return out_glb, verify_dir, skip_render


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ===========================================================================
# 1. Vectorized 2K / 1K Procedural PBR Texture Engine (NumPy + PIL)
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
    rgb = np.stack([nx / ln * 0.5 + 0.5, ny / ln * 0.5 + 0.5, nz / ln * 0.5 + 0.5], axis=-1)
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def _save_jpg(arr_u8, path, quality=90):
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
    mix = 0.58 * col_mean + 0.42 * v_blur
    im = Image.fromarray(np.clip(mix * 255.0, 0, 255).astype(np.uint8), mode="L")
    return np.asarray(im.resize((size, size), Image.BILINEAR), dtype=np.float32) / 255.0


def _build_panel_grid(size, seed=2002, row_range=(84, 176), col_range=(96, 212), hatch_prob=0.22):
    S = size
    rng = np.random.default_rng(seed)
    seam = np.zeros((S, S), dtype=np.float32)
    bevel = np.zeros((S, S), dtype=np.float32)
    pvar = np.zeros((S, S), dtype=np.float32)
    pheight = np.zeros((S, S), dtype=np.float32)
    rivet = np.zeros((S, S), dtype=np.float32)

    y_cuts = [0]
    cy = 0
    while cy < S - row_range[0]:
        cy += int(rng.integers(row_range[0], row_range[1]))
        if cy < S - 40:
            y_cuts.append(cy)
    y_cuts.append(S)

    sw = max(2, S // 384)
    bw = max(2, S // 340)

    for iy in range(len(y_cuts) - 1):
        y0, y1 = y_cuts[iy], y_cuts[iy + 1]
        row_h = y1 - y0
        seam[y0 : min(S, y0 + sw), :] = 1.0
        if y0 + sw + bw < S:
            bevel[y0 + sw : min(S, y0 + sw + bw), :] += 0.54
        if y0 - bw >= 0:
            bevel[y0 - bw : y0, :] -= 0.30

        brng = np.random.default_rng(seed + 1700 + iy * 37)
        x_cuts = [0]
        cx = 0
        while cx < S - col_range[0]:
            cx += int(brng.integers(col_range[0], col_range[1]))
            if cx < S - 44:
                x_cuts.append(cx)
        x_cuts.append(S)

        for ix in range(len(x_cuts) - 1):
            x0, x1 = x_cuts[ix], x_cuts[ix + 1]
            pw = x1 - x0
            v = float(brng.uniform(-0.10, 0.10))
            pvar[y0:y1, x0:x1] = v
            pheight[y0:y1, x0:x1] += v * 1.9
            seam[y0:y1, x0 : min(S, x0 + sw)] = np.maximum(seam[y0:y1, x0 : min(S, x0 + sw)], 0.94)
            if x0 + sw + bw < S:
                bevel[y0:y1, x0 + sw : min(S, x0 + sw + bw)] += 0.42
            if row_h >= 54 and pw >= 60:
                step_r = max(18, row_h // 4)
                step_c = max(22, pw // 4)
                for ry in range(y0 + 10, y1 - 10, step_r):
                    rivet[ry : ry + 3, x0 + 9 : x0 + 12] = 1.0
                    rivet[ry : ry + 3, x1 - 12 : x1 - 9] = 1.0
                for rx in range(x0 + 16, x1 - 14, step_c):
                    rivet[y0 + 9 : y0 + 12, rx : rx + 3] = 1.0
                    rivet[y1 - 12 : y1 - 9, rx : rx + 3] = 1.0
            if float(brng.random()) < hatch_prob and row_h >= 72 and pw >= 84:
                my0 = y0 + row_h // 4
                my1 = y1 - row_h // 4
                mx0 = x0 + pw // 4
                mx1 = x1 - pw // 4
                seam[my0 : my0 + sw, mx0:mx1] = np.maximum(seam[my0 : my0 + sw, mx0:mx1], 0.80)
                seam[my1 - sw : my1, mx0:mx1] = np.maximum(seam[my1 - sw : my1, mx0:mx1], 0.80)
                seam[my0:my1, mx0 : mx0 + sw] = np.maximum(seam[my0:my1, mx0 : mx0 + sw], 0.80)
                seam[my0:my1, mx1 - sw : mx1] = np.maximum(seam[my0:my1, mx1 - sw : mx1], 0.80)
                pheight[my0:my1, mx0:mx1] -= 0.14

    return seam, bevel, pvar, pheight, rivet


def generate_oscillator_textures(tex_dir):
    """Generate 2K/1K film-reference First Order PBR maps and save them to disk before packing."""
    t0 = time.time()
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}
    snow_tint = np.array([0.85, 0.90, 0.96], dtype=np.float32)

    # -----------------------------------------------------------------------
    # 1. 2K FIRST ORDER DARK CHARCOAL-TITANIUM ARMOR (Albedo, Normal, ORM)
    # -----------------------------------------------------------------------
    S2 = 2048
    seam, bevel, pvar, pheight, rivet = _build_panel_grid(
        S2, seed=7101, row_range=(88, 178), col_range=(96, 204), hatch_prob=0.26
    )
    fbm1 = _fbm_tileable(S2, 8, 5, seed=7113)
    fbm2 = _fbm_tileable(S2, 56, 3, seed=7127)
    streaks = _make_vertical_streaks(S2, freq_x=30, seed=7143)

    c_arm_dk = np.array([0.145, 0.158, 0.178], dtype=np.float32)
    c_arm_lt = np.array([0.250, 0.268, 0.296], dtype=np.float32)
    mix_a = np.clip(0.50 + pvar * 2.8 + (fbm1 - 0.5) * 0.34, 0.0, 1.0)
    alb_a = c_arm_dk[None, None, :] * (1.0 - mix_a[..., None]) + c_arm_lt[None, None, :] * mix_a[..., None]
    alb_a *= (1.0 - seam[..., None] * 0.52) * (1.0 - rivet[..., None] * 0.24)
    alb_a += bevel[..., None] * np.array([0.082, 0.090, 0.104], dtype=np.float32)
    frost_a = np.clip(seam * 0.36 + np.clip(fbm1 - 0.67, 0.0, 1.0) * 0.90, 0.0, 0.30)
    alb_a = alb_a * (1.0 - frost_a[..., None]) + snow_tint * frost_a[..., None]
    soot_a = np.clip((streaks * 0.58 + fbm1 * 0.42 - 0.54) * 1.45, 0.0, 0.38)
    alb_a *= (1.0 - soot_a[..., None] * 0.36)

    nrm_a = _height_to_normal(
        pheight * 0.34 - seam * 0.82 - rivet * 0.36 + bevel * 0.32 + (fbm2 - 0.5) * 0.14,
        strength=3.8,
    )
    orm_a = np.stack(
        [
            np.clip(1.0 - seam * 0.48 - rivet * 0.16 - soot_a * 0.18, 0.28, 1.0),
            np.clip(0.35 + frost_a * 0.40 + soot_a * 0.22 + seam * 0.18 - bevel * 0.11, 0.20, 0.88),
            np.clip(0.78 - frost_a * 0.58 - soot_a * 0.22 - seam * 0.18 + bevel * 0.10, 0.12, 0.92),
        ],
        axis=-1,
    )
    paths["armor_alb"] = os.path.join(tex_dir, "sk_osc_armor_alb.jpg")
    paths["armor_nrm"] = os.path.join(tex_dir, "sk_osc_armor_nrm.jpg")
    paths["armor_orm"] = os.path.join(tex_dir, "sk_osc_armor_orm.jpg")
    _save_jpg(np.clip(alb_a * 255.0, 10, 236).astype(np.uint8), paths["armor_alb"], 90)
    _save_jpg(nrm_a, paths["armor_nrm"], 90)
    _save_jpg(np.clip(orm_a * 255.0, 0, 255).astype(np.uint8), paths["armor_orm"], 88)

    # -----------------------------------------------------------------------
    # 2. 2K BRUTALIST WEATHERED ALPINE BUNKER CONCRETE (Albedo, Normal, ORM)
    # -----------------------------------------------------------------------
    c_seam, c_bev, c_var, c_ht, c_tie = _build_panel_grid(
        S2, seed=7201, row_range=(110, 210), col_range=(140, 260), hatch_prob=0.10
    )
    cf1 = _fbm_tileable(S2, 6, 5, seed=7219)
    cf2 = _fbm_tileable(S2, 40, 4, seed=7237)
    crg = _ridged_tileable(S2, 16, 4, seed=7253)
    cstr = _make_vertical_streaks(S2, freq_x=22, seed=7271)

    c_con_dk = np.array([0.235, 0.252, 0.276], dtype=np.float32)
    c_con_lt = np.array([0.365, 0.386, 0.415], dtype=np.float32)
    mix_c = np.clip(0.50 + c_var * 1.9 + (cf1 - 0.5) * 0.46 + (cf2 - 0.5) * 0.16, 0.0, 1.0)
    alb_c = c_con_dk[None, None, :] * (1.0 - mix_c[..., None]) + c_con_lt[None, None, :] * mix_c[..., None]
    alb_c *= (1.0 - c_seam[..., None] * 0.44) * (1.0 - c_tie[..., None] * 0.28)
    alb_c += c_bev[..., None] * 0.045
    # Cold rainwater/meltwater mineral streaks + frost pockets in formwork joints
    damp_c = np.clip((cstr * 0.62 + cf1 * 0.38 - 0.52) * 1.35, 0.0, 0.38)
    alb_c *= (1.0 - damp_c[..., None] * 0.32)
    frost_c = np.clip(c_seam * 0.40 + np.clip(cf1 - 0.64, 0.0, 1.0) * 0.92, 0.0, 0.36)
    alb_c = alb_c * (1.0 - frost_c[..., None]) + snow_tint * frost_c[..., None]

    nrm_c = _height_to_normal(
        c_ht * 0.22 - c_seam * 0.72 - c_tie * 0.45 + c_bev * 0.20 + (cf2 - 0.5) * 0.34 + (crg - 0.5) * 0.16,
        strength=3.5,
    )
    orm_c = np.stack(
        [
            np.clip(1.0 - c_seam * 0.42 - c_tie * 0.20 - damp_c * 0.16, 0.34, 1.0),
            np.clip(0.76 + (cf2 - 0.5) * 0.12 + frost_c * 0.10 - damp_c * 0.12, 0.58, 0.94),
            np.clip(0.06 - frost_c * 0.05, 0.01, 0.12),
        ],
        axis=-1,
    )
    paths["conc_alb"] = os.path.join(tex_dir, "sk_osc_conc_alb.jpg")
    paths["conc_nrm"] = os.path.join(tex_dir, "sk_osc_conc_nrm.jpg")
    paths["conc_orm"] = os.path.join(tex_dir, "sk_osc_conc_orm.jpg")
    _save_jpg(np.clip(alb_c * 255.0, 12, 240).astype(np.uint8), paths["conc_alb"], 90)
    _save_jpg(nrm_c, paths["conc_nrm"], 90)
    _save_jpg(np.clip(orm_c * 255.0, 0, 255).astype(np.uint8), paths["conc_orm"], 88)

    # -----------------------------------------------------------------------
    # 3. 1K DEEP GUNMETAL MACHINERY / BAFFLES / PIPES / RADIATORS
    # -----------------------------------------------------------------------
    S1 = 1024
    yy_m, _ = np.mgrid[0:S1, 0:S1].astype(np.float32)
    sm_s, sm_b, sm_v, sm_h, sm_r = _build_panel_grid(
        S1, seed=7301, row_range=(56, 108), col_range=(62, 122), hatch_prob=0.24
    )
    fb_m1 = _fbm_tileable(S1, 10, 4, seed=7319)
    louv = ((yy_m.astype(np.int64) % 18) < 4).astype(np.float32) * 0.58
    mg = np.clip(sm_s * 0.74 + louv * 0.54, 0.0, 1.0)
    alb_m = np.array([0.105, 0.116, 0.132], dtype=np.float32)[None, None, :] * (1.0 + sm_v[..., None] * 0.72)
    alb_m *= (1.0 - mg[..., None] * 0.48) * (1.0 - sm_r[..., None] * 0.22)
    alb_m += sm_b[..., None] * 0.062
    nrm_m = _height_to_normal(sm_h * 0.28 - mg * 0.76 + sm_b * 0.26 + (fb_m1 - 0.5) * 0.14, strength=3.7)
    orm_m = np.stack(
        [
            np.clip(1.0 - mg * 0.48, 0.24, 1.0),
            np.clip(0.34 + mg * 0.24 - sm_b * 0.11, 0.18, 0.86),
            np.clip(0.84 - mg * 0.18 + sm_b * 0.08, 0.26, 0.95),
        ],
        axis=-1,
    )
    paths["mach_alb"] = os.path.join(tex_dir, "sk_osc_mach_alb.jpg")
    paths["mach_nrm"] = os.path.join(tex_dir, "sk_osc_mach_nrm.jpg")
    paths["mach_orm"] = os.path.join(tex_dir, "sk_osc_mach_orm.jpg")
    _save_jpg(np.clip(alb_m * 255.0, 8, 198).astype(np.uint8), paths["mach_alb"], 90)
    _save_jpg(nrm_m, paths["mach_nrm"], 90)
    _save_jpg(np.clip(orm_m * 255.0, 0, 255).astype(np.uint8), paths["mach_orm"], 88)

    # -----------------------------------------------------------------------
    # 4. 1K SNOW-FROSTED UPPER GLACIS & TERRACE LEDGE ARMOR
    # -----------------------------------------------------------------------
    sf_s, sf_b, sf_v, sf_h, sf_r = _build_panel_grid(
        S1, seed=7401, row_range=(68, 134), col_range=(76, 152), hatch_prob=0.18
    )
    fb_f1 = _fbm_tileable(S1, 6, 5, seed=7417)
    fb_f2 = _fbm_tileable(S1, 36, 3, seed=7429)
    falb = c_arm_lt[None, None, :] * (1.0 + sf_v[..., None] * 0.65)
    falb *= (1.0 - sf_s[..., None] * 0.42)
    snow_cov = np.clip((fb_f1 - 0.30) * 2.5 + sf_s * 0.40, 0.0, 0.92)
    falb = falb * (1.0 - snow_cov[..., None]) + snow_tint * (0.94 + 0.06 * fb_f2[..., None]) * snow_cov[..., None]
    fnrm = _height_to_normal(
        sf_h * 0.24 - sf_s * 0.56 + snow_cov * 0.44 + (fb_f2 - 0.5) * 0.22,
        strength=3.1,
    )
    form = np.stack(
        [
            np.clip(1.0 - sf_s * 0.32 * (1.0 - snow_cov), 0.42, 1.0),
            np.clip(0.38 * (1.0 - snow_cov) + 0.84 * snow_cov, 0.28, 0.92),
            np.clip(0.72 * (1.0 - snow_cov), 0.01, 0.80),
        ],
        axis=-1,
    )
    paths["frost_alb"] = os.path.join(tex_dir, "sk_osc_frost_alb.jpg")
    paths["frost_nrm"] = os.path.join(tex_dir, "sk_osc_frost_nrm.jpg")
    paths["frost_orm"] = os.path.join(tex_dir, "sk_osc_frost_orm.jpg")
    _save_jpg(np.clip(falb * 255.0, 12, 248).astype(np.uint8), paths["frost_alb"], 90)
    _save_jpg(fnrm, paths["frost_nrm"], 90)
    _save_jpg(np.clip(form * 255.0, 0, 255).astype(np.uint8), paths["frost_orm"], 88)

    # -----------------------------------------------------------------------
    # 5. 1K WIND-DRIFTED ILUM ALPINE SNOW CAP (Matte, zero chrome!)
    # -----------------------------------------------------------------------
    fb_s1 = _fbm_tileable(S1, 5, 5, seed=7501)
    fb_s2 = _fbm_tileable(S1, 28, 4, seed=7519)
    rg_s = _ridged_tileable(S1, 8, 4, seed=7537)
    salb = np.stack(
        [
            np.clip(0.81 + fb_s1 * 0.13 + rg_s * 0.04 + (fb_s2 - 0.5) * 0.03, 0.72, 0.97),
            np.clip(0.86 + fb_s1 * 0.10 + rg_s * 0.03 + (fb_s2 - 0.5) * 0.02, 0.78, 0.98),
            np.clip(0.92 + fb_s1 * 0.06 + rg_s * 0.02 + (fb_s2 - 0.5) * 0.02, 0.86, 1.00),
        ],
        axis=-1,
    )
    snrm = _height_to_normal(fb_s1 * 0.55 + rg_s * 0.25 + fb_s2 * 0.20, strength=2.6)
    sorm = np.stack(
        [
            np.clip(0.82 + fb_s1 * 0.18, 0.72, 1.0),
            np.clip(0.82 + (fb_s2 - 0.5) * 0.12, 0.72, 0.94),
            np.full((S1, S1), 0.0, dtype=np.float32),
        ],
        axis=-1,
    )
    paths["snow_alb"] = os.path.join(tex_dir, "sk_osc_snow_alb.jpg")
    paths["snow_nrm"] = os.path.join(tex_dir, "sk_osc_snow_nrm.jpg")
    paths["snow_orm"] = os.path.join(tex_dir, "sk_osc_snow_orm.jpg")
    _save_jpg(np.clip(salb * 255.0, 0, 255).astype(np.uint8), paths["snow_alb"], 90)
    _save_jpg(snrm, paths["snow_nrm"], 90)
    _save_jpg(np.clip(sorm * 255.0, 0, 255).astype(np.uint8), paths["snow_orm"], 88)

    # -----------------------------------------------------------------------
    # 6. 1K BLAZING CRIMSON-ORANGE THERMAL OSCILLATOR CORE & COOLING LOUVERS
    # -----------------------------------------------------------------------
    ty, tx = np.mgrid[0:S1, 0:S1].astype(np.float32) / float(S1)
    tn1 = _fbm_tileable(S1, 8, 4, seed=7601)
    tn2 = _fbm_tileable(S1, 24, 3, seed=7619)
    # Multi-tier industrial cooling louver slats + hot core plasma energy bands
    slat_f = (ty * 16.0) % 1.0
    slat_open = (np.abs(slat_f - 0.5) < 0.37).astype(np.float32)
    slat_core = np.exp(-((slat_f - 0.5) / 0.22) ** 2)
    rib_open = (np.abs(((tx * 8.0) % 1.0) - 0.5) < 0.44).astype(np.float32)
    plasma = np.clip((0.36 + 0.64 * slat_open * rib_open) * (0.68 + 0.32 * tn1) + 0.24 * slat_core * tn2, 0.08, 1.0)
    # Rich Episode VII Starkiller crimson-orange to incandescent yellow-orange core
    t_emi = np.stack(
        [
            np.clip(plasma * 1.32, 0.0, 1.0),
            np.clip(np.power(plasma, 1.65) * 0.58 + slat_core * 0.16, 0.0, 1.0),
            np.clip(np.power(plasma, 3.0) * 0.16, 0.0, 1.0),
        ],
        axis=-1,
    )
    t_alb = (
        np.array([0.07, 0.03, 0.02], dtype=np.float32)[None, None, :] * (1.0 - slat_open[..., None] * 0.72)
        + t_emi * 0.90
    )
    t_nrm = _height_to_normal(slat_open * 0.65 * rib_open + (tn2 - 0.5) * 0.12, strength=2.6)
    paths["therm_alb"] = os.path.join(tex_dir, "sk_osc_therm_alb.jpg")
    paths["therm_emi"] = os.path.join(tex_dir, "sk_osc_therm_emi.jpg")
    paths["therm_nrm"] = os.path.join(tex_dir, "sk_osc_therm_nrm.jpg")
    _save_jpg(np.clip(t_alb * 255.0, 0, 255).astype(np.uint8), paths["therm_alb"], 90)
    _save_jpg(np.clip(t_emi * 255.0, 0, 255).astype(np.uint8), paths["therm_emi"], 90)
    _save_jpg(t_nrm, paths["therm_nrm"], 90)

    # -----------------------------------------------------------------------
    # 7. 512x512 FIRST ORDER WARNING RED BEACONS & COMMAND OBSERVATION SLITS
    # -----------------------------------------------------------------------
    Sw = 512
    yw, xw = np.mgrid[0:Sw, 0:Sw].astype(np.float32) / float(Sw)
    w_mull = np.maximum(((xw * 8.0) % 1.0 < 0.14).astype(np.float32), ((yw * 4.0) % 1.0 < 0.18).astype(np.float32))
    w_band = np.exp(-((yw - 0.5) / 0.30) ** 2)
    red_glow = np.clip((1.0 - w_mull) * (0.62 + 0.38 * w_band), 0.12, 1.0)
    r_alb = np.stack([0.16 + red_glow * 0.84, 0.03 + red_glow * 0.12, 0.02 + red_glow * 0.05], axis=-1)
    r_emi = np.stack([red_glow * 1.00, red_glow * 0.14, red_glow * 0.04], axis=-1)
    paths["warn_alb"] = os.path.join(tex_dir, "sk_osc_warn_alb.jpg")
    paths["warn_emi"] = os.path.join(tex_dir, "sk_osc_warn_emi.jpg")
    _save_jpg(np.clip(r_alb * 255.0, 0, 255).astype(np.uint8), paths["warn_alb"], 90)
    _save_jpg(np.clip(r_emi * 255.0, 0, 255).astype(np.uint8), paths["warn_emi"], 90)

    # Cool ice-white First Order bunker command observation slits
    c_mull = np.maximum(((xw * 18.0) % 1.0 < 0.14).astype(np.float32), ((yw * 3.0) % 1.0 < 0.20).astype(np.float32))
    c_rnd = _hash2(np.floor(xw * 18.0).astype(np.int64), np.floor(yw * 3.0).astype(np.int64), seed=7717)
    lit_s = np.clip((c_rnd - 0.15) * 1.35, 0.25, 1.0) * (1.0 - c_mull)
    cs_alb = np.stack([0.05 + lit_s * 0.62, 0.07 + lit_s * 0.78, 0.10 + lit_s * 0.88], axis=-1)
    cs_emi = np.stack([lit_s * 0.72, lit_s * 0.88, lit_s * 1.00], axis=-1)
    paths["slit_alb"] = os.path.join(tex_dir, "sk_osc_slit_alb.jpg")
    paths["slit_emi"] = os.path.join(tex_dir, "sk_osc_slit_emi.jpg")
    _save_jpg(np.clip(cs_alb * 255.0, 0, 255).astype(np.uint8), paths["slit_alb"], 90)
    _save_jpg(np.clip(cs_emi * 255.0, 0, 255).astype(np.uint8), paths["slit_emi"], 90)

    print("GENERATED_TEXTURES_SEC=%.2f" % (time.time() - t0))
    return paths


# ===========================================================================
# 2. Blender 5.3 Principled BSDF + glTF 2.0 ORM Material Builder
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
    base_color=(0.24, 0.27, 0.30),
    metallic=0.20,
    roughness=0.55,
    nrm_strength=1.15,
    emi_color=None,
    emi_str=0.0,
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat.use_backface_culling = True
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
# 3. High-Precision Hard-Surface Architectural BMesh Primitives
# ===========================================================================

def _apply_local_box_uv(faces, uv_layer, inv_xform, uv_scale=0.022):
    for f in faces:
        if not f.is_valid:
            continue
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            p = inv_xform @ lp.vert.co
            if az >= ax and az >= ay:
                u, v = p.x * uv_scale, p.y * uv_scale
            elif ax >= ay:
                u, v = p.y * uv_scale, p.z * uv_scale
            else:
                u, v = p.x * uv_scale, p.z * uv_scale
            lp[uv_layer].uv = (u, v)


def add_beveled_box(bm, uv_layer, size_xyz, xform=None, mat_idx=0, bevel_w=0.20, segs=1, uv_scale=0.022):
    if xform is None:
        xform = Matrix.Identity(4)
    sx, sy, sz = size_xyz[0] * 0.5, size_xyz[1] * 0.5, size_xyz[2] * 0.5
    pts = [
        (-sx, -sy, -sz), (sx, -sy, -sz), (sx, sy, -sz), (-sx, sy, -sz),
        (-sx, -sy, sz), (sx, -sy, sz), (sx, sy, sz), (-sx, sy, sz),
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


def add_tapered_box(
    bm, uv_layer, bot_xy, top_xy, z0, z1, xform=None, mat_idx=0,
    bevel_w=0.25, segs=1, uv_scale=0.022, top_offset_xy=(0.0, 0.0),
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


def add_chamfered_ring_poly(rx, ry, chamfer_x, chamfer_y=None):
    if chamfer_y is None:
        chamfer_y = chamfer_x
    cx = min(chamfer_x, rx * 0.48)
    cy = min(chamfer_y, ry * 0.48)
    return [
        (-rx + cx, -ry),
        (rx - cx, -ry),
        (rx, -ry + cy),
        (rx, ry - cy),
        (rx - cx, ry),
        (-rx + cx, ry),
        (-rx, ry - cy),
        (-rx, -ry + cy),
    ]


def add_prism_extrude(bm, uv_layer, mat_idx, poly_2d, z0, z1, xform=None, bevel_w=0.0, segs=1, uv_scale=0.022):
    if xform is None:
        xform = Matrix.Identity(4)
    n = len(poly_2d)
    v_bot = [bm.verts.new(xform @ Vector((px, py, z0))) for (px, py) in poly_2d]
    v_top = [bm.verts.new(xform @ Vector((px, py, z1))) for (px, py) in poly_2d]
    faces = []
    for i in range(n):
        j = (i + 1) % n
        f = bm.faces.new((v_bot[i], v_bot[j], v_top[j], v_top[i]))
        f.material_index = mat_idx
        f.smooth = True
        faces.append(f)
    fb = bm.faces.new(list(reversed(v_bot)))
    fb.material_index = mat_idx
    fb.smooth = False
    faces.append(fb)
    ft = bm.faces.new(v_top)
    ft.material_index = mat_idx
    ft.smooth = False
    faces.append(ft)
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


def add_lofted_solid(bm, uv_layer, ring_verts_list, mat_idx=0, uv_scale=0.022, cap_bot=True, cap_top=True, smooth=True):
    n_rings = len(ring_verts_list)
    if n_rings < 2:
        return []
    n_pts = len(ring_verts_list[0])
    bm_rings = [[bm.verts.new(Vector(p)) for p in ring] for ring in ring_verts_list]
    faces = []
    for i in range(n_rings - 1):
        r0 = bm_rings[i]
        r1 = bm_rings[i + 1]
        for j in range(n_pts):
            jn = (j + 1) % n_pts
            f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            f.material_index = mat_idx
            f.smooth = smooth
            faces.append(f)
    if cap_bot:
        f0 = bm.faces.new(list(reversed(bm_rings[0])))
        f0.material_index = mat_idx
        f0.smooth = False
        faces.append(f0)
    if cap_top:
        f1 = bm.faces.new(bm_rings[-1])
        f1.material_index = mat_idx
        f1.smooth = False
        faces.append(f1)
    _apply_local_box_uv(faces, uv_layer, Matrix.Identity(4), uv_scale=uv_scale)
    return faces


def add_lathe(
    bm, uv_layer, profile_rz, segs=32, mat_idx=0, xform=None,
    cap_bot=True, cap_top=True, u_rep=3.0, v_scale=0.035,
    ang_start_deg=0.0, ang_end_deg=360.0,
):
    """Build full (>=24 seg) or partial-arc revolved architectural solid."""
    is_full = abs((ang_end_deg - ang_start_deg) - 360.0) < 1e-3
    segs = max(24, segs) if is_full else max(12, segs)
    if xform is None:
        xform = Matrix.Identity(4)

    arc_v = [0.0]
    for i in range(1, len(profile_rz)):
        dr = profile_rz[i][0] - profile_rz[i - 1][0]
        dz = profile_rz[i][1] - profile_rz[i - 1][1]
        arc_v.append(arc_v[-1] + math.hypot(dr, dz))

    n_cols = segs if is_full else (segs + 1)
    a0_rad = math.radians(ang_start_deg)
    da_rad = math.radians(ang_end_deg - ang_start_deg) / float(segs)

    rings = []
    for r, z in profile_rz:
        ring = []
        for s in range(n_cols):
            a = a0_rad + da_rad * s
            co = xform @ Vector((r * math.cos(a), r * math.sin(a), z))
            ring.append(bm.verts.new(co))
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0 = rings[i]
        r1 = rings[i + 1]
        v0 = arc_v[i] * v_scale
        v1 = arc_v[i + 1] * v_scale
        for s in range(segs):
            sn = (s + 1) % segs if is_full else (s + 1)
            u0 = (s / float(segs)) * u_rep
            u1 = ((s + 1) / float(segs)) * u_rep
            f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)

    if is_full and cap_bot and profile_rz[0][0] > 1e-4:
        c0 = bm.verts.new(xform @ Vector((0.0, 0.0, profile_rz[0][1])))
        r_cap = profile_rz[0][0]
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((c0, rings[0][sn], rings[0][s]))
            f.material_index = mat_idx
            f.smooth = False
            a0 = (2.0 * math.pi * s) / float(segs)
            a1 = (2.0 * math.pi * sn) / float(segs)
            sc = min(0.45, r_cap * 0.025)
            f.loops[0][uv_layer].uv = (0.5, 0.5)
            f.loops[1][uv_layer].uv = (0.5 + sc * math.cos(a1), 0.5 + sc * math.sin(a1))
            f.loops[2][uv_layer].uv = (0.5 + sc * math.cos(a0), 0.5 + sc * math.sin(a0))

    if is_full and cap_top and profile_rz[-1][0] > 1e-4:
        c1 = bm.verts.new(xform @ Vector((0.0, 0.0, profile_rz[-1][1])))
        r_cap = profile_rz[-1][0]
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((c1, rings[-1][s], rings[-1][sn]))
            f.material_index = mat_idx
            f.smooth = False
            a0 = (2.0 * math.pi * s) / float(segs)
            a1 = (2.0 * math.pi * sn) / float(segs)
            sc = min(0.45, r_cap * 0.025)
            f.loops[0][uv_layer].uv = (0.5, 0.5)
            f.loops[1][uv_layer].uv = (0.5 + sc * math.cos(a0), 0.5 + sc * math.sin(a0))
            f.loops[2][uv_layer].uv = (0.5 + sc * math.cos(a1), 0.5 + sc * math.sin(a1))


def add_tube_between(bm, uv_layer, p0, p1, r0, r1, segs=24, mat_idx=0, uv_scale=0.05, cap=True):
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


def add_curved_pipe(bm, uv_layer, pts, radius, segs=24, mat_idx=0, uv_scale=0.05, cap_start=True, cap_end=True):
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

        ring = []
        for s in range(segs):
            a = (2.0 * math.pi * s) / float(segs)
            co = p + (nvec * math.cos(a) + bvec * math.sin(a)) * radius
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


def add_sculpted_snow_drift(bm, uv_layer, cx, cy, z_base, sx, sy, height, mat_snow, seed=1, yaw_deg=0.0):
    """Build a sculpted multi-tiered curved wind-drifted snow cornice / snowbank (no crude boxes)."""
    rng = np.random.default_rng(seed)
    xf = Matrix.Translation((cx, cy, z_base)) @ Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
    nx, ny = 8, 5
    grid = []
    for iy in range(ny):
        fy = (iy / float(ny - 1)) * 2.0 - 1.0
        row = []
        for ix in range(nx):
            fx = (ix / float(nx - 1)) * 2.0 - 1.0
            edge_x = max(0.0, 1.0 - fx * fx)
            edge_y = max(0.0, 1.0 - fy * fy)
            # Asymmetric wind-carved ridge crest
            crest = (edge_x ** 0.72) * (edge_y ** 0.85)
            ripple = 1.0 + 0.14 * math.sin(fx * 3.8 + seed) + float(rng.uniform(-0.07, 0.07))
            dz = height * crest * ripple
            if ix == 0 or ix == nx - 1 or iy == 0 or iy == ny - 1:
                dz = 0.0
            px = fx * sx * 0.5
            py = fy * sy * 0.5
            row.append(bm.verts.new(xf @ Vector((px, py, dz))))
        grid.append(row)

    faces = []
    for iy in range(ny - 1):
        for ix in range(nx - 1):
            f = bm.faces.new((grid[iy][ix], grid[iy][ix + 1], grid[iy + 1][ix + 1], grid[iy + 1][ix]))
            f.material_index = mat_snow
            f.smooth = True
            faces.append(f)
    _apply_local_box_uv(faces, uv_layer, xf.inverted_safe(), uv_scale=0.03)
    return faces


# ===========================================================================
# 4. Modular Hero Sub-Assemblies (Turrets, Sensor Domes, Vent Bays, Radiators)
# ===========================================================================

def add_fo_turbolaser_turret(bm, uv, pos, yaw_deg, scale, mat_armor, mat_mach, mat_warn):
    """Heavy First Order twin-barrel turbolaser battery on chamfered octagonal barbette."""
    xf = Matrix.Translation(pos) @ Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
    # Octagonal stepped armored barbette
    oct_b = add_chamfered_ring_poly(7.6 * scale, 7.6 * scale, 2.8 * scale)
    oct_t = add_chamfered_ring_poly(6.4 * scale, 6.4 * scale, 2.3 * scale)
    add_lofted_solid(
        bm, uv,
        [[xf @ Vector((x, y, 0.0)) for (x, y) in oct_b],
         [xf @ Vector((x, y, 4.6 * scale)) for (x, y) in oct_t]],
        mat_idx=mat_armor, uv_scale=0.04, cap_bot=True, cap_top=True,
    )
    # Rotating First Order angular faceted armored turret hood
    add_tapered_box(
        bm, uv, (11.4 * scale, 12.2 * scale), (7.8 * scale, 8.6 * scale),
        4.4 * scale, 10.4 * scale, xf, mat_idx=mat_armor, bevel_w=0.28 * scale, segs=2, uv_scale=0.045,
    )
    # Armored rear counterweight bustle & targeting optics slit
    add_beveled_box(
        bm, uv, (6.2 * scale, 3.6 * scale, 3.4 * scale),
        xf @ Matrix.Translation((0.0, 5.2 * scale, 7.6 * scale)), mat_idx=mat_mach, bevel_w=0.14 * scale,
    )
    add_beveled_box(
        bm, uv, (4.2 * scale, 0.9 * scale, 0.85 * scale),
        xf @ Matrix.Translation((0.0, -4.6 * scale, 9.2 * scale)), mat_idx=mat_warn, bevel_w=0.04 * scale,
    )
    # Recessed twin elevation gun-mantlet housing
    add_beveled_box(
        bm, uv, (5.8 * scale, 3.4 * scale, 3.6 * scale),
        xf @ Matrix.Translation((0.0, -5.0 * scale, 7.2 * scale)), mat_idx=mat_mach, bevel_w=0.12 * scale,
    )
    # Twin heavy tapered 24-segment turbolaser barrels with cooling jacket collars & muzzle brakes
    for sx in (-1.75 * scale, 1.75 * scale):
        p0 = xf @ Vector((sx, -4.8 * scale, 7.3 * scale))
        p1 = xf @ Vector((sx, -17.2 * scale, 10.2 * scale))
        add_tube_between(bm, uv, p0, p1, 0.88 * scale, 0.44 * scale, segs=24, mat_idx=mat_mach, uv_scale=0.08)
        add_tube_between(
            bm, uv, p0.lerp(p1, 0.06), p0.lerp(p1, 0.40),
            1.22 * scale, 1.10 * scale, segs=24, mat_idx=mat_armor, uv_scale=0.08,
        )
        add_tube_between(
            bm, uv, p0.lerp(p1, 0.86), p0.lerp(p1, 0.96),
            0.64 * scale, 0.60 * scale, segs=24, mat_idx=mat_armor, uv_scale=0.08,
        )


def add_armored_sensor_dome(bm, uv, pos, scale, mat_armor, mat_mach, mat_frost, mat_slit, mat_warn):
    """Rooftop First Order ribbed armored sensor dome on stepped octagonal pedestal with blast cowl."""
    xf = Matrix.Translation(pos)
    # Stepped octagonal base plinth
    p0 = add_chamfered_ring_poly(14.5 * scale, 14.5 * scale, 5.2 * scale)
    p1 = add_chamfered_ring_poly(12.2 * scale, 12.2 * scale, 4.4 * scale)
    add_lofted_solid(
        bm, uv,
        [[xf @ Vector((x, y, 0.0)) for (x, y) in p0],
         [xf @ Vector((x, y, 5.2 * scale)) for (x, y) in p1]],
        mat_idx=mat_armor, uv_scale=0.03, cap_bot=True, cap_top=True,
    )
    # 32-segment ribbed armored dome sphere profile
    dome_r = 10.4 * scale
    dome_prof = []
    for i in range(11):
        ang = (math.pi * 0.5) * (i / 10.0)
        r = max(0.35 * scale, dome_r * math.cos(ang))
        z = 5.0 * scale + dome_r * 0.92 * math.sin(ang)
        dome_prof.append((r, z))
    add_lathe(bm, uv, dome_prof, segs=32, mat_idx=mat_frost, xform=xf, cap_bot=True, cap_top=True, u_rep=4.0, v_scale=0.04)
    # Equatorial recessed telemetry sensor band
    add_lathe(
        bm, uv, [(dome_r * 1.01, 5.4 * scale), (dome_r * 1.01, 7.1 * scale)],
        segs=32, mat_idx=mat_slit, xform=xf, cap_bot=False, cap_top=False, u_rep=6.0, v_scale=0.08,
    )
    # 8 Heavy radial armored meridian ribs hugging the dome
    for k in range(8):
        a = math.radians(k * 45.0)
        rxf = xf @ Matrix.Rotation(a, 4, "Z")
        for seg_i in range(4):
            t0 = seg_i / 4.0
            t1 = (seg_i + 1) / 4.0
            a0 = t0 * math.pi * 0.46
            a1 = t1 * math.pi * 0.46
            q0 = rxf @ Vector((dome_r * 1.03 * math.cos(a0), 0.0, 5.0 * scale + dome_r * 0.94 * math.sin(a0)))
            q1 = rxf @ Vector((dome_r * 1.03 * math.cos(a1), 0.0, 5.0 * scale + dome_r * 0.94 * math.sin(a1)))
            add_tube_between(bm, uv, q0, q1, 0.72 * scale, 0.58 * scale, segs=24, mat_idx=mat_armor, uv_scale=0.06)
    # Summit sensor mast & crimson obstruction beacon
    add_lathe(
        bm, uv,
        [(2.6 * scale, 14.0 * scale), (1.8 * scale, 16.5 * scale),
         (0.85 * scale, 22.5 * scale), (0.35 * scale, 26.8 * scale)],
        segs=24, mat_idx=mat_mach, xform=xf, cap_bot=True, cap_top=True,
    )
    add_lathe(
        bm, uv,
        [(0.35 * scale, 26.8 * scale), (0.78 * scale, 27.4 * scale), (0.12 * scale, 28.2 * scale)],
        segs=24, mat_idx=mat_warn, xform=xf, cap_bot=False, cap_top=True,
    )


def add_radiator_fin_bank(bm, uv, center, size_xyz, n_fins, mat_armor, mat_mach, mat_therm, yaw_deg=0.0):
    """Multi-fin beveled industrial thermal radiator assembly with glowing base heat channel."""
    sx, sy, sz = size_xyz
    xf = Matrix.Translation(center) @ Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
    # Armored manifold plinth
    add_beveled_box(bm, uv, (sx, sy, sz * 0.28), xf @ Matrix.Translation((0.0, 0.0, sz * 0.14)),
                    mat_idx=mat_armor, bevel_w=0.22, segs=1, uv_scale=0.03)
    # Glowing base thermal heat trough
    add_beveled_box(bm, uv, (sx * 0.88, sy * 0.68, sz * 0.16), xf @ Matrix.Translation((0.0, 0.0, sz * 0.34)),
                    mat_idx=mat_therm, bevel_w=0.08, segs=1, uv_scale=0.04)
    # Parallel beveled vertical radiator cooling fins
    fin_step = (sx * 0.86) / max(1, n_fins - 1)
    fin_t = min(1.35, fin_step * 0.34)
    for fi in range(n_fins):
        fx = -sx * 0.43 + fi * fin_step
        add_beveled_box(
            bm, uv, (fin_t, sy * 0.86, sz * 0.70),
            xf @ Matrix.Translation((fx, 0.0, sz * 0.63)),
            mat_idx=mat_mach, bevel_w=0.10, segs=1, uv_scale=0.04,
        )
    # Twin top structural tie-bars
    for ty in (-sy * 0.32, sy * 0.32):
        add_beveled_box(
            bm, uv, (sx * 0.94, 1.3, 1.4),
            xf @ Matrix.Translation((0.0, ty, sz * 0.94)),
            mat_idx=mat_armor, bevel_w=0.12, segs=1,
        )


def add_flank_reactor_vent_bay(bm, uv, cx, cy, cz, side_sgn, front_dir_y, mats_dict):
    """
    Build a monumental recessed glowing crimson-orange First Order armored reactor vent bay.
    front_dir_y = -1.0 for primary live-objective front bays at (+-152, -30, +72);
    front_dir_y = +1.0 for matching rear exhaust bays at (+-152, +30, +72).
    """
    MAT_ARMOR = mats_dict["armor"]
    MAT_CONC = mats_dict["conc"]
    MAT_MACH = mats_dict["mach"]
    MAT_FROST = mats_dict["frost"]
    MAT_SNOW = mats_dict["snow"]
    MAT_THERM = mats_dict["therm"]
    MAT_WARN = mats_dict["warn"]

    # Bay opens toward front_dir_y (-Y for front, +Y for rear) AND upward for dive-bomb sightlines!
    # Back bulkhead sits at y_back = cy - front_dir_y * 16.0
    y_back = cy - front_dir_y * 16.0
    y_front = cy + front_dir_y * 18.0

    # 1. Armored Lower Sill Apron & Pit Deck Floor (Z = cz - 18 .. cz - 12)
    add_beveled_box(
        bm, uv, (46.0, 36.0, 5.5),
        Matrix.Translation((cx, cy + front_dir_y * 2.0, cz - 15.0)),
        mat_idx=MAT_MACH, bevel_w=0.35, segs=1, uv_scale=0.028,
    )
    add_tapered_box(
        bm, uv, (52.0, 14.0), (46.0, 9.0), cz - 18.0, cz - 10.5,
        Matrix.Translation((cx, y_front, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.38, segs=2, uv_scale=0.025,
    )

    # 2. Heavy Left & Right Sloped Armored Blast Cheek Walls (X = cx +- 23.0)
    for xs in (-1.0, 1.0):
        add_tapered_box(
            bm, uv, (8.5, 40.0), (6.5, 30.0), cz - 16.0, cz + 18.0,
            Matrix.Translation((cx + xs * 23.5, cy - front_dir_y * 1.0, 0.0)),
            mat_idx=MAT_ARMOR, bevel_w=0.42, segs=2, uv_scale=0.025,
            top_offset_xy=(0.0, -front_dir_y * 4.0),
        )
        # Inner steel cheek cooling rib struts
        for kz in (-8.0, 0.0, 8.0):
            add_beveled_box(
                bm, uv, (3.2, 26.0, 2.4),
                Matrix.Translation((cx + xs * 19.2, cy - front_dir_y * 2.0, cz + kz)),
                mat_idx=MAT_MACH, bevel_w=0.14, segs=1,
            )
        # Crimson warning beacon pod on each outer cheek front corner
        add_beveled_box(
            bm, uv, (3.6, 3.6, 4.4),
            Matrix.Translation((cx + xs * 23.5, y_front - front_dir_y * 3.0, cz + 14.0)),
            mat_idx=MAT_MACH, bevel_w=0.15, segs=1,
        )
        add_beveled_box(
            bm, uv, (2.2, 2.2, 2.6),
            Matrix.Translation((cx + xs * 23.5, y_front - front_dir_y * 1.4, cz + 14.0)),
            mat_idx=MAT_WARN, bevel_w=0.08, segs=1,
        )

    # 3. Overhanging Armored Rear-Set Blast Brow Hood (retracted back so core is visible from above too!)
    add_tapered_box(
        bm, uv, (54.0, 24.0), (50.0, 18.0), cz + 16.0, cz + 23.5,
        Matrix.Translation((cx, y_back + front_dir_y * 9.0, 0.0)),
        mat_idx=MAT_FROST, bevel_w=0.50, segs=2, uv_scale=0.025,
    )
    add_sculpted_snow_drift(
        bm, uv, cx, y_back + front_dir_y * 8.0, cz + 23.2, 42.0, 14.0, 3.4,
        MAT_SNOW, seed=int(abs(cx) + (10 if front_dir_y < 0 else 20)),
    )

    # 4. Deep Recessed Blazing Crimson-Orange Thermal Louver Back Wall + Angled Deflector Baffles!
    add_beveled_box(
        bm, uv, (40.0, 4.0, 29.0),
        Matrix.Translation((cx, y_back + front_dir_y * 2.0, cz + 1.5)),
        mat_idx=MAT_THERM, bevel_w=0.15, segs=1, uv_scale=0.036,
    )
    # 9 vertical gunmetal thermal baffle dividers
    for bi in range(-4, 5):
        add_beveled_box(
            bm, uv, (1.8, 7.6, 30.0),
            Matrix.Translation((cx + bi * 4.6, y_back + front_dir_y * 5.2, cz + 1.5)),
            mat_idx=MAT_MACH, bevel_w=0.12, segs=1, uv_scale=0.04,
        )
    # 4 tilted horizontal armored cooling louver vanes across the glowing bay back
    for hi in (-9.0, -3.0, 3.0, 9.0):
        xf_lv = (
            Matrix.Translation((cx, y_back + front_dir_y * 6.4, cz + 1.5 + hi))
            @ Matrix.Rotation(math.radians(front_dir_y * 22.0), 4, "X")
        )
        add_beveled_box(bm, uv, (39.5, 5.2, 1.4), xf_lv, mat_idx=MAT_ARMOR, bevel_w=0.10, segs=1)

    # 5. HERO 32-SEGMENT HORIZONTAL THERMAL OSCILLATOR INDUCTION CORE DRUM RIGHT AT (cx, cy, cz)!
    # Oriented along X-axis so approaching fighters see a massive glowing ribbed plasma turbine drum!
    xf_drum = Matrix.Translation((cx, cy, cz)) @ Matrix.Rotation(math.radians(90.0), 4, "Y")
    # Glowing core plasma sleeve (length 31m along X, radius 7.6m)
    core_prof = [
        (5.4, -15.5), (7.6, -14.2), (7.6, 14.2), (5.4, 15.5),
    ]
    add_lathe(bm, uv, core_prof, segs=32, mat_idx=MAT_THERM, xform=xf_drum, cap_bot=True, cap_top=True, u_rep=4.0, v_scale=0.05)

    # 8 Heavy Beveled Gunmetal Containment Stator Flange Rings encircling the glowing plasma core!
    for rx_off in (-13.5, -9.6, -5.8, -2.0, 2.0, 5.8, 9.6, 13.5):
        ring_prof = [
            (7.4, rx_off - 1.15), (9.6, rx_off - 0.85), (9.9, rx_off - 0.35),
            (9.9, rx_off + 0.35), (9.6, rx_off + 0.85), (7.4, rx_off + 1.15),
        ]
        add_lathe(bm, uv, ring_prof, segs=32, mat_idx=MAT_MACH, xform=xf_drum, cap_bot=False, cap_top=False, u_rep=4.0, v_scale=0.06)

    # 4 Longitudinal Armored Busbar Stabilizer Rails clamping the core drum
    for a_deg in (35.0, 145.0, 215.0, 325.0):
        ar = math.radians(a_deg)
        py_r = cy + math.cos(ar) * 9.8
        pz_r = cz + math.sin(ar) * 9.8
        add_beveled_box(
            bm, uv, (32.5, 2.2, 2.2),
            Matrix.Translation((cx, py_r, pz_r)) @ Matrix.Rotation(ar, 4, "X"),
            mat_idx=MAT_ARMOR, bevel_w=0.14, segs=1,
        )

    # Twin Heavy Armored Gimbal Support Cradles anchoring drum to bay floor
    for gx in (-10.5, 10.5):
        add_tapered_box(
            bm, uv, (5.2, 16.0), (4.0, 10.0), cz - 13.0, cz - 4.5,
            Matrix.Translation((cx + gx, cy, 0.0)), mat_idx=MAT_CONC, bevel_w=0.22, segs=1,
        )

    # Side High-Pressure Coolant Feed Pipes (24 seg) entering both ends of the core drum!
    for end_s in (-1.0, 1.0):
        p_in = (cx + end_s * 14.5, cy, cz)
        p_out = (cx + end_s * 24.0, cy, cz)
        add_tube_between(bm, uv, p_in, p_out, 3.6, 4.2, segs=24, mat_idx=MAT_MACH, uv_scale=0.05)


# ===========================================================================
# 5. Master Starkiller Thermal Oscillator Fortress Builder
# ===========================================================================

def build_starkiller_oscillator_aaa(out_glb, verify_dir):
    t_start = time.time()
    clear_scene()

    tex_dir = os.path.join(verify_dir, "tex_oscillator_aaa")
    tp = generate_oscillator_textures(tex_dir)

    MAT_ARMOR = 0
    MAT_CONC = 1
    MAT_MACH = 2
    MAT_FROST = 3
    MAT_SNOW = 4
    MAT_THERM = 5
    MAT_WARN = 6
    MAT_SLIT = 7

    mats = [
        make_pbr_mat("Mat_SK_DarkTitaniumArmor", tp["armor_alb"], tp["armor_nrm"], tp["armor_orm"], nrm_strength=1.22),
        make_pbr_mat("Mat_SK_WeatheredConcrete", tp["conc_alb"], tp["conc_nrm"], tp["conc_orm"], nrm_strength=1.18),
        make_pbr_mat("Mat_SK_GunmetalMachinery", tp["mach_alb"], tp["mach_nrm"], tp["mach_orm"], nrm_strength=1.20),
        make_pbr_mat("Mat_SK_FrostArmor", tp["frost_alb"], tp["frost_nrm"], tp["frost_orm"], nrm_strength=1.12),
        make_pbr_mat("Mat_SK_AlpineSnow", tp["snow_alb"], tp["snow_nrm"], tp["snow_orm"], nrm_strength=1.05),
        make_pbr_mat("Mat_SK_ThermalCore", tp["therm_alb"], tp["therm_nrm"], emi_path=tp["therm_emi"], metallic=0.14, roughness=0.32, nrm_strength=1.10, emi_str=5.6),
        make_pbr_mat("Mat_SK_WarningRed", tp["warn_alb"], emi_path=tp["warn_emi"], metallic=0.10, roughness=0.25, emi_str=6.8),
        make_pbr_mat("Mat_SK_CommandSlit", tp["slit_alb"], emi_path=tp["slit_emi"], metallic=0.22, roughness=0.22, emi_str=3.0),
    ]
    mats_dict = {
        "armor": MAT_ARMOR,
        "conc": MAT_CONC,
        "mach": MAT_MACH,
        "frost": MAT_FROST,
        "snow": MAT_SNOW,
        "therm": MAT_THERM,
        "warn": MAT_WARN,
        "slit": MAT_SLIT,
    }

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # =======================================================================
    # ZONE 1: COLOSSAL STEPPED HEXAGONAL LOWER BUNKER PLINTH (Z = 0 .. 44m)
    #   Total Width: X in [-290.0 .. +290.0] (580.0m)
    #   Total Depth: Y in [-130.0 .. +130.0] (260.0m)
    # =======================================================================

    # 1A. Main Brutalist Chamfered Hexagonal Lower Citadel Mass (Y = -88..+126, X = -286..+286, Z = 0..44m)
    #     Leaves Y = -130..-88 open for the dramatic TFA Front Exterior Breach Trench Canyon!
    plinth_bot = [
        (-242.0, -88.0), (242.0, -88.0),
        (290.0, -34.0), (290.0, 56.0),
        (232.0, 128.0), (-232.0, 128.0),
        (-290.0, 56.0), (-290.0, -34.0),
    ]
    plinth_mid = [
        (-236.0, -85.0), (236.0, -85.0),
        (280.0, -32.0), (280.0, 54.0),
        (224.0, 121.0), (-224.0, 121.0),
        (-280.0, 54.0), (-280.0, -32.0),
    ]
    plinth_top = [
        (-224.0, -80.0), (224.0, -80.0),
        (264.0, -28.0), (264.0, 50.0),
        (210.0, 110.0), (-210.0, 110.0),
        (-264.0, 50.0), (-264.0, -28.0),
    ]
    add_lofted_solid(
        bm, uv,
        [[(x, y, 0.0) for (x, y) in plinth_bot],
         [(x, y, 16.0) for (x, y) in plinth_mid],
         [(x, y, 42.0) for (x, y) in plinth_top]],
        mat_idx=MAT_CONC, uv_scale=0.016, cap_bot=True, cap_top=True, smooth=False,
    )

    # Heavy Beveled Dark-Titanium Horizontal Armor Belt Collar wrapping Lower Plinth (Z = 36 .. 44.5m)
    belt_bot = [
        (-228.0, -83.5), (228.0, -83.5),
        (268.0, -30.0), (268.0, 52.0),
        (214.0, 113.5), (-214.0, 113.5),
        (-268.0, 52.0), (-268.0, -30.0),
    ]
    belt_top = [
        (-222.0, -79.5), (222.0, -79.5),
        (262.0, -27.5), (262.0, 49.5),
        (208.0, 108.5), (-208.0, 108.5),
        (-262.0, 49.5), (-262.0, -27.5),
    ]
    add_lofted_solid(
        bm, uv,
        [[(x, y, 36.5) for (x, y) in belt_bot],
         [(x, y, 44.5) for (x, y) in belt_top]],
        mat_idx=MAT_FROST, uv_scale=0.020, cap_bot=True, cap_top=True, smooth=False,
    )

    # 1B. TFA FRONT EXTERIOR BREACH TRENCH / FLYBY MAINTENANCE CANYON (Y = -130 .. -84, Z = 0 .. 46m)
    # Recessed trench deck slab spanning X = -246..+246, Y = -126..-84
    add_beveled_box(
        bm, uv, (486.0, 44.0, 4.2),
        Matrix.Translation((0.0, -106.0, 2.1)), mat_idx=MAT_MACH, bevel_w=0.30, segs=1, uv_scale=0.022,
    )
    # Glowing recessed thermal conduit channel running right down the center of the front breach canyon!
    add_beveled_box(
        bm, uv, (440.0, 5.2, 1.4),
        Matrix.Translation((0.0, -103.0, 4.3)), mat_idx=MAT_THERM, bevel_w=0.08, segs=1, uv_scale=0.035,
    )
    # Cross-trench armored service grate ribs over the glowing canyon channel
    for gx in range(-210, 211, 14):
        add_beveled_box(
            bm, uv, (2.6, 8.2, 1.8),
            Matrix.Translation((float(gx), -103.0, 4.9)), mat_idx=MAT_ARMOR, bevel_w=0.10, segs=1,
        )

    # Outer Sloped Brutalist Trench Retaining Walls (Port & Starboard) framing the 92m central breach entry!
    for sgn in (-1.0, 1.0):
        # Main outer front revetment wall reaching Y = -130.0m (exact 260m depth!)
        add_tapered_box(
            bm, uv, (194.0, 20.0), (186.0, 12.0), 0.0, 28.0,
            Matrix.Translation((sgn * 143.0, -120.0, 0.0)), mat_idx=MAT_CONC, bevel_w=0.60, segs=2, uv_scale=0.018,
            top_offset_xy=(0.0, 3.0),
        )
        # Beveled dark-titanium parapet armor cap & snow frosting atop outer trench revetment
        add_tapered_box(
            bm, uv, (188.0, 13.5), (182.0, 10.5), 27.5, 32.0,
            Matrix.Translation((sgn * 143.0, -117.0, 0.0)), mat_idx=MAT_FROST, bevel_w=0.40, segs=2, uv_scale=0.022,
        )
        # Sculpted snow cornice perched atop outer front revetment wall
        add_sculpted_snow_drift(
            bm, uv, sgn * 144.0, -117.0, 31.8, 152.0, 9.5, 3.2, MAT_SNOW, seed=101 if sgn < 0 else 102,
        )
        # Colossal Front Gateway Flanking Pylons (X = +-52m, Y = -119m, Z = 0..48m)
        add_tapered_box(
            bm, uv, (24.0, 24.0), (16.0, 16.0), 0.0, 46.0,
            Matrix.Translation((sgn * 54.0, -118.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.55, segs=2, uv_scale=0.024,
        )
        add_tapered_box(
            bm, uv, (17.0, 17.0), (13.0, 13.0), 45.5, 50.0,
            Matrix.Translation((sgn * 54.0, -118.0, 0.0)), mat_idx=MAT_FROST, bevel_w=0.35, segs=2,
        )
        # Glowing vertical gateway approach slit lights
        add_beveled_box(
            bm, uv, (1.8, 2.6, 26.0),
            Matrix.Translation((sgn * 43.2, -118.0, 24.0)), mat_idx=MAT_WARN, bevel_w=0.08,
        )

        # Outer Wing Corner Hexagonal Rampart Bastions tying revetment into X = +-290m prows
        add_tapered_box(
            bm, uv, (46.0, 38.0), (34.0, 28.0), 0.0, 44.0,
            Matrix.Translation((sgn * 246.0, -92.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.65, segs=2, uv_scale=0.022,
        )
        add_tapered_box(
            bm, uv, (35.0, 29.0), (29.0, 23.0), 43.5, 48.0,
            Matrix.Translation((sgn * 246.0, -92.0, 0.0)), mat_idx=MAT_FROST, bevel_w=0.38, segs=2,
        )

        # 9 Heavy Sloped Anti-Bombardment Outer Glacis Buttress Fins along front revetment (Y = -130..-122)
        for fi in range(9):
            fx = sgn * (68.0 + fi * 20.0)
            add_tapered_box(
                bm, uv, (5.2, 12.0), (3.4, 4.5), 0.0, 27.5,
                Matrix.Translation((fx, -124.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.24, segs=1,
                top_offset_xy=(0.0, 3.8),
            )

        # 11 Deep Structural Canyon Arch Buttress Ribs along the inner canyon wall (Y = -92..-82, Z = 4..44m)
        for ri in range(11):
            rx = sgn * (48.0 + ri * 18.0)
            add_tapered_box(
                bm, uv, (4.8, 12.0), (3.8, 7.2), 3.8, 43.5,
                Matrix.Translation((rx, -88.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.25, segs=1,
                top_offset_xy=(0.0, 2.2),
            )
            # Hooded crimson canyon warning light mounted between every other structural rib
            if ri % 2 == 1:
                add_beveled_box(
                    bm, uv, (4.2, 2.6, 2.4),
                    Matrix.Translation((rx - sgn * 9.0, -90.5, 29.0)), mat_idx=MAT_MACH, bevel_w=0.10,
                )
                add_beveled_box(
                    bm, uv, (3.2, 1.4, 1.2),
                    Matrix.Translation((rx - sgn * 9.0, -91.6, 28.4)), mat_idx=MAT_WARN, bevel_w=0.05,
                )

        # Recessed Glowing Thermal Radiator Strip & Louvers along the Inner Breach Trench Wall (Z = 14..26m)
        add_beveled_box(
            bm, uv, (176.0, 3.2, 9.5),
            Matrix.Translation((sgn * 142.0, -86.2, 19.5)), mat_idx=MAT_THERM, bevel_w=0.12, uv_scale=0.035,
        )
        for lv_z in (16.5, 19.5, 22.5):
            add_beveled_box(
                bm, uv, (178.0, 5.2, 1.1),
                Matrix.Translation((sgn * 142.0, -88.2, lv_z)), mat_idx=MAT_MACH, bevel_w=0.08,
            )

        # Twin Heavy 24-Segment Pressurized Coolant Pipes running along the Front Breach Canyon Wall!
        for pz_pipe in (10.5, 33.5):
            add_tube_between(
                bm, uv,
                (sgn * 44.0, -92.5, pz_pipe), (sgn * 230.0, -92.5, pz_pipe),
                1.75, 1.75, segs=24, mat_idx=MAT_MACH, uv_scale=0.05,
            )
            for fl_x in range(60, 225, 22):
                add_beveled_box(
                    bm, uv, (2.2, 4.4, 4.4),
                    Matrix.Translation((sgn * float(fl_x), -92.5, pz_pipe)), mat_idx=MAT_ARMOR, bevel_w=0.14,
                )

        # Armored Maintenance Catwalk Shelf & Perimeter Safety Rail inside the Canyon (Z = 12.5m)
        add_beveled_box(
            bm, uv, (182.0, 5.2, 1.4),
            Matrix.Translation((sgn * 140.0, -94.0, 12.2)), mat_idx=MAT_MACH, bevel_w=0.10,
        )
        add_beveled_box(
            bm, uv, (182.0, 0.5, 0.55),
            Matrix.Translation((sgn * 140.0, -96.3, 14.4)), mat_idx=MAT_ARMOR, bevel_w=0.05,
        )

        # Recessed Heavy Armored Blast Doors on the Canyon Wall (X = +-102m and +-182m)
        for bx_door in (102.0, 182.0):
            add_beveled_box(
                bm, uv, (18.0, 5.5, 18.0),
                Matrix.Translation((sgn * bx_door, -86.5, 12.5)), mat_idx=MAT_MACH, bevel_w=0.28,
            )
            for ds in (-1.0, 1.0):
                add_tapered_box(
                    bm, uv, (4.2, 8.5), (3.0, 6.2), 3.8, 22.5,
                    Matrix.Translation((sgn * bx_door + ds * 10.5, -88.5, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.22,
                )
            add_beveled_box(
                bm, uv, (16.5, 1.6, 1.3),
                Matrix.Translation((sgn * bx_door, -89.8, 21.8)), mat_idx=MAT_WARN, bevel_w=0.06,
            )

        # Outer Wing Prow End-Face Armored Louver Bay (facing +-X near X = +-284m)
        add_beveled_box(
            bm, uv, (4.2, 74.0, 16.0),
            Matrix.Translation((sgn * 276.0, 10.0, 22.0)), mat_idx=MAT_THERM, bevel_w=0.15, uv_scale=0.032,
        )
        for bi in range(-6, 7):
            add_beveled_box(
                bm, uv, (7.6, 2.2, 19.0),
                Matrix.Translation((sgn * 279.0, 10.0 + bi * 5.8, 22.0)), mat_idx=MAT_MACH, bevel_w=0.14,
            )
        add_beveled_box(
            bm, uv, (12.0, 82.0, 4.5),
            Matrix.Translation((sgn * 276.0, 10.0, 32.5)), mat_idx=MAT_FROST, bevel_w=0.35,
        )

        # Heavy Sculpted Alpine Snowbanks piled along Base Aprons (Front, Flanks, Rear)
        add_sculpted_snow_drift(bm, uv, sgn * 155.0, -128.5, 0.0, 148.0, 22.0, 12.5, MAT_SNOW, seed=201 if sgn < 0 else 202)
        add_sculpted_snow_drift(bm, uv, sgn * 282.0, 10.0, 0.0, 24.0, 96.0, 14.0, MAT_SNOW, seed=203 if sgn < 0 else 204)
        add_sculpted_snow_drift(bm, uv, sgn * 140.0, 126.5, 0.0, 160.0, 24.0, 13.5, MAT_SNOW, seed=205 if sgn < 0 else 206)

    # 1C. Central Lower Front Trench Tunnel Alcove & Overhead Viaduct Arch Ribs (X = -44..+44, Y = -114..-72)
    # Recessed lower central glowing thermal intake grate (Z = 6..36m) right beneath the Central Core Bay!
    add_beveled_box(
        bm, uv, (64.0, 5.0, 28.0),
        Matrix.Translation((0.0, -83.5, 21.0)), mat_idx=MAT_THERM, bevel_w=0.16, uv_scale=0.032,
    )
    for bi in range(-5, 6):
        add_beveled_box(
            bm, uv, (2.4, 9.2, 31.0),
            Matrix.Translation((bi * 6.0, -86.5, 21.0)), mat_idx=MAT_MACH, bevel_w=0.14,
        )
    # Colossal angled armored viaduct arch spans bridging the central front canyon gateway (Z = 34..46m)
    arch_poly = [
        (-46.0, 32.0), (-34.0, 39.5), (34.0, 39.5), (46.0, 32.0),
        (48.0, 46.5), (-48.0, 46.5),
    ]
    xf_arch = Matrix.Rotation(math.radians(90.0), 4, "X")
    for ay in (-112.0, -96.0, -82.0):
        add_prism_extrude(bm, uv, MAT_ARMOR, arch_poly, ay - 3.6, ay + 3.6, xf_arch, bevel_w=0.35, segs=1, uv_scale=0.024)
    # Central gateway red warning bar under front viaduct arch
    add_beveled_box(
        bm, uv, (56.0, 2.0, 2.2),
        Matrix.Translation((0.0, -115.8, 40.2)), mat_idx=MAT_WARN, bevel_w=0.08,
    )

    # 1D. Rear Sloped Fortress Glacis Buttresses & Rear Blast Doors (Y = +116..+130m, Z = 0..44m)
    for rx in range(-196, 197, 28):
        add_tapered_box(
            bm, uv, (6.4, 16.0), (4.2, 6.5), 0.0, 42.0,
            Matrix.Translation((float(rx), 121.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.28, segs=1,
            top_offset_xy=(0.0, -4.5),
        )
    for bx_r in (-112.0, 0.0, 112.0):
        add_beveled_box(
            bm, uv, (26.0, 6.5, 22.0),
            Matrix.Translation((bx_r, 123.0, 11.5)), mat_idx=MAT_MACH, bevel_w=0.32,
        )
        add_beveled_box(
            bm, uv, (22.0, 2.0, 1.8),
            Matrix.Translation((bx_r, 126.5, 23.2)), mat_idx=MAT_THERM, bevel_w=0.08,
        )

    # =======================================================================
    # ZONE 2: MULTI-TIERED TERRACED MIDDLE REACTOR DECK (Z = 42 .. 92m)
    # =======================================================================

    # 2A. Terrace Tier 2A: Sweeping Hexagonal Armored Reactor Deck (Z = 42 .. 66m)
    t2a_bot = [
        (-216.0, -76.0), (216.0, -76.0),
        (252.0, -26.0), (252.0, 46.0),
        (198.0, 102.0), (-198.0, 102.0),
        (-252.0, 46.0), (-252.0, -26.0),
    ]
    t2a_top = [
        (-206.0, -68.0), (206.0, -68.0),
        (240.0, -22.0), (240.0, 42.0),
        (188.0, 94.0), (-188.0, 94.0),
        (-240.0, 42.0), (-240.0, -22.0),
    ]
    add_lofted_solid(
        bm, uv,
        [[(x, y, 42.0) for (x, y) in t2a_bot],
         [(x, y, 64.0) for (x, y) in t2a_top]],
        mat_idx=MAT_ARMOR, uv_scale=0.018, cap_bot=True, cap_top=True, smooth=False,
    )
    # Crisp snow-frosted Terrace 2A upper cornice deck cap (Z = 63.5 .. 67.0m)
    t2a_cap_b = [(x * 1.015, y * 1.015) for (x, y) in t2a_top]
    t2a_cap_t = [(x * 0.985, y * 0.985) for (x, y) in t2a_top]
    add_lofted_solid(
        bm, uv,
        [[(x, y, 63.2) for (x, y) in t2a_cap_b],
         [(x, y, 67.0) for (x, y) in t2a_cap_t]],
        mat_idx=MAT_FROST, uv_scale=0.020, cap_bot=True, cap_top=True, smooth=False,
    )

    # Front Terrace 2A Recessed Shadow Gallery: Radiator Fins, Command Observation Slits & Armor Ribs!
    for sgn in (-1.0, 1.0):
        # Recessed dark mechanical shadow trench along front face of Tier 2A (X = +-52 .. +-196, Y = -73, Z = 48..61m)
        add_beveled_box(
            bm, uv, (136.0, 6.5, 11.5),
            Matrix.Translation((sgn * 122.0, -72.5, 54.5)), mat_idx=MAT_MACH, bevel_w=0.22,
        )
        # First Order armored bunker command observation slits (cool ice-white) along inner front Tier 2A
        add_beveled_box(
            bm, uv, (44.0, 2.2, 3.2),
            Matrix.Translation((sgn * 84.0, -75.4, 56.5)), mat_idx=MAT_SLIT, bevel_w=0.08, uv_scale=0.05,
        )
        # Glowing crimson-orange mid-terrace thermal exhaust slits beneath Port/Stbd Vent Bays
        add_beveled_box(
            bm, uv, (52.0, 2.4, 5.2),
            Matrix.Translation((sgn * 152.0, -75.2, 54.0)), mat_idx=MAT_THERM, bevel_w=0.08, uv_scale=0.04,
        )
        for bi in range(-5, 6):
            add_beveled_box(
                bm, uv, (1.6, 4.4, 7.6),
                Matrix.Translation((sgn * (152.0 + bi * 4.8), -76.2, 54.0)), mat_idx=MAT_ARMOR, bevel_w=0.08,
            )
        # Heavy Tier 2A Sloped Vertical Structural Buttress Fins
        for bx in (56.0, 108.0, 126.0, 178.0, 206.0):
            add_tapered_box(
                bm, uv, (6.2, 12.0), (4.4, 6.8), 42.0, 66.5,
                Matrix.Translation((sgn * bx, -75.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.26, segs=1,
                top_offset_xy=(0.0, 2.6),
            )
        # Rear Terrace 2A Buttress Ribs & Glowing Exhaust Slots
        for bx in (62.0, 114.0, 166.0):
            add_tapered_box(
                bm, uv, (6.2, 12.0), (4.4, 6.8), 42.0, 66.5,
                Matrix.Translation((sgn * bx, 98.5, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.26, segs=1,
                top_offset_xy=(0.0, -2.6),
            )
        add_beveled_box(
            bm, uv, (78.0, 2.8, 7.5),
            Matrix.Translation((sgn * 116.0, 97.5, 54.5)), mat_idx=MAT_THERM, bevel_w=0.10, uv_scale=0.035,
        )
        for bi in range(-6, 7):
            add_beveled_box(
                bm, uv, (1.8, 5.4, 9.5),
                Matrix.Translation((sgn * (116.0 + bi * 6.0), 99.0, 54.5)), mat_idx=MAT_MACH, bevel_w=0.10,
            )

        # Snow drift caps on Terrace 1->2A ledge (Z = 44.5m) & outer shoulder ledges
        add_sculpted_snow_drift(bm, uv, sgn * 246.0, 12.0, 44.2, 24.0, 68.0, 4.2, MAT_SNOW, seed=301 if sgn < 0 else 302)
        add_sculpted_snow_drift(bm, uv, sgn * 116.0, -79.5, 44.2, 72.0, 9.0, 2.8, MAT_SNOW, seed=303 if sgn < 0 else 304)
        add_sculpted_snow_drift(bm, uv, sgn * 130.0, 102.0, 44.2, 92.0, 13.0, 3.6, MAT_SNOW, seed=305 if sgn < 0 else 306)

    # 2B. Terrace Tier 2B: Stepped Upper-Middle Reactor Spine Connecting Central Core to Both Flanks (Z = 66 .. 88m)
    # Carefully leaves OPEN bays around (-152, -30, +72), (+152, -30, +72), and (0, -5, +86)!
    for sgn in (-1.0, 1.0):
        # Inner Reactor Wing Bridge Spine (X = +-66 .. +-128, Y = -22 .. +54, Z = 65 .. 86m)
        add_tapered_box(
            bm, uv, (66.0, 78.0), (58.0, 66.0), 65.0, 86.0,
            Matrix.Translation((sgn * 97.0, 16.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.65, segs=2, uv_scale=0.020,
        )
        add_tapered_box(
            bm, uv, (59.0, 67.0), (54.0, 60.0), 85.5, 89.5,
            Matrix.Translation((sgn * 97.0, 16.0, 0.0)), mat_idx=MAT_FROST, bevel_w=0.40, segs=2,
        )
        # Dorsal glowing radiator trench recessed into the Reactor Wing Spine roof (Z = 89.5..93m)
        add_beveled_box(
            bm, uv, (46.0, 16.0, 3.6),
            Matrix.Translation((sgn * 97.0, 16.0, 90.2)), mat_idx=MAT_THERM, bevel_w=0.10, uv_scale=0.036,
        )
        for bi in range(-4, 5):
            add_beveled_box(
                bm, uv, (2.2, 20.0, 5.4),
                Matrix.Translation((sgn * (97.0 + bi * 5.2), 16.0, 91.6)), mat_idx=MAT_MACH, bevel_w=0.12,
            )
        # Heavy sloped armored forward glacis buttress ramp in front of Inner Spine (X = +-97, Y = -42..-18)
        add_tapered_box(
            bm, uv, (46.0, 28.0), (36.0, 14.0), 65.0, 84.0,
            Matrix.Translation((sgn * 97.0, -34.0, 0.0)), mat_idx=MAT_CONC, bevel_w=0.48, segs=2,
            top_offset_xy=(0.0, 8.0),
        )
        # Sculpted snow cornice along Inner Spine roof shoulders
        add_sculpted_snow_drift(bm, uv, sgn * 97.0, 36.0, 89.3, 46.0, 12.0, 3.0, MAT_SNOW, seed=401 if sgn < 0 else 402)

        # Central Connector Bulkhead behind Port/Stbd Vent Bays (X = +-126..+-176, Y = -14..+14, Z = 65..92m)
        # Separates the Front Vent Bay (Y=-30) cleanly from the Rear Exhaust Louver Bay (Y=+30)!
        add_tapered_box(
            bm, uv, (54.0, 32.0), (48.0, 24.0), 65.0, 92.0,
            Matrix.Translation((sgn * 152.0, 0.0, 0.0)), mat_idx=MAT_CONC, bevel_w=0.55, segs=2, uv_scale=0.020,
        )
        add_tapered_box(
            bm, uv, (49.0, 25.0), (44.0, 20.0), 91.5, 95.5,
            Matrix.Translation((sgn * 152.0, 0.0, 0.0)), mat_idx=MAT_FROST, bevel_w=0.38, segs=2,
        )
        add_sculpted_snow_drift(bm, uv, sgn * 152.0, 0.0, 95.2, 36.0, 14.0, 3.2, MAT_SNOW, seed=405 if sgn < 0 else 406)

    # =======================================================================
    # ZONE 3: ICONIC RECESSED GLOWING CRIMSON-ORANGE REACTOR VENT BAYS
    #   Primary Live Objectives (Front, -Y Blender = +Z Godot):
    #     - Port:    (-152, -30, +72) -> World (-152, -48, -610)
    #     - Central: (   0,  -5, +86) -> World (   0, -34, -635)
    #     - Stbd:    (+152, -30, +72) -> World (+152, -48, -610)
    #   Matching Rear Exhaust Louver Bays:
    #     - Rear Port/Stbd: (+-152, +30, +72)
    # =======================================================================

    # 3A. Port & Starboard Primary Hero Reactor Vent Bays (Front, -Y = +Z Godot)
    add_flank_reactor_vent_bay(bm, uv, VENT_PORT_BL[0], VENT_PORT_BL[1], VENT_PORT_BL[2], -1.0, -1.0, mats_dict)
    add_flank_reactor_vent_bay(bm, uv, VENT_STBD_BL[0], VENT_STBD_BL[1], VENT_STBD_BL[2], 1.0, -1.0, mats_dict)

    # 3B. Matching Rear Exhaust Louver Bays at (+-152, +30, +72) for full 360-degree TFA fidelity
    add_flank_reactor_vent_bay(bm, uv, -152.0, 30.0, 72.0, -1.0, 1.0, mats_dict)
    add_flank_reactor_vent_bay(bm, uv, 152.0, 30.0, 72.0, 1.0, 1.0, mats_dict)

    # 3C. COLOSSAL CENTRAL REINFORCED THERMAL DOME / CORE HOUSING & CENTRAL CORE CATHEDRAL BAY
    #     Central Core Objective at (0.0, -5.0, +86.0) sits visibly inside the open front armored vault!
    #     Main Reinforced Dome Core rises behind/over it centered at (0.0, +24.0), peaking cleanly at Z = 155.0m!
    dome_cy = 24.0
    xf_dome = Matrix.Translation((0.0, dome_cy, 0.0))

    # Stepped Octagonal Armored Central Citadel Base Pedestal behind/around core bay (Y = +10 .. +88, Z = 65 .. 108m)
    add_tapered_box(
        bm, uv, (132.0, 82.0), (114.0, 70.0), 65.0, 108.0,
        Matrix.Translation((0.0, 48.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.85, segs=2, uv_scale=0.018,
    )
    # Twin Colossal Forward Armored Containment Cheek Jaws flanking the Central Core Cathedral Bay!
    # Leaves X = -34 .. +34m WIDE OPEN from front (-Y) right into (0, -5, +86)!
    for sgn in (-1.0, 1.0):
        add_tapered_box(
            bm, uv, (32.0, 76.0), (24.0, 58.0), 65.0, 114.0,
            Matrix.Translation((sgn * 48.0, -4.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.75, segs=2, uv_scale=0.020,
            top_offset_xy=(0.0, 8.0),
        )
        add_tapered_box(
            bm, uv, (25.0, 59.0), (20.0, 50.0), 113.5, 118.5,
            Matrix.Translation((sgn * 48.0, 4.0, 0.0)), mat_idx=MAT_FROST, bevel_w=0.45, segs=2,
        )
        add_sculpted_snow_drift(bm, uv, sgn * 48.0, 6.0, 118.2, 18.0, 38.0, 3.6, MAT_SNOW, seed=501 if sgn < 0 else 502)

        # Forward Sloped Brutalist Buttress Prow on each Jaw (Y = -56 .. -36, Z = 65 .. 96m)
        add_tapered_box(
            bm, uv, (22.0, 26.0), (14.0, 12.0), 65.0, 98.0,
            Matrix.Translation((sgn * 46.0, -46.0, 0.0)), mat_idx=MAT_CONC, bevel_w=0.48, segs=2,
            top_offset_xy=(0.0, 8.0),
        )
        # Glowing vertical intake slit + First Order command visor slit on each front jaw face
        add_beveled_box(
            bm, uv, (12.0, 2.2, 2.8),
            Matrix.Translation((sgn * 48.0, -40.8, 92.0)), mat_idx=MAT_SLIT, bevel_w=0.06, uv_scale=0.06,
        )
        add_beveled_box(
            bm, uv, (3.2, 34.0, 22.0),
            Matrix.Translation((sgn * 33.8, -6.0, 86.0)), mat_idx=MAT_THERM, bevel_w=0.12, uv_scale=0.036,
        )
        # Inner jaw dark gunmetal louver baffles facing the Central Core
        for ly in (-20.0, -12.0, -4.0, 4.0, 10.0):
            add_beveled_box(
                bm, uv, (5.5, 2.0, 26.0),
                Matrix.Translation((sgn * 32.0, ly, 86.0)), mat_idx=MAT_MACH, bevel_w=0.12,
            )

    # Central Cathedral Bay Armored Apron Floor & Forward Sloped Spillway Ramp (X = -36..+36, Y = -62..+14, Z = 64..69m)
    add_beveled_box(
        bm, uv, (72.0, 74.0, 5.0),
        Matrix.Translation((0.0, -24.0, 66.5)), mat_idx=MAT_MACH, bevel_w=0.35,
    )
    add_beveled_box(
        bm, uv, (18.0, 56.0, 1.8),
        Matrix.Translation((0.0, -34.0, 69.2)), mat_idx=MAT_THERM, bevel_w=0.08, uv_scale=0.035,
    )
    for ry_gr in range(-58, -14, 7):
        add_beveled_box(
            bm, uv, (24.0, 2.0, 2.2),
            Matrix.Translation((0.0, float(ry_gr), 69.8)), mat_idx=MAT_ARMOR, bevel_w=0.08,
        )

    # Curved Semi-Circular Recessed Glowing Back Louver Wall wrapping behind Central Core (0, -5, +86)!
    xf_core_c = Matrix.Translation((VENT_CENTER_BL[0], VENT_CENTER_BL[1], 0.0))
    add_lathe(
        bm, uv, [(26.0, 69.0), (26.0, 106.0)],
        segs=24, mat_idx=MAT_THERM, xform=xf_core_c,
        cap_bot=False, cap_top=False, u_rep=3.0, v_scale=0.04,
        ang_start_deg=10.0, ang_end_deg=170.0,
    )
    # 11 Radial Beveled Gunmetal Baffle Pillars in front of the curved glowing back wall
    for k in range(11):
        a = math.radians(15.0 + k * 15.0)
        px = VENT_CENTER_BL[0] + math.cos(a) * 23.8
        py = VENT_CENTER_BL[1] + math.sin(a) * 23.8
        add_beveled_box(
            bm, uv, (2.2, 6.2, 38.0),
            Matrix.Translation((px, py, 87.5)) @ Matrix.Rotation(a + math.pi * 0.5, 4, "Z"),
            mat_idx=MAT_MACH, bevel_w=0.14,
        )

    # HERO 36-SEGMENT VERTICAL CENTRAL THERMAL OSCILLATOR CORE COLUMN RIGHT AT (0.0, -5.0, +86.0)!
    # Blazing incandescent plasma cylinder encircled by heavy magnetic containment rings & vertical pylons!
    c_core_prof = [
        (13.5, 68.5), (12.2, 70.5), (10.6, 72.0), (10.6, 100.0), (12.2, 101.5), (13.8, 103.5), (9.5, 105.5),
    ]
    add_lathe(
        bm, uv, c_core_prof, segs=36, mat_idx=MAT_THERM, xform=xf_core_c,
        cap_bot=True, cap_top=True, u_rep=5.0, v_scale=0.045,
    )
    # 7 Stacked Beveled Gunmetal Magnetic Containment Stator Rings hugging the Central Plasma Core!
    for rz in (71.5, 76.2, 81.0, 86.0, 91.0, 95.8, 100.5):
        stator_prof = [
            (10.4, rz - 1.1), (13.8, rz - 0.8), (14.4, rz - 0.35),
            (14.4, rz + 0.35), (13.8, rz + 0.8), (10.4, rz + 1.1),
        ]
        add_lathe(
            bm, uv, stator_prof, segs=36, mat_idx=MAT_MACH, xform=xf_core_c,
            cap_bot=False, cap_top=False, u_rep=6.0, v_scale=0.06,
        )
    # 5 Heavy Armored Vertical Stabilizer Pylons around the Central Core (leaving front -Y 110-deg wide open!)
    for a_deg in (-25.0, 32.0, 90.0, 148.0, 205.0):
        ar = math.radians(a_deg)
        px = VENT_CENTER_BL[0] + math.cos(ar) * 14.5
        py = VENT_CENTER_BL[1] + math.sin(ar) * 14.5
        add_beveled_box(
            bm, uv, (3.2, 4.8, 36.5),
            Matrix.Translation((px, py, 86.5)) @ Matrix.Rotation(ar + math.pi * 0.5, 4, "Z"),
            mat_idx=MAT_ARMOR, bevel_w=0.18,
        )
    # Upper Armored Containment Collar Arch above the Central Core (open forward-upward sightline!)
    add_beveled_box(
        bm, uv, (72.0, 24.0, 7.5),
        Matrix.Translation((0.0, 6.0, 109.5)), mat_idx=MAT_ARMOR, bevel_w=0.50, segs=2,
    )
    add_beveled_box(
        bm, uv, (58.0, 3.0, 2.4),
        Matrix.Translation((0.0, -6.2, 108.5)), mat_idx=MAT_WARN, bevel_w=0.08,
    )

    # Rear Curved Thermal Exhaust Gallery on Back of Central Citadel (Y = +86m, Z = 72..104m)
    add_beveled_box(
        bm, uv, (92.0, 4.5, 24.0),
        Matrix.Translation((0.0, 84.5, 86.0)), mat_idx=MAT_THERM, bevel_w=0.15, uv_scale=0.032,
    )
    for bi in range(-7, 8):
        add_beveled_box(
            bm, uv, (2.2, 8.8, 28.0),
            Matrix.Translation((bi * 6.2, 87.5, 86.0)), mat_idx=MAT_MACH, bevel_w=0.14,
        )

    # =======================================================================
    # ZONE 4: COLOSSAL CENTRAL REINFORCED THERMAL DOME (Z = 104 .. 155.0m)
    # =======================================================================
    # 36-segment multi-tiered brutalist First Order reinforced dome housing crowning the fortress!
    dome_prof = [
        (56.0, 104.0), (55.5, 111.0), (52.0, 113.0),
        (51.5, 121.0), (53.5, 122.5), (52.5, 126.0),
        (48.0, 131.5), (42.0, 137.0), (34.5, 141.5),
        (26.0, 144.5), (27.2, 146.2), (25.5, 148.5),
        (19.0, 148.8), (18.2, 142.0),
    ]
    add_lathe(
        bm, uv, dome_prof, segs=36, mat_idx=MAT_ARMOR, xform=xf_dome,
        cap_bot=True, cap_top=True, u_rep=6.0, v_scale=0.025,
    )
    # Snow-frosted upper reinforced dome blast shroud ring (Z = 125..145m)
    frost_dome_prof = [
        (53.0, 125.2), (48.6, 131.8), (42.5, 137.4), (35.0, 142.0), (26.5, 145.0),
    ]
    add_lathe(
        bm, uv, frost_dome_prof, segs=36, mat_idx=MAT_FROST, xform=xf_dome,
        cap_bot=False, cap_top=False, u_rep=6.0, v_scale=0.028,
    )
    # Recessed Blazing Annular Crimson-Orange Thermal Cooling Ring around Dome Drum (Z = 113.5..120.5m)
    add_lathe(
        bm, uv, [(52.3, 113.2), (52.3, 120.8)], segs=36, mat_idx=MAT_THERM,
        xform=xf_dome, cap_bot=False, cap_top=False, u_rep=8.0, v_scale=0.05,
    )
    # Deep Glowing Summit Thermal Pressure Well inside Dome Crown (Z = 142..147m)
    add_lathe(
        bm, uv, [(18.4, 142.5), (18.4, 146.6), (6.0, 146.8)], segs=36, mat_idx=MAT_THERM,
        xform=xf_dome, cap_bot=False, cap_top=True, u_rep=4.0, v_scale=0.05,
    )

    # 12 Heavy Radial Stepped Armored Blast Buttress Ribs hugging the Central Reinforced Dome!
    for k in range(12):
        a = math.radians(k * 30.0 + 15.0)
        rxf = xf_dome @ Matrix.Rotation(a, 4, "Z")
        # Lower drum radial vertical armor fin
        add_tapered_box(
            bm, uv, (12.0, 5.2), (9.0, 4.0), 104.0, 126.5,
            rxf @ Matrix.Translation((53.0, 0.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.30, segs=1,
            top_offset_xy=(-1.8, 0.0),
        )
        # Upper sloped dome spine rib climbing from R=52,Z=126 to R=26,Z=147!
        p0 = rxf @ Vector((52.2, 0.0, 125.5))
        p1 = rxf @ Vector((25.5, 0.0, 147.2))
        dv = p1 - p0
        mid = (p0 + p1) * 0.5
        q = dv.normalized().to_track_quat("X", "Z")
        add_beveled_box(
            bm, uv, (dv.length, 4.2, 4.6),
            Matrix.Translation(mid) @ q.to_matrix().to_4x4(),
            mat_idx=MAT_ARMOR, bevel_w=0.22, segs=1, uv_scale=0.03,
        )
        # Secondary heat-sink baffle between main dome ribs
        a_sub = math.radians(k * 30.0)
        add_beveled_box(
            bm, uv, (5.4, 2.2, 11.5),
            xf_dome @ Matrix.Rotation(a_sub, 4, "Z") @ Matrix.Translation((53.5, 0.0, 117.0)),
            mat_idx=MAT_MACH, bevel_w=0.12,
        )

    # Crossed Heavy Armored Blast Girders spanning over Summit Thermal Pressure Well (Z = 148.5m)
    for ang_g in (0.0, 90.0):
        add_beveled_box(
            bm, uv, (46.0, 4.6, 5.2),
            xf_dome @ Matrix.Translation((0.0, 0.0, 148.8)) @ Matrix.Rotation(math.radians(ang_g), 4, "Z"),
            mat_idx=MAT_ARMOR, bevel_w=0.26, segs=1,
        )
    # Summit Master Armored Emitter / Telemetry Crown Hub peaking cleanly at EXACT Z = 155.0m!
    crown_prof = [
        (8.8, 146.5), (7.6, 150.5), (5.2, 152.2), (3.8, 154.0), (1.8, 155.0),
    ]
    add_lathe(bm, uv, crown_prof, segs=28, mat_idx=MAT_MACH, xform=xf_dome, cap_bot=True, cap_top=True)
    add_lathe(
        bm, uv, [(4.2, 152.8), (4.2, 153.8)], segs=28, mat_idx=MAT_WARN,
        xform=xf_dome, cap_bot=False, cap_top=False,
    )

    # Twin Massive Armored Thermal Relief Exhaust Stacks flanking the Central Dome (Z = 122 .. 152.0m)
    for sgn in (-1.0, 1.0):
        xf_st = Matrix.Translation((sgn * 34.0, dome_cy + 26.0, 0.0))
        st_prof = [
            (8.6, 118.0), (7.8, 134.0), (8.8, 135.5), (8.8, 138.0),
            (7.2, 139.2), (7.6, 150.0), (8.4, 151.0), (6.0, 152.0), (5.4, 146.0),
        ]
        add_lathe(bm, uv, st_prof, segs=24, mat_idx=MAT_MACH, xform=xf_st, cap_bot=True, cap_top=True)
        add_lathe(
            bm, uv, [(7.6, 142.0), (7.6, 147.0)], segs=24, mat_idx=MAT_THERM,
            xform=xf_st, cap_bot=False, cap_top=False,
        )

    # =======================================================================
    # ZONE 5: TOWERING DUAL FLANKING EXHAUST BASTION TOWERS (X = +-195m, Z -> 142m)
    # =======================================================================
    for sgn in (-1.0, 1.0):
        tx = sgn * 195.0
        ty = 6.0
        # 5A. Lower Chamfered Octagonal Armored Bastion Shaft (Z = 62 .. 104m)
        #     Inner edge at X = +-171..174m cleanly buttresses the Port/Stbd Reactor Vent Bays!
        bt_bot = add_chamfered_ring_poly(25.0, 38.0, 9.0, 10.0)
        bt_top = add_chamfered_ring_poly(20.5, 30.0, 7.5, 8.5)
        add_lofted_solid(
            bm, uv,
            [[(tx + x, ty + y, 62.0) for (x, y) in bt_bot],
             [(tx + x, ty + y, 104.0) for (x, y) in bt_top]],
            mat_idx=MAT_ARMOR, uv_scale=0.020, cap_bot=True, cap_top=True, smooth=False,
        )

        # 4 Massive Vertical Armored Corner Buttress Fins on each Bastion Tower + Glowing Slit Vents
        for xs_f in (-1.0, 1.0):
            for ys_f in (-1.0, 1.0):
                add_tapered_box(
                    bm, uv, (7.8, 10.5), (5.4, 7.2), 62.0, 108.0,
                    Matrix.Translation((tx + xs_f * 18.5, ty + ys_f * 27.5, 0.0)),
                    mat_idx=MAT_CONC, bevel_w=0.32, segs=1,
                )
        # Front & Rear Recessed Vertical Crimson-Orange Cooling Slit Galleries on Tower Faces
        for ys_v in (-1.0, 1.0):
            add_beveled_box(
                bm, uv, (18.0, 3.2, 26.0),
                Matrix.Translation((tx, ty + ys_v * 31.2, 84.0)), mat_idx=MAT_THERM, bevel_w=0.10, uv_scale=0.036,
            )
            for lv in range(-3, 4):
                add_beveled_box(
                    bm, uv, (21.0, 5.6, 1.7),
                    Matrix.Translation((tx, ty + ys_v * 32.8, 84.0 + lv * 3.8)), mat_idx=MAT_MACH, bevel_w=0.10,
                )
        # Outer Face Recessed Vertical Cooling Slits (facing +-X)
        add_beveled_box(
            bm, uv, (3.2, 34.0, 26.0),
            Matrix.Translation((tx + sgn * 21.8, ty, 84.0)), mat_idx=MAT_THERM, bevel_w=0.10, uv_scale=0.036,
        )
        for bi in range(-3, 4):
            add_beveled_box(
                bm, uv, (5.8, 2.0, 29.0),
                Matrix.Translation((tx + sgn * 23.6, ty + bi * 5.2, 84.0)), mat_idx=MAT_MACH, bevel_w=0.10,
            )

        # 5B. Overhanging Brutalist Armored Cooling Shroud Collar (Z = 100 .. 118m)
        sh_bot = add_chamfered_ring_poly(24.5, 34.0, 9.0, 10.0)
        sh_top = add_chamfered_ring_poly(22.5, 31.0, 8.2, 9.0)
        add_lofted_solid(
            bm, uv,
            [[(tx + x, ty + y, 100.0) for (x, y) in sh_bot],
             [(tx + x, ty + y, 114.0) for (x, y) in sh_bot],
             [(tx + x, ty + y, 118.5) for (x, y) in sh_top]],
            mat_idx=MAT_FROST, uv_scale=0.022, cap_bot=True, cap_top=True, smooth=False,
        )
        # Sculpted snow cornice on bastion collar deck
        add_sculpted_snow_drift(bm, uv, tx, ty - 23.0, 118.3, 28.0, 9.0, 2.6, MAT_SNOW, seed=601 if sgn < 0 else 602)
        add_sculpted_snow_drift(bm, uv, tx, ty + 23.0, 118.3, 28.0, 9.0, 2.6, MAT_SNOW, seed=603 if sgn < 0 else 604)

        # 5C. Recessed 32-Segment Circular Thermal Exhaust Turbine Well crowning each Bastion Tower (Z = 117 .. 136m)!
        xf_tw = Matrix.Translation((tx, ty, 0.0))
        well_prof = [
            (19.5, 117.5), (18.2, 126.0), (19.6, 127.5), (19.2, 133.5),
            (15.2, 134.8), (14.4, 126.0),
        ]
        add_lathe(bm, uv, well_prof, segs=32, mat_idx=MAT_ARMOR, xform=xf_tw, cap_bot=True, cap_top=True, u_rep=4.0, v_scale=0.035)
        add_lathe(
            bm, uv, [(14.6, 126.8), (14.6, 132.2), (4.5, 132.4)], segs=32, mat_idx=MAT_THERM,
            xform=xf_tw, cap_bot=False, cap_top=True, u_rep=4.0, v_scale=0.05,
        )
        # 12 Radial Heat-Sink Louver Fins gripping the Bastion Turbine Well
        for k in range(12):
            a = math.radians(k * 30.0)
            add_beveled_box(
                bm, uv, (5.2, 1.8, 15.0),
                xf_tw @ Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((19.5, 0.0, 125.5)),
                mat_idx=MAT_MACH, bevel_w=0.10,
            )
        # Crossed heavy armored blast baffle girders over the glowing bastion well
        for bx_g in (-8.5, 0.0, 8.5):
            add_beveled_box(
                bm, uv, (3.2, 32.0, 4.6),
                Matrix.Translation((tx + bx_g, ty, 135.4)), mat_idx=MAT_ARMOR, bevel_w=0.18,
            )

        # 5D. Twin Flanking 24-Segment Exhaust Stacks + Telemetry Spire peaking cleanly at Z = 142.0m
        for ys_s in (-21.0, 21.0):
            xf_fs = Matrix.Translation((tx + sgn * 8.0, ty + ys_s, 0.0))
            add_lathe(
                bm, uv,
                [(4.4, 117.0), (3.8, 134.0), (4.5, 135.2), (3.4, 136.5), (3.6, 141.5), (2.4, 141.5)],
                segs=24, mat_idx=MAT_MACH, xform=xf_fs, cap_bot=True, cap_top=True,
            )
            add_lathe(
                bm, uv, [(3.9, 130.0), (3.9, 133.5)], segs=24, mat_idx=MAT_THERM,
                xform=xf_fs, cap_bot=False, cap_top=False,
            )
        # Bastion corner aviation warning spire peaking at Z = 142.0m
        xf_sp = Matrix.Translation((tx - sgn * 14.0, ty - 22.0, 0.0))
        add_lathe(
            bm, uv, [(2.2, 118.0), (1.3, 131.0), (0.55, 140.5)],
            segs=24, mat_idx=MAT_MACH, xform=xf_sp, cap_bot=True, cap_top=True,
        )
        add_lathe(
            bm, uv, [(0.55, 140.5), (0.95, 141.2), (0.15, 142.0)],
            segs=24, mat_idx=MAT_WARN, xform=xf_sp, cap_bot=False, cap_top=True,
        )

        # 5E. TWIN COLOSSAL ARCHED 24-SEGMENT COOLANT MANIFOLD PIPELINES LINKING DOME TO BASTION TOWERS!
        for py_m in (-8.0, 34.0):
            add_curved_pipe(
                bm, uv,
                [
                    (sgn * 54.0, py_m, 108.0),
                    (sgn * 84.0, py_m, 114.0),
                    (sgn * 124.0, py_m, 112.0),
                    (sgn * 158.0, py_m, 106.0),
                    (sgn * 178.0, py_m, 98.0),
                ],
                3.2, segs=24, mat_idx=MAT_MACH, uv_scale=0.04,
            )
            # Bolted pipe expansion flange collars & vertical structural support stanchions
            for fx_p, fz_p in ((84.0, 114.0), (124.0, 112.0), (158.0, 106.0)):
                add_beveled_box(
                    bm, uv, (3.4, 8.6, 8.6),
                    Matrix.Translation((sgn * fx_p, py_m, fz_p)), mat_idx=MAT_ARMOR, bevel_w=0.22,
                )
                add_beveled_box(
                    bm, uv, (3.6, 4.4, fz_p - 86.0),
                    Matrix.Translation((sgn * fx_p, py_m, 86.0 + (fz_p - 86.0) * 0.5)),
                    mat_idx=MAT_CONC, bevel_w=0.16,
                )

    # =======================================================================
    # ZONE 6: ROOFTOP ARMORED SENSOR DOMES, RADIATOR BANKS & TURBOLASER BATTERIES
    # =======================================================================

    # 6A. 4 Rooftop First Order Armored Sensor Domes (32-segment ribbed radomes!)
    sensor_dome_specs = [
        (-96.0, -52.0, 66.5, 0.92),
        (96.0, -52.0, 66.5, 0.92),
        (-228.0, 32.0, 66.5, 0.84),
        (228.0, 32.0, 66.5, 0.84),
    ]
    for dx, dy, dz, dsc in sensor_dome_specs:
        add_armored_sensor_dome(bm, uv, (dx, dy, dz), dsc, MAT_ARMOR, MAT_MACH, MAT_FROST, MAT_SLIT, MAT_WARN)

    # 6B. 6 Rooftop Multi-Fin Industrial Radiator Arrays & Pressurized Coolant Silos
    for sgn in (-1.0, 1.0):
        # Terrace 2A outer wing radiator fin banks
        add_radiator_fin_bank(bm, uv, (sgn * 224.0, -24.0, 66.8), (24.0, 32.0, 11.5), 9, MAT_ARMOR, MAT_MACH, MAT_THERM, yaw_deg=0.0)
        # Rear terrace radiator fin banks
        add_radiator_fin_bank(bm, uv, (sgn * 116.0, 74.0, 66.8), (44.0, 18.0, 10.5), 13, MAT_ARMOR, MAT_MACH, MAT_THERM, yaw_deg=0.0)
        # Twin horizontal 24-segment pressurized thermal cryo-coolant tanks on outer rear deck (Z = 67..78m)
        for ty_tk in (58.0, 72.0):
            p0 = (sgn * 166.0, ty_tk, 72.5)
            p1 = (sgn * 204.0, ty_tk, 72.5)
            add_tube_between(bm, uv, p0, p1, 4.8, 4.8, segs=24, mat_idx=MAT_ARMOR, uv_scale=0.04)
            for cx_ring in (174.0, 185.0, 196.0):
                add_beveled_box(
                    bm, uv, (2.2, 11.0, 11.2),
                    Matrix.Translation((sgn * cx_ring, ty_tk, 72.0)), mat_idx=MAT_MACH, bevel_w=0.16,
                )

    # 6C. 14 Heavy First Order Twin-Barrel Turbolaser Battery Emplacements
    turret_specs = [
        # Front gateway pylon heavy guard batteries
        (-54.0, -118.0, 49.8, -10.0, 1.12),
        (54.0, -118.0, 49.8, 10.0, 1.12),
        # Outer front wing corner bastion batteries
        (-246.0, -92.0, 47.8, -28.0, 1.10),
        (246.0, -92.0, 47.8, 28.0, 1.10),
        # Mid-front breach revetment batteries
        (-148.0, -116.0, 31.8, -14.0, 0.92),
        (148.0, -116.0, 31.8, 14.0, 0.92),
        # Central Core Cathedral Jaw dorsal guard batteries
        (-48.0, -24.0, 118.2, -16.0, 1.05),
        (48.0, -24.0, 118.2, 16.0, 1.05),
        # Inner terrace flank defense batteries
        (-126.0, -56.0, 66.8, -20.0, 0.95),
        (126.0, -56.0, 66.8, 20.0, 0.95),
        # Outer flank prow batteries
        (-250.0, -2.0, 44.5, -88.0, 0.96),
        (250.0, -2.0, 44.5, 88.0, 0.96),
        # Rear defense batteries facing Collector Pit
        (-160.0, 88.0, 66.8, -162.0, 1.00),
        (160.0, 88.0, 66.8, 162.0, 1.00),
    ]
    for tx_t, ty_t, tz_t, yaw_t, sc_t in turret_specs:
        add_fo_turbolaser_turret(bm, uv, (tx_t, ty_t, tz_t), yaw_t, sc_t, MAT_ARMOR, MAT_MACH, MAT_WARN)

    # =======================================================================
    # FINALIZE MESH, GROUND CLEANLY AT Z = 0.000m, APPLY EDGE-SPLIT & EXPORT GLB
    # =======================================================================
    if bm.verts:
        min_z = min(v.co.z for v in bm.verts)
        if abs(min_z) > 1e-5:
            for v in bm.verts:
                v.co.z -= min_z

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("StarkillerThermalOscillatorAAA_Mesh")
    bm.to_mesh(me)
    bm.free()

    for m in mats:
        me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = True

    obj = bpy.data.objects.new("Starkiller_Thermal_Oscillator", me)
    bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)

    mod_es = obj.modifiers.new(name="EdgeSplit", type="EDGE_SPLIT")
    mod_es.use_edge_angle = True
    mod_es.split_angle = math.radians(36.0)
    mod_es.use_edge_sharp = False
    bpy.ops.object.modifier_apply(modifier="EdgeSplit")
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    tris = sum(max(0, len(p.vertices) - 2) for p in obj.data.polygons)
    verts_co = np.array([v.co[:] for v in obj.data.vertices], dtype=np.float32)
    bmin = verts_co.min(axis=0).tolist()
    bmax = verts_co.max(axis=0).tolist()
    bsize = (verts_co.max(axis=0) - verts_co.min(axis=0)).tolist()

    os.makedirs(os.path.dirname(out_glb), exist_ok=True)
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

    # Parse actual exported GLB binary header + JSON bounds to verify exact glTF/Godot Y-up dimensions
    with open(out_glb, "rb") as f:
        magic, ver, length = struct.unpack("<4sII", f.read(12))
        jlen, jtype = struct.unpack("<II", f.read(8))
        gltf = json.loads(f.read(jlen).decode("utf-8"))

    pos_mins = []
    pos_maxs = []
    gltf_tris = 0
    for mesh_j in gltf.get("meshes", []):
        for prim in mesh_j.get("primitives", []):
            pos_idx = prim.get("attributes", {}).get("POSITION")
            if pos_idx is not None:
                acc = gltf["accessors"][pos_idx]
                if "min" in acc and "max" in acc:
                    pos_mins.append(acc["min"])
                    pos_maxs.append(acc["max"])
            idx_acc = prim.get("indices")
            if idx_acc is not None:
                gltf_tris += gltf["accessors"][idx_acc]["count"] // 3

    gmin = [min(p[i] for p in pos_mins) for i in range(3)] if pos_mins else [0.0, 0.0, 0.0]
    gmax = [max(p[i] for p in pos_maxs) for i in range(3)] if pos_maxs else [0.0, 0.0, 0.0]
    gsize = [gmax[i] - gmin[i] for i in range(3)]

    def bl_to_godot_local(pt):
        return [round(pt[0], 2), round(pt[2], 2), round(-pt[1], 2)]

    def bl_to_godot_world(pt):
        gl = bl_to_godot_local(pt)
        return [
            round(GODOT_SEAT_POS[0] + gl[0], 2),
            round(GODOT_SEAT_POS[1] + gl[1], 2),
            round(GODOT_SEAT_POS[2] + gl[2], 2),
        ]

    stats = {
        "glb": out_glb,
        "size_mb": round(os.path.getsize(out_glb) / (1024.0 * 1024.0), 2),
        "tris_blender": int(tris),
        "tris_gltf": int(gltf_tris),
        "verts_blender": int(len(obj.data.vertices)),
        "images_packed": len(gltf.get("images", [])),
        "materials_count": len(gltf.get("materials", [])),
        "bbox_min_blender": [round(x, 2) for x in bmin],
        "bbox_max_blender": [round(x, 2) for x in bmax],
        "bbox_size_blender": [round(x, 2) for x in bsize],
        "bbox_min_gltf": [round(x, 2) for x in gmin],
        "bbox_max_gltf": [round(x, 2) for x in gmax],
        "bbox_size_gltf": [round(x, 2) for x in gsize],
        "vent_bays": {
            "port": {
                "blender": list(VENT_PORT_BL),
                "godot_local": bl_to_godot_local(VENT_PORT_BL),
                "godot_world": bl_to_godot_world(VENT_PORT_BL),
            },
            "center": {
                "blender": list(VENT_CENTER_BL),
                "godot_local": bl_to_godot_local(VENT_CENTER_BL),
                "godot_world": bl_to_godot_world(VENT_CENTER_BL),
            },
            "stbd": {
                "blender": list(VENT_STBD_BL),
                "godot_local": bl_to_godot_local(VENT_STBD_BL),
                "godot_world": bl_to_godot_world(VENT_STBD_BL),
            },
        },
        "build_sec": round(time.time() - t_start, 2),
    }
    print("OSCILLATOR_AAA_STATS=" + json.dumps(stats))
    os.makedirs(verify_dir, exist_ok=True)
    with open(os.path.join(verify_dir, "agent05_oscillator_stats.json"), "w", encoding="ascii") as f:
        json.dump(stats, f, indent=2)
    return out_glb, stats


# ===========================================================================
# 6. Blender 5.3 EEVEE Verification Studio (Re-imports Exported GLB!)
# ===========================================================================

def render_eevee_verification(glb_path, verify_dir):
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=glb_path)

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 960
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"

    # Crisp TFA Ilum cold late-afternoon alpine sky environment
    world = bpy.data.worlds.new("StarkillerStudioWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out_w = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    if hasattr(sky, "sun_disc"):
        sky.sun_disc = True
    sky.sun_elevation = math.radians(18.0)
    sky.sun_rotation = math.radians(142.0)
    if hasattr(sky, "air_density"):
        sky.air_density = 1.25
    if hasattr(sky, "dust_density"):
        sky.dust_density = 0.65
    bg.inputs["Strength"].default_value = 0.36
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out_w.inputs["Surface"])

    # Cool low-angle alpine key sunlight casting crisp architectural bevel highlights
    sun_d = bpy.data.lights.new("IlumSun", type="SUN")
    sun_d.energy = 2.6
    sun_d.color = (0.94, 0.96, 1.00)
    sun = bpy.data.objects.new("IlumSun", sun_d)
    sun.rotation_euler = (math.radians(58.0), math.radians(8.0), math.radians(-140.0))
    bpy.context.collection.objects.link(sun)

    # Cool alpine snow-bounce sky fill light
    fill_d = bpy.data.lights.new("SnowBounceFill", type="SUN")
    fill_d.energy = 0.65
    fill_d.color = (0.62, 0.78, 0.96)
    fill = bpy.data.objects.new("SnowBounceFill", fill_d)
    fill.rotation_euler = (math.radians(112.0), 0.0, math.radians(48.0))
    bpy.context.collection.objects.link(fill)

    # Warm crimson-orange practical point lights matching the 3 live Godot vent core OmniLights
    for idx, lpos in enumerate([(-152.0, -54.0, 96.0), (0.0, -29.0, 110.0), (152.0, -54.0, 96.0)]):
        pt_d = bpy.data.lights.new("VentGlow_%d" % idx, type="POINT")
        pt_d.energy = 320000.0
        pt_d.color = (1.0, 0.28, 0.08)
        pt_d.shadow_soft_size = 14.0
        pt_o = bpy.data.objects.new("VentGlow_%d" % idx, pt_d)
        pt_o.location = Vector(lpos)
        bpy.context.collection.objects.link(pt_o)

    # Snowy Ilum trench ground plane at Z = 0.0m
    bpy.ops.mesh.primitive_plane_add(size=4000.0, location=(0.0, 0.0, 0.0))
    snow_pl = bpy.context.active_object
    snow_pl.name = "IlumTrenchSnowFloor"
    s_mat = bpy.data.materials.new("IlumFloorSnow")
    s_mat.use_nodes = True
    s_bsdf = s_mat.node_tree.nodes.get("Principled BSDF")
    s_bsdf.inputs["Base Color"].default_value = (0.76, 0.83, 0.92, 1.0)
    s_bsdf.inputs["Roughness"].default_value = 0.88
    s_bsdf.inputs["Metallic"].default_value = 0.0
    snow_pl.data.materials.append(s_mat)

    cam_d = bpy.data.cameras.new("VerifyCam")
    cam_d.clip_start = 1.0
    cam_d.clip_end = 8000.0
    cam = bpy.data.objects.new("VerifyCam", cam_d)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam

    shots = [
        # 1. Monumental TFA 3/4 Establishing Hero Shot from approaching X-Wing corridor
        ("agent05_oscillator_hero.png", (-285.0, -490.0, 178.0), (0.0, -10.0, 62.0), 34.0),
        # 2. Dramatic Close-Up inspecting Central Core Cathedral Bay, Port Vent Bay, Breach Trench, Pipes & Turrets
        ("agent05_oscillator_closeup.png", (-128.0, -210.0, 102.0), (-36.0, -14.0, 74.0), 36.0),
    ]
    os.makedirs(verify_dir, exist_ok=True)
    for fname, cpos, ctgt, lens_mm in shots:
        cam_d.lens = lens_mm
        cam.location = Vector(cpos)
        direction = Vector(ctgt) - cam.location
        cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        out_png = os.path.join(verify_dir, fname)
        scene.render.filepath = out_png
        bpy.ops.render.render(write_still=True)
        print("RENDERED_VERIFY=" + out_png)


def main():
    out_glb, verify_dir, skip_render = parse_args()
    os.makedirs(verify_dir, exist_ok=True)
    glb_path, stats = build_starkiller_oscillator_aaa(out_glb, verify_dir)
    if not skip_render:
        render_eevee_verification(glb_path, verify_dir)
    print("BUILD_SK_OSCILLATOR_AAA=DONE")


if __name__ == "__main__":
    main()
