#!/usr/bin/env python3
"""
Build Film-Reference AAA CIS Hardcell-Class Interstellar Transport for Omega Squadrons v0.23.2.

Exports a single packed 2K PBR GLB asset (Y-up glTF 2.0):
  assets/env/geonosis_hardcell.glb (~220.0m tall, 3 tripod footpads grounded at Y=0.0m)

Also re-imports the exported GLB and renders a 6-panel (3x2) high-resolution studio
verification sheet comparing all key elevations, underside, and close-up details.

Usage:
  blender --background --python tools/build_hardcell_v0232.py -- [--out-root <repo>] [--studio-out <png>] [--skip-render]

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


DEFAULT_STUDIO_OUT = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0232_hardcell_studio.png"
)

# Canonical dimensions (Blender Z-up, meters -> glTF Y-up)
TOTAL_HEIGHT = 220.0
HULL_Z_MIN = 119.5
HULL_Z_MAX = 207.2
TANK_Z_MIN = 23.0
TANK_Z_MAX = 89.5
TANK_ORBIT_R = 32.5
TANK_RADIUS = 8.6
TANK_PAIR_HALF_DEG = 16.5


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    studio_out = DEFAULT_STUDIO_OUT
    skip_render = False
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
        else:
            i += 1
    return repo_root, studio_out, skip_render


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ===========================================================================
# 1. Analytic Upper Hull Ogive Profile (Shared by Hull + All Attached Parts)
# ===========================================================================

def upper_hull_radius(z):
    """Exact rounded bullet / artillery-ogive radius profile (meters) for Z in [119.5, 207.2]."""
    if z <= 121.0:
        t = max(0.0, (z - 119.5) / 1.5)
        return 32.8 + 2.0 * t
    if z <= 123.5:
        t = (z - 121.0) / 2.5
        return 34.8 + 0.65 * math.sin(t * math.pi * 0.5)
    if z <= 196.5:
        t = (z - 123.5) / (196.5 - 123.5)
        # Fuller muscular artillery-ogive / acorn curvature matching Ref 1 & Ref 5!
        return 35.45 - 20.65 * (t ** 1.92)
    if z <= 197.4:
        t = (z - 196.5) / 0.9
        return 14.8 - 1.4 * t
    u = min(1.0, max(0.0, (z - 197.4) / (207.2 - 197.4)))
    return 13.4 * math.sqrt(max(0.0, 1.0 - u * u))


def under_bowl_radius(z):
    """Wide segmented dark-gunmetal hemispherical under-bowl radius for Z in [95.0, 113.2]."""
    t = min(1.0, max(0.0, (z - 95.0) / (113.2 - 95.0)))
    # Smooth bulbous hemisphere expanding from waist r=15.0m to r=39.2m under bronze collar
    return 15.0 + 24.2 * math.sin(t * math.pi * 0.5) ** 0.86


# ===========================================================================
# 2. Vectorized 2K Procedural PBR Texture Engine (NumPy + PIL)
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


def _save_jpg(arr_u8, path, quality=92):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(arr_u8, mode="RGB").save(path, format="JPEG", quality=quality, optimize=True)


def _make_vertical_streaks(size, freq_x=24, seed=901):
    s_small = size // 4
    n = _fbm_tileable(s_small, freq_x, 4, seed=seed)
    # Stretch vertically for realistic rain/soot drip streaks
    v_blur = (
        np.roll(n, -2, axis=0)
        + np.roll(n, -1, axis=0)
        + n
        + np.roll(n, 1, axis=0)
        + np.roll(n, 2, axis=0)
    ) * 0.2
    col_mean = np.mean(v_blur, axis=0, keepdims=True)
    mix = 0.55 * col_mean + 0.45 * v_blur
    im = Image.fromarray(np.clip(mix * 255.0, 0, 255).astype(np.uint8), mode="L")
    return np.asarray(im.resize((size, size), Image.BILINEAR), dtype=np.float32) / 255.0


def _build_panel_grid(size, seed=2002, row_range=(90, 190), col_range=(100, 230), hatch_prob=0.22):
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
        if cy < S - 48:
            y_cuts.append(cy)
    y_cuts.append(S)

    for iy in range(len(y_cuts) - 1):
        y0, y1 = y_cuts[iy], y_cuts[iy + 1]
        row_h = y1 - y0
        seam[y0 : min(S, y0 + 4), :] = 1.0
        if y0 + 8 < S:
            bevel[y0 + 4 : min(S, y0 + 8), :] += 0.50
        if y0 - 4 >= 0:
            bevel[y0 - 4 : y0, :] -= 0.30

        brng = np.random.default_rng(seed + 1700 + iy * 37)
        x_cuts = [0]
        cx = 0
        while cx < S - col_range[0]:
            cx += int(brng.integers(col_range[0], col_range[1]))
            if cx < S - 52:
                x_cuts.append(cx)
        x_cuts.append(S)

        for ix in range(len(x_cuts) - 1):
            x0, x1 = x_cuts[ix], x_cuts[ix + 1]
            pw = x1 - x0
            v = float(brng.uniform(-0.085, 0.085))
            pvar[y0:y1, x0:x1] = v
            pheight[y0:y1, x0:x1] += v * 1.8
            seam[y0:y1, x0 : min(S, x0 + 4)] = np.maximum(seam[y0:y1, x0 : min(S, x0 + 4)], 0.92)
            if x0 + 7 < S:
                bevel[y0:y1, x0 + 4 : min(S, x0 + 7)] += 0.38
            if row_h >= 68 and pw >= 76:
                for ry in range(y0 + 14, y1 - 12, max(24, row_h // 4)):
                    rivet[ry : ry + 3, x0 + 12 : x0 + 15] = 1.0
                    rivet[ry : ry + 3, x1 - 15 : x1 - 12] = 1.0
                for rx in range(x0 + 22, x1 - 18, max(30, pw // 4)):
                    rivet[y0 + 12 : y0 + 15, rx : rx + 3] = 1.0
                    rivet[y1 - 15 : y1 - 12, rx : rx + 3] = 1.0
            if brng.random() < hatch_prob and row_h >= 100 and pw >= 110:
                hy0 = y0 + int(row_h * 0.25)
                hy1 = y1 - int(row_h * 0.25)
                hx0 = x0 + int(pw * 0.22)
                hx1 = x1 - int(pw * 0.22)
                pheight[hy0:hy1, hx0:hx1] -= 0.30
                seam[hy0 : hy0 + 3, hx0:hx1] = 1.0
                seam[hy1 - 3 : hy1, hx0:hx1] = 1.0
                seam[hy0:hy1, hx0 : hx0 + 3] = 1.0
                seam[hy0:hy1, hx1 - 3 : hx1] = 1.0
    return seam, bevel, pvar, pheight, rivet


def generate_hardcell_textures(tex_dir):
    """
    Generate 6 bespoke 2K PBR texture sets matching the 6 Episode II / BF2 references:
      1. upper_hull: Weathered sage-grey/steel aztec armor + exact stepped/pixelated
                     mustard-olive-yellow tactical stripe + shoulder grooves + decals.
      2. bronze_ring: Rich weathered bronze/copper/ochre saucer collar & knee cuff armor.
      3. booster_tank: Cylindrical fuel tank steel + dual mustard-olive bands + vertical seams.
      4. dark_gunmetal: Segmented under-bowl, leg joints, turret greebles, inner core drum.
      5. steel_machinery: Exposed industrial pipe drum cage, top deck manifolds, ribs, masts.
      6. vent_ember: Subtle dark recessed louver slit diagnostic ember (zero neon blobs!).
    """
    os.makedirs(tex_dir, exist_ok=True)
    S = 2048
    paths = {}

    dust_col = np.array([0.52, 0.34, 0.22], dtype=np.float32)
    soot_col = np.array([0.10, 0.10, 0.095], dtype=np.float32)

    # -----------------------------------------------------------------------
    # 1. UPPER BULLET HULL (2K Cylindrical UV: u in [0,1]=360deg, v in [0,1]=Z 119.5..206.5)
    # -----------------------------------------------------------------------
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    u = xx / float(S)
    v = 1.0 - (yy / float(S))  # Blender v=0 at bottom row, v=1 at top row
    z_map = HULL_Z_MIN + v * (HULL_Z_MAX - HULL_Z_MIN)

    # 3-fold symmetry sector coordinate: u_sec=0/1 -> spines (0,120,240), u_sec=0.5 -> blister/channel (60,180,300)
    u_sec = (u * 3.0) % 1.0

    # Multi-scale ILM Star Wars aztec/tile mosaic (matching Ref 4 & Ref 5!)
    az_lg_x = np.floor(u * 36.0).astype(np.int64)
    az_lg_y = np.floor(v * 24.0).astype(np.int64)
    az_sm_x = np.floor(u * 72.0).astype(np.int64)
    az_sm_y = np.floor(v * 48.0).astype(np.int64)
    az_lg = (_hash2(az_lg_x, az_lg_y, seed=301) - 0.5) * 0.15
    az_sm = (_hash2(az_sm_x, az_sm_y, seed=307) - 0.5) * 0.10

    seam_u, bevel_u, pvar_u, pheight_u, rivet_u = _build_panel_grid(
        S, seed=3101, row_range=(120, 230), col_range=(135, 260), hatch_prob=0.14
    )
    fbm_mac = _fbm_tileable(S, 8, 5, seed=3113)
    fbm_mic = _fbm_tileable(S, 64, 3, seed=3127)
    streaks = _make_vertical_streaks(S, freq_x=36, seed=3137)

    # Architectural horizontal seams (louver border, subtle hull bands, shoulder steps, crown seam)
    horiz_seam = np.zeros((S, S), dtype=np.float32)
    for z_line, half_w in [
        (122.7, 0.25),
        (129.4, 0.25),
        (144.5, 0.18),
        (158.0, 0.14),
        (181.4, 0.16),
        (185.6, 0.34),
        (189.2, 0.34),
        (192.6, 0.34),
        (196.5, 0.42),
    ]:
        horiz_seam = np.maximum(horiz_seam, (np.abs(z_map - z_line) < half_w).astype(np.float32))

    # Fine vertical panel grooves aligned with 3-fold symmetry
    vert_seam = np.zeros((S, S), dtype=np.float32)
    for u_line in [0.00, 0.04, 0.25, 0.455, 0.50, 0.545, 0.75, 0.96]:
        du = np.minimum(np.abs(u_sec - u_line), 1.0 - np.abs(u_sec - u_line))
        vert_seam = np.maximum(vert_seam, (du < 0.0022).astype(np.float32))

    # Keep aerospace hull seams crisp & fine (avoid heavy dark mortar grid over painted armor!)
    all_seam = np.clip(seam_u * 0.42 + horiz_seam * 0.88 + vert_seam * 0.72, 0.0, 1.0)

    # Base weathered sage-grey / cool gunmetal hull color (matching Ref 1, Ref 4, Ref 5)
    c_hull_base = np.array([0.42, 0.445, 0.425], dtype=np.float32)
    c_hull_cool = np.array([0.35, 0.385, 0.380], dtype=np.float32)
    c_hull_light = np.array([0.54, 0.560, 0.540], dtype=np.float32)
    tone_mix = np.clip(0.5 + az_lg * 2.1 + az_sm * 1.3 + (fbm_mac - 0.5) * 0.32, 0.0, 1.0)
    hull_alb = (
        c_hull_cool[None, None, :] * (1.0 - tone_mix[..., None])
        + c_hull_light[None, None, :] * (tone_mix[..., None])
    )
    hull_alb = hull_alb * 0.55 + c_hull_base[None, None, :] * 0.45
    hull_alb *= (1.0 + pvar_u[..., None] * 0.55 + (fbm_mic[..., None] - 0.5) * 0.08)

    # Slightly darker recessed lower louver zone (Z = 123.0 .. 129.0m)
    in_louver = ((z_map >= 122.9) & (z_map <= 129.1)).astype(np.float32)
    hull_alb *= (1.0 - in_louver[..., None] * 0.42)

    # ICONIC STEPPED / PIXELATED MUSTARD-OLIVE-YELLOW TACTICAL STRIPE (Ref 1, Ref 4, Ref 5!)
    yel_mask = np.zeros((S, S), dtype=np.float32)
    for lo_u, hi_u in [(0.042, 0.458), (0.542, 0.958)]:
        in_hp = (u_sec >= lo_u) & (u_sec <= hi_u)
        p = np.clip((u_sec - lo_u) / (hi_u - lo_u), 0.0, 1.0)
        z_bot = np.full_like(p, 165.0)
        z_top = np.full_like(p, 179.5)
        # Central blocky rectangular drop tab (exact inverted-T silhouette in Ref 1!)
        mid_tab = (p >= 0.30) & (p <= 0.70)
        z_bot = np.where(mid_tab, 159.5, z_bot)
        # Secondary subtle stepped pixel notches near panel edges (Ref 4 pixelation!)
        notch_l = (p >= 0.12) & (p < 0.23)
        notch_r = (p > 0.77) & (p <= 0.88)
        z_top = np.where(notch_l, 176.8, z_top)
        z_bot = np.where(notch_r, 167.2, z_bot)
        top_step = (p >= 0.38) & (p <= 0.62)
        z_top = np.where(top_step, 181.0, z_top)
        in_band = in_hp & (z_map >= z_bot) & (z_map <= z_top)
        yel_mask = np.maximum(yel_mask, in_band.astype(np.float32))

    # Realistic edge wear & subtle chipping without heavy brick grid lines!
    chip = np.clip((fbm_mic - 0.72) * 3.2 + all_seam * 0.35, 0.0, 1.0)
    yel_eff = np.clip(yel_mask * (1.0 - chip * 0.32), 0.0, 1.0)

    # Weathered olive-mustard-ochre paint (matching Ref 1, Ref 4, Ref 5 -- desaturated, grounded!)
    c_yel_hi = np.array([0.62, 0.56, 0.25], dtype=np.float32)
    c_yel_lo = np.array([0.48, 0.43, 0.19], dtype=np.float32)
    yel_var = np.clip(0.5 + az_lg * 2.2 + az_sm * 1.4 + (fbm_mac - 0.5) * 0.35, 0.0, 1.0)
    yel_col = c_yel_lo[None, None, :] * (1.0 - yel_var[..., None]) + c_yel_hi[None, None, :] * yel_var[..., None]
    hull_alb = hull_alb * (1.0 - yel_eff[..., None]) + yel_col * yel_eff[..., None]

    # Small muted ochre CIS technical stencil markings near lower hull (Ref 5 detail!)
    decal_mask = np.zeros((S, S), dtype=np.float32)
    for du_c in [0.18, 0.82]:
        dm = (np.abs(u_sec - du_c) < 0.015) & (z_map >= 133.5) & (z_map <= 138.8)
        decal_mask = np.maximum(decal_mask, dm.astype(np.float32))
    c_decal = np.array([0.55, 0.42, 0.18], dtype=np.float32)
    hull_alb = hull_alb * (1.0 - decal_mask[..., None] * 0.60) + c_decal * (decal_mask[..., None] * 0.60)

    # Subtle radial panel seams on lower half of crown dome
    in_crown = (z_map >= 197.4).astype(np.float32)
    crown_rib = np.power(np.abs(np.cos(u * math.pi * 12.0)), 8.0) * in_crown * (z_map < 204.2).astype(np.float32)
    hull_alb *= (1.0 - crown_rib[..., None] * 0.15)

    # Fine aerospace seam shading, subtle rivets, vertical soot streaks & subtle Geonosis lower dust
    hull_alb *= (1.0 - all_seam[..., None] * 0.36) * (1.0 - rivet_u[..., None] * 0.20)
    hull_alb += bevel_u[..., None] * 0.038
    soot_m = np.clip((streaks * 0.65 + fbm_mac * 0.35 - 0.50) * 1.55, 0.0, 0.42)
    hull_alb = hull_alb * (1.0 - soot_m[..., None] * 0.46) + soot_col * (soot_m[..., None] * 0.46)
    low_dust = np.clip((136.0 - z_map) / 17.0, 0.0, 1.0) * (0.35 + 0.65 * fbm_mac) * 0.32
    hull_alb = hull_alb * (1.0 - low_dust[..., None]) + dust_col * low_dust[..., None]

    h_hull = (
        pheight_u * 0.28
        + az_lg * 0.22
        - all_seam * 0.68
        - rivet_u * 0.32
        + bevel_u * 0.18
        + crown_rib * 0.28
        + (fbm_mic - 0.5) * 0.14
    )
    hull_nrm = _height_to_normal(h_hull, strength=3.1)
    hull_ao = np.clip(1.0 - all_seam * 0.38 - rivet_u * 0.14 - soot_m * 0.22 - in_louver * 0.30, 0.32, 1.0)
    hull_rgh = np.clip(
        0.40
        + (fbm_mac - 0.5) * 0.16
        + yel_eff * 0.18
        + soot_m * 0.24
        + low_dust * 0.34
        + all_seam * 0.14
        - bevel_u * 0.08,
        0.26,
        0.92,
    )
    hull_met = np.clip(
        0.68 - yel_eff * 0.46 - low_dust * 0.42 - soot_m * 0.26 - all_seam * 0.14 + bevel_u * 0.10,
        0.10,
        0.86,
    )
    hull_orm = np.clip(np.stack([hull_ao, hull_rgh, hull_met], axis=-1) * 255.0, 0, 255).astype(np.uint8)

    paths["hull_alb"] = os.path.join(tex_dir, "hc_upper_hull_alb.jpg")
    paths["hull_nrm"] = os.path.join(tex_dir, "hc_upper_hull_nrm.jpg")
    paths["hull_orm"] = os.path.join(tex_dir, "hc_upper_hull_orm.jpg")
    _save_jpg(np.clip(hull_alb * 255.0, 12, 240).astype(np.uint8), paths["hull_alb"], 90)
    _save_jpg(hull_nrm, paths["hull_nrm"], 90)
    _save_jpg(hull_orm, paths["hull_orm"], 88)

    # -----------------------------------------------------------------------
    # 2. BRONZE / COPPER / OCHRE EQUATORIAL SAUCER RING & LEG KNEE CUFFS (2K)
    # -----------------------------------------------------------------------
    seam_b, bevel_b, pvar_b, pheight_b, rivet_b = _build_panel_grid(
        S, seed=3201, row_range=(140, 260), col_range=(150, 280), hatch_prob=0.12
    )
    fbm_b1 = _fbm_tileable(S, 8, 5, seed=3217)
    fbm_b2 = _fbm_tileable(S, 64, 3, seed=3229)
    brush = _fbm_tileable(S // 2, 4, 3, seed=3251)
    brush_u = np.repeat(np.mean(brush, axis=1, keepdims=True), S // 2, axis=1)
    brush_hi = (
        np.asarray(
            Image.fromarray(np.clip(brush_u * 255.0, 0, 255).astype(np.uint8), mode="L").resize(
                (S, S), Image.BILINEAR
            ),
            dtype=np.float32,
        )
        / 255.0
    )

    # Rich antique ochre-bronze matching Ref 1 & Ref 4!
    c_bronze = np.array([0.55, 0.42, 0.23], dtype=np.float32)
    c_bronze_dark = np.array([0.28, 0.21, 0.11], dtype=np.float32)
    patina = np.clip((fbm_b1 - 0.44) * 1.5, 0.0, 0.65)
    br_alb = c_bronze[None, None, :] * (1.0 - patina[..., None] * 0.42) + c_bronze_dark * (patina[..., None] * 0.42)
    br_alb *= (1.0 + pvar_b[..., None] * 0.65 + (brush_hi[..., None] - 0.5) * 0.14 + (fbm_b2[..., None] - 0.5) * 0.08)
    br_alb *= (1.0 - seam_b[..., None] * 0.38) * (1.0 - rivet_b[..., None] * 0.24)
    br_alb += bevel_b[..., None] * np.array([0.10, 0.08, 0.04], dtype=np.float32)
    br_dust = np.clip(seam_b * 0.45 + np.clip(fbm_b1 - 0.64, 0.0, 1.0) * 0.65, 0.0, 0.36)
    br_alb = br_alb * (1.0 - br_dust[..., None] * 0.36) + dust_col * (br_dust[..., None] * 0.36)

    br_nrm = _height_to_normal(
        pheight_b * 0.32 - seam_b * 0.68 - rivet_b * 0.36 + bevel_b * 0.22 + (fbm_b2 - 0.5) * 0.14,
        strength=3.2,
    )
    br_orm = np.stack(
        [
            np.clip(1.0 - seam_b * 0.40 - rivet_b * 0.18 - patina * 0.14, 0.34, 1.0),
            np.clip(0.32 + patina * 0.22 + seam_b * 0.20 + br_dust * 0.34 - bevel_b * 0.10, 0.20, 0.88),
            np.clip(0.84 - br_dust * 0.44 - patina * 0.14 - seam_b * 0.16 + bevel_b * 0.08, 0.24, 0.94),
        ],
        axis=-1,
    )
    paths["bronze_alb"] = os.path.join(tex_dir, "hc_bronze_alb.jpg")
    paths["bronze_nrm"] = os.path.join(tex_dir, "hc_bronze_nrm.jpg")
    paths["bronze_orm"] = os.path.join(tex_dir, "hc_bronze_orm.jpg")
    _save_jpg(np.clip(br_alb * 255.0, 12, 238).astype(np.uint8), paths["bronze_alb"], 90)
    _save_jpg(br_nrm, paths["bronze_nrm"], 90)
    _save_jpg(np.clip(br_orm * 255.0, 0, 255).astype(np.uint8), paths["bronze_orm"], 88)

    # -----------------------------------------------------------------------
    # 3. BOOSTER / FUEL TANK PODS (2K Cylindrical UV: v in [0,1] = Z 26..89.5m)
    # -----------------------------------------------------------------------
    z_tank = 26.0 + v * (89.5 - 26.0)
    seam_t, bevel_t, pvar_t, pheight_t, rivet_t = _build_panel_grid(
        S, seed=3301, row_range=(135, 240), col_range=(140, 250), hatch_prob=0.14
    )
    fbm_t1 = _fbm_tileable(S, 8, 5, seed=3313)
    fbm_t2 = _fbm_tileable(S, 64, 3, seed=3329)
    str_t = _make_vertical_streaks(S, freq_x=28, seed=3343)

    t_vseam = (np.abs(((u * 6.0) % 1.0) - 0.5) > 0.488).astype(np.float32)
    t_hseam = np.zeros((S, S), dtype=np.float32)
    for zl in [30.2, 36.6, 54.5, 72.8, 79.8, 83.4]:
        t_hseam = np.maximum(t_hseam, (np.abs(z_tank - zl) < 0.30).astype(np.float32))
    t_seam = np.clip(seam_t * 0.40 + t_vseam * 0.85 + t_hseam * 0.95, 0.0, 1.0)

    c_tk_base = np.array([0.44, 0.455, 0.435], dtype=np.float32)
    tk_alb = c_tk_base[None, None, :] * (
        1.0 + pvar_t[..., None] * 0.55 + (fbm_t1[..., None] - 0.5) * 0.16 + (fbm_t2[..., None] - 0.5) * 0.08
    )

    band_lo = ((z_tank >= 30.4) & (z_tank <= 36.4)).astype(np.float32)
    band_hi = ((z_tank >= 73.0) & (z_tank <= 79.6)).astype(np.float32)
    t_yel = np.maximum(band_lo, band_hi)
    t_chip = np.clip((fbm_t2 - 0.70) * 3.2 + t_seam * 0.40, 0.0, 1.0)
    t_yel_eff = np.clip(t_yel * (1.0 - t_chip * 0.34), 0.0, 1.0)

    c_tyel = np.array([0.58, 0.52, 0.23], dtype=np.float32)
    tyel_mod = c_tyel[None, None, :] * (0.88 + 0.24 * fbm_t1[..., None])
    tk_alb = tk_alb * (1.0 - t_yel_eff[..., None]) + tyel_mod * t_yel_eff[..., None]

    t_soot = np.clip((str_t * 0.62 + fbm_t1 * 0.38 - 0.46) * 1.65, 0.0, 0.50)
    bot_char = np.clip((31.2 - z_tank) / 5.2, 0.0, 1.0) * 0.50
    t_soot = np.clip(t_soot + bot_char, 0.0, 0.68)
    tk_alb *= (1.0 - t_seam[..., None] * 0.36) * (1.0 - rivet_t[..., None] * 0.20)
    tk_alb += bevel_t[..., None] * 0.042
    tk_alb = tk_alb * (1.0 - t_soot[..., None] * 0.50) + soot_col * (t_soot[..., None] * 0.50)
    t_dust = np.clip((37.0 - z_tank) / 13.0, 0.0, 1.0) * (0.4 + 0.6 * fbm_t1) * 0.30
    tk_alb = tk_alb * (1.0 - t_dust[..., None]) + dust_col * t_dust[..., None]

    tk_nrm = _height_to_normal(
        pheight_t * 0.28 - t_seam * 0.72 - rivet_t * 0.32 + bevel_t * 0.18 + (fbm_t2 - 0.5) * 0.14,
        strength=3.3,
    )
    tk_orm = np.stack(
        [
            np.clip(1.0 - t_seam * 0.40 - t_soot * 0.25 - rivet_t * 0.14, 0.30, 1.0),
            np.clip(0.39 + t_yel_eff * 0.18 + t_soot * 0.24 + t_dust * 0.34 + (fbm_t1 - 0.5) * 0.16, 0.24, 0.92),
            np.clip(0.73 - t_yel_eff * 0.48 - t_soot * 0.28 - t_dust * 0.42 - t_seam * 0.14, 0.10, 0.88),
        ],
        axis=-1,
    )
    paths["tank_alb"] = os.path.join(tex_dir, "hc_tank_alb.jpg")
    paths["tank_nrm"] = os.path.join(tex_dir, "hc_tank_nrm.jpg")
    paths["tank_orm"] = os.path.join(tex_dir, "hc_tank_orm.jpg")
    _save_jpg(np.clip(tk_alb * 255.0, 12, 236).astype(np.uint8), paths["tank_alb"], 90)
    _save_jpg(tk_nrm, paths["tank_nrm"], 90)
    _save_jpg(np.clip(tk_orm * 255.0, 0, 255).astype(np.uint8), paths["tank_orm"], 88)

    # -----------------------------------------------------------------------
    # 4. DARK GUNMETAL (1K Tiled -- Segmented Under-Bowl, Leg Joints, Turrets, Inner Drum)
    # -----------------------------------------------------------------------
    SD = 1024
    yyd, _ = np.mgrid[0:SD, 0:SD].astype(np.float32)
    seam_d, bevel_d, pvar_d, pheight_d, rivet_d = _build_panel_grid(
        SD, seed=3401, row_range=(68, 130), col_range=(78, 150), hatch_prob=0.22
    )
    fbm_d1 = _fbm_tileable(SD, 8, 5, seed=3413)
    fbm_d2 = _fbm_tileable(SD, 48, 3, seed=3433)
    rib_y = ((yyd.astype(np.int64) % 32) < 3).astype(np.float32) * 0.45
    d_groove = np.clip(seam_d * 0.72 + rib_y * 0.45, 0.0, 1.0)

    c_dark = np.array([0.215, 0.225, 0.220], dtype=np.float32)
    dk_alb = c_dark[None, None, :] * (
        1.0 + pvar_d[..., None] * 0.75 + (fbm_d1[..., None] - 0.5) * 0.22 + (fbm_d2[..., None] - 0.5) * 0.10
    )
    dk_alb *= (1.0 - d_groove[..., None] * 0.42) * (1.0 - rivet_d[..., None] * 0.22)
    dk_alb += bevel_d[..., None] * 0.055
    d_dust = np.clip(d_groove * 0.34 + np.clip(fbm_d1 - 0.62, 0.0, 1.0) * 0.68, 0.0, 0.38)
    dk_alb = dk_alb * (1.0 - d_dust[..., None] * 0.34) + dust_col * (d_dust[..., None] * 0.34)

    dk_nrm = _height_to_normal(
        pheight_d * 0.32 - d_groove * 0.68 - rivet_d * 0.32 + bevel_d * 0.22 + (fbm_d2 - 0.5) * 0.16,
        strength=3.6,
    )
    dk_orm = np.stack(
        [
            np.clip(1.0 - d_groove * 0.44 - rivet_d * 0.16, 0.30, 1.0),
            np.clip(0.38 + (fbm_d1 - 0.5) * 0.18 + d_groove * 0.20 + d_dust * 0.34 - bevel_d * 0.10, 0.22, 0.92),
            np.clip(0.78 - d_dust * 0.44 - d_groove * 0.16 + bevel_d * 0.08, 0.18, 0.92),
        ],
        axis=-1,
    )
    paths["dark_alb"] = os.path.join(tex_dir, "hc_dark_alb.jpg")
    paths["dark_nrm"] = os.path.join(tex_dir, "hc_dark_nrm.jpg")
    paths["dark_orm"] = os.path.join(tex_dir, "hc_dark_orm.jpg")
    _save_jpg(np.clip(dk_alb * 255.0, 10, 210).astype(np.uint8), paths["dark_alb"], 90)
    _save_jpg(dk_nrm, paths["dark_nrm"], 90)
    _save_jpg(np.clip(dk_orm * 255.0, 0, 255).astype(np.uint8), paths["dark_orm"], 88)

    # -----------------------------------------------------------------------
    # 5. INDUSTRIAL STEEL MACHINERY (1K Tiled -- Pipe Drum, Deck Rings, Spines, Masts, Dome Ribs)
    # -----------------------------------------------------------------------
    seam_s, bevel_s, pvar_s, pheight_s, rivet_s = _build_panel_grid(
        SD, seed=3501, row_range=(72, 140), col_range=(82, 160), hatch_prob=0.18
    )
    fbm_s1 = _fbm_tileable(SD, 8, 5, seed=3517)
    fbm_s2 = _fbm_tileable(SD, 48, 3, seed=3533)
    str_s = _make_vertical_streaks(SD, freq_x=20, seed=3541)

    c_steel = np.array([0.42, 0.435, 0.418], dtype=np.float32)
    st_alb = c_steel[None, None, :] * (
        1.0 + pvar_s[..., None] * 0.72 + (fbm_s1[..., None] - 0.5) * 0.18 + (fbm_s2[..., None] - 0.5) * 0.09
    )
    st_alb *= (1.0 - seam_s[..., None] * 0.38) * (1.0 - rivet_s[..., None] * 0.22)
    st_alb += bevel_s[..., None] * 0.060
    s_soot = np.clip((str_s * 0.58 + fbm_s1 * 0.42 - 0.50) * 1.5, 0.0, 0.40)
    st_alb = st_alb * (1.0 - s_soot[..., None] * 0.44) + soot_col * (s_soot[..., None] * 0.44)
    s_dust = np.clip(seam_s * 0.36 + np.clip(fbm_s1 - 0.62, 0.0, 1.0) * 0.65, 0.0, 0.36)
    st_alb = st_alb * (1.0 - s_dust[..., None] * 0.34) + dust_col * (s_dust[..., None] * 0.34)

    st_nrm = _height_to_normal(
        pheight_s * 0.34 - seam_s * 0.68 - rivet_s * 0.36 + bevel_s * 0.24 + (fbm_s2 - 0.5) * 0.14,
        strength=3.4,
    )
    st_orm = np.stack(
        [
            np.clip(1.0 - seam_s * 0.42 - rivet_s * 0.18 - s_soot * 0.20, 0.32, 1.0),
            np.clip(0.35 + (fbm_s1 - 0.5) * 0.16 + s_soot * 0.22 + s_dust * 0.34 + seam_s * 0.16 - bevel_s * 0.10, 0.22, 0.92),
            np.clip(0.76 - s_dust * 0.42 - s_soot * 0.24 - seam_s * 0.16 + bevel_s * 0.08, 0.18, 0.92),
        ],
        axis=-1,
    )
    paths["steel_alb"] = os.path.join(tex_dir, "hc_steel_alb.jpg")
    paths["steel_nrm"] = os.path.join(tex_dir, "hc_steel_nrm.jpg")
    paths["steel_orm"] = os.path.join(tex_dir, "hc_steel_orm.jpg")
    _save_jpg(np.clip(st_alb * 255.0, 12, 232).astype(np.uint8), paths["steel_alb"], 90)
    _save_jpg(st_nrm, paths["steel_nrm"], 90)
    _save_jpg(np.clip(st_orm * 255.0, 0, 255).astype(np.uint8), paths["steel_orm"], 88)

    # -----------------------------------------------------------------------
    # 6. SUBTLE RECESSED DIAGNOSTIC VENT & DORMANT ENGINE EMBER (512x512)
    # -----------------------------------------------------------------------
    SE = 512
    ey, ex = np.mgrid[0:SE, 0:SE].astype(np.float32) / float(SE)
    slit = ((np.sin(ey * math.pi * 16.0) > 0.55) & (ex > 0.08) & (ex < 0.92)).astype(np.float32)
    en = _fbm_tileable(SE, 8, 3, seed=3601)
    glow = slit * (0.55 + 0.45 * en)
    e_emi = np.stack(
        [
            np.clip(glow * 0.92, 0.0, 1.0),
            np.clip(glow * 0.46, 0.0, 1.0),
            np.clip(glow * 0.12, 0.0, 1.0),
        ],
        axis=-1,
    )
    e_alb = np.array([0.08, 0.075, 0.07], dtype=np.float32)[None, None, :] * (1.0 - glow[..., None]) + e_emi * 0.65
    paths["ember_alb"] = os.path.join(tex_dir, "hc_ember_alb.jpg")
    paths["ember_emi"] = os.path.join(tex_dir, "hc_ember_emi.jpg")
    _save_jpg(np.clip(e_alb * 255.0, 0, 255).astype(np.uint8), paths["ember_alb"], 90)
    _save_jpg(np.clip(e_emi * 255.0, 0, 255).astype(np.uint8), paths["ember_emi"], 90)

    return paths


# ===========================================================================
# 3. Blender 5.3 PBR + glTF 2.0 ORM Material Builder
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
    metallic=0.10,
    roughness=0.65,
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


# ===========================================================================
# 4. BMesh Hard-Surface Geometry Helpers (All Curved Meshes >= 24 Segs)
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


def add_beveled_box(bm, uv_layer, size_xyz, xform, mat_idx=0, bevel_w=0.14, segs=2, uv_scale=0.04):
    sx, sy, sz = size_xyz
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    local_pts = [
        (-hx, -hy, -hz),
        (hx, -hy, -hz),
        (hx, hy, -hz),
        (-hx, hy, -hz),
        (-hx, -hy, hz),
        (hx, -hy, hz),
        (hx, hy, hz),
        (-hx, hy, hz),
    ]
    verts = [bm.verts.new(xform @ Vector(p)) for p in local_pts]
    idx_faces = [
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (1, 2, 6, 5),
        (2, 3, 7, 6),
        (3, 0, 4, 7),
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
            offset=bevel_w,
            offset_type="OFFSET",
            segments=segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        bfaces = res.get("faces", [])
        for f in bfaces:
            if f.is_valid:
                f.material_index = mat_idx
                f.smooth = True
        faces = [f for f in set(faces) | set(bfaces) if f.is_valid]
    _apply_local_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale=uv_scale)
    return faces


def add_prism_extrude(bm, uv_layer, mat_idx, poly_2d, z0, z1, xform, bevel_w=0.10, segs=2, uv_scale=0.04):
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
            bm,
            geom=edges,
            offset=bevel_w,
            offset_type="OFFSET",
            segments=segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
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
    bm,
    uv_layer,
    profile_rz,
    segs=36,
    mat_idx=0,
    xform=None,
    cap_bot=True,
    cap_top=True,
    u_rep=2.0,
    v_scale=0.04,
    z_uv_range=None,
):
    """
    Build a revolved surface of revolution (>=24 segs) with clean cylindrical UVs.
    If z_uv_range=(z0, z1) is provided, v maps linearly from local z in [z0, z1] to [0, 1]
    and u maps cleanly from 0 to u_rep around [0, 2pi).
    """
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
        if z_uv_range is not None:
            za, zb = z_uv_range
            v0 = (profile_rz[i][1] - za) / max(1e-5, (zb - za))
            v1 = (profile_rz[i + 1][1] - za) / max(1e-5, (zb - za))
        else:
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
            f.loops[0][uv_layer].uv = (0.5, 0.5)
            f.loops[1][uv_layer].uv = (0.5 + 0.45 * math.cos(a1) * min(1.0, r_cap * 0.04), 0.5 + 0.45 * math.sin(a1) * min(1.0, r_cap * 0.04))
            f.loops[2][uv_layer].uv = (0.5 + 0.45 * math.cos(a0) * min(1.0, r_cap * 0.04), 0.5 + 0.45 * math.sin(a0) * min(1.0, r_cap * 0.04))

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
            if z_uv_range is not None:
                v_top = (profile_rz[-1][1] - z_uv_range[0]) / max(1e-5, z_uv_range[1] - z_uv_range[0])
                f.loops[0][uv_layer].uv = (0.5, v_top)
                f.loops[1][uv_layer].uv = ((s / float(segs)) * u_rep, v_top)
                f.loops[2][uv_layer].uv = (((s + 1) / float(segs)) * u_rep, v_top)
            else:
                f.loops[0][uv_layer].uv = (0.5, 0.5)
                f.loops[1][uv_layer].uv = (0.5 + 0.45 * math.cos(a0) * min(1.0, r_cap * 0.04), 0.5 + 0.45 * math.sin(a0) * min(1.0, r_cap * 0.04))
                f.loops[2][uv_layer].uv = (0.5 + 0.45 * math.cos(a1) * min(1.0, r_cap * 0.04), 0.5 + 0.45 * math.sin(a1) * min(1.0, r_cap * 0.04))


def add_tube_between(bm, uv_layer, p0, p1, r0, r1, segs=24, mat_idx=4, uv_scale=0.05, cap=True):
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-4:
        return
    q = dv.normalized().to_track_quat("Z", "Y")
    xf = Matrix.Translation(v0) @ q.to_matrix().to_4x4()
    add_lathe(
        bm,
        uv_layer,
        [(r0, 0.0), (r1, length)],
        segs=max(24, segs),
        mat_idx=mat_idx,
        xform=xf,
        cap_bot=cap,
        cap_top=cap,
        u_rep=1.0,
        v_scale=uv_scale,
    )


def add_curved_pipe(bm, uv_layer, pts, radius, segs=24, mat_idx=4, uv_scale=0.05, cap_start=True, cap_end=True):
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


def add_lofted_rib(bm, uv_layer, ring_verts_list, mat_idx=4, uv_scale=0.04, cap_ends=True):
    """Connect a list of closed 2D/3D cross-section rings (same vertex count) into a clean solid rib."""
    n_rings = len(ring_verts_list)
    if n_rings < 2:
        return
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
            f.smooth = True
            faces.append(f)
    if cap_ends:
        f0 = bm.faces.new(list(reversed(bm_rings[0])))
        f0.material_index = mat_idx
        f0.smooth = False
        f1 = bm.faces.new(bm_rings[-1])
        f1.material_index = mat_idx
        f1.smooth = False
        faces.extend([f0, f1])
    _apply_local_box_uv(faces, uv_layer, Matrix.Identity(4), uv_scale=uv_scale)
    return faces


# ===========================================================================
# 5. Architectural Tiers of the CIS Hardcell-Class Transport
# ===========================================================================

# Material indices:
MAT_HULL = 0
MAT_BRONZE = 1
MAT_TANK = 2
MAT_DARK = 3
MAT_STEEL = 4
MAT_EMBER = 5


def _rot_z(ang_rad):
    return Matrix.Rotation(ang_rad, 4, "Z")


def build_tripod_legs_and_ventral_hub(bm, uv):
    """
    Tier 1 (Z = 0.0 .. 34.0m):
      - Underside circular reactor deckplate + 6 radial structural spokes + central collar
      - Central ventral telescoping docking/stabilizer shaft + circular footplate (Z = 8.5 .. 22.0m)
      - 3 articulated splayed tripod landing legs at 60, 180, 300 deg:
        upper hip mount, angled femur, bronze armored knee cuff, hydraulic pistons,
        inner A-frame diagonal brace, ankle knuckle, domed oval armored footpad at Z = 0.000m!
    """
    # Central ventral underside deck & stepped hub collar (Z = 19.5 .. 23.5m)
    hub_prof = [
        (10.8, 19.6),
        (11.6, 20.0),
        (11.6, 21.4),
        (24.6, 21.4),
        (25.4, 22.0),
        (25.4, 23.4),
    ]
    add_lathe(bm, uv, hub_prof, segs=36, mat_idx=MAT_DARK, cap_bot=True, cap_top=False, u_rep=3.0, v_scale=0.05)

    # 6 heavy radial structural ribs across underside deckplate (Ref 3 underside!)
    for k in range(6):
        ang = math.radians(k * 60.0)
        xf = _rot_z(ang) @ Matrix.Translation((17.8, 0.0, 21.2))
        add_beveled_box(bm, uv, (13.4, 2.2, 1.8), xf, mat_idx=MAT_STEEL, bevel_w=0.18, uv_scale=0.05)

    # Central ventral telescoping docking/stabilizer shaft + circular footplate (Z = 8.5 .. 20.0m, Ref 3!)
    stab_prof = [
        (5.4, 8.5),
        (5.8, 8.9),
        (5.8, 9.8),
        (5.2, 10.3),
        (2.4, 10.6),
        (2.4, 14.2),
        (3.4, 14.6),
        (3.4, 19.8),
    ]
    add_lathe(bm, uv, stab_prof, segs=28, mat_idx=MAT_STEEL, cap_bot=True, cap_top=True, u_rep=2.0, v_scale=0.06)
    # Recessed center ring on bottom of stabilizer plate
    add_lathe(bm, uv, [(3.6, 8.35), (4.0, 8.55)], segs=24, mat_idx=MAT_DARK, cap_bot=True, cap_top=False)
    # 3 slender vertical hydraulic rods flanking the central docking shaft
    for k in range(3):
        a = math.radians(k * 120.0 + 30.0)
        cx, cy = 4.4 * math.cos(a), 4.4 * math.sin(a)
        add_tube_between(bm, uv, (cx, cy, 10.2), (cx, cy, 19.8), 0.65, 0.65, segs=24, mat_idx=MAT_DARK)

    # 3 Heavy Articulated Splayed Tripod Landing Legs (60, 180, 300 deg)
    for leg_deg in (60.0, 180.0, 300.0):
        ang = math.radians(leg_deg)
        rz = _rot_z(ang)

        # 1. Heavy upper hip housing bolted to bottom drum flange (r = 21..26.5, Z = 21.5..29.0)
        hip_poly = [
            (20.5, 22.0),
            (26.8, 22.0),
            (27.5, 25.5),
            (25.2, 29.5),
            (20.5, 29.5),
        ]
        # Extrude along local Y (tangential) by rotating poly from XZ plane
        xf_hip = rz @ Matrix.Rotation(math.radians(90.0), 4, "X")
        add_prism_extrude(bm, uv, MAT_STEEL, hip_poly, -4.0, 4.0, xf_hip, bevel_w=0.35, uv_scale=0.04)

        # 2. Angled upper femur strut from hip (r=25.0, Z=24.2) down-outward to knee (r=33.0, Z=14.4)
        p_hip = Vector((25.0, 0.0, 24.2))
        p_knee = Vector((33.0, 0.0, 14.4))
        dv = p_knee - p_hip
        mid = (p_hip + p_knee) * 0.5
        pitch = math.atan2(dv.x, -dv.z)
        xf_fem = rz @ Matrix.Translation(mid) @ Matrix.Rotation(pitch, 4, "Y")
        add_beveled_box(bm, uv, (4.8, 6.2, dv.length + 2.2), xf_fem, mat_idx=MAT_STEEL, bevel_w=0.32, segs=1, uv_scale=0.045)
        for sy in (-3.25, 3.25):
            xf_ch = rz @ Matrix.Translation(mid + Vector((0.0, sy, 0.0))) @ Matrix.Rotation(pitch, 4, "Y")
            add_beveled_box(bm, uv, (3.2, 0.85, dv.length * 0.72), xf_ch, mat_idx=MAT_DARK, bevel_w=0.12, segs=1, uv_scale=0.05)

        # 3. Iconic Beveled Bronze/Ochre Armored Knee Cuff Block (Ref 1 signature detail!)
        p_ank = Vector((38.6, 0.0, 6.6))
        dv2 = p_ank - p_knee
        mid2 = (p_knee + p_ank) * 0.5
        pitch2 = math.atan2(dv2.x, -dv2.z)
        knee_c = p_knee.lerp(p_ank, 0.30)
        xf_knee = rz @ Matrix.Translation(knee_c) @ Matrix.Rotation(pitch2, 4, "Y")
        add_beveled_box(bm, uv, (6.5, 7.8, 7.0), xf_knee, mat_idx=MAT_BRONZE, bevel_w=0.42, segs=1, uv_scale=0.05)
        xf_kdrum = rz @ Matrix.Translation(p_knee) @ Matrix.Rotation(math.radians(90.0), 4, "X")
        add_lathe(bm, uv, [(2.5, -4.4), (2.5, 4.4)], segs=24, mat_idx=MAT_DARK, xform=xf_kdrum, cap_bot=True, cap_top=True)

        # 4. Lower tibia armored strut down into ankle
        xf_tib = rz @ Matrix.Translation(mid2) @ Matrix.Rotation(pitch2, 4, "Y")
        add_beveled_box(bm, uv, (4.2, 5.2, dv2.length + 1.4), xf_tib, mat_idx=MAT_DARK, bevel_w=0.26, segs=1, uv_scale=0.05)

        # 5. Hydraulic actuator pistons + twin inner diagonal A-frame stabilizer braces (Ref 3!)
        add_tube_between(
            bm,
            uv,
            rz @ Vector((22.2, 0.0, 22.8)),
            rz @ Vector((30.2, 0.0, 13.0)),
            1.15,
            0.95,
            segs=24,
            mat_idx=MAT_DARK,
        )
        add_tube_between(
            bm,
            uv,
            rz @ Vector((30.2, 0.0, 13.0)),
            rz @ Vector((35.5, 0.0, 6.6)),
            0.78,
            0.78,
            segs=24,
            mat_idx=MAT_STEEL,
        )
        for sy in (-2.2, 2.2):
            add_tube_between(
                bm,
                uv,
                rz @ Vector((12.4, sy * 1.4, 21.0)),
                rz @ Vector((30.8, sy, 14.2)),
                1.05,
                0.92,
                segs=24,
                mat_idx=MAT_DARK,
            )

        # 6. Ankle hinge drum (r = 38.6, Z = 6.6)
        xf_ank = rz @ Matrix.Translation(p_ank) @ Matrix.Rotation(math.radians(90.0), 4, "X")
        add_lathe(bm, uv, [(2.4, -4.0), (2.4, 4.0)], segs=24, mat_idx=MAT_DARK, xform=xf_ank, cap_bot=True, cap_top=True)

        # 7. Domed Oval Armored Footpad -- FLAT SOLID SOLE AT EXACT Z = 0.000m (Ref 1 & Ref 3!)
        foot_c = Vector((40.4, 0.0, 0.0))
        foot_scale = Matrix.Diagonal((8.2, 6.6, 1.0, 1.0))
        xf_foot = rz @ Matrix.Translation(foot_c) @ foot_scale
        foot_prof = [
            (1.00, 0.000),  # Grounded flat sole right at Z = 0.000m!
            (1.02, 0.55),
            (1.00, 1.45),
            (0.95, 2.60),
            (0.84, 4.20),
            (0.67, 5.75),
            (0.45, 6.95),
            (0.21, 7.60),
            (0.02, 7.80),
        ]
        add_lathe(bm, uv, foot_prof, segs=32, mat_idx=MAT_BRONZE, xform=xf_foot, cap_bot=True, cap_top=True, u_rep=2.0, v_scale=0.06)
        rim_prof = [
            (1.03, 0.000),
            (1.05, 0.48),
            (1.03, 1.25),
            (0.98, 1.42),
        ]
        add_lathe(bm, uv, rim_prof, segs=32, mat_idx=MAT_DARK, xform=xf_foot, cap_bot=False, cap_top=False, u_rep=2.0, v_scale=0.06)


def build_industrial_core_drum(bm, uv):
    """
    Tier 2 (Z = 22.0 .. 92.0m):
      - Inner dark machinery core cylinder with subtle recessed diagnostic louver strips
      - 4 heavy horizontal circular structural deck rings (bottom, lower-mid, upper-mid, top crown deck)
      - Top mechanical deck manifold: 24 radial horizontal pipes, gusset brackets, flanged elbows -> waist
      - 3 open industrial pipe-gallery bays (60, 180, 300 deg):
        vertical central ladder-girder pilaster, flanking columns, dense multi-tier vertical pipes & accumulators
      - Heavy structural mounting clamp brackets tying all 6 booster pods cleanly into the drum!
    """
    # 1. Recessed Dark Inner Reactor Cylinder (Z = 23.0 .. 87.5m, r = 18.2m)
    core_prof = [
        (18.2, 23.0),
        (18.2, 44.5),
        (18.6, 45.2),
        (18.6, 47.0),
        (18.2, 47.7),
        (18.2, 65.8),
        (18.6, 66.5),
        (18.6, 68.3),
        (18.2, 69.0),
        (18.2, 87.5),
    ]
    add_lathe(bm, uv, core_prof, segs=36, mat_idx=MAT_DARK, cap_bot=False, cap_top=True, u_rep=4.0, v_scale=0.04)

    # 2. Four Heavy Horizontal Structural Deck Rings (36-48 segs, crisp chamfered steel flanges)
    # Bottom Deck Ring (Z = 22.0 .. 26.2m)
    add_lathe(
        bm,
        uv,
        [(18.0, 22.0), (25.2, 22.0), (26.0, 22.8), (26.0, 25.4), (25.3, 26.2), (18.0, 26.2)],
        segs=48,
        mat_idx=MAT_STEEL,
        cap_bot=False,
        cap_top=False,
        u_rep=4.0,
        v_scale=0.05,
    )
    # Lower-Mid & Upper-Mid Structural Cage Hoops (Z = 44.5..47.5 and 65.8..68.8)
    for z0 in (44.5, 65.8):
        add_lathe(
            bm,
            uv,
            [(18.0, z0), (25.0, z0), (25.7, z0 + 0.55), (25.7, z0 + 2.45), (25.0, z0 + 3.0), (18.0, z0 + 3.0)],
            segs=48,
            mat_idx=MAT_STEEL,
            cap_bot=False,
            cap_top=False,
            u_rep=4.0,
            v_scale=0.05,
        )

    # Top Mechanical Crown Deck Collar (Z = 84.5 .. 91.5m, stepped flat platform with manifold gallery!)
    top_deck_prof = [
        (18.0, 84.4),
        (25.6, 84.4),
        (26.4, 85.2),
        (26.4, 87.4),
        (25.6, 88.2),
        (24.0, 88.4),
        (23.6, 89.2),
        (21.4, 89.4),
        (20.6, 90.4),
        (16.6, 91.2),
        (15.2, 91.8),
    ]
    add_lathe(bm, uv, top_deck_prof, segs=48, mat_idx=MAT_STEEL, cap_bot=False, cap_top=True, u_rep=4.0, v_scale=0.05)

    # Top Deck Radial Pipe Manifolds & Gusset Brackets (24 radial pipes converging into waist, Ref 4 & Ref 5!)
    for k in range(24):
        a = math.radians(k * 15.0)
        ca, sa = math.cos(a), math.sin(a)
        if k % 2 == 0:
            # Heavy horizontal radial pressure manifold pipe
            r_pipe = 0.92 if (k % 4 == 0) else 0.72
            mat_p = MAT_BRONZE if (k % 6 == 0) else MAT_STEEL
            pts = [
                (ca * 24.4, sa * 24.4, 86.6),
                (ca * 23.6, sa * 23.6, 89.4),
                (ca * 16.0, sa * 16.0, 91.2),
            ]
            add_curved_pipe(bm, uv, pts, r_pipe, segs=24, mat_idx=mat_p, uv_scale=0.06, cap_start=False, cap_end=False)
        else:
            # Structural radial deck rib / manifold flange box
            xf_rib = _rot_z(a) @ Matrix.Translation((20.4, 0.0, 89.4)) @ Matrix.Rotation(math.radians(-11.0), 4, "Y")
            add_beveled_box(bm, uv, (7.6, 1.35, 1.65), xf_rib, mat_idx=MAT_DARK, bevel_w=0.14, segs=1, uv_scale=0.05)

    # 3. Three Open Exposed Industrial Pipe-Gallery Bays (60, 180, 300 deg -- Ref 1, Ref 4, Ref 5!)
    for bay_deg in (60.0, 180.0, 300.0):
        ang_c = math.radians(bay_deg)
        rz = _rot_z(ang_c)

        # Central vertical industrial ladder-girder pilaster (exact Ref 1 center bay cage!)
        for ty in (-2.0, 2.0):
            xf_rail = rz @ Matrix.Translation((25.0, ty, 55.5))
            add_beveled_box(bm, uv, (1.6, 1.2, 60.5), xf_rail, mat_idx=MAT_STEEL, bevel_w=0.14, segs=1, uv_scale=0.045)
        for z_rung in (31.0, 37.5, 52.5, 59.5, 74.0, 80.0):
            xf_rg = rz @ Matrix.Translation((25.0, 0.0, z_rung))
            add_beveled_box(bm, uv, (1.3, 4.4, 1.05), xf_rg, mat_idx=MAT_STEEL, bevel_w=0.10, segs=1, uv_scale=0.05)

        # Flanking heavy vertical cage columns at +-21 deg
        for d_col in (-21.0, 21.0):
            xf_col = _rot_z(math.radians(bay_deg + d_col)) @ Matrix.Translation((24.8, 0.0, 55.5))
            add_beveled_box(bm, uv, (2.2, 1.8, 60.5), xf_col, mat_idx=MAT_STEEL, bevel_w=0.18, segs=1, uv_scale=0.045)

        # Subtle recessed industrial diagnostic louver vents deep inside inner core wall (ZERO neon blobs!)
        for z_vent in (35.2, 56.2):
            for d_v in (-11.0, 11.0):
                xf_v = _rot_z(math.radians(bay_deg + d_v)) @ Matrix.Translation((18.55, 0.0, z_vent))
                add_beveled_box(bm, uv, (0.6, 4.4, 3.6), xf_v, mat_idx=MAT_DARK, bevel_w=0.08, segs=1)
                xf_e = _rot_z(math.radians(bay_deg + d_v)) @ Matrix.Translation((18.78, 0.0, z_vent))
                add_beveled_box(bm, uv, (0.28, 3.4, 2.5), xf_e, mat_idx=MAT_EMBER, bevel_w=0.0, uv_scale=0.18)

        # Lower Bay (Z = 25.5 .. 45.0m): 6 staggered cylindrical pressure accumulators (Ref 4!)
        acc_specs = [
            (-16.0, 21.8, 1.95, 25.5, 44.8, MAT_STEEL),
            (-10.5, 22.3, 1.55, 25.5, 44.8, MAT_BRONZE),
            (-5.0, 21.2, 1.85, 25.5, 44.8, MAT_DARK),
            (5.0, 21.2, 1.85, 25.5, 44.8, MAT_STEEL),
            (10.5, 22.3, 1.65, 25.5, 44.8, MAT_BRONZE),
            (16.0, 21.8, 1.95, 25.5, 44.8, MAT_DARK),
        ]
        for da, rad, rp, zb, zt, mp in acc_specs:
            aa = math.radians(bay_deg + da)
            cx, cy = rad * math.cos(aa), rad * math.sin(aa)
            add_tube_between(bm, uv, (cx, cy, zb), (cx, cy, zt), rp, rp, segs=24, mat_idx=mp, uv_scale=0.06, cap=False)

        # Middle & Upper Bays (Z = 47.0 .. 85.2m): 8 crisp flanged vertical conduit pipes per bay!
        pipe_angles = [-16.8, -12.0, -7.4, -3.2, 3.2, 7.4, 12.0, 16.8]
        for pi, da in enumerate(pipe_angles):
            aa = math.radians(bay_deg + da)
            rad = 22.6 if (pi % 2 == 0) else 20.6
            rp = 1.15 if (pi % 3 == 0) else 0.82
            mp = MAT_BRONZE if (pi % 4 == 1) else (MAT_DARK if (pi % 3 == 2) else MAT_STEEL)
            cx, cy = rad * math.cos(aa), rad * math.sin(aa)
            # Continuous 24-seg lathe with crisp central collar flange (zero redundant caps!)
            z_fl = 56.5 if (pi % 2 == 0) else 76.0
            p_prof = [
                (rp, 47.0),
                (rp, z_fl - 0.7),
                (rp + 0.28, z_fl - 0.5),
                (rp + 0.28, z_fl + 0.5),
                (rp, z_fl + 0.7),
                (rp, 85.2),
            ]
            add_lathe(
                bm,
                uv,
                p_prof,
                segs=24,
                mat_idx=mp,
                xform=Matrix.Translation((cx, cy, 0.0)),
                cap_bot=False,
                cap_top=False,
                u_rep=1.0,
                v_scale=0.06,
            )

        # Horizontal secondary tie-manifold bars across the pipe galleries
        for zm in (35.0, 56.5, 76.2):
            pts_arc = []
            for k in range(5):
                aa = math.radians(bay_deg - 20.0 + k * 10.0)
                pts_arc.append((23.9 * math.cos(aa), 23.9 * math.sin(aa), zm))
            add_curved_pipe(bm, uv, pts_arc, 0.72, segs=24, mat_idx=MAT_DARK, uv_scale=0.06, cap_start=False, cap_end=False)

    # 4. Heavy Structural Mounting Clamp Trusses anchoring the 3 Twin-Booster Clusters (0, 120, 240 deg)
    for cl_deg in (0.0, 120.0, 240.0):
        for side_s in (-1.0, 1.0):
            t_deg = cl_deg + side_s * TANK_PAIR_HALF_DEG
            rz_t = _rot_z(math.radians(t_deg))
            for z_br in (35.5, 56.0, 76.5):
                xf_br = rz_t @ Matrix.Translation((24.8, 0.0, z_br))
                add_beveled_box(bm, uv, (9.8, 5.2, 3.6), xf_br, mat_idx=MAT_DARK, bevel_w=0.20, segs=1, uv_scale=0.05)
        rz_c = _rot_z(math.radians(cl_deg))
        for z_tie in (33.5, 54.5, 76.0):
            xf_tie = rz_c @ Matrix.Translation((31.2, 0.0, z_tie))
            add_beveled_box(bm, uv, (6.4, 9.2, 2.8), xf_tie, mat_idx=MAT_STEEL, bevel_w=0.18, segs=1, uv_scale=0.05)


def build_six_booster_tanks(bm, uv):
    """
    Tier 3 (Z = 20.5 .. 89.0m):
      3 PAIRS = 6 Tall Vertical Cylindrical Booster / Fuel Tank Pods at (0, 120, 240 deg +- 16.5 deg):
        - Bottom sculpted engine bell nozzle + recessed dark chamber + subtle dormant ember core
        - 36-segment main steel cylinder with dual mustard-olive-yellow tactical bands & clamp hoops
        - 6 vertical beveled structural strapping ribs per cylinder (Ref 1 & Ref 4!)
        - Iconic ribbed/slotted hemispherical dome cap with dark recessed interior, 12 curved radial
          structural ribs, concentric mid tie ring, and central circular top cap boss!
    """
    for cl_deg in (0.0, 120.0, 240.0):
        for side_s in (-1.0, 1.0):
            t_ang = math.radians(cl_deg + side_s * TANK_PAIR_HALF_DEG)
            tx = TANK_ORBIT_R * math.cos(t_ang)
            ty = TANK_ORBIT_R * math.sin(t_ang)
            xf_tank = Matrix.Translation((tx, ty, 0.0)) @ _rot_z(t_ang)

            # 1. Main Cylindrical Booster Body (Z = 27.2 .. 83.8m, 36 segs, bespoke Z-mapped tank UVs!)
            body_prof = [
                (6.3, 27.2),
                (8.6, 29.3),
                (8.90, 29.8),
                (8.66, 30.3),   # Lower mustard band
                (8.66, 36.4),
                (8.92, 36.7),   # Lower clamp hoop
                (8.92, 37.3),
                (8.60, 37.5),   # Tall main steel barrel
                (8.60, 72.1),
                (8.94, 72.4),   # Upper clamp hoop
                (8.94, 73.0),
                (8.68, 73.2),   # Upper mustard band
                (8.68, 79.6),
                (8.96, 79.9),   # Top collar hoop
                (8.96, 80.6),
                (8.56, 80.9),   # Short upper sleeve
                (8.56, 82.8),
                (8.90, 83.4),   # Beveled dome rim lip
            ]
            add_lathe(
                bm,
                uv,
                body_prof,
                segs=36,
                mat_idx=MAT_TANK,
                xform=xf_tank,
                cap_bot=False,
                cap_top=False,
                u_rep=1.0,
                z_uv_range=(26.0, 89.5),
            )

            # 2. Bottom Sculpted Engine Bell Nozzle (Z = 23.0 .. 27.4m, Ref 3 underside!)
            noz_prof = [
                (5.2, 26.0),
                (6.5, 23.0),   # Outer nozzle lip cleanly elevated above ground!
                (6.8, 23.2),
                (6.6, 25.0),
                (7.6, 27.5),
            ]
            add_lathe(
                bm,
                uv,
                noz_prof,
                segs=24,
                mat_idx=MAT_DARK,
                xform=xf_tank,
                cap_bot=False,
                cap_top=False,
                u_rep=2.0,
                v_scale=0.06,
            )
            add_lathe(
                bm,
                uv,
                [(4.8, 25.7), (5.2, 26.0)],
                segs=24,
                mat_idx=MAT_EMBER,
                xform=xf_tank,
                cap_bot=True,
                cap_top=False,
                u_rep=1.0,
                v_scale=0.12,
            )

            # 3. 6 Vertical Raised Structural Strapping Ribs along main barrel (Z = 37.2 .. 72.5m, Ref 1 & Ref 4!)
            for rk in range(6):
                ra = math.radians(rk * 60.0 + 30.0)
                xf_sr = xf_tank @ _rot_z(ra) @ Matrix.Translation((8.68, 0.0, 54.85))
                add_beveled_box(bm, uv, (0.68, 0.90, 35.2), xf_sr, mat_idx=MAT_STEEL, bevel_w=0.10, segs=1, uv_scale=0.05)

            # 4. Iconic Ribbed / Slotted Hemispherical Dome Cap (Z = 83.4 .. 89.5m, Ref 1 & Ref 4!)
            inner_dome_prof = []
            for di in range(5):
                phi = (di / 4.0) * (math.pi * 0.46)
                rr = 8.20 * math.cos(phi)
                zz = 83.4 + 5.25 * math.sin(phi)
                inner_dome_prof.append((rr, zz))
            add_lathe(
                bm,
                uv,
                inner_dome_prof,
                segs=24,
                mat_idx=MAT_DARK,
                xform=xf_tank,
                cap_bot=False,
                cap_top=True,
                u_rep=2.0,
                v_scale=0.06,
            )

            # Outer beveled dome rim ring & mid-dome concentric tie ring (creating 2 tiers of recessed vents!)
            add_lathe(
                bm,
                uv,
                [(8.12, 83.3), (8.94, 83.4), (8.94, 84.3), (8.08, 84.4)],
                segs=24,
                mat_idx=MAT_STEEL,
                xform=xf_tank,
                cap_bot=False,
                cap_top=False,
                u_rep=2.0,
                v_scale=0.06,
            )
            add_lathe(
                bm,
                uv,
                [(5.20, 86.5), (6.05, 86.5), (5.85, 87.35), (5.00, 87.35)],
                segs=24,
                mat_idx=MAT_STEEL,
                xform=xf_tank,
                cap_bot=False,
                cap_top=False,
                u_rep=2.0,
                v_scale=0.06,
            )

            # Central circular top cap boss (Z = 88.0 .. 89.5m)
            cap_prof = [
                (3.05, 87.9),
                (3.05, 88.65),
                (2.45, 89.30),
                (0.05, 89.50),
            ]
            add_lathe(
                bm,
                uv,
                cap_prof,
                segs=24,
                mat_idx=MAT_STEEL,
                xform=xf_tank,
                cap_bot=False,
                cap_top=True,
                u_rep=1.0,
                v_scale=0.08,
            )

            # 12 Curved 3D Radial Structural Ribs arcing over the dark dome cavity -> 24 crisp vent slots!
            for rib_i in range(12):
                ra = math.radians(rib_i * 30.0)
                xf_r = xf_tank @ _rot_z(ra)
                rings_rib = []
                for step in range(4):
                    phi = (step / 3.0) * (math.pi * 0.42)
                    r_in = 8.00 * math.cos(phi)
                    z_in = 83.35 + 5.15 * math.sin(phi)
                    r_out = 8.85 * math.cos(phi)
                    z_out = 83.75 + 5.62 * math.sin(phi)
                    hw = 0.48 * (1.0 - 0.34 * (step / 3.0))
                    ring_pts = [
                        xf_r @ Vector((r_in, -hw, z_in)),
                        xf_r @ Vector((r_out, -hw * 0.78, z_out)),
                        xf_r @ Vector((r_out, hw * 0.78, z_out)),
                        xf_r @ Vector((r_in, hw, z_in)),
                    ]
                    rings_rib.append(ring_pts)
                add_lofted_rib(bm, uv, rings_rib, mat_idx=MAT_STEEL, uv_scale=0.06, cap_ends=True)


def build_waist_bowl_and_bronze_saucer(bm, uv):
    """
    Tier 4 & Tier 5 (Z = 91.0 .. 121.2m):
      - Narrow armored waist gimbal collar (r = 15.0m, Z = 91.0 .. 95.8m)
      - Wide segmented dark-gunmetal hemispherical under-bowl (r = 15.0 -> 39.2m, Z = 95.0 .. 113.2m)
        with 12 curved raised radial seam ribs (Ref 1, Ref 3, Ref 4!)
      - Signature wide flared bronze/copper/ochre equatorial saucer collar ring (outer r = 46.2m,
        Z = 112.6 .. 121.2m) with 12 radial bolted armor trim straps & underside stiffeners!
    """
    # 1. Narrow Armored Waist Collar (Z = 91.0 .. 95.8m)
    waist_prof = [
        (16.2, 91.0),
        (15.0, 91.6),
        (15.0, 93.0),
        (15.8, 93.4),
        (15.8, 94.2),
        (15.0, 94.6),
        (15.2, 95.8),
    ]
    add_lathe(bm, uv, waist_prof, segs=48, mat_idx=MAT_DARK, cap_bot=False, cap_top=False, u_rep=3.0, v_scale=0.06)

    # 2. Wide Segmented Hemispherical Under-Bowl (Z = 95.0 .. 113.2m, 48 segs!)
    bowl_prof = []
    n_steps = 12
    for i in range(n_steps + 1):
        z = 95.0 + (113.2 - 95.0) * (i / float(n_steps))
        bowl_prof.append((under_bowl_radius(z), z))
    bowl_prof.append((38.0, 113.4))
    add_lathe(bm, uv, bowl_prof, segs=48, mat_idx=MAT_DARK, cap_bot=False, cap_top=False, u_rep=4.0, v_scale=0.04)

    # 12 Raised Radial Seam Ribs curving cleanly along the hemispherical under-bowl (Ref 1, Ref 3, Ref 4!)
    for k in range(12):
        ang = math.radians(k * 30.0)
        rz = _rot_z(ang)
        rings = []
        for i in range(9):
            z = 95.4 + (112.9 - 95.4) * (i / 8.0)
            rb = under_bowl_radius(z)
            # Local normal outward/downward approx
            r_in = rb - 0.35
            r_out = rb + 0.72
            hw = 0.58 + 0.25 * (i / 8.0)
            ring = [
                rz @ Vector((r_in, -hw, z)),
                rz @ Vector((r_out, -hw * 0.72, z - 0.20)),
                rz @ Vector((r_out, hw * 0.72, z - 0.20)),
                rz @ Vector((r_in, hw, z)),
            ]
            rings.append(ring)
        add_lofted_rib(bm, uv, rings, mat_idx=MAT_STEEL, uv_scale=0.05, cap_ends=True)

    # 3. Iconic Wide Flared Bronze/Copper/Ochre Equatorial Saucer Collar Ring (Z = 112.6 .. 121.2m, r_max = 46.2m!)
    # Dark recessed shadow skirt right under the saucer overhang
    add_lathe(
        bm,
        uv,
        [(37.4, 112.6), (43.2, 113.2), (43.2, 114.0), (37.4, 113.8)],
        segs=48,
        mat_idx=MAT_DARK,
        cap_bot=False,
        cap_top=False,
        u_rep=4.0,
        v_scale=0.05,
    )
    # Main chamfered bronze saucer flange (48 segs)
    bronze_prof = [
        (38.0, 113.5),
        (45.2, 114.0),   # Broad flat underside overhang
        (46.2, 114.8),   # Crisp lower outer bevel
        (46.2, 116.4),   # Outer metallic rim wall
        (45.3, 117.6),   # Upper outer chamfer
        (37.6, 120.0),   # Broad gentle upward-sloped armored bronze deck
        (36.8, 121.0),   # Inner raised lip collar
        (33.2, 121.2),   # Seating smoothly under upper bullet hull base
    ]
    add_lathe(
        bm,
        uv,
        bronze_prof,
        segs=48,
        mat_idx=MAT_BRONZE,
        cap_bot=False,
        cap_top=True,
        u_rep=6.0,
        v_scale=0.05,
    )

    # 12 Raised Radial Segmented Trim Clamps / Armor Straps across the Bronze Saucer Ring (Ref 1 & Ref 4!)
    for k in range(12):
        ang = math.radians(k * 30.0)
        rz = _rot_z(ang)
        strap_poly = [
            (37.2, 120.15),
            (45.45, 117.75),
            (46.45, 116.45),
            (46.45, 114.75),
            (45.35, 113.95),
            (44.2, 114.1),
            (45.7, 115.0),
            (45.7, 116.2),
            (44.8, 117.1),
            (37.0, 119.5),
        ]
        xf_st = rz @ Matrix.Rotation(math.radians(90.0), 4, "X")
        add_prism_extrude(bm, uv, MAT_BRONZE, strap_poly, -1.18, 1.18, xf_st, bevel_w=0.12, segs=1, uv_scale=0.05)

        xf_us = rz @ Matrix.Translation((41.4, 0.0, 113.45))
        add_beveled_box(bm, uv, (7.4, 1.30, 1.00), xf_us, mat_idx=MAT_DARK, bevel_w=0.10, segs=1, uv_scale=0.05)


def build_upper_bullet_hull_and_superstructure(bm, uv):
    """
    Tier 6 (Z = 119.5 .. 220.0m):
      - Rounded bullet/acorn/ogive main armored hull (48 segs, dedicated 2K cylindrical UV map
        with aztec micro-panels & iconic stepped/pixelated mustard-olive-yellow tactical stripe!)
      - Lower circumferential recessed corrugated louver band (Z = 123.0 .. 129.0m) with 3D vertical slats
      - 3 sculpted teardrop lateral sensor/pod blisters + vertical cruciform greeble turrets (60, 180, 300 deg)
      - 3 broad twin-seam vertical dorsal channels rising from blisters to crown dome (60, 180, 300 deg)
      - 3 slender raised vertical structural spines -> sculpted teardrop shoulder pylons ->
        3 tall finned stabilizer/comms antennae masts reaching exact Z = 220.000m (0, 120, 240 deg)!
      - Crown hemispherical armored dome cap (Z = 197.4 .. 206.5m) with 12 subtle radial panel ribs!
    """
    # 1. Main Upper Bullet Ogive Hull + Crown Dome (48 segs, exact cylindrical UV mapping!)
    # Includes subtle recessed horizontal shoulder armor step grooves (Z = 185.6, 189.2, 192.6m -- Ref 1!)
    hull_zs = [
        119.5, 120.8, 122.4, 122.9,  # Base collar below louvers
        123.1, 129.0,                # Recessed louver groove band
        129.3, 130.5, 136.0, 142.0, 148.0, 154.0, 160.0, 166.0, 172.0, 178.0, 183.5,
        185.2, 185.4, 185.9, 186.1,  # Recessed shoulder groove 1
        188.8, 189.0, 189.5, 189.7,  # Recessed shoulder groove 2
        192.2, 192.4, 192.9, 193.1,  # Recessed shoulder groove 3
        195.2, 196.5,
        197.0, 197.4,                # Crown collar shadow step
        198.5, 200.0, 201.8, 203.6, 205.2, 206.3, 206.95, 207.2,
    ]
    hull_prof = []
    for z in hull_zs:
        r = upper_hull_radius(z)
        if 123.05 <= z <= 129.05:
            r -= 0.88  # Crisp recessed louver groove!
        elif (185.35 <= z <= 185.95) or (188.95 <= z <= 189.55) or (192.35 <= z <= 192.95):
            r -= 0.34  # Sleek recessed horizontal shoulder armor steps (Ref 1!)
        hull_prof.append((max(0.05, r), z))

    add_lathe(
        bm,
        uv,
        hull_prof,
        segs=48,
        mat_idx=MAT_HULL,
        cap_bot=False,
        cap_top=True,
        u_rep=1.0,
        z_uv_range=(HULL_Z_MIN, HULL_Z_MAX),
    )

    # Crisp horizontal armor bevel trim bands framing the corrugated louver grille (Z = 122.7 and 129.35m)
    for z_trim in (122.7, 129.35):
        rt = upper_hull_radius(z_trim)
        add_lathe(
            bm,
            uv,
            [(rt - 0.5, z_trim - 0.35), (rt + 0.36, z_trim - 0.24), (rt + 0.36, z_trim + 0.24), (rt - 0.5, z_trim + 0.35)],
            segs=48,
            mat_idx=MAT_STEEL,
            cap_bot=False,
            cap_top=False,
            u_rep=4.0,
            v_scale=0.06,
        )

    # 2. 3D Vertical Corrugated Louver Slats around lower upper-hull band (Z = 123.0 .. 129.0m, Ref 1 & Ref 4!)
    n_louvers = 72
    for i in range(n_louvers):
        deg = (360.0 * i) / float(n_louvers)
        skip = False
        for b_deg in (60.0, 180.0, 300.0):
            diff = abs(((deg - b_deg + 180.0) % 360.0) - 180.0)
            if diff < 12.0:
                skip = True
                break
        for s_deg in (0.0, 120.0, 240.0):
            diff = abs(((deg - s_deg + 180.0) % 360.0) - 180.0)
            if diff < 3.6:
                skip = True
                break
        if skip:
            continue
        ang = math.radians(deg)
        r_slat = upper_hull_radius(126.0) - 0.32
        xf_sl = _rot_z(ang) @ Matrix.Translation((r_slat, 0.0, 126.0))
        add_beveled_box(bm, uv, (1.10, 0.98, 5.75), xf_sl, mat_idx=MAT_STEEL, bevel_w=0.08, segs=1, uv_scale=0.06)

    # 3. Crown Dome Base Collar Ring (sleek recessed bevel seam, Ref 1 & Ref 4!)
    add_lathe(
        bm,
        uv,
        [(13.4, 196.45), (15.05, 196.65), (15.05, 197.25), (13.45, 197.55)],
        segs=48,
        mat_idx=MAT_DARK,
        cap_bot=False,
        cap_top=False,
        u_rep=3.0,
        v_scale=0.06,
    )

    # 4. Three Sculpted Teardrop Lateral Sensor/Pod Blisters + Vertical Cruciform Greeble Turrets
    #    + Broad Twin-Seam Vertical Dorsal Channels (60, 180, 300 deg -- Ref 1, Ref 3, Ref 4, Ref 5!)
    for bl_deg in (60.0, 180.0, 300.0):
        ang = math.radians(bl_deg)
        rz = _rot_z(ang)

        # 4a. Sculpted Half-Teardrop Armored Blister Dome (Z = 120.6 .. 145.0m)
        n_v = 10
        n_u = 9
        bl_grid = []
        for iv in range(n_v + 1):
            tv = iv / float(n_v)
            z = 120.6 + (145.0 - 120.6) * tv
            rh = upper_hull_radius(z)
            env = math.sin(math.pi * (tv ** 0.70))
            max_out = 5.7 * (env ** 0.84)
            half_ang = math.radians(11.6 * (env ** 0.76))
            row = []
            for iu in range(n_u):
                tu = (iu / float(n_u - 1)) * 2.0 - 1.0
                a_loc = tu * half_ang
                arch = math.sqrt(max(0.0, 1.0 - tu * tu))
                r_pt = rh - 0.55 + max_out * arch
                co = rz @ Vector((r_pt * math.cos(a_loc), r_pt * math.sin(a_loc), z))
                row.append(bm.verts.new(co))
            bl_grid.append(row)

        for iv in range(n_v):
            r0 = bl_grid[iv]
            r1 = bl_grid[iv + 1]
            for iu in range(n_u - 1):
                f = bm.faces.new((r0[iu], r0[iu + 1], r1[iu + 1], r1[iu]))
                f.material_index = MAT_STEEL
                f.smooth = True
                for lp in f.loops:
                    p = rz.inverted() @ lp.vert.co
                    lp[uv].uv = (p.y * 0.05 + 0.5, (p.z - 120.0) * 0.04)

        # Sleek beveled dark bezel trim hugging the teardrop perimeter (replaces chunky pipe noodle!)
        for side_s in (-1.0, 1.0):
            rim_rings = []
            for iv in range(n_v + 1):
                tv = iv / float(n_v)
                z = 120.6 + (145.0 - 120.6) * tv
                rh = upper_hull_radius(z)
                env = math.sin(math.pi * (tv ** 0.70))
                a_loc = side_s * math.radians(11.7 * (env ** 0.76))
                ca, sa = math.cos(a_loc), math.sin(a_loc)
                r0_b, r1_b = rh - 0.25, rh + 0.42
                da = math.radians(0.55)
                rim_rings.append(
                    [
                        rz @ Vector((r0_b * math.cos(a_loc - da), r0_b * math.sin(a_loc - da), z)),
                        rz @ Vector((r1_b * math.cos(a_loc - da * 0.6), r1_b * math.sin(a_loc - da * 0.6), z)),
                        rz @ Vector((r1_b * math.cos(a_loc + da * 0.6), r1_b * math.sin(a_loc + da * 0.6), z)),
                        rz @ Vector((r0_b * math.cos(a_loc + da), r0_b * math.sin(a_loc + da), z)),
                    ]
                )
            add_lofted_rib(bm, uv, rim_rings, mat_idx=MAT_DARK, uv_scale=0.06, cap_ends=True)

        # 4b. Iconic Vertical Cruciform Sensor / Greeble Turret mounted on front of teardrop blister (Ref 1 & Ref 4!)
        r_tur = upper_hull_radius(127.0) + 5.1
        add_tube_between(
            bm,
            uv,
            rz @ Vector((r_tur + 0.35, 0.0, 120.2)),
            rz @ Vector((r_tur + 0.35, 0.0, 125.6)),
            1.65,
            1.52,
            segs=24,
            mat_idx=MAT_STEEL,
        )
        add_beveled_box(
            bm,
            uv,
            (3.4, 2.35, 11.2),
            rz @ Matrix.Translation((r_tur + 0.15, 0.0, 129.8)),
            mat_idx=MAT_STEEL,
            bevel_w=0.20,
            segs=1,
            uv_scale=0.06,
        )
        add_beveled_box(
            bm,
            uv,
            (2.2, 6.8, 2.6),
            rz @ Matrix.Translation((r_tur + 0.65, 0.0, 131.6)),
            mat_idx=MAT_STEEL,
            bevel_w=0.18,
            segs=1,
            uv_scale=0.06,
        )
        add_beveled_box(
            bm,
            uv,
            (1.1, 1.1, 6.0),
            rz @ Matrix.Translation((r_tur + 1.50, 0.0, 129.0)),
            mat_idx=MAT_DARK,
            bevel_w=0.08,
            segs=1,
            uv_scale=0.06,
        )

        # 4c. Broad Twin-Seam Vertical Dorsal Channel rising from blister apex (Z = 143.0 .. 197.0m, Ref 1 & Ref 5!)
        for rail_s in (-1.0, 1.0):
            rail_rings = []
            for si in range(11):
                t = si / 10.0
                z = 143.0 + (197.0 - 143.0) * t
                rh = upper_hull_radius(z)
                y_off = rail_s * (1.75 - 0.85 * t)
                hw = 0.72 - 0.25 * t
                rail_rings.append(
                    [
                        rz @ Vector((rh - 0.45, y_off - hw, z)),
                        rz @ Vector((rh + 0.62, y_off - hw * 0.72, z)),
                        rz @ Vector((rh + 0.62, y_off + hw * 0.72, z)),
                        rz @ Vector((rh - 0.45, y_off + hw, z)),
                    ]
                )
            add_lofted_rib(bm, uv, rail_rings, mat_idx=MAT_STEEL, uv_scale=0.05, cap_ends=True)

        ch_rings = []
        for si in range(11):
            t = si / 10.0
            z = 143.0 + (197.0 - 143.0) * t
            rh = upper_hull_radius(z)
            hw = 1.15 - 0.55 * t
            ch_rings.append(
                [
                    rz @ Vector((rh - 0.40, -hw, z)),
                    rz @ Vector((rh + 0.22, -hw, z)),
                    rz @ Vector((rh + 0.22, hw, z)),
                    rz @ Vector((rh - 0.40, hw, z)),
                ]
            )
        add_lofted_rib(bm, uv, ch_rings, mat_idx=MAT_DARK, uv_scale=0.05, cap_ends=True)

    # 5. Three Slender Raised Vertical Spines + Sculpted Teardrop Shoulder Pylons
    #    + Tall Finned Stabilizer / Comms Antennae Masts reaching EXACT Z = 220.000m (0, 120, 240 deg!)
    for sp_deg in (0.0, 120.0, 240.0):
        ang = math.radians(sp_deg)
        rz = _rot_z(ang)

        # 5a. Slender Beveled Vertical Spine Rib hugging ogive from bronze collar to shoulder pylon (Z = 120.4 .. 182.0m)
        sp_rings = []
        for si in range(16):
            t = si / 15.0
            z = 120.4 + (182.0 - 120.4) * t
            rh = upper_hull_radius(z)
            hw_base = 1.25 - 0.28 * t
            hw_top = 0.78 - 0.18 * t
            protr = 1.55 + 0.35 * (t ** 1.5)
            sp_rings.append(
                [
                    rz @ Vector((rh - 0.60, -hw_base, z)),
                    rz @ Vector((rh + protr, -hw_top, z)),
                    rz @ Vector((rh + protr, hw_top, z)),
                    rz @ Vector((rh - 0.60, hw_base, z)),
                ]
            )
        add_lofted_rib(bm, uv, sp_rings, mat_idx=MAT_STEEL, uv_scale=0.05, cap_ends=True)

        # Transverse structural clamp tabs along slender spine (Ref 4 detail)
        for z_cl in (132.0, 148.0, 164.0):
            rc = upper_hull_radius(z_cl)
            add_beveled_box(
                bm,
                uv,
                (1.6, 2.75, 1.5),
                rz @ Matrix.Translation((rc + 0.9, 0.0, z_cl)),
                mat_idx=MAT_DARK,
                bevel_w=0.14,
                segs=1,
                uv_scale=0.06,
            )

        # 5b. Sculpted Teardrop Shoulder Pylon Nacelle (Z = 175.0 .. 198.8m, Ref 1, Ref 4, Ref 5!)
        # Stands proudly vertical on the curving shoulder, fairing smoothly into hull below Z=184m
        pylon_r = 16.4
        pylon_prof = [
            (0.4, 175.0),
            (1.6, 179.0),
            (2.35, 184.5),
            (2.55, 191.0),
            (2.65, 196.4),
            (3.10, 196.8),  # Double-beveled top collar flange (Ref 4!)
            (3.10, 197.6),
            (2.70, 197.8),
            (3.05, 198.1),
            (3.05, 198.7),
            (2.40, 198.9),
        ]
        xf_pyl = rz @ Matrix.Translation((pylon_r, 0.0, 0.0))
        add_lathe(bm, uv, pylon_prof, segs=24, mat_idx=MAT_STEEL, xform=xf_pyl, cap_bot=True, cap_top=True, u_rep=2.0, v_scale=0.06)
        # Inner fairing web connecting pylon cleanly into the upper bullet shoulder
        add_beveled_box(
            bm,
            uv,
            (5.4, 2.6, 15.0),
            rz @ Matrix.Translation((14.2, 0.0, 190.2)),
            mat_idx=MAT_DARK,
            bevel_w=0.20,
            segs=1,
            uv_scale=0.05,
        )

        # 5c. Tall Finned Stabilizer / Comms Antenna Mast (Z = 198.6 .. 220.000m -- EXACT HEIGHT 220.0m!)
        # Base socket collar
        add_lathe(
            bm,
            uv,
            [(1.95, 198.6), (1.95, 200.2), (1.45, 200.6)],
            segs=24,
            mat_idx=MAT_DARK,
            xform=xf_pyl,
            cap_bot=False,
            cap_top=True,
        )
        # Main vertical tapered notched blade fin (Ref 1 & Ref 4 silhouette!)
        # Polygon in local (X=radial from pylon_r, Z=height), extruded tangentially
        fin_poly = [
            (-1.45, 198.8),
            (2.15, 198.8),
            (2.15, 202.2),
            (1.55, 204.2),
            (1.45, 209.5),
            (0.95, 211.0),
            (0.55, 220.000),  # Exact top tip at Z = 220.000m!
            (-0.45, 220.000),
            (-0.85, 213.5),
            (-1.25, 206.0),
            (-1.45, 201.0),
        ]
        xf_fin = xf_pyl @ Matrix.Rotation(math.radians(90.0), 4, "X")
        add_prism_extrude(bm, uv, MAT_STEEL, fin_poly, -0.48, 0.48, xf_fin, bevel_w=0.09, segs=1, uv_scale=0.06)

        # Parallel secondary slender comms rod on inner side + 3 horizontal sensor teeth (Ref 4!)
        add_tube_between(
            bm,
            uv,
            rz @ Vector((pylon_r - 1.55, 0.0, 198.8)),
            rz @ Vector((pylon_r - 1.25, 0.0, 215.5)),
            0.40,
            0.28,
            segs=24,
            mat_idx=MAT_DARK,
        )
        for z_tooth in (202.2, 205.8, 209.4):
            add_beveled_box(
                bm,
                uv,
                (1.6, 0.65, 0.65),
                rz @ Matrix.Translation((pylon_r - 1.15, 0.0, z_tooth)),
                mat_idx=MAT_DARK,
                bevel_w=0.06,
                segs=1,
                uv_scale=0.08,
            )


# ===========================================================================
# 6. Mesh Finalization, Export & GLB Inspection
# ===========================================================================

def finalize_mesh_obj(name, bm, mats, split_angle_deg=36.0):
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
        export_jpeg_quality=86,
    )

    with open(out_glb, "rb") as f:
        magic, ver, length = struct.unpack("<4sII", f.read(12))
        jlen, jtype = struct.unpack("<II", f.read(8))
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

    size_kb = os.path.getsize(out_glb) / 1024.0
    stats = {
        "path": out_glb,
        "meshes": len(meshes),
        "primitives": sum(len(m.get("primitives", [])) for m in meshes),
        "tris": total_tris,
        "images": len(images),
        "size_kb": round(size_kb, 1),
        "bbox_min": [round(v, 3) for v in gmin],
        "bbox_max": [round(v, 3) for v in gmax],
        "bbox_size": [round(gmax[k] - gmin[k], 3) for k in range(3)],
    }
    print(
        f"EXPORTED {os.path.basename(out_glb)}: tris={stats['tris']}, "
        f"meshes={stats['meshes']}, imgs={stats['images']}, size={stats['size_kb']:.1f} KB, "
        f"glTF_min={stats['bbox_min']}, glTF_max={stats['bbox_max']}, size={stats['bbox_size']}"
    )
    return stats


def build_hardcell(repo_root, tmp_dir):
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_hardcell")
    tp = generate_hardcell_textures(tex_dir)

    mats = [
        make_pbr_mat("Mat_Hardcell_UpperHull", tp["hull_alb"], tp["hull_nrm"], tp["hull_orm"], nrm_strength=1.18),
        make_pbr_mat("Mat_Hardcell_BronzeRing", tp["bronze_alb"], tp["bronze_nrm"], tp["bronze_orm"], nrm_strength=1.15),
        make_pbr_mat("Mat_Hardcell_BoosterTank", tp["tank_alb"], tp["tank_nrm"], tp["tank_orm"], nrm_strength=1.18),
        make_pbr_mat("Mat_Hardcell_DarkGunmetal", tp["dark_alb"], tp["dark_nrm"], tp["dark_orm"], nrm_strength=1.15),
        make_pbr_mat("Mat_Hardcell_SteelMachinery", tp["steel_alb"], tp["steel_nrm"], tp["steel_orm"], nrm_strength=1.12),
        make_pbr_mat(
            "Mat_Hardcell_VentEmber",
            tp["ember_alb"],
            emi_path=tp["ember_emi"],
            metallic=0.30,
            roughness=0.55,
            emi_str=1.6,
        ),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    build_tripod_legs_and_ventral_hub(bm, uv)
    build_industrial_core_drum(bm, uv)
    build_six_booster_tanks(bm, uv)
    build_waist_bowl_and_bronze_saucer(bm, uv)
    build_upper_bullet_hull_and_superstructure(bm, uv)

    obj = finalize_mesh_obj("CIS_Hardcell_Transport", bm, mats, split_angle_deg=36.0)
    out_glb = os.path.join(repo_root, "assets", "env", "geonosis_hardcell.glb")
    stats = export_glb_and_inspect(obj, out_glb)
    return stats


# ===========================================================================
# 7. 6-Panel Studio Verification Sheet Renderer (3x2 High-Res Contact Sheet)
# ===========================================================================

def _setup_studio_scene(include_ground=True, underside_mode=False):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 900
    scene.render.resolution_y = 700
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.28

    world = bpy.data.worlds.new("HardcellStudioWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.30, 0.29, 0.28, 1.0)
        bg.inputs["Strength"].default_value = 0.95

    def add_sun(name, rot_deg, energy, col):
        ldata = bpy.data.lights.new(name, type="SUN")
        ldata.energy = energy
        ldata.color = col
        ldata.angle = math.radians(2.6)
        lobj = bpy.data.objects.new(name, ldata)
        lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lobj)

    if underside_mode:
        add_sun("KeyUnder", (132, 0, 125), 3.6, (1.00, 0.95, 0.88))
        add_sun("FillUnder", (125, 0, -55), 1.9, (0.80, 0.88, 1.00))
        add_sun("RimTop", (48, 0, 35), 1.4, (1.00, 0.92, 0.82))
    else:
        add_sun("KeySun", (48, 0, 132), 3.7, (1.00, 0.95, 0.88))
        add_sun("FillSun", (66, 0, -48), 1.45, (0.78, 0.86, 1.00))
        add_sun("RimSun", (118, 0, 22), 1.35, (1.00, 0.89, 0.76))

    if include_ground:
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=900.0)
        for v in bm.verts:
            v.co.z = 0.0
        me = bpy.data.meshes.new("StudioGroundMesh")
        bm.to_mesh(me)
        bm.free()
        mat_g = bpy.data.materials.new("StudioGroundMat")
        mat_g.use_nodes = True
        bsdf = mat_g.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (0.34, 0.26, 0.20, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.92
        me.materials.append(mat_g)
        gobj = bpy.data.objects.new("StudioGround", me)
        bpy.context.collection.objects.link(gobj)


def render_hardcell_studio_sheet(glb_path, studio_out, stats, tmp_dir):
    os.makedirs(tmp_dir, exist_ok=True)
    os.makedirs(os.path.dirname(studio_out), exist_ok=True)

    # Note: After glTF Y-up export + re-import into Blender, angles around Z stay in Blender XY plane!
    # Tripod legs & open pipe bays & teardrop blisters are at 60, 180, 300 deg.
    # Twin booster clusters & slender spines & top masts are at 0, 120, 240 deg.
    # View from ~82 deg matches Ref 1 (open bay + tripod leg center-left, twin boosters right & far left!).
    def polar_cam(az_deg, dist, z_cam):
        a = math.radians(az_deg)
        return (dist * math.cos(a), dist * math.sin(a), z_cam)

    views = [
        # Row 0: Front, 3/4 High, 3/4 Low/Underside
        (
            "1. FRONT ELEVATION (Ref 1 Match: Open Bay, Tripod & Twin Boosters)",
            polar_cam(82.0, 445.0, 108.0),
            (0.0, 0.0, 108.0),
            44.0,
            True,
            False,
        ),
        (
            "2. 3/4 HIGH STUDIO (Ref 5 Match: Crown, Masts, Saucer & 6 Domes)",
            polar_cam(42.0, 440.0, 240.0),
            (0.0, 0.0, 108.0),
            44.0,
            True,
            False,
        ),
        (
            "3. 3/4 LOW / UNDERSIDE (Ref 3 Match: 6 Nozzles, 3 Legs & Ventral Shaft)",
            polar_cam(64.0, 295.0, -175.0),
            (0.0, 0.0, 62.0),
            38.0,
            False,
            True,
        ),
        # Row 1: Side, Close-Up Upper Bullet, Close-Up Lower Drum + Boosters
        (
            "4. SIDE ELEVATION (Pure Ogive Silhouette, Saucer Overhang & Stance)",
            polar_cam(0.0, 445.0, 108.0),
            (0.0, 0.0, 108.0),
            44.0,
            True,
            False,
        ),
        (
            "5. CLOSE-UP: UPPER BULLET HULL, BRONZE RING & PIXELATED STRIPE",
            polar_cam(86.0, 232.0, 174.0),
            (0.0, 0.0, 166.0),
            45.0,
            True,
            False,
        ),
        (
            "6. CLOSE-UP: LOWER PIPE DRUM, TWIN RIBBED BOOSTERS & TRIPOD LEG",
            polar_cam(82.0, 238.0, 64.0),
            (0.0, 0.0, 52.0),
            44.0,
            True,
            False,
        ),
    ]

    rendered = []
    for vi, (label, cam_pos, target, lens, inc_gnd, under_m) in enumerate(views):
        clear_scene()
        bpy.ops.import_scene.gltf(filepath=glb_path)
        _setup_studio_scene(include_ground=inc_gnd, underside_mode=under_m)

        scene = bpy.context.scene
        cam_d = bpy.data.cameras.new("StudioCam")
        cam_d.clip_start = 0.5
        cam_d.clip_end = 4000.0
        cam_d.lens = lens
        cam_o = bpy.data.objects.new("StudioCam", cam_d)
        bpy.context.collection.objects.link(cam_o)
        scene.camera = cam_o

        cam_o.location = Vector(cam_pos)
        cam_o.rotation_euler = (Vector(target) - Vector(cam_pos)).to_track_quat("-Z", "Y").to_euler()
        png_p = os.path.join(tmp_dir, f"hc_view_{vi}.png")
        scene.render.filepath = png_p
        bpy.ops.render.render(write_still=True)
        rendered.append((label, png_p))

    tile_w, tile_h = 900, 700
    cols, rows = 3, 2
    sheet = Image.new("RGB", (tile_w * cols, tile_h * rows + 42), (20, 18, 16))
    draw = ImageDraw.Draw(sheet)
    try:
        font_hdr = ImageFont.truetype("arial.ttf", 22)
        font_lbl = ImageFont.truetype("arial.ttf", 17)
    except Exception:
        font_hdr = ImageFont.load_default()
        font_lbl = ImageFont.load_default()

    sz = stats["bbox_size"]
    hdr_txt = (
        f"CIS HARDCELL-CLASS INTERSTELLAR TRANSPORT (v0.23.2 AAA Film-Reference Rebuild)  |  "
        f"{stats['tris']:,} tris  |  {stats['size_kb']:.0f} KB  |  "
        f"glTF BBox {sz[0]:.1f} x {sz[1]:.1f} x {sz[2]:.1f} m  (Y_min={stats['bbox_min'][1]:.3f}m)"
    )
    draw.rectangle([0, 0, sheet.width, 42], fill=(24, 21, 18))
    draw.text((16, 9), hdr_txt, fill=(248, 224, 182), font=font_hdr)

    for idx, (lbl, png_p) in enumerate(rendered):
        r = idx // cols
        c = idx % cols
        im = Image.open(png_p).convert("RGB").resize((tile_w, tile_h), Image.LANCZOS)
        x0 = c * tile_w
        y0 = 42 + r * tile_h
        sheet.paste(im, (x0, y0))
        draw.rectangle([x0, y0, x0 + tile_w, y0 + 28], fill=(18, 16, 15))
        draw.text((x0 + 10, y0 + 5), lbl, fill=(242, 220, 184), font=font_lbl)
        draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + tile_h - 1], outline=(76, 64, 52), width=2)

    sheet.save(studio_out, format="PNG", optimize=True)
    print(f"RENDERED 6-PANEL STUDIO SHEET: {studio_out} ({sheet.width}x{sheet.height})")


def main():
    repo_root, studio_out, skip_render = parse_args()
    tmp_dir = os.path.join(repo_root, "tools", "_tmp_hardcell_v0232")
    os.makedirs(tmp_dir, exist_ok=True)

    stats = build_hardcell(repo_root, tmp_dir)

    if not skip_render:
        render_hardcell_studio_sheet(stats["path"], studio_out, stats, os.path.join(tmp_dir, "renders"))

    summary_json = os.path.splitext(studio_out)[0] + "_stats.json"
    os.makedirs(os.path.dirname(summary_json), exist_ok=True)
    with open(summary_json, "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)

    if os.path.isdir(tmp_dir):
        shutil.rmtree(tmp_dir, ignore_errors=True)
    print("HARDCELL_V0232_OK")


if __name__ == "__main__":
    main()
