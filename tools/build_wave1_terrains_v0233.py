"""
Omega Squadrons v0.23.3 - Wave 1 Real-World 20 km DEM & Photogrammetry PBR Builder
===================================================================================
Generates 4 complete 20 km x 20 km AAA RealWorldTerrain packages (strictly 7-bit ASCII):
  1. MUSTAFAR        (mustafar)   - Braided lava river canyons, Klegger Corp peninsula,
                                    Fortress Vader obsidian ridge, 20 km volcanic caldera
  2. STARKILLER BASE (starkiller) - Straight Thermal Oscillator Trench, alpine pine
                                    plateaus, Dolomites/Ilum glacial peaks
  3. MANDALORE       (mandalore)  - Flat 3800 m Sundari dome basin, Night of a Thousand
                                    Tears fusion-bomb craters, vitrified caldera mesas
  4. UMBARA          (umbara)     - Sunken bioluminescent combat corridor, raised Umbaran
                                    Airbase plateau, terraced alien obsidian ridges

Outputs per planet in C:/Users/roese/Documents/godot-squadrons/assets/terrain/:
  - dem/<id>_dem_h16.png         (1024x1024 RGBA: R=h16>>8, G=h16&0xFF, B=cavity_ao, A=255)
  - dem/<id>_dem_h16.png.import  (lossless compress/mode=0, mipmaps/generate=false)
  - dem/<id>_macro_albedo.jpg    (2048x2048 RGB JPEG quality=92)
  - <detail>.jpg / _n.jpg / _r.jpg (2048x2048 seamless PBR JPEG quality=92)
  - <cliff>.jpg  / _n.jpg / _r.jpg (2048x2048 seamless PBR JPEG quality=92)

Run with Blender's bundled Python:
  "C:\\Program Files\\Blender Foundation\\Blender 5.3\\5.3\\python\\bin\\python.exe" tools\\build_wave1_terrains_v0233.py
"""

from __future__ import annotations

import argparse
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
DIAG_SHEET_PATH = Path(
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0233_wave1_terrains_sheet.png"
)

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


PLANET_SPECS: Dict[str, PlanetSpec] = {
    "mustafar": PlanetSpec(
        pid="mustafar",
        title="MUSTAFAR",
        world_size=20000.0,
        center_x=0.0,
        center_z=-1200.0,
        h_min=-160.0,
        h_max=340.0,
        detail_prefix="mustafar_ash",
        cliff_prefix="mustafar_basalt",
        seed=20050233,
    ),
    "starkiller": PlanetSpec(
        pid="starkiller",
        title="STARKILLER BASE",
        world_size=20000.0,
        center_x=0.0,
        center_z=-600.0,
        h_min=-150.0,
        h_max=360.0,
        detail_prefix="starkiller_snow",
        cliff_prefix="starkiller_cliff",
        seed=20150233,
    ),
    "mandalore": PlanetSpec(
        pid="mandalore",
        title="MANDALORE",
        world_size=20000.0,
        center_x=0.0,
        center_z=-1500.0,
        h_min=-160.0,
        h_max=280.0,
        detail_prefix="mandalore_glass",
        cliff_prefix="mandalore_basalt",
        seed=20230233,
    ),
    "umbara": PlanetSpec(
        pid="umbara",
        title="UMBARA",
        world_size=20000.0,
        center_x=0.0,
        center_z=-600.0,
        h_min=-150.0,
        h_max=290.0,
        detail_prefix="umbara_moss",
        cliff_prefix="umbara_obsidian",
        seed=20110233,
    ),
}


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


def smin(a: np.ndarray, b: np.ndarray, k: float) -> np.ndarray:
    h = np.clip(0.5 + 0.5 * (b - a) / max(1e-6, k), 0.0, 1.0)
    return (b * (1.0 - h) + a * h - k * h * (1.0 - h)).astype(np.float32)


def smax(a: np.ndarray, b: np.ndarray, k: float) -> np.ndarray:
    return (-smin(-a, -b, k)).astype(np.float32)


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


def srgb_to_linear(c: np.ndarray) -> np.ndarray:
    return np.where(c <= 0.04045, c / 12.92, np.power(np.maximum((c + 0.055) / 1.055, 0.0), 2.4))


def linear_to_srgb(c: np.ndarray) -> np.ndarray:
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1.0 / 2.4) - 0.055)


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
    talus_slope: float = 1.18,
    talus_iters: int = 9,
    incision_strength: float = 16.0,
) -> Tuple[np.ndarray, np.ndarray]:
    """Vectorized thermal talus relaxation + D8 hydrological flow incision."""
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
    incision = (np.maximum(0.0, drainage_soft) ** 1.45) * smoothstep(0.06, 0.45, slope_mag) * incision_strength * prot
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
    blur_s = gaussian_blur_fft(h_m, 2.5, periodic=False)
    blur_m = gaussian_blur_fft(h_m, 10.0, periodic=False)
    blur_l = gaussian_blur_fft(h_m, 34.0, periodic=False)
    diff_s = (h_m - blur_s) / 10.0
    diff_m = (h_m - blur_m) / 36.0
    diff_l = (h_m - blur_l) / 96.0
    cav_raw = 0.52 + 0.22 * np.tanh(diff_s * 1.4) + 0.18 * np.tanh(diff_m * 1.25) + 0.12 * np.tanh(diff_l * 1.1)
    cav_raw -= drainage_soft * 0.14 * (1.0 - smoothstep(low_ref_y, high_ref_y, h_m))
    return np.clip(cav_raw, 0.04, 0.98).astype(np.float32)


def write_lossless_dem_import(dem_png_path: Path) -> Path:
    """
    Writes a Godot 4 lossless .png.import file matching geonosis_dem_h16.png.import
    params (compress/mode=0, mipmaps/generate=false, detect_3d/compress_to=0).
    Omits uid/path so Godot cleanly assigns a valid unique uid:// and compiles .ctex
    on import without any broken dangling path before import.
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
# PLANET 1: MUSTAFAR (Volcanic Magma River Caldera + Klegger + Fortress Vader)
# ===========================================================================
def build_mustafar_dem(spec: PlanetSpec, rng: np.random.Generator) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    print("[MUSTAFAR 1/4] Generating 20 km volcanic caldera DEM (1024x1024)...")
    WX, WZ = make_dem_grid(spec)

    # Strong multi-scale volcanic tectonic warp -> sinuous meandering lava valleys (ZERO straight spokes!)
    w1_x = (nonperiodic_fbm_world(WX, WZ, 3800.0, 4, rng, 0.54) - 0.5) * 2800.0
    w1_z = (nonperiodic_fbm_world(WX + 1930.0, WZ - 2140.0, 3800.0, 4, rng, 0.54) - 0.5) * 2800.0
    w2_x = (nonperiodic_fbm_world(WX - 860.0, WZ + 1290.0, 1120.0, 4, rng, 0.55) - 0.5) * 760.0
    w2_z = (nonperiodic_fbm_world(WX + 1410.0, WZ + 740.0, 1120.0, 4, rng, 0.55) - 0.5) * 760.0
    WXw = WX + w1_x + w2_x * 0.72
    WZw = WZ + w1_z + w2_z * 0.72

    # Natural volcanic caldera geology: ~35% broad sunken ash/lava basins, ~65% towering basalt peaks (+120..+325 m)
    caldera_n = nonperiodic_fbm_world(WXw, WZw, 5600.0, 5, rng, 0.54)
    massif_n = nonperiodic_fbm_world(WX + w2_x * 0.9, WZ + w2_z * 0.9, 2300.0, 5, rng, 0.53)
    ridge_maj = nonperiodic_fbm_world(WXw * 1.15, WZw * 1.15, 2400.0, 5, rng, 0.56, ridged=True)
    ridge_sec = nonperiodic_fbm_world(WX + w2_x * 0.85, WZ + w2_z * 0.85, 840.0, 4, rng, 0.56, ridged=True)
    fine_crag = nonperiodic_fbm_world(WX, WZ, 220.0, 4, rng, 0.55, ridged=True)

    # Natural meandering dendritic lava rift valleys across the 20 km caldera (authentic Iceland/RotS vulcanism!)
    rift_field = nonperiodic_fbm_world(WXw * 1.08, WZw * 1.08, 2900.0, 4, rng, 0.52, ridged=True)
    outer_dist = np.sqrt((WX - spec.center_x) ** 2 + (WZ - spec.center_z) ** 2)
    outer_ring = smoothstep(1800.0, 7400.0, outer_dist)
    # Keep immediate combat basin lower so flanking caldera ridges tower heroically over the lava river!
    combat_dep = np.exp(-((WX) / 2100.0) ** 2) * np.exp(-((WZ + 1100.0) / 2600.0) ** 2)

    mtn_mask = smoothstep(0.32, 0.62, caldera_n * 0.62 + massif_n * 0.38 + outer_ring * 0.24 - combat_dep * 0.22)
    peak_mask = smoothstep(0.50, 0.82, caldera_n * 0.55 + massif_n * 0.45 + outer_ring * 0.22)

    low_ash = -128.0 + (caldera_n - 0.35) * 34.0 + (massif_n - 0.5) * 24.0
    base_rock = (
        low_ash
        + mtn_mask * (128.0 + 78.0 * ridge_maj)
        + peak_mask * (96.0 * np.power(ridge_maj, 1.30) + 58.0 * np.power(ridge_sec, 1.35))
        + outer_ring * (45.0 + 55.0 * ridge_maj) * mtn_mask
    )

    # Organic dendritic outer magma fissure valleys cutting naturally between volcanic massifs
    outer_rift_cut = smoothstep(0.76, 0.95, rift_field) * smoothstep(1400.0, 3200.0, outer_dist) * (1.0 - peak_mask * 0.65)
    rift_floor = -146.0 + (caldera_n - 0.5) * 6.0
    base_rock = base_rock * (1.0 - outer_rift_cut * 0.92) + rift_floor * (outer_rift_cut * 0.92)

    # Stepped volcanic basalt cliff terracing on mountain flanks
    dip = (WX * 0.0036 + WZ * 0.0029) + (caldera_n - 0.5) * 36.0
    h_rel = base_rock + dip
    st_s = 42.0
    p_s = (h_rel / st_s) - np.floor(h_rel / st_s)
    terraced = (np.floor(h_rel / st_s) + smoothstep(0.0, 0.36, p_s) * 0.72 + p_s * 0.28) * st_s - dip
    t_mask = smoothstep(-95.0, 20.0, base_rock) * 0.48
    h_m = base_rock * (1.0 - t_mask) + terraced * t_mask

    # Three towering volcanic cinder calderas rising dramatically on the distant 20 km rim
    volcano_cones = [
        (-5600.0, -5800.0, 2200.0, 185.0, 580.0),
        (5900.0, -4800.0, 2350.0, 195.0, 620.0),
        (-5200.0, 4200.0, 2050.0, 170.0, 540.0),
    ]
    for vx, vz, vrad, vheight, vvent in volcano_cones:
        rv = np.sqrt((WX - vx + w2_x * 0.55) ** 2 + (WZ - vz + w2_z * 0.55) ** 2)
        cone_slope = np.exp(-((rv / vrad) ** 1.65)) * vheight * (0.72 + 0.48 * ridge_sec)
        vent_dip = (1.0 - smoothstep(vvent * 0.32, vvent, rv)) * (vheight * 0.85)
        h_m = h_m + cone_slope - vent_dip

    # ONE Grand Heavily Meandering S->N Braided Magma River + Organic Peninsula Fork + 2 Sinuous Tributaries
    # Stronger organic warp outside combat core so rivers meander like real geological canyons (ZERO straight rays!)
    far_w = smoothstep(950.0, 2600.0, outer_dist)
    rw_x = WX + w2_x * (0.28 + 0.65 * far_w) + w1_x * (0.22 * far_w) + (fine_crag - 0.5) * 95.0
    rw_z = WZ + w2_z * (0.28 + 0.65 * far_w) + w1_z * (0.22 * far_w) + (ridge_sec - 0.5) * 95.0

    lava_channels: List[Tuple[List[Tuple[float, float, float]], float, float]] = [
        # Grand Meandering Mustafar Magma River (S -> N winding around Klegger Peninsula & beneath Fortress Vader)
        (
            [
                (-3800, 8900, 460), (-2100, 6800, 380), (-2650, 4700, 310), (-1150, 3100, 265),
                (-380, 1750, 225), (-85, 880, 195), (75, 360, 180), (195, -160, 165),
                (170, -670, 155), (25, -1160, 180), (-135, -1640, 175), (15, -2140, 165),
                (-165, -2780, 205), (-820, -3750, 250), (-220, -5100, 290), (-1650, -6800, 350),
                (-920, -8800, 410), (-2400, -11200, 480),
            ],
            -148.5,
            1.0,
        ),
        # Western Braided Peninsula Channel cradling Klegger Corp Mining Complex (-180, -680)
        (
            [
                (15, 220, 120), (-270, -90, 125), (-525, -430, 130), (-560, -820, 135),
                (-390, -1180, 130), (-115, -1520, 135),
            ],
            -147.0,
            1.0,
        ),
        # Eastern Sinuous Caldera Lava Gorge (bends naturally from E/NE behind Fortress Vader into main river!)
        (
            [
                (9400, -4200, 410), (7100, -5100, 320), (5200, -3600, 260), (3600, -4300, 220),
                (1850, -3250, 185), (1120, -2680, 155), (420, -2580, 145), (-95, -2500, 155),
            ],
            -146.5,
            1.0,
        ),
        # Western Meandering Lava Basin Tributary (flows naturally W -> E into western braided fork)
        (
            [
                (-10200, -1800, 420), (-7800, -2800, 330), (-5600, -1600, 270),
                (-3900, -2450, 225), (-2350, -1420, 180), (-1180, -1080, 145), (-530, -820, 130),
            ],
            -146.0,
            0.95,
        ),
    ]

    lava_river_mask = np.clip(outer_rift_cut * 0.85, 0.0, 1.0)
    for pts, floor_y, weight in lava_channels:
        d_riv, w_riv = dist_to_polyline_tapered(rw_x, rw_z, pts)
        w_eff = w_riv * (0.76 + 0.48 * massif_n)
        # Organic scalloped canyon walls with broad braided lava pools & rocky islands
        carve_t = smoothstep(w_eff * 0.54, w_eff * 1.65, d_riv)
        r_floor = floor_y + (caldera_n - 0.5) * 4.5 + (fine_crag - 0.5) * 2.5
        h_carved = r_floor + (h_m - r_floor) * carve_t
        h_m = np.minimum(h_m, h_carved)
        ch_m = (1.0 - smoothstep(w_eff * 0.52, w_eff * 1.06, d_riv)) * weight
        lava_river_mask = np.maximum(lava_river_mask, ch_m)

    # Fine rocky volcanic crags on steep basalt cliff slopes
    cell_m = spec.world_size / float(DEM_SIZE - 1)
    gy0, gx0 = np.gradient(h_m, cell_m)
    sl0 = np.sqrt(gx0 * gx0 + gy0 * gy0)
    h_m += (fine_crag - 0.48) * 22.0 * smoothstep(0.10, 0.42, sl0) * (1.0 - lava_river_mask)

    # Smooth asymptotic peak cap -> ZERO flat ceiling plateaus!
    h_m = soft_cap_high(h_m, knee=235.0, ceiling=330.0)

    # --- EXACT HERO LANDMARK 1: Klegger Corp Mining Peninsula at (-180, -680), y = -112.0 m, radius ~165 m ---
    mine_dx = WX - (-180.0)
    mine_dz = WZ - (-680.0)
    mine_r = np.sqrt(mine_dx * mine_dx + mine_dz * mine_dz)
    mine_r_w = mine_r + (fine_crag - 0.5) * 32.0 * smoothstep(148.0, 195.0, mine_r)
    mine_pad = smootherstep(240.0, 162.0, mine_r_w)
    mine_core = smootherstep(172.0, 148.0, mine_r)
    d_cause, w_cause = dist_to_polyline_tapered(WX, WZ, [(-180.0, -680.0, 52.0), (-360.0, -655.0, 44.0), (-490.0, -630.0, 38.0)])
    cause_m = smootherstep(w_cause * 1.45, w_cause * 0.55, d_cause) * (1.0 - mine_core)
    cause_y = -119.0 + (fine_crag - 0.5) * 4.0
    h_m = np.maximum(h_m, h_m * (1.0 - cause_m) + cause_y * cause_m)
    h_m = h_m * (1.0 - mine_pad) + (-112.0 + (fine_crag - 0.5) * 1.2 * (1.0 - mine_core)) * mine_pad

    # --- EXACT HERO LANDMARK 2: Fortress Vader Northern Obsidian Plateau at (460, -2100), y = +28.0 m, radius ~160 m ---
    vader_dx = WX - 460.0
    vader_dz = WZ - (-2100.0)
    vader_r = np.sqrt(vader_dx * vader_dx + vader_dz * vader_dz)
    vader_r_w = vader_r + (ridge_sec - 0.5) * 68.0 * smoothstep(155.0, 260.0, vader_r)
    vader_skirt = smootherstep(440.0, 178.0, vader_r_w)
    vader_core = smootherstep(172.0, 148.0, vader_r)
    vader_step = -35.0 + smoothstep(0.15, 0.55, vader_skirt) * 32.0 + smoothstep(0.55, 0.92, vader_skirt) * 31.0
    vader_target = vader_step * (1.0 - vader_core) + 28.0 * vader_core
    h_m = h_m * (1.0 - vader_skirt) + vader_target * vader_skirt
    h_m = h_m * (1.0 - vader_core) + 28.0 * vader_core

    pad_protect = np.clip(mine_pad * 1.2 + vader_skirt * 0.95 + lava_river_mask * 0.92, 0.0, 1.0)
    h_m, drainage_soft = thermal_talus_and_d8_erosion(
        h_m, spec.world_size, erode_prot=1.0 - pad_protect, talus_slope=1.22, talus_iters=8, incision_strength=15.0
    )

    # Re-pin exact pad elevations and guaranteed magma channel depth post-erosion
    h_m = h_m * (1.0 - mine_core) + (-112.0) * mine_core
    h_m = h_m * (1.0 - vader_core) + (+28.0) * vader_core
    submerged = (lava_river_mask > 0.62) & (mine_pad < 0.05) & (vader_skirt < 0.05)
    h_m = np.where(submerged, np.minimum(h_m, -144.5), h_m)

    h_m = soften_dem_border(h_m, spec.h_min, spec.h_max)
    cavity_ao = compute_cavity_ao(h_m, drainage_soft, low_ref_y=-110.0, high_ref_y=40.0)
    cavity_ao = np.where(mine_core > 0.5, np.maximum(cavity_ao, 0.56), cavity_ao)
    cavity_ao = np.where(vader_core > 0.5, np.maximum(cavity_ao, 0.60), cavity_ao)
    shore_glow = smoothstep(-132.0, -142.0, h_m) * (1.0 - mine_pad)
    cavity_ao = np.clip(cavity_ao * (1.0 - shore_glow * 0.62) + 0.12 * shore_glow, 0.05, 0.98).astype(np.float32)

    save_dem_h16(spec, h_m, cavity_ao)
    return h_m, cavity_ao, drainage_soft, lava_river_mask


def build_mustafar_macro_albedo(
    spec: PlanetSpec,
    h_1024: np.ndarray,
    cav_1024: np.ndarray,
    drain_1024: np.ndarray,
    lava_1024: np.ndarray,
    rng: np.random.Generator,
) -> np.ndarray:
    print("[MUSTAFAR 2/4] Generating 2048x2048 volcanic satellite macro albedo...")
    h_2k = up2k_field(h_1024)
    cav_2k = np.clip(up2k_field(cav_1024), 0.0, 1.0)
    drain_2k = np.clip(up2k_field(drain_1024), 0.0, 1.0)
    lava_2k = np.clip(up2k_field(lava_1024), 0.0, 1.0)
    WX, WZ = make_macro_grid(spec)

    cell_2k = spec.world_size / float(MACRO_SIZE)
    gy, gx = np.gradient(h_2k, cell_2k)
    slope = np.sqrt(gx * gx + gy * gy)
    steep = slope / np.sqrt(1.0 + slope * slope)

    geo_b = nonperiodic_fbm_world(WX, WZ, 2600.0, 4, rng, 0.54)
    geo_m = nonperiodic_fbm_world(WX + 820.0, WZ - 1140.0, 560.0, 4, rng, 0.55)
    geo_crag = nonperiodic_fbm_world(WX - 410.0, WZ + 620.0, 155.0, 4, rng, 0.56, ridged=True)
    fine_sp = periodic_fft_noise((MACRO_SIZE, MACRO_SIZE), beta=1.15, rng=rng, min_freq=40.0, max_freq=920.0)
    micro_e = periodic_fft_noise((MACRO_SIZE, MACRO_SIZE), beta=1.75, rng=rng, min_freq=18.0, max_freq=460.0)

    # Rich dark volcanic charcoal-basalt palette (readable dark rock, zero neon orange wash!)
    c_ash_dk = np.array([46.0, 41.0, 39.0], dtype=np.float32) / 255.0
    c_basalt = np.array([68.0, 61.0, 58.0], dtype=np.float32) / 255.0
    c_obsidian = np.array([92.0, 84.0, 80.0], dtype=np.float32) / 255.0
    c_scoria = np.array([86.0, 58.0, 44.0], dtype=np.float32) / 255.0
    c_rust_vein = np.array([138.0, 64.0, 34.0], dtype=np.float32) / 255.0
    c_sulfur = np.array([154.0, 92.0, 40.0], dtype=np.float32) / 255.0
    c_ember_bed = np.array([178.0, 64.0, 20.0], dtype=np.float32) / 255.0
    c_crevice = np.array([28.0, 24.0, 23.0], dtype=np.float32) / 255.0

    # Base ash vs cooled basalt crust
    ash_w = smoothstep(0.28, 0.74, geo_b * 0.6 + geo_m * 0.4)
    alb = c_ash_dk[None, None, :] * (1.0 - ash_w[:, :, None]) + c_basalt[None, None, :] * ash_w[:, :, None]

    # High obsidian volcanic ridges catching cold volcanic ash highlight
    high_r = smoothstep(-20.0, 180.0, h_2k) * smoothstep(0.35, 0.80, geo_crag)
    alb = alb * (1.0 - high_r[:, :, None] * 0.55) + c_obsidian[None, None, :] * (high_r[:, :, None] * 0.55)

    # Burnt iron-scoria & oxidized basalt strata on canyon walls
    y_bed = h_2k + (WX * 0.0038 + WZ * 0.0031) + (geo_b - 0.5) * 35.0
    strata = 0.5 + 0.5 * np.sin(y_bed * 0.14 + geo_m * 3.6)
    cliff_w = smoothstep(0.22, 0.48, steep)
    cliff_c = c_basalt[None, None, :] * (1.0 - strata[:, :, None] * 0.55) + c_scoria[None, None, :] * (strata[:, :, None] * 0.55)
    alb = alb * (1.0 - cliff_w[:, :, None] * 0.80) + cliff_c * (cliff_w[:, :, None] * 0.80)

    # Subtle thermal sulfur/rust mineral veins along lower canyon walls & fractures near lava channels
    near_lava = smoothstep(-90.0, -135.0, h_2k) * (0.45 + 0.55 * cliff_w)
    vein_f = smoothstep(0.66, 0.90, geo_crag) * near_lava
    alb = alb * (1.0 - vein_f[:, :, None] * 0.56) + c_rust_vein[None, None, :] * (vein_f[:, :, None] * 0.56)
    sulf_f = smoothstep(0.72, 0.94, geo_m * 0.5 + geo_crag * 0.5) * smoothstep(-105.0, -134.0, h_2k) * cliff_w
    alb = alb * (1.0 - sulf_f[:, :, None] * 0.42) + c_sulfur[None, None, :] * (sulf_f[:, :, None] * 0.42)

    # Submerged magma channel crust bed (strictly below y = -136 m, under magma sea plane)
    magma_bed = smoothstep(-135.5, -142.5, h_2k) * np.clip(lava_2k * 1.25, 0.0, 1.0)
    crust_crack = smoothstep(0.45, 0.82, geo_crag)
    bed_col = c_crevice[None, None, :] * (1.0 - crust_crack[:, :, None] * 0.75) + c_ember_bed[None, None, :] * (crust_crack[:, :, None] * 0.75)
    alb = alb * (1.0 - magma_bed[:, :, None] * 0.88) + bed_col * (magma_bed[:, :, None] * 0.88)

    # Subtle volcanic relief shading & crevice darkening
    inv_l = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    sun_dot = np.clip((-gx * inv_l) * (-0.52) + inv_l * 0.66 + (-gy * inv_l) * (-0.54), 0.14, 1.0)
    sh_k = 0.10 + 0.34 * smoothstep(0.14, 0.46, steep)
    alb *= (1.0 - sh_k + sh_k * (sun_dot * 1.24))[:, :, None]

    crev_dk = smoothstep(0.38, 0.10, cav_2k) * (1.0 - magma_bed)
    alb = alb * (1.0 - crev_dk[:, :, None] * 0.46) + c_crevice[None, None, :] * (crev_dk[:, :, None] * 0.25)

    # Crisp 10 m/px satellite grain
    grain = np.clip(1.0 + fine_sp * 0.055 + micro_e * 0.032 + drain_2k * (-0.06), 0.80, 1.20)
    alb = np.clip(alb * grain[:, :, None], 0.02, 0.90)

    macro_u8 = np.clip(np.round(alb * 255.0), 0, 255).astype(np.uint8)
    Image.fromarray(macro_u8, mode="RGB").save(
        DEM_DIR / f"{spec.pid}_macro_albedo.jpg", format="JPEG", quality=JPEG_QUALITY, subsampling=0
    )
    return macro_u8


def build_mustafar_ash_pbr(rng: np.random.Generator) -> None:
    print("[MUSTAFAR 3/4] Generating 2048x2048 seamless mustafar_ash PBR pack...")
    S = PBR_SIZE
    u = np.arange(S, dtype=np.float32) / float(S)
    U, V = np.meshgrid(u, u)

    macro_u = periodic_fft_noise((S, S), beta=2.3, rng=rng, min_freq=1.0, max_freq=16.0)
    zone_rope = smoothstep(-0.25, 0.72, periodic_fft_noise((S, S), beta=2.15, rng=rng, min_freq=2.0, max_freq=14.0))
    zone_ash = 1.0 - zone_rope * 0.78

    # Solidified ropy pahoehoe lava ripples (curved periodic flow bands)
    rw1 = periodic_fft_noise((S, S), beta=2.2, rng=rng, min_freq=2.0, max_freq=14.0) * 0.36
    rw2 = periodic_fft_noise((S, S), beta=1.9, rng=rng, min_freq=5.0, max_freq=34.0) * 0.14
    ph1 = 2.0 * math.pi * (4.0 * U + 15.0 * V) + (rw1 + rw2) * 5.2
    ph2 = 2.0 * math.pi * (9.0 * U + 31.0 * V) + (rw1 * 0.8 - rw2) * 4.4
    rope_waves = np.clip((np.sin(ph1) + 0.38 * np.sin(2.0 * ph1 - 0.6) + 0.22 * np.sin(ph2)) * 0.36 + 0.5, 0.0, 1.0)
    rope_h = (rope_waves - 0.5) * (0.28 + 0.72 * zone_rope)

    # Polygonal cooling crust fissures with glowing micro-ember dust settled inside cracks
    cw_x = periodic_fft_noise((S, S), beta=1.6, rng=rng, min_freq=12.0, max_freq=140.0) * 0.048
    cw_y = periodic_fft_noise((S, S), beta=1.6, rng=rng, min_freq=12.0, max_freq=140.0) * 0.048
    _, edge1, cid1 = periodic_voronoi((S, S), 22, 22, rng, jitter=0.84, warp_x=cw_x, warp_y=cw_y)
    _, edge2, _ = periodic_voronoi((S, S), 58, 58, rng, jitter=0.84, warp_x=cw_x * 1.25, warp_y=cw_y * 1.25)
    crack_gate = smoothstep(0.28, 0.82, periodic_fbm((S, S), 8, 8, 3, rng))
    crack1 = (1.0 - smoothstep(0.006, 0.034, edge1)) * (0.45 + 0.55 * crack_gate)
    crack2 = (1.0 - smoothstep(0.005, 0.025, edge2)) * 0.55
    cracks = np.clip(np.maximum(crack1, crack2), 0.0, 1.0)

    # Angular scoria cinders & tephra lapilli clasts
    facet_n = periodic_fbm((S, S), 56, 56, 3, rng, persistence=0.55, ridged=True)
    pf1, _, pcid1 = periodic_voronoi((S, S), 48, 48, rng, jitter=0.90, warp_x=cw_x * 0.9, warp_y=cw_y * 0.9)
    scoria_a = np.power(np.clip(1.0 - (pf1 / (0.15 + 0.14 * np.mod(pcid1 * 17.1, 1.0))) ** 1.7, 0.0, 1.0), 0.58)
    scoria_a *= (pcid1 > 0.74).astype(np.float32) * (0.72 + 0.28 * facet_n) * (0.35 + 0.65 * zone_ash)

    pf2, _, pcid2 = periodic_voronoi((S, S), 144, 144, rng, jitter=0.90)
    scoria_b = np.power(np.clip(1.0 - (pf2 / 0.28) ** 1.65, 0.0, 1.0), 0.60) * (pcid2 > 0.52).astype(np.float32)

    mid_b = periodic_fft_noise((S, S), beta=1.75, rng=rng, min_freq=18.0, max_freq=220.0)
    fine_grit = periodic_fft_noise((S, S), beta=0.95, rng=rng, min_freq=160.0, max_freq=940.0)

    h_ash = (
        macro_u * 0.14
        + rope_h * 0.74
        - cracks * 0.68
        + scoria_a * 0.68
        + scoria_b * 0.26
        + mid_b * 0.085
        + fine_grit * 0.038
    ).astype(np.float32)

    # Readable charred volcanic black-brown tephra ash + subtle micro-ember dust in selected cracks
    c_tephra = np.array([58.0, 50.0, 47.0], dtype=np.float32) / 255.0
    c_ash_hi = np.array([82.0, 72.0, 66.0], dtype=np.float32) / 255.0
    c_rope_dk = np.array([42.0, 38.0, 38.0], dtype=np.float32) / 255.0
    c_scoria_rust = np.array([88.0, 54.0, 38.0], dtype=np.float32) / 255.0
    c_crack_dk = np.array([22.0, 18.0, 18.0], dtype=np.float32) / 255.0
    c_ember_dust = np.array([186.0, 68.0, 22.0], dtype=np.float32) / 255.0

    t_var = np.clip(periodic_fft_noise((S, S), beta=2.0, rng=rng, min_freq=2.0, max_freq=26.0) * 0.25 + 0.5, 0.0, 1.0)
    alb = c_tephra[None, None, :] * (1.0 - t_var[:, :, None] * 0.48) + c_ash_hi[None, None, :] * (t_var[:, :, None] * 0.48)
    alb = alb * (1.0 - (zone_rope * (0.45 + 0.55 * rope_waves))[:, :, None] * 0.52) + c_rope_dk[None, None, :] * (
        (zone_rope * (0.45 + 0.55 * rope_waves))[:, :, None] * 0.52
    )
    alb *= (0.92 + 0.16 * cid1)[:, :, None]

    # Scoria stones
    sm_a = smoothstep(0.12, 0.42, scoria_a)
    sc_col = np.where((np.mod(pcid1 * 31.3, 1.0) < 0.55)[:, :, None], c_rope_dk[None, None, :], c_scoria_rust[None, None, :])
    alb = alb * (1.0 - sm_a[:, :, None] * 0.85) + sc_col * (sm_a[:, :, None] * 0.85)
    sm_b = smoothstep(0.18, 0.50, scoria_b) * (1.0 - sm_a)
    alb = alb * (1.0 - sm_b[:, :, None] * 0.45) + c_ash_hi[None, None, :] * (sm_b[:, :, None] * 0.45)

    # Dark cracks + sparse warm micro-ember dust veins in deepest major fissures
    ember_gate = smoothstep(0.54, 0.86, periodic_fbm((S, S), 10, 10, 3, rng))
    ember_fissure = (1.0 - smoothstep(0.004, 0.020, edge1)) * ember_gate
    alb = alb * (1.0 - cracks[:, :, None] * 0.82) + c_crack_dk[None, None, :] * (cracks[:, :, None] * 0.82)
    alb = alb * (1.0 - ember_fissure[:, :, None] * 0.78) + c_ember_dust[None, None, :] * (ember_fissure[:, :, None] * 0.78)

    h_blur = gaussian_blur_fft(h_ash, 6.5, periodic=True)
    micro_ao = np.clip(1.0 + (h_ash - h_blur) * 0.34, 0.68, 1.16)
    grit_m = np.clip(1.0 + fine_grit * 0.068 + mid_b * 0.045, 0.78, 1.22)
    alb = np.clip(alb * micro_ao[:, :, None] * grit_m[:, :, None], 0.02, 0.90)

    # Roughness: glassy cooled pahoehoe lava ropes (0.48..0.64) vs matte powdery tephra ash (0.82..0.94)
    rgh = (
        0.87
        - zone_rope * (0.28 * smoothstep(0.32, 0.85, rope_waves))
        + cracks * 0.07
        - sm_a * 0.14
        + fine_grit * 0.015
    )
    rgh = np.clip(rgh, 0.46, 0.94)
    save_pbr_pack("mustafar_ash", alb, h_ash, rgh, nrm_strength=3.5)


def build_mustafar_basalt_pbr(rng: np.random.Generator) -> None:
    print("[MUSTAFAR 4/4] Generating 2048x2048 seamless mustafar_basalt PBR pack...")
    S = PBR_SIZE
    u = np.arange(S, dtype=np.float32) / float(S)
    U, V = np.meshgrid(u, u)

    # Columnar basalt + horizontal lava-flow cooling strata
    sw_b = periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=2.0, max_freq=10.0) * 0.012
    sw_m = periodic_fft_noise((S, S), beta=1.6, rng=rng, min_freq=12.0, max_freq=64.0) * 0.004
    V_bed = np.mod(V + sw_b + sw_m, 1.0)

    col_n = 1024
    t_c = np.arange(col_n, dtype=np.float32) / float(col_n)
    st_1d = np.zeros(col_n, dtype=np.float32)
    for freq, amp in [(5, 0.22), (11, 0.25), (19, 0.24), (29, 0.18), (43, 0.14), (67, 0.10)]:
        st_1d += amp * np.sin(2.0 * math.pi * freq * t_c + float(rng.uniform(0.0, 2.0 * math.pi)))
    st_1d = (st_1d - st_1d.min()) / max(1e-6, st_1d.max() - st_1d.min())
    idx_f = V_bed * float(col_n)
    i0 = np.floor(idx_f).astype(np.int32) % col_n
    i1 = (i0 + 1) % col_n
    fr = idx_f - np.floor(idx_f)
    strata_h = (st_1d[i0] * (1.0 - fr) + st_1d[i1] * fr).astype(np.float32)

    # Tall organic fractured columnar basalt slabs (irregular warp kills any brick-grid look in 2x2!)
    jw_x = (
        periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=3.0, max_freq=22.0) * 0.24
        + periodic_fft_noise((S, S), beta=1.5, rng=rng, min_freq=18.0, max_freq=210.0) * 0.085
    )
    jw_y = (
        periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=3.0, max_freq=22.0) * 0.18
        + periodic_fft_noise((S, S), beta=1.5, rng=rng, min_freq=18.0, max_freq=210.0) * 0.072
    )
    _, edge_col, cid_col = periodic_voronoi((S, S), 19, 8, rng, jitter=0.82, warp_x=jw_x, warp_y=jw_y * 0.7)
    _, edge_blk, cid_blk = periodic_voronoi((S, S), 17, 31, rng, jitter=0.84, warp_x=jw_x * 1.15, warp_y=jw_y * 1.15)

    col_step = (cid_col - 0.5) * 0.72 * smoothstep(0.0, 0.14, edge_col)
    blk_step = (cid_blk - 0.5) * 0.42 * smoothstep(0.0, 0.12, edge_blk)

    crack_col = 1.0 - smoothstep(0.004, 0.028, edge_col)
    crack_blk = (1.0 - smoothstep(0.004, 0.022, edge_blk)) * smoothstep(0.38, 0.80, periodic_fbm((S, S), 10, 10, 3, rng))
    cracks = np.clip(np.maximum(crack_col * 0.92, crack_blk * 0.80), 0.0, 1.0)

    rock_crag = periodic_fbm((S, S), 24, 24, 5, rng, persistence=0.58, ridged=True)
    vesicles = periodic_fft_noise((S, S), beta=1.1, rng=rng, min_freq=60.0, max_freq=640.0)
    fine_grit = periodic_fft_noise((S, S), beta=0.88, rng=rng, min_freq=180.0, max_freq=960.0)

    h_bas = (
        strata_h * 0.54
        + col_step * 0.82
        + blk_step * 0.56
        - cracks * 0.84
        + (rock_crag - 0.45) * 0.34
        + vesicles * 0.072
        + fine_grit * 0.036
    ).astype(np.float32)

    # Dark fractured obsidian-basalt with warm burnt-iron oxide streaks
    c_crev = np.array([24.0, 20.0, 20.0], dtype=np.float32) / 255.0
    c_bas_dk = np.array([54.0, 48.0, 48.0], dtype=np.float32) / 255.0
    c_bas_mid = np.array([76.0, 68.0, 66.0], dtype=np.float32) / 255.0
    c_obs_hi = np.array([98.0, 90.0, 88.0], dtype=np.float32) / 255.0
    c_iron_str = np.array([136.0, 66.0, 36.0], dtype=np.float32) / 255.0

    b_v = np.clip(strata_h * 0.45 + cid_col * 0.30 + rock_crag * 0.25, 0.0, 1.0)
    t1 = smoothstep(0.15, 0.55, b_v)[:, :, None]
    t2 = smoothstep(0.55, 0.90, b_v)[:, :, None]
    alb = c_bas_dk[None, None, :] * (1.0 - t1) + c_bas_mid[None, None, :] * t1
    alb = alb * (1.0 - t2) + c_obs_hi[None, None, :] * t2
    alb *= (0.88 + 0.24 * cid_blk)[:, :, None]

    # Warm burnt-iron streaks running vertically & along oxidized basalt joints
    streak_n = periodic_fft_noise((S, S), beta=1.5, rng=rng, min_freq=14.0, max_freq=220.0, aniso_x=2.4, aniso_y=0.30)
    iron_mask = smoothstep(0.58, 1.65, streak_n) * smoothstep(0.28, 0.78, periodic_fbm((S, S), 8, 8, 3, rng))
    alb = alb * (1.0 - iron_mask[:, :, None] * 0.56) + c_iron_str[None, None, :] * (iron_mask[:, :, None] * 0.56)
    alb = alb * (1.0 - cracks[:, :, None] * 0.85) + c_crev[None, None, :] * (cracks[:, :, None] * 0.85)

    h_bm = gaussian_blur_fft(h_bas, 12.0, periodic=True)
    h_bs = gaussian_blur_fft(h_bas, 3.0, periodic=True)
    rock_ao = np.clip(1.0 + (h_bas - h_bm) * 0.30 + (h_bas - h_bs) * 0.34, 0.52, 1.18)
    grain_m = np.clip(1.0 + vesicles * 0.065 + fine_grit * 0.055, 0.76, 1.24)
    alb = np.clip(alb * rock_ao[:, :, None] * grain_m[:, :, None], 0.02, 0.90)

    rgh = (
        0.74
        - smoothstep(0.48, 0.92, rock_crag) * 0.14
        - (cid_col - 0.5) * 0.10
        + cracks * 0.18
        + iron_mask * 0.08
        + fine_grit * 0.015
    )
    rgh = np.clip(rgh, 0.48, 0.94)
    save_pbr_pack("mustafar_basalt", alb, h_bas, rgh, nrm_strength=3.3)


# ===========================================================================
# PLANET 2: STARKILLER BASE (Ilum Glacial Peaks + Thermal Oscillator Trench)
# ===========================================================================
def build_starkiller_dem(spec: PlanetSpec, rng: np.random.Generator) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    print("[STARKILLER 1/4] Generating 20 km Ilum alpine & Oscillator Trench DEM (1024x1024)...")
    WX, WZ = make_dem_grid(spec)

    w1_x = (nonperiodic_fbm_world(WX, WZ, 4000.0, 4, rng, 0.52) - 0.5) * 2300.0
    w1_z = (nonperiodic_fbm_world(WX + 2100.0, WZ - 1650.0, 4000.0, 4, rng, 0.52) - 0.5) * 2300.0
    w2_x = (nonperiodic_fbm_world(WX - 750.0, WZ + 1120.0, 1040.0, 4, rng, 0.54) - 0.5) * 520.0
    w2_z = (nonperiodic_fbm_world(WX + 1320.0, WZ + 680.0, 1040.0, 4, rng, 0.54) - 0.5) * 520.0
    WXw = WX + w1_x + w2_x * 0.65
    WZw = WZ + w1_z + w2_z * 0.65

    # Authentic Dolomites / Ilum alpine mountain ranges + broad U-shaped glacial valleys (0% ceiling clipping!)
    massif = nonperiodic_fbm_world(WXw, WZw, 5800.0, 5, rng, 0.53)
    valley_n = nonperiodic_fbm_world(WX + w2_x * 0.8, WZ + w2_z * 0.8, 2500.0, 5, rng, 0.52)
    arete_maj = nonperiodic_fbm_world(WXw * 1.18, WZw * 1.18, 2600.0, 5, rng, 0.56, ridged=True)
    arete_sec = nonperiodic_fbm_world(WX + w2_x * 0.85, WZ + w2_z * 0.85, 880.0, 4, rng, 0.56, ridged=True)
    fine_crag = nonperiodic_fbm_world(WX, WZ, 230.0, 4, rng, 0.54, ridged=True)
    snow_drift = nonperiodic_fbm_world(WX * 0.82 + WZ * 0.57, -WX * 0.57 + WZ * 0.82, 520.0, 3, rng, 0.50)

    # Broad U-shaped glacial valleys (-75..-25 m) between soaring jagged pyramidal glacial peaks (+160..+345 m)!
    dist_c = np.sqrt((WX - spec.center_x) ** 2 + (WZ - spec.center_z) ** 2)
    outer_mtn = smoothstep(1350.0, 6200.0, dist_c)
    north_wall = smoothstep(-1650.0, -3900.0, WZ)
    flank_wall = smoothstep(1150.0, 3200.0, np.abs(WX))
    south_open = smoothstep(350.0, 2600.0, WZ) * (1.0 - smoothstep(1200.0, 2900.0, np.abs(WX)))

    range_field = massif * 0.56 + valley_n * 0.44 + outer_mtn * 0.22 + north_wall * 0.20 + flank_wall * 0.16 - south_open * 0.24
    range_body = smoothstep(0.32, 0.68, range_field)
    spire_zone = smoothstep(0.46, 0.84, range_field)

    glacier_valley = -74.0 + (massif - 0.35) * 44.0 + (snow_drift - 0.5) * 16.0
    alpine_h = (
        glacier_valley
        + range_body * (145.0 + 135.0 * np.power(arete_maj, 1.35))
        + spire_zone * (115.0 * np.power(arete_maj, 1.55) + 75.0 * np.power(arete_sec, 1.45))
        - south_open * 42.0
    )

    # Two sweeping glacial tributary valleys winding organically into the Ilum basin
    gl_x = WX + w2_x * 0.6 + w1_x * 0.15
    gl_z = WZ + w2_z * 0.6 + w1_z * 0.15
    for gpts, gy_floor in [
        ([(-10200, 2400, 820), (-6400, 1400, 680), (-3200, 1900, 560), (-950, 1100, 480), (0, 650, 420)], -96.0),
        ([(10200, 1800, 820), (6600, 950, 660), (3500, 1550, 560), (1100, 980, 460), (0, 650, 420)], -94.0),
    ]:
        dg, wg = dist_to_polyline_tapered(gl_x, gl_z, gpts)
        gt = smoothstep(wg * 0.45, wg * 1.95, dg)
        alpine_h = np.minimum(alpine_h, gy_floor + (alpine_h - gy_floor) * gt)

    # Smooth asymptotic alpine peak cap -> crisp pyramidal horns peaking cleanly at +342 m with ZERO flat cutoffs!
    alpine_h = soft_cap_high(alpine_h, knee=230.0, ceiling=346.0)

    # Snowy alpine pine forest plateaus flanking the trench (|x| = 240..1250 m, z in [-2100..+650], y ~ -62..-44 m)
    plat_x = smootherstep(1580.0, 960.0, np.abs(WX) + (valley_n - 0.5) * 280.0)
    plat_z = smootherstep(-2600.0, -1750.0, WZ) * smootherstep(1500.0, 580.0, WZ)
    plat_mask = plat_x * plat_z
    forest_plat_y = (
        -54.0
        + (snow_drift - 0.5) * 14.0
        + (massif - 0.5) * 10.0
        + smoothstep(540.0, 1300.0, np.abs(WX)) * 22.0
    )
    h_m = alpine_h * (1.0 - plat_mask * 0.90) + forest_plat_y * (plat_mask * 0.90)

    # Broad southern glacial approach valley opening smoothly south of the trench (z > +400 m)
    app_mask = smootherstep(240.0, 820.0, WZ) * smootherstep(1450.0, 460.0, np.abs(WX)) * smootherstep(6200.0, 2400.0, WZ)
    app_y = -112.0 + (snow_drift - 0.5) * 14.0 + (np.abs(WX) / 1150.0) ** 2 * 44.0
    h_m = h_m * (1.0 - app_mask * 0.85) + app_y * (app_mask * 0.85)

    # --- COLOSSAL STRAIGHT THERMAL OSCILLATOR TRENCH along x = 0, z in [-2400..+400] ---
    # Plus planetary equatorial chasm continuation northward (-2400..-6800) so it looks planetary-scale!
    osc_z_mask = smoothstep(-1040.0, -915.0, WZ) * smoothstep(-260.0, -385.0, WZ)
    pit_r = np.sqrt(WX * WX + (WZ + 1520.0) ** 2)
    pit_widen = smoothstep(320.0, 140.0, pit_r) * 70.0
    north_chasm_w = smoothstep(-2300.0, -5200.0, WZ) * 95.0

    trench_half_w = 155.0 + osc_z_mask * 135.0 + pit_widen + north_chasm_w
    trench_z_env = smoothstep(-7400.0, -5200.0, WZ) * smoothstep(840.0, 380.0, WZ)

    wall_jitter = (fine_crag - 0.5) * 20.0 * smoothstep(trench_half_w + 15.0, trench_half_w + 85.0, np.abs(WX))
    dx_wall = np.abs(WX) + wall_jitter - trench_half_w
    wall_t = np.clip(dx_wall / 88.0, 0.0, 1.0)
    wall_step = (
        smoothstep(0.02, 0.30, wall_t) * 0.44
        + smoothstep(0.38, 0.68, wall_t) * 0.36
        + smoothstep(0.74, 0.98, wall_t) * 0.20
    )
    trench_carve = (1.0 - wall_step) * trench_z_env

    pit_dip = smootherstep(210.0, 90.0, pit_r) * 4.0
    north_rise = smoothstep(-2400.0, -6800.0, WZ) * 28.0
    trench_floor_y = -120.0 - pit_dip + north_rise
    h_m = h_m * (1.0 - trench_carve) + trench_floor_y * trench_carve

    # Hard-pin exact StarkillerOscillator fortress pad (|x| <= 288 m, z in [-915..-385]) at y = -120.0 m
    osc_core_x = smootherstep(302.0, 286.0, np.abs(WX))
    osc_core_z = smootherstep(-930.0, -912.0, WZ) * smootherstep(-368.0, -386.0, WZ)
    osc_core = osc_core_x * osc_core_z
    corr_core = smootherstep(162.0, 148.0, np.abs(WX)) * smootherstep(-2360.0, -2300.0, WZ) * smootherstep(420.0, 360.0, WZ)
    trench_core = np.maximum(osc_core, corr_core)
    h_m = h_m * (1.0 - trench_core) + (-120.0 - pit_dip) * trench_core

    cell_m = spec.world_size / float(DEM_SIZE - 1)
    gy0, gx0 = np.gradient(h_m, cell_m)
    sl0 = np.sqrt(gx0 * gx0 + gy0 * gy0)
    h_m += (fine_crag - 0.46) * 20.0 * smoothstep(0.18, 0.48, sl0) * (1.0 - trench_core)

    trench_prot = np.clip(trench_carve * 1.15 + smoothstep(trench_half_w + 110.0, trench_half_w, np.abs(WX)) * trench_z_env * 0.85, 0.0, 1.0)
    h_m, drainage_soft = thermal_talus_and_d8_erosion(
        h_m, spec.world_size, erode_prot=1.0 - trench_prot, talus_slope=1.24, talus_iters=8, incision_strength=13.0
    )

    h_m = h_m * (1.0 - trench_core) + (-120.0 - pit_dip) * trench_core
    h_m = soften_dem_border(h_m, spec.h_min, spec.h_max)
    cavity_ao = compute_cavity_ao(h_m, drainage_soft, low_ref_y=-95.0, high_ref_y=60.0)
    cavity_ao = np.where(osc_core > 0.5, np.clip(cavity_ao, 0.46, 0.72), cavity_ao)

    save_dem_h16(spec, h_m, cavity_ao)
    return h_m, cavity_ao, drainage_soft, trench_carve


def build_starkiller_macro_albedo(
    spec: PlanetSpec,
    h_1024: np.ndarray,
    cav_1024: np.ndarray,
    drain_1024: np.ndarray,
    trench_1024: np.ndarray,
    rng: np.random.Generator,
) -> np.ndarray:
    print("[STARKILLER 2/4] Generating 2048x2048 arctic Ilum satellite macro albedo...")
    h_2k = up2k_field(h_1024)
    cav_2k = np.clip(up2k_field(cav_1024), 0.0, 1.0)
    drain_2k = np.clip(up2k_field(drain_1024), 0.0, 1.0)
    trench_2k = np.clip(up2k_field(trench_1024), 0.0, 1.0)
    WX, WZ = make_macro_grid(spec)

    cell_2k = spec.world_size / float(MACRO_SIZE)
    gy, gx = np.gradient(h_2k, cell_2k)
    slope = np.sqrt(gx * gx + gy * gy)
    steep = slope / np.sqrt(1.0 + slope * slope)

    geo_b = nonperiodic_fbm_world(WX, WZ, 2600.0, 4, rng, 0.52)
    geo_m = nonperiodic_fbm_world(WX + 760.0, WZ - 980.0, 520.0, 4, rng, 0.54)
    geo_crag = nonperiodic_fbm_world(WX - 340.0, WZ + 510.0, 165.0, 4, rng, 0.55, ridged=True)
    wind_u = WX * 0.84 - WZ * 0.54
    wind_v = WX * 0.54 + WZ * 0.84
    sastrugi = nonperiodic_fbm_world(wind_u * 0.42, wind_v * 1.85, 360.0, 4, rng, 0.52)
    fine_sp = periodic_fft_noise((MACRO_SIZE, MACRO_SIZE), beta=1.15, rng=rng, min_freq=40.0, max_freq=920.0)

    # Strictly cool arctic white / glacier ice-blue & dark alpine granite palette (R <= G <= B, ZERO pink!)
    c_snow_hi = np.array([228.0, 236.0, 246.0], dtype=np.float32) / 255.0
    c_snow_mid = np.array([196.0, 210.0, 228.0], dtype=np.float32) / 255.0
    c_ice_blue = np.array([144.0, 174.0, 206.0], dtype=np.float32) / 255.0
    c_forest_sh = np.array([118.0, 140.0, 152.0], dtype=np.float32) / 255.0
    c_granite_dk = np.array([52.0, 62.0, 78.0], dtype=np.float32) / 255.0
    c_granite_lt = np.array([92.0, 106.0, 126.0], dtype=np.float32) / 255.0
    c_trench_pad = np.array([98.0, 112.0, 128.0], dtype=np.float32) / 255.0

    # Sweeping cold alpine snowfields with wind-blown ice-blue troughs
    sw = np.clip(sastrugi * 0.62 + geo_b * 0.38, 0.0, 1.0)
    alb = c_snow_mid[None, None, :] * (1.0 - sw[:, :, None]) + c_snow_hi[None, None, :] * sw[:, :, None]

    # Glacial crevasse blue-ice tint in recessed glacial valleys & drainage paths
    glac_w = np.clip(smoothstep(0.30, 0.72, drain_2k) * (1.0 - smoothstep(0.24, 0.48, steep)), 0.0, 0.75)
    alb = alb * (1.0 - glac_w[:, :, None] * 0.62) + c_ice_blue[None, None, :] * (glac_w[:, :, None] * 0.62)

    # Subtle boreal snow-pine forest shadow belts on flanking valley plateaus (|x| = 240..1250 m, z in [-1600..+450])
    f_band = (
        smoothstep(220.0, 340.0, np.abs(WX))
        * smoothstep(1380.0, 960.0, np.abs(WX))
        * smoothstep(-1750.0, -1200.0, WZ)
        * smoothstep(650.0, 300.0, WZ)
        * (1.0 - smoothstep(0.22, 0.40, steep))
    )
    f_clump = smoothstep(0.36, 0.76, geo_m * 0.65 + (1.0 - geo_crag) * 0.35) * f_band
    alb = alb * (1.0 - f_clump[:, :, None] * 0.44) + c_forest_sh[None, None, :] * (f_clump[:, :, None] * 0.44)

    # Exposed jagged alpine granite strictly on real steep rock cliff faces (zero thin contour outlines!)
    y_bed = h_2k + (geo_b - 0.5) * 42.0
    strata = 0.5 + 0.5 * np.sin(y_bed * 0.13 + geo_m * 3.0)
    cliff_c = c_granite_dk[None, None, :] * (1.0 - strata[:, :, None] * 0.55) + c_granite_lt[None, None, :] * (strata[:, :, None] * 0.55)
    ledge_sn = smoothstep(0.72, 0.92, strata) * smoothstep(0.22, 0.74, geo_crag)
    cliff_c = cliff_c * (1.0 - ledge_sn[:, :, None] * 0.65) + c_snow_hi[None, None, :] * (ledge_sn[:, :, None] * 0.65)

    cliff_w = smoothstep(0.32, 0.56, steep) * (0.45 + 0.55 * smoothstep(0.28, 0.75, geo_m))
    cliff_w = np.maximum(cliff_w, smoothstep(0.46, 0.66, steep))
    alb = alb * (1.0 - cliff_w[:, :, None] * 0.88) + cliff_c * (cliff_w[:, :, None] * 0.88)

    # Excavated steel-slate bedrock floor inside the Thermal Oscillator Trench & Oscillator basin
    floor_mask = smoothstep(0.70, 0.96, trench_2k) * (1.0 - cliff_w)
    drift_dust = smoothstep(0.32, 0.78, sastrugi * 0.65 + geo_m * 0.35)
    trench_col = c_trench_pad[None, None, :] * (1.0 - drift_dust[:, :, None] * 0.52) + c_snow_mid[None, None, :] * (drift_dust[:, :, None] * 0.52)
    alb = alb * (1.0 - floor_mask[:, :, None] * 0.78) + trench_col * (floor_mask[:, :, None] * 0.78)

    # Crisp directional arctic orbital hillshade (cool blue-grey shadows!)
    inv_l = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    sun_dot = np.clip((-gx * inv_l) * (-0.54) + inv_l * 0.64 + (-gy * inv_l) * (-0.54), 0.14, 1.0)
    sh_k = 0.10 + 0.32 * smoothstep(0.12, 0.44, steep)
    shade_rgb = np.stack([0.84 + 0.16 * sun_dot, 0.90 + 0.10 * sun_dot, 0.96 + 0.04 * sun_dot], axis=-1)
    alb *= (1.0 - sh_k[:, :, None]) + sh_k[:, :, None] * (shade_rgb * 1.10)

    crev_dk = smoothstep(0.34, 0.08, cav_2k) * smoothstep(0.14, 0.42, steep)
    alb = alb * (1.0 - crev_dk[:, :, None] * 0.34) + c_granite_dk[None, None, :] * (crev_dk[:, :, None] * 0.20)

    grain = np.clip(1.0 + fine_sp * 0.036, 0.88, 1.12)
    alb = np.clip(alb * grain[:, :, None], 0.04, 0.97)
    # Strictly enforce cool arctic channel ordering (R <= G <= B -> ZERO pink/magenta even post-JPEG!)
    alb[:, :, 0] = np.minimum(alb[:, :, 0], alb[:, :, 1] * 0.965)
    alb[:, :, 1] = np.minimum(alb[:, :, 1], alb[:, :, 2] * 0.965)

    macro_u8 = np.clip(np.round(alb * 255.0), 0, 255).astype(np.uint8)
    Image.fromarray(macro_u8, mode="RGB").save(
        DEM_DIR / f"{spec.pid}_macro_albedo.jpg", format="JPEG", quality=JPEG_QUALITY, subsampling=0
    )
    return macro_u8


def build_starkiller_snow_pbr(rng: np.random.Generator) -> None:
    print("[STARKILLER 3/4] Generating 2048x2048 seamless starkiller_snow PBR pack...")
    S = PBR_SIZE
    u = np.arange(S, dtype=np.float32) / float(S)
    U, V = np.meshgrid(u, u)

    macro_d = periodic_fft_noise((S, S), beta=2.45, rng=rng, min_freq=1.0, max_freq=14.0)
    sw1 = periodic_fft_noise((S, S), beta=2.2, rng=rng, min_freq=2.0, max_freq=14.0) * 0.34
    sw2 = periodic_fft_noise((S, S), beta=1.85, rng=rng, min_freq=6.0, max_freq=36.0) * 0.12
    fork = smoothstep(-0.30, 0.55, periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=2.0, max_freq=12.0))

    # Crisp wind-sculpted glacial sastrugi snow ridges & frost cornices
    ph1 = 2.0 * math.pi * (4.0 * U + 13.0 * V) + (sw1 + sw2) * 4.4
    ph2 = 2.0 * math.pi * (5.0 * U + 12.0 * V) + (sw1 * 0.85 - sw2 * 1.1) * 4.0 + 1.4
    s1 = np.sin(ph1) + 0.36 * np.sin(2.0 * ph1 - 0.65) + 0.14 * np.sin(3.0 * ph1 - 1.2)
    s2 = np.sin(ph2) + 0.36 * np.sin(2.0 * ph2 - 0.65) + 0.14 * np.sin(3.0 * ph2 - 1.2)
    sastrugi = np.clip((s1 * (1.0 - fork) + s2 * fork) * 0.40 + 0.50, 0.0, 1.0)

    # Sharp wind-scoured fluted snow troughs & secondary micro-ripples
    ph3 = 2.0 * math.pi * (10.0 * U + 34.0 * V) + sw1 * 5.0
    micro_rip = np.clip((np.sin(ph3) + 0.28 * np.sin(2.0 * ph3 - 0.55)) * 0.42 + 0.50, 0.0, 1.0)
    scour = periodic_fbm((S, S), 14, 28, 4, rng, persistence=0.54, ridged=True)
    powder_m = periodic_fft_noise((S, S), beta=1.75, rng=rng, min_freq=18.0, max_freq=220.0)
    frost_spark = periodic_fft_noise((S, S), beta=0.82, rng=rng, min_freq=180.0, max_freq=960.0)

    # Small wind-packed snow crust chips / ice chunks
    pf1, _, pcid1 = periodic_voronoi((S, S), 72, 72, rng, jitter=0.88)
    ice_chunks = np.power(np.clip(1.0 - (pf1 / 0.24) ** 1.6, 0.0, 1.0), 0.6) * (pcid1 > 0.78).astype(np.float32)

    h_snow = (
        macro_d * 0.18
        + (sastrugi - 0.5) * 0.86
        + (micro_rip - 0.5) * 0.22
        + (scour - 0.45) * 0.20
        + ice_chunks * 0.26
        + powder_m * 0.072
        + frost_spark * 0.032
    ).astype(np.float32)

    # Strictly cold white-blue arctic snow (ZERO pink/magenta!)
    c_crest = np.array([236.0, 242.0, 250.0], dtype=np.float32) / 255.0
    c_snow = np.array([214.0, 224.0, 238.0], dtype=np.float32) / 255.0
    c_trough = np.array([174.0, 196.0, 222.0], dtype=np.float32) / 255.0
    c_ice_glint = np.array([244.0, 249.0, 255.0], dtype=np.float32) / 255.0

    alb = c_snow[None, None, :] * (1.0 - smoothstep(0.45, 0.90, sastrugi)[:, :, None] * 0.65) + c_crest[None, None, :] * (
        smoothstep(0.45, 0.90, sastrugi)[:, :, None] * 0.65
    )
    tr_w = 1.0 - smoothstep(0.08, 0.46, sastrugi)
    alb = alb * (1.0 - tr_w[:, :, None] * 0.58) + c_trough[None, None, :] * (tr_w[:, :, None] * 0.58)

    # Crisp sparkling frost crystals
    spark_m = smoothstep(1.65, 2.70, frost_spark)
    alb = alb * (1.0 - spark_m[:, :, None] * 0.55) + c_ice_glint[None, None, :] * (spark_m[:, :, None] * 0.55)

    h_blur = gaussian_blur_fft(h_snow, 7.0, periodic=True)
    ao = np.clip(1.0 + (h_snow - h_blur) * 0.22, 0.80, 1.12)
    alb = np.clip(alb * ao[:, :, None] * np.clip(1.0 + powder_m * 0.028 + frost_spark * 0.025, 0.90, 1.10)[:, :, None], 0.52, 0.99)
    # Hard cool-arctic channel lock (R <= G <= B even post-JPEG!)
    alb[:, :, 0] = np.minimum(alb[:, :, 0], alb[:, :, 1] * 0.965)
    alb[:, :, 1] = np.minimum(alb[:, :, 1], alb[:, :, 2] * 0.965)

    # Roughness: glazed sastrugi crests (0.40..0.54), packed powder (0.60..0.82), sparkling ice crystals (0.28)
    rgh = (
        0.68
        - smoothstep(0.50, 0.92, sastrugi) * 0.20
        + tr_w * 0.14
        - ice_chunks * 0.18
        - spark_m * 0.24
        + powder_m * 0.025
    )
    rgh = np.clip(rgh, 0.28, 0.86)
    save_pbr_pack("starkiller_snow", alb, h_snow, rgh, nrm_strength=2.9)


def build_starkiller_cliff_pbr(rng: np.random.Generator) -> None:
    print("[STARKILLER 4/4] Generating 2048x2048 seamless starkiller_cliff PBR pack...")
    S = PBR_SIZE
    u = np.arange(S, dtype=np.float32) / float(S)
    U, V = np.meshgrid(u, u)

    # Steeply fractured alpine granite strata with frosty horizontal snow ledges
    sw_b = periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=2.0, max_freq=10.0) * 0.014
    sw_m = periodic_fft_noise((S, S), beta=1.6, rng=rng, min_freq=12.0, max_freq=60.0) * 0.004
    V_bed = np.mod(V + sw_b + sw_m + 0.06 * np.sin(2.0 * math.pi * U), 1.0)

    col_n = 1024
    t_c = np.arange(col_n, dtype=np.float32) / float(col_n)
    st_1d = np.zeros(col_n, dtype=np.float32)
    for freq, amp in [(6, 0.22), (13, 0.24), (21, 0.22), (33, 0.18), (51, 0.12)]:
        st_1d += amp * np.sin(2.0 * math.pi * freq * t_c + float(rng.uniform(0.0, 2.0 * math.pi)))
    st_1d = (st_1d - st_1d.min()) / max(1e-6, st_1d.max() - st_1d.min())
    idx_f = V_bed * float(col_n)
    i0 = np.floor(idx_f).astype(np.int32) % col_n
    i1 = (i0 + 1) % col_n
    fr = idx_f - np.floor(idx_f)
    strata_h = (st_1d[i0] * (1.0 - fr) + st_1d[i1] * fr).astype(np.float32)

    # Razor-sharp angular alpine granite slabs & vertical slate cleavage
    jw_x = periodic_fft_noise((S, S), beta=1.5, rng=rng, min_freq=16.0, max_freq=210.0) * 0.062
    jw_y = periodic_fft_noise((S, S), beta=1.5, rng=rng, min_freq=16.0, max_freq=210.0) * 0.055
    _, edge1, cid1 = periodic_voronoi((S, S), 14, 24, rng, jitter=0.72, warp_x=jw_x, warp_y=jw_y)
    _, edge2, cid2 = periodic_voronoi((S, S), 32, 48, rng, jitter=0.78, warp_x=jw_x * 1.25, warp_y=jw_y * 1.25)

    slab_r = (cid1 - 0.5) * 0.68 * smoothstep(0.0, 0.14, edge1) + (cid2 - 0.5) * 0.34 * smoothstep(0.0, 0.12, edge2)
    c_gate = smoothstep(0.36, 0.80, periodic_fbm((S, S), 9, 9, 3, rng))
    cracks = np.clip(
        np.maximum((1.0 - smoothstep(0.004, 0.026, edge1)) * c_gate, (1.0 - smoothstep(0.003, 0.020, edge2)) * 0.65),
        0.0,
        1.0,
    )

    crag_m = periodic_fbm((S, S), 22, 26, 5, rng, persistence=0.58, ridged=True)
    gran_r = periodic_fft_noise((S, S), beta=1.3, rng=rng, min_freq=36.0, max_freq=540.0)
    fine_g = periodic_fft_noise((S, S), beta=0.86, rng=rng, min_freq=180.0, max_freq=960.0)

    h_clf = (
        strata_h * 0.66
        + slab_r * 0.80
        - cracks * 0.78
        + (crag_m - 0.45) * 0.36
        + gran_r * 0.090
        + fine_g * 0.042
    ).astype(np.float32)

    # Upward-facing snow ledges perched cleanly on granite shelves
    dh_dv = (np.roll(h_clf, -3, axis=0) - np.roll(h_clf, 3, axis=0)) * 0.25
    snow_ledge = smoothstep(0.022, 0.105, dh_dv) * (1.0 - cracks * 0.85)
    frost_dust = smoothstep(0.45, 0.88, periodic_fbm((S, S), 12, 16, 4, rng)) * 0.32

    c_crev = np.array([26.0, 32.0, 42.0], dtype=np.float32) / 255.0
    c_gran_dk = np.array([50.0, 58.0, 72.0], dtype=np.float32) / 255.0
    c_gran_mid = np.array([76.0, 86.0, 104.0], dtype=np.float32) / 255.0
    c_slate_lt = np.array([112.0, 126.0, 146.0], dtype=np.float32) / 255.0
    c_snow_l = np.array([216.0, 228.0, 244.0], dtype=np.float32) / 255.0

    bv = np.clip(strata_h * 0.45 + cid1 * 0.28 + crag_m * 0.27, 0.0, 1.0)
    t1 = smoothstep(0.15, 0.55, bv)[:, :, None]
    t2 = smoothstep(0.55, 0.90, bv)[:, :, None]
    alb = c_gran_dk[None, None, :] * (1.0 - t1) + c_gran_mid[None, None, :] * t1
    alb = alb * (1.0 - t2) + c_slate_lt[None, None, :] * t2
    alb *= (0.88 + 0.24 * cid2)[:, :, None]

    # Frost & snow shelves clinging to granite ledges
    sn_tot = np.clip(snow_ledge * 0.86 + frost_dust * 0.38, 0.0, 0.88)
    alb = alb * (1.0 - sn_tot[:, :, None]) + c_snow_l[None, None, :] * sn_tot[:, :, None]
    alb = alb * (1.0 - cracks[:, :, None] * 0.84) + c_crev[None, None, :] * (cracks[:, :, None] * 0.84)

    h_bm = gaussian_blur_fft(h_clf, 12.0, periodic=True)
    h_bs = gaussian_blur_fft(h_clf, 3.0, periodic=True)
    ao = np.clip(1.0 + (h_clf - h_bm) * 0.28 + (h_clf - h_bs) * 0.32, 0.54, 1.18)
    alb = np.clip(alb * ao[:, :, None] * np.clip(1.0 + gran_r * 0.06 + fine_g * 0.05, 0.78, 1.22)[:, :, None], 0.04, 0.96)
    # Cool arctic lock (R <= G <= B even post-JPEG!)
    alb[:, :, 0] = np.minimum(alb[:, :, 0], alb[:, :, 1] * 0.965)
    alb[:, :, 1] = np.minimum(alb[:, :, 1], alb[:, :, 2] * 0.965)

    rgh = (
        0.84
        - sn_tot * 0.28
        - smoothstep(0.50, 0.92, crag_m) * 0.07
        + cracks * 0.11
        + fine_g * 0.015
    )
    rgh = np.clip(rgh, 0.48, 0.94)
    save_pbr_pack("starkiller_cliff", alb, h_clf, rgh, nrm_strength=3.3)


# ===========================================================================
# PLANET 3: MANDALORE (Flat 3800 m Sundari Basin + Fusion Bomb Craters + Mesas)
# ===========================================================================
def build_mandalore_dem(
    spec: PlanetSpec,
    rng: np.random.Generator,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, List[Tuple[float, float, float, float, float]]]:
    print("[MANDALORE 1/4] Generating 20 km Sundari & Glassed Crater DEM (1024x1024)...")
    WX, WZ = make_dem_grid(spec)

    w1_x = (nonperiodic_fbm_world(WX, WZ, 3600.0, 4, rng, 0.52) - 0.5) * 1950.0
    w1_z = (nonperiodic_fbm_world(WX + 2210.0, WZ - 1720.0, 3600.0, 4, rng, 0.52) - 0.5) * 1950.0
    w2_x = (nonperiodic_fbm_world(WX - 890.0, WZ + 1210.0, 960.0, 4, rng, 0.54) - 0.5) * 480.0
    w2_z = (nonperiodic_fbm_world(WX + 1390.0, WZ + 790.0, 960.0, 4, rng, 0.54) - 0.5) * 480.0
    WXw = WX + w1_x + w2_x * 0.65
    WZw = WZ + w1_z + w2_z * 0.65

    # Shattered desert caldera mesas & fractured plains across the 20 km world
    continent = nonperiodic_fbm_world(WXw, WZw, 5600.0, 5, rng, 0.54)
    mesa_n = nonperiodic_fbm_world(WX + w2_x * 0.9, WZ + w2_z * 0.9, 2100.0, 5, rng, 0.53)
    fract_ridge = nonperiodic_fbm_world(WXw * 1.12, WZw * 1.12, 1850.0, 5, rng, 0.55, ridged=True)
    fine_crag = nonperiodic_fbm_world(WX, WZ, 220.0, 4, rng, 0.54, ridged=True)

    # Distance from Sundari Dome center (0.0, -1850.0), diameter 3800 m -> radius 1900 m
    sdx = WX - 0.0
    sdz = WZ - (-1850.0)
    r_sun = np.sqrt(sdx * sdx + sdz * sdz)
    ang_sun = np.arctan2(sdz, sdx)

    # Organic shattered caldera mesas & sweeping glassed wasteland (ZERO square box & ZERO ceiling clipping!)
    # Warped natural approach basin sweeping organically south from Sundari Dome (0, -1850) into open cratered flats
    app_wx = WX + w2_x * 0.85
    app_wz = WZ + w2_z * 0.85
    south_basin = np.exp(-((app_wx) / 2150.0) ** 2) * np.exp(-((app_wz - 700.0) / 2100.0) ** 2)
    outer_caldera = smoothstep(2800.0, 8200.0, r_sun)
    flank_caldera = smoothstep(2500.0, 5200.0, np.abs(app_wx)) * smoothstep(3200.0, -5200.0, app_wz)

    # ~42% open cratered glass desert plains (-132..-70 m), ~58% towering shattered caldera mesas (+60..+265 m)!
    mesa_field = continent * 0.56 + mesa_n * 0.44 + outer_caldera * 0.22 + flank_caldera * 0.24 - south_basin * 0.42
    mesa_tier1 = smoothstep(0.45, 0.62, mesa_field)
    mesa_tier2 = smoothstep(0.64, 0.80, mesa_field)
    mesa_spire = smoothstep(0.72, 0.92, mesa_field) * np.power(fract_ridge, 1.35)

    glass_plain_y = -130.0 + (continent - 0.42) * 30.0 + (mesa_n - 0.5) * 18.0
    outer_h = (
        glass_plain_y
        + mesa_tier1 * 145.0
        + mesa_tier2 * 112.0
        + mesa_spire * 110.0
        + outer_caldera * (38.0 + 48.0 * fract_ridge) * mesa_tier1
    )

    # Dissect high outer mesas with sinuous fractured blast rifts so 20 km panorama feels monumental!
    blast_rift = smoothstep(0.74, 0.94, fract_ridge) * smoothstep(2600.0, 5200.0, r_sun)
    outer_h = outer_h * (1.0 - blast_rift * 0.72) + (-132.0) * (blast_rift * 0.72)

    # Stepped shattered caldera mesa terracing
    dip = (WX * 0.0036 - WZ * 0.0042) + (continent - 0.5) * 34.0
    h_rel = outer_h + dip
    st_s = 44.0
    p_s = (h_rel / st_s) - np.floor(h_rel / st_s)
    terr = (np.floor(h_rel / st_s) + smoothstep(0.0, 0.34, p_s) * 0.76 + p_s * 0.24) * st_s - dip
    t_mask = smoothstep(-95.0, -15.0, outer_h) * 0.66
    h_m = outer_h * (1.0 - t_mask) + terr * t_mask
    h_m = soft_cap_high(h_m, knee=195.0, ceiling=270.0)

    # Radial blast-wave ejecta ridges rippling outward from Sundari bombardment perimeter (r = 2050..4200 m)
    blast_ring = smoothstep(1980.0, 2320.0, r_sun) * smoothstep(4600.0, 2900.0, r_sun)
    rad_rays = 0.5 + 0.5 * np.sin(ang_sun * 14.0 + (mesa_n - 0.5) * 3.8) * np.cos(ang_sun * 7.0 - (continent - 0.5) * 2.5)
    shock_wave = np.sin((r_sun - 2000.0) * 0.011 + (mesa_n - 0.5) * 2.4)
    h_m += blast_ring * (shock_wave * 9.5 + (rad_rays - 0.5) * 18.0)

    # Blend cleanly down to the flat Sundari Dome crater floor (y = -132.0 m for r <= 1940 m around (0, -1850))
    # Subtle +/- 1.5 m crater floor variation strictly in outer rim r = 1850..1950 m; dead flat inside r <= 1850 m!
    rim_var = (mesa_n - 0.5) * 2.6 * smoothstep(1845.0, 1920.0, r_sun) * smoothstep(1990.0, 1935.0, r_sun)
    sun_basin_w = smootherstep(2280.0, 1935.0, r_sun + (mesa_n - 0.5) * 140.0 * smoothstep(1945.0, 2200.0, r_sun))
    sun_core_w = smootherstep(1945.0, 1855.0, r_sun)
    h_m = h_m * (1.0 - sun_basin_w) + (-132.0 + rim_var) * sun_basin_w
    h_m = h_m * (1.0 - sun_core_w) + (-132.0) * sun_core_w

    # Dramatic overlapping Night of a Thousand Tears fusion-bomb impact craters (strictly outside r_sun >= 2080 m!)
    # Tuple: (cx, cz, radius_m, depth_m, glow_intensity)
    craters: List[Tuple[float, float, float, float, float]] = [
        # Hero southern approach fusion craters (z = +200..+1150, clearly visible approaching Sundari!)
        (-420.0, 420.0, 220.0, 16.0, 1.00),
        (560.0, 520.0, 260.0, 18.5, 0.95),
        (-1020.0, 260.0, 290.0, 21.0, 0.90),
        (1140.0, 180.0, 275.0, 19.5, 0.92),
        (80.0, 880.0, 245.0, 17.0, 0.85),
        (-740.0, 960.0, 310.0, 22.0, 0.82),
        (890.0, 1040.0, 295.0, 20.5, 0.84),
        (-1680.0, 540.0, 360.0, 25.0, 0.78),
        (1720.0, 440.0, 340.0, 23.5, 0.80),
        # East & West perimeter orbital bombardment craters hugging Sundari caldera ring (r ~ 2300..3600 m)
        (-2420.0, -1480.0, 320.0, 24.0, 1.00),
        (2460.0, -1520.0, 340.0, 25.0, 1.00),
        (-2380.0, -2420.0, 310.0, 22.5, 0.92),
        (2420.0, -2380.0, 330.0, 24.0, 0.94),
        (-1820.0, -3720.0, 380.0, 27.0, 0.88),
        (1760.0, -3840.0, 360.0, 26.0, 0.90),
        (-120.0, -4280.0, 420.0, 29.0, 0.95),
        (-2680.0, -520.0, 350.0, 25.0, 0.86),
        (2740.0, -480.0, 345.0, 24.5, 0.88),
    ]
    # Add 32 additional overlapping outer fusion-bomb craters across 20 km glass desert
    for i in range(32):
        ang = float(rng.uniform(0.0, 2.0 * math.pi))
        dist = float(rng.uniform(2550.0, 8200.0))
        cx = dist * math.cos(ang)
        cz = -1850.0 + dist * math.sin(ang)
        rad = float(rng.uniform(160.0, 540.0))
        if math.hypot(cx, cz + 1850.0) - rad * 1.45 < 1995.0:
            continue
        dep = float(np.clip(rad * 0.068, 11.0, 34.0))
        glow = float(np.clip(1.15 - (dist - 2400.0) / 5500.0, 0.25, 0.95))
        craters.append((cx, cz, rad, dep, glow))

    # Stamp craters safely masked outside the Sundari Dome footprint (r > 1955 m)
    crater_allow = smootherstep(1950.0, 2080.0, r_sun)
    for cx, cz, rad, dep, _glow in craters:
        dx = WX - cx
        dz = WZ - cz
        r = np.sqrt(dx * dx + dz * dz)
        rn = r / rad
        active = rn < 1.95
        if not np.any(active):
            continue
        r_a = rn[active]
        ang = np.arctan2(dz[active], dx[active])
        ray_mod = 0.85 + 0.15 * np.sin(ang * 6.0 + cx * 0.01) * np.cos(ang * 11.0 - cz * 0.01)
        bowl = -dep * np.power(np.clip(1.0 - r_a * r_a, 0.0, 1.0), 1.35)
        rim = (dep * 0.46) * np.exp(-((r_a - 1.05) / 0.24) ** 2) * ray_mod
        peak = (dep * 0.18) * np.exp(-((r_a / 0.22) ** 2)) if rad > 280.0 else 0.0
        h_m[active] += (bowl + rim + peak) * crater_allow[active]

    # Fine rocky crags on shattered outer caldera cliffs (zero on Sundari floor!)
    cell_m = spec.world_size / float(DEM_SIZE - 1)
    gy0, gx0 = np.gradient(h_m, cell_m)
    sl0 = np.sqrt(gx0 * gx0 + gy0 * gy0)
    h_m += (fine_crag - 0.46) * 20.0 * smoothstep(0.12, 0.42, sl0) * crater_allow

    # Protect Sundari basin 100% during erosion
    erode_prot = smootherstep(1950.0, 2150.0, r_sun)
    h_m, drainage_soft = thermal_talus_and_d8_erosion(
        h_m, spec.world_size, erode_prot=erode_prot, talus_slope=1.20, talus_iters=7, incision_strength=13.0
    )

    # Hard re-pin Sundari Dome foundation (r <= 1860 m exact -132.0 m, r <= 1940 m within +/- 1.2 m)
    h_m = h_m * (1.0 - sun_core_w) + (-132.0) * sun_core_w
    h_m = soften_dem_border(h_m, spec.h_min, spec.h_max)
    cavity_ao = compute_cavity_ao(h_m, drainage_soft, low_ref_y=-110.0, high_ref_y=35.0)
    cavity_ao = np.where(sun_core_w > 0.5, 0.56, cavity_ao).astype(np.float32)

    save_dem_h16(spec, h_m, cavity_ao)
    return h_m, cavity_ao, drainage_soft, craters


def build_mandalore_macro_albedo(
    spec: PlanetSpec,
    h_1024: np.ndarray,
    cav_1024: np.ndarray,
    drain_1024: np.ndarray,
    craters: List[Tuple[float, float, float, float, float]],
    rng: np.random.Generator,
) -> np.ndarray:
    print("[MANDALORE 2/4] Generating 2048x2048 Night of a Thousand Tears macro albedo...")
    h_2k = up2k_field(h_1024)
    cav_2k = np.clip(up2k_field(cav_1024), 0.0, 1.0)
    drain_2k = np.clip(up2k_field(drain_1024), 0.0, 1.0)
    WX, WZ = make_macro_grid(spec)

    cell_2k = spec.world_size / float(MACRO_SIZE)
    gy, gx = np.gradient(h_2k, cell_2k)
    slope = np.sqrt(gx * gx + gy * gy)
    steep = slope / np.sqrt(1.0 + slope * slope)

    geo_b = nonperiodic_fbm_world(WX, WZ, 2600.0, 4, rng, 0.54)
    geo_m = nonperiodic_fbm_world(WX + 690.0, WZ - 1180.0, 540.0, 4, rng, 0.55)
    geo_crag = nonperiodic_fbm_world(WX - 420.0, WZ + 740.0, 160.0, 4, rng, 0.56, ridged=True)
    fine_sp = periodic_fft_noise((MACRO_SIZE, MACRO_SIZE), beta=1.15, rng=rng, min_freq=40.0, max_freq=920.0)

    # Readable medium-dark crystalline trinitite green-charcoal & bronze glass palette (NOT pitch black!)
    c_trinitite = np.array([82.0, 90.0, 76.0], dtype=np.float32) / 255.0
    c_glass_lt = np.array([106.0, 112.0, 96.0], dtype=np.float32) / 255.0
    c_bronze_ash = np.array([96.0, 82.0, 68.0], dtype=np.float32) / 255.0
    c_mesa_dk = np.array([62.0, 58.0, 56.0], dtype=np.float32) / 255.0
    c_mesa_cop = np.array([138.0, 86.0, 52.0], dtype=np.float32) / 255.0
    c_scorch = np.array([44.0, 38.0, 34.0], dtype=np.float32) / 255.0
    c_ember_hot = np.array([224.0, 108.0, 34.0], dtype=np.float32) / 255.0
    c_ember_mid = np.array([172.0, 66.0, 22.0], dtype=np.float32) / 255.0
    c_sundari_pad = np.array([74.0, 78.0, 76.0], dtype=np.float32) / 255.0

    # Crystalline trinitite desert floor
    gl_v = np.clip(geo_b * 0.55 + geo_m * 0.45, 0.0, 1.0)
    alb = c_trinitite[None, None, :] * (1.0 - gl_v[:, :, None] * 0.58) + c_glass_lt[None, None, :] * (gl_v[:, :, None] * 0.58)
    br_v = smoothstep(0.38, 0.78, geo_m * 0.6 + (1.0 - geo_b) * 0.4)
    alb = alb * (1.0 - br_v[:, :, None] * 0.36) + c_bronze_ash[None, None, :] * (br_v[:, :, None] * 0.36)

    # Stratified caldera mesa cliffs with vitrified amber-copper heat streaks
    y_bed = h_2k + (WX * 0.0036 - WZ * 0.0042) + (geo_b - 0.5) * 32.0
    strata = 0.5 + 0.5 * np.sin(y_bed * 0.13 + geo_m * 3.4)
    cliff_c = c_mesa_dk[None, None, :] * (1.0 - strata[:, :, None] * 0.65) + c_mesa_cop[None, None, :] * (strata[:, :, None] * 0.65)
    cliff_w = smoothstep(0.22, 0.48, steep)
    alb = alb * (1.0 - cliff_w[:, :, None] * 0.86) + cliff_c * (cliff_w[:, :, None] * 0.86)

    # Sundari foundation crater apron (r <= 1900 m around (0, -1850)) - subtle weathered slate foundation
    r_sun = np.sqrt(WX * WX + (WZ + 1850.0) ** 2)
    sun_m = smootherstep(1940.0, 1850.0, r_sun)
    pad_c = c_sundari_pad[None, None, :] * (0.94 + 0.12 * geo_m[:, :, None])
    alb = alb * (1.0 - sun_m[:, :, None] * 0.62) + pad_c * (sun_m[:, :, None] * 0.62)

    # Dramatic molten fracture lines & glowing blast ring around Sundari perimeter (r = 1930..4400 m)
    perim_ring = smoothstep(1910.0, 2120.0, r_sun) * smoothstep(4600.0, 2750.0, r_sun)
    molten_crack = smoothstep(0.76, 0.94, geo_crag) * perim_ring * (1.0 - cliff_w * 0.5)
    alb = alb * (1.0 - molten_crack[:, :, None] * 0.82) + c_ember_hot[None, None, :] * (molten_crack[:, :, None] * 0.82)

    # Smoldering amber-orange scorched blast craters & glassy ejecta halos!
    for cx, cz, rad, _dep, glow in craters:
        dx = WX - cx
        dz = WZ - cz
        r = np.sqrt(dx * dx + dz * dz)
        rn = r / rad
        active = rn < 2.25
        if not np.any(active):
            continue
        r_a = rn[active]
        ang = np.arctan2(dz[active], dx[active])
        ray = 0.72 + 0.28 * np.sin(ang * 7.0 + cx * 0.03) * np.cos(ang * 13.0 - cz * 0.02)
        cr_a = geo_crag[active]
        ejecta_w = np.clip(np.exp(-((r_a - 1.15) / (0.38 * ray)) ** 2) * 0.42, 0.0, 0.45)
        scorch_w = np.clip((1.0 - smoothstep(0.15, 0.95, r_a / ray)) * 0.55, 0.0, 0.62)
        ember_core = np.clip((1.0 - smoothstep(0.05, 0.68, r_a)) * (0.32 + 0.68 * smoothstep(0.42, 0.86, cr_a)) * glow, 0.0, 0.86)
        ember_rim = np.clip(np.exp(-((r_a - 0.88) / 0.14) ** 2) * smoothstep(0.55, 0.90, cr_a) * glow * 0.65, 0.0, 0.65)
        alb_a = alb[active]
        alb_a = alb_a * (1.0 - ejecta_w[:, None]) + c_glass_lt[None, :] * ejecta_w[:, None]
        alb_a = alb_a * (1.0 - scorch_w[:, None]) + c_scorch[None, :] * scorch_w[:, None]
        alb_a = alb_a * (1.0 - ember_rim[:, None]) + c_ember_mid[None, :] * ember_rim[:, None]
        alb_a = alb_a * (1.0 - ember_core[:, None]) + c_ember_hot[None, :] * ember_core[:, None]
        alb[active] = alb_a

    # Directional relief contrast & micro-grain
    inv_l = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    sun_dot = np.clip((-gx * inv_l) * (-0.54) + inv_l * 0.64 + (-gy * inv_l) * (-0.54), 0.16, 1.0)
    sh_k = 0.08 + 0.30 * smoothstep(0.14, 0.45, steep)
    alb *= (1.0 - sh_k + sh_k * (sun_dot * 1.22))[:, :, None]

    crev_dk = smoothstep(0.36, 0.08, cav_2k) * smoothstep(0.08, 0.32, steep + drain_2k * 0.35)
    alb *= (1.0 - crev_dk[:, :, None] * 0.35)

    grain = np.clip(1.0 + fine_sp * 0.052, 0.82, 1.18)
    alb = np.clip(alb * grain[:, :, None], 0.03, 0.95)

    macro_u8 = np.clip(np.round(alb * 255.0), 0, 255).astype(np.uint8)
    Image.fromarray(macro_u8, mode="RGB").save(
        DEM_DIR / f"{spec.pid}_macro_albedo.jpg", format="JPEG", quality=JPEG_QUALITY, subsampling=0
    )
    return macro_u8


def build_mandalore_glass_pbr(rng: np.random.Generator) -> None:
    print("[MANDALORE 3/4] Generating 2048x2048 seamless mandalore_glass PBR pack...")
    S = PBR_SIZE
    u = np.arange(S, dtype=np.float32) / float(S)
    U, V = np.meshgrid(u, u)

    # Fused trinitite glass blast ripples + fractured crystalline polygonal glass plates!
    macro_u = periodic_fft_noise((S, S), beta=2.25, rng=rng, min_freq=1.0, max_freq=16.0)
    rw1 = periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=2.0, max_freq=14.0) * 0.34
    rw2 = periodic_fft_noise((S, S), beta=1.8, rng=rng, min_freq=6.0, max_freq=34.0) * 0.12
    ph1 = 2.0 * math.pi * (5.0 * U + 14.0 * V) + (rw1 + rw2) * 4.4
    ph2 = 2.0 * math.pi * (11.0 * U - 23.0 * V) + rw1 * 3.8
    blast_rip = np.clip((np.sin(ph1) + 0.32 * np.sin(2.0 * ph1 - 0.5) + 0.20 * np.sin(ph2)) * 0.38 + 0.5, 0.0, 1.0)

    # Multi-scale angular fractured trinitite glass shards (sharp crystal plates!)
    cw_x = periodic_fft_noise((S, S), beta=1.5, rng=rng, min_freq=14.0, max_freq=180.0) * 0.040
    cw_y = periodic_fft_noise((S, S), beta=1.5, rng=rng, min_freq=14.0, max_freq=180.0) * 0.040
    f1_a, edge1, cid1 = periodic_voronoi((S, S), 26, 26, rng, jitter=0.84, warp_x=cw_x, warp_y=cw_y)
    _, edge2, cid2 = periodic_voronoi((S, S), 64, 64, rng, jitter=0.86, warp_x=cw_x * 1.2, warp_y=cw_y * 1.2)
    _, edge3, cid3 = periodic_voronoi((S, S), 148, 148, rng, jitter=0.88)

    crack1 = 1.0 - smoothstep(0.006, 0.032, edge1)
    crack2 = (1.0 - smoothstep(0.005, 0.024, edge2)) * 0.74
    crack3 = (1.0 - smoothstep(0.005, 0.022, edge3)) * 0.42
    cracks = np.clip(np.maximum(np.maximum(crack1, crack2), crack3), 0.0, 1.0)

    # Tilted crystal glass shard bevels
    shard_h = (
        (cid1 - 0.5) * 0.54 * smoothstep(0.0, 0.14, edge1)
        + (cid2 - 0.5) * 0.28 * smoothstep(0.0, 0.12, edge2)
        - f1_a * 0.16
    )
    vesic = periodic_fft_noise((S, S), beta=1.45, rng=rng, min_freq=28.0, max_freq=340.0)
    fine_g = periodic_fft_noise((S, S), beta=0.92, rng=rng, min_freq=160.0, max_freq=940.0)

    h_gl = (
        macro_u * 0.14
        + (blast_rip - 0.5) * 0.58
        + shard_h * 0.72
        - cracks * 0.72
        + vesic * 0.062
        + fine_g * 0.030
    ).astype(np.float32)

    # Medium-dark crystalline green-charcoal trinitite & bronze slate (NOT pitch black!)
    c_trin_dk = np.array([66.0, 74.0, 64.0], dtype=np.float32) / 255.0
    c_trin_mid = np.array([92.0, 102.0, 86.0], dtype=np.float32) / 255.0
    c_trin_hi = np.array([124.0, 134.0, 112.0], dtype=np.float32) / 255.0
    c_bronze = np.array([116.0, 94.0, 74.0], dtype=np.float32) / 255.0
    c_seam_dk = np.array([34.0, 32.0, 30.0], dtype=np.float32) / 255.0
    c_seam_warm = np.array([154.0, 84.0, 42.0], dtype=np.float32) / 255.0

    gv = np.clip(cid1 * 0.45 + blast_rip * 0.35 + cid2 * 0.20, 0.0, 1.0)
    t1 = smoothstep(0.15, 0.58, gv)[:, :, None]
    t2 = smoothstep(0.60, 0.92, gv)[:, :, None]
    alb = c_trin_dk[None, None, :] * (1.0 - t1) + c_trin_mid[None, None, :] * t1
    alb = alb * (1.0 - t2) + c_trin_hi[None, None, :] * t2

    # Warm bronze vitrified slag bands catching fiery orange bombing light
    br_zone = smoothstep(0.32, 0.80, periodic_fbm((S, S), 6, 6, 3, rng))
    alb = alb * (1.0 - br_zone[:, :, None] * 0.34) + c_bronze[None, None, :] * (br_zone[:, :, None] * 0.34)
    alb *= (0.90 + 0.20 * cid3)[:, :, None]

    # Fracture seams: dark scorched ash + sparse warm vitrified copper-amber melt veins
    warm_gate = smoothstep(0.58, 0.88, periodic_fbm((S, S), 10, 10, 3, rng))
    warm_vein = (1.0 - smoothstep(0.004, 0.020, edge1)) * warm_gate
    alb = alb * (1.0 - cracks[:, :, None] * 0.80) + c_seam_dk[None, None, :] * (cracks[:, :, None] * 0.80)
    alb = alb * (1.0 - warm_vein[:, :, None] * 0.65) + c_seam_warm[None, None, :] * (warm_vein[:, :, None] * 0.65)

    h_blur = gaussian_blur_fft(h_gl, 7.0, periodic=True)
    ao = np.clip(1.0 + (h_gl - h_blur) * 0.30, 0.70, 1.16)
    alb = np.clip(alb * ao[:, :, None] * np.clip(1.0 + vesic * 0.048 + fine_g * 0.042, 0.82, 1.18)[:, :, None], 0.04, 0.92)

    # Roughness: glossy fused trinitite glass plates (0.28..0.48) vs matte ash-filled fracture cracks (0.78..0.92)
    rgh = (
        0.44
        - (cid1 - 0.5) * 0.16
        - smoothstep(0.55, 0.92, blast_rip) * 0.08
        + cracks * 0.44
        + br_zone * 0.12
        + fine_g * 0.018
    )
    rgh = np.clip(rgh, 0.26, 0.92)
    save_pbr_pack("mandalore_glass", alb, h_gl, rgh, nrm_strength=3.4)


def build_mandalore_basalt_pbr(rng: np.random.Generator) -> None:
    print("[MANDALORE 4/4] Generating 2048x2048 seamless mandalore_basalt PBR pack...")
    S = PBR_SIZE
    u = np.arange(S, dtype=np.float32) / float(S)
    U, V = np.meshgrid(u, u)

    sw_b = periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=2.0, max_freq=10.0) * 0.011
    sw_m = periodic_fft_noise((S, S), beta=1.6, rng=rng, min_freq=10.0, max_freq=58.0) * 0.004
    V_bed = np.mod(V + sw_b + sw_m, 1.0)

    col_n = 1024
    t_c = np.arange(col_n, dtype=np.float32) / float(col_n)
    st_1d = np.zeros(col_n, dtype=np.float32)
    for freq, amp in [(6, 0.22), (12, 0.24), (20, 0.22), (31, 0.18), (47, 0.14), (71, 0.09)]:
        st_1d += amp * np.sin(2.0 * math.pi * freq * t_c + float(rng.uniform(0.0, 2.0 * math.pi)))
    st_1d = (st_1d - st_1d.min()) / max(1e-6, st_1d.max() - st_1d.min())
    idx_f = V_bed * float(col_n)
    i0 = np.floor(idx_f).astype(np.int32) % col_n
    i1 = (i0 + 1) % col_n
    fr = idx_f - np.floor(idx_f)
    strata_h = (st_1d[i0] * (1.0 - fr) + st_1d[i1] * fr).astype(np.float32)

    jw_x = periodic_fft_noise((S, S), beta=1.55, rng=rng, min_freq=16.0, max_freq=200.0) * 0.060
    jw_y = periodic_fft_noise((S, S), beta=1.55, rng=rng, min_freq=16.0, max_freq=200.0) * 0.052
    _, edge1, cid1 = periodic_voronoi((S, S), 13, 28, rng, jitter=0.68, warp_x=jw_x, warp_y=jw_y)
    _, edge2, cid2 = periodic_voronoi((S, S), 30, 54, rng, jitter=0.76, warp_x=jw_x * 1.25, warp_y=jw_y * 1.25)

    slab_r = (cid1 - 0.5) * 0.62 * smoothstep(0.0, 0.14, edge1) + (cid2 - 0.5) * 0.30 * smoothstep(0.0, 0.12, edge2)
    c_gate = smoothstep(0.38, 0.80, periodic_fbm((S, S), 10, 10, 3, rng))
    cracks = np.clip(
        np.maximum((1.0 - smoothstep(0.004, 0.025, edge1)) * c_gate, (1.0 - smoothstep(0.003, 0.019, edge2)) * 0.65),
        0.0,
        1.0,
    )

    crag_m = periodic_fbm((S, S), 20, 24, 5, rng, persistence=0.58, ridged=True)
    rock_r = periodic_fft_noise((S, S), beta=1.35, rng=rng, min_freq=32.0, max_freq=520.0)
    fine_g = periodic_fft_noise((S, S), beta=0.88, rng=rng, min_freq=180.0, max_freq=960.0)

    h_mb = (
        strata_h * 0.70
        + slab_r * 0.78
        - cracks * 0.76
        + (crag_m - 0.45) * 0.34
        + rock_r * 0.088
        + fine_g * 0.040
    ).astype(np.float32)

    # Scorched stratified caldera mesa rock + vitrified amber-copper heat streaks
    c_crev = np.array([32.0, 28.0, 26.0], dtype=np.float32) / 255.0
    c_rock_dk = np.array([72.0, 68.0, 64.0], dtype=np.float32) / 255.0
    c_rock_mid = np.array([98.0, 90.0, 82.0], dtype=np.float32) / 255.0
    c_rock_lt = np.array([124.0, 112.0, 98.0], dtype=np.float32) / 255.0
    c_copper = np.array([166.0, 98.0, 52.0], dtype=np.float32) / 255.0

    bv = np.clip(strata_h * 0.56 + cid1 * 0.24 + crag_m * 0.20, 0.0, 1.0)
    t1 = smoothstep(0.14, 0.52, bv)[:, :, None]
    t2 = smoothstep(0.56, 0.90, bv)[:, :, None]
    alb = c_rock_dk[None, None, :] * (1.0 - t1) + c_rock_mid[None, None, :] * t1
    alb = alb * (1.0 - t2) + c_rock_lt[None, None, :] * t2
    alb *= (0.90 + 0.20 * cid2)[:, :, None]

    # Vitrified amber-copper heat-blast glaze streaks running along rock strata & vertical runnels
    heat_band = smoothstep(0.68, 0.92, strata_h) * smoothstep(0.30, 0.78, periodic_fbm((S, S), 8, 12, 3, rng))
    heat_str = smoothstep(0.55, 1.55, periodic_fft_noise((S, S), beta=1.5, rng=rng, min_freq=14.0, max_freq=220.0, aniso_x=2.2, aniso_y=0.32))
    vitrified = np.clip(np.maximum(heat_band * 0.72, heat_str * 0.58), 0.0, 0.82)
    alb = alb * (1.0 - vitrified[:, :, None] * 0.68) + c_copper[None, None, :] * (vitrified[:, :, None] * 0.68)
    alb = alb * (1.0 - cracks[:, :, None] * 0.84) + c_crev[None, None, :] * (cracks[:, :, None] * 0.84)

    h_bm = gaussian_blur_fft(h_mb, 12.0, periodic=True)
    h_bs = gaussian_blur_fft(h_mb, 3.0, periodic=True)
    ao = np.clip(1.0 + (h_mb - h_bm) * 0.28 + (h_mb - h_bs) * 0.32, 0.54, 1.18)
    alb = np.clip(alb * ao[:, :, None] * np.clip(1.0 + rock_r * 0.062 + fine_g * 0.052, 0.78, 1.22)[:, :, None], 0.03, 0.92)

    rgh = (
        0.82
        - vitrified * 0.34
        - smoothstep(0.48, 0.90, crag_m) * 0.06
        + cracks * 0.12
        + fine_g * 0.015
    )
    rgh = np.clip(rgh, 0.38, 0.94)
    save_pbr_pack("mandalore_basalt", alb, h_mb, rgh, nrm_strength=3.2)


# ===========================================================================
# PLANET 4: UMBARA (Sunken Shadow Valley + Airbase Plateau + Terraced Ridges)
# ===========================================================================
def build_umbara_dem(
    spec: PlanetSpec,
    rng: np.random.Generator,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, List[Tuple[float, float, float, float]]]:
    print("[UMBARA 1/4] Generating 20 km Shadow World DEM (1024x1024)...")
    WX, WZ = make_dem_grid(spec)

    w1_x = (nonperiodic_fbm_world(WX, WZ, 3800.0, 4, rng, 0.53) - 0.5) * 2600.0
    w1_z = (nonperiodic_fbm_world(WX + 1850.0, WZ - 2050.0, 3800.0, 4, rng, 0.53) - 0.5) * 2600.0
    w2_x = (nonperiodic_fbm_world(WX - 780.0, WZ + 1150.0, 1020.0, 4, rng, 0.54) - 0.5) * 640.0
    w2_z = (nonperiodic_fbm_world(WX + 1240.0, WZ + 810.0, 1020.0, 4, rng, 0.54) - 0.5) * 640.0
    WXw = WX + w1_x + w2_x * 0.70
    WZw = WZ + w1_z + w2_z * 0.70

    # Organic Umbaran archipelago: ~45% sunken misty bioluminescent lowlands, ~55% terraced alien ridge mesas!
    continent = nonperiodic_fbm_world(WXw, WZw, 5400.0, 5, rng, 0.54)
    mesa_n = nonperiodic_fbm_world(WX + w2_x * 0.9, WZ + w2_z * 0.9, 2200.0, 5, rng, 0.53)
    ridge_maj = nonperiodic_fbm_world(WXw * 1.14, WZw * 1.14, 2400.0, 5, rng, 0.55, ridged=True)
    ridge_sec = nonperiodic_fbm_world(WX + w2_x * 0.85, WZ + w2_z * 0.85, 840.0, 4, rng, 0.55, ridged=True)
    fine_crag = nonperiodic_fbm_world(WX, WZ, 210.0, 4, rng, 0.54, ridged=True)

    # Natural tectonic horseshoe uplift framing East/West flanks & North behind Airbase (NO straight stencil!)
    u_wx = WX + w2_x * 0.70
    u_wz = WZ + w2_z * 0.70
    e_flank = np.exp(-((u_wx - 1950.0) / 1350.0) ** 2) * np.exp(-((u_wz + 650.0) / 2200.0) ** 2)
    w_flank = np.exp(-((u_wx + 1950.0) / 1350.0) ** 2) * np.exp(-((u_wz + 650.0) / 2200.0) ** 2)
    n_ridge = np.exp(-((u_wx) / 2600.0) ** 2) * np.exp(-((u_wz + 2750.0) / 1350.0) ** 2)
    flank_uplift = np.clip(np.maximum(np.maximum(e_flank, w_flank), n_ridge), 0.0, 1.0)
    dist_c = np.sqrt((WX - spec.center_x) ** 2 + (WZ - spec.center_z) ** 2)
    outer_r = smoothstep(2200.0, 7400.0, dist_c)

    mesa_base = continent * 0.56 + mesa_n * 0.44 + flank_uplift * 0.34 + outer_r * 0.16
    t1 = smoothstep(0.43, 0.60, mesa_base)
    t2 = smoothstep(0.62, 0.78, mesa_base)
    t3 = smoothstep(0.72, 0.90, mesa_base) * np.power(ridge_sec, 1.30)

    low_valley = -120.0 + (continent - 0.38) * 34.0 + (mesa_n - 0.5) * 20.0
    outer_h = (
        low_valley
        + t1 * 145.0
        + t2 * 115.0
        + t3 * 105.0
        + outer_r * (38.0 + 42.0 * ridge_maj) * t1
    )

    # Organic dendritic misty gorges carving across outer terraced alien ridges (eliminates slab look!)
    gorge_cut = smoothstep(0.70, 0.94, ridge_maj) * smoothstep(1600.0, 3600.0, dist_c)
    outer_h = outer_h * (1.0 - gorge_cut * 0.78) + (-126.0) * (gorge_cut * 0.78)

    # Distinctive alien stepped volcanic shelf terracing
    dip = (WX * 0.0032 + WZ * 0.0038) + (continent - 0.5) * 32.0
    h_rel = outer_h + dip
    s1 = 42.0
    p1 = (h_rel / s1) - np.floor(h_rel / s1)
    tr1 = (np.floor(h_rel / s1) + smoothstep(0.0, 0.30, p1) * 0.80 + p1 * 0.20) * s1
    s2 = 18.0
    p2 = (h_rel / s2) - np.floor(h_rel / s2)
    tr2 = (np.floor(h_rel / s2) + smoothstep(0.0, 0.28, p2) * 0.72 + p2 * 0.28) * s2
    terr = (tr1 * 0.66 + tr2 * 0.34) - dip
    t_mask = smoothstep(-95.0, -20.0, outer_h) * 0.74
    h_m = outer_h * (1.0 - t_mask) + terr * t_mask
    h_m = soft_cap_high(h_m, knee=205.0, ceiling=282.0)

    # Organic scalloped combat valley basin surrounding southern approach & Airbase (ZERO Y-shaped stencil!)
    perim_w = smoothstep(450.0, 1150.0, np.sqrt(WX * WX + (WZ + 350.0) ** 2))
    vw_x = WX + (mesa_n - 0.5) * 420.0 * perim_w + (fine_crag - 0.5) * 140.0 * perim_w
    vw_z = WZ + (continent - 0.5) * 420.0 * perim_w + (ridge_sec - 0.5) * 140.0 * perim_w

    # Wide organic combat valley lobes: southern approach + central clash valley + flanking airbase passes
    sdf_south = np.sqrt((vw_x / 920.0) ** 2 + ((vw_z - 750.0) / 1450.0) ** 2) - 1.0
    sdf_mid = np.sqrt((vw_x / 840.0) ** 2 + ((vw_z + 250.0) / 860.0) ** 2) - 1.0
    sdf_north = np.sqrt((vw_x / 980.0) ** 2 + ((vw_z + 1150.0) / 720.0) ** 2) - 1.0
    sdf_val = smin(smin(sdf_south, sdf_mid, 0.32), sdf_north, 0.32)
    val_mask = smootherstep(0.32, -0.08, sdf_val)
    val_floor_y = -115.0 + (continent - 0.5) * 7.0 + (fine_crag - 0.5) * 3.0
    h_m = h_m * (1.0 - val_mask) + np.minimum(h_m, val_floor_y) * val_mask

    # Pin main southern approach corridor around (0, +500) .. (0, -200) cleanly near y = -115.0 m
    corr_core = smootherstep(340.0, 220.0, np.abs(WX)) * smootherstep(-560.0, -320.0, WZ) * smootherstep(980.0, 520.0, WZ)
    h_m = h_m * (1.0 - corr_core) + (-115.0 + (fine_crag - 0.5) * 2.4) * corr_core

    # --- EXACT HERO LANDMARK: Raised Umbaran Airbase Plateau at (0.0, -950.0), y = -88.0 m ---
    ab_dx = WX - 0.0
    ab_dz = WZ - (-950.0)
    ab_r = np.sqrt((ab_dx / 1.08) ** 2 + (ab_dz / 0.96) ** 2)
    ab_r_w = ab_r + (fine_crag - 0.5) * 38.0 * smoothstep(225.0, 320.0, ab_r)
    ab_skirt = smootherstep(385.0, 245.0, ab_r_w)
    ab_core = smootherstep(245.0, 210.0, ab_r)
    ramp_z = smootherstep(-500.0, -720.0, WZ)
    ramp_x = smootherstep(210.0, 120.0, np.abs(WX))
    ramp_m = ramp_x * smootherstep(-460.0, -560.0, WZ) * smootherstep(-840.0, -700.0, WZ)
    ramp_y = -115.0 + ramp_z * 27.0
    h_m = h_m * (1.0 - ramp_m) + np.maximum(h_m, ramp_y) * ramp_m
    h_m = h_m * (1.0 - ab_skirt) + (-88.0) * ab_skirt
    h_m = h_m * (1.0 - ab_core) + (-88.0) * ab_core

    # --- Sunken Misty Bioluminescent Craters & Sinkholes (y = -132..-142 m) ---
    sinkholes: List[Tuple[float, float, float, float]] = [
        (-520.0, 240.0, 145.0, 22.0),
        (540.0, 180.0, 155.0, 23.0),
        (-490.0, -340.0, 130.0, 20.0),
        (510.0, -380.0, 135.0, 21.0),
        (-740.0, -960.0, 170.0, 24.0),
        (760.0, -980.0, 165.0, 23.0),
        (-460.0, -1620.0, 180.0, 25.0),
        (480.0, -1660.0, 175.0, 24.0),
        (-360.0, 960.0, 160.0, 20.0),
        (420.0, 880.0, 155.0, 19.0),
    ]
    for _ in range(26):
        ang = float(rng.uniform(0.0, 2.0 * math.pi))
        dist = float(rng.uniform(1250.0, 7400.0))
        cx = dist * math.cos(ang)
        cz = -600.0 + dist * math.sin(ang)
        if math.hypot(cx, cz + 950.0) < 520.0:
            continue
        rad = float(rng.uniform(130.0, 340.0))
        dep = float(rng.uniform(18.0, 34.0))
        sinkholes.append((cx, cz, rad, dep))

    sink_protect = 1.0 - np.clip(ab_skirt * 1.2 + corr_core * 0.9, 0.0, 1.0)
    for cx, cz, rad, dep in sinkholes:
        r = np.sqrt((WX - cx) ** 2 + (WZ - cz) ** 2)
        rn = r / rad
        active = rn < 1.75
        if not np.any(active):
            continue
        r_a = rn[active]
        bowl = -dep * np.power(np.clip(1.0 - r_a * r_a, 0.0, 1.0), 1.4)
        rim = (dep * 0.22) * np.exp(-((r_a - 1.08) / 0.26) ** 2)
        h_m[active] += (bowl + rim) * sink_protect[active]

    cell_m = spec.world_size / float(DEM_SIZE - 1)
    gy0, gx0 = np.gradient(h_m, cell_m)
    sl0 = np.sqrt(gx0 * gx0 + gy0 * gy0)
    h_m += (fine_crag - 0.46) * 18.0 * smoothstep(0.12, 0.42, sl0) * (1.0 - ab_core)

    prot = np.clip(ab_skirt * 1.15 + corr_core * 0.85, 0.0, 1.0)
    h_m, drainage_soft = thermal_talus_and_d8_erosion(
        h_m, spec.world_size, erode_prot=1.0 - prot, talus_slope=1.20, talus_iters=8, incision_strength=14.0
    )

    h_m = h_m * (1.0 - ab_core) + (-88.0) * ab_core
    h_m = soften_dem_border(h_m, spec.h_min, spec.h_max)
    cavity_ao = compute_cavity_ao(h_m, drainage_soft, low_ref_y=-105.0, high_ref_y=45.0)
    cavity_ao = np.where(ab_core > 0.5, np.maximum(cavity_ao, 0.58), cavity_ao)
    sink_low = smoothstep(-116.0, -134.0, h_m) * (1.0 - ab_skirt)
    cavity_ao = np.clip(cavity_ao * (1.0 - sink_low * 0.52) + 0.14 * sink_low, 0.05, 0.98).astype(np.float32)

    save_dem_h16(spec, h_m, cavity_ao)
    return h_m, cavity_ao, drainage_soft, sinkholes


def build_umbara_macro_albedo(
    spec: PlanetSpec,
    h_1024: np.ndarray,
    cav_1024: np.ndarray,
    drain_1024: np.ndarray,
    sinkholes: List[Tuple[float, float, float, float]],
    rng: np.random.Generator,
) -> np.ndarray:
    print("[UMBARA 2/4] Generating 2048x2048 bioluminescent Shadow World macro albedo...")
    h_2k = up2k_field(h_1024)
    cav_2k = np.clip(up2k_field(cav_1024), 0.0, 1.0)
    drain_2k = np.clip(up2k_field(drain_1024), 0.0, 1.0)
    WX, WZ = make_macro_grid(spec)

    cell_2k = spec.world_size / float(MACRO_SIZE)
    gy, gx = np.gradient(h_2k, cell_2k)
    slope = np.sqrt(gx * gx + gy * gy)
    steep = slope / np.sqrt(1.0 + slope * slope)

    geo_b = nonperiodic_fbm_world(WX, WZ, 2500.0, 4, rng, 0.54)
    geo_m = nonperiodic_fbm_world(WX + 740.0, WZ - 1090.0, 520.0, 4, rng, 0.55)
    geo_crag = nonperiodic_fbm_world(WX - 380.0, WZ + 660.0, 155.0, 4, rng, 0.56, ridged=True)
    fine_sp = periodic_fft_noise((MACRO_SIZE, MACRO_SIZE), beta=1.15, rng=rng, min_freq=40.0, max_freq=920.0)

    # Medium-dark readable blue-slate / indigo volcanic soil + luminous teal & indigo moss veins (NOT pitch black!)
    c_soil_dk = np.array([56.0, 70.0, 94.0], dtype=np.float32) / 255.0
    c_soil_mid = np.array([78.0, 96.0, 126.0], dtype=np.float32) / 255.0
    c_moss_ind = np.array([68.0, 108.0, 166.0], dtype=np.float32) / 255.0
    c_bio_teal = np.array([48.0, 178.0, 204.0], dtype=np.float32) / 255.0
    c_cliff_dk = np.array([48.0, 58.0, 84.0], dtype=np.float32) / 255.0
    c_cliff_lt = np.array([92.0, 108.0, 142.0], dtype=np.float32) / 255.0
    c_cryst_cy = np.array([98.0, 208.0, 232.0], dtype=np.float32) / 255.0
    c_airbase = np.array([78.0, 90.0, 114.0], dtype=np.float32) / 255.0

    # Damp slate-blue alien soil plains
    sv = np.clip(geo_b * 0.58 + geo_m * 0.42, 0.0, 1.0)
    alb = c_soil_dk[None, None, :] * (1.0 - sv[:, :, None] * 0.65) + c_soil_mid[None, None, :] * (sv[:, :, None] * 0.65)

    # Indigo moss beds across valley bottoms & gentle terraces
    low_m = (1.0 - smoothstep(-80.0, 40.0, h_2k)) * (1.0 - smoothstep(0.18, 0.40, steep))
    moss_w = smoothstep(0.32, 0.76, geo_m * 0.6 + geo_b * 0.4) * low_m
    alb = alb * (1.0 - moss_w[:, :, None] * 0.52) + c_moss_ind[None, None, :] * (moss_w[:, :, None] * 0.52)

    # Luminous teal bioluminescent moss veins following hydrological drainage & recessed spore basins
    bio_vein = np.clip(
        smoothstep(0.26, 0.68, drain_2k) * smoothstep(0.35, 0.80, geo_crag) * (1.0 - smoothstep(0.22, 0.46, steep)),
        0.0,
        0.82,
    )
    alb = alb * (1.0 - bio_vein[:, :, None] * 0.72) + c_bio_teal[None, None, :] * (bio_vein[:, :, None] * 0.72)

    # Terraced alien indigo-slate cliffs with subtle cyan crystal seams
    y_bed = h_2k + (WX * 0.0032 + WZ * 0.0038) + (geo_b - 0.5) * 28.0
    strata = 0.5 + 0.5 * np.sin(y_bed * 0.16 + geo_m * 3.0)
    cliff_c = c_cliff_dk[None, None, :] * (1.0 - strata[:, :, None] * 0.62) + c_cliff_lt[None, None, :] * (strata[:, :, None] * 0.62)
    cryst_band = smoothstep(0.84, 0.97, strata) * smoothstep(0.45, 0.85, geo_crag)
    cliff_c = cliff_c * (1.0 - cryst_band[:, :, None] * 0.56) + c_cryst_cy[None, None, :] * (cryst_band[:, :, None] * 0.56)
    cliff_w = smoothstep(0.22, 0.46, steep)
    alb = alb * (1.0 - cliff_w[:, :, None] * 0.86) + cliff_c * (cliff_w[:, :, None] * 0.86)

    # Subtle bioluminescent spore-ring halos inside sunken misty craters
    for cx, cz, rad, _dep in sinkholes:
        r = np.sqrt((WX - cx) ** 2 + (WZ - cz) ** 2)
        rn = r / rad
        active = rn < 1.65
        if not np.any(active):
            continue
        r_a = rn[active]
        ring_w = np.clip(np.exp(-((r_a - 0.76) / 0.22) ** 2) * 0.52 * (0.45 + 0.55 * geo_crag[active]), 0.0, 0.62)
        core_w = np.clip((1.0 - smoothstep(0.10, 0.62, r_a)) * 0.42, 0.0, 0.48)
        alb_a = alb[active]
        alb_a = alb_a * (1.0 - core_w[:, None]) + c_moss_ind[None, :] * core_w[:, None]
        alb_a = alb_a * (1.0 - ring_w[:, None]) + c_bio_teal[None, :] * ring_w[:, None]
        alb[active] = alb_a

    # Subtle metallic-slate clearing on Umbaran Airbase plateau (0, -950)
    ab_r = np.sqrt((WX / 1.08) ** 2 + ((WZ + 950.0) / 0.96) ** 2)
    ab_m = smootherstep(235.0, 195.0, ab_r)
    alb = alb * (1.0 - ab_m[:, :, None] * 0.55) + c_airbase[None, None, :] * (ab_m[:, :, None] * 0.55)

    # Cool twilight orbital hillshade & grain
    inv_l = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    sun_dot = np.clip((-gx * inv_l) * (-0.50) + inv_l * 0.68 + (-gy * inv_l) * (-0.54), 0.16, 1.0)
    sh_k = 0.09 + 0.30 * smoothstep(0.14, 0.44, steep)
    alb *= (1.0 - sh_k + sh_k * (sun_dot * 1.22))[:, :, None]

    crev_dk = smoothstep(0.34, 0.08, cav_2k) * smoothstep(0.10, 0.38, steep)
    alb *= (1.0 - crev_dk[:, :, None] * 0.32)

    grain = np.clip(1.0 + fine_sp * 0.048, 0.84, 1.16)
    alb = np.clip(alb * grain[:, :, None], 0.04, 0.94)

    macro_u8 = np.clip(np.round(alb * 255.0), 0, 255).astype(np.uint8)
    Image.fromarray(macro_u8, mode="RGB").save(
        DEM_DIR / f"{spec.pid}_macro_albedo.jpg", format="JPEG", quality=JPEG_QUALITY, subsampling=0
    )
    return macro_u8


def build_umbara_moss_pbr(rng: np.random.Generator) -> None:
    print("[UMBARA 3/4] Generating 2048x2048 seamless umbara_moss PBR pack...")
    S = PBR_SIZE

    macro_u = periodic_fft_noise((S, S), beta=2.3, rng=rng, min_freq=1.0, max_freq=16.0)
    cw_x = periodic_fft_noise((S, S), beta=1.7, rng=rng, min_freq=10.0, max_freq=110.0) * 0.085
    cw_y = periodic_fft_noise((S, S), beta=1.7, rng=rng, min_freq=10.0, max_freq=110.0) * 0.085

    # Organic cellular bioluminescent moss veins & alien spore rings!
    f1_v, edge_v, cid_v = periodic_voronoi((S, S), 18, 18, rng, jitter=0.86, warp_x=cw_x, warp_y=cw_y)
    f1_s, edge_s, cid_s = periodic_voronoi((S, S), 42, 42, rng, jitter=0.88, warp_x=cw_x * 1.2, warp_y=cw_y * 1.2)
    vein_gate = smoothstep(0.28, 0.80, periodic_fbm((S, S), 7, 7, 3, rng))
    moss_veins = (1.0 - smoothstep(0.014, 0.075, edge_v)) * (0.38 + 0.62 * vein_gate)
    # Spore rings around selected Voronoi centers
    spore_sel = (cid_s > 0.62).astype(np.float32)
    spore_ring = np.exp(-((f1_s - 0.24) / 0.065) ** 2) * spore_sel
    spore_cap = np.power(np.clip(1.0 - (f1_s / 0.20) ** 1.8, 0.0, 1.0), 0.65) * spore_sel * 0.45

    # Wet volcanic obsidian pebbles & spongy mossy loam humps
    moss_tuft = periodic_fbm((S, S), 28, 28, 4, rng, persistence=0.56, ridged=True)
    pf1, _, pcid1 = periodic_voronoi((S, S), 92, 92, rng, jitter=0.90)
    pebbles = np.power(np.clip(1.0 - (pf1 / 0.28) ** 1.65, 0.0, 1.0), 0.6) * (pcid1 > 0.62).astype(np.float32)

    mid_b = periodic_fft_noise((S, S), beta=1.75, rng=rng, min_freq=18.0, max_freq=220.0)
    fine_g = periodic_fft_noise((S, S), beta=0.95, rng=rng, min_freq=160.0, max_freq=940.0)

    h_moss = (
        macro_u * 0.16
        + (moss_tuft - 0.45) * 0.42
        + moss_veins * 0.34
        + spore_ring * 0.46
        + spore_cap * 0.38
        + pebbles * 0.36
        - (1.0 - smoothstep(0.008, 0.036, edge_s)) * 0.22
        + mid_b * 0.080
        + fine_g * 0.034
    ).astype(np.float32)

    # Medium-dark readable wet blue-slate volcanic soil + luminous teal & indigo moss veins (NOT pitch black!)
    c_soil_dk = np.array([48.0, 62.0, 82.0], dtype=np.float32) / 255.0
    c_soil_lt = np.array([72.0, 90.0, 114.0], dtype=np.float32) / 255.0
    c_peb_obs = np.array([58.0, 68.0, 92.0], dtype=np.float32) / 255.0
    c_moss_ind = np.array([74.0, 108.0, 166.0], dtype=np.float32) / 255.0
    c_bio_teal = np.array([52.0, 184.0, 206.0], dtype=np.float32) / 255.0
    c_spore_hi = np.array([98.0, 214.0, 232.0], dtype=np.float32) / 255.0

    t_var = np.clip(periodic_fft_noise((S, S), beta=2.0, rng=rng, min_freq=2.0, max_freq=28.0) * 0.25 + 0.5, 0.0, 1.0)
    alb = c_soil_dk[None, None, :] * (1.0 - t_var[:, :, None] * 0.62) + c_soil_lt[None, None, :] * (t_var[:, :, None] * 0.62)
    alb *= (0.90 + 0.20 * cid_v)[:, :, None]

    # Velvety indigo moss patches
    ind_m = smoothstep(0.35, 0.80, moss_tuft)
    alb = alb * (1.0 - ind_m[:, :, None] * 0.44) + c_moss_ind[None, None, :] * (ind_m[:, :, None] * 0.44)

    # Wet obsidian pebbles
    pm = smoothstep(0.14, 0.46, pebbles)
    alb = alb * (1.0 - pm[:, :, None] * 0.72) + c_peb_obs[None, None, :] * (pm[:, :, None] * 0.72)

    # Subtle luminous teal/indigo moss veins & bioluminescent spore rings (refined blend for clean mid-range tiling)
    alb = alb * (1.0 - moss_veins[:, :, None] * 0.54) + c_bio_teal[None, None, :] * (moss_veins[:, :, None] * 0.54)
    alb = alb * (1.0 - spore_ring[:, :, None] * 0.58) + c_spore_hi[None, None, :] * (spore_ring[:, :, None] * 0.58)

    h_blur = gaussian_blur_fft(h_moss, 6.5, periodic=True)
    ao = np.clip(1.0 + (h_moss - h_blur) * 0.30, 0.70, 1.16)
    alb = np.clip(alb * ao[:, :, None] * np.clip(1.0 + mid_b * 0.045 + fine_g * 0.055, 0.80, 1.20)[:, :, None], 0.04, 0.95)

    # Roughness: slick wet obsidian soil/pebbles (0.34..0.52) vs velvety alien moss & spore filaments (0.72..0.88)
    rgh = (
        0.54
        + ind_m * 0.24
        + moss_veins * 0.14
        - pm * 0.18
        - smoothstep(0.60, 0.92, 1.0 - t_var) * 0.12
        + fine_g * 0.016
    )
    rgh = np.clip(rgh, 0.32, 0.88)
    save_pbr_pack("umbara_moss", alb, h_moss, rgh, nrm_strength=3.3)


def build_umbara_obsidian_pbr(rng: np.random.Generator) -> None:
    print("[UMBARA 4/4] Generating 2048x2048 seamless umbara_obsidian PBR pack...")
    S = PBR_SIZE
    u = np.arange(S, dtype=np.float32) / float(S)
    U, V = np.meshgrid(u, u)

    sw_b = periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=2.0, max_freq=10.0) * 0.012
    sw_m = periodic_fft_noise((S, S), beta=1.6, rng=rng, min_freq=12.0, max_freq=60.0) * 0.004
    V_bed = np.mod(V + sw_b + sw_m, 1.0)

    col_n = 1024
    t_c = np.arange(col_n, dtype=np.float32) / float(col_n)
    st_1d = np.zeros(col_n, dtype=np.float32)
    for freq, amp in [(7, 0.24), (15, 0.24), (23, 0.20), (37, 0.16), (55, 0.12)]:
        st_1d += amp * np.sin(2.0 * math.pi * freq * t_c + float(rng.uniform(0.0, 2.0 * math.pi)))
    st_1d = (st_1d - st_1d.min()) / max(1e-6, st_1d.max() - st_1d.min())
    idx_f = V_bed * float(col_n)
    i0 = np.floor(idx_f).astype(np.int32) % col_n
    i1 = (i0 + 1) % col_n
    fr = idx_f - np.floor(idx_f)
    strata_h = (st_1d[i0] * (1.0 - fr) + st_1d[i1] * fr).astype(np.float32)

    jw_x = periodic_fft_noise((S, S), beta=1.55, rng=rng, min_freq=16.0, max_freq=200.0) * 0.056
    jw_y = periodic_fft_noise((S, S), beta=1.55, rng=rng, min_freq=16.0, max_freq=200.0) * 0.048
    _, edge1, cid1 = periodic_voronoi((S, S), 14, 28, rng, jitter=0.66, warp_x=jw_x, warp_y=jw_y)
    _, edge2, cid2 = periodic_voronoi((S, S), 32, 56, rng, jitter=0.74, warp_x=jw_x * 1.2, warp_y=jw_y * 1.2)

    slab_r = (cid1 - 0.5) * 0.66 * smoothstep(0.0, 0.14, edge1) + (cid2 - 0.5) * 0.30 * smoothstep(0.0, 0.12, edge2)
    c_gate = smoothstep(0.36, 0.80, periodic_fbm((S, S), 9, 9, 3, rng))
    cracks = np.clip(
        np.maximum((1.0 - smoothstep(0.004, 0.026, edge1)) * c_gate, (1.0 - smoothstep(0.003, 0.020, edge2)) * 0.68),
        0.0,
        1.0,
    )

    crag_m = periodic_fbm((S, S), 22, 26, 5, rng, persistence=0.58, ridged=True)
    rock_r = periodic_fft_noise((S, S), beta=1.35, rng=rng, min_freq=34.0, max_freq=520.0)
    fine_g = periodic_fft_noise((S, S), beta=0.88, rng=rng, min_freq=180.0, max_freq=960.0)

    # Embedded cyan crystal seams along selected horizontal bedding fissures
    cryst_gate = smoothstep(0.50, 0.86, periodic_fbm((S, S), 10, 14, 3, rng))
    cryst_seam = smoothstep(0.84, 0.96, strata_h) * cryst_gate * (1.0 - cracks * 0.5)

    h_ob = (
        strata_h * 0.72
        + slab_r * 0.78
        - cracks * 0.80
        + cryst_seam * 0.24
        + (crag_m - 0.45) * 0.32
        + rock_r * 0.082
        + fine_g * 0.036
    ).astype(np.float32)

    # Wet layered dark indigo-slate alien cliff strata + subtle cyan crystal seams
    c_crev = np.array([28.0, 34.0, 52.0], dtype=np.float32) / 255.0
    c_ind_dk = np.array([54.0, 62.0, 86.0], dtype=np.float32) / 255.0
    c_ind_mid = np.array([76.0, 88.0, 114.0], dtype=np.float32) / 255.0
    c_ind_lt = np.array([102.0, 116.0, 142.0], dtype=np.float32) / 255.0
    c_crystal = np.array([88.0, 212.0, 236.0], dtype=np.float32) / 255.0

    bv = np.clip(strata_h * 0.54 + cid1 * 0.26 + crag_m * 0.20, 0.0, 1.0)
    t1 = smoothstep(0.14, 0.54, bv)[:, :, None]
    t2 = smoothstep(0.58, 0.90, bv)[:, :, None]
    alb = c_ind_dk[None, None, :] * (1.0 - t1) + c_ind_mid[None, None, :] * t1
    alb = alb * (1.0 - t2) + c_ind_lt[None, None, :] * t2
    alb *= (0.89 + 0.22 * cid2)[:, :, None]

    # Damp vertical rainwater streaks & luminous cyan crystal seams
    wet_str = smoothstep(0.50, 1.55, periodic_fft_noise((S, S), beta=1.5, rng=rng, min_freq=14.0, max_freq=220.0, aniso_x=2.4, aniso_y=0.28))
    alb *= (1.0 - wet_str[:, :, None] * 0.18)
    alb = alb * (1.0 - cryst_seam[:, :, None] * 0.74) + c_crystal[None, None, :] * (cryst_seam[:, :, None] * 0.74)
    alb = alb * (1.0 - cracks[:, :, None] * 0.82) + c_crev[None, None, :] * (cracks[:, :, None] * 0.82)

    h_bm = gaussian_blur_fft(h_ob, 12.0, periodic=True)
    h_bs = gaussian_blur_fft(h_ob, 3.0, periodic=True)
    ao = np.clip(1.0 + (h_ob - h_bm) * 0.28 + (h_ob - h_bs) * 0.32, 0.54, 1.18)
    alb = np.clip(alb * ao[:, :, None] * np.clip(1.0 + rock_r * 0.056 + fine_g * 0.048, 0.78, 1.22)[:, :, None], 0.04, 0.96)

    # Roughness: wet slick obsidian faces & glossy crystal seams (0.32..0.52) vs rough fractured joints (0.78..0.92)
    rgh = (
        0.64
        - wet_str * 0.18
        - cryst_seam * 0.26
        - smoothstep(0.50, 0.92, crag_m) * 0.08
        + cracks * 0.26
        + fine_g * 0.015
    )
    rgh = np.clip(rgh, 0.32, 0.92)
    save_pbr_pack("umbara_obsidian", alb, h_ob, rgh, nrm_strength=3.3)


# ===========================================================================
# Verification & Crisp 4x2 Diagnostic Contact Sheet
# ===========================================================================
HYPSO_PALETTES: Dict[str, Tuple[np.ndarray, np.ndarray]] = {
    "mustafar": (
        np.array([0.0, 0.045, 0.055, 0.14, 0.38, 0.70, 1.0], dtype=np.float32),
        np.array([
            [255, 115, 22],   # Submerged molten magma channel (< -135.4 m)
            [215, 72, 16],    # Magma shoreline
            [58, 46, 44],     # Low volcanic ash bank
            [86, 72, 68],     # Basalt terraces
            [128, 102, 92],   # Mid caldera ridges
            [176, 134, 112],  # High volcanic peaks
            [232, 198, 176],  # Caldera summits
        ], dtype=np.float32),
    ),
    "starkiller": (
        np.array([0.0, 0.08, 0.22, 0.42, 0.68, 0.86, 1.0], dtype=np.float32),
        np.array([
            [52, 74, 106],    # Deep Oscillator Trench floor
            [86, 116, 152],   # Trench rim
            [138, 172, 204],  # Forest snow plateau
            [174, 200, 226],  # Lower alpine slopes
            [208, 226, 242],  # High glacier flanks
            [234, 244, 252],  # Alpine aretes
            [250, 253, 255],  # Dolomites summits
        ], dtype=np.float32),
    ),
    "mandalore": (
        np.array([0.0, 0.06, 0.14, 0.36, 0.64, 0.85, 1.0], dtype=np.float32),
        np.array([
            [176, 82, 32],    # Deep bomb crater floors
            [82, 92, 80],     # Flat Sundari glassed basin (-132 m)
            [106, 112, 94],   # Cratered trinitite plains
            [132, 116, 94],   # Lower mesa escarpments
            [164, 134, 104],  # Upper shattered mesas
            [204, 166, 130],  # Caldera rims
            [238, 208, 176],  # High summits
        ], dtype=np.float32),
    ),
    "umbara": (
        np.array([0.0, 0.08, 0.16, 0.34, 0.62, 0.84, 1.0], dtype=np.float32),
        np.array([
            [36, 156, 182],   # Deep sunken bioluminescent craters
            [56, 86, 128],    # Combat corridor valley floor (-115 m)
            [84, 106, 152],   # Airbase plateau (-88 m)
            [108, 122, 168],  # Lower alien terraces
            [138, 146, 194],  # Mid terraced mesas
            [176, 184, 224],  # High ridges
            [218, 226, 246],  # Summits
        ], dtype=np.float32),
    ),
}

LANDMARK_CHECKS: Dict[str, List[Tuple[str, float, float]]] = {
    "mustafar": [
        ("Klegger Mine", -180.0, -680.0),
        ("Lava River E", 160.0, -660.0),
        ("Lava Fork W", -520.0, -760.0),
        ("Fortress Vader", 460.0, -2100.0),
        ("South River", 55.0, 420.0),
    ],
    "starkiller": [
        ("Oscillator Pad", 0.0, -640.0),
        ("Osc. Edge +270", 270.0, -640.0),
        ("Trench South", 0.0, 0.0),
        ("Collector Pit", 0.0, -1520.0),
        ("Pine Plat W", -520.0, -640.0),
        ("Pine Plat E", 520.0, -640.0),
    ],
    "mandalore": [
        ("Sundari Ctr", 0.0, -1850.0),
        ("Sundari S Rim", 0.0, -20.0),
        ("Sundari E Rim", 1830.0, -1850.0),
        ("Approach Ctr", 0.0, 420.0),
        ("Crater SW", -420.0, 420.0),
    ],
    "umbara": [
        ("Airbase Pad", 0.0, -950.0),
        ("Approach S", 0.0, 500.0),
        ("Corridor Mid", 0.0, -150.0),
        ("West Ridge", -1100.0, -600.0),
        ("East Ridge", 1100.0, -600.0),
    ],
}


def verify_planet(spec: PlanetSpec) -> Dict[str, object]:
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

    samples: List[Tuple[str, float, float, float]] = []
    for lbl, wx, wz in LANDMARK_CHECKS[spec.pid]:
        y = sample_height_exact(spec, h_grid_01, wx, wz)
        samples.append((lbl, wx, wz, y))

    det_stats = compute_color_stats(TERRAIN_DIR / f"{spec.detail_prefix}.jpg")
    clf_stats = compute_color_stats(TERRAIN_DIR / f"{spec.cliff_prefix}.jpg")

    seamless_ratios: Dict[str, float] = {}
    pbr_meta: Dict[str, Dict[str, object]] = {}
    for pref in (spec.detail_prefix, spec.cliff_prefix):
        for suf in ("", "_n", "_r"):
            p = TERRAIN_DIR / f"{pref}{suf}.jpg"
            im = Image.open(p)
            assert im.size == (PBR_SIZE, PBR_SIZE), f"Bad PBR size: {p} {im.size}"
            arr = np.array(im)
            seamless_ratios[f"{pref}{suf}.jpg"] = check_seamless(arr)
        r_arr = np.array(Image.open(TERRAIN_DIR / f"{pref}_r.jpg"), dtype=np.float32)[:, :, 0] / 255.0
        n_arr = np.array(Image.open(TERRAIN_DIR / f"{pref}_n.jpg"), dtype=np.float32) / 255.0
        pbr_meta[pref] = {
            "rgh_min": float(r_arr.min()),
            "rgh_mean": float(r_arr.mean()),
            "rgh_max": float(r_arr.max()),
            "nrm_mean": tuple(float(x) for x in n_arr.mean(axis=(0, 1))),
            "nrm_std_rg": tuple(float(x) for x in n_arr[:, :, :2].std(axis=(0, 1))),
        }

    return {
        "spec": spec,
        "dem_rgba": dem_rgba,
        "h_grid_m": h_grid_m,
        "cav_grid": cav_grid,
        "macro_u8": macro_u8,
        "samples": samples,
        "det_stats": det_stats,
        "clf_stats": clf_stats,
        "seamless": seamless_ratios,
        "pbr_meta": pbr_meta,
    }


def render_pbr_swatch(prefix: str, stats: Dict[str, Tuple[float, float, float]], meta: Dict[str, object], size: int = 640) -> Image.Image:
    half = size // 2
    q = half // 2
    alb_im = Image.open(TERRAIN_DIR / f"{prefix}.jpg")
    nrm_im = Image.open(TERRAIN_DIR / f"{prefix}_n.jpg")
    rgh_im = Image.open(TERRAIN_DIR / f"{prefix}_r.jpg")

    panel = Image.new("RGB", (size, size), (18, 16, 16))

    # TL: 2x2 seamless albedo tile
    tile = alb_im.resize((q, q), Image.Resampling.LANCZOS)
    for ty in (0, q):
        for tx in (0, q):
            panel.paste(tile, (tx, ty))

    # TR: 1:1 native crop wrapped directly across seam 0/2048
    alb_np = np.array(alb_im)
    rolled = np.roll(np.roll(alb_np, half // 2, axis=0), half // 2, axis=1)
    panel.paste(Image.fromarray(rolled[:half, :half], mode="RGB"), (half, 0))

    # BL: 1:1 OpenGL normal map crop
    nrm_np = np.array(nrm_im)
    panel.paste(Image.fromarray(nrm_np[:half, :half], mode="RGB"), (0, half))

    # BR: Roughness map
    panel.paste(rgh_im.resize((half, half), Image.Resampling.LANCZOS), (half, half))

    d = ImageDraw.Draw(panel)
    # Green wrap-seam ticks on 2x2 tile
    d.line([(q, 0), (q, 14)], fill=(0, 255, 160), width=2)
    d.line([(q, half - 14), (q, half)], fill=(0, 255, 160), width=2)
    d.line([(0, q), (14, q)], fill=(0, 255, 160), width=2)
    d.line([(half - 14, q), (half, q)], fill=(0, 255, 160), width=2)
    # Quadrant dividers
    d.line([(half, 0), (half, size)], fill=(230, 210, 150), width=2)
    d.line([(0, half), (size, half)], fill=(230, 210, 150), width=2)

    rgb255 = tuple(int(round(x)) for x in stats["rgb255_mean"])
    d.rectangle([4, 4, half - 4, 44], fill=(12, 12, 14))
    d.text((8, 7), f"{prefix} (2x2 tile)", fill=(255, 232, 175))
    d.text((8, 23), f"RGB={rgb255}", fill=(215, 225, 235))

    d.rectangle([half + 4, 4, size - 4, 24], fill=(12, 12, 14))
    d.text((half + 8, 7), "1:1 Wrapped Seam (0/2048)", fill=(255, 232, 175))

    d.rectangle([4, half + 4, half - 4, half + 24], fill=(12, 12, 14))
    d.text((8, half + 7), "OpenGL Normal (1:1)", fill=(175, 220, 255))

    d.rectangle([half + 4, half + 4, size - 4, half + 24], fill=(12, 12, 14))
    d.text(
        (half + 8, half + 7),
        f"Rgh [{meta['rgh_min']:.2f}..{meta['rgh_mean']:.2f}..{meta['rgh_max']:.2f}]",
        fill=(255, 232, 175),
    )
    return panel


def render_4x2_contact_sheet(results: List[Dict[str, object]]) -> None:
    """
    Renders a crisp 2560x2560 4-row x 2-major-column diagnostic contact sheet:
      Rows (4): Mustafar, Starkiller Base, Mandalore, Umbara
      Col 1 (1280x640): [Shaded Relief DEM + Cavity Inset + Landmarks] | [Macro Satellite Albedo + Center Zoom]
      Col 2 (1280x640): [Detail PBR Swatch (2x2/Seam/Nrm/Rgh)]         | [Cliff PBR Swatch (2x2/Seam/Nrm/Rgh)]
    """
    print("[Verify] Rendering 4x2 diagnostic contact sheet (2560x2560)...")
    tile = 640
    sheet = Image.new("RGB", (tile * 4, tile * len(results)), (12, 12, 14))

    for row_i, res in enumerate(results):
        spec: PlanetSpec = res["spec"]  # type: ignore[assignment]
        h_m: np.ndarray = res["h_grid_m"]  # type: ignore[assignment]
        cav: np.ndarray = res["cav_grid"]  # type: ignore[assignment]
        macro_u8: np.ndarray = res["macro_u8"]  # type: ignore[assignment]
        samples: List[Tuple[str, float, float, float]] = res["samples"]  # type: ignore[assignment]
        det_stats: Dict[str, Tuple[float, float, float]] = res["det_stats"]  # type: ignore[assignment]
        clf_stats: Dict[str, Tuple[float, float, float]] = res["clf_stats"]  # type: ignore[assignment]
        pbr_meta: Dict[str, Dict[str, object]] = res["pbr_meta"]  # type: ignore[assignment]

        y0 = row_i * tile

        # --- Sub-panel 0: Shaded Relief DEM + Cavity Inset + Landmarks ---
        cell_m = spec.world_size / float(DEM_SIZE - 1)
        gy, gx = np.gradient(h_m, cell_m)
        inv_l = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
        hill = np.clip((-gx * inv_l) * (-0.56) + inv_l * 0.58 + (-gy * inv_l) * (-0.56), 0.16, 1.0)

        t = np.clip((h_m - spec.h_min) / spec.h_span, 0.0, 1.0)
        stops, cols = HYPSO_PALETTES[spec.pid]
        hyp = np.empty((DEM_SIZE, DEM_SIZE, 3), dtype=np.float32)
        for ch in range(3):
            hyp[:, :, ch] = np.interp(t, stops, cols[:, ch])
        dem_vis = np.clip(hyp * (0.34 + 0.84 * hill[:, :, None]), 0, 255).astype(np.uint8)
        dem_im = Image.fromarray(dem_vis, mode="RGB").resize((tile, tile), Image.Resampling.LANCZOS)

        cav_u8 = np.clip(np.round(cav * 255.0), 0, 255).astype(np.uint8)
        cav_inset = Image.fromarray(np.stack([cav_u8, cav_u8, cav_u8], axis=-1), mode="RGB").resize((136, 136), Image.Resampling.BILINEAR)
        dem_im.paste(cav_inset, (tile - 144, tile - 144))

        d0 = ImageDraw.Draw(dem_im)
        d0.rectangle([tile - 146, tile - 146, tile - 6, tile - 6], outline=(255, 225, 145), width=2)
        d0.text((tile - 140, tile - 142), "Cavity AO", fill=(255, 230, 145))

        def w2p(wx: float, wz: float, sz: int = tile) -> Tuple[int, int]:
            px = int(round(((wx - spec.origin_x) / spec.world_size) * (sz - 1)))
            pz = int(round(((wz - spec.origin_z) / spec.world_size) * (sz - 1)))
            return px, pz

        if spec.pid == "mandalore":
            p_c = w2p(0.0, -1850.0)
            rad_px = int(round((1900.0 / spec.world_size) * (tile - 1)))
            d0.ellipse([p_c[0] - rad_px, p_c[1] - rad_px, p_c[0] + rad_px, p_c[1] + rad_px], outline=(255, 190, 80), width=2)
        elif spec.pid == "starkiller":
            p_a = w2p(-290.0, -920.0)
            p_b = w2p(290.0, -380.0)
            d0.rectangle([p_a[0], p_a[1], p_b[0], p_b[1]], outline=(110, 235, 255), width=2)

        for lbl, wx, wz, elev in samples[:4]:
            px, pz = w2p(wx, wz)
            d0.ellipse([px - 3, pz - 3, px + 3, pz + 3], outline=(0, 255, 140), width=2)
            d0.text((min(px + 6, tile - 160), max(54, min(pz - 6, tile - 160))), f"{lbl}: {elev:+.1f}m", fill=(215, 255, 220))

        d0.rectangle([4, 4, tile - 4, 44], fill=(12, 12, 14))
        d0.text((10, 7), f"{spec.title} 20km DEM | CTR=({spec.center_x:.0f},{spec.center_z:.0f})", fill=(255, 230, 170))
        d0.text((10, 24), f"Range [{spec.h_min:.0f},{spec.h_max:.0f}] | Actual [{h_m.min():+.1f}m..{h_m.max():+.1f}m]", fill=(215, 225, 235))
        sheet.paste(dem_im, (0, y0))

        # --- Sub-panel 1: Macro Satellite Albedo + 4.8 km Center Zoom Inset ---
        mac_im = Image.fromarray(macro_u8, mode="RGB").resize((tile, tile), Image.Resampling.LANCZOS)
        # Zoom around gameplay landmark center
        z_wx, z_wz = spec.center_x, spec.center_z
        if spec.pid == "mandalore":
            z_wz = -1400.0
        cx_2k, cz_2k = w2p(z_wx, z_wz, MACRO_SIZE)
        half_c = 256
        cy0 = max(0, min(MACRO_SIZE - 2 * half_c, cz_2k - half_c))
        cx0 = max(0, min(MACRO_SIZE - 2 * half_c, cx_2k - half_c))
        crop = Image.fromarray(macro_u8[cy0 : cy0 + 2 * half_c, cx0 : cx0 + 2 * half_c], mode="RGB").resize((224, 224), Image.Resampling.LANCZOS)
        mac_im.paste(crop, (tile - 232, tile - 232))
        d1 = ImageDraw.Draw(mac_im)
        d1.rectangle([tile - 234, tile - 234, tile - 6, tile - 6], outline=(255, 225, 145), width=2)
        d1.rectangle([tile - 232, tile - 232, tile - 48, tile - 214], fill=(12, 12, 14))
        d1.text((tile - 228, tile - 230), "5km Gameplay Center Zoom", fill=(255, 230, 155))
        d1.rectangle([4, 4, tile - 4, 44], fill=(12, 12, 14))
        d1.text((10, 7), f"{spec.title} MACRO SATELLITE ALBEDO (2048)", fill=(255, 230, 170))
        m_rgb = tuple(int(round(x)) for x in macro_u8.mean(axis=(0, 1)))
        d1.text((10, 24), f"Full mean RGB={m_rgb}", fill=(215, 225, 235))
        sheet.paste(mac_im, (tile, y0))

        # --- Sub-panel 2: Detail PBR Swatch ---
        det_sw = render_pbr_swatch(spec.detail_prefix, det_stats, pbr_meta[spec.detail_prefix], size=tile)
        sheet.paste(det_sw, (tile * 2, y0))

        # --- Sub-panel 3: Cliff PBR Swatch ---
        clf_sw = render_pbr_swatch(spec.cliff_prefix, clf_stats, pbr_meta[spec.cliff_prefix], size=tile)
        sheet.paste(clf_sw, (tile * 3, y0))

    # Crisp 4x2 major grid borders
    da = ImageDraw.Draw(sheet)
    da.line([(tile * 2, 0), (tile * 2, sheet.height)], fill=(255, 240, 190), width=4)
    da.line([(tile, 0), (tile, sheet.height)], fill=(120, 115, 105), width=2)
    da.line([(tile * 3, 0), (tile * 3, sheet.height)], fill=(120, 115, 105), width=2)
    for r in range(1, len(results)):
        da.line([(0, r * tile), (sheet.width, r * tile)], fill=(255, 240, 190), width=4)

    DIAG_SHEET_PATH.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(DIAG_SHEET_PATH, format="PNG")
    print(f"    Saved 4x2 contact sheet: {DIAG_SHEET_PATH} ({sheet.size[0]}x{sheet.size[1]})")


def generate_planet(pid: str) -> None:
    spec = PLANET_SPECS[pid]
    rng = np.random.default_rng(spec.seed)
    t0 = time.perf_counter()

    if pid == "mustafar":
        h_m, cav, dr, extra = build_mustafar_dem(spec, rng)
        build_mustafar_macro_albedo(spec, h_m, cav, dr, extra, rng)
        build_mustafar_ash_pbr(rng)
        build_mustafar_basalt_pbr(rng)
    elif pid == "starkiller":
        h_m, cav, dr, extra = build_starkiller_dem(spec, rng)
        build_starkiller_macro_albedo(spec, h_m, cav, dr, extra, rng)
        build_starkiller_snow_pbr(rng)
        build_starkiller_cliff_pbr(rng)
    elif pid == "mandalore":
        h_m, cav, dr, extra = build_mandalore_dem(spec, rng)
        build_mandalore_macro_albedo(spec, h_m, cav, dr, extra, rng)
        build_mandalore_glass_pbr(rng)
        build_mandalore_basalt_pbr(rng)
    elif pid == "umbara":
        h_m, cav, dr, extra = build_umbara_dem(spec, rng)
        build_umbara_macro_albedo(spec, h_m, cav, dr, extra, rng)
        build_umbara_moss_pbr(rng)
        build_umbara_obsidian_pbr(rng)
    else:
        raise ValueError(f"Unknown planet id: {pid}")

    print(f"==> Finished {spec.title} in {time.perf_counter() - t0:.2f}s\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Wave 1 20 km DEM & Photogrammetry PBR terrains.")
    parser.add_argument(
        "--planets",
        nargs="*",
        default=["mustafar", "starkiller", "mandalore", "umbara"],
        choices=["mustafar", "starkiller", "mandalore", "umbara"],
        help="Planets to generate (contact sheet always verifies all 4 if present).",
    )
    parser.add_argument("--sheet-only", action="store_true", help="Skip generation and rebuild verification + contact sheet.")
    args = parser.parse_args()

    t_start = time.perf_counter()
    if not args.sheet_only:
        for pid in args.planets:
            generate_planet(pid)

    print("==================== WAVE 1 VERIFICATION REPORT ====================")
    all_results: List[Dict[str, object]] = []
    for pid in ["mustafar", "starkiller", "mandalore", "umbara"]:
        dem_p = DEM_DIR / f"{pid}_dem_h16.png"
        if not dem_p.exists():
            continue
        res = verify_planet(PLANET_SPECS[pid])
        all_results.append(res)
        spec: PlanetSpec = res["spec"]  # type: ignore[assignment]
        h_m: np.ndarray = res["h_grid_m"]  # type: ignore[assignment]
        cav: np.ndarray = res["cav_grid"]  # type: ignore[assignment]
        print(
            f"\n[{spec.title}] WORLD_SIZE={spec.world_size:.0f} CENTER=({spec.center_x:.1f}, {spec.center_z:.1f}) "
            f"H_MIN={spec.h_min:.1f} H_MAX={spec.h_max:.1f}"
        )
        print(f"  DEM range: min={h_m.min():+.2f} m, max={h_m.max():+.2f} m, mean={h_m.mean():+.2f} m")
        print(f"  Cavity AO pct [1,25,50,75,99]: {np.round(np.percentile(cav, [1, 25, 50, 75, 99]), 3)}")
        print("  Landmark samples (exact RealWorldTerrain.sample_height):")
        for lbl, wx, wz, y in res["samples"]:  # type: ignore[union-attr]
            print(f"    {lbl:18s} ({wx:+7.1f}, {wz:+7.1f}) -> y = {y:+.2f} m")

        # Extra flatness audits for critical pads
        if pid == "mandalore":
            WX, WZ = make_dem_grid(spec)
            r_sun = np.sqrt(WX * WX + (WZ + 1850.0) ** 2)
            in_1850 = h_m[r_sun <= 1850.0]
            in_1940 = h_m[r_sun <= 1940.0]
            print(f"  Sundari Dome Audit (r<=1850m): min={in_1850.min():+.2f}m, max={in_1850.max():+.2f}m")
            print(f"  Sundari Dome Audit (r<=1940m): min={in_1940.min():+.2f}m, max={in_1940.max():+.2f}m")
        elif pid == "starkiller":
            WX, WZ = make_dem_grid(spec)
            osc_m = (np.abs(WX) <= 285.0) & (WZ >= -915.0) & (WZ <= -385.0)
            ov = h_m[osc_m]
            print(f"  Oscillator Pad Audit (|x|<=285, z in [-915..-385]): min={ov.min():+.2f}m, max={ov.max():+.2f}m")
            # Cool arctic color check (zero pink/magenta: R > G or R > B?)
            for fn in [DEM_DIR / "starkiller_macro_albedo.jpg", TERRAIN_DIR / "starkiller_snow.jpg", TERRAIN_DIR / "starkiller_cliff.jpg"]:
                a = np.array(Image.open(fn), dtype=np.int16)
                pink_px = int(np.sum((a[:, :, 0] - a[:, :, 1]) > 6))
                print(f"  Arctic Cool Check [{fn.name}]: max(R-G)={int((a[:,:,0]-a[:,:,1]).max())}, px(R-G>6)={pink_px}")
        elif pid == "mustafar":
            WX, WZ = make_dem_grid(spec)
            r_mine = np.sqrt((WX + 180.0) ** 2 + (WZ + 680.0) ** 2)
            r_vader = np.sqrt((WX - 460.0) ** 2 + (WZ + 2100.0) ** 2)
            mv = h_m[r_mine <= 145.0]
            vv = h_m[r_vader <= 145.0]
            print(f"  Klegger Peninsula Audit (r<=145m): min={mv.min():+.2f}m, max={mv.max():+.2f}m")
            print(f"  Fortress Vader Audit    (r<=145m): min={vv.min():+.2f}m, max={vv.max():+.2f}m")
        elif pid == "umbara":
            WX, WZ = make_dem_grid(spec)
            r_ab = np.sqrt((WX / 1.08) ** 2 + ((WZ + 950.0) / 0.96) ** 2)
            av = h_m[r_ab <= 205.0]
            print(f"  Umbara Airbase Audit    (r<=205m): min={av.min():+.2f}m, max={av.max():+.2f}m")

        for label, st, pref in [
            ("detail", res["det_stats"], spec.detail_prefix),
            ("cliff", res["clf_stats"], spec.cliff_prefix),
        ]:
            sm = st["srgb_mean"]  # type: ignore[index]
            lm = st["lin_mean"]  # type: ignore[index]
            pm = res["pbr_meta"][pref]  # type: ignore[index]
            print(
                f"  {pref:18s} ({label}): sRGB=Color({sm[0]:.4f}, {sm[1]:.4f}, {sm[2]:.4f}) "
                f"Lin=Color({lm[0]:.4f}, {lm[1]:.4f}, {lm[2]:.4f}) "
                f"Rgh=[{pm['rgh_min']:.3f}..{pm['rgh_mean']:.3f}..{pm['rgh_max']:.3f}] "
                f"NrmStd={tuple(round(x, 4) for x in pm['nrm_std_rg'])}"
            )
        max_sr = max(res["seamless"].values())  # type: ignore[union-attr]
        print(f"  Max seamless edge/interior ratio across 6 PBR maps: {max_sr:.3f}")

    if all_results:
        render_4x2_contact_sheet(all_results)

    print(f"\nAll done in {time.perf_counter() - t_start:.2f}s!")


if __name__ == "__main__":
    main()
