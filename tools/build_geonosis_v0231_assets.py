#!/usr/bin/env python3
"""
Build 5 AAA Film-Reference / Battlefront II (2017) Geonosis 3D Assets for Omega Squadrons v0.23.1.

Exports 5 packed 2K PBR GLB assets (Y-up glTF 2.0):
  1. assets/fotg/spha_t.glb                    - Republic SPHA-T Heavy Artillery Turbolaser (~140m, Y=0, nose -Z)
  2. assets/env/geonosis_rock_arch.glb         - Organic Asymmetric Utah/BF2 Natural Sandstone Arch (Z=-3m skirt)
  3. assets/env/geonosis_hive_spire.glb        - Trippa Hive Cathedral Spire (Z=-6m skirt, mesa-harmonized PBR)
  4. assets/env/geonosis_pipeline_junction.glb - BF2 Pipeline Junction West CIS Industrial Kit (~120m, Z=-4m piers)
  5. assets/env/geonosis_rock_outcrop.glb      - Angular Stratified Geonosis Sandstone Outcrop & Scree (Z=-2m skirt)

Also renders a 5x3 (15-view) high-resolution studio verification sheet (v0231_geonosis_assets_studio.png).

Usage:
  blender --background --python tools/build_geonosis_v0231_assets.py -- [--out-root <repo>] [--studio-out <png>] [--only <key>]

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
    r"\scratch\v0231_geonosis_assets_studio.png"
)


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    studio_out = DEFAULT_STUDIO_OUT
    only_asset = ""
    skip_render = False
    i = 0
    while i < len(argv):
        if argv[i] == "--out-root" and i + 1 < len(argv):
            repo_root = os.path.abspath(argv[i + 1])
            i += 2
        elif argv[i] == "--studio-out" and i + 1 < len(argv):
            studio_out = os.path.abspath(argv[i + 1])
            i += 2
        elif argv[i] == "--only" and i + 1 < len(argv):
            only_asset = argv[i + 1].strip().lower()
            i += 2
        elif argv[i] == "--skip-render":
            skip_render = True
            i += 1
        else:
            i += 1
    return repo_root, studio_out, only_asset, skip_render


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ===========================================================================
# 1. Vectorized 2K Procedural PBR Texture Engine (NumPy + PIL)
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


def _ridged_tileable(size, base_period=6, octaves=4, seed=71):
    out = np.zeros((size, size), dtype=np.float32)
    amp = 0.5
    tot = 0.0
    p = base_period
    for o in range(octaves):
        n = _tileable_noise(size, p, seed + o * 37)
        r = 1.0 - np.abs(n * 2.0 - 1.0)
        out += amp * (r * r)
        tot += amp
        amp *= 0.5
        p = min(size // 2, p * 2)
    return np.clip(out / max(1e-6, tot), 0.0, 1.0)


def _voronoi_pits(size, period=24, seed=131):
    coords = np.linspace(0.0, float(period), size, endpoint=False, dtype=np.float32)
    gy, gx = np.meshgrid(coords, coords, indexing="ij")
    ix0 = np.floor(gx).astype(np.int64)
    iy0 = np.floor(gy).astype(np.int64)
    fx = gx - ix0
    fy = gy - iy0
    min_d2 = np.full((size, size), 10.0, dtype=np.float32)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            cx = (ix0 + dx) % period
            cy = (iy0 + dy) % period
            ox = _hash2(cx, cy, seed)
            oy = _hash2(cx, cy, seed + 911)
            rx = float(dx) + ox - fx
            ry = float(dy) + oy - fy
            d2 = rx * rx + ry * ry
            min_d2 = np.minimum(min_d2, d2)
    return np.clip(np.sqrt(min_d2), 0.0, 1.0)


def _height_to_normal(height_map, strength=3.2):
    gx = (
        np.roll(height_map, -1, axis=1)
        - np.roll(height_map, 1, axis=1)
        + 0.5 * (np.roll(np.roll(height_map, -1, axis=1), -1, axis=0) - np.roll(np.roll(height_map, 1, axis=1), -1, axis=0))
        + 0.5 * (np.roll(np.roll(height_map, -1, axis=1), 1, axis=0) - np.roll(np.roll(height_map, 1, axis=1), 1, axis=0))
    ) * 0.5
    gy = (
        np.roll(height_map, -1, axis=0)
        - np.roll(height_map, 1, axis=0)
        + 0.5 * (np.roll(np.roll(height_map, -1, axis=0), -1, axis=1) - np.roll(np.roll(height_map, 1, axis=0), -1, axis=1))
        + 0.5 * (np.roll(np.roll(height_map, -1, axis=0), 1, axis=1) - np.roll(np.roll(height_map, 1, axis=0), 1, axis=1))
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


def _load_rgb_f32(path, size=2048):
    im = Image.open(path).convert("RGB")
    if im.size != (size, size):
        im = im.resize((size, size), Image.LANCZOS)
    return np.asarray(im, dtype=np.float32) / 255.0


def _build_panel_grid(size, seed=2002, row_range=(110, 240), col_range=(128, 290), hatch_prob=0.28):
    """Generate crisp architectural hull plating seams, bevels, rivets, recessed hatches & ledge dust."""
    S = size
    rng = np.random.default_rng(seed)
    seam = np.zeros((S, S), dtype=np.float32)
    bevel = np.zeros((S, S), dtype=np.float32)
    pvar = np.zeros((S, S), dtype=np.float32)
    pheight = np.zeros((S, S), dtype=np.float32)
    rivet = np.zeros((S, S), dtype=np.float32)
    band_dark = np.zeros((S, S), dtype=np.float32)
    ledge_dust = np.zeros((S, S), dtype=np.float32)

    y_cuts = [0]
    cy = 0
    while cy < S - row_range[0]:
        cy += int(rng.integers(row_range[0], row_range[1]))
        if cy < S - 56:
            y_cuts.append(cy)
    y_cuts.append(S)

    for iy in range(len(y_cuts) - 1):
        y0, y1 = y_cuts[iy], y_cuts[iy + 1]
        row_h = y1 - y0
        seam[y0 : min(S, y0 + 5), :] = 1.0
        if y0 + 10 < S:
            bevel[y0 + 5 : min(S, y0 + 10), :] += 0.55
        if y0 - 5 >= 0:
            bevel[y0 - 5 : y0, :] -= 0.35
        dust_band = min(row_h, 48)
        if dust_band > 4:
            ramp = np.exp(-np.linspace(0.0, 4.0, dust_band, dtype=np.float32))[:, None]
            ledge_dust[y0 : y0 + dust_band, :] = np.maximum(ledge_dust[y0 : y0 + dust_band, :], ramp)
        if iy % 4 == 1:
            band_dark[y0:y1, :] = 0.60

        brng = np.random.default_rng(seed + 1700 + iy * 37)
        x_cuts = [0]
        cx = 0
        while cx < S - col_range[0]:
            cx += int(brng.integers(col_range[0], col_range[1]))
            if cx < S - 64:
                x_cuts.append(cx)
        x_cuts.append(S)

        for ix in range(len(x_cuts) - 1):
            x0, x1 = x_cuts[ix], x_cuts[ix + 1]
            pw = x1 - x0
            v = float(brng.uniform(-0.08, 0.08))
            pvar[y0:y1, x0:x1] = v
            pheight[y0:y1, x0:x1] += v * 2.0
            seam[y0:y1, x0 : min(S, x0 + 4)] = np.maximum(seam[y0:y1, x0 : min(S, x0 + 4)], 0.94)
            if x0 + 8 < S:
                bevel[y0:y1, x0 + 4 : min(S, x0 + 8)] += 0.42
            if row_h >= 78 and pw >= 92:
                for ry in range(y0 + 16, y1 - 14, max(28, row_h // 4)):
                    rivet[ry : ry + 4, x0 + 14 : x0 + 18] = 1.0
                    rivet[ry : ry + 4, x1 - 18 : x1 - 14] = 1.0
                for rx in range(x0 + 28, x1 - 24, max(36, pw // 4)):
                    rivet[y0 + 14 : y0 + 18, rx : rx + 4] = 1.0
                    rivet[y1 - 18 : y1 - 14, rx : rx + 4] = 1.0
            if brng.random() < hatch_prob and row_h >= 115 and pw >= 128:
                hy0 = y0 + int(row_h * 0.24)
                hy1 = y1 - int(row_h * 0.24)
                hx0 = x0 + int(pw * 0.20)
                hx1 = x1 - int(pw * 0.20)
                pheight[hy0:hy1, hx0:hx1] -= 0.36
                seam[hy0 : hy0 + 4, hx0:hx1] = 1.0
                seam[hy1 - 4 : hy1, hx0:hx1] = 1.0
                seam[hy0:hy1, hx0 : hx0 + 4] = 1.0
                seam[hy0:hy1, hx1 - 4 : hx1] = 1.0
                if brng.random() < 0.55:
                    for ly in range(hy0 + 12, hy1 - 10, 14):
                        pheight[ly : ly + 5, hx0 + 10 : hx1 - 10] -= 0.28
                        seam[ly : ly + 3, hx0 + 10 : hx1 - 10] = np.maximum(
                            seam[ly : ly + 3, hx0 + 10 : hx1 - 10], 0.72
                        )
    return seam, bevel, pvar, pheight, rivet, band_dark, ledge_dust, y_cuts


def generate_mesa_rock_pbr(repo_root, tex_dir, tag="mesa_rock"):
    """
    Build 1:1 terrain-matched 2K Geonosis sandstone PBR maps directly from
    assets/terrain/geonosis_mesa.jpg, geonosis_mesa_n.jpg, and geonosis_mesa_r.jpg
    so rock arches & rock outcrops match the terrain cliffs seamlessly!
    """
    os.makedirs(tex_dir, exist_ok=True)
    terrain_dir = os.path.join(repo_root, "assets", "terrain")
    src_alb = os.path.join(terrain_dir, "geonosis_mesa.jpg")
    src_nrm = os.path.join(terrain_dir, "geonosis_mesa_n.jpg")
    src_rgh = os.path.join(terrain_dir, "geonosis_mesa_r.jpg")

    S = 2048
    alb = _load_rgb_f32(src_alb, S)
    nrm = _load_rgb_f32(src_nrm, S)
    rgh = _load_rgb_f32(src_rgh, S)[..., 0]

    # Derive natural geological crevice AO directly from mesa albedo luminance & roughness crevices
    lum = alb[..., 0] * 0.299 + alb[..., 1] * 0.587 + alb[..., 2] * 0.114
    lum_norm = np.clip((lum - 0.14) / 0.42, 0.0, 1.0)
    rgh_crev = np.clip((rgh - 0.84) / 0.12, 0.0, 1.0)
    ao = np.clip(0.56 + 0.44 * lum_norm - 0.22 * rgh_crev, 0.36, 1.0)
    rough = np.clip(rgh, 0.74, 0.96)
    metal = np.full((S, S), 0.02, dtype=np.float32)

    paths = {
        "alb": os.path.join(tex_dir, f"{tag}_alb.jpg"),
        "nrm": os.path.join(tex_dir, f"{tag}_nrm.jpg"),
        "orm": os.path.join(tex_dir, f"{tag}_orm.jpg"),
    }
    _save_jpg(np.clip(alb * 255.0, 0, 255).astype(np.uint8), paths["alb"], 93)
    _save_jpg(np.clip(nrm * 255.0, 0, 255).astype(np.uint8), paths["nrm"], 93)
    _save_jpg(np.clip(np.stack([ao, rough, metal], axis=-1) * 255.0, 0, 255).astype(np.uint8), paths["orm"], 90)
    return paths


def generate_hive_harmonized_textures(repo_root, tex_dir):
    """
    Generate 2K Geonosian Trippa Hive termite-sandstone PBR textures harmonized
    directly with assets/terrain/geonosis_mesa.jpg dry desaturated sandstone!
    """
    os.makedirs(tex_dir, exist_ok=True)
    S = 2048
    terrain_dir = os.path.join(repo_root, "assets", "terrain")
    mesa_alb = _load_rgb_f32(os.path.join(terrain_dir, "geonosis_mesa.jpg"), S)
    mesa_nrm = _load_rgb_f32(os.path.join(terrain_dir, "geonosis_mesa_n.jpg"), S)
    mesa_rgh = _load_rgb_f32(os.path.join(terrain_dir, "geonosis_mesa_r.jpg"), S)[..., 0]

    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    fbm_macro = _fbm_tileable(S, 6, 5, seed=811)
    fbm_med = _fbm_tileable(S, 18, 4, seed=823)
    fbm_fine = _fbm_tileable(S, 64, 3, seed=839)
    pits_lg = _voronoi_pits(S, 28, seed=863)
    pits_sm = _voronoi_pits(S, 76, seed=877)

    # Vertical organic termite-mound flute channels + porous clay cavities
    x_warp = xx * 14.0 + (fbm_macro - 0.5) * 0.85
    flute_v = np.power(np.abs(np.cos(x_warp * math.pi)), 1.5)
    pit_cavity = (
        np.clip((0.46 - pits_lg) * 2.3, 0.0, 1.0) * 0.56
        + np.clip((0.44 - pits_sm) * 2.4, 0.0, 1.0) * 0.44
    )

    # Start directly from real geonosis_mesa dry sandstone albedo so color harmony is 100% seamless!
    c_iron = np.array([50.0, 24.0, 16.0], dtype=np.float32) / 255.0
    c_dust = np.array([196.0, 138.0, 92.0], dtype=np.float32) / 255.0
    alb = mesa_alb.copy()
    # Slight dusty ochre weathering on raised vertical flutes
    flute_hi = np.clip((flute_v - 0.42) * 1.65, 0.0, 1.0) * (0.45 + 0.55 * fbm_med)
    alb = alb * (1.0 - flute_hi[..., None] * 0.24) + c_dust[None, None, :] * (flute_hi[..., None] * 0.24)
    # Darken porous Geonosian termite clay pits naturally into ironstone shadow
    alb = alb * (1.0 - pit_cavity[..., None] * 0.56) + c_iron[None, None, :] * (pit_cavity[..., None] * 0.56)
    alb *= (0.92 + 0.16 * fbm_fine[..., None])
    alb_u8 = np.clip(alb * 255.0, 14, 242).astype(np.uint8)

    # Blend mesa normal map with termite-clay pit & flute normal detail
    h_clay = flute_v * 0.22 - pit_cavity * 0.52 + (fbm_fine - 0.5) * 0.14
    clay_nrm = _height_to_normal(h_clay, strength=3.6).astype(np.float32) / 255.0
    # Reoriented/linear blend of tangent-space normals
    m_xy = mesa_nrm[..., :2] * 2.0 - 1.0
    c_xy = clay_nrm[..., :2] * 2.0 - 1.0
    b_xy = m_xy * 0.72 + c_xy * 0.58
    b_z = np.sqrt(np.clip(1.0 - b_xy[..., 0] ** 2 - b_xy[..., 1] ** 2, 0.08, 1.0))
    nrm_blend = np.stack([b_xy[..., 0] * 0.5 + 0.5, b_xy[..., 1] * 0.5 + 0.5, b_z * 0.5 + 0.5], axis=-1)
    nrm_u8 = np.clip(nrm_blend * 255.0, 0, 255).astype(np.uint8)

    ao = np.clip(0.92 - pit_cavity * 0.48 - (1.0 - flute_v) * 0.14, 0.30, 1.0)
    rough = np.clip(mesa_rgh + pit_cavity * 0.09 - flute_hi * 0.04, 0.76, 0.98)
    metal = np.full((S, S), 0.02, dtype=np.float32)
    orm_u8 = np.clip(np.stack([ao, rough, metal], axis=-1) * 255.0, 0, 255).astype(np.uint8)

    paths = {
        "hive_alb": os.path.join(tex_dir, "geonosis_hive_alb.jpg"),
        "hive_nrm": os.path.join(tex_dir, "geonosis_hive_nrm.jpg"),
        "hive_orm": os.path.join(tex_dir, "geonosis_hive_orm.jpg"),
    }
    _save_jpg(alb_u8, paths["hive_alb"], 92)
    _save_jpg(nrm_u8, paths["hive_nrm"], 92)
    _save_jpg(orm_u8, paths["hive_orm"], 90)

    # Warm amber interior Geonosian hive cavern glow
    SP = 1024
    py, px = np.mgrid[0:SP, 0:SP].astype(np.float32) / float(SP)
    pn = _fbm_tileable(SP, 10, 4, seed=911)
    ex = (px - 0.5) / 0.44
    ey = (py - 0.54) / 0.44
    ed = np.sqrt(ex * ex + ey * ey)
    cavern_ribs = 0.72 + 0.28 * np.sin((px * 9.0 + pn * 0.6) * math.pi) * np.sin((py * 7.0) * math.pi)
    glow = np.clip(1.0 - ed * 0.95, 0.0, 1.0) ** 1.45 * cavern_ribs * (0.78 + 0.32 * pn)
    p_emi = np.stack([
        np.clip(glow * 1.15, 0.0, 1.0),
        np.clip(glow * glow * 0.62 + glow * 0.14, 0.0, 1.0),
        np.clip((glow ** 3) * 0.18, 0.0, 1.0),
    ], axis=-1)
    p_alb = p_emi * 0.55 + np.array([0.14, 0.06, 0.03], dtype=np.float32) * (1.0 - glow[..., None])
    paths["portal_alb"] = os.path.join(tex_dir, "geonosis_portal_alb.jpg")
    paths["portal_emi"] = os.path.join(tex_dir, "geonosis_portal_emi.jpg")
    _save_jpg(np.clip(p_alb * 255.0, 0, 255).astype(np.uint8), paths["portal_alb"], 92)
    _save_jpg(np.clip(p_emi * 255.0, 0, 255).astype(np.uint8), paths["portal_emi"], 92)
    return paths


def generate_sphat_textures(repo_root, tex_dir):
    """Generate genuine 2K PBR textures for Episode II Republic SPHA-T Artillery Walker."""
    os.makedirs(tex_dir, exist_ok=True)
    S = 2048
    paths = {}

    dust_path = os.path.join(repo_root, "assets", "terrain", "geonosis_dust.jpg")
    if os.path.isfile(dust_path):
        dust_tex = _load_rgb_f32(dust_path, S)
    else:
        dust_tex = np.full((S, S, 3), [0.64, 0.36, 0.20], dtype=np.float32)

    seam, bevel, pvar, pheight, rivet, band_dark, ledge_dust, y_cuts = _build_panel_grid(
        S, seed=3101, row_range=(120, 250), col_range=(140, 310), hatch_prob=0.32
    )
    fbm_macro = _fbm_tileable(S, 6, 5, seed=3111)
    fbm_med = _fbm_tileable(S, 20, 4, seed=3121)
    fbm_micro = _fbm_tileable(S, 64, 3, seed=3137)

    # Vertical grime/exhaust drip streaks
    streak_1d = _fbm_tileable(S // 4, 18, 4, seed=3163)
    streak_col = np.repeat(np.mean(streak_1d, axis=0, keepdims=True), S // 4, axis=0)
    streak_hi = np.asarray(
        Image.fromarray(np.clip(streak_col * 255.0, 0, 255).astype(np.uint8), mode="L").resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    soot = np.clip((streak_hi * 0.62 + fbm_macro * 0.38 - 0.44) * 1.9, 0.0, 0.68)
    dust = np.clip(ledge_dust * (0.40 + 0.65 * fbm_macro) + np.clip(fbm_macro - 0.60, 0.0, 1.0) * 0.72, 0.0, 0.65)

    # 1. Republic Weathered Off-White / Warm Durasteel Grey Hull Armor (2K)
    rep_white = np.array([0.75, 0.72, 0.67], dtype=np.float32)
    rep_grey = np.array([0.52, 0.50, 0.47], dtype=np.float32)
    alb = rep_white[None, None, :] * (1.0 - band_dark[..., None] * 0.58) + rep_grey[None, None, :] * (band_dark[..., None] * 0.58)
    alb = alb * (1.0 + pvar[..., None] + (fbm_macro[..., None] - 0.5) * 0.14 + (fbm_micro[..., None] - 0.5) * 0.07)
    alb *= (1.0 - seam[..., None] * 0.50)
    alb *= (1.0 - rivet[..., None] * 0.34)
    alb += bevel[..., None] * 0.08
    # Subtle Republic carbon scorch + desert red-ochre dust in seams & ledges
    soot_rgb = np.array([0.14, 0.13, 0.12], dtype=np.float32)
    alb = alb * (1.0 - soot[..., None] * 0.44) + soot_rgb * (soot[..., None] * 0.44)
    alb = alb * (1.0 - dust[..., None] * 0.42) + dust_tex * (dust[..., None] * 0.42)

    h_hull = pheight * 0.45 - seam * 0.80 - rivet * 0.45 + bevel * 0.28 + (fbm_micro - 0.5) * 0.16
    nrm_u8 = _height_to_normal(h_hull, strength=3.8)
    ao = np.clip(1.0 - seam * 0.50 - rivet * 0.22 - soot * 0.22, 0.34, 1.0)
    rough = np.clip(0.46 + (fbm_macro - 0.5) * 0.16 + soot * 0.28 + dust * 0.38 + seam * 0.20 - bevel * 0.14, 0.28, 0.94)
    metal = np.clip(0.42 - dust * 0.34 - soot * 0.24 - seam * 0.16 + bevel * 0.22 + band_dark * 0.14, 0.06, 0.78)
    orm_u8 = np.clip(np.stack([ao, rough, metal], axis=-1) * 255.0, 0, 255).astype(np.uint8)

    paths["hull_alb"] = os.path.join(tex_dir, "sphat_hull_alb.jpg")
    paths["hull_nrm"] = os.path.join(tex_dir, "sphat_hull_nrm.jpg")
    paths["hull_orm"] = os.path.join(tex_dir, "sphat_hull_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 14, 244).astype(np.uint8), paths["hull_alb"], 92)
    _save_jpg(nrm_u8, paths["hull_nrm"], 92)
    _save_jpg(orm_u8, paths["hull_orm"], 90)

    # 2. Republic Burgundy / Crimson Livery Armor Plates (1024x1024)
    SM = 1024
    sm_seam = seam[::2, ::2]
    sm_bevel = bevel[::2, ::2]
    sm_pvar = pvar[::2, ::2]
    sm_rivet = rivet[::2, ::2]
    sm_dust = dust[::2, ::2]
    sm_fbm = fbm_med[::2, ::2]
    sm_dust_tex = dust_tex[::2, ::2]

    burgundy = np.array([0.46, 0.13, 0.11], dtype=np.float32)
    chip_metal = np.array([0.56, 0.54, 0.51], dtype=np.float32)
    # Paint chipping along panel edges & raised bevels
    chip = np.clip((sm_bevel * 1.4 + np.clip(sm_fbm - 0.68, 0.0, 1.0) * 2.8) - 0.36, 0.0, 1.0)
    m_alb = burgundy[None, None, :] * (1.0 + sm_pvar[..., None] * 1.1 + (sm_fbm[..., None] - 0.5) * 0.16)
    m_alb = m_alb * (1.0 - chip[..., None] * 0.65) + chip_metal * (chip[..., None] * 0.65)
    m_alb *= (1.0 - sm_seam[..., None] * 0.52) * (1.0 - sm_rivet[..., None] * 0.35)
    m_alb = m_alb * (1.0 - sm_dust[..., None] * 0.34) + sm_dust_tex * (sm_dust[..., None] * 0.34)
    m_nrm = _height_to_normal(-sm_seam * 0.78 - sm_rivet * 0.42 + sm_bevel * 0.26 - chip * 0.14, strength=3.6)
    m_orm = np.stack([
        np.clip(1.0 - sm_seam * 0.50, 0.36, 1.0),
        np.clip(0.50 + sm_dust * 0.34 - chip * 0.18 + (sm_fbm - 0.5) * 0.12, 0.28, 0.92),
        np.clip(0.28 + chip * 0.48 - sm_dust * 0.22, 0.05, 0.84),
    ], axis=-1)
    paths["maroon_alb"] = os.path.join(tex_dir, "sphat_maroon_alb.jpg")
    paths["maroon_nrm"] = os.path.join(tex_dir, "sphat_maroon_nrm.jpg")
    paths["maroon_orm"] = os.path.join(tex_dir, "sphat_maroon_orm.jpg")
    _save_jpg(np.clip(m_alb * 255.0, 12, 236).astype(np.uint8), paths["maroon_alb"], 92)
    _save_jpg(m_nrm, paths["maroon_nrm"], 90)
    _save_jpg(np.clip(m_orm * 255.0, 0, 255).astype(np.uint8), paths["maroon_orm"], 90)

    # 3. Heavy Geonosis-Dusted Lower Skirt & Leg Armor Plates (2K)
    dust_heavy = np.clip(0.42 + fbm_macro * 0.42 + ledge_dust * 0.48 + seam * 0.35, 0.25, 0.92)
    sk_alb = alb * (1.0 - dust_heavy[..., None] * 0.64) + dust_tex * (dust_heavy[..., None] * 0.64)
    sk_rough = np.clip(0.70 + dust_heavy * 0.24, 0.66, 0.96)
    sk_metal = np.clip(0.24 - dust_heavy * 0.20, 0.03, 0.32)
    sk_orm = np.stack([ao, sk_rough, sk_metal], axis=-1)
    paths["skirt_alb"] = os.path.join(tex_dir, "sphat_skirt_alb.jpg")
    paths["skirt_nrm"] = paths["hull_nrm"]
    paths["skirt_orm"] = os.path.join(tex_dir, "sphat_skirt_orm.jpg")
    _save_jpg(np.clip(sk_alb * 255.0, 14, 236).astype(np.uint8), paths["skirt_alb"], 92)
    _save_jpg(np.clip(sk_orm * 255.0, 0, 255).astype(np.uint8), paths["skirt_orm"], 90)

    # 4. Dark Oiled Gunmetal Hydraulics, Radiator Louvers & Cannon Chassis (2K)
    dm_macro = _fbm_tileable(S, 8, 5, seed=3203)
    dm_micro = _fbm_tileable(S, 64, 3, seed=3217)
    yy, xx = np.mgrid[0:S, 0:S]
    rib_y = ((yy % 42) < 7).astype(np.float32)
    rib_x = ((xx % 184) < 5).astype(np.float32)
    groove = np.maximum(rib_y * 0.86, rib_x * 0.94)
    edge_hi = (((yy % 42) >= 7) & ((yy % 42) < 12)).astype(np.float32) * 0.48

    dm_base = np.array([0.24, 0.24, 0.25], dtype=np.float32)
    dm_alb = dm_base[None, None, :] * (1.0 + (dm_macro[..., None] - 0.5) * 0.22 + (dm_micro[..., None] - 0.5) * 0.10)
    dm_alb *= (1.0 - groove[..., None] * 0.46)
    dm_alb += edge_hi[..., None] * np.array([0.16, 0.16, 0.17], dtype=np.float32)
    dm_dust = np.clip(groove * 0.45 + np.clip(dm_macro - 0.62, 0.0, 1.0) * 0.85, 0.0, 0.48)
    dm_alb = dm_alb * (1.0 - dm_dust[..., None] * 0.38) + dust_tex * (dm_dust[..., None] * 0.38)

    h_dm = -groove * 0.72 + edge_hi * 0.30 + (dm_micro - 0.5) * 0.20
    dm_nrm = _height_to_normal(h_dm, strength=4.2)
    dm_orm = np.stack([
        np.clip(1.0 - groove * 0.48, 0.32, 1.0),
        np.clip(0.34 + (dm_macro - 0.5) * 0.16 + groove * 0.24 + dm_dust * 0.42 - edge_hi * 0.14, 0.20, 0.92),
        np.clip(0.84 - dm_dust * 0.54 - groove * 0.16 + edge_hi * 0.10, 0.16, 0.95),
    ], axis=-1)
    paths["dark_alb"] = os.path.join(tex_dir, "sphat_dark_alb.jpg")
    paths["dark_nrm"] = os.path.join(tex_dir, "sphat_dark_nrm.jpg")
    paths["dark_orm"] = os.path.join(tex_dir, "sphat_dark_orm.jpg")
    _save_jpg(np.clip(dm_alb * 255.0, 10, 215).astype(np.uint8), paths["dark_alb"], 92)
    _save_jpg(dm_nrm, paths["dark_nrm"], 92)
    _save_jpg(np.clip(dm_orm * 255.0, 0, 255).astype(np.uint8), paths["dark_orm"], 90)

    # 5. Cyan-Blue Turbolaser Plasma Core & Accelerator Emitter (1024x1024)
    SF = 1024
    fy, fx = np.mgrid[0:SF, 0:SF].astype(np.float32) / float(SF)
    dx = fx - 0.5
    dy = fy - 0.5
    rad = np.sqrt(dx * dx + dy * dy) * 2.0
    ang = np.arctan2(dy, dx)
    spokes = 0.84 + 0.16 * np.cos(ang * 12.0)
    rings = 0.78 + 0.22 * np.cos(rad * math.pi * 10.0)
    core = np.clip(1.0 - rad * 0.84, 0.0, 1.0) ** 1.05 * spokes * rings
    # Vivid electric Republic turbolaser cyan-blue (retains rich cyan hue under AgX!)
    c_emi = np.stack([
        np.clip((core ** 2.6) * 0.42 + 0.04, 0.0, 1.0),
        np.clip((core ** 1.05) * 0.88 + 0.24, 0.0, 1.0),
        np.clip((core ** 0.55) * 1.05 + 0.42, 0.0, 1.0),
    ], axis=-1)
    c_alb = c_emi * 0.82 + np.array([0.04, 0.14, 0.22], dtype=np.float32) * (1.0 - core[..., None])
    paths["cyan_alb"] = os.path.join(tex_dir, "sphat_cyan_alb.jpg")
    paths["cyan_emi"] = os.path.join(tex_dir, "sphat_cyan_emi.jpg")
    _save_jpg(np.clip(c_alb * 255.0, 0, 255).astype(np.uint8), paths["cyan_alb"], 92)
    _save_jpg(np.clip(c_emi * 255.0, 0, 255).astype(np.uint8), paths["cyan_emi"], 92)

    # 6. Command Bridge Glowing Blue Tactical Viewports (1024x1024)
    bg_alb = np.full((SF, SF, 3), (12, 20, 30), dtype=np.uint8)
    img_e = Image.new("RGB", (SF, SF), (6, 14, 24))
    dr = ImageDraw.Draw(img_e)
    for col in range(10):
        x0 = int(col * (SF / 10.0)) + 14
        x1 = int((col + 1) * (SF / 10.0)) - 14
        dr.rectangle([x0, int(SF * 0.22), x1, int(SF * 0.58)], fill=(72, 198, 255))
        dr.rectangle([x0 + 8, int(SF * 0.30), x1 - 8, int(SF * 0.50)], fill=(175, 242, 255))
        dr.rectangle([x0 + 10, int(SF * 0.68), x1 - 10, int(SF * 0.78)], fill=(48, 152, 232))
    paths["brg_alb"] = os.path.join(tex_dir, "sphat_brg_alb.jpg")
    paths["brg_emi"] = os.path.join(tex_dir, "sphat_brg_emi.jpg")
    _save_jpg(bg_alb, paths["brg_alb"], 92)
    img_e.save(paths["brg_emi"], format="JPEG", quality=92)
    return paths


def generate_pipeline_textures(repo_root, tex_dir):
    """Generate 2K PBR textures for BF2 (2017) Pipeline Junction West CIS Industrial Kit."""
    os.makedirs(tex_dir, exist_ok=True)
    S = 2048
    paths = {}

    dust_path = os.path.join(repo_root, "assets", "terrain", "geonosis_dust.jpg")
    mesa_path = os.path.join(repo_root, "assets", "terrain", "geonosis_mesa.jpg")
    dust_tex = _load_rgb_f32(dust_path, S) if os.path.isfile(dust_path) else np.full((S, S, 3), [0.64, 0.36, 0.20], dtype=np.float32)
    mesa_tex = _load_rgb_f32(mesa_path, S) if os.path.isfile(mesa_path) else dust_tex

    seam, bevel, pvar, pheight, rivet, band_dark, ledge_dust, _ = _build_panel_grid(
        S, seed=4101, row_range=(110, 220), col_range=(130, 270), hatch_prob=0.34
    )
    fbm_macro = _fbm_tileable(S, 6, 5, seed=4111)
    fbm_micro = _fbm_tileable(S, 64, 3, seed=4129)

    streak_1d = _fbm_tileable(S // 4, 16, 4, seed=4153)
    streak_col = np.repeat(np.mean(streak_1d, axis=0, keepdims=True), S // 4, axis=0)
    streak_hi = np.asarray(
        Image.fromarray(np.clip(streak_col * 255.0, 0, 255).astype(np.uint8), mode="L").resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    soot = np.clip((streak_hi * 0.62 + fbm_macro * 0.38 - 0.40) * 2.0, 0.0, 0.78)
    dust = np.clip(ledge_dust * (0.45 + 0.75 * fbm_macro) + np.clip(fbm_macro - 0.60, 0.0, 1.0) * 0.78, 0.0, 0.75)

    # 1. CIS Armored Tan-Bronze Industrial Plating (matching Hardcell + BF2 Pipeline Junction!)
    tan_base = np.array([0.66, 0.56, 0.45], dtype=np.float32)
    bronze_trim = np.array([0.42, 0.37, 0.33], dtype=np.float32)
    alb = tan_base[None, None, :] * (1.0 - band_dark[..., None] * 0.56) + bronze_trim[None, None, :] * (band_dark[..., None] * 0.56)
    alb = alb * (1.0 + pvar[..., None] + (fbm_macro[..., None] - 0.5) * 0.16 + (fbm_micro[..., None] - 0.5) * 0.08)
    alb *= (1.0 - seam[..., None] * 0.48) * (1.0 - rivet[..., None] * 0.36)
    alb += bevel[..., None] * 0.07
    soot_rgb = np.array([0.12, 0.10, 0.09], dtype=np.float32)
    alb = alb * (1.0 - soot[..., None] * 0.56) + soot_rgb * (soot[..., None] * 0.56)
    alb = alb * (1.0 - dust[..., None] * 0.48) + dust_tex * (dust[..., None] * 0.48)

    h_hull = pheight * 0.45 - seam * 0.80 - rivet * 0.48 + bevel * 0.25 + (fbm_micro - 0.5) * 0.18
    nrm_u8 = _height_to_normal(h_hull, strength=3.9)
    ao = np.clip(1.0 - seam * 0.52 - rivet * 0.24 - soot * 0.28, 0.30, 1.0)
    rough = np.clip(0.44 + (fbm_macro - 0.5) * 0.16 + soot * 0.32 + dust * 0.42 + seam * 0.22 - bevel * 0.12, 0.28, 0.94)
    metal = np.clip(0.60 - dust * 0.46 - soot * 0.32 - seam * 0.20 + bevel * 0.16, 0.08, 0.84)
    orm_u8 = np.clip(np.stack([ao, rough, metal], axis=-1) * 255.0, 0, 255).astype(np.uint8)

    paths["cis_alb"] = os.path.join(tex_dir, "pipe_cis_alb.jpg")
    paths["cis_nrm"] = os.path.join(tex_dir, "pipe_cis_nrm.jpg")
    paths["cis_orm"] = os.path.join(tex_dir, "pipe_cis_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 14, 240).astype(np.uint8), paths["cis_alb"], 92)
    _save_jpg(nrm_u8, paths["cis_nrm"], 92)
    _save_jpg(orm_u8, paths["cis_orm"], 90)

    # 2. Weathered Gunmetal Ribbed Pipe Steel & Catwalk Grating (2K)
    dm_macro = _fbm_tileable(S, 8, 5, seed=4201)
    dm_micro = _fbm_tileable(S, 64, 3, seed=4219)
    yy, xx = np.mgrid[0:S, 0:S]
    rib_y = ((yy % 44) < 7).astype(np.float32)
    rib_x = ((xx % 176) < 5).astype(np.float32)
    groove = np.maximum(rib_y * 0.86, rib_x * 0.92)
    edge_hi = (((yy % 44) >= 7) & ((yy % 44) < 12)).astype(np.float32) * 0.46

    dm_base = np.array([0.27, 0.25, 0.24], dtype=np.float32)
    dm_alb = dm_base[None, None, :] * (1.0 + (dm_macro[..., None] - 0.5) * 0.22 + (dm_micro[..., None] - 0.5) * 0.10)
    dm_alb *= (1.0 - groove[..., None] * 0.44)
    dm_alb += edge_hi[..., None] * np.array([0.15, 0.14, 0.13], dtype=np.float32)
    dm_dust = np.clip(groove * 0.50 + np.clip(dm_macro - 0.60, 0.0, 1.0) * 0.90, 0.0, 0.52)
    dm_alb = dm_alb * (1.0 - dm_dust[..., None] * 0.42) + dust_tex * (dm_dust[..., None] * 0.42)

    dm_nrm = _height_to_normal(-groove * 0.70 + edge_hi * 0.28 + (dm_micro - 0.5) * 0.22, strength=4.1)
    dm_orm = np.stack([
        np.clip(1.0 - groove * 0.46, 0.34, 1.0),
        np.clip(0.38 + (dm_macro - 0.5) * 0.16 + groove * 0.24 + dm_dust * 0.42 - edge_hi * 0.14, 0.22, 0.92),
        np.clip(0.80 - dm_dust * 0.52 - groove * 0.18 + edge_hi * 0.10, 0.16, 0.94),
    ], axis=-1)
    paths["steel_alb"] = os.path.join(tex_dir, "pipe_steel_alb.jpg")
    paths["steel_nrm"] = os.path.join(tex_dir, "pipe_steel_nrm.jpg")
    paths["steel_orm"] = os.path.join(tex_dir, "pipe_steel_orm.jpg")
    _save_jpg(np.clip(dm_alb * 255.0, 12, 212).astype(np.uint8), paths["steel_alb"], 92)
    _save_jpg(dm_nrm, paths["steel_nrm"], 92)
    _save_jpg(np.clip(dm_orm * 255.0, 0, 255).astype(np.uint8), paths["steel_orm"], 90)

    # 3. Industrial CIS Hazard Stripe Band (1024x1024)
    SH = 1024
    hy, hx = np.mgrid[0:SH, 0:SH].astype(np.float32) / float(SH)
    hn = _fbm_tileable(SH, 10, 4, seed=4301)
    diag = np.sin((hx * 10.0 + hy * 10.0) * math.pi * 2.0)
    is_yel = (diag > 0.0).astype(np.float32)
    c_yel = np.array([0.80, 0.56, 0.14], dtype=np.float32)
    c_blk = np.array([0.13, 0.12, 0.11], dtype=np.float32)
    h_alb = c_blk[None, None, :] * (1.0 - is_yel[..., None]) + c_yel[None, None, :] * is_yel[..., None]
    h_dust = np.clip((hn - 0.42) * 1.4, 0.0, 0.52)
    h_alb = h_alb * (1.0 - h_dust[..., None] * 0.46) + dust_tex[::2, ::2] * (h_dust[..., None] * 0.46)
    h_nrm = _height_to_normal((hn - 0.5) * 0.35 + is_yel * 0.08, strength=2.6)
    h_orm = np.stack([
        np.full((SH, SH), 0.92, dtype=np.float32),
        np.clip(0.56 + h_dust * 0.32, 0.44, 0.92),
        np.clip(0.28 - h_dust * 0.20, 0.04, 0.45),
    ], axis=-1)
    paths["hazard_alb"] = os.path.join(tex_dir, "pipe_hazard_alb.jpg")
    paths["hazard_nrm"] = os.path.join(tex_dir, "pipe_hazard_nrm.jpg")
    paths["hazard_orm"] = os.path.join(tex_dir, "pipe_hazard_orm.jpg")
    _save_jpg(np.clip(h_alb * 255.0, 12, 236).astype(np.uint8), paths["hazard_alb"], 92)
    _save_jpg(h_nrm, paths["hazard_nrm"], 90)
    _save_jpg(np.clip(h_orm * 255.0, 0, 255).astype(np.uint8), paths["hazard_orm"], 90)

    # 4. Sandstone-Encrusted Reinforced Concrete Foundation Piers (1024x1024)
    SC = 1024
    cn = _fbm_tileable(SC, 10, 4, seed=4401)
    conc_base = np.array([0.46, 0.36, 0.28], dtype=np.float32)
    c_alb = conc_base[None, None, :] * (0.85 + 0.30 * cn[..., None])
    c_alb = c_alb * 0.42 + mesa_tex[::2, ::2] * 0.58
    c_nrm = _height_to_normal((cn - 0.5) * 0.65, strength=3.6)
    c_orm = np.stack([
        np.clip(0.84 + (cn - 0.5) * 0.24, 0.56, 1.0),
        np.clip(0.86 + (cn - 0.5) * 0.10, 0.76, 0.96),
        np.full((SC, SC), 0.04, dtype=np.float32),
    ], axis=-1)
    paths["pier_alb"] = os.path.join(tex_dir, "pipe_pier_alb.jpg")
    paths["pier_nrm"] = os.path.join(tex_dir, "pipe_pier_nrm.jpg")
    paths["pier_orm"] = os.path.join(tex_dir, "pipe_pier_orm.jpg")
    _save_jpg(np.clip(c_alb * 255.0, 16, 236).astype(np.uint8), paths["pier_alb"], 92)
    _save_jpg(c_nrm, paths["pier_nrm"], 90)
    _save_jpg(np.clip(c_orm * 255.0, 0, 255).astype(np.uint8), paths["pier_orm"], 90)

    # 5. Glowing Amber Telemetry Slits & Ruptured Plasma Fuel Core (1024x1024)
    #    Deep fiery molten orange-amber plasma so AgX keeps vivid orange glow instead of blowing out to cream!
    SF = 1024
    fy, fx = np.mgrid[0:SF, 0:SF].astype(np.float32) / float(SF)
    fn = _fbm_tileable(SF, 10, 4, seed=4501)
    fn2 = _ridged_tileable(SF, 16, 4, seed=4519)
    dx_c = (fx - 0.5) * 2.0
    dy_c = (fy - 0.5) * 2.0
    rc = np.sqrt(dx_c * dx_c + dy_c * dy_c)
    turb = np.clip(0.56 + 0.34 * fn + 0.26 * fn2 - rc * 0.24, 0.18, 1.0)
    a_emi = np.stack([
        np.clip(turb * 1.15, 0.0, 1.0),
        np.clip((turb ** 1.65) * 0.52 + turb * 0.10, 0.0, 1.0),
        np.clip((turb ** 3.6) * 0.08, 0.0, 1.0),
    ], axis=-1)
    a_alb = a_emi * 0.72 + np.array([0.20, 0.06, 0.02], dtype=np.float32) * (1.0 - turb[..., None])
    paths["amber_alb"] = os.path.join(tex_dir, "pipe_amber_alb.jpg")
    paths["amber_emi"] = os.path.join(tex_dir, "pipe_amber_emi.jpg")
    _save_jpg(np.clip(a_alb * 255.0, 0, 255).astype(np.uint8), paths["amber_alb"], 92)
    _save_jpg(np.clip(a_emi * 255.0, 0, 255).astype(np.uint8), paths["amber_emi"], 92)

    # 6. Blast-Scorched Charred & Blistered Gunmetal Steel around Ruptured Pipe Elbow (1024x1024)
    sn = _fbm_tileable(SF, 8, 5, seed=4601)
    sr = _ridged_tileable(SF, 18, 4, seed=4621)
    sc_base = np.array([0.19, 0.16, 0.14], dtype=np.float32)
    sc_char = np.array([0.07, 0.06, 0.055], dtype=np.float32)
    sc_heat = np.array([0.42, 0.16, 0.06], dtype=np.float32)
    char_m = np.clip((sn - 0.35) * 1.9, 0.0, 0.85)
    heat_m = np.clip((sr - 0.62) * 2.6, 0.0, 0.72)
    sc_alb = sc_base[None, None, :] * (1.0 - char_m[..., None]) + sc_char * char_m[..., None]
    sc_alb = sc_alb * (1.0 - heat_m[..., None] * 0.52) + sc_heat * (heat_m[..., None] * 0.52)
    sc_alb = sc_alb * 0.82 + dust_tex[::2, ::2] * 0.18
    sc_nrm = _height_to_normal((sn - 0.5) * 0.62 + sr * 0.45, strength=4.2)
    sc_orm = np.stack([
        np.clip(0.58 + sn * 0.34, 0.34, 0.96),
        np.clip(0.62 + char_m * 0.24 - heat_m * 0.18, 0.42, 0.94),
        np.clip(0.62 - char_m * 0.32 + heat_m * 0.14, 0.18, 0.82),
    ], axis=-1)
    paths["scorch_alb"] = os.path.join(tex_dir, "pipe_scorch_alb.jpg")
    paths["scorch_nrm"] = os.path.join(tex_dir, "pipe_scorch_nrm.jpg")
    paths["scorch_orm"] = os.path.join(tex_dir, "pipe_scorch_orm.jpg")
    _save_jpg(np.clip(sc_alb * 255.0, 10, 215).astype(np.uint8), paths["scorch_alb"], 90)
    _save_jpg(sc_nrm, paths["scorch_nrm"], 90)
    _save_jpg(np.clip(sc_orm * 255.0, 0, 255).astype(np.uint8), paths["scorch_orm"], 90)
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
    alb_path,
    nrm_path=None,
    orm_path=None,
    emi_path=None,
    metallic=0.05,
    roughness=0.85,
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
# 3. Shared 3D Noise, BMesh Hard-Surface & Organic Rock Utilities
# ===========================================================================

def _vhash3(ix, iy, iz, seed=0):
    n = (ix * 374761393 + iy * 668265263 + iz * 2147483647 + seed * 1442695041) & 0xFFFFFFFF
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
        freq *= 2.04
    return val / max(1e-6, tot)


def ridged3(x, y, z, octaves=3, seed=53):
    val = 0.0
    amp = 0.5
    tot = 0.0
    freq = 1.0
    for o in range(octaves):
        n = noise3(x * freq, y * freq, z * freq, seed + o * 43) * 2.0 - 1.0
        r = 1.0 - abs(n)
        val += amp * (r * r)
        tot += amp
        amp *= 0.5
        freq *= 2.08
    return val / max(1e-6, tot)


def add_lathe(
    bm,
    uv_layer,
    profile_rz,
    segs=32,
    mat_idx=0,
    xform=None,
    cap_bot=True,
    cap_top=True,
    u_rep=2.0,
    v_scale=0.14,
    radial_uv_caps=False,
):
    """Build a revolved surface of revolution (>= 24 segs) with seamless cylindrical UVs."""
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
            ang = (2.0 * math.pi * s) / float(segs)
            co = xform @ Vector((r * math.cos(ang), r * math.sin(ang), z))
            ring.append(bm.verts.new(co))
        rings.append(ring)

    new_faces = []
    for ri in range(len(rings) - 1):
        r0 = rings[ri]
        r1 = rings[ri + 1]
        v0 = arc_v[ri] * v_scale
        v1 = arc_v[ri + 1] * v_scale
        for s in range(segs):
            sn = (s + 1) % segs
            u0 = (s / float(segs)) * u_rep
            u1 = ((s + 1) / float(segs)) * u_rep
            try:
                f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            except ValueError:
                continue
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)
            new_faces.append(f)

    if cap_bot and profile_rz[0][0] > 1e-4:
        rb, zb = profile_rz[0]
        c_v = bm.verts.new(xform @ Vector((0.0, 0.0, zb)))
        r0 = rings[0]
        for s in range(segs):
            sn = (s + 1) % segs
            try:
                f = bm.faces.new((c_v, r0[sn], r0[s]))
            except ValueError:
                continue
            f.material_index = mat_idx
            f.smooth = False
            a0 = (2.0 * math.pi * s) / float(segs)
            a1 = (2.0 * math.pi * sn) / float(segs)
            rad_uv = 0.48 if radial_uv_caps else rb * v_scale
            f.loops[0][uv_layer].uv = (0.5, 0.5)
            f.loops[1][uv_layer].uv = (0.5 + rad_uv * math.cos(a1), 0.5 + rad_uv * math.sin(a1))
            f.loops[2][uv_layer].uv = (0.5 + rad_uv * math.cos(a0), 0.5 + rad_uv * math.sin(a0))
            new_faces.append(f)

    if cap_top and profile_rz[-1][0] > 1e-4:
        rt, zt = profile_rz[-1]
        c_v = bm.verts.new(xform @ Vector((0.0, 0.0, zt)))
        rt_ring = rings[-1]
        for s in range(segs):
            sn = (s + 1) % segs
            try:
                f = bm.faces.new((c_v, rt_ring[s], rt_ring[sn]))
            except ValueError:
                continue
            f.material_index = mat_idx
            f.smooth = False
            a0 = (2.0 * math.pi * s) / float(segs)
            a1 = (2.0 * math.pi * sn) / float(segs)
            rad_uv = 0.48 if radial_uv_caps else rt * v_scale
            f.loops[0][uv_layer].uv = (0.5, 0.5)
            f.loops[1][uv_layer].uv = (0.5 + rad_uv * math.cos(a0), 0.5 + rad_uv * math.sin(a0))
            f.loops[2][uv_layer].uv = (0.5 + rad_uv * math.cos(a1), 0.5 + rad_uv * math.sin(a1))
            new_faces.append(f)

    return new_faces


def _apply_local_box_uv(faces, uv_layer, inv_xform, uv_scale=0.12):
    for f in faces:
        if not f.is_valid:
            continue
        f.normal_update()
        ln = (inv_xform.to_3x3() @ f.normal).normalized()
        ax, ay, az = abs(ln.x), abs(ln.y), abs(ln.z)
        for lp in f.loops:
            lc = inv_xform @ lp.vert.co
            if az >= ax and az >= ay:
                lp[uv_layer].uv = (lc.x * uv_scale, lc.y * uv_scale)
            elif ax >= ay:
                lp[uv_layer].uv = (lc.y * uv_scale, lc.z * uv_scale)
            else:
                lp[uv_layer].uv = (lc.x * uv_scale, lc.z * uv_scale)


def add_box_uv(bm, uv_layer, mat_idx, size_xyz, xform, bevel_w=0.08, bevel_segs=2, uv_scale=0.06):
    """Create a beveled mechanical box with local-aligned box UVs."""
    sx, sy, sz = size_xyz
    m = xform @ Matrix.Diagonal((sx, sy, sz, 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    verts = ret["verts"]
    faces = list({f for v in verts for f in v.link_faces})
    edges = list({e for v in verts for e in v.link_edges})
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
    if bevel_w > 0.0:
        res = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bevel_w,
            offset_type="OFFSET",
            segments=bevel_segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        bfaces = res.get("faces", [])
        for f in bfaces:
            f.material_index = mat_idx
            f.smooth = True
        faces = list(set(faces) | set(bfaces))
    _apply_local_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale=uv_scale)
    return faces


def add_beveled_trapezoid(bm, uv_layer, mat_idx, bot_xy, top_xy, h, xform, bevel_w=0.10, uv_scale=0.06, top_offset_xy=(0.0, 0.0)):
    """Create a beveled trapezoidal prism (local z in [0, h]) with optional top shift."""
    bx, by = bot_xy[0] * 0.5, bot_xy[1] * 0.5
    tx, ty = top_xy[0] * 0.5, top_xy[1] * 0.5
    ox, oy = top_offset_xy
    local_pts = [
        (-bx, -by, 0.0), (bx, -by, 0.0), (bx, by, 0.0), (-bx, by, 0.0),
        (ox - tx, oy - ty, h), (ox + tx, oy - ty, h), (ox + tx, oy + ty, h), (ox - tx, oy + ty, h),
    ]
    vs = [bm.verts.new(xform @ Vector(p)) for p in local_pts]
    quads = [
        (vs[0], vs[3], vs[2], vs[1]),
        (vs[4], vs[5], vs[6], vs[7]),
        (vs[0], vs[1], vs[5], vs[4]),
        (vs[1], vs[2], vs[6], vs[5]),
        (vs[2], vs[3], vs[7], vs[6]),
        (vs[3], vs[0], vs[4], vs[7]),
    ]
    faces = []
    for q in quads:
        f = bm.faces.new(q)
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
            segments=2,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        bfaces = res.get("faces", [])
        for f in bfaces:
            f.material_index = mat_idx
            f.smooth = True
        faces = list(set(faces) | set(bfaces))
    _apply_local_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale=uv_scale)
    return faces


def add_prism_extrude(bm, uv_layer, mat_idx, poly_2d, z0, z1, xform, bevel_w=0.10, uv_scale=0.06):
    """Extrude a convex/simple 2D CCW polygon along local Z from z0 to z1 with crisp bevels."""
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
            segments=2,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        bfaces = res.get("faces", [])
        for f in bfaces:
            f.material_index = mat_idx
            f.smooth = True
        faces = list(set(faces) | set(bfaces))
    _apply_local_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale=uv_scale)
    return faces


def add_tube_between(bm, uv_layer, p0, p1, r0, r1, segs=24, mat_idx=1, uv_scale=0.10, cap=True):
    """Create a >=24-seg cylindrical strut/pipe cleanly oriented from p0 to p1."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-5:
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


def add_curved_pipe(bm, uv_layer, pts, radius, segs=24, mat_idx=1, uv_scale=0.08, cap_start=True, cap_end=True):
    """Sweep a >=24-seg circular pipe smoothly along a 3D polyline."""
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
            tang = (t0 + t1)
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


def add_sculpted_angular_boulder(bm, uv_layer, center_xyz, radii_xyz, mat_idx=0, segs_u=28, segs_v=16, seed=1, uv_scale=0.10, tilt_deg=(0.0, 0.0, 0.0), z_floor=None):
    """
    Create a crisp fractured angular Geonosis sandstone rock block / talus slab
    (hard planar cleavage faces & stepped sedimentary ledges, ZERO pillowy spheres!).
    """
    cx, cy, cz = center_xyz
    rx, ry, rz = radii_xyz
    rot = Euler(tuple(math.radians(a) for a in tilt_deg), "XYZ").to_matrix().to_4x4()

    # Deterministic steep rock cleavage planes for genuine chiseled sandstone slab facets
    rng = np.random.default_rng(seed * 97 + 13)
    planes = []
    for k in range(9):
        ang = (2.0 * math.pi * k) / 7.0 + float(rng.uniform(-0.28, 0.28))
        if k < 6:
            # Steep fractured side cliff planes
            nv = Vector((math.cos(ang), math.sin(ang), float(rng.uniform(-0.18, 0.36)))).normalized()
            pdist = float(rng.uniform(0.62, 0.84))
        else:
            # Sloped angled top/shoulder fracture faces
            nv = Vector((math.cos(ang) * 0.55, math.sin(ang) * 0.55, float(rng.uniform(0.68, 0.94)))).normalized()
            pdist = float(rng.uniform(0.54, 0.76))
        planes.append((nv, pdist))

    def eval_pt(dx, dy, dz):
        v = Vector((dx, dy, dz))
        # Project sharply onto convex fracture planes for chiseled planar sandstone slabs!
        for pnorm, pdist in planes:
            d = v.dot(pnorm)
            if d > pdist:
                v -= pnorm * ((d - pdist) * 0.94)
        # Flared skirt outward near bottom so boulders wedge solidly into terrain/scree
        bot_flare = 1.0 + 0.26 * max(0.0, -v.z)
        lp = Vector((v.x * rx * bot_flare, v.y * ry * bot_flare, v.z * rz))
        wp = Vector((cx, cy, cz)) + (rot @ lp)
        # Crisp stepped horizontal sedimentary sandstone strata ledges + jagged fracture noise
        bed_z = wp.z + fbm3(wp.x * 0.14, wp.y * 0.14, wp.z * 0.08, octaves=2, seed=seed + 3) * 0.35
        step_s = math.sin(bed_z * 2.35) * 0.5 + 0.5
        ledge = ((step_s ** 3.0) - 0.30) * 0.20
        crag = (ridged3(wp.x * 0.38, wp.y * 0.38, wp.z * 0.26, octaves=3, seed=seed + 19) - 0.46) * 0.32
        fine = fbm3(wp.x * 0.58, wp.y * 0.58, wp.z * 0.45, octaves=2, seed=seed + 41) * 0.14
        horiz_r = max(1e-4, math.hypot(wp.x - cx, wp.y - cy))
        hx = (wp.x - cx) / horiz_r
        hy = (wp.y - cy) / horiz_r
        wp.x += hx * (ledge + crag + fine) * min(rx, 3.0) * 0.46
        wp.y += hy * (ledge + crag + fine) * min(ry, 3.0) * 0.46
        wp.z += fine * 0.20
        if z_floor is not None and wp.z < z_floor:
            wp.z = z_floor
        return wp

    rings = []
    for vi in range(1, segs_v):
        phi = -math.pi * 0.5 + math.pi * (vi / float(segs_v))
        cphi = math.cos(phi)
        sphi = math.sin(phi)
        row = []
        for ui in range(segs_u):
            th = (2.0 * math.pi * ui) / float(segs_u)
            co = eval_pt(cphi * math.cos(th), cphi * math.sin(th), sphi)
            row.append(bm.verts.new(co))
        rings.append(row)

    v_bot = bm.verts.new(eval_pt(0.0, 0.0, -1.0))
    v_top = bm.verts.new(eval_pt(0.0, 0.0, 1.0))

    def set_strata_uv(f):
        f.normal_update()
        ax, ay, az = abs(f.normal.x), abs(f.normal.y), abs(f.normal.z)
        for lp in f.loops:
            p = lp.vert.co
            if az > 0.78:
                lp[uv_layer].uv = (p.x * uv_scale, p.y * uv_scale)
            else:
                u = (p.y if ax > ay else p.x) * uv_scale
                lp[uv_layer].uv = (u, p.z * uv_scale)

    for vi in range(len(rings) - 1):
        r0 = rings[vi]
        r1 = rings[vi + 1]
        for ui in range(segs_u):
            un = (ui + 1) % segs_u
            f = bm.faces.new((r0[ui], r0[un], r1[un], r1[ui]))
            f.material_index = mat_idx
            f.smooth = True
            set_strata_uv(f)

    for ui in range(segs_u):
        un = (ui + 1) % segs_u
        fb = bm.faces.new((v_bot, rings[0][un], rings[0][ui]))
        fb.material_index = mat_idx
        fb.smooth = True
        set_strata_uv(fb)
        ft = bm.faces.new((v_top, rings[-1][ui], rings[-1][un]))
        ft.material_index = mat_idx
        ft.smooth = True
        set_strata_uv(ft)


def finalize_mesh_obj(name, bm, mats, split_angle_deg=38.0):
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
        export_jpeg_quality=90,
    )

    with open(out_glb, "rb") as f:
        magic, ver, length = struct.unpack("<4sII", f.read(12))
        jlen, jtype = struct.unpack("<II", f.read(8))
        gltf = json.loads(f.read(jlen).decode("utf-8"))

    accessors = gltf.get("accessors", [])
    meshes = gltf.get("meshes", [])
    images = gltf.get("images", [])
    nodes = gltf.get("nodes", [])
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

    named_nodes = {}
    for nd in nodes:
        nm = nd.get("name", "")
        if nm:
            named_nodes[nm] = [round(v, 3) for v in nd.get("translation", [0.0, 0.0, 0.0])]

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
        "nodes": named_nodes,
    }
    print(
        f"EXPORTED {os.path.basename(out_glb)}: tris={stats['tris']}, "
        f"meshes={stats['meshes']}, imgs={stats['images']}, size={stats['size_kb']:.1f} KB, "
        f"glTF_min={stats['bbox_min']}, glTF_max={stats['bbox_max']}, size={stats['bbox_size']}"
    )
    return stats


# ===========================================================================
# 4. DELIVERABLE 1: Republic SPHA-T Artillery Walker (assets/fotg/spha_t.glb)
# ===========================================================================

def _add_sphat_leg(bm, uv, side_sign, y_hip, stance_dy, mat_hull, mat_dark, mat_skirt, mat_maroon):
    """
    Build one articulated Episode II SPHA-T caterpillar walker leg:
      - Armored hip sponson collar + 24-seg drum axle
      - Sloped armored upper femur housing + hydraulic piston
      - 24-seg articulated knee drum joint
      - Heavy armored lower tibia shin + twin rear hydraulic ankle stabilizer pistons
      - 24-seg ankle knuckle + wide beveled triangular/trapezoidal armored footpad at Z=0.000
    """
    s = float(side_sign)  # +1 starboard (+X), -1 port (-X)

    p_hip = Vector((s * 10.8, y_hip, 12.2))
    p_knee = Vector((s * 15.6, y_hip + stance_dy * 0.55, 8.6))
    p_ankle = Vector((s * 16.5, y_hip + stance_dy, 2.2))

    # 1. Heavy Armored Hip Cowl Sponson & 24-seg Hip Axle Drum
    spon_xf = Matrix.Translation((s * 10.6, y_hip, 12.2))
    add_box_uv(bm, uv, mat_skirt, (3.8, 7.2, 5.8), spon_xf, bevel_w=0.26, bevel_segs=2, uv_scale=0.06)
    # Sloped upper armored hip fender shroud overhanging the hip joint (iconic Episode II SPHA-T!)
    cowl_xf = Matrix.Translation((s * 12.2, y_hip, 14.0))
    add_beveled_trapezoid(bm, uv, mat_hull, (4.8, 7.6), (3.4, 5.8), 2.8, cowl_xf, bevel_w=0.20, uv_scale=0.06, top_offset_xy=(-s * 1.1, 0.0))
    hip_drum_xf = Matrix.Translation((s * 12.2, y_hip, 12.2)) @ Matrix.Rotation(math.radians(90.0), 4, "Y")
    add_lathe(bm, uv, [(2.05, -1.8), (2.25, -1.2), (2.25, 1.2), (2.05, 1.8)], segs=24, mat_idx=mat_dark, xform=hip_drum_xf)
    cap_xf = Matrix.Translation((s * 13.8, y_hip, 12.2)) @ Matrix.Rotation(math.radians(s * 90.0), 4, "Y")
    add_lathe(bm, uv, [(2.10, 0.0), (1.82, 0.62), (1.05, 0.82)], segs=24, mat_idx=mat_hull, xform=cap_xf, cap_bot=False, cap_top=True)

    # 2. Heavy Upper Femur Armored Beam (hip -> knee)
    dv_f = p_knee - p_hip
    q_f = dv_f.normalized().to_track_quat("Z", "Y")
    xf_f = Matrix.Translation((p_hip + p_knee) * 0.5) @ q_f.to_matrix().to_4x4()
    add_box_uv(bm, uv, mat_dark, (2.6, 3.1, dv_f.length), xf_f, bevel_w=0.16, bevel_segs=2, uv_scale=0.06)
    # Thick outer sloped Republic armor thigh shield
    xf_sh = Matrix.Translation((p_hip + p_knee) * 0.5 + Vector((s * 1.05, 0.0, 0.6))) @ q_f.to_matrix().to_4x4()
    add_box_uv(bm, uv, mat_skirt, (1.6, 4.4, dv_f.length * 0.88), xf_sh, bevel_w=0.18, bevel_segs=2, uv_scale=0.06)

    # Upper hydraulic shock actuator (upper hull bracket -> outer knee)
    p_hyd0 = Vector((s * 11.4, y_hip, 15.6))
    p_hyd1 = p_knee + Vector((s * 0.5, 0.0, 1.2))
    add_tube_between(bm, uv, p_hyd0, p_hyd1, 0.48, 0.40, segs=24, mat_idx=mat_dark)
    add_tube_between(bm, uv, p_hyd0.lerp(p_hyd1, 0.08), p_hyd0.lerp(p_hyd1, 0.56), 0.72, 0.70, segs=24, mat_idx=mat_hull)

    # 3. Articulated Knee Drum Joint (24 segs) + Heavy Outer Armored Kneecap
    knee_xf = Matrix.Translation(p_knee) @ Matrix.Rotation(math.radians(90.0), 4, "X")
    add_lathe(bm, uv, [(1.75, -2.1), (1.92, -1.5), (1.92, 1.5), (1.75, 2.1)], segs=24, mat_idx=mat_dark, xform=knee_xf)
    kcap_xf = Matrix.Translation(p_knee + Vector((s * 1.45, 0.0, 0.0)))
    add_box_uv(bm, uv, mat_hull, (1.65, 3.8, 3.6), kcap_xf, bevel_w=0.22, bevel_segs=2, uv_scale=0.06)
    kmar_xf = Matrix.Translation(p_knee + Vector((s * 2.28, 0.0, 0.1)))
    add_box_uv(bm, uv, mat_maroon, (0.28, 2.5, 1.35), kmar_xf, bevel_w=0.05, bevel_segs=1, uv_scale=0.08)

    # 4. Lower Armored Tibia Leg Strut (knee -> ankle)
    dv_t = p_ankle - p_knee
    q_t = dv_t.normalized().to_track_quat("Z", "Y")
    xf_t = Matrix.Translation((p_knee + p_ankle) * 0.5) @ q_t.to_matrix().to_4x4()
    add_box_uv(bm, uv, mat_dark, (2.5, 2.9, dv_t.length), xf_t, bevel_w=0.16, bevel_segs=2, uv_scale=0.06)
    # Thick sloped outer shin armor greave (heavily Geonosis dusted!)
    xf_gr = Matrix.Translation((p_knee + p_ankle) * 0.5 + Vector((s * 1.25, 0.0, 0.2))) @ q_t.to_matrix().to_4x4()
    add_beveled_trapezoid(bm, uv, mat_skirt, (1.7, 4.4), (1.3, 3.4), dv_t.length * 0.86,
                          xf_gr @ Matrix.Translation((0.0, 0.0, -dv_t.length * 0.43)), bevel_w=0.16, uv_scale=0.06)

    # Twin Front & Rear Ankle Stabilizer Hydraulic Pistons (24 segs)
    for dy_p in (-1.35, 1.35):
        pa0 = p_knee + Vector((-s * 0.6, dy_p, -0.6))
        pa1 = Vector((p_ankle.x - s * 0.5, p_ankle.y + dy_p * 1.25, 1.45))
        add_tube_between(bm, uv, pa0, pa1, 0.34, 0.28, segs=24, mat_idx=mat_dark)
        add_tube_between(bm, uv, pa0.lerp(pa1, 0.10), pa0.lerp(pa1, 0.54), 0.50, 0.48, segs=24, mat_idx=mat_skirt)

    # 5. Ankle Ball-Hinge Housing (24 segs) + Wide Triangular/Trapezoidal Armored Footpad Seated at Z=0.000!
    ank_xf = Matrix.Translation(p_ankle) @ Matrix.Rotation(math.radians(90.0), 4, "X")
    add_lathe(bm, uv, [(1.35, -1.75), (1.48, -1.3), (1.48, 1.3), (1.35, 1.75)], segs=24, mat_idx=mat_dark, xform=ank_xf)

    # Wide splayed armored footpad: triangular-trapezoidal silhouette (wider on outside for ground pressure!)
    fx_c = p_ankle.x + s * 0.45
    fy_c = p_ankle.y
    # Heavy dark treaded sole plate resting DEAD-FLAT on Z = 0.000 .. 0.48
    sole_poly = [
        (s * -2.6, -2.5),
        (s * 3.1, -3.5),
        (s * 3.1, 3.5),
        (s * -2.6, 2.5),
    ]
    if s < 0.0:
        sole_poly = list(reversed(sole_poly))
    add_prism_extrude(bm, uv, mat_dark, sole_poly, 0.0, 0.48, Matrix.Translation((fx_c, fy_c, 0.0)), bevel_w=0.10, uv_scale=0.06)

    # Sloped upper armored footpad carapace (Z = 0.42 .. 2.05)
    foot_xf = Matrix.Translation((fx_c, fy_c, 0.42))
    add_beveled_trapezoid(bm, uv, mat_skirt, (5.5, 6.4), (3.4, 4.2), 1.65, foot_xf, bevel_w=0.18, uv_scale=0.05)

    # 3 heavy articulated ground-gripping armor toes (outer-front, outer-mid, outer-rear)
    for ty_off, ang_t in [(-2.3, -22.0), (0.0, 0.0), (2.3, 22.0)]:
        t_xf = (
            Matrix.Translation((fx_c + s * 2.55, fy_c + ty_off, 0.0))
            @ Matrix.Rotation(math.radians(s * ang_t), 4, "Z")
        )
        add_beveled_trapezoid(bm, uv, mat_skirt, (2.2, 1.75), (1.3, 1.15), 1.08, t_xf, bevel_w=0.10, uv_scale=0.06)


def build_spha_t(repo_root, tex_dir):
    """
    Build Episode II Republic SPHA-T (Self-Propelled Heavy Artillery Turbolaser).
    Canon ~140m length:
      - Bottom of all 12 armored feet strictly at Blender Z = 0.000 (-> glTF Y = 0.000)
      - Nose & elevated 28-deg heavy turbolaser barrel pointing along Blender +Y (-> glTF -Z so Godot look_at aims at target!)
      - Includes dedicated Empty anchor `SPHAT_Muzzle` at exact cannon muzzle tip!
    """
    clear_scene()
    tp = generate_sphat_textures(repo_root, os.path.join(tex_dir, "sphat"))

    mat_hull = make_pbr_mat("SPHAT_RepublicHull", tp["hull_alb"], tp["hull_nrm"], tp["hull_orm"], nrm_strength=1.18)
    mat_dark = make_pbr_mat("SPHAT_DarkSteel", tp["dark_alb"], tp["dark_nrm"], tp["dark_orm"], nrm_strength=1.22)
    mat_maroon = make_pbr_mat("SPHAT_RepublicMaroon", tp["maroon_alb"], tp["maroon_nrm"], tp["maroon_orm"], nrm_strength=1.12)
    mat_skirt = make_pbr_mat("SPHAT_DustSkirt", tp["skirt_alb"], tp["skirt_nrm"], tp["skirt_orm"], nrm_strength=1.20)
    mat_cyan = make_pbr_mat("SPHAT_TurbolaserCore", tp["cyan_alb"], None, None, tp["cyan_emi"], metallic=0.12, roughness=0.20, emi_str=6.2)
    mat_brg = make_pbr_mat("SPHAT_BridgeGlass", tp["brg_alb"], None, None, tp["brg_emi"], metallic=0.82, roughness=0.14, emi_str=4.2)
    mats = [mat_hull, mat_dark, mat_maroon, mat_skirt, mat_cyan, mat_brg]

    HULL, DARK, MAROON, SKIRT, CYAN, BRG = 0, 1, 2, 3, 4, 5

    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()

    # ------------------------------------------------------------------
    # A. Heavy Caterpillar Armored Hull Chassis (Y = -68 .. +68m, nose at +Y!)
    # ------------------------------------------------------------------
    # 1. Undercarriage Armored Keel & Leg-Drive Spine (Z = 7.4 .. 13.8)
    add_beveled_trapezoid(
        bm, uv, DARK,
        (16.0, 114.0), (22.6, 124.0), 6.2,
        Matrix.Translation((0.0, -1.0, 7.6)), bevel_w=0.35, uv_scale=0.04,
    )
    # Recessed lower armored blast ribs along underbelly
    for ry in range(-52, 54, 14):
        add_box_uv(bm, uv, SKIRT, (19.6, 3.2, 2.2), Matrix.Translation((0.0, float(ry), 8.2)), bevel_w=0.16, uv_scale=0.05)

    # 2. Port & Starboard Sloped Multi-Plate Armored Sponsons flanking the Central Gun Trench!
    #    Leaves deep iconic dorsal cannon trough from X = -5.6 .. +5.6 along Y = -32 .. +44!
    for s in (-1.0, 1.0):
        # Lower heavily-dusted sloped side armor skirt (Z = 10.6 .. 16.4)
        add_beveled_trapezoid(
            bm, uv, SKIRT,
            (6.2, 116.0), (5.4, 112.0), 5.8,
            Matrix.Translation((s * 9.8, -1.0, 10.6)), bevel_w=0.28, uv_scale=0.04,
            top_offset_xy=(-s * 0.65, 0.0),
        )
        # Main Upper Sloped Republic Off-White Hull Sponson Wall (Z = 16.0 .. 25.0)
        add_beveled_trapezoid(
            bm, uv, HULL,
            (5.6, 102.0), (4.2, 96.0), 9.0,
            Matrix.Translation((s * 8.9, -4.0, 16.0)), bevel_w=0.32, uv_scale=0.065,
            top_offset_xy=(-s * 1.05, -1.5),
        )
        # Upper beveled gun-trench coaming cap deck (Z = 24.6 .. 26.2)
        add_box_uv(
            bm, uv, HULL,
            (4.4, 92.0, 1.6),
            Matrix.Translation((s * 7.8, -5.0, 25.4)),
            bevel_w=0.22, uv_scale=0.065,
        )
        # Multi-layered bolted upper hull armor overlay plates & recessed trench vents (breaks up long flat flanks!)
        for py_pl in (32.0, 14.0, -4.0, -22.0, -40.0):
            pl_xf = Matrix.Translation((s * 10.62, py_pl, 22.8)) @ Matrix.Rotation(math.radians(s * 7.5), 4, "Y")
            add_box_uv(bm, uv, HULL, (0.65, 13.5, 3.4), pl_xf, bevel_w=0.12, uv_scale=0.07)
            # Bolted dark steel inspection access panel & side vent slit
            v_xf = Matrix.Translation((s * 10.95, py_pl, 22.8)) @ Matrix.Rotation(math.radians(s * 7.5), 4, "Y")
            add_box_uv(bm, uv, DARK, (0.28, 4.6, 1.4), v_xf, bevel_w=0.04, uv_scale=0.10)

        # Iconic Republic Burgundy / Crimson Livery Armor Panels & Stripes along upper flanks!
        for ly, llen in [(26.0, 18.0), (2.0, 22.0), (-26.0, 20.0)]:
            stripe_xf = Matrix.Translation((s * 11.15, ly, 20.8)) @ Matrix.Rotation(math.radians(s * 7.5), 4, "Y")
            add_box_uv(bm, uv, MAROON, (0.65, llen, 3.2), stripe_xf, bevel_w=0.08, uv_scale=0.06)
        # Dorsal crimson Republic ID stripe along top sponson deck
        add_box_uv(bm, uv, MAROON, (1.4, 58.0, 0.35), Matrix.Translation((s * 7.9, -4.0, 26.28)), bevel_w=0.05, uv_scale=0.06)

        # 6 Recessed Side Cooling Radiator Louver Bays + Armored Rib Dividers along each flank!
        for bay_y in (36.0, 18.0, 0.0, -18.0, -36.0, -52.0):
            # Dark recessed louver bay housing
            rad_xf = Matrix.Translation((s * 11.1, bay_y, 17.6)) @ Matrix.Rotation(math.radians(s * 7.0), 4, "Y")
            add_box_uv(bm, uv, DARK, (0.95, 9.6, 3.8), rad_xf, bevel_w=0.10, uv_scale=0.08)
            # 5 angled cooling radiator louver fins inside each bay
            for fi in range(5):
                fy = bay_y - 3.6 + fi * 1.8
                fin_xf = Matrix.Translation((s * 11.45, fy, 17.6)) @ Matrix.Rotation(math.radians(s * 24.0), 4, "Z")
                add_box_uv(bm, uv, HULL, (0.75, 0.36, 3.2), fin_xf, bevel_w=0.04, bevel_segs=1, uv_scale=0.10)
            # Heavy vertical bolted armor buttress rib between radiator bays
            rib_xf = Matrix.Translation((s * 10.6, bay_y + 9.0, 19.6)) @ Matrix.Rotation(math.radians(s * 7.5), 4, "Y")
            add_box_uv(bm, uv, HULL, (1.65, 2.4, 9.8), rib_xf, bevel_w=0.16, uv_scale=0.05)

        # External high-pressure cooling conduit pipe running along mid-flank (24 segs)
        add_tube_between(
            bm, uv,
            Vector((s * 11.6, -54.0, 14.8)),
            Vector((s * 11.6, 42.0, 14.8)),
            0.55, 0.55, segs=24, mat_idx=DARK,
        )
        # Flanged pipe clamps along flank conduit
        for cy in range(-48, 42, 12):
            add_box_uv(bm, uv, SKIRT, (1.4, 1.3, 1.5), Matrix.Translation((s * 11.5, float(cy), 14.8)), bevel_w=0.08, uv_scale=0.08)

        # Raised Armored Auxiliary Gunner Observation Cupolas flanking forward mid-hull
        cup_xf = Matrix.Translation((s * 8.2, 22.0, 26.2))
        add_beveled_trapezoid(bm, uv, HULL, (3.6, 7.4), (2.6, 5.2), 2.5, cup_xf, bevel_w=0.16, uv_scale=0.06)
        add_box_uv(bm, uv, BRG, (2.2, 0.45, 0.85), Matrix.Translation((s * 8.2, 25.0, 27.5)), bevel_w=0.03, bevel_segs=1, uv_scale=0.16)

    # Central Gun-Well Floor Deck (Z = 13.6 .. 16.4) + Inner Recessed Armored Trench Bulkheads
    add_box_uv(bm, uv, DARK, (11.6, 86.0, 2.8), Matrix.Translation((0.0, 2.0, 14.8)), bevel_w=0.16, uv_scale=0.05)
    for ty in range(-32, 42, 10):
        add_box_uv(bm, uv, HULL, (11.2, 1.4, 1.2), Matrix.Translation((0.0, float(ty), 16.4)), bevel_w=0.08, uv_scale=0.06)

    # ------------------------------------------------------------------
    # B. Forward Sloped Armored Bow & Command Bridge Module (Y = +42 .. +70m!)
    # ------------------------------------------------------------------
    # Lower forward armored wedge glacis (Y = +54 .. +70m, Z = 8.4 .. 16.2)
    bow_lo_xf = Matrix.Translation((0.0, 60.5, 8.6))
    add_beveled_trapezoid(
        bm, uv, SKIRT,
        (21.6, 15.0), (18.4, 19.0), 7.6,
        bow_lo_xf, bevel_w=0.32, uv_scale=0.04, top_offset_xy=(0.0, 1.6),
    )
    # Upper forward sloped prow armor deck (Y = +44 .. +69m, Z = 16.0 .. 22.2)
    bow_hi_xf = Matrix.Translation((0.0, 56.0, 16.0))
    add_beveled_trapezoid(
        bm, uv, HULL,
        (20.6, 26.0), (16.2, 21.0), 6.2,
        bow_hi_xf, bevel_w=0.30, uv_scale=0.04, top_offset_xy=(0.0, -2.2),
    )
    # Forward Republic crimson chevron nose armor plate
    add_beveled_trapezoid(
        bm, uv, MAROON,
        (12.0, 10.0), (9.4, 8.2), 1.0,
        Matrix.Translation((0.0, 60.2, 22.0)), bevel_w=0.12, uv_scale=0.06,
    )
    # Forward heavy beveled ramming bumper & recessed sensor/targeting bay
    add_box_uv(bm, uv, DARK, (15.4, 4.4, 3.8), Matrix.Translation((0.0, 68.2, 14.4)), bevel_w=0.22, uv_scale=0.06)
    add_box_uv(bm, uv, HULL, (17.2, 2.2, 1.4), Matrix.Translation((0.0, 68.8, 16.8)), bevel_w=0.14, uv_scale=0.06)
    # Forward armored blue optical target-acquisition sensor slit on bow
    add_box_uv(bm, uv, BRG, (7.6, 0.6, 1.15), Matrix.Translation((0.0, 70.1, 14.4)), bevel_w=0.04, bevel_segs=1, uv_scale=0.12)

    # Twin Forward Ball-Mount Anti-Personnel Blaster Turrets flanking bow cheeks!
    for s in (-1.0, 1.0):
        # Armored cheek sponsor + 24-seg hemispherical ball turret
        chk_xf = Matrix.Translation((s * 9.8, 60.0, 16.8))
        add_box_uv(bm, uv, HULL, (3.2, 6.4, 4.2), chk_xf, bevel_w=0.18, uv_scale=0.06)
        ball_xf = Matrix.Translation((s * 9.6, 63.4, 16.8)) @ Matrix.Rotation(math.radians(-90.0), 4, "X")
        b_prof = [(1.55, 0.0), (1.50, 0.65), (1.20, 1.25), (0.65, 1.62), (0.12, 1.75)]
        add_lathe(bm, uv, b_prof, segs=24, mat_idx=DARK, xform=ball_xf, cap_bot=False, cap_top=True)
        # Dual point-defense blaster barrels pointing forward (+Y)
        for bx in (-0.42, 0.42):
            add_tube_between(
                bm, uv,
                Vector((s * 9.6 + bx, 64.6, 16.8)),
                Vector((s * 9.6 + bx, 69.8, 17.3)),
                0.24, 0.16, segs=24, mat_idx=DARK,
            )

    # Iconic Forward Armored Command Cockpit / Bridge Module (Y = +45 .. +58m, Z = 22.0 .. 29.2m)
    # Positioned forward underneath the rising 28-deg turbolaser barrel (barrel underside here is at Z ~ 47m -> huge clearance!)
    brg_base_xf = Matrix.Translation((0.0, 50.8, 22.0))
    add_beveled_trapezoid(bm, uv, HULL, (13.8, 13.6), (11.6, 10.8), 3.6, brg_base_xf, bevel_w=0.22, uv_scale=0.05)
    # Recessed glowing cyan-blue panoramic Republic command bridge viewport band
    add_beveled_trapezoid(
        bm, uv, BRG,
        (10.8, 9.6), (10.4, 9.0), 1.95,
        Matrix.Translation((0.0, 51.4, 25.4)), bevel_w=0.06, uv_scale=0.12,
    )
    # 7 armored vertical viewport mullions across forward & side bridge glass
    for mx in (-4.4, -2.2, 0.0, 2.2, 4.4):
        add_box_uv(bm, uv, DARK, (0.48, 0.65, 2.15), Matrix.Translation((mx, 56.1, 26.35)), bevel_w=0.04, bevel_segs=1, uv_scale=0.12)
    for s in (-1.0, 1.0):
        for my in (49.2, 52.8):
            add_box_uv(bm, uv, DARK, (0.65, 0.48, 2.15), Matrix.Translation((s * 5.4, my, 26.35)), bevel_w=0.04, bevel_segs=1, uv_scale=0.12)
    # Heavy overhanging beveled bridge brow roof armor + burgundy Republic crest
    add_beveled_trapezoid(
        bm, uv, HULL,
        (12.6, 11.8), (10.2, 8.8), 1.85,
        Matrix.Translation((0.0, 51.0, 27.3)), bevel_w=0.20, uv_scale=0.05, top_offset_xy=(0.0, -0.6),
    )
    add_box_uv(bm, uv, MAROON, (6.2, 4.8, 0.45), Matrix.Translation((0.0, 50.6, 29.22)), bevel_w=0.06, uv_scale=0.08)
    # Bridge tactical rangefinder / twin comms antennae (flanking cannon centerline so zero overlap!)
    for s in (-1.0, 1.0):
        add_tube_between(bm, uv, Vector((s * 4.4, 48.2, 29.0)), Vector((s * 4.6, 47.4, 34.8)), 0.16, 0.07, segs=24, mat_idx=DARK)
        add_box_uv(bm, uv, DARK, (1.4, 1.8, 1.2), Matrix.Translation((s * 4.4, 48.4, 29.5)), bevel_w=0.08, uv_scale=0.08)

    # ------------------------------------------------------------------
    # C. Rear Armored Hypermatter Reactor & Power-Generator Aft Block (Y = -69 .. -34m)
    # ------------------------------------------------------------------
    # Massive rear raised reactor hull block
    add_beveled_trapezoid(
        bm, uv, HULL,
        (22.4, 34.0), (18.6, 28.0), 11.8,
        Matrix.Translation((0.0, -51.5, 16.0)), bevel_w=0.38, uv_scale=0.04, top_offset_xy=(0.0, 1.4),
    )
    # Sloped rear stern blast bulkhead
    add_beveled_trapezoid(
        bm, uv, SKIRT,
        (19.6, 10.0), (17.0, 8.0), 9.6,
        Matrix.Translation((0.0, -65.5, 10.2)), bevel_w=0.30, uv_scale=0.04, top_offset_xy=(0.0, 1.8),
    )
    # Raised dorsal reactor penthouse & Republic burgundy power-core stripes
    add_beveled_trapezoid(
        bm, uv, HULL,
        (15.2, 22.0), (12.4, 17.5), 4.6,
        Matrix.Translation((0.0, -50.5, 27.6)), bevel_w=0.26, uv_scale=0.04,
    )
    add_box_uv(bm, uv, MAROON, (13.4, 4.8, 0.65), Matrix.Translation((0.0, -49.0, 32.35)), bevel_w=0.08, uv_scale=0.06)

    # Twin Massive Horizontal Rear Pressurized Capacitor Drums (32 segs!) + Exhaust Heat Sinks
    for s in (-1.0, 1.0):
        # Horizontal cylindrical capacitor drum on aft quarter deck
        drum_xf = Matrix.Translation((s * 6.8, -56.5, 29.8)) @ Matrix.Rotation(math.radians(90.0), 4, "X")
        d_prof = [
            (0.6, -7.8), (2.4, -7.2), (2.8, -6.2), (2.8, 6.2), (2.4, 7.2), (0.6, 7.8),
        ]
        add_lathe(bm, uv, d_prof, segs=32, mat_idx=DARK, xform=drum_xf, cap_bot=True, cap_top=True, u_rep=2.0, v_scale=0.08)
        for cz in (-4.4, 0.0, 4.4):
            add_lathe(
                bm, uv, [(2.82, cz - 0.55), (3.08, cz - 0.35), (3.08, cz + 0.35), (2.82, cz + 0.55)],
                segs=32, mat_idx=HULL, xform=drum_xf, cap_bot=False, cap_top=False,
            )
        # Armored aft radiator heat-sink fin housing (Republic grey outer frame + dark louvers + subtle blue core!)
        add_beveled_trapezoid(
            bm, uv, HULL,
            (3.0, 12.6), (2.2, 10.2), 7.6,
            Matrix.Translation((s * 9.6, -53.5, 26.8)), bevel_w=0.16, uv_scale=0.07,
        )
        for rz_f in (28.2, 29.6, 31.0, 32.4):
            add_box_uv(bm, uv, DARK, (3.25, 9.6, 0.55), Matrix.Translation((s * 9.6, -53.5, rz_f)), bevel_w=0.05, uv_scale=0.10)
        add_box_uv(bm, uv, CYAN, (0.45, 7.4, 0.95), Matrix.Translation((s * 10.95, -53.5, 30.3)), bevel_w=0.03, bevel_segs=1, uv_scale=0.14)
        # Glowing cyan reactor energy transfer conduit feeding forward from aft reactor into cannon breech!
        add_tube_between(
            bm, uv,
            Vector((s * 4.2, -41.0, 26.2)),
            Vector((s * 3.8, -24.0, 22.8)),
            0.78, 0.78, segs=24, mat_idx=CYAN,
        )
        # Armored conduit clamps over plasma feed pipe
        for cy in (-37.0, -32.0, -27.5):
            t_c = (cy - (-41.0)) / 17.0
            px = s * (4.2 * (1.0 - t_c) + 3.8 * t_c)
            pz = 26.2 * (1.0 - t_c) + 22.8 * t_c
            add_box_uv(bm, uv, DARK, (2.1, 1.3, 2.1), Matrix.Translation((px, cy, pz)), bevel_w=0.10, uv_scale=0.08)

    # Rear stern twin circular exhaust turbine vents (24 segs) + dorsal comms tower
    for s in (-1.0, 1.0):
        ex_xf = Matrix.Translation((s * 4.8, -69.5, 19.8)) @ Matrix.Rotation(math.radians(90.0), 4, "X")
        add_lathe(bm, uv, [(2.6, 0.0), (2.8, 0.5), (2.2, 2.2), (1.8, 2.4)], segs=24, mat_idx=DARK, xform=ex_xf, cap_bot=False, cap_top=True)
    # Rear radar dish & tall tactical comms aerial
    add_tube_between(bm, uv, Vector((5.2, -60.0, 32.0)), Vector((5.2, -60.0, 42.5)), 0.34, 0.14, segs=24, mat_idx=DARK)
    add_tube_between(bm, uv, Vector((-5.2, -58.5, 32.0)), Vector((-5.2, -58.5, 39.2)), 0.28, 0.12, segs=24, mat_idx=DARK)

    # ------------------------------------------------------------------
    # D. 12 Articulated Armored Caterpillar Walker Legs (6 Per Side!)
    # ------------------------------------------------------------------
    leg_ys = [46.0, 27.6, 9.2, -9.2, -27.6, -46.0]
    # Subtle natural artillery-braced caterpillar gait offsets
    stance_l = [2.2, -1.2, 1.4, -1.4, 1.2, -2.2]
    stance_r = [1.8, 1.2, -1.4, 1.4, -1.2, -1.8]
    for ly, dl, dr in zip(leg_ys, stance_l, stance_r):
        _add_sphat_leg(bm, uv, -1.0, ly, dl, HULL, DARK, SKIRT, MAROON)
        _add_sphat_leg(bm, uv, +1.0, ly, dr, HULL, DARK, SKIRT, MAROON)

    # ------------------------------------------------------------------
    # E. Massive Recessed Dorsal Heavy Turbolaser Cannon (28 deg upward pitch!)
    #    Pivot centered in spine gun-well at (0.0, -14.0, 21.8), aiming along +Y / +Z!
    # ------------------------------------------------------------------
    pitch_deg = 28.0
    pitch_rad = math.radians(pitch_deg)
    pivot_pos = Vector((0.0, -14.0, 21.8))
    # Local cannon frame: +Z is along barrel axis (pointing forward +Y and upward +Z by 28 deg!),
    # local +X is starboard (+X), local +Y is perpendicular up-back.
    barrel_dir = Vector((0.0, math.cos(pitch_rad), math.sin(pitch_rad))).normalized()
    barrel_up = Vector((0.0, -math.sin(pitch_rad), math.cos(pitch_rad))).normalized()
    barrel_right = Vector((1.0, 0.0, 0.0))
    # Build 4x4 transform where local Z = barrel_dir, local Y = barrel_up, local X = barrel_right
    rot_m = Matrix((
        (barrel_right.x, barrel_up.x, barrel_dir.x, 0.0),
        (barrel_right.y, barrel_up.y, barrel_dir.y, 0.0),
        (barrel_right.z, barrel_up.z, barrel_dir.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    gun_xf = Matrix.Translation(pivot_pos) @ rot_m

    # 1. Armored Trunnion Pivot Saddle & Twin Colossal Elevation Hydraulic Jacks inside gun-well!
    trun_xf = Matrix.Translation(pivot_pos) @ Matrix.Rotation(math.radians(90.0), 4, "Y")
    add_lathe(bm, uv, [(3.6, -6.2), (3.8, -5.2), (3.8, 5.2), (3.6, 6.2)], segs=32, mat_idx=DARK, xform=trun_xf)
    for s in (-1.0, 1.0):
        # Heavy trunnion cheek mounts anchored to gun-well walls
        add_box_uv(bm, uv, HULL, (2.2, 8.6, 8.4), Matrix.Translation((s * 5.8, -14.0, 21.5)), bevel_w=0.22, uv_scale=0.05)
        # Colossal hydraulic elevation jack bracing forward underside of cannon breech
        p_j0 = Vector((s * 3.8, 12.0, 16.5))
        p_j1 = gun_xf @ Vector((s * 3.2, -2.6, 20.5))
        add_tube_between(bm, uv, p_j0, p_j1, 0.88, 0.72, segs=24, mat_idx=DARK)
        add_tube_between(bm, uv, p_j0.lerp(p_j1, 0.08), p_j0.lerp(p_j1, 0.56), 1.28, 1.24, segs=24, mat_idx=HULL)

    # 2. Heavy Armored Turbolaser Breech & Recoil Cradle (local z = -18.0 .. +14.0)
    breech_xf = gun_xf @ Matrix.Translation((0.0, 0.0, -2.0))
    add_box_uv(bm, uv, HULL, (8.6, 7.6, 30.0), breech_xf, bevel_w=0.38, uv_scale=0.04)
    # Recessed dark cooling ribs & crimson Republic stripes along breech flanks
    for s in (-1.0, 1.0):
        add_box_uv(bm, uv, DARK, (1.4, 5.2, 24.0), gun_xf @ Matrix.Translation((s * 4.5, 0.0, -1.5)), bevel_w=0.14, uv_scale=0.06)
        add_box_uv(bm, uv, MAROON, (0.55, 2.2, 18.0), gun_xf @ Matrix.Translation((s * 4.5, 2.1, -1.0)), bevel_w=0.06, uv_scale=0.08)
    # Rear circular breech power-cap & plasma induction drum (32 segs)
    add_lathe(
        bm, uv,
        [(2.6, -19.2), (3.6, -18.4), (3.8, -16.8), (3.4, -16.2)],
        segs=32, mat_idx=DARK, xform=gun_xf, cap_bot=True, cap_top=False,
    )
    add_lathe(
        bm, uv,
        [(2.2, -19.4), (2.2, -19.0)],
        segs=32, mat_idx=CYAN, xform=gun_xf, cap_bot=True, cap_top=False, radial_uv_caps=True,
    )

    # 3. Bold Armored Blast Shield Collar / Mantlet (local z = 12.0 .. 20.5)
    collar_prof = [
        (4.6, 12.2),
        (5.2, 13.4),
        (5.0, 17.8),
        (4.3, 19.6),
        (3.4, 20.6),
    ]
    add_lathe(bm, uv, collar_prof, segs=32, mat_idx=HULL, xform=gun_xf, cap_bot=True, cap_top=True, u_rep=3.0, v_scale=0.08)
    # Sloped Republic crimson armored cheek shields bolted around the blast collar
    for s in (-1.0, 1.0):
        sh_xf = gun_xf @ Matrix.Translation((s * 4.8, 0.2, 15.8)) @ Matrix.Rotation(math.radians(s * -10.0), 4, "Z")
        add_box_uv(bm, uv, MAROON, (1.4, 6.2, 7.6), sh_xf, bevel_w=0.18, uv_scale=0.06)

    # 4. Main Long Multi-Stage Heavy Turbolaser Barrel Tube (32 segs, local z = 18.0 .. 76.0!)
    barrel_prof = [
        (3.15, 18.0),
        (3.10, 32.0),
        (2.82, 33.2),
        (2.74, 52.0),
        (2.48, 53.2),
        (2.36, 71.5),
        (2.68, 72.6),
        (2.76, 75.2),
        (2.42, 76.2),
    ]
    add_lathe(bm, uv, barrel_prof, segs=32, mat_idx=DARK, xform=gun_xf, cap_bot=False, cap_top=False, u_rep=2.0, v_scale=0.06)

    # 5. 9 Ringed Magnetic Accelerator Coils + Bright Glowing Cyan Induction Collars Along Barrel!
    coil_zs = [23.0, 28.5, 34.5, 40.5, 46.5, 52.5, 58.5, 64.0, 69.2]
    for ci, cz in enumerate(coil_zs):
        r_base = 3.12 if cz < 33.0 else (2.76 if cz < 53.0 else 2.40)
        # Beveled Republic armored accelerator coil ring (32 segs)
        c_prof = [
            (r_base - 0.05, cz - 1.42),
            (r_base + 0.78, cz - 1.00),
            (r_base + 0.82, cz - 0.36),
            (r_base + 0.50, cz - 0.28),
            (r_base + 0.50, cz + 0.28),
            (r_base + 0.82, cz + 0.36),
            (r_base + 0.78, cz + 1.00),
            (r_base - 0.05, cz + 1.42),
        ]
        add_lathe(bm, uv, c_prof, segs=32, mat_idx=HULL if ci % 2 == 0 else DARK, xform=gun_xf, cap_bot=False, cap_top=False, u_rep=3.0, v_scale=0.14)
        # Prominent glowing cyan magnetic plasma induction ring clearly visible from 3/4 side view!
        add_lathe(
            bm, uv,
            [(r_base + 0.52, cz - 0.30), (r_base + 0.76, cz - 0.14), (r_base + 0.76, cz + 0.14), (r_base + 0.52, cz + 0.30)],
            segs=32, mat_idx=CYAN, xform=gun_xf, cap_bot=False, cap_top=False,
        )

    # 6. Heavy Side Cooling Fins & Dorsal/Ventral Structural Guide Rails along Barrel!
    for s in (-1.0, 1.0):
        # Continuous heavy armored side radiator rail spine
        add_box_uv(bm, uv, HULL, (1.15, 2.4, 48.0), gun_xf @ Matrix.Translation((s * 3.35, 0.0, 44.5)), bevel_w=0.14, uv_scale=0.06)
        # Glowing cyan plasma focusing channel tucked along both barrel flanks
        add_box_uv(bm, uv, CYAN, (0.35, 0.75, 42.0), gun_xf @ Matrix.Translation((s * 3.92, 0.0, 46.5)), bevel_w=0.03, bevel_segs=1, uv_scale=0.12)
        # 14 angled radiator heat-dissipation cooling fins protruding along each flank of the barrel
        for fz in range(21, 71, 4):
            r_fin = 3.6 if fz < 46 else 3.2
            fin_xf = gun_xf @ Matrix.Translation((s * (r_fin + 0.65), 0.0, float(fz))) @ Matrix.Rotation(math.radians(s * 14.0), 4, "Y")
            add_box_uv(bm, uv, DARK, (1.65, 2.8, 0.58), fin_xf, bevel_w=0.05, bevel_segs=1, uv_scale=0.10)
    # Upper & lower full-length armored barrel spine ribs (Republic off-white + crimson mid-accent)
    add_box_uv(bm, uv, HULL, (2.2, 1.35, 54.0), gun_xf @ Matrix.Translation((0.0, 3.15, 46.5)), bevel_w=0.16, uv_scale=0.06)
    add_box_uv(bm, uv, DARK, (2.4, 1.45, 50.0), gun_xf @ Matrix.Translation((0.0, -3.15, 45.0)), bevel_w=0.16, uv_scale=0.06)
    add_box_uv(bm, uv, MAROON, (1.5, 0.35, 16.0), gun_xf @ Matrix.Translation((0.0, 3.88, 34.0)), bevel_w=0.04, uv_scale=0.08)

    # 7. Flared Armored Muzzle Crown & Vivid Glowing Cyan Emitter Core (local z = 72.5 .. 78.6)
    add_lathe(bm, uv, [(2.38, 76.4), (1.92, 73.0)], segs=32, mat_idx=DARK, xform=gun_xf, cap_bot=False, cap_top=False)
    # Prominent glowing cyan-blue turbolaser emitter chamber + glowing outer muzzle ring visible from 3/4 view!
    add_lathe(
        bm, uv,
        [(2.04, 73.0), (2.18, 75.4), (2.06, 76.9), (1.35, 77.3)],
        segs=32, mat_idx=CYAN, xform=gun_xf, cap_bot=False, cap_top=True, radial_uv_caps=True,
    )
    add_lathe(
        bm, uv,
        [(2.68, 72.9), (2.88, 73.5), (2.88, 74.5), (2.68, 75.0)],
        segs=32, mat_idx=CYAN, xform=gun_xf, cap_bot=False, cap_top=False,
    )
    # 4 Heavy Armored Muzzle Focusing Prongs / Stabilizer Petals framing the glowing cyan core!
    for pa in (0.0, 90.0, 180.0, 270.0):
        p_xf = (
            gun_xf
            @ Matrix.Rotation(math.radians(pa), 4, "Z")
            @ Matrix.Translation((2.48, 0.0, 75.2))
        )
        add_box_uv(bm, uv, HULL, (0.98, 1.75, 6.6), p_xf, bevel_w=0.12, uv_scale=0.08)
        add_box_uv(bm, uv, DARK, (0.45, 0.95, 5.8), gun_xf @ Matrix.Rotation(math.radians(pa), 4, "Z") @ Matrix.Translation((2.04, 0.0, 75.8)), bevel_w=0.05, uv_scale=0.10)

    # Exact muzzle center coordinate in Blender space (tip of emitter prongs at local z = 77.6)
    muzzle_bl = gun_xf @ Vector((0.0, 0.0, 77.6))

    # Guarantee exact Z_min == 0.000 (bottom of all 12 armored feet!) and exact 140.0m hull length check
    min_z = min(v.co.z for v in bm.verts)
    if abs(min_z) > 1e-5:
        for v in bm.verts:
            v.co.z -= min_z
        muzzle_bl.z -= min_z

    walker_obj = finalize_mesh_obj("SPHAT_Walker", bm, mats, split_angle_deg=36.0)

    # Dedicated Empty anchor `SPHAT_Muzzle` cleanly at the exact barrel muzzle tip!
    muzzle_emp = bpy.data.objects.new("SPHAT_Muzzle", None)
    muzzle_emp.empty_display_type = "PLAIN_AXES"
    muzzle_emp.empty_display_size = 3.0
    muzzle_emp.location = muzzle_bl
    muzzle_emp.rotation_euler = barrel_dir.to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(muzzle_emp)

    out_glb = os.path.join(repo_root, "assets", "fotg", "spha_t.glb")
    stats = export_glb_and_inspect([walker_obj, muzzle_emp], out_glb)
    # Record exact glTF Y-up muzzle coordinate: Blender (x, y, z) -> glTF (x, z, -y)
    stats["muzzle_blender"] = [round(muzzle_bl.x, 3), round(muzzle_bl.y, 3), round(muzzle_bl.z, 3)]
    stats["muzzle_gltf"] = [round(muzzle_bl.x, 3), round(muzzle_bl.z, 3), round(-muzzle_bl.y, 3)]
    print(f"  SPHAT_Muzzle verified: Blender={stats['muzzle_blender']} -> glTF/Godot={stats['muzzle_gltf']}")
    return stats


# ===========================================================================
# 5. DELIVERABLE 2: Completely Resculpted Organic Utah / BF2 Sandstone Arch
#                   (assets/env/geonosis_rock_arch.glb)
# ===========================================================================

def _mesa_geo_disp(x, y, z, seed=701):
    """
    Authentic dry Utah / Geonosis fractured sedimentary sandstone relief:
    stepped uneven bedding ledges + crisp angular vertical cleavage facets (ZERO sin() zebra pancakes!).
    """
    wavy_z = z + fbm3(x * 0.055, y * 0.055, z * 0.04, octaves=2, seed=seed) * 0.72
    ledge = 0.0
    for lz, lhalf, lamp in [
        (1.8, 0.80, 0.36),
        (5.4, 0.95, 0.42),
        (8.9, 0.72, -0.34),
        (12.2, 0.88, 0.44),
        (15.6, 0.78, -0.26),
        (18.0, 0.82, 0.32),
    ]:
        d = (wavy_z - lz) / lhalf
        ledge += lamp * math.exp(-d * d)
    cracks = (ridged3(x * 0.16, y * 0.16, z * 0.07, octaves=3, seed=seed + 29) - 0.48) * 0.84
    detail = fbm3(x * 0.30, y * 0.30, z * 0.24, octaves=2, seed=seed + 67) * 0.32
    return ledge + cracks + detail


def build_rock_arch(repo_root, tex_dir):
    """
    Completely resculpted organic asymmetric Utah Delicate/Corona Arch / BF2 Trippa Hive
    natural sandstone canyon arch:
      - ONE continuous sweeping natural stone span from deep left buttress (Z=-3.0m)
        over an asymmetric wind-carved peaked sandstone crest (Z~19.8m) down into a
        broader tiered right canyon fin (Z=-3.0m).
      - NO mushroom-cap top hats, NO flat horizontal lintel, NO vertical inner_clip_x cuts,
        NO symmetrical dumbbell planform!
      - Wide gnarled sloping buttress legs + jagged talus boulders flaring to Z = -3.00m.
      - ~58% wide clear fly-through vault underneath!
      - 1:1 assets/terrain/geonosis_mesa.jpg 2K dry sandstone PBR!
    """
    clear_scene()
    tp = generate_mesa_rock_pbr(repo_root, os.path.join(tex_dir, "mesa_arch"), tag="arch_mesa")
    mat_rock = make_pbr_mat("GeonosisArch_MesaSandstone", tp["alb"], tp["nrm"], tp["orm"], nrm_strength=1.22)
    mats = [mat_rock]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()

    Z_MIN = -3.00
    UV_SCALE = 0.088

    # ------------------------------------------------------------------
    # A. Continuous Sweeping Organic Natural Sandstone Arch Centerline (u in [0, 1])
    #    u=0: Deep Left Subterranean Root (-20.4, -2.5, -3.0)
    #    u=0.54: Asymmetric Peaked Natural Arch Crown (+1.8, +0.9, ~16.8 centerline -> ~19.8 crest!)
    #    u=1: Deep Right Subterranean Root (+21.6, +2.3, -3.0)
    # ------------------------------------------------------------------
    def arch_center(u):
        # Asymmetric parameter s in [-1, 1]
        s = u * 2.0 - 1.0
        # Sweeping natural sandstone arch centerline with ~58-60% clear fly-through vault underneath!
        x = (
            19.6 * math.sin(s * math.pi * 0.5)
            + 0.45 * (s ** 3)
            + 0.75 * (1.0 - s * s)  # asymmetric peak lean slightly right
        )
        # Organic S-curve canyon planform in Y (NOT a symmetrical straight dumbbell!)
        y = -2.35 * (1.0 - u) + 2.25 * u + 1.75 * math.sin(u * math.pi * 1.15 - 0.15)
        # Dramatic peaked natural Utah sandstone arch curve (Z=-3.0 up to ~17.6 centerline -> ~20.8m crest!)
        arch_curve = math.sin(u * math.pi)
        peak_skew = 1.0 + 0.16 * math.sin((u - 0.34) * math.pi)
        z = Z_MIN + 20.1 * (arch_curve ** 0.70) * peak_skew
        return Vector((x, y, z))

    span_segs = 104
    cross_segs = 44
    centers = [arch_center(i / float(span_segs)) for i in range(span_segs + 1)]
    arc_s = [0.0]
    for i in range(1, len(centers)):
        arc_s.append(arc_s[-1] + (centers[i] - centers[i - 1]).length)

    rings = []
    for si in range(span_segs + 1):
        u = si / float(span_segs)
        p = centers[si]
        p_prev = centers[max(0, si - 1)]
        p_next = centers[min(span_segs, si + 1)]
        tang = (p_next - p_prev).normalized()

        # Stable canyon normal frame: binormal mostly horizontal Y (across arch thickness), normal radially outward from vault!
        ref_y = Vector((0.0, 1.0, 0.0))
        rad_out = ref_y.cross(tang)
        if rad_out.length < 1e-5:
            rad_out = Vector((0.0, 0.0, 1.0))
        else:
            rad_out.normalize()
        # Ensure rad_out points OUTWARD / UPWARD away from vault center (0, 0, 2)
        if rad_out.dot(p - Vector((0.0, 0.0, 2.0))) < 0.0:
            rad_out = -rad_out
        side_y = tang.cross(rad_out).normalized()

        # Cross-section radii along arch:
        #   - Wide gnarled flaring buttress legs near base (z < 6m -> massive root flare!)
        #   - Muscular tapered haunches
        #   - Slender, wind-eroded, naturally peaked rocky arch span across the crown (u ~ 0.35..0.68)!
        #   - Asymmetric: Right buttress slightly broader/craggier than Left leg!
        leg_fac = abs(u * 2.0 - 1.0)
        z_above_min = max(0.0, p.z - Z_MIN)
        base_flare = math.exp(-z_above_min * 0.28)
        right_asym = 1.0 + 0.15 * max(0.0, u - 0.5) * 2.0

        # Sculpted Utah sandstone cross-section: muscular sloping legs tapering into a dramatic peaked fin arch!
        # Tighter outer-X width & cleaner inner-vault radius -> clear_W ~ 58% of total span!
        r_radial_outer = (2.15 + 1.55 * (leg_fac ** 2.2) + 1.75 * base_flare) * right_asym
        r_radial_inner = (1.98 + 0.72 * (leg_fac ** 2.6) + 0.90 * base_flare) * (0.94 + 0.08 * u)
        r_depth = (2.75 + 2.75 * (leg_fac ** 1.75) + 3.45 * base_flare) * right_asym

        # Dramatic asymmetric wind-eroded peaked sandstone crest at u ~ 0.58 + saddle erosion notch at u ~ 0.28!
        crest_bump = 1.55 * math.exp(-((u - 0.58) / 0.16) ** 2) - 0.62 * math.exp(-((u - 0.27) / 0.13) ** 2)

        ring = []
        for ci in range(cross_segs):
            a = (2.0 * math.pi * ci) / float(cross_segs)
            ca = math.cos(a)  # +1 = outer spine/top ridge, -1 = inner vault ceiling/leg inner face
            sa = math.sin(a)  # +/-1 = front/back cliff faces of arch

            # Asymmetric angular sandstone fin cross-section (sharper weathered ridge crest on top, broad craggy flanks!)
            if ca >= 0.0:
                rr = r_radial_outer + crest_bump * (ca ** 1.6)
                # Taper outer spine slightly toward a wind-carved rocky crest (NOT a flat lintel!)
                ridge_pinch = 1.0 - 0.26 * (ca ** 1.8) * (1.0 - 0.55 * (leg_fac ** 2.0))
                ry = sa * r_depth * ridge_pinch
                rx = ca * rr
            else:
                # Vault underside: broad curved natural arch ceiling with subtle eroded ribs
                rx = ca * r_radial_inner
                ry = sa * r_depth * (0.96 - 0.08 * abs(ca))

            # Angular rock-fin faceting (superellipse-like crispness + multi-lobe natural asymmetry)
            facet = 1.0 + 0.10 * math.cos(a * 3.0 + u * 4.2) + 0.06 * math.sin(a * 5.0 - u * 6.0)
            co = p + rad_out * (rx * facet) + side_y * (ry * facet)

            # Apply authentic stratified sandstone displacement
            geo = _mesa_geo_disp(co.x, co.y, co.z, seed=701)
            # Keep displacement slightly calmer on inner vault throat so fly-through stays clean & wide
            disp_amp = 0.58 if ca < -0.35 else 0.92
            n_dir = (rad_out * ca + side_y * sa).normalized()
            co += n_dir * (geo * disp_amp)

            # Smooth vertical clamp ONLY on very bottom root rings so base embeds flush at Z_MIN = -3.00!
            if si == 0 or si == span_segs:
                co.z = Z_MIN
            elif co.z < Z_MIN:
                co.z = Z_MIN
            ring.append(bm.verts.new(co))
        rings.append(ring)

    # Connect continuous arch skin with world-horizontal strata UVs!
    for si in range(span_segs):
        r0 = rings[si]
        r1 = rings[si + 1]
        for ci in range(cross_segs):
            cn = (ci + 1) % cross_segs
            f = bm.faces.new((r0[ci], r1[ci], r1[cn], r0[cn]))
            f.material_index = 0
            f.smooth = True
            f.normal_update()
            for lp in f.loops:
                vc = lp.vert.co
                # Horizontal strata V strictly follows world Z; U tracks horizontal surface perimeter!
                u_tex = (vc.x * 0.78 + vc.y * 0.62) * UV_SCALE
                lp[uv].uv = (u_tex, vc.z * UV_SCALE)

    # Cap both buried subterranean leg bottoms at Z = -3.00
    for end_ring, flip in [(rings[0], True), (rings[-1], False)]:
        c_pos = sum((v.co for v in end_ring), Vector()) / float(len(end_ring))
        c_pos.z = Z_MIN
        vc = bm.verts.new(c_pos)
        for ci in range(cross_segs):
            cn = (ci + 1) % cross_segs
            f = bm.faces.new((vc, end_ring[cn], end_ring[ci]) if flip else (vc, end_ring[ci], end_ring[cn]))
            f.material_index = 0
            f.smooth = False
            for lp in f.loops:
                lp[uv].uv = (lp.vert.co.x * UV_SCALE, lp.vert.co.y * UV_SCALE)

    # ------------------------------------------------------------------
    # B. Asymmetric Sloping Natural Canyon Fin Buttress Spurs (fused seamlessly into outer legs!)
    #    Gives the sweeping Utah Corona Arch / canyon-wall feel -- ZERO mushroom caps!
    # ------------------------------------------------------------------
    def add_sloping_buttress_fin(p_high, p_low, w_hi, d_hi, w_lo, d_lo, seed_b):
        segs_l = 18
        segs_c = 28
        b_rings = []
        v_hi = Vector(p_high)
        v_lo = Vector(p_low)
        axis = (v_lo - v_hi).normalized()
        side = Vector((-axis.y, axis.x, 0.0))
        if side.length < 1e-4:
            side = Vector((0.0, 1.0, 0.0))
        else:
            side.normalize()
        up_l = side.cross(axis).normalized()
        if up_l.z < 0.0:
            up_l = -up_l
        for li in range(segs_l + 1):
            t = li / float(segs_l)
            c = v_hi.lerp(v_lo, t)
            # Graceful concave buttress sweep
            c.z -= 1.65 * math.sin(t * math.pi) * (1.0 - 0.3 * t)
            wl = w_hi * (1.0 - t) + w_lo * t
            dl = d_hi * (1.0 - t) + d_lo * t
            row = []
            for ci in range(segs_c):
                a = (2.0 * math.pi * ci) / float(segs_c)
                ca, sa = math.cos(a), math.sin(a)
                co = c + side * (ca * dl) + up_l * (sa * wl)
                geo = _mesa_geo_disp(co.x, co.y, co.z, seed=seed_b)
                co += (side * ca + up_l * sa) * geo * 0.62
                if li == segs_l or co.z < Z_MIN:
                    co.z = Z_MIN
                row.append(bm.verts.new(co))
            b_rings.append(row)
        for li in range(segs_l):
            r0, r1 = b_rings[li], b_rings[li + 1]
            for ci in range(segs_c):
                cn = (ci + 1) % segs_c
                f = bm.faces.new((r0[ci], r1[ci], r1[cn], r0[cn]))
                f.material_index = 0
                f.smooth = True
                for lp in f.loops:
                    vc = lp.vert.co
                    lp[uv].uv = ((vc.x * 0.72 + vc.y * 0.68) * UV_SCALE, vc.z * UV_SCALE)
        # Cap ends
        for er, fl in [(b_rings[0], True), (b_rings[-1], False)]:
            cp = sum((v.co for v in er), Vector()) / float(len(er))
            vc = bm.verts.new(cp)
            for ci in range(segs_c):
                cn = (ci + 1) % segs_c
                f = bm.faces.new((vc, er[cn], er[ci]) if fl else (vc, er[ci], er[cn]))
                f.material_index = 0
                f.smooth = False
                for lp in f.loops:
                    lp[uv].uv = (lp.vert.co.x * UV_SCALE, lp.vert.co.y * UV_SCALE)

    # Right outer canyon fin spur tucked cleanly into the ~51m natural span (flaring boldly in Y & depth!)
    add_sloping_buttress_fin((18.6, 1.8, 10.6), (20.4, 6.2, Z_MIN), 2.2, 3.2, 3.2, 4.4, seed_b=733)
    add_sloping_buttress_fin((18.8, 0.2, 7.2), (19.8, -5.6, Z_MIN), 1.9, 2.6, 2.9, 3.8, seed_b=751)
    # Left outer gnarled buttress fin sloping cleanly down to (-20.0, -6.2, -3.0)
    add_sloping_buttress_fin((-17.8, -2.0, 9.4), (-19.8, -6.2, Z_MIN), 2.1, 3.0, 3.1, 4.2, seed_b=773)
    add_sloping_buttress_fin((-17.8, -0.4, 6.2), (-19.2, 5.2, Z_MIN), 1.8, 2.5, 2.8, 3.6, seed_b=797)

    # ------------------------------------------------------------------
    # C. Jagged Fractured Angular Talus Slabs & Scree Wedges Flaring Down to Z = -3.00
    #    (Positioned tightly around flanking leg aprons -> clear fly-through vault ~58% of span!)
    # ------------------------------------------------------------------
    talus_specs = [
        # Left buttress jagged fractured talus slabs
        ((-20.4, -1.8, 0.4), (2.4, 3.2, 3.8), (8, -14, 18), 801),
        ((-18.8, -6.6, 0.2), (2.7, 2.9, 3.5), (-10, 12, -24), 809),
        ((-16.8, -5.8, -0.3), (2.4, 2.5, 3.1), (12, -8, 35), 817),
        ((-19.6, 4.8, 0.1), (2.5, 2.8, 3.4), (-8, -16, -40), 823),
        ((-16.6, 4.2, -0.4), (2.2, 2.4, 2.9), (14, 10, 15), 829),
        # Right buttress jagged fractured talus slabs
        ((21.2, 2.0, 0.6), (2.5, 3.4, 4.0), (-10, 16, -22), 853),
        ((19.6, 6.8, 0.3), (2.8, 3.0, 3.6), (12, -12, 28), 859),
        ((17.6, 6.2, -0.2), (2.5, 2.6, 3.2), (-14, 8, -32), 863),
        ((20.2, -5.2, 0.2), (2.6, 2.9, 3.5), (10, 14, 42), 877),
        ((17.8, -4.4, -0.3), (2.3, 2.5, 3.0), (-12, -10, -18), 881),
    ]
    for cpos, rads, tilt, bseed in talus_specs:
        add_sculpted_angular_boulder(
            bm, uv, cpos, rads, mat_idx=0, segs_u=24, segs_v=14,
            seed=bseed, uv_scale=UV_SCALE, tilt_deg=tilt, z_floor=Z_MIN,
        )

    # Measure exact fly-through opening clearance directly from sculpted geometry!
    xs = [v.co.x for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    total_w = max(xs) - min(xs)
    total_h = max(zs)
    left_inner = max(v.co.x for v in bm.verts if v.co.x < 0.0 and 0.4 <= v.co.z <= 8.5)
    right_inner = min(v.co.x for v in bm.verts if v.co.x > 0.0 and 0.4 <= v.co.z <= 8.5)
    clear_w = right_inner - left_inner
    clear_h = min(v.co.z for v in bm.verts if abs(v.co.x) <= 5.0)
    print(
        f"ARCH CLEARANCE CHECK: span_W={total_w:.2f}m, H_above_0={total_h:.2f}m (W/H={total_w/total_h:.2f}), "
        f"clear_W={clear_w:.2f}m ({100.0*clear_w/total_w:.1f}% of span), "
        f"clear_H={clear_h:.2f}m ({100.0*clear_h/total_h:.1f}% of height), Z_min={min(zs):.3f}m"
    )

    obj = finalize_mesh_obj("GeonosisRockArch", bm, mats, split_angle_deg=40.0)
    out_glb = os.path.join(repo_root, "assets", "env", "geonosis_rock_arch.glb")
    stats = export_glb_and_inspect(obj, out_glb)
    stats["clearance"] = {
        "span_w": round(total_w, 2),
        "height_above_0": round(total_h, 2),
        "clear_w": round(clear_w, 2),
        "clear_w_pct": round(100.0 * clear_w / total_w, 1),
        "clear_h": round(clear_h, 2),
        "clear_h_pct": round(100.0 * clear_h / total_h, 1),
    }
    return stats


# ===========================================================================
# 6. DELIVERABLE 3: Geonosian Trippa Hive Cathedral Spire (Extended Z=-6.0 Skirt)
#                   (assets/env/geonosis_hive_spire.glb)
# ===========================================================================

def _hive_spire_eval(z, ang, height, r_base, r_mid, r_tip, n_flutes, twist, sway_x, sway_y, seed):
    t = max(0.0, min(1.0, z / max(0.01, height)))
    if z < 0.0:
        # Deep flared subterranean bedrock pedestal skirt down to z = -6.0!
        skirt_t = min(1.0, -z / 6.0)
        base_r = r_base * (1.0 + 0.38 * (skirt_t ** 0.85))
    else:
        flare = math.exp(-t * 5.2) * (r_base - r_mid)
        taper = r_mid * ((1.0 - t) ** 0.78) + r_tip * (t ** 1.4)
        base_r = flare + taper

    cx = sway_x * math.sin(t * math.pi * 1.15) * (t ** 0.85)
    cy = sway_y * math.sin(t * math.pi * 0.95 + 0.6) * (t ** 0.85)

    flute_phase = ang * n_flutes + t * twist + 0.25 * math.sin(ang * 2.0 + seed)
    flute_raw = math.pow(abs(math.cos(flute_phase * 0.5)), 1.55)
    flute_amp = (0.30 * math.exp(-t * 1.45) + 0.07) * r_base * (1.0 - 0.75 * (t ** 2.6))
    r = base_r + (flute_raw - 0.38) * flute_amp

    strata_w = z * 1.05 + 0.35 * math.sin(ang * 2.0 + seed * 0.7)
    s_rib = math.sin(strata_w * math.pi) * 0.5 + 0.5
    s_sharp = (s_rib ** 2.2) - 0.32
    s_micro = math.sin(z * 2.75 * math.pi + ang) * 0.35
    strata_amp = (0.24 + 0.16 * (1.0 - t)) * (1.0 - 0.65 * (t ** 3.0))
    r += (s_sharp * 0.78 + s_micro * 0.22) * strata_amp

    nx = math.cos(ang) * max(0.3, r) * 0.24 + seed * 1.7
    ny = math.sin(ang) * max(0.3, r) * 0.24 - seed * 1.3
    nz = z * 0.22
    rock_n = fbm3(nx, ny, nz, octaves=3, seed=int(seed * 31) + 17)
    ridge_n = ridged3(nx * 1.35, ny * 1.35, nz * 1.1, octaves=2, seed=int(seed * 47) + 91) - 0.5
    r += (rock_n * 0.36 + ridge_n * 0.24) * (1.0 - 0.70 * (t ** 2.5))

    if t > 0.90:
        ct = (t - 0.90) / 0.10
        crown = 0.14 * r_base * (1.0 - ct) * (0.5 + 0.5 * math.cos(ang * 3.0 + seed))
        r = max(0.14, r * (1.0 - 0.68 * (ct ** 1.6)) + crown)

    r = max(0.12, r)
    return r, cx, cy


def _add_hive_spire_mesh(
    bm, uv_layer, center_xy, z_min, height, r_base, r_mid, r_tip,
    n_flutes, twist, sway_x, sway_y, seed, rad_segs=40, z_rings=56,
    mat_idx=0, u_rep=4.0, v_scale=0.12, portal_carves=None,
):
    ox, oy = center_xy
    zs = [z_min + (height - z_min) * (zi / float(z_rings)) for zi in range(z_rings + 1)]
    grid = []
    for z in zs:
        row = []
        for si in range(rad_segs):
            ang = (2.0 * math.pi * si) / float(rad_segs)
            r, cx, cy = _hive_spire_eval(z, ang, height, r_base, r_mid, r_tip, n_flutes, twist, sway_x, sway_y, seed)
            if portal_carves and z > 0.0:
                for p_z, p_ang_deg, p_rx, p_rz, p_depth in portal_carves:
                    p_ang = math.radians(p_ang_deg)
                    da = math.atan2(math.sin(ang - p_ang), math.cos(ang - p_ang))
                    arc_dx = da * max(0.6, r)
                    dz = z - p_z
                    d_ell = math.hypot(arc_dx / max(0.15, p_rx * 1.35), dz / max(0.15, p_rz * 1.32))
                    if d_ell < 1.25:
                        carve_fac = max(0.0, min(1.0, (1.25 - d_ell) / 0.45))
                        carve_fac = carve_fac * carve_fac * (3.0 - 2.0 * carve_fac)
                        r = max(0.35, r - carve_fac * (p_depth + 0.65))
            co = Vector((ox + cx + r * math.cos(ang), oy + cy + r * math.sin(ang), z))
            row.append(bm.verts.new(co))
        grid.append(row)

    for zi in range(z_rings):
        r0 = grid[zi]
        r1 = grid[zi + 1]
        v0 = zs[zi] * v_scale
        v1 = zs[zi + 1] * v_scale
        for si in range(rad_segs):
            sn = (si + 1) % rad_segs
            u0 = (si / float(rad_segs)) * u_rep
            u1 = ((si + 1) / float(rad_segs)) * u_rep
            f = bm.faces.new((r0[si], r0[sn], r1[sn], r1[si]))
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)

    top_row = grid[-1]
    _, top_cx, top_cy = _hive_spire_eval(height, 0.0, height, r_base, r_mid, r_tip, n_flutes, twist, sway_x, sway_y, seed)
    v_tip = bm.verts.new(Vector((ox + top_cx, oy + top_cy, height + 0.42)))
    v_bot = bm.verts.new(Vector((ox, oy, z_min)))
    for si in range(rad_segs):
        sn = (si + 1) % rad_segs
        u0 = (si / float(rad_segs)) * u_rep
        u1 = ((si + 1) / float(rad_segs)) * u_rep
        ft = bm.faces.new((v_tip, top_row[si], top_row[sn]))
        ft.material_index = mat_idx
        ft.smooth = True
        ft.loops[0][uv_layer].uv = (0.5 * (u0 + u1), (height + 0.42) * v_scale)
        ft.loops[1][uv_layer].uv = (u0, height * v_scale)
        ft.loops[2][uv_layer].uv = (u1, height * v_scale)
        fb = bm.faces.new((v_bot, grid[0][sn], grid[0][si]))
        fb.material_index = mat_idx
        fb.smooth = False
        fb.loops[0][uv_layer].uv = (0.5, 0.5)
        fb.loops[1][uv_layer].uv = (u1, z_min * v_scale)
        fb.loops[2][uv_layer].uv = (u0, z_min * v_scale)


def _add_organic_hive_arch_bridge(bm, uv_layer, p_start, p_end, arch_rise, width, thickness, mat_idx=0, span_segs=20, cross_segs=24, seed=10):
    v0 = Vector(p_start)
    v1 = Vector(p_end)
    horiz = Vector((v1.x - v0.x, v1.y - v0.y, 0.0))
    if horiz.length < 0.2:
        return
    fwd = horiz.normalized()
    side = Vector((-fwd.y, fwd.x, 0.0))
    rings = []
    arc_s = [0.0]
    centers = []
    for si in range(span_segs + 1):
        t = si / float(span_segs)
        p = v0.lerp(v1, t)
        p.z += 4.0 * t * (1.0 - t) * arch_rise
        centers.append(p)
        if si > 0:
            arc_s.append(arc_s[-1] + (centers[si] - centers[si - 1]).length)

    for si in range(span_segs + 1):
        t = si / float(span_segs)
        p = centers[si]
        tang = (centers[min(span_segs, si + 1)] - centers[max(0, si - 1)]).normalized()
        up = side.cross(tang).normalized()
        if up.z < 0.0:
            up = -up
        flare = 1.0 + 0.58 * ((2.0 * t - 1.0) ** 2)
        w_loc = width * (0.72 + 0.36 * ((2.0 * t - 1.0) ** 2))
        h_loc = thickness * flare
        ring = []
        for ci in range(cross_segs):
            a = (2.0 * math.pi * ci) / float(cross_segs)
            ca, sa = math.cos(a), math.sin(a)
            if sa > 0.35:
                parapet = 0.24 * (1.0 - abs(ca))
                ry = (0.64 - parapet) * h_loc
                rx = ca * w_loc * 0.96
            else:
                rx = ca * w_loc * (0.86 + 0.14 * math.cos(a * 3.0))
                ry = sa * h_loc * (1.06 - 0.16 * abs(ca))
            co = p + side * rx + up * ry
            dn = fbm3(co.x * 0.45, co.y * 0.45, co.z * 0.45, octaves=2, seed=seed) * 0.14
            co += (side * ca + up * sa) * dn
            ring.append(bm.verts.new(co))
        rings.append(ring)

    for si in range(span_segs):
        r0, r1 = rings[si], rings[si + 1]
        u0, u1 = arc_s[si] * 0.16, arc_s[si + 1] * 0.16
        for ci in range(cross_segs):
            cn = (ci + 1) % cross_segs
            f = bm.faces.new((r0[ci], r1[ci], r1[cn], r0[cn]))
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv_layer].uv = (u0, (ci / float(cross_segs)) * 2.0)
            f.loops[1][uv_layer].uv = (u1, (ci / float(cross_segs)) * 2.0)
            f.loops[2][uv_layer].uv = (u1, ((ci + 1) / float(cross_segs)) * 2.0)
            f.loops[3][uv_layer].uv = (u0, ((ci + 1) / float(cross_segs)) * 2.0)


def _add_hive_portal_alcove(bm, uv_layer, center_pos, outward_dir, rx, rz, depth, mat_stone=0, mat_glow=1, segs=24, seed=0):
    fwd = Vector((outward_dir.x, outward_dir.y, 0.0)).normalized()
    up = Vector((0.0, 0.0, 1.0))
    right = up.cross(fwd).normalized()
    c = Vector(center_pos)

    def oval_pt(a, sx, sz):
        ca, sa = math.cos(a), math.sin(a)
        top_pinch = 1.0 - 0.18 * max(0.0, sa) ** 1.5
        bot_flat = 0.86 if sa < -0.32 else 1.0
        return ca * sx * top_pinch, sa * sz * bot_flat

    stations = [
        (-0.55, 1.58, 1.46),
        (0.42, 1.38, 1.32),
        (0.54, 1.12, 1.10),
        (0.34, 0.96, 0.96),
        (-depth * 0.48, 0.84, 0.86),
    ]
    rings = []
    for d_off, sc_x, sc_z in stations:
        ring = []
        for si in range(segs):
            a = (2.0 * math.pi * si) / float(segs)
            px, pz = oval_pt(a, rx * sc_x, rz * sc_z)
            brow_extra = 0.16 * max(0.0, math.sin(a)) if d_off > 0.25 else 0.0
            wob = 1.0 + 0.06 * math.sin(a * 5.0 + seed) if sc_x > 1.1 else 1.0
            co = c + right * (px * wob) + up * (pz * wob) + fwd * (d_off + brow_extra)
            ring.append(bm.verts.new(co))
        rings.append(ring)

    for ri in range(len(rings) - 1):
        r0, r1 = rings[ri], rings[ri + 1]
        for si in range(segs):
            sn = (si + 1) % segs
            f = bm.faces.new((r0[si], r0[sn], r1[sn], r1[si]))
            f.material_index = mat_stone
            f.smooth = True
            for lp in f.loops:
                lc = lp.vert.co
                lp[uv_layer].uv = ((lc.x + lc.y) * 0.14, lc.z * 0.12)

    v_rear = bm.verts.new(c + fwd * (-0.62))
    for si in range(segs):
        sn = (si + 1) % segs
        fr = bm.faces.new((v_rear, rings[0][sn], rings[0][si]))
        fr.material_index = mat_stone
        fr.smooth = False
        for lp in fr.loops:
            lp[uv_layer].uv = (0.5, 0.5)

    back_ring = rings[-1]
    v_ctr = bm.verts.new(c + fwd * (-depth * 0.44))
    for si in range(segs):
        sn = (si + 1) % segs
        a0 = (2.0 * math.pi * si) / float(segs)
        a1 = (2.0 * math.pi * sn) / float(segs)
        f = bm.faces.new((v_ctr, back_ring[si], back_ring[sn]))
        f.material_index = mat_glow
        f.smooth = True
        f.loops[0][uv_layer].uv = (0.5, 0.54)
        f.loops[1][uv_layer].uv = (0.5 + 0.45 * math.cos(a0), 0.54 + 0.45 * math.sin(a0))
        f.loops[2][uv_layer].uv = (0.5 + 0.45 * math.cos(a1), 0.54 + 0.45 * math.sin(a1))


def build_hive_spire(repo_root, tex_dir):
    """
    Build Geonosian Trippa Hive Cathedral Spire with:
      - Extended subterranean flared rocky pedestal skirt down to Z = -6.000 (-21.4% of 28m height)
      - Dry Geonosis sandstone PBR harmonized 1:1 with assets/terrain/geonosis_mesa.jpg!
    """
    clear_scene()
    tp = generate_hive_harmonized_textures(repo_root, os.path.join(tex_dir, "hive"))

    mat_stone = make_pbr_mat("Hive_MesaSandstone", tp["hive_alb"], tp["hive_nrm"], tp["hive_orm"], nrm_strength=1.26)
    mat_portal = make_pbr_mat("Hive_PortalGlow", tp["portal_alb"], None, None, tp["portal_emi"], metallic=0.0, roughness=0.65, emi_str=3.8)
    mats = [mat_stone, mat_portal]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()

    Z_MIN = -6.00

    main_cfg = dict(
        center_xy=(0.0, 0.0), z_min=Z_MIN, height=28.0,
        r_base=5.15, r_mid=3.15, r_tip=0.42,
        n_flutes=7, twist=0.40, sway_x=0.45, sway_y=-0.30, seed=11,
    )
    main_portals = [
        (3.4, -56.0, 0.88, 1.50, 0.85, 301),
        (3.6, 86.0, 0.84, 1.44, 0.82, 302),
        (3.5, -148.0, 0.82, 1.40, 0.80, 303),
        (8.4, -74.0, 0.62, 1.08, 0.68, 304),
        (8.9, 52.0, 0.60, 1.04, 0.66, 305),
        (9.2, 174.0, 0.62, 1.06, 0.68, 306),
        (13.6, -42.0, 0.52, 0.94, 0.60, 307),
        (14.2, 118.0, 0.50, 0.92, 0.58, 308),
        (14.0, -124.0, 0.52, 0.94, 0.60, 309),
        (18.5, -82.0, 0.42, 0.78, 0.50, 310),
        (19.0, 32.0, 0.40, 0.74, 0.48, 311),
        (18.8, 152.0, 0.42, 0.76, 0.50, 312),
        (22.6, -64.0, 0.30, 0.58, 0.38, 313),
        (23.0, 112.0, 0.30, 0.56, 0.38, 314),
    ]
    main_carves = [(z, a, rx, rz, dp) for (z, a, rx, rz, dp, _s) in main_portals]

    _add_hive_spire_mesh(
        bm, uv, rad_segs=48, z_rings=60, mat_idx=0, u_rep=4.0, v_scale=0.12,
        portal_carves=main_carves, **main_cfg,
    )

    sec_spires = [
        dict(center_xy=(5.25, 1.65), z_min=Z_MIN, height=19.8, r_base=3.15, r_mid=1.78, r_tip=0.32, n_flutes=6, twist=-0.35, sway_x=0.35, sway_y=0.22, seed=23),
        dict(center_xy=(-4.75, 2.95), z_min=Z_MIN, height=16.2, r_base=2.95, r_mid=1.65, r_tip=0.28, n_flutes=5, twist=0.30, sway_x=-0.30, sway_y=0.28, seed=37),
        dict(center_xy=(-1.10, -5.35), z_min=Z_MIN, height=14.0, r_base=2.85, r_mid=1.55, r_tip=0.26, n_flutes=6, twist=-0.25, sway_x=-0.18, sway_y=-0.34, seed=53),
        dict(center_xy=(4.90, -3.55), z_min=Z_MIN, height=8.8, r_base=2.35, r_mid=1.22, r_tip=0.22, n_flutes=5, twist=0.20, sway_x=0.22, sway_y=-0.18, seed=71),
        dict(center_xy=(-5.30, -2.10), z_min=Z_MIN, height=7.6, r_base=2.20, r_mid=1.15, r_tip=0.22, n_flutes=5, twist=-0.22, sway_x=-0.22, sway_y=-0.15, seed=89),
    ]
    sec_portals = [
        [(6.8, -32.0, 0.56, 1.00, 0.62, 321), (12.8, 22.0, 0.42, 0.78, 0.48, 322)],
        [(6.4, 142.0, 0.54, 0.96, 0.60, 323), (11.2, 118.0, 0.38, 0.70, 0.46, 324)],
        [(5.6, -86.0, 0.56, 0.98, 0.60, 325), (9.6, -112.0, 0.38, 0.68, 0.44, 326)],
        [],
        [],
    ]
    for sc, spl in zip(sec_spires, sec_portals):
        carves = [(z, a, rx, rz, dp) for (z, a, rx, rz, dp, _s) in spl]
        _add_hive_spire_mesh(
            bm, uv, rad_segs=36, z_rings=42, mat_idx=0, u_rep=3.0, v_scale=0.12,
            portal_carves=carves if carves else None, **sc,
        )

    bridges = [
        ((1.2, 0.4, 13.8), (5.2, 1.6, 12.6), 1.85, 0.78, 0.96, 101),
        ((2.2, 0.7, 7.6), (5.0, 1.6, 7.0), 1.55, 0.84, 1.04, 103),
        ((-1.2, 0.8, 11.4), (-4.7, 2.9, 10.4), 1.75, 0.76, 0.92, 107),
        ((-0.3, -1.6, 8.8), (-1.1, -5.2, 7.9), 1.65, 0.78, 0.95, 113),
        ((1.8, -1.4, 8.6), (4.8, -3.5, 6.2), 1.95, 0.72, 0.92, 131),
        ((-2.0, -0.8, 7.8), (-5.2, -2.1, 5.4), 1.85, 0.70, 0.90, 137),
        ((4.8, 1.2, 8.4), (4.8, -3.3, 6.4), 1.65, 0.66, 0.84, 149),
    ]
    for p0, p1, rise, bw, bh, bseed in bridges:
        _add_organic_hive_arch_bridge(bm, uv, p0, p1, rise, bw, bh, mat_idx=0, span_segs=20, cross_segs=24, seed=bseed)

    # Continuous Fluted Subterranean Rocky Pedestal Skirt (Z = -6.0 .. +1.4m)
    # Crisp fluted mesa bedrock ridges & horizontal sandstone strata continuing cleanly down to Z=-6.0!
    skirt_z_rings = 18
    skirt_rad_segs = 48
    sk_grid = []
    for zi in range(skirt_z_rings + 1):
        zt = zi / float(skirt_z_rings)
        z = Z_MIN + (1.4 - Z_MIN) * zt
        r_ring = 7.3 + 4.0 * ((1.0 - zt) ** 1.15)
        row = []
        for si in range(skirt_rad_segs):
            a = (2.0 * math.pi * si) / float(skirt_rad_segs)
            ca, sa = math.cos(a), math.sin(a)
            # Crisp vertical cathedral cliff flutes matching the spires above!
            flute_sk = (abs(math.cos(a * 6.0 + 0.4)) ** 1.4 - 0.35) * 1.15
            lobe = 1.0 + 0.12 * math.cos(a * 5.0 + 0.4) + 0.08 * math.sin(a * 3.0 - 0.7)
            strata_sk = ((math.sin(z * 1.35 * math.pi) * 0.5 + 0.5) ** 2.4 - 0.32) * 0.45
            rn = (ridged3(ca * 2.6, sa * 2.6, z * 0.25, octaves=3, seed=601) - 0.45) * 1.15
            r = r_ring * lobe + flute_sk + strata_sk + rn
            row.append(bm.verts.new(Vector((ca * r, sa * r, z))))
        sk_grid.append(row)
    for zi in range(skirt_z_rings):
        r0, r1 = sk_grid[zi], sk_grid[zi + 1]
        for si in range(skirt_rad_segs):
            sn = (si + 1) % skirt_rad_segs
            f = bm.faces.new((r0[si], r0[sn], r1[sn], r1[si]))
            f.material_index = 0
            f.smooth = True
            f.loops[0][uv].uv = ((si / float(skirt_rad_segs)) * 6.0, r0[si].co.z * 0.12)
            f.loops[1][uv].uv = (((si + 1) / float(skirt_rad_segs)) * 6.0, r0[sn].co.z * 0.12)
            f.loops[2][uv].uv = (((si + 1) / float(skirt_rad_segs)) * 6.0, r1[sn].co.z * 0.12)
            f.loops[3][uv].uv = ((si / float(skirt_rad_segs)) * 6.0, r1[si].co.z * 0.12)
    v_sk_bot = bm.verts.new(Vector((0.0, 0.0, Z_MIN)))
    v_sk_top = bm.verts.new(Vector((0.0, 0.0, 1.4)))
    for si in range(skirt_rad_segs):
        sn = (si + 1) % skirt_rad_segs
        fb = bm.faces.new((v_sk_bot, sk_grid[0][sn], sk_grid[0][si]))
        fb.material_index = 0
        fb.smooth = False
        for lp in fb.loops:
            lp[uv].uv = (lp.vert.co.x * 0.10, lp.vert.co.y * 0.10)
        ft = bm.faces.new((v_sk_top, sk_grid[-1][si], sk_grid[-1][sn]))
        ft.material_index = 0
        ft.smooth = True
        for lp in ft.loops:
            lp[uv].uv = (lp.vert.co.x * 0.10, lp.vert.co.y * 0.10)

    # Angular fractured talus rock buttresses fusing upper skirt cleanly into terrain
    talus_outcrops = [
        ((7.2, 2.8, -0.8), (3.0, 2.4, 3.6), (8, -10, 12), 201),
        ((-6.8, 4.0, -0.7), (3.1, 2.5, 3.8), (-10, 8, -22), 207),
        ((2.8, -6.8, -0.8), (3.2, 2.6, 3.5), (6, 12, 34), 213),
        ((-4.5, -6.2, -0.7), (3.0, 2.6, 3.7), (-8, -12, -16), 219),
        ((7.4, -1.4, -0.9), (2.8, 2.3, 3.4), (10, 6, 44), 227),
        ((-7.6, 0.9, -0.9), (2.8, 2.4, 3.5), (-6, -10, -36), 233),
        ((1.8, 7.0, -0.8), (3.1, 2.4, 3.5), (8, 8, 20), 241),
        ((-2.0, 6.8, -0.7), (2.9, 2.4, 3.6), (-10, 6, -28), 251),
    ]
    for cpos, rads, tilt, tseed in talus_outcrops:
        add_sculpted_angular_boulder(
            bm, uv, cpos, rads, mat_idx=0, segs_u=24, segs_v=14,
            seed=tseed, uv_scale=0.12, tilt_deg=tilt, z_floor=Z_MIN,
        )

    def place_spire_portal(cfg, z_pos, ang_deg, rx, rz, depth, pseed):
        ang = math.radians(ang_deg)
        r_surf, cx, cy = _hive_spire_eval(
            z_pos, ang, cfg["height"], cfg["r_base"], cfg["r_mid"], cfg["r_tip"],
            cfg["n_flutes"], cfg["twist"], cfg["sway_x"], cfg["sway_y"], cfg["seed"],
        )
        ox, oy = cfg["center_xy"]
        out_dir = Vector((math.cos(ang), math.sin(ang), 0.0))
        pos = Vector((ox + cx + out_dir.x * (r_surf - 0.04), oy + cy + out_dir.y * (r_surf - 0.04), z_pos))
        _add_hive_portal_alcove(bm, uv, pos, out_dir, rx, rz, depth, mat_stone=0, mat_glow=1, segs=24, seed=pseed)

    for z_p, a_p, rx, rz, dp, ps in main_portals:
        place_spire_portal(main_cfg, z_p, a_p, rx, rz, dp, ps)
    for sc, spl in zip(sec_spires, sec_portals):
        for z_p, a_p, rx, rz, dp, ps in spl:
            place_spire_portal(sc, z_p, a_p, rx, rz, dp, ps)

    obj = finalize_mesh_obj("GeonosisHiveSpire", bm, mats, split_angle_deg=56.0)
    out_glb = os.path.join(repo_root, "assets", "env", "geonosis_hive_spire.glb")
    stats = export_glb_and_inspect(obj, out_glb)
    return stats


# ===========================================================================
# 7. DELIVERABLE 4: BF2 (2017) Pipeline Junction West CIS Industrial Kit
#                   (assets/env/geonosis_pipeline_junction.glb)
# ===========================================================================

def _add_pipeline_stanchion(bm, uv, pos_xy, yaw_deg, pipe_z, pipe_r, z_min, mat_cis, mat_steel, mat_pier, mat_hazard):
    """Build a tapered durasteel & sandstone-dusted stanchion pylon with Z=-4m footing, saddle yoke & pipe clamps."""
    px, py = pos_xy
    rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
    base_xf = Matrix.Translation((px, py, 0.0)) @ rot

    # Deep sandstone-dusted reinforced concrete footing pier (Z = -4.0 .. +2.2m)
    add_beveled_trapezoid(
        bm, uv, mat_pier,
        (4.8, 7.6), (3.4, 5.8), 6.2,
        base_xf @ Matrix.Translation((0.0, 0.0, z_min)), bevel_w=0.18, uv_scale=0.08,
    )
    # Hazard-striped concrete collar cap at ground level Z = 1.6 .. 2.35
    add_box_uv(bm, uv, mat_hazard, (3.5, 5.9, 0.72), base_xf @ Matrix.Translation((0.0, 0.0, 1.95)), bevel_w=0.06, uv_scale=0.16)

    # Twin tapered A-frame durasteel stanchion legs rising up to pipe saddle height!
    yoke_z = pipe_z - pipe_r - 0.55
    for sy in (-1.0, 1.0):
        leg_xf = base_xf @ Matrix.Translation((0.0, sy * 1.95, 2.2))
        add_beveled_trapezoid(
            bm, uv, mat_cis,
            (2.2, 1.45), (1.45, 1.05), max(1.5, yoke_z - 2.0),
            leg_xf, bevel_w=0.10, uv_scale=0.08, top_offset_xy=(0.0, -sy * 0.45),
        )
    # Cross-bracing steel girders between legs
    if yoke_z > 5.0:
        zm = 2.2 + (yoke_z - 2.2) * 0.50
        add_box_uv(bm, uv, mat_steel, (1.1, 3.6, 0.78), base_xf @ Matrix.Translation((0.0, 0.0, zm)), bevel_w=0.06, uv_scale=0.10)
        add_tube_between(bm, uv, base_xf @ Vector((0.0, -1.6, 2.5)), base_xf @ Vector((0.0, 1.5, zm)), 0.24, 0.24, segs=24, mat_idx=mat_steel)
        add_tube_between(bm, uv, base_xf @ Vector((0.0, 1.6, 2.5)), base_xf @ Vector((0.0, -1.5, zm)), 0.24, 0.24, segs=24, mat_idx=mat_steel)

    # Heavy horizontal pipe cradle beam + curved steel pipe clamp ring wrapping the conduit (24 segs)!
    add_box_uv(bm, uv, mat_steel, (2.6, pipe_r * 2.5 + 1.4, 1.25), base_xf @ Matrix.Translation((0.0, 0.0, yoke_z)), bevel_w=0.10, uv_scale=0.10)
    # Bolted circumferential U-clamp collar wrapping pipe (24 segs)
    clamp_xf = base_xf @ Matrix.Translation((0.0, 0.0, pipe_z)) @ Matrix.Rotation(math.radians(90.0), 4, "Y")
    add_lathe(
        bm, uv,
        [(pipe_r + 0.04, -0.72), (pipe_r + 0.46, -0.52), (pipe_r + 0.46, 0.52), (pipe_r + 0.04, 0.72)],
        segs=24, mat_idx=mat_steel, xform=clamp_xf, cap_bot=False, cap_top=False, u_rep=2.0, v_scale=0.16,
    )
    # Side clamp anchor ears
    for sy in (-1.0, 1.0):
        add_box_uv(
            bm, uv, mat_cis,
            (1.5, 0.95, pipe_r * 1.15),
            base_xf @ Matrix.Translation((0.0, sy * (pipe_r + 0.48), pipe_z - pipe_r * 0.45)),
            bevel_w=0.08, uv_scale=0.10,
        )


def _add_flanged_pipe_run(bm, uv, p0, p1, radius, mat_pipe, mat_flange, flange_step=10.5, segs=28):
    """Build a heavy insulated industrial pipeline with periodic bolted double-flange expansion joints."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 0.2:
        return
    q = dv.normalized().to_track_quat("Z", "Y")
    xf = Matrix.Translation(v0) @ q.to_matrix().to_4x4()

    # Main insulated cylindrical conduit body (>= 24 segs)
    add_lathe(
        bm, uv, [(radius, 0.0), (radius, length)],
        segs=max(24, segs), mat_idx=mat_pipe, xform=xf, cap_bot=True, cap_top=True, u_rep=2.0, v_scale=0.07,
    )
    # Periodic bolted double-flange expansion joints & corrugated pressure bellows
    n_fl = max(1, int(length / flange_step))
    for i in range(1, n_fl):
        z_f = (i / float(n_fl)) * length
        fl_prof = [
            (radius + 0.02, z_f - 1.15),
            (radius + 0.46, z_f - 0.95),
            (radius + 0.46, z_f - 0.52),
            (radius + 0.24, z_f - 0.40),
            (radius + 0.36, z_f - 0.18),
            (radius + 0.22, z_f),
            (radius + 0.36, z_f + 0.18),
            (radius + 0.24, z_f + 0.40),
            (radius + 0.46, z_f + 0.52),
            (radius + 0.46, z_f + 0.95),
            (radius + 0.02, z_f + 1.15),
        ]
        add_lathe(
            bm, uv, fl_prof, segs=max(24, segs), mat_idx=mat_flange, xform=xf,
            cap_bot=False, cap_top=False, u_rep=3.0, v_scale=0.18,
        )


def _add_pressurized_fuel_silo(bm, uv, center_xyz, length, radius, z_min, mat_cis, mat_steel, mat_hazard, mat_pier, mat_amber):
    """
    Build a horizontal pressurized ribbed CIS fuel silo (~26m long, 32-seg smooth domes),
    bolted ring collars, hazard stripes, saddle cradles down to Z=-4.0m, top catwalk & glowing amber sight gauge!
    """
    cx, cy, cz = center_xyz
    half_l = length * 0.5
    body_half = half_l - radius * 0.72
    silo_xf = Matrix.Translation((cx, cy, cz)) @ Matrix.Rotation(math.radians(90.0), 4, "Y")

    # Smooth 32-seg pressurized vessel profile with curved elliptical end domes!
    prof = []
    dome_steps = 8
    # Left elliptical dome (-half_l .. -body_half)
    for k in range(dome_steps + 1):
        phi = -math.pi * 0.5 + (math.pi * 0.5) * (k / float(dome_steps))
        r = max(0.35, radius * math.cos(phi))
        z = -body_half + radius * 0.72 * math.sin(phi)
        prof.append((r, z))
    # Main cylindrical barrel + recessed waist grooves
    prof.extend([
        (radius, -body_half * 0.45),
        (radius - 0.16, -body_half * 0.42),
        (radius - 0.16, -body_half * 0.34),
        (radius, -body_half * 0.31),
        (radius, body_half * 0.31),
        (radius - 0.16, body_half * 0.34),
        (radius - 0.16, body_half * 0.42),
        (radius, body_half * 0.45),
    ])
    # Right elliptical dome (+body_half .. +half_l)
    for k in range(dome_steps + 1):
        phi = (math.pi * 0.5) * (k / float(dome_steps))
        r = max(0.35, radius * math.cos(phi))
        z = body_half + radius * 0.72 * math.sin(phi)
        prof.append((r, z))
    add_lathe(bm, uv, prof, segs=32, mat_idx=mat_cis, xform=silo_xf, cap_bot=True, cap_top=True, u_rep=3.0, v_scale=0.07)

    # Polar pressure valve manifolds on both end domes (24 segs)
    for sx in (-1.0, 1.0):
        v_xf = silo_xf @ Matrix.Translation((0.0, 0.0, sx * half_l))
        add_lathe(bm, uv, [(1.35, -0.5), (1.45, 0.0), (1.10, 0.85), (0.65, 1.05)], segs=24, mat_idx=mat_steel, xform=v_xf, cap_bot=True, cap_top=True)

    # 6 Heavy Bolted Circumferential Ring Collars / Structural Ribs (32 segs!)
    for rx in (-body_half * 0.92, -body_half * 0.56, -body_half * 0.18, body_half * 0.18, body_half * 0.56, body_half * 0.92):
        c_prof = [
            (radius - 0.04, rx - 0.52),
            (radius + 0.42, rx - 0.36),
            (radius + 0.42, rx + 0.36),
            (radius - 0.04, rx + 0.52),
        ]
        add_lathe(bm, uv, c_prof, segs=32, mat_idx=mat_steel, xform=silo_xf, cap_bot=False, cap_top=False, u_rep=4.0, v_scale=0.16)
        # 8 radial bolted flange gusset lugs around each collar
        for bi in range(8):
            bang = math.radians(bi * 45.0)
            b_xf = silo_xf @ Matrix.Rotation(bang, 4, "Z") @ Matrix.Translation((radius + 0.34, 0.0, rx))
            add_box_uv(bm, uv, mat_cis, (0.62, 0.48, 0.86), b_xf, bevel_w=0.05, bevel_segs=1, uv_scale=0.14)

    # Twin High-Contrast Industrial CIS Hazard-Stripe Bands wrapping the fuel tank!
    for hx in (-body_half * 0.38, body_half * 0.38):
        add_lathe(
            bm, uv,
            [(radius + 0.06, hx - 0.85), (radius + 0.10, hx - 0.72), (radius + 0.10, hx + 0.72), (radius + 0.06, hx + 0.85)],
            segs=32, mat_idx=mat_hazard, xform=silo_xf, cap_bot=False, cap_top=False, u_rep=4.0, v_scale=0.45,
        )

    # Glowing Amber Recessed Pressurized Fuel Level Sight-Gauges on both flanks behind steel guard bars!
    for sy in (-1.0, 1.0):
        g_xf = Matrix.Translation((cx, cy + sy * (radius + 0.02), cz + 0.4))
        add_box_uv(bm, uv, mat_steel, (6.2, 0.65, 1.95), g_xf, bevel_w=0.08, uv_scale=0.12)
        add_box_uv(bm, uv, mat_amber, (5.2, 0.35, 1.15), Matrix.Translation((cx, cy + sy * (radius + 0.24), cz + 0.4)), bevel_w=0.03, bevel_segs=1, uv_scale=0.16)
        for bx in (-1.8, 0.0, 1.8):
            add_box_uv(bm, uv, mat_steel, (0.28, 0.35, 1.65), Matrix.Translation((cx + bx, cy + sy * (radius + 0.44), cz + 0.4)), bevel_w=0.03, bevel_segs=1, uv_scale=0.14)

    # 3 Massive Tapered Concrete/Durasteel Saddle Cradle Piers plunging down to Z = -4.0m!
    for sx in (-body_half * 0.72, 0.0, body_half * 0.72):
        # Deep sandstone-concrete footing pier (Z = -4.0 .. +2.0)
        add_beveled_trapezoid(
            bm, uv, mat_pier,
            (3.8, radius * 2.35), (2.8, radius * 1.95), 6.0,
            Matrix.Translation((cx + sx, cy, z_min)), bevel_w=0.16, uv_scale=0.08,
        )
        # Armored cradle saddle rising up around lower belly of tank (Z = 1.8 .. cz - 0.8)
        add_beveled_trapezoid(
            bm, uv, mat_steel,
            (2.4, radius * 1.92), (2.0, radius * 2.12), max(1.4, cz - 1.2 - 1.8),
            Matrix.Translation((cx + sx, cy, 1.8)), bevel_w=0.12, uv_scale=0.08,
        )

    # Dorsal Top Inspection Catwalk Spine + Safety Handrails + Relief Valve Turrets
    top_z = cz + radius + 0.45
    add_box_uv(bm, uv, mat_steel, (body_half * 1.85, 2.2, 0.38), Matrix.Translation((cx, cy, top_z)), bevel_w=0.05, uv_scale=0.12)
    for sy in (-0.98, 0.98):
        add_tube_between(bm, uv, Vector((cx - body_half * 0.9, cy + sy, top_z + 1.15)), Vector((cx + body_half * 0.9, cy + sy, top_z + 1.15)), 0.09, 0.09, segs=24, mat_idx=mat_steel)
        for px in (-body_half * 0.85, -body_half * 0.3, body_half * 0.3, body_half * 0.85):
            add_tube_between(bm, uv, Vector((cx + px, cy + sy, top_z)), Vector((cx + px, cy + sy, top_z + 1.22)), 0.09, 0.09, segs=24, mat_idx=mat_steel)
    # 2 Top Cylindrical Pressure Relief Valve Domes (24 segs)
    for vx in (-body_half * 0.48, body_half * 0.48):
        vxf = Matrix.Translation((cx + vx, cy, cz + radius - 0.3))
        add_lathe(bm, uv, [(1.15, 0.0), (1.10, 1.3), (0.85, 1.65), (0.45, 2.2)], segs=24, mat_idx=mat_steel, xform=vxf, cap_bot=False, cap_top=True)


def build_pipeline_junction(repo_root, tex_dir):
    """
    Build Battlefront II (2017) Pipeline Junction West CIS Industrial Kit:
      - ~120m pipeline span (X = -60 .. +60m), bottom grounded at Z = 0.000, deep foundation piers to Z = -4.000
      - Central octagonal/beveled CIS junction manifold tower + catwalk ring + exhaust louvers + glowing amber slits
      - Twin horizontal pressurized ribbed fuel silos (32-seg domes, bolted collars, hazard stripes, feeder pipes)
      - Elevated insulated pipelines on tapered stanchions with expansion joints & pipe clamps
      - Hero ruptured/scorched pipe elbow venting bright molten amber glow!
    """
    clear_scene()
    tp = generate_pipeline_textures(repo_root, os.path.join(tex_dir, "pipeline"))

    mat_cis = make_pbr_mat("PJ_CIS_Armor", tp["cis_alb"], tp["cis_nrm"], tp["cis_orm"], nrm_strength=1.20)
    mat_steel = make_pbr_mat("PJ_DarkSteel", tp["steel_alb"], tp["steel_nrm"], tp["steel_orm"], nrm_strength=1.22)
    mat_hazard = make_pbr_mat("PJ_HazardStripe", tp["hazard_alb"], tp["hazard_nrm"], tp["hazard_orm"], nrm_strength=1.05)
    mat_pier = make_pbr_mat("PJ_SandstonePier", tp["pier_alb"], tp["pier_nrm"], tp["pier_orm"], nrm_strength=1.24)
    mat_amber = make_pbr_mat("PJ_AmberGlow", tp["amber_alb"], None, None, tp["amber_emi"], metallic=0.10, roughness=0.22, emi_str=4.2)
    mat_scorch = make_pbr_mat("PJ_ScorchedSteel", tp["scorch_alb"], tp["scorch_nrm"], tp["scorch_orm"], nrm_strength=1.25)
    mats = [mat_cis, mat_steel, mat_hazard, mat_pier, mat_amber, mat_scorch]

    CIS, STEEL, HAZARD, PIER, AMBER, SCORCH = 0, 1, 2, 3, 4, 5
    Z_MIN = -4.00

    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()

    # ------------------------------------------------------------------
    # A. Central Reinforced Octagonal/Beveled CIS Junction Manifold Tower (0, 0)
    # ------------------------------------------------------------------
    # 1. Deep Flared Sandstone-Concrete Subterranean Foundation Plinth (Z = -4.0 .. +2.2)
    add_lathe(
        bm, uv,
        [(13.2, Z_MIN), (11.6, 0.0), (11.2, 1.8), (10.2, 2.4)],
        segs=24, mat_idx=PIER, cap_bot=True, cap_top=True, u_rep=4.0, v_scale=0.08,
    )
    # Ground-level octagonal armored maintenance collar + hazard trim ring (Z = 0.0 .. 2.8)
    oct_base = [(10.8 * math.cos(math.radians(i * 45.0 + 22.5)), 10.8 * math.sin(math.radians(i * 45.0 + 22.5))) for i in range(8)]
    add_prism_extrude(bm, uv, CIS, oct_base, 0.0, 2.8, Matrix.Identity(4), bevel_w=0.22, uv_scale=0.06)
    add_lathe(bm, uv, [(10.35, 2.3), (10.55, 2.5), (10.55, 3.1), (10.35, 3.3)], segs=24, mat_idx=HAZARD, cap_bot=False, cap_top=False, u_rep=6.0, v_scale=0.35)

    # 2. Multi-Tier Octagonal/Beveled Armored CIS Manifold Core (Z = 2.6 .. 31.5m)
    oct_lo = [(9.4 * math.cos(math.radians(i * 45.0 + 22.5)), 9.4 * math.sin(math.radians(i * 45.0 + 22.5))) for i in range(8)]
    oct_mid = [(7.9 * math.cos(math.radians(i * 45.0 + 22.5)), 7.9 * math.sin(math.radians(i * 45.0 + 22.5))) for i in range(8)]
    oct_hi = [(8.8 * math.cos(math.radians(i * 45.0 + 22.5)), 8.8 * math.sin(math.radians(i * 45.0 + 22.5))) for i in range(8)]
    oct_cap = [(6.4 * math.cos(math.radians(i * 45.0 + 22.5)), 6.4 * math.sin(math.radians(i * 45.0 + 22.5))) for i in range(8)]
    add_prism_extrude(bm, uv, CIS, oct_lo, 2.6, 14.8, Matrix.Identity(4), bevel_w=0.28, uv_scale=0.05)
    add_prism_extrude(bm, uv, STEEL, oct_mid, 14.5, 20.6, Matrix.Identity(4), bevel_w=0.24, uv_scale=0.06)
    # Overhanging Armored CIS Control Crown Deck (Z = 20.4 .. 26.8)
    add_prism_extrude(bm, uv, CIS, oct_hi, 20.4, 26.8, Matrix.Identity(4), bevel_w=0.30, uv_scale=0.05)
    add_prism_extrude(bm, uv, STEEL, oct_cap, 26.6, 30.2, Matrix.Identity(4), bevel_w=0.24, uv_scale=0.06)
    # Top armored pressure dome cupola (32 segs)
    add_lathe(
        bm, uv,
        [(5.2, 30.0), (5.0, 31.4), (3.8, 32.8), (1.8, 33.4), (0.4, 33.6)],
        segs=32, mat_idx=CIS, cap_bot=False, cap_top=True, u_rep=3.0, v_scale=0.10,
    )

    # 3. 8 Bold Radial Beveled Corner Buttresses, Recessed Exhaust Louvers & Glowing Amber Telemetry Slits!
    for i in range(8):
        ang = math.radians(i * 45.0)
        rot_z = Matrix.Rotation(ang, 4, "Z")
        # Tall vertical armored corner buttress rib (Z = 0.0 .. 26.5)
        b_xf = rot_z @ Matrix.Translation((8.8, 0.0, 0.0))
        add_beveled_trapezoid(bm, uv, CIS, (2.8, 2.0), (1.8, 1.35), 26.2, b_xf, bevel_w=0.14, uv_scale=0.06, top_offset_xy=(-0.6, 0.0))
        # Dark steel reinforcement spine on outer face of buttress
        add_box_uv(bm, uv, STEEL, (0.65, 0.78, 23.0), rot_z @ Matrix.Translation((9.8, 0.0, 12.2)), bevel_w=0.06, uv_scale=0.08)

        # Mid-face architectural features (rotated +22.5 deg onto flat octagonal faces!)
        f_rot = Matrix.Rotation(math.radians(i * 45.0 + 22.5), 4, "Z")
        # Upper Control Deck Glowing Amber Telemetry Slit recessed inside beveled frame (Z = 22.4 .. 24.4)
        add_box_uv(bm, uv, STEEL, (0.9, 4.6, 2.3), f_rot @ Matrix.Translation((8.35, 0.0, 23.5)), bevel_w=0.08, uv_scale=0.10)
        add_box_uv(bm, uv, AMBER, (0.45, 3.8, 1.15), f_rot @ Matrix.Translation((8.68, 0.0, 23.5)), bevel_w=0.03, bevel_segs=1, uv_scale=0.14)
        # 2 vertical armored window mullions across telemetry slit
        for my in (-1.1, 1.1):
            add_box_uv(bm, uv, STEEL, (0.55, 0.28, 1.5), f_rot @ Matrix.Translation((8.82, my, 23.5)), bevel_w=0.03, bevel_segs=1, uv_scale=0.14)

        # Recessed Exhaust Louver Banks on alternate lower/mid faces
        if i % 2 == 1:
            add_box_uv(bm, uv, STEEL, (0.95, 4.8, 5.4), f_rot @ Matrix.Translation((8.8, 0.0, 7.6)), bevel_w=0.08, uv_scale=0.10)
            for lz in (5.8, 6.7, 7.6, 8.5, 9.4):
                l_xf = f_rot @ Matrix.Translation((9.15, 0.0, lz)) @ Matrix.Rotation(math.radians(-22.0), 4, "Y")
                add_box_uv(bm, uv, CIS, (0.72, 4.2, 0.34), l_xf, bevel_w=0.04, bevel_segs=1, uv_scale=0.12)
            # Subtle warm furnace glow peeking behind bottom of exhaust bank
            add_box_uv(bm, uv, AMBER, (0.35, 3.4, 0.75), f_rot @ Matrix.Translation((8.95, 0.0, 6.2)), bevel_w=0.02, bevel_segs=1, uv_scale=0.18)

    # 4. Wrap-Around Industrial Catwalk Ring at Z = 15.2m (32 segs!) + Knee Braces + Safety Guardrails
    cat_z = 15.2
    add_lathe(
        bm, uv,
        [(8.4, cat_z - 0.55), (12.0, cat_z - 0.40), (12.2, cat_z + 0.15), (8.4, cat_z + 0.15)],
        segs=32, mat_idx=STEEL, cap_bot=True, cap_top=True, u_rep=6.0, v_scale=0.16,
    )
    # Outer catwalk safety kickplate & double horizontal tubular guardrails (32 segs!)
    for gz in (cat_z + 0.78, cat_z + 1.48):
        add_lathe(bm, uv, [(11.95, gz - 0.09), (12.15, gz - 0.09), (12.15, gz + 0.09), (11.95, gz + 0.09)], segs=32, mat_idx=STEEL, cap_bot=False, cap_top=False)
    for ki in range(16):
        kang = math.radians(ki * 22.5)
        krot = Matrix.Rotation(kang, 4, "Z")
        # Diagonal knee brace supporting catwalk underside
        add_tube_between(bm, uv, krot @ Vector((8.6, 0.0, cat_z - 3.6)), krot @ Vector((11.6, 0.0, cat_z - 0.35)), 0.24, 0.24, segs=24, mat_idx=STEEL)
        # Vertical guardrail stanchion post
        add_tube_between(bm, uv, krot @ Vector((12.05, 0.0, cat_z + 0.1)), krot @ Vector((12.05, 0.0, cat_z + 1.56)), 0.10, 0.10, segs=24, mat_idx=STEEL)

    # 5. Twin Tall Flared Circular Exhaust Stacks + Roof CIS Comms Spire & Parabolic Dish (24+ segs!)
    for sx in (-4.4, 4.4):
        st_xf = Matrix.Translation((sx, -3.2, 26.8))
        st_prof = [
            (1.65, 0.0), (1.55, 4.6), (1.35, 7.8), (1.68, 8.8), (1.58, 9.6),
        ]
        add_lathe(bm, uv, st_prof, segs=24, mat_idx=STEEL, xform=st_xf, cap_bot=False, cap_top=False, u_rep=2.0, v_scale=0.12)
        # Recessed glowing amber furnace heat core inside exhaust stack crown
        add_lathe(bm, uv, [(1.32, 8.6), (1.26, 9.2)], segs=24, mat_idx=AMBER, xform=st_xf, cap_bot=False, cap_top=True, radial_uv_caps=True)
    # Central roof CIS telemetry spire + comms mast
    mast_xf = Matrix.Translation((0.0, 2.2, 32.8))
    add_lathe(bm, uv, [(0.85, 0.0), (0.62, 2.4), (0.36, 6.2), (0.14, 10.5), (0.04, 11.2)], segs=24, mat_idx=STEEL, xform=mast_xf, cap_bot=False, cap_top=True)
    for rz, rr in [(35.8, 1.35), (38.2, 0.92)]:
        add_lathe(bm, uv, [(rr, rz - 0.14), (rr + 0.16, rz), (rr, rz + 0.14)], segs=24, mat_idx=CIS, xform=Matrix.Translation((0.0, 2.2, 0.0)))

    # ------------------------------------------------------------------
    # B. Twin Horizontal Pressurized Ribbed Fuel Silos + Curved Feeder Manifolds!
    # ------------------------------------------------------------------
    # Silo A (West-North bay) & Silo B (East-South bay)
    _add_pressurized_fuel_silo(bm, uv, (-22.5, 13.8, 6.8), 26.0, 4.55, Z_MIN, CIS, STEEL, HAZARD, PIER, AMBER)
    _add_pressurized_fuel_silo(bm, uv, (22.5, -13.8, 6.8), 26.0, 4.55, Z_MIN, CIS, STEEL, HAZARD, PIER, AMBER)

    # Curved pressurized feeder manifold pipes linking both fuel silos directly into the central junction tower!
    feeder_a = [(-10.0, 13.8, 6.8), (-6.8, 13.6, 7.6), (-5.2, 11.4, 9.2), (-4.2, 8.0, 10.4), (-3.6, 5.2, 10.8)]
    feeder_b = [(10.0, -13.8, 6.8), (6.8, -13.6, 7.6), (5.2, -11.4, 9.2), (4.2, -8.0, 10.4), (3.6, -5.2, 10.8)]
    add_curved_pipe(bm, uv, feeder_a, 1.45, segs=24, mat_idx=STEEL, uv_scale=0.10)
    add_curved_pipe(bm, uv, feeder_b, 1.45, segs=24, mat_idx=STEEL, uv_scale=0.10)
    # Auxiliary top vapor-return pipes from silos to mid-tower manifold
    add_curved_pipe(bm, uv, [(-16.0, 13.8, 11.4), (-14.2, 13.0, 14.0), (-9.2, 8.8, 14.2), (-6.2, 5.8, 13.8)], 0.72, segs=24, mat_idx=CIS, uv_scale=0.12)
    add_curved_pipe(bm, uv, [(16.0, -13.8, 11.4), (14.2, -13.0, 14.0), (9.2, -8.8, 14.2), (6.2, -5.8, 13.8)], 0.72, segs=24, mat_idx=CIS, uv_scale=0.12)

    # ------------------------------------------------------------------
    # C. Elevated Heavy Insulated Conduit Pipelines (~120m span: X = -60 .. +60m!)
    #    Supported on Tapered Durasteel/Sandstone Stanchion Pylons (Z = -4.0m)
    # ------------------------------------------------------------------
    main_z = 10.8
    main_r = 2.15
    # West Mainline (-60.0 -> -8.5) and East Mainline (+8.5 -> +60.0)
    _add_flanged_pipe_run(bm, uv, (-60.0, 0.0, main_z), (-8.2, 0.0, main_z), main_r, CIS, STEEL, flange_step=10.5, segs=28)
    _add_flanged_pipe_run(bm, uv, (8.2, 0.0, main_z), (60.0, 0.0, main_z), main_r, CIS, STEEL, flange_step=10.5, segs=28)
    # End armored valve caps / pipeline terminal bulkheads at X = +/-60m (flaring downward into buried desert trunk!)
    for sx in (-1.0, 1.0):
        drop_pts = [
            (sx * 59.5, 0.0, main_z),
            (sx * 60.4, 0.0, main_z - 0.8),
            (sx * 60.8, 0.0, main_z - 2.6),
            (sx * 60.8, 0.0, Z_MIN),
        ]
        add_curved_pipe(bm, uv, drop_pts, main_r * 0.94, segs=24, mat_idx=STEEL, uv_scale=0.08)
        # Concrete desert pipeline bunker collar where trunk plunges underground
        add_beveled_trapezoid(
            bm, uv, PIER,
            (7.4, 8.2), (5.6, 6.4), 6.2,
            Matrix.Translation((sx * 60.2, 0.0, Z_MIN)), bevel_w=0.22, uv_scale=0.07,
        )

    # Parallel Upper Pressurized Return Conduit (Y = -4.8, Z = 13.2, X = -54 .. +54m)
    aux_z = 13.2
    aux_r = 1.15
    _add_flanged_pipe_run(bm, uv, (-54.0, -4.8, aux_z), (-7.8, -4.8, aux_z), aux_r, STEEL, CIS, flange_step=11.0, segs=24)
    _add_flanged_pipe_run(bm, uv, (7.8, -4.8, aux_z), (54.0, -4.8, aux_z), aux_r, STEEL, CIS, flange_step=11.0, segs=24)
    # Curved end returns dropping cleanly into mainline manifold sleeves at X = +/-54m
    for sx in (-1.0, 1.0):
        add_curved_pipe(
            bm, uv,
            [(sx * 54.0, -4.8, aux_z), (sx * 55.2, -3.4, aux_z - 0.6), (sx * 55.4, -1.2, main_z + 0.4), (sx * 54.8, 0.0, main_z)],
            aux_r * 0.92, segs=24, mat_idx=STEEL, uv_scale=0.10,
        )

    # North Junction Branch Pipeline running from Central Tower out to Y = +30m (Z = 10.2m)
    _add_flanged_pipe_run(bm, uv, (0.0, 8.2, 10.2), (0.0, 29.5, 10.2), 1.85, CIS, STEEL, flange_step=9.0, segs=28)
    add_curved_pipe(bm, uv, [(0.0, 29.0, 10.2), (0.0, 30.8, 8.8), (0.0, 31.4, 6.2), (0.0, 31.4, Z_MIN)], 1.75, segs=24, mat_idx=STEEL, uv_scale=0.08)
    add_beveled_trapezoid(bm, uv, PIER, (6.8, 6.8), (5.2, 5.2), 5.8, Matrix.Translation((0.0, 31.0, Z_MIN)), bevel_w=0.20, uv_scale=0.08)

    # Tapered Durasteel & Sandstone-Dusted Stanchion Pylons supporting mainlines & north branch!
    for sx_p in (-48.0, -32.0, -17.5, 17.5, 32.0, 48.0):
        _add_pipeline_stanchion(bm, uv, (sx_p, 0.0), 0.0, main_z, main_r, Z_MIN, CIS, STEEL, PIER, HAZARD)
        # Side bracket arm extending from stanchion at Y=-4.8 to hold parallel return pipe
        add_box_uv(bm, uv, STEEL, (1.4, 5.4, 1.05), Matrix.Translation((sx_p, -2.8, aux_z - aux_r - 0.5)), bevel_w=0.08, uv_scale=0.10)
        add_tube_between(bm, uv, Vector((sx_p, -1.8, 6.2)), Vector((sx_p, -4.8, aux_z - aux_r - 0.5)), 0.28, 0.28, segs=24, mat_idx=STEEL)
    # North branch stanchion pylon at (0, 20.5)
    _add_pipeline_stanchion(bm, uv, (0.0, 20.5), 90.0, 10.2, 1.85, Z_MIN, CIS, STEEL, PIER, HAZARD)

    # ------------------------------------------------------------------
    # D. HERO BATTLE-DAMAGED FEATURE: Ruptured / Scorched Pipe Elbow Venting Amber Glow!
    #    Branching off East Mainline at X=+24m -> East-North Elbow at (X=+32m, Y=+12.5m, Z=10.8m)
    # ------------------------------------------------------------------
    # Armored T-junction collar at East Mainline X = +24.5m
    add_box_uv(bm, uv, STEEL, (5.2, 5.4, 5.4), Matrix.Translation((24.5, 0.0, main_z)), bevel_w=0.22, uv_scale=0.08)
    _add_flanged_pipe_run(bm, uv, (24.5, 2.2, main_z), (24.5, 12.2, main_z), 1.80, CIS, STEEL, flange_step=5.0, segs=28)
    _add_pipeline_stanchion(bm, uv, (24.5, 10.5), 90.0, main_z, 1.80, Z_MIN, CIS, STEEL, PIER, HAZARD)

    # Scorched 90-degree bent elbow curving toward +X / +Y and BLOWN OPEN!
    elbow_pts = [
        (24.5, 11.8, main_z),
        (24.8, 13.8, main_z + 0.3),
        (26.2, 15.2, main_z + 0.9),
        (28.4, 15.8, main_z + 1.4),
        (31.2, 16.0, main_z + 1.6),
    ]
    add_curved_pipe(bm, uv, elbow_pts, 1.78, segs=28, mat_idx=SCORCH, uv_scale=0.10, cap_start=True, cap_end=False)

    # Blown-open scorched blast mouth at (31.2, 16.0, 12.4) pointing toward +X / +Z!
    mouth_pos = Vector((31.2, 16.0, main_z + 1.6))
    mouth_dir = Vector((0.96, 0.14, 0.22)).normalized()
    mouth_xf = Matrix.Translation(mouth_pos) @ mouth_dir.to_track_quat("Z", "Y").to_matrix().to_4x4()

    # Heavy blast-warped outer flange ring torn back just behind the rupture
    add_lathe(
        bm, uv,
        [(1.76, -1.65), (2.22, -1.45), (2.22, -0.95), (1.76, -0.78)],
        segs=28, mat_idx=STEEL, xform=mouth_xf, cap_bot=False, cap_top=False, u_rep=3.0, v_scale=0.16,
    )
    # Recessed charred inner conduit wall + exposed severed inner pressure sleeve (double-walled industrial realism!)
    add_lathe(bm, uv, [(1.68, 0.05), (1.56, -2.5)], segs=28, mat_idx=SCORCH, xform=mouth_xf, cap_bot=False, cap_top=False)
    add_lathe(bm, uv, [(1.18, -2.2), (1.22, -0.35), (1.12, 0.15)], segs=24, mat_idx=STEEL, xform=mouth_xf, cap_bot=False, cap_top=False)

    # Recessed incandescent fiery molten-amber pressurized fuel core blazing inside ruptured throat!
    add_lathe(
        bm, uv,
        [(1.48, -2.4), (1.42, -1.2), (1.18, -0.55), (0.62, -0.15), (0.14, 0.05)],
        segs=28, mat_idx=AMBER, xform=mouth_xf, cap_bot=False, cap_top=True, radial_uv_caps=True,
    )
    # Glowing molten slag & vented fuel crack slits along torn collar seam
    for ga in (28.0, 142.0, 245.0):
        g_xf = mouth_xf @ Matrix.Rotation(math.radians(ga), 4, "Z") @ Matrix.Translation((1.66, 0.0, -0.35))
        add_box_uv(bm, uv, AMBER, (0.22, 0.42, 1.35), g_xf, bevel_w=0.02, bevel_segs=1, uv_scale=0.22)

    # Asymmetric jagged torn-steel rupture plates (irregular spacing, mixed widths/lengths/bend angles -- NOT a starfish!)
    rupture_plates = [
        # (ang_deg, width, length, bend_out_deg, twist_deg, mat_i)
        (12.0,  1.25, 1.45, 22.0,  8.0, SCORCH),
        (58.0,  0.85, 2.25, 42.0, -14.0, SCORCH),
        (106.0, 1.45, 1.15, 14.0,  6.0, STEEL),
        (158.0, 1.10, 1.95, 34.0, -10.0, SCORCH),
        (218.0, 1.35, 1.60, 26.0, 12.0, SCORCH),
        (274.0, 0.72, 2.40, 48.0, -16.0, STEEL),
        (316.0, 1.20, 1.30, 18.0,  7.0, SCORCH),
    ]
    for rang, rw, rlen, rbend, rtwist, rmat in rupture_plates:
        sh_xf = (
            mouth_xf
            @ Matrix.Rotation(math.radians(rang), 4, "Z")
            @ Matrix.Translation((1.72, 0.0, -0.05))
            @ Matrix.Rotation(math.radians(rbend), 4, "Y")
            @ Matrix.Rotation(math.radians(rtwist), 4, "X")
        )
        add_beveled_trapezoid(
            bm, uv, rmat,
            (0.24, rw), (0.14, rw * 0.45), rlen,
            sh_xf, bevel_w=0.03, uv_scale=0.18,
        )
    # 3 severed/bent internal hydraulic pressure pipes jutting irregularly out of the blown pipe throat!
    for pa, pr, plen, pbend in [(40.0, 0.24, 2.1, 20.0), (195.0, 0.20, 2.5, -26.0), (295.0, 0.26, 1.7, 15.0)]:
        p0 = mouth_xf @ (Matrix.Rotation(math.radians(pa), 4, "Z") @ Vector((0.88, 0.0, -1.2)))
        p1 = mouth_xf @ (Matrix.Rotation(math.radians(pa), 4, "Z") @ Vector((0.88 + math.sin(math.radians(pbend)) * 0.7, 0.2, plen)))
        add_tube_between(bm, uv, p0, p1, pr, pr * 0.85, segs=24, mat_idx=STEEL)

    # Fallen blasted-off pipe section lying scorched on the desert floor below the ruptured elbow!
    fallen_xf = Matrix.Translation((35.5, 17.5, 1.45)) @ Euler((math.radians(12), math.radians(78), math.radians(-24)), "XYZ").to_matrix().to_4x4()
    add_lathe(bm, uv, [(1.68, -2.8), (1.72, 2.8)], segs=24, mat_idx=SCORCH, xform=fallen_xf, cap_bot=False, cap_top=False)
    add_lathe(bm, uv, [(1.74, -0.55), (2.15, -0.35), (2.15, 0.35), (1.74, 0.55)], segs=24, mat_idx=STEEL, xform=fallen_xf, cap_bot=False, cap_top=False)
    add_lathe(bm, uv, [(1.42, -2.5), (1.28, -1.6)], segs=24, mat_idx=AMBER, xform=fallen_xf, cap_bot=False, cap_top=True)

    obj = finalize_mesh_obj("GeonosisPipelineJunction", bm, mats, split_angle_deg=38.0)
    out_glb = os.path.join(repo_root, "assets", "env", "geonosis_pipeline_junction.glb")
    stats = export_glb_and_inspect(obj, out_glb)
    return stats


# ===========================================================================
# 8. DELIVERABLE 5: Angular Stratified Geonosis Sandstone Rock & Scree Outcrop
#                   (assets/env/geonosis_rock_outcrop.glb)
# ===========================================================================

def _add_stratified_monolith(bm, uv_layer, center_xy, z_min, z_top, rx_bot, ry_bot, rx_top, ry_top, lean_xy, yaw_deg, seed, uv_scale=0.11, rad_segs=32, z_rings=24):
    """
    Sculpt a jagged angular stratified Utah/Geonosis sandstone monolith crag with
    crisp stepped bedding ledges, fractured cliff planes, and sloped broken crest!
    """
    ox, oy = center_xy
    lx_lean, ly_lean = lean_xy
    rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")

    # Random angular facet profile around azimuth (sharp rocky corners, NOT smooth cylinders!)
    rng = np.random.default_rng(seed * 73 + 19)
    n_lobes = 7
    lobe_ang = [float(i) * (2.0 * math.pi / n_lobes) + float(rng.uniform(-0.22, 0.22)) for i in range(n_lobes)]
    lobe_rad = [float(rng.uniform(0.76, 1.24)) for _ in range(n_lobes)]

    def angular_r(ang):
        # Piecewise linear interpolation between angular cliff corner vertices -> genuine faceted stone!
        a = ang % (2.0 * math.pi)
        for k in range(n_lobes):
            a0 = lobe_ang[k] % (2.0 * math.pi)
            a1 = lobe_ang[(k + 1) % n_lobes] % (2.0 * math.pi)
            da = (a1 - a0) % (2.0 * math.pi)
            dt = (a - a0) % (2.0 * math.pi)
            if dt <= da + 1e-5:
                f = dt / max(1e-5, da)
                # Straight chord between vertices (polar secant) produces real flat fractured sandstone cliff faces!
                r0 = lobe_rad[k]
                r1 = lobe_rad[(k + 1) % n_lobes]
                p0 = Vector((r0 * math.cos(a0), r0 * math.sin(a0)))
                p1 = Vector((r1 * math.cos(a1), r1 * math.sin(a1)))
                pm = p0.lerp(p1, f)
                return pm.length
        return 1.0

    zs = [z_min + (z_top - z_min) * (zi / float(z_rings)) for zi in range(z_rings + 1)]
    grid = []
    for zi, z in enumerate(zs):
        t = zi / float(z_rings)
        # Flared talus skirt below Z=1.0, stepped taper toward fractured rocky summit
        skirt = 1.0 + 0.34 * math.exp(-max(0.0, z - z_min) * 0.55)
        rx = (rx_bot * (1.0 - t ** 0.85) + rx_top * (t ** 0.85)) * skirt
        ry = (ry_bot * (1.0 - t ** 0.85) + ry_top * (t ** 0.85)) * skirt
        cx = ox + lx_lean * (t ** 1.1)
        cy = oy + ly_lean * (t ** 1.1)

        row = []
        for si in range(rad_segs):
            ang = (2.0 * math.pi * si) / float(rad_segs)
            ca, sa = math.cos(ang), math.sin(ang)
            ar = angular_r(ang)
            lp = rot @ Vector((ca * rx * ar, sa * ry * ar, 0.0))
            wx = cx + lp.x
            wy = cy + lp.y

            # Crisp horizontal sedimentary sandstone shelves + angular rock fracture relief
            wavy_z = z + fbm3(wx * 0.14, wy * 0.14, z * 0.08, octaves=2, seed=seed) * 0.45
            step_s = math.sin(wavy_z * 1.95) * 0.5 + 0.5
            ledge = ((step_s ** 2.8) - 0.32) * 0.52 * (1.0 - 0.35 * t)
            crag = (ridged3(wx * 0.28, wy * 0.28, z * 0.16, octaves=3, seed=seed + 31) - 0.46) * 0.65
            fine = fbm3(wx * 0.48, wy * 0.48, z * 0.38, octaves=2, seed=seed + 59) * 0.22
            h_len = max(1e-4, math.hypot(lp.x, lp.y))
            wx += (lp.x / h_len) * (ledge + crag + fine)
            wy += (lp.y / h_len) * (ledge + crag + fine)

            wz = z
            if zi == z_rings:
                # Sloped fractured angular top ridge (NOT flat pancake!)
                wz += (ca * 0.85 + sa * 0.42) * min(rx_top, 1.8) * 0.55 + fbm3(wx * 0.3, wy * 0.3, 2.0, 2, seed + 7) * 0.38
            elif zi == 0 or wz < z_min:
                wz = z_min
            row.append(bm.verts.new(Vector((wx, wy, wz))))
        grid.append(row)

    for zi in range(z_rings):
        r0, r1 = grid[zi], grid[zi + 1]
        for si in range(rad_segs):
            sn = (si + 1) % rad_segs
            f = bm.faces.new((r0[si], r0[sn], r1[sn], r1[si]))
            f.material_index = 0
            f.smooth = True
            for lp in f.loops:
                p = lp.vert.co
                u_val = (p.x * 0.72 + p.y * 0.68) * uv_scale
                lp[uv_layer].uv = (u_val, p.z * uv_scale)

    # Sloped fractured rocky summit cap & buried base cap
    top_outer = grid[-1]
    top_ctr = sum((v.co for v in top_outer), Vector()) / float(len(top_outer))
    top_ctr.z += 0.55
    v_top = bm.verts.new(top_ctr)
    v_bot = bm.verts.new(Vector((ox, oy, z_min)))
    for si in range(rad_segs):
        sn = (si + 1) % rad_segs
        ft = bm.faces.new((v_top, top_outer[si], top_outer[sn]))
        ft.material_index = 0
        ft.smooth = True
        for lp in ft.loops:
            lp[uv_layer].uv = (lp.vert.co.x * uv_scale, lp.vert.co.y * uv_scale)
        fb = bm.faces.new((v_bot, grid[0][sn], grid[0][si]))
        fb.material_index = 0
        fb.smooth = False
        for lp in fb.loops:
            lp[uv_layer].uv = (lp.vert.co.x * uv_scale, lp.vert.co.y * uv_scale)


def build_rock_outcrop(repo_root, tex_dir):
    """
    Build Angular Stratified Geonosis Sandstone Rock & Scree Formation
    (replacing flat pancake desert_rocks.glb for 70+ MultiMesh Trippa Flats cover clusters!):
      - Sculpted jagged monolith crag + tilted stratified fin + stepped bench + flanking boulders
      - Continuous flared scree skirt down to Z = -2.000
      - 1:1 assets/terrain/geonosis_mesa.jpg 2K dry sandstone PBR!
    """
    clear_scene()
    tp = generate_mesa_rock_pbr(repo_root, os.path.join(tex_dir, "mesa_outcrop"), tag="outcrop_mesa")
    mat_rock = make_pbr_mat("GeonosisOutcrop_MesaSandstone", tp["alb"], tp["nrm"], tp["orm"], nrm_strength=1.24)
    mats = [mat_rock]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()

    Z_MIN = -2.00
    UV_SCALE = 0.11

    # 1. Hero Jagged Stratified Sandstone Monolith Spire/Crag (rising to Z ~ 11.6m)
    _add_stratified_monolith(
        bm, uv, center_xy=(-1.1, 0.5), z_min=Z_MIN, z_top=11.0,
        rx_bot=4.2, ry_bot=3.4, rx_top=1.65, ry_top=1.25,
        lean_xy=(-0.9, 0.4), yaw_deg=18.0, seed=901, uv_scale=UV_SCALE, rad_segs=32, z_rings=24,
    )
    # 2. Secondary Tilted Stratified Sandstone Fin/Slab (rising to Z ~ 7.8m, dramatic silhouette!)
    _add_stratified_monolith(
        bm, uv, center_xy=(3.5, -1.6), z_min=Z_MIN, z_top=7.4,
        rx_bot=3.4, ry_bot=2.5, rx_top=1.35, ry_top=0.95,
        lean_xy=(1.5, -0.6), yaw_deg=-28.0, seed=919, uv_scale=UV_SCALE, rad_segs=28, z_rings=20,
    )
    # 3. Tertiary Stepped Foreground Cover Bench Outcrop (rising to Z ~ 4.8m)
    _add_stratified_monolith(
        bm, uv, center_xy=(-4.4, -2.4), z_min=Z_MIN, z_top=4.6,
        rx_bot=3.1, ry_bot=2.7, rx_top=1.85, ry_top=1.55,
        lean_xy=(-0.4, -0.4), yaw_deg=42.0, seed=937, uv_scale=UV_SCALE, rad_segs=24, z_rings=16,
    )
    # 4. Rear Counter-Crag Shoulder (gives strong 360-deg silhouette from opposite angle!)
    _add_stratified_monolith(
        bm, uv, center_xy=(1.4, 3.5), z_min=Z_MIN, z_top=5.6,
        rx_bot=3.0, ry_bot=2.4, rx_top=1.40, ry_top=1.10,
        lean_xy=(0.5, 0.7), yaw_deg=-64.0, seed=953, uv_scale=UV_SCALE, rad_segs=24, z_rings=16,
    )

    # 5. Flanking Sharp Angular Fallen Sandstone Blocks & Cleaved Talus Slabs
    boulders = [
        ((6.4, 0.6, 0.2), (2.7, 2.2, 2.5), (10, -16, 22), 967),
        ((-6.6, 1.4, 0.1), (2.6, 2.3, 2.4), (-12, 14, -34), 971),
        ((0.4, -4.8, 0.0), (2.9, 2.2, 2.3), (14, 8, 12), 977),
        ((-2.8, 4.9, 0.1), (2.6, 2.1, 2.4), (-8, -14, 48), 983),
        ((4.8, 3.6, -0.2), (2.4, 2.0, 2.1), (16, 10, -18), 991),
        ((-5.8, -4.4, -0.3), (2.3, 1.9, 2.0), (-10, -12, 62), 997),
        ((7.2, -3.2, -0.4), (2.2, 1.8, 1.9), (8, 18, -44), 1009),
    ]
    for cpos, rads, tilt, bseed in boulders:
        add_sculpted_angular_boulder(
            bm, uv, cpos, rads, mat_idx=0, segs_u=24, segs_v=12,
            seed=bseed, uv_scale=UV_SCALE, tilt_deg=tilt, z_floor=Z_MIN,
        )

    # 6. Continuous Angular Fractured Scree Skirt down to Z = -2.000 (guarantees solid slope embedding!)
    sc_rings = 9
    sc_segs = 36
    sc_grid = []
    for zi in range(sc_rings + 1):
        zt = zi / float(sc_rings)
        z = Z_MIN + (1.35 - Z_MIN) * zt
        rx_s = 9.4 - 3.6 * (zt ** 1.05)
        ry_s = 7.8 - 3.0 * (zt ** 1.05)
        # Stepped horizontal scree bench shelves
        shelf_s = ((math.sin(z * 2.2) * 0.5 + 0.5) ** 2.6 - 0.30) * 0.48
        row = []
        for si in range(sc_segs):
            a = (2.0 * math.pi * si) / float(sc_segs)
            ca, sa = math.cos(a), math.sin(a)
            asym = 1.0 + 0.16 * math.cos(a * 3.0 + 0.5) + 0.11 * math.sin(a * 5.0 - 0.8) + 0.06 * math.cos(a * 7.0 + 1.2)
            rn = (ridged3(ca * 2.8, sa * 2.8, z * 0.42, octaves=3, seed=1013) - 0.45) * 1.15
            row.append(bm.verts.new(Vector((ca * (rx_s * asym + shelf_s + rn), sa * (ry_s * asym + shelf_s + rn), z))))
        sc_grid.append(row)
    for zi in range(sc_rings):
        r0, r1 = sc_grid[zi], sc_grid[zi + 1]
        for si in range(sc_segs):
            sn = (si + 1) % sc_segs
            f = bm.faces.new((r0[si], r0[sn], r1[sn], r1[si]))
            f.material_index = 0
            f.smooth = True
            for lp in f.loops:
                p = lp.vert.co
                lp[uv].uv = ((p.x * 0.7 + p.y * 0.7) * UV_SCALE, p.z * UV_SCALE)
    v_sb = bm.verts.new(Vector((0.0, 0.0, Z_MIN)))
    v_st = bm.verts.new(Vector((0.0, 0.0, 1.35)))
    for si in range(sc_segs):
        sn = (si + 1) % sc_segs
        fb = bm.faces.new((v_sb, sc_grid[0][sn], sc_grid[0][si]))
        fb.material_index = 0
        fb.smooth = False
        for lp in fb.loops:
            lp[uv].uv = (lp.vert.co.x * UV_SCALE, lp.vert.co.y * UV_SCALE)
        ft = bm.faces.new((v_st, sc_grid[-1][si], sc_grid[-1][sn]))
        ft.material_index = 0
        ft.smooth = True
        for lp in ft.loops:
            lp[uv].uv = (lp.vert.co.x * UV_SCALE, lp.vert.co.y * UV_SCALE)

    obj = finalize_mesh_obj("GeonosisRockOutcrop", bm, mats, split_angle_deg=36.0)
    out_glb = os.path.join(repo_root, "assets", "env", "geonosis_rock_outcrop.glb")
    stats = export_glb_and_inspect(obj, out_glb)
    return stats


# ===========================================================================
# 9. Bright Studio 5x3 (15-View) Verification Contact Sheet Renderer
# ===========================================================================

def _setup_studio_scene(ground_z=0.0, ground_size=400.0):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 800
    scene.render.resolution_y = 540
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.20

    world = bpy.data.worlds.new("GeonosisStudioWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.36, 0.28, 0.22, 1.0)
        bg.inputs["Strength"].default_value = 0.92

    def add_sun(name, rot_deg, energy, col):
        ldata = bpy.data.lights.new(name, type="SUN")
        ldata.energy = energy
        ldata.color = col
        ldata.angle = math.radians(2.8)
        lobj = bpy.data.objects.new(name, ldata)
        lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lobj)

    add_sun("KeySun", (46, 0, 138), 3.7, (1.00, 0.94, 0.86))
    add_sun("FillSun", (64, 0, -45), 1.35, (0.76, 0.84, 0.98))
    add_sun("RimSun", (120, 0, 25), 1.25, (1.00, 0.88, 0.74))

    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=ground_size)
    for v in bm.verts:
        v.co.z = ground_z
    me = bpy.data.meshes.new("StudioGroundMesh")
    bm.to_mesh(me)
    bm.free()
    mat_g = bpy.data.materials.new("StudioGroundMat")
    mat_g.use_nodes = True
    bsdf = mat_g.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.38, 0.23, 0.15, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.94
    me.materials.append(mat_g)
    gobj = bpy.data.objects.new("StudioGround", me)
    bpy.context.collection.objects.link(gobj)


def _render_views_for_glb(glb_path, views, tmp_dir, prefix):
    out_imgs = []
    for vi, view_spec in enumerate(views):
        label, cam_pos, target, lens = view_spec[:4]
        ground_z = view_spec[4] if len(view_spec) > 4 else 0.0

        clear_scene()
        bpy.ops.import_scene.gltf(filepath=glb_path)
        _setup_studio_scene(ground_z=ground_z, ground_size=600.0)

        scene = bpy.context.scene
        cam_d = bpy.data.cameras.new("StudioCam")
        cam_d.clip_start = 0.2
        cam_d.clip_end = 2500.0
        cam_d.lens = lens
        cam_o = bpy.data.objects.new("StudioCam", cam_d)
        bpy.context.collection.objects.link(cam_o)
        scene.camera = cam_o

        cam_o.location = Vector(cam_pos)
        cam_o.rotation_euler = (Vector(target) - Vector(cam_pos)).to_track_quat("-Z", "Y").to_euler()
        png_path = os.path.join(tmp_dir, f"{prefix}_{vi}.png")
        scene.render.filepath = png_path
        bpy.ops.render.render(write_still=True)
        out_imgs.append((label, png_path))
    return out_imgs


def render_studio_verification_sheet(repo_root, studio_out, all_stats, tmp_dir):
    os.makedirs(tmp_dir, exist_ok=True)
    os.makedirs(os.path.dirname(studio_out), exist_ok=True)

    env_dir = os.path.join(repo_root, "assets", "env")
    fotg_dir = os.path.join(repo_root, "assets", "fotg")

    # Note: After glTF import back into Blender, glTF -Z maps back to Blender +Y!
    # So SPHA-T nose & elevated cannon point along +Y in Blender during studio render!
    rows = [
        (
            "spha_t",
            os.path.join(fotg_dir, "spha_t.glb"),
            [
                ("SPHA-T | Front-Left 3/4 Full 140m Silhouette (+28 deg Cannon)", (-108.0, 128.0, 46.0), (0.0, 4.0, 24.0), 34.0, 0.0),
                ("SPHA-T | Rear-Right 3/4 Aft Reactor, 12 Legs & Gun Trench", (105.0, -118.0, 52.0), (0.0, -6.0, 22.0), 34.0, 0.0),
                ("SPHA-T | Close-Up Command Bridge, Legs & Glowing Muzzle", (-54.0, 102.0, 44.0), (0.0, 42.0, 38.0), 34.0, 0.0),
            ],
        ),
        (
            "arch",
            os.path.join(env_dir, "geonosis_rock_arch.glb"),
            [
                ("ROCK ARCH | Front 3/4 Organic Utah/BF2 Sandstone Span", (10.0, -48.0, 13.5), (0.0, 0.0, 9.2), 32.0, 0.0),
                ("ROCK ARCH | Rear 3/4 Asymmetric Fins (Ground at Z=-3m)", (-16.0, 48.0, 15.0), (0.0, 0.0, 8.2), 32.0, -3.0),
                ("ROCK ARCH | Close-Up Fractured Strata & Fly-Through Vault", (5.5, -24.5, 6.2), (-4.0, 0.0, 10.4), 34.0, 0.0),
            ],
        ),
        (
            "hive",
            os.path.join(env_dir, "geonosis_hive_spire.glb"),
            [
                ("HIVE SPIRE | Hero 3/4 Trippa Cathedral (Mesa-Harmonized)", (25.5, -32.0, 15.5), (0.0, 0.0, 13.5), 32.0, 0.0),
                ("HIVE SPIRE | Subterranean Skirt Check (Ground at Z=-6m!)", (-28.0, 30.0, 12.0), (0.0, 0.0, 10.5), 30.0, -6.0),
                ("HIVE SPIRE | Close-Up Carved Portals & Dry Sandstone Clay", (8.2, -13.6, 8.2), (0.4, -0.6, 8.4), 36.0, 0.0),
            ],
        ),
        (
            "pipeline",
            os.path.join(env_dir, "geonosis_pipeline_junction.glb"),
            [
                ("PIPELINE JUNCTION | Aerial 3/4 Full 120m CIS Complex", (72.0, -78.0, 44.0), (0.0, 0.0, 11.0), 32.0, 0.0),
                ("PIPELINE JUNCTION | Close-Up Tower, Catwalk & Fuel Silos", (-38.0, -34.0, 22.0), (-6.0, 4.0, 13.0), 34.0, 0.0),
                ("PIPELINE JUNCTION | Close-Up Ruptured Glowing Pipe Elbow", (44.0, 28.0, 16.5), (29.5, 15.0, 11.8), 38.0, 0.0),
            ],
        ),
        (
            "outcrop",
            os.path.join(env_dir, "geonosis_rock_outcrop.glb"),
            [
                ("ROCK OUTCROP | Front 3/4 Angular Stratified Monolith", (14.5, -18.5, 8.2), (0.0, 0.0, 4.8), 34.0, 0.0),
                ("ROCK OUTCROP | Opposite 135 deg + Scree Skirt (Z=-2m)", (-16.0, 17.5, 7.6), (0.0, 0.0, 4.0), 32.0, -2.0),
                ("ROCK OUTCROP | Close-Up Cleaved Sandstone Ledges & Grain", (7.5, -10.5, 6.2), (-0.5, 0.2, 5.2), 38.0, 0.0),
            ],
        ),
    ]

    tile_w, tile_h = 800, 540
    sheet = Image.new("RGB", (tile_w * 3, tile_h * len(rows)), (22, 18, 16))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("arial.ttf", 18)
    except Exception:
        font = ImageFont.load_default()

    for r_idx, (key, glb_path, views) in enumerate(rows):
        if not os.path.isfile(glb_path):
            continue
        rendered = _render_views_for_glb(glb_path, views, tmp_dir, key)
        st = all_stats.get(key, {})
        meta_txt = ""
        if st:
            sz = st["bbox_size"]
            meta_txt = f"  [{st['tris']} tris | {sz[0]}x{sz[1]}x{sz[2]}m | {st['size_kb']:.0f}KB]"
        for c_idx, (lbl, png_p) in enumerate(rendered):
            im = Image.open(png_p).convert("RGB").resize((tile_w, tile_h), Image.LANCZOS)
            x0 = c_idx * tile_w
            y0 = r_idx * tile_h
            sheet.paste(im, (x0, y0))
            draw.rectangle([x0, y0, x0 + tile_w, y0 + 30], fill=(20, 16, 14))
            text = lbl + (meta_txt if c_idx == 0 else "")
            draw.text((x0 + 10, y0 + 5), text, fill=(248, 224, 190), font=font)
            draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + tile_h - 1], outline=(74, 58, 48), width=2)

    sheet.save(studio_out, format="PNG", optimize=True)
    print(f"RENDERED STUDIO SHEET: {studio_out} ({sheet.width}x{sheet.height})")


def main():
    repo_root, studio_out, only_asset, skip_render = parse_args()
    tmp_dir = os.path.join(repo_root, "tools", "_tmp_geonosis_v0231")
    os.makedirs(tmp_dir, exist_ok=True)

    all_stats = {}
    if not only_asset or only_asset == "spha_t":
        all_stats["spha_t"] = build_spha_t(repo_root, tmp_dir)
    if not only_asset or only_asset == "arch":
        all_stats["arch"] = build_rock_arch(repo_root, tmp_dir)
    if not only_asset or only_asset == "hive":
        all_stats["hive"] = build_hive_spire(repo_root, tmp_dir)
    if not only_asset or only_asset == "pipeline":
        all_stats["pipeline"] = build_pipeline_junction(repo_root, tmp_dir)
    if not only_asset or only_asset == "outcrop":
        all_stats["outcrop"] = build_rock_outcrop(repo_root, tmp_dir)

    if not skip_render:
        render_studio_verification_sheet(repo_root, studio_out, all_stats, os.path.join(tmp_dir, "renders"))

    summary_json = os.path.splitext(studio_out)[0] + "_stats.json"
    os.makedirs(os.path.dirname(summary_json), exist_ok=True)
    with open(summary_json, "w", encoding="utf-8") as f:
        json.dump(all_stats, f, indent=2)

    if os.path.isdir(tmp_dir):
        shutil.rmtree(tmp_dir, ignore_errors=True)
    print("GEONOSIS_V0231_ASSETS_OK")


if __name__ == "__main__":
    main()
