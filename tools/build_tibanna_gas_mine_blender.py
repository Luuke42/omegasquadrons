#!/usr/bin/env python3
r"""
Build Film-Reference AAA Star Wars Tibanna Gas Platform / Refinery in Blender 5.3
for Omega Squadrons (Godot 4 Forward Mobile Vulkan).

Coordinate Convention (Blender Z-up -> glTF/Godot Y-up via export_yup=True):
  - Main refinery deck top plane: Blender Z = 0.0  (Godot Y = 0.0)
  - Main deck diameter:           100.0 units (R = 50.0, X/Y in [-50, +50])
  - Top central spire tip:        Blender Z = +48.0 (Godot Y = +48.0)
  - Bottom extractor stalk tip:   Blender Z = -92.0 (Godot Y = -92.0)

Exports:
  C:\Users\roese\Documents\godot-squadrons\assets\env\tibanna_gas_mine.glb
Renders 2-panel verification sheet:
  <brain>\v0190_tibanna_blender_closeup.png

Usage:
  "C:\Program Files\Blender Foundation\Blender 5.3\blender.exe" --background ^
    --python C:\Users\roese\Documents\godot-squadrons\tools\build_tibanna_gas_mine_blender.py

Strictly 7-bit ASCII. Requires Blender 5.x with numpy and PIL.
"""

import math
import os
import sys
import tempfile
import time

import bpy
import bmesh
import numpy as np
from mathutils import Euler, Matrix, Vector
from PIL import Image

ROOT_DIR = r"C:\Users\roese\Documents\godot-squadrons"
OUT_GLB = os.path.join(ROOT_DIR, "assets", "env", "tibanna_gas_mine.glb")
DEFAULT_PREVIEW_PNG = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\v0190_tibanna_blender_closeup.png"
)

# Material slot indices (strictly aligned with build_materials order)
MAT_COPPER = 0
MAT_HULL = 1
MAT_STEEL = 2
MAT_GRATE = 3
MAT_WINDOWS = 4
MAT_INTAKE = 5
MAT_BEACON = 6


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    out_glb = OUT_GLB
    preview_png = DEFAULT_PREVIEW_PNG
    skip_render = False
    i = 0
    while i < len(argv):
        if argv[i] == "--out-glb" and i + 1 < len(argv):
            out_glb = os.path.abspath(argv[i + 1])
            i += 2
        elif argv[i] == "--preview-png" and i + 1 < len(argv):
            preview_png = os.path.abspath(argv[i + 1])
            i += 2
        elif argv[i] == "--skip-render":
            skip_render = True
            i += 1
        else:
            i += 1
    return out_glb, preview_png, skip_render


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ---------------------------------------------------------------------------
# Fast Vectorized Seamless PBR Noise & Normal Helpers
# ---------------------------------------------------------------------------
def _make_perm(seed=1980):
    rng = np.random.default_rng(seed)
    p = np.arange(256, dtype=np.int32)
    rng.shuffle(p)
    return np.concatenate([p, p])


PERM = _make_perm(1980)


def _h2(ix, iy, s=0):
    return (
        PERM[(PERM[(PERM[ix & 255] + (iy & 255)) & 255] + (s & 255)) & 255].astype(
            np.float32
        )
        * (1.0 / 255.0)
    )


def tile_noise2(u, v, px, py, s=0):
    """Seamless periodic value noise over [0, 1) with integer periods px, py."""
    x = u * px
    y = v * py
    ix = np.floor(x).astype(np.int32)
    iy = np.floor(y).astype(np.int32)
    fx = x - ix
    fy = y - iy
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    ix0 = ix % px
    ix1 = (ix + 1) % px
    iy0 = iy % py
    iy1 = (iy + 1) % py
    a = _h2(ix0, iy0, s)
    b = _h2(ix1, iy0, s)
    c = _h2(ix0, iy1, s)
    d = _h2(ix1, iy1, s)
    return (a + (b - a) * ux) + ((c + (d - c) * ux) - (a + (b - a) * ux)) * uy


def tile_fbm(u, v, base_px, base_py, octaves=4, s=0):
    tot = np.zeros_like(u, dtype=np.float32)
    amp = 0.5
    norm = 0.0
    px = int(base_px)
    py = int(base_py)
    for o in range(octaves):
        tot += amp * tile_noise2(u, v, px, py, s + o * 17)
        norm += amp
        px *= 2
        py *= 2
        amp *= 0.5
    return tot / max(1e-6, norm)


def height_to_normal_u8(ht, strength=6.0):
    gx = (np.roll(ht, -1, axis=1) - np.roll(ht, 1, axis=1)) * 0.5 * strength
    gy = (np.roll(ht, -1, axis=0) - np.roll(ht, 1, axis=0)) * 0.5 * strength
    nx = -gx
    ny = gy
    nz = np.ones_like(ht)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    nrm = np.stack([nx * inv * 0.5 + 0.5, ny * inv * 0.5 + 0.5, nz * inv * 0.5 + 0.5], axis=-1)
    return np.clip(nrm * 255.0, 0, 255).astype(np.uint8)


def save_png_rgb(path, arr_u8):
    Image.fromarray(arr_u8, mode="RGB").save(path, format="PNG", optimize=True, compress_level=9)


def make_grid(w, h):
    u = (np.arange(w, dtype=np.float32) + 0.5) / float(w)
    v = (np.arange(h, dtype=np.float32) + 0.5) / float(h)
    return np.meshgrid(u, v)


# ---------------------------------------------------------------------------
# Bespin Film-Reference PBR PNG Texture Suite (Packed into GLB)
# ---------------------------------------------------------------------------
def generate_textures(tex_dir):
    t0 = time.time()
    os.makedirs(tex_dir, exist_ok=True)
    tex = {}

    # =======================================================================
    # 1. Mat_Tibanna_CopperTank (1024x1024 PNG)
    #    Rich weathered Bespin burnt-copper / bronze-terracotta spun alloy
    #    Subtle refined welded plates + realistic rain/oil weathering patina
    # =======================================================================
    W, H = 1024, 1024
    uu, vv = make_grid(W, H)

    # 8 wide rolled copper armor sheets around u x 4 horizontal weld bands along v
    pu = uu * 8.0
    pv = vv * 4.0
    gu = np.floor(pu).astype(np.int32)
    gv = np.floor(pv).astype(np.int32)
    fu = pu - gu
    fv = pv - gv
    ph1 = _h2(gu % 8, gv % 4, 13)
    ph2 = _h2(gu % 8, gv % 4, 37)

    # Delicate, realistic welded metal seams (never heavy black cartoon lines!)
    seam_u = ((fu < 0.011) | (fu > 0.989)).astype(np.float32) * 0.65
    seam_v = ((fv < 0.014) | (fv > 0.986)).astype(np.float32) * 0.85
    seam = np.clip(seam_u + seam_v, 0.0, 1.0)
    bevel = (
        ((fu < 0.028) | (fu > 0.972) | (fv < 0.032) | (fv > 0.968)).astype(np.float32)
        * (1.0 - np.clip(seam * 1.4, 0.0, 1.0))
    )

    # Fine spun-metal micro-rivets along horizontal sheet welds
    rv_v = (np.abs(fv - 0.048) < 0.008) | (np.abs(fv - 0.952) < 0.008)
    rivets = (rv_v & (np.abs(((fu * 10.0) % 1.0) - 0.5) < 0.22) & (seam < 0.2)).astype(np.float32)

    # Rich Bespin atmospheric cloud-moisture vertical streaking + heat-tarnished bronze patina
    patina = tile_fbm(uu, vv, 6, 6, octaves=4, s=51)
    streaks = tile_fbm(uu, vv, 28, 3, octaves=3, s=83)
    brush_h = tile_noise2(uu, vv, 12, 192, s=109)
    micro = tile_noise2(uu, vv, 96, 96, s=127)

    # Film-reference burnt-copper / warm bronze-terracotta alloy (glows golden-amber in sunset, rich copper in daylight!)
    base_r = 0.72 + 0.055 * (ph1 - 0.5) + 0.025 * (ph2 - 0.5)
    base_g = 0.35 + 0.040 * (ph1 - 0.5) + 0.030 * (ph2 - 0.5)
    base_b = 0.14 + 0.020 * (ph1 - 0.5) + 0.015 * (ph2 - 0.5)

    # Vertical heat/condensation runoff streaks below horizontal seams
    drip = np.clip((1.0 - fv) ** 2.6 * (0.42 + 0.88 * streaks), 0.0, 1.0)
    grime = np.clip(patina * 0.58 + streaks * 0.42 - 0.24, 0.0, 1.0)
    weather = np.clip(grime * 0.58 + drip * 0.46, 0.0, 0.85)

    # Dark oxidized bronze-umber patina
    gr_r, gr_g, gr_b = 0.27, 0.13, 0.06
    c_r = base_r * (1.0 - weather * 0.46) + gr_r * (weather * 0.46)
    c_g = base_g * (1.0 - weather * 0.50) + gr_g * (weather * 0.50)
    c_b = base_b * (1.0 - weather * 0.48) + gr_b * (weather * 0.48)

    # Subtle welded groove shading + warm golden bevel catchlight + circumferential spun-metal grain
    c_r = c_r * (1.0 - seam * 0.28) + bevel * 0.048 + (brush_h - 0.5) * 0.028 + rivets * 0.032
    c_g = c_g * (1.0 - seam * 0.30) + bevel * 0.030 + (brush_h - 0.5) * 0.018 + rivets * 0.022
    c_b = c_b * (1.0 - seam * 0.30) + bevel * 0.014 + (brush_h - 0.5) * 0.010 + rivets * 0.012

    cop_alb = np.clip(np.stack([c_r, c_g, c_b], axis=-1) * 255.0, 16, 245).astype(np.uint8)
    cop_ht = np.clip(
        0.55
        + 0.045 * (ph1 - 0.5)
        - 0.22 * seam
        + 0.045 * bevel
        + 0.11 * rivets
        + 0.028 * (brush_h - 0.5)
        + 0.020 * (micro - 0.5),
        0.0,
        1.0,
    )
    cop_nrm = height_to_normal_u8(cop_ht, strength=5.6)
    cop_ao = np.clip(0.96 - 0.28 * seam - 0.14 * weather - 0.06 * rivets, 0.48, 1.0)
    cop_rgh = np.clip(0.33 + 0.16 * weather + 0.05 * (ph2 - 0.5) + 0.12 * seam - 0.05 * bevel, 0.28, 0.56)
    cop_met = np.clip(0.58 - 0.14 * weather - 0.14 * seam + 0.06 * (ph1 - 0.5) + 0.05 * bevel, 0.40, 0.68)
    cop_orm = np.clip(np.stack([cop_ao, cop_rgh, cop_met], axis=-1) * 255.0, 0, 255).astype(np.uint8)

    tex["copper"] = {
        "alb": os.path.join(tex_dir, "tibanna_copper_alb.png"),
        "nrm": os.path.join(tex_dir, "tibanna_copper_nrm.png"),
        "orm": os.path.join(tex_dir, "tibanna_copper_orm.png"),
    }
    save_png_rgb(tex["copper"]["alb"], cop_alb)
    save_png_rgb(tex["copper"]["nrm"], cop_nrm)
    save_png_rgb(tex["copper"]["orm"], cop_orm)

    # =======================================================================
    # 2. Mat_Tibanna_HullSandstone (1024x1024 PNG)
    #    Weathered Bespin sandstone-bronze / warm ochre-titanium armor plating
    # =======================================================================
    h_rows = 8
    h_cols = 6
    ry = vv * h_rows
    gi_y = np.floor(ry).astype(np.int32)
    fy = ry - gi_y
    stagger = (gi_y % 2) * 0.5
    rx = (uu * h_cols + stagger) % h_cols
    gi_x = np.floor(rx).astype(np.int32)
    fx = rx - gi_x

    hp1 = _h2(gi_x % h_cols, gi_y % h_rows, 21)
    hp2 = _h2(gi_x % h_cols, gi_y % h_rows, 47)

    # Subtle architectural sub-panels (monumental scale, never noisy small bricks!)
    sub_mask = (hp2 > 0.52).astype(np.float32)
    sub_seam = (
        ((np.abs(fx - 0.5) < 0.010) | (np.abs(fy - 0.5) < 0.012)).astype(np.float32) * sub_mask * 0.55
    )
    h_seam1 = ((fx < 0.013) | (fx > 0.987) | (fy < 0.016) | (fy > 0.984)).astype(np.float32)
    h_seam = np.clip(h_seam1 + sub_seam, 0.0, 1.0)
    h_bevel = (
        ((fx < 0.028) | (fx > 0.972) | (fy < 0.034) | (fy > 0.966)).astype(np.float32)
        * (1.0 - h_seam1)
    )

    # Recessed industrial maintenance panels & cooling louvers on select plates
    hatch_pick = (hp1 > 0.78).astype(np.float32)
    in_hatch = ((fx > 0.24) & (fx < 0.76) & (fy > 0.24) & (fy < 0.76)).astype(np.float32) * hatch_pick
    hatch_edge = (
        (
            ((np.abs(fx - 0.24) < 0.014) | (np.abs(fx - 0.76) < 0.014)) & (fy > 0.22) & (fy < 0.78)
            | ((np.abs(fy - 0.24) < 0.016) | (np.abs(fy - 0.76) < 0.016)) & (fx > 0.22) & (fx < 0.78)
        ).astype(np.float32)
        * hatch_pick
    )
    vent_pick = ((hp1 > 0.14) & (hp1 < 0.27)).astype(np.float32)
    in_vent = ((fx > 0.20) & (fx < 0.80) & (fy > 0.26) & (fy < 0.74)).astype(np.float32) * vent_pick
    vent_slat = (np.sin(fy * 6.0 * 2.0 * math.pi) > 0.25).astype(np.float32) * in_vent

    h_fbm = tile_fbm(uu, vv, 6, 6, octaves=4, s=61)
    h_streak = tile_fbm(uu, vv, 20, 4, octaves=3, s=97)
    h_grime = np.clip(h_fbm * 0.52 + h_streak * 0.48 - 0.20, 0.0, 1.0)

    # Warm weathered Bespin sandstone-bronze / champagne-ochre hull alloy
    hull_r = 0.62 + 0.065 * (hp1 - 0.5) + 0.025 * (hp2 - 0.5)
    hull_g = 0.49 + 0.055 * (hp1 - 0.5) + 0.020 * (hp2 - 0.5)
    hull_b = 0.36 + 0.042 * (hp1 - 0.5) + 0.016 * (hp2 - 0.5)

    hg_r, hg_g, hg_b = 0.27, 0.20, 0.14
    hull_r = hull_r * (1.0 - h_grime * 0.38) + hg_r * (h_grime * 0.38)
    hull_g = hull_g * (1.0 - h_grime * 0.40) + hg_g * (h_grime * 0.40)
    hull_b = hull_b * (1.0 - h_grime * 0.40) + hg_b * (h_grime * 0.40)

    dark_fac = 1.0 - h_seam * 0.29 - hatch_edge * 0.30 - vent_slat * 0.36 - in_hatch * 0.06
    hull_r = hull_r * dark_fac + h_bevel * 0.044
    hull_g = hull_g * dark_fac + h_bevel * 0.036
    hull_b = hull_b * dark_fac + h_bevel * 0.028

    hull_alb = np.clip(np.stack([hull_r, hull_g, hull_b], axis=-1) * 255.0, 18, 236).astype(np.uint8)
    hull_ht = np.clip(
        0.55
        + 0.065 * (hp1 - 0.5)
        - 0.24 * h_seam
        + 0.045 * h_bevel
        - 0.11 * in_hatch
        - 0.18 * hatch_edge
        - 0.22 * vent_slat
        + 0.025 * (h_fbm - 0.5),
        0.0,
        1.0,
    )
    hull_nrm = height_to_normal_u8(hull_ht, strength=6.2)
    hull_ao = np.clip(0.95 - 0.32 * h_seam - 0.26 * vent_slat - 0.16 * h_grime, 0.44, 1.0)
    hull_rgh = np.clip(0.45 + 0.16 * h_grime + 0.14 * h_seam + 0.05 * (hp2 - 0.5), 0.34, 0.72)
    hull_met = np.clip(0.45 - 0.12 * h_grime - 0.14 * h_seam + 0.07 * (hp1 - 0.5), 0.26, 0.58)
    hull_orm = np.clip(np.stack([hull_ao, hull_rgh, hull_met], axis=-1) * 255.0, 0, 255).astype(np.uint8)

    tex["hull"] = {
        "alb": os.path.join(tex_dir, "tibanna_hull_alb.png"),
        "nrm": os.path.join(tex_dir, "tibanna_hull_nrm.png"),
        "orm": os.path.join(tex_dir, "tibanna_hull_orm.png"),
    }
    save_png_rgb(tex["hull"]["alb"], hull_alb)
    save_png_rgb(tex["hull"]["nrm"], hull_nrm)
    save_png_rgb(tex["hull"]["orm"], hull_orm)

    # =======================================================================
    # 3. Mat_Tibanna_DarkSteel (1024x1024 PNG)
    #    Weathered dark industrial bronze-gunmetal / oxidized cast steel
    # =======================================================================
    s_fbm = tile_fbm(uu, vv, 10, 10, octaves=4, s=141)
    s_brush = tile_noise2(uu, vv, 160, 24, s=163)
    s_rib = (((vv * 16.0) % 1.0) < 0.09).astype(np.float32)
    s_col = (((uu * 12.0) % 1.0) < 0.04).astype(np.float32)
    s_seam = np.clip(s_rib * 0.7 + s_col * 0.85, 0.0, 1.0)
    s_rust = np.clip((s_fbm - 0.54) * 2.4, 0.0, 1.0)

    st_r = (0.25 + 0.06 * (s_fbm - 0.5) + 0.03 * (s_brush - 0.5)) * (1.0 - s_seam * 0.30)
    st_g = (0.22 + 0.05 * (s_fbm - 0.5) + 0.025 * (s_brush - 0.5)) * (1.0 - s_seam * 0.30)
    st_b = (0.20 + 0.045 * (s_fbm - 0.5) + 0.022 * (s_brush - 0.5)) * (1.0 - s_seam * 0.30)

    st_r = st_r * (1.0 - s_rust * 0.32) + 0.38 * (s_rust * 0.32)
    st_g = st_g * (1.0 - s_rust * 0.32) + 0.21 * (s_rust * 0.32)
    st_b = st_b * (1.0 - s_rust * 0.32) + 0.11 * (s_rust * 0.32)

    steel_alb = np.clip(np.stack([st_r, st_g, st_b], axis=-1) * 255.0, 16, 165).astype(np.uint8)
    steel_ht = np.clip(0.55 + 0.14 * s_rib - 0.22 * s_col + 0.08 * (s_fbm - 0.5) + 0.04 * (s_brush - 0.5), 0.0, 1.0)
    steel_nrm = height_to_normal_u8(steel_ht, strength=6.0)
    steel_ao = np.clip(0.92 - 0.32 * s_col - 0.16 * s_rust, 0.44, 1.0)
    steel_rgh = np.clip(0.39 + 0.18 * s_rust + 0.10 * (s_fbm - 0.5) + 0.10 * s_col, 0.28, 0.72)
    steel_met = np.clip(0.76 - 0.26 * s_rust - 0.12 * s_col, 0.40, 0.86)
    steel_orm = np.clip(np.stack([steel_ao, steel_rgh, steel_met], axis=-1) * 255.0, 0, 255).astype(np.uint8)

    tex["steel"] = {
        "alb": os.path.join(tex_dir, "tibanna_steel_alb.png"),
        "nrm": os.path.join(tex_dir, "tibanna_steel_nrm.png"),
        "orm": os.path.join(tex_dir, "tibanna_steel_orm.png"),
    }
    save_png_rgb(tex["steel"]["alb"], steel_alb)
    save_png_rgb(tex["steel"]["nrm"], steel_nrm)
    save_png_rgb(tex["steel"]["orm"], steel_orm)

    # =======================================================================
    # 4. Mat_Tibanna_DeckGrate (1024x1024 PNG)
    #    Industrial refinery deck grating + sandstone walkway framing + worn ochre striping
    # =======================================================================
    g_tx = (uu * 8.0) % 1.0
    g_ty = (vv * 8.0) % 1.0
    frame = ((g_tx < 0.075) | (g_tx > 0.925) | (g_ty < 0.075) | (g_ty > 0.925)).astype(np.float32)
    d1 = np.abs(((uu * 64.0 + vv * 64.0) % 1.0) - 0.5) < 0.18
    d2 = np.abs(((uu * 64.0 - vv * 64.0) % 1.0) - 0.5) < 0.18
    bar = (d1 | d2).astype(np.float32) * (1.0 - frame)
    hole = (1.0 - bar) * (1.0 - frame)

    stripe = (((g_tx > 0.075) & (g_tx < 0.125)) | ((g_ty > 0.075) & (g_ty < 0.125))).astype(np.float32)
    g_wear = tile_fbm(uu, vv, 12, 12, octaves=4, s=181)
    stripe_vis = stripe * (g_wear > 0.36).astype(np.float32)

    gr_r = 0.33 * bar + 0.11 * hole + 0.46 * frame
    gr_g = 0.28 * bar + 0.10 * hole + 0.38 * frame
    gr_b = 0.23 * bar + 0.09 * hole + 0.30 * frame

    gr_r = gr_r * (1.0 - stripe_vis * 0.72) + 0.78 * (stripe_vis * 0.72)
    gr_g = gr_g * (1.0 - stripe_vis * 0.72) + 0.52 * (stripe_vis * 0.72)
    gr_b = gr_b * (1.0 - stripe_vis * 0.72) + 0.14 * (stripe_vis * 0.72)

    oil = np.clip((g_wear - 0.58) * 2.2, 0.0, 0.55)
    gr_r *= 1.0 - oil * 0.45
    gr_g *= 1.0 - oil * 0.45
    gr_b *= 1.0 - oil * 0.45

    grate_alb = np.clip(np.stack([gr_r, gr_g, gr_b], axis=-1) * 255.0, 12, 225).astype(np.uint8)
    grate_ht = np.clip(0.22 + 0.42 * bar + 0.62 * frame - 0.10 * oil, 0.0, 1.0)
    grate_nrm = height_to_normal_u8(grate_ht, strength=7.2)
    grate_ao = np.clip(0.95 - 0.55 * hole - 0.12 * oil, 0.32, 1.0)
    grate_rgh = np.clip(0.46 + 0.22 * hole - 0.10 * frame + 0.14 * oil, 0.32, 0.78)
    grate_met = np.clip(0.68 - 0.35 * hole - 0.30 * stripe_vis, 0.18, 0.78)
    grate_orm = np.clip(np.stack([grate_ao, grate_rgh, grate_met], axis=-1) * 255.0, 0, 255).astype(np.uint8)

    tex["grate"] = {
        "alb": os.path.join(tex_dir, "tibanna_grate_alb.png"),
        "nrm": os.path.join(tex_dir, "tibanna_grate_nrm.png"),
        "orm": os.path.join(tex_dir, "tibanna_grate_orm.png"),
    }
    save_png_rgb(tex["grate"]["alb"], grate_alb)
    save_png_rgb(tex["grate"]["nrm"], grate_nrm)
    save_png_rgb(tex["grate"]["orm"], grate_orm)

    # =======================================================================
    # 5. Mat_Tibanna_Windows_Emissive (1024x512 PNG)
    #    Crisp recessed Bespin golden-amber refinery viewport galleries
    # =======================================================================
    WW, WH = 1024, 512
    wu, wv = make_grid(WW, WH)

    win_cols = 48
    cx = wu * win_cols
    col_id = np.floor(cx).astype(np.int32) % win_cols
    fx_w = cx - np.floor(cx)

    row_top = (wv > 0.15) & (wv < 0.45)
    row_bot = (wv > 0.55) & (wv < 0.85)
    in_row = row_top | row_bot
    row_id = np.where(row_top, 0, 1).astype(np.int32)

    wide_pier = ((col_id % 6) == 0) & ((fx_w < 0.34) | (fx_w > 0.66))
    thin_mull = (fx_w < 0.17) | (fx_w > 0.83)
    mullion = (thin_mull | wide_pier | (~in_row)).astype(np.float32)
    glass = 1.0 - mullion

    seed_lit = _h2(col_id, row_id * 7 + 3, 211)
    seed_hue = _h2(col_id, row_id * 13 + 5, 229)
    lit_bright = ((seed_lit > 0.40).astype(np.float32) * 1.0
                  + ((seed_lit > 0.22) & (seed_lit <= 0.40)).astype(np.float32) * 0.46)
    local_v = np.where(row_top, (wv - 0.15) / 0.30, (wv - 0.55) / 0.30)
    local_v = np.clip(local_v, 0.0, 1.0)
    pane_grad = 0.72 + 0.32 * np.sin(local_v * math.pi)
    glow = glass * lit_bright * pane_grad

    e_r = glow * (0.98 + 0.02 * seed_hue)
    e_g = glow * (0.48 + 0.38 * seed_hue)
    e_b = glow * (0.10 + 0.36 * (seed_hue ** 1.6))

    w_ar = 0.14 * mullion + (0.08 + 0.82 * e_r) * glass
    w_ag = 0.12 * mullion + (0.08 + 0.66 * e_g) * glass
    w_ab = 0.11 * mullion + (0.09 + 0.42 * e_b) * glass

    win_alb = np.clip(np.stack([w_ar, w_ag, w_ab], axis=-1) * 255.0, 8, 250).astype(np.uint8)
    win_emi = np.clip(np.stack([e_r, e_g, e_b], axis=-1) * 255.0, 0, 255).astype(np.uint8)
    win_ht = np.clip(0.82 * mullion + 0.18 * glass, 0.0, 1.0)
    win_nrm = height_to_normal_u8(win_ht, strength=6.5)
    win_ao = np.clip(0.95 * mullion + 0.78 * glass, 0.4, 1.0)
    win_rgh = np.clip(0.46 * mullion + 0.12 * glass, 0.08, 0.60)
    win_met = np.clip(0.74 * mullion + 0.10 * glass, 0.05, 0.82)
    win_orm = np.clip(np.stack([win_ao, win_rgh, win_met], axis=-1) * 255.0, 0, 255).astype(np.uint8)

    tex["windows"] = {
        "alb": os.path.join(tex_dir, "tibanna_windows_alb.png"),
        "nrm": os.path.join(tex_dir, "tibanna_windows_nrm.png"),
        "orm": os.path.join(tex_dir, "tibanna_windows_orm.png"),
        "emi": os.path.join(tex_dir, "tibanna_windows_emi.png"),
    }
    save_png_rgb(tex["windows"]["alb"], win_alb)
    save_png_rgb(tex["windows"]["nrm"], win_nrm)
    save_png_rgb(tex["windows"]["orm"], win_orm)
    save_png_rgb(tex["windows"]["emi"], win_emi)

    # =======================================================================
    # 6. Mat_Tibanna_Intake_Emissive (512x512 PNG)
    #    Dark steel lower suction conduit vents with subtle cyan-amber Tibanna glow
    # =======================================================================
    IW, IH = 512, 512
    iu, iv = make_grid(IW, IH)
    slat_y = (iv * 20.0) % 1.0
    slat_x = (iu * 4.0) % 1.0
    in_slot = ((slat_y > 0.24) & (slat_y < 0.76) & (slat_x > 0.14) & (slat_x < 0.86)).astype(np.float32)
    bar_m = 1.0 - in_slot
    edge_dist = np.abs(slat_x - 0.5) * 2.0
    amber_mix = np.clip((edge_dist - 0.35) * 1.4, 0.0, 1.0)
    i_pulse = 0.75 + 0.25 * tile_noise2(iu, iv, 8, 24, s=241)
    ie_r = in_slot * i_pulse * (0.28 * (1.0 - amber_mix) + 0.96 * amber_mix)
    ie_g = in_slot * i_pulse * (0.86 * (1.0 - amber_mix) + 0.64 * amber_mix)
    ie_b = in_slot * i_pulse * (0.84 * (1.0 - amber_mix) + 0.24 * amber_mix)

    ia_r = 0.19 * bar_m + (0.14 + 0.45 * ie_r) * in_slot
    ia_g = 0.18 * bar_m + (0.22 + 0.45 * ie_g) * in_slot
    ia_b = 0.17 * bar_m + (0.24 + 0.45 * ie_b) * in_slot

    tex["intake"] = {
        "alb": os.path.join(tex_dir, "tibanna_intake_alb.png"),
        "nrm": os.path.join(tex_dir, "tibanna_intake_nrm.png"),
        "orm": os.path.join(tex_dir, "tibanna_intake_orm.png"),
        "emi": os.path.join(tex_dir, "tibanna_intake_emi.png"),
    }
    save_png_rgb(tex["intake"]["alb"], np.clip(np.stack([ia_r, ia_g, ia_b], axis=-1) * 255.0, 10, 240).astype(np.uint8))
    save_png_rgb(tex["intake"]["emi"], np.clip(np.stack([ie_r, ie_g, ie_b], axis=-1) * 255.0, 0, 255).astype(np.uint8))
    save_png_rgb(tex["intake"]["nrm"], height_to_normal_u8(0.80 * bar_m + 0.20 * in_slot, strength=6.5))
    save_png_rgb(
        tex["intake"]["orm"],
        np.clip(
            np.stack([0.92 * bar_m + 0.75 * in_slot, 0.44 * bar_m + 0.20 * in_slot, 0.76 * bar_m + 0.15 * in_slot], axis=-1)
            * 255.0,
            0,
            255,
        ).astype(np.uint8),
    )

    # =======================================================================
    # 7. Mat_Tibanna_Beacon_Emissive (256x256 PNG)
    #    Aviation warning beacons (red-amber glowing lens + dark bezel base)
    # =======================================================================
    BW, BH = 256, 256
    bu, bv = make_grid(BW, BH)
    lens = (bv > 0.22).astype(np.float32)
    rib_b = (np.abs(np.sin(bu * 6.0 * math.pi)) < 0.08).astype(np.float32) * (bv < 0.75).astype(np.float32)
    b_glow = lens * (1.0 - rib_b * 0.45)
    be_r = b_glow * 1.00
    be_g = b_glow * (0.28 + 0.28 * bv)
    be_b = b_glow * 0.07
    ba_r = 0.20 * (1.0 - lens) + 0.96 * lens
    ba_g = 0.18 * (1.0 - lens) + 0.34 * lens
    ba_b = 0.17 * (1.0 - lens) + 0.10 * lens

    tex["beacon"] = {
        "alb": os.path.join(tex_dir, "tibanna_beacon_alb.png"),
        "orm": os.path.join(tex_dir, "tibanna_beacon_orm.png"),
        "emi": os.path.join(tex_dir, "tibanna_beacon_emi.png"),
    }
    save_png_rgb(tex["beacon"]["alb"], np.clip(np.stack([ba_r, ba_g, ba_b], axis=-1) * 255.0, 10, 255).astype(np.uint8))
    save_png_rgb(tex["beacon"]["emi"], np.clip(np.stack([be_r, be_g, be_b], axis=-1) * 255.0, 0, 255).astype(np.uint8))
    save_png_rgb(
        tex["beacon"]["orm"],
        np.clip(
            np.stack([np.ones_like(bu) * 0.95, 0.42 * (1.0 - lens) + 0.14 * lens, 0.78 * (1.0 - lens) + 0.08 * lens], axis=-1)
            * 255.0,
            0,
            255,
        ).astype(np.uint8),
    )

    print("Generated 7 Bespin Tibanna PBR PNG texture sets in %.2fs" % (time.time() - t0))
    return tex


_IMG_CACHE = {}


def load_packed_image(path, colorspace):
    key = (path, colorspace)
    if key not in _IMG_CACHE:
        img = bpy.data.images.load(path)
        img.colorspace_settings.name = colorspace
        img.pack()
        _IMG_CACHE[key] = img
    return _IMG_CACHE[key]


def build_pbr_mat(name, tdict, emit_strength=0.0, normal_strength=1.12):
    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (220, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    t_alb = nt.nodes.new("ShaderNodeTexImage")
    t_alb.location = (-360, 260)
    t_alb.image = load_packed_image(tdict["alb"], "sRGB")
    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    if "orm" in tdict:
        t_orm = nt.nodes.new("ShaderNodeTexImage")
        t_orm.location = (-360, 0)
        t_orm.image = load_packed_image(tdict["orm"], "Non-Color")
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        sep.location = (-60, 20)
        nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    if "nrm" in tdict:
        t_nrm = nt.nodes.new("ShaderNodeTexImage")
        t_nrm.location = (-360, -260)
        t_nrm.image = load_packed_image(tdict["nrm"], "Non-Color")
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (-60, -240)
        nmap.inputs["Strength"].default_value = normal_strength
        nt.links.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if "emi" in tdict and emit_strength > 0.0:
        t_emi = nt.nodes.new("ShaderNodeTexImage")
        t_emi.location = (-360, -520)
        t_emi.image = load_packed_image(tdict["emi"], "sRGB")
        nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emit_strength

    return mat


def build_materials(tex):
    return [
        build_pbr_mat("Mat_Tibanna_CopperTank", tex["copper"], emit_strength=0.0, normal_strength=1.05),
        build_pbr_mat("Mat_Tibanna_HullSandstone", tex["hull"], emit_strength=0.0, normal_strength=1.15),
        build_pbr_mat("Mat_Tibanna_DarkSteel", tex["steel"], emit_strength=0.0, normal_strength=1.10),
        build_pbr_mat("Mat_Tibanna_DeckGrate", tex["grate"], emit_strength=0.0, normal_strength=1.22),
        build_pbr_mat("Mat_Tibanna_Windows_Emissive", tex["windows"], emit_strength=5.2, normal_strength=1.15),
        build_pbr_mat("Mat_Tibanna_Intake_Emissive", tex["intake"], emit_strength=3.2, normal_strength=1.15),
        build_pbr_mat("Mat_Tibanna_Beacon_Emissive", tex["beacon"], emit_strength=7.8, normal_strength=0.0),
    ]


# ---------------------------------------------------------------------------
# Lean, Precision Hard-Surface & Architectural BMesh Primitives
# ---------------------------------------------------------------------------
def _set_box_uv_on_faces(faces, uv_layer, scale=0.065):
    for f in faces:
        f.normal_update()
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            p = loop.vert.co
            if az >= ax and az >= ay:
                loop[uv_layer].uv = (p.x * scale, p.y * scale)
            elif ax >= ay and ax >= az:
                loop[uv_layer].uv = (p.y * scale, p.z * scale)
            else:
                loop[uv_layer].uv = (p.x * scale, p.z * scale)


def add_lathe(
    bm,
    uv_layer,
    profile,
    segs=32,
    center=(0.0, 0.0, 0.0),
    u_tile=4.0,
    v_scale=0.06,
    cap_bot_mat=None,
    cap_top_mat=None,
    planar_cap_scale=0.055,
    angle_offset=0.0,
    transform=None,
):
    """Revolve ascending (r, z, mat[, u_tile[, v_mode]]) profile around +Z with seamless loop UVs."""
    cx, cy, cz = center
    n_rings = len(profile)
    rings = []
    arc = [0.0] * n_rings
    for k in range(1, n_rings):
        dr = profile[k][0] - profile[k - 1][0]
        dz = profile[k][1] - profile[k - 1][1]
        arc[k] = arc[k - 1] + math.hypot(dr, dz)

    for k in range(n_rings):
        r = profile[k][0]
        z = profile[k][1]
        if r < 1e-4:
            p = Vector((cx, cy, cz + z))
            if transform is not None:
                p = transform @ p
            rings.append([bm.verts.new(p)])
        else:
            ring = []
            for i in range(segs):
                ang = angle_offset + (2.0 * math.pi * i) / float(segs)
                p = Vector((cx + r * math.cos(ang), cy + r * math.sin(ang), cz + z))
                if transform is not None:
                    p = transform @ p
                ring.append(bm.verts.new(p))
            rings.append(ring)

    new_faces = []
    for k in range(n_rings - 1):
        spec = profile[k]
        mat_idx = spec[2]
        seg_u = spec[3] if len(spec) > 3 and spec[3] is not None else u_tile
        v_mode = spec[4] if len(spec) > 4 and spec[4] is not None else "arc"
        r0_verts = rings[k]
        r1_verts = rings[k + 1]
        r0_rad = profile[k][0]
        r1_rad = profile[k + 1][0]

        if v_mode == "01":
            v0, v1 = 0.0, 1.0
        else:
            v0, v1 = arc[k] * v_scale, arc[k + 1] * v_scale

        if len(r0_verts) == 1 and len(r1_verts) == 1:
            continue
        elif len(r0_verts) == 1:
            apex = r0_verts[0]
            for i in range(segs):
                ni = (i + 1) % segs
                u0 = (i / float(segs)) * seg_u
                u1 = ((i + 1) / float(segs)) * seg_u
                f = bm.faces.new((apex, r1_verts[ni], r1_verts[i]))
                f.material_index = mat_idx
                f.smooth = True
                f.loops[0][uv_layer].uv = ((u0 + u1) * 0.5, v0)
                f.loops[1][uv_layer].uv = (u1, v1)
                f.loops[2][uv_layer].uv = (u0, v1)
                new_faces.append(f)
        elif len(r1_verts) == 1:
            apex = r1_verts[0]
            for i in range(segs):
                ni = (i + 1) % segs
                u0 = (i / float(segs)) * seg_u
                u1 = ((i + 1) / float(segs)) * seg_u
                f = bm.faces.new((r0_verts[i], r0_verts[ni], apex))
                f.material_index = mat_idx
                f.smooth = True
                f.loops[0][uv_layer].uv = (u0, v0)
                f.loops[1][uv_layer].uv = (u1, v0)
                f.loops[2][uv_layer].uv = ((u0 + u1) * 0.5, v1)
                new_faces.append(f)
        else:
            if abs(r1_rad - r0_rad) < 1e-5 and abs(profile[k + 1][1] - profile[k][1]) < 1e-5:
                continue
            for i in range(segs):
                ni = (i + 1) % segs
                u0 = (i / float(segs)) * seg_u
                u1 = ((i + 1) / float(segs)) * seg_u
                f = bm.faces.new((r0_verts[i], r0_verts[ni], r1_verts[ni], r1_verts[i]))
                f.material_index = mat_idx
                f.smooth = True
                if v_mode == "planar":
                    for lp in f.loops:
                        co = lp.vert.co
                        lp[uv_layer].uv = ((co.x - cx) * planar_cap_scale, (co.y - cy) * planar_cap_scale)
                else:
                    f.loops[0][uv_layer].uv = (u0, v0)
                    f.loops[1][uv_layer].uv = (u1, v0)
                    f.loops[2][uv_layer].uv = (u1, v1)
                    f.loops[3][uv_layer].uv = (u0, v1)
                new_faces.append(f)

    if cap_bot_mat is not None and len(rings[0]) == segs:
        p_c = Vector((cx, cy, cz + profile[0][1]))
        if transform is not None:
            p_c = transform @ p_c
        vc = bm.verts.new(p_c)
        r0 = rings[0]
        for i in range(segs):
            ni = (i + 1) % segs
            f = bm.faces.new((vc, r0[ni], r0[i]))
            f.material_index = cap_bot_mat
            f.smooth = False
            for lp in f.loops:
                co = lp.vert.co
                lp[uv_layer].uv = ((co.x - cx) * planar_cap_scale, (co.y - cy) * planar_cap_scale)
            new_faces.append(f)

    if cap_top_mat is not None and len(rings[-1]) == segs:
        p_c = Vector((cx, cy, cz + profile[-1][1]))
        if transform is not None:
            p_c = transform @ p_c
        vc = bm.verts.new(p_c)
        rn = rings[-1]
        for i in range(segs):
            ni = (i + 1) % segs
            f = bm.faces.new((vc, rn[i], rn[ni]))
            f.material_index = cap_top_mat
            f.smooth = False
            for lp in f.loops:
                co = lp.vert.co
                lp[uv_layer].uv = ((co.x - cx) * planar_cap_scale, (co.y - cy) * planar_cap_scale)
            new_faces.append(f)

    return new_faces


def add_box(bm, uv_layer, center, size, rot_euler=(0.0, 0.0, 0.0), bevel=0.0, mat_idx=MAT_STEEL, uv_scale=0.065):
    mat4 = Matrix.Translation(Vector(center)) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    sx, sy, sz = size
    for v in verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    if bevel > 1e-4:
        edges = list({e for v in verts for e in v.link_edges})
        ret_b = bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)
        verts = list({v for v in verts if v.is_valid} | {v for v in ret_b["verts"] if v.is_valid})
    for v in verts:
        v.co = mat4 @ v.co
    faces = list({f for v in verts for f in v.link_faces})
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
    _set_box_uv_on_faces(faces, uv_layer, scale=uv_scale)
    return faces


def add_beam_between(bm, uv_layer, p0, p1, width, depth, mat_idx=MAT_STEEL, bevel=0.0, uv_scale=0.065):
    v0 = Vector(p0)
    v1 = Vector(p1)
    delta = v1 - v0
    length = delta.length
    if length < 1e-4:
        return []
    mid = (v0 + v1) * 0.5
    z_axis = delta.normalized()
    up = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.94 else Vector((1.0, 0.0, 0.0))
    x_axis = up.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    rot = Matrix((x_axis, y_axis, z_axis)).transposed().to_4x4()
    mat4 = Matrix.Translation(mid) @ rot

    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    for v in verts:
        v.co.x *= width
        v.co.y *= depth
        v.co.z *= length
    if bevel > 1e-4:
        edges = list({e for v in verts for e in v.link_edges})
        ret_b = bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)
        verts = list({v for v in verts if v.is_valid} | {v for v in ret_b["verts"] if v.is_valid})
    for v in verts:
        v.co = mat4 @ v.co
    faces = list({f for v in verts for f in v.link_faces})
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
    _set_box_uv_on_faces(faces, uv_layer, scale=uv_scale)
    return faces


def add_pipe_between(bm, uv_layer, p0, p1, r0, r1=None, segs=24, mat_idx=MAT_STEEL, cap_ends=False):
    if r1 is None:
        r1 = r0
    v0 = Vector(p0)
    v1 = Vector(p1)
    delta = v1 - v0
    length = delta.length
    if length < 1e-4:
        return []
    z_axis = delta.normalized()
    up = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.94 else Vector((1.0, 0.0, 0.0))
    x_axis = up.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    rot = Matrix((x_axis, y_axis, z_axis)).transposed().to_4x4()
    mat4 = Matrix.Translation(v0) @ rot
    prof = [(r0, 0.0, mat_idx), (r1, length, mat_idx)]
    return add_lathe(
        bm,
        uv_layer,
        prof,
        segs=segs,
        center=(0.0, 0.0, 0.0),
        u_tile=2.0,
        v_scale=0.12,
        cap_bot_mat=mat_idx if cap_ends else None,
        cap_top_mat=mat_idx if cap_ends else None,
        transform=mat4,
    )


def add_extruded_fin(bm, uv_layer, pts_rz, angle, half_thick=0.45, bevel_edge=0.18, mat_idx=MAT_HULL, uv_scale=0.06):
    ca = math.cos(angle)
    sa = math.sin(angle)
    tx, ty = -sa, ca

    if bevel_edge > 1e-4:
        cr = sum(p[0] for p in pts_rz) / len(pts_rz)
        cz = sum(p[1] for p in pts_rz) / len(pts_rz)
        inner_pts = []
        for r, z in pts_rz:
            dr = r - cr
            dz = z - cz
            d = max(1e-4, math.hypot(dr, dz))
            shrink = min(bevel_edge, d * 0.24)
            inner_pts.append((r - (dr / d) * shrink, z - (dz / d) * shrink))
        slices = [
            (-half_thick, inner_pts),
            (-(half_thick - bevel_edge * 0.65), pts_rz),
            (+(half_thick - bevel_edge * 0.65), pts_rz),
            (+half_thick, inner_pts),
        ]
    else:
        slices = [(-half_thick, pts_rz), (+half_thick, pts_rz)]

    rings = []
    for off, plist in slices:
        ring = []
        for r, z in plist:
            ring.append(bm.verts.new(Vector((r * ca + off * tx, r * sa + off * ty, z))))
        rings.append(ring)

    n = len(pts_rz)
    faces = []
    for s in range(len(rings) - 1):
        a = rings[s]
        b = rings[s + 1]
        for i in range(n):
            ni = (i + 1) % n
            f = bm.faces.new((a[i], a[ni], b[ni], b[i]))
            f.material_index = mat_idx
            f.smooth = True
            faces.append(f)
    f_l = bm.faces.new(list(reversed(rings[0])))
    f_r = bm.faces.new(rings[-1])
    for f in (f_l, f_r):
        f.material_index = mat_idx
        f.smooth = False
        faces.append(f)
    _set_box_uv_on_faces(faces, uv_layer, scale=uv_scale)
    return faces


# ---------------------------------------------------------------------------
# Modular Film-Reference Architecture Builders (Budget: ~36k-40k tris!)
# ---------------------------------------------------------------------------
def build_outer_main_deck(bm, uv_layer):
    """
    1. Outer Circular Main Refinery Deck (R = 48..50, Z = -5.5..+0.68, 48 radial segs)
       - Multi-tiered beveled circular saucer deck + grated upper deck + raised safety bumper ring
       - Full 360-degree recessed glowing amber viewport window band + 32 exterior mullions
       - 16 underside radial structural I-beam ribs + 16 upper radial catwalks + 16 perimeter docking clamps
       - 16 hanging underside repulsor/extractor stabilizer pods & downward pipe stubs (24 segs each!)
    """
    t_before = len(bm.faces)

    deck_prof = [
        (17.8, -5.55, MAT_STEEL, 8.0, "arc"),
        (37.5, -5.25, MAT_HULL, 10.0, "planar"),
        (49.2, -4.45, MAT_HULL, 12.0, "arc"),
        (50.0, -3.35, MAT_STEEL, 12.0, "arc"),
        (48.8, -3.28, MAT_WINDOWS, 16.0, "01"),   # Full 360 recessed warm-amber viewport band!
        (48.8, -1.55, MAT_STEEL, 12.0, "arc"),
        (50.0, -1.45, MAT_HULL, 12.0, "arc"),
        (50.0, -0.15, MAT_HULL, 12.0, "arc"),
        (49.3, +0.68, MAT_STEEL, 12.0, "arc"),    # Raised outer safety bumper lip
        (48.4, +0.68, MAT_STEEL, 12.0, "arc"),
        (48.3, +0.00, MAT_GRATE, 12.0, "planar"), # Walkable grated main refinery deck (Z = 0.0)
        (22.6, +0.00, MAT_STEEL, 8.0, "arc"),
    ]
    add_lathe(bm, uv_layer, deck_prof, segs=48, u_tile=12.0, v_scale=0.06, planar_cap_scale=0.038)

    # Raised concentric catwalk guide ring outside tank ring (48 segs)
    add_lathe(
        bm,
        uv_layer,
        [(43.3, 0.0, MAT_STEEL), (43.8, 0.28, MAT_GRATE, 8.0, "planar"), (44.6, 0.0, MAT_STEEL)],
        segs=48,
        u_tile=10.0,
        v_scale=0.08,
        planar_cap_scale=0.05,
    )

    # 32 crisp exterior structural mullions bridging across the equatorial window recess
    for i in range(32):
        ang = (2.0 * math.pi * i) / 32.0
        add_box(
            bm,
            uv_layer,
            center=(49.35 * math.cos(ang), 49.35 * math.sin(ang), -2.42),
            size=(0.82, 0.54, 2.00),
            rot_euler=(0.0, 0.0, ang),
            bevel=0.0,
            mat_idx=MAT_STEEL,
        )

    # 16 radial underside I-beams, 16 upper radial catwalks, 16 perimeter docking clamps, 16 hanging pods
    for i in range(16):
        ang = (2.0 * math.pi * i) / 16.0
        ang_mid = ang + (math.pi / 16.0)
        ca, sa = math.cos(ang), math.sin(ang)
        cm, sm = math.cos(ang_mid), math.sin(ang_mid)

        # Underside radial structural I-beam web + wide lower flange
        add_box(
            bm,
            uv_layer,
            center=(32.8 * ca, 32.8 * sa, -5.80),
            size=(29.2, 0.72, 1.32),
            rot_euler=(0.0, 0.0, ang),
            bevel=0.0,
            mat_idx=MAT_STEEL,
        )
        add_box(
            bm,
            uv_layer,
            center=(33.2 * ca, 33.2 * sa, -6.50),
            size=(28.0, 1.55, 0.36),
            rot_euler=(0.0, 0.0, ang),
            bevel=0.0,
            mat_idx=MAT_HULL,
        )

        # Upper radial maintenance catwalk between adjacent tanks
        add_box(
            bm,
            uv_layer,
            center=(37.0 * cm, 37.0 * sm, 0.22),
            size=(21.5, 1.15, 0.40),
            rot_euler=(0.0, 0.0, ang_mid),
            bevel=0.0,
            mat_idx=MAT_STEEL,
        )

        # Outer perimeter docking clamp & bumper bollard at R=49.3
        add_box(
            bm,
            uv_layer,
            center=(49.2 * cm, 49.2 * sm, 0.76),
            size=(1.95, 2.55, 1.22),
            rot_euler=(0.0, 0.0, ang_mid),
            bevel=0.0,
            mat_idx=MAT_HULL,
        )
        add_box(
            bm,
            uv_layer,
            center=(50.05 * cm, 50.05 * sm, 0.25),
            size=(0.75, 1.55, 1.12),
            rot_euler=(0.0, 0.0, ang_mid),
            bevel=0.0,
            mat_idx=MAT_STEEL,
        )
        # 4 Cardinal docking navigation micro-beacons on outer rim
        if i % 4 == 0:
            add_lathe(
                bm,
                uv_layer,
                [(0.42, 0.0, MAT_STEEL), (0.36, 0.40, MAT_BEACON, 1.0, "01"), (0.0, 0.84, MAT_BEACON)],
                segs=16,
                center=(49.2 * cm, 49.2 * sm, 1.36),
                u_tile=1.0,
            )

        # 16 Hanging Perimeter Repulsor / Extractor Stabilizer Pods beneath outer deck (24 segs!)
        px = 42.6 * ca
        py = 42.6 * sa
        pod_prof = [
            (0.00, -13.05, MAT_STEEL),  # Downward stabilizer pipe stub tip
            (0.28, -10.55, MAT_STEEL),
            (1.62, -7.85, MAT_HULL),    # Tapered repulsor bell cone
            (1.80, -6.45, MAT_STEEL),   # Armored collar drum
            (2.38, -5.20, MAT_STEEL),   # Bolted deck mounting collar
        ]
        add_lathe(bm, uv_layer, pod_prof, segs=24, center=(px, py, 0.0), u_tile=2.0, v_scale=0.14)
        for fi in range(2):
            fang = ang + fi * (math.pi * 0.5)
            add_box(
                bm,
                uv_layer,
                center=(px, py, -8.30),
                size=(3.85, 0.24, 2.35),
                rot_euler=(0.0, 0.0, fang),
                bevel=0.0,
                mat_idx=MAT_STEEL,
            )

    print("  [1] Outer Main Deck + 16 Hanging Pods: +%d faces" % (len(bm.faces) - t_before))


def build_storage_tank_ring(bm, uv_layer):
    """
    2. Iconic Ring of 16 Domed Copper/Bronze/Ochre Tibanna Gas Storage Tanks (R_ring = 36.5)
       - 32 radial segments per tank -> glassy spun-copper hemispherical domes!
       - Bolted circular base plinth + collar, 2 circumferential riveted steel reinforcement bands,
         smooth 5-ring hemispherical dome cap + crown pressure-relief valve cap
       - Horizontal radial overhead collector pipe + inline valve + lower feeder pipe into Tier 1 manifold
    """
    t_before = len(bm.faces)

    r_ring = 36.5
    r_tank = 6.20
    z_dome_base = 11.65

    tank_prof = [
        # Bolted circular steel/concrete base plinth + collar flange
        (6.70, 0.00, MAT_STEEL, 4.0, "arc"),
        (6.48, 0.78, MAT_STEEL, 4.0, "arc"),
        (6.20, 1.06, MAT_COPPER, 2.0, "arc"),
        # Lower copper wall
        (6.20, 4.44, MAT_STEEL, 4.0, "arc"),
        # Circumferential riveted steel girth band 1
        (6.40, 4.56, MAT_STEEL, 4.0, "arc"),
        (6.40, 5.04, MAT_STEEL, 4.0, "arc"),
        (6.20, 5.16, MAT_COPPER, 2.0, "arc"),
        # Mid copper wall
        (6.20, 8.24, MAT_STEEL, 4.0, "arc"),
        # Circumferential riveted steel girth band 2
        (6.40, 8.36, MAT_STEEL, 4.0, "arc"),
        (6.40, 8.84, MAT_STEEL, 4.0, "arc"),
        (6.20, 8.96, MAT_COPPER, 2.0, "arc"),
        # Upper copper cylinder to dome springline
        (6.20, z_dome_base, MAT_COPPER, 2.0, "arc"),
    ]
    # 4 smooth hemisphere latitude rings (~20 deg per ring << 38 deg EdgeSplit -> silky smooth spun-copper dome!)
    for deg in (20.0, 41.0, 61.0, 78.0):
        rad = math.radians(deg)
        tank_prof.append((r_tank * math.cos(rad), z_dome_base + r_tank * math.sin(rad), MAT_COPPER, 2.0, "arc"))

    # Top pressure-relief crown cap & intake valve collar
    z_top = z_dome_base + r_tank  # 17.85
    tank_prof.extend([
        (1.38, z_top - 0.14, MAT_STEEL, 2.0, "arc"),
        (1.26, z_top + 0.44, MAT_STEEL, 2.0, "arc"),
        (0.00, z_top + 0.80, MAT_STEEL, 1.0, "arc"),
    ])

    for i in range(16):
        ang = (2.0 * math.pi * i) / 16.0
        ca, sa = math.cos(ang), math.sin(ang)
        tx = r_ring * ca
        ty = r_ring * sa

        add_lathe(
            bm,
            uv_layer,
            tank_prof,
            segs=32,
            center=(tx, ty, 0.0),
            u_tile=2.0,
            v_scale=0.055,
            angle_offset=ang,
        )

        # 4 bolted base anchor clamp lugs around each tank plinth
        for li in range(4):
            lang = ang + li * (math.pi * 0.5) + (math.pi * 0.25)
            add_box(
                bm,
                uv_layer,
                center=(tx + 6.50 * math.cos(lang), ty + 6.50 * math.sin(lang), 0.62),
                size=(0.86, 0.94, 1.20),
                rot_euler=(0.0, 0.0, lang),
                bevel=0.0,
                mat_idx=MAT_STEEL,
            )

        # Horizontal radial overhead collector pipe (24 segs!) connecting tank shoulder into Tier 1 manifold
        add_pipe_between(
            bm,
            uv_layer,
            (31.0 * ca, 31.0 * sa, 9.85),
            (22.2 * ca, 22.2 * sa, 9.85),
            r0=0.82,
            r1=0.82,
            segs=24,
            mat_idx=MAT_STEEL,
            cap_ends=False,
        )
        # Pressure valve block + support stanchion down to deck + tank entry elbow collar
        add_box(
            bm,
            uv_layer,
            center=(26.8 * ca, 26.8 * sa, 9.85),
            size=(1.55, 2.05, 2.05),
            rot_euler=(0.0, 0.0, ang),
            bevel=0.0,
            mat_idx=MAT_HULL,
        )
        add_box(
            bm,
            uv_layer,
            center=(26.8 * ca, 26.8 * sa, 4.75),
            size=(0.75, 0.85, 9.20),
            rot_euler=(0.0, 0.0, ang),
            bevel=0.0,
            mat_idx=MAT_STEEL,
        )
        add_box(
            bm,
            uv_layer,
            center=(30.4 * ca, 30.4 * sa, 10.45),
            size=(1.55, 1.75, 2.15),
            rot_euler=(0.0, 0.0, ang),
            bevel=0.0,
            mat_idx=MAT_STEEL,
        )
        # Lower transfer manifold duct (Z = 2.65)
        add_box(
            bm,
            uv_layer,
            center=(26.5 * ca, 26.5 * sa, 2.65),
            size=(8.4, 1.05, 1.05),
            rot_euler=(0.0, 0.0, ang),
            bevel=0.0,
            mat_idx=MAT_STEEL,
        )

    print("  [2] 16 Domed Copper Storage Tanks + Collector Pipes: +%d faces" % (len(bm.faces) - t_before))


def build_central_refinery_tower(bm, uv_layer):
    """
    3. Multi-Tiered Stepped Central Refinery Tower (Z = 0.0 .. +48.0)
       - Tier 1 (36 segs): Lower Core Drum (R=23.0, Z=0..11) + recessed observation gallery + 8 buttresses
       - Tier 2 (48 segs): Cantilevered Mid Promenading Disc (R=26.5, Z=11..16.5) + glowing rim + handrails + louvers
       - Tier 3 (36 segs): Upper Control Deck (R=17.5, Z=16.5..23.0) + glowing slots + 2 comm dishes + louvers
       - Tier 4 (32 segs): Crown Penthouse (R=11.0, Z=23..28.5) + 3 plumbed crown canisters (32 segs) + 4 spires to +48.0
    """
    t_before = len(bm.faces)

    # ---- Tier 1: Lower Core Drum (36 segs) ----
    t1_prof = [
        (24.3, 0.00, MAT_STEEL, 8.0, "arc"),
        (23.1, 1.35, MAT_HULL, 8.0, "arc"),
        (23.1, 4.45, MAT_STEEL, 8.0, "arc"),
        (23.6, 4.70, MAT_STEEL, 8.0, "arc"),
        (23.6, 5.15, MAT_STEEL, 8.0, "arc"),
        (23.0, 5.35, MAT_HULL, 8.0, "arc"),
        (23.0, 7.30, MAT_STEEL, 8.0, "arc"),
        (21.9, 7.42, MAT_WINDOWS, 10.0, "01"),   # Recessed observation gallery windows!
        (21.9, 10.25, MAT_STEEL, 8.0, "arc"),
        (23.0, 10.45, MAT_HULL, 8.0, "arc"),
        (23.0, 11.05, MAT_HULL, 8.0, "arc"),
    ]
    add_lathe(bm, uv_layer, t1_prof, segs=36, u_tile=8.0, v_scale=0.06)

    # 8 heavy radial vertical armored buttress columns tying Tier 1 into main deck
    for i in range(8):
        ang = (2.0 * math.pi * i) / 8.0 + (math.pi / 16.0)
        ca, sa = math.cos(ang), math.sin(ang)
        add_extruded_fin(
            bm,
            uv_layer,
            [(22.6, 0.1), (27.4, 0.1), (26.6, 2.2), (24.8, 7.3), (22.6, 7.3)],
            angle=ang,
            half_thick=0.95,
            bevel_edge=0.0,
            mat_idx=MAT_HULL,
        )
        add_beam_between(
            bm,
            uv_layer,
            (27.1 * ca, 27.1 * sa, 0.6),
            (24.7 * ca, 24.7 * sa, 7.2),
            width=0.72,
            depth=0.62,
            mat_idx=MAT_STEEL,
            bevel=0.0,
        )

    # 16 vertical observation gallery structural pilasters around Tier 1 recessed window ring
    for i in range(16):
        ang = (2.0 * math.pi * i) / 16.0
        add_box(
            bm,
            uv_layer,
            center=(22.55 * math.cos(ang), 22.55 * math.sin(ang), 8.85),
            size=(0.95, 0.65, 3.10),
            rot_euler=(0.0, 0.0, ang),
            bevel=0.0,
            mat_idx=MAT_STEEL,
        )

    # ---- Tier 2: Cantilevered Mid Promenading Disc (R = 26.5, Z = 11.0..16.5, 48 segs!) ----
    t2_prof = [
        (22.6, 10.75, MAT_HULL, 10.0, "arc"),
        (26.1, 12.25, MAT_HULL, 10.0, "arc"),
        (26.7, 12.60, MAT_STEEL, 10.0, "arc"),
        (26.7, 12.98, MAT_STEEL, 10.0, "arc"),
        (25.8, 13.06, MAT_WINDOWS, 12.0, "01"),  # Continuous bright Tier 2 glowing refinery rim!
        (25.8, 15.10, MAT_STEEL, 10.0, "arc"),
        (26.8, 15.20, MAT_HULL, 10.0, "arc"),
        (26.8, 16.18, MAT_HULL, 10.0, "arc"),
        (26.3, 16.55, MAT_STEEL, 10.0, "arc"),
        (25.7, 16.55, MAT_GRATE, 10.0, "planar"),
        (17.4, 16.55, MAT_STEEL, 8.0, "arc"),
    ]
    add_lathe(bm, uv_layer, t2_prof, segs=48, u_tile=10.0, v_scale=0.06, planar_cap_scale=0.045)

    # 16 underside cantilever support brackets under Tier 2 overhang
    for i in range(16):
        ang = (2.0 * math.pi * i) / 16.0
        add_extruded_fin(
            bm,
            uv_layer,
            [(22.6, 10.35), (26.2, 12.35), (26.2, 12.65), (22.6, 11.35)],
            angle=ang,
            half_thick=0.34,
            bevel_edge=0.0,
            mat_idx=MAT_STEEL,
        )

    # 24 crisp exterior mullions on Tier 2 window band + perimeter handrail stanchions
    for i in range(24):
        ang = (2.0 * math.pi * i) / 24.0
        ca, sa = math.cos(ang), math.sin(ang)
        add_box(
            bm,
            uv_layer,
            center=(26.32 * ca, 26.32 * sa, 14.08),
            size=(0.68, 0.42, 2.22),
            rot_euler=(0.0, 0.0, ang),
            bevel=0.0,
            mat_idx=MAT_STEEL,
        )
        add_box(
            bm,
            uv_layer,
            center=(25.85 * ca, 25.85 * sa, 17.05),
            size=(0.24, 0.24, 1.08),
            rot_euler=(0.0, 0.0, ang),
            bevel=0.0,
            mat_idx=MAT_STEEL,
        )
    # Continuous raised perimeter handrail ring around Tier 2 promenading deck (48 segs)
    add_lathe(
        bm,
        uv_layer,
        [(25.72, 17.44, MAT_STEEL), (25.98, 17.44, MAT_STEEL), (25.85, 17.68, MAT_STEEL), (25.72, 17.44, MAT_STEEL)],
        segs=48,
        u_tile=10.0,
        v_scale=0.2,
    )

    # 8 cooling vent louver pods on Tier 2 deck
    for i in range(8):
        ang = (2.0 * math.pi * i) / 8.0 + 0.18
        ca, sa = math.cos(ang), math.sin(ang)
        add_box(
            bm,
            uv_layer,
            center=(21.8 * ca, 21.8 * sa, 17.45),
            size=(2.85, 3.60, 1.80),
            rot_euler=(0.0, 0.0, ang),
            bevel=0.0,
            mat_idx=MAT_HULL,
        )
        add_box(
            bm,
            uv_layer,
            center=(23.1 * ca, 23.1 * sa, 17.55),
            size=(0.55, 2.85, 1.15),
            rot_euler=(0.0, 0.0, ang),
            bevel=0.0,
            mat_idx=MAT_STEEL,
        )

    # ---- Tier 3: Upper Control Deck (R = 17.5, Z = 16.5..23.0, 36 segs) ----
    t3_prof = [
        (18.5, 16.50, MAT_STEEL, 8.0, "arc"),
        (17.7, 17.45, MAT_HULL, 8.0, "arc"),
        (17.6, 18.85, MAT_STEEL, 8.0, "arc"),
        (16.8, 18.95, MAT_WINDOWS, 8.0, "01"),   # Tier 3 glowing command window band!
        (16.8, 20.95, MAT_STEEL, 8.0, "arc"),
        (18.1, 21.15, MAT_HULL, 8.0, "arc"),
        (18.1, 22.35, MAT_HULL, 8.0, "arc"),
        (17.5, 23.00, MAT_GRATE, 8.0, "planar"),
        (11.0, 23.00, MAT_STEEL, 6.0, "arc"),
    ]
    add_lathe(bm, uv_layer, t3_prof, segs=36, u_tile=8.0, v_scale=0.065, planar_cap_scale=0.05)

    # 16 Tier 3 exterior window mullions
    for i in range(16):
        ang = (2.0 * math.pi * i) / 16.0
        add_box(
            bm,
            uv_layer,
            center=(17.35 * math.cos(ang), 17.35 * math.sin(ang), 19.95),
            size=(0.62, 0.42, 2.15),
            rot_euler=(0.0, 0.0, ang),
            bevel=0.0,
            mat_idx=MAT_STEEL,
        )

    # 4 Heat-exchanger louver modules on Tier 3 upper roof
    for i in range(6):
        if i in (1, 4):
            continue
        ang = (2.0 * math.pi * i) / 6.0 + 0.30
        add_box(
            bm,
            uv_layer,
            center=(14.4 * math.cos(ang), 14.4 * math.sin(ang), 23.85),
            size=(2.40, 2.90, 1.70),
            rot_euler=(0.0, 0.0, ang),
            bevel=0.0,
            mat_idx=MAT_STEEL,
        )

    # 2 Detailed Star Wars Communications Parabolic Dish Assemblies on Tier 3 deck (24 segs!)
    for d_ang in (math.radians(82.0), math.radians(262.0)):
        dc, ds = math.cos(d_ang), math.sin(d_ang)
        bx, by = 14.6 * dc, 14.6 * ds
        add_lathe(
            bm,
            uv_layer,
            [(1.35, 0.0, MAT_STEEL), (1.02, 1.60, MAT_HULL), (0.82, 2.10, MAT_STEEL)],
            segs=24,
            center=(bx, by, 22.95),
            cap_top_mat=MAT_STEEL,
        )
        dish_mat = (
            Matrix.Translation(Vector((bx, by, 25.55)))
            @ Euler((0.0, 0.0, d_ang), "XYZ").to_matrix().to_4x4()
            @ Euler((0.0, math.radians(52.0), 0.0), "XYZ").to_matrix().to_4x4()
        )
        dish_prof = [
            (0.00, -0.55, MAT_STEEL),
            (1.55, -0.32, MAT_HULL),
            (2.95, +0.42, MAT_STEEL),
            (2.85, +0.52, MAT_HULL),
            (1.45, -0.10, MAT_HULL),
            (0.00, -0.32, MAT_STEEL),
        ]
        add_lathe(bm, uv_layer, dish_prof, segs=24, u_tile=2.0, v_scale=0.2, transform=dish_mat)
        p_horn0 = dish_mat @ Vector((0.0, 0.0, -0.25))
        p_horn1 = dish_mat @ Vector((0.0, 0.0, 2.15))
        add_pipe_between(bm, uv_layer, p_horn0, p_horn1, r0=0.16, r1=0.09, segs=12, mat_idx=MAT_STEEL)
        add_box(
            bm,
            uv_layer,
            center=tuple(p_horn1),
            size=(0.45, 0.45, 0.45),
            rot_euler=(0.0, 0.0, d_ang),
            bevel=0.0,
            mat_idx=MAT_COPPER,
        )

    # ---- Tier 4: Crown Machinery Cluster (R = 11.0, Z = 23.0..28.5, 32 segs) ----
    t4_prof = [
        (11.6, 22.95, MAT_STEEL, 6.0, "arc"),
        (11.1, 23.80, MAT_HULL, 6.0, "arc"),
        (11.0, 25.45, MAT_STEEL, 6.0, "arc"),
        (10.5, 25.55, MAT_WINDOWS, 5.0, "01"),   # Crown command slit windows
        (10.5, 26.90, MAT_STEEL, 6.0, "arc"),
        (11.3, 27.05, MAT_HULL, 6.0, "arc"),
        (11.1, 28.10, MAT_HULL, 6.0, "arc"),
        (10.6, 28.50, MAT_GRATE, 6.0, "planar"),
    ]
    add_lathe(bm, uv_layer, t4_prof, segs=32, u_tile=6.0, v_scale=0.07, cap_top_mat=MAT_GRATE, planar_cap_scale=0.06)

    # ---- Iconic 3 Domed Crown Collector Canisters (32 segs each!) + Manifold Cross-Pipes ----
    crown_canisters = [
        (0.0, 1.15, 3.20, 4.90),    # Hero taller central dome canister -> top ~37.4
        (-4.55, -2.15, 2.55, 3.30), # Flanking dome canister A -> top ~35.1
        (+4.55, -1.95, 2.40, 3.00), # Flanking dome canister B -> top ~34.7
    ]
    for cx, cy, cr, ch in crown_canisters:
        z0 = 28.40
        z_db = z0 + 0.65 + ch
        cprof = [
            (cr + 0.34, z0, MAT_STEEL, 2.0, "arc"),
            (cr, z0 + 0.65, MAT_COPPER, 2.0, "arc"),
            (cr, z0 + 0.65 + ch * 0.45, MAT_STEEL, 2.0, "arc"),
            (cr + 0.14, z0 + 0.65 + ch * 0.50, MAT_STEEL, 2.0, "arc"),
            (cr + 0.14, z0 + 0.65 + ch * 0.62, MAT_STEEL, 2.0, "arc"),
            (cr, z0 + 0.65 + ch * 0.67, MAT_COPPER, 2.0, "arc"),
            (cr, z_db, MAT_COPPER, 2.0, "arc"),
        ]
        for deg in (24.0, 48.0, 72.0):
            rad = math.radians(deg)
            cprof.append((cr * math.cos(rad), z_db + cr * math.sin(rad), MAT_COPPER, 2.0, "arc"))
        zt = z_db + cr
        cprof.extend([
            (cr * 0.24, zt - 0.06, MAT_STEEL, 1.0, "arc"),
            (0.00, zt + 0.34, MAT_STEEL, 1.0, "arc"),
        ])
        add_lathe(bm, uv_layer, cprof, segs=32, center=(cx, cy, 0.0), u_tile=2.0, v_scale=0.09)

    # Overhead manifold collector pipes linking the 3 crown canisters together
    add_pipe_between(bm, uv_layer, (-4.2, -2.0, 31.4), (0.0, 1.0, 32.0), r0=0.45, segs=16, mat_idx=MAT_STEEL)
    add_pipe_between(bm, uv_layer, (+4.2, -1.8, 31.2), (0.0, 1.0, 32.0), r0=0.45, segs=16, mat_idx=MAT_STEEL)

    # ---- 4 Crisp Tapering Communication / Sensor Antenna Spires (tallest tip exactly Z = +48.0!) ----
    spires = [
        (0.0, -3.55, 28.40, 48.00, 0.78, 0.11, 0.38),  # Tallest main central mast -> Z = +48.0!
        (-5.85, +3.10, 28.40, 41.20, 0.52, 0.08, 0.30),
        (+5.95, +2.75, 28.40, 39.20, 0.48, 0.08, 0.28),
        (+0.35, +6.35, 28.40, 37.40, 0.44, 0.08, 0.26),
    ]
    for sx, sy, zb, zt, rb, rt, r_bcn in spires:
        h = zt - zb - r_bcn * 1.4
        sprof = [
            (rb * 1.60, zb, MAT_STEEL),
            (rb * 0.95, zb + 1.45, MAT_HULL),
            (rb * 0.68, zb + h * 0.38, MAT_STEEL),
            (rb * 1.02, zb + h * 0.41, MAT_HULL),
            (rb * 0.54, zb + h * 0.44, MAT_STEEL),
            (rb * 0.62, zb + h * 0.76, MAT_COPPER),
            (rt, zb + h, MAT_STEEL),
        ]
        add_lathe(bm, uv_layer, sprof, segs=24, center=(sx, sy, 0.0), u_tile=2.0, v_scale=0.14)

        for frac, bar_len in ((0.40, rb * 4.2), (0.76, rb * 3.0)):
            z_bar = zb + h * frac
            add_box(bm, uv_layer, center=(sx, sy, z_bar), size=(bar_len, 0.16, 0.16), bevel=0.0, mat_idx=MAT_STEEL)
            add_box(bm, uv_layer, center=(sx, sy, z_bar), size=(0.16, bar_len, 0.16), bevel=0.0, mat_idx=MAT_STEEL)

        z_bc = zt - r_bcn
        bprof = [
            (0.0, z_bc - r_bcn, MAT_STEEL, 1.0, "01"),
            (r_bcn * 0.85, z_bc - r_bcn * 0.42, MAT_BEACON, 1.0, "01"),
            (r_bcn, z_bc + r_bcn * 0.08, MAT_BEACON, 1.0, "01"),
            (r_bcn * 0.65, z_bc + r_bcn * 0.72, MAT_BEACON, 1.0, "01"),
            (0.0, zt, MAT_BEACON, 1.0, "01"),
        ]
        add_lathe(bm, uv_layer, bprof, segs=16, center=(sx, sy, 0.0), u_tile=1.0)

    print("  [3] Multi-Tiered Central Tower (Tiers 1-4 + Crown + Spires): +%d faces" % (len(bm.faces) - t_before))


def build_underside_and_extractor_column(bm, uv_layer):
    """
    4. Underside Secondary Collar & Tapering Tibanna Extractor Shaft (Z = -5.0 .. -92.0)
       - Recessed structural neck (36 segs, R=18.0) + 8 vertical conduits + 8 thick diagonal struts
       - Secondary lower circular deck (36 segs, R=25.0, Z=-15..-21.5) with glowing amber windows + 8 nozzles
       - Tapering central extractor column (32 segs, Z=-21.5..-92.0, R=7.5 -> 1.4) + 3 collar flanges
       - 4 tall vertical stabilizer fin/pipe pods (Z=-22..-46.5, 24 segs barrels!)
       - Faint cyan-amber glowing Tibanna intake vents along the lower conduit + bottom siphon nozzle
    """
    t_before = len(bm.faces)

    # ---- Recessed Structural Neck (R = 18.0, Z = -5.0..-15.0, 36 segs) ----
    neck_prof = [
        (18.6, -15.20, MAT_STEEL, 8.0, "arc"),
        (18.0, -14.50, MAT_HULL, 8.0, "arc"),
        (18.0, -11.30, MAT_STEEL, 8.0, "arc"),
        (18.9, -11.05, MAT_STEEL, 8.0, "arc"),
        (18.9, -10.35, MAT_STEEL, 8.0, "arc"),
        (18.0, -10.10, MAT_HULL, 8.0, "arc"),
        (18.0, -6.10, MAT_STEEL, 8.0, "arc"),
        (19.2, -5.20, MAT_STEEL, 8.0, "arc"),
    ]
    add_lathe(bm, uv_layer, neck_prof, segs=36, u_tile=8.0, v_scale=0.065)

    # 8 Thick Angled Diagonal Support Struts + 8 vertical gas conduits
    for i in range(8):
        ang = (2.0 * math.pi * i) / 8.0
        ang_p = ang + (math.pi / 8.0)
        ca, sa = math.cos(ang), math.sin(ang)
        cp, sp = math.cos(ang_p), math.sin(ang_p)

        add_beam_between(
            bm,
            uv_layer,
            (17.6 * ca, 17.6 * sa, -14.70),
            (37.8 * ca, 37.8 * sa, -5.35),
            width=1.65,
            depth=2.15,
            mat_idx=MAT_HULL,
            bevel=0.0,
        )
        add_beam_between(
            bm,
            uv_layer,
            (18.2 * ca, 18.2 * sa, -15.55),
            (37.4 * ca, 37.4 * sa, -6.20),
            width=2.15,
            depth=0.58,
            mat_idx=MAT_STEEL,
            bevel=0.0,
        )
        add_box(
            bm,
            uv_layer,
            center=(37.5 * ca, 37.5 * sa, -5.75),
            size=(4.20, 2.85, 1.55),
            rot_euler=(0.0, 0.0, ang),
            bevel=0.0,
            mat_idx=MAT_STEEL,
        )
        add_pipe_between(
            bm,
            uv_layer,
            (19.2 * cp, 19.2 * sp, -15.30),
            (19.2 * cp, 19.2 * sp, -5.10),
            r0=0.88,
            r1=0.88,
            segs=24,
            mat_idx=MAT_STEEL,
            cap_ends=False,
        )
        add_box(
            bm,
            uv_layer,
            center=(19.2 * cp, 19.2 * sp, -10.40),
            size=(2.25, 2.25, 1.05),
            rot_euler=(0.0, 0.0, ang_p),
            bevel=0.0,
            mat_idx=MAT_COPPER,
        )

    # ---- Secondary Lower Circular Deck (R = 25.0, Z = -15.0..-21.5, 36 segs) ----
    lower_deck_prof = [
        (11.6, -21.75, MAT_STEEL, 8.0, "arc"),
        (22.2, -21.00, MAT_HULL, 8.0, "planar"),
        (25.2, -20.15, MAT_HULL, 10.0, "arc"),
        (25.3, -19.25, MAT_STEEL, 10.0, "arc"),
        (24.4, -19.15, MAT_WINDOWS, 10.0, "01"),  # Secondary lower deck glowing amber window ring!
        (24.4, -17.15, MAT_STEEL, 10.0, "arc"),
        (25.3, -17.05, MAT_HULL, 10.0, "arc"),
        (25.3, -16.25, MAT_HULL, 10.0, "arc"),
        (24.2, -15.55, MAT_GRATE, 8.0, "planar"),
        (18.2, -14.95, MAT_STEEL, 8.0, "arc"),
    ]
    add_lathe(bm, uv_layer, lower_deck_prof, segs=36, u_tile=10.0, v_scale=0.06, planar_cap_scale=0.045)

    # 20 exterior window mullions around Secondary Lower Deck
    for i in range(20):
        ang = (2.0 * math.pi * i) / 20.0
        add_box(
            bm,
            uv_layer,
            center=(24.92 * math.cos(ang), 24.92 * math.sin(ang), -18.15),
            size=(0.68, 0.45, 2.18),
            rot_euler=(0.0, 0.0, ang),
            bevel=0.0,
            mat_idx=MAT_STEEL,
        )

    # 8 radial underside ribs + 8 underside intake manifold sub-nozzles (24 segs)
    for i in range(8):
        ang = (2.0 * math.pi * i) / 8.0 + (math.pi / 8.0)
        ca, sa = math.cos(ang), math.sin(ang)
        add_box(
            bm,
            uv_layer,
            center=(17.6 * ca, 17.6 * sa, -21.55),
            size=(11.8, 0.92, 1.15),
            rot_euler=(0.0, 0.0, ang),
            bevel=0.0,
            mat_idx=MAT_STEEL,
        )
        nx, ny = 19.6 * ca, 19.6 * sa
        sub_noz = [
            (0.00, -25.15, MAT_STEEL),
            (0.95, -23.10, MAT_HULL),
            (1.62, -21.15, MAT_STEEL),
        ]
        add_lathe(bm, uv_layer, sub_noz, segs=24, center=(nx, ny, 0.0), u_tile=2.0, v_scale=0.15)

    # ---- Tapering Central Extractor Column (Z = -21.5..-92.0, 32 segs!) ----
    def shaft_r(z):
        t = max(0.0, min(1.0, (-24.5 - z) / (-24.5 - (-91.0))))
        return 1.40 + (7.50 - 1.40) * ((1.0 - t) ** 1.28)

    col_prof = [
        (0.00, -92.00, MAT_INTAKE, 2.0, "01"),
        (0.90, -91.80, MAT_INTAKE, 2.0, "01"),
        (1.38, -90.90, MAT_STEEL, 4.0, "arc"),
        (1.42, -89.80, MAT_HULL, 4.0, "arc"),
        (shaft_r(-82.0), -82.00, MAT_HULL, 4.0, "arc"),
        # Collar Flange 3 (Z = -72.5)
        (shaft_r(-73.4), -73.40, MAT_STEEL, 4.0, "arc"),
        (shaft_r(-72.5) + 0.95, -73.05, MAT_STEEL, 4.0, "arc"),
        (shaft_r(-72.5) + 0.95, -71.85, MAT_STEEL, 4.0, "arc"),
        (shaft_r(-71.5), -71.50, MAT_HULL, 4.0, "arc"),
        # Collar Flange 2 (Z = -54.0)
        (shaft_r(-55.2), -55.20, MAT_STEEL, 4.0, "arc"),
        (shaft_r(-54.0) + 1.25, -54.75, MAT_STEEL, 4.0, "arc"),
        (shaft_r(-54.0) + 1.25, -53.25, MAT_STEEL, 4.0, "arc"),
        (shaft_r(-52.8), -52.80, MAT_HULL, 4.0, "arc"),
        # Collar Flange 1 (Z = -35.5)
        (shaft_r(-36.8), -36.80, MAT_STEEL, 6.0, "arc"),
        (shaft_r(-35.5) + 1.55, -36.25, MAT_STEEL, 6.0, "arc"),
        (shaft_r(-35.5) + 1.55, -34.65, MAT_STEEL, 6.0, "arc"),
        (shaft_r(-34.1), -34.10, MAT_HULL, 6.0, "arc"),
        # Upper extractor neck + flared coupling hub into Secondary Lower Deck
        (7.50, -25.00, MAT_HULL, 6.0, "arc"),
        (8.80, -23.40, MAT_STEEL, 6.0, "arc"),
        (11.80, -21.50, MAT_STEEL, 6.0, "arc"),
    ]
    add_lathe(bm, uv_layer, col_prof, segs=32, u_tile=4.0, v_scale=0.055)

    # ---- 4 Tall Vertical Stabilizer Fin / Gas-Intake Pipe Pods (Z = -22.0..-46.8) ----
    for i in range(4):
        ang = (2.0 * math.pi * i) / 4.0
        ca, sa = math.cos(ang), math.sin(ang)

        fin_pts = [
            (6.0, -22.0),
            (11.8, -22.4),
            (12.2, -26.5),
            (11.2, -39.5),
            (9.4, -44.8),
            (4.8, -42.5),
        ]
        add_extruded_fin(bm, uv_layer, fin_pts, angle=ang, half_thick=0.82, bevel_edge=0.0, mat_idx=MAT_HULL)

        px = 11.4 * ca
        py = 11.4 * sa
        barrel_prof = [
            (0.00, -46.80, MAT_STEEL),
            (1.22, -44.20, MAT_COPPER),
            (1.68, -35.85, MAT_STEEL),
            (1.92, -35.05, MAT_STEEL),
            (1.72, -34.25, MAT_COPPER),
            (1.94, -23.80, MAT_STEEL),
            (2.14, -21.80, MAT_HULL),
        ]
        add_lathe(bm, uv_layer, barrel_prof, segs=24, center=(px, py, 0.0), u_tile=2.0, v_scale=0.09)

        add_box(
            bm,
            uv_layer,
            center=(8.6 * ca, 8.6 * sa, -35.40),
            size=(5.8, 2.35, 1.45),
            rot_euler=(0.0, 0.0, ang),
            bevel=0.0,
            mat_idx=MAT_STEEL,
        )

    # ---- 4 Lower Conduit Glowing Cyan-Amber Tibanna Gas Intake Vent Channels (Z = -47.0..-82.0) ----
    for i in range(4):
        ang = (2.0 * math.pi * i) / 4.0 + (math.pi / 4.0)
        ca, sa = math.cos(ang), math.sin(ang)
        for z_top, z_bot in ((-47.0, -61.5), (-65.0, -82.0)):
            r_top = shaft_r(z_top)
            r_bot = shaft_r(z_bot)
            add_beam_between(
                bm,
                uv_layer,
                ((r_top + 0.15) * ca, (r_top + 0.15) * sa, z_top),
                ((r_bot + 0.15) * ca, (r_bot + 0.15) * sa, z_bot),
                width=1.45,
                depth=1.10,
                mat_idx=MAT_STEEL,
                bevel=0.0,
            )
            add_beam_between(
                bm,
                uv_layer,
                ((r_top + 0.62) * ca, (r_top + 0.62) * sa, z_top - 0.65),
                ((r_bot + 0.62) * ca, (r_bot + 0.62) * sa, z_bot + 0.65),
                width=0.92,
                depth=0.28,
                mat_idx=MAT_INTAKE,
                bevel=0.0,
                uv_scale=0.14,
            )

    print("  [4] Underside Neck + Secondary Deck + Extractor Shaft + 4 Fin Pods: +%d faces" % (len(bm.faces) - t_before))


def build_tibanna_platform(mats):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    build_outer_main_deck(bm, uv_layer)
    build_storage_tank_ring(bm, uv_layer)
    build_central_refinery_tower(bm, uv_layer)
    build_underside_and_extractor_column(bm, uv_layer)

    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    mesh = bpy.data.meshes.new("Tibanna_Gas_Refinery_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    for m in mats:
        mesh.materials.append(m)

    obj = bpy.data.objects.new("Tibanna_Gas_Refinery", mesh)
    bpy.context.scene.collection.objects.link(obj)

    mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    mod.split_angle = math.radians(38.0)

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)

    return obj


# ---------------------------------------------------------------------------
# High-Resolution 2-Panel Sunlit Bespin Verification Sheet Renderer (Cycles)
# ---------------------------------------------------------------------------
def look_at(cam_obj, target_pt):
    direction = Vector(target_pt) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def setup_bespin_world(scene):
    """Rich Empire Strikes Back sunlit Bespin sky & warm golden-peach cloud horizon."""
    world = bpy.data.worlds.new("BespinSunlitWorld")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.25
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])

    # Soft horizontal Bespin cloudbank striations (stretched horizontally!)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (2.6, 2.6, 9.5)
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.2
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.62
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])

    # Camera views span approx Z_gen = 0.30..0.58 -> put full Bespin cloud-to-sky transition right there!
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    elts = ramp.color_ramp.elements
    elts[0].position = 0.00
    elts[0].color = (0.46, 0.22, 0.12, 1.0)  # Deep Bespin amber cloud belly
    elts[1].position = 0.34
    elts[1].color = (0.86, 0.50, 0.26, 1.0)  # Warm golden-apricot lower clouds
    e2 = elts.new(0.43)
    e2.color = (0.98, 0.78, 0.56, 1.0)       # Luminous Bespin horizon gold-peach glow
    e3 = elts.new(0.49)
    e3.color = (0.68, 0.74, 0.86, 1.0)       # Crisp sunlit Bespin horizon sky blue-lavender
    e4 = elts.new(0.57)
    e4.color = (0.34, 0.56, 0.86, 1.0)       # Sunlit Bespin upper sky blue
    e5 = elts.new(0.85)
    e5.color = (0.16, 0.32, 0.64, 1.0)       # Deep upper zenith blue
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])

    cloud_ramp = nt.nodes.new("ShaderNodeValToRGB")
    cloud_ramp.color_ramp.elements[0].position = 0.44
    cloud_ramp.color_ramp.elements[0].color = (0.0, 0.0, 0.0, 1.0)
    cloud_ramp.color_ramp.elements[1].position = 0.74
    cloud_ramp.color_ramp.elements[1].color = (0.46, 0.46, 0.46, 1.0)
    nt.links.new(noise.outputs["Fac"], cloud_ramp.inputs["Fac"])

    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "SCREEN"
    nt.links.new(cloud_ramp.outputs["Color"], mix.inputs["Factor"])
    nt.links.new(ramp.outputs["Color"], mix.inputs[6])
    mix.inputs[7].default_value = (1.0, 0.84, 0.68, 1.0)
    nt.links.new(mix.outputs[2], bg.inputs["Color"])


def render_verification_sheet(preview_png, tmp_dir):
    t0 = time.time()
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 44
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 960
    scene.render.image_settings.file_format = "PNG"
    vt_items = [e.identifier for e in scene.view_settings.bl_rna.properties["view_transform"].enum_items]
    scene.view_settings.view_transform = "AgX" if "AgX" in vt_items else "Filmic"
    scene.view_settings.exposure = 0.18

    setup_bespin_world(scene)

    key_d = bpy.data.lights.new("BespinKeySun", type="SUN")
    key_d.energy = 5.8
    key_d.color = (1.0, 0.90, 0.74)
    key_d.angle = math.radians(1.5)
    key_o = bpy.data.objects.new("BespinKeySun", key_d)
    scene.collection.objects.link(key_o)
    key_o.rotation_euler = Euler((math.radians(56.0), math.radians(-14.0), math.radians(-38.0)), "XYZ")

    fill_d = bpy.data.lights.new("BespinSkyFill", type="SUN")
    fill_d.energy = 1.60
    fill_d.color = (0.62, 0.80, 1.0)
    fill_d.angle = math.radians(8.0)
    fill_o = bpy.data.objects.new("BespinSkyFill", fill_d)
    scene.collection.objects.link(fill_o)
    fill_o.rotation_euler = Euler((math.radians(42.0), math.radians(24.0), math.radians(142.0)), "XYZ")

    bounce_d = bpy.data.lights.new("BespinCloudBounce", type="SUN")
    bounce_d.energy = 1.90
    bounce_d.color = (1.0, 0.66, 0.34)
    bounce_d.angle = math.radians(18.0)
    bounce_o = bpy.data.objects.new("BespinCloudBounce", bounce_d)
    scene.collection.objects.link(bounce_o)
    bounce_o.rotation_euler = Euler((math.radians(132.0), math.radians(10.0), math.radians(-22.0)), "XYZ")

    cam_d = bpy.data.cameras.new("VerifyCam")
    cam_d.clip_start = 0.5
    cam_d.clip_end = 5000.0
    cam_o = bpy.data.objects.new("VerifyCam", cam_d)
    scene.collection.objects.link(cam_o)
    scene.camera = cam_o

    # Panel 1: Full 3/4 Hero Beauty Shot (dramatic slight upward hero angle showing Bespin sky + clouds!)
    p_hero = os.path.join(tmp_dir, "panel_hero.png")
    cam_d.lens = 42.0
    cam_o.location = Vector((-162.0, -206.0, 26.0))
    look_at(cam_o, (0.0, 0.0, -21.0))
    scene.render.filepath = p_hero
    bpy.ops.render.render(write_still=True)

    # Panel 2: Closer Architectural Detail Shot (copper domes, girth bands, pipes, glowing tower tiers & crown!)
    p_close = os.path.join(tmp_dir, "panel_closeup.png")
    cam_d.lens = 50.0
    cam_o.location = Vector((-78.0, -98.0, 22.0))
    look_at(cam_o, (3.0, 2.0, 12.5))
    scene.render.filepath = p_close
    bpy.ops.render.render(write_still=True)

    for o in (key_o, fill_o, bounce_o, cam_o):
        bpy.data.objects.remove(o, do_unlink=True)

    im1 = Image.open(p_hero).convert("RGB")
    im2 = Image.open(p_close).convert("RGB")
    div = 8
    sheet = Image.new("RGB", (im1.width + div + im2.width, im1.height), (20, 16, 14))
    sheet.paste(im1, (0, 0))
    sheet.paste(im2, (im1.width + div, 0))
    os.makedirs(os.path.dirname(preview_png), exist_ok=True)
    sheet.save(preview_png, format="PNG", optimize=True)
    print("Saved 2-panel verification sheet to %s (%.1fs)" % (preview_png, time.time() - t0))


# ---------------------------------------------------------------------------
# Main Entry Point
# ---------------------------------------------------------------------------
def main():
    t_start = time.time()
    out_glb, preview_png, skip_render = parse_args()

    clear_scene()
    _IMG_CACHE.clear()

    with tempfile.TemporaryDirectory(prefix="tibanna_pbr_") as tmp_dir:
        tex_dir = os.path.join(tmp_dir, "tex")
        tex = generate_textures(tex_dir)
        mats = build_materials(tex)
        obj = build_tibanna_platform(mats)

        verts = len(obj.data.vertices)
        tris = sum(max(0, len(p.vertices) - 2) for p in obj.data.polygons)
        bb = [obj.matrix_world @ Vector(c) for c in obj.bound_box]
        min_x = min(p.x for p in bb)
        max_x = max(p.x for p in bb)
        min_y = min(p.y for p in bb)
        max_y = max(p.y for p in bb)
        min_z = min(p.z for p in bb)
        max_z = max(p.z for p in bb)

        print("==============================================================")
        print("TIBANNA GAS PLATFORM / REFINERY SUMMARY")
        print("  Vertices: %d | Triangles: %d" % (verts, tris))
        print(
            "  Blender BBox (Z-up): X=[%.2f..%.2f] Y=[%.2f..%.2f] Z=[%.2f..%.2f]"
            % (min_x, max_x, min_y, max_y, min_z, max_z)
        )
        print(
            "  Godot   BBox (Y-up): X=[%.2f..%.2f] (%.2f) | Y=[%.2f..%.2f] (%.2f) | Z=[%.2f..%.2f] (%.2f)"
            % (min_x, max_x, max_x - min_x, min_z, max_z, max_z - min_z, -max_y, -min_y, max_y - min_y)
        )
        print("  Materials (%d):" % len(obj.data.materials))
        for idx, m in enumerate(obj.data.materials):
            print("    [%d] %s" % (idx, m.name))
        print("==============================================================")

        if not skip_render:
            render_verification_sheet(preview_png, tmp_dir)

        os.makedirs(os.path.dirname(out_glb), exist_ok=True)
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.export_scene.gltf(
            filepath=out_glb,
            use_selection=True,
            export_format="GLB",
            export_yup=True,
            export_apply=True,
            export_texcoords=True,
            export_normals=True,
            export_tangents=False,
            export_materials="EXPORT",
            export_image_format="AUTO",
        )
        sz_mb = os.path.getsize(out_glb) / (1024.0 * 1024.0)
        print("EXPORTED GLB: %s (%.2f MB, tris=%d, total=%.1fs)" % (out_glb, sz_mb, tris, time.time() - t_start))


if __name__ == "__main__":
    main()
