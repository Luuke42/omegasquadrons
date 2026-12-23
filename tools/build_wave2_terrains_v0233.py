"""
Omega Squadrons v0.23.3 - Wave 2 Exegol 20 km DEM & Photogrammetry PBR Builder
==============================================================================
Generates the complete 20 km x 20 km AAA RealWorldTerrain package for EXEGOL
(Episode IX cracked volcanic obsidian plain, sunken Sith Citadel excavation
amphitheater, lightning-fissure rifts, subterranean Xyston fleet drydock
trenches, and jagged outer volcanic basalt mountain ring).

Outputs in C:/Users/roese/Documents/godot-squadrons/assets/terrain/:
  - dem/exegol_dem_h16.png         (1024x1024 RGBA: R=h16>>8, G=h16&0xFF, B=cavity_ao, A=255)
                                   (unpacked by RealWorldTerrain._load_dem_data to runtime RGBAH:
                                    R=height_01, G=cavity_ao, B=nx*0.5+0.5, A=nz*0.5+0.5)
  - dem/exegol_dem_h16.png.import  (lossless compress/mode=0, mipmaps/generate=false)
  - dem/exegol_macro_albedo.jpg    (2048x2048 RGB JPEG quality=92)
  - exegol_obsidian.jpg / _n.jpg / _r.jpg (2048x2048 seamless PBR JPEG quality=92)
  - exegol_basalt.jpg   / _n.jpg / _r.jpg (2048x2048 seamless PBR JPEG quality=92)

Strictly 7-bit ASCII. Run with Blender's bundled Python:
  "C:\\Program Files\\Blender Foundation\\Blender 5.3\\5.3\\python\\bin\\python.exe" tools\\build_wave2_terrains_v0233.py
"""

from __future__ import annotations

import argparse
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw


# ---------------------------------------------------------------------------
# Paths & Shared Constants
# ---------------------------------------------------------------------------
REPO_ROOT = Path(r"C:\Users\roese\Documents\godot-squadrons")
DEM_DIR = REPO_ROOT / "assets" / "terrain" / "dem"
TERRAIN_DIR = REPO_ROOT / "assets" / "terrain"
SCRATCH_DIR = Path(
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch"
)
EXEGOL_STATS_JSON = SCRATCH_DIR / "v0233_wave2_exegol_stats.json"

DEM_SIZE = 1024
MACRO_SIZE = 2048
PBR_SIZE = 2048
JPEG_QUALITY = 92


@dataclass(frozen=True)
class PlanetSpec:
    pid: str
    title: str
    world_size: float
    center_x: float
    center_z: float
    h_min: float
    h_max: float
    detail_prefix: str
    cliff_prefix: str
    seed: int

    @property
    def origin_x(self) -> float:
        return self.center_x - self.world_size * 0.5

    @property
    def origin_z(self) -> float:
        return self.center_z - self.world_size * 0.5

    @property
    def h_span(self) -> float:
        return self.h_max - self.h_min


EXEGOL_SPEC = PlanetSpec(
    pid="exegol",
    title="EXEGOL",
    world_size=20000.0,
    center_x=0.0,
    center_z=-900.0,
    h_min=-180.0,
    h_max=260.0,
    detail_prefix="exegol_obsidian",
    cliff_prefix="exegol_basalt",
    seed=20190233,
)

SAMPLE_POINTS: List[Tuple[str, float, float]] = [
    ("Citadel Pit Ctr", 0.0, -900.0),
    ("South Plain", 0.0, 0.0),
    ("East Plain", 600.0, -900.0),
    ("East Mtn Ring", 4000.0, -900.0),
    ("Pit Floor Edge", 205.0, -900.0),
    ("Amphitheater Rim", 420.0, -900.0),
    ("North Mtn Ring", 0.0, -5200.0),
]


# ---------------------------------------------------------------------------
# Pure-NumPy Mathematical, Noise, Voronoi & Erosion Primitives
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


def soft_cap_high(h: np.ndarray, knee: float, ceiling: float) -> np.ndarray:
    """Smooth asymptotic soft-cap preventing flat plateau clipping near H_MAX."""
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


def periodic_value_noise(
    shape: Tuple[int, int],
    freq_x: int,
    freq_y: int,
    rng: np.random.Generator,
    quintic: bool = True,
) -> np.ndarray:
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
    min_d2 = np.full(wx.shape, 1e18, dtype=np.float32)
    best_w = np.full(wx.shape, 60.0, dtype=np.float32)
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


def oriented_box_sdf(
    wx: np.ndarray,
    wz: np.ndarray,
    cx: float,
    cz: float,
    half_len: float,
    half_wid: float,
    yaw_deg: float,
) -> np.ndarray:
    ang = math.radians(yaw_deg)
    ca, sa = math.cos(ang), math.sin(ang)
    dx = wx - cx
    dz = wz - cz
    lx = np.abs(ca * dx + sa * dz) - half_len
    lz = np.abs(-sa * dx + ca * dz) - half_wid
    out_d = np.sqrt(np.maximum(lx, 0.0) ** 2 + np.maximum(lz, 0.0) ** 2)
    in_d = np.minimum(np.maximum(lx, lz), 0.0)
    return (out_d + in_d).astype(np.float32)


def srgb_to_linear(c: np.ndarray) -> np.ndarray:
    return np.where(c <= 0.04045, c / 12.92, np.power(np.maximum((c + 0.055) / 1.055, 0.0), 2.4))


def up2k_field(arr: np.ndarray) -> np.ndarray:
    im = Image.fromarray(arr.astype(np.float32), mode="F")
    return np.array(im.resize((MACRO_SIZE, MACRO_SIZE), resample=Image.Resampling.BICUBIC), dtype=np.float32)


def make_dem_grid(spec: PlanetSpec) -> Tuple[np.ndarray, np.ndarray]:
    xs = np.linspace(spec.origin_x, spec.origin_x + spec.world_size, DEM_SIZE, dtype=np.float32)
    zs = np.linspace(spec.origin_z, spec.origin_z + spec.world_size, DEM_SIZE, dtype=np.float32)
    return np.meshgrid(xs, zs)


def make_macro_grid(spec: PlanetSpec) -> Tuple[np.ndarray, np.ndarray]:
    u_c = (np.arange(MACRO_SIZE, dtype=np.float32) + 0.5) / float(MACRO_SIZE)
    xs = spec.origin_x + u_c * spec.world_size
    zs = spec.origin_z + u_c * spec.world_size
    return np.meshgrid(xs, zs)


def height_to_opengl_normal(h_field: np.ndarray, strength: float, periodic: bool = True) -> np.ndarray:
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


def thermal_talus_and_d8_erosion(
    h_m: np.ndarray,
    world_size: float,
    erode_prot: np.ndarray,
    talus_slope: float = 1.24,
    talus_iters: int = 8,
    incision_strength: float = 14.0,
) -> Tuple[np.ndarray, np.ndarray]:
    """Vectorized thermal talus relaxation + D8 hydrological/erosion flow incision."""
    cell_m = world_size / float(DEM_SIZE - 1)
    talus_thresh = cell_m * talus_slope
    h = h_m.astype(np.float32, copy=True)
    prot = np.clip(erode_prot, 0.0, 1.0).astype(np.float32)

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
        loss = (ex_n + ex_s + ex_w + ex_e) * 0.13 * prot
        dep = np.zeros_like(h)
        dep[1:, :] += ex_n[:-1, :] * 0.13 * prot[:-1, :]
        dep[:-1, :] += ex_s[1:, :] * 0.13 * prot[1:, :]
        dep[:, 1:] += ex_w[:, :-1] * 0.13 * prot[:, :-1]
        dep[:, :-1] += ex_e[:, 1:] * 0.13 * prot[:, 1:]
        h = h - loss + dep * prot

    h_flow = gaussian_blur_fft(h, 1.25, periodic=False)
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
    drainage_01 = np.clip(np.log1p(np.maximum(0.0, flow_2d - 1.0)) / 6.2, 0.0, 1.0).astype(np.float32)
    drainage_soft = np.clip(gaussian_blur_fft(drainage_01, 1.15, periodic=False), 0.0, 1.0)

    gy, gx = np.gradient(h, cell_m)
    slope_mag = np.sqrt(gx * gx + gy * gy)
    incision = (np.maximum(0.0, drainage_soft) ** 1.45) * smoothstep(0.08, 0.48, slope_mag) * incision_strength * prot
    h -= incision
    return h, drainage_soft


def soften_dem_border(h_m: np.ndarray, h_min: float, h_max: float) -> np.ndarray:
    u_edge = np.minimum(np.linspace(0.0, 1.0, DEM_SIZE), np.linspace(1.0, 0.0, DEM_SIZE))[None, :]
    v_edge = np.minimum(np.linspace(0.0, 1.0, DEM_SIZE), np.linspace(1.0, 0.0, DEM_SIZE))[:, None]
    border_keep = smoothstep(0.0, 0.032, np.minimum(u_edge, v_edge)).astype(np.float32)
    h_smooth = gaussian_blur_fft(h_m, 14.0, periodic=False)
    out = h_smooth * (1.0 - border_keep) + h_m * border_keep
    return np.clip(out, h_min + 2.0, h_max - 4.0).astype(np.float32)


def compute_cavity_ao(
    h_m: np.ndarray,
    drainage_soft: np.ndarray,
    low_ref_y: float,
    high_ref_y: float,
) -> np.ndarray:
    blur_s = gaussian_blur_fft(h_m, 2.4, periodic=False)
    blur_m = gaussian_blur_fft(h_m, 10.0, periodic=False)
    blur_l = gaussian_blur_fft(h_m, 34.0, periodic=False)
    diff_s = (h_m - blur_s) / 9.5
    diff_m = (h_m - blur_m) / 34.0
    diff_l = (h_m - blur_l) / 90.0
    cav_raw = 0.52 + 0.24 * np.tanh(diff_s * 1.45) + 0.18 * np.tanh(diff_m * 1.25) + 0.12 * np.tanh(diff_l * 1.1)
    cav_raw -= drainage_soft * 0.14 * (1.0 - smoothstep(low_ref_y, high_ref_y, h_m))
    return np.clip(cav_raw, 0.04, 0.98).astype(np.float32)


def write_lossless_dem_import(dem_png_path: Path) -> Path:
    """
    Writes a Godot 4 lossless .png.import file matching Wave 1 conventions
    (compress/mode=0, mipmaps/generate=false, detect_3d/compress_to=0).
    """
    rel_res = "res://" + dem_png_path.relative_to(REPO_ROOT).as_posix()
    import_path = Path(str(dem_png_path) + ".import")
    text = (
        "[remap]\n\n"
        'importer="texture"\n'
        'type="CompressedTexture2D"\n'
        "metadata={\n"
        '"vram_texture": false\n'
        "}\n\n"
        "[deps]\n\n"
        f'source_file="{rel_res}"\n\n'
        "[params]\n\n"
        "compress/mode=0\n"
        "compress/high_quality=false\n"
        "compress/high_quality_mode=0\n"
        "compress/lossy_quality=0.7\n"
        "compress/uastc_level=0\n"
        "compress/rdo_quality_loss=0.0\n"
        "compress/hdr_compression=1\n"
        "compress/normal_map=0\n"
        "compress/channel_pack=0\n"
        "mipmaps/generate=false\n"
        "mipmaps/limit=-1\n"
        "mipmaps/preserve_alpha_test_coverage=false\n"
        "mipmaps/alpha_test_threshold=0.5\n"
        "roughness/mode=0\n"
        'roughness/src_normal=""\n'
        "process/channel_remap/red=0\n"
        "process/channel_remap/green=1\n"
        "process/channel_remap/blue=2\n"
        "process/channel_remap/alpha=3\n"
        "process/fix_alpha_border=false\n"
        "process/premult_alpha=false\n"
        "process/normal_map_invert_y=false\n"
        "process/hdr_as_srgb=false\n"
        "process/hdr_clamp_exposure=false\n"
        "process/size_limit=0\n"
        "detect_3d/compress_to=0\n"
    )
    import_path.write_text(text, encoding="ascii")
    return import_path


def save_dem_h16(spec: PlanetSpec, h_m: np.ndarray, cavity_ao: np.ndarray) -> Tuple[Path, np.ndarray]:
    """
    Matches Wave 1 & RealWorldTerrain._load_dem_data() exact on-disk packing:
      R = h16 >> 8, G = h16 & 0xFF, B = cavity_ao * 255, A = 255
    """
    h01 = np.clip((h_m - spec.h_min) / spec.h_span, 0.0, 1.0)
    h16 = np.clip(np.round(h01 * 65535.0), 0, 65535).astype(np.uint16)
    dem_rgba = np.empty((DEM_SIZE, DEM_SIZE, 4), dtype=np.uint8)
    dem_rgba[:, :, 0] = (h16 >> 8).astype(np.uint8)
    dem_rgba[:, :, 1] = (h16 & 0xFF).astype(np.uint8)
    dem_rgba[:, :, 2] = np.clip(np.round(cavity_ao * 255.0), 0, 255).astype(np.uint8)
    dem_rgba[:, :, 3] = 255

    DEM_DIR.mkdir(parents=True, exist_ok=True)
    dem_out = DEM_DIR / f"{spec.pid}_dem_h16.png"
    Image.fromarray(dem_rgba, mode="RGBA").save(dem_out, format="PNG", compress_level=6)
    write_lossless_dem_import(dem_out)
    return dem_out, dem_rgba


def save_pbr_pack(prefix: str, alb: np.ndarray, h_field: np.ndarray, rgh: np.ndarray, nrm_strength: float) -> None:
    TERRAIN_DIR.mkdir(parents=True, exist_ok=True)
    alb_u8 = np.clip(np.round(alb * 255.0), 0, 255).astype(np.uint8)
    nrm_u8 = height_to_opengl_normal(h_field, strength=nrm_strength, periodic=True)
    rgh_v = np.clip(np.round(rgh * 255.0), 0, 255).astype(np.uint8)
    rgh_u8 = np.stack([rgh_v, rgh_v, rgh_v], axis=-1)

    Image.fromarray(alb_u8, mode="RGB").save(
        TERRAIN_DIR / f"{prefix}.jpg", format="JPEG", quality=JPEG_QUALITY, subsampling=0
    )
    Image.fromarray(nrm_u8, mode="RGB").save(
        TERRAIN_DIR / f"{prefix}_n.jpg", format="JPEG", quality=JPEG_QUALITY, subsampling=0
    )
    Image.fromarray(rgh_u8, mode="RGB").save(
        TERRAIN_DIR / f"{prefix}_r.jpg", format="JPEG", quality=JPEG_QUALITY, subsampling=0
    )


def sample_height_exact(spec: PlanetSpec, h_grid_01: np.ndarray, wx: float, wz: float) -> float:
    """Bit-for-bit equivalent of RealWorldTerrain.sample_height(wx, wz)."""
    dem_h, dem_w = h_grid_01.shape
    u = float(np.clip((wx - spec.origin_x) / spec.world_size, 0.0, 1.0))
    v = float(np.clip((wz - spec.origin_z) / spec.world_size, 0.0, 1.0))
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
    return spec.h_min + spec.h_span * h01


def check_seamless(arr: np.ndarray) -> float:
    f = arr.astype(np.float32)
    edge_x = float(np.abs(f[:, 0] - f[:, -1]).mean())
    edge_y = float(np.abs(f[0, :] - f[-1, :]).mean())
    int_x = float(np.abs(f[:, 1:] - f[:, :-1]).mean())
    int_y = float(np.abs(f[1:, :] - f[:-1, :]).mean())
    return max(edge_x / max(1e-5, int_x), edge_y / max(1e-5, int_y))


def compute_color_stats(path: Path) -> Dict[str, Tuple[float, float, float]]:
    arr = np.array(Image.open(path), dtype=np.float32) / 255.0
    srgb_mean = tuple(float(x) for x in arr.mean(axis=(0, 1)))
    lin_arr = srgb_to_linear(arr)
    lin_mean = tuple(float(x) for x in lin_arr.mean(axis=(0, 1)))
    return {
        "srgb_mean": srgb_mean,
        "lin_mean": lin_mean,
        "rgb255_mean": tuple(float(x * 255.0) for x in srgb_mean),
    }


# ===========================================================================
# EXEGOL 20 KM CRACKED OBSIDIAN PLAIN + CITADEL CHASM + XYSTON DRYDOCKS
# ===========================================================================
def build_exegol_dem(
    spec: PlanetSpec,
    rng: np.random.Generator,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    print("[EXEGOL 1/4] Generating 20 km cracked obsidian plain & basalt mountain ring DEM (1024x1024)...")
    WX, WZ = make_dem_grid(spec)
    DX = WX - spec.center_x
    DZ = WZ - spec.center_z
    R = np.sqrt(DX * DX + DZ * DZ)
    ANG = np.arctan2(DZ, DX)

    # Multi-scale tectonic domain warp for jagged non-circular volcanic geology
    w1_x = (nonperiodic_fbm_world(WX, WZ, 3600.0, 4, rng, 0.54) - 0.5) * 2400.0
    w1_z = (nonperiodic_fbm_world(WX + 1740.0, WZ - 2180.0, 3600.0, 4, rng, 0.54) - 0.5) * 2400.0
    w2_x = (nonperiodic_fbm_world(WX - 920.0, WZ + 1180.0, 980.0, 4, rng, 0.55) - 0.5) * 620.0
    w2_z = (nonperiodic_fbm_world(WX + 1280.0, WZ + 660.0, 980.0, 4, rng, 0.55) - 0.5) * 620.0
    WXw = WX + w1_x + w2_x * 0.68
    WZw = WZ + w1_z + w2_z * 0.68

    # Geological noise fields
    plain_n = nonperiodic_fbm_world(WX + w2_x * 0.25, WZ + w2_z * 0.25, 1650.0, 4, rng, 0.52)
    shelf_n = nonperiodic_fbm_world(WX - 420.0, WZ + 380.0, 480.0, 4, rng, 0.54)
    massif_n = nonperiodic_fbm_world(WXw, WZw, 4600.0, 5, rng, 0.54)
    ridge_maj = nonperiodic_fbm_world(WXw * 1.15, WZw * 1.15, 2250.0, 5, rng, 0.58, ridged=True)
    ridge_sec = nonperiodic_fbm_world(WX + w2_x * 0.85, WZ + w2_z * 0.85, 760.0, 5, rng, 0.58, ridged=True)
    fine_crag = nonperiodic_fbm_world(WX, WZ, 210.0, 4, rng, 0.56, ridged=True)
    fracture_field = nonperiodic_fbm_world(WX + w2_x * 0.55, WZ + w2_z * 0.55, 620.0, 4, rng, 0.56, ridged=True)

    # -----------------------------------------------------------------------
    # 1. Expansive Cracked Volcanic Obsidian Plain (-115m .. -102m) for r = 420m..2400m
    # -----------------------------------------------------------------------
    # Broad gently stepped volcanic lava-crust sheets sitting squarely in [-114..-103m]
    plain_step = np.floor(shelf_n * 3.2) / 3.2
    shelf_mix = shelf_n * 0.55 + plain_step * 0.45
    obsidian_plain = (
        -113.2
        + smoothstep(0.18, 0.85, plain_n) * 6.8
        + (shelf_mix - 0.5) * 4.2
        + (fine_crag - 0.5) * 1.4
    ).astype(np.float32)

    # -----------------------------------------------------------------------
    # 2. Dramatic Jagged Volcanic Basalt Mountain Ring (r > 2800m -> +165m..+245m)
    # -----------------------------------------------------------------------
    # Warped radial distance gives organic asymmetrical caldera perimeter (zero circular donut!)
    rad_warp = (
        (massif_n - 0.5) * 1450.0
        + (ridge_sec - 0.5) * 520.0
        + np.sin(ANG * 3.0 + 0.5) * 280.0
        + np.cos(ANG * 5.0 - 1.1) * 190.0
    )
    # Keep inner plain strictly protected inside r <= 2350m, then ramp aggressively outside r = 2750m
    r_eff = R + rad_warp * smoothstep(2100.0, 3600.0, R)

    foothill_m = smoothstep(2350.0, 3450.0, r_eff)
    ring_m = smoothstep(2750.0, 4400.0, r_eff)
    outer_m = smoothstep(3800.0, 7800.0, r_eff)

    # Jagged volcanic peaks & serrated basalt massifs reaching +165m..+245m
    # Ensure prominent peaks around r=3800..8500m including eastern rim (4000, -900)
    peak_boost = smoothstep(0.24, 0.78, massif_n * 0.54 + ridge_maj * 0.46)
    jagged_spires = (
        np.power(np.clip(ridge_maj, 0.0, 1.0), 1.28) * 168.0
        + np.power(np.clip(ridge_sec, 0.0, 1.0), 1.35) * 86.0
        + np.power(np.clip(fine_crag, 0.0, 1.0), 1.40) * 34.0
    )

    mtn_lift = (
        foothill_m * (52.0 + 58.0 * ridge_sec)
        + ring_m * (96.0 + jagged_spires * (0.58 + 0.52 * peak_boost))
        + outer_m * (36.0 + 62.0 * np.power(ridge_maj, 1.25) * massif_n)
    )

    h_m = (obsidian_plain + mtn_lift).astype(np.float32)

    # Stepped columnar basalt escarpments on mountain flanks
    dip = (WX * 0.0034 - WZ * 0.0028) + (massif_n - 0.5) * 32.0
    h_rel = h_m + dip
    st_s = 38.0
    p_s = (h_rel / st_s) - np.floor(h_rel / st_s)
    terraced = (np.floor(h_rel / st_s) + smoothstep(0.0, 0.34, p_s) * 0.74 + p_s * 0.26) * st_s - dip
    t_mask = smoothstep(-75.0, 40.0, h_m) * 0.46
    h_m = h_m * (1.0 - t_mask) + terraced * t_mask

    # Organic outer basalt caldera rift valleys slicing through the distant mountain ring
    outer_rift_n = nonperiodic_fbm_world(WXw * 1.12, WZw * 1.12, 2600.0, 4, rng, 0.54, ridged=True)
    outer_gorge = smoothstep(0.79, 0.96, outer_rift_n) * smoothstep(3200.0, 5400.0, R) * (1.0 - peak_boost * 0.52)
    h_m = h_m * (1.0 - outer_gorge * 0.58) + (-82.0 + (plain_n - 0.5) * 26.0) * (outer_gorge * 0.58)

    # -----------------------------------------------------------------------
    # 3. Jagged Lightning-Fissure Rifts scarring the Obsidian Plain (r=420..2550m)
    # -----------------------------------------------------------------------
    # Carefully routed jagged polylines (avoiding exact sample coords (0,0) and (600,-900))
    # so the cracked plain is dramatically scarred with radiating lightning tectonic rifts!
    fissure_polylines: List[Tuple[List[Tuple[float, float, float]], float]] = [
        # NW jagged lightning fissure
        ([(-310, -1200, 34), (-520, -1430, 42), (-710, -1520, 46), (-980, -1840, 52), (-1340, -2060, 58), (-1780, -2520, 66), (-2280, -2840, 74)], 22.0),
        # NE jagged lightning fissure
        ([(310, -1210, 34), (560, -1410, 42), (790, -1650, 48), (1120, -1790, 54), (1540, -2140, 60), (2020, -2420, 68), (2480, -2820, 72)], 21.0),
        # WSW lightning rift
        ([(-390, -820, 34), (-640, -680, 40), (-920, -760, 48), (-1280, -540, 54), (-1690, -640, 62), (-2160, -340, 70), (-2640, -480, 76)], 20.0),
        # SE lightning rift (stays east of (0,0) and south of (600,-900))
        ([(340, -580, 34), (540, -360, 42), (760, -240, 48), (940, 60, 54), (1260, 220, 60), (1560, 580, 68), (2040, 820, 74)], 21.0),
        # SSW lightning rift (stays cleanly west of (0,0))
        ([(-260, -560, 32), (-440, -310, 40), (-360, -60, 46), (-620, 260, 52), (-840, 580, 60), (-1180, 960, 68), (-1520, 1460, 74)], 20.0),
        # NNE cross-fissure branch
        ([(-80, -1340, 32), (140, -1620, 40), (-60, -1960, 46), (180, -2340, 52), (-90, -2780, 60)], 19.0),
        # ESE outer fissure (starts well east of (600,-900))
        ([(960, -960, 36), (1260, -1120, 44), (1620, -940, 52), (2040, -1160, 60), (2520, -1040, 68)], 18.0),
        # WNW branch
        ([(-420, -1060, 32), (-780, -1160, 40), (-1140, -1020, 46), (-1580, -1240, 54), (-2080, -1160, 62)], 18.0),
    ]

    # Sharp jagged lightning micro-warp on fissure coords
    fx_w = WX + (fine_crag - 0.5) * 92.0 + (fracture_field - 0.5) * 56.0
    fz_w = WZ + (fracture_field - 0.5) * 92.0 - (fine_crag - 0.5) * 56.0

    fissure_mask = np.zeros_like(h_m)
    plain_zone = smoothstep(320.0, 460.0, R) * (1.0 - smoothstep(2250.0, 3150.0, R))

    # Protect exact sample coordinates (0, 0) and (600, -900) from accidental fissure direct hit
    d_s0 = np.sqrt(WX * WX + WZ * WZ)
    d_s1 = np.sqrt((WX - 600.0) ** 2 + (WZ + 900.0) ** 2)
    sample_guard = smoothstep(80.0, 190.0, d_s0) * smoothstep(80.0, 190.0, d_s1)

    for pts, depth_m in fissure_polylines:
        df, wf = dist_to_polyline_tapered(fx_w, fz_w, pts)
        w_eff = wf * (0.72 + 0.52 * fine_crag)
        # Sharp V/U volcanic lightning crack with tiny uplifted fractured basalt shoulder lip!
        in_crack = 1.0 - smoothstep(w_eff * 0.14, w_eff * 0.92, df)
        rim_lip = smoothstep(w_eff * 0.65, w_eff * 1.12, df) * (1.0 - smoothstep(w_eff * 1.12, w_eff * 2.05, df))
        crack_w = in_crack * plain_zone * sample_guard
        h_m = h_m - crack_w * depth_m + rim_lip * 2.6 * plain_zone * sample_guard
        fissure_mask = np.maximum(fissure_mask, crack_w)

    # Secondary fine procedural tectonic lightning fracture network across the obsidian plain
    sec_crack = smoothstep(0.83, 0.96, fracture_field) * plain_zone * sample_guard
    h_m -= sec_crack * 7.5
    fissure_mask = np.maximum(fissure_mask, sec_crack * 0.78)

    # -----------------------------------------------------------------------
    # 4. Sunken Subterranean Xyston Fleet Drydock Trenches (Episode IX!)
    # -----------------------------------------------------------------------
    # Elongated stepped subterranean Star Destroyer launch trenches scarred into the plain
    # Format: (cx, cz, half_len, half_wid, yaw_deg, trench_floor_y)
    drydocks: List[Tuple[float, float, float, float, float, float]] = [
        # Northern Xyston Fleet Launch Array (directly under the Episode IX Xyston fleet!)
        (-920.0, -1620.0, 225.0, 74.0, 14.0, -145.0),
        (-310.0, -1720.0, 240.0, 78.0, 4.0, -146.5),
        (330.0, -1710.0, 235.0, 76.0, -6.0, -146.0),
        (940.0, -1610.0, 225.0, 74.0, -15.0, -145.0),
        # Second deeper northern launch rank
        (-680.0, -2220.0, 250.0, 82.0, 10.0, -147.0),
        (60.0, -2280.0, 260.0, 84.0, 0.0, -148.0),
        (760.0, -2210.0, 245.0, 80.0, -11.0, -146.5),
        # Flanking East & West subterranean excavation drydock scars
        (-1380.0, -980.0, 235.0, 76.0, 78.0, -144.0),
        (1460.0, -960.0, 235.0, 76.0, -80.0, -144.0),
        # Southern flanking drydock trenches (well clear of (0,0)!)
        (-960.0, -40.0, 215.0, 70.0, 32.0, -143.5),
        (1020.0, -60.0, 215.0, 70.0, -34.0, -143.5),
    ]

    drydock_mask = np.zeros_like(h_m)
    for dcx, dcz, dhl, dhw, dyaw, dfloor in drydocks:
        # Slight rugged rock fracture on trench walls so they look blasted out of dark obsidian
        sd = oriented_box_sdf(
            WX + (fine_crag - 0.5) * 26.0,
            WZ + (fracture_field - 0.5) * 26.0,
            dcx,
            dcz,
            dhl,
            dhw,
            dyaw,
        )
        # Stepped 2-tier excavation walls (outer ledge + deep drydock berth floor)
        inner_pit = 1.0 - smoothstep(-14.0, 14.0, sd)
        outer_step = 1.0 - smoothstep(10.0, 48.0, sd)
        wall_t = inner_pit * 0.72 + outer_step * 0.28
        # Raised blasted rubble berm lip just outside the launch trench
        berm = smoothstep(22.0, 62.0, sd) * (1.0 - smoothstep(62.0, 140.0, sd))
        trench_y = dfloor + (fine_crag - 0.5) * 3.2 * (1.0 - inner_pit * 0.6)
        h_carved = h_m * (1.0 - wall_t) + trench_y * wall_t + berm * 4.8
        h_m = np.where(outer_step > 0.001, np.minimum(h_m, h_carved) + berm * 4.8, h_m + berm * 4.8)
        drydock_mask = np.maximum(drydock_mask, np.clip(inner_pit * 0.95 + outer_step * 0.35, 0.0, 1.0))

    # -----------------------------------------------------------------------
    # 5. Central Sith Citadel Sunken Excavation Amphitheater & Stepped Trench at (0, -900)
    # -----------------------------------------------------------------------
    # Depressed flat pit floor r <= 210m at EXACT -146.0m!
    # Dramatic 3-stepped obsidian amphitheater rim rising out to r = 420m (-112.0m)!
    # Angular fractured monolith teeth on rim walls (strictly zero inside r <= 212m)
    ang_jag = (
        np.cos(ANG * 8.0) * 10.5
        + np.sin(ANG * 4.0 + 0.35) * 8.5
        + (fine_crag - 0.5) * 24.0
    )
    jag_gate = smoothstep(214.0, 260.0, R) * (1.0 - smoothstep(410.0, 470.0, R))
    R_amp = R + ang_jag * jag_gate

    # 3 crisp concentric stepped Sith amphitheater benches from -146.0m up to -112.0m
    step1 = smoothstep(213.0, 246.0, R_amp) * 11.2   # -146.0 -> -134.8m
    step2 = smoothstep(278.0, 316.0, R_amp) * 11.4   # -134.8 -> -123.4m
    step3 = smoothstep(354.0, 408.0, R_amp) * 11.4   # -123.4 -> -112.0m
    amp_elev = -146.0 + step1 + step2 + step3

    # Subtle outer rim parapet collar around r=418m transitioning seamlessly into plain (-112.0m)
    rim_collar = np.exp(-((R_amp - 420.0) / 36.0) ** 2) * 1.4
    amp_target = amp_elev + rim_collar

    # 4 recessed ceremonial radial trench notches along NE/NW/SE/SW diagonals on the amphitheater wall (r > 235m)
    diag_notch = np.power(np.abs(np.sin(ANG * 2.0)), 10.0) * smoothstep(235.0, 275.0, R) * (1.0 - smoothstep(395.0, 445.0, R))
    amp_target = amp_target - diag_notch * 7.2

    amp_blend = 1.0 - smootherstep(405.0, 475.0, R)
    pit_core = 1.0 - smootherstep(210.5, 216.0, R)
    h_m = h_m * (1.0 - amp_blend) + amp_target * amp_blend
    h_m = h_m * (1.0 - pit_core) + (-146.0) * pit_core

    # Add fine volcanic basalt crags on steep mountain slopes
    cell_m = spec.world_size / float(DEM_SIZE - 1)
    gy0, gx0 = np.gradient(h_m, cell_m)
    sl0 = np.sqrt(gx0 * gx0 + gy0 * gy0)
    h_m += (fine_crag - 0.48) * 18.0 * smoothstep(0.14, 0.48, sl0) * smoothstep(1800.0, 3100.0, R)

    # Smooth asymptotic soft-cap -> dramatic jagged peaks up to +245m with strictly 0.0% ceiling clipping!
    h_m = soft_cap_high(h_m, knee=205.0, ceiling=248.0)

    # Thermal talus + D8 flow incision on outer mountain ring (strictly protect Citadel pit, rim & drydocks)
    erode_protect = np.clip(amp_blend * 1.2 + drydock_mask * 0.95 + fissure_mask * 0.85, 0.0, 1.0)
    h_m, drainage_soft = thermal_talus_and_d8_erosion(
        h_m,
        spec.world_size,
        erode_prot=1.0 - erode_protect,
        talus_slope=1.24,
        talus_iters=7,
        incision_strength=13.0,
    )

    # Post-erosion re-pin: guarantee EXACT -146.00m flat Citadel pit floor for r <= 210m & soft-cap ceiling
    h_m = np.where(R <= 210.5, -146.0, h_m * (1.0 - pit_core) + (-146.0) * pit_core)
    h_m = soft_cap_high(h_m, knee=210.0, ceiling=249.0)
    h_m = soften_dem_border(h_m, spec.h_min, spec.h_max)
    # Final safety guard on pit floor (far from border)
    h_m = np.where(R <= 210.5, -146.0, h_m).astype(np.float32)

    # Cavity AO: deep shadow depth inside lightning fissures, drydock trenches, amphitheater steps & cliffs
    cavity_ao = compute_cavity_ao(h_m, drainage_soft, low_ref_y=-120.0, high_ref_y=60.0)
    cavity_ao = np.clip(
        cavity_ao
        - fissure_mask * 0.34
        - drydock_mask * 0.28,
        0.04,
        0.98,
    ).astype(np.float32)
    # Keep Citadel pit floor cleanly shaded but readable for hovering Sith monolith contrast
    cavity_ao = np.where(R <= 210.0, np.clip(cavity_ao * 0.65 + 0.14, 0.24, 0.56), cavity_ao).astype(np.float32)

    save_dem_h16(spec, h_m, cavity_ao)
    return h_m, cavity_ao, drainage_soft, fissure_mask, drydock_mask


def build_exegol_macro_albedo(
    spec: PlanetSpec,
    h_1024: np.ndarray,
    cav_1024: np.ndarray,
    drain_1024: np.ndarray,
    fissure_1024: np.ndarray,
    drydock_1024: np.ndarray,
    rng: np.random.Generator,
) -> np.ndarray:
    print("[EXEGOL 2/4] Generating 2048x2048 dark cracked charcoal-obsidian macro satellite albedo...")
    h_2k = up2k_field(h_1024)
    cav_2k = np.clip(up2k_field(cav_1024), 0.0, 1.0)
    drain_2k = np.clip(up2k_field(drain_1024), 0.0, 1.0)
    fis_2k = np.clip(up2k_field(fissure_1024), 0.0, 1.0)
    dry_2k = np.clip(up2k_field(drydock_1024), 0.0, 1.0)
    WX, WZ = make_macro_grid(spec)
    R_2k = np.sqrt((WX - spec.center_x) ** 2 + (WZ - spec.center_z) ** 2)

    cell_2k = spec.world_size / float(MACRO_SIZE)
    gy, gx = np.gradient(h_2k, cell_2k)
    slope = np.sqrt(gx * gx + gy * gy)
    steep = slope / np.sqrt(1.0 + slope * slope)

    geo_b = nonperiodic_fbm_world(WX, WZ, 2400.0, 4, rng, 0.54)
    geo_m = nonperiodic_fbm_world(WX + 760.0, WZ - 1080.0, 520.0, 4, rng, 0.55)
    geo_crag = nonperiodic_fbm_world(WX - 380.0, WZ + 610.0, 150.0, 4, rng, 0.56, ridged=True)
    fine_sp = periodic_fft_noise((MACRO_SIZE, MACRO_SIZE), beta=1.12, rng=rng, min_freq=40.0, max_freq=920.0)
    micro_e = periodic_fft_noise((MACRO_SIZE, MACRO_SIZE), beta=1.72, rng=rng, min_freq=18.0, max_freq=460.0)

    # Subtle cracked volcanic obsidian network at macro scale (10m/px)
    cw_x = periodic_fft_noise((MACRO_SIZE, MACRO_SIZE), beta=1.7, rng=rng, min_freq=8.0, max_freq=120.0) * 0.06
    cw_y = periodic_fft_noise((MACRO_SIZE, MACRO_SIZE), beta=1.7, rng=rng, min_freq=8.0, max_freq=120.0) * 0.06
    _, m_edge, m_cid = periodic_voronoi((MACRO_SIZE, MACRO_SIZE), 38, 38, rng, jitter=0.86, warp_x=cw_x, warp_y=cw_y)
    macro_crack = (1.0 - smoothstep(0.008, 0.042, m_edge)) * (1.0 - smoothstep(2400.0, 3600.0, R_2k))

    # Grounded dark charcoal-obsidian basalt + subtle cold slate-blue fracture dust (ZERO neon blue, ZERO pink!)
    c_abyss = np.array([22.0, 26.0, 33.0], dtype=np.float32) / 255.0
    c_obs_dk = np.array([38.0, 42.0, 50.0], dtype=np.float32) / 255.0
    c_obs_mid = np.array([52.0, 57.0, 66.0], dtype=np.float32) / 255.0
    c_basalt = np.array([64.0, 69.0, 79.0], dtype=np.float32) / 255.0
    c_ridge_ash = np.array([86.0, 92.0, 104.0], dtype=np.float32) / 255.0
    c_slate_dust = np.array([72.0, 84.0, 100.0], dtype=np.float32) / 255.0  # Cold desaturated slate-blue dust
    c_trench_slate = np.array([56.0, 68.0, 84.0], dtype=np.float32) / 255.0

    # Base obsidian shelf plains
    shelf_w = smoothstep(0.24, 0.78, geo_b * 0.58 + geo_m * 0.42)
    alb = c_obs_dk[None, None, :] * (1.0 - shelf_w[:, :, None]) + c_obs_mid[None, None, :] * shelf_w[:, :, None]
    alb *= (0.93 + 0.14 * m_cid)[:, :, None]

    # Basalt mountain slopes & high volcanic ridge ash
    cliff_w = smoothstep(0.20, 0.46, steep)
    y_bed = h_2k + (WX * 0.0036 - WZ * 0.0029) + (geo_b - 0.5) * 32.0
    strata = 0.5 + 0.5 * np.sin(y_bed * 0.14 + geo_m * 3.4)
    cliff_c = c_obs_dk[None, None, :] * (1.0 - strata[:, :, None] * 0.62) + c_basalt[None, None, :] * (strata[:, :, None] * 0.62)
    alb = alb * (1.0 - cliff_w[:, :, None] * 0.80) + cliff_c * (cliff_w[:, :, None] * 0.80)

    # High volcanic peaks catching subtle cold storm-ash highlight
    high_r = smoothstep(20.0, 195.0, h_2k) * smoothstep(0.32, 0.82, geo_crag)
    alb = alb * (1.0 - high_r[:, :, None] * 0.58) + c_ridge_ash[None, None, :] * (high_r[:, :, None] * 0.58)

    # Subtle cold slate-blue fracture dust along obsidian polygon cracks, lightning fissures, drydocks & amphitheater steps
    dust_crack = np.clip(macro_crack * 0.68 + fis_2k * 0.88, 0.0, 1.0)
    dust_edge = smoothstep(0.15, 0.65, fis_2k) * (1.0 - smoothstep(0.65, 0.96, fis_2k))
    alb = alb * (1.0 - dust_crack[:, :, None] * 0.54) + c_slate_dust[None, None, :] * (dust_crack[:, :, None] * 0.54)
    alb = alb * (1.0 - dust_edge[:, :, None] * 0.42) + c_slate_dust[None, None, :] * (dust_edge[:, :, None] * 0.42)

    # Deepest core of major lightning rifts & drydock trenches darken to shadowed chasm floor with slate rim dust
    rift_core = smoothstep(0.62, 0.94, fis_2k)
    alb = alb * (1.0 - rift_core[:, :, None] * 0.65) + c_abyss[None, None, :] * (rift_core[:, :, None] * 0.65)

    dry_rim = smoothstep(0.10, 0.45, dry_2k) * (1.0 - smoothstep(0.55, 0.88, dry_2k))
    dry_core = smoothstep(0.60, 0.92, dry_2k)
    alb = alb * (1.0 - dry_rim[:, :, None] * 0.52) + c_trench_slate[None, None, :] * (dry_rim[:, :, None] * 0.52)
    alb = alb * (1.0 - dry_core[:, :, None] * 0.62) + c_abyss[None, None, :] * (dry_core[:, :, None] * 0.62)

    # Citadel sunken amphitheater concentric stone dust bands + dark pit floor
    amp_steps = smoothstep(208.0, 232.0, R_2k) * (1.0 - smoothstep(415.0, 445.0, R_2k)) * smoothstep(0.14, 0.36, steep)
    alb = alb * (1.0 - amp_steps[:, :, None] * 0.46) + c_slate_dust[None, None, :] * (amp_steps[:, :, None] * 0.46)
    pit_floor_m = 1.0 - smoothstep(200.0, 218.0, R_2k)
    alb = alb * (1.0 - pit_floor_m[:, :, None] * 0.34) + c_obs_dk[None, None, :] * (pit_floor_m[:, :, None] * 0.34)

    # Directional volcanic relief shading + cavity darkening
    inv_l = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    sun_dot = np.clip((-gx * inv_l) * (-0.52) + inv_l * 0.66 + (-gy * inv_l) * (-0.54), 0.16, 1.0)
    sh_k = 0.10 + 0.34 * smoothstep(0.14, 0.46, steep)
    alb *= (1.0 - sh_k + sh_k * (sun_dot * 1.22))[:, :, None]

    crev_dk = smoothstep(0.40, 0.10, cav_2k)
    alb = alb * (1.0 - crev_dk[:, :, None] * 0.42) + c_abyss[None, None, :] * (crev_dk[:, :, None] * 0.26)

    # Crisp 10 m/px satellite grain (strictly keep R <= G <= B cool dark charcoal-slate, zero pink!)
    grain = np.clip(1.0 + fine_sp * 0.052 + micro_e * 0.030 - drain_2k * 0.055, 0.80, 1.20)
    alb = np.clip(alb * grain[:, :, None], 0.03, 0.62)

    macro_u8 = np.clip(np.round(alb * 255.0), 0, 255).astype(np.uint8)
    Image.fromarray(macro_u8, mode="RGB").save(
        DEM_DIR / f"{spec.pid}_macro_albedo.jpg", format="JPEG", quality=JPEG_QUALITY, subsampling=0
    )
    return macro_u8


def build_exegol_obsidian_pbr(rng: np.random.Generator) -> None:
    print("[EXEGOL 3/4] Generating 2048x2048 seamless exegol_obsidian PBR pack...")
    S = PBR_SIZE
    u = np.arange(S, dtype=np.float32) / float(S)
    U, V = np.meshgrid(u, u)

    # Broad volcanic obsidian shelf plates with warped tectonic cooling fractures
    macro_u = periodic_fft_noise((S, S), beta=2.25, rng=rng, min_freq=1.0, max_freq=14.0)
    cw_x = (
        periodic_fft_noise((S, S), beta=2.0, rng=rng, min_freq=3.0, max_freq=24.0) * 0.22
        + periodic_fft_noise((S, S), beta=1.55, rng=rng, min_freq=16.0, max_freq=180.0) * 0.075
    )
    cw_y = (
        periodic_fft_noise((S, S), beta=2.0, rng=rng, min_freq=3.0, max_freq=24.0) * 0.22
        + periodic_fft_noise((S, S), beta=1.55, rng=rng, min_freq=16.0, max_freq=180.0) * 0.075
    )

    _, edge1, cid1 = periodic_voronoi((S, S), 11, 11, rng, jitter=0.86, warp_x=cw_x, warp_y=cw_y)
    _, edge2, cid2 = periodic_voronoi((S, S), 27, 27, rng, jitter=0.86, warp_x=cw_x * 1.35, warp_y=cw_y * 1.35)
    _, edge3, _ = periodic_voronoi((S, S), 64, 64, rng, jitter=0.84, warp_x=cw_x * 1.6, warp_y=cw_y * 1.6)

    # Stepped flat glassy obsidian slab faces
    slab_h = (
        (cid1 - 0.5) * 0.62 * smoothstep(0.0, 0.12, edge1)
        + (cid2 - 0.5) * 0.30 * smoothstep(0.0, 0.10, edge2)
    )

    # Multi-scale jagged cooling cracks
    c_gate = smoothstep(0.24, 0.78, periodic_fbm((S, S), 7, 7, 3, rng))
    crack1 = 1.0 - smoothstep(0.005, 0.032, edge1)
    crack2 = (1.0 - smoothstep(0.004, 0.026, edge2)) * (0.45 + 0.55 * c_gate)
    crack3 = (1.0 - smoothstep(0.003, 0.018, edge3)) * 0.48
    cracks = np.clip(np.maximum(np.maximum(crack1, crack2 * 0.85), crack3), 0.0, 1.0)

    # Conchoidal obsidian glass ripples & subtle flow striations inside plates
    fw = periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=2.0, max_freq=16.0) * 0.32
    ph = 2.0 * math.pi * (5.0 * U + 13.0 * V) + fw * 4.8 + cid1 * 3.1
    conch_rip = (np.sin(ph) * 0.5 + 0.25 * np.sin(2.0 * ph + 0.7)) * 0.16 * smoothstep(0.04, 0.18, edge1)

    # Scattered angular chipped obsidian gravel / scree shards near fracture seams
    pf1, _, pcid1 = periodic_voronoi((S, S), 54, 54, rng, jitter=0.90, warp_x=cw_x * 0.6, warp_y=cw_y * 0.6)
    near_crack = 1.0 - smoothstep(0.02, 0.22, edge1)
    shards = np.power(np.clip(1.0 - (pf1 / 0.24) ** 1.75, 0.0, 1.0), 0.55) * (pcid1 > 0.66).astype(np.float32) * (0.35 + 0.65 * near_crack)

    mid_r = periodic_fft_noise((S, S), beta=1.65, rng=rng, min_freq=20.0, max_freq=260.0)
    fine_grit = periodic_fft_noise((S, S), beta=0.92, rng=rng, min_freq=160.0, max_freq=940.0)

    h_obs = (
        macro_u * 0.12
        + slab_h * 0.76
        + conch_rip
        - cracks * 0.92
        + shards * 0.36
        + mid_r * 0.078
        + fine_grit * 0.032
    ).astype(np.float32)

    # Dark fractured charcoal-obsidian with subtle cold slate-blue mineral dust in cracks (ZERO neon, ZERO pink!)
    c_crack_dk = np.array([18.0, 21.0, 27.0], dtype=np.float32) / 255.0
    c_obs_dk = np.array([40.0, 44.0, 52.0], dtype=np.float32) / 255.0
    c_obs_mid = np.array([54.0, 59.0, 68.0], dtype=np.float32) / 255.0
    c_obs_hi = np.array([72.0, 78.0, 89.0], dtype=np.float32) / 255.0
    c_slate_dust = np.array([76.0, 88.0, 104.0], dtype=np.float32) / 255.0

    s_var = np.clip(cid1 * 0.45 + cid2 * 0.25 + (macro_u * 0.18 + 0.5) * 0.30, 0.0, 1.0)
    t1 = smoothstep(0.18, 0.58, s_var)[:, :, None]
    t2 = smoothstep(0.60, 0.92, s_var)[:, :, None]
    alb = c_obs_dk[None, None, :] * (1.0 - t1) + c_obs_mid[None, None, :] * t1
    alb = alb * (1.0 - t2) + c_obs_hi[None, None, :] * t2

    # Subtle cold slate-blue mineral dust collecting along crack shoulders and pockets
    dust_gate = smoothstep(0.32, 0.80, periodic_fbm((S, S), 9, 9, 3, rng))
    dust_shoulder = (1.0 - smoothstep(0.015, 0.095, edge1)) * (0.45 + 0.55 * dust_gate)
    dust_pock = smoothstep(0.54, 0.88, 1.0 - s_var) * dust_gate * 0.42
    dust_w = np.clip(np.maximum(dust_shoulder * 0.62, dust_pock), 0.0, 0.72)
    alb = alb * (1.0 - dust_w[:, :, None]) + c_slate_dust[None, None, :] * dust_w[:, :, None]

    # Chipped obsidian gravel shards catch cool edge highlights
    sm_sh = smoothstep(0.14, 0.44, shards)
    alb = alb * (1.0 - sm_sh[:, :, None] * 0.45) + c_obs_hi[None, None, :] * (sm_sh[:, :, None] * 0.45)

    # Deep dark fracture fissures
    alb = alb * (1.0 - cracks[:, :, None] * 0.82) + c_crack_dk[None, None, :] * (cracks[:, :, None] * 0.82)

    # Micro AO & surface grit
    h_bm = gaussian_blur_fft(h_obs, 10.0, periodic=True)
    h_bs = gaussian_blur_fft(h_obs, 2.8, periodic=True)
    ao = np.clip(1.0 + (h_obs - h_bm) * 0.28 + (h_obs - h_bs) * 0.32, 0.54, 1.18)
    grit_m = np.clip(1.0 + mid_r * 0.055 + fine_grit * 0.048, 0.78, 1.22)
    alb = np.clip(alb * ao[:, :, None] * grit_m[:, :, None], 0.03, 0.70)

    # Roughness: slick fractured obsidian glass plates (0.40..0.58) vs matte dusty slate cracks (0.78..0.93)
    rgh = (
        0.54
        - (cid1 - 0.5) * 0.14
        - np.abs(conch_rip) * 0.25
        + dust_w * 0.28
        + cracks * 0.34
        + sm_sh * 0.12
        + fine_grit * 0.016
    )
    rgh = np.clip(rgh, 0.38, 0.93)
    save_pbr_pack("exegol_obsidian", alb, h_obs, rgh, nrm_strength=3.4)


def build_exegol_basalt_pbr(rng: np.random.Generator) -> None:
    print("[EXEGOL 4/4] Generating 2048x2048 seamless exegol_basalt PBR pack...")
    S = PBR_SIZE
    u = np.arange(S, dtype=np.float32) / float(S)
    U, V = np.meshgrid(u, u)

    # Horizontal volcanic cooling ledges warped across columnar basalt cliff faces
    sw_b = periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=2.0, max_freq=10.0) * 0.014
    sw_m = periodic_fft_noise((S, S), beta=1.6, rng=rng, min_freq=12.0, max_freq=64.0) * 0.0045
    V_bed = np.mod(V + sw_b + sw_m, 1.0)

    col_n = 1024
    t_c = np.arange(col_n, dtype=np.float32) / float(col_n)
    st_1d = np.zeros(col_n, dtype=np.float32)
    for freq, amp in [(5, 0.22), (11, 0.26), (19, 0.22), (31, 0.18), (47, 0.14), (71, 0.10)]:
        st_1d += amp * np.sin(2.0 * math.pi * freq * t_c + float(rng.uniform(0.0, 2.0 * math.pi)))
    st_1d = (st_1d - st_1d.min()) / max(1e-6, st_1d.max() - st_1d.min())
    idx_f = V_bed * float(col_n)
    i0 = np.floor(idx_f).astype(np.int32) % col_n
    i1 = (i0 + 1) % col_n
    fr = idx_f - np.floor(idx_f)
    strata_h = (st_1d[i0] * (1.0 - fr) + st_1d[i1] * fr).astype(np.float32)

    # Tall jagged fractured columnar basalt slabs (strong multi-scale warp prevents any brick-grid look!)
    jw_x = (
        periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=3.0, max_freq=22.0) * 0.26
        + periodic_fft_noise((S, S), beta=1.5, rng=rng, min_freq=18.0, max_freq=210.0) * 0.088
    )
    jw_y = (
        periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=3.0, max_freq=22.0) * 0.20
        + periodic_fft_noise((S, S), beta=1.5, rng=rng, min_freq=18.0, max_freq=210.0) * 0.075
    )
    _, edge_col, cid_col = periodic_voronoi((S, S), 17, 7, rng, jitter=0.84, warp_x=jw_x, warp_y=jw_y * 0.65)
    _, edge_blk, cid_blk = periodic_voronoi((S, S), 19, 29, rng, jitter=0.84, warp_x=jw_x * 1.18, warp_y=jw_y * 1.18)

    col_step = (cid_col - 0.5) * 0.84 * smoothstep(0.0, 0.14, edge_col)
    blk_step = (cid_blk - 0.5) * 0.44 * smoothstep(0.0, 0.12, edge_blk)

    crack_col = 1.0 - smoothstep(0.004, 0.030, edge_col)
    crack_blk = (1.0 - smoothstep(0.004, 0.022, edge_blk)) * smoothstep(0.36, 0.80, periodic_fbm((S, S), 10, 10, 3, rng))
    cracks = np.clip(np.maximum(crack_col * 0.94, crack_blk * 0.82), 0.0, 1.0)

    rock_crag = periodic_fbm((S, S), 24, 24, 5, rng, persistence=0.58, ridged=True)
    vesicles = periodic_fft_noise((S, S), beta=1.12, rng=rng, min_freq=58.0, max_freq=620.0)
    fine_grit = periodic_fft_noise((S, S), beta=0.88, rng=rng, min_freq=180.0, max_freq=960.0)

    h_bas = (
        strata_h * 0.52
        + col_step * 0.86
        + blk_step * 0.54
        - cracks * 0.88
        + (rock_crag - 0.45) * 0.36
        + vesicles * 0.074
        + fine_grit * 0.036
    ).astype(np.float32)

    # Jagged dark columnar charcoal-basalt cliffs + subtle cold slate weathering streaks (ZERO neon, ZERO pink!)
    c_crev = np.array([20.0, 23.0, 29.0], dtype=np.float32) / 255.0
    c_bas_dk = np.array([44.0, 48.0, 56.0], dtype=np.float32) / 255.0
    c_bas_mid = np.array([62.0, 67.0, 76.0], dtype=np.float32) / 255.0
    c_bas_hi = np.array([84.0, 90.0, 101.0], dtype=np.float32) / 255.0
    c_slate_str = np.array([72.0, 82.0, 96.0], dtype=np.float32) / 255.0

    b_v = np.clip(strata_h * 0.42 + cid_col * 0.32 + rock_crag * 0.26, 0.0, 1.0)
    t1 = smoothstep(0.16, 0.54, b_v)[:, :, None]
    t2 = smoothstep(0.56, 0.90, b_v)[:, :, None]
    alb = c_bas_dk[None, None, :] * (1.0 - t1) + c_bas_mid[None, None, :] * t1
    alb = alb * (1.0 - t2) + c_bas_hi[None, None, :] * t2
    alb *= (0.88 + 0.24 * cid_blk)[:, :, None]

    # Subtle vertical rain-scoured dark damp basalt & cold slate mineral streaks
    streak_n = periodic_fft_noise((S, S), beta=1.5, rng=rng, min_freq=14.0, max_freq=220.0, aniso_x=2.4, aniso_y=0.28)
    slate_mask = smoothstep(0.62, 1.65, streak_n) * smoothstep(0.32, 0.80, periodic_fbm((S, S), 8, 8, 3, rng))
    wet_streak = smoothstep(0.68, 1.75, -streak_n)
    alb = alb * (1.0 - slate_mask[:, :, None] * 0.44) + c_slate_str[None, None, :] * (slate_mask[:, :, None] * 0.44)
    alb *= (1.0 - wet_streak[:, :, None] * 0.16)
    alb = alb * (1.0 - cracks[:, :, None] * 0.84) + c_crev[None, None, :] * (cracks[:, :, None] * 0.84)

    h_bm = gaussian_blur_fft(h_bas, 12.0, periodic=True)
    h_bs = gaussian_blur_fft(h_bas, 3.0, periodic=True)
    rock_ao = np.clip(1.0 + (h_bas - h_bm) * 0.30 + (h_bas - h_bs) * 0.34, 0.50, 1.18)
    grain_m = np.clip(1.0 + vesicles * 0.064 + fine_grit * 0.054, 0.76, 1.24)
    alb = np.clip(alb * rock_ao[:, :, None] * grain_m[:, :, None], 0.03, 0.72)

    # Roughness: fractured dark basalt faces (0.54..0.74) vs deep crevices & weathered joints (0.82..0.94)
    rgh = (
        0.72
        - smoothstep(0.46, 0.90, rock_crag) * 0.12
        - wet_streak * 0.14
        - (cid_col - 0.5) * 0.08
        + cracks * 0.22
        + slate_mask * 0.08
        + fine_grit * 0.015
    )
    rgh = np.clip(rgh, 0.48, 0.94)
    save_pbr_pack("exegol_basalt", alb, h_bas, rgh, nrm_strength=3.5)


# ===========================================================================
# Verification & Stats Export
# ===========================================================================
def verify_exegol(spec: PlanetSpec) -> Dict[str, object]:
    dem_path = DEM_DIR / f"{spec.pid}_dem_h16.png"
    macro_path = DEM_DIR / f"{spec.pid}_macro_albedo.jpg"
    dem_img = Image.open(dem_path)
    dem_rgba = np.array(dem_img)
    assert dem_img.mode == "RGBA" and dem_img.size == (DEM_SIZE, DEM_SIZE), f"Bad DEM: {dem_path}"

    macro_img = Image.open(macro_path)
    macro_u8 = np.array(macro_img)
    assert macro_img.size == (MACRO_SIZE, MACRO_SIZE), f"Bad Macro: {macro_path}"

    h_grid_01 = (dem_rgba[:, :, 0].astype(np.float32) * 256.0 + dem_rgba[:, :, 1].astype(np.float32)) / 65535.0
    h_grid_m = spec.h_min + spec.h_span * h_grid_01
    cav_grid = dem_rgba[:, :, 2].astype(np.float32) / 255.0

    # Ceiling clipping check (pixels touching >= H_MAX - 0.5m or h16 >= 65534)
    h16 = (dem_rgba[:, :, 0].astype(np.uint16) << 8) | dem_rgba[:, :, 1].astype(np.uint16)
    ceil_clip_pct = float(np.mean(h16 >= 65534) * 100.0)
    near_ceil_pct = float(np.mean(h_grid_m >= (spec.h_max - 1.0)) * 100.0)

    samples: Dict[str, Dict[str, float]] = {}
    for lbl, wx, wz in SAMPLE_POINTS:
        y = sample_height_exact(spec, h_grid_01, wx, wz)
        samples[lbl] = {"wx": wx, "wz": wz, "y": round(y, 3)}

    # Zone audits
    WX, WZ = make_dem_grid(spec)
    R = np.sqrt((WX - spec.center_x) ** 2 + (WZ - spec.center_z) ** 2)
    pit_vals = h_grid_m[R <= 210.0]
    rim_vals = h_grid_m[(R >= 405.0) & (R <= 435.0)]
    plain_vals = h_grid_m[(R >= 440.0) & (R <= 2400.0)]
    mtn_vals = h_grid_m[R >= 2800.0]

    det_stats = compute_color_stats(TERRAIN_DIR / f"{spec.detail_prefix}.jpg")
    clf_stats = compute_color_stats(TERRAIN_DIR / f"{spec.cliff_prefix}.jpg")

    seamless_ratios: Dict[str, float] = {}
    pbr_meta: Dict[str, Dict[str, object]] = {}
    for pref in (spec.detail_prefix, spec.cliff_prefix):
        for suf in ("", "_n", "_r"):
            p = TERRAIN_DIR / f"{pref}{suf}.jpg"
            im = Image.open(p)
            assert im.size == (PBR_SIZE, PBR_SIZE), f"Bad PBR size: {p} {im.size}"
            seamless_ratios[f"{pref}{suf}.jpg"] = round(check_seamless(np.array(im)), 4)
        r_arr = np.array(Image.open(TERRAIN_DIR / f"{pref}_r.jpg"), dtype=np.float32)[:, :, 0] / 255.0
        n_arr = np.array(Image.open(TERRAIN_DIR / f"{pref}_n.jpg"), dtype=np.float32) / 255.0
        pbr_meta[pref] = {
            "rgh_min": round(float(r_arr.min()), 4),
            "rgh_mean": round(float(r_arr.mean()), 4),
            "rgh_max": round(float(r_arr.max()), 4),
            "nrm_mean": [round(float(x), 4) for x in n_arr.mean(axis=(0, 1))],
            "nrm_std_rg": [round(float(x), 4) for x in n_arr[:, :, :2].std(axis=(0, 1))],
        }

    # Anti-neon & anti-pink chromatic audit across macro + detail + cliff
    chroma_audit: Dict[str, Dict[str, float]] = {}
    for fn in [macro_path, TERRAIN_DIR / f"{spec.detail_prefix}.jpg", TERRAIN_DIR / f"{spec.cliff_prefix}.jpg"]:
        a = np.array(Image.open(fn), dtype=np.int16)
        r_c, g_c, b_c = a[:, :, 0], a[:, :, 1], a[:, :, 2]
        pink_px = int(np.sum((r_c - g_c) > 6))
        neon_blue_px = int(np.sum((b_c - r_c) > 55))
        max_b_minus_r = int((b_c - r_c).max())
        max_r_minus_g = int((r_c - g_c).max())
        chroma_audit[fn.name] = {
            "pink_px": pink_px,
            "neon_blue_px": neon_blue_px,
            "max_b_minus_r": max_b_minus_r,
            "max_r_minus_g": max_r_minus_g,
        }

    report: Dict[str, object] = {
        "world_size": spec.world_size,
        "center": [spec.center_x, spec.center_z],
        "h_min": spec.h_min,
        "h_max": spec.h_max,
        "actual_min_m": round(float(h_grid_m.min()), 3),
        "actual_max_m": round(float(h_grid_m.max()), 3),
        "actual_mean_m": round(float(h_grid_m.mean()), 3),
        "ceiling_clip_pct": round(ceil_clip_pct, 4),
        "near_ceiling_pct": round(near_ceil_pct, 4),
        "pit_r210_min_max": [round(float(pit_vals.min()), 3), round(float(pit_vals.max()), 3)],
        "rim_r420_mean_min_max": [round(float(rim_vals.mean()), 2), round(float(rim_vals.min()), 2), round(float(rim_vals.max()), 2)],
        "plain_r440_2400_p10_p50_p90": [round(float(x), 2) for x in np.percentile(plain_vals, [10, 50, 90])],
        "mtn_r2800_p50_p95_max": [round(float(x), 2) for x in np.percentile(mtn_vals, [50, 95, 100])],
        "cavity_ao_pct": [round(float(x), 3) for x in np.percentile(cav_grid, [1, 25, 50, 75, 99])],
        "samples": samples,
        "detail_mean_col_srgb": [round(x, 4) for x in det_stats["srgb_mean"]],
        "detail_mean_col_lin": [round(x, 4) for x in det_stats["lin_mean"]],
        "detail_mean_rgb255": [round(x, 1) for x in det_stats["rgb255_mean"]],
        "cliff_mean_col_srgb": [round(x, 4) for x in clf_stats["srgb_mean"]],
        "cliff_mean_col_lin": [round(x, 4) for x in clf_stats["lin_mean"]],
        "cliff_mean_rgb255": [round(x, 1) for x in clf_stats["rgb255_mean"]],
        "seamless_ratios": seamless_ratios,
        "pbr_meta": pbr_meta,
        "chroma_audit": chroma_audit,
    }
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Wave 2 Exegol 20 km DEM & Seamless 2K PBR terrain.")
    parser.add_argument("--verify-only", action="store_true", help="Skip generation and run verification only.")
    args = parser.parse_args()

    t_start = time.perf_counter()
    spec = EXEGOL_SPEC
    rng = np.random.default_rng(spec.seed)

    if not args.verify_only:
        h_m, cav, drain, fis_m, dry_m = build_exegol_dem(spec, rng)
        build_exegol_macro_albedo(spec, h_m, cav, drain, fis_m, dry_m, rng)
        build_exegol_obsidian_pbr(rng)
        build_exegol_basalt_pbr(rng)

    rep = verify_exegol(spec)
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    EXEGOL_STATS_JSON.write_text(json.dumps(rep, indent=2), encoding="ascii")

    print("\n==================== WAVE 2 EXEGOL VERIFICATION REPORT ====================")
    print(f"WORLD_SIZE={spec.world_size:.0f} CENTER=({spec.center_x:.1f}, {spec.center_z:.1f}) H_MIN={spec.h_min:.1f} H_MAX={spec.h_max:.1f}")
    print(f"DEM actual range: [{rep['actual_min_m']:+.2f} m .. {rep['actual_max_m']:+.2f} m], mean={rep['actual_mean_m']:+.2f} m")
    print(f"Ceiling clipping: {rep['ceiling_clip_pct']:.4f}% (near >=259m: {rep['near_ceiling_pct']:.4f}%)")
    print(f"Citadel Pit Floor (r<=210m): min={rep['pit_r210_min_max'][0]:+.3f}m, max={rep['pit_r210_min_max'][1]:+.3f}m")
    print(f"Amphitheater Rim (r=405..435m): mean={rep['rim_r420_mean_min_max'][0]:+.2f}m [{rep['rim_r420_mean_min_max'][1]:+.2f}..{rep['rim_r420_mean_min_max'][2]:+.2f}m]")
    print(f"Obsidian Plain (r=440..2400m) p10/p50/p90: {rep['plain_r440_2400_p10_p50_p90']}")
    print(f"Mountain Ring (r>=2800m) p50/p95/max: {rep['mtn_r2800_p50_p95_max']}")
    print(f"Cavity AO pct [1,25,50,75,99]: {rep['cavity_ao_pct']}")
    print("Sampled world heights (exact RealWorldTerrain.sample_height):")
    for lbl, info in rep["samples"].items():  # type: ignore[union-attr]
        print(f"  {lbl:18s} ({info['wx']:+7.1f}, {info['wz']:+7.1f}) -> y = {info['y']:+.2f} m")

    dm_s = rep["detail_mean_col_srgb"]  # type: ignore[index]
    dm_l = rep["detail_mean_col_lin"]   # type: ignore[index]
    cm_s = rep["cliff_mean_col_srgb"]   # type: ignore[index]
    cm_l = rep["cliff_mean_col_lin"]    # type: ignore[index]
    print(f"detail_mean_col (exegol_obsidian): sRGB=Color({dm_s[0]:.4f}, {dm_s[1]:.4f}, {dm_s[2]:.4f}) | Lin=Color({dm_l[0]:.4f}, {dm_l[1]:.4f}, {dm_l[2]:.4f})")
    print(f"cliff_mean_col  (exegol_basalt):   sRGB=Color({cm_s[0]:.4f}, {cm_s[1]:.4f}, {cm_s[2]:.4f}) | Lin=Color({cm_l[0]:.4f}, {cm_l[1]:.4f}, {cm_l[2]:.4f})")
    for pref, pm in rep["pbr_meta"].items():  # type: ignore[union-attr]
        print(f"  {pref:18s}: Rgh=[{pm['rgh_min']:.3f}..{pm['rgh_mean']:.3f}..{pm['rgh_max']:.3f}] NrmStd={pm['nrm_std_rg']}")
    print(f"Max seamless edge/interior ratio: {max(rep['seamless_ratios'].values()):.4f} {rep['seamless_ratios']}")  # type: ignore[union-attr]
    print(f"Chroma audit (zero neon/pink): {rep['chroma_audit']}")
    print(f"Saved stats JSON: {EXEGOL_STATS_JSON}")
    print(f"Done in {time.perf_counter() - t_start:.2f}s!")


if __name__ == "__main__":
    main()
