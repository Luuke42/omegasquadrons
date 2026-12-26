#!/usr/bin/env python3
"""
Build Film-Accurate Rogue One (2016) Scarif Imperial Citadel Tower AAA GLB Asset
for Omega Squadrons.

Generates:
  - assets/env/scarif_citadel_tower_aaa.glb (Y-up glTF 2.0, 490.0m total height:
    Z=-10.0m underwater seawall skirt .. Z=0.0m exact lagoon waterline .. Z=+480.0m
    summit master communications spire tip).
  - 3 Blender EEVEE inspection renders in the scratch directory:
      1. blender_01_full_silhouette.png
      2. blender_02_dish_crown_closeup.png
      3. blender_03_fortress_base_closeup.png

Architectural zones (Rogue One film reference):
  1. Colossal Circular Stepped Coastal Fortress Base & Island Ring (Z=-10..+68m, R=162..52m)
     with darkened wet-sea-spray waterline concrete seawall (R=154m at Z=0 matching
     Scarif lagoon breaking-surf SDF), 16 chamfered retaining buttresses, seawater sluice
     vents, perimeter defense wall, radial recessed bunker casemates, and 4 exact-azimuth
     armored causeway portal bays (SW-0608, SW-0614, SE-0602, NE-0519) with clean deck slabs.
  2. Iconic Continuously Tapering Chiseled Monolithic Spire Shaft (Z=+64..+348m)
     with beveled octagonal-faceted dark charcoal-titanium hull, 4 sweeping multi-tiered
     triangular vertical armored fin-buttresses with brutalist setback notches, 4 recessed
     vertical data-vault light channels, 3 carved mechanical cutaway shadow galleries,
     flush beveled armor cladding, and 2 cantilevered mid-shaft shuttle landing ledges.
  3. Angular Cantilevered Brutalist Command Collar & Data Vault Crown (Z=+344..+390m)
     supported by 16 slanted dark-steel gusset fins, deeply recessed cool white-cyan
     armored panoramic command bridge visor slits behind 32 angled mullions, and stepped
     octagonal upper roof bastion & parapet.
  4. Hero Angled Circular Parabolic Imperial Transmission Dish & Alignment Gantry
     (Z=+386..+454m): 46m-diameter 48-segment ribbed parabolic dish tilted at 38 deg on
     heavy twin A-frame trunnion cradle & azimuth ring, tripod emitter feed-horn, plus
     the iconic exposed cantilevered steel alignment gantry bridge & control console pod.
  5. Asymmetric Summit Communications & Lightning Masts (Z=+386..+480.0m) with radar
     cross-dipole booms and rich crimson aviation obstruction beacons.

Strictly 7-bit ASCII. Requires Blender 5.3+ (bundled numpy & PIL).
"""

import json
import math
import os
import random
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Euler, Matrix, Vector
from PIL import Image


REPO_ROOT = r"C:\Users\roese\Documents\godot-squadrons"
SCRATCH_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\scarif_citadel_film"
)

# Exact Scarif causeway connection vectors relative to Citadel (0, -340) in Godot world XZ,
# converted to Blender XY via (x_bl, y_bl) = (dx_world, -dz_world):
#   SW-0608: (0, +155)     -> Blender (0.0, -155.0)
#   SW-0614: (-118, +62)   -> Blender (-118.0, -62.0)
#   SE-0602: (+118, +62)   -> Blender (+118.0, -62.0)
#   NE-0519: (+98, -92)    -> Blender (+98.0, +92.0)
CAUSEWAY_PORTALS = [
    ("SW-0608", 0.0, -155.0),
    ("SW-0614", -118.0, -62.0),
    ("SE-0602", 118.0, -62.0),
    ("NE-0519", 98.0, 92.0),
]

# Exact summit beacon coordinates in Blender (x, y, z) -> glTF (x, z, -y)
PRIMARY_MAST_XY = (-11.0, 6.5)
PRIMARY_MAST_TOP_Z = 480.0
SECONDARY_MAST_XY = (-4.8, 14.5)
SECONDARY_MAST_TOP_Z = 456.0
TERTIARY_MAST_XY = (-15.5, -5.5)
TERTIARY_MAST_TOP_Z = 426.0


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    repo_root = REPO_ROOT
    scratch_dir = SCRATCH_DIR
    skip_render = False
    i = 0
    while i < len(argv):
        if argv[i] == "--out-root" and i + 1 < len(argv):
            repo_root = os.path.abspath(argv[i + 1])
            i += 2
        elif argv[i] == "--scratch-dir" and i + 1 < len(argv):
            scratch_dir = os.path.abspath(argv[i + 1])
            i += 2
        elif argv[i] == "--skip-render":
            skip_render = True
            i += 1
        else:
            i += 1
    return repo_root, scratch_dir, skip_render


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ===========================================================================
# 1. Vectorized 2K/1K Procedural PBR Texture Generator (NumPy + PIL)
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
        out += amp * _tileable_noise(size, p, seed + o * 37)
        tot += amp
        amp *= persistence
        p = min(size // 2, p * 2)
    return np.clip(out / max(1e-6, tot), 0.0, 1.0)


def _height_to_normal(height_map, strength=3.0):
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


def _make_vertical_streaks(size, freq_x=40, seed=901):
    s_small = size // 4
    n = _fbm_tileable(s_small, freq_x, 4, seed=seed)
    v_blur = (
        np.roll(n, -3, axis=0)
        + np.roll(n, -2, axis=0)
        + np.roll(n, -1, axis=0)
        + n
        + np.roll(n, 1, axis=0)
        + np.roll(n, 2, axis=0)
        + np.roll(n, 3, axis=0)
    ) / 7.0
    col_mean = np.mean(v_blur, axis=0, keepdims=True)
    mix = 0.64 * col_mean + 0.36 * v_blur
    im = Image.fromarray(np.clip(mix * 255.0, 0, 255).astype(np.uint8), mode="L")
    return np.asarray(im.resize((size, size), Image.BILINEAR), dtype=np.float32) / 255.0


def _build_panel_grid(size, seed=2016, row_range=(96, 184), col_range=(108, 224), hatch_prob=0.18):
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
        if cy < S - 44:
            y_cuts.append(cy)
    y_cuts.append(S)

    sw = 4 if S >= 2048 else 2
    for iy in range(len(y_cuts) - 1):
        y0, y1 = y_cuts[iy], y_cuts[iy + 1]
        row_h = y1 - y0
        seam[y0 : min(S, y0 + sw), :] = 1.0
        if y0 + sw * 2 < S:
            bevel[y0 + sw : min(S, y0 + sw * 2), :] += 0.58
        if y0 - sw >= 0:
            bevel[y0 - sw : y0, :] -= 0.32

        # Tropical rain-drip streaks beneath horizontal seams
        drip_len = min(row_h, max(26, int(row_h * 0.56)))
        dy = np.linspace(0.0, 1.0, drip_len, dtype=np.float32)[:, None]
        drip_mask[y0 : y0 + drip_len, :] = np.maximum(
            drip_mask[y0 : y0 + drip_len, :], np.exp(-dy * 3.1)
        )

        brng = np.random.default_rng(seed + 1900 + iy * 43)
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
            v = float(brng.uniform(-0.085, 0.085))
            pvar[y0:y1, x0:x1] = v
            pheight[y0:y1, x0:x1] += v * 1.9
            seam[y0:y1, x0 : min(S, x0 + sw)] = np.maximum(seam[y0:y1, x0 : min(S, x0 + sw)], 0.96)
            if x0 + sw * 2 < S:
                bevel[y0:y1, x0 + sw : min(S, x0 + sw * 2)] += 0.42
            if row_h >= 54 and pw >= 60:
                step_y = max(24, row_h // 4)
                step_x = max(28, pw // 4)
                r_sz = 3 if S >= 2048 else 2
                pad = 12 if S >= 2048 else 7
                for ry in range(y0 + pad, y1 - pad, step_y):
                    rivet[ry : ry + r_sz, x0 + pad : x0 + pad + r_sz] = 1.0
                    rivet[ry : ry + r_sz, x1 - pad - r_sz : x1 - pad] = 1.0
                for rx in range(x0 + pad * 2, x1 - pad * 2, step_x):
                    rivet[y0 + pad : y0 + pad + r_sz, rx : rx + r_sz] = 1.0
                    rivet[y1 - pad - r_sz : y1 - pad, rx : rx + r_sz] = 1.0
            if brng.random() < hatch_prob and row_h >= 88 and pw >= 96:
                hy0 = y0 + int(row_h * 0.24)
                hy1 = y1 - int(row_h * 0.24)
                hx0 = x0 + int(pw * 0.22)
                hx1 = x1 - int(pw * 0.22)
                pheight[hy0:hy1, hx0:hx1] -= 0.30
                seam[hy0 : hy0 + sw, hx0:hx1] = 1.0
                seam[hy1 - sw : hy1, hx0:hx1] = 1.0
                seam[hy0:hy1, hx0 : hx0 + sw] = 1.0
                seam[hy0:hy1, hx1 - sw : hx1] = 1.0
    return seam, bevel, pvar, pheight, rivet, drip_mask


def generate_film_citadel_textures(tex_dir):
    """
    Generate bespoke 2K/1K PBR texture suite calibrated for harsh tropical Scarif daylight:
      1. concrete    (2K): Weathered mid-dark coastal brutalist ferrocrete bastion slabs.
      2. wet_seawall (1K): Darkened slick wet sea-spray seawall concrete with tidal mineral band.
      3. durasteel   (2K): Weathered dark charcoal-titanium Imperial spire armor hull plating.
      4. obsidian    (1K): Deep oiled structural steel ribs, louvers, dish cradle & gantry.
      5. dish_alloy  (1K): Polar-mapped concentric + radial brushed dark-titanium parabolic dish.
      6. bridge_cool (1K): Dark reflective command deck viewport glass + crisp cool cyan-white slits.
      7. amber_node  (512): Subtle warm industrial docking/warning slot accents.
    """
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}

    # -----------------------------------------------------------------------
    # 1. 2K BRUTALIST COASTAL FERROCRETE (Citadel Fortress Bastion Base)
    # -----------------------------------------------------------------------
    S2 = 2048
    seam_c, bev_c, pvar_c, ph_c, riv_c, drip_c = _build_panel_grid(
        S2, seed=20161, row_range=(110, 196), col_range=(120, 240), hatch_prob=0.14
    )
    fbm_c1 = _fbm_tileable(S2, 6, 5, seed=20173)
    fbm_c2 = _fbm_tileable(S2, 48, 3, seed=20189)
    str_c = _make_vertical_streaks(S2, freq_x=42, seed=20201)

    # Calibrated weathered mid-dark brutalist coastal ferrocrete (never chalk-white in sun!)
    c_conc_lo = np.array([0.195, 0.212, 0.228], dtype=np.float32)
    c_conc_hi = np.array([0.305, 0.318, 0.326], dtype=np.float32)
    c_grime_c = np.array([0.088, 0.098, 0.094], dtype=np.float32)
    c_salt_c = np.array([0.420, 0.426, 0.415], dtype=np.float32)

    cmix = np.clip(0.50 + pvar_c * 2.2 + (fbm_c1 - 0.5) * 0.44, 0.0, 1.0)
    alb_c = c_conc_lo[None, None, :] * (1.0 - cmix[..., None]) + c_conc_hi[None, None, :] * cmix[..., None]
    alb_c *= (1.0 + (fbm_c2 - 0.5)[..., None] * 0.14)

    grime_c = np.clip(drip_c * (0.42 + 0.58 * str_c) * 0.64 + np.clip(str_c - 0.52, 0.0, 1.0) * 0.46, 0.0, 0.68)
    alb_c = alb_c * (1.0 - grime_c[..., None] * 0.58) + c_grime_c[None, None, :] * (grime_c[..., None] * 0.58)

    salt_c = np.clip((fbm_c1 - 0.68) * 1.40 * (1.0 - grime_c), 0.0, 0.24)
    alb_c = alb_c * (1.0 - salt_c[..., None]) + c_salt_c[None, None, :] * salt_c[..., None]

    alb_c *= (1.0 - seam_c[..., None] * 0.58) * (1.0 - riv_c[..., None] * 0.40)
    alb_c += np.clip(bev_c[..., None], 0.0, 1.0) * 0.042

    h_c = ph_c * 0.36 - seam_c * 0.90 - riv_c * 0.54 + bev_c * 0.26 + (fbm_c2 - 0.5) * 0.22
    nrm_c = _height_to_normal(h_c, strength=3.5)
    ao_c = np.clip(1.0 - seam_c * 0.50 - riv_c * 0.26 - grime_c * 0.30, 0.26, 1.0)
    rgh_c = np.clip(0.78 + (fbm_c1 - 0.5) * 0.14 + grime_c * 0.14 + salt_c * 0.10 + seam_c * 0.12, 0.58, 0.96)
    met_c = np.clip(0.08 + np.clip(bev_c, 0.0, 1.0) * 0.08 - grime_c * 0.05, 0.02, 0.20)
    orm_c = np.stack([ao_c, rgh_c, met_c], axis=-1)

    paths["conc_alb"] = os.path.join(tex_dir, "citadel_film_concrete_alb.jpg")
    paths["conc_nrm"] = os.path.join(tex_dir, "citadel_film_concrete_nrm.jpg")
    paths["conc_orm"] = os.path.join(tex_dir, "citadel_film_concrete_orm.jpg")
    _save_jpg(np.clip(alb_c * 255.0, 8, 235).astype(np.uint8), paths["conc_alb"], 91)
    _save_jpg(nrm_c, paths["conc_nrm"], 91)
    _save_jpg(np.clip(orm_c * 255.0, 0, 255).astype(np.uint8), paths["conc_orm"], 89)

    # -----------------------------------------------------------------------
    # 2. 1K DARKENED WET SEA-SPRAY COASTAL SEAWALL (Waterline Splash Zone)
    # -----------------------------------------------------------------------
    S1 = 1024
    sw_s, sw_b, sw_pv, sw_ph, sw_rv, sw_dr = _build_panel_grid(
        S1, seed=20227, row_range=(74, 136), col_range=(84, 160), hatch_prob=0.10
    )
    fm_w1 = _fbm_tileable(S1, 8, 4, seed=20233)
    fm_w2 = _fbm_tileable(S1, 48, 3, seed=20249)
    yy1, xx1 = np.mgrid[0:S1, 0:S1].astype(np.float32)
    vn = yy1 / float(S1)
    wet_band = np.clip(1.0 - vn * 1.15 + (fm_w1 - 0.5) * 0.38, 0.0, 1.0)
    c_dry = np.array([0.165, 0.180, 0.192], dtype=np.float32)
    c_wet = np.array([0.068, 0.084, 0.088], dtype=np.float32)
    c_algae = np.array([0.078, 0.112, 0.084], dtype=np.float32)

    alb_w = c_dry[None, None, :] * (1.0 - wet_band[..., None]) + c_wet[None, None, :] * wet_band[..., None]
    algae_m = np.clip((wet_band - 0.38) * 1.65 * fm_w1, 0.0, 0.48)
    alb_w = alb_w * (1.0 - algae_m[..., None]) + c_algae[None, None, :] * algae_m[..., None]
    alb_w *= (1.0 + sw_pv[..., None] * 0.9 + (fm_w2 - 0.5)[..., None] * 0.14)
    alb_w *= (1.0 - sw_s[..., None] * 0.52) * (1.0 - sw_rv[..., None] * 0.32)

    h_w = sw_ph * 0.32 - sw_s * 0.82 - sw_rv * 0.42 + sw_b * 0.22 + (fm_w2 - 0.5) * 0.28
    nrm_w = _height_to_normal(h_w, strength=3.6)
    ao_w = np.clip(1.0 - sw_s * 0.48 - wet_band * 0.24, 0.24, 1.0)
    rgh_w = np.clip(0.70 - wet_band * 0.44 + (fm_w1 - 0.5) * 0.14 + sw_s * 0.18, 0.20, 0.92)
    met_w = np.clip(0.08 + wet_band * 0.08, 0.04, 0.22)
    orm_w = np.stack([ao_w, rgh_w, met_w], axis=-1)

    paths["wet_alb"] = os.path.join(tex_dir, "citadel_film_wet_seawall_alb.jpg")
    paths["wet_nrm"] = os.path.join(tex_dir, "citadel_film_wet_seawall_nrm.jpg")
    paths["wet_orm"] = os.path.join(tex_dir, "citadel_film_wet_seawall_orm.jpg")
    _save_jpg(np.clip(alb_w * 255.0, 5, 220).astype(np.uint8), paths["wet_alb"], 90)
    _save_jpg(nrm_w, paths["wet_nrm"], 90)
    _save_jpg(np.clip(orm_w * 255.0, 0, 255).astype(np.uint8), paths["wet_orm"], 88)

    # -----------------------------------------------------------------------
    # 3. 2K DARK CHARCOAL-TITANIUM IMPERIAL DURASTEEL ARMOR (Main Spire Hull)
    # -----------------------------------------------------------------------
    seam_d, bev_d, pvar_d, ph_d, riv_d, drip_d = _build_panel_grid(
        S2, seed=30101, row_range=(84, 168), col_range=(92, 208), hatch_prob=0.22
    )
    fbm_d1 = _fbm_tileable(S2, 8, 5, seed=30119)
    fbm_d2 = _fbm_tileable(S2, 64, 3, seed=30137)
    str_d = _make_vertical_streaks(S2, freq_x=52, seed=30161)

    yy2, xx2 = np.mgrid[0:S2, 0:S2].astype(np.float32)
    u2 = xx2 / float(S2)
    v2 = yy2 / float(S2)
    az_x = np.floor(u2 * 24.0).astype(np.int64)
    az_y = np.floor(v2 * 32.0).astype(np.int64)
    az_t = (_hash2(az_x, az_y, seed=30181) - 0.5) * 0.11

    # Menacing Rogue One dark charcoal-titanium / satin gunmetal Imperial durasteel!
    c_arm_dk = np.array([0.105, 0.122, 0.144], dtype=np.float32)
    c_arm_md = np.array([0.155, 0.176, 0.202], dtype=np.float32)
    c_arm_hi = np.array([0.225, 0.248, 0.276], dtype=np.float32)
    c_arm_gr = np.array([0.055, 0.064, 0.074], dtype=np.float32)
    c_edge_m = np.array([0.365, 0.392, 0.422], dtype=np.float32)

    dmix = np.clip(0.48 + az_t * 2.4 + pvar_d * 2.3 + (fbm_d1 - 0.5) * 0.34, 0.0, 1.0)
    alb_d = c_arm_dk[None, None, :] * (1.0 - dmix[..., None]) + c_arm_hi[None, None, :] * dmix[..., None]
    alb_d = alb_d * 0.60 + c_arm_md[None, None, :] * 0.40
    alb_d *= (1.0 + (fbm_d2 - 0.5)[..., None] * 0.10)

    grime_d = np.clip(drip_d * (0.40 + 0.60 * str_d) * 0.60 + np.clip(str_d - 0.52, 0.0, 1.0) * 0.48, 0.0, 0.64)
    alb_d = alb_d * (1.0 - grime_d[..., None] * 0.56) + c_arm_gr[None, None, :] * (grime_d[..., None] * 0.56)

    edge_w = np.clip(bev_d, 0.0, 1.0) * (0.58 + 0.42 * fbm_d1)
    alb_d = alb_d * (1.0 - edge_w[..., None] * 0.38) + c_edge_m[None, None, :] * (edge_w[..., None] * 0.38)
    alb_d *= (1.0 - seam_d[..., None] * 0.62) * (1.0 - riv_d[..., None] * 0.32)

    h_d = ph_d * 0.36 + az_t * 0.18 - seam_d * 0.90 - riv_d * 0.40 + bev_d * 0.30 + (fbm_d2 - 0.5) * 0.12
    nrm_d = _height_to_normal(h_d, strength=3.5)
    ao_d = np.clip(1.0 - seam_d * 0.50 - riv_d * 0.20 - grime_d * 0.30, 0.26, 1.0)
    rgh_d = np.clip(0.44 + (fbm_d1 - 0.5) * 0.16 + grime_d * 0.24 + seam_d * 0.18 - edge_w * 0.16, 0.26, 0.84)
    met_d = np.clip(0.56 + edge_w * 0.24 - grime_d * 0.22 - seam_d * 0.20, 0.24, 0.86)
    orm_d = np.stack([ao_d, rgh_d, met_d], axis=-1)

    paths["armor_alb"] = os.path.join(tex_dir, "citadel_film_durasteel_alb.jpg")
    paths["armor_nrm"] = os.path.join(tex_dir, "citadel_film_durasteel_nrm.jpg")
    paths["armor_orm"] = os.path.join(tex_dir, "citadel_film_durasteel_orm.jpg")
    _save_jpg(np.clip(alb_d * 255.0, 6, 235).astype(np.uint8), paths["armor_alb"], 91)
    _save_jpg(nrm_d, paths["armor_nrm"], 91)
    _save_jpg(np.clip(orm_d * 255.0, 0, 255).astype(np.uint8), paths["armor_orm"], 89)

    # -----------------------------------------------------------------------
    # 4. 1K DEEP OILED STRUCTURAL OBSIDIAN STEEL (Ribs, Cutaways, Trusses, Gantry)
    # -----------------------------------------------------------------------
    s_o, b_o, pv_o, ph_o, rv_o, dr_o = _build_panel_grid(
        S1, seed=30201, row_range=(64, 128), col_range=(68, 144), hatch_prob=0.18
    )
    fm_o1 = _fbm_tileable(S1, 8, 4, seed=30223)
    fm_o2 = _fbm_tileable(S1, 48, 3, seed=30241)
    louver = (np.sin(yy1 * (math.pi * 2.0 / 22.0)) > 0.32).astype(np.float32) * 0.20
    ol = np.clip(
        0.088 + pv_o * 0.34 + (fm_o1 - 0.5) * 0.040 + (fm_o2 - 0.5) * 0.020
        - s_o * 0.052 + np.clip(b_o, 0.0, 1.0) * 0.048 - louver * 0.032,
        0.028,
        0.22,
    )
    alb_o = np.stack([ol * 0.90, ol * 0.98, ol * 1.12], axis=-1)
    h_o = ph_o * 0.30 - s_o * 0.74 - rv_o * 0.34 + b_o * 0.24 - louver * 0.34 + (fm_o2 - 0.5) * 0.12
    nrm_o = _height_to_normal(h_o, strength=3.4)
    ao_o = np.clip(1.0 - s_o * 0.50 - louver * 0.36, 0.22, 1.0)
    rgh_o = np.clip(0.34 + (fm_o1 - 0.5) * 0.14 + s_o * 0.22 - np.clip(b_o, 0.0, 1.0) * 0.14, 0.18, 0.76)
    met_o = np.clip(0.80 + np.clip(b_o, 0.0, 1.0) * 0.12 - s_o * 0.20 - dr_o * 0.10, 0.44, 0.94)
    orm_o = np.stack([ao_o, rgh_o, met_o], axis=-1)

    paths["steel_alb"] = os.path.join(tex_dir, "citadel_film_obsidian_alb.jpg")
    paths["steel_nrm"] = os.path.join(tex_dir, "citadel_film_obsidian_nrm.jpg")
    paths["steel_orm"] = os.path.join(tex_dir, "citadel_film_obsidian_orm.jpg")
    _save_jpg(np.clip(alb_o * 255.0, 4, 210).astype(np.uint8), paths["steel_alb"], 90)
    _save_jpg(nrm_o, paths["steel_nrm"], 90)
    _save_jpg(np.clip(orm_o * 255.0, 0, 255).astype(np.uint8), paths["steel_orm"], 88)

    # -----------------------------------------------------------------------
    # 5. 1K POLAR CONCENTRIC + RADIAL PARABOLIC TRANSMISSION DISH ALLOY
    # -----------------------------------------------------------------------
    dx = (xx1 / float(S1)) * 2.0 - 1.0
    dy = (yy1 / float(S1)) * 2.0 - 1.0
    rr = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    ring_f = (rr * 10.0) % 1.0
    r_seam = (np.minimum(ring_f, 1.0 - ring_f) < 0.026).astype(np.float32)
    rad_f = ((ang + math.pi) / (2.0 * math.pi) * 24.0) % 1.0
    a_seam = (np.minimum(rad_f, 1.0 - rad_f) < 0.022).astype(np.float32) * (rr > 0.15).astype(np.float32)
    d_seam = np.maximum(r_seam, a_seam)
    outer_rim = ((rr > 0.86) & (rr < 0.98)).astype(np.float32)
    fm_ds = _fbm_tileable(S1, 10, 4, seed=30307)
    sec_id = np.floor((ang + math.pi) / (2.0 * math.pi) * 24.0).astype(np.int64)
    rng_id = np.floor(rr * 10.0).astype(np.int64)
    p_tone = (_hash2(sec_id, rng_id, seed=30319) - 0.5) * 0.075

    dl_ds = np.clip(0.25 + p_tone + (fm_ds - 0.5) * 0.08 - outer_rim * 0.08 - d_seam * 0.14, 0.07, 0.48)
    alb_ds = np.stack([dl_ds * 0.93, dl_ds * 0.99, dl_ds * 1.08], axis=-1)
    h_ds = 0.62 + p_tone * 0.8 - d_seam * 0.72 + (fm_ds - 0.5) * 0.12
    nrm_ds = _height_to_normal(h_ds, strength=3.2)
    orm_ds = np.stack([
        np.clip(1.0 - d_seam * 0.48, 0.34, 1.0),
        np.clip(0.32 + (fm_ds - 0.5) * 0.14 + d_seam * 0.24 + outer_rim * 0.10, 0.18, 0.76),
        np.clip(0.74 - d_seam * 0.24 + outer_rim * 0.10, 0.36, 0.92),
    ], axis=-1)

    paths["dish_alb"] = os.path.join(tex_dir, "citadel_film_dish_alb.jpg")
    paths["dish_nrm"] = os.path.join(tex_dir, "citadel_film_dish_nrm.jpg")
    paths["dish_orm"] = os.path.join(tex_dir, "citadel_film_dish_orm.jpg")
    _save_jpg(np.clip(alb_ds * 255.0, 8, 230).astype(np.uint8), paths["dish_alb"], 90)
    _save_jpg(nrm_ds, paths["dish_nrm"], 90)
    _save_jpg(np.clip(orm_ds * 255.0, 0, 255).astype(np.uint8), paths["dish_orm"], 88)

    # -----------------------------------------------------------------------
    # 6. 1024x512 CRISP COOL WHITE-CYAN BRIDGE & DATA-VAULT SLIT GLAZING
    # -----------------------------------------------------------------------
    Sw, Sh = 1024, 512
    yw, xw = np.mgrid[0:Sh, 0:Sw].astype(np.float32)
    u_w = xw / float(Sw)
    v_w = yw / float(Sh)
    mull_x = ((u_w * 20.0) % 1.0 < 0.12).astype(np.float32)
    mull_y = ((v_w * 4.0) % 1.0 < 0.18).astype(np.float32)
    mull = np.maximum(mull_x, mull_y)
    horiz_band = np.exp(-((v_w - 0.52) / 0.28) ** 2)
    bay_rnd = _hash2(np.floor(u_w * 20.0).astype(np.int64), np.floor(v_w * 4.0).astype(np.int64), seed=30411)
    lit_c = np.clip((bay_rnd - 0.18) * 1.35, 0.24, 1.0) * (1.0 - mull) * (0.45 + 0.55 * horiz_band)

    cool_alb = np.stack([
        0.040 + lit_c * 0.44,
        0.065 + lit_c * 0.66,
        0.090 + lit_c * 0.74,
    ], axis=-1)
    cool_emi = np.stack([
        lit_c * 0.62,
        lit_c * 0.90,
        lit_c * 1.00,
    ], axis=-1)
    cool_orm = np.stack([
        np.clip(1.0 - mull * 0.35, 0.55, 1.0),
        np.clip(0.14 + mull * 0.48, 0.12, 0.70),
        np.clip(0.32 + mull * 0.45, 0.25, 0.85),
    ], axis=-1)

    paths["cool_alb"] = os.path.join(tex_dir, "citadel_film_bridge_cool_alb.jpg")
    paths["cool_emi"] = os.path.join(tex_dir, "citadel_film_bridge_cool_emi.jpg")
    paths["cool_orm"] = os.path.join(tex_dir, "citadel_film_bridge_cool_orm.jpg")
    _save_jpg(np.clip(cool_alb * 255.0, 0, 255).astype(np.uint8), paths["cool_alb"], 90)
    _save_jpg(np.clip(cool_emi * 255.0, 0, 255).astype(np.uint8), paths["cool_emi"], 90)
    _save_jpg(np.clip(cool_orm * 255.0, 0, 255).astype(np.uint8), paths["cool_orm"], 88)

    # -----------------------------------------------------------------------
    # 7. 512x512 SUBTLE WARM AMBER INDUSTRIAL WARNING / DOCKING NODES
    # -----------------------------------------------------------------------
    Sa = 512
    ya, xa = np.mgrid[0:Sa, 0:Sa].astype(np.float32) / float(Sa)
    am_mull = np.maximum(((xa * 10.0) % 1.0 < 0.16).astype(np.float32), ((ya * 4.0) % 1.0 < 0.20).astype(np.float32))
    am_rnd = _hash2(np.floor(xa * 10.0).astype(np.int64), np.floor(ya * 4.0).astype(np.int64), seed=30517)
    lit_a = np.clip((am_rnd - 0.15) * 1.4, 0.28, 1.0) * (1.0 - am_mull)

    amb_alb = np.stack([0.07 + lit_a * 0.65, 0.05 + lit_a * 0.42, 0.03 + lit_a * 0.14], axis=-1)
    amb_emi = np.stack([lit_a * 1.00, lit_a * 0.58, lit_a * 0.14], axis=-1)

    paths["amber_alb"] = os.path.join(tex_dir, "citadel_film_amber_alb.jpg")
    paths["amber_emi"] = os.path.join(tex_dir, "citadel_film_amber_emi.jpg")
    _save_jpg(np.clip(amb_alb * 255.0, 0, 255).astype(np.uint8), paths["amber_alb"], 90)
    _save_jpg(np.clip(amb_emi * 255.0, 0, 255).astype(np.uint8), paths["amber_emi"], 90)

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
                lp[uv_layer].uv = (p.x * uv_scale, p.y * uv_scale)
            elif ax >= ay:
                lp[uv_layer].uv = (p.y * uv_scale, p.z * uv_scale)
            else:
                lp[uv_layer].uv = (p.x * uv_scale, p.z * uv_scale)


def add_beveled_box(bm, uv_layer, size_xyz, xform, mat_idx=0, bevel_w=0.22, segs=2, uv_scale=0.020, smooth=False):
    sx, sy, sz = size_xyz
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    local_pts = [
        (-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
        (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz),
    ]
    verts = [bm.verts.new(xform @ Vector(p)) for p in local_pts]
    idx_faces = [
        (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
        (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    ]
    faces = []
    for fi in idx_faces:
        f = bm.faces.new([verts[k] for k in fi])
        f.material_index = mat_idx
        f.smooth = smooth
        faces.append(f)
    if bevel_w > 0.0:
        edges = list({e for f in faces for e in f.edges})
        res = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=min(bevel_w, min(sx, sy, sz) * 0.32),
            offset_type="OFFSET",
            segments=segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        for nf in res.get("faces", []):
            nf.material_index = mat_idx
            nf.smooth = smooth
            faces.append(nf)
    _apply_local_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale)
    return faces


def add_tapered_prism(
    bm, uv_layer, bot_xy, top_xy, z0, z1, xform,
    mat_idx=0, bevel_w=0.28, segs=2, uv_scale=0.018,
    y_shift_top=0.0, x_shift_top=0.0, smooth=False
):
    bx, by = bot_xy[0] * 0.5, bot_xy[1] * 0.5
    tx, ty = top_xy[0] * 0.5, top_xy[1] * 0.5
    pts = [
        (-bx, -by, z0), (bx, -by, z0), (bx, by, z0), (-bx, by, z0),
        (-tx + x_shift_top, -ty + y_shift_top, z1),
        (tx + x_shift_top, -ty + y_shift_top, z1),
        (tx + x_shift_top, ty + y_shift_top, z1),
        (-tx + x_shift_top, ty + y_shift_top, z1),
    ]
    verts = [bm.verts.new(xform @ Vector(p)) for p in pts]
    idx_faces = [
        (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
        (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    ]
    faces = []
    for fi in idx_faces:
        f = bm.faces.new([verts[k] for k in fi])
        f.material_index = mat_idx
        f.smooth = smooth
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
            nf.smooth = smooth
            faces.append(nf)
    _apply_local_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale)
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
    u_tiles=8.0,
    v_scale=0.016,
    phase_rad=0.0,
    flute_amp=0.0,
    flute_k=8.0,
    chamfer_oct=0.0,
    smooth=True,
):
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
            if chamfer_oct > 0.0:
                sect = ((a - phase_rad) % (math.pi / 4.0)) - (math.pi / 8.0)
                r_oct = r_base / max(0.84, math.cos(sect))
                r = r_base * (1.0 - chamfer_oct) + r_oct * chamfer_oct
            if flute_amp != 0.0:
                r *= 1.0 + flute_amp * math.cos(flute_k * (a - phase_rad))
            ring.append(bm.verts.new(xform @ Vector((r * math.cos(a), r * math.sin(a), z))))
        rings.append(ring)

    faces = []
    for ri in range(len(rings) - 1):
        r0, r1 = rings[ri], rings[ri + 1]
        v0, v1 = v_acc[ri], v_acc[ri + 1]
        for s in range(segs):
            s1 = (s + 1) % segs
            u0 = (float(s) / float(segs)) * u_tiles
            u1 = (float(s + 1) / float(segs)) * u_tiles
            f = bm.faces.new((r0[s], r0[s1], r1[s1], r1[s]))
            f.material_index = mat_idx
            f.smooth = smooth
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)
            faces.append(f)

    if cap_bot and rz_profile[0][0] > 0.01:
        f = bm.faces.new(list(reversed(rings[0])))
        f.material_index = mat_idx
        f.smooth = False
        inv_xf = xform.inverted_safe()
        for lp in f.loops:
            p = inv_xf @ lp.vert.co
            lp[uv_layer].uv = (p.x * v_scale, p.y * v_scale)
        faces.append(f)

    if cap_top and rz_profile[-1][0] > 0.01:
        f = bm.faces.new(rings[-1])
        f.material_index = mat_idx
        f.smooth = False
        inv_xf = xform.inverted_safe()
        for lp in f.loops:
            p = inv_xf @ lp.vert.co
            lp[uv_layer].uv = (p.x * v_scale, p.y * v_scale)
        faces.append(f)
    return faces


def add_cylinder_between(bm, uv_layer, p0, p1, r0, r1, segs=24, mat_idx=0, cap=True, uv_scale=0.05):
    v0, v1 = Vector(p0), Vector(p1)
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
        bm, uv_layer, [(r0, 0.0), (r1, ln)], segs=segs, mat_idx=mat_idx, xform=xf,
        cap_bot=cap, cap_top=cap,
        u_tiles=max(1.0, round(2.0 * math.pi * max(r0, r1) * uv_scale)),
        v_scale=uv_scale, smooth=True,
    )


def add_lofted_fin_rib(bm, uv_layer, z_list, profile_fn, rot_z_mat, mat_outer=2, mat_side=3, uv_scale=0.018):
    """
    Loft a sweeping chamfered vertical fin-buttress hugging the tapering Citadel hull.
    profile_fn(z) returns (r_in, r_mid, r_out, w_in, w_mid, w_out).
    """
    rings = []
    for z in z_list:
        r_in, r_mid, r_out, w_in, w_mid, w_out = profile_fn(z)
        pts = [
            (r_in, -w_in, z),
            (r_mid, -w_mid, z),
            (r_out, -w_out, z),
            (r_out, w_out, z),
            (r_mid, w_mid, z),
            (r_in, w_in, z),
        ]
        rings.append([bm.verts.new(rot_z_mat @ Vector(p)) for p in pts])

    for zi in range(len(rings) - 1):
        r0 = rings[zi]
        r1 = rings[zi + 1]
        v0 = z_list[zi] * uv_scale
        v1 = z_list[zi + 1] * uv_scale
        for pi in range(5):
            f = bm.faces.new((r0[pi], r0[pi + 1], r1[pi + 1], r1[pi]))
            f.material_index = mat_outer if pi in (1, 2, 3) else mat_side
            f.smooth = False
            f.loops[0][uv_layer].uv = (pi * 0.25, v0)
            f.loops[1][uv_layer].uv = ((pi + 1) * 0.25, v0)
            f.loops[2][uv_layer].uv = ((pi + 1) * 0.25, v1)
            f.loops[3][uv_layer].uv = (pi * 0.25, v1)

    fb = bm.faces.new(list(reversed(rings[0])))
    fb.material_index = mat_side
    fb.smooth = False
    for lp in fb.loops:
        lp[uv_layer].uv = (lp.vert.co.x * uv_scale, lp.vert.co.y * uv_scale)

    ft = bm.faces.new(rings[-1])
    ft.material_index = mat_side
    ft.smooth = False
    for lp in ft.loops:
        lp[uv_layer].uv = (lp.vert.co.x * uv_scale, lp.vert.co.y * uv_scale)


def add_hero_parabolic_dish(
    bm,
    uv_layer,
    xform,
    radius=23.0,
    depth=6.6,
    segs=48,
    rings=8,
    mat_dish=4,
    mat_steel=3,
    mat_armor=2,
    mat_emit=5,
):
    """
    Build the iconic Rogue One Imperial Parabolic Transmission Dish (46m diameter):
    48-seg concave reflector, stepped concentric reinforcement rings, 24 radial ribs,
    thick chamfered armored rim bezel, heavy rear radial truss skeleton + 2 concentric
    back rings, rear hydraulic counterweight elevation drum, and central emitter feed-horn
    on 3 heavy tripod lattice struts.
    """
    front_rings = []
    back_rings = []
    rim_thick = max(0.46, radius * 0.052)

    for ri in range(rings + 1):
        t = float(ri) / float(rings)
        r = max(0.08, radius * t)
        zf = depth * (t * t)
        zb = zf - rim_thick * (1.42 - 0.58 * t)
        rf, rb = [], []
        for s in range(segs):
            a = 2.0 * math.pi * s / float(segs)
            ca, sa = math.cos(a), math.sin(a)
            rf.append(bm.verts.new(xform @ Vector((r * ca, r * sa, zf))))
            rb.append(bm.verts.new(xform @ Vector((r * ca, r * sa, zb))))
        front_rings.append(rf)
        back_rings.append(rb)

    for ri in range(rings):
        t0, t1 = float(ri) / float(rings), float(ri + 1) / float(rings)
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
            fb.material_index = mat_steel
            fb.smooth = True
            fb.loops[0][uv_layer].uv = (0.5 + 0.48 * t0 * math.cos(a1), 0.5 + 0.48 * t0 * math.sin(a1))
            fb.loops[1][uv_layer].uv = (0.5 + 0.48 * t1 * math.cos(a1), 0.5 + 0.48 * t1 * math.sin(a1))
            fb.loops[2][uv_layer].uv = (0.5 + 0.48 * t1 * math.cos(a0), 0.5 + 0.48 * t1 * math.sin(a0))
            fb.loops[3][uv_layer].uv = (0.5 + 0.48 * t0 * math.cos(a0), 0.5 + 0.48 * t0 * math.sin(a0))

    for s in range(segs):
        s1 = (s + 1) % segs
        f = bm.faces.new((front_rings[-1][s], back_rings[-1][s], back_rings[-1][s1], front_rings[-1][s1]))
        f.material_index = mat_steel
        f.smooth = True
        for k, lp in enumerate(f.loops):
            lp[uv_layer].uv = (float(s + (1 if k in (2, 3) else 0)) / float(segs) * 6.0, 0.0 if k in (0, 3) else 0.2)

    bm.faces.new(front_rings[0]).material_index = mat_steel
    bm.faces.new(list(reversed(back_rings[0]))).material_index = mat_steel

    # Thick multi-stepped armored outer rim bezel ring
    rim_profile = [
        (radius * 0.93, depth - rim_thick * 0.40),
        (radius * 1.03, depth - rim_thick * 0.12),
        (radius * 1.045, depth + rim_thick * 0.35),
        (radius * 1.02, depth + rim_thick * 0.78),
        (radius * 0.955, depth + rim_thick * 0.72),
        (radius * 0.935, depth + rim_thick * 0.22),
    ]
    add_revolved_profile(
        bm, uv_layer, rim_profile, segs=segs, mat_idx=mat_steel, xform=xform,
        cap_bot=False, cap_top=False, u_tiles=8.0, v_scale=0.05, smooth=True
    )

    # 2 concentric raised structural rings on front face & 2 heavy truss rings on rear
    for t_r in (0.42, 0.72):
        rc = radius * t_r
        zc = depth * (t_r * t_r)
        add_revolved_profile(
            bm, uv_layer,
            [(rc - 0.24, zc + 0.05), (rc, zc + 0.38), (rc + 0.24, zc + 0.05)],
            segs=segs, mat_idx=mat_steel, xform=xform, cap_bot=False, cap_top=False, smooth=True
        )
        zr = zc - rim_thick * 2.15
        add_revolved_profile(
            bm, uv_layer,
            [(rc - 0.55, zr - 0.45), (rc + 0.55, zr - 0.45), (rc + 0.55, zr + 0.45), (rc - 0.55, zr + 0.45)],
            segs=32, mat_idx=mat_steel, xform=xform, cap_bot=False, cap_top=False, smooth=False
        )

    # 24 crisp front reflector ribs + 12 heavy rear cantilevered radial truss ribs
    rib_w = max(0.24, radius * 0.018)
    for k in range(24):
        a = 2.0 * math.pi * k / 24.0
        ca, sa = math.cos(a), math.sin(a)
        p_in = xform @ Vector((radius * 0.14 * ca, radius * 0.14 * sa, depth * 0.02 + 0.22))
        p_mid = xform @ Vector((radius * 0.56 * ca, radius * 0.56 * sa, depth * 0.314 + 0.22))
        p_out = xform @ Vector((radius * 0.95 * ca, radius * 0.95 * sa, depth * 0.903 + 0.22))
        r_f = rib_w * (0.92 if k % 2 == 0 else 0.58)
        add_cylinder_between(bm, uv_layer, p_in, p_mid, r_f, r_f * 0.86, segs=8, mat_idx=mat_steel, cap=False)
        add_cylinder_between(bm, uv_layer, p_mid, p_out, r_f * 0.86, r_f * 0.65, segs=8, mat_idx=mat_steel, cap=False)
        if k % 2 == 0:
            pb_hub = xform @ Vector((radius * 0.28 * ca, radius * 0.28 * sa, -rim_thick * 3.1))
            pb_mid = xform @ Vector((radius * 0.68 * ca, radius * 0.68 * sa, depth * 0.46 - rim_thick * 2.15))
            pb_rim = xform @ Vector((radius * 0.94 * ca, radius * 0.94 * sa, depth * 0.88 - rim_thick * 1.05))
            add_cylinder_between(bm, uv_layer, pb_hub, pb_mid, rib_w * 1.55, rib_w * 1.25, segs=12, mat_idx=mat_steel, cap=True)
            add_cylinder_between(bm, uv_layer, pb_mid, pb_rim, rib_w * 1.25, rib_w * 0.90, segs=12, mat_idx=mat_steel, cap=True)

    # Heavy rear armored mechanical elevation drum & counterweight housing
    drum_prof = [
        (radius * 0.30, -rim_thick * 5.6),
        (radius * 0.44, -rim_thick * 5.2),
        (radius * 0.44, -rim_thick * 3.2),
        (radius * 0.54, -rim_thick * 2.6),
        (radius * 0.54, -rim_thick * 1.2),
        (radius * 0.46, -rim_thick * 0.3),
    ]
    add_revolved_profile(
        bm, uv_layer, drum_prof, segs=32, mat_idx=mat_armor, xform=xform,
        cap_bot=True, cap_top=False, u_tiles=4.0, v_scale=0.05, smooth=True
    )

    # Central focal emitter hub + long spiked Rogue One emitter horn + 3 heavy tripod struts
    focal_z = depth + radius * 0.56
    hub_prof = [
        (radius * 0.19, -0.1),
        (radius * 0.17, depth * 0.16),
        (radius * 0.11, depth * 0.28),
        (radius * 0.075, depth * 0.40),
    ]
    add_revolved_profile(bm, uv_layer, hub_prof, segs=24, mat_idx=mat_steel, xform=xform, cap_bot=False, cap_top=True)

    add_cylinder_between(
        bm, uv_layer,
        xform @ Vector((0.0, 0.0, depth * 0.22)),
        xform @ Vector((0.0, 0.0, focal_z + radius * 0.28)),
        radius * 0.036, radius * 0.016, segs=24, mat_idx=mat_steel, cap=True
    )

    head_prof = [
        (radius * 0.055, focal_z - radius * 0.16),
        (radius * 0.115, focal_z - radius * 0.05),
        (radius * 0.115, focal_z + radius * 0.07),
        (radius * 0.075, focal_z + radius * 0.15),
        (radius * 0.048, focal_z + radius * 0.22),
    ]
    add_revolved_profile(bm, uv_layer, head_prof, segs=24, mat_idx=mat_armor, xform=xform, cap_bot=True, cap_top=True)
    add_revolved_profile(
        bm, uv_layer,
        [(radius * 0.095, focal_z - radius * 0.07), (radius * 0.122, focal_z - radius * 0.02), (radius * 0.122, focal_z + radius * 0.02), (radius * 0.095, focal_z + radius * 0.05)],
        segs=24, mat_idx=mat_emit, xform=xform, cap_bot=False, cap_top=False
    )

    for k in range(3):
        a = math.radians(30.0 + 120.0 * k)
        ca, sa = math.cos(a), math.sin(a)
        p_base = xform @ Vector((radius * 0.80 * ca, radius * 0.80 * sa, depth * 0.64))
        p_head = xform @ Vector((radius * 0.09 * ca, radius * 0.09 * sa, focal_z))
        add_cylinder_between(bm, uv_layer, p_base, p_head, radius * 0.030, radius * 0.019, segs=16, mat_idx=mat_steel, cap=True)
        p_mid = p_base.lerp(p_head, 0.42)
        p_rim2 = xform @ Vector((radius * 0.90 * ca, radius * 0.90 * sa, depth * 0.81))
        add_cylinder_between(bm, uv_layer, p_mid, p_rim2, radius * 0.016, radius * 0.014, segs=12, mat_idx=mat_steel, cap=True)


# ===========================================================================
# 4. Rogue One Scarif Imperial Citadel Tower Shaft Geometry Helper
# ===========================================================================

def citadel_shaft_radius(z):
    """
    Iconic Rogue One continuously tapering concave-obelisk monolithic silhouette:
      Z = 64m  -> R = 48.0m  (broad commanding muscular Imperial base)
      Z = 150m -> R = 37.8m
      Z = 240m -> R = 30.2m
      Z = 348m -> R = 24.0m  (sleek menacing upper neck -- NO mushroom bulge!)
    """
    t = min(1.0, max(0.0, (z - 64.0) / (348.0 - 64.0)))
    return 24.0 + 24.0 * ((1.0 - t) ** 1.62)


# ===========================================================================
# 5. Master Citadel Tower Sculptor (Z = -10.0 .. +480.0m, 490.0m Total)
# ===========================================================================

def build_scarif_citadel_film_aaa(repo_root, scratch_dir):
    clear_scene()
    tex_dir = os.path.join(scratch_dir, "tex_cache")
    tex = generate_film_citadel_textures(tex_dir)

    MAT_CONC = 0
    MAT_WET = 1
    MAT_ARMOR = 2
    MAT_STEEL = 3
    MAT_DISH = 4
    MAT_COOL = 5
    MAT_AMBER = 6
    MAT_RED = 7

    mats = [
        make_pbr_mat("CitadelFilmConcrete", tex["conc_alb"], tex["conc_nrm"], tex["conc_orm"], nrm_strength=1.20),
        make_pbr_mat("CitadelFilmWetSeawall", tex["wet_alb"], tex["wet_nrm"], tex["wet_orm"], nrm_strength=1.24),
        make_pbr_mat("CitadelFilmDurasteel", tex["armor_alb"], tex["armor_nrm"], tex["armor_orm"], nrm_strength=1.20),
        make_pbr_mat("CitadelFilmObsidianSteel", tex["steel_alb"], tex["steel_nrm"], tex["steel_orm"], nrm_strength=1.18),
        make_pbr_mat("CitadelFilmDishAlloy", tex["dish_alb"], tex["dish_nrm"], tex["dish_orm"], nrm_strength=1.16),
        make_pbr_mat("CitadelFilmBridgeCool", tex["cool_alb"], None, tex["cool_orm"], tex["cool_emi"], nrm_strength=1.0, emi_str=2.15),
        make_pbr_mat("CitadelFilmAmberNode", tex["amber_alb"], None, None, tex["amber_emi"], metallic=0.15, roughness=0.22, emi_str=2.20),
        make_pbr_mat("CitadelFilmBeaconRed", base_color=(0.82, 0.02, 0.01), metallic=0.08, roughness=0.16, emi_color=(1.0, 0.03, 0.01), emi_str=3.8),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    oct_phase = math.pi / 8.0

    # -----------------------------------------------------------------------
    # ZONE 1: COLOSSAL CIRCULAR STEPPED CONCRETE/DURASTEEL FORTRESS BASE
    #         Z = -10.0m (underwater skirt) .. Z = 0.0m (lagoon waterline) .. Z = +68.0m
    #         Waterline radius R = 154.0m (matches Scarif surf SDF!)
    # -----------------------------------------------------------------------

    # 1A. Wet Sea-Spray Tidal Concrete Seawall Skirt + Wave-Breaker Ledge (Z = -10.0 .. +5.8m)
    wet_prof = [
        (162.5, -10.0),
        (158.2, -3.5),
        (154.5, 0.0),
        (154.0, 1.4),
        (151.6, 2.2),
        (150.2, 4.4),
        (148.5, 5.8),
    ]
    add_revolved_profile(
        bm, uv, wet_prof, segs=48, mat_idx=MAT_WET, cap_bot=True, cap_top=True,
        u_tiles=24.0, v_scale=0.045, phase_rad=0.0, smooth=True
    )

    # 1B. Outer Stepped Brutalist Coastal Bastion Deck (Z = 5.6 .. 10.6m)
    outer_bastion_prof = [
        (148.5, 5.6),
        (144.2, 9.6),
        (140.5, 10.2),
        (120.0, 10.6),
    ]
    add_revolved_profile(
        bm, uv, outer_bastion_prof, segs=48, mat_idx=MAT_CONC, cap_bot=False, cap_top=True,
        u_tiles=24.0, v_scale=0.018, phase_rad=0.0, smooth=True
    )

    # Segmented Perimeter Defense Parapet Wall (skips exact causeway portal bays cleanly!)
    portal_angles = [math.atan2(py, px) for (_, px, py) in CAUSEWAY_PORTALS]
    n_pseg = 48
    for si in range(n_pseg):
        a0 = 2.0 * math.pi * si / float(n_pseg)
        a1 = 2.0 * math.pi * (si + 1) / float(n_pseg)
        am = 0.5 * (a0 + a1)
        skip_p = False
        for pa in portal_angles:
            da = abs(((am - pa + math.pi) % (2.0 * math.pi)) - math.pi)
            if da < math.radians(10.5):
                skip_p = True
                break
        if skip_p:
            continue
        seg_len = 2.0 * math.pi * 143.0 / float(n_pseg) + 0.6
        rz_s = Matrix.Rotation(am, 4, "Z")
        add_beveled_box(
            bm, uv, (4.6, seg_len, 3.6),
            rz_s @ Matrix.Translation((143.0, 0.0, 11.4)),
            mat_idx=MAT_CONC, bevel_w=0.22, segs=1, uv_scale=0.022
        )
        add_beveled_box(
            bm, uv, (1.2, seg_len + 0.1, 1.0),
            rz_s @ Matrix.Translation((145.4, 0.0, 12.1)),
            mat_idx=MAT_STEEL, bevel_w=0.08, segs=1, uv_scale=0.03
        )

    # 16 Heavy Chamfered Coastal Retaining Buttresses + Seawater Sluice Vents
    for k in range(16):
        ang = k * (2.0 * math.pi / 16.0) + (math.pi / 16.0)
        too_close = False
        for pa in portal_angles:
            da = abs(((ang - pa + math.pi) % (2.0 * math.pi)) - math.pi)
            if da < math.radians(11.5):
                too_close = True
                break
        if too_close:
            continue
        rz = Matrix.Rotation(ang, 4, "Z")
        add_tapered_prism(
            bm, uv, (18.5, 15.0), (11.5, 11.5), -9.5, 5.8,
            rz @ Matrix.Translation((152.0, 0.0, 0.0)),
            mat_idx=MAT_WET, bevel_w=0.65, segs=2, uv_scale=0.020, x_shift_top=-2.8
        )
        add_tapered_prism(
            bm, uv, (13.2, 12.5), (8.6, 9.2), 5.2, 16.0,
            rz @ Matrix.Translation((146.5, 0.0, 0.0)),
            mat_idx=MAT_CONC, bevel_w=0.55, segs=2, uv_scale=0.018, x_shift_top=-2.6
        )
        add_beveled_box(
            bm, uv, (7.6, 7.6, 3.2),
            rz @ Matrix.Translation((143.2, 0.0, 17.0)),
            mat_idx=MAT_STEEL, bevel_w=0.28, segs=2, uv_scale=0.025
        )
        if k % 2 == 0:
            add_tapered_prism(
                bm, uv, (14.5, 16.5), (10.5, 12.8), 9.6, 18.2,
                rz @ Matrix.Translation((130.5, 0.0, 0.0)),
                mat_idx=MAT_CONC, bevel_w=0.45, segs=2, uv_scale=0.018
            )
            add_beveled_box(
                bm, uv, (2.6, 9.8, 2.4),
                rz @ Matrix.Translation((136.5, 0.0, 14.8)),
                mat_idx=MAT_STEEL, bevel_w=0.12, segs=1, uv_scale=0.04
            )
            add_beveled_box(
                bm, uv, (0.6, 6.8, 0.9),
                rz @ Matrix.Translation((137.7, 0.0, 14.8)),
                mat_idx=MAT_COOL, bevel_w=0.0, segs=1, uv_scale=0.06
            )

    # 1C. Four Exact-Azimuth Monumental Armored Imperial Causeway Portal Bays
    for pid, px, py in CAUSEWAY_PORTALS:
        ang = math.atan2(py, px)
        rz = Matrix.Rotation(ang, 4, "Z")
        # Outer seawall causeway pier apron dipping underwater
        add_tapered_prism(
            bm, uv, (42.0, 38.0), (34.0, 34.0), -9.5, 6.0,
            rz @ Matrix.Translation((143.0, 0.0, 0.0)),
            mat_idx=MAT_WET, bevel_w=0.65, segs=2, uv_scale=0.018
        )
        # Clean armored causeway road-deck floor slab spanning straight through portal throat!
        add_beveled_box(
            bm, uv, (46.0, 24.0, 2.0),
            rz @ Matrix.Translation((138.0, 0.0, 5.6)),
            mat_idx=MAT_STEEL, bevel_w=0.14, segs=1, uv_scale=0.025
        )
        # Flanking massive beveled concrete blast wing-walls framing the causeway throat
        for sgn in (-1.0, 1.0):
            add_tapered_prism(
                bm, uv, (44.0, 11.5), (34.0, 8.2), 5.2, 23.8,
                rz @ Matrix.Translation((134.0, sgn * 16.0, 0.0)),
                mat_idx=MAT_CONC, bevel_w=0.55, segs=2, uv_scale=0.016, x_shift_top=-3.0
            )
            add_tapered_prism(
                bm, uv, (12.0, 5.2), (8.0, 3.6), 5.6, 22.0,
                rz @ Matrix.Translation((153.5, sgn * 13.8, 0.0)),
                mat_idx=MAT_ARMOR, bevel_w=0.35, segs=2, uv_scale=0.022
            )
            add_beveled_box(
                bm, uv, (3.2, 0.7, 7.2),
                rz @ Matrix.Translation((151.0, sgn * 10.6, 11.4)),
                mat_idx=MAT_AMBER, bevel_w=0.0, segs=1, uv_scale=0.08
            )
        # Heavy overhanging armored bridge lintel roof spanning across causeway track
        add_tapered_prism(
            bm, uv, (38.0, 42.5), (30.0, 36.5), 18.8, 25.6,
            rz @ Matrix.Translation((132.5, 0.0, 0.0)),
            mat_idx=MAT_ARMOR, bevel_w=0.55, segs=2, uv_scale=0.016, x_shift_top=-2.2
        )
        # Deep dark recessed armored blast-door tunnel bulkhead
        add_beveled_box(
            bm, uv, (10.0, 22.5, 13.8),
            rz @ Matrix.Translation((120.0, 0.0, 12.6)),
            mat_idx=MAT_STEEL, bevel_w=0.25, segs=1, uv_scale=0.025
        )
        add_beveled_box(
            bm, uv, (1.2, 15.0, 1.3),
            rz @ Matrix.Translation((125.1, 0.0, 17.6)),
            mat_idx=MAT_COOL, bevel_w=0.0, segs=1, uv_scale=0.06
        )

    # 1D. Second Stepped Circular Concrete Fortress Terrace (Z = 10.0 .. 30.2m, R = 122 -> 95.5m)
    tier2_prof = [
        (122.0, 10.0),
        (117.0, 14.0),
        (106.5, 27.5),
        (103.5, 29.8),
        (95.5, 30.2),
    ]
    add_revolved_profile(
        bm, uv, tier2_prof, segs=48, mat_idx=MAT_CONC, cap_bot=False, cap_top=True,
        u_tiles=18.0, v_scale=0.016, phase_rad=oct_phase, chamfer_oct=0.28, smooth=True
    )
    add_revolved_profile(
        bm, uv, [(106.2, 26.2), (104.2, 26.8), (104.2, 29.0), (105.8, 29.6)],
        segs=48, mat_idx=MAT_STEEL, cap_bot=False, cap_top=False, u_tiles=20.0, v_scale=0.028, smooth=True
    )

    # 12 Radial Recessed Armored Bunker Casemates on Tier 2
    for k in range(12):
        ang = k * (2.0 * math.pi / 12.0) + (math.pi / 12.0)
        rz = Matrix.Rotation(ang, 4, "Z")
        add_tapered_prism(
            bm, uv, (15.0, 26.0), (10.0, 22.0), 9.6, 26.2,
            rz @ Matrix.Translation((110.5, 0.0, 0.0)),
            mat_idx=MAT_ARMOR, bevel_w=0.45, segs=2, uv_scale=0.018, x_shift_top=-2.4
        )
        add_beveled_box(
            bm, uv, (4.2, 17.5, 7.6),
            rz @ Matrix.Translation((115.6, 0.0, 18.0)),
            mat_idx=MAT_STEEL, bevel_w=0.20, segs=1, uv_scale=0.03
        )
        add_beveled_box(
            bm, uv, (0.8, 13.8, 1.4),
            rz @ Matrix.Translation((117.5, 0.0, 19.6)),
            mat_idx=MAT_COOL if k % 3 != 0 else MAT_AMBER, bevel_w=0.0, segs=1, uv_scale=0.06
        )
        for dy in (-4.4, 0.0, 4.4):
            add_beveled_box(
                bm, uv, (2.2, 1.1, 7.4),
                rz @ Matrix.Translation((117.1, dy, 18.0)),
                mat_idx=MAT_STEEL, bevel_w=0.08, segs=1, uv_scale=0.04
            )

    # 1E. Third Inner Citadel Armored Plinth & Sloped Glacis Skirt (Z = 29.5 .. 68.5m)
    plinth_conc_prof = [
        (96.0, 29.5),
        (92.0, 32.5),
        (78.5, 47.0),
        (74.5, 49.0),
    ]
    add_revolved_profile(
        bm, uv, plinth_conc_prof, segs=32, mat_idx=MAT_CONC, cap_bot=False, cap_top=True,
        u_tiles=14.0, v_scale=0.016, phase_rad=oct_phase, chamfer_oct=0.52, smooth=False
    )
    plinth_steel_prof = [
        (74.8, 48.2),
        (71.5, 51.0),
        (59.0, 62.5),
        (51.5, 68.5),
    ]
    add_revolved_profile(
        bm, uv, plinth_steel_prof, segs=32, mat_idx=MAT_ARMOR, cap_bot=False, cap_top=True,
        u_tiles=12.0, v_scale=0.016, phase_rad=oct_phase, chamfer_oct=0.62, smooth=False
    )
    add_revolved_profile(
        bm, uv, [(77.0, 46.6), (74.0, 47.2), (74.0, 50.4), (75.5, 51.0)],
        segs=32, mat_idx=MAT_STEEL, cap_bot=False, cap_top=False,
        u_tiles=14.0, v_scale=0.025, phase_rad=oct_phase, chamfer_oct=0.52, smooth=False
    )

    # 8 Colossal Sweeping Sloped Fortress Glacis Buttresses (embedded deep & flush!)
    for k in range(8):
        ang = k * (math.pi / 4.0) + oct_phase
        is_primary = (k % 2 == 0)
        rz = Matrix.Rotation(ang, 4, "Z")
        w_bot = 18.0 if is_primary else 12.6
        w_top = 11.2 if is_primary else 7.8
        d_bot = 38.0 if is_primary else 26.0
        d_top = 18.0 if is_primary else 12.0
        r_mid = 74.0 if is_primary else 72.5
        add_tapered_prism(
            bm, uv, (d_bot, w_bot), (d_top, w_top), 27.0, 69.5,
            rz @ Matrix.Translation((r_mid, 0.0, 0.0)),
            mat_idx=MAT_ARMOR if is_primary else MAT_CONC,
            bevel_w=0.65, segs=2, uv_scale=0.015, x_shift_top=-19.0
        )
        # Flush armored outer glacis spine cap (follows exact slope of buttress!)
        add_tapered_prism(
            bm, uv, (12.0, w_bot * 0.44), (6.8, w_top * 0.44), 27.5, 68.8,
            rz @ Matrix.Translation((r_mid + d_bot * 0.42, 0.0, 0.0)),
            mat_idx=MAT_STEEL, bevel_w=0.35, segs=2, uv_scale=0.022, x_shift_top=-26.0
        )

    # 4 Monumental Recessed Citadel Lower Entry & Docking Alcoves on Cardinal Faces (Z = 29..56m)
    for k in range(4):
        ang = k * (math.pi / 2.0)
        rz = Matrix.Rotation(ang, 4, "Z")
        add_tapered_prism(
            bm, uv, (16.0, 32.0), (10.5, 25.0), 29.0, 56.5,
            rz @ Matrix.Translation((79.5, 0.0, 0.0)),
            mat_idx=MAT_ARMOR, bevel_w=0.55, segs=2, uv_scale=0.016, x_shift_top=-11.5
        )
        add_beveled_box(
            bm, uv, (5.0, 20.0, 12.2),
            rz @ Matrix.Translation((81.5, 0.0, 40.8)),
            mat_idx=MAT_STEEL, bevel_w=0.22, segs=1, uv_scale=0.028
        )
        add_beveled_box(
            bm, uv, (0.8, 16.4, 1.9),
            rz @ Matrix.Translation((83.8, 0.0, 43.0)),
            mat_idx=MAT_COOL, bevel_w=0.0, segs=1, uv_scale=0.06
        )
        for dy in (-5.2, 0.0, 5.2):
            add_beveled_box(
                bm, uv, (2.2, 1.2, 11.6),
                rz @ Matrix.Translation((83.3, dy, 40.8)),
                mat_idx=MAT_STEEL, bevel_w=0.08, segs=1, uv_scale=0.04
            )

    # -----------------------------------------------------------------------
    # ZONE 2: ICONIC ROGUE ONE CONTINUOUSLY TAPERING CHISELED MONOLITHIC SPIRE
    #         Z = 64.0m .. 348.0m
    #         Note: Positive tilt_y = +math.atan(dr/dz) leans inward matching taper!
    # -----------------------------------------------------------------------

    # 2A. Core Continuously Tapering Chamfered Monolithic Shaft
    shaft_segments = [
        (64.0, 146.5, 10),
        (161.5, 236.5, 9),
        (249.5, 312.5, 8),
        (321.5, 348.5, 4),
    ]
    for z_lo, z_hi, n_st in shaft_segments:
        prof = []
        for i in range(n_st + 1):
            z = z_lo + (z_hi - z_lo) * (float(i) / float(n_st))
            prof.append((citadel_shaft_radius(z), z))
        r_b0 = citadel_shaft_radius(z_lo)
        r_t1 = citadel_shaft_radius(z_hi)
        prof_bev = [(r_b0 - 1.4, z_lo - 0.8)] + prof + [(r_t1 - 1.4, z_hi + 0.8)]
        add_revolved_profile(
            bm, uv, prof_bev, segs=32, mat_idx=MAT_ARMOR, cap_bot=True, cap_top=True,
            u_tiles=10.0, v_scale=0.014, phase_rad=oct_phase, chamfer_oct=0.68, smooth=False
        )

    # 2B. Three Deeply Recessed Mechanical Cutaway Shadow Galleries
    cutaways = [
        (146.0, 162.0, 4.8, True),
        (236.0, 250.0, 4.2, True),
        (312.0, 322.0, 3.6, False),
    ]
    for zc0, zc1, depth_in, has_vp in cutaways:
        zm = 0.5 * (zc0 + zc1)
        rc = citadel_shaft_radius(zm)
        r_in = rc - depth_in
        add_revolved_profile(
            bm, uv, [(r_in, zc0 - 0.6), (r_in - 0.5, zm), (r_in, zc1 + 0.6)],
            segs=32, mat_idx=MAT_STEEL, cap_bot=False, cap_top=False,
            u_tiles=12.0, v_scale=0.025, phase_rad=oct_phase, chamfer_oct=0.50, smooth=False
        )
        for k in range(16):
            ang = k * (math.pi / 8.0) + (math.pi / 16.0)
            rz = Matrix.Rotation(ang, 4, "Z")
            add_beveled_box(
                bm, uv, (depth_in + 1.4, 2.2 if k % 2 == 0 else 1.1, (zc1 - zc0) + 1.2),
                rz @ Matrix.Translation((r_in + depth_in * 0.45, 0.0, zm)),
                mat_idx=MAT_STEEL, bevel_w=0.14, segs=1, uv_scale=0.03
            )
        if has_vp:
            add_revolved_profile(
                bm, uv, [(r_in + 0.45, zm - 1.5), (r_in + 0.45, zm + 1.5)],
                segs=32, mat_idx=MAT_COOL, cap_bot=False, cap_top=False,
                u_tiles=14.0, v_scale=0.18, phase_rad=oct_phase, chamfer_oct=0.45, smooth=False
            )
        for z_lip in (zc0, zc1):
            rl = citadel_shaft_radius(z_lip)
            add_revolved_profile(
                bm, uv,
                [(rl - 1.5, z_lip - 1.1), (rl + 1.6, z_lip - 0.5), (rl + 1.6, z_lip + 0.5), (rl - 1.5, z_lip + 1.1)],
                segs=32, mat_idx=MAT_STEEL, cap_bot=False, cap_top=False,
                u_tiles=12.0, v_scale=0.03, phase_rad=oct_phase, chamfer_oct=0.68, smooth=False
            )

    # 2C. FOUR COLOSSAL SWEEPING MULTI-TIERED TRIANGULAR ARMORED FIN-BUTTRESSES
    fin_tiers = [
        (60.0, 150.0, 14.5, 8.8, 8.4, 6.2, 3.2, 2.3),
        (146.0, 242.0, 9.8, 5.8, 6.4, 4.8, 2.5, 1.8),
        (238.0, 344.0, 6.6, 3.4, 5.0, 3.3, 2.0, 1.2),
    ]
    for k in range(4):
        ang = k * (math.pi / 2.0) + math.pi / 4.0
        rz = Matrix.Rotation(ang, 4, "Z")
        for ti, (fz0, fz1, pb, pt, wib, wit, wob, wot) in enumerate(fin_tiers):
            z_pts = [fz0 + (fz1 - fz0) * (float(i) / 8.0) for i in range(9)]

            def _prof_fn(z, _z0=fz0, _z1=fz1, _pb=pb, _pt=pt, _wib=wib, _wit=wit, _wob=wob, _wot=wot):
                t = (z - _z0) / max(1.0, _z1 - _z0)
                rc = citadel_shaft_radius(z)
                prot = _pb * (1.0 - t) + _pt * t
                w_in = _wib * (1.0 - t) + _wit * t
                w_out = _wob * (1.0 - t) + _wot * t
                return (rc - 2.4, rc + prot * 0.62, rc + prot, w_in, w_in * 0.78, w_out)

            add_lofted_fin_rib(bm, uv, z_pts, _prof_fn, rz, mat_outer=MAT_ARMOR, mat_side=MAT_STEEL, uv_scale=0.016)

            rc_top = citadel_shaft_radius(fz1)
            add_tapered_prism(
                bm, uv, (pt + 3.6, wit * 1.85), (pt * 0.55, wit * 1.20), fz1 - 1.2, fz1 + 5.8,
                rz @ Matrix.Translation((rc_top + pt * 0.36, 0.0, 0.0)),
                mat_idx=MAT_STEEL, bevel_w=0.28, segs=2, uv_scale=0.025, x_shift_top=-pt * 0.28
            )
            if ti < 2:
                add_beveled_box(
                    bm, uv, (1.2, wot * 1.35, 1.1),
                    rz @ Matrix.Translation((rc_top + pt + 0.05, 0.0, fz1 - 2.2)),
                    mat_idx=MAT_AMBER, bevel_w=0.0, segs=1, uv_scale=0.08
                )

    # 2D. FOUR CARDINAL RECESSED VERTICAL DATA-VAULT CHANNELS & ARMOR CHEEK RIBS
    for k in range(4):
        ang = k * (math.pi / 2.0)
        rz = Matrix.Rotation(ang, 4, "Z")

        for sgn in (-1.0, 1.0):
            z_pts = [66.0 + (344.0 - 66.0) * (float(i) / 14.0) for i in range(15)]

            def _cheek_fn(z):
                t = (z - 66.0) / (344.0 - 66.0)
                rc = citadel_shaft_radius(z)
                prot = 4.2 * (1.0 - t * 0.42)
                w_in = 3.2 * (1.0 - t * 0.35)
                w_out = 1.6 * (1.0 - t * 0.35)
                return (rc - 2.0, rc + prot * 0.60, rc + prot, w_in, w_in * 0.78, w_out)

            rz_off = rz @ Matrix.Rotation(sgn * math.radians(7.8), 4, "Z")
            add_lofted_fin_rib(bm, uv, z_pts, _cheek_fn, rz_off, mat_outer=MAT_ARMOR, mat_side=MAT_STEEL, uv_scale=0.018)

        # Dark vertical elevator/data-vault channel spine & flush cool-cyan slit segments
        # FIXED SIGN: tilt_y = +math.atan(slope_r) tilts +Z toward -X (inward!) matching the taper!
        for z_lo, z_hi in [(70.0, 143.0), (165.0, 233.0), (253.0, 309.0), (324.0, 345.0)]:
            zm = 0.5 * (z_lo + z_hi)
            zh = z_hi - z_lo
            rc = citadel_shaft_radius(zm)
            slope_r = (citadel_shaft_radius(z_hi) - citadel_shaft_radius(z_lo)) / max(1.0, zh)
            tilt_y = math.atan(slope_r)
            xf_ch = rz @ Matrix.Translation((rc + 0.55, 0.0, zm)) @ Matrix.Rotation(tilt_y, 4, "Y")
            add_beveled_box(
                bm, uv, (2.6, 4.4, zh), xf_ch,
                mat_idx=MAT_STEEL, bevel_w=0.14, segs=1, uv_scale=0.030
            )
            xf_sl = rz @ Matrix.Translation((rc + 1.82, 0.0, zm)) @ Matrix.Rotation(tilt_y, 4, "Y")
            add_beveled_box(
                bm, uv, (0.36, 1.30, zh * 0.86), xf_sl,
                mat_idx=MAT_COOL, bevel_w=0.0, segs=1, uv_scale=0.045
            )
            n_ties = max(2, int(zh // 14.0))
            for ti in range(n_ties):
                zt = z_lo + (float(ti) + 0.5) * (zh / float(n_ties))
                rt = citadel_shaft_radius(zt)
                add_beveled_box(
                    bm, uv, (2.8, 5.2, 1.35),
                    rz @ Matrix.Translation((rt + 1.25, 0.0, zt)) @ Matrix.Rotation(tilt_y, 4, "Y"),
                    mat_idx=MAT_STEEL, bevel_w=0.10, segs=1, uv_scale=0.04
                )

    # 2E. FLUSH LAYERED ARCHITECTURAL HULL ARMOR PLATES & MICRO-SLIT OBSERVATION STRIPS
    #     All plates hug the exact tapered facet angle (tilt_y = +math.atan(slope_r)!)
    rng_hull = random.Random(20161216)
    for k in range(8):
        ang = k * (math.pi / 4.0) + (math.pi / 8.0)
        rz = Matrix.Rotation(ang, 4, "Z")
        for seg_idx, (z_lo, z_hi) in enumerate([(69.0, 143.5), (164.5, 233.5), (252.5, 309.5)]):
            n_rows = 3 if seg_idx < 2 else 2
            row_h = (z_hi - z_lo) / float(n_rows)
            for ri in range(n_rows):
                za = z_lo + ri * row_h + 1.2
                zb = za + row_h - 2.4
                zm = 0.5 * (za + zb)
                r_bot = citadel_shaft_radius(za)
                r_top = citadel_shaft_radius(zb)
                rc = 0.5 * (r_bot + r_top)
                slope_r = (r_top - r_bot) / max(1.0, zb - za)
                tilt_y = math.atan(slope_r)
                bay_w_bot = r_bot * 0.37
                bay_w_top = r_top * 0.37
                # Use a flush tapered prism aligned to exact wall slope so ZERO corner ever pokes out!
                slab_out = 1.05 + rng_hull.uniform(0.15, 0.55)
                slab_thick = 3.2  # embedded cleanly 2m deep into hull wall!
                add_tapered_prism(
                    bm, uv,
                    (slab_thick, bay_w_bot * rng_hull.uniform(0.76, 0.90)),
                    (slab_thick, bay_w_top * rng_hull.uniform(0.76, 0.90)),
                    za, zb,
                    rz @ Matrix.Translation((r_bot + slab_out - slab_thick * 0.5, 0.0, 0.0)),
                    mat_idx=MAT_ARMOR, bevel_w=0.22, segs=1, uv_scale=0.018,
                    x_shift_top=(r_top - r_bot)
                )
                # Horizontal armored shadow louver bar + thin cool architectural observation slit
                if (ri + k) % 2 == 0:
                    z_bar = za + (zb - za) * 0.16
                    r_bar = citadel_shaft_radius(z_bar)
                    bw_bar = r_bar * 0.30
                    xf_lou = rz @ Matrix.Translation((r_bar + slab_out + 0.10, 0.0, z_bar)) @ Matrix.Rotation(tilt_y, 4, "Y")
                    add_beveled_box(
                        bm, uv, (1.4, bw_bar, 2.0), xf_lou,
                        mat_idx=MAT_STEEL, bevel_w=0.08, segs=1, uv_scale=0.04
                    )
                    xf_win = rz @ Matrix.Translation((r_bar + slab_out + 0.72, 0.0, z_bar)) @ Matrix.Rotation(tilt_y, 4, "Y")
                    add_beveled_box(
                        bm, uv, (0.30, bw_bar * 0.84, 0.88), xf_win,
                        mat_idx=MAT_COOL, bevel_w=0.0, segs=1, uv_scale=0.07
                    )

    # 2F. TWO CANTILEVERED MID-SHAFT IMPERIAL SHUTTLE LANDING LEDGES & HANGAR RECESSES
    shuttle_ledges = [
        (151.5, math.radians(-115.0), 17.5, 24.5),  # Lower-mid shuttle landing pad (SSW)
        (241.0, math.radians(65.0), 14.0, 21.0),    # Upper-mid shuttle arrival ledge (ENE)
    ]
    for z_pad, ang_p, proj_l, pad_w in shuttle_ledges:
        rc = citadel_shaft_radius(z_pad)
        rz = Matrix.Rotation(ang_p, 4, "Z")
        add_tapered_prism(
            bm, uv, (proj_l + 8.0, pad_w * 0.82), (proj_l + 10.5, pad_w), z_pad - 3.6, z_pad,
            rz @ Matrix.Translation((rc + proj_l * 0.38, 0.0, 0.0)),
            mat_idx=MAT_ARMOR, bevel_w=0.35, segs=2, uv_scale=0.022
        )
        add_beveled_box(
            bm, uv, (proj_l + 4.5, pad_w * 0.88, 0.75),
            rz @ Matrix.Translation((rc + proj_l * 0.42, 0.0, z_pad + 0.32)),
            mat_idx=MAT_STEEL, bevel_w=0.14, segs=1, uv_scale=0.03
        )
        for sy in (-pad_w * 0.34, 0.0, pad_w * 0.34):
            p_wall = rz @ Vector((rc - 3.5, sy, z_pad - 14.5))
            p_tip = rz @ Vector((rc + proj_l * 0.82, sy, z_pad - 2.6))
            add_cylinder_between(bm, uv, p_wall, p_tip, 1.35, 0.95, segs=12, mat_idx=MAT_STEEL, cap=True)
        # Flanking armored hangar blast-door jambs + recessed dark hangar bay (embedded cleanly into shaft!)
        add_tapered_prism(
            bm, uv, (8.0, pad_w * 0.74), (6.5, pad_w * 0.68), z_pad, z_pad + 11.2,
            rz @ Matrix.Translation((rc - 2.2, 0.0, 0.0)),
            mat_idx=MAT_ARMOR, bevel_w=0.28, segs=1, uv_scale=0.024
        )
        add_beveled_box(
            bm, uv, (3.6, pad_w * 0.56, 8.8),
            rz @ Matrix.Translation((rc + 0.2, 0.0, z_pad + 4.8)),
            mat_idx=MAT_STEEL, bevel_w=0.16, segs=1, uv_scale=0.03
        )
        add_beveled_box(
            bm, uv, (0.8, pad_w * 0.72, 0.65),
            rz @ Matrix.Translation((rc + proj_l * 0.86, 0.0, z_pad + 0.58)),
            mat_idx=MAT_AMBER, bevel_w=0.0, segs=1, uv_scale=0.08
        )
        add_beveled_box(
            bm, uv, (0.6, pad_w * 0.44, 1.1),
            rz @ Matrix.Translation((rc + 1.9, 0.0, z_pad + 8.6)),
            mat_idx=MAT_COOL, bevel_w=0.0, segs=1, uv_scale=0.06
        )

    # -----------------------------------------------------------------------
    # ZONE 3: ANGULAR CANTILEVERED BRUTALIST COMMAND RING & DATA VAULT CROWN
    #         Z = 344.0m .. 390.0m (Sleek angular Imperial collar, NO bulbous dome!)
    # -----------------------------------------------------------------------

    # 3A. 16 Sharp Slanted Underside Cantilever Structural Gusset Fins (Z = 334..354.5m)
    for k in range(16):
        ang = k * (math.pi / 8.0) + (math.pi / 16.0)
        rz = Matrix.Rotation(ang, 4, "Z")
        is_maj = (k % 2 == 0)
        add_tapered_prism(
            bm, uv,
            (5.2 if is_maj else 4.0, 2.3 if is_maj else 1.4),
            (12.2 if is_maj else 10.2, 1.9 if is_maj else 1.2),
            335.0 if is_maj else 340.0,
            354.5,
            rz @ Matrix.Translation((25.8, 0.0, 0.0)),
            mat_idx=MAT_ARMOR if is_maj else MAT_STEEL,
            bevel_w=0.18, segs=1, uv_scale=0.025, x_shift_top=3.0
        )

    # 3B. Lower Faceted Brutalist Command Deck Collar (Z = 349.5 .. 357.8m, R_max = 33.8m)
    cmd_bot_prof = [
        (24.4, 349.5),
        (32.0, 352.2),
        (33.8, 353.8),
        (33.8, 357.2),
        (30.8, 357.8),
    ]
    add_revolved_profile(
        bm, uv, cmd_bot_prof, segs=32, mat_idx=MAT_ARMOR, cap_bot=True, cap_top=True,
        u_tiles=12.0, v_scale=0.020, phase_rad=oct_phase, chamfer_oct=0.66, smooth=False
    )
    add_revolved_profile(
        bm, uv, [(33.4, 356.2), (36.0, 356.5), (36.0, 357.4), (33.4, 357.4)],
        segs=32, mat_idx=MAT_STEEL, cap_bot=False, cap_top=True,
        u_tiles=14.0, v_scale=0.04, phase_rad=oct_phase, chamfer_oct=0.62, smooth=False
    )
    add_revolved_profile(
        bm, uv, [(35.6, 358.8), (36.0, 359.0), (35.6, 359.2), (35.4, 359.0)],
        segs=32, mat_idx=MAT_STEEL, cap_bot=False, cap_top=False, phase_rad=oct_phase, chamfer_oct=0.62, smooth=False
    )

    # 3C. Deeply Recessed Panoramic Armored Command Bridge Visor Gallery (Z = 357.5 .. 363.2m)
    add_revolved_profile(
        bm, uv, [(30.4, 357.4), (30.0, 363.3)],
        segs=32, mat_idx=MAT_COOL, cap_bot=False, cap_top=False,
        u_tiles=12.0, v_scale=0.16, phase_rad=oct_phase, chamfer_oct=0.62, smooth=False
    )
    for k in range(32):
        ang = k * (math.pi / 16.0)
        rz = Matrix.Rotation(ang, 4, "Z")
        w_m = 1.85 if k % 4 == 0 else 0.78
        add_tapered_prism(
            bm, uv, (2.6, w_m), (3.3, w_m * 0.92), 357.2, 363.6,
            rz @ Matrix.Translation((31.6, 0.0, 0.0)),
            mat_idx=MAT_ARMOR if k % 4 == 0 else MAT_STEEL,
            bevel_w=0.08, segs=1, uv_scale=0.04, x_shift_top=0.42
        )

    # 3D. Razor-Sharp Overhanging Brutalist Upper Command Brow Cornice (Z = 363.0 .. 372.5m)
    cmd_top_prof = [
        (30.2, 363.0),
        (34.8, 364.2),
        (35.2, 368.4),
        (32.8, 370.8),
        (29.2, 372.2),
    ]
    add_revolved_profile(
        bm, uv, cmd_top_prof, segs=32, mat_idx=MAT_ARMOR, cap_bot=False, cap_top=True,
        u_tiles=12.0, v_scale=0.020, phase_rad=oct_phase, chamfer_oct=0.68, smooth=False
    )

    # 8 Cantilevered Corner Tactical Sensor & Crimson Aviation Marker Outriggers
    for k in range(8):
        ang = k * (math.pi / 4.0) + oct_phase
        rz = Matrix.Rotation(ang, 4, "Z")
        add_beveled_box(
            bm, uv, (4.4, 3.0, 3.4),
            rz @ Matrix.Translation((36.2, 0.0, 366.5)),
            mat_idx=MAT_STEEL, bevel_w=0.16, segs=1, uv_scale=0.04
        )
        add_cylinder_between(
            bm, uv, rz @ Vector((37.6, 0.0, 368.0)), rz @ Vector((37.6, 0.0, 370.6)),
            0.32, 0.22, segs=12, mat_idx=MAT_STEEL
        )
        add_revolved_profile(
            bm, uv, [(0.05, 370.5), (0.64, 371.0), (0.64, 371.8), (0.05, 372.2)],
            segs=16, mat_idx=MAT_RED, xform=rz @ Matrix.Translation((37.6, 0.0, 0.0)), cap_bot=False, cap_top=False
        )

    # 3E. Stepped Octagonal Data-Vault Roof Bastion & Armored Parapet Deck (Z = 372.0 .. 388.5m)
    vault_crown_prof = [
        (29.4, 371.8),
        (28.2, 381.0),
        (26.2, 382.6),
        (25.6, 387.5),
        (24.4, 388.5),
    ]
    add_revolved_profile(
        bm, uv, vault_crown_prof, segs=32, mat_idx=MAT_ARMOR, cap_bot=False, cap_top=True,
        u_tiles=10.0, v_scale=0.020, phase_rad=oct_phase, chamfer_oct=0.70, smooth=False
    )
    roof_parapet_prof = [
        (25.4, 387.4),
        (26.2, 388.2),
        (26.2, 391.4),
        (24.6, 391.4),
        (24.6, 388.2),
    ]
    add_revolved_profile(
        bm, uv, roof_parapet_prof, segs=32, mat_idx=MAT_STEEL, cap_bot=False, cap_top=False,
        u_tiles=12.0, v_scale=0.04, phase_rad=oct_phase, chamfer_oct=0.70, smooth=False
    )
    # 16 Flush Tapered External Data-Vault Heat-Sink Radiator Fins & Embedded Cyan Data Bus Ports
    for k in range(16):
        ang = k * (math.pi / 8.0)
        rz = Matrix.Rotation(ang, 4, "Z")
        add_tapered_prism(
            bm, uv, (4.4, 1.4), (3.8, 1.2), 372.0, 381.2,
            rz @ Matrix.Translation((28.6, 0.0, 0.0)),
            mat_idx=MAT_STEEL, bevel_w=0.10, segs=1, uv_scale=0.04, x_shift_top=-1.1
        )
        if k % 2 == 0:
            add_tapered_prism(
                bm, uv, (3.8, 5.6), (3.2, 5.0), 382.4, 387.2,
                rz @ Matrix.Translation((26.2, 0.0, 0.0)),
                mat_idx=MAT_STEEL, bevel_w=0.12, segs=1, uv_scale=0.04, x_shift_top=-0.4
            )
            add_beveled_box(
                bm, uv, (0.45, 3.8, 0.90),
                rz @ Matrix.Translation((27.7, 0.0, 384.8)),
                mat_idx=MAT_COOL, bevel_w=0.0, segs=1, uv_scale=0.06
            )

    # -----------------------------------------------------------------------
    # ZONE 4: ICONIC ROGUE ONE ROOFTOP TRANSMISSION DECK, GIANT 46m ANGLED
    #         CIRCULAR PARABOLIC DISH, STRUCTURAL CRADLE & ALIGNMENT GANTRY
    #         Z = 388.0m .. 454.0m
    # -----------------------------------------------------------------------

    # 4A. Crisp Multi-Stepped Brutalist Roof Data-Vault Penthouse (offset cleanly behind dish!)
    pent_xf = Matrix.Translation((-7.5, 4.5, 0.0)) @ Matrix.Rotation(math.radians(-22.0), 4, "Z")
    add_tapered_prism(
        bm, uv, (18.5, 20.5), (15.0, 16.5), 388.0, 402.0,
        pent_xf, mat_idx=MAT_ARMOR, bevel_w=0.40, segs=2, uv_scale=0.024
    )
    add_tapered_prism(
        bm, uv, (13.2, 14.2), (11.0, 11.8), 401.5, 407.5,
        pent_xf, mat_idx=MAT_STEEL, bevel_w=0.28, segs=2, uv_scale=0.028
    )
    # Deeply recessed dark visor frame + glowing cyan control bridge slit on SW face of penthouse
    add_beveled_box(
        bm, uv, (12.6, 2.2, 3.2),
        pent_xf @ Matrix.Translation((0.0, -8.8, 396.2)),
        mat_idx=MAT_STEEL, bevel_w=0.12, segs=1, uv_scale=0.04
    )
    add_beveled_box(
        bm, uv, (10.4, 0.5, 1.5),
        pent_xf @ Matrix.Translation((0.0, -9.85, 396.2)),
        mat_idx=MAT_COOL, bevel_w=0.0, segs=1, uv_scale=0.07
    )
    for dx_m in (-3.2, 0.0, 3.2):
        add_beveled_box(
            bm, uv, (0.55, 0.85, 2.4),
            pent_xf @ Matrix.Translation((dx_m, -9.7, 396.2)),
            mat_idx=MAT_STEEL, bevel_w=0.04, segs=1
        )

    # Rooftop armored data-tape upload terminal kiosk right beneath the dish!
    kiosk_xf = Matrix.Translation((9.5, -14.8, 0.0)) @ Matrix.Rotation(math.radians(-28.0), 4, "Z")
    add_tapered_prism(
        bm, uv, (6.8, 5.6), (5.2, 4.4), 388.0, 394.6,
        kiosk_xf, mat_idx=MAT_ARMOR, bevel_w=0.22, segs=1, uv_scale=0.032
    )
    add_beveled_box(
        bm, uv, (3.2, 0.9, 2.4),
        kiosk_xf @ Matrix.Translation((0.0, -2.5, 391.8)),
        mat_idx=MAT_STEEL, bevel_w=0.08, segs=1
    )
    add_beveled_box(
        bm, uv, (2.4, 0.35, 1.4),
        kiosk_xf @ Matrix.Translation((0.0, -2.9, 391.8)),
        mat_idx=MAT_COOL, bevel_w=0.0, segs=1, uv_scale=0.08
    )

    # 4B. Heavy Rotating Azimuth Ring & Massive Twin Structural A-Frame Dish Cradle
    dish_base_xy = Vector((7.8, -5.2, 388.5))
    dish_az_rad = math.radians(-114.0)   # Dish faces SSW-SW toward wide lagoon & close-up camera!
    dish_elev_from_z = math.radians(52.0)  # Tilted 38 deg above horizon
    dish_az_mat = Matrix.Rotation(dish_az_rad, 4, "Z")

    az_prof = [
        (10.8, 388.0),
        (10.8, 394.2),
        (9.6, 395.8),
        (9.6, 400.2),
        (8.6, 401.6),
    ]
    add_revolved_profile(
        bm, uv, az_prof, segs=32, mat_idx=MAT_STEEL,
        xform=Matrix.Translation((dish_base_xy.x, dish_base_xy.y, 0.0)),
        cap_bot=False, cap_top=True, u_tiles=6.0, v_scale=0.035, smooth=True
    )

    dish_pivot = Vector((dish_base_xy.x, dish_base_xy.y, 419.5))
    for sgn in (-1.0, 1.0):
        p_f_bot = Matrix.Translation((dish_base_xy.x, dish_base_xy.y, 0.0)) @ dish_az_mat @ Vector((4.6, sgn * 8.2, 399.5))
        p_r_bot = Matrix.Translation((dish_base_xy.x, dish_base_xy.y, 0.0)) @ dish_az_mat @ Vector((-6.0, sgn * 8.2, 399.5))
        p_trun = Matrix.Translation(dish_pivot) @ dish_az_mat @ Vector((0.0, sgn * 8.0, 0.0))
        add_cylinder_between(bm, uv, p_f_bot, p_trun, 1.50, 1.22, segs=16, mat_idx=MAT_STEEL, cap=True)
        add_cylinder_between(bm, uv, p_r_bot, p_trun, 1.70, 1.22, segs=16, mat_idx=MAT_STEEL, cap=True)
        # Horizontal tie-brace across A-frame mid-height
        add_cylinder_between(bm, uv, p_f_bot.lerp(p_trun, 0.45), p_r_bot.lerp(p_trun, 0.45), 0.72, 0.72, segs=12, mat_idx=MAT_STEEL)
        add_beveled_box(
            bm, uv, (4.6, 3.0, 4.6),
            Matrix.Translation(p_trun) @ dish_az_mat,
            mat_idx=MAT_ARMOR, bevel_w=0.24, segs=2, uv_scale=0.035
        )
    p_ax0 = Matrix.Translation(dish_pivot) @ dish_az_mat @ Vector((0.0, -9.4, 0.0))
    p_ax1 = Matrix.Translation(dish_pivot) @ dish_az_mat @ Vector((0.0, 9.4, 0.0))
    add_cylinder_between(bm, uv, p_ax0, p_ax1, 1.72, 1.72, segs=24, mat_idx=MAT_STEEL, cap=True)

    for sgn in (-1.0, 1.0):
        p_hyd0 = Matrix.Translation((dish_base_xy.x, dish_base_xy.y, 0.0)) @ dish_az_mat @ Vector((-5.2, sgn * 4.4, 400.2))
        p_hyd1 = Matrix.Translation(dish_pivot) @ dish_az_mat @ Matrix.Rotation(dish_elev_from_z, 4, "Y") @ Vector((-7.2, sgn * 4.4, 2.5))
        add_cylinder_between(bm, uv, p_hyd0, p_hyd1, 0.70, 0.54, segs=16, mat_idx=MAT_ARMOR, cap=True)

    # 4C. THE GIANT 46m-DIAMETER PARABOLIC IMPERIAL TRANSMISSION DISH!
    dish_xf = (
        Matrix.Translation(dish_pivot)
        @ dish_az_mat
        @ Matrix.Rotation(dish_elev_from_z, 4, "Y")
        @ Matrix.Translation((0.0, 0.0, 5.4))
    )
    add_hero_parabolic_dish(
        bm, uv, dish_xf, radius=23.0, depth=6.6, segs=48, rings=8,
        mat_dish=MAT_DISH, mat_steel=MAT_STEEL, mat_armor=MAT_ARMOR, mat_emit=MAT_COOL
    )

    # 4D. ICONIC ROGUE ONE EXPOSED CANTILEVERED ALIGNMENT GANTRY BRIDGE & CONSOLE POD!
    gantry_ang = math.radians(-38.0)
    gantry_rot = Matrix.Rotation(gantry_ang, 4, "Z")
    gantry_origin = Matrix.Translation((17.8, -14.0, 389.0)) @ gantry_rot
    gantry_len = 26.5

    add_beveled_box(
        bm, uv, (gantry_len, 3.8, 0.85),
        gantry_origin @ Matrix.Translation((gantry_len * 0.5, 0.0, 0.0)),
        mat_idx=MAT_STEEL, bevel_w=0.08, segs=1, uv_scale=0.05
    )
    for sgn in (-1.0, 1.0):
        add_beveled_box(
            bm, uv, (gantry_len, 0.48, 1.55),
            gantry_origin @ Matrix.Translation((gantry_len * 0.5, sgn * 1.95, -0.35)),
            mat_idx=MAT_ARMOR, bevel_w=0.06, segs=1, uv_scale=0.05
        )
        add_beveled_box(
            bm, uv, (gantry_len, 0.16, 0.18),
            gantry_origin @ Matrix.Translation((gantry_len * 0.5, sgn * 1.92, 1.68)),
            mat_idx=MAT_STEEL, bevel_w=0.0, segs=1
        )
        add_beveled_box(
            bm, uv, (gantry_len, 0.14, 0.14),
            gantry_origin @ Matrix.Translation((gantry_len * 0.5, sgn * 1.92, 0.96)),
            mat_idx=MAT_STEEL, bevel_w=0.0, segs=1
        )
        for pi in range(9):
            px_g = 1.4 + pi * ((gantry_len - 2.8) / 8.0)
            p0 = gantry_origin @ Vector((px_g, sgn * 1.92, 0.35))
            p1 = gantry_origin @ Vector((px_g, sgn * 1.92, 1.74))
            add_cylinder_between(bm, uv, p0, p1, 0.10, 0.09, segs=8, mat_idx=MAT_STEEL)

        # Heavy underside truss girder + cross-bracing anchored into Data Vault wall
        p_root = gantry_origin @ Vector((-2.4, sgn * 2.2, -16.5))
        p_mid = gantry_origin @ Vector((gantry_len * 0.52, sgn * 1.8, -0.8))
        p_end = gantry_origin @ Vector((gantry_len * 0.88, sgn * 1.8, -0.8))
        add_cylinder_between(bm, uv, p_root, p_mid, 0.54, 0.44, segs=12, mat_idx=MAT_STEEL)
        add_cylinder_between(bm, uv, p_root, p_end, 0.48, 0.38, segs=12, mat_idx=MAT_STEEL)

    # Transverse underside truss ties between the two angled gantry braces
    for frac in (0.35, 0.68):
        pl = gantry_origin @ Vector((-2.4, -2.2, -16.5)).lerp(Vector((gantry_len * 0.88, -1.8, -0.8)), frac)
        pr = gantry_origin @ Vector((-2.4, 2.2, -16.5)).lerp(Vector((gantry_len * 0.88, 1.8, -0.8)), frac)
        add_cylinder_between(bm, uv, pl, pr, 0.32, 0.32, segs=8, mat_idx=MAT_STEEL)

    # Dish Alignment Control Platform & Manual Override Console Pod at precipitous tip!
    tip_xf = gantry_origin @ Matrix.Translation((gantry_len + 2.2, 0.0, 0.2))
    add_beveled_box(bm, uv, (6.4, 7.0, 1.2), tip_xf, mat_idx=MAT_ARMOR, bevel_w=0.18, segs=1, uv_scale=0.04)
    add_tapered_prism(
        bm, uv, (3.2, 3.8), (2.2, 3.0), 0.6, 3.5,
        tip_xf @ Matrix.Translation((1.1, 0.0, 0.0)),
        mat_idx=MAT_STEEL, bevel_w=0.14, segs=1, uv_scale=0.05
    )
    add_beveled_box(
        bm, uv, (0.9, 2.2, 1.1),
        tip_xf @ Matrix.Translation((0.2, 0.0, 2.6)),
        mat_idx=MAT_COOL, bevel_w=0.0, segs=1, uv_scale=0.08
    )
    add_beveled_box(
        bm, uv, (0.6, 1.2, 0.5),
        tip_xf @ Matrix.Translation((2.4, 0.0, 3.6)),
        mat_idx=MAT_AMBER, bevel_w=0.0, segs=1, uv_scale=0.08
    )

    # -----------------------------------------------------------------------
    # ZONE 5: ASYMMETRIC SUMMIT COMMS, TELEMETRY & LIGHTNING MASTS
    #         Primary mast tip reaches EXACT Z = 480.0m!
    # -----------------------------------------------------------------------

    # 5A. Primary Master Communications Spire (X=-11.0, Y=+6.5, Top Z=480.0m)
    m1_xf = Matrix.Translation((PRIMARY_MAST_XY[0], PRIMARY_MAST_XY[1], 0.0))
    m1_base_prof = [
        (5.2, 388.0),
        (4.4, 408.0),
        (3.6, 410.5),
        (2.9, 424.0),
        (2.1, 426.5),
    ]
    add_revolved_profile(
        bm, uv, m1_base_prof, segs=24, mat_idx=MAT_ARMOR, xform=m1_xf,
        cap_bot=False, cap_top=True, u_tiles=4.0, v_scale=0.03, chamfer_oct=0.45, smooth=False
    )
    m1_spire_prof = [
        (1.95, 426.0),
        (1.60, 442.0),
        (2.00, 443.2),
        (1.26, 444.5),
        (0.92, 461.0),
        (1.18, 462.0),
        (0.66, 463.2),
        (0.36, 478.2),
    ]
    add_revolved_profile(
        bm, uv, m1_spire_prof, segs=24, mat_idx=MAT_STEEL, xform=m1_xf,
        cap_bot=False, cap_top=True, u_tiles=3.0, v_scale=0.05, smooth=True
    )
    add_revolved_profile(
        bm, uv, [(0.34, 478.2), (0.86, 478.85), (0.78, 479.6), (0.04, PRIMARY_MAST_TOP_Z)],
        segs=24, mat_idx=MAT_RED, xform=m1_xf, cap_bot=False, cap_top=False, smooth=True
    )
    for z_bar, span_b, ang_b in [(432.0, 14.0, 22.0), (446.5, 11.4, 112.0), (460.0, 8.8, 22.0), (470.5, 6.2, 112.0)]:
        r_b = Matrix.Rotation(math.radians(ang_b), 4, "Z")
        add_beveled_box(
            bm, uv, (span_b, 0.72, 0.72),
            m1_xf @ Matrix.Translation((0.0, 0.0, z_bar)) @ r_b,
            mat_idx=MAT_STEEL, bevel_w=0.08, segs=1, uv_scale=0.08
        )
        for sgn in (-1.0, 1.0):
            add_cylinder_between(
                bm, uv,
                m1_xf @ (r_b @ Vector((sgn * span_b * 0.46, 0.0, z_bar - 2.6))),
                m1_xf @ (r_b @ Vector((sgn * span_b * 0.46, 0.0, z_bar + 2.6))),
                0.24, 0.16, segs=12, mat_idx=MAT_ARMOR
            )

    # 5B. Secondary Shield-Gate Telemetry Mast (X=-4.8, Y=+14.5, Top Z=456.0m)
    m2_xf = Matrix.Translation((SECONDARY_MAST_XY[0], SECONDARY_MAST_XY[1], 0.0))
    m2_prof = [
        (3.8, 388.0),
        (3.0, 410.0),
        (2.3, 412.0),
        (1.55, 430.0),
        (1.88, 431.2),
        (1.05, 432.6),
        (0.58, 454.4),
    ]
    add_revolved_profile(
        bm, uv, m2_prof, segs=24, mat_idx=MAT_STEEL, xform=m2_xf,
        cap_bot=False, cap_top=True, u_tiles=3.0, v_scale=0.05, smooth=True
    )
    add_revolved_profile(
        bm, uv, [(0.32, 454.4), (0.76, 455.0), (0.68, 455.6), (0.04, SECONDARY_MAST_TOP_Z)],
        segs=24, mat_idx=MAT_RED, xform=m2_xf, cap_bot=False, cap_top=False, smooth=True
    )
    for z_lk in (408.0, 424.0):
        add_cylinder_between(
            bm, uv,
            Vector((PRIMARY_MAST_XY[0], PRIMARY_MAST_XY[1], z_lk)),
            Vector((SECONDARY_MAST_XY[0], SECONDARY_MAST_XY[1], z_lk)),
            0.55, 0.48, segs=12, mat_idx=MAT_STEEL
        )
    sub_dish_xf = (
        m2_xf
        @ Matrix.Translation((1.8, -1.8, 434.0))
        @ Matrix.Rotation(math.radians(-68.0), 4, "Z")
        @ Matrix.Rotation(math.radians(56.0), 4, "Y")
    )
    add_revolved_profile(
        bm, uv,
        [(0.12, 0.0), (1.4, 0.16), (2.8, 0.65), (4.2, 1.45), (4.4, 1.65), (4.0, 1.10), (2.2, 0.25), (0.2, -0.35)],
        segs=24, mat_idx=MAT_DISH, xform=sub_dish_xf, cap_bot=True, cap_top=False, u_tiles=4.0, v_scale=0.08, smooth=True
    )

    # 5C. Tertiary Tactical Sensor Whip Mast (X=-15.5, Y=-5.5, Top Z=426.0m)
    m3_xf = Matrix.Translation((TERTIARY_MAST_XY[0], TERTIARY_MAST_XY[1], 0.0))
    add_revolved_profile(
        bm, uv, [(2.6, 388.0), (2.0, 405.0), (1.30, 406.5), (0.82, 417.0), (0.34, TERTIARY_MAST_TOP_Z)],
        segs=24, mat_idx=MAT_STEEL, xform=m3_xf, cap_bot=False, cap_top=True, smooth=True
    )
    add_beveled_box(
        bm, uv, (7.2, 0.55, 0.55),
        m3_xf @ Matrix.Translation((0.0, 0.0, 415.5)) @ Matrix.Rotation(math.radians(45.0), 4, "Z"),
        mat_idx=MAT_ARMOR, bevel_w=0.06, segs=1
    )

    # -----------------------------------------------------------------------
    # Finalize Mesh, Apply Crisp Edge-Split Normals & Export glTF 2.0 GLB
    # -----------------------------------------------------------------------
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("ScarifCitadelTowerFilmAAA")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("ScarifCitadelTower", mesh)
    for m in mats:
        obj.data.materials.append(m)
    bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)

    mod_es = obj.modifiers.new(name="EdgeSplit", type="EDGE_SPLIT")
    mod_es.use_edge_angle = True
    mod_es.split_angle = math.radians(38.0)
    mod_es.use_edge_sharp = False
    bpy.ops.object.modifier_apply(modifier="EdgeSplit")

    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    tris = sum(max(0, len(p.vertices) - 2) for p in obj.data.polygons)
    verts_co = np.array([v.co[:] for v in obj.data.vertices], dtype=np.float32)
    bmin = verts_co.min(axis=0).tolist()
    bmax = verts_co.max(axis=0).tolist()
    bsize = (verts_co.max(axis=0) - verts_co.min(axis=0)).tolist()

    out_glb = os.path.join(repo_root, "assets", "env", "scarif_citadel_tower_aaa.glb")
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
        export_jpeg_quality=90,
    )
    size_kb = os.path.getsize(out_glb) / 1024.0
    stats = {
        "glb": out_glb,
        "tris": int(tris),
        "verts": int(len(obj.data.vertices)),
        "size_kb": round(size_kb, 1),
        "bbox_min_blender": [round(x, 2) for x in bmin],
        "bbox_max_blender": [round(x, 2) for x in bmax],
        "bbox_size_blender": [round(x, 2) for x in bsize],
        "primary_beacon_gltf": [PRIMARY_MAST_XY[0], PRIMARY_MAST_TOP_Z + 0.2, -PRIMARY_MAST_XY[1]],
        "secondary_beacon_gltf": [SECONDARY_MAST_XY[0], SECONDARY_MAST_TOP_Z + 0.2, -SECONDARY_MAST_XY[1]],
    }
    print("CITADEL_FILM_AAA_STATS=" + json.dumps(stats))
    with open(os.path.join(scratch_dir, "citadel_film_stats.json"), "w", encoding="ascii") as f:
        json.dump(stats, f, indent=2)
    return out_glb, stats


# ===========================================================================
# 6. Blender EEVEE 3-Shot Inspection Studio (Re-imports Exported GLB!)
# ===========================================================================

def render_eevee_inspection_shots(glb_path, scratch_dir):
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=glb_path)

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1440
    scene.render.resolution_y = 960
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"

    # Bright tropical Scarif daylight sky environment
    world = bpy.data.worlds.new("ScarifStudioWorld")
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
    sky.sun_elevation = math.radians(28.0)
    sky.sun_rotation = math.radians(125.0)
    if hasattr(sky, "air_density"):
        sky.air_density = 1.15
    if hasattr(sky, "dust_density"):
        sky.dust_density = 0.85
    bg.inputs["Strength"].default_value = 0.40
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out_w.inputs["Surface"])

    sun_d = bpy.data.lights.new("ScarifSun", type="SUN")
    sun_d.energy = 2.6
    sun_d.color = (1.0, 0.96, 0.88)
    sun = bpy.data.objects.new("ScarifSun", sun_d)
    sun.rotation_euler = (math.radians(52.0), math.radians(10.0), math.radians(-128.0))
    bpy.context.collection.objects.link(sun)

    fill_d = bpy.data.lights.new("LagoonBounce", type="SUN")
    fill_d.energy = 0.55
    fill_d.color = (0.42, 0.82, 0.92)
    fill = bpy.data.objects.new("LagoonBounce", fill_d)
    fill.rotation_euler = (math.radians(115.0), 0.0, math.radians(52.0))
    bpy.context.collection.objects.link(fill)

    bpy.ops.mesh.primitive_plane_add(size=5000.0, location=(0.0, 0.0, 0.0))
    water_obj = bpy.context.active_object
    water_obj.name = "LagoonPlane"
    w_mat = bpy.data.materials.new("LagoonWater")
    w_mat.use_nodes = True
    w_bsdf = w_mat.node_tree.nodes.get("Principled BSDF")
    w_bsdf.inputs["Base Color"].default_value = (0.02, 0.36, 0.48, 1.0)
    w_bsdf.inputs["Roughness"].default_value = 0.16
    w_bsdf.inputs["Metallic"].default_value = 0.04
    water_obj.data.materials.append(w_mat)

    cam_d = bpy.data.cameras.new("InspectCam")
    cam_d.clip_start = 1.0
    cam_d.clip_end = 8000.0
    cam = bpy.data.objects.new("InspectCam", cam_d)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam

    # 3 Mandatory Blender Close-Up & Silhouette Verification Angles (in Blender Z-up coords)
    shots = [
        # 1. Full 490m Rogue One silhouette from SSW lagoon approach (full base to Z=480m beacon tip!)
        ("blender_01_full_silhouette.png", (-280.0, -890.0, 210.0), (0.0, 0.0, 232.0), 38.0),
        # 2. Hero close-up on upper tapered shaft, brutalist command collar, giant angled dish, gantry & masts!
        ("blender_02_dish_crown_closeup.png", (-95.0, -168.0, 416.0), (4.0, -2.0, 412.0), 42.0),
        # 3. Hero close-up on colossal stepped fortress base, wet seawall, buttresses & causeway portals!
        ("blender_03_fortress_base_closeup.png", (-148.0, -315.0, 74.0), (0.0, -60.0, 28.0), 42.0),
    ]
    os.makedirs(scratch_dir, exist_ok=True)
    for fname, cpos, ctgt, lens_mm in shots:
        cam_d.lens = lens_mm
        cam.location = Vector(cpos)
        direction = Vector(ctgt) - cam.location
        cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        out_png = os.path.join(scratch_dir, fname)
        scene.render.filepath = out_png
        bpy.ops.render.render(write_still=True)
        print("RENDERED_BLENDER=" + out_png)


def main():
    repo_root, scratch_dir, skip_render = parse_args()
    os.makedirs(scratch_dir, exist_ok=True)
    glb_path, stats = build_scarif_citadel_film_aaa(repo_root, scratch_dir)
    if not skip_render:
        render_eevee_inspection_shots(glb_path, scratch_dir)
    print("BUILD_SCARIF_CITADEL_FILM_AAA=DONE")


if __name__ == "__main__":
    main()
