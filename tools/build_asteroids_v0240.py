#!/usr/bin/env python3
"""
Omega Squadrons v0.24.0 - Film-Reference AAA Asteroid Field & Canyon Assets
===========================================================================
Builds 6 Film-Reference AAA glTF 2.0 (.glb) space asteroid assets in Blender 5.3
into assets/env/ plus a high-resolution 6x3 (18-view) studio verification contact
sheet at scratch/v0240_asteroids_sheet.png:

  1. assets/env/hoth_exogorth_cavern_asteroid.glb  (~28-36k tris)
     - Episode V Hoth Asteroid Field colossal carbonaceous-chondrite titan
     - Deep sculpted giant entry crater & wide fly-through canyon tunnel
       (unobstructed flight bore >= 36% of asteroid diameter along glTF Z)
     - Sculpted Exogorth (Space Slug) emerging from rocky cavern mouth lip recess
       with ribbed armored neck folds, gaping gnarled armored jaws, curved
       glistening fangs, fleshy inner palate/gullet, and eerie glowing amber eyes
     - Cold blue-slate / charcoal iron-chondrite PBR + icy crevice frost + subtle
       deep-cavern bioluminescent moisture veins

  2. assets/env/asteroid_aaa_arch_canyon.glb       (~16-22k tris)
     - Free-floating monumental twin-pillar fractured asteroid stone bridge / cleft
       canyon arch for high-G Millennium Falcon slalom weaves (aperture >= 42% width)
     - Cold iron-chondrite + icy rim frost PBR matching Hoth Asteroid Field

  3. assets/env/asteroid_shatter_chunk.glb         (~650 tris)
     - Crisp jagged fractured chondrite chunk with exposed glowing-warm / metallic
       freshly-sheared crystalline fracture plane (1K Cycles high-to-low baked PBR)

  4. assets/env/asteroid_gravel_cluster.glb        (~900 tris)
     - Single-material sharp multi-rock boulder & crystalline ice-gravel cluster
       (9 angular cleaved shards) engineered for 2,500-instance MultiMesh fields

  5. assets/env/geonosis_ring_tunnel_asteroid.glb  (~26-32k tris)
     - Episode II Geonosis Asteroid Ring iconic elongated hollow tubular canyon-tunnel
       asteroid with jagged funnel entry crater, 4 genuine perforated through-wall
       tectonic light-slits (thick sculpted rock wall bridges letting golden sunlight
       shafts slice across the interior), and clear fly-through bore >= 38% along glTF Z
     - Warm ochre-umber / terracotta chondrite + golden silicate veins PBR

  6. assets/env/geonosis_ring_spire_arch.glb       (~16-20k tris)
     - Razor-cleaved canted twin ochre/iron planetary ring monolith spires joined by
       an asymmetric fractured rock span arch (fly-through clearance >= 45% width)
     - Warm Geonosis ring chondrite + shimmering pale ice-vein PBR

Coordinate convention (Blender -> glTF 2.0 export_yup=True):
  Blender +X -> glTF +X (Right)
  Blender +Z -> glTF +Y (Up)
  Blender +Y -> glTF -Z (Forward) / Blender -Y -> glTF +Z (Front entry facing camera)
  All fly-through bores & arch openings are aligned along Blender Y (= glTF Z).

Strictly 7-bit ASCII. Requires Blender 5.3+ (bundled numpy & PIL).

Usage:
  "C:\\Program Files\\Blender Foundation\\Blender 5.3\\blender.exe" --background --python tools\\build_asteroids_v0240.py -- [--only <keys>] [--skip-render]
"""

from __future__ import annotations

import json
import math
import os
import shutil
import struct
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector
from PIL import Image, ImageDraw, ImageFile, ImageFont

ImageFile.MAXBLOCK = 8 * 1024 * 1024


# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------
REPO_ROOT = Path(r"C:\Users\roese\Documents\godot-squadrons")
ENV_DIR = REPO_ROOT / "assets" / "env"
SCRATCH_DIR = Path(
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch"
)
DEFAULT_SHEET_OUT = SCRATCH_DIR / "v0240_asteroids_sheet.png"


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    out_root = REPO_ROOT
    sheet_out = DEFAULT_SHEET_OUT
    only_keys = None
    skip_render = False
    i = 0
    while i < len(argv):
        if argv[i] == "--out-root" and i + 1 < len(argv):
            out_root = Path(argv[i + 1]).resolve()
            i += 2
        elif argv[i] == "--sheet-out" and i + 1 < len(argv):
            sheet_out = Path(argv[i + 1]).resolve()
            i += 2
        elif argv[i] == "--only" and i + 1 < len(argv):
            only_keys = set(k.strip().lower() for k in argv[i + 1].split(",") if k.strip())
            i += 2
        elif argv[i] == "--skip-render":
            skip_render = True
            i += 1
        else:
            i += 1
    return out_root, sheet_out, only_keys, skip_render


def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ===========================================================================
# 1. Pure-NumPy 2D/3D Geological Noise, Voronoi & Seamless PBR Texture Engine
# ===========================================================================

def smoothstep(edge0: float | np.ndarray, edge1: float | np.ndarray, x: np.ndarray) -> np.ndarray:
    denom = np.asarray(edge1 - edge0, dtype=np.float32)
    safe = np.where(np.abs(denom) < 1e-8, np.where(denom < 0.0, -1e-8, 1e-8), denom)
    t = np.clip((x - edge0) / safe, 0.0, 1.0)
    return (t * t * (3.0 - 2.0 * t)).astype(np.float32)


def gaussian_blur_fft_periodic(arr: np.ndarray, sigma_px: float) -> np.ndarray:
    if sigma_px <= 0.15:
        return arr.astype(np.float32, copy=True)
    h, w = arr.shape
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.rfftfreq(w)[None, :]
    kernel = np.exp(-2.0 * (math.pi * sigma_px) ** 2 * (fx * fx + fy * fy)).astype(np.float32)
    return np.fft.irfft2(np.fft.rfft2(arr.astype(np.float32)) * kernel, s=(h, w)).astype(np.float32)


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
    phase = rng.uniform(0.0, math.tau, size=rad.shape).astype(np.float32)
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
    jitter: float = 0.86,
    warp_x: Optional[np.ndarray] = None,
    warp_y: Optional[np.ndarray] = None,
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


def height_to_normal_u8(height_map: np.ndarray, strength: float = 3.8) -> np.ndarray:
    gx = (
        np.roll(height_map, -1, axis=1)
        - np.roll(height_map, 1, axis=1)
        + 0.5 * (np.roll(np.roll(height_map, -1, axis=1), -1, axis=0) - np.roll(np.roll(height_map, 1, axis=1), -1, axis=0))
        + 0.5 * (np.roll(np.roll(height_map, -1, axis=1), 1, axis=0) - np.roll(np.roll(height_map, 1, axis=1), 1, axis=0))
    ) * 0.5
    gy = (
        np.roll(height_map, -1, axis=0)
        - np.roll(height_map, 1, axis=0)
        + 0.5 * (np.roll(np.roll(height_map, -1, axis=0), -1, axis=1) - np.roll(np.roll(height_map, 1, axis=0), -1, axis=1))
        + 0.5 * (np.roll(np.roll(height_map, -1, axis=0), 1, axis=1) - np.roll(np.roll(height_map, 1, axis=0), 1, axis=1))
    ) * 0.5
    nx = -gx * strength
    ny = gy * strength
    nz = np.ones_like(height_map, dtype=np.float32)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    rgb = np.stack([nx / ln * 0.5 + 0.5, ny / ln * 0.5 + 0.5, nz / ln * 0.5 + 0.5], axis=-1)
    return np.clip(np.round(rgb * 255.0), 0, 255).astype(np.uint8)


def _save_jpg(arr_u8: np.ndarray, path: str, quality: int = 84) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(arr_u8, mode="RGB").save(path, format="JPEG", quality=quality, optimize=False)


def _value_noise_3d(pts: np.ndarray, scale: float, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    grid = rng.random((64, 64, 64), dtype=np.float32)
    u = pts * scale + rng.uniform(-100.0, 100.0, size=(1, 3)).astype(np.float32)
    i0 = np.floor(u).astype(np.int32)
    f = (u - i0).astype(np.float32)
    f = f * f * f * (f * (f * 6.0 - 15.0) + 10.0)
    x0, y0, z0 = i0[:, 0] & 63, i0[:, 1] & 63, i0[:, 2] & 63
    x1, y1, z1 = (x0 + 1) & 63, (y0 + 1) & 63, (z0 + 1) & 63
    fx, fy, fz = f[:, 0], f[:, 1], f[:, 2]

    c000 = grid[x0, y0, z0]
    c100 = grid[x1, y0, z0]
    c010 = grid[x0, y1, z0]
    c110 = grid[x1, y1, z0]
    c001 = grid[x0, y0, z1]
    c101 = grid[x1, y0, z1]
    c011 = grid[x0, y1, z1]
    c111 = grid[x1, y1, z1]

    c00 = c000 + (c100 - c000) * fx
    c10 = c010 + (c110 - c010) * fx
    c01 = c001 + (c101 - c001) * fx
    c11 = c011 + (c111 - c011) * fx
    c0 = c00 + (c10 - c00) * fy
    c1 = c01 + (c11 - c01) * fy
    return (c0 + (c1 - c0) * fz).astype(np.float32)


def fbm_3d(
    pts: np.ndarray,
    base_scale: float,
    octaves: int,
    seed: int,
    persistence: float = 0.54,
    ridged: bool = False,
) -> np.ndarray:
    out = np.zeros(pts.shape[0], dtype=np.float32)
    amp = 1.0
    amp_sum = 0.0
    sc = base_scale
    for o in range(octaves):
        n = _value_noise_3d(pts, sc, seed + o * 101)
        if ridged:
            s = n * 2.0 - 1.0
            n = 1.0 - np.sqrt(s * s + 0.008)
            n = n * n
        out += n * amp
        amp_sum += amp
        amp *= persistence
        sc *= 2.04
    return (out / max(1e-6, amp_sum)).astype(np.float32)


def voronoi_3d_points(
    pts: np.ndarray,
    n_sites: int,
    seed: int,
    scale_box: Tuple[float, float, float],
) -> Tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    pmin = pts.min(axis=0)
    pmax = pts.max(axis=0)
    span = np.maximum(1.0, pmax - pmin)
    norm_p = (pts - pmin[None, :]) / span[None, :]
    sc = np.asarray(scale_box, dtype=np.float32)
    p_s = norm_p * sc[None, :]
    sites = rng.uniform(-0.15, 1.15, size=(n_sites, 3)).astype(np.float32) * sc[None, :]

    n_v = pts.shape[0]
    f1 = np.empty(n_v, dtype=np.float32)
    f2 = np.empty(n_v, dtype=np.float32)
    chunk = 4096
    for i0 in range(0, n_v, chunk):
        i1 = min(n_v, i0 + chunk)
        diff = p_s[i0:i1, None, :] - sites[None, :, :]
        d2 = np.sum(diff * diff, axis=-1)
        part = np.partition(d2, 2, axis=-1)[:, :2]
        a = np.minimum(part[:, 0], part[:, 1])
        b = np.maximum(part[:, 0], part[:, 1])
        f1[i0:i1] = np.sqrt(np.maximum(0.0, a))
        f2[i0:i1] = np.sqrt(np.maximum(0.0, b))
    return f1, (f2 - f1)


def generate_asteroid_rock_pbr(
    tex_dir: str,
    tag: str,
    seed: int,
    variant: str,
    size: int = 2048,
    save_height: bool = False,
) -> Dict[str, str]:
    """
    Generate seamless 2K/1K film-reference asteroid PBR packs with ZERO periodic zebra
    striping (organic fractured chondrite slabs, irregular broken geological strata,
    crisp Voronoi fracture crevices, multi-scale micro-craters & mineral/ice veins):
      - variant='hoth_cold':     Episode V cold blue-slate / charcoal iron-chondrite + icy crevice frost
      - variant='hoth_biolum':   Deep wet Hoth cavern rock + subtle bioluminescent moisture veins
      - variant='geonosis_warm': Episode II Geonosis Ring warm ochre-umber terracotta + golden silicate veins
      - variant='geonosis_ice':  Episode II Geonosis Ring ochre/iron + shimmering pale ice-vein streaks
    """
    os.makedirs(tex_dir, exist_ok=True)
    rng = np.random.default_rng(seed)
    S = size

    wx = (
        periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=2.0, max_freq=18.0) * 0.28
        + periodic_fft_noise((S, S), beta=1.55, rng=rng, min_freq=16.0, max_freq=130.0) * 0.065
    )
    wy = (
        periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=2.0, max_freq=18.0) * 0.28
        + periodic_fft_noise((S, S), beta=1.55, rng=rng, min_freq=16.0, max_freq=130.0) * 0.065
    )

    _, edge1, cid1 = periodic_voronoi((S, S), 11, 11, rng, jitter=0.88, warp_x=wx, warp_y=wy)
    _, edge2, cid2 = periodic_voronoi((S, S), 28, 28, rng, jitter=0.88, warp_x=wx * 1.25, warp_y=wy * 1.25)
    f1_pit, _, cid_pit = periodic_voronoi((S, S), 22, 22, rng, jitter=0.90, warp_x=wx * 0.35, warp_y=wy * 0.35)
    f1_mic, _, cid_mic = periodic_voronoi((S, S), 60, 60, rng, jitter=0.90)

    # Multi-scale micro-craters (parabolic bowls + raised ejecta rims)
    rad_p = 0.16 + 0.15 * np.mod(cid_pit * 19.3, 1.0)
    up = f1_pit / np.maximum(0.05, rad_p)
    pit_active = (cid_pit > 0.54).astype(np.float32)
    pit_bowl = np.where(up < 0.84, -(1.0 - (up / 0.84) ** 2.2), 0.0) * pit_active
    pit_rim = np.where((up >= 0.80) & (up < 1.35), np.exp(-((up - 1.0) / 0.14) ** 2) * 0.42, 0.0) * pit_active

    rad_m = 0.20 + 0.14 * np.mod(cid_mic * 29.7, 1.0)
    um = f1_mic / np.maximum(0.05, rad_m)
    mic_active = (cid_mic > 0.60).astype(np.float32)
    mic_bowl = np.where(um < 0.85, -(1.0 - (um / 0.85) ** 2.1), 0.0) * mic_active * 0.54
    mic_rim = np.where((um >= 0.80) & (um < 1.32), np.exp(-((um - 1.0) / 0.15) ** 2) * 0.25, 0.0) * mic_active

    # Sharp jagged tectonic rock fracture crevices
    cracks_lg = 1.0 - smoothstep(0.005, 0.034, edge1)
    cracks_sm = 1.0 - smoothstep(0.004, 0.022, edge2)
    cracks = np.clip(np.maximum(cracks_lg, cracks_sm * 0.70), 0.0, 1.0)
    crack_lips = smoothstep(0.015, 0.055, edge1) * (1.0 - smoothstep(0.055, 0.14, edge1))

    slab_h = (cid1 - 0.5) * 0.58 * smoothstep(0.0, 0.14, edge1) + (cid2 - 0.5) * 0.28 * smoothstep(0.0, 0.12, edge2)

    # Organic broken geological mineral strata (NO repetitive parallel zebra stripes!)
    # Pure anisotropic FFT noise broken by Voronoi rock slabs gives authentic natural rock grain!
    strata_n = periodic_fft_noise((S, S), beta=2.15, rng=rng, min_freq=2.0, max_freq=26.0, aniso_x=0.55, aniso_y=1.65, angle_rad=0.22)
    macro_var = periodic_fft_noise((S, S), beta=2.25, rng=rng, min_freq=1.5, max_freq=12.0)
    mid_rock = periodic_fft_noise((S, S), beta=1.65, rng=rng, min_freq=16.0, max_freq=180.0)
    fine_grit = periodic_fft_noise((S, S), beta=1.15, rng=rng, min_freq=85.0, max_freq=520.0)

    # Mineral / ore / silicate veins
    vein_ang = -0.42 if "geonosis" in variant else 0.48
    vein_n = periodic_fft_noise((S, S), beta=1.85, rng=rng, min_freq=4.0, max_freq=65.0, aniso_x=2.4, aniso_y=0.45, angle_rad=vein_ang)
    vein_ridge = 1.0 - np.abs(np.tanh(vein_n * 1.15))
    vein_gate = smoothstep(0.36, 0.78, periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=2.0, max_freq=14.0) * 0.40 + 0.52)
    veins = smoothstep(0.78, 0.955, vein_ridge) * vein_gate
    fleck_n = periodic_fft_noise((S, S), beta=1.05, rng=rng, min_freq=65.0, max_freq=400.0)
    flecks = smoothstep(1.80, 2.68, fleck_n) * (0.45 + 0.55 * smoothstep(0.25, 0.82, cid1))

    h_raw = (
        slab_h * 0.76
        + strata_n * 0.22
        + macro_var * 0.14
        - cracks * 0.82
        + (pit_bowl * 0.58 + pit_rim * 0.46)
        + (mic_bowl * 0.32 + mic_rim * 0.24)
        + mid_rock * 0.12
        + fine_grit * 0.042
        + veins * 0.10
    ).astype(np.float32)

    h_bm = gaussian_blur_fft_periodic(h_raw, 10.0)
    h_bs = gaussian_blur_fft_periodic(h_raw, 2.6)
    ao_tex = np.clip(0.94 + (h_raw - h_bm) * 0.22 + (h_raw - h_bs) * 0.28 - cracks * 0.36, 0.38, 1.0)

    emi_u8 = None
    if variant == "hoth_cold":
        c_dk = np.array([40.0, 46.0, 56.0], dtype=np.float32) / 255.0
        c_mid = np.array([72.0, 82.0, 96.0], dtype=np.float32) / 255.0
        c_hi = np.array([106.0, 118.0, 134.0], dtype=np.float32) / 255.0
        c_dust = np.array([140.0, 154.0, 170.0], dtype=np.float32) / 255.0
        c_frost = np.array([188.0, 214.0, 236.0], dtype=np.float32) / 255.0
        c_iron = np.array([154.0, 162.0, 172.0], dtype=np.float32) / 255.0
        c_crev = np.array([22.0, 26.0, 34.0], dtype=np.float32) / 255.0

        bv = np.clip(cid1 * 0.44 + cid2 * 0.22 + (macro_var * 0.18 + 0.5) * 0.20 + (strata_n * 0.16 + 0.5) * 0.14, 0.0, 1.0)
        t1 = smoothstep(0.16, 0.56, bv)[:, :, None]
        t2 = smoothstep(0.54, 0.88, bv)[:, :, None]
        alb = c_dk[None, None, :] * (1.0 - t1) + c_mid[None, None, :] * t1
        alb = alb * (1.0 - t2) + c_hi[None, None, :] * t2

        pit_dk = np.clip(-pit_bowl * 0.56 - mic_bowl * 0.38, 0.0, 1.0)
        rim_lt = np.clip(pit_rim * 1.45 + mic_rim * 1.20 + crack_lips * 0.62, 0.0, 1.0)
        alb = alb * (1.0 - pit_dk[:, :, None] * 0.44) + c_crev[None, None, :] * (pit_dk[:, :, None] * 0.44)
        alb = alb * (1.0 - rim_lt[:, :, None] * 0.44) + c_dust[None, None, :] * (rim_lt[:, :, None] * 0.44)

        frost_gate = smoothstep(0.30, 0.76, periodic_fft_noise((S, S), beta=2.0, rng=rng, min_freq=3.0, max_freq=22.0) * 0.38 + 0.5)
        frost_mask = np.clip((crack_lips * 0.85 + cracks_sm * 0.55 + rim_lt * 0.48) * frost_gate, 0.0, 0.84)
        alb = alb * (1.0 - frost_mask[:, :, None] * 0.66) + c_frost[None, None, :] * (frost_mask[:, :, None] * 0.66)

        metal_mask = np.clip(np.maximum(veins * 0.90, flecks * 0.86) * (1.0 - cracks * 0.65), 0.0, 1.0)
        alb = alb * (1.0 - metal_mask[:, :, None] * 0.72) + c_iron[None, None, :] * (metal_mask[:, :, None] * 0.72)
        alb = alb * (1.0 - cracks[:, :, None] * 0.66) + c_crev[None, None, :] * (cracks[:, :, None] * 0.66)

        base_rgh = np.clip(0.86 + cracks * 0.07 + pit_dk * 0.04 - rim_lt * 0.05 + fine_grit * 0.022, 0.78, 0.95)
        rgh = base_rgh * (1.0 - frost_mask * 0.56) + 0.32 * (frost_mask * 0.56)
        rgh = np.clip(rgh * (1.0 - metal_mask) + 0.38 * metal_mask, 0.30, 0.95)
        met = np.clip(0.04 + metal_mask * 0.82, 0.03, 0.86)

    elif variant == "hoth_biolum":
        c_dk = np.array([28.0, 34.0, 44.0], dtype=np.float32) / 255.0
        c_mid = np.array([50.0, 60.0, 74.0], dtype=np.float32) / 255.0
        c_bio = np.array([76.0, 178.0, 210.0], dtype=np.float32) / 255.0
        c_crev = np.array([16.0, 20.0, 28.0], dtype=np.float32) / 255.0

        bv = np.clip(cid1 * 0.55 + (macro_var * 0.2 + 0.5) * 0.45, 0.0, 1.0)
        alb = c_dk[None, None, :] * (1.0 - bv[:, :, None]) + c_mid[None, None, :] * bv[:, :, None]
        bio_gate = smoothstep(0.45, 0.85, periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=2.0, max_freq=14.0) * 0.42 + 0.45)
        bio_mask = np.clip((cracks_lg * 0.90 + veins * 0.65) * bio_gate, 0.0, 1.0)
        alb = alb * (1.0 - cracks[:, :, None] * 0.55) + c_crev[None, None, :] * (cracks[:, :, None] * 0.55)
        alb = alb * (1.0 - bio_mask[:, :, None] * 0.72) + c_bio[None, None, :] * (bio_mask[:, :, None] * 0.72)

        rgh = np.clip(0.56 - bio_mask * 0.26 + fine_grit * 0.04, 0.26, 0.82)
        met = np.clip(0.06 + flecks * 0.35, 0.04, 0.50)

        emi_rgb = np.stack([
            np.clip(bio_mask * 0.26, 0.0, 1.0),
            np.clip(bio_mask * 0.76, 0.0, 1.0),
            np.clip(bio_mask * 0.98, 0.0, 1.0),
        ], axis=-1)
        emi_u8 = np.clip(np.round(emi_rgb * 255.0), 0, 255).astype(np.uint8)

    elif variant == "geonosis_warm":
        # Episode II Geonosis Ring: rich weathered warm ochre-umber / ironstone chondrite + gleaming golden silicate veins!
        c_dk = np.array([54.0, 37.0, 26.0], dtype=np.float32) / 255.0
        c_mid = np.array([104.0, 72.0, 48.0], dtype=np.float32) / 255.0
        c_hi = np.array([142.0, 100.0, 66.0], dtype=np.float32) / 255.0
        c_dust = np.array([176.0, 134.0, 90.0], dtype=np.float32) / 255.0
        c_gold = np.array([218.0, 176.0, 96.0], dtype=np.float32) / 255.0
        c_crev = np.array([28.0, 18.0, 13.0], dtype=np.float32) / 255.0

        bv = np.clip(cid1 * 0.44 + cid2 * 0.22 + (macro_var * 0.18 + 0.5) * 0.20 + (strata_n * 0.14 + 0.5) * 0.14, 0.0, 1.0)
        t1 = smoothstep(0.15, 0.55, bv)[:, :, None]
        t2 = smoothstep(0.54, 0.88, bv)[:, :, None]
        alb = c_dk[None, None, :] * (1.0 - t1) + c_mid[None, None, :] * t1
        alb = alb * (1.0 - t2) + c_hi[None, None, :] * t2

        pit_dk = np.clip(-pit_bowl * 0.58 - mic_bowl * 0.40, 0.0, 1.0)
        rim_lt = np.clip(pit_rim * 1.48 + mic_rim * 1.25 + crack_lips * 0.60, 0.0, 1.0)
        alb = alb * (1.0 - pit_dk[:, :, None] * 0.46) + c_crev[None, None, :] * (pit_dk[:, :, None] * 0.46)
        alb = alb * (1.0 - rim_lt[:, :, None] * 0.48) + c_dust[None, None, :] * (rim_lt[:, :, None] * 0.48)

        gold_mask = np.clip(np.maximum(veins * 0.96, flecks * 0.85) * (1.0 - cracks * 0.60), 0.0, 1.0)
        alb = alb * (1.0 - gold_mask[:, :, None] * 0.82) + c_gold[None, None, :] * (gold_mask[:, :, None] * 0.82)
        alb = alb * (1.0 - cracks[:, :, None] * 0.68) + c_crev[None, None, :] * (cracks[:, :, None] * 0.68)

        base_rgh = np.clip(0.86 + cracks * 0.07 + pit_dk * 0.05 - rim_lt * 0.05 + fine_grit * 0.022, 0.78, 0.95)
        rgh = np.clip(base_rgh * (1.0 - gold_mask) + 0.34 * gold_mask, 0.32, 0.95)
        met = np.clip(0.03 + gold_mask * 0.82, 0.02, 0.86)

    else:
        # 'geonosis_ice': Warm ochre/iron planetary ring rock slashed with unmistakable shimmering pale-cyan ice veins!
        c_dk = np.array([52.0, 36.0, 28.0], dtype=np.float32) / 255.0
        c_mid = np.array([102.0, 70.0, 48.0], dtype=np.float32) / 255.0
        c_hi = np.array([138.0, 96.0, 64.0], dtype=np.float32) / 255.0
        c_dust = np.array([168.0, 128.0, 88.0], dtype=np.float32) / 255.0
        c_ice = np.array([194.0, 224.0, 246.0], dtype=np.float32) / 255.0
        c_iron = np.array([154.0, 144.0, 134.0], dtype=np.float32) / 255.0
        c_crev = np.array([26.0, 18.0, 15.0], dtype=np.float32) / 255.0

        bv = np.clip(cid1 * 0.44 + cid2 * 0.22 + (macro_var * 0.18 + 0.5) * 0.20 + (strata_n * 0.14 + 0.5) * 0.14, 0.0, 1.0)
        t1 = smoothstep(0.15, 0.56, bv)[:, :, None]
        t2 = smoothstep(0.54, 0.88, bv)[:, :, None]
        alb = c_dk[None, None, :] * (1.0 - t1) + c_mid[None, None, :] * t1
        alb = alb * (1.0 - t2) + c_hi[None, None, :] * t2

        pit_dk = np.clip(-pit_bowl * 0.54 - mic_bowl * 0.36, 0.0, 1.0)
        rim_lt = np.clip(pit_rim * 1.40 + mic_rim * 1.15 + crack_lips * 0.55, 0.0, 1.0)
        alb = alb * (1.0 - pit_dk[:, :, None] * 0.42) + c_crev[None, None, :] * (pit_dk[:, :, None] * 0.42)
        alb = alb * (1.0 - rim_lt[:, :, None] * 0.44) + c_dust[None, None, :] * (rim_lt[:, :, None] * 0.44)

        # Bold crystalline planetary-ring ice seams slashing diagonally across fractured rock!
        ice_n = periodic_fft_noise((S, S), beta=1.85, rng=rng, min_freq=3.0, max_freq=52.0, aniso_x=0.36, aniso_y=2.8, angle_rad=0.68)
        ice_ridge = 1.0 - np.abs(np.tanh(ice_n * 1.25))
        ice_gate = smoothstep(0.28, 0.74, periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=2.0, max_freq=12.0) * 0.42 + 0.55)
        ice_veins = np.clip(smoothstep(0.74, 0.94, ice_ridge) * ice_gate + cracks_lg * 0.55 * ice_gate, 0.0, 1.0)

        iron_mask = np.clip(flecks * 0.85 * (1.0 - ice_veins), 0.0, 1.0)
        alb = alb * (1.0 - iron_mask[:, :, None] * 0.70) + c_iron[None, None, :] * (iron_mask[:, :, None] * 0.70)
        alb = alb * (1.0 - ice_veins[:, :, None] * 0.86) + c_ice[None, None, :] * (ice_veins[:, :, None] * 0.86)
        alb = alb * (1.0 - cracks[:, :, None] * 0.55 * (1.0 - ice_veins[:, :, None])) + c_crev[None, None, :] * (cracks[:, :, None] * 0.55 * (1.0 - ice_veins[:, :, None]))

        base_rgh = np.clip(0.85 + cracks * 0.07 + pit_dk * 0.05 - rim_lt * 0.05 + fine_grit * 0.02, 0.76, 0.95)
        rgh = base_rgh * (1.0 - ice_veins) + 0.22 * ice_veins
        rgh = np.clip(rgh * (1.0 - iron_mask) + 0.36 * iron_mask, 0.20, 0.95)
        met = np.clip(0.04 + iron_mask * 0.78 + ice_veins * 0.16, 0.03, 0.84)

    grit = np.clip(1.0 + mid_rock * 0.055 + fine_grit * 0.042, 0.82, 1.18)
    alb = np.clip(alb * (0.76 + 0.24 * ao_tex)[:, :, None] * grit[:, :, None], 0.06, 0.90)

    alb_u8 = np.clip(np.round(alb * 255.0), 0, 255).astype(np.uint8)
    nrm_u8 = height_to_normal_u8(h_raw, strength=3.6)
    orm_u8 = np.clip(np.round(np.stack([ao_tex, rgh, met], axis=-1) * 255.0), 0, 255).astype(np.uint8)

    paths = {
        "alb": os.path.join(tex_dir, f"{tag}_alb.jpg"),
        "nrm": os.path.join(tex_dir, f"{tag}_nrm.jpg"),
        "orm": os.path.join(tex_dir, f"{tag}_orm.jpg"),
    }
    _save_jpg(alb_u8, paths["alb"], quality=86)
    _save_jpg(nrm_u8, paths["nrm"], quality=86)
    _save_jpg(orm_u8, paths["orm"], quality=84)
    if save_height:
        hp01, hp99 = np.percentile(h_raw, [0.5, 99.5])
        h_n = np.clip((h_raw - hp01) / max(1e-5, hp99 - hp01), 0.0, 1.0)
        h_u8 = np.clip(np.round(h_n * 255.0), 0, 255).astype(np.uint8)
        paths["h"] = os.path.join(tex_dir, f"{tag}_h.png")
        Image.fromarray(h_u8, mode="L").save(paths["h"], format="PNG")
    if emi_u8 is not None:
        paths["emi"] = os.path.join(tex_dir, f"{tag}_emi.jpg")
        _save_jpg(emi_u8, paths["emi"], quality=86)
    return paths


def generate_shatter_fracture_plane_pbr(tex_dir: str, seed: int = 63990, size: int = 1024) -> Dict[str, str]:
    """
    Generate crisp 1024x1024 procedural freshly-sheared crystalline fracture plane PBR:
      - Razor-sharp cleaved metallic iron-nickel crystal facets (Voronoi plates)
      - Branching dendritic molten-amber seismic/turbolaser stress-fracture veins
      - ZERO concentric bullseye rings, ZERO blurry vertex hex blobs!
    """
    os.makedirs(tex_dir, exist_ok=True)
    rng = np.random.default_rng(seed)
    S = size

    wx = periodic_fft_noise((S, S), beta=2.0, rng=rng, min_freq=2.0, max_freq=20.0) * 0.25
    wy = periodic_fft_noise((S, S), beta=2.0, rng=rng, min_freq=2.0, max_freq=20.0) * 0.25
    _, e1, c1 = periodic_voronoi((S, S), 9, 9, rng, jitter=0.88, warp_x=wx, warp_y=wy)
    _, e2, c2 = periodic_voronoi((S, S), 24, 24, rng, jitter=0.88, warp_x=wx * 1.3, warp_y=wy * 1.3)
    grit = periodic_fft_noise((S, S), beta=1.35, rng=rng, min_freq=28.0, max_freq=320.0)
    shatter_ridge = periodic_fft_noise((S, S), beta=1.75, rng=rng, min_freq=3.0, max_freq=45.0, aniso_x=1.8, aniso_y=0.55, angle_rad=0.45)

    # Sharp branching molten stress-fracture veins strictly inside the primary Voronoi crack web!
    crack_hot = (1.0 - smoothstep(0.004, 0.036, e1))
    crack_warm = (1.0 - smoothstep(0.003, 0.024, e2)) * 0.65
    hot_gate = smoothstep(0.28, 0.72, periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=2.0, max_freq=10.0) * 0.45 + 0.52)
    vein_core = np.clip(np.maximum(crack_hot * 1.05, crack_warm * 0.75) * hot_gate, 0.0, 1.0)
    vein_halo = np.clip((1.0 - smoothstep(0.015, 0.085, e1)) * hot_gate * 0.55, 0.0, 1.0)

    # Cleaved stepped metallic crystal terraces
    step_h = (c1 - 0.5) * 0.75 * smoothstep(0.0, 0.08, e1) + (c2 - 0.5) * 0.35 * smoothstep(0.0, 0.06, e2)
    h_fr = step_h - crack_hot * 0.85 - crack_warm * 0.45 + shatter_ridge * 0.16 + grit * 0.06

    c_char = np.array([34.0, 32.0, 36.0], dtype=np.float32) / 255.0
    c_ore = np.array([124.0, 128.0, 136.0], dtype=np.float32) / 255.0
    c_bright = np.array([178.0, 182.0, 188.0], dtype=np.float32) / 255.0
    c_hot = np.array([255.0, 132.0, 26.0], dtype=np.float32) / 255.0

    ore_f = smoothstep(0.20, 0.82, c1 * 0.65 + c2 * 0.35)
    alb = c_char[None, None, :] * (1.0 - ore_f[:, :, None] * 0.72) + c_ore[None, None, :] * (ore_f[:, :, None] * 0.72)
    glint = smoothstep(0.68, 0.92, c1) * (1.0 - crack_hot)
    alb = alb * (1.0 - glint[:, :, None] * 0.65) + c_bright[None, None, :] * (glint[:, :, None] * 0.65)
    alb = alb * (1.0 - vein_core[:, :, None] * 0.90) + c_hot[None, None, :] * (vein_core[:, :, None] * 0.90)
    alb = np.clip(alb * (0.92 + 0.12 * grit[:, :, None]), 0.05, 0.96)

    # Vivid fiery molten-amber emission strictly along the branching shattered veins!
    emi = np.stack([
        np.clip(vein_core * 1.18 + vein_halo * 0.45, 0.0, 1.0),
        np.clip((vein_core ** 1.35) * 0.58 + vein_halo * 0.12, 0.0, 1.0),
        np.clip((vein_core ** 2.8) * 0.12, 0.0, 1.0),
    ], axis=-1)

    rgh = np.clip(0.54 - ore_f * 0.24 - glint * 0.12 + crack_hot * 0.25 + grit * 0.04, 0.20, 0.85)
    met = np.clip(0.32 + ore_f * 0.56 - vein_core * 0.70, 0.05, 0.92)

    hp01, hp99 = np.percentile(h_fr, [0.5, 99.5])
    h_n = np.clip((h_fr - hp01) / max(1e-5, hp99 - hp01), 0.0, 1.0)

    paths = {
        "alb": os.path.join(tex_dir, "fr_plane_alb.png"),
        "h": os.path.join(tex_dir, "fr_plane_h.png"),
        "rgh": os.path.join(tex_dir, "fr_plane_rgh.png"),
        "met": os.path.join(tex_dir, "fr_plane_met.png"),
        "emi": os.path.join(tex_dir, "fr_plane_emi.png"),
    }
    Image.fromarray(np.clip(np.round(alb * 255.0), 0, 255).astype(np.uint8), mode="RGB").save(paths["alb"])
    Image.fromarray(np.clip(np.round(h_n * 255.0), 0, 255).astype(np.uint8), mode="L").save(paths["h"])
    Image.fromarray(np.clip(np.round(rgh * 255.0), 0, 255).astype(np.uint8), mode="L").save(paths["rgh"])
    Image.fromarray(np.clip(np.round(met * 255.0), 0, 255).astype(np.uint8), mode="L").save(paths["met"])
    Image.fromarray(np.clip(np.round(emi * 255.0), 0, 255).astype(np.uint8), mode="RGB").save(paths["emi"])
    return paths


def generate_exogorth_textures(tex_dir: str, seed: int = 8840) -> Dict[str, str]:
    os.makedirs(tex_dir, exist_ok=True)
    rng = np.random.default_rng(seed)
    paths: Dict[str, str] = {}

    # 1. Exogorth Armored Chitinous Space-Slug Hide (1024x1024)
    S = 1024
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    wx = periodic_fft_noise((S, S), beta=2.0, rng=rng, min_freq=2.0, max_freq=18.0) * 0.16
    wy = periodic_fft_noise((S, S), beta=2.0, rng=rng, min_freq=2.0, max_freq=18.0) * 0.16
    _, edge_sc, cid_sc = periodic_voronoi((S, S), 26, 20, rng, jitter=0.84, warp_x=wx, warp_y=wy)
    n_macro = periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=3.0, max_freq=24.0)
    n_wrink = periodic_fft_noise((S, S), beta=1.6, rng=rng, min_freq=14.0, max_freq=140.0, aniso_x=0.45, aniso_y=2.2)

    bellows = np.sin((yy * 14.0 + n_macro * 0.12) * math.tau) * 0.5 + 0.5
    crease = np.power(1.0 - bellows, 2.8)
    scale_bump = smoothstep(0.02, 0.24, edge_sc) * (0.55 + 0.45 * cid_sc)
    h_hide = bellows * 0.48 + scale_bump * 0.34 + n_wrink * 0.18 - crease * 0.42

    c_cre = np.array([26.0, 22.0, 30.0], dtype=np.float32) / 255.0
    c_mid = np.array([76.0, 68.0, 78.0], dtype=np.float32) / 255.0
    c_rid = np.array([126.0, 116.0, 120.0], dtype=np.float32) / 255.0
    c_pale = np.array([158.0, 150.0, 146.0], dtype=np.float32) / 255.0

    mott = np.clip(0.5 + n_macro * 0.22 + (cid_sc - 0.5) * 0.28, 0.0, 1.0)
    alb_h = c_mid[None, None, :] * (1.0 - mott[:, :, None] * 0.55) + c_rid[None, None, :] * (mott[:, :, None] * 0.55)
    ridge_hi = np.clip(np.power(bellows, 2.4) * 0.65 + scale_bump * 0.25, 0.0, 1.0)
    alb_h = alb_h * (1.0 - ridge_hi[:, :, None] * 0.32) + c_pale[None, None, :] * (ridge_hi[:, :, None] * 0.32)
    alb_h = alb_h * (1.0 - crease[:, :, None] * 0.72) + c_cre[None, None, :] * (crease[:, :, None] * 0.72)
    alb_h = np.clip(alb_h * (0.90 + 0.14 * n_wrink[:, :, None]), 0.06, 0.78)

    ao_h = np.clip(0.95 - crease * 0.46 - (1.0 - scale_bump) * 0.18, 0.34, 1.0)
    rgh_h = np.clip(0.60 + crease * 0.18 - ridge_hi * 0.16 + n_wrink * 0.04, 0.38, 0.84)
    met_h = np.full((S, S), 0.05, dtype=np.float32)

    paths["hide_alb"] = os.path.join(tex_dir, "exogorth_hide_alb.jpg")
    paths["hide_nrm"] = os.path.join(tex_dir, "exogorth_hide_nrm.jpg")
    paths["hide_orm"] = os.path.join(tex_dir, "exogorth_hide_orm.jpg")
    _save_jpg(np.clip(np.round(alb_h * 255.0), 0, 255).astype(np.uint8), paths["hide_alb"], 86)
    _save_jpg(height_to_normal_u8(h_hide, strength=4.2), paths["hide_nrm"], 86)
    _save_jpg(np.clip(np.round(np.stack([ao_h, rgh_h, met_h], axis=-1) * 255.0), 0, 255).astype(np.uint8), paths["hide_orm"], 84)

    # 2. Wet Fleshy Inner Palate & Gullet (512x512)
    SM = 512
    my, mx = np.mgrid[0:SM, 0:SM].astype(np.float32) / float(SM)
    mn = periodic_fft_noise((SM, SM), beta=1.9, rng=rng, min_freq=4.0, max_freq=60.0)
    pal_ribs = np.sin((my * 12.0 + mn * 0.16) * math.tau) * 0.5 + 0.5
    h_pal = pal_ribs * 0.65 + mn * 0.22
    c_p0 = np.array([52.0, 18.0, 24.0], dtype=np.float32) / 255.0
    c_p1 = np.array([122.0, 44.0, 52.0], dtype=np.float32) / 255.0
    alb_p = c_p0[None, None, :] * (1.0 - pal_ribs[:, :, None]) + c_p1[None, None, :] * pal_ribs[:, :, None]
    alb_p = np.clip(alb_p * (0.90 + 0.14 * mn[:, :, None]), 0.06, 0.72)
    orm_p = np.stack([
        np.clip(0.58 + 0.36 * pal_ribs, 0.35, 0.98),
        np.clip(0.28 + 0.14 * (1.0 - pal_ribs), 0.20, 0.48),
        np.full((SM, SM), 0.02, dtype=np.float32),
    ], axis=-1)
    paths["flesh_alb"] = os.path.join(tex_dir, "exogorth_flesh_alb.jpg")
    paths["flesh_nrm"] = os.path.join(tex_dir, "exogorth_flesh_nrm.jpg")
    paths["flesh_orm"] = os.path.join(tex_dir, "exogorth_flesh_orm.jpg")
    _save_jpg(np.clip(np.round(alb_p * 255.0), 0, 255).astype(np.uint8), paths["flesh_alb"], 86)
    _save_jpg(height_to_normal_u8(h_pal, strength=3.4), paths["flesh_nrm"], 86)
    _save_jpg(np.clip(np.round(orm_p * 255.0), 0, 255).astype(np.uint8), paths["flesh_orm"], 84)

    # 3. Curved Glistening Ivory Teeth / Fangs (512x512)
    tn = periodic_fft_noise((SM, SM), beta=1.7, rng=rng, min_freq=6.0, max_freq=80.0, aniso_x=2.6, aniso_y=0.35)
    v_tip = 1.0 - my
    root_grad = smoothstep(0.0, 0.48, v_tip)
    c_root = np.array([106.0, 82.0, 58.0], dtype=np.float32) / 255.0
    c_tip = np.array([232.0, 224.0, 198.0], dtype=np.float32) / 255.0
    alb_t = c_root[None, None, :] * (1.0 - root_grad[:, :, None]) + c_tip[None, None, :] * root_grad[:, :, None]
    alb_t = np.clip(alb_t * (0.94 + 0.08 * tn[:, :, None]), 0.14, 0.96)
    orm_t = np.stack([
        np.clip(0.68 + 0.30 * root_grad, 0.55, 1.0),
        np.clip(0.32 - 0.14 * root_grad + tn * 0.03, 0.14, 0.40),
        np.full((SM, SM), 0.04, dtype=np.float32),
    ], axis=-1)
    paths["teeth_alb"] = os.path.join(tex_dir, "exogorth_teeth_alb.jpg")
    paths["teeth_nrm"] = os.path.join(tex_dir, "exogorth_teeth_nrm.jpg")
    paths["teeth_orm"] = os.path.join(tex_dir, "exogorth_teeth_orm.jpg")
    _save_jpg(np.clip(np.round(alb_t * 255.0), 0, 255).astype(np.uint8), paths["teeth_alb"], 86)
    _save_jpg(height_to_normal_u8(tn * 0.25, strength=2.2), paths["teeth_nrm"], 86)
    _save_jpg(np.clip(np.round(orm_t * 255.0), 0, 255).astype(np.uint8), paths["teeth_orm"], 84)

    # 4. Eerie Glowing Amber-Yellow Reptilian Eyes with Vertical Slit Pupil (512x512)
    dx = (mx - 0.5) * 2.0
    dy = (my - 0.5) * 2.0
    rad = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    fibers = 0.80 + 0.20 * np.sin(ang * 28.0 + mn * 2.4) * np.cos(rad * 14.0)
    slit_d = np.sqrt((dx / 0.14) ** 2 + (dy / 0.62) ** 2)
    pupil = 1.0 - smoothstep(0.75, 1.05, slit_d)
    iris_ring = (1.0 - smoothstep(0.62, 0.96, rad)) * (1.0 - pupil)
    outer_rim = smoothstep(0.55, 0.92, rad) * (1.0 - smoothstep(0.92, 1.05, rad))

    e_emi = np.stack([
        np.clip(iris_ring * fibers * 1.15 + outer_rim * 0.45, 0.0, 1.0),
        np.clip(iris_ring * fibers * 0.72 + outer_rim * 0.14, 0.0, 1.0),
        np.clip(iris_ring * fibers * 0.08, 0.0, 1.0),
    ], axis=-1)
    e_alb = e_emi * 0.85 + np.array([0.08, 0.04, 0.02], dtype=np.float32) * (1.0 - iris_ring[:, :, None])
    paths["eye_alb"] = os.path.join(tex_dir, "exogorth_eye_alb.jpg")
    paths["eye_emi"] = os.path.join(tex_dir, "exogorth_eye_emi.jpg")
    _save_jpg(np.clip(np.round(e_alb * 255.0), 0, 255).astype(np.uint8), paths["eye_alb"], 88)
    _save_jpg(np.clip(np.round(e_emi * 255.0), 0, 255).astype(np.uint8), paths["eye_emi"], 88)
    return paths


def generate_gravel_atlas_pbr(tex_dir: str, seed: int = 7731) -> Dict[str, str]:
    os.makedirs(tex_dir, exist_ok=True)
    S = 1024
    hoth = generate_asteroid_rock_pbr(tex_dir, "grv_rock_src", seed=seed, variant="hoth_cold", size=S)
    rng = np.random.default_rng(seed + 41)

    rock_alb = np.asarray(Image.open(hoth["alb"]).convert("RGB"), dtype=np.float32) / 255.0
    rock_nrm = np.asarray(Image.open(hoth["nrm"]).convert("RGB"), dtype=np.float32) / 255.0
    rock_orm = np.asarray(Image.open(hoth["orm"]).convert("RGB"), dtype=np.float32) / 255.0

    # Right half: bright sparkling crystalline frosted space-ice gravel facets!
    _, edge_i, cid_i = periodic_voronoi((S, S), 16, 16, rng, jitter=0.82)
    ni = periodic_fft_noise((S, S), beta=1.7, rng=rng, min_freq=8.0, max_freq=180.0)
    crk_i = 1.0 - smoothstep(0.008, 0.038, edge_i)
    h_ice = (cid_i - 0.5) * 0.65 * smoothstep(0.0, 0.14, edge_i) - crk_i * 0.55 + ni * 0.16

    c_i0 = np.array([148.0, 186.0, 218.0], dtype=np.float32) / 255.0
    c_i1 = np.array([224.0, 242.0, 255.0], dtype=np.float32) / 255.0
    c_icr = np.array([76.0, 112.0, 148.0], dtype=np.float32) / 255.0
    ice_alb = c_i0[None, None, :] * (1.0 - cid_i[:, :, None]) + c_i1[None, None, :] * cid_i[:, :, None]
    ice_alb = ice_alb * (1.0 - crk_i[:, :, None] * 0.60) + c_icr[None, None, :] * (crk_i[:, :, None] * 0.60)
    ice_alb = np.clip(ice_alb * (0.95 + 0.08 * ni[:, :, None]), 0.22, 0.98)
    ice_nrm = height_to_normal_u8(h_ice, strength=3.4).astype(np.float32) / 255.0
    ice_orm = np.stack([
        np.clip(0.94 - crk_i * 0.34, 0.50, 1.0),
        np.clip(0.20 + crk_i * 0.24 + (1.0 - cid_i) * 0.12, 0.14, 0.52),
        np.clip(0.14 + cid_i * 0.20, 0.08, 0.38),
    ], axis=-1)

    half = S // 2
    alb = np.concatenate([rock_alb[:, :half, :], ice_alb[:, half:, :]], axis=1)
    nrm = np.concatenate([rock_nrm[:, :half, :], ice_nrm[:, half:, :]], axis=1)
    orm = np.concatenate([rock_orm[:, :half, :], ice_orm[:, half:, :]], axis=1)

    paths = {
        "alb": os.path.join(tex_dir, "gravel_atlas_alb.jpg"),
        "nrm": os.path.join(tex_dir, "gravel_atlas_nrm.jpg"),
        "orm": os.path.join(tex_dir, "gravel_atlas_orm.jpg"),
    }
    _save_jpg(np.clip(np.round(alb * 255.0), 0, 255).astype(np.uint8), paths["alb"], 86)
    _save_jpg(np.clip(np.round(nrm * 255.0), 0, 255).astype(np.uint8), paths["nrm"], 86)
    _save_jpg(np.clip(np.round(orm * 255.0), 0, 255).astype(np.uint8), paths["orm"], 84)
    return paths


# ===========================================================================
# 2. Blender 5.3 Material, UV, Analytical AO, Crease & glTF Export Utilities
# ===========================================================================

def _get_gltf_occlusion_group() -> bpy.types.NodeTree:
    name = "glTF Material Output"
    grp = bpy.data.node_groups.get(name)
    if grp is None:
        grp = bpy.data.node_groups.new(name, "ShaderNodeTree")
        grp.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    return grp


def make_pbr_mat(
    name: str,
    alb_path: str,
    nrm_path: Optional[str] = None,
    orm_path: Optional[str] = None,
    emi_path: Optional[str] = None,
    use_vcol: bool = False,
    vcol_name: str = "Col",
    metallic: float = 0.05,
    roughness: float = 0.85,
    nrm_strength: float = 1.15,
    emi_str: float = 0.0,
) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    img_alb = bpy.data.images.load(alb_path, check_existing=True)
    img_alb.pack()
    tex_alb.image = img_alb

    if use_vcol:
        vc = nt.nodes.new("ShaderNodeVertexColor")
        vc.layer_name = vcol_name
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        nt.links.new(tex_alb.outputs["Color"], mix.inputs["A"])
        nt.links.new(vc.outputs["Color"], mix.inputs["B"])
        nt.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    else:
        nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    if orm_path:
        tex_orm = nt.nodes.new("ShaderNodeTexImage")
        img_orm = bpy.data.images.load(orm_path, check_existing=True)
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
        img_nrm = bpy.data.images.load(nrm_path, check_existing=True)
        img_nrm.colorspace_settings.name = "Non-Color"
        img_nrm.pack()
        tex_nrm.image = img_nrm
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = nrm_strength
        nt.links.new(tex_nrm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if emi_path and emi_str > 0.0:
        tex_emi = nt.nodes.new("ShaderNodeTexImage")
        img_emi = bpy.data.images.load(emi_path, check_existing=True)
        img_emi.pack()
        tex_emi.image = img_emi
        nt.links.new(tex_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emi_str

    return mat


def apply_positive_world_box_uv(
    bm: bmesh.types.BMesh,
    uv_layer,
    uv_scale: float = 0.022,
    faces: Optional[Sequence[bmesh.types.BMFace]] = None,
    u_offset: float = 0.0,
    u_clamp: Optional[Tuple[float, float]] = None,
) -> None:
    f_list = faces if faces is not None else bm.faces
    for f in f_list:
        f.normal_update()
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        if az >= ax and az >= ay:
            sgn = 1.0 if n.z >= 0.0 else -1.0
            for lp in f.loops:
                p = lp.vert.co
                u = p.x * uv_scale + u_offset
                v = (p.y * sgn) * uv_scale
                if u_clamp is not None:
                    u = u_clamp[0] + (u % 1.0) * (u_clamp[1] - u_clamp[0])
                lp[uv_layer].uv = (u, v)
        elif ax >= ay:
            sgn = 1.0 if n.x >= 0.0 else -1.0
            for lp in f.loops:
                p = lp.vert.co
                u = (p.y * sgn) * uv_scale + u_offset
                v = p.z * uv_scale
                if u_clamp is not None:
                    u = u_clamp[0] + (u % 1.0) * (u_clamp[1] - u_clamp[0])
                lp[uv_layer].uv = (u, v)
        else:
            sgn = -1.0 if n.y >= 0.0 else 1.0
            for lp in f.loops:
                p = lp.vert.co
                u = (p.x * sgn) * uv_scale + u_offset
                v = p.z * uv_scale
                if u_clamp is not None:
                    u = u_clamp[0] + (u % 1.0) * (u_clamp[1] - u_clamp[0])
                lp[uv_layer].uv = (u, v)


def compute_analytical_vertex_ao(bm: bmesh.types.BMesh, iters_triple: Tuple[int, int, int] = (3, 12, 36)) -> np.ndarray:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.verts.ensure_lookup_table()
    bm.verts.index_update()
    bm.edges.ensure_lookup_table()
    bm.normal_update()
    n_v = len(bm.verts)
    if n_v == 0:
        return np.ones(0, dtype=np.float32)

    pos = np.array([[v.co.x, v.co.y, v.co.z] for v in bm.verts], dtype=np.float32)
    nrm = np.array([[v.normal.x, v.normal.y, v.normal.z] for v in bm.verts], dtype=np.float32)

    edges = np.array([[e.verts[0].index, e.verts[1].index] for e in bm.edges], dtype=np.int32)
    if len(edges) == 0:
        return np.ones(n_v, dtype=np.float32)
    src = np.concatenate([edges[:, 0], edges[:, 1]])
    dst = np.concatenate([edges[:, 1], edges[:, 0]])
    deg = np.bincount(src, minlength=n_v).astype(np.float32)
    inv_deg = 1.0 / np.maximum(1.0, deg)

    def lap_smooth(arr: np.ndarray, iters: int) -> np.ndarray:
        cur = arr.copy()
        for _ in range(iters):
            acc = np.zeros_like(cur)
            np.add.at(acc, src, cur[dst])
            cur = acc * inv_deg[:, None]
        return cur

    diam = float((pos.max(axis=0) - pos.min(axis=0)).max())
    inv_d = 1.0 / max(1e-4, diam)
    p_s = lap_smooth(pos, iters_triple[0])
    p_m = lap_smooth(pos, iters_triple[1])
    p_l = lap_smooth(pos, iters_triple[2])

    c_s = np.sum((pos - p_s) * nrm, axis=-1) * inv_d * 140.0
    c_m = np.sum((pos - p_m) * nrm, axis=-1) * inv_d * 52.0
    c_l = np.sum((pos - p_l) * nrm, axis=-1) * inv_d * 20.0

    concav = np.tanh(c_s * 0.85) * 0.24 + np.tanh(c_m * 0.90) * 0.36 + np.tanh(c_l * 0.85) * 0.28
    return np.clip(0.84 + concav * 0.24, 0.46, 1.00).astype(np.float32)


def mark_weighted_creases_and_finalize(
    name: str,
    bm: bmesh.types.BMesh,
    mats: Sequence[bpy.types.Material],
    vcol_rgb: Optional[np.ndarray] = None,
    crease_angle_deg: float = 54.0,
    triangulate: bool = True,
) -> bpy.types.Object:
    if triangulate:
        bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()

    thresh_rad = math.radians(crease_angle_deg)
    for e in bm.edges:
        if len(e.link_faces) == 2:
            e.smooth = (e.calc_face_angle(0.0) < thresh_rad)
        else:
            e.smooth = False

    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()

    for m in mats:
        me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = True

    if vcol_rgb is not None:
        n_v = len(me.vertices)
        assert vcol_rgb.shape[0] == n_v, f"vcol_rgb length {vcol_rgb.shape[0]} != verts {n_v}"
        ca = me.color_attributes.new(name="Col", type="FLOAT_COLOR", domain="POINT")
        rgba = np.ones((n_v, 4), dtype=np.float32)
        rgba[:, :3] = np.clip(vcol_rgb, 0.32, 1.0)
        ca.data.foreach_set("color", rgba.ravel())

    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)

    wn = obj.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
    wn.mode = "FACE_AREA_WITH_ANGLE"
    wn.weight = 50
    wn.keep_sharp = True
    return obj


def export_glb_and_inspect(
    objs: Sequence[bpy.types.Object] | bpy.types.Object,
    out_glb: Path,
    extra_meta: Optional[Dict[str, object]] = None,
    jpeg_quality: int = 78,
) -> Dict[str, object]:
    if not isinstance(objs, (list, tuple)):
        objs = [objs]
    out_glb.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]

    tmp_glb = out_glb.with_name("_" + out_glb.stem + "_tmp.glb")
    bpy.ops.export_scene.gltf(
        filepath=str(tmp_glb),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_tangents=True,
        export_vertex_color="MATERIAL",
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_image_quality=jpeg_quality,
        export_jpeg_quality=jpeg_quality,
    )
    for attempt in range(8):
        try:
            os.replace(str(tmp_glb), str(out_glb))
            break
        except PermissionError:
            if attempt == 7:
                raise
            time.sleep(0.5)

    with open(out_glb, "rb") as f:
        f.read(12)
        jlen, _ = struct.unpack("<II", f.read(8))
        gltf = json.loads(f.read(jlen).decode("utf-8"))

    accessors = gltf.get("accessors", [])
    meshes = gltf.get("meshes", [])
    images = gltf.get("images", [])
    total_tris = 0
    total_prims = 0
    gmin = [1e9, 1e9, 1e9]
    gmax = [-1e9, -1e9, -1e9]
    for m in meshes:
        for prim in m.get("primitives", []):
            total_prims += 1
            if "indices" in prim:
                total_tris += accessors[prim["indices"]]["count"] // 3
            else:
                total_tris += accessors[prim["attributes"]["POSITION"]]["count"] // 3
            pa = accessors[prim["attributes"]["POSITION"]]
            for k in range(3):
                gmin[k] = min(gmin[k], pa["min"][k])
                gmax[k] = max(gmax[k], pa["max"][k])

    size_kb = out_glb.stat().st_size / 1024.0
    stats: Dict[str, object] = {
        "name": out_glb.name,
        "path": str(out_glb),
        "tris": total_tris,
        "meshes": len(meshes),
        "primitives": total_prims,
        "images": len(images),
        "size_kb": round(size_kb, 1),
        "size_mb": round(size_kb / 1024.0, 2),
        "bbox_min": [round(v, 2) for v in gmin],
        "bbox_max": [round(v, 2) for v in gmax],
        "bbox_size": [round(gmax[k] - gmin[k], 2) for k in range(3)],
    }
    if extra_meta:
        stats.update(extra_meta)
    print(
        f"EXPORTED {stats['name']}: tris={stats['tris']:,}, meshes={stats['meshes']}, "
        f"prims={stats['primitives']}, imgs={stats['images']}, size={stats['size_mb']:.2f} MB "
        f"({stats['size_kb']:.0f} KB), glTF_size={stats['bbox_size']}"
    )
    return stats


# ===========================================================================
# 3. Shared Multi-Scale Crater, Irregular Strata & Organic Tube Utilities
# ===========================================================================

def irregular_strata_relief(pts: np.ndarray, seed: int, scale: float = 0.055, amp: float = 3.8) -> np.ndarray:
    """
    Authentic irregular stepped geological rock strata ledges (3 non-harmonic
    domain-warped bedding shelves -- ZERO uniform parallel accordion rings!).
    """
    warp = (fbm_3d(pts * 0.012, 1.5, 2, seed=seed) - 0.5) * 14.0
    tz = (pts[:, 2] * 0.88 + pts[:, 0] * 0.34 - pts[:, 1] * 0.18 + warp) * scale
    # Non-harmonic irregular shelf spacing
    s1 = np.power(np.sin(tz * 1.00) * 0.5 + 0.5, 3.2) - 0.28
    s2 = np.power(np.sin(tz * 2.37 + 1.4) * 0.5 + 0.5, 2.8) - 0.30
    gate = smoothstep(0.28, 0.78, fbm_3d(pts * 0.014, 1.8, 2, seed=seed + 37))
    return ((s1 * 0.65 + s2 * 0.35) * gate * amp).astype(np.float32)


def apply_surface_craters(
    pts: np.ndarray,
    normals: np.ndarray,
    ext_weight: np.ndarray,
    crater_specs: List[Tuple[Tuple[float, float, float], float, float, bool]],
    seed: int,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    n_v = pts.shape[0]
    disp = np.zeros(n_v, dtype=np.float32)
    bowl_m = np.zeros(n_v, dtype=np.float32)
    rim_m = np.zeros(n_v, dtype=np.float32)

    for c_xyz, rad, d_ratio, terraced in crater_specs:
        c = np.asarray(c_xyz, dtype=np.float32)
        dvec = pts - c[None, :]
        dist = np.linalg.norm(dvec, axis=-1)
        near = (dist < rad * 1.85) & (ext_weight > 0.05)
        if not np.any(near):
            continue

        n_avg = normals[near].mean(axis=0)
        n_len = float(np.linalg.norm(n_avg))
        if n_len < 1e-4:
            continue
        ax = n_avg / n_len
        ref = np.array([0.0, 0.0, 1.0], dtype=np.float32) if abs(ax[2]) < 0.85 else np.array([1.0, 0.0, 0.0], dtype=np.float32)
        t1 = np.cross(ax, ref)
        t1 /= max(1e-6, float(np.linalg.norm(t1)))
        t2 = np.cross(ax, t1)

        dv_sub = dvec[near]
        px = dv_sub @ t1
        py = dv_sub @ t2
        r_tan = np.sqrt(px * px + py * py)
        h_off = np.abs(dv_sub @ ax)
        plane_w = 1.0 - smoothstep(rad * 0.55, rad * 1.25, h_off)
        w_eff = ext_weight[near] * plane_w

        phi = np.arctan2(py, px)
        p3 = float(rng.uniform(0.0, math.tau))
        p5 = float(rng.uniform(0.0, math.tau))
        e3 = float(rng.uniform(0.04, 0.09))
        e5 = float(rng.uniform(0.025, 0.06))
        poly = 1.0 + e3 * np.sin(3.0 * phi + p3) + e5 * np.cos(5.0 * phi + p5)
        u = r_tan / np.maximum(1e-3, rad * poly)

        depth = rad * d_ratio
        rim_h = depth * float(rng.uniform(0.42, 0.56))

        delta = np.zeros_like(u)
        in_bowl = u < 0.80
        in_wall = (u >= 0.80) & (u < 1.00)
        in_ej = (u >= 1.00) & (u < 1.72)

        ub = u[in_bowl] / 0.80
        bprof = -depth * (1.0 - np.power(ub, 2.4))
        if terraced:
            bprof += np.exp(-((ub - 0.70) / 0.09) ** 2) * depth * 0.17
        delta[in_bowl] = bprof

        uw = (u[in_wall] - 0.80) / 0.20
        delta[in_wall] = rim_h * (uw * uw * (3.0 - 2.0 * uw))

        ue = u[in_ej] - 1.0
        ej_fade = 1.0 - smoothstep(1.0, 1.72, u[in_ej])
        delta[in_ej] = rim_h * np.exp(-np.power(ue / 0.24, 1.35)) * ej_fade

        excavate = (1.0 - smoothstep(0.60, 0.95, u)) * 0.55 * w_eff
        disp[near] = disp[near] * (1.0 - excavate) + delta * w_eff

        bm_local = (1.0 - smoothstep(0.42, 0.90, u)) * w_eff
        rm_local = np.exp(-((u - 1.01) / 0.16) ** 2) * w_eff
        bowl_m[near] = np.maximum(bowl_m[near] * (1.0 - rm_local * 0.5), bm_local)
        rim_m[near] = np.maximum(rim_m[near] * (1.0 - bm_local * 0.6), rm_local)

    return disp, bowl_m, rim_m


def _make_lathe_tube_bmesh(
    bm: bmesh.types.BMesh,
    uv_layer,
    spine_pts: List[Vector],
    radii_xy: List[Tuple[float, float]],
    segs: int,
    mat_idx: int,
    profile_fn=None,
    cap_start: bool = True,
    cap_end: bool = True,
    u_rep: float = 2.0,
    v_scale: float = 0.08,
    up_hint: Vector = Vector((0.0, 0.0, 1.0)),
) -> List[bmesh.types.BMVert]:
    n_sp = len(spine_pts)
    arc = [0.0]
    for i in range(1, n_sp):
        arc.append(arc[-1] + (spine_pts[i] - spine_pts[i - 1]).length)

    rings: List[List[bmesh.types.BMVert]] = []
    all_verts: List[bmesh.types.BMVert] = []
    prev_n: Optional[Vector] = None
    for i in range(n_sp):
        p = spine_pts[i]
        t = i / float(max(1, n_sp - 1))
        if i == 0:
            tang = (spine_pts[1] - spine_pts[0]).normalized()
        elif i == n_sp - 1:
            tang = (spine_pts[-1] - spine_pts[-2]).normalized()
        else:
            tang = (spine_pts[i + 1] - spine_pts[i - 1]).normalized()

        if prev_n is None:
            ref = up_hint if abs(tang.dot(up_hint)) < 0.92 else Vector((1.0, 0.0, 0.0))
            side = tang.cross(ref).normalized()
            nvec = side.cross(tang).normalized()
        else:
            nvec = prev_n - tang * prev_n.dot(tang)
            if nvec.length < 1e-5:
                nvec = Vector((0.0, 0.0, 1.0)).cross(tang).normalized()
            else:
                nvec.normalize()
            side = tang.cross(nvec).normalized()
        prev_n = nvec

        rx, rz = radii_xy[i]
        row: List[bmesh.types.BMVert] = []
        for s in range(segs):
            ang = (math.tau * s) / float(segs)
            ca, sa = math.cos(ang), math.sin(ang)
            if profile_fn is not None:
                lx, lz = profile_fn(t, ang, rx, rz)
            else:
                lx, lz = ca * rx, sa * rz
            co = p + side * lx + nvec * lz
            v = bm.verts.new(co)
            row.append(v)
            all_verts.append(v)
        rings.append(row)

    for i in range(n_sp - 1):
        r0, r1 = rings[i], rings[i + 1]
        v0 = arc[i] * v_scale
        v1 = arc[i + 1] * v_scale
        for s in range(segs):
            sn = (s + 1) % segs
            u0 = (s / float(segs)) * u_rep
            u1 = ((s + 1) / float(segs)) * u_rep
            f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)

    if cap_start:
        c0 = bm.verts.new(spine_pts[0])
        all_verts.append(c0)
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((c0, rings[0][sn], rings[0][s]))
            f.material_index = mat_idx
            f.smooth = True
            for lp in f.loops:
                lp[uv_layer].uv = (0.5, 0.0)
    if cap_end:
        c1 = bm.verts.new(spine_pts[-1])
        all_verts.append(c1)
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((c1, rings[-1][s], rings[-1][sn]))
            f.material_index = mat_idx
            f.smooth = True
            for lp in f.loops:
                lp[uv_layer].uv = (0.5, 1.0)
    return all_verts


# ===========================================================================
# 4. ASSET 1: HOTH EXOGORTH CAVERN ASTEROID (assets/env/hoth_exogorth_cavern_asteroid.glb)
# ===========================================================================

def _build_exogorth_submesh(
    bm: bmesh.types.BMesh,
    uv_layer,
    mat_hide: int,
    mat_flesh: int,
    mat_teeth: int,
    mat_eye: int,
) -> Dict[str, object]:
    """
    Sculpt a menacing Episode V Film-Reference Exogorth (Space Slug) emerging proudly
    from the lower-right rocky crater chasm lip:
      - Thick segmented armored neck rising clearly OUT of the crater chasm alcove
      - Heavy overhanging gnarled armored upper & lower lips concealing tooth roots
      - Longer muscular lower mandible with armored chin keel (~44 deg gaping maw)
      - 32 naturally varied sleek inward-curving glistening ivory fangs (recessed gums!)
      - Twin eerie glowing amber-yellow vertical-slit eyes under sculpted brow crests
    """
    # Emerge cleanly forward-upward out of lower-right cavern mouth lip (zero rock clipping chin!)
    p0 = Vector((74.0, -48.0, -48.0))
    p1 = Vector((75.0, -70.0, -34.0))
    p2 = Vector((70.0, -90.0, -14.0))
    p3 = Vector((65.0, -102.0, +2.0))

    def cubic_bez(t: float) -> Vector:
        u = 1.0 - t
        return (u**3) * p0 + 3.0 * (u**2) * t * p1 + 3.0 * u * (t**2) * p2 + (t**3) * p3

    # 1. Segmented Ribbed Armored Neck & Torso (36 rings x 32 segs)
    n_neck = 36
    neck_pts = [cubic_bez(i / float(n_neck - 1)) for i in range(n_neck)]
    neck_rads: List[Tuple[float, float]] = []
    for i in range(n_neck):
        t = i / float(n_neck - 1)
        base_rx = 15.2 * (1.0 - 0.10 * t) + 2.0 * math.sin(t * math.pi)
        base_rz = 14.0 * (1.0 - 0.08 * t) + 1.6 * math.sin(t * math.pi)
        seg_wave = math.sin(t * 10.5 * math.tau)
        bellow = 1.0 + 0.11 * seg_wave - 0.06 * (seg_wave * seg_wave)
        neck_rads.append((base_rx * bellow, base_rz * bellow))

    def neck_profile(t: float, ang: float, rx: float, rz: float) -> Tuple[float, float]:
        ca, sa = math.cos(ang), math.sin(ang)
        dorsal = max(0.0, sa) ** 5.0 * (2.1 + 1.2 * math.sin(t * 14.0 * math.tau))
        lat_keel = (abs(ca) ** 4.0) * 1.0 * (0.5 + 0.5 * math.cos(t * 10.5 * math.tau))
        belly_flat = 0.86 if sa < 0.0 else 1.0
        wrink = 0.42 * math.sin(ang * 7.0 + t * 18.0) + 0.28 * math.cos(ang * 11.0 - t * 12.0)
        return ca * (rx + lat_keel + wrink), sa * (rz * belly_flat + wrink * 0.7) + dorsal

    _make_lathe_tube_bmesh(
        bm, uv_layer, neck_pts, neck_rads, segs=32, mat_idx=mat_hide,
        profile_fn=neck_profile, cap_start=True, cap_end=False, u_rep=2.0, v_scale=0.052,
    )

    # Head basis at p3: lunging boldly forward (-Y) and angled inward (-X) & slightly up (+Z)!
    fwd = Vector((-0.24, -0.95, 0.18)).normalized()
    up_w = Vector((0.08, 0.18, 0.98)).normalized()
    right = fwd.cross(up_w).normalized()
    up_h = right.cross(fwd).normalized()

    def head_to_world(lx: float, ly_fwd: float, lz_up: float) -> Vector:
        return p3 + right * lx + fwd * ly_fwd + up_h * lz_up

    def build_sculpted_jaw(
        is_upper: bool,
        jaw_len: float,
        base_w: float,
        base_h: float,
        pitch_deg: float,
        n_rings: int = 20,
        n_arc: int = 26,
    ) -> Tuple[List[Vector], List[Vector], List[Vector]]:
        prad = math.radians(pitch_deg)
        cp, sp = math.cos(prad), math.sin(prad)

        def jaw_pt(lx: float, ly: float, lz: float) -> Vector:
            ry = ly * cp - lz * sp
            rz = ly * sp + lz * cp
            return head_to_world(lx, ry, rz)

        sign = 1.0 if is_upper else -1.0
        rings_v: List[List[bmesh.types.BMVert]] = []
        tooth_sockets: List[Vector] = []
        tooth_dirs: List[Vector] = []
        tooth_inward: List[Vector] = []

        for ri in range(n_rings):
            t = ri / float(n_rings - 1)
            ly = -2.4 + jaw_len * (t ** 0.94)
            # Broad powerful blunt worm-reptile snout (Episode V silhouette!)
            w_t = base_w * math.sqrt(max(0.08, 1.0 - (t ** 2.45) * 0.90))
            h_t = base_h * ((1.0 - t * 0.50) ** 0.82)

            brow_bump = 3.6 * math.exp(-((t - 0.28) / 0.14) ** 2) if is_upper else 0.0
            snout_ridge = (1.8 if is_upper else 1.9) * math.sin(t * math.pi)

            row: List[bmesh.types.BMVert] = []
            for ci in range(n_arc):
                u_c = ci / float(n_arc)
                if u_c <= 0.58:
                    a = (u_c / 0.58) * math.pi
                    ca, sa = math.cos(a), math.sin(a)
                    lx = ca * w_t
                    brow_l = brow_bump * math.exp(-((abs(ca) - 0.62) / 0.22) ** 2)
                    fold = 0.62 * math.sin(t * 7.5 * math.tau) * (0.4 + 0.6 * sa)
                    knot = 0.45 * math.cos(a * 6.0 + t * 9.0) * (1.0 - 0.45 * t)
                    # Heavy overhanging gnarled armored lip concealing tooth roots!
                    lip_over = 1.65 * math.exp(-((sa) / 0.22) ** 2) * (1.0 - 0.22 * t)
                    lx += (1.0 if ca >= 0 else -1.0) * lip_over * 0.60
                    lip_drop = -0.95 * math.exp(-((sa) / 0.16) ** 2) * (1.0 - 0.25 * t)
                    lz = sign * (sa * h_t + brow_l + snout_ridge * (sa ** 2.0) + fold + knot + lip_drop)
                else:
                    # Deep fleshy recessed inner gum ridge & arched inner palate/tongue!
                    u_in = (u_c - 0.58) / 0.42
                    a_in = math.pi * (1.0 - u_in)
                    ca = math.cos(a_in)
                    sa_in = math.sin(a_in)
                    lx = ca * w_t * 0.80
                    palate_depth = (0.34 + 0.14 * math.sin(t * 6.0 * math.tau)) * h_t * sa_in
                    lz = sign * (0.45 + palate_depth)
                row.append(bm.verts.new(jaw_pt(lx, ly, lz)))
            rings_v.append(row)

            # Recessed organic tooth sockets nestled INSIDE the overhanging armored lips!
            if ri in (4, 6, 8, 10, 12, 14, 16):
                for sgn_x in (-1.0, 1.0):
                    tx = sgn_x * w_t * 0.80
                    ty = ly
                    tz = sign * 0.72
                    tooth_sockets.append(jaw_pt(tx, ty, tz))
                    td = (jaw_pt(tx - sgn_x * 1.9, ty - 1.4, tz - sign * 5.0) - jaw_pt(tx, ty, tz)).normalized()
                    ti = (jaw_pt(0.0, ty - 4.5, tz) - jaw_pt(tx, ty, tz)).normalized()
                    tooth_dirs.append(td)
                    tooth_inward.append(ti)

        # Front 4 curved incisors recessed nicely behind snout lip
        for fx_f in (-0.42, -0.14, 0.14, 0.42):
            tx = fx_f * base_w * 0.44
            ty = jaw_len * 0.88
            tz = sign * 0.70
            tooth_sockets.append(jaw_pt(tx, ty, tz))
            td = (jaw_pt(tx * 0.72, ty - 2.0, tz - sign * 5.2) - jaw_pt(tx, ty, tz)).normalized()
            ti = (jaw_pt(0.0, ty - 5.5, tz) - jaw_pt(tx, ty, tz)).normalized()
            tooth_dirs.append(td)
            tooth_inward.append(ti)

        outer_cut = int(n_arc * 0.58)
        for ri in range(n_rings - 1):
            r0, r1 = rings_v[ri], rings_v[ri + 1]
            v0 = (ri / float(n_rings - 1)) * 1.6
            v1 = ((ri + 1) / float(n_rings - 1)) * 1.6
            for ci in range(n_arc):
                cn = (ci + 1) % n_arc
                f_verts = (r0[ci], r0[cn], r1[cn], r1[ci]) if is_upper else (r0[ci], r1[ci], r1[cn], r0[cn])
                f = bm.faces.new(f_verts)
                f.material_index = mat_hide if ci < outer_cut else mat_flesh
                f.smooth = True
                u0 = (ci / float(n_arc)) * 2.0
                u1 = ((ci + 1) / float(n_arc)) * 2.0
                f.loops[0][uv_layer].uv = (u0, v0)
                f.loops[1][uv_layer].uv = (u1, v0)
                f.loops[2][uv_layer].uv = (u1, v1)
                f.loops[3][uv_layer].uv = (u0, v1)

        tip_c = sum((v.co for v in rings_v[-1]), Vector()) / float(len(rings_v[-1]))
        tip_c += (jaw_pt(0.0, jaw_len + 1.5, sign * 1.8) - tip_c) * 0.45
        vt = bm.verts.new(tip_c)
        for ci in range(n_arc):
            cn = (ci + 1) % n_arc
            f_verts = (vt, rings_v[-1][ci], rings_v[-1][cn]) if is_upper else (vt, rings_v[-1][cn], rings_v[-1][ci])
            f = bm.faces.new(f_verts)
            f.material_index = mat_hide if ci < outer_cut else mat_flesh
            f.smooth = True
            for lp in f.loops:
                lp[uv_layer].uv = (0.5, 1.0)

        return tooth_sockets, tooth_dirs, tooth_inward

    # 2. Balanced Powerful Upper Maxilla & Full-Length Lower Mandible (~44 deg gaping maw!)
    up_socks, up_dirs, up_inw = build_sculpted_jaw(
        is_upper=True, jaw_len=27.5, base_w=14.6, base_h=11.6, pitch_deg=15.0, n_rings=20, n_arc=26,
    )
    lo_socks, lo_dirs, lo_inw = build_sculpted_jaw(
        is_upper=False, jaw_len=26.0, base_w=13.2, base_h=9.6, pitch_deg=-29.0, n_rings=18, n_arc=24,
    )

    # 3. Muscular Stretched Jaw-Hinge Commissure Webs
    for sgn_x in (-1.0, 1.0):
        web_pts = [
            head_to_world(sgn_x * 11.4, 4.5, 4.8),
            head_to_world(sgn_x * 11.2, 5.8, 0.2),
            head_to_world(sgn_x * 10.6, 5.2, -4.8),
        ]
        _make_lathe_tube_bmesh(
            bm, uv_layer, web_pts, [(3.2, 4.0), (2.5, 3.4), (3.0, 3.6)],
            segs=16, mat_idx=mat_flesh, cap_start=True, cap_end=True, u_rep=1.0, v_scale=0.12,
        )

    # 4. Deep Dark Ribbed Inner Gullet Throat
    gullet_pts = [
        head_to_world(0.0, -15.0, -1.5),
        head_to_world(0.0, -8.0, -1.0),
        head_to_world(0.0, -1.5, -0.8),
        head_to_world(0.0, +4.8, -1.2),
    ]
    _make_lathe_tube_bmesh(
        bm, uv_layer, gullet_pts, [(4.6, 4.2), (7.2, 6.2), (9.2, 7.6), (10.2, 8.0)],
        segs=20, mat_idx=mat_flesh, cap_start=True, cap_end=False, u_rep=2.0, v_scale=0.10,
    )

    # 5. 36 Sleek Naturally Varied Curved Inward-Hooking Fangs!
    def add_curved_fang(base_pos: Vector, fang_dir: Vector, curve_in_dir: Vector, length: float, r_base: float):
        segs_t = 12
        rings_t = 6
        t_rings: List[List[bmesh.types.BMVert]] = []
        side_t = fang_dir.cross(curve_in_dir)
        if side_t.length < 1e-4:
            side_t = fang_dir.cross(Vector((0.0, 0.0, 1.0)))
        side_t.normalize()
        bend_t = side_t.cross(fang_dir).normalized()
        if bend_t.dot(curve_in_dir) < 0.0:
            bend_t = -bend_t

        for ri in range(rings_t):
            ft = ri / float(rings_t - 1)
            c = base_pos - fang_dir * (r_base * 0.70) + fang_dir * (length * ft) + bend_t * (length * 0.32 * (ft ** 2.0))
            rad = r_base * ((1.0 - ft * 0.93) ** 0.75)
            row = []
            for s in range(segs_t):
                a = (math.tau * s) / float(segs_t)
                co = c + (side_t * math.cos(a) * 0.85 + bend_t * math.sin(a) * 1.10) * rad
                row.append(bm.verts.new(co))
            t_rings.append(row)

        for ri in range(rings_t - 1):
            r0, r1 = t_rings[ri], t_rings[ri + 1]
            v0 = ri / float(rings_t - 1)
            v1 = (ri + 1) / float(rings_t - 1)
            for s in range(segs_t):
                sn = (s + 1) % segs_t
                f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
                f.material_index = mat_teeth
                f.smooth = True
                f.loops[0][uv_layer].uv = (s / float(segs_t), v0)
                f.loops[1][uv_layer].uv = ((s + 1) / float(segs_t), v0)
                f.loops[2][uv_layer].uv = ((s + 1) / float(segs_t), v1)
                f.loops[3][uv_layer].uv = (s / float(segs_t), v1)

        tip_p = base_pos + fang_dir * (length * 1.04) + bend_t * (length * 0.38)
        vt = bm.verts.new(tip_p)
        for s in range(segs_t):
            sn = (s + 1) % segs_t
            f = bm.faces.new((vt, t_rings[-1][s], t_rings[-1][sn]))
            f.material_index = mat_teeth
            f.smooth = True
            for lp in f.loops:
                lp[uv_layer].uv = (0.5, 1.0)

    n_teeth = 0
    for idx, (sp, sd, si) in enumerate(zip(up_socks, up_dirs, up_inw)):
        # Organic predatory tooth sizing (slimmer needle-curved fangs, larger front canines!)
        frac = idx / float(max(1, len(up_socks) - 1))
        flen = (2.6 + 2.1 * frac) * (1.16 if idx % 3 == 1 else 0.86)
        frad = (0.58 + 0.32 * frac) * (1.10 if idx % 3 == 1 else 0.90)
        add_curved_fang(sp, sd, si, flen, frad)
        n_teeth += 1
    for idx, (sp, sd, si) in enumerate(zip(lo_socks, lo_dirs, lo_inw)):
        frac = idx / float(max(1, len(lo_socks) - 1))
        flen = (2.3 + 1.9 * frac) * (1.14 if idx % 2 == 0 else 0.85)
        frad = (0.54 + 0.28 * frac) * (1.08 if idx % 2 == 0 else 0.88)
        add_curved_fang(sp, sd, si, flen, frad)
        n_teeth += 1

    # 6. Twin Eerie Glowing Amber-Yellow Eyes Recessed Under Heavy Armored Brow Ridges!
    pr_u = math.radians(15.0)
    cu, su = math.cos(pr_u), math.sin(pr_u)

    def upper_to_world(lx: float, ly: float, lz: float) -> Vector:
        return head_to_world(lx, ly * cu - lz * su, ly * su + lz * cu)

    for sgn_x in (-1.0, 1.0):
        eye_ctr = upper_to_world(sgn_x * 10.8, 6.2, 6.4)
        eye_aim = (fwd * 0.76 + right * (sgn_x * 0.64) + up_h * 0.08).normalized()
        eye_up = up_h
        eye_right = eye_aim.cross(eye_up).normalized()
        eye_up = eye_right.cross(eye_aim).normalized()

        e_rad = 2.85
        e_rings = 10
        e_segs = 18
        er_grid = []
        for ri in range(1, e_rings):
            phi = -math.pi * 0.5 + math.pi * (ri / float(e_rings))
            cp_e, sp_e = math.cos(phi), math.sin(phi)
            row = []
            for s in range(e_segs):
                th = (math.tau * s) / float(e_segs)
                local_d = eye_right * (cp_e * math.cos(th)) + eye_up * (cp_e * math.sin(th)) + eye_aim * sp_e
                row.append(bm.verts.new(eye_ctr + local_d * e_rad))
            er_grid.append(row)
        vb = bm.verts.new(eye_ctr - eye_aim * e_rad)
        vt = bm.verts.new(eye_ctr + eye_aim * e_rad)

        def set_eye_uv(face):
            for lp in face.loops:
                dv = (lp.vert.co - eye_ctr) / max(1e-4, e_rad)
                u = 0.5 + dv.dot(eye_right) * 0.52
                v = 0.5 + dv.dot(eye_up) * 0.52
                lp[uv_layer].uv = (max(0.02, min(0.98, u)), max(0.02, min(0.98, v)))

        for ri in range(len(er_grid) - 1):
            for s in range(e_segs):
                sn = (s + 1) % e_segs
                f = bm.faces.new((er_grid[ri][s], er_grid[ri][sn], er_grid[ri + 1][sn], er_grid[ri + 1][s]))
                f.material_index = mat_eye
                f.smooth = True
                set_eye_uv(f)
        for s in range(e_segs):
            sn = (s + 1) % e_segs
            fb = bm.faces.new((vb, er_grid[0][sn], er_grid[0][s]))
            fb.material_index = mat_eye
            fb.smooth = True
            set_eye_uv(fb)
            ft = bm.faces.new((vt, er_grid[-1][s], er_grid[-1][sn]))
            ft.material_index = mat_eye
            ft.smooth = True
            set_eye_uv(ft)

        # Heavy sculpted armored eyelids gripping top & bottom of glowing eye
        for lid_sgn in (-1.0, 1.0):
            lid_pts = [
                eye_ctr - eye_right * 3.4 + eye_up * (lid_sgn * 0.5) + eye_aim * 0.4,
                eye_ctr + eye_up * (lid_sgn * 2.85) + eye_aim * 1.65,
                eye_ctr + eye_right * 3.4 + eye_up * (lid_sgn * 0.5) + eye_aim * 0.4,
            ]
            _make_lathe_tube_bmesh(
                bm, uv_layer, lid_pts, [(1.15, 1.15), (1.55, 1.35), (1.15, 1.15)],
                segs=12, mat_idx=mat_hide, cap_start=True, cap_end=True, u_rep=1.0, v_scale=0.15,
            )

    return {
        "head_world": [round(p3.x, 1), round(p3.y, 1), round(p3.z, 1)],
        "snout_tip_world": [
            round(head_to_world(0.0, 27.0, 2.0).x, 1),
            round(head_to_world(0.0, 27.0, 2.0).y, 1),
            round(head_to_world(0.0, 27.0, 2.0).z, 1),
        ],
        "teeth_count": n_teeth,
    }


def build_hoth_exogorth_cavern(out_root: Path, tmp_dir: str) -> Dict[str, object]:
    """
    ASSET 1: assets/env/hoth_exogorth_cavern_asteroid.glb (~28-36k tris)
    Colossal asymmetric Episode V Hoth carbonaceous-chondrite asteroid titan with massive
    craggy flanks, deep terraced giant entry crater, unobstructed fly-through canyon bore
    (>= 36% diameter along glTF Z), and sculpted Exogorth emerging at the cavern mouth!
    """
    t0 = time.perf_counter()
    print("\n[1/6 HOTH EXOGORTH CAVERN ASTEROID] Building ~34k-tri colossal titan + sculpted Exogorth...")
    clear_scene()

    tex_dir = os.path.join(tmp_dir, "tex_hoth_cavern")
    rock_p = generate_asteroid_rock_pbr(tex_dir, "hoth_cavern_rock", seed=61001, variant="hoth_cold", size=1536)
    bio_p = generate_asteroid_rock_pbr(tex_dir, "hoth_cavern_bio", seed=61099, variant="hoth_biolum", size=512)
    exo_p = generate_exogorth_textures(tex_dir, seed=61200)

    mat_rock = make_pbr_mat(
        "HothCavern_IronChondrite", rock_p["alb"], rock_p["nrm"], rock_p["orm"],
        use_vcol=True, vcol_name="Col", nrm_strength=1.24,
    )
    mat_bio = make_pbr_mat(
        "HothCavern_BioMoisture", bio_p["alb"], bio_p["nrm"], bio_p["orm"], bio_p["emi"],
        use_vcol=True, vcol_name="Col", nrm_strength=1.18, emi_str=1.65,
    )
    mat_hide = make_pbr_mat("Exogorth_ChitinHide", exo_p["hide_alb"], exo_p["hide_nrm"], exo_p["hide_orm"], nrm_strength=1.30)
    mat_flesh = make_pbr_mat("Exogorth_MouthFlesh", exo_p["flesh_alb"], exo_p["flesh_nrm"], exo_p["flesh_orm"], nrm_strength=1.15)
    mat_teeth = make_pbr_mat("Exogorth_IvoryTeeth", exo_p["teeth_alb"], exo_p["teeth_nrm"], exo_p["teeth_orm"], nrm_strength=0.85)
    mat_eye = make_pbr_mat("Exogorth_AmberEye", exo_p["eye_alb"], None, None, exo_p["eye_emi"], metallic=0.05, roughness=0.08, emi_str=4.0)
    rock_mats = [mat_rock, mat_bio]
    exo_mats = [mat_hide, mat_flesh, mat_teeth, mat_eye]

    N_EXT = 62
    N_LIP_F = 16
    N_INT = 50
    N_LIP_R = 12
    N_PHI = N_EXT + N_LIP_F + N_INT + N_LIP_R  # 140
    N_TH = 88

    # Wide unobstructed straight-through flight bore centered at (-8, +6)
    BORE_CX = -8.0
    BORE_CZ = 6.0
    BORE_R_MIN = 51.0  # 102m unobstructed bore inside ~252m titan -> ~40.5% (>= 36%!)

    ring_y = np.zeros(N_PHI, dtype=np.float32)
    ring_rx = np.zeros(N_PHI, dtype=np.float32)
    ring_rz = np.zeros(N_PHI, dtype=np.float32)
    ring_cx = np.zeros(N_PHI, dtype=np.float32)
    ring_cz = np.zeros(N_PHI, dtype=np.float32)
    ring_ext_w = np.zeros(N_PHI, dtype=np.float32)
    ring_int_w = np.zeros(N_PHI, dtype=np.float32)
    ring_lip_f = np.zeros(N_PHI, dtype=np.float32)

    idx = 0
    # 0. Exterior shell: monumental chunky asymmetrical asteroid titan (NOT a thin ring!)
    for k in range(N_EXT):
        u = k / float(N_EXT)
        y = 92.0 * (1.0 - 2.0 * u)
        bulge = math.sin(u * math.pi) ** 0.52
        rx = 64.0 + 34.0 * bulge + 7.0 * math.sin(u * math.pi * 2.0)
        rz = 60.0 + 32.0 * bulge - 5.5 * math.cos(u * math.pi)
        ring_y[idx] = y
        ring_rx[idx] = rx
        ring_rz[idx] = rz
        ring_cx[idx] = -6.0 * math.sin(u * math.pi) - 3.0 * (u - 0.5)
        ring_cz[idx] = -4.0 * math.sin(u * math.pi * 1.1)
        ring_ext_w[idx] = 1.0
        idx += 1

    # 1. Giant Terraced Front Entry Crater Basin & Raised Ejecta Lip
    for k in range(N_LIP_F):
        u = k / float(N_LIP_F)
        ang = u * math.pi
        y = -92.0 - 15.0 * math.sin(ang) + 22.0 * (u ** 1.8)
        r_blend = 0.5 * (1.0 + math.cos(ang))
        ejecta_lip = 8.2 * math.exp(-((u - 0.24) / 0.16) ** 2)
        terrace_step = 3.2 * math.exp(-((u - 0.60) / 0.11) ** 2)
        rx = (52.5 + 15.5 * r_blend) + ejecta_lip + terrace_step
        rz = (51.0 + 13.0 * r_blend) + ejecta_lip * 0.9 + terrace_step
        ring_y[idx] = y
        ring_rx[idx] = rx
        ring_rz[idx] = rz
        ring_cx[idx] = BORE_CX * (1.0 - r_blend) + (-2.5) * r_blend
        ring_cz[idx] = BORE_CZ * (1.0 - r_blend) + (2.0) * r_blend
        ring_ext_w[idx] = max(0.0, 1.0 - u * 1.6)
        ring_int_w[idx] = max(0.0, (u - 0.45) / 0.55)
        ring_lip_f[idx] = math.sin(ang)
        idx += 1

    # 2. Interior Sculpted Canyon Tunnel (-70 -> +76)
    for k in range(N_INT):
        u = k / float(N_INT)
        y = -70.0 + 146.0 * u
        vault = 1.0 + 0.14 * math.sin(u * math.pi)
        ring_y[idx] = y
        ring_rx[idx] = 52.5 * vault
        ring_rz[idx] = 50.5 * vault
        ring_cx[idx] = BORE_CX + 3.5 * math.sin(u * math.pi * 1.4)
        ring_cz[idx] = BORE_CZ + 2.6 * math.cos(u * math.pi * 1.2)
        ring_int_w[idx] = 1.0
        idx += 1

    # 3. Rear Jagged Exit Maw (+76 -> +104 -> +92)
    for k in range(N_LIP_R):
        u = k / float(N_LIP_R)
        ang = u * math.pi
        y = 76.0 + 16.0 * (u ** 0.85) + 12.0 * math.sin(ang)
        r_blend = 0.5 * (1.0 - math.cos(ang))
        rx = 52.5 * (1.0 - r_blend) + 66.0 * r_blend + 4.0 * math.sin(ang)
        rz = 50.5 * (1.0 - r_blend) + 62.0 * r_blend + 3.5 * math.sin(ang)
        ring_y[idx] = y
        ring_rx[idx] = rx
        ring_rz[idx] = rz
        ring_cx[idx] = BORE_CX * (1.0 - r_blend) + 1.0 * r_blend
        ring_cz[idx] = BORE_CZ * (1.0 - r_blend) - 1.5 * r_blend
        ring_ext_w[idx] = max(0.0, (u - 0.35) / 0.65)
        ring_int_w[idx] = max(0.0, 1.0 - u * 1.5)
        idx += 1

    thetas = np.linspace(0.0, math.tau, N_TH, endpoint=False, dtype=np.float32)
    ct = np.cos(thetas)
    st = np.sin(thetas)

    pts = np.zeros((N_PHI, N_TH, 3), dtype=np.float32)
    ext_w = np.repeat(ring_ext_w[:, None], N_TH, axis=1)
    int_w = np.repeat(ring_int_w[:, None], N_TH, axis=1)
    lip_f_w = np.repeat(ring_lip_f[:, None], N_TH, axis=1)

    for pi in range(N_PHI):
        brow_jut = 18.0 * (np.maximum(0.0, st) ** 2.2) * ring_lip_f[pi]
        jagged_lip = (6.0 * np.sin(thetas * 5.0 + 0.7) + 4.2 * np.cos(thetas * 9.0 - 0.4)) * ring_lip_f[pi]

        # Deep rocky cavern chasm recess carved cleanly at lower-right mouth (theta ~ -32 deg) for Exogorth!
        ang_d = np.arctan2(np.sin(thetas - math.radians(-32.0)), np.cos(thetas - math.radians(-32.0)))
        alcove = np.exp(-((ang_d / 0.42) ** 2)) * np.exp(-(((ring_y[pi] + 76.0) / 30.0) ** 2)) * (ring_int_w[pi] + ring_lip_f[pi] * 0.75)

        # Massive asymmetrical craggy asteroid mountain lobes on outer left/top/bottom flanks!
        u_ext = ring_ext_w[pi]
        # Extra rocky shoulder mass on left (-X) and lower-left (-X, -Z) so silhouette is a true titan asteroid!
        left_mass = 14.0 * np.exp(-((np.arctan2(np.sin(thetas - 2.65), np.cos(thetas - 2.65)) / 0.72) ** 2)) * u_ext
        top_crest = 12.0 * np.exp(-((np.arctan2(np.sin(thetas - 1.35), np.cos(thetas - 1.35)) / 0.60) ** 2)) * u_ext
        asym = 1.0 + u_ext * (
            0.12 * np.cos(thetas * 2.0 - 0.5 + ring_y[pi] * 0.012)
            + 0.09 * np.sin(thetas * 3.0 + 0.9 - ring_y[pi] * 0.015)
            + 0.05 * np.cos(thetas * 5.0 - 1.2)
        )
        rx_v = ring_rx[pi] * asym + alcove * 19.0 + left_mass
        rz_v = ring_rz[pi] * asym + alcove * 14.0 + top_crest

        pts[pi, :, 0] = ring_cx[pi] + ct * rx_v
        pts[pi, :, 1] = ring_y[pi] - brow_jut + jagged_lip
        pts[pi, :, 2] = ring_cz[pi] + st * rz_v

    pts_flat = pts.reshape(-1, 3)
    ext_flat = ext_w.ravel()
    int_flat = int_w.ravel()
    lip_flat = lip_f_w.ravel()

    rad_xy = np.stack([pts_flat[:, 0] - BORE_CX, np.zeros(len(pts_flat), np.float32), pts_flat[:, 2] - BORE_CZ], axis=-1)
    rad_xy_n = rad_xy / np.maximum(1e-4, np.linalg.norm(rad_xy, axis=-1, keepdims=True))
    out_nrm = rad_xy_n * (ext_flat - int_flat)[:, None]
    out_nrm[:, 1] += np.where(pts_flat[:, 1] < 0.0, -lip_flat, lip_flat) * 0.65
    out_nrm /= np.maximum(1e-4, np.linalg.norm(out_nrm, axis=-1, keepdims=True))

    # 1. Bold Planar Tectonic Cleavage Cuts on Exterior Flanks
    cleave_planes = [
        ((0.68, -0.34, 0.65), 104.0),
        ((-0.74, -0.25, 0.62), 108.0),
        ((0.45, 0.42, -0.78), 96.0),
        ((-0.62, 0.36, -0.69), 104.0),
        ((0.88, 0.30, 0.36), 104.0),
        ((-0.86, -0.22, -0.45), 106.0),
    ]
    cleave_m = np.zeros(len(pts_flat), dtype=np.float32)
    for n_raw, dist_k in cleave_planes:
        nv = np.asarray(n_raw, dtype=np.float32)
        nv /= float(np.linalg.norm(nv))
        excess = (pts_flat @ nv) - dist_k
        cut = np.maximum(0.0, 0.5 * (excess + np.sqrt(excess * excess + 18.0)) - 2.1) * ext_flat
        pts_flat -= cut[:, None] * nv[None, :] * 0.85
        cleave_m = np.maximum(cleave_m, smoothstep(1.5, 10.0, cut))

    # 2. Multi-Scale 3D Anisotropic Voronoi Facets + Irregular Mineral Strata + Tectonic Clefts
    p_warp = pts_flat * 0.011
    _, ev1 = voronoi_3d_points(pts_flat, 38, seed=61101, scale_box=(1.1, 1.35, 0.92))
    _, ev2 = voronoi_3d_points(pts_flat, 95, seed=61102, scale_box=(1.3, 0.95, 1.25))
    crag_hi = fbm_3d(p_warp, 2.6, 4, seed=61110, ridged=True)
    crag_fine = fbm_3d(p_warp, 7.2, 3, seed=61120, ridged=True)
    strata_disp = irregular_strata_relief(pts_flat, seed=61130, scale=0.055, amp=5.4)

    rib_y = np.sin(pts_flat[:, 1] * 0.12 + fbm_3d(p_warp, 1.8, 2, seed=61140) * 2.8) * 0.5 + 0.5
    canyon_ribs = (np.power(rib_y, 2.8) - 0.30) * 5.2 * int_flat

    fissure_m = np.zeros(len(pts_flat), dtype=np.float32)
    fissure_disp = np.zeros(len(pts_flat), dtype=np.float32)
    for fn_raw, f_off, f_wid, f_dep in [
        ((0.62, 0.48, 0.62), 8.0, 9.5, 8.2),
        ((-0.55, 0.64, -0.53), -12.0, 8.5, 7.2),
        ((0.22, -0.78, 0.58), 16.0, 8.0, 6.5),
    ]:
        fn = np.asarray(fn_raw, dtype=np.float32)
        fn /= float(np.linalg.norm(fn))
        sd = (pts_flat @ fn) - f_off + (fbm_3d(p_warp, 2.8, 3, seed=61150) - 0.5) * 14.0
        cleft = np.exp(-((sd / f_wid) ** 2)) * ext_flat
        fissure_disp -= cleft * f_dep
        fissure_m = np.maximum(fissure_m, cleft)

    vor_disp = (np.sqrt(np.clip(ev1 * 3.2, 0.0, 1.0)) - 0.52) * 12.0 + (np.sqrt(np.clip(ev2 * 4.2, 0.0, 1.0)) - 0.48) * 5.4
    crag_disp = (crag_hi - 0.46) * 10.8 + (crag_fine - 0.48) * 3.8

    amp_scale = 0.56 + 0.44 * ext_flat + 0.24 * lip_flat
    total_rock = (vor_disp + crag_disp + strata_disp + fissure_disp) * amp_scale - canyon_ribs
    pts_flat += out_nrm * total_rock[:, None]

    # 3. 26 Sculpted Multi-Radius Impact Craters across Exterior Shell
    rng = np.random.default_rng(61300)
    crater_specs: List[Tuple[Tuple[float, float, float], float, float, bool]] = [
        ((-98.0, -34.0, 52.0), 36.0, 0.25, True),
        ((90.0, -18.0, 56.0), 32.0, 0.26, True),
        ((-26.0, -12.0, 102.0), 40.0, 0.24, True),
        ((78.0, 42.0, -52.0), 34.0, 0.26, True),
        ((-88.0, 46.0, -34.0), 36.0, 0.25, True),
        ((26.0, 32.0, 96.0), 30.0, 0.27, True),
    ]
    ext_indices = np.where(ext_flat > 0.85)[0]
    for k in range(20):
        vi = int(rng.choice(ext_indices))
        rad = float(rng.uniform(13.0, 25.0) if k < 8 else rng.uniform(7.0, 14.0))
        crater_specs.append((tuple(pts_flat[vi].tolist()), rad, float(rng.uniform(0.25, 0.34)), rad > 16.0))

    cr_disp, cr_bowl, cr_rim = apply_surface_craters(pts_flat, out_nrm, ext_flat, crater_specs, seed=61310)
    pts_flat += out_nrm * cr_disp[:, None]

    # 4. STRICT UNOBSTRUCTED FLIGHT BORE CLEARANCE GUARD on ALL asteroid vertices!
    dx_b = pts_flat[:, 0] - BORE_CX
    dz_b = pts_flat[:, 2] - BORE_CZ
    r_b = np.sqrt(dx_b * dx_b + dz_b * dz_b)
    need_push = r_b < BORE_R_MIN
    if np.any(need_push):
        safe_r = np.maximum(1e-4, r_b[need_push])
        pts_flat[need_push, 0] = BORE_CX + (dx_b[need_push] / safe_r) * BORE_R_MIN
        pts_flat[need_push, 2] = BORE_CZ + (dz_b[need_push] / safe_r) * BORE_R_MIN

    # Carve clean pocket right beneath the Exogorth chin so rock NEVER clips its lower mandible!
    chin_c = np.array([60.0, -112.0, -10.0], dtype=np.float32)
    d_chin = np.linalg.norm(pts_flat - chin_c[None, :], axis=-1)
    chin_push = d_chin < 24.0
    if np.any(chin_push):
        # Push conflicting lip rock slightly back (+Y) into the chasm pocket
        pts_flat[chin_push, 1] += (24.0 - d_chin[chin_push]) * 0.85

    pts_grid = pts_flat.reshape(N_PHI, N_TH, 3)

    bm_rock = bmesh.new()
    uv_rock = bm_rock.loops.layers.uv.verify()
    v_grid: List[List[bmesh.types.BMVert]] = []
    for pi in range(N_PHI):
        row = [bm_rock.verts.new(Vector((float(pts_grid[pi, ti, 0]), float(pts_grid[pi, ti, 1]), float(pts_grid[pi, ti, 2])))) for ti in range(N_TH)]
        v_grid.append(row)

    bio_noise = fbm_3d(pts_flat * 0.025, 2.2, 3, seed=61401, ridged=True).reshape(N_PHI, N_TH)
    for pi in range(N_PHI):
        pn = (pi + 1) % N_PHI
        is_deep_tunnel = (ring_int_w[pi] > 0.85) and (abs(ring_y[pi]) < 56.0)
        for ti in range(N_TH):
            tn = (ti + 1) % N_TH
            f = bm_rock.faces.new((v_grid[pi][ti], v_grid[pn][ti], v_grid[pn][tn], v_grid[pi][tn]))
            if is_deep_tunnel and (st[ti] > 0.25) and (bio_noise[pi, ti] > 0.66):
                f.material_index = 1
            else:
                f.material_index = 0
            f.smooth = True

    apply_positive_world_box_uv(bm_rock, uv_rock, uv_scale=0.019)
    ao_v = compute_analytical_vertex_ao(bm_rock, iters_triple=(3, 12, 38))
    base_tint = np.array([0.84, 0.89, 0.96], dtype=np.float32)
    frost_tint = np.array([0.96, 1.00, 1.00], dtype=np.float32)
    tunnel_tint = np.array([0.74, 0.82, 0.92], dtype=np.float32)

    shade = np.clip(ao_v * (1.0 - cr_bowl * 0.28 - fissure_m * 0.30) + cr_rim * 0.14, 0.42, 1.00)
    mix_t = int_flat[:, None] * 0.58
    rgb_base = base_tint[None, :] * (1.0 - mix_t) + tunnel_tint[None, :] * mix_t
    rim_ice = np.clip(cr_rim * 0.72 + lip_flat * 0.34 + cleave_m * 0.22, 0.0, 0.78)[:, None]
    vcol = np.clip((rgb_base * (1.0 - rim_ice) + frost_tint[None, :] * rim_ice) * shade[:, None], 0.36, 1.00)

    # B. Sculpted Episode V Exogorth Hero Sub-Mesh
    bm_exo = bmesh.new()
    uv_exo = bm_exo.loops.layers.uv.verify()
    exo_info = _build_exogorth_submesh(bm_exo, uv_exo, mat_hide=0, mat_flesh=1, mat_teeth=2, mat_eye=3)

    # Center BOTH meshes identically at asteroid bounding-box center
    all_rock_pts = np.array([[v.co.x, v.co.y, v.co.z] for v in bm_rock.verts], dtype=np.float32)
    rmin, rmax = all_rock_pts.min(axis=0), all_rock_pts.max(axis=0)
    ctr = 0.5 * (rmin + rmax)
    for bm_sub in (bm_rock, bm_exo):
        for v in bm_sub.verts:
            v.co.x -= float(ctr[0])
            v.co.y -= float(ctr[1])
            v.co.z -= float(ctr[2])

    bcx = BORE_CX - float(ctr[0])
    bcz = BORE_CZ - float(ctr[2])
    comb_pts = np.vstack([
        np.array([[v.co.x, v.co.y, v.co.z] for v in bm_rock.verts], dtype=np.float32),
        np.array([[v.co.x, v.co.y, v.co.z] for v in bm_exo.verts], dtype=np.float32),
    ])
    clear_r_actual = float(np.sqrt((comb_pts[:, 0] - bcx) ** 2 + (comb_pts[:, 2] - bcz) ** 2).min())
    ext_xyz = comb_pts.max(axis=0) - comb_pts.min(axis=0)
    max_diam = float(ext_xyz.max())
    bore_pct = 100.0 * (2.0 * clear_r_actual) / max(1e-4, max_diam)
    print(
        f"    HOTH CAVERN CLEARANCE: bore_diam={2.0*clear_r_actual:.1f}m / max_diam={max_diam:.1f}m "
        f"({bore_pct:.1f}% >= 36% target!) | Exogorth teeth={exo_info['teeth_count']}"
    )

    obj_rock = mark_weighted_creases_and_finalize(
        "HothExogorthCavern_Asteroid", bm_rock, rock_mats, vcol_rgb=vcol, crease_angle_deg=54.0,
    )
    obj_exo = mark_weighted_creases_and_finalize(
        "HothExogorthCavern_Exogorth", bm_exo, exo_mats, vcol_rgb=None, crease_angle_deg=62.0,
    )

    out_glb = out_root / "assets" / "env" / "hoth_exogorth_cavern_asteroid.glb"
    stats = export_glb_and_inspect(
        [obj_rock, obj_exo],
        out_glb,
        extra_meta={
            "key": "hoth_exogorth_cavern",
            "bore_diam_m": round(2.0 * clear_r_actual, 2),
            "bore_pct": round(bore_pct, 1),
            "exogorth": exo_info,
            "bore_center_bl": [round(bcx, 2), 0.0, round(bcz, 2)],
            "exo_focus_bl": [
                round(exo_info["head_world"][0] - float(ctr[0]), 2),
                round(exo_info["head_world"][1] - float(ctr[1]), 2),
                round(exo_info["head_world"][2] - float(ctr[2]), 2),
            ],
        },
        jpeg_quality=76,
    )
    print(f"==> Completed {out_glb.name} in {time.perf_counter() - t0:.1f}s")
    return stats


# ===========================================================================
# 5. ASSET 2: HOTH TWIN-PILLAR ARCH CANYON (assets/env/asteroid_aaa_arch_canyon.glb)
# ===========================================================================

def _add_floating_crag_lobe(
    bm: bmesh.types.BMesh,
    center: Tuple[float, float, float],
    radii: Tuple[float, float, float],
    tilt_deg: Tuple[float, float, float],
    seed: int,
    segs_u: int = 26,
    segs_v: int = 14,
) -> List[bmesh.types.BMVert]:
    cx, cy, cz = center
    rx, ry, rz = radii
    rot = Euler(tuple(math.radians(a) for a in tilt_deg), "XYZ").to_matrix()
    rng = np.random.default_rng(seed)

    planes = []
    for k in range(8):
        ang = (math.tau * k) / 6.0 + float(rng.uniform(-0.32, 0.32))
        nv = Vector((math.cos(ang), math.sin(ang), float(rng.uniform(-0.65, 0.65)))).normalized()
        planes.append((nv, float(rng.uniform(0.60, 0.84))))

    def eval_v(dx: float, dy: float, dz: float) -> Vector:
        v = Vector((dx, dy, dz))
        for pn, pd in planes:
            d = v.dot(pn)
            if d > pd:
                v -= pn * ((d - pd) * 0.92)
        lp = Vector((v.x * rx, v.y * ry, v.z * rz))
        return Vector((cx, cy, cz)) + (rot @ lp)

    rings = []
    verts = []
    for vi in range(1, segs_v):
        phi = -math.pi * 0.5 + math.pi * (vi / float(segs_v))
        cp, sp = math.cos(phi), math.sin(phi)
        row = []
        for ui in range(segs_u):
            th = (math.tau * ui) / float(segs_u)
            v = bm.verts.new(eval_v(cp * math.cos(th), cp * math.sin(th), sp))
            row.append(v)
            verts.append(v)
        rings.append(row)
    vb = bm.verts.new(eval_v(0.0, 0.0, -1.0))
    vt = bm.verts.new(eval_v(0.0, 0.0, 1.0))
    verts.extend([vb, vt])

    for vi in range(len(rings) - 1):
        r0, r1 = rings[vi], rings[vi + 1]
        for ui in range(segs_u):
            un = (ui + 1) % segs_u
            f = bm.faces.new((r0[ui], r0[un], r1[un], r1[ui]))
            f.material_index = 0
            f.smooth = True
    for ui in range(segs_u):
        un = (ui + 1) % segs_u
        fb = bm.faces.new((vb, rings[0][un], rings[0][ui]))
        fb.material_index = 0
        fb.smooth = True
        ft = bm.faces.new((vt, rings[-1][ui], rings[-1][un]))
        ft.material_index = 0
        ft.smooth = True
    return verts


def build_hoth_arch_canyon(out_root: Path, tmp_dir: str) -> Dict[str, object]:
    """
    ASSET 2: assets/env/asteroid_aaa_arch_canyon.glb (~16-22k tris)
    Monumental free-floating twin-pillar fractured asteroid stone bridge / cleft canyon
    arch for high-G Millennium Falcon slalom weaves (central aperture >= 42% of width!).
    Massive bulky cratered twin asteroid flanks + sweeping asymmetric cleaved stone bridge.
    """
    t0 = time.perf_counter()
    print("\n[2/6 HOTH ARCH CANYON] Building ~19.5k-tri monumental twin-pillar stone bridge arch...")
    clear_scene()

    tex_dir = os.path.join(tmp_dir, "tex_hoth_arch")
    rock_p = generate_asteroid_rock_pbr(tex_dir, "hoth_arch_rock", seed=62002, variant="hoth_cold", size=2048)
    mat_rock = make_pbr_mat(
        "HothArch_IronChondrite", rock_p["alb"], rock_p["nrm"], rock_p["orm"],
        use_vcol=True, vcol_name="Col", nrm_strength=1.24,
    )

    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()

    # 1. Massive Continuous Twin-Pillar Stone Bridge Arch Span (128 rings x 54 segs = ~13,824 tris)
    N_SPAN = 128
    N_CROSS = 54

    def arch_path(u: float) -> Vector:
        s = u * 2.0 - 1.0
        x = 76.0 * math.sin(s * math.pi * 0.5) + 4.5 * (s ** 3) + 3.5 * (1.0 - s * s)
        y = -11.0 * (1.0 - u) + 12.0 * u + 9.5 * math.sin(u * math.pi * 1.1 - 0.1)
        if abs(s) > 0.44:
            leg_t = (abs(s) - 0.44) / 0.56
            z = 38.0 - 108.0 * (leg_t ** 1.15) + (6.0 if s < 0 else -4.0) * leg_t
        else:
            b_t = s / 0.44
            z = 38.0 + 16.0 * (1.0 - b_t * b_t) + 4.5 * math.sin((b_t + 0.30) * math.pi * 0.85)
        return Vector((x, y, z))

    centers = [arch_path(i / float(N_SPAN)) for i in range(N_SPAN + 1)]
    rings: List[List[bmesh.types.BMVert]] = []
    for si in range(N_SPAN + 1):
        u = si / float(N_SPAN)
        s = u * 2.0 - 1.0
        p = centers[si]
        p_prev = centers[max(0, si - 1)]
        p_next = centers[min(N_SPAN, si + 1)]
        tang = (p_next - p_prev).normalized()

        ref_y = Vector((0.0, 1.0, 0.0))
        rad_out = ref_y.cross(tang)
        rad_out = rad_out.normalized() if rad_out.length > 1e-4 else Vector((0.0, 0.0, 1.0))
        if rad_out.dot(p - Vector((0.0, 0.0, -20.0))) < 0.0:
            rad_out = -rad_out
        side_y = tang.cross(rad_out).normalized()

        end_taper = math.sin(u * math.pi) ** 0.44
        # Massive bulky twin asteroid monolith flanks (NOT skinny legs!) + dramatic cleft stone bridge
        pillar_bulge = math.exp(-((abs(s) - 0.62) / 0.25) ** 2)
        asym_r = 1.0 + 0.16 * max(0.0, s)
        saddle = -5.0 * math.exp(-((u - 0.39) / 0.07) ** 2) + 6.5 * math.exp(-((u - 0.60) / 0.11) ** 2)

        r_out = (14.5 + 16.5 * pillar_bulge) * end_taper * asym_r
        r_in = (11.0 + 6.5 * pillar_bulge) * end_taper * (0.94 + 0.10 * u)
        r_dep = (18.5 + 22.0 * pillar_bulge) * end_taper * asym_r

        row: List[bmesh.types.BMVert] = []
        for ci in range(N_CROSS):
            a = (math.tau * ci) / float(N_CROSS)
            ca, sa = math.cos(a), math.sin(a)
            rr = (r_out + saddle * (ca ** 1.5)) if ca >= 0.0 else r_in
            facet = 1.0 + 0.15 * math.cos(a * 3.0 + u * 4.5) + 0.09 * math.sin(a * 5.0 - u * 6.5)
            co = p + rad_out * (ca * rr * facet) + side_y * (sa * r_dep * facet)
            row.append(bm.verts.new(co))
        rings.append(row)

    for si in range(N_SPAN):
        r0, r1 = rings[si], rings[si + 1]
        for ci in range(N_CROSS):
            cn = (ci + 1) % N_CROSS
            f = bm.faces.new((r0[ci], r1[ci], r1[cn], r0[cn]))
            f.material_index = 0
            f.smooth = True

    for end_r, tip_off, flip in [
        (rings[0], Vector((-6.0, -3.5, -14.0)), True),
        (rings[-1], Vector((7.0, 4.0, -15.5)), False),
    ]:
        cp = sum((v.co for v in end_r), Vector()) / float(len(end_r)) + tip_off
        vc = bm.verts.new(cp)
        for ci in range(N_CROSS):
            cn = (ci + 1) % N_CROSS
            f = bm.faces.new((vc, end_r[cn], end_r[ci]) if flip else (vc, end_r[ci], end_r[cn]))
            f.material_index = 0
            f.smooth = True

    # 2. Monumental Outer Asteroid Bastion Lobes & Overhanging Prow Crags (~6,200 tris, strictly |X| > 60m!)
    flank_crags = [
        ((-86.0, -12.0, 42.0), (24.0, 28.0, 32.0), (14.0, -20.0, 22.0), 62101),
        ((-88.0, 14.0, -14.0), (26.0, 32.0, 38.0), (-14.0, 12.0, -28.0), 62102),
        ((90.0, 12.0, 36.0), (26.0, 30.0, 34.0), (-12.0, 18.0, -18.0), 62103),
        ((86.0, -16.0, -22.0), (25.0, 30.0, 40.0), (16.0, -12.0, 34.0), 62104),
        ((22.0, 8.0, 60.0), (20.0, 17.0, 16.0), (10.0, -16.0, 18.0), 62105),
        ((-78.0, -20.0, -48.0), (18.0, 22.0, 26.0), (18.0, 12.0, -14.0), 62106),
    ]
    for cpos, rads, tilt, fseed in flank_crags:
        _add_floating_crag_lobe(bm, cpos, rads, tilt, seed=fseed, segs_u=24, segs_v=14)

    # 3. Vectorized Multi-Scale AAA Rock Fractures, Planar Cleavages, Irregular Strata & Craters!
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    bm.verts.ensure_lookup_table()
    pts = np.array([[v.co.x, v.co.y, v.co.z] for v in bm.verts], dtype=np.float32)
    nrms = np.array([[v.normal.x, v.normal.y, v.normal.z] for v in bm.verts], dtype=np.float32)

    p_s = pts * 0.013
    _, ev1 = voronoi_3d_points(pts, 44, seed=62201, scale_box=(1.35, 0.95, 1.15))
    _, ev2 = voronoi_3d_points(pts, 102, seed=62202, scale_box=(1.0, 1.30, 1.05))
    crag1 = fbm_3d(p_s, 2.4, 4, seed=62210, ridged=True)
    crag2 = fbm_3d(p_s, 6.8, 3, seed=62220, ridged=True)
    strata = irregular_strata_relief(pts, seed=62230, scale=0.062, amp=4.4)

    inner_face_damp = np.where((np.abs(pts[:, 0]) < 60.0) & (pts[:, 2] < 32.0), 0.50, 1.0).astype(np.float32)
    disp_rock = (
        (np.sqrt(np.clip(ev1 * 3.0, 0.0, 1.0)) - 0.50) * 9.5
        + (np.sqrt(np.clip(ev2 * 4.0, 0.0, 1.0)) - 0.48) * 4.4
        + (crag1 - 0.46) * 8.5
        + (crag2 - 0.48) * 3.2
        + strata
    ) * inner_face_damp
    pts += nrms * disp_rock[:, None]

    # Sharp diagonal tectonic cleavage facets shearing the massive asteroid flanks!
    for n_raw, dk in [
        ((0.46, -0.78, 0.42), 46.0),
        ((-0.42, 0.80, 0.42), 48.0),
        ((0.88, -0.32, -0.35), 108.0),
        ((-0.88, 0.30, -0.36), 106.0),
    ]:
        nv = np.asarray(n_raw, dtype=np.float32)
        nv /= float(np.linalg.norm(nv))
        ex = (pts @ nv) - dk
        cut = np.maximum(0.0, 0.5 * (ex + np.sqrt(ex * ex + 10.0)) - 1.6)
        pts -= cut[:, None] * nv[None, :] * 0.84

    # 18 Sculpted Impact Craters across the massive twin pillars & stone bridge!
    rng = np.random.default_rng(62300)
    outer_w = np.where((np.abs(pts[:, 0]) > 58.0) | (pts[:, 2] > 40.0), 1.0, 0.20).astype(np.float32)
    crater_specs: List[Tuple[Tuple[float, float, float], float, float, bool]] = [
        ((-92.0, -22.0, 18.0), 25.0, 0.26, True),
        ((96.0, -20.0, 14.0), 26.0, 0.25, True),
        ((-76.0, 32.0, -18.0), 23.0, 0.27, True),
        ((78.0, 32.0, -24.0), 24.0, 0.27, True),
        ((-22.0, -16.0, 48.0), 17.0, 0.26, False),
        ((32.0, 20.0, 52.0), 18.0, 0.26, False),
    ]
    hi_idx = np.where(outer_w > 0.9)[0]
    for k in range(12):
        vi = int(rng.choice(hi_idx))
        rad = float(rng.uniform(8.5, 16.0))
        crater_specs.append((tuple(pts[vi].tolist()), rad, float(rng.uniform(0.26, 0.34)), rad > 13.0))

    cr_disp, cr_bowl, cr_rim = apply_surface_craters(pts, nrms, outer_w, crater_specs, seed=62310)
    pts += nrms * cr_disp[:, None]

    # Strict fly-through aperture guard (>= 46% of total width, solidly above 42%!)
    in_cleft_z = pts[:, 2] < 24.0
    pts[in_cleft_z & (pts[:, 0] < 0.0) & (pts[:, 0] > -50.5), 0] = -50.5
    pts[in_cleft_z & (pts[:, 0] >= 0.0) & (pts[:, 0] < 50.5), 0] = 50.5

    pmin, pmax = pts.min(axis=0), pts.max(axis=0)
    ctr = 0.5 * (pmin + pmax)
    pts -= ctr[None, :]
    for i, v in enumerate(bm.verts):
        v.co = Vector((float(pts[i, 0]), float(pts[i, 1]), float(pts[i, 2])))

    total_w = float(pts[:, 0].max() - pts[:, 0].min())
    z_mid = float(-ctr[2])
    cleft_mask = (pts[:, 2] > z_mid - 38.0) & (pts[:, 2] < z_mid + 20.0)
    left_inner = float(pts[cleft_mask & (pts[:, 0] < 0.0), 0].max())
    right_inner = float(pts[cleft_mask & (pts[:, 0] > 0.0), 0].min())
    clear_w = right_inner - left_inner
    clear_w_pct = 100.0 * clear_w / max(1e-4, total_w)
    bridge_under = float(pts[np.abs(pts[:, 0]) < 26.0, 2].min())
    print(
        f"    HOTH ARCH CLEARANCE: total_W={total_w:.1f}m, clear_W={clear_w:.1f}m "
        f"({clear_w_pct:.1f}% >= 42% target!), bridge_underside_Z={bridge_under:.1f}m"
    )

    apply_positive_world_box_uv(bm, uv, uv_scale=0.020)
    ao_v = compute_analytical_vertex_ao(bm, iters_triple=(3, 12, 34))
    base_tint = np.array([0.84, 0.90, 0.97], dtype=np.float32)
    frost_tint = np.array([0.96, 1.00, 1.00], dtype=np.float32)
    shade = np.clip(ao_v * (1.0 - cr_bowl * 0.28) + cr_rim * 0.14, 0.44, 1.0)
    rim_ice = np.clip(cr_rim * 0.72 + np.clip(crag1 - 0.58, 0.0, 1.0) * 0.65, 0.0, 0.75)[:, None]
    vcol = np.clip((base_tint[None, :] * (1.0 - rim_ice) + frost_tint[None, :] * rim_ice) * shade[:, None], 0.36, 1.0)

    obj = mark_weighted_creases_and_finalize(
        "Asteroid_AAA_ArchCanyon", bm, [mat_rock], vcol_rgb=vcol, crease_angle_deg=50.0,
    )
    out_glb = out_root / "assets" / "env" / "asteroid_aaa_arch_canyon.glb"
    stats = export_glb_and_inspect(
        obj, out_glb,
        extra_meta={"key": "hoth_arch_canyon", "clear_w_m": round(clear_w, 2), "clear_w_pct": round(clear_w_pct, 1)},
        jpeg_quality=78,
    )
    print(f"==> Completed {out_glb.name} in {time.perf_counter() - t0:.1f}s")
    return stats


# ===========================================================================
# 6. ASSET 3: ASTEROID SHATTER CHUNK (assets/env/asteroid_shatter_chunk.glb)
# ===========================================================================

def build_asteroid_shatter_chunk(out_root: Path, tmp_dir: str) -> Dict[str, object]:
    """
    ASSET 3: assets/env/asteroid_shatter_chunk.glb (~650 tris)
    ONE razor-sharp jagged fractured chondrite chunk with an exposed freshly-sheared
    crystalline metallic & glowing-warm dendritic vein fracture plane!
    1K Cycles high-to-low PBR bake using full micro-bump textures (ZERO bullseye rings,
    ZERO blurry vertex blobs!).
    """
    t0 = time.perf_counter()
    print("\n[3/6 ASTEROID SHATTER CHUNK] Sculpting 20k sharp fractured shard -> baking crisp 1K PBR (~650 tris)...")
    clear_scene()

    tex_dir = os.path.join(tmp_dir, "tex_shatter_chunk")
    rock_p = generate_asteroid_rock_pbr(tex_dir, "shatter_outer", seed=63003, variant="hoth_cold", size=1024, save_height=True)
    fr_p = generate_shatter_fracture_plane_pbr(tex_dir, seed=63990, size=1024)

    # 1. Sculpt 20,480-tri Sharp Cleaved Angular Shard (Subd 5 icosphere)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=5, radius=1.0)
    bm.verts.ensure_lookup_table()
    n_v = len(bm.verts)
    dirs = np.array([[v.co.x, v.co.y, v.co.z] for v in bm.verts], dtype=np.float32)
    dirs /= np.maximum(1e-6, np.linalg.norm(dirs, axis=-1, keepdims=True))

    # Dramatic angular jagged wedge-shard silhouette (NOT a round potato!)
    p = np.empty_like(dirs)
    p[:, 0] = dirs[:, 0] * 1.38
    p[:, 1] = dirs[:, 1] * 0.88 + 0.16 * (dirs[:, 0] ** 2 - 0.3)
    p[:, 2] = dirs[:, 2] * 0.94 - 0.22 * dirs[:, 0]

    # 9 Razor-Sharp Outer Tectonic Cleavage Planes creating crisp jagged edges!
    outer_cleaves = [
        ((-0.78, 0.42, 0.46), 0.62),
        ((0.62, 0.68, -0.39), 0.64),
        ((-0.44, -0.58, -0.68), 0.58),
        ((0.28, 0.82, 0.50), 0.65),
        ((-0.88, -0.26, -0.38), 0.68),
        ((0.86, 0.16, 0.48), 0.74),
        ((0.12, -0.22, -0.96), 0.58),
        ((-0.18, 0.24, 0.95), 0.66),
        ((-0.72, -0.64, 0.26), 0.66),
    ]
    for n_raw, dk in outer_cleaves:
        nv = np.asarray(n_raw, dtype=np.float32)
        nv /= float(np.linalg.norm(nv))
        ex = (p @ nv) - dk
        cut = np.maximum(0.0, 0.5 * (ex + np.sqrt(ex * ex + 0.0004)) - 0.010)
        p -= cut[:, None] * nv[None, :] * 0.96

    # HERO FRESHLY-SHEARED FRACTURE PLANE slicing cleanly across front-right-up face!
    hero_n = np.array([0.42, -0.82, 0.39], dtype=np.float32)
    hero_n /= float(np.linalg.norm(hero_n))
    hero_d = 0.36
    ex_h = (p @ hero_n) - hero_d
    cut_h = np.maximum(0.0, 0.5 * (ex_h + np.sqrt(ex_h * ex_h + 0.00025)) - 0.008)
    p -= cut_h[:, None] * hero_n[None, :] * 0.99
    fresh_plane_m = smoothstep(0.008, 0.032, cut_h)

    # Multi-scale jagged Voronoi rock crags on outer crust + stepped cleavage shelves on split face!
    _, ev_s = voronoi_3d_points(p, 38, seed=63101, scale_box=(1.3, 1.0, 1.15))
    crag_o = fbm_3d(p * 2.4, 2.6, 4, seed=63110, ridged=True)
    # Asymmetric stepped planar cleavage ridges across split plane (NO concentric bullseye!)
    step_fr = (fbm_3d(p * 3.4, 2.2, 3, seed=63125, ridged=True) - 0.48) * 0.055

    p_len = np.maximum(1e-4, np.linalg.norm(p, axis=-1, keepdims=True))
    out_d = p / p_len
    outer_disp = ((np.sqrt(np.clip(ev_s * 3.4, 0.0, 1.0)) - 0.50) * 0.14 + (crag_o - 0.46) * 0.11) * (1.0 - fresh_plane_m)
    p += out_d * outer_disp[:, None] + hero_n[None, :] * (step_fr * fresh_plane_m)[:, None]

    # Crisp impact craters on the weathered outer back/flanks
    cr_d, cr_b, _ = apply_surface_craters(
        p, out_d, 1.0 - fresh_plane_m,
        [
            ((-0.60, 0.42, 0.32), 0.34, 0.28, False),
            ((0.32, 0.68, -0.22), 0.28, 0.30, False),
            ((-0.24, -0.32, -0.66), 0.26, 0.30, False),
            ((0.62, 0.18, 0.36), 0.24, 0.32, False),
        ],
        seed=63150,
    )
    p += out_d * cr_d[:, None]

    pmin, pmax = p.min(axis=0), p.max(axis=0)
    p -= (0.5 * (pmin + pmax))[None, :]
    p *= 12.0 / max(1e-4, float((pmax - pmin).max()))

    for i, v in enumerate(bm.verts):
        v.co = Vector((float(p[i, 0]), float(p[i, 1]), float(p[i, 2])))
    ao_hi = compute_analytical_vertex_ao(bm, iters_triple=(3, 12, 32))

    # Assign planar UVs aligned cleanly to the hero fracture plane on high_obj!
    uv_hi = bm.loops.layers.uv.verify()
    t1 = np.cross(hero_n, np.array([0.0, 0.0, 1.0], np.float32))
    t1 /= float(np.linalg.norm(t1))
    t2 = np.cross(hero_n, t1)
    v_t1 = Vector((float(t1[0]), float(t1[1]), float(t1[2])))
    v_t2 = Vector((float(t2[0]), float(t2[1]), float(t2[2])))
    for f in bm.faces:
        for lp in f.loops:
            co = lp.vert.co
            lp[uv_hi].uv = (co.dot(v_t1) * 0.105 + 0.5, co.dot(v_t2) * 0.105 + 0.5)

    me_hi = bpy.data.meshes.new("ShatterChunk_HighMesh")
    bm.to_mesh(me_hi)
    bm.free()
    for poly in me_hi.polygons:
        poly.use_smooth = True

    ca_m = me_hi.color_attributes.new(name="ShardMasks", type="FLOAT_COLOR", domain="POINT")
    m_rgba = np.empty((n_v, 4), dtype=np.float32)
    m_rgba[:, 0] = np.clip(fresh_plane_m, 0.0, 1.0)
    m_rgba[:, 1] = np.clip(cr_b, 0.0, 1.0)
    m_rgba[:, 2] = 0.0
    m_rgba[:, 3] = np.clip(ao_hi * (1.0 - cr_b * 0.26), 0.40, 1.0)
    ca_m.data.foreach_set("color", m_rgba.ravel())

    high_obj = bpy.data.objects.new("ShatterChunk_High", me_hi)
    bpy.context.collection.objects.link(high_obj)

    # High-poly shader blending crisp 1K outer chondrite rock + 1K crystalline sheared fracture plane WITH MICRO-BUMP!
    hmat = bpy.data.materials.new("Mat_ShatterHigh")
    nt = hmat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (0.16, 0.16, 0.16)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    def box_tex(path: str, non_color: bool = False):
        n = nt.nodes.new("ShaderNodeTexImage")
        img = bpy.data.images.load(path, check_existing=False)
        if non_color:
            img.colorspace_settings.name = "Non-Color"
        n.image = img
        n.projection = "BOX"
        n.projection_blend = 0.24
        nt.links.new(mp.outputs["Vector"], n.inputs["Vector"])
        return n

    def uv_tex(path: str, non_color: bool = False):
        n = nt.nodes.new("ShaderNodeTexImage")
        img = bpy.data.images.load(path, check_existing=False)
        if non_color:
            img.colorspace_settings.name = "Non-Color"
        n.image = img
        nt.links.new(tc.outputs["UV"], n.inputs["Vector"])
        return n

    t_alb = box_tex(rock_p["alb"], False)
    t_h = box_tex(rock_p["h"], True)
    t_orm = box_tex(rock_p["orm"], True)
    sep_orm = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(t_orm.outputs["Color"], sep_orm.inputs["Color"])

    f_alb = uv_tex(fr_p["alb"], False)
    f_h = uv_tex(fr_p["h"], True)
    f_rgh = uv_tex(fr_p["rgh"], True)
    f_met = uv_tex(fr_p["met"], True)
    f_emi = uv_tex(fr_p["emi"], False)

    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "ShardMasks"
    sep_m = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(attr.outputs["Color"], sep_m.inputs["Color"])

    # Albedo blend: outer weathered chondrite -> freshly sheared crystalline metallic fracture plane!
    mix_alb = nt.nodes.new("ShaderNodeMix")
    mix_alb.data_type = "RGBA"
    mix_alb.blend_type = "MIX"
    nt.links.new(sep_m.outputs["Red"], mix_alb.inputs["Factor"])
    nt.links.new(t_alb.outputs["Color"], mix_alb.inputs["A"])
    nt.links.new(f_alb.outputs["Color"], mix_alb.inputs["B"])
    nt.links.new(mix_alb.outputs["Result"], bsdf.inputs["Base Color"])

    # Roughness blend
    mix_rgh = nt.nodes.new("ShaderNodeMix")
    mix_rgh.data_type = "FLOAT"
    nt.links.new(sep_m.outputs["Red"], mix_rgh.inputs["Factor"])
    nt.links.new(sep_orm.outputs["Green"], mix_rgh.inputs["A"])
    nt.links.new(f_rgh.outputs["Color"], mix_rgh.inputs["B"])
    nt.links.new(mix_rgh.outputs["Result"], bsdf.inputs["Roughness"])

    # Metallic blend
    mix_met = nt.nodes.new("ShaderNodeMix")
    mix_met.data_type = "FLOAT"
    nt.links.new(sep_m.outputs["Red"], mix_met.inputs["Factor"])
    nt.links.new(sep_orm.outputs["Blue"], mix_met.inputs["A"])
    nt.links.new(f_met.outputs["Color"], mix_met.inputs["B"])
    nt.links.new(mix_met.outputs["Result"], bsdf.inputs["Metallic"])

    # Crisp high-frequency micro-rock + fracture-step Bump baked directly into MikkTSpace Normal!
    mix_h = nt.nodes.new("ShaderNodeMix")
    mix_h.data_type = "FLOAT"
    nt.links.new(sep_m.outputs["Red"], mix_h.inputs["Factor"])
    nt.links.new(t_h.outputs["Color"], mix_h.inputs["A"])
    nt.links.new(f_h.outputs["Color"], mix_h.inputs["B"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.72
    bump.inputs["Distance"].default_value = 0.14
    nt.links.new(mix_h.outputs["Result"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    # Emissive strictly on the freshly shattered fracture plane!
    mix_emi = nt.nodes.new("ShaderNodeMix")
    mix_emi.data_type = "RGBA"
    mix_emi.blend_type = "MIX"
    mix_emi.inputs["A"].default_value = (0.0, 0.0, 0.0, 1.0)
    nt.links.new(sep_m.outputs["Red"], mix_emi.inputs["Factor"])
    nt.links.new(f_emi.outputs["Color"], mix_emi.inputs["B"])
    nt.links.new(mix_emi.outputs["Result"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 1.0

    high_obj.data.materials.append(hmat)

    # 2. Quadric Decimate to ~650 tris + Smart-UV Unwrap
    low_mesh = high_obj.data.copy()
    low_mesh.name = "AsteroidShatterChunk_Mesh"
    low_obj = bpy.data.objects.new("AsteroidShatterChunk", low_mesh)
    bpy.context.collection.objects.link(low_obj)

    bpy.ops.object.select_all(action="DESELECT")
    low_obj.select_set(True)
    bpy.context.view_layer.objects.active = low_obj

    cur_tris = sum(len(pl.vertices) - 2 for pl in low_obj.data.polygons)
    mod = low_obj.modifiers.new("Decimate", "DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = 650.0 / max(1.0, float(cur_tris))
    mod.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=mod.name)

    while low_obj.data.color_attributes:
        low_obj.data.color_attributes.remove(low_obj.data.color_attributes[0])
    while low_obj.data.uv_layers:
        low_obj.data.uv_layers.remove(low_obj.data.uv_layers[0])

    bm_l = bmesh.new()
    bm_l.from_mesh(low_obj.data)
    bmesh.ops.triangulate(bm_l, faces=bm_l.faces)
    bmesh.ops.recalc_face_normals(bm_l, faces=bm_l.faces)
    for e in bm_l.edges:
        if len(e.link_faces) == 2:
            e.smooth = (e.calc_face_angle(0.0) < math.radians(40.0))
    bm_l.to_mesh(low_obj.data)
    bm_l.free()
    for poly in low_obj.data.polygons:
        poly.use_smooth = True

    low_obj.data.uv_layers.new(name="UVMap")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(
        angle_limit=math.radians(56.0),
        island_margin=0.015,
        area_weight=0.0,
        correct_aspect=True,
        scale_to_bounds=True,
    )
    bpy.ops.object.mode_set(mode="OBJECT")

    # 3. Cycles 1K High-to-Low PBR Bake
    B_SZ = 1024
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.samples = 1
    scene.cycles.max_bounces = 1
    scene.cycles.diffuse_bounces = 1

    bk = scene.render.bake
    bk.use_selected_to_active = True
    bk.use_cage = False
    bk.cage_extrusion = 0.70
    bk.max_ray_distance = 2.2
    bk.margin = 14
    bk.margin_type = "EXTEND"
    bk.use_clear = True

    lmat = bpy.data.materials.new("BakeTarget_Shatter")
    lnt = lmat.node_tree
    l_img = lnt.nodes.new("ShaderNodeTexImage")
    lnt.nodes.active = l_img
    low_obj.data.materials.clear()
    low_obj.data.materials.append(lmat)

    def bake_pass(ptype: str, nm: str, non_color: bool = False) -> np.ndarray:
        img = bpy.data.images.new(name=nm, width=B_SZ, height=B_SZ, alpha=False, float_buffer=False)
        if non_color:
            img.colorspace_settings.name = "Non-Color"
        l_img.image = img
        lnt.nodes.active = l_img
        bpy.ops.object.select_all(action="DESELECT")
        high_obj.select_set(True)
        low_obj.select_set(True)
        bpy.context.view_layer.objects.active = low_obj
        if ptype == "DIFFUSE":
            bk.use_pass_direct = False
            bk.use_pass_indirect = False
            bk.use_pass_color = True
        bpy.ops.object.bake(type=ptype)
        px = np.empty(B_SZ * B_SZ * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        arr = px.reshape((B_SZ, B_SZ, 4))[::-1, :, :3].copy()
        bpy.data.images.remove(img)
        return arr

    alb_f = bake_pass("DIFFUSE", "sh_alb", False)
    nrm_f = bake_pass("NORMAL", "sh_nrm", True)
    rgh_f = bake_pass("ROUGHNESS", "sh_rgh", True)
    emi_f = bake_pass("EMIT", "sh_emi", False)

    nt.links.new(mix_met.outputs["Result"], bsdf.inputs["Emission Color"])
    met_f = bake_pass("EMIT", "sh_met", True)
    nt.links.new(attr.outputs["Alpha"], bsdf.inputs["Emission Color"])
    ao_f = bake_pass("EMIT", "sh_ao", True)

    def lin2srgb(a: np.ndarray) -> np.ndarray:
        a = np.clip(a, 0.0, 1.0)
        return np.where(a <= 0.0031308, a * 12.92, 1.055 * np.power(a, 1.0 / 2.4) - 0.055)

    ao_ch = np.clip(ao_f[:, :, 0], 0.38, 1.0)
    alb_s = np.clip(lin2srgb(alb_f) * (0.78 + 0.22 * ao_ch)[:, :, None], 0.05, 0.96)
    emi_s = lin2srgb(emi_f)

    n_vec = nrm_f * 2.0 - 1.0
    bad_n = np.linalg.norm(n_vec, axis=-1) < 0.25
    if np.any(bad_n):
        nrm_f[bad_n] = np.array([0.5, 0.5, 1.0], dtype=np.float32)

    orm_f = np.stack([ao_ch, np.clip(rgh_f[:, :, 0], 0.20, 0.95), np.clip(met_f[:, :, 0], 0.02, 0.92)], axis=-1)

    p_alb = os.path.join(tex_dir, "shatter_baked_alb.jpg")
    p_nrm = os.path.join(tex_dir, "shatter_baked_nrm.jpg")
    p_orm = os.path.join(tex_dir, "shatter_baked_orm.jpg")
    p_emi = os.path.join(tex_dir, "shatter_baked_emi.jpg")
    _save_jpg(np.clip(np.round(alb_s * 255.0), 0, 255).astype(np.uint8), p_alb, 86)
    _save_jpg(np.clip(np.round(nrm_f * 255.0), 0, 255).astype(np.uint8), p_nrm, 86)
    _save_jpg(np.clip(np.round(orm_f * 255.0), 0, 255).astype(np.uint8), p_orm, 84)
    _save_jpg(np.clip(np.round(emi_s * 255.0), 0, 255).astype(np.uint8), p_emi, 86)

    final_mat = make_pbr_mat(
        "AsteroidShatterChunk_Mat", p_alb, p_nrm, p_orm, p_emi,
        nrm_strength=1.22, emi_str=4.2,
    )
    low_obj.data.materials.clear()
    low_obj.data.materials.append(final_mat)

    wn = low_obj.modifiers.new("WeightedNormal", "WEIGHTED_NORMAL")
    wn.mode = "FACE_AREA_WITH_ANGLE"
    wn.weight = 50
    wn.keep_sharp = True

    bpy.data.objects.remove(high_obj, do_unlink=True)

    out_glb = out_root / "assets" / "env" / "asteroid_shatter_chunk.glb"
    stats = export_glb_and_inspect(low_obj, out_glb, extra_meta={"key": "shatter_chunk"}, jpeg_quality=84)
    print(f"==> Completed {out_glb.name} in {time.perf_counter() - t0:.1f}s")
    return stats


# ===========================================================================
# 7. ASSET 4: ASTEROID GRAVEL CLUSTER (assets/env/asteroid_gravel_cluster.glb)
# ===========================================================================

def build_asteroid_gravel_cluster(out_root: Path, tmp_dir: str) -> Dict[str, object]:
    """
    ASSET 4: assets/env/asteroid_gravel_cluster.glb (~900 tris, 1 material / 1 primitive!)
    Sharp multi-rock boulder & sparkling crystalline ice-gravel cluster (9 angular
    cleaved shards) engineered for 2,500-instance MultiMesh fields!
    """
    t0 = time.perf_counter()
    print("\n[4/6 ASTEROID GRAVEL CLUSTER] Building ~900-tri single-material MultiMesh cluster (9 shards)...")
    clear_scene()

    tex_dir = os.path.join(tmp_dir, "tex_gravel_cluster")
    atlas_p = generate_gravel_atlas_pbr(tex_dir, seed=64004)
    mat_grv = make_pbr_mat(
        "AsteroidGravelCluster_Mat", atlas_p["alb"], atlas_p["nrm"], atlas_p["orm"],
        use_vcol=True, vcol_name="Col", nrm_strength=1.18,
    )

    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()

    # 9 distinct sharp cleaved shards (~100 tris each -> 900 tris exact!):
    # 6 dark weathered chondrite micro-boulders/flakes + 3 bright sparkling space-ice shards!
    shard_specs = [
        ((-1.2, -0.6, 0.5),   (4.4, 3.0, 2.5),  (18, -24, 34),  False, 64101),
        ((6.4, -3.2, -2.0),   (3.4, 2.4, 2.9),  (-32, 16, 58),  False, 64102),
        ((-7.0, 3.8, -3.4),   (3.1, 2.2, 2.0),  (42, 28, -18),  False, 64103),
        ((3.8, 5.2, 4.2),     (2.9, 2.0, 2.3),  (-14, -44, 72), True,  64104),
        ((-4.8, -5.8, 4.0),   (2.8, 1.9, 2.5),  (28, -16, -54), True,  64105),
        ((2.2, -6.8, 3.4),    (2.4, 1.6, 1.5),  (-46, 36, 12),  False, 64106),
        ((-8.2, -1.5, -4.8),  (2.3, 1.5, 1.9),  (12, 52, -36),  False, 64107),
        ((8.0, 2.2, 1.6),     (2.5, 1.8, 2.1),  (-22, -28, 48), True,  64108),
        ((-1.0, 7.2, -5.2),   (2.5, 1.7, 1.6),  (54, -18, 24),  False, 64109),
    ]

    v_is_ice: List[bool] = []
    for cpos, sc, rdeg, is_ice, sseed in shard_specs:
        rng = np.random.default_rng(sseed)
        bm_s = bmesh.new()
        bmesh.ops.create_icosphere(bm_s, subdivisions=3, radius=1.0)
        bm_s.verts.ensure_lookup_table()
        pts_s = np.array([[v.co.x, v.co.y, v.co.z] for v in bm_s.verts], dtype=np.float32)

        for k in range(6):
            nv = rng.normal(0.0, 1.0, size=3).astype(np.float32)
            nv /= max(1e-5, float(np.linalg.norm(nv)))
            dk = float(rng.uniform(0.46, 0.72))
            ex = (pts_s @ nv) - dk
            cut = np.maximum(0.0, ex)
            pts_s -= cut[:, None] * nv[None, :] * 0.92

        cr = fbm_3d(pts_s * 2.4, 2.2, 3, seed=sseed + 17, ridged=True)
        pts_s *= (0.86 + 0.28 * cr)[:, None]

        rot = Euler(tuple(math.radians(a) for a in rdeg), "XYZ").to_matrix()
        rot_np = np.array(rot, dtype=np.float32)
        sc_np = np.asarray(sc, dtype=np.float32)
        ctr_np = np.asarray(cpos, dtype=np.float32)
        pts_s = (pts_s * sc_np[None, :]) @ rot_np.T + ctr_np[None, :]

        for i, v in enumerate(bm_s.verts):
            v.co = Vector((float(pts_s[i, 0]), float(pts_s[i, 1]), float(pts_s[i, 2])))
        bmesh.ops.recalc_face_normals(bm_s, faces=bm_s.faces)

        me_t = bpy.data.meshes.new(f"tmp_sh_{sseed}")
        bm_s.to_mesh(me_t)
        bm_s.free()
        ob_t = bpy.data.objects.new(f"tmp_sh_{sseed}", me_t)
        bpy.context.collection.objects.link(ob_t)
        bpy.ops.object.select_all(action="DESELECT")
        ob_t.select_set(True)
        bpy.context.view_layer.objects.active = ob_t
        md = ob_t.modifiers.new("Dec", "DECIMATE")
        md.decimate_type = "COLLAPSE"
        md.ratio = 100.0 / 320.0
        md.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=md.name)

        me_t = ob_t.data
        v_map = {}
        for v in me_t.vertices:
            nv_bm = bm.verts.new(v.co.copy())
            v_map[v.index] = nv_bm
            v_is_ice.append(is_ice)
        new_faces = []
        for poly in me_t.polygons:
            try:
                f = bm.faces.new([v_map[vi] for vi in poly.vertices])
                f.material_index = 0
                f.smooth = True
                new_faces.append(f)
            except ValueError:
                continue

        u_band = (0.55, 0.96) if is_ice else (0.04, 0.45)
        apply_positive_world_box_uv(bm, uv, uv_scale=0.12, faces=new_faces, u_clamp=u_band)

        bpy.data.objects.remove(ob_t, do_unlink=True)
        bpy.data.meshes.remove(me_t, do_unlink=True)

    bm.verts.ensure_lookup_table()
    all_p = np.array([[v.co.x, v.co.y, v.co.z] for v in bm.verts], dtype=np.float32)
    ctr = 0.5 * (all_p.min(axis=0) + all_p.max(axis=0))
    for v in bm.verts:
        v.co -= Vector((float(ctr[0]), float(ctr[1]), float(ctr[2])))

    ao_v = compute_analytical_vertex_ao(bm, iters_triple=(2, 6, 14))
    vcol = np.empty((len(bm.verts), 3), dtype=np.float32)
    for i, ice_flag in enumerate(v_is_ice):
        base = np.array([0.96, 1.00, 1.00], np.float32) if ice_flag else np.array([0.84, 0.88, 0.92], np.float32)
        vcol[i] = np.clip(base * (0.64 + 0.36 * ao_v[i]), 0.48, 1.0)

    obj = mark_weighted_creases_and_finalize(
        "AsteroidGravelCluster", bm, [mat_grv], vcol_rgb=vcol, crease_angle_deg=38.0,
    )
    out_glb = out_root / "assets" / "env" / "asteroid_gravel_cluster.glb"
    stats = export_glb_and_inspect(
        obj, out_glb, extra_meta={"key": "gravel_cluster", "shard_count": len(shard_specs)}, jpeg_quality=82,
    )
    print(f"==> Completed {out_glb.name} in {time.perf_counter() - t0:.1f}s")
    return stats


# ===========================================================================
# 8. ASSET 5: GEONOSIS RING TUNNEL ASTEROID (assets/env/geonosis_ring_tunnel_asteroid.glb)
# ===========================================================================

def build_geonosis_ring_tunnel(out_root: Path, tmp_dir: str) -> Dict[str, object]:
    """
    ASSET 5: assets/env/geonosis_ring_tunnel_asteroid.glb (~26-32k tris)
    Episode II Geonosis Asteroid Ring iconic elongated craggy hollow canyon-tunnel
    asteroid (Obi-Wan Delta-7 vs Jango Slave I chase!):
      - Dramatic asymmetric jagged rocky crag shell (ZERO rigatoni-pipe look!)
      - Shattered jagged funnel entry crater & cleaved exit maw
      - 4 REAL perforated diagonal tectonic light-slits bridged by thick beveled
        rock wall reveals so golden Geonosis sunlight shafts slash across the interior!
      - Clear unobstructed fly-through bore >= 38% of cross-sectional diameter along glTF Z
      - Warm ochre-umber / terracotta chondrite + gleaming golden silicate veins PBR!
    """
    t0 = time.perf_counter()
    print("\n[5/6 GEONOSIS RING TUNNEL ASTEROID] Building ~29.5k-tri jagged canyon tunnel + 4 light-slits...")
    clear_scene()

    tex_dir = os.path.join(tmp_dir, "tex_geonosis_tunnel")
    rock_p = generate_asteroid_rock_pbr(tex_dir, "geonosis_tunnel_rock", seed=65005, variant="geonosis_warm", size=2048)
    mat_rock = make_pbr_mat(
        "GeonosisRingTunnel_OchreChondrite", rock_p["alb"], rock_p["nrm"], rock_p["orm"],
        use_vcol=True, vcol_name="Col", nrm_strength=1.26,
    )

    N_LEN = 82
    N_TH = 78
    N_LIP_F = 12
    N_LIP_R = 10
    BORE_R_MIN = 31.5  # 63m bore inside ~156m cross-diam -> ~40.4% (>= 38%!)

    thetas = np.linspace(0.0, math.tau, N_TH, endpoint=False, dtype=np.float32)
    ct = np.cos(thetas)
    st = np.sin(thetas)

    ext_pts = np.zeros((N_LEN, N_TH, 3), dtype=np.float32)
    int_pts = np.zeros((N_LEN, N_TH, 3), dtype=np.float32)

    for i in range(N_LEN):
        u = i / float(N_LEN - 1)
        y = -96.0 + 192.0 * u
        # Wild asymmetric Episode II craggy boulder-titan barrel (heavy jagged diagonal ridges & fins!)
        bulge = 0.80 + 0.28 * (math.sin(u * math.pi) ** 0.68) + 0.10 * math.sin(u * math.pi * 2.6 - 0.5)
        # Bold protruding diagonal crag fins along the outer shell so silhouette is fiercely jagged!
        fin1 = 15.0 * np.exp(-((np.arctan2(np.sin(thetas - (2.4 + u * 0.7)), np.cos(thetas - (2.4 + u * 0.7))) / 0.42) ** 2)) * math.sin(u * math.pi)
        fin2 = 13.0 * np.exp(-((np.arctan2(np.sin(thetas - (-1.1 - u * 0.6)), np.cos(thetas - (-1.1 - u * 0.6))) / 0.45) ** 2)) * math.sin(u * math.pi)
        fin_asym = (
            1.0
            + 0.16 * np.cos(thetas * 2.0 + u * 2.4 - 0.4)
            + 0.12 * np.sin(thetas * 3.0 - u * 3.2 + 0.8)
            + 0.08 * np.cos(thetas * 5.0 + 0.5)
        )
        rx_o = 62.0 * bulge * fin_asym + fin1
        rz_o = 57.0 * bulge * fin_asym + fin2
        cx_o = 5.5 * math.sin(u * math.pi * 1.25 - 0.3)
        cz_o = -4.0 * math.cos(u * math.pi * 0.95)

        ext_pts[i, :, 0] = cx_o + ct * rx_o
        ext_pts[i, :, 1] = y
        ext_pts[i, :, 2] = cz_o + st * rz_o

        in_flare = 1.0 + 0.15 * math.exp(-((u / 0.14) ** 2)) + 0.09 * math.sin(u * math.pi)
        in_rib = 1.0 + 0.06 * np.cos(thetas * 4.0 + u * 6.0)
        int_pts[i, :, 0] = ct * (35.5 * in_flare * in_rib)
        int_pts[i, :, 1] = y
        int_pts[i, :, 2] = st * (33.5 * in_flare * in_rib)

    lip_f_pts = np.zeros((N_LIP_F - 1, N_TH, 3), dtype=np.float32)
    lip_r_pts = np.zeros((N_LIP_R - 1, N_TH, 3), dtype=np.float32)

    def sculpt_shell(arr: np.ndarray, is_ext: bool) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        sh = arr.shape
        pf = arr.reshape(-1, 3).copy()
        rn = np.stack([pf[:, 0], np.zeros(len(pf), np.float32), pf[:, 2]], axis=-1)
        rn /= np.maximum(1e-4, np.linalg.norm(rn, axis=-1, keepdims=True))
        if not is_ext:
            rn = -rn

        ps = pf * 0.013
        _, ev1 = voronoi_3d_points(pf, 40, seed=65101 + (0 if is_ext else 50), scale_box=(1.1, 1.85, 1.0))
        _, ev2 = voronoi_3d_points(pf, 94, seed=65102 + (0 if is_ext else 50), scale_box=(1.3, 1.4, 1.15))
        cr1 = fbm_3d(ps, 2.5, 4, seed=65110, ridged=True)
        cr2 = fbm_3d(ps, 7.0, 3, seed=65120, ridged=True)
        strata = irregular_strata_relief(pf, seed=65130, scale=0.056, amp=(4.8 if is_ext else 2.8))

        ribs = 0.0
        if not is_ext:
            rb = np.sin(pf[:, 1] * 0.16 + fbm_3d(ps, 2.0, 2, seed=65140) * 2.5) * 0.5 + 0.5
            ribs = (np.power(rb, 2.8) - 0.30) * 4.2

        amp = 1.05 if is_ext else 0.52
        disp = (
            (np.sqrt(np.clip(ev1 * 3.0, 0.0, 1.0)) - 0.50) * 10.5
            + (np.sqrt(np.clip(ev2 * 4.0, 0.0, 1.0)) - 0.48) * 4.4
            + (cr1 - 0.46) * 9.2
            + (cr2 - 0.48) * 3.2
            + strata
        ) * amp + ribs
        pf += rn * disp[:, None]

        bowl_m = np.zeros(len(pf), dtype=np.float32)
        rim_m = np.zeros(len(pf), dtype=np.float32)
        if is_ext:
            # Bold planar tectonic cleavage facets shearing flat rock cliffs along exterior!
            for n_raw, dk in [
                ((0.76, -0.22, 0.61), 62.0),
                ((-0.78, 0.18, 0.60), 61.0),
                ((0.42, 0.25, -0.87), 57.0),
                ((-0.54, -0.28, -0.79), 58.0),
                ((0.88, 0.34, -0.32), 66.0),
                ((-0.86, -0.32, 0.38), 66.0),
            ]:
                nv = np.asarray(n_raw, dtype=np.float32)
                nv /= float(np.linalg.norm(nv))
                ex = (pf @ nv) - dk
                cut = np.maximum(0.0, 0.5 * (ex + np.sqrt(ex * ex + 10.0)) - 1.6)
                pf -= cut[:, None] * nv[None, :] * 0.84

            # 24 sculpted warm Geonosis impact craters with sharp polygonal rims!
            rng_c = np.random.default_rng(65200)
            c_specs: List[Tuple[Tuple[float, float, float], float, float, bool]] = [
                ((62.0, -46.0, 26.0), 24.0, 0.25, True),
                ((-60.0, -28.0, 34.0), 26.0, 0.25, True),
                ((56.0, 24.0, -34.0), 24.0, 0.26, True),
                ((-58.0, 44.0, -26.0), 22.0, 0.26, True),
                ((14.0, -10.0, 60.0), 26.0, 0.25, True),
                ((-16.0, 38.0, 56.0), 23.0, 0.26, True),
            ]
            for k in range(18):
                vi = int(rng_c.integers(0, len(pf)))
                rad = float(rng_c.uniform(10.0, 19.0) if k < 7 else rng_c.uniform(6.0, 11.0))
                c_specs.append((tuple(pf[vi].tolist()), rad, float(rng_c.uniform(0.25, 0.33)), rad > 14.0))
            ew = smoothstep(-96.0, -78.0, pf[:, 1]) * (1.0 - smoothstep(78.0, 96.0, pf[:, 1]))
            cd, bowl_m, rim_m = apply_surface_craters(pf, rn, ew, c_specs, seed=65220)
            pf += rn * cd[:, None]
        else:
            rb_xy = np.sqrt(pf[:, 0] ** 2 + pf[:, 2] ** 2)
            push = rb_xy < BORE_R_MIN
            if np.any(push):
                sr = np.maximum(1e-4, rb_xy[push])
                pf[push, 0] = (pf[push, 0] / sr) * BORE_R_MIN
                pf[push, 2] = (pf[push, 2] / sr) * BORE_R_MIN

        return pf.reshape(sh), bowl_m.reshape(sh[:2]), rim_m.reshape(sh[:2])

    ext_pts, ext_bowl, ext_rim = sculpt_shell(ext_pts, is_ext=True)
    int_pts, _, _ = sculpt_shell(int_pts, is_ext=False)

    # Guarantee minimum solid rock wall thickness >= 15m everywhere!
    r_ext_xy = np.sqrt(ext_pts[:, :, 0] ** 2 + ext_pts[:, :, 2] ** 2)
    r_int_xy = np.sqrt(int_pts[:, :, 0] ** 2 + int_pts[:, :, 2] ** 2)
    thin = r_ext_xy < (r_int_xy + 15.0)
    if np.any(thin):
        scale_t = (r_int_xy[thin] + 15.0) / np.maximum(1e-4, r_ext_xy[thin])
        ext_pts[thin, 0] *= scale_t
        ext_pts[thin, 2] *= scale_t

    # Jagged shattered funnel entry crater & cleaved exit maw smoothly matched to sculpted barrel ends!
    for k in range(1, N_LIP_F):
        u = k / float(N_LIP_F)
        ang = u * math.pi
        blend = 0.5 * (1.0 + math.cos(ang))
        teeth = (11.5 * np.sin(thetas * 3.0 + 0.4) + 7.0 * np.cos(thetas * 7.0 - 0.6)) * math.sin(ang)
        ejecta_flare = 11.0 * math.exp(-((u - 0.28) / 0.16) ** 2)
        base_p = ext_pts[0] * blend + int_pts[0] * (1.0 - blend)
        lip_f_pts[k - 1, :, 0] = base_p[:, 0] + ct * (ejecta_flare + teeth * 0.44)
        lip_f_pts[k - 1, :, 1] = base_p[:, 1] - 23.0 * math.sin(ang) + teeth * 0.65
        lip_f_pts[k - 1, :, 2] = base_p[:, 2] + st * (ejecta_flare + teeth * 0.44)
        rf = np.sqrt(lip_f_pts[k - 1, :, 0] ** 2 + lip_f_pts[k - 1, :, 2] ** 2)
        pf_m = rf < BORE_R_MIN
        if np.any(pf_m):
            lip_f_pts[k - 1, pf_m, 0] = (lip_f_pts[k - 1, pf_m, 0] / np.maximum(1e-4, rf[pf_m])) * BORE_R_MIN
            lip_f_pts[k - 1, pf_m, 2] = (lip_f_pts[k - 1, pf_m, 2] / np.maximum(1e-4, rf[pf_m])) * BORE_R_MIN

    for k in range(1, N_LIP_R):
        u = k / float(N_LIP_R)
        ang = u * math.pi
        blend = 0.5 * (1.0 + math.cos(ang))
        teeth = (9.5 * np.cos(thetas * 4.0 - 0.3) + 6.0 * np.sin(thetas * 6.0 + 0.9)) * math.sin(ang)
        base_p = ext_pts[-1] * blend + int_pts[-1] * (1.0 - blend)
        lip_r_pts[k - 1, :, 0] = base_p[:, 0] + ct * (6.2 * math.sin(ang) + teeth * 0.38)
        lip_r_pts[k - 1, :, 1] = base_p[:, 1] + 21.0 * math.sin(ang) + teeth * 0.65
        lip_r_pts[k - 1, :, 2] = base_p[:, 2] + st * (6.2 * math.sin(ang) + teeth * 0.38)
        rr = np.sqrt(lip_r_pts[k - 1, :, 0] ** 2 + lip_r_pts[k - 1, :, 2] ** 2)
        pr_m = rr < BORE_R_MIN
        if np.any(pr_m):
            lip_r_pts[k - 1, pr_m, 0] = (lip_r_pts[k - 1, pr_m, 0] / np.maximum(1e-4, rr[pr_m])) * BORE_R_MIN
            lip_r_pts[k - 1, pr_m, 2] = (lip_r_pts[k - 1, pr_m, 2] / np.maximum(1e-4, rr[pr_m])) * BORE_R_MIN

    # 4 Dramatic Longer/Wider Perforated Diagonal Tectonic Light-Slits!
    slit_mask = np.zeros((N_LEN - 1, N_TH), dtype=bool)
    slit_defs = [
        (9, 32, int(N_TH * 0.10), +0.24, 3),    # Slit 1: Wide Front-Upper-Right Diagonal Sunlight Rift
        (22, 48, int(N_TH * 0.38), -0.20, 3),   # Slit 2: Wide Mid-Upper-Left Skylight Cleft
        (42, 65, int(N_TH * 0.01), +0.18, 2),   # Slit 3: Mid-Right Flank Light-Slit
        (50, 72, int(N_TH * 0.24), -0.16, 3),   # Slit 4: Rear-Dorsal Shattered Skylight
    ]
    for i0, i1, jc0, slope, hw in slit_defs:
        span = max(1, i1 - i0)
        for i in range(i0, i1 + 1):
            t_s = (i - i0) / float(span)
            w_cur = max(1, int(round((hw + 0.5) * (math.sin(t_s * math.pi) ** 0.55))))
            jc = int(round(jc0 + slope * (i - i0)))
            for dj in range(-w_cur, w_cur + 1):
                slit_mask[i, (jc + dj) % N_TH] = True

    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()

    v_ext = [[bm.verts.new(Vector((float(ext_pts[i, j, 0]), float(ext_pts[i, j, 1]), float(ext_pts[i, j, 2])))) for j in range(N_TH)] for i in range(N_LEN)]
    v_int = [[bm.verts.new(Vector((float(int_pts[i, j, 0]), float(int_pts[i, j, 1]), float(int_pts[i, j, 2])))) for j in range(N_TH)] for i in range(N_LEN)]
    v_lf = [[bm.verts.new(Vector((float(lip_f_pts[k, j, 0]), float(lip_f_pts[k, j, 1]), float(lip_f_pts[k, j, 2])))) for j in range(N_TH)] for k in range(N_LIP_F - 1)]
    v_lr = [[bm.verts.new(Vector((float(lip_r_pts[k, j, 0]), float(lip_r_pts[k, j, 1]), float(lip_r_pts[k, j, 2])))) for j in range(N_TH)] for k in range(N_LIP_R - 1)]

    v_kind: Dict[bmesh.types.BMVert, Tuple[int, float, float]] = {}
    for i in range(N_LEN):
        for j in range(N_TH):
            v_kind[v_ext[i][j]] = (0, float(ext_bowl[i, j]), float(ext_rim[i, j]))
            v_kind[v_int[i][j]] = (1, 0.0, 0.0)
    for k in range(N_LIP_F - 1):
        for j in range(N_TH):
            v_kind[v_lf[k][j]] = (3, 0.0, 0.55 * math.sin((k + 1) * math.pi / N_LIP_F))
    for k in range(N_LIP_R - 1):
        for j in range(N_TH):
            v_kind[v_lr[k][j]] = (3, 0.0, 0.45 * math.sin((k + 1) * math.pi / N_LIP_R))

    for i in range(N_LEN - 1):
        for j in range(N_TH):
            if slit_mask[i, j]:
                continue
            jn = (j + 1) % N_TH
            fe = bm.faces.new((v_ext[i][j], v_ext[i + 1][j], v_ext[i + 1][jn], v_ext[i][jn]))
            fe.material_index = 0
            fe.smooth = True
            fi = bm.faces.new((v_int[i][j], v_int[i][jn], v_int[i + 1][jn], v_int[i + 1][j]))
            fi.material_index = 0
            fi.smooth = True

    front_chain = [v_ext[0]] + v_lf + [v_int[0]]
    for k in range(len(front_chain) - 1):
        r0, r1 = front_chain[k], front_chain[k + 1]
        for j in range(N_TH):
            jn = (j + 1) % N_TH
            f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            f.material_index = 0
            f.smooth = True

    rear_chain = [v_ext[-1]] + v_lr + [v_int[-1]]
    for k in range(len(rear_chain) - 1):
        r0, r1 = rear_chain[k], rear_chain[k + 1]
        for j in range(N_TH):
            jn = (j + 1) % N_TH
            f = bm.faces.new((r0[j], r1[j], r1[jn], r0[jn]))
            f.material_index = 0
            f.smooth = True

    boundary_edges: List[Tuple[Tuple[int, int], Tuple[int, int]]] = []
    for i in range(N_LEN - 1):
        for j in range(N_TH):
            if not slit_mask[i, j]:
                continue
            jn = (j + 1) % N_TH
            jm = (j - 1) % N_TH
            if i == 0 or not slit_mask[i - 1, j]:
                boundary_edges.append(((i, j), (i, jn)))
            if i == N_LEN - 2 or not slit_mask[i + 1, j]:
                boundary_edges.append(((i + 1, jn), (i + 1, j)))
            if not slit_mask[i, jm]:
                boundary_edges.append(((i + 1, j), (i, j)))
            if not slit_mask[i, jn]:
                boundary_edges.append(((i, jn), (i + 1, jn)))

    N_WALL_MID = 3
    slit_chains: Dict[Tuple[int, int], List[bmesh.types.BMVert]] = {}
    rng_sl = np.random.default_rng(65550)
    for ua, ub in boundary_edges:
        for uv_key in (ua, ub):
            if uv_key in slit_chains:
                continue
            ii, jj = uv_key
            va = v_ext[ii][jj]
            vb = v_int[ii][jj]
            chain = [va]
            for s_step in range(1, N_WALL_MID + 1):
                tf = s_step / float(N_WALL_MID + 1)
                co = va.co.lerp(vb.co, tf)
                co.y += math.sin(co.z * 0.35 + co.y * 0.12) * 1.45 * math.sin(tf * math.pi)
                co.z += float(rng_sl.uniform(-0.85, 0.85)) * math.sin(tf * math.pi)
                vm = bm.verts.new(co)
                v_kind[vm] = (2, 0.0, 0.45 * (1.0 - tf))
                chain.append(vm)
            chain.append(vb)
            slit_chains[uv_key] = chain

    slit_wall_faces = 0
    for ua, ub in boundary_edges:
        ca = slit_chains[ua]
        cb = slit_chains[ub]
        for k in range(len(ca) - 1):
            try:
                f = bm.faces.new((ca[k], cb[k], cb[k + 1], ca[k + 1]))
                f.material_index = 0
                f.smooth = True
                slit_wall_faces += 1
            except ValueError:
                continue

    loose_vs = [v for v in bm.verts if not v.link_faces]
    if loose_vs:
        bmesh.ops.delete(bm, geom=loose_vs, context="VERTS")

    bm.verts.ensure_lookup_table()
    bm.verts.index_update()
    all_p = np.array([[v.co.x, v.co.y, v.co.z] for v in bm.verts], dtype=np.float32)
    ctr = 0.5 * (all_p.min(axis=0) + all_p.max(axis=0))
    for v in bm.verts:
        v.co -= Vector((float(ctr[0]), float(ctr[1]), float(ctr[2])))
    all_p -= ctr[None, :]

    cx_b, cz_b = -float(ctr[0]), -float(ctr[2])
    clear_r = float(np.sqrt((all_p[:, 0] - cx_b) ** 2 + (all_p[:, 2] - cz_b) ** 2).min())
    ext_x = float(all_p[:, 0].max() - all_p[:, 0].min())
    ext_y = float(all_p[:, 1].max() - all_p[:, 1].min())
    ext_z = float(all_p[:, 2].max() - all_p[:, 2].min())
    cross_diam = 0.5 * (ext_x + ext_z)
    bore_pct = 100.0 * (2.0 * clear_r) / max(1e-4, cross_diam)
    print(
        f"    GEONOSIS TUNNEL CLEARANCE: bore_diam={2.0*clear_r:.1f}m / cross_diam={cross_diam:.1f}m "
        f"({bore_pct:.1f}% >= 38% target!), length={ext_y:.1f}m, slit_wall_quads={slit_wall_faces}"
    )

    apply_positive_world_box_uv(bm, uv, uv_scale=0.019)
    ao_v = compute_analytical_vertex_ao(bm, iters_triple=(3, 12, 34))

    vcol = np.ones((len(bm.verts), 3), dtype=np.float32)
    c_ext = np.array([0.96, 0.90, 0.82], dtype=np.float32)
    c_int = np.array([0.84, 0.74, 0.62], dtype=np.float32)
    c_slit = np.array([1.00, 0.96, 0.86], dtype=np.float32)
    c_rim = np.array([1.00, 0.96, 0.86], dtype=np.float32)
    for i, v in enumerate(bm.verts):
        kind, bm_c, rm_c = v_kind.get(v, (0, 0.0, 0.0))
        base = c_ext if kind == 0 else (c_int if kind == 1 else (c_slit if kind == 2 else c_rim))
        sh = max(0.44, min(1.00, float(ao_v[i]) * (1.0 - bm_c * 0.28) + rm_c * 0.14))
        vcol[i] = np.clip((base * (1.0 - rm_c * 0.45) + c_rim * (rm_c * 0.45)) * sh, 0.36, 1.0)

    obj = mark_weighted_creases_and_finalize(
        "GeonosisRingTunnelAsteroid", bm, [mat_rock], vcol_rgb=vcol, crease_angle_deg=50.0,
    )
    out_glb = out_root / "assets" / "env" / "geonosis_ring_tunnel_asteroid.glb"
    stats = export_glb_and_inspect(
        obj, out_glb,
        extra_meta={
            "key": "geonosis_ring_tunnel",
            "bore_diam_m": round(2.0 * clear_r, 2),
            "cross_diam_m": round(cross_diam, 2),
            "bore_pct": round(bore_pct, 1),
            "slit_count": len(slit_defs),
            "slit_wall_quads": slit_wall_faces,
        },
        jpeg_quality=78,
    )
    print(f"==> Completed {out_glb.name} in {time.perf_counter() - t0:.1f}s")
    return stats


# ===========================================================================
# 9. ASSET 6: GEONOSIS RING SPIRE ARCH (assets/env/geonosis_ring_spire_arch.glb)
# ===========================================================================

def _add_razor_cleaved_spire(
    bm: bmesh.types.BMesh,
    center_xy: Tuple[float, float],
    z_bot: float,
    z_top: float,
    rx_mid: float,
    ry_mid: float,
    lean_xy: Tuple[float, float],
    yaw_deg: float,
    seed: int,
    n_rings: int = 36,
    n_segs: int = 38,
) -> List[bmesh.types.BMVert]:
    ox, oy = center_xy
    lx, ly = lean_xy
    rot = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
    rng = np.random.default_rng(seed)

    n_lobes = 7
    l_ang = [float(k) * (math.tau / n_lobes) + float(rng.uniform(-0.22, 0.22)) for k in range(n_lobes)]
    l_rad = [float(rng.uniform(0.66, 1.34)) for _ in range(n_lobes)]

    def sharp_facet_r(ang: float) -> float:
        a = ang % math.tau
        for k in range(n_lobes):
            a0 = l_ang[k] % math.tau
            a1 = l_ang[(k + 1) % n_lobes] % math.tau
            da = (a1 - a0) % math.tau
            dt = (a - a0) % math.tau
            if dt <= da + 1e-5:
                f = dt / max(1e-5, da)
                p0 = Vector((l_rad[k] * math.cos(a0), l_rad[k] * math.sin(a0)))
                p1 = Vector((l_rad[(k + 1) % n_lobes] * math.cos(a1), l_rad[(k + 1) % n_lobes] * math.sin(a1)))
                return p0.lerp(p1, f).length
        return 1.0

    rings = []
    verts = []
    for zi in range(1, n_rings):
        t = zi / float(n_rings)
        z = z_bot + (z_top - z_bot) * t
        prof = (math.sin(t * math.pi) ** 0.58) * (1.0 + 0.20 * math.sin(t * math.pi * 2.0 - 0.5))
        # Dramatic curved tectonic cant (so spires sweep dynamically outward/upward, NEVER a straight goalpost!)
        curve_x = lx * (t - 0.45) + (1.0 if lx > 0 else -1.0) * 9.0 * ((t - 0.45) ** 2)
        curve_y = ly * (t - 0.50)
        cx = ox + curve_x
        cy = oy + curve_y
        row = []
        for si in range(n_segs):
            a = (math.tau * si) / float(n_segs)
            fr = sharp_facet_r(a + t * 0.26)
            lp = rot @ Vector((math.cos(a) * rx_mid * prof * fr, math.sin(a) * ry_mid * prof * fr, 0.0))
            v = bm.verts.new(Vector((cx + lp.x, cy + lp.y, z)))
            row.append(v)
            verts.append(v)
        rings.append(row)

    v_bot = bm.verts.new(Vector((ox - lx * 0.55, oy - ly * 0.55, z_bot - 6.0)))
    v_top = bm.verts.new(Vector((ox + lx * 0.65, oy + ly * 0.55, z_top + 7.0)))
    verts.extend([v_bot, v_top])

    for zi in range(len(rings) - 1):
        r0, r1 = rings[zi], rings[zi + 1]
        for si in range(n_segs):
            sn = (si + 1) % n_segs
            f = bm.faces.new((r0[si], r0[sn], r1[sn], r1[si]))
            f.material_index = 0
            f.smooth = True
    for si in range(n_segs):
        sn = (si + 1) % n_segs
        fb = bm.faces.new((v_bot, rings[0][sn], rings[0][si]))
        fb.material_index = 0
        fb.smooth = True
        ft = bm.faces.new((v_top, rings[-1][si], rings[-1][sn]))
        ft.material_index = 0
        ft.smooth = True
    return verts


def build_geonosis_ring_spire_arch(out_root: Path, tmp_dir: str) -> Dict[str, object]:
    """
    ASSET 6: assets/env/geonosis_ring_spire_arch.glb (~16-20k tris)
    Dramatically canted razor-cleaved twin ochre/iron planetary ring monolith spires
    joined by a bold asymmetric sweeping fractured rock span arch (fly-through clearance
    >= 45% of width!). Warm Geonosis ring chondrite + shimmering pale ice-vein PBR.
    """
    t0 = time.perf_counter()
    print("\n[6/6 GEONOSIS RING SPIRE ARCH] Building ~18k-tri canted razor-cleaved monolith arch...")
    clear_scene()

    tex_dir = os.path.join(tmp_dir, "tex_geonosis_spire_arch")
    rock_p = generate_asteroid_rock_pbr(tex_dir, "geonosis_spire_ice", seed=66006, variant="geonosis_ice", size=2048)
    mat_rock = make_pbr_mat(
        "GeonosisRingSpire_OchreIceVein", rock_p["alb"], rock_p["nrm"], rock_p["orm"],
        use_vcol=True, vcol_name="Col", nrm_strength=1.26,
    )

    bm = bmesh.new()
    uv = bm.loops.layers.uv.verify()

    # 1. Dramatically Canted Twin Razor-Cleaved Planetary Ring Monolith Spires (ZERO goalpost H-frame!)
    #    Left monolith tilts boldly outward-left (-36m sweep!), Right monolith canted dynamically inward-up!
    _add_razor_cleaved_spire(
        bm, center_xy=(-72.0, -5.0), z_bot=-82.0, z_top=94.0,
        rx_mid=23.0, ry_mid=27.0, lean_xy=(-34.0, 14.0), yaw_deg=22.0, seed=66101, n_rings=36, n_segs=38,
    )
    _add_razor_cleaved_spire(
        bm, center_xy=(72.0, 6.0), z_bot=-88.0, z_top=80.0,
        rx_mid=24.0, ry_mid=28.0, lean_xy=(30.0, -14.0), yaw_deg=-28.0, seed=66102, n_rings=36, n_segs=38,
    )

    # 2. 4 Dramatic Flanking Razor-Cleaved Shard Blades fused obliquely on Outer Spire Flanks
    _add_razor_cleaved_spire(
        bm, center_xy=(-90.0, 14.0), z_bot=-52.0, z_top=58.0,
        rx_mid=14.0, ry_mid=18.0, lean_xy=(-24.0, 10.0), yaw_deg=44.0, seed=66103, n_rings=24, n_segs=28,
    )
    _add_razor_cleaved_spire(
        bm, center_xy=(-82.0, -20.0), z_bot=-72.0, z_top=20.0,
        rx_mid=13.5, ry_mid=16.5, lean_xy=(-16.0, -14.0), yaw_deg=-35.0, seed=66104, n_rings=22, n_segs=26,
    )
    _add_razor_cleaved_spire(
        bm, center_xy=(92.0, -12.0), z_bot=-44.0, z_top=68.0,
        rx_mid=14.5, ry_mid=18.0, lean_xy=(26.0, -12.0), yaw_deg=-48.0, seed=66105, n_rings=24, n_segs=28,
    )
    _add_razor_cleaved_spire(
        bm, center_xy=(84.0, 20.0), z_bot=-76.0, z_top=18.0,
        rx_mid=13.0, ry_mid=16.0, lean_xy=(18.0, 12.0), yaw_deg=32.0, seed=66106, n_rings=22, n_segs=26,
    )

    # 3. Bold Asymmetric Sweeping Fractured Rock Span Arch (high soaring arched vault, NEVER a flat bar!)
    #    Spans diagonally from Left Monolith haunch (-78, -4, +24) arcing HIGH over (+12, +6, +66)
    #    down into Right Monolith haunch (+78, +5, +36)!
    N_BR = 80
    N_BC = 48
    br_rings: List[List[bmesh.types.BMVert]] = []
    for si in range(N_BR + 1):
        u = si / float(N_BR)
        x = -78.0 + 156.0 * u
        y = -5.0 + 10.0 * u + 10.0 * math.sin(u * math.pi * 1.15)
        # Dramatic asymmetric soaring natural rock arch with sharp cleaved peak at u=0.58 & notch at u=0.28!
        arch_arc = (math.sin(u * math.pi) ** 0.78) * 34.0
        z = 22.0 + 14.0 * u + arch_arc + 8.5 * math.exp(-((u - 0.60) / 0.14) ** 2) - 6.0 * math.exp(-((u - 0.27) / 0.08) ** 2)

        haunch = 1.0 + 0.72 * ((u * 2.0 - 1.0) ** 2)
        r_z = (10.5 * haunch) + 5.8 * math.exp(-((u - 0.60) / 0.14) ** 2)
        r_y = (14.5 * haunch)

        row: List[bmesh.types.BMVert] = []
        for ci in range(N_BC):
            a = (math.tau * ci) / float(N_BC)
            ca, sa = math.cos(a), math.sin(a)
            pinch = 1.0 - 0.42 * max(0.0, sa) ** 1.5
            facet = 1.0 + 0.18 * math.cos(a * 3.0 + u * 4.5) + 0.11 * math.sin(a * 5.0 - u * 6.0)
            ly = ca * r_y * pinch * facet
            lz = sa * r_z * facet + (4.2 * max(0.0, sa) ** 3.0)
            row.append(bm.verts.new(Vector((x, y + ly, z + lz))))
        br_rings.append(row)

    for si in range(N_BR):
        r0, r1 = br_rings[si], br_rings[si + 1]
        for ci in range(N_BC):
            cn = (ci + 1) % N_BC
            f = bm.faces.new((r0[ci], r1[ci], r1[cn], r0[cn]))
            f.material_index = 0
            f.smooth = True
    for er, fl in [(br_rings[0], True), (br_rings[-1], False)]:
        cp = sum((v.co for v in er), Vector()) / float(len(er))
        vc = bm.verts.new(cp)
        for ci in range(N_BC):
            cn = (ci + 1) % N_BC
            f = bm.faces.new((vc, er[cn], er[ci]) if fl else (vc, er[ci], er[cn]))
            f.material_index = 0
            f.smooth = False

    # 4. Vectorized Razor-Cleaved Tectonic Fractures, Irregular Strata & Impact Craters
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()
    bm.verts.ensure_lookup_table()
    pts = np.array([[v.co.x, v.co.y, v.co.z] for v in bm.verts], dtype=np.float32)
    nrms = np.array([[v.normal.x, v.normal.y, v.normal.z] for v in bm.verts], dtype=np.float32)

    p_s = pts * 0.014
    _, ev1 = voronoi_3d_points(pts, 46, seed=66201, scale_box=(1.25, 0.90, 1.55))
    _, ev2 = voronoi_3d_points(pts, 108, seed=66202, scale_box=(1.1, 1.25, 1.35))
    cr1 = fbm_3d(p_s, 2.5, 4, seed=66210, ridged=True)
    cr2 = fbm_3d(p_s, 7.2, 3, seed=66220, ridged=True)
    strata = irregular_strata_relief(pts, seed=66230, scale=0.058, amp=4.0)

    inner_damp = np.where((np.abs(pts[:, 0]) < 60.0) & (pts[:, 2] < 36.0), 0.45, 1.0).astype(np.float32)
    disp = (
        (np.sqrt(np.clip(ev1 * 3.2, 0.0, 1.0)) - 0.50) * 8.4
        + (np.sqrt(np.clip(ev2 * 4.2, 0.0, 1.0)) - 0.48) * 3.8
        + (cr1 - 0.46) * 7.8
        + (cr2 - 0.48) * 2.8
        + strata
    ) * inner_damp
    pts += nrms * disp[:, None]

    # Sharp razor-cleaved diagonal shear planes across twin monolith spires!
    cleave_m = np.zeros(len(pts), dtype=np.float32)
    for n_raw, dk in [
        ((0.42, -0.82, 0.39), 28.0),
        ((-0.38, 0.85, 0.36), 29.0),
        ((0.92, 0.25, 0.28), 108.0),
        ((-0.90, -0.28, 0.32), 106.0),
    ]:
        nv = np.asarray(n_raw, dtype=np.float32)
        nv /= float(np.linalg.norm(nv))
        ex = (pts @ nv) - dk
        cut = np.maximum(0.0, 0.5 * (ex + np.sqrt(ex * ex + 5.0)) - 1.1)
        pts -= cut[:, None] * nv[None, :] * 0.84
        cleave_m = np.maximum(cleave_m, smoothstep(1.0, 7.0, cut))

    rng = np.random.default_rng(66300)
    cr_w = np.where((np.abs(pts[:, 0]) > 58.0) | (pts[:, 2] > 42.0), 1.0, 0.2).astype(np.float32)
    c_specs: List[Tuple[Tuple[float, float, float], float, float, bool]] = [
        ((-82.0, -18.0, 14.0), 19.0, 0.25, True),
        ((86.0, -16.0, 8.0), 20.0, 0.25, True),
        ((-70.0, 24.0, -24.0), 17.0, 0.26, False),
        ((74.0, 26.0, -20.0), 18.0, 0.26, False),
        ((14.0, -14.0, 62.0), 14.5, 0.26, False),
    ]
    hi_idx = np.where(cr_w > 0.9)[0]
    for k in range(7):
        vi = int(rng.choice(hi_idx))
        rad = float(rng.uniform(7.5, 14.0))
        c_specs.append((tuple(pts[vi].tolist()), rad, float(rng.uniform(0.25, 0.32)), False))
    cr_disp, cr_bowl, cr_rim = apply_surface_craters(pts, nrms, cr_w, c_specs, seed=66320)
    pts += nrms * cr_disp[:, None]

    # Strict fly-through aperture guard (>= 48% of total width, solidly above 45%!)
    in_cleft = pts[:, 2] < 24.0
    pts[in_cleft & (pts[:, 0] < 0.0) & (pts[:, 0] > -55.5), 0] = -55.5
    pts[in_cleft & (pts[:, 0] >= 0.0) & (pts[:, 0] < 55.5), 0] = 55.5

    pmin, pmax = pts.min(axis=0), pts.max(axis=0)
    ctr = 0.5 * (pmin + pmax)
    pts -= ctr[None, :]
    for i, v in enumerate(bm.verts):
        v.co = Vector((float(pts[i, 0]), float(pts[i, 1]), float(pts[i, 2])))

    total_w = float(pts[:, 0].max() - pts[:, 0].min())
    z_mid = float(-ctr[2])
    cleft_mask = (pts[:, 2] > z_mid - 42.0) & (pts[:, 2] < z_mid + 20.0)
    left_in = float(pts[cleft_mask & (pts[:, 0] < 0.0), 0].max())
    right_in = float(pts[cleft_mask & (pts[:, 0] > 0.0), 0].min())
    clear_w = right_in - left_in
    clear_w_pct = 100.0 * clear_w / max(1e-4, total_w)
    print(
        f"    GEONOSIS SPIRE ARCH CLEARANCE: total_W={total_w:.1f}m, clear_W={clear_w:.1f}m "
        f"({clear_w_pct:.1f}% >= 45% target!)"
    )

    apply_positive_world_box_uv(bm, uv, uv_scale=0.019)
    ao_v = compute_analytical_vertex_ao(bm, iters_triple=(3, 12, 34))
    base_tint = np.array([0.96, 0.90, 0.84], dtype=np.float32)
    ice_cleave_tint = np.array([0.90, 0.97, 1.00], dtype=np.float32)
    shade = np.clip(ao_v * (1.0 - cr_bowl * 0.26) + cr_rim * 0.14, 0.44, 1.0)
    ice_w = np.clip(cleave_m * 0.55 + cr_rim * 0.35, 0.0, 0.68)[:, None]
    vcol = np.clip((base_tint[None, :] * (1.0 - ice_w) + ice_cleave_tint[None, :] * ice_w) * shade[:, None], 0.38, 1.0)

    obj = mark_weighted_creases_and_finalize(
        "GeonosisRingSpireArch", bm, [mat_rock], vcol_rgb=vcol, crease_angle_deg=42.0,
    )
    out_glb = out_root / "assets" / "env" / "geonosis_ring_spire_arch.glb"
    stats = export_glb_and_inspect(
        obj, out_glb,
        extra_meta={"key": "geonosis_spire_arch", "clear_w_m": round(clear_w, 2), "clear_w_pct": round(clear_w_pct, 1)},
        jpeg_quality=78,
    )
    print(f"==> Completed {out_glb.name} in {time.perf_counter() - t0:.1f}s")
    return stats


# ===========================================================================
# 10. High-Resolution 6x3 (18-View) Space Studio Verification Contact Sheet
# ===========================================================================

def _composite_space_backdrop(rgba_path: str, seed: int, warm_geonosis: bool = False) -> Image.Image:
    fg = Image.open(rgba_path).convert("RGBA")
    w, h = fg.size
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    grad = np.clip(1.0 - np.sqrt(((xx / w - 0.5) * 1.1) ** 2 + ((yy / h - 0.5) * 1.1) ** 2), 0.0, 1.0)
    bg = np.zeros((h, w, 3), dtype=np.float32)
    if warm_geonosis:
        bg[:, :, 0] = 16.0 + 28.0 * grad
        bg[:, :, 1] = 11.0 + 18.0 * grad
        bg[:, :, 2] = 8.0 + 11.0 * grad
    else:
        bg[:, :, 0] = 7.0 + 11.0 * grad
        bg[:, :, 1] = 11.0 + 17.0 * grad
        bg[:, :, 2] = 18.0 + 28.0 * grad

    n_stars = 260
    sx = rng.integers(2, w - 2, size=n_stars)
    sy = rng.integers(2, h - 2, size=n_stars)
    sb = rng.uniform(90.0, 245.0, size=n_stars)
    for x0, y0, b0 in zip(sx, sy, sb):
        tint = int(rng.integers(0, 3))
        if tint == 0:
            col = np.array([b0, b0 * 0.95, b0 * 0.86])
        elif tint == 1:
            col = np.array([b0 * 0.84, b0 * 0.94, b0])
        else:
            col = np.array([b0, b0, b0])
        bg[y0, x0] = np.maximum(bg[y0, x0], col)
        if b0 > 185.0:
            for ox, oy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                bg[y0 + oy, x0 + ox] = np.maximum(bg[y0 + oy, x0 + ox], col * 0.40)

    bg_im = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")
    return Image.alpha_composite(bg_im, fg).convert("RGB")


def _render_space_view(
    glb_path: Path,
    out_png: str,
    cam_pos: Tuple[float, float, float],
    target: Tuple[float, float, float],
    lens: float,
    res_xy: Tuple[int, int],
    warm_geonosis: bool = False,
    slit_sun: bool = False,
    cavern_fill_pos: Optional[Tuple[float, float, float]] = None,
) -> None:
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=str(glb_path))

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = res_xy[0]
    scene.render.resolution_y = res_xy[1]
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.22

    world = bpy.data.worlds.new("SpaceStudioWorld")
    scene.world = world
    bg = world.node_tree.nodes.get("Background")
    if bg:
        if warm_geonosis:
            bg.inputs["Color"].default_value = (0.055, 0.038, 0.025, 1.0)
            bg.inputs["Strength"].default_value = 0.55
        else:
            bg.inputs["Color"].default_value = (0.028, 0.040, 0.062, 1.0)
            bg.inputs["Strength"].default_value = 0.55

    if warm_geonosis:
        if slit_sun:
            lights = [
                ("GeoSlitSun", (52.0, 0.0, -58.0), 5.8, (1.00, 0.84, 0.58), 1.4),
                ("GeoFillSun", (68.0, 0.0, 128.0), 1.40, (0.94, 0.72, 0.52), 7.0),
                ("GeoRimSun", (112.0, 0.0, 22.0), 2.3, (1.00, 0.86, 0.66), 2.8),
            ]
        else:
            lights = [
                ("GeoKeySun", (46.0, 0.0, 122.0), 4.2, (1.00, 0.88, 0.70), 1.8),
                ("GeoFillSun", (66.0, 0.0, -52.0), 1.20, (0.76, 0.82, 0.96), 8.0),
                ("GeoRimSun", (116.0, 0.0, 18.0), 2.4, (1.00, 0.86, 0.66), 2.4),
            ]
    else:
        lights = [
            ("HothKeySun", (44.0, 0.0, 126.0), 4.0, (0.95, 0.98, 1.00), 1.8),
            ("HothBounceFill", (64.0, 0.0, -54.0), 1.15, (0.58, 0.76, 1.00), 8.0),
            ("HothRimSun", (114.0, 0.0, 18.0), 2.5, (0.86, 0.94, 1.00), 2.4),
        ]

    for lname, rot_deg, energy, col, ang_deg in lights:
        ld = bpy.data.lights.new(lname, type="SUN")
        ld.energy = energy
        ld.color = col
        ld.angle = math.radians(ang_deg)
        lo = bpy.data.objects.new(lname, ld)
        lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lo)

    if cavern_fill_pos is not None:
        pd = bpy.data.lights.new("MouthKeyLight", type="POINT")
        pd.energy = 140000.0
        pd.color = (0.88, 0.94, 1.00)
        pd.shadow_soft_size = 8.0
        po = bpy.data.objects.new("MouthKeyLight", pd)
        po.location = Vector(cavern_fill_pos)
        bpy.context.collection.objects.link(po)

    cam_d = bpy.data.cameras.new("StudioCam")
    cam_d.clip_start = 0.1
    cam_d.clip_end = 5000.0
    cam_d.lens = lens
    cam_o = bpy.data.objects.new("StudioCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o

    cam_o.location = Vector(cam_pos)
    cam_o.rotation_euler = (Vector(target) - Vector(cam_pos)).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)


def render_contact_sheet(out_root: Path, sheet_out: Path, all_stats: Dict[str, Dict[str, object]], tmp_dir: str) -> None:
    os.makedirs(tmp_dir, exist_ok=True)
    sheet_out.parent.mkdir(parents=True, exist_ok=True)
    env_dir = out_root / "assets" / "env"

    exo_st = all_stats.get("hoth_exogorth_cavern", {})
    exo_focus = tuple(exo_st.get("exo_focus_bl", (58.0, -90.0, 2.0)))
    bore_ctr = tuple(exo_st.get("bore_center_bl", (-8.0, 0.0, 6.0)))

    rows = [
        (
            "hoth_exogorth_cavern",
            env_dir / "hoth_exogorth_cavern_asteroid.glb",
            False,
            [
                (
                    "1. HOTH EXOGORTH CAVERN | Front Entry Crater, Bore & Slug",
                    (-42.0, -355.0, 54.0), (4.0, -25.0, 2.0), 34.0, False, (24.0, -155.0, 14.0),
                ),
                (
                    "1B. EXOGORTH CLOSE-UP | Armored Jaws, Curved Fangs & Amber Eyes",
                    (exo_focus[0] - 48.0, exo_focus[1] - 74.0, exo_focus[2] + 10.0),
                    (exo_focus[0] - 6.0, exo_focus[1] - 14.0, exo_focus[2] - 2.0),
                    42.0, False, (exo_focus[0] - 28.0, exo_focus[1] - 64.0, exo_focus[2] + 24.0),
                ),
                (
                    "1C. HOTH CAVERN | Rear 3/4 Craters, Icy Frost & Straight Bore Check",
                    (bore_ctr[0] + 60.0, 355.0, bore_ctr[2] + 54.0),
                    (bore_ctr[0], 0.0, bore_ctr[2]), 34.0, False, None,
                ),
            ],
        ),
        (
            "hoth_arch_canyon",
            env_dir / "asteroid_aaa_arch_canyon.glb",
            False,
            [
                (
                    "2. HOTH ARCH CANYON | Monumental Twin Pillars & >=42% Slalom Aperture",
                    (36.0, -325.0, 32.0), (0.0, 0.0, 4.0), 34.0, False, None,
                ),
                (
                    "2B. HOTH ARCH CANYON | Rear-Opposite 3/4 Bulky Bastions & Craters",
                    (-64.0, 315.0, 48.0), (0.0, 0.0, 0.0), 34.0, False, None,
                ),
                (
                    "2C. HOTH ARCH CANYON | Close-Up Fractured Stone Bridge & Frost PBR",
                    (24.0, -155.0, 46.0), (10.0, 4.0, 38.0), 40.0, False, None,
                ),
            ],
        ),
        (
            "shatter_chunk",
            env_dir / "asteroid_shatter_chunk.glb",
            False,
            [
                (
                    "3. SHATTER CHUNK (~650t) | Crystalline Metallic & Molten Fracture Plane",
                    (9.5, -16.5, 7.5), (0.0, 0.0, 0.0), 38.0, False, None,
                ),
                (
                    "3B. SHATTER CHUNK | Opposite Weathered Cratered Chondrite Crust",
                    (-11.0, 15.5, 5.5), (0.0, 0.0, 0.0), 38.0, False, None,
                ),
                (
                    "3C. SHATTER CHUNK | Macro Close-Up Sheared Ore Facets & Glowing Veins",
                    (6.8, -11.5, 5.4), (0.4, -1.0, 0.5), 48.0, False, None,
                ),
            ],
        ),
        (
            "gravel_cluster",
            env_dir / "asteroid_gravel_cluster.glb",
            False,
            [
                (
                    "4. GRAVEL CLUSTER (~900t) | Front 3/4 MultiMesh 9-Shard Rock & Ice",
                    (15.0, -36.0, 12.0), (0.0, 0.0, 0.0), 36.0, False, None,
                ),
                (
                    "4B. GRAVEL CLUSTER | Opposite Elevation (3D Volumetric Spread)",
                    (-19.0, 32.0, -14.0), (0.0, 0.0, 0.0), 36.0, False, None,
                ),
                (
                    "4C. GRAVEL CLUSTER | Close-Up Angular Cleaved Chondrite & Ice Shards",
                    (10.0, -17.5, 6.5), (1.0, 0.0, 0.5), 44.0, False, None,
                ),
            ],
        ),
        (
            "geonosis_ring_tunnel",
            env_dir / "geonosis_ring_tunnel_asteroid.glb",
            True,
            [
                (
                    "5. GEONOSIS RING TUNNEL | Jagged Shell, Funnel Crater & Light-Slits",
                    (185.0, -255.0, 86.0), (0.0, -8.0, 0.0), 34.0, True, None,
                ),
                (
                    "5B. GEONOSIS TUNNEL | Straight-Through Bore (>=38%) & Sunlit Slits",
                    (-10.0, -238.0, 12.0), (0.0, 40.0, 0.0), 32.0, True, None,
                ),
                (
                    "5C. GEONOSIS TUNNEL | Rear 3/4 Cleaved Craters & Ochre-Gold PBR",
                    (-185.0, 245.0, 78.0), (0.0, 6.0, 0.0), 34.0, True, None,
                ),
            ],
        ),
        (
            "geonosis_spire_arch",
            env_dir / "geonosis_ring_spire_arch.glb",
            True,
            [
                (
                    "6. GEONOSIS SPIRE ARCH | Canted Razor-Cleaved Twin Monoliths (>=45%)",
                    (38.0, -345.0, 28.0), (0.0, 0.0, 6.0), 34.0, False, None,
                ),
                (
                    "6B. GEONOSIS SPIRE ARCH | Rear 3/4 Sweeping Arch Span & Keel Spires",
                    (-68.0, 335.0, 42.0), (0.0, 0.0, 4.0), 34.0, False, None,
                ),
                (
                    "6C. GEONOSIS SPIRE ARCH | Close-Up Ochre Rock & Shimmering Ice-Veins",
                    (46.0, -165.0, 52.0), (24.0, 2.0, 46.0), 42.0, False, None,
                ),
            ],
        ),
    ]

    tile_w, tile_h = 800, 520
    sheet = Image.new("RGB", (tile_w * 3, tile_h * len(rows)), (12, 14, 18))
    draw = ImageDraw.Draw(sheet)
    try:
        font = ImageFont.truetype("arial.ttf", 17)
    except Exception:
        font = ImageFont.load_default()

    for r_idx, (key, glb_path, is_warm, views) in enumerate(rows):
        if not glb_path.is_file():
            print(f"WARNING: missing GLB for sheet row {key}: {glb_path}")
            continue
        st = all_stats.get(key, {})
        meta_parts = []
        if st:
            meta_parts.append(f"{st.get('tris', 0):,}t")
            meta_parts.append(f"{st.get('size_mb', 0):.2f}MB")
            if "bore_pct" in st:
                meta_parts.append(f"bore {st['bore_pct']}%")
            if "clear_w_pct" in st:
                meta_parts.append(f"clear {st['clear_w_pct']}%")
        meta_str = f"  [{' | '.join(meta_parts)}]" if meta_parts else ""

        for c_idx, (lbl, cpos, tgt, lens, slit_sun, cfill) in enumerate(views):
            raw_png = os.path.join(tmp_dir, f"{key}_{c_idx}.png")
            _render_space_view(
                glb_path, raw_png, cpos, tgt, lens, (tile_w, tile_h),
                warm_geonosis=is_warm, slit_sun=slit_sun, cavern_fill_pos=cfill,
            )
            comp = _composite_space_backdrop(raw_png, seed=7000 + r_idx * 31 + c_idx * 7, warm_geonosis=is_warm)
            x0 = c_idx * tile_w
            y0 = r_idx * tile_h
            sheet.paste(comp, (x0, y0))
            hdr_col = (26, 18, 12) if is_warm else (14, 20, 30)
            txt_col = (252, 220, 172) if is_warm else (214, 236, 255)
            brd_col = (94, 68, 44) if is_warm else (48, 72, 102)
            draw.rectangle([x0, y0, x0 + tile_w, y0 + 28], fill=hdr_col)
            draw.text((x0 + 10, y0 + 5), lbl + (meta_str if c_idx == 0 else ""), fill=txt_col, font=font)
            draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + tile_h - 1], outline=brd_col, width=2)

    sheet.save(str(sheet_out), format="PNG", optimize=True)
    print(f"\nRENDERED CONTACT SHEET: {sheet_out} ({sheet.width}x{sheet.height})")


# ===========================================================================
# 11. Main Orchestrator
# ===========================================================================

def main() -> None:
    t_all = time.perf_counter()
    out_root, sheet_out, only_keys, skip_render = parse_args()
    tmp_dir = str(out_root / "tools" / "_tmp_asteroids_v0240")
    os.makedirs(tmp_dir, exist_ok=True)

    stats_json = sheet_out.with_name(sheet_out.stem + "_stats.json")
    all_stats: Dict[str, Dict[str, object]] = {}
    if only_keys and stats_json.is_file():
        try:
            with open(stats_json, "r", encoding="utf-8") as f:
                all_stats = json.load(f)
        except Exception:
            all_stats = {}

    builders = [
        ("hoth_exogorth_cavern", build_hoth_exogorth_cavern),
        ("hoth_arch_canyon", build_hoth_arch_canyon),
        ("shatter_chunk", build_asteroid_shatter_chunk),
        ("gravel_cluster", build_asteroid_gravel_cluster),
        ("geonosis_ring_tunnel", build_geonosis_ring_tunnel),
        ("geonosis_spire_arch", build_geonosis_ring_spire_arch),
    ]

    for key, fn in builders:
        if only_keys is None or key in only_keys:
            all_stats[key] = fn(out_root, tmp_dir)

    stats_json.parent.mkdir(parents=True, exist_ok=True)
    with open(stats_json, "w", encoding="utf-8") as f:
        json.dump(all_stats, f, indent=2)

    if not skip_render:
        render_contact_sheet(out_root, sheet_out, all_stats, os.path.join(tmp_dir, "renders"))

    if os.path.isdir(tmp_dir):
        shutil.rmtree(tmp_dir, ignore_errors=True)

    print(f"\nALL_ASTEROIDS_V0240_OK in {time.perf_counter() - t_all:.1f}s")


if __name__ == "__main__":
    main()
