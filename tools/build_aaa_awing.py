#!/usr/bin/env python3
"""
Film-Reference AAA RZ-1 A-Wing Interceptor (Return of the Jedi ILM studio model)
Procedural Blender 5.3.1 mesh builder + 2048px PBR texture suite + Cycles audit.

Coordinate convention (Blender -> glTF 2.0 Y-up via export_yup=True):
  glTF (X, Y, Z) = Blender (X, Z, -Y)
  Blender -Y = nose (-4.800), +Y = tail/engines (+4.800)   -> length 9.600m
  Blender +Z = up   (+1.697), -Z = down         (-1.697)   -> height 3.394m
  Blender +/-X = starboard/port (+/-3.134)                 -> width  6.268m

Exact ship_catalog.gd:73 hardpoint calibration (Blender space):
  Engine nozzle centers: X = +/-1.507, Y = +4.666, Z = -0.211, inner R = 0.460m (glow 0.422m)
  Swivel cannon muzzles: X = +/-2.950, Y = -1.550, Z = -0.220
"""

import math
import os
import sys
import tempfile

import bpy
import bmesh
from mathutils import Matrix, Vector
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# ---------------------------------------------------------------------------
# Paths & Calibration Constants
# ---------------------------------------------------------------------------
REPO_ROOT = r"C:\Users\roese\Documents\godot-squadrons"
OUT_GLB = os.path.join(REPO_ROOT, "assets", "fotg", "a-wing.glb")
AUDIT_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\awing_audit"
)
TEX_TMP_DIR = os.path.join(tempfile.gettempdir(), "aaa_awing_tex_cache")
os.makedirs(TEX_TMP_DIR, exist_ok=True)
os.makedirs(AUDIT_DIR, exist_ok=True)

NOSE_Y = -4.800
TAIL_Y = 4.800
FIN_TOP_Z = 1.697
FIN_BOT_Z = -1.697
OUTER_X = 3.134

ENG_X = 1.507
ENG_Y = 4.666
ENG_Z = -0.211
ENG_INNER_R = 0.460

CANNON_X = 2.950
CANNON_MUZZLE_Y = -1.550
CANNON_Z = -0.220

# Canopy stations converted from (z_gltf, halfWidth, sillY, topY) to Blender (y_bl, half_w, z_sill, z_top)
# Sorted nose-to-aft (y_bl increasing from -3.04 to +1.34)
CANOPY_STATIONS = [
    (-3.04, 0.195, 0.550, 0.560),
    (-2.86, 0.308, 0.574, 0.646),
    (-2.60, 0.412, 0.608, 0.785),
    (-2.22, 0.484, 0.642, 0.955),
    (-1.82, 0.534, 0.670, 1.115),
    (-1.36, 0.558, 0.688, 1.258),
    (-0.92, 0.570, 0.696, 1.355),
    (-0.50, 0.576, 0.702, 1.418),  # transverse tilt-up canopy hoop arch
    (-0.25, 0.576, 0.696, 1.448),
    (0.10, 0.572, 0.690, 1.468),   # teardrop peak
    (0.55, 0.562, 0.682, 1.405),
    (1.00, 0.530, 0.680, 1.335),
    (1.34, 0.480, 0.680, 1.270),   # rear canopy collar
]

# ---------------------------------------------------------------------------
# Math / Interpolation Helpers
# ---------------------------------------------------------------------------

def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def smoothstep(e0, e1, x):
    t = clamp((x - e0) / max(1e-6, e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def catmull_rom_1d(pts, t):
    if t <= pts[0][0]:
        return pts[0][1]
    if t >= pts[-1][0]:
        return pts[-1][1]
    idx = 0
    for i in range(len(pts) - 1):
        if pts[i][0] <= t <= pts[i + 1][0]:
            idx = i
            break
    x1, y1 = pts[idx]
    x2, y2 = pts[idx + 1]
    u = (t - x1) / max(1e-6, x2 - x1)
    y0 = pts[max(0, idx - 1)][1]
    y3 = pts[min(len(pts) - 1, idx + 2)][1]
    m1 = 0.5 * (y2 - y0) if idx > 0 else (y2 - y1)
    m2 = 0.5 * (y3 - y1) if idx < len(pts) - 2 else (y2 - y1)
    u2 = u * u
    u3 = u2 * u
    return (2 * u3 - 3 * u2 + 1) * y1 + (u3 - 2 * u2 + u) * m1 + (-2 * u3 + 3 * u2) * y2 + (u3 - u2) * m2


def sample_canopy(y_bl):
    hw = catmull_rom_1d([(s[0], s[1]) for s in CANOPY_STATIONS], y_bl)
    zs = catmull_rom_1d([(s[0], s[2]) for s in CANOPY_STATIONS], y_bl)
    zt = catmull_rom_1d([(s[0], s[3]) for s in CANOPY_STATIONS], y_bl)
    return hw, zs, max(zt, zs + 0.008)


def canopy_arch_point(y_bl, theta, radial_offset=0.0):
    hw, zs, zt = sample_canopy(y_bl)
    h = max(0.008, zt - zs)
    ct = math.cos(theta)
    st = max(0.0, math.sin(theta))
    sx = 1.0 if ct >= 0.0 else -1.0
    ux = sx * (abs(ct) ** 0.90)
    uz = st ** 0.88
    x = ux * hw
    z = zs + uz * h
    if abs(radial_offset) > 1e-6:
        nx = ct / max(0.08, hw)
        nz = st / max(0.08, h)
        nl = math.hypot(nx, nz)
        if nl > 1e-6:
            x += (nx / nl) * radial_offset
            z += (nz / nl) * radial_offset
    return Vector((x, y_bl, z))


HULL_W_CTRL = [
    (-4.80, 0.86),
    (-4.42, 1.02),
    (-3.90, 1.25),
    (-3.20, 1.59),
    (-2.40, 1.96),
    (-1.50, 2.30),
    (-0.60, 2.52),
    (0.30, 2.64),
    (1.20, 2.66),
    (1.85, 2.58),
    (2.22, 2.30),
]


def hull_half_width(y_bl):
    return catmull_rom_1d(HULL_W_CTRL, y_bl)


def hull_top_center_z(y_bl):
    if y_bl <= -3.04:
        t = clamp((y_bl - (-4.80)) / (-3.04 - (-4.80)), 0.0, 1.0)
        return 0.025 + (0.550 - 0.025) * (t ** 0.84)
    if y_bl <= 1.34:
        return sample_canopy(y_bl)[1]
    t = clamp((y_bl - 1.34) / (4.05 - 1.34), 0.0, 1.0)
    return 0.680 - 0.140 * smoothstep(0.0, 1.0, t)


def hull_belly_z(y_bl):
    pts = [
        (-4.80, -0.145),
        (-4.35, -0.300),
        (-3.50, -0.480),
        (-2.40, -0.635),
        (-1.20, -0.725),
        (0.00, -0.755),
        (1.30, -0.745),
        (2.40, -0.725),
        (3.40, -0.695),
        (4.05, -0.655),
    ]
    return catmull_rom_1d(pts, y_bl)


def hull_chine_z(y_bl):
    t_nose = smoothstep(-4.80, -1.50, y_bl)
    t_aft = smoothstep(-1.50, 2.20, y_bl)
    zt = 0.015 + 0.150 * t_nose + 0.085 * t_aft
    zb = -0.115 - 0.195 * t_nose - 0.125 * t_aft
    return zt, zb


def dorsal_spine_profile(y_bl):
    t = clamp((y_bl - 1.34) / (4.02 - 1.34), 0.0, 1.0)
    hw = 0.480 * (1.0 - 0.15 * t)
    zs = hull_top_center_z(y_bl) - 0.04
    if t < 0.88:
        u = t / 0.88
        zt = 1.270 - 0.305 * (u ** 1.35)
    else:
        u = (t - 0.88) / 0.12
        zt = 0.965 - 0.245 * smoothstep(0.0, 1.0, u)
    return hw, zs, zt


# ---------------------------------------------------------------------------
# UV Atlas Mapping Helpers (Non-Overlapping Dedicated Sub-Zones!)
# ---------------------------------------------------------------------------

def uv_upper_hull(x, y):
    u = 0.02 + clamp((x + 2.85) / 5.70, 0.0, 1.0) * 0.46
    v = 0.98 - clamp((y + 4.85) / 9.20, 0.0, 1.0) * 0.46
    return (u, v)


def uv_lower_hull(x, y):
    u = 0.52 + clamp((x + 2.85) / 5.70, 0.0, 1.0) * 0.46
    v = 0.98 - clamp((y + 4.85) / 9.20, 0.0, 1.0) * 0.46
    return (u, v)


def uv_fin(y, z):
    u = 0.02 + clamp((y - 0.95) / 3.70, 0.0, 1.0) * 0.30
    v = 0.26 + clamp((z + 1.75) / 3.50, 0.0, 1.0) * 0.22
    return (u, v)


def uv_nacelle(ang_01, y):
    u = 0.36 + clamp(ang_01, 0.0, 1.0) * 0.30
    v = 0.26 + clamp((y - 1.80) / 3.05, 0.0, 1.0) * 0.22
    return (u, v)


def uv_zone_box(u0, v0, u1, v1, lx, ly):
    return (u0 + clamp(lx, 0.0, 1.0) * (u1 - u0), v0 + clamp(ly, 0.0, 1.0) * (v1 - v0))


def uv_titanium(lx, ly):
    return uv_zone_box(0.70, 0.38, 0.83, 0.48, lx, ly)


def uv_gunmetal(lx, ly):
    return uv_zone_box(0.85, 0.38, 0.98, 0.48, lx, ly)


def uv_louvers(lx, ly):
    return uv_zone_box(0.70, 0.26, 0.83, 0.36, lx, ly)


def uv_cannon_trim(lx, ly):
    return uv_zone_box(0.85, 0.26, 0.98, 0.36, lx, ly)


def uv_canopy_frame(lx, ly):
    return uv_zone_box(0.02, 0.02, 0.23, 0.22, lx, ly)


# Split F2 cleanly into clean dark matte interior (F2a) vs console switch array (F2b)!
def uv_cockpit_clean(lx, ly):
    return uv_zone_box(0.26, 0.12, 0.48, 0.22, lx, ly)


def uv_cockpit_switches(lx, ly):
    return uv_zone_box(0.26, 0.02, 0.48, 0.10, lx, ly)


def uv_pilot_suit(lx, ly):
    return uv_zone_box(0.52, 0.02, 0.66, 0.22, lx, ly)


def uv_pilot_helmet(lx, ly):
    return uv_zone_box(0.68, 0.02, 0.82, 0.22, lx, ly)


# Split G3 cleanly into pure white helmet/strap gear (G3a) vs chest-box switch face (G3b)!
def uv_pilot_white_gear(lx, ly):
    return uv_zone_box(0.84, 0.14, 0.90, 0.22, lx, ly)


def uv_pilot_chestbox(lx, ly):
    return uv_zone_box(0.84, 0.02, 0.90, 0.12, lx, ly)


def uv_pilot_skin(lx, ly):
    return uv_zone_box(0.92, 0.13, 0.98, 0.22, lx, ly)


def uv_pilot_glove(lx, ly):
    return uv_zone_box(0.92, 0.02, 0.98, 0.11, lx, ly)


# ---------------------------------------------------------------------------
# Procedural 2048x2048 Film-Grade PBR Texture Suite Generator
# ---------------------------------------------------------------------------

def _value_noise_2d(h, w, grid_h, grid_w, seed):
    rng = np.random.default_rng(seed)
    g = rng.random((grid_h + 1, grid_w + 1), dtype=np.float32)
    ys = np.linspace(0.0, grid_h, h, endpoint=False, dtype=np.float32)
    xs = np.linspace(0.0, grid_w, w, endpoint=False, dtype=np.float32)
    yi = np.floor(ys).astype(np.int32)
    xi = np.floor(xs).astype(np.int32)
    yf = ys - yi
    xf = xs - xi
    yf = yf * yf * (3.0 - 2.0 * yf)
    xf = xf * xf * (3.0 - 2.0 * xf)
    g00 = g[yi[:, None], xi[None, :]]
    g10 = g[yi[:, None], xi[None, :] + 1]
    g01 = g[yi[:, None] + 1, xi[None, :]]
    g11 = g[yi[:, None] + 1, xi[None, :] + 1]
    top = g00 * (1.0 - xf[None, :]) + g10 * xf[None, :]
    bot = g01 * (1.0 - xf[None, :]) + g11 * xf[None, :]
    return top * (1.0 - yf[:, None]) + bot * yf[:, None]


def _fbm_2d(h, w, octaves, seed):
    acc = np.zeros((h, w), dtype=np.float32)
    amp = 1.0
    norm = 0.0
    for idx, (gh, gw) in enumerate(octaves):
        acc += amp * _value_noise_2d(h, w, gh, gw, seed + idx * 97)
        norm += amp
        amp *= 0.52
    return acc / max(1e-6, norm)


def _height_to_normal_u8(h_map, strength=3.4):
    gx = np.roll(h_map, -1, axis=1) - np.roll(h_map, 1, axis=1)
    gy = np.roll(h_map, -1, axis=0) - np.roll(h_map, 1, axis=0)
    nx = -gx * strength
    ny = gy * strength
    nz = np.ones_like(h_map, dtype=np.float32)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    nrm = np.stack(
        [
            nx * inv_len * 0.5 + 0.5,
            ny * inv_len * 0.5 + 0.5,
            nz * inv_len * 0.5 + 0.5,
        ],
        axis=-1,
    )
    return np.clip(nrm * 255.0, 0, 255).astype(np.uint8)


def _uv_px(u, v, size):
    x = int(round(clamp(u, 0.0, 1.0) * (size - 1)))
    y = int(round((1.0 - clamp(v, 0.0, 1.0)) * (size - 1)))
    return (x, y)


def _rect_px(u0, v0, u1, v1, size):
    x0, y1 = _uv_px(u0, v0, size)
    x1, y0 = _uv_px(u1, v1, size)
    return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def generate_pbr_textures():
    S = 2048
    print("[TEX] Generating 2048x2048 film-grade ROTJ A-Wing PBR atlas...")

    alb = np.zeros((S, S, 3), dtype=np.float32)
    rgh = np.full((S, S), 0.62, dtype=np.float32)
    met = np.full((S, S), 0.08, dtype=np.float32)
    ao = np.ones((S, S), dtype=np.float32)
    hmap = np.full((S, S), 0.55, dtype=np.float32)

    n_macro = _fbm_2d(S, S, [(10, 10), (24, 24), (56, 56)], seed=101)
    n_fine = _fbm_2d(S, S, [(80, 80), (192, 192), (384, 384)], seed=202)
    n_streaks = _fbm_2d(S, S, [(14, 96), (28, 210), (56, 420)], seed=303)
    n_chip = _fbm_2d(S, S, [(160, 160), (380, 380)], seed=404)

    # Authentic ROTJ ILM studio model color palette
    COL_WHITE = np.array([221.0, 216.0, 206.0], dtype=np.float32) / 255.0       # #DDD8CE warm off-white
    COL_WHITE_GREY = np.array([196.0, 193.0, 187.0], dtype=np.float32) / 255.0  # ILM replacement panel grey
    COL_WHITE_WARM = np.array([214.0, 207.0, 194.0], dtype=np.float32) / 255.0
    COL_CRIMSON = np.array([141.0, 36.0, 30.0], dtype=np.float32) / 255.0       # #8D241E rich Rebel crimson
    COL_CRIMSON_HI = np.array([156.0, 42.0, 34.0], dtype=np.float32) / 255.0
    COL_CRIMSON_DK = np.array([104.0, 25.0, 21.0], dtype=np.float32) / 255.0
    COL_GOLD = np.array([204.0, 158.0, 58.0], dtype=np.float32) / 255.0
    COL_TITANIUM = np.array([158.0, 163.0, 170.0], dtype=np.float32) / 255.0
    COL_GUNMETAL = np.array([58.0, 61.0, 66.0], dtype=np.float32) / 255.0       # realistic dark oiled steel
    COL_SOOT = np.array([38.0, 35.0, 32.0], dtype=np.float32) / 255.0

    alb[:, :, :] = COL_WHITE[None, None, :] * (0.94 + 0.10 * n_macro[:, :, None])

    us = np.linspace(0.0, 1.0, S, dtype=np.float32)[None, :]
    vs = np.linspace(1.0, 0.0, S, dtype=np.float32)[:, None]

    # -----------------------------------------------------------------------
    # ZONE A: Upper Hull Planform (u: 0.01..0.49, v: 0.51..0.99)
    # -----------------------------------------------------------------------
    x_a = ((us - 0.02) / 0.46) * 5.70 - 2.85
    y_a = ((0.98 - vs) / 0.46) * 9.20 - 4.85
    mask_a = (us <= 0.50) & (vs >= 0.50)

    # Asymmetric ILM panel tonal variation (swept coordinates follow the wedge!)
    ax_a = np.abs(x_a)
    sweep_u = ax_a - 0.28 * (y_a + 4.80)
    px_cell = np.floor((sweep_u + 4.0) / 0.58).astype(np.int32)
    py_cell = np.floor((y_a + 5.0) / 0.92).astype(np.int32)
    panel_hash = ((px_cell * 73856093) ^ (py_cell * 19349663)) & 255
    panel_tone = 0.955 + 0.085 * (panel_hash.astype(np.float32) / 255.0)

    zone_a_col = COL_WHITE[None, None, :] * panel_tone[:, :, None]
    # Authentic ILM contrasting light-grey & warm-beige kitbash panels on upper wings
    grey_plate1 = (ax_a > 1.20) & (ax_a < 1.88) & (y_a > -1.35) & (y_a < -0.25)
    grey_plate2 = (ax_a > 1.05) & (ax_a < 1.65) & (y_a > 0.72) & (y_a < 1.48)
    warm_plate = (ax_a > 1.62) & (ax_a < 2.25) & (y_a > -0.15) & (y_a < 0.72)
    zone_a_col = np.where((grey_plate1 | grey_plate2)[:, :, None], COL_WHITE_GREY[None, None, :] * panel_tone[:, :, None], zone_a_col)
    zone_a_col = np.where(warm_plate[:, :, None], COL_WHITE_WARM[None, None, :] * panel_tone[:, :, None], zone_a_col)

    # Iconic ROTJ Crimson Arrowhead Fuselage Stripe
    stripe_hw = np.where(
        y_a < -3.00,
        0.56 + 0.34 * np.clip((y_a + 4.80) / 1.80, 0.0, 1.0),
        np.where(
            y_a < 1.38,
            0.90 - 0.14 * np.clip((y_a + 3.00) / 4.38, 0.0, 1.0),
            0.54 - 0.06 * np.clip((y_a - 1.38) / 2.70, 0.0, 1.0),
        ),
    )
    crimson_mask = ax_a < stripe_hw
    # Outboard wing shoulder crimson chevron marking
    wing_accent = (ax_a > 1.78) & (ax_a < 2.08) & (y_a > 0.78) & (y_a < 1.88)
    # Nose tip outer crimson cheek wedges (leaving off-white leading tip contrast)
    crimson_total = crimson_mask | wing_accent

    crimson_var = COL_CRIMSON[None, None, :] * (0.90 + 0.22 * n_macro[:, :, None] + 0.06 * (panel_tone[:, :, None] - 1.0))
    zone_a_col = np.where(crimson_total[:, :, None], crimson_var, zone_a_col)

    # Crisp off-white racing pinstripe framing forward crimson arrowhead
    pinstripe = (np.abs(ax_a - (stripe_hw - 0.052)) < 0.015) & (y_a > -4.60) & (y_a < -2.75)
    zone_a_col = np.where(pinstripe[:, :, None], COL_WHITE[None, None, :] * 0.96, zone_a_col)

    # Tiny authentic gold/yellow maintenance hatch marks & nose sensor decals
    nose_hatch = (np.abs(ax_a - 0.36) < 0.062) & (y_a > -4.02) & (y_a < -3.76)
    wing_stencil = (np.abs(ax_a - 1.48) < 0.055) & (y_a > -0.18) & (y_a < 0.16)
    zone_a_col = np.where((nose_hatch | wing_stencil)[:, :, None], COL_GOLD[None, None, :] * 0.90, zone_a_col)

    # Realistic directional carbon/exhaust soot streaks (subtle, layered, high-res)
    soot_a = (
        np.exp(-((ax_a - 1.54) / 0.52) ** 2) * np.clip((y_a - 0.10) / 2.25, 0.0, 1.0) * 0.42
        + np.exp(-((ax_a - 0.52) / 0.34) ** 2) * np.clip((y_a - 2.30) / 1.70, 0.0, 1.0) * 0.32
        + np.exp(-((ax_a - 1.18) / 0.22) ** 2) * np.clip((y_a - 1.25) / 0.85, 0.0, 1.0) * 0.26
        + np.clip((y_a + 4.80) / 0.35, 0.0, 1.0) * (1.0 - np.clip((y_a + 4.10) / 0.70, 0.0, 1.0)) * 0.14
    ) * (0.40 + 0.90 * n_streaks)
    soot_a = np.clip(soot_a, 0.0, 0.58)
    zone_a_col = zone_a_col * (1.0 - soot_a[:, :, None]) + COL_SOOT[None, None, :] * soot_a[:, :, None]

    # Fine micro-chipped bare metal edges along crimson boundary & nose leading edge
    edge_band = (np.abs(ax_a - stripe_hw) < 0.025) | (y_a < -4.58)
    chips_a = edge_band & (n_chip > 0.76)
    zone_a_col = np.where(chips_a[:, :, None], COL_TITANIUM[None, None, :] * 0.80, zone_a_col)

    alb = np.where(mask_a[:, :, None], zone_a_col, alb)
    rgh = np.where(mask_a, np.where(chips_a, 0.32, 0.58 + 0.12 * n_fine + 0.12 * soot_a), rgh)
    met = np.where(mask_a, np.where(chips_a, 0.84, 0.08), met)
    hmap = np.where(mask_a, 0.55 + 0.03 * n_fine - np.where(chips_a, 0.03, 0.0), hmap)

    # -----------------------------------------------------------------------
    # ZONE B: Lower Hull Planform (u: 0.51..0.99, v: 0.51..0.99)
    # -----------------------------------------------------------------------
    x_b = ((us - 0.52) / 0.46) * 5.70 - 2.85
    y_b = ((0.98 - vs) / 0.46) * 9.20 - 4.85
    mask_b = (us > 0.50) & (vs >= 0.50)
    ax_b = np.abs(x_b)

    bx_cell = np.floor((ax_b - 0.24 * (y_b + 4.8) + 4.0) / 0.65).astype(np.int32)
    by_cell = np.floor((y_b + 5.0) / 0.95).astype(np.int32)
    b_hash = ((bx_cell * 83492791) ^ (by_cell * 297121507)) & 255
    b_tone = 0.93 + 0.09 * (b_hash.astype(np.float32) / 255.0)

    zone_b_col = COL_WHITE[None, None, :] * 0.94 * b_tone[:, :, None]
    chin_crimson = (ax_b < 0.76) & (y_b < -3.65)
    zone_b_col = np.where(chin_crimson[:, :, None], COL_CRIMSON[None, None, :] * 0.94, zone_b_col)
    missile_bay_b = (np.abs(ax_b - 0.50) < 0.16) & (y_b > -4.45) & (y_b < -3.28)
    ventral_rad_b = (ax_b < 0.46) & (y_b > 2.40) & (y_b < 3.85)
    zone_b_col = np.where((missile_bay_b | ventral_rad_b)[:, :, None], COL_GUNMETAL[None, None, :] * 0.82, zone_b_col)
    soot_b = np.clip(0.10 + 0.28 * np.clip((y_b + 1.0) / 5.0, 0.0, 1.0), 0.0, 0.44) * n_streaks
    zone_b_col = zone_b_col * (1.0 - soot_b[:, :, None]) + COL_SOOT[None, None, :] * soot_b[:, :, None]

    alb = np.where(mask_b[:, :, None], zone_b_col, alb)
    rgh = np.where(mask_b, np.where(missile_bay_b | ventral_rad_b, 0.44, 0.62 + 0.10 * n_fine), rgh)
    met = np.where(mask_b, np.where(missile_bay_b | ventral_rad_b, 0.78, 0.08), met)
    hmap = np.where(mask_b, 0.55 + 0.03 * n_fine, hmap)

    # -----------------------------------------------------------------------
    # ZONE C: Stabilizer Fins Side Profile (u: 0.01..0.33, v: 0.25..0.49)
    # -----------------------------------------------------------------------
    mask_c = (us <= 0.34) & (vs >= 0.24) & (vs < 0.50)
    y_c = 0.95 + ((us - 0.02) / 0.30) * 3.70
    z_c = -1.75 + ((vs - 0.26) / 0.22) * 3.50
    zone_c_col = COL_WHITE[None, None, :] * (0.95 + 0.09 * n_macro[:, :, None])
    fin_stripe = ((z_c > 1.24) & (z_c < 1.48)) | ((z_c < -1.26) & (z_c > -1.46))
    zone_c_col = np.where(fin_stripe[:, :, None], COL_CRIMSON_HI[None, None, :] * (0.93 + 0.14 * n_macro[:, :, None]), zone_c_col)
    fin_soot = np.exp(-((np.abs(z_c) - 0.35) / 0.55) ** 2) * np.clip((y_c - 2.9) / 1.6, 0.0, 1.0) * 0.44 * (0.45 + 0.80 * n_streaks)
    zone_c_col = zone_c_col * (1.0 - fin_soot[:, :, None]) + COL_SOOT[None, None, :] * fin_soot[:, :, None]

    alb = np.where(mask_c[:, :, None], zone_c_col, alb)
    rgh = np.where(mask_c, 0.60 + 0.10 * n_fine + 0.12 * fin_soot, rgh)
    met = np.where(mask_c, 0.08, met)
    hmap = np.where(mask_c, 0.55 + 0.03 * n_fine, hmap)

    # -----------------------------------------------------------------------
    # ZONE D: Cylindrical Engine Nacelles Wrap (u: 0.35..0.67, v: 0.25..0.49)
    # -----------------------------------------------------------------------
    mask_d = (us > 0.34) & (us <= 0.68) & (vs >= 0.24) & (vs < 0.50)
    y_d = 1.80 + ((vs - 0.26) / 0.22) * 3.05
    zone_d_col = COL_CRIMSON[None, None, :] * (0.88 + 0.22 * n_macro[:, :, None])
    cream_ring = (y_d > 2.52) & (y_d < 2.66)
    dk_band = (y_d > 3.18) & (y_d < 3.44)
    ti_collar = y_d > 3.98
    zone_d_col = np.where(cream_ring[:, :, None], COL_WHITE[None, None, :] * 0.90, zone_d_col)
    zone_d_col = np.where(dk_band[:, :, None], COL_CRIMSON_DK[None, None, :] * 0.95, zone_d_col)
    zone_d_col = np.where(ti_collar[:, :, None], COL_TITANIUM[None, None, :] * (0.86 + 0.18 * n_fine[:, :, None]), zone_d_col)
    nac_soot = np.clip((y_d - 2.85) / 1.45, 0.0, 1.0) * 0.44 * (0.42 + 0.85 * n_streaks)
    zone_d_col = zone_d_col * (1.0 - nac_soot[:, :, None]) + COL_SOOT[None, None, :] * nac_soot[:, :, None]
    # Fine realistic edge chipping along flange rings (higher threshold -> crisp micro-chips, never blocky!)
    nac_chips = ((np.abs(y_d - 2.38) < 0.024) | (np.abs(y_d - 3.32) < 0.024) | (np.abs(y_d - 3.98) < 0.028)) & (n_chip > 0.77)
    zone_d_col = np.where(nac_chips[:, :, None], COL_TITANIUM[None, None, :] * 0.86, zone_d_col)

    alb = np.where(mask_d[:, :, None], zone_d_col, alb)
    rgh = np.where(mask_d, np.where(ti_collar | nac_chips, 0.30 + 0.08 * n_fine, 0.56 + 0.12 * n_fine + 0.12 * nac_soot), rgh)
    met = np.where(mask_d, np.where(ti_collar | nac_chips, 0.86, 0.12), met)
    hmap = np.where(mask_d, 0.55 + 0.03 * n_fine, hmap)

    # -----------------------------------------------------------------------
    # ZONE E: Bare Titanium, Realistic Dark Gunmetal, Louvers & Cannon Trim
    # -----------------------------------------------------------------------
    # E1: Brushed Bare Titanium (u: 0.68..0.84, v: 0.37..0.50)
    mask_e1 = (us > 0.68) & (us <= 0.84) & (vs >= 0.37) & (vs < 0.50)
    brush = _fbm_2d(S, S, [(180, 16), (360, 32)], seed=505)
    e1_col = COL_TITANIUM[None, None, :] * (0.86 + 0.20 * brush[:, :, None])
    alb = np.where(mask_e1[:, :, None], e1_col, alb)
    rgh = np.where(mask_e1, 0.28 + 0.10 * brush, rgh)
    met = np.where(mask_e1, 0.86, met)
    hmap = np.where(mask_e1, 0.55 + 0.04 * brush, hmap)

    # E2: Authentic Dark Oiled Gunmetal with Subtle Heat-Scorched Bronze/Slate Temper (u: 0.84..1.00, v: 0.37..0.50)
    mask_e2 = (us > 0.84) & (vs >= 0.37) & (vs < 0.50)
    heat_t = np.clip((vs - 0.37) / 0.13, 0.0, 1.0)
    # Subtle, realistic dark metallic charcoal with only ~6% bronze/slate heat temper (NO purple!)
    temper = np.stack(
        [
            0.22 + 0.05 * np.exp(-((heat_t - 0.30) / 0.24) ** 2),
            0.22 + 0.03 * np.exp(-((heat_t - 0.34) / 0.24) ** 2),
            0.24 + 0.04 * np.exp(-((heat_t - 0.72) / 0.24) ** 2),
        ],
        axis=-1,
    )
    e2_col = temper * (0.84 + 0.24 * brush[:, :, None])
    alb = np.where(mask_e2[:, :, None], e2_col, alb)
    rgh = np.where(mask_e2, 0.34 + 0.11 * n_fine, rgh)
    met = np.where(mask_e2, 0.88, met)
    hmap = np.where(mask_e2, 0.55 + 0.04 * brush, hmap)

    # E3: Dark Radiator Louvers & Slats (u: 0.68..0.84, v: 0.24..0.37)
    mask_e3 = (us > 0.68) & (us <= 0.84) & (vs >= 0.24) & (vs < 0.37)
    slat_phase = ((vs - 0.24) / 0.13) * 28.0
    slat_saw = slat_phase - np.floor(slat_phase)
    slat_shade = 0.22 + 0.78 * np.clip(slat_saw * 1.4, 0.0, 1.0)
    e3_col = COL_GUNMETAL[None, None, :] * 0.76 * slat_shade[:, :, None]
    alb = np.where(mask_e3[:, :, None], e3_col, alb)
    rgh = np.where(mask_e3, 0.44 + 0.16 * (1.0 - slat_shade), rgh)
    met = np.where(mask_e3, 0.74, met)
    ao = np.where(mask_e3, 0.35 + 0.65 * slat_shade, ao)
    hmap = np.where(mask_e3, 0.25 + 0.60 * slat_saw, hmap)

    # E4: Ceramic White Sleeve & Crimson Muzzle Ring (u: 0.84..1.00, v: 0.24..0.37)
    mask_e4 = (us > 0.84) & (vs >= 0.24) & (vs < 0.37)
    e4_is_red = vs > 0.31
    e4_col = np.where(
        e4_is_red[:, :, None],
        COL_CRIMSON[None, None, :] * (0.90 + 0.16 * n_fine[:, :, None]),
        COL_WHITE[None, None, :] * (0.96 + 0.06 * n_fine[:, :, None]),
    )
    alb = np.where(mask_e4[:, :, None], e4_col, alb)
    rgh = np.where(mask_e4, np.where(e4_is_red, 0.46, 0.42), rgh)
    met = np.where(mask_e4, np.where(e4_is_red, 0.26, 0.12), met)
    hmap = np.where(mask_e4, 0.55 + 0.02 * n_fine, hmap)

    # -----------------------------------------------------------------------
    # ZONE F: Canopy Frame (F1), Clean Dark Cockpit (F2a) & Console Switches (F2b)
    # -----------------------------------------------------------------------
    mask_f1 = (us <= 0.25) & (vs < 0.24)
    f1_base = np.array([56.0, 60.0, 65.0], dtype=np.float32) / 255.0
    f1_col = f1_base[None, None, :] * (0.88 + 0.22 * n_fine[:, :, None])
    alb = np.where(mask_f1[:, :, None], f1_col, alb)
    rgh = np.where(mask_f1, 0.40 + 0.10 * n_fine, rgh)
    met = np.where(mask_f1, 0.62, met)
    hmap = np.where(mask_f1, 0.55 + 0.03 * n_fine, hmap)

    # F2a (v: 0.11..0.24): Clean matte dark charcoal titanium / seat cushions (NO colored switches!)
    mask_f2 = (us > 0.25) & (us <= 0.50) & (vs < 0.24)
    f2_base = np.array([42.0, 46.0, 52.0], dtype=np.float32) / 255.0
    f2_col = f2_base[None, None, :] * (0.88 + 0.20 * n_fine[:, :, None])
    alb = np.where(mask_f2[:, :, None], f2_col, alb)
    rgh = np.where(mask_f2, 0.70 + 0.08 * n_fine, rgh)
    met = np.where(mask_f2, 0.22, met)
    hmap = np.where(mask_f2, 0.55 + 0.03 * n_fine, hmap)

    # -----------------------------------------------------------------------
    # ZONE G: Rebel A-Wing Pilot (Flight Suit, Helmet, Clean White Gear, Chestbox, Skin, Gloves)
    # -----------------------------------------------------------------------
    mask_g1 = (us > 0.50) & (us <= 0.67) & (vs < 0.24)
    col_olive = np.array([78.0, 92.0, 58.0], dtype=np.float32) / 255.0
    weave = 0.5 + 0.5 * np.sin(us * 1200.0) * np.sin(vs * 1200.0)
    g1_col = col_olive[None, None, :] * (0.88 + 0.16 * n_fine[:, :, None] + 0.04 * weave[:, :, None])
    alb = np.where(mask_g1[:, :, None], g1_col, alb)
    rgh = np.where(mask_g1, 0.84 + 0.06 * weave, rgh)
    met = np.where(mask_g1, 0.02, met)
    hmap = np.where(mask_g1, 0.55 + 0.04 * weave, hmap)

    mask_g2 = (us > 0.67) & (us <= 0.83) & (vs < 0.24)
    hl_u = (us - 0.68) / 0.14
    hl_v = (vs - 0.02) / 0.20
    col_helm_w = np.array([232.0, 228.0, 220.0], dtype=np.float32) / 255.0
    helm_crest = np.abs(hl_u - 0.50) < 0.105
    helm_side_red = (np.abs(hl_u - 0.50) > 0.28) & (np.abs(hl_u - 0.50) < 0.36) & (hl_v > 0.25) & (hl_v < 0.78)
    helm_gold = (np.abs(hl_u - 0.50) > 0.12) & (np.abs(hl_u - 0.50) < 0.16) & (hl_v > 0.35) & (hl_v < 0.80)
    g2_col = col_helm_w[None, None, :] * (0.95 + 0.08 * n_fine[:, :, None])
    g2_col = np.where((helm_crest | helm_side_red)[:, :, None], COL_CRIMSON_HI[None, None, :], g2_col)
    g2_col = np.where(helm_gold[:, :, None], COL_GOLD[None, None, :], g2_col)
    alb = np.where(mask_g2[:, :, None], g2_col, alb)
    rgh = np.where(mask_g2, 0.32 + 0.08 * n_fine, rgh)
    met = np.where(mask_g2, 0.08, met)
    hmap = np.where(mask_g2, 0.55 + 0.02 * n_fine, hmap)

    mask_g3 = (us > 0.83) & (us <= 0.91) & (vs < 0.24)
    g3_col = np.array([224.0, 220.0, 212.0], dtype=np.float32) / 255.0
    alb = np.where(mask_g3[:, :, None], g3_col[None, None, :] * (0.95 + 0.06 * n_fine[:, :, None]), alb)
    rgh = np.where(mask_g3, 0.44, rgh)
    met = np.where(mask_g3, 0.10, met)

    mask_g4_skin = (us > 0.91) & (vs >= 0.12) & (vs < 0.24)
    mask_g4_glove = (us > 0.91) & (vs < 0.12)
    col_skin = np.array([204.0, 156.0, 126.0], dtype=np.float32) / 255.0
    col_glove = np.array([34.0, 36.0, 40.0], dtype=np.float32) / 255.0
    alb = np.where(mask_g4_skin[:, :, None], col_skin[None, None, :] * (0.95 + 0.08 * n_fine[:, :, None]), alb)
    rgh = np.where(mask_g4_skin, 0.62, rgh)
    met = np.where(mask_g4_skin, 0.02, met)
    alb = np.where(mask_g4_glove[:, :, None], col_glove[None, None, :], alb)
    rgh = np.where(mask_g4_glove, 0.56, rgh)
    met = np.where(mask_g4_glove, 0.08, met)

    # -----------------------------------------------------------------------
    # Crisp Vector Panel Seams, Rivets, Swept Arrowhead Lines & Console Switches
    # -----------------------------------------------------------------------
    seam_img = Image.new("L", (S, S), 255)
    sdraw = ImageDraw.Draw(seam_img)

    def draw_hull_line(zone_fn, p0, p1, width=2, val=75, mirror=True):
        a0 = _uv_px(*zone_fn(p0[0], p0[1]), S)
        a1 = _uv_px(*zone_fn(p1[0], p1[1]), S)
        sdraw.line([a0, a1], fill=val, width=width)
        if mirror and (abs(p0[0]) > 1e-4 or abs(p1[0]) > 1e-4):
            b0 = _uv_px(*zone_fn(-p0[0], p0[1]), S)
            b1 = _uv_px(*zone_fn(-p1[0], p1[1]), S)
            sdraw.line([b0, b1], fill=val, width=width)

    def draw_hull_rivets(zone_fn, p0, p1, count=10, mirror=True):
        for i in range(1, count):
            t = i / float(count)
            x = p0[0] + (p1[0] - p0[0]) * t
            y = p0[1] + (p1[1] - p0[1]) * t
            px, py = _uv_px(*zone_fn(x, y), S)
            sdraw.ellipse([px - 1, py - 1, px + 1, py + 1], fill=95)
            if mirror and abs(x) > 1e-4:
                mx, my = _uv_px(*zone_fn(-x, y), S)
                sdraw.ellipse([mx - 1, my - 1, mx + 1, my + 1], fill=95)

    # Upper Hull Panel Seams: Authentic swept aerospace layout (non-uniform spacing!)
    for y_s in (-4.42, -3.78, -3.04, -2.08, -1.12, -0.18, 0.72, 1.48, 2.10, 2.95, 3.62):
        w = hull_half_width(clamp(y_s, -4.80, 2.22)) if y_s <= 2.22 else 0.90
        # Subtle swept angle on outer wing cross-seams
        y_out = y_s + (0.28 if -3.1 < y_s < 1.6 else 0.0)
        draw_hull_line(uv_upper_hull, (0.0, y_s), (min(0.88, w), y_s), width=2, val=78, mirror=True)
        if w > 0.92:
            draw_hull_line(uv_upper_hull, (0.88, y_s), (w, y_out), width=2, val=82, mirror=True)
            draw_hull_rivets(uv_upper_hull, (0.94, y_s + 0.04), (w - 0.10, y_out + 0.04), count=8, mirror=True)

    # Swept longitudinal arrowhead seams following the wedge contour
    long_lines_a = [
        ((0.25, -4.76), (0.25, -3.04)),
        ((0.56, -4.76), (0.90, -3.00)),
        ((0.90, -3.00), (0.82, 1.38)),
        ((0.82, 1.38), (0.50, 3.92)),
        ((1.05, -3.45), (1.42, 2.10)),
        ((1.50, -2.45), (2.04, 2.08)),
        ((0.48, 1.34), (0.42, 3.95)),
    ]
    for p0, p1 in long_lines_a:
        draw_hull_line(uv_upper_hull, p0, p1, width=2, val=70, mirror=True)
        draw_hull_rivets(uv_upper_hull, (p0[0] + 0.035, p0[1]), (p1[0] + 0.035, p1[1]), count=14, mirror=True)

    # Recessed inspection hatches & nose emitter panels (flush with crisp dark seam outline!)
    for hx0, hy0, hx1, hy1 in [
        (1.20, -1.12, 1.72, -0.35),
        (1.18, 0.78, 1.66, 1.36),
        (0.28, -4.05, 0.46, -3.72),
    ]:
        draw_hull_line(uv_upper_hull, (hx0, hy0), (hx1, hy0), 2, 58)
        draw_hull_line(uv_upper_hull, (hx1, hy0), (hx1, hy1), 2, 58)
        draw_hull_line(uv_upper_hull, (hx1, hy1), (hx0, hy1), 2, 58)
        draw_hull_line(uv_upper_hull, (hx0, hy1), (hx0, hy0), 2, 58)

    # Lower Hull Panel Seams & Tricycle Landing Gear Doors (Zone B)
    for y_s in (-4.35, -3.28, -2.35, -1.35, -0.30, 0.80, 1.85, 2.52, 3.35):
        w = hull_half_width(clamp(y_s, -4.80, 2.22)) if y_s <= 2.22 else 0.90
        draw_hull_line(uv_lower_hull, (0.0, y_s), (w, y_s), width=2, val=80, mirror=True)
    for p0, p1 in [((0.36, -4.50), (0.48, 3.85)), ((1.05, -3.20), (1.36, 2.15)), ((1.65, -1.85), (2.05, 2.10))]:
        draw_hull_line(uv_lower_hull, p0, p1, width=2, val=76, mirror=True)
    for bx0, by0, bx1, by1 in [(-0.28, -2.80, 0.28, -1.65), (0.70, 0.85, 1.25, 2.20)]:
        mir = bx0 > 0
        draw_hull_line(uv_lower_hull, (bx0, by0), (bx1, by0), 3, 45, mirror=mir)
        draw_hull_line(uv_lower_hull, (bx1, by0), (bx1, by1), 3, 45, mirror=mir)
        draw_hull_line(uv_lower_hull, (bx1, by1), (bx0, by1), 3, 45, mirror=mir)
        draw_hull_line(uv_lower_hull, (bx0, by1), (bx0, by0), 3, 45, mirror=mir)

    # Fin Panel Seams & Rudder Hinge Line (Zone C)
    for y_f in (2.38, 3.15, 3.65, 4.08):
        p0 = _uv_px(*uv_fin(y_f, -1.70), S)
        p1 = _uv_px(*uv_fin(y_f, 1.70), S)
        sdraw.line([p0, p1], fill=62 if abs(y_f - 4.08) < 0.05 else 92, width=3 if abs(y_f - 4.08) < 0.05 else 2)
    for z_f in (-1.20, -0.75, 0.65, 1.15, 1.48):
        p0 = _uv_px(*uv_fin(1.10, z_f), S)
        p1 = _uv_px(*uv_fin(4.55, z_f), S)
        sdraw.line([p0, p1], fill=88, width=2)

    # Engine Nacelle Circumferential Rings & Bolts (Zone D)
    for y_n in (2.15, 2.38, 2.70, 3.15, 3.46, 3.85, 4.02, 4.30):
        p0 = _uv_px(*uv_nacelle(0.0, y_n), S)
        p1 = _uv_px(*uv_nacelle(1.0, y_n), S)
        sdraw.line([p0, p1], fill=55, width=3)
        for k in range(20):
            bp = _uv_px(*uv_nacelle((k + 0.5) / 20.0, y_n + 0.06), S)
            sdraw.ellipse([bp[0] - 2, bp[1] - 2, bp[0] + 2, bp[1] + 2], fill=85)
    for k in range(6):
        p0 = _uv_px(*uv_nacelle(k / 6.0, 1.85), S)
        p1 = _uv_px(*uv_nacelle(k / 6.0, 4.40), S)
        sdraw.line([p0, p1], fill=85, width=2)

    # Canopy Frame Rivets & Panel Joints (Zone F1)
    for i in range(1, 8):
        p0 = _uv_px(0.02 + i * 0.028, 0.02, S)
        p1 = _uv_px(0.02 + i * 0.028, 0.22, S)
        sdraw.line([p0, p1], fill=90, width=2)

    # Paint chest life-support box buttons ONLY in sub-zone G3b (u: 0.84..0.90, v: 0.02..0.12)
    # and console switch bank buttons ONLY in sub-zone F2b (u: 0.26..0.48, v: 0.02..0.10)!
    alb_pil = Image.fromarray(np.clip(alb * 255.0, 0, 255).astype(np.uint8), mode="RGB")
    adraw = ImageDraw.Draw(alb_pil)

    bx0, by0, bx1, by1 = _rect_px(0.845, 0.028, 0.895, 0.112, S)
    adraw.rectangle([bx0, by0, bx1, by1], outline=(55, 58, 64), width=3)
    btn_cols = [(210, 46, 38), (52, 132, 224), (225, 178, 48), (185, 190, 198)]
    for idx_b, bcol in enumerate(btn_cols):
        r0 = by0 + 14 + idx_b * 34
        adraw.rectangle([bx0 + 10, r0, bx0 + 42, r0 + 22], fill=bcol, outline=(30, 32, 36), width=2)
        adraw.rectangle([bx0 + 50, r0, bx1 - 10, r0 + 22], fill=(72, 76, 84), outline=(30, 32, 36), width=2)

    for row in range(3):
        for col in range(8):
            sx, sy = _uv_px(0.275 + col * 0.026, 0.032 + row * 0.024, S)
            scol = [(165, 42, 36), (198, 146, 44), (48, 128, 152), (96, 102, 110)][(row + col) % 4]
            adraw.rectangle([sx - 6, sy - 4, sx + 6, sy + 4], fill=scol)

    alb = np.asarray(alb_pil, dtype=np.float32) / 255.0

    seam_soft = np.asarray(seam_img.filter(ImageFilter.GaussianBlur(radius=1.0)), dtype=np.float32) / 255.0
    seam_depth = 1.0 - seam_soft

    alb *= (1.0 - seam_depth[:, :, None] * 0.56)
    ao = np.clip(ao * (1.0 - seam_depth * 0.62), 0.25, 1.0)
    rgh = np.clip(rgh + seam_depth * 0.20, 0.16, 0.94)
    hmap = np.clip(hmap - seam_depth * 0.42, 0.0, 1.0)

    alb_u8 = np.clip(alb * 255.0, 0, 255).astype(np.uint8)
    nrm_u8 = _height_to_normal_u8(hmap, strength=3.6)
    orm_u8 = np.clip(np.stack([ao, rgh, met], axis=-1) * 255.0, 0, 255).astype(np.uint8)

    # -----------------------------------------------------------------------
    # 512x512 Tactical CRT Dashboard Emissive Texture (Vibrant Cyan + Amber!)
    # -----------------------------------------------------------------------
    ES = 512
    emi = Image.new("RGB", (ES, ES), (4, 8, 12))
    edraw = ImageDraw.Draw(emi)
    # Left screen: Cyan tactical radar scope + blips
    edraw.rounded_rectangle([14, 34, 166, 260], radius=12, fill=(4, 28, 40), outline=(48, 232, 255), width=4)
    cx1, cy1 = 90, 148
    for rr in (22, 44, 64):
        edraw.ellipse([cx1 - rr, cy1 - rr, cx1 + rr, cy1 + rr], outline=(28, 188, 224), width=2)
    edraw.line([(cx1 - 66, cy1), (cx1 + 66, cy1)], fill=(24, 158, 192), width=2)
    edraw.line([(cx1, cy1 - 66), (cx1, cy1 + 66)], fill=(24, 158, 192), width=2)
    edraw.line([(cx1, cy1), (cx1 + 44, cy1 - 48)], fill=(116, 252, 255), width=3)
    for bx, by, bc in [(cx1 - 28, cy1 - 24, (255, 96, 56)), (cx1 + 26, cy1 + 18, (255, 206, 56)), (cx1 - 14, cy1 + 32, (88, 252, 255))]:
        edraw.ellipse([bx - 5, by - 5, bx + 5, by + 5], fill=bc)

    # Center screen: Bright Amber targeting computer & wireframe pitch ladder
    edraw.rounded_rectangle([180, 28, 332, 264], radius=12, fill=(34, 20, 4), outline=(255, 180, 48), width=4)
    cx2, cy2 = 256, 146
    edraw.polygon([(cx2, cy2 - 44), (cx2 + 42, cy2 + 30), (cx2, cy2 + 12), (cx2 - 42, cy2 + 30)], outline=(255, 208, 76), width=3)
    for dy in (-56, -28, 28, 56):
        edraw.line([(cx2 - 52, cy2 + dy), (cx2 - 22, cy2 + dy)], fill=(255, 162, 42), width=2)
        edraw.line([(cx2 + 22, cy2 + dy), (cx2 + 52, cy2 + dy)], fill=(255, 162, 42), width=2)
    edraw.ellipse([cx2 - 16, cy2 - 16, cx2 + 16, cy2 + 16], outline=(255, 96, 48), width=3)

    # Right screen: Cyan/Amber twin engine & shield telemetry bars
    edraw.rounded_rectangle([346, 34, 498, 260], radius=12, fill=(5, 26, 38), outline=(48, 232, 255), width=4)
    bar_specs = [
        (364, 240, 390, 76, (56, 238, 255)),
        (400, 240, 426, 94, (56, 238, 255)),
        (436, 240, 462, 118, (255, 184, 48)),
        (472, 240, 488, 72, (112, 255, 152)),
    ]
    for x0, y1, x1, y0, col in bar_specs:
        for yy in range(y1, y0, -12):
            edraw.rectangle([x0, yy - 8, x1, yy], fill=col)

    # Lower illuminated console strips
    for i in range(14):
        lx = 24 + i * 34
        lcol = [(56, 236, 255), (255, 182, 48), (82, 248, 132), (255, 92, 56)][i % 4]
        edraw.rounded_rectangle([lx, 294, lx + 22, 336], radius=4, fill=lcol)
        edraw.rounded_rectangle([lx, 360, lx + 22, 412], radius=4, fill=(14, 72, 92), outline=lcol, width=2)
    for row in range(2):
        for i in range(10):
            lx = 28 + i * 46
            ly = 438 + row * 30
            lcol = (255, 188, 56) if (i + row) % 2 == 0 else (56, 234, 255)
            edraw.rectangle([lx, ly, lx + 32, ly + 16], fill=lcol)

    emi_blur = emi.filter(ImageFilter.GaussianBlur(radius=2.2))
    emi_arr = np.clip(
        np.asarray(emi, dtype=np.float32) * 0.94 + np.asarray(emi_blur, dtype=np.float32) * 0.48,
        0,
        255,
    ).astype(np.uint8)

    def _save_load(fname, arr, non_color=False, quality=90):
        path = os.path.join(TEX_TMP_DIR, fname)
        Image.fromarray(arr, mode="RGB").save(path, format="JPEG", quality=quality, subsampling=0)
        img = bpy.data.images.load(path, check_existing=False)
        img.name = fname
        if non_color:
            img.colorspace_settings.name = "Non-Color"
        img.pack()
        return img

    img_alb = _save_load("awing_albedo_2k.jpg", alb_u8, non_color=False, quality=90)
    img_nrm = _save_load("awing_normal_2k.jpg", nrm_u8, non_color=True, quality=90)
    img_orm = _save_load("awing_orm_2k.jpg", orm_u8, non_color=True, quality=90)
    img_emi = _save_load("awing_dash_emissive.jpg", emi_arr, non_color=False, quality=90)
    return img_alb, img_nrm, img_orm, img_emi


# ---------------------------------------------------------------------------
# Blender Material Builder (8 Distinct Clean Materials + glTF ORM Output)
# ---------------------------------------------------------------------------

def _get_or_create_gltf_ao_group():
    name = "glTF Material Output"
    ng = bpy.data.node_groups.get(name)
    if ng is None:
        ng = bpy.data.node_groups.new(name, "ShaderNodeTree")
        ng.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    return ng


def _build_atlas_material(name, img_alb, img_nrm, img_orm, normal_strength=0.95):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")

    ta = nt.nodes.new("ShaderNodeTexImage")
    ta.image = img_alb
    ta.location = (-520, 260)
    nt.links.new(ta.outputs["Color"], bsdf.inputs["Base Color"])

    to = nt.nodes.new("ShaderNodeTexImage")
    to.image = img_orm
    to.location = (-740, -10)
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-440, -10)
    nt.links.new(to.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    ao_node = nt.nodes.new("ShaderNodeGroup")
    ao_node.node_tree = _get_or_create_gltf_ao_group()
    ao_node.location = (-160, -180)
    nt.links.new(sep.outputs["Red"], ao_node.inputs["Occlusion"])

    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = img_nrm
    tn.location = (-740, -320)
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = normal_strength
    nm.location = (-400, -320)
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def create_materials(img_alb, img_nrm, img_orm, img_emi):
    mats = {}
    mats["awing_hull"] = _build_atlas_material("awing_hull", img_alb, img_nrm, img_orm, normal_strength=1.0)
    mats["awing_metal"] = _build_atlas_material("awing_metal", img_alb, img_nrm, img_orm, normal_strength=1.05)
    mats["awing_canopy_frame"] = _build_atlas_material("awing_canopy_frame", img_alb, img_nrm, img_orm, normal_strength=0.90)
    mats["awing_cockpit_int"] = _build_atlas_material("awing_cockpit_int", img_alb, img_nrm, img_orm, normal_strength=0.85)
    mats["awing_pilot"] = _build_atlas_material("awing_pilot", img_alb, img_nrm, img_orm, normal_strength=0.75)

    # Crystal-clear curved bubble canopy glass (glTF BLEND + Godot EXT_CANOPY_GLASS_SHADER hook!)
    mg = bpy.data.materials.new(name="awing_canopy_glass")
    mg.use_nodes = True
    bsdf_g = mg.node_tree.nodes.get("Principled BSDF")
    bsdf_g.inputs["Base Color"].default_value = (0.12, 0.24, 0.34, 1.0)
    bsdf_g.inputs["Metallic"].default_value = 0.15
    bsdf_g.inputs["Roughness"].default_value = 0.05
    bsdf_g.inputs["Alpha"].default_value = 0.34
    bsdf_g.inputs["Coat Weight"].default_value = 1.0
    bsdf_g.inputs["Coat Roughness"].default_value = 0.03
    if "Specular IOR Level" in bsdf_g.inputs:
        bsdf_g.inputs["Specular IOR Level"].default_value = 0.65
    if hasattr(mg, "blend_method"):
        mg.blend_method = "BLEND"
    if hasattr(mg, "surface_render_method"):
        mg.surface_render_method = "BLENDED"
    mats["awing_canopy_glass"] = mg

    # Glowing cyan/amber tactical CRT dash emissive
    me = bpy.data.materials.new(name="awing_dash_emissive")
    me.use_nodes = True
    nt_e = me.node_tree
    bsdf_e = nt_e.nodes.get("Principled BSDF")
    bsdf_e.inputs["Base Color"].default_value = (0.04, 0.06, 0.08, 1.0)
    bsdf_e.inputs["Metallic"].default_value = 0.10
    bsdf_e.inputs["Roughness"].default_value = 0.18
    te = nt_e.nodes.new("ShaderNodeTexImage")
    te.image = img_emi
    te.location = (-460, -120)
    nt_e.links.new(te.outputs["Color"], bsdf_e.inputs["Emission Color"])
    bsdf_e.inputs["Emission Strength"].default_value = 3.6
    mats["awing_dash_emissive"] = me

    # Glossy smoked dark blast visor on Rebel A-Wing helmet
    mv = bpy.data.materials.new(name="awing_visor")
    mv.use_nodes = True
    bsdf_v = mv.node_tree.nodes.get("Principled BSDF")
    bsdf_v.inputs["Base Color"].default_value = (0.04, 0.035, 0.025, 1.0)
    bsdf_v.inputs["Metallic"].default_value = 0.35
    bsdf_v.inputs["Roughness"].default_value = 0.06
    bsdf_v.inputs["Coat Weight"].default_value = 1.0
    bsdf_v.inputs["Coat Roughness"].default_value = 0.03
    mats["awing_visor"] = mv

    return mats


# ---------------------------------------------------------------------------
# BMesh Geometry Utility Helpers
# ---------------------------------------------------------------------------

def _new_bm_obj(name, mats_list):
    mesh = bpy.data.meshes.new(name)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    for m in mats_list:
        obj.data.materials.append(m)
    return obj


def _add_face_uv(bm, uv_layer, verts, uvs, mat_idx=0, smooth=True):
    try:
        f = bm.faces.new(verts)
    except ValueError:
        return None
    f.material_index = mat_idx
    f.smooth = smooth
    for loop, uv in zip(f.loops, uvs):
        loop[uv_layer].uv = uv
    return f


def _add_beveled_box(bm, uv_layer, center, size, rot_mat=None, bevel_w=0.015, segments=1, mat_idx=0, uv_fn=uv_titanium):
    """Add a cleanly chamfered/beveled box with automatic box-projected UVs (segments=1 keeps crisp bevels & lean tris!)."""
    sx, sy, sz = size
    cx, cy, cz = center
    m_loc = Matrix.Translation((cx, cy, cz))
    if rot_mat is not None:
        m_loc = m_loc @ rot_mat
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    for v in verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    edges = list({e for v in verts for e in v.link_edges})
    if bevel_w > 1e-4:
        bw = min(bevel_w, min(sx, sy, sz) * 0.24)
        res = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bw,
            offset_type="OFFSET",
            segments=segments,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        all_verts = [v for v in (set(verts) | set(res.get("verts", []))) if v.is_valid]
    else:
        all_verts = verts

    faces = list({f for v in all_verts for f in v.link_faces})
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            p = loop.vert.co
            if az >= ax and az >= ay:
                lx = (p.x / max(1e-4, sx)) + 0.5
                ly = (p.y / max(1e-4, sy)) + 0.5
            elif ax >= ay:
                lx = (p.y / max(1e-4, sy)) + 0.5
                ly = (p.z / max(1e-4, sz)) + 0.5
            else:
                lx = (p.x / max(1e-4, sx)) + 0.5
                ly = (p.z / max(1e-4, sz)) + 0.5
            loop[uv_layer].uv = uv_fn(lx, ly)
    bmesh.ops.transform(bm, matrix=m_loc, verts=all_verts)
    return all_verts


def _add_revolved_y(bm, uv_layer, cx, cz, profile_yr, segs=36, mat_idx=0, uv_mode="titanium", cap_ends=False, smooth=True, sharp_steps=True):
    """
    Create a revolved surface around an axis parallel to Y through (cx, *, cz).
    When sharp_steps=True, steep radial step faces get flat shading so machined steps never look pillowy!
    """
    rings = []
    y_min = min(p[0] for p in profile_yr)
    y_max = max(p[0] for p in profile_yr)
    y_span = max(1e-5, y_max - y_min)
    for y, r in profile_yr:
        ring = []
        for i in range(segs):
            ang = (2.0 * math.pi * i) / segs
            v = bm.verts.new((cx + math.cos(ang) * r, y, cz + math.sin(ang) * r))
            ring.append(v)
        rings.append((y, r, ring))

    for ri in range(len(rings) - 1):
        y0, rad0, r0 = rings[ri]
        y1, rad1, r1 = rings[ri + 1]
        dy = abs(y1 - y0)
        dr = abs(rad1 - rad0)
        face_smooth = smooth and (not sharp_steps or (dy >= dr * 0.85))
        ly0 = (y0 - y_min) / y_span
        ly1 = (y1 - y_min) / y_span
        for i in range(segs):
            j = (i + 1) % segs
            u0 = i / float(segs)
            u1 = (i + 1) / float(segs)
            if uv_mode == "nacelle":
                uv00, uv10 = uv_nacelle(u0, y0), uv_nacelle(u1, y0)
                uv11, uv01 = uv_nacelle(u1, y1), uv_nacelle(u0, y1)
            elif uv_mode == "gunmetal":
                uv00, uv10 = uv_gunmetal(u0, ly0), uv_gunmetal(u1, ly0)
                uv11, uv01 = uv_gunmetal(u1, ly1), uv_gunmetal(u0, ly1)
            elif uv_mode == "cannon_white":
                uv00, uv10 = uv_cannon_trim(u0, ly0 * 0.44), uv_cannon_trim(u1, ly0 * 0.44)
                uv11, uv01 = uv_cannon_trim(u1, ly1 * 0.44), uv_cannon_trim(u0, ly1 * 0.44)
            elif uv_mode == "cannon_red":
                uv00, uv10 = uv_cannon_trim(u0, 0.56 + ly0 * 0.42), uv_cannon_trim(u1, 0.56 + ly0 * 0.42)
                uv11, uv01 = uv_cannon_trim(u1, 0.56 + ly1 * 0.42), uv_cannon_trim(u0, 0.56 + ly1 * 0.42)
            else:
                uv00, uv10 = uv_titanium(u0, ly0), uv_titanium(u1, ly0)
                uv11, uv01 = uv_titanium(u1, ly1), uv_titanium(u0, ly1)
            _add_face_uv(bm, uv_layer, [r0[i], r1[i], r1[j], r0[j]], [uv00, uv01, uv11, uv10], mat_idx=mat_idx, smooth=face_smooth)

    if cap_ends and len(rings) >= 2:
        for end_idx, flip in [(0, True), (-1, False)]:
            y_e, _, ring = rings[end_idx]
            vc = bm.verts.new((cx, y_e, cz))
            for i in range(segs):
                j = (i + 1) % segs
                vs_tri = [vc, ring[j], ring[i]] if flip else [vc, ring[i], ring[j]]
                uv_c = uv_gunmetal(0.5, 0.5) if uv_mode == "gunmetal" else uv_titanium(0.5, 0.5)
                _add_face_uv(bm, uv_layer, vs_tri, [uv_c, uv_c, uv_c], mat_idx=mat_idx, smooth=False)
    return rings


def _add_tube_along_points(bm, uv_layer, pts, radii, segs=12, mat_idx=0, uv_fn=uv_titanium, closed_ends=True):
    if len(pts) < 2:
        return
    rings = []
    prev_n = None
    for idx, p in enumerate(pts):
        if idx == 0:
            t = (pts[1] - pts[0]).normalized()
        elif idx == len(pts) - 1:
            t = (pts[-1] - pts[-2]).normalized()
        else:
            t = (pts[idx + 1] - pts[idx - 1]).normalized()
        if t.length < 1e-6:
            t = Vector((0.0, 1.0, 0.0))
        if prev_n is None:
            ref = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.9 else Vector((1.0, 0.0, 0.0))
            n = (ref - t * ref.dot(t)).normalized()
        else:
            n = (prev_n - t * prev_n.dot(t))
            if n.length < 1e-6:
                ref = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.9 else Vector((1.0, 0.0, 0.0))
                n = (ref - t * ref.dot(t)).normalized()
            else:
                n.normalize()
        prev_n = n
        b = t.cross(n).normalized()
        r = radii[idx] if isinstance(radii, (list, tuple)) else radii
        ring = []
        for s in range(segs):
            ang = 2.0 * math.pi * s / segs
            pos = p + (n * math.cos(ang) + b * math.sin(ang)) * r
            ring.append(bm.verts.new(pos))
        rings.append(ring)

    n_rings = len(rings)
    for ri in range(n_rings - 1):
        ly0 = ri / float(n_rings - 1)
        ly1 = (ri + 1) / float(n_rings - 1)
        r0, r1 = rings[ri], rings[ri + 1]
        for s in range(segs):
            sn = (s + 1) % segs
            u0 = s / float(segs)
            u1 = (s + 1) / float(segs)
            _add_face_uv(
                bm, uv_layer, [r0[s], r0[sn], r1[sn], r1[s]],
                [uv_fn(u0, ly0), uv_fn(u1, ly0), uv_fn(u1, ly1), uv_fn(u0, ly1)],
                mat_idx=mat_idx, smooth=True,
            )

    if closed_ends:
        for end_i, flip in [(0, True), (-1, False)]:
            vc = bm.verts.new(pts[end_i])
            ring = rings[end_i]
            for s in range(segs):
                sn = (s + 1) % segs
                vs_tri = [vc, ring[sn], ring[s]] if flip else [vc, ring[s], ring[sn]]
                _add_face_uv(bm, uv_layer, vs_tri, [uv_fn(0.5, 0.5)] * 3, mat_idx=mat_idx, smooth=False)


def _add_uv_sphere(bm, uv_layer, center, radii, u_segs=20, v_segs=14, mat_idx=0, uv_fn=uv_pilot_helmet, rot_mat=None):
    rx, ry, rz = radii
    cx, cy, cz = center
    m_loc = Matrix.Translation((cx, cy, cz))
    if rot_mat is not None:
        m_loc = m_loc @ rot_mat
    grid = []
    for vi in range(v_segs + 1):
        phi = math.pi * vi / v_segs
        sp, cp = math.sin(phi), math.cos(phi)
        row = []
        for ui in range(u_segs):
            th = 2.0 * math.pi * ui / u_segs
            x = math.sin(th) * sp * rx
            y = -math.cos(th) * sp * ry
            z = cp * rz
            row.append(bm.verts.new(m_loc @ Vector((x, y, z))))
        grid.append(row)
    for vi in range(v_segs):
        ly0 = 1.0 - vi / float(v_segs)
        ly1 = 1.0 - (vi + 1) / float(v_segs)
        for ui in range(u_segs):
            un = (ui + 1) % u_segs
            lx0 = 0.5 + 0.5 * math.sin(2.0 * math.pi * ui / u_segs)
            lx1 = 0.5 + 0.5 * math.sin(2.0 * math.pi * (ui + 1) / u_segs)
            _add_face_uv(
                bm, uv_layer,
                [grid[vi][ui], grid[vi + 1][ui], grid[vi + 1][un], grid[vi][un]],
                [uv_fn(lx0, ly0), uv_fn(lx0, ly1), uv_fn(lx1, ly1), uv_fn(lx1, ly0)],
                mat_idx=mat_idx, smooth=True,
            )


# ---------------------------------------------------------------------------
# MODULE 1: Beveled Arrowhead Wedge Fuselage (Watertight + Exact Canopy Sill!)
# ---------------------------------------------------------------------------

def build_fuselage(bm, uv_layer, mat_idx_hull, mat_idx_metal):
    """
    Construct the ROTJ beveled arrowhead fuselage from Y=-4.80 to Y=+4.05.
    Features:
    - Crisp twin-pronged central nose notch (|X| <= 0.24 recessed to Y=-4.36) + dark sensor optics
    - Sleek recessed dark side cooling intake groove + deeply recessed dark louver slats
    - Integrated multi-layered stepped dorsal deck matching exact CANOPY_STATIONS sill
    - Raised crimson dorsal turtledeck fairing + conforming contoured dorsal armor rib
    - Sculpted aft flank cowls smoothly cradling twin cylindrical engine nacelles
    - Chin missile launcher bays, tricycle landing gear doors, ventral keel & auxiliary rear ports
    """
    fwd_ys = [-4.80, -4.58, -4.24, -3.98, -3.66, -3.36]
    canopy_ys = [s[0] for s in CANOPY_STATIONS]
    aft_ys = [1.62, 1.92, 2.22]
    all_ys = fwd_ys + canopy_ys + aft_ys

    def half_section_pts(y, side):
        W = hull_half_width(y)
        zt_ch, zb_ch = hull_chine_z(y)
        zb_ctr = hull_belly_z(y)

        in_canopy = (-3.04 <= y <= 1.34)
        if in_canopy:
            hw_c, z_sill, _ = sample_canopy(y)
            x0 = hw_c
            z0 = z_sill
        else:
            if y < -4.24:
                # Crisp ROTJ twin-pronged central sensor notch!
                notch_t = smoothstep(-4.24, -4.56, y)
                x0 = 0.275 * notch_t
            else:
                x0 = 0.0
            z0 = hull_top_center_z(y)

        # Raised crimson central coaming crown + crisp beveled step onto off-white wing deck
        coam_span = 0.14 if in_canopy else clamp(W * 0.30, 0.16, 0.36)
        x1 = min(W - 0.16, x0 + coam_span)
        z1 = z0 - (0.018 if in_canopy else 0.014)

        step_span = 0.18 if in_canopy else clamp(W * 0.18, 0.12, 0.26)
        x2 = min(W - 0.10, x1 + step_span)
        # Integrated crisp aerospace bevel step from crimson spine to white outer hull!
        z2 = z1 - (0.082 if y > -3.40 else 0.036)

        x3 = x2 + (W - 0.045 - x2) * 0.54
        z3 = z2 * 0.54 + zt_ch * 0.46 + 0.022

        x4 = W - 0.028
        z4 = zt_ch

        # Deep sleek recessed side cooling groove (Y = -4.38 .. -0.35) & flank gun-bay recess (Y = 0.25..2.05)
        trench_depth = 0.25 * smoothstep(-4.42, -4.08, y) * (1.0 - smoothstep(-0.55, -0.10, y))
        gun_bay_in = 0.20 * smoothstep(0.10, 0.55, y) * (1.0 - smoothstep(1.88, 2.22, y))
        recess = max(trench_depth, gun_bay_in)

        x5 = W - recess
        z5 = zt_ch - 0.034
        x6 = W - recess
        z6 = zb_ch + 0.034

        x7 = W - 0.028
        z7 = zb_ch

        x8 = W * 0.56
        z8 = zb_ch * 0.42 + zb_ctr * 0.58 - 0.018

        x9 = W * 0.25
        z9 = zb_ctr + 0.016

        x10 = 0.0 if y >= -4.24 else x0
        z10 = zb_ctr

        raw = [
            (x0, z0), (x1, z1), (x2, z2), (x3, z3), (x4, z4),
            (x5, z5), (x6, z6),
            (x7, z7), (x8, z8), (x9, z9), (x10, z10),
        ]
        return [Vector((side * rx, y, rz)) for (rx, rz) in raw]

    side_rings = {}
    for side in (1, -1):
        side_rings[side] = [[bm.verts.new(p) for p in half_section_pts(y, side)] for y in all_ys]

    for side in (1, -1):
        rings = side_rings[side]
        for yi in range(len(all_ys) - 1):
            y0, y1 = all_ys[yi], all_ys[yi + 1]
            r0, r1 = rings[yi], rings[yi + 1]
            for ki in range(10):
                fv = [r0[ki], r1[ki], r1[ki + 1], r0[ki + 1]] if side == 1 else [r0[ki + 1], r1[ki + 1], r1[ki], r0[ki]]
                is_trench = (ki in (4, 5, 6)) and ((-4.42 <= y0 <= -0.12) or (0.12 <= y0 <= 2.15))
                is_upper = (ki <= 4)
                is_smooth = (ki in (2, 3, 7, 8))

                if is_trench and ki == 5:
                    mat_i = mat_idx_metal
                    uvs = [uv_louvers((v.co.y + 4.5) / 4.5, (v.co.z + 0.45) / 0.85) for v in fv]
                    is_smooth = False
                elif is_trench and ki in (4, 6):
                    # Dark metallic bevel lip inside trench entrance!
                    mat_i = mat_idx_metal
                    uvs = [uv_gunmetal(0.5, 0.5)] * 4
                    is_smooth = False
                elif is_upper:
                    mat_i = mat_idx_hull
                    uvs = [uv_upper_hull(v.co.x, v.co.y) for v in fv]
                else:
                    mat_i = mat_idx_hull
                    uvs = [uv_lower_hull(v.co.x, v.co.y) for v in fv]
                _add_face_uv(bm, uv_layer, fv, uvs, mat_idx=mat_i, smooth=is_smooth)

    idx_notch_end = all_ys.index(-4.24)
    idx_can_start = all_ys.index(-3.04)
    idx_can_end = all_ys.index(1.34)
    r_pos, r_neg = side_rings[1], side_rings[-1]

    # Bridge forward canopy coaming apex cleanly (-3.36 -> -3.04)
    fv_nose_coam = [r_pos[idx_can_start - 1][0], r_pos[idx_can_start][0], r_neg[idx_can_start][0], r_neg[idx_can_start - 1][0]]
    _add_face_uv(bm, uv_layer, fv_nose_coam, [uv_upper_hull(v.co.x, v.co.y) for v in fv_nose_coam], mat_idx=mat_idx_hull, smooth=True)

    # Bridge rear canopy deck edge (+1.34 -> +1.62)
    fv_aft_coam = [r_neg[idx_can_end][0], r_pos[idx_can_end][0], r_pos[idx_can_end + 1][0], r_neg[idx_can_end + 1][0]]
    _add_face_uv(bm, uv_layer, fv_aft_coam, [uv_upper_hull(v.co.x, v.co.y) for v in fv_aft_coam], mat_idx=mat_idx_hull, smooth=False)

    # Cap blunt twin nose prongs at Y = -4.80 and dark recessed central nose notch walls (Y = -4.80 .. -4.38)
    for side in (1, -1):
        ring0 = side_rings[side][0]
        for a, b, c, d in [(0, 1, 9, 10), (1, 2, 8, 9), (2, 3, 7, 8), (3, 4, 6, 7)]:
            fv = [ring0[a], ring0[b], ring0[c], ring0[d]] if side == -1 else [ring0[d], ring0[c], ring0[b], ring0[a]]
            _add_face_uv(bm, uv_layer, fv, [uv_upper_hull(v.co.x, v.co.y) for v in fv], mat_idx=mat_idx_hull, smooth=False)
        for yi in range(idx_notch_end):
            ra, rb = side_rings[side][yi], side_rings[side][yi + 1]
            fv = [ra[0], ra[10], rb[10], rb[0]] if side == 1 else [rb[0], rb[10], ra[10], ra[0]]
            _add_face_uv(bm, uv_layer, fv, [uv_gunmetal(0.5, 0.5)] * 4, mat_idx=mat_idx_metal, smooth=False)

    # Close central nose notch rear bulkhead at Y = -4.38
    rn_p, rn_n = r_pos[idx_notch_end], r_neg[idx_notch_end]
    _add_face_uv(
        bm, uv_layer, [rn_p[0], rn_n[0], rn_n[10], rn_p[10]],
        [uv_louvers(0.1, 0.9), uv_louvers(0.9, 0.9), uv_louvers(0.9, 0.1), uv_louvers(0.1, 0.1)],
        mat_idx=mat_idx_metal, smooth=False,
    )

    # Close aft flank bulkhead at Y = +2.22 (clean chamfered dark bulkhead wrapping nacelles)
    for side in (1, -1):
        ra = side_rings[side][-1]
        for a, b, c, d in [(0, 1, 9, 10), (1, 2, 8, 9), (2, 3, 7, 8), (3, 4, 6, 7)]:
            fv = [ra[a], ra[b], ra[c], ra[d]] if side == 1 else [ra[d], ra[c], ra[b], ra[a]]
            _add_face_uv(bm, uv_layer, fv, [uv_gunmetal(0.5, 0.5)] * 4, mat_idx=mat_idx_metal, smooth=False)

    # -----------------------------------------------------------------------
    # Central Inter-Engine Rear Hull Core (Y = +1.95 .. +4.05, |X| <= 0.94)
    # -----------------------------------------------------------------------
    core_ys = [1.95, 2.50, 3.10, 3.65, 4.05]
    core_rings = []
    for y in core_ys:
        w = 0.94 - 0.06 * smoothstep(2.0, 4.05, y)
        zt = hull_top_center_z(y)
        zb = hull_belly_z(y)
        pts = [
            Vector((0.0, y, zt)),
            Vector((w * 0.72, y, zt - 0.03)),
            Vector((w, y, zt - 0.15)),
            Vector((w, y, zb + 0.15)),
            Vector((w * 0.72, y, zb + 0.03)),
            Vector((0.0, y, zb)),
            Vector((-w * 0.72, y, zb + 0.03)),
            Vector((-w, y, zb + 0.15)),
            Vector((-w, y, zt - 0.15)),
            Vector((-w * 0.72, y, zt - 0.03)),
        ]
        core_rings.append([bm.verts.new(p) for p in pts])

    n_cp = len(core_rings[0])
    for yi in range(len(core_ys) - 1):
        r0, r1 = core_rings[yi], core_rings[yi + 1]
        for k in range(n_cp):
            kn = (k + 1) % n_cp
            fv = [r0[k], r1[k], r1[kn], r0[kn]]
            is_top = k in (0, 1, 8, 9)
            uvs = [uv_upper_hull(v.co.x, v.co.y) if is_top else uv_lower_hull(v.co.x, v.co.y) for v in fv]
            _add_face_uv(bm, uv_layer, fv, uvs, mat_idx=mat_idx_hull, smooth=False)

    r_rear = core_rings[-1]
    vc_rear = bm.verts.new((0.0, 4.05, -0.08))
    for k in range(n_cp):
        kn = (k + 1) % n_cp
        fv = [vc_rear, r_rear[k], r_rear[kn]]
        _add_face_uv(bm, uv_layer, fv, [uv_upper_hull(v.co.x, 4.00) for v in fv], mat_idx=mat_idx_hull, smooth=False)

    # -----------------------------------------------------------------------
    # Raised Crimson Dorsal Turtledeck Spine Fairing (Y = +1.34 .. +4.02)
    # -----------------------------------------------------------------------
    spine_ys = [1.34, 1.65, 2.05, 2.50, 2.95, 3.40, 3.74, 3.92, 4.02]
    arch_segs = 20
    spine_rings = []
    for y in spine_ys:
        hw, zs, zt = dorsal_spine_profile(y)
        h = max(0.06, zt - zs)
        ring = []
        for i in range(arch_segs + 1):
            th = math.pi * i / arch_segs
            ct, st = math.cos(th), math.sin(th)
            sx = 1.0 if ct >= 0.0 else -1.0
            x = sx * (abs(ct) ** 0.90) * hw
            z = zs + (st ** 0.88) * h
            ring.append(bm.verts.new((x, y, z)))
        spine_rings.append(ring)

    for yi in range(len(spine_ys) - 1):
        r0, r1 = spine_rings[yi], spine_rings[yi + 1]
        for i in range(arch_segs):
            fv = [r0[i], r0[i + 1], r1[i + 1], r1[i]]
            _add_face_uv(bm, uv_layer, fv, [uv_upper_hull(v.co.x, v.co.y) for v in fv], mat_idx=mat_idx_hull, smooth=True)

    # Close aft dorsal spine louvered vent face (Y = +4.02)
    r_sp_end = spine_rings[-1]
    vc_sp = bm.verts.new((0.0, 4.02, 0.58))
    for i in range(arch_segs):
        fv = [vc_sp, r_sp_end[i + 1], r_sp_end[i]]
        uvs = [uv_louvers(0.5 + v.co.x, (v.co.z - 0.45) / 0.55) for v in fv]
        _add_face_uv(bm, uv_layer, fv, uvs, mat_idx=mat_idx_metal, smooth=False)

    # Conforming curved dorsal spine armor ridge (hugs exact turtledeck curvature, ZERO poking corners!)
    rib_ys = [1.85, 2.20, 2.65, 3.10, 3.40]
    rib_rings = []
    for y in rib_ys:
        hw, zs, zt = dorsal_spine_profile(y)
        h = max(0.06, zt - zs)
        lift = 0.024 * math.sin(math.pi * clamp((y - 1.85) / (3.40 - 1.85), 0.0, 1.0))
        ring = []
        for ai in range(7):
            th = math.radians(66.0 + 48.0 * (ai / 6.0))
            ct, st = math.cos(th), math.sin(th)
            sx = 1.0 if ct >= 0.0 else -1.0
            x = sx * (abs(ct) ** 0.90) * (hw + lift)
            z = zs + (st ** 0.88) * (h + lift)
            ring.append(bm.verts.new((x, y, z)))
        rib_rings.append(ring)
    for yi in range(len(rib_ys) - 1):
        r0, r1 = rib_rings[yi], rib_rings[yi + 1]
        for ai in range(6):
            fv = [r0[ai], r0[ai + 1], r1[ai + 1], r1[ai]]
            _add_face_uv(bm, uv_layer, fv, [uv_upper_hull(v.co.x, v.co.y) for v in fv], mat_idx=mat_idx_hull, smooth=True)

    # Dorsal spine titanium coolant pipes flanking the turtledeck base
    for side in (1, -1):
        pipe_pts = [
            Vector((side * 0.49, 1.48, 0.69)),
            Vector((side * 0.47, 2.35, 0.64)),
            Vector((side * 0.44, 3.25, 0.59)),
            Vector((side * 0.41, 3.92, 0.55)),
        ]
        _add_tube_along_points(bm, uv_layer, pipe_pts, 0.028, segs=10, mat_idx=mat_idx_metal, uv_fn=uv_titanium)

    # -----------------------------------------------------------------------
    # Forward Central Nose Sensor Optic Cluster (Recessed cleanly inside twin-prong notch!)
    # -----------------------------------------------------------------------
    _add_beveled_box(bm, uv_layer, (0.0, -4.34, -0.055), (0.48, 0.16, 0.115), bevel_w=0.012, mat_idx=mat_idx_metal, uv_fn=uv_gunmetal)
    # Sleek central vertical sensor divider fin recessed neatly inside the notch
    _add_beveled_box(bm, uv_layer, (0.0, -4.46, -0.050), (0.036, 0.20, 0.095), bevel_w=0.006, mat_idx=mat_idx_metal, uv_fn=uv_titanium)
    # Twin recessed targeting optics + titanium bezels
    for side in (1, -1):
        _add_revolved_y(
            bm, uv_layer, side * 0.135, -0.055,
            [(-4.54, 0.032), (-4.52, 0.044), (-4.42, 0.046), (-4.30, 0.044)],
            segs=16, mat_idx=mat_idx_metal, uv_mode="titanium", cap_ends=True, smooth=True,
        )

    # -----------------------------------------------------------------------
    # Sleek Deeply Recessed Dark Side Cooling Intake Louvers (NO silver comb teeth!)
    # -----------------------------------------------------------------------
    for side in (1, -1):
        for k in range(14):
            y_l = -4.02 + k * 0.255
            # Tucked 0.20m DEEP inside the recessed shadow groove & dark oiled gunmetal!
            w_l = hull_half_width(y_l) - 0.195
            zt_c, zb_c = hull_chine_z(y_l)
            zc_l = 0.5 * (zt_c + zb_c)
            h_l = max(0.06, (zt_c - zb_c) - 0.09)
            rot_l = Matrix.Rotation(side * math.radians(38.0), 4, "Z")
            _add_beveled_box(
                bm, uv_layer, (side * w_l, y_l, zc_l), (0.09, 0.018, h_l * 0.80),
                rot_mat=rot_l, bevel_w=0.002, mat_idx=mat_idx_metal, uv_fn=uv_gunmetal,
            )

    # Flush recessed dorsal cooling vents aft of wing shoulders (NO floating/poking plates!)
    for side in (1, -1):
        _add_beveled_box(
            bm, uv_layer, (side * 1.16, 1.56, 0.455), (0.28, 0.52, 0.042),
            rot_mat=Matrix.Rotation(side * math.radians(-10.0), 4, "Y"),
            bevel_w=0.008, mat_idx=mat_idx_metal, uv_fn=uv_louvers,
        )

    # -----------------------------------------------------------------------
    # Underside Belly Detail: Chin Missile Bays, Keel Strake & Landing Gear Doors
    # -----------------------------------------------------------------------
    for side in (1, -1):
        rot_m = Matrix.Rotation(math.radians(-7.5), 4, "X")
        _add_beveled_box(
            bm, uv_layer, (side * 0.50, -3.86, -0.41), (0.27, 0.96, 0.12),
            rot_mat=rot_m, bevel_w=0.015, mat_idx=mat_idx_hull,
            uv_fn=lambda u, v, s=side: uv_lower_hull(s * (0.35 + u * 0.30), -4.35 + v * 0.98),
        )
        _add_revolved_y(
            bm, uv_layer, side * 0.50, -0.40,
            [(-4.40, 0.052), (-4.40, 0.078), (-4.18, 0.084), (-3.85, 0.078)],
            segs=24, mat_idx=mat_idx_metal, uv_mode="gunmetal", cap_ends=True, smooth=True,
        )
        # Recessed aft main landing-gear bay doors
        _add_beveled_box(
            bm, uv_layer, (side * 0.98, 1.48, -0.705), (0.50, 1.18, 0.032),
            bevel_w=0.008, mat_idx=mat_idx_hull,
            uv_fn=lambda u, v, s=side: uv_lower_hull(s * (0.72 + u * 0.50), 0.90 + v * 1.18),
        )
    # Nose-gear bay doors + keel ridge + ventral radiator bay
    _add_beveled_box(
        bm, uv_layer, (0.0, -2.20, -0.655), (0.52, 1.08, 0.032),
        bevel_w=0.008, mat_idx=mat_idx_hull,
        uv_fn=lambda u, v: uv_lower_hull(-0.26 + u * 0.52, -2.74 + v * 1.08),
    )
    _add_beveled_box(
        bm, uv_layer, (0.0, 0.20, -0.755), (0.14, 3.20, 0.044),
        bevel_w=0.010, mat_idx=mat_idx_hull,
        uv_fn=lambda u, v: uv_lower_hull(-0.08 + u * 0.16, -1.40 + v * 3.20),
    )
    _add_beveled_box(
        bm, uv_layer, (0.0, 3.12, -0.705), (0.86, 1.32, 0.062),
        bevel_w=0.012, mat_idx=mat_idx_metal, uv_fn=uv_louvers,
    )

    # -----------------------------------------------------------------------
    # Rear Inter-Engine Auxiliary Maneuvering Thruster Housings (Matches icon.png!)
    # -----------------------------------------------------------------------
    _add_beveled_box(
        bm, uv_layer, (0.0, 4.10, 0.08), (0.98, 0.28, 0.36),
        bevel_w=0.065, segments=1, mat_idx=mat_idx_hull,
        uv_fn=lambda u, v: uv_upper_hull(-0.48 + u * 0.96, 3.92 + v * 0.12),
    )
    _add_beveled_box(
        bm, uv_layer, (0.0, 4.20, 0.08), (0.82, 0.12, 0.24),
        bevel_w=0.035, segments=1, mat_idx=mat_idx_metal, uv_fn=uv_gunmetal,
    )
    for side in (1, -1):
        _add_revolved_y(
            bm, uv_layer, side * 0.24, 0.08,
            [(4.05, 0.135), (4.26, 0.125), (4.30, 0.112), (4.30, 0.082), (4.10, 0.072)],
            segs=20, mat_idx=mat_idx_metal, uv_mode="gunmetal", cap_ends=True, smooth=True,
        )
    _add_beveled_box(
        bm, uv_layer, (0.0, 4.08, -0.36), (0.94, 0.24, 0.32),
        bevel_w=0.055, segments=1, mat_idx=mat_idx_hull,
        uv_fn=lambda u, v: uv_lower_hull(-0.46 + u * 0.92, 3.92 + v * 0.12),
    )
    _add_beveled_box(
        bm, uv_layer, (0.0, 4.16, -0.36), (0.78, 0.10, 0.22),
        bevel_w=0.028, mat_idx=mat_idx_metal, uv_fn=uv_louvers,
    )
    for side in (1, -1):
        _add_revolved_y(
            bm, uv_layer, side * 0.22, -0.36,
            [(4.05, 0.105), (4.22, 0.098), (4.24, 0.086), (4.24, 0.062), (4.08, 0.054)],
            segs=20, mat_idx=mat_idx_metal, uv_mode="titanium", cap_ends=True, smooth=True,
        )


# ---------------------------------------------------------------------------
# MODULE 2: Watertight Cockpit Tub, Consoles, Glowing CRT Dash & Ejection Seat
# ---------------------------------------------------------------------------

def build_cockpit_interior(bm, uv_layer, mat_idx_int, mat_idx_dash, mat_idx_metal):
    """Build 100% watertight cockpit tub sealed directly to CANOPY_STATIONS sill + full glowing CRT dash."""
    n_st = len(CANOPY_STATIONS)
    rim_outer_p, rim_outer_n = [], []
    wall_mid_p, wall_mid_n = [], []
    floor_p, floor_n = [], []

    for y, hw, zs, _ in CANOPY_STATIONS:
        hw_out = hw + 0.015
        hw_in = max(0.08, hw - 0.075)
        hw_fl = max(0.06, hw - 0.165)
        z_fl = -0.14 if y > -1.80 else (-0.14 + 0.44 * smoothstep(-1.80, -3.04, y))
        z_mid = zs - 0.26 * (1.0 - 0.55 * smoothstep(-2.20, -3.04, y))

        rim_outer_p.append(bm.verts.new((hw_out, y, zs - 0.004)))
        rim_outer_n.append(bm.verts.new((-hw_out, y, zs - 0.004)))
        wall_mid_p.append(bm.verts.new((hw_in, y, z_mid)))
        wall_mid_n.append(bm.verts.new((-hw_in, y, z_mid)))
        floor_p.append(bm.verts.new((hw_fl, y, z_fl)))
        floor_n.append(bm.verts.new((-hw_fl, y, z_fl)))

    for i in range(n_st - 1):
        t0, t1 = i / float(n_st - 1), (i + 1) / float(n_st - 1)
        _add_face_uv(
            bm, uv_layer, [rim_outer_p[i], wall_mid_p[i], wall_mid_p[i + 1], rim_outer_p[i + 1]],
            [uv_cockpit_clean(0.1, t0), uv_cockpit_clean(0.4, t0), uv_cockpit_clean(0.4, t1), uv_cockpit_clean(0.1, t1)],
            mat_idx=mat_idx_int, smooth=False,
        )
        _add_face_uv(
            bm, uv_layer, [wall_mid_p[i], floor_p[i], floor_p[i + 1], wall_mid_p[i + 1]],
            [uv_cockpit_clean(0.4, t0), uv_cockpit_clean(0.7, t0), uv_cockpit_clean(0.7, t1), uv_cockpit_clean(0.4, t1)],
            mat_idx=mat_idx_int, smooth=False,
        )
        _add_face_uv(
            bm, uv_layer, [rim_outer_n[i + 1], wall_mid_n[i + 1], wall_mid_n[i], rim_outer_n[i]],
            [uv_cockpit_clean(0.1, t1), uv_cockpit_clean(0.4, t1), uv_cockpit_clean(0.4, t0), uv_cockpit_clean(0.1, t0)],
            mat_idx=mat_idx_int, smooth=False,
        )
        _add_face_uv(
            bm, uv_layer, [wall_mid_n[i + 1], floor_n[i + 1], floor_n[i], wall_mid_n[i]],
            [uv_cockpit_clean(0.4, t1), uv_cockpit_clean(0.7, t1), uv_cockpit_clean(0.7, t0), uv_cockpit_clean(0.4, t0)],
            mat_idx=mat_idx_int, smooth=False,
        )
        _add_face_uv(
            bm, uv_layer, [floor_p[i], floor_n[i], floor_n[i + 1], floor_p[i + 1]],
            [uv_cockpit_clean(0.2, t0), uv_cockpit_clean(0.8, t0), uv_cockpit_clean(0.8, t1), uv_cockpit_clean(0.2, t1)],
            mat_idx=mat_idx_int, smooth=False,
        )

    _add_face_uv(
        bm, uv_layer, [rim_outer_n[0], floor_n[0], floor_p[0], rim_outer_p[0]],
        [uv_cockpit_clean(0.1, 0.9), uv_cockpit_clean(0.1, 0.1), uv_cockpit_clean(0.9, 0.1), uv_cockpit_clean(0.9, 0.9)],
        mat_idx=mat_idx_int, smooth=False,
    )
    _add_face_uv(
        bm, uv_layer, [rim_outer_p[-1], floor_p[-1], floor_n[-1], rim_outer_n[-1]],
        [uv_cockpit_clean(0.1, 0.9), uv_cockpit_clean(0.1, 0.1), uv_cockpit_clean(0.9, 0.1), uv_cockpit_clean(0.9, 0.9)],
        mat_idx=mat_idx_int, smooth=False,
    )

    # Angled Left & Right Side Consoles (clean dark housing + dedicated switch banks & glowing status strips!)
    for side in (1, -1):
        rot_sc = Matrix.Rotation(side * math.radians(24.0), 4, "Y")
        _add_beveled_box(
            bm, uv_layer, (side * 0.41, -0.35, 0.44), (0.20, 1.52, 0.24),
            rot_mat=rot_sc, bevel_w=0.015, mat_idx=mat_idx_int, uv_fn=uv_cockpit_clean,
        )
        for k in range(4):
            yk = -0.82 + k * 0.34
            _add_beveled_box(
                bm, uv_layer, (side * 0.37, yk, 0.565), (0.12, 0.22, 0.032),
                rot_mat=rot_sc, bevel_w=0.005, mat_idx=mat_idx_int, uv_fn=uv_cockpit_switches,
            )
            _add_beveled_box(
                bm, uv_layer, (side * 0.35, yk, 0.585), (0.075, 0.14, 0.008),
                rot_mat=rot_sc, bevel_w=0.001, mat_idx=mat_idx_dash,
                uv_fn=lambda u, v: (0.06 + u * 0.88, 0.04 + v * 0.18),
            )

    # Port-side Throttle Quadrant & Lever (-X)
    _add_beveled_box(bm, uv_layer, (-0.33, -0.50, 0.57), (0.07, 0.22, 0.06), bevel_w=0.008, mat_idx=mat_idx_metal, uv_fn=uv_gunmetal)
    _add_beveled_box(
        bm, uv_layer, (-0.33, -0.48, 0.65), (0.025, 0.035, 0.14),
        rot_mat=Matrix.Rotation(math.radians(-18.0), 4, "X"), bevel_w=0.004, mat_idx=mat_idx_metal, uv_fn=uv_titanium,
    )
    _add_beveled_box(bm, uv_layer, (-0.33, -0.50, 0.72), (0.09, 0.045, 0.035), bevel_w=0.008, mat_idx=mat_idx_int, uv_fn=uv_cockpit_clean)

    # Sculpted Matte Dark Glare-Shield Hood (CLEAN dark matte texture, zero switch dots!)
    _add_beveled_box(
        bm, uv_layer, (0.0, -1.42, 0.72), (0.86, 0.86, 0.20),
        rot_mat=Matrix.Rotation(math.radians(11.0), 4, "X"), bevel_w=0.042, segments=1, mat_idx=mat_idx_int, uv_fn=uv_cockpit_clean,
    )
    # Forward nose avionics bay cover under sloped windshield (clean dark matte + central recessed louver vent!)
    _add_beveled_box(
        bm, uv_layer, (0.0, -2.24, 0.57), (0.72, 1.06, 0.14),
        rot_mat=Matrix.Rotation(math.radians(11.0), 4, "X"), bevel_w=0.022, mat_idx=mat_idx_int, uv_fn=uv_cockpit_clean,
    )
    _add_beveled_box(
        bm, uv_layer, (0.0, -2.08, 0.68), (0.34, 0.42, 0.026),
        rot_mat=Matrix.Rotation(math.radians(11.0), 4, "X"), bevel_w=0.006, mat_idx=mat_idx_metal, uv_fn=uv_louvers,
    )

    # Glowing Triple Cyan & Amber Tactical CRT Dashboard Panel (tilted +26 deg UPWARD toward pilot & camera!)
    dash_rot = Matrix.Rotation(math.radians(26.0), 4, "X")
    _add_beveled_box(
        bm, uv_layer, (0.0, -0.92, 0.68), (0.78, 0.08, 0.30),
        rot_mat=dash_rot, bevel_w=0.014, mat_idx=mat_idx_int, uv_fn=uv_cockpit_clean,
    )
    scr_w, scr_h = 0.72, 0.25
    scr_center = Vector((0.0, -0.865, 0.705))
    c_bl = scr_center + dash_rot @ Vector((-scr_w * 0.5, 0.0, -scr_h * 0.5))
    c_br = scr_center + dash_rot @ Vector((scr_w * 0.5, 0.0, -scr_h * 0.5))
    c_tr = scr_center + dash_rot @ Vector((scr_w * 0.5, 0.0, scr_h * 0.5))
    c_tl = scr_center + dash_rot @ Vector((-scr_w * 0.5, 0.0, scr_h * 0.5))
    v_scr = [bm.verts.new(p) for p in (c_bl, c_br, c_tr, c_tl)]
    _add_face_uv(
        bm, uv_layer, v_scr,
        [(0.02, 0.48), (0.98, 0.48), (0.98, 0.96), (0.02, 0.96)],
        mat_idx=mat_idx_dash, smooth=False,
    )

    # Raised Upper Tactical Targeting Scope / HUD Combiner Housing atop Glare-Shield (tilted +20 deg upward!)
    _add_beveled_box(bm, uv_layer, (0.0, -1.04, 0.87), (0.28, 0.16, 0.085), bevel_w=0.014, mat_idx=mat_idx_metal, uv_fn=uv_gunmetal)
    hud_rot = Matrix.Rotation(math.radians(20.0), 4, "X")
    hc = Vector((0.0, -0.950, 0.878))
    hw_h, hh_h = 0.22, 0.068
    v_hud = [
        bm.verts.new(hc + hud_rot @ Vector((-hw_h * 0.5, 0.0, -hh_h * 0.5))),
        bm.verts.new(hc + hud_rot @ Vector((hw_h * 0.5, 0.0, -hh_h * 0.5))),
        bm.verts.new(hc + hud_rot @ Vector((hw_h * 0.5, 0.0, hh_h * 0.5))),
        bm.verts.new(hc + hud_rot @ Vector((-hw_h * 0.5, 0.0, hh_h * 0.5))),
    ]
    _add_face_uv(bm, uv_layer, v_hud, [(0.35, 0.50), (0.65, 0.50), (0.65, 0.94), (0.35, 0.94)], mat_idx=mat_idx_dash, smooth=False)

    # Central Control Yoke Column & Twin Flight Handles
    _add_tube_along_points(
        bm, uv_layer,
        [Vector((0.0, -0.58, -0.10)), Vector((0.0, -0.52, 0.34)), Vector((0.0, -0.46, 0.54))],
        0.032, segs=12, mat_idx=mat_idx_metal, uv_fn=uv_gunmetal,
    )
    _add_beveled_box(bm, uv_layer, (0.0, -0.46, 0.56), (0.30, 0.05, 0.05), bevel_w=0.010, mat_idx=mat_idx_metal, uv_fn=uv_gunmetal)
    for side in (1, -1):
        _add_beveled_box(bm, uv_layer, (side * 0.14, -0.45, 0.62), (0.042, 0.048, 0.14), bevel_w=0.010, mat_idx=mat_idx_int, uv_fn=uv_cockpit_clean)

    # Ribbed Armored Ejection Seat + Clean Dark Padded Headrest (NO switch dots!)
    seat_tilt = Matrix.Rotation(math.radians(-14.0), 4, "X")
    _add_beveled_box(bm, uv_layer, (0.0, 0.06, 0.18), (0.48, 0.52, 0.10), bevel_w=0.022, mat_idx=mat_idx_int, uv_fn=uv_cockpit_clean)
    _add_beveled_box(
        bm, uv_layer, (0.0, 0.38, 0.68), (0.50, 0.12, 0.86),
        rot_mat=seat_tilt, bevel_w=0.026, mat_idx=mat_idx_metal, uv_fn=uv_gunmetal,
    )
    for k in range(5):
        zk = 0.36 + k * 0.13
        yk = 0.25 + k * 0.032
        _add_beveled_box(
            bm, uv_layer, (0.0, yk, zk), (0.40, 0.075, 0.10),
            rot_mat=seat_tilt, bevel_w=0.016, mat_idx=mat_idx_int, uv_fn=uv_cockpit_clean,
        )
    for side in (1, -1):
        _add_beveled_box(
            bm, uv_layer, (side * 0.27, 0.30, 0.60), (0.065, 0.24, 0.62),
            rot_mat=seat_tilt, bevel_w=0.014, mat_idx=mat_idx_int, uv_fn=uv_cockpit_clean,
        )
    _add_beveled_box(
        bm, uv_layer, (0.0, 0.48, 1.12), (0.30, 0.13, 0.22),
        rot_mat=seat_tilt, bevel_w=0.026, segments=1, mat_idx=mat_idx_int, uv_fn=uv_cockpit_clean,
    )
    for side in (1, -1):
        _add_beveled_box(
            bm, uv_layer, (side * 0.15, 0.44, 1.14), (0.055, 0.13, 0.18),
            rot_mat=seat_tilt, bevel_w=0.014, mat_idx=mat_idx_metal, uv_fn=uv_titanium,
        )

    # Rear Avionics Equipment Bay behind seat (visible through rear bubble canopy!)
    _add_beveled_box(bm, uv_layer, (0.0, 0.90, 0.72), (0.72, 0.56, 0.42), bevel_w=0.022, mat_idx=mat_idx_metal, uv_fn=uv_gunmetal)
    for side in (1, -1):
        _add_revolved_y(
            bm, uv_layer, side * 0.24, 0.96,
            [(0.64, 0.075), (1.18, 0.075)], segs=16, mat_idx=mat_idx_metal, uv_mode="titanium", cap_ends=True, smooth=True,
        )


# ---------------------------------------------------------------------------
# MODULE 3: Seated Rebel A-Wing Pilot (ROTJ Green Leader / Arvel Crynyd)
# ---------------------------------------------------------------------------

def build_rebel_pilot(bm, uv_layer, mat_idx_pilot, mat_idx_visor, mat_idx_metal):
    """
    Build a sculpted seated ROTJ Rebel A-Wing pilot centered at Y_bl ~ +0.02:
    olive-green flight suit, white chest life-support box + ribbed hoses,
    clean white/crimson open-face A-Wing helmet with clean white earcups/cheek guards,
    and glossy dark smoked blast visor.
    """
    tilt_torso = Matrix.Rotation(math.radians(-12.0), 4, "X")

    # Torso & shoulders (olive-green flight suit)
    _add_uv_sphere(bm, uv_layer, (0.0, 0.08, 0.62), (0.22, 0.15, 0.26), u_segs=20, v_segs=14, mat_idx=mat_idx_pilot, uv_fn=uv_pilot_suit, rot_mat=tilt_torso)
    for side in (1, -1):
        _add_uv_sphere(bm, uv_layer, (side * 0.215, 0.07, 0.79), (0.105, 0.105, 0.095), u_segs=16, v_segs=10, mat_idx=mat_idx_pilot, uv_fn=uv_pilot_suit)
    _add_uv_sphere(bm, uv_layer, (0.0, 0.04, 0.87), (0.112, 0.112, 0.052), u_segs=16, v_segs=8, mat_idx=mat_idx_pilot, uv_fn=uv_pilot_suit)

    # Seated thighs & knees
    for side in (1, -1):
        thigh_pts = [
            Vector((side * 0.12, 0.06, 0.30)),
            Vector((side * 0.13, -0.20, 0.30)),
            Vector((side * 0.14, -0.44, 0.22)),
            Vector((side * 0.14, -0.58, 0.04)),
        ]
        _add_tube_along_points(bm, uv_layer, thigh_pts, [0.095, 0.088, 0.075, 0.065], segs=12, mat_idx=mat_idx_pilot, uv_fn=uv_pilot_suit)

    # Smooth naturally bent arms reaching to control yoke & port throttle + black flight gloves
    arm_r = [
        Vector((0.22, 0.06, 0.77)),
        Vector((0.25, 0.00, 0.64)),
        Vector((0.23, -0.10, 0.56)),
        Vector((0.18, -0.28, 0.57)),
        Vector((0.14, -0.43, 0.60)),
    ]
    arm_l = [
        Vector((-0.22, 0.06, 0.77)),
        Vector((-0.26, 0.00, 0.65)),
        Vector((-0.28, -0.12, 0.58)),
        Vector((-0.30, -0.32, 0.63)),
        Vector((-0.32, -0.48, 0.70)),
    ]
    _add_tube_along_points(bm, uv_layer, arm_r, [0.074, 0.066, 0.060, 0.052, 0.044], segs=12, mat_idx=mat_idx_pilot, uv_fn=uv_pilot_suit)
    _add_tube_along_points(bm, uv_layer, arm_l, [0.074, 0.066, 0.060, 0.052, 0.044], segs=12, mat_idx=mat_idx_pilot, uv_fn=uv_pilot_suit)
    _add_uv_sphere(bm, uv_layer, (0.14, -0.45, 0.61), (0.045, 0.055, 0.048), u_segs=12, v_segs=8, mat_idx=mat_idx_pilot, uv_fn=uv_pilot_glove)
    _add_uv_sphere(bm, uv_layer, (-0.33, -0.50, 0.72), (0.048, 0.052, 0.045), u_segs=12, v_segs=8, mat_idx=mat_idx_pilot, uv_fn=uv_pilot_glove)

    # White Chest Life-Support Box (switch face in G3b!) + Clean White Harness Straps (G3a!) + Black Hoses
    _add_beveled_box(
        bm, uv_layer, (0.0, -0.08, 0.65), (0.18, 0.065, 0.165),
        rot_mat=tilt_torso, bevel_w=0.012, mat_idx=mat_idx_pilot, uv_fn=uv_pilot_chestbox,
    )
    for side in (1, -1):
        strap_pts = [
            Vector((side * 0.11, -0.04, 0.74)),
            Vector((side * 0.13, 0.02, 0.85)),
            Vector((side * 0.12, 0.14, 0.84)),
        ]
        _add_tube_along_points(bm, uv_layer, strap_pts, 0.022, segs=8, mat_idx=mat_idx_pilot, uv_fn=uv_pilot_white_gear)
        hose_pts = [
            Vector((side * 0.055, -0.10, 0.57)),
            Vector((side * 0.095, -0.14, 0.49)),
            Vector((side * 0.145, -0.08, 0.42)),
            Vector((side * 0.185, 0.02, 0.38)),
        ]
        _add_tube_along_points(bm, uv_layer, hose_pts, 0.018, segs=10, mat_idx=mat_idx_pilot, uv_fn=uv_pilot_glove)

    # Neck & Lower Face under Open-Face Rebel Helmet
    _add_uv_sphere(bm, uv_layer, (0.0, 0.02, 0.94), (0.066, 0.066, 0.070), u_segs=16, v_segs=10, mat_idx=mat_idx_pilot, uv_fn=uv_pilot_skin)
    _add_uv_sphere(bm, uv_layer, (0.0, -0.01, 1.035), (0.096, 0.110, 0.116), u_segs=20, v_segs=14, mat_idx=mat_idx_pilot, uv_fn=uv_pilot_skin)

    # Iconic ROTJ Open-Face White/Crimson Rebel A-Wing Helmet (crown Z ~ 1.24, well under 1.468 glass!)
    helm_c = Vector((0.0, 0.022, 1.075))
    h_u, h_v = 28, 16
    h_grid = []
    for vi in range(h_v + 1):
        phi = math.pi * (vi / float(h_v)) * 0.86
        sp, cp = math.sin(phi), math.cos(phi)
        row = []
        for ui in range(h_u):
            th = 2.0 * math.pi * ui / h_u
            rx, ry, rz = 0.145, 0.162, 0.158
            x = math.sin(th) * sp * rx
            y = -math.cos(th) * sp * ry
            z = cp * rz
            crest = math.exp(-((x / 0.026) ** 2)) * max(0.0, cp + 0.15) * 0.016
            row.append((bm.verts.new(helm_c + Vector((x, y, z + crest))), th, phi))
        h_grid.append(row)

    for vi in range(h_v):
        ly0 = 1.0 - vi / float(h_v)
        ly1 = 1.0 - (vi + 1) / float(h_v)
        for ui in range(h_u):
            un = (ui + 1) % h_u
            v00, th0, ph0 = h_grid[vi][ui]
            v10, th1, ph1 = h_grid[vi + 1][ui]
            v11, th2, ph2 = h_grid[vi + 1][un]
            v01, th3, ph3 = h_grid[vi][un]
            th_mid = 0.5 * (th0 + th3) if un != 0 else (2.0 * math.pi - 0.05)
            ph_mid = 0.5 * (ph0 + ph1)
            if (ph_mid > 0.34 * math.pi) and (math.cos(th_mid) > 0.42):
                continue
            lx0 = 0.5 + 0.48 * math.sin(th0)
            lx1 = 0.5 + 0.48 * math.sin(th3)
            _add_face_uv(
                bm, uv_layer, [v00, v10, v11, v01],
                [uv_pilot_helmet(lx0, ly0), uv_pilot_helmet(lx0, ly1), uv_pilot_helmet(lx1, ly1), uv_pilot_helmet(lx1, ly0)],
                mat_idx=mat_idx_pilot, smooth=True,
            )

    # Clean Pure-White Helmet Earcup Comms Pods & Cheek Guards (uses uv_pilot_white_gear - ZERO buttons!)
    for side in (1, -1):
        _add_uv_sphere(
            bm, uv_layer, (side * 0.146, 0.02, 1.035), (0.040, 0.064, 0.064),
            u_segs=16, v_segs=10, mat_idx=mat_idx_pilot, uv_fn=uv_pilot_white_gear,
        )
        _add_beveled_box(
            bm, uv_layer, (side * 0.114, -0.052, 0.995), (0.030, 0.090, 0.068),
            rot_mat=Matrix.Rotation(side * math.radians(-24.0), 4, "Z"),
            bevel_w=0.008, mat_idx=mat_idx_pilot, uv_fn=uv_pilot_white_gear,
        )
    mic_pts = [
        Vector((-0.135, -0.02, 0.99)),
        Vector((-0.105, -0.105, 0.965)),
        Vector((-0.032, -0.128, 0.962)),
    ]
    _add_tube_along_points(bm, uv_layer, mic_pts, 0.008, segs=8, mat_idx=mat_idx_metal, uv_fn=uv_gunmetal)

    # Glossy Smoked Dark Blast Visor (awing_visor)
    vis_u, vis_v = 24, 10
    vis_grid = []
    for vi in range(vis_v + 1):
        phi = math.pi * (0.24 + 0.28 * (vi / float(vis_v)))
        sp, cp = math.sin(phi), math.cos(phi)
        row = []
        for ui in range(vis_u + 1):
            th = math.radians(-76.0 + 152.0 * (ui / float(vis_u)))
            notch = 0.018 * (vi / float(vis_v)) * math.exp(-((th / 0.25) ** 2))
            x = math.sin(th) * sp * 0.148
            y = -math.cos(th) * sp * 0.166
            z = cp * 0.156 + notch
            row.append(bm.verts.new(helm_c + Vector((x, y, z))))
        vis_grid.append(row)

    for vi in range(vis_v):
        for ui in range(vis_u):
            _add_face_uv(
                bm, uv_layer,
                [vis_grid[vi][ui], vis_grid[vi + 1][ui], vis_grid[vi + 1][ui + 1], vis_grid[vi][ui + 1]],
                [(0.5, 0.5)] * 4, mat_idx=mat_idx_visor, smooth=True,
            )


# ---------------------------------------------------------------------------
# MODULE 4: Crystal-Clear Bubble Canopy Glass + Beveled Multi-Pane Frame
# ---------------------------------------------------------------------------

def build_canopy_glass_and_frame(bm_glass, uv_glass, bm_main, uv_main, mat_idx_frame, mat_idx_metal):
    n_long = 28
    n_arch = 36
    y_vals = [CANOPY_STATIONS[0][0] + (CANOPY_STATIONS[-1][0] - CANOPY_STATIONS[0][0]) * (i / float(n_long)) for i in range(n_long + 1)]

    glass_grid = []
    for y in y_vals:
        row = []
        for ai in range(n_arch + 1):
            th = math.pi * ai / float(n_arch)
            row.append(bm_glass.verts.new(canopy_arch_point(y, th, radial_offset=0.0)))
        glass_grid.append(row)

    for yi in range(n_long):
        v0, v1 = yi / float(n_long), (yi + 1) / float(n_long)
        for ai in range(n_arch):
            u0, u1 = ai / float(n_arch), (ai + 1) / float(n_arch)
            fv = [glass_grid[yi][ai], glass_grid[yi][ai + 1], glass_grid[yi + 1][ai + 1], glass_grid[yi + 1][ai]]
            _add_face_uv(bm_glass, uv_glass, fv, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)], mat_idx=0, smooth=True)

    p_apex = bm_glass.verts.new((0.0, CANOPY_STATIONS[0][0], CANOPY_STATIONS[0][2]))
    for ai in range(n_arch):
        _add_face_uv(
            bm_glass, uv_glass, [p_apex, glass_grid[0][ai + 1], glass_grid[0][ai]],
            [(0.5, 0.0)] * 3, mat_idx=0, smooth=True,
        )

    def add_canopy_arch_rib(y_rib, fore_aft_w, rad_out, rad_in, segs=36, mat_i=mat_idx_frame):
        hw_y = fore_aft_w * 0.5
        bevel_y = hw_y * 0.62
        prof = [
            (-bevel_y, rad_out),
            (bevel_y, rad_out),
            (hw_y, rad_out * 0.35),
            (hw_y, -rad_in),
            (-hw_y, -rad_in),
            (-hw_y, rad_out * 0.35),
        ]
        rings = []
        for ai in range(segs + 1):
            th = math.pi * ai / float(segs)
            ring = []
            for dy, dr in prof:
                y_cl = clamp(y_rib + dy, CANOPY_STATIONS[0][0], CANOPY_STATIONS[-1][0])
                ring.append(bm_main.verts.new(canopy_arch_point(y_cl, th, radial_offset=dr)))
            rings.append(ring)
        np_p = len(prof)
        for ai in range(segs):
            u0, u1 = ai / float(segs), (ai + 1) / float(segs)
            r0, r1 = rings[ai], rings[ai + 1]
            for k in range(np_p):
                kn = (k + 1) % np_p
                fv = [r0[k], r0[kn], r1[kn], r1[k]]
                _add_face_uv(
                    bm_main, uv_main, fv,
                    [uv_canopy_frame(u0, k / float(np_p)), uv_canopy_frame(u0, kn / float(np_p)),
                     uv_canopy_frame(u1, kn / float(np_p)), uv_canopy_frame(u1, k / float(np_p))],
                    mat_idx=mat_i, smooth=(k in (0, 1)),
                )

    # Heavy beveled transverse tilt-up hoop arch at Y_bl = -0.50 (Z_gltf = +0.50)
    add_canopy_arch_rib(-0.50, fore_aft_w=0.092, rad_out=0.030, rad_in=0.022, segs=36)
    add_canopy_arch_rib(0.62, fore_aft_w=0.056, rad_out=0.022, rad_in=0.018, segs=36)
    add_canopy_arch_rib(1.33, fore_aft_w=0.096, rad_out=0.028, rad_in=0.026, segs=36)
    add_canopy_arch_rib(-2.90, fore_aft_w=0.14, rad_out=0.024, rad_in=0.020, segs=24)

    # Beveled perimeter sill gasket rails
    for side in (1, -1):
        th_sill = 0.0 if side == 1 else math.pi
        prof_sill = [(0.032, 0.032), (-0.022, 0.034), (-0.030, -0.022), (0.036, -0.028), (0.044, 0.008)]
        sill_rings = []
        for y in y_vals:
            p0 = canopy_arch_point(y, th_sill, radial_offset=0.0)
            sill_rings.append([bm_main.verts.new(p0 + Vector((side * dx, 0.0, dz))) for (dx, dz) in prof_sill])
        np_s = len(prof_sill)
        for yi in range(len(y_vals) - 1):
            r0, r1 = sill_rings[yi], sill_rings[yi + 1]
            v0, v1 = yi / float(len(y_vals) - 1), (yi + 1) / float(len(y_vals) - 1)
            for k in range(np_s):
                kn = (k + 1) % np_s
                fv = [r0[k], r1[k], r1[kn], r0[kn]] if side == 1 else [r0[kn], r1[kn], r1[k], r0[k]]
                _add_face_uv(
                    bm_main, uv_main, fv,
                    [uv_canopy_frame(k / float(np_s), v0), uv_canopy_frame(k / float(np_s), v1),
                     uv_canopy_frame(kn / float(np_s), v1), uv_canopy_frame(kn / float(np_s), v0)],
                    mat_idx=mat_idx_frame, smooth=False,
                )

    # Slim longitudinal quarter-pane frame rails
    y_long_rail = [-0.50 + (1.34 - (-0.50)) * (i / 10.0) for i in range(11)]
    for th_rail in (math.radians(32.0), math.radians(148.0)):
        pts_r = [canopy_arch_point(y, th_rail, radial_offset=0.006) for y in y_long_rail]
        _add_tube_along_points(bm_main, uv_main, pts_r, 0.017, segs=8, mat_idx=mat_idx_frame, uv_fn=uv_canopy_frame)

    # Beveled nose brow cap & side hinge/latch greebles at hoop Y = -0.50
    _add_beveled_box(
        bm_main, uv_main, (0.0, -3.02, 0.562), (0.44, 0.16, 0.055),
        rot_mat=Matrix.Rotation(math.radians(16.0), 4, "X"), bevel_w=0.012, mat_idx=mat_idx_frame, uv_fn=uv_canopy_frame,
    )
    for side in (1, -1):
        _add_beveled_box(
            bm_main, uv_main, (side * 0.605, -0.50, 0.725), (0.068, 0.165, 0.072),
            bevel_w=0.010, mat_idx=mat_idx_frame, uv_fn=uv_canopy_frame,
        )
        _add_revolved_y(
            bm_main, uv_main, side * 0.625, 0.725,
            [(-0.56, 0.018), (-0.44, 0.018)], segs=16, mat_idx=mat_idx_metal, uv_mode="titanium", cap_ends=True,
        )
        _add_beveled_box(
            bm_main, uv_main, (side * 0.515, 1.28, 0.705), (0.062, 0.14, 0.062),
            bevel_w=0.009, mat_idx=mat_idx_frame, uv_fn=uv_canopy_frame,
        )


# ---------------------------------------------------------------------------
# MODULE 5: 36-Segment Twin Novaldex J-77 Event Horizon Vectoring Thrusters
# ---------------------------------------------------------------------------

def build_engines(bm, uv_layer, mat_idx_hull, mat_idx_metal):
    for side in (1, -1):
        cx = side * ENG_X
        cz = ENG_Z

        # 1. Main Cylindrical Crimson Nacelle Barrel (36 segs, crisp machined steps!)
        barrel_prof = [
            (1.75, 0.640),
            (1.90, 0.678),
            (2.28, 0.682),
            (2.31, 0.708),
            (2.44, 0.708),
            (2.47, 0.674),
            (3.22, 0.674),
            (3.25, 0.704),
            (3.38, 0.704),
            (3.41, 0.668),
            (3.94, 0.664),
            (3.97, 0.640),
            (4.28, 0.632),
            (4.32, 0.590),
        ]
        _add_revolved_y(bm, uv_layer, cx, cz, barrel_prof, segs=36, mat_idx=mat_idx_hull, uv_mode="nacelle", cap_ends=True, smooth=True, sharp_steps=True)

        # 2. Stepped Titanium Radiator Bands
        for y_band in (4.05, 4.18):
            _add_revolved_y(
                bm, uv_layer, cx, cz,
                [(y_band - 0.032, 0.635), (y_band - 0.024, 0.658), (y_band + 0.024, 0.658), (y_band + 0.032, 0.635)],
                segs=36, mat_idx=mat_idx_metal, uv_mode="titanium", cap_ends=False, smooth=True, sharp_steps=True,
            )

        # 3. Inner Heat-Blued Exhaust Bell Nozzle (double-walled, inner bore R=0.460, mouth at Y=+4.666!)
        nozzle_prof = [
            (4.16, 0.610),
            (4.42, 0.578),
            (4.63, 0.550),
            (4.666, 0.534),
            (4.666, ENG_INNER_R + 0.022),
            (4.640, ENG_INNER_R),
            (4.060, ENG_INNER_R - 0.025),
        ]
        _add_revolved_y(bm, uv_layer, cx, cz, nozzle_prof, segs=36, mat_idx=mat_idx_metal, uv_mode="gunmetal", cap_ends=True, smooth=True, sharp_steps=True)

        # 4. Recessed 12 Radial Turbine Stator Vanes + Central Bullet Cone
        cone_prof = [(4.08, 0.165), (4.24, 0.145), (4.38, 0.095), (4.48, 0.032), (4.52, 0.004)]
        _add_revolved_y(bm, uv_layer, cx, cz, cone_prof, segs=24, mat_idx=mat_idx_metal, uv_mode="gunmetal", cap_ends=True, smooth=True, sharp_steps=False)

        for vi in range(12):
            ang = 2.0 * math.pi * vi / 12.0
            rm = 0.295
            vx = cx + math.cos(ang) * rm
            vz = cz + math.sin(ang) * rm
            rot_v = Matrix.Rotation(ang, 4, "Y") @ Matrix.Rotation(math.radians(18.0), 4, "X")
            _add_beveled_box(
                bm, uv_layer, (vx, 4.26, vz), (0.33, 0.24, 0.018),
                rot_mat=rot_v, bevel_w=0.003, mat_idx=mat_idx_metal, uv_fn=uv_titanium,
            )

        # 5. Heavy Outer Thrust-Vectoring Cowling Ring (Y = +4.42 .. +4.800 EXACT!)
        shroud_prof = [
            (4.42, 0.618),
            (4.45, 0.656),
            (4.76, 0.662),
            (4.800, 0.642),
            (4.800, 0.608),
            (4.76, 0.594),
            (4.45, 0.592),
            (4.42, 0.618),
        ]
        _add_revolved_y(bm, uv_layer, cx, cz, shroud_prof, segs=36, mat_idx=mat_idx_metal, uv_mode="titanium", cap_ends=False, smooth=True, sharp_steps=True)

        for z_dir in (1, -1):
            _add_beveled_box(
                bm, uv_layer, (cx, 4.62, cz + z_dir * 0.642), (0.40, 0.34, 0.044),
                bevel_w=0.008, mat_idx=mat_idx_hull,
                uv_fn=lambda u, v: uv_nacelle(0.5 + (u - 0.5) * 0.25, 4.10 + v * 0.20),
            )

        # 6. FOUR Mechanical Radial Actuator Struts + Clevis Piston Linkages (ZERO floating rings!)
        for deg in (45.0, 135.0, 225.0, 315.0):
            ang = math.radians(deg)
            ca, sa = math.cos(ang), math.sin(ang)
            rm_s = 0.582
            rot_s = Matrix.Rotation(ang, 4, "Y")
            # Heavy internal bridge strut from exhaust bell wall into outer shroud
            _add_beveled_box(
                bm, uv_layer, (cx + ca * rm_s, 4.54, cz + sa * rm_s), (0.16, 0.30, 0.056),
                rot_mat=rot_s, bevel_w=0.008, mat_idx=mat_idx_metal, uv_fn=uv_gunmetal,
            )
            # Clevis mounting bracket cleanly seated on outer shroud front face (Y = +4.46, R = 0.645)
            _add_beveled_box(
                bm, uv_layer, (cx + ca * 0.645, 4.48, cz + sa * 0.645), (0.068, 0.09, 0.058),
                rot_mat=rot_s, bevel_w=0.007, mat_idx=mat_idx_metal, uv_fn=uv_gunmetal,
            )
            # Hydraulic piston rod cleanly connecting barrel actuator (Y=3.70..4.08) directly into clevis (Y=4.46)!
            _add_tube_along_points(
                bm, uv_layer,
                [Vector((cx + ca * 0.655, 4.02, cz + sa * 0.655)), Vector((cx + ca * 0.645, 4.48, cz + sa * 0.645))],
                0.022, segs=10, mat_idx=mat_idx_metal, uv_fn=uv_titanium,
            )
            _add_tube_along_points(
                bm, uv_layer,
                [Vector((cx + ca * 0.665, 3.68, cz + sa * 0.665)), Vector((cx + ca * 0.665, 4.08, cz + sa * 0.665))],
                0.036, segs=10, mat_idx=mat_idx_metal, uv_fn=uv_gunmetal,
            )

        # 7. Sleek Sculpted Nacelle-to-Fuselage Saddle Fairings & Braided Fuel Pipes
        _add_beveled_box(
            bm, uv_layer, (cx - side * 0.44, 2.25, cz + 0.50), (0.74, 0.96, 0.22),
            rot_mat=Matrix.Rotation(side * math.radians(-18.0), 4, "Y"),
            bevel_w=0.042, segments=1, mat_idx=mat_idx_hull,
            uv_fn=lambda u, v, s=side: uv_upper_hull(s * (0.85 + u * 0.72), 1.75 + v * 1.00),
        )
        _add_beveled_box(
            bm, uv_layer, (cx - side * 0.44, 2.25, cz - 0.46), (0.74, 0.96, 0.20),
            rot_mat=Matrix.Rotation(side * math.radians(16.0), 4, "Y"),
            bevel_w=0.040, segments=1, mat_idx=mat_idx_hull,
            uv_fn=lambda u, v, s=side: uv_lower_hull(s * (0.85 + u * 0.72), 1.75 + v * 1.00),
        )
        for z_off in (0.48, -0.44):
            c_pts = [
                Vector((cx - side * 0.54, 2.02, cz + z_off)),
                Vector((cx - side * 0.56, 2.95, cz + z_off * 0.96)),
                Vector((cx - side * 0.54, 3.98, cz + z_off * 0.90)),
            ]
            _add_tube_along_points(bm, uv_layer, c_pts, 0.034, segs=12, mat_idx=mat_idx_metal, uv_fn=uv_titanium)


# ---------------------------------------------------------------------------
# MODULE 6: Solid Beveled Canted Twin Stabilizer Fins (Upper & Lower)
# ---------------------------------------------------------------------------

def _build_airfoil_fin(bm, uv_layer, stations, side, mat_idx_hull, is_upper=True):
    rings = []
    af_pts = [
        (0.00, 0.00),
        (0.04, 0.58),
        (0.18, 0.96),
        (0.68, 0.88),
        (0.96, 0.42),
        (1.00, 0.22),
        (1.00, -0.22),
        (0.96, -0.42),
        (0.68, -0.88),
        (0.18, -0.96),
        (0.04, -0.58),
    ]
    n_af = len(af_pts)

    for z, xc, y_le, y_te, ht in stations:
        chord = y_te - y_le
        ring = [bm.verts.new((side * xc + tc * ht, y_le + sc * chord, z)) for (sc, tc) in af_pts]
        rings.append(ring)

    for si in range(len(rings) - 1):
        r0, r1 = rings[si], rings[si + 1]
        for k in range(n_af):
            kn = (k + 1) % n_af
            fv = [r0[k], r0[kn], r1[kn], r1[k]] if is_upper else [r0[kn], r0[k], r1[k], r1[kn]]
            _add_face_uv(bm, uv_layer, fv, [uv_fin(v.co.y, v.co.z) for v in fv], mat_idx=mat_idx_hull, smooth=(k in (1, 2, 8, 9)))

    r_tip = rings[-1]
    z_tip, xc_tip, y_le_t, y_te_t, _ = stations[-1]
    vc_tip = bm.verts.new((side * xc_tip, 0.5 * (y_le_t + y_te_t), z_tip))
    for k in range(n_af):
        kn = (k + 1) % n_af
        fv = [vc_tip, r_tip[k], r_tip[kn]] if is_upper else [vc_tip, r_tip[kn], r_tip[k]]
        _add_face_uv(bm, uv_layer, fv, [uv_fin(v.co.y, v.co.z) for v in fv], mat_idx=mat_idx_hull, smooth=False)

    r_root = rings[0]
    z_r, xc_r, y_le_r, y_te_r, _ = stations[0]
    vc_r = bm.verts.new((side * xc_r, 0.5 * (y_le_r + y_te_r), z_r))
    for k in range(n_af):
        kn = (k + 1) % n_af
        fv = [vc_r, r_root[kn], r_root[k]] if is_upper else [vc_r, r_root[k], r_root[kn]]
        _add_face_uv(bm, uv_layer, fv, [uv_fin(v.co.y, v.co.z) for v in fv], mat_idx=mat_idx_hull, smooth=False)


def build_stabilizer_fins(bm, uv_layer, mat_idx_hull, mat_idx_metal):
    for side in (1, -1):
        upper_stations = [
            (0.320, 1.60, 2.15, 4.50, 0.068),
            (0.560, 1.66, 2.30, 4.50, 0.064),
            (0.960, 1.75, 2.66, 4.46, 0.056),
            (1.380, 1.85, 2.98, 4.41, 0.048),
            (1.660, 1.91, 3.22, 4.35, 0.040),
            (FIN_TOP_Z, 1.92, 3.30, 4.30, 0.022),
        ]
        _build_airfoil_fin(bm, uv_layer, upper_stations, side, mat_idx_hull, is_upper=True)

        strake_stations = [
            (0.360, 1.59, 1.05, 2.55, 0.060),
            (0.620, 1.64, 1.18, 2.48, 0.050),
            (0.685, 1.66, 1.24, 2.42, 0.028),
        ]
        _build_airfoil_fin(bm, uv_layer, strake_stations, side, mat_idx_hull, is_upper=True)

        lower_stations = [
            (-0.740, 1.61, 2.42, 4.48, 0.060),
            (-0.980, 1.67, 2.66, 4.46, 0.054),
            (-1.360, 1.77, 3.00, 4.40, 0.044),
            (-1.655, 1.84, 3.24, 4.34, 0.036),
            (FIN_BOT_Z, 1.85, 3.32, 4.28, 0.020),
        ]
        _build_airfoil_fin(bm, uv_layer, lower_stations, side, mat_idx_hull, is_upper=False)

        rot_up = Matrix.Rotation(side * math.radians(12.5), 4, "Y")
        _add_beveled_box(
            bm, uv_layer, (side * 1.64, 3.38, 0.48), (0.20, 2.25, 0.14),
            rot_mat=rot_up, bevel_w=0.022, mat_idx=mat_idx_hull,
            uv_fn=lambda u, v: uv_fin(2.25 + v * 2.25, 0.42 + u * 0.16),
        )
        for zh, xh in [(0.86, 1.73), (1.36, 1.84)]:
            _add_beveled_box(
                bm, uv_layer, (side * xh, 4.08, zh), (0.142, 0.16, 0.046),
                rot_mat=rot_up, bevel_w=0.008, mat_idx=mat_idx_metal, uv_fn=uv_titanium,
            )

        rot_dn = Matrix.Rotation(side * math.radians(-12.5), 4, "Y")
        _add_beveled_box(
            bm, uv_layer, (side * 1.64, 3.45, -0.84), (0.18, 2.02, 0.12),
            rot_mat=rot_dn, bevel_w=0.020, mat_idx=mat_idx_hull,
            uv_fn=lambda u, v: uv_fin(2.45 + v * 2.00, -0.90 + u * 0.16),
        )
        _add_beveled_box(
            bm, uv_layer, (side * 1.74, 4.08, -1.26), (0.122, 0.14, 0.042),
            rot_mat=rot_dn, bevel_w=0.008, mat_idx=mat_idx_metal, uv_fn=uv_titanium,
        )


# ---------------------------------------------------------------------------
# MODULE 7: Swivel-Mounted Twin Borstel RG-9 Laser Cannons
# ---------------------------------------------------------------------------

def build_laser_cannons(bm, uv_layer, mat_idx_hull, mat_idx_metal):
    """
    Twin Borstel RG-9 swivel laser cannons:
    - Muzzle tips terminate EXACTLY at (X = +/-2.950, Y_bl = -1.550, Z_bl = -0.220)
    - Outer swivel cheek armor hits EXACTLY X = +/-3.134!
    - Crisp CNC-machined breech cooling ribs (sharp_steps=True -> ZERO pillowy shading!)
    """
    for side in (1, -1):
        gx = side * CANNON_X
        gz = CANNON_Z

        # 1. 32-Segment Armored Flank Pivot Drum
        drum_segs = 32
        drum_y = 1.24
        drum_prof_xr = [(2.18, 0.250), (2.54, 0.245), (2.58, 0.220), (2.74, 0.215), (2.78, 0.185), (2.94, 0.175)]
        d_rings = []
        for rx_pos, rr in drum_prof_xr:
            ring = [bm.verts.new((side * rx_pos, drum_y + math.cos(2.0 * math.pi * i / drum_segs) * rr, gz + math.sin(2.0 * math.pi * i / drum_segs) * rr)) for i in range(drum_segs)]
            d_rings.append((rx_pos, rr, ring))
        for ri in range(len(d_rings) - 1):
            x0, rad0, r0 = d_rings[ri]
            x1, rad1, r1 = d_rings[ri + 1]
            sm_d = abs(x1 - x0) >= abs(rad1 - rad0)
            for i in range(drum_segs):
                j = (i + 1) % drum_segs
                fv = [r0[i], r0[j], r1[j], r1[i]] if side == 1 else [r0[j], r0[i], r1[i], r1[j]]
                _add_face_uv(bm, uv_layer, fv, [uv_titanium(i / 32.0, ri / 5.0)] * 4, mat_idx=mat_idx_metal, smooth=sm_d)
        vc_d = bm.verts.new((side * 2.94, drum_y, gz))
        r_end = d_rings[-1][2]
        for i in range(drum_segs):
            j = (i + 1) % drum_segs
            fv = [vc_d, r_end[i], r_end[j]] if side == 1 else [vc_d, r_end[j], r_end[i]]
            _add_face_uv(bm, uv_layer, fv, [uv_titanium(0.5, 0.5)] * 3, mat_idx=mat_idx_metal, smooth=False)

        # Outer swivel cheek plate hitting EXACTLY X = +/-3.134!
        _add_beveled_box(
            bm, uv_layer, (side * 3.074, 1.24, gz), (0.120, 0.54, 0.24),
            bevel_w=0.016, mat_idx=mat_idx_metal, uv_fn=uv_gunmetal,
        )

        # 2. Crisp CNC-Machined Stepped Ribbed Breech Housing (32 segs, sharp_steps=True!)
        breech_prof = [
            (0.24, 0.118),
            (0.28, 0.146),
            (0.45, 0.146),
            (0.47, 0.164),
            (0.57, 0.164),
            (0.59, 0.142),
            (0.75, 0.142),
            (0.77, 0.164),
            (0.88, 0.164),
            (0.90, 0.146),
            (1.48, 0.146),
            (1.52, 0.128),
            (1.70, 0.124),
            (1.74, 0.095),
            (1.80, 0.070),
        ]
        _add_revolved_y(bm, uv_layer, gx, gz, breech_prof, segs=32, mat_idx=mat_idx_metal, uv_mode="gunmetal", cap_ends=True, smooth=True, sharp_steps=True)

        # 3. Slotted Barrel Cooling Jacket (Y = -0.46 .. +0.28)
        jacket_prof = [(-0.46, 0.072), (-0.43, 0.104), (0.24, 0.108), (0.27, 0.118)]
        _add_revolved_y(bm, uv_layer, gx, gz, jacket_prof, segs=32, mat_idx=mat_idx_metal, uv_mode="gunmetal", cap_ends=True, smooth=True, sharp_steps=True)
        for ri in range(6):
            ang = 2.0 * math.pi * ri / 6.0
            rx_r = gx + math.cos(ang) * 0.108
            rz_r = gz + math.sin(ang) * 0.108
            _add_beveled_box(
                bm, uv_layer, (rx_r, -0.09, rz_r), (0.020, 0.64, 0.020),
                rot_mat=Matrix.Rotation(ang, 4, "Y"), bevel_w=0.003, mat_idx=mat_idx_metal, uv_fn=uv_titanium,
            )

        # 4. Crisp Off-White Ceramic Insulator Stage (Y = -1.24 .. -0.44)
        white_prof = [(-1.24, 0.066), (-1.21, 0.074), (-0.46, 0.074), (-0.43, 0.080)]
        _add_revolved_y(bm, uv_layer, gx, gz, white_prof, segs=32, mat_idx=mat_idx_hull, uv_mode="cannon_white", cap_ends=True, smooth=True, sharp_steps=True)

        # 5. Flared Crimson-Ringed Muzzle Flash Suppressor terminating EXACTLY at Y = -1.550!
        muzzle_prof = [
            (-1.22, 0.076),
            (-1.26, 0.088),
            (-1.46, 0.092),
            (-1.535, 0.100),
            (CANNON_MUZZLE_Y, 0.094),
            (CANNON_MUZZLE_Y, 0.056),
            (-1.32, 0.052),
        ]
        _add_revolved_y(bm, uv_layer, gx, gz, muzzle_prof, segs=32, mat_idx=mat_idx_hull, uv_mode="cannon_red", cap_ends=True, smooth=True, sharp_steps=True)

        # 6. Dorsal Parallel Recoil Damper Tube + 3 Machined Clamp Brackets
        gz_top = gz + 0.185
        damper_prof = [
            (-1.08, 0.022), (-1.05, 0.028), (-0.20, 0.032), (-0.17, 0.044),
            (0.42, 0.044), (0.45, 0.052), (1.62, 0.052), (1.67, 0.042), (1.98, 0.040),
        ]
        _add_revolved_y(bm, uv_layer, gx, gz_top, damper_prof, segs=24, mat_idx=mat_idx_metal, uv_mode="gunmetal", cap_ends=True, smooth=True, sharp_steps=True)
        for yc in (-0.34, 0.42, 1.38):
            _add_beveled_box(
                bm, uv_layer, (gx, yc, gz + 0.105), (0.062, 0.082, 0.165),
                bevel_w=0.007, mat_idx=mat_idx_metal, uv_fn=uv_titanium,
            )


# ---------------------------------------------------------------------------
# Assemble Scene, Export GLB, Re-Import & Render 5 Cycles Audit Shots
# ---------------------------------------------------------------------------

def build_awing_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    img_alb, img_nrm, img_orm, img_emi = generate_pbr_textures()
    mats_dict = create_materials(img_alb, img_nrm, img_orm, img_emi)
    mats_main = [
        mats_dict["awing_hull"],          # 0
        mats_dict["awing_metal"],         # 1
        mats_dict["awing_canopy_frame"],  # 2
        mats_dict["awing_cockpit_int"],   # 3
        mats_dict["awing_dash_emissive"], # 4
        mats_dict["awing_pilot"],         # 5
        mats_dict["awing_visor"],         # 6
    ]

    obj_hull = _new_bm_obj("awing_fuselage", mats_main)
    bm_main = bmesh.new()
    uv_main = bm_main.loops.layers.uv.new("UVMap")

    obj_glass = _new_bm_obj("awing_canopy_glass", [mats_dict["awing_canopy_glass"]])
    bm_glass = bmesh.new()
    uv_glass = bm_glass.loops.layers.uv.new("UVMap")

    print("[MESH] Building beveled arrowhead fuselage, notched nose & rear bulkhead...")
    build_fuselage(bm_main, uv_main, mat_idx_hull=0, mat_idx_metal=1)
    print("[MESH] Building watertight cockpit tub, consoles, glowing CRT dash & ejection seat...")
    build_cockpit_interior(bm_main, uv_main, mat_idx_int=3, mat_idx_dash=4, mat_idx_metal=1)
    print("[MESH] Building seated Rebel A-Wing pilot & open-face helmet...")
    build_rebel_pilot(bm_main, uv_main, mat_idx_pilot=5, mat_idx_visor=6, mat_idx_metal=1)
    print("[MESH] Building 36x28 bubble canopy glass & multi-pane beveled frame...")
    build_canopy_glass_and_frame(bm_glass, uv_glass, bm_main, uv_main, mat_idx_frame=2, mat_idx_metal=1)
    print("[MESH] Building 36-seg twin Novaldex J-77 vectoring thrusters & actuator struts...")
    build_engines(bm_main, uv_main, mat_idx_hull=0, mat_idx_metal=1)
    print("[MESH] Building solid beveled canted upper & lower stabilizer fins...")
    build_stabilizer_fins(bm_main, uv_main, mat_idx_hull=0, mat_idx_metal=1)
    print("[MESH] Building twin swivel Borstel RG-9 laser cannons...")
    build_laser_cannons(bm_main, uv_main, mat_idx_hull=0, mat_idx_metal=1)

    bmesh.ops.recalc_face_normals(bm_main, faces=bm_main.faces)
    bmesh.ops.recalc_face_normals(bm_glass, faces=bm_glass.faces)

    bm_glass.faces.ensure_lookup_table()
    avg_nz = sum(f.normal.z for f in bm_glass.faces) / max(1, len(bm_glass.faces))
    if avg_nz < 0.0:
        bmesh.ops.reverse_faces(bm_glass, faces=bm_glass.faces)
        print("[WARN] Reversed canopy glass face normals to face outward.")
    else:
        print(f"[CHECK] Canopy glass average normal.z = {avg_nz:+.4f} (outward verified!)")

    bm_main.to_mesh(obj_hull.data)
    bm_main.free()
    bm_glass.to_mesh(obj_glass.data)
    bm_glass.free()

    obj_hull.data.update()
    obj_glass.data.update()

    print(f"[EXPORT] Writing GLB -> {OUT_GLB}")
    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        export_format="GLB",
        export_yup=True,
        export_image_format="JPEG",
        export_jpeg_quality=90,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
    )
    glb_bytes = os.path.getsize(OUT_GLB)
    print(f"[EXPORT] Success! Size = {glb_bytes:,} bytes ({glb_bytes / (1024 * 1024):.2f} MB)")


def verify_and_render_cycles(skip_renders=False):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=OUT_GLB)

    mesh_objs = [o for o in bpy.data.objects if o.type == "MESH"]
    all_pts = []
    total_verts = 0
    total_tris = 0
    for o in mesh_objs:
        me = o.data
        me.calc_loop_triangles()
        total_verts += len(me.vertices)
        total_tris += len(me.loop_triangles)
        for v in me.vertices:
            all_pts.append(o.matrix_world @ v.co)

    xs = [p.x for p in all_pts]
    ys = [p.y for p in all_pts]
    zs = [p.z for p in all_pts]

    # Verify exact cannon muzzle & engine nozzle centers from actual vertices
    stbd_cannon_pts = [p for p in all_pts if p.x > 2.80 and p.x < 3.10 and p.y < -1.50]
    muzzle_y_actual = min(p.y for p in stbd_cannon_pts) if stbd_cannon_pts else 0.0
    muzzle_x_actual = sum(p.x for p in stbd_cannon_pts if abs(p.y - muzzle_y_actual) < 0.01) / max(1, len([p for p in stbd_cannon_pts if abs(p.y - muzzle_y_actual) < 0.01]))
    muzzle_z_actual = sum(p.z for p in stbd_cannon_pts if abs(p.y - muzzle_y_actual) < 0.01) / max(1, len([p for p in stbd_cannon_pts if abs(p.y - muzzle_y_actual) < 0.01]))

    stbd_nozzle_pts = [p for p in all_pts if abs(p.x - ENG_X) < 0.56 and abs(p.z - ENG_Z) < 0.56 and abs(p.y - ENG_Y) < 0.008]
    eng_x_actual = sum(p.x for p in stbd_nozzle_pts) / max(1, len(stbd_nozzle_pts))
    eng_z_actual = sum(p.z for p in stbd_nozzle_pts) / max(1, len(stbd_nozzle_pts))

    print("=" * 72)
    print("[VERIFY RE-IMPORTED GLB METRICS]")
    print(f"  File size  : {os.path.getsize(OUT_GLB):,} bytes ({os.path.getsize(OUT_GLB) / (1024 * 1024):.2f} MB)")
    print(f"  Meshes     : {[(o.name, len(o.data.vertices), len(o.data.loop_triangles)) for o in mesh_objs]}")
    print(f"  Total      : {total_verts:,} verts, {total_tris:,} tris")
    print(f"  glTF X     : [{min(xs):+.4f}, {max(xs):+.4f}] (target -3.134..+3.134)")
    print(f"  glTF Y     : [{min(zs):+.4f}, {max(zs):+.4f}] (target -1.697..+1.697)")
    print(f"  glTF Z     : [{-max(ys):+.4f}, {-min(ys):+.4f}] (target -4.800..+4.800)")
    print(f"  Muzzle glTF: X={muzzle_x_actual:+.4f}, Y={muzzle_z_actual:+.4f}, Z={-muzzle_y_actual:+.4f} (target +2.950, -0.220, +1.550)")
    print(f"  Engine glTF: X={eng_x_actual:+.4f}, Y={eng_z_actual:+.4f}, Z={-ENG_Y:+.4f} (target +1.507, -0.211, -4.666)")
    print("  Materials  :")
    for m in bpy.data.materials:
        alpha_val = None
        if m.use_nodes and m.node_tree:
            bsdf = m.node_tree.nodes.get("Principled BSDF")
            if bsdf and "Alpha" in bsdf.inputs:
                alpha_val = bsdf.inputs["Alpha"].default_value
        print(f"    - {m.name:24s} alpha={alpha_val}")
    print("=" * 72)

    if skip_renders:
        return

    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    device_set = False
    for ctype in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = ctype
            prefs.refresh_devices()
            gpus = [d for d in prefs.devices if d.type == ctype]
            if gpus:
                for d in prefs.devices:
                    d.use = (d.type == ctype)
                scene.cycles.device = "GPU"
                print(f"[CYCLES] Using GPU backend: {ctype} ({gpus[0].name})")
                device_set = True
                break
        except Exception:
            pass
    if not device_set:
        scene.cycles.device = "CPU"
        print("[CYCLES] Using CPU backend")

    scene.cycles.samples = 48
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 12

    scene.render.resolution_x = 1280
    scene.render.resolution_y = 960
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "JPEG"
    scene.render.image_settings.quality = 92
    scene.view_settings.view_transform = "AgX" if "AgX" in [i.identifier for i in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    scene.view_settings.exposure = 0.22

    # Studio Sky HDR Gradient World
    world = bpy.data.worlds.new("StudioSky")
    scene.world = world
    world.use_nodes = True
    wnt = world.node_tree
    wnt.nodes.clear()
    w_out = wnt.nodes.new("ShaderNodeOutputWorld")
    w_bg = wnt.nodes.new("ShaderNodeBackground")
    w_bg.inputs["Strength"].default_value = 1.25
    w_tc = wnt.nodes.new("ShaderNodeTexCoord")
    w_sep = wnt.nodes.new("ShaderNodeSeparateXYZ")
    w_map = wnt.nodes.new("ShaderNodeMapRange")
    w_map.inputs["From Min"].default_value = -0.35
    w_map.inputs["From Max"].default_value = 0.75
    w_ramp = wnt.nodes.new("ShaderNodeValToRGB")
    elems = w_ramp.color_ramp.elements
    elems[0].position = 0.0
    elems[0].color = (0.09, 0.13, 0.20, 1.0)
    elems[1].position = 0.42
    elems[1].color = (0.28, 0.42, 0.58, 1.0)
    e2 = w_ramp.color_ramp.elements.new(0.56)
    e2.color = (0.58, 0.70, 0.84, 1.0)
    e3 = w_ramp.color_ramp.elements.new(0.75)
    e3.color = (0.16, 0.26, 0.42, 1.0)
    e4 = w_ramp.color_ramp.elements.new(1.0)
    e4.color = (0.08, 0.14, 0.25, 1.0)

    wnt.links.new(w_tc.outputs["Generated"], w_sep.inputs["Vector"])
    wnt.links.new(w_sep.outputs["Z"], w_map.inputs["Value"])
    wnt.links.new(w_map.outputs["Result"], w_ramp.inputs["Fac"])
    wnt.links.new(w_ramp.outputs["Color"], w_bg.inputs["Color"])
    wnt.links.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    def add_light(name, ltype, loc, target, energy, color, size=4.0):
        ld = bpy.data.lights.new(name, type=ltype)
        ld.energy = energy
        ld.color = color
        if ltype == "AREA":
            ld.size = size
        elif ltype == "SUN":
            ld.angle = math.radians(3.5)
        lo = bpy.data.objects.new(name, ld)
        scene.collection.objects.link(lo)
        lo.location = Vector(loc)
        direction = Vector(target) - Vector(loc)
        lo.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        return lo

    add_light("KeySun", "SUN", (8.0, -9.0, 9.5), (0.0, 0.0, 0.0), 3.6, (1.0, 0.96, 0.91))
    add_light("FillArea", "AREA", (-9.0, -7.5, 5.5), (0.0, 0.0, 0.0), 260.0, (0.76, 0.88, 1.0), size=6.0)
    add_light("RimArea", "AREA", (-7.5, 10.5, 6.0), (0.0, 1.2, 0.0), 420.0, (0.90, 0.95, 1.0), size=5.0)
    add_light("RearFill", "AREA", (7.5, 9.0, 2.5), (0.0, 3.2, 0.0), 220.0, (1.0, 0.94, 0.88), size=5.0)
    add_light("UnderBounce", "AREA", (3.5, -5.0, -8.5), (0.0, 0.0, -0.4), 320.0, (0.85, 0.90, 0.98), size=8.0)

    cam_d = bpy.data.cameras.new("AuditCam")
    cam_o = bpy.data.objects.new("AuditCam", cam_d)
    scene.collection.objects.link(cam_o)
    scene.camera = cam_o

    # All 5 studio camera angles cleanly framed (side view shows full 9.60m ship nose-to-tail;
    # canopy close-up shows curved clear glass, hoop arch + latch, seated pilot AND glowing CRT screens!)
    shots = [
        ("after_cycles_front34.jpg", (6.3, -8.8, 3.45), (0.0, -0.20, 0.05), 45.0),
        ("after_cycles_canopy_close.jpg", (2.15, 0.28, 1.92), (-0.05, -0.40, 0.80), 48.0),
        ("after_cycles_rear34.jpg", (5.8, 8.8, 2.85), (0.0, 1.40, -0.05), 45.0),
        ("after_cycles_side.jpg", (16.4, 0.0, 0.25), (0.0, 0.0, 0.05), 50.0),
        ("after_cycles_bottom34.jpg", (6.0, -8.2, -4.60), (0.0, -0.15, -0.20), 45.0),
    ]

    for fname, loc, tgt, lens in shots:
        cam_d.lens = lens
        cam_o.location = Vector(loc)
        direction = Vector(tgt) - Vector(loc)
        cam_o.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        out_p = os.path.join(AUDIT_DIR, fname)
        scene.render.filepath = out_p
        print(f"[CYCLES] Rendering {fname} ...")
        bpy.ops.render.render(write_still=True)
        print(f"[CYCLES] Saved -> {out_p}")


def main():
    skip_renders = "--skip-renders" in sys.argv
    build_awing_scene()
    verify_and_render_cycles(skip_renders=skip_renders)


if __name__ == "__main__":
    main()
