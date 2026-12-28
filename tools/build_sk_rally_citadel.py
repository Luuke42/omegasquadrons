# Build Film-Reference AAA First Order Rally Citadel, Central Blast Gate & Giant Crimson Banners
# Reference: Star Wars Episode VII The Force Awakens - Starkiller Base Rally Parade Backdrop (33823.webp)
# Target: Blender 5.3.1 -> Godot 4 glTF 2.0 (GLB) for Omega Squadrons
#
# Exclusive Deliverable:
#   C:\Users\roese\Documents\godot-squadrons\assets\env\sk_rally_citadel_aaa.glb
# Verification Renders:
#   <scratch>\starkiller_v273\agent04_rally_citadel_hero.png
#   <scratch>\starkiller_v273\agent04_rally_citadel_closeup.png
#
# Coordinate Convention:
#   Blender Z-up -> glTF/Godot Y-up via export_yup=True: (bx, by, bz) -> (gx=bx, gy=bz, gz=-by)
#   - Symmetric across X = 0.0 (total span ~210.0m, X in [-105.0, +105.0])
#   - Base seated cleanly at exact Z = 0.0 (Godot Y = 0.0) flush on Rally Platform deck
#   - Front facade (Blast Gate & Crimson Banners) faces -Y in Blender (+Z in Godot)
#   - Fortress bulk extends rearward into +Y in Blender (-Z in Godot) toward mountainside
#
# Strictly 7-bit ASCII.

import json
import math
import os
import struct
import time

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector
from PIL import Image

ROOT_DIR = r"C:\Users\roese\Documents\godot-squadrons"
OUT_GLB = os.path.join(ROOT_DIR, "assets", "env", "sk_rally_citadel_aaa.glb")
VERIFY_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\starkiller_v273"
)
TEX_DIR = os.path.join(VERIFY_DIR, "tex_sk_rally_citadel")

os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(VERIFY_DIR, exist_ok=True)
os.makedirs(TEX_DIR, exist_ok=True)

# Material slot indices
M_CONCRETE = 0
M_CONCRETE_DARK = 1
M_STEEL = 2
M_BANNER = 3
M_GATE_RED = 4
M_SNOW = 5
M_SLIT_WIN = 6
M_RED_TRIM = 7


# ==============================================================================
# 1. PROCEDURAL NOISE & IMAGE SAVING HELPERS
# ==============================================================================
def clamp01(arr):
    return np.clip(arr, 0.0, 1.0)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0 + 1e-8), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def save_jpg_rgb(path, arr_f32, quality=90, subsampling=2):
    u8 = np.clip(arr_f32 * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
    img = Image.fromarray(u8, mode="RGB")
    img.save(path, format="JPEG", quality=quality, optimize=True, subsampling=subsampling)
    return path


def tileable_value_noise(h, w, gh, gw, seed):
    rng = np.random.default_rng(seed)
    grid = rng.random((gh, gw), dtype=np.float32)
    yy = np.linspace(0.0, gh, h, endpoint=False, dtype=np.float32)
    xx = np.linspace(0.0, gw, w, endpoint=False, dtype=np.float32)
    y0 = np.floor(yy).astype(np.int32) % gh
    x0 = np.floor(xx).astype(np.int32) % gw
    y1 = (y0 + 1) % gh
    x1 = (x0 + 1) % gw
    fy = yy - np.floor(yy)
    fx = xx - np.floor(xx)
    fy = fy * fy * (3.0 - 2.0 * fy)
    fx = fx * fx * (3.0 - 2.0 * fx)
    v00 = grid[np.ix_(y0, x0)]
    v10 = grid[np.ix_(y0, x1)]
    v01 = grid[np.ix_(y1, x0)]
    v11 = grid[np.ix_(y1, x1)]
    top = v00 * (1.0 - fx[None, :]) + v10 * fx[None, :]
    bot = v01 * (1.0 - fx[None, :]) + v11 * fx[None, :]
    return top * (1.0 - fy[:, None]) + bot * fy[:, None]


def fbm_tileable(h, w, base_gh, base_gw, octaves, seed):
    acc = np.zeros((h, w), dtype=np.float32)
    amp = 0.5
    norm = 0.0
    for i in range(octaves):
        gh = base_gh * (2 ** i)
        gw = base_gw * (2 ** i)
        if gh > h or gw > w:
            break
        acc += tileable_value_noise(h, w, gh, gw, seed + i * 53) * amp
        norm += amp
        amp *= 0.5
    return acc / max(norm, 1e-6)


def height_to_normal(height_map, strength=3.0):
    dx = (np.roll(height_map, -1, axis=1) - np.roll(height_map, 1, axis=1)) * strength
    dy = (np.roll(height_map, 1, axis=0) - np.roll(height_map, -1, axis=0)) * strength
    nx = -dx
    ny = -dy
    nz = np.ones_like(height_map, dtype=np.float32)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    rgb = np.stack([nx * inv * 0.5 + 0.5, ny * inv * 0.5 + 0.5, nz * inv * 0.5 + 0.5], axis=-1)
    return clamp01(rgb)


def pack_orm(ao, rough, metal):
    return clamp01(np.stack([ao, rough, metal], axis=-1))


# ==============================================================================
# 2. FILM-REFERENCE PBR TEXTURE GENERATION (SAVED TO DISK BEFORE PACKING)
# ==============================================================================
def make_concrete_pbr(prefix, size, base_rgb, frost_amt, streak_amt, seed):
    """Monolithic cast-in-place brutalist First Order concrete (aligned large pours, zero brickwork)."""
    h = size
    w = size
    u = np.linspace(0.0, 1.0, w, endpoint=False, dtype=np.float32)
    v = np.linspace(1.0, 0.0, h, endpoint=False, dtype=np.float32)
    uu, vv = np.meshgrid(u, v)

    # Large aligned cast-in-place brutalist formwork pours (no brick stagger!)
    cols = 3
    rows = 4
    col_id = np.floor(uu * cols).astype(np.int32)
    row_id = np.floor(vv * rows).astype(np.int32)
    fx = (uu * cols) % 1.0
    fy = (vv * rows) % 1.0

    # Refined crisp architectural expansion joints
    sx = np.clip(1.0 - np.minimum(fx, 1.0 - fx) / 0.0085, 0.0, 1.0)
    sy = np.clip(1.0 - np.minimum(fy, 1.0 - fy) / 0.0110, 0.0, 1.0)
    seam = np.maximum(sx, sy)

    # Delicate horizontal concrete lift lines inside each monumental slab
    pour_line = np.clip(1.0 - np.abs(fy - 0.50) / 0.008, 0.0, 1.0) * 0.32

    # Subtle formwork tie-rod dimples (authentic brutalist concrete detail, understated)
    tx_d = np.minimum(np.abs(fx - 0.14), np.abs(fx - 0.86))
    ty_d = np.minimum(np.abs(fy - 0.24), np.abs(fy - 0.76))
    tie_r = np.sqrt((tx_d * 0.95) ** 2 + (ty_d * 0.72) ** 2)
    tie_hole = smoothstep(0.013, 0.005, tie_r)

    # Subtle per-pour tonal variance
    phash = ((col_id.astype(np.int64) * 73856093) ^ (row_id.astype(np.int64) * 19349663) ^ seed) & 0xFFFF
    ptint = (phash.astype(np.float32) / 65535.0) - 0.5

    # Rich multi-scale cast-concrete mottling, alpine meltwater streaks & micro-pitting
    n_mac = fbm_tileable(h, w, 5, 5, 5, seed + 11)
    n_med = fbm_tileable(h, w, 20, 20, 4, seed + 37)
    n_fine = fbm_tileable(h, w, 96, 96, 3, seed + 71)
    n_streak = fbm_tileable(h, w, 4, 28, 4, seed + 109)
    streaks = smoothstep(0.48, 0.82, n_streak) * streak_amt * (0.40 + 0.60 * (1.0 - fy))

    # Subtle alpine frost & rime clinging to cold concrete recesses
    frost_n = fbm_tileable(h, w, 10, 10, 4, seed + 149)
    frost_band = smoothstep(0.58, 0.85, frost_n) * frost_amt
    seam_frost = smoothstep(0.0, 0.05, 1.0 - fy) * (1.0 - smoothstep(0.05, 0.14, 1.0 - fy)) * frost_amt * 0.48
    frost = clamp01(frost_band + seam_frost)

    # Albedo synthesis (restrained seams so facades read as monumental cast monoliths!)
    base = np.zeros((h, w, 3), dtype=np.float32)
    for c in range(3):
        val = (
            base_rgb[c]
            + ptint * 0.032
            + (n_mac - 0.5) * 0.105
            + (n_med - 0.5) * 0.062
            + (n_fine - 0.5) * 0.034
        )
        val *= (1.0 - streaks * 0.44)
        val *= (1.0 - seam * 0.28 - pour_line * 0.12 - tie_hole * 0.24)
        base[:, :, c] = val

    frost_col = np.array([0.84, 0.89, 0.95], dtype=np.float32)[None, None, :]
    base = base * (1.0 - frost[:, :, None]) + frost_col * frost[:, :, None]

    # ORM: AO (Red), Roughness (Green), Metallic (Blue)
    ao = clamp01(1.0 - seam * 0.34 - tie_hole * 0.32 - pour_line * 0.12 - streaks * 0.18)
    rough = clamp01(
        0.77
        + (n_mac - 0.5) * 0.14
        + (n_med - 0.5) * 0.08
        + seam * 0.14
        - streaks * 0.05
        + frost * 0.11
    )
    metal = np.full((h, w), 0.03, dtype=np.float32) * (1.0 - frost)

    ht = clamp01(
        0.62
        + ptint * 0.018
        + (n_mac - 0.5) * 0.045
        + (n_med - 0.5) * 0.065
        + (n_fine - 0.5) * 0.048
        - seam * 0.25
        - pour_line * 0.08
        - tie_hole * 0.18
        + frost * 0.035
    )
    nrm = height_to_normal(ht, strength=3.4 if size >= 2048 else 2.6)

    p_alb = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_alb.jpg"), clamp01(base), quality=88)
    p_orm = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_orm.jpg"), pack_orm(ao, rough, metal), quality=86)
    p_nrm = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_nrm.jpg"), nrm, quality=92, subsampling=0)
    return {"alb": p_alb, "orm": p_orm, "nrm": p_nrm}


def make_dark_steel_pbr(prefix, size=1024, seed=401):
    h = size
    w = size
    u = np.linspace(0.0, 1.0, w, endpoint=False, dtype=np.float32)
    v = np.linspace(1.0, 0.0, h, endpoint=False, dtype=np.float32)
    uu, vv = np.meshgrid(u, v)

    cw, ch = 6, 6
    row_id = np.floor(vv * ch).astype(np.int32)
    uu_s = (uu + (row_id & 1) * (0.5 / cw)) % 1.0
    col_id = np.floor(uu_s * cw).astype(np.int32)
    fx = (uu_s * cw) % 1.0
    fy = (vv * ch) % 1.0

    sx = np.clip(1.0 - np.minimum(fx, 1.0 - fx) / 0.016, 0.0, 1.0)
    sy = np.clip(1.0 - np.minimum(fy, 1.0 - fy) / 0.016, 0.0, 1.0)
    seam = np.maximum(sx, sy)

    diag = np.minimum(
        np.minimum(np.abs((fx + fy) - 0.14), np.abs(((1.0 - fx) + fy) - 0.14)),
        np.minimum(np.abs((fx + (1.0 - fy)) - 0.14), np.abs(((1.0 - fx) + (1.0 - fy)) - 0.14)),
    )
    chamf = np.clip(1.0 - diag / 0.014, 0.0, 1.0) * 0.50

    rx = np.minimum(np.abs(fx - 0.09), np.abs(fx - 0.91))
    ry = np.minimum(np.abs(fy - 0.09), np.abs(fy - 0.91))
    rivet = smoothstep(0.020, 0.009, np.sqrt(rx * rx + ry * ry))

    phash = ((col_id.astype(np.int64) * 5381) ^ (row_id.astype(np.int64) * 19349663) ^ seed) & 0xFFFF
    ptint = (phash.astype(np.float32) / 65535.0) - 0.5

    brush = fbm_tileable(h, w, 64, 8, 3, seed + 17)
    wear = fbm_tileable(h, w, 12, 12, 4, seed + 53)
    frost = smoothstep(0.68, 0.88, wear) * 0.14

    base_rgb = (0.140, 0.156, 0.180)
    base = np.zeros((h, w, 3), dtype=np.float32)
    for c in range(3):
        val = base_rgb[c] + ptint * 0.028 + (brush - 0.5) * 0.026 + (wear - 0.5) * 0.032
        val *= (1.0 - seam * 0.52 - chamf * 0.22)
        val += rivet * 0.032
        base[:, :, c] = val

    frost_col = np.array([0.78, 0.85, 0.93], dtype=np.float32)[None, None, :]
    base = base * (1.0 - frost[:, :, None]) + frost_col * frost[:, :, None]

    ao = clamp01(1.0 - seam * 0.52 - chamf * 0.22)
    rough = clamp01(0.36 + (wear - 0.5) * 0.14 + (brush - 0.5) * 0.06 + seam * 0.26 + frost * 0.40)
    metal = clamp01(0.80 - seam * 0.35 - frost * 0.65)
    ht = clamp01(0.58 + ptint * 0.03 + (brush - 0.5) * 0.03 - seam * 0.34 - chamf * 0.14 + rivet * 0.12)
    nrm = height_to_normal(ht, strength=2.9)

    p_alb = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_alb.jpg"), clamp01(base), quality=88)
    p_orm = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_orm.jpg"), pack_orm(ao, rough, metal), quality=86)
    p_nrm = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_nrm.jpg"), nrm, quality=92, subsampling=0)
    return {"alb": p_alb, "orm": p_orm, "nrm": p_nrm}


def first_order_emblem_mask(dx, dy, radius):
    """Crisp geometric First Order 16-ray starburst emblem inside octagonal crest."""
    r = np.sqrt(dx * dx + dy * dy) / max(radius, 1e-6)
    ang = np.arctan2(dy, dx)

    ax = np.abs(dx) / max(radius, 1e-6)
    ay = np.abs(dy) / max(radius, 1e-6)
    oct_d = np.maximum(np.maximum(ax, ay), (ax + ay) * 0.70710678)

    outer_ring = smoothstep(1.04, 1.005, oct_d) * smoothstep(0.84, 0.875, oct_d)
    mid_ring = smoothstep(0.80, 0.775, r) * smoothstep(0.73, 0.755, r)

    n_rays = 16.0
    sector = ((ang / (2.0 * math.pi)) * n_rays) % 1.0
    half_w = 0.19 + 0.11 * np.clip((r - 0.25) / 0.55, 0.0, 1.0)
    dist_center = np.abs(sector - 0.5)
    ray_mask = smoothstep(half_w + 0.025, half_w - 0.025, dist_center)
    ray_zone = smoothstep(0.76, 0.73, r) * smoothstep(0.24, 0.27, r)
    rays = ray_mask * ray_zone

    core = smoothstep(0.22, 0.19, oct_d)

    dark_emblem = clamp01(np.maximum(np.maximum(outer_ring, mid_ring), np.maximum(rays, core)))
    inner_trim = smoothstep(0.855, 0.84, oct_d) * smoothstep(0.80, 0.815, oct_d)
    return dark_emblem, inner_trim


def make_crimson_banner_pbr(prefix="sk_banner", w=1024, h=2048, seed=701):
    """2K vertical First Order Crimson Banner: deep saturated crimson twill, dark trim & octagonal emblem."""
    u = np.linspace(0.0, 1.0, w, endpoint=False, dtype=np.float32)
    v = np.linspace(1.0, 0.0, h, endpoint=False, dtype=np.float32)
    uu, vv = np.meshgrid(u, v)

    warp = 0.5 + 0.5 * np.sin(uu * 420.0 * math.pi * 2.0)
    weft = 0.5 + 0.5 * np.sin(vv * 840.0 * math.pi * 2.0)
    weave = warp * 0.52 + weft * 0.48
    cloth_var = fbm_tileable(h, w, 16, 8, 4, seed + 13)
    fold_shade = 0.5 + 0.5 * np.sin((uu * 4.0 + (cloth_var - 0.5) * 0.35) * math.pi * 2.0)

    # Rich, deep, AgX-proof First Order Crimson-Scarlet (low G/B prevents salmon washout!)
    crimson_r = 0.68 + 0.10 * fold_shade + (cloth_var - 0.5) * 0.055
    crimson_g = 0.022 + 0.012 * fold_shade + (cloth_var - 0.5) * 0.008
    crimson_b = 0.032 + 0.014 * fold_shade + (cloth_var - 0.5) * 0.008

    # Crisp black vertical side trim & reinforcement hems
    outer_edge = smoothstep(0.082, 0.075, uu) + smoothstep(0.918, 0.925, uu)
    inner_pin = (
        smoothstep(0.114, 0.109, uu) * smoothstep(0.096, 0.101, uu)
        + smoothstep(0.886, 0.891, uu) * smoothstep(0.904, 0.899, uu)
    )
    hem_top = smoothstep(0.968, 0.974, vv)
    hem_bot = smoothstep(0.046, 0.038, vv) + smoothstep(0.066, 0.062, vv) * smoothstep(0.054, 0.058, vv)
    dark_trim = clamp01(outer_edge + inner_pin * 0.85 + hem_top + hem_bot)

    # Aspect-corrected circular/octagonal First Order emblem on 7.65m x 29.35m vertical banner
    banner_aspect = 29.35 / 7.65
    dx = (uu - 0.5)
    dy = (vv - 0.66) * banner_aspect
    emblem_dark, emblem_accent = first_order_emblem_mask(dx, dy, radius=0.295)

    # Subtle geometric First Order chevron rule near lower third
    chev_band = (
        smoothstep(0.015, 0.008, np.abs((vv - 0.22) * banner_aspect + np.abs(uu - 0.5) * 0.72))
        * smoothstep(0.32, 0.28, np.abs(uu - 0.5))
    )
    dark_graphic = clamp01(np.maximum(np.maximum(dark_trim, emblem_dark), chev_band * 0.85))

    # Subtle alpine frost dusting near bottom hem
    frost_n = fbm_tileable(h, w, 24, 12, 4, seed + 89)
    hem_frost = smoothstep(0.12, 0.0, vv) * smoothstep(0.42, 0.80, frost_n) * 0.30
    top_frost = smoothstep(0.94, 1.0, vv) * smoothstep(0.48, 0.84, frost_n) * 0.18
    frost = clamp01(hem_frost + top_frost)

    alb = np.zeros((h, w, 3), dtype=np.float32)
    alb[:, :, 0] = crimson_r
    alb[:, :, 1] = crimson_g
    alb[:, :, 2] = crimson_b

    dark_col = np.array([0.055, 0.060, 0.072], dtype=np.float32)[None, None, :]
    alb = alb * (1.0 - dark_graphic[:, :, None]) + dark_col * dark_graphic[:, :, None]

    acc_col = np.array([0.82, 0.68, 0.66], dtype=np.float32)[None, None, :]
    alb = alb * (1.0 - emblem_accent[:, :, None] * 0.55) + acc_col * (emblem_accent[:, :, None] * 0.55)

    alb *= (0.94 + 0.10 * weave[:, :, None])
    frost_col = np.array([0.85, 0.89, 0.95], dtype=np.float32)[None, None, :]
    alb = alb * (1.0 - frost[:, :, None]) + frost_col * frost[:, :, None]

    # Deep crimson architectural uplight lift (saturated crimson, never salmon!)
    spot_grad = 0.58 + 0.42 * np.sin(np.clip(vv, 0.0, 1.0) * math.pi)
    emi = np.zeros((h, w, 3), dtype=np.float32)
    crimson_mask = (1.0 - dark_graphic * 0.92) * (1.0 - frost * 0.80) * spot_grad
    emi[:, :, 0] = crimson_mask * 0.86
    emi[:, :, 1] = crimson_mask * 0.024
    emi[:, :, 2] = crimson_mask * 0.036

    ao = clamp01(0.86 + 0.14 * fold_shade - dark_trim * 0.10)
    rough = clamp01(0.82 + (weave - 0.5) * 0.08 + (cloth_var - 0.5) * 0.08 + frost * 0.08)
    metal = np.zeros((h, w), dtype=np.float32)

    ht = clamp01(0.50 + weave * 0.16 + fold_shade * 0.12 - dark_trim * 0.04 + emblem_accent * 0.05)
    nrm = height_to_normal(ht, strength=2.4)

    p_alb = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_alb.jpg"), clamp01(alb), quality=90)
    p_orm = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_orm.jpg"), pack_orm(ao, rough, metal), quality=86)
    p_nrm = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_nrm.jpg"), nrm, quality=92, subsampling=0)
    p_emi = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_emi.jpg"), clamp01(emi), quality=88)
    return {"alb": p_alb, "orm": p_orm, "nrm": p_nrm, "emi": p_emi}


def make_gate_crimson_pbr(prefix="sk_gate_crimson", size=1024, seed=811):
    """Monumental Central Blast Gate: ONE unified crimson triumph portal with perfect aspect emblem."""
    h = size
    w = size
    u = np.linspace(0.0, 1.0, w, endpoint=False, dtype=np.float32)
    v = np.linspace(1.0, 0.0, h, endpoint=False, dtype=np.float32)
    uu, vv = np.meshgrid(u, v)

    # Subtle monumental vertical tapestry bay seams + flanking black ceremonial borders
    seam_u = np.zeros((h, w), dtype=np.float32)
    for su in (0.24, 0.76):
        seam_u = np.maximum(seam_u, smoothstep(0.010, 0.0025, np.abs(uu - su)))
    side_trim = (
        smoothstep(0.042, 0.036, uu)
        + smoothstep(0.958, 0.964, uu)
        + smoothstep(0.064, 0.060, uu) * smoothstep(0.052, 0.056, uu) * 0.85
        + smoothstep(0.936, 0.940, uu) * smoothstep(0.948, 0.944, uu) * 0.85
    )
    # Subtle horizontal architectural blast-door rib bands behind the crimson wash
    h_bands = smoothstep(0.009, 0.002, np.abs(((vv * 9.0) % 1.0) - 0.5)) * 0.25

    weave = 0.5 + 0.5 * np.sin(uu * 340.0 * math.pi * 2.0) * np.sin(vv * 480.0 * math.pi * 2.0)
    n_var = fbm_tileable(h, w, 12, 12, 4, seed + 29)

    # Rich dramatic crimson architectural wash gradient (bright heart + deep framing shadow)
    glow_v = 0.62 + 0.36 * np.exp(-((vv - 0.58) ** 2) / 0.16) + 0.14 * np.exp(-((vv - 0.10) ** 2) / 0.04)
    glow_u = 0.78 + 0.22 * np.exp(-((uu - 0.50) ** 2) / 0.24)
    wash = clamp01(glow_v * glow_u)

    # ONE perfectly proportioned circular/octagonal First Order emblem centered on the 18.8m x 28.0m portal!
    gate_aspect = 28.0 / 18.8
    emblem_dark, emblem_accent = first_order_emblem_mask(uu - 0.50, (vv - 0.63) * gate_aspect, radius=0.195)

    side_vignette = smoothstep(0.0, 0.075, uu) * smoothstep(1.0, 0.925, uu)
    top_vignette = smoothstep(1.0, 0.92, vv)
    vig = side_vignette * top_vignette

    # Saturated deep crimson-scarlet albedo (low G/B prevents AgX pink/peach shift!)
    alb = np.zeros((h, w, 3), dtype=np.float32)
    alb[:, :, 0] = (0.76 + 0.14 * wash + (n_var - 0.5) * 0.05) * (0.38 + 0.62 * vig)
    alb[:, :, 1] = (0.024 + 0.018 * wash + (n_var - 0.5) * 0.008) * (0.35 + 0.65 * vig)
    alb[:, :, 2] = (0.036 + 0.022 * wash + (n_var - 0.5) * 0.008) * (0.35 + 0.65 * vig)

    dark_line = clamp01(side_trim * 0.92 + seam_u * 0.68 + h_bands * 0.32 + emblem_dark * 0.82)
    dark_col = np.array([0.070, 0.018, 0.024], dtype=np.float32)[None, None, :]
    alb = alb * (1.0 - dark_line[:, :, None]) + dark_col * dark_line[:, :, None]
    alb *= (0.95 + 0.08 * weave[:, :, None])

    # Vivid, deeply saturated crimson architectural glow emissive (reads bold red in AgX!)
    emi = np.zeros((h, w, 3), dtype=np.float32)
    emi_mask = clamp01(wash * (0.42 + 0.58 * vig) * (1.0 - dark_line * 0.86))
    emi[:, :, 0] = emi_mask * 0.94
    emi[:, :, 1] = emi_mask * 0.028
    emi[:, :, 2] = emi_mask * 0.044
    emi[:, :, 0] = clamp01(emi[:, :, 0] + emblem_accent * 0.24)
    emi[:, :, 1] = clamp01(emi[:, :, 1] + emblem_accent * 0.04)
    emi[:, :, 2] = clamp01(emi[:, :, 2] + emblem_accent * 0.05)

    ao = clamp01(0.88 - seam_u * 0.45 - h_bands * 0.22 - side_trim * 0.15)
    rough = clamp01(0.72 + (n_var - 0.5) * 0.12 + seam_u * 0.16)
    metal = np.full((h, w), 0.06, dtype=np.float32)
    ht = clamp01(0.55 + weave * 0.08 - seam_u * 0.30 - h_bands * 0.14 + emblem_dark * 0.04)
    nrm = height_to_normal(ht, strength=2.4)

    p_alb = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_alb.jpg"), clamp01(alb), quality=90)
    p_orm = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_orm.jpg"), pack_orm(ao, rough, metal), quality=86)
    p_nrm = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_nrm.jpg"), nrm, quality=92, subsampling=0)
    p_emi = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_emi.jpg"), clamp01(emi), quality=90)
    return {"alb": p_alb, "orm": p_orm, "nrm": p_nrm, "emi": p_emi}


def make_snow_pbr(prefix="sk_snow", size=1024, seed=907):
    """Wind-carved alpine snow & glacial frost crust (strictly matte dielectric)."""
    h = size
    w = size
    n_broad = fbm_tileable(h, w, 6, 6, 5, seed + 5)
    n_wind = fbm_tileable(h, w, 6, 20, 4, seed + 31)
    n_fine = fbm_tileable(h, w, 64, 64, 3, seed + 67)
    n_spark = tileable_value_noise(h, w, 256, 256, seed + 113)

    ridge = 1.0 - np.abs(n_wind * 2.0 - 1.0)
    ridge = ridge * ridge

    alb = np.zeros((h, w, 3), dtype=np.float32)
    alb[:, :, 0] = 0.80 + 0.13 * n_broad + 0.05 * ridge + (n_fine - 0.5) * 0.03
    alb[:, :, 1] = 0.85 + 0.10 * n_broad + 0.04 * ridge + (n_fine - 0.5) * 0.025
    alb[:, :, 2] = 0.91 + 0.07 * n_broad + 0.03 * ridge + (n_fine - 0.5) * 0.02

    ao = clamp01(0.84 + 0.16 * (0.6 * n_broad + 0.4 * ridge))
    sparkle = smoothstep(0.92, 0.99, n_spark) * 0.20
    rough = clamp01(0.85 + (n_broad - 0.5) * 0.08 + (n_fine - 0.5) * 0.05 - sparkle)
    metal = np.zeros((h, w), dtype=np.float32)

    ht = clamp01(0.45 + 0.26 * n_broad + 0.22 * ridge + 0.07 * n_fine)
    nrm = height_to_normal(ht, strength=2.6)

    p_alb = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_alb.jpg"), clamp01(alb), quality=88)
    p_orm = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_orm.jpg"), pack_orm(ao, rough, metal), quality=86)
    p_nrm = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_nrm.jpg"), nrm, quality=92, subsampling=0)
    return {"alb": p_alb, "orm": p_orm, "nrm": p_nrm}


def make_slit_window_pbr(prefix="sk_slit_win", w=1024, h=512, seed=1013):
    """Recessed First Order observation slit windows with sleek cool-white & restrained red interior glow."""
    u = np.linspace(0.0, 1.0, w, endpoint=False, dtype=np.float32)
    v = np.linspace(1.0, 0.0, h, endpoint=False, dtype=np.float32)
    uu, vv = np.meshgrid(u, v)

    bay_u = (uu * 14.0) % 1.0
    bay_id = np.floor(uu * 14.0).astype(np.int32)
    pillar = smoothstep(0.08, 0.03, np.minimum(bay_u, 1.0 - bay_u))

    # Crisp cool icy-white overhead tactical bay illumination + subtle vertical interior depth falloff
    rng = np.random.default_rng(seed)
    bay_white = rng.uniform(0.32, 0.95, size=14).astype(np.float32)[bay_id]
    bay_red = (rng.random(size=14) > 0.68).astype(np.float32)[bay_id]

    ceil_glow = smoothstep(0.54, 0.78, vv) * smoothstep(0.96, 0.86, vv) * (1.0 - pillar * 0.94)
    white_band = ceil_glow * bay_white

    # Restrained slender crimson tactical display line in selected command stations
    console_line = (
        smoothstep(0.20, 0.25, vv)
        * smoothstep(0.35, 0.29, vv)
        * smoothstep(0.18, 0.26, bay_u)
        * smoothstep(0.82, 0.74, bay_u)
    )
    red_console = console_line * bay_red * 0.75
    cyan_console = console_line * (1.0 - bay_red) * 0.42

    alb = np.zeros((h, w, 3), dtype=np.float32)
    alb[:, :, 0] = 0.045 + white_band * 0.48 + red_console * 0.62 + cyan_console * 0.30
    alb[:, :, 1] = 0.058 + white_band * 0.58 + red_console * 0.05 + cyan_console * 0.46
    alb[:, :, 2] = 0.078 + white_band * 0.68 + red_console * 0.07 + cyan_console * 0.58

    emi = np.zeros((h, w, 3), dtype=np.float32)
    emi[:, :, 0] = clamp01(white_band * 0.72 + red_console * 0.86 + cyan_console * 0.42)
    emi[:, :, 1] = clamp01(white_band * 0.84 + red_console * 0.05 + cyan_console * 0.66)
    emi[:, :, 2] = clamp01(white_band * 0.96 + red_console * 0.07 + cyan_console * 0.84)

    ao = clamp01(1.0 - pillar * 0.65)
    rough = clamp01(0.16 + pillar * 0.35)
    metal = clamp01(0.28 + pillar * 0.40)
    ht = clamp01(0.50 + pillar * 0.24)
    nrm = height_to_normal(ht, strength=1.8)

    p_alb = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_alb.jpg"), clamp01(alb), quality=88)
    p_orm = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_orm.jpg"), pack_orm(ao, rough, metal), quality=86)
    p_nrm = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_nrm.jpg"), nrm, quality=90, subsampling=0)
    p_emi = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_emi.jpg"), clamp01(emi), quality=90)
    return {"alb": p_alb, "orm": p_orm, "nrm": p_nrm, "emi": p_emi}


def make_red_trim_pbr(prefix="sk_red_trim", size=512):
    """Deep First Order crimson cove-wash & obstruction beacon emissive trim."""
    h = size
    w = size
    u = np.linspace(0.0, 1.0, w, endpoint=False, dtype=np.float32)
    v = np.linspace(1.0, 0.0, h, endpoint=False, dtype=np.float32)
    uu, vv = np.meshgrid(u, v)

    seg = 0.84 + 0.16 * smoothstep(0.08, 0.22, np.abs(((vv * 16.0) % 1.0) - 0.5))
    edge_soft = smoothstep(0.0, 0.16, uu) * smoothstep(1.0, 0.84, uu)
    intensity = seg * (0.65 + 0.35 * edge_soft)

    alb = np.zeros((h, w, 3), dtype=np.float32)
    alb[:, :, 0] = 0.90 * intensity
    alb[:, :, 1] = 0.035 * intensity
    alb[:, :, 2] = 0.048 * intensity

    emi = np.zeros((h, w, 3), dtype=np.float32)
    emi[:, :, 0] = 0.98 * intensity
    emi[:, :, 1] = 0.032 * intensity
    emi[:, :, 2] = 0.046 * intensity

    ao = np.ones((h, w), dtype=np.float32)
    rough = np.full((h, w), 0.24, dtype=np.float32)
    metal = np.full((h, w), 0.10, dtype=np.float32)
    nrm = height_to_normal(0.5 + 0.1 * seg, strength=1.2)

    p_alb = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_alb.jpg"), clamp01(alb), quality=88)
    p_orm = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_orm.jpg"), pack_orm(ao, rough, metal), quality=86)
    p_nrm = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_nrm.jpg"), nrm, quality=88, subsampling=0)
    p_emi = save_jpg_rgb(os.path.join(TEX_DIR, f"{prefix}_emi.jpg"), clamp01(emi), quality=90)
    return {"alb": p_alb, "orm": p_orm, "nrm": p_nrm, "emi": p_emi}


def generate_all_textures():
    t0 = time.time()
    tex = {}
    tex["concrete"] = make_concrete_pbr(
        "sk_citadel_concrete",
        size=2048,
        base_rgb=(0.485, 0.520, 0.562),
        frost_amt=0.14,
        streak_amt=0.22,
        seed=101,
    )
    tex["concrete_dark"] = make_concrete_pbr(
        "sk_citadel_concrete_dark",
        size=1024,
        base_rgb=(0.305, 0.335, 0.375),
        frost_amt=0.10,
        streak_amt=0.26,
        seed=211,
    )
    tex["steel"] = make_dark_steel_pbr("sk_citadel_steel", size=1024, seed=401)
    tex["banner"] = make_crimson_banner_pbr("sk_citadel_banner", w=1024, h=2048, seed=701)
    tex["gate_red"] = make_gate_crimson_pbr("sk_citadel_gate_red", size=1024, seed=811)
    tex["snow"] = make_snow_pbr("sk_citadel_snow", size=1024, seed=907)
    tex["slit_win"] = make_slit_window_pbr("sk_citadel_slit_win", w=1024, h=512, seed=1013)
    tex["red_trim"] = make_red_trim_pbr("sk_citadel_red_trim", size=512)
    print(f"[TEX] Generated 8 PBR texture sets in {time.time() - t0:.2f}s -> {TEX_DIR}")
    return tex


# ==============================================================================
# 3. BLENDER 5.3 + glTF 2.0 ORM MATERIAL BUILDER (PACKS ALL TEXTURES!)
# ==============================================================================
def _get_gltf_occlusion_group():
    name = "glTF Material Output"
    grp = bpy.data.node_groups.get(name)
    if grp is None:
        grp = bpy.data.node_groups.new(name, "ShaderNodeTree")
        grp.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    return grp


def make_pbr_mat(name, tset, nrm_strength=1.10, emi_str=0.0):
    mat = bpy.data.materials.new(name=name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (620, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (240, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    if "alb" in tset:
        t_alb = nt.nodes.new("ShaderNodeTexImage")
        t_alb.location = (-360, 260)
        img_alb = bpy.data.images.load(tset["alb"], check_existing=True)
        img_alb.colorspace_settings.name = "sRGB"
        img_alb.pack()
        t_alb.image = img_alb
        nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    if "orm" in tset:
        t_orm = nt.nodes.new("ShaderNodeTexImage")
        t_orm.location = (-360, 0)
        img_orm = bpy.data.images.load(tset["orm"], check_existing=True)
        img_orm.colorspace_settings.name = "Non-Color"
        img_orm.pack()
        t_orm.image = img_orm
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        sep.location = (-60, 20)
        nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

        gltf_ao = nt.nodes.new("ShaderNodeGroup")
        gltf_ao.location = (240, -280)
        gltf_ao.node_tree = _get_gltf_occlusion_group()
        nt.links.new(sep.outputs["Red"], gltf_ao.inputs["Occlusion"])

    if "nrm" in tset:
        t_nrm = nt.nodes.new("ShaderNodeTexImage")
        t_nrm.location = (-360, -280)
        img_nrm = bpy.data.images.load(tset["nrm"], check_existing=True)
        img_nrm.colorspace_settings.name = "Non-Color"
        img_nrm.pack()
        t_nrm.image = img_nrm
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (-60, -260)
        nmap.inputs["Strength"].default_value = nrm_strength
        nt.links.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if "emi" in tset and emi_str > 0.0:
        t_emi = nt.nodes.new("ShaderNodeTexImage")
        t_emi.location = (-360, -540)
        img_emi = bpy.data.images.load(tset["emi"], check_existing=True)
        img_emi.colorspace_settings.name = "sRGB"
        img_emi.pack()
        t_emi.image = img_emi
        nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emi_str

    return mat


def build_materials(tex):
    return [
        make_pbr_mat("Mat_SK_CitadelConcrete", tex["concrete"], nrm_strength=1.15, emi_str=0.0),
        make_pbr_mat("Mat_SK_CitadelConcreteDark", tex["concrete_dark"], nrm_strength=1.18, emi_str=0.0),
        make_pbr_mat("Mat_SK_FirstOrderSteel", tex["steel"], nrm_strength=1.15, emi_str=0.0),
        make_pbr_mat("Mat_SK_CrimsonBanner", tex["banner"], nrm_strength=0.95, emi_str=0.45),
        make_pbr_mat("Mat_SK_BlastGateCrimson", tex["gate_red"], nrm_strength=0.90, emi_str=1.28),
        make_pbr_mat("Mat_SK_AlpineSnow", tex["snow"], nrm_strength=1.08, emi_str=0.0),
        make_pbr_mat("Mat_SK_SlitWindows", tex["slit_win"], nrm_strength=0.65, emi_str=2.25),
        make_pbr_mat("Mat_SK_CrimsonTrimLight", tex["red_trim"], nrm_strength=0.40, emi_str=2.60),
    ]


# ==============================================================================
# 4. AAA BEVELED & SCULPTED ARCHITECTURAL BMESH PRIMITIVES
# ==============================================================================
def assign_box_uvs(faces, uv_layer, uv_scale=0.028):
    for f in faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            p = lp.vert.co
            if az >= ax and az >= ay:
                lp[uv_layer].uv = (p.x * uv_scale, p.y * uv_scale)
            elif ax >= ay:
                lp[uv_layer].uv = (p.y * uv_scale, p.z * uv_scale)
            else:
                lp[uv_layer].uv = (p.x * uv_scale, p.z * uv_scale)


def add_beveled_box(bm, uv_layer, center, size, bevel=0.35, segs=1, rot=(0.0, 0.0, 0.0),
                    mat_idx=M_CONCRETE, uv_scale=0.028, smooth=True):
    sx, sy, sz = size
    b_eff = min(bevel, sx * 0.24, sy * 0.24, sz * 0.24)
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((sx, sy, sz, 1.0)))
    verts = list(ret["verts"])
    vset = set(verts)
    if b_eff >= 0.012:
        edges = list({e for v in verts for e in v.link_edges})
        bev = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=b_eff,
            offset_type="OFFSET",
            segments=segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        all_v = [v for v in vset.union(bev["verts"]) if v.is_valid]
    else:
        all_v = [v for v in verts if v.is_valid]

    faces = list({f for v in all_v for f in v.link_faces if f.is_valid})
    xf = Matrix.Translation(Vector(center)) @ Euler(rot, "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=xf, verts=all_v)
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = smooth
        f.normal_update()
    assign_box_uvs(faces, uv_layer, uv_scale=uv_scale)
    return faces


def add_battered_block(bm, uv_layer, x0, x1, y0, y1, z0, z1,
                       top_inset_x=(0.0, 0.0), top_inset_y=(0.0, 0.0),
                       bevel=0.45, segs=1, mat_idx=M_CONCRETE, uv_scale=0.028):
    ix_l, ix_r = top_inset_x
    iy_f, iy_b = top_inset_y
    pts = [
        (x0, y0, z0),
        (x1, y0, z0),
        (x1, y1, z0),
        (x0, y1, z0),
        (x0 + ix_l, y0 + iy_f, z1),
        (x1 - ix_r, y0 + iy_f, z1),
        (x1 - ix_r, y1 - iy_b, z1),
        (x0 + ix_l, y1 - iy_b, z1),
    ]
    vs = [bm.verts.new(p) for p in pts]
    face_idx = [
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (1, 2, 6, 5),
        (2, 3, 7, 6),
        (3, 0, 4, 7),
    ]
    new_faces = [bm.faces.new([vs[i] for i in fi]) for fi in face_idx]
    bmesh.ops.recalc_face_normals(bm, faces=new_faces)

    vset = set(vs)
    if bevel >= 0.015:
        edges = list({e for v in vs for e in v.link_edges})
        bev = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bevel,
            offset_type="OFFSET",
            segments=segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        all_v = [v for v in vset.union(bev["verts"]) if v.is_valid]
    else:
        all_v = vs

    faces = list({f for v in all_v for f in v.link_faces if f.is_valid})
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
        f.normal_update()
    assign_box_uvs(faces, uv_layer, uv_scale=uv_scale)
    return faces


def add_prism_extrude(bm, uv_layer, poly_xz, y0, y1, bevel=0.35, segs=1,
                      mat_idx=M_CONCRETE, uv_scale=0.028):
    n = len(poly_xz)
    v_front = [bm.verts.new((px, y0, pz)) for (px, pz) in poly_xz]
    v_back = [bm.verts.new((px, y1, pz)) for (px, pz) in poly_xz]
    new_faces = [bm.faces.new(v_front), bm.faces.new(list(reversed(v_back)))]
    for i in range(n):
        j = (i + 1) % n
        new_faces.append(bm.faces.new([v_front[i], v_front[j], v_back[j], v_back[i]]))
    bmesh.ops.recalc_face_normals(bm, faces=new_faces)

    all_v = v_front + v_back
    vset = set(all_v)
    if bevel >= 0.015:
        edges = list({e for v in all_v for e in v.link_edges})
        bev = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bevel,
            offset_type="OFFSET",
            segments=segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        all_v = [v for v in vset.union(bev["verts"]) if v.is_valid]

    faces = list({f for v in all_v for f in v.link_faces if f.is_valid})
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
        f.normal_update()
    assign_box_uvs(faces, uv_layer, uv_scale=uv_scale)
    return faces


def add_swept_wing_section(bm, uv_layer, x0, x1, yf0, yf1, yb, zb0, zb1, zt0, zt1,
                           bevel=0.38, segs=1, mat_idx=M_CONCRETE, uv_scale=0.028):
    """Sleek swept & sloped brutalist wing hull block with front face angling cleanly from (x0,yf0) to (x1,yf1)."""
    pts = [
        (x0, yf0, zb0),
        (x1, yf1, zb1),
        (x1, yb, zb1),
        (x0, yb, zb0),
        (x0, yf0, zt0),
        (x1, yf1, zt1),
        (x1, yb, zt1),
        (x0, yb, zt0),
    ]
    vs = [bm.verts.new(p) for p in pts]
    face_idx = [
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (1, 2, 6, 5),
        (2, 3, 7, 6),
        (3, 0, 4, 7),
    ]
    new_faces = [bm.faces.new([vs[i] for i in fi]) for fi in face_idx]
    bmesh.ops.recalc_face_normals(bm, faces=new_faces)

    vset = set(vs)
    if bevel >= 0.015:
        edges = list({e for v in vs for e in v.link_edges})
        bev = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bevel,
            offset_type="OFFSET",
            segments=segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        all_v = [v for v in vset.union(bev["verts"]) if v.is_valid]
    else:
        all_v = vs

    faces = list({f for v in all_v for f in v.link_faces if f.is_valid})
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
        f.normal_update()
    assign_box_uvs(faces, uv_layer, uv_scale=uv_scale)
    return faces


def add_sloped_buttress(bm, uv_layer, cx, width_x, y_front_bot, y_front_top, y_back, z_bot, z_top,
                        bevel=0.26, mat_idx=M_CONCRETE, uv_scale=0.030):
    x0 = cx - width_x * 0.5
    x1 = cx + width_x * 0.5
    poly_yz = [
        (y_front_bot, z_bot),
        (y_back, z_bot),
        (y_back, z_top),
        (y_front_top, z_top),
    ]
    v_l = [bm.verts.new((x0, py, pz)) for (py, pz) in poly_yz]
    v_r = [bm.verts.new((x1, py, pz)) for (py, pz) in poly_yz]
    new_faces = [bm.faces.new(v_l), bm.faces.new(list(reversed(v_r)))]
    for i in range(4):
        j = (i + 1) % 4
        new_faces.append(bm.faces.new([v_l[i], v_l[j], v_r[j], v_r[i]]))
    bmesh.ops.recalc_face_normals(bm, faces=new_faces)

    all_v = v_l + v_r
    vset = set(all_v)
    if bevel >= 0.015:
        edges = list({e for v in all_v for e in v.link_edges})
        bev = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bevel,
            offset_type="OFFSET",
            segments=1,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        all_v = [v for v in vset.union(bev["verts"]) if v.is_valid]

    faces = list({f for v in all_v for f in v.link_faces if f.is_valid})
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
        f.normal_update()
    assign_box_uvs(faces, uv_layer, uv_scale=uv_scale)
    return faces


def add_cylinder(bm, uv_layer, center, r_bot, r_top, depth, segs=28, rot=(0.0, 0.0, 0.0),
                 bevel=0.05, mat_idx=M_STEEL, uv_scale=0.12):
    segs = max(segs, 24)
    ret = bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=r_bot,
        radius2=r_top,
        depth=depth,
    )
    verts = list(ret["verts"])
    vset = set(verts)
    if bevel >= 0.01:
        cap_edges = [
            e for e in {e for v in verts for e in v.link_edges}
            if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-4
        ]
        if cap_edges:
            b_eff = min(bevel, min(r_bot, r_top) * 0.28, depth * 0.22)
            if b_eff >= 0.008:
                bev = bmesh.ops.bevel(
                    bm,
                    geom=cap_edges,
                    offset=b_eff,
                    segments=1,
                    affect="EDGES",
                    clamp_overlap=True,
                )
                verts = [v for v in vset.union(bev["verts"]) if v.is_valid]

    faces = list({f for v in verts for f in v.link_faces if f.is_valid})
    xf = Matrix.Translation(Vector(center)) @ Euler(rot, "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(bm, matrix=xf, verts=verts)
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    for f in faces:
        f.material_index = mat_idx
        f.smooth = True
        f.normal_update()
    assign_box_uvs(faces, uv_layer, uv_scale=uv_scale)
    return faces


def add_uv_quad(bm, uv_layer, p0, p1, p2, p3, mat_idx, uvs=((0, 0), (1, 0), (1, 1), (0, 1)),
                desired_normal=(0.0, -1.0, 0.0)):
    pts = [Vector(p0), Vector(p1), Vector(p2), Vector(p3)]
    n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
    uv_list = list(uvs)
    if n.dot(Vector(desired_normal)) < 0.0:
        pts.reverse()
        uv_list.reverse()
    vs = [bm.verts.new(p) for p in pts]
    f = bm.faces.new(vs)
    f.material_index = mat_idx
    f.smooth = False
    f.normal_update()
    for lp, uv_c in zip(f.loops, uv_list):
        lp[uv_layer].uv = uv_c
    return f


def add_sculpted_cloth_banner(bm, uv_layer, cx, y_front, z_bot, z_top, width,
                              nx=28, nz=60, wave_amp=0.22, phase=0.0,
                              mat_idx=M_BANNER, thickness=0.08, panel_splits=()):
    """High-density double-sided sculpted cloth banner with multi-frequency wind folds & exact 0..1 UVs."""
    grid_f = []
    grid_b = []
    for iz in range(nz + 1):
        vf = iz / float(nz)
        z = z_bot + vf * (z_top - z_bot)
        pin_env = math.sin(vf * math.pi) ** 0.72
        sway_y = -0.14 * (math.sin(vf * math.pi) ** 1.2)
        row_f = []
        row_b = []
        for ix in range(nx + 1):
            uf = ix / float(nx)
            x = cx + (uf - 0.5) * width
            pleat1 = math.sin(uf * math.pi * 5.0 + phase + 0.42 * math.sin(vf * math.pi * 2.0))
            pleat2 = 0.42 * math.sin(uf * math.pi * 11.0 - vf * 4.0 + phase * 1.7)
            ripple = 0.22 * math.cos(vf * math.pi * 7.0 + uf * 3.1 + phase)
            # Optional vertical drapery trough grooves for wide monumental portal tapestries
            trough = 0.0
            for su in panel_splits:
                d_s = abs(uf - su)
                if d_s < 0.032:
                    trough += 0.26 * ((1.0 - d_s / 0.032) ** 2)
            dy = (pleat1 * 0.62 + pleat2 + ripple) * wave_amp * (0.18 + 0.82 * pin_env) + sway_y + trough
            dx_pinch = -(uf - 0.5) * width * 0.015 * pin_env
            yf = y_front + dy
            row_f.append(bm.verts.new((x + dx_pinch, yf, z)))
            row_b.append(bm.verts.new((x + dx_pinch, yf + thickness, z)))
        grid_f.append(row_f)
        grid_b.append(row_b)

    faces = []
    for iz in range(nz):
        v0 = iz / float(nz)
        v1 = (iz + 1) / float(nz)
        for ix in range(nx):
            u0 = ix / float(nx)
            u1 = (ix + 1) / float(nx)
            ff = bm.faces.new([
                grid_f[iz][ix],
                grid_f[iz][ix + 1],
                grid_f[iz + 1][ix + 1],
                grid_f[iz + 1][ix],
            ])
            ff.material_index = mat_idx
            ff.smooth = True
            ff.normal_update()
            if ff.normal.y > 0.0:
                ff.normal_flip()
            for lp, uvc in zip(ff.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                lp[uv_layer].uv = uvc
            faces.append(ff)

            fb = bm.faces.new([
                grid_b[iz][ix + 1],
                grid_b[iz][ix],
                grid_b[iz + 1][ix],
                grid_b[iz + 1][ix + 1],
            ])
            fb.material_index = mat_idx
            fb.smooth = True
            fb.normal_update()
            if fb.normal.y < 0.0:
                fb.normal_flip()
            for lp, uvc in zip(fb.loops, [(u1, v0), (u0, v0), (u0, v1), (u1, v1)]):
                lp[uv_layer].uv = uvc
            faces.append(fb)

    for iz in range(nz):
        for side_ix in (0, nx):
            if side_ix == 0:
                verts_h = [grid_b[iz][0], grid_f[iz][0], grid_f[iz + 1][0], grid_b[iz + 1][0]]
            else:
                verts_h = [grid_f[iz][nx], grid_b[iz][nx], grid_b[iz + 1][nx], grid_f[iz + 1][nx]]
            fh = bm.faces.new(verts_h)
            fh.material_index = mat_idx
            fh.smooth = False
            fh.normal_update()
            u_hem = 0.02 if side_ix == 0 else 0.98
            v0 = iz / float(nz)
            v1 = (iz + 1) / float(nz)
            for lp, uvc in zip(fh.loops, [(u_hem, v0), (u_hem, v0), (u_hem, v1), (u_hem, v1)]):
                lp[uv_layer].uv = uvc
            faces.append(fh)
    return faces


def add_recessed_slit_gallery(bm, uv_layer, x0, x1, y_wall, z_bot, z_top,
                              recess_depth=1.45, mullion_step=3.2, brow_overhang=0.80,
                              add_brow=True):
    """Armored recessed observation slit window band with dark steel frames & rhythmic mullions."""
    span = abs(x1 - x0)
    xm = 0.5 * (x0 + x1)
    h = z_top - z_bot
    zm = 0.5 * (z_bot + z_top)

    if add_brow:
        add_beveled_box(
            bm, uv_layer,
            (xm, y_wall - brow_overhang * 0.5, z_top + 0.40),
            (span + 0.8, recess_depth + brow_overhang + 0.5, 0.80),
            bevel=0.14, mat_idx=M_CONCRETE, uv_scale=0.032,
        )
    add_beveled_box(
        bm, uv_layer,
        (xm, y_wall + recess_depth * 0.40, z_bot - 0.22),
        (span + 0.3, recess_depth + 0.65, 0.44),
        bevel=0.07, mat_idx=M_STEEL, uv_scale=0.10,
    )
    add_beveled_box(
        bm, uv_layer,
        (xm, y_wall + recess_depth * 0.40, z_top - 0.06),
        (span + 0.3, recess_depth + 0.55, 0.28),
        bevel=0.05, mat_idx=M_STEEL, uv_scale=0.10,
    )

    y_glass = y_wall + recess_depth
    u_rep = max(1.0, span / 15.0)
    add_uv_quad(
        bm, uv_layer,
        (x0, y_glass, z_bot),
        (x1, y_glass, z_bot),
        (x1, y_glass, z_top),
        (x0, y_glass, z_top),
        mat_idx=M_SLIT_WIN,
        uvs=[(0.0, 0.0), (u_rep, 0.0), (u_rep, 1.0), (0.0, 1.0)],
        desired_normal=(0.0, -1.0, 0.0),
    )

    n_mul = max(2, int(span / mullion_step))
    for i in range(n_mul + 1):
        t = i / float(n_mul)
        mx = x0 + t * (x1 - x0)
        add_beveled_box(
            bm, uv_layer,
            (mx, y_wall + recess_depth * 0.56, zm),
            (0.32, recess_depth * 0.92, h + 0.14),
            bevel=0.04, mat_idx=M_STEEL, uv_scale=0.14,
        )


def add_sloped_swept_slit_gallery(bm, uv_layer, x0, x1, yf0, yf1, zb0, zb1, zt0, zt1,
                                  recess_depth=1.75, n_mullions=10):
    """Continuous sleek swept & sloped recessed observation slit gallery for sweeping side wings."""
    # Glowing recessed glass ribbon following exact swept front plane + recess_depth
    u_rep = max(1.5, abs(x1 - x0) / 14.0)
    add_uv_quad(
        bm, uv_layer,
        (x0, yf0 + recess_depth, zb0),
        (x1, yf1 + recess_depth, zb1),
        (x1, yf1 + recess_depth, zt1),
        (x0, yf0 + recess_depth, zt0),
        mat_idx=M_SLIT_WIN,
        uvs=[(0.0, 0.0), (u_rep, 0.0), (u_rep, 1.0), (0.0, 1.0)],
        desired_normal=(0.0, -1.0, 0.0),
    )
    # Dark steel swept lower sill & upper header framing the observation slot
    add_swept_wing_section(
        bm, uv_layer, x0, x1, yf0 - 0.15, yf1 - 0.15, max(yf0, yf1) + recess_depth + 0.4,
        zb0 - 0.36, zb1 - 0.36, zb0 + 0.08, zb1 + 0.08,
        bevel=0.06, segs=1, mat_idx=M_STEEL, uv_scale=0.10,
    )
    add_swept_wing_section(
        bm, uv_layer, x0, x1, yf0 - 0.25, yf1 - 0.25, max(yf0, yf1) + recess_depth + 0.4,
        zt0 - 0.08, zt1 - 0.08, zt0 + 0.28, zt1 + 0.28,
        bevel=0.06, segs=1, mat_idx=M_STEEL, uv_scale=0.10,
    )
    # Crisp vertical dark durasteel armored mullions angled perpendicular to swept wing facade
    ang_z = math.atan2(yf1 - yf0, x1 - x0)
    for i in range(n_mullions + 1):
        t = i / float(n_mullions)
        mx = x0 + t * (x1 - x0)
        my = yf0 + t * (yf1 - yf0) + recess_depth * 0.52
        mzb = zb0 + t * (zb1 - zb0)
        mzt = zt0 + t * (zt1 - zt0)
        add_beveled_box(
            bm, uv_layer,
            (mx, my, 0.5 * (mzb + mzt)),
            (0.32, recess_depth * 0.96, (mzt - mzb) + 0.12),
            bevel=0.04, rot=(0.0, 0.0, ang_z), mat_idx=M_STEEL, uv_scale=0.14,
        )


def add_vent_shaft_assembly(bm, uv_layer, cx, cy, z_base, sx=5.2, sy=5.2, sz=4.4, face_front=True):
    add_beveled_box(
        bm, uv_layer,
        (cx, cy, z_base + sz * 0.45),
        (sx, sy, sz * 0.90),
        bevel=0.22, mat_idx=M_CONCRETE_DARK, uv_scale=0.045,
    )
    add_beveled_box(
        bm, uv_layer,
        (cx, cy, z_base + sz * 0.94),
        (sx + 0.75, sy + 0.75, 0.65),
        bevel=0.14, mat_idx=M_STEEL, uv_scale=0.10,
    )
    n_slats = 5
    for i in range(n_slats):
        lz = z_base + 0.65 + (sz * 0.72) * (i / float(max(1, n_slats - 1)))
        if face_front:
            add_beveled_box(
                bm, uv_layer,
                (cx, cy - sy * 0.5 - 0.12, lz),
                (sx * 0.78, 0.36, 0.18),
                bevel=0.03, rot=(math.radians(-22.0), 0.0, 0.0), mat_idx=M_STEEL, uv_scale=0.14,
            )
    fan_r = min(sx, sy) * 0.34
    add_cylinder(
        bm, uv_layer,
        (cx, cy, z_base + sz + 0.45),
        fan_r * 1.06, fan_r * 0.94, 0.85,
        segs=28, bevel=0.06, mat_idx=M_STEEL, uv_scale=0.14,
    )
    add_cylinder(
        bm, uv_layer,
        (cx, cy, z_base + sz + 0.62),
        fan_r * 0.36, fan_r * 0.28, 0.58,
        segs=24, bevel=0.04, mat_idx=M_CONCRETE_DARK, uv_scale=0.14,
    )


def add_sculpted_snowdrift(bm, uv_layer, x0, x1, y_front, y_back, z_base, peak_h,
                           nx=22, ny=10, slope_to_back=True, seed_phase=0.0):
    grid_top = []
    grid_bot = []
    for iy in range(ny + 1):
        ty = iy / float(ny)
        y = y_front + ty * (y_back - y_front)
        row_t = []
        row_b = []
        for ix in range(nx + 1):
            tx = ix / float(nx)
            x = x0 + tx * (x1 - x0)
            edge_x = math.sin(tx * math.pi) ** 0.55
            if slope_to_back:
                prof_y = (ty ** 1.35) * (1.0 - 0.15 * max(0.0, ty - 0.82) / 0.18)
            else:
                prof_y = math.sin(ty * math.pi) ** 0.70
            sastrugi = (
                0.55
                + 0.24 * math.sin(tx * 11.5 + ty * 3.2 + seed_phase)
                + 0.14 * math.cos(tx * 23.0 - ty * 7.5 + seed_phase * 1.6)
                + 0.08 * math.sin(tx * 37.0 + ty * 13.0)
            )
            h_local = max(0.0, peak_h * edge_x * prof_y * sastrugi)
            if iy == 0:
                h_local = 0.0
            row_t.append(bm.verts.new((x, y, z_base + h_local)))
            row_b.append(bm.verts.new((x, y, z_base)))
        grid_top.append(row_t)
        grid_bot.append(row_b)

    faces = []
    for iy in range(ny):
        for ix in range(nx):
            ft = bm.faces.new([
                grid_top[iy][ix],
                grid_top[iy][ix + 1],
                grid_top[iy + 1][ix + 1],
                grid_top[iy + 1][ix],
            ])
            ft.material_index = M_SNOW
            ft.smooth = True
            ft.normal_update()
            if ft.normal.z < 0.0:
                ft.normal_flip()
            faces.append(ft)

    for ix in range(nx):
        fb = bm.faces.new([
            grid_top[ny][ix + 1],
            grid_top[ny][ix],
            grid_bot[ny][ix],
            grid_bot[ny][ix + 1],
        ])
        fb.material_index = M_SNOW
        fb.smooth = False
        fb.normal_update()
        faces.append(fb)
    for iy in range(ny):
        for side_ix in (0, nx):
            if side_ix == 0:
                vs = [grid_top[iy][0], grid_top[iy + 1][0], grid_bot[iy + 1][0], grid_bot[iy][0]]
            else:
                vs = [grid_top[iy + 1][nx], grid_top[iy][nx], grid_bot[iy][nx], grid_bot[iy + 1][nx]]
            if abs(vs[0].co.z - vs[3].co.z) > 0.01 or abs(vs[1].co.z - vs[2].co.z) > 0.01:
                fs = bm.faces.new(vs)
                fs.material_index = M_SNOW
                fs.smooth = False
                fs.normal_update()
                faces.append(fs)

    assign_box_uvs(faces, uv_layer, uv_scale=0.07)
    return faces


def add_roof_snow_cap(bm, uv_layer, x0, x1, y0_fn, y1_fn, z_fn, thickness=0.95, nx=18, ny=10, seed_phase=0.0):
    """Wind-drifted sculpted snow crust supporting both straight & swept wing roofs."""
    grid_t = []
    grid_b = []
    for iy in range(ny + 1):
        ty = iy / float(ny)
        rt = []
        rb = []
        for ix in range(nx + 1):
            tx = ix / float(nx)
            x = x0 + tx * (x1 - x0)
            ya = y0_fn(x) if callable(y0_fn) else y0_fn
            yb = y1_fn(x) if callable(y1_fn) else y1_fn
            y = ya + ty * (yb - ya)
            zb = z_fn(x, y)
            ex = math.sin(tx * math.pi) ** 0.42
            ey = math.sin(ty * math.pi) ** 0.42
            drift = (
                0.62
                + 0.24 * math.sin(tx * 9.5 + ty * 5.2 + seed_phase)
                + 0.14 * math.cos(tx * 19.0 - ty * 11.0 + seed_phase * 1.4)
            )
            ht = max(0.03, thickness * ex * ey * drift)
            rt.append(bm.verts.new((x, y, zb + ht)))
            rb.append(bm.verts.new((x, y, zb - 0.10)))
        grid_t.append(rt)
        grid_b.append(rb)

    faces = []
    for iy in range(ny):
        for ix in range(nx):
            f = bm.faces.new([
                grid_t[iy][ix],
                grid_t[iy][ix + 1],
                grid_t[iy + 1][ix + 1],
                grid_t[iy + 1][ix],
            ])
            f.material_index = M_SNOW
            f.smooth = True
            f.normal_update()
            if f.normal.z < 0.0:
                f.normal_flip()
            faces.append(f)

    for ix in range(nx):
        for side_iy in (0, ny):
            if side_iy == 0:
                vs = [grid_t[0][ix + 1], grid_t[0][ix], grid_b[0][ix], grid_b[0][ix + 1]]
            else:
                vs = [grid_t[ny][ix], grid_t[ny][ix + 1], grid_b[ny][ix + 1], grid_b[ny][ix]]
            fs = bm.faces.new(vs)
            fs.material_index = M_SNOW
            fs.smooth = True
            fs.normal_update()
            faces.append(fs)
    for iy in range(ny):
        for side_ix in (0, nx):
            if side_ix == 0:
                vs = [grid_t[iy][0], grid_t[iy + 1][0], grid_b[iy + 1][0], grid_b[iy][0]]
            else:
                vs = [grid_t[iy + 1][nx], grid_t[iy][nx], grid_b[iy][nx], grid_b[iy + 1][nx]]
            fs = bm.faces.new(vs)
            fs.material_index = M_SNOW
            fs.smooth = True
            fs.normal_update()
            faces.append(fs)

    assign_box_uvs(faces, uv_layer, uv_scale=0.08)
    return faces


# ==============================================================================
# 5. ARCHITECTURAL SECTION BUILDERS (MATCHING 33823.WEBP FILM BACKDROP!)
# ==============================================================================
def build_central_citadel_and_blast_gate(bm, uv):
    """
    Monumental Central Armored Command Citadel & Towering Crimson Blast Gate:
      - Width: ~56m (X in [-28.0, +28.0])
      - Height: ~46.0m main roof (+ parapet & rooftop comms/sensor array up to ~54.5m)
      - Depth: Y in [-10.5, +28.0] (front piers at Y=-8.2, bold overhanging brow at Y=-10.5)
      - Iconic towering deeply-recessed crimson blast gate (~20.4m wide x 29.8m tall)
        backed by ONE unified sculpted First Order crimson triumph tapestry & armored blast doors!
    """
    # 1. Rear solid monolithic fortress core backing the recessed blast gate (Y = -1.2 .. +28.0)
    add_battered_block(
        bm, uv,
        -28.0, 28.0, -1.2, 28.0, 0.0, 45.8,
        top_inset_x=(1.2, 1.2), top_inset_y=(0.0, 2.5),
        bevel=0.68, segs=2, mat_idx=M_CONCRETE, uv_scale=0.025,
    )

    # 2. Massive Flanking Concrete Portal Piers (Left X=-28..-11.8, Right X=+11.8..+28.0)
    for sx in (-1.0, 1.0):
        x_in = 11.8 * sx
        x_out = 28.0 * sx
        xa, xb = (x_out, x_in) if sx < 0 else (x_in, x_out)
        inset_x = (1.1, 0.0) if sx < 0 else (0.0, 1.1)

        add_battered_block(
            bm, uv,
            xa, xb, -8.2, 1.2, 0.0, 45.8,
            top_inset_x=inset_x, top_inset_y=(0.75, 0.0),
            bevel=0.68, segs=2, mat_idx=M_CONCRETE, uv_scale=0.026,
        )

        # Battered concrete plinth toe along front & outer flank (Z = 0.0 .. 5.0m)
        add_battered_block(
            bm, uv,
            xa - (0.6 if sx < 0 else 0.0), xb + (0.6 if sx > 0 else 0.0),
            -9.4, -7.2, 0.0, 5.0,
            top_inset_x=(0.45, 0.45), top_inset_y=(1.15, 0.0),
            bevel=0.28, segs=1, mat_idx=M_CONCRETE_DARK, uv_scale=0.030,
        )

        # Crisp vertical monolithic concrete pilaster ribs framing the blast gate piers
        for rx_off in (14.6, 19.8, 25.2):
            add_beveled_box(
                bm, uv,
                (sx * rx_off, -8.35, 19.6),
                (1.15, 0.90, 29.2),
                bevel=0.14, mat_idx=M_CONCRETE, uv_scale=0.028,
            )

        # Recessed vertical armored intake louver slot on each outer pier face
        px_slit = sx * 22.5
        add_beveled_box(
            bm, uv,
            (px_slit, -8.28, 21.8),
            (2.2, 0.75, 11.4),
            bevel=0.12, mat_idx=M_CONCRETE_DARK, uv_scale=0.045,
        )
        add_beveled_box(
            bm, uv,
            (px_slit, -8.40, 21.8),
            (1.3, 0.45, 10.0),
            bevel=0.06, mat_idx=M_STEEL, uv_scale=0.12,
        )
        for li in range(8):
            add_beveled_box(
                bm, uv,
                (px_slit, -8.66, 17.8 + li * 1.15),
                (1.12, 0.34, 0.22),
                bevel=0.03, rot=(math.radians(-20.0), 0.0, 0.0), mat_idx=M_STEEL, uv_scale=0.14,
            )

        # 3-step monumental chamfered portal jamb reveals receding 6.8m deep into the Blast Gate!
        steps = [
            (11.55, -7.8, -5.6, 30.6, M_CONCRETE_DARK),
            (10.95, -5.6, -3.4, 30.0, M_STEEL),
            (10.45, -3.4, -1.2, 29.5, M_CONCRETE_DARK),
        ]
        for x_step, ya, yb, zh, midx in steps:
            cx_s = sx * (x_step + 0.55)
            add_beveled_box(
                bm, uv,
                (cx_s, 0.5 * (ya + yb), zh * 0.5),
                (1.15, abs(yb - ya) + 0.2, zh),
                bevel=0.18, mat_idx=midx, uv_scale=0.045,
            )

        # Recessed vertical crimson architectural cove-wash light channel inside portal jamb
        add_beveled_box(
            bm, uv,
            (sx * 10.55, -4.4, 14.8),
            (0.24, 0.32, 27.6),
            bevel=0.03, mat_idx=M_RED_TRIM, uv_scale=0.15,
        )

        # Heavy partially parted Armored Blast Door Leaves tucked inside outer sides of portal!
        door_x = sx * 9.55
        add_beveled_box(
            bm, uv,
            (door_x, -2.95, 14.6),
            (2.2, 1.35, 29.2),
            bevel=0.14, mat_idx=M_STEEL, uv_scale=0.09,
        )
        # Horizontal interlocking blast-door ribs & hydraulic actuator rods (24-seg cylinders)
        for ri in range(10):
            rz = 2.4 + ri * 2.72
            add_beveled_box(
                bm, uv,
                (sx * 9.35, -3.60, rz),
                (1.9, 0.40, 0.42),
                bevel=0.05, mat_idx=M_CONCRETE_DARK, uv_scale=0.10,
            )
        for hz in (6.5, 14.8, 23.0):
            add_cylinder(
                bm, uv,
                (sx * 10.25, -3.35, hz),
                0.24, 0.24, 1.45,
                segs=24, rot=(0.0, math.pi * 0.5, 0.0), bevel=0.03, mat_idx=M_STEEL, uv_scale=0.16,
            )

    # 3. Massive Overhanging Armored Horizontal Brow / Lintel Block (Z = 33.8 .. 46.0, bold overhang to Y=-10.5!)
    add_battered_block(
        bm, uv,
        -28.5, 28.5, -10.5, 2.0, 33.8, 46.0,
        top_inset_x=(1.4, 1.4), top_inset_y=(1.2, 0.0),
        bevel=0.65, segs=2, mat_idx=M_CONCRETE, uv_scale=0.025,
    )
    # Recessed monumental dark concrete lintel header flush with front pier face (Y = -8.2 .. -1.2)
    add_beveled_box(
        bm, uv,
        (0.0, -4.7, 30.65),
        (24.0, 7.0, 1.45),
        bevel=0.20, mat_idx=M_CONCRETE_DARK, uv_scale=0.04,
    )
    # Iconic crisp dark horizontal recessed command observation slit right under the overhanging brow!
    add_recessed_slit_gallery(
        bm, uv,
        -13.2, 13.2, y_wall=-8.3, z_bot=31.45, z_top=33.55,
        recess_depth=1.65, mullion_step=3.3, brow_overhang=0.0, add_brow=False,
    )
    # Armored shadow cornice molding crowning the central citadel front face
    add_beveled_box(
        bm, uv,
        (0.0, -9.4, 45.15),
        (54.8, 2.6, 1.35),
        bevel=0.24, mat_idx=M_CONCRETE_DARK, uv_scale=0.030,
    )
    # Roof parapet perimeter walls (Z = 45.8 .. 47.4)
    add_beveled_box(bm, uv, (0.0, -8.0, 46.5), (53.2, 1.8, 1.5), bevel=0.20, mat_idx=M_CONCRETE, uv_scale=0.030)
    add_beveled_box(bm, uv, (0.0, 24.4, 46.5), (53.2, 1.8, 1.5), bevel=0.20, mat_idx=M_CONCRETE, uv_scale=0.030)
    for sx in (-1.0, 1.0):
        add_beveled_box(bm, uv, (sx * 25.8, 8.2, 46.5), (1.8, 34.0, 1.5), bevel=0.20, mat_idx=M_CONCRETE, uv_scale=0.030)

    # 4. ICONIC TOWERING CRIMSON-LIT CENTRAL BLAST GATE PORTAL (ONE UNIFIED MONUMENTAL TAPESTRY!)
    # Recessed backing crimson wall (visible in deep seam shadow)
    add_uv_quad(
        bm, uv,
        (-10.3, -1.55, 0.2),
        (10.3, -1.55, 0.2),
        (10.3, -1.55, 29.8),
        (-10.3, -1.55, 29.8),
        mat_idx=M_GATE_RED,
        uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
        desired_normal=(0.0, -1.0, 0.0),
    )
    # ONE continuous monumental sculpted crimson tapestry (18.8m wide x 28.0m tall) with continuous 0..1 UVs,
    # subtle vertical architectural drape troughs at u=0.24 and u=0.76, and ONE perfectly circular First Order emblem!
    add_sculpted_cloth_banner(
        bm, uv,
        cx=0.0, y_front=-2.25, z_bot=1.35, z_top=29.35,
        width=18.8, nx=44, nz=48,
        wave_amp=0.18, phase=0.45,
        mat_idx=M_GATE_RED, thickness=0.09,
        panel_splits=(0.24, 0.76),
    )
    # Overhead crimson architectural wash sconce bar & dark steel banner header truss
    add_beveled_box(bm, uv, (0.0, -3.15, 29.75), (20.4, 0.65, 0.36), bevel=0.05, mat_idx=M_RED_TRIM, uv_scale=0.14)
    add_beveled_box(bm, uv, (0.0, -2.55, 29.45), (21.2, 1.25, 0.62), bevel=0.09, mat_idx=M_STEEL, uv_scale=0.12)

    # 5. Ceremonial Stepped Brutalist Threshold / Rally Podium Apron at Gate Base (exact Z = 0.0!)
    add_battered_block(
        bm, uv,
        -15.4, 15.4, -12.4, -1.2, 0.0, 0.62,
        top_inset_x=(0.55, 0.55), top_inset_y=(0.55, 0.0),
        bevel=0.12, mat_idx=M_CONCRETE_DARK, uv_scale=0.045,
    )
    add_battered_block(
        bm, uv,
        -13.0, 13.0, -10.8, -1.2, 0.62, 1.24,
        top_inset_x=(0.45, 0.45), top_inset_y=(0.45, 0.0),
        bevel=0.10, mat_idx=M_CONCRETE, uv_scale=0.045,
    )
    add_beveled_box(bm, uv, (0.0, -9.8, 1.44), (6.4, 2.8, 0.42), bevel=0.08, mat_idx=M_STEEL, uv_scale=0.12)
    add_beveled_box(bm, uv, (0.0, -11.15, 1.44), (5.4, 0.16, 0.14), bevel=0.02, mat_idx=M_RED_TRIM, uv_scale=0.20)
    for sx in (-1.0, 1.0):
        add_beveled_box(
            bm, uv,
            (sx * 13.6, -10.2, 1.45),
            (1.6, 2.2, 2.9),
            bevel=0.18, mat_idx=M_CONCRETE_DARK, uv_scale=0.055,
        )
        add_cylinder(
            bm, uv,
            (sx * 13.6, -10.2, 3.05),
            0.42, 0.34, 0.55,
            segs=24, bevel=0.04, mat_idx=M_STEEL, uv_scale=0.16,
        )

    # 6. Rooftop Armored Command Bunker, Comms/Sensor Array & Exhaust Towers (Z = 45.8 .. 54.5m)
    add_battered_block(
        bm, uv,
        -15.0, 15.0, 2.0, 19.5, 45.8, 49.4,
        top_inset_x=(1.2, 1.2), top_inset_y=(1.0, 1.0),
        bevel=0.38, mat_idx=M_CONCRETE_DARK, uv_scale=0.035,
    )
    add_recessed_slit_gallery(
        bm, uv,
        -10.5, 10.5, y_wall=2.4, z_bot=46.8, z_top=48.1,
        recess_depth=0.9, mullion_step=3.0, brow_overhang=0.45,
    )
    add_beveled_box(bm, uv, (0.0, 10.5, 50.6), (6.2, 6.2, 2.6), bevel=0.24, mat_idx=M_STEEL, uv_scale=0.10)
    add_cylinder(bm, uv, (0.0, 10.5, 52.35), 2.45, 2.10, 1.45, segs=32, bevel=0.10, mat_idx=M_CONCRETE, uv_scale=0.06)
    add_cylinder(bm, uv, (0.0, 10.5, 53.30), 1.65, 0.72, 0.85, segs=32, bevel=0.08, mat_idx=M_STEEL, uv_scale=0.12)
    for sx in (-1.0, 1.0):
        add_beveled_box(
            bm, uv,
            (sx * 4.2, 10.5, 51.8),
            (0.65, 4.4, 4.2),
            bevel=0.08, rot=(0.0, sx * math.radians(14.0), 0.0), mat_idx=M_STEEL, uv_scale=0.12,
        )
        add_cylinder(bm, uv, (sx * 10.5, 9.5, 51.8), 0.34, 0.16, 4.8, segs=24, bevel=0.03, mat_idx=M_STEEL, uv_scale=0.16)
        add_cylinder(bm, uv, (sx * 10.5, 9.5, 54.35), 0.24, 0.24, 0.36, segs=24, bevel=0.04, mat_idx=M_RED_TRIM, uv_scale=0.20)
        add_vent_shaft_assembly(bm, uv, sx * 19.2, 12.5, 45.8, sx=5.4, sy=5.6, sz=3.8, face_front=True)

    # 7. Wind-Drifted Snow-Crusted Ledges & Roof Snow Cap on Central Citadel
    add_roof_snow_cap(
        bm, uv, -25.2, 25.2, -7.2, 2.2,
        z_fn=lambda x, y: 46.0, thickness=1.10, nx=20, ny=8, seed_phase=0.4,
    )
    add_roof_snow_cap(
        bm, uv, -24.5, 24.5, 19.2, 24.8,
        z_fn=lambda x, y: 45.8, thickness=1.25, nx=18, ny=6, seed_phase=1.8,
    )
    add_roof_snow_cap(
        bm, uv, -13.0, 13.0, 2.8, 18.2,
        z_fn=lambda x, y: 49.4, thickness=0.75, nx=14, ny=8, seed_phase=2.6,
    )


def build_bastion_tower(bm, uv, side):
    """
    Flanking Brutalist Bastion Tower (Left side=-1, Right side=+1):
      - Centered at X = side * 63.0m, width ~22.0m, height ~36.0m (+ snow/vent cupola to ~40m)
      - Displays a MASSIVE vertical sculpted crimson First Order banner (~7.65m x 29.35m)
    """
    cx = side * 63.0
    x_l = cx - 11.0
    x_r = cx + 11.0
    y_front = -12.6
    y_back = 15.0

    add_battered_block(
        bm, uv,
        x_l, x_r, -9.6, y_back, 0.0, 36.0,
        top_inset_x=(1.0, 1.0), top_inset_y=(0.0, 1.6),
        bevel=0.90, segs=2, mat_idx=M_CONCRETE, uv_scale=0.026,
    )

    for cs in (-1.0, 1.0):
        px0 = cx + (4.3 if cs > 0 else -11.0)
        px1 = cx + (11.0 if cs > 0 else -4.3)
        ix = (0.0, 0.95) if cs > 0 else (0.95, 0.0)
        add_battered_block(
            bm, uv,
            px0, px1, y_front, -9.0, 0.0, 36.0,
            top_inset_x=ix, top_inset_y=(0.75, 0.0),
            bevel=0.95, segs=2, mat_idx=M_CONCRETE, uv_scale=0.026,
        )
        add_battered_block(
            bm, uv,
            px0 - (0.55 if cs < 0 else 0.0), px1 + (0.55 if cs > 0 else 0.0),
            y_front - 1.35, -9.5, 0.0, 4.6,
            top_inset_x=(0.35, 0.35), top_inset_y=(1.25, 0.0),
            bevel=0.26, mat_idx=M_CONCRETE_DARK, uv_scale=0.032,
        )
        add_beveled_box(
            bm, uv,
            (cx + cs * 4.25, y_front + 1.15, 18.0),
            (0.68, 2.55, 31.2),
            bevel=0.10, mat_idx=M_STEEL, uv_scale=0.10,
        )
        add_beveled_box(
            bm, uv,
            (cx + cs * 3.92, y_front + 1.85, 18.0),
            (0.18, 0.22, 29.0),
            bevel=0.03, mat_idx=M_RED_TRIM, uv_scale=0.18,
        )

    # Overhanging armored crown brow & lower concrete sill across the banner channel
    add_battered_block(
        bm, uv,
        x_l - 0.35, x_r + 0.35, y_front - 0.85, -7.8, 33.4, 36.4,
        top_inset_x=(1.1, 1.1), top_inset_y=(0.7, 0.0),
        bevel=0.48, segs=2, mat_idx=M_CONCRETE, uv_scale=0.028,
    )
    add_beveled_box(
        bm, uv,
        (cx, y_front + 0.25, 33.15),
        (9.2, 2.4, 0.85),
        bevel=0.10, mat_idx=M_STEEL, uv_scale=0.12,
    )
    add_battered_block(
        bm, uv,
        cx - 4.8, cx + 4.8, y_front - 0.65, -9.2, 0.0, 2.7,
        top_inset_x=(0.2, 0.2), top_inset_y=(0.65, 0.0),
        bevel=0.22, mat_idx=M_CONCRETE_DARK, uv_scale=0.035,
    )

    # Dark armored backing wall & mechanical 24-seg steel banner rollers
    add_beveled_box(bm, uv, (cx, -9.75, 18.0), (8.6, 0.55, 30.8), bevel=0.08, mat_idx=M_CONCRETE_DARK, uv_scale=0.04)
    for bz in (32.75, 3.25):
        add_cylinder(
            bm, uv,
            (cx, -11.45, bz),
            0.26, 0.26, 8.3,
            segs=24, rot=(0.0, math.pi * 0.5, 0.0), bevel=0.03, mat_idx=M_STEEL, uv_scale=0.15,
        )
        for bx_off in (-3.6, -1.2, 1.2, 3.6):
            add_beveled_box(
                bm, uv,
                (cx + bx_off, -10.75, bz),
                (0.42, 1.45, 0.52),
                bevel=0.05, mat_idx=M_STEEL, uv_scale=0.16,
            )

    # MASSIVE VERTICAL SCULPTED CRIMSON FIRST ORDER BANNER (7.65m x 29.35m, 28x60 cloth grid!)
    add_sculpted_cloth_banner(
        bm, uv,
        cx=cx, y_front=-11.65, z_bot=3.35, z_top=32.70,
        width=7.65, nx=28, nz=60,
        wave_amp=0.22, phase=0.8 if side < 0 else 2.5,
        mat_idx=M_BANNER, thickness=0.08,
    )

    for flank_s in (-1.0, 1.0):
        fx = cx + flank_s * 10.65
        for fy in (-5.5, 1.5, 8.5):
            add_beveled_box(
                bm, uv,
                (fx, fy, 17.5),
                (1.1, 1.8, 32.0),
                bevel=0.18, mat_idx=M_CONCRETE_DARK, uv_scale=0.035,
            )
        add_beveled_box(
            bm, uv,
            (fx + flank_s * 0.12, -2.0, 29.5),
            (0.65, 9.0, 1.85),
            bevel=0.08, mat_idx=M_STEEL, uv_scale=0.12,
        )

    add_beveled_box(bm, uv, (cx, -9.8, 36.6), (19.6, 1.6, 1.3), bevel=0.18, mat_idx=M_CONCRETE, uv_scale=0.032)
    add_beveled_box(bm, uv, (cx, 12.6, 36.6), (19.6, 1.6, 1.3), bevel=0.18, mat_idx=M_CONCRETE, uv_scale=0.032)
    add_vent_shaft_assembly(bm, uv, cx, 4.2, 36.0, sx=6.2, sy=6.4, sz=3.2, face_front=True)
    add_cylinder(bm, uv, (cx - side * 5.8, -5.0, 38.0), 0.30, 0.16, 4.0, segs=24, bevel=0.03, mat_idx=M_STEEL, uv_scale=0.16)
    add_cylinder(bm, uv, (cx - side * 5.8, -5.0, 40.15), 0.22, 0.22, 0.34, segs=24, bevel=0.03, mat_idx=M_RED_TRIM, uv_scale=0.20)

    add_roof_snow_cap(
        bm, uv, x_l + 1.2, x_r - 1.2, y_front + 0.5, -1.0,
        z_fn=lambda x, y: 36.35, thickness=1.10, nx=14, ny=8, seed_phase=1.2 if side < 0 else 3.9,
    )
    add_roof_snow_cap(
        bm, uv, x_l + 1.6, x_r - 1.6, 8.0, 13.0,
        z_fn=lambda x, y: 36.0, thickness=1.20, nx=12, ny=6, seed_phase=2.4 if side < 0 else 5.1,
    )


def build_inner_rampart_and_buttress(bm, uv, side):
    """
    Connecting Armored Curtain Wall & Sleek Iconic Sloped Diagonal Concrete Buttress Rampart
    between Central Citadel (X = +-28m) and Bastion Tower (X = +-52m).
    """
    x_inner = side * 27.6
    x_outer = side * 52.4
    xa = min(x_inner, x_outer)
    xb = max(x_inner, x_outer)
    xm = 0.5 * (xa + xb)

    # 1. Recessed Brutalist Armored Curtain Wall (Z = 0.0 .. 19.6m, front at Y = -3.2m)
    add_battered_block(
        bm, uv,
        xa, xb, -3.2, 23.5, 0.0, 19.6,
        top_inset_x=(0.0, 0.0), top_inset_y=(1.2, 1.5),
        bevel=0.45, segs=1, mat_idx=M_CONCRETE, uv_scale=0.028,
    )
    add_battered_block(
        bm, uv,
        xa, xb, -4.6, -2.5, 0.0, 3.8,
        top_inset_x=(0.0, 0.0), top_inset_y=(1.4, 0.0),
        bevel=0.22, mat_idx=M_CONCRETE_DARK, uv_scale=0.034,
    )
    add_recessed_slit_gallery(
        bm, uv,
        xa + 2.4, xb - 2.4, y_wall=-3.1, z_bot=11.8, z_top=14.4,
        recess_depth=1.45, mullion_step=3.2, brow_overhang=0.80,
    )

    # 2. ICONIC SLEEK SLOPED DIAGONAL CONCRETE RAMPART BUTTRESS (descending from Bastion to Citadel!)
    x_hi = side * 52.2
    x_lo = side * 28.0
    poly_xz = [
        (x_lo, 0.0),
        (x_hi, 0.0),
        (x_hi, 28.0),
        (x_hi - side * 3.8, 28.0),
        (x_lo, 11.4),
    ]
    add_prism_extrude(
        bm, uv, poly_xz, y0=-9.2, y1=-3.0,
        bevel=0.52, segs=2, mat_idx=M_CONCRETE, uv_scale=0.026,
    )
    # Sleek recessed architectural triangular shadow relief (clean monolithic brutalist framing!)
    poly_in = [
        (x_lo + side * 3.2, 2.8),
        (x_hi - side * 3.0, 2.8),
        (x_hi - side * 3.0, 21.4),
        (x_lo + side * 3.2, 9.6),
    ]
    add_prism_extrude(
        bm, uv, poly_in, y0=-9.42, y1=-8.4,
        bevel=0.18, segs=1, mat_idx=M_CONCRETE_DARK, uv_scale=0.032,
    )
    # Clean horizontal armored blast-intake louver bay nestled inside the lower rampart (zero bar-chart look!)
    add_beveled_box(bm, uv, (xm, -9.46, 5.4), (11.6, 0.65, 3.6), bevel=0.10, mat_idx=M_STEEL, uv_scale=0.10)
    for li in range(5):
        lz = 4.0 + li * 0.70
        add_beveled_box(
            bm, uv,
            (xm, -9.82, lz),
            (10.8, 0.34, 0.20),
            bevel=0.03, rot=(math.radians(-22.0), 0.0, 0.0), mat_idx=M_STEEL, uv_scale=0.14,
        )
    # Clean flanking structural counterfort buttresses positioned at the two outer corners of the rampart!
    add_sloped_buttress(
        bm, uv,
        cx=side * 30.2, width_x=2.6,
        y_front_bot=-11.6, y_front_top=-9.0, y_back=-8.2,
        z_bot=0.0, z_top=9.2,
        bevel=0.22, mat_idx=M_CONCRETE_DARK, uv_scale=0.032,
    )
    add_sloped_buttress(
        bm, uv,
        cx=side * 49.8, width_x=2.8,
        y_front_bot=-12.2, y_front_top=-9.0, y_back=-8.2,
        z_bot=0.0, z_top=17.2,
        bevel=0.24, mat_idx=M_CONCRETE_DARK, uv_scale=0.032,
    )

    add_vent_shaft_assembly(bm, uv, side * 39.5, 9.5, 19.6, sx=5.8, sy=5.8, sz=3.8, face_front=True)

    def slope_z(x, y):
        t = np.clip((abs(x) - 28.0) / (48.4 - 28.0), 0.0, 1.0)
        return 11.4 + t * (28.0 - 11.4)

    add_roof_snow_cap(
        bm, uv, min(side * 28.4, side * 48.8), max(side * 28.4, side * 48.8),
        -8.6, -3.6, z_fn=slope_z, thickness=0.95, nx=16, ny=6, seed_phase=0.9 if side < 0 else 3.2,
    )
    add_roof_snow_cap(
        bm, uv, xa + 1.5, xb - 1.5, -1.8, 21.0,
        z_fn=lambda x, y: 19.6, thickness=1.18, nx=14, ny=10, seed_phase=1.7 if side < 0 else 4.3,
    )


def build_sweeping_side_wing(bm, uv, side):
    """
    Sleek Sweeping Sloped Side Fortress Wing (Left side=-1, Right side=+1):
      - Spans from Bastion Tower outer flank (X = +-73.2m) out to X = +-105.0m (total span = 210.0m!)
      - Matches 33823.webp: sleek unbroken cantilevered snow-capped concrete brow over a continuous
        recessed horizontal observation slit gallery, supported BELOW by clean diagonal concrete buttresses,
        plus rooftop ventilation shafts & sculpted alpine snowdrifts banked cleanly at Z = 0.0!
    """
    x_in = side * 73.2
    x_out = side * 105.0
    xa = min(x_in, x_out)
    xb = max(x_in, x_out)

    # Smooth sweeping front line & gently descending brutalist roofline from bastion into mountain!
    def front_y_at(ax):
        return -7.8 + ((ax - 73.2) / (105.0 - 73.2)) * 7.6

    def roof_z_at(ax):
        return 19.4 - ((ax - 73.2) / (105.0 - 73.2)) * 6.8

    def slit_top_at(ax):
        return roof_z_at(ax) - 3.2

    def slit_bot_at(ax):
        return slit_top_at(ax) - 2.65

    yf_in = front_y_at(73.2)
    yf_out = front_y_at(105.0)
    zr_in = roof_z_at(73.2)
    zr_out = roof_z_at(105.0)
    st_in = slit_top_at(73.2)
    st_out = slit_top_at(105.0)
    sb_in = slit_bot_at(73.2)
    sb_out = slit_bot_at(105.0)

    # Order endpoints so x0 < x1 for clean positive winding
    if side > 0:
        x0, x1 = x_in, x_out
        yf0, yf1 = yf_in, yf_out
        zr0, zr1 = zr_in, zr_out
        st0, st1 = st_in, st_out
        sb0, sb1 = sb_in, sb_out
    else:
        x0, x1 = x_out, x_in
        yf0, yf1 = yf_out, yf_in
        zr0, zr1 = zr_out, zr_in
        st0, st1 = st_out, st_in
        sb0, sb1 = sb_out, sb_in

    # 1. Rear solid fortress core backing the entire swept side wing (behind the recessed slit gallery)
    add_swept_wing_section(
        bm, uv, x0, x1, yf0 + 1.85, yf1 + 1.85, 25.0,
        0.0, 0.0, zr0, zr1,
        bevel=0.45, segs=2, mat_idx=M_CONCRETE, uv_scale=0.026,
    )

    # 2. Lower Armored Swept Wall Tier BELOW the observation slit gallery (Z = 0.0 .. sb)
    add_swept_wing_section(
        bm, uv, x0, x1, yf0, yf1, yf1 + 3.0 if side < 0 else yf0 + 3.0,
        0.0, 0.0, sb0, sb1,
        bevel=0.38, segs=2, mat_idx=M_CONCRETE, uv_scale=0.026,
    )
    # Battered lower plinth armor base along wing toe (Z = 0.0 .. 3.0m)
    add_swept_wing_section(
        bm, uv, x0, x1, yf0 - 1.35, yf1 - 1.35, max(yf0, yf1) + 1.0,
        0.0, 0.0, 3.0, 2.4,
        bevel=0.22, segs=1, mat_idx=M_CONCRETE_DARK, uv_scale=0.032,
    )

    # 3. Bold Unbroken Cantilevered Overhanging Concrete Roof Brow ABOVE the observation slit!
    add_swept_wing_section(
        bm, uv, x0, x1, yf0 - 1.35, yf1 - 1.35, max(yf0, yf1) + 3.8,
        st0, st1, zr0, zr1,
        bevel=0.42, segs=2, mat_idx=M_CONCRETE, uv_scale=0.026,
    )
    # Crisp dark concrete cornice band capping the cantilevered brow lip
    add_swept_wing_section(
        bm, uv, x0, x1, yf0 - 1.55, yf1 - 1.55, max(yf0, yf1) + 1.5,
        zr0 - 0.75, zr1 - 0.75, zr0 + 0.35, zr1 + 0.35,
        bevel=0.14, segs=1, mat_idx=M_CONCRETE_DARK, uv_scale=0.032,
    )

    # 4. Sleek Unobstructed Continuous Swept Observation Slit Window Gallery (with cool-white & red glow!)
    add_sloped_swept_slit_gallery(
        bm, uv, x0 + 1.2, x1 - 1.2,
        yf0 + (1.2 / 31.8) * (yf1 - yf0), yf1 - (1.2 / 31.8) * (yf1 - yf0),
        sb0 + (1.2 / 31.8) * (sb1 - sb0), sb1 - (1.2 / 31.8) * (sb1 - sb0),
        st0 + (1.2 / 31.8) * (st1 - st0), st1 - (1.2 / 31.8) * (st1 - st0),
        recess_depth=1.80, n_mullions=11,
    )

    # 5. Clean Heavy Diagonal Concrete Counterfort Buttresses bracing ONLY the LOWER wall tier (zero window clash!)
    for ax in (77.8, 85.4, 93.0, 100.6):
        yf = front_y_at(ax)
        zb_top = slit_bot_at(ax) - 0.15
        add_sloped_buttress(
            bm, uv,
            cx=side * ax, width_x=2.55,
            y_front_bot=yf - 4.3, y_front_top=yf - 0.55, y_back=yf + 2.2,
            z_bot=0.0, z_top=zb_top,
            bevel=0.24, mat_idx=M_CONCRETE, uv_scale=0.028,
        )
        add_sloped_buttress(
            bm, uv,
            cx=side * ax, width_x=0.78,
            y_front_bot=yf - 4.55, y_front_top=yf - 0.78, y_back=yf - 0.25,
            z_bot=0.0, z_top=zb_top - 0.45,
            bevel=0.07, mat_idx=M_STEEL, uv_scale=0.10,
        )

    # 6. Heavy Sloped Armored End-Cap Bunker Shoulder anchoring X = +-105.0m into mountainside
    add_battered_block(
        bm, uv,
        min(side * 101.8, side * 105.0), max(side * 101.8, side * 105.0),
        yf_out - 1.2, 25.0, 0.0, zr_out + 0.2,
        top_inset_x=(1.4, 0.0) if side < 0 else (0.0, 1.4),
        top_inset_y=(2.0, 1.6),
        bevel=0.45, segs=2, mat_idx=M_CONCRETE_DARK, uv_scale=0.032,
    )

    # 7. Rooftop Industrial Ventilation Shafts & 24-seg Armored Thermal Conduits
    add_vent_shaft_assembly(bm, uv, side * 81.5, 11.5, roof_z_at(81.5) - 0.3, sx=5.4, sy=5.4, sz=3.6, face_front=True)
    add_vent_shaft_assembly(bm, uv, side * 95.5, 13.5, roof_z_at(95.5) - 0.3, sx=4.8, sy=4.8, sz=3.2, face_front=True)
    for py_pipe in (9.2, 13.8):
        add_cylinder(
            bm, uv,
            (side * 88.5, py_pipe, 0.5 * (roof_z_at(81.5) + roof_z_at(95.5)) + 0.65),
            0.48, 0.48, 12.6,
            segs=24, rot=(0.0, math.pi * 0.5 + side * math.radians(12.2), 0.0),
            bevel=0.04, mat_idx=M_STEEL, uv_scale=0.14,
        )

    # 8. Thick Wind-Carved Snow Cap crowning the entire Sweeping Sloped Wing Roof!
    add_roof_snow_cap(
        bm, uv,
        min(side * 73.6, side * 103.8), max(side * 73.6, side * 103.8),
        y0_fn=lambda x: front_y_at(abs(x)) - 1.1,
        y1_fn=lambda x: 23.6,
        z_fn=lambda x, y: roof_z_at(abs(x)) + 0.08,
        thickness=1.45, nx=24, ny=10, seed_phase=2.2 if side < 0 else 4.8,
    )

    # 9. Sculpted Alpine Snowdrifts banked cleanly against Wing Base & Outer Shoulder (exact Z >= 0.0!)
    add_sculpted_snowdrift(
        bm, uv,
        min(side * 73.0, side * 104.8), max(side * 73.0, side * 104.8),
        y_front=-13.2, y_back=-1.8, z_base=0.0, peak_h=3.6,
        nx=26, ny=10, slope_to_back=True, seed_phase=1.1 if side < 0 else 3.7,
    )
    add_sculpted_snowdrift(
        bm, uv,
        min(side * 91.5, side * 105.0), max(side * 91.5, side * 105.0),
        y_front=-9.8, y_back=12.0, z_base=0.0, peak_h=5.6,
        nx=16, ny=12, slope_to_back=True, seed_phase=2.9 if side < 0 else 5.4,
    )
    add_sculpted_snowdrift(
        bm, uv,
        min(side * 28.0, side * 52.0), max(side * 28.0, side * 52.0),
        y_front=-13.8, y_back=-8.4, z_base=0.0, peak_h=2.0,
        nx=18, ny=8, slope_to_back=True, seed_phase=0.5 if side < 0 else 2.8,
    )


def build_rally_citadel(tex):
    mats = build_materials(tex)
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    build_central_citadel_and_blast_gate(bm, uv)
    for side in (-1.0, 1.0):
        build_bastion_tower(bm, uv, side)
    for side in (-1.0, 1.0):
        build_inner_rampart_and_buttress(bm, uv, side)
    for side in (-1.0, 1.0):
        build_sweeping_side_wing(bm, uv, side)

    bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=0.002)
    min_z_raw = min(v.co.z for v in bm.verts)
    for v in bm.verts:
        if v.co.z < 0.0:
            v.co.z = 0.0
    min_z_clamped = min(v.co.z for v in bm.verts)
    print(f"[GROUND] Raw min_z={min_z_raw:.4f} -> Clamped exact base min_z={min_z_clamped:.4f}")

    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.normal_update()

    mesh = bpy.data.meshes.new("SK_RallyCitadel_AAA_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    for m in mats:
        mesh.materials.append(m)

    obj = bpy.data.objects.new("SK_RallyCitadel_AAA", mesh)
    bpy.context.collection.objects.link(obj)

    mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    mod.use_edge_angle = True
    mod.split_angle = math.radians(36.0)
    mod.use_edge_sharp = True

    return obj


# ==============================================================================
# 6. GLB EXPORT & BINARY GLB INSPECTION
# ==============================================================================
def export_and_inspect_glb(obj, out_glb):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    bpy.ops.export_scene.gltf(
        filepath=out_glb,
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_yup=True,
        export_texcoords=True,
        export_normals=True,
        export_tangents=False,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_image_quality=88,
    )

    size_bytes = os.path.getsize(out_glb)
    with open(out_glb, "rb") as f:
        magic, ver, length = struct.unpack("<4sII", f.read(12))
        jlen, jtype = struct.unpack("<II", f.read(8))
        gltf = json.loads(f.read(jlen).decode("utf-8"))

    accessors = gltf.get("accessors", [])
    meshes = gltf.get("meshes", [])
    mats = gltf.get("materials", [])
    texs = gltf.get("textures", [])
    imgs = gltf.get("images", [])
    tris = 0
    gmin = [1e9, 1e9, 1e9]
    gmax = [-1e9, -1e9, -1e9]
    for m in meshes:
        for p in m.get("primitives", []):
            if "indices" in p:
                tris += accessors[p["indices"]]["count"] // 3
            else:
                tris += accessors[p["attributes"]["POSITION"]]["count"] // 3
            pa = accessors[p["attributes"]["POSITION"]]
            for k in range(3):
                gmin[k] = min(gmin[k], pa["min"][k])
                gmax[k] = max(gmax[k], pa["max"][k])

    gsize = [gmax[k] - gmin[k] for k in range(3)]
    print(
        f"[GLB] {os.path.basename(out_glb)}: {size_bytes:,} bytes ({size_bytes / 1048576.0:.2f} MB) | "
        f"tris={tris:,} | mats={len(mats)} texs={len(texs)} imgs={len(imgs)}"
    )
    print(
        f"[GLB-AABB (Godot Y-up)] "
        f"min=({gmin[0]:.3f}, {gmin[1]:.3f}, {gmin[2]:.3f}) "
        f"max=({gmax[0]:.3f}, {gmax[1]:.3f}, {gmax[2]:.3f}) "
        f"size=({gsize[0]:.3f}, {gsize[1]:.3f}, {gsize[2]:.3f})"
    )
    return {"size_bytes": size_bytes, "tris": tris, "min": gmin, "max": gmax, "size": gsize}


# ==============================================================================
# 7. BLENDER 5.3 EEVEE VERIFICATION RENDERS (IMPORTS ACTUAL EXPORTED GLB!)
# ==============================================================================
def render_verification_shots(glb_path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb_path)

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 900
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.12

    if hasattr(scene.eevee, "use_raytracing"):
        scene.eevee.use_raytracing = True
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 64

    world = bpy.data.worlds.new("SK_AlpineWorld")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    wnt = world.node_tree
    wnt.nodes.clear()
    wout = wnt.nodes.new("ShaderNodeOutputWorld")
    wbg = wnt.nodes.new("ShaderNodeBackground")
    wgrad = wnt.nodes.new("ShaderNodeTexGradient")
    wramp = wnt.nodes.new("ShaderNodeValToRGB")
    wmap = wnt.nodes.new("ShaderNodeMapping")
    wcoord = wnt.nodes.new("ShaderNodeTexCoord")
    wmap.inputs["Rotation"].default_value = (0.0, math.radians(90.0), 0.0)
    wramp.color_ramp.elements[0].position = 0.0
    wramp.color_ramp.elements[0].color = (0.28, 0.36, 0.46, 1.0)
    wramp.color_ramp.elements[1].position = 0.62
    wramp.color_ramp.elements[1].color = (0.64, 0.72, 0.80, 1.0)
    wbg.inputs["Strength"].default_value = 0.82
    wnt.links.new(wcoord.outputs["Generated"], wmap.inputs["Vector"])
    wnt.links.new(wmap.outputs["Vector"], wgrad.inputs["Vector"])
    wnt.links.new(wgrad.outputs["Fac"], wramp.inputs["Fac"])
    wnt.links.new(wramp.outputs["Color"], wbg.inputs["Color"])
    wnt.links.new(wbg.outputs["Background"], wout.inputs["Surface"])

    # Temporary verification-only snowy concrete parade platform plane at exact Z = -0.02m (NOT in GLB!)
    bpy.ops.mesh.primitive_plane_add(size=520.0, location=(0.0, -90.0, -0.02))
    deck = bpy.context.active_object
    deck.name = "Verify_ParadeDeckPlane"
    dmat = bpy.data.materials.new("VerifyDeckMat")
    if dmat.node_tree is None:
        dmat.use_nodes = True
    dbsdf = dmat.node_tree.nodes["Principled BSDF"]
    dbsdf.inputs["Base Color"].default_value = (0.58, 0.64, 0.71, 1.0)
    dbsdf.inputs["Roughness"].default_value = 0.82
    deck.data.materials.append(dmat)

    def add_sun(name, rot_deg, energy, col, angle_deg=3.0):
        ld = bpy.data.lights.new(name, "SUN")
        ld.energy = energy
        ld.color = col
        ld.angle = math.radians(angle_deg)
        lo = bpy.data.objects.new(name, ld)
        lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        scene.collection.objects.link(lo)

    def add_area(name, pos, tgt, energy, col, sx, sy):
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy = energy
        ld.color = col
        ld.shape = "RECTANGLE"
        ld.size = sx
        ld.size_y = sy
        ld.use_shadow = False
        lo = bpy.data.objects.new(name, ld)
        lo.location = Vector(pos)
        lo.rotation_euler = (Vector(tgt) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(lo)

    add_sun("AlpineKeySun", (52.0, 12.0, -34.0), 3.4, (0.88, 0.94, 1.00), angle_deg=2.8)
    add_sun("AlpineBounceSun", (35.0, -18.0, 138.0), 0.75, (0.62, 0.76, 0.96), angle_deg=18.0)
    add_area("GateCrimsonSpill", (0.0, -4.5, 16.0), (0.0, -24.0, 4.0), 16000.0, (1.0, 0.06, 0.08), 16.0, 22.0)

    cam_d = bpy.data.cameras.new("VerifyCam")
    cam_d.clip_start = 0.5
    cam_d.clip_end = 1400.0
    cam_o = bpy.data.objects.new("VerifyCam", cam_d)
    scene.collection.objects.link(cam_o)
    scene.camera = cam_o

    def render_shot(filename, pos, tgt, lens=30.0):
        cam_o.location = Vector(pos)
        cam_d.lens = lens
        cam_o.rotation_euler = (Vector(tgt) - Vector(pos)).to_track_quat("-Z", "Y").to_euler()
        out_p = os.path.join(VERIFY_DIR, filename)
        scene.render.filepath = out_p
        bpy.ops.render.render(write_still=True)
        print(f"[RENDER] Saved {out_p}")
        return out_p

    # Shot 1: Hero panoramic view capturing FULL 210m citadel complex matching 33823.webp vantage!
    p_hero = render_shot(
        "agent04_rally_citadel_hero.png",
        pos=(-58.0, -214.0, 48.0),
        tgt=(0.0, -4.0, 17.5),
        lens=30.0,
    )
    # Shot 2: Dramatic close-up framing BOTH Central Blast Gate + Right Bastion Tower Crimson Banner & Wing!
    p_close = render_shot(
        "agent04_rally_citadel_closeup.png",
        pos=(34.0, -104.0, 18.0),
        tgt=(27.0, -8.0, 19.0),
        lens=30.0,
    )
    return p_hero, p_close


def main():
    t0 = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    print("=== [AGENT 04] Generating Starkiller Base Rally Citadel PBR Textures ===")
    tex = generate_all_textures()

    print("=== [AGENT 04] Building First Order Rally Citadel, Blast Gate & Giant Crimson Banners ===")
    obj = build_rally_citadel(tex)

    print("=== [AGENT 04] Exporting & Inspecting GLB ===")
    stats = export_and_inspect_glb(obj, OUT_GLB)
    if stats["tris"] < 20000:
        raise RuntimeError(f"Triangle count below AAA minimum 20,000: {stats['tris']}")

    print("=== [AGENT 04] Rendering Blender 5.3 EEVEE Verification Shots ===")
    render_verification_shots(OUT_GLB)
    print(f"=== [AGENT 04] SK RALLY CITADEL AAA COMPLETE in {time.time() - t0:.2f}s ===")


if __name__ == "__main__":
    main()
