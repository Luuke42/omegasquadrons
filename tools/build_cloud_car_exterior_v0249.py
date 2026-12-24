#!/usr/bin/env python3
"""
Build the XHigh AAA Film-Reference Storm IV Twin-Pod Cloud Car Exterior for Omega Squadrons
in Blender 5.3.1 (Star Wars Episode V: The Empire Strikes Back / Battlefront 2015 ILM
Studio-Scale Hero Quality + Matt Donie CAD Proportions):

  - Output GLB:  assets/fotg/cloud_car.glb
  - Target size: ~7.98m span (X), ~7.42m length (Y), ~3.16m height (Z)
  - Orientation: Blender Z-up, Nose toward -Y, Stern toward +Y, Up +Z,
                 Port (Pilot) Pod at +X -> Godot -X after rot_y=180.0,
                 Starboard (Gunner) Pod at -X -> Godot +X after rot_y=180.0.
  - Budget:      ~45,000 - 75,000 tris, packed GLB <= 6.0 MB.
  - Materials:   Cloudcar_Hull (2K Battlefront Dusty Oxidized Copper-Terracotta PBR),
                 Cloudcar_Gunmetal (2K 4-Zone Charcoal-Bronze Collar / Machined Gunmetal /
                                    Dark Satin Louver Steel / Heat-Scorched Thruster Metal),
                 Cloudcar_EmissiveGlow (Controlled Crisp Cyan-White Twin Ion Core Bars),
                 Cloudcar_CanopyGlass (OPAQUE Jet-Black Obsidian Tinted Armored Glass
                                       with Ceramic Frit Perimeter & Glossy Clearcoat!).

Re-imports the exported GLB fresh into Blender 5.3 EEVEE (AgX), verifies exact Godot
normalized coordinates (eng_z, eng_w, eng_h, engines, cannons), verifies OPAQUE glass
alphaMode, and renders a 4-panel 1600x900 studio verification contact sheet.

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
    r"\scratch\v0249_cloud_car_ext_studio.png"
)


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    sheet_out = DEFAULT_SHEET_OUT
    skip_render = False
    i = 0
    while i < len(argv):
        if argv[i] == "--out-root" and i + 1 < len(argv):
            repo_root = os.path.abspath(argv[i + 1])
            i += 2
        elif argv[i] == "--sheet-out" and i + 1 < len(argv):
            sheet_out = os.path.abspath(argv[i + 1])
            i += 2
        elif argv[i] == "--skip-render":
            skip_render = True
            i += 1
        else:
            i += 1
    return repo_root, sheet_out, skip_render


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ===========================================================================
# 1. Procedural Vectorized 2K PBR Texture Synthesis (NumPy + PIL)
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


def _aniso_noise(size, period_x=32, period_y=6, seed=71):
    cx = np.linspace(0.0, float(period_x), size, endpoint=False, dtype=np.float32)
    cy = np.linspace(0.0, float(period_y), size, endpoint=False, dtype=np.float32)
    gy, gx = np.meshgrid(cy, cx, indexing="ij")
    ix = np.floor(gx).astype(np.int64) % period_x
    iy = np.floor(gy).astype(np.int64) % period_y
    ix1 = (ix + 1) % period_x
    iy1 = (iy + 1) % period_y
    fx = gx - np.floor(gx)
    fy = gy - np.floor(gy)
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    a = _hash2(ix, iy, seed)
    b = _hash2(ix1, iy, seed)
    c = _hash2(ix, iy1, seed)
    d = _hash2(ix1, iy1, seed)
    return (a * (1.0 - ux) + b * ux) * (1.0 - uy) + (c * (1.0 - ux) + d * ux) * uy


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
    )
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
    )
    nx = -gx * strength
    ny = gy * strength
    nz = np.ones_like(height_map, dtype=np.float32)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    rgb = np.stack(
        (nx * inv_len * 0.5 + 0.5, ny * inv_len * 0.5 + 0.5, nz * inv_len * 0.5 + 0.5),
        axis=-1,
    )
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def _save_rgb(arr, path):
    if arr.dtype != np.uint8:
        arr = np.clip(arr * 255.0, 0, 255).astype(np.uint8)
    Image.fromarray(arr, mode="RGB").save(path, format="PNG")


def _draw_scratches(size, count, seed=42, width_range=(1, 2), alpha_val=1.0, vertical_bias=0.0):
    rng = np.random.RandomState(seed)
    img = Image.new("L", (size, size), 0)
    dr = ImageDraw.Draw(img)
    for _ in range(count):
        x0 = rng.randint(0, size)
        y0 = rng.randint(0, size)
        if vertical_bias > 0.0 and rng.rand() < vertical_bias:
            ang = math.pi * 0.5 + rng.uniform(-0.15, 0.15)
        else:
            ang = rng.uniform(0.0, math.tau)
        length = rng.uniform(size * 0.012, size * 0.095)
        x1 = int(x0 + math.cos(ang) * length)
        y1 = int(y0 + math.sin(ang) * length)
        w = rng.randint(width_range[0], width_range[1] + 1)
        val = int(rng.uniform(100, 255) * alpha_val)
        dr.line([(x0, y0), (x1, y1)], fill=val, width=w)
        if x1 >= size:
            dr.line([(x0 - size, y0), (x1 - size, y1)], fill=val, width=w)
        elif x1 < 0:
            dr.line([(x0 + size, y0), (x1 + size, y1)], fill=val, width=w)
    return np.asarray(img, dtype=np.float32) / 255.0


def _smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / max(1e-6, edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def gen_cloudcar_hull_maps(tmp_dir, size=2048):
    """
    2048x2048 Museum-Grade Battlefront 2015 / ILM Storm IV Hull PBR Maps (Albedo, Normal, ORM):
    Parametric pod UV layout (u in [0,1] circumferential, v in [0,1] nose->stern):
      - u = 0.00 / 1.00 : Ventral keel bottom
      - u = 0.25        : Outboard flank equator (bumper rail seam)
      - u = 0.352       : Outboard dorsal forward laser gun bay shoulder
      - u = 0.50        : Dorsal crown spine
      - u = 0.75        : Inboard flank equator (facing central nacelle)
      - v in [0.00, 0.135]: Warm weathered bronze-copper nosecone cap (NOT pitch-black!)
      - v in [0.135, 1.00]: Dusty oxidized Bespin copper-terracotta paintwork with authentic
                            curved gore panel seams, transverse bulkhead rings, panel-to-panel
                            tonal/roughness variation, delicate primer/bare-metal edge chipping,
                            countersunk micro-rivets, atmospheric rain/dust streaks, and smooth
                            feathered carbon-soot blaster scorch trailing aft of gun bay.
    """
    u_lin = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    v_lin = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    # Row 0 = Blender v=1.0 (stern), row size-1 = Blender v=0.0 (nose tip)
    vv, uu = np.meshgrid(1.0 - v_lin, u_lin, indexing="ij")

    fbm_macro = _fbm_tileable(size, 5, 5, seed=109)
    fbm_mid = _fbm_tileable(size, 18, 4, seed=229)
    fbm_fine = _fbm_tileable(size, 64, 3, seed=349)
    streak_v = _aniso_noise(size, period_x=72, period_y=7, seed=457)
    streak_fine = _aniso_noise(size, period_x=160, period_y=14, seed=563)
    scratches = _draw_scratches(size, 320, seed=619, width_range=(1, 2), alpha_val=0.82, vertical_bias=0.60)
    scratches_fine = _draw_scratches(size, 540, seed=683, width_range=(1, 1), alpha_val=0.55, vertical_bias=0.72)

    # Damp radial UV noise cleanly near nose (v<0.04) and stern (v>0.93) poles to eliminate pole pinching!
    pole_damp = _smoothstep(0.015, 0.065, vv) * (1.0 - _smoothstep(0.915, 0.985, vv))
    streak_v = 0.5 + (streak_v - 0.5) * pole_damp
    streak_fine = 0.5 + (streak_fine - 0.5) * pole_damp
    fbm_mid = 0.5 + (fbm_mid - 0.5) * (0.25 + 0.75 * pole_damp)
    fbm_fine = 0.5 + (fbm_fine - 0.5) * (0.20 + 0.80 * pole_damp)
    scratches = scratches * pole_damp
    scratches_fine = scratches_fine * pole_damp

    # ---- Authentic Battlefront 2015 Curved Gore & Bulkhead Panel Grid ----
    v_seams = [0.135, 0.235, 0.395, 0.565, 0.735, 0.875]
    u_seams = [0.14, 0.25, 0.365, 0.50, 0.635, 0.75, 0.86]

    v_idx = np.zeros_like(vv, dtype=np.int64)
    for vs in v_seams:
        v_idx += (vv > vs).astype(np.int64)
    u_idx = np.zeros_like(uu, dtype=np.int64)
    for us in u_seams:
        u_idx += (uu > us).astype(np.int64)
    panel_hash = _hash2(u_idx, v_idx, seed=739)
    panel_hash2 = _hash2(u_idx + 19, v_idx + 31, seed=773)

    seam_mask = np.zeros_like(uu, dtype=np.float32)
    seam_edge = np.zeros_like(uu, dtype=np.float32)

    for vs in v_seams:
        is_nose_seam = abs(vs - 0.135) < 0.005
        hw = 0.00205 if is_nose_seam else 0.00118
        d = np.abs(vv - vs)
        s = np.clip(1.0 - d / hw, 0.0, 1.0)
        e = np.clip(1.0 - np.abs(d - hw * 2.1) / (hw * 2.9), 0.0, 1.0)
        seam_mask = np.maximum(seam_mask, s)
        seam_edge = np.maximum(seam_edge, e * (1.25 if is_nose_seam else 0.72))

    # Gate longitudinal gore seams off cleanly on nose cap (v < 0.136) and stern dome (v > 0.875)
    stern_gate = 1.0 - _smoothstep(0.860, 0.888, vv)
    for us in u_seams:
        is_eq = (abs(us - 0.25) < 0.005) or (abs(us - 0.75) < 0.005)
        hw = 0.00155 if is_eq else 0.00108
        d = np.minimum(np.abs(uu - us), 1.0 - np.abs(uu - us))
        v_gate = _smoothstep(0.133, 0.143, vv) * (1.0 if is_eq else stern_gate)
        s = np.clip(1.0 - d / hw, 0.0, 1.0) * v_gate
        e = np.clip(1.0 - np.abs(d - hw * 2.0) / (hw * 2.7), 0.0, 1.0) * v_gate
        seam_mask = np.maximum(seam_mask, s)
        seam_edge = np.maximum(seam_edge, e * (0.95 if is_eq else 0.62))

    # Flush recessed maintenance hatch outlines (placed cleanly away from secondary UV patch!)
    hatch_boxes = [
        (0.405, 0.475, 0.425, 0.535),
        (0.775, 0.840, 0.595, 0.705),
        (0.165, 0.225, 0.595, 0.705),
        (0.415, 0.475, 0.765, 0.845),
    ]
    for (u0, u1, v0, v1) in hatch_boxes:
        in_u = (uu >= u0) & (uu <= u1)
        in_v = (vv >= v0) & (vv <= v1)
        du = np.minimum(np.abs(uu - u0), np.abs(uu - u1))
        dv = np.minimum(np.abs(vv - v0), np.abs(vv - v1))
        edge_u = np.clip(1.0 - du / 0.00095, 0.0, 1.0) * in_v
        edge_v = np.clip(1.0 - dv / 0.00095, 0.0, 1.0) * in_u
        seam_mask = np.maximum(seam_mask, np.maximum(edge_u, edge_v) * 0.82)

    # Fine flush countersunk micro-rivet rows flanking panel seams (authentic Battlefront detail)
    rivet_mask = np.zeros_like(uu, dtype=np.float32)
    riv_freq_u = 168.0
    riv_freq_v = 148.0
    ru_cell = (uu * riv_freq_u) % 1.0 - 0.5
    rv_cell = (vv * riv_freq_v) % 1.0 - 0.5
    riv_gate = _smoothstep(0.145, 0.165, vv) * (1.0 - _smoothstep(0.855, 0.880, vv))
    for vs in v_seams:
        for sgn in (-1.0, 1.0):
            dv = (vv - (vs + sgn * 0.0044)) * riv_freq_v
            r2 = ru_cell * ru_cell + dv * dv
            rivet_mask = np.maximum(rivet_mask, np.clip(1.0 - r2 / 0.020, 0.0, 1.0) * riv_gate)
    for us in u_seams:
        for sgn in (-1.0, 1.0):
            du = (uu - (us + sgn * 0.0044)) * riv_freq_u
            r2 = du * du + rv_cell * rv_cell
            rivet_mask = np.maximum(rivet_mask, np.clip(1.0 - r2 / 0.020, 0.0, 1.0) * riv_gate)

    # ---- Base Paint Color: Rich Authentic Battlefront 2015 Weathered Copper-Terracotta ----
    # Deep oxidized burnt copper-terracotta (NOT washed-out pale salmon!), with dramatic panel
    # tonal variation, warm sunlit copper crown wear, and crisp dark hairline seam contrast.
    base_r = (
        0.555
        + (panel_hash - 0.5) * 0.088
        + (fbm_macro - 0.5) * 0.135
        + (fbm_mid - 0.5) * 0.082
        + (streak_v - 0.5) * 0.070
    )
    base_g = (
        0.248
        + (panel_hash - 0.5) * 0.044
        + (fbm_macro - 0.5) * 0.068
        + (fbm_mid - 0.5) * 0.042
        + (streak_v - 0.5) * 0.036
    )
    base_b = (
        0.132
        + (panel_hash2 - 0.5) * 0.024
        + (fbm_macro - 0.5) * 0.036
        + (fbm_mid - 0.5) * 0.022
        + (streak_v - 0.5) * 0.020
    )

    # Warm sunlit worn-copper highlight patina along curved dorsal crown
    dorsal_lift = np.exp(-((uu - 0.50) / 0.25) ** 2) * (0.45 + 0.55 * fbm_mid)
    base_r += dorsal_lift * 0.072
    base_g += dorsal_lift * 0.042
    base_b += dorsal_lift * 0.022

    # Restrained Bespin cloud-mist oxidation scuffs (controlled so copper stays rich, never pastel!)
    chalk = _smoothstep(0.58, 0.88, fbm_mid * 0.55 + streak_v * 0.45) * 0.21
    base_r = base_r * (1.0 - chalk) + 0.72 * chalk
    base_g = base_g * (1.0 - chalk) + 0.48 * chalk
    base_b = base_b * (1.0 - chalk) + 0.34 * chalk

    # Rich weathered oil/soot patina mottles (warm burnt-umber smudges matching Battlefront!)
    oil_smudge = _smoothstep(0.60, 0.88, (1.0 - fbm_macro) * 0.55 + streak_fine * 0.45) * 0.34
    base_r *= (1.0 - oil_smudge * 0.44)
    base_g *= (1.0 - oil_smudge * 0.50)
    base_b *= (1.0 - oil_smudge * 0.54)

    # Subtle darker warm burnt-sienna under-belly atmospheric grime
    belly_grime = (1.0 - np.sin(np.clip(uu, 0.0, 1.0) * math.pi)) * 0.24 * (0.6 + 0.4 * fbm_macro)
    base_r *= (1.0 - belly_grime * 0.42)
    base_g *= (1.0 - belly_grime * 0.48)
    base_b *= (1.0 - belly_grime * 0.52)

    # ---- Warm Weathered Bronze-Copper Nosecone Cap (v < 0.135) ----
    # Authentic Battlefront/CAD tone: rich weathered bronze-sienna (~25% deeper than hull, NEVER black!)
    nose_mask = 1.0 - _smoothstep(0.133, 0.137, vv)
    nose_var = (fbm_mid - 0.5) * 0.058 + (streak_v - 0.5) * 0.032 + dorsal_lift * 0.038
    nose_r = 0.388 + nose_var
    nose_g = 0.172 + nose_var * 0.52
    nose_b = 0.094 + nose_var * 0.34
    base_r = base_r * (1.0 - nose_mask) + nose_r * nose_mask
    base_g = base_g * (1.0 - nose_mask) + nose_g * nose_mask
    base_b = base_b * (1.0 - nose_mask) + nose_b * nose_mask

    # Subtle equatorial bronze-copper accent band hugging u=0.25 and u=0.75
    eq_d = np.minimum(
        np.minimum(np.abs(uu - 0.25), 1.0 - np.abs(uu - 0.25)),
        np.minimum(np.abs(uu - 0.75), 1.0 - np.abs(uu - 0.75)),
    )
    eq_band = (1.0 - _smoothstep(0.007, 0.013, eq_d)) * _smoothstep(0.130, 0.142, vv)
    base_r = base_r * (1.0 - eq_band * 0.34) + 0.34 * eq_band * 0.34
    base_g = base_g * (1.0 - eq_band * 0.38) + 0.15 * eq_band * 0.38
    base_b = base_b * (1.0 - eq_band * 0.40) + 0.08 * eq_band * 0.40

    # ---- Organic Bare-Metal / Light-Primer Edge Chipping along Seams & Leading Edges ----
    chip_noise = fbm_fine * 0.52 + fbm_mid * 0.32 + fbm_macro * 0.16
    edge_chips = _smoothstep(0.71, 0.85, seam_edge * 0.50 + chip_noise * 0.66) * (seam_edge > 0.10)
    nose_tip_chips = _smoothstep(0.71, 0.86, (1.0 - _smoothstep(0.0, 0.044, vv)) * 0.48 + chip_noise * 0.62)
    scratch_chips = np.clip(scratches * 0.55 + scratches_fine * 0.28, 0.0, 1.0) * _smoothstep(0.54, 0.80, chip_noise)
    chip_mask = np.clip(edge_chips * 0.72 + nose_tip_chips * 0.36 + scratch_chips * 0.48, 0.0, 0.86)

    # Exposed weathered brushed-aluminum/steel primer flecks
    metal_r = 0.60 + (fbm_fine - 0.5) * 0.08
    metal_g = 0.57 + (fbm_fine - 0.5) * 0.08
    metal_b = 0.54 + (fbm_fine - 0.5) * 0.08
    base_r = base_r * (1.0 - chip_mask) + metal_r * chip_mask
    base_g = base_g * (1.0 - chip_mask) + metal_g * chip_mask
    base_b = base_b * (1.0 - chip_mask) + metal_b * chip_mask

    # ---- Feathered Carbon-Soot Blaster Scorch Plume Trailing Aft of Outboard Laser Bay ----
    u_gun = 0.352
    v_gun = 0.272
    du_g = uu - u_gun
    dv_g = vv - v_gun
    dv_bay = np.where(dv_g >= 0.0, dv_g / 0.060, dv_g / 0.048)
    du_bay_w = 0.023 * (1.0 - 0.22 * np.clip(dv_bay, 0.0, 1.0))
    r_bay_uv = np.sqrt((du_g / np.maximum(1e-4, du_bay_w)) ** 2 + dv_bay ** 2)
    bay_dark_mask = 1.0 - _smoothstep(0.74, 1.02, r_bay_uv)

    dv_scaled = np.where(dv_g >= 0.0, dv_g / 0.140, dv_g / 0.040)
    du_width = 0.023 + np.clip(dv_g, 0.0, 0.16) * 0.15
    du_scaled = (du_g - np.clip(dv_g, 0.0, 0.16) * 0.038) / du_width
    soot_core = np.exp(-(du_scaled ** 2 + dv_scaled ** 2))
    soot_wisps = soot_core * (0.60 + 0.54 * streak_v * (0.55 + 0.45 * fbm_mid))
    soot_mask = np.clip(np.maximum(soot_wisps * 1.08, bay_dark_mask * 0.96), 0.0, 0.96)

    base_r = base_r * (1.0 - soot_mask) + 0.024 * soot_mask
    base_g = base_g * (1.0 - soot_mask) + 0.022 * soot_mask
    base_b = base_b * (1.0 - soot_mask) + 0.022 * soot_mask

    # ---- Dark Oil/Grime inside Recessed Hairline Panel Seams & Micro-Rivets ----
    grime_seam = np.clip(seam_mask * 0.92 + rivet_mask * 0.38, 0.0, 0.94)
    grime_bleed = np.zeros_like(uu, dtype=np.float32)
    for vs in v_seams:
        dv_aft = vv - vs
        bleed = np.where((dv_aft > 0.0) & (dv_aft < 0.042), np.exp(-dv_aft / 0.014), 0.0)
        grime_bleed = np.maximum(grime_bleed, bleed * _smoothstep(0.48, 0.80, streak_fine))
    grime_tot = np.clip(grime_seam + grime_bleed * 0.22, 0.0, 0.94)

    base_r = base_r * (1.0 - grime_tot) + 0.038 * grime_tot
    base_g = base_g * (1.0 - grime_tot) + 0.020 * grime_tot
    base_b = base_b * (1.0 - grime_tot) + 0.014 * grime_tot

    alb = np.clip(np.stack((base_r, base_g, base_b), axis=-1), 0.0, 1.0)

    # ---- Height -> Normal Map (crisp panel grooves, countersunk rivets, fine metallic grain) ----
    height = (
        0.55
        + (fbm_fine - 0.5) * 0.032
        + (streak_fine - 0.5) * 0.020
        + (panel_hash - 0.5) * 0.020
        - seam_mask * 0.38
        - rivet_mask * 0.105
        - chip_mask * 0.048
        - scratches * 0.036
    )
    nrm = _height_to_normal(height, strength=4.35)

    # ---- ORM Map: R=AO, G=Roughness, B=Metallic ----
    ao = np.clip(1.0 - seam_mask * 0.72 - rivet_mask * 0.26 - grime_bleed * 0.15 - soot_mask * 0.30, 0.22, 1.0)
    # Battlefront painted alloy sheen: worn satin lacquer (0.34..0.52) vs dusty/oil patches (0.68) vs bare chips (0.22)
    rough = (
        0.39
        + (panel_hash2 - 0.5) * 0.09
        + (fbm_mid - 0.5) * 0.14
        + chalk * 0.26
        + oil_smudge * 0.16
        + grime_bleed * 0.16
    )
    rough = rough * (1.0 - chip_mask) + 0.22 * chip_mask
    rough = rough * (1.0 - soot_mask) + 0.88 * soot_mask
    rough = rough * (1.0 - seam_mask) + 0.86 * seam_mask
    rough = np.clip(rough, 0.18, 0.94)

    # Painted copper-alloy sheen (~0.24), warm bronze nose (~0.30), bare steel flecks (~0.90)
    metal = np.full_like(uu, 0.24, dtype=np.float32) + nose_mask * 0.06 + eq_band * 0.08
    metal = metal * (1.0 - chip_mask) + 0.90 * chip_mask
    metal = metal * (1.0 - soot_mask * 0.88) * (1.0 - seam_mask * 0.76)
    metal = np.clip(metal, 0.04, 0.94)

    orm = np.stack((ao, rough, metal), axis=-1)

    p_alb = os.path.join(tmp_dir, "cloudcar_hull_albedo.png")
    p_nrm = os.path.join(tmp_dir, "cloudcar_hull_normal.png")
    p_orm = os.path.join(tmp_dir, "cloudcar_hull_orm.png")
    _save_rgb(alb, p_alb)
    _save_rgb(nrm, p_nrm)
    _save_rgb(orm, p_orm)
    return p_alb, p_nrm, p_orm


def gen_cloudcar_gunmetal_maps(tmp_dir, size=2048):
    """
    2048x2048 4-Zone Mechanical Material Atlas for Cloudcar_Gunmetal (Albedo, Normal, ORM):
      - Band 0 (v in [0.00, 0.36]): Weathered warm charcoal-brown turret armor collar (Battlefront patina)
      - Band 1 (v in [0.36, 0.72]): Dark machined brushed gunmetal (cooling fins, gun bays,
                                    laser barrels, conduits, window rubber gaskets, louvers)
      - Band 2a (v in [0.72, 1.00], u in [0.00, 0.50]): Medium dark satin-brushed steel (intake slats)
      - Band 2b (v in [0.72, 1.00], u in [0.50, 1.00]): Heat-scorched dark titanium-gunmetal (ion throat)
    """
    u_lin = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    v_lin = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    vv, uu = np.meshgrid(1.0 - v_lin, u_lin, indexing="ij")

    fbm1 = _fbm_tileable(size, 10, 4, seed=821)
    fbm2 = _fbm_tileable(size, 32, 3, seed=863)
    brush_h = _aniso_noise(size, period_x=18, period_y=128, seed=911)
    scratches = _draw_scratches(size, 260, seed=947, width_range=(1, 2), alpha_val=0.78)

    r = np.zeros_like(uu, dtype=np.float32)
    g = np.zeros_like(uu, dtype=np.float32)
    b = np.zeros_like(uu, dtype=np.float32)
    rough = np.zeros_like(uu, dtype=np.float32)
    metal = np.zeros_like(uu, dtype=np.float32)
    ao = np.ones_like(uu, dtype=np.float32)
    height = np.full_like(uu, 0.5, dtype=np.float32)

    # ---- Band 0: Weathered Warm Charcoal-Brown Turret Armor Collar (v < 0.36) ----
    # Exact Battlefront 2015 taupe-charcoal weathered metallic armor plate!
    m0 = (vv < 0.36).astype(np.float32)
    col_seam = np.clip(1.0 - np.abs(((uu * 4.0) % 1.0) - 0.5) / 0.005, 0.0, 1.0) * 0.42
    col_chip = _smoothstep(0.77, 0.90, fbm2 * 0.58 + scratches * 0.44) * 0.30
    r0 = (0.285 + (fbm1 - 0.5) * 0.052 + (brush_h - 0.5) * 0.022) * (1.0 - col_chip) + 0.52 * col_chip
    g0 = (0.238 + (fbm1 - 0.5) * 0.042 + (brush_h - 0.5) * 0.018) * (1.0 - col_chip) + 0.48 * col_chip
    b0 = (0.212 + (fbm1 - 0.5) * 0.036 + (brush_h - 0.5) * 0.016) * (1.0 - col_chip) + 0.45 * col_chip
    r0 *= (1.0 - col_seam * 0.46)
    g0 *= (1.0 - col_seam * 0.46)
    b0 *= (1.0 - col_seam * 0.46)
    rough0 = np.clip(0.46 + (fbm1 - 0.5) * 0.12 - col_chip * 0.16 + col_seam * 0.22, 0.26, 0.80)
    metal0 = np.clip(0.46 + col_chip * 0.32 - col_seam * 0.22, 0.20, 0.88)
    ao0 = np.clip(1.0 - col_seam * 0.42, 0.48, 1.0)
    h0 = 0.52 + (fbm2 - 0.5) * 0.032 + (brush_h - 0.5) * 0.020 - col_seam * 0.16 - scratches * 0.032

    # ---- Band 1: Dark Machined Brushed Gunmetal (0.36 <= v < 0.72) ----
    m1 = ((vv >= 0.36) & (vv < 0.72)).astype(np.float32)
    gm_ribs = np.sin(vv * math.tau * 38.0) * 0.5 + 0.5
    gm_wear = _smoothstep(0.72, 0.88, fbm2 * 0.54 + scratches * 0.48) * 0.38
    r1 = (0.145 + (brush_h - 0.5) * 0.040 + (fbm1 - 0.5) * 0.030) * (1.0 - gm_wear) + 0.44 * gm_wear
    g1 = (0.150 + (brush_h - 0.5) * 0.040 + (fbm1 - 0.5) * 0.030) * (1.0 - gm_wear) + 0.45 * gm_wear
    b1 = (0.162 + (brush_h - 0.5) * 0.040 + (fbm1 - 0.5) * 0.030) * (1.0 - gm_wear) + 0.47 * gm_wear
    rough1 = np.clip(0.32 + (fbm1 - 0.5) * 0.11 + (1.0 - brush_h) * 0.06 - gm_wear * 0.10, 0.20, 0.58)
    metal1 = np.clip(0.84 + gm_wear * 0.08 - (1.0 - fbm1) * 0.08, 0.68, 0.94)
    ao1 = np.clip(0.88 + 0.12 * gm_ribs, 0.66, 1.0)
    h1 = 0.50 + (brush_h - 0.5) * 0.052 + (fbm2 - 0.5) * 0.032 + gm_ribs * 0.024 - scratches * 0.038

    # ---- Band 2a: Brushed Satin Gunmetal-Steel for Curved Intake Louvers (v >= 0.72, u < 0.5) ----
    # Crisp satin steel sheen so the twin recessed louver grilles read sharply against dark throat!
    m2a = ((vv >= 0.72) & (uu < 0.50)).astype(np.float32)
    r2a = 0.45 + (brush_h - 0.5) * 0.11 + (fbm2 - 0.5) * 0.045
    g2a = 0.47 + (brush_h - 0.5) * 0.11 + (fbm2 - 0.5) * 0.045
    b2a = 0.50 + (brush_h - 0.5) * 0.11 + (fbm2 - 0.5) * 0.045
    rough2a = np.clip(0.24 + (fbm1 - 0.5) * 0.08 + (1.0 - brush_h) * 0.05, 0.15, 0.40)
    metal2a = np.full_like(uu, 0.92, dtype=np.float32)
    ao2a = np.full_like(uu, 0.96, dtype=np.float32)
    h2a = 0.52 + (brush_h - 0.5) * 0.060

    # ---- Band 2b: Heat-Scorched Dark Titanium-Gunmetal (Thruster Throat & Baffles, v >= 0.72, u >= 0.5) ----
    m2b = ((vv >= 0.72) & (uu >= 0.50)).astype(np.float32)
    heat_band = _smoothstep(0.75, 0.96, vv)
    r2b = 0.085 + (fbm2 - 0.5) * 0.025 + heat_band * 0.035
    g2b = 0.088 + (fbm2 - 0.5) * 0.025 + heat_band * 0.028
    b2b = 0.105 + (fbm2 - 0.5) * 0.028 + heat_band * 0.055
    rough2b = np.clip(0.48 + (fbm1 - 0.5) * 0.14 + (1.0 - heat_band) * 0.16, 0.28, 0.82)
    metal2b = np.clip(0.72 + heat_band * 0.16, 0.55, 0.92)
    ao2b = np.clip(0.76 + 0.18 * fbm2, 0.52, 1.0)
    h2b = 0.48 + (brush_h - 0.5) * 0.045 + (fbm2 - 0.5) * 0.035

    r = r0 * m0 + r1 * m1 + r2a * m2a + r2b * m2b
    g = g0 * m0 + g1 * m1 + g2a * m2a + g2b * m2b
    b = b0 * m0 + b1 * m1 + b2a * m2a + b2b * m2b
    rough = rough0 * m0 + rough1 * m1 + rough2a * m2a + rough2b * m2b
    metal = metal0 * m0 + metal1 * m1 + metal2a * m2a + metal2b * m2b
    ao = ao0 * m0 + ao1 * m1 + ao2a * m2a + ao2b * m2b
    height = h0 * m0 + h1 * m1 + h2a * m2a + h2b * m2b

    alb = np.clip(np.stack((r, g, b), axis=-1), 0.0, 1.0)
    nrm = _height_to_normal(height, strength=3.6)
    orm = np.clip(np.stack((ao, rough, metal), axis=-1), 0.0, 1.0)

    p_alb = os.path.join(tmp_dir, "cloudcar_gunmetal_albedo.png")
    p_nrm = os.path.join(tmp_dir, "cloudcar_gunmetal_normal.png")
    p_orm = os.path.join(tmp_dir, "cloudcar_gunmetal_orm.png")
    _save_rgb(alb, p_alb)
    _save_rgb(nrm, p_nrm)
    _save_rgb(orm, p_orm)
    return p_alb, p_nrm, p_orm


def gen_cloudcar_obsidian_glass_maps(tmp_dir, size=512):
    """
    512x512 Jet-Black Obsidian Tinted Armored Canopy Glass PBR Maps (Albedo, Normal, ORM):
      - OPAQUE deep jet-black Lexan armored glass (ZERO transparency, ZERO orange cloud bleed!).
      - Subtle dark ceramic frit perimeter frame around [0..1] UV border of each window pane
        where the glass bonds into the rubber gasket.
      - Ultra-glossy glass center (roughness 0.055, metallic 0.18) with slightly matte ceramic
        frit border (roughness 0.22, metallic 0.06) and microscopic edge polish bevel normal.
    """
    u_lin = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    v_lin = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    vv, uu = np.meshgrid(1.0 - v_lin, u_lin, indexing="ij")

    fbm_dust = _fbm_tileable(size, 10, 4, seed=977)
    edge_dist = np.minimum(np.minimum(uu, 1.0 - uu), np.minimum(vv, 1.0 - vv))

    # Dark ceramic frit band hugging perimeter (edge_dist < 0.055) + subtle stipple fade
    frit_mask = 1.0 - _smoothstep(0.032, 0.072, edge_dist)
    # Microscopic dust haze right next to the window seal
    seal_dust = (1.0 - _smoothstep(0.020, 0.135, edge_dist)) * _smoothstep(0.45, 0.85, fbm_dust) * 0.22

    # Deep jet-black obsidian glass core (~0.008, 0.011, 0.016), even deeper black frit perimeter
    r = 0.008 * (1.0 - frit_mask) + 0.003 * frit_mask + seal_dust * 0.012
    g = 0.011 * (1.0 - frit_mask) + 0.004 * frit_mask + seal_dust * 0.013
    b = 0.016 * (1.0 - frit_mask) + 0.006 * frit_mask + seal_dust * 0.016

    # Subtle dome height bevel near perimeter for crisp grazing specular glint along pane edges
    bevel_h = 0.50 + 0.018 * _smoothstep(0.0, 0.075, edge_dist) - 0.004 * frit_mask
    nrm = _height_to_normal(bevel_h, strength=1.4)

    ao = np.clip(1.0 - frit_mask * 0.28 - seal_dust * 0.10, 0.65, 1.0)
    rough = np.clip(
        0.046 + frit_mask * 0.170 + seal_dust * 0.11 + (fbm_dust - 0.5) * 0.010,
        0.036,
        0.30,
    )
    metal = np.clip(0.18 * (1.0 - frit_mask * 0.70) - seal_dust * 0.05, 0.04, 0.20)

    alb = np.clip(np.stack((r, g, b), axis=-1), 0.0, 1.0)
    orm = np.clip(np.stack((ao, rough, metal), axis=-1), 0.0, 1.0)

    p_alb = os.path.join(tmp_dir, "cloudcar_glass_albedo.png")
    p_nrm = os.path.join(tmp_dir, "cloudcar_glass_normal.png")
    p_orm = os.path.join(tmp_dir, "cloudcar_glass_orm.png")
    _save_rgb(alb, p_alb)
    _save_rgb(nrm, p_nrm)
    _save_rgb(orm, p_orm)
    return p_alb, p_nrm, p_orm


def gen_cloudcar_emissive_maps(tmp_dir, size=512):
    """
    512x512 Precision Twin Ion Thruster Core Bar Emissive Texture:
      - Controlled deep Bespin ion-blue outer plasma halo transitioning smoothly into a
        crisp electric cyan-white core ribbon with fine vertical ion stator ribbing.
      - Designed to read as a precision metallic-framed ion chamber, NOT a blown-out white box!
    """
    u_lin = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    v_lin = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    vv, uu = np.meshgrid(1.0 - v_lin, u_lin, indexing="ij")

    vy = np.abs(vv - 0.5) * 2.0
    vx = np.abs(uu - 0.5) * 2.0

    # Recessed edge falloff so ion core hugs the dark metallic nozzle perimeter cleanly
    core_y = np.exp(-(vy / 0.58) ** 2)
    hot_y = np.exp(-(vy / 0.26) ** 2)
    edge_x = 1.0 - 0.45 * (vx ** 4)
    # Fine recessed plasma stator grid ribbing
    ribs = 0.84 + 0.16 * np.sin(uu * math.tau * 22.0)

    thr_r = np.clip((0.06 * core_y + 0.72 * hot_y) * edge_x * ribs, 0.0, 1.0)
    thr_g = np.clip((0.76 * core_y + 0.28 * hot_y) * edge_x * ribs, 0.0, 1.0)
    thr_b = np.clip((0.98 * (0.34 + 0.66 * core_y)) * edge_x * ribs, 0.0, 1.0)

    emi = np.stack((thr_r, thr_g, thr_b), axis=-1)
    alb = np.clip(np.stack((0.18 + 0.65 * thr_r, 0.48 + 0.45 * thr_g, 0.68 + 0.30 * thr_b), axis=-1), 0.0, 1.0)

    p_alb = os.path.join(tmp_dir, "cloudcar_emissive_albedo.png")
    p_emi = os.path.join(tmp_dir, "cloudcar_emissive_emi.png")
    _save_rgb(alb, p_alb)
    _save_rgb(emi, p_emi)
    return p_alb, p_emi


# ===========================================================================
# 2. Blender 5.3 PBR Material Factory (glTF-compliant ORM + OPAQUE Obsidian Glass)
# ===========================================================================

def _get_gltf_occlusion_group():
    name = "glTF Material Output"
    ng = bpy.data.node_groups.get(name)
    if ng is not None:
        return ng
    ng = bpy.data.node_groups.new(name, "ShaderNodeTree")
    ng.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    return ng


def make_pbr_material(
    name,
    alb_path=None,
    nrm_path=None,
    orm_path=None,
    emi_path=None,
    base_color=(0.5, 0.5, 0.5, 1.0),
    metallic=0.5,
    roughness=0.4,
    nrm_strength=1.0,
    emi_str=0.0,
    coat_weight=0.0,
    coat_roughness=0.1,
    specular_ior=0.5,
):
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")

    if alb_path:
        tex_alb = nt.nodes.new("ShaderNodeTexImage")
        img_alb = bpy.data.images.load(alb_path, check_existing=False)
        img_alb.pack()
        tex_alb.image = img_alb
        nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = base_color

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

    if coat_weight > 0.0 and "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat_weight
        bsdf.inputs["Coat Roughness"].default_value = coat_roughness

    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = specular_ior

    # Strictly OPAQUE across all exterior materials (including jet-black tinted canopy glass!)
    bsdf.inputs["Alpha"].default_value = 1.0
    if hasattr(mat, "blend_method"):
        mat.blend_method = "OPAQUE"

    return mat


# ===========================================================================
# 3. High-Detail Hard-Surface BMesh Geometry Helpers
# ===========================================================================

def _apply_zone_box_uv(faces, uv_layer, inv_xform, uv_scale=0.35, uv_rect=(0.515, 0.615, 0.60, 0.72)):
    u0, u1, v0, v1 = uv_rect
    du = max(1e-4, u1 - u0)
    dv = max(1e-4, v1 - v0)
    for f in faces:
        if not f.is_valid:
            continue
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            p = inv_xform @ lp.vert.co
            if az >= ax and az >= ay:
                ru, rv = p.x * uv_scale, p.y * uv_scale
            elif ax >= ay:
                ru, rv = p.y * uv_scale, p.z * uv_scale
            else:
                ru, rv = p.x * uv_scale, p.z * uv_scale
            tu = 0.04 + 0.92 * abs(((ru * 0.5 + 0.5) % 2.0) - 1.0)
            tv = 0.04 + 0.92 * abs(((rv * 0.5 + 0.5) % 2.0) - 1.0)
            lp[uv_layer].uv = (u0 + tu * du, v0 + tv * dv)


def add_beveled_box(
    bm, uv_layer, size_xyz, xform, mat_idx=0, bevel_w=0.012, segs=2,
    uv_scale=0.45, uv_rect=(0.515, 0.615, 0.60, 0.72),
):
    sx, sy, sz = size_xyz
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    local_pts = [
        (-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
        (-hx, -hy,  hz), (hx, -hy,  hz), (hx, hy,  hz), (-hx, hy,  hz),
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
    _apply_zone_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale=uv_scale, uv_rect=uv_rect)
    return faces


def add_tapered_prism(
    bm, uv_layer, poly_bot, poly_top, z0, z1, xform, mat_idx=0,
    side_mat_idx=None, bevel_w=0.012, segs=1, uv_scale=0.45,
    uv_rect=(0.515, 0.615, 0.60, 0.72),
):
    n = len(poly_bot)
    assert len(poly_top) == n and n >= 3
    if side_mat_idx is None:
        side_mat_idx = mat_idx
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
    for i in range(n):
        j = (i + 1) % n
        f = bm.faces.new((bot_v[i], bot_v[j], top_v[j], top_v[i]))
        f.material_index = side_mat_idx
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

    _apply_zone_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale=uv_scale, uv_rect=uv_rect)
    return faces


def add_lathe(
    bm, uv_layer, profile_rz, segs=32, mat_idx=0, xform=None,
    cap_bot=True, cap_top=True, uv_rect=(0.05, 0.95, 0.40, 0.68),
):
    if xform is None:
        xform = Matrix.Identity(4)
    u0, u1, v0, v1 = uv_rect
    du = u1 - u0
    dv = v1 - v0

    rings = []
    v_acc = [0.0]
    for idx, (r, z) in enumerate(profile_rz):
        if idx > 0:
            pr, pz = profile_rz[idx - 1]
            v_acc.append(v_acc[-1] + math.hypot(r - pr, z - pz))
        ring = []
        for s in range(segs):
            a = math.tau * s / segs
            p = xform @ Vector((r * math.cos(a), r * math.sin(a), z))
            ring.append(bm.verts.new(p))
        rings.append(ring)

    v_tot = max(1e-5, v_acc[-1])
    v_vals = [v0 + (va / v_tot) * dv for va in v_acc]

    faces = []
    for ri in range(len(rings) - 1):
        r0, r1 = rings[ri], rings[ri + 1]
        va, vb = v_vals[ri], v_vals[ri + 1]
        for s in range(segs):
            s1 = (s + 1) % segs
            try:
                f = bm.faces.new((r0[s], r0[s1], r1[s1], r1[s]))
            except ValueError:
                continue
            f.material_index = mat_idx
            f.smooth = True
            ua = u0 + (s / segs) * du
            ub = u0 + ((s + 1) / segs) * du
            for lp, uv_val in zip(f.loops, ((ua, va), (ub, va), (ub, vb), (ua, vb))):
                lp[uv_layer].uv = uv_val
            faces.append(f)

    if cap_bot and profile_rz[0][0] > 1e-5:
        c_v = bm.verts.new(xform @ Vector((0.0, 0.0, profile_rz[0][1])))
        r0 = rings[0]
        for s in range(segs):
            s1 = (s + 1) % segs
            try:
                f = bm.faces.new((c_v, r0[s1], r0[s]))
            except ValueError:
                continue
            f.material_index = mat_idx
            f.smooth = True
            for lp in f.loops:
                lp[uv_layer].uv = ((u0 + u1) * 0.5, v0 + 0.05 * dv)
            faces.append(f)

    if cap_top and profile_rz[-1][0] > 1e-5:
        c_v = bm.verts.new(xform @ Vector((0.0, 0.0, profile_rz[-1][1])))
        rt = rings[-1]
        for s in range(segs):
            s1 = (s + 1) % segs
            try:
                f = bm.faces.new((c_v, rt[s], rt[s1]))
            except ValueError:
                continue
            f.material_index = mat_idx
            f.smooth = True
            for lp in f.loops:
                lp[uv_layer].uv = ((u0 + u1) * 0.5, v1 - 0.05 * dv)
            faces.append(f)

    return faces


def _align_z_matrix(p0, p1):
    v0 = Vector(p0)
    v1 = Vector(p1)
    d = v1 - v0
    length = d.length
    if length < 1e-6:
        return Matrix.Translation(v0), 0.0
    z_ax = d / length
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_ax.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    x_ax = ref.cross(z_ax).normalized()
    y_ax = z_ax.cross(x_ax).normalized()
    m = Matrix((
        (x_ax.x, y_ax.x, z_ax.x, v0.x),
        (x_ax.y, y_ax.y, z_ax.y, v0.y),
        (x_ax.z, y_ax.z, z_ax.z, v0.z),
        (0.0,    0.0,    0.0,    1.0),
    ))
    return m, length


def add_strut_bar(
    bm, uv, p0, p1, wx, wy, mat_idx=0, bevel_w=0.008, segs=2,
    uv_scale=0.65, uv_rect=(0.515, 0.615, 0.60, 0.72),
):
    xf, length = _align_z_matrix(p0, p1)
    if length < 1e-5:
        return []
    return add_beveled_box(
        bm, uv, (wx, wy, length),
        xf @ Matrix.Translation((0.0, 0.0, length * 0.5)),
        mat_idx=mat_idx, bevel_w=bevel_w, segs=segs,
        uv_scale=uv_scale, uv_rect=uv_rect,
    )


def add_rect_quad(bm, uv, p0, p1, p2, p3, mat_idx, uv_rect=(0.0, 1.0, 0.0, 1.0), smooth=False):
    u0, u1, v0, v1 = uv_rect
    vs = [bm.verts.new(Vector(p)) for p in (p0, p1, p2, p3)]
    f = bm.faces.new(vs)
    f.material_index = mat_idx
    f.smooth = smooth
    for lp, uvv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
        lp[uv].uv = uvv
    return f


def add_curved_glass_pane(bm, uv, p0, p1, p2, p3, center_ref, mat_idx, bulge=0.009, grid_n=4):
    """
    Build a glossy, subtly convex-domed armored glass pane (grid_n x grid_n quads) with
    guaranteed outward-facing normals and exact [0..1] UVs so the dark ceramic frit border
    frames all 4 edges of every window cleanly and specular sky highlights sweep gracefully!
    """
    p0, p1, p2, p3 = Vector(p0), Vector(p1), Vector(p2), Vector(p3)
    qc = (p0 + p1 + p2 + p3) * 0.25
    n_test = (p1 - p0).cross(p3 - p0)
    if n_test.length < 1e-8:
        return []
    n_out = n_test.normalized()
    if n_out.dot(qc - center_ref) < 0.0:
        # Reverse winding so normal points strictly outward!
        p1, p3 = p3, p1
        n_out = -n_out

    verts_grid = []
    for iv in range(grid_n + 1):
        fv = iv / float(grid_n)
        row = []
        for iu in range(grid_n + 1):
            fu = iu / float(grid_n)
            # Bilinear interpolation across quad
            pb = p0.lerp(p1, fu)
            pt = p3.lerp(p2, fu)
            pt_loc = pb.lerp(pt, fv)
            # Subtle raised-cosine armored glass convexity (0 at border, bulge at center)
            dome = math.sin(fu * math.pi) * math.sin(fv * math.pi)
            pt_loc = pt_loc + n_out * (bulge * dome)
            row.append(bm.verts.new(pt_loc))
        verts_grid.append(row)

    faces = []
    for iv in range(grid_n):
        va = iv / float(grid_n)
        vb = (iv + 1) / float(grid_n)
        for iu in range(grid_n):
            ua = iu / float(grid_n)
            ub = (iu + 1) / float(grid_n)
            try:
                f = bm.faces.new((
                    verts_grid[iv][iu],
                    verts_grid[iv][iu + 1],
                    verts_grid[iv + 1][iu + 1],
                    verts_grid[iv + 1][iu],
                ))
            except ValueError:
                continue
            f.material_index = mat_idx
            f.smooth = True
            for lp, uvv in zip(f.loops, ((ua, va), (ub, va), (ub, vb), (ua, vb))):
                lp[uv].uv = uvv
            faces.append(f)
    return faces


def add_rounded_rect_ring_pts(hx, hz, r, segs_corner=5):
    """Return 2D CCW points around a rounded rectangle centered at (0,0)."""
    r = min(r, hx * 0.92, hz * 0.92)
    pts = []
    corners = [
        (hx - r, hz - r, 0.0, math.pi * 0.5),
        (-hx + r, hz - r, math.pi * 0.5, math.pi),
        (-hx + r, -hz + r, math.pi, math.pi * 1.5),
        (hx - r, -hz + r, math.pi * 1.5, math.tau),
    ]
    for cx, cz, a0, a1 in corners:
        for k in range(segs_corner + 1):
            a = a0 + (a1 - a0) * (k / segs_corner)
            pts.append((cx + r * math.cos(a), cz + r * math.sin(a)))
    return pts


def add_loft_sections(
    bm, uv, sections, mat_idx=0, cap_start=True, cap_end=True,
    uv_rect=(0.515, 0.615, 0.60, 0.72), smooth=True,
):
    u0, u1, v0, v1 = uv_rect
    du, dv = u1 - u0, v1 - v0
    n_sec = len(sections)
    n_pts = len(sections[0])
    rings = [[bm.verts.new(Vector(p)) for p in sec] for sec in sections]
    faces = []
    for si in range(n_sec - 1):
        r0, r1 = rings[si], rings[si + 1]
        va = v0 + (si / max(1, n_sec - 1)) * dv
        vb = v0 + ((si + 1) / max(1, n_sec - 1)) * dv
        for i in range(n_pts):
            j = (i + 1) % n_pts
            try:
                f = bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
            except ValueError:
                continue
            f.material_index = mat_idx
            f.smooth = smooth
            ua = u0 + (i / n_pts) * du
            ub = u0 + ((i + 1) / n_pts) * du
            for lp, uvv in zip(f.loops, ((ua, va), (ub, va), (ub, vb), (ua, vb))):
                lp[uv].uv = uvv
            faces.append(f)
    if cap_start:
        try:
            f0 = bm.faces.new(list(reversed(rings[0])))
            f0.material_index = mat_idx
            f0.smooth = False
            for lp in f0.loops:
                lp[uv].uv = ((u0 + u1) * 0.5, v0 + 0.05 * dv)
            faces.append(f0)
        except ValueError:
            pass
    if cap_end:
        try:
            f1 = bm.faces.new(rings[-1])
            f1.material_index = mat_idx
            f1.smooth = False
            for lp in f1.loops:
                lp[uv].uv = ((u0 + u1) * 0.5, v1 - 0.05 * dv)
            faces.append(f1)
        except ValueError:
            pass
    return faces


# ===========================================================================
# 4. Storm IV Twin-Pod Cloud Car Parametric Hull & Sub-Assemblies (XHigh v0.24.9)
# ===========================================================================

# Material indices
MAT_HULL = 0
MAT_GUNMETAL = 1
MAT_EMISSIVE = 2
MAT_GLASS = 3

# Clean UV sub-rectangles for material atlases
# UV_HULL_CLEAN sits strictly inside a generous weathered copper-terracotta panel cell
# (between u_seams 0.50..0.635 and v_seams 0.395..0.565) so turret, spar, canopy struts &
# engine shroud inherit rich Battlefront mottling & scratches with ZERO stray seam stripes!
UV_HULL_CLEAN = (0.508, 0.628, 0.405, 0.555)
UV_HULL_BRONZE = (0.10, 0.90, 0.02, 0.115)     # Warm weathered bronze-copper nose/trim
UV_GM_COLLAR = (0.04, 0.96, 0.03, 0.33)        # Weathered warm charcoal-brown turret armor collar
UV_GM_DARK = (0.04, 0.96, 0.39, 0.69)          # Dark machined brushed gunmetal
UV_GM_STEEL = (0.04, 0.46, 0.75, 0.97)         # Satin brushed steel (intake slats)
UV_GM_SCORCH = (0.54, 0.96, 0.75, 0.97)        # Heat-scorched dark titanium (ion thruster throat)
UV_EMI_THRUSTER = (0.02, 0.98, 0.04, 0.96)     # Precision cyan-white ion thruster bar

# Master ship dimensions (meters, Blender Z-up, Nose=-Y, Stern=+Y, Port=+X, Stbd=-X)
# Calibrated strictly to Matt Donie CAD Front Ortho + Battlefront 2015 Hero Render!
X_POD = 2.61
RX_POD_MAX = 1.38        # Total span = 2 * (2.61 + 1.38) = 7.98 m!
RZ_POD_TOP = 0.84        # Sleek oblate pod hull (height 1.70 m vs width 2.76 m -> 1.62:1!)
RZ_POD_BOT = 0.86
Y_POD_NOSE = -5.08
Y_POD_STERN = 2.24
L_POD = Y_POD_STERN - Y_POD_NOSE  # 7.32 m pod hull (~7.45 m with cantilevered cowl lip)
T_PEAK = 0.752                    # Peak beam at Y = +0.42 m for fuller rounded elliptical stern!


def pod_envelope(t):
    """
    Return (y, rx, rz_top, rz_bot, z_mid) at normalized station t in [0, 1].
    Sculpts the authentic full, sweeping, flatter-bellied Battlefront/CAD teardrop pod:
      - Fuller rounded ogive nose (NEVER pinched/spindly!)
      - Sleek oblate width-to-height ratio (~1.62:1)
      - Smooth rounded semi-ellipsoid stern dome (ZERO pointy aft pinch, ZERO speaker cone!)
    """
    t = max(0.0, min(1.0, t))
    y = Y_POD_NOSE + t * L_POD

    if t <= T_PEAK:
        u = t / T_PEAK
        # Fuller, sculpted aerodynamic ogive nose broadening cleanly to max beam
        w_f = (1.0 - (1.0 - u) ** 2.15) ** 0.54
        ht_f = (1.0 - (1.0 - u) ** 1.92) ** 0.56
        hb_f = (1.0 - (1.0 - u) ** 2.08) ** 0.54
    else:
        u = (t - T_PEAK) / (1.0 - T_PEAK)
        # Smooth, full rounded elliptical stern dome (matches Battlefront & Rear Ortho!)
        w_f = math.sqrt(max(0.0, 1.0 - (u ** 2.18)))
        ht_f = math.sqrt(max(0.0, 1.0 - (u ** 2.12)))
        hb_f = math.sqrt(max(0.0, 1.0 - (u ** 2.18)))

    rx = RX_POD_MAX * w_f
    rz_top = RZ_POD_TOP * ht_f
    rz_bot = RZ_POD_BOT * hb_f
    # Gentle aerodynamic nose droop along centerline, level aft equator
    z_mid = -0.15 * ((1.0 - min(1.0, t / 0.62)) ** 1.75) + 0.015 * max(0.0, (t - 0.72) / 0.28)
    return y, rx, rz_top, rz_bot, z_mid


def pod_surface_point(side, t, u_param):
    """
    Compute exact 3D point on the teardrop pod skin for `side` (+1=Port, -1=Starboard),
    longitudinal `t` in [0, 1], and mirrored circumferential `u_param` in [0, 1]:
      - u_param = 0.00 / 1.00 -> Ventral bottom (-Z)
      - u_param = 0.25        -> Outboard flank equator (side * +X)
      - u_param = 0.352       -> Outboard dorsal shoulder (~37 deg above equator = laser bay!)
      - u_param = 0.50        -> Dorsal crown (+Z)
      - u_param = 0.75        -> Inboard flank equator (-side * X)
    """
    y, rx, rz_top, rz_bot, z_mid = pod_envelope(t)
    ang = u_param * math.tau
    s_lat = math.sin(ang)       # +1 = outboard, -1 = inboard
    c_vert = -math.cos(ang)     # -1 = bottom, +1 = top

    if c_vert >= 0.0:
        rz = rz_top
        dz = rz * (c_vert ** 0.93)
    else:
        rz = rz_bot
        av = abs(c_vert)
        # Flatter ventral repulsorlift keel pad along bottom arc
        keel_flat = 1.0 - 0.085 * (av ** 4.5) * (0.18 + 0.82 * math.sin(t * math.pi))
        dz = -rz * (av ** 0.92) * keel_flat

    dx_local = side * rx * math.copysign(abs(s_lat) ** 0.94, s_lat)
    x = side * X_POD + dx_local
    z = z_mid + dz
    return Vector((x, y, z)), Vector((side * s_lat, 0.0, c_vert)).normalized()


def pod_dorsal_z_at(lx, y):
    """Exact pod dorsal hull Z at pod-local X (`lx`) and world `y` for flush turret seating."""
    t = max(0.01, min(0.99, (y - Y_POD_NOSE) / L_POD))
    _, rx, rz_top, _, z_mid = pod_envelope(t)
    if rx < 1e-4:
        return z_mid
    xr = min(0.985, abs(lx) / rx)
    s_lat = xr ** (1.0 / 0.94)
    c_vert = math.sqrt(max(0.0, 1.0 - s_lat * s_lat))
    return z_mid + rz_top * (c_vert ** 0.93)


def build_single_pod(bm, uv, side):
    """
    Build one complete XHigh AAA Storm IV Pod (side = +1 Port/Pilot, -1 Starboard/Gunner):
      1. High-res sculpted oblate teardrop hull loft (112 radial x 72 longitudinal rings) with:
         - Recessed bronze-copper nosecone cap seam groove (t = 0.135)
         - Crisp continuous equatorial hull crease + double-beveled bumper molding rail
         - Smooth sculpted 3D recessed outboard-forward laser cannon teardrop pocket
      2. Clean unbroken oblate stern dome crowned by the iconic wide swept curved dorsal
         spoiler/cowl visor sheltering 6 finely-slatted recessed aft cooling louvers
         (ZERO cartoon black speaker cones or giant exhaust holes!)
      3. Wide, low-slung muscular cockpit turret fairing conforming seamlessly to the
         sloping dorsal pod curve + iconic stepped charcoal-brown wrap-around armor collar
         + machined mounting ring + dorsal aft spine rib
      4. Authentic lower, wider, properly raked 8-pane trapezoidal greenhouse canopy with
         solid beveled copper mullions, recessed dark rubber gasket frames, flush OPAQUE
         jet-black obsidian armored glass panes, and signature 4-slot arched roof brow scoop
      5. Precision multi-step outboard forward light laser cannon inside flush teardrop bay
      6. Recessed ventral repulsorlift emitter grille wells & flush landing-skid bay doors
    Returns exact laser cannon muzzle world coordinate Vector.
    """
    xc = side * X_POD

    # ------------------------------------------------------------------
    # 1. High-Resolution Sculpted Teardrop Hull Loft (112 radial x 72 long.)
    # ------------------------------------------------------------------
    t_vals = [0.000, 0.005, 0.014, 0.028, 0.048, 0.072, 0.098, 0.124]
    # Crisp recessed nosecone cap seam groove at t = 0.135
    t_vals.extend([0.1325, 0.1350, 0.1375, 0.146, 0.165, 0.185])
    # Extra-dense smooth stations across the sculpted teardrop laser gun bay (t = 0.20 .. 0.35)
    for k in range(26):
        t_vals.append(0.198 + 0.155 * (k / 25.0))
    # Mid & aft pod stations (t = 0.37 .. 0.96)
    for k in range(28):
        t_vals.append(0.372 + 0.585 * (k / 27.0))
    t_vals.extend([0.968, 0.980, 0.990, 0.996, 1.000])

    u_segs = 104
    u_vals = [i / float(u_segs) for i in range(u_segs)]

    # Laser gun bay parameters (outboard forward-dorsal shoulder, matching hull UV!)
    u_gun = 0.352
    t_gun = 0.272
    du_gun = 0.023
    dt_gun_fwd = 0.048
    dt_gun_aft = 0.060

    rings = []
    for t in t_vals:
        nose_groove = 0.018 if abs(t - 0.135) < 0.001 else (0.005 if abs(t - 0.135) < 0.003 else 0.0)
        ring = []
        for u in u_vals:
            p, n_rad = pod_surface_point(side, t, u)
            # Subtle equatorial crease along u=0.25 and u=0.75 behind nose seam
            eq_d = min(abs(u - 0.25), abs(u - 0.75))
            eq_inset = 0.011 * max(0.0, 1.0 - eq_d / 0.012) if t > 0.135 else 0.0

            # Smooth analytical 3D recessed elongated teardrop gun bay pocket
            du = u - u_gun
            dt = t - t_gun
            dt_s = dt / (dt_gun_aft if dt >= 0.0 else dt_gun_fwd)
            u_scale_bay = du_gun * (1.0 - 0.22 * max(0.0, dt_s))
            du_s = du / max(1e-4, u_scale_bay)
            r_bay = math.hypot(du_s, dt_s)
            bay_dep = 0.0
            if r_bay < 1.08 and 0.18 < t < 0.36:
                s = max(0.0, min(1.0, (1.08 - r_bay) / 0.30))
                bay_dep = 0.098 * (s * s * (3.0 - 2.0 * s))

            total_in = nose_groove + eq_inset + bay_dep
            if 0.001 < t < 0.999 and abs(total_in) > 1e-5:
                p = p - n_rad * total_in
            ring.append(bm.verts.new(p))
        rings.append(ring)

    # Create pod hull quad faces (respecting handedness for side=+1 vs side=-1)
    for ti in range(len(t_vals) - 1):
        r0, r1 = rings[ti], rings[ti + 1]
        t0, t1 = t_vals[ti], t_vals[ti + 1]
        if ti == 0:
            c_nose = bm.verts.new(pod_surface_point(side, 0.0, 0.0)[0])
            for ui in range(u_segs):
                u1i = (ui + 1) % u_segs
                tri = (c_nose, r1[u1i], r1[ui]) if side > 0 else (c_nose, r1[ui], r1[u1i])
                try:
                    f = bm.faces.new(tri)
                except ValueError:
                    continue
                f.material_index = MAT_HULL
                f.smooth = True
                ua = ui / float(u_segs)
                ub = (ui + 1) / float(u_segs)
                uvs = [(0.5 * (ua + ub), 0.0), (ub, t1), (ua, t1)] if side > 0 else [(0.5 * (ua + ub), 0.0), (ua, t1), (ub, t1)]
                for lp, uvv in zip(f.loops, uvs):
                    lp[uv].uv = uvv
            continue
        if ti == len(t_vals) - 2:
            c_stern = bm.verts.new(pod_surface_point(side, 1.0, 0.0)[0])
            for ui in range(u_segs):
                u1i = (ui + 1) % u_segs
                tri = (c_stern, r0[ui], r0[u1i]) if side > 0 else (c_stern, r0[u1i], r0[ui])
                try:
                    f = bm.faces.new(tri)
                except ValueError:
                    continue
                f.material_index = MAT_HULL
                f.smooth = True
                ua = ui / float(u_segs)
                ub = (ui + 1) / float(u_segs)
                uvs = [(0.5 * (ua + ub), 1.0), (ua, t0), (ub, t0)] if side > 0 else [(0.5 * (ua + ub), 1.0), (ub, t0), (ua, t0)]
                for lp, uvv in zip(f.loops, uvs):
                    lp[uv].uv = uvv
            continue

        for ui in range(u_segs):
            u1i = (ui + 1) % u_segs
            quad = (r0[ui], r0[u1i], r1[u1i], r1[ui]) if side > 0 else (r0[u1i], r0[ui], r1[ui], r1[u1i])
            try:
                f = bm.faces.new(quad)
            except ValueError:
                continue
            f.material_index = MAT_HULL
            f.smooth = True
            ua = ui / float(u_segs)
            ub = (ui + 1) / float(u_segs)
            uvs = [(ua, t0), (ub, t0), (ub, t1), (ua, t1)] if side > 0 else [(ub, t0), (ua, t0), (ua, t1), (ub, t1)]
            for lp, uvv in zip(f.loops, uvs):
                lp[uv].uv = uvv

    # ------------------------------------------------------------------
    # 2. Continuous Sleek Equatorial Bumper / Trim Rail Molding
    #    Wraps smoothly from nosecone seam along outboard -> stern -> inboard
    # ------------------------------------------------------------------
    eq_path = []
    # Smooth outboard flank from nose seam (t=0.136) to stern shoulder (t=0.985)
    for k in range(42):
        tk = 0.136 + (0.985 - 0.136) * (k / 41.0)
        p, _ = pod_surface_point(side, tk, 0.25)
        p_prev, _ = pod_surface_point(side, max(0.0, tk - 0.004), 0.25)
        p_next, _ = pod_surface_point(side, min(1.0, tk + 0.004), 0.25)
        tang = Vector((p_next.x - p_prev.x, p_next.y - p_prev.y, 0.0))
        if tang.length > 1e-5:
            tang.normalize()
            nh = Vector((tang.y, -tang.x, 0.0)) * side
        else:
            nh = Vector((side, 0.0, 0.0))
        eq_path.append((p, nh))

    # Smooth 9-point elliptical wrap around the rounded stern curve (ZERO rear notch!)
    p_s0, _ = pod_surface_point(side, 0.985, 0.25)
    p_st_tip, _ = pod_surface_point(side, 1.000, 0.25)
    rx_cap = abs(p_s0.x - xc)
    ry_cap = max(0.01, p_st_tip.y - p_s0.y)
    zc_cap = p_st_tip.z
    for k in range(1, 9):
        ang_c = math.pi * (k / 9.0)  # 0 (outboard) -> pi/2 (aft tip) -> pi (inboard)
        px = xc + side * rx_cap * math.cos(ang_c)
        py = p_s0.y + ry_cap * math.sin(ang_c)
        nh = Vector((side * math.cos(ang_c) / max(1e-4, rx_cap), math.sin(ang_c) / max(1e-4, ry_cap), 0.0)).normalized()
        eq_path.append((Vector((px, py, zc_cap)), nh))

    # Smooth inboard flank from stern shoulder (t=0.985) back to nose seam (t=0.136)
    for k in range(42):
        tk = 0.985 - (0.985 - 0.136) * (k / 41.0)
        p, _ = pod_surface_point(side, tk, 0.75)
        p_prev, _ = pod_surface_point(side, max(0.0, tk - 0.004), 0.75)
        p_next, _ = pod_surface_point(side, min(1.0, tk + 0.004), 0.75)
        tang = Vector((p_next.x - p_prev.x, p_next.y - p_prev.y, 0.0))
        if tang.length > 1e-5:
            tang.normalize()
            nh = Vector((-tang.y, tang.x, 0.0)) * side
        else:
            nh = Vector((-side, 0.0, 0.0))
        eq_path.append((p, nh))

    # Crisp low-profile double-beaded trim rail with recessed warm-bronze channel
    rail_prof = [
        (-0.008, -0.058),
        ( 0.017, -0.048),
        ( 0.020, -0.028),
        ( 0.005, -0.019),
        ( 0.005, +0.019),
        ( 0.020, +0.028),
        ( 0.017, +0.048),
        (-0.008, +0.058),
    ]
    eq_sections = []
    for (p, nh) in eq_path:
        sec = [p + nh * dr + Vector((0.0, 0.0, dz)) for (dr, dz) in rail_prof]
        eq_sections.append(sec)

    eq_rings = [[bm.verts.new(pt) for pt in sec] for sec in eq_sections]
    n_prof = len(rail_prof)
    for si in range(len(eq_rings) - 1):
        r0, r1 = eq_rings[si], eq_rings[si + 1]
        for pi in range(n_prof - 1):
            quad = (r0[pi], r0[pi + 1], r1[pi + 1], r1[pi]) if side > 0 else (r0[pi + 1], r0[pi], r1[pi], r1[pi + 1])
            try:
                f = bm.faces.new(quad)
            except ValueError:
                continue
            f.material_index = MAT_HULL
            f.smooth = True
            rect = UV_HULL_BRONZE if pi in (2, 3, 4) else UV_HULL_CLEAN
            u0, u1, v0, v1 = rect
            for lp, uvv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                lp[uv].uv = uvv

    # ------------------------------------------------------------------
    # 3. Flush Outboard Forward Light Laser Cannon Bay & Detailed Barrel
    # ------------------------------------------------------------------
    p_bay, n_bay = pod_surface_point(side, t_gun, u_gun)
    liner_segs = 32
    liner_ring_lip = []
    liner_ring_out = []
    liner_ring_in = []
    for k in range(liner_segs):
        ak = math.tau * k / float(liner_segs)
        ca, sa = math.cos(ak), math.sin(ak)
        dt_l = (dt_gun_aft if sa >= 0.0 else dt_gun_fwd) * sa * 0.90
        du_l = du_gun * (1.0 - 0.22 * max(0.0, sa)) * ca * 0.88
        pl, nl = pod_surface_point(side, t_gun + dt_l, u_gun + du_l)
        liner_ring_lip.append(pl - nl * 0.008)
        liner_ring_out.append(pl - nl * 0.024)
        liner_ring_in.append(pl - nl * 0.088)
    if side < 0:
        liner_ring_lip.reverse()
        liner_ring_out.reverse()
        liner_ring_in.reverse()
    add_loft_sections(
        bm, uv, [liner_ring_lip, liner_ring_out, liner_ring_in], mat_idx=MAT_GUNMETAL,
        cap_start=False, cap_end=True, uv_rect=UV_GM_DARK, smooth=True,
    )

    # Multi-stepped precision dark-gunmetal laser cannon pointing strictly forward (-Y)
    gun_origin = p_bay - n_bay * 0.040 + Vector((0.0, 0.24, 0.000))
    xf_gun = Matrix.Translation(gun_origin) @ Matrix.Rotation(math.radians(90.0), 4, "X")
    # Local +Z rotated +90 around X points along -Y (FORWARD)
    cannon_prof = [
        (0.020, -0.06),
        (0.064,  0.00),
        (0.068,  0.10),
        (0.062,  0.15),
        # Cooling jacket ribbed section (4 crisp machined rings)
        (0.052,  0.17), (0.060, 0.19), (0.060, 0.23), (0.050, 0.25),
        (0.058,  0.27), (0.058, 0.31), (0.048, 0.33),
        (0.056,  0.35), (0.056, 0.39), (0.046, 0.41),
        (0.054,  0.43), (0.054, 0.46),
        # Slender tapered barrel + stepped flash suppressor collar + deep bore
        (0.041,  0.49),
        (0.036,  0.63),
        (0.045,  0.65),
        (0.045,  0.71),
        (0.038,  0.73),
        (0.034,  0.76),
        (0.023,  0.76),
        (0.019,  0.62),
    ]
    add_lathe(
        bm, uv, cannon_prof, segs=28, mat_idx=MAT_GUNMETAL,
        xform=xf_gun, cap_bot=True, cap_top=True, uv_rect=UV_GM_DARK,
    )
    # 4 longitudinal cooling jacket ribs around the cannon sleeve
    for ra in (0.0, 90.0, 180.0, 270.0):
        ang_r = math.radians(ra)
        rx_r = math.cos(ang_r) * 0.056
        rz_r = math.sin(ang_r) * 0.056
        add_beveled_box(
            bm, uv, (0.011, 0.28, 0.011),
            Matrix.Translation(gun_origin + Vector((rx_r, -0.31, rz_r))),
            mat_idx=MAT_GUNMETAL, bevel_w=0.002, segs=1, uv_rect=UV_GM_STEEL,
        )
    muzzle_pt = gun_origin + Vector((0.0, -0.76, 0.0))

    # ------------------------------------------------------------------
    # 4. Sleek Cantilevered Curved Dorsal Stern Spoiler/Cowl Lip + Visible Recessed Aft Louvers
    #    (Matches Battlefront 2015 + Matt Donie CAD + Rear Ortho EXACTLY!)
    #    Projects cleanly outward & aft above the smooth rounded rear dome, sheltering
    #    a crisp shadowed cooling vent recess with 6 finely-slatted metallic louvers!
    # ------------------------------------------------------------------
    cowl_segs = 40
    cowl_sections = []
    for k in range(cowl_segs + 1):
        frac = k / float(cowl_segs)
        # Wide sweeping crescent brow wrapping upper aft shoulder (u = 0.275 .. 0.725)
        u_arc = 0.275 + 0.450 * frac
        arch = math.sin(frac * math.pi)
        arch_s = arch ** 0.68
        p_root, n_root = pod_surface_point(side, 0.855, u_arc)
        p_mid, n_mid = pod_surface_point(side, 0.905, u_arc)
        p_tip, n_tip = pod_surface_point(side, 0.942, u_arc)

        # Clean aerodynamic crescent brow lifting smoothly off the upper stern to form an open
        # shadowed louver mouth (trailing lip stands cleanly proud above the rounded stern dome!)
        lift_mid = 0.010 + 0.115 * arch_s
        lift_lip = 0.012 + 0.158 * arch_s
        aft_ext = 0.025 + 0.215 * arch_s

        q0 = p_root - n_root * 0.018
        q1 = p_root + n_root * (0.010 + 0.028 * arch_s)
        q2 = p_mid + n_mid * lift_mid + Vector((0.0, 0.045 * arch_s, 0.028 * arch_s))
        q3 = p_tip + n_tip * lift_lip + Vector((0.0, aft_ext, 0.010 * arch_s))
        q4 = p_tip + n_tip * (lift_lip - 0.028) + Vector((0.0, aft_ext - 0.018, -0.012 * arch_s))
        q5 = p_mid + n_mid * (lift_mid - 0.045) + Vector((0.0, 0.020 * arch_s, -0.010 * arch_s))

        sec = [q0, q1, q2, q3, q4, q5] if side > 0 else [q0, q5, q4, q3, q2, q1]
        cowl_sections.append(sec)

    add_loft_sections(
        bm, uv, cowl_sections, mat_idx=MAT_HULL, cap_start=True, cap_end=True,
        uv_rect=UV_HULL_CLEAN, smooth=True,
    )

    # Dark shadowed recessed exhaust plenum backing strictly tucked inside the spoiler mouth
    # (tapers smoothly to negative offset at both ends so ZERO dark corners peek past the cowl!)
    plenum_secs = []
    for k in range(30):
        frac = k / 29.0
        u_arc = 0.308 + 0.384 * frac
        arch = math.sin(frac * math.pi) ** 0.85
        p_a, n_a = pod_surface_point(side, 0.896, u_arc)
        p_b, n_b = pod_surface_point(side, 0.948, u_arc)
        sec = [
            p_a - n_a * 0.012,
            p_a + n_a * (-0.004 + 0.036 * arch),
            p_b + n_b * (-0.004 + 0.028 * arch),
            p_b - n_b * 0.012,
        ]
        if side < 0:
            sec = list(reversed(sec))
        plenum_secs.append(sec)
    add_loft_sections(
        bm, uv, plenum_secs, mat_idx=MAT_GUNMETAL, cap_start=True, cap_end=True,
        uv_rect=UV_GM_SCORCH, smooth=True,
    )

    # 6 Crisp Finely-Slatted Curved Metallic Cooling Louvers sheltered cleanly inside the spoiler mouth!
    for lv in range(6):
        f_lv = lv / 5.0
        t_lv = 0.902 + f_lv * 0.044
        slat_sec = []
        for k in range(23):
            frac = k / 22.0
            u_arc = 0.318 + 0.364 * frac
            arch = math.sin(frac * math.pi)
            p_s, n_s = pod_surface_point(side, t_lv, u_arc)
            h_in = -0.004 + 0.020 * arch
            h_out = -0.002 + 0.072 * arch * (1.0 - 0.16 * f_lv)
            p0 = p_s + n_s * h_in
            p1 = p_s + n_s * h_out + Vector((0.0, 0.038 * arch, 0.004 * arch))
            p2 = p_s + n_s * h_out + Vector((0.0, 0.048 * arch, -0.006 * arch))
            p3 = p_s + n_s * h_in + Vector((0.0, 0.010 * arch, -0.006 * arch))
            sec = [p0, p1, p2, p3] if side > 0 else [p0, p3, p2, p1]
            slat_sec.append(sec)
        add_loft_sections(
            bm, uv, slat_sec, mat_idx=MAT_GUNMETAL, cap_start=True, cap_end=True,
            uv_rect=UV_GM_DARK, smooth=True,
        )

    # Subtle flush ventral-aft auxiliary repulsor vent tucked cleanly INSIDE the lower aft belly
    # contour so ZERO dark tab protrudes beneath the sweeping lower silhouette!
    p_aux, _ = pod_surface_point(side, 0.910, 0.0)
    xf_aux = Matrix.Translation(Vector((xc, p_aux.y, p_aux.z + 0.038))) @ Matrix.Rotation(math.radians(-22.0), 4, "X")
    add_beveled_box(
        bm, uv, (0.32, 0.15, 0.028), xf_aux,
        mat_idx=MAT_GUNMETAL, bevel_w=0.006, segs=1, uv_rect=UV_GM_SCORCH,
    )
    for vk in (-0.08, 0.0, 0.08):
        add_beveled_box(
            bm, uv, (0.022, 0.12, 0.022),
            xf_aux @ Matrix.Translation((vk, 0.0, -0.008)),
            mat_idx=MAT_GUNMETAL, bevel_w=0.002, segs=1, uv_rect=UV_GM_STEEL,
        )

    # ------------------------------------------------------------------
    # 5. Wide, Low-Slung Muscular Cockpit Conning Turret Fairing (Flush-Conforming!)
    #    + Iconic Stepped Charcoal-Brown Wrap-Around Armor Collar + Rear Spine Rib
    # ------------------------------------------------------------------
    # Much wider & lower than v0.24.8 (Z_sill = 1.44m, rx_top = 0.64m!) matching Battlefront & CAD!
    turret_levels = [
        # (z_level, rx_t, y_fwd, y_aft)
        (0.42, 1.14, -1.72, 1.66),
        (0.68, 1.07, -1.44, 1.58),
        (0.88, 0.98, -1.14, 1.50),
        (1.06, 0.87, -0.84, 1.42),
        (1.24, 0.75, -0.56, 1.34),
        (1.36, 0.68, -0.40, 1.29),
        (1.44, 0.63, -0.30, 1.25),
    ]

    def turret_xy_at_level(rx_t, y_fwd, y_aft, a, proud_off=0.0):
        ca, sa = math.cos(a), math.sin(a)
        # Sculpted muscular teardrop turret planform: broader aft cheeks, sleek tapered glacis nose
        w_mod = 1.0 + 0.10 * sa - 0.05 * (1.0 - abs(sa))
        yc = 0.5 * (y_fwd + y_aft)
        ry = 0.5 * (y_aft - y_fwd)
        lx = (rx_t * w_mod + proud_off) * ca
        ly = yc + (ry + proud_off) * sa
        return lx, ly

    def turret_ring_pts(z_level, rx_t, y_fwd, y_aft, n_pts=64, proud_off=0.0):
        pts = []
        for k in range(n_pts):
            a = math.tau * k / float(n_pts)
            lx, ly = turret_xy_at_level(rx_t, y_fwd, y_aft, a, proud_off)
            pts.append(Vector((xc + lx, ly, z_level)))
        return pts

    n_tur = 64
    t_outer_rings = [turret_ring_pts(z, rx, yf, ya, n_tur) for (z, rx, yf, ya) in turret_levels]

    add_loft_sections(
        bm, uv, t_outer_rings, mat_idx=MAT_HULL, cap_start=False, cap_end=False,
        uv_rect=UV_HULL_CLEAN, smooth=True,
    )

    # Flush curved cast-metal turret-to-pod base mounting fillet conforming 360 deg to pod deck!
    def interp_turret(z_q):
        for idx in range(len(turret_levels) - 1):
            z0, rx0, yf0, ya0 = turret_levels[idx]
            z1, rx1, yf1, ya1 = turret_levels[idx + 1]
            if z0 <= z_q <= z1:
                f = (z_q - z0) / max(1e-5, z1 - z0)
                return rx0 + f * (rx1 - rx0), yf0 + f * (yf1 - yf0), ya0 + f * (ya1 - ya0)
        if z_q < turret_levels[0][0]:
            _, rx, yf, ya = turret_levels[0]
            return rx, yf, ya
        _, rx, yf, ya = turret_levels[-1]
        return rx, yf, ya

    fillet_r0, fillet_r1, fillet_r2, seam_r0, seam_r1 = [], [], [], [], []
    for k in range(n_tur):
        a = math.tau * k / float(n_tur)
        z_est = 0.74
        for _ in range(3):
            rx_e, yf_e, ya_e = interp_turret(z_est)
            lx_e, ly_e = turret_xy_at_level(rx_e, yf_e, ya_e, a, 0.0)
            z_est = pod_dorsal_z_at(lx_e, ly_e)
        rx_b, yf_b, ya_b = interp_turret(z_est)
        lx0, ly0 = turret_xy_at_level(rx_b, yf_b, ya_b, a, 0.038)
        lx1, ly1 = turret_xy_at_level(rx_b, yf_b, ya_b, a, 0.016)
        rx_u, yf_u, ya_u = interp_turret(z_est + 0.052)
        lx2, ly2 = turret_xy_at_level(rx_u, yf_u, ya_u, a, 0.001)
        fillet_r0.append(Vector((xc + lx0, ly0, pod_dorsal_z_at(lx0, ly0) - 0.014)))
        fillet_r1.append(Vector((xc + lx1, ly1, pod_dorsal_z_at(lx1, ly1) + 0.012)))
        fillet_r2.append(Vector((xc + lx2, ly2, z_est + 0.052)))
        # Crisp razor-thin recessed dark base panel seam hugging the turret-to-pod perimeter!
        lx_s0, ly_s0 = turret_xy_at_level(rx_b, yf_b, ya_b, a, 0.044)
        lx_s1, ly_s1 = turret_xy_at_level(rx_b, yf_b, ya_b, a, 0.032)
        seam_r0.append(Vector((xc + lx_s0, ly_s0, pod_dorsal_z_at(lx_s0, ly_s0) + 0.002)))
        seam_r1.append(Vector((xc + lx_s1, ly_s1, pod_dorsal_z_at(lx_s1, ly_s1) + 0.005)))

    add_loft_sections(
        bm, uv, [fillet_r0, fillet_r1, fillet_r2], mat_idx=MAT_HULL,
        cap_start=False, cap_end=False, uv_rect=UV_HULL_CLEAN, smooth=True,
    )
    add_loft_sections(
        bm, uv, [seam_r0, seam_r1], mat_idx=MAT_GUNMETAL,
        cap_start=False, cap_end=False, uv_rect=UV_GM_COLLAR, smooth=False,
    )

    # ICONIC STEPPED WARM CHARCOAL-BROWN WRAP-AROUND TURRET ARMOR COLLAR PLATE!
    # Front arc: crisp upper armor band (Z = 1.24..1.445); Sides & Aft: sharp machined angled drop to Z = 0.87!
    n_col_u = 80
    n_col_v = 10
    col_rings_out = []
    col_rings_in = []
    for iv in range(n_col_v + 1):
        fv = iv / float(n_col_v)
        ring_o = []
        ring_i = []
        for iu in range(n_col_u):
            a = math.tau * iu / float(n_col_u)
            ca, sa = math.cos(a), math.sin(a)
            # Razor-crisp linear-beveled angled cheek drop (exact Battlefront 2015 / CAD armor plate!)
            step_t = max(0.0, min(1.0, (sa - 0.06) / 0.12))
            step_s = step_t * step_t * (3.0 - 2.0 * step_t)
            # Clean rear spine clearance notch at back center
            rear_notch = max(0.0, (sa - 0.90) / 0.10) ** 2 * 0.24
            z_bot_col = 1.240 * (1.0 - step_s) + 0.870 * step_s + rear_notch
            z_top_col = 1.445
            z_here = z_bot_col + fv * (z_top_col - z_bot_col)

            edge_bevel = min(fv / 0.12, (1.0 - fv) / 0.12, 1.0)
            proud = 0.005 + 0.017 * edge_bevel

            rx_t, yf_t, ya_t = interp_turret(z_here)
            lx_o, ly_o = turret_xy_at_level(rx_t, yf_t, ya_t, a, proud)
            lx_i, ly_i = turret_xy_at_level(rx_t, yf_t, ya_t, a, -0.012)
            ring_o.append(Vector((xc + lx_o, ly_o, z_here)))
            ring_i.append(Vector((xc + lx_i, ly_i, z_here)))
        col_rings_out.append(ring_o)
        col_rings_in.append(ring_i)

    add_loft_sections(
        bm, uv, col_rings_out, mat_idx=MAT_GUNMETAL, cap_start=False, cap_end=False,
        uv_rect=UV_GM_COLLAR, smooth=True,
    )
    add_loft_sections(
        bm, uv, [col_rings_in[0], col_rings_out[0]], mat_idx=MAT_GUNMETAL,
        cap_start=False, cap_end=False, uv_rect=UV_GM_COLLAR, smooth=False,
    )
    add_loft_sections(
        bm, uv, [col_rings_out[-1], col_rings_in[-1]], mat_idx=MAT_GUNMETAL,
        cap_start=False, cap_end=False, uv_rect=UV_GM_COLLAR, smooth=False,
    )

    # Crisp diagonal Battlefront cheek seam strips running flush down the turret skirt!
    for s_tk in (-1.0, 1.0):
        a_seam = math.radians(10.0) if s_tk > 0 else math.radians(170.0)
        rx0, yf0, ya0 = interp_turret(0.76)
        rx1, yf1, ya1 = interp_turret(1.245)
        lx0, ly0 = turret_xy_at_level(rx0, yf0, ya0, a_seam, 0.006)
        lx1, ly1 = turret_xy_at_level(rx1, yf1, ya1, a_seam, 0.006)
        add_strut_bar(
            bm, uv, Vector((xc + lx0, ly0, 0.76)), Vector((xc + lx1, ly1, 1.245)),
            0.014, 0.012, mat_idx=MAT_GUNMETAL, bevel_w=0.002, segs=1, uv_rect=UV_GM_DARK,
        )

    # Smooth flush-lofted burnt-copper central dorsal rear spine fairing along rear of turret
    # (conforms seamlessly to turret curvature -- ZERO sticking-out boxes!)
    spine_secs = []
    for sk in range(7):
        fs = sk / 6.0
        zs = 0.80 + fs * 0.655
        rx_s, yf_s, ya_s = interp_turret(zs)
        w_sp = 0.105 - 0.022 * fs
        d_sp = 0.048 * (1.0 - 0.25 * fs)
        # Beveled trapezoid spine cross-section hugging ya_s smoothly
        sec = [
            Vector((xc - w_sp, ya_s - 0.035, zs)),
            Vector((xc - w_sp * 0.78, ya_s + d_sp, zs)),
            Vector((xc + w_sp * 0.78, ya_s + d_sp, zs)),
            Vector((xc + w_sp, ya_s - 0.035, zs)),
        ]
        spine_secs.append(sec)
    add_loft_sections(
        bm, uv, spine_secs, mat_idx=MAT_HULL, cap_start=True, cap_end=True,
        uv_rect=UV_HULL_CLEAN, smooth=True,
    )

    # 3 Flush precision machined bronze dorsal sensor studs ahead of turret glacis (Ref Battlefront & CAD!)
    for (sx_off, sy_off) in ((-0.28, -1.42), (0.00, -1.54), (0.28, -1.42)):
        z_stud = pod_dorsal_z_at(sx_off, sy_off) - 0.006
        add_lathe(
            bm, uv, [(0.048, 0.0), (0.044, 0.020), (0.032, 0.028), (0.001, 0.028)], segs=20,
            mat_idx=MAT_HULL,
            xform=Matrix.Translation((xc + sx_off, sy_off, z_stud)),
            cap_bot=False, cap_top=True, uv_rect=UV_HULL_BRONZE,
        )

    # Machined dark-gunmetal beveled canopy mounting ring & airtight upper deck at Z = 1.44..1.47m
    def canopy_sill_ring_pts(z_level, inset_m=0.0, n_pts=64):
        poly = [
            ( 0.51 - inset_m,  0.58),           # MR
            ( 0.48 - inset_m,  1.15 - inset_m), # RR
            (-0.48 + inset_m,  1.15 - inset_m), # RL
            (-0.51 + inset_m,  0.58),           # ML
            (-0.42 + inset_m, -0.22 + inset_m), # FL
            ( 0.42 - inset_m, -0.22 + inset_m), # FR
        ]
        yc_ref = 0.46
        pts = []
        for k in range(n_pts):
            a = math.tau * k / float(n_pts)
            dx, dy = math.cos(a), math.sin(a)
            best_t = 1e9
            for pi in range(len(poly)):
                x1, y1 = poly[pi]
                x2, y2 = poly[(pi + 1) % len(poly)]
                y1c, y2c = y1 - yc_ref, y2 - yc_ref
                ex, ey = x2 - x1, y2c - y1c
                denom = dx * ey - dy * ex
                if abs(denom) < 1e-8:
                    continue
                t_ray = (x1 * ey - y1c * ex) / denom
                u_seg = (x1 * dy - y1c * dx) / denom
                if t_ray > 0.0 and -1e-4 <= u_seg <= 1.0 + 1e-4:
                    best_t = min(best_t, t_ray)
            pts.append(Vector((xc + dx * best_t, yc_ref + dy * best_t, z_level)))
        return pts

    sill_ring_out = canopy_sill_ring_pts(1.455, inset_m=-0.025, n_pts=n_tur)
    sill_ring_top = canopy_sill_ring_pts(1.472, inset_m=-0.005, n_pts=n_tur)
    sill_ring_in = canopy_sill_ring_pts(1.472, inset_m=0.055, n_pts=n_tur)

    add_loft_sections(
        bm, uv, [t_outer_rings[-1], sill_ring_out, sill_ring_top, sill_ring_in],
        mat_idx=MAT_GUNMETAL, cap_start=False, cap_end=True,
        uv_rect=UV_GM_COLLAR, smooth=False,
    )

    # ------------------------------------------------------------------
    # 6. Lower, Wider, Properly Raked Trapezoidal Greenhouse Canopy
    #    with Beveled Mullions, Recessed Gaskets, 4-Slot Roof Brow Scoop,
    #    & OPAQUE JET-BLACK OBSIDIAN TINTED ARMORED GLASS PANES!
    # ------------------------------------------------------------------
    FL_b = Vector((xc - 0.42, -0.22, 1.465))
    FR_b = Vector((xc + 0.42, -0.22, 1.465))
    ML_b = Vector((xc - 0.51,  0.58, 1.465))
    MR_b = Vector((xc + 0.51,  0.58, 1.465))
    RL_b = Vector((xc - 0.48,  1.15, 1.465))
    RR_b = Vector((xc + 0.48,  1.15, 1.465))

    FL_t = Vector((xc - 0.27,  0.20, 2.115))
    FR_t = Vector((xc + 0.27,  0.20, 2.115))
    ML_t = Vector((xc - 0.34,  0.65, 2.135))
    MR_t = Vector((xc + 0.34,  0.65, 2.135))
    RL_t = Vector((xc - 0.34,  1.06, 2.115))
    RR_t = Vector((xc + 0.34,  1.06, 2.115))

    # Solid beveled copper-terracotta structural mullions
    strut_edges = [
        # Bottom sill frame rails
        (FL_b, FR_b, 0.056, 0.054),
        (FL_b, ML_b, 0.050, 0.052),
        (FR_b, MR_b, 0.050, 0.052),
        (ML_b, RL_b, 0.050, 0.052),
        (MR_b, RR_b, 0.050, 0.052),
        (RL_b, RR_b, 0.058, 0.058),
        # Raked A-pillars, B-pillars, C-pillars
        (FL_b, FL_t, 0.046, 0.048),
        (FR_b, FR_t, 0.046, 0.048),
        (ML_b, ML_t, 0.042, 0.046),
        (MR_b, MR_t, 0.042, 0.046),
        (RL_b, RL_t, 0.052, 0.054),
        (RR_b, RR_t, 0.052, 0.054),
        # Roof perimeter & mid cross-bar rails
        (FL_t, FR_t, 0.046, 0.048),
        (ML_t, MR_t, 0.044, 0.046),
        (RL_t, RR_t, 0.054, 0.052),
        (FL_t, ML_t, 0.044, 0.046),
        (FR_t, MR_t, 0.044, 0.046),
        (ML_t, RL_t, 0.048, 0.050),
        (MR_t, RR_t, 0.048, 0.050),
    ]
    for (p0, p1, wx, wy) in strut_edges:
        d_vec = (p1 - p0).normalized()
        add_strut_bar(
            bm, uv, p0 - d_vec * 0.011, p1 + d_vec * 0.011,
            wx, wy, mat_idx=MAT_HULL, bevel_w=0.008, segs=2, uv_rect=UV_HULL_CLEAN,
        )
    # Welded beveled corner gusset caps at the 6 roof pillar vertices (seamless miter joints!)
    for v_cap in (FL_t, FR_t, ML_t, MR_t, RL_t, RR_t):
        add_beveled_box(
            bm, uv, (0.052, 0.052, 0.052),
            Matrix.Translation(v_cap),
            mat_idx=MAT_HULL, bevel_w=0.012, segs=2, uv_rect=UV_HULL_CLEAN,
        )

    # Solid sculpted aft canopy bulkhead & central vertical spine strut between rear windows
    add_strut_bar(
        bm, uv, Vector((xc, 1.14, 1.465)), Vector((xc, 1.06, 2.115)),
        0.16, 0.064, mat_idx=MAT_HULL, bevel_w=0.012, segs=2, uv_rect=UV_HULL_CLEAN,
    )
    add_tapered_prism(
        bm, uv,
        [(-0.48, 1.11), (0.48, 1.11), (0.48, 1.19), (-0.48, 1.19)],
        [(-0.44, 1.08), (0.44, 1.08), (0.44, 1.16), (-0.44, 1.16)],
        1.465, 1.69, Matrix.Translation((xc, 0.0, 0.0)),
        mat_idx=MAT_HULL, bevel_w=0.010, segs=2, uv_rect=UV_HULL_CLEAN,
    )

    # Solid aft roof deck cap supporting the signature dorsal brow 4-slot air intake scoop
    add_tapered_prism(
        bm, uv,
        [(-0.35, 0.63), (0.35, 0.63), (0.35, 1.08), (-0.35, 1.08)],
        [(-0.32, 0.65), (0.32, 0.65), (0.32, 1.06), (-0.32, 1.06)],
        2.095, 2.155, Matrix.Translation((xc, 0.0, 0.0)),
        mat_idx=MAT_HULL, bevel_w=0.009, segs=2, uv_rect=UV_HULL_CLEAN,
    )

    # ICONIC ARCHED DORSAL BROW RIDGE / 4-SLOT MICRO INTAKE SCOOP (Battlefront & CAD exact!)
    scoop_segs = 18
    scoop_sec = []
    for k in range(scoop_segs + 1):
        fy = k / float(scoop_segs)
        yk = 0.58 + fy * 0.48
        # Sculpted aerodynamic teardrop arch crowning cleanly above the aft roof brow
        hk = 0.168 * math.cos(fy * math.pi * 0.48) * (0.86 + 0.14 * math.sin(min(1.0, fy * 3.5) * math.pi * 0.5))
        wk = 0.275 * (1.0 - 0.16 * fy)
        sec = []
        for s in range(14):
            ang = math.pi * (s / 13.0)
            sec.append(Vector((xc + wk * math.cos(ang), yk, 2.135 + hk * math.sin(ang))))
        sec.append(Vector((xc - wk, yk, 2.120)))
        sec.append(Vector((xc + wk, yk, 2.120)))
        scoop_sec.append(sec)
    add_loft_sections(
        bm, uv, scoop_sec, mat_idx=MAT_HULL, cap_start=False, cap_end=True,
        uv_rect=UV_HULL_CLEAN, smooth=True,
    )
    # Deep recessed dark intake cavity inside scoop brow
    add_beveled_box(
        bm, uv, (0.48, 0.14, 0.125),
        Matrix.Translation((xc, 0.66, 2.202)),
        mat_idx=MAT_GUNMETAL, bevel_w=0.006, segs=1, uv_rect=UV_GM_SCORCH,
    )
    # 3 sharp vertical copper divider vanes creating 4 bold dark micro intake slots!
    for rx_rib in (-0.118, 0.0, 0.118):
        add_beveled_box(
            bm, uv, (0.022, 0.095, 0.126),
            Matrix.Translation((xc + rx_rib, 0.602, 2.206)),
            mat_idx=MAT_HULL, bevel_w=0.004, segs=1, uv_rect=UV_HULL_CLEAN,
        )
    # Horizontal brushed-steel micro baffle vane recessed inside the 4 intake slots
    add_beveled_box(
        bm, uv, (0.46, 0.072, 0.015),
        Matrix.Translation((xc, 0.612, 2.202)) @ Matrix.Rotation(math.radians(-16.0), 4, "X"),
        mat_idx=MAT_GUNMETAL, bevel_w=0.002, segs=1, uv_rect=UV_GM_STEEL,
    )

    # Recessed Dark Rubber Window Gasket Frames + Flush OPAQUE Jet-Black Obsidian Glass Panes!
    cockpit_center = Vector((xc, 0.50, 1.72))

    def add_framed_obsidian_window(p0, p1, p2, p3, inset_gasket=0.015, inset_glass=0.048, bulge=0.010):
        p0, p1, p2, p3 = Vector(p0), Vector(p1), Vector(p2), Vector(p3)
        c = (p0 + p1 + p2 + p3) * 0.25
        n = (p1 - p0).cross(p3 - p0)
        if n.length < 1e-8:
            return
        n.normalize()
        if n.dot(c - cockpit_center) < 0.0:
            p1, p3 = p3, p1
            n = -n

        # 4 beveled dark charcoal-black inner rubber gasket bars framing the recessed pane
        g_pts = [p + (c - p) * inset_gasket - n * 0.010 for p in (p0, p1, p2, p3)]
        for i in range(4):
            a_pt = g_pts[i]
            b_pt = g_pts[(i + 1) % 4]
            add_strut_bar(
                bm, uv, a_pt, b_pt, 0.022, 0.024,
                mat_idx=MAT_GUNMETAL, bevel_w=0.004, segs=1, uv_rect=UV_GM_SCORCH,
            )

        # Recessed jet-black obsidian armored glass pane sitting flush inside the gasket frame
        gl_pts = [p + (c - p) * inset_glass - n * 0.016 for p in (p0, p1, p2, p3)]
        add_curved_glass_pane(
            bm, uv, gl_pts[0], gl_pts[1], gl_pts[2], gl_pts[3],
            cockpit_center, MAT_GLASS, bulge=bulge, grid_n=4,
        )

    # Main 6 greenhouse panes: front windshield, 2 large front-side, 2 aft-quarter side, 1 skylight roof
    canopy_window_quads = [
        (FL_b, FR_b, FR_t, FL_t, 0.012),  # Front windshield (slight armored dome!)
        (ML_b, FL_b, FL_t, ML_t, 0.009),  # Left front-side main window
        (FR_b, MR_b, MR_t, FR_t, 0.009),  # Right front-side main window
        (RL_b, ML_b, ML_t, RL_t, 0.007),  # Left aft-quarter window
        (MR_b, RR_b, RR_t, MR_t, 0.007),  # Right aft-quarter window
        (FL_t, FR_t, MR_t, ML_t, 0.008),  # Recessed front skylight roof window
    ]
    for (p0, p1, p2, p3, blg) in canopy_window_quads:
        add_framed_obsidian_window(p0, p1, p2, p3, inset_gasket=0.022, inset_glass=0.046, bulge=blg)

    # Twin crisp trapezoidal rear armored glass windows flanking the central aft spine
    for s_rw in (-1.0, 1.0):
        x_in = xc + s_rw * 0.088
        x_out_b = xc + s_rw * 0.445
        x_out_t = xc + s_rw * 0.318
        r0 = Vector((x_in, 1.125, 1.69))
        r1 = Vector((x_out_b, 1.125, 1.69))
        r2 = Vector((x_out_t, 1.065, 2.095))
        r3 = Vector((x_in, 1.065, 2.095))
        add_framed_obsidian_window(r0, r1, r2, r3, inset_gasket=0.024, inset_glass=0.052, bulge=0.006)

    # Subtle role-specific exterior micro-sensors (kept sleek so silhouette stays pure Battlefront!)
    if side > 0:
        # Port (Pilot) Pod: compact swept commlink mast on inboard aft turret shoulder
        add_beveled_box(
            bm, uv, (0.048, 0.14, 0.040),
            Matrix.Translation((xc - 0.50, 1.18, 1.35)),
            mat_idx=MAT_GUNMETAL, bevel_w=0.006, segs=1, uv_rect=UV_GM_DARK,
        )
        add_strut_bar(
            bm, uv, Vector((xc - 0.51, 1.20, 1.37)), Vector((xc - 0.54, 1.38, 1.68)),
            0.014, 0.022, mat_idx=MAT_GUNMETAL, bevel_w=0.003, segs=1, uv_rect=UV_GM_STEEL,
        )
    else:
        # Starboard (Gunner) Pod: compact fire-control sensor pod on inboard aft turret shoulder
        add_beveled_box(
            bm, uv, (0.082, 0.22, 0.072),
            Matrix.Translation((xc + 0.50, 1.14, 1.36)),
            mat_idx=MAT_GUNMETAL, bevel_w=0.012, segs=2, uv_rect=UV_GM_COLLAR,
        )
        add_lathe(
            bm, uv, [(0.024, 0.0), (0.022, 0.052), (0.016, 0.056), (0.001, 0.056)], segs=18,
            mat_idx=MAT_GUNMETAL,
            xform=Matrix.Translation((xc + 0.50, 1.03, 1.36))
            @ Matrix.Rotation(math.radians(90.0), 4, "X"),
            cap_bot=False, cap_top=True, uv_rect=UV_GM_STEEL,
        )

    # ------------------------------------------------------------------
    # 7. Ventral Repulsorlift Emitter Vent Grids & Flush Landing-Skid Bays
    # ------------------------------------------------------------------
    # Forward landing-skid bay plate & aft recessed repulsorlift emitter grille flush along flat keel
    for (vy, vl, vw) in ((-2.65, 1.24, 0.36), (0.36, 1.54, 0.62)):
        t_v = (vy - Y_POD_NOSE) / L_POD
        p_keel, _ = pod_surface_point(side, t_v, 0.0)
        vz = p_keel.z + 0.010
        # Recessed perimeter dark gunmetal bezel frame
        add_beveled_box(
            bm, uv, (vw, vl, 0.044),
            Matrix.Translation((xc, vy, vz)),
            mat_idx=MAT_GUNMETAL, bevel_w=0.009, segs=2, uv_rect=UV_GM_DARK,
        )
        if vy > 0.0:
            # 7 finely-machined ventral repulsorlift emitter slats + twin divider rails
            for rk in range(7):
                add_beveled_box(
                    bm, uv, (vw * 0.84, 0.056, 0.020),
                    Matrix.Translation((xc, vy - 0.54 + rk * 0.18, vz - 0.022)),
                    mat_idx=MAT_GUNMETAL, bevel_w=0.004, segs=1, uv_rect=UV_GM_STEEL,
                )
            for dx_div in (-vw * 0.18, vw * 0.18):
                add_beveled_box(
                    bm, uv, (0.028, vl * 0.84, 0.024),
                    Matrix.Translation((xc + dx_div, vy, vz - 0.018)),
                    mat_idx=MAT_GUNMETAL, bevel_w=0.004, segs=1, uv_rect=UV_GM_COLLAR,
                )
        else:
            # Forward skid bay center seam bar
            add_beveled_box(
                bm, uv, (0.032, vl * 0.88, 0.020),
                Matrix.Translation((xc, vy, vz - 0.020)),
                mat_idx=MAT_GUNMETAL, bevel_w=0.004, segs=1, uv_rect=UV_GM_COLLAR,
            )

    return muzzle_pt


def build_central_spar_and_nacelle(bm, uv):
    """
    Build the hero ILM-grade connecting airfoil wing spar and central ion engine nacelle:
      1. Wider sculpted beveled airfoil spar spanning between Port (+X) and Starboard (-X) pods
         with smooth cast fairing fillets into both pods & nacelle + 3 pairs of armored ribbed
         coolant/power conduit pipes with bolted coupler flanges!
      2. Forward chamfered burnt-copper intake shroud with iconic central saddle valley,
         deep dark intake ducts, vertical splitter pillar, and 18 thin curved dark-satin-steel
         horizontal louver slats (9 per bay) backed by recessed vertical tie-rods!
      3. Mid-aft prominent curved dark-gunmetal radiator cooling-fin banks (8 crisp deep-machined
         arched parallel fins per side = 16 fins!) flanking a chamfered burnt-copper center
         dorsal/ventral armor spine bridge with recessed micro-louver heat vent!
      4. Precision twin-bar rear ion thruster chamber with deeply recessed heat-scorched
         gunmetal nozzle throat, interior thermal baffle vanes, recessed cross-divider pillar,
         stator ribs, and controlled crisp glowing cyan-white ion core bars!
    Returns dict of thruster bar world geometry for exact Godot coordinate printout.
    """
    # ------------------------------------------------------------------
    # 1. Sculpted Connecting Airfoil Wing Spar + Smooth Cast Root Fairing Fillets
    # ------------------------------------------------------------------
    def spar_section(x_pos, z_scale=1.0, y_scale=1.0):
        yc = 0.48
        raw = [
            (-0.88, -0.015),
            (-0.80,  0.095),
            (-0.46,  0.152),
            ( 0.24,  0.152),
            ( 0.72,  0.108),
            ( 0.88,  0.020),
            ( 0.83, -0.088),
            ( 0.36, -0.142),
            (-0.44, -0.142),
            (-0.82, -0.098),
        ]
        return [Vector((x_pos, yc + dy * y_scale, -0.02 + dz * z_scale)) for (dy, dz) in raw]

    # Smooth wide cast root fillets flaring gracefully into BOTH pod hulls AND nacelle flanks!
    spar_x_stations = [
        (-1.62, 1.72, 1.30),
        (-1.42, 1.38, 1.15),
        (-1.26, 1.14, 1.05),
        (-1.12, 1.00, 1.00),
        (-0.82, 1.02, 1.02),
        (-0.68, 1.18, 1.08),
        ( 0.68, 1.18, 1.08),
        ( 0.82, 1.02, 1.02),
        ( 1.12, 1.00, 1.00),
        ( 1.26, 1.14, 1.05),
        ( 1.42, 1.38, 1.15),
        ( 1.62, 1.72, 1.30),
    ]
    spar_secs = [spar_section(xp, zs, ys) for (xp, zs, ys) in spar_x_stations]
    add_loft_sections(
        bm, uv, spar_secs, mat_idx=MAT_HULL, cap_start=True, cap_end=True,
        uv_rect=UV_HULL_CLEAN, smooth=True,
    )

    # Dorsal/ventral flush spar hatches & 3 pairs of armored ribbed coolant/power conduit tubes!
    for sgn in (-1.0, 1.0):
        # Recessed dorsal & ventral inspection hatches on exposed wing bridge
        for hz_s in (0.132, -0.162):
            add_beveled_box(
                bm, uv, (0.34, 0.72, 0.026),
                Matrix.Translation((sgn * 0.98, 0.44, hz_s)),
                mat_idx=MAT_HULL, bevel_w=0.006, segs=1, uv_rect=UV_HULL_BRONZE,
            )
        # Exposed horizontal ribbed metallic coolant & power conduits (exact Battlefront 2015 detail!)
        conduit_specs = [
            (0.62,  0.158, 0.042),  # Primary upper aft coolant manifold pipe
            (0.94,  0.136, 0.032),  # Secondary upper aft pressure tube
            (0.24, -0.162, 0.038),  # Heavy ventral repulsor power conduit
            (0.68, -0.155, 0.030),  # Secondary ventral coolant return line
        ]
        for (py, pz, pr) in conduit_specs:
            xf_p = Matrix.Translation((sgn * 0.66, py, pz)) @ Matrix.Rotation(
                math.radians(sgn * 90.0), 4, "Y"
            )
            add_lathe(
                bm, uv,
                [
                    (pr * 1.42, 0.00), (pr * 1.42, 0.07),
                    (pr, 0.09), (pr, 0.24),
                    (pr * 1.30, 0.26), (pr * 1.30, 0.33),
                    (pr, 0.35), (pr, 0.52),
                    (pr * 1.30, 0.54), (pr * 1.30, 0.60),
                    (pr, 0.62), (pr, 0.72),
                    (pr * 1.48, 0.74), (pr * 1.48, 0.84),
                ],
                segs=20, mat_idx=MAT_GUNMETAL, xform=xf_p,
                cap_bot=True, cap_top=True, uv_rect=UV_GM_DARK,
            )

    # ------------------------------------------------------------------
    # 2. Forward Chamfered Burnt-Copper Intake Shroud & Dual Louvered Ducts
    #    (Y = -0.82 to +0.10, W = 1.44 m, H = 0.82 m, iconic center saddle!)
    # ------------------------------------------------------------------
    def nacelle_outer_ring(y_pos, hx, hz, r_corn, saddle_dep=0.058, z_off=-0.02):
        base_2d = add_rounded_rect_ring_pts(hx, hz, r_corn, segs_corner=5)
        pts_3d = []
        n = len(base_2d)
        for i in range(n):
            x0, z0 = base_2d[i]
            x1, z1 = base_2d[(i + 1) % n]
            sub = 10 if abs(x1 - x0) > 0.32 else 1
            for k in range(sub):
                f = k / float(sub)
                xx = x0 + (x1 - x0) * f
                zz = z0 + (z1 - z0) * f
                if abs(zz) > hz * 0.72 and abs(xx) < 0.25:
                    sd = saddle_dep * (0.5 + 0.5 * math.cos(math.pi * xx / 0.25))
                    zz -= math.copysign(sd, zz)
                pts_3d.append(Vector((xx, y_pos, zz + z_off)))
        return pts_3d

    shroud_secs = [
        nacelle_outer_ring(-0.82, 0.64, 0.34, 0.12, saddle_dep=0.052),
        nacelle_outer_ring(-0.78, 0.70, 0.39, 0.14, saddle_dep=0.060),
        nacelle_outer_ring(-0.68, 0.72, 0.41, 0.15, saddle_dep=0.062),
        nacelle_outer_ring( 0.02, 0.72, 0.41, 0.15, saddle_dep=0.056),
        nacelle_outer_ring( 0.10, 0.68, 0.38, 0.13, saddle_dep=0.044),
    ]
    add_loft_sections(
        bm, uv, shroud_secs, mat_idx=MAT_HULL, cap_start=False, cap_end=True,
        uv_rect=UV_HULL_CLEAN, smooth=True,
    )

    # Deep recessed dark-gunmetal inner intake throat bezel & shadow plenum
    cavity_secs = [
        nacelle_outer_ring(-0.82, 0.64, 0.34, 0.12, saddle_dep=0.052),
        nacelle_outer_ring(-0.80, 0.59, 0.30, 0.09, saddle_dep=0.026),
        nacelle_outer_ring(-0.72, 0.58, 0.29, 0.08, saddle_dep=0.014),
        nacelle_outer_ring(-0.22, 0.56, 0.28, 0.07, saddle_dep=0.008),
    ]
    add_loft_sections(
        bm, uv, cavity_secs, mat_idx=MAT_GUNMETAL, cap_start=False, cap_end=True,
        uv_rect=UV_GM_SCORCH, smooth=True,
    )

    # Crisp central vertical intake splitter pillar + dark-bronze leading edge nose cap
    add_beveled_box(
        bm, uv, (0.115, 0.58, 0.70),
        Matrix.Translation((0.0, -0.53, -0.02)),
        mat_idx=MAT_GUNMETAL, bevel_w=0.018, segs=2, uv_rect=UV_GM_DARK,
    )
    add_beveled_box(
        bm, uv, (0.068, 0.085, 0.62),
        Matrix.Translation((0.0, -0.785, -0.02)),
        mat_idx=MAT_HULL, bevel_w=0.010, segs=2, uv_rect=UV_HULL_BRONZE,
    )

    # 9 CRISP THIN CURVED HORIZONTAL DARK-SATIN-STEEL LOUVER SLATS PER BAY (18 total!)
    # Recessed cleanly inside the dark intake ducts + vertical support tie-rods!
    n_slats = 9
    for sgn in (-1.0, 1.0):
        x_in = sgn * 0.072
        x_out = sgn * 0.558
        # Two subtle vertical tie-rods behind the louver slats for real aerospace grille depth
        for f_tie in (0.34, 0.68):
            x_tie = x_in + (x_out - x_in) * f_tie
            add_beveled_box(
                bm, uv, (0.016, 0.036, 0.54),
                Matrix.Translation((x_tie, -0.635, -0.02)),
                mat_idx=MAT_GUNMETAL, bevel_w=0.003, segs=1, uv_rect=UV_GM_DARK,
            )
        for k in range(n_slats):
            fz = k / float(n_slats - 1)
            zk = -0.02 - 0.228 + fz * 0.456
            slat_secs = []
            for seg in range(7):
                fs = seg / 6.0
                xx = x_in + (x_out - x_in) * fs
                arch_y = -0.036 * math.sin(fs * math.pi)
                yc = -0.688 + arch_y
                # Crisp thin angled airfoil louver blade (dark brushed satin steel!)
                sec = [
                    Vector((xx, yc - 0.044, zk - 0.009)),
                    Vector((xx, yc - 0.044, zk + 0.005)),
                    Vector((xx, yc + 0.062, zk + 0.018)),
                    Vector((xx, yc + 0.062, zk + 0.004)),
                ]
                if sgn < 0:
                    sec = list(reversed(sec))
                slat_secs.append(sec)
            add_loft_sections(
                bm, uv, slat_secs, mat_idx=MAT_GUNMETAL, cap_start=True, cap_end=True,
                uv_rect=UV_GM_STEEL, smooth=True,
            )

    # ------------------------------------------------------------------
    # 3. Mid-Aft Deep-Machined Curved Radiator Cooling-Fin Banks (Y = +0.08 to +1.34)
    #    16 Crisp Parallel Arched Dark-Gunmetal Cooling Fins (8 left + 8 right)
    #    + Chamfered Burnt-Copper Dorsal/Ventral Armor Spine Bridge!
    # ------------------------------------------------------------------
    # Recessed dark-gunmetal inner engine heat-exchanger core block
    add_beveled_box(
        bm, uv, (1.18, 1.30, 0.68),
        Matrix.Translation((0.0, 0.72, -0.02)),
        mat_idx=MAT_GUNMETAL, bevel_w=0.042, segs=2, uv_rect=UV_GM_SCORCH,
    )

    # 8 Prominent Curved Machined Dark-Gunmetal Cooling Fins on EACH side (Battlefront hero feature!)
    n_fins = 8
    for sgn in (-1.0, 1.0):
        for fi in range(n_fins):
            fx = fi / float(n_fins - 1)
            xf = sgn * (0.255 + fx * 0.465)
            hf = 0.425 - 0.098 * (fx ** 2.0)
            hy_f = 0.60 - 0.042 * (fx ** 1.9)
            rc_f = min(0.145, hf * 0.42)
            ring_2d = add_rounded_rect_ring_pts(hy_f, hf, rc_f, segs_corner=5)
            t_in = xf - 0.017
            t_mid_a = xf - 0.011
            t_mid_b = xf + 0.011
            t_out = xf + 0.017
            fin_secs = [
                [Vector((t_in, 0.72 + y2 * 0.96, -0.02 + z2 * 0.96)) for (y2, z2) in ring_2d],
                [Vector((t_mid_a, 0.72 + y2, -0.02 + z2)) for (y2, z2) in ring_2d],
                [Vector((t_mid_b, 0.72 + y2, -0.02 + z2)) for (y2, z2) in ring_2d],
                [Vector((t_out, 0.72 + y2 * 0.96, -0.02 + z2 * 0.96)) for (y2, z2) in ring_2d],
            ]
            add_loft_sections(
                bm, uv, fin_secs, mat_idx=MAT_GUNMETAL, cap_start=True, cap_end=True,
                uv_rect=UV_GM_DARK, smooth=True,
            )

    # Machined transverse clamp straps securing radiator fin banks
    for yc_strap in (0.34, 1.10):
        add_beveled_box(
            bm, uv, (1.42, 0.052, 0.70),
            Matrix.Translation((0.0, yc_strap, -0.02)),
            mat_idx=MAT_GUNMETAL, bevel_w=0.010, segs=1, uv_rect=UV_GM_COLLAR,
        )

    # Chamfered Burnt-Copper Center Dorsal & Ventral Armor Spine Bridge (X in [-0.23, +0.23])
    add_beveled_box(
        bm, uv, (0.45, 1.38, 0.84),
        Matrix.Translation((0.0, 0.72, -0.02)),
        mat_idx=MAT_HULL, bevel_w=0.036, segs=2, uv_rect=UV_HULL_CLEAN,
    )
    # Recessed dorsal heat-exchanger vent panel inset cleanly into center spine
    add_beveled_box(
        bm, uv, (0.28, 0.58, 0.032),
        Matrix.Translation((0.0, 0.74, 0.398)),
        mat_idx=MAT_GUNMETAL, bevel_w=0.006, segs=1, uv_rect=UV_GM_SCORCH,
    )
    for dk in range(5):
        add_beveled_box(
            bm, uv, (0.24, 0.038, 0.020),
            Matrix.Translation((0.0, 0.52 + dk * 0.11, 0.414)),
            mat_idx=MAT_GUNMETAL, bevel_w=0.004, segs=1, uv_rect=UV_GM_STEEL,
        )

    # ------------------------------------------------------------------
    # 4. Precision Aft Ion Thruster Housing & Recessed Twin-Bar Ion Core Chamber
    #    (Compact beveled shroud, scorched gunmetal nozzle throat, recessed baffle vanes,
    #     and crisp controlled glowing cyan-white twin ion core bars -- NOT a white box!)
    # ------------------------------------------------------------------
    y_aft_face = 1.70
    aft_secs = [
        nacelle_outer_ring(1.32, 0.68, 0.38, 0.13, saddle_dep=0.020),
        nacelle_outer_ring(1.40, 0.71, 0.40, 0.13, saddle_dep=0.014),
        nacelle_outer_ring(1.64, 0.70, 0.39, 0.12, saddle_dep=0.010),
        nacelle_outer_ring(y_aft_face, 0.64, 0.35, 0.10, saddle_dep=0.006),
    ]
    add_loft_sections(
        bm, uv, aft_secs, mat_idx=MAT_HULL, cap_start=True, cap_end=False,
        uv_rect=UV_HULL_CLEAN, smooth=True,
    )

    # Deeply recessed heat-scorched dark-gunmetal inner thruster nozzle throat (Y = 1.70 -> 1.46)
    nozzle_secs = [
        nacelle_outer_ring(y_aft_face, 0.64, 0.35, 0.10, saddle_dep=0.006),
        nacelle_outer_ring(1.685, 0.58, 0.30, 0.06, saddle_dep=0.000),
        nacelle_outer_ring(1.460, 0.55, 0.27, 0.05, saddle_dep=0.000),
    ]
    add_loft_sections(
        bm, uv, list(reversed(nozzle_secs)), mat_idx=MAT_GUNMETAL,
        cap_start=True, cap_end=False, uv_rect=UV_GM_SCORCH, smooth=True,
    )

    # Recessed metallic perimeter nozzle baffle vanes lining top/bottom/side walls of thruster throat
    for bx_v in (-0.42, -0.22, 0.22, 0.42):
        for sz_v in (-1.0, 1.0):
            add_beveled_box(
                bm, uv, (0.022, 0.18, 0.036),
                Matrix.Translation((bx_v, 1.58, -0.02 + sz_v * 0.275)),
                mat_idx=MAT_GUNMETAL, bevel_w=0.004, segs=1, uv_rect=UV_GM_DARK,
            )

    # PRECISION TWIN-BAR GLOWING CYAN-WHITE ION THRUSTER CORES (deeply recessed!)
    bar_w = 1.04
    bar_h = 0.145
    bar_y = 1.575
    bar_z_upper = -0.02 + 0.132  # +0.112 m
    bar_z_lower = -0.02 - 0.132  # -0.152 m

    for zb in (bar_z_upper, bar_z_lower):
        # Recessed beveled dark nozzle frame around each ion bar
        add_beveled_box(
            bm, uv, (bar_w + 0.05, 0.065, bar_h + 0.036),
            Matrix.Translation((0.0, bar_y - 0.028, zb)),
            mat_idx=MAT_GUNMETAL, bevel_w=0.006, segs=1, uv_rect=UV_GM_SCORCH,
        )
        # Solid recessed emissive plasma core slab
        add_beveled_box(
            bm, uv, (bar_w, 0.055, bar_h),
            Matrix.Translation((0.0, bar_y, zb)),
            mat_idx=MAT_EMISSIVE, bevel_w=0.006, segs=1,
            uv_scale=0.5, uv_rect=UV_EMI_THRUSTER,
        )
        # Clean planar aft emission quad with exact [0..1] plasma stator UV mapping!
        hw_b = bar_w * 0.495
        hh_b = bar_h * 0.485
        yb_f = bar_y + 0.030
        add_rect_quad(
            bm, uv,
            (-hw_b, yb_f, zb - hh_b),
            ( hw_b, yb_f, zb - hh_b),
            ( hw_b, yb_f, zb + hh_b),
            (-hw_b, yb_f, zb + hh_b),
            MAT_EMISSIVE, uv_rect=UV_EMI_THRUSTER,
        )

    # Sturdy recessed dark-gunmetal vertical center divider pillar + horizontal middle separator baffle
    # + 4 slim vertical metallic stator vanes across the thruster mouth!
    add_beveled_box(
        bm, uv, (0.088, 0.21, 0.62),
        Matrix.Translation((0.0, 1.595, -0.02)),
        mat_idx=MAT_GUNMETAL, bevel_w=0.012, segs=2, uv_rect=UV_GM_DARK,
    )
    add_beveled_box(
        bm, uv, (1.14, 0.20, 0.078),
        Matrix.Translation((0.0, 1.590, -0.02)),
        mat_idx=MAT_GUNMETAL, bevel_w=0.012, segs=2, uv_rect=UV_GM_DARK,
    )
    for xv_st in (-0.36, -0.18, 0.18, 0.36):
        add_beveled_box(
            bm, uv, (0.012, 0.082, 0.54),
            Matrix.Translation((xv_st, 1.608, -0.02)),
            mat_idx=MAT_GUNMETAL, bevel_w=0.002, segs=1, uv_rect=UV_GM_SCORCH,
        )

    return {
        "bar_y": bar_y + 0.035,
        "bar_w": bar_w,
        "bar_h": bar_h,
        "bar_z_upper": bar_z_upper,
        "bar_z_lower": bar_z_lower,
    }


def finalize_mesh_obj(name, bm, mats, split_angle_deg=34.0):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for m in mats:
        mesh.materials.append(m)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    if split_angle_deg > 0.0:
        mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        mod.use_edge_angle = True
        mod.split_angle = math.radians(split_angle_deg)
        mod.use_edge_sharp = True
    return obj


def export_glb_and_inspect(objs, out_glb, jpeg_quality=88):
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
        _magic, _ver, _length = struct.unpack("<4sII", f.read(12))
        jlen, _jtype = struct.unpack("<II", f.read(8))
        gltf = json.loads(f.read(jlen).decode("utf-8"))

    accessors = gltf.get("accessors", [])
    meshes = gltf.get("meshes", [])
    nodes = gltf.get("nodes", [])
    images = gltf.get("images", [])
    materials = gltf.get("materials", [])
    total_tris = 0

    for m in meshes:
        for prim in m.get("primitives", []):
            if "indices" in prim:
                total_tris += accessors[prim["indices"]]["count"] // 3
            else:
                total_tris += accessors[prim["attributes"]["POSITION"]]["count"] // 3

    mat_summary = [
        f"{mt.get('name', '?')} (alpha={mt.get('alphaMode', 'OPAQUE')})"
        for mt in materials
    ]
    size_mb = os.path.getsize(out_glb) / (1024.0 * 1024.0)
    stats = {
        "path": out_glb,
        "file": os.path.basename(out_glb),
        "meshes": len(meshes),
        "images": len(images),
        "materials": mat_summary,
        "nodes": [nd.get("name", "") for nd in nodes],
        "tris": total_tris,
        "size_mb": round(size_mb, 3),
    }
    print(
        f"EXPORTED {stats['file']}: {stats['tris']:,} tris | {stats['size_mb']:.2f} MB | "
        f"{stats['meshes']} meshes | {stats['images']} imgs | mats={stats['materials']}"
    )
    return stats


def build_cloud_car(repo_root, tmp_dir):
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "cloud_car_tex")
    os.makedirs(tex_dir, exist_ok=True)

    print("Generating XHigh 2048x2048 PBR texture sets + Obsidian Glass maps...")
    hull_alb, hull_nrm, hull_orm = gen_cloudcar_hull_maps(tex_dir, size=2048)
    gm_alb, gm_nrm, gm_orm = gen_cloudcar_gunmetal_maps(tex_dir, size=2048)
    emi_alb, emi_emi = gen_cloudcar_emissive_maps(tex_dir, size=512)
    gl_alb, gl_nrm, gl_orm = gen_cloudcar_obsidian_glass_maps(tex_dir, size=512)

    mats = [
        make_pbr_material(
            "Cloudcar_Hull", hull_alb, hull_nrm, hull_orm,
            nrm_strength=1.20, coat_weight=0.14, coat_roughness=0.26, specular_ior=0.52,
        ),
        make_pbr_material(
            "Cloudcar_Gunmetal", gm_alb, gm_nrm, gm_orm,
            nrm_strength=1.18, specular_ior=0.55,
        ),
        make_pbr_material(
            "Cloudcar_EmissiveGlow", alb_path=emi_alb, emi_path=emi_emi,
            metallic=0.06, roughness=0.22, emi_str=4.2, specular_ior=0.50,
        ),
        make_pbr_material(
            "Cloudcar_CanopyGlass", gl_alb, gl_nrm, gl_orm,
            nrm_strength=0.65,
            coat_weight=1.0, coat_roughness=0.020, specular_ior=0.68,
        ),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # Build Port Pod (+X -> Godot -X = Pilot) & Starboard Pod (-X -> Godot +X = Gunner)
    muzzle_port = build_single_pod(bm, uv, side=+1.0)
    muzzle_stbd = build_single_pod(bm, uv, side=-1.0)

    # Build Central Connecting Airfoil Wing Spar & Chamfered Ion Engine Nacelle
    thr_info = build_central_spar_and_nacelle(bm, uv)

    ship_obj = finalize_mesh_obj("TwinPodCloudCar", bm, mats, split_angle_deg=34.0)
    out_glb = os.path.join(repo_root, "assets", "fotg", "cloud_car.glb")
    stats = export_glb_and_inspect(ship_obj, out_glb, jpeg_quality=88)

    # ------------------------------------------------------------------
    # Compute EXACT Normalized Godot Coordinates (after export_yup=True + rot_y=180.0!)
    # ------------------------------------------------------------------
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=out_glb)
    rmin = Vector((1e9, 1e9, 1e9))
    rmax = Vector((-1e9, -1e9, -1e9))
    bmin = Vector((1e9, 1e9, 1e9))
    bmax = Vector((-1e9, -1e9, -1e9))
    for o in bpy.context.scene.objects:
        if o.type != "MESH":
            continue
        mw = o.matrix_world
        for v in o.data.vertices:
            p = mw @ v.co
            bmin.x = min(bmin.x, p.x); bmin.y = min(bmin.y, p.y); bmin.z = min(bmin.z, p.z)
            bmax.x = max(bmax.x, p.x); bmax.y = max(bmax.y, p.y); bmax.z = max(bmax.z, p.z)
            rx, ry, rz = -p.x, p.z, p.y
            rmin.x = min(rmin.x, rx); rmin.y = min(rmin.y, ry); rmin.z = min(rmin.z, rz)
            rmax.x = max(rmax.x, rx); rmax.y = max(rmax.y, ry); rmax.z = max(rmax.z, rz)

    bsize = bmax - bmin
    rsize = rmax - rmin
    rcenter = (rmin + rmax) * 0.5
    max_d = max(rsize.x, rsize.y, rsize.z)

    def to_godot_norm(bx, by, bz):
        rx, ry, rz = -bx, bz, by
        return [
            round((rx - rcenter.x) / max_d, 4),
            round((ry - rcenter.y) / max_d, 4),
            round((rz - rcenter.z) / max_d, 4),
        ]

    eng_u = to_godot_norm(0.0, thr_info["bar_y"], thr_info["bar_z_upper"])
    eng_l = to_godot_norm(0.0, thr_info["bar_y"], thr_info["bar_z_lower"])
    can_stbd = to_godot_norm(muzzle_stbd.x, muzzle_stbd.y, muzzle_stbd.z)  # Godot +X
    can_port = to_godot_norm(muzzle_port.x, muzzle_port.y, muzzle_port.z)  # Godot -X

    godot_coords = {
        "blender_size_m": [round(bsize.x, 3), round(bsize.y, 3), round(bsize.z, 3)],
        "godot_rot180_size_m": [round(rsize.x, 3), round(rsize.y, 3), round(rsize.z, 3)],
        "max_dim_m": round(max_d, 4),
        "eng_shape": "bar",
        "eng_z": eng_u[2],
        "eng_w": round(thr_info["bar_w"] / max_d, 4),
        "eng_h": round(thr_info["bar_h"] / max_d, 4),
        "engines": [[eng_u[0], eng_u[1]], [eng_l[0], eng_l[1]]],
        "cannons": [can_stbd, can_port],
    }
    stats["godot_coords"] = godot_coords

    print("=== EXACT NORMALIZED GODOT COORDINATES (rot_y = 180.0) ===")
    print(f"  Blender bounds: ({bmin.x:.3f}..{bmax.x:.3f}, {bmin.y:.3f}..{bmax.y:.3f}, {bmin.z:.3f}..{bmax.z:.3f}) -> size={godot_coords['blender_size_m']}")
    print(f"  max_dim = {godot_coords['max_dim_m']:.4f} m")
    print(f"  \"eng_z\": {godot_coords['eng_z']}, \"eng_w\": {godot_coords['eng_w']}, \"eng_h\": {godot_coords['eng_h']},")
    print(f"  \"engines\": {godot_coords['engines']},")
    print(f"  \"cannons\": {godot_coords['cannons']}")
    print("==========================================================")
    return stats


# ===========================================================================
# 5. 4-Panel 1600x900 Studio Verification Contact Sheet Renderer
#    Re-imports the exported GLB fresh into Blender 5.3 EEVEE (AgX)
# ===========================================================================

def _setup_studio(key_az=45.0):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 800
    scene.render.resolution_y = 426
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.25

    # Procedural Studio + Bespin Sky Reflection Dome so jet-black tinted canopy glass
    # catches authentic crisp sky/horizon highlights while backdrop remains dark & readable!
    world = bpy.data.worlds.new("CloudCarStudioWorld")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()

    n_out = nt.nodes.new("ShaderNodeOutputWorld")
    n_lp = nt.nodes.new("ShaderNodeLightPath")
    n_mix = nt.nodes.new("ShaderNodeMixShader")

    # Camera background: clean deep slate studio gradient
    n_bg_cam = nt.nodes.new("ShaderNodeBackground")
    n_bg_cam.inputs["Color"].default_value = (0.085, 0.098, 0.125, 1.0)
    n_bg_cam.inputs["Strength"].default_value = 0.90

    # Reflection / IBL environment: subtle Bespin-inspired sky dome (cool zenith + warm horizon)
    n_texc = nt.nodes.new("ShaderNodeTexCoord")
    n_sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    n_ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = n_ramp.color_ramp
    cr.elements[0].position = 0.0
    cr.elements[0].color = (0.14, 0.09, 0.06, 1.0)
    cr.elements[1].position = 0.50
    cr.elements[1].color = (0.52, 0.38, 0.26, 1.0)
    e2 = cr.elements.new(0.62)
    e2.color = (0.28, 0.36, 0.50, 1.0)
    e3 = cr.elements.new(0.95)
    e3.color = (0.12, 0.17, 0.28, 1.0)

    n_map = nt.nodes.new("ShaderNodeMapRange")
    n_map.inputs["From Min"].default_value = -1.0
    n_map.inputs["From Max"].default_value = 1.0
    n_map.inputs["To Min"].default_value = 0.0
    n_map.inputs["To Max"].default_value = 1.0

    n_bg_env = nt.nodes.new("ShaderNodeBackground")
    n_bg_env.inputs["Strength"].default_value = 1.35

    nt.links.new(n_texc.outputs["Generated"], n_sep.inputs["Vector"])
    nt.links.new(n_sep.outputs["Z"], n_map.inputs["Value"])
    nt.links.new(n_map.outputs["Result"], n_ramp.inputs["Fac"])
    nt.links.new(n_ramp.outputs["Color"], n_bg_env.inputs["Color"])

    nt.links.new(n_lp.outputs["Is Camera Ray"], n_mix.inputs["Fac"])
    nt.links.new(n_bg_env.outputs["Background"], n_mix.inputs[1])
    nt.links.new(n_bg_cam.outputs["Background"], n_mix.inputs[2])
    nt.links.new(n_mix.outputs["Shader"], n_out.inputs["Surface"])

    def add_area(name, loc, target, energy, size_x, size_y, col):
        ldata = bpy.data.lights.new(name, type="AREA")
        ldata.shape = "RECTANGLE"
        ldata.size = size_x
        ldata.size_y = size_y
        ldata.energy = energy
        ldata.color = col
        lobj = bpy.data.objects.new(name, ldata)
        lobj.location = Vector(loc)
        lobj.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        bpy.context.collection.objects.link(lobj)

    az = math.radians(key_az)
    tgt = (0.0, -1.2, 0.5)
    add_area(
        "KeySoftbox",
        (math.cos(az + 0.52) * 14.0, math.sin(az + 0.52) * 14.0 - 1.2, 10.5),
        tgt, 5400.0, 8.5, 8.5, (1.00, 0.96, 0.90),
    )
    add_area(
        "FillSoftbox",
        (math.cos(az - 1.32) * 13.0, math.sin(az - 1.32) * 13.0 - 1.2, 5.8),
        tgt, 2200.0, 9.5, 6.5, (0.76, 0.86, 1.00),
    )
    add_area(
        "RimSoftbox",
        (math.cos(az + 2.68) * 13.0, math.sin(az + 2.68) * 13.0 - 1.2, 8.2),
        tgt, 3600.0, 8.0, 5.5, (0.95, 0.97, 1.00),
    )
    add_area(
        "BespinUnderBounce",
        (math.cos(az + 0.15) * 10.0, math.sin(az + 0.15) * 10.0 - 1.2, -5.5),
        tgt, 1350.0, 12.0, 10.0, (1.00, 0.72, 0.52),
    )


def _render_single_view(glb_path, out_png, cam_pos, target, lens=46.0, ortho_scale=None, res=(800, 426)):
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=glb_path)
    dv = (Vector(cam_pos) - Vector(target)).normalized()
    az_deg = math.degrees(math.atan2(dv.y, dv.x))
    _setup_studio(key_az=az_deg)

    scene = bpy.context.scene
    scene.render.resolution_x = res[0]
    scene.render.resolution_y = res[1]

    cam_d = bpy.data.cameras.new("StudioCam")
    cam_d.clip_start = 0.05
    cam_d.clip_end = 200.0
    if ortho_scale is not None:
        cam_d.type = "ORTHO"
        cam_d.ortho_scale = ortho_scale
    else:
        cam_d.type = "PERSP"
        cam_d.lens = lens
    cam_o = bpy.data.objects.new("StudioCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o
    cam_o.location = Vector(cam_pos)
    if abs(dv.z) > 0.99:
        # Top-down ortho: orient nose (-Y) toward TOP of image!
        cam_o.rotation_euler = Euler((0.0, 0.0, math.pi), "XYZ")
    else:
        cam_o.rotation_euler = (Vector(target) - Vector(cam_pos)).to_track_quat("-Z", "Y").to_euler()

    scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)


def render_contact_sheet(repo_root, sheet_out, stats, tmp_dir):
    os.makedirs(tmp_dir, exist_ok=True)
    os.makedirs(os.path.dirname(sheet_out), exist_ok=True)
    glb_path = os.path.join(repo_root, "assets", "fotg", "cloud_car.glb")

    # Panel 1: Front-3/4 Hero (Exact Battlefront 2015 ILM Hero Render Angle!)
    p1 = os.path.join(tmp_dir, "panel_01_hero.png")
    _render_single_view(
        glb_path, p1,
        cam_pos=(8.0, -13.2, 6.2),
        target=(0.0, -1.45, 0.42),
        lens=48.0, res=(800, 426),
    )

    # Panel 2: Rear-3/4 Stern & Ion Thrusters (Sleek stern spoiler cowls + twin ion core!)
    p2 = os.path.join(tmp_dir, "panel_02_rear.png")
    _render_single_view(
        glb_path, p2,
        cam_pos=(-6.2, 10.4, 3.4),
        target=(0.0, -0.55, 0.48),
        lens=48.0, res=(800, 426),
    )

    # Panel 3: Close-up on Black-Tinted Canopy + 4-Slot Scoop + Central Nacelle + Laser Gun Bay
    p3 = os.path.join(tmp_dir, "panel_03_closeup.png")
    _render_single_view(
        glb_path, p3,
        cam_pos=(6.5, -8.5, 4.1),
        target=(1.58, -0.78, 0.72),
        lens=44.0, res=(800, 426),
    )

    # Panel 4: Multi-Ortho Silhouette Check (Side Profile + Front Ortho + Top Ortho!)
    p4_side = os.path.join(tmp_dir, "panel_04a_side_ortho.png")
    _render_single_view(
        glb_path, p4_side,
        cam_pos=(16.0, -1.35, 0.62),
        target=(0.0, -1.35, 0.62),
        ortho_scale=8.4, res=(400, 213),
    )
    p4_front = os.path.join(tmp_dir, "panel_04b_front_ortho.png")
    _render_single_view(
        glb_path, p4_front,
        cam_pos=(0.0, -16.0, 0.62),
        target=(0.0, 0.0, 0.62),
        ortho_scale=8.9, res=(400, 213),
    )
    p4_top = os.path.join(tmp_dir, "panel_04c_top_ortho.png")
    _render_single_view(
        glb_path, p4_top,
        cam_pos=(0.0, -1.35, 16.0),
        target=(0.0, -1.35, 0.0),
        ortho_scale=9.1, res=(400, 426),
    )

    # Assemble 1600x900 2x2 studio contact sheet (800x426 tiles + 48px header = 1600x900)
    tile_w, tile_h = 800, 426
    hdr_h = 48
    sheet = Image.new("RGB", (1600, 900), (10, 12, 18))
    draw = ImageDraw.Draw(sheet)
    try:
        font_hdr = ImageFont.truetype("arial.ttf", 20)
        font_lbl = ImageFont.truetype("arial.ttf", 14)
    except Exception:
        font_hdr = ImageFont.load_default()
        font_lbl = ImageFont.load_default()

    gc = stats.get("godot_coords", {})
    sz = gc.get("blender_size_m", [0, 0, 0])
    hdr_txt = (
        f"OMEGA SQUADRONS v0.24.9 XHIGH -- STORM IV TWIN-POD CLOUD CAR | "
        f"{stats.get('tris', 0):,} tris | {stats.get('size_mb', 0):.2f} MB | "
        f"{sz[0]:.2f}m x {sz[1]:.2f}m x {sz[2]:.2f}m | OPAQUE OBSIDIAN GLASS"
    )
    draw.rectangle([0, 0, 1600, hdr_h], fill=(16, 20, 28))
    draw.text((16, 13), hdr_txt, fill=(242, 234, 224), font=font_hdr)

    # Stitch Panel 4 multi-ortho silhouette panel
    im4 = Image.new("RGB", (tile_w, tile_h), (14, 16, 22))
    im4_s = Image.open(p4_side).convert("RGB").resize((400, 213), Image.LANCZOS)
    im4_f = Image.open(p4_front).convert("RGB").resize((400, 213), Image.LANCZOS)
    im4_t = Image.open(p4_top).convert("RGB").resize((400, 426), Image.LANCZOS)
    im4.paste(im4_s, (0, 0))
    im4.paste(im4_f, (0, 213))
    im4.paste(im4_t, (400, 0))
    p4_comb = os.path.join(tmp_dir, "panel_04_ortho.png")
    im4.save(p4_comb, format="PNG")

    panel_entries = [
        ("1. FRONT 3/4 HERO -- Battlefront/CAD Silhouette, Bronze Nose & Obsidian Canopy", p1),
        ("2. REAR 3/4 STERN -- Sleek Dorsal Spoiler Cowls & Precision Twin-Bar Ion Chamber", p2),
        ("3. MACRO CLOSE-UP -- Jet-Black Tinted Glass, 4-Slot Scoop, Fin Pack & Laser Bay", p3),
        ("4. SILHOUETTE ORTHOS -- Side (Top-L) / Front (Bot-L) / Top-Down (Right)", p4_comb),
    ]

    for idx, (lbl, png_p) in enumerate(panel_entries):
        r = idx // 2
        c = idx % 2
        im = Image.open(png_p).convert("RGB").resize((tile_w, tile_h), Image.LANCZOS)
        x0 = c * tile_w
        y0 = hdr_h + r * tile_h
        sheet.paste(im, (x0, y0))
        draw.rectangle([x0, y0, x0 + tile_w, y0 + 26], fill=(14, 17, 24))
        draw.text((x0 + 10, y0 + 5), lbl, fill=(240, 236, 228), font=font_lbl)
        if idx == 3:
            draw.line([(x0 + 400, y0 + 26), (x0 + 400, y0 + tile_h)], fill=(70, 82, 102), width=2)
            draw.line([(x0, y0 + 213), (x0 + 400, y0 + 213)], fill=(70, 82, 102), width=2)
        draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + tile_h - 1], outline=(62, 72, 90), width=2)

    sheet.save(sheet_out, format="PNG", optimize=True)
    print(f"RENDERED 4-PANEL STUDIO CONTACT SHEET: {sheet_out} ({sheet.width}x{sheet.height})")


def main():
    repo_root, sheet_out, skip_render = parse_args()
    tmp_dir = os.path.join(repo_root, "tools", "_tmp_cloud_car_v0249")
    os.makedirs(tmp_dir, exist_ok=True)

    stats = build_cloud_car(repo_root, tmp_dir)

    if not skip_render:
        render_contact_sheet(
            repo_root, sheet_out, stats, os.path.join(tmp_dir, "renders")
        )

    summary_json = os.path.splitext(sheet_out)[0] + "_stats.json"
    os.makedirs(os.path.dirname(summary_json), exist_ok=True)
    with open(summary_json, "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)

    if os.path.isdir(tmp_dir):
        shutil.rmtree(tmp_dir, ignore_errors=True)
    print("CLOUD_CAR_EXTERIOR_V0249_OK")


if __name__ == "__main__":
    main()
