#!/usr/bin/env python3
"""
Build Film-Reference AAA Scarif Landmark & Tropical Foliage GLB Assets for Omega Squadrons v0.23.3.

Builds/upgrades 3 Rogue One / Battlefront 2015 film-reference PBR GLB assets (Y-up glTF 2.0)
with packed 2K/1K procedural PBR textures (Albedo, Normal, ORM, Emissive):
  1. assets/env/scarif_citadel.glb        (480.0m tall Rogue One Imperial Citadel Data Vault Tower, Y=0..480m)
  2. assets/env/scarif_coastal_spire.glb  (160.0m tall Imperial Coastal Comms / Sensor Relay Spire, Y=0..160m)
  3. assets/env/scarif_palm_cluster.glb   (24m wide x 18m tall 5-palm tropical coconut & jungle fern grove)

Also re-imports all 3 exported GLBs into Blender EEVEE and renders a crisp 6-panel (3x2)
studio contact sheet showing wide + close-up views of every asset.

Usage:
  blender --background --python tools/build_scarif_v0233_aaa.py -- [--out-root <repo>] [--studio-out <png>] [--skip-render]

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
    r"\scratch\v0233_scarif_studio.png"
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


def _save_jpg(arr_u8, path, quality=90):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(arr_u8, mode="RGB").save(path, format="JPEG", quality=quality, optimize=True)


def _make_vertical_streaks(size, freq_x=28, seed=901):
    s_small = size // 4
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


def _build_panel_grid(size, seed=2002, row_range=(90, 180), col_range=(100, 220), hatch_prob=0.18):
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
        if cy < S - 40:
            y_cuts.append(cy)
    y_cuts.append(S)

    for iy in range(len(y_cuts) - 1):
        y0, y1 = y_cuts[iy], y_cuts[iy + 1]
        row_h = y1 - y0
        sw = 3 if S >= 2048 else 2
        seam[y0 : min(S, y0 + sw), :] = 1.0
        if y0 + sw * 2 < S:
            bevel[y0 + sw : min(S, y0 + sw * 2), :] += 0.48
        if y0 - sw >= 0:
            bevel[y0 - sw : y0, :] -= 0.28

        # Tropical rain/salt grime dripping downward below horizontal architectural seams
        drip_len = min(row_h, max(18, int(row_h * 0.42)))
        dy = np.linspace(0.0, 1.0, drip_len, dtype=np.float32)[:, None]
        drip_mask[y0 : y0 + drip_len, :] = np.maximum(
            drip_mask[y0 : y0 + drip_len, :], np.exp(-dy * 4.0)
        )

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
            v = float(brng.uniform(-0.075, 0.075))
            pvar[y0:y1, x0:x1] = v
            pheight[y0:y1, x0:x1] += v * 1.9
            seam[y0:y1, x0 : min(S, x0 + sw)] = np.maximum(seam[y0:y1, x0 : min(S, x0 + sw)], 0.92)
            if x0 + sw * 2 < S:
                bevel[y0:y1, x0 + sw : min(S, x0 + sw * 2)] += 0.36
            if row_h >= 54 and pw >= 60:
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
            if brng.random() < hatch_prob and row_h >= 84 and pw >= 92:
                hy0 = y0 + int(row_h * 0.24)
                hy1 = y1 - int(row_h * 0.24)
                hx0 = x0 + int(pw * 0.22)
                hx1 = x1 - int(pw * 0.22)
                pheight[hy0:hy1, hx0:hx1] -= 0.28
                seam[hy0 : hy0 + sw, hx0:hx1] = 1.0
                seam[hy1 - sw : hy1, hx0:hx1] = 1.0
                seam[hy0:hy1, hx0 : hx0 + sw] = 1.0
                seam[hy0:hy1, hx1 - sw : hx1] = 1.0
    return seam, bevel, pvar, pheight, rivet, drip_mask


def generate_imperial_textures(tex_dir):
    """
    Generate bespoke 2K/1K PBR texture sets for Scarif Imperial Citadel & Coastal Spires:
      1. imp_armor (2K): Weathered Imperial off-white/light-grey durasteel & ferrocrete panels,
                         subtle aztec variation, rivets, tropical coastal salt-air grime streaks.
      2. imp_dark  (1K): Dark gunmetal armored structural ribs, frames, lattice, louvers, catwalks.
      3. imp_dish  (1K): Radial concentric dish reflector alloy with structural ring seams.
      4. imp_glass (512): Dark reflective armored command viewport glass + fine warm/cyan slit glow.
    """
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}

    grime_col = np.array([0.24, 0.25, 0.22], dtype=np.float32)
    salt_col = np.array([0.84, 0.85, 0.82], dtype=np.float32)

    # -----------------------------------------------------------------------
    # 1. 2K IMPERIAL SCARIF OFF-WHITE / LIGHT-GREY DURASTEEL ARMOR
    # -----------------------------------------------------------------------
    S = 2048
    seam, bevel, pvar, pheight, rivet, drip_m = _build_panel_grid(
        S, seed=4101, row_range=(96, 200), col_range=(110, 240), hatch_prob=0.18
    )
    fbm_mac = _fbm_tileable(S, 8, 5, seed=4117)
    fbm_mic = _fbm_tileable(S, 64, 3, seed=4129)
    streaks = _make_vertical_streaks(S, freq_x=40, seed=4141)

    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    u = xx / float(S)
    v = yy / float(S)
    # Subtle Imperial architectural aztec micro-plate shading
    az_x = np.floor(u * 24.0).astype(np.int64)
    az_y = np.floor(v * 32.0).astype(np.int64)
    az_t = (_hash2(az_x, az_y, seed=4153) - 0.5) * 0.085

    # Iconic Rogue One weathered matte off-white / cool limestone-grey Imperial hull
    c_base = np.array([0.74, 0.755, 0.745], dtype=np.float32)
    c_cool = np.array([0.62, 0.65, 0.67], dtype=np.float32)
    c_warm = np.array([0.81, 0.805, 0.775], dtype=np.float32)
    tmix = np.clip(0.5 + az_t * 2.2 + pvar * 2.0 + (fbm_mac - 0.5) * 0.34, 0.0, 1.0)
    alb = c_cool[None, None, :] * (1.0 - tmix[..., None]) + c_warm[None, None, :] * tmix[..., None]
    alb = alb * 0.58 + c_base[None, None, :] * 0.42
    alb *= (1.0 + (fbm_mic[..., None] - 0.5) * 0.08)

    # Tropical salt-air rain grime streaking down below seams
    grime = np.clip(drip_m * (0.35 + 0.65 * streaks) * 0.52 + np.clip(streaks - 0.56, 0.0, 1.0) * 0.45, 0.0, 0.56)
    alb = alb * (1.0 - grime[..., None] * 0.54) + grime_col[None, None, :] * (grime[..., None] * 0.54)

    # Crisp salt-bleached patina highlights on weathered panel tops
    salt = np.clip((fbm_mac - 0.62) * 1.45 * (1.0 - grime), 0.0, 0.35)
    alb = alb * (1.0 - salt[..., None]) + salt_col[None, None, :] * salt[..., None]

    # Panel seams, rivets & beveled highlights
    alb *= (1.0 - seam[..., None] * 0.44) * (1.0 - rivet[..., None] * 0.26)
    alb += bevel[..., None] * 0.055

    h_arm = (
        pheight * 0.32
        + az_t * 0.16
        - seam * 0.78
        - rivet * 0.36
        + bevel * 0.22
        + (fbm_mic - 0.5) * 0.14
    )
    nrm_arm = _height_to_normal(h_arm, strength=3.3)
    ao_arm = np.clip(1.0 - seam * 0.42 - rivet * 0.16 - grime * 0.28, 0.30, 1.0)
    rgh_arm = np.clip(
        0.58 + (fbm_mac - 0.5) * 0.16 + grime * 0.26 + salt * 0.18 + seam * 0.16 - bevel * 0.10,
        0.34,
        0.92,
    )
    met_arm = np.clip(
        0.24 - grime * 0.14 - salt * 0.16 - seam * 0.10 + bevel * 0.18 + (fbm_mic - 0.5) * 0.06,
        0.04,
        0.52,
    )
    orm_arm = np.clip(np.stack([ao_arm, rgh_arm, met_arm], axis=-1) * 255.0, 0, 255).astype(np.uint8)

    paths["armor_alb"] = os.path.join(tex_dir, "scarif_imp_armor_alb.jpg")
    paths["armor_nrm"] = os.path.join(tex_dir, "scarif_imp_armor_nrm.jpg")
    paths["armor_orm"] = os.path.join(tex_dir, "scarif_imp_armor_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 16, 245).astype(np.uint8), paths["armor_alb"], 90)
    _save_jpg(nrm_arm, paths["armor_nrm"], 90)
    _save_jpg(orm_arm, paths["armor_orm"], 88)

    # -----------------------------------------------------------------------
    # 2. 1K DARK IMPERIAL GUNMETAL DURASTEEL (Spines, Lattice, Catwalks, Louvers)
    # -----------------------------------------------------------------------
    SD = 1024
    yyd, _ = np.mgrid[0:SD, 0:SD].astype(np.float32)
    seam_d, bevel_d, pvar_d, pheight_d, rivet_d, drip_d = _build_panel_grid(
        SD, seed=4201, row_range=(64, 132), col_range=(74, 148), hatch_prob=0.20
    )
    fbm_d1 = _fbm_tileable(SD, 8, 5, seed=4213)
    fbm_d2 = _fbm_tileable(SD, 48, 3, seed=4229)
    str_d = _make_vertical_streaks(SD, freq_x=24, seed=4241)
    rib_y = ((yyd.astype(np.int64) % 32) < 3).astype(np.float32) * 0.40
    d_grv = np.clip(seam_d * 0.78 + rib_y * 0.42, 0.0, 1.0)

    c_dk = np.array([0.23, 0.255, 0.28], dtype=np.float32)
    dk_alb = c_dk[None, None, :] * (
        1.0 + pvar_d[..., None] * 0.78 + (fbm_d1[..., None] - 0.5) * 0.22 + (fbm_d2[..., None] - 0.5) * 0.10
    )
    dk_alb *= (1.0 - d_grv[..., None] * 0.44) * (1.0 - rivet_d[..., None] * 0.22)
    dk_alb += bevel_d[..., None] * 0.075
    d_salt = np.clip((drip_d * str_d) * 0.42 + np.clip(fbm_d1 - 0.68, 0.0, 1.0) * 0.35, 0.0, 0.32)
    dk_alb = dk_alb * (1.0 - d_salt[..., None] * 0.35) + salt_col * (d_salt[..., None] * 0.35)

    dk_nrm = _height_to_normal(
        pheight_d * 0.34 - d_grv * 0.72 - rivet_d * 0.34 + bevel_d * 0.24 + (fbm_d2 - 0.5) * 0.16,
        strength=3.5,
    )
    dk_orm = np.stack(
        [
            np.clip(1.0 - d_grv * 0.44 - rivet_d * 0.18, 0.28, 1.0),
            np.clip(0.38 + (fbm_d1 - 0.5) * 0.16 + d_grv * 0.18 + d_salt * 0.30 - bevel_d * 0.12, 0.20, 0.88),
            np.clip(0.74 - d_salt * 0.36 - d_grv * 0.18 + bevel_d * 0.10, 0.22, 0.92),
        ],
        axis=-1,
    )
    paths["dark_alb"] = os.path.join(tex_dir, "scarif_imp_dark_alb.jpg")
    paths["dark_nrm"] = os.path.join(tex_dir, "scarif_imp_dark_nrm.jpg")
    paths["dark_orm"] = os.path.join(tex_dir, "scarif_imp_dark_orm.jpg")
    _save_jpg(np.clip(dk_alb * 255.0, 12, 220).astype(np.uint8), paths["dark_alb"], 90)
    _save_jpg(dk_nrm, paths["dark_nrm"], 90)
    _save_jpg(np.clip(dk_orm * 255.0, 0, 255).astype(np.uint8), paths["dark_orm"], 88)

    # -----------------------------------------------------------------------
    # 3. 1K PARABOLIC TRANSMISSION DISH ALLOY (Polar Radial + Concentric Seams)
    # -----------------------------------------------------------------------
    yys, xxs = np.mgrid[0:SD, 0:SD].astype(np.float32) / float(SD)
    dx = (xxs - 0.5) * 2.0
    dy = (yys - 0.5) * 2.0
    rad = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    fbm_ds1 = _fbm_tileable(SD, 8, 4, seed=4301)
    fbm_ds2 = _fbm_tileable(SD, 48, 3, seed=4319)

    ring_seam = (np.abs(np.sin(rad * math.pi * 7.0)) < 0.045).astype(np.float32)
    spoke_seam = (np.abs(np.sin(ang * 8.0)) < 0.032).astype(np.float32) * (rad > 0.14).astype(np.float32)
    outer_band = ((rad > 0.84) & (rad < 0.96)).astype(np.float32)
    hub_ring = (rad < 0.16).astype(np.float32)
    dseam = np.clip(ring_seam * 0.85 + spoke_seam * 0.80, 0.0, 1.0)

    c_dish_hi = np.array([0.78, 0.80, 0.81], dtype=np.float32)
    c_dish_dk = np.array([0.36, 0.39, 0.42], dtype=np.float32)
    dish_alb = c_dish_hi[None, None, :] * (0.90 + 0.16 * fbm_ds1[..., None] + 0.06 * (fbm_ds2[..., None] - 0.5))
    dish_alb = dish_alb * (1.0 - outer_band[..., None] * 0.42) + c_dish_dk * (outer_band[..., None] * 0.42)
    dish_alb = dish_alb * (1.0 - hub_ring[..., None] * 0.52) + c_dish_dk * (hub_ring[..., None] * 0.52)
    dish_alb *= (1.0 - dseam[..., None] * 0.46)

    dish_h = 0.62 - dseam * 0.68 - outer_band * 0.12 + hub_ring * 0.14 + (fbm_ds2 - 0.5) * 0.12
    dish_nrm = _height_to_normal(dish_h, strength=3.4)
    dish_orm = np.stack(
        [
            np.clip(1.0 - dseam * 0.42, 0.34, 1.0),
            np.clip(0.36 + (fbm_ds1 - 0.5) * 0.16 + dseam * 0.22 + outer_band * 0.12, 0.20, 0.82),
            np.clip(0.62 - dseam * 0.18 + outer_band * 0.16, 0.28, 0.88),
        ],
        axis=-1,
    )
    paths["dish_alb"] = os.path.join(tex_dir, "scarif_imp_dish_alb.jpg")
    paths["dish_nrm"] = os.path.join(tex_dir, "scarif_imp_dish_nrm.jpg")
    paths["dish_orm"] = os.path.join(tex_dir, "scarif_imp_dish_orm.jpg")
    _save_jpg(np.clip(dish_alb * 255.0, 14, 240).astype(np.uint8), paths["dish_alb"], 90)
    _save_jpg(dish_nrm, paths["dish_nrm"], 90)
    _save_jpg(np.clip(dish_orm * 255.0, 0, 255).astype(np.uint8), paths["dish_orm"], 88)

    # -----------------------------------------------------------------------
    # 4. 512 DARK ARMORED VIEWPORT GLAZING + SUBTLE COMMAND DECK INTERIOR GLOW
    # -----------------------------------------------------------------------
    SG = 512
    gy, gx = np.mgrid[0:SG, 0:SG].astype(np.float32) / float(SG)
    gn = _fbm_tileable(SG, 8, 3, seed=4409)
    # Recessed interior Imperial command light bands (fine amber & cyan diagnostic ticks)
    band_h = ((gy > 0.34) & (gy < 0.62)).astype(np.float32)
    cell_col = _hash2(np.floor(gx * 24.0).astype(np.int64), np.floor(gy * 6.0).astype(np.int64), seed=4421)
    lit_bay = (cell_col > 0.36).astype(np.float32)
    mullion = (np.abs(np.sin(gx * math.pi * 16.0)) < 0.10).astype(np.float32)
    is_cyan = (cell_col > 0.74).astype(np.float32)
    glow = band_h * lit_bay * (1.0 - mullion) * (0.45 + 0.55 * gn)

    g_alb = np.array([0.055, 0.075, 0.095], dtype=np.float32)[None, None, :] * (1.0 - mullion[..., None] * 0.4)
    c_amb = np.array([1.0, 0.72, 0.32], dtype=np.float32)[None, None, :]
    c_cya = np.array([0.36, 0.88, 1.0], dtype=np.float32)[None, None, :]
    g_emi = (c_amb * (1.0 - is_cyan[..., None]) + c_cya * is_cyan[..., None]) * glow[..., None]
    g_alb = np.clip(g_alb + g_emi * 0.45, 0.02, 0.95)
    g_orm = np.stack(
        [
            np.clip(1.0 - mullion * 0.3, 0.6, 1.0),
            np.clip(0.14 + mullion * 0.44 + (gn - 0.5) * 0.06, 0.10, 0.68),
            np.clip(0.42 + mullion * 0.30, 0.30, 0.82),
        ],
        axis=-1,
    )
    paths["vp_alb"] = os.path.join(tex_dir, "scarif_imp_vp_alb.jpg")
    paths["vp_emi"] = os.path.join(tex_dir, "scarif_imp_vp_emi.jpg")
    paths["vp_orm"] = os.path.join(tex_dir, "scarif_imp_vp_orm.jpg")
    _save_jpg(np.clip(g_alb * 255.0, 0, 255).astype(np.uint8), paths["vp_alb"], 90)
    _save_jpg(np.clip(g_emi * 255.0, 0, 255).astype(np.uint8), paths["vp_emi"], 90)
    _save_jpg(np.clip(g_orm * 255.0, 0, 255).astype(np.uint8), paths["vp_orm"], 88)

    return paths


def generate_tropical_foliage_textures(tex_dir):
    """
    Generate 3 bespoke 1K PBR texture sets for the Scarif Coconut Palm & Jungle Fern Grove:
      1. bark (1K atlas): U in [0..0.72] fibrous ringed grey-brown coconut palm trunk bark;
                          U in [0.74..1.0] mottled warm brown/olive-green coconut husk & crown fibers.
      2. frond (1K): Rich sunlit tropical emerald/lime-green pinnate palm frond leaflets with
                     central pale yellow-green rib vein, fine longitudinal striations, and subtle
                     sun-warmed tips.
      3. shrub (1K): Lush broad-leaf tropical jungle fern & coastal shrub foliage with crisp
                     central + lateral pinnate leaf veins, emerald core to sunlit golden-green margin.
    """
    os.makedirs(tex_dir, exist_ok=True)
    S = 1024
    paths = {}
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)

    # -----------------------------------------------------------------------
    # 1. FIBROUS RINGED PALM BARK + COCONUT HUSK ATLAS (1K)
    # -----------------------------------------------------------------------
    fbm_b1 = _fbm_tileable(S, 8, 5, seed=5101)
    fbm_b2 = _fbm_tileable(S, 48, 3, seed=5119)
    # Fine vertical fibrous bark strands
    fib_raw = _fbm_tileable(S // 2, 32, 3, seed=5137)
    fib_v = (
        np.roll(fib_raw, -2, axis=0)
        + np.roll(fib_raw, -1, axis=0)
        + fib_raw
        + np.roll(fib_raw, 1, axis=0)
        + np.roll(fib_raw, 2, axis=0)
    ) * 0.2
    fibers = np.asarray(
        Image.fromarray(np.clip(fib_v * 255.0, 0, 255).astype(np.uint8), mode="L").resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0

    # Horizontal wavy leaf-scar bark rings (coconut palm signature!)
    ring_phase = (yy * 18.0 + (fbm_b1 - 0.5) * 0.45) % 1.0
    ring_groove = np.exp(-((ring_phase - 0.14) / 0.09) ** 2)
    ring_lip = np.exp(-((ring_phase - 0.28) / 0.12) ** 2)

    c_bark_lo = np.array([0.27, 0.22, 0.17], dtype=np.float32)
    c_bark_hi = np.array([0.50, 0.44, 0.36], dtype=np.float32)
    c_lichen = np.array([0.46, 0.49, 0.37], dtype=np.float32)
    bmix = np.clip(0.45 + (fbm_b1 - 0.5) * 0.48 + ring_lip * 0.28 - ring_groove * 0.38, 0.0, 1.0)
    bark_alb = c_bark_lo[None, None, :] * (1.0 - bmix[..., None]) + c_bark_hi[None, None, :] * bmix[..., None]
    bark_alb *= (0.86 + 0.28 * fibers[..., None] + 0.10 * (fbm_b2[..., None] - 0.5))
    lichen_m = np.clip((fbm_b1 - 0.62) * 2.2, 0.0, 0.40)
    bark_alb = bark_alb * (1.0 - lichen_m[..., None]) + c_lichen * lichen_m[..., None]

    # Right strip (xx >= 0.74): mottled green-brown coconut husk & fibrous crown base
    is_coco = (xx >= 0.74).astype(np.float32)
    c_coco_br = np.array([0.34, 0.22, 0.11], dtype=np.float32)
    c_coco_gr = np.array([0.36, 0.43, 0.14], dtype=np.float32)
    cmix = np.clip(0.48 + (fbm_b1 - 0.5) * 0.85 + (yy - 0.5) * 0.55, 0.0, 1.0)
    coco_alb = c_coco_br[None, None, :] * (1.0 - cmix[..., None]) + c_coco_gr[None, None, :] * cmix[..., None]
    coco_alb *= (0.88 + 0.24 * fibers[..., None])

    atlas_alb = bark_alb * (1.0 - is_coco[..., None]) + coco_alb * is_coco[..., None]
    bark_h = 0.55 - ring_groove * 0.48 + ring_lip * 0.26 + (fibers - 0.5) * 0.34 + (fbm_b2 - 0.5) * 0.16
    coco_h = 0.58 + (fibers - 0.5) * 0.26 + (fbm_b2 - 0.5) * 0.14
    atlas_h = bark_h * (1.0 - is_coco) + coco_h * is_coco
    atlas_nrm = _height_to_normal(atlas_h, strength=3.6)
    atlas_ao = np.clip(1.0 - ring_groove * 0.42 * (1.0 - is_coco) - (1.0 - fibers) * 0.16, 0.35, 1.0)
    atlas_rgh = np.clip(0.86 + (fbm_b1 - 0.5) * 0.12 - is_coco * 0.18, 0.56, 0.96)
    atlas_met = np.full((S, S), 0.02, dtype=np.float32)
    atlas_orm = np.stack([atlas_ao, atlas_rgh, atlas_met], axis=-1)

    paths["bark_alb"] = os.path.join(tex_dir, "scarif_palm_bark_alb.jpg")
    paths["bark_nrm"] = os.path.join(tex_dir, "scarif_palm_bark_nrm.jpg")
    paths["bark_orm"] = os.path.join(tex_dir, "scarif_palm_bark_orm.jpg")
    _save_jpg(np.clip(atlas_alb * 255.0, 10, 240).astype(np.uint8), paths["bark_alb"], 90)
    _save_jpg(atlas_nrm, paths["bark_nrm"], 90)
    _save_jpg(np.clip(atlas_orm * 255.0, 0, 255).astype(np.uint8), paths["bark_orm"], 88)

    # -----------------------------------------------------------------------
    # 2. PALM FROND LEAFLET PBR (U = cross-leaflet 0..1 with center vein at 0.5, V = base->tip)
    # -----------------------------------------------------------------------
    fbm_f1 = _fbm_tileable(S, 6, 4, seed=5201)
    fbm_f2 = _fbm_tileable(S, 32, 3, seed=5219)
    # U in [0..0.18]: woody pale-olive central rachis stem; U in [0.18..1.0]: leaflet blade centered at 0.59
    is_rachis = (xx < 0.18).astype(np.float32)
    lu = np.clip((xx - 0.18) / 0.82, 0.0, 1.0)
    dist_mid = np.abs(lu - 0.5) * 2.0  # 0 at leaflet midrib vein, 1 at blade edges

    mid_vein = np.exp(-((dist_mid) / 0.095) ** 2)
    parallel_veins = 0.5 + 0.5 * np.sin(lu * math.pi * 42.0)
    v_tip = np.clip(1.0 - yy, 0.0, 1.0)  # Blender v=0 at bottom row (yy=1), v=1 at top row (yy=0)

    # Rich sunlit tropical Maldives coconut palm greens (deep emerald heart -> bright sunlit lime tips)
    c_leaf_deep = np.array([0.085, 0.255, 0.065], dtype=np.float32)
    c_leaf_mid = np.array([0.165, 0.435, 0.095], dtype=np.float32)
    c_leaf_sun = np.array([0.36, 0.59, 0.14], dtype=np.float32)
    c_vein_pale = np.array([0.52, 0.68, 0.24], dtype=np.float32)
    c_tip_warm = np.array([0.54, 0.56, 0.17], dtype=np.float32)

    grad_v = np.clip(v_tip * 0.85 + (fbm_f1 - 0.5) * 0.28, 0.0, 1.0)
    leaf_alb = (
        c_leaf_deep[None, None, :] * np.clip(1.0 - grad_v[..., None] * 1.6, 0.0, 1.0)
        + c_leaf_mid[None, None, :] * (1.0 - np.abs(grad_v[..., None] - 0.52) * 1.6).clip(0.0, 1.0)
        + c_leaf_sun[None, None, :] * np.clip((grad_v[..., None] - 0.35) * 1.55, 0.0, 1.0)
    )
    # Normalize blend smoothly
    w_sum = (
        np.clip(1.0 - grad_v * 1.6, 0.0, 1.0)
        + np.clip(1.0 - np.abs(grad_v - 0.52) * 1.6, 0.0, 1.0)
        + np.clip((grad_v - 0.35) * 1.55, 0.0, 1.0)
        + 1e-5
    )
    leaf_alb = leaf_alb / w_sum[..., None]
    # Add central pale rib vein & subtle parallel blade veins & sun-kissed dry very tips
    leaf_alb = leaf_alb * (1.0 - mid_vein[..., None] * 0.62) + c_vein_pale * (mid_vein[..., None] * 0.62)
    leaf_alb *= (0.92 + 0.14 * parallel_veins[..., None] + 0.08 * (fbm_f2[..., None] - 0.5))
    tip_dry = np.clip((v_tip - 0.86) / 0.14, 0.0, 1.0) * (0.45 + 0.55 * fbm_f1)
    leaf_alb = leaf_alb * (1.0 - tip_dry[..., None] * 0.52) + c_tip_warm * (tip_dry[..., None] * 0.52)

    # Woody yellow-olive rachis stem strip
    c_rachis_base = np.array([0.44, 0.43, 0.19], dtype=np.float32)
    c_rachis_tip = np.array([0.48, 0.62, 0.20], dtype=np.float32)
    rach_alb = c_rachis_base[None, None, :] * (1.0 - v_tip[..., None]) + c_rachis_tip * v_tip[..., None]
    rach_alb *= (0.88 + 0.22 * fbm_f1[..., None])

    frond_alb = leaf_alb * (1.0 - is_rachis[..., None]) + rach_alb * is_rachis[..., None]
    frond_h = (
        0.52 + mid_vein * 0.38 + parallel_veins * 0.14 + (fbm_f2 - 0.5) * 0.08
    ) * (1.0 - is_rachis) + (0.62 + 0.18 * np.sin(xx * 90.0)) * is_rachis
    frond_nrm = _height_to_normal(frond_h, strength=3.0)
    frond_ao = np.clip(0.84 + 0.16 * v_tip - (1.0 - parallel_veins) * 0.08, 0.55, 1.0)
    frond_rgh = np.clip(0.42 + (fbm_f1 - 0.5) * 0.14 + tip_dry * 0.24 + is_rachis * 0.22 - mid_vein * 0.08, 0.28, 0.86)
    frond_met = np.full((S, S), 0.02, dtype=np.float32)
    frond_orm = np.stack([frond_ao, frond_rgh, frond_met], axis=-1)

    paths["frond_alb"] = os.path.join(tex_dir, "scarif_palm_frond_alb.jpg")
    paths["frond_nrm"] = os.path.join(tex_dir, "scarif_palm_frond_nrm.jpg")
    paths["frond_orm"] = os.path.join(tex_dir, "scarif_palm_frond_orm.jpg")
    _save_jpg(np.clip(frond_alb * 255.0, 8, 245).astype(np.uint8), paths["frond_alb"], 90)
    _save_jpg(frond_nrm, paths["frond_nrm"], 90)
    _save_jpg(np.clip(frond_orm * 255.0, 0, 255).astype(np.uint8), paths["frond_orm"], 88)

    # -----------------------------------------------------------------------
    # 3. BROAD-LEAF TROPICAL JUNGLE FERNS & COASTAL SHRUB FOLIAGE (1K)
    # -----------------------------------------------------------------------
    fbm_s1 = _fbm_tileable(S, 6, 4, seed=5301)
    fbm_s2 = _fbm_tileable(S, 36, 3, seed=5323)
    s_u = np.abs(xx - 0.5) * 2.0  # 0 at center rib, 1 at outer leaf edge
    s_v = np.clip(1.0 - yy, 0.0, 1.0)  # 0 at stem base, 1 at sunlit outer leaf tip

    s_mid = np.exp(-((s_u) / 0.065) ** 2)
    # Angled pinnate lateral leaf veins fanning outward at ~42 deg
    lat_phase = (s_v * 14.0 - s_u * 4.5)
    s_lat = np.power(np.maximum(0.0, np.cos(lat_phase * math.pi * 2.0)), 6.0) * (1.0 - s_mid) * (s_u < 0.92).astype(np.float32)

    c_sh_deep = np.array([0.055, 0.195, 0.050], dtype=np.float32)
    c_sh_mid = np.array([0.135, 0.375, 0.085], dtype=np.float32)
    c_sh_sun = np.array([0.30, 0.54, 0.125], dtype=np.float32)
    c_sh_vein = np.array([0.44, 0.62, 0.20], dtype=np.float32)

    sv_mix = np.clip(s_v * 0.72 + s_u * 0.22 + (fbm_s1 - 0.5) * 0.26, 0.0, 1.0)
    sh_alb = c_sh_deep[None, None, :] * (1.0 - sv_mix[..., None]) + c_sh_sun[None, None, :] * sv_mix[..., None]
    sh_alb = sh_alb * 0.62 + c_sh_mid[None, None, :] * 0.38
    vein_w = np.clip(s_mid * 0.68 + s_lat * 0.32, 0.0, 0.75)
    sh_alb = sh_alb * (1.0 - vein_w[..., None]) + c_sh_vein * vein_w[..., None]
    sh_alb *= (0.90 + 0.18 * (fbm_s2[..., None] - 0.5))

    sh_h = 0.50 + s_mid * 0.42 + s_lat * 0.24 + (fbm_s2 - 0.5) * 0.12
    sh_nrm = _height_to_normal(sh_h, strength=3.4)
    sh_ao = np.clip(0.56 + 0.44 * s_v - s_lat * 0.08, 0.42, 1.0)
    sh_rgh = np.clip(0.46 + (fbm_s1 - 0.5) * 0.16 - s_mid * 0.08 - s_v * 0.08, 0.30, 0.78)
    sh_met = np.full((S, S), 0.02, dtype=np.float32)
    sh_orm = np.stack([sh_ao, sh_rgh, sh_met], axis=-1)

    paths["shrub_alb"] = os.path.join(tex_dir, "scarif_tropical_shrub_alb.jpg")
    paths["shrub_nrm"] = os.path.join(tex_dir, "scarif_tropical_shrub_nrm.jpg")
    paths["shrub_orm"] = os.path.join(tex_dir, "scarif_tropical_shrub_orm.jpg")
    _save_jpg(np.clip(sh_alb * 255.0, 6, 240).astype(np.uint8), paths["shrub_alb"], 90)
    _save_jpg(sh_nrm, paths["shrub_nrm"], 90)
    _save_jpg(np.clip(sh_orm * 255.0, 0, 255).astype(np.uint8), paths["shrub_orm"], 88)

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
    nrm_strength=1.12,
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
# 3. Shared BMesh Hard-Surface & Architectural Primitives (All Round >= 24 Segs)
# ===========================================================================

def _apply_local_box_uv(faces, uv_layer, inv_xform, uv_scale=0.03):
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


def add_beveled_box(bm, uv_layer, size_xyz, xform, mat_idx=0, bevel_w=0.18, segs=2, uv_scale=0.025):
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
            offset=min(bevel_w, min(sx, sy, sz) * 0.35),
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
    _apply_local_box_uv(faces, uv_layer, inv_xf, uv_scale)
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
    bevel_w=0.25,
    segs=1,
    uv_scale=0.02,
):
    """Build a beveled tapered trapezoidal/rectangular block from z0 to z1 in xform space."""
    bx, by = bot_xy[0] * 0.5, bot_xy[1] * 0.5
    tx, ty = top_xy[0] * 0.5, top_xy[1] * 0.5
    pts = [
        (-bx, -by, z0),
        (bx, -by, z0),
        (bx, by, z0),
        (-bx, by, z0),
        (-tx, -ty, z1),
        (tx, -ty, z1),
        (tx, ty, z1),
        (-tx, ty, z1),
    ]
    verts = [bm.verts.new(xform @ Vector(p)) for p in pts]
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
        for nf in res.get("faces", []):
            nf.material_index = mat_idx
            nf.smooth = True
            faces.append(nf)
    inv_xf = xform.inverted_safe()
    _apply_local_box_uv(faces, uv_layer, inv_xf, uv_scale)
    return faces


def add_revolved_profile(
    bm,
    uv_layer,
    rz_profile,
    segs=32,
    mat_idx=0,
    xform=None,
    cap_bot=True,
    cap_top=True,
    u_tiles=4.0,
    v_scale=0.022,
    phase_rad=0.0,
    oct_flute=0.0,
):
    """
    Revolve a list of (radius, z) points around local Z axis.
    oct_flute > 0 creates subtle 8-fold armored facet modulation around the circumference.
    """
    if xform is None:
        xform = Matrix.Identity(4)
    rings = []
    v_acc = [0.0]
    for i in range(1, len(rz_profile)):
        dr = rz_profile[i][0] - rz_profile[i - 1][0]
        dz = rz_profile[i][1] - rz_profile[i - 1][1]
        v_acc.append(v_acc[-1] + math.hypot(dr, dz) * v_scale)

    for r_base, z in rz_profile:
        ring = []
        for s in range(segs):
            a = phase_rad + (2.0 * math.pi * s) / float(segs)
            r = r_base
            if oct_flute != 0.0:
                r *= 1.0 + oct_flute * math.cos(8.0 * (a - phase_rad))
            p = xform @ Vector((r * math.cos(a), r * math.sin(a), z))
            ring.append(bm.verts.new(p))
        rings.append(ring)

    faces = []
    for ri in range(len(rings) - 1):
        r0 = rings[ri]
        r1 = rings[ri + 1]
        v0 = v_acc[ri]
        v1 = v_acc[ri + 1]
        for s in range(segs):
            s1 = (s + 1) % segs
            u0 = (float(s) / float(segs)) * u_tiles
            u1 = (float(s + 1) / float(segs)) * u_tiles
            f = bm.faces.new((r0[s], r0[s1], r1[s1], r1[s]))
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)
            faces.append(f)

    if cap_bot and rz_profile[0][0] > 0.01:
        f = bm.faces.new(list(reversed(rings[0])))
        f.material_index = mat_idx
        f.smooth = True
        inv_xf = xform.inverted_safe()
        for lp in f.loops:
            p = inv_xf @ lp.vert.co
            lp[uv_layer].uv = (p.x * v_scale, p.y * v_scale)
        faces.append(f)

    if cap_top and rz_profile[-1][0] > 0.01:
        f = bm.faces.new(rings[-1])
        f.material_index = mat_idx
        f.smooth = True
        inv_xf = xform.inverted_safe()
        for lp in f.loops:
            p = inv_xf @ lp.vert.co
            lp[uv_layer].uv = (p.x * v_scale, p.y * v_scale)
        faces.append(f)

    return faces


def add_cylinder_between(bm, uv_layer, p0, p1, r0, r1, segs=24, mat_idx=0, cap=True, uv_scale=0.05):
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    ln = dv.length
    if ln < 1e-4:
        return []
    z_ax = dv / ln
    up = Vector((0.0, 0.0, 1.0)) if abs(z_ax.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    x_ax = up.cross(z_ax).normalized()
    y_ax = z_ax.cross(x_ax).normalized()
    xf = Matrix((
        (x_ax.x, y_ax.x, z_ax.x, v0.x),
        (x_ax.y, y_ax.y, z_ax.y, v0.y),
        (x_ax.z, y_ax.z, z_ax.z, v0.z),
        (0.0, 0.0, 0.0, 1.0),
    ))
    return add_revolved_profile(
        bm,
        uv_layer,
        [(r0, 0.0), (r1, ln)],
        segs=segs,
        mat_idx=mat_idx,
        xform=xf,
        cap_bot=cap,
        cap_top=cap,
        u_tiles=max(1.0, round(2.0 * math.pi * max(r0, r1) * uv_scale)),
        v_scale=uv_scale,
    )


def add_parabolic_dish(
    bm,
    uv_layer,
    xform,
    radius=20.0,
    depth=5.4,
    segs=32,
    rings=6,
    mat_dish=2,
    mat_dark=1,
    mat_emit=None,
    num_ribs=16,
    add_rear_drum=True,
):
    """
    Build a detailed Rogue One / Imperial parabolic communications dish centered at local origin,
    opening toward local +Z, with thick beveled rim, concave reflector, radial ribs, rear mechanical
    housing drum, 3 feed-horn tripod struts, and focal emitter tip.
    """
    # Front concave reflector + outer beveled rim + rear convex backing shell
    front_rings = []
    back_rings = []
    rim_thick = max(0.32, radius * 0.055)
    for ri in range(rings + 1):
        t = float(ri) / float(rings)
        r = max(0.04, radius * t)
        zf = depth * (t * t)
        zb = zf - rim_thick * (1.35 - 0.55 * t)
        rf_ring = []
        rb_ring = []
        for s in range(segs):
            a = 2.0 * math.pi * s / float(segs)
            ca, sa = math.cos(a), math.sin(a)
            rf_ring.append(bm.verts.new(xform @ Vector((r * ca, r * sa, zf))))
            rb_ring.append(bm.verts.new(xform @ Vector((r * ca, r * sa, zb))))
        front_rings.append(rf_ring)
        back_rings.append(rb_ring)

    # Front reflector quads (polar UV centered at 0.5, 0.5)
    for ri in range(rings):
        t0 = float(ri) / float(rings)
        t1 = float(ri + 1) / float(rings)
        for s in range(segs):
            s1 = (s + 1) % segs
            a0 = 2.0 * math.pi * s / float(segs)
            a1 = 2.0 * math.pi * (s + 1) / float(segs)
            f = bm.faces.new((front_rings[ri][s], front_rings[ri + 1][s], front_rings[ri + 1][s1], front_rings[ri][s1]))
            f.material_index = mat_dish
            f.smooth = True
            f.loops[0][uv_layer].uv = (0.5 + 0.48 * t0 * math.cos(a0), 0.5 + 0.48 * t0 * math.sin(a0))
            f.loops[1][uv_layer].uv = (0.5 + 0.48 * t1 * math.cos(a0), 0.5 + 0.48 * t1 * math.sin(a0))
            f.loops[2][uv_layer].uv = (0.5 + 0.48 * t1 * math.cos(a1), 0.5 + 0.48 * t1 * math.sin(a1))
            f.loops[3][uv_layer].uv = (0.5 + 0.48 * t0 * math.cos(a1), 0.5 + 0.48 * t0 * math.sin(a1))

            fb = bm.faces.new((back_rings[ri][s1], back_rings[ri + 1][s1], back_rings[ri + 1][s], back_rings[ri][s]))
            fb.material_index = mat_dark
            fb.smooth = True
            fb.loops[0][uv_layer].uv = (0.5 + 0.48 * t0 * math.cos(a1), 0.5 + 0.48 * t0 * math.sin(a1))
            fb.loops[1][uv_layer].uv = (0.5 + 0.48 * t1 * math.cos(a1), 0.5 + 0.48 * t1 * math.sin(a1))
            fb.loops[2][uv_layer].uv = (0.5 + 0.48 * t1 * math.cos(a0), 0.5 + 0.48 * t1 * math.sin(a0))
            fb.loops[3][uv_layer].uv = (0.5 + 0.48 * t0 * math.cos(a0), 0.5 + 0.48 * t0 * math.sin(a0))

    # Outer rim collar connecting front & back
    for s in range(segs):
        s1 = (s + 1) % segs
        f = bm.faces.new((front_rings[-1][s], back_rings[-1][s], back_rings[-1][s1], front_rings[-1][s1]))
        f.material_index = mat_dark
        f.smooth = True
        for k, lp in enumerate(f.loops):
            lp[uv_layer].uv = (float(s + (1 if k in (2, 3) else 0)) / float(segs) * 4.0, 0.0 if k in (0, 3) else 0.15)

    # Cap centers
    bm.faces.new(front_rings[0]).material_index = mat_dark
    bm.faces.new(list(reversed(back_rings[0]))).material_index = mat_dark

    # Raised armored outer bezel ring + radial structural reflector ribs
    rim_profile = [
        (radius * 0.94, depth - rim_thick * 0.35),
        (radius * 1.03, depth - rim_thick * 0.15),
        (radius * 1.03, depth + rim_thick * 0.55),
        (radius * 0.95, depth + rim_thick * 0.55),
    ]
    add_revolved_profile(bm, uv_layer, rim_profile, segs=segs, mat_idx=mat_dark, xform=xform, cap_bot=False, cap_top=False, u_tiles=6.0, v_scale=0.05)

    rib_w = max(0.14, radius * 0.024)
    rib_h = max(0.16, radius * 0.028)
    for k in range(num_ribs):
        a = 2.0 * math.pi * k / float(num_ribs)
        # Front thin rib + heavier rear truss rib
        p_in = xform @ Vector((radius * 0.16 * math.cos(a), radius * 0.16 * math.sin(a), depth * 0.026 + rib_h * 0.3))
        p_out = xform @ Vector((radius * 0.94 * math.cos(a), radius * 0.94 * math.sin(a), depth * 0.88 + rib_h * 0.3))
        add_cylinder_between(bm, uv_layer, p_in, p_out, rib_w * 0.65, rib_w * 0.45, segs=8, mat_idx=mat_dark, cap=False)
        if k % 2 == 0:
            pb_in = xform @ Vector((radius * 0.24 * math.cos(a), radius * 0.24 * math.sin(a), -rim_thick * 1.6))
            pb_out = xform @ Vector((radius * 0.92 * math.cos(a), radius * 0.92 * math.sin(a), depth * 0.82 - rim_thick * 1.0))
            add_cylinder_between(bm, uv_layer, pb_in, pb_out, rib_w * 1.35, rib_w * 0.85, segs=8, mat_idx=mat_dark, cap=True)

    # Rear mechanical elevation drum & armored counterweight ring
    if add_rear_drum:
        drum_prof = [
            (radius * 0.36, -rim_thick * 4.4),
            (radius * 0.46, -rim_thick * 4.1),
            (radius * 0.46, -rim_thick * 1.8),
            (radius * 0.56, -rim_thick * 1.2),
            (radius * 0.56, -rim_thick * 0.4),
        ]
        add_revolved_profile(bm, uv_layer, drum_prof, segs=24, mat_idx=mat_dark, xform=xform, cap_bot=True, cap_top=False, u_tiles=4.0, v_scale=0.05)

    # Central receiver emitter hub + 3 angled tripod feed-horn struts
    focal_z = depth + radius * 0.52
    hub_prof = [
        (radius * 0.16, 0.0),
        (radius * 0.15, depth * 0.18),
        (radius * 0.08, depth * 0.24),
    ]
    add_revolved_profile(bm, uv_layer, hub_prof, segs=24, mat_idx=mat_dark, xform=xform, cap_bot=False, cap_top=True, u_tiles=2.0, v_scale=0.08)

    # Feed-horn focal head
    head_prof = [
        (radius * 0.045, focal_z - radius * 0.14),
        (radius * 0.095, focal_z - radius * 0.04),
        (radius * 0.095, focal_z + radius * 0.06),
        (radius * 0.055, focal_z + radius * 0.12),
    ]
    add_revolved_profile(bm, uv_layer, head_prof, segs=24, mat_idx=mat_dark, xform=xform, cap_bot=True, cap_top=True, u_tiles=2.0, v_scale=0.10)
    if mat_emit is not None:
        emi_prof = [
            (radius * 0.052, focal_z + radius * 0.12),
            (radius * 0.036, focal_z + radius * 0.18),
        ]
        add_revolved_profile(bm, uv_layer, emi_prof, segs=24, mat_idx=mat_emit, xform=xform, cap_bot=False, cap_top=True)

    for k in range(3):
        a = math.radians(30.0 + 120.0 * k)
        ps0 = xform @ Vector((radius * 0.72 * math.cos(a), radius * 0.72 * math.sin(a), depth * 0.52))
        ps1 = xform @ Vector((radius * 0.075 * math.cos(a), radius * 0.075 * math.sin(a), focal_z))
        add_cylinder_between(bm, uv_layer, ps0, ps1, max(0.14, radius * 0.024), max(0.10, radius * 0.017), segs=12, mat_idx=mat_dark)


# ===========================================================================
# 4. ASSET 1: Rogue One Scarif Imperial Citadel Data Vault Tower (480.0m)
# ===========================================================================

def citadel_shaft_radius(z):
    """Iconic Rogue One sweeping inward-curving concave profile with muscular waist & upper flare."""
    t = min(1.0, max(0.0, (z - 66.0) / (318.0 - 66.0)))
    r_concave = 22.8 + 18.8 * ((1.0 - t) ** 2.15)
    u_flare = max(0.0, (t - 0.62) / 0.38)
    r_flare = 6.8 * (u_flare ** 1.9)
    return r_concave + r_flare


def build_scarif_citadel(repo_root, imp_tex):
    clear_scene()
    MAT_ARMOR = 0
    MAT_DARK = 1
    MAT_DISH = 2
    MAT_VIEWPORT = 3
    MAT_WARM = 4
    MAT_RED = 5
    MAT_CYAN = 6

    mats = [
        make_pbr_mat("Mat_Citadel_Armor", imp_tex["armor_alb"], imp_tex["armor_nrm"], imp_tex["armor_orm"], nrm_strength=1.18),
        make_pbr_mat("Mat_Citadel_DarkFrame", imp_tex["dark_alb"], imp_tex["dark_nrm"], imp_tex["dark_orm"], nrm_strength=1.15),
        make_pbr_mat("Mat_Citadel_DishAlloy", imp_tex["dish_alb"], imp_tex["dish_nrm"], imp_tex["dish_orm"], nrm_strength=1.12),
        make_pbr_mat("Mat_Citadel_ViewportBay", imp_tex["vp_alb"], None, imp_tex["vp_orm"], emi_path=imp_tex["vp_emi"], emi_str=2.1),
        make_pbr_mat("Mat_Citadel_WarmSlit", base_color=(1.0, 0.78, 0.38), metallic=0.05, roughness=0.22, emi_color=(1.0, 0.70, 0.24), emi_str=2.9),
        make_pbr_mat("Mat_Citadel_BeaconRed", base_color=(0.82, 0.03, 0.02), metallic=0.05, roughness=0.20, emi_color=(1.0, 0.04, 0.02), emi_str=2.8),
        make_pbr_mat("Mat_Citadel_DataCyan", base_color=(0.24, 0.86, 1.0), metallic=0.05, roughness=0.18, emi_color=(0.20, 0.84, 1.0), emi_str=3.4),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    oct_phase = math.pi / 8.0

    # -----------------------------------------------------------------------
    # ZONE A: Wide Octagonal / Faceted Imperial Base Fortress Skirt (Z = 0.0 .. 72.0m)
    # Exact base diameter ~135m (R = 67.5m) seated flat at exact Z = 0.0
    # -----------------------------------------------------------------------
    base_profile = [
        (67.2, 0.0),
        (65.8, 6.5),
        (62.2, 22.5),
        (59.6, 24.2),
        (59.6, 26.8),
        (56.4, 28.5),
        (51.4, 48.5),
        (48.8, 50.5),
        (48.8, 53.8),
        (45.2, 55.8),
        (42.2, 68.5),
        (41.2, 72.0),
    ]
    add_revolved_profile(
        bm, uv, base_profile, segs=32, mat_idx=MAT_ARMOR, cap_bot=True, cap_top=True,
        u_tiles=10.0, v_scale=0.015, phase_rad=oct_phase, oct_flute=0.030
    )

    # Dark durasteel armored foundation collar bands around base tiers
    for z_b, r_b, h_b in [(22.6, 61.5, 3.2), (49.0, 50.4, 3.4), (67.6, 42.4, 4.0)]:
        band_p = [
            (r_b + 0.6, z_b),
            (r_b + 1.5, z_b + 0.6),
            (r_b + 1.3, z_b + h_b - 0.6),
            (r_b + 0.4, z_b + h_b),
        ]
        add_revolved_profile(
            bm, uv, band_p, segs=24, mat_idx=MAT_DARK, cap_bot=False, cap_top=False,
            u_tiles=12.0, v_scale=0.025, phase_rad=oct_phase, oct_flute=0.025
        )

    # 8 Massive Sloped Defensive Corner Buttresses (exact ~135m base span at Z = 0.0!)
    for k in range(8):
        ang = k * (math.pi / 4.0) + oct_phase
        rz = Matrix.Rotation(ang, 4, "Z")
        add_tapered_prism(
            bm, uv, (13.0, 14.2), (9.8, 9.6), 0.0, 26.8,
            rz @ Matrix.Translation((61.0, 0.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.45, segs=1, uv_scale=0.018
        )
        add_tapered_prism(
            bm, uv, (6.2, 10.0), (2.4, 7.8), 0.0, 16.0,
            rz @ Matrix.Translation((66.0, 0.0, 0.0)), mat_idx=MAT_DARK, bevel_w=0.30, segs=1, uv_scale=0.022
        )
        add_tapered_prism(
            bm, uv, (11.2, 10.2), (8.0, 7.6), 25.0, 54.5,
            rz @ Matrix.Translation((53.5, 0.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.38, segs=1, uv_scale=0.018
        )
        add_tapered_prism(
            bm, uv, (9.4, 7.8), (7.0, 6.2), 52.0, 75.5,
            rz @ Matrix.Translation((45.2, 0.0, 0.0)), mat_idx=MAT_DARK, bevel_w=0.30, segs=1, uv_scale=0.022
        )

    # 8 Recessed Hangar / Bay Slits & Defensive Casemates on the 8 flat fortress faces
    for k in range(8):
        ang = k * (math.pi / 4.0)
        rz = Matrix.Rotation(ang, 4, "Z")
        add_beveled_box(
            bm, uv, (4.4, 22.0, 12.2), rz @ Matrix.Translation((53.4, 0.0, 35.5)),
            mat_idx=MAT_DARK, bevel_w=0.30, segs=1, uv_scale=0.025
        )
        add_tapered_prism(
            bm, uv, (6.8, 24.0), (4.6, 21.8), 40.8, 45.2,
            rz @ Matrix.Translation((53.6, 0.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.25, segs=1, uv_scale=0.02
        )
        add_beveled_box(
            bm, uv, (1.0, 17.2, 5.6), rz @ Matrix.Translation((55.2, 0.0, 35.0)),
            mat_idx=MAT_WARM, bevel_w=0.0, segs=1, uv_scale=0.05
        )
        for dy in (-4.8, 0.0, 4.8):
            add_beveled_box(
                bm, uv, (2.2, 1.3, 8.6), rz @ Matrix.Translation((55.5, dy, 35.5)),
                mat_idx=MAT_DARK, bevel_w=0.0, segs=1, uv_scale=0.04
            )
        add_beveled_box(
            bm, uv, (5.2, 14.0, 8.5), rz @ Matrix.Translation((44.6, 0.0, 58.5)),
            mat_idx=MAT_ARMOR, bevel_w=0.24, segs=1, uv_scale=0.022
        )
        add_beveled_box(
            bm, uv, (1.2, 10.2, 2.2), rz @ Matrix.Translation((47.0, 0.0, 60.2)),
            mat_idx=MAT_VIEWPORT, bevel_w=0.0, segs=1, uv_scale=0.05
        )

    # -----------------------------------------------------------------------
    # ZONE B: Sweeping Inward-Curving Concave Fluted Imperial Tower Shaft (Z = 68..320m)
    # -----------------------------------------------------------------------
    shaft_steps = 22
    shaft_prof = []
    for i in range(shaft_steps + 1):
        z = 68.0 + (320.0 - 68.0) * (float(i) / float(shaft_steps))
        r = citadel_shaft_radius(z)
        shaft_prof.append((r, z))
    add_revolved_profile(
        bm, uv, shaft_prof, segs=32, mat_idx=MAT_ARMOR, cap_bot=False, cap_top=True,
        u_tiles=8.0, v_scale=0.014, phase_rad=oct_phase, oct_flute=-0.036
    )

    # 8 Raised Vertical Armored Spine Ribs following the exact concave-then-flaring curve!
    spine_z = [66.0 + (320.0 - 66.0) * (float(i) / 16.0) for i in range(17)]
    for k in range(8):
        ang = k * (math.pi / 4.0) + oct_phase
        rz = Matrix.Rotation(ang, 4, "Z")
        spine_rings = []
        for zi, z in enumerate(spine_z):
            t = float(zi) / 16.0
            r_c = citadel_shaft_radius(z)
            prot = 5.4 - 1.7 * math.sin(t * math.pi) + 1.0 * (t ** 2)
            r_in = r_c - 1.2
            r_mid = r_c + prot * 0.62
            r_out = r_c + prot
            w_in = 3.8 - 1.0 * math.sin(t * math.pi)
            w_out = 1.75 - 0.40 * math.sin(t * math.pi)
            pts = [
                (r_in, -w_in, z),
                (r_mid, -w_in * 0.82, z),
                (r_out, -w_out, z),
                (r_out, w_out, z),
                (r_mid, w_in * 0.82, z),
                (r_in, w_in, z),
            ]
            spine_rings.append([bm.verts.new(rz @ Vector(p)) for p in pts])

        for zi in range(len(spine_rings) - 1):
            r0 = spine_rings[zi]
            r1 = spine_rings[zi + 1]
            v0 = spine_z[zi] * 0.018
            v1 = spine_z[zi + 1] * 0.018
            for p_i in range(5):
                f = bm.faces.new((r0[p_i], r0[p_i + 1], r1[p_i + 1], r1[p_i]))
                f.material_index = MAT_ARMOR if p_i in (1, 2, 3) else MAT_DARK
                f.smooth = True
                f.loops[0][uv].uv = (p_i * 0.25, v0)
                f.loops[1][uv].uv = ((p_i + 1) * 0.25, v0)
                f.loops[2][uv].uv = ((p_i + 1) * 0.25, v1)
                f.loops[3][uv].uv = (p_i * 0.25, v1)
        bm.faces.new(spine_rings[-1]).material_index = MAT_DARK

        # Stepped horizontal dark-gunmetal spine expansion collars
        for z_col in (102.0, 146.0, 190.0, 234.0, 278.0):
            rc = citadel_shaft_radius(z_col)
            add_beveled_box(
                bm, uv, (5.4, 7.2, 3.4), rz @ Matrix.Translation((rc + 2.8, 0.0, z_col)),
                mat_idx=MAT_DARK, bevel_w=0.18, segs=1, uv_scale=0.03
            )

    # Horizontal Dark-Durasteel Structural Deck Stringer Rings
    for z_ring in (110.0, 160.0, 210.0, 260.0, 294.0):
        rc = citadel_shaft_radius(z_ring)
        rp = [
            (rc - 0.3, z_ring - 1.8),
            (rc + 1.5, z_ring - 1.2),
            (rc + 1.5, z_ring + 1.2),
            (rc - 0.3, z_ring + 1.8),
        ]
        add_revolved_profile(
            bm, uv, rp, segs=24, mat_idx=MAT_DARK, cap_bot=False, cap_top=False,
            u_tiles=10.0, v_scale=0.03, phase_rad=oct_phase, oct_flute=-0.025
        )

    # Layered Hull Armor Plating, Vertical Service Shaft Greebles & Slit Viewport Strips in 8 Fluted Bays
    rng_cit = random.Random(20161216)
    for k in range(8):
        ang = k * (math.pi / 4.0)
        rz = Matrix.Rotation(ang, 4, "Z")

        for zi in range(10):
            za = 78.0 + zi * 23.0
            zb = za + 20.0
            zm = 0.5 * (za + zb)
            rc = citadel_shaft_radius(zm)
            slope_r = (citadel_shaft_radius(zb) - citadel_shaft_radius(za)) / (zb - za)
            tilt_y = -math.atan(slope_r)
            bay_w = max(7.2, rc * 0.48)

            # Raised multi-layered chamfered durasteel hull armor plates flanking center trench
            for side in (-1.0, 1.0):
                px_off = 0.70 + rng_cit.uniform(0.15, 0.95)
                pw_plate = bay_w * rng_cit.uniform(0.32, 0.42)
                ph_plate = rng_cit.uniform(15.0, 19.2)
                xf_p = rz @ Matrix.Translation((rc + px_off * 0.5, side * (bay_w * 0.28), zm)) @ Matrix.Rotation(tilt_y, 4, "Y")
                add_beveled_box(
                    bm, uv, (1.5 + px_off * 0.6, pw_plate, ph_plate), xf_p,
                    mat_idx=MAT_ARMOR, bevel_w=0.14 if zi % 2 == 0 else 0.0, segs=1, uv_scale=0.022
                )

            # Vertical dark service shaft / elevator chase inside center channel
            xf_c = rz @ Matrix.Translation((rc + 0.35, 0.0, zm)) @ Matrix.Rotation(tilt_y, 4, "Y")
            add_beveled_box(
                bm, uv, (1.6, 2.9, 21.8), xf_c,
                mat_idx=MAT_DARK, bevel_w=0.0, segs=1, uv_scale=0.035
            )

            # Glowing warm amber & crisp cyan vertical slit viewport strips tucked inside dark channel
            if zi in (1, 3, 5, 7, 9):
                mat_slit = MAT_CYAN if (k % 2 == 1 and zi in (5, 9)) else MAT_WARM
                xf_s = rz @ Matrix.Translation((rc + 1.15, 0.0, zm)) @ Matrix.Rotation(tilt_y, 4, "Y")
                add_beveled_box(
                    bm, uv, (0.35, 0.90, 12.2), xf_s,
                    mat_idx=mat_slit, bevel_w=0.0, segs=1, uv_scale=0.05
                )

            # Horizontal armored viewport band slits on alternating deck levels
            if zi in (2, 6, 8):
                xf_h = rz @ Matrix.Translation((rc + 0.98, 0.0, zm - 7.0)) @ Matrix.Rotation(tilt_y, 4, "Y")
                add_beveled_box(
                    bm, uv, (0.8, bay_w * 0.82, 2.4), xf_h,
                    mat_idx=MAT_VIEWPORT, bevel_w=0.0, segs=1, uv_scale=0.06
                )

    # -----------------------------------------------------------------------
    # ZONE C: Prominent Cantilevered Command Deck & Data Vault Observation Ring (Z = 306..364m)
    # Sleeker, wider brutalist Imperial overhang matching Rogue One proportions!
    # -----------------------------------------------------------------------
    for k in range(16):
        ang = k * (math.pi / 8.0) + math.pi / 16.0
        rz = Matrix.Rotation(ang, 4, "Z")
        p0 = rz @ Vector((26.2, 0.0, 304.0))
        p1 = rz @ Vector((43.0, 0.0, 323.2))
        add_cylinder_between(bm, uv, p0, p1, 1.55, 1.25, segs=6, mat_idx=MAT_DARK)
        if k % 2 == 0:
            add_tapered_prism(
                bm, uv, (6.4, 2.6), (17.5, 2.2), 306.0, 323.5,
                rz @ Matrix.Translation((33.5, 0.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.18, segs=1, uv_scale=0.022
            )

    # Main Cantilevered Command Deck & Observation Ring (Z = 321.5 .. 346.5m, R_outer = 44.8m!)
    cmd_lower_prof = [
        (28.6, 319.5),
        (43.2, 322.8),
        (44.8, 324.2),
        (44.8, 328.2),
        (41.2, 328.6),
    ]
    add_revolved_profile(
        bm, uv, cmd_lower_prof, segs=32, mat_idx=MAT_ARMOR, cap_bot=True, cap_top=True,
        u_tiles=12.0, v_scale=0.020, phase_rad=oct_phase, oct_flute=0.018
    )

    # Recessed Dark Panoramic Armored Viewport Band (Z = 328.2 .. 335.4m)
    vp_prof = [
        (41.0, 328.2),
        (40.5, 335.4),
    ]
    add_revolved_profile(
        bm, uv, vp_prof, segs=32, mat_idx=MAT_VIEWPORT, cap_bot=False, cap_top=False,
        u_tiles=10.0, v_scale=0.14, phase_rad=oct_phase
    )

    # 32 Angled Imperial Armored Window Mullion Pillars framing the Command Deck viewports
    for k in range(32):
        ang = k * (math.pi / 16.0)
        rz = Matrix.Rotation(ang, 4, "Z")
        w_mul = 1.90 if k % 4 == 0 else 0.85
        add_beveled_box(
            bm, uv, (2.4, w_mul, 7.4), rz @ Matrix.Translation((41.6, 0.0, 331.8)),
            mat_idx=MAT_DARK if k % 4 != 0 else MAT_ARMOR, bevel_w=0.0, segs=1, uv_scale=0.04
        )

    # Sharp Overhanging Brutalist Command Deck Upper Brow Hood & Tapered Roof Cap (Z = 335.2 .. 349.0m)
    cmd_upper_prof = [
        (40.7, 335.2),
        (45.8, 336.4),
        (46.0, 340.6),
        (42.5, 343.2),
        (34.2, 346.5),
        (33.2, 349.0),
    ]
    add_revolved_profile(
        bm, uv, cmd_upper_prof, segs=32, mat_idx=MAT_ARMOR, cap_bot=False, cap_top=True,
        u_tiles=12.0, v_scale=0.020, phase_rad=oct_phase, oct_flute=0.018
    )

    # Exterior Catwalk Balconies, Perimeter Safety Railings & 8 Red Aviation Warning Beacons
    cat_prof = [
        (44.4, 326.8),
        (48.6, 327.1),
        (48.6, 328.2),
        (44.4, 328.2),
    ]
    add_revolved_profile(
        bm, uv, cat_prof, segs=32, mat_idx=MAT_DARK, cap_bot=False, cap_top=True,
        u_tiles=14.0, v_scale=0.04, phase_rad=oct_phase
    )
    for z_rail in (329.4, 330.6):
        rail_p = [(48.15, z_rail - 0.14), (48.55, z_rail), (48.15, z_rail + 0.14), (47.90, z_rail)]
        add_revolved_profile(bm, uv, rail_p, segs=32, mat_idx=MAT_DARK, cap_bot=False, cap_top=False)
    for k in range(32):
        ang = k * (math.pi / 16.0)
        rz = Matrix.Rotation(ang, 4, "Z")
        add_cylinder_between(
            bm, uv, rz @ Vector((48.2, 0.0, 328.1)), rz @ Vector((48.2, 0.0, 330.8)),
            0.18, 0.16, segs=6, mat_idx=MAT_DARK
        )

    # 8 Cantilevered Aviation Beacon Pods around Command Deck Perimeter (vivid crimson beacons!)
    for k in range(8):
        ang = k * (math.pi / 4.0) + oct_phase
        rz = Matrix.Rotation(ang, 4, "Z")
        add_beveled_box(
            bm, uv, (5.2, 3.8, 4.4), rz @ Matrix.Translation((47.2, 0.0, 338.2)),
            mat_idx=MAT_DARK, bevel_w=0.16, segs=1, uv_scale=0.04
        )
        add_cylinder_between(
            bm, uv, rz @ Vector((48.8, 0.0, 340.2)), rz @ Vector((48.8, 0.0, 343.6)),
            0.40, 0.28, segs=8, mat_idx=MAT_DARK
        )
        add_revolved_profile(
            bm, uv, [(0.05, 343.4), (1.02, 344.0), (1.02, 345.1), (0.05, 345.7)],
            segs=12, mat_idx=MAT_RED, xform=rz @ Matrix.Translation((48.8, 0.0, 0.0)), cap_bot=False, cap_top=False
        )

    # Sleek Stepped Data Vault Crown Collar (Z = 348..374m, tighter Rogue One silhouette!)
    vault_prof = [
        (33.4, 348.5),
        (31.8, 360.5),
        (28.5, 362.5),
        (26.8, 372.0),
        (24.8, 374.0),
    ]
    add_revolved_profile(
        bm, uv, vault_prof, segs=32, mat_idx=MAT_ARMOR, cap_bot=False, cap_top=True,
        u_tiles=8.0, v_scale=0.020, phase_rad=oct_phase, oct_flute=0.028
    )

    # External Data Vault radiator cooling fins & recessed cyan data ports
    for k in range(16):
        ang = k * (math.pi / 8.0)
        rz = Matrix.Rotation(ang, 4, "Z")
        add_beveled_box(
            bm, uv, (3.4, 1.4, 11.2), rz @ Matrix.Translation((32.4, 0.0, 354.8)),
            mat_idx=MAT_DARK, bevel_w=0.0, segs=1, uv_scale=0.04
        )
        if k % 2 == 0:
            add_beveled_box(
                bm, uv, (2.6, 6.8, 6.8), rz @ Matrix.Translation((27.8, 0.0, 367.5)),
                mat_idx=MAT_DARK, bevel_w=0.14, segs=1, uv_scale=0.04
            )
            add_beveled_box(
                bm, uv, (0.5, 4.8, 1.3), rz @ Matrix.Translation((29.0, 0.0, 368.5)),
                mat_idx=MAT_CYAN, bevel_w=0.0, segs=1
            )

    # Roof Perimeter Armored Parapet Wall & Slanted Wedge Dish-Housing Shroud (Z = 373..404m)
    parapet_prof = [
        (25.2, 373.0),
        (26.2, 373.8),
        (26.2, 377.4),
        (24.2, 377.4),
        (24.2, 374.0),
    ]
    add_revolved_profile(
        bm, uv, parapet_prof, segs=24, mat_idx=MAT_DARK, cap_bot=False, cap_top=False,
        u_tiles=8.0, v_scale=0.04, phase_rad=oct_phase
    )

    # Iconic Rogue One Slanted Brutalist Wedge Transmission Housing & Roof Control Tower!
    add_tapered_prism(
        bm, uv, (24.0, 22.0), (16.5, 16.0), 373.5, 396.5,
        Matrix.Translation((2.0, -2.0, 0.0)) @ Matrix.Rotation(math.radians(-22.0), 4, "Z"),
        mat_idx=MAT_ARMOR, bevel_w=0.42, segs=1, uv_scale=0.020
    )
    # Slanted dark-armored dish-well flanking cheek buttresses
    for side_c in (-1.0, 1.0):
        add_tapered_prism(
            bm, uv, (12.0, 4.2), (8.5, 3.0), 376.0, 405.5,
            Matrix.Translation((6.0, -4.5, 0.0)) @ Matrix.Rotation(math.radians(-26.0), 4, "Z") @ Matrix.Translation((0.0, side_c * 9.5, 0.0)),
            mat_idx=MAT_DARK, bevel_w=0.22, segs=1, uv_scale=0.03
        )
    # Control bridge visor strip on roof penthouse
    add_beveled_box(
        bm, uv, (16.2, 11.5, 2.4), Matrix.Translation((-3.5, 3.5, 386.5)) @ Matrix.Rotation(math.radians(-22.0), 4, "Z"),
        mat_idx=MAT_VIEWPORT, bevel_w=0.0, segs=1, uv_scale=0.06
    )

    # -----------------------------------------------------------------------
    # ZONE D: Giant Slanted Parabolic Transmission Dish & Twin Asymmetric Comms Masts
    # Exact summit at Z = 480.0m!
    # -----------------------------------------------------------------------
    dish_pivot = Vector((8.2, -5.8, 408.5))
    add_cylinder_between(
        bm, uv, (8.2, -13.5, 407.5), (8.2, 2.0, 407.5), 1.75, 1.75, segs=16, mat_idx=MAT_DARK
    )

    # Exterior Rogue One Dish Alignment Catwalk Bridge + Control Console Pod
    add_beveled_box(
        bm, uv, (18.5, 3.4, 1.1), Matrix.Translation((19.5, -14.8, 381.0)) @ Matrix.Rotation(math.radians(-32.0), 4, "Z"),
        mat_idx=MAT_DARK, bevel_w=0.0, segs=1, uv_scale=0.05
    )
    add_beveled_box(
        bm, uv, (5.2, 5.2, 3.8), Matrix.Translation((26.8, -19.2, 382.5)),
        mat_idx=MAT_ARMOR, bevel_w=0.18, segs=1, uv_scale=0.04
    )
    add_beveled_box(
        bm, uv, (1.5, 1.5, 1.4), Matrix.Translation((26.8, -19.2, 385.0)),
        mat_idx=MAT_CYAN, bevel_w=0.0, segs=1
    )

    # Giant Slanted Parabolic Transmission Dish (Diameter 48m, tilted skyward at 38 deg!)
    dish_rot = Matrix.Rotation(math.radians(-26.0), 4, "Z") @ Matrix.Rotation(math.radians(52.0), 4, "Y")
    dish_xf = Matrix.Translation(dish_pivot) @ dish_rot @ Matrix.Translation((0.0, 0.0, 4.8))
    add_parabolic_dish(
        bm, uv, dish_xf, radius=24.0, depth=6.6, segs=32, rings=5,
        mat_dish=MAT_DISH, mat_dark=MAT_DARK, mat_emit=MAT_CYAN, num_ribs=16, add_rear_drum=True
    )

    # PRIMARY ASYMMETRIC MASTER COMMS ANTENNA MAST (rises to EXACT Z = 480.0m!)
    m1_xy = (-12.5, 7.8)
    m1_xf = Matrix.Translation((m1_xy[0], m1_xy[1], 0.0))
    m1_base_prof = [
        (5.6, 374.0),
        (4.8, 396.0),
        (3.8, 398.5),
        (3.2, 414.0),
        (2.2, 416.5),
    ]
    add_revolved_profile(bm, uv, m1_base_prof, segs=24, mat_idx=MAT_ARMOR, xform=m1_xf, cap_bot=False, cap_top=True, u_tiles=3.0, v_scale=0.03)
    m1_spire_prof = [
        (2.05, 416.0),
        (1.65, 435.0),
        (1.95, 436.0),
        (1.25, 437.2),
        (0.92, 458.0),
        (1.15, 459.0),
        (0.62, 460.2),
        (0.32, 478.6),
    ]
    add_revolved_profile(bm, uv, m1_spire_prof, segs=24, mat_idx=MAT_DARK, xform=m1_xf, cap_bot=False, cap_top=True, u_tiles=2.0, v_scale=0.05)
    add_revolved_profile(
        bm, uv, [(0.30, 478.6), (0.68, 479.1), (0.62, 479.75), (0.04, 480.0)],
        segs=16, mat_idx=MAT_RED, xform=m1_xf, cap_bot=False, cap_top=False
    )
    for z_bar, span_b, ang_b in [(425.0, 13.0, 18.0), (440.0, 10.6, 108.0), (455.0, 8.4, 18.0), (468.0, 6.2, 108.0)]:
        r_b = Matrix.Rotation(math.radians(ang_b), 4, "Z")
        add_beveled_box(
            bm, uv, (span_b, 0.72, 0.72), m1_xf @ Matrix.Translation((0.0, 0.0, z_bar)) @ r_b,
            mat_idx=MAT_DARK, bevel_w=0.0, segs=1, uv_scale=0.08
        )
        for sgn in (-1.0, 1.0):
            add_cylinder_between(
                bm, uv,
                m1_xf @ (r_b @ Vector((sgn * span_b * 0.45, 0.0, z_bar - 2.2))),
                m1_xf @ (r_b @ Vector((sgn * span_b * 0.45, 0.0, z_bar + 2.2))),
                0.24, 0.16, segs=6, mat_idx=MAT_ARMOR
            )

    # SECONDARY ASYMMETRIC AUXILIARY COMMS MAST (rises to Z = 448.0m)
    m2_xy = (-8.5, -13.2)
    m2_xf = Matrix.Translation((m2_xy[0], m2_xy[1], 0.0))
    m2_prof = [
        (4.0, 374.0),
        (3.2, 398.0),
        (2.5, 400.0),
        (1.65, 419.0),
        (1.95, 420.0),
        (1.10, 421.2),
        (0.42, 446.6),
    ]
    add_revolved_profile(bm, uv, m2_prof, segs=24, mat_idx=MAT_DARK, xform=m2_xf, cap_bot=False, cap_top=True, u_tiles=2.0, v_scale=0.04)
    add_revolved_profile(
        bm, uv, [(0.36, 446.6), (0.65, 447.2), (0.58, 447.8), (0.04, 448.0)],
        segs=12, mat_idx=MAT_RED, xform=m2_xf, cap_bot=False, cap_top=False
    )
    add_revolved_profile(
        bm, uv, [(2.6, 405.0), (3.9, 406.0), (3.9, 409.2), (2.4, 410.2)],
        segs=24, mat_idx=MAT_ARMOR, xform=m2_xf, cap_bot=True, cap_top=True
    )
    for da in (35.0, 215.0):
        rd = Matrix.Rotation(math.radians(da), 4, "Z")
        add_cylinder_between(
            bm, uv,
            m2_xf @ (rd @ Vector((2.6, 0.0, 407.6))),
            m2_xf @ (rd @ Vector((6.0, 0.0, 407.6))),
            1.6, 1.8, segs=16, mat_idx=MAT_DISH
        )
    add_cylinder_between(bm, uv, (m1_xy[0], m1_xy[1], 396.0), (m2_xy[0], m2_xy[1], 396.0), 0.78, 0.78, segs=8, mat_idx=MAT_DARK)
    add_cylinder_between(bm, uv, (m1_xy[0], m1_xy[1], 406.0), (m2_xy[0], m2_xy[1], 406.0), 0.65, 0.65, segs=8, mat_idx=MAT_DARK)

    obj = finalize_mesh_obj("Scarif_Citadel_Tower", bm, mats, split_angle_deg=35.0)
    out_glb = os.path.join(repo_root, "assets", "env", "scarif_citadel.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 5. ASSET 2: Rogue One Scarif Coastal Comms / Sensor Relay Spire (160.0m)
# ===========================================================================

def build_scarif_coastal_spire(repo_root, imp_tex):
    clear_scene()
    MAT_ARMOR = 0
    MAT_DARK = 1
    MAT_DISH = 2
    MAT_VIEWPORT = 3
    MAT_WARM = 4
    MAT_RED = 5

    mats = [
        make_pbr_mat("Mat_Spire_Armor", imp_tex["armor_alb"], imp_tex["armor_nrm"], imp_tex["armor_orm"], nrm_strength=1.18),
        make_pbr_mat("Mat_Spire_DarkSteel", imp_tex["dark_alb"], imp_tex["dark_nrm"], imp_tex["dark_orm"], nrm_strength=1.16),
        make_pbr_mat("Mat_Spire_DishAlloy", imp_tex["dish_alb"], imp_tex["dish_nrm"], imp_tex["dish_orm"], nrm_strength=1.12),
        make_pbr_mat("Mat_Spire_SensorVisor", imp_tex["vp_alb"], None, imp_tex["vp_orm"], emi_path=imp_tex["vp_emi"], emi_str=2.0),
        make_pbr_mat("Mat_Spire_WarmSlit", base_color=(1.0, 0.78, 0.38), metallic=0.05, roughness=0.22, emi_color=(1.0, 0.70, 0.24), emi_str=2.9),
        make_pbr_mat("Mat_Spire_BeaconRed", base_color=(0.82, 0.03, 0.02), metallic=0.05, roughness=0.20, emi_color=(1.0, 0.04, 0.02), emi_str=2.8),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    oct_phase = math.pi / 8.0

    # -----------------------------------------------------------------------
    # 1. STEPPED OCTAGONAL ARMORED BUNKER BASE (Z = 0.0 .. 31.0m, Base D ~ 58m)
    # -----------------------------------------------------------------------
    bunker_prof = [
        (28.5, 0.0),
        (27.8, 3.0),
        (24.6, 13.5),
        (23.5, 14.2),
        (23.5, 16.5),
        (21.0, 17.5),
        (17.8, 27.5),
        (16.6, 28.5),
        (16.6, 31.0),
        (14.0, 31.6),
    ]
    add_revolved_profile(
        bm, uv, bunker_prof, segs=24, mat_idx=MAT_ARMOR, cap_bot=True, cap_top=True,
        u_tiles=8.0, v_scale=0.025, phase_rad=oct_phase, oct_flute=0.038
    )

    for z_c, r_c, h_c in [(13.8, 24.4, 2.4), (27.8, 17.6, 2.6)]:
        cp = [(r_c + 0.3, z_c), (r_c + 0.9, z_c + 0.4), (r_c + 0.8, z_c + h_c - 0.4), (r_c + 0.2, z_c + h_c)]
        add_revolved_profile(bm, uv, cp, segs=24, mat_idx=MAT_DARK, cap_bot=False, cap_top=False, u_tiles=8.0, v_scale=0.04, phase_rad=oct_phase, oct_flute=0.032)

    # 8 Sloped Armored Corner Buttress Piers & 4 Recessed Blast Entry Portals
    for k in range(8):
        ang = k * (math.pi / 4.0) + oct_phase
        rz = Matrix.Rotation(ang, 4, "Z")
        add_tapered_prism(
            bm, uv, (6.2, 5.4), (3.8, 3.6), 0.0, 16.0,
            rz @ Matrix.Translation((25.8, 0.0, 0.0)), mat_idx=MAT_DARK, bevel_w=0.18, segs=1, uv_scale=0.03
        )
        add_tapered_prism(
            bm, uv, (5.2, 4.4), (3.4, 3.2), 15.5, 31.5,
            rz @ Matrix.Translation((19.5, 0.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.18, segs=1, uv_scale=0.03
        )
    for k in range(4):
        ang = k * (math.pi / 2.0)
        rz = Matrix.Rotation(ang, 4, "Z")
        add_beveled_box(
            bm, uv, (3.6, 9.6, 7.6), rz @ Matrix.Translation((20.4, 0.0, 21.6)),
            mat_idx=MAT_DARK, bevel_w=0.16, segs=1, uv_scale=0.04
        )
        add_beveled_box(
            bm, uv, (0.8, 6.2, 1.4), rz @ Matrix.Translation((22.0, 0.0, 23.8)),
            mat_idx=MAT_WARM, bevel_w=0.0, segs=1
        )
        add_beveled_box(
            bm, uv, (4.8, 11.2, 1.8), rz @ Matrix.Translation((20.6, 0.0, 25.8)),
            mat_idx=MAT_ARMOR, bevel_w=0.14, segs=1, uv_scale=0.04
        )

    # -----------------------------------------------------------------------
    # 2. MULTI-TIERED TAPERING IMPERIAL LATTICE-AND-DURASTEEL PYLON SHAFT (Z = 31..114m)
    # -----------------------------------------------------------------------
    def pylon_r(z):
        t = min(1.0, max(0.0, (z - 31.0) / (114.0 - 31.0)))
        return 14.2 - 7.8 * (t ** 0.88)

    core_prof = [(pylon_r(z) * 0.64, z) for z in (31.0, 50.0, 68.0, 86.0, 114.0)]
    add_revolved_profile(
        bm, uv, core_prof, segs=24, mat_idx=MAT_ARMOR, cap_bot=False, cap_top=True,
        u_tiles=6.0, v_scale=0.025, phase_rad=oct_phase, oct_flute=0.04
    )

    leg_angles = [math.radians(45.0 + 90.0 * k) for k in range(4)]
    leg_z_tiers = [30.0, 48.0, 65.0, 80.0, 97.0, 114.0]
    for ang in leg_angles:
        rz = Matrix.Rotation(ang, 4, "Z")
        for ti in range(len(leg_z_tiers) - 1):
            z0, z1 = leg_z_tiers[ti], leg_z_tiers[ti + 1]
            r0, r1 = pylon_r(z0), pylon_r(z1)
            p0 = rz @ Vector((r0, 0.0, z0))
            p1 = rz @ Vector((r1, 0.0, z1))
            w0 = 2.45 - 0.25 * ti
            w1 = 2.20 - 0.25 * ti
            add_cylinder_between(bm, uv, p0, p1, w0 * 0.72, w1 * 0.72, segs=6, mat_idx=MAT_ARMOR)
            tilt = -math.atan2(r1 - r0, z1 - z0)
            xf_f = rz @ Matrix.Translation((0.5 * (r0 + r1) + 0.9, 0.0, 0.5 * (z0 + z1))) @ Matrix.Rotation(tilt, 4, "Y")
            add_beveled_box(
                bm, uv, (1.6, 2.8 - 0.22 * ti, (z1 - z0) * 0.88), xf_f,
                mat_idx=MAT_DARK if ti % 2 == 1 else MAT_ARMOR, bevel_w=0.0, segs=1, uv_scale=0.035
            )

    # Open Dark-Gunmetal X-Braced Structural Lattice Trusses spanning all 4 faces!
    lattice_bays = [(32.0, 47.0), (48.0, 64.0), (80.0, 96.0), (97.0, 112.0)]
    for za, zb in lattice_bays:
        ra, rb = pylon_r(za), pylon_r(zb)
        for z_t, r_t in [(za, ra), (zb, rb)]:
            rp = [(r_t * 0.70, z_t - 0.9), (r_t + 0.55, z_t - 0.6), (r_t + 0.55, z_t + 0.6), (r_t * 0.70, z_t + 0.9)]
            add_revolved_profile(bm, uv, rp, segs=24, mat_idx=MAT_DARK, cap_bot=False, cap_top=False, u_tiles=6.0, v_scale=0.04)

        for k in range(4):
            a0 = leg_angles[k]
            a1 = leg_angles[(k + 1) % 4]
            p00 = Vector((ra * math.cos(a0), ra * math.sin(a0), za))
            p10 = Vector((ra * math.cos(a1), ra * math.sin(a1), za))
            p01 = Vector((rb * math.cos(a0), rb * math.sin(a0), zb))
            p11 = Vector((rb * math.cos(a1), rb * math.sin(a1), zb))
            add_cylinder_between(bm, uv, p00, p11, 0.52, 0.46, segs=6, mat_idx=MAT_DARK)
            add_cylinder_between(bm, uv, p10, p01, 0.52, 0.46, segs=6, mat_idx=MAT_DARK)
            pm0 = 0.5 * (p00 + p01)
            pm1 = 0.5 * (p10 + p11)
            add_cylinder_between(bm, uv, pm0, pm1, 0.40, 0.40, segs=6, mat_idx=MAT_DARK)

    # Vertical Radiator Cooling Fin Arrays protruding along the 4 cardinal shaft faces
    for k in range(4):
        ang = k * (math.pi / 2.0)
        rz = Matrix.Rotation(ang, 4, "Z")
        for (z_lo, z_hi) in [(34.0, 62.0), (82.0, 108.0)]:
            zm = 0.5 * (z_lo + z_hi)
            rm = pylon_r(zm)
            tilt = -math.atan2(pylon_r(z_hi) - pylon_r(z_lo), z_hi - z_lo)
            for dy_fin in (-2.4, -0.8, 0.8, 2.4):
                xf_fin = rz @ Matrix.Translation((rm * 0.80, dy_fin, zm)) @ Matrix.Rotation(tilt, 4, "Y")
                add_beveled_box(
                    bm, uv, (3.2, 0.36, (z_hi - z_lo) * 0.92), xf_fin,
                    mat_idx=MAT_DARK, bevel_w=0.0, segs=1, uv_scale=0.05
                )
            xf_lit = rz @ Matrix.Translation((rm * 0.66, 0.0, zm)) @ Matrix.Rotation(tilt, 4, "Y")
            add_beveled_box(bm, uv, (0.4, 0.55, (z_hi - z_lo) * 0.65), xf_lit, mat_idx=MAT_WARM, bevel_w=0.0, segs=1)

    # -----------------------------------------------------------------------
    # 3. CANTILEVERED MID-DECK SENSOR BALCONY RING (Z = 64.0 .. 80.0m)
    # -----------------------------------------------------------------------
    for k in range(8):
        ang = k * (math.pi / 4.0) + oct_phase
        rz = Matrix.Rotation(ang, 4, "Z")
        p0 = rz @ Vector((8.2, 0.0, 58.0))
        p1 = rz @ Vector((16.0, 0.0, 66.2))
        add_cylinder_between(bm, uv, p0, p1, 0.72, 0.56, segs=6, mat_idx=MAT_DARK)

    mid_deck_prof = [
        (10.0, 64.2),
        (16.6, 66.0),
        (17.4, 67.0),
        (17.4, 69.2),
        (14.8, 69.6),
    ]
    add_revolved_profile(
        bm, uv, mid_deck_prof, segs=24, mat_idx=MAT_ARMOR, cap_bot=True, cap_top=True,
        u_tiles=8.0, v_scale=0.03, phase_rad=oct_phase, oct_flute=0.02
    )
    add_revolved_profile(
        bm, uv, [(14.6, 69.4), (14.4, 73.2)], segs=24, mat_idx=MAT_VIEWPORT, cap_bot=False, cap_top=False, u_tiles=6.0, v_scale=0.16
    )
    for k in range(16):
        ang = k * (math.pi / 8.0)
        rz = Matrix.Rotation(ang, 4, "Z")
        add_beveled_box(
            bm, uv, (1.2, 0.65, 4.0), rz @ Matrix.Translation((15.0, 0.0, 71.3)),
            mat_idx=MAT_DARK, bevel_w=0.0, segs=1, uv_scale=0.06
        )
    mid_top_prof = [
        (14.5, 73.1),
        (17.6, 73.8),
        (17.6, 76.4),
        (15.2, 78.2),
        (11.4, 79.8),
    ]
    add_revolved_profile(
        bm, uv, mid_top_prof, segs=24, mat_idx=MAT_ARMOR, cap_bot=False, cap_top=True,
        u_tiles=8.0, v_scale=0.03, phase_rad=oct_phase, oct_flute=0.02
    )

    add_revolved_profile(
        bm, uv, [(17.0, 68.5), (19.0, 68.7), (19.0, 69.3), (17.0, 69.3)],
        segs=24, mat_idx=MAT_DARK, cap_bot=False, cap_top=True
    )
    add_revolved_profile(
        bm, uv, [(18.6, 70.6), (18.9, 70.75), (18.6, 70.9), (18.4, 70.75)],
        segs=24, mat_idx=MAT_DARK, cap_bot=False, cap_top=False
    )
    for k in range(16):
        ang = k * (math.pi / 8.0)
        rz = Matrix.Rotation(ang, 4, "Z")
        add_cylinder_between(
            bm, uv, rz @ Vector((18.65, 0.0, 69.2)), rz @ Vector((18.65, 0.0, 70.9)),
            0.12, 0.10, segs=6, mat_idx=MAT_DARK
        )
    for k in range(4):
        ang = k * (math.pi / 2.0) + math.pi / 4.0
        rz = Matrix.Rotation(ang, 4, "Z")
        add_beveled_box(
            bm, uv, (2.8, 2.4, 3.0), rz @ Matrix.Translation((18.2, 0.0, 75.0)),
            mat_idx=MAT_DARK, bevel_w=0.10, segs=1, uv_scale=0.05
        )
        add_revolved_profile(
            bm, uv, [(0.04, 76.5), (0.68, 77.0), (0.68, 77.9), (0.04, 78.3)],
            segs=12, mat_idx=MAT_RED, xform=rz @ Matrix.Translation((19.0, 0.0, 0.0)), cap_bot=False, cap_top=False
        )

    # -----------------------------------------------------------------------
    # 4. UPPER RELAY HEAD, 3 RADAR / COMMS DISH ARRAYS & DUAL CROWN NEEDLES (Z = 112..160m)
    # -----------------------------------------------------------------------
    head_prof = [
        (6.4, 112.0),
        (9.6, 114.2),
        (9.8, 121.5),
        (11.4, 122.6),
        (11.4, 125.6),
        (8.8, 128.0),
        (7.2, 128.6),
    ]
    add_revolved_profile(
        bm, uv, head_prof, segs=24, mat_idx=MAT_ARMOR, cap_bot=True, cap_top=True,
        u_tiles=6.0, v_scale=0.035, phase_rad=oct_phase, oct_flute=0.035
    )
    add_revolved_profile(
        bm, uv, [(9.9, 117.0), (9.9, 119.5)], segs=24, mat_idx=MAT_VIEWPORT, cap_bot=False, cap_top=False, u_tiles=4.0, v_scale=0.18
    )

    # Asymmetric Cantilevered Side Sensor Wing Boom + Blade Antenna
    add_tapered_prism(
        bm, uv, (8.5, 4.2), (14.8, 2.6), 115.0, 123.8,
        Matrix.Translation((-10.5, 0.0, 0.0)), mat_idx=MAT_DARK, bevel_w=0.16, segs=1, uv_scale=0.04
    )
    add_beveled_box(
        bm, uv, (2.2, 6.4, 12.2), Matrix.Translation((-17.4, 0.0, 120.2)),
        mat_idx=MAT_ARMOR, bevel_w=0.14, segs=1, uv_scale=0.04
    )
    add_cylinder_between(bm, uv, (-17.4, 0.0, 126.2), (-17.4, 0.0, 134.5), 0.24, 0.10, segs=8, mat_idx=MAT_DARK)
    add_revolved_profile(
        bm, uv, [(0.04, 134.3), (0.48, 134.7), (0.44, 135.4), (0.04, 135.7)],
        segs=12, mat_idx=MAT_RED, xform=Matrix.Translation((-17.4, 0.0, 0.0)), cap_bot=False, cap_top=False
    )

    # 3 Parabolic Radar / Comms Dish Arrays on articulated gimbal brackets!
    dish_specs = [
        ((9.6, -5.2, 122.0), -28.0, 62.0, 6.5, 1.85, 24, 8),
        ((6.8, 8.8, 118.5), 52.0, 68.0, 4.3, 1.25, 24, 6),
        ((-5.2, -9.2, 117.5), -118.0, 65.0, 3.8, 1.15, 24, 6),
    ]
    for mpos, yaw_d, tilt_d, drad, ddep, dsegs, nribs in dish_specs:
        v_mp = Vector(mpos)
        add_cylinder_between(bm, uv, (0.0, 0.0, v_mp.z - 1.5), v_mp, 1.1, 0.85, segs=8, mat_idx=MAT_DARK)
        dxf = (
            Matrix.Translation(v_mp)
            @ Matrix.Rotation(math.radians(yaw_d), 4, "Z")
            @ Matrix.Rotation(math.radians(tilt_d), 4, "Y")
            @ Matrix.Translation((0.0, 0.0, 1.8))
        )
        add_parabolic_dish(
            bm, uv, dxf, radius=drad, depth=ddep, segs=dsegs, rings=3,
            mat_dish=MAT_DISH, mat_dark=MAT_DARK, mat_emit=None, num_ribs=nribs, add_rear_drum=True
        )

    # DUAL CROWN ANTENNA NEEDLES (Primary reaches EXACT Z = 160.0m, Secondary reaches Z = 148.0m)
    n1_xf = Matrix.Translation((-2.4, 1.8, 0.0))
    n1_prof = [
        (2.1, 128.0),
        (1.65, 134.0),
        (1.90, 134.8),
        (1.15, 135.6),
        (0.75, 147.0),
        (0.95, 147.6),
        (0.48, 148.2),
        (0.22, 159.0),
    ]
    add_revolved_profile(bm, uv, n1_prof, segs=24, mat_idx=MAT_DARK, xform=n1_xf, cap_bot=False, cap_top=True)
    add_revolved_profile(
        bm, uv, [(0.20, 159.0), (0.48, 159.35), (0.44, 159.82), (0.04, 160.0)],
        segs=12, mat_idx=MAT_RED, xform=n1_xf, cap_bot=False, cap_top=False
    )
    for z_c, sp_c, ang_c in [(138.5, 6.2, 15.0), (145.5, 4.8, 105.0), (152.5, 3.6, 15.0)]:
        rb = Matrix.Rotation(math.radians(ang_c), 4, "Z")
        add_beveled_box(
            bm, uv, (sp_c, 0.42, 0.42), n1_xf @ Matrix.Translation((0.0, 0.0, z_c)) @ rb,
            mat_idx=MAT_DARK, bevel_w=0.0, segs=1, uv_scale=0.10
        )

    n2_xf = Matrix.Translation((3.1, -2.0, 0.0))
    n2_prof = [
        (1.65, 128.0),
        (1.25, 133.0),
        (0.88, 140.0),
        (1.05, 140.6),
        (0.55, 141.2),
        (0.20, 147.2),
    ]
    add_revolved_profile(bm, uv, n2_prof, segs=24, mat_idx=MAT_ARMOR, xform=n2_xf, cap_bot=False, cap_top=True)
    add_revolved_profile(
        bm, uv, [(0.18, 147.2), (0.42, 147.55), (0.38, 147.88), (0.04, 148.0)],
        segs=12, mat_idx=MAT_RED, xform=n2_xf, cap_bot=False, cap_top=False
    )
    add_cylinder_between(bm, uv, (-2.4, 1.8, 134.5), (3.1, -2.0, 134.5), 0.34, 0.34, segs=6, mat_idx=MAT_DARK)

    obj = finalize_mesh_obj("Scarif_Coastal_Spire", bm, mats, split_angle_deg=35.0)
    out_glb = os.path.join(repo_root, "assets", "env", "scarif_coastal_spire.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 6. ASSET 3: AAA Tropical Coconut Palm & Jungle Canopy Grove (~24m x 18m)
# ===========================================================================

def _eval_palm_spine(base_xy, height, lean_deg, azim_rad, t):
    """
    Smooth natural coastal coconut palm curve:
    Leans gracefully outward at lean_deg near mid-trunk, then curves gently skyward at crown!
    t in [0, 1] maps from Z = -0.45m (buried sandy root flare) to crown top at height.
    """
    z = -0.45 + (height + 0.45) * t
    lean_rad = math.radians(lean_deg)
    # Organic wind-swept sweep: fastest bend in lower-mid, slight phototropic upright turn at top
    horiz = height * math.sin(lean_rad) * (0.62 * (t ** 1.35) + 0.38 * math.sin(t * math.pi * 0.68))
    ca, sa = math.cos(azim_rad), math.sin(azim_rad)
    return Vector((base_xy[0] + ca * horiz, base_xy[1] + sa * horiz, z))


def _add_coconut_palm_trunk(bm, uv, base_xy, height, lean_deg, azim_rad, r_base, r_top, mat_bark, rng):
    """
    Build a ribbed/ringed fibrous curved coconut palm trunk (14 radial segs, 28 height rings)
    with flared root buttress, authentic 3D sawtooth leaf-scar rings, fibrous crownshaft collar,
    and a tucked cluster of 6 sculpted ovoid coconuts!
    Returns (crown_pos, crown_tangent).
    """
    rad_segs = 14
    n_rings = 28
    ring_verts = []

    pts = [_eval_palm_spine(base_xy, height, lean_deg, azim_rad, float(i) / float(n_rings - 1)) for i in range(n_rings)]
    tangs = []
    for i in range(n_rings):
        if i == 0:
            d = pts[1] - pts[0]
        elif i == n_rings - 1:
            d = pts[-1] - pts[-2]
        else:
            d = pts[i + 1] - pts[i - 1]
        tangs.append(d.normalized())

    prev_x = Vector((math.cos(azim_rad), math.sin(azim_rad), 0.0))
    for i in range(n_rings):
        t = float(i) / float(n_rings - 1)
        p = pts[i]
        tz = tangs[i]
        tx = (prev_x - tz * prev_x.dot(tz)).normalized()
        ty = tz.cross(tx).normalized()
        prev_x = tx

        # Base root flare + tapering trunk + authentic coconut leaf-scar sawtooth ring ridges!
        flare = 1.0 + 0.42 * math.exp(-t * 14.0)
        # Alternate slightly proud lip & recessed scar notch every 2 rings
        scar_wave = 1.0 + (0.055 if (i % 2 == 1 and 1 < i < n_rings - 2) else -0.025)
        # Crown swell right beneath frond bases
        crown_swell = 1.0 + 0.24 * math.exp(-((1.0 - t) * 16.0) ** 2)
        r = (r_base * (1.0 - t) + r_top * t) * flare * scar_wave * crown_swell

        rv = []
        for s in range(rad_segs):
            a = 2.0 * math.pi * s / float(rad_segs)
            # Subtle root buttress fluting near ground
            root_lobe = 1.0 + 0.14 * math.exp(-t * 10.0) * math.cos(5.0 * a + azim_rad)
            rr = r * root_lobe
            vpos = p + (tx * math.cos(a) + ty * math.sin(a)) * rr
            rv.append(bm.verts.new(vpos))
        ring_verts.append(rv)

    # Map trunk bark cleanly to left 70% of bark atlas (u in [0.02 .. 0.70])
    for i in range(n_rings - 1):
        v0 = float(i) / float(n_rings - 1) * (height * 0.26)
        v1 = float(i + 1) / float(n_rings - 1) * (height * 0.26)
        for s in range(rad_segs):
            s1 = (s + 1) % rad_segs
            u0 = 0.02 + 0.68 * (float(s) / float(rad_segs))
            u1 = 0.02 + 0.68 * (float(s + 1) / float(rad_segs))
            f = bm.faces.new((ring_verts[i][s], ring_verts[i][s1], ring_verts[i + 1][s1], ring_verts[i + 1][s]))
            f.material_index = mat_bark
            f.smooth = True
            f.loops[0][uv].uv = (u0, v0)
            f.loops[1][uv].uv = (u1, v0)
            f.loops[2][uv].uv = (u1, v1)
            f.loops[3][uv].uv = (u0, v1)

    bm.faces.new(list(reversed(ring_verts[0]))).material_index = mat_bark
    bm.faces.new(ring_verts[-1]).material_index = mat_bark

    # Cluster of 7 sculpted ovoid coconuts tucked directly under the frond crown!
    crown_p = pts[-1]
    crown_t = tangs[-1]
    cx = (prev_x - crown_t * prev_x.dot(crown_t)).normalized()
    cy = crown_t.cross(cx).normalized()
    for ci in range(7):
        ca = (2.0 * math.pi * ci / 7.0) + rng.uniform(-0.18, 0.18)
        c_rad = r_top * rng.uniform(1.45, 1.95)
        c_drop = rng.uniform(0.32, 0.68)
        c_center = crown_p - crown_t * c_drop + (cx * math.cos(ca) + cy * math.sin(ca)) * c_rad
        rx_c = rng.uniform(0.17, 0.22)
        rz_c = rx_c * rng.uniform(1.18, 1.34)
        c_rot = Matrix.Rotation(ca, 4, "Z") @ Matrix.Rotation(rng.uniform(-0.35, 0.35), 4, "Y")
        c_xf = Matrix.Translation(c_center) @ c_rot
        c_rings = []
        lat_specs = [(-1.0, 0.02), (-0.55, 0.82), (0.05, 1.0), (0.62, 0.78), (1.0, 0.02)]
        for zl, rl in lat_specs:
            cr = []
            for s in range(8):
                a = 2.0 * math.pi * s / 8.0
                cr.append(bm.verts.new(c_xf @ Vector((rx_c * rl * math.cos(a), rx_c * rl * math.sin(a), rz_c * zl))))
            c_rings.append(cr)
        for li in range(len(c_rings) - 1):
            for s in range(8):
                s1 = (s + 1) % 8
                f = bm.faces.new((c_rings[li][s], c_rings[li][s1], c_rings[li + 1][s1], c_rings[li + 1][s]))
                f.material_index = mat_bark
                f.smooth = True
                u0 = 0.76 + 0.22 * (float(s) / 8.0)
                u1 = 0.76 + 0.22 * (float(s + 1) / 8.0)
                v0 = float(li) / 4.0
                v1 = float(li + 1) / 4.0
                f.loops[0][uv].uv = (u0, v0)
                f.loops[1][uv].uv = (u1, v0)
                f.loops[2][uv].uv = (u1, v1)
                f.loops[3][uv].uv = (u0, v1)

    return crown_p, crown_t


def _add_sculpted_palm_frond(
    bm,
    uv,
    crown_pos,
    azim_rad,
    length,
    rise_ang_deg,
    droop_amount,
    max_leaf_len,
    mat_frond,
    rng,
    n_pairs=13,
):
    """
    Build a high-craft 3D pinnate coconut palm frond:
      - Curved V-ridged woody central rachis stem (9 segments)
      - 2 * n_pairs (= 26) individual sculpted pointed 3D pinnate leaflet blades emerging from both
        sides of the rachis, sweeping forward, arching outward, and drooping naturally with a
        3D central midrib crease so tropical sky shines between individual feathery leaflets!
    """
    ca, sa = math.cos(azim_rad), math.sin(azim_rad)
    fwd_h = Vector((ca, sa, 0.0))
    side_h = Vector((-sa, ca, 0.0))
    up_v = Vector((0.0, 0.0, 1.0))

    rise_s = math.tan(math.radians(rise_ang_deg))
    lateral_curve = rng.uniform(-0.35, 0.35)
    roll_twist = rng.uniform(-0.18, 0.18)

    def eval_rachis(u):
        # Natural botanical palm frond arch: lifts upward cleanly from crown then curves & droops gracefully
        dist = u * length
        z_off = dist * rise_s * (1.0 - 0.55 * u) - droop_amount * (u ** 2.05)
        lat = lateral_curve * (u ** 1.8)
        return crown_pos + fwd_h * dist + side_h * lat + up_v * z_off

    # 1. Curved V-ridged central rachis stem (9 segs along length -> 36 tris)
    n_rseg = 9
    r_pts = [eval_rachis(float(i) / float(n_rseg)) for i in range(n_rseg + 1)]
    r_rows = []
    for i in range(n_rseg + 1):
        u = float(i) / float(n_rseg)
        p = r_pts[i]
        t_vec = (r_pts[min(n_rseg, i + 1)] - r_pts[max(0, i - 1)]).normalized()
        s_vec = t_vec.cross(up_v)
        if s_vec.length < 1e-4:
            s_vec = side_h
        else:
            s_vec.normalize()
        n_vec = s_vec.cross(t_vec).normalized()
        hw = 0.075 * (1.0 - 0.80 * u) + 0.012
        hh = 0.055 * (1.0 - 0.78 * u) + 0.008
        v_l = bm.verts.new(p - s_vec * hw - n_vec * hh * 0.4)
        v_c = bm.verts.new(p + n_vec * hh)
        v_r = bm.verts.new(p + s_vec * hw - n_vec * hh * 0.4)
        r_rows.append((v_l, v_c, v_r))

    for i in range(n_rseg):
        v0 = float(i) / float(n_rseg)
        v1 = float(i + 1) / float(n_rseg)
        l0, c0, rg0 = r_rows[i]
        l1, c1, rg1 = r_rows[i + 1]
        for q, ua, ub in [((l0, c0, c1, l1), 0.02, 0.09), ((c0, rg0, rg1, c1), 0.09, 0.16)]:
            f = bm.faces.new(q)
            f.material_index = mat_frond
            f.smooth = True
            f.loops[0][uv].uv = (ua, v0)
            f.loops[1][uv].uv = (ub, v0)
            f.loops[2][uv].uv = (ub, v1)
            f.loops[3][uv].uv = (ua, v1)

    # 2. Individual Sculpted 3D Pinnate Leaflets along both sides of the rachis (u in 0.14 .. 0.98)
    for pi in range(n_pairs):
        u_frac = float(pi) / float(max(1, n_pairs - 1))
        u_pos = 0.14 + 0.83 * u_frac
        p_root = eval_rachis(u_pos)
        t_vec = (eval_rachis(min(1.0, u_pos + 0.03)) - eval_rachis(max(0.0, u_pos - 0.03))).normalized()
        s_vec = t_vec.cross(up_v)
        if s_vec.length < 1e-4:
            s_vec = side_h
        else:
            s_vec.normalize()
        n_vec = s_vec.cross(t_vec).normalized()

        # Botanical leaflet length & width envelope along frond
        env = math.sin(max(0.05, u_frac ** 0.72) * math.pi)
        llen_base = max_leaf_len * (0.28 + 0.76 * env)
        lw_base = (0.115 + 0.065 * env) * (length / 4.6)
        # Forward sweep angle increases smoothly toward frond tip
        fwd_sweep = 0.28 + 0.62 * (u_frac ** 1.25)

        for side_s in (-1.0, 1.0):
            llen = llen_base * rng.uniform(0.90, 1.10)
            lw = lw_base * rng.uniform(0.92, 1.08)
            # Leaflet launches slightly upward in a crisp V-dihedral, then arches & droops downward!
            out_dir = (s_vec * side_s * (1.0 - 0.35 * fwd_sweep) + t_vec * fwd_sweep).normalized()
            v_lift = (0.26 + 0.18 * (1.0 - u_frac) + side_s * roll_twist) * rng.uniform(0.85, 1.15)
            leaf_droop = llen * rng.uniform(0.42, 0.68) * (0.75 + 0.45 * u_frac)

            # Width axis along rachis direction
            w_dir = (t_vec * 0.88 - s_vec * side_s * 0.25).normalized()

            # 6-vertex 5-triangle 3D creased arching lance leaflet!
            b0 = bm.verts.new(p_root - w_dir * (lw * 0.48))
            b1 = bm.verts.new(p_root + w_dir * (lw * 0.48))

            p_mid = p_root + out_dir * (llen * 0.52) + n_vec * (llen * v_lift * 0.32) - up_v * (leaf_droop * 0.26)
            mid_hw = lw * 0.68
            # Raised 3D central midrib fold gives natural volume & specular highlight catch!
            m0 = bm.verts.new(p_mid - w_dir * mid_hw - up_v * (lw * 0.22))
            mc = bm.verts.new(p_mid + n_vec * (lw * 0.22))
            m1 = bm.verts.new(p_mid + w_dir * mid_hw - up_v * (lw * 0.22))

            p_tip = p_root + out_dir * llen - up_v * leaf_droop + n_vec * (llen * v_lift * 0.08)
            vt = bm.verts.new(p_tip)

            # Map leaflet UVs cleanly onto leaflet blade region (u in [0.22..0.96], center vein at 0.59)
            # Shift base V slightly with u_frac so older inner vs sunlit outer leaflets show natural color depth
            v_b = 0.05 + 0.25 * u_frac
            v_m = min(0.92, v_b + 0.42)
            v_t = 0.98
            tris = [
                ((b0, m0, mc), ((0.30, v_b), (0.22, v_m), (0.59, v_m))),
                ((b0, mc, b1), ((0.30, v_b), (0.59, v_m), (0.88, v_b))),
                ((b1, mc, m1), ((0.88, v_b), (0.59, v_m), (0.96, v_m))),
                ((m0, vt, mc), ((0.22, v_m), (0.59, v_t), (0.59, v_m))),
                ((mc, vt, m1), ((0.59, v_m), (0.59, v_t), (0.96, v_m))),
            ]
            for verts_t, uvs_t in tris:
                f = bm.faces.new(verts_t)
                f.material_index = mat_frond
                f.smooth = True
                for li in range(3):
                    f.loops[li][uv].uv = uvs_t[li]


def _add_tropical_fern_rosette(bm, uv, center_xy, z_root, scale, n_fronds, mat_shrub, rng):
    """
    Build a lush multi-tiered broad-leaf tropical fern / bird-of-paradise rosette rooted at
    z_root (-0.50m) arching cleanly up to ~1.8..3.2m (strictly clamped >= z_root so Y_min = -0.50m).
    """
    for fi in range(n_fronds):
        tier = 0 if fi < (n_fronds * 0.52) else 1
        az = (2.0 * math.pi * fi / float(n_fronds)) + rng.uniform(-0.22, 0.22)
        ca, sa = math.cos(az), math.sin(az)
        side = Vector((-sa, ca, 0.0))
        up = Vector((0.0, 0.0, 1.0))

        flen = scale * (rng.uniform(2.05, 2.85) if tier == 0 else rng.uniform(1.65, 2.35))
        f_rise = (0.98 if tier == 0 else 1.55) * rng.uniform(0.88, 1.14)
        f_droop = (1.18 if tier == 0 else 0.72) * rng.uniform(0.88, 1.14)
        max_hw = flen * (0.24 if tier == 0 else 0.21) * rng.uniform(0.88, 1.14)

        segs = 5
        rows = []
        for si in range(segs + 1):
            u = float(si) / float(segs)
            r = u * flen
            z_raw = z_root + 0.15 + r * f_rise * (1.0 - 0.34 * u) - f_droop * (u ** 2.05) * scale * 0.58
            z = max(z_root + 0.05 * u, min(3.25, z_raw))
            w_env = math.sin(max(0.04, u ** 0.68) * math.pi)
            hw = max_hw * (0.14 + 0.90 * w_env)
            vd = hw * 0.32
            pc = Vector((center_xy[0] + ca * r, center_xy[1] + sa * r, z))
            if si == segs:
                vt = bm.verts.new(Vector((pc.x, pc.y, max(z_root + 0.08, pc.z))))
                rows.append((vt, vt, vt))
            else:
                zl = max(z_root, pc.z + vd * 0.32)
                zm = max(z_root, pc.z - vd * 0.45)
                zr = max(z_root, pc.z + vd * 0.32)
                vl = bm.verts.new(Vector((pc.x - side.x * hw, pc.y - side.y * hw, zl)))
                vm = bm.verts.new(Vector((pc.x, pc.y, zm)))
                vr = bm.verts.new(Vector((pc.x + side.x * hw, pc.y + side.y * hw, zr)))
                rows.append((vl, vm, vr))

        for si in range(segs):
            v0 = float(si) / float(segs)
            v1 = float(si + 1) / float(segs)
            l0, m0, r0 = rows[si]
            l1, m1, r1 = rows[si + 1]
            if si == segs - 1:
                for verts_t, uvs_t in [
                    ((l0, m0, m1), ((0.06, v0), (0.50, v0), (0.50, 0.98))),
                    ((m0, r0, m1), ((0.50, v0), (0.94, v0), (0.50, 0.98))),
                ]:
                    f = bm.faces.new(verts_t)
                    f.material_index = mat_shrub
                    f.smooth = True
                    for k in range(3):
                        f.loops[k][uv].uv = uvs_t[k]
            else:
                for verts_q, uvs_q in [
                    ((l0, m0, m1, l1), ((0.06, v0), (0.50, v0), (0.50, v1), (0.06, v1))),
                    ((m0, r0, r1, m1), ((0.50, v0), (0.94, v0), (0.94, v1), (0.50, v1))),
                ]:
                    f = bm.faces.new(verts_q)
                    f.material_index = mat_shrub
                    f.smooth = True
                    for k in range(4):
                        f.loops[k][uv].uv = uvs_q[k]


def _add_coastal_shrub_mound(bm, uv, center_xy, z_root, radius_xy, height_max, n_leaves, mat_shrub, rng):
    """
    Build a dense organic tropical coastal shrub mound (ZERO spheres/balls!) composed of
    overlapping sculpted broad curved tropical leaves fanning outward across multiple elevation tiers
    from z_root (-0.50m) up to height_max (~2.2..3.2m), clamped cleanly >= z_root.
    """
    for li in range(n_leaves):
        t_h = float(li) / float(max(1, n_leaves - 1))
        az = li * 2.39996 + rng.uniform(-0.25, 0.25)
        r_off = radius_xy * math.sqrt(max(0.02, 1.0 - 0.68 * t_h)) * rng.uniform(0.22, 0.78)
        z_start = max(z_root, z_root + (height_max * 0.64) * (t_h ** 0.80))
        ox = center_xy[0] + math.cos(az) * r_off
        oy = center_xy[1] + math.sin(az) * r_off

        ca, sa = math.cos(az), math.sin(az)
        fwd = Vector((ca, sa, 0.0))
        side = Vector((-sa, ca, 0.0))

        llen = radius_xy * rng.uniform(0.55, 0.90) * (1.14 - 0.30 * t_h)
        lhw = llen * rng.uniform(0.30, 0.44)
        pitch = rng.uniform(0.35, 0.98) + 0.55 * t_h
        droop = llen * rng.uniform(0.22, 0.46) * (1.10 - 0.42 * t_h)

        p0 = Vector((ox, oy, z_start))
        zm_v = max(z_root + 0.12, min(3.22, z_start + llen * pitch * 0.48 - droop * 0.18))
        zt_v = max(z_root + 0.06, min(3.24, z_start + llen * pitch * 0.62 - droop))
        pm = Vector((ox + fwd.x * (llen * 0.52), oy + fwd.y * (llen * 0.52), zm_v))
        pt = Vector((ox + fwd.x * llen, oy + fwd.y * llen, zt_v))

        v0 = bm.verts.new(p0)
        vl = bm.verts.new(Vector((pm.x - side.x * lhw, pm.y - side.y * lhw, max(z_root, pm.z + lhw * 0.16))))
        vc = bm.verts.new(Vector((pm.x, pm.y, max(z_root, pm.z - lhw * 0.22))))
        vr = bm.verts.new(Vector((pm.x + side.x * lhw, pm.y + side.y * lhw, max(z_root, pm.z + lhw * 0.16))))
        vt = bm.verts.new(pt)

        tris = [
            ((v0, vl, vc), ((0.50, 0.04), (0.08, 0.52), (0.50, 0.52))),
            ((v0, vc, vr), ((0.50, 0.04), (0.50, 0.52), (0.92, 0.52))),
            ((vl, vt, vc), ((0.08, 0.52), (0.50, 0.98), (0.50, 0.52))),
            ((vc, vt, vr), ((0.50, 0.52), (0.50, 0.98), (0.92, 0.52))),
        ]
        for verts_t, uvs_t in tris:
            f = bm.faces.new(verts_t)
            f.material_index = mat_shrub
            f.smooth = True
            for k in range(3):
                f.loops[k][uv].uv = uvs_t[k]


def build_scarif_palm_cluster(repo_root, fol_tex):
    clear_scene()
    MAT_BARK = 0
    MAT_FRONDS = 1
    MAT_SHRUBS = 2

    mats = [
        make_pbr_mat("Mat_Palm_Bark", fol_tex["bark_alb"], fol_tex["bark_nrm"], fol_tex["bark_orm"], nrm_strength=1.22, double_sided=False),
        make_pbr_mat("Mat_Palm_Fronds", fol_tex["frond_alb"], fol_tex["frond_nrm"], fol_tex["frond_orm"], nrm_strength=1.08, double_sided=True),
        make_pbr_mat("Mat_Tropical_Shrubs", fol_tex["shrub_alb"], fol_tex["shrub_nrm"], fol_tex["shrub_orm"], nrm_strength=1.15, double_sided=True),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    rng = random.Random(20260323)

    # -----------------------------------------------------------------------
    # 1. FIVE VARIED-HEIGHT GRACEFULLY ARCHING COCONUT PALMS (10.2m .. 16.0m trunks -> ~18.2m canopy)
    # Leaning outward at realistic coastal angles (10..22 deg), overall cluster span ~24m wide!
    # -----------------------------------------------------------------------
    palm_specs = [
        # (base_xy, trunk_height, lean_deg, azim_deg, r_base, r_top, n_fronds, frond_scale)
        ((0.4, -0.3), 15.6, 11.0, 32.0, 0.43, 0.20, 14, 1.12),
        ((-3.4, 2.2), 14.0, 20.5, 146.0, 0.39, 0.18, 13, 1.06),
        ((3.5, 2.0), 13.0, 17.5, -28.0, 0.37, 0.17, 13, 1.04),
        ((-2.5, -3.2), 11.4, 22.0, -138.0, 0.35, 0.16, 12, 1.00),
        ((2.8, -2.8), 10.0, 16.5, -68.0, 0.32, 0.15, 12, 0.94),
    ]

    for bxy, th, ldeg, az_deg, rb, rt, n_fronds, fscale in palm_specs:
        az_rad = math.radians(az_deg)
        crown_p, _ = _add_coconut_palm_trunk(bm, uv, bxy, th, ldeg, az_rad, rb, rt, MAT_BARK, rng)

        n_low = 5
        n_mid = 5
        n_top = max(2, n_fronds - n_low - n_mid)
        tier_specs = [
            (n_low, 0.0, 5.05 * fscale, 15.0, 2.85 * fscale, 1.26 * fscale, 14),
            (n_mid, 0.38, 4.70 * fscale, 34.0, 2.20 * fscale, 1.18 * fscale, 13),
            (n_top, 0.72, 3.25 * fscale, 56.0, 1.15 * fscale, 0.94 * fscale, 11),
        ]
        for cnt, phase, flen_b, rise_b, droop_b, mll_b, npairs in tier_specs:
            for fi in range(cnt):
                faz = (2.0 * math.pi * fi / float(cnt)) + phase + az_rad + rng.uniform(-0.18, 0.18)
                flen = flen_b * rng.uniform(0.90, 1.10)
                rise = rise_b + rng.uniform(-5.0, 5.0)
                droop = droop_b * rng.uniform(0.88, 1.16)
                mll = mll_b * rng.uniform(0.92, 1.08)
                z_tier = -0.14 if rise_b < 20.0 else (0.04 if rise_b < 45.0 else 0.18)
                _add_sculpted_palm_frond(
                    bm, uv, crown_p + Vector((0.0, 0.0, z_tier)),
                    faz, flen, rise, droop, mll, MAT_FRONDS, rng, n_pairs=npairs
                )

    # -----------------------------------------------------------------------
    # 2. LUSH MULTI-LAYERED TROPICAL JUNGLE FERNS & COASTAL SHRUB MOUNDS (Z = -0.50m .. 3.2m)
    # -----------------------------------------------------------------------
    fern_specs = [
        ((0.0, 0.0), 1.48, 13),
        ((-3.0, 1.8), 1.32, 12),
        ((3.2, 1.7), 1.30, 12),
        ((-2.2, -2.8), 1.24, 11),
        ((2.6, -2.5), 1.22, 11),
        ((-5.2, -0.5), 1.18, 10),
        ((5.4, -0.3), 1.16, 10),
        ((0.4, 4.4), 1.14, 10),
        ((-0.5, -4.8), 1.10, 10),
    ]
    for fxy, fsc, fcnt in fern_specs:
        _add_tropical_fern_rosette(bm, uv, fxy, -0.50, fsc, fcnt, MAT_SHRUBS, rng)

    shrub_specs = [
        ((-1.2, 0.8), 3.3, 3.15, 38),
        ((1.6, -1.0), 3.2, 3.05, 36),
        ((-4.2, 2.5), 2.8, 2.75, 30),
        ((4.2, 2.2), 2.9, 2.80, 30),
        ((-3.4, -3.6), 2.7, 2.55, 28),
        ((3.6, -3.2), 2.7, 2.60, 28),
    ]
    for sxy, srad, sh, slv in shrub_specs:
        _add_coastal_shrub_mound(bm, uv, sxy, -0.50, srad, sh, slv, MAT_SHRUBS, rng)

    obj = finalize_mesh_obj("Scarif_Palm_Cluster", bm, mats, split_angle_deg=55.0)
    out_glb = os.path.join(repo_root, "assets", "env", "scarif_palm_cluster.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 7. Mesh Finalization, glTF 2.0 Export & Verification Inspector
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

    size_kb = os.path.getsize(out_glb) / 1024.0
    mat_summary = [
        {"name": m.get("name", ""), "doubleSided": bool(m.get("doubleSided", False))}
        for m in materials
    ]
    stats = {
        "name": os.path.basename(out_glb),
        "path": out_glb,
        "meshes": len(meshes),
        "primitives": sum(len(m.get("primitives", [])) for m in meshes),
        "tris": total_tris,
        "images": len(images),
        "materials": mat_summary,
        "size_kb": round(size_kb, 1),
        "bbox_min": [round(v, 3) for v in gmin],
        "bbox_max": [round(v, 3) for v in gmax],
        "bbox_size": [round(gmax[k] - gmin[k], 3) for k in range(3)],
    }
    print(
        f"EXPORTED {stats['name']}: tris={stats['tris']:,}, mats={len(materials)}, "
        f"imgs={stats['images']}, size={stats['size_kb']:.1f} KB, "
        f"Godot_BBox_min={stats['bbox_min']}, max={stats['bbox_max']}, size={stats['bbox_size']}"
    )
    return stats


# ===========================================================================
# 8. 6-Panel Tropical Scarif Studio Verification Sheet Renderer (3x2)
# ===========================================================================

def _setup_scarif_studio(ground_size=1400.0, ground_col=(0.68, 0.65, 0.52), sky_col=(0.34, 0.64, 0.84)):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 900
    scene.render.resolution_y = 700
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.12

    world = bpy.data.worlds.new("ScarifStudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (sky_col[0], sky_col[1], sky_col[2], 1.0)
        bg.inputs["Strength"].default_value = 0.95

    def add_sun(name, rot_deg, energy, col):
        ldata = bpy.data.lights.new(name, type="SUN")
        ldata.energy = energy
        ldata.color = col
        ldata.angle = math.radians(2.2)
        lobj = bpy.data.objects.new(name, ldata)
        lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lobj)

    # Crisp Scarif tropical sunlight + turquoise lagoon bounce fill + warm rim light
    add_sun("ScarifKeySun", (44, 0, -42), 4.0, (1.00, 0.96, 0.88))
    add_sun("ScarifLagoonFill", (68, 0, 128), 1.45, (0.66, 0.90, 0.98))
    add_sun("ScarifRimSun", (112, 0, 48), 1.15, (1.00, 0.94, 0.84))

    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=ground_size)
    for v in bm.verts:
        v.co.z = 0.0
    me = bpy.data.meshes.new("ScarifStudioSand")
    bm.to_mesh(me)
    bm.free()
    mat_g = bpy.data.materials.new("ScarifStudioSandMat")
    mat_g.use_nodes = True
    bsdf = mat_g.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (ground_col[0], ground_col[1], ground_col[2], 1.0)
    bsdf.inputs["Roughness"].default_value = 0.90
    me.materials.append(mat_g)
    gobj = bpy.data.objects.new("ScarifStudioSand", me)
    bpy.context.collection.objects.link(gobj)


def render_scarif_studio_sheet(all_stats, studio_out, tmp_dir):
    os.makedirs(tmp_dir, exist_ok=True)
    os.makedirs(os.path.dirname(studio_out), exist_ok=True)

    cit_glb = all_stats["citadel"]["path"]
    spi_glb = all_stats["spire"]["path"]
    plm_glb = all_stats["palms"]["path"]

    # Remember: glTF Y-up re-imported into Blender puts original Blender -Y -> +Y?
    # Let's check: glTF export maps Blender (X, Y, Z) -> glTF (X, Z, -Y), and re-import restores Blender (X, Y, Z)!
    views = [
        # Panel 1: Citadel Wide Hero
        (
            f"1. CITADEL TOWER WIDE ({all_stats['citadel']['tris']:,} tris | 480m | Base Y=0)",
            cit_glb,
            (480.0, -595.0, 224.0),
            (0.0, 0.0, 236.0),
            42.0,
            2400.0,
            (0.54, 0.56, 0.52),
        ),
        # Panel 2: Citadel Close-Up Upper Command Ring, Dish & Masts
        (
            "2. CITADEL CLOSE-UP: COMMAND DECK, BALCONIES, SLANTED DISH & MASTS",
            cit_glb,
            (185.0, -225.0, 396.0),
            (2.0, -2.0, 382.0),
            44.0,
            2400.0,
            (0.54, 0.56, 0.52),
        ),
        # Panel 3: Coastal Spire Wide Hero
        (
            f"3. COASTAL SPIRE WIDE ({all_stats['spire']['tris']:,} tris | 160m | Base Y=0)",
            spi_glb,
            (172.0, -214.0, 86.0),
            (0.0, 0.0, 80.0),
            42.0,
            1000.0,
            (0.68, 0.64, 0.52),
        ),
        # Panel 4: Coastal Spire Close-Up Lattice, Mid-Deck Balcony & Dishes
        (
            "4. COASTAL SPIRE CLOSE-UP: LATTICE PYLON, BALCONY RING & DISH ARRAYS",
            spi_glb,
            (72.0, -92.0, 108.0),
            (0.0, 0.0, 96.0),
            45.0,
            1000.0,
            (0.68, 0.64, 0.52),
        ),
        # Panel 5: Tropical Palm Grove Wide Vista
        (
            f"5. PALM GROVE WIDE ({all_stats['palms']['tris']:,} tris | 24m x 18m | 3 Mats)",
            plm_glb,
            (25.5, -30.0, 10.5),
            (0.0, 0.0, 7.6),
            40.0,
            240.0,
            (0.80, 0.76, 0.62),
        ),
        # Panel 6: Tropical Palm Grove Close-Up Fronds, Coconuts & Ferns
        (
            "6. PALM GROVE CLOSE-UP: SERRATED 3D FRONDS, COCONUTS & JUNGLE FERNS",
            plm_glb,
            (10.8, -14.8, 9.6),
            (0.8, -1.2, 8.6),
            42.0,
            240.0,
            (0.80, 0.76, 0.62),
        ),
    ]

    rendered = []
    for vi, (label, glb_p, cam_pos, target, lens, g_sz, g_col) in enumerate(views):
        clear_scene()
        bpy.ops.import_scene.gltf(filepath=glb_p)
        _setup_scarif_studio(ground_size=g_sz, ground_col=g_col)

        scene = bpy.context.scene
        cam_d = bpy.data.cameras.new("StudioCam")
        cam_d.clip_start = 0.25
        cam_d.clip_end = 6000.0
        cam_d.lens = lens
        cam_o = bpy.data.objects.new("StudioCam", cam_d)
        bpy.context.collection.objects.link(cam_o)
        scene.camera = cam_o

        cam_o.location = Vector(cam_pos)
        cam_o.rotation_euler = (Vector(target) - Vector(cam_pos)).to_track_quat("-Z", "Y").to_euler()
        png_p = os.path.join(tmp_dir, f"scarif_view_{vi}.png")
        scene.render.filepath = png_p
        bpy.ops.render.render(write_still=True)
        rendered.append((label, png_p))

    tile_w, tile_h = 900, 700
    cols, rows = 3, 2
    sheet = Image.new("RGB", (tile_w * cols, tile_h * rows + 44), (16, 24, 30))
    draw = ImageDraw.Draw(sheet)
    try:
        font_hdr = ImageFont.truetype("arial.ttf", 21)
        font_lbl = ImageFont.truetype("arial.ttf", 16)
    except Exception:
        font_hdr = ImageFont.load_default()
        font_lbl = ImageFont.load_default()

    c_st = all_stats["citadel"]
    s_st = all_stats["spire"]
    p_st = all_stats["palms"]
    hdr_txt = (
        f"SCARIF v0.23.3 AAA LANDMARKS & FOLIAGE  |  "
        f"Citadel: {c_st['tris']:,}t ({c_st['size_kb']:.0f}KB, Y={c_st['bbox_min'][1]:.1f}..{c_st['bbox_max'][1]:.1f}m)  |  "
        f"Spire: {s_st['tris']:,}t ({s_st['size_kb']:.0f}KB, Y={s_st['bbox_min'][1]:.1f}..{s_st['bbox_max'][1]:.1f}m)  |  "
        f"Palms: {p_st['tris']:,}t ({p_st['size_kb']:.0f}KB, Y={p_st['bbox_min'][1]:.1f}..{p_st['bbox_max'][1]:.1f}m)"
    )
    draw.rectangle([0, 0, sheet.width, 44], fill=(14, 24, 32))
    draw.text((16, 10), hdr_txt, fill=(224, 244, 248), font=font_hdr)

    for idx, (lbl, png_p) in enumerate(rendered):
        r = idx // cols
        c = idx % cols
        im = Image.open(png_p).convert("RGB").resize((tile_w, tile_h), Image.LANCZOS)
        x0 = c * tile_w
        y0 = 44 + r * tile_h
        sheet.paste(im, (x0, y0))
        draw.rectangle([x0, y0, x0 + tile_w, y0 + 28], fill=(12, 22, 28))
        draw.text((x0 + 10, y0 + 5), lbl, fill=(222, 244, 248), font=font_lbl)
        draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + tile_h - 1], outline=(52, 92, 108), width=2)

    sheet.save(studio_out, format="PNG", optimize=True)
    print(f"RENDERED 6-PANEL STUDIO SHEET: {studio_out} ({sheet.width}x{sheet.height})")


def main():
    repo_root, studio_out, skip_render = parse_args()
    tmp_dir = os.path.join(repo_root, "tools", "_tmp_scarif_v0233")
    os.makedirs(tmp_dir, exist_ok=True)

    imp_tex = generate_imperial_textures(os.path.join(tmp_dir, "tex_imperial"))
    fol_tex = generate_tropical_foliage_textures(os.path.join(tmp_dir, "tex_foliage"))

    all_stats = {
        "citadel": build_scarif_citadel(repo_root, imp_tex),
        "spire": build_scarif_coastal_spire(repo_root, imp_tex),
        "palms": build_scarif_palm_cluster(repo_root, fol_tex),
    }

    if not skip_render:
        render_scarif_studio_sheet(all_stats, studio_out, os.path.join(tmp_dir, "renders"))

    summary_json = os.path.splitext(studio_out)[0] + "_stats.json"
    os.makedirs(os.path.dirname(summary_json), exist_ok=True)
    with open(summary_json, "w", encoding="utf-8") as f:
        json.dump(all_stats, f, indent=2)

    if os.path.isdir(tmp_dir):
        shutil.rmtree(tmp_dir, ignore_errors=True)
    print("SCARIF_V0233_AAA_OK")


if __name__ == "__main__":
    main()
