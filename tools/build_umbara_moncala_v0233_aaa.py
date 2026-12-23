#!/usr/bin/env python3
"""
Build Wave 2 Film-Reference AAA Environment Hero GLB Assets for Omega Squadrons v0.23.3:
  1. assets/env/umbara_flora.glb         (The Clone Wars S4 Umbara Shadow World bioluminescent grove)
  2. assets/env/mon_cala_coral_city.glb  (Clone Wars / Rogue Squadron Dac Pearl-Coral Bio-City)

Both assets are exported as self-contained Y-up glTF 2.0 GLBs with packed 2K/1K procedural PBR
JPEG textures (Albedo, Normal, ORM, Emissive) and ZERO loose external texture files left in assets/env/.

Also re-imports both exported GLBs into Blender 5.3 EEVEE and renders a 2x2 high-resolution
studio verification contact sheet to:
  scratch/v0233_wave2_umbara_moncala_sheet.png

Usage:
  blender --background --python tools/build_umbara_moncala_v0233_aaa.py -- [--out-root <repo>] [--studio-out <png>] [--skip-render]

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
from mathutils import Matrix, Vector
from PIL import Image, ImageDraw, ImageFont


DEFAULT_STUDIO_OUT = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0233_wave2_umbara_moncala_sheet.png"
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
        out += amp * _tileable_noise(size, p, seed + o * 31)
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


def generate_umbara_textures(tex_dir):
    """
    Generate 4 bespoke PBR texture sets for Umbara Bioluminescent Shadow-Tree Grove:
      1. UmbaraBark (2K): Dark wet charcoal-indigo ridged alien bark with damp cyan-teal crevice lichen.
      2. UmbaraCanopy (1K): Dark translucent-looking indigo-teal canopy with crisp glowing cyan-aqua
                            radial veins (#24e0ff) & deep-indigo luminous rim (#4468ff).
      3. UmbaraSporeGlow (512): Bioluminescent cyan-turquoise fluted spore pods & lantern tips.
      4. UmbaraUndergrowth (1K): Dark wet shadow-moss & glowing teal-veined alien fern fronds.
    """
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}

    # -----------------------------------------------------------------------
    # 1. 2K UMBARA BARK (Dark wet charcoal-indigo gnarled ridged bark)
    # -----------------------------------------------------------------------
    S = 2048
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    fbm_mac = _fbm_tileable(S, 8, 5, seed=7101)
    fbm_mid = _fbm_tileable(S, 24, 4, seed=7123)
    fbm_mic = _fbm_tileable(S, 96, 3, seed=7151)
    streaks = _make_vertical_streaks(S, freq_x=44, seed=7177)

    warp = (fbm_mac - 0.5) * 0.24 + (fbm_mid - 0.5) * 0.065
    ridge_phase = (xx * 20.0 + warp * 8.5) * math.pi * 2.0
    primary_ridge = np.power(0.5 + 0.5 * np.sin(ridge_phase), 0.68)
    fine_ridge = 0.5 + 0.5 * np.sin((xx * 64.0 + warp * 14.0) * math.pi * 2.0)
    cross_crack = np.power(np.maximum(0.0, np.sin((yy * 12.0 + fbm_mid * 3.0) * math.pi * 2.0)), 9.0)

    bark_h = np.clip(
        0.54 * primary_ridge
        + 0.18 * fine_ridge
        + 0.16 * fbm_mid
        + 0.12 * streaks
        - 0.26 * cross_crack
        + (fbm_mic - 0.5) * 0.10,
        0.0,
        1.0,
    )
    crevice = np.clip((0.38 - bark_h) / 0.38, 0.0, 1.0)
    crest = np.clip((bark_h - 0.58) / 0.42, 0.0, 1.0)

    # Rich wet obsidian-indigo fissures -> cool slate-indigo ridges -> damp teal crevice moss
    c_crev = np.array([0.045, 0.060, 0.120], dtype=np.float32)
    c_mid = np.array([0.145, 0.175, 0.290], dtype=np.float32)
    c_crest = np.array([0.275, 0.325, 0.470], dtype=np.float32)
    c_moss = np.array([0.095, 0.36, 0.44], dtype=np.float32)

    bark_alb = c_crev[None, None, :] * (1.0 - bark_h[..., None]) + c_mid[None, None, :] * bark_h[..., None]
    bark_alb = bark_alb * (1.0 - crest[..., None] * 0.62) + c_crest * (crest[..., None] * 0.62)
    moss_m = np.clip(crevice * np.clip(fbm_mac - 0.40, 0.0, 1.0) * 2.1, 0.0, 0.55)
    bark_alb = bark_alb * (1.0 - moss_m[..., None]) + c_moss * moss_m[..., None]
    bark_alb *= (0.90 + 0.20 * (fbm_mic[..., None] - 0.5))

    bark_nrm = _height_to_normal(bark_h, strength=4.5)
    bark_ao = np.clip(0.30 + 0.70 * bark_h - cross_crack * 0.24, 0.24, 1.0)
    # Wet Umbaran mist sheen on ridge crests so gnarled flutes catch moonlight crisply!
    bark_rgh = np.clip(0.72 - crest * 0.38 + crevice * 0.16 + (fbm_mid - 0.5) * 0.10 - streaks * 0.08, 0.28, 0.88)
    bark_met = np.clip(0.06 + crest * 0.09, 0.03, 0.18)
    bark_orm = np.stack([bark_ao, bark_rgh, bark_met], axis=-1)

    paths["bark_alb"] = os.path.join(tex_dir, "umbara_bark_alb.jpg")
    paths["bark_nrm"] = os.path.join(tex_dir, "umbara_bark_nrm.jpg")
    paths["bark_orm"] = os.path.join(tex_dir, "umbara_bark_orm.jpg")
    _save_jpg(np.clip(bark_alb * 255.0, 6, 238).astype(np.uint8), paths["bark_alb"], 90)
    _save_jpg(bark_nrm, paths["bark_nrm"], 90)
    _save_jpg(np.clip(bark_orm * 255.0, 0, 255).astype(np.uint8), paths["bark_orm"], 88)

    # -----------------------------------------------------------------------
    # 2. 1K UMBARA CANOPY (Scalloped Bioluminescent Jellyfish/Umbrella Dome)
    #    u in [0..1] = 1 scallop lobe period (center rib at u=0.5);
    #    uv_v = 1 - yy: 0=apex, 0.68=scalloped rim, 0.78..1.0=vaulted gill underside
    # -----------------------------------------------------------------------
    SC = 1024
    yyc, xxc = np.mgrid[0:SC, 0:SC].astype(np.float32) / float(SC)
    uv_v = 1.0 - yyc
    fbm_c1 = _fbm_tileable(SC, 8, 4, seed=7201)
    fbm_c2 = _fbm_tileable(SC, 32, 3, seed=7229)

    du_center = np.abs(xxc - 0.5) * 2.0
    wob = (fbm_c1 - 0.5) * 0.038

    # Razor-crisp delicate bioluminescent primary radial vein + delicate capillary branches
    main_vein = np.exp(-((np.abs(du_center + wob)) / 0.036) ** 2) * np.clip(uv_v * 3.8, 0.18, 1.0)
    main_halo = np.exp(-((np.abs(du_center + wob)) / 0.105) ** 2) * 0.36 * np.clip(uv_v * 2.5, 0.1, 1.0)

    fork1_u = np.clip((uv_v - 0.18) * 1.15, 0.0, 0.78)
    fork1 = (
        np.exp(-((np.abs(du_center - fork1_u + wob * 0.8)) / 0.022) ** 2)
        * np.clip((uv_v - 0.16) / 0.06, 0.0, 1.0)
        * (uv_v < 0.75).astype(np.float32)
    )
    fork2_u = np.clip((uv_v - 0.38) * 1.38, 0.0, 0.90)
    fork2 = (
        np.exp(-((np.abs(du_center - fork2_u - wob * 0.6)) / 0.018) ** 2)
        * np.clip((uv_v - 0.36) / 0.06, 0.0, 1.0)
        * (uv_v < 0.75).astype(np.float32)
    )
    # Fine branching sub-veinlets + delicate cellular membrane spots
    seam_vein = np.exp(-((1.0 - du_center) / 0.032) ** 2) * np.clip((uv_v - 0.18) / 0.10, 0.0, 1.0) * (uv_v < 0.78).astype(np.float32)
    cell_web = np.power(0.5 + 0.5 * np.sin((uv_v * 30.0 + fbm_c1 * 1.6) * math.pi * 2.0), 6.0) * 0.24
    # Bioluminescent speckles scattered across the dark translucent dome
    specks = np.clip((fbm_c2 - 0.74) / 0.26, 0.0, 1.0) * (uv_v > 0.12).astype(np.float32) * (uv_v < 0.68).astype(np.float32) * 0.65

    # Soft translucent deep-indigo luminous rim (#4468ff) concentrated cleanly on outer margin lip
    rim_band = np.exp(-((uv_v - 0.70) / 0.065) ** 2)
    rim_edge_line = np.exp(-((uv_v - 0.72) / 0.020) ** 2)

    # Vaulted concave underside radial gills (uv_v > 0.76)
    under_mask = np.clip((uv_v - 0.76) / 0.06, 0.0, 1.0)
    gill_ribs = np.power(0.5 + 0.5 * np.cos(xxc * math.pi * 2.0 * 7.0), 2.8) * under_mask
    apex_glow = np.exp(-(uv_v / 0.11) ** 2) * 0.65

    vein_core = np.clip(main_vein + fork1 * 0.85 + fork2 * 0.72 + seam_vein * 0.45 + specks + apex_glow * 0.55, 0.0, 1.0)

    c_dome_deep = np.array([0.028, 0.048, 0.135], dtype=np.float32)
    c_dome_teal = np.array([0.055, 0.145, 0.285], dtype=np.float32)
    c_rim_ind = np.array([0.267, 0.408, 1.00], dtype=np.float32)   # #4468ff soft deep-indigo rim
    c_vein_cya = np.array([0.141, 0.878, 1.00], dtype=np.float32)  # #24e0ff glowing cyan-teal vein
    c_vein_hot = np.array([0.52, 0.96, 1.00], dtype=np.float32)

    # Dark translucent-looking deep-indigo canopy membrane contrasting sharply against glowing veins!
    cap_alb = c_dome_deep[None, None, :] * (1.0 - fbm_c1[..., None] * 0.45) + c_dome_teal * (fbm_c1[..., None] * 0.45)
    cap_alb = cap_alb * (1.0 - rim_band[..., None] * 0.62) + c_rim_ind * (rim_band[..., None] * 0.62)
    cap_alb = cap_alb * (1.0 - vein_core[..., None] * 0.90) + c_vein_cya * (vein_core[..., None] * 0.90)
    cap_alb = cap_alb * (1.0 - gill_ribs[..., None] * 0.74) + c_vein_cya * (gill_ribs[..., None] * 0.74)
    cap_alb *= (0.92 + 0.16 * (fbm_c2[..., None] - 0.5))

    cap_emi = (
        c_vein_cya[None, None, :] * (vein_core[..., None] * 0.95 + main_halo[..., None] * 0.45 + cell_web[..., None] * 0.35 + gill_ribs[..., None] * 0.78 + rim_edge_line[..., None] * 0.55)
        + c_vein_hot[None, None, :] * (np.power(main_vein, 2.0)[..., None] * 0.42)
        + c_rim_ind[None, None, :] * (rim_band[..., None] * 0.58 * (0.7 + 0.3 * fbm_c1[..., None]))
        + c_dome_teal[None, None, :] * (0.06 + 0.16 * under_mask[..., None])
    )
    cap_emi = np.clip(cap_emi, 0.0, 1.0)

    cap_h = (
        0.46
        + main_vein * 0.44
        + fork1 * 0.24
        + fork2 * 0.18
        + gill_ribs * 0.34
        + cell_web * 0.12
        + (fbm_c2 - 0.5) * 0.08
    )
    cap_nrm = _height_to_normal(cap_h, strength=3.6)
    cap_ao = np.clip(0.74 + 0.26 * vein_core - under_mask * 0.16 + gill_ribs * 0.18, 0.42, 1.0)
    cap_rgh = np.clip(0.32 - vein_core * 0.10 - rim_band * 0.06 + (fbm_c1 - 0.5) * 0.12, 0.18, 0.52)
    cap_met = np.full((SC, SC), 0.04, dtype=np.float32)
    cap_orm = np.stack([cap_ao, cap_rgh, cap_met], axis=-1)

    paths["canopy_alb"] = os.path.join(tex_dir, "umbara_canopy_alb.jpg")
    paths["canopy_nrm"] = os.path.join(tex_dir, "umbara_canopy_nrm.jpg")
    paths["canopy_orm"] = os.path.join(tex_dir, "umbara_canopy_orm.jpg")
    paths["canopy_emi"] = os.path.join(tex_dir, "umbara_canopy_emi.jpg")
    _save_jpg(np.clip(cap_alb * 255.0, 4, 250).astype(np.uint8), paths["canopy_alb"], 90)
    _save_jpg(cap_nrm, paths["canopy_nrm"], 90)
    _save_jpg(np.clip(cap_orm * 255.0, 0, 255).astype(np.uint8), paths["canopy_orm"], 88)
    _save_jpg(np.clip(cap_emi * 255.0, 0, 255).astype(np.uint8), paths["canopy_emi"], 90)

    # -----------------------------------------------------------------------
    # 3. 512 UMBARA SPORE GLOW (Rich saturated cyan-turquoise lantern pods)
    # -----------------------------------------------------------------------
    SG = 512
    yyg, xxg = np.mgrid[0:SG, 0:SG].astype(np.float32) / float(SG)
    gv = 1.0 - yyg
    fbm_g = _fbm_tileable(SG, 8, 4, seed=7309)

    flutes = 0.5 + 0.5 * np.cos(xxg * math.pi * 2.0 * 6.0)
    glow_prof = np.clip((gv - 0.10) / 0.70, 0.0, 1.0)
    belly_hot = np.exp(-((gv - 0.65) / 0.24) ** 2)

    c_sp_collar = np.array([0.06, 0.16, 0.36], dtype=np.float32)
    c_sp_cyan = np.array([0.08, 0.88, 1.00], dtype=np.float32)
    c_sp_core = np.array([0.36, 0.98, 1.00], dtype=np.float32)

    sp_alb = c_sp_collar[None, None, :] * (1.0 - glow_prof[..., None]) + c_sp_cyan * glow_prof[..., None]
    sp_alb = sp_alb * (1.0 - belly_hot[..., None] * 0.45) + c_sp_core * (belly_hot[..., None] * 0.45)
    sp_alb *= (0.82 + 0.26 * flutes[..., None] + 0.10 * (fbm_g[..., None] - 0.5))

    sp_emi = np.clip(
        c_sp_cyan[None, None, :] * (glow_prof[..., None] * (0.62 + 0.38 * flutes[..., None]))
        + c_sp_core[None, None, :] * (belly_hot[..., None] * 0.50 * (0.72 + 0.28 * fbm_g[..., None])),
        0.0,
        1.0,
    )
    sp_nrm = _height_to_normal(0.5 + flutes * 0.36 + (fbm_g - 0.5) * 0.16, strength=2.8)
    sp_orm = np.stack(
        [
            np.clip(0.80 + 0.20 * flutes, 0.58, 1.0),
            np.clip(0.22 - belly_hot * 0.06 + (fbm_g - 0.5) * 0.08, 0.14, 0.40),
            np.full((SG, SG), 0.04, dtype=np.float32),
        ],
        axis=-1,
    )
    paths["spore_alb"] = os.path.join(tex_dir, "umbara_spore_alb.jpg")
    paths["spore_nrm"] = os.path.join(tex_dir, "umbara_spore_nrm.jpg")
    paths["spore_orm"] = os.path.join(tex_dir, "umbara_spore_orm.jpg")
    paths["spore_emi"] = os.path.join(tex_dir, "umbara_spore_emi.jpg")
    _save_jpg(np.clip(sp_alb * 255.0, 6, 255).astype(np.uint8), paths["spore_alb"], 90)
    _save_jpg(sp_nrm, paths["spore_nrm"], 90)
    _save_jpg(np.clip(sp_orm * 255.0, 0, 255).astype(np.uint8), paths["spore_orm"], 88)
    _save_jpg(np.clip(sp_emi * 255.0, 0, 255).astype(np.uint8), paths["spore_emi"], 90)

    # -----------------------------------------------------------------------
    # 4. 1K UMBARA UNDERGROWTH (Dark wet shadow-moss & teal-veined alien ferns)
    # -----------------------------------------------------------------------
    SU = 1024
    yyu, xxu = np.mgrid[0:SU, 0:SU].astype(np.float32) / float(SU)
    uv_fu = np.abs(xxu - 0.5) * 2.0
    uv_fv = 1.0 - yyu
    fbm_u1 = _fbm_tileable(SU, 8, 4, seed=7401)
    fbm_u2 = _fbm_tileable(SU, 36, 3, seed=7433)

    f_mid = np.exp(-(uv_fu / 0.055) ** 2)
    lat_ph = uv_fv * 16.0 - uv_fu * 5.0
    f_lat = (
        np.power(np.maximum(0.0, np.cos(lat_ph * math.pi * 2.0)), 7.0)
        * (1.0 - f_mid)
        * (uv_fu < 0.90).astype(np.float32)
    )
    edge_glow = np.exp(-((1.0 - uv_fu) / 0.08) ** 2) * np.clip((uv_fv - 0.25) / 0.75, 0.0, 1.0)
    tip_glow = np.clip((uv_fv - 0.76) / 0.24, 0.0, 1.0)

    c_uf_deep = np.array([0.035, 0.090, 0.165], dtype=np.float32)
    c_uf_mid = np.array([0.070, 0.225, 0.315], dtype=np.float32)
    c_uf_vein = np.array([0.141, 0.878, 1.00], dtype=np.float32)
    c_uf_edge = np.array([0.24, 0.46, 0.98], dtype=np.float32)

    uf_mix = np.clip(uv_fv * 0.65 + (fbm_u1 - 0.5) * 0.35, 0.0, 1.0)
    uf_alb = c_uf_deep[None, None, :] * (1.0 - uf_mix[..., None]) + c_uf_mid * uf_mix[..., None]
    vein_u = np.clip(f_mid * 0.94 + f_lat * 0.54, 0.0, 1.0)
    uf_alb = uf_alb * (1.0 - vein_u[..., None] * 0.82) + c_uf_vein * (vein_u[..., None] * 0.82)
    uf_alb = uf_alb * (1.0 - edge_glow[..., None] * 0.45) + c_uf_edge * (edge_glow[..., None] * 0.45)
    uf_alb *= (0.90 + 0.18 * (fbm_u2[..., None] - 0.5))

    uf_emi = np.clip(
        c_uf_vein[None, None, :] * (f_mid[..., None] * 0.86 + f_lat[..., None] * 0.50 + tip_glow[..., None] * 0.36)
        + c_uf_edge[None, None, :] * (edge_glow[..., None] * 0.46),
        0.0,
        1.0,
    )
    uf_h = 0.48 + f_mid * 0.42 + f_lat * 0.24 + (fbm_u2 - 0.5) * 0.14
    uf_nrm = _height_to_normal(uf_h, strength=3.4)
    uf_orm = np.stack(
        [
            np.clip(0.55 + 0.45 * uv_fv - f_lat * 0.08, 0.40, 1.0),
            np.clip(0.40 - f_mid * 0.12 - uv_fv * 0.08 + (fbm_u1 - 0.5) * 0.14, 0.24, 0.70),
            np.full((SU, SU), 0.04, dtype=np.float32),
        ],
        axis=-1,
    )
    paths["under_alb"] = os.path.join(tex_dir, "umbara_under_alb.jpg")
    paths["under_nrm"] = os.path.join(tex_dir, "umbara_under_nrm.jpg")
    paths["under_orm"] = os.path.join(tex_dir, "umbara_under_orm.jpg")
    paths["under_emi"] = os.path.join(tex_dir, "umbara_under_emi.jpg")
    _save_jpg(np.clip(uf_alb * 255.0, 4, 245).astype(np.uint8), paths["under_alb"], 90)
    _save_jpg(uf_nrm, paths["under_nrm"], 90)
    _save_jpg(np.clip(uf_orm * 255.0, 0, 255).astype(np.uint8), paths["under_orm"], 88)
    _save_jpg(np.clip(uf_emi * 255.0, 0, 255).astype(np.uint8), paths["under_emi"], 90)

    return paths


def generate_moncala_textures(tex_dir):
    """
    Generate 4 bespoke PBR texture sets for Mon Calamari Pearl-Coral Bio-City:
      1. MonCalaPearlCoral (2K): Weathered warm pearl-white & seafoam-ivory ribbed organic
                                 bio-ceramic plating, smooth flowing panel lines, salt patina,
                                 Roughness 0.34..0.58.
      2. MonCalaDeepShell (1K): Muted slate-turquoise metallic structural coral ribs,
                                landing decks & sea-weathered bronze-teal accents.
      3. MonCalaHarborGlass (1K): Glossy dark-teal curved bio-dome glass with crisp warm-cyan
                                  & seafoam illuminated city window strips.
      4. MonCalaBeaconCyan (512): Bright glowing turquoise-cyan landing pad beacons & hydro-portals.
    """
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}

    # -----------------------------------------------------------------------
    # 1. 2K MON CALA PEARL CORAL (Warm sunlit pearl-white & seafoam-ivory ceramic)
    # -----------------------------------------------------------------------
    S = 2048
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    fbm_mac = _fbm_tileable(S, 8, 5, seed=8101)
    fbm_mid = _fbm_tileable(S, 28, 4, seed=8123)
    fbm_mic = _fbm_tileable(S, 96, 3, seed=8159)
    streaks = _make_vertical_streaks(S, freq_x=36, seed=8179)

    # Graceful flowing bio-ceramic shell bands (subtle sweeping curves, clean architectural elegance)
    flow_wave = 0.015 * np.sin(xx * math.pi * 2.0 * 2.0) + 0.006 * np.cos(xx * math.pi * 2.0 * 5.0)
    y_flow = (yy + flow_wave) % 1.0
    h_tier = (y_flow * 12.0) % 1.0
    h_seam = np.exp(-((h_tier - 0.030) / 0.012) ** 2)
    h_bevel = np.exp(-((h_tier - 0.068) / 0.020) ** 2) - 0.50 * np.exp(-((h_tier - 0.975) / 0.016) ** 2)

    tier_id = np.floor(((yy + flow_wave) % 1.0) * 12.0).astype(np.int64)
    stagger = ((tier_id % 2).astype(np.float32) * 0.5 + (tier_id % 3).astype(np.float32) * 0.19)
    x_flow = (xx * 8.0 + stagger + 0.12 * np.sin(yy * math.pi * 2.0 * 2.0)) % 1.0
    v_seam = np.exp(-((x_flow - 0.022) / 0.010) ** 2)
    v_bevel = np.exp(-((x_flow - 0.055) / 0.016) ** 2)

    flute_fine = 0.5 + 0.5 * np.sin((y_flow * 72.0) * math.pi * 2.0)
    col_id = np.floor((xx * 8.0 + stagger) % 8.0).astype(np.int64)
    plate_var = (_hash2(col_id, tier_id, seed=8191) - 0.5) * 0.075

    seam_all = np.clip(h_seam * 0.90 + v_seam * 0.72, 0.0, 1.0)
    bevel_all = np.clip(h_bevel * 0.65 + v_bevel * 0.40, -0.45, 1.0)

    drip_m = np.exp(-np.clip(h_tier - 0.025, 0.0, 1.0) * 6.0) * (0.35 + 0.65 * streaks)
    patina = np.clip(drip_m * 0.36 + np.clip(fbm_mac - 0.60, 0.0, 1.0) * 0.34, 0.0, 0.42)

    # Luminous sunlit Dac warm pearl-ivory & soft seafoam bio-ceramic palette
    c_pearl_warm = np.array([0.935, 0.910, 0.845], dtype=np.float32)
    c_seafoam = np.array([0.805, 0.885, 0.855], dtype=np.float32)
    c_ivory_hi = np.array([0.975, 0.960, 0.915], dtype=np.float32)
    c_salt_pat = np.array([0.56, 0.67, 0.65], dtype=np.float32)

    pmix = np.clip(0.52 + plate_var * 2.2 + (fbm_mac - 0.5) * 0.36 + 0.12 * np.sin(y_flow * math.pi * 6.0), 0.0, 1.0)
    p_alb = c_seafoam[None, None, :] * (1.0 - pmix[..., None]) + c_pearl_warm * pmix[..., None]
    p_alb = p_alb * (1.0 - patina[..., None] * 0.36) + c_salt_pat * (patina[..., None] * 0.36)
    p_alb *= (0.96 + 0.055 * flute_fine[..., None] + 0.055 * (fbm_mic[..., None] - 0.5))
    p_alb = p_alb * (1.0 - seam_all[..., None] * 0.32)
    p_alb = p_alb * (1.0 - np.clip(bevel_all[..., None], 0.0, 1.0) * 0.16) + c_ivory_hi * (np.clip(bevel_all[..., None], 0.0, 1.0) * 0.16)

    p_h = (
        0.56
        + plate_var * 0.36
        - seam_all * 0.62
        + bevel_all * 0.24
        + flute_fine * 0.10
        + (fbm_mid - 0.5) * 0.10
        + (fbm_mic - 0.5) * 0.05
    )
    p_nrm = _height_to_normal(p_h, strength=2.8)
    p_ao = np.clip(1.0 - seam_all * 0.36 - patina * 0.18, 0.38, 1.0)
    # Spec: Roughness 0.34 .. 0.58 (lustrous pearlescent ceramic)
    p_rgh = np.clip(
        0.40 + patina * 0.14 + seam_all * 0.12 - np.clip(bevel_all, 0.0, 1.0) * 0.05 + (fbm_mac - 0.5) * 0.10,
        0.34,
        0.58,
    )
    p_met = np.clip(0.14 - patina * 0.07 - seam_all * 0.06 + np.clip(bevel_all, 0.0, 1.0) * 0.06, 0.05, 0.24)
    p_orm = np.stack([p_ao, p_rgh, p_met], axis=-1)

    paths["pearl_alb"] = os.path.join(tex_dir, "moncala_pearl_alb.jpg")
    paths["pearl_nrm"] = os.path.join(tex_dir, "moncala_pearl_nrm.jpg")
    paths["pearl_orm"] = os.path.join(tex_dir, "moncala_pearl_orm.jpg")
    _save_jpg(np.clip(p_alb * 255.0, 18, 250).astype(np.uint8), paths["pearl_alb"], 90)
    _save_jpg(p_nrm, paths["pearl_nrm"], 90)
    _save_jpg(np.clip(p_orm * 255.0, 0, 255).astype(np.uint8), paths["pearl_orm"], 88)

    # -----------------------------------------------------------------------
    # 2. 1K MON CALA DEEP SHELL (Slate-turquoise metallic structural coral ribs & decks)
    # -----------------------------------------------------------------------
    SD = 1024
    yyd, xxd = np.mgrid[0:SD, 0:SD].astype(np.float32) / float(SD)
    fbm_d1 = _fbm_tileable(SD, 8, 5, seed=8209)
    fbm_d2 = _fbm_tileable(SD, 40, 3, seed=8231)
    str_d = _make_vertical_streaks(SD, freq_x=28, seed=8249)

    rib_h = np.exp(-((((yyd * 16.0) % 1.0) - 0.06) / 0.024) ** 2)
    rib_v = np.exp(-((((xxd * 12.0 + 0.05 * np.sin(yyd * math.pi * 4.0)) % 1.0) - 0.05) / 0.018) ** 2)
    deck_grooves = 0.5 + 0.5 * np.sin(xxd * math.pi * 2.0 * 48.0)
    d_seam = np.clip(rib_h * 0.88 + rib_v * 0.68, 0.0, 1.0)

    c_slate = np.array([0.145, 0.290, 0.345], dtype=np.float32)
    c_teal_hi = np.array([0.245, 0.445, 0.475], dtype=np.float32)
    c_bronze = np.array([0.42, 0.44, 0.34], dtype=np.float32)
    c_salt = np.array([0.68, 0.76, 0.74], dtype=np.float32)

    dmix = np.clip(0.46 + (fbm_d1 - 0.5) * 0.54 + (deck_grooves - 0.5) * 0.16, 0.0, 1.0)
    d_alb = c_slate[None, None, :] * (1.0 - dmix[..., None]) + c_teal_hi * dmix[..., None]
    brz_m = np.clip((fbm_d1 - 0.56) * 1.75, 0.0, 0.44)
    d_alb = d_alb * (1.0 - brz_m[..., None]) + c_bronze * brz_m[..., None]
    salt_d = np.clip((str_d - 0.64) * 1.35, 0.0, 0.26)
    d_alb = d_alb * (1.0 - salt_d[..., None] * 0.40) + c_salt * (salt_d[..., None] * 0.40)
    d_alb *= (1.0 - d_seam[..., None] * 0.38) * (0.94 + 0.12 * (fbm_d2[..., None] - 0.5))

    d_h = 0.55 - d_seam * 0.65 + deck_grooves * 0.14 + (fbm_d2 - 0.5) * 0.14
    d_nrm = _height_to_normal(d_h, strength=3.3)
    d_orm = np.stack(
        [
            np.clip(1.0 - d_seam * 0.40, 0.34, 1.0),
            np.clip(0.32 + d_seam * 0.18 + salt_d * 0.24 + (fbm_d1 - 0.5) * 0.12, 0.22, 0.68),
            np.clip(0.70 - salt_d * 0.30 - d_seam * 0.15 + brz_m * 0.10, 0.30, 0.86),
        ],
        axis=-1,
    )
    paths["shell_alb"] = os.path.join(tex_dir, "moncala_shell_alb.jpg")
    paths["shell_nrm"] = os.path.join(tex_dir, "moncala_shell_nrm.jpg")
    paths["shell_orm"] = os.path.join(tex_dir, "moncala_shell_orm.jpg")
    _save_jpg(np.clip(d_alb * 255.0, 10, 238).astype(np.uint8), paths["shell_alb"], 90)
    _save_jpg(d_nrm, paths["shell_nrm"], 90)
    _save_jpg(np.clip(d_orm * 255.0, 0, 255).astype(np.uint8), paths["shell_orm"], 88)

    # -----------------------------------------------------------------------
    # 3. 1K MON CALA HARBOR GLASS (Glossy dark-teal bio-dome glass +
    #    crisp warm-cyan & seafoam illuminated city window strips)
    # -----------------------------------------------------------------------
    SG = 1024
    yyg, xxg = np.mgrid[0:SG, 0:SG].astype(np.float32) / float(SG)
    gn = _fbm_tileable(SG, 12, 4, seed=8311)

    n_bays_x = 22.0
    n_decks_y = 5.0
    bx = (xxg * n_bays_x) % 1.0
    by = (yyg * n_decks_y) % 1.0
    bay_ix = np.floor(xxg * n_bays_x).astype(np.int64)
    bay_iy = np.floor(yyg * n_decks_y).astype(np.int64)

    cx_b = (bx - 0.5) * 2.0
    arch_top = 0.82 - 0.16 * (cx_b * cx_b)
    arch_bot = 0.20 + 0.08 * (cx_b * cx_b)
    in_pane = ((by > arch_bot) & (by < arch_top) & (np.abs(cx_b) < 0.84)).astype(np.float32)
    mullion = 1.0 - in_pane

    bay_rnd = _hash2(bay_ix, bay_iy, seed=8329)
    bay_lit = (bay_rnd > 0.22).astype(np.float32)
    bay_warm = (bay_rnd > 0.64).astype(np.float32)
    strip_glow = np.exp(-((by - 0.54) / 0.19) ** 2) * 0.72 + 0.28
    pane_glow = in_pane * bay_lit * strip_glow * (0.60 + 0.40 * gn)

    c_glass = np.array([0.04, 0.165, 0.235], dtype=np.float32)
    c_mull = np.array([0.15, 0.30, 0.35], dtype=np.float32)
    c_win_cyan = np.array([0.24, 0.94, 0.99], dtype=np.float32)
    c_win_foam = np.array([0.66, 0.99, 0.86], dtype=np.float32)

    win_col = c_win_cyan[None, None, :] * (1.0 - bay_warm[..., None]) + c_win_foam * bay_warm[..., None]
    g_emi = np.clip(win_col * pane_glow[..., None], 0.0, 1.0)
    g_alb = c_glass[None, None, :] * in_pane[..., None] + c_mull * mullion[..., None]
    g_alb = np.clip(g_alb + g_emi * 0.54, 0.02, 0.98)

    g_h = 0.35 * in_pane + 0.72 * mullion + (gn - 0.5) * 0.06
    g_nrm = _height_to_normal(g_h, strength=2.6)
    g_orm = np.stack(
        [
            np.clip(0.76 + 0.24 * in_pane, 0.65, 1.0),
            np.clip(0.11 * in_pane + 0.40 * mullion + (gn - 0.5) * 0.04, 0.08, 0.54),
            np.clip(0.38 * in_pane + 0.62 * mullion, 0.28, 0.76),
        ],
        axis=-1,
    )
    paths["glass_alb"] = os.path.join(tex_dir, "moncala_glass_alb.jpg")
    paths["glass_nrm"] = os.path.join(tex_dir, "moncala_glass_nrm.jpg")
    paths["glass_orm"] = os.path.join(tex_dir, "moncala_glass_orm.jpg")
    paths["glass_emi"] = os.path.join(tex_dir, "moncala_glass_emi.jpg")
    _save_jpg(np.clip(g_alb * 255.0, 4, 252).astype(np.uint8), paths["glass_alb"], 90)
    _save_jpg(g_nrm, paths["glass_nrm"], 90)
    _save_jpg(np.clip(g_orm * 255.0, 0, 255).astype(np.uint8), paths["glass_orm"], 88)
    _save_jpg(np.clip(g_emi * 255.0, 0, 255).astype(np.uint8), paths["glass_emi"], 90)

    # -----------------------------------------------------------------------
    # 4. 512 MON CALA BEACON CYAN (Glowing turquoise-cyan beacons & hydro-portals)
    # -----------------------------------------------------------------------
    SB = 512
    yyb, xxb = np.mgrid[0:SB, 0:SB].astype(np.float32) / float(SB)
    bn = _fbm_tileable(SB, 8, 3, seed=8401)
    lens_ribs = 0.82 + 0.18 * np.cos(xxb * math.pi * 2.0 * 16.0)
    center_hot = 0.65 + 0.35 * np.exp(-((yyb - 0.5) / 0.28) ** 2)

    c_b_cyan = np.array([0.12, 0.94, 1.00], dtype=np.float32)
    c_b_hot = np.array([0.66, 0.99, 1.00], dtype=np.float32)
    b_alb = (c_b_cyan[None, None, :] * 0.65 + c_b_hot * 0.35) * lens_ribs[..., None]
    b_emi = np.clip(
        (c_b_cyan[None, None, :] * (1.0 - center_hot[..., None] * 0.45) + c_b_hot * (center_hot[..., None] * 0.45))
        * lens_ribs[..., None]
        * (0.88 + 0.12 * bn[..., None]),
        0.0,
        1.0,
    )
    b_nrm = _height_to_normal(0.5 + 0.28 * lens_ribs, strength=2.2)
    b_orm = np.stack(
        [
            np.ones((SB, SB), dtype=np.float32),
            np.full((SB, SB), 0.16, dtype=np.float32),
            np.full((SB, SB), 0.10, dtype=np.float32),
        ],
        axis=-1,
    )
    paths["beacon_alb"] = os.path.join(tex_dir, "moncala_beacon_alb.jpg")
    paths["beacon_nrm"] = os.path.join(tex_dir, "moncala_beacon_nrm.jpg")
    paths["beacon_orm"] = os.path.join(tex_dir, "moncala_beacon_orm.jpg")
    paths["beacon_emi"] = os.path.join(tex_dir, "moncala_beacon_emi.jpg")
    _save_jpg(np.clip(b_alb * 255.0, 12, 255).astype(np.uint8), paths["beacon_alb"], 90)
    _save_jpg(b_nrm, paths["beacon_nrm"], 90)
    _save_jpg(np.clip(b_orm * 255.0, 0, 255).astype(np.uint8), paths["beacon_orm"], 88)
    _save_jpg(np.clip(b_emi * 255.0, 0, 255).astype(np.uint8), paths["beacon_emi"], 90)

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
# 3. Smooth Spline & Organic BMesh Primitives
# ===========================================================================

def _catmull_rom_resample(pts, total_samples):
    """Resample a 3D polyline smoothly using centripetal-like Catmull-Rom cubic interpolation."""
    n = len(pts)
    if n < 2 or total_samples <= n:
        return [Vector(p) for p in pts]
    ext = [pts[0] + (pts[0] - pts[1])] + list(pts) + [pts[-1] + (pts[-1] - pts[-2])]
    out = []
    segs = n - 1
    for i in range(total_samples):
        u = (i / float(total_samples - 1)) * segs
        idx = min(segs - 1, int(u))
        t = u - idx
        p0, p1, p2, p3 = ext[idx], ext[idx + 1], ext[idx + 2], ext[idx + 3]
        t2 = t * t
        t3 = t2 * t
        v = 0.5 * (
            (2.0 * p1)
            + (-p0 + p2) * t
            + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
            + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
        )
        out.append(v)
    return out


def _resample_scalar(vals, total_samples):
    """Smoothly linearly interpolate a scalar list to total_samples points."""
    n = len(vals)
    if n < 2 or total_samples <= 1:
        return list(vals)
    out = []
    for i in range(total_samples):
        u = (i / float(total_samples - 1)) * (n - 1)
        idx = min(n - 2, int(u))
        t = u - idx
        out.append(vals[idx] * (1.0 - t) + vals[idx + 1] * t)
    return out


def _parallel_frames(points):
    """Compute twist-free parallel-transport frames (T, N, B) along a 3D polyline."""
    n = len(points)
    tangents = []
    for i in range(n):
        if i == 0:
            t = points[1] - points[0]
        elif i == n - 1:
            t = points[-1] - points[-2]
        else:
            t = points[i + 1] - points[i - 1]
        if t.length < 1e-6:
            t = Vector((0.0, 0.0, 1.0))
        else:
            t = t.normalized()
        tangents.append(t)

    t0 = tangents[0]
    ref = Vector((1.0, 0.0, 0.0)) if abs(t0.x) < 0.85 else Vector((0.0, 1.0, 0.0))
    n0 = (ref - t0 * ref.dot(t0)).normalized()
    b0 = t0.cross(n0).normalized()

    frames = [(t0, n0, b0)]
    prev_t, prev_n = t0, n0
    for i in range(1, n):
        ti = tangents[i]
        axis = prev_t.cross(ti)
        al = axis.length
        if al > 1e-6:
            ang = math.acos(max(-1.0, min(1.0, prev_t.dot(ti))))
            rot = Matrix.Rotation(ang, 3, axis / al)
            ni = rot @ prev_n
            ni = (ni - ti * ni.dot(ti)).normalized()
        else:
            ni = prev_n
        bi = ti.cross(ni).normalized()
        frames.append((ti, ni, bi))
        prev_t, prev_n = ti, ni
    return frames


def add_organic_tube(
    bm,
    uv,
    points,
    radii,
    mat_idx,
    segs=16,
    flute_count=0,
    flute_amp=0.0,
    twist_rate=0.0,
    uv_u_rep=1.0,
    uv_v_scale=0.14,
    cap_start=False,
    cap_end=False,
    min_z_clamp=None,
    recalc_normals=True,
):
    """Loft a smooth organic fluted/twisted tube along 3D polyline points."""
    frames = _parallel_frames(points)
    rings = []
    arc_s = [0.0]
    for i in range(1, len(points)):
        arc_s.append(arc_s[-1] + (points[i] - points[i - 1]).length)

    for i, (pt, rad, (ti, ni, bi)) in enumerate(zip(points, radii, frames)):
        s = arc_s[i]
        ring = []
        for k in range(segs):
            th = (2.0 * math.pi * k) / float(segs)
            r_mod = 1.0
            if flute_count > 0 and flute_amp > 0.0:
                r_mod += flute_amp * math.cos(flute_count * th + twist_rate * s)
            rr = max(0.015, rad * r_mod)
            pos = pt + (ni * math.cos(th) + bi * math.sin(th)) * rr
            if min_z_clamp is not None and pos.z < min_z_clamp:
                pos.z = min_z_clamp
            ring.append(bm.verts.new(pos))
        rings.append((ring, s))

    created = []
    for i in range(len(rings) - 1):
        r0, s0 = rings[i]
        r1, s1 = rings[i + 1]
        v0 = s0 * uv_v_scale
        v1 = s1 * uv_v_scale
        for k in range(segs):
            kn = (k + 1) % segs
            u0 = (k / float(segs)) * uv_u_rep
            u1 = ((k + 1) / float(segs)) * uv_u_rep
            f = bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv].uv = (u0, v0)
            f.loops[1][uv].uv = (u1, v0)
            f.loops[2][uv].uv = (u1, v1)
            f.loops[3][uv].uv = (u0, v1)
            created.append(f)

    if cap_start:
        r0, s0 = rings[0]
        cp = points[0].copy()
        if min_z_clamp is not None and cp.z < min_z_clamp:
            cp.z = min_z_clamp
        vc = bm.verts.new(cp)
        for k in range(segs):
            kn = (k + 1) % segs
            f = bm.faces.new((vc, r0[kn], r0[k]))
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv].uv = (0.5, s0 * uv_v_scale)
            f.loops[1][uv].uv = ((k + 1) / float(segs), s0 * uv_v_scale)
            f.loops[2][uv].uv = (k / float(segs), s0 * uv_v_scale)
            created.append(f)

    if cap_end:
        r1, s1 = rings[-1]
        t1 = frames[-1][0]
        cp = points[-1] + t1 * (radii[-1] * 0.25)
        if min_z_clamp is not None and cp.z < min_z_clamp:
            cp.z = min_z_clamp
        vc = bm.verts.new(cp)
        for k in range(segs):
            kn = (k + 1) % segs
            f = bm.faces.new((vc, r1[k], r1[kn]))
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv].uv = (0.5, s1 * uv_v_scale + 0.1)
            f.loops[1][uv].uv = (k / float(segs), s1 * uv_v_scale)
            f.loops[2][uv].uv = ((k + 1) / float(segs), s1 * uv_v_scale)
            created.append(f)

    if recalc_normals and created:
        bmesh.ops.recalc_face_normals(bm, faces=created)
    return created


# ===========================================================================
# 4. ASSET 1: UMBARA BIOLUMINESCENT SHADOW-TREE GROVE (umbara_flora.glb)
#    Target: ~16,000 - 24,000 tris | Footprint ~34m x 34m | Godot Y = -1.5..+38m
# ===========================================================================

def _add_umbara_canopy_bell(
    bm,
    uv,
    collar_pos,
    axis_dir,
    radius,
    bell_h,
    lobes,
    mat_canopy,
    mat_glow,
    rng,
):
    """
    Build a silky-smooth sculpted organic scalloped jellyfish/umbrella bioluminescent canopy
    (4 segments per scallop lobe -> 32 segments for 8 lobes -> organic wavy dome & vaulted gills).
    Returns rim anchor points and under-gill anchor points for hanging vines & spore pods.
    """
    up = axis_dir.normalized()
    ref = Vector((1.0, 0.0, 0.0)) if abs(up.x) < 0.85 else Vector((0.0, 1.0, 0.0))
    u_ax = (ref - up * ref.dot(up)).normalized()
    v_ax = up.cross(u_ax).normalized()

    segs = lobes * 4  # 32 segments for 8 smooth organic jellyfish lobes!
    phase = rng.uniform(0.0, math.pi * 2.0)

    # 8 smooth profile rings: apex -> broad organic jellyfish dome -> smooth ruffled rim -> vaulted gill underside
    profile = [
        (0.10, 0.96, 0.06, 0.00, 0.00, 0.00),
        (0.36, 0.94, 0.22, 0.025, 0.015, 0.045),
        (0.66, 0.68, 0.42, 0.055, 0.030, 0.065),
        (0.92, 0.28, 0.60, 0.090, 0.065, 0.055),
        (1.02, -0.08, 0.70, 0.115, 0.095, 0.035),  # Translucent scalloped rim lip
        (0.95, -0.18, 0.76, 0.095, 0.080, 0.015),  # Rounded rim underside
        (0.66, 0.18, 0.86, 0.040, 0.020, -0.045),  # Vaulted gill chamber
        (0.18, 0.02, 0.98, 0.00, 0.00, 0.00),      # Stem collar merge
    ]

    rings = []
    rim_anchors = []
    gill_anchors = []
    v_apex = bm.verts.new(collar_pos + up * (bell_h * 0.94))
    v_bot_center = bm.verts.new(collar_pos - up * (bell_h * 0.06))

    for pi, (rf, zf, vv, sr_amp, sz_amp, rdg_amp) in enumerate(profile):
        ring = []
        for k in range(segs):
            th = (2.0 * math.pi * k) / float(segs) + phase
            lobe_c = math.cos(lobes * (2.0 * math.pi * k / float(segs)))
            asym = 1.0 + 0.075 * math.sin(th * 2.0 + phase) + 0.040 * math.cos(th * 3.0 - phase)
            r_cur = radius * rf * asym * (1.0 + sr_amp * lobe_c)
            z_cur = bell_h * (zf + sz_amp * lobe_c + rdg_amp * max(0.0, lobe_c))
            pt = collar_pos + (u_ax * math.cos(th) + v_ax * math.sin(th)) * r_cur + up * z_cur
            ring.append(bm.verts.new(pt))
            if pi == 5 and (k % 4 == 0):
                rim_anchors.append(pt.copy())
            if pi == 6 and (k % 4 == 0):
                gill_anchors.append(pt.copy())
        rings.append((ring, vv))

    created = []
    r_top, v_top = rings[0]
    for k in range(segs):
        kn = (k + 1) % segs
        u0 = (k / float(segs)) * float(lobes) + 0.5
        u1 = ((k + 1) / float(segs)) * float(lobes) + 0.5
        f = bm.faces.new((v_apex, r_top[k], r_top[kn]))
        f.material_index = mat_canopy
        f.smooth = True
        f.loops[0][uv].uv = (0.5 * (u0 + u1), 0.01)
        f.loops[1][uv].uv = (u0, v_top)
        f.loops[2][uv].uv = (u1, v_top)
        created.append(f)

    for pi in range(len(rings) - 1):
        r0, v0 = rings[pi]
        r1, v1 = rings[pi + 1]
        for k in range(segs):
            kn = (k + 1) % segs
            u0 = (k / float(segs)) * float(lobes) + 0.5
            u1 = ((k + 1) / float(segs)) * float(lobes) + 0.5
            f = bm.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
            f.material_index = mat_canopy
            f.smooth = True
            f.loops[0][uv].uv = (u0, v0)
            f.loops[1][uv].uv = (u0, v1)
            f.loops[2][uv].uv = (u1, v1)
            f.loops[3][uv].uv = (u1, v0)
            created.append(f)

    r_bot, v_bot = rings[-1]
    for k in range(segs):
        kn = (k + 1) % segs
        f = bm.faces.new((v_bot_center, r_bot[kn], r_bot[k]))
        f.material_index = mat_canopy
        f.smooth = True
        f.loops[0][uv].uv = (0.5, 0.99)
        f.loops[1][uv].uv = (0.5, v_bot)
        f.loops[2][uv].uv = (0.5, v_bot)
        created.append(f)

    bmesh.ops.recalc_face_normals(bm, faces=created)

    # Sculpted glowing bioluminescent gill nucleus nestled inside the vaulted underside
    nuc_pts = [
        collar_pos + up * (bell_h * 0.01),
        collar_pos + up * (bell_h * 0.16),
        collar_pos + up * (bell_h * 0.28),
    ]
    add_organic_tube(
        bm, uv, nuc_pts, [radius * 0.14, radius * 0.23, radius * 0.11], mat_glow,
        segs=10, flute_count=5, flute_amp=0.14, uv_u_rep=1.0, uv_v_scale=0.35, cap_start=True, cap_end=True,
    )

    return rim_anchors, gill_anchors


def _add_umbara_spore_pod(bm, uv, top_pos, length, max_rad, mat_glow, segs=8):
    """Sculpted organic 6-fluted bioluminescent teardrop/lantern spore pod."""
    prof = [
        (0.00, 0.20, 0.05),
        (0.24, 0.72, 0.28),
        (0.58, 1.00, 0.62),
        (0.84, 0.62, 0.85),
    ]
    rings = []
    v_top = bm.verts.new(top_pos + Vector((0.0, 0.0, 0.04)))
    v_tip = bm.verts.new(top_pos - Vector((0.0, 0.0, length)))
    for dz_f, r_f, vv in prof:
        ring = []
        z = top_pos.z - length * dz_f
        for k in range(segs):
            th = (2.0 * math.pi * k) / float(segs)
            flute = 1.0 + 0.11 * math.cos(4.0 * th)
            rr = max_rad * r_f * flute
            ring.append(bm.verts.new(Vector((top_pos.x + math.cos(th) * rr, top_pos.y + math.sin(th) * rr, z))))
        rings.append((ring, vv))

    created = []
    r0, v0 = rings[0]
    for k in range(segs):
        kn = (k + 1) % segs
        f = bm.faces.new((v_top, r0[kn], r0[k]))
        f.material_index = mat_glow
        f.smooth = True
        f.loops[0][uv].uv = (0.5, 0.0)
        f.loops[1][uv].uv = ((k + 1) / float(segs), v0)
        f.loops[2][uv].uv = (k / float(segs), v0)
        created.append(f)

    for i in range(len(rings) - 1):
        ra, va = rings[i]
        rb, vb = rings[i + 1]
        for k in range(segs):
            kn = (k + 1) % segs
            u0 = k / float(segs)
            u1 = (k + 1) / float(segs)
            f = bm.faces.new((ra[k], ra[kn], rb[kn], rb[k]))
            f.material_index = mat_glow
            f.smooth = True
            f.loops[0][uv].uv = (u0, va)
            f.loops[1][uv].uv = (u1, va)
            f.loops[2][uv].uv = (u1, vb)
            f.loops[3][uv].uv = (u0, vb)
            created.append(f)

    rl, vl = rings[-1]
    for k in range(segs):
        kn = (k + 1) % segs
        f = bm.faces.new((v_tip, rl[k], rl[kn]))
        f.material_index = mat_glow
        f.smooth = True
        f.loops[0][uv].uv = (0.5, 1.0)
        f.loops[1][uv].uv = (k / float(segs), vl)
        f.loops[2][uv].uv = ((k + 1) / float(segs), vl)
        created.append(f)

    bmesh.ops.recalc_face_normals(bm, faces=created)


def _add_umbara_hanging_tendril(bm, uv, start_pos, drop_len, mat_bark, mat_glow, rng, with_pod=True):
    """Graceful sinuous hanging vine tendril draped from canopy rim/bough + glowing spore lantern tip."""
    steps = 5
    pts = []
    rads = []
    sway_az = rng.uniform(0.0, math.pi * 2.0)
    sway_amp = rng.uniform(0.28, 0.78)
    r_top = rng.uniform(0.085, 0.135)
    r_bot = rng.uniform(0.038, 0.060)
    for i in range(steps + 1):
        t = i / float(steps)
        sx = math.cos(sway_az) * math.sin(t * math.pi * 1.45) * sway_amp
        sy = math.sin(sway_az) * math.sin(t * math.pi * 1.45) * sway_amp
        pts.append(Vector((start_pos.x + sx, start_pos.y + sy, start_pos.z - drop_len * t)))
        rads.append(r_top * (1.0 - t) + r_bot * t)
    add_organic_tube(
        bm, uv, pts, rads, mat_bark, segs=6, uv_u_rep=1.0, uv_v_scale=0.28, cap_start=False, cap_end=not with_pod
    )
    if with_pod:
        pod_len = rng.uniform(1.05, 1.85)
        pod_rad = rng.uniform(0.26, 0.44)
        _add_umbara_spore_pod(bm, uv, pts[-1] + Vector((0.0, 0.0, 0.08)), pod_len, pod_rad, mat_glow, segs=8)


def _add_umbara_curled_fern_rosette(bm, uv, base_xy, z_root, scale, n_fronds, mat_under, mat_glow, rng):
    """
    Sculpted giant curled alien shadow-fern rosette nestled among root buttresses:
      - Outer arching double-sided V-folded blades with glowing cyan-veined texture
      - Central spiral curled fiddlehead/crosier shoot
    """
    bx, by = base_xy
    for fi in range(n_fronds):
        az = (2.0 * math.pi * fi / float(n_fronds)) + rng.uniform(-0.22, 0.22)
        fwd = Vector((math.cos(az), math.sin(az), 0.0))
        side = Vector((-math.sin(az), math.cos(az), 0.0))
        flen = rng.uniform(3.4, 5.2) * scale
        fhw = rng.uniform(0.66, 1.02) * scale
        rise = rng.uniform(2.0, 3.2) * scale
        droop = rng.uniform(0.9, 1.7) * scale
        curl_in = rng.uniform(0.38, 0.68) * scale

        n_seg = 5
        stations = []
        for s in range(n_seg + 1):
            t = s / float(n_seg)
            reach = flen * (t - 0.14 * max(0.0, (t - 0.70) / 0.30) ** 2)
            z = z_root + 0.55 + rise * math.sin(t * math.pi * 0.72) - droop * (t ** 2.1)
            if t > 0.75:
                z += curl_in * ((t - 0.75) / 0.25) ** 1.4
            w_prof = math.sin(min(1.0, t * 1.08) * math.pi) ** 0.72
            hw = max(0.04, fhw * w_prof)
            center = Vector((bx, by, 0.0)) + fwd * reach + Vector((0.0, 0.0, z))
            vl = bm.verts.new(center - side * hw + Vector((0.0, 0.0, hw * 0.24)))
            vc = bm.verts.new(center - Vector((0.0, 0.0, hw * 0.12)))
            vr = bm.verts.new(center + side * hw + Vector((0.0, 0.0, hw * 0.24)))
            stations.append((vl, vc, vr, t))

        for s in range(n_seg):
            l0, c0, r0, t0 = stations[s]
            l1, c1, r1, t1 = stations[s + 1]
            fl = bm.faces.new((l0, c0, c1, l1))
            fl.material_index = mat_under
            fl.smooth = True
            fl.loops[0][uv].uv = (0.04, t0)
            fl.loops[1][uv].uv = (0.50, t0)
            fl.loops[2][uv].uv = (0.50, t1)
            fl.loops[3][uv].uv = (0.04, t1)
            fr = bm.faces.new((c0, r0, r1, c1))
            fr.material_index = mat_under
            fr.smooth = True
            fr.loops[0][uv].uv = (0.50, t0)
            fr.loops[1][uv].uv = (0.96, t0)
            fr.loops[2][uv].uv = (0.96, t1)
            fr.loops[3][uv].uv = (0.50, t1)

    # Central spiral curled fiddlehead shoot rising from rosette heart
    s_az = rng.uniform(0.0, math.pi * 2.0)
    sfwd = Vector((math.cos(s_az), math.sin(s_az), 0.0))
    shoot_h = rng.uniform(2.0, 3.0) * scale
    pts = []
    rads = []
    for k in range(8):
        t = k / 7.0
        if t < 0.60:
            tt = t / 0.60
            p = Vector((bx, by, z_root + 0.35)) + sfwd * (0.55 * scale * tt) + Vector((0.0, 0.0, shoot_h * tt))
        else:
            ang = (t - 0.60) / 0.40 * math.pi * 1.85
            rcoil = (0.44 * scale) * (1.0 - 0.42 * (t - 0.60) / 0.40)
            base_c = Vector((bx, by, z_root + 0.35 + shoot_h)) + sfwd * (0.55 * scale + rcoil)
            p = base_c - sfwd * (math.cos(ang) * rcoil) + Vector((0.0, 0.0, math.sin(ang) * rcoil))
        pts.append(p)
        rads.append((0.15 * (1.0 - 0.56 * t)) * scale)
    add_organic_tube(bm, uv, pts, rads, mat_under, segs=6, uv_u_rep=1.0, uv_v_scale=0.4, cap_end=True)
    _add_umbara_spore_pod(bm, uv, pts[-1] + Vector((0.0, 0.0, 0.08)), 0.54 * scale, 0.20 * scale, mat_glow, segs=8)


def _add_umbara_shelf_fungi_cluster(bm, uv, trunk_pt, out_dir, count, mat_canopy, mat_glow, rng):
    """Layered terraced bioluminescent shelf-fungi brackets clinging flush into gnarled bark."""
    fwd = Vector((out_dir.x, out_dir.y, 0.0))
    if fwd.length < 1e-4:
        fwd = Vector((1.0, 0.0, 0.0))
    fwd.normalize()
    side = Vector((-fwd.y, fwd.x, 0.0))

    for ci in range(count):
        dz = (ci - count * 0.5) * rng.uniform(0.50, 0.72)
        ds = rng.uniform(-0.55, 0.55)
        fan_r = rng.uniform(1.15, 2.05) * (1.0 - 0.14 * abs(ci - count * 0.5))
        thick = fan_r * 0.22
        anchor = trunk_pt + Vector((0.0, 0.0, dz)) + side * ds - fwd * 0.22

        segs = 8
        v_top_hub = bm.verts.new(anchor + Vector((0.0, 0.0, thick * 0.85)))
        v_bot_hub = bm.verts.new(anchor - Vector((0.0, 0.0, thick * 0.65)))
        mid_top = []
        rim_verts = []
        for k in range(segs + 1):
            ang = -math.pi * 0.52 + (math.pi * 1.04) * (k / float(segs))
            rdir = fwd * math.cos(ang) + side * math.sin(ang)
            wavy = 1.0 + 0.12 * math.sin(k * 2.2)
            z_wav = 0.08 * fan_r * math.cos(k * 2.4)
            pt_mid = anchor + rdir * (fan_r * 0.56 * wavy) + Vector((0.0, 0.0, thick * 0.55 + z_wav * 0.4))
            pt_rim = anchor + rdir * (fan_r * wavy) + Vector((0.0, 0.0, z_wav))
            mid_top.append(bm.verts.new(pt_mid))
            rim_verts.append(bm.verts.new(pt_rim))

        created = []
        for k in range(segs):
            u0 = (k / float(segs)) * 2.0
            u1 = ((k + 1) / float(segs)) * 2.0
            f1 = bm.faces.new((v_top_hub, mid_top[k], mid_top[k + 1]))
            f1.material_index = mat_canopy
            f1.smooth = True
            f1.loops[0][uv].uv = (0.5 * (u0 + u1), 0.10)
            f1.loops[1][uv].uv = (u0, 0.45)
            f1.loops[2][uv].uv = (u1, 0.45)
            created.append(f1)

            f2 = bm.faces.new((mid_top[k], rim_verts[k], rim_verts[k + 1], mid_top[k + 1]))
            f2.material_index = mat_canopy
            f2.smooth = True
            f2.loops[0][uv].uv = (u0, 0.45)
            f2.loops[1][uv].uv = (u0, 0.72)
            f2.loops[2][uv].uv = (u1, 0.72)
            f2.loops[3][uv].uv = (u1, 0.45)
            created.append(f2)

            f3 = bm.faces.new((v_bot_hub, rim_verts[k + 1], rim_verts[k]))
            f3.material_index = mat_glow
            f3.smooth = True
            f3.loops[0][uv].uv = (0.5, 0.25)
            f3.loops[1][uv].uv = (u1 * 0.5, 0.85)
            f3.loops[2][uv].uv = (u0 * 0.5, 0.85)
            created.append(f3)

        bmesh.ops.recalc_face_normals(bm, faces=created)


def _add_umbara_shadow_tree(
    bm,
    uv,
    base_xy,
    trunk_h,
    lean_vec_xy,
    base_r,
    n_roots,
    bough_specs,
    main_canopy_r,
    main_canopy_h,
    mat_bark,
    mat_canopy,
    mat_glow,
    rng,
    trunk_segs=20,
):
    """
    Build one gnarled twisted Umbaran shadow-tree:
      - Dramatic sweeping fluted buttress roots grounded cleanly to Z = -1.5m
      - Sinuous gnarled twisted main trunk (20-24 radial segs)
      - Gracefully curved S-arching boughs (16 radial segs) curling up into umbrella collars
      - Sculpted scalloped jellyfish/umbrella bioluminescent canopies
      - Draped hanging vine tendrils & glowing cyan-turquoise spore pods
      - Prominent terraced bioluminescent shelf-fungi on lower & mid trunks
    """
    bx, by = base_xy
    lx, ly = lean_vec_xy

    # 1. Twisted gnarled fluted main trunk from Z = -1.5m up to trunk_h
    n_pts = 11
    t_pts = []
    t_rads = []
    tw_ph = rng.uniform(0.0, math.pi * 2.0)
    for i in range(n_pts):
        t = i / float(n_pts - 1)
        z = -1.5 + (trunk_h + 1.5) * t
        # Pronounced gnarled alien S-bend twist!
        gnarl = math.sin(t * math.pi)
        sx = bx + lx * (t ** 1.25) + math.sin(t * math.pi * 2.2 + tw_ph) * (base_r * 0.92) * gnarl
        sy = by + ly * (t ** 1.25) + math.cos(t * math.pi * 1.9 + tw_ph) * (base_r * 0.92) * gnarl
        flare = 1.55 * math.exp(-max(0.0, z + 1.5) / 3.8)
        knot = 1.0 + 0.08 * math.sin(t * math.pi * 5.0)
        r = (base_r * (0.30 + 0.70 * ((1.0 - t) ** 0.76)) + base_r * 0.42 * flare) * knot
        t_pts.append(Vector((sx, sy, z)))
        t_rads.append(r)

    add_organic_tube(
        bm, uv, t_pts, t_rads, mat_bark, segs=trunk_segs,
        flute_count=6, flute_amp=0.16, twist_rate=0.15,
        uv_u_rep=2.0, uv_v_scale=0.09, cap_start=True, cap_end=True, min_z_clamp=-1.50,
    )

    # 2. Dramatic spreading fluted buttress roots arching cleanly down to Z = -1.5m
    root_ph = rng.uniform(0.0, math.pi * 2.0)
    for ri in range(n_roots):
        raz = root_ph + (2.0 * math.pi * ri / float(n_roots)) + rng.uniform(-0.18, 0.18)
        rdir = Vector((math.cos(raz), math.sin(raz), 0.0))
        rside = Vector((-math.sin(raz), math.cos(raz), 0.0))
        attach_z = rng.uniform(3.8, 6.8) * (trunk_h / 32.0)
        attach_t = max(0.08, min(0.32, (attach_z + 1.5) / (trunk_h + 1.5)))
        idx_a = min(len(t_pts) - 2, int(attach_t * (len(t_pts) - 1)))
        p_attach = t_pts[idx_a] + rdir * (t_rads[idx_a] * 0.35)
        reach = rng.uniform(4.8, 7.2) * (base_r / 1.45)

        r_pts = []
        r_rads = []
        n_rp = 6
        swirl_s = rng.uniform(-0.75, 0.75)
        for k in range(n_rp):
            u = k / float(n_rp - 1)
            swirl = math.sin(u * math.pi) * swirl_s
            if u < 0.76:
                uu = u / 0.76
                xy_d = reach * (uu ** 1.12)
                z_cur = p_attach.z * ((1.0 - uu) ** 1.38) + 0.32 * math.sin(uu * math.pi)
            else:
                uu = (u - 0.76) / 0.24
                xy_d = reach * (1.0 + 0.14 * uu)
                z_cur = -1.50 * uu
            p = Vector((p_attach.x, p_attach.y, 0.0)) + rdir * xy_d + rside * swirl + Vector((0.0, 0.0, z_cur))
            r_pts.append(p)
            r_rads.append(base_r * (0.48 * (1.0 - 0.60 * u)))
        add_organic_tube(
            bm, uv, r_pts, r_rads, mat_bark, segs=12,
            flute_count=4, flute_amp=0.14, twist_rate=0.18,
            uv_u_rep=1.0, uv_v_scale=0.14, cap_start=False, cap_end=True, min_z_clamp=-1.50,
        )

    # 3. Prominent terraced glowing shelf-fungi clusters clinging along lower & mid trunk
    for sfi, idx_f in enumerate((2, 4, 6)):
        if idx_f < len(t_pts) - 1:
            sf_az = -math.pi * 0.35 + sfi * 2.1 + rng.uniform(-0.35, 0.35)
            sf_dir = Vector((math.cos(sf_az), math.sin(sf_az), 0.0))
            sf_pt = t_pts[idx_f] + sf_dir * (t_rads[idx_f] * 0.88)
            _add_umbara_shelf_fungi_cluster(bm, uv, sf_pt, sf_dir, 3, mat_canopy, mat_glow, rng)

    # 4. Main crowning bioluminescent jellyfish/umbrella canopy at trunk apex
    top_dir = (t_pts[-1] - t_pts[-2]).normalized()
    top_dir = (top_dir * 0.32 + Vector((0.0, 0.0, 1.0)) * 0.68).normalized()
    rim_pts, gill_pts = _add_umbara_canopy_bell(
        bm, uv, t_pts[-1] - top_dir * 0.35, top_dir,
        main_canopy_r, main_canopy_h, lobes=8,
        mat_canopy=mat_canopy, mat_glow=mat_glow, rng=rng,
    )
    for idx_r, rpt in enumerate(rim_pts):
        if idx_r % 2 == 0:
            _add_umbara_hanging_tendril(
                bm, uv, rpt + Vector((0.0, 0.0, 0.14)),
                rng.uniform(3.6, 6.8), mat_bark, mat_glow, rng, with_pod=True,
            )
    for idx_g, gpt in enumerate(gill_pts):
        if idx_g % 2 == 0:
            _add_umbara_spore_pod(
                bm, uv, gpt + Vector((0.0, 0.0, 0.12)),
                rng.uniform(1.3, 2.2), rng.uniform(0.34, 0.52), mat_glow, segs=8,
            )

    # 5. Sweeping S-curved tapered primary boughs (16 segs) curling up into satellite umbrellas
    for (start_frac, az_deg, reach_xy, rise_z, can_r, can_h) in bough_specs:
        idx_b = max(3, min(len(t_pts) - 3, int(start_frac * (len(t_pts) - 1))))
        p0 = t_pts[idx_b]
        r0 = t_rads[idx_b] * 0.62
        az = math.radians(az_deg)
        bdir = Vector((math.cos(az), math.sin(az), 0.0))
        bside = Vector((-math.sin(az), math.cos(az), 0.0))

        # Sculpted S-curve bough: emerges outward & gently dips/arcs, then sweeps gracefully upward!
        s_sway = rng.uniform(-1.15, 1.15)
        ctrl = [
            p0,
            p0 + bdir * (reach_xy * 0.32) + bside * (s_sway * 0.65) + Vector((0, 0, rise_z * 0.14 - 0.45)),
            p0 + bdir * (reach_xy * 0.72) + bside * (s_sway * 0.40) + Vector((0, 0, rise_z * 0.52)),
            p0 + bdir * (reach_xy * 1.00) + Vector((0, 0, rise_z)),
        ]
        b_pts = _catmull_rom_resample(ctrl, 7)
        b_rads = [max(0.24, r0 * (1.0 - 0.66 * (k / 6.0))) for k in range(7)]

        add_organic_tube(
            bm, uv, b_pts, b_rads, mat_bark, segs=16,
            flute_count=4, flute_amp=0.12, twist_rate=0.18,
            uv_u_rep=1.0, uv_v_scale=0.14, cap_start=False, cap_end=True,
        )

        # Mid-bough hanging sinuous vine + spore lantern
        _add_umbara_hanging_tendril(
            bm, uv, b_pts[3] - Vector((0.0, 0.0, b_rads[3] * 0.6)),
            rng.uniform(3.0, 5.4), mat_bark, mat_glow, rng, with_pod=True,
        )

        tip_dir = (Vector((bdir.x * 0.22, bdir.y * 0.22, 1.0))).normalized()
        s_rim, s_gill = _add_umbara_canopy_bell(
            bm, uv, b_pts[-1] - tip_dir * 0.22, tip_dir,
            can_r, can_h, lobes=8,
            mat_canopy=mat_canopy, mat_glow=mat_glow, rng=rng,
        )
        for idx_r, rpt in enumerate(s_rim):
            if idx_r % 3 == 0:
                _add_umbara_hanging_tendril(
                    bm, uv, rpt + Vector((0.0, 0.0, 0.12)),
                    rng.uniform(2.5, 4.8), mat_bark, mat_glow, rng, with_pod=True,
                )
        for idx_g, gpt in enumerate(s_gill):
            if idx_g % 4 == 0:
                _add_umbara_spore_pod(
                    bm, uv, gpt + Vector((0.0, 0.0, 0.10)),
                    rng.uniform(1.0, 1.6), rng.uniform(0.26, 0.40), mat_glow, segs=8,
                )


def build_umbara_flora(repo_root, umb_tex):
    clear_scene()
    MAT_BARK = 0
    MAT_CANOPY = 1
    MAT_GLOW = 2
    MAT_UNDER = 3

    mats = [
        make_pbr_mat(
            "UmbaraBark",
            alb_path=umb_tex["bark_alb"],
            nrm_path=umb_tex["bark_nrm"],
            orm_path=umb_tex["bark_orm"],
            nrm_strength=1.35,
            double_sided=False,
        ),
        make_pbr_mat(
            "UmbaraCanopy",
            alb_path=umb_tex["canopy_alb"],
            nrm_path=umb_tex["canopy_nrm"],
            orm_path=umb_tex["canopy_orm"],
            emi_path=umb_tex["canopy_emi"],
            emi_str=2.25,
            nrm_strength=1.22,
            double_sided=False,
        ),
        make_pbr_mat(
            "UmbaraSporeGlow",
            alb_path=umb_tex["spore_alb"],
            nrm_path=umb_tex["spore_nrm"],
            orm_path=umb_tex["spore_orm"],
            emi_path=umb_tex["spore_emi"],
            emi_str=2.85,
            nrm_strength=0.90,
            double_sided=False,
        ),
        make_pbr_mat(
            "UmbaraUndergrowth",
            alb_path=umb_tex["under_alb"],
            nrm_path=umb_tex["under_nrm"],
            orm_path=umb_tex["under_orm"],
            emi_path=umb_tex["under_emi"],
            emi_str=1.55,
            nrm_strength=1.18,
            double_sided=True,
        ),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    rng = random.Random(20260404)

    # -----------------------------------------------------------------------
    # 1. THREE GNARLED TWISTED ALIEN SHADOW-TREES (36m, 26m, 19m)
    #    Footprint ~34m x 34m, Z = -1.50m .. +38.0m (Godot Y = -1.50m .. +38.0m)
    # -----------------------------------------------------------------------

    # Tree 1 (Hero 36m trunk -> ~37.9m canopy crest)
    _add_umbara_shadow_tree(
        bm, uv,
        base_xy=(0.4, -0.4),
        trunk_h=33.8,
        lean_vec_xy=(-1.4, 0.8),
        base_r=1.62,
        n_roots=6,
        bough_specs=[
            (0.56, 26.0, 8.6, 7.6, 5.4, 3.3),
            (0.62, 146.0, 8.8, 6.8, 5.5, 3.4),
            (0.66, -98.0, 8.2, 6.2, 5.0, 3.1),
        ],
        main_canopy_r=8.2,
        main_canopy_h=4.3,
        mat_bark=MAT_BARK,
        mat_canopy=MAT_CANOPY,
        mat_glow=MAT_GLOW,
        rng=rng,
        trunk_segs=24,
    )

    # Tree 2 (Mid-height 26m)
    _add_umbara_shadow_tree(
        bm, uv,
        base_xy=(-6.8, 4.8),
        trunk_h=22.8,
        lean_vec_xy=(-3.0, 2.2),
        base_r=1.24,
        n_roots=5,
        bough_specs=[
            (0.58, 205.0, 6.2, 4.2, 4.3, 2.6),
            (0.64, 92.0, 5.8, 3.8, 4.0, 2.5),
        ],
        main_canopy_r=6.3,
        main_canopy_h=3.4,
        mat_bark=MAT_BARK,
        mat_canopy=MAT_CANOPY,
        mat_glow=MAT_GLOW,
        rng=rng,
        trunk_segs=20,
    )

    # Tree 3 (Shorter dramatic 19m)
    _add_umbara_shadow_tree(
        bm, uv,
        base_xy=(6.9, -4.9),
        trunk_h=16.2,
        lean_vec_xy=(2.8, -2.0),
        base_r=1.04,
        n_roots=4,
        bough_specs=[
            (0.56, -15.0, 5.4, 3.0, 3.8, 2.3),
            (0.62, -132.0, 5.2, 2.6, 3.5, 2.2),
        ],
        main_canopy_r=5.2,
        main_canopy_h=2.9,
        mat_bark=MAT_BARK,
        mat_canopy=MAT_CANOPY,
        mat_glow=MAT_GLOW,
        rng=rng,
        trunk_segs=18,
    )

    # -----------------------------------------------------------------------
    # 2. SCULPTED GIANT CURLED ALIEN SHADOW-FERNS & ROOT-MOUND SKIRT (-1.5m)
    # -----------------------------------------------------------------------
    fern_spots = [
        ((0.2, 4.2), 1.15, 7),
        ((-4.8, -2.4), 1.10, 7),
        ((5.2, 3.2), 1.04, 6),
        ((-2.2, -5.8), 1.08, 7),
        ((2.6, -4.2), 0.96, 6),
        ((-8.8, 2.0), 0.94, 6),
        ((8.6, -1.8), 0.92, 6),
    ]
    for fxy, fsc, fcnt in fern_spots:
        _add_umbara_curled_fern_rosette(bm, uv, fxy, -0.55, fsc, fcnt, MAT_UNDER, MAT_GLOW, rng)

    mound_rings = [
        (0.0, 0.85),
        (3.8, 0.62),
        (7.6, 0.22),
        (10.8, -0.38),
        (12.6, -1.50),
    ]
    m_segs = 24
    v_mc = bm.verts.new(Vector((0.0, 0.0, 0.95)))
    m_vr = []
    for ri, (mr, mz) in enumerate(mound_rings[1:]):
        ring = []
        for k in range(m_segs):
            th = (2.0 * math.pi * k) / float(m_segs)
            w = 1.0 + 0.14 * math.sin(th * 3.0 + 0.5) + 0.08 * math.cos(th * 5.0)
            rr = mr * w
            zz = max(-1.50, mz + (0.22 * math.sin(th * 4.0) if ri < 2 else 0.0))
            ring.append(bm.verts.new(Vector((math.cos(th) * rr, math.sin(th) * rr, zz))))
        m_vr.append(ring)

    m_faces = []
    for k in range(m_segs):
        kn = (k + 1) % m_segs
        f = bm.faces.new((v_mc, m_vr[0][k], m_vr[0][kn]))
        f.material_index = MAT_BARK
        f.smooth = True
        f.loops[0][uv].uv = (0.5, 0.5)
        f.loops[1][uv].uv = (0.5 + 0.25 * math.cos(2 * math.pi * k / m_segs), 0.5 + 0.25 * math.sin(2 * math.pi * k / m_segs))
        f.loops[2][uv].uv = (0.5 + 0.25 * math.cos(2 * math.pi * kn / m_segs), 0.5 + 0.25 * math.sin(2 * math.pi * kn / m_segs))
        m_faces.append(f)
    for ri in range(len(m_vr) - 1):
        ra = m_vr[ri]
        rb = m_vr[ri + 1]
        for k in range(m_segs):
            kn = (k + 1) % m_segs
            u0 = (k / float(m_segs)) * 3.0
            u1 = ((k + 1) / float(m_segs)) * 3.0
            f = bm.faces.new((ra[k], rb[k], rb[kn], ra[kn]))
            f.material_index = MAT_BARK
            f.smooth = True
            f.loops[0][uv].uv = (u0, ri * 0.45)
            f.loops[1][uv].uv = (u0, (ri + 1) * 0.45)
            f.loops[2][uv].uv = (u1, (ri + 1) * 0.45)
            f.loops[3][uv].uv = (u1, ri * 0.45)
            m_faces.append(f)
    bmesh.ops.recalc_face_normals(bm, faces=m_faces)

    obj = finalize_mesh_obj("Umbara_Flora_Grove", bm, mats, split_angle_deg=58.0, recalc_global=False)
    out_glb = os.path.join(repo_root, "assets", "env", "umbara_flora.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 5. ASSET 2: MON CALAMARI PEARL-CORAL BIO-CITY (mon_cala_coral_city.glb)
#    Target: ~22,000 - 32,000 tris | Diameter ~320m | Godot Y = -18.0..+142.0m
# ===========================================================================

def _add_bio_revolved_shell(
    bm,
    uv,
    center_xy,
    stations,
    segs=36,
    rib_freq=0,
    rib_amp=0.0,
    lean_fn=None,
    uv_u_rep=4.0,
    uv_v_scale=0.024,
    cap_bot=False,
    cap_top=False,
    min_z_clamp=None,
):
    """Build a smooth revolved organic Mon Calamari bio-architecture shell."""
    cx0, cy0 = center_xy
    rings = []
    arc_v = [0.0]
    for i in range(1, len(stations)):
        dz = stations[i][0] - stations[i - 1][0]
        dr = stations[i][1] - stations[i - 1][1]
        arc_v.append(arc_v[-1] + math.hypot(dz, dr))

    for i, (z, rad, _) in enumerate(stations):
        zc = max(min_z_clamp, z) if min_z_clamp is not None else z
        ox, oy = (cx0, cy0) if lean_fn is None else lean_fn(zc, cx0, cy0)
        ring = []
        for k in range(segs):
            th = (2.0 * math.pi * k) / float(segs)
            rm = 1.0
            if rib_freq > 0 and rib_amp != 0.0:
                rm += rib_amp * math.cos(rib_freq * th)
            rr = max(0.05, rad * rm)
            ring.append(bm.verts.new(Vector((ox + math.cos(th) * rr, oy + math.sin(th) * rr, zc))))
        rings.append((ring, arc_v[i]))

    created = []
    for i in range(len(stations) - 1):
        r0, v0s = rings[i]
        r1, v1s = rings[i + 1]
        mat_i = stations[i][2]
        if mat_i == 2:  # MAT_GLASS
            v0, v1 = 0.02, 0.98
            u_rep_cur = max(2.0, round((stations[i][1] + stations[i + 1][1]) * 0.5 * 0.085))
        else:
            v0 = v0s * uv_v_scale
            v1 = v1s * uv_v_scale
            u_rep_cur = uv_u_rep
        for k in range(segs):
            kn = (k + 1) % segs
            u0 = (k / float(segs)) * u_rep_cur
            u1 = ((k + 1) / float(segs)) * u_rep_cur
            f = bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
            f.material_index = mat_i
            f.smooth = True
            f.loops[0][uv].uv = (u0, v0)
            f.loops[1][uv].uv = (u1, v0)
            f.loops[2][uv].uv = (u1, v1)
            f.loops[3][uv].uv = (u0, v1)
            created.append(f)

    if cap_bot:
        z0, _, m0 = stations[0]
        zc = max(min_z_clamp, z0) if min_z_clamp is not None else z0
        ox, oy = (cx0, cy0) if lean_fn is None else lean_fn(zc, cx0, cy0)
        vc = bm.verts.new(Vector((ox, oy, zc)))
        r0 = rings[0][0]
        for k in range(segs):
            kn = (k + 1) % segs
            f = bm.faces.new((vc, r0[kn], r0[k]))
            f.material_index = m0
            f.smooth = True
            f.loops[0][uv].uv = (0.5, 0.5)
            f.loops[1][uv].uv = (0.5 + 0.5 * math.cos(2 * math.pi * kn / segs), 0.5 + 0.5 * math.sin(2 * math.pi * kn / segs))
            f.loops[2][uv].uv = (0.5 + 0.5 * math.cos(2 * math.pi * k / segs), 0.5 + 0.5 * math.sin(2 * math.pi * k / segs))
            created.append(f)

    if cap_top:
        zt, rt, mt = stations[-1]
        ox, oy = (cx0, cy0) if lean_fn is None else lean_fn(zt, cx0, cy0)
        vc = bm.verts.new(Vector((ox, oy, zt + rt * 0.12)))
        rt_ring = rings[-1][0]
        for k in range(segs):
            kn = (k + 1) % segs
            f = bm.faces.new((vc, rt_ring[k], rt_ring[kn]))
            f.material_index = mt
            f.smooth = True
            f.loops[0][uv].uv = (0.5, 0.5)
            f.loops[1][uv].uv = (0.5 + 0.48 * math.cos(2 * math.pi * k / segs), 0.5 + 0.48 * math.sin(2 * math.pi * k / segs))
            f.loops[2][uv].uv = (0.5 + 0.48 * math.cos(2 * math.pi * kn / segs), 0.5 + 0.48 * math.sin(2 * math.pi * kn / segs))
            created.append(f)

    bmesh.ops.recalc_face_normals(bm, faces=created)
    return created


def _add_sculpted_rib_beam(
    bm,
    uv,
    spine_pts,
    out_dirs,
    widths,
    depths,
    mat_idx,
    uv_v_scale=0.03,
    cap_ends=True,
    smooth_samples=0,
    min_z_clamp=None,
):
    """
    Sweep a smooth 6-point beveled organic coral rib profile along a 3D architectural curve.
    When smooth_samples > len(spine_pts), Catmull-Rom spline resampling eliminates ALL angular kinks!
    """
    if smooth_samples > len(spine_pts):
        spine_pts = _catmull_rom_resample(spine_pts, smooth_samples)
        out_dirs = [v.normalized() for v in _catmull_rom_resample(out_dirs, smooth_samples)]
        widths = _resample_scalar(widths, smooth_samples)
        depths = _resample_scalar(depths, smooth_samples)

    n = len(spine_pts)
    arc_s = [0.0]
    for i in range(1, n):
        arc_s.append(arc_s[-1] + (spine_pts[i] - spine_pts[i - 1]).length)

    prof = [
        (-0.50, -0.22),
        (-0.46, 0.40),
        (-0.20, 0.94),
        (0.20, 0.94),
        (0.46, 0.40),
        (0.50, -0.22),
    ]
    n_p = len(prof)
    rings = []
    for i in range(n):
        if i == 0:
            t = (spine_pts[1] - spine_pts[0]).normalized()
        elif i == n - 1:
            t = (spine_pts[-1] - spine_pts[-2]).normalized()
        else:
            t = (spine_pts[i + 1] - spine_pts[i - 1]).normalized()
        od = out_dirs[i]
        od = od - t * od.dot(t)
        if od.length < 1e-5:
            od = Vector((1.0, 0.0, 0.0))
        else:
            od.normalize()
        sd = t.cross(od).normalized()
        w = widths[i]
        d = depths[i]
        ring = []
        for sm, om in prof:
            pos = spine_pts[i] + sd * (w * sm) + od * (d * om)
            if min_z_clamp is not None and pos.z < min_z_clamp:
                pos.z = min_z_clamp
            ring.append(bm.verts.new(pos))
        rings.append((ring, arc_s[i]))

    created = []
    # Skip hidden interior back-face (k == n_p - 1) embedded inside the solid hull to save ~17% tris cleanly!
    for i in range(n - 1):
        r0, s0 = rings[i]
        r1, s1 = rings[i + 1]
        v0 = s0 * uv_v_scale
        v1 = s1 * uv_v_scale
        for k in range(n_p - 1):
            kn = k + 1
            u0 = k / float(n_p - 1)
            u1 = (k + 1) / float(n_p - 1)
            f = bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv].uv = (u0, v0)
            f.loops[1][uv].uv = (u1, v0)
            f.loops[2][uv].uv = (u1, v1)
            f.loops[3][uv].uv = (u0, v1)
            created.append(f)

    if cap_ends:
        f0 = bm.faces.new(list(reversed(rings[0][0])))
        f0.material_index = mat_idx
        f0.smooth = True
        for lp in f0.loops:
            lp[uv].uv = (0.5, 0.0)
        created.append(f0)
        f1 = bm.faces.new(rings[-1][0])
        f1.material_index = mat_idx
        f1.smooth = True
        for lp in f1.loops:
            lp[uv].uv = (0.5, 1.0)
        created.append(f1)

    bmesh.ops.recalc_face_normals(bm, faces=created)
    return created


def _add_moncala_sensor_fin(bm, uv, base_pos, yaw_rad, fin_h, sweep_out, thickness, mat_pearl, mat_shell, mat_cyan):
    """Silky-smooth sweeping curved coral dorsal sensor fin / hydro-sail crest crowning spires."""
    fwd = Vector((math.cos(yaw_rad), math.sin(yaw_rad), 0.0))
    side = Vector((-math.sin(yaw_rad), math.cos(yaw_rad), 0.0))

    slices = 14
    rings = []
    for i in range(slices):
        t = i / float(slices - 1)
        z = base_pos.z + fin_h * t
        # Graceful sweeping crescent hydro-sail curve
        lead_x = sweep_out * math.sin(t * math.pi * 0.80) * (1.0 - 0.30 * t)
        chord = max(0.32, sweep_out * 0.90 * ((1.0 - t) ** 0.72))
        th = max(0.14, thickness * (1.0 - 0.74 * t))
        c = Vector((base_pos.x, base_pos.y, z)) + fwd * lead_x
        pts = [
            c + fwd * (chord * 0.45),
            c + fwd * (chord * 0.12) + side * (th * 0.50),
            c - fwd * (chord * 0.42) + side * (th * 0.30),
            c - fwd * (chord * 0.62),
            c - fwd * (chord * 0.42) - side * (th * 0.30),
            c + fwd * (chord * 0.12) - side * (th * 0.50),
        ]
        rings.append(([bm.verts.new(p) for p in pts], t))

    created = []
    for i in range(slices - 1):
        r0, t0 = rings[i]
        r1, t1 = rings[i + 1]
        for k in range(6):
            kn = (k + 1) % 6
            m_use = mat_shell if k in (0, 5) else mat_pearl
            f = bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
            f.material_index = m_use
            f.smooth = True
            f.loops[0][uv].uv = (k / 6.0, t0 * 1.4)
            f.loops[1][uv].uv = ((k + 1) / 6.0, t0 * 1.4)
            f.loops[2][uv].uv = ((k + 1) / 6.0, t1 * 1.4)
            f.loops[3][uv].uv = (k / 6.0, t1 * 1.4)
            created.append(f)

    ft = bm.faces.new(rings[-1][0])
    ft.material_index = mat_shell
    ft.smooth = True
    for lp in ft.loops:
        lp[uv].uv = (0.5, 1.0)
    created.append(ft)
    bmesh.ops.recalc_face_normals(bm, faces=created)

    # Glowing cyan beacon finial at tip
    tip_c = Vector((base_pos.x, base_pos.y, base_pos.z + fin_h + 0.25)) + fwd * (sweep_out * math.sin(math.pi * 0.80) * 0.70)
    add_organic_tube(
        bm, uv,
        [tip_c - Vector((0, 0, 0.65)), tip_c, tip_c + Vector((0, 0, 0.75))],
        [0.32, 0.50, 0.16], mat_cyan, segs=10, cap_start=True, cap_end=True,
    )


def _add_moncala_harbor_pad(bm, uv, az_rad, inner_r, pad_r, deck_z, mat_pearl, mat_shell, mat_glass, mat_cyan):
    """
    Cantilevered semicircular starship harbor landing pad extending outward to ~160m radius
    (~320m overall Coral City diameter!), with smooth curved support cradle down to Z = -18.0m,
    beveled pearl-coral rim, slate-turquoise deck, arched harbor control cowl & cyan beacons.
    """
    fwd = Vector((math.cos(az_rad), math.sin(az_rad), 0.0))
    side = Vector((-math.sin(az_rad), math.cos(az_rad), 0.0))
    center_xy = fwd * (inner_r + pad_r * 0.58)

    pad_stations = [
        (-18.0, pad_r * 0.44, mat_shell),
        (-10.0, pad_r * 0.56, mat_pearl),
        (-2.0,  pad_r * 0.74, mat_pearl),
        (5.0,   pad_r * 0.94, mat_pearl),
        (9.8,   pad_r * 1.04, mat_pearl),
        (12.2,  pad_r * 1.02, mat_pearl),
        (12.8,  pad_r * 0.95, mat_shell),
        (12.0,  pad_r * 0.89, mat_shell),
        (12.0,  pad_r * 0.12, mat_shell),
    ]
    _add_bio_revolved_shell(
        bm, uv, (center_xy.x, center_xy.y), pad_stations,
        segs=24, rib_freq=12, rib_amp=0.014, uv_u_rep=3.0, uv_v_scale=0.032,
        cap_bot=True, cap_top=True, min_z_clamp=-18.0,
    )

    # Glowing cyan landing-guide perimeter ring + inner center-dot guide ring
    ring_stations = [
        (12.10, pad_r * 0.84, mat_cyan),
        (12.34, pad_r * 0.82, mat_cyan),
        (12.34, pad_r * 0.76, mat_cyan),
        (12.10, pad_r * 0.74, mat_cyan),
    ]
    _add_bio_revolved_shell(
        bm, uv, (center_xy.x, center_xy.y), ring_stations,
        segs=24, uv_u_rep=4.0, uv_v_scale=0.15,
    )
    dot_stations = [
        (12.10, pad_r * 0.24, mat_cyan),
        (12.32, pad_r * 0.22, mat_cyan),
        (12.32, pad_r * 0.16, mat_cyan),
        (12.10, pad_r * 0.14, mat_cyan),
    ]
    _add_bio_revolved_shell(
        bm, uv, (center_xy.x, center_xy.y), dot_stations,
        segs=24, uv_u_rep=2.0, uv_v_scale=0.15,
    )

    # Cantilevered organic pearl-coral neck bridge tying landing pad smoothly to seawall
    neck_pts = [
        fwd * (inner_r - 12.0) + Vector((0, 0, deck_z - 3.6)),
        fwd * (inner_r - 2.0) + Vector((0, 0, deck_z - 2.5)),
        fwd * (inner_r + pad_r * 0.18) + Vector((0, 0, deck_z - 2.2)),
    ]
    _add_sculpted_rib_beam(
        bm, uv, neck_pts,
        [Vector((0, 0, 1))] * 3,
        [pad_r * 1.24, pad_r * 1.08, pad_r * 0.96],
        [6.6, 5.0, 4.4],
        mat_pearl, uv_v_scale=0.03,
    )

    # Smooth arched pearl-coral harbor control cowl at inner edge of pad (14 smooth spline steps!)
    cowl_ctrl = []
    cowl_outs = []
    cowl_w = []
    cowl_d = []
    for k in range(7):
        t = k / 6.0
        ang = -math.pi * 0.44 + math.pi * 0.88 * t
        px = center_xy - fwd * (pad_r * 0.62 * math.cos(ang * 0.82)) + side * (pad_r * 0.74 * math.sin(ang))
        pz = deck_z + 1.2 + 9.4 * math.cos(ang * 1.08)
        cowl_ctrl.append(Vector((px.x, px.y, pz)))
        cowl_outs.append((fwd * 0.35 + Vector((0, 0, 1.0))).normalized())
        cowl_w.append(7.2 + 2.6 * math.cos(ang))
        cowl_d.append(3.0 + 1.4 * math.cos(ang))
    _add_sculpted_rib_beam(
        bm, uv, cowl_ctrl, cowl_outs, cowl_w, cowl_d,
        mat_pearl, uv_v_scale=0.04, smooth_samples=14,
    )

    vp_pts = [p + fwd * 1.8 - Vector((0, 0, 1.6)) for p in cowl_ctrl[1:-1]]
    _add_sculpted_rib_beam(
        bm, uv, vp_pts, [fwd] * len(vp_pts), [3.2] * len(vp_pts), [2.2] * len(vp_pts),
        mat_glass, uv_v_scale=0.08, smooth_samples=10,
    )

    # 7 perimeter docking beacon pylons around the outer rim
    for bi in range(7):
        bang = az_rad - math.pi * 0.56 + (math.pi * 1.12) * (bi / 6.0)
        bdir = Vector((math.cos(bang), math.sin(bang), 0.0))
        bpos = center_xy + bdir * (pad_r * 0.96) + Vector((0.0, 0.0, deck_z + 0.5))
        add_organic_tube(
            bm, uv, [bpos - Vector((0, 0, 0.8)), bpos + Vector((0, 0, 1.15))],
            [1.15, 0.85], mat_shell, segs=8, cap_start=True, cap_end=False,
        )
        add_organic_tube(
            bm, uv, [bpos + Vector((0, 0, 1.10)), bpos + Vector((0, 0, 2.45))],
            [0.82, 0.24], mat_cyan, segs=8, cap_start=False, cap_end=True,
        )


def _add_moncala_tidal_intake(bm, uv, az_rad, wall_r, mat_pearl, mat_shell, mat_cyan):
    """
    Prominent sculpted arched tidal intake bay & glowing cyan underwater hydro-turbine
    straddling the ocean waterline (Z = -10m .. +9m).
    """
    fwd = Vector((math.cos(az_rad), math.sin(az_rad), 0.0))
    side = Vector((-math.sin(az_rad), math.cos(az_rad), 0.0))
    port_c = fwd * (wall_r - 1.2) + Vector((0.0, 0.0, -0.8))

    arch_ctrl = []
    arch_outs = []
    for k in range(7):
        t = k / 6.0
        ang = -math.pi * 0.56 + math.pi * 1.12 * t
        p = port_c + side * (12.8 * math.sin(ang)) + Vector((0.0, 0.0, 10.2 * math.cos(ang))) + fwd * (2.8 + 2.2 * math.cos(ang))
        arch_ctrl.append(p)
        arch_outs.append((fwd * 0.72 + side * (0.45 * math.sin(ang)) + Vector((0, 0, 0.45 * math.cos(ang)))).normalized())
    _add_sculpted_rib_beam(
        bm, uv, arch_ctrl, arch_outs, [4.8] * 7, [4.4] * 7,
        mat_pearl, uv_v_scale=0.04, smooth_samples=9, min_z_clamp=-18.0,
    )

    shroud_pts = [port_c - fwd * 4.0, port_c + fwd * 1.2, port_c + fwd * 4.2]
    add_organic_tube(bm, uv, shroud_pts, [8.4, 8.6, 7.6], mat_shell, segs=24, cap_start=True, cap_end=False, min_z_clamp=-18.0)
    glow_pts = [port_c - fwd * 1.0, port_c + fwd * 2.4, port_c + fwd * 3.8]
    add_organic_tube(
        bm, uv, glow_pts, [6.2, 6.4, 5.2], mat_cyan, segs=24, flute_count=8, flute_amp=0.09,
        cap_start=True, cap_end=True, min_z_clamp=-18.0,
    )


def _add_moncala_dome_pavilion(bm, uv, center_xy, base_z, radius, height, mat_pearl, mat_shell, mat_glass, mat_cyan):
    """Sculpted smooth organic Mon Calamari pearl-shell dome pavilion on the bio-promenade."""
    cx, cy = center_xy
    stations = [
        (base_z - 2.5,            radius * 1.06, mat_pearl),
        (base_z + 1.0,            radius * 1.02, mat_pearl),
        (base_z + 1.8,            radius * 0.90, mat_glass),
        (base_z + height * 0.36,  radius * 0.88, mat_glass),
        (base_z + height * 0.44,  radius * 0.96, mat_pearl),
        (base_z + height * 0.62,  radius * 0.84, mat_pearl),
        (base_z + height * 0.76,  radius * 0.64, mat_pearl),
        (base_z + height * 0.86,  radius * 0.44, mat_glass),
        (base_z + height * 0.95,  radius * 0.22, mat_glass),
        (base_z + height * 1.00,  radius * 0.08, mat_shell),
    ]
    _add_bio_revolved_shell(
        bm, uv, (cx, cy), stations, segs=24, rib_freq=6, rib_amp=0.025,
        uv_u_rep=3.0, uv_v_scale=0.04, cap_bot=False, cap_top=True,
    )
    for ri in range(6):
        az = (2.0 * math.pi * ri) / 6.0
        rdir = Vector((math.cos(az), math.sin(az), 0.0))
        pts = [Vector((cx + rdir.x * s_r, cy + rdir.y * s_r, s_z)) for s_z, s_r, _ in stations[1:]]
        outs = [(rdir * 0.85 + Vector((0, 0, 0.35))).normalized()] * len(pts)
        _add_sculpted_rib_beam(
            bm, uv, pts, outs, [1.25] * len(pts), [0.85] * len(pts),
            mat_shell, uv_v_scale=0.05, smooth_samples=8,
        )


def _add_moncala_skybridge(bm, uv, p0, p1, arch_lift, width, height, mat_pearl, mat_shell, mat_glass, mat_cyan, steps=14):
    """
    Graceful sweeping soaring curved Mon Calamari organic sky-bridge linking spires cleanly
    across open sky, with flared junctions, pearl-coral roof, glowing harbor glass side galleries,
    metallic structural keel arch & glowing underside nav strip.
    """
    chord = p1 - p0
    horiz = Vector((chord.x, chord.y, 0.0))
    if horiz.length < 1e-4:
        return
    fwd = horiz.normalized()
    side = Vector((-fwd.y, fwd.x, 0.0))

    sec = [
        (0.00,  0.54, mat_pearl),
        (-0.46, 0.36, mat_pearl),
        (-0.40, 0.24, mat_glass),
        (-0.42, -0.18, mat_pearl),
        (0.00,  -0.52, mat_pearl),
        (0.42,  -0.18, mat_glass),
        (0.40,  0.24, mat_pearl),
        (0.46,  0.36, mat_pearl),
    ]
    n_s = len(sec)

    rings = []
    keel_pts = []
    keel_outs = []
    for i in range(steps + 1):
        t = i / float(steps)
        lift = arch_lift * math.sin(t * math.pi)
        flare = 1.0 + 0.44 * ((2.0 * t - 1.0) ** 4)
        w_cur = width * flare
        h_cur = height * (1.0 + 0.26 * ((2.0 * t - 1.0) ** 4))
        c = p0.lerp(p1, t) + Vector((0.0, 0.0, lift))
        ring = []
        for sf, uf, _ in sec:
            ring.append(bm.verts.new(c + side * (w_cur * sf) + Vector((0.0, 0.0, h_cur * uf))))
        rings.append((ring, t))
        keel_pts.append(c - Vector((0.0, 0.0, h_cur * 0.50)))
        keel_outs.append(Vector((0.0, 0.0, -1.0)))

    created = []
    for i in range(steps):
        r0, t0 = rings[i]
        r1, t1 = rings[i + 1]
        for k in range(n_s):
            kn = (k + 1) % n_s
            m_use = sec[k][2]
            f = bm.faces.new((r0[k], r1[k], r1[kn], r0[kn]))
            f.material_index = m_use
            f.smooth = True
            if m_use == mat_glass:
                f.loops[0][uv].uv = (t0 * 3.0, 0.08)
                f.loops[1][uv].uv = (t1 * 3.0, 0.08)
                f.loops[2][uv].uv = (t1 * 3.0, 0.92)
                f.loops[3][uv].uv = (t0 * 3.0, 0.92)
            else:
                f.loops[0][uv].uv = (t0 * 2.5, k / float(n_s))
                f.loops[1][uv].uv = (t1 * 2.5, k / float(n_s))
                f.loops[2][uv].uv = (t1 * 2.5, (k + 1) / float(n_s))
                f.loops[3][uv].uv = (t0 * 2.5, (k + 1) / float(n_s))
            created.append(f)

    bmesh.ops.recalc_face_normals(bm, faces=created)

    _add_sculpted_rib_beam(
        bm, uv, keel_pts, keel_outs,
        [width * 0.28] * (steps + 1),
        [height * 0.34] * (steps + 1),
        mat_shell, uv_v_scale=0.04,
    )
    mid_i = steps // 2
    nav_pts = [
        keel_pts[mid_i - 1] - Vector((0, 0, height * 0.28)),
        keel_pts[mid_i] - Vector((0, 0, height * 0.32)),
        keel_pts[mid_i + 1] - Vector((0, 0, height * 0.28)),
    ]
    add_organic_tube(bm, uv, nav_pts, [0.55, 0.88, 0.55], mat_cyan, segs=10, cap_start=True, cap_end=True)


def _eval_hero_spire_radius(t):
    """Smooth analytic Mon Calamari double-bulbous pearl-coral spire profile for t in [0..1]."""
    # Base flare -> sculpted waist (t~0.24) -> Grand Civic Bubble-Chamber (t~0.48)
    # -> upper waist (t~0.68) -> High-Council Observation Bulb (t~0.79) -> graceful dome apex (t=1.0)
    r = (
        34.0 * ((1.0 - t) ** 0.72)
        + 10.5 * math.exp(-((t - 0.00) / 0.14) ** 2)
        + 11.2 * math.exp(-((t - 0.48) / 0.13) ** 2)
        + 6.2 * math.exp(-((t - 0.79) / 0.095) ** 2)
        - 3.8 * math.exp(-((t - 0.24) / 0.10) ** 2)
    )
    # Smoothly close dome into crown finial at t > 0.84
    if t > 0.84:
        u = (t - 0.84) / 0.16
        r *= math.sqrt(max(0.002, 1.0 - (u ** 2.1) * 0.992))
    return max(1.2, r)


def _eval_sec_spire_radius(t, max_r):
    """Smooth analytic organic secondary Mon Calamari bubble-spire profile for t in [0..1]."""
    r = max_r * (
        0.92 * ((1.0 - t) ** 0.55)
        + 0.30 * math.exp(-((t - 0.00) / 0.15) ** 2)
        + 0.44 * math.exp(-((t - 0.54) / 0.17) ** 2)
        - 0.22 * math.exp(-((t - 0.24) / 0.11) ** 2)
    )
    if t > 0.76:
        u = (t - 0.76) / 0.24
        r *= math.sqrt(max(0.004, 1.0 - (u ** 2.0) * 0.990))
    return max(0.8, r)


def _add_moncala_secondary_spire(
    bm, uv, base_xy, base_z, top_z, max_r, lean_out_xy, yaw_fin,
    mat_pearl, mat_shell, mat_glass, mat_cyan,
):
    """
    Silky-smooth organic Mon Calamari secondary bubble-spire tower (24 radial segs, 20 vertical rings)
    with smooth spline ribs, recessed glowing harbor glass galleries, aquamarine dome cap & curved fin!
    """
    h = top_z - base_z

    def lean_fn(z, cx, cy):
        t = max(0.0, min(1.0, (z - base_z) / max(1.0, h)))
        s = math.sin(t * math.pi * 0.82)
        return cx + lean_out_xy[0] * s, cy + lean_out_xy[1] * s

    # Sample 15 smooth analytic rings, stepping gracefully inward at two recessed glass galleries
    t_vals = [
        -0.06, 0.08, 0.22,
        0.30, 0.31, 0.40, 0.41,
        0.52,
        0.58, 0.59, 0.68, 0.69,
        0.79, 0.89, 0.96, 1.00,
    ]
    stations = []
    for idx, t in enumerate(t_vals):
        z = base_z + h * t
        r_base = _eval_sec_spire_radius(max(0.0, t), max_r)
        if idx in (4, 5):
            stations.append((z, r_base * 0.92, mat_glass if idx == 4 else mat_pearl))
        elif idx in (9, 10):
            stations.append((z, r_base * 0.92, mat_glass if idx == 9 else mat_pearl))
        elif idx in (13, 14):
            stations.append((z, r_base, mat_glass))
        elif idx == 15:
            stations.append((z, r_base, mat_shell))
        else:
            stations.append((z, r_base, mat_pearl))

    _add_bio_revolved_shell(
        bm, uv, base_xy, stations, segs=24, rib_freq=8, rib_amp=0.020,
        lean_fn=lean_fn, uv_u_rep=3.0, uv_v_scale=0.026, cap_bot=False, cap_top=True,
    )

    # 4 silky-smooth meridional metallic ribs hugging the exact analytic contour!
    for ri in range(4):
        az = yaw_fin + (math.pi * 0.5) * ri
        rdir = Vector((math.cos(az), math.sin(az), 0.0))
        pts = []
        outs = []
        ws = []
        ds = []
        for k in range(10):
            tk = 0.04 + 0.92 * (k / 9.0)
            sz = base_z + h * tk
            sr = _eval_sec_spire_radius(tk, max_r)
            ox, oy = lean_fn(sz, base_xy[0], base_xy[1])
            pts.append(Vector((ox + rdir.x * sr * 0.98, oy + rdir.y * sr * 0.98, sz)))
            outs.append(rdir)
            ws.append(max(1.2, max_r * 0.16 * (1.0 - 0.42 * tk)))
            ds.append(max(1.0, max_r * 0.13 * (1.0 - 0.30 * tk)))
        _add_sculpted_rib_beam(bm, uv, pts, outs, ws, ds, mat_shell, uv_v_scale=0.032)

    tx, ty = lean_fn(top_z, base_xy[0], base_xy[1])
    _add_moncala_sensor_fin(
        bm, uv, Vector((tx, ty, top_z - 2.2)), yaw_fin,
        fin_h=h * 0.24, sweep_out=max_r * 0.68, thickness=max_r * 0.16,
        mat_pearl=mat_pearl, mat_shell=mat_shell, mat_cyan=mat_cyan,
    )

    jz = base_z + h * 0.54
    jx, jy = lean_fn(jz, base_xy[0], base_xy[1])
    return Vector((jx, jy, jz))


def build_mon_cala_coral_city(repo_root, mc_tex):
    clear_scene()
    MAT_PEARL = 0
    MAT_SHELL = 1
    MAT_GLASS = 2
    MAT_CYAN = 3

    mats = [
        make_pbr_mat(
            "MonCalaPearlCoral",
            alb_path=mc_tex["pearl_alb"],
            nrm_path=mc_tex["pearl_nrm"],
            orm_path=mc_tex["pearl_orm"],
            nrm_strength=1.15,
            double_sided=False,
        ),
        make_pbr_mat(
            "MonCalaDeepShell",
            alb_path=mc_tex["shell_alb"],
            nrm_path=mc_tex["shell_nrm"],
            orm_path=mc_tex["shell_orm"],
            nrm_strength=1.22,
            double_sided=False,
        ),
        make_pbr_mat(
            "MonCalaHarborGlass",
            alb_path=mc_tex["glass_alb"],
            nrm_path=mc_tex["glass_nrm"],
            orm_path=mc_tex["glass_orm"],
            emi_path=mc_tex["glass_emi"],
            emi_str=2.35,
            nrm_strength=1.05,
            double_sided=False,
        ),
        make_pbr_mat(
            "MonCalaBeaconCyan",
            alb_path=mc_tex["beacon_alb"],
            nrm_path=mc_tex["beacon_nrm"],
            orm_path=mc_tex["beacon_orm"],
            emi_path=mc_tex["beacon_emi"],
            emi_str=3.55,
            nrm_strength=0.80,
            double_sided=False,
        ),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # -----------------------------------------------------------------------
    # 1. SCULPTED ORGANIC FOUNDATION ATOLL & SUBMERGED HYDRO-SKIRT (Z = -18m .. +18m)
    # -----------------------------------------------------------------------
    atoll_stations = [
        (-18.0, 128.0, MAT_SHELL),
        (-10.5, 134.5, MAT_SHELL),
        (-3.0,  139.0, MAT_PEARL),  # Swell-breaking coral wave lip at Z = 0
        (3.5,   136.5, MAT_PEARL),
        (7.8,   127.0, MAT_PEARL),
        (9.5,   120.5, MAT_GLASS),  # Lower waterline harbor viewport band
        (14.5,  118.0, MAT_GLASS),
        (16.0,  122.0, MAT_PEARL),  # Overhanging curved seawall promenade lip
        (18.5,  116.0, MAT_PEARL),
        (17.5,  102.5, MAT_SHELL),
    ]
    _add_bio_revolved_shell(
        bm, uv, (0.0, 0.0), atoll_stations, segs=48, rib_freq=16, rib_amp=0.016,
        uv_u_rep=10.0, uv_v_scale=0.022, cap_bot=True, cap_top=False, min_z_clamp=-18.0,
    )

    # Smooth sweeping radial hydro-buttress fins rising from submerged keel (-18m) to seawall (+19m)
    pad_angles_deg = [20.0, 110.0, 200.0, 290.0]
    intake_angles_deg = [50.0, 80.0, 140.0, 170.0, 230.0, 260.0, 320.0, 350.0]
    for bi in range(12):
        az_deg = bi * 30.0 + 5.0
        if any(abs(((az_deg - pa + 180.0) % 360.0) - 180.0) < 12.0 for pa in pad_angles_deg):
            continue
        az = math.radians(az_deg)
        rdir = Vector((math.cos(az), math.sin(az), 0.0))
        pts = [
            rdir * 133.0 + Vector((0, 0, -18.0)),
            rdir * 141.5 + Vector((0, 0, -4.5)),
            rdir * 138.5 + Vector((0, 0, 5.5)),
            rdir * 125.5 + Vector((0, 0, 14.5)),
            rdir * 116.0 + Vector((0, 0, 19.2)),
        ]
        _add_sculpted_rib_beam(
            bm, uv, pts, [rdir] * 5,
            [7.0, 7.8, 6.6, 5.0, 3.6],
            [6.2, 7.4, 5.8, 4.4, 2.8],
            MAT_SHELL, uv_v_scale=0.028, smooth_samples=9, min_z_clamp=-18.0,
        )

    # 8 arched tidal intake bays + prominent glowing cyan waterline hydro-turbines
    for ia_deg in intake_angles_deg:
        _add_moncala_tidal_intake(bm, uv, math.radians(ia_deg), 137.0, MAT_PEARL, MAT_SHELL, MAT_CYAN)

    # 4 cantilevered semicircular starship harbor landing pads (outer reach ~160.2m -> ~320m dia!)
    for pa_deg in pad_angles_deg:
        _add_moncala_harbor_pad(
            bm, uv, math.radians(pa_deg),
            inner_r=124.2, pad_r=27.2, deck_z=12.0,
            mat_pearl=MAT_PEARL, mat_shell=MAT_SHELL, mat_glass=MAT_GLASS, mat_cyan=MAT_CYAN,
        )

    # -----------------------------------------------------------------------
    # 2. TERRACED ANNULAR BIO-PROMENADE RINGS (Z = +16m .. +58m)
    # -----------------------------------------------------------------------
    promenade_stations = [
        (16.0,  106.0, MAT_PEARL),
        (20.5,  102.5, MAT_PEARL),
        (22.0,  98.0,  MAT_GLASS),
        (28.5,  96.0,  MAT_GLASS),
        (30.2,  100.5, MAT_PEARL),
        (32.5,  96.8,  MAT_PEARL),
        (31.8,  83.5,  MAT_SHELL),
        (33.0,  84.5,  MAT_PEARL),
        (36.0,  80.5,  MAT_GLASS),
        (41.8,  78.5,  MAT_GLASS),
        (43.5,  82.5,  MAT_PEARL),
        (45.5,  78.5,  MAT_PEARL),
        (44.8,  64.5,  MAT_SHELL),
        (46.0,  65.5,  MAT_PEARL),
        (49.5,  60.0,  MAT_GLASS),
        (54.5,  57.5,  MAT_GLASS),
        (56.5,  61.0,  MAT_PEARL),
        (58.5,  55.5,  MAT_PEARL),
        (57.2,  35.5,  MAT_SHELL),
    ]
    _add_bio_revolved_shell(
        bm, uv, (0.0, 0.0), promenade_stations, segs=48, rib_freq=12, rib_amp=0.018,
        uv_u_rep=8.0, uv_v_scale=0.024, cap_bot=False, cap_top=True,
    )

    # 16 smooth sweeping organic support arches climbing Tier 1 -> Tier 2
    for ai in range(16):
        az = math.radians(ai * 22.5 + 11.25)
        rdir = Vector((math.cos(az), math.sin(az), 0.0))
        pts = [
            rdir * 108.5 + Vector((0, 0, 17.0)),
            rdir * 104.5 + Vector((0, 0, 25.0)),
            rdir * 100.5 + Vector((0, 0, 31.8)),
            rdir * 86.5 + Vector((0, 0, 35.0)),
            rdir * 82.8 + Vector((0, 0, 44.8)),
        ]
        _add_sculpted_rib_beam(
            bm, uv, pts, [rdir] * 5,
            [4.2, 3.6, 3.2, 3.4, 2.8],
            [3.4, 3.2, 2.8, 3.0, 2.4],
            MAT_PEARL, uv_v_scale=0.032, smooth_samples=9,
        )

    # 8 silky-smooth inner coral flying-buttress arches curving from Tier 2 cleanly into Hero Base
    # (kept below Z=63m so the soaring curved sky-bridges above them read cleanly against the sky!)
    for ai in range(8):
        az = math.radians(ai * 45.0 + 22.5)
        rdir = Vector((math.cos(az), math.sin(az), 0.0))
        pts = [
            rdir * 66.5 + Vector((0, 0, 44.5)),
            rdir * 61.0 + Vector((0, 0, 52.8)),
            rdir * 50.5 + Vector((0, 0, 58.2)),
            rdir * 38.5 + Vector((0, 0, 59.8)),
            rdir * 30.5 + Vector((0, 0, 62.5)),
        ]
        _add_sculpted_rib_beam(
            bm, uv, pts, [(rdir * 0.60 + Vector((0, 0, 0.80))).normalized()] * 5,
            [3.6, 3.2, 2.8, 2.6, 2.4],
            [3.0, 2.8, 2.5, 2.4, 2.2],
            MAT_SHELL, uv_v_scale=0.034, smooth_samples=11,
        )

    # 4 sculpted pearl-shell dome pavilions nestled on the Bio-Promenade rings
    pav_specs = [
        (65.0,  91.0, 31.5, 11.4, 16.8),
        (155.0, 91.0, 31.5, 10.8, 15.8),
        (245.0, 91.0, 31.5, 11.6, 17.2),
        (335.0, 91.0, 31.5, 10.6, 15.4),
    ]
    for paz_deg, pr_d, pz, pdr, pdh in pav_specs:
        paz = math.radians(paz_deg)
        _add_moncala_dome_pavilion(
            bm, uv, (math.cos(paz) * pr_d, math.sin(paz) * pr_d),
            pz, pdr, pdh, MAT_PEARL, MAT_SHELL, MAT_GLASS, MAT_CYAN,
        )

    # -----------------------------------------------------------------------
    # 3. HERO CENTRAL MON CALAMARI PEARL-CORAL BUBBLE-SPIRE (Z = +44m .. +142m)
    #    Silky-smooth analytic 24-ring x 36-seg double-bulbous bio-architecture!
    # -----------------------------------------------------------------------
    z0_h, z1_h = 44.0, 131.5
    h_span = z1_h - z0_h
    t_hero = [
        0.00, 0.08, 0.16, 0.23,
        0.26, 0.27, 0.34, 0.35,   # Recessed lower civic gallery
        0.41, 0.46, 0.50,
        0.52, 0.53, 0.60, 0.61,   # Recessed Grand Civic Chamber panoramic glass ribbon
        0.67, 0.73, 0.78, 0.82,   # Sculpted waist -> High-Council Observation Bulb
        0.84, 0.88, 0.92, 0.96, 0.99, 1.00,  # Smooth Aquamarine Bio-Dome Cap -> finial
    ]
    hero_stations = []
    for idx, t in enumerate(t_hero):
        z = z0_h + h_span * t
        rb = _eval_hero_spire_radius(t)
        if idx in (5, 6):
            hero_stations.append((z, rb * 0.93, MAT_GLASS if idx == 5 else MAT_PEARL))
        elif idx in (12, 13):
            hero_stations.append((z, rb * 0.93, MAT_GLASS if idx == 12 else MAT_PEARL))
        elif idx in (19, 20, 21, 22):
            hero_stations.append((z, rb, MAT_GLASS))
        elif idx >= 23:
            hero_stations.append((z, rb, MAT_SHELL))
        else:
            hero_stations.append((z, rb, MAT_PEARL))

    _add_bio_revolved_shell(
        bm, uv, (0.0, 0.0), hero_stations, segs=36, rib_freq=12, rib_amp=0.016,
        uv_u_rep=6.0, uv_v_scale=0.022, cap_bot=False, cap_top=True,
    )

    # 6 silky-smooth curved helical structural ribs evaluated densely (14 points each -> ZERO kinks!)
    for ri in range(6):
        az0 = math.radians(ri * 60.0 + 18.0)
        pts = []
        outs = []
        ws = []
        ds = []
        n_rp = 14
        for k in range(n_rp):
            t = 0.06 + 0.92 * (k / float(n_rp - 1))
            sz = z0_h + h_span * t
            sr = _eval_hero_spire_radius(t)
            az = az0 + 0.34 * math.sin(t * math.pi * 0.88)
            rdir = Vector((math.cos(az), math.sin(az), 0.0))
            pts.append(Vector((rdir.x * sr * 0.99, rdir.y * sr * 0.99, sz)))
            outs.append(rdir)
            ws.append(4.4 * (1.0 - 0.56 * t))
            ds.append(3.0 * (1.0 - 0.44 * t))
        _add_sculpted_rib_beam(bm, uv, pts, outs, ws, ds, MAT_SHELL, uv_v_scale=0.028)

    # Sculpted curved pearl-coral cantilevered balcony ring hugging the Grand Civic Bubble-Chamber belly
    balc_z = z0_h + h_span * 0.48
    balc_r = _eval_hero_spire_radius(0.48)
    balc_stations = [
        (balc_z - 3.0, balc_r * 0.96, MAT_PEARL),
        (balc_z - 0.8, balc_r + 3.4,  MAT_PEARL),
        (balc_z + 1.0, balc_r + 3.6,  MAT_PEARL),
        (balc_z + 2.2, balc_r + 1.4,  MAT_SHELL),
        (balc_z + 2.4, balc_r * 0.95, MAT_SHELL),
    ]
    _add_bio_revolved_shell(
        bm, uv, (0.0, 0.0), balc_stations, segs=36, rib_freq=6, rib_amp=0.032,
        uv_u_rep=6.0, uv_v_scale=0.04,
    )

    # Asymmetric heroic sweeping curved coral hydro-sail sensor fins soaring cleanly to Z = +142.0m!
    _add_moncala_sensor_fin(
        bm, uv, Vector((0.0, 0.0, 126.2)), math.radians(28.0),
        fin_h=14.8, sweep_out=12.4, thickness=2.6,
        mat_pearl=MAT_PEARL, mat_shell=MAT_SHELL, mat_cyan=MAT_CYAN,
    )
    _add_moncala_sensor_fin(
        bm, uv, Vector((0.0, 0.0, 124.2)), math.radians(172.0),
        fin_h=9.6, sweep_out=8.4, thickness=1.9,
        mat_pearl=MAT_PEARL, mat_shell=MAT_SHELL, mat_cyan=MAT_CYAN,
    )
    _add_moncala_sensor_fin(
        bm, uv, Vector((0.0, 0.0, 123.6)), math.radians(-85.0),
        fin_h=7.8, sweep_out=7.2, thickness=1.7,
        mat_pearl=MAT_PEARL, mat_shell=MAT_SHELL, mat_cyan=MAT_CYAN,
    )
    add_organic_tube(
        bm, uv, [Vector((0, 0, 128.8)), Vector((0, 0, 130.2))],
        [6.6, 5.2], MAT_CYAN, segs=24, cap_start=False, cap_end=False,
    )

    # -----------------------------------------------------------------------
    # 4. FOUR ASYMMETRICAL ORBITING SECONDARY CORAL TOWERS + SOARING SKY-BRIDGES
    # -----------------------------------------------------------------------
    sec_specs = [
        # (az_deg, dist_r, base_z, top_z, max_r, lean_mag, fin_yaw_deg)
        (48.0,  64.0, 34.0, 102.0, 14.4, 4.4, 48.0),
        (138.0, 68.0, 32.0, 93.0,  13.4, 4.8, 138.0),
        (226.0, 62.0, 34.0, 86.0,  12.8, 4.0, 226.0),
        (316.0, 66.0, 32.0, 78.0,  12.0, 4.2, 316.0),
    ]
    bridge_anchors = []
    for saz_deg, sr_d, sbz, stz, smr, slean, sfy in sec_specs:
        saz = math.radians(saz_deg)
        bxy = (math.cos(saz) * sr_d, math.sin(saz) * sr_d)
        lxy = (math.cos(saz) * slean, math.sin(saz) * slean)
        j_pt = _add_moncala_secondary_spire(
            bm, uv, bxy, sbz, stz, smr, lxy, math.radians(sfy),
            MAT_PEARL, MAT_SHELL, MAT_GLASS, MAT_CYAN,
        )
        bridge_anchors.append((saz, j_pt, smr))

    # 4 heroic radial soaring arched sky-bridges connecting all 4 orbiting towers to Central Spire!
    for saz, j_pt, smr in bridge_anchors:
        rdir = Vector((math.cos(saz), math.sin(saz), 0.0))
        p_in = rdir * 25.0 + Vector((0.0, 0.0, max(72.0, min(86.0, j_pt.z + 8.0))))
        p_out = j_pt - rdir * (smr * 0.42)
        _add_moncala_skybridge(
            bm, uv, p_in, p_out,
            arch_lift=7.5, width=6.2, height=5.4,
            mat_pearl=MAT_PEARL, mat_shell=MAT_SHELL, mat_glass=MAT_GLASS, mat_cyan=MAT_CYAN,
            steps=12,
        )

    # 4 sweeping perimeter arc sky-bridges linking adjacent orbiting towers across open sky!
    for i in range(4):
        saz_a, ja, mra = bridge_anchors[i]
        saz_b, jb, mrb = bridge_anchors[(i + 1) % 4]
        z_br = min(ja.z, jb.z) - 6.0
        pa = Vector((ja.x, ja.y, z_br))
        pb = Vector((jb.x, jb.y, z_br))
        dab = (pb - pa).normalized()
        pa_e = pa + dab * (mra * 0.42)
        pb_e = pb - dab * (mrb * 0.42)
        _add_moncala_skybridge(
            bm, uv, pa_e, pb_e,
            arch_lift=8.0, width=4.8, height=4.4,
            mat_pearl=MAT_PEARL, mat_shell=MAT_SHELL, mat_glass=MAT_GLASS, mat_cyan=MAT_CYAN,
            steps=12,
        )

    obj = finalize_mesh_obj("MonCala_Coral_City", bm, mats, split_angle_deg=44.0, recalc_global=False)
    out_glb = os.path.join(repo_root, "assets", "env", "mon_cala_coral_city.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 6. Mesh Finalization, glTF 2.0 Export & Verification Inspector
# ===========================================================================

def finalize_mesh_obj(name, bm, mats, split_angle_deg=42.0, recalc_global=True):
    if recalc_global:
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
# 7. 2x2 High-Resolution Studio Verification Sheet Renderer
# ===========================================================================

def _setup_studio_env(mode="umbara"):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 768
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"

    world = bpy.data.worlds.new("StudioWorld_" + mode)
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")

    def add_sun(name, rot_deg, energy, col):
        ldata = bpy.data.lights.new(name, type="SUN")
        ldata.energy = energy
        ldata.color = col
        ldata.angle = math.radians(3.0)
        lobj = bpy.data.objects.new(name, ldata)
        lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lobj)

    if mode == "umbara":
        scene.view_settings.exposure = 0.32
        if bg:
            bg.inputs["Color"].default_value = (0.025, 0.044, 0.125, 1.0)
            bg.inputs["Strength"].default_value = 0.72
        # Cool moonlight key + bright cyan-blue misty rim so gnarled bark flutes gleam cleanly!
        add_sun("UmbaraMoonKey", (46, 0, -42), 2.15, (0.62, 0.78, 1.00))
        add_sun("UmbaraMistRim", (102, 0, 140), 1.65, (0.34, 0.82, 1.00))
        add_sun("UmbaraFill", (65, 0, 58), 0.90, (0.48, 0.62, 0.95))

        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=240.0)
        for v in bm.verts:
            v.co.z = 0.0
        me = bpy.data.meshes.new("UmbaraGroundRef")
        bm.to_mesh(me)
        bm.free()
        mg = bpy.data.materials.new("UmbaraGroundMat")
        mg.use_nodes = True
        bsdf = mg.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (0.032, 0.048, 0.092, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.72
        me.materials.append(mg)
        gobj = bpy.data.objects.new("UmbaraGroundRef", me)
        bpy.context.collection.objects.link(gobj)
    else:
        scene.view_settings.exposure = 0.06
        if bg:
            # Crisp deep azure maritime horizon sky
            bg.inputs["Color"].default_value = (0.16, 0.42, 0.68, 1.0)
            bg.inputs["Strength"].default_value = 0.88
        add_sun("MonCalaSunKey", (42, 0, -38), 4.10, (1.00, 0.95, 0.86))
        add_sun("MonCalaSeaFill", (72, 0, 132), 1.45, (0.36, 0.82, 0.98))
        add_sun("MonCalaRim", (110, 0, 52), 1.15, (0.98, 0.98, 1.00))

        # Rich dark sapphire sea reference plane at waterline Z = 0 with subtle ocean ripple bump!
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=2800.0)
        for v in bm.verts:
            v.co.z = 0.0
        me = bpy.data.meshes.new("MonCalaOceanRef")
        bm.to_mesh(me)
        bm.free()
        mo = bpy.data.materials.new("MonCalaOceanMat")
        mo.use_nodes = True
        nt = mo.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (0.006, 0.034, 0.110, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.44
        bsdf.inputs["Metallic"].default_value = 0.04
        if "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = 0.24
        # Subtle procedural ocean wave bump
        tex_n = nt.nodes.new("ShaderNodeTexNoise")
        tex_n.inputs["Scale"].default_value = 56.0
        tex_n.inputs["Detail"].default_value = 6.0
        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.22
        nt.links.new(tex_n.outputs["Fac"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
        me.materials.append(mo)
        oobj = bpy.data.objects.new("MonCalaOceanRef", me)
        bpy.context.collection.objects.link(oobj)


def render_wave2_studio_sheet(all_stats, studio_out, tmp_dir):
    os.makedirs(tmp_dir, exist_ok=True)
    os.makedirs(os.path.dirname(studio_out), exist_ok=True)

    u_st = all_stats["umbara_flora"]
    m_st = all_stats["mon_cala_coral_city"]

    views = [
        # Panel 1: Umbara Flora Wide Silhouette (full 38m height + grounded roots framed cleanly!)
        (
            f"1. UMBARA FLORA WIDE ({u_st['tris']:,} tris | {u_st['bbox_size'][0]:.0f}x{u_st['bbox_size'][2]:.0f}m | Y={u_st['bbox_min'][1]:.1f}..{u_st['bbox_max'][1]:.1f}m)",
            u_st["path"],
            "umbara",
            (44.0, -54.0, 21.0),
            (0.0, 0.0, 18.8),
            38.0,
        ),
        # Panel 2: Umbara Flora Closeup on Canopy Veins, Spore Tendrils, Shelf-Fungi & Gnarled Bark
        (
            "2. UMBARA FLORA CLOSEUP: VEINED UMBRELLAS, SPORE PODS, SHELF-FUNGI & BARK",
            u_st["path"],
            "umbara",
            (18.0, -21.5, 22.0),
            (-0.8, 0.2, 23.0),
            44.0,
        ),
        # Panel 3: Mon Cala Coral City Wide Heroic 3/4 View over Dark Sapphire Sea
        (
            f"3. MON CALA CORAL CITY WIDE ({m_st['tris']:,} tris | {m_st['bbox_size'][0]:.0f}m dia | Y={m_st['bbox_min'][1]:.1f}..{m_st['bbox_max'][1]:.1f}m)",
            m_st["path"],
            "moncala",
            (265.0, -330.0, 156.0),
            (0.0, 0.0, 54.0),
            38.0,
        ),
        # Panel 4: Mon Cala Coral City Closeup on Central Spires, Sky-Bridges & Glowing Harbor Decks
        (
            "4. MON CALA CLOSEUP: PEARL-CORAL SPIRES, SKY-BRIDGES, DOME PAVILIONS & HARBORS",
            m_st["path"],
            "moncala",
            (142.0, -178.0, 102.0),
            (2.0, -4.0, 74.0),
            42.0,
        ),
    ]

    rendered = []
    for vi, (label, glb_p, mode, cam_pos, target, lens) in enumerate(views):
        clear_scene()
        bpy.ops.import_scene.gltf(filepath=glb_p)
        _setup_studio_env(mode=mode)

        scene = bpy.context.scene
        cam_d = bpy.data.cameras.new("StudioCam")
        cam_d.clip_start = 0.25
        cam_d.clip_end = 8000.0
        cam_d.lens = lens
        cam_o = bpy.data.objects.new("StudioCam", cam_d)
        bpy.context.collection.objects.link(cam_o)
        scene.camera = cam_o

        cam_o.location = Vector(cam_pos)
        cam_o.rotation_euler = (Vector(target) - Vector(cam_pos)).to_track_quat("-Z", "Y").to_euler()
        png_p = os.path.join(tmp_dir, f"wave2_view_{vi}.png")
        scene.render.filepath = png_p
        bpy.ops.render.render(write_still=True)
        rendered.append((label, png_p))

    tile_w, tile_h = 1024, 768
    cols, rows = 2, 2
    hdr_h = 48
    sheet = Image.new("RGB", (tile_w * cols, tile_h * rows + hdr_h), (12, 18, 28))
    draw = ImageDraw.Draw(sheet)
    try:
        font_hdr = ImageFont.truetype("arial.ttf", 22)
        font_lbl = ImageFont.truetype("arial.ttf", 17)
    except Exception:
        font_hdr = ImageFont.load_default()
        font_lbl = ImageFont.load_default()

    hdr_txt = (
        f"WAVE 2 AAA HERO ASSETS v0.23.3  |  "
        f"Umbara Flora: {u_st['tris']:,}t, {len(u_st['materials'])} mats, {u_st['size_kb']:.0f}KB  |  "
        f"Mon Cala Coral City: {m_st['tris']:,}t, {len(m_st['materials'])} mats, {m_st['size_kb']:.0f}KB"
    )
    draw.rectangle([0, 0, sheet.width, hdr_h], fill=(10, 18, 30))
    draw.text((18, 12), hdr_txt, fill=(210, 245, 255), font=font_hdr)

    for idx, (lbl, png_p) in enumerate(rendered):
        r = idx // cols
        c = idx % cols
        im = Image.open(png_p).convert("RGB").resize((tile_w, tile_h), Image.LANCZOS)
        x0 = c * tile_w
        y0 = hdr_h + r * tile_h
        sheet.paste(im, (x0, y0))
        draw.rectangle([x0, y0, x0 + tile_w, y0 + 30], fill=(10, 18, 30))
        draw.text((x0 + 12, y0 + 6), lbl, fill=(212, 246, 255), font=font_lbl)
        draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + tile_h - 1], outline=(48, 108, 132), width=2)

    sheet.save(studio_out, format="PNG", optimize=True)
    print(f"RENDERED 2x2 STUDIO SHEET: {studio_out} ({sheet.width}x{sheet.height})")


def main():
    repo_root, studio_out, skip_render = parse_args()
    tmp_dir = os.path.join(repo_root, "tools", "_tmp_umbara_moncala_v0233")
    os.makedirs(tmp_dir, exist_ok=True)

    umb_tex = generate_umbara_textures(os.path.join(tmp_dir, "tex_umbara"))
    mc_tex = generate_moncala_textures(os.path.join(tmp_dir, "tex_moncala"))

    all_stats = {
        "umbara_flora": build_umbara_flora(repo_root, umb_tex),
        "mon_cala_coral_city": build_mon_cala_coral_city(repo_root, mc_tex),
    }

    if not skip_render:
        render_wave2_studio_sheet(all_stats, studio_out, os.path.join(tmp_dir, "renders"))

    summary_json = os.path.splitext(studio_out)[0] + "_stats.json"
    os.makedirs(os.path.dirname(summary_json), exist_ok=True)
    with open(summary_json, "w", encoding="utf-8") as f:
        json.dump(all_stats, f, indent=2)

    if os.path.isdir(tmp_dir):
        shutil.rmtree(tmp_dir, ignore_errors=True)
    print("UMBARA_MONCALA_V0233_AAA_OK")


if __name__ == "__main__":
    main()
