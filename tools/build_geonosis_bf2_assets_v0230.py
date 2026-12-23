#!/usr/bin/env python3
"""
Build 3 AAA Film-Reference / Battlefront II (2017) Geonosis 3D Assets for Omega Squadrons v0.23.0.

Exports 3 packed 2K PBR GLB assets (Y-up glTF 2.0):
  1. assets/env/geonosis_hardcell.glb   - CIS Hardcell-Class Interstellar Transport (H=22.0m, base Y=0)
  2. assets/env/geonosis_hive_spire.glb - Geonosian Trippa Hive Cathedral Spire (H~28.0m, talus skirt at Y=0)
  3. assets/env/geonosis_rock_arch.glb  - Geonosis Natural Fly-Through Sandstone Rock Arch (W~2.4xH, clear span)

Also renders a 3x3 high-resolution studio verification sheet (v0230_geonosis_assets_studio.png).

Usage:
  blender --background --python tools/build_geonosis_bf2_assets_v0230.py -- [--out-root <repo>] [--studio-out <png>]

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
    r"\scratch\v0230_geonosis_assets_studio.png"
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
        else:
            i += 1
    return repo_root, studio_out, only_asset


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ===========================================================================
# 1. Procedural 2K PBR Texture Engine (Vectorized NumPy + PIL)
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
    """Fast vectorized tileable cellular Worley F1 distance for porous Geonosian termite clay."""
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
    # OpenGL (+Y up) tangent-space normal map from periodic height map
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
    Image.fromarray(arr_u8, mode="RGB").save(path, format="JPEG", quality=quality, optimize=True)


def generate_hardcell_textures(tex_dir):
    """Generate genuine 2K (2048x2048) PBR textures for CIS Hardcell-Class Transport."""
    os.makedirs(tex_dir, exist_ok=True)
    S = 2048
    paths = {}

    # ------------------------------------------------------------------
    # 1. hardcell_hull (2048x2048): Weathered Techno Union tan-beige & bronze-grey plating,
    #    deep riveted armor panel seams, vertical carbon soot streaks, Geonosis dust on ledges
    # ------------------------------------------------------------------
    rng = np.random.default_rng(2002)
    seam = np.zeros((S, S), dtype=np.float32)
    bevel = np.zeros((S, S), dtype=np.float32)
    pvar = np.zeros((S, S), dtype=np.float32)
    pheight = np.zeros((S, S), dtype=np.float32)
    rivet = np.zeros((S, S), dtype=np.float32)
    band_dark = np.zeros((S, S), dtype=np.float32)
    ledge_dust = np.zeros((S, S), dtype=np.float32)

    # Horizontal armor course lines (consistent architectural rings)
    y_cuts = [0]
    cy = 0
    while cy < S - 120:
        step = int(rng.integers(110, 240))
        cy += step
        if cy < S - 64:
            y_cuts.append(cy)
    y_cuts.append(S)

    for iy in range(len(y_cuts) - 1):
        y0, y1 = y_cuts[iy], y_cuts[iy + 1]
        row_h = y1 - y0
        # Horizontal seam + top/bottom bevel + Geonosis dust settled above seam ledge
        seam[y0 : min(S, y0 + 5), :] = 1.0
        if y0 + 10 < S:
            bevel[y0 + 5 : min(S, y0 + 10), :] += 0.55
        if y0 - 5 >= 0:
            bevel[y0 - 5 : y0, :] -= 0.35
        # Dust settles on top of horizontal plate lips (upper band of each course)
        dust_band = min(row_h, 46)
        if dust_band > 4:
            ramp = np.exp(-np.linspace(0.0, 4.2, dust_band, dtype=np.float32))[:, None]
            ledge_dust[y0 : y0 + dust_band, :] = np.maximum(ledge_dust[y0 : y0 + dust_band, :], ramp)

        # Occasional oxidized bronze-grey horizontal Techno Union identification stripe
        if iy % 4 == 1:
            band_dark[y0:y1, :] = 0.65

        brng = np.random.default_rng(4200 + iy * 31)
        x_cuts = [0]
        cx = 0
        while cx < S - 140:
            cx += int(brng.integers(128, 290))
            if cx < S - 72:
                x_cuts.append(cx)
        x_cuts.append(S)

        for ix in range(len(x_cuts) - 1):
            x0, x1 = x_cuts[ix], x_cuts[ix + 1]
            pw = x1 - x0
            v = float(brng.uniform(-0.085, 0.085))
            pvar[y0:y1, x0:x1] = v
            pheight[y0:y1, x0:x1] += v * 2.0
            seam[y0:y1, x0 : min(S, x0 + 4)] = np.maximum(seam[y0:y1, x0 : min(S, x0 + 4)], 0.94)
            if x0 + 8 < S:
                bevel[y0:y1, x0 + 4 : min(S, x0 + 8)] += 0.42
            # Perimeter rivets along panel borders
            if row_h >= 84 and pw >= 96:
                for ry in range(y0 + 16, y1 - 14, max(28, row_h // 4)):
                    rivet[ry : ry + 4, x0 + 14 : x0 + 18] = 1.0
                    rivet[ry : ry + 4, x1 - 18 : x1 - 14] = 1.0
                for rx in range(x0 + 28, x1 - 24, max(36, pw // 4)):
                    rivet[y0 + 14 : y0 + 18, rx : rx + 4] = 1.0
                    rivet[y1 - 18 : y1 - 14, rx : rx + 4] = 1.0
            # Recessed service hatch / vent louver on ~30% of panels
            if brng.random() < 0.30 and row_h >= 120 and pw >= 136:
                hy0 = y0 + int(row_h * 0.24)
                hy1 = y1 - int(row_h * 0.24)
                hx0 = x0 + int(pw * 0.20)
                hx1 = x1 - int(pw * 0.20)
                pheight[hy0:hy1, hx0:hx1] -= 0.36
                seam[hy0 : hy0 + 4, hx0:hx1] = 1.0
                seam[hy1 - 4 : hy1, hx0:hx1] = 1.0
                seam[hy0:hy1, hx0 : hx0 + 4] = 1.0
                seam[hy0:hy1, hx1 - 4 : hx1] = 1.0
                # Horizontal louver ribs inside half of the hatches
                if brng.random() < 0.55:
                    for ly in range(hy0 + 12, hy1 - 10, 14):
                        pheight[ly : ly + 5, hx0 + 10 : hx1 - 10] -= 0.28
                        seam[ly : ly + 3, hx0 + 10 : hx1 - 10] = np.maximum(
                            seam[ly : ly + 3, hx0 + 10 : hx1 - 10], 0.72
                        )

    fbm_macro = _fbm_tileable(S, 6, 5, seed=101)
    fbm_micro = _fbm_tileable(S, 48, 3, seed=202)
    # Anisotropic vertical soot / exhaust streaks
    streak_1d = _fbm_tileable(S // 4, 16, 4, seed=303)
    streak_col = np.mean(streak_1d, axis=0, keepdims=True)
    streak_col = np.repeat(streak_col, S // 4, axis=0)
    streak_hi = np.asarray(
        Image.fromarray(np.clip(streak_col * 255.0, 0, 255).astype(np.uint8), mode="L").resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    soot_mask = np.clip((streak_hi * 0.65 + fbm_macro * 0.35 - 0.38) * 2.1, 0.0, 1.0)
    # Also drip soot right below horizontal seams
    drip_src = np.zeros((S, S), dtype=np.float32)
    for y0 in y_cuts[:-1]:
        dlen = min(S - y0, 130)
        if dlen > 8:
            drip_src[y0 : y0 + dlen, :] = np.maximum(
                drip_src[y0 : y0 + dlen, :],
                np.exp(-np.linspace(0.0, 3.8, dlen, dtype=np.float32))[:, None],
            )
    soot = np.clip(soot_mask * (0.32 + 0.68 * drip_src), 0.0, 0.82)

    # Reddish-orange Geonosis dust settled along horizontal ledges & weathered patches
    dust = np.clip(ledge_dust * (0.45 + 0.75 * fbm_macro) + np.clip(fbm_macro - 0.64, 0.0, 1.0) * 0.75, 0.0, 0.78)

    # Techno Union metallic tan-beige base + oxidized bronze-grey trim bands
    tan_base = np.array([0.69, 0.59, 0.48], dtype=np.float32)
    bronze_grey = np.array([0.46, 0.41, 0.37], dtype=np.float32)
    alb = tan_base[None, None, :] * (1.0 - band_dark[..., None] * 0.55) + bronze_grey[None, None, :] * (band_dark[..., None] * 0.55)
    alb = alb * (1.0 + pvar[..., None] + (fbm_macro[..., None] - 0.5) * 0.16 + (fbm_micro[..., None] - 0.5) * 0.08)
    alb *= (1.0 - seam[..., None] * 0.48)
    alb *= (1.0 - rivet[..., None] * 0.36)
    alb += bevel[..., None] * 0.07

    # Apply dark carbon exhaust soot & reddish Geonosis dust
    soot_rgb = np.array([0.13, 0.11, 0.10], dtype=np.float32)
    dust_rgb = np.array([0.66, 0.32, 0.17], dtype=np.float32)
    alb = alb * (1.0 - soot[..., None] * 0.58) + soot_rgb * (soot[..., None] * 0.58)
    alb = alb * (1.0 - dust[..., None] * 0.46) + dust_rgb * (dust[..., None] * 0.46)
    alb_u8 = np.clip(alb * 255.0, 14, 240).astype(np.uint8)

    h_hull = pheight * 0.45 - seam * 0.78 - rivet * 0.48 + bevel * 0.25 + (fbm_micro - 0.5) * 0.18 + dust * 0.08
    nrm_u8 = _height_to_normal(h_hull, strength=3.8)

    ao = np.clip(1.0 - seam * 0.52 - rivet * 0.24 - soot * 0.28, 0.30, 1.0)
    rough = np.clip(0.42 + (fbm_macro - 0.5) * 0.16 + band_dark * 0.08 + soot * 0.34 + dust * 0.42 + seam * 0.22 - bevel * 0.12, 0.26, 0.94)
    metal = np.clip(0.62 - dust * 0.48 - soot * 0.34 - seam * 0.20 + bevel * 0.16 + pvar * 0.35, 0.08, 0.86)
    orm_u8 = np.clip(np.stack([ao, rough, metal], axis=-1) * 255.0, 0, 255).astype(np.uint8)

    paths["hull_alb"] = os.path.join(tex_dir, "hardcell_hull_alb.jpg")
    paths["hull_nrm"] = os.path.join(tex_dir, "hardcell_hull_nrm.jpg")
    paths["hull_orm"] = os.path.join(tex_dir, "hardcell_hull_orm.jpg")
    _save_jpg(alb_u8, paths["hull_alb"], 92)
    _save_jpg(nrm_u8, paths["hull_nrm"], 92)
    _save_jpg(orm_u8, paths["hull_orm"], 90)

    # ------------------------------------------------------------------
    # 2. hardcell_dark_metal (2048x2048): Oxidized bronze-gunmetal struts,
    #    thruster nozzles, structural collars, fuel-bay cages
    # ------------------------------------------------------------------
    dm_macro = _fbm_tileable(S, 8, 5, seed=505)
    dm_micro = _fbm_tileable(S, 64, 3, seed=606)
    yy, xx = np.mgrid[0:S, 0:S]
    rib_y = ((yy % 48) < 7).astype(np.float32)
    rib_x = ((xx % 192) < 5).astype(np.float32)
    groove = np.maximum(rib_y * 0.85, rib_x * 0.95)
    edge_hi = (((yy % 48) >= 7) & ((yy % 48) < 12)).astype(np.float32) * 0.45

    dm_base = np.array([0.28, 0.25, 0.23], dtype=np.float32)
    dm_alb = dm_base[None, None, :] * (1.0 + (dm_macro[..., None] - 0.5) * 0.24 + (dm_micro[..., None] - 0.5) * 0.10)
    dm_alb *= (1.0 - groove[..., None] * 0.42)
    dm_alb += edge_hi[..., None] * np.array([0.16, 0.14, 0.12], dtype=np.float32)
    # Reddish Geonosis canyon dust in structural recesses
    dm_dust = np.clip((groove * 0.55 + np.clip(dm_macro - 0.62, 0.0, 1.0) * 0.9), 0.0, 0.48)
    dm_alb = dm_alb * (1.0 - dm_dust[..., None] * 0.35) + dust_rgb * (dm_dust[..., None] * 0.35)
    dm_alb_u8 = np.clip(dm_alb * 255.0, 12, 210).astype(np.uint8)

    h_dm = -groove * 0.68 + edge_hi * 0.28 + (dm_micro - 0.5) * 0.22 + (dm_macro - 0.5) * 0.14
    dm_nrm_u8 = _height_to_normal(h_dm, strength=4.0)
    dm_ao = np.clip(1.0 - groove * 0.46, 0.36, 1.0)
    dm_rough = np.clip(0.36 + (dm_macro - 0.5) * 0.16 + groove * 0.26 + dm_dust * 0.40 - edge_hi * 0.14, 0.22, 0.90)
    dm_metal = np.clip(0.80 - dm_dust * 0.52 - groove * 0.18 + edge_hi * 0.10, 0.18, 0.94)
    dm_orm_u8 = np.clip(np.stack([dm_ao, dm_rough, dm_metal], axis=-1) * 255.0, 0, 255).astype(np.uint8)

    paths["dark_alb"] = os.path.join(tex_dir, "hardcell_dark_alb.jpg")
    paths["dark_nrm"] = os.path.join(tex_dir, "hardcell_dark_nrm.jpg")
    paths["dark_orm"] = os.path.join(tex_dir, "hardcell_dark_orm.jpg")
    _save_jpg(dm_alb_u8, paths["dark_alb"], 92)
    _save_jpg(dm_nrm_u8, paths["dark_nrm"], 92)
    _save_jpg(dm_orm_u8, paths["dark_orm"], 90)

    # ------------------------------------------------------------------
    # 3. hardcell_fuel_glow (1024x1024): Pressurized amber-orange BF2 weakpoint fuel cells
    # ------------------------------------------------------------------
    SF = 1024
    fy, fx = np.mgrid[0:SF, 0:SF].astype(np.float32) / float(SF)
    fn = _fbm_tileable(SF, 8, 4, seed=707)
    # Ribbed containment lattice + pressurized glowing bands
    lat_h = np.abs(np.sin(fy * math.pi * 10.0)) ** 0.32
    lat_v = np.abs(np.sin(fx * math.pi * 16.0)) ** 0.28
    lattice = np.clip(lat_h * lat_v, 0.0, 1.0)
    rib_mask = (lattice < 0.36).astype(np.float32)
    glow_core = np.clip((lattice - 0.24) / 0.76, 0.0, 1.0) * (0.78 + 0.28 * fn)
    # Hot amber-yellow center fading to deep orange edges
    fuel_emi = np.stack([
        np.clip(glow_core * 1.18, 0.0, 1.0),
        np.clip(glow_core * glow_core * 0.72 + glow_core * 0.14, 0.0, 1.0),
        np.clip((glow_core ** 3) * 0.24, 0.0, 1.0),
    ], axis=-1)
    fuel_alb = fuel_emi * 0.85 + rib_mask[..., None] * np.array([0.22, 0.15, 0.12], dtype=np.float32)
    fuel_nrm = _height_to_normal(rib_mask * 0.75 + fn * 0.12, strength=3.2)
    fuel_orm = np.stack([
        np.clip(1.0 - rib_mask * 0.35, 0.5, 1.0),
        np.clip(0.18 + rib_mask * 0.36, 0.16, 0.65),
        np.clip(0.08 + rib_mask * 0.68, 0.05, 0.85),
    ], axis=-1)

    paths["fuel_alb"] = os.path.join(tex_dir, "hardcell_fuel_alb.jpg")
    paths["fuel_nrm"] = os.path.join(tex_dir, "hardcell_fuel_nrm.jpg")
    paths["fuel_orm"] = os.path.join(tex_dir, "hardcell_fuel_orm.jpg")
    paths["fuel_emi"] = os.path.join(tex_dir, "hardcell_fuel_emi.jpg")
    _save_jpg(np.clip(fuel_alb * 255.0, 0, 255).astype(np.uint8), paths["fuel_alb"], 92)
    _save_jpg(fuel_nrm, paths["fuel_nrm"], 90)
    _save_jpg(np.clip(fuel_orm * 255.0, 0, 255).astype(np.uint8), paths["fuel_orm"], 90)
    _save_jpg(np.clip(fuel_emi * 255.0, 0, 255).astype(np.uint8), paths["fuel_emi"], 92)

    # ------------------------------------------------------------------
    # 4. hardcell_thruster_glow (1024x1024): Cyan-blue pre-ignition ion thruster core
    # ------------------------------------------------------------------
    dx = fx - 0.5
    dy = fy - 0.5
    rad = np.sqrt(dx * dx + dy * dy) * 2.0
    ang = np.arctan2(dy, dx)
    spokes = 0.82 + 0.18 * np.cos(ang * 12.0)
    rings = 0.84 + 0.16 * np.cos(rad * math.pi * 8.0)
    core = np.clip(1.0 - rad * 0.92, 0.0, 1.0) ** 1.35 * spokes * rings
    thr_emi = np.stack([
        np.clip((core ** 2.2) * 0.82, 0.0, 1.0),
        np.clip((core ** 1.15) * 0.96, 0.0, 1.0),
        np.clip((core ** 0.70) * 1.05, 0.0, 1.0),
    ], axis=-1)
    thr_alb = thr_emi * 0.72 + np.array([0.05, 0.09, 0.14], dtype=np.float32) * (1.0 - core[..., None])
    paths["thr_alb"] = os.path.join(tex_dir, "hardcell_thr_alb.jpg")
    paths["thr_emi"] = os.path.join(tex_dir, "hardcell_thr_emi.jpg")
    _save_jpg(np.clip(thr_alb * 255.0, 0, 255).astype(np.uint8), paths["thr_alb"], 92)
    _save_jpg(np.clip(thr_emi * 255.0, 0, 255).astype(np.uint8), paths["thr_emi"], 92)

    # ------------------------------------------------------------------
    # 5. hardcell_bridge_glass (1024x1024): Dark command bridge viewports + subtle lit slits
    # ------------------------------------------------------------------
    bg_alb = np.full((SF, SF, 3), (14, 18, 24), dtype=np.uint8)
    bg_emi = np.zeros((SF, SF, 3), dtype=np.uint8)
    # Recessed horizontal glowing command slits separated by dark mullions
    img_e = Image.fromarray(bg_emi, mode="RGB")
    dr = ImageDraw.Draw(img_e)
    for col in range(12):
        cx0 = int(col * (SF / 12.0)) + 16
        cx1 = int((col + 1) * (SF / 12.0)) - 16
        # Upper warm amber command deck slit
        dr.rectangle([cx0, int(SF * 0.30), cx1, int(SF * 0.48)], fill=(255, 178, 72))
        # Lower cool telemetry strip
        dr.rectangle([cx0 + 8, int(SF * 0.58), cx1 - 8, int(SF * 0.68)], fill=(96, 212, 255))
    paths["brg_alb"] = os.path.join(tex_dir, "hardcell_brg_alb.jpg")
    paths["brg_emi"] = os.path.join(tex_dir, "hardcell_brg_emi.jpg")
    _save_jpg(bg_alb, paths["brg_alb"], 92)
    img_e.save(paths["brg_emi"], format="JPEG", quality=92)
    return paths


def generate_hive_textures(tex_dir):
    """Generate genuine 2K (2048x2048) PBR textures for Geonosian Trippa Hive Spire."""
    os.makedirs(tex_dir, exist_ok=True)
    S = 2048
    paths = {}

    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    fbm_macro = _fbm_tileable(S, 5, 5, seed=811)
    fbm_med = _fbm_tileable(S, 16, 4, seed=823)
    fbm_fine = _fbm_tileable(S, 64, 3, seed=839)
    ridge = _ridged_tileable(S, 12, 4, seed=853)
    pits_lg = _voronoi_pits(S, 28, seed=863)
    pits_sm = _voronoi_pits(S, 72, seed=877)

    # Horizontal sedimentary wind-carved strata distorted organically
    z_warp = yy * 22.0 + (fbm_macro - 0.5) * 1.45 + (fbm_med - 0.5) * 0.35
    strata_a = np.sin(z_warp * math.pi * 2.0) * 0.5 + 0.5
    strata_b = np.sin(z_warp * math.pi * 6.0 + 1.1) * 0.5 + 0.5
    strata_sharp = np.power(strata_a, 1.8) * 0.62 + strata_b * 0.38

    # Vertical termite-mound fluted drip ridges
    x_warp = xx * 14.0 + (fbm_macro - 0.5) * 0.9
    flute_v = np.power(np.abs(np.cos(x_warp * math.pi)), 1.5)

    # Porous organic termite-sandstone cavities (subtle honeycomb-like clay pitting)
    pit_cavity = np.clip((0.50 - pits_lg) * 2.4, 0.0, 1.0) * 0.58 + np.clip((0.46 - pits_sm) * 2.5, 0.0, 1.0) * 0.42

    # Rich Geonosian terracotta-ochre / burnt-sienna hive clay palette
    col_dark = np.array([0.28, 0.11, 0.06], dtype=np.float32)        # dark iron-clay crevices & pits
    col_sienna = np.array([0.58, 0.25, 0.12], dtype=np.float32)      # burnt sienna body
    col_terracotta = np.array([0.74, 0.37, 0.19], dtype=np.float32)  # rich Geonosis hive clay
    col_ochre = np.array([0.86, 0.54, 0.31], dtype=np.float32)       # wind-scoured ochre ridges

    t1 = np.clip(strata_sharp * 0.62 + fbm_macro * 0.38, 0.0, 1.0)
    alb = col_sienna[None, None, :] * (1.0 - t1[..., None]) + col_terracotta[None, None, :] * t1[..., None]
    # Wind-blasted ochre on raised strata ledges & flutes
    hi_mask = np.clip((strata_sharp * 0.55 + flute_v * 0.45 - 0.38) * 2.0, 0.0, 1.0) * (0.55 + 0.45 * fbm_med)
    alb = alb * (1.0 - hi_mask[..., None] * 0.58) + col_ochre[None, None, :] * (hi_mask[..., None] * 0.58)
    # Darken recessed termite clay pits & deep erosion undercuts
    dark_mask = np.clip(pit_cavity * 0.70 + (1.0 - strata_sharp) * 0.36 * (1.0 - ridge * 0.35), 0.0, 0.84)
    alb = alb * (1.0 - dark_mask[..., None] * 0.68) + col_dark[None, None, :] * (dark_mask[..., None] * 0.68)
    alb *= (0.88 + 0.24 * fbm_fine[..., None])
    alb_u8 = np.clip(alb * 255.0, 16, 242).astype(np.uint8)

    h_hive = (
        strata_sharp * 0.40
        + flute_v * 0.22
        + ridge * 0.20
        - pit_cavity * 0.54
        + (fbm_fine - 0.5) * 0.20
    )
    nrm_u8 = _height_to_normal(h_hive, strength=5.0)

    ao = np.clip(1.0 - pit_cavity * 0.48 - (1.0 - strata_sharp) * 0.22, 0.32, 1.0)
    rough = np.clip(0.82 + pit_cavity * 0.12 + (fbm_med - 0.5) * 0.10 - hi_mask * 0.06, 0.74, 0.98)
    metal = np.full((S, S), 0.02, dtype=np.float32)
    orm_u8 = np.clip(np.stack([ao, rough, metal], axis=-1) * 255.0, 0, 255).astype(np.uint8)

    paths["hive_alb"] = os.path.join(tex_dir, "geonosis_hive_alb.jpg")
    paths["hive_nrm"] = os.path.join(tex_dir, "geonosis_hive_nrm.jpg")
    paths["hive_orm"] = os.path.join(tex_dir, "geonosis_hive_orm.jpg")
    _save_jpg(alb_u8, paths["hive_alb"], 92)
    _save_jpg(nrm_u8, paths["hive_nrm"], 92)
    _save_jpg(orm_u8, paths["hive_orm"], 90)

    # ------------------------------------------------------------------
    # 2. hive_portal_glow (1024x1024): Soft warm amber interior Geonosian hive cavern glow
    # ------------------------------------------------------------------
    SP = 1024
    py, px = np.mgrid[0:SP, 0:SP].astype(np.float32) / float(SP)
    pn = _fbm_tileable(SP, 10, 4, seed=911)
    # Oval distance from center (shifted slightly down for cathedral vault glow)
    ex = (px - 0.5) / 0.44
    ey = (py - 0.54) / 0.44
    ed = np.sqrt(ex * ex + ey * ey)
    # Internal organic sandstone ceiling ribs silhouette inside cavern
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


def generate_arch_textures(tex_dir):
    """Generate genuine 2K (2048x2048) Stratified Geonosis Canyon Sandstone PBR textures."""
    os.makedirs(tex_dir, exist_ok=True)
    S = 2048
    paths = {}

    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    fbm_macro = _fbm_tileable(S, 4, 5, seed=1103)
    fbm_med = _fbm_tileable(S, 16, 4, seed=1117)
    fbm_fine = _fbm_tileable(S, 64, 3, seed=1129)
    ridge = _ridged_tileable(S, 10, 4, seed=1151)

    # Strong geological horizontal sedimentary strata beds (V = world Z!)
    # Multi-frequency bedding planes with organic geological waviness
    bed_v = yy * 14.0 + (fbm_macro - 0.5) * 1.15 + (fbm_med - 0.5) * 0.24
    s1 = np.sin(bed_v * math.pi * 2.0) * 0.5 + 0.5
    s2 = np.sin(bed_v * math.pi * 5.0 + 0.8) * 0.5 + 0.5
    s3 = np.sin(bed_v * math.pi * 13.0 + 2.2) * 0.5 + 0.5
    # Stepped cliff shelf sharpness
    shelf = np.clip(s1 * 0.50 + s2 * 0.32 + s3 * 0.18, 0.0, 1.0)
    ironstone_seam = np.power(np.clip(1.0 - np.abs(s2 - 0.18) * 6.5, 0.0, 1.0), 1.6)

    # Vertical angular fracture fissures & desert varnish streaks
    crack_x = _ridged_tileable(S, 18, 4, seed=1171)
    cracks = np.power(np.clip((crack_x - 0.68) * 3.4, 0.0, 1.0), 1.5)
    varnish_1d = _fbm_tileable(S // 4, 14, 3, seed=1187)
    varnish_col = np.repeat(np.mean(varnish_1d, axis=0, keepdims=True), S // 4, axis=0)
    varnish = np.asarray(
        Image.fromarray(np.clip(varnish_col * 255.0, 0, 255).astype(np.uint8), mode="L").resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    varnish = np.clip((varnish - 0.44) * 1.85, 0.0, 0.65) * (0.4 + 0.6 * fbm_macro)

    # Palette matching Geonosis red canyon / desert_rocks_geonosis_red / BF2 Geonosis mesas
    c_iron = np.array([0.27, 0.11, 0.07], dtype=np.float32)       # dark ironstone seams
    c_sienna = np.array([0.54, 0.22, 0.11], dtype=np.float32)     # deep burnt sienna
    c_rust = np.array([0.70, 0.32, 0.16], dtype=np.float32)       # rust-terracotta sandstone
    c_ochre = np.array([0.82, 0.48, 0.27], dtype=np.float32)      # warm dusty sandstone caprock

    alb = c_sienna[None, None, :] * (1.0 - shelf[..., None]) + c_rust[None, None, :] * shelf[..., None]
    # Ochre wind-swept mineral strata highlights
    ochre_band = np.power(np.clip((shelf - 0.56) * 2.3, 0.0, 1.0), 1.3) * (0.55 + 0.45 * fbm_med)
    alb = alb * (1.0 - ochre_band[..., None] * 0.65) + c_ochre[None, None, :] * (ochre_band[..., None] * 0.65)
    # Dark oxidized ironstone bedding seams, vertical fractures & desert varnish
    dark_t = np.clip(ironstone_seam * 0.72 + cracks * 0.62 + varnish * 0.38, 0.0, 0.86)
    alb = alb * (1.0 - dark_t[..., None] * 0.68) + c_iron[None, None, :] * (dark_t[..., None] * 0.68)
    alb *= (0.88 + 0.24 * fbm_fine[..., None])
    alb_u8 = np.clip(alb * 255.0, 14, 240).astype(np.uint8)

    h_rock = (
        shelf * 0.48
        + ridge * 0.24
        - ironstone_seam * 0.42
        - cracks * 0.56
        + (fbm_fine - 0.5) * 0.20
    )
    nrm_u8 = _height_to_normal(h_rock, strength=4.8)

    ao = np.clip(1.0 - ironstone_seam * 0.38 - cracks * 0.52 - varnish * 0.18, 0.28, 1.0)
    rough = np.clip(0.84 + cracks * 0.10 + (fbm_med - 0.5) * 0.10 - ochre_band * 0.05, 0.76, 0.98)
    metal = np.full((S, S), 0.02, dtype=np.float32)
    orm_u8 = np.clip(np.stack([ao, rough, metal], axis=-1) * 255.0, 0, 255).astype(np.uint8)

    paths["rock_alb"] = os.path.join(tex_dir, "geonosis_rock_alb.jpg")
    paths["rock_nrm"] = os.path.join(tex_dir, "geonosis_rock_nrm.jpg")
    paths["rock_orm"] = os.path.join(tex_dir, "geonosis_rock_orm.jpg")
    _save_jpg(alb_u8, paths["rock_alb"], 92)
    _save_jpg(nrm_u8, paths["rock_nrm"], 92)
    _save_jpg(orm_u8, paths["rock_orm"], 90)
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

    # Albedo
    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    img_alb = bpy.data.images.load(alb_path, check_existing=True)
    img_alb.pack()
    tex_alb.image = img_alb
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    # Combined ORM (R=Occlusion, G=Roughness, B=Metallic) wired for glTF 2.0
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

    # Normal Map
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

    # Emissive Map
    if emi_path and emi_str > 0.0:
        tex_emi = nt.nodes.new("ShaderNodeTexImage")
        img_emi = bpy.data.images.load(emi_path, check_existing=True)
        img_emi.pack()
        tex_emi.image = img_emi
        nt.links.new(tex_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emi_str

    return mat


# ===========================================================================
# 3. Shared BMesh & Sculpting Utilities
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
    if xform is None:
        xform = Matrix.Identity(4)

    # Precompute cumulative arc length for clean distortion-free V coordinates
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

    # Bottom cap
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
            if radial_uv_caps:
                a0 = (2.0 * math.pi * s) / float(segs)
                a1 = (2.0 * math.pi * sn) / float(segs)
                f.loops[0][uv_layer].uv = (0.5, 0.5)
                f.loops[1][uv_layer].uv = (0.5 + 0.48 * math.cos(a1), 0.5 + 0.48 * math.sin(a1))
                f.loops[2][uv_layer].uv = (0.5 + 0.48 * math.cos(a0), 0.5 + 0.48 * math.sin(a0))
            else:
                a0 = (2.0 * math.pi * s) / float(segs)
                a1 = (2.0 * math.pi * sn) / float(segs)
                f.loops[0][uv_layer].uv = (0.5, 0.5)
                f.loops[1][uv_layer].uv = (0.5 + rb * v_scale * math.cos(a1), 0.5 + rb * v_scale * math.sin(a1))
                f.loops[2][uv_layer].uv = (0.5 + rb * v_scale * math.cos(a0), 0.5 + rb * v_scale * math.sin(a0))
            new_faces.append(f)

    # Top cap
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
            if radial_uv_caps:
                f.loops[0][uv_layer].uv = (0.5, 0.5)
                f.loops[1][uv_layer].uv = (0.5 + 0.48 * math.cos(a0), 0.5 + 0.48 * math.sin(a0))
                f.loops[2][uv_layer].uv = (0.5 + 0.48 * math.cos(a1), 0.5 + 0.48 * math.sin(a1))
            else:
                f.loops[0][uv_layer].uv = (0.5, 0.5)
                f.loops[1][uv_layer].uv = (0.5 + rt * v_scale * math.cos(a0), 0.5 + rt * v_scale * math.sin(a0))
                f.loops[2][uv_layer].uv = (0.5 + rt * v_scale * math.cos(a1), 0.5 + rt * v_scale * math.sin(a1))
            new_faces.append(f)

    return new_faces


def add_box_uv(bm, uv_layer, mat_idx, size_xyz, xform, bevel_w=0.04, bevel_segs=2, uv_scale=0.14):
    """Create a beveled mechanical box with local-aligned box UVs and crisp bevels."""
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

    inv_xform = xform.inverted_safe()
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
    return faces


def add_tube_between(bm, uv_layer, p0, p1, r0, r1, segs=24, mat_idx=1, uv_scale=0.18, cap=True):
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


def add_beveled_trapezoid(bm, uv_layer, mat_idx, bot_xy, top_xy, h, xform, bevel_w=0.05, uv_scale=0.14):
    """Create a beveled trapezoidal prism (local z in [0, h]) with clean UVs."""
    bx, by = bot_xy[0] * 0.5, bot_xy[1] * 0.5
    tx, ty = top_xy[0] * 0.5, top_xy[1] * 0.5
    local_pts = [
        (-bx, -by, 0.0), (bx, -by, 0.0), (bx, by, 0.0), (-bx, by, 0.0),
        (-tx, -ty, h), (tx, -ty, h), (tx, ty, h), (-tx, ty, h),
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

    inv_xform = xform.inverted_safe()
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
    return faces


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


def export_glb_and_inspect(obj, out_glb):
    os.makedirs(os.path.dirname(out_glb), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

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

    # Parse actual exported GLB binary to verify exact Y-up bounding box, mesh/tri counts, and packed images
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
        "size_kb": size_kb,
        "bbox_min": [round(v, 3) for v in gmin],
        "bbox_max": [round(v, 3) for v in gmax],
        "bbox_size": [round(gmax[k] - gmin[k], 3) for k in range(3)],
    }
    print(
        f"EXPORTED {os.path.basename(out_glb)}: tris={stats['tris']}, "
        f"meshes={stats['meshes']}, prims={stats['primitives']}, imgs={stats['images']}, "
        f"size={stats['size_kb']:.1f} KB, "
        f"bbox_min={stats['bbox_min']}, bbox_max={stats['bbox_max']}, size_xyz={stats['bbox_size']}"
    )
    return stats


# ===========================================================================
# 4. ASSET 1: CIS Hardcell-Class Interstellar Transport (geonosis_hardcell.glb)
# ===========================================================================

def _hardcell_hull_radius(z):
    """Exact tapered silhouette radius of the central Hardcell transport rocket-silo spire."""
    if z <= 2.4:
        return 1.38
    if z <= 4.4:
        t = (z - 2.4) / 2.0
        return 1.38 + (2.06 - 1.38) * (1.0 - (1.0 - t) ** 1.8)
    if z <= 9.2:
        t = (z - 4.4) / 4.8
        return 2.06 - 0.08 * t
    if z <= 15.6:
        t = (z - 9.2) / 6.4
        return 1.98 - 0.50 * (t ** 1.05)
    if z <= 17.0:
        t = (z - 15.6) / 1.4
        return 1.48 - 0.24 * t
    if z <= 20.5:
        t = (z - 17.0) / 3.5
        return 1.24 * (1.0 - t * 0.78)
    return 0.26


def build_hardcell_transport(repo_root, tex_dir):
    """
    Build CIS Hardcell-Class Interstellar Transport (Episode II & BF2 2017 Galactic Assault).
    Unit height: exactly 22.00m (Z=0.000..22.000 in Blender -> Y=0.000..22.000 in glTF),
    centered on X/Z, 3 splayed thruster/landing pods + 3 exposed amber fuel-cell weakpoints.
    """
    clear_scene()
    tp = generate_hardcell_textures(os.path.join(tex_dir, "hardcell"))

    mat_hull = make_pbr_mat("HC_Hull", tp["hull_alb"], tp["hull_nrm"], tp["hull_orm"], nrm_strength=1.18)
    mat_dark = make_pbr_mat("HC_DarkMetal", tp["dark_alb"], tp["dark_nrm"], tp["dark_orm"], nrm_strength=1.22)
    mat_fuel = make_pbr_mat("HC_FuelCell", tp["fuel_alb"], tp["fuel_nrm"], tp["fuel_orm"], tp["fuel_emi"], nrm_strength=1.0, emi_str=4.2)
    mat_thr = make_pbr_mat("HC_ThrusterCore", tp["thr_alb"], None, None, tp["thr_emi"], metallic=0.1, roughness=0.22, emi_str=5.8)
    mat_brg = make_pbr_mat("HC_BridgeGlass", tp["brg_alb"], None, None, tp["brg_emi"], metallic=0.82, roughness=0.14, emi_str=3.4)
    mats = [mat_hull, mat_dark, mat_fuel, mat_thr, mat_brg]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()

    # ------------------------------------------------------------------
    # A. Central Multi-Tier Sculpted Rocket-Silo Transport Hull (32 radial segs)
    # ------------------------------------------------------------------
    hull_profile = [
        # Underbelly heat-shield plenum
        (0.95, 2.38),
        (1.38, 2.46),
        (1.62, 2.80),
        (1.94, 3.45),
        (2.08, 4.30),
        (2.08, 5.10),
        # Recessed lower-mid waist collar
        (1.94, 5.20),
        (1.94, 5.42),
        (2.04, 5.52),
        # Fuel-bay armored core drum
        (2.02, 8.65),
        (1.90, 8.75),
        (1.90, 8.98),
        (2.04, 9.08),
        # Tier 1 main cargo cylinder
        (1.98, 9.22),
        (1.86, 11.15),
        (1.74, 11.24),
        (1.74, 11.42),
        (1.87, 11.50),
        # Tier 2 upper transport hull
        (1.73, 13.35),
        (1.61, 13.44),
        (1.61, 13.62),
        (1.72, 13.70),
        # Tier 3 sub-command hull tapering into bridge deck
        (1.52, 15.48),
        (1.64, 15.58),  # Lower bridge deck observation lip
        (1.64, 15.74),
        (1.34, 15.80),  # Recessed neck behind bridge windows
        (1.26, 16.72),
        (1.50, 16.82),  # Overhanging beveled bridge brow cowl
        (1.48, 17.04),
        (1.28, 17.16),
        # Upper tapered Techno Union nose cone & ogive cap
        (1.10, 18.05),
        (1.00, 18.12),
        (1.00, 18.24),
        (1.06, 18.30),
        (0.76, 19.45),
        (0.68, 19.52),
        (0.72, 19.60),
        (0.42, 20.38),
        (0.28, 20.58),
    ]
    add_lathe(bm, uv, hull_profile, segs=32, mat_idx=0, cap_bot=True, cap_top=True, u_rep=3.0, v_scale=0.14)

    # Recessed dark gunmetal horizontal expansion rings / armor collars (32 segs)
    for cz, cr_out, ch in [
        (5.31, 2.02, 0.24),
        (8.86, 1.98, 0.26),
        (11.33, 1.82, 0.22),
        (13.53, 1.69, 0.22),
        (15.66, 1.68, 0.16),
        (16.92, 1.54, 0.20),
        (18.18, 1.04, 0.16),
        (19.54, 0.72, 0.14),
    ]:
        ring_prof = [
            (cr_out - 0.12, cz - ch * 0.5),
            (cr_out, cz - ch * 0.32),
            (cr_out, cz + ch * 0.32),
            (cr_out - 0.12, cz + ch * 0.5),
        ]
        add_lathe(bm, uv, ring_prof, segs=32, mat_idx=1, cap_bot=False, cap_top=False, u_rep=4.0, v_scale=0.22)

    # Central underbelly auxiliary thruster bell (Z = 1.62 .. 2.48, glowing blue plasma throat!)
    aux_bell = [
        (1.06, 1.64),
        (1.16, 1.72),
        (0.96, 2.18),
        (1.04, 2.45),
    ]
    add_lathe(bm, uv, aux_bell, segs=32, mat_idx=1, cap_bot=False, cap_top=True, u_rep=2.0, v_scale=0.22)
    # Inner dark bell wall + bright recessed glowing cyan plasma core & lower lip glow ring
    aux_inner = [
        (0.98, 1.66),
        (0.76, 2.18),
    ]
    add_lathe(bm, uv, aux_inner, segs=32, mat_idx=1, cap_bot=False, cap_top=False, u_rep=2.0, v_scale=0.22)
    aux_glow = [
        (0.92, 1.72),
        (0.78, 1.98),
        (0.62, 2.14),
    ]
    add_lathe(bm, uv, aux_glow, segs=32, mat_idx=3, cap_bot=True, cap_top=False, radial_uv_caps=True)
    # Recessed glowing cyan pre-ignition exhaust collar vent ring around lower nozzle throat
    add_lathe(bm, uv, [(1.03, 1.78), (1.06, 1.84), (1.03, 1.90)], segs=32, mat_idx=3, cap_bot=False, cap_top=False)

    # Recessed Command Bridge Viewport Gallery (Z = 15.80 .. 16.72, 32 segs)
    brg_prof = [
        (1.38, 15.84),
        (1.31, 16.68),
    ]
    add_lathe(bm, uv, brg_prof, segs=32, mat_idx=4, cap_bot=False, cap_top=False, u_rep=2.0, v_scale=1.08)
    # 12 armored vertical viewport window mullions + upper brow sensor teeth
    for mi in range(12):
        ang = math.radians(mi * 30.0)
        rot_z = Matrix.Rotation(ang, 4, "Z")
        m_xf = rot_z @ Matrix.Translation((1.40, 0.0, 16.26)) @ Matrix.Rotation(math.radians(-4.5), 4, "Y")
        add_box_uv(bm, uv, 1, (0.20, 0.14, 0.94), m_xf, bevel_w=0.02, bevel_segs=1, uv_scale=0.25)

    # ------------------------------------------------------------------
    # B. Dorsal Comms Antennae, Spire Needle & Telemetry Vanes (Z = 20.5 .. 22.00)
    # ------------------------------------------------------------------
    spire_prof = [
        (0.32, 20.48),
        (0.24, 20.68),
        (0.16, 20.76),
        (0.13, 21.18),
        (0.085, 21.24),
        (0.065, 21.62),
        (0.038, 21.66),
        (0.022, 21.96),
        (0.008, 22.00),
    ]
    add_lathe(bm, uv, spire_prof, segs=24, mat_idx=1, cap_bot=False, cap_top=True, u_rep=1.0, v_scale=0.4)
    # Telemetry collar ring & dish rings on spire
    for sz, sr in [(20.78, 0.28), (21.22, 0.19), (21.56, 0.12)]:
        add_lathe(bm, uv, [(sr, sz - 0.04), (sr + 0.03, sz), (sr, sz + 0.04)], segs=24, mat_idx=0, cap_bot=True, cap_top=True)
    # 3 slender angled dorsal telemetry vanes & secondary whip antennae
    for vi in range(3):
        ang = math.radians(vi * 120.0 + 30.0)
        rot_z = Matrix.Rotation(ang, 4, "Z")
        # Angled dorsal telemetry fin vane
        v_xf = rot_z @ Matrix.Translation((0.40, 0.0, 20.42)) @ Matrix.Rotation(math.radians(-12.0), 4, "Y")
        add_beveled_trapezoid(bm, uv, 1, (0.36, 0.08), (0.14, 0.05), 1.02, v_xf, bevel_w=0.015, uv_scale=0.25)
        # Secondary thin telemetry rod antenna
        p0 = rot_z @ Vector((0.34, 0.12, 20.38))
        p1 = rot_z @ Vector((0.28, 0.12, 21.68))
        add_tube_between(bm, uv, p0, p1, 0.026, 0.014, segs=24, mat_idx=1)

    # ------------------------------------------------------------------
    # C. Fluted Vertical Armored Structural Spines, Ribs & Hull Greebles (12 flanks)
    # ------------------------------------------------------------------
    for ri in range(6):
        ang = math.radians(ri * 60.0)
        rot_z = Matrix.Rotation(ang, 4, "Z")
        is_pod_flank = (ri % 2 == 0)

        # Tall tapered vertical armored dorsal spine running up upper hull (Z = 9.0 .. 15.5)
        z_segs = [(9.05, 11.15), (11.50, 13.38), (13.70, 15.48)]
        for z0, z1 in z_segs:
            zm = 0.5 * (z0 + z1)
            r_mid = _hardcell_hull_radius(zm)
            slope_deg = math.degrees(math.atan2(_hardcell_hull_radius(z0) - _hardcell_hull_radius(z1), z1 - z0))
            xf = rot_z @ Matrix.Translation((r_mid + 0.08, 0.0, zm)) @ Matrix.Rotation(math.radians(-slope_deg), 4, "Y")
            add_box_uv(bm, uv, 0, (0.36, 0.44, (z1 - z0) * 0.96), xf, bevel_w=0.045, bevel_segs=2, uv_scale=0.15)
            # Dark structural spline spine inlaid down center of rib
            xf_in = rot_z @ Matrix.Translation((r_mid + 0.24, 0.0, zm)) @ Matrix.Rotation(math.radians(-slope_deg), 4, "Y")
            add_box_uv(bm, uv, 1, (0.14, 0.18, (z1 - z0) * 0.92), xf_in, bevel_w=0.02, bevel_segs=1, uv_scale=0.22)

        # Upper nose-cone vertical beveled stabilizer / air-brake fins (Z = 17.1 .. 20.1)
        f_xf = rot_z @ Matrix.Translation((0.92, 0.0, 17.12)) @ Matrix.Rotation(math.radians(-16.0), 4, "Y")
        add_beveled_trapezoid(bm, uv, 0, (0.48, 0.16), (0.18, 0.10), 2.85, f_xf, bevel_w=0.025, uv_scale=0.18)

        # Mid-hull maintenance hatches, sensor blisters & armor plates on alternate faces
        ang_mid = math.radians(ri * 60.0 + 30.0)
        rot_m = Matrix.Rotation(ang_mid, 4, "Z")
        # Vertical external pressurized conduit pipe running along mid hull (Z = 9.2 .. 15.4)
        p_bot = rot_m @ Vector((_hardcell_hull_radius(9.3) + 0.14, 0.0, 9.3))
        p_top = rot_m @ Vector((_hardcell_hull_radius(15.3) + 0.14, 0.0, 15.3))
        add_tube_between(bm, uv, p_bot, p_top, 0.085, 0.075, segs=24, mat_idx=1)
        for cz in (10.2, 12.2, 14.2):
            cr = _hardcell_hull_radius(cz)
            c_xf = rot_m @ Matrix.Translation((cr + 0.09, 0.0, cz))
            add_box_uv(bm, uv, 0, (0.24, 0.36, 0.26), c_xf, bevel_w=0.025, bevel_segs=1, uv_scale=0.22)

        # Armored sensor blister & recessed louvered maintenance hatch on hull tier 1-2
        if is_pod_flank:
            h_xf = rot_m @ Matrix.Translation((_hardcell_hull_radius(12.4) + 0.05, 0.34, 12.4))
            add_box_uv(bm, uv, 0, (0.26, 0.56, 1.15), h_xf, bevel_w=0.035, bevel_segs=2, uv_scale=0.18)
            # Hemispherical armored sensor blister pod (24 segs)
            blist_xf = rot_m @ Matrix.Translation((_hardcell_hull_radius(14.5) + 0.04, 0.0, 14.5)) @ Matrix.Rotation(math.radians(90.0), 4, "Y")
            b_prof = [(0.26, 0.0), (0.24, 0.12), (0.16, 0.22), (0.04, 0.27)]
            add_lathe(bm, uv, b_prof, segs=24, mat_idx=1, xform=blist_xf, cap_bot=False, cap_top=True)
        else:
            # Upper cargo hatch frame & dark ventilation louvers
            h_xf = rot_m @ Matrix.Translation((_hardcell_hull_radius(10.3) + 0.06, 0.0, 10.3))
            add_box_uv(bm, uv, 1, (0.22, 0.72, 1.02), h_xf, bevel_w=0.03, bevel_segs=1, uv_scale=0.20)

    # ------------------------------------------------------------------
    # D. 3 Iconic Splayed Engine / Landing Pods (0, 120, 240 deg, Z = 0.000 .. 11.4)
    # ------------------------------------------------------------------
    for pod_i in range(3):
        ang = math.radians(pod_i * 120.0)
        rot_z = Matrix.Rotation(ang, 4, "Z")

        # Pod nacelle center axis: leans outward ~7.2 deg from Z=11.0 (r=2.66) down to Z=1.8 (r=3.82)
        p_top_nac = Vector((2.66, 0.0, 11.0))
        p_bot_nac = Vector((3.82, 0.0, 1.80))
        nac_axis = p_top_nac - p_bot_nac
        nac_len = nac_axis.length
        nac_quat = nac_axis.normalized().to_track_quat("Z", "Y")
        nac_xf = rot_z @ Matrix.Translation(p_bot_nac) @ nac_quat.to_matrix().to_4x4()

        # 1. Heavy Cylindrical/Tapered Thruster Nacelle (32 radial segs!)
        nac_prof = [
            # Lower thruster housing skirt flange
            (1.08, 0.00),
            (1.16, 0.18),
            (1.14, 1.25),
            # Recessed dark ring channel
            (1.04, 1.32),
            (1.04, 1.54),
            (1.13, 1.62),
            # Mid thruster fuel-compressor drum
            (1.08, 4.15),
            (0.98, 4.24),
            (0.98, 4.46),
            (1.07, 4.55),
            # Upper tapered thruster cowling
            (0.96, 6.75),
            (0.84, 7.65),
            (0.62, 8.48),
            (0.36, 9.05),
            (0.14, 9.35),
        ]
        add_lathe(bm, uv, nac_prof, segs=32, mat_idx=0, xform=nac_xf, cap_bot=True, cap_top=True, u_rep=2.0, v_scale=0.16)

        # Raised dark armored reinforcement bands along thruster nacelle (32 segs)
        for bz, br in [(1.43, 1.12), (4.35, 1.06), (6.72, 1.00)]:
            band_p = [(br - 0.08, bz - 0.14), (br + 0.04, bz - 0.09), (br + 0.04, bz + 0.09), (br - 0.08, bz + 0.14)]
            add_lathe(bm, uv, band_p, segs=32, mat_idx=1, xform=nac_xf, cap_bot=False, cap_top=False, u_rep=3.0, v_scale=0.22)

        # Outer vertical armored radiator spine & heat-shield fins along nacelle exterior
        for fa in (-35.0, 0.0, 35.0):
            frot = Matrix.Rotation(math.radians(fa), 4, "Z")
            w_rib = 0.24 if fa == 0.0 else 0.15
            rib_xf = nac_xf @ frot @ Matrix.Translation((1.10, 0.0, 3.85))
            add_box_uv(bm, uv, 0 if fa == 0.0 else 1, (0.28, w_rib, 6.35), rib_xf, bevel_w=0.035, bevel_segs=2, uv_scale=0.16)
        # Upper pod cooling intake hood on outer flank
        hood_xf = nac_xf @ Matrix.Translation((0.92, 0.0, 7.15)) @ Matrix.Rotation(math.radians(16.0), 4, "Y")
        add_box_uv(bm, uv, 1, (0.38, 0.56, 1.45), hood_xf, bevel_w=0.04, bevel_segs=2, uv_scale=0.20)

        # 2. Inner Ribbed Exhaust Bell Nozzle + Glowing Cyan-Blue Pre-Ignition Thruster Core (32 segs!)
        # Positioned vertically at the bottom of the nacelle (Z = 0.78 .. 2.22) so the bell & blue plasma core read clearly!
        bell_base = rot_z @ Vector((3.84, 0.0, 0.78))
        bell_xf = Matrix.Translation(bell_base) @ rot_z
        # Outer flared double-walled thruster bell
        bell_outer = [
            (1.12, 0.00),
            (1.18, 0.08),
            (1.06, 0.44),
            (0.92, 0.96),
            (0.88, 1.38),
            (1.06, 1.48),
        ]
        add_lathe(bm, uv, bell_outer, segs=32, mat_idx=1, xform=bell_xf, cap_bot=False, cap_top=True, u_rep=2.0, v_scale=0.25)
        # Glowing cyan-blue pre-ignition rim cooling slots around mid-bell (32 segs)
        add_lathe(
            bm, uv,
            [(1.03, 0.48), (1.07, 0.56), (1.01, 0.64)],
            segs=32, mat_idx=3, xform=bell_xf, cap_bot=False, cap_top=False,
        )
        # Inner dark bell throat lining
        bell_inner = [
            (1.04, 0.02),
            (0.84, 0.46),
            (0.74, 1.12),
        ]
        add_lathe(bm, uv, bell_inner, segs=32, mat_idx=1, xform=bell_xf, cap_bot=False, cap_top=False, u_rep=2.0, v_scale=0.25)
        # Glowing cyan-blue ion pre-ignition plasma cone & concentric emitter rings deep inside bell
        glow_prof = [
            (0.98, 0.08),
            (0.82, 0.48),
            (0.62, 0.98),
        ]
        add_lathe(bm, uv, glow_prof, segs=32, mat_idx=3, xform=bell_xf, cap_bot=True, cap_top=False, radial_uv_caps=True)
        # 12 external radial nozzle actuator ribs around the exhaust bell
        for nri in range(12):
            nang = math.radians(nri * 30.0)
            nxf = bell_xf @ Matrix.Rotation(nang, 4, "Z") @ Matrix.Translation((1.05, 0.0, 0.68)) @ Matrix.Rotation(math.radians(-11.0), 4, "Y")
            add_box_uv(bm, uv, 1, (0.16, 0.09, 1.24), nxf, bevel_w=0.015, bevel_segs=1, uv_scale=0.25)

        # 3. Heavy Armored Hydraulic Connecting Struts / Pylons (Nacelle -> Central Hull)
        # Upper heavy beveled box-girder pylon (Z = 8.4 .. 9.6)
        up_xf = rot_z @ Matrix.Translation((2.32, 0.0, 8.95)) @ Matrix.Rotation(math.radians(8.0), 4, "Y")
        add_box_uv(bm, uv, 0, (1.65, 0.92, 1.18), up_xf, bevel_w=0.06, bevel_segs=2, uv_scale=0.15)
        # Mid-lower heavy armored horizontal box-pylon (Z = 4.2 .. 5.8)
        lo_xf = rot_z @ Matrix.Translation((2.64, 0.0, 4.95)) @ Matrix.Rotation(math.radians(-6.0), 4, "Y")
        add_box_uv(bm, uv, 0, (2.10, 1.12, 1.48), lo_xf, bevel_w=0.07, bevel_segs=2, uv_scale=0.15)
        # Recessed dark structural gusset web connecting upper and lower pylons
        web_xf = rot_z @ Matrix.Translation((2.46, 0.0, 6.95))
        add_box_uv(bm, uv, 1, (1.50, 0.42, 2.95), web_xf, bevel_w=0.04, bevel_segs=1, uv_scale=0.18)
        # Twin angled hydraulic piston struts + cryogenic fuel manifold pipes (24 segs!)
        for sy in (-0.42, 0.42):
            # Lower diagonal shock-strut brace (hull belly -> lower nacelle)
            p_h0 = rot_z @ Vector((1.65, sy * 1.15, 3.15))
            p_n0 = rot_z @ Vector((3.45, sy * 1.05, 2.25))
            add_tube_between(bm, uv, p_h0, p_n0, 0.16, 0.14, segs=24, mat_idx=1)
            # Hydraulic actuator sleeve mid-strut
            pm = (p_h0 + p_n0) * 0.5
            add_tube_between(bm, uv, p_h0.lerp(pm, 0.45), p_n0.lerp(pm, 0.45), 0.22, 0.22, segs=24, mat_idx=0)
            # Upper diagonal compression strut (hull mid -> upper nacelle)
            p_h1 = rot_z @ Vector((1.95, sy * 1.0, 6.55))
            p_n1 = rot_z @ Vector((3.02, sy * 0.92, 7.65))
            add_tube_between(bm, uv, p_h1, p_n1, 0.13, 0.13, segs=24, mat_idx=1)
            # Curved pressurized fuel feed manifold running down side of pylon
            p_f0 = rot_z @ Vector((2.10, sy * 1.38, 8.20))
            p_f1 = rot_z @ Vector((2.98, sy * 1.38, 5.55))
            add_tube_between(bm, uv, p_f0, p_f1, 0.10, 0.10, segs=24, mat_idx=1)

        # 4. Wide Splayed Armored Landing Footpads Seated DEAD-FLAT at Z = 0.000!
        # Heavy armored landing collar ring wrapping lower nacelle at Z = 2.08
        col_xf = Matrix.Translation(rot_z @ Vector((3.82, 0.0, 2.08))) @ rot_z
        add_lathe(
            bm, uv,
            [(1.12, -0.26), (1.32, -0.18), (1.34, 0.18), (1.14, 0.28)],
            segs=32, mat_idx=0, xform=col_xf, cap_bot=True, cap_top=True, u_rep=2.0, v_scale=0.18,
        )
        # 3 heavy splayed armored landing toes/legs around each thruster bell (outer + left-flank + right-flank)
        # Flanking toes sit at +/-105 deg so nothing pokes awkwardly beneath the central belly bell!
        toe_configs = [
            (0.0, 1.44, (1.36, 1.28, 0.38)),     # Big outer primary landing shoe
            (104.0, 1.18, (0.98, 0.92, 0.32)),   # Left flanking stabilizing footpad
            (-104.0, 1.18, (0.98, 0.92, 0.32)),  # Right flanking stabilizing footpad
        ]
        for tang_deg, tout_r, pad_sz in toe_configs:
            trot = rot_z @ Matrix.Translation((3.82, 0.0, 0.0)) @ Matrix.Rotation(math.radians(tang_deg), 4, "Z")
            # Wide beveled armored landing footpad resting flush on Z = 0.000!
            pad_h = pad_sz[2]
            pad_xf = trot @ Matrix.Translation((tout_r, 0.0, 0.0))
            add_beveled_trapezoid(
                bm, uv, 0,
                (pad_sz[0], pad_sz[1]),
                (pad_sz[0] * 0.72, pad_sz[1] * 0.72),
                pad_h,
                pad_xf,
                bevel_w=0.045,
                uv_scale=0.18,
            )
            # Dark tread sole plate at bottom of footpad (exact Z = 0.000 .. 0.08)
            sole_xf = trot @ Matrix.Translation((tout_r, 0.0, 0.04))
            add_box_uv(bm, uv, 1, (pad_sz[0] * 1.04, pad_sz[1] * 1.04, 0.08), sole_xf, bevel_w=0.015, bevel_segs=1, uv_scale=0.22)
            # Heavy angled landing gear shock strut connecting nacelle collar down to footpad ankle
            p_col = trot @ Vector((1.16, 0.0, 2.12))
            p_ank = trot @ Vector((tout_r - 0.06, 0.0, pad_h - 0.04))
            add_tube_between(bm, uv, p_col, p_ank, 0.22, 0.18, segs=24, mat_idx=1)
            # Outer armored piston sleeve + hydraulic shin guard
            add_tube_between(bm, uv, p_col.lerp(p_ank, 0.12), p_col.lerp(p_ank, 0.62), 0.28, 0.26, segs=24, mat_idx=0)
            # Ankle hinge housing drum (24 segs)
            ank_xf = trot @ Matrix.Translation((tout_r - 0.06, 0.0, pad_h + 0.06)) @ Matrix.Rotation(math.radians(90.0), 4, "X")
            add_lathe(bm, uv, [(0.24, -0.34), (0.24, 0.34)], segs=24, mat_idx=1, xform=ank_xf, cap_bot=True, cap_top=True)

    # ------------------------------------------------------------------
    # E. 3 Exposed Lower-Mid Glowing Amber Fuel Cells (BF2 2017 Iconic Weakpoints!)
    #    Located at 60, 180, 300 deg directly between the 3 thruster pods (Z = 4.6 .. 8.7)
    # ------------------------------------------------------------------
    for fi in range(3):
        ang = math.radians(fi * 120.0 + 60.0)
        rot_z = Matrix.Rotation(ang, 4, "Z")

        # Recessed armored bay frame: upper blast hood, lower containment pan, side cheek bulkheads
        hood_xf = rot_z @ Matrix.Translation((2.18, 0.0, 8.62)) @ Matrix.Rotation(math.radians(16.0), 4, "Y")
        add_box_uv(bm, uv, 0, (1.18, 1.72, 0.34), hood_xf, bevel_w=0.045, bevel_segs=2, uv_scale=0.16)
        pan_xf = rot_z @ Matrix.Translation((2.18, 0.0, 4.62)) @ Matrix.Rotation(math.radians(-16.0), 4, "Y")
        add_box_uv(bm, uv, 0, (1.18, 1.72, 0.34), pan_xf, bevel_w=0.045, bevel_segs=2, uv_scale=0.16)
        for sy in (-0.82, 0.82):
            chk_xf = rot_z @ Matrix.Translation((2.12, sy, 6.62))
            add_box_uv(bm, uv, 1, (1.02, 0.24, 4.02), chk_xf, bevel_w=0.035, bevel_segs=2, uv_scale=0.18)

        # Backplate manifold inside fuel bay
        bk_xf = rot_z @ Matrix.Translation((1.88, 0.0, 6.62))
        add_box_uv(bm, uv, 1, (0.34, 1.48, 3.72), bk_xf, bevel_w=0.03, bevel_segs=1, uv_scale=0.20)

        # Twin Stacked Ribbed Spherical/Capsule Pressurized Glowing Amber Fuel Cells (32 segs!)
        for tank_z in (5.68, 7.56):
            tank_xf = rot_z @ Matrix.Translation((2.24, 0.0, tank_z))
            # Smooth 16-ring pressurized capsule/sphere profile
            t_prof = []
            r_eq = 0.66
            h_half = 0.78
            n_rings = 16
            for k in range(n_rings + 1):
                phi = -math.pi * 0.5 + math.pi * (k / float(n_rings))
                rr = max(0.06, r_eq * math.cos(phi))
                zz = h_half * math.sin(phi)
                t_prof.append((rr, zz))
            add_lathe(bm, uv, t_prof, segs=32, mat_idx=2, xform=tank_xf, cap_bot=True, cap_top=True, u_rep=2.0, v_scale=0.55)

            # Dark armored equatorial pressure collar & polar valve end-caps on each glowing tank
            eq_prof = [(r_eq + 0.02, -0.09), (r_eq + 0.07, -0.06), (r_eq + 0.07, 0.06), (r_eq + 0.02, 0.09)]
            add_lathe(bm, uv, eq_prof, segs=32, mat_idx=1, xform=tank_xf, cap_bot=False, cap_top=False)
            for pol_z in (-h_half - 0.04, h_half + 0.04):
                p_xf = tank_xf @ Matrix.Translation((0.0, 0.0, pol_z))
                add_lathe(bm, uv, [(0.26, -0.07), (0.22, 0.07)], segs=24, mat_idx=1, xform=p_xf, cap_bot=True, cap_top=True)

        # Central coupler pipe joining the two stacked fuel cells (24 segs)
        add_tube_between(
            bm, uv,
            rot_z @ Vector((2.24, 0.0, 6.40)),
            rot_z @ Vector((2.24, 0.0, 6.84)),
            0.22, 0.22, segs=24, mat_idx=1,
        )

        # Structural Protective Cage Bars arching in front of the glowing amber fuel cells!
        for cy in (-0.54, -0.20, 0.20, 0.54):
            # Vertical curved roll-cage ribs (3 straight segments forming an arched cage bar)
            pts = [
                rot_z @ Vector((2.64, cy, 4.74)),
                rot_z @ Vector((2.98, cy, 5.45)),
                rot_z @ Vector((2.98, cy, 7.80)),
                rot_z @ Vector((2.64, cy, 8.50)),
            ]
            for pi in range(len(pts) - 1):
                add_tube_between(bm, uv, pts[pi], pts[pi + 1], 0.052, 0.052, segs=24, mat_idx=1)
        # 2 horizontal armored cage tie-bars across the fuel cell weakpoint
        for hz in (5.68, 6.62, 7.56):
            p_l = rot_z @ Vector((2.98, -0.78, hz))
            p_r = rot_z @ Vector((2.98, 0.78, hz))
            add_tube_between(bm, uv, p_l, p_r, 0.055, 0.055, segs=24, mat_idx=1)

    # Guarantee exact ground seating Z_min == 0.000 and exact height Z_max == 22.000
    min_z = min(v.co.z for v in bm.verts)
    max_z = max(v.co.z for v in bm.verts)
    if abs(min_z) > 1e-5:
        for v in bm.verts:
            v.co.z -= min_z
        max_z -= min_z
    if abs(max_z - 22.0) > 1e-3:
        sc = 22.0 / max_z
        for v in bm.verts:
            v.co *= sc

    obj = finalize_mesh_obj("GeonosisHardcell", bm, mats, split_angle_deg=38.0)
    out_glb = os.path.join(repo_root, "assets", "env", "geonosis_hardcell.glb")
    stats = export_glb_and_inspect(obj, out_glb)
    return stats


# ===========================================================================
# 5. ASSET 2: Geonosian Trippa Hive Cathedral Spire (geonosis_hive_spire.glb)
# ===========================================================================

def _hive_spire_eval(z, ang, height, r_base, r_mid, r_tip, n_flutes, twist, sway_x, sway_y, seed):
    """Evaluate organic sculpted Geonosian termite-cathedral spire surface radius & center offset."""
    t = max(0.0, min(1.0, z / max(0.01, height)))

    # Concave monumental cathedral taper + wide flared rocky talus skirt near base
    if z < 0.0:
        skirt_t = min(1.0, -z / 1.0)
        base_r = r_base * (1.0 + 0.34 * skirt_t)
    else:
        # Smooth concave sweep from flared talus skirt -> fluted cathedral shaft -> pointed pinnacle
        flare = math.exp(-t * 5.2) * (r_base - r_mid)
        taper = r_mid * ((1.0 - t) ** 0.78) + r_tip * (t ** 1.4)
        base_r = flare + taper

    # Natural wind-carved organic S-curve sway
    cx = sway_x * math.sin(t * math.pi * 1.15) * (t ** 0.85)
    cy = sway_y * math.sin(t * math.pi * 0.95 + 0.6) * (t ** 0.85)

    # Prominent Gothic-organic termite-mound vertical flute ribs (stronger toward base & mid)
    flute_phase = ang * n_flutes + t * twist + 0.25 * math.sin(ang * 2.0 + seed)
    flute_raw = math.pow(abs(math.cos(flute_phase * 0.5)), 1.55)
    flute_amp = (0.30 * math.exp(-t * 1.45) + 0.07) * r_base * (1.0 - 0.75 * (t ** 2.6))
    r = base_r + (flute_raw - 0.38) * flute_amp

    # Layered horizontal sedimentary erosion ledges (stepped wind-carved ribs!)
    strata_w = z * 1.05 + 0.35 * math.sin(ang * 2.0 + seed * 0.7)
    s_rib = math.sin(strata_w * math.pi) * 0.5 + 0.5
    s_sharp = (s_rib ** 2.2) - 0.32
    s_micro = math.sin(z * 2.75 * math.pi + ang) * 0.35
    strata_amp = (0.24 + 0.16 * (1.0 - t)) * (1.0 - 0.65 * (t ** 3.0))
    r += (s_sharp * 0.78 + s_micro * 0.22) * strata_amp

    # Organic 3D multi-octave eroded rock & termite-clay relief
    nx = math.cos(ang) * max(0.3, r) * 0.24 + seed * 1.7
    ny = math.sin(ang) * max(0.3, r) * 0.24 - seed * 1.3
    nz = z * 0.22
    rock_n = fbm3(nx, ny, nz, octaves=3, seed=int(seed * 31) + 17)
    ridge_n = ridged3(nx * 1.35, ny * 1.35, nz * 1.1, octaves=2, seed=int(seed * 47) + 91) - 0.5
    r += (rock_n * 0.36 + ridge_n * 0.24) * (1.0 - 0.70 * (t ** 2.5))

    # Sculpted irregular crown finial near tip (avoid pinpoint cone!)
    if t > 0.90:
        ct = (t - 0.90) / 0.10
        crown = 0.14 * r_base * (1.0 - ct) * (0.5 + 0.5 * math.cos(ang * 3.0 + seed))
        r = max(0.14, r * (1.0 - 0.68 * (ct ** 1.6)) + crown)

    r = max(0.12, r)
    return r, cx, cy


def _add_hive_spire_mesh(
    bm,
    uv_layer,
    center_xy,
    z_min,
    height,
    r_base,
    r_mid,
    r_tip,
    n_flutes,
    twist,
    sway_x,
    sway_y,
    seed,
    rad_segs=40,
    z_rings=44,
    mat_idx=0,
    u_rep=4.0,
    v_scale=0.14,
    portal_carves=None,
):
    """
    Build a high-res sculpted organic Geonosian spire with seamless UVs AND genuine inward
    cavern carving behind every portal opening so glowing interior alcoves are NEVER occluded!
    """
    ox, oy = center_xy
    zs = [z_min + (height - z_min) * (zi / float(z_rings)) for zi in range(z_rings + 1)]

    grid = []
    for z in zs:
        row = []
        for si in range(rad_segs):
            ang = (2.0 * math.pi * si) / float(rad_segs)
            r, cx, cy = _hive_spire_eval(z, ang, height, r_base, r_mid, r_tip, n_flutes, twist, sway_x, sway_y, seed)
            # Carve genuine inward cavern niches right where hive portals sit so the glowing alcove is unobstructed!
            if portal_carves:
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

    # Sculpted jagged organic pinnacle crown at top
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
    """Build a sweeping sculpted Geonosian flying-buttress stone walkway/arch with eroded ribs & clean UVs."""
    v0 = Vector(p_start)
    v1 = Vector(p_end)
    horiz = Vector((v1.x - v0.x, v1.y - v0.y, 0.0))
    span_len = horiz.length
    if span_len < 0.2:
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
        p_prev = centers[max(0, si - 1)]
        p_next = centers[min(span_segs, si + 1)]
        tang = (p_next - p_prev).normalized()
        up = side.cross(tang).normalized()
        if up.z < 0.0:
            up = -up

        # Slender vaulted center, flared solid piers at both ends
        flare = 1.0 + 0.58 * ((2.0 * t - 1.0) ** 2)
        w_loc = width * (0.72 + 0.36 * ((2.0 * t - 1.0) ** 2))
        h_loc = thickness * flare

        ring = []
        for ci in range(cross_segs):
            a = (2.0 * math.pi * ci) / float(cross_segs)
            ca = math.cos(a)
            sa = math.sin(a)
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
        r0 = rings[si]
        r1 = rings[si + 1]
        u0 = arc_s[si] * 0.18
        u1 = arc_s[si + 1] * 0.18
        for ci in range(cross_segs):
            cn = (ci + 1) % cross_segs
            v_c0 = (ci / float(cross_segs)) * 2.0
            v_c1 = ((ci + 1) / float(cross_segs)) * 2.0
            f = bm.faces.new((r0[ci], r1[ci], r1[cn], r0[cn]))
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv_layer].uv = (u0, v_c0)
            f.loops[1][uv_layer].uv = (u1, v_c0)
            f.loops[2][uv_layer].uv = (u1, v_c1)
            f.loops[3][uv_layer].uv = (u0, v_c1)


def _add_hive_portal_alcove(bm, uv_layer, center_pos, outward_dir, rx, rz, depth, mat_stone=0, mat_glow=1, segs=24, seed=0):
    """
    Build a multi-layered beveled recessed oval Geonosian hive portal alcove:
      - Sculpted protruding sandstone arch-hood / organic brow frame embedded cleanly into the carved spire niche
      - Deeply shadowed beveled tunnel throat
      - Warm glowing amber interior hive cavern diaphragm cleanly unobstructed inside the tunnel!
    """
    fwd = Vector((outward_dir.x, outward_dir.y, 0.0)).normalized()
    up = Vector((0.0, 0.0, 1.0))
    right = up.cross(fwd).normalized()
    c = Vector(center_pos)

    def oval_pt(a, sx, sz):
        ca = math.cos(a)
        sa = math.sin(a)
        top_pinch = 1.0 - 0.18 * max(0.0, sa) ** 1.5
        bot_flat = 0.86 if sa < -0.32 else 1.0
        return ca * sx * top_pinch, sa * sz * bot_flat

    # Protruding organic arch hood (+0.52m proud of spire surface) stepping inward into recessed glow chamber
    stations = [
        (-0.55, 1.58, 1.46),          # Rear collar embedded deeply in spire wall
        (0.42, 1.38, 1.32),           # Bold sculpted sandstone brow ridge
        (0.54, 1.12, 1.10),           # Beveled portal arch lip crest
        (0.34, 0.96, 0.96),           # Inner chamfer shoulder
        (-depth * 0.48, 0.84, 0.86),  # Deep recessed shadowed stone throat
    ]
    rings = []
    for d_off, sc_x, sc_z in stations:
        ring = []
        for si in range(segs):
            a = (2.0 * math.pi * si) / float(segs)
            px, pz = oval_pt(a, rx * sc_x, rz * sc_z)
            # Overhanging upper brow hood flares slightly further outward at top of arch!
            brow_extra = 0.16 * max(0.0, math.sin(a)) if d_off > 0.25 else 0.0
            wob = 1.0 + 0.06 * math.sin(a * 5.0 + seed) if sc_x > 1.1 else 1.0
            co = c + right * (px * wob) + up * (pz * wob) + fwd * (d_off + brow_extra)
            ring.append(bm.verts.new(co))
        rings.append(ring)

    for ri in range(len(rings) - 1):
        r0 = rings[ri]
        r1 = rings[ri + 1]
        for si in range(segs):
            sn = (si + 1) % segs
            f = bm.faces.new((r0[si], r0[sn], r1[sn], r1[si]))
            f.material_index = mat_stone
            f.smooth = True
            for lp in f.loops:
                lc = lp.vert.co
                lp[uv_layer].uv = ((lc.x + lc.y) * 0.18, lc.z * 0.16)

    # Cap buried rear of rings[0] so the entire portal alcove is a watertight closed manifold
    # (guarantees recalc_face_normals ALWAYS points the glowing amber cavern disc cleanly outward!)
    v_rear = bm.verts.new(c + fwd * (-0.62))
    for si in range(segs):
        sn = (si + 1) % segs
        fr = bm.faces.new((v_rear, rings[0][sn], rings[0][si]))
        fr.material_index = mat_stone
        fr.smooth = False
        for lp in fr.loops:
            lp[uv_layer].uv = (0.5, 0.5)

    # Recessed glowing warm-amber interior hive cavern diaphragm seated cleanly at back of tunnel
    # (spire wall behind it was carved back by -(depth + 0.65), so zero occlusion!)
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


def _add_sculpted_rock_boulder(bm, uv_layer, center_xyz, radii_xyz, mat_idx=0, segs_u=24, segs_v=14, seed=1, strata_scale=0.14):
    """Create a sculpted angular stratified sandstone boulder/talus outcrop (NOT a primitive sphere!)."""
    cx, cy, cz = center_xyz
    rx, ry, rz = radii_xyz
    rings = []
    for vi in range(1, segs_v):
        phi = -math.pi * 0.5 + math.pi * (vi / float(segs_v))
        cphi = math.cos(phi)
        sphi = math.sin(phi)
        row = []
        for ui in range(segs_u):
            th = (2.0 * math.pi * ui) / float(segs_u)
            dx = cphi * math.cos(th)
            dy = cphi * math.sin(th)
            dz = sphi
            # Flatten bottom slightly and flatten top mesa-style
            if dz > 0.55:
                dz = 0.55 + (dz - 0.55) * 0.45
            wx = cx + dx * rx
            wy = cy + dy * ry
            wz = cz + dz * rz
            # Angular strata ledges + ridged fracture noise
            n1 = fbm3(wx * 0.35, wy * 0.35, wz * 0.55, octaves=3, seed=seed)
            n2 = ridged3(wx * 0.65, wy * 0.65, wz * 0.85, octaves=2, seed=seed + 19) - 0.45
            strata = math.sin(wz * 2.2) * 0.08
            disp = 1.0 + n1 * 0.24 + n2 * 0.16 + strata
            co = Vector((cx + dx * rx * disp, cy + dy * ry * disp, cz + dz * rz * (1.0 + n1 * 0.12)))
            row.append(bm.verts.new(co))
        rings.append(row)

    v_bot = bm.verts.new(Vector((cx, cy, cz - rz * 0.92)))
    v_top = bm.verts.new(Vector((cx, cy, cz + rz * 0.72)))

    def set_rock_uv(f):
        f.normal_update()
        ax, ay = abs(f.normal.x), abs(f.normal.y)
        for lp in f.loops:
            p = lp.vert.co
            u = p.y * strata_scale if ax > ay else p.x * strata_scale
            lp[uv_layer].uv = (u, p.z * strata_scale)

    for vi in range(len(rings) - 1):
        r0 = rings[vi]
        r1 = rings[vi + 1]
        for ui in range(segs_u):
            un = (ui + 1) % segs_u
            f = bm.faces.new((r0[ui], r0[un], r1[un], r1[ui]))
            f.material_index = mat_idx
            f.smooth = True
            set_rock_uv(f)

    for ui in range(segs_u):
        un = (ui + 1) % segs_u
        fb = bm.faces.new((v_bot, rings[0][un], rings[0][ui]))
        fb.material_index = mat_idx
        fb.smooth = True
        set_rock_uv(fb)
        ft = bm.faces.new((v_top, rings[-1][ui], rings[-1][un]))
        ft.material_index = mat_idx
        ft.smooth = True
        set_rock_uv(ft)


def build_hive_spire(repo_root, tex_dir):
    """
    Build Geonosian Trippa Hive Cathedral Spire (Battlefront II 2017 skyline centerpiece).
    Monumental central fluted sandstone cathedral spire + 3 fused asymmetric secondary pinnacles
    separated cleanly above base so dramatic sweeping flying-buttress stone walkways & arches
    bridge open air between them, wide rocky talus skirt at Y=0, and 20 truly carved glowing amber
    Geonosian hive portal alcoves!
    """
    clear_scene()
    tp = generate_hive_textures(os.path.join(tex_dir, "hive"))

    mat_stone = make_pbr_mat("Hive_Sandstone", tp["hive_alb"], tp["hive_nrm"], tp["hive_orm"], nrm_strength=1.30)
    mat_portal = make_pbr_mat("Hive_PortalGlow", tp["portal_alb"], None, None, tp["portal_emi"], metallic=0.0, roughness=0.65, emi_str=3.8)
    mats = [mat_stone, mat_portal]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()

    # Define portals BEFORE generating spires so every spire wall truly carves inward behind its portals!
    main_cfg = dict(
        center_xy=(0.0, 0.0), z_min=-0.85, height=28.0,
        r_base=5.15, r_mid=3.15, r_tip=0.42,
        n_flutes=7, twist=0.40, sway_x=0.45, sway_y=-0.30, seed=11,
    )
    main_portals = [
        # (z, ang_deg, rx, rz, depth, seed)
        (3.4, -56.0, 0.88, 1.50, 0.85, 301),   # Grand front-southeast cathedral entrance
        (3.6, 86.0, 0.84, 1.44, 0.82, 302),    # Grand north entrance
        (3.5, -148.0, 0.82, 1.40, 0.80, 303),  # Grand southwest entrance
        (8.4, -74.0, 0.62, 1.08, 0.68, 304),   # Mid-front gallery portal
        (8.9, 52.0, 0.60, 1.04, 0.66, 305),
        (9.2, 174.0, 0.62, 1.06, 0.68, 306),
        (13.6, -42.0, 0.52, 0.94, 0.60, 307),  # Upper-mid flight roosts
        (14.2, 118.0, 0.50, 0.92, 0.58, 308),
        (14.0, -124.0, 0.52, 0.94, 0.60, 309),
        (18.5, -82.0, 0.42, 0.78, 0.50, 310),
        (19.0, 32.0, 0.40, 0.74, 0.48, 311),
        (18.8, 152.0, 0.42, 0.76, 0.50, 312),
        (22.6, -64.0, 0.30, 0.58, 0.38, 313),
        (23.0, 112.0, 0.30, 0.56, 0.38, 314),
    ]
    main_carves = [(z, a, rx, rz, dp) for (z, a, rx, rz, dp, _s) in main_portals]

    # 1. Central Towering Fluted Cathedral Spire (48 radial x 48 vertical rings for crisp carved alcoves!)
    _add_hive_spire_mesh(
        bm, uv, rad_segs=48, z_rings=48, mat_idx=0, u_rep=4.0, v_scale=0.14,
        portal_carves=main_carves, **main_cfg,
    )

    # 2. 3 Fused Asymmetric Secondary Pinnacles (positioned cleanly at dist ~5.3-5.8m so flying bridges span open air!)
    sec_spires = [
        dict(center_xy=(5.25, 1.65), z_min=-0.85, height=19.8, r_base=3.15, r_mid=1.78, r_tip=0.32, n_flutes=6, twist=-0.35, sway_x=0.35, sway_y=0.22, seed=23),
        dict(center_xy=(-4.75, 2.95), z_min=-0.85, height=16.2, r_base=2.95, r_mid=1.65, r_tip=0.28, n_flutes=5, twist=0.30, sway_x=-0.30, sway_y=0.28, seed=37),
        dict(center_xy=(-1.10, -5.35), z_min=-0.85, height=14.0, r_base=2.85, r_mid=1.55, r_tip=0.26, n_flutes=6, twist=-0.25, sway_x=-0.18, sway_y=-0.34, seed=53),
        # Lower rugged termite buttress sub-spires anchoring the wide talus skirt
        dict(center_xy=(4.90, -3.55), z_min=-0.85, height=8.8, r_base=2.35, r_mid=1.22, r_tip=0.22, n_flutes=5, twist=0.20, sway_x=0.22, sway_y=-0.18, seed=71),
        dict(center_xy=(-5.30, -2.10), z_min=-0.85, height=7.6, r_base=2.20, r_mid=1.15, r_tip=0.22, n_flutes=5, twist=-0.22, sway_x=-0.22, sway_y=-0.15, seed=89),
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
            bm, uv, rad_segs=36, z_rings=34, mat_idx=0, u_rep=3.0, v_scale=0.14,
            portal_carves=carves if carves else None, **sc,
        )

    # 3. Dramatic Sweeping Organic Cantilevered Stone Walkways & Flying-Buttress Arches (curved vaults, NO straight ramps!)
    bridges = [
        # High arched hive skybridge: Main spire -> East Pinnacle
        ((1.2, 0.4, 13.8), (5.2, 1.6, 12.6), 1.85, 0.78, 0.96, 101),
        # Lower twin span: Main spire -> East Pinnacle
        ((2.2, 0.7, 7.6), (5.0, 1.6, 7.0), 1.55, 0.84, 1.04, 103),
        # Mid arched skybridge: Main spire -> Northwest Pinnacle
        ((-1.2, 0.8, 11.4), (-4.7, 2.9, 10.4), 1.75, 0.76, 0.92, 107),
        # Arched walkway: Main spire -> South Pinnacle
        ((-0.3, -1.6, 8.8), (-1.1, -5.2, 7.9), 1.65, 0.78, 0.95, 113),
        # Graceful high curved flying-buttress arches linking central spire to flanking lower termite turrets
        ((1.8, -1.4, 8.6), (4.8, -3.5, 6.2), 1.95, 0.72, 0.92, 131),
        ((-2.0, -0.8, 7.8), (-5.2, -2.1, 5.4), 1.85, 0.70, 0.90, 137),
        # Secondary high cross-vault linking East Pinnacle -> Southeast turret
        ((4.8, 1.2, 8.4), (4.8, -3.3, 6.4), 1.65, 0.66, 0.84, 149),
    ]
    for p0, p1, rise, bw, bh, bseed in bridges:
        _add_organic_hive_arch_bridge(bm, uv, p0, p1, rise, bw, bh, mat_idx=0, span_segs=20, cross_segs=24, seed=bseed)

    # 4. Wide Flared Rocky Talus Apron & Clustered Eroded Sandstone Outcrops around Y=0
    talus_outcrops = [
        ((6.8, 2.6, 0.35), (2.4, 1.9, 1.85), 201),
        ((-6.4, 3.8, 0.45), (2.5, 2.0, 1.95), 207),
        ((2.6, -6.4, 0.35), (2.6, 2.1, 1.75), 213),
        ((-4.2, -5.8, 0.42), (2.4, 2.2, 1.85), 219),
        ((6.8, -1.2, 0.25), (2.2, 1.8, 1.55), 227),
        ((-7.0, 0.8, 0.30), (2.2, 1.9, 1.60), 233),
        ((1.6, 6.5, 0.32), (2.5, 1.9, 1.65), 241),
        ((-1.8, 6.2, 0.40), (2.2, 1.8, 1.75), 251),
    ]
    for cpos, rads, tseed in talus_outcrops:
        _add_sculpted_rock_boulder(bm, uv, cpos, rads, mat_idx=0, segs_u=24, segs_v=14, seed=tseed, strata_scale=0.14)

    # 5. Place All 20 Sculpted Beveled Recessed Oval Glowing Hive Portal Alcoves into Their Carved Niches!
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
# 6. ASSET 3: Geonosis Natural Fly-Through Sandstone Rock Arch (geonosis_rock_arch.glb)
# ===========================================================================

def _geology_strata_offset(x, y, z, seed=401):
    """
    Authentic Monument-Valley / BF2 Geonosis stratified cliff relief:
      - Uneven flat-bench sandstone strata shelves (hard caprock ledges alternating with recessed shale beds,
        NOT uniform wavy pancakes!)
      - Sharp angular vertical cliff cleavage planes & canyon fissures
    """
    # Gentle regional geological dip across canyon
    wavy_z = z + fbm3(x * 0.06, y * 0.06, z * 0.04, octaves=2, seed=seed) * 0.65
    # Uneven multi-thickness geological caprock ledges (distinct horizontal sandstone strata benches)
    ledge = 0.0
    for lz, lhalf, lamp in [
        (2.4, 0.72, 0.34),
        (5.6, 0.85, 0.42),
        (9.2, 0.68, -0.36),   # softer recessed shale band
        (11.8, 0.90, 0.46),   # prominent mid-upper caprock ledge
        (14.9, 0.75, -0.28),  # undercut beneath crown caprock
        (16.8, 0.85, 0.44),   # bold flat-topped mesa caprock lip!
    ]:
        d = (wavy_z - lz) / lhalf
        ledge += lamp * math.exp(-d * d)

    # Fine sandstone bedding striations + crisp angular vertical cliff facets
    fine_bed = math.sin(wavy_z * 6.4) * 0.08
    cracks = (ridged3(x * 0.18, y * 0.18, z * 0.06, octaves=3, seed=seed + 29) - 0.50) * 0.78
    detail = fbm3(x * 0.32, y * 0.32, z * 0.28, octaves=2, seed=seed + 67) * 0.26
    return ledge + fine_bed + cracks + detail


def _add_mesa_pillar(
    bm,
    uv_layer,
    center_xy,
    z_min,
    z_top,
    rx_bot,
    ry_bot,
    rx_top,
    ry_top,
    mat_idx=0,
    rad_segs=44,
    z_rings=36,
    seed=411,
    uv_scale=0.11,
    inner_clip_x=None,
    inner_clip_sign=1.0,
    outer_clip_x=None,
    outer_clip_sign=1.0,
):
    """
    Build a chunky layered flat-topped Geonosis sandstone mesa abutment pillar
    with wide sprawling talus skirt dipping cleanly below Z=0 (down to z_min = -0.08 * H).
    """
    ox, oy = center_xy
    grid = []
    zs = [z_min + (z_top - z_min) * (zi / float(z_rings)) for zi in range(z_rings + 1)]

    for zi, z in enumerate(zs):
        t = zi / float(z_rings)
        # Sprawling flared talus skirt below Z = 2.6m (flaring mainly in Y & softly in X)
        skirt_y = 1.0 + 0.44 * math.exp(-max(0.0, z - z_min) * 0.46)
        skirt_x = 1.0 + 0.22 * math.exp(-max(0.0, z - z_min) * 0.52)
        rx = (rx_bot * (1.0 - t) + rx_top * t) * skirt_x
        ry = (ry_bot * (1.0 - t) + ry_top * t) * skirt_y

        row = []
        for si in range(rad_segs):
            ang = (2.0 * math.pi * si) / float(rad_segs)
            ca = math.cos(ang)
            sa = math.sin(ang)
            # Chunky angular mesa cross-section (rounded-rect superellipse n=3.6) + fractured cliff facets
            se = (abs(ca) ** 3.6 + abs(sa) ** 3.6) ** (-1.0 / 3.6)
            asym = 1.0 + 0.12 * math.sin(ang * 2.0 + seed) + 0.08 * math.cos(ang * 3.0 - seed * 0.6)
            lx = ca * se * rx * asym
            ly = sa * se * ry * asym
            wx = ox + lx
            wy = oy + ly

            geo = _geology_strata_offset(wx, wy, z, seed=seed)
            edge_fac = 0.62 if t > 0.92 else 1.0
            dir_len = max(1e-4, math.hypot(lx, ly))
            wx += (lx / dir_len) * geo * edge_fac
            wy += (ly / dir_len) * geo * edge_fac

            # Keep clear fly-through canyon corridor wide open (>= 57% of total span!)
            if inner_clip_x is not None:
                if inner_clip_sign < 0.0 and wx > inner_clip_x:
                    wx = inner_clip_x - 0.12 * abs(fbm3(wy * 0.35, z * 0.25, 1.0, 2, seed + 3))
                elif inner_clip_sign > 0.0 and wx < inner_clip_x:
                    wx = inner_clip_x + 0.12 * abs(fbm3(wy * 0.35, z * 0.25, 1.0, 2, seed + 3))
            # Keep total arch width tightly proportional to 2.4x height (~43.2m)
            if outer_clip_x is not None:
                if outer_clip_sign < 0.0 and wx < outer_clip_x:
                    wx = outer_clip_x + 0.14 * abs(fbm3(wy * 0.35, z * 0.25, 2.0, 2, seed + 7))
                elif outer_clip_sign > 0.0 and wx > outer_clip_x:
                    wx = outer_clip_x - 0.14 * abs(fbm3(wy * 0.35, z * 0.25, 2.0, 2, seed + 7))

            wz = z
            if zi == z_rings:
                wz += fbm3(wx * 0.18, wy * 0.18, 1.0, octaves=2, seed=seed + 5) * 0.24
            row.append(bm.verts.new(Vector((wx, wy, wz))))
        grid.append(row)

    for zi in range(z_rings):
        r0 = grid[zi]
        r1 = grid[zi + 1]
        for si in range(rad_segs):
            sn = (si + 1) % rad_segs
            u0 = (si / float(rad_segs)) * 4.0
            u1 = ((si + 1) / float(rad_segs)) * 4.0
            f = bm.faces.new((r0[si], r0[sn], r1[sn], r1[si]))
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv_layer].uv = (u0, r0[si].co.z * uv_scale)
            f.loops[1][uv_layer].uv = (u1, r0[sn].co.z * uv_scale)
            f.loops[2][uv_layer].uv = (u1, r1[sn].co.z * uv_scale)
            f.loops[3][uv_layer].uv = (u0, r1[si].co.z * uv_scale)

    # Layered flat-topped mesa plateau cap
    top_outer = grid[-1]
    top_inner = []
    for si in range(rad_segs):
        p = top_outer[si].co
        pi = Vector((
            ox + (p.x - ox) * 0.54,
            oy + (p.y - oy) * 0.54,
            z_top + 0.20 + fbm3(p.x * 0.2, p.y * 0.2, 2.0, 2, seed + 9) * 0.18,
        ))
        top_inner.append(bm.verts.new(pi))
    v_top_c = bm.verts.new(Vector((ox, oy, z_top + 0.28)))
    v_bot_c = bm.verts.new(Vector((ox, oy, z_min)))

    for si in range(rad_segs):
        sn = (si + 1) % rad_segs
        f1 = bm.faces.new((top_outer[si], top_outer[sn], top_inner[sn], top_inner[si]))
        f1.material_index = mat_idx
        f1.smooth = True
        for lp in f1.loops:
            lp[uv_layer].uv = (lp.vert.co.x * uv_scale, lp.vert.co.y * uv_scale)

        f2 = bm.faces.new((v_top_c, top_inner[si], top_inner[sn]))
        f2.material_index = mat_idx
        f2.smooth = True
        for lp in f2.loops:
            lp[uv_layer].uv = (lp.vert.co.x * uv_scale, lp.vert.co.y * uv_scale)

        fb = bm.faces.new((v_bot_c, grid[0][sn], grid[0][si]))
        fb.material_index = mat_idx
        fb.smooth = False
        for lp in fb.loops:
            lp[uv_layer].uv = (lp.vert.co.x * uv_scale, lp.vert.co.y * uv_scale)


def _add_sculpted_arch_span(bm, uv_layer, mat_idx=0, span_segs=64, cross_segs=32, uv_scale=0.11):
    """
    Build a dramatic sweeping natural Geonosis sandstone rock arch bridge spanning
    between the Left & Right flat-topped Mesa Pillars:
      - Authentic natural arched rock crown rising gracefully from stepped canyon saddle shoulders
        (NOT a flat ruler-straight lintel!) to a weathered sandstone arch crest at Z ~ 17.6m
      - Smooth, clean, artifact-free fractured sandstone arch underside with HUGE fly-through clearance:
        clear_W >= 24.8m (~58% of 43m span!) and clear_H >= 11.2m (~61% of 18.2m height!)
    """
    def _beam_bounds(sv):
        asv = abs(sv)
        # Natural geological arch top curve: rises cleanly across the vault crown (slightly off-center at s=+0.08),
        # dips gently into organic eroded saddle notches (~15.6m) before sweeping into the towering flat-topped mesas!
        crown_bump = 2.15 * math.exp(-((sv - 0.06) / 0.52) ** 2)
        shoulder_rise = 1.45 * (asv ** 3.2)
        z_top = 15.15 + crown_bump + shoulder_rise + 0.25 * sv
        # Broad high fly-through vault underside (Z_bot ~ 11.7m at crown, dropping steeply inside abutments |s|>0.72)
        vault_drop = 10.2 * (asv ** 3.8)
        z_bot = 11.65 - vault_drop + 0.15 * sv
        return z_top, z_bot

    rings = []
    for si in range(span_segs + 1):
        u = si / float(span_segs)
        s = u * 2.0 - 1.0  # -1 .. +1
        abs_s = abs(s)

        cx = s * 17.6
        cy = 0.82 * math.sin(s * math.pi * 0.85) + 0.28 * s

        z_top_beam, z_bot_beam = _beam_bounds(s)
        cz_center = 0.5 * (z_top_beam + z_bot_beam)
        half_h = max(1.65, 0.5 * (z_top_beam - z_bot_beam))
        half_y = 2.95 + 2.25 * (abs_s ** 2.1)

        ds = 0.02
        sm = max(-1.0, s - ds)
        sp = min(1.0, s + ds)
        def _ctr(sv):
            zt, zb = _beam_bounds(sv)
            return Vector((sv * 17.6, 0.82 * math.sin(sv * math.pi * 0.85) + 0.28 * sv, 0.5 * (zt + zb)))
        tang = (_ctr(sp) - _ctr(sm)).normalized()
        side = Vector((0.0, 1.0, 0.0))
        up_loc = tang.cross(side).normalized()
        if up_loc.z < 0.0:
            up_loc = -up_loc
        up_blend = (up_loc * 0.35 + Vector((0.0, 0.0, 1.0)) * 0.65).normalized()
        side = up_blend.cross(tang).normalized()

        ring = []
        for ci in range(cross_segs):
            a = (2.0 * math.pi * ci) / float(cross_segs)
            ca = math.cos(a)
            sa = math.sin(a)

            # Chunky fractured sandstone bridge cross-section
            se = (abs(ca) ** 2.9 + abs(sa) ** 2.9) ** (-1.0 / 2.9)
            ry = ca * se * half_y
            rz = sa * se * half_h

            # Slightly weathered stepped sandstone crest top (natural rounded-flat weathered ridge)
            if sa > 0.52:
                rz = half_h * (0.86 + 0.14 * ((sa - 0.52) / 0.48))

            co = Vector((cx, cy, cz_center)) + side * ry + up_blend * rz

            # Coherent smooth-yet-craggy geological relief
            geo = _geology_strata_offset(co.x, co.y, co.z, seed=401)
            if sa < -0.25:
                frac = (ridged3(co.x * 0.24, co.y * 0.24, co.z * 0.20, octaves=3, seed=463) - 0.45) * 0.78
                co.z += frac * (0.45 + 0.55 * abs(sa))
                co.y += geo * 0.42 * ca
            elif sa > 0.52:
                # Natural stepped weathered rock undulations along the top of the natural bridge
                co.z += fbm3(co.x * 0.18, co.y * 0.18, 3.0, octaves=3, seed=479) * 0.42
                co.y += geo * 0.42 * ca
            else:
                co += side * (ca * geo * 0.88)

            ring.append(bm.verts.new(co))
        rings.append(ring)

    for si in range(span_segs):
        r0 = rings[si]
        r1 = rings[si + 1]
        for ci in range(cross_segs):
            cn = (ci + 1) % cross_segs
            f = bm.faces.new((r0[ci], r1[ci], r1[cn], r0[cn]))
            f.material_index = mat_idx
            f.smooth = True
            for lp in f.loops:
                p = lp.vert.co
                u_val = (p.x * 0.85 + p.y * 0.35) * uv_scale
                lp[uv_layer].uv = (u_val, p.z * uv_scale)


def _add_cantilevered_strata_ledge(bm, uv_layer, center_xyz, radii_xyz, yaw_deg=0.0, mat_idx=0, segs=32, seed=500, uv_scale=0.11):
    """Build a dramatic cantilevered flat-topped stratified sandstone rock overhang shelf."""
    cx, cy, cz = center_xyz
    rx, ry, rz = radii_xyz
    rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")

    v_prof = [
        (-1.00, 0.64),
        (-0.45, 0.80),
        (0.10, 1.04),
        (0.68, 0.98),
        (1.00, 0.84),
    ]
    rings = []
    for zf, rf in v_prof:
        row = []
        for si in range(segs):
            a = (2.0 * math.pi * si) / float(segs)
            ca, sa = math.cos(a), math.sin(a)
            se = (abs(ca) ** 2.8 + abs(sa) ** 2.8) ** (-1.0 / 2.8)
            jag = 1.0 + 0.14 * math.sin(a * 3.0 + seed) + 0.08 * math.cos(a * 5.0 - seed)
            lp = Vector((ca * se * rx * rf * jag, sa * se * ry * rf * jag, zf * rz))
            wp = Vector((cx, cy, cz)) + (rot @ lp)
            n = _geology_strata_offset(wp.x, wp.y, wp.z, seed=seed)
            wp.x += ca * n * 0.28
            wp.y += sa * n * 0.28
            if zf < 0.0:
                wp.z += (ridged3(wp.x * 0.36, wp.y * 0.36, wp.z * 0.36, 2, seed + 11) - 0.5) * 0.32
            row.append(bm.verts.new(wp))
        rings.append(row)

    for ri in range(len(rings) - 1):
        r0 = rings[ri]
        r1 = rings[ri + 1]
        for si in range(segs):
            sn = (si + 1) % segs
            f = bm.faces.new((r0[si], r0[sn], r1[sn], r1[si]))
            f.material_index = mat_idx
            f.smooth = True
            for lp in f.loops:
                p = lp.vert.co
                lp[uv_layer].uv = ((p.x * 0.7 + p.y * 0.7) * uv_scale, p.z * uv_scale)

    vt = bm.verts.new(Vector((cx, cy, cz + rz * 1.02)))
    vb = bm.verts.new(Vector((cx, cy, cz - rz * 0.96)))
    for si in range(segs):
        sn = (si + 1) % segs
        ft = bm.faces.new((vt, rings[-1][si], rings[-1][sn]))
        ft.material_index = mat_idx
        ft.smooth = True
        for lp in ft.loops:
            lp[uv_layer].uv = (lp.vert.co.x * uv_scale, lp.vert.co.y * uv_scale)
        fb = bm.faces.new((vb, rings[0][sn], rings[0][si]))
        fb.material_index = mat_idx
        fb.smooth = True
        for lp in fb.loops:
            lp[uv_layer].uv = (lp.vert.co.x * uv_scale, lp.vert.co.y * uv_scale)


def build_rock_arch(repo_root, tex_dir):
    """
    Build Geonosis Natural Fly-Through Sandstone Rock Arch & Mesa Buttress.
    Verified targets:
      - H ~ 18.0m (Z_top ~ 18.0m), sprawling talus skirts dipping cleanly to Z_min = -1.44m (-0.08 * H)
      - Total Span W ~ 43.2m (~2.40x height)
      - Clear Fly-Through Opening Underneath: >= 55% span width (~25.5m) AND >= 50% arch height (~11.4m)!
      - >= 4000 tris (actual ~18,000+ high-res sculpted sandstone tris!)
    """
    clear_scene()
    tp = generate_arch_textures(os.path.join(tex_dir, "arch"))

    mat_rock = make_pbr_mat("Arch_Sandstone", tp["rock_alb"], tp["rock_nrm"], tp["rock_orm"], nrm_strength=1.32)
    mats = [mat_rock]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()

    H = 18.0
    Z_MIN = -0.08 * H  # -1.44m subterranean embed skirt!

    # 1. Sweeping High-Density Sculpted Natural Rock Arch Span (64 x 32 segs)
    _add_sculpted_arch_span(bm, uv, mat_idx=0, span_segs=64, cross_segs=32, uv_scale=0.11)

    # 2. Two Chunky Asymmetric Layered Flat-Topped Mesa Abutment Pillars (ZERO hard outer knife-cut!)
    # Left Mesa Buttress (natural sculpted outer cliff at X ~ -21.2, inner cliff at X = -12.9, flat mesa top Z=17.4)
    _add_mesa_pillar(
        bm, uv,
        center_xy=(-16.9, -0.35), z_min=Z_MIN, z_top=17.35,
        rx_bot=3.35, ry_bot=5.25, rx_top=2.85, ry_top=4.05,
        mat_idx=0, rad_segs=44, z_rings=36, seed=411, uv_scale=0.11,
        inner_clip_x=-12.95, inner_clip_sign=-1.0,
    )
    # Right Mesa Buttress (slightly taller towering flat-topped mesa at Z=18.45, natural outer cliff at X ~ +21.3!)
    _add_mesa_pillar(
        bm, uv,
        center_xy=(16.9, 0.40), z_min=Z_MIN, z_top=18.45,
        rx_bot=3.35, ry_bot=5.10, rx_top=2.80, ry_top=3.95,
        mat_idx=0, rad_segs=44, z_rings=36, seed=433, uv_scale=0.11,
        inner_clip_x=12.95, inner_clip_sign=1.0,
    )

    # 3. Flanking Stepped Canyon Mesa Shoulders (nested cleanly within natural outer silhouette!)
    _add_mesa_pillar(
        bm, uv,
        center_xy=(-17.2, 4.30), z_min=Z_MIN, z_top=12.2,
        rx_bot=2.55, ry_bot=3.15, rx_top=2.05, ry_top=2.45,
        mat_idx=0, rad_segs=32, z_rings=24, seed=457, uv_scale=0.11,
        inner_clip_x=-13.6, inner_clip_sign=-1.0,
    )
    _add_mesa_pillar(
        bm, uv,
        center_xy=(17.2, -4.15), z_min=Z_MIN, z_top=13.4,
        rx_bot=2.55, ry_bot=3.20, rx_top=2.05, ry_top=2.50,
        mat_idx=0, rad_segs=32, z_rings=24, seed=479, uv_scale=0.11,
        inner_clip_x=13.6, inner_clip_sign=1.0,
    )

    # 4. Cantilevered Stratified Sandstone Overhang Ledges anchored DEEPLY inside the solid mesa pillars!
    ledges = [
        ((-16.6, -3.4, 11.4), (3.1, 2.9, 1.35), 10.0, 511),
        ((-17.0, 2.0, 15.2), (3.2, 3.0, 1.25), -12.0, 521),
        ((16.6, 3.6, 12.2), (3.1, 2.9, 1.35), -8.0, 533),
        ((17.0, -1.8, 16.0), (3.2, 3.0, 1.25), 14.0, 541),
    ]
    for cpos, rads, yaw, lseed in ledges:
        _add_cantilevered_strata_ledge(bm, uv, cpos, rads, yaw_deg=yaw, mat_idx=0, segs=32, seed=lseed, uv_scale=0.11)

    # 5. Sprawling Talus Rock Skirts & Angular Fallen Sandstone Boulders
    talus_boulders = [
        # Left mesa sprawling talus skirt
        ((-17.6, -5.8, 0.35), (2.7, 2.5, 2.15), 601),
        ((-15.4, -6.3, 0.28), (2.3, 2.2, 1.95), 607),
        ((-18.2, 6.0, 0.38), (2.5, 2.3, 2.10), 613),
        ((-15.4, 5.7, 0.25), (2.2, 2.1, 1.88), 619),
        ((-19.0, -1.6, 0.42), (2.0, 2.4, 2.15), 627),
        ((-18.8, 2.3, 0.36), (2.0, 2.3, 2.05), 631),
        # Right mesa sprawling talus skirt
        ((17.6, 5.9, 0.36), (2.7, 2.5, 2.12), 641),
        ((15.4, 6.2, 0.26), (2.3, 2.2, 1.92), 647),
        ((18.2, -5.9, 0.38), (2.5, 2.3, 2.10), 653),
        ((15.4, -5.5, 0.28), (2.2, 2.1, 1.90), 659),
        ((19.0, 1.8, 0.40), (2.0, 2.4, 2.15), 667),
        ((18.8, -2.2, 0.34), (2.0, 2.3, 2.02), 673),
    ]
    for cpos, rads, bseed in talus_boulders:
        _add_sculpted_rock_boulder(bm, uv, cpos, rads, mat_idx=0, segs_u=24, segs_v=14, seed=bseed, strata_scale=0.11)

    # Clamp bottom cleanly to exact Z_MIN = -1.44m (-0.08 * H) - NO vertical X slicing!
    for v in bm.verts:
        if v.co.z < Z_MIN:
            v.co.z = Z_MIN

    # Measure exact fly-through opening clearance directly from the sculpted mesh!
    xs = [v.co.x for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    total_w = max(xs) - min(xs)
    total_h = max(zs)
    left_inner = max(v.co.x for v in bm.verts if v.co.x < 0.0 and 0.2 <= v.co.z <= 8.0)
    right_inner = min(v.co.x for v in bm.verts if v.co.x > 0.0 and 0.2 <= v.co.z <= 8.0)
    clear_w = right_inner - left_inner
    clear_h = min(v.co.z for v in bm.verts if abs(v.co.x) <= 5.0)
    print(
        f"ARCH CLEARANCE CHECK: span_W={total_w:.2f}m, H={total_h:.2f}m (W/H={total_w/total_h:.2f}), "
        f"clear_W={clear_w:.2f}m ({100.0*clear_w/total_w:.1f}% of span), "
        f"clear_H={clear_h:.2f}m ({100.0*clear_h/total_h:.1f}% of height), "
        f"Z_min={min(zs):.3f}m ({min(zs)/total_h:.3f}*H)"
    )

    obj = finalize_mesh_obj("GeonosisRockArch", bm, mats, split_angle_deg=55.0)
    out_glb = os.path.join(repo_root, "assets", "env", "geonosis_rock_arch.glb")
    stats = export_glb_and_inspect(obj, out_glb)
    stats["clearance"] = {
        "span_w": round(total_w, 2),
        "height_above_0": round(total_h, 2),
        "w_to_h": round(total_w / total_h, 2),
        "clear_w": round(clear_w, 2),
        "clear_w_pct": round(100.0 * clear_w / total_w, 1),
        "clear_h": round(clear_h, 2),
        "clear_h_pct": round(100.0 * clear_h / total_h, 1),
    }
    return stats


# ===========================================================================
# 7. Bright Studio 3x3 Verification Turntable Sheet Renderer
# ===========================================================================

def _setup_studio_scene(ground_size=120.0):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 800
    scene.render.resolution_y = 600
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.25

    world = bpy.data.worlds.new("GeonosisStudioWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if bg:
        # Clean bright warm-neutral desert studio sky backdrop so silhouettes & textures pop
        bg.inputs["Color"].default_value = (0.38, 0.30, 0.24, 1.0)
        bg.inputs["Strength"].default_value = 0.95

    def add_sun(name, rot_deg, energy, col):
        ldata = bpy.data.lights.new(name, type="SUN")
        ldata.energy = energy
        ldata.color = col
        ldata.angle = math.radians(2.8)
        lobj = bpy.data.objects.new(name, ldata)
        lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lobj)

    add_sun("KeySun", (48, 0, 140), 3.8, (1.00, 0.94, 0.86))
    add_sun("FillSun", (64, 0, -45), 1.35, (0.76, 0.84, 0.98))
    add_sun("RimSun", (122, 0, 25), 1.25, (1.00, 0.88, 0.74))

    # Ground verification plane right at Z = 0.000 (neutral warm desert floor)
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=ground_size)
    me = bpy.data.meshes.new("StudioGroundMesh")
    bm.to_mesh(me)
    bm.free()
    mat_g = bpy.data.materials.new("StudioGroundMat")
    mat_g.use_nodes = True
    bsdf = mat_g.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.42, 0.25, 0.16, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.92
    me.materials.append(mat_g)
    gobj = bpy.data.objects.new("StudioGround", me)
    bpy.context.collection.objects.link(gobj)


def _render_views_for_glb(glb_path, views, tmp_dir, prefix):
    """Import exported GLB (verifying real packed GLB materials & Y-up!) and render multiple studio views."""
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=glb_path)
    _setup_studio_scene()

    scene = bpy.context.scene
    cam_d = bpy.data.cameras.new("StudioCam")
    cam_o = bpy.data.objects.new("StudioCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o

    out_imgs = []
    for vi, (label, cam_pos, target, lens) in enumerate(views):
        cam_d.lens = lens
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
    rows = [
        (
            "hardcell",
            os.path.join(env_dir, "geonosis_hardcell.glb"),
            [
                ("HARDCELL | Hero 3/4 Full Silhouette (22m)", (20.5, -24.0, 12.2), (0.2, 0.0, 10.8), 32.0),
                ("HARDCELL | Low Close-Up Pods, Thrusters & Fuel Cells", (6.5, -11.4, 2.6), (0.6, -0.2, 4.4), 34.0),
                ("HARDCELL | Close-Up Bridge Gallery & Dorsal Spire", (9.2, 10.6, 17.8), (0.0, 0.0, 17.6), 34.0),
            ],
        ),
        (
            "hive",
            os.path.join(env_dir, "geonosis_hive_spire.glb"),
            [
                ("HIVE SPIRE | Hero 3/4 Trippa Cathedral", (24.5, -31.0, 15.5), (0.0, 0.0, 13.5), 32.0),
                ("HIVE SPIRE | Opposite 135 deg + Skybridges", (-26.5, 28.0, 15.0), (0.0, 0.0, 13.2), 32.0),
                ("HIVE SPIRE | Close-Up Carved Glowing Portals", (7.8, -13.4, 8.2), (0.4, -0.6, 8.4), 36.0),
            ],
        ),
        (
            "arch",
            os.path.join(env_dir, "geonosis_rock_arch.glb"),
            [
                ("ROCK ARCH | Hero Front 3/4 Canyon Span (2.4xH)", (9.5, -42.5, 12.2), (0.0, 0.0, 8.4), 32.0),
                ("ROCK ARCH | Rear 3/4 Canyon & Mesa Buttresses", (-12.5, 41.5, 13.6), (0.0, 0.0, 8.4), 32.0),
                ("ROCK ARCH | Close-Up Strata & Fly-Through Vault", (4.5, -23.0, 5.4), (-5.5, 0.0, 9.8), 34.0),
            ],
        ),
    ]

    tile_w, tile_h = 800, 600
    sheet = Image.new("RGB", (tile_w * 3, tile_h * 3), (24, 20, 18))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("arial.ttf", 19)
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
            # Clean translucent-style dark label header bar
            draw.rectangle([x0, y0, x0 + tile_w, y0 + 32], fill=(22, 18, 16))
            text = lbl + (meta_txt if c_idx == 0 else "")
            draw.text((x0 + 12, y0 + 6), text, fill=(248, 224, 190), font=font)
            draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + tile_h - 1], outline=(72, 56, 46), width=2)

    sheet.save(studio_out, format="PNG", optimize=True)
    print(f"RENDERED STUDIO SHEET: {studio_out} ({sheet.width}x{sheet.height})")


def main():
    repo_root, studio_out, only_asset = parse_args()
    tmp_dir = os.path.join(repo_root, "tools", "_tmp_geonosis_v0230")
    os.makedirs(tmp_dir, exist_ok=True)

    all_stats = {}
    if not only_asset or only_asset == "hardcell":
        all_stats["hardcell"] = build_hardcell_transport(repo_root, tmp_dir)
    if not only_asset or only_asset == "hive":
        all_stats["hive"] = build_hive_spire(repo_root, tmp_dir)
    if not only_asset or only_asset == "arch":
        all_stats["arch"] = build_rock_arch(repo_root, tmp_dir)

    render_studio_verification_sheet(repo_root, studio_out, all_stats, os.path.join(tmp_dir, "renders"))

    # Write JSON summary next to studio sheet for verification
    summary_json = os.path.splitext(studio_out)[0] + "_stats.json"
    with open(summary_json, "w", encoding="utf-8") as f:
        json.dump(all_stats, f, indent=2)

    if os.path.isdir(tmp_dir):
        shutil.rmtree(tmp_dir, ignore_errors=True)
    print("GEONOSIS_BF2_ASSETS_V0230_OK")


if __name__ == "__main__":
    main()
