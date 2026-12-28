"""
Omega Squadrons - Starkiller Base Complete AAA Overhaul
20 km x 20 km Ilum Glacial Alpine Terrain DEM & High-Contrast Macro Albedo Builder
==================================================================================
Strictly 7-bit ASCII.

Generates:
  1. assets/terrain/dem/starkiller_dem_h16.png
     1024x1024 lossless RGBA8 PNG matching RealWorldTerrain._load_dem_data():
       R = (h16 >> 8) & 0xFF   (high byte of 16-bit unsigned height)
       G = h16 & 0xFF          (low byte of 16-bit unsigned height)
       B = cavity_ao_u8        (8-bit multi-scale cavity ambient occlusion)
       A = 255
     World mapping verified against scripts/world/realworld_terrain.gd:
       world_size = 20000.0
       center_xz  = (0.0, -600.0)
       dem_origin = (-10000.0, -10600.0)
       h_min      = -150.0
       h_max      = +480.0
       Pixel X (col 0..1023) -> World X (-10000.0 .. +10000.0)
       Pixel Y (row 0..1023) -> World Z (-10600.0 .. +9400.0)
  2. assets/terrain/dem/starkiller_macro_albedo.jpg
     2048x2048 high-contrast snowy Ilum alpine / dark volcanic basalt macro texture
  3. Verification shaded-relief + macro + cross-section + 3D perspective preview PNG.

Run with Blender's bundled Python:
  "C:\\Program Files\\Blender Foundation\\Blender 5.3\\5.3\\python\\bin\\python.exe" tools\\build_sk_terrain_dem.py
"""

from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw


# ---------------------------------------------------------------------------
# Paths & Exact RealWorldTerrain Constants
# ---------------------------------------------------------------------------
REPO_ROOT = Path(r"C:\Users\roese\Documents\godot-squadrons")
DEM_DIR = REPO_ROOT / "assets" / "terrain" / "dem"
DEM_OUT_PATH = DEM_DIR / "starkiller_dem_h16.png"
MACRO_OUT_PATH = DEM_DIR / "starkiller_macro_albedo.jpg"
PREVIEW_OUT_PATH = Path(
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\starkiller_v273\agent01_dem_preview.png"
)

DEM_SIZE = 1024
MACRO_SIZE = 2048
JPEG_QUALITY = 94

WORLD_SIZE = 20000.0
CENTER_X = 0.0
CENTER_Z = -600.0
ORIGIN_X = CENTER_X - WORLD_SIZE * 0.5   # -10000.0
ORIGIN_Z = CENTER_Z - WORLD_SIZE * 0.5   # -10600.0
H_MIN = -150.0
H_MAX = 480.0
H_SPAN = H_MAX - H_MIN                   # 630.0

SEED = 20150273


# ---------------------------------------------------------------------------
# Pure-NumPy Mathematical, Multifractal & Erosion Primitives
# ---------------------------------------------------------------------------
def smoothstep(edge0: float | np.ndarray, edge1: float | np.ndarray, x: np.ndarray) -> np.ndarray:
    denom = np.asarray(edge1 - edge0, dtype=np.float32)
    safe = np.where(np.abs(denom) < 1e-8, np.where(denom < 0.0, -1e-8, 1e-8), denom)
    t = np.clip((x - edge0) / safe, 0.0, 1.0)
    return (t * t * (3.0 - 2.0 * t)).astype(np.float32)


def smootherstep(edge0: float | np.ndarray, edge1: float | np.ndarray, x: np.ndarray) -> np.ndarray:
    denom = np.asarray(edge1 - edge0, dtype=np.float32)
    safe = np.where(np.abs(denom) < 1e-8, np.where(denom < 0.0, -1e-8, 1e-8), denom)
    t = np.clip((x - edge0) / safe, 0.0, 1.0)
    return (t * t * t * (t * (t * 6.0 - 15.0) + 10.0)).astype(np.float32)


def soft_cap_high(h: np.ndarray, knee: float, ceiling: float) -> np.ndarray:
    """Smooth asymptotic soft-cap preventing flat plateau clipping near ceiling."""
    span = max(1.0, ceiling - knee)
    excess = np.maximum(0.0, h - knee)
    return np.where(h > knee, knee + span * np.tanh(excess / span), h).astype(np.float32)


def gaussian_blur_fft(arr: np.ndarray, sigma_px: float, periodic: bool = False) -> np.ndarray:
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


def periodic_fft_noise(
    shape: Tuple[int, int],
    beta: float,
    rng: np.random.Generator,
    min_freq: float = 1.0,
    max_freq: float = 1024.0,
) -> np.ndarray:
    h, w = shape
    fy = np.fft.fftfreq(h) * h
    fx = np.fft.rfftfreq(w) * w
    FX, FY = np.meshgrid(fx, fy)
    rad = np.sqrt(FX * FX + FY * FY).astype(np.float32)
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


def value_noise_2d(
    wx: np.ndarray,
    wz: np.ndarray,
    scale: float,
    ang: float,
    ox: float,
    oz: float,
    grid: np.ndarray,
) -> np.ndarray:
    ca, sa = math.cos(ang), math.sin(ang)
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
    return ((g00 + (g10 - g00) * fx) * (1.0 - fz) + (g01 + (g11 - g01) * fx) * fz).astype(np.float32)


def nonperiodic_fbm_world(
    wx: np.ndarray,
    wz: np.ndarray,
    base_scale: float,
    octaves: int,
    rng: np.random.Generator,
    persistence: float = 0.5,
    ridged: bool = False,
) -> np.ndarray:
    out = np.zeros(wx.shape, dtype=np.float32)
    amp = 1.0
    amp_sum = 0.0
    scale = base_scale
    for oct_i in range(octaves):
        grid = rng.random((256, 256), dtype=np.float32)
        ang = 0.6180339 * (oct_i + 1) * math.pi
        ox = float(rng.uniform(-500.0, 500.0))
        oz = float(rng.uniform(-500.0, 500.0))
        n = value_noise_2d(wx, wz, scale, ang, ox, oz, grid)
        if ridged:
            s = n * 2.0 - 1.0
            n = 1.0 - np.sqrt(s * s + 0.005)
            n = n * n
        out += n * amp
        amp_sum += amp
        amp *= persistence
        scale *= 0.5
    return (out / max(1e-6, amp_sum)).astype(np.float32)


def musgrave_ridged_world(
    wx: np.ndarray,
    wz: np.ndarray,
    base_scale: float,
    octaves: int,
    rng: np.random.Generator,
    lacunarity: float = 2.08,
    persistence: float = 0.52,
    gain: float = 1.85,
    sharpness: float = 0.0035,
    power: float = 1.65,
) -> np.ndarray:
    """
    Musgrave weighted ridged multifractal:
    Concentrates sharp secondary ribs and jagged alpine crags onto ridges
    while keeping glacial valley troughs smooth and wind-scoured.
    """
    out = np.zeros(wx.shape, dtype=np.float32)
    weight = np.ones(wx.shape, dtype=np.float32)
    amp = 1.0
    amp_sum = 0.0
    scale = base_scale
    for oct_i in range(octaves):
        grid = rng.random((256, 256), dtype=np.float32)
        ang = 0.7548776 * (oct_i + 1) * math.pi + 0.31
        ox = float(rng.uniform(-500.0, 500.0))
        oz = float(rng.uniform(-500.0, 500.0))
        n = value_noise_2d(wx, wz, scale, ang, ox, oz, grid)
        s = n * 2.0 - 1.0
        sig = np.clip(1.0 - np.sqrt(s * s + sharpness), 0.0, 1.0)
        sig = np.power(sig, power) * weight
        weight = np.clip(sig * gain, 0.12, 1.0)
        out += sig * amp
        amp_sum += amp
        amp *= persistence
        scale /= lacunarity
    return np.clip(out / max(1e-6, amp_sum * 0.72), 0.0, 1.35).astype(np.float32)


def dist_to_polyline_tapered(
    wx: np.ndarray,
    wz: np.ndarray,
    pts: List[Tuple[float, float, float]],
) -> Tuple[np.ndarray, np.ndarray]:
    min_d2 = np.full(wx.shape, 1e18, dtype=np.float32)
    best_w = np.full(wx.shape, 250.0, dtype=np.float32)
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


def make_dem_grid() -> Tuple[np.ndarray, np.ndarray]:
    xs = np.linspace(ORIGIN_X, ORIGIN_X + WORLD_SIZE, DEM_SIZE, dtype=np.float32)
    zs = np.linspace(ORIGIN_Z, ORIGIN_Z + WORLD_SIZE, DEM_SIZE, dtype=np.float32)
    return np.meshgrid(xs, zs)


def make_macro_grid() -> Tuple[np.ndarray, np.ndarray]:
    u_c = (np.arange(MACRO_SIZE, dtype=np.float32) + 0.5) / float(MACRO_SIZE)
    xs = ORIGIN_X + u_c * WORLD_SIZE
    zs = ORIGIN_Z + u_c * WORLD_SIZE
    return np.meshgrid(xs, zs)


def resample_dem_to_macro(arr_1024: np.ndarray) -> np.ndarray:
    """
    Exact coordinate-aligned bilinear resampling from 1024x1024 DEM grid
    (corners at u=0,1) onto 2048x2048 macro pixel centers ((i+0.5)/2048).
    Guarantees sub-meter alignment between macro albedo and GPU DEM vertices.
    """
    u_c = (np.arange(MACRO_SIZE, dtype=np.float32) + 0.5) / float(MACRO_SIZE)
    p = u_c * float(DEM_SIZE - 1)
    i0 = np.clip(np.floor(p).astype(np.int32), 0, DEM_SIZE - 1)
    i1 = np.minimum(i0 + 1, DEM_SIZE - 1)
    f = (p - i0).astype(np.float32)

    # Separable bilinear interpolation along X then Z
    row0 = arr_1024[:, i0] * (1.0 - f[None, :]) + arr_1024[:, i1] * f[None, :]
    out = row0[i0, :] * (1.0 - f[:, None]) + row0[i1, :] * f[:, None]
    return out.astype(np.float32)


def thermal_talus_and_d8_erosion(
    h_m: np.ndarray,
    erode_mask: np.ndarray,
    talus_slope: float = 1.16,
    talus_iters: int = 8,
    incision_strength: float = 14.0,
) -> Tuple[np.ndarray, np.ndarray]:
    """Thermal talus relaxation + D8 glacial couloir/avalanche gully incision."""
    cell_m = WORLD_SIZE / float(DEM_SIZE - 1)
    talus_thresh = cell_m * talus_slope
    h = h_m.astype(np.float32, copy=True)
    prot = np.clip(erode_mask, 0.0, 1.0).astype(np.float32)

    for _ in range(talus_iters):
        dh_n = h - np.roll(h, 1, axis=0)
        dh_s = h - np.roll(h, -1, axis=0)
        dh_w = h - np.roll(h, 1, axis=1)
        dh_e = h - np.roll(h, -1, axis=1)
        dh_n[0, :] = 0.0
        dh_s[-1, :] = 0.0
        dh_w[:, 0] = 0.0
        dh_e[:, -1] = 0.0
        ex_n = np.maximum(0.0, dh_n - talus_thresh)
        ex_s = np.maximum(0.0, dh_s - talus_thresh)
        ex_w = np.maximum(0.0, dh_w - talus_thresh)
        ex_e = np.maximum(0.0, dh_e - talus_thresh)
        loss = (ex_n + ex_s + ex_w + ex_e) * 0.12 * prot
        dep = np.zeros_like(h)
        dep[1:, :] += ex_n[:-1, :] * 0.12 * prot[:-1, :]
        dep[:-1, :] += ex_s[1:, :] * 0.12 * prot[1:, :]
        dep[:, 1:] += ex_w[:, :-1] * 0.12 * prot[:, :-1]
        dep[:, :-1] += ex_e[:, 1:] * 0.12 * prot[:, 1:]
        h = h - loss + dep * prot

    h_flow = gaussian_blur_fft(h, 1.15, periodic=False)
    n_offsets = [
        (-1, 0, 1.0),
        (1, 0, 1.0),
        (0, -1, 1.0),
        (0, 1, 1.0),
        (-1, -1, 1.4142),
        (-1, 1, 1.4142),
        (1, -1, 1.4142),
        (1, 1, 1.4142),
    ]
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
    drainage_01 = np.clip(np.log1p(np.maximum(0.0, flow_2d - 1.0)) / 6.0, 0.0, 1.0).astype(np.float32)
    drainage_soft = np.clip(gaussian_blur_fft(drainage_01, 1.05, periodic=False), 0.0, 1.0)

    gy, gx = np.gradient(h, cell_m)
    slope_mag = np.sqrt(gx * gx + gy * gy)
    incision = (np.maximum(0.0, drainage_soft) ** 1.38) * smoothstep(0.08, 0.48, slope_mag) * incision_strength * prot
    h -= incision
    return h, drainage_soft


def soften_dem_border(h_m: np.ndarray) -> np.ndarray:
    u_edge = np.minimum(np.linspace(0.0, 1.0, DEM_SIZE), np.linspace(1.0, 0.0, DEM_SIZE))[None, :]
    v_edge = np.minimum(np.linspace(0.0, 1.0, DEM_SIZE), np.linspace(1.0, 0.0, DEM_SIZE))[:, None]
    border_keep = smoothstep(0.0, 0.028, np.minimum(u_edge, v_edge)).astype(np.float32)
    h_smooth = gaussian_blur_fft(h_m, 14.0, periodic=False)
    out = h_smooth * (1.0 - border_keep) + h_m * border_keep
    return np.clip(out, H_MIN + 2.0, H_MAX - 8.0).astype(np.float32)


def compute_cavity_ao(h_m: np.ndarray, drainage_soft: np.ndarray) -> np.ndarray:
    blur_s = gaussian_blur_fft(h_m, 2.2, periodic=False)
    blur_m = gaussian_blur_fft(h_m, 9.5, periodic=False)
    blur_l = gaussian_blur_fft(h_m, 32.0, periodic=False)
    diff_s = (h_m - blur_s) / 11.0
    diff_m = (h_m - blur_m) / 38.0
    diff_l = (h_m - blur_l) / 108.0
    cav = (
        0.54
        + 0.22 * np.tanh(diff_s * 1.45)
        + 0.18 * np.tanh(diff_m * 1.30)
        + 0.12 * np.tanh(diff_l * 1.15)
    )
    cav -= drainage_soft * 0.14 * (1.0 - smoothstep(-95.0, 85.0, h_m))
    return np.clip(cav, 0.05, 0.98).astype(np.float32)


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


# ---------------------------------------------------------------------------
# Architectural Footprint Masks (shared cleanly between DEM & Macro Albedo)
# ---------------------------------------------------------------------------
def build_footprint_masks(wx: np.ndarray, wz: np.ndarray) -> Dict[str, np.ndarray]:
    """
    Computes exact analytical masks for all 5 Starkiller Base hero footprints:
      1. Equatorial Oscillator Trench: X in [-215..+215], Z in [-1350..+400], Y = -120m
      2. Thermal Oscillator Apron:     X in [-310..+310], Z in [-820..-460],  Y = -120m
      3. Solar Collector Caldera:      center (0, -1520), r ~ 340m, floor -135m
      4. First Order Rally Promontory: center (-520, +120), X in [-720..-340], Z in [-60..+300], Y = +18m
      5. East Cliff Hangar Shelf:      center (+560, -180), r ~ 180m, Y = +10m
    """
    # 1. Thermal Oscillator Apron (exact dead-flat pad out to +/-318m, [-828..-452])
    osc_flat_x = smootherstep(328.0, 316.0, np.abs(wx))
    osc_flat_z = smootherstep(-836.0, -824.0, wz) * smootherstep(-444.0, -456.0, wz)
    osc_flat = osc_flat_x * osc_flat_z

    # 2. Equatorial Oscillator Trench (exact dead-flat floor across [-215..+215], Z in [-1350..+400])
    # Slightly pad X to 217m so bilinear sampling at exact X = +/-215m reads -120.00m
    trench_flat_x = smootherstep(224.0, 217.0, np.abs(wx))
    trench_flat_z = smootherstep(-1360.0, -1330.0, wz) * smootherstep(416.0, 398.0, wz)
    trench_flat = trench_flat_x * trench_flat_z

    # Combined -120m trench + oscillator floor
    basin_120_flat = np.maximum(osc_flat, trench_flat)

    # 3. Solar Collector Caldera around (0, -1520)
    cal_r = np.sqrt(wx * wx + (wz + 1520.0) ** 2)
    cal_floor_flat = smootherstep(238.0, 220.0, cal_r)
    cal_pit_env = smootherstep(365.0, 325.0, cal_r)
    cal_rim_ring = smootherstep(290.0, 355.0, cal_r) * smootherstep(560.0, 415.0, cal_r)

    # 4. First Order Rally Cliff Promontory: X in [-720..-340], Z in [-60..+300], Y = +18m
    # Padded 6m beyond exact bounds so every interior/edge point in [-720..-340]x[-60..+300] is exact +18.00m
    rally_x = smootherstep(-736.0, -724.0, wx) * smootherstep(-326.0, -336.0, wx)
    rally_z = smootherstep(-74.0, -64.0, wz) * smootherstep(314.0, 304.0, wz)
    rally_flat = rally_x * rally_z

    # 5. East Cliff Hangar Shelf: centered at (+560, -180), radius ~180m, Y = +10m
    hangar_r = np.sqrt((wx - 560.0) ** 2 + (wz + 180.0) ** 2)
    hangar_flat = smootherstep(192.0, 178.0, hangar_r)

    return {
        "osc_flat": osc_flat.astype(np.float32),
        "trench_flat": trench_flat.astype(np.float32),
        "basin_120_flat": basin_120_flat.astype(np.float32),
        "cal_r": cal_r.astype(np.float32),
        "cal_floor_flat": cal_floor_flat.astype(np.float32),
        "cal_pit_env": cal_pit_env.astype(np.float32),
        "cal_rim_ring": cal_rim_ring.astype(np.float32),
        "rally_flat": rally_flat.astype(np.float32),
        "hangar_r": hangar_r.astype(np.float32),
        "hangar_flat": hangar_flat.astype(np.float32),
    }


# ---------------------------------------------------------------------------
# 1. Build 1024x1024 Ilum Glacial Mountain & Starkiller Base DEM
# ---------------------------------------------------------------------------
def build_starkiller_dem(rng: np.random.Generator) -> Tuple[np.ndarray, np.ndarray, np.ndarray, Dict[str, np.ndarray]]:
    print("[1/3] Sculpting 20 km x 20 km Ilum glacial alpine mountain range & Starkiller footprints...")
    WX, WZ = make_dem_grid()
    masks = build_footprint_masks(WX, WZ)

    # Multi-scale tectonic domain warping for organic sweeping alpine ridge chains
    w1_x = (nonperiodic_fbm_world(WX, WZ, 4400.0, 4, rng, 0.52) - 0.5) * 2600.0
    w1_z = (nonperiodic_fbm_world(WX + 2350.0, WZ - 1820.0, 4400.0, 4, rng, 0.52) - 0.5) * 2600.0
    w2_x = (nonperiodic_fbm_world(WX - 910.0, WZ + 1240.0, 1280.0, 4, rng, 0.54) - 0.5) * 580.0
    w2_z = (nonperiodic_fbm_world(WX + 1480.0, WZ + 730.0, 1280.0, 4, rng, 0.54) - 0.5) * 580.0
    WXw = WX + w1_x + w2_x * 0.65
    WZw = WZ + w1_z + w2_z * 0.65

    # Hierarchical Alpine Multifractal Fields (Musgrave weighted ridges = crisp aretes + smooth valleys!)
    tectonic = nonperiodic_fbm_world(WXw, WZw, 6200.0, 4, rng, 0.52)
    basin_mod = nonperiodic_fbm_world(WX + w2_x * 0.7, WZ + w2_z * 0.7, 2900.0, 4, rng, 0.50)
    arete_major = musgrave_ridged_world(WXw * 1.10, WZw * 1.10, 3100.0, 5, rng, lacunarity=2.06, persistence=0.53, gain=1.90, sharpness=0.0032, power=1.65)
    arete_sharp = musgrave_ridged_world(WX + w2_x * 0.90, WZ + w2_z * 0.90, 1180.0, 4, rng, lacunarity=2.12, persistence=0.52, gain=1.80, sharpness=0.0040, power=1.55)
    crag_fine = nonperiodic_fbm_world(WX, WZ, 260.0, 4, rng, 0.54, ridged=True)
    snow_drift = nonperiodic_fbm_world(WX * 0.84 + WZ * 0.54, -WX * 0.54 + WZ * 0.84, 540.0, 3, rng, 0.50)

    # Radial & directional theater composition:
    # Massive alpine amphitheater on West, Northwest, North, East & Outer Ring (peaks up to +440m!)
    dist_c = np.sqrt((WX - CENTER_X) ** 2 + (WZ - CENTER_Z) ** 2)
    outer_ring = smoothstep(1400.0, 6400.0, dist_c)
    north_range = smoothstep(-1750.0, -4400.0, WZ)
    west_range = smoothstep(-780.0, -2800.0, WX)
    east_range = smoothstep(820.0, 3000.0, WX)
    south_corridor = smoothstep(260.0, 2100.0, WZ) * (1.0 - smoothstep(850.0, 2600.0, np.abs(WX)))

    # Hero alpine ridge spines framing the Rally Promontory (33823.webp!), Caldera & Trench!
    # A. West / Northwest Rally Backdrop Massif: soaring jagged snow-basalt wall behind (-520, +120)!
    sp_wnw_d, sp_wnw_w = dist_to_polyline_tapered(
        WX + w2_x * 0.45,
        WZ + w2_z * 0.45,
        [
            (-1650.0, 1250.0, 720.0),
            (-1420.0, 320.0, 620.0),
            (-1560.0, -520.0, 680.0),
            (-2350.0, -1650.0, 920.0),
            (-4200.0, -3400.0, 1400.0),
        ],
    )
    wnw_massif = smootherstep(sp_wnw_w * 2.15, sp_wnw_w * 0.25, sp_wnw_d) * smoothstep(-740.0, -1080.0, WX)

    # B. Northern Ilum Crown Twin Massifs flanking behind Solar Collector Caldera (0, -1520)
    sp_nw_crown_d, sp_nw_crown_w = dist_to_polyline_tapered(
        WX + w2_x * 0.45,
        WZ + w2_z * 0.45,
        [
            (-4800.0, -4600.0, 1500.0),
            (-2200.0, -3150.0, 980.0),
            (-920.0, -2550.0, 740.0),
        ],
    )
    sp_ne_crown_d, sp_ne_crown_w = dist_to_polyline_tapered(
        WX + w2_x * 0.45,
        WZ + w2_z * 0.45,
        [
            (960.0, -2600.0, 760.0),
            (2250.0, -3300.0, 980.0),
            (4900.0, -4800.0, 1500.0),
        ],
    )
    north_crown = np.maximum(
        smootherstep(sp_nw_crown_w * 2.1, sp_nw_crown_w * 0.25, sp_nw_crown_d),
        smootherstep(sp_ne_crown_w * 2.1, sp_ne_crown_w * 0.25, sp_ne_crown_d),
    ) * smoothstep(-1880.0, -2350.0, WZ)

    # C. East Alpine Range framing behind East Cliff Hangar Shelf (+560, -180)
    sp_east_d, sp_east_w = dist_to_polyline_tapered(
        WX + w2_x * 0.45,
        WZ + w2_z * 0.45,
        [
            (1750.0, 1300.0, 760.0),
            (1520.0, 150.0, 680.0),
            (1680.0, -950.0, 760.0),
            (2850.0, -2350.0, 1100.0),
            (4800.0, -3200.0, 1450.0),
        ],
    )
    east_massif = smootherstep(sp_east_w * 2.1, sp_east_w * 0.25, sp_east_d) * smoothstep(780.0, 1120.0, WX)

    hero_boost = np.clip(wnw_massif * 0.88 + north_crown * 0.92 + east_massif * 0.80, 0.0, 1.15)

    # Combine tectonic envelope + sweeping glacial valleys + razor-sharp alpine peaks (up to +440m!)
    range_env = (
        tectonic * 0.46
        + basin_mod * 0.30
        + outer_ring * 0.32
        + north_range * 0.22
        + np.maximum(west_range, east_range) * 0.16
        + hero_boost * 0.36
        - south_corridor * 0.32
    )
    massif_body = smoothstep(0.30, 0.72, range_env)
    peak_zone = smoothstep(0.46, 0.90, range_env)

    # Crisp wind-scoured glacial valley floor baseline (-78..-24m)
    glacier_valley = -72.0 + (tectonic - 0.38) * 44.0 + (snow_drift - 0.5) * 16.0

    # Towering Dolomites/Ilum pyramidal alpine horn heights (sharp pointed peaks, ZERO flat-top clipping!):
    # Raise peaks organically with sharp pyramidal power curves so summits stay razor-pointed!
    ridge_hi = np.power(np.clip(arete_major, 0.0, 1.2), 1.55)
    ridge_sec = np.power(np.clip(arete_sharp, 0.0, 1.2), 1.45)
    alpine_h = (
        glacier_valley
        + massif_body * (92.0 + 185.0 * ridge_hi)
        + peak_zone * (168.0 * np.power(ridge_hi, 1.25) + 92.0 * ridge_sec)
        + hero_boost * (52.0 + 148.0 * np.power(np.clip(arete_major * 0.62 + arete_sharp * 0.38, 0.0, 1.2), 1.45))
        - south_corridor * 52.0
    )

    # Gentle organic asymmetric alpine saddle valleys (NO straight radial canals!)
    gl_x = WX + w1_x * 0.48 + w2_x * 0.85
    gl_z = WZ + w1_z * 0.48 + w2_z * 0.85
    saddle_n = nonperiodic_fbm_world(gl_x * 0.65, gl_z * 0.65, 3600.0, 4, rng, 0.52)
    alpine_h -= smoothstep(0.60, 0.88, saddle_n) * 95.0 * smoothstep(1600.0, 4200.0, dist_c)

    # Normalize highest spikes cleanly to +458m WITHOUT flat-top tanh saturation!
    h_peak_max = float(np.percentile(alpine_h, 99.98))
    if h_peak_max > 452.0:
        over = np.maximum(0.0, alpine_h - 140.0)
        scale_k = (452.0 - 140.0) / max(1.0, h_peak_max - 140.0)
        alpine_h = np.where(alpine_h > 140.0, 140.0 + over * scale_k, alpine_h).astype(np.float32)

    # -----------------------------------------------------------------------
    # Organic Sweeping Mid-Basin Snowy Foothills Flanking the Trench (ZERO rectangular bathtub wall!)
    # -----------------------------------------------------------------------
    basin_r_warp = np.sqrt(((WX + (basin_mod - 0.5) * 420.0) * 1.15) ** 2 + ((WZ + 480.0 + (snow_drift - 0.5) * 380.0) * 0.72) ** 2)
    flank_radial = smootherstep(1550.0, 740.0, basin_r_warp)
    # Release mountains directly behind the Rally Promontory (X < -730) so sharp snowy peaks tower behind the citadel (33823.webp!)
    rally_back_release = 1.0 - smoothstep(-725.0, -980.0, WX) * smoothstep(-500.0, 60.0, WZ) * smoothstep(820.0, 320.0, WZ)
    flank_mask = flank_radial * rally_back_release

    flank_plat_y = (
        -12.0
        + (snow_drift - 0.5) * 22.0
        + (arete_sharp - 0.42) * 34.0
        + smoothstep(320.0, 1080.0, np.abs(WX)) * 42.0
    )
    flank_plat_y = np.clip(flank_plat_y, -32.0, 62.0)
    h_m = alpine_h * (1.0 - flank_mask * 0.78) + flank_plat_y * (flank_mask * 0.78)

    # Broad southern glacial approach valley opening south of trench entrance (Z > +400)
    app_mask = (
        smootherstep(290.0, 680.0, WZ)
        * smootherstep(1250.0, 420.0, np.abs(WX))
        * smootherstep(4800.0, 1800.0, WZ)
    )
    app_y = -106.0 + (snow_drift - 0.5) * 14.0 + (np.abs(WX) / 980.0) ** 2 * 56.0
    h_m = h_m * (1.0 - app_mask * 0.86) + app_y * (app_mask * 0.86)

    # Deep snow-basalt chasm directly south of the Rally Promontory (X in [-720..-215], Z in [+310..+920])
    # so the Rally terrace juts dramatically out as a cantilevered cliff prow (matching 33823.webp!)
    rally_s_chasm = (
        smootherstep(-860.0, -640.0, WX)
        * smootherstep(-120.0, -240.0, WX)
        * smootherstep(306.0, 415.0, WZ)
        * smootherstep(1250.0, 640.0, WZ)
    )
    chasm_s_y = -104.0 + (crag_fine - 0.5) * 18.0
    h_m = h_m * (1.0 - rally_s_chasm * 0.84) + chasm_s_y * (rally_s_chasm * 0.84)

    # -----------------------------------------------------------------------
    # FOOTPRINT 4 & 5: Elevated Cliff Shelves (Rally Promontory + East Hangar)
    # Sculpted BEFORE trench carving so the trench cleanly slices their cliff faces!
    # -----------------------------------------------------------------------
    # First Order Rally Cliff Promontory: (-520, +120), X in [-720..-340], Z in [-60..+300], Y = +18.0m
    # Broad blend skirt (west/north/south rock buttresses) + crisp flat concrete shelf
    rally_skirt_x = smootherstep(-840.0, -724.0, WX) * smootherstep(-255.0, -335.0, WX)
    rally_skirt_z = smootherstep(-185.0, -64.0, WZ) * smootherstep(390.0, 304.0, WZ)
    rally_skirt = rally_skirt_x * rally_skirt_z
    # Add craggy basalt cliff shoulder around the Rally edge
    rally_target = 18.0 + (crag_fine - 0.5) * 10.0 * (1.0 - masks["rally_flat"])
    h_m = h_m * (1.0 - rally_skirt) + rally_target * rally_skirt
    h_m = h_m * (1.0 - masks["rally_flat"]) + 18.0 * masks["rally_flat"]

    # East Cliff Hangar Shelf: (+560, -180), radius ~180m, Y = +10.0m
    hangar_skirt = smootherstep(265.0, 178.0, masks["hangar_r"])
    hangar_target = 10.0 + (crag_fine - 0.5) * 8.0 * (1.0 - masks["hangar_flat"])
    h_m = h_m * (1.0 - hangar_skirt) + hangar_target * hangar_skirt
    h_m = h_m * (1.0 - masks["hangar_flat"]) + 10.0 * masks["hangar_flat"]

    # -----------------------------------------------------------------------
    # FOOTPRINT 3: Solar Collector Caldera around (0, -1520), radius ~340m
    # Floor = -135.0m, steep circular terraced walls, rugged rim = -10..+60m
    # -----------------------------------------------------------------------
    cal_r = masks["cal_r"]
    # Sculpted caldera rim elevation (-10..+60m: lower on south flanks, higher on north back wall)
    cal_north_bias = smoothstep(-1320.0, -1820.0, WZ)
    cal_rim_y = (
        6.0
        + cal_north_bias * 34.0
        + (crag_fine - 0.45) * 28.0
        + (arete_sharp - 0.45) * 20.0
    )
    cal_rim_y = np.clip(cal_rim_y, -8.0, 58.0)
    # Apply sculpted caldera rim band (r ~ 315..520m), except where trench enters from south
    south_entry_cut = smootherstep(265.0, 215.0, np.abs(WX)) * smootherstep(-1420.0, -1240.0, WZ)
    rim_blend = masks["cal_rim_ring"] * (1.0 - south_entry_cut * 0.92)
    h_m = h_m * (1.0 - rim_blend * 0.82) + cal_rim_y * (rim_blend * 0.82)

    # Crisp 2-tier circular blasted caldera wall from r = 222m (-135m) to r = 345m (rim)
    cal_jitter = (crag_fine - 0.5) * 14.0 * smoothstep(235.0, 325.0, cal_r)
    cal_wt = np.clip((cal_r + cal_jitter - 222.0) / 122.0, 0.0, 1.0)
    cal_wall_step = (
        smoothstep(0.02, 0.34, cal_wt) * 0.52
        + smoothstep(0.46, 0.72, cal_wt) * 0.30
        + smoothstep(0.78, 0.99, cal_wt) * 0.18
    )
    cal_carve = 1.0 - cal_wall_step
    h_m = h_m * (1.0 - cal_carve) + (-135.0) * cal_carve

    # -----------------------------------------------------------------------
    # FOOTPRINT 1 & 2: Equatorial Oscillator Trench + Thermal Oscillator Apron
    # Trench: X in [-215..+215], Z in [-1350..+400], floor Y = -120.0m
    # Apron:  X in [-310..+310], Z in [-820..-460],  floor Y = -120.0m
    # Crisp terraced walls rising sharply to Y = -30..+40m outside |X| > 240m!
    # -----------------------------------------------------------------------
    # Oscillator widening envelope along Z in [-820..-460]
    osc_z_widen = smootherstep(-852.0, -822.0, WZ) * smootherstep(-428.0, -458.0, WZ)
    trench_half_w = 216.0 + osc_z_widen * 98.0  # 216m trench -> 314m Oscillator apron

    # Trench longitudinal envelope: Z in [-1350..+400], smoothly feathering out past +400 into approach valley
    trench_z_env = smootherstep(-1410.0, -1330.0, WZ) * smootherstep(510.0, 398.0, WZ)

    # Crisp 2-tier terraced walls rising VERY sharply outside |X| > trench_half_w:
    # Step 1 (0..28m outside floor edge -> X=216..244m): sheer primary basalt/concrete wall rising ~68% of height!
    # Bench  (28..44m outside floor edge -> X=244..260m): crisp terraced gun-emplacement/rock shelf!
    # Step 2 (44..72m outside floor edge -> X=260..288m): upper terraced cliff wall reaching full rim (-30..+40m)!
    wall_jitter = (crag_fine - 0.5) * 10.0 * smoothstep(trench_half_w + 10.0, trench_half_w + 55.0, np.abs(WX))
    # Suppress jitter right along the Rally Promontory east cliff so the concrete shelf stays razor-clean
    wall_jitter *= 1.0 - smoothstep(-95.0, -40.0, WZ) * smoothstep(340.0, 280.0, WZ) * smoothstep(-240.0, -335.0, WX)
    dx_wall = np.abs(WX) + wall_jitter - trench_half_w
    wall_t = np.clip(dx_wall / 72.0, 0.0, 1.0)
    wall_step = (
        smoothstep(0.00, 0.36, wall_t) * 0.66
        + smoothstep(0.50, 0.78, wall_t) * 0.24
        + smoothstep(0.82, 0.99, wall_t) * 0.10
    )
    trench_carve = (1.0 - wall_step) * trench_z_env

    # Where trench enters the Solar Collector Caldera (cal_r < 268m), step smoothly -120m -> -135m
    cal_step_in = smootherstep(268.0, 224.0, cal_r)
    trench_floor_y = -120.0 - 15.0 * cal_step_in

    # Apply trench carve (preserving deeper caldera floor wherever caldera is already lower)
    trench_blended = h_m * (1.0 - trench_carve) + trench_floor_y * trench_carve
    h_m = np.where(cal_carve > 0.35, np.minimum(h_m, trench_blended), trench_blended)

    # Add fine alpine basalt crag micro-relief ONLY on steep natural mountain slopes
    cell_m = WORLD_SIZE / float(DEM_SIZE - 1)
    gy0, gx0 = np.gradient(h_m, cell_m)
    sl0 = np.sqrt(gx0 * gx0 + gy0 * gy0)
    any_flat_prot = np.clip(
        masks["basin_120_flat"]
        + masks["cal_floor_flat"]
        + masks["rally_flat"]
        + masks["hangar_flat"],
        0.0,
        1.0,
    )
    arch_wall_prot = np.clip(
        trench_carve * 1.1
        + cal_carve * 1.1
        + smootherstep(trench_half_w + 95.0, trench_half_w, np.abs(WX)) * trench_z_env * 0.85
        + rally_skirt
        + hangar_skirt,
        0.0,
        1.0,
    )
    h_m += (crag_fine - 0.45) * 22.0 * smoothstep(0.22, 0.56, sl0) * (1.0 - arch_wall_prot)

    # Thermal talus & D8 glacial avalanche couloir erosion on natural mountain slopes
    h_m, drainage_soft = thermal_talus_and_d8_erosion(
        h_m,
        erode_mask=1.0 - np.clip(arch_wall_prot + any_flat_prot, 0.0, 1.0),
        talus_slope=1.18,
        talus_iters=8,
        incision_strength=13.5,
    )

    # Final precision pin of all 5 hero flat architectural floors & shelves (0.00m drift!)
    h_m = h_m * (1.0 - masks["basin_120_flat"]) + trench_floor_y * masks["basin_120_flat"]
    h_m = h_m * (1.0 - masks["cal_floor_flat"]) + (-135.0) * masks["cal_floor_flat"]
    h_m = h_m * (1.0 - masks["rally_flat"]) + 18.0 * masks["rally_flat"]
    h_m = h_m * (1.0 - masks["hangar_flat"]) + 10.0 * masks["hangar_flat"]

    # Soften extreme 20km perimeter edges so horizon clipmap skirt never bands
    h_m = soften_dem_border(h_m)

    # Re-pin central footprints once more after border pass (border is >9.5km away anyway)
    h_m = h_m * (1.0 - masks["basin_120_flat"]) + trench_floor_y * masks["basin_120_flat"]
    h_m = h_m * (1.0 - masks["cal_floor_flat"]) + (-135.0) * masks["cal_floor_flat"]
    h_m = h_m * (1.0 - masks["rally_flat"]) + 18.0 * masks["rally_flat"]
    h_m = h_m * (1.0 - masks["hangar_flat"]) + 10.0 * masks["hangar_flat"]

    # Compute 3-scale cavity ambient occlusion for Blue channel of DEM
    cavity_ao = compute_cavity_ao(h_m, drainage_soft)
    # Clean grounded occlusion on flat concrete decks (slight darkening near cliff walls, even deck center)
    flat_decks = np.maximum(masks["osc_flat"], np.maximum(masks["rally_flat"], masks["hangar_flat"]))
    cavity_ao = np.where(flat_decks > 0.65, np.clip(cavity_ao, 0.48, 0.72), cavity_ao)

    # Pack lossless 16-bit height + 8-bit cavity AO into RGBA8 PNG for RealWorldTerrain.gd
    h01 = np.clip((h_m - H_MIN) / H_SPAN, 0.0, 1.0)
    h16 = np.clip(np.round(h01 * 65535.0), 0, 65535).astype(np.uint16)
    dem_rgba = np.empty((DEM_SIZE, DEM_SIZE, 4), dtype=np.uint8)
    dem_rgba[:, :, 0] = (h16 >> 8).astype(np.uint8)
    dem_rgba[:, :, 1] = (h16 & 0xFF).astype(np.uint8)
    dem_rgba[:, :, 2] = np.clip(np.round(cavity_ao * 255.0), 0, 255).astype(np.uint8)
    dem_rgba[:, :, 3] = 255

    DEM_DIR.mkdir(parents=True, exist_ok=True)
    Image.fromarray(dem_rgba, mode="RGBA").save(DEM_OUT_PATH, format="PNG", compress_level=6)
    print(f"    Saved {DEM_OUT_PATH} ({DEM_OUT_PATH.stat().st_size:,} bytes, 1024x1024 RGBA8 RG16+AO)")

    extras = {
        "trench_carve": trench_carve.astype(np.float32),
        "cal_carve": cal_carve.astype(np.float32),
        "drainage": drainage_soft.astype(np.float32),
    }
    return h_m, cavity_ao, drainage_soft, extras


# ---------------------------------------------------------------------------
# 2. Build 2048x2048 Film-Reference High-Contrast Ilum Macro Albedo
# ---------------------------------------------------------------------------
def build_starkiller_macro_albedo(
    h_1024: np.ndarray,
    cav_1024: np.ndarray,
    drain_1024: np.ndarray,
    extras: Dict[str, np.ndarray],
    rng: np.random.Generator,
) -> np.ndarray:
    print("[2/3] Painting 2048x2048 high-contrast film-reference Ilum snow/basalt macro albedo...")
    h_2k = resample_dem_to_macro(h_1024)
    cav_2k = np.clip(resample_dem_to_macro(cav_1024), 0.0, 1.0)
    drain_2k = np.clip(resample_dem_to_macro(drain_1024), 0.0, 1.0)
    trench_2k = np.clip(resample_dem_to_macro(extras["trench_carve"]), 0.0, 1.0)
    cal_2k = np.clip(resample_dem_to_macro(extras["cal_carve"]), 0.0, 1.0)

    WX, WZ = make_macro_grid()
    masks_2k = build_footprint_masks(WX, WZ)

    cell_2k = WORLD_SIZE / float(MACRO_SIZE)
    gy, gx = np.gradient(h_2k, cell_2k)
    slope = np.sqrt(gx * gx + gy * gy)
    steep = slope / np.sqrt(1.0 + slope * slope)

    # World-space geological & wind-sculpted textures
    geo_broad = nonperiodic_fbm_world(WX, WZ, 2400.0, 4, rng, 0.52)
    geo_med = nonperiodic_fbm_world(WX + 840.0, WZ - 1120.0, 480.0, 4, rng, 0.54)
    geo_crag = musgrave_ridged_world(WX - 420.0, WZ + 610.0, 210.0, 4, rng, persistence=0.55, gain=1.75)
    wind_u = WX * 0.84 - WZ * 0.54
    wind_v = WX * 0.54 + WZ * 0.84
    sastrugi = nonperiodic_fbm_world(wind_u * 0.44, wind_v * 1.92, 340.0, 4, rng, 0.52)
    fine_grain = periodic_fft_noise((MACRO_SIZE, MACRO_SIZE), beta=1.20, rng=rng, min_freq=36.0, max_freq=920.0)

    # Film-reference 33823.webp Ilum Arctic Palette (strictly cool R <= G <= B, bold contrast!)
    c_snow_crest = np.array([242.0, 247.0, 253.0], dtype=np.float32) / 255.0   # crisp bright snow ridges
    c_snow_mid = np.array([204.0, 219.0, 236.0], dtype=np.float32) / 255.0     # wind-packed snow slopes
    c_ice_shadow = np.array([116.0, 144.0, 178.0], dtype=np.float32) / 255.0   # deep icy steel-blue glacial shadows
    c_glac_deep = np.array([88.0, 118.0, 154.0], dtype=np.float32) / 255.0     # deep crevasse / couloir blue-ice
    c_spruce_sh = np.array([102.0, 124.0, 142.0], dtype=np.float32) / 255.0    # alpine pine belt cool shadow
    c_basalt_abyss = np.array([24.0, 30.0, 40.0], dtype=np.float32) / 255.0    # dark wet volcanic basalt clefts
    c_basalt_mid = np.array([46.0, 56.0, 70.0], dtype=np.float32) / 255.0      # exposed Ilum cliff basalt
    c_basalt_hi = np.array([82.0, 95.0, 114.0], dtype=np.float32) / 255.0      # wind-scoured basalt facets
    c_conc_deck = np.array([86.0, 96.0, 110.0], dtype=np.float32) / 255.0      # brutalist First Order concrete
    c_conc_grime = np.array([44.0, 50.0, 60.0], dtype=np.float32) / 255.0      # blast-scorched concrete / grime
    c_cal_scorch = np.array([32.0, 38.0, 48.0], dtype=np.float32) / 255.0      # collector pit thermal char

    # 1. Base sweeping arctic snowfields: crisp snow-white ridges vs wind-scoured mid snow
    ridge_crest = np.clip(smoothstep(0.42, 0.84, cav_2k) * 0.65 + sastrugi * 0.35, 0.0, 1.0)
    alb = c_snow_mid[None, None, :] * (1.0 - ridge_crest[:, :, None]) + c_snow_crest[None, None, :] * ridge_crest[:, :, None]

    # 2. Deep icy steel-blue glacial shadows in recessed basins, cirques & couloirs
    valley_ice = np.clip(
        smoothstep(0.56, 0.16, cav_2k) * 0.65
        + smoothstep(0.28, 0.74, drain_2k) * 0.55,
        0.0,
        0.92,
    ) * (1.0 - smoothstep(0.32, 0.56, steep))
    ice_col = c_ice_shadow[None, None, :] * (1.0 - drain_2k[:, :, None] * 0.45) + c_glac_deep[None, None, :] * (drain_2k[:, :, None] * 0.45)
    alb = alb * (1.0 - valley_ice[:, :, None] * 0.72) + ice_col * (valley_ice[:, :, None] * 0.72)

    # 3. Subtle alpine spruce-forest shadow mottling on flanking trench plateaus (away from concrete pads)
    pad_excl = np.clip(
        masks_2k["basin_120_flat"]
        + masks_2k["cal_pit_env"]
        + masks_2k["rally_flat"]
        + masks_2k["hangar_flat"],
        0.0,
        1.0,
    )
    forest_band = (
        smoothstep(260.0, 390.0, np.abs(WX))
        * smoothstep(1380.0, 880.0, np.abs(WX))
        * smoothstep(-1520.0, -1080.0, WZ)
        * smoothstep(520.0, 220.0, WZ)
        * (1.0 - smoothstep(0.20, 0.38, steep))
        * (1.0 - pad_excl)
    )
    forest_clump = smoothstep(0.38, 0.78, geo_med * 0.62 + (1.0 - np.clip(geo_crag, 0.0, 1.0)) * 0.38) * forest_band
    alb = alb * (1.0 - forest_clump[:, :, None] * 0.46) + c_spruce_sh[None, None, :] * (forest_clump[:, :, None] * 0.46)

    # 4. Bold Dark Exposed Volcanic Basalt Cliffs & Downslope Snow Couloirs (matching 33823.webp, ZERO contour bands!)
    crag_hi = np.clip(geo_crag, 0.0, 1.0)
    rock_var = np.clip(geo_med * 0.62 + (1.0 - crag_hi) * 0.38, 0.0, 1.0)
    basalt_c = c_basalt_abyss[None, None, :] * (1.0 - rock_var[:, :, None] * 0.62) + c_basalt_mid[None, None, :] * (rock_var[:, :, None] * 0.62)
    basalt_c = basalt_c * (1.0 - crag_hi[:, :, None] * 0.42) + c_basalt_hi[None, None, :] * (crag_hi[:, :, None] * 0.42)

    # Natural downslope white snow couloirs & wind-drifted pockets clinging inside basalt gullies (33823.webp!)
    snow_couloir = np.clip(
        smoothstep(0.22, 0.62, drain_2k) * 0.80
        + smoothstep(0.55, 0.88, sastrugi) * (1.0 - smoothstep(0.45, 0.72, steep)) * 0.55,
        0.0,
        0.90,
    )
    basalt_c = basalt_c * (1.0 - snow_couloir[:, :, None]) + c_snow_crest[None, None, :] * snow_couloir[:, :, None]

    # Strong rock exposure on real steep slopes, jagged alpine crests, and carved chasm/caldera walls!
    slope_rock = smoothstep(0.24, 0.48, steep + (geo_med - 0.5) * 0.14)
    steep_guarantee = smoothstep(0.38, 0.58, steep)
    ridge_outcrop = smoothstep(0.62, 0.88, cav_2k) * smoothstep(0.16, 0.36, steep) * smoothstep(0.36, 0.74, crag_hi) * 0.85
    cliff_mask = np.clip(np.maximum(np.maximum(slope_rock, steep_guarantee), ridge_outcrop), 0.0, 1.0)
    alb = alb * (1.0 - cliff_mask[:, :, None] * 0.93) + basalt_c * (cliff_mask[:, :, None] * 0.93)

    # 5. Architectural Concrete, Panel Bay Rhythm & Blast Grime on All 5 Footprints!
    # 5a. Equatorial Oscillator Trench Floor (X in [-215..+215], Z in [-1350..+400])
    trench_floor_m = masks_2k["trench_flat"] * (1.0 - cliff_mask * 0.8)
    # Subtle transverse concrete bay joints every ~140m + longitudinal grime track along centerline
    bay_lines = smoothstep(0.92, 0.99, np.abs(np.cos(WZ * math.pi / 140.0))) * 0.32
    center_grime = smoothstep(145.0, 25.0, np.abs(WX)) * (0.45 + 0.55 * geo_med)
    wall_snow_drift = smoothstep(160.0, 215.0, np.abs(WX)) * smoothstep(0.35, 0.78, sastrugi) * 0.65
    trench_c = c_conc_deck[None, None, :] * (1.0 - (center_grime * 0.55 + bay_lines)[:, :, None]) + c_conc_grime[None, None, :] * ((center_grime * 0.55 + bay_lines)[:, :, None])
    trench_c = trench_c * (1.0 - wall_snow_drift[:, :, None]) + c_snow_mid[None, None, :] * wall_snow_drift[:, :, None]
    alb = alb * (1.0 - trench_floor_m[:, :, None] * 0.86) + trench_c * (trench_floor_m[:, :, None] * 0.86)

    # 5b. Thermal Oscillator Concrete Apron (0, -640) with subtle blast grime around the 3 vents
    osc_m = masks_2k["osc_flat"] * (1.0 - cliff_mask * 0.85)
    v_scorch = np.zeros_like(WX)
    for vx, vz, vr in [(-152.0, -610.0, 95.0), (0.0, -635.0, 125.0), (152.0, -610.0, 95.0)]:
        vd = np.sqrt((WX - vx) ** 2 + (WZ - vz) ** 2)
        v_scorch = np.maximum(v_scorch, smootherstep(vr, vr * 0.2, vd))
    osc_grid = np.maximum(
        smoothstep(0.94, 0.99, np.abs(np.cos(WX * math.pi / 78.0))),
        smoothstep(0.94, 0.99, np.abs(np.cos(WZ * math.pi / 78.0))),
    ) * 0.24
    osc_snow = smoothstep(235.0, 315.0, np.abs(WX)) * smoothstep(0.42, 0.80, sastrugi) * 0.45
    osc_c = c_conc_deck[None, None, :] * 0.86
    osc_grime_w = np.clip(0.28 + v_scorch * 0.62 + osc_grid + geo_med * 0.16, 0.0, 0.95)
    osc_c = osc_c * (1.0 - osc_grime_w[:, :, None]) + c_conc_grime[None, None, :] * osc_grime_w[:, :, None]
    osc_c = osc_c * (1.0 - osc_snow[:, :, None]) + c_snow_mid[None, None, :] * osc_snow[:, :, None]
    alb = alb * (1.0 - osc_m[:, :, None] * 0.90) + osc_c * (osc_m[:, :, None] * 0.90)

    # 5c. Solar Collector Caldera (0, -1520): charred abyss floor + radial thermal streaks + dark basalt rim
    cal_r = masks_2k["cal_r"]
    cal_ang = np.arctan2(WZ + 1520.0, WX)
    rad_streak = 0.5 + 0.5 * np.sin(cal_ang * 24.0 + geo_med * 3.5)
    ring_band = smoothstep(0.84, 0.98, np.abs(np.cos(cal_r * math.pi / 48.0))) * 0.30
    cal_floor_m = masks_2k["cal_floor_flat"]
    cal_core_char = smootherstep(190.0, 55.0, cal_r)
    cal_c = c_conc_grime[None, None, :] * (1.0 - (cal_core_char * 0.72 + ring_band)[:, :, None]) + c_cal_scorch[None, None, :] * ((cal_core_char * 0.72 + ring_band)[:, :, None])
    cal_c *= (0.88 + 0.22 * rad_streak[:, :, None])
    alb = alb * (1.0 - cal_floor_m[:, :, None] * 0.92) + cal_c * (cal_floor_m[:, :, None] * 0.92)
    # Dark soot halo dusting the inner caldera rim wall
    cal_soot = smootherstep(390.0, 245.0, cal_r) * (1.0 - cal_floor_m) * (0.45 + 0.55 * rad_streak)
    alb = alb * (1.0 - cal_soot[:, :, None] * 0.42) + c_cal_scorch[None, None, :] * (cal_soot[:, :, None] * 0.42)

    # 5d. First Order Rally Cliff Promontory (-520, +120): brutalist concrete parade plaza + snow drifts
    rally_m = masks_2k["rally_flat"] * (1.0 - cliff_mask * 0.85)
    rally_grid = np.maximum(
        smoothstep(0.95, 0.995, np.abs(np.cos((WX + 520.0) * math.pi / 48.0))),
        smoothstep(0.95, 0.995, np.abs(np.cos((WZ - 120.0) * math.pi / 48.0))),
    ) * 0.26
    rally_edge_snow = (
        (1.0 - smootherstep(-722.0, -670.0, WX) * smootherstep(-338.0, -372.0, WX) * smootherstep(-62.0, -20.0, WZ) * smootherstep(302.0, 258.0, WZ))
        * smoothstep(0.32, 0.76, sastrugi * 0.65 + geo_med * 0.35)
        * 0.72
    )
    rally_grime = np.clip(0.18 + rally_grid + geo_med * 0.22, 0.0, 0.70)
    rally_c = c_conc_deck[None, None, :] * 1.08 * (1.0 - rally_grime[:, :, None]) + c_conc_grime[None, None, :] * rally_grime[:, :, None]
    rally_c = rally_c * (1.0 - rally_edge_snow[:, :, None]) + c_snow_crest[None, None, :] * rally_edge_snow[:, :, None]
    alb = alb * (1.0 - rally_m[:, :, None] * 0.88) + rally_c * (rally_m[:, :, None] * 0.88)

    # 5e. East Cliff Hangar Shelf (+560, -180): ferrocrete landing apron + thruster blast rings
    hangar_m = masks_2k["hangar_flat"] * (1.0 - cliff_mask * 0.85)
    hangar_r = masks_2k["hangar_r"]
    pad_ring = smootherstep(125.0, 95.0, hangar_r) * smootherstep(62.0, 82.0, hangar_r) * 0.38
    pad_core = smootherstep(78.0, 20.0, hangar_r) * 0.45
    pad_snow = smoothstep(135.0, 182.0, hangar_r) * smoothstep(0.36, 0.78, sastrugi) * 0.62
    hangar_grime = np.clip(0.24 + pad_ring + pad_core + geo_med * 0.20, 0.0, 0.85)
    hangar_c = c_conc_deck[None, None, :] * 0.96 * (1.0 - hangar_grime[:, :, None]) + c_conc_grime[None, None, :] * hangar_grime[:, :, None]
    hangar_c = hangar_c * (1.0 - pad_snow[:, :, None]) + c_snow_mid[None, None, :] * pad_snow[:, :, None]
    alb = alb * (1.0 - hangar_m[:, :, None] * 0.88) + hangar_c * (hangar_m[:, :, None] * 0.88)

    # 6. Dramatic Crisp Alpine Directional Hillshade (Sun from WNW matching Starkiller sun_dir!)
    # Casts deep icy steel-blue shadows on leeward slopes and crisp white highlights on windward ridges
    inv_l = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    sun_x, sun_y, sun_z = -0.46, 0.56, -0.69
    sun_dot = np.clip((-gx * inv_l) * sun_x + inv_l * sun_y + (-gy * inv_l) * sun_z, 0.08, 1.0)
    # Shadow tint shifts leeward faces into cool steel-blue; sunlit faces stay crisp bright snow-white
    sh_t = smoothstep(0.18, 0.82, sun_dot)
    shade_rgb = np.stack(
        [
            0.58 + 0.52 * sh_t,
            0.70 + 0.40 * sh_t,
            0.84 + 0.26 * sh_t,
        ],
        axis=-1,
    )
    sh_w = 0.14 + 0.46 * smoothstep(0.08, 0.44, steep)
    alb *= (1.0 - sh_w[:, :, None]) + sh_w[:, :, None] * shade_rgb

    # Crevice & trench-base shadow grounding
    crev_dk = smoothstep(0.36, 0.08, cav_2k) * smoothstep(0.10, 0.42, steep)
    alb = alb * (1.0 - crev_dk[:, :, None] * 0.42) + c_basalt_abyss[None, None, :] * (crev_dk[:, :, None] * 0.24)

    # Fine high-frequency crystalline snow / rock grain
    grain = np.clip(1.0 + fine_grain * 0.038, 0.88, 1.12)
    alb = np.clip(alb * grain[:, :, None], 0.035, 0.985)

    # Strictly enforce cool arctic channel ordering (R <= G <= B -> ZERO pink/warm shift!)
    alb[:, :, 0] = np.minimum(alb[:, :, 0], alb[:, :, 1] * 0.975)
    alb[:, :, 1] = np.minimum(alb[:, :, 1], alb[:, :, 2] * 0.975)

    macro_u8 = np.clip(np.round(alb * 255.0), 0, 255).astype(np.uint8)
    Image.fromarray(macro_u8, mode="RGB").save(
        MACRO_OUT_PATH, format="JPEG", quality=JPEG_QUALITY, subsampling=0
    )
    print(f"    Saved {MACRO_OUT_PATH} ({MACRO_OUT_PATH.stat().st_size:,} bytes, 2048x2048 RGB JPEG)")
    return macro_u8


# ---------------------------------------------------------------------------
# 3. Verification Contact Sheet (Shaded Relief + Macro + Cross-Sections + 3D Views)
# ---------------------------------------------------------------------------
def make_shaded_relief_rgb(h_m: np.ndarray, cell_m: float) -> np.ndarray:
    """Renders crisp hypsometric arctic shaded relief for visual DEM inspection."""
    gy, gx = np.gradient(h_m, cell_m)
    inv_l = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    sun = np.clip((-gx * inv_l) * (-0.52) + inv_l * 0.62 + (-gy * inv_l) * (-0.58), 0.12, 1.0)
    slope = np.sqrt(gx * gx + gy * gy)
    steep = slope / np.sqrt(1.0 + slope * slope)

    # Hypsometric stops from -150m to +480m
    stops = np.array([-150.0, -135.0, -120.0, -40.0, 15.0, 120.0, 260.0, 445.0], dtype=np.float32)
    cols = np.array(
        [
            [24, 34, 52],     # -150m deep abyss
            [36, 52, 78],     # -135m caldera floor
            [52, 74, 102],    # -120m trench floor
            [92, 134, 174],   # -40m snow valley
            [148, 186, 214],  # +15m cliff shelves
            [188, 212, 232],  # +120m lower alpine flanks
            [222, 234, 246],  # +260m high snow ridges
            [252, 254, 255],  # +445m summit horns
        ],
        dtype=np.float32,
    ) / 255.0

    rgb = np.zeros((h_m.shape[0], h_m.shape[1], 3), dtype=np.float32)
    for c in range(3):
        rgb[:, :, c] = np.interp(h_m, stops, cols[:, c])

    # Highlight steep cliffs darkly so cliff crispness & terraces stand out clearly
    cliff_k = smoothstep(0.32, 0.62, steep)
    cliff_rgb = np.array([0.16, 0.20, 0.26], dtype=np.float32)
    rgb = rgb * (1.0 - cliff_k[:, :, None] * 0.72) + cliff_rgb[None, None, :] * (cliff_k[:, :, None] * 0.72)

    shade = 0.42 + 0.74 * sun
    rgb = np.clip(rgb * shade[:, :, None], 0.0, 1.0)
    return np.clip(np.round(rgb * 255.0), 0, 255).astype(np.uint8)


def render_perspective_preview(
    h_1024: np.ndarray,
    macro_2k: np.ndarray,
    cam_pos: Tuple[float, float, float],
    look_at: Tuple[float, float, float],
    out_w: int,
    out_h: int,
    fov_deg: float = 54.0,
) -> np.ndarray:
    """Fast vectorized ray-marched perspective terrain render to verify 3D silhouettes."""
    cx, cy, cz = cam_pos
    tx, ty, tz = look_at
    fwd = np.array([tx - cx, ty - cy, tz - cz], dtype=np.float32)
    fwd /= max(1e-6, float(np.linalg.norm(fwd)))
    up_w = np.array([0.0, 1.0, 0.0], dtype=np.float32)
    right = np.cross(fwd, up_w)
    right /= max(1e-6, float(np.linalg.norm(right)))
    up = np.cross(right, fwd)

    aspect = float(out_w) / float(out_h)
    tan_h = math.tan(math.radians(fov_deg * 0.5))
    u_ndc = (np.linspace(-1.0, 1.0, out_w, dtype=np.float32))[None, :] * (tan_h * aspect)
    v_ndc = (np.linspace(1.0, -1.0, out_h, dtype=np.float32))[:, None] * tan_h

    dx = fwd[0] + right[0] * u_ndc + up[0] * v_ndc
    dy = fwd[1] + right[1] * u_ndc + up[1] * v_ndc
    dz = fwd[2] + right[2] * u_ndc + up[2] * v_ndc
    inv_l = 1.0 / np.sqrt(dx * dx + dy * dy + dz * dz)
    dx *= inv_l
    dy *= inv_l
    dz *= inv_l

    # Arctic stormy sky gradient background
    sky_t = np.clip((dy + 0.05) / 0.55, 0.0, 1.0)
    sky_bot = np.array([0.52, 0.62, 0.74], dtype=np.float32)
    sky_top = np.array([0.18, 0.26, 0.38], dtype=np.float32)
    img = sky_bot[None, None, :] * (1.0 - sky_t[:, :, None]) + sky_top[None, None, :] * sky_t[:, :, None]

    # Precompute DEM normal & shading for crisp lighting
    cell_m = WORLD_SIZE / float(DEM_SIZE - 1)
    gy, gx = np.gradient(h_1024, cell_m)
    inv_n = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    sun_ndot = np.clip((-gx * inv_n) * (-0.42) + inv_n * 0.54 + (-gy * inv_n) * (-0.73), 0.14, 1.0)
    macro_f = macro_2k.astype(np.float32) / 255.0

    # Vectorized progressive raymarch with binary refinement
    hit = np.zeros((out_h, out_w), dtype=bool)
    hit_t = np.full((out_h, out_w), 12000.0, dtype=np.float32)
    prev_t = np.full((out_h, out_w), 20.0, dtype=np.float32)

    t_vals = np.concatenate([
        np.linspace(20.0, 900.0, 110, dtype=np.float32),
        np.linspace(920.0, 3200.0, 110, dtype=np.float32),
        np.linspace(3250.0, 9500.0, 95, dtype=np.float32),
    ])

    for tv in t_vals:
        active = ~hit
        if not np.any(active):
            break
        px = cx + dx * tv
        py = cy + dy * tv
        pz = cz + dz * tv
        ix = np.clip(np.round((px - ORIGIN_X) / WORLD_SIZE * (DEM_SIZE - 1)).astype(np.int32), 0, DEM_SIZE - 1)
        iz = np.clip(np.round((pz - ORIGIN_Z) / WORLD_SIZE * (DEM_SIZE - 1)).astype(np.int32), 0, DEM_SIZE - 1)
        th = h_1024[iz, ix]
        crossed = active & (py <= th)
        hit_t = np.where(crossed, tv, hit_t)
        hit = hit | crossed
        prev_t = np.where(~hit, tv, prev_t)

    # 5 binary search refinement steps for crisp silhouette edges
    lo = prev_t
    hi = hit_t
    for _ in range(5):
        mid = 0.5 * (lo + hi)
        px = cx + dx * mid
        py = cy + dy * mid
        pz = cz + dz * mid
        ix = np.clip(np.round((px - ORIGIN_X) / WORLD_SIZE * (DEM_SIZE - 1)).astype(np.int32), 0, DEM_SIZE - 1)
        iz = np.clip(np.round((pz - ORIGIN_Z) / WORLD_SIZE * (DEM_SIZE - 1)).astype(np.int32), 0, DEM_SIZE - 1)
        below = py <= h_1024[iz, ix]
        hi = np.where(hit & below, mid, hi)
        lo = np.where(hit & (~below), mid, lo)

    final_t = 0.5 * (lo + hi)
    px = cx + dx * final_t
    pz = cz + dz * final_t
    ix = np.clip(np.round((px - ORIGIN_X) / WORLD_SIZE * (DEM_SIZE - 1)).astype(np.int32), 0, DEM_SIZE - 1)
    iz = np.clip(np.round((pz - ORIGIN_Z) / WORLD_SIZE * (DEM_SIZE - 1)).astype(np.int32), 0, DEM_SIZE - 1)
    mx = np.clip(np.round((px - ORIGIN_X) / WORLD_SIZE * (MACRO_SIZE - 1)).astype(np.int32), 0, MACRO_SIZE - 1)
    mz = np.clip(np.round((pz - ORIGIN_Z) / WORLD_SIZE * (MACRO_SIZE - 1)).astype(np.int32), 0, MACRO_SIZE - 1)

    surf_alb = macro_f[mz, mx]
    lit = sun_ndot[iz, ix]
    light_rgb = np.stack([0.42 + 0.72 * lit, 0.50 + 0.64 * lit, 0.64 + 0.50 * lit], axis=-1)
    surf_col = np.clip(surf_alb * light_rgb, 0.0, 1.0)

    # Subtle cold arctic aerial haze
    fog = np.clip((final_t - 1100.0) / 7200.0, 0.0, 0.58)
    fog_col = np.array([0.48, 0.58, 0.70], dtype=np.float32)
    surf_col = surf_col * (1.0 - fog[:, :, None]) + fog_col[None, None, :] * fog[:, :, None]

    img = np.where(hit[:, :, None], surf_col, img)
    return np.clip(np.round(img * 255.0), 0, 255).astype(np.uint8)


def render_verification_preview(
    h_1024: np.ndarray,
    macro_2k: np.ndarray,
    samples: Dict[str, float],
) -> None:
    print("[3/3] Rendering verification shaded-relief, macro zoom, cross-sections & 3D views...")
    cell_m = WORLD_SIZE / float(DEM_SIZE - 1)
    relief_1k = make_shaded_relief_rgb(h_1024, cell_m)

    # Canvas: 2048 x 2560 (2x2 top panels + bottom 3D perspective verification strip!)
    sheet = Image.new("RGB", (2048, 2560), (14, 18, 24))

    # Panel 1 (Top-Left 1024x1024): Full 20km Shaded Relief DEM
    p1 = Image.fromarray(relief_1k, mode="RGB")
    d1 = ImageDraw.Draw(p1)

    def w2p_full(wx: float, wz: float) -> Tuple[int, int]:
        px = int(round((wx - ORIGIN_X) / WORLD_SIZE * (DEM_SIZE - 1)))
        pz = int(round((wz - ORIGIN_Z) / WORLD_SIZE * (DEM_SIZE - 1)))
        return px, pz

    # Draw core zoom box on full DEM
    zx0, zz0 = w2p_full(-1800.0, -2400.0)
    zx1, zz1 = w2p_full(1800.0, 1200.0)
    d1.rectangle([zx0, zz0, zx1, zz1], outline=(255, 210, 70), width=2)
    d1.rectangle([8, 8, 690, 56], fill=(10, 16, 26))
    d1.text(
        (16, 14),
        f"STARKILLER BASE 20km DEM SHADED RELIEF | H=[{H_MIN:.0f}, +{H_MAX:.0f}]m | ACTUAL=[{h_1024.min():.1f}, +{h_1024.max():.1f}]m",
        fill=(235, 245, 255),
    )
    d1.text(
        (16, 34),
        "Yellow box = Core 3.6km x 3.6km zoom below | North (-Z) = UP, East (+X) = RIGHT",
        fill=(255, 215, 95),
    )
    sheet.paste(p1, (0, 0))

    # Panel 2 (Top-Right 1024x1024): Full 20km Macro Albedo
    p2 = Image.fromarray(macro_2k, mode="RGB").resize((1024, 1024), resample=Image.Resampling.LANCZOS)
    d2 = ImageDraw.Draw(p2)
    d2.rectangle([8, 8, 620, 38], fill=(10, 16, 26))
    d2.text((16, 16), "STARKILLER 20km MACRO ALBEDO (2048x2048) - ILUM SNOW / DARK BASALT", fill=(235, 245, 255))
    sheet.paste(p2, (1024, 0))

    # Panel 3 (Mid-Left 1024x1024): Core 3.6km x 3.6km Shaded Relief Zoom + Landmark Overlay + Cross-Sections
    crop_rel = Image.fromarray(relief_1k[zz0:zz1, zx0:zx1], mode="RGB").resize((1024, 1024), resample=Image.Resampling.BICUBIC)
    d3 = ImageDraw.Draw(crop_rel)

    def w2p_zoom(wx: float, wz: float) -> Tuple[int, int]:
        u = (wx - (-1800.0)) / 3600.0
        v = (wz - (-2400.0)) / 3600.0
        return int(round(u * 1023.0)), int(round(v * 1023.0))

    # Outline footprints cleanly
    # Trench
    tx0, tz0 = w2p_zoom(-215.0, -1350.0)
    tx1, tz1 = w2p_zoom(215.0, 400.0)
    d3.rectangle([tx0, tz0, tx1, tz1], outline=(80, 225, 255), width=2)
    # Oscillator Apron
    ox0, oz0 = w2p_zoom(-310.0, -820.0)
    ox1, oz1 = w2p_zoom(310.0, -460.0)
    d3.rectangle([ox0, oz0, ox1, oz1], outline=(255, 130, 60), width=2)
    # Solar Collector Caldera (radius 340m)
    cx0, cz0 = w2p_zoom(-340.0, -1520.0 - 340.0)
    cx1, cz1 = w2p_zoom(340.0, -1520.0 + 340.0)
    d3.ellipse([cx0, cz0, cx1, cz1], outline=(255, 80, 80), width=2)
    # Rally Promontory
    rx0, rz0 = w2p_zoom(-720.0, -60.0)
    rx1, rz1 = w2p_zoom(-340.0, 300.0)
    d3.rectangle([rx0, rz0, rx1, rz1], outline=(255, 235, 70), width=2)
    # East Cliff Hangar Shelf (radius 180m)
    hx0, hz0 = w2p_zoom(560.0 - 180.0, -180.0 - 180.0)
    hx1, hz1 = w2p_zoom(560.0 + 180.0, -180.0 + 180.0)
    d3.ellipse([hx0, hz0, hx1, hz1], outline=(90, 255, 140), width=2)

    # Landmark markers + sampled heights
    marks = [
        ("Oscillator (0,-640)", 0.0, -640.0, (255, 160, 80)),
        ("Caldera (0,-1520)", 0.0, -1520.0, (255, 100, 100)),
        ("Rally (-520,+120)", -520.0, 120.0, (255, 240, 90)),
        ("Hangar (+560,-180)", 560.0, -180.0, (110, 255, 150)),
        ("Trench (0,+120)", 0.0, 120.0, (100, 230, 255)),
    ]
    for label, lx, lz, col in marks:
        px, pz = w2p_zoom(lx, lz)
        d3.ellipse([px - 5, pz - 5, px + 5, pz + 5], fill=col, outline=(0, 0, 0))
        y_val = samples[label]
        d3.rectangle([px + 8, pz - 9, px + 178, pz + 10], fill=(10, 14, 22))
        d3.text((px + 12, pz - 6), f"{label}: {y_val:+.1f}m", fill=col)

    d3.rectangle([8, 8, 610, 38], fill=(10, 16, 26))
    d3.text((16, 16), "CORE 3.6km ZOOM (X=-1800..+1800, Z=-2400..+1200) + EXACT FOOTPRINTS", fill=(235, 245, 255))
    sheet.paste(crop_rel, (0, 1024))

    # Panel 4 (Mid-Right 1024x1024): Core 3.6km x 3.6km Macro Albedo Zoom
    mx0 = int(round((-1800.0 - ORIGIN_X) / WORLD_SIZE * (MACRO_SIZE - 1)))
    mx1 = int(round((1800.0 - ORIGIN_X) / WORLD_SIZE * (MACRO_SIZE - 1)))
    mz0 = int(round((-2400.0 - ORIGIN_Z) / WORLD_SIZE * (MACRO_SIZE - 1)))
    mz1 = int(round((1200.0 - ORIGIN_Z) / WORLD_SIZE * (MACRO_SIZE - 1)))
    crop_alb = Image.fromarray(macro_2k[mz0:mz1, mx0:mx1], mode="RGB").resize((1024, 1024), resample=Image.Resampling.LANCZOS)
    d4 = ImageDraw.Draw(crop_alb)
    d4.rectangle([8, 8, 560, 38], fill=(10, 16, 26))
    d4.text((16, 16), "CORE 3.6km MACRO ALBEDO ZOOM (SNOW / BASALT / CONCRETE / CALDERA)", fill=(235, 245, 255))
    sheet.paste(crop_alb, (1024, 1024))

    # Panel 5 (Bottom-Left 1024x512): 3D Perspective View of Rally Promontory looking WNW (comparing to 33823.webp!)
    view_rally = render_perspective_preview(
        h_1024,
        macro_2k,
        cam_pos=(-60.0, 68.0, 310.0),
        look_at=(-620.0, 28.0, 75.0),
        out_w=1024,
        out_h=512,
        fov_deg=54.0,
    )
    p5 = Image.fromarray(view_rally, mode="RGB")
    d5 = ImageDraw.Draw(p5)
    d5.rectangle([8, 8, 610, 38], fill=(10, 16, 26))
    d5.text((16, 16), "3D PREVIEW: FIRST ORDER RALLY PROMONTORY (-520,+120) + WNW PEAKS (33823 REF)", fill=(255, 235, 110))
    sheet.paste(p5, (0, 2048))

    # Panel 6 (Bottom-Right 1024x512): 3D Perspective View Flying North Down Equatorial Trench -> Oscillator -> Caldera!
    view_trench = render_perspective_preview(
        h_1024,
        macro_2k,
        cam_pos=(110.0, 95.0, 560.0),
        look_at=(0.0, -85.0, -980.0),
        out_w=1024,
        out_h=512,
        fov_deg=56.0,
    )
    p6 = Image.fromarray(view_trench, mode="RGB")
    d6 = ImageDraw.Draw(p6)
    d6.rectangle([8, 8, 650, 38], fill=(10, 16, 26))
    d6.text((16, 16), "3D PREVIEW: TRENCH RUN NORTH -> OSCILLATOR APRON -> COLLECTOR CALDERA + NORTH PEAKS", fill=(140, 235, 255))
    sheet.paste(p6, (1024, 2048))

    PREVIEW_OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(PREVIEW_OUT_PATH, format="PNG", compress_level=6)
    print(f"    Saved verification preview: {PREVIEW_OUT_PATH}")


# ---------------------------------------------------------------------------
# Main Entry & Read-Back Exact Verification
# ---------------------------------------------------------------------------
def main() -> None:
    t0 = time.perf_counter()
    rng = np.random.default_rng(SEED)

    h_m, cavity_ao, drainage_soft, extras = build_starkiller_dem(rng)
    macro_u8 = build_starkiller_macro_albedo(h_m, cavity_ao, drainage_soft, extras, rng)

    # Read back saved starkiller_dem_h16.png EXACTLY as RealWorldTerrain._load_dem_data() does!
    loaded = np.array(Image.open(DEM_OUT_PATH).convert("RGBA"), dtype=np.uint8)
    h16_back = (loaded[:, :, 0].astype(np.uint32) << 8) | loaded[:, :, 1].astype(np.uint32)
    h01_back = h16_back.astype(np.float32) / 65535.0
    cav_back = loaded[:, :, 2].astype(np.float32) / 255.0
    h_back_m = H_MIN + H_SPAN * h01_back

    # Verify exact required landmark coordinates + diagnostic rim/wall checks
    req_points = [
        ("Oscillator (0,-640)", 0.0, -640.0),
        ("Caldera (0,-1520)", 0.0, -1520.0),
        ("Rally (-520,+120)", -520.0, 120.0),
        ("Hangar (+560,-180)", 560.0, -180.0),
        ("Trench (0,+120)", 0.0, 120.0),
    ]
    samples: Dict[str, float] = {}
    print("\n=== EXACT READ-BACK VERIFICATION (RealWorldTerrain.sample_height bit-exact) ===")
    print(f"  DEM path    : {DEM_OUT_PATH}")
    print(f"  DEM format  : {loaded.shape[1]}x{loaded.shape[0]} RGBA8 (R=h16>>8, G=h16&0xFF, B=cavity_ao, A=255)")
    print(f"  World map   : world_size={WORLD_SIZE:.1f}, center_xz=({CENTER_X:.1f}, {CENTER_Z:.1f}), origin=({ORIGIN_X:.1f}, {ORIGIN_Z:.1f})")
    print(f"  Height range: h_min={H_MIN:.1f}, h_max={H_MAX:.1f} (span={H_SPAN:.1f}m, 16-bit step={H_SPAN/65535.0*1000.0:.2f}mm)")
    print(f"  Actual DEM  : min={float(h_back_m.min()):+.2f}m, max={float(h_back_m.max()):+.2f}m, p99={float(np.percentile(h_back_m, 99)):+.2f}m, p99.9={float(np.percentile(h_back_m, 99.9)):+.2f}m")
    print(f"  Cavity AO   : min={float(cav_back.min()):.3f}, mean={float(cav_back.mean()):.3f}, max={float(cav_back.max()):.3f}")
    print("  Required landmark heights:")
    for label, wx, wz in req_points:
        y = sample_height_exact(h01_back, wx, wz)
        samples[label] = y
        print(f"    {label:22s} -> Y = {y:+8.2f} m")

    extra_checks = [
        ("Trench floor (-200,+120)", -200.0, 120.0),
        ("Trench floor (+200,+120)", 200.0, 120.0),
        ("Trench floor (-200,-200)", -200.0, -200.0),
        ("Trench wall  (-250,-200)", -250.0, -200.0),
        ("Trench wall  (+250,-200)", 250.0, -200.0),
        ("Trench rim   (-295,-200)", -295.0, -200.0),
        ("Trench rim   (+295,-200)", 295.0, -200.0),
        ("Osc corner   (-305,-815)", -305.0, -815.0),
        ("Osc corner   (+305,-465)", 305.0, -465.0),
        ("Rally corner (-715,-55) ", -715.0, -55.0),
        ("Rally corner (-345,+295)", -345.0, 295.0),
        ("Hangar edge  (+385,-180)", 385.0, -180.0),
        ("Hangar edge  (+735,-180)", 735.0, -180.0),
        ("Caldera rim N(0,-1900)  ", 0.0, -1900.0),
        ("Caldera rim W(-380,-1520)", -380.0, -1520.0),
        ("Caldera rim E(+380,-1520)", 380.0, -1520.0),
        ("WNW Backdrop (-1550,+120)", -1550.0, 120.0),
        ("WNW Summit   (-2400,-400)", -2400.0, -400.0),
        ("North Crown  (-2100,-3200)", -2100.0, -3200.0),
        ("East Peak    (+2200,-500)", 2200.0, -500.0),
    ]
    print("  Diagnostic footprint & rim checks:")
    for label, wx, wz in extra_checks:
        y = sample_height_exact(h01_back, wx, wz)
        print(f"    {label:26s} -> Y = {y:+8.2f} m")

    render_verification_preview(h_back_m, macro_u8, samples)
    print(f"\nCompleted in {time.perf_counter() - t0:.2f}s.")


if __name__ == "__main__":
    main()
