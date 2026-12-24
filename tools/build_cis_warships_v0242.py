#!/usr/bin/env python3
"""
Build TWO Film-Reference AAA CIS Separatist Capital Ships for Omega Squadrons
in Blender 5.3.1 (Episode III: Revenge of the Sith / The Clone Wars):

  1. assets/env/providence_aaa.glb
     - 1:1 Film-Accurate Episode III Providence-class Carrier/Destroyer
       (Invisible Hand), ~340m length, 32k-42k tris, <= 4.5 MB.
     - EXACT 4 named mesh objects:
         Providence_Hull, Sub_SensorSpire, Sub_ShieldGen, Sub_Broadside
     - Nose pointing -Z (glTF Y-up), Stern +Z, Dorsal +Y, Starboard +X.

  2. assets/env/cis_missile_frigate_aaa.glb
     - Film-Accurate Episode III / Clone Wars CIS Heavy Munitions / Missile
       Frigate, ~280m length, 26k-36k tris, <= 4.0 MB.
     - Aggressive twin-prow split armored forward hull, recessed dorsal &
       lateral multi-cell heavy concussion-missile / proton-torpedo launch
       bays with subtle red-amber armed status LEDs, multi-tiered swept CIS
       bridge pylon, recessed lateral droid launch bays with faint cyan
       magnetic shields, and 4 glowing pale-cyan CIS ion thruster bells.
     - Nose pointing -Z (glTF Y-up), Stern +Z, Dorsal +Y, Starboard +X.

Re-imports both exported GLBs fresh into Blender 5.3 EEVEE (AgX, dark
space-navy backdrop) and renders an 8-panel (4x2) studio contact sheet.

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
    r"\scratch\v0242_cis_warships_sheet.png"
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
# 1. Procedural Vectorized 2K/1K PBR Texture Synthesis (NumPy + PIL)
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


def _aniso_streak_noise(size, period_x=64, period_y=5, seed=91):
    """Directional fore-to-aft weathering grime streaks (along image Y / hull length)."""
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
    rgb = np.stack(
        [nx / ln * 0.5 + 0.5, ny / ln * 0.5 + 0.5, nz / ln * 0.5 + 0.5], axis=-1
    )
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def _save_jpg(arr_u8, path, quality=83):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(arr_u8, mode="RGB").save(
        path, format="JPEG", quality=quality, optimize=True
    )


def _build_cis_aztek_grid(
    size, seed=2005, row_range=(44, 148), col_range=(52, 168), hatch_prob=0.26
):
    """
    ILM Episode III capital-ship machined titanium plating: elongated naval hull
    plates with subtle tonal variation, fine chamfer seams, and micro-rivets.
    """
    S = size
    rng = np.random.default_rng(seed)
    seam = np.zeros((S, S), dtype=np.float32)
    bevel = np.zeros((S, S), dtype=np.float32)
    pvar = np.zeros((S, S), dtype=np.float32)
    pheight = np.zeros((S, S), dtype=np.float32)
    rivet = np.zeros((S, S), dtype=np.float32)

    sw = max(1, S // 680)
    y_cuts = [0]
    cy = 0
    while cy < S - row_range[0]:
        cy += int(rng.integers(row_range[0], row_range[1]))
        if cy < S - row_range[0] // 2:
            y_cuts.append(cy)
    y_cuts.append(S)

    for iy in range(len(y_cuts) - 1):
        y0, y1 = y_cuts[iy], y_cuts[iy + 1]
        seam[y0 : min(S, y0 + sw), :] = 0.88
        if y0 + sw * 2 < S:
            bevel[y0 + sw : min(S, y0 + sw * 2), :] += 0.36
        if y0 - sw >= 0:
            bevel[y0 - sw : y0, :] -= 0.18

        brng = np.random.default_rng(seed + 1300 + iy * 41)
        x_cuts = [0]
        cx = 0
        while cx < S - col_range[0]:
            cx += int(brng.integers(col_range[0], col_range[1]))
            if cx < S - col_range[0] // 2:
                x_cuts.append(cx)
        x_cuts.append(S)

        for ix in range(len(x_cuts) - 1):
            x0, x1 = x_cuts[ix], x_cuts[ix + 1]
            seam[y0:y1, x0 : min(S, x0 + sw)] = 0.78
            if x0 + sw * 2 < S:
                bevel[y0:y1, x0 + sw : min(S, x0 + sw * 2)] += 0.30
            pv = float(brng.uniform(-0.085, 0.085))
            ph = float(brng.uniform(-0.18, 0.22))
            pvar[y0:y1, x0:x1] = pv
            pheight[y0:y1, x0:x1] = ph

            if (y1 - y0) >= 26 and (x1 - x0) >= 26:
                off = max(4, sw * 2 + 2)
                for ry in (y0 + off, y1 - off - 1):
                    for rx in (x0 + off, x1 - off - 1):
                        if 0 <= ry < S - 1 and 0 <= rx < S - 1:
                            rivet[ry : ry + 2, rx : rx + 2] = 0.85

            if brng.random() < hatch_prob and (y1 - y0) > 34 and (x1 - x0) > 34:
                hy0 = y0 + max(8, (y1 - y0) // 4)
                hy1 = y1 - max(8, (y1 - y0) // 4)
                hx0 = x0 + max(8, (x1 - x0) // 4)
                hx1 = x1 - max(8, (x1 - x0) // 4)
                seam[hy0 : hy0 + sw, hx0:hx1] = 0.68
                seam[max(0, hy1 - sw) : hy1, hx0:hx1] = 0.68
                seam[hy0:hy1, hx0 : hx0 + sw] = 0.68
                seam[hy0:hy1, max(0, hx1 - sw) : hx1] = 0.68
                pvar[hy0:hy1, hx0:hx1] += float(brng.uniform(-0.06, 0.06))
                pheight[hy0:hy1, hx0:hx1] += float(brng.uniform(-0.20, 0.20))

    return seam, bevel, pvar, pheight, rivet


def _paint_cis_hex_emblem(
    white_mask, blue_mask, xx, yy, u_center, v_center, du_rad, dv_rad, rot_rad=0.0
):
    """
    Paints the authentic Star Wars Episode III CIS Confederacy of Independent
    Systems hexagonal Separatist roundel directly into mask arrays with exact
    aspect-ratio compensation (du_rad, dv_rad) so it is ZERO-stretch on 3D hulls!
    """
    du = xx - u_center
    du = (du + 0.5) % 1.0 - 0.5
    vv = 1.0 - yy
    dv = vv - v_center

    nx = du / max(1e-6, du_rad)
    ny = dv / max(1e-6, dv_rad)
    if abs(rot_rad) > 1e-6:
        cr, sr = math.cos(rot_rad), math.sin(rot_rad)
        rx = nx * cr - ny * sr
        ry = nx * sr + ny * cr
    else:
        rx, ry = nx, ny

    ax = np.abs(rx)
    ay = np.abs(ry)
    hex_d = np.maximum(ay, ax * 0.8660254 + ay * 0.5)
    rad = np.sqrt(rx * rx + ry * ry) + 1e-6
    ang = np.arctan2(ry, rx)

    outer_bg = hex_d <= 1.06
    outer_ring = (hex_d <= 1.00) & (hex_d >= 0.84)
    spoke_phase = np.abs(np.sin(ang * 3.0))
    spoke_gap = (spoke_phase * rad) < 0.082
    inner_wedges = (hex_d <= 0.74) & (hex_d >= 0.26) & (~spoke_gap)
    inner_hub_ring = (hex_d <= 0.24) & (hex_d >= 0.14)
    emblem_white = outer_ring | inner_wedges | inner_hub_ring
    emblem_blue = outer_bg & (~emblem_white)

    white_mask[:] = np.maximum(white_mask, emblem_white.astype(np.float32))
    blue_mask[:] = np.maximum(blue_mask, emblem_blue.astype(np.float32))


def gen_providence_hull_atlas(tex_dir, prefix, size=2048, seed=2005, quality=83):
    """
    2K UV-mapped PBR Hull Atlas for the Episode III Providence-class (Invisible Hand):
      - UV u (X axis, 0..1): circumference (0=dorsal, 0.25=stbd, 0.50=ventral, 0.75=port)
      - UV v (1 - row/S, 0..1): stern (Y=-148) to prow neck (Y=+142)
      - Authentic ILM battleship banded cool steel-grey / pale titanium-silver armor
      - Deep weathered Episode III Separatist royal-blue transverse hull stripes
      - Crisp weathered white-and-blue hexagonal CIS Separatist emblem on port & stbd!
    """
    S = size
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    vv = 1.0 - yy
    y_world = -148.0 + vv * 290.0

    fbm_big = _fbm_tileable(S, 5, 5, seed=seed)
    fbm_med = _fbm_tileable(S, 16, 4, seed=seed + 37)
    fbm_fine = _fbm_tileable(S, 52, 3, seed=seed + 71)
    streaks = _aniso_streak_noise(S, period_x=88, period_y=4, seed=seed + 109)
    seam, bevel, pvar, pheight, rivet = _build_cis_aztek_grid(
        S, seed=seed + 17, row_range=(48, 152), col_range=(56, 176), hatch_prob=0.26
    )

    # Distinct Episode III Invisible Hand wide alternating cool-grey transverse hull bands
    # (clearly visible across the forward bow and flank in the user's reference photo!)
    band_cycle = np.sin(y_world * 0.22 + 0.35)
    band_wide = np.clip(band_cycle * 1.8, -1.0, 1.0) * 0.5
    band_fine = (np.sin(y_world * 0.48 - 0.8) > 0.25).astype(np.float32) * 0.25 - 0.12
    trans_band = band_wide * 0.68 + band_fine * 0.32

    # Crisp fine longitudinal & transverse structural bulkhead lines
    long_seam = (np.abs(np.sin(xx * math.tau * 14.0)) < 0.011).astype(np.float32)
    trans_seam = (np.abs(np.sin(vv * math.tau * 20.0)) < 0.009).astype(np.float32)
    comb_seam = np.clip(seam * 0.72 + long_seam * 0.45 + trans_seam * 0.55, 0.0, 1.0)

    # Dark shadowed horizontal waist crease groove (starboard u~0.278, port u~0.722)
    d_stbd_waist = np.abs(xx - 0.278)
    d_port_waist = np.abs(xx - 0.722)
    waist_trench = np.exp(-(np.minimum(d_stbd_waist, d_port_waist) ** 2) / 0.00020)
    waist_trench *= np.clip((y_world + 124.0) / 30.0, 0.0, 1.0) * np.clip(
        (126.0 - y_world) / 26.0, 0.0, 1.0
    )

    # Base cool brushed steel-grey / pale titanium-silver CIS armor
    base_steel = np.array([0.48, 0.51, 0.56], dtype=np.float32)[None, None, :]
    dark_steel = np.array([0.30, 0.33, 0.38], dtype=np.float32)[None, None, :]
    grime_col = np.array([0.12, 0.14, 0.17], dtype=np.float32)[None, None, :]

    alb = base_steel * (
        1.0
        + pvar[..., None] * 0.65
        + trans_band[..., None] * 0.22
        + (fbm_big[..., None] - 0.5) * 0.15
        + (fbm_fine[..., None] - 0.5) * 0.06
    )
    ventral_m = np.exp(-((xx - 0.50) ** 2) / 0.028)
    alb = alb * (1.0 - ventral_m[..., None] * 0.22) + dark_steel * (
        ventral_m[..., None] * 0.22
    )

    # --- ICONIC EPISODE III SEPARATIST ROYAL-BLUE TRANSVERSE HULL STRIPES ---
    # Deep weathered navy/royal-blue matching the Invisible Hand reference photo!
    stripe_ranges = [
        ( 24.0,  46.0),  # Forward royal-blue band cradling the white CIS hex emblem!
        (  3.0,  19.0),  # Broad mid-forward blue band
        (-16.0,  -2.0),  # Midship wide blue band
        (-28.0, -21.0),  # Crisp narrower blue stripe
        (-46.0, -33.0),  # Mid-aft broad blue band
        (-58.0, -52.0),  # Aft transition accent stripe
    ]
    blue_stripe = np.zeros((S, S), dtype=np.float32)
    for y0, y1 in stripe_ranges:
        edge_lo = np.clip((y_world - y0) * 1.5, 0.0, 1.0)
        edge_hi = np.clip((y1 - y_world) * 1.5, 0.0, 1.0)
        blue_stripe = np.maximum(blue_stripe, edge_lo * edge_hi)

    ventral_cut = 1.0 - np.clip(1.0 - np.abs(xx - 0.50) / 0.13, 0.0, 1.0)
    chip = np.clip((fbm_med * 0.50 + streaks * 0.50 - 0.54) * 2.9, 0.0, 0.58)
    blue_paint_mask = np.clip(blue_stripe * ventral_cut * (1.0 - chip * 0.44), 0.0, 1.0)

    # Rich weathered Episode III Separatist royal/cobalt-navy blue
    cis_blue = np.array([0.11, 0.17, 0.39], dtype=np.float32)[None, None, :]
    cis_blue_lit = np.array([0.17, 0.25, 0.49], dtype=np.float32)[None, None, :]
    blue_tex = cis_blue * (1.0 - fbm_big[..., None] * 0.45) + cis_blue_lit * (
        fbm_big[..., None] * 0.45
    )
    blue_tex *= 1.0 + pvar[..., None] * 0.55

    alb = alb * (1.0 - blue_paint_mask[..., None] * 0.90) + blue_tex * (
        blue_paint_mask[..., None] * 0.90
    )

    # --- CRISP WHITE-AND-BLUE HEXAGONAL CIS SEPARATIST EMBLEM (PORT & STARBOARD!) ---
    emblem_white = np.zeros((S, S), dtype=np.float32)
    emblem_blue = np.zeros((S, S), dtype=np.float32)
    v_emb = (35.0 + 148.0) / 290.0
    r_world_emb = 6.4
    du_emb = r_world_emb / 160.0
    dv_emb = r_world_emb / 290.0
    _paint_cis_hex_emblem(
        emblem_white, emblem_blue, xx, yy, 0.175, v_emb, du_emb, dv_emb, rot_rad=0.0
    )
    _paint_cis_hex_emblem(
        emblem_white, emblem_blue, xx, yy, 0.825, v_emb, du_emb, dv_emb, rot_rad=0.0
    )

    emb_wear = 1.0 - np.clip((fbm_med * 0.48 + streaks * 0.52 - 0.62) * 2.2, 0.0, 0.32)
    ew = emblem_white * emb_wear
    eb = emblem_blue * emb_wear
    cis_white_col = np.array([0.85, 0.88, 0.92], dtype=np.float32)[None, None, :]
    cis_deep_blue = np.array([0.09, 0.14, 0.34], dtype=np.float32)[None, None, :]
    alb = alb * (1.0 - eb[..., None] * 0.94) + cis_deep_blue * (eb[..., None] * 0.94)
    alb = alb * (1.0 - ew[..., None] * 0.94) + cis_white_col * (ew[..., None] * 0.94)

    # Fore-to-aft grime weathering streaks, dark waist crease & crisp subtle machined seams
    grime_m = np.clip((streaks * 0.62 + fbm_med * 0.38 - 0.50) * 2.1, 0.0, 1.0) * 0.38
    alb = alb * (1.0 - grime_m[..., None]) + grime_col * grime_m[..., None]
    alb = alb * (1.0 - waist_trench[..., None] * 0.68) + grime_col * (
        waist_trench[..., None] * 0.68
    )
    alb *= 1.0 - comb_seam[..., None] * 0.32
    alb += bevel[..., None] * 0.036
    alb *= 1.0 - rivet[..., None] * 0.12

    hmap = (
        pheight * 0.28
        - comb_seam * 0.56
        + bevel * 0.18
        - rivet * 0.20
        - waist_trench * 0.82
        + (fbm_fine - 0.5) * 0.10
    )
    nrm = _height_to_normal(hmap, strength=2.8)

    painted = np.clip(blue_paint_mask + ew + eb, 0.0, 1.0)
    ao = np.clip(
        1.0 - comb_seam * 0.34 - grime_m * 0.38 - waist_trench * 0.45, 0.34, 1.0
    )
    rough = np.clip(
        0.46
        + painted * 0.18
        + grime_m * 0.24
        + comb_seam * 0.12
        + (fbm_fine - 0.5) * 0.09,
        0.28,
        0.88,
    )
    metal = np.clip(
        0.58
        - painted * 0.40
        - grime_m * 0.26
        - comb_seam * 0.14
        + pvar * 0.18,
        0.10,
        0.80,
    )
    orm = np.stack([ao, rough, metal], axis=-1)

    p_alb = os.path.join(tex_dir, f"{prefix}_alb.jpg")
    p_nrm = os.path.join(tex_dir, f"{prefix}_nrm.jpg")
    p_orm = os.path.join(tex_dir, f"{prefix}_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 10, 242).astype(np.uint8), p_alb, quality)
    _save_jpg(nrm, p_nrm, quality)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), p_orm, max(78, quality - 2))
    return p_alb, p_nrm, p_orm


def gen_frigate_hull_atlas(tex_dir, prefix, size=2048, seed=2008, quality=83):
    """
    2K UV-mapped PBR Hull Atlas for the Episode III / Clone Wars CIS Heavy
    Munitions / Missile Frigate central carapace:
      - Weathered steel-grey / pale titanium CIS naval Aztek armor plating
      - Deep weathered Episode III royal-blue Separatist transverse hull bands
      - Crisp weathered white-and-blue hexagonal CIS roundel on port & starboard!
    """
    S = size
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    vv = 1.0 - yy
    y_world = -110.0 + vv * 160.0

    fbm_big = _fbm_tileable(S, 5, 5, seed=seed)
    fbm_med = _fbm_tileable(S, 16, 4, seed=seed + 31)
    fbm_fine = _fbm_tileable(S, 50, 3, seed=seed + 67)
    streaks = _aniso_streak_noise(S, period_x=76, period_y=4, seed=seed + 101)
    seam, bevel, pvar, pheight, rivet = _build_cis_aztek_grid(
        S, seed=seed + 23, row_range=(46, 144), col_range=(52, 164), hatch_prob=0.28
    )

    band_cycle = np.sin(y_world * 0.24 + 0.2)
    trans_band = np.clip(band_cycle * 1.6, -1.0, 1.0) * 0.36

    long_seam = (np.abs(np.sin(xx * math.tau * 14.0)) < 0.011).astype(np.float32)
    trans_seam = (np.abs(np.sin(vv * math.tau * 15.0)) < 0.010).astype(np.float32)
    comb_seam = np.clip(seam * 0.72 + long_seam * 0.45 + trans_seam * 0.50, 0.0, 1.0)

    base_steel = np.array([0.46, 0.50, 0.55], dtype=np.float32)[None, None, :]
    dark_steel = np.array([0.28, 0.31, 0.36], dtype=np.float32)[None, None, :]
    grime_col = np.array([0.12, 0.14, 0.17], dtype=np.float32)[None, None, :]

    alb = base_steel * (
        1.0
        + pvar[..., None] * 0.68
        + trans_band[..., None] * 0.20
        + (fbm_big[..., None] - 0.5) * 0.15
        + (fbm_fine[..., None] - 0.5) * 0.06
    )
    ventral_m = np.exp(-((xx - 0.50) ** 2) / 0.028)
    alb = alb * (1.0 - ventral_m[..., None] * 0.22) + dark_steel * (
        ventral_m[..., None] * 0.22
    )

    stripe_ranges = [
        ( 16.0,  34.0),
        (-22.0,   4.0),
        (-44.0, -32.0),
        (-68.0, -60.0),
    ]
    blue_stripe = np.zeros((S, S), dtype=np.float32)
    for y0, y1 in stripe_ranges:
        blue_stripe = np.maximum(
            blue_stripe,
            np.clip((y_world - y0) * 1.5, 0.0, 1.0)
            * np.clip((y1 - y_world) * 1.5, 0.0, 1.0),
        )
    ventral_cut = 1.0 - np.clip(1.0 - np.abs(xx - 0.50) / 0.14, 0.0, 1.0)
    chip = np.clip((fbm_med * 0.50 + streaks * 0.50 - 0.54) * 2.9, 0.0, 0.58)
    blue_paint = np.clip(blue_stripe * ventral_cut * (1.0 - chip * 0.44), 0.0, 1.0)

    cis_blue = np.array([0.11, 0.17, 0.39], dtype=np.float32)[None, None, :]
    cis_blue_lit = np.array([0.17, 0.25, 0.49], dtype=np.float32)[None, None, :]
    blue_tex = cis_blue * (1.0 - fbm_big[..., None] * 0.45) + cis_blue_lit * (
        fbm_big[..., None] * 0.45
    )
    blue_tex *= 1.0 + pvar[..., None] * 0.55
    alb = alb * (1.0 - blue_paint[..., None] * 0.90) + blue_tex * (
        blue_paint[..., None] * 0.90
    )

    # Crisp white-and-blue CIS hexagonal emblems on upper-lateral midship carapace!
    emblem_white = np.zeros((S, S), dtype=np.float32)
    emblem_blue = np.zeros((S, S), dtype=np.float32)
    v_emb = (-9.0 + 110.0) / 160.0
    r_emb = 6.2
    du_emb = r_emb / 162.0
    dv_emb = r_emb / 160.0
    _paint_cis_hex_emblem(
        emblem_white, emblem_blue, xx, yy, 0.165, v_emb, du_emb, dv_emb, rot_rad=0.0
    )
    _paint_cis_hex_emblem(
        emblem_white, emblem_blue, xx, yy, 0.835, v_emb, du_emb, dv_emb, rot_rad=0.0
    )
    emb_wear = 1.0 - np.clip((fbm_med * 0.48 + streaks * 0.52 - 0.62) * 2.2, 0.0, 0.32)
    ew = emblem_white * emb_wear
    eb = emblem_blue * emb_wear
    cis_white_col = np.array([0.85, 0.88, 0.92], dtype=np.float32)[None, None, :]
    cis_deep_blue = np.array([0.09, 0.14, 0.34], dtype=np.float32)[None, None, :]
    alb = alb * (1.0 - eb[..., None] * 0.94) + cis_deep_blue * (eb[..., None] * 0.94)
    alb = alb * (1.0 - ew[..., None] * 0.94) + cis_white_col * (ew[..., None] * 0.94)

    grime_m = np.clip((streaks * 0.60 + fbm_med * 0.40 - 0.50) * 2.0, 0.0, 1.0) * 0.38
    alb = alb * (1.0 - grime_m[..., None]) + grime_col * grime_m[..., None]
    alb *= 1.0 - comb_seam[..., None] * 0.32
    alb += bevel[..., None] * 0.036
    alb *= 1.0 - rivet[..., None] * 0.12

    hmap = (
        pheight * 0.28
        - comb_seam * 0.56
        + bevel * 0.18
        - rivet * 0.20
        + (fbm_fine - 0.5) * 0.10
    )
    nrm = _height_to_normal(hmap, strength=2.8)
    painted = np.clip(blue_paint + ew + eb, 0.0, 1.0)
    ao = np.clip(1.0 - comb_seam * 0.34 - grime_m * 0.36, 0.34, 1.0)
    rough = np.clip(
        0.46 + painted * 0.18 + grime_m * 0.24 + comb_seam * 0.12 + (fbm_fine - 0.5) * 0.09,
        0.28,
        0.88,
    )
    metal = np.clip(
        0.60 - painted * 0.40 - grime_m * 0.26 - comb_seam * 0.14 + pvar * 0.18,
        0.10,
        0.82,
    )
    orm = np.stack([ao, rough, metal], axis=-1)

    p_alb = os.path.join(tex_dir, f"{prefix}_alb.jpg")
    p_nrm = os.path.join(tex_dir, f"{prefix}_nrm.jpg")
    p_orm = os.path.join(tex_dir, f"{prefix}_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 10, 242).astype(np.uint8), p_alb, quality)
    _save_jpg(nrm, p_nrm, quality)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), p_orm, max(78, quality - 2))
    return p_alb, p_nrm, p_orm


def gen_cis_tile_armor_set(
    tex_dir,
    prefix,
    size=1024,
    base_rgb=(0.48, 0.52, 0.57),
    grime_rgb=(0.13, 0.15, 0.18),
    metallic_base=0.58,
    rough_base=0.46,
    seed=2010,
    blue_stripe_bands=False,
    quality=81,
):
    """Tileable weathered CIS steel-grey, dark gunmetal, or royal-blue trim PBR set."""
    S = size
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    fbm_big = _fbm_tileable(S, 5, 5, seed=seed)
    fbm_med = _fbm_tileable(S, 16, 4, seed=seed + 29)
    fbm_fine = _fbm_tileable(S, 44, 3, seed=seed + 61)
    streaks = _aniso_streak_noise(S, period_x=48, period_y=4, seed=seed + 97)
    seam, bevel, pvar, pheight, rivet = _build_cis_aztek_grid(
        S, seed=seed + 13, row_range=(42, 118), col_range=(48, 134), hatch_prob=0.28
    )

    base = np.array(base_rgb, dtype=np.float32)[None, None, :]
    grime = np.array(grime_rgb, dtype=np.float32)[None, None, :]
    alb = base * (
        1.0
        + pvar[..., None] * 0.68
        + (fbm_big[..., None] - 0.5) * 0.15
        + (fbm_fine[..., None] - 0.5) * 0.06
    )

    painted = np.zeros((S, S), dtype=np.float32)
    if blue_stripe_bands:
        b1 = np.clip((yy - 0.22) * 24.0, 0.0, 1.0) * np.clip((0.39 - yy) * 24.0, 0.0, 1.0)
        b2 = np.clip((yy - 0.48) * 24.0, 0.0, 1.0) * np.clip((0.58 - yy) * 24.0, 0.0, 1.0)
        chip = np.clip((fbm_med * 0.50 + streaks * 0.50 - 0.54) * 2.8, 0.0, 0.52)
        painted = np.clip(np.maximum(b1, b2) * (1.0 - chip * 0.44), 0.0, 1.0)
        cis_blue = np.array([0.12, 0.19, 0.42], dtype=np.float32)[None, None, :]
        alb = alb * (1.0 - painted[..., None] * 0.88) + cis_blue * (painted[..., None] * 0.88)

    grime_m = np.clip((streaks * 0.55 + fbm_med * 0.45 - 0.50) * 2.0, 0.0, 1.0) * 0.36
    alb = alb * (1.0 - grime_m[..., None]) + grime * grime_m[..., None]
    alb *= 1.0 - seam[..., None] * 0.32
    alb += bevel[..., None] * 0.036
    alb *= 1.0 - rivet[..., None] * 0.12

    hmap = pheight * 0.28 - seam * 0.58 + bevel * 0.18 - rivet * 0.20 + (fbm_fine - 0.5) * 0.10
    nrm = _height_to_normal(hmap, strength=2.8)
    ao = np.clip(1.0 - seam * 0.34 - grime_m * 0.34, 0.34, 1.0)
    rough = np.clip(
        rough_base + painted * 0.18 + grime_m * 0.22 + seam * 0.12 + (fbm_fine - 0.5) * 0.09,
        0.26,
        0.88,
    )
    metal = np.clip(
        metallic_base - painted * 0.36 - grime_m * 0.24 - seam * 0.14 + pvar * 0.18,
        0.10,
        0.84,
    )
    orm = np.stack([ao, rough, metal], axis=-1)

    p_alb = os.path.join(tex_dir, f"{prefix}_alb.jpg")
    p_nrm = os.path.join(tex_dir, f"{prefix}_nrm.jpg")
    p_orm = os.path.join(tex_dir, f"{prefix}_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 10, 240).astype(np.uint8), p_alb, quality)
    _save_jpg(nrm, p_nrm, quality)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), p_orm, max(76, quality - 2))
    return p_alb, p_nrm, p_orm


def gen_cis_emissive_set(tex_dir, prefix, kind, size=512, quality=84):
    """Dedicated restrained emissive textures for pinpoint windows, cyan ion cores, hangars & missile LEDs."""
    S = size
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    cx, cy = xx - 0.5, yy - 0.5
    rad = np.sqrt(cx * cx + cy * cy) * 2.0
    ang = np.arctan2(cy, cx)

    if kind == "cis_pinpoint_win":
        # High-contrast dark charcoal mullions with crisp tiny warm-white / pale-amber pinpoint deck lights!
        rng = np.random.default_rng(2005)
        emi = np.zeros((S, S, 3), dtype=np.float32)
        alb = np.full((S, S, 3), (0.025, 0.030, 0.042), dtype=np.float32)
        for ry in range(6, S - 10, 26):
            for rx in range(2, S - 10, 18):
                if rng.random() < 0.62:
                    bri = float(rng.uniform(0.55, 1.0))
                    pick = rng.random()
                    if pick < 0.64:
                        c = np.array([1.00, 0.96, 0.85], dtype=np.float32)
                    elif pick < 0.88:
                        c = np.array([1.00, 0.82, 0.50], dtype=np.float32)
                    else:
                        c = np.array([0.80, 0.94, 1.00], dtype=np.float32)
                    emi[ry : min(S, ry + 6), rx : min(S, rx + 7)] = c * bri
                    alb[ry : min(S, ry + 6), rx : min(S, rx + 7)] = c * 0.45
    elif kind == "cis_ion_cyan":
        # Authentic Ep III CIS luminous pale-cyan / ice-blue ion thruster bell core with turbine vanes!
        n = _fbm_tileable(S, 8, 4, seed=2055)
        vanes = (np.abs(np.sin(ang * 8.0)) < 0.08).astype(np.float32) * (rad > 0.22).astype(np.float32)
        rings = 0.88 + 0.12 * np.sin(rad * math.pi * 6.0)
        core = np.clip(1.22 - rad * 0.66 + (n - 0.5) * 0.10, 0.22, 1.0)
        g = np.clip(core * rings * (1.0 - vanes * 0.48), 0.14, 1.0)
        emi = np.stack(
            [
                np.clip(g * 0.06 + (g ** 5) * 0.44, 0, 1),
                np.clip(g * 0.68 + (g ** 3) * 0.26, 0, 1),
                np.clip(g * 1.24, 0, 1),
            ],
            axis=-1,
        )
        alb = emi * 0.68 + 0.05
    elif kind == "cis_hangar_cyan":
        # Atmospheric dark hangar interior with subtle glowing pale-cyan magnetic containment strip!
        n = _fbm_tileable(S, 10, 4, seed=2077)
        scan = 0.5 + 0.5 * np.sin(yy * math.tau * 26.0)
        edge_v = np.exp(-((np.minimum(yy, 1.0 - yy)) ** 2) / 0.014)
        edge_h = np.exp(-((np.minimum(xx, 1.0 - xx)) ** 2) / 0.014)
        field = np.clip(
            (0.22 + 0.48 * np.maximum(edge_v, edge_h)) * (0.70 + 0.30 * scan) * (0.85 + 0.15 * n),
            0.0,
            0.95,
        )
        emi = np.stack(
            [
                np.clip(field * 0.14, 0, 1),
                np.clip(field * 0.74, 0, 1),
                np.clip(field * 0.96, 0, 1),
            ],
            axis=-1,
        )
        alb = np.full((S, S, 3), (0.02, 0.04, 0.06), dtype=np.float32) + emi * 0.42
    elif kind == "cis_missile_led":
        # Crisp military red-amber armed status LED pips aligned cleanly along v=0 (box strip centerline!)
        dy0 = np.minimum(yy, 1.0 - yy)
        v_band = np.exp(-(dy0 * dy0) / 0.018)
        x_pips = (np.sin(xx * math.tau * 10.0) > 0.38).astype(np.float32)
        g = np.clip(v_band * x_pips, 0.0, 1.0)
        emi = np.stack(
            [
                np.clip(g * 1.00, 0, 1),
                np.clip(g * 0.26, 0, 1),
                np.clip(g * 0.03, 0, 1),
            ],
            axis=-1,
        )
        alb = np.full((S, S, 3), (0.07, 0.08, 0.10), dtype=np.float32) + emi * 0.60
    else:
        emi = np.full((S, S, 3), 0.5, dtype=np.float32)
        alb = emi

    p_alb = os.path.join(tex_dir, f"{prefix}_alb.jpg")
    p_emi = os.path.join(tex_dir, f"{prefix}_emi.jpg")
    _save_jpg(np.clip(alb * 255.0, 0, 255).astype(np.uint8), p_alb, quality)
    _save_jpg(np.clip(emi * 255.0, 0, 255).astype(np.uint8), p_emi, quality)
    return p_alb, p_emi


# ===========================================================================
# 2. Blender 5.3 PBR + glTF 2.0 ORM + Emissive Material Builder
# ===========================================================================

def _get_gltf_occlusion_group():
    name = "glTF Material Output"
    grp = bpy.data.node_groups.get(name)
    if grp is None:
        grp = bpy.data.node_groups.new(name, "ShaderNodeTree")
        grp.interface.new_socket(
            name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat"
        )
    return grp


def make_pbr_mat(
    name,
    alb_path,
    nrm_path=None,
    orm_path=None,
    emi_path=None,
    metallic=0.35,
    roughness=0.50,
    nrm_strength=1.12,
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
    img_alb = bpy.data.images.load(alb_path, check_existing=False)
    img_alb.pack()
    tex_alb.image = img_alb
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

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

    return mat


# ===========================================================================
# 3. High-Detail BMesh Geometry Primitives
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


def add_beveled_box(
    bm, uv_layer, size_xyz, xform, mat_idx=0, bevel_w=0.14, segs=1, uv_scale=0.04
):
    sx, sy, sz = size_xyz
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    local_pts = [
        (-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
        (-hx, -hy, hz),  (hx, -hy, hz),  (hx, hy, hz),  (-hx, hy, hz),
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
    side_mat_idx=None, bevel_w=0.12, segs=1, uv_scale=0.04,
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
    cap_bot=True, cap_top=True, u_rep=2.0, v_scale=0.05, flip_normals=False,
    planar_radial_uv=False,
):
    if xform is None:
        xform = Matrix.Identity(4)
    max_r = max(1e-4, max(r for (r, _) in profile_rz))
    rings = []
    v_acc = [0.0]
    for idx, (r, z) in enumerate(profile_rz):
        if idx > 0:
            pr, pz = profile_rz[idx - 1]
            v_acc.append(v_acc[-1] + math.hypot(r - pr, z - pz) * v_scale)
        ring = []
        for s in range(segs):
            a = math.tau * s / segs
            p = xform @ Vector((r * math.cos(a), r * math.sin(a), z))
            ring.append(bm.verts.new(p))
        rings.append(ring)

    faces = []
    for ri in range(len(rings) - 1):
        r0, r1 = rings[ri], rings[ri + 1]
        rad0, rad1 = profile_rz[ri][0], profile_rz[ri + 1][0]
        v0, v1 = v_acc[ri], v_acc[ri + 1]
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
                k0 = 0.48 * (rad0 / max_r)
                k1 = 0.48 * (rad1 / max_r)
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

    if cap_bot and profile_rz[0][0] > 1e-4:
        c_v = bm.verts.new(xform @ Vector((0.0, 0.0, profile_rz[0][1])))
        r0 = rings[0]
        k0 = 0.48 * (profile_rz[0][0] / max_r)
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

    if cap_top and profile_rz[-1][0] > 1e-4:
        c_v = bm.verts.new(xform @ Vector((0.0, 0.0, profile_rz[-1][1])))
        r_top = rings[-1]
        k1 = 0.48 * (profile_rz[-1][0] / max_r)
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


def add_sculpted_shell(
    bm, uv_layer, pos_fn, u_segs=52, v_segs=52, mat_idx=0, xform=None,
    u_rep=1.0, v_rep=1.0, cap_start=True, cap_end=True, mat_fn=None,
    flip_winding=False,
):
    if xform is None:
        xform = Matrix.Identity(4)

    rings = []
    v_start = 1 if cap_start else 0
    v_end = v_segs - 1 if cap_end else v_segs
    for iv in range(v_start, v_end + 1):
        tv = iv / float(v_segs)
        ring = []
        for iu in range(u_segs):
            theta = math.tau * iu / u_segs
            p = xform @ Vector(pos_fn(tv, theta))
            ring.append(bm.verts.new(p))
        rings.append((tv, ring))

    faces = []
    for ri in range(len(rings) - 1):
        tv0, r0 = rings[ri]
        tv1, r1 = rings[ri + 1]
        v0, v1 = tv0 * v_rep, tv1 * v_rep
        tm = 0.5 * (tv0 + tv1)
        for iu in range(u_segs):
            iu1 = (iu + 1) % u_segs
            u0 = u_rep * (iu / u_segs)
            u1 = u_rep * ((iu + 1) / u_segs)
            th_m = math.tau * (iu + 0.5) / u_segs
            quad = (
                (r0[iu], r0[iu1], r1[iu1], r1[iu])
                if not flip_winding
                else (r0[iu1], r0[iu], r1[iu], r1[iu1])
            )
            uvs = (
                ((u0, v0), (u1, v0), (u1, v1), (u0, v1))
                if not flip_winding
                else ((u1, v0), (u0, v0), (u0, v1), (u1, v1))
            )
            try:
                f = bm.faces.new(quad)
            except ValueError:
                continue
            f.material_index = mat_fn(tm, th_m) if mat_fn is not None else mat_idx
            f.smooth = True
            for lp, uv_val in zip(f.loops, uvs):
                lp[uv_layer].uv = uv_val
            faces.append(f)

    if cap_start and len(rings) > 0:
        p_pole = xform @ Vector(pos_fn(0.0, 0.0))
        v_pole = bm.verts.new(p_pole)
        tv0, r0 = rings[0]
        for iu in range(u_segs):
            iu1 = (iu + 1) % u_segs
            tri = (v_pole, r0[iu1], r0[iu]) if not flip_winding else (v_pole, r0[iu], r0[iu1])
            try:
                f = bm.faces.new(tri)
                f.material_index = mat_fn(0.0, math.tau * iu / u_segs) if mat_fn else mat_idx
                f.smooth = True
                for lp in f.loops:
                    lp[uv_layer].uv = (0.5, 0.0)
                faces.append(f)
            except ValueError:
                pass

    if cap_end and len(rings) > 0:
        p_pole = xform @ Vector(pos_fn(1.0, 0.0))
        v_pole = bm.verts.new(p_pole)
        tv1, r1 = rings[-1]
        for iu in range(u_segs):
            iu1 = (iu + 1) % u_segs
            tri = (v_pole, r1[iu], r1[iu1]) if not flip_winding else (v_pole, r1[iu1], r1[iu])
            try:
                f = bm.faces.new(tri)
                f.material_index = mat_fn(1.0, math.tau * iu / u_segs) if mat_fn else mat_idx
                f.smooth = True
                for lp in f.loops:
                    lp[uv_layer].uv = (0.5, v_rep)
                faces.append(f)
            except ValueError:
                pass

    return faces


def add_tube_sweep(
    bm, uv_layer, points, radii, segs=16, mat_idx=0, xform=None,
    cap_start=True, cap_end=True, u_rep=1.0, v_scale=0.08,
    aspect_nb=(1.0, 1.0),
):
    if xform is None:
        xform = Matrix.Identity(4)
    pts = [Vector(p) for p in points]
    n = len(pts)
    assert n >= 2
    rads = [float(radii)] * n if isinstance(radii, (int, float)) else [float(r) for r in radii]

    tangents = []
    for i in range(n):
        if i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        t = Vector((0, 0, 1)) if t.length < 1e-6 else t.normalized()
        tangents.append(t)

    up_ref = Vector((0, 0, 1)) if abs(tangents[0].z) < 0.92 else Vector((1, 0, 0))
    normal = tangents[0].cross(up_ref).normalized()
    binorm = tangents[0].cross(normal).normalized()
    an, ab = aspect_nb

    rings = []
    v_acc = [0.0]
    for i in range(n):
        if i > 0:
            v_acc.append(v_acc[-1] + (pts[i] - pts[i - 1]).length * v_scale)
            t_prev, t_cur = tangents[i - 1], tangents[i]
            rot_ax = t_prev.cross(t_cur)
            if rot_ax.length > 1e-6:
                ang = math.acos(max(-1.0, min(1.0, t_prev.dot(t_cur))))
                q = Matrix.Rotation(ang, 3, rot_ax.normalized())
                normal = (q @ normal).normalized()
            normal = (normal - tangents[i] * normal.dot(tangents[i])).normalized()
            binorm = tangents[i].cross(normal).normalized()

        ring = []
        for s in range(segs):
            a = math.tau * s / segs
            offset = (normal * (math.cos(a) * an) + binorm * (math.sin(a) * ab)) * rads[i]
            ring.append(bm.verts.new(xform @ (pts[i] + offset)))
        rings.append(ring)

    faces = []
    for ri in range(n - 1):
        r0, r1 = rings[ri], rings[ri + 1]
        v0, v1 = v_acc[ri], v_acc[ri + 1]
        for s in range(segs):
            s1 = (s + 1) % segs
            u0 = u_rep * (s / segs)
            u1 = u_rep * ((s + 1) / segs)
            try:
                f = bm.faces.new((r0[s], r0[s1], r1[s1], r1[s]))
            except ValueError:
                continue
            f.material_index = mat_idx
            f.smooth = True
            for lp, uv_val in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                lp[uv_layer].uv = uv_val
            faces.append(f)

    if cap_start and rads[0] > 1e-4:
        c0 = bm.verts.new(xform @ pts[0])
        for s in range(segs):
            s1 = (s + 1) % segs
            try:
                f = bm.faces.new((c0, rings[0][s1], rings[0][s]))
                f.material_index = mat_idx
                f.smooth = True
                for lp in f.loops:
                    lp[uv_layer].uv = (0.5, 0.5)
                faces.append(f)
            except ValueError:
                pass
    if cap_end and rads[-1] > 1e-4:
        c1 = bm.verts.new(xform @ pts[-1])
        for s in range(segs):
            s1 = (s + 1) % segs
            try:
                f = bm.faces.new((c1, rings[-1][s], rings[-1][s1]))
                f.material_index = mat_idx
                f.smooth = True
                for lp in f.loops:
                    lp[uv_layer].uv = (0.5, 0.5)
                faces.append(f)
            except ValueError:
                pass
    return faces


def add_cis_ion_bell(bm, uv, ex, ey, ez, radius, length, mat_gun, mat_steel, mat_ion, segs=32):
    """
    Recessed armored Episode III CIS pale-cyan ion thruster bell with collar ribs,
    radial nozzle fins, and blazing planar-UV convex pale-cyan/ice-blue plasma core!
    """
    xf_e = Matrix.Translation((ex, ey, ez)) @ Matrix.Rotation(math.radians(90.0), 4, "X")
    # Heavy beveled dark-gunmetal shroud bell
    bell_prof = [
        (radius * 1.15, -2.4),
        (radius * 1.10,  0.0),
        (radius * 1.03,  length * 0.62),
        (radius * 0.95,  length),
        (radius * 0.85,  length),
        (radius * 0.80,  length * 0.60),
    ]
    add_lathe(
        bm, uv, bell_prof, segs=segs, mat_idx=mat_gun, xform=xf_e,
        cap_bot=False, cap_top=False, u_rep=3.0, v_scale=0.10,
    )
    # Armored titanium collar rings wrapping the nozzle exterior
    for rz_frac in (0.28, 0.66):
        rz = length * rz_frac
        add_lathe(
            bm, uv,
            [(radius * 1.05, rz - 0.55), (radius * 1.14, rz), (radius * 1.05, rz + 0.55)],
            segs=segs, mat_idx=mat_steel, xform=xf_e, cap_bot=False, cap_top=False,
        )
    # 6 outer thrust-vectoring actuator struts around bell exterior
    for vk in range(6):
        va = math.tau * vk / 6.0
        add_beveled_box(
            bm, uv, (radius * 0.14, radius * 0.18, length * 0.72),
            xf_e @ Matrix.Rotation(va, 4, "Z") @ Matrix.Translation((radius * 1.07, 0.0, length * 0.45)),
            mat_steel, 0.08, 1, 0.08,
        )
    # Blazing convex pale-cyan / ice-blue CIS ion core with planar radial UVs so 100% of aperture glows!
    ion_prof = [
        (radius * 0.84, length * 0.62),
        (radius * 0.78, length * 0.78),
        (radius * 0.54, length * 0.88),
        (radius * 0.24, length * 0.93),
    ]
    add_lathe(
        bm, uv, ion_prof, segs=segs, mat_idx=mat_ion, xform=xf_e,
        cap_bot=False, cap_top=True, planar_radial_uv=True,
    )


def add_needle_mast(bm, uv, x, y, z_base, height, r_base, mat_steel, mat_gun, crossbar=False):
    """Delicate Episode III Invisible Hand vertical dorsal comms needle antenna mast."""
    xf = Matrix.Translation((x, y, z_base))
    # Stepped cylindrical dark base collar seated cleanly into hull
    add_lathe(
        bm, uv,
        [
            (r_base * 2.2, -1.8),
            (r_base * 1.9,  0.7),
            (r_base * 1.4,  1.8),
            (r_base * 1.0,  2.5),
        ],
        segs=10, mat_idx=mat_gun, xform=xf, cap_bot=False, cap_top=False,
    )
    # Slender tapered brushed titanium-steel needle spire (catches starlight cleanly against dark space!)
    add_lathe(
        bm, uv,
        [
            (r_base * 1.00, 2.0),
            (r_base * 0.68, height * 0.44),
            (r_base * 0.42, height * 0.78),
            (max(0.14, r_base * 0.24), height),
        ],
        segs=10, mat_idx=mat_steel, xform=xf, cap_bot=False, cap_top=True,
    )
    if crossbar and height >= 14.0:
        for zf, cw in ((0.44, r_base * 6.5), (0.72, r_base * 4.2)):
            add_beveled_box(
                bm, uv, (cw, r_base * 0.78, r_base * 0.70),
                Matrix.Translation((x, y, z_base + height * zf)),
                mat_steel, 0.0, 1, 0.14,
            )


def add_cis_dual_turbolaser(bm, uv, xform, scale, mat_steel, mat_gun, elev_deg=6.0):
    """Sleek armored CIS dual-barrel heavy turbolaser turret barbette."""
    s = scale
    add_lathe(
        bm, uv,
        [
            (s * 1.48, -s * 0.55),
            (s * 1.40,  s * 0.10),
            (s * 1.20,  s * 0.42),
            (s * 1.06,  s * 0.55),
        ],
        segs=20, mat_idx=mat_gun, xform=xform, cap_bot=False, cap_top=True,
    )
    bot_p = [(-s * 1.04, -s * 1.28), (s * 1.04, -s * 1.28), (s * 0.86, s * 1.16), (-s * 0.86, s * 1.16)]
    top_p = [(-s * 0.74, -s * 0.94), (s * 0.74, -s * 0.94), (s * 0.56, s * 0.84), (-s * 0.56, s * 0.84)]
    add_tapered_prism(
        bm, uv, bot_p, top_p, s * 0.45, s * 1.48, xform,
        mat_idx=mat_steel, side_mat_idx=mat_steel, bevel_w=s * 0.12, segs=1, uv_scale=0.08,
    )
    add_beveled_box(
        bm, uv, (s * 0.80, s * 0.86, s * 0.38),
        xform @ Matrix.Translation((0.0, -s * 0.12, s * 1.62)),
        mat_gun, s * 0.06, 1, 0.12,
    )
    xf_elev = xform @ Matrix.Translation((0.0, s * 0.72, s * 0.96)) @ Matrix.Rotation(
        math.radians(elev_deg), 4, "X"
    )
    for sx in (-s * 0.36, s * 0.36):
        xf_b = (
            xf_elev
            @ Matrix.Translation((sx, 0.0, 0.0))
            @ Matrix.Rotation(math.radians(-90.0), 4, "X")
        )
        add_lathe(
            bm, uv,
            [
                (s * 0.25,  0.0),
                (s * 0.24,  s * 0.78),
                (s * 0.16,  s * 0.88),
                (s * 0.12,  s * 3.15),
                (s * 0.16,  s * 3.28),
                (s * 0.11,  s * 3.60),
            ],
            segs=12, mat_idx=mat_gun, xform=xf_b, cap_bot=False, cap_top=True,
        )


def finalize_mesh_obj(name, bm, mats, split_angle_deg=38.0, location=(0.0, 0.0, 0.0)):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for m in mats:
        mesh.materials.append(m)
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(location)
    bpy.context.collection.objects.link(obj)
    if split_angle_deg > 0.0:
        mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        mod.use_edge_angle = True
        mod.split_angle = math.radians(split_angle_deg)
        mod.use_edge_sharp = True
    return obj


def export_glb_and_inspect(objs, out_glb, jpeg_quality=83):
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
        magic, ver, length = struct.unpack("<4sII", f.read(12))
        jlen, jtype = struct.unpack("<II", f.read(8))
        gltf = json.loads(f.read(jlen).decode("utf-8"))

    accessors = gltf.get("accessors", [])
    meshes = gltf.get("meshes", [])
    nodes = gltf.get("nodes", [])
    images = gltf.get("images", [])
    total_tris = 0
    gmin = [1e9, 1e9, 1e9]
    gmax = [-1e9, -1e9, -1e9]

    mesh_bounds = {}
    for mi, m in enumerate(meshes):
        mmin = [1e9, 1e9, 1e9]
        mmax = [-1e9, -1e9, -1e9]
        for prim in m.get("primitives", []):
            if "indices" in prim:
                total_tris += accessors[prim["indices"]]["count"] // 3
            else:
                total_tris += accessors[prim["attributes"]["POSITION"]]["count"] // 3
            pa = accessors[prim["attributes"]["POSITION"]]
            pmin = pa.get("min", [0, 0, 0])
            pmax = pa.get("max", [0, 0, 0])
            for k in range(3):
                mmin[k] = min(mmin[k], pmin[k])
                mmax[k] = max(mmax[k], pmax[k])
        mesh_bounds[mi] = (mmin, mmax)

    node_names = []
    for nd in nodes:
        if "name" in nd:
            node_names.append(nd["name"])
        if "mesh" in nd:
            tr = nd.get("translation", [0.0, 0.0, 0.0])
            mmin, mmax = mesh_bounds[nd["mesh"]]
            for k in range(3):
                gmin[k] = min(gmin[k], mmin[k] + tr[k])
                gmax[k] = max(gmax[k], mmax[k] + tr[k])

    size_mb = os.path.getsize(out_glb) / (1024.0 * 1024.0)
    stats = {
        "path": out_glb,
        "file": os.path.basename(out_glb),
        "meshes": len(meshes),
        "nodes": node_names,
        "tris": total_tris,
        "images": len(images),
        "size_mb": round(size_mb, 2),
        "bbox_min": [round(v, 3) for v in gmin],
        "bbox_max": [round(v, 3) for v in gmax],
        "bbox_size": [round(gmax[k] - gmin[k], 3) for k in range(3)],
    }
    print(
        f"EXPORTED {stats['file']}: tris={stats['tris']:,}, meshes={stats['meshes']}, "
        f"imgs={stats['images']}, size={stats['size_mb']:.2f} MB, "
        f"nodes={stats['nodes']}, bbox_size={stats['bbox_size']}, "
        f"glTF_Z=[{stats['bbox_min'][2]:.1f}..{stats['bbox_max'][2]:.1f}]"
    )
    return stats


# ===========================================================================
# 4. SHIP 1: Episode III Providence-class Carrier/Destroyer (Invisible Hand)
#    Output: assets/env/providence_aaa.glb (32k-42k tris, <= 4.5 MB, ~340m)
#    EXACT 4 Mesh Objects:
#      1. Providence_Hull
#      2. Sub_SensorSpire
#      3. Sub_ShieldGen
#      4. Sub_Broadside
# ===========================================================================

def _prov_hull_profile_y(y):
    """
    Smooth piecewise-cubic hull cross-section metrics along Blender Y (-148..+142).
    Sculpted 1:1 against the Episode III Invisible Hand reference photo:
    sleek curved dorsal swoop down toward the narrow extended downward-hooked prow beak,
    subtle rounded forward ventral belly swell, and broad cylindrical midship hull!
    """
    pts = [
        (-148.0, 17.5, 14.5, -10.5),
        (-125.0, 23.8, 19.0, -12.6),
        ( -95.0, 27.0, 21.2, -13.8),
        ( -60.0, 28.4, 22.5, -14.8),
        ( -20.0, 29.4, 23.2, -15.8),
        (  25.0, 29.8, 23.5, -16.8),
        (  56.0, 28.2, 22.4, -18.2),  # Subtle rounded forward belly swell!
        (  82.0, 23.6, 19.2, -15.6),  # Graceful sweeping bow taper begins cleanly here!
        ( 106.0, 16.4, 14.2, -11.4),
        ( 126.0,  9.2,  9.2,  -7.4),
        ( 142.0,  3.8,  5.4,  -4.4),  # Sleek prow neck flowing into downward-hooked beak!
    ]
    if y <= pts[0][0]:
        return pts[0][1], pts[0][2], pts[0][3]
    if y >= pts[-1][0]:
        return pts[-1][1], pts[-1][2], pts[-1][3]
    for i in range(len(pts) - 1):
        y0, x0, t0, b0 = pts[i]
        y1, x1, t1, b1 = pts[i + 1]
        if y0 <= y <= y1:
            u = (y - y0) / max(1e-6, (y1 - y0))
            s = u * u * (3.0 - 2.0 * u)
            return x0 + (x1 - x0) * s, t0 + (t1 - t0) * s, b0 + (b1 - b0) * s
    return pts[-1][1], pts[-1][2], pts[-1][3]


def build_providence(repo_root, tmp_dir):
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_providence")
    os.makedirs(tex_dir, exist_ok=True)

    h_alb, h_nrm, h_orm = gen_providence_hull_atlas(tex_dir, "prov_hull", size=2048, seed=2005, quality=82)
    s_alb, s_nrm, s_orm = gen_cis_tile_armor_set(
        tex_dir, "prov_steel", size=1024,
        base_rgb=(0.49, 0.53, 0.58), grime_rgb=(0.14, 0.16, 0.19),
        metallic_base=0.58, rough_base=0.45, seed=2011, blue_stripe_bands=False, quality=81,
    )
    p_alb, p_nrm, p_orm = gen_cis_tile_armor_set(
        tex_dir, "prov_pod_blue", size=1024,
        base_rgb=(0.47, 0.51, 0.56), grime_rgb=(0.13, 0.15, 0.18),
        metallic_base=0.56, rough_base=0.46, seed=2019, blue_stripe_bands=True, quality=81,
    )
    g_alb, g_nrm, g_orm = gen_cis_tile_armor_set(
        tex_dir, "prov_gunmetal", size=1024,
        base_rgb=(0.17, 0.19, 0.23), grime_rgb=(0.07, 0.08, 0.10),
        metallic_base=0.72, rough_base=0.42, seed=2027, blue_stripe_bands=False, quality=80,
    )
    w_alb, w_emi = gen_cis_emissive_set(tex_dir, "prov_win", "cis_pinpoint_win", size=512, quality=84)
    i_alb, i_emi = gen_cis_emissive_set(tex_dir, "prov_ion", "cis_ion_cyan", size=512, quality=84)
    f_alb, f_emi = gen_cis_emissive_set(tex_dir, "prov_hangar", "cis_hangar_cyan", size=512, quality=82)

    MAT_HULL, MAT_STEEL, MAT_POD, MAT_GUN, MAT_WIN, MAT_ION, MAT_HANGAR = 0, 1, 2, 3, 4, 5, 6
    mats = [
        make_pbr_mat("Mat_Prov_HullAtlas", h_alb, h_nrm, h_orm, nrm_strength=1.12),
        make_pbr_mat("Mat_Prov_SteelTrim", s_alb, s_nrm, s_orm, nrm_strength=1.12),
        make_pbr_mat("Mat_Prov_AftPod", p_alb, p_nrm, p_orm, nrm_strength=1.12),
        make_pbr_mat("Mat_Prov_Gunmetal", g_alb, g_nrm, g_orm, nrm_strength=1.20),
        make_pbr_mat("Mat_Prov_WinPinpoint", w_alb, emi_path=w_emi, metallic=0.10, roughness=0.22, emi_str=3.8),
        make_pbr_mat("Mat_Prov_IonCyan", i_alb, emi_path=i_emi, metallic=0.05, roughness=0.15, emi_str=5.6),
        make_pbr_mat("Mat_Prov_HangarCyan", f_alb, emi_path=f_emi, metallic=0.05, roughness=0.20, emi_str=1.35),
    ]

    # =======================================================================
    # OBJECT 1: Providence_Hull
    # =======================================================================
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # 1A. Main Sleek Curved Organic-Industrial Fuselage Shell (Y = -148 .. +142m)
    def prov_fuselage_fn(tv, theta):
        y = -148.0 + tv * 290.0
        hx, zt, zb = _prov_hull_profile_y(y)
        zc = 0.5 * (zt + zb)
        hz = 0.5 * (zt - zb)

        st = math.sin(theta)
        ct = math.cos(theta)
        sgn_s = 1.0 if st >= 0.0 else -1.0
        sgn_c = 1.0 if ct >= 0.0 else -1.0
        rx = sgn_s * (abs(st) ** 0.88) * hx
        rz = sgn_c * (abs(ct) ** 0.90) * hz

        if ct > 0.82:
            flat_k = (ct - 0.82) / 0.18
            rz -= flat_k * flat_k * 1.15 * (hx / 29.5)

        waist_f = math.exp(-((ct + 0.15) ** 2) / 0.012) * (abs(st) ** 2.0)
        y_fade = max(0.0, min(1.0, (y + 125.0) / 30.0)) * max(0.0, min(1.0, (120.0 - y) / 28.0))
        rx *= 1.0 - 0.088 * waist_f * y_fade

        chine_f = math.exp(-((ct + 0.52) ** 2) / 0.015) * (abs(st) ** 1.5)
        rx *= 1.0 - 0.028 * chine_f * y_fade

        return (rx, y, zc + rz)

    add_sculpted_shell(
        bm, uv, prov_fuselage_fn, u_segs=56, v_segs=64, mat_idx=MAT_HULL,
        u_rep=1.0, v_rep=1.0, cap_start=True, cap_end=True, flip_winding=True,
    )

    # 1B. Iconic Extended Downward-Hooked Episode III Prow Beak & Ventral Chin Keel Blade!
    #     Long graceful predatory swoop from Y=+126m cleanly out to Y=+174m with unmistakable
    #     squared-off downward-pointing prow hook & slender ventral chin spur beneath!
    beak_stations = [
        # (y, half_x_top, half_x_bot, z_top, z_bot)
        (126.0, 7.6, 6.2,  9.2, -6.8),
        (136.0, 4.8, 3.8,  6.4, -4.8),
        (146.0, 2.8, 2.2,  3.8, -3.2),
        (156.0, 2.0, 1.6,  1.8, -2.6),
        (165.0, 1.6, 1.3,  0.6, -3.2),
        (171.5, 1.3, 1.1, -0.4, -6.8),  # Dramatic downward-hooked prow beak drop!
        (174.0, 1.0, 0.8, -1.2, -9.2),  # Iconic sharp vertical beak nose tip!
    ]
    beak_rings = []
    for y_s, xt, xb, zt, zb in beak_stations:
        xm = 0.5 * (xt + xb) * 1.12
        zm = 0.5 * (zt + zb)
        pts_10 = [
            ( 0.0,        y_s, zt),
            ( xt * 0.72,  y_s, zt - 0.30),
            ( xm,         y_s, zm + (zt - zb) * 0.16),
            ( xm * 0.92,  y_s, zm - (zt - zb) * 0.20),
            ( xb * 0.68,  y_s, zb + 0.28),
            ( 0.0,        y_s, zb),
            (-xb * 0.68,  y_s, zb + 0.28),
            (-xm * 0.92,  y_s, zm - (zt - zb) * 0.20),
            (-xm,         y_s, zm + (zt - zb) * 0.16),
            (-xt * 0.72,  y_s, zt - 0.30),
        ]
        beak_rings.append([bm.verts.new(Vector(p)) for p in pts_10])
    n_bp = len(beak_rings[0])
    for ri in range(len(beak_rings) - 1):
        r0, r1 = beak_rings[ri], beak_rings[ri + 1]
        for s in range(n_bp):
            s1 = (s + 1) % n_bp
            f = bm.faces.new((r0[s1], r0[s], r1[s], r1[s1]))
            f.material_index = MAT_STEEL
            f.smooth = True
            for lp in f.loops:
                co = lp.vert.co
                lp[uv].uv = (co.y * 0.032, co.z * 0.045)
    f_tip = bm.faces.new(list(reversed(beak_rings[-1])))
    f_tip.material_index = MAT_STEEL
    f_tip.smooth = False
    for lp in f_tip.loops:
        lp[uv].uv = (lp.vert.co.x * 0.08, lp.vert.co.z * 0.08)

    # Dorsal prow centerline armored ridge rib + recessed dark ventral beak throat + chin fin!
    add_beveled_box(
        bm, uv, (1.5, 28.0, 1.4),
        Matrix.Translation((0.0, 152.0, 2.2)) @ Matrix.Rotation(math.radians(-11.0), 4, "X"),
        MAT_GUN, 0.12, 1, 0.08,
    )
    add_beveled_box(
        bm, uv, (2.2, 22.0, 2.2),
        Matrix.Translation((0.0, 154.0, -4.8)) @ Matrix.Rotation(math.radians(-5.0), 4, "X"),
        MAT_GUN, 0.12, 1, 0.08,
    )
    chin_bot = [(-0.70, 142.0), (0.70, 142.0), (0.50, 160.0), (-0.50, 160.0)]
    chin_top = [(-0.42, 151.0), (0.42, 151.0), (0.32, 162.5), (-0.32, 162.5)]
    add_tapered_prism(
        bm, uv, chin_bot, chin_top, -5.0, -12.6, Matrix.Identity(4),
        MAT_STEEL, MAT_STEEL, bevel_w=0.14, segs=1, uv_scale=0.06,
    )

    # 1C. Iconic Sculpted Twin Rounded Aft Engine Flank Pods (Port & Starboard!)
    for sx in (-1.0, 1.0):
        def outer_pod_fn(tv, theta, side=sx):
            y = -152.0 + tv * 94.0
            if tv < 0.16:
                env = 0.74 + 0.26 * math.sin((tv / 0.16) * math.pi * 0.5)
            else:
                u_f = (tv - 0.16) / 0.84
                env = max(0.0, math.cos(u_f * math.pi * 0.5)) ** 0.70
            rx_pod = 16.0 * env
            rz_pod = 14.4 * env
            st = math.sin(theta)
            ct = math.cos(theta)
            ox = side * (23.4 + 0.8 * env) + (1.0 if st >= 0 else -1.0) * (abs(st) ** 0.90) * rx_pod
            oz = -2.2 + (1.0 if ct >= 0 else -1.0) * (abs(ct) ** 0.92) * rz_pod
            if side * st > 0.74:
                oz_n = math.exp(-(ct * ct) / 0.04)
                ox -= side * 1.15 * oz_n * env
            return (ox, y, oz)

        add_sculpted_shell(
            bm, uv, outer_pod_fn, u_segs=34, v_segs=28, mat_idx=MAT_STEEL,
            u_rep=1.0, v_rep=1.0, cap_start=True, cap_end=True, flip_winding=True,
        )

        def upper_pod_fn(tv, theta, side=sx):
            y = -148.0 + tv * 88.0
            if tv < 0.18:
                env = 0.70 + 0.30 * math.sin((tv / 0.18) * math.pi * 0.5)
            else:
                u_f = (tv - 0.18) / 0.82
                env = max(0.0, math.cos(u_f * math.pi * 0.5)) ** 0.76
            rx_p = 13.8 * env
            rz_p = 9.6 * env
            ox = side * (17.8 + 1.5 * env) + math.sin(theta) * rx_p
            oz = 11.2 + 2.2 * env + math.cos(theta) * rz_p
            return (ox, y, oz)

        add_sculpted_shell(
            bm, uv, upper_pod_fn, u_segs=30, v_segs=24, mat_idx=MAT_POD,
            u_rep=1.0, v_rep=1.0, cap_start=True, cap_end=True, flip_winding=True,
        )

        # Layered outboard armored bumper rails, intake louver slats & aft fairing collars!
        add_beveled_box(
            bm, uv, (3.2, 48.0, 4.6),
            Matrix.Translation((sx * 38.2, -112.0, -2.0)),
            MAT_GUN, 0.30, 1, 0.05,
        )
        add_beveled_box(
            bm, uv, (2.6, 54.0, 2.2),
            Matrix.Translation((sx * 37.2, -112.0,  1.2)),
            MAT_STEEL, 0.24, 1, 0.05,
        )
        add_beveled_box(
            bm, uv, (2.6, 54.0, 2.2),
            Matrix.Translation((sx * 37.2, -112.0, -5.2)),
            MAT_STEEL, 0.24, 1, 0.05,
        )
        for ly_r in (-134.0, -122.0, -110.0, -98.0, -86.0):
            add_beveled_box(
                bm, uv, (3.6, 2.2, 5.2),
                Matrix.Translation((sx * 38.4, ly_r, -2.0)),
                MAT_STEEL, 0.14, 1, 0.08,
            )

    # 1D. Clustered 6 Glowing Pale-Cyan / Ice-Blue Stern Ion Thruster Bells!
    add_beveled_box(
        bm, uv, (46.0, 10.0, 24.0),
        Matrix.Translation((0.0, -148.5, 0.5)),
        MAT_GUN, 0.65, 1, 0.04,
    )
    add_cis_ion_bell(bm, uv, -24.2, -151.0, -1.8, 9.6, 11.5, MAT_GUN, MAT_STEEL, MAT_ION, segs=32)
    add_cis_ion_bell(bm, uv,  24.2, -151.0, -1.8, 9.6, 11.5, MAT_GUN, MAT_STEEL, MAT_ION, segs=32)
    add_cis_ion_bell(bm, uv, -16.4, -148.0, 11.0, 5.8,  9.5, MAT_GUN, MAT_STEEL, MAT_ION, segs=24)
    add_cis_ion_bell(bm, uv,  16.4, -148.0, 11.0, 5.8,  9.5, MAT_GUN, MAT_STEEL, MAT_ION, segs=24)
    add_cis_ion_bell(bm, uv,   0.0, -152.5,  6.2, 6.8, 10.8, MAT_GUN, MAT_STEEL, MAT_ION, segs=28)
    add_cis_ion_bell(bm, uv,   0.0, -152.5, -6.2, 6.8, 10.8, MAT_GUN, MAT_STEEL, MAT_ION, segs=28)

    # 1E. Iconic Elongated Mid-Forward Teardrop Flank Blister, Cleanly Recessed Side Hangars,
    #     Broadside Gun Casemates, and Razor-Crisp Lower-Flank Pinpoint Window Ribbon!
    for sx in (-1.0, 1.0):
        def flank_blister_fn(tv, theta, side=sx):
            y = 14.0 + tv * 52.0
            env = max(0.0, math.sin(tv * math.pi)) ** 0.62
            hx_h, _, _ = _prov_hull_profile_y(y)
            ox = side * (hx_h - 1.2) + side * (0.45 + 0.55 * math.sin(theta) * side) * 5.2 * env
            oz = -3.8 + math.cos(theta) * 4.4 * env
            return (ox, y, oz)

        add_sculpted_shell(
            bm, uv, flank_blister_fn, u_segs=22, v_segs=20, mat_idx=MAT_STEEL,
            u_rep=1.0, v_rep=1.0, cap_start=True, cap_end=True, flip_winding=(sx > 0),
        )

        # Recessed dark armored midship broadside trench backing
        add_beveled_box(
            bm, uv, (3.4, 68.0, 5.2),
            Matrix.Translation((sx * 26.8, -21.0, -3.2)),
            MAT_GUN, 0.24, 1, 0.04,
        )
        # 2 Cleanly Recessed Midship Side Hangar Bays with framed armored doors & faint cyan containment strip!
        for hy in (-16.0, -42.0):
            hx_hy, _, _ = _prov_hull_profile_y(hy)
            bx = sx * (hx_hy - 0.5)
            # Clean projecting armored bay surround box hugging curved flank (zero clipping!)
            add_beveled_box(
                bm, uv, (3.2, 16.4, 6.2),
                Matrix.Translation((bx - sx * 0.8, hy, -3.0)),
                MAT_GUN, 0.18, 1, 0.06,
            )
            add_beveled_box(
                bm, uv, (3.4, 17.6, 1.3),
                Matrix.Translation((bx - sx * 0.4, hy,  0.4)),
                MAT_STEEL, 0.14, 1, 0.06,
            )
            add_beveled_box(
                bm, uv, (3.4, 17.6, 1.3),
                Matrix.Translation((bx - sx * 0.4, hy, -6.4)),
                MAT_STEEL, 0.14, 1, 0.06,
            )
            for dy_p in (-8.2, 8.2):
                add_beveled_box(
                    bm, uv, (3.4, 1.4, 6.8),
                    Matrix.Translation((bx - sx * 0.4, hy + dy_p, -3.0)),
                    MAT_STEEL, 0.12, 1, 0.08,
                )
            # Clean rectangular recessed pale-cyan magnetic containment field strictly inside the frame!
            add_beveled_box(
                bm, uv, (0.4, 13.8, 4.2),
                Matrix.Translation((bx + sx * 0.65, hy, -3.0)),
                MAT_HANGAR, 0.0, 1, 0.08,
            )

        # 4 Twin Broadside Heavy Turbolaser Casemate Barrels poking cleanly out of the waist trench!
        for by in (8.0, -3.0, -29.0, -52.0):
            hx_b, _, _ = _prov_hull_profile_y(by)
            add_beveled_box(
                bm, uv, (4.2, 4.4, 3.4),
                Matrix.Translation((sx * (hx_b - 1.0), by, -2.8)),
                MAT_GUN, 0.18, 1, 0.08,
            )
            for dy_g in (-0.95, 0.95):
                xf_bg = (
                    Matrix.Translation((sx * (hx_b + 0.4), by + dy_g, -2.8))
                    @ Matrix.Rotation(math.radians(sx * -90.0), 4, "Y")
                )
                add_lathe(
                    bm, uv,
                    [(0.58, 0.0), (0.50, 2.2), (0.34, 2.5), (0.24, 9.5), (0.30, 9.9), (0.20, 10.6)],
                    segs=10, mat_idx=MAT_GUN, xform=xf_bg, cap_bot=False, cap_top=True,
                )

        # Razor-Crisp Lower-Flank Pinpoint Deck Window Ribbon (glittering scale dots from ref photo!)
        # Framed neatly in a dark recessed gunmetal groove so dots sparkle crisply without tan bleed!
        win_pts = []
        win_segs = 30
        for k in range(win_segs):
            yk = -74.0 + (204.0 * k / float(win_segs - 1))
            hx_w, zt_w, zb_w = _prov_hull_profile_y(yk)
            zc_w = 0.5 * (zt_w + zb_w)
            hz_w = 0.5 * (zt_w - zb_w)
            th = math.radians(118.0) if sx > 0 else math.radians(242.0)
            st_w, ct_w = math.sin(th), math.cos(th)
            wx = (1.0 if st_w >= 0 else -1.0) * (abs(st_w) ** 0.88) * hx_w * 0.992
            wz = zc_w + (1.0 if ct_w >= 0 else -1.0) * (abs(ct_w) ** 0.90) * hz_w
            win_pts.append(Vector((wx, yk, wz)))
        add_tube_sweep(
            bm, uv, win_pts, 0.52, segs=6, mat_idx=MAT_WIN,
            cap_start=True, cap_end=True, u_rep=1.0, v_scale=0.065, aspect_nb=(0.35, 1.35),
        )

    # 1F. Sleek Low-Profile Multi-Tiered Forward Dorsal Bridge Blister & Detailed Dorsal Spine!
    #     Matches the Episode III reference photo: low, layered, flush with the curved forward bow slope!
    br1_bot = [(-8.4, 62.0), (8.4, 62.0), (6.0, 94.0), (-6.0, 94.0)]
    br1_top = [(-6.2, 65.0), (6.2, 65.0), (4.4, 91.0), (-4.4, 91.0)]
    add_tapered_prism(
        bm, uv, br1_bot, br1_top, 17.5, 22.8, Matrix.Identity(4),
        MAT_STEEL, MAT_STEEL, bevel_w=0.26, segs=1, uv_scale=0.045,
    )
    # Recessed dark command deck step + sleek upper forward bridge visor deck
    br2_bot = [(-5.4, 68.0), (5.4, 68.0), (4.0, 88.0), (-4.0, 88.0)]
    br2_top = [(-4.2, 70.0), (4.2, 70.0), (3.0, 86.0), (-3.0, 86.0)]
    add_tapered_prism(
        bm, uv, br2_bot, br2_top, 22.6, 25.0, Matrix.Identity(4),
        MAT_STEEL, MAT_GUN, bevel_w=0.20, segs=1, uv_scale=0.05,
    )
    # Crisp recessed illuminated forward command bridge viewport windows!
    add_beveled_box(
        bm, uv, (6.8, 1.4, 1.3),
        Matrix.Translation((0.0, 87.8, 23.6)) @ Matrix.Rotation(math.radians(-18.0), 4, "X"),
        MAT_WIN, 0.0, 1, 0.16,
    )
    # Flanking bridge armored side cheek fairings & cooling louvers
    for sx in (-1.0, 1.0):
        add_beveled_box(
            bm, uv, (2.2, 22.0, 2.6),
            Matrix.Translation((sx * 6.8, 76.0, 21.0)) @ Matrix.Rotation(math.radians(sx * -22.0), 4, "Y"),
            MAT_GUN, 0.14, 1, 0.07,
        )

    # Layered, terraced CIS dorsal spine gun-deck ridge with transverse armor bulkhead ribs!
    sp_bot = [(-5.8, -72.0), (5.8, -72.0), (6.0, 64.0), (-6.0, 64.0)]
    sp_top = [(-4.2, -70.0), (4.2, -70.0), (4.4, 62.0), (-4.4, 62.0)]
    add_tapered_prism(
        bm, uv, sp_bot, sp_top, 20.5, 24.0, Matrix.Identity(4),
        MAT_STEEL, MAT_GUN, bevel_w=0.22, segs=1, uv_scale=0.045,
    )
    for ry_rib in range(-42, 58, 12):
        add_beveled_box(
            bm, uv, (10.4, 2.2, 2.0),
            Matrix.Translation((0.0, float(ry_rib), 23.6)),
            MAT_STEEL, 0.14, 1, 0.07,
        )
    # Forward bow shoulder close-in point-defense gun blisters (marching cleanly along curved bow hood!)
    for by_g, bx_g in ((96.0, 9.6), (105.0, 8.0), (114.0, 6.2), (123.0, 4.4)):
        _, zt_g, _ = _prov_hull_profile_y(by_g)
        for sx in (-1.0, 1.0):
            add_beveled_box(
                bm, uv, (2.5, 4.4, 2.0),
                Matrix.Translation((sx * bx_g, by_g, zt_g - 0.9))
                @ Matrix.Rotation(math.radians(sx * -18.0), 4, "Y")
                @ Matrix.Rotation(math.radians(-16.0), 4, "X"),
                MAT_STEEL, 0.14, 1, 0.08,
            )
            add_beveled_box(
                bm, uv, (0.8, 3.6, 0.7),
                Matrix.Translation((sx * bx_g, by_g + 1.8, zt_g - 0.1))
                @ Matrix.Rotation(math.radians(-12.0), 4, "X"),
                MAT_GUN, 0.06, 1, 0.12,
            )

    # 1G. Aft Dorsal Superstructure Terrace Deck (base for Sub_SensorSpire & Sub_ShieldGen!)
    at_bot = [(-17.8, -134.0), (17.8, -134.0), (14.0, -66.0), (-14.0, -66.0)]
    at_top = [(-14.0, -130.0), (14.0, -130.0), (10.6, -70.0), (-10.6, -70.0)]
    add_tapered_prism(
        bm, uv, at_bot, at_top, 16.5, 29.8, Matrix.Identity(4),
        MAT_STEEL, MAT_STEEL, bevel_w=0.38, segs=1, uv_scale=0.038,
    )
    at2_bot = [(-11.4, -126.0), (11.4, -126.0), (8.8, -78.0), (-8.8, -78.0)]
    at2_top = [(-9.0, -123.0), (9.0, -123.0), (6.8, -82.0), (-6.8, -82.0)]
    add_tapered_prism(
        bm, uv, at2_bot, at2_top, 29.4, 34.4, Matrix.Identity(4),
        MAT_STEEL, MAT_GUN, bevel_w=0.28, segs=1, uv_scale=0.042,
    )
    # Armored side terrace ribs & command brow windows
    for sy_t in (-120.0, -106.0, -92.0):
        add_beveled_box(
            bm, uv, (24.5, 2.4, 4.2),
            Matrix.Translation((0.0, sy_t, 28.0)),
            MAT_GUN, 0.16, 1, 0.06,
        )
    add_beveled_box(
        bm, uv, (14.0, 1.2, 2.0),
        Matrix.Translation((0.0, -78.8, 31.6)),
        MAT_WIN, 0.0, 1, 0.12,
    )
    for sx in (-1.0, 1.0):
        add_beveled_box(
            bm, uv, (1.2, 34.0, 1.6),
            Matrix.Translation((sx * 9.8, -104.0, 31.4)),
            MAT_WIN, 0.0, 1, 0.09,
        )

    # 1H. Sculpted Curved Ventral Stabilization Keel Fin & Ventral Sensor Pod
    vk_bot = [(-2.6, -118.0), (2.6, -118.0), (2.8, -80.0), (-2.8, -80.0)]
    vk_top = [(-1.4, -114.0), (1.4, -114.0), (1.5, -92.0), (-1.5, -92.0)]
    add_tapered_prism(
        bm, uv, vk_bot, vk_top, -11.5, -31.5, Matrix.Identity(4),
        MAT_STEEL, MAT_STEEL, bevel_w=0.28, segs=1, uv_scale=0.04,
    )
    xf_vp = Matrix.Translation((0.0, -102.0, -32.2)) @ Matrix.Rotation(math.radians(90.0), 4, "X")
    add_lathe(
        bm, uv,
        [(0.4, -9.5), (3.4, -7.2), (4.8, -2.5), (4.6, 3.5), (3.2, 7.6), (0.6, 9.8)],
        segs=22, mat_idx=MAT_STEEL, xform=xf_vp, cap_bot=True, cap_top=True,
    )
    add_beveled_box(
        bm, uv, (1.2, 7.5, 4.2),
        Matrix.Translation((0.0, -106.0, -36.5)),
        MAT_GUN, 0.12, 1, 0.08,
    )

    # 1I. Iconic Delicate Vertical Needle Sensor Masts along Dorsal Spine (Metallic Steel Visibility!)
    mast_specs = [
        ( 0.0,  16.0, 23.8, 36.0, 0.66, True),
        (-3.6,   4.0, 23.6, 32.0, 0.58, True),
        ( 3.8,  -6.0, 23.4, 28.0, 0.54, True),
        (-2.2,  26.0, 23.8, 22.0, 0.48, False),
        ( 4.6,  11.0, 23.4, 19.5, 0.44, False),
        (-5.0, -14.0, 23.0, 17.5, 0.44, False),
        ( 2.4, -24.0, 23.0, 21.5, 0.46, True),
        (-3.4, -36.0, 22.8, 16.0, 0.42, False),
        ( 5.2,  34.0, 23.0, 14.5, 0.40, False),
        (-5.2,  44.0, 22.8, 13.0, 0.38, False),
        # Aft superstructure deck masts ahead of the observation spire
        (-4.8, -82.0, 33.8, 28.0, 0.56, True),
        ( 5.2, -88.0, 33.8, 20.5, 0.46, False),
        (-3.2, -96.0, 34.0, 17.5, 0.44, False),
        ( 4.6, -104.0, 33.8, 15.5, 0.42, False),
        # Subtle forward bridge comms needles
        (-3.2,  72.0, 24.8, 12.0, 0.36, False),
        ( 3.2,  72.0, 24.8, 12.0, 0.36, False),
    ]
    for mx, my, mz, mh, mr, cb in mast_specs:
        add_needle_mast(bm, uv, mx, my, mz, mh, mr, MAT_STEEL, MAT_GUN, crossbar=cb)

    hull_obj = finalize_mesh_obj("Providence_Hull", bm, mats, split_angle_deg=38.0)

    # =======================================================================
    # OBJECT 2: Sub_SensorSpire (EXACT NAME!)
    # Iconic Tall Slender Swept-Back Invisible Hand Observation Spire Tower
    # + Circular Wrap-Around Windowed General's Quarters Observation Ring!
    # =======================================================================
    bm_sp = bmesh.new()
    uv_sp = bm_sp.loops.layers.uv.new("UVMap")
    sp_origin = Vector((0.0, -124.0, 64.0))

    def spire_stalk_fn(tv, theta):
        ly = 8.0 - tv * 24.0
        lz = -34.0 + tv * 66.0
        root_flare = math.exp(-(tv * tv) / 0.028)
        top_flare = math.exp(-((1.0 - tv) ** 2) / 0.008)
        rx = 3.5 * (1.0 - 0.36 * tv) + 3.4 * root_flare + 1.8 * top_flare
        ry = 6.4 * (1.0 - 0.42 * tv) + 9.2 * root_flare + 1.6 * top_flare
        st = math.sin(theta)
        ct = math.cos(theta)
        px = (1.0 if st >= 0 else -1.0) * (abs(st) ** 0.92) * rx
        py = ly + (1.0 if ct >= 0 else -1.0) * (abs(ct) ** 0.85) * ry
        return (px, py, lz)

    add_sculpted_shell(
        bm_sp, uv_sp, spire_stalk_fn, u_segs=32, v_segs=28, mat_idx=MAT_STEEL,
        u_rep=2.0, v_rep=2.5, cap_start=True, cap_end=True, flip_winding=False,
    )

    for f_band in (0.24, 0.50, 0.76):
        by_b = 8.0 - f_band * 24.0
        bz_b = -34.0 + f_band * 66.0
        rx_b = 3.65 * (1.0 - 0.36 * f_band)
        ry_b = 6.55 * (1.0 - 0.42 * f_band)
        add_beveled_box(
            bm_sp, uv_sp, (rx_b * 2.10, ry_b * 2.04, 1.8),
            Matrix.Translation((0.0, by_b, bz_b)) @ Matrix.Rotation(math.radians(-20.0), 4, "X"),
            MAT_GUN, 0.14, 1, 0.08,
        )

    # Circular Wrap-Around Windowed General's Quarters Observation Ring Crown!
    xf_crown = Matrix.Translation((0.0, -16.5, 34.5))
    add_lathe(
        bm_sp, uv_sp,
        [(3.6, -4.4), (5.6, -3.0), (8.4, -1.6), (9.6, -0.8), (9.6, 0.4), (8.8, 0.6)],
        segs=36, mat_idx=MAT_STEEL, xform=xf_crown, cap_bot=True, cap_top=False, u_rep=3.0, v_scale=0.10,
    )
    add_lathe(
        bm_sp, uv_sp,
        [(8.55, 0.3), (8.55, 3.6)],
        segs=36, mat_idx=MAT_WIN, xform=xf_crown, cap_bot=False, cap_top=False, u_rep=3.0, v_scale=0.18,
    )
    for mi in range(18):
        ma = math.tau * mi / 18.0
        add_beveled_box(
            bm_sp, uv_sp, (0.50, 0.85, 3.6),
            xf_crown @ Matrix.Rotation(ma, 4, "Z") @ Matrix.Translation((8.92, 0.0, 1.95)),
            MAT_GUN, 0.06, 1, 0.14,
        )
    add_lathe(
        bm_sp, uv_sp,
        [(8.8, 3.4), (10.0, 3.8), (10.0, 4.9), (8.6, 5.8), (6.4, 6.2), (5.4, 7.2), (3.2, 8.0), (0.4, 8.3)],
        segs=36, mat_idx=MAT_STEEL, xform=xf_crown, cap_bot=False, cap_top=True, u_rep=3.0, v_scale=0.10,
    )
    add_lathe(
        bm_sp, uv_sp,
        [(6.5, 6.0), (6.7, 6.5), (6.3, 7.0)],
        segs=32, mat_idx=MAT_GUN, xform=xf_crown, cap_bot=False, cap_top=False,
    )
    for ax, ay, ah in ((0.0, 0.0, 14.5), (-3.8, -1.2, 10.2), (3.8, -1.2, 10.2), (0.0, -4.6, 11.2)):
        add_needle_mast(
            bm_sp, uv_sp, ax, -16.5 + ay, 34.5 + 7.2, ah, 0.34, MAT_STEEL, MAT_GUN, crossbar=(ah > 12.0)
        )

    spire_obj = finalize_mesh_obj(
        "Sub_SensorSpire", bm_sp, mats, split_angle_deg=38.0, location=sp_origin
    )

    # =======================================================================
    # OBJECT 3: Sub_ShieldGen (EXACT NAME!)
    # Sculpted Sleek Dorsal Shield Generator Armored Dome Housing nestled
    # seamlessly mid-aft on the dorsal ridge!
    # =======================================================================
    bm_sg = bmesh.new()
    uv_sg = bm_sg.loops.layers.uv.new("UVMap")
    sg_origin = Vector((0.0, -56.0, 24.4))

    sg_bot = [
        (-8.8, -11.5), (8.8, -11.5), (10.6, -4.0), (10.6, 4.0),
        ( 8.2,  11.8), (-8.2, 11.8), (-10.6, 4.0), (-10.6, -4.0),
    ]
    sg_top = [
        (-6.8, -9.2), (6.8, -9.2), (8.4, -3.2), (8.4, 3.2),
        ( 6.4,  9.5), (-6.4, 9.5), (-8.4, 3.2), (-8.4, -3.2),
    ]
    add_tapered_prism(
        bm_sg, uv_sg, sg_bot, sg_top, -4.2, 2.2, Matrix.Identity(4),
        MAT_STEEL, MAT_STEEL, bevel_w=0.32, segs=1, uv_scale=0.05,
    )
    for sx in (-1.0, 1.0):
        add_beveled_box(
            bm_sg, uv_sg, (2.2, 15.2, 3.4),
            Matrix.Translation((sx * 9.2, 0.0, -0.4)) @ Matrix.Rotation(math.radians(sx * -22.0), 4, "Y"),
            MAT_GUN, 0.16, 1, 0.07,
        )
    r_dom = 6.8
    dom_prof = []
    for k in range(15):
        phi = (math.pi * 0.48) * (k / 14.0)
        rk = max(0.25, r_dom * math.cos(phi))
        zk = 1.6 + r_dom * 0.72 * math.sin(phi)
        dom_prof.append((rk, zk))
    add_lathe(
        bm_sg, uv_sg, dom_prof, segs=32, mat_idx=MAT_STEEL,
        cap_bot=False, cap_top=True, u_rep=2.0, v_scale=0.09,
    )
    add_lathe(
        bm_sg, uv_sg, [(r_dom * 0.96, 2.1), (r_dom * 0.96, 2.7)],
        segs=32, mat_idx=MAT_HANGAR, cap_bot=False, cap_top=False, u_rep=2.0, v_scale=0.20,
    )
    for ri in range(12):
        ra = math.tau * ri / 12.0
        rz_m = Matrix.Rotation(ra, 4, "Z")
        rib_pts = []
        for k in range(9):
            phi = 0.04 + 0.40 * math.pi * (k / 8.0)
            rib_pts.append(
                Vector(((r_dom + 0.24) * math.cos(phi), 0.0, 1.6 + (r_dom * 0.72 + 0.24) * math.sin(phi)))
            )
        add_tube_sweep(
            bm_sg, uv_sg, rib_pts, 0.56, segs=8, mat_idx=MAT_GUN, xform=rz_m,
            cap_start=True, cap_end=True, aspect_nb=(0.55, 1.25),
        )
    add_lathe(
        bm_sg, uv_sg, [(2.4, 6.0), (2.2, 6.8), (1.4, 7.4), (0.3, 7.6)],
        segs=20, mat_idx=MAT_GUN, cap_bot=False, cap_top=True,
    )

    shield_obj = finalize_mesh_obj(
        "Sub_ShieldGen", bm_sg, mats, split_angle_deg=38.0, location=sg_origin
    )

    # =======================================================================
    # OBJECT 4: Sub_Broadside (EXACT NAME!)
    # Sculpted Armored Dual Heavy Dorsal Turbolaser Battery Turret Emplacement
    # seated flush mid-forward on the dorsal spine!
    # =======================================================================
    bm_br = bmesh.new()
    uv_br = bm_br.loops.layers.uv.new("UVMap")
    br_origin = Vector((0.0, 32.0, 24.0))

    gd_bot = [(-7.4, -14.5), (7.4, -14.5), (6.6, 14.5), (-6.6, 14.5)]
    gd_top = [(-5.6, -12.2), (5.6, -12.2), (5.0, 12.2), (-5.0, 12.2)]
    add_tapered_prism(
        bm_br, uv_br, gd_bot, gd_top, -3.4, 2.2, Matrix.Identity(4),
        MAT_STEEL, MAT_STEEL, bevel_w=0.28, segs=1, uv_scale=0.05,
    )
    for sx in (-1.0, 1.0):
        add_beveled_box(
            bm_br, uv_br, (1.8, 22.0, 2.8),
            Matrix.Translation((sx * 6.4, 0.0, -0.4)) @ Matrix.Rotation(math.radians(sx * -18.0), 4, "Y"),
            MAT_GUN, 0.14, 1, 0.07,
        )
    add_cis_dual_turbolaser(
        bm_br, uv_br, Matrix.Translation((0.0,  6.2, 2.2)), 2.55, MAT_STEEL, MAT_GUN, elev_deg=7.0
    )
    add_cis_dual_turbolaser(
        bm_br, uv_br, Matrix.Translation((0.0, -6.2, 2.5)), 2.55, MAT_STEEL, MAT_GUN, elev_deg=11.0
    )

    broadside_obj = finalize_mesh_obj(
        "Sub_Broadside", bm_br, mats, split_angle_deg=38.0, location=br_origin
    )

    out_glb = os.path.join(repo_root, "assets", "env", "providence_aaa.glb")
    return export_glb_and_inspect(
        [hull_obj, spire_obj, shield_obj, broadside_obj], out_glb, jpeg_quality=82
    )


# ===========================================================================
# 5. SHIP 2: Episode III / Clone Wars CIS Heavy Munitions / Missile Frigate
#    Output: assets/env/cis_missile_frigate_aaa.glb (26k-36k tris, <= 4.0 MB, ~280m)
# ===========================================================================

def _frig_carapace_profile_y(y):
    pts = [
        (-110.0, 21.0, 14.2, -11.5),
        ( -82.0, 29.5, 18.8, -14.8),
        ( -45.0, 32.8, 21.4, -16.4),
        (  -5.0, 33.4, 21.8, -16.6),
        (  28.0, 30.8, 19.6, -15.2),
        (  50.0, 23.0, 14.0, -11.2),
    ]
    if y <= pts[0][0]:
        return pts[0][1], pts[0][2], pts[0][3]
    if y >= pts[-1][0]:
        return pts[-1][1], pts[-1][2], pts[-1][3]
    for i in range(len(pts) - 1):
        y0, x0, t0, b0 = pts[i]
        y1, x1, t1, b1 = pts[i + 1]
        if y0 <= y <= y1:
            u = (y - y0) / max(1e-6, (y1 - y0))
            s = u * u * (3.0 - 2.0 * u)
            return x0 + (x1 - x0) * s, t0 + (t1 - t0) * s, b0 + (b1 - b0) * s
    return pts[-1][1], pts[-1][2], pts[-1][3]


def _add_missile_bay_cluster(
    bm, uv, xform, n_rows, n_cols, bay_w, bay_l, bay_d,
    mat_steel, mat_gun, mat_led, open_hatch_side=1.0,
):
    """
    Recessed armored multi-cell vertical/angled concussion-missile / proton-torpedo
    launch bay with dark silo tubes, visible missile warhead caps, beveled armor blast
    frame, hinged open blast hatch door with actuator struts, and crisp red-amber
    armed status LED rim strips!
    """
    wall_t = 1.15
    add_beveled_box(
        bm, uv, (bay_w - wall_t, bay_l - wall_t, 1.2),
        xform @ Matrix.Translation((0.0, 0.0, -bay_d)),
        mat_gun, 0.08, 1, 0.08,
    )
    add_beveled_box(
        bm, uv, (bay_w + 1.2, wall_t * 1.4, bay_d + 1.4),
        xform @ Matrix.Translation((0.0,  bay_l * 0.5, -bay_d * 0.45)),
        mat_steel, 0.16, 1, 0.06,
    )
    add_beveled_box(
        bm, uv, (bay_w + 1.2, wall_t * 1.4, bay_d + 1.4),
        xform @ Matrix.Translation((0.0, -bay_l * 0.5, -bay_d * 0.45)),
        mat_steel, 0.16, 1, 0.06,
    )
    for sx in (-1.0, 1.0):
        add_beveled_box(
            bm, uv, (wall_t * 1.4, bay_l + 0.6, bay_d + 1.4),
            xform @ Matrix.Translation((sx * bay_w * 0.5, 0.0, -bay_d * 0.45)),
            mat_steel, 0.16, 1, 0.06,
        )
        # Crisp recessed red-amber armed status LED pip bar along top inner bay lip!
        add_beveled_box(
            bm, uv, (0.58, bay_l * 0.88, 0.55),
            xform @ Matrix.Translation((sx * (bay_w * 0.5 - wall_t * 0.55), 0.0, 0.42)),
            mat_led, 0.0, 1, 0.06,
        )

    # Hinged open armored blast-hatch cover + 3 hydraulic actuator struts!
    hx = open_hatch_side * (bay_w * 0.5 + 1.8)
    add_beveled_box(
        bm, uv, (bay_w * 0.46, bay_l * 0.94, 0.95),
        xform
        @ Matrix.Translation((hx, 0.0, 1.85))
        @ Matrix.Rotation(math.radians(open_hatch_side * -62.0), 4, "Y"),
        mat_steel, 0.12, 1, 0.06,
    )
    for sy_st in (-bay_l * 0.34, 0.0, bay_l * 0.34):
        add_beveled_box(
            bm, uv, (1.8, 0.75, 0.75),
            xform
            @ Matrix.Translation((open_hatch_side * (bay_w * 0.5 + 0.8), sy_st, 1.15))
            @ Matrix.Rotation(math.radians(open_hatch_side * 28.0), 4, "Y"),
            mat_gun, 0.06, 1, 0.12,
        )

    inner_w = bay_w - wall_t * 2.1
    inner_l = bay_l - wall_t * 2.1
    cell_w = inner_w / max(1, n_cols)
    cell_l = inner_l / max(1, n_rows)
    r_tube = min(cell_w, cell_l) * 0.42

    for ir in range(n_rows):
        cy = -inner_l * 0.5 + (ir + 0.5) * cell_l
        for ic in range(n_cols):
            cx = -inner_w * 0.5 + (ic + 0.5) * cell_w
            xf_t = xform @ Matrix.Translation((cx, cy, 0.0))
            add_lathe(
                bm, uv,
                [
                    (r_tube * 1.06, -bay_d * 0.85),
                    (r_tube * 1.04,  0.20),
                    (r_tube * 0.84,  0.26),
                    (r_tube * 0.78, -bay_d * 0.72),
                ],
                segs=14, mat_idx=mat_gun, xform=xf_t, cap_bot=False, cap_top=False,
            )
            add_lathe(
                bm, uv,
                [
                    (r_tube * 0.58, -bay_d * 0.60),
                    (r_tube * 0.54, -bay_d * 0.18),
                    (r_tube * 0.30,  0.08),
                    (r_tube * 0.08,  0.24),
                ],
                segs=10, mat_idx=mat_steel, xform=xf_t, cap_bot=False, cap_top=True,
            )


def build_cis_missile_frigate(repo_root, tmp_dir):
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_cis_frigate")
    os.makedirs(tex_dir, exist_ok=True)

    h_alb, h_nrm, h_orm = gen_frigate_hull_atlas(tex_dir, "frig_hull", size=2048, seed=2008, quality=82)
    s_alb, s_nrm, s_orm = gen_cis_tile_armor_set(
        tex_dir, "frig_steel", size=1024,
        base_rgb=(0.48, 0.52, 0.57), grime_rgb=(0.14, 0.16, 0.19),
        metallic_base=0.60, rough_base=0.45, seed=2031, blue_stripe_bands=False, quality=81,
    )
    b_alb, b_nrm, b_orm = gen_cis_tile_armor_set(
        tex_dir, "frig_blue_arm", size=1024,
        base_rgb=(0.47, 0.51, 0.56), grime_rgb=(0.13, 0.15, 0.18),
        metallic_base=0.58, rough_base=0.46, seed=2039, blue_stripe_bands=True, quality=81,
    )
    g_alb, g_nrm, g_orm = gen_cis_tile_armor_set(
        tex_dir, "frig_gunmetal", size=1024,
        base_rgb=(0.16, 0.18, 0.22), grime_rgb=(0.06, 0.07, 0.09),
        metallic_base=0.74, rough_base=0.41, seed=2047, blue_stripe_bands=False, quality=80,
    )
    w_alb, w_emi = gen_cis_emissive_set(tex_dir, "frig_win", "cis_pinpoint_win", size=512, quality=84)
    i_alb, i_emi = gen_cis_emissive_set(tex_dir, "frig_ion", "cis_ion_cyan", size=512, quality=84)
    f_alb, f_emi = gen_cis_emissive_set(tex_dir, "frig_hangar", "cis_hangar_cyan", size=512, quality=82)
    m_alb, m_emi = gen_cis_emissive_set(tex_dir, "frig_msl_led", "cis_missile_led", size=256, quality=84)

    MAT_HULL, MAT_STEEL, MAT_BLUEARM, MAT_GUN, MAT_WIN, MAT_ION, MAT_HANGAR, MAT_LED = (
        0, 1, 2, 3, 4, 5, 6, 7
    )
    mats = [
        make_pbr_mat("Mat_Frig_HullAtlas", h_alb, h_nrm, h_orm, nrm_strength=1.12),
        make_pbr_mat("Mat_Frig_SteelTrim", s_alb, s_nrm, s_orm, nrm_strength=1.12),
        make_pbr_mat("Mat_Frig_BlueStripe", b_alb, b_nrm, b_orm, nrm_strength=1.12),
        make_pbr_mat("Mat_Frig_Gunmetal", g_alb, g_nrm, g_orm, nrm_strength=1.20),
        make_pbr_mat("Mat_Frig_WinPinpoint", w_alb, emi_path=w_emi, metallic=0.10, roughness=0.22, emi_str=3.8),
        make_pbr_mat("Mat_Frig_IonCyan", i_alb, emi_path=i_emi, metallic=0.05, roughness=0.15, emi_str=5.6),
        make_pbr_mat("Mat_Frig_HangarCyan", f_alb, emi_path=f_emi, metallic=0.05, roughness=0.20, emi_str=1.40),
        make_pbr_mat("Mat_Frig_MissileLED", m_alb, emi_path=m_emi, metallic=0.20, roughness=0.35, emi_str=7.0),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # 1. Sleek Curved Central CIS Armored Carapace (Y = -110 .. +50m)
    def frig_carapace_fn(tv, theta):
        y = -110.0 + tv * 160.0
        hx, zt, zb = _frig_carapace_profile_y(y)
        zc = 0.5 * (zt + zb)
        hz = 0.5 * (zt - zb)
        st = math.sin(theta)
        ct = math.cos(theta)
        sgn_s = 1.0 if st >= 0.0 else -1.0
        sgn_c = 1.0 if ct >= 0.0 else -1.0
        rx = sgn_s * (abs(st) ** 0.84) * hx
        rz = sgn_c * (abs(ct) ** 0.88) * hz
        if ct > 0.78:
            fk = (ct - 0.78) / 0.22
            rz -= fk * fk * 1.4
        wf = math.exp(-((ct + 0.14) ** 2) / 0.016) * (abs(st) ** 2.0)
        rx *= 1.0 - 0.075 * wf
        return (rx, y, zc + rz)

    add_sculpted_shell(
        bm, uv, frig_carapace_fn, u_segs=52, v_segs=42, mat_idx=MAT_HULL,
        u_rep=1.0, v_rep=1.0, cap_start=True, cap_end=True, flip_winding=True,
    )

    # 2. Aggressive Twin-Prow Forked / Split Skeletal-Armored Forward Hull (Y = +14 .. +140m)!
    for sx in (-1.0, 1.0):
        def prong_fn(tv, theta, side=sx):
            y = 14.0 + tv * 126.0
            cx = side * (22.5 + 5.8 * math.sin(tv * math.pi * 0.72) - 9.2 * (tv ** 1.35))
            hx_p = 13.8 * (1.0 - 0.78 * (tv ** 1.25)) + 1.2
            hz_top = 13.5 * (1.0 - 0.72 * (tv ** 1.15)) + 1.0
            hz_bot = 11.2 * (1.0 - 0.75 * (tv ** 1.15)) + 0.9
            cz = 2.0 - 5.2 * (tv ** 1.35)

            st = math.sin(theta)
            ct = math.cos(theta)
            sgn_s = 1.0 if st >= 0.0 else -1.0
            sgn_c = 1.0 if ct >= 0.0 else -1.0
            rx = sgn_s * (abs(st) ** 0.78) * hx_p
            rz = sgn_c * (abs(ct) ** 0.80) * (hz_top if ct >= 0.0 else hz_bot)
            if ct > 0.65:
                fk = (ct - 0.65) / 0.35
                rz -= fk * 1.45 * (1.0 - 0.5 * tv)
            return (cx + rx, y, cz + rz)

        add_sculpted_shell(
            bm, uv, prong_fn, u_segs=30, v_segs=32, mat_idx=MAT_BLUEARM,
            u_rep=1.0, v_rep=1.4, cap_start=True, cap_end=True, flip_winding=True,
        )

        # Sharp beveled dark-gunmetal armored prow ramming tip + axial forward torpedo muzzle!
        add_beveled_box(
            bm, uv, (4.4, 14.0, 5.2),
            Matrix.Translation((sx * 16.5, 134.0, -3.4))
            @ Matrix.Rotation(math.radians(sx * -8.0), 4, "Z")
            @ Matrix.Rotation(math.radians(-6.0), 4, "X"),
            MAT_GUN, 0.24, 1, 0.06,
        )
        xf_pt = (
            Matrix.Translation((sx * 16.2, 138.0, -4.6))
            @ Matrix.Rotation(math.radians(-90.0), 4, "X")
        )
        add_lathe(
            bm, uv, [(1.9, -6.0), (1.7, 2.5), (1.3, 2.8), (1.1, -4.0)],
            segs=16, mat_idx=MAT_GUN, xform=xf_pt, cap_bot=False, cap_top=False,
        )

        # Recessed Armed Dorsal Vertical-Launch Heavy Concussion-Missile Bay on EACH forward prong!
        xf_vls = (
            Matrix.Translation((sx * 22.8, 72.0, 9.6))
            @ Matrix.Rotation(math.radians(sx * 7.5), 4, "Z")
            @ Matrix.Rotation(math.radians(-6.8), 4, "X")
            @ Matrix.Rotation(math.radians(sx * 10.0), 4, "Y")
        )
        _add_missile_bay_cluster(
            bm, uv, xf_vls, n_rows=7, n_cols=2, bay_w=10.6, bay_l=48.0, bay_d=3.6,
            mat_steel=MAT_STEEL, mat_gun=MAT_GUN, mat_led=MAT_LED, open_hatch_side=sx,
        )

        # Recessed Angled Midship Broadside Heavy Proton-Torpedo Sponson Bank (Port & Starboard)!
        xf_lat_bay = (
            Matrix.Translation((sx * 31.6, 2.0, 7.6))
            @ Matrix.Rotation(math.radians(sx * 40.0), 4, "Y")
        )
        add_beveled_box(
            bm, uv, (11.5, 44.0, 6.2),
            xf_lat_bay @ Matrix.Translation((0.0, 0.0, -3.2)),
            MAT_STEEL, 0.36, 1, 0.04,
        )
        _add_missile_bay_cluster(
            bm, uv, xf_lat_bay, n_rows=5, n_cols=2, bay_w=9.2, bay_l=38.0, bay_d=3.0,
            mat_steel=MAT_STEEL, mat_gun=MAT_GUN, mat_led=MAT_LED, open_hatch_side=sx,
        )

        # Small Recessed Lateral Vulture-Droid Launch Bay with Faint Cyan Magnetic Containment Shield!
        add_beveled_box(
            bm, uv, (3.4, 22.0, 6.4),
            Matrix.Translation((sx * 31.8, -38.0, -2.6)),
            MAT_GUN, 0.22, 1, 0.06,
        )
        add_beveled_box(
            bm, uv, (3.8, 23.0, 1.4),
            Matrix.Translation((sx * 32.2, -38.0,  1.1)),
            MAT_STEEL, 0.14, 1, 0.06,
        )
        add_beveled_box(
            bm, uv, (3.8, 23.0, 1.4),
            Matrix.Translation((sx * 32.2, -38.0, -6.3)),
            MAT_STEEL, 0.14, 1, 0.06,
        )
        add_beveled_box(
            bm, uv, (0.5, 18.2, 4.2),
            Matrix.Translation((sx * 33.4, -38.0, -2.6)),
            MAT_HANGAR, 0.0, 1, 0.07,
        )

        # Armored Flank Broadside Point-Defense Blisters + Sleek Twin PD Turbolasers!
        for py_pd, pz_pd in ((-58.0, 4.5), (28.0, -4.5)):
            add_beveled_box(
                bm, uv, (5.2, 10.5, 5.2),
                Matrix.Translation((sx * 31.0, py_pd, pz_pd)),
                MAT_STEEL, 0.28, 1, 0.06,
            )
            xf_pd = (
                Matrix.Translation((sx * 33.4, py_pd, pz_pd))
                @ Matrix.Rotation(math.radians(sx * -90.0), 4, "Y")
            )
            add_cis_dual_turbolaser(bm, uv, xf_pd, 1.45, MAT_STEEL, MAT_GUN, elev_deg=4.0)

        # Razor-Crisp Lower-Flank Pinpoint Deck Window Ribbon!
        w_pts = []
        for k in range(18):
            yk = -78.0 + (116.0 * k / 17.0)
            hx_w, zt_w, zb_w = _frig_carapace_profile_y(yk)
            zc_w = 0.5 * (zt_w + zb_w)
            hz_w = 0.5 * (zt_w - zb_w)
            th = math.radians(118.0) if sx > 0 else math.radians(242.0)
            st_w, ct_w = math.sin(th), math.cos(th)
            wx = (1.0 if st_w >= 0 else -1.0) * (abs(st_w) ** 0.84) * hx_w * 0.992
            wz = zc_w + (1.0 if ct_w >= 0 else -1.0) * (abs(ct_w) ** 0.88) * hz_w
            w_pts.append(Vector((wx, yk, wz)))
        add_tube_sweep(
            bm, uv, w_pts, 0.50, segs=6, mat_idx=MAT_WIN,
            cap_start=True, cap_end=True, u_rep=1.0, v_scale=0.065, aspect_nb=(0.35, 1.35),
        )

    # 3. Deep Skeletal-Truss Split Bow Canyon & Central Heavy Targeting/Torpedo Lance!
    for gy, gw, gz in (
        (46.0, 26.0, -0.5),
        (64.0, 25.0, -1.2),
        (82.0, 23.0, -2.0),
        (98.0, 20.5, -2.8),
        (114.0, 18.0, -3.5),
    ):
        add_beveled_box(
            bm, uv, (gw, 3.2, 3.8),
            Matrix.Translation((0.0, gy, gz)),
            MAT_GUN, 0.16, 1, 0.06,
        )
        add_beveled_box(
            bm, uv, (gw * 0.78, 1.8, 1.6),
            Matrix.Translation((0.0, gy, gz + 2.2)),
            MAT_STEEL, 0.12, 1, 0.08,
        )
    add_beveled_box(
        bm, uv, (5.8, 76.0, 6.2),
        Matrix.Translation((0.0, 74.0, -2.2)),
        MAT_GUN, 0.24, 1, 0.05,
    )
    for sx in (-3.8, 3.8):
        add_tube_sweep(
            bm, uv,
            [Vector((sx, 36.0, 1.2)), Vector((sx, 78.0, -0.6)), Vector((sx * 0.85, 114.0, -2.6))],
            [1.65, 1.50, 1.15], segs=12, mat_idx=MAT_STEEL, cap_start=True, cap_end=True,
        )
    xf_lance = Matrix.Translation((0.0, 112.0, -2.2)) @ Matrix.Rotation(math.radians(-90.0), 4, "X")
    add_lathe(
        bm, uv,
        [(2.6, -6.0), (2.2, 2.0), (1.3, 12.0), (0.65, 22.0), (0.22, 26.0)],
        segs=14, mat_idx=MAT_GUN, xform=xf_lance, cap_bot=False, cap_top=True,
    )

    # 4. Detailed Multi-Layered Dorsal Armored Munitions Spine & Sculpted Ventral Keel!
    sp_bot = [(-9.8, -82.0), (9.8, -82.0), (8.4, 38.0), (-8.4, 38.0)]
    sp_top = [(-7.0, -78.0), (7.0, -78.0), (6.0, 34.0), (-6.0, 34.0)]
    add_tapered_prism(
        bm, uv, sp_bot, sp_top, 18.0, 23.6, Matrix.Identity(4),
        MAT_STEEL, MAT_STEEL, bevel_w=0.28, segs=1, uv_scale=0.04,
    )
    # Transverse armored bulkhead ribs & recessed dorsal reload hatches along spine
    for sy_sp in range(-62, 30, 14):
        add_beveled_box(
            bm, uv, (15.6, 2.4, 2.6),
            Matrix.Translation((0.0, float(sy_sp), 23.0)),
            MAT_GUN, 0.14, 1, 0.06,
        )
        add_beveled_box(
            bm, uv, (9.4, 7.6, 1.4),
            Matrix.Translation((0.0, float(sy_sp + 7.0), 23.8)),
            MAT_STEEL, 0.14, 1, 0.06,
        )
    # Tandem pair of dorsal heavy dual turbolaser defense turrets guarding central spine!
    add_cis_dual_turbolaser(
        bm, uv, Matrix.Translation((0.0,  22.0, 24.4)), 2.25, MAT_STEEL, MAT_GUN, elev_deg=6.0
    )
    add_cis_dual_turbolaser(
        bm, uv, Matrix.Translation((0.0, -22.0, 24.4)), 2.15, MAT_STEEL, MAT_GUN, elev_deg=9.0
    )

    # Sculpted multi-tiered ventral armored keel fin with flanking chine ribs & drop-bay housing!
    vk_bot = [(-4.8, -92.0), (4.8, -92.0), (5.2, 22.0), (-5.2, 22.0)]
    vk_top = [(-2.2, -84.0), (2.2, -84.0), (2.6, 12.0), (-2.6, 12.0)]
    add_tapered_prism(
        bm, uv, vk_bot, vk_top, -13.5, -25.8, Matrix.Identity(4),
        MAT_STEEL, MAT_STEEL, bevel_w=0.26, segs=1, uv_scale=0.04,
    )
    for sx in (-1.0, 1.0):
        add_beveled_box(
            bm, uv, (2.4, 82.0, 3.8),
            Matrix.Translation((sx * 4.4, -36.0, -18.5)) @ Matrix.Rotation(math.radians(sx * 18.0), 4, "Y"),
            MAT_GUN, 0.18, 1, 0.05,
        )

    # 5. Multi-Tiered Swept Aft CIS Bridge / Sensor Pylon with Armored Ribs, Louvers & Needles!
    #    Richly detailed Munificent/Providence hybrid naval citadel (ZERO plain flat slabs!)
    # Sculpted dorsal pylon root pedestal fairing
    pr_bot = [(-9.5, -108.0), (9.5, -108.0), (8.2, -56.0), (-8.2, -56.0)]
    pr_top = [(-6.4, -106.0), (6.4, -106.0), (5.6, -62.0), (-5.6, -62.0)]
    add_tapered_prism(
        bm, uv, pr_bot, pr_top, 18.0, 27.2, Matrix.Identity(4),
        MAT_STEEL, MAT_GUN, bevel_w=0.30, segs=1, uv_scale=0.04,
    )
    # Swept beveled central pylon fin stalk
    py_bot = [(-5.4, -104.0), (5.4, -104.0), (4.6, -64.0), (-4.6, -64.0)]
    py_top = [(-3.0, -116.0), (3.0, -116.0), (2.6, -86.0), (-2.6, -86.0)]
    add_tapered_prism(
        bm, uv, py_bot, py_top, 25.0, 50.5, Matrix.Identity(4),
        MAT_STEEL, MAT_STEEL, bevel_w=0.32, segs=1, uv_scale=0.045,
    )
    # Stepped lateral armor buttress cheeks & recessed dark vertical coolant louvers on pylon flanks!
    for sx in (-1.0, 1.0):
        add_beveled_box(
            bm, uv, (1.8, 16.0, 24.0),
            Matrix.Translation((sx * 4.2, -92.0, 37.5)) @ Matrix.Rotation(math.radians(-22.0), 4, "X"),
            MAT_GUN, 0.16, 1, 0.06,
        )
        for hz_r in (30.5, 36.5, 42.5):
            hy_r = -84.0 - (hz_r - 25.0) * 0.44
            add_beveled_box(
                bm, uv, (2.2, 24.0, 1.8),
                Matrix.Translation((sx * 4.0, hy_r, hz_r)),
                MAT_STEEL, 0.12, 1, 0.08,
            )
    # Ribbed dark mechanical trailing spine & armored leading dorsal brow ridge on swept pylon
    add_beveled_box(
        bm, uv, (3.4, 5.4, 29.0),
        Matrix.Translation((0.0, -111.5, 37.0)) @ Matrix.Rotation(math.radians(-21.0), 4, "X"),
        MAT_GUN, 0.16, 1, 0.06,
    )
    add_beveled_box(
        bm, uv, (3.0, 4.4, 27.0),
        Matrix.Translation((0.0, -76.5, 37.5)) @ Matrix.Rotation(math.radians(-38.0), 4, "X"),
        MAT_GUN, 0.14, 1, 0.07,
    )

    # Multi-tiered Forward-Projecting Armored CIS Command Bridge Head atop swept pylon!
    bh_bot = [(-11.4, -113.0), (11.4, -113.0), (8.4, -79.0), (-8.4, -79.0)]
    bh_top = [(-12.8, -110.0), (12.8, -110.0), (6.8, -81.0), (-6.8, -81.0)]
    add_tapered_prism(
        bm, uv, bh_bot, bh_top, 48.0, 55.6, Matrix.Identity(4),
        MAT_STEEL, MAT_STEEL, bevel_w=0.30, segs=1, uv_scale=0.042,
    )
    # Cantilevered armored upper bridge visor cap & rear deck terrace
    bh2_bot = [(-10.2, -111.0), (10.2, -111.0), (7.6, -82.0), (-7.6, -82.0)]
    bh2_top = [(-8.2, -108.0), (8.2, -108.0), (5.8, -85.0), (-5.8, -85.0)]
    add_tapered_prism(
        bm, uv, bh2_bot, bh2_top, 55.2, 59.0, Matrix.Identity(4),
        MAT_STEEL, MAT_GUN, bevel_w=0.22, segs=1, uv_scale=0.05,
    )
    # Recessed dark armored command viewport gallery + pinpoint illuminated windows + mullions!
    add_beveled_box(
        bm, uv, (13.0, 2.2, 3.0),
        Matrix.Translation((0.0, -80.4, 51.8)),
        MAT_GUN, 0.12, 1, 0.08,
    )
    add_beveled_box(
        bm, uv, (11.6, 0.9, 1.8),
        Matrix.Translation((0.0, -79.4, 51.8)),
        MAT_WIN, 0.0, 1, 0.14,
    )
    for xm_b in (-4.4, -2.2, 0.0, 2.2, 4.4):
        add_beveled_box(
            bm, uv, (0.36, 1.2, 2.2),
            Matrix.Translation((xm_b, -79.3, 51.8)),
            MAT_GUN, 0.04, 1, 0.15,
        )
    # Flanking bridge wing fire-control sensor pods + cylindrical missile-guidance radar drums!
    for sx in (-1.0, 1.0):
        add_beveled_box(
            bm, uv, (5.2, 13.5, 4.6),
            Matrix.Translation((sx * 13.8, -98.0, 52.0)),
            MAT_GUN, 0.22, 1, 0.06,
        )
        xf_fc = Matrix.Translation((sx * 15.8, -93.0, 52.0)) @ Matrix.Rotation(math.radians(-90.0), 4, "X")
        add_lathe(
            bm, uv, [(2.1, -2.0), (2.2, 1.8), (1.6, 3.2), (0.4, 3.8)],
            segs=18, mat_idx=MAT_STEEL, xform=xf_fc, cap_bot=False, cap_top=True,
        )
    # Sculpted dorsal missile-tracking sensor fin + vertical CIS metallic needle antennas!
    fin_bot = [(-1.8, -108.0), (1.8, -108.0), (1.5, -89.0), (-1.5, -89.0)]
    fin_top = [(-0.9, -112.0), (0.9, -112.0), (0.7, -97.0), (-0.7, -97.0)]
    add_tapered_prism(
        bm, uv, fin_bot, fin_top, 58.6, 68.5, Matrix.Identity(4),
        MAT_STEEL, MAT_GUN, bevel_w=0.14, segs=1, uv_scale=0.06,
    )
    for mx, my, mz, mh, mr, cb in (
        ( 0.0, -106.0, 68.0, 17.5, 0.42, True),
        (-6.2, -100.0, 58.6, 16.0, 0.36, False),
        ( 6.2, -100.0, 58.6, 16.0, 0.36, False),
        (-3.6,  -46.0, 23.6, 24.0, 0.48, True),
        ( 3.6,  -36.0, 23.6, 19.5, 0.42, False),
        ( 0.0,   -8.0, 23.6, 16.5, 0.40, False),
    ):
        add_needle_mast(bm, uv, mx, my, mz, mh, mr, MAT_STEEL, MAT_GUN, crossbar=cb)

    # 6. Heavy Sculpted Aft Drive Housing & 4 Glowing Pale-Cyan CIS Ion Thruster Bells!
    for sx in (-1.0, 1.0):
        def frig_nacelle_fn(tv, theta, side=sx):
            y = -130.0 + tv * 74.0
            if tv < 0.18:
                env = 0.78 + 0.22 * math.sin((tv / 0.18) * math.pi * 0.5)
            else:
                u_f = (tv - 0.18) / 0.82
                env = max(0.0, math.cos(u_f * math.pi * 0.5)) ** 0.72
            rx_n = 14.0 * env
            rz_n = 12.8 * env
            ox = side * (24.5 + 1.5 * env) + math.sin(theta) * rx_n
            oz = 0.8 + math.cos(theta) * rz_n
            return (ox, y, oz)

        add_sculpted_shell(
            bm, uv, frig_nacelle_fn, u_segs=30, v_segs=24, mat_idx=MAT_BLUEARM,
            u_rep=1.0, v_rep=1.0, cap_start=True, cap_end=True, flip_winding=True,
        )
        add_beveled_box(
            bm, uv, (12.0, 26.0, 2.6),
            Matrix.Translation((sx * 39.5, -104.0, 0.8))
            @ Matrix.Rotation(math.radians(sx * 16.0), 4, "Z"),
            MAT_STEEL, 0.22, 1, 0.05,
        )

    add_beveled_box(
        bm, uv, (46.0, 22.0, 22.0),
        Matrix.Translation((0.0, -118.0, 0.0)),
        MAT_GUN, 0.65, 1, 0.04,
    )
    add_beveled_box(
        bm, uv, (38.0, 18.0, 4.2),
        Matrix.Translation((0.0, -118.0, 12.2)),
        MAT_STEEL, 0.35, 1, 0.04,
    )
    add_beveled_box(
        bm, uv, (38.0, 18.0, 4.2),
        Matrix.Translation((0.0, -118.0, -12.2)),
        MAT_STEEL, 0.35, 1, 0.04,
    )

    # 4 Deeply Recessed Glowing Pale-Cyan / Ice-Blue CIS Ion Thruster Bells!
    add_cis_ion_bell(bm, uv, -25.2, -129.0,  0.8, 8.6, 10.8, MAT_GUN, MAT_STEEL, MAT_ION, segs=32)
    add_cis_ion_bell(bm, uv,  25.2, -129.0,  0.8, 8.6, 10.8, MAT_GUN, MAT_STEEL, MAT_ION, segs=32)
    add_cis_ion_bell(bm, uv,  -9.6, -128.0, -1.2, 6.2, 10.2, MAT_GUN, MAT_STEEL, MAT_ION, segs=28)
    add_cis_ion_bell(bm, uv,   9.6, -128.0, -1.2, 6.2, 10.2, MAT_GUN, MAT_STEEL, MAT_ION, segs=28)

    frig_obj = finalize_mesh_obj("CIS_MissileFrigate_Hull", bm, mats, split_angle_deg=38.0)
    out_glb = os.path.join(repo_root, "assets", "env", "cis_missile_frigate_aaa.glb")
    return export_glb_and_inspect(frig_obj, out_glb, jpeg_quality=82)


# ===========================================================================
# 6. 8-Panel (4x2) High-Res Studio Contact Sheet Renderer
#    Re-imports BOTH exported GLBs fresh into Blender 5.3 EEVEE (AgX,
#    dark space-navy backdrop) with clean full-ship framing!
# ===========================================================================

def _setup_space_studio(key_az=45.0):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 900
    scene.render.resolution_y = 640
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.32

    world = bpy.data.worlds.new("CISSpaceStudioWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.010, 0.015, 0.028, 1.0)
        bg.inputs["Strength"].default_value = 0.62

    def add_sun(name, rot_deg, energy, col):
        ldata = bpy.data.lights.new(name, type="SUN")
        ldata.energy = energy
        ldata.color = col
        ldata.angle = math.radians(1.6)
        lobj = bpy.data.objects.new(name, ldata)
        lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lobj)

    add_sun("KeySun",  (44, 0, key_az + 36),  4.6, (1.00, 0.98, 0.94))
    add_sun("FillSun", (74, 0, key_az - 124), 1.35, (0.64, 0.78, 1.00))
    add_sun("RimSun",  (118, 0, key_az + 168), 2.15, (0.84, 0.92, 1.00))


def _scene_bounds():
    bmin = Vector((1e9, 1e9, 1e9))
    bmax = Vector((-1e9, -1e9, -1e9))
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH":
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
    radius = max(0.5, size.length * 0.5)
    return center, size, radius


def render_contact_sheet(repo_root, sheet_out, stats_map, tmp_dir):
    os.makedirs(tmp_dir, exist_ok=True)
    os.makedirs(os.path.dirname(sheet_out), exist_ok=True)
    env_dir = os.path.join(repo_root, "assets", "env")

    # After glTF Y-up export + fresh re-import into Blender:
    # Nose = +Y, Stern = -Y, Dorsal = +Z, Starboard = +X.
    # Full-frame hero & profile distances calibrated so bow beak AND stern spire fit cleanly!
    panels = [
        # Row 1: Episode III Providence-class (Invisible Hand) -- 4 Views
        (
            "providence_aaa.glb",
            "1. PROVIDENCE -- Hero 3/4 Bow (Ep III Ref Photo Match)",
            (1.00, 0.74, 0.16), (0.0, 0.02, -0.02), 2.30, 44.0,
        ),
        (
            "providence_aaa.glb",
            "2. PROVIDENCE -- Starboard Side Silhouette",
            (1.00, 0.02, 0.03), (0.0, 0.00, -0.02), 2.55, 50.0,
        ),
        (
            "providence_aaa.glb",
            "3. PROVIDENCE -- Close-Up: Stripes, CIS Hex, Prow & Masts",
            (0.95, 0.60, 0.22), (0.0, 0.25, -0.06), 1.24, 48.0,
        ),
        (
            "providence_aaa.glb",
            "4. PROVIDENCE -- Rear 3/4: Engine Pods, 6 Ions & Spire",
            (0.68, -1.00, 0.22), (0.0, -0.14, 0.02), 1.88, 42.0,
        ),
        # Row 2: Episode III / Clone Wars CIS Heavy Missile Frigate -- 4 Views
        (
            "cis_missile_frigate_aaa.glb",
            "5. CIS MISSILE FRIGATE -- Hero 3/4 Bow (Twin Prow)",
            (0.94, 0.84, 0.34), (0.0, 0.02, 0.00), 2.30, 44.0,
        ),
        (
            "cis_missile_frigate_aaa.glb",
            "6. CIS MISSILE FRIGATE -- Starboard Side Profile",
            (1.00, 0.02, 0.05), (0.0, 0.00, 0.00), 2.48, 50.0,
        ),
        (
            "cis_missile_frigate_aaa.glb",
            "7. CIS MISSILE FRIGATE -- Close-Up: Missile Bays & CIS Hex",
            (0.80, 0.56, 0.60), (0.0, 0.14, 0.00), 1.02, 48.0,
        ),
        (
            "cis_missile_frigate_aaa.glb",
            "8. CIS MISSILE FRIGATE -- Rear 3/4: 4 Cyan Ion Thrusters",
            (0.64, -1.00, 0.20), (0.0, -0.12, 0.02), 1.92, 42.0,
        ),
    ]

    rendered = []
    for pi, (glb_name, label, dir_vec, tgt_off, dist_mul, lens) in enumerate(panels):
        glb_path = os.path.join(env_dir, glb_name)
        if not os.path.isfile(glb_path):
            print(f"SKIP RENDER (missing): {glb_path}")
            continue
        clear_scene()
        bpy.ops.import_scene.gltf(filepath=glb_path)

        if glb_name == "providence_aaa.glb" and pi == 0:
            reimp_meshes = sorted(
                o.name for o in bpy.context.scene.objects if o.type == "MESH"
            )
            print(f"VERIFIED RE-IMPORTED PROVIDENCE MESH NODES: {reimp_meshes}")
        if glb_name == "cis_missile_frigate_aaa.glb" and pi == 4:
            reimp_meshes = sorted(
                o.name for o in bpy.context.scene.objects if o.type == "MESH"
            )
            print(f"VERIFIED RE-IMPORTED FRIGATE MESH NODES: {reimp_meshes}")

        center, size, rad = _scene_bounds()
        dv = Vector(dir_vec).normalized()
        az_deg = math.degrees(math.atan2(dv.y, dv.x))
        _setup_space_studio(key_az=az_deg)

        target = center + Vector(
            (tgt_off[0] * size.x, tgt_off[1] * size.y, tgt_off[2] * size.z)
        )
        cam_pos = target + dv * (rad * dist_mul)

        scene = bpy.context.scene
        cam_d = bpy.data.cameras.new("StudioCam")
        cam_d.clip_start = max(0.05, rad * 0.005)
        cam_d.clip_end = max(1000.0, rad * 40.0)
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

    tile_w, tile_h = 900, 640
    cols, rows = 4, 2
    hdr_h = 48
    sheet = Image.new("RGB", (tile_w * cols, tile_h * rows + hdr_h), (8, 11, 18))
    draw = ImageDraw.Draw(sheet)
    try:
        font_hdr = ImageFont.truetype("arial.ttf", 22)
        font_lbl = ImageFont.truetype("arial.ttf", 16)
        font_sub = ImageFont.truetype("arial.ttf", 14)
    except Exception:
        font_hdr = ImageFont.load_default()
        font_lbl = ImageFont.load_default()
        font_sub = ImageFont.load_default()

    total_tris = sum(s["tris"] for s in stats_map.values())
    hdr_txt = (
        f"OMEGA SQUADRONS v0.24.2 -- EPISODE III FILM-REFERENCE CIS CAPITAL WARSHIPS "
        f"({len(stats_map)} GLBs | {total_tris:,} total tris | Nose: -Z glTF)"
    )
    draw.rectangle([0, 0, sheet.width, hdr_h], fill=(12, 16, 26))
    draw.text((16, 12), hdr_txt, fill=(224, 238, 255), font=font_hdr)

    for idx, (lbl, sub_txt, png_p) in enumerate(rendered):
        r = idx // cols
        c = idx % cols
        im = Image.open(png_p).convert("RGB").resize((tile_w, tile_h), Image.LANCZOS)
        x0 = c * tile_w
        y0 = hdr_h + r * tile_h
        sheet.paste(im, (x0, y0))
        draw.rectangle([x0, y0, x0 + tile_w, y0 + 28], fill=(10, 13, 20))
        draw.text((x0 + 10, y0 + 5), lbl, fill=(232, 242, 255), font=font_lbl)
        if sub_txt:
            draw.text((x0 + tile_w - 205, y0 + 6), sub_txt, fill=(142, 206, 255), font=font_sub)
        draw.rectangle(
            [x0, y0, x0 + tile_w - 1, y0 + tile_h - 1], outline=(48, 60, 82), width=2
        )

    sheet.save(sheet_out, format="PNG", optimize=True)
    print(f"RENDERED 8-PANEL STUDIO CONTACT SHEET: {sheet_out} ({sheet.width}x{sheet.height})")


def main():
    repo_root, sheet_out, only_set, skip_render = parse_args()
    tmp_dir = os.path.join(repo_root, "tools", "_tmp_cis_warships_v0242")
    os.makedirs(tmp_dir, exist_ok=True)

    builders = {
        "providence": build_providence,
        "cis_missile_frigate": build_cis_missile_frigate,
    }

    summary_json = os.path.splitext(sheet_out)[0] + "_stats.json"
    stats_map = {}
    if only_set is not None and os.path.isfile(summary_json):
        try:
            with open(summary_json, "r", encoding="utf-8") as f:
                stats_map = json.load(f)
        except Exception:
            stats_map = {}

    for key in ("providence", "cis_missile_frigate"):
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
    print("CIS_WARSHIPS_V0242_OK")


if __name__ == "__main__":
    main()
