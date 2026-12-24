#!/usr/bin/env python3
"""
Build TWO Film-Reference AAA Episode III CIS Sabotage Assets for Omega Squadrons v0.24.3
in Blender 5.3.1 (Star Wars Episode III: Revenge of the Sith):

  1. assets/env/buzz_droid_aaa.glb
     - Pistoeka Sabotage Droid ("Buzz Droid"), ~1.15m unfolded width, ~0.92m height,
       magnetic spider feet resting at Z = 0.0 (core center at Z = 0.42m),
       14,000 - 24,000 tris, <= 2.5 MB packed GLB.
     - EXACT articulated 11-object parent-child hierarchy for live Godot GDScript animation:
         BuzzDroid_Core (root at (0, 0, 0.42))
           |-- Shell_Left     (pivot (-0.14, -0.02, 0.08) local)
           |-- Shell_Right    (pivot (+0.14, -0.02, 0.08) local)
           |-- Arm_Saw_L      (pivot (-0.14,  0.06, -0.08) local)
           |     `-- Saw_Blade (pivot at saw hub center local; spin axis = local X)
           |-- Arm_Pincer_R   (pivot (+0.14,  0.06, -0.08) local)
           |-- Arm_Drill_C    (pivot ( 0.00,  0.14, -0.14) local)
           |-- Ventral_Drill  (pivot ( 0.00,  0.02, -0.18) local; spin axis = local Z -> Godot Y)
           |-- Leg_L          (pivot (-0.15, -0.06, -0.10) local)
           |-- Leg_R          (pivot (+0.15, -0.06, -0.10) local)
           `-- Leg_Rear       (pivot ( 0.00, -0.16, -0.08) local)
     - Forward (+Y Blender -> -Z glTF/Godot), Up (+Z Blender -> +Y glTF/Godot), Right (+X).

  2. assets/env/discord_missile_aaa.glb
     - Episode III CIS Pistoeka Discord Missile, ~1.80m long along +Y forward
       (-Z glTF/Godot), 3,500 - 7,000 tris, <= 1.0 MB packed GLB.

Re-imports BOTH exported GLBs fresh into Blender 5.3 EEVEE (AgX) and renders a
4-panel 1600x900 studio contact sheet for visual verification against film reference.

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
    r"\scratch\v0243_buzz_droid_studio.png"
)


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    sheet_out = DEFAULT_SHEET_OUT
    only_set = None
    skip_render = False
    i = 0
    while i < len(argv):
        if argv[i] == "--out-root" and i + 1 < len(argv):
            repo_root = os.path.abspath(argv[i + 1])
            i += 2
        elif argv[i] == "--sheet-out" and i + 1 < len(argv):
            sheet_out = os.path.abspath(argv[i + 1])
            i += 2
        elif argv[i] == "--only" and i + 1 < len(argv):
            only_set = {x.strip() for x in argv[i + 1].split(",") if x.strip()}
            i += 2
        elif argv[i] == "--skip-render":
            skip_render = True
            i += 1
        else:
            i += 1
    return repo_root, sheet_out, only_set, skip_render


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ===========================================================================
# 1. Procedural Vectorized PBR Texture Synthesis (NumPy + PIL)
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


def _aniso_noise(size, period_x=48, period_y=6, seed=71):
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


def _draw_scratches(size, count, seed=42, width_range=(1, 2), alpha_val=1.0):
    rng = np.random.RandomState(seed)
    img = Image.new("L", (size, size), 0)
    dr = ImageDraw.Draw(img)
    for _ in range(count):
        x0 = rng.randint(0, size)
        y0 = rng.randint(0, size)
        ang = rng.uniform(0.0, math.tau)
        length = rng.uniform(size * 0.02, size * 0.16)
        x1 = int(x0 + math.cos(ang) * length)
        y1 = int(y0 + math.sin(ang) * length)
        w = rng.randint(width_range[0], width_range[1] + 1)
        val = int(rng.uniform(110, 255) * alpha_val)
        dr.line([(x0, y0), (x1, y1)], fill=val, width=w)
        # Wrap horizontally so seam is clean
        if x1 >= size:
            dr.line([(x0 - size, y0), (x1 - size, y1)], fill=val, width=w)
        elif x1 < 0:
            dr.line([(x0 + size, y0), (x1 + size, y1)], fill=val, width=w)
    return np.asarray(img, dtype=np.float32) / 255.0


def gen_buzz_shell_outer_maps(tmp_dir, size=1024):
    """
    Film-reference outer clamshell carapace texture mapped directly to spherical (u=theta, v=phi):
      - v in [0.00, 0.37]: heavy weathered dark charcoal / soot-black dome cap
      - v in [0.37, 0.86]: iconic CIS weathered olive-mustard yellow band with
        crenellated stepped dark-charcoal barcode teeth along BOTH borders,
        diagonal battle scratches, scorch grime, and chipped bare metal!
      - v in [0.86, 1.00]: dark charcoal scalloped rim trim with tiny yellow warning triangles.
    """
    u = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    # Note: image row 0 is top (v=1 in Blender UV), row size-1 is bottom (v=0 in Blender UV)
    vv, uu = np.meshgrid(1.0 - v, u, indexing="ij")

    fbm1 = _fbm_tileable(size, 6, 5, seed=101)
    fbm2 = _fbm_tileable(size, 18, 4, seed=211)
    grime = _aniso_noise(size, 24, 9, seed=313)
    scratches_fine = _draw_scratches(size, 260, seed=401, width_range=(1, 1), alpha_val=0.85)
    scratches_heavy = _draw_scratches(size, 95, seed=409, width_range=(1, 3), alpha_val=1.0)

    # Crenellated stepped tooth border between charcoal dome cap and olive-yellow band
    # Produces irregular rectangular barcode teeth jutting into the yellow zone (Ref 0 & Ref 2!)
    tooth_u = (uu * 42.0).astype(np.int64)
    tooth_h1 = _hash2(tooth_u, np.zeros_like(tooth_u), seed=503)
    tooth_h2 = _hash2((uu * 14.0).astype(np.int64), np.ones_like(tooth_u), seed=509)
    cap_teeth = np.where(tooth_h1 > 0.62, 0.045 + 0.045 * tooth_h2, 0.0)
    cap_teeth += np.where(tooth_h1 > 0.86, 0.055, 0.0)

    # Lower rim border teeth jutting upward from the scalloped charcoal rim
    tooth_u2 = (uu * 38.0).astype(np.int64)
    tooth_r1 = _hash2(tooth_u2, np.full_like(tooth_u2, 7), seed=521)
    tooth_r2 = _hash2((uu * 16.0).astype(np.int64), np.full_like(tooth_u2, 3), seed=541)
    rim_teeth = np.where(tooth_r1 > 0.58, 0.040 + 0.048 * tooth_r2, 0.0)
    rim_teeth += np.where(tooth_r1 > 0.85, 0.052, 0.0)

    # Paint mask: 1.0 = olive-mustard yellow CIS paint, 0.0 = dark charcoal armor
    # Matches Ref 0/1/2 exact two-tone split: bold dark-charcoal rear/outer dome cap (v < 0.45)
    # + wide weathered CIS olive-mustard yellow band (0.45..0.85) + charcoal scalloped rim (v > 0.85)!
    upper_edge = 0.45 + cap_teeth + (fbm2 - 0.5) * 0.012
    lower_edge = 0.85 - rim_teeth + (fbm2 - 0.5) * 0.012
    yellow_mask = ((vv > upper_edge) & (vv < lower_edge)).astype(np.float32)

    # Crisp edge wear & scratch chipping (no blobby spots -- authentic scratched metallic wear!)
    chip_noise = fbm2 * 0.72 + fbm1 * 0.28
    chipped_off = ((chip_noise < 0.20) | (scratches_heavy > 0.58)).astype(np.float32)
    near_border = (
        (np.abs(vv - upper_edge) < 0.022) | (np.abs(vv - lower_edge) < 0.022)
    ).astype(np.float32)
    chipped_off = np.clip(chipped_off + near_border * (fbm2 > 0.62).astype(np.float32), 0.0, 1.0)
    paint_cov = np.clip(yellow_mask * (1.0 - chipped_off * 0.85), 0.0, 1.0)

    # Dark charcoal armor color (weathered soot-black gunmetal)
    dark_base = np.zeros((size, size, 3), dtype=np.float32)
    c_mod = 0.78 + 0.38 * fbm1
    dark_base[:, :, 0] = 0.075 * c_mod
    dark_base[:, :, 1] = 0.080 * c_mod
    dark_base[:, :, 2] = 0.088 * c_mod

    # Olive-mustard CIS yellow paint (Ref 0/1/2: muted weathered ochre-yellow, NOT neon!)
    yel_base = np.zeros((size, size, 3), dtype=np.float32)
    y_mod = 0.82 + 0.28 * fbm1 - 0.18 * (grime - 0.5)
    yel_base[:, :, 0] = np.clip(0.56 * y_mod, 0.18, 0.76)
    yel_base[:, :, 1] = np.clip(0.52 * y_mod, 0.17, 0.70)
    yel_base[:, :, 2] = np.clip(0.11 * y_mod + 0.04 * fbm2, 0.04, 0.24)

    # Subtle weathered tonal patches & soot streaks across yellow band
    soot = np.clip((fbm1 - 0.58) * 1.9, 0.0, 0.55)
    yel_base *= (1.0 - soot[:, :, None] * 0.52)

    albedo = dark_base * (1.0 - paint_cov[:, :, None]) + yel_base * paint_cov[:, :, None]

    # Radial panel seam grooves on the dome shell (8 meridional seams + 2 latitude seams)
    seam_u = np.abs(((uu * 8.0 + 0.5) % 1.0) - 0.5) < 0.0055
    seam_v = (np.abs(vv - 0.35) < 0.004) | (np.abs(vv - 0.60) < 0.0035) | (np.abs(vv - 0.84) < 0.004)
    seams = (seam_u | seam_v).astype(np.float32)
    albedo *= (1.0 - seams[:, :, None] * 0.48)

    # Diagonal metallic edge scratches & bare steel glint along scratches
    bare_metal = np.clip(scratches_fine * 0.65 + scratches_heavy * 0.85, 0.0, 1.0)
    metal_col = np.array([0.42, 0.44, 0.48], dtype=np.float32)
    albedo = albedo * (1.0 - bare_metal[:, :, None] * 0.55) + metal_col[None, None, :] * (bare_metal[:, :, None] * 0.55)

    # Paint crisp tiny yellow stencil warning triangles & tick marks on the dark rim band (Ref 0 & Ref 2!)
    pil_alb = Image.fromarray(np.clip(albedo * 255.0, 0, 255).astype(np.uint8), mode="RGB")
    dr = ImageDraw.Draw(pil_alb)
    for k in range(12):
        cx = int(((k + 0.35) / 12.0) * size)
        cy = int((1.0 - 0.90) * size)  # v = 0.90 inside dark charcoal rim band
        r = max(5, size // 128)
        tri = [(cx, cy - r), (cx - r, cy + r), (cx + r, cy + r)]
        dr.polygon(tri, outline=(196, 182, 58), fill=(115, 108, 34))
        # Tiny stencil hash bars beside triangle
        for j in range(3):
            bx = cx + r + 5 + j * 4
            dr.rectangle([bx, cy - r + 2, bx + 2, cy + r - 2], fill=(175, 164, 52))
    # Small dark square rivet dots inside the yellow zone
    for k in range(16):
        rx = int(((k + 0.5) / 16.0) * size)
        for rv in (0.48, 0.72):
            ry = int((1.0 - rv) * size)
            dr.rectangle([rx - 3, ry - 3, rx + 3, ry + 3], fill=(24, 26, 30))
    albedo = np.asarray(pil_alb, dtype=np.float32) / 255.0

    # Height map -> Normal map
    height = (
        0.50
        + 0.08 * paint_cov
        - 0.22 * seams
        - 0.14 * bare_metal
        + 0.06 * (fbm2 - 0.5)
    )
    normal_u8 = _height_to_normal(height, strength=3.6)

    # ORM: R=AO, G=Roughness, B=Metallic
    ao = np.clip(1.0 - 0.55 * seams - 0.18 * soot, 0.30, 1.0)
    rough = np.clip(
        (0.46 + 0.18 * fbm1) * paint_cov
        + (0.34 + 0.16 * fbm2) * (1.0 - paint_cov)
        - 0.18 * bare_metal,
        0.16,
        0.82,
    )
    metal = np.clip(
        0.18 * paint_cov + 0.72 * (1.0 - paint_cov) + 0.26 * bare_metal,
        0.10,
        0.95,
    )
    orm = np.stack((ao, rough, metal), axis=-1)

    p_alb = os.path.join(tmp_dir, "buzz_shell_outer_albedo.png")
    p_nrm = os.path.join(tmp_dir, "buzz_shell_outer_normal.png")
    p_orm = os.path.join(tmp_dir, "buzz_shell_outer_orm.png")
    _save_rgb(albedo, p_alb)
    _save_rgb(normal_u8, p_nrm)
    _save_rgb(orm, p_orm)
    return p_alb, p_nrm, p_orm


def gen_buzz_shell_inner_hex_maps(tmp_dir, size=1024):
    """
    Film-reference concave clamshell interior: bright brushed silver-grey hexagonal
    honeycomb cellular grid with raised beveled dark-edged hex walls (Ref 0 & Ref 2!).
    Mapped with polar azimuthal UV so hexagons stay uniform across the hemisphere!
    """
    coords = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    gy, gx = np.meshgrid(coords, coords, indexing="ij")

    # Vectorized exact regular hexagonal grid SDF
    # Scale determines how many hex cells span the dome diameter (~7-8 across diameter, matching Ref 0!)
    scale = 7.6
    px = (gx - 0.5) * scale
    py = (gy - 0.5) * scale
    s3 = math.sqrt(3.0)
    # Two offset rectangular grids -> pick nearest hex center
    rx = 1.0
    ry = s3
    ax = (px % rx) - 0.5 * rx
    ay = (py % ry) - 0.5 * ry
    bx = ((px - 0.5 * rx) % rx) - 0.5 * rx
    by = ((py - 0.5 * ry) % ry) - 0.5 * ry
    da = ax * ax + ay * ay
    db = bx * bx + by * by
    use_a = da < db
    lx = np.where(use_a, ax, bx)
    ly = np.where(use_a, ay, by)

    # Exact hexagon edge distance (0 at cell center, 0.5 at hex boundary wall)
    alx = np.abs(lx)
    aly = np.abs(ly)
    hex_dist = np.maximum(alx, 0.5 * alx + (s3 * 0.5) * aly)
    # Distance to hex wall (0 at wall center, positive inside cell)
    wall_d = np.clip(0.50 - hex_dist, 0.0, 0.50)

    # Raised rib profile + beveled chamfer slope into recessed shiny hex dish
    rib_top = np.clip((0.055 - wall_d) / 0.025, 0.0, 1.0)
    rib_bevel = np.clip((0.095 - wall_d) / 0.060, 0.0, 1.0)
    cell_dish = np.clip(wall_d / 0.42, 0.0, 1.0)

    fbm = _fbm_tileable(size, 10, 4, seed=601)
    grain = _aniso_noise(size, 64, 10, seed=613)

    # Radial vignette darkening slightly toward very rim & deep corner crevices
    rad = np.sqrt((gx - 0.5) ** 2 + (gy - 0.5) ** 2) * 2.0
    rim_shadow = np.clip(1.0 - np.clip((rad - 0.78) * 1.4, 0.0, 0.35), 0.62, 1.0)

    # Bright silver-grey metallic hex cells contrasting against dark chamfered honeycomb walls!
    cell_lum = (0.64 + 0.14 * cell_dish + 0.08 * (fbm - 0.5) + 0.04 * (grain - 0.5)) * rim_shadow
    rib_lum = (0.14 + 0.05 * fbm) * rim_shadow
    lum = cell_lum * (1.0 - rib_bevel * 0.68) + rib_lum * (rib_bevel * 0.68)
    # Crisp bright specular highlight right along inner bevel lip
    lum = np.clip(lum - 0.10 * rib_top, 0.06, 0.90)

    albedo = np.stack((lum * 0.97, lum * 0.99, lum * 1.03), axis=-1)

    # Strong height map for sculpted 3D honeycomb depth in normal map
    height = (
        0.30
        + 0.48 * rib_bevel
        + 0.14 * rib_top
        - 0.08 * cell_dish
        + 0.025 * (fbm - 0.5)
    )
    normal_u8 = _height_to_normal(height, strength=5.2)

    ao = np.clip(0.98 - 0.42 * (rib_bevel * (1.0 - rib_top)) - 0.14 * (1.0 - rim_shadow), 0.35, 1.0)
    rough = np.clip(0.24 + 0.22 * rib_bevel + 0.08 * fbm, 0.18, 0.62)
    metal = np.clip(0.88 - 0.24 * rib_top, 0.55, 0.94)
    orm = np.stack((ao, rough, metal), axis=-1)

    p_alb = os.path.join(tmp_dir, "buzz_shell_inner_hex_albedo.png")
    p_nrm = os.path.join(tmp_dir, "buzz_shell_inner_hex_normal.png")
    p_orm = os.path.join(tmp_dir, "buzz_shell_inner_hex_orm.png")
    _save_rgb(albedo, p_alb)
    _save_rgb(normal_u8, p_nrm)
    _save_rgb(orm, p_orm)
    return p_alb, p_nrm, p_orm


def gen_buzz_gunmetal_maps(tmp_dir, size=1024):
    """
    Weathered brushed titanium-gunmetal steel for core chassis, arms, legs,
    magnetic feet, thruster cones & linkages (Ref 0/1/2!).
    """
    fbm1 = _fbm_tileable(size, 8, 5, seed=701)
    fbm2 = _fbm_tileable(size, 24, 4, seed=709)
    brush = _aniso_noise(size, 96, 12, seed=719)
    scratches = _draw_scratches(size, 220, seed=733, width_range=(1, 2), alpha_val=0.8)

    u = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    vv, uu = np.meshgrid(v, u, indexing="ij")

    # Crisp panel plating grid with slight per-panel metallic tone variation
    gx = (uu * 6.0).astype(np.int64)
    gy = (vv * 6.0).astype(np.int64)
    panel_tone = _hash2(gx, gy, seed=743)
    seam_x = np.abs(((uu * 6.0 + 0.5) % 1.0) - 0.5) < 0.007
    seam_y = np.abs(((vv * 6.0 + 0.5) % 1.0) - 0.5) < 0.007
    seams = (seam_x | seam_y).astype(np.float32)

    # Rivets near panel corners
    fx = (uu * 6.0) % 1.0
    fy = (vv * 6.0) % 1.0
    riv_d = np.minimum(
        np.minimum(np.hypot(fx - 0.08, fy - 0.08), np.hypot(fx - 0.92, fy - 0.08)),
        np.minimum(np.hypot(fx - 0.08, fy - 0.92), np.hypot(fx - 0.92, fy - 0.92)),
    )
    rivets = (riv_d < 0.028).astype(np.float32)

    # Brushed weathered silver-titanium gunmetal matching Ref 0 & Ref 2 chassis contrast
    base_v = 0.44 + 0.14 * panel_tone + 0.12 * (fbm1 - 0.5) + 0.07 * (brush - 0.5)
    grime = np.clip((fbm2 - 0.58) * 2.1, 0.0, 0.50)
    base_v = base_v * (1.0 - grime * 0.38) * (1.0 - seams * 0.55) - rivets * 0.10
    base_v = np.clip(base_v + scratches * 0.20, 0.08, 0.82)

    albedo = np.stack((base_v * 0.96, base_v * 0.98, base_v * 1.02), axis=-1)

    height = (
        0.50
        + 0.04 * panel_tone
        - 0.24 * seams
        - 0.12 * rivets
        - 0.08 * scratches
        + 0.03 * (brush - 0.5)
    )
    normal_u8 = _height_to_normal(height, strength=3.4)

    ao = np.clip(1.0 - 0.52 * seams - 0.22 * rivets - 0.18 * grime, 0.28, 1.0)
    rough = np.clip(0.30 + 0.16 * grime + 0.08 * fbm1 - 0.12 * scratches, 0.16, 0.68)
    metal = np.clip(0.84 - 0.22 * grime + 0.10 * scratches, 0.52, 0.95)
    orm = np.stack((ao, rough, metal), axis=-1)

    p_alb = os.path.join(tmp_dir, "buzz_gunmetal_albedo.png")
    p_nrm = os.path.join(tmp_dir, "buzz_gunmetal_normal.png")
    p_orm = os.path.join(tmp_dir, "buzz_gunmetal_orm.png")
    _save_rgb(albedo, p_alb)
    _save_rgb(normal_u8, p_nrm)
    _save_rgb(orm, p_orm)
    return p_alb, p_nrm, p_orm


def gen_buzz_dark_steel_maps(tmp_dir, size=512):
    """Dark blackened steel for ventral spike, pistons, bezels & inner brackets."""
    fbm = _fbm_tileable(size, 8, 4, seed=801)
    brush = _aniso_noise(size, 48, 8, seed=811)
    scratches = _draw_scratches(size, 90, seed=821, width_range=(1, 1), alpha_val=0.7)

    v = np.clip(0.085 + 0.04 * (fbm - 0.5) + 0.025 * (brush - 0.5) + 0.12 * scratches, 0.03, 0.35)
    albedo = np.stack((v * 0.96, v * 0.98, v * 1.04), axis=-1)
    normal_u8 = _height_to_normal(0.5 + 0.05 * brush - 0.08 * scratches, strength=2.6)
    ao = np.clip(0.95 - 0.12 * fbm, 0.65, 1.0)
    rough = np.clip(0.30 + 0.14 * fbm - 0.10 * scratches, 0.18, 0.58)
    metal = np.clip(0.86 + 0.08 * scratches, 0.72, 0.96)
    orm = np.stack((ao, rough, metal), axis=-1)

    p_alb = os.path.join(tmp_dir, "buzz_dark_steel_albedo.png")
    p_nrm = os.path.join(tmp_dir, "buzz_dark_steel_normal.png")
    p_orm = os.path.join(tmp_dir, "buzz_dark_steel_orm.png")
    _save_rgb(albedo, p_alb)
    _save_rgb(normal_u8, p_nrm)
    _save_rgb(orm, p_orm)
    return p_alb, p_nrm, p_orm


def gen_buzz_saw_steel_maps(tmp_dir, size=512):
    """Radial brushed high-carbon cutting steel for the circular buzz-saw blade."""
    c = np.linspace(-1.0, 1.0, size, dtype=np.float32)
    yy, xx = np.meshgrid(c, c, indexing="ij")
    rr = np.sqrt(xx * xx + yy * yy)
    ang = np.arctan2(yy, xx)

    # Concentric radial lathe machining streaks + heat-tempered outer tooth edge
    rings = 0.5 + 0.5 * np.sin(rr * 88.0 + 0.6 * np.sin(ang * 6.0))
    fbm = _fbm_tileable(size, 10, 4, seed=851)
    edge_glint = np.clip((rr - 0.72) / 0.25, 0.0, 1.0)

    lum = np.clip(0.46 + 0.10 * rings + 0.08 * (fbm - 0.5) + 0.18 * edge_glint, 0.22, 0.88)
    # Subtle warm heat-temper tint right near the cutting teeth
    r_c = lum * (1.0 + 0.06 * edge_glint)
    g_c = lum * (1.0 + 0.01 * edge_glint)
    b_c = lum * (1.02 - 0.06 * edge_glint)
    albedo = np.clip(np.stack((r_c, g_c, b_c), axis=-1), 0.0, 1.0)

    normal_u8 = _height_to_normal(0.5 + 0.06 * rings + 0.03 * fbm, strength=2.4)
    ao = np.clip(0.95 - 0.18 * np.exp(-((rr - 0.26) / 0.05) ** 2), 0.65, 1.0)
    rough = np.clip(0.24 - 0.09 * edge_glint + 0.08 * fbm, 0.12, 0.42)
    metal = np.full_like(rr, 0.94)
    orm = np.stack((ao, rough, metal), axis=-1)

    p_alb = os.path.join(tmp_dir, "buzz_saw_albedo.png")
    p_nrm = os.path.join(tmp_dir, "buzz_saw_normal.png")
    p_orm = os.path.join(tmp_dir, "buzz_saw_orm.png")
    _save_rgb(albedo, p_alb)
    _save_rgb(normal_u8, p_nrm)
    _save_rgb(orm, p_orm)
    return p_alb, p_nrm, p_orm


def gen_buzz_eye_maps(tmp_dir, size=512):
    """
    Iconic 3-eye glowing crimson-orange photoreceptor texture (Ref 0/1/2!):
      - Outer dark glossy rim (r > 0.80)
      - Vivid crimson-red glowing outer ring (r ~ 0.62)
      - Dark concentric iris separator (r ~ 0.36)
      - Blazing orange-to-white-hot central optic core (r < 0.26)
    """
    c = np.linspace(-1.0, 1.0, size, dtype=np.float32)
    yy, xx = np.meshgrid(c, c, indexing="ij")
    rr = np.sqrt(xx * xx + yy * yy)

    # Outer glowing crimson ring (prominent in Ref 1 & Ref 2)
    ring_outer = np.exp(-((rr - 0.62) / 0.115) ** 2)
    # Soft warm crimson ambient halo inside cavity
    halo = np.exp(-((rr / 0.72) ** 2)) * 0.28
    # Blazing fiery orange inner core + white-hot pinpoint center
    core_orange = np.exp(-((rr / 0.23) ** 2))
    core_white = np.exp(-((rr / 0.105) ** 2))
    # Dark outer glass margin
    aperture = np.clip((0.92 - rr) / 0.10, 0.0, 1.0)

    er = np.clip((ring_outer * 1.15 + halo * 0.90 + core_orange * 1.35 + core_white * 1.00) * aperture, 0.0, 1.0)
    eg = np.clip((ring_outer * 0.14 + halo * 0.08 + core_orange * 0.56 + core_white * 0.92) * aperture, 0.0, 1.0)
    eb = np.clip((ring_outer * 0.02 + core_orange * 0.06 + core_white * 0.76) * aperture, 0.0, 1.0)
    emi = np.stack((er, eg, eb), axis=-1)

    # Dark glossy red-tinted lens albedo beneath emission
    alb = np.stack((0.08 + 0.35 * er, 0.02 + 0.12 * eg, 0.02 + 0.05 * eb), axis=-1)

    p_alb = os.path.join(tmp_dir, "buzz_eye_albedo.png")
    p_emi = os.path.join(tmp_dir, "buzz_eye_emissive.png")
    _save_rgb(alb, p_alb)
    _save_rgb(emi, p_emi)
    return p_alb, p_emi


def gen_discord_missile_maps(tmp_dir, size=1024):
    """
    Dedicated Episode III CIS Discord Missile PBR maps:
      - Payload Nosecone map (v=0 base -> v=1 blunt tip): weathered CIS olive-mustard
        yellow fairing, dark gunmetal blunt nose cap, 4 axial split-petal fairing seam
        lines with explosive-bolt hinges & CIS dark notch stencil accents!
      - Fuselage map (v=0 tail -> v=1 forward collar): brushed weathered gunmetal steel
        with bold CIS crimson-red & olive-mustard warhead ID bands, panel grooves & rivets!
      - Exhaust map: blazing orange-amber ion/rocket thruster core!
    """
    u = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)
    vv, uu = np.meshgrid(1.0 - v, u, indexing="ij")

    fbm1 = _fbm_tileable(size, 8, 5, seed=901)
    fbm2 = _fbm_tileable(size, 22, 4, seed=911)
    streak = _aniso_noise(size, 40, 6, seed=919)
    scratches = _draw_scratches(size, 180, seed=929, width_range=(1, 2), alpha_val=0.85)

    # --- 1. Payload Nose Fairing Texture ---
    # 4 axial split-petal seams at u = 0.0, 0.25, 0.50, 0.75
    petal_d = np.abs(((uu * 4.0 + 0.5) % 1.0) - 0.5)
    petal_seam = (petal_d < 0.012).astype(np.float32)
    petal_lip = ((petal_d >= 0.012) & (petal_d < 0.032)).astype(np.float32)

    # Nose zones: dark base collar (v<0.12), olive-yellow payload petals (0.12..0.82),
    # dark charcoal blunt armored impact nose cap (v>0.82)
    nose_yel = ((vv >= 0.12) & (vv <= 0.82)).astype(np.float32)
    # Crenellated dark charcoal accent band near v=0.22 and v=0.76
    band_dark = (
        ((vv >= 0.18) & (vv <= 0.24) & (petal_d > 0.10))
        | ((vv >= 0.74) & (vv <= 0.82))
    ).astype(np.float32)
    # Crimson hazard stripe right at fairing separation collar (v in 0.12..0.17)
    nose_crim = ((vv >= 0.12) & (vv < 0.17)).astype(np.float32)

    chip = ((fbm2 < 0.26) | (scratches > 0.62)).astype(np.float32)
    yel_cov = np.clip(nose_yel * (1.0 - band_dark) * (1.0 - nose_crim) * (1.0 - chip * 0.82), 0.0, 1.0)
    crim_cov = np.clip(nose_crim * (1.0 - chip * 0.72), 0.0, 1.0)

    c_dark = np.stack((0.11 + 0.05 * fbm1, 0.12 + 0.05 * fbm1, 0.13 + 0.06 * fbm1), axis=-1)
    c_yel = np.stack(
        (
            np.clip(0.55 + 0.14 * (fbm1 - 0.5) - 0.08 * (streak - 0.5), 0.20, 0.76),
            np.clip(0.50 + 0.13 * (fbm1 - 0.5) - 0.08 * (streak - 0.5), 0.18, 0.70),
            np.clip(0.11 + 0.05 * fbm2, 0.04, 0.22),
        ),
        axis=-1,
    )
    c_crim = np.stack((0.46 + 0.08 * fbm1, 0.085 + 0.03 * fbm1, 0.070 + 0.02 * fbm1), axis=-1)

    n_alb = c_dark * (1.0 - yel_cov[:, :, None] - crim_cov[:, :, None]) + c_yel * yel_cov[:, :, None] + c_crim * crim_cov[:, :, None]
    n_alb = n_alb * (1.0 - petal_seam[:, :, None] * 0.72) + petal_lip[:, :, None] * 0.04
    n_alb = np.clip(n_alb + scratches[:, :, None] * 0.22, 0.02, 0.90)

    n_height = 0.50 + 0.06 * yel_cov - 0.34 * petal_seam + 0.08 * petal_lip - 0.09 * scratches
    n_nrm = _height_to_normal(n_height, strength=4.0)
    n_ao = np.clip(1.0 - 0.65 * petal_seam - 0.14 * (1.0 - fbm1), 0.25, 1.0)
    n_rough = np.clip(0.42 * (yel_cov + crim_cov) + 0.30 * (1.0 - yel_cov - crim_cov) + 0.12 * fbm1 - 0.14 * scratches, 0.16, 0.74)
    n_metal = np.clip(0.22 * (yel_cov + crim_cov) + 0.80 * (1.0 - yel_cov - crim_cov) + 0.22 * scratches, 0.12, 0.95)
    n_orm = np.stack((n_ao, n_rough, n_metal), axis=-1)

    pn_alb = os.path.join(tmp_dir, "discord_nose_albedo.png")
    pn_nrm = os.path.join(tmp_dir, "discord_nose_normal.png")
    pn_orm = os.path.join(tmp_dir, "discord_nose_orm.png")
    _save_rgb(n_alb, pn_alb)
    _save_rgb(n_nrm, pn_nrm)
    _save_rgb(n_orm, pn_orm)

    # --- 2. Missile Fuselage Texture ---
    # Circumferential panel rings + crimson & mustard CIS ordnance bands
    seam_v = (
        (np.abs(vv - 0.16) < 0.006)
        | (np.abs(vv - 0.38) < 0.006)
        | (np.abs(vv - 0.58) < 0.006)
        | (np.abs(vv - 0.78) < 0.006)
        | (np.abs(vv - 0.92) < 0.006)
    ).astype(np.float32)
    seam_u = (np.abs(((uu * 4.0 + 0.5) % 1.0) - 0.5) < 0.006).astype(np.float32)
    h_seams = np.clip(seam_v + seam_u, 0.0, 1.0)

    band_crim = ((vv >= 0.66) & (vv <= 0.77)).astype(np.float32) * (1.0 - chip * 0.65)
    band_yel = ((vv >= 0.58) & (vv <= 0.64)).astype(np.float32) * (1.0 - chip * 0.65)
    band_dark_aft = (vv < 0.28).astype(np.float32)

    steel_v = 0.26 + 0.08 * (fbm1 - 0.5) + 0.05 * (streak - 0.5) - 0.10 * band_dark_aft
    c_steel = np.stack((steel_v * 0.96, steel_v * 0.99, steel_v * 1.05), axis=-1)

    h_alb = (
        c_steel * (1.0 - band_crim[:, :, None] - band_yel[:, :, None])
        + c_crim * band_crim[:, :, None]
        + c_yel * band_yel[:, :, None]
    )
    h_alb = h_alb * (1.0 - h_seams[:, :, None] * 0.55) + scratches[:, :, None] * 0.18
    h_alb = np.clip(h_alb, 0.03, 0.88)

    h_height = 0.50 - 0.28 * h_seams - 0.08 * scratches + 0.04 * (fbm2 - 0.5)
    h_nrm = _height_to_normal(h_height, strength=3.6)
    h_ao = np.clip(1.0 - 0.58 * h_seams - 0.16 * band_dark_aft, 0.28, 1.0)
    h_rough = np.clip(0.32 + 0.12 * (band_crim + band_yel) + 0.12 * fbm1 - 0.12 * scratches, 0.16, 0.70)
    h_metal = np.clip(0.86 - 0.55 * (band_crim + band_yel) + 0.15 * scratches, 0.22, 0.95)
    h_orm = np.stack((h_ao, h_rough, h_metal), axis=-1)

    ph_alb = os.path.join(tmp_dir, "discord_hull_albedo.png")
    ph_nrm = os.path.join(tmp_dir, "discord_hull_normal.png")
    ph_orm = os.path.join(tmp_dir, "discord_hull_orm.png")
    _save_rgb(h_alb, ph_alb)
    _save_rgb(h_nrm, ph_nrm)
    _save_rgb(h_orm, ph_orm)

    # --- 3. Glowing Orange-Amber Rocket/Ion Exhaust Texture ---
    es = 512
    ec = np.linspace(-1.0, 1.0, es, dtype=np.float32)
    ey, ex = np.meshgrid(ec, ec, indexing="ij")
    er = np.sqrt(ex * ex + ey * ey)
    outer_ring = np.exp(-((er - 0.68) / 0.14) ** 2)
    inner_core = np.exp(-((er / 0.42) ** 2))
    hot_center = np.exp(-((er / 0.20) ** 2))
    mask = np.clip((0.96 - er) / 0.10, 0.0, 1.0)
    ex_r = np.clip((outer_ring * 1.10 + inner_core * 1.25 + hot_center * 1.00) * mask, 0.0, 1.0)
    ex_g = np.clip((outer_ring * 0.34 + inner_core * 0.68 + hot_center * 0.94) * mask, 0.0, 1.0)
    ex_b = np.clip((outer_ring * 0.04 + inner_core * 0.18 + hot_center * 0.78) * mask, 0.0, 1.0)
    ex_emi = np.stack((ex_r, ex_g, ex_b), axis=-1)
    ex_alb = np.stack((0.15 + 0.55 * ex_r, 0.06 + 0.35 * ex_g, 0.02 + 0.18 * ex_b), axis=-1)

    pe_alb = os.path.join(tmp_dir, "discord_exhaust_albedo.png")
    pe_emi = os.path.join(tmp_dir, "discord_exhaust_emissive.png")
    _save_rgb(ex_alb, pe_alb)
    _save_rgb(ex_emi, pe_emi)

    return (pn_alb, pn_nrm, pn_orm), (ph_alb, ph_nrm, ph_orm), (pe_alb, pe_emi)


# ===========================================================================
# 2. Blender 5.3 PBR Material Factory (glTF-compliant ORM + Occlusion Node)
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
):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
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

    return mat


# ===========================================================================
# 3. High-Detail Hard-Surface BMesh Geometry Primitives
# ===========================================================================

def _apply_local_box_uv(faces, uv_layer, inv_xform, uv_scale=2.2):
    for f in faces:
        if not f.is_valid:
            continue
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            p = inv_xform @ lp.vert.co
            if az >= ax and az >= ay:
                lp[uv_layer].uv = (p.x * uv_scale + 0.5, p.y * uv_scale + 0.5)
            elif ax >= ay:
                lp[uv_layer].uv = (p.y * uv_scale + 0.5, p.z * uv_scale + 0.5)
            else:
                lp[uv_layer].uv = (p.x * uv_scale + 0.5, p.z * uv_scale + 0.5)


def add_beveled_box(
    bm, uv_layer, size_xyz, xform, mat_idx=0, bevel_w=0.004, segs=1, uv_scale=2.4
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
    _apply_local_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale=uv_scale)
    return faces


def add_tapered_prism(
    bm, uv_layer, poly_bot, poly_top, z0, z1, xform, mat_idx=0,
    side_mat_idx=None, bevel_w=0.004, segs=1, uv_scale=2.4,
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

    _apply_local_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale=uv_scale)
    return faces


def add_lathe(
    bm, uv_layer, profile_rz, segs=28, mat_idx=0, xform=None,
    cap_bot=True, cap_top=True, u_rep=1.0, v_scale=1.0,
    v_normalized=False, flip_normals=False, planar_radial_uv=False,
):
    if xform is None:
        xform = Matrix.Identity(4)
    max_r = max(1e-5, max(r for (r, _) in profile_rz))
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
    if v_normalized:
        v_vals = [va / v_tot for va in v_acc]
    else:
        v_vals = [va * v_scale for va in v_acc]

    faces = []
    for ri in range(len(rings) - 1):
        r0, r1 = rings[ri], rings[ri + 1]
        rad0, rad1 = profile_rz[ri][0], profile_rz[ri + 1][0]
        v0, v1 = v_vals[ri], v_vals[ri + 1]
        for s in range(segs):
            s1 = (s + 1) % segs
            a0 = math.tau * s / segs
            a1 = math.tau * s1 / segs
            quad = (
                (r0[s], r0[s1], r1[s1], r1[s])
                if not flip_normals
                else (r0[s1], r0[s], r1[s], r1[s1])
            )
            try:
                f = bm.faces.new(quad)
            except ValueError:
                continue
            f.material_index = mat_idx
            f.smooth = True
            if planar_radial_uv:
                k0 = 0.49 * (rad0 / max_r)
                k1 = 0.49 * (rad1 / max_r)
                uv_q = (
                    (0.5 + k0 * math.cos(a0), 0.5 + k0 * math.sin(a0)),
                    (0.5 + k0 * math.cos(a1), 0.5 + k0 * math.sin(a1)),
                    (0.5 + k1 * math.cos(a1), 0.5 + k1 * math.sin(a1)),
                    (0.5 + k1 * math.cos(a0), 0.5 + k1 * math.sin(a0)),
                )
                if flip_normals:
                    uv_q = (uv_q[1], uv_q[0], uv_q[3], uv_q[2])
            else:
                u0 = u_rep * (s / segs)
                u1 = u_rep * ((s + 1) / segs)
                uv_q = (
                    ((u0, v0), (u1, v0), (u1, v1), (u0, v1))
                    if not flip_normals
                    else ((u1, v0), (u0, v0), (u0, v1), (u1, v1))
                )
            for lp, uv_val in zip(f.loops, uv_q):
                lp[uv_layer].uv = uv_val
            faces.append(f)

    if cap_bot and profile_rz[0][0] > 1e-5:
        c_v = bm.verts.new(xform @ Vector((0.0, 0.0, profile_rz[0][1])))
        r0 = rings[0]
        k0 = 0.49 * (profile_rz[0][0] / max_r)
        for s in range(segs):
            s1 = (s + 1) % segs
            tri = (c_v, r0[s1], r0[s]) if not flip_normals else (c_v, r0[s], r0[s1])
            try:
                f = bm.faces.new(tri)
            except ValueError:
                continue
            f.material_index = mat_idx
            f.smooth = True
            a0 = math.tau * s / segs
            a1 = math.tau * s1 / segs
            uvs = [
                (0.5, 0.5),
                (0.5 + k0 * math.cos(a1), 0.5 + k0 * math.sin(a1)),
                (0.5 + k0 * math.cos(a0), 0.5 + k0 * math.sin(a0)),
            ]
            if flip_normals:
                uvs = [uvs[0], uvs[2], uvs[1]]
            for lp, uv_val in zip(f.loops, uvs):
                lp[uv_layer].uv = uv_val
            faces.append(f)

    if cap_top and profile_rz[-1][0] > 1e-5:
        c_v = bm.verts.new(xform @ Vector((0.0, 0.0, profile_rz[-1][1])))
        r_top = rings[-1]
        k1 = 0.49 * (profile_rz[-1][0] / max_r)
        for s in range(segs):
            s1 = (s + 1) % segs
            tri = (c_v, r_top[s], r_top[s1]) if not flip_normals else (c_v, r_top[s1], r_top[s])
            try:
                f = bm.faces.new(tri)
            except ValueError:
                continue
            f.material_index = mat_idx
            f.smooth = True
            a0 = math.tau * s / segs
            a1 = math.tau * s1 / segs
            uvs = [
                (0.5, 0.5),
                (0.5 + k1 * math.cos(a0), 0.5 + k1 * math.sin(a0)),
                (0.5 + k1 * math.cos(a1), 0.5 + k1 * math.sin(a1)),
            ]
            if flip_normals:
                uvs = [uvs[0], uvs[2], uvs[1]]
            for lp, uv_val in zip(f.loops, uvs):
                lp[uv_layer].uv = uv_val
            faces.append(f)

    return faces


def _align_z_matrix(p0, p1):
    """Build a 4x4 matrix centered at p0 whose local +Z points along (p1 - p0)."""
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


def add_strut_rod(bm, uv, p0, p1, r0, r1=None, segs=12, mat_idx=0, cap=True):
    if r1 is None:
        r1 = r0
    xf, length = _align_z_matrix(p0, p1)
    if length < 1e-5:
        return []
    return add_lathe(
        bm, uv, [(r0, 0.0), (r1, length)], segs=segs, mat_idx=mat_idx,
        xform=xf, cap_bot=cap, cap_top=cap, u_rep=1.0, v_scale=4.0,
    )


def add_strut_bar(bm, uv, p0, p1, wx, wy, mat_idx=0, bevel_w=0.0025, uv_scale=3.0):
    xf, length = _align_z_matrix(p0, p1)
    if length < 1e-5:
        return []
    return add_beveled_box(
        bm, uv, (wx, wy, length),
        xf @ Matrix.Translation((0.0, 0.0, length * 0.5)),
        mat_idx=mat_idx, bevel_w=bevel_w, segs=1, uv_scale=uv_scale,
    )


def add_joint_drum(bm, uv, center, axis_dir, radius, width, segs=16, mat_idx=0, mat_cap=None):
    if mat_cap is None:
        mat_cap = mat_idx
    c = Vector(center)
    a = Vector(axis_dir).normalized()
    p0 = c - a * (width * 0.5)
    p1 = c + a * (width * 0.5)
    xf, length = _align_z_matrix(p0, p1)
    b = min(radius * 0.18, length * 0.18)
    prof = [
        (radius * 0.82, 0.0),
        (radius, b),
        (radius, length - b),
        (radius * 0.82, length),
    ]
    add_lathe(
        bm, uv, prof, segs=segs, mat_idx=mat_idx, xform=xf,
        cap_bot=True, cap_top=True, u_rep=1.0, v_scale=5.0,
    )
    # Recessed axle bolt caps on both faces
    for z_end, sgn in ((0.0, -1.0), (length, 1.0)):
        add_lathe(
            bm, uv, [(radius * 0.42, z_end), (radius * 0.36, z_end + sgn * width * 0.10)],
            segs=10, mat_idx=mat_cap, xform=xf,
            cap_bot=(sgn < 0), cap_top=(sgn > 0), u_rep=1.0, v_scale=5.0,
        )


def add_loft_sections(bm, uv, sections, mat_idx=0, uv_scale=2.4, cap_ends=True):
    """
    Loft a closed polygon ring across a sequence of 3D rings (all same vertex count).
    Each entry in `sections` is a list of Vector points ordered CCW around the spine.
    """
    n_sec = len(sections)
    n_pts = len(sections[0])
    rings = [[bm.verts.new(Vector(p)) for p in sec] for sec in sections]
    faces = []
    for si in range(n_sec - 1):
        r0, r1 = rings[si], rings[si + 1]
        for i in range(n_pts):
            j = (i + 1) % n_pts
            try:
                f = bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
                f.material_index = mat_idx
                f.smooth = True
                faces.append(f)
            except ValueError:
                pass
    if cap_ends:
        try:
            f0 = bm.faces.new(list(reversed(rings[0])))
            f0.material_index = mat_idx
            f0.smooth = True
            faces.append(f0)
        except ValueError:
            pass
        try:
            f1 = bm.faces.new(rings[-1])
            f1.material_index = mat_idx
            f1.smooth = True
            faces.append(f1)
        except ValueError:
            pass
    _apply_local_box_uv(faces, uv, Matrix.Identity(4), uv_scale=uv_scale)
    return faces


def _wrap_angle(a):
    return (a + math.pi) % math.tau - math.pi


def add_buzz_clamshell(
    bm, uv, xform_dome, r_out=0.218, r_in=0.205,
    u_segs=80, v_segs=18, side=-1,
    mat_outer=0, mat_inner=1, mat_rim=2,
):
    """
    Build a film-reference Episode III Buzz Droid hemispherical clamshell pod
    with REAL sculpted 3-bay semicircular scalloped rim cutouts (Ref 0/1/2!),
    chamfered metallic rim wall thickness, spherical outer UV (yellow/black CIS
    crenellated band), and distortion-free polar-azimuthal inner honeycomb UV!

    Dome-local coords:
      +Z = outer dome pole (phi = 0)
      XY equator = open rim (phi = pi/2), concave cavity facing -Z
      +Y_dome = front/lower visible edge where the 3 bold scalloped cutouts sit!
    """
    # 3 bold scalloped semicircular cutouts centered around theta = pi/2 (+Y_dome)
    # Plus subtle secondary alignment notch on opposite rear lip for folding clearance
    scallop_center = math.pi * 0.5
    scallops = [
        (scallop_center - 0.86, 0.35, 0.25),   # upper-front scallop bay
        (scallop_center + 0.00, 0.45, 0.33),   # main central strut-clearance bay (largest!)
        (scallop_center + 0.86, 0.35, 0.25),   # lower-front scallop bay
    ]

    def phi_max_fn(theta):
        pm = math.pi * 0.505
        for tc, hw, dep in scallops:
            d = abs(_wrap_angle(theta - tc))
            if d < hw:
                # Crisp circular-arch scallop cutout with sharp cusps at edges
                cut = dep * math.sqrt(max(0.0, 1.0 - (d / hw) ** 2))
                pm = min(pm, math.pi * 0.505 - cut)
        return pm

    thetas = [math.tau * iu / u_segs for iu in range(u_segs)]
    phi_maxs = [phi_max_fn(th) for th in thetas]

    def sph_pt(rad, phi, th):
        sp = math.sin(phi)
        return xform_dome @ Vector((rad * sp * math.cos(th), rad * sp * math.sin(th), rad * math.cos(phi)))

    # Outer dome rings (iv = 1..v_segs) + outer pole
    v_pole_out = bm.verts.new(xform_dome @ Vector((0.0, 0.0, r_out)))
    out_rings = []
    for iv in range(1, v_segs + 1):
        tv = iv / float(v_segs)
        ring = []
        for iu in range(u_segs):
            phi = tv * phi_maxs[iu]
            ring.append(bm.verts.new(sph_pt(r_out, phi, thetas[iu])))
        out_rings.append((tv, ring))

    # Inner dome rings (iv = 1..v_segs) + inner pole
    v_pole_in = bm.verts.new(xform_dome @ Vector((0.0, 0.0, r_in)))
    in_rings = []
    for iv in range(1, v_segs + 1):
        tv = iv / float(v_segs)
        ring = []
        for iu in range(u_segs):
            phi = tv * phi_maxs[iu]
            ring.append(bm.verts.new(sph_pt(r_in, phi, thetas[iu])))
        in_rings.append((tv, ring))

    # Chamfered rim intermediate rings (crisp 3D beveled shell lip!)
    r_mid_o = r_out - (r_out - r_in) * 0.22
    r_mid_i = r_in + (r_out - r_in) * 0.22
    lip_out_ring = [
        bm.verts.new(sph_pt(r_mid_o, phi_maxs[iu] + 0.012, thetas[iu]))
        for iu in range(u_segs)
    ]
    lip_in_ring = [
        bm.verts.new(sph_pt(r_mid_i, phi_maxs[iu] + 0.012, thetas[iu]))
        for iu in range(u_segs)
    ]

    def outer_uv(phi, iu_f):
        # Map u around dome circumference (mirrored cleanly for right shell), v = phi / (pi/2)
        u_val = iu_f / float(u_segs)
        if side > 0:
            u_val = 1.0 - u_val
        v_val = min(0.995, phi / (math.pi * 0.505))
        return (u_val, v_val)

    def inner_hex_uv(phi, th):
        # Azimuthal equidistant projection -> 100% undistorted regular hexagons across dome!
        rn = (phi / (math.pi * 0.52)) * 0.48
        return (0.5 + rn * math.cos(th), 0.5 + rn * math.sin(th))

    # 1. Outer pole fan
    tv_first, r_first = out_rings[0]
    for iu in range(u_segs):
        iu1 = (iu + 1) % u_segs
        f = bm.faces.new((v_pole_out, r_first[iu], r_first[iu1]))
        f.material_index = mat_outer
        f.smooth = True
        uvs = [
            outer_uv(0.0, iu + 0.5),
            outer_uv(tv_first * phi_maxs[iu], iu),
            outer_uv(tv_first * phi_maxs[iu1], iu + 1),
        ]
        for lp, uv_val in zip(f.loops, uvs):
            lp[uv].uv = uv_val

    # 2. Outer dome quads
    for ri in range(len(out_rings) - 1):
        tv0, r0 = out_rings[ri]
        tv1, r1 = out_rings[ri + 1]
        for iu in range(u_segs):
            iu1 = (iu + 1) % u_segs
            f = bm.faces.new((r0[iu], r1[iu], r1[iu1], r0[iu1]))
            f.material_index = mat_outer
            f.smooth = True
            uvs = [
                outer_uv(tv0 * phi_maxs[iu], iu),
                outer_uv(tv1 * phi_maxs[iu], iu),
                outer_uv(tv1 * phi_maxs[iu1], iu + 1),
                outer_uv(tv0 * phi_maxs[iu1], iu + 1),
            ]
            for lp, uv_val in zip(f.loops, uvs):
                lp[uv].uv = uv_val

    # 3. Inner pole fan (reversed winding so normals point inward into concave cavity)
    tv_first_i, r_first_i = in_rings[0]
    for iu in range(u_segs):
        iu1 = (iu + 1) % u_segs
        f = bm.faces.new((v_pole_in, r_first_i[iu1], r_first_i[iu]))
        f.material_index = mat_inner
        f.smooth = True
        uvs = [
            (0.5, 0.5),
            inner_hex_uv(tv_first_i * phi_maxs[iu1], thetas[iu1]),
            inner_hex_uv(tv_first_i * phi_maxs[iu], thetas[iu]),
        ]
        for lp, uv_val in zip(f.loops, uvs):
            lp[uv].uv = uv_val

    # 4. Inner concave honeycomb quads
    for ri in range(len(in_rings) - 1):
        tv0, r0 = in_rings[ri]
        tv1, r1 = in_rings[ri + 1]
        for iu in range(u_segs):
            iu1 = (iu + 1) % u_segs
            f = bm.faces.new((r0[iu1], r1[iu1], r1[iu], r0[iu]))
            f.material_index = mat_inner
            f.smooth = True
            uvs = [
                inner_hex_uv(tv0 * phi_maxs[iu1], thetas[iu1]),
                inner_hex_uv(tv1 * phi_maxs[iu1], thetas[iu1]),
                inner_hex_uv(tv1 * phi_maxs[iu], thetas[iu]),
                inner_hex_uv(tv0 * phi_maxs[iu], thetas[iu]),
            ]
            for lp, uv_val in zip(f.loops, uvs):
                lp[uv].uv = uv_val

    # 5. Beveled rim strips stitching outer rim -> lip_out -> lip_in -> inner rim
    rim_pairs = [
        (out_rings[-1][1], lip_out_ring, 0.00, 0.33),
        (lip_out_ring, lip_in_ring, 0.33, 0.67),
        (lip_in_ring, in_rings[-1][1], 0.67, 1.00),
    ]
    for ra, rb, va, vb in rim_pairs:
        for iu in range(u_segs):
            iu1 = (iu + 1) % u_segs
            f = bm.faces.new((ra[iu], rb[iu], rb[iu1], ra[iu1]))
            f.material_index = mat_rim
            f.smooth = False  # crisp hard-surface beveled rim edge!
            u0 = iu / float(u_segs)
            u1 = (iu + 1) / float(u_segs)
            for lp, uv_val in zip(f.loops, [(u0, va), (u0, vb), (u1, vb), (u1, va)]):
                lp[uv].uv = uv_val


def add_eye_optic(bm, uv, center, aim_dir, outer_r, mat_bezel, mat_gun, mat_eye, segs=28):
    """
    Multi-layered beveled Episode III Buzz Droid photoreceptor eye:
      - Octagonal/cylindrical gunmetal outer socket housing
      - Stepped dark anodized bezel ring
      - Deeply recessed convex glowing crimson-orange-white optic lens
    """
    c = Vector(center)
    d = Vector(aim_dir).normalized()
    xf, _ = _align_z_matrix(c, c + d)

    # Outer stepped brushed-gunmetal socket housing
    add_lathe(
        bm, uv,
        [
            (outer_r * 1.18, -outer_r * 0.45),
            (outer_r * 1.12,  outer_r * 0.05),
            (outer_r * 1.00,  outer_r * 0.24),
            (outer_r * 0.90,  outer_r * 0.28),
        ],
        segs=segs, mat_idx=mat_gun, xform=xf, cap_bot=False, cap_top=False, u_rep=1.0, v_scale=6.0,
    )
    # Recessed dark anodized inner lens bezel collar
    add_lathe(
        bm, uv,
        [
            (outer_r * 0.92, outer_r * 0.26),
            (outer_r * 0.85, outer_r * 0.34),
            (outer_r * 0.72, outer_r * 0.34),
            (outer_r * 0.68, outer_r * 0.14),
        ],
        segs=segs, mat_idx=mat_bezel, xform=xf, cap_bot=False, cap_top=False, u_rep=1.0, v_scale=6.0,
    )
    # Gently domed glowing crimson-orange-white optic lens (planar radial UV!)
    add_lathe(
        bm, uv,
        [
            (outer_r * 0.70, outer_r * 0.14),
            (outer_r * 0.56, outer_r * 0.24),
            (outer_r * 0.32, outer_r * 0.30),
            (outer_r * 0.12, outer_r * 0.32),
        ],
        segs=segs, mat_idx=mat_eye, xform=xf, cap_bot=False, cap_top=True, planar_radial_uv=True,
    )


def add_toothed_saw_blade(
    bm, uv, num_teeth=28, r_root=0.047, r_tip=0.059, r_hub=0.015,
    half_t=0.0026, mat_saw=0, mat_hub=1,
):
    """
    Build a REAL 3D multi-toothed circular buzz-saw blade centered at (0,0,0),
    lying cleanly in the local Y-Z plane so its axle/spin axis is strictly LOCAL X!
    (Local X is identical in both Blender and glTF/Godot!)
    """
    # Build perimeter profile with 3 angled stations per directional saw tooth
    ring_pts = []
    for ti in range(num_teeth):
        a0 = math.tau * ti / num_teeth
        da = math.tau / num_teeth
        # Forward-raked buzz-saw tooth: deep gullet -> sharp hooked tip -> swept back
        ring_pts.append((r_root, a0 + da * 0.00, half_t))
        ring_pts.append((r_tip,  a0 + da * 0.18, half_t * 0.38))
        ring_pts.append((r_root + (r_tip - r_root) * 0.38, a0 + da * 0.66, half_t * 0.80))
    n = len(ring_pts)

    # Rings on +X and -X faces: inner hub ring, mid-disc ring, outer tooth ring
    r_mid = r_root * 0.84
    hub_p = [bm.verts.new(Vector((+half_t, r_hub * math.cos(a), r_hub * math.sin(a)))) for (_, a, _) in ring_pts]
    hub_n = [bm.verts.new(Vector((-half_t, r_hub * math.cos(a), r_hub * math.sin(a)))) for (_, a, _) in ring_pts]
    mid_p = [bm.verts.new(Vector((+half_t, r_mid * math.cos(a), r_mid * math.sin(a)))) for (_, a, _) in ring_pts]
    mid_n = [bm.verts.new(Vector((-half_t, r_mid * math.cos(a), r_mid * math.sin(a)))) for (_, a, _) in ring_pts]
    out_p = [bm.verts.new(Vector((+ht, r * math.cos(a), r * math.sin(a)))) for (r, a, ht) in ring_pts]
    out_n = [bm.verts.new(Vector((-ht, r * math.cos(a), r * math.sin(a)))) for (r, a, ht) in ring_pts]

    def saw_uv(r, a):
        k = 0.48 * (r / r_tip)
        return (0.5 + k * math.cos(a), 0.5 + k * math.sin(a))

    for i in range(n):
        j = (i + 1) % n
        ri, ai, _ = ring_pts[i]
        rj, aj, _ = ring_pts[j]
        # +X side inner & outer tooth bevel quads
        for (va0, va1, vb1, vb0, ra, rb, sm) in (
            (hub_p[i], hub_p[j], mid_p[j], mid_p[i], r_hub, r_mid, True),
            (mid_p[i], mid_p[j], out_p[j], out_p[i], r_mid, ri, False),
        ):
            f = bm.faces.new((va0, va1, vb1, vb0))
            f.material_index = mat_saw
            f.smooth = sm
            rbi = ri if rb == ri else rb
            rbj = rj if rb == ri else rb
            for lp, uv_val in zip(f.loops, [saw_uv(ra, ai), saw_uv(ra, aj), saw_uv(rbj, aj), saw_uv(rbi, ai)]):
                lp[uv].uv = uv_val
        # -X side inner & outer tooth bevel quads
        for (va0, va1, vb1, vb0, ra, rb, sm) in (
            (hub_n[j], hub_n[i], mid_n[i], mid_n[j], r_hub, r_mid, True),
            (mid_n[j], mid_n[i], out_n[i], out_n[j], r_mid, ri, False),
        ):
            f = bm.faces.new((va0, va1, vb1, vb0))
            f.material_index = mat_saw
            f.smooth = sm
            rbi = ri if rb == ri else rb
            rbj = rj if rb == ri else rb
            for lp, uv_val in zip(f.loops, [saw_uv(ra, aj), saw_uv(ra, ai), saw_uv(rbi, ai), saw_uv(rbj, aj)]):
                lp[uv].uv = uv_val
        # Outer cutting tooth edge rim
        fe = bm.faces.new((out_p[i], out_p[j], out_n[j], out_n[i]))
        fe.material_index = mat_saw
        fe.smooth = False
        for lp in fe.loops:
            lp[uv].uv = (0.95, 0.5)

    # Central stepped clamping flange hub & hex axle nut along local X axis
    xf_x = Matrix.Rotation(math.radians(90.0), 4, "Y")
    add_lathe(
        bm, uv,
        [
            (r_hub * 0.45, -0.011),
            (r_hub * 0.65, -0.009),
            (r_hub * 1.12, -0.006),
            (r_hub * 1.15, -half_t),
            (r_hub * 1.15, +half_t),
            (r_hub * 1.12, +0.006),
            (r_hub * 0.65, +0.009),
            (r_hub * 0.45, +0.011),
        ],
        segs=18, mat_idx=mat_hub, xform=xf_x, cap_bot=True, cap_top=True, u_rep=1.0, v_scale=8.0,
    )
    # 4 mounting rivets around clamping flange on both sides
    for k in range(4):
        ka = math.tau * k / 4.0 + math.pi * 0.25
        ky = r_hub * 0.85 * math.cos(ka)
        kz = r_hub * 0.85 * math.sin(ka)
        add_lathe(
            bm, uv, [(0.0022, -0.0075), (0.0022, 0.0075)],
            segs=8, mat_idx=mat_saw,
            xform=Matrix.Translation((0.0, ky, kz)) @ xf_x,
            cap_bot=True, cap_top=True,
        )


def finalize_mesh_obj(
    name, bm, mats, split_angle_deg=36.0, location=(0.0, 0.0, 0.0),
    rotation=(0.0, 0.0, 0.0), parent=None,
):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for m in mats:
        mesh.materials.append(m)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
        obj.matrix_parent_inverse = Matrix.Identity(4)
    obj.location = Vector(location)
    obj.rotation_euler = Euler(rotation, "XYZ")
    if split_angle_deg > 0.0:
        mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        mod.use_edge_angle = True
        mod.split_angle = math.radians(split_angle_deg)
        mod.use_edge_sharp = True
    return obj


def export_glb_and_inspect(objs, out_glb, jpeg_quality=84):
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
    total_tris = 0

    for m in meshes:
        for prim in m.get("primitives", []):
            if "indices" in prim:
                total_tris += accessors[prim["indices"]]["count"] // 3
            else:
                total_tris += accessors[prim["attributes"]["POSITION"]]["count"] // 3

    node_tree = []
    for ni, nd in enumerate(nodes):
        child_names = [nodes[ci].get("name", f"node_{ci}") for ci in nd.get("children", [])]
        node_tree.append({
            "name": nd.get("name", f"node_{ni}"),
            "translation": [round(x, 4) for x in nd.get("translation", [0.0, 0.0, 0.0])],
            "children": child_names,
        })

    size_mb = os.path.getsize(out_glb) / (1024.0 * 1024.0)
    stats = {
        "path": out_glb,
        "file": os.path.basename(out_glb),
        "meshes": len(meshes),
        "images": len(images),
        "nodes": [nd.get("name", "") for nd in nodes],
        "hierarchy": node_tree,
        "tris": total_tris,
        "size_mb": round(size_mb, 3),
    }
    print(
        f"EXPORTED {stats['file']}: {stats['tris']:,} tris | {stats['size_mb']:.2f} MB | "
        f"{stats['meshes']} meshes | {stats['images']} imgs | nodes={stats['nodes']}"
    )
    return stats


# ===========================================================================
# 4. Asset 1 Builder: Episode III Pistoeka Sabotage Droid ("Buzz Droid")
# ===========================================================================

def build_buzz_droid(repo_root, tmp_dir):
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "buzz_tex")
    os.makedirs(tex_dir, exist_ok=True)

    so_alb, so_nrm, so_orm = gen_buzz_shell_outer_maps(tex_dir, size=1024)
    si_alb, si_nrm, si_orm = gen_buzz_shell_inner_hex_maps(tex_dir, size=1024)
    gm_alb, gm_nrm, gm_orm = gen_buzz_gunmetal_maps(tex_dir, size=1024)
    ds_alb, ds_nrm, ds_orm = gen_buzz_dark_steel_maps(tex_dir, size=512)
    sw_alb, sw_nrm, sw_orm = gen_buzz_saw_steel_maps(tex_dir, size=512)
    ey_alb, ey_emi = gen_buzz_eye_maps(tex_dir, size=512)

    # Material palette indices
    MAT_SHELL_OUT = 0
    MAT_SHELL_HEX = 1
    MAT_GUNMETAL  = 2
    MAT_DARKSTEEL = 3
    MAT_OBSIDIAN  = 4
    MAT_SAWSTEEL  = 5
    MAT_EYE_GLOW  = 6

    mats = [
        make_pbr_material("Buzz_ShellOuter", so_alb, so_nrm, so_orm, nrm_strength=1.15),
        make_pbr_material("Buzz_ShellInnerHex", si_alb, si_nrm, si_orm, nrm_strength=1.45),
        make_pbr_material("Buzz_Gunmetal", gm_alb, gm_nrm, gm_orm, nrm_strength=1.10),
        make_pbr_material("Buzz_DarkSteel", ds_alb, ds_nrm, ds_orm, nrm_strength=0.95),
        make_pbr_material(
            "Buzz_ObsidianDome",
            alb_path=ds_alb, nrm_path=ds_nrm,
            metallic=0.38, roughness=0.14, nrm_strength=0.35,
            coat_weight=0.85, coat_roughness=0.08,
        ),
        make_pbr_material("Buzz_SawSteel", sw_alb, sw_nrm, sw_orm, nrm_strength=0.90),
        make_pbr_material(
            "Buzz_EyeOptic", alb_path=ey_alb, emi_path=ey_emi,
            metallic=0.10, roughness=0.08, emi_str=9.5,
            coat_weight=0.90, coat_roughness=0.05,
        ),
    ]

    CORE_Z = 0.42
    all_objs = []

    # -----------------------------------------------------------------------
    # 4A. BuzzDroid_Core (Root object at world (0, 0, 0.42))
    # -----------------------------------------------------------------------
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # Sculpted lean vertical faceted wedge hull (Ref 0/1/2!)
    # Sleeker, sharper hawk-like vertical wedge lofted along Y (-0.175 rear to +0.132 front)
    core_sections = []
    # (y, half_w_top, half_w_mid, half_w_bot, z_top, z_mid_hi, z_mid_lo, z_bot)
    loft_spec = [
        (-0.178, 0.036, 0.056, 0.034,  0.108,  0.038, -0.052, -0.098),
        (-0.115, 0.056, 0.080, 0.050,  0.142,  0.052, -0.062, -0.118),
        (-0.025, 0.072, 0.094, 0.060,  0.152,  0.058, -0.066, -0.136),
        ( 0.060, 0.068, 0.088, 0.054,  0.148,  0.054, -0.062, -0.132),
        ( 0.112, 0.056, 0.068, 0.042,  0.136,  0.042, -0.050, -0.114),
        ( 0.130, 0.042, 0.052, 0.030,  0.122,  0.032, -0.042, -0.098),
    ]
    for (y, wt, wm, wb, zt, zmh, zml, zb) in loft_spec:
        ring = [
            (-wt, y, zt),
            ( wt, y, zt),
            ( wm, y, zmh),
            ( wm * 0.92, y, zml),
            ( wb, y, zb),
            (-wb, y, zb),
            (-wm * 0.92, y, zml),
            (-wm, y, zmh),
        ]
        core_sections.append(ring)
    add_loft_sections(bm, uv, core_sections, mat_idx=MAT_GUNMETAL, uv_scale=3.0, cap_ends=True)

    # Sculpted iconic forward angular optic faceplate & triangular brow crest (Ref 1 & Ref 2!)
    # All 3 faceplate facets stay behind their respective eye socket centers so ALL 3 EYES sit proud!
    # 1. Upper flared triangular brow wing (front face at Y ~ +0.128, top eye at Y = +0.142!)
    brow_bot = [(-0.044, -0.016), (0.044, -0.016), (0.046, 0.016), (-0.046, 0.016)]
    brow_top = [(-0.068, -0.024), (0.068, -0.024), (0.070, 0.012), (-0.070, 0.012)]
    add_tapered_prism(
        bm, uv, brow_bot, brow_top, 0.064, 0.148,
        Matrix.Translation((0.0, 0.116, 0.0)),
        mat_idx=MAT_GUNMETAL, bevel_w=0.004, segs=1, uv_scale=3.2,
    )
    # 2. Central octagonal cheek housing framing the LARGE middle hero eye (front face at Y ~ +0.152)
    mid_ring = [
        (-0.030, -0.056), ( 0.030, -0.056),
        ( 0.064, -0.022), ( 0.064,  0.022),
        ( 0.030,  0.056), (-0.030,  0.056),
        (-0.064,  0.022), (-0.064, -0.022),
    ]
    mid_ring_f = [(x * 0.86, y * 0.86) for (x, y) in mid_ring]
    add_tapered_prism(
        bm, uv, mid_ring, mid_ring_f, 0.0, 0.034,
        Matrix.Translation((0.0, 0.118, 0.006)) @ Matrix.Rotation(math.radians(-90.0), 4, "X"),
        mat_idx=MAT_GUNMETAL, bevel_w=0.0045, segs=1, uv_scale=3.2,
    )
    # 3. Lower tapered chin bevel framing the small bottom eye (front face slopes back to Y ~ +0.118!)
    chin_bot = [(-0.026, -0.024), (0.026, -0.024), (0.028, 0.004), (-0.028, 0.004)]
    chin_top = [(-0.040, -0.022), (0.040, -0.022), (0.046, 0.018), (-0.046, 0.018)]
    add_tapered_prism(
        bm, uv, chin_bot, chin_top, -0.120, -0.044,
        Matrix.Translation((0.0, 0.112, 0.0)),
        mat_idx=MAT_GUNMETAL, bevel_w=0.0035, segs=1, uv_scale=3.2,
    )

    # Dark recessed mechanical flank armor plates, spine ribs & hinge mounting sockets
    for sx in (-1.0, 1.0):
        # Upper flank cheek rib & shell hinge boss at (+/-0.14, -0.02, 0.08)
        add_beveled_box(
            bm, uv, (0.026, 0.165, 0.054),
            Matrix.Translation((sx * 0.098, -0.025, 0.060))
            @ Matrix.Rotation(math.radians(sx * -10.0), 4, "Y"),
            MAT_DARKSTEEL, 0.0035, 1, 3.4,
        )
        # Shell hinge pivot knuckle mounted at (+/-0.14, -0.02, 0.08)
        add_strut_rod(
            bm, uv, (sx * 0.095, -0.02, 0.068), (sx * 0.142, -0.02, 0.080),
            0.016, 0.014, segs=14, mat_idx=MAT_GUNMETAL,
        )
        add_joint_drum(
            bm, uv, (sx * 0.140, -0.020, 0.080), (0.0, 1.0, 0.0),
            0.020, 0.036, segs=16, mat_idx=MAT_DARKSTEEL, mat_cap=MAT_GUNMETAL,
        )
        # Shoulder rotary mount for Arm_Saw_L / Arm_Pincer_R at (+/-0.14, 0.06, -0.08)
        add_strut_rod(
            bm, uv, (sx * 0.082, 0.055, -0.072), (sx * 0.142, 0.060, -0.080),
            0.018, 0.016, segs=14, mat_idx=MAT_DARKSTEEL,
        )
        add_joint_drum(
            bm, uv, (sx * 0.140, 0.060, -0.080), (1.0, 0.0, 0.0),
            0.022, 0.026, segs=16, mat_idx=MAT_GUNMETAL, mat_cap=MAT_DARKSTEEL,
        )
        # Hip rotary mount for Leg_L / Leg_R at (+/-0.15, -0.06, -0.10)
        add_strut_rod(
            bm, uv, (sx * 0.082, -0.055, -0.088), (sx * 0.150, -0.060, -0.100),
            0.020, 0.017, segs=14, mat_idx=MAT_DARKSTEEL,
        )
        add_joint_drum(
            bm, uv, (sx * 0.150, -0.060, -0.100), (0.0, 1.0, 0.0),
            0.021, 0.030, segs=16, mat_idx=MAT_GUNMETAL, mat_cap=MAT_DARKSTEEL,
        )
        # TWIN SIDE CONE MINI-THRUSTER PODS (Ref 0!)
        # Angled slightly outward & rearward below the mid-flanks
        thr_base = Vector((sx * 0.100, -0.045, -0.032))
        thr_tip = Vector((sx * 0.168, -0.115, -0.072))
        add_strut_rod(
            bm, uv, (sx * 0.088, -0.035, -0.020), thr_base,
            0.011, 0.010, segs=12, mat_idx=MAT_DARKSTEEL,
        )
        xf_thr, thr_len = _align_z_matrix(thr_base, thr_tip)
        add_lathe(
            bm, uv,
            [
                (0.010, -0.008),
                (0.020,  0.006),
                (0.028,  thr_len * 0.45),
                (0.032,  thr_len * 0.84),
                (0.028,  thr_len * 1.00),
                (0.022,  thr_len * 1.00),
                (0.017,  thr_len * 0.72),
            ],
            segs=24, mat_idx=MAT_GUNMETAL, xform=xf_thr, cap_bot=True, cap_top=True,
            u_rep=1.0, v_scale=6.0,
        )
        # Dark nozzle collar ring on cone thruster
        add_lathe(
            bm, uv,
            [(0.029, thr_len * 0.40), (0.032, thr_len * 0.46), (0.029, thr_len * 0.52)],
            segs=24, mat_idx=MAT_DARKSTEEL, xform=xf_thr, cap_bot=False, cap_top=False,
        )

    # Rear spine mount for Leg_Rear at (0.0, -0.16, -0.08) + ventral chin gimbal & drill collar
    add_joint_drum(
        bm, uv, (0.0, -0.160, -0.080), (1.0, 0.0, 0.0),
        0.022, 0.042, segs=16, mat_idx=MAT_DARKSTEEL, mat_cap=MAT_GUNMETAL,
    )
    add_joint_drum(
        bm, uv, (0.0, 0.135, -0.135), (1.0, 0.0, 0.0),
        0.017, 0.030, segs=14, mat_idx=MAT_DARKSTEEL, mat_cap=MAT_GUNMETAL,
    )
    # Ventral rotary socket ring at (0, 0.02, -0.16)
    add_lathe(
        bm, uv,
        [(0.040, -0.132), (0.036, -0.155), (0.030, -0.175), (0.024, -0.180)],
        segs=20, mat_idx=MAT_DARKSTEEL, xform=Matrix.Translation((0.0, 0.02, 0.0)),
        cap_bot=True, cap_top=False,
    )

    # ICONIC 3-EYE VERTICAL CRIMSON-ORANGE OPTIC STACK (Ref 0/1/2!)
    # All 3 eyes sit cleanly PROUD in front of the sculpted faceplate with beveled rings!
    # 1. Top medium eye (angled slightly upward above the middle eye)
    add_eye_optic(
        bm, uv, center=(0.0, 0.136, 0.104), aim_dir=(0.0, 0.99, 0.12),
        outer_r=0.028, mat_bezel=MAT_DARKSTEEL, mat_gun=MAT_GUNMETAL, mat_eye=MAT_EYE_GLOW, segs=26,
    )
    # 2. Middle LARGE hero photoreceptor eye (prominent centerpiece!)
    add_eye_optic(
        bm, uv, center=(0.0, 0.152, 0.006), aim_dir=(0.0, 1.00, 0.0),
        outer_r=0.049, mat_bezel=MAT_DARKSTEEL, mat_gun=MAT_GUNMETAL, mat_eye=MAT_EYE_GLOW, segs=30,
    )
    # 3. Bottom small eye (tucked cleanly beneath middle eye, angled slightly downward!)
    add_eye_optic(
        bm, uv, center=(0.0, 0.130, -0.080), aim_dir=(0.0, 0.96, -0.24),
        outer_r=0.023, mat_bezel=MAT_DARKSTEEL, mat_gun=MAT_GUNMETAL, mat_eye=MAT_EYE_GLOW, segs=24,
    )

    # GLOSSY BLACK TOP DOME CAP (Ref 0/1/2!)
    dome_z0 = 0.148
    dome_r = 0.068
    dome_prof = []
    dome_steps = 14
    # Stepped gunmetal collar base first
    add_lathe(
        bm, uv,
        [
            (dome_r * 1.12, dome_z0 - 0.008),
            (dome_r * 1.10, dome_z0 + 0.005),
            (dome_r * 1.04, dome_z0 + 0.010),
        ],
        segs=36, mat_idx=MAT_DARKSTEEL, xform=Matrix.Translation((0.0, 0.015, 0.0)),
        cap_bot=False, cap_top=True,
    )
    for k in range(dome_steps):
        ang = (math.pi * 0.5) * (k / float(dome_steps - 1))
        rr = max(0.002, dome_r * math.cos(ang))
        zz = dome_z0 + 0.008 + dome_r * 0.84 * math.sin(ang)
        dome_prof.append((rr, zz))
    add_lathe(
        bm, uv, dome_prof, segs=36, mat_idx=MAT_OBSIDIAN,
        xform=Matrix.Translation((0.0, 0.015, 0.0)),
        cap_bot=False, cap_top=True, u_rep=2.0, v_scale=4.0,
    )

    # TALL THIN REAR WHIP ANTENNA WITH STEPPED BASE, RUNG COMBS & TRIANGULAR VANE (Ref 0/2!)
    ant_y = -0.095
    ant_z0 = 0.138
    # Rectangular armored antenna turret base box
    add_beveled_box(
        bm, uv, (0.026, 0.036, 0.072),
        Matrix.Translation((0.0, ant_y, ant_z0 + 0.032))
        @ Matrix.Rotation(math.radians(-6.0), 4, "X"),
        MAT_GUNMETAL, 0.003, 1, 4.0,
    )
    add_joint_drum(
        bm, uv, (0.0, ant_y - 0.004, ant_z0 + 0.072), (1.0, 0.0, 0.0),
        0.012, 0.024, segs=12, mat_idx=MAT_DARKSTEEL, mat_cap=MAT_GUNMETAL,
    )
    # Main slender vertical whip spire rising to local Z = +0.50 -> world Z = 0.92m!
    add_lathe(
        bm, uv,
        [
            (0.0075, ant_z0 + 0.070),
            (0.0055, ant_z0 + 0.180),
            (0.0035, ant_z0 + 0.300),
            (0.0018, ant_z0 + 0.365),
        ],
        segs=12, mat_idx=MAT_GUNMETAL,
        xform=Matrix.Translation((0.0, ant_y - 0.005, 0.0)),
        cap_bot=True, cap_top=True,
    )
    # Secondary parallel sub-mast rod + 3 tiny horizontal comb rungs (Ref 0 & Ref 2!)
    add_strut_rod(
        bm, uv, (0.0, ant_y + 0.009, ant_z0 + 0.072), (0.0, ant_y + 0.009, ant_z0 + 0.285),
        0.0026, 0.0016, segs=8, mat_idx=MAT_DARKSTEEL,
    )
    for rz in (0.112, 0.132, 0.152):
        add_beveled_box(
            bm, uv, (0.004, 0.018, 0.004),
            Matrix.Translation((0.0, ant_y + 0.009, ant_z0 + rz)),
            MAT_GUNMETAL, 0.0005, 1, 6.0,
        )
    # Iconic tiny triangular sensor pennant vane near upper mast (Ref 0/1/2!)
    vane_poly = [(0.0, 0.0), (0.028, 0.008), (0.0, 0.016)]
    add_tapered_prism(
        bm, uv, vane_poly, vane_poly, -0.0022, 0.0022,
        Matrix.Translation((0.0, ant_y + 0.006, ant_z0 + 0.282))
        @ Matrix.Rotation(math.radians(90.0), 4, "Y")
        @ Matrix.Rotation(math.radians(-90.0), 4, "Z"),
        mat_idx=MAT_GUNMETAL, bevel_w=0.0006, segs=1, uv_scale=6.0,
    )

    core_obj = finalize_mesh_obj(
        "BuzzDroid_Core", bm, mats, split_angle_deg=36.0, location=(0.0, 0.0, CORE_Z),
    )
    all_objs.append(core_obj)

    # -----------------------------------------------------------------------
    # 4B. Shell_Left & Shell_Right (Children of BuzzDroid_Core)
    #     Pivots at (+/-0.14, -0.02, 0.08) local -> world (+/-0.14, -0.02, 0.50).
    #     Built in OPEN spider pose hugging the shoulders cleanly (Ref 0/1/2!).
    #     Closing rotation: Shell_Left rot_Y = +58 deg (Godot rot_Z = -58 deg),
    #                       Shell_Right rot_Y = -58 deg (Godot rot_Z = +58 deg).
    # -----------------------------------------------------------------------
    for side, sname in ((-1, "Shell_Left"), (1, "Shell_Right")):
        bm_s = bmesh.new()
        uv_s = bm_s.loops.layers.uv.new("UVMap")

        # Tight Ref 0/1/2 proportions: dome centers hug the upper shoulders at world (+/-0.24, -0.03, 0.58)
        dome_center = Vector((side * 0.105, -0.010, 0.082))
        # Dome +Z (outer pole) points strongly outward & moderately upward (~34 deg elev)
        # so the big curved yellow/black shells frame the torso sides like beetle wings (Ref 0/1/2!)
        z_dome = Vector((side * 0.82, -0.10, 0.56)).normalized()
        # Dome +Y points along the front-lower visible rim so all 3 bold scalloped cutouts silhouette in front!
        front_ref = Vector((0.0, 0.88, -0.47)).normalized()
        x_dome = front_ref.cross(z_dome).normalized()
        y_dome = z_dome.cross(x_dome).normalized()
        xform_dome = Matrix((
            (x_dome.x, y_dome.x, z_dome.x, dome_center.x),
            (x_dome.y, y_dome.y, z_dome.y, dome_center.y),
            (x_dome.z, y_dome.z, z_dome.z, dome_center.z),
            (0.0,      0.0,      0.0,      1.0),
        ))

        add_buzz_clamshell(
            bm_s, uv_s, xform_dome, r_out=0.215, r_in=0.203,
            u_segs=60, v_segs=13, side=side,
            mat_outer=MAT_SHELL_OUT, mat_inner=MAT_SHELL_HEX, mat_rim=MAT_DARKSTEEL,
        )

        # Short sturdy Y-shaped twin strut linkage from hinge origin (0,0,0) into inner dome wall (Ref 0/2!)
        add_beveled_box(
            bm_s, uv_s, (0.030, 0.042, 0.026),
            Matrix.Translation((side * 0.014, 0.0, 0.006))
            @ Matrix.Rotation(math.radians(side * -30.0), 4, "Y"),
            MAT_GUNMETAL, 0.003, 1, 4.0,
        )
        knuckle = dome_center + z_dome * 0.072 + y_dome * 0.056
        add_beveled_box(
            bm_s, uv_s, (0.032, 0.032, 0.028),
            Matrix.Translation(knuckle)
            @ Matrix.Rotation(math.radians(side * -28.0), 4, "Y"),
            MAT_DARKSTEEL, 0.0035, 1, 4.0,
        )
        for dy in (-0.014, 0.014):
            p_start = Vector((side * 0.012, dy, 0.005))
            p_end = knuckle + Vector((0.0, dy * 0.85, 0.0))
            add_strut_rod(bm_s, uv_s, p_start, p_end, 0.0058, 0.0052, segs=10, mat_idx=MAT_GUNMETAL)
        mid_l = Vector((side * 0.012, 0.0, 0.005)).lerp(knuckle, 0.55)
        add_strut_rod(
            bm_s, uv_s, mid_l + Vector((0.0, -0.016, 0.0)), mid_l + Vector((0.0, 0.016, 0.0)),
            0.0042, 0.0042, segs=8, mat_idx=MAT_DARKSTEEL,
        )
        # 4 spreading interior brace struts fanning from the knuckle to the inner honeycomb wall
        inner_anchors = [
            dome_center + z_dome * 0.196,
            dome_center + z_dome * 0.112 + x_dome * 0.145 - y_dome * 0.045,
            dome_center + z_dome * 0.112 - x_dome * 0.145 - y_dome * 0.045,
            dome_center + z_dome * 0.100 + x_dome * 0.090 + y_dome * 0.120,
        ]
        for anc in inner_anchors:
            add_strut_rod(bm_s, uv_s, knuckle, anc, 0.0052, 0.0046, segs=8, mat_idx=MAT_DARKSTEEL)
            add_lathe(
                bm_s, uv_s, [(0.013, -0.004), (0.011, 0.004)],
                segs=8, mat_idx=MAT_GUNMETAL,
                xform=_align_z_matrix(anc, anc + (dome_center - anc).normalized())[0],
                cap_bot=True, cap_top=True,
            )

        shell_obj = finalize_mesh_obj(
            sname, bm_s, mats, split_angle_deg=34.0,
            location=(side * 0.14, -0.02, 0.08), parent=core_obj,
        )
        all_objs.append(shell_obj)

    # -----------------------------------------------------------------------
    # 4C. Arm_Saw_L + child Saw_Blade (Front-Left Buzz-Saw Sabotage Arm, Ref 0/2!)
    #     Arm_Saw_L pivot: (-0.14, 0.06, -0.08) local -> world (-0.14, 0.06, 0.34)
    # -----------------------------------------------------------------------
    bm_as = bmesh.new()
    uv_as = bm_as.loops.layers.uv.new("UVMap")

    # Key joint coords in Arm_Saw_L local space (shoulder = (0,0,0) -> world (-0.14, 0.06, 0.34))
    # Poised cleanly at hull-cutting height so the 28-tooth circular buzz-saw blade reads boldly!
    p_sh = Vector((0.0, 0.0, 0.0))
    p_el = Vector((-0.140, 0.095, -0.025))     # world (-0.280, 0.155, 0.315)
    p_wr = Vector((-0.315, 0.210, -0.175))     # world (-0.455, 0.270, 0.165)
    p_hub = Vector((-0.295, 0.200, -0.185))    # saw hub center: world (-0.435, 0.260, 0.155)
    p_hook = Vector((-0.395, 0.255, -0.170))   # far-left hooked pry-tip (Ref 0!)

    # Shoulder rotary knuckle + tapered upper boom strut
    add_joint_drum(bm_as, uv_as, p_sh, (0.0, 1.0, 0.0), 0.018, 0.028, 14, MAT_DARKSTEEL, MAT_GUNMETAL)
    add_strut_bar(bm_as, uv_as, p_sh, p_el, 0.018, 0.024, MAT_GUNMETAL, 0.0025)
    # Upper hydraulic actuator rod alongside shoulder boom
    add_strut_rod(
        bm_as, uv_as,
        p_sh + Vector((0.0, 0.0, -0.024)),
        p_el + Vector((0.012, -0.010, -0.024)),
        0.0065, 0.0055, 10, MAT_DARKSTEEL,
    )

    # Iconic slotted chamfered elbow armor shroud (Ref 0!)
    xf_el, _ = _align_z_matrix(p_el, p_wr)
    add_beveled_box(
        bm_as, uv_as, (0.036, 0.048, 0.105),
        xf_el @ Matrix.Translation((0.0, 0.014, 0.032)),
        MAT_GUNMETAL, 0.004, 1, 3.6,
    )
    # 5 crisp dark cooling louver notches along upper ridge of elbow shroud
    for lk in range(5):
        add_beveled_box(
            bm_as, uv_as, (0.028, 0.012, 0.008),
            xf_el @ Matrix.Translation((0.0, 0.036, 0.004 + lk * 0.017)),
            MAT_DARKSTEEL, 0.001, 1, 4.0,
        )
    add_joint_drum(bm_as, uv_as, p_el, (0.0, 1.0, 0.0), 0.020, 0.038, 14, MAT_DARKSTEEL, MAT_GUNMETAL)

    # Twin-rail skeletal forearm bars + slender hydraulic rod down to wrist (Ref 0!)
    fore_dir = (p_wr - p_el).normalized()
    fore_up = Vector((0.0, 0.0, 1.0))
    fore_side = fore_dir.cross(fore_up).normalized()
    for off_z in (0.015, -0.013):
        add_strut_bar(
            bm_as, uv_as,
            p_el + Vector((0.0, 0.0, off_z)),
            p_wr + Vector((0.0, 0.0, off_z * 0.72)),
            0.009, 0.012, MAT_GUNMETAL, 0.0015,
        )
    # Hydraulic piston cylinder + chrome shaft parallel to forearm
    p_p0 = p_el + fore_side * 0.018 + Vector((0.0, 0.0, -0.004))
    p_p1 = p_el.lerp(p_wr, 0.56) + fore_side * 0.016 + Vector((0.0, 0.0, -0.004))
    p_p2 = p_wr + fore_side * 0.012 + Vector((0.0, 0.0, -0.004))
    add_strut_rod(bm_as, uv_as, p_p0, p_p1, 0.0075, 0.0072, 10, MAT_DARKSTEEL)
    add_strut_rod(bm_as, uv_as, p_p1, p_p2, 0.0042, 0.0042, 10, MAT_SAWSTEEL)

    # Wrist blade guard cowl & hooked pry-lever tip extending past the saw blade (Ref 0!)
    add_beveled_box(
        bm_as, uv_as, (0.026, 0.028, 0.064),
        xf_el @ Matrix.Translation((0.0, 0.008, (p_wr - p_el).length - 0.008)),
        MAT_GUNMETAL, 0.003, 1, 4.0,
    )
    # Mounting fork holding Saw_Blade axle
    add_strut_bar(bm_as, uv_as, p_wr, p_hub + fore_side * 0.014, 0.010, 0.012, MAT_DARKSTEEL, 0.0015)
    add_strut_rod(
        bm_as, uv_as,
        p_hub - fore_side * 0.012, p_hub + fore_side * 0.016,
        0.0065, 0.0065, 12, MAT_DARKSTEEL,
    )
    # Hooked hull-prying bracket jutting left beyond saw hub (signature Ref 0 detail!)
    add_strut_bar(bm_as, uv_as, p_wr, p_hook, 0.008, 0.010, MAT_GUNMETAL, 0.0012)
    add_strut_bar(
        bm_as, uv_as, p_hook, p_hook + Vector((0.0, 0.0, 0.026)),
        0.007, 0.008, MAT_GUNMETAL, 0.0010,
    )
    add_strut_bar(
        bm_as, uv_as, p_hook + Vector((0.0, 0.0, 0.026)),
        p_hook + Vector((0.018, -0.008, 0.026)),
        0.006, 0.007, MAT_DARKSTEEL, 0.0008,
    )

    arm_saw_obj = finalize_mesh_obj(
        "Arm_Saw_L", bm_as, mats, split_angle_deg=35.0,
        location=(-0.14, 0.06, -0.08), parent=core_obj,
    )
    all_objs.append(arm_saw_obj)

    # Saw_Blade (Child of Arm_Saw_L, pivot strictly at saw hub center! Spin axis = LOCAL X!)
    bm_sb = bmesh.new()
    uv_sb = bm_sb.loops.layers.uv.new("UVMap")
    add_toothed_saw_blade(
        bm_sb, uv_sb, num_teeth=28, r_root=0.052, r_tip=0.066, r_hub=0.017,
        half_t=0.0028, mat_saw=MAT_SAWSTEEL, mat_hub=MAT_DARKSTEEL,
    )
    # Orient Saw_Blade around Z so the vertical Y-Z disc aligns cleanly along the forearm plane
    saw_yaw = math.atan2(fore_dir.y, fore_dir.x) - math.pi * 0.5
    saw_blade_obj = finalize_mesh_obj(
        "Saw_Blade", bm_sb, mats, split_angle_deg=28.0,
        location=tuple(p_hub), rotation=(0.0, 0.0, saw_yaw), parent=arm_saw_obj,
    )
    all_objs.append(saw_blade_obj)

    # -----------------------------------------------------------------------
    # 4D. Arm_Pincer_R (Front-Right Articulated Wire-Cutter Pincer Arm, Ref 0/2!)
    #     Pivot: (+0.14, 0.06, -0.08) local -> world (+0.14, 0.06, 0.34)
    # -----------------------------------------------------------------------
    bm_ap = bmesh.new()
    uv_ap = bm_ap.loops.layers.uv.new("UVMap")

    rp_sh = Vector((0.0, 0.0, 0.0))
    rp_el = Vector((0.155, 0.075, -0.050))     # world (+0.295, 0.135, 0.290)
    rp_wr = Vector((0.355, 0.125, -0.200))     # world (+0.495, 0.185, 0.140)

    add_joint_drum(bm_ap, uv_ap, rp_sh, (0.0, 1.0, 0.0), 0.018, 0.028, 14, MAT_DARKSTEEL, MAT_GUNMETAL)
    add_strut_bar(bm_ap, uv_ap, rp_sh, rp_el, 0.018, 0.024, MAT_GUNMETAL, 0.0025)
    add_strut_rod(
        bm_ap, uv_ap,
        rp_sh + Vector((0.0, 0.0, -0.022)),
        rp_el + Vector((-0.010, -0.008, -0.022)),
        0.0062, 0.0055, 10, MAT_DARKSTEEL,
    )

    # Chamfered right elbow housing with actuator side ribs
    xf_rel, _ = _align_z_matrix(rp_el, rp_wr)
    add_beveled_box(
        bm_ap, uv_ap, (0.034, 0.044, 0.095),
        xf_rel @ Matrix.Translation((0.0, 0.012, 0.030)),
        MAT_GUNMETAL, 0.004, 1, 3.6,
    )
    add_joint_drum(bm_ap, uv_ap, rp_el, (0.0, 1.0, 0.0), 0.019, 0.036, 14, MAT_DARKSTEEL, MAT_GUNMETAL)

    # Slender twin forearm rail + black hydraulic actuator cylinder
    for off_z in (0.012, -0.010):
        add_strut_bar(
            bm_ap, uv_ap,
            rp_el + Vector((0.0, 0.0, off_z)),
            rp_wr + Vector((0.0, 0.0, off_z * 0.70)),
            0.0085, 0.011, MAT_GUNMETAL, 0.0014,
        )
    rp_p0 = rp_el + Vector((0.0, -0.018, -0.006))
    rp_p1 = rp_el.lerp(rp_wr, 0.55) + Vector((0.0, -0.015, -0.006))
    rp_p2 = rp_wr + Vector((0.0, -0.010, -0.006))
    add_strut_rod(bm_ap, uv_ap, rp_p0, rp_p1, 0.0082, 0.0080, 10, MAT_DARKSTEEL)
    add_strut_rod(bm_ap, uv_ap, rp_p1, rp_p2, 0.0042, 0.0042, 10, MAT_SAWSTEEL)

    # Wrist clevis knuckle + TWIN CURVED SHARP WIRE-CUTTER PINCER CLAWS (Ref 0!)
    add_joint_drum(bm_ap, uv_ap, rp_wr, (0.0, 1.0, 0.0), 0.014, 0.026, 12, MAT_DARKSTEEL, MAT_GUNMETAL)
    # Build two articulated curved jaw blades opening slightly like menacing mantis shears
    p_dir = (rp_wr - rp_el).normalized()
    p_down = Vector((0.35, 0.15, -0.92)).normalized()
    p_lat = p_down.cross(p_dir).normalized()
    for jaw_s in (-1.0, 1.0):
        j0 = rp_wr + p_lat * (jaw_s * 0.010)
        j1 = j0 + p_down * 0.038 + p_lat * (jaw_s * 0.024) + p_dir * 0.016
        j2 = j1 + p_down * 0.044 + p_lat * (jaw_s * -0.012) + p_dir * 0.012
        j3 = j2 + p_down * 0.024 + p_lat * (jaw_s * -0.014)
        add_strut_bar(bm_ap, uv_ap, j0, j1, 0.0085, 0.012, MAT_GUNMETAL, 0.0014)
        add_strut_bar(bm_ap, uv_ap, j1, j2, 0.0068, 0.010, MAT_SAWSTEEL, 0.0012)
        # Tapered razor tip
        xf_tip, tip_l = _align_z_matrix(j2, j3)
        add_lathe(
            bm_ap, uv_ap, [(0.0052, 0.0), (0.0010, tip_l)],
            segs=8, mat_idx=MAT_SAWSTEEL, xform=xf_tip, cap_bot=True, cap_top=True,
        )

    arm_pincer_obj = finalize_mesh_obj(
        "Arm_Pincer_R", bm_ap, mats, split_angle_deg=35.0,
        location=(0.14, 0.06, -0.08), parent=core_obj,
    )
    all_objs.append(arm_pincer_obj)

    # -----------------------------------------------------------------------
    # 4E. Arm_Drill_C (Front-Center Long Plasma Drill / Cutter Probe, Ref 0!)
    #     Pivot: (0.0, 0.14, -0.14) local -> world (0.0, 0.14, 0.28)
    # -----------------------------------------------------------------------
    bm_ad = bmesh.new()
    uv_ad = bm_ad.loops.layers.uv.new("UVMap")

    dp0 = Vector((0.0, 0.0, 0.0))
    dp1 = Vector((0.042, 0.115, -0.088))      # upper armored lance section
    dp2 = Vector((0.082, 0.225, -0.172))      # wrist collar knuckle
    dp3 = Vector((0.125, 0.315, -0.242))      # razor-sharp needle tip (world Z = 0.038m!)

    add_joint_drum(bm_ad, uv_ad, dp0, (1.0, 0.0, 0.0), 0.015, 0.026, 12, MAT_DARKSTEEL, MAT_GUNMETAL)
    # Tapered flat-faceted upper armor housing on lance arm (Ref 0!)
    add_strut_bar(bm_ad, uv_ad, dp0, dp1, 0.016, 0.026, MAT_DARKSTEEL, 0.002)
    # Slender parallel telescopic rods + serrated spine rail from dp1 to dp2
    add_strut_bar(bm_ad, uv_ad, dp1, dp2, 0.0085, 0.013, MAT_GUNMETAL, 0.0014)
    add_strut_rod(
        bm_ad, uv_ad,
        dp1 + Vector((0.0, 0.0, -0.014)),
        dp2 + Vector((0.0, 0.0, -0.010)),
        0.0042, 0.0038, 10, MAT_DARKSTEEL,
    )
    # Wrist gimbal collar + guard fins
    add_joint_drum(bm_ad, uv_ad, dp2, (1.0, 0.0, 0.0), 0.012, 0.022, 12, MAT_GUNMETAL, MAT_DARKSTEEL)
    # Sharp fluted conical plasma-cutter / drill needle (dp2 -> dp3)
    xf_nd, nd_len = _align_z_matrix(dp2, dp3)
    add_lathe(
        bm_ad, uv_ad,
        [
            (0.011, 0.000),
            (0.014, 0.012),
            (0.009, 0.020),
            (0.011, 0.028),
            (0.008, nd_len * 0.42),
            (0.005, nd_len * 0.74),
            (0.0012, nd_len),
        ],
        segs=16, mat_idx=MAT_SAWSTEEL, xform=xf_nd, cap_bot=True, cap_top=True,
        u_rep=1.0, v_scale=8.0,
    )
    # 3 tiny flared stabilizer fins around drill collar (Ref 0 & Ref 2!)
    for fk in range(3):
        fa = math.tau * fk / 3.0
        add_beveled_box(
            bm_ad, uv_ad, (0.003, 0.016, 0.026),
            xf_nd @ Matrix.Rotation(fa, 4, "Z")
            @ Matrix.Translation((0.0, 0.011, 0.020))
            @ Matrix.Rotation(math.radians(-18.0), 4, "X"),
            MAT_DARKSTEEL, 0.0005, 1, 6.0,
        )

    arm_drill_obj = finalize_mesh_obj(
        "Arm_Drill_C", bm_ad, mats, split_angle_deg=34.0,
        location=(0.0, 0.14, -0.14), parent=core_obj,
    )
    all_objs.append(arm_drill_obj)

    # -----------------------------------------------------------------------
    # 4F. Ventral_Drill (Lower Dark Tri-Claw Hull-Piercing Spike, Ref 0/1/2!)
    #     Pivot: (0.0, 0.02, -0.18) local -> world (0.0, 0.02, 0.24)
    #     Symmetric around local Z axis (Godot local Y axis) for rapid spin!
    # -----------------------------------------------------------------------
    bm_vd = bmesh.new()
    uv_vd = bm_vd.loops.layers.uv.new("UVMap")

    # Stepped ribbed dark-gunmetal rotary collar + tapered central drill spindle
    add_lathe(
        bm_vd, uv_vd,
        [
            (0.024,  0.005),
            (0.022, -0.015),
            (0.026, -0.022),
            (0.020, -0.032),
            (0.024, -0.040),
            (0.019, -0.052),
            (0.017, -0.115),
            (0.022, -0.132),
            (0.012, -0.158),
            (0.002, -0.182),
        ],
        segs=20, mat_idx=MAT_DARKSTEEL, cap_bot=True, cap_top=True, u_rep=1.0, v_scale=6.0,
    )
    # 3 curved menacing dark metallic tri-claw hull-piercing spikes fanning downward (Ref 0 & Ref 2!)
    for ck in range(3):
        ca = math.tau * ck / 3.0 + math.pi / 6.0
        dir_r = Vector((math.cos(ca), math.sin(ca), 0.0))
        c0 = dir_r * 0.014 + Vector((0.0, 0.0, -0.065))
        c1 = dir_r * 0.026 + Vector((0.0, 0.0, -0.125))
        c2 = dir_r * 0.038 + Vector((0.0, 0.0, -0.188))
        # Tapered curved spike blade
        xf_c1, l1 = _align_z_matrix(c0, c1)
        add_lathe(
            bm_vd, uv_vd, [(0.0095, 0.0), (0.0110, l1)],
            segs=10, mat_idx=MAT_DARKSTEEL, xform=xf_c1, cap_bot=True, cap_top=True,
        )
        xf_c2, l2 = _align_z_matrix(c1, c2)
        add_lathe(
            bm_vd, uv_vd, [(0.0110, 0.0), (0.0065, l2 * 0.55), (0.0014, l2)],
            segs=10, mat_idx=MAT_DARKSTEEL, xform=xf_c2, cap_bot=True, cap_top=True,
        )

    ventral_drill_obj = finalize_mesh_obj(
        "Ventral_Drill", bm_vd, mats, split_angle_deg=34.0,
        location=(0.0, 0.02, -0.18), parent=core_obj,
    )
    all_objs.append(ventral_drill_obj)

    # -----------------------------------------------------------------------
    # 4G. Articulated Spider Legs with Flat Beveled Magnetic Foot Pads at Z = 0.0!
    #     Leg_L:    pivot (-0.15, -0.06, -0.10) local -> world (-0.15, -0.06, 0.32)
    #     Leg_R:    pivot (+0.15, -0.06, -0.10) local -> world (+0.15, -0.06, 0.32)
    #     Leg_Rear: pivot ( 0.00, -0.16, -0.08) local -> world ( 0.00, -0.16, 0.34)
    # -----------------------------------------------------------------------
    def build_spider_leg(name, pivot_local, knee_rel, ankle_rel, foot_yaw_deg=0.0):
        bm_l = bmesh.new()
        uv_l = bm_l.loops.layers.uv.new("UVMap")

        p_hip = Vector((0.0, 0.0, 0.0))
        p_knee = Vector(knee_rel)
        p_ank = Vector(ankle_rel)
        # Ensure magnetic foot pad bottom rests EXACTLY at world Z = 0.0!
        world_hip_z = CORE_Z + pivot_local[2]
        local_floor_z = -world_hip_z
        foot_h = 0.024
        p_foot = Vector((p_ank.x, p_ank.y, local_floor_z))

        # Hip knuckle
        add_joint_drum(bm_l, uv_l, p_hip, (0.0, 1.0, 0.0), 0.018, 0.026, 14, MAT_DARKSTEEL, MAT_GUNMETAL)

        # Heavy chamfered upper femur strut (Ref 1 & Ref 2 blocky armored thigh!)
        add_strut_bar(bm_l, uv_l, p_hip, p_knee, 0.024, 0.032, MAT_GUNMETAL, 0.003)
        # Dark reinforcing spine bar on top of femur
        add_strut_bar(
            bm_l, uv_l,
            p_hip + Vector((0.0, 0.0, 0.014)),
            p_knee + Vector((0.0, 0.0, 0.014)),
            0.012, 0.010, MAT_DARKSTEEL, 0.0015,
        )

        # Prominent octagonal armored knee housing + rotary drum (Ref 0 & Ref 2!)
        add_beveled_box(
            bm_l, uv_l, (0.038, 0.044, 0.048),
            Matrix.Translation(p_knee), MAT_GUNMETAL, 0.005, 1, 3.8,
        )
        add_joint_drum(bm_l, uv_l, p_knee, (0.0, 1.0, 0.0), 0.017, 0.046, 14, MAT_DARKSTEEL, MAT_GUNMETAL)

        # Lower shin: main tapered steel leg column + parallel hydraulic shock piston (Ref 0/1/2!)
        shin_mid = p_knee.lerp(p_ank, 0.55)
        add_strut_bar(bm_l, uv_l, p_knee, shin_mid, 0.022, 0.028, MAT_GUNMETAL, 0.0025)
        add_strut_bar(bm_l, uv_l, shin_mid, p_ank, 0.015, 0.019, MAT_GUNMETAL, 0.0020)
        # Parallel hydraulic damper cylinder + slender shiny piston rod
        off_p = Vector((0.0, -0.022, 0.0)) if abs(knee_rel[0]) > 0.05 else Vector((0.022, 0.0, 0.0))
        add_strut_rod(
            bm_l, uv_l,
            p_knee + off_p + Vector((0.0, 0.0, -0.015)),
            shin_mid + off_p * 0.85,
            0.0078, 0.0075, 10, MAT_DARKSTEEL,
        )
        add_strut_rod(
            bm_l, uv_l,
            shin_mid + off_p * 0.85,
            p_ank + off_p * 0.60,
            0.0044, 0.0044, 10, MAT_SAWSTEEL,
        )

        # Ankle clevis joint connecting shin to magnetic foot pad
        add_joint_drum(bm_l, uv_l, p_ank, (1.0, 0.0, 0.0), 0.013, 0.026, 12, MAT_DARKSTEEL, MAT_GUNMETAL)
        add_strut_bar(
            bm_l, uv_l, p_ank, Vector((p_foot.x, p_foot.y, local_floor_z + foot_h)),
            0.016, 0.018, MAT_DARKSTEEL, 0.002,
        )

        # FLAT BEVELED RECTANGULAR MAGNETIC FOOT PAD resting cleanly at world Z = 0.0 (Ref 0 & Ref 2!)
        xf_ft = Matrix.Translation((p_foot.x, p_foot.y, local_floor_z)) @ Matrix.Rotation(
            math.radians(foot_yaw_deg), 4, "Z"
        )
        # Dark magnetic clamp sole plate (bottom exactly at z = 0.0!)
        sole_bot = [(-0.036, -0.048), (0.036, -0.048), (0.032, 0.052), (-0.032, 0.052)]
        sole_top = [(-0.034, -0.046), (0.034, -0.046), (0.030, 0.050), (-0.030, 0.050)]
        add_tapered_prism(
            bm_l, uv_l, sole_bot, sole_top, 0.000, 0.008, xf_ft,
            mat_idx=MAT_DARKSTEEL, bevel_w=0.0018, segs=1, uv_scale=4.0,
        )
        # Armored chamfered gunmetal foot carapace above magnetic sole
        cap_bot = [(-0.033, -0.044), (0.033, -0.044), (0.029, 0.048), (-0.029, 0.048)]
        cap_top = [(-0.024, -0.032), (0.024, -0.032), (0.020, 0.036), (-0.020, 0.036)]
        add_tapered_prism(
            bm_l, uv_l, cap_bot, cap_top, 0.007, foot_h, xf_ft,
            mat_idx=MAT_GUNMETAL, bevel_w=0.0032, segs=1, uv_scale=4.0,
        )

        leg_obj = finalize_mesh_obj(
            name, bm_l, mats, split_angle_deg=35.0,
            location=pivot_local, parent=core_obj,
        )
        all_objs.append(leg_obj)
        return leg_obj

    # Left spider leg: hip (-0.15, -0.06, -0.10) -> foot world (-0.25, +0.02, 0.00)
    build_spider_leg(
        "Leg_L",
        pivot_local=(-0.15, -0.06, -0.10),
        knee_rel=(-0.115, 0.035, -0.035),
        ankle_rel=(-0.100, 0.075, -0.285),
        foot_yaw_deg=14.0,
    )
    # Right spider leg: hip (+0.15, -0.06, -0.10) -> foot world (+0.25, +0.02, 0.00)
    build_spider_leg(
        "Leg_R",
        pivot_local=(0.15, -0.06, -0.10),
        knee_rel=(0.115, 0.035, -0.035),
        ankle_rel=(0.100, 0.075, -0.285),
        foot_yaw_deg=-14.0,
    )
    # Rear stabilizing spider leg: hip (0.0, -0.16, -0.08) -> foot world (0.0, -0.35, 0.00)
    build_spider_leg(
        "Leg_Rear",
        pivot_local=(0.0, -0.16, -0.08),
        knee_rel=(0.0, -0.155, -0.040),
        ankle_rel=(0.0, -0.195, -0.305),
        foot_yaw_deg=180.0,
    )

    out_glb = os.path.join(repo_root, "assets", "env", "buzz_droid_aaa.glb")
    return export_glb_and_inspect(all_objs, out_glb, jpeg_quality=85)


# ===========================================================================
# 5. Asset 2 Builder: Episode III CIS Discord Missile
# ===========================================================================

def build_discord_missile(repo_root, tmp_dir):
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "discord_tex")
    os.makedirs(tex_dir, exist_ok=True)

    (pn_alb, pn_nrm, pn_orm), (ph_alb, ph_nrm, ph_orm), (pe_alb, pe_emi) = gen_discord_missile_maps(
        tex_dir, size=1024
    )
    ds_alb, ds_nrm, ds_orm = gen_buzz_dark_steel_maps(tex_dir, size=512)

    MAT_NOSE = 0
    MAT_HULL = 1
    MAT_DARK = 2
    MAT_EXH  = 3

    mats = [
        make_pbr_material("Discord_PayloadNose", pn_alb, pn_nrm, pn_orm, nrm_strength=1.15),
        make_pbr_material("Discord_TorpedoHull", ph_alb, ph_nrm, ph_orm, nrm_strength=1.10),
        make_pbr_material("Discord_DarkTrim", ds_alb, ds_nrm, ds_orm, nrm_strength=0.95),
        make_pbr_material(
            "Discord_IonExhaust", alb_path=pe_alb, emi_path=pe_emi,
            metallic=0.10, roughness=0.20, emi_str=11.0,
        ),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # Missile runs along +Y forward (tail at Y = -0.90m, blunt nose tip at Y = +0.90m, L = 1.80m)
    # Local lathe +Z rotated -90 deg around X -> points along +Y!
    xf_fwd = Matrix.Rotation(math.radians(-90.0), 4, "X")

    # 1. Blunt Conical Split Payload Nose Fairing (Y = +0.18 to +0.90)
    #    Slightly bulbous ogive profile holding folded buzz droid pods inside!
    nose_prof = [
        (0.140, 0.18),
        (0.156, 0.21),
        (0.158, 0.34),
        (0.150, 0.48),
        (0.132, 0.62),
        (0.105, 0.74),
        (0.074, 0.83),
        (0.052, 0.88),
        (0.036, 0.90),
    ]
    add_lathe(
        bm, uv, nose_prof, segs=36, mat_idx=MAT_NOSE, xform=xf_fwd,
        cap_bot=True, cap_top=True, u_rep=1.0, v_normalized=True,
    )
    # Recessed blunt sensor fuse cap at very tip (+0.90)
    add_lathe(
        bm, uv, [(0.034, 0.896), (0.028, 0.908), (0.018, 0.910)],
        segs=24, mat_idx=MAT_DARK, xform=xf_fwd, cap_bot=False, cap_top=True,
    )

    # 4 Real 3D Explosive-Bolt Fairing Split Hinges & Seam Straps along the nosecone!
    for k in range(4):
        ang = math.tau * k / 4.0
        rot_y = Matrix.Rotation(ang, 4, "Y")
        # Separation explosive-bolt latch block right at fairing collar (Y = +0.21)
        add_beveled_box(
            bm, uv, (0.026, 0.072, 0.018),
            rot_y @ Matrix.Translation((0.0, 0.22, 0.156)),
            MAT_DARK, 0.0025, 1, 4.0,
        )
        # Raised recessed fairing seam channel trim rib forward along ogive
        add_beveled_box(
            bm, uv, (0.012, 0.34, 0.010),
            rot_y @ Matrix.Translation((0.0, 0.49, 0.138))
            @ Matrix.Rotation(math.radians(-12.5), 4, "X"),
            MAT_DARK, 0.0018, 1, 4.0,
        )

    # 2. Cylindrical CIS Warhead & Motor Fuselage (Y = -0.78 to +0.18)
    hull_prof = [
        (0.112, -0.78),
        (0.126, -0.72),
        (0.132, -0.58),
        (0.132, -0.34),
        (0.144, -0.28),
        (0.146,  0.14),
        (0.138,  0.18),
    ]
    add_lathe(
        bm, uv, hull_prof, segs=36, mat_idx=MAT_HULL, xform=xf_fwd,
        cap_bot=True, cap_top=True, u_rep=1.0, v_normalized=True,
    )

    # Armored circumferential stiffening collars & launch-rail mounting lugs
    for ry, rr in ((-0.68, 0.134), (-0.31, 0.148), (0.16, 0.152)):
        add_lathe(
            bm, uv,
            [(rr - 0.006, ry - 0.022), (rr + 0.005, ry - 0.012), (rr + 0.005, ry + 0.012), (rr - 0.006, ry + 0.022)],
            segs=36, mat_idx=MAT_DARK, xform=xf_fwd, cap_bot=False, cap_top=False,
        )

    # 4 Longitudinal cable conduits / pylon launch lugs (top, bottom, port, starboard)
    for k in range(4):
        ang = math.tau * k / 4.0
        rot_y = Matrix.Rotation(ang, 4, "Y")
        add_beveled_box(
            bm, uv, (0.020, 0.84, 0.016),
            rot_y @ Matrix.Translation((0.0, -0.25, 0.146)),
            MAT_DARK, 0.0025, 1, 3.0,
        )
        # Forward & aft launch rail attachment hooks on dorsal/ventral spines
        if k in (0, 2):
            for ly in (-0.18, 0.08):
                add_beveled_box(
                    bm, uv, (0.028, 0.056, 0.028),
                    rot_y @ Matrix.Translation((0.0, ly, 0.162)),
                    MAT_HULL, 0.003, 1, 4.0,
                )

    # 3. 4 Swept Beveled X-Configuration Tail Stabilizer Fins (45, 135, 225, 315 deg)
    for k in range(4):
        ang = math.radians(45.0 + 90.0 * k)
        rot_y = Matrix.Rotation(ang, 4, "Y")
        # Root fin mounting fairing along aft motor casing
        add_beveled_box(
            bm, uv, (0.028, 0.44, 0.030),
            rot_y @ Matrix.Translation((0.0, -0.58, 0.132)),
            MAT_DARK, 0.0035, 1, 3.5,
        )
        # Swept airfoil-beveled stabilizer fin blade (root Z=0.13 -> tip Z=0.36)
        fin_root = [(-0.011, -0.80), (0.011, -0.80), (0.011, -0.34), (-0.011, -0.34)]
        fin_tip  = [(-0.005, -0.86), (0.005, -0.86), (0.005, -0.60), (-0.005, -0.60)]
        add_tapered_prism(
            bm, uv, fin_root, fin_tip, 0.125, 0.355, rot_y,
            mat_idx=MAT_HULL, side_mat_idx=MAT_HULL, bevel_w=0.0032, segs=1, uv_scale=2.5,
        )
        # Beveled dark leading-edge reinforcement strip on each swept fin
        add_beveled_box(
            bm, uv, (0.014, 0.032, 0.275),
            rot_y @ Matrix.Translation((0.0, -0.47, 0.245))
            @ Matrix.Rotation(math.radians(-48.0), 4, "X"),
            MAT_DARK, 0.0020, 1, 4.0,
        )
        # Armored dark fin-tip stabilizer pod/rail
        add_beveled_box(
            bm, uv, (0.015, 0.29, 0.018),
            rot_y @ Matrix.Translation((0.0, -0.73, 0.358)),
            MAT_DARK, 0.0025, 1, 4.0,
        )

    # 4. Recessed Ion / Rocket Thruster Nozzle with Glowing Orange Exhaust Ring (Y = -0.90 to -0.76)
    nozzle_prof = [
        (0.118, -0.76),
        (0.126, -0.81),
        (0.118, -0.87),
        (0.104, -0.90),
        (0.088, -0.90),
        (0.084, -0.84),
    ]
    add_lathe(
        bm, uv, nozzle_prof, segs=36, mat_idx=MAT_DARK, xform=xf_fwd,
        cap_bot=False, cap_top=False, u_rep=2.0, v_scale=4.0,
    )
    # 8 external nozzle cooling ribs
    for rk in range(8):
        ra = math.tau * rk / 8.0
        add_beveled_box(
            bm, uv, (0.010, 0.105, 0.016),
            Matrix.Rotation(ra, 4, "Y") @ Matrix.Translation((0.0, -0.835, 0.122)),
            MAT_HULL, 0.0018, 1, 5.0,
        )
    # Closed solid glowing orange-amber thruster exhaust core + glowing inner throat ring!
    # Closed manifold ensures recalc_face_normals ALWAYS aims the glowing face cleanly out -Y!
    exh_prof = [
        (0.082, -0.835),
        (0.086, -0.892),
        (0.078, -0.896),
        (0.056, -0.884),
        (0.026, -0.876),
    ]
    add_lathe(
        bm, uv, exh_prof, segs=32, mat_idx=MAT_EXH, xform=xf_fwd,
        cap_bot=True, cap_top=True, planar_radial_uv=True,
    )

    missile_obj = finalize_mesh_obj(
        "CIS_DiscordMissile", bm, mats, split_angle_deg=36.0, location=(0.0, 0.0, 0.0),
    )
    out_glb = os.path.join(repo_root, "assets", "env", "discord_missile_aaa.glb")
    return export_glb_and_inspect(missile_obj, out_glb, jpeg_quality=85)


# ===========================================================================
# 6. 4-Panel 1600x900 Studio Contact Sheet Renderer
#    Re-imports BOTH exported GLBs fresh into Blender 5.3 EEVEE (AgX)
# ===========================================================================

def _setup_studio(key_az=45.0, add_floor=True):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 800
    scene.render.resolution_y = 426
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.25

    # Neutral dark-charcoal studio world (matches Ref 0's sleek studio mood while letting
    # silver honeycomb, olive-yellow shells, obsidian dome & glowing crimson eyes POP!)
    world = bpy.data.worlds.new("BuzzStudioWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.048, 0.052, 0.062, 1.0)
        bg.inputs["Strength"].default_value = 0.85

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
    # 3-point studio softbox rig relative to camera azimuth
    add_area(
        "KeySoftbox",
        (math.cos(az + 0.55) * 3.4, math.sin(az + 0.55) * 3.4, 2.6),
        (0.0, 0.0, 0.42), 280.0, 2.2, 2.2, (1.00, 0.97, 0.92),
    )
    add_area(
        "FillSoftbox",
        (math.cos(az - 1.35) * 3.2, math.sin(az - 1.35) * 3.2, 1.4),
        (0.0, 0.0, 0.42), 120.0, 2.6, 2.0, (0.72, 0.84, 1.00),
    )
    add_area(
        "RimSoftbox",
        (math.cos(az + 2.75) * 3.0, math.sin(az + 2.75) * 3.0, 2.0),
        (0.0, 0.0, 0.42), 185.0, 1.8, 1.8, (0.88, 0.94, 1.00),
    )
    add_area(
        "UnderBounce",
        (math.cos(az + 0.10) * 2.4, math.sin(az + 0.10) * 2.4, 0.35),
        (0.0, 0.0, 0.25), 95.0, 2.4, 1.2, (0.86, 0.90, 0.98),
    )

    if add_floor:
        # Subtle dark brushed studio cyclorama floor right at Z = 0.0 so magnetic feet ground visibly
        bm_f = bmesh.new()
        bmesh.ops.create_circle(bm_f, cap_ends=True, radius=4.5, segments=48)
        m_f = bpy.data.meshes.new("StudioFloor")
        bm_f.to_mesh(m_f)
        bm_f.free()
        mat_f = make_pbr_material(
            "StudioFloorMat", base_color=(0.055, 0.058, 0.066, 1.0),
            metallic=0.10, roughness=0.52,
        )
        m_f.materials.append(mat_f)
        o_f = bpy.data.objects.new("StudioFloor", m_f)
        o_f.location = (0.0, 0.0, -0.001)
        bpy.context.collection.objects.link(o_f)


def _scene_mesh_bounds(exclude_names=("StudioFloor",)):
    bmin = Vector((1e9, 1e9, 1e9))
    bmax = Vector((-1e9, -1e9, -1e9))
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH" or obj.name in exclude_names:
            continue
        for corner in obj.bound_box:
            wc = obj.matrix_world @ Vector(corner)
            bmin.x = min(bmin.x, wc.x)
            bmin.y = min(bmin.y, wc.y)
            bmin.z = min(bmin.z, wc.z)
            bmax.x = max(bmax.x, wc.x)
            bmax.y = max(bmax.y, wc.y)
            bmax.z = max(bmax.z, wc.z)
    center = (bmin + bmax) * 0.5
    size = bmax - bmin
    radius = max(0.2, size.length * 0.5)
    return bmin, bmax, center, size, radius


def render_contact_sheet(repo_root, sheet_out, stats_map, tmp_dir):
    os.makedirs(tmp_dir, exist_ok=True)
    os.makedirs(os.path.dirname(sheet_out), exist_ok=True)
    env_dir = os.path.join(repo_root, "assets", "env")

    # After glTF Y-up export + fresh re-import into Blender:
    # Buzz Droid: Forward = +Y, Up = +Z, Right = +X, Feet at Z = 0.0!
    # Discord Missile: Nose = +Y, Tail = -Y, Up = +Z!
    panels = [
        # Panel 1: Full-Body Hero 3/4 Front View of Buzz Droid (matching Ref 0 exact framing!)
        # Generous full-body framing: feet & saw blade to whip antenna tip cleanly inside frame!
        (
            "buzz_droid_aaa.glb",
            "1. BUZZ DROID -- Hero 3/4 Front (Ep III Ref 0 Match)",
            (-0.44, 0.88, 0.22), (0.00, 0.02, 0.44), 3.22, 46.0, True,
        ),
        # Panel 2: Tight Macro Close-Up of ALL 3 Eyes, Scalloped Yellow/Black Shell, Silver Hex & 28-Tooth Saw!
        (
            "buzz_droid_aaa.glb",
            "2. BUZZ DROID -- Macro: 3-Eye Stack, Scalloped Shell, Hex & Buzz Saw",
            (-0.46, 0.88, 0.16), (-0.12, 0.10, 0.36), 2.18, 46.0, True,
        ),
        # Panel 3: Full-Body Rear/Side 3/4 View (3 Spider Legs + Magnetic Feet, Whip Antenna, Cones & Trusses)
        (
            "buzz_droid_aaa.glb",
            "3. BUZZ DROID -- Rear/Side 3/4: Legs, Whip Antenna, Cones & Trusses",
            (0.84, -0.74, 0.26), (0.00, -0.04, 0.44), 3.16, 46.0, True,
        ),
        # Panel 4: Full-Body Hero 3/4 View of CIS Discord Missile (Split Payload Nose + Fins + Glowing Exhaust!)
        (
            "discord_missile_aaa.glb",
            "4. CIS DISCORD MISSILE -- Hero 3/4 (Split Payload Nose, Fins & Exhaust)",
            (0.76, -0.68, 0.25), (0.00, 0.02, 0.00), 2.75, 46.0, False,
        ),
    ]

    rendered = []
    for pi, (glb_name, label, dir_vec, target_pt, dist_mul, lens, use_floor) in enumerate(panels):
        glb_path = os.path.join(env_dir, glb_name)
        if not os.path.isfile(glb_path):
            print(f"SKIP RENDER (missing): {glb_path}")
            continue
        clear_scene()
        bpy.ops.import_scene.gltf(filepath=glb_path)

        bmin, bmax, center, size, rad = _scene_mesh_bounds()
        if pi == 0:
            reimp = sorted(o.name for o in bpy.context.scene.objects if o.type == "MESH")
            print(
                f"VERIFIED RE-IMPORTED BUZZ DROID: {len(reimp)} meshes={reimp} | "
                f"bounds=({bmin.x:.3f}..{bmax.x:.3f}, {bmin.y:.3f}..{bmax.y:.3f}, {bmin.z:.3f}..{bmax.z:.3f}) | "
                f"size=({size.x:.3f}m x {size.y:.3f}m x {size.z:.3f}m)"
            )
            stats_map[glb_name]["world_size_m"] = [round(size.x, 3), round(size.y, 3), round(size.z, 3)]
            stats_map[glb_name]["world_min_z"] = round(bmin.z, 4)
        if pi == 3:
            print(
                f"VERIFIED RE-IMPORTED DISCORD MISSILE: "
                f"size=({size.x:.3f}m x {size.y:.3f}m x {size.z:.3f}m)"
            )
            stats_map[glb_name]["world_size_m"] = [round(size.x, 3), round(size.y, 3), round(size.z, 3)]

        dv = Vector(dir_vec).normalized()
        az_deg = math.degrees(math.atan2(dv.y, dv.x))
        _setup_studio(key_az=az_deg, add_floor=use_floor)

        target = Vector(target_pt)
        cam_pos = target + dv * (rad * dist_mul)

        scene = bpy.context.scene
        cam_d = bpy.data.cameras.new("StudioCam")
        cam_d.clip_start = 0.02
        cam_d.clip_end = 100.0
        cam_d.lens = lens
        cam_o = bpy.data.objects.new("StudioCam", cam_d)
        bpy.context.collection.objects.link(cam_o)
        scene.camera = cam_o
        cam_o.location = cam_pos
        cam_o.rotation_euler = (target - cam_pos).to_track_quat("-Z", "Y").to_euler()

        png_p = os.path.join(tmp_dir, f"panel_{pi:02d}.png")
        scene.render.filepath = png_p
        bpy.ops.render.render(write_still=True)

        st = stats_map.get(glb_name)
        sub_txt = f"{st['tris']:,} tris | {st['size_mb']:.2f} MB" if st else ""
        rendered.append((label, sub_txt, png_p))

    # Assemble crisp 1600x900 2x2 studio contact sheet (800x426 tiles + 48px header = 1600x900!)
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

    buzz_st = stats_map.get("buzz_droid_aaa.glb", {})
    disc_st = stats_map.get("discord_missile_aaa.glb", {})
    hdr_txt = (
        f"OMEGA SQUADRONS v0.24.3 -- EPISODE III BUZZ DROID ({buzz_st.get('tris', 0):,} tris, "
        f"{buzz_st.get('size_mb', 0):.2f} MB, 11 nodes) & DISCORD MISSILE "
        f"({disc_st.get('tris', 0):,} tris, {disc_st.get('size_mb', 0):.2f} MB)"
    )
    draw.rectangle([0, 0, 1600, hdr_h], fill=(14, 18, 26))
    draw.text((16, 13), hdr_txt, fill=(235, 240, 248), font=font_hdr)

    for idx, (lbl, sub_txt, png_p) in enumerate(rendered):
        r = idx // 2
        c = idx % 2
        im = Image.open(png_p).convert("RGB").resize((tile_w, tile_h), Image.LANCZOS)
        x0 = c * tile_w
        y0 = hdr_h + r * tile_h
        sheet.paste(im, (x0, y0))
        draw.rectangle([x0, y0, x0 + tile_w, y0 + 26], fill=(12, 15, 22))
        draw.text((x0 + 10, y0 + 5), lbl, fill=(238, 242, 250), font=font_lbl)
        if sub_txt:
            draw.text((x0 + tile_w - 178, y0 + 6), sub_txt, fill=(242, 210, 96), font=font_sub)
        draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + tile_h - 1], outline=(56, 66, 84), width=2)

    sheet.save(sheet_out, format="PNG", optimize=True)
    print(f"RENDERED 4-PANEL STUDIO CONTACT SHEET: {sheet_out} ({sheet.width}x{sheet.height})")


def main():
    repo_root, sheet_out, only_set, skip_render = parse_args()
    tmp_dir = os.path.join(repo_root, "tools", "_tmp_buzz_droid_v0243")
    os.makedirs(tmp_dir, exist_ok=True)

    builders = {
        "buzz_droid": build_buzz_droid,
        "discord_missile": build_discord_missile,
    }

    summary_json = os.path.splitext(sheet_out)[0] + "_stats.json"
    stats_map = {}
    if only_set is not None and os.path.isfile(summary_json):
        try:
            with open(summary_json, "r", encoding="utf-8") as f:
                stats_map = json.load(f)
        except Exception:
            stats_map = {}

    for key in ("buzz_droid", "discord_missile"):
        if only_set is not None and key not in only_set:
            continue
        print(f"=== BUILDING {key} ===")
        st = builders[key](repo_root, tmp_dir)
        stats_map[st["file"]] = st

    if not skip_render:
        render_contact_sheet(
            repo_root, sheet_out, stats_map, os.path.join(tmp_dir, "renders")
        )

    os.makedirs(os.path.dirname(summary_json), exist_ok=True)
    with open(summary_json, "w", encoding="utf-8") as f:
        json.dump(stats_map, f, indent=2)

    if os.path.isdir(tmp_dir):
        shutil.rmtree(tmp_dir, ignore_errors=True)
    print("BUZZ_DROID_V0243_OK")


if __name__ == "__main__":
    main()
