"""
Omega Squadrons - Starkiller Base AAA Overhaul (Specialist Agent 11)
First Order Thermal Cooling / Cryo Silo Industrial Complex (TFA / BF2 AAA)

Export:
  C:/Users/roese/Documents/godot-squadrons/assets/env/sk_cryo_silo_aaa.glb
Textures (1024x1024 PBR, saved to disk before packing):
  .../scratch/starkiller_v273/tex_agent11/
Hero verification render (EEVEE re-import):
  .../scratch/starkiller_v273/agent11_cryo_silo_hero.png

Dimensions:
  Width (X):  ~72.0 m (-36.0 .. +36.0)
  Depth (Y):  ~46.0 m (-23.0 .. +23.0)
  Height (Z): -8.0 m embed skirt, 0.0 m ground pad, +44.0 m top condenser vents
"""

import math
import os
import struct
import sys
import time
import zlib

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector
import numpy as np


# ---------------------------------------------------------------------------
# Paths and Constants
# ---------------------------------------------------------------------------

EXPORT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\env\sk_cryo_silo_aaa.glb"
SCRATCH_ROOT = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\starkiller_v273"
)
TEX_DIR = os.path.join(SCRATCH_ROOT, "tex_agent11")
HERO_PNG = os.path.join(SCRATCH_ROOT, "agent11_cryo_silo_hero.png")

TEX_SIZE = 1024


# ---------------------------------------------------------------------------
# Fast Pure-Python + NumPy PNG Writer and Procedural PBR Texture Generator
# ---------------------------------------------------------------------------

def _png_chunk(tag, data):
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def save_png_rgb(filepath, arr_u8):
    """Write an (H, W, 3) uint8 array to an exact RGB PNG file."""
    h, w, c = arr_u8.shape
    assert c == 3
    raw = np.zeros((h, w * 3 + 1), dtype=np.uint8)
    raw[:, 1:] = arr_u8.reshape(h, w * 3)
    comp = zlib.compress(raw.tobytes(), level=9)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", comp)
        + _png_chunk(b"IEND", b"")
    )
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "wb") as f:
        f.write(png_bytes)


def tileable_noise(size, freq, seed):
    """Smoothstep bilinear periodic value noise in [0, 1]."""
    rng = np.random.default_rng(seed)
    grid = rng.random((freq, freq), dtype=np.float32)
    u = (np.arange(size, dtype=np.float32) / float(size)) * float(freq)
    i0 = np.floor(u).astype(np.int32) % freq
    i1 = (i0 + 1) % freq
    f = u - np.floor(u)
    f = f * f * (3.0 - 2.0 * f)
    v00 = grid[i0[:, None], i0[None, :]]
    v01 = grid[i0[:, None], i1[None, :]]
    v10 = grid[i1[:, None], i0[None, :]]
    v11 = grid[i1[:, None], i1[None, :]]
    fx = f[None, :]
    fy = f[:, None]
    top = v00 * (1.0 - fx) + v01 * fx
    bot = v10 * (1.0 - fx) + v11 * fx
    return top * (1.0 - fy) + bot * fy


def fbm_tileable(size, base_freq, octaves, seed, persistence=0.52):
    acc = np.zeros((size, size), dtype=np.float32)
    amp = 1.0
    total = 0.0
    freq = base_freq
    for k in range(octaves):
        acc += tileable_noise(size, min(freq, size // 2), seed + k * 97) * amp
        total += amp
        amp *= persistence
        freq *= 2
    return acc / max(total, 1e-6)


def height_to_normal_u8(height, strength=3.5):
    """Convert tileable heightfield in [0, 1] to OpenGL tangent-space normal uint8."""
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5 * strength
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5 * strength
    nx = -dx
    ny = dy
    nz = np.ones_like(height, dtype=np.float32)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    nx *= inv_len
    ny *= inv_len
    nz *= inv_len
    out = np.empty((height.shape[0], height.shape[1], 3), dtype=np.uint8)
    out[:, :, 0] = np.clip((nx * 0.5 + 0.5) * 255.0, 0.0, 255.0).astype(np.uint8)
    out[:, :, 1] = np.clip((ny * 0.5 + 0.5) * 255.0, 0.0, 255.0).astype(np.uint8)
    out[:, :, 2] = np.clip((nz * 0.5 + 0.5) * 255.0, 0.0, 255.0).astype(np.uint8)
    return out


def pack_rgb_u8(r, g, b):
    out = np.empty((r.shape[0], r.shape[1], 3), dtype=np.uint8)
    out[:, :, 0] = np.clip(r * 255.0, 0.0, 255.0).astype(np.uint8)
    out[:, :, 1] = np.clip(g * 255.0, 0.0, 255.0).astype(np.uint8)
    out[:, :, 2] = np.clip(b * 255.0, 0.0, 255.0).astype(np.uint8)
    return out


def _panel_grid_masks(size, nx, ny, seam_px=4):
    """Return seam mask [0..1], bevel ramp, and deterministic per-panel ID value."""
    yy, xx = np.mgrid[0:size, 0:size]
    cell_w = size / float(nx)
    cell_h = size / float(ny)
    gx = xx % cell_w
    gy = yy % cell_h
    dx = np.minimum(gx, cell_w - gx)
    dy = np.minimum(gy, cell_h - gy)
    dist = np.minimum(dx, dy)
    seam = np.clip(1.0 - dist / float(seam_px), 0.0, 1.0).astype(np.float32)
    edge_wear = np.clip(1.0 - np.abs(dist - seam_px * 1.4) / float(seam_px * 1.3), 0.0, 1.0).astype(np.float32)
    ix = np.floor(xx / cell_w).astype(np.int32)
    iy = np.floor(yy / cell_h).astype(np.int32)
    rng = np.random.default_rng(1101 + nx * 17 + ny * 31)
    lut = rng.random((ny, nx), dtype=np.float32)
    panel_val = lut[iy % ny, ix % nx]
    return seam, edge_wear, panel_val, dx, dy


def _rivet_mask(size, nx, ny, inset_px=14, spacing_px=32, rad_px=3.0):
    yy, xx = np.mgrid[0:size, 0:size]
    cell_w = size / float(nx)
    cell_h = size / float(ny)
    gx = xx % cell_w
    gy = yy % cell_h
    dx = np.minimum(gx, cell_w - gx)
    dy = np.minimum(gy, cell_h - gy)
    near_h = np.abs(dy - inset_px)
    near_v = np.abs(dx - inset_px)
    rx = np.abs(((gx + spacing_px * 0.5) % spacing_px) - spacing_px * 0.5)
    ry = np.abs(((gy + spacing_px * 0.5) % spacing_px) - spacing_px * 0.5)
    d_h = np.sqrt(near_h * near_h + rx * rx)
    d_v = np.sqrt(near_v * near_v + ry * ry)
    d = np.minimum(d_h, d_v)
    return np.clip(1.0 - d / rad_px, 0.0, 1.0).astype(np.float32)


def generate_all_textures():
    """Generate 7 bespoke 1K PBR texture sets into TEX_DIR and return file paths."""
    os.makedirs(TEX_DIR, exist_ok=True)
    S = TEX_SIZE
    tex = {}

    # Shared coordinate grids
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    u = xx / float(S)
    v = yy / float(S)

    # 1. fo_armor_dark: First Order brutalist dark slate/gunmetal structural armor
    n_big = fbm_tileable(S, 8, 5, 101)
    n_fine = fbm_tileable(S, 32, 4, 102)
    streaks = tileable_noise(S, 64, 103) * 0.6 + tileable_noise(S, 16, 104) * 0.4
    streaks = np.mean(
        np.stack([np.roll(streaks, k * 3, axis=0) for k in range(-3, 4)], axis=0),
        axis=0,
    )
    seam, wear, pval, _, _ = _panel_grid_masks(S, 4, 4, seam_px=5)
    seam2, _, _, _, _ = _panel_grid_masks(S, 8, 2, seam_px=3)
    seam_all = np.maximum(seam, seam2 * 0.7)
    rivets = _rivet_mask(S, 4, 4, inset_px=16, spacing_px=36, rad_px=3.4)
    frost_dust = np.clip((n_big * 0.65 + streaks * 0.35 - 0.66) * 3.5, 0.0, 1.0) * (0.35 + 0.65 * wear)

    base_v = 0.165 + (pval - 0.5) * 0.045 + (n_big - 0.5) * 0.045 + (n_fine - 0.5) * 0.025
    base_v = base_v - seam_all * 0.11 + wear * 0.045 - streaks * 0.03 + rivets * 0.02
    r = np.clip(base_v * 0.90 + frost_dust * 0.48, 0.04, 0.92)
    g = np.clip(base_v * 0.96 + frost_dust * 0.54, 0.04, 0.94)
    b = np.clip(base_v * 1.08 + frost_dust * 0.62, 0.05, 0.97)
    height = 0.55 - seam_all * 0.42 + rivets * 0.18 + (n_fine - 0.5) * 0.09 + frost_dust * 0.06
    ao = np.clip(1.0 - seam_all * 0.62 - streaks * 0.14 + wear * 0.05, 0.25, 1.0)
    rough = np.clip(0.46 + (n_big - 0.5) * 0.18 + streaks * 0.14 - wear * 0.18 + frost_dust * 0.22, 0.20, 0.88)
    metal = np.clip(0.76 - frost_dust * 0.65 - seam_all * 0.25 + wear * 0.15, 0.08, 0.94)

    tex["armor_dark"] = _save_pbr_set("fo_armor_dark", pack_rgb_u8(r, g, b), height_to_normal_u8(height, 14.0), pack_rgb_u8(ao, rough, metal))

    # 2. fo_tank_cladding: Cool light-to-mid cryo-insulated pressure vessel steel with frost bands
    n_t1 = fbm_tileable(S, 6, 5, 201)
    n_t2 = fbm_tileable(S, 28, 4, 202)
    seam_t, wear_t, pval_t, _, _ = _panel_grid_masks(S, 6, 4, seam_px=4)
    rivets_t = _rivet_mask(S, 6, 4, inset_px=12, spacing_px=28, rad_px=2.8)
    # Subtle dark First Order industrial identification stripe band near v=0.45..0.52
    stripe = ((v > 0.455) & (v < 0.515)).astype(np.float32)
    stripe_edge = ((np.abs(v - 0.455) < 0.008) | (np.abs(v - 0.515) < 0.008)).astype(np.float32)
    # Cryo condensation / rime patches
    rime = np.clip((n_t1 * 0.7 + n_t2 * 0.3 - 0.58) * 2.8, 0.0, 1.0)

    tv = 0.43 + (pval_t - 0.5) * 0.075 + (n_t1 - 0.5) * 0.065 + (n_t2 - 0.5) * 0.03
    tv = tv * (1.0 - stripe * 0.52) - seam_t * 0.19 + wear_t * 0.055 + rivets_t * 0.025
    tr = np.clip(tv * 0.89 + stripe_edge * 0.08 + rime * 0.34, 0.06, 0.95)
    tg = np.clip(tv * 0.95 + stripe_edge * 0.08 + rime * 0.39, 0.07, 0.96)
    tb = np.clip(tv * 1.05 + stripe_edge * 0.07 + rime * 0.44, 0.08, 0.98)
    th = 0.55 - seam_t * 0.38 + rivets_t * 0.16 + (n_t2 - 0.5) * 0.08 + rime * 0.08
    tao = np.clip(1.0 - seam_t * 0.58 - (1.0 - n_t1) * 0.12, 0.30, 1.0)
    trough = np.clip(0.38 + (n_t1 - 0.5) * 0.22 + stripe * 0.16 - wear_t * 0.14 + rime * 0.24, 0.18, 0.86)
    tmetal = np.clip(0.72 - stripe * 0.35 - rime * 0.58 - seam_t * 0.22 + wear_t * 0.16, 0.08, 0.92)

    tex["tank_cladding"] = _save_pbr_set("fo_tank_cladding", pack_rgb_u8(tr, tg, tb), height_to_normal_u8(th, 13.0), pack_rgb_u8(tao, trough, tmetal))

    # 3. fo_pipe_cryo: Insulated cryogenic manifold piping with dark lagging bands and heavy frost
    n_p1 = fbm_tileable(S, 10, 5, 301)
    n_p2 = fbm_tileable(S, 40, 3, 302)
    band_u = np.sin(u * math.pi * 16.0)
    lag_seam = np.clip((np.abs(band_u) - 0.92) / 0.08, 0.0, 1.0).astype(np.float32)
    clamp_band = ((np.abs(((v * 4.0) % 1.0) - 0.5) < 0.06)).astype(np.float32)
    frost_p = np.clip((n_p1 * 0.72 + n_p2 * 0.28 - 0.52) * 2.5, 0.0, 1.0) * (1.0 - clamp_band * 0.7)

    pv = 0.27 + (n_p1 - 0.5) * 0.06 + (n_p2 - 0.5) * 0.03 - lag_seam * 0.12 - clamp_band * 0.09
    pr = np.clip(pv * 0.84 + frost_p * 0.44, 0.05, 0.95)
    pg = np.clip(pv * 0.96 + frost_p * 0.52, 0.06, 0.97)
    pb = np.clip(pv * 1.12 + frost_p * 0.58, 0.08, 0.99)
    ph = 0.50 - lag_seam * 0.28 + clamp_band * 0.24 + (n_p2 - 0.5) * 0.10 + frost_p * 0.12
    pao = np.clip(1.0 - lag_seam * 0.45 - clamp_band * 0.15, 0.35, 1.0)
    prough = np.clip(0.34 + (n_p1 - 0.5) * 0.18 + frost_p * 0.20 - clamp_band * 0.12, 0.16, 0.85)
    pmetal = np.clip(0.80 - frost_p * 0.62 + clamp_band * 0.12, 0.10, 0.96)

    tex["pipe_cryo"] = _save_pbr_set("fo_pipe_cryo", pack_rgb_u8(pr, pg, pb), height_to_normal_u8(ph, 12.0), pack_rgb_u8(pao, prough, pmetal))

    # 4. fo_duracrete: Poured Starkiller brutalist duracrete with formwork seams and ice melt streaks
    n_c1 = fbm_tileable(S, 8, 6, 401)
    n_c2 = fbm_tileable(S, 48, 3, 402)
    seam_c, _, pval_c, _, _ = _panel_grid_masks(S, 4, 8, seam_px=3)
    tie_holes = _rivet_mask(S, 4, 8, inset_px=24, spacing_px=64, rad_px=4.5)
    melt = np.clip((tileable_noise(S, 24, 403) * 0.55 + n_c1 * 0.45 - 0.48) * 2.2, 0.0, 1.0)
    frost_c = np.clip((n_c1 - 0.62) * 3.0, 0.0, 1.0)

    cv = 0.28 + (pval_c - 0.5) * 0.05 + (n_c1 - 0.5) * 0.08 + (n_c2 - 0.5) * 0.05 - seam_c * 0.12 - tie_holes * 0.14 - melt * 0.05
    cr = np.clip(cv * 0.92 + frost_c * 0.42, 0.06, 0.92)
    cg = np.clip(cv * 0.96 + frost_c * 0.46, 0.06, 0.94)
    cb = np.clip(cv * 1.04 + frost_c * 0.52, 0.07, 0.97)
    ch = 0.52 - seam_c * 0.30 - tie_holes * 0.35 + (n_c2 - 0.5) * 0.22 + (n_c1 - 0.5) * 0.14
    cao = np.clip(1.0 - seam_c * 0.55 - tie_holes * 0.60 - melt * 0.18, 0.22, 1.0)
    crough = np.clip(0.84 + (n_c2 - 0.5) * 0.14 - melt * 0.26 - frost_c * 0.18, 0.38, 0.96)
    cmetal = np.full((S, S), 0.04, dtype=np.float32)

    tex["duracrete"] = _save_pbr_set("fo_duracrete", pack_rgb_u8(cr, cg, cb), height_to_normal_u8(ch, 16.0), pack_rgb_u8(cao, crough, cmetal))

    # 5. fo_catwalk_grate: Industrial bar grating + safety curb chevrons
    n_g = fbm_tileable(S, 16, 4, 501)
    bar_x = ((xx % 24.0) < 6.0).astype(np.float32)
    bar_y = ((yy % 32.0) < 5.0).astype(np.float32)
    frame_border = ((xx < 18.0) | (xx > S - 18.0) | (yy < 18.0) | (yy > S - 18.0)).astype(np.float32)
    grate = np.maximum(np.maximum(bar_x, bar_y), frame_border)
    # Subtle worn amber hazard edge band along outer border
    hazard_band = (((yy > 18.0) & (yy < 48.0)) | ((yy > S - 48.0) & (yy < S - 18.0))).astype(np.float32)
    chevron = ((((xx + yy) % 64.0) < 32.0)).astype(np.float32)
    haz_amber = hazard_band * chevron * grate * (0.55 + 0.45 * n_g)

    gv = 0.055 + grate * (0.24 + (n_g - 0.5) * 0.08)
    gr = np.clip(gv * 0.92 + haz_amber * 0.48, 0.03, 0.92)
    gg = np.clip(gv * 0.96 + haz_amber * 0.30, 0.03, 0.85)
    gb = np.clip(gv * 1.04 - haz_amber * 0.12, 0.03, 0.82)
    gh = 0.15 + grate * 0.72 + (n_g - 0.5) * 0.08
    gao = np.clip(0.20 + grate * 0.78, 0.18, 1.0)
    grough = np.clip(0.75 - grate * 0.36 + (n_g - 0.5) * 0.16, 0.24, 0.88)
    gmetal = np.clip(0.18 + grate * 0.70 - haz_amber * 0.45, 0.10, 0.92)

    tex["catwalk_grate"] = _save_pbr_set("fo_catwalk_grate", pack_rgb_u8(gr, gg, gb), height_to_normal_u8(gh, 18.0), pack_rgb_u8(gao, grough, gmetal))

    # 6. sk_snow_frost: Wind-carved Starkiller snow drifts and glazed frost rime
    n_s1 = fbm_tileable(S, 6, 5, 601)
    n_s2 = fbm_tileable(S, 24, 4, 602)
    n_s3 = tileable_noise(S, 128, 603)
    # Wind-carved sastrugi streaks angled across surface
    sastrugi = np.sin((u * 3.0 + v * 1.5 + n_s1 * 1.2) * math.pi * 2.0) * 0.5 + 0.5
    ice_patch = np.clip((n_s1 * 0.65 + sastrugi * 0.35 - 0.64) * 3.2, 0.0, 1.0)

    sr = np.clip(0.84 + (n_s1 - 0.5) * 0.09 + sastrugi * 0.05 - ice_patch * 0.14, 0.65, 0.98)
    sg = np.clip(0.89 + (n_s1 - 0.5) * 0.08 + sastrugi * 0.04 - ice_patch * 0.07, 0.72, 0.99)
    sb = np.clip(0.95 + (n_s1 - 0.5) * 0.06 + sastrugi * 0.03 + ice_patch * 0.02, 0.82, 1.00)
    sh = 0.50 + (n_s1 - 0.5) * 0.32 + sastrugi * 0.14 + (n_s2 - 0.5) * 0.14 + (n_s3 - 0.5) * 0.04
    sao = np.clip(0.82 + sastrugi * 0.12 + (n_s1 - 0.5) * 0.12, 0.62, 1.0)
    srough = np.clip(0.76 - ice_patch * 0.54 + (n_s3 - 0.5) * 0.12, 0.14, 0.92)
    smetal = np.zeros((S, S), dtype=np.float32)

    tex["snow_frost"] = _save_pbr_set("sk_snow_frost", pack_rgb_u8(sr, sg, sb), height_to_normal_u8(sh, 10.0), pack_rgb_u8(sao, srough, smetal))

    # 7. fo_cryo_dial: Glowing ice-blue cryogenic pressure gauge face & diagnostic readout
    cx = (u - 0.5) * 2.0
    cy = (v - 0.5) * 2.0
    rad = np.sqrt(cx * cx + cy * cy)
    ang = np.arctan2(cy, cx)
    ring_outer = np.exp(-((rad - 0.80) / 0.032) ** 2)
    ring_inner = np.exp(-((rad - 0.42) / 0.025) ** 2)
    core_glow = np.exp(-(rad / 0.24) ** 2)
    # 24 radial tick marks around the dial perimeter
    tick_wave = np.abs(np.cos(ang * 12.0))
    ticks = (tick_wave > 0.94).astype(np.float32) * ((rad > 0.54) & (rad < 0.76)).astype(np.float32)
    # Active cryo pressure arc (upper 250 deg)
    arc_mask = ((ang > -2.35) & (ang < 1.85)).astype(np.float32)
    arc_band = np.exp(-((rad - 0.65) / 0.055) ** 2) * arc_mask
    # Needle line at angle ~ 0.65 rad
    needle_ang = np.abs(((ang - 0.65 + math.pi) % (2.0 * math.pi)) - math.pi)
    needle = (needle_ang < 0.045).astype(np.float32) * ((rad > 0.08) & (rad < 0.74)).astype(np.float32)
    # Subtle horizontal scanlines
    scan = 0.88 + 0.12 * np.sin(yy * 0.75)

    em_i = np.clip((ring_outer * 0.85 + ring_inner * 0.55 + ticks * 0.95 + arc_band * 1.1 + core_glow * 0.75 + needle * 1.2) * scan, 0.0, 1.0)
    em_r = np.clip(em_i * 0.18 + needle * 0.65 + core_glow * 0.25, 0.0, 1.0)
    em_g = np.clip(em_i * 0.82 + core_glow * 0.20, 0.0, 1.0)
    em_b = np.clip(em_i * 1.00, 0.0, 1.0)
    dial_alb = pack_rgb_u8(0.03 + em_r * 0.25, 0.05 + em_g * 0.35, 0.08 + em_b * 0.45)
    dial_nrm = height_to_normal_u8(0.5 + ring_outer * 0.2 + ticks * 0.15, 6.0)
    dial_orm = pack_rgb_u8(np.ones((S, S), dtype=np.float32), np.full((S, S), 0.12, dtype=np.float32), np.full((S, S), 0.08, dtype=np.float32))
    dial_em = pack_rgb_u8(em_r, em_g, em_b)
    tex["cryo_dial"] = _save_pbr_set("fo_cryo_dial", dial_alb, dial_nrm, dial_orm, dial_em)

    # 8. fo_cryo_sight: Vertical calibrated liquid-cryo sight tube & telemetry bar
    bar_v = np.clip(1.0 - np.abs(u - 0.5) * 2.4, 0.0, 1.0) ** 0.7
    grad_ticks = (((yy % 36.0) < 6.0) & (np.abs(u - 0.5) < 0.32)).astype(np.float32)
    bubbles = tileable_noise(S, 32, 701) * 0.6 + tileable_noise(S, 64, 702) * 0.4
    fill_level = (v > 0.18).astype(np.float32)
    em_s = np.clip((bar_v * (0.65 + 0.35 * bubbles) * fill_level + grad_ticks * 0.9), 0.0, 1.0)
    sr_e = np.clip(em_s * 0.22 + grad_ticks * 0.45, 0.0, 1.0)
    sg_e = np.clip(em_s * 0.86, 0.0, 1.0)
    sb_e = np.clip(em_s * 1.00, 0.0, 1.0)
    sight_alb = pack_rgb_u8(0.04 + sr_e * 0.3, 0.08 + sg_e * 0.4, 0.12 + sb_e * 0.5)
    sight_nrm = height_to_normal_u8(0.5 + grad_ticks * 0.25 + bubbles * 0.12, 8.0)
    sight_orm = pack_rgb_u8(np.ones((S, S), dtype=np.float32), np.full((S, S), 0.10, dtype=np.float32), np.full((S, S), 0.05, dtype=np.float32))
    sight_em = pack_rgb_u8(sr_e, sg_e, sb_e)
    tex["cryo_sight"] = _save_pbr_set("fo_cryo_sight", sight_alb, sight_nrm, sight_orm, sight_em)

    # 9. fo_hazard_amber: Fresnel-ribbed First Order amber warning beacon lens
    fresnel = 0.5 + 0.5 * np.sin(v * math.pi * 24.0)
    v_ribs = 0.5 + 0.5 * np.sin(u * math.pi * 32.0)
    hot = np.clip(0.55 + 0.35 * fresnel + 0.12 * v_ribs, 0.0, 1.0)
    ar_e = np.clip(hot * 1.00, 0.0, 1.0)
    ag_e = np.clip(hot * 0.54 + fresnel * 0.18, 0.0, 1.0)
    ab_e = np.clip(hot * 0.08 + fresnel * 0.08, 0.0, 1.0)
    amb_alb = pack_rgb_u8(0.65 * ar_e, 0.32 * ag_e, 0.06 * ab_e)
    amb_nrm = height_to_normal_u8(0.5 + fresnel * 0.35 + v_ribs * 0.10, 10.0)
    amb_orm = pack_rgb_u8(np.ones((S, S), dtype=np.float32), np.full((S, S), 0.15, dtype=np.float32), np.full((S, S), 0.05, dtype=np.float32))
    amb_em = pack_rgb_u8(ar_e, ag_e, ab_e)
    tex["hazard_amber"] = _save_pbr_set("fo_hazard_amber", amb_alb, amb_nrm, amb_orm, amb_em)

    # 10. fo_thermal_slit: Dark baffled condenser core with narrow recessed thermal-amber slit coils
    n_th = fbm_tileable(S, 16, 4, 801)
    slit_wave = np.abs(np.sin(v * math.pi * 16.0))
    slit_lit = np.clip((slit_wave - 0.84) / 0.16, 0.0, 1.0).astype(np.float32) ** 1.4
    vert_baffle = (np.abs(np.sin(u * math.pi * 12.0)) > 0.22).astype(np.float32)
    slit_glow = slit_lit * vert_baffle * (0.70 + 0.30 * n_th)
    th_alb = pack_rgb_u8(
        np.clip(0.06 + slit_glow * 0.55, 0.03, 0.95),
        np.clip(0.07 + slit_glow * 0.26, 0.03, 0.80),
        np.clip(0.08 + slit_glow * 0.06, 0.04, 0.65),
    )
    th_nrm = height_to_normal_u8(0.65 - slit_lit * 0.45 + vert_baffle * 0.18, 12.0)
    th_orm = pack_rgb_u8(
        np.clip(0.35 + (1.0 - slit_lit) * 0.55, 0.25, 1.0),
        np.clip(0.52 - slit_lit * 0.25, 0.20, 0.85),
        np.clip(0.75 - slit_lit * 0.55, 0.15, 0.90),
    )
    th_em = pack_rgb_u8(
        np.clip(slit_glow * 1.00, 0.0, 1.0),
        np.clip(slit_glow * 0.42, 0.0, 1.0),
        np.clip(slit_glow * 0.08, 0.0, 1.0),
    )
    tex["thermal_slit"] = _save_pbr_set("fo_thermal_slit", th_alb, th_nrm, th_orm, th_em)

    return tex


def _save_pbr_set(prefix, albedo_u8, normal_u8, orm_u8, emissive_u8=None):
    paths = {}
    p_alb = os.path.join(TEX_DIR, f"{prefix}_albedo.png")
    p_nrm = os.path.join(TEX_DIR, f"{prefix}_normal.png")
    p_orm = os.path.join(TEX_DIR, f"{prefix}_orm.png")
    save_png_rgb(p_alb, albedo_u8)
    save_png_rgb(p_nrm, normal_u8)
    save_png_rgb(p_orm, orm_u8)
    paths["albedo"] = p_alb
    paths["normal"] = p_nrm
    paths["orm"] = p_orm
    if emissive_u8 is not None:
        p_em = os.path.join(TEX_DIR, f"{prefix}_emissive.png")
        save_png_rgb(p_em, emissive_u8)
        paths["emissive"] = p_em
    return paths


# ---------------------------------------------------------------------------
# Blender Material Construction (Blender 4.2 - 5.3 Compatible + Packed PBR)
# ---------------------------------------------------------------------------

def _get_or_create_gltf_ao_group():
    name = "glTF Material Output"
    if name in bpy.data.node_groups:
        return bpy.data.node_groups[name]
    ng = bpy.data.node_groups.new(name, "ShaderNodeTree")
    if hasattr(ng, "interface"):
        ng.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    return ng


def _load_and_pack(filepath, colorspace):
    img = bpy.data.images.load(filepath, check_existing=True)
    try:
        img.colorspace_settings.name = colorspace
    except Exception:
        pass
    try:
        img.pack()
    except Exception:
        pass
    return img


def build_pbr_material(name, tex_paths, normal_strength=0.95, emission_strength=0.0, coat_weight=0.0, coat_roughness=0.15):
    mat = bpy.data.materials.new(name=name)
    if mat.node_tree is None and hasattr(mat, "use_nodes"):
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (520, 0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (200, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Albedo
    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.location = (-360, 260)
    tex_alb.image = _load_and_pack(tex_paths["albedo"], "sRGB")
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    # ORM (R=AO, G=Roughness, B=Metallic)
    tex_orm = nt.nodes.new("ShaderNodeTexImage")
    tex_orm.location = (-360, -20)
    tex_orm.image = _load_and_pack(tex_paths["orm"], "Non-Color")

    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-80, -20)
    nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    # glTF AO output hook
    ao_group = nt.nodes.new("ShaderNodeGroup")
    ao_group.node_tree = _get_or_create_gltf_ao_group()
    ao_group.location = (200, -340)
    if "Occlusion" in ao_group.inputs:
        nt.links.new(sep.outputs["Red"], ao_group.inputs["Occlusion"])

    # Normal Map
    tex_nrm = nt.nodes.new("ShaderNodeTexImage")
    tex_nrm.location = (-360, -300)
    tex_nrm.image = _load_and_pack(tex_paths["normal"], "Non-Color")

    nrm_node = nt.nodes.new("ShaderNodeNormalMap")
    nrm_node.location = (-80, -300)
    nrm_node.inputs["Strength"].default_value = normal_strength
    nt.links.new(tex_nrm.outputs["Color"], nrm_node.inputs["Color"])
    nt.links.new(nrm_node.outputs["Normal"], bsdf.inputs["Normal"])

    # Optional Emission
    if "emissive" in tex_paths and emission_strength > 0.0:
        tex_em = nt.nodes.new("ShaderNodeTexImage")
        tex_em.location = (-360, -560)
        tex_em.image = _load_and_pack(tex_paths["emissive"], "sRGB")
        if "Emission Color" in bsdf.inputs:
            nt.links.new(tex_em.outputs["Color"], bsdf.inputs["Emission Color"])
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = emission_strength

    # Optional Clearcoat (frost glint / glass)
    if coat_weight > 0.0 and "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat_weight
        if "Coat Roughness" in bsdf.inputs:
            bsdf.inputs["Coat Roughness"].default_value = coat_roughness

    return mat


def build_materials(tex_dict):
    mats = {}
    mats["armor_dark"] = build_pbr_material("MAT_FO_Armor_Dark", tex_dict["armor_dark"], normal_strength=0.95)
    mats["tank_cladding"] = build_pbr_material("MAT_FO_Tank_Cladding", tex_dict["tank_cladding"], normal_strength=0.90)
    mats["pipe_cryo"] = build_pbr_material("MAT_FO_Pipe_Cryo", tex_dict["pipe_cryo"], normal_strength=0.88, coat_weight=0.18, coat_roughness=0.22)
    mats["duracrete"] = build_pbr_material("MAT_FO_Duracrete", tex_dict["duracrete"], normal_strength=1.00)
    mats["catwalk_grate"] = build_pbr_material("MAT_FO_Catwalk_Grate", tex_dict["catwalk_grate"], normal_strength=1.05)
    mats["snow_frost"] = build_pbr_material("MAT_SK_Snow_Frost", tex_dict["snow_frost"], normal_strength=0.72, coat_weight=0.28, coat_roughness=0.20)
    mats["cryo_dial"] = build_pbr_material("MAT_FO_Cryo_Dial", tex_dict["cryo_dial"], normal_strength=0.45, emission_strength=7.5, coat_weight=0.65, coat_roughness=0.06)
    mats["cryo_sight"] = build_pbr_material("MAT_FO_Cryo_Sight", tex_dict["cryo_sight"], normal_strength=0.45, emission_strength=6.8, coat_weight=0.70, coat_roughness=0.05)
    mats["hazard_amber"] = build_pbr_material("MAT_FO_Hazard_Amber", tex_dict["hazard_amber"], normal_strength=0.65, emission_strength=11.0, coat_weight=0.55, coat_roughness=0.10)
    mats["vent_amber"] = build_pbr_material("MAT_FO_Vent_Amber", tex_dict["thermal_slit"], normal_strength=0.85, emission_strength=2.8)
    return mats


# ---------------------------------------------------------------------------
# High-Craft BMesh Architectural Geometry Builder
# ---------------------------------------------------------------------------

class GeoBuilder:
    """Multi-material BMesh builder with automatic box/cylindrical UV mapping."""

    def __init__(self, name, mat_list):
        self.name = name
        self.mat_list = list(mat_list)
        self.mat_map = {m.name: i for i, m in enumerate(self.mat_list)}
        self.bm = bmesh.new()
        self.uv_layer = self.bm.loops.layers.uv.new("UVMap")

    def mid(self, mat):
        return self.mat_map[mat.name]

    def _assign_box_uvs(self, faces, uv_scale=0.12):
        uv_l = self.uv_layer
        for f in faces:
            f.normal_update()
            n = f.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for loop in f.loops:
                co = loop.vert.co
                if az >= ax and az >= ay:
                    loop[uv_l].uv = (co.x * uv_scale, co.y * uv_scale)
                elif ax >= ay:
                    loop[uv_l].uv = (co.y * uv_scale, co.z * uv_scale)
                else:
                    loop[uv_l].uv = (co.x * uv_scale, co.z * uv_scale)

    def _make_face(self, verts, mat_idx, smooth=False):
        try:
            f = self.bm.faces.new(verts)
            f.material_index = mat_idx
            f.smooth = smooth
            return f
        except ValueError:
            return None

    def add_box(self, center, size, mat, bevel=0.0, uv_scale=0.12, rot_euler=None):
        """Add an optionally beveled solid box (real chamfered edges, never flat placeholders)."""
        cx, cy, cz = center
        sx, sy, sz = size
        hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
        if rot_euler is not None:
            rot_m = Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        else:
            rot_m = Matrix.Identity(4)
        xform = Matrix.Translation((cx, cy, cz)) @ rot_m

        # Build either directly chamfered or plain box
        b = min(bevel, min(hx, hy, hz) * 0.42)
        if b > 0.002:
            # 12-edge chamfered prism via bmesh cube + bevel op on isolated geom
            ret = bmesh.ops.create_cube(self.bm, size=1.0)
            verts = ret["verts"]
            for v in verts:
                v.co.x *= sx
                v.co.y *= sy
                v.co.z *= sz
            edges = list({e for v in verts for e in v.link_edges})
            bev = bmesh.ops.bevel(
                self.bm,
                geom=edges,
                offset=b,
                offset_type="OFFSET",
                segments=1,
                profile=0.5,
                affect="EDGES",
                clamp_overlap=True,
            )
            all_verts = {v for v in verts if v.is_valid}
            for v in bev.get("verts", []):
                if v.is_valid:
                    all_verts.add(v)
            for f in bev.get("faces", []):
                if f.is_valid:
                    for v in f.verts:
                        if v.is_valid:
                            all_verts.add(v)
            for v in all_verts:
                v.co = xform @ v.co
            faces = list({f for v in all_verts for f in v.link_faces if f.is_valid})
        else:
            corners = [
                (-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
                (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz),
            ]
            vs = [self.bm.verts.new(xform @ Vector(c)) for c in corners]
            quads = [
                (0, 3, 2, 1), (4, 5, 6, 7),
                (0, 1, 5, 4), (2, 3, 7, 6),
                (1, 2, 6, 5), (3, 0, 4, 7),
            ]
            faces = []
            m_idx = self.mid(mat)
            for q in quads:
                f = self._make_face([vs[i] for i in q], m_idx, smooth=False)
                if f:
                    faces.append(f)
            self._assign_box_uvs(faces, uv_scale)
            return faces

        m_idx = self.mid(mat)
        for f in faces:
            f.material_index = m_idx
            f.smooth = False
        self._assign_box_uvs(faces, uv_scale)
        return faces

    def add_battered_prism(self, bot_xy, top_xy, z0, z1, mat, uv_scale=0.10, cap_bottom=True, cap_top=True):
        """Sloped First Order brutalist prism connecting bottom polygon to top polygon."""
        n = len(bot_xy)
        assert n == len(top_xy) and n >= 3
        m_idx = self.mid(mat)
        vb = [self.bm.verts.new((p[0], p[1], z0)) for p in bot_xy]
        vt = [self.bm.verts.new((p[0], p[1], z1)) for p in top_xy]
        faces = []
        for i in range(n):
            j = (i + 1) % n
            f = self._make_face([vb[i], vb[j], vt[j], vt[i]], m_idx, smooth=False)
            if f:
                faces.append(f)
        if cap_bottom:
            f = self._make_face(list(reversed(vb)), m_idx, smooth=False)
            if f:
                faces.append(f)
        if cap_top:
            f = self._make_face(vt, m_idx, smooth=False)
            if f:
                faces.append(f)
        self._assign_box_uvs(faces, uv_scale)
        return faces

    def add_chamfered_octagon_frustum(self, center_xy, rx0, ry0, rx1, ry1, z0, z1, cham0, cham1, mat, uv_scale=0.08, cap_bottom=True, cap_top=True):
        """First Order 8-sided chamfered rectangular monolith / foundation plinth."""
        cx, cy = center_xy

        def oct_pts(rx, ry, c):
            c = min(c, min(rx, ry) * 0.45)
            return [
                (cx - rx + c, cy - ry),
                (cx + rx - c, cy - ry),
                (cx + rx, cy - ry + c),
                (cx + rx, cy + ry - c),
                (cx + rx - c, cy + ry),
                (cx - rx + c, cy + ry),
                (cx - rx, cy + ry - c),
                (cx - rx, cy - ry + c),
            ]

        return self.add_battered_prism(
            oct_pts(rx0, ry0, cham0),
            oct_pts(rx1, ry1, cham1),
            z0, z1, mat, uv_scale=uv_scale, cap_bottom=cap_bottom, cap_top=cap_top
        )

    def add_beam(self, p0, p1, width, height, mat, uv_scale=0.22):
        """Oriented structural beam from p0 to p1."""
        v0 = Vector(p0)
        v1 = Vector(p1)
        d = v1 - v0
        length = d.length
        if length < 1e-4:
            return []
        z_axis = d.normalized()
        up_ref = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.94 else Vector((1.0, 0.0, 0.0))
        x_axis = up_ref.cross(z_axis).normalized()
        y_axis = z_axis.cross(x_axis).normalized()
        hw, hh = width * 0.5, height * 0.5
        c_pts = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
        vb = [self.bm.verts.new(v0 + x_axis * a + y_axis * b) for a, b in c_pts]
        vt = [self.bm.verts.new(v1 + x_axis * a + y_axis * b) for a, b in c_pts]
        m_idx = self.mid(mat)
        faces = []
        for i in range(4):
            j = (i + 1) % 4
            f = self._make_face([vb[i], vb[j], vt[j], vt[i]], m_idx, smooth=False)
            if f:
                faces.append(f)
        for cap in (list(reversed(vb)), vt):
            f = self._make_face(cap, m_idx, smooth=False)
            if f:
                faces.append(f)
        self._assign_box_uvs(faces, uv_scale)
        return faces

    def add_lathe_axis(self, origin, axis_dir, profile, segs=32, mat=None, cap_start=True, cap_end=True, uv_scale=0.14, flat_radial_faces=True, full_dial_uv_end=False):
        """
        Revolve a list of (t, r) profile points around an arbitrary axis.
        segs MUST be >= 24.
        Radial flange steps (where dt is near zero) are set flat-shaded for crisp specular lips;
        curved cylindrical/conical bands are smooth-shaded around the circumference.
        """
        assert segs >= 24
        orig = Vector(origin)
        ax = Vector(axis_dir).normalized()
        ref = Vector((0.0, 0.0, 1.0)) if abs(ax.z) < 0.92 else Vector((1.0, 0.0, 0.0))
        u_dir = ref.cross(ax).normalized()
        v_dir = ax.cross(u_dir).normalized()

        m_idx = self.mid(mat)
        uv_l = self.uv_layer
        rings = []
        angles = [2.0 * math.pi * k / float(segs) for k in range(segs)]
        cos_a = [math.cos(a) for a in angles]
        sin_a = [math.sin(a) for a in angles]

        # Track cumulative arc length for seamless cylindrical V UV
        arc_s = [0.0]
        for i in range(1, len(profile)):
            dt = profile[i][0] - profile[i - 1][0]
            dr = profile[i][1] - profile[i - 1][1]
            arc_s.append(arc_s[-1] + math.hypot(dt, dr))

        for t, r in profile:
            if r <= 1e-5:
                rings.append([self.bm.verts.new(orig + ax * t)])
            else:
                ring = []
                center = orig + ax * t
                for k in range(segs):
                    p = center + (u_dir * cos_a[k] + v_dir * sin_a[k]) * r
                    ring.append(self.bm.verts.new(p))
                rings.append(ring)

        faces = []
        for i in range(len(profile) - 1):
            t0, r0 = profile[i]
            t1, r1 = profile[i + 1]
            ring0 = rings[i]
            ring1 = rings[i + 1]
            dt = abs(t1 - t0)
            dr = abs(r1 - r0)
            # Determine if this strip is a flat radial flange lip
            is_radial_lip = flat_radial_faces and (dt < 0.02 and dr > 0.03)
            smooth_strip = not is_radial_lip
            r_avg = max(0.25, 0.5 * (r0 + r1))
            circum = 2.0 * math.pi * r_avg

            if len(ring0) == 1 and len(ring1) == segs:
                c_vert = ring0[0]
                for k in range(segs):
                    k2 = (k + 1) % segs
                    f = self._make_face([c_vert, ring1[k2], ring1[k]], m_idx, smooth=smooth_strip)
                    if f:
                        faces.append(f)
                        u0 = (k / float(segs)) * circum * uv_scale
                        u1 = ((k + 1) / float(segs)) * circum * uv_scale
                        f.loops[0][uv_l].uv = (0.5 * (u0 + u1), arc_s[i] * uv_scale)
                        f.loops[1][uv_l].uv = (u1, arc_s[i + 1] * uv_scale)
                        f.loops[2][uv_l].uv = (u0, arc_s[i + 1] * uv_scale)
            elif len(ring0) == segs and len(ring1) == 1:
                c_vert = ring1[0]
                for k in range(segs):
                    k2 = (k + 1) % segs
                    f = self._make_face([ring0[k], ring0[k2], c_vert], m_idx, smooth=smooth_strip)
                    if f:
                        faces.append(f)
                        u0 = (k / float(segs)) * circum * uv_scale
                        u1 = ((k + 1) / float(segs)) * circum * uv_scale
                        f.loops[0][uv_l].uv = (u0, arc_s[i] * uv_scale)
                        f.loops[1][uv_l].uv = (u1, arc_s[i] * uv_scale)
                        f.loops[2][uv_l].uv = (0.5 * (u0 + u1), arc_s[i + 1] * uv_scale)
            elif len(ring0) == segs and len(ring1) == segs:
                for k in range(segs):
                    k2 = (k + 1) % segs
                    f = self._make_face([ring0[k], ring0[k2], ring1[k2], ring1[k]], m_idx, smooth=smooth_strip)
                    if f:
                        faces.append(f)
                        u0 = (k / float(segs)) * circum * uv_scale
                        u1 = ((k + 1) / float(segs)) * circum * uv_scale
                        v0_uv = arc_s[i] * uv_scale
                        v1_uv = arc_s[i + 1] * uv_scale
                        f.loops[0][uv_l].uv = (u0, v0_uv)
                        f.loops[1][uv_l].uv = (u1, v0_uv)
                        f.loops[2][uv_l].uv = (u1, v1_uv)
                        f.loops[3][uv_l].uv = (u0, v1_uv)

        if cap_start and len(rings[0]) == segs and profile[0][1] > 1e-4:
            f = self._make_face(list(reversed(rings[0])), m_idx, smooth=False)
            if f:
                faces.append(f)
                for k, loop in enumerate(f.loops):
                    idx = (segs - 1 - k) % segs
                    loop[uv_l].uv = (0.5 + 0.48 * cos_a[idx], 0.5 + 0.48 * sin_a[idx])

        if cap_end and len(rings[-1]) == segs and profile[-1][1] > 1e-4:
            f = self._make_face(list(rings[-1]), m_idx, smooth=False)
            if f:
                faces.append(f)
                scale_r = 0.48 if full_dial_uv_end else (profile[-1][1] * uv_scale)
                for k, loop in enumerate(f.loops):
                    loop[uv_l].uv = (0.5 + scale_r * cos_a[k], 0.5 + scale_r * sin_a[k])

        return faces

    def add_cylinder_between(self, p0, p1, r0, r1=None, segs=24, mat=None, cap_start=True, cap_end=True, uv_scale=0.22):
        assert segs >= 24
        if r1 is None:
            r1 = r0
        v0 = Vector(p0)
        v1 = Vector(p1)
        d = v1 - v0
        L = d.length
        if L < 1e-4:
            return []
        return self.add_lathe_axis(
            v0, d / L, [(0.0, r0), (L, r1)],
            segs=segs, mat=mat, cap_start=cap_start, cap_end=cap_end, uv_scale=uv_scale
        )

    def add_swept_pipe(self, waypoints, radius, segs=24, mat_pipe=None, mat_flange=None, bend_radius=None, bend_steps=8, add_end_flanges=True, add_joint_flanges=True, bolt_count=8, uv_scale=0.24):
        """
        Smooth 3D curved pipe with circular fillet bends (zero sharp miters!),
        twist-free parallel transport frame, >=24 segments, and bolted collar flanges.
        """
        assert segs >= 24
        pts = [Vector(p) for p in waypoints]
        if len(pts) < 2:
            return
        if bend_radius is None:
            bend_radius = radius * 2.1

        # Generate smooth filleted polyline + record flange locations (pos, tangent)
        dense = [pts[0]]
        flange_locs = []
        if add_end_flanges:
            t_start = (pts[1] - pts[0]).normalized()
            flange_locs.append((pts[0] + t_start * (radius * 0.28), t_start))

        for i in range(1, len(pts) - 1):
            p_prev = pts[i - 1]
            p_curr = pts[i]
            p_next = pts[i + 1]
            v_in = p_curr - p_prev
            v_out = p_next - p_curr
            l_in = v_in.length
            l_out = v_out.length
            if l_in < 1e-4 or l_out < 1e-4:
                continue
            d_in = v_in / l_in
            d_out = v_out / l_out
            dot_val = max(-0.999, min(0.999, d_in.dot(d_out)))
            if dot_val > 0.998:
                dense.append(p_curr)
                continue
            # Clamp fillet trim distance safely to 42% of shorter leg
            trim = min(bend_radius, l_in * 0.42, l_out * 0.42)
            a_pt = p_curr - d_in * trim
            b_pt = p_curr + d_out * trim
            if add_joint_flanges and trim > radius * 0.65:
                flange_locs.append((a_pt - d_in * (radius * 0.18), d_in))
                flange_locs.append((b_pt + d_out * (radius * 0.18), d_out))
            # Quadratic Bezier bend curve from a_pt -> p_curr -> b_pt
            for s in range(bend_steps + 1):
                u_t = s / float(bend_steps)
                om = 1.0 - u_t
                q = a_pt * (om * om) + p_curr * (2.0 * om * u_t) + b_pt * (u_t * u_t)
                if (q - dense[-1]).length > 1e-3:
                    dense.append(q)

        if (pts[-1] - dense[-1]).length > 1e-3:
            dense.append(pts[-1])
        if add_end_flanges:
            t_end = (pts[-1] - pts[-2]).normalized()
            flange_locs.append((pts[-1] - t_end * (radius * 0.28), t_end))

        # Compute twist-free parallel transport frames along dense curve
        tangents = []
        for i in range(len(dense)):
            if i == 0:
                t = (dense[1] - dense[0]).normalized()
            elif i == len(dense) - 1:
                t = (dense[-1] - dense[-2]).normalized()
            else:
                t = (dense[i + 1] - dense[i - 1]).normalized()
            tangents.append(t)

        ref = Vector((0.0, 0.0, 1.0)) if abs(tangents[0].z) < 0.9 else Vector((1.0, 0.0, 0.0))
        norm0 = ref.cross(tangents[0]).normalized()
        binorm0 = tangents[0].cross(norm0).normalized()
        frames = [(norm0, binorm0)]

        for i in range(1, len(dense)):
            t_prev = tangents[i - 1]
            t_curr = tangents[i]
            n_prev, _ = frames[-1]
            axis = t_prev.cross(t_curr)
            al = axis.length
            if al > 1e-6:
                ang = math.acos(max(-1.0, min(1.0, t_prev.dot(t_curr))))
                rot = Matrix.Rotation(ang, 3, axis / al)
                n_curr = (rot @ n_prev).normalized()
            else:
                n_curr = n_prev.copy()
            # Re-orthogonalize
            n_curr = (n_curr - t_curr * n_curr.dot(t_curr)).normalized()
            b_curr = t_curr.cross(n_curr).normalized()
            frames.append((n_curr, b_curr))

        # Create rings along curve
        m_idx = self.mid(mat_pipe)
        uv_l = self.uv_layer
        angles = [2.0 * math.pi * k / float(segs) for k in range(segs)]
        cos_a = [math.cos(a) for a in angles]
        sin_a = [math.sin(a) for a in angles]
        circum = 2.0 * math.pi * radius

        rings = []
        cum_len = [0.0]
        for i, p in enumerate(dense):
            if i > 0:
                cum_len.append(cum_len[-1] + (dense[i] - dense[i - 1]).length)
            n_vec, b_vec = frames[i]
            ring = []
            for k in range(segs):
                v_pos = p + (n_vec * cos_a[k] + b_vec * sin_a[k]) * radius
                ring.append(self.bm.verts.new(v_pos))
            rings.append(ring)

        for i in range(len(rings) - 1):
            r0 = rings[i]
            r1 = rings[i + 1]
            v0_uv = cum_len[i] * uv_scale
            v1_uv = cum_len[i + 1] * uv_scale
            for k in range(segs):
                k2 = (k + 1) % segs
                f = self._make_face([r0[k], r0[k2], r1[k2], r1[k]], m_idx, smooth=True)
                if f:
                    u0 = (k / float(segs)) * circum * uv_scale
                    u1 = ((k + 1) / float(segs)) * circum * uv_scale
                    f.loops[0][uv_l].uv = (u0, v0_uv)
                    f.loops[1][uv_l].uv = (u1, v0_uv)
                    f.loops[2][uv_l].uv = (u1, v1_uv)
                    f.loops[3][uv_l].uv = (u0, v1_uv)

        # End caps with clean box UVs
        cap_faces = []
        f0 = self._make_face(list(reversed(rings[0])), m_idx, smooth=False)
        f1 = self._make_face(list(rings[-1]), m_idx, smooth=False)
        if f0:
            cap_faces.append(f0)
        if f1:
            cap_faces.append(f1)
        if cap_faces:
            self._assign_box_uvs(cap_faces, uv_scale)

        # Add beveled bolted collar flanges along pipe
        f_mat = mat_flange if mat_flange is not None else mat_pipe
        fl_r = radius * 1.28
        fl_w = max(0.18, radius * 0.34)
        for fpos, ftan in flange_locs:
            self.add_flange_collar(fpos, ftan, radius * 0.96, fl_r, fl_w, segs=segs, mat=f_mat, bolt_count=bolt_count)

    def add_flange_collar(self, center, axis_dir, r_inner, r_outer, width, segs=24, mat=None, bolt_count=8):
        """Beveled mechanical pipe flange ring with perimeter bolt bosses."""
        hw = width * 0.5
        ch = min(width * 0.22, (r_outer - r_inner) * 0.32)
        prof = [
            (-hw, r_inner),
            (-hw, r_outer - ch),
            (-hw + ch, r_outer),
            (hw - ch, r_outer),
            (hw, r_outer - ch),
            (hw, r_inner),
        ]
        self.add_lathe_axis(center, axis_dir, prof, segs=segs, mat=mat, cap_start=False, cap_end=False, uv_scale=0.35)
        if bolt_count > 0 and r_outer > 0.35:
            ax = Vector(axis_dir).normalized()
            ref = Vector((0.0, 0.0, 1.0)) if abs(ax.z) < 0.9 else Vector((1.0, 0.0, 0.0))
            u_d = ref.cross(ax).normalized()
            v_d = ax.cross(u_d).normalized()
            r_bolt_ring = r_inner + (r_outer - r_inner) * 0.58
            b_size = max(0.055, (r_outer - r_inner) * 0.28)
            for k in range(bolt_count):
                a = 2.0 * math.pi * k / float(bolt_count)
                b_pos = Vector(center) + (u_d * math.cos(a) + v_d * math.sin(a)) * r_bolt_ring
                self.add_beam(
                    b_pos - ax * (hw + b_size * 0.65),
                    b_pos + ax * (hw + b_size * 0.65),
                    b_size, b_size, mat, uv_scale=0.5
                )

    def add_valve_handwheel(self, center, axis_dir, radius, mat_steel, mat_accent):
        """24-segment industrial cryo valve stem, torus wheel rim, and 4 spokes."""
        ax = Vector(axis_dir).normalized()
        c = Vector(center)
        ref = Vector((0.0, 0.0, 1.0)) if abs(ax.z) < 0.9 else Vector((1.0, 0.0, 0.0))
        u_d = ref.cross(ax).normalized()
        v_d = ax.cross(u_d).normalized()
        # Stem
        self.add_cylinder_between(c - ax * (radius * 0.9), c + ax * (radius * 0.2), radius * 0.22, radius * 0.16, segs=24, mat=mat_steel)
        # Rim built as closed 24-segment circular sweep of tube_r
        ring_segs = 24
        tube_segs = 8
        tube_r = radius * 0.12
        m_idx = self.mid(mat_accent)
        rings = []
        for i in range(ring_segs):
            a = 2.0 * math.pi * i / float(ring_segs)
            rad_dir = u_d * math.cos(a) + v_d * math.sin(a)
            p_ring = c + rad_dir * radius
            ring = []
            for j in range(tube_segs):
                b = 2.0 * math.pi * j / float(tube_segs)
                vp = p_ring + (rad_dir * math.cos(b) + ax * math.sin(b)) * tube_r
                ring.append(self.bm.verts.new(vp))
            rings.append(ring)
        faces = []
        for i in range(ring_segs):
            i2 = (i + 1) % ring_segs
            for j in range(tube_segs):
                j2 = (j + 1) % tube_segs
                f = self._make_face([rings[i][j], rings[i2][j], rings[i2][j2], rings[i][j2]], m_idx, smooth=True)
                if f:
                    faces.append(f)
        self._assign_box_uvs(faces, 0.5)
        # 4 Spokes
        for k in range(4):
            a = 0.5 * math.pi * k
            rad_dir = u_d * math.cos(a) + v_d * math.sin(a)
            self.add_beam(c, c + rad_dir * radius, radius * 0.11, radius * 0.11, mat_steel)

    def add_sculpted_snow_drift(self, center, radii, mat_snow, seed=1, segs_u=24, segs_v=8, wind_bias=(0.15, -0.10)):
        """Organic wind-sculpted snow mound with smooth feathered skirt and windward drift bias."""
        cx, cy, cz = center
        rx, ry, rz = radii
        m_idx = self.mid(mat_snow)
        uv_l = self.uv_layer
        rng = np.random.default_rng(seed)
        ph1, ph2, ph3 = rng.random(3) * math.pi * 2.0
        wx, wy = wind_bias

        # Build concentric rings from skirt (v=0) up to apex (v=segs_v)
        rings = []
        for iv in range(segs_v):
            phi = (iv / float(segs_v)) * (math.pi * 0.5)
            r_ring = math.cos(phi)
            z_base = math.sin(phi)
            ring = []
            for iu in range(segs_u):
                th = 2.0 * math.pi * iu / float(segs_u)
                ca, sa = math.cos(th), math.sin(th)
                # Organic edge undulation
                undul = (
                    1.0
                    + 0.14 * math.sin(th * 2.0 + ph1)
                    + 0.08 * math.cos(th * 3.0 + ph2)
                    + 0.05 * math.sin(th * 5.0 + ph3)
                )
                # Windward skew
                skew_x = wx * rz * z_base
                skew_y = wy * rz * z_base
                px = cx + ca * rx * r_ring * undul + skew_x
                py = cy + sa * ry * r_ring * undul + skew_y
                ripple = 1.0 + 0.12 * math.sin(th * 3.0 + phi * 4.0 + ph2) * math.sin(phi * 2.0)
                pz = cz + rz * (z_base ** 0.85) * ripple
                if iv == 0:
                    pz = cz - 0.12  # tuck edge slightly into ground/roof to avoid floating
                ring.append(self.bm.verts.new((px, py, pz)))
            rings.append(ring)

        apex = self.bm.verts.new((cx + wx * rz, cy + wy * rz, cz + rz * 1.02))
        faces = []
        for iv in range(segs_v - 1):
            for iu in range(segs_u):
                iu2 = (iu + 1) % segs_u
                f = self._make_face([rings[iv][iu], rings[iv][iu2], rings[iv + 1][iu2], rings[iv + 1][iu]], m_idx, smooth=True)
                if f:
                    faces.append(f)
        for iu in range(segs_u):
            iu2 = (iu + 1) % segs_u
            f = self._make_face([rings[-1][iu], rings[-1][iu2], apex], m_idx, smooth=True)
            if f:
                faces.append(f)
        # Planar top-down UVs for seamless snow
        for f in faces:
            for loop in f.loops:
                co = loop.vert.co
                loop[uv_l].uv = (co.x * 0.14, co.y * 0.14)
        return faces

    def finalize_object(self, collection, recalc_normals=True):
        if recalc_normals:
            bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces)
        bmesh.ops.triangulate(self.bm, faces=self.bm.faces)
        mesh = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(mesh)
        self.bm.free()
        for m in self.mat_list:
            mesh.materials.append(m)
        mesh.update()
        obj = bpy.data.objects.new(self.name, mesh)
        collection.objects.link(obj)
        return obj


# ---------------------------------------------------------------------------
# Complex Subsystems (TFA / Battlefront II AAA Starkiller Cryo Silo)
# ---------------------------------------------------------------------------

def build_foundation_and_skirt(mats, collection):
    """
    Brutalist First Order reinforced duracrete foundation pad & -8.0m embed skirt.
    Footprint: ~71.6m wide (X: -35.8..+35.8) x ~45.6m deep (Y: -22.8..+22.8).
    Z: -8.0m skirt bottom, 0.0m ground pad interface, +1.4m main armored work deck.
    """
    gb = GeoBuilder("SK_Foundation_Plinth", [mats["duracrete"], mats["armor_dark"], mats["catwalk_grate"]])

    # 1. Deep battered terrain embed skirt (-8.0m to 0.0m)
    gb.add_chamfered_octagon_frustum(
        (0.0, 0.0), 35.8, 22.8, 34.4, 21.4, -8.0, 0.0, 4.8, 4.2, mats["duracrete"], uv_scale=0.06
    )

    # 2. Ground-level stepped armored perimeter plinth (0.0m to +1.25m)
    gb.add_chamfered_octagon_frustum(
        (0.0, 0.0), 34.2, 21.2, 33.4, 20.4, 0.0, 1.25, 4.0, 3.6, mats["duracrete"], uv_scale=0.08
    )

    # 3. Heavy beveled steel deck armor plates across the work pad (+1.25m to +1.50m)
    gb.add_chamfered_octagon_frustum(
        (0.0, 0.0), 32.6, 19.6, 32.3, 19.3, 1.25, 1.50, 3.4, 3.3, mats["armor_dark"], uv_scale=0.09
    )

    # 4. Recessed central drainage & cryo-runoff grating trench along X axis (Y = +0.8m)
    for ix in range(-4, 5):
        gb.add_box((ix * 6.2, 0.8, 1.48), (5.6, 2.2, 0.14), mats["catwalk_grate"], bevel=0.03, uv_scale=0.35)
    # Transverse service deck grating aprons
    for sx in (-21.0, 0.0, 21.0):
        gb.add_box((sx, -11.8, 1.52), (4.6, 4.8, 0.10), mats["catwalk_grate"], bevel=0.02, uv_scale=0.35)

    # 5. Perimeter heavy battered concrete buttresses around the -8m skirt & ground pad
    for x_pos in (-28.0, -21.0, -14.0, -7.0, 0.0, 7.0, 14.0, 21.0, 28.0):
        for sy in (-1.0, 1.0):
            y_out_bot = sy * 23.0
            y_out_top = sy * 21.0
            y_in = sy * 19.8
            bw_b = 1.45
            bw_t = 0.95
            bot = [
                (x_pos - bw_b, min(y_out_bot, y_in)),
                (x_pos + bw_b, min(y_out_bot, y_in)),
                (x_pos + bw_b, max(y_out_bot, y_in)),
                (x_pos - bw_b, max(y_out_bot, y_in)),
            ]
            top = [
                (x_pos - bw_t, min(y_out_top, y_in)),
                (x_pos + bw_t, min(y_out_top, y_in)),
                (x_pos + bw_t, max(y_out_top, y_in)),
                (x_pos - bw_t, max(y_out_top, y_in)),
            ]
            gb.add_battered_prism(bot, top, -7.8, 1.55, mats["duracrete"], uv_scale=0.09)
            # Dark steel armor cap plate on each buttress top
            gb.add_box((x_pos, sy * 20.3, 1.62), (1.75, 1.25, 0.24), mats["armor_dark"], bevel=0.05, uv_scale=0.16)

    for y_pos in (-14.0, -7.0, 0.0, 7.0, 14.0):
        for sx in (-1.0, 1.0):
            x_out_bot = sx * 36.0
            x_out_top = sx * 34.0
            x_in = sx * 32.8
            bw_b = 1.45
            bw_t = 0.95
            bot = [
                (min(x_out_bot, x_in), y_pos - bw_b),
                (max(x_out_bot, x_in), y_pos - bw_b),
                (max(x_out_bot, x_in), y_pos + bw_b),
                (min(x_out_bot, x_in), y_pos + bw_b),
            ]
            top = [
                (min(x_out_top, x_in), y_pos - bw_t),
                (max(x_out_top, x_in), y_pos - bw_t),
                (max(x_out_top, x_in), y_pos + bw_t),
                (min(x_out_top, x_in), y_pos + bw_t),
            ]
            gb.add_battered_prism(bot, top, -7.8, 1.55, mats["duracrete"], uv_scale=0.09)
            gb.add_box((sx * 33.3, y_pos, 1.62), (1.25, 1.75, 0.24), mats["armor_dark"], bevel=0.05, uv_scale=0.16)

    # 6. Perimeter armored blast curbs & bollards along front South & North deck edges
    for x_curb in (-24.0, -17.0, 17.0, 24.0):
        gb.add_box((x_curb, -19.2, 1.92), (5.2, 0.85, 0.72), mats["armor_dark"], bevel=0.08, uv_scale=0.18)
    for x_curb in (-22.0, -13.0, 13.0, 22.0):
        gb.add_box((x_curb, 19.2, 1.92), (5.8, 0.85, 0.72), mats["armor_dark"], bevel=0.08, uv_scale=0.18)

    # Front South ground access ramp from Z=0.0 up to Z=1.50
    for sx in (-13.5, 13.5):
        bot_r = [(sx - 2.4, -22.2), (sx + 2.4, -22.2), (sx + 2.4, -19.2), (sx - 2.4, -19.2)]
        top_r = [(sx - 2.1, -20.0), (sx + 2.1, -20.0), (sx + 2.1, -19.2), (sx - 2.1, -19.2)]
        gb.add_battered_prism(bot_r, top_r, 0.0, 1.48, mats["duracrete"], uv_scale=0.12)
        # Side curb rails on ramp
        for side in (-2.25, 2.25):
            gb.add_beam((sx + side, -22.0, 0.35), (sx + side, -19.3, 1.75), 0.32, 0.45, mats["armor_dark"])

    return gb.finalize_object(collection)


def _add_cryo_tank_unit(gb, y_center, z_center, radius, half_len, rib_count, cradle_xs, mats, is_north=True):
    """
    Build one colossal horizontally-ribbed 32-segment armored cryo-coolant pressure tank:
      - Multi-step 32-segment insulated barrel with recessed armor expansion grooves
      - Torispherical pressure dome bulkheads (32 radial x 9 meridian segments)
      - Circumferential beveled T-section armored stiffening ribs + bolted splice lugs
      - Radial bulkhead reinforcement webs & 32-segment bolted manway hatches
      - Heavy duracrete + dark-steel concave saddle cradles anchored to deck
      - Top cryo pressure-relief risers, dome hatches, and longitudinal armored spine fins
    """
    mat_tank = mats["tank_cladding"]
    mat_dark = mats["armor_dark"]
    mat_conc = mats["duracrete"]
    mat_pipe = mats["pipe_cryo"]
    mat_dial = mats["cryo_dial"]

    # 1. Main 32-segment pressure vessel barrel + torispherical end domes
    dome_len = radius * 0.56
    prof = []
    # West dome (-X)
    dome_steps = 8
    for i in range(dome_steps):
        ang = (i / float(dome_steps)) * (math.pi * 0.5)
        tx = -half_len - dome_len * math.cos(ang)
        rr = radius * math.sin(ang)
        if i == 0:
            rr = 0.0
        prof.append((tx, rr))
    # Barrel segments with subtle armored seam grooves along X
    n_bays = rib_count - 1
    for b in range(n_bays):
        x0 = -half_len + (2.0 * half_len) * (b / float(n_bays))
        x1 = -half_len + (2.0 * half_len) * ((b + 1) / float(n_bays))
        xm = 0.5 * (x0 + x1)
        prof.append((x0 + 0.14, radius))
        prof.append((xm - 0.12, radius))
        prof.append((xm - 0.08, radius - 0.09))
        prof.append((xm + 0.08, radius - 0.09))
        prof.append((xm + 0.12, radius))
        prof.append((x1 - 0.14, radius))
    # East dome (+X)
    for i in range(dome_steps + 1):
        ang = (i / float(dome_steps)) * (math.pi * 0.5)
        tx = half_len + dome_len * math.sin(ang)
        rr = radius * math.cos(ang)
        if i == dome_steps:
            rr = 0.0
        prof.append((tx, rr))

    gb.add_lathe_axis(
        (0.0, y_center, z_center), (1.0, 0.0, 0.0), prof,
        segs=32, mat=mat_tank, cap_start=False, cap_end=False, uv_scale=0.075
    )

    # 2. Circumferential 32-segment beveled T-section armored ribs + longitudinal gussets
    rib_xs = [
        -half_len + (2.0 * half_len) * (k / float(rib_count - 1))
        for k in range(rib_count)
    ]
    for idx, rx in enumerate(rib_xs):
        is_end_collar = (idx == 0 or idx == rib_count - 1)
        r_web = radius + (0.48 if is_end_collar else 0.36)
        r_cap = radius + (0.66 if is_end_collar else 0.52)
        w_base = 0.62 if is_end_collar else 0.44
        w_cap = 0.46 if is_end_collar else 0.32
        rib_prof = [
            (rx - w_base * 0.5, radius - 0.04),
            (rx - w_base * 0.5, r_web),
            (rx - w_cap * 0.5, r_cap - 0.06),
            (rx - w_cap * 0.38, r_cap),
            (rx + w_cap * 0.38, r_cap),
            (rx + w_cap * 0.5, r_cap - 0.06),
            (rx + w_base * 0.5, r_web),
            (rx + w_base * 0.5, radius - 0.04),
        ]
        gb.add_lathe_axis(
            (0.0, y_center, z_center), (1.0, 0.0, 0.0), rib_prof,
            segs=32, mat=mat_dark, cap_start=False, cap_end=False, uv_scale=0.16
        )
        # Bolted splice bracket lugs around circumference (every 45 degrees)
        if idx % 2 == 0:
            for k_ang in range(8):
                a = math.radians(k_ang * 45.0 + 22.5)
                ly = y_center + math.cos(a) * (radius + 0.34)
                lz = z_center + math.sin(a) * (radius + 0.34)
                gb.add_box(
                    (rx, ly, lz), (w_base + 0.28, 0.55, 0.55), mat_dark,
                    bevel=0.05, uv_scale=0.22, rot_euler=(a, 0.0, 0.0)
                )

    # 3. Longitudinal armored spine cladding beams along 3-o'clock, 9-o'clock & upper 40-deg shoulders
    for deg in (0.0, 40.0, 140.0, 180.0):
        a = math.radians(deg)
        sy_off = math.cos(a) * (radius + 0.24)
        sz_off = math.sin(a) * (radius + 0.24)
        gb.add_box(
            (0.0, y_center + sy_off, z_center + sz_off),
            (half_len * 2.0 + 0.4, 0.72, 0.56),
            mat_dark, bevel=0.07, uv_scale=0.12, rot_euler=(a, 0.0, 0.0)
        )

    # 4. End-cap 32-segment bolted manway hatches, radial forged ribs & glowing cryo pressure indicator
    for sx in (-1.0, 1.0):
        x_tip = sx * (half_len + dome_len)
        hatch_prof = [
            (-0.45, radius * 0.34),
            (0.05, radius * 0.32),
            (0.10, radius * 0.36),
            (0.38, radius * 0.36),
            (0.44, radius * 0.31),
            (0.54, radius * 0.24),
            (0.54, 0.0),
        ]
        gb.add_lathe_axis(
            (x_tip, y_center, z_center), (sx, 0.0, 0.0), hatch_prof,
            segs=32, mat=mat_dark, cap_start=False, cap_end=False, uv_scale=0.20
        )
        # 12 perimeter bolts around end-cap manway flange
        for kb in range(12):
            ba = 2.0 * math.pi * kb / 12.0
            by = y_center + math.cos(ba) * (radius * 0.31)
            bz = z_center + math.sin(ba) * (radius * 0.31)
            gb.add_beam(
                (x_tip + sx * 0.22, by, bz),
                (x_tip + sx * 0.46, by, bz),
                0.18, 0.18, mat_tank
            )
        # 8 radial structural webs radiating across the pressure dome
        for kw in range(8):
            wa = math.radians(kw * 45.0)
            p_in = (x_tip - sx * 0.12, y_center + math.cos(wa) * (radius * 0.32), z_center + math.sin(wa) * (radius * 0.32))
            p_out = (sx * (half_len + 0.12), y_center + math.cos(wa) * (radius * 0.96), z_center + math.sin(wa) * (radius * 0.96))
            gb.add_beam(p_in, p_out, 0.34, 0.44, mat_dark, uv_scale=0.16)

        # Central glowing ice-blue end-cap cryo status dial (24-seg bezel + dial face)
        gb.add_lathe_axis(
            (x_tip + sx * 0.48, y_center, z_center), (sx, 0.0, 0.0),
            [(0.0, 0.92), (0.18, 0.88), (0.20, 0.72), (0.08, 0.72)],
            segs=24, mat=mat_dark, cap_start=False, cap_end=False, uv_scale=0.4
        )
        gb.add_lathe_axis(
            (x_tip + sx * 0.56, y_center, z_center), (sx, 0.0, 0.0),
            [(0.0, 0.70), (0.04, 0.70)],
            segs=24, mat=mat_dial, cap_start=False, cap_end=True, full_dial_uv_end=True
        )

    # 5. Heavy Concrete & Steel Concave Cradle Saddles resting on Ground Pad (Z = 1.45)
    z_pad = 1.45
    for cx in cradle_xs:
        _add_tank_cradle_saddle(gb, cx, y_center, z_center, radius, z_pad, mat_conc, mat_dark)

    # 6. Top Pressure-Relief Dome Risers & Inspection Turrets along tank crest
    riser_xs = [-half_len * 0.62, 0.0, half_len * 0.62] if is_north else [-half_len * 0.52, half_len * 0.52]
    for rx in riser_xs:
        z_top = z_center + radius
        r_prof = [
            (-0.65, 1.48),
            (0.00, 1.44),
            (0.18, 1.62),
            (0.46, 1.62),
            (0.54, 1.32),
            (1.35, 1.24),
            (1.42, 1.54),
            (1.74, 1.54),
            (1.82, 1.22),
            (2.05, 0.92),
            (2.05, 0.0),
        ]
        gb.add_lathe_axis(
            (rx, y_center, z_top), (0.0, 0.0, 1.0), r_prof,
            segs=24, mat=mat_dark, cap_start=False, cap_end=False, uv_scale=0.22
        )
        # Twin side pressure-relief exhaust stubs on each dome turret
        for side_y in (-1.0, 1.0):
            gb.add_cylinder_between(
                (rx, y_center + side_y * 1.10, z_top + 1.05),
                (rx, y_center + side_y * 2.05, z_top + 1.35),
                0.34, 0.28, segs=24, mat=mat_pipe
            )
            gb.add_flange_collar(
                (rx, y_center + side_y * 1.92, z_top + 1.31),
                (0.0, side_y, 0.30), 0.27, 0.44, 0.16, segs=24, mat=mat_dark, bolt_count=6
            )
        # Valve handwheel on top of dome
        gb.add_valve_handwheel((rx, y_center, z_top + 2.55), (0.0, 0.0, 1.0), 0.62, mat_pipe, mat_dark)

    return rib_xs


def _add_tank_cradle_saddle(gb, x_pos, y_center, z_center, r_tank, z_base, mat_conc, mat_dark):
    """Heavy battered duracrete saddle pier whose upper cradle wraps the curved lower tank belly."""
    half_thick = 0.92
    half_w_bot = r_tank * 0.96
    half_w_top = r_tank * 0.84
    arc_steps = 12
    max_ang = math.radians(52.0)

    # Create concave cradle prism by extruding Y-Z profile along X
    # Profile vertices ordered counter-clockwise in Y-Z plane
    yz_pts = [
        (y_center - half_w_bot, z_base),
        (y_center + half_w_bot, z_base),
        (y_center + half_w_top, z_center - r_tank * math.cos(max_ang) + 0.18),
    ]
    for k in range(arc_steps + 1):
        a = max_ang - (2.0 * max_ang) * (k / float(arc_steps))
        py = y_center + math.sin(a) * (r_tank + 0.06)
        pz = z_center - math.cos(a) * (r_tank + 0.06)
        yz_pts.append((py, pz))
    yz_pts.append((y_center - half_w_top, z_center - r_tank * math.cos(max_ang) + 0.18))

    m_conc = gb.mid(mat_conc)
    v_w = [gb.bm.verts.new((x_pos - half_thick, py, pz)) for py, pz in yz_pts]
    v_e = [gb.bm.verts.new((x_pos + half_thick, py, pz)) for py, pz in yz_pts]
    n = len(yz_pts)
    faces = []
    for i in range(n):
        j = (i + 1) % n
        f = gb._make_face([v_w[i], v_w[j], v_e[j], v_e[i]], m_conc, smooth=False)
        if f:
            faces.append(f)
    fw = gb._make_face(list(reversed(v_w)), m_conc, smooth=False)
    fe = gb._make_face(v_e, m_conc, smooth=False)
    if fw:
        faces.append(fw)
    if fe:
        faces.append(fe)
    gb._assign_box_uvs(faces, 0.10)

    # Dark steel reinforcement side pilasters & bolt anchor blocks on both ends of cradle
    for sy in (-1.0, 1.0):
        z_sh = z_center - r_tank * math.cos(max_ang) + 0.15
        gb.add_box(
            (x_pos, y_center + sy * (half_w_top + 0.18), 0.5 * (z_base + z_sh)),
            (half_thick * 2.28, 0.72, z_sh - z_base),
            mat_dark, bevel=0.06, uv_scale=0.14
        )
        # Diagonal steel knee-brace gussets along X
        for sx in (-1.0, 1.0):
            gb.add_beam(
                (x_pos + sx * (half_thick + 0.85), y_center + sy * (half_w_bot * 0.72), z_base + 0.2),
                (x_pos + sx * (half_thick * 0.75), y_center + sy * (half_w_top * 0.72), z_sh - 0.5),
                0.38, 0.44, mat_dark
            )


def build_twin_cryo_tanks(mats, collection):
    """Build both colossal horizontally-ribbed 32-segment armored cryo-coolant pressure tanks."""
    gb = GeoBuilder(
        "SK_Twin_Cryo_Tanks",
        [mats["tank_cladding"], mats["armor_dark"], mats["duracrete"], mats["pipe_cryo"], mats["cryo_dial"]],
    )

    # North Tank (Rear-High Hero Drum): R=6.9m, axis Z=13.8m (crest Z=20.7m, turrets Z=23.2m), X=-19.8..+19.8 (+domes to +/-23.6m)
    north_ribs = _add_cryo_tank_unit(
        gb,
        y_center=8.8,
        z_center=13.8,
        radius=6.9,
        half_len=19.8,
        rib_count=11,
        cradle_xs=[-16.5, -8.25, 0.0, 8.25, 16.5],
        mats=mats,
        is_north=True,
    )

    # South Tank (Front-Mid Layered Drum): R=6.2m, axis Z=11.0m (crest Z=17.2m, turrets Z=19.7m), X=-18.0..+18.0 (+domes to +/-21.5m)
    south_ribs = _add_cryo_tank_unit(
        gb,
        y_center=-7.6,
        z_center=11.0,
        radius=6.2,
        half_len=18.0,
        rib_count=9,
        cradle_xs=[-14.4, -7.2, 0.0, 7.2, 14.4],
        mats=mats,
        is_north=False,
    )

    # Heavy overhead steel tie-truss arches locking North and South tanks across the central canyon
    for tx in (-13.5, 0.0, 13.5):
        gb.add_beam((tx, -1.8, 12.2), (tx, 2.2, 14.5), 0.72, 0.85, mats["armor_dark"])
        gb.add_beam((tx, -1.8, 9.6), (tx, 2.2, 11.4), 0.62, 0.70, mats["armor_dark"])
        gb.add_beam((tx, -1.5, 9.8), (tx, 1.9, 14.2), 0.36, 0.36, mats["armor_dark"])
        gb.add_beam((tx, -1.5, 12.0), (tx, 1.9, 11.6), 0.36, 0.36, mats["armor_dark"])

    obj = gb.finalize_object(collection)
    return obj, north_ribs, south_ribs


def build_condenser_stacks(mats, collection):
    """
    Four flanking vertical steam condenser stacks:
      - Two Primary North Condenser Towers (X = +/-28.0, Y = +8.8) rising to Z = +44.0m
      - Two Auxiliary South Scrubbing Stacks (X = +/-27.5, Y = -7.6) rising to Z = +33.8m
      - High-altitude overhead condenser truss bridges connecting North & South stacks
    All circular sections are 32 segments.
    """
    gb = GeoBuilder(
        "SK_Condenser_Stacks",
        [mats["armor_dark"], mats["tank_cladding"], mats["duracrete"], mats["catwalk_grate"], mats["pipe_cryo"], mats["vent_amber"], mats["hazard_amber"]],
    )

    # --- A. Two Primary 44.0m Condenser Towers (West-North and East-North) ---
    for sx in (-1.0, 1.0):
        cx = sx * 28.0
        cy = 8.8

        # 1. Brutalist battered octagonal turbine base housing (Z = 1.4m .. 9.8m)
        gb.add_chamfered_octagon_frustum(
            (cx, cy), 5.6, 5.6, 4.6, 4.6, 1.4, 9.8, 1.6, 1.3, mats["armor_dark"], uv_scale=0.09
        )
        # Collar deck ledge at Z = 9.8 .. 10.6
        gb.add_chamfered_octagon_frustum(
            (cx, cy), 4.9, 4.9, 4.6, 4.6, 9.8, 10.6, 1.4, 1.3, mats["duracrete"], uv_scale=0.10
        )

        # 2. Main 32-segment ribbed cylindrical condenser column (Z = 10.4 .. 39.2m)
        col_prof = [
            (10.4, 3.95),
            (11.0, 3.85),
            (16.0, 3.65),
            (16.2, 4.10),  # Mid-flange ring 1
            (16.8, 4.10),
            (17.0, 3.55),
            (22.5, 3.40),
            (22.7, 3.85),  # Mid-flange ring 2
            (23.3, 3.85),
            (23.5, 3.30),
            (27.8, 3.18),
            (28.0, 3.65),  # Upper radiator base collar
            (28.8, 3.65),
            (29.0, 2.85),  # Inner core inside radiator fin drum
            (37.6, 2.75),
            (37.8, 3.45),  # Crown exhaust shroud collar
            (39.4, 3.35),
            (40.2, 3.15),
            (40.2, 2.35),  # Deep recessed exhaust throat lip
            (37.5, 2.25),
        ]
        gb.add_lathe_axis(
            (cx, cy, 0.0), (0.0, 0.0, 1.0), col_prof,
            segs=32, mat=mats["tank_cladding"], cap_start=True, cap_end=True, uv_scale=0.09
        )

        # Glowing warm thermal core deep inside exhaust throat + radiator slits
        gb.add_lathe_axis(
            (cx, cy, 0.0), (0.0, 0.0, 1.0),
            [(29.4, 2.92), (37.2, 2.82)],
            segs=32, mat=mats["vent_amber"], cap_start=False, cap_end=False, uv_scale=0.25
        )
        gb.add_lathe_axis(
            (cx, cy, 37.6), (0.0, 0.0, 1.0),
            [(0.0, 2.22), (0.15, 2.22)],
            segs=32, mat=mats["vent_amber"], cap_start=False, cap_end=True, uv_scale=0.25
        )

        # 3. 12 Louvered Thermal Condenser Cooling Fin Rings (Z = 29.3 .. 37.3m, 32 segments each!)
        for kf in range(12):
            zf = 29.3 + kf * 0.72
            fin_prof = [
                (zf - 0.10, 2.88),
                (zf - 0.06, 3.88),
                (zf + 0.14, 3.96),
                (zf + 0.24, 3.74),
                (zf + 0.18, 2.88),
            ]
            gb.add_lathe_axis(
                (cx, cy, 0.0), (0.0, 0.0, 1.0), fin_prof,
                segs=32, mat=mats["armor_dark"], cap_start=False, cap_end=False, uv_scale=0.18
            )

        # 4. 4 Massive First Order Battered Vertical Structural Buttress Fins (Z = 1.6 .. 42.6m)
        for ka in range(4):
            ang = math.radians(ka * 90.0 + 45.0)
            ca, sa = math.cos(ang), math.sin(ang)
            nx, ny = -sa, ca
            r_in_b, r_out_b = 3.2, 6.2
            r_in_t, r_out_t = 2.6, 4.35
            tw_b, tw_t = 0.52, 0.34
            bot_p = [
                (cx + ca * r_in_b - nx * tw_b, cy + sa * r_in_b - ny * tw_b),
                (cx + ca * r_out_b - nx * tw_b, cy + sa * r_out_b - ny * tw_b),
                (cx + ca * r_out_b + nx * tw_b, cy + sa * r_out_b + ny * tw_b),
                (cx + ca * r_in_b + nx * tw_b, cy + sa * r_in_b + ny * tw_b),
            ]
            top_p = [
                (cx + ca * r_in_t - nx * tw_t, cy + sa * r_in_t - ny * tw_t),
                (cx + ca * r_out_t - nx * tw_t, cy + sa * r_out_t - ny * tw_t),
                (cx + ca * r_out_t + nx * tw_t, cy + sa * r_out_t + ny * tw_t),
                (cx + ca * r_in_t + nx * tw_t, cy + sa * r_in_t + ny * tw_t),
            ]
            gb.add_battered_prism(bot_p, top_p, 1.6, 41.8, mats["armor_dark"], uv_scale=0.10)
            # Aggressive slanted upper exhaust cowl hood blades (Z = 39.8 .. 43.3m)
            cowl_b = [
                (cx + ca * 2.55 - nx * 0.42, cy + sa * 2.55 - ny * 0.42),
                (cx + ca * 4.25 - nx * 0.42, cy + sa * 4.25 - ny * 0.42),
                (cx + ca * 4.25 + nx * 0.42, cy + sa * 4.25 + ny * 0.42),
                (cx + ca * 2.55 + nx * 0.42, cy + sa * 2.55 + ny * 0.42),
            ]
            cowl_t = [
                (cx + ca * 1.95 - nx * 0.28, cy + sa * 1.95 - ny * 0.28),
                (cx + ca * 3.15 - nx * 0.28, cy + sa * 3.15 - ny * 0.28),
                (cx + ca * 3.15 + nx * 0.28, cy + sa * 3.15 + ny * 0.28),
                (cx + ca * 1.95 + nx * 0.28, cy + sa * 1.95 + ny * 0.28),
            ]
            gb.add_battered_prism(cowl_b, cowl_t, 39.6, 43.1, mats["armor_dark"], uv_scale=0.14)

        # 5. Crown Exhaust Deflector Ring & Internal Turbine Cross-Struts (up to Z = 43.3m)
        gb.add_lathe_axis(
            (cx, cy, 41.8), (0.0, 0.0, 1.0),
            [(0.0, 3.10), (0.25, 3.20), (1.15, 2.75), (1.15, 2.38), (0.15, 2.65), (0.0, 2.75), (0.0, 3.10)],
            segs=32, mat=mats["armor_dark"], cap_start=False, cap_end=False, uv_scale=0.16
        )
        # Internal exhaust fan hub + 8 turbine blades at Z = 39.0m
        gb.add_lathe_axis(
            (cx, cy, 38.4), (0.0, 0.0, 1.0),
            [(0.0, 0.72), (0.95, 0.56), (1.45, 0.0)],
            segs=24, mat=mats["armor_dark"], cap_start=True, cap_end=False
        )
        for kb in range(8):
            ba = math.radians(kb * 45.0)
            gb.add_beam(
                (cx + math.cos(ba) * 0.55, cy + math.sin(ba) * 0.55, 38.8),
                (cx + math.cos(ba) * 2.30, cy + math.sin(ba) * 2.30, 39.15),
                0.42, 0.14, mats["tank_cladding"]
            )

        # 6. Top Aviation Mast & Amber Warning Beacon reaching exact Z = +44.0m!
        mast_x = cx + sx * 2.55
        mast_y = cy + 2.55
        gb.add_cylinder_between((mast_x, mast_y, 41.2), (mast_x, mast_y, 43.12), 0.20, 0.14, segs=24, mat=mats["armor_dark"])
        _add_amber_beacon_unit(gb, (mast_x, mast_y, 43.12), (0.0, 0.0, 1.0), 0.85, mats["armor_dark"], mats["hazard_amber"])

        # 7. Circumferential Service Gallery Ring at Z = 28.2m with stanchions & handrails
        _add_stack_ring_gallery(gb, cx, cy, 28.2, 3.55, 5.15, mats["catwalk_grate"], mats["armor_dark"])

        # 8. Vertical External Cryo Riser Pipe & Caged Maintenance Ladder on outer flank
        lx = cx + sx * 4.45
        gb.add_cylinder_between((lx, cy - 1.15, 2.0), (lx, cy - 1.15, 37.8), 0.36, 0.36, segs=24, mat=mats["pipe_cryo"])
        for z_cl in (8.0, 14.0, 20.0, 26.0, 32.0):
            gb.add_flange_collar((lx, cy - 1.15, z_cl), (0.0, 0.0, 1.0), 0.35, 0.54, 0.20, segs=24, mat=mats["armor_dark"], bolt_count=6)
            gb.add_beam((cx + sx * 3.1, cy - 1.15, z_cl), (lx, cy - 1.15, z_cl), 0.24, 0.24, mats["armor_dark"])
        # Maintenance ladder rails + rungs
        lad_y0, lad_y1 = cy + 0.55, cy + 1.25
        lad_x = cx + sx * 4.55
        gb.add_beam((lad_x, lad_y0, 2.0), (lad_x, lad_y0, 29.2), 0.08, 0.08, mats["armor_dark"])
        gb.add_beam((lad_x, lad_y1, 2.0), (lad_x, lad_y1, 29.2), 0.08, 0.08, mats["armor_dark"])
        for zr in range(3, 29, 1):
            gb.add_beam((lad_x, lad_y0, float(zr)), (lad_x, lad_y1, float(zr)), 0.05, 0.05, mats["armor_dark"])

    # --- B. Two Secondary 33.8m Auxiliary Steam Scrubbing Stacks (West-South & East-South) ---
    for sx in (-1.0, 1.0):
        cx = sx * 27.5
        cy = -7.6

        # Brutalist octagonal turbine base (Z = 1.4 .. 8.2m)
        gb.add_chamfered_octagon_frustum(
            (cx, cy), 4.4, 4.4, 3.6, 3.6, 1.4, 8.2, 1.2, 1.0, mats["armor_dark"], uv_scale=0.10
        )

        # 32-segment ribbed vertical scrubbing column (Z = 8.0 .. 33.0m)
        aux_prof = [
            (8.0, 2.95),
            (13.5, 2.82),
            (13.7, 3.22),
            (14.3, 3.22),
            (14.5, 2.75),
            (19.8, 2.65),
            (20.0, 3.08),
            (20.6, 3.08),
            (20.8, 2.55),
            (24.2, 2.48),
            (24.4, 2.95),
            (25.0, 2.95),
            (25.2, 2.25),
            (30.8, 2.18),
            (31.0, 2.75),
            (32.8, 2.58),
            (32.8, 1.92),
            (30.6, 1.85),
        ]
        gb.add_lathe_axis(
            (cx, cy, 0.0), (0.0, 0.0, 1.0), aux_prof,
            segs=32, mat=mats["tank_cladding"], cap_start=True, cap_end=True, uv_scale=0.10
        )
        # Warm internal vent core
        gb.add_lathe_axis(
            (cx, cy, 0.0), (0.0, 0.0, 1.0),
            [(25.4, 2.30), (30.6, 2.24)],
            segs=32, mat=mats["vent_amber"], cap_start=False, cap_end=False, uv_scale=0.25
        )
        # 8 Cooling Fin Rings (Z = 25.4 .. 30.4m)
        for kf in range(8):
            zf = 25.4 + kf * 0.68
            gb.add_lathe_axis(
                (cx, cy, 0.0), (0.0, 0.0, 1.0),
                [(zf - 0.08, 2.25), (zf - 0.04, 3.08), (zf + 0.14, 3.12), (zf + 0.22, 2.92), (zf + 0.16, 2.25)],
                segs=32, mat=mats["armor_dark"], cap_start=False, cap_end=False, uv_scale=0.20
            )
        # 4 External Battered Structural Fins
        for ka in range(4):
            ang = math.radians(ka * 90.0)
            ca, sa = math.cos(ang), math.sin(ang)
            nx, ny = -sa, ca
            bot_p = [
                (cx + ca * 2.4 - nx * 0.42, cy + sa * 2.4 - ny * 0.42),
                (cx + ca * 4.6 - nx * 0.42, cy + sa * 4.6 - ny * 0.42),
                (cx + ca * 4.6 + nx * 0.42, cy + sa * 4.6 + ny * 0.42),
                (cx + ca * 2.4 + nx * 0.42, cy + sa * 2.4 + ny * 0.42),
            ]
            top_p = [
                (cx + ca * 2.0 - nx * 0.26, cy + sa * 2.0 - ny * 0.26),
                (cx + ca * 3.35 - nx * 0.26, cy + sa * 3.35 - ny * 0.26),
                (cx + ca * 3.35 + nx * 0.26, cy + sa * 3.35 + ny * 0.26),
                (cx + ca * 2.0 + nx * 0.26, cy + sa * 2.0 + ny * 0.26),
            ]
            gb.add_battered_prism(bot_p, top_p, 1.6, 32.8, mats["armor_dark"], uv_scale=0.11)

        # Top Amber Warning Beacon on Auxiliary Stack (~33.8m)
        _add_amber_beacon_unit(gb, (cx + sx * 2.4, cy - 2.2, 32.6), (0.0, 0.0, 1.0), 0.78, mats["armor_dark"], mats["hazard_amber"])

        # --- C. High-Altitude Truss & Duct Bridge connecting North & South Stacks (X = +/-27.8, Z = 23.0 .. 26.2m) ---
        bx = sx * 27.8
        for side_x in (-1.35, 1.35):
            gb.add_beam((bx + side_x, -4.8, 23.2), (bx + side_x, 5.2, 23.2), 0.36, 0.42, mats["armor_dark"])
            gb.add_beam((bx + side_x, -4.8, 26.0), (bx + side_x, 5.2, 26.0), 0.36, 0.42, mats["armor_dark"])
            for iy in range(4):
                y0 = -4.8 + iy * 2.5
                y1 = y0 + 2.5
                gb.add_beam((bx + side_x, y0, 23.2), (bx + side_x, y0, 26.0), 0.24, 0.24, mats["armor_dark"])
                if iy % 2 == 0:
                    gb.add_beam((bx + side_x, y0, 23.2), (bx + side_x, y1, 26.0), 0.22, 0.22, mats["armor_dark"])
                else:
                    gb.add_beam((bx + side_x, y0, 26.0), (bx + side_x, y1, 23.2), 0.22, 0.22, mats["armor_dark"])
        # Grated bridge deck & central overhead steam crossover duct (24 segs)
        gb.add_box((bx, 0.2, 23.38), (2.6, 10.2, 0.16), mats["catwalk_grate"], bevel=0.02, uv_scale=0.35)
        gb.add_cylinder_between((bx, -5.2, 24.75), (bx, 5.6, 24.75), 0.85, 0.85, segs=24, mat=mats["pipe_cryo"])
        for fy in (-3.2, 0.2, 3.6):
            gb.add_flange_collar((bx, fy, 24.75), (0.0, 1.0, 0.0), 0.84, 1.12, 0.24, segs=24, mat=mats["armor_dark"], bolt_count=8)

    return gb.finalize_object(collection)


def _add_stack_ring_gallery(gb, cx, cy, z_deck, r_in, r_out, mat_grate, mat_dark):
    """32-segment wrap-around elevated maintenance gallery around a tall condenser stack."""
    segs = 32
    m_gr = gb.mid(mat_grate)
    uv_l = gb.uv_layer
    angles = [2.0 * math.pi * k / float(segs) for k in range(segs)]
    v_in_b = [gb.bm.verts.new((cx + math.cos(a) * r_in, cy + math.sin(a) * r_in, z_deck - 0.18)) for a in angles]
    v_in_t = [gb.bm.verts.new((cx + math.cos(a) * r_in, cy + math.sin(a) * r_in, z_deck)) for a in angles]
    v_out_b = [gb.bm.verts.new((cx + math.cos(a) * r_out, cy + math.sin(a) * r_out, z_deck - 0.18)) for a in angles]
    v_out_t = [gb.bm.verts.new((cx + math.cos(a) * r_out, cy + math.sin(a) * r_out, z_deck)) for a in angles]

    faces = []
    for k in range(segs):
        k2 = (k + 1) % segs
        f_top = gb._make_face([v_in_t[k], v_out_t[k], v_out_t[k2], v_in_t[k2]], m_gr, smooth=False)
        f_bot = gb._make_face([v_out_b[k], v_in_b[k], v_in_b[k2], v_out_b[k2]], m_gr, smooth=False)
        f_out = gb._make_face([v_out_b[k], v_out_b[k2], v_out_t[k2], v_out_t[k]], gb.mid(mat_dark), smooth=False)
        for f in (f_top, f_bot, f_out):
            if f:
                faces.append(f)
    gb._assign_box_uvs(faces, 0.32)

    # Handrail stanchions + top & mid rails + angled support brackets
    for k in range(0, segs, 2):
        a = angles[k]
        a_next = angles[(k + 2) % segs]
        p0 = (cx + math.cos(a) * (r_out - 0.08), cy + math.sin(a) * (r_out - 0.08), z_deck)
        p1 = (cx + math.cos(a_next) * (r_out - 0.08), cy + math.sin(a_next) * (r_out - 0.08), z_deck)
        gb.add_beam(p0, (p0[0], p0[1], z_deck + 1.12), 0.08, 0.08, mat_dark)
        gb.add_beam((p0[0], p0[1], z_deck + 1.10), (p1[0], p1[1], z_deck + 1.10), 0.07, 0.07, mat_dark)
        gb.add_beam((p0[0], p0[1], z_deck + 0.56), (p1[0], p1[1], z_deck + 0.56), 0.055, 0.055, mat_dark)
        if k % 4 == 0:
            gb.add_beam(
                (cx + math.cos(a) * (r_in - 0.2), cy + math.sin(a) * (r_in - 0.2), z_deck - 1.85),
                (cx + math.cos(a) * (r_out - 0.15), cy + math.sin(a) * (r_out - 0.15), z_deck - 0.16),
                0.18, 0.22, mat_dark
            )


def _add_amber_beacon_unit(gb, base_pos, axis_dir, scale, mat_dark, mat_amber):
    """Caged First Order industrial amber hazard warning strobe beacon (24 segments)."""
    bx, by, bz = base_pos
    ax = Vector(axis_dir).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(ax.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    u_d = ref.cross(ax).normalized()
    v_d = ax.cross(u_d).normalized()
    orig = Vector((bx, by, bz))

    # Flanged armored base housing
    base_prof = [
        (0.0, 0.52 * scale),
        (0.18 * scale, 0.52 * scale),
        (0.24 * scale, 0.42 * scale),
        (0.36 * scale, 0.42 * scale),
    ]
    gb.add_lathe_axis(orig, ax, base_prof, segs=24, mat=mat_dark, cap_start=True, cap_end=False, uv_scale=0.5)

    # Glowing Fresnel amber dome (24 segments)
    dome_prof = [
        (0.34 * scale, 0.34 * scale),
        (0.68 * scale, 0.32 * scale),
        (0.84 * scale, 0.25 * scale),
        (0.94 * scale, 0.14 * scale),
        (0.98 * scale, 0.0),
    ]
    gb.add_lathe_axis(orig, ax, dome_prof, segs=24, mat=mat_amber, cap_start=False, cap_end=False, uv_scale=0.8)

    # Protective steel top cap + 4 vertical cage ribs
    gb.add_lathe_axis(
        orig + ax * (0.94 * scale), ax,
        [(0.0, 0.36 * scale), (0.08 * scale, 0.32 * scale), (0.12 * scale, 0.0)],
        segs=24, mat=mat_dark, cap_start=True, cap_end=False, uv_scale=0.5
    )
    for k in range(4):
        a = math.radians(k * 90.0 + 45.0)
        r_dir = u_d * math.cos(a) + v_d * math.sin(a)
        gb.add_beam(
            orig + ax * (0.30 * scale) + r_dir * (0.40 * scale),
            orig + ax * (0.98 * scale) + r_dir * (0.32 * scale),
            0.055 * scale, 0.055 * scale, mat_dark
        )


def _add_cryo_gauge_bay(gb, center, out_normal, mat_dark, mat_tank, mat_dial, mat_sight):
    """
    Armored First Order cryo-pressure diagnostic alcove:
      - Deep chamfered bezel frame + rain/frost visor hood
      - Central 24-segment circular pressure dial glowing ice-blue
      - Twin flanking vertical 24-segment caged liquid-cryo sight glass tubes
    """
    c = Vector(center)
    n_out = Vector(out_normal).normalized()
    up = Vector((0.0, 0.0, 1.0))
    right = up.cross(n_out).normalized()
    # Build recessed armored backing frame
    rot_z = math.atan2(n_out.y, n_out.x) + math.pi * 0.5

    # Outer surround frame & top storm visor hood
    gb.add_box(c - n_out * 0.10, (3.20, 0.45, 2.35), mat_dark, bevel=0.05, uv_scale=0.22, rot_euler=(0.0, 0.0, rot_z))
    gb.add_box(c + up * 1.18 + n_out * 0.32, (3.36, 0.92, 0.22), mat_dark, bevel=0.04, uv_scale=0.22, rot_euler=(0.0, 0.0, rot_z))

    # Central 24-segment circular steel pressure gauge bezel
    gb.add_lathe_axis(
        c + n_out * 0.05, n_out,
        [(0.0, 0.86), (0.28, 0.82), (0.32, 0.68), (0.14, 0.68)],
        segs=24, mat=mat_tank, cap_start=False, cap_end=False, uv_scale=0.45
    )
    # Glowing ice-blue pressure dial face (exact 0..1 dial UV mapping!)
    gb.add_lathe_axis(
        c + n_out * 0.16, n_out,
        [(0.0, 0.67), (0.04, 0.67)],
        segs=24, mat=mat_dial, cap_start=False, cap_end=True, full_dial_uv_end=True
    )

    # Twin flanking vertical 24-segment glowing ice-blue liquid-cryo sight tubes with steel cage bars
    for side in (-1.18, 1.18):
        p_tube_bot = c + right * side - up * 0.82 + n_out * 0.20
        p_tube_top = c + right * side + up * 0.82 + n_out * 0.20
        gb.add_cylinder_between(p_tube_bot, p_tube_top, 0.19, 0.19, segs=24, mat=mat_sight, uv_scale=0.52)
        # Top and bottom end caps (24-seg collars)
        gb.add_flange_collar(p_tube_bot, (0.0, 0.0, 1.0), 0.18, 0.30, 0.18, segs=24, mat=mat_dark, bolt_count=0)
        gb.add_flange_collar(p_tube_top, (0.0, 0.0, 1.0), 0.18, 0.30, 0.18, segs=24, mat=mat_dark, bolt_count=0)
        # 4 horizontal protective steel guard rings across the sight glass
        for gz in (-0.45, 0.0, 0.45):
            gb.add_box(
                c + right * side + up * gz + n_out * 0.34,
                (0.46, 0.10, 0.06), mat_dark, bevel=0.01, rot_euler=(0.0, 0.0, rot_z)
            )


def build_armored_cryo_pump_bunker(mats, collection):
    """
    South-front hero Armored Cryo-Pump Bunker (X: -11.5..+11.5, Y: -20.6..-13.2, Z: 1.4..10.4)
    plus North Rear Valve Annex (X: -9.5..+9.5, Y: +15.8..+20.4, Z: 1.4..8.4).
    Features sloped First Order armor walls, blast portal, glowing ice-blue pressure gauges,
    vertical cryo sight tubes, roof heat exchangers, and caged amber warning beacons.
    """
    gb = GeoBuilder(
        "SK_Cryo_Pump_Bunker",
        [mats["armor_dark"], mats["tank_cladding"], mats["duracrete"], mats["catwalk_grate"], mats["pipe_cryo"], mats["cryo_dial"], mats["cryo_sight"], mats["hazard_amber"]],
    )

    # --- A. Main South Armored Cryo-Pump Bunker ---
    # 1. Sloped brutalist trapezoidal armor hull (Z = 1.4 .. 7.8m)
    gb.add_chamfered_octagon_frustum(
        (0.0, -16.8), 11.4, 3.8, 10.2, 3.1, 1.4, 7.8, 1.8, 1.4, mats["armor_dark"], uv_scale=0.10
    )
    # 2. Chamfered heavy roof cornice cap overhanging the front facade (Z = 7.4 .. 8.15m)
    gb.add_chamfered_octagon_frustum(
        (0.0, -16.8), 10.8, 3.6, 10.4, 3.3, 7.4, 8.15, 1.6, 1.5, mats["tank_cladding"], uv_scale=0.12
    )

    # 3. Vertical brutalist structural pilasters along front (-Y) facade
    for px in (-8.4, -3.6, 3.6, 8.4):
        bot = [(px - 0.65, -20.85), (px + 0.65, -20.85), (px + 0.65, -19.5), (px - 0.65, -19.5)]
        top = [(px - 0.45, -19.95), (px + 0.45, -19.95), (px + 0.45, -19.2), (px - 0.45, -19.2)]
        gb.add_battered_prism(bot, top, 1.4, 8.15, mats["armor_dark"], uv_scale=0.14)

    # 4. Central Armored Blast Door Portal (X = -2.4..+2.4, Y = -20.4, Z = 1.5..5.6m)
    gb.add_box((0.0, -20.32, 3.65), (5.2, 0.85, 4.35), mats["duracrete"], bevel=0.08, uv_scale=0.14)
    # Twin recessed steel blast door leaves with chevron seam
    gb.add_box((-1.05, -20.42, 3.55), (1.98, 0.45, 3.72), mats["tank_cladding"], bevel=0.05, uv_scale=0.16)
    gb.add_box((1.05, -20.42, 3.55), (1.98, 0.45, 3.72), mats["tank_cladding"], bevel=0.05, uv_scale=0.16)
    # Glowing ice-blue diagnostic status slit above blast door
    gb.add_box((0.0, -20.52, 6.25), (4.6, 0.38, 0.72), mats["armor_dark"], bevel=0.04, uv_scale=0.22)
    gb.add_box((0.0, -20.66, 6.25), (3.8, 0.14, 0.34), mats["cryo_sight"], bevel=0.01, uv_scale=0.25)

    # 5. Twin Hero Glowing Ice-Blue Cryo Pressure Gauge & Sight-Tube Bays flanking the Blast Door!
    _add_cryo_gauge_bay(gb, (-6.0, -20.38, 4.55), (0.0, -1.0, 0.0), mats["armor_dark"], mats["tank_cladding"], mats["cryo_dial"], mats["cryo_sight"])
    _add_cryo_gauge_bay(gb, (6.0, -20.38, 4.55), (0.0, -1.0, 0.0), mats["armor_dark"], mats["tank_cladding"], mats["cryo_dial"], mats["cryo_sight"])

    # Side flank pressure gauge bays on East & West bunker walls
    _add_cryo_gauge_bay(gb, (-10.98, -16.8, 4.55), (-1.0, 0.0, 0.0), mats["armor_dark"], mats["tank_cladding"], mats["cryo_dial"], mats["cryo_sight"])
    _add_cryo_gauge_bay(gb, (10.98, -16.8, 4.55), (1.0, 0.0, 0.0), mats["armor_dark"], mats["tank_cladding"], mats["cryo_dial"], mats["cryo_sight"])

    # 6. Roof-Mounted Cryo-Pump Turbine Housings & Finned Heat-Exchanger Banks (Z = 8.15 .. 10.4m)
    for sx in (-6.2, 6.2):
        gb.add_box((sx, -16.4, 9.05), (4.6, 3.2, 1.85), mats["armor_dark"], bevel=0.10, uv_scale=0.14)
        # 7 cooling fin plates across each roof heat exchanger
        for kf in range(7):
            fx = sx - 1.8 + kf * 0.60
            gb.add_box((fx, -16.4, 10.05), (0.14, 2.85, 0.68), mats["tank_cladding"], bevel=0.02, uv_scale=0.25)
        # 24-segment vertical pump accumulator cylinder beside each exchanger
        gb.add_lathe_axis(
            (sx * 0.42, -16.2, 8.15), (0.0, 0.0, 1.0),
            [(0.0, 1.15), (0.15, 1.24), (1.65, 1.18), (1.72, 1.32), (1.96, 1.32), (2.25, 0.85), (2.35, 0.0)],
            segs=24, mat=mats["pipe_cryo"], cap_start=False, cap_end=False, uv_scale=0.20
        )

    # 7. Four Caged Amber Hazard Warning Beacons on Bunker Roof Corners + Two Flanking Portal!
    for bx in (-9.6, 9.6):
        for by in (-19.6, -14.2):
            gb.add_box((bx, by, 8.40), (0.72, 0.72, 0.52), mats["armor_dark"], bevel=0.05)
            _add_amber_beacon_unit(gb, (bx, by, 8.66), (0.0, 0.0, 1.0), 0.72, mats["armor_dark"], mats["hazard_amber"])
    for bx in (-2.85, 2.85):
        _add_amber_beacon_unit(gb, (bx, -20.58, 5.75), (0.0, -1.0, 0.0), 0.54, mats["armor_dark"], mats["hazard_amber"])

    # Additional vertical glowing ice-blue cryo-pressure telemetry columns mounted on South Tank front cradles
    for cx_col in (-14.4, -7.2, 7.2, 14.4):
        p_b = (cx_col, -13.22, 2.65)
        p_t = (cx_col, -13.22, 5.55)
        gb.add_box((cx_col, -13.02, 4.10), (0.85, 0.42, 3.30), mats["armor_dark"], bevel=0.04, uv_scale=0.22)
        gb.add_cylinder_between(p_b, p_t, 0.18, 0.18, segs=24, mat=mats["cryo_sight"], uv_scale=0.45)
        gb.add_flange_collar(p_b, (0.0, 0.0, 1.0), 0.17, 0.28, 0.18, segs=24, mat=mats["armor_dark"], bolt_count=0)
        gb.add_flange_collar(p_t, (0.0, 0.0, 1.0), 0.17, 0.28, 0.18, segs=24, mat=mats["armor_dark"], bolt_count=0)
        for gz in (3.35, 4.10, 4.85):
            gb.add_box((cx_col, -13.34, gz), (0.48, 0.10, 0.06), mats["armor_dark"], bevel=0.01)

    # --- B. North Rear Auxiliary Cryo Valve Annex (360-degree AAA detail!) ---
    gb.add_chamfered_octagon_frustum(
        (0.0, 18.2), 9.4, 2.7, 8.4, 2.2, 1.4, 6.8, 1.4, 1.1, mats["armor_dark"], uv_scale=0.10
    )
    gb.add_chamfered_octagon_frustum(
        (0.0, 18.2), 8.9, 2.6, 8.6, 2.4, 6.5, 7.2, 1.3, 1.2, mats["tank_cladding"], uv_scale=0.12
    )
    _add_cryo_gauge_bay(gb, (-4.2, 20.72, 4.2), (0.0, 1.0, 0.0), mats["armor_dark"], mats["tank_cladding"], mats["cryo_dial"], mats["cryo_sight"])
    _add_cryo_gauge_bay(gb, (4.2, 20.72, 4.2), (0.0, 1.0, 0.0), mats["armor_dark"], mats["tank_cladding"], mats["cryo_dial"], mats["cryo_sight"])
    for bx in (-7.6, 7.6):
        _add_amber_beacon_unit(gb, (bx, 20.1, 7.2), (0.0, 0.0, 1.0), 0.52, mats["armor_dark"], mats["hazard_amber"])

    # Secondary twin pressure booster cylinders mounted on North Annex roof
    for sx in (-3.6, 3.6):
        gb.add_lathe_axis(
            (sx, 18.2, 7.2), (0.0, 0.0, 1.0),
            [(0.0, 1.25), (1.8, 1.20), (1.9, 1.38), (2.15, 1.38), (2.45, 0.0)],
            segs=24, mat=mats["tank_cladding"], cap_start=False, cap_end=False, uv_scale=0.18
        )

    return gb.finalize_object(collection)


def build_manifold_pipes(mats, collection):
    """
    Heavy curved flanged cryogenic manifold piping networks (ALL >= 24 segments,
    circular fillet bends, bolted collar flanges, valve handwheels, pipe racks).
    """
    gb = GeoBuilder(
        "SK_Manifold_Pipes",
        [mats["pipe_cryo"], mats["armor_dark"], mats["tank_cladding"]],
    )
    mp = mats["pipe_cryo"]
    md = mats["armor_dark"]
    mt = mats["tank_cladding"]

    # 1. Four Primary Cryo Feed Trunklines (R=0.92m) sweeping out of South Bunker into South Tank!
    for sx in (-1.0, 1.0):
        # Inner pair sweeping smoothly up from Bunker roof accumulators into South Tank lower belly
        x_in = sx * 2.6
        gb.add_swept_pipe(
            [(x_in, -16.2, 9.6), (x_in, -16.2, 12.6), (x_in, -12.6, 12.6), (x_in, -11.4, 11.4)],
            radius=0.88, segs=24, mat_pipe=mp, mat_flange=md, bend_radius=1.65
        )
        # Outer sweeping curved header from Bunker flanks into South Tank lower shoulder
        x_out = sx * 9.8
        gb.add_swept_pipe(
            [(x_out, -15.8, 5.2), (x_out + sx * 2.8, -15.8, 5.2), (x_out + sx * 2.8, -11.2, 5.2), (x_out + sx * 2.8, -11.2, 8.8), (x_out + sx * 1.4, -10.8, 9.2)],
            radius=0.78, segs=24, mat_pipe=mp, mat_flange=md, bend_radius=1.55
        )

    # 2. Four Overhead Inter-Tank Cryo Crossover Arches spanning the central canyon (South <-> North Tank)
    for tx in (-11.2, -3.8, 3.8, 11.2):
        gb.add_swept_pipe(
            [
                (tx, -7.6, 16.8),
                (tx, -7.6, 20.4),
                (tx, 0.6, 22.8),
                (tx, 8.8, 22.8),
                (tx, 8.8, 20.1),
            ],
            radius=0.82, segs=24, mat_pipe=mp, mat_flange=md, bend_radius=1.85
        )
        # Inline valve handwheel at the canyon crest
        gb.add_valve_handwheel((tx, 0.6, 24.05), (0.0, 0.0, 1.0), 0.58, mt, md)

    # 3. Massive Tank-to-Condenser Steam Transfer Headers (R=1.12m, 24 segs!)
    # North Tank East/West domes -> Primary 44m North Condenser Stacks
    for sx in (-1.0, 1.0):
        # Upper steam transfer header curving from North Tank dome into Condenser mid-tier (Z = 18.8m)
        gb.add_swept_pipe(
            [
                (sx * 19.6, 8.8, 19.8),
                (sx * 22.8, 8.8, 21.8),
                (sx * 24.4, 8.8, 21.8),
                (sx * 25.8, 8.8, 19.5),
            ],
            radius=1.08, segs=24, mat_pipe=mp, mat_flange=md, bend_radius=1.9
        )
        # Lower condensate return header from Condenser base into North Tank lower flank
        gb.add_swept_pipe(
            [
                (sx * 25.4, 6.2, 6.5),
                (sx * 22.8, 6.2, 6.5),
                (sx * 22.8, 8.8, 8.4),
                (sx * 20.6, 8.8, 9.6),
            ],
            radius=0.82, segs=24, mat_pipe=mp, mat_flange=md, bend_radius=1.6
        )

        # South Tank East/West domes -> Auxiliary South Condenser Stacks
        gb.add_swept_pipe(
            [
                (sx * 17.8, -7.6, 16.4),
                (sx * 21.6, -7.6, 18.6),
                (sx * 24.2, -7.6, 18.6),
                (sx * 25.6, -7.6, 16.8),
            ],
            radius=0.96, segs=24, mat_pipe=mp, mat_flange=md, bend_radius=1.75
        )
        # Low-level South Tank to South Stack balance header
        gb.add_swept_pipe(
            [
                (sx * 24.8, -10.8, 5.4),
                (sx * 22.0, -10.8, 5.4),
                (sx * 22.0, -7.6, 7.2),
                (sx * 19.8, -7.6, 8.2),
            ],
            radius=0.72, segs=24, mat_pipe=mp, mat_flange=md, bend_radius=1.45
        )

    # 4. North Rear Annex Pump Feed Headers -> North Tank Rear Flank
    for sx in (-1.0, 1.0):
        gb.add_swept_pipe(
            [
                (sx * 3.6, 18.2, 8.8),
                (sx * 3.6, 18.2, 12.6),
                (sx * 3.6, 14.2, 12.6),
                (sx * 3.6, 13.8, 12.0),
            ],
            radius=0.84, segs=24, mat_pipe=mp, mat_flange=md, bend_radius=1.55
        )
        gb.add_swept_pipe(
            [
                (sx * 7.8, 17.6, 4.6),
                (sx * 12.4, 17.6, 4.6),
                (sx * 12.4, 13.8, 4.6),
                (sx * 12.4, 13.8, 9.6),
                (sx * 12.4, 12.8, 10.6),
            ],
            radius=0.68, segs=24, mat_pipe=mp, mat_flange=md, bend_radius=1.35
        )

    # 5. Sub-Coolant Twin Pipe Rack running the length of the Central Canyon (Y = +0.8m, Z = 4.2m & 5.6m)
    for pz in (4.0, 5.4):
        gb.add_swept_pipe(
            [(-25.5, 0.8, pz), (-15.0, 0.8, pz), (0.0, 0.8, pz), (15.0, 0.8, pz), (25.5, 0.8, pz)],
            radius=0.52, segs=24, mat_pipe=mp, mat_flange=md, add_joint_flanges=False
        )
        for fx in (-20.0, -10.0, 0.0, 10.0, 20.0):
            gb.add_flange_collar((fx, 0.8, pz), (1.0, 0.0, 0.0), 0.51, 0.72, 0.22, segs=24, mat=md, bolt_count=6)
    # Pipe rack steel H-frame supports anchored down to deck
    for sx in (-20.0, -10.0, 0.0, 10.0, 20.0):
        gb.add_beam((sx, -0.2, 1.45), (sx, -0.2, 6.2), 0.28, 0.28, md)
        gb.add_beam((sx, 1.8, 1.45), (sx, 1.8, 6.2), 0.28, 0.28, md)
        gb.add_beam((sx, -0.35, 3.45), (sx, 1.95, 3.45), 0.26, 0.26, md)
        gb.add_beam((sx, -0.35, 4.85), (sx, 1.95, 4.85), 0.26, 0.26, md)

    # 6. Twin High-Pressure Cryo Perimeter Conduit Loops along Front South Deck (Y = -14.8m -> South Stacks)
    for sx in (-1.0, 1.0):
        gb.add_swept_pipe(
            [
                (sx * 10.6, -16.8, 3.2),
                (sx * 16.5, -16.8, 3.2),
                (sx * 21.5, -15.2, 3.2),
                (sx * 24.5, -12.2, 3.2),
                (sx * 25.5, -10.0, 4.2),
            ],
            radius=0.46, segs=24, mat_pipe=mp, mat_flange=md, bend_radius=1.25
        )
        # Support stanchions under perimeter pipe
        for px, py in ((sx * 15.0, -16.8), (sx * 20.8, -15.4)):
            gb.add_beam((px, py, 1.45), (px, py, 3.0), 0.24, 0.24, md)

    return gb.finalize_object(collection)


def _add_catwalk_span(gb, p0, p1, width, mat_grate, mat_dark, rail_left=True, rail_right=True, truss_depth=0.72, post_step=2.4):
    """
    Build a detailed elevated grated catwalk span between p0 and p1 (same Z):
      - Grated walkway deck + chamfered side channels + toe kick-plates
      - Underside steel Warren truss girders
      - Vertical handrail stanchions + top rail (+1.10m) + mid rail (+0.55m)
    """
    v0 = Vector(p0)
    v1 = Vector(p1)
    d = v1 - v0
    L = d.length
    if L < 0.2:
        return
    fwd = d / L
    up = Vector((0.0, 0.0, 1.0))
    right = fwd.cross(up).normalized()
    hw = width * 0.5
    mid = 0.5 * (v0 + v1)
    rot_z = math.atan2(fwd.y, fwd.x)

    # Grated deck slab
    gb.add_box(mid - up * 0.07, (L, width, 0.14), mat_grate, bevel=0.015, uv_scale=0.38, rot_euler=(0.0, 0.0, rot_z))
    # Side channel edge beams & toe-boards
    for side in (-1.0, 1.0):
        s_off = right * (side * (hw + 0.06))
        gb.add_beam(v0 + s_off - up * 0.04, v1 + s_off - up * 0.04, 0.12, 0.28, mat_dark)
        # Bottom truss chord & Warren diagonals
        if truss_depth > 0.15:
            gb.add_beam(v0 + s_off - up * truss_depth, v1 + s_off - up * truss_depth, 0.11, 0.11, mat_dark)
            n_bays = max(2, int(round(L / 2.2)))
            for ib in range(n_bays):
                t0 = ib / float(n_bays)
                t1 = (ib + 1) / float(n_bays)
                q0 = v0.lerp(v1, t0) + s_off
                q1 = v0.lerp(v1, t1) + s_off
                gb.add_beam(q0 - up * 0.10, q0 - up * truss_depth, 0.09, 0.09, mat_dark)
                if ib % 2 == 0:
                    gb.add_beam(q0 - up * 0.10, q1 - up * truss_depth, 0.08, 0.08, mat_dark)
                else:
                    gb.add_beam(q0 - up * truss_depth, q1 - up * 0.10, 0.08, 0.08, mat_dark)

    # Handrails (left = -right, right = +right)
    n_posts = max(2, int(round(L / post_step)) + 1)
    for side, enabled in ((-1.0, rail_left), (1.0, rail_right)):
        if not enabled:
            continue
        r_off = right * (side * (hw + 0.02))
        gb.add_beam(v0 + r_off + up * 1.10, v1 + r_off + up * 1.10, 0.065, 0.065, mat_dark)
        gb.add_beam(v0 + r_off + up * 0.56, v1 + r_off + up * 0.56, 0.048, 0.048, mat_dark)
        for ip in range(n_posts):
            tp = ip / float(n_posts - 1)
            q = v0.lerp(v1, tp) + r_off
            gb.add_beam(q, q + up * 1.12, 0.065, 0.065, mat_dark)


def _add_industrial_stair(gb, p_bot, p_top, width, mat_grate, mat_dark):
    """Sloped industrial staircase with twin stringers, individual grated treads, and sloped handrails."""
    v0 = Vector(p_bot)
    v1 = Vector(p_top)
    d = v1 - v0
    horiz = Vector((d.x, d.y, 0.0))
    if horiz.length < 0.2:
        return
    fwd_h = horiz.normalized()
    up = Vector((0.0, 0.0, 1.0))
    right = fwd_h.cross(up).normalized()
    hw = width * 0.5
    rot_z = math.atan2(fwd_h.y, fwd_h.x)

    # Twin sloped side stringers + handrails
    for side in (-1.0, 1.0):
        s_off = right * (side * (hw + 0.06))
        gb.add_beam(v0 + s_off, v1 + s_off, 0.12, 0.28, mat_dark)
        gb.add_beam(v0 + s_off + up * 1.08, v1 + s_off + up * 1.08, 0.065, 0.065, mat_dark)
        gb.add_beam(v0 + s_off + up * 0.56, v1 + s_off + up * 0.56, 0.045, 0.045, mat_dark)
        for k in range(5):
            tk = k / 4.0
            q = v0.lerp(v1, tk) + s_off
            gb.add_beam(q, q + up * 1.10, 0.06, 0.06, mat_dark)

    # Individual horizontal stair treads
    dz = abs(v1.z - v0.z)
    n_steps = max(5, int(round(dz / 0.30)))
    tread_d = horiz.length / float(n_steps) * 1.12
    for i in range(n_steps):
        t = (i + 0.5) / float(n_steps)
        pt = v0.lerp(v1, t)
        gb.add_box(pt, (tread_d, width, 0.06), mat_grate, bevel=0.01, uv_scale=0.45, rot_euler=(0.0, 0.0, rot_z))


def build_elevated_catwalks(mats, collection):
    """
    Three-tier elevated industrial grated catwalk network with handrails, Warren trusses,
    anchored support columns, industrial stairways, and portal amber beacons.
    """
    gb = GeoBuilder(
        "SK_Elevated_Catwalks",
        [mats["catwalk_grate"], mats["armor_dark"], mats["hazard_amber"]],
    )
    mg = mats["catwalk_grate"]
    md = mats["armor_dark"]
    ma = mats["hazard_amber"]

    # --- LEVEL 1 (Z = 8.20m): Front Bunker Roof Gallery extending East & West to South Stacks ---
    # West & East wings from Bunker roof (X = +/-10.2) to South Stacks (X = +/-24.6) at Y = -14.8m
    _add_catwalk_span(gb, (-24.6, -14.8, 8.20), (-10.2, -14.8, 8.20), 2.1, mg, md, rail_left=True, rail_right=True)
    _add_catwalk_span(gb, (10.2, -14.8, 8.20), (24.6, -14.8, 8.20), 2.1, mg, md, rail_left=True, rail_right=True)
    # Front bunker roof safety perimeter handrail along Y = -19.8m
    _add_catwalk_span(gb, (-10.0, -18.8, 8.20), (10.0, -18.8, 8.20), 1.8, mg, md, rail_left=False, rail_right=True, truss_depth=0.0)
    # Support columns for Level 1 wings down to ground pad Z = 1.45m
    for sx in (-21.0, -15.5, 15.5, 21.0):
        for dy in (-0.95, 0.95):
            gb.add_beam((sx, -14.8 + dy, 1.45), (sx, -14.8 + dy, 7.65), 0.26, 0.26, md)
        gb.add_beam((sx, -15.75, 4.5), (sx, -13.85, 7.5), 0.16, 0.16, md)
        gb.add_beam((sx, -13.85, 4.5), (sx, -15.75, 7.5), 0.16, 0.16, md)

    # Twin Ground-to-Level-1 Industrial Staircases flanking the Cryo-Pump Bunker!
    _add_industrial_stair(gb, (-18.5, -18.2, 1.50), (-11.6, -14.8, 8.20), 1.65, mg, md)
    _add_industrial_stair(gb, (18.5, -18.2, 1.50), (11.6, -14.8, 8.20), 1.65, mg, md)

    # --- LEVEL 2 (Z = 15.6m): Central Canyon Catwalk Spine + Cross Bridges ---
    _add_catwalk_span(gb, (-24.5, 0.8, 15.6), (24.5, 0.8, 15.6), 2.4, mg, md, rail_left=True, rail_right=True, truss_depth=0.95)
    # Heavy steel A-frame support towers anchoring the central canyon catwalk down to the pad
    for sx in (-20.0, -9.5, 9.5, 20.0):
        gb.add_beam((sx, -0.45, 1.45), (sx, -0.45, 14.8), 0.34, 0.34, md)
        gb.add_beam((sx, 2.05, 1.45), (sx, 2.05, 14.8), 0.34, 0.34, md)
        for zh in (4.5, 8.5, 12.2):
            gb.add_beam((sx, -0.45, zh), (sx, 2.05, zh), 0.22, 0.22, md)
            gb.add_beam((sx, -0.45, zh - 2.6), (sx, 2.05, zh), 0.16, 0.16, md)

    # Transverse walkways from Central Canyon Catwalk to South Stack & North Stack inspection bays
    for sx in (-23.5, 23.5):
        _add_catwalk_span(gb, (sx, -4.6, 15.6), (sx, 5.2, 15.6), 1.9, mg, md, rail_left=True, rail_right=True)
        # Diagonal knee-brace struts under transverse bridges
        gb.add_beam((sx, -4.6, 11.8), (sx, -1.8, 14.9), 0.24, 0.24, md)
        gb.add_beam((sx, 5.2, 11.8), (sx, 2.4, 14.9), 0.24, 0.24, md)

    # Twin Staircases from Level 1 (Z = 8.2m) up to Level 2 West/East landings (Z = 15.6m)
    _add_industrial_stair(gb, (-23.5, -14.2, 8.20), (-23.5, -5.0, 15.60), 1.65, mg, md)
    _add_industrial_stair(gb, (23.5, -14.2, 8.20), (23.5, -5.0, 15.60), 1.65, mg, md)

    # --- LEVEL 3 (Z = 22.8m): High-Altitude Upper Tank Inspection Gantry (North Tank Crest) ---
    _add_catwalk_span(gb, (-24.5, 8.8, 22.8), (24.5, 8.8, 22.8), 1.85, mg, md, rail_left=True, rail_right=True, truss_depth=0.68)
    # Saddle strut legs seating the Level 3 Gantry directly onto North Tank armored ribs
    for sx in (-19.8, -11.88, -3.96, 3.96, 11.88, 19.8):
        for dy in (-0.95, 0.95):
            gb.add_beam((sx, 8.8 + dy, 20.4), (sx, 8.8 + dy, 22.2), 0.22, 0.22, md)
    # Overhead portal gantry arches with caged amber beacons at X = +/-16.0m on Level 2 & Level 3
    for sx in (-16.0, 16.0):
        gb.add_beam((sx, -0.45, 15.6), (sx, -0.45, 19.2), 0.24, 0.24, md)
        gb.add_beam((sx, 2.05, 15.6), (sx, 2.05, 19.2), 0.24, 0.24, md)
        gb.add_beam((sx, -0.60, 19.2), (sx, 2.20, 19.2), 0.28, 0.34, md)
        _add_amber_beacon_unit(gb, (sx, 0.8, 19.38), (0.0, 0.0, 1.0), 0.66, md, ma)

    return gb.finalize_object(collection)


def _add_tank_snow_blanket(gb, x0, x1, y_center, z_center, r_tank, rib_xs, mat_snow, seed=10):
    """
    Build an organically wind-sculpted snow & frost rime blanket draped across the upper arc
    of a horizontal cryo tank, with irregular wind-scalloped side edges, deeper drifts tucked
    between circumferential ribs, and natural sastrugi surface ripples.
    """
    m_idx = gb.mid(mat_snow)
    uv_l = gb.uv_layer
    nx = 60
    na = 24
    rng = np.random.default_rng(seed)
    p1, p2, p3, p4, p5 = rng.random(5) * math.pi * 2.0

    grid = []
    for ix in range(nx + 1):
        u_t = ix / float(nx)
        px = x0 + (x1 - x0) * u_t
        # Smooth organic end taper near pressure domes
        end_fade = math.sin(u_t * math.pi) ** 0.55
        # Deeper snow pillowing in the recessed bays between armored ribs
        min_rib_d = min(abs(px - rx) for rx in rib_xs)
        rib_pillow = 0.52 + 0.48 * min(1.0, min_rib_d / 1.25)

        # Organically scalloped south (-ang) and north (+ang) drift edge angles along X!
        ang_south = -math.radians(
            38.0
            + 16.0 * math.sin(px * 0.24 + p1)
            + 9.0 * math.cos(px * 0.58 + p2)
            + 5.0 * math.sin(px * 1.15 + p4)
        ) * (0.45 + 0.55 * end_fade)
        ang_north = math.radians(
            52.0
            + 14.0 * math.cos(px * 0.21 + p3)
            + 8.0 * math.sin(px * 0.52 + p5)
            + 5.0 * math.cos(px * 1.08 + p1)
        ) * (0.45 + 0.55 * end_fade)

        row = []
        for ia in range(na + 1):
            v_t = ia / float(na)
            ang = ang_south + (ang_north - ang_south) * v_t
            edge_fade = math.sin(v_t * math.pi)
            wind_skew = 0.80 + 0.34 * math.sin(ang + 0.42)
            drift = (
                0.52
                + 0.28 * math.sin(px * 0.30 + ang * 2.4 + p1)
                + 0.16 * math.cos(px * 0.68 - ang * 3.2 + p2)
                + 0.09 * math.sin(px * 1.35 + ang * 4.5 + p3)
            )
            thick = 0.78 * end_fade * (edge_fade ** 0.78) * rib_pillow * wind_skew * drift
            if ia == 0 or ia == na or ix == 0 or ix == nx:
                rr = r_tank - 0.10
            else:
                rr = r_tank + 0.03 + thick
            py = y_center + math.sin(ang) * rr
            pz = z_center + math.cos(ang) * rr
            row.append(gb.bm.verts.new((px, py, pz)))
        grid.append(row)

    faces = []
    for ix in range(nx):
        for ia in range(na):
            f = gb._make_face(
                [grid[ix][ia], grid[ix + 1][ia], grid[ix + 1][ia + 1], grid[ix][ia + 1]],
                m_idx, smooth=True
            )
            if f:
                faces.append(f)
    for f in faces:
        for loop in f.loops:
            co = loop.vert.co
            loop[uv_l].uv = (co.x * 0.14, co.y * 0.14)
    return faces


def build_snow_and_frost_rime(mats, north_ribs, south_ribs, collection):
    """
    Starkiller Base wind-sculpted snow drifts & frozen frost rime accretions on:
      - Upper backs of both colossal cryo tanks (nested between circumferential ribs)
      - Bunker & North Annex roof ledges
      - Upper pipe crossover crests (rime caps)
      - Foundation pad corners & perimeter snow berms
    """
    gb = GeoBuilder("SK_Snow_Frost_Rime", [mats["snow_frost"]])
    ms = mats["snow_frost"]

    # 1. Upper tank snow blankets (North & South cryo drums)
    _add_tank_snow_blanket(gb, -19.4, 19.4, 8.8, 13.8, 6.9, north_ribs, ms, seed=111)
    _add_tank_snow_blanket(gb, -17.6, 17.6, -7.6, 11.0, 6.2, south_ribs, ms, seed=222)

    # 2. Frost rime snow pillows perched on the South Bunker & North Annex roofs
    gb.add_sculpted_snow_drift((-7.8, -17.8, 8.12), (2.4, 1.5, 0.58), ms, seed=301, segs_u=24, segs_v=7)
    gb.add_sculpted_snow_drift((7.6, -17.9, 8.12), (2.6, 1.4, 0.54), ms, seed=302, segs_u=24, segs_v=7)
    gb.add_sculpted_snow_drift((0.0, -15.4, 8.12), (3.4, 1.3, 0.48), ms, seed=303, segs_u=24, segs_v=7)
    gb.add_sculpted_snow_drift((-5.6, 18.6, 7.18), (2.8, 1.4, 0.52), ms, seed=304, segs_u=24, segs_v=7)
    gb.add_sculpted_snow_drift((5.8, 18.4, 7.18), (2.5, 1.3, 0.48), ms, seed=305, segs_u=24, segs_v=7)

    # 3. Frost rime drifts perched on condenser stack collar ledges (Z = 10.5m and Z = 8.1m)
    for sx in (-1.0, 1.0):
        gb.add_sculpted_snow_drift((sx * 29.8, 10.6, 10.55), (2.1, 1.9, 0.62), ms, seed=401 + int(sx > 0), segs_u=24, segs_v=6)
        gb.add_sculpted_snow_drift((sx * 29.2, -9.4, 8.15), (1.7, 1.6, 0.52), ms, seed=411 + int(sx > 0), segs_u=24, segs_v=6)

    # 4. Sculpted Starkiller snow banks tucked naturally onto deck corners, cradles & bunker flanks
    # (Kept strictly within X=[-35.8, +35.8], Y=[-22.8, +22.8] to maintain crisp ~72m x 46m footprint!)
    corner_drifts = [
        ((-27.8, -16.8, 1.46), (4.4, 2.8, 0.92), 501),
        ((27.6, -16.9, 1.46), (4.5, 2.7, 0.88), 502),
        ((-28.4, 16.4, 1.46), (4.2, 2.9, 1.05), 503),
        ((28.2, 16.2, 1.46), (4.4, 2.8, 1.00), 504),
        ((-13.8, -17.6, 1.46), (3.4, 2.1, 0.68), 505),
        ((14.0, -17.5, 1.46), (3.2, 2.1, 0.65), 506),
        ((-15.8, 17.4, 1.46), (4.2, 2.4, 0.86), 507),
        ((15.6, 17.5, 1.46), (4.4, 2.3, 0.82), 508),
        ((-23.0, 0.6, 1.46), (3.2, 2.6, 0.64), 509),
        ((23.1, 0.8, 1.46), (3.0, 2.5, 0.62), 510),
        # Lower skirt snow drifts tucked right along foundation chamfer bevels at Z = 0.0m
        ((-31.6, -18.8, 0.0), (3.2, 2.4, 1.12), 511),
        ((31.5, -18.9, 0.0), (3.3, 2.3, 1.08), 512),
        ((-31.8, 18.6, 0.0), (3.3, 2.5, 1.18), 513),
        ((31.7, 18.7, 0.0), (3.2, 2.4, 1.14), 514),
    ]
    for pos, rads, sd in corner_drifts:
        gb.add_sculpted_snow_drift(pos, rads, ms, seed=sd, segs_u=24, segs_v=8)

    # 5. Pipe crest rime caps along the 4 overhead inter-tank crossover arches
    for idx, tx in enumerate((-11.2, -3.8, 3.8, 11.2)):
        gb.add_sculpted_snow_drift((tx, 4.6, 23.48), (0.72, 3.4, 0.36), ms, seed=600 + idx, segs_u=24, segs_v=6)

    return gb.finalize_object(collection, recalc_normals=False)


# ---------------------------------------------------------------------------
# Export, Re-Import Verification & Blender 5.3 EEVEE Hero Render
# ---------------------------------------------------------------------------

def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def set_eevee_engine(scene):
    prop = scene.render.bl_rna.properties["engine"]
    valid = {item.identifier for item in prop.enum_items}
    for cand in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT", "CYCLES"):
        if cand in valid:
            scene.render.engine = cand
            return cand
    return scene.render.engine


def export_glb(filepath):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    desired = {
        "filepath": filepath,
        "export_format": "GLB",
        "use_selection": False,
        "export_apply": True,
        "export_normals": True,
        "export_tangents": True,
        "export_materials": "EXPORT",
        "export_yup": True,
        "export_lights": False,
        "export_cameras": False,
        "export_image_format": "AUTO",
    }
    valid_props = set(bpy.ops.export_scene.gltf.get_rna_type().properties.keys())
    kwargs = {k: v for k, v in desired.items() if k in valid_props}
    bpy.ops.export_scene.gltf(**kwargs)


def inspect_scene_metrics():
    depsgraph = bpy.context.evaluated_depsgraph_get()
    total_tris = 0
    total_verts = 0
    mesh_objs = 0
    mn = Vector((1e9, 1e9, 1e9))
    mx = Vector((-1e9, -1e9, -1e9))
    mat_names = set()
    img_count = len(bpy.data.images)

    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        mesh_objs += 1
        me_eval = obj.evaluated_get(depsgraph).to_mesh()
        me_eval.calc_loop_triangles()
        total_tris += len(me_eval.loop_triangles)
        total_verts += len(me_eval.vertices)
        for m in obj.data.materials:
            if m:
                mat_names.add(m.name)
        mat_w = obj.matrix_world
        for corner in obj.bound_box:
            wc = mat_w @ Vector(corner)
            mn.x = min(mn.x, wc.x)
            mn.y = min(mn.y, wc.y)
            mn.z = min(mn.z, wc.z)
            mx.x = max(mx.x, wc.x)
            mx.y = max(mx.y, wc.y)
            mx.z = max(mx.z, wc.z)
        obj.evaluated_get(depsgraph).to_mesh_clear()

    dims = mx - mn
    return {
        "mesh_objs": mesh_objs,
        "tris": total_tris,
        "verts": total_verts,
        "materials": len(mat_names),
        "images": img_count,
        "min": (round(mn.x, 2), round(mn.y, 2), round(mn.z, 2)),
        "max": (round(mx.x, 2), round(mx.y, 2), round(mx.z, 2)),
        "dims": (round(dims.x, 2), round(dims.y, 2), round(dims.z, 2)),
    }


def setup_starkiller_eevee_render(scene, bbox_min, bbox_max):
    """Configure dramatic TFA Starkiller Base sub-arctic lighting and hero 3/4 camera."""
    eng = set_eevee_engine(scene)
    print(f"[Agent11] Render engine selected: {eng}")

    scene.render.resolution_x = 1600
    scene.render.resolution_y = 900
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = HERO_PNG

    if hasattr(scene, "eevee"):
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = 48
        if hasattr(scene.eevee, "use_raytracing"):
            scene.eevee.use_raytracing = True
        if hasattr(scene.eevee, "use_shadows"):
            scene.eevee.use_shadows = True

    # Color management: AgX cinematic tone mapping
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        try:
            scene.view_settings.view_transform = "Filmic"
        except Exception:
            pass
    scene.view_settings.exposure = 0.15

    # Sub-arctic twilight/overcast Starkiller Base gradient sky world
    world = bpy.data.worlds.new("Starkiller_Sky")
    scene.world = world
    if world.node_tree is None and hasattr(world, "use_nodes"):
        world.use_nodes = True
    wnt = world.node_tree
    wnt.nodes.clear()
    w_out = wnt.nodes.new("ShaderNodeOutputWorld")
    w_bg = wnt.nodes.new("ShaderNodeBackground")
    w_bg.inputs["Strength"].default_value = 1.15
    tex_coord = wnt.nodes.new("ShaderNodeTexCoord")
    sep_xyz = wnt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = wnt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.09, 0.13, 0.19, 1.0)  # Ground bounce slate-blue
    e_hor = ramp.color_ramp.elements.new(0.06)
    e_hor.color = (0.34, 0.44, 0.56, 1.0)  # Cold frosty horizon glow
    ramp.color_ramp.elements[1].position = 0.55
    ramp.color_ramp.elements[1].color = (0.07, 0.12, 0.21, 1.0)  # Deep alpine dusk zenith
    wnt.links.new(tex_coord.outputs["Generated"], sep_xyz.inputs["Vector"])
    wnt.links.new(sep_xyz.outputs["Z"], ramp.inputs["Fac"])
    wnt.links.new(ramp.outputs["Color"], w_bg.inputs["Color"])
    wnt.links.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    # Snowy Starkiller ground plane at Z = 0.0m (hides -8m embed skirt cleanly, receives crisp shadows)
    bpy.ops.mesh.primitive_plane_add(size=420.0, location=(0.0, 0.0, 0.0))
    ground = bpy.context.active_object
    ground.name = "Verify_Snow_Ground"
    gmat = bpy.data.materials.new("Verify_Snow_Mat")
    if gmat.node_tree is None and hasattr(gmat, "use_nodes"):
        gmat.use_nodes = True
    gbsdf = gmat.node_tree.nodes.get("Principled BSDF")
    if gbsdf:
        gbsdf.inputs["Base Color"].default_value = (0.64, 0.72, 0.82, 1.0)
        gbsdf.inputs["Roughness"].default_value = 0.90
    ground.data.materials.append(gmat)

    # Low crisp arctic sun key light (from South-West, casting deep sculptural shadows across ribs & pipes)
    sun_data = bpy.data.lights.new("SK_Sun_Key", type="SUN")
    sun_data.energy = 4.2
    sun_data.color = (0.95, 0.97, 1.00)
    sun_data.angle = math.radians(1.5)
    sun_obj = bpy.data.objects.new("SK_Sun_Key", sun_data)
    scene.collection.objects.link(sun_obj)
    sun_obj.rotation_euler = (math.radians(64.0), math.radians(-16.0), math.radians(-42.0))

    # Cool glacial rim light from North-East to outline the 44m condenser stacks & snow caps
    rim_data = bpy.data.lights.new("SK_Arctic_Rim", type="SUN")
    rim_data.energy = 1.65
    rim_data.color = (0.56, 0.80, 1.00)
    rim_data.angle = math.radians(3.5)
    rim_obj = bpy.data.objects.new("SK_Arctic_Rim", rim_data)
    scene.collection.objects.link(rim_obj)
    rim_obj.rotation_euler = (math.radians(50.0), math.radians(14.0), math.radians(138.0))

    # Subtle localized ice-blue fill aimed purely at the front Cryo-Pump Bunker gauge bay
    fill_data = bpy.data.lights.new("SK_Bunker_CryoFill", type="AREA")
    fill_data.energy = 1400.0
    fill_data.color = (0.35, 0.85, 1.00)
    fill_data.size = 8.0
    fill_obj = bpy.data.objects.new("SK_Bunker_CryoFill", fill_data)
    scene.collection.objects.link(fill_obj)
    fill_obj.location = (0.0, -29.0, 5.0)
    fill_dir = Vector((0.0, -16.0, 5.5)) - fill_obj.location
    fill_obj.rotation_euler = fill_dir.to_track_quat("-Z", "Y").to_euler()

    # Heroic 3/4 Camera framing the entire 72m x 46m x 44m complex cleanly from South-West
    cam_data = bpy.data.cameras.new("SK_Hero_Cam")
    cam_data.lens = 33.0
    cam_data.clip_start = 0.5
    cam_data.clip_end = 800.0
    cam_obj = bpy.data.objects.new("SK_Hero_Cam", cam_data)
    scene.collection.objects.link(cam_obj)

    target = Vector((0.0, 1.0, 18.0))
    cam_loc = Vector((-62.0, -72.0, 24.5))
    cam_obj.location = cam_loc
    look_vec = target - cam_loc
    cam_obj.rotation_euler = look_vec.to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_obj


def main():
    t0 = time.time()
    print("[Agent11] Starting First Order Cryo Silo AAA build...")
    print(f"[Agent11] Blender version: {bpy.app.version_string}")

    clear_scene()
    scene = bpy.context.scene
    col = scene.collection

    # Step 1: Generate 1K PBR textures on disk in scratch\starkiller_v273\tex_agent11\
    print(f"[Agent11] Generating 1024x1024 PBR texture sets into: {TEX_DIR}")
    tex_dict = generate_all_textures()
    print(f"[Agent11] Saved {len(tex_dict)} PBR texture sets to disk.")

    # Step 2: Build packed Blender PBR materials
    mats = build_materials(tex_dict)
    try:
        bpy.ops.file.pack_all()
    except Exception:
        pass
    print(f"[Agent11] Built and packed {len(mats)} materials ({len(bpy.data.images)} packed images).")

    # Step 3: Build AAA architectural subsystems
    print("[Agent11] Building foundation plinth & -8.0m embed skirt...")
    build_foundation_and_skirt(mats, col)

    print("[Agent11] Building twin colossal 32-segment ribbed cryo-coolant pressure tanks...")
    _, north_ribs, south_ribs = build_twin_cryo_tanks(mats, col)

    print("[Agent11] Building four flanking vertical steam condenser stacks (up to Z=+44.0m)...")
    build_condenser_stacks(mats, col)

    print("[Agent11] Building armored cryo-pump bunker, pressure gauges & amber hazard beacons...")
    build_armored_cryo_pump_bunker(mats, col)

    print("[Agent11] Building heavy curved flanged manifold pipe networks (>=24 segs)...")
    build_manifold_pipes(mats, col)

    print("[Agent11] Building elevated grated catwalks, Warren trusses, handrails & staircases...")
    build_elevated_catwalks(mats, col)

    print("[Agent11] Building Starkiller frost rime & wind-sculpted snow drifts...")
    build_snow_and_frost_rime(mats, north_ribs, south_ribs, col)

    # Pre-export metrics check
    pre_m = inspect_scene_metrics()
    print(f"[Agent11] Pre-export metrics: {pre_m}")

    # Step 4: Export GLB
    print(f"[Agent11] Exporting GLB to: {EXPORT_GLB}")
    export_glb(EXPORT_GLB)
    glb_kb = os.path.getsize(EXPORT_GLB) / 1024.0
    print(f"[Agent11] Exported GLB size: {glb_kb:.1f} KB")

    # Step 5: Clean scene, re-import exported GLB, verify metrics & render EEVEE hero PNG
    print("[Agent11] Clearing scene and re-importing GLB for Blender 5.3 EEVEE verification...")
    clear_scene()
    scene = bpy.context.scene
    bpy.ops.import_scene.gltf(filepath=EXPORT_GLB)

    re_m = inspect_scene_metrics()
    print(f"[Agent11] Re-imported GLB metrics: {re_m}")
    assert re_m["tris"] >= 18000, f"Triangle count {re_m['tris']} below 18,000 AAA minimum!"

    os.makedirs(os.path.dirname(HERO_PNG), exist_ok=True)
    setup_starkiller_eevee_render(scene, re_m["min"], re_m["max"])
    print(f"[Agent11] Rendering EEVEE hero verification PNG to: {HERO_PNG}")
    bpy.ops.render.render(write_still=True)

    dt = time.time() - t0
    print(f"[Agent11] DONE in {dt:.1f}s | Tris={re_m['tris']} | Dims={re_m['dims']} | Z=[{re_m['min'][2]}, {re_m['max'][2]}] | Hero={HERO_PNG}")


if __name__ == "__main__":
    main()
