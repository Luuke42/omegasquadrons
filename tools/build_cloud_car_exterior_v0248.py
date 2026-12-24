#!/usr/bin/env python3
"""
Build the Film-Reference AAA Storm IV Twin-Pod Cloud Car Exterior for Omega Squadrons
in Blender 5.3.1 (Star Wars Episode V: The Empire Strikes Back / Battlefront 2015 ILM
Studio-Scale Hero Quality):

  - Output GLB:  assets/fotg/cloud_car.glb
  - Target size: ~8.0m span (X), ~7.38m length (Y), ~3.50m height (Z)
  - Orientation: Blender Z-up, Nose toward -Y, Stern toward +Y, Up +Z,
                 Port (Pilot) Pod at +X -> Godot -X after rot_y=180.0,
                 Starboard (Gunner) Pod at -X -> Godot +X after rot_y=180.0.
  - Budget:      ~30,000 - 52,000 tris, packed GLB <= 6.0 MB.
  - Materials:   Cloudcar_Hull (2K Albedo/Normal/ORM),
                 Cloudcar_Gunmetal (2K 3-band Charcoal-Bronze / Gunmetal / Steel+Seat),
                 Cloudcar_EmissiveGlow (Cyan-White Ion Bars + Bespin-Amber Cockpit Dash),
                 Cloudcar_CanopyGlass (Transparent smoky glossy BLEND glass).

Re-imports the exported GLB fresh into Blender 5.3 EEVEE (AgX), verifies exact Godot
normalized coordinates (eng_z, eng_w, eng_h, engines, cannons), and renders a 4-panel
1600x900 studio verification contact sheet.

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
    r"\scratch\v0248_cloud_car_ext_studio.png"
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
            ang = math.pi * 0.5 + rng.uniform(-0.18, 0.18)
        else:
            ang = rng.uniform(0.0, math.tau)
        length = rng.uniform(size * 0.015, size * 0.11)
        x1 = int(x0 + math.cos(ang) * length)
        y1 = int(y0 + math.sin(ang) * length)
        w = rng.randint(width_range[0], width_range[1] + 1)
        val = int(rng.uniform(110, 255) * alpha_val)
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
    2048x2048 Film-Reference Battlefront/ILM Storm IV Hull PBR Maps (Albedo, Normal, ORM):
    Parametric pod UV layout (Blender UV: u in [0,1] circumferential, v in [0,1] nose->stern):
      - u = 0.00 / 1.00 : Ventral keel bottom
      - u = 0.25        : Outboard flank equator (bumper seam groove)
      - u = 0.355       : Outboard dorsal laser gun bay shoulder!
      - u = 0.50        : Dorsal top spine
      - u = 0.75        : Inboard flank equator (facing central engine nacelle)
      - v in [0.00, 0.145]: Weathered dark bronze-umber nosecone cap!
      - v in [0.145, 1.00]: Weathered Bespin burnt terracotta-orange / copper lacquer
                            with authentic gore seams, transverse bulkhead rings, rivets,
                            exposed bare metal primer edge chipping, atmospheric streaks,
                            and dark carbon-soot blaster scorch trailing aft of gun bay!
    Secondary painted parts (turret, canopy struts, spar, engine housing, aft cowl) map
    cleanly into the weathered panel patch u in [0.46, 0.94], v in [0.48, 0.94] so they
    inherit crisp weathered orange lacquer, seams & rivets with zero nose/soot artifacts!
    """
    u_lin = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    v_lin = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    # Image row 0 = Blender v=1.0 (stern), row size-1 = Blender v=0.0 (nose tip)
    vv, uu = np.meshgrid(1.0 - v_lin, u_lin, indexing="ij")

    fbm_macro = _fbm_tileable(size, 6, 5, seed=107)
    fbm_mid = _fbm_tileable(size, 20, 4, seed=223)
    fbm_fine = _fbm_tileable(size, 64, 3, seed=337)
    streak_v = _aniso_noise(size, period_x=64, period_y=8, seed=449)
    streak_fine = _aniso_noise(size, period_x=140, period_y=14, seed=557)
    scratches = _draw_scratches(size, 360, seed=613, width_range=(1, 2), alpha_val=0.9, vertical_bias=0.55)
    scratches_fine = _draw_scratches(size, 520, seed=677, width_range=(1, 1), alpha_val=0.6, vertical_bias=0.65)

    # ---- Panel Grid (Authentic Ref 6 sleek gore seams + transverse bulkhead rings) ----
    v_seams = [0.145, 0.245, 0.415, 0.595, 0.775, 0.890]
    u_seams = [0.16, 0.25, 0.37, 0.50, 0.63, 0.75, 0.84]

    # Per-panel tonal ID for subtle authentic ILM panel-to-panel color/roughness shift
    v_idx = np.zeros_like(vv, dtype=np.int64)
    for vs in v_seams:
        v_idx += (vv > vs).astype(np.int64)
    u_idx = np.zeros_like(uu, dtype=np.int64)
    for us in u_seams:
        u_idx += (uu > us).astype(np.int64)
    panel_hash = _hash2(u_idx, v_idx, seed=733)
    panel_hash2 = _hash2(u_idx + 17, v_idx + 29, seed=769)

    seam_mask = np.zeros_like(uu, dtype=np.float32)
    seam_edge = np.zeros_like(uu, dtype=np.float32)

    for vs in v_seams:
        # Nosecone cap seam (0.145) is deeper and crisper; regular seams are sharp thin hairlines
        is_nose_seam = abs(vs - 0.145) < 0.005
        hw = 0.0020 if is_nose_seam else 0.00105
        d = np.abs(vv - vs)
        s = np.clip(1.0 - d / hw, 0.0, 1.0)
        e = np.clip(1.0 - np.abs(d - hw * 2.0) / (hw * 2.8), 0.0, 1.0)
        seam_mask = np.maximum(seam_mask, s)
        seam_edge = np.maximum(seam_edge, e * (1.25 if is_nose_seam else 0.65))

    # Gate longitudinal seams smoothly OFF on the nose cap (v < 0.146) AND near stern pole (v > 0.89)!
    stern_gate = 1.0 - _smoothstep(0.875, 0.905, vv)
    for us in u_seams:
        is_eq = (abs(us - 0.25) < 0.005) or (abs(us - 0.75) < 0.005)
        hw = 0.0016 if is_eq else 0.00095
        d = np.minimum(np.abs(uu - us), 1.0 - np.abs(uu - us))
        v_gate = _smoothstep(0.143, 0.153, vv) * (1.0 if is_eq else stern_gate)
        s = np.clip(1.0 - d / hw, 0.0, 1.0) * v_gate
        e = np.clip(1.0 - np.abs(d - hw * 2.0) / (hw * 2.6), 0.0, 1.0) * v_gate
        seam_mask = np.maximum(seam_mask, s)
        seam_edge = np.maximum(seam_edge, e * (0.95 if is_eq else 0.55))

    # Subtle recessed maintenance hatch outlines (avoiding clean secondary UV patch!)
    hatch_boxes = [
        (0.41, 0.48, 0.44, 0.56),
        (0.78, 0.86, 0.62, 0.74),
        (0.17, 0.23, 0.62, 0.74),
    ]
    for (u0, u1, v0, v1) in hatch_boxes:
        in_u = (uu >= u0) & (uu <= u1)
        in_v = (vv >= v0) & (vv <= v1)
        du = np.minimum(np.abs(uu - u0), np.abs(uu - u1))
        dv = np.minimum(np.abs(vv - v0), np.abs(vv - v1))
        edge_u = np.clip(1.0 - du / 0.0010, 0.0, 1.0) * in_v
        edge_v = np.clip(1.0 - dv / 0.0010, 0.0, 1.0) * in_u
        seam_mask = np.maximum(seam_mask, np.maximum(edge_u, edge_v) * 0.82)

    # Subtle tiny countersunk micro-rivet dimples flanking seams (NOT oversized beads!)
    rivet_mask = np.zeros_like(uu, dtype=np.float32)
    riv_freq_u = 160.0
    riv_freq_v = 140.0
    ru_cell = (uu * riv_freq_u) % 1.0 - 0.5
    rv_cell = (vv * riv_freq_v) % 1.0 - 0.5
    riv_gate = _smoothstep(0.155, 0.175, vv) * (1.0 - _smoothstep(0.86, 0.89, vv))
    for vs in v_seams:
        for sgn in (-1.0, 1.0):
            dv = (vv - (vs + sgn * 0.0048)) * riv_freq_v
            r2 = ru_cell * ru_cell + dv * dv
            rivet_mask = np.maximum(rivet_mask, np.clip(1.0 - r2 / 0.022, 0.0, 1.0) * riv_gate)
    for us in u_seams:
        for sgn in (-1.0, 1.0):
            du = (uu - (us + sgn * 0.0048)) * riv_freq_u
            r2 = du * du + rv_cell * rv_cell
            rivet_mask = np.maximum(rivet_mask, np.clip(1.0 - r2 / 0.022, 0.0, 1.0) * riv_gate)

    # ---- Base Paint Color: Dusty Weathered Battlefront Bespin Burnt Copper-Terracotta (Ref 6!) ----
    # High-frequency micro-mottling + broad oxidized copper wear calibrated for Bespin Sunset LUT
    base_r = 0.595 + (panel_hash - 0.5) * 0.085 + (fbm_macro - 0.5) * 0.145 + (fbm_mid - 0.5) * 0.085 + (streak_v - 0.5) * 0.072
    base_g = 0.278 + (panel_hash - 0.5) * 0.044 + (fbm_macro - 0.5) * 0.072 + (fbm_mid - 0.5) * 0.042 + (streak_v - 0.5) * 0.036
    base_b = 0.148 + (panel_hash2 - 0.5) * 0.024 + (fbm_macro - 0.5) * 0.036 + (fbm_mid - 0.5) * 0.022 + (streak_v - 0.5) * 0.020

    # Authentic patchy Battlefront sunlit copper/ochre mottling on upper hull
    dorsal_lift = np.exp(-((uu - 0.50) / 0.26) ** 2) * (0.40 + 0.60 * fbm_mid)
    base_r += dorsal_lift * 0.058
    base_g += dorsal_lift * 0.032
    base_b += dorsal_lift * 0.018

    # Organic weathered Bespin oxidation scuffs & dusty atmospheric streaking (Ref 6 patina)
    chalk = _smoothstep(0.52, 0.85, fbm_mid * 0.55 + streak_v * 0.45) * 0.34
    base_r = base_r * (1.0 - chalk) + 0.76 * chalk
    base_g = base_g * (1.0 - chalk) + 0.54 * chalk
    base_b = base_b * (1.0 - chalk) + 0.40 * chalk

    # Subtle oil/grime weathering mottles (dark warm burnt-umber smudges like Battlefront!)
    oil_smudge = _smoothstep(0.62, 0.88, (1.0 - fbm_macro) * 0.55 + streak_fine * 0.45) * 0.30
    base_r *= (1.0 - oil_smudge * 0.42)
    base_g *= (1.0 - oil_smudge * 0.48)
    base_b *= (1.0 - oil_smudge * 0.52)

    # Subtle darker warm burnt-sienna under-hull grime shading
    belly_grime = (1.0 - np.sin(np.clip(uu, 0.0, 1.0) * math.pi)) * 0.22 * (0.6 + 0.4 * fbm_macro)
    base_r *= (1.0 - belly_grime * 0.45)
    base_g *= (1.0 - belly_grime * 0.50)
    base_b *= (1.0 - belly_grime * 0.52)

    # Dark weathered bronze-umber nosecone cap (v < 0.145, exact Ref 6!)
    nose_mask = 1.0 - _smoothstep(0.143, 0.147, vv)
    nose_var = (fbm_mid - 0.5) * 0.055 + (streak_v - 0.5) * 0.030
    nose_r = 0.315 + nose_var
    nose_g = 0.138 + nose_var * 0.52
    nose_b = 0.072 + nose_var * 0.32
    base_r = base_r * (1.0 - nose_mask) + nose_r * nose_mask
    base_g = base_g * (1.0 - nose_mask) + nose_g * nose_mask
    base_b = base_b * (1.0 - nose_mask) + nose_b * nose_mask

    # Subtle equatorial dark-bronze wear accent hugging u=0.25 and u=0.75
    eq_d = np.minimum(
        np.minimum(np.abs(uu - 0.25), 1.0 - np.abs(uu - 0.25)),
        np.minimum(np.abs(uu - 0.75), 1.0 - np.abs(uu - 0.75)),
    )
    eq_band = (1.0 - _smoothstep(0.008, 0.014, eq_d)) * _smoothstep(0.140, 0.152, vv)
    base_r = base_r * (1.0 - eq_band * 0.38) + 0.30 * eq_band * 0.38
    base_g = base_g * (1.0 - eq_band * 0.42) + 0.13 * eq_band * 0.42
    base_b = base_b * (1.0 - eq_band * 0.44) + 0.07 * eq_band * 0.44

    # ---- SPARSE, ORGANIC Chipped Bare Metal Edge Flecks (NO continuous silver borders!) ----
    chip_noise = fbm_fine * 0.52 + fbm_mid * 0.32 + fbm_macro * 0.16
    # High threshold so chips only pop out organically at irregular wear spots along seams!
    edge_chips = _smoothstep(0.76, 0.88, seam_edge * 0.48 + chip_noise * 0.65) * (seam_edge > 0.12)
    nose_tip_chips = _smoothstep(0.74, 0.88, (1.0 - _smoothstep(0.0, 0.045, vv)) * 0.48 + chip_noise * 0.62)
    scratch_chips = np.clip(scratches * 0.55 + scratches_fine * 0.28, 0.0, 1.0) * _smoothstep(0.58, 0.82, chip_noise)
    chip_mask = np.clip(edge_chips * 0.68 + nose_tip_chips * 0.35 + scratch_chips * 0.48, 0.0, 0.85)

    # Exposed weathered brushed-aluminum/steel primer flecks (muted realistic metallic grey, not pure white)
    metal_r = 0.54 + (fbm_fine - 0.5) * 0.08
    metal_g = 0.51 + (fbm_fine - 0.5) * 0.08
    metal_b = 0.48 + (fbm_fine - 0.5) * 0.08
    base_r = base_r * (1.0 - chip_mask) + metal_r * chip_mask
    base_g = base_g * (1.0 - chip_mask) + metal_g * chip_mask
    base_b = base_b * (1.0 - chip_mask) + metal_b * chip_mask

    # ---- Carbon Blaster Soot Scorch Plume + Smooth Anti-Aliased Gun Bay Recess Shadow (Ref 6!) ----
    u_gun = 0.355
    v_gun = 0.275
    du_g = (uu - u_gun)
    dv_g = (vv - v_gun)
    # Smooth teardrop gun pocket interior darkening (eliminates ANY quad-edge zig-zag!)
    dv_bay = np.where(dv_g >= 0.0, dv_g / 0.062, dv_g / 0.052)
    du_bay_w = 0.025 * (1.0 - 0.24 * np.clip(dv_bay, 0.0, 1.0))
    r_bay_uv = np.sqrt((du_g / np.maximum(1e-4, du_bay_w)) ** 2 + dv_bay ** 2)
    bay_dark_mask = 1.0 - _smoothstep(0.72, 1.00, r_bay_uv)

    # Feathered carbon-soot blast plume fanning smoothly aft from the gun bay
    dv_scaled = np.where(dv_g >= 0.0, dv_g / 0.145, dv_g / 0.044)
    du_width = 0.024 + np.clip(dv_g, 0.0, 0.18) * 0.16
    du_scaled = (du_g - np.clip(dv_g, 0.0, 0.18) * 0.045) / du_width
    soot_core = np.exp(-(du_scaled ** 2 + dv_scaled ** 2))
    soot_wisps = soot_core * (0.62 + 0.55 * streak_v * (0.55 + 0.45 * fbm_mid))
    soot_mask = np.clip(np.maximum(soot_wisps * 1.15, bay_dark_mask * 0.98), 0.0, 0.98)

    base_r = base_r * (1.0 - soot_mask) + 0.024 * soot_mask
    base_g = base_g * (1.0 - soot_mask) + 0.022 * soot_mask
    base_b = base_b * (1.0 - soot_mask) + 0.022 * soot_mask

    # ---- Dark Oil/Grime inside Recessed Hairline Panel Seams & Micro-Rivets ----
    grime_seam = np.clip(seam_mask * 0.88 + rivet_mask * 0.32, 0.0, 0.92)
    grime_bleed = np.zeros_like(uu, dtype=np.float32)
    for vs in v_seams:
        dv_aft = vv - vs
        bleed = np.where((dv_aft > 0.0) & (dv_aft < 0.040), np.exp(-dv_aft / 0.014), 0.0)
        grime_bleed = np.maximum(grime_bleed, bleed * _smoothstep(0.50, 0.82, streak_fine))
    grime_tot = np.clip(grime_seam + grime_bleed * 0.18, 0.0, 0.92)

    base_r = base_r * (1.0 - grime_tot) + 0.042 * grime_tot
    base_g = base_g * (1.0 - grime_tot) + 0.022 * grime_tot
    base_b = base_b * (1.0 - grime_tot) + 0.014 * grime_tot

    alb = np.clip(np.stack((base_r, base_g, base_b), axis=-1), 0.0, 1.0)

    # ---- Height -> Normal Map (razor-sharp panel grooves, subtle micro-rivets, fine grain) ----
    height = (
        0.55
        + (fbm_fine - 0.5) * 0.032
        + (streak_fine - 0.5) * 0.020
        + (panel_hash - 0.5) * 0.018
        - seam_mask * 0.34
        - rivet_mask * 0.09
        - chip_mask * 0.045
        - scratches * 0.035
    )
    nrm = _height_to_normal(height, strength=3.8)

    # ---- ORM Map: R=AO, G=Roughness, B=Metallic ----
    ao = np.clip(1.0 - seam_mask * 0.65 - rivet_mask * 0.22 - grime_bleed * 0.12 - soot_mask * 0.28, 0.25, 1.0)
    # Rich Battlefront dusty weathered copper paint (roughness 0.48..0.66), bare chips 0.28, soot 0.88
    rough = (
        0.52
        + (panel_hash2 - 0.5) * 0.08
        + (fbm_mid - 0.5) * 0.12
        + chalk * 0.18
        + grime_bleed * 0.14
    )
    rough = rough * (1.0 - chip_mask) + 0.28 * chip_mask
    rough = rough * (1.0 - soot_mask) + 0.88 * soot_mask
    rough = rough * (1.0 - seam_mask) + 0.84 * seam_mask
    rough = np.clip(rough, 0.24, 0.95)

    # Matte weathered copper-oxide hull (~0.18), dark bronze nose (~0.30), bare steel flecks (~0.86)
    metal = np.full_like(uu, 0.18, dtype=np.float32) + nose_mask * 0.12 + eq_band * 0.10
    metal = metal * (1.0 - chip_mask) + 0.86 * chip_mask
    metal = metal * (1.0 - soot_mask * 0.88) * (1.0 - seam_mask * 0.72)
    metal = np.clip(metal, 0.04, 0.92)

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
    2048x2048 3-Band Material Atlas for Cloudcar_Gunmetal (Albedo, Normal, ORM):
      - Band 0 (v in [0.00, 0.38]): Weathered dark charcoal-bronze turret armor collar
      - Band 1 (v in [0.38, 0.76]): Dark machined brushed gunmetal (cooling fins, gun bays,
                                    laser barrels, hydraulic pipes, thruster shroud, tub)
      - Band 2a (v in [0.76, 1.00], u in [0.00, 0.50]): Bright brushed steel (intake louvers)
      - Band 2b (v in [0.76, 1.00], u in [0.50, 1.00]): Dark slate waffle-grid cockpit seat
    """
    u_lin = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    v_lin = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    vv, uu = np.meshgrid(1.0 - v_lin, u_lin, indexing="ij")

    fbm1 = _fbm_tileable(size, 10, 4, seed=811)
    fbm2 = _fbm_tileable(size, 32, 3, seed=857)
    brush_h = _aniso_noise(size, period_x=18, period_y=120, seed=907)
    scratches = _draw_scratches(size, 280, seed=941, width_range=(1, 2), alpha_val=0.8)

    # Initialize arrays
    r = np.zeros_like(uu, dtype=np.float32)
    g = np.zeros_like(uu, dtype=np.float32)
    b = np.zeros_like(uu, dtype=np.float32)
    rough = np.zeros_like(uu, dtype=np.float32)
    metal = np.zeros_like(uu, dtype=np.float32)
    ao = np.ones_like(uu, dtype=np.float32)
    height = np.full_like(uu, 0.5, dtype=np.float32)

    # ---- Band 0: Weathered Dark Charcoal-Bronze Collar (v < 0.38) ----
    m0 = (vv < 0.38).astype(np.float32)
    col_seam = np.clip(1.0 - np.abs(((uu * 4.0) % 1.0) - 0.5) / 0.006, 0.0, 1.0) * 0.45
    col_chip = _smoothstep(0.76, 0.90, fbm2 * 0.6 + scratches * 0.45) * 0.32
    r0 = (0.215 + (fbm1 - 0.5) * 0.048 + (brush_h - 0.5) * 0.022) * (1.0 - col_chip) + 0.48 * col_chip
    g0 = (0.172 + (fbm1 - 0.5) * 0.036 + (brush_h - 0.5) * 0.018) * (1.0 - col_chip) + 0.44 * col_chip
    b0 = (0.148 + (fbm1 - 0.5) * 0.030 + (brush_h - 0.5) * 0.016) * (1.0 - col_chip) + 0.40 * col_chip
    r0 *= (1.0 - col_seam * 0.50)
    g0 *= (1.0 - col_seam * 0.50)
    b0 *= (1.0 - col_seam * 0.50)
    rough0 = np.clip(0.45 + (fbm1 - 0.5) * 0.12 - col_chip * 0.16 + col_seam * 0.22, 0.24, 0.82)
    metal0 = np.clip(0.58 + col_chip * 0.28 - col_seam * 0.25, 0.22, 0.90)
    ao0 = np.clip(1.0 - col_seam * 0.45, 0.45, 1.0)
    h0 = 0.52 + (fbm2 - 0.5) * 0.035 + (brush_h - 0.5) * 0.022 - col_seam * 0.18 - scratches * 0.035

    # ---- Band 1: Dark Machined Brushed Gunmetal (0.38 <= v < 0.76) ----
    m1 = ((vv >= 0.38) & (vv < 0.76)).astype(np.float32)
    gm_ribs = np.sin(vv * math.tau * 36.0) * 0.5 + 0.5
    gm_wear = _smoothstep(0.72, 0.88, fbm2 * 0.55 + scratches * 0.50) * 0.42
    r1 = (0.135 + (brush_h - 0.5) * 0.042 + (fbm1 - 0.5) * 0.032) * (1.0 - gm_wear) + 0.42 * gm_wear
    g1 = (0.142 + (brush_h - 0.5) * 0.042 + (fbm1 - 0.5) * 0.032) * (1.0 - gm_wear) + 0.43 * gm_wear
    b1 = (0.155 + (brush_h - 0.5) * 0.042 + (fbm1 - 0.5) * 0.032) * (1.0 - gm_wear) + 0.45 * gm_wear
    rough1 = np.clip(0.32 + (fbm1 - 0.5) * 0.11 + (1.0 - brush_h) * 0.06 - gm_wear * 0.10, 0.20, 0.60)
    metal1 = np.clip(0.85 + gm_wear * 0.08 - (1.0 - fbm1) * 0.08, 0.68, 0.95)
    ao1 = np.clip(0.88 + 0.12 * gm_ribs, 0.65, 1.0)
    h1 = 0.50 + (brush_h - 0.5) * 0.055 + (fbm2 - 0.5) * 0.035 + gm_ribs * 0.025 - scratches * 0.04

    # ---- Band 2a: Bright Brushed Satin Steel for Curved Intake Louvers (v >= 0.76, u < 0.5) ----
    m2a = ((vv >= 0.76) & (uu < 0.50)).astype(np.float32)
    r2a = 0.64 + (brush_h - 0.5) * 0.12 + (fbm2 - 0.5) * 0.05
    g2a = 0.66 + (brush_h - 0.5) * 0.12 + (fbm2 - 0.5) * 0.05
    b2a = 0.70 + (brush_h - 0.5) * 0.12 + (fbm2 - 0.5) * 0.05
    rough2a = np.clip(0.22 + (fbm1 - 0.5) * 0.08 + (1.0 - brush_h) * 0.05, 0.14, 0.40)
    metal2a = np.full_like(uu, 0.92, dtype=np.float32)
    ao2a = np.full_like(uu, 0.98, dtype=np.float32)
    h2a = 0.52 + (brush_h - 0.5) * 0.06

    # ---- Band 2b: Dark Slate-Grey Waffle-Grid Cockpit Seat Padding (v >= 0.76, u >= 0.5) ----
    m2b = ((vv >= 0.76) & (uu >= 0.50)).astype(np.float32)
    wu = np.abs(((uu * 36.0) % 1.0) - 0.5) * 2.0
    wv = np.abs(((vv * 36.0) % 1.0) - 0.5) * 2.0
    waffle_groove = np.maximum(_smoothstep(0.76, 0.92, wu), _smoothstep(0.76, 0.92, wv))
    waffle_puff = (1.0 - waffle_groove) * (1.0 - 0.22 * (wu * wu + wv * wv))
    r2b = (0.19 + (fbm2 - 0.5) * 0.03) * (1.0 - waffle_groove * 0.48)
    g2b = (0.20 + (fbm2 - 0.5) * 0.03) * (1.0 - waffle_groove * 0.48)
    b2b = (0.22 + (fbm2 - 0.5) * 0.03) * (1.0 - waffle_groove * 0.48)
    rough2b = np.clip(0.74 + waffle_groove * 0.14 + (fbm2 - 0.5) * 0.08, 0.58, 0.94)
    metal2b = np.full_like(uu, 0.08, dtype=np.float32)
    ao2b = np.clip(1.0 - waffle_groove * 0.55, 0.40, 1.0)
    h2b = 0.42 + waffle_puff * 0.24 - waffle_groove * 0.18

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


def gen_cloudcar_emissive_maps(tmp_dir, size=512):
    """
    512x512 2-Zone Emissive Atlas for Cloudcar_EmissiveGlow:
      - Left Half (u in [0.0, 0.5]): Glowing Cyan-White Ion Thruster Bar (hot white core,
        electric Bespin-cyan halo, subtle plasma ribbing).
      - Right Half (u in [0.5, 1.0]): Warm Bespin-Amber Cockpit Instrument Console dials &
        telemetry indicator bars (scaled ~0.48 relative intensity so emi_str=4.8 gives
        ~4.8 on ion bars and ~2.3 on cockpit gauges!).
    """
    u_lin = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    v_lin = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    vv, uu = np.meshgrid(1.0 - v_lin, u_lin, indexing="ij")

    emi = np.zeros((size, size, 3), dtype=np.float32)
    alb = np.full((size, size, 3), 0.05, dtype=np.float32)

    # Left half: Ion Thruster Bar (u_loc in [0, 1], v_loc in [0, 1])
    is_thr = uu < 0.5
    u_loc = np.clip(uu / 0.5, 0.0, 1.0)
    v_loc = vv
    # Hot horizontal center core + soft edge falloff + crisp vertical plasma stator ribs
    vy = np.abs(v_loc - 0.5) * 2.0
    vx = np.abs(u_loc - 0.5) * 2.0
    core_y = np.exp(-(vy / 0.52) ** 2)
    edge_x = 1.0 - 0.35 * (vx ** 4)
    ribs = 0.88 + 0.12 * np.sin(u_loc * math.tau * 18.0)
    hot = np.exp(-(vy / 0.26) ** 2) * edge_x
    thr_r = np.clip((0.10 * core_y + 0.82 * hot) * edge_x * ribs, 0.0, 1.0)
    thr_g = np.clip((0.86 * core_y + 0.22 * hot) * edge_x * ribs, 0.0, 1.0)
    thr_b = np.clip((1.00 * (0.40 + 0.60 * core_y)) * edge_x * ribs, 0.0, 1.0)

    emi[..., 0] = np.where(is_thr, thr_r, emi[..., 0])
    emi[..., 1] = np.where(is_thr, thr_g, emi[..., 1])
    emi[..., 2] = np.where(is_thr, thr_b, emi[..., 2])
    alb[..., 0] = np.where(is_thr, 0.35 + 0.65 * thr_r, alb[..., 0])
    alb[..., 1] = np.where(is_thr, 0.65 + 0.35 * thr_g, alb[..., 1])
    alb[..., 2] = np.where(is_thr, 0.82 + 0.18 * thr_b, alb[..., 2])

    # Right half: Cockpit Bespin-Amber Instrument Console (drawn crisply with PIL)
    dash_img = Image.new("RGB", (size // 2, size), (10, 11, 13))
    dr = ImageDraw.Draw(dash_img)
    hw = size // 2
    # Warm Bespin-amber MFD screens, horizon bars, & indicator LEDs
    amber_hi = (145, 92, 26)
    amber_mid = (118, 66, 16)
    cyan_ind = (42, 116, 135)
    red_ind = (135, 36, 22)
    # 3 main instrument displays across the dash width
    dr.rectangle([14, 150, 82, 310], fill=(22, 14, 8), outline=amber_mid, width=3)
    for row in range(6):
        y = 166 + row * 22
        w_bar = 22 + ((row * 17) % 36)
        dr.rectangle([22, y, 22 + w_bar, y + 11], fill=amber_hi if row != 2 else cyan_ind)
    # Center radar / attitude scope
    cx, cy = hw // 2, size // 2
    dr.ellipse([cx - 38, cy - 58, cx + 38, cy + 58], fill=(24, 15, 7), outline=amber_hi, width=3)
    dr.line([cx - 32, cy, cx + 32, cy], fill=amber_hi, width=2)
    dr.line([cx, cy - 48, cx, cy + 48], fill=amber_mid, width=2)
    dr.ellipse([cx - 16, cy - 22, cx + 16, cy + 22], outline=cyan_ind, width=2)
    # Right status panel
    dr.rectangle([hw - 82, 150, hw - 14, 310], fill=(22, 14, 8), outline=amber_mid, width=3)
    for row in range(5):
        y = 168 + row * 26
        col = red_ind if row == 0 else (cyan_ind if row == 3 else amber_hi)
        dr.rectangle([hw - 72, y, hw - 26, y + 14], fill=col)
    # Top & bottom glowing button strips
    for bx in range(18, hw - 24, 22):
        col = amber_hi if (bx // 22) % 3 != 0 else cyan_ind
        dr.rectangle([bx, 74, bx + 13, 108], fill=col)
        dr.rectangle([bx, 380, bx + 13, 418], fill=amber_mid)

    dash_arr = np.asarray(dash_img, dtype=np.float32) / 255.0
    emi[:, hw:, :] = dash_arr
    alb[:, hw:, :] = np.clip(0.06 + dash_arr * 0.85, 0.0, 1.0)

    p_alb = os.path.join(tmp_dir, "cloudcar_emissive_albedo.png")
    p_emi = os.path.join(tmp_dir, "cloudcar_emissive_emi.png")
    _save_rgb(alb, p_alb)
    _save_rgb(emi, p_emi)
    return p_alb, p_emi


# ===========================================================================
# 2. Blender 5.3 PBR Material Factory (glTF-compliant ORM + Glass BLEND)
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
    alpha=1.0,
    is_glass=False,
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

    if is_glass or alpha < 0.999:
        bsdf.inputs["Alpha"].default_value = alpha
        if hasattr(mat, "blend_method"):
            mat.blend_method = "BLEND"
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "BLENDED"
        mat.use_backface_culling = False

    return mat


# ===========================================================================
# 3. High-Detail Hard-Surface BMesh Geometry Helpers
# ===========================================================================

def _apply_zone_box_uv(faces, uv_layer, inv_xform, uv_scale=0.35, uv_rect=(0.48, 0.92, 0.48, 0.92)):
    """
    Project box UVs cleanly inside a dedicated sub-rectangle (u0, u1, v0, v1) of an atlas
    so secondary components stay strictly inside their material band (no seam bleeding!).
    """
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
            # Smooth triangle-wave fold inside [0.04, 0.96] so tiling stays inside rect
            tu = 0.04 + 0.92 * abs(((ru * 0.5 + 0.5) % 2.0) - 1.0)
            tv = 0.04 + 0.92 * abs(((rv * 0.5 + 0.5) % 2.0) - 1.0)
            lp[uv_layer].uv = (u0 + tu * du, v0 + tv * dv)


def add_beveled_box(
    bm, uv_layer, size_xyz, xform, mat_idx=0, bevel_w=0.012, segs=2,
    uv_scale=0.45, uv_rect=(0.48, 0.92, 0.48, 0.92),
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
    uv_rect=(0.48, 0.92, 0.48, 0.92),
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
    cap_bot=True, cap_top=True, uv_rect=(0.05, 0.95, 0.42, 0.72),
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
    bm, uv, p0, p1, wx, wy, mat_idx=0, bevel_w=0.008,
    uv_scale=0.65, uv_rect=(0.48, 0.92, 0.48, 0.92),
):
    xf, length = _align_z_matrix(p0, p1)
    if length < 1e-5:
        return []
    return add_beveled_box(
        bm, uv, (wx, wy, length),
        xf @ Matrix.Translation((0.0, 0.0, length * 0.5)),
        mat_idx=mat_idx, bevel_w=bevel_w, segs=1,
        uv_scale=uv_scale, uv_rect=uv_rect,
    )


def add_rect_quad(bm, uv, p0, p1, p2, p3, mat_idx, uv_rect=(0.02, 0.48, 0.04, 0.96)):
    u0, u1, v0, v1 = uv_rect
    vs = [bm.verts.new(Vector(p)) for p in (p0, p1, p2, p3)]
    f = bm.faces.new(vs)
    f.material_index = mat_idx
    f.smooth = False
    for lp, uvv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
        lp[uv].uv = uvv
    return f


def add_rounded_rect_ring_pts(hx, hz, r, segs_corner=4):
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
    uv_rect=(0.48, 0.92, 0.48, 0.92), smooth=True,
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
# 4. Storm IV Twin-Pod Cloud Car Parametric Hull & Sub-Assemblies
# ===========================================================================

# Material indices
MAT_HULL = 0
MAT_GUNMETAL = 1
MAT_EMISSIVE = 2
MAT_GLASS = 3

# Clean UV sub-rectangles for material atlases
# UV_HULL_CLEAN sits strictly inside a single clean weathered copper-terracotta panel cell
# (between u_seams 0.50..0.63 and v_seams 0.595..0.775) so struts, turret & engine housing
# have authentic Battlefront patina & scratches with ZERO stray seam stripes!
UV_HULL_CLEAN = (0.515, 0.615, 0.615, 0.760)
UV_HULL_BRONZE = (0.10, 0.90, 0.02, 0.12)      # Dark weathered bronze-umber nose/trim
UV_GM_COLLAR = (0.04, 0.96, 0.03, 0.34)        # Dark charcoal-bronze turret collar
UV_GM_DARK = (0.04, 0.96, 0.42, 0.72)          # Dark machined brushed gunmetal
UV_GM_STEEL = (0.04, 0.46, 0.80, 0.97)         # Bright brushed steel (front intake louvers)
UV_GM_SEAT = (0.54, 0.96, 0.80, 0.97)          # Dark slate waffle-grid cockpit seat
UV_EMI_THRUSTER = (0.02, 0.48, 0.03, 0.97)     # Glowing cyan-white ion thruster bar
UV_EMI_DASH = (0.52, 0.98, 0.03, 0.97)         # Warm Bespin-amber cockpit instrument console

# Master ship dimensions (meters, Blender Z-up, Nose=-Y, Stern=+Y, Port=+X, Stbd=-X)
X_POD = 2.64
RX_POD_MAX = 1.36
Y_POD_NOSE = -5.16
Y_POD_STERN = 2.24
L_POD = Y_POD_STERN - Y_POD_NOSE  # 7.40 m
T_PEAK = 0.775                    # Max beam at Y = +0.575 m


def pod_envelope(t):
    """
    Return (y, rx, rz_top, rz_bot, z_mid) at normalized station t in [0, 1].
    Matches the sleek elongated teardrop silhouette of Ref 6 & Ref 4!
    """
    t = max(0.0, min(1.0, t))
    y = Y_POD_NOSE + t * L_POD

    if t <= T_PEAK:
        u = t / T_PEAK
        # Sleek fuller aerodynamic rounded-nose ogive broadening gracefully toward aft-mid pod
        w_f = (1.0 - (1.0 - u) ** 1.92) ** 0.52
        ht_f = (1.0 - (1.0 - u) ** 1.72) ** 0.58
        hb_f = (1.0 - (1.0 - u) ** 1.82) ** 0.55
    else:
        u = (t - T_PEAK) / (1.0 - T_PEAK)
        e_f = math.sqrt(max(0.0, 1.0 - (u ** 2.08)))
        w_f = e_f
        ht_f = math.sqrt(max(0.0, 1.0 - (u ** 2.00)))
        hb_f = math.sqrt(max(0.0, 1.0 - (u ** 2.12)))

    rx = RX_POD_MAX * w_f
    rz_top = 0.94 * ht_f
    rz_bot = 0.98 * hb_f
    # Gentle aerodynamic nose droop along centerline
    z_mid = -0.14 * ((1.0 - min(1.0, t / 0.65)) ** 1.65) + 0.02 * max(0.0, (t - 0.70) / 0.30)
    return y, rx, rz_top, rz_bot, z_mid


def pod_surface_point(side, t, u_param):
    """
    Compute exact 3D point on the teardrop pod skin for `side` (+1=Port, -1=Starboard),
    longitudinal `t` in [0, 1], and mirrored circumferential `u_param` in [0, 1]:
      - u_param = 0.00 / 1.00 -> Ventral bottom (-Z)
      - u_param = 0.25        -> Outboard flank equator (side * +X)
      - u_param = 0.355       -> Outboard dorsal shoulder (~38 deg above equator = laser bay!)
      - u_param = 0.50        -> Dorsal crown (+Z)
      - u_param = 0.75        -> Inboard flank equator (-side * X)
    """
    y, rx, rz_top, rz_bot, z_mid = pod_envelope(t)
    # Angle measured CCW from bottom (-Z): 0 = bottom, pi/2 = outboard, pi = top, 3pi/2 = inboard
    ang = u_param * math.tau
    s_lat = math.sin(ang)       # +1 = outboard, -1 = inboard
    c_vert = -math.cos(ang)     # -1 = bottom, +1 = top

    # Slight superellipse fullness so flanks look crisp & engineered, plus subtle flat keel
    if c_vert >= 0.0:
        rz = rz_top
        # Subtle aerodynamic deck fullness
        dz = rz * (c_vert ** 0.94)
    else:
        rz = rz_bot
        # Smooth boat belly with subtle flattened ventral landing-skid keel pad
        av = abs(c_vert)
        keel_flat = 1.0 - 0.045 * (av ** 6) * (0.2 + 0.8 * math.sin(t * math.pi))
        dz = -rz * (av ** 0.92) * keel_flat

    # Mild superellipse shoulder fullness
    dx_local = side * rx * math.copysign(abs(s_lat) ** 0.94, s_lat)
    x = side * X_POD + dx_local
    z = z_mid + dz
    return Vector((x, y, z)), Vector((side * s_lat, 0.0, c_vert)).normalized()


def build_single_pod(bm, uv, side):
    """
    Build one complete Film-Reference Storm IV Pod (side = +1 Port/Pilot, -1 Starboard/Gunner):
      1. High-res sculpted teardrop hull loft (72 radial x 62 longitudinal rings) with:
         - Recessed nosecone bronze cap circumferential seam groove (t = 0.145)
         - Recessed equatorial hull crease + separate beveled 3D equatorial bumper flange rail
         - REAL sculpted 3D recessed outer-forward laser gun bay pocket + beveled rim + cannon!
      2. Curved aft rear spoiler/exhaust cowling visor + recessed dark rear radiator louvers
      3. Stepped dorsal cockpit turret fairing (hollow interior!) + iconic dark charcoal-bronze
         stepped wrap-around collar band
      4. Faceted 5-pane + roof skylight trapezoidal greenhouse canopy with solid beveled struts,
         4-slot roof intake louver scoop, and smoky transparent glass panes
      5. Detailed visible recessed cockpit tub (high-back waffle-grid seat + bolsters + headrest,
         stepped lit Bespin-amber instrument dash, role-specific Pilot/Gunner controls & antennas)
      6. Ventral landing-skid bay plates & dorsal maintenance/sensor fasteners
    Returns exact laser cannon muzzle world coordinate Vector.
    """
    xc = side * X_POD

    # ------------------------------------------------------------------
    # 1. High-Resolution Sculpted Teardrop Hull Loft
    # ------------------------------------------------------------------
    # Custom longitudinal t-stations with extra density at nose cap, nose seam, gun bay, & stern
    t_vals = [0.000, 0.006, 0.016, 0.032, 0.055, 0.082, 0.112, 0.136]
    # Crisp recessed circumferential groove right at t = 0.145 (dark bronze nosecone seam!)
    t_vals.extend([0.1425, 0.1450, 0.1475, 0.156, 0.175, 0.195])
    # Extra-dense smooth stations across the sculpted teardrop laser gun bay (t = 0.21 .. 0.35)
    for k in range(24):
        t_vals.append(0.208 + 0.148 * (k / 23.0))
    # Mid & aft pod stations (t = 0.38 .. 0.96)
    for k in range(24):
        t_vals.append(0.380 + 0.570 * (k / 23.0))
    t_vals.extend([0.968, 0.984, 0.994, 1.000])

    u_segs = 96
    u_vals = [i / float(u_segs) for i in range(u_segs)]

    # Laser gun bay parameters (outboard forward-dorsal shoulder, exact Ref 4 & Ref 6!)
    u_gun = 0.355
    t_gun = 0.275
    du_gun = 0.025
    dt_gun_fwd = 0.052
    dt_gun_aft = 0.062

    # Build grid of vertices with sculpted nose seam, equatorial groove, and 3D recessed gun bay!
    rings = []
    bay_depth_grid = []
    for ti, t in enumerate(t_vals):
        # Nosecone seam groove inset right at t = 0.145
        nose_groove = 0.020 if abs(t - 0.145) < 0.001 else (0.005 if abs(t - 0.145) < 0.003 else 0.0)
        ring = []
        b_row = []
        for ui, u in enumerate(u_vals):
            p, n_rad = pod_surface_point(side, t, u)
            # Subtle equatorial crease right at u=0.25 and u=0.75 behind nose seam
            eq_d = min(abs(u - 0.25), abs(u - 0.75))
            eq_inset = 0.012 * max(0.0, 1.0 - eq_d / 0.014) if t > 0.145 else 0.0

            # Smooth analytical 3D recessed elongated teardrop gun bay pocket on outer-forward shoulder!
            du = u - u_gun
            dt = t - t_gun
            dt_s = dt / (dt_gun_aft if dt >= 0.0 else dt_gun_fwd)
            u_scale_bay = du_gun * (1.0 - 0.24 * max(0.0, dt_s))
            du_s = du / max(1e-4, u_scale_bay)
            r_bay = math.hypot(du_s, dt_s)
            bay_dep = 0.0
            if r_bay < 1.08 and t > 0.19 and t < 0.37:
                # Smooth C1 raised-cosine recess with clean dark bay interior (zero jagged folds!)
                s = max(0.0, min(1.0, (1.08 - r_bay) / 0.32))
                bay_dep = 0.105 * (s * s * (3.0 - 2.0 * s))

            # Inward displacement along radial normal
            total_in = nose_groove + eq_inset + bay_dep
            if t > 0.001 and t < 0.999 and abs(total_in) > 1e-5:
                p = p - n_rad * total_in
            ring.append(bm.verts.new(p))
            b_row.append(bay_dep)
        rings.append(ring)
        bay_depth_grid.append(b_row)

    # Create pod hull quad faces (respecting handedness for side=+1 vs side=-1)
    for ti in range(len(t_vals) - 1):
        r0, r1 = rings[ti], rings[ti + 1]
        t0, t1 = t_vals[ti], t_vals[ti + 1]
        if ti == 0:
            # Nose pole fan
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
            # Stern pole fan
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
            # Keep ALL pod skin quads strictly MAT_HULL so the anti-aliased 2K texture + smooth
            # 3D recessed cavity liner produce a razor-smooth curved gun bay with ZERO jagged stairs!
            f.material_index = MAT_HULL
            f.smooth = True
            ua = ui / float(u_segs)
            ub = (ui + 1) / float(u_segs)
            uvs = [(ua, t0), (ub, t0), (ub, t1), (ua, t1)] if side > 0 else [(ub, t0), (ua, t0), (ua, t1), (ub, t1)]
            for lp, uvv in zip(f.loops, uvs):
                lp[uv].uv = uvv

    # ------------------------------------------------------------------
    # 2. 3D Sculpted Equatorial Circumferential Bumper / Seam Flange Rail
    #    (Upper raised rim + recessed dark bronze channel + lower raised rim!)
    # ------------------------------------------------------------------
    # Sweeps completely around the pod equator from t=0.145 outboard -> stern -> inboard t=0.145
    eq_path = []
    # Outboard flank from nose seam (t=0.148) to stern (t=0.992)
    for k in range(34):
        tk = 0.148 + (0.992 - 0.148) * (k / 33.0)
        p, nrm = pod_surface_point(side, tk, 0.25)
        eq_path.append((p, nrm))
    # Aft stern tip around the back
    p_st, _ = pod_surface_point(side, 0.998, 0.25)
    eq_path.append((p_st, Vector((0.0, 1.0, 0.0))))
    # Inboard flank from stern (t=0.992) back to nose seam (t=0.148)
    for k in range(34):
        tk = 0.992 - (0.992 - 0.148) * (k / 33.0)
        p, nrm = pod_surface_point(side, tk, 0.75)
        eq_path.append((p, nrm))

    # Build 2 crisp raised bevel molding rails (upper & lower bumper lips) + dark bronze groove
    rail_prof = [
        (-0.008, -0.072),
        ( 0.022, -0.062),
        ( 0.026, -0.036),
        ( 0.008, -0.026),
        ( 0.008, +0.026),
        ( 0.026, +0.036),
        ( 0.022, +0.062),
        (-0.008, +0.072),
    ]
    eq_sections = []
    for (p, nrm) in eq_path:
        # Horizontal outward normal in XY plane
        nh = Vector((nrm.x, nrm.y, 0.0))
        if nh.length < 1e-4:
            nh = Vector((side, 0.0, 0.0))
        else:
            nh.normalize()
        sec = [p + nh * dr + Vector((0.0, 0.0, dz)) for (dr, dz) in rail_prof]
        eq_sections.append(sec)

    # Loft the bumper molding with orange lips & bronze center channel!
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
            # Center groove (pi in (2,3,4)) uses dark bronze UV zone; outer lips use clean burnt orange
            rect = UV_HULL_BRONZE if pi in (2, 3, 4) else UV_HULL_CLEAN
            u0, u1, v0, v1 = rect
            for lp, uvv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                lp[uv].uv = uvv

    # ------------------------------------------------------------------
    # 3. Forward-Mounted Outer-Dorsal Light Laser Cannon Assembly
    # ------------------------------------------------------------------
    p_bay, n_bay = pod_surface_point(side, t_gun, u_gun)
    # Smooth sculpted dark-gunmetal oval inner bay liner tucked cleanly inside the carved pocket
    # (gives crisp metallic gun-well depth with ZERO hull quad stair-stepping!)
    liner_segs = 28
    liner_ring_in = []
    liner_ring_out = []
    for k in range(liner_segs):
        ak = math.tau * k / float(liner_segs)
        ca, sa = math.cos(ak), math.sin(ak)
        dt_l = (dt_gun_aft if sa >= 0.0 else dt_gun_fwd) * sa * 0.88
        du_l = du_gun * (1.0 - 0.22 * max(0.0, sa)) * ca * 0.86
        pl, nl = pod_surface_point(side, t_gun + dt_l, u_gun + du_l)
        liner_ring_out.append(pl - nl * 0.018)
        liner_ring_in.append(pl - nl * 0.088)
    if side < 0:
        liner_ring_out.reverse()
        liner_ring_in.reverse()
    add_loft_sections(
        bm, uv, [liner_ring_out, liner_ring_in], mat_idx=MAT_GUNMETAL,
        cap_start=False, cap_end=True, uv_rect=UV_GM_DARK, smooth=True,
    )

    # Seat sleek cylindrical blaster cleanly inside the carved pocket, pointing strictly forward (-Y)
    gun_origin = p_bay - n_bay * 0.044 + Vector((0.0, 0.22, 0.002))
    xf_gun = Matrix.Translation(gun_origin) @ Matrix.Rotation(math.radians(90.0), 4, "X")
    # Local lathe +Z rotated +90 around X points along -Y (FORWARD)!
    # Streamlined tapered breech fairing + grooved cooling sleeve + blaster barrel + flash hider
    cannon_prof = [
        (0.018, -0.08),
        (0.066,  0.00),
        (0.070,  0.10),
        (0.064,  0.18),
        (0.056,  0.20),
        (0.062,  0.24),
        (0.062,  0.31),
        (0.052,  0.33),
        (0.058,  0.37),
        (0.058,  0.44),
        (0.044,  0.47),
        (0.040,  0.62),
        (0.047,  0.64),
        (0.047,  0.71),
        (0.039,  0.74),
        (0.027,  0.74),
        (0.023,  0.60),
    ]
    add_lathe(
        bm, uv, cannon_prof, segs=24, mat_idx=MAT_GUNMETAL,
        xform=xf_gun, cap_bot=True, cap_top=True, uv_rect=UV_GM_DARK,
    )
    # Exact world-space muzzle tip of the forward laser cannon!
    muzzle_pt = gun_origin + Vector((0.0, -0.74, 0.0))

    # ------------------------------------------------------------------
    # 4. Curved Aft Rear Spoiler / Exhaust Cowling Visor + Curved Recessed Exhaust Louvers
    #    (Sleek crescent eyebrow hugging the upper-aft pod shoulder, exact Ref 4 & Ref 6!)
    # ------------------------------------------------------------------
    cowl_segs = 26
    cowl_sections = []
    for k in range(cowl_segs + 1):
        frac = k / float(cowl_segs)
        u_arc = 0.28 + 0.44 * frac
        arch = math.sin(frac * math.pi)
        p_base, n_base = pod_surface_point(side, 0.905, u_arc)
        # Sleek curved crescent blade flaring softly aft over the stern shoulder
        p_fwd_in = p_base + Vector((0.0, -0.08, -0.02))
        p_fwd_out = p_base + n_base * (0.03 + 0.065 * arch) + Vector((0.0, -0.05, 0.02 * arch))
        p_aft_out = p_base + n_base * (0.04 + 0.125 * arch) + Vector((0.0, 0.24 + 0.18 * arch, -0.04 * arch))
        p_aft_in = p_base + n_base * (0.01 + 0.075 * arch) + Vector((0.0, 0.21 + 0.16 * arch, -0.06 * arch))
        sec = [p_fwd_in, p_fwd_out, p_aft_out, p_aft_in] if side > 0 else [p_fwd_in, p_aft_in, p_aft_out, p_fwd_out]
        cowl_sections.append(sec)
    add_loft_sections(bm, uv, cowl_sections, mat_idx=MAT_HULL, cap_start=True, cap_end=True, uv_rect=UV_HULL_CLEAN)

    # Curved dark recessed exhaust louver slats conforming cleanly INSIDE the gap under the cowl!
    for lv in range(4):
        t_lv = 0.915 + lv * 0.015
        slat_sec = []
        for k in range(15):
            frac = k / 14.0
            u_arc = 0.34 + 0.32 * frac
            p_s, n_s = pod_surface_point(side, t_lv, u_arc)
            p0 = p_s + n_s * 0.008
            p1 = p_s + n_s * 0.036 + Vector((0.0, 0.03, 0.0))
            p2 = p_s + n_s * 0.036 + Vector((0.0, 0.05, -0.018))
            p3 = p_s + n_s * 0.006 + Vector((0.0, 0.02, -0.018))
            sec = [p0, p1, p2, p3] if side > 0 else [p0, p3, p2, p1]
            slat_sec.append(sec)
        add_loft_sections(bm, uv, slat_sec, mat_idx=MAT_GUNMETAL, cap_start=True, cap_end=True, uv_rect=UV_GM_DARK)

    # Machined Circular Rear Repulsor / Inspection Bulkhead Cap covering stern UV-sphere pole cleanly!
    stern_pt = pod_surface_point(side, 1.0, 0.0)[0]
    xf_stern = Matrix.Translation(stern_pt + Vector((0.0, -0.055, 0.0))) @ Matrix.Rotation(math.radians(-90.0), 4, "X")
    # Local +Z rotated -90 around X points along +Y (STERN)!
    stern_bezel_prof = [
        (0.300, 0.000),
        (0.305, 0.040),
        (0.275, 0.072),
        (0.215, 0.074),
        (0.195, 0.056),
        (0.130, 0.056),
        (0.115, 0.072),
        (0.001, 0.074),
    ]
    add_lathe(
        bm, uv, stern_bezel_prof, segs=32, mat_idx=MAT_GUNMETAL,
        xform=xf_stern, cap_bot=False, cap_top=True, uv_rect=UV_GM_COLLAR,
    )
    # Recessed dark gunmetal center vent core inside the rear inspection cap
    stern_core_prof = [
        (0.122, 0.054),
        (0.122, 0.076),
        (0.088, 0.082),
        (0.001, 0.080),
    ]
    add_lathe(
        bm, uv, stern_core_prof, segs=24, mat_idx=MAT_GUNMETAL,
        xform=xf_stern, cap_bot=False, cap_top=True, uv_rect=UV_GM_DARK,
    )

    # ------------------------------------------------------------------
    # 5. Stepped Cockpit Turret Fairing (Flush-Seated!) + Iconic Dark Charcoal-Bronze Collar
    # ------------------------------------------------------------------
    # Squatter, fuller Battlefront/ILM turret dome (Z_sill = 1.58m!) matching Ref 6 exact!
    def turret_ring_pts(z_level, rx_t, y_fwd, y_aft, n_pts=48, proud_off=0.0):
        yc = 0.5 * (y_fwd + y_aft)
        ry = 0.5 * (y_aft - y_fwd)
        pts = []
        for k in range(n_pts):
            a = math.tau * k / float(n_pts)
            ca, sa = math.cos(a), math.sin(a)
            w_mod = 1.0 + 0.08 * sa - 0.06 * (1.0 - abs(sa))
            lx = (rx_t * w_mod + proud_off) * ca
            ly = yc + (ry + proud_off) * sa
            pts.append(Vector((xc + lx, ly, z_level)))
        return pts

    turret_levels = [
        (0.56, 1.02, -1.36, 1.68),
        (0.84, 0.96, -1.16, 1.60),
        (1.04, 0.87, -0.92, 1.52),
        (1.24, 0.76, -0.68, 1.42),
        (1.42, 0.65, -0.46, 1.32),
        (1.58, 0.56, -0.30, 1.24),
    ]
    n_tur = 48
    t_outer_rings = [turret_ring_pts(z, rx, yf, ya, n_tur) for (z, rx, yf, ya) in turret_levels]

    # Loft outer turret fairing (burnt orange hull, clean patina with zero stray seams!)
    add_loft_sections(
        bm, uv, t_outer_rings, mat_idx=MAT_HULL, cap_start=False, cap_end=False,
        uv_rect=UV_HULL_CLEAN, smooth=True,
    )

    # Subtle crisp burnt-orange base fillet seam crease where turret meets pod deck (NO brown ring!)
    base_flange = [
        turret_ring_pts(0.79, 0.985, -1.24, 1.63, n_tur),
        turret_ring_pts(0.83, 0.978, -1.20, 1.61, n_tur),
        turret_ring_pts(0.87, 0.945, -1.11, 1.57, n_tur),
    ]
    add_loft_sections(
        bm, uv, base_flange, mat_idx=MAT_HULL, cap_start=False, cap_end=False,
        uv_rect=UV_HULL_CLEAN, smooth=True,
    )

    # Exact trapezoidal canopy opening at Z = 1.58m so ZERO oval gap pokes outside the canopy!
    def canopy_sill_ring_pts(z_level, inset_m=0.0, n_pts=48):
        # 6-corner canopy sill footprint (matches FL_b, FR_b, MR_b, RR_b, RL_b, ML_b!)
        # Ordered CCW around pod center (xc, 0.50) matching angle a = 0 (+X) -> pi/2 (+Y) -> pi (-X) -> 3pi/2 (-Y)!
        poly = [
            ( 0.44 - inset_m,  0.58),           # MR (mid-right)
            ( 0.45 - inset_m,  1.15 - inset_m), # RR (rear-right)
            (-0.45 + inset_m,  1.15 - inset_m), # RL (rear-left)
            (-0.44 + inset_m,  0.58),           # ML (mid-left)
            (-0.36 + inset_m, -0.24 + inset_m), # FL (front-left)
            ( 0.36 - inset_m, -0.24 + inset_m), # FR (front-right)
        ]
        # Ray-intersect from center (0, 0.46) at angle `a` for 1-to-1 radial correspondence with turret_ring_pts!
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

    # Airtight stepped dark charcoal-bronze deck bridging oval turret rim -> exact trapezoidal canopy sill!
    sill_outer = canopy_sill_ring_pts(1.59, inset_m=-0.015, n_pts=n_tur)
    sill_inner_top = canopy_sill_ring_pts(1.59, inset_m=0.045, n_pts=n_tur)
    sill_inner_mid = canopy_sill_ring_pts(1.48, inset_m=0.048, n_pts=n_tur)
    sill_inner_bot = canopy_sill_ring_pts(0.92, inset_m=0.050, n_pts=n_tur)

    add_loft_sections(
        bm, uv, [t_outer_rings[-1], sill_outer], mat_idx=MAT_GUNMETAL,
        cap_start=False, cap_end=False, uv_rect=UV_GM_COLLAR, smooth=False,
    )
    add_loft_sections(
        bm, uv, [sill_outer, sill_inner_top], mat_idx=MAT_GUNMETAL,
        cap_start=False, cap_end=False, uv_rect=UV_GM_DARK, smooth=False,
    )
    # Hollow recessed dark-gunmetal cockpit tub walls dropping straight down to cockpit floor Z=0.92!
    add_loft_sections(
        bm, uv, [sill_inner_top, sill_inner_mid, sill_inner_bot], mat_idx=MAT_GUNMETAL,
        cap_start=False, cap_end=True, uv_rect=UV_GM_DARK, smooth=True,
    )

    # ICONIC STEPPED DARK CHARCOAL-BRONZE WRAP-AROUND TURRET COLLAR BAND (Ref 6 & Ref 4!)
    # Front arc: sleek upper band (Z = 1.38..1.585); Sides & Rear: sweeps DOWN sharply to Z = 1.02!
    def interp_turret(z_q):
        for idx in range(len(turret_levels) - 1):
            z0, rx0, yf0, ya0 = turret_levels[idx]
            z1, rx1, yf1, ya1 = turret_levels[idx + 1]
            if z0 <= z_q <= z1:
                f = (z_q - z0) / max(1e-5, z1 - z0)
                return rx0 + f * (rx1 - rx0), yf0 + f * (yf1 - yf0), ya0 + f * (ya1 - ya0)
        _, rx, yf, ya = turret_levels[-1]
        return rx, yf, ya

    n_col_u = 64
    n_col_v = 8
    col_rings_out = []
    col_rings_in = []
    for iv in range(n_col_v + 1):
        fv = iv / float(n_col_v)
        ring_o = []
        ring_i = []
        for iu in range(n_col_u):
            a = math.tau * iu / float(n_col_u)
            ca, sa = math.cos(a), math.sin(a)
            step_t = max(0.0, min(1.0, (sa - 0.04) / 0.28))
            step_s = step_t * step_t * (3.0 - 2.0 * step_t)
            rear_notch = max(0.0, (sa - 0.88) / 0.12) ** 2 * 0.16
            z_bot_col = 1.38 * (1.0 - step_s) + 1.02 * step_s + rear_notch
            z_top_col = 1.585
            z_here = z_bot_col + fv * (z_top_col - z_bot_col)

            edge_bevel = min(fv / 0.12, (1.0 - fv) / 0.12, 1.0)
            proud = 0.004 + 0.015 * edge_bevel

            rx_t, yf_t, ya_t = interp_turret(z_here)
            yc_t = 0.5 * (yf_t + ya_t)
            ry_t = 0.5 * (ya_t - yf_t)
            w_mod = 1.0 + 0.08 * sa - 0.06 * (1.0 - abs(sa))
            lx_o = (rx_t * w_mod + proud) * ca
            ly_o = yc_t + (ry_t + proud) * sa
            lx_i = (rx_t * w_mod - 0.010) * ca
            ly_i = yc_t + (ry_t - 0.010) * sa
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

    # Authentic Battlefront diagonal cheek seam strips on turret skirt (Ref 6!)
    # Two thin dark recessed seam trims running from the stepped collar corner down to the base
    for s_tk in (-1.0, 1.0):
        a_seam = math.radians(18.0) if s_tk > 0 else math.radians(162.0)
        ca_s, sa_s = math.cos(a_seam), math.sin(a_seam)
        rx0, yf0, ya0 = interp_turret(0.86)
        rx1, yf1, ya1 = interp_turret(1.38)
        p_t0 = Vector((xc + (rx0 * (1.0 + 0.08 * sa_s - 0.06 * (1.0 - abs(sa_s))) + 0.003) * ca_s, 0.5 * (yf0 + ya0) + 0.5 * (ya0 - yf0) * sa_s, 0.86))
        p_t1 = Vector((xc + (rx1 * (1.0 + 0.08 * sa_s - 0.06 * (1.0 - abs(sa_s))) + 0.003) * ca_s, 0.5 * (yf1 + ya1) + 0.5 * (ya1 - yf1) * sa_s, 1.38))
        add_strut_bar(
            bm, uv, p_t0, p_t1, 0.010, 0.010, mat_idx=MAT_GUNMETAL, bevel_w=0.002, uv_rect=UV_GM_COLLAR,
        )

    # Raised burnt-orange dorsal center spine rib down the rear of the turret (Ref 3 Rear view!)
    add_beveled_box(
        bm, uv, (0.14, 0.14, 0.56),
        Matrix.Translation((xc, 1.38, 1.30)) @ Matrix.Rotation(math.radians(16.0), 4, "X"),
        mat_idx=MAT_HULL, bevel_w=0.018, segs=2, uv_rect=UV_HULL_CLEAN,
    )

    # 3 small circular bronze/brass dorsal sensor studs ahead of turret fairing (Ref 4 & Ref 6!)
    for (sx_off, sy_off) in ((-0.26, -1.28), (0.00, -1.38), (0.26, -1.28)):
        add_lathe(
            bm, uv, [(0.045, 0.0), (0.042, 0.020), (0.030, 0.028)], segs=16,
            mat_idx=MAT_HULL,
            xform=Matrix.Translation((xc + sx_off, sy_off, 0.78)),
            cap_bot=False, cap_top=True, uv_rect=UV_HULL_BRONZE,
        )

    # ------------------------------------------------------------------
    # 6. Faceted 5-Pane (+ Skylight) Trapezoidal Greenhouse Canopy + 4-Slot Roof Scoop
    #    (Lowered flush into dark collar at Z_bot = 1.58 -> Z_top = 2.31, matching Ref 6!)
    # ------------------------------------------------------------------
    FL_b = Vector((xc - 0.36, -0.24, 1.58))
    FR_b = Vector((xc + 0.36, -0.24, 1.58))
    ML_b = Vector((xc - 0.44,  0.58, 1.58))
    MR_b = Vector((xc + 0.44,  0.58, 1.58))
    RL_b = Vector((xc - 0.45,  1.15, 1.58))
    RR_b = Vector((xc + 0.45,  1.15, 1.58))

    FL_t = Vector((xc - 0.21,  0.24, 2.30))
    FR_t = Vector((xc + 0.21,  0.24, 2.30))
    ML_t = Vector((xc - 0.28,  0.66, 2.32))
    MR_t = Vector((xc + 0.28,  0.66, 2.32))
    RL_t = Vector((xc - 0.31,  1.08, 2.30))
    RR_t = Vector((xc + 0.31,  1.08, 2.30))

    # Solid beveled weathered burnt-orange canopy frame struts (crisp, sleek mitered bars!)
    strut_edges = [
        # Bottom sill rails
        (FL_b, FR_b, 0.052, 0.058),
        (FL_b, ML_b, 0.048, 0.056),
        (FR_b, MR_b, 0.048, 0.056),
        (ML_b, RL_b, 0.048, 0.056),
        (MR_b, RR_b, 0.048, 0.056),
        (RL_b, RR_b, 0.056, 0.062),
        # Raked A-pillars, B-pillars, C-pillars
        (FL_b, FL_t, 0.044, 0.048),
        (FR_b, FR_t, 0.044, 0.048),
        (ML_b, ML_t, 0.040, 0.044),
        (MR_b, MR_t, 0.040, 0.044),
        (RL_b, RL_t, 0.052, 0.054),
        (RR_b, RR_t, 0.052, 0.054),
        # Roof frame rails (brow, mid cross-bar, aft header, side rails)
        (FL_t, FR_t, 0.044, 0.048),
        (ML_t, MR_t, 0.042, 0.046),
        (RL_t, RR_t, 0.054, 0.052),
        (FL_t, ML_t, 0.042, 0.046),
        (FR_t, MR_t, 0.042, 0.046),
        (ML_t, RL_t, 0.048, 0.050),
        (MR_t, RR_t, 0.048, 0.050),
    ]
    for (p0, p1, wx, wy) in strut_edges:
        d_vec = (p1 - p0).normalized()
        add_strut_bar(
            bm, uv, p0 - d_vec * 0.020, p1 + d_vec * 0.020,
            wx, wy, mat_idx=MAT_HULL, bevel_w=0.008, uv_rect=UV_HULL_CLEAN,
        )

    # Dark inner rubber window gasket bars cleanly tucked inside the window pillars
    for (p0, p1, wx, wy) in strut_edges[6:12]:
        center_in = Vector((xc, 0.52, 1.92))
        in_dir = (center_in - 0.5 * (p0 + p1)).normalized() * 0.018
        add_strut_bar(
            bm, uv, p0 + in_dir, p1 + in_dir,
            wx * 0.46, wy * 0.46, mat_idx=MAT_GUNMETAL, bevel_w=0.003, uv_rect=UV_GM_DARK,
        )

    # Solid sculpted aft canopy bulkhead fairing (between RL/RR pillars, twin narrow rear slits)
    add_strut_bar(
        bm, uv, Vector((xc, 1.15, 1.58)), Vector((xc, 1.08, 2.30)),
        0.18, 0.064, mat_idx=MAT_HULL, bevel_w=0.012, uv_rect=UV_HULL_CLEAN,
    )
    add_tapered_prism(
        bm, uv,
        [(-0.44, 1.11), (0.44, 1.11), (0.44, 1.19), (-0.44, 1.19)],
        [(-0.40, 1.08), (0.40, 1.08), (0.40, 1.16), (-0.40, 1.16)],
        1.58, 1.84, Matrix.Translation((xc, 0.0, 0.0)),
        mat_idx=MAT_HULL, bevel_w=0.010, segs=1, uv_rect=UV_HULL_CLEAN,
    )

    # Solid aft roof deck cap behind the skylight (underneath the 4-slot air intake scoop)
    add_tapered_prism(
        bm, uv,
        [(-0.29, 0.64), (0.29, 0.64), (0.31, 1.10), (-0.31, 1.10)],
        [(-0.26, 0.66), (0.26, 0.66), (0.28, 1.08), (-0.28, 1.08)],
        2.28, 2.34, Matrix.Translation((xc, 0.0, 0.0)),
        mat_idx=MAT_HULL, bevel_w=0.008, segs=1, uv_rect=UV_HULL_CLEAN,
    )

    # ICONIC RAISED ROOF 4-SLOT AIR-INTAKE LOUVER VENT SCOOP (exact Ref 6 & Ref 4!)
    scoop_segs = 14
    scoop_sec = []
    for k in range(scoop_segs + 1):
        fy = k / float(scoop_segs)
        yk = 0.65 + fy * 0.44
        hk = 0.155 * math.cos(fy * math.pi * 0.46)
        wk = 0.23 * (1.0 - 0.18 * fy)
        sec = []
        for s in range(12):
            ang = math.pi * (s / 11.0)
            sec.append(Vector((xc + wk * math.cos(ang), yk, 2.31 + hk * math.sin(ang))))
        sec.append(Vector((xc - wk, yk, 2.30)))
        sec.append(Vector((xc + wk, yk, 2.30)))
        scoop_sec.append(sec)
    add_loft_sections(
        bm, uv, scoop_sec, mat_idx=MAT_HULL, cap_start=False, cap_end=True,
        uv_rect=UV_HULL_CLEAN, smooth=True,
    )
    add_beveled_box(
        bm, uv, (0.40, 0.10, 0.112),
        Matrix.Translation((xc, 0.71, 2.372)),
        mat_idx=MAT_GUNMETAL, bevel_w=0.006, segs=1, uv_rect=UV_GM_DARK,
    )
    for rx_rib in (-0.10, 0.0, 0.10):
        add_beveled_box(
            bm, uv, (0.020, 0.075, 0.112),
            Matrix.Translation((xc + rx_rib, 0.664, 2.376)),
            mat_idx=MAT_HULL, bevel_w=0.003, segs=1, uv_rect=UV_HULL_CLEAN,
        )
    add_beveled_box(
        bm, uv, (0.39, 0.065, 0.014),
        Matrix.Translation((xc, 0.665, 2.372)) @ Matrix.Rotation(math.radians(-15.0), 4, "X"),
        mat_idx=MAT_GUNMETAL, bevel_w=0.002, segs=1, uv_rect=UV_GM_STEEL,
    )

    # Transparent Smoky Tinted Canopy Glass Panes (inset cleanly inside struts)
    def inset_quad(p0, p1, p2, p3, inset_f=0.035, normal_push=-0.006):
        c = (p0 + p1 + p2 + p3) * 0.25
        n = (p1 - p0).cross(p3 - p0).normalized()
        pts = [p + (c - p) * inset_f + n * normal_push for p in (p0, p1, p2, p3)]
        return pts

    glass_panes = [
        (FL_b, FR_b, FR_t, FL_t),
        (ML_b, FL_b, FL_t, ML_t),
        (FR_b, MR_b, MR_t, FR_t),
        (RL_b, ML_b, ML_t, RL_t),
        (MR_b, RR_b, RR_t, MR_t),
        (FL_t, FR_t, MR_t, ML_t),
    ]
    for (p0, p1, p2, p3) in glass_panes:
        q = inset_quad(p0, p1, p2, p3, inset_f=0.035, normal_push=-0.006)
        add_rect_quad(bm, uv, q[0], q[1], q[2], q[3], MAT_GLASS, uv_rect=(0.0, 1.0, 0.0, 1.0))

    # Twin narrow rear vertical slit windows flanking the central aft spine
    for s_rw in (-1.0, 1.0):
        x_in = xc + s_rw * 0.11
        x_out = xc + s_rw * 0.32
        r0 = Vector((x_in, 1.13, 1.84))
        r1 = Vector((x_out, 1.13, 1.84))
        r2 = Vector((x_out * 0.96 + xc * 0.04, 1.08, 2.26))
        r3 = Vector((x_in, 1.08, 2.26))
        if s_rw > 0:
            add_rect_quad(bm, uv, r0, r1, r2, r3, MAT_GLASS, uv_rect=(0.0, 1.0, 0.0, 1.0))
        else:
            add_rect_quad(bm, uv, r1, r0, r3, r2, MAT_GLASS, uv_rect=(0.0, 1.0, 0.0, 1.0))

    # ------------------------------------------------------------------
    # 7. Detailed Interior Cockpit Tub (Visible Through Clear Canopy Glass!)
    # ------------------------------------------------------------------
    add_beveled_box(
        bm, uv, (0.48, 0.48, 0.12),
        Matrix.Translation((xc, 0.48, 1.06)) @ Matrix.Rotation(math.radians(8.0), 4, "X"),
        mat_idx=MAT_GUNMETAL, bevel_w=0.024, segs=2, uv_rect=UV_GM_SEAT,
    )
    xf_back = Matrix.Translation((xc, 0.76, 1.54)) @ Matrix.Rotation(math.radians(-14.0), 4, "X")
    add_beveled_box(
        bm, uv, (0.46, 0.11, 0.76), xf_back,
        mat_idx=MAT_GUNMETAL, bevel_w=0.020, segs=2, uv_rect=UV_GM_DARK,
    )
    add_beveled_box(
        bm, uv, (0.38, 0.06, 0.68), xf_back @ Matrix.Translation((0.0, -0.045, 0.0)),
        mat_idx=MAT_GUNMETAL, bevel_w=0.014, segs=1, uv_rect=UV_GM_SEAT,
    )
    for sb in (-1.0, 1.0):
        add_beveled_box(
            bm, uv, (0.08, 0.16, 0.64),
            xf_back @ Matrix.Translation((sb * 0.23, -0.05, -0.04))
            @ Matrix.Rotation(math.radians(sb * 20.0), 4, "Z"),
            mat_idx=MAT_GUNMETAL, bevel_w=0.016, segs=1, uv_rect=UV_GM_SEAT,
        )
    xf_hr = Matrix.Translation((xc, 0.85, 2.00)) @ Matrix.Rotation(math.radians(-10.0), 4, "X")
    add_tapered_prism(
        bm, uv,
        [(-0.19, -0.06), (0.19, -0.06), (0.19, 0.06), (-0.19, 0.06)],
        [(-0.14, -0.05), (0.14, -0.05), (0.14, 0.05), (-0.14, 0.05)],
        -0.11, 0.12, xf_hr,
        mat_idx=MAT_GUNMETAL, bevel_w=0.018, segs=2, uv_rect=UV_GM_SEAT,
    )
    for hs in (-0.08, 0.08):
        add_strut_bar(
            bm, uv, Vector((xc + hs, 0.88, 1.95)), Vector((xc + hs, 1.09, 1.93)),
            0.032, 0.032, mat_idx=MAT_GUNMETAL, bevel_w=0.005, uv_rect=UV_GM_DARK,
        )

    # Stepped forward instrument console + hooded glareshield + glowing Bespin-amber dash!
    add_beveled_box(
        bm, uv, (0.64, 0.34, 0.34),
        Matrix.Translation((xc, -0.04, 1.36)),
        mat_idx=MAT_GUNMETAL, bevel_w=0.018, segs=2, uv_rect=UV_GM_DARK,
    )
    add_beveled_box(
        bm, uv, (0.62, 0.28, 0.048),
        Matrix.Translation((xc, -0.01, 1.55)) @ Matrix.Rotation(math.radians(-12.0), 4, "X"),
        mat_idx=MAT_GUNMETAL, bevel_w=0.008, segs=1, uv_rect=UV_GM_COLLAR,
    )
    add_rect_quad(
        bm, uv,
        (xc - 0.27, 0.135, 1.32),
        (xc + 0.27, 0.135, 1.32),
        (xc + 0.25, 0.100, 1.52),
        (xc - 0.25, 0.100, 1.52),
        MAT_EMISSIVE, uv_rect=UV_EMI_DASH,
    )
    for sc in (-1.0, 1.0):
        add_beveled_box(
            bm, uv, (0.12, 0.78, 0.18),
            Matrix.Translation((xc + sc * 0.34, 0.40, 1.24)),
            mat_idx=MAT_GUNMETAL, bevel_w=0.012, segs=1, uv_rect=UV_GM_DARK,
        )
        # Warm Bespin-amber lit side-console status strip visible through side canopy panes
        add_rect_quad(
            bm, uv,
            (xc + sc * 0.31, 0.18, 1.335),
            (xc + sc * 0.37, 0.18, 1.335),
            (xc + sc * 0.37, 0.52, 1.335),
            (xc + sc * 0.31, 0.52, 1.335),
            MAT_EMISSIVE, uv_rect=UV_EMI_DASH,
        )

    # Role-Specific Cockpit Controls + Subtle Exterior Crew-Role Sensor Differentiation!
    if side > 0:
        # PORT POD (+X -> Godot -X = PILOT): Flight control yoke + dorsal pitot/commlink mast
        add_strut_bar(
            bm, uv, Vector((xc, 0.20, 1.12)), Vector((xc, 0.24, 1.42)),
            0.036, 0.036, mat_idx=MAT_GUNMETAL, bevel_w=0.005, uv_rect=UV_GM_DARK,
        )
        add_beveled_box(
            bm, uv, (0.28, 0.045, 0.045),
            Matrix.Translation((xc, 0.24, 1.42)),
            mat_idx=MAT_GUNMETAL, bevel_w=0.008, segs=1, uv_rect=UV_GM_DARK,
        )
        for hg in (-0.13, 0.13):
            add_beveled_box(
                bm, uv, (0.036, 0.042, 0.13),
                Matrix.Translation((xc + hg, 0.24, 1.46)),
                mat_idx=MAT_GUNMETAL, bevel_w=0.008, segs=1, uv_rect=UV_GM_SEAT,
            )
        add_beveled_box(
            bm, uv, (0.055, 0.16, 0.045),
            Matrix.Translation((xc - 0.43, 1.20, 1.48)),
            mat_idx=MAT_GUNMETAL, bevel_w=0.006, segs=1, uv_rect=UV_GM_DARK,
        )
        add_strut_bar(
            bm, uv, Vector((xc - 0.44, 1.22, 1.50)), Vector((xc - 0.46, 1.42, 1.84)),
            0.016, 0.024, mat_idx=MAT_GUNMETAL, bevel_w=0.003, uv_rect=UV_GM_STEEL,
        )
    else:
        # STARBOARD POD (-X -> Godot +X = GUNNER): Targeting optics periscope hood + twin grips
        add_beveled_box(
            bm, uv, (0.20, 0.22, 0.14),
            Matrix.Translation((xc, 0.14, 1.54)),
            mat_idx=MAT_GUNMETAL, bevel_w=0.014, segs=1, uv_rect=UV_GM_DARK,
        )
        add_rect_quad(
            bm, uv,
            (xc - 0.07, 0.255, 1.50),
            (xc + 0.07, 0.255, 1.50),
            (xc + 0.07, 0.255, 1.59),
            (xc - 0.07, 0.255, 1.59),
            MAT_EMISSIVE, uv_rect=UV_EMI_DASH,
        )
        for hg in (-0.11, 0.11):
            add_beveled_box(
                bm, uv, (0.034, 0.042, 0.14),
                Matrix.Translation((xc + hg, 0.26, 1.42)),
                mat_idx=MAT_GUNMETAL, bevel_w=0.007, segs=1, uv_rect=UV_GM_SEAT,
            )
        add_beveled_box(
            bm, uv, (0.095, 0.26, 0.085),
            Matrix.Translation((xc + 0.44, 1.16, 1.50)),
            mat_idx=MAT_GUNMETAL, bevel_w=0.014, segs=2, uv_rect=UV_GM_COLLAR,
        )
        add_lathe(
            bm, uv, [(0.028, 0.0), (0.026, 0.055), (0.018, 0.060)], segs=14,
            mat_idx=MAT_GUNMETAL,
            xform=Matrix.Translation((xc + 0.44, 1.03, 1.50))
            @ Matrix.Rotation(math.radians(90.0), 4, "X"),
            cap_bot=False, cap_top=True, uv_rect=UV_GM_STEEL,
        )

    # ------------------------------------------------------------------
    # 8. Ventral Repulsorlift Emitter Grille & Landing-Skid Bay Trim
    # ------------------------------------------------------------------
    # Forward & aft recessed ventral landing-skid bay doors flush along pod keel
    for (vy, vl, vw, vz) in ((-2.75, 1.28, 0.34, -0.70), (0.42, 1.56, 0.58, -0.93)):
        add_beveled_box(
            bm, uv, (vw, vl, 0.045),
            Matrix.Translation((xc, vy, vz)),
            mat_idx=MAT_GUNMETAL, bevel_w=0.008, segs=1, uv_rect=UV_GM_DARK,
        )
        # Ventral repulsorlift radiator slats inside aft emitter bay
        if vy > 0.0:
            for rk in range(5):
                add_beveled_box(
                    bm, uv, (vw * 0.82, 0.065, 0.022),
                    Matrix.Translation((xc, vy - 0.44 + rk * 0.22, vz - 0.022)),
                    mat_idx=MAT_GUNMETAL, bevel_w=0.004, segs=1, uv_rect=UV_GM_STEEL,
                )

    return muzzle_pt


def build_central_spar_and_nacelle(bm, uv):
    """
    Build the tapered connecting airfoil wing spar and central chamfered ion engine nacelle:
      - Streamlined beveled wing spar connecting Port (+X) and Starboard (-X) pods with
        sculpted pod-root fairing fillets & horizontal hydraulic feed pipes (Ref 6!)
      - Chamfered burnt-orange forward intake shroud with twin-lobe saddle brow, center
        vertical splitter bar, and 16 curved brushed-steel horizontal louver slats (Ref 4 & 6!)
      - Mid-aft heavy machined dark-gunmetal radiator pack with 14 crisp arched parallel
        cooling fins (7 left + 7 right) + central raised burnt-orange dorsal spine bridge!
      - Aft beveled thruster frame with TWO stacked glowing cyan-white ion thruster bars
        divided vertically by a central dark-gunmetal splitter pillar (exact Ref 3 Rear Ortho!)
    Returns dict of thruster bar world geometry for exact Godot coordinate printout.
    """
    # ------------------------------------------------------------------
    # 1. Tapered Connecting Airfoil Wing Spar (X in [-1.62, +1.62], Y in [-0.34, +1.36])
    # ------------------------------------------------------------------
    # Airfoil cross-section profile in (Y, Z) plane
    def spar_section(x_pos, z_scale=1.0, y_scale=1.0):
        yc = 0.52
        # Rounded leading edge -> gently arched upper deck -> tapered trailing edge -> flat belly
        raw = [
            (-0.84, -0.02),
            (-0.76,  0.09),
            (-0.44,  0.145),
            ( 0.22,  0.145),
            ( 0.68,  0.105),
            ( 0.84,  0.02),
            ( 0.80, -0.085),
            ( 0.34, -0.135),
            (-0.42, -0.135),
            (-0.78, -0.095),
        ]
        return [Vector((x_pos, yc + dy * y_scale, -0.02 + dz * z_scale)) for (dy, dz) in raw]

    # Flare smoothly into pod root fairings at |X| > 1.15
    spar_x_stations = [
        (-1.62, 1.55, 1.24),
        (-1.38, 1.22, 1.08),
        (-1.16, 1.00, 1.00),
        (-0.70, 1.00, 1.00),
        ( 0.70, 1.00, 1.00),
        ( 1.16, 1.00, 1.00),
        ( 1.38, 1.22, 1.08),
        ( 1.62, 1.55, 1.24),
    ]
    spar_secs = [spar_section(xp, zs, ys) for (xp, zs, ys) in spar_x_stations]
    add_loft_sections(
        bm, uv, spar_secs, mat_idx=MAT_HULL, cap_start=True, cap_end=True,
        uv_rect=UV_HULL_CLEAN, smooth=True,
    )

    # Dorsal & ventral recessed spar access hatches + leading-edge dark trim ribs
    for sgn in (-1.0, 1.0):
        # Recessed dorsal hatch on each exposed wing bridge (|X| around 1.04)
        add_beveled_box(
            bm, uv, (0.34, 0.68, 0.026),
            Matrix.Translation((sgn * 1.04, 0.44, 0.125)),
            mat_idx=MAT_HULL, bevel_w=0.006, segs=1, uv_rect=UV_HULL_BRONZE,
        )
        # Exposed horizontal ribbed hydraulic/coolant conduits from engine block to pod hull!
        # (Exact visual match to Ref 6 uploaded_media_5!)
        for (py, pz, pr) in ((0.64, 0.155, 0.040), (0.96, 0.135, 0.032), (0.28, -0.155, 0.034)):
            xf_p = Matrix.Translation((sgn * 0.68, py, pz)) @ Matrix.Rotation(
                math.radians(sgn * 90.0), 4, "Y"
            )
            add_lathe(
                bm, uv,
                [
                    (pr * 1.35, 0.00), (pr * 1.35, 0.08),
                    (pr, 0.10), (pr, 0.28),
                    (pr * 1.25, 0.30), (pr * 1.25, 0.38),
                    (pr, 0.40), (pr, 0.64),
                    (pr * 1.40, 0.66), (pr * 1.40, 0.78),
                ],
                segs=16, mat_idx=MAT_GUNMETAL, xform=xf_p,
                cap_bot=True, cap_top=True, uv_rect=UV_GM_DARK,
            )

    # ------------------------------------------------------------------
    # 2. Central Engine Nacelle -- Forward Chamfered Burnt-Orange Intake Shroud
    #    (Y = -0.74 to +0.16, W = 1.48 m, H = 0.88 m, with central saddle groove!)
    # ------------------------------------------------------------------
    def nacelle_outer_ring(y_pos, hx, hz, r_corn, saddle_dep=0.055):
        """Chamfered rounded rectangle with subtle twin-lobe top/bottom saddle indentation (Ref 6!)."""
        base_2d = add_rounded_rect_ring_pts(hx, hz, r_corn, segs_corner=4)
        # Subdivide top and bottom spans so the center saddle groove sculpts smoothly!
        pts_3d = []
        n = len(base_2d)
        for i in range(n):
            x0, z0 = base_2d[i]
            x1, z1 = base_2d[(i + 1) % n]
            sub = 8 if abs(x1 - x0) > 0.35 else 1
            for k in range(sub):
                f = k / float(sub)
                xx = x0 + (x1 - x0) * f
                zz = z0 + (z1 - z0) * f
                # Saddle indentation at center top/bottom (|x| < 0.22)
                if abs(zz) > hz * 0.75 and abs(xx) < 0.24:
                    sd = saddle_dep * (0.5 + 0.5 * math.cos(math.pi * xx / 0.24))
                    zz -= math.copysign(sd, zz)
                pts_3d.append(Vector((xx, y_pos, zz)))
        return pts_3d

    # Outer burnt-orange shroud loft: chamfered front lip -> full body -> beveled aft collar
    shroud_secs = [
        nacelle_outer_ring(-0.74, 0.66, 0.37, 0.13, saddle_dep=0.050),
        nacelle_outer_ring(-0.71, 0.72, 0.42, 0.15, saddle_dep=0.058),
        nacelle_outer_ring(-0.62, 0.74, 0.44, 0.16, saddle_dep=0.060),
        nacelle_outer_ring( 0.08, 0.74, 0.44, 0.16, saddle_dep=0.055),
        nacelle_outer_ring( 0.16, 0.70, 0.41, 0.14, saddle_dep=0.045),
    ]
    add_loft_sections(
        bm, uv, shroud_secs, mat_idx=MAT_HULL, cap_start=False, cap_end=True,
        uv_rect=UV_HULL_CLEAN, smooth=True,
    )

    # Recessed dark-gunmetal inner intake bezel frame + deep dark intake cavity
    cavity_secs = [
        nacelle_outer_ring(-0.74, 0.66, 0.37, 0.13, saddle_dep=0.050),
        nacelle_outer_ring(-0.73, 0.61, 0.33, 0.10, saddle_dep=0.025),
        nacelle_outer_ring(-0.66, 0.60, 0.32, 0.09, saddle_dep=0.015),
        nacelle_outer_ring(-0.24, 0.59, 0.31, 0.08, saddle_dep=0.010),
    ]
    add_loft_sections(
        bm, uv, cavity_secs, mat_idx=MAT_GUNMETAL, cap_start=False, cap_end=True,
        uv_rect=UV_GM_DARK, smooth=True,
    )

    # Central vertical structural intake splitter pillar (X = 0, dividing Left/Right louver bays)
    add_beveled_box(
        bm, uv, (0.11, 0.52, 0.74),
        Matrix.Translation((0.0, -0.49, 0.0)),
        mat_idx=MAT_GUNMETAL, bevel_w=0.018, segs=2, uv_rect=UV_GM_DARK,
    )
    # Subtle burnt-orange center nose trim cap on the intake splitter
    add_beveled_box(
        bm, uv, (0.065, 0.08, 0.68),
        Matrix.Translation((0.0, -0.715, 0.0)),
        mat_idx=MAT_HULL, bevel_w=0.010, segs=1, uv_rect=UV_HULL_BRONZE,
    )

    # 8 CURVED HORIZONTAL BRUSHED-STEEL INTAKE LOUVER SLATS PER BAY (16 slats total! Ref 4 & 6!)
    n_slats = 8
    for sgn in (-1.0, 1.0):
        x_in = sgn * 0.075
        x_out = sgn * 0.575
        for k in range(n_slats):
            fz = k / float(n_slats - 1)
            zk = -0.245 + fz * 0.490
            # Build each louver slat as a curved 5-segment horizontal airfoil bar!
            slat_secs = []
            for seg in range(6):
                fs = seg / 5.0
                xx = x_in + (x_out - x_in) * fs
                # Gentle forward arch across the bay width (matches Ref 4 & Ref 6 curved grille!)
                arch_y = -0.042 * math.sin(fs * math.pi)
                yc = -0.625 + arch_y
                # Angled louver cross-section (sloped slightly downward forward)
                sec = [
                    Vector((xx, yc - 0.048, zk - 0.014)),
                    Vector((xx, yc - 0.048, zk + 0.008)),
                    Vector((xx, yc + 0.055, zk + 0.022)),
                    Vector((xx, yc + 0.055, zk + 0.000)),
                ]
                if sgn < 0:
                    sec = list(reversed(sec))
                slat_secs.append(sec)
            add_loft_sections(
                bm, uv, slat_secs, mat_idx=MAT_GUNMETAL, cap_start=True, cap_end=True,
                uv_rect=UV_GM_STEEL, smooth=True,
            )

    # ------------------------------------------------------------------
    # 3. Mid-Aft Machined Dark-Gunmetal Radiator Cooling Fin Pack (Y = +0.14 to +1.36)
    #    14 Crisp Parallel Arched Radiator Fins (7 left + 7 right) + Center Orange Spine!
    # ------------------------------------------------------------------
    # Solid recessed inner dark-gunmetal engine core block
    add_beveled_box(
        bm, uv, (1.22, 1.28, 0.72),
        Matrix.Translation((0.0, 0.76, 0.0)),
        mat_idx=MAT_GUNMETAL, bevel_w=0.045, segs=2, uv_rect=UV_GM_DARK,
    )

    # 7 Heavy Machined Parallel Arched Cooling Fins on EACH side (Left & Right!)
    # Sculpted rounded-corner cylinder-head fins hugging the nacelle shoulder (Ref 6 exact!)
    n_fins = 7
    for sgn in (-1.0, 1.0):
        for fi in range(n_fins):
            fx = fi / float(n_fins - 1)
            xf = sgn * (0.265 + fx * 0.455)
            hf = 0.44 - 0.105 * (fx ** 2.1)
            hy_f = 0.59 - 0.045 * (fx ** 2.0)
            rc_f = min(0.14, hf * 0.42)
            ring_2d = add_rounded_rect_ring_pts(hy_f, hf, rc_f, segs_corner=4)
            # Loft a crisp beveled fin slice across thickness 0.038m along X
            t_in = xf - 0.019
            t_mid_a = xf - 0.013
            t_mid_b = xf + 0.013
            t_out = xf + 0.019
            fin_secs = [
                [Vector((t_in, 0.76 + y2 * 0.96, z2 * 0.96)) for (y2, z2) in ring_2d],
                [Vector((t_mid_a, 0.76 + y2, z2)) for (y2, z2) in ring_2d],
                [Vector((t_mid_b, 0.76 + y2, z2)) for (y2, z2) in ring_2d],
                [Vector((t_out, 0.76 + y2 * 0.96, z2 * 0.96)) for (y2, z2) in ring_2d],
            ]
            add_loft_sections(
                bm, uv, fin_secs, mat_idx=MAT_GUNMETAL, cap_start=True, cap_end=True,
                uv_rect=UV_GM_DARK, smooth=True,
            )

    # Transverse clamp straps tying the radiator fin banks cleanly into the core
    for yc_strap in (0.38, 1.14):
        add_beveled_box(
            bm, uv, (1.42, 0.055, 0.76),
            Matrix.Translation((0.0, yc_strap, 0.0)),
            mat_idx=MAT_GUNMETAL, bevel_w=0.012, segs=1, uv_rect=UV_GM_COLLAR,
        )

    # Raised Beveled Burnt-Orange Center Dorsal & Ventral Armor Spine Bridge (X in [-0.24, +0.24])
    # Connects forward intake brow cleanly to rear thruster housing right between the fin banks!
    add_beveled_box(
        bm, uv, (0.46, 1.36, 0.90),
        Matrix.Translation((0.0, 0.76, 0.0)),
        mat_idx=MAT_HULL, bevel_w=0.036, segs=2, uv_rect=UV_HULL_CLEAN,
    )
    # Recessed dark cooling louver plate inset into top of central dorsal spine
    add_beveled_box(
        bm, uv, (0.28, 0.54, 0.032),
        Matrix.Translation((0.0, 0.78, 0.445)),
        mat_idx=MAT_GUNMETAL, bevel_w=0.006, segs=1, uv_rect=UV_GM_DARK,
    )
    for dk in range(4):
        add_beveled_box(
            bm, uv, (0.24, 0.042, 0.022),
            Matrix.Translation((0.0, 0.58 + dk * 0.13, 0.462)),
            mat_idx=MAT_GUNMETAL, bevel_w=0.004, segs=1, uv_rect=UV_GM_STEEL,
        )

    # ------------------------------------------------------------------
    # 4. Aft Ion Thruster Housing & Dual Stacked Glowing Cyan-White Exhaust Bars
    #    (Exact match to Ref 3 uploaded_media_2 middle Rear Orthographic view!)
    # ------------------------------------------------------------------
    y_aft_face = 1.68
    # Outer beveled burnt-orange aft thruster collar shroud (Y = +1.34 to +1.68)
    aft_secs = [
        nacelle_outer_ring(1.34, 0.70, 0.41, 0.14, saddle_dep=0.020),
        nacelle_outer_ring(1.42, 0.73, 0.43, 0.14, saddle_dep=0.015),
        nacelle_outer_ring(1.64, 0.72, 0.42, 0.13, saddle_dep=0.012),
        nacelle_outer_ring(y_aft_face, 0.67, 0.38, 0.11, saddle_dep=0.008),
    ]
    add_loft_sections(
        bm, uv, aft_secs, mat_idx=MAT_HULL, cap_start=True, cap_end=False,
        uv_rect=UV_HULL_CLEAN, smooth=True,
    )

    # Recessed dark-gunmetal thruster nozzle inner throat frame (Y = +1.68 -> +1.52)
    nozzle_secs = [
        nacelle_outer_ring(y_aft_face, 0.67, 0.38, 0.11, saddle_dep=0.008),
        nacelle_outer_ring(1.67, 0.61, 0.33, 0.07, saddle_dep=0.000),
        nacelle_outer_ring(1.53, 0.59, 0.31, 0.06, saddle_dep=0.000),
    ]
    # Reverse section order so normals face cleanly INWARD/AFT (+Y)!
    add_loft_sections(
        bm, uv, list(reversed(nozzle_secs)), mat_idx=MAT_GUNMETAL,
        cap_start=True, cap_end=False, uv_rect=UV_GM_DARK, smooth=True,
    )

    # TWO STACKED WIDE HORIZONTAL GLOWING CYAN-WHITE ION THRUSTER BARS!
    # Upper bar center Z = +0.155, Lower bar center Z = -0.155, each W = 1.12m, H = 0.195m
    bar_w = 1.12
    bar_h = 0.195
    bar_y = 1.615
    bar_z_upper = +0.155
    bar_z_lower = -0.155

    for zb in (bar_z_upper, bar_z_lower):
        # Slightly beveled solid emissive bar slab facing cleanly aft (+Y)
        add_beveled_box(
            bm, uv, (bar_w, 0.075, bar_h),
            Matrix.Translation((0.0, bar_y, zb)),
            mat_idx=MAT_EMISSIVE, bevel_w=0.008, segs=1,
            uv_scale=0.5, uv_rect=UV_EMI_THRUSTER,
        )
        # Clean planar aft face quad with exact UV mapping for crisp ribbed cyan-white glow!
        hw_b = bar_w * 0.495
        hh_b = bar_h * 0.485
        yb_f = bar_y + 0.040
        add_rect_quad(
            bm, uv,
            (-hw_b, yb_f, zb - hh_b),
            ( hw_b, yb_f, zb - hh_b),
            ( hw_b, yb_f, zb + hh_b),
            (-hw_b, yb_f, zb + hh_b),
            MAT_EMISSIVE, uv_rect=UV_EMI_THRUSTER,
        )

    # Center Vertical Dark-Gunmetal Divider Pillar + Horizontal Middle Baffle Bar
    # (Exact match to Ref 3 Rear Ortho twin-stacked divided exhaust grid!)
    add_beveled_box(
        bm, uv, (0.078, 0.16, 0.68),
        Matrix.Translation((0.0, 1.60, 0.0)),
        mat_idx=MAT_GUNMETAL, bevel_w=0.012, segs=2, uv_rect=UV_GM_DARK,
    )
    add_beveled_box(
        bm, uv, (1.20, 0.15, 0.082),
        Matrix.Translation((0.0, 1.595, 0.0)),
        mat_idx=MAT_GUNMETAL, bevel_w=0.012, segs=2, uv_rect=UV_GM_DARK,
    )

    return {
        "bar_y": bar_y + 0.045,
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

    print("Generating 2048x2048 PBR texture sets...")
    hull_alb, hull_nrm, hull_orm = gen_cloudcar_hull_maps(tex_dir, size=2048)
    gm_alb, gm_nrm, gm_orm = gen_cloudcar_gunmetal_maps(tex_dir, size=2048)
    emi_alb, emi_emi = gen_cloudcar_emissive_maps(tex_dir, size=512)

    mats = [
        make_pbr_material(
            "Cloudcar_Hull", hull_alb, hull_nrm, hull_orm,
            nrm_strength=1.18, coat_weight=0.14, coat_roughness=0.28,
        ),
        make_pbr_material(
            "Cloudcar_Gunmetal", gm_alb, gm_nrm, gm_orm,
            nrm_strength=1.15,
        ),
        make_pbr_material(
            "Cloudcar_EmissiveGlow", alb_path=emi_alb, emi_path=emi_emi,
            metallic=0.08, roughness=0.18, emi_str=5.4,
        ),
        make_pbr_material(
            "Cloudcar_CanopyGlass",
            base_color=(0.04, 0.06, 0.09, 1.0),
            metallic=0.14, roughness=0.04,
            coat_weight=1.0, coat_roughness=0.02,
            alpha=0.42, is_glass=True,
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
    # Matches scripts/autoload/ship_catalog.gd instantiate_glb() line 2982-3026!
    # ------------------------------------------------------------------
    # Re-import fresh GLB so bounds reflect exact exported vertices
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
            # Blender world vertex (bx, by, bz)
            p = mw @ v.co
            bmin.x = min(bmin.x, p.x); bmin.y = min(bmin.y, p.y); bmin.z = min(bmin.z, p.z)
            bmax.x = max(bmax.x, p.x); bmax.y = max(bmax.y, p.y); bmax.z = max(bmax.z, p.z)
            # glTF Y-up: (gx, gy, gz) = (bx, bz, -by)
            # After Godot rot_y = 180.0 deg: (rx, ry, rz) = (-gx, gy, -gz) = (-bx, bz, +by)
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
    can_stbd = to_godot_norm(muzzle_stbd.x, muzzle_stbd.y, muzzle_stbd.z)  # Godot +X (Right/Starboard)
    can_port = to_godot_norm(muzzle_port.x, muzzle_port.y, muzzle_port.z)  # Godot -X (Left/Port)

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
    scene.view_settings.exposure = 0.28

    # Rich Bespin sunset-studio atmosphere (deep neutral-slate studio backdrop with subtle warm bounce)
    world = bpy.data.worlds.new("CloudCarStudioWorld")
    scene.world = world
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.09, 0.10, 0.13, 1.0)
        bg.inputs["Strength"].default_value = 0.95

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
    tgt = (0.0, -1.2, 0.6)
    # 3-point studio softbox rig + subtle warm Bespin cloud under-bounce
    add_area(
        "KeySoftbox",
        (math.cos(az + 0.52) * 14.0, math.sin(az + 0.52) * 14.0 - 1.2, 10.5),
        tgt, 5200.0, 9.0, 9.0, (1.00, 0.96, 0.90),
    )
    add_area(
        "FillSoftbox",
        (math.cos(az - 1.30) * 13.0, math.sin(az - 1.30) * 13.0 - 1.2, 5.5),
        tgt, 2100.0, 10.0, 7.0, (0.76, 0.86, 1.00),
    )
    add_area(
        "RimSoftbox",
        (math.cos(az + 2.70) * 13.0, math.sin(az + 2.70) * 13.0 - 1.2, 8.0),
        tgt, 3400.0, 8.0, 6.0, (0.94, 0.96, 1.00),
    )
    add_area(
        "BespinUnderBounce",
        (math.cos(az + 0.15) * 10.0, math.sin(az + 0.15) * 10.0 - 1.2, -5.5),
        tgt, 1450.0, 12.0, 10.0, (1.00, 0.72, 0.52),
    )


def _scene_mesh_bounds():
    bmin = Vector((1e9, 1e9, 1e9))
    bmax = Vector((-1e9, -1e9, -1e9))
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH":
            continue
        for corner in obj.bound_box:
            wc = obj.matrix_world @ Vector(corner)
            bmin.x = min(bmin.x, wc.x); bmin.y = min(bmin.y, wc.y); bmin.z = min(bmin.z, wc.z)
            bmax.x = max(bmax.x, wc.x); bmax.y = max(bmax.y, wc.y); bmax.z = max(bmax.z, wc.z)
    center = (bmin + bmax) * 0.5
    size = bmax - bmin
    radius = max(0.5, size.length * 0.5)
    return bmin, bmax, center, size, radius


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

    # Panel 1: Hero Front-Left 3/4 (Exact Ref 6 uploaded_media_5 angle, full pods framed cleanly!)
    p1 = os.path.join(tmp_dir, "panel_01_hero.png")
    _render_single_view(
        glb_path, p1,
        cam_pos=(8.2, -13.6, 6.4),
        target=(0.0, -1.55, 0.45),
        lens=48.0, res=(800, 426),
    )

    # Panel 2: Rear-Right 3/4 (Twin stacked glowing cyan-white ion thruster bars + aft cowlings!)
    p2 = os.path.join(tmp_dir, "panel_02_rear.png")
    _render_single_view(
        glb_path, p2,
        cam_pos=(-6.6, 10.6, 3.8),
        target=(0.0, -0.75, 0.52),
        lens=48.0, res=(800, 426),
    )

    # Panel 3: Split Front Orthographic (left half) + Top Orthographic (right half) matching Ref 4!
    p3_front = os.path.join(tmp_dir, "panel_03a_front_ortho.png")
    _render_single_view(
        glb_path, p3_front,
        cam_pos=(0.0, -16.0, 0.68),
        target=(0.0, 0.0, 0.68),
        ortho_scale=9.2, res=(400, 426),
    )
    p3_top = os.path.join(tmp_dir, "panel_03b_top_ortho.png")
    _render_single_view(
        glb_path, p3_top,
        cam_pos=(0.0, -1.45, 16.0),
        target=(0.0, -1.45, 0.0),
        ortho_scale=9.6, res=(400, 426),
    )

    # Panel 4: Tight Detail Close-Up on Central Engine Nacelle Louvers/Cooling Fins +
    # Port Canopy Greenhouse/Seat + Smooth Sculpted Outer-Forward Laser Gun Bay!
    p4 = os.path.join(tmp_dir, "panel_04_closeup.png")
    _render_single_view(
        glb_path, p4,
        cam_pos=(5.8, -7.4, 3.6),
        target=(1.50, -0.95, 0.72),
        lens=48.0, res=(800, 426),
    )

    # Assemble 1600x900 2x2 studio contact sheet (800x426 tiles + 48px header = 1600x900)
    tile_w, tile_h = 800, 426
    hdr_h = 48
    sheet = Image.new("RGB", (1600, 900), (10, 12, 18))
    draw = ImageDraw.Draw(sheet)
    try:
        font_hdr = ImageFont.truetype("arial.ttf", 20)
        font_lbl = ImageFont.truetype("arial.ttf", 14)
        font_sub = ImageFont.truetype("arial.ttf", 13)
    except Exception:
        font_hdr = ImageFont.load_default()
        font_lbl = ImageFont.load_default()
        font_sub = ImageFont.load_default()

    gc = stats.get("godot_coords", {})
    sz = gc.get("blender_size_m", [0, 0, 0])
    hdr_txt = (
        f"OMEGA SQUADRONS v0.24.8 -- STORM IV TWIN-POD CLOUD CAR | "
        f"{stats.get('tris', 0):,} tris | {stats.get('size_mb', 0):.2f} MB | "
        f"{sz[0]:.2f}m x {sz[1]:.2f}m x {sz[2]:.2f}m"
    )
    draw.rectangle([0, 0, 1600, hdr_h], fill=(16, 20, 28))
    draw.text((16, 13), hdr_txt, fill=(242, 234, 224), font=font_hdr)

    # Stitch Panel 3 split ortho
    im3 = Image.new("RGB", (tile_w, tile_h), (14, 16, 22))
    im3_l = Image.open(p3_front).convert("RGB").resize((400, tile_h), Image.LANCZOS)
    im3_r = Image.open(p3_top).convert("RGB").resize((400, tile_h), Image.LANCZOS)
    im3.paste(im3_l, (0, 0))
    im3.paste(im3_r, (400, 0))
    p3_comb = os.path.join(tmp_dir, "panel_03_ortho.png")
    im3.save(p3_comb, format="PNG")

    panel_entries = [
        ("1. HERO FRONT 3/4 -- Battlefront/ILM Silhouette, Nose Cap & Laser Bay", p1),
        ("2. REAR 3/4 -- Dual Stacked Glowing Cyan Ion Bars & Aft Pod Cowls", p2),
        ("3. FRONT ORTHOGRAPHIC (Left) & TOP ORTHOGRAPHIC (Right) -- Spec Proportions", p3_comb),
        ("4. MACRO CLOSE-UP -- Intake Louvers, Radiator Fins, Canopy Seat & Gun Bay", p4),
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
        if idx == 2:
            draw.line([(x0 + 400, y0 + 26), (x0 + 400, y0 + tile_h)], fill=(70, 82, 102), width=2)
        draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + tile_h - 1], outline=(62, 72, 90), width=2)

    sheet.save(sheet_out, format="PNG", optimize=True)
    print(f"RENDERED 4-PANEL STUDIO CONTACT SHEET: {sheet_out} ({sheet.width}x{sheet.height})")


def main():
    repo_root, sheet_out, skip_render = parse_args()
    tmp_dir = os.path.join(repo_root, "tools", "_tmp_cloud_car_v0248")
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
    print("CLOUD_CAR_EXTERIOR_V0248_OK")


if __name__ == "__main__":
    main()
