"""
Omega Squadrons v0.23.0 — Battlefront II (2017) Geonosis Terrain & Photogrammetry PBR Builder
=============================================================================================
Generates the 20 km x 20 km real-world-inspired (Utah Badlands / Canyonlands / Wadi Rum +
Star Wars Battlefront II 2017 Trippa Hive / Pipeline Junction West) terrain package for
RealWorldTerrain:

  1. assets/terrain/dem/geonosis_dem_h16.png      (1024x1024 RGBA PNG: R=h16_hi, G=h16_lo, B=cavity_ao, A=255)
  2. assets/terrain/dem/geonosis_macro_albedo.jpg (2048x2048 RGB JPEG satellite macro albedo)
  3. assets/terrain/geonosis_dust.jpg             (2048x2048 seamless alkali dust & ripple albedo)
  4. assets/terrain/geonosis_dust_n.jpg           (2048x2048 seamless OpenGL tangent-space normal)
  5. assets/terrain/geonosis_dust_r.jpg           (2048x2048 seamless roughness 0.65-0.96)
  6. assets/terrain/geonosis_mesa.jpg             (2048x2048 seamless stratified red-rock cliff albedo)
  7. assets/terrain/geonosis_mesa_n.jpg           (2048x2048 seamless OpenGL tangent-space normal)
  8. assets/terrain/geonosis_mesa_r.jpg           (2048x2048 seamless roughness 0.72-0.96)

Run with Blender's bundled Python:
  "C:\\Program Files\\Blender Foundation\\Blender 5.3\\5.3\\python\\bin\\python.exe" tools\\build_geonosis_terrain_v0230.py
"""

from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw


# ---------------------------------------------------------------------------
# Paths & World Constants (matching RealWorldTerrain in realworld_terrain.gd)
# ---------------------------------------------------------------------------
REPO_ROOT = Path(r"C:\Users\roese\Documents\godot-squadrons")
DEM_DIR = REPO_ROOT / "assets" / "terrain" / "dem"
TERRAIN_DIR = REPO_ROOT / "assets" / "terrain"
DIAG_SHEET_PATH = Path(
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0230_geonosis_terrain_sheet.png"
)

DEM_SIZE = 1024
MACRO_SIZE = 2048
PBR_SIZE = 2048

WORLD_SIZE = 20000.0
CENTER_X = 0.0
CENTER_Z = -600.0
ORIGIN_X = CENTER_X - WORLD_SIZE * 0.5  # -10000.0 (West)
ORIGIN_Z = CENTER_Z - WORLD_SIZE * 0.5  # -10600.0 (North, image row y=0)
H_MIN = -180.0
H_MAX = 340.0
H_SPAN = H_MAX - H_MIN  # 520.0 m

SEED = 20170235


# ---------------------------------------------------------------------------
# Fast Pure-NumPy Utility Primitives (Smoothing, Periodic Noise, Voronoi)
# ---------------------------------------------------------------------------
def smoothstep(edge0: float | np.ndarray, edge1: float | np.ndarray, x: np.ndarray) -> np.ndarray:
    denom = np.asarray(edge1 - edge0, dtype=np.float32)
    safe_denom = np.where(np.abs(denom) < 1e-8, np.where(denom < 0.0, -1e-8, 1e-8), denom)
    t = np.clip((x - edge0) / safe_denom, 0.0, 1.0)
    return (t * t * (3.0 - 2.0 * t)).astype(np.float32)


def smootherstep(edge0: float | np.ndarray, edge1: float | np.ndarray, x: np.ndarray) -> np.ndarray:
    denom = np.asarray(edge1 - edge0, dtype=np.float32)
    safe_denom = np.where(np.abs(denom) < 1e-8, np.where(denom < 0.0, -1e-8, 1e-8), denom)
    t = np.clip((x - edge0) / safe_denom, 0.0, 1.0)
    return (t * t * t * (t * (t * 6.0 - 15.0) + 10.0)).astype(np.float32)


def smin(a: np.ndarray, b: np.ndarray, k: float) -> np.ndarray:
    """Smooth minimum for organic blending of natural canyon/basin shapes."""
    h = np.clip(0.5 + 0.5 * (b - a) / max(1e-6, k), 0.0, 1.0)
    return (b * (1.0 - h) + a * h - k * h * (1.0 - h)).astype(np.float32)


def gaussian_blur_fft(arr: np.ndarray, sigma_px: float, periodic: bool = False) -> np.ndarray:
    """Fast exact Gaussian blur via FFT (supports both clamped reflect and periodic)."""
    if sigma_px <= 0.15:
        return arr.astype(np.float32, copy=True)
    h, w = arr.shape
    if not periodic:
        pad = min(max(8, int(math.ceil(sigma_px * 3.0))), min(h, w) // 2)
        work = np.pad(arr.astype(np.float32), pad, mode="reflect")
    else:
        pad = 0
        work = arr.astype(np.float32)
    wh, ww = work.shape
    fy = np.fft.fftfreq(wh)[:, None]
    fx = np.fft.rfftfreq(ww)[None, :]
    kernel = np.exp(-2.0 * (math.pi * sigma_px) ** 2 * (fx * fx + fy * fy)).astype(np.float32)
    out = np.fft.irfft2(np.fft.rfft2(work) * kernel, s=(wh, ww)).astype(np.float32)
    if pad > 0:
        return out[pad : pad + h, pad : pad + w]
    return out


def periodic_value_noise(
    shape: Tuple[int, int],
    freq_x: int,
    freq_y: int,
    rng: np.random.Generator,
    quintic: bool = True,
) -> np.ndarray:
    """Strictly periodic 2D value noise on [0, 1) with C2 quintic interpolation."""
    h, w = shape
    grid = rng.random((freq_y, freq_x), dtype=np.float32)
    u = (np.arange(w, dtype=np.float32) / float(w)) * float(freq_x)
    v = (np.arange(h, dtype=np.float32) / float(h)) * float(freq_y)
    ix0 = np.floor(u).astype(np.int32) % freq_x
    iy0 = np.floor(v).astype(np.int32) % freq_y
    ix1 = (ix0 + 1) % freq_x
    iy1 = (iy0 + 1) % freq_y
    fx = u - np.floor(u)
    fy = v - np.floor(v)
    if quintic:
        fx = fx * fx * fx * (fx * (fx * 6.0 - 15.0) + 10.0)
        fy = fy * fy * fy * (fy * (fy * 6.0 - 15.0) + 10.0)
    else:
        fx = fx * fx * (3.0 - 2.0 * fx)
        fy = fy * fy * (3.0 - 2.0 * fy)
    g00 = grid[iy0[:, None], ix0[None, :]]
    g10 = grid[iy0[:, None], ix1[None, :]]
    g01 = grid[iy1[:, None], ix0[None, :]]
    g11 = grid[iy1[:, None], ix1[None, :]]
    nx0 = g00 + (g10 - g00) * fx[None, :]
    nx1 = g01 + (g11 - g01) * fx[None, :]
    return (nx0 + (nx1 - nx0) * fy[:, None]).astype(np.float32)


def periodic_fbm(
    shape: Tuple[int, int],
    base_fx: int,
    base_fy: int,
    octaves: int,
    rng: np.random.Generator,
    persistence: float = 0.5,
    ridged: bool = False,
    lacunarity: int = 2,
) -> np.ndarray:
    """Strictly periodic multi-octave fBm or ridged multifractal in [0, 1]."""
    out = np.zeros(shape, dtype=np.float32)
    amp = 1.0
    amp_sum = 0.0
    fx, fy = base_fx, base_fy
    for _ in range(octaves):
        if fx >= shape[1] or fy >= shape[0]:
            break
        n = periodic_value_noise(shape, fx, fy, rng)
        if ridged:
            s = n * 2.0 - 1.0
            n = 1.0 - np.sqrt(s * s + 0.004)
            n = n * n
        out += n * amp
        amp_sum += amp
        amp *= persistence
        fx *= lacunarity
        fy *= lacunarity
    out /= max(1e-6, amp_sum)
    return out


def periodic_fft_noise(
    shape: Tuple[int, int],
    beta: float,
    rng: np.random.Generator,
    min_freq: float = 1.0,
    max_freq: float = 1024.0,
    aniso_x: float = 1.0,
    aniso_y: float = 1.0,
    angle_rad: float = 0.0,
) -> np.ndarray:
    """Strictly periodic spectral 1/f^beta noise normalized to mean=0, std=1."""
    h, w = shape
    fy = np.fft.fftfreq(h) * h
    fx = np.fft.rfftfreq(w) * w
    FX, FY = np.meshgrid(fx, fy)
    if abs(angle_rad) > 1e-6:
        ca, sa = math.cos(angle_rad), math.sin(angle_rad)
        RX = ca * FX - sa * FY
        RY = sa * FX + ca * FY
    else:
        RX, RY = FX, FY
    rad = np.sqrt((RX * aniso_x) ** 2 + (RY * aniso_y) ** 2).astype(np.float32)
    amp = np.zeros_like(rad)
    mask = (rad >= min_freq) & (rad <= max_freq)
    amp[mask] = (rad[mask] + 0.5) ** (-beta * 0.5)
    if min_freq > 1.0:
        amp *= smoothstep(min_freq * 0.7, min_freq * 1.35, rad)
    if max_freq < min(h, w) * 0.49:
        amp *= 1.0 - smoothstep(max_freq * 0.72, max_freq * 1.05, rad)
    phase = rng.uniform(0.0, 2.0 * math.pi, size=rad.shape).astype(np.float32)
    spec = amp * (np.cos(phase) + 1j * np.sin(phase))
    spec[0, 0] = 0.0
    out = np.fft.irfft2(spec, s=(h, w)).astype(np.float32)
    std = float(out.std())
    if std > 1e-8:
        out = (out - float(out.mean())) / std
    return out


def periodic_voronoi(
    shape: Tuple[int, int],
    cells_x: int,
    cells_y: int,
    rng: np.random.Generator,
    jitter: float = 0.85,
    warp_x: np.ndarray | None = None,
    warp_y: np.ndarray | None = None,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Strictly periodic (toroidal) 2D Voronoi returning (F1, F2 - F1, cell_id_hash)
    in normalized cell-unit distances. Fast pure-NumPy 3x3 neighborhood scan.
    """
    h, w = shape
    px_off = rng.uniform(0.5 - 0.5 * jitter, 0.5 + 0.5 * jitter, size=(cells_y, cells_x)).astype(np.float32)
    py_off = rng.uniform(0.5 - 0.5 * jitter, 0.5 + 0.5 * jitter, size=(cells_y, cells_x)).astype(np.float32)
    cell_val = rng.random((cells_y, cells_x), dtype=np.float32)

    u = (np.arange(w, dtype=np.float32) / float(w)) * float(cells_x)
    v = (np.arange(h, dtype=np.float32) / float(h)) * float(cells_y)
    U = np.broadcast_to(u[None, :], (h, w))
    V = np.broadcast_to(v[:, None], (h, w))
    if warp_x is not None:
        U = U + warp_x
    if warp_y is not None:
        V = V + warp_y

    ix = np.floor(U).astype(np.int32)
    iy = np.floor(V).astype(np.int32)
    fx = (U - ix).astype(np.float32)
    fy = (V - iy).astype(np.float32)

    d1 = np.full((h, w), 1e9, dtype=np.float32)
    d2 = np.full((h, w), 1e9, dtype=np.float32)
    cid = np.zeros((h, w), dtype=np.float32)

    for dy in (-1, 0, 1):
        ny = (iy + dy) % cells_y
        for dx in (-1, 0, 1):
            nx = (ix + dx) % cells_x
            rx = float(dx) + px_off[ny, nx] - fx
            ry = float(dy) + py_off[ny, nx] - fy
            dist2 = rx * rx + ry * ry
            closer1 = dist2 < d1
            closer2 = (~closer1) & (dist2 < d2)
            d2 = np.where(closer1, d1, np.where(closer2, dist2, d2))
            d1 = np.where(closer1, dist2, d1)
            cid = np.where(closer1, cell_val[ny, nx], cid)

    f1 = np.sqrt(np.maximum(0.0, d1))
    f2 = np.sqrt(np.maximum(0.0, d2))
    return f1, (f2 - f1), cid


def nonperiodic_fbm_world(
    wx: np.ndarray,
    wz: np.ndarray,
    base_scale: float,
    octaves: int,
    rng: np.random.Generator,
    persistence: float = 0.5,
    ridged: bool = False,
) -> np.ndarray:
    """World-space multi-octave value/ridged noise for the 20 km DEM."""
    h, w = wx.shape
    out = np.zeros((h, w), dtype=np.float32)
    amp = 1.0
    amp_sum = 0.0
    scale = base_scale
    for oct_i in range(octaves):
        grid = rng.random((256, 256), dtype=np.float32)
        ang = 0.6180339 * (oct_i + 1) * math.pi
        ca, sa = math.cos(ang), math.sin(ang)
        ox = float(rng.uniform(-500.0, 500.0))
        oz = float(rng.uniform(-500.0, 500.0))
        ux = (ca * wx - sa * wz) / scale + ox
        uz = (sa * wx + ca * wz) / scale + oz
        ix0 = np.floor(ux).astype(np.int32)
        iz0 = np.floor(uz).astype(np.int32)
        fx = (ux - ix0).astype(np.float32)
        fz = (uz - iz0).astype(np.float32)
        fx = fx * fx * fx * (fx * (fx * 6.0 - 15.0) + 10.0)
        fz = fz * fz * fz * (fz * (fz * 6.0 - 15.0) + 10.0)
        ix0m = ix0 & 255
        iz0m = iz0 & 255
        ix1m = (ix0 + 1) & 255
        iz1m = (iz0 + 1) & 255
        g00 = grid[iz0m, ix0m]
        g10 = grid[iz0m, ix1m]
        g01 = grid[iz1m, ix0m]
        g11 = grid[iz1m, ix1m]
        n = (g00 + (g10 - g00) * fx) * (1.0 - fz) + (g01 + (g11 - g01) * fx) * fz
        if ridged:
            s = n * 2.0 - 1.0
            n = 1.0 - np.sqrt(s * s + 0.008)
            n = n * n
        out += n * amp
        amp_sum += amp
        amp *= persistence
        scale *= 0.5
    return (out / max(1e-6, amp_sum)).astype(np.float32)


def dist_to_polyline_tapered(
    wx: np.ndarray,
    wz: np.ndarray,
    pts: List[Tuple[float, float, float]],
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Given polyline nodes (x, z, half_width_m), returns (dist_m, local_half_width_m)
    at every grid point so canyons widen/narrow & taper naturally at headwaters!
    """
    min_d2 = np.full(wx.shape, 1e18, dtype=np.float32)
    best_w = np.full(wx.shape, 300.0, dtype=np.float32)
    for (x0, z0, w0), (x1, z1, w1) in zip(pts[:-1], pts[1:]):
        dx = x1 - x0
        dz = z1 - z0
        seg_l2 = max(1e-3, dx * dx + dz * dz)
        t = np.clip(((wx - x0) * dx + (wz - z0) * dz) / seg_l2, 0.0, 1.0)
        px = x0 + t * dx
        pz = z0 + t * dz
        d2 = (wx - px) ** 2 + (wz - pz) ** 2
        closer = d2 < min_d2
        min_d2 = np.where(closer, d2, min_d2)
        best_w = np.where(closer, w0 + (w1 - w0) * t, best_w)
    return np.sqrt(min_d2), best_w


def srgb_to_linear(c: np.ndarray) -> np.ndarray:
    """Exact IEC 61966-2-1 sRGB [0,1] -> Linear [0,1]."""
    return np.where(c <= 0.04045, c / 12.92, np.power(np.maximum((c + 0.055) / 1.055, 0.0), 2.4))


def linear_to_srgb(c: np.ndarray) -> np.ndarray:
    """Exact IEC 61966-2-1 Linear [0,1] -> sRGB [0,1]."""
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1.0 / 2.4) - 0.055)


def height_to_opengl_normal(h_field: np.ndarray, strength: float, periodic: bool = True) -> np.ndarray:
    """
    Compute OpenGL tangent-space normal map (uint8 RGB) from float heightfield.
    Matches Godot `hint_normal` (`normal_map_invert_y=false`) and existing
    `tatooine_sand_n.jpg` / `tatooine_sandstone_n.jpg`:
      R = -dH/dx (bright on slopes facing +X right)
      G = +dH/dy_img (bright on slopes facing +Y_opengl / -V top)
      B = +1.0
    """
    if periodic:
        def roll(a: np.ndarray, dy: int, dx: int) -> np.ndarray:
            return np.roll(np.roll(a, dy, axis=0), dx, axis=1)
        dh_dx = (
            3.0 * (roll(h_field, 1, -1) - roll(h_field, 1, 1))
            + 10.0 * (roll(h_field, 0, -1) - roll(h_field, 0, 1))
            + 3.0 * (roll(h_field, -1, -1) - roll(h_field, -1, 1))
        ) * (1.0 / 32.0)
        dh_dy = (
            3.0 * (roll(h_field, -1, 1) - roll(h_field, 1, 1))
            + 10.0 * (roll(h_field, -1, 0) - roll(h_field, 1, 0))
            + 3.0 * (roll(h_field, -1, -1) - roll(h_field, 1, -1))
        ) * (1.0 / 32.0)
    else:
        dh_dy, dh_dx = np.gradient(h_field)

    nx = -dh_dx * strength
    ny = +dh_dy * strength
    nz = np.ones_like(nx, dtype=np.float32)
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    nx *= inv_l
    ny *= inv_l
    nz *= inv_l

    rgb = np.stack([nx * 0.5 + 0.5, ny * 0.5 + 0.5, nz * 0.5 + 0.5], axis=-1)
    return np.clip(np.round(rgb * 255.0), 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# PART 1: 20 km x 20 km Natural Utah Canyonlands / Wadi Rum / BF2 Geonosis DEM
# ---------------------------------------------------------------------------
def build_geonosis_dem(
    rng: np.random.Generator,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, List[Tuple[float, float, float, float]]]:
    """
    Constructs an organic, non-symmetric 1024x1024 Geonosis DEM in meters:
    - Natural Monument Valley / Canyonlands mesa archipelago & wide braided
      desert valleys (~40% broad alkali valleys, ~60% towering stepped mesas,
      eroded canyon rim escarpments & spire ridges up to +325 m!).
    - Asymmetric sinuous desert canyon gorge network (ZERO radial spiderweb!).
    - Organic eroded Trippa Hive amphitheater battle basin (ZERO square box!)
      preserving exact Republic Assault Ridge, Trippa Flats, CIS Basin, and
      monumental flanking canyon walls.
    """
    t0 = time.perf_counter()
    print("[1/3] Generating 20 km x 20 km Natural Geonosis Canyonlands DEM (1024x1024)...")

    xs = np.linspace(ORIGIN_X, ORIGIN_X + WORLD_SIZE, DEM_SIZE, dtype=np.float32)
    zs = np.linspace(ORIGIN_Z, ORIGIN_Z + WORLD_SIZE, DEM_SIZE, dtype=np.float32)
    WX, WZ = np.meshgrid(xs, zs)  # row 0 = North (z=-10600), row 1023 = South (z=+9400)

    # Multi-scale tectonic & geological domain warps (creates genuine meandering escarpments & headlands!)
    w1_x = (nonperiodic_fbm_world(WX, WZ, 3800.0, 4, rng, 0.52) - 0.5) * 2600.0
    w1_z = (nonperiodic_fbm_world(WX + 2310.0, WZ - 1870.0, 3800.0, 4, rng, 0.52) - 0.5) * 2600.0
    w2_x = (nonperiodic_fbm_world(WX - 940.0, WZ + 1410.0, 1100.0, 4, rng, 0.54) - 0.5) * 680.0
    w2_z = (nonperiodic_fbm_world(WX + 1620.0, WZ + 830.0, 1100.0, 4, rng, 0.54) - 0.5) * 680.0
    WXw = WX + w1_x + w2_x * 0.65
    WZw = WZ + w1_z + w2_z * 0.65

    # 1. Natural Wadi Rum / Utah Canyonlands Mesa Archipelago & Broad Braided Desert Valleys!
    # Large-scale continental plateau vs broad valley floor field (40% open valley, 60% stepped mesas!)
    continent = nonperiodic_fbm_world(WXw, WZw, 6200.0, 5, rng, 0.54)
    # Isolated Monument Valley / Trippa Hive flat-topped buttes & eroded promontories
    butte_field = nonperiodic_fbm_world(WX + w2_x * 1.1, WZ + w2_z * 1.1, 2300.0, 5, rng, 0.52)
    # Dendritic fractal canyon dissection: ridged valleys carve crooked side canyons & jagged rims!
    canyon_ridge = nonperiodic_fbm_world(WXw * 1.12, WZw * 1.12, 2600.0, 5, rng, 0.54, ridged=True)
    # Secondary rugged slot-canyon & badlands spire dissection
    badland_ridge = nonperiodic_fbm_world(WX + w2_x * 0.8, WZ + w2_z * 0.8, 920.0, 4, rng, 0.55, ridged=True)
    fine_crag = nonperiodic_fbm_world(WX, WZ, 230.0, 4, rng, 0.54, ridged=True)

    # Unified Geological Uplift for the Natural Canyon Amphitheater Flanking the Battle Basin!
    # Instead of stamping separate round ellipses on top, we bias the continuous continental
    # geology field itself so East (+1400,-600), West (-1400,-600), and North (z < -1750) walls
    # emerge 100% naturally from the EXACT SAME dendritic Canyonlands rock formations & mesas!
    u_wx = WX + w2_x * 0.65
    u_wz = WZ + w2_z * 0.65
    # Broad natural tectonic horseshoe uplift framing East, West & North of Trippa Hive (leaving South open!)
    r_east_flank = np.exp(-((u_wx - 2100.0) / 1350.0) ** 2) * np.exp(-((u_wz + 650.0) / 1950.0) ** 2)
    r_west_flank = np.exp(-((u_wx + 2150.0) / 1400.0) ** 2) * np.exp(-((u_wz + 600.0) / 1950.0) ** 2)
    r_north_wall = np.exp(-((u_wx) / 2400.0) ** 2) * np.exp(-((u_wz + 2850.0) / 1250.0) ** 2)
    horseshoe_uplift = np.clip(np.maximum(np.maximum(r_east_flank, r_west_flank), r_north_wall * 1.12), 0.0, 1.0)

    # Dissect high mesas with authentic sinuous dendritic Canyonlands gorges!
    # Dampen dendritic slot cutting right inside the immediate inner amphitheater cliff shoulders so walls stand tall
    slot_damp = 1.0 - 0.58 * np.exp(-((WX) / 2200.0) ** 2) * np.exp(-((WZ + 1100.0) / 1700.0) ** 2)
    dendritic_slot = smoothstep(0.60, 0.91, canyon_ridge) * slot_damp
    tributary_slot = smoothstep(0.66, 0.94, badland_ridge) * smoothstep(0.32, 0.68, continent) * slot_damp

    # Mesa elevation field: wide red-rock valley pediments (-140..-95m) rising steeply into
    # colossal flat-topped mesas (+80..+260m) and jagged spire massifs (+260..+330m)!
    mesa_base = continent * 0.66 + butte_field * 0.34 + horseshoe_uplift * 0.30
    mesa_plate = smoothstep(0.39, 0.55, mesa_base)
    upper_tier = smoothstep(0.57, 0.73, mesa_base)
    spire_tier = smoothstep(0.68, 0.88, mesa_base) * np.power(np.maximum(0.0, badland_ridge), 1.35)

    valley_floor = -142.0 + (continent - 0.35) * 40.0 + (butte_field - 0.5) * 28.0
    mesa_elev = (
        valley_floor
        + mesa_plate * 182.0
        + upper_tier * 138.0
        + spire_tier * 148.0
        + (butte_field - 0.45) * 62.0 * mesa_plate
    )

    gorge_floor = -158.0 + (continent - 0.5) * 24.0
    slot_cut = np.clip(dendritic_slot * 0.94 + tributary_slot * 0.48, 0.0, 1.0)
    outer_h = mesa_elev * (1.0 - slot_cut) + gorge_floor * slot_cut

    # 2. One Grand Asymmetric Sinuous Canyon River + 3 Organic Tapering Tributaries
    #    (Like the Green River in Labyrinth Gorge — heavily warped, ZERO radial spokes!)
    river_paths = [
        # Grand Trippa Rift Canyon: meanders asymmetrically from NNE -> sweeps east of Trippa -> loops SSW!
        (
            [(6400, -10600, 520), (4900, -8300, 410), (5700, -6100, 340), (3800, -4500, 380),
             (2650, -3050, 320), (3150, -1550, 310), (2650, -250, 350), (3100, 1350, 440),
             (1750, 3050, 400), (2100, 4950, 460), (-450, 6650, 540), (-2600, 8250, 620), (-3900, 9500, 700)],
            -162.0,
        ),
        # Western Wadi Rum Broad Dry-Wash Valley: flows naturally from WNW past West Flank & exits SW!
        (
            [(-10200, -5800, 740), (-7800, -4400, 580), (-5600, -5100, 460), (-3950, -3100, 480),
             (-2950, -1750, 390), (-2650, -350, 350), (-3350, 1250, 460), (-5200, 2500, 560),
             (-7600, 1800, 620), (-10200, 3600, 720)],
            -154.0,
        ),
        # Northern Outer Labyrinth Gorge: winding slot behind the Northern Cliff Amphitheater!
        (
            [(-850, -3550, 210), (-1550, -4750, 270), (-620, -6150, 310), (-1850, -7800, 360),
             (-950, -9300, 420), (-2200, -10600, 480)],
            -158.0,
        ),
        # Eastern Outer Badlands Tributary: branches off the Grand Rift eastward into towering red mesas!
        (
            [(3050, 1250, 280), (4700, 450, 340), (6500, 1550, 380), (8300, 400, 440), (10200, -900, 520)],
            -156.0,
        ),
        # Southern Republic Staging Approach Valley: broad sweeping pediment opening south-southeast!
        (
            [(140, 1050, 520), (-480, 2450, 620), (480, 4200, 680), (2600, 6400, 740), (4900, 9500, 840)],
            -118.0,
        ),
    ]

    rw_x = WX + w2_x * 0.90 + w1_x * 0.16
    rw_z = WZ + w2_z * 0.90 + w1_z * 0.16
    for pts, r_floor in river_paths:
        d_riv, w_riv = dist_to_polyline_tapered(rw_x, rw_z, pts)
        w_eff = w_riv * (0.78 + 0.44 * butte_field)
        carve_t = smoothstep(w_eff * 0.42, w_eff * 1.95, d_riv)
        r_target = r_floor + (continent - 0.5) * 16.0
        outer_h = np.minimum(outer_h, r_target + (outer_h - r_target) * carve_t)

    # 3. Utah / Geonosis Stepped Sedimentary Cliff Terracing (Flat-Topped Mesas & Benches!)
    tect_dip = (WX * 0.0048 - WZ * 0.0036) + (continent - 0.5) * 48.0 + (butte_field - 0.5) * 26.0
    h_rel = outer_h + tect_dip
    step1 = 56.0
    p1 = (h_rel / step1) - np.floor(h_rel / step1)
    terrace1 = (np.floor(h_rel / step1) + smoothstep(0.0, 0.34, p1) * 0.78 + p1 * 0.22) * step1

    step2 = 24.0
    p2 = (h_rel / step2) - np.floor(h_rel / step2)
    terrace2 = (np.floor(h_rel / step2) + smoothstep(0.0, 0.32, p2) * 0.70 + p2 * 0.30) * step2

    terraced_h = (terrace1 * 0.68 + terrace2 * 0.32) - tect_dip
    terrace_mask = smoothstep(-95.0, -25.0, outer_h) * (0.62 + 0.30 * smoothstep(0.25, 0.75, butte_field))
    outer_h = outer_h * (1.0 - terrace_mask) + terraced_h * terrace_mask

    # Boost dramatic outer Monument Valley mesas & Geonosian spire ridges cleanly up to +320..+330 m
    dist_c = np.sqrt((WX - CENTER_X) ** 2 + (WZ - CENTER_Z) ** 2)
    outer_h += smoothstep(1800.0, 5600.0, dist_c) * smoothstep(15.0, 175.0, outer_h) * (54.0 + 44.0 * badland_ridge)
    # Add fine rocky crags exclusively to steep canyon cliffs & eroded rims
    gy0, gx0 = np.gradient(outer_h, WORLD_SIZE / float(DEM_SIZE - 1))
    sl0 = np.sqrt(gx0 * gx0 + gy0 * gy0)
    outer_h += (fine_crag - 0.45) * 24.0 * smoothstep(0.09, 0.38, sl0)

    # 4. Sculpt the Organic Eroded Trippa Hive Battle Amphitheater Around (0, -600)!
    flank_n = nonperiodic_fbm_world(WX, WZ, 780.0, 4, rng, 0.54)
    bf_broad = nonperiodic_fbm_world(WX, WZ, 520.0, 3, rng, 0.50)
    bf_du = WX * 0.80 + WZ * 0.60
    bf_dv = -WX * 0.60 + WZ * 0.80
    bf_dunes = nonperiodic_fbm_world(bf_du * 1.35, bf_dv * 0.55, 250.0, 3, rng, 0.48)
    bf_fine = nonperiodic_fbm_world(WX, WZ, 125.0, 2, rng, 0.50)

    # --- Zone A: Central Trippa Flats Dust Valley (z = -750 .. +180, x = -950 .. +950) ---
    # Target y ~ -132 .. -112 m (at (0, -150) ~ -125 m)
    trippa_base_y = (
        -123.5
        + (bf_broad - 0.5) * 9.0
        + (bf_dunes - 0.5) * 5.0
        + (bf_fine - 0.5) * 2.0
        + np.clip((WX / 1060.0) ** 2, 0.0, 1.0) * 5.8
    )

    # Shallow braided dry arroyo channels curving diagonally across Trippa Flats (-3..-5.5 m gentle banks)
    a_wx = WX + (bf_fine - 0.5) * 75.0
    a_wz = WZ + (bf_broad - 0.5) * 75.0
    d_arr1, w_arr1 = dist_to_polyline_tapered(
        a_wx, a_wz, [(920, -760, 42), (480, -490, 55), (140, -310, 62), (-140, -90, 58), (-460, 65, 52), (-860, 210, 44)]
    )
    d_arr2, w_arr2 = dist_to_polyline_tapered(
        a_wx, a_wz, [(-790, -780, 38), (-440, -540, 48), (-220, -270, 50), (-140, -90, 45)]
    )
    d_arr3, w_arr3 = dist_to_polyline_tapered(
        a_wx, a_wz, [(580, -160, 34), (240, -45, 42), (-60, 125, 45), (-480, 230, 38)]
    )
    arroyo_carve = (
        4.4 * (1.0 - smoothstep(w_arr1 * 0.45, w_arr1 * 1.9, d_arr1))
        + 3.2 * (1.0 - smoothstep(w_arr2 * 0.45, w_arr2 * 1.9, d_arr2))
        + 2.6 * (1.0 - smoothstep(w_arr3 * 0.45, w_arr3 * 1.9, d_arr3))
    )
    trippa_y = trippa_base_y - np.minimum(arroyo_carve, 5.4)

    # --- Zone B: South Republic Forward Assault Ridge (z = +200 .. +900, x = -700 .. +700) ---
    # Target y ~ -95 .. -70 m (at (0, +450) ~ -83 m)
    rep_ramp = smoothstep(105.0, 330.0, WZ)
    rep_step2 = smoothstep(550.0, 760.0, WZ)
    rep_ridge_y = (
        -89.5
        + rep_ramp * 5.0
        + rep_step2 * 9.5
        + (bf_broad - 0.5) * 5.2
        + (bf_fine - 0.5) * 1.6
        + np.clip((np.abs(WX) / 780.0) ** 2, 0.0, 1.0) * 4.8
    )

    # --- Zone C: North CIS Hardcell & Core Ship Staging Basin (z = -1700 .. -780, x = -1100 .. +1100) ---
    # Target y ~ -118 .. -95 m (at (0, -1100) ~ -106 m)
    cis_step1 = smoothstep(-740.0, -940.0, WZ)
    cis_step2 = smoothstep(-1300.0, -1540.0, WZ)
    cis_basin_y = (
        -113.0
        + cis_step1 * 6.5
        + cis_step2 * 8.0
        + (bf_broad - 0.5) * 5.8
        + (bf_fine - 0.5) * 1.8
        + np.clip((np.abs(WX) / 1220.0) ** 2, 0.0, 1.0) * 4.5
    )

    w_rep_z = smoothstep(95.0, 310.0, WZ)
    w_cis_z = smoothstep(-710.0, -920.0, WZ)
    bf_floor_y = trippa_y * (1.0 - w_rep_z) + rep_ridge_y * w_rep_z
    bf_floor_y = bf_floor_y * (1.0 - w_cis_z) + cis_basin_y * w_cis_z

    # ORGANIC ERODED AMPHITHEATER SDF (heavily scalloped geological rim, ZERO square box, ZERO smooth egg ring!)
    # Strong fractal cliff-alcove perturbation along perimeter -> authentic jagged eroded canyon embayments!
    perim_warp = smoothstep(650.0, 1250.0, np.sqrt(WX * WX + (WZ + 520.0) ** 2))
    ow_x = WX + (flank_n - 0.5) * 340.0 * perim_warp + (fine_crag - 0.5) * 140.0 * perim_warp
    ow_z = WZ + (butte_field - 0.5) * 340.0 * perim_warp + (bf_broad - 0.5) * 120.0 * perim_warp

    # Broad organic valley lobes covering exact tactical rectangles cleanly inside natural canyon walls:
    #   CIS Basin:    x=-1100..+1100, z=-1700..-780
    #   Trippa Flats: x=-950..+950,   z=-750..+180
    #   Rep. Ridge:   x=-700..+700,   z=+200..+900 (opens gently southward into Republic Approach Valley!)
    sdf_cis = np.sqrt((ow_x / 1210.0) ** 2 + ((ow_z + 1240.0) / 590.0) ** 2) - 1.0
    sdf_trippa = np.sqrt(((ow_x - 15.0) / 1080.0) ** 2 + ((ow_z + 290.0) / 640.0) ** 2) - 1.0
    sdf_rep = np.sqrt(((ow_x + 10.0) / 840.0) ** 2 + ((ow_z - 540.0) / 560.0) ** 2) - 1.0

    sdf_basin = smin(smin(sdf_cis, sdf_trippa, 0.28), sdf_rep, 0.28)
    # Use a wider natural talus fade on the South (z > +820) so Republic Ridge transitions seamlessly southward
    south_fade_w = 0.22 + 0.36 * smoothstep(680.0, 1150.0, WZ)
    bf_mask = smootherstep(south_fade_w, -0.06, sdf_basin)

    h_m = outer_h * (1.0 - bf_mask) + bf_floor_y * bf_mask

    # 6. Realistic Clustered Artillery & Orbital Bombardment Craters across Trippa Flats!
    #    (Natural battle-line clusters instead of uniform polka dots!)
    craters: List[Tuple[float, float, float, float]] = [
        # Main central Republic-vs-CIS clash line clusters (z = -580 .. -80)
        (-285.0, -395.0, 60.0, 4.3),
        (-215.0, -445.0, 34.0, 2.7),
        (335.0, -235.0, 54.0, 3.9),
        (405.0, -290.0, 32.0, 2.4),
        (-135.0, -545.0, 46.0, 3.4),
        (195.0, -615.0, 50.0, 3.6),
        (-485.0, -145.0, 56.0, 4.0),
        (480.0, -475.0, 48.0, 3.5),
        (135.0, -50.0, 40.0, 3.0),
        (-315.0, 30.0, 44.0, 3.2),
        (600.0, -120.0, 48.0, 3.5),
        (-585.0, -435.0, 46.0, 3.3),
        # Sparse CIS bombardment scars in Northern Basin
        (-210.0, -965.0, 42.0, 2.8),
        (365.0, -1045.0, 46.0, 3.0),
    ]
    # Add 22 smaller irregular mortar craters biased near the clash arcs
    cluster_centers = [(-320, -320), (290, -310), (-110, -520), (420, -160), (-480, -210), (140, -120)]
    for i in range(22):
        ccx, ccz = cluster_centers[i % len(cluster_centers)]
        cx = float(ccx + rng.normal(0.0, 145.0))
        cz = float(ccz + rng.normal(0.0, 115.0))
        if abs(cx) > 780.0 or cz < -720.0 or cz > 140.0:
            continue
        if math.hypot(cx - 0.0, cz + 150.0) < 55.0:
            continue
        rad = float(rng.uniform(16.0, 36.0))
        dep = float(rng.uniform(1.4, 2.8))
        craters.append((cx, cz, rad, dep))

    for cx, cz, rad, dep in craters:
        r = np.sqrt((WX - cx) ** 2 + (WZ - cz) ** 2)
        rn = r / rad
        active = rn < 1.85
        if not np.any(active):
            continue
        r_a = rn[active]
        bowl = -dep * np.power(np.clip(1.0 - r_a * r_a, 0.0, 1.0), 1.35)
        rim = (dep * 0.26) * np.exp(-((r_a - 1.06) / 0.28) ** 2)
        h_m[active] += (bowl + rim) * bf_mask[active]

    # 7. Vectorized Thermal Talus Relaxation & D8 Hydraulic Gully Erosion
    print("    Running vectorized thermal talus & D8 hydraulic gully erosion...")
    cell_m = WORLD_SIZE / float(DEM_SIZE - 1)
    erode_prot = 1.0 - 0.88 * bf_mask
    talus_thresh = cell_m * 1.16

    for _ in range(10):
        dh_n = h_m - np.roll(h_m, 1, axis=0)
        dh_s = h_m - np.roll(h_m, -1, axis=0)
        dh_w = h_m - np.roll(h_m, 1, axis=1)
        dh_e = h_m - np.roll(h_m, -1, axis=1)
        dh_n[0, :] = 0.0
        dh_s[-1, :] = 0.0
        dh_w[:, 0] = 0.0
        dh_e[:, -1] = 0.0
        ex_n = np.maximum(0.0, dh_n - talus_thresh)
        ex_s = np.maximum(0.0, dh_s - talus_thresh)
        ex_w = np.maximum(0.0, dh_w - talus_thresh)
        ex_e = np.maximum(0.0, dh_e - talus_thresh)
        loss = (ex_n + ex_s + ex_w + ex_e) * 0.14 * erode_prot
        dep = np.zeros_like(h_m)
        dep[1:, :] += ex_n[:-1, :] * 0.14 * erode_prot[:-1, :]
        dep[:-1, :] += ex_s[1:, :] * 0.14 * erode_prot[1:, :]
        dep[:, 1:] += ex_w[:, :-1] * 0.14 * erode_prot[:, :-1]
        dep[:, :-1] += ex_e[:, 1:] * 0.14 * erode_prot[:, 1:]
        h_m = h_m - loss + dep

    # D8 hydrological flow accumulation
    h_flow = gaussian_blur_fft(h_m, 1.3, periodic=False)
    n_offsets = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0),
                 (-1, -1, 1.4142), (-1, 1, 1.4142), (1, -1, 1.4142), (1, 1, 1.4142)]
    best_slope = np.zeros((DEM_SIZE, DEM_SIZE), dtype=np.float32)
    idx_grid = np.arange(DEM_SIZE * DEM_SIZE, dtype=np.int32).reshape(DEM_SIZE, DEM_SIZE)
    receiver = idx_grid.copy()
    for dy, dx, dist_f in n_offsets:
        ny0, ny1 = max(0, -dy), DEM_SIZE - max(0, dy)
        nx0, nx1 = max(0, -dx), DEM_SIZE - max(0, dx)
        sy0, sy1 = max(0, dy), DEM_SIZE - max(0, -dy)
        sx0, sx1 = max(0, dx), DEM_SIZE - max(0, -dx)
        slp = (h_flow[ny0:ny1, nx0:nx1] - h_flow[sy0:sy1, sx0:sx1]) / dist_f
        better = slp > best_slope[ny0:ny1, nx0:nx1]
        best_slope[ny0:ny1, nx0:nx1] = np.where(better, slp, best_slope[ny0:ny1, nx0:nx1])
        receiver[ny0:ny1, nx0:nx1] = np.where(better, idx_grid[sy0:sy1, sx0:sx1], receiver[ny0:ny1, nx0:nx1])

    rec_flat = receiver.ravel()
    flow = np.ones(DEM_SIZE * DEM_SIZE, dtype=np.float32)
    cur = np.ones(DEM_SIZE * DEM_SIZE, dtype=np.float32)
    has_down = rec_flat != np.arange(DEM_SIZE * DEM_SIZE, dtype=np.int32)
    for _ in range(96):
        moved = cur * has_down
        if float(moved.max()) < 0.05:
            break
        nxt = np.bincount(rec_flat, weights=moved, minlength=DEM_SIZE * DEM_SIZE).astype(np.float32)
        nxt = np.where(has_down, nxt, 0.0)
        flow += nxt
        cur = nxt
    flow_2d = flow.reshape(DEM_SIZE, DEM_SIZE)
    drainage_01 = np.clip(np.log1p(np.maximum(0.0, flow_2d - 1.0)) / 6.2, 0.0, 1.0).astype(np.float32)
    drainage_soft = np.clip(gaussian_blur_fft(drainage_01, 1.2, periodic=False), 0.0, 1.0)

    gy, gx = np.gradient(h_m, cell_m)
    slope_mag = np.sqrt(gx * gx + gy * gy)
    incision = (np.maximum(0.0, drainage_soft) ** 1.45) * smoothstep(0.05, 0.44, slope_mag) * 19.0 * erode_prot
    incision += (np.maximum(0.0, drainage_soft) ** 1.85) * 1.8 * bf_mask * (1.0 - smoothstep(-100.0, -78.0, h_m))
    h_m -= incision

    # 8. Smooth Perimeter Tapering (outermost 3% softly calmed for seamless horizon skirt)
    u_edge = np.minimum(np.linspace(0.0, 1.0, DEM_SIZE), np.linspace(1.0, 0.0, DEM_SIZE))[None, :]
    v_edge = np.minimum(np.linspace(0.0, 1.0, DEM_SIZE), np.linspace(1.0, 0.0, DEM_SIZE))[:, None]
    border_keep = smoothstep(0.0, 0.032, np.minimum(u_edge, v_edge)).astype(np.float32)
    h_border_smooth = gaussian_blur_fft(h_m, 14.0, periodic=False)
    h_m = h_border_smooth * (1.0 - border_keep) + h_m * border_keep
    h_m = np.clip(h_m, H_MIN + 4.0, H_MAX - 8.0).astype(np.float32)

    # 9. Multi-Scale Cavity AO [0, 1] for DEM Channel B
    blur_s = gaussian_blur_fft(h_m, 2.5, periodic=False)
    blur_m = gaussian_blur_fft(h_m, 10.0, periodic=False)
    blur_l = gaussian_blur_fft(h_m, 34.0, periodic=False)
    diff_s = (h_m - blur_s) / 10.0
    diff_m = (h_m - blur_m) / 38.0
    diff_l = (h_m - blur_l) / 98.0
    cav_raw = 0.52 + 0.22 * np.tanh(diff_s * 1.4) + 0.18 * np.tanh(diff_m * 1.25) + 0.12 * np.tanh(diff_l * 1.1)
    cav_raw -= drainage_soft * 0.13 * (1.0 - smoothstep(-35.0, 55.0, h_m))
    cavity_ao = np.clip(cav_raw, 0.04, 0.98).astype(np.float32)

    # 10. Encode RealWorldTerrain 16-bit RGBA PNG (R=hi8, G=lo8, B=cavity_ao, A=255)
    h01 = np.clip((h_m - H_MIN) / H_SPAN, 0.0, 1.0)
    h16 = np.clip(np.round(h01 * 65535.0), 0, 65535).astype(np.uint16)
    dem_rgba = np.empty((DEM_SIZE, DEM_SIZE, 4), dtype=np.uint8)
    dem_rgba[:, :, 0] = (h16 >> 8).astype(np.uint8)
    dem_rgba[:, :, 1] = (h16 & 0xFF).astype(np.uint8)
    dem_rgba[:, :, 2] = np.clip(np.round(cavity_ao * 255.0), 0, 255).astype(np.uint8)
    dem_rgba[:, :, 3] = 255

    DEM_DIR.mkdir(parents=True, exist_ok=True)
    dem_out = DEM_DIR / "geonosis_dem_h16.png"
    Image.fromarray(dem_rgba, mode="RGBA").save(dem_out, format="PNG", compress_level=6)
    print(f"    Saved {dem_out} ({dem_out.stat().st_size / 1024:.1f} KB) in {time.perf_counter() - t0:.2f}s")
    print(f"    Height range: min={h_m.min():.2f} m, max={h_m.max():.2f} m, mean={h_m.mean():.2f} m")
    print(f"    Cavity AO percentiles [1,25,50,75,99]: {np.round(np.percentile(cavity_ao, [1,25,50,75,99]), 3)}")
    return h_m, cavity_ao, drainage_soft, craters


# ---------------------------------------------------------------------------
# PART 2: 2048x2048 Photographic Geonosis Satellite Macro Albedo
# ---------------------------------------------------------------------------
def build_geonosis_macro_albedo(
    h_1024: np.ndarray,
    cav_1024: np.ndarray,
    drain_1024: np.ndarray,
    craters: List[Tuple[float, float, float, float]],
    rng: np.random.Generator,
) -> np.ndarray:
    """
    Synthesizes a 2048x2048 orbital satellite photograph of Geonosis directly
    from the DEM geometry (Utah Canyonlands / Wadi Rum / BF2 2017 palette):
      - Sun-baked burnt-terracotta / rust-ochre plains (~168, 96, 56)
      - Paler sun-bleached alkali dust basins & braided washes (~195, 134, 86)
      - Deep ironstone dark-umber cliff fissures & canyon shadows (~64, 30, 18)
      - Stratified rust-crimson / ochre mesa bands & weathered desert pavement
      - Natural scorched blast craters in the combat plain
    """
    t0 = time.perf_counter()
    print("[2/3] Generating 2048x2048 Photographic Geonosis Satellite Macro Albedo...")

    def up2k(a: np.ndarray) -> np.ndarray:
        im = Image.fromarray(a.astype(np.float32), mode="F")
        return np.array(im.resize((MACRO_SIZE, MACRO_SIZE), resample=Image.Resampling.BICUBIC), dtype=np.float32)

    h_2k = up2k(h_1024)
    cav_2k = np.clip(up2k(cav_1024), 0.0, 1.0)
    drain_2k = np.clip(up2k(drain_1024), 0.0, 1.0)

    u_c = (np.arange(MACRO_SIZE, dtype=np.float32) + 0.5) / float(MACRO_SIZE)
    xs = ORIGIN_X + u_c * WORLD_SIZE
    zs = ORIGIN_Z + u_c * WORLD_SIZE
    WX, WZ = np.meshgrid(xs, zs)

    cell_2k = WORLD_SIZE / float(MACRO_SIZE)  # ~9.77 m/px
    gy, gx = np.gradient(h_2k, cell_2k)
    slope = np.sqrt(gx * gx + gy * gy)
    steep = slope / np.sqrt(1.0 + slope * slope)

    # Multi-scale natural orbital geological variation
    geo_broad = nonperiodic_fbm_world(WX, WZ, 2800.0, 4, rng, 0.52)
    geo_med = nonperiodic_fbm_world(WX + 910.0, WZ - 1420.0, 680.0, 4, rng, 0.54)
    geo_crag = nonperiodic_fbm_world(WX - 320.0, WZ + 780.0, 180.0, 4, rng, 0.55, ridged=True)
    # Sweeping SW-to-NE aeolian alkali dust plumes across valleys & mesas
    wind_u = WX * 0.80 + WZ * 0.60
    wind_v = -WX * 0.60 + WZ * 0.80
    wind_plume = nonperiodic_fbm_world(wind_u * 0.36, wind_v * 1.95, 420.0, 4, rng, 0.52)
    fine_speck = periodic_fft_noise((MACRO_SIZE, MACRO_SIZE), beta=1.15, rng=rng, min_freq=45.0, max_freq=920.0)
    micro_erosion = periodic_fft_noise((MACRO_SIZE, MACRO_SIZE), beta=1.75, rng=rng, min_freq=18.0, max_freq=460.0)

    # Authentic BF2 (2017) Geonosis Mineral Palette (sRGB 0..1, ZERO neon orange!)
    c_plain = np.array([168.0, 96.0, 56.0], dtype=np.float32) / 255.0        # Sun-baked burnt-terracotta plain
    c_alkali = np.array([195.0, 134.0, 86.0], dtype=np.float32) / 255.0      # Sun-bleached alkali dust basin
    c_alkali_hi = np.array([214.0, 158.0, 108.0], dtype=np.float32) / 255.0  # Dry braided alkali wash silt
    c_rust = np.array([142.0, 62.0, 36.0], dtype=np.float32) / 255.0         # Rust-crimson sandstone
    c_sienna = np.array([124.0, 62.0, 38.0], dtype=np.float32) / 255.0       # Talus iron-sienna scree
    c_ochre_cap = np.array([186.0, 120.0, 74.0], dtype=np.float32) / 255.0   # Sunlit ochre mesa caprock
    c_pavement = np.array([138.0, 76.0, 48.0], dtype=np.float32) / 255.0     # Weathered desert pavement on plateaus
    c_umber = np.array([64.0, 30.0, 18.0], dtype=np.float32) / 255.0         # Deep ironstone dark-umber fissure
    c_shadow = np.array([44.0, 20.0, 13.0], dtype=np.float32) / 255.0        # Deep canyon cliff shadow
    c_scorch = np.array([60.0, 30.0, 20.0], dtype=np.float32) / 255.0        # Scorched blast crater earth

    # 1. Valley Plains & Sun-Bleached Alkali Dust Basins (clean, open, wind-swept!)
    lowland = 1.0 - smoothstep(-95.0, -25.0, h_2k)
    alkali_w = np.clip(
        lowland * (0.42 * smoothstep(0.30, 0.78, wind_plume) + 0.42 * smoothstep(0.32, 0.74, geo_broad) + 0.30 * drain_2k),
        0.0,
        0.92,
    )
    alb = c_plain[None, None, :] * (1.0 - alkali_w[:, :, None]) + c_alkali[None, None, :] * alkali_w[:, :, None]

    # Subtle warm rust-terracotta alluvial soil patches in valleys
    rust_patch = smoothstep(0.42, 0.78, geo_med * 0.65 + (1.0 - wind_plume) * 0.35) * lowland
    alb = alb * (1.0 - rust_patch[:, :, None] * 0.28) + c_rust[None, None, :] * (rust_patch[:, :, None] * 0.28)

    # 2. Crisp Braided Dry-Wash Desert Riverbeds (like real Canyonlands satellite imagery!)
    braid = nonperiodic_fbm_world(WX * 1.5, WZ * 1.5, 140.0, 3, rng, 0.55, ridged=True)
    wash_w = np.clip(smoothstep(0.24, 0.68, drain_2k) * (1.0 - smoothstep(0.16, 0.38, steep)), 0.0, 1.0)
    silt_w = wash_w * smoothstep(0.28, 0.76, braid)
    gravel_bar = wash_w * (1.0 - smoothstep(0.22, 0.62, braid)) * 0.48
    alb = alb * (1.0 - silt_w[:, :, None] * 0.72) + c_alkali_hi[None, None, :] * (silt_w[:, :, None] * 0.72)
    alb = alb * (1.0 - gravel_bar[:, :, None] * 0.42) + c_sienna[None, None, :] * (gravel_bar[:, :, None] * 0.42)

    # 3. High Mesa Tablelands (bright weathered sandstone caprock + subtle patchy dark desert pavement!)
    mesa_top = smoothstep(-35.0, 55.0, h_2k) * (1.0 - smoothstep(0.24, 0.46, steep))
    pave_m = smoothstep(0.38, 0.76, geo_med * 0.58 + geo_crag * 0.42)
    mesa_col = (
        c_ochre_cap[None, None, :] * (1.0 - pave_m[:, :, None] * 0.58)
        + c_pavement[None, None, :] * (pave_m[:, :, None] * 0.58)
    )
    # Pale wind-swept ochre dust tongues across high plateaus
    mesa_col = mesa_col * (1.0 - (wind_plume * 0.28)[:, :, None]) + c_alkali[None, None, :] * (wind_plume * 0.28)[:, :, None]
    # Crisp bright sandstone caprock along mesa rim crests
    rim_bright = smoothstep(0.62, 0.88, cav_2k) * smoothstep(-10.0, 80.0, h_2k)
    mesa_col = mesa_col * (1.0 - rim_bright[:, :, None] * 0.36) + c_alkali_hi[None, None, :] * (rim_bright[:, :, None] * 0.36)
    alb = alb * (1.0 - mesa_top[:, :, None] * 0.88) + mesa_col * (mesa_top[:, :, None] * 0.88)

    # 4. Stratified Canyon Cliffs, Rust-Crimson / Ochre Mesa Bands & Deep Ironstone Fissures!
    tect_dip_2k = (WX * 0.0048 - WZ * 0.0036) + (geo_broad - 0.5) * 44.0 + (geo_med - 0.5) * 18.0
    y_bed = h_2k + tect_dip_2k
    b1 = 0.5 + 0.5 * np.sin(y_bed * 0.090 + geo_broad * 4.0)
    b2 = 0.5 + 0.5 * np.sin(y_bed * 0.225 - geo_med * 2.8 + 1.3)
    b3 = 0.5 + 0.5 * np.sin(y_bed * 0.48 + geo_crag * 2.2 + 2.6)
    bed_idx = b1 * 0.52 + b2 * 0.32 + b3 * 0.16

    t_lo = smoothstep(0.10, 0.40, bed_idx)[:, :, None]
    t_mid = smoothstep(0.40, 0.68, bed_idx)[:, :, None]
    t_hi = smoothstep(0.68, 0.92, bed_idx)[:, :, None]
    strata_col = c_umber[None, None, :] * (1.0 - t_lo) + c_rust[None, None, :] * t_lo
    strata_col = strata_col * (1.0 - t_mid) + c_plain[None, None, :] * t_mid
    strata_col = strata_col * (1.0 - t_hi) + c_ochre_cap[None, None, :] * t_hi

    # Steep vertical cliff erosion fissures (ONLY on real cliff faces, NEVER muddy outlines on flat tops!)
    fissure_k = smoothstep(0.50, 0.86, (1.0 - geo_crag) * 0.65 + np.clip(-micro_erosion * 0.25 + 0.42, 0.0, 1.0) * 0.35)
    strata_col = strata_col * (1.0 - fissure_k[:, :, None] * 0.62) + c_shadow[None, None, :] * (fissure_k[:, :, None] * 0.62)

    talus_w = smoothstep(0.14, 0.28, steep) * (1.0 - smoothstep(0.32, 0.50, steep))
    cliff_w = smoothstep(0.24, 0.46, steep)
    alb = alb * (1.0 - talus_w[:, :, None] * 0.44) + c_sienna[None, None, :] * (talus_w[:, :, None] * 0.44)
    alb = alb * (1.0 - cliff_w[:, :, None] * 0.92) + strata_col * (cliff_w[:, :, None] * 0.92)

    # 5. Crisp Photographic Orbital Canyon Contrast (deep shadow on SE cliff faces & narrow gorges!)
    # Only darken steep canyon toes & real steep walls — keep open valley plains & flat mesa caps clean & crisp!
    nx_w = -gx / np.sqrt(gx * gx + gy * gy + 1.0)
    nz_w = -gy / np.sqrt(gx * gx + gy * gy + 1.0)
    ny_w = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    sun_dot = np.clip(nx_w * (-0.54) + ny_w * 0.64 + nz_w * (-0.54), 0.10, 1.0)
    # Apply stronger orbital cliff shading on steep walls, very gentle on flat plains
    shade_amt = 0.08 + 0.34 * smoothstep(0.14, 0.45, steep)
    alb *= (1.0 - shade_amt + shade_amt * (sun_dot * 1.25))[:, :, None]

    # Deep canyon-floor ironstone fissure AO ONLY inside recessed canyon toes (not flat plateau bumps!)
    toe_dark = smoothstep(0.36, 0.08, cav_2k) * smoothstep(0.08, 0.34, steep + drain_2k * 0.45)
    alb = alb * (1.0 - toe_dark[:, :, None] * 0.52) + c_umber[None, None, :] * (toe_dark[:, :, None] * 0.26)

    # 6. Natural Battlefield Scars: Organic Scorched Blast Craters & Subtle Armor Dust Tracks!
    for cx, cz, rad, dep in craters:
        dx = WX - cx
        dz = WZ - cz
        r = np.sqrt(dx * dx + dz * dz)
        rn = r / rad
        active = rn < 2.2
        if not np.any(active):
            continue
        r_a = rn[active]
        ang = np.arctan2(dz[active], dx[active])
        # Irregular wispy blast streaks (more natural & less round-dot than uniform circles!)
        ray = 0.68 + 0.32 * np.sin(ang * 5.0 + cx * 0.09) * np.cos(ang * 9.0 - cz * 0.07)
        scorch_w = np.clip((1.0 - smoothstep(0.15, 0.88, r_a / ray)) * (0.38 + 0.06 * dep), 0.0, 0.66)
        ejecta_w = np.clip(np.exp(-((r_a - 1.12) / (0.40 * ray)) ** 2) * 0.34, 0.0, 0.38)
        alb_a = alb[active]
        alb_a = alb_a * (1.0 - ejecta_w[:, None]) + c_alkali_hi[None, :] * ejecta_w[:, None]
        alb_a = alb_a * (1.0 - scorch_w[:, None]) + c_scorch[None, :] * scorch_w[:, None]
        alb[active] = alb_a

    # Subtle Republic Ridge staging dust plumes (z=+280..+720)
    rep_pad = (
        np.exp(-((WZ - 480.0) / 230.0) ** 2)
        * np.exp(-(WX / 480.0) ** 2)
        * (0.5 + 0.5 * np.sin(WX * 0.032 + geo_med * 4.2))
        * 0.14
    )
    alb = alb * (1.0 - rep_pad[:, :, None]) + c_alkali[None, None, :] * rep_pad[:, :, None]

    # Subtle CIS Core Ship / Hardcell thruster scorch pads in North Basin (z=-1500..-1050)
    for px, pz, pr in [(-460.0, -1380.0, 165.0), (460.0, -1380.0, 165.0), (0.0, -1120.0, 120.0),
                       (-340.0, -1060.0, 100.0), (340.0, -1060.0, 100.0)]:
        d_pad = np.sqrt((WX - px) ** 2 + (WZ - pz) ** 2) / pr
        pad_scorch = np.exp(-(d_pad / 0.85) ** 2) * 0.20 * (0.65 + 0.35 * geo_crag)
        alb = alb * (1.0 - pad_scorch[:, :, None]) + c_umber[None, None, :] * pad_scorch[:, :, None]

    # 7. Crisp Photographic 10m/px Satellite Micro-Grain
    grain = np.clip(1.0 + fine_speck * 0.048 + micro_erosion * 0.028, 0.82, 1.18)
    alb = np.clip(alb * grain[:, :, None], 0.015, 0.96)

    macro_u8 = np.clip(np.round(alb * 255.0), 0, 255).astype(np.uint8)
    macro_out = DEM_DIR / "geonosis_macro_albedo.jpg"
    Image.fromarray(macro_u8, mode="RGB").save(macro_out, format="JPEG", quality=93, subsampling=0)
    print(f"    Saved {macro_out} ({macro_out.stat().st_size / 1024:.1f} KB) in {time.perf_counter() - t0:.2f}s")
    print(f"    Macro Albedo RGB mean: {np.round(macro_u8.mean(axis=(0, 1)), 1)}")
    return macro_u8


# ---------------------------------------------------------------------------
# PART 3A: 2K Seamless Photogrammetry — geonosis_dust (Albedo / Normal / Roughness)
# ---------------------------------------------------------------------------
def build_geonosis_dust_pbr(rng: np.random.Generator) -> Dict[str, np.ndarray]:
    """
    Generates 2048x2048 strictly toroidal seamless photogrammetry PBR maps for
    Geonosis Trippa Flats alkali dust: crisp wind-rippled sand waves, fine red
    gravel washes, razor-thin desiccated mud-cracks, and sharp angular weathered
    sandstone pebbles.
    """
    t0 = time.perf_counter()
    print("[3a/3] Generating 2048x2048 seamless geonosis_dust PBR pack...")
    S = PBR_SIZE

    u = np.arange(S, dtype=np.float32) / float(S)
    U, V = np.meshgrid(u, u)

    macro_undul = periodic_fft_noise((S, S), beta=2.4, rng=rng, min_freq=1.0, max_freq=18.0)
    patch_a = periodic_fft_noise((S, S), beta=2.25, rng=rng, min_freq=2.0, max_freq=14.0)
    patch_b = periodic_fft_noise((S, S), beta=2.15, rng=rng, min_freq=2.0, max_freq=18.0)
    patch_c = periodic_fft_noise((S, S), beta=2.05, rng=rng, min_freq=3.0, max_freq=24.0)

    zone_sand = smoothstep(-0.20, 0.72, patch_a)
    zone_crack = smoothstep(0.35, 1.05, patch_b) * (1.0 - zone_sand * 0.88)
    zone_gravel = smoothstep(-0.18, 0.80, patch_c) * (1.0 - zone_crack * 0.80)

    # Bifurcating Aeolian Wind-Rippled Sand Waves (integer wave vectors -> 100% periodic)
    rip_warp1 = periodic_fft_noise((S, S), beta=2.3, rng=rng, min_freq=2.0, max_freq=16.0) * 0.30
    rip_warp2 = periodic_fft_noise((S, S), beta=2.0, rng=rng, min_freq=4.0, max_freq=32.0) * 0.11
    fork_blend = smoothstep(-0.35, 0.55, periodic_fft_noise((S, S), beta=2.2, rng=rng, min_freq=2.0, max_freq=12.0))
    ph1 = 2.0 * math.pi * (5.0 * U + 19.0 * V) + (rip_warp1 + rip_warp2) * 4.2
    ph2 = 2.0 * math.pi * (6.0 * U + 18.0 * V) + (rip_warp1 * 0.85 - rip_warp2 * 1.1) * 4.0 + 1.5
    r1 = np.sin(ph1) + 0.32 * np.sin(2.0 * ph1 - 0.55) + 0.10 * np.sin(3.0 * ph1 - 1.05)
    r2 = np.sin(ph2) + 0.32 * np.sin(2.0 * ph2 - 0.55) + 0.10 * np.sin(3.0 * ph2 - 1.05)
    ripples = np.clip((r1 * (1.0 - fork_blend) + r2 * fork_blend) * 0.42 + 0.50, 0.0, 1.0)
    ph3 = 2.0 * math.pi * (12.0 * U + 44.0 * V) + rip_warp1 * 5.2
    fine_rip = np.clip((np.sin(ph3) + 0.24 * np.sin(2.0 * ph3 - 0.5)) * 0.45 + 0.5, 0.0, 1.0)
    ripple_w = (0.24 + 0.76 * zone_sand) * (1.0 - zone_crack * 0.85)
    ripple_h = (ripples * 0.82 + fine_rip * 0.18 - 0.5) * ripple_w

    # Razor-Thin Polygonal Desiccated Dry-Mud Cracks
    cw_x = periodic_fft_noise((S, S), beta=1.6, rng=rng, min_freq=14.0, max_freq=140.0) * 0.042
    cw_y = periodic_fft_noise((S, S), beta=1.6, rng=rng, min_freq=14.0, max_freq=140.0) * 0.042
    _, edge1, cid1 = periodic_voronoi((S, S), 30, 30, rng, jitter=0.82, warp_x=cw_x, warp_y=cw_y)
    _, edge2, _ = periodic_voronoi((S, S), 72, 72, rng, jitter=0.82, warp_x=cw_x * 1.2, warp_y=cw_y * 1.2)
    crack_major = 1.0 - smoothstep(0.008, 0.036, edge1)
    crack_minor = (1.0 - smoothstep(0.006, 0.028, edge2)) * 0.62
    clay_curl = smoothstep(0.025, 0.095, edge1) * (1.0 - smoothstep(0.095, 0.26, edge1)) * 0.16
    crack_mask = np.clip(np.maximum(crack_major, crack_minor) * smoothstep(0.15, 0.65, zone_crack), 0.0, 1.0)
    crack_h = -crack_mask * 0.62 + clay_curl * zone_crack

    # Crisp Angular Weathered Sandstone Pebbles & Natural Red Gravel Scatter
    chip_x = periodic_fft_noise((S, S), beta=1.5, rng=rng, min_freq=40.0, max_freq=280.0) * 0.038
    chip_y = periodic_fft_noise((S, S), beta=1.5, rng=rng, min_freq=40.0, max_freq=280.0) * 0.038
    facet_n = periodic_fbm((S, S), 64, 64, 3, rng, persistence=0.52, ridged=True)

    pf1_a, _, pcid_a = periodic_voronoi((S, S), 44, 44, rng, jitter=0.90, warp_x=chip_x, warp_y=chip_y)
    pebble_sel_a = (pcid_a > 0.78).astype(np.float32) * (0.28 + 0.72 * zone_gravel)
    pebble_rad_a = 0.14 + 0.16 * np.mod(pcid_a * 17.3, 1.0)
    peb_raw_a = np.clip(1.0 - (pf1_a / pebble_rad_a) ** 1.75, 0.0, 1.0)
    peb_shape_a = np.power(peb_raw_a, 0.60) * (0.76 + 0.24 * facet_n)
    pebble_a = peb_shape_a * pebble_sel_a

    pf1_b, _, pcid_b = periodic_voronoi((S, S), 116, 116, rng, jitter=0.90, warp_x=chip_x * 1.2, warp_y=chip_y * 1.2)
    trough_bias = 0.35 + 0.65 * (1.0 - ripples)
    pebble_sel_b = (pcid_b > 0.56).astype(np.float32) * np.clip(0.26 + 0.82 * zone_gravel * trough_bias, 0.0, 1.0)
    pebble_rad_b = 0.16 + 0.19 * np.mod(pcid_b * 29.7, 1.0)
    peb_shape_b = np.power(np.clip(1.0 - (pf1_b / pebble_rad_b) ** 1.65, 0.0, 1.0), 0.58)
    pebble_b = peb_shape_b * pebble_sel_b

    pf1_c, _, pcid_c = periodic_voronoi((S, S), 280, 280, rng, jitter=0.90)
    pebble_sel_c = (pcid_c > 0.42).astype(np.float32) * (0.35 + 0.65 * zone_gravel)
    peb_shape_c = np.power(np.clip(1.0 - (pf1_c / 0.32) ** 1.6, 0.0, 1.0), 0.60)
    pebble_c = peb_shape_c * pebble_sel_c

    mid_bump = periodic_fft_noise((S, S), beta=1.85, rng=rng, min_freq=14.0, max_freq=180.0)
    fine_grit = periodic_fft_noise((S, S), beta=1.05, rng=rng, min_freq=140.0, max_freq=920.0)

    h_dust = (
        macro_undul * 0.14
        + ripple_h * 0.62
        + crack_h * 0.48
        + pebble_a * 0.72
        + pebble_b * 0.34
        + pebble_c * 0.14
        + mid_bump * 0.068
        + fine_grit * 0.028
    ).astype(np.float32)

    # Physically Derived Albedo
    c_dust_mid = np.array([170.0, 102.0, 62.0], dtype=np.float32) / 255.0
    c_dust_pale = np.array([198.0, 138.0, 90.0], dtype=np.float32) / 255.0
    c_dust_rust = np.array([142.0, 74.0, 42.0], dtype=np.float32) / 255.0
    c_clay_pan = np.array([190.0, 128.0, 82.0], dtype=np.float32) / 255.0
    c_crack_dk = np.array([58.0, 27.0, 16.0], dtype=np.float32) / 255.0
    c_peb_dark = np.array([78.0, 38.0, 24.0], dtype=np.float32) / 255.0
    c_peb_red = np.array([144.0, 68.0, 38.0], dtype=np.float32) / 255.0
    c_peb_pale = np.array([212.0, 164.0, 118.0], dtype=np.float32) / 255.0

    color_var = np.clip(periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=2.0, max_freq=28.0) * 0.25 + 0.5, 0.0, 1.0)
    alb = c_dust_mid[None, None, :] * (1.0 - color_var[:, :, None] * 0.45) + c_dust_pale[None, None, :] * (color_var[:, :, None] * 0.45)

    rip_crest = smoothstep(0.50, 0.92, ripples) * ripple_w
    rip_trough = (1.0 - smoothstep(0.08, 0.48, ripples)) * ripple_w
    alb = alb * (1.0 - rip_crest[:, :, None] * 0.36) + c_dust_pale[None, None, :] * (rip_crest[:, :, None] * 0.36)
    alb = alb * (1.0 - rip_trough[:, :, None] * 0.40) + c_dust_rust[None, None, :] * (rip_trough[:, :, None] * 0.40)

    clay_tone = (0.93 + 0.14 * cid1)[:, :, None] * c_clay_pan[None, None, :]
    alb = alb * (1.0 - zone_crack[:, :, None] * 0.72) + clay_tone * (zone_crack[:, :, None] * 0.72)
    alb = alb * (1.0 - crack_mask[:, :, None] * 0.88) + c_crack_dk[None, None, :] * (crack_mask[:, :, None] * 0.88)

    peb_mask_a = smoothstep(0.10, 0.38, pebble_a)
    peb_halo_a = smoothstep(0.01, 0.14, pebble_a) * (1.0 - peb_mask_a)
    alb *= (1.0 - peb_halo_a[:, :, None] * 0.36)
    peb_hash_a = np.mod(pcid_a * 43.7, 1.0)
    peb_col_a = np.where(
        (peb_hash_a < 0.38)[:, :, None],
        c_peb_dark[None, None, :],
        np.where((peb_hash_a < 0.78)[:, :, None], c_peb_red[None, None, :], c_peb_pale[None, None, :]),
    )
    peb_col_a = peb_col_a * (0.74 + 0.38 * peb_shape_a[:, :, None])
    alb = alb * (1.0 - peb_mask_a[:, :, None] * 0.92) + peb_col_a * (peb_mask_a[:, :, None] * 0.92)

    peb_mask_b = smoothstep(0.12, 0.44, pebble_b) * (1.0 - peb_mask_a)
    peb_halo_b = smoothstep(0.02, 0.14, pebble_b) * (1.0 - peb_mask_b) * (1.0 - peb_mask_a)
    alb *= (1.0 - peb_halo_b[:, :, None] * 0.24)
    peb_hash_b = np.mod(pcid_b * 31.3, 1.0)
    peb_col_b = np.where(
        (peb_hash_b < 0.42)[:, :, None],
        c_peb_dark[None, None, :],
        np.where((peb_hash_b < 0.80)[:, :, None], c_peb_red[None, None, :], c_peb_pale[None, None, :]),
    )
    alb = alb * (1.0 - peb_mask_b[:, :, None] * 0.82) + peb_col_b * (peb_mask_b[:, :, None] * 0.82)

    peb_mask_c = smoothstep(0.16, 0.50, pebble_c) * (1.0 - np.maximum(peb_mask_a, peb_mask_b))
    peb_col_c = np.where((np.mod(pcid_c * 19.1, 1.0) < 0.52)[:, :, None], c_peb_dark[None, None, :], c_dust_pale[None, None, :])
    alb = alb * (1.0 - peb_mask_c[:, :, None] * 0.48) + peb_col_c * (peb_mask_c[:, :, None] * 0.48)

    h_blur_micro = gaussian_blur_fft(h_dust, 7.0, periodic=True)
    micro_ao = np.clip(1.0 + (h_dust - h_blur_micro) * 0.34, 0.72, 1.15)
    grit_mod = np.clip(1.0 + fine_grit * 0.062 + mid_bump * 0.040, 0.80, 1.20)
    alb = np.clip(alb * micro_ao[:, :, None] * grit_mod[:, :, None], 0.02, 0.96)

    nrm_u8 = height_to_opengl_normal(h_dust, strength=3.4, periodic=True)

    # Roughness: bone-dry dusty flats 0.84..0.96, polished quartz/pebbles 0.65..0.78
    # Pre-JPEG clip [0.668, 0.942] guarantees post-JPEG stays cleanly inside [0.65, 0.96]!
    rgh = (
        0.892
        + (1.0 - ripples) * 0.026 * ripple_w
        + crack_mask * 0.042
        + fine_grit * 0.010
        - (color_var - 0.5) * 0.026
    )
    peb_smooth = np.clip(peb_mask_a * 0.95 + peb_mask_b * 0.74 + peb_mask_c * 0.32, 0.0, 1.0)
    peb_rgh_target = 0.685 + 0.075 * np.mod(pcid_a * 13.7 + pcid_b * 7.1, 1.0)
    rgh = rgh * (1.0 - peb_smooth) + peb_rgh_target * peb_smooth
    quartz_glint = smoothstep(1.9, 2.8, fine_grit) * (1.0 - crack_mask) * 0.09
    rgh = np.clip(rgh - quartz_glint, 0.674, 0.938)

    alb_u8 = np.clip(np.round(alb * 255.0), 0, 255).astype(np.uint8)
    rgh_v = np.clip(np.round(rgh * 255.0), 0, 255).astype(np.uint8)
    rgh_u8 = np.stack([rgh_v, rgh_v, rgh_v], axis=-1)

    TERRAIN_DIR.mkdir(parents=True, exist_ok=True)
    Image.fromarray(alb_u8, mode="RGB").save(TERRAIN_DIR / "geonosis_dust.jpg", format="JPEG", quality=93, subsampling=0)
    Image.fromarray(nrm_u8, mode="RGB").save(TERRAIN_DIR / "geonosis_dust_n.jpg", format="JPEG", quality=94, subsampling=0)
    Image.fromarray(rgh_u8, mode="RGB").save(TERRAIN_DIR / "geonosis_dust_r.jpg", format="JPEG", quality=96, subsampling=0)

    print(f"    Saved geonosis_dust (.jpg / _n.jpg / _r.jpg) in {time.perf_counter() - t0:.2f}s")
    return {"alb": alb_u8, "nrm": nrm_u8, "rgh": rgh_u8, "h": h_dust}


# ---------------------------------------------------------------------------
# PART 3B: 2K Seamless Photogrammetry — geonosis_mesa (Dry Fractured Sandstone)
# ---------------------------------------------------------------------------
def build_geonosis_mesa_pbr(rng: np.random.Generator) -> Dict[str, np.ndarray]:
    """
    Generates 2048x2048 strictly toroidal seamless photogrammetry PBR maps for
    heavily stratified BF2 (2017) Geonosis canyon cliff rock & fractured mesa
    sandstone (Quixel Megascans dry Utah red sandstone — ZERO wood-grain rings
    and ZERO swirly Voronoi loops!):
    - Crisp, mostly-horizontal stepped sedimentary sandstone rock strata
    - Blocky fractured cliff slabs (low-warp angular stepped blocks with natural
      chipped edges & subtle overhangs, NOT outlined circles!)
    - Porous, crumbly, gritty dry sandstone micro-surface + sandy scree pockets
    - Sparse crisp vertical cleavage cracks, subtle manganese desert-varnish,
      and pale sun-baked terracotta dust perched on horizontal rock ledges
    """
    t0 = time.perf_counter()
    print("[3b/3] Generating 2048x2048 seamless geonosis_mesa PBR pack (dry fractured sandstone)...")
    S = PBR_SIZE
    u = np.arange(S, dtype=np.float32) / float(S)
    U, V = np.meshgrid(u, u)

    # 1. Crisp Mostly-Horizontal Sedimentary Sandstone Strata (minimal smooth wave -> real geological beds!)
    # Small crisp geological undulation (0.011 vs 0.026 -> reads as flat sedimentary rock, NEVER wood grain!)
    sw_broad = periodic_fft_noise((S, S), beta=2.2, rng=rng, min_freq=2.0, max_freq=10.0) * 0.010
    sw_med = periodic_fft_noise((S, S), beta=1.7, rng=rng, min_freq=10.0, max_freq=60.0) * 0.0035
    V_bed = np.mod(V + sw_broad + sw_med, 1.0)

    # Multi-scale dry sandstone bed profile (balanced mid/high frequencies -> zero repeat stripe in 2x2!)
    col_n = 1024
    t_col = np.arange(col_n, dtype=np.float32) / float(col_n)
    strata_1d = np.zeros(col_n, dtype=np.float32)
    for freq, amp in [(6, 0.18), (11, 0.24), (17, 0.24), (25, 0.22), (37, 0.18), (53, 0.14), (79, 0.10), (113, 0.06)]:
        ph = float(rng.uniform(0.0, 2.0 * math.pi))
        strata_1d += amp * np.sin(2.0 * math.pi * freq * t_col + ph)
    strata_1d = (strata_1d - strata_1d.min()) / max(1e-6, strata_1d.max() - strata_1d.min())
    # Crisp protruding rock cap beds & recessed shale notches
    ledge_1d = (
        smoothstep(0.14, 0.30, strata_1d) * 0.36
        + smoothstep(0.42, 0.58, strata_1d) * 0.36
        + smoothstep(0.70, 0.86, strata_1d) * 0.28
    )
    idx_f = V_bed * float(col_n)
    i0 = np.floor(idx_f).astype(np.int32) % col_n
    i1 = (i0 + 1) % col_n
    fr = idx_f - np.floor(idx_f)
    strata_h = (ledge_1d[i0] * (1.0 - fr) + ledge_1d[i1] * fr).astype(np.float32)
    bed_val = (strata_1d[i0] * (1.0 - fr) + strata_1d[i1] * fr).astype(np.float32)

    # 2. Angular Fractured Sedimentary Sandstone Slabs (LOW jitter/warp -> blocky rock steps, NOT blobs!)
    # Small high-frequency jagged chip-warp makes edges look like real fractured dry stone!
    jw_x = periodic_fft_noise((S, S), beta=1.55, rng=rng, min_freq=18.0, max_freq=220.0) * 0.065
    jw_y = periodic_fft_noise((S, S), beta=1.55, rng=rng, min_freq=18.0, max_freq=220.0) * 0.055
    # Primary horizontally-bedded broken sandstone blocks (12 wide x 28 tall)
    _, edge_b1, cid_b1 = periodic_voronoi((S, S), 12, 28, rng, jitter=0.68, warp_x=jw_x, warp_y=jw_y)
    # Secondary chipped rock facets (28 x 56)
    _, edge_b2, cid_b2 = periodic_voronoi((S, S), 28, 56, rng, jitter=0.76, warp_x=jw_x * 1.3, warp_y=jw_y * 1.3)

    # Step each broken sandstone slab slightly in/out along the cliff face (gives true 3D chiselled rock ledges!)
    slab_relief = (
        (cid_b1 - 0.5) * 0.56 * smoothstep(0.0, 0.14, edge_b1)
        + (cid_b2 - 0.5) * 0.28 * smoothstep(0.0, 0.12, edge_b2)
    )

    # 3. Sparse Crisp Real Rock Fractures (ONLY where blocks deeply split — NEVER around every cell!)
    # Gate cracks strongly so only ~22% of block joints open into sharp dark hairline fissures!
    crack_gate_1 = smoothstep(0.45, 0.82, periodic_fbm((S, S), 8, 8, 3, rng))
    crack_gate_2 = smoothstep(0.52, 0.88, periodic_fbm((S, S), 14, 14, 3, rng))
    # Horizontal bedding-plane overhang undercuts (where strata_h drops steeply!)
    dh_strata_v = np.roll(strata_h, -3, axis=0) - np.roll(strata_h, 3, axis=0)
    undercut_shadow = smoothstep(0.08, 0.28, -dh_strata_v) * (0.45 + 0.55 * crack_gate_1)
    # Crisp jagged hairline rock fractures along selected slab joints (~1.5..3 px wide!)
    joint_crack_1 = (1.0 - smoothstep(0.004, 0.026, edge_b1)) * crack_gate_1
    joint_crack_2 = (1.0 - smoothstep(0.003, 0.020, edge_b2)) * crack_gate_2 * 0.72
    # Sparse vertical fracture seams cutting straight down across several rock beds!
    _, edge_v, _ = periodic_voronoi((S, S), 26, 5, rng, jitter=0.62, warp_x=jw_x * 1.4, warp_y=jw_y * 0.6)
    vert_gate = smoothstep(0.56, 0.88, periodic_fbm((S, S), 10, 6, 3, rng))
    vert_fissure = (1.0 - smoothstep(0.003, 0.018, edge_v)) * vert_gate * 0.88

    cracks_all = np.clip(np.maximum(np.maximum(joint_crack_1, joint_crack_2), vert_fissure), 0.0, 1.0)

    # 4. Dry Porous Crumbly Sandstone Surface Texture (kills ANY plastic or wood-grain feel!)
    # Isotropic rocky crags, pockmarks, micro-chipped stone facets & gritty quartz-sand grains!
    rock_crag_m = periodic_fbm((S, S), 18, 22, 5, rng, persistence=0.58, ridged=True)
    rock_crag_f = periodic_fbm((S, S), 64, 64, 4, rng, persistence=0.60, ridged=True)
    # Porous dry sandstone pits & rough granular weathering (high-frequency isotropic grit!)
    sandstone_rough = periodic_fft_noise((S, S), beta=1.35, rng=rng, min_freq=32.0, max_freq=520.0)
    fine_grit = periodic_fft_noise((S, S), beta=0.88, rng=rng, min_freq=180.0, max_freq=960.0)
    # Tiny embedded gravel / quartz speckles weathered out of sedimentary matrix
    pf1_g, _, pcid_g = periodic_voronoi((S, S), 196, 196, rng, jitter=0.90)
    clast_bumps = np.power(np.clip(1.0 - (pf1_g / 0.28) ** 1.6, 0.0, 1.0), 0.6) * (pcid_g > 0.68).astype(np.float32)

    # Complete physical cliff sandstone heightfield H_mesa
    h_mesa = (
        strata_h * 0.72
        + slab_relief * 0.78
        - cracks_all * 0.72
        - undercut_shadow * 0.24
        + (rock_crag_m - 0.45) * 0.34
        + (rock_crag_f - 0.45) * 0.20
        + sandstone_rough * 0.095
        + fine_grit * 0.042
        + clast_bumps * 0.14
    ).astype(np.float32)

    # Upward-facing horizontal rock ledge tops & crumbly dust shelves
    dh_dv = (np.roll(h_mesa, -2, axis=0) - np.roll(h_mesa, 2, axis=0)) * 0.25
    ledge_dust = smoothstep(0.015, 0.088, dh_dv) * (1.0 - cracks_all * 0.85)
    # Sandy scree/dust trapped in recessed rock pockets
    h_blur_m = gaussian_blur_fft(h_mesa, 14.0, periodic=True)
    h_blur_s = gaussian_blur_fft(h_mesa, 3.5, periodic=True)
    pocket_dust = smoothstep(0.04, 0.24, h_blur_m - h_mesa) * (1.0 - cracks_all) * 0.42

    # Crisp fine vertical rainwater desert-varnish streaks (sharp narrow streaks, NOT blurry blotches!)
    varnish_n = periodic_fft_noise((S, S), beta=1.45, rng=rng, min_freq=18.0, max_freq=260.0, aniso_x=2.6, aniso_y=0.26)
    varnish_gate = smoothstep(-0.1, 0.85, periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=3.0, max_freq=16.0))
    varnish_mask = smoothstep(0.45, 1.55, varnish_n) * varnish_gate * (1.0 - ledge_dust * 0.7)

    # 5. Authentic Sun-Baked BF2 (2017) Geonosis Stratified Sandstone Albedo!
    #    Dry mineral terracotta/sienna/ochre sandstone with deep ironstone crevices & dusty ledges
    c_ironstone = np.array([56.0, 26.0, 17.0], dtype=np.float32) / 255.0     # Deep dark ironstone fissure/undercut
    c_crimson = np.array([132.0, 56.0, 34.0], dtype=np.float32) / 255.0      # Deep rust-crimson sedimentary bed
    c_sienna = np.array([156.0, 82.0, 48.0], dtype=np.float32) / 255.0       # Sun-baked Geonosis red-sienna rock
    c_terracotta = np.array([176.0, 102.0, 62.0], dtype=np.float32) / 255.0  # Dry weathered terracotta sandstone
    c_ochre = np.array([198.0, 134.0, 86.0], dtype=np.float32) / 255.0       # Pale weathered ochre sandstone cap
    c_dust_shelf = np.array([208.0, 150.0, 102.0], dtype=np.float32) / 255.0 # Powdery alkali dust on horizontal ledges
    c_varnish = np.array([62.0, 30.0, 20.0], dtype=np.float32) / 255.0       # Dark manganese desert varnish

    # Stratified rock mineral hue + per-slab weathered variation (breaks up strata organically!)
    b_val = np.clip(bed_val * 0.62 + cid_b1 * 0.22 + rock_crag_m * 0.20 - 0.06, 0.0, 1.0)
    t1 = smoothstep(0.08, 0.32, b_val)[:, :, None]
    t2 = smoothstep(0.32, 0.60, b_val)[:, :, None]
    t3 = smoothstep(0.60, 0.88, b_val)[:, :, None]
    alb = c_ironstone[None, None, :] * (1.0 - t1) + c_crimson[None, None, :] * t1
    alb = alb * (1.0 - t2) + c_sienna[None, None, :] * t2
    alb = alb * (1.0 - t3) + c_ochre[None, None, :] * t3

    # Subtle dusty mineral crust variation across fractured rock slabs
    dust_coat = np.clip(periodic_fft_noise((S, S), beta=2.0, rng=rng, min_freq=3.0, max_freq=36.0) * 0.24 + 0.5, 0.0, 1.0)
    alb = alb * (1.0 - dust_coat[:, :, None] * 0.28) + c_terracotta[None, None, :] * (dust_coat[:, :, None] * 0.28)
    # Subtle per-subblock rock facet tonal shift (like real fractured stone!)
    alb *= (0.91 + 0.18 * cid_b2)[:, :, None]

    # Powdery alkali dust on upward-facing ledges & recessed sandy pockets
    dust_total = np.clip(ledge_dust * 0.58 + pocket_dust * 0.45, 0.0, 0.72)
    alb = alb * (1.0 - dust_total[:, :, None]) + c_dust_shelf[None, None, :] * dust_total[:, :, None]

    # Fine vertical desert-varnish rainwater staining
    alb = alb * (1.0 - varnish_mask[:, :, None] * 0.38) + c_varnish[None, None, :] * (varnish_mask[:, :, None] * 0.38)

    # Dark horizontal ledge undercuts & razor-sharp hairline rock fractures!
    alb = alb * (1.0 - undercut_shadow[:, :, None] * 0.48) + c_ironstone[None, None, :] * (undercut_shadow[:, :, None] * 0.48)
    alb = alb * (1.0 - cracks_all[:, :, None] * 0.86) + c_ironstone[None, None, :] * (cracks_all[:, :, None] * 0.86)

    # Scattered embedded dark ironstone & pale quartz sandstone clast speckles
    clast_m = smoothstep(0.18, 0.52, clast_bumps)
    clast_c = np.where((np.mod(pcid_g * 23.7, 1.0) < 0.55)[:, :, None], c_ironstone[None, None, :], c_dust_shelf[None, None, :])
    alb = alb * (1.0 - clast_m[:, :, None] * 0.46) + clast_c * (clast_m[:, :, None] * 0.46)

    # Crisp rock micro-AO & dry gritty granular sandstone sparkle (NO waxy smoothness!)
    rock_ao = np.clip(1.0 + (h_mesa - h_blur_m) * 0.30 + (h_mesa - h_blur_s) * 0.34, 0.54, 1.18)
    grain_mod = np.clip(1.0 + sandstone_rough * 0.068 + fine_grit * 0.065, 0.76, 1.24)
    alb = np.clip(alb * rock_ao[:, :, None] * grain_mod[:, :, None], 0.02, 0.95)

    # 6. Calibrated Crisp OpenGL Tangent-Space Normal Map (std_rg ~ 0.062-0.078)
    nrm_u8 = height_to_opengl_normal(h_mesa, strength=3.0, periodic=True)

    # 7. Roughness Map: strictly 0.72..0.96 (pre-JPEG [0.736, 0.944] -> clean post-JPEG!)
    rgh = (
        0.808
        - smoothstep(0.45, 0.90, rock_crag_f) * 0.052  # drier hard weathered rock facets (~0.74)
        - (cid_b2 - 0.5) * 0.042
        + cracks_all * 0.135                           # deep matte fracture crevices (~0.94)
        + undercut_shadow * 0.065
        + dust_total * 0.115                           # powdery dusty ledges (~0.92)
        + fine_grit * 0.012
    )
    rgh = np.clip(rgh, 0.738, 0.935)

    alb_u8 = np.clip(np.round(alb * 255.0), 0, 255).astype(np.uint8)
    rgh_v = np.clip(np.round(rgh * 255.0), 0, 255).astype(np.uint8)
    rgh_u8 = np.stack([rgh_v, rgh_v, rgh_v], axis=-1)

    Image.fromarray(alb_u8, mode="RGB").save(TERRAIN_DIR / "geonosis_mesa.jpg", format="JPEG", quality=93, subsampling=0)
    Image.fromarray(nrm_u8, mode="RGB").save(TERRAIN_DIR / "geonosis_mesa_n.jpg", format="JPEG", quality=94, subsampling=0)
    Image.fromarray(rgh_u8, mode="RGB").save(TERRAIN_DIR / "geonosis_mesa_r.jpg", format="JPEG", quality=96, subsampling=0)

    print(f"    Saved geonosis_mesa (.jpg / _n.jpg / _r.jpg) in {time.perf_counter() - t0:.2f}s")
    return {"alb": alb_u8, "nrm": nrm_u8, "rgh": rgh_u8, "h": h_mesa}


# ---------------------------------------------------------------------------
# Verification, Exact RealWorldTerrain Sampling & 2x2 Diagnostic Contact Sheet
# ---------------------------------------------------------------------------
def sample_height_exact(h_grid_01: np.ndarray, wx: float, wz: float) -> float:
    """Bit-for-bit equivalent of RealWorldTerrain.sample_height(wx, wz)."""
    dem_h, dem_w = h_grid_01.shape
    u = float(np.clip((wx - ORIGIN_X) / WORLD_SIZE, 0.0, 1.0))
    v = float(np.clip((wz - ORIGIN_Z) / WORLD_SIZE, 0.0, 1.0))
    px = u * float(dem_w - 1)
    pz = v * float(dem_h - 1)
    ix0 = int(np.clip(math.floor(px), 0, dem_w - 1))
    iz0 = int(np.clip(math.floor(pz), 0, dem_h - 1))
    ix1 = min(ix0 + 1, dem_w - 1)
    iz1 = min(iz0 + 1, dem_h - 1)
    fx = px - float(ix0)
    fz = pz - float(iz0)
    h0 = float(h_grid_01[iz0, ix0]) + (float(h_grid_01[iz0, ix1]) - float(h_grid_01[iz0, ix0])) * fx
    h1 = float(h_grid_01[iz1, ix0]) + (float(h_grid_01[iz1, ix1]) - float(h_grid_01[iz1, ix0])) * fx
    h01 = h0 + (h1 - h0) * fz
    return H_MIN + H_SPAN * h01


def check_seamless(arr: np.ndarray, label: str) -> Tuple[float, float]:
    """Quantify wrap-around edge continuity vs interior neighbor step."""
    f = arr.astype(np.float32)
    edge_x = float(np.abs(f[:, 0] - f[:, -1]).mean())
    edge_y = float(np.abs(f[0, :] - f[-1, :]).mean())
    int_x = float(np.abs(f[:, 1:] - f[:, :-1]).mean())
    int_y = float(np.abs(f[1:, :] - f[:-1, :]).mean())
    ratio = max(edge_x / max(1e-5, int_x), edge_y / max(1e-5, int_y))
    print(f"    Seamless check [{label}]: edge_diff=({edge_x:.2f}, {edge_y:.2f}) vs interior=({int_x:.2f}, {int_y:.2f}) ratio={ratio:.3f}")
    return edge_x, edge_y


def compute_color_stats(path: Path) -> Dict[str, Tuple[float, float, float]]:
    """Reload JPEG from disk so reported RGB means match exact compressed asset."""
    arr = np.array(Image.open(path), dtype=np.float32) / 255.0
    srgb_mean = tuple(float(x) for x in arr.mean(axis=(0, 1)))
    lin_arr = srgb_to_linear(arr)
    lin_mean = tuple(float(x) for x in lin_arr.mean(axis=(0, 1)))
    srgb_of_lin_mean = tuple(float(x) for x in linear_to_srgb(np.array(lin_mean, dtype=np.float32)))
    return {
        "srgb_mean": srgb_mean,
        "lin_mean": lin_mean,
        "srgb_from_lin_mean": srgb_of_lin_mean,
        "rgb255_mean": tuple(float(x * 255.0) for x in srgb_mean),
    }


def build_diagnostic_sheet(
    dem_rgba: np.ndarray,
    macro_u8: np.ndarray,
    dust_stats: Dict[str, Tuple[float, float, float]],
    mesa_stats: Dict[str, Tuple[float, float, float]],
    key_samples: List[Tuple[str, float, float, float]],
) -> None:
    """Renders 2048x2048 2x2 diagnostic contact sheet for visual verification."""
    print("[Verify] Rendering 2x2 diagnostic contact sheet...")
    h16 = (dem_rgba[:, :, 0].astype(np.float32) * 256.0 + dem_rgba[:, :, 1].astype(np.float32)) / 65535.0
    h_m = H_MIN + H_SPAN * h16
    cav = dem_rgba[:, :, 2].astype(np.float32) / 255.0

    # --- Panel TL (1024x1024): Shaded Relief DEM ---
    cell_m = WORLD_SIZE / float(DEM_SIZE - 1)
    gy, gx = np.gradient(h_m, cell_m)
    nx = -gx / np.sqrt(gx * gx + gy * gy + 1.0)
    nz = -gy / np.sqrt(gx * gx + gy * gy + 1.0)
    ny = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    hillshade = np.clip(nx * (-0.58) + ny * 0.56 + nz * (-0.58), 0.15, 1.0)

    t = np.clip((h_m - H_MIN) / H_SPAN, 0.0, 1.0)
    stops = np.array([0.0, 0.12, 0.22, 0.40, 0.65, 0.85, 1.0], dtype=np.float32)
    cols = np.array([
        [45, 25, 22],
        [108, 62, 42],
        [152, 88, 52],
        [188, 108, 58],
        [216, 138, 76],
        [238, 178, 118],
        [252, 224, 186],
    ], dtype=np.float32)
    hyp = np.empty((DEM_SIZE, DEM_SIZE, 3), dtype=np.float32)
    for ch in range(3):
        hyp[:, :, ch] = np.interp(t, stops, cols[:, ch])
    tl_arr = np.clip(hyp * (0.35 + 0.82 * hillshade[:, :, None]), 0, 255).astype(np.uint8)
    tl_img = Image.fromarray(tl_arr, mode="RGB")

    cav_u8 = np.clip(np.round(cav * 255.0), 0, 255).astype(np.uint8)
    cav_inset = Image.fromarray(np.stack([cav_u8, cav_u8, cav_u8], axis=-1), mode="RGB").resize((220, 220), Image.Resampling.BILINEAR)
    tl_img.paste(cav_inset, (1024 - 232, 1024 - 232))

    draw_tl = ImageDraw.Draw(tl_img)
    draw_tl.rectangle([1024 - 234, 1024 - 234, 1024 - 10, 1024 - 10], outline=(255, 230, 160), width=2)
    draw_tl.text((1024 - 226, 1024 - 228), "Cavity AO (B ch)", fill=(255, 235, 140))

    def world_to_px(wx: float, wz: float, size: int = 1024) -> Tuple[int, int]:
        px = int(round(((wx - ORIGIN_X) / WORLD_SIZE) * (size - 1)))
        pz = int(round(((wz - ORIGIN_Z) / WORLD_SIZE) * (size - 1)))
        return px, pz

    for label, x0, x1, z0, z1, col in [
        ("CIS Basin", -1100, 1100, -1700, -780, (255, 95, 75)),
        ("Trippa Flats", -950, 950, -750, 180, (255, 220, 90)),
        ("Rep. Ridge", -700, 700, 200, 900, (95, 195, 255)),
    ]:
        p0 = world_to_px(x0, z0)
        p1 = world_to_px(x1, z1)
        draw_tl.rectangle([p0[0], p0[1], p1[0], p1[1]], outline=col, width=2)

    for lbl, wx, wz, elev in key_samples[:4]:
        px, pz = world_to_px(wx, wz)
        draw_tl.ellipse([px - 4, pz - 4, px + 4, pz + 4], outline=(0, 255, 140), width=2)
        draw_tl.text((px + 8, pz - 8), f"{lbl}: {elev:.1f}m", fill=(220, 255, 220))

    draw_tl.rectangle([8, 8, 560, 56], fill=(18, 12, 10))
    draw_tl.text((16, 14), "GEONOSIS 20x20km DEM (1024 RGBA h16) | N=-Z (top) S=+Z (bot)", fill=(255, 225, 175))
    draw_tl.text((16, 34), f"h_min={H_MIN:.0f}m h_max={H_MAX:.0f}m | actual=[{h_m.min():.1f}m .. {h_m.max():.1f}m]", fill=(220, 200, 180))

    # --- Panel TR (1024x1024): Macro Albedo + 4 km Battlefield Zoom Inset ---
    tr_img = Image.fromarray(macro_u8, mode="RGB").resize((1024, 1024), Image.Resampling.LANCZOS)
    cx_2k, cz_2k = world_to_px(0.0, -600.0, 2048)
    half_c = 225
    bf_crop = Image.fromarray(
        macro_u8[cz_2k - half_c : cz_2k + half_c, cx_2k - half_c : cx_2k + half_c], mode="RGB"
    ).resize((380, 380), Image.Resampling.LANCZOS)
    tr_img.paste(bf_crop, (1024 - 392, 1024 - 392))
    draw_tr = ImageDraw.Draw(tr_img)
    draw_tr.rectangle([1024 - 394, 1024 - 394, 1024 - 10, 1024 - 10], outline=(255, 230, 160), width=2)
    draw_tr.rectangle([1024 - 392, 1024 - 392, 1024 - 110, 1024 - 370], fill=(18, 12, 10))
    draw_tr.text((1024 - 386, 1024 - 388), "4.4km Battlefield Center (1:1 zoom)", fill=(255, 235, 160))
    draw_tr.rectangle([8, 8, 520, 56], fill=(18, 12, 10))
    draw_tr.text((16, 14), "GEONOSIS MACRO SATELLITE ALBEDO (2048x2048)", fill=(255, 225, 175))
    draw_tr.text((16, 34), f"Full mean RGB={tuple(int(round(x)) for x in macro_u8.mean(axis=(0, 1)))}", fill=(220, 200, 180))

    # --- PBR Panels (BL: dust, BR: mesa) ---
    def make_pbr_panel(prefix: str, title: str, stats: Dict[str, Tuple[float, float, float]]) -> Image.Image:
        alb_im = Image.open(TERRAIN_DIR / f"{prefix}.jpg")
        nrm_im = Image.open(TERRAIN_DIR / f"{prefix}_n.jpg")
        rgh_im = Image.open(TERRAIN_DIR / f"{prefix}_r.jpg")
        panel = Image.new("RGB", (1024, 1024), (20, 15, 12))

        t256 = alb_im.resize((256, 256), Image.Resampling.LANCZOS)
        for ty in (0, 256):
            for tx in (0, 256):
                panel.paste(t256, (tx, ty))

        alb_np = np.array(alb_im)
        alb_rolled = np.roll(np.roll(alb_np, 256, axis=0), 256, axis=1)
        panel.paste(Image.fromarray(alb_rolled[:512, :512], mode="RGB"), (512, 0))

        nrm_np = np.array(nrm_im)
        panel.paste(Image.fromarray(nrm_np[:512, :512], mode="RGB"), (0, 512))
        panel.paste(rgh_im.resize((512, 512), Image.Resampling.LANCZOS), (512, 512))

        d = ImageDraw.Draw(panel)
        d.line([(256, 0), (256, 18)], fill=(0, 255, 180), width=2)
        d.line([(256, 494), (256, 512)], fill=(0, 255, 180), width=2)
        d.line([(0, 256), (18, 256)], fill=(0, 255, 180), width=2)
        d.line([(494, 256), (512, 256)], fill=(0, 255, 180), width=2)
        d.line([(512, 0), (512, 1024)], fill=(255, 220, 150), width=2)
        d.line([(0, 512), (1024, 512)], fill=(255, 220, 150), width=2)

        s_m = stats["srgb_mean"]
        l_m = stats["lin_mean"]
        rgh_np = np.array(rgh_im, dtype=np.float32)[:, :, 0] / 255.0
        d.rectangle([8, 8, 504, 72], fill=(16, 12, 10))
        d.text((14, 12), f"{title} | 2x2 SEAMLESS CHECK (green ticks = wrap)", fill=(255, 225, 170))
        d.text((14, 30), f"sRGB mean:   ({s_m[0]:.4f}, {s_m[1]:.4f}, {s_m[2]:.4f})  RGB255={tuple(int(round(x)) for x in stats['rgb255_mean'])}", fill=(225, 215, 200))
        d.text((14, 48), f"Linear mean: ({l_m[0]:.4f}, {l_m[1]:.4f}, {l_m[2]:.4f})", fill=(195, 225, 255))

        d.rectangle([520, 8, 860, 32], fill=(16, 12, 10))
        d.text((526, 13), "1:1 Native Crop (wrapped across seam 0/2048)", fill=(255, 230, 175))
        d.rectangle([8, 520, 360, 544], fill=(16, 12, 10))
        d.text((14, 525), "OpenGL Normal Map (1:1 crop)", fill=(180, 220, 255))
        d.rectangle([520, 520, 990, 544], fill=(16, 12, 10))
        d.text((526, 525), f"Roughness: min={rgh_np.min():.3f} mean={rgh_np.mean():.3f} max={rgh_np.max():.3f}", fill=(255, 230, 175))
        return panel

    bl_img = make_pbr_panel("geonosis_dust", "geonosis_dust (2K PBR)", dust_stats)
    br_img = make_pbr_panel("geonosis_mesa", "geonosis_mesa (2K PBR)", mesa_stats)

    sheet = Image.new("RGB", (2048, 2048), (12, 10, 10))
    sheet.paste(tl_img, (0, 0))
    sheet.paste(tr_img, (1024, 0))
    sheet.paste(bl_img, (0, 1024))
    sheet.paste(br_img, (1024, 1024))
    d_all = ImageDraw.Draw(sheet)
    d_all.line([(1024, 0), (1024, 2048)], fill=(255, 240, 200), width=3)
    d_all.line([(0, 1024), (2048, 1024)], fill=(255, 240, 200), width=3)

    DIAG_SHEET_PATH.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(DIAG_SHEET_PATH, format="PNG")
    print(f"    Saved diagnostic sheet: {DIAG_SHEET_PATH}")


def main() -> None:
    t_start = time.perf_counter()
    rng = np.random.default_rng(SEED)

    h_m, cav_ao, drainage, craters = build_geonosis_dem(rng)
    macro_u8 = build_geonosis_macro_albedo(h_m, cav_ao, drainage, craters, rng)
    build_geonosis_dust_pbr(rng)
    build_geonosis_mesa_pbr(rng)

    print("\n================ VERIFICATION REPORT ================")
    dem_img = Image.open(DEM_DIR / "geonosis_dem_h16.png")
    dem_rgba = np.array(dem_img)
    assert dem_img.mode == "RGBA" and dem_img.size == (1024, 1024), f"Unexpected DEM spec: {dem_img.mode} {dem_img.size}"
    h_grid_01 = ((dem_rgba[:, :, 0].astype(np.float32) * 256.0 + dem_rgba[:, :, 1].astype(np.float32)) / 65535.0)
    h_grid_m = H_MIN + H_SPAN * h_grid_01

    print(f"DEM: {DEM_DIR / 'geonosis_dem_h16.png'} | mode={dem_img.mode} size={dem_img.size}")
    print(f"     min={h_grid_m.min():.2f} m, max={h_grid_m.max():.2f} m, mean={h_grid_m.mean():.2f} m")

    key_coords = [
        ("Rep. Ridge (0, +450)", 0.0, 450.0),
        ("Trippa Flats (0, -150)", 0.0, -150.0),
        ("CIS Basin (0, -1100)", 0.0, -1100.0),
        ("East Wall (+1400, -600)", 1400.0, -600.0),
        ("West Wall (-1400, -600)", -1400.0, -600.0),
        ("North Wall (0, -2200)", 0.0, -2200.0),
        ("Rep. Flank (-450, +550)", -450.0, 550.0),
        ("CIS Core L (-460, -1380)", -460.0, -1380.0),
        ("CIS Core R (+460, -1380)", 460.0, -1380.0),
    ]
    key_samples: List[Tuple[str, float, float, float]] = []
    print("Key Gameplay Coordinates (exact RealWorldTerrain.sample_height):")
    for lbl, wx, wz in key_coords:
        elev = sample_height_exact(h_grid_01, wx, wz)
        key_samples.append((lbl, wx, wz, elev))
        print(f"  {lbl:28s} -> y = {elev:+.2f} m")

    xs = np.linspace(ORIGIN_X, ORIGIN_X + WORLD_SIZE, DEM_SIZE, dtype=np.float32)
    zs = np.linspace(ORIGIN_Z, ORIGIN_Z + WORLD_SIZE, DEM_SIZE, dtype=np.float32)
    WX, WZ = np.meshgrid(xs, zs)
    for zname, m in [
        ("South Republic Ridge (z=+200..+900, |x|<=700)", (WZ >= 200) & (WZ <= 900) & (np.abs(WX) <= 700)),
        ("Central Trippa Flats (z=-750..+180, |x|<=950)", (WZ >= -750) & (WZ <= 180) & (np.abs(WX) <= 950)),
        ("North CIS Basin      (z=-1700..-780, |x|<=1100)", (WZ >= -1700) & (WZ <= -780) & (np.abs(WX) <= 1100)),
        ("Outer Mesas/Canyons  (|x|>1050 or z<-1750)", (np.abs(WX) > 1050) | (WZ < -1750)),
    ]:
        vals = h_grid_m[m]
        print(f"  {zname}: min={vals.min():+.1f}m, p10={np.percentile(vals,10):+.1f}m, med={np.median(vals):+.1f}m, p90={np.percentile(vals,90):+.1f}m, max={vals.max():+.1f}m")

    print("\nSeamlessness & PBR Stats:")
    for fname in ["geonosis_dust.jpg", "geonosis_dust_n.jpg", "geonosis_dust_r.jpg",
                  "geonosis_mesa.jpg", "geonosis_mesa_n.jpg", "geonosis_mesa_r.jpg"]:
        arr = np.array(Image.open(TERRAIN_DIR / fname))
        check_seamless(arr, fname)

    dust_stats = compute_color_stats(TERRAIN_DIR / "geonosis_dust.jpg")
    mesa_stats = compute_color_stats(TERRAIN_DIR / "geonosis_mesa.jpg")
    for name, st in [("geonosis_dust.jpg", dust_stats), ("geonosis_mesa.jpg", mesa_stats)]:
        print(f"\n  {name}:")
        print(f"    sRGB mean (0..1):    Color({st['srgb_mean'][0]:.4f}, {st['srgb_mean'][1]:.4f}, {st['srgb_mean'][2]:.4f})")
        print(f"    sRGB mean (0..255):  RGB({st['rgb255_mean'][0]:.1f}, {st['rgb255_mean'][1]:.1f}, {st['rgb255_mean'][2]:.1f})")
        print(f"    Linear mean (0..1):  Color({st['lin_mean'][0]:.4f}, {st['lin_mean'][1]:.4f}, {st['lin_mean'][2]:.4f})")

    for prefix in ["geonosis_dust", "geonosis_mesa"]:
        r_arr = np.array(Image.open(TERRAIN_DIR / f"{prefix}_r.jpg"), dtype=np.float32)[:, :, 0] / 255.0
        n_arr = np.array(Image.open(TERRAIN_DIR / f"{prefix}_n.jpg"), dtype=np.float32) / 255.0
        print(f"  {prefix}_r.jpg: min={r_arr.min():.3f}, mean={r_arr.mean():.3f}, max={r_arr.max():.3f}")
        print(f"  {prefix}_n.jpg: mean_rgb={np.round(n_arr.mean(axis=(0,1)), 4)}, std_rg={np.round(n_arr[:,:,:2].std(axis=(0,1)), 4)}")

    build_diagnostic_sheet(dem_rgba, macro_u8, dust_stats, mesa_stats, key_samples)
    print(f"\nDone in {time.perf_counter() - t_start:.2f}s!")


if __name__ == "__main__":
    main()
