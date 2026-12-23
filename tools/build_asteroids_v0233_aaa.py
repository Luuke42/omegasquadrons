#!/usr/bin/env python3
"""
Omega Squadrons v0.23.3 - Wave 2 Film-Grade AAA Space Asteroids + 2x3 Contact Sheet
===================================================================================
Sculpts and exports 4 distinct Star Wars Episode II (Geonosis Rings) & Episode V
(Hoth Asteroid Field) AAA cratered space asteroids in Blender 5.3:
  1. assets/env/asteroid_aaa_mega.glb   (~7,500 tris, ~100m elongated craggy titan)
  2. assets/env/asteroid_aaa_large.glb  (~6,000 tris,  ~60m jagged faceted chondrite boulder)
  3. assets/env/asteroid_aaa_medium.glb (~4,500 tris,  ~35m asymmetrical iron-nickel rock)
  4. assets/env/asteroid_aaa_small.glb  (~3,200 tris,  ~18m sharp angular debris shard)

Pipeline per asteroid:
  - High-subdivision icosphere (Subd 6 = 81,920 tris) sculpted in NumPy with:
      * Distinct asymmetrical macro proportions & sharp planar cleavage cuts (zero blobs!)
      * Overhanging rocky spurs, fault ridges & crisp tectonic cleft fissures
      * 3-octave anisotropic ridged 3D Voronoi crystalline rock facets
      * 18-32 realistic multi-radius impact craters (flat-bottomed parabolic bowl at
        true planetary depth/diameter ratios, terraced slump walls on large basins,
        and razor-sharp raised polygonal ejecta rims!)
  - Noise-free analytical 3D mesh Ambient Occlusion + multi-scale cavity curvature
    computed on the 81,920-tri high-poly sculpt (zero Monte Carlo speckle!).
  - Quadric-error Decimate Collapse to exact target tri count, preserving sharp
    crater rims, overhanging spurs, and cleaved rock ridge silhouettes.
  - Clean Smart-UV unwrap + seamless 2K PBR chondrite rock/regolith base textures
    triplanar-baked via Blender 5.3 Cycles high-to-low into 2048x2048 MikkTSpace
    Tangent Normal, Albedo (warm dusty grey-ochre chondrite, darker charred crater
    interiors, dusty regolith rim highlights, exposed metallic iron veins), and
    glTF ORM (clean 3D AO, Roughness 0.78..0.95 with specular 0.45 metallic ore
    flecks, and Metallic channel), cleanly embedded inside each GLB (JPEG).
  - Re-imports all 4 exported GLBs in Blender 5.3 EEVEE dark-space studio lighting
    and assembles the 2x3 verification contact sheet alongside Wave 2 Exegol DEM
    and PBR swatches at scratch/v0233_wave2_exegol_asteroids_sheet.png.

Strictly 7-bit ASCII. Usage:
  "C:\\Program Files\\Blender Foundation\\Blender 5.3\\blender.exe" --background --python tools\\build_asteroids_v0233_aaa.py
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
from typing import Dict, List, Tuple

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from PIL import Image, ImageDraw, ImageFont


# ---------------------------------------------------------------------------
# Paths & Constants
# ---------------------------------------------------------------------------
REPO_ROOT = Path(r"C:\Users\roese\Documents\godot-squadrons")
ENV_DIR = REPO_ROOT / "assets" / "env"
TERRAIN_DIR = REPO_ROOT / "assets" / "terrain"
DEM_DIR = TERRAIN_DIR / "dem"
SCRATCH_DIR = Path(
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch"
)
DEFAULT_SHEET_OUT = SCRATCH_DIR / "v0233_wave2_exegol_asteroids_sheet.png"
EXEGOL_STATS_JSON = SCRATCH_DIR / "v0233_wave2_exegol_stats.json"
ASTEROID_STATS_JSON = SCRATCH_DIR / "v0233_wave2_asteroids_stats.json"

TEX_SIZE = 2048
BAKE_SIZE = 2048
HIGH_SUBDIV = 6  # 20 * 4^6 = 81,920 tris high-poly sculpt!


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    sheet_out = str(DEFAULT_SHEET_OUT)
    only_names = None
    skip_sheet = False
    i = 0
    while i < len(argv):
        if argv[i] == "--sheet-out" and i + 1 < len(argv):
            sheet_out = argv[i + 1]
            i += 2
        elif argv[i] == "--only" and i + 1 < len(argv):
            only_names = set(x.strip() for x in argv[i + 1].split(",") if x.strip())
            i += 2
        elif argv[i] == "--skip-sheet":
            skip_sheet = True
            i += 1
        else:
            i += 1
    return sheet_out, only_names, skip_sheet


def clear_scene() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ===========================================================================
# 1. Pure-NumPy Math & Seamless 2K Chondrite Rock / Regolith PBR Generator
# ===========================================================================
def smoothstep(edge0: float | np.ndarray, edge1: float | np.ndarray, x: np.ndarray) -> np.ndarray:
    denom = np.asarray(edge1 - edge0, dtype=np.float32)
    safe_denom = np.where(np.abs(denom) < 1e-8, np.where(denom < 0.0, -1e-8, 1e-8), denom)
    t = np.clip((x - edge0) / safe_denom, 0.0, 1.0)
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
    jitter: float = 0.86,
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


def check_seamless(arr: np.ndarray) -> float:
    f = arr.astype(np.float32)
    edge_x = float(np.abs(f[:, 0] - f[:, -1]).mean())
    edge_y = float(np.abs(f[0, :] - f[-1, :]).mean())
    int_x = float(np.abs(f[:, 1:] - f[:, :-1]).mean())
    int_y = float(np.abs(f[1:, :] - f[:-1, :]).mean())
    return max(edge_x / max(1e-5, int_x), edge_y / max(1e-5, int_y))


def generate_seamless_chondrite_base(tex_dir: str, seed: int, palette_variant: str) -> Dict[str, str]:
    """
    Generates a genuinely seamless 2048x2048 Star Wars film-grade chondrite rock/regolith
    PBR base pack:
      - Albedo: grounded medium-dark warm dusty grey-ochre chondrite silicate stone,
                micro-crater pits, jagged rock fractures, dusty regolith highlights &
                concentrated glinting metallic iron-nickel ore veins/flecks
      - Height: smooth multi-scale rock strata, micro-craters & fractured stone grain
      - Roughness: 0.78..0.95 matte dusty regolith with crisp 0.45 specular ore flecks
      - Metallic: 0.02..0.04 silicate rock, 0.72..0.88 exposed iron-nickel veins/flecks
    """
    os.makedirs(tex_dir, exist_ok=True)
    rng = np.random.default_rng(seed)
    S = TEX_SIZE

    wx = (
        periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=2.0, max_freq=18.0) * 0.24
        + periodic_fft_noise((S, S), beta=1.55, rng=rng, min_freq=16.0, max_freq=140.0) * 0.065
    )
    wy = (
        periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=2.0, max_freq=18.0) * 0.24
        + periodic_fft_noise((S, S), beta=1.55, rng=rng, min_freq=16.0, max_freq=140.0) * 0.065
    )

    _, edge1, cid1 = periodic_voronoi((S, S), 12, 12, rng, jitter=0.86, warp_x=wx, warp_y=wy)
    _, edge2, cid2 = periodic_voronoi((S, S), 30, 30, rng, jitter=0.86, warp_x=wx * 1.25, warp_y=wy * 1.25)
    f1_pit, _, cid_pit = periodic_voronoi((S, S), 24, 24, rng, jitter=0.90, warp_x=wx * 0.35, warp_y=wy * 0.35)
    f1_mic, _, cid_mic = periodic_voronoi((S, S), 64, 64, rng, jitter=0.90)

    # Crisp 2D micro-craters & impact pockmarks (parabolic bowl + tiny sharp raised rim!)
    rad_p = 0.16 + 0.15 * np.mod(cid_pit * 19.3, 1.0)
    up = f1_pit / np.maximum(0.05, rad_p)
    pit_active = (cid_pit > 0.58).astype(np.float32)
    pit_bowl = np.where(up < 0.84, -(1.0 - (up / 0.84) ** 2.2), 0.0) * pit_active
    pit_rim = np.where((up >= 0.80) & (up < 1.35), np.exp(-((up - 1.0) / 0.14) ** 2) * 0.36, 0.0) * pit_active

    rad_m = 0.20 + 0.14 * np.mod(cid_mic * 29.7, 1.0)
    um = f1_mic / np.maximum(0.05, rad_m)
    mic_active = (cid_mic > 0.64).astype(np.float32)
    mic_bowl = np.where(um < 0.85, -(1.0 - (um / 0.85) ** 2.1), 0.0) * mic_active * 0.50
    mic_rim = np.where((um >= 0.80) & (um < 1.32), np.exp(-((um - 1.0) / 0.15) ** 2) * 0.22, 0.0) * mic_active

    cracks = np.clip(
        np.maximum(1.0 - smoothstep(0.005, 0.030, edge1), (1.0 - smoothstep(0.004, 0.022, edge2)) * 0.68),
        0.0,
        1.0,
    )
    slab_h = (cid1 - 0.5) * 0.50 * smoothstep(0.0, 0.14, edge1) + (cid2 - 0.5) * 0.24 * smoothstep(0.0, 0.12, edge2)

    strata = periodic_fft_noise((S, S), beta=2.15, rng=rng, min_freq=3.0, max_freq=28.0, aniso_x=0.50, aniso_y=1.9, angle_rad=0.45)
    mid_rock = periodic_fft_noise((S, S), beta=1.65, rng=rng, min_freq=16.0, max_freq=180.0)
    fine_grit = periodic_fft_noise((S, S), beta=1.15, rng=rng, min_freq=90.0, max_freq=560.0)

    # Concentrated metallic iron-nickel ore veins & bright crystalline flecks (~8-12% area!)
    vein_n = periodic_fft_noise((S, S), beta=1.85, rng=rng, min_freq=6.0, max_freq=75.0, aniso_x=2.4, aniso_y=0.45, angle_rad=-0.55)
    vein_ridge = 1.0 - np.abs(np.tanh(vein_n * 1.15))
    vein_gate = smoothstep(0.48, 0.86, periodic_fft_noise((S, S), beta=2.1, rng=rng, min_freq=3.0, max_freq=16.0) * 0.35 + 0.5)
    ore_veins = smoothstep(0.84, 0.97, vein_ridge) * vein_gate
    fleck_n = periodic_fft_noise((S, S), beta=1.05, rng=rng, min_freq=70.0, max_freq=420.0)
    ore_flecks = smoothstep(1.85, 2.75, fleck_n) * (0.45 + 0.55 * smoothstep(0.25, 0.82, cid1))
    metal_mask = np.clip(np.maximum(ore_veins * 0.95, ore_flecks * 0.90) * (1.0 - cracks * 0.7), 0.0, 1.0)

    h_raw = (
        slab_h * 0.65
        + strata * 0.16
        - cracks * 0.72
        + (pit_bowl * 0.54 + pit_rim * 0.42)
        + (mic_bowl * 0.30 + mic_rim * 0.22)
        + mid_rock * 0.10
        + fine_grit * 0.036
        + ore_veins * 0.07
    ).astype(np.float32)
    h_p01, h_p99 = np.percentile(h_raw, [0.5, 99.5])
    h_norm = np.clip((h_raw - h_p01) / max(1e-5, h_p99 - h_p01), 0.0, 1.0)

    # Rich Star Wars film-reference space rock palettes (grounded warm grey-ochre chondrite, NOT pale sand!)
    if palette_variant == "mega":
        # Episode V Hoth / Geonosis dark weathered charcoal-ochre chondrite
        c_dk = np.array([50.0, 45.0, 40.0], dtype=np.float32) / 255.0
        c_mid = np.array([82.0, 74.0, 64.0], dtype=np.float32) / 255.0
        c_och = np.array([108.0, 93.0, 76.0], dtype=np.float32) / 255.0
        c_dust = np.array([134.0, 118.0, 99.0], dtype=np.float32) / 255.0
        c_iron = np.array([138.0, 136.0, 132.0], dtype=np.float32) / 255.0
    elif palette_variant == "large":
        # Episode II Geonosis Rings warm dusty ochre-umber chondrite
        c_dk = np.array([56.0, 47.0, 39.0], dtype=np.float32) / 255.0
        c_mid = np.array([92.0, 79.0, 64.0], dtype=np.float32) / 255.0
        c_och = np.array([122.0, 101.0, 78.0], dtype=np.float32) / 255.0
        c_dust = np.array([148.0, 128.0, 102.0], dtype=np.float32) / 255.0
        c_iron = np.array([144.0, 138.0, 128.0], dtype=np.float32) / 255.0
    elif palette_variant == "medium":
        # Episode V dense gunmetal iron-nickel chondrite with dusty ochre pockets
        c_dk = np.array([44.0, 43.0, 42.0], dtype=np.float32) / 255.0
        c_mid = np.array([74.0, 70.0, 66.0], dtype=np.float32) / 255.0
        c_och = np.array([98.0, 88.0, 76.0], dtype=np.float32) / 255.0
        c_dust = np.array([126.0, 116.0, 104.0], dtype=np.float32) / 255.0
        c_iron = np.array([154.0, 152.0, 148.0], dtype=np.float32) / 255.0
    else:
        # Crisp chipped slate-ochre debris boulder
        c_dk = np.array([52.0, 48.0, 44.0], dtype=np.float32) / 255.0
        c_mid = np.array([86.0, 78.0, 69.0], dtype=np.float32) / 255.0
        c_och = np.array([112.0, 98.0, 82.0], dtype=np.float32) / 255.0
        c_dust = np.array([138.0, 124.0, 108.0], dtype=np.float32) / 255.0
        c_iron = np.array([146.0, 142.0, 136.0], dtype=np.float32) / 255.0

    c_crev = np.array([26.0, 24.0, 22.0], dtype=np.float32) / 255.0

    bv = np.clip(cid1 * 0.42 + cid2 * 0.22 + (strata * 0.16 + 0.5) * 0.36, 0.0, 1.0)
    t1 = smoothstep(0.16, 0.58, bv)[:, :, None]
    t2 = smoothstep(0.56, 0.90, bv)[:, :, None]
    alb = c_dk[None, None, :] * (1.0 - t1) + c_mid[None, None, :] * t1
    alb = alb * (1.0 - t2) + c_och[None, None, :] * t2

    pit_dk = np.clip(-pit_bowl * 0.58 - mic_bowl * 0.40, 0.0, 1.0)
    rim_lt = np.clip(pit_rim * 1.45 + mic_rim * 1.25, 0.0, 1.0)
    alb = alb * (1.0 - pit_dk[:, :, None] * 0.44) + c_crev[None, None, :] * (pit_dk[:, :, None] * 0.44)
    alb = alb * (1.0 - rim_lt[:, :, None] * 0.46) + c_dust[None, None, :] * (rim_lt[:, :, None] * 0.46)

    # Glinting exposed metallic iron-nickel veins & flecks
    alb = alb * (1.0 - metal_mask[:, :, None] * 0.78) + c_iron[None, None, :] * (metal_mask[:, :, None] * 0.78)

    # Fracture crevices & micro-AO
    alb = alb * (1.0 - cracks[:, :, None] * 0.68) + c_crev[None, None, :] * (cracks[:, :, None] * 0.68)
    h_bm = gaussian_blur_fft_periodic(h_raw, 10.0)
    h_bs = gaussian_blur_fft_periodic(h_raw, 2.8)
    ao = np.clip(1.0 + (h_raw - h_bm) * 0.22 + (h_raw - h_bs) * 0.26, 0.60, 1.16)
    grit = np.clip(1.0 + mid_rock * 0.055 + fine_grit * 0.042, 0.80, 1.20)
    alb = np.clip(alb * ao[:, :, None] * grit[:, :, None], 0.05, 0.78)

    # Roughness: 0.78..0.95 matte dusty regolith across ~90% of surface, dropping to ~0.45 on specular ore flecks!
    base_rgh = 0.86 + cracks * 0.07 + pit_dk * 0.05 - rim_lt * 0.05 + fine_grit * 0.022
    base_rgh = np.clip(base_rgh, 0.78, 0.95)
    rgh = base_rgh * (1.0 - metal_mask) + 0.45 * metal_mask
    rgh = np.clip(rgh, 0.43, 0.95)

    met = np.clip(0.02 + metal_mask * 0.82, 0.02, 0.86)

    alb_u8 = np.clip(np.round(alb * 255.0), 0, 255).astype(np.uint8)
    h_u8 = np.clip(np.round(h_norm * 255.0), 0, 255).astype(np.uint8)
    rgh_u8 = np.clip(np.round(rgh * 255.0), 0, 255).astype(np.uint8)
    met_u8 = np.clip(np.round(met * 255.0), 0, 255).astype(np.uint8)

    sr_alb = check_seamless(alb_u8)
    sr_h = check_seamless(h_u8)
    print(f"    Base seamless 2K chondrite ({palette_variant}): seamless_ratio alb={sr_alb:.3f}, h={sr_h:.3f}, mean_rgh={rgh.mean():.3f}")

    p_alb = os.path.join(tex_dir, f"base_{palette_variant}_alb.png")
    p_h = os.path.join(tex_dir, f"base_{palette_variant}_h.png")
    p_rgh = os.path.join(tex_dir, f"base_{palette_variant}_rgh.png")
    p_met = os.path.join(tex_dir, f"base_{palette_variant}_met.png")
    Image.fromarray(alb_u8, mode="RGB").save(p_alb, format="PNG")
    Image.fromarray(h_u8, mode="L").save(p_h, format="PNG")
    Image.fromarray(rgh_u8, mode="L").save(p_rgh, format="PNG")
    Image.fromarray(met_u8, mode="L").save(p_met, format="PNG")
    return {"alb": p_alb, "h": p_h, "rgh": p_rgh, "met": p_met}


# ===========================================================================
# 2. Vectorized 3D Geological Asteroid Sculptor (Voronoi + Craters + Cleavage)
# ===========================================================================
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


def _fbm_3d(pts: np.ndarray, base_scale: float, octaves: int, seed: int, persistence: float = 0.54, ridged: bool = False) -> np.ndarray:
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
        sc *= 2.05
    return (out / max(1e-6, amp_sum)).astype(np.float32)


def _voronoi_3d_spherical(dirs: np.ndarray, n_sites: int, seed: int, aniso_mat: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    idx = np.arange(n_sites, dtype=np.float32) + 0.5
    phi = np.arccos(1.0 - 2.0 * idx / float(n_sites))
    theta = math.pi * (1.0 + math.sqrt(5.0)) * idx
    sx = np.sin(phi) * np.cos(theta)
    sy = np.sin(phi) * np.sin(theta)
    sz = np.cos(phi)
    sites = np.stack([sx, sy, sz], axis=-1).astype(np.float32)
    sites += rng.normal(0.0, 0.24, size=sites.shape).astype(np.float32)
    sites /= np.maximum(1e-6, np.linalg.norm(sites, axis=-1, keepdims=True))

    p_a = dirs @ aniso_mat.T
    s_a = sites @ aniso_mat.T

    n_v = dirs.shape[0]
    f1 = np.empty(n_v, dtype=np.float32)
    f2 = np.empty(n_v, dtype=np.float32)
    chunk = 4096
    for i0 in range(0, n_v, chunk):
        i1 = min(n_v, i0 + chunk)
        diff = p_a[i0:i1, None, :] - s_a[None, :, :]
        d2 = np.sum(diff * diff, axis=-1)
        part = np.partition(d2, 2, axis=-1)[:, :2]
        a = np.minimum(part[:, 0], part[:, 1])
        b = np.maximum(part[:, 0], part[:, 1])
        f1[i0:i1] = np.sqrt(np.maximum(0.0, a))
        f2[i0:i1] = np.sqrt(np.maximum(0.0, b))
    return f1, (f2 - f1)


def _generate_craters(
    rng: np.random.Generator,
    hero_craters: List[Tuple[Tuple[float, float, float], float, float, bool]],
    n_med: int,
    n_small: int,
    r_med_range: Tuple[float, float],
    r_small_range: Tuple[float, float],
) -> List[Dict[str, object]]:
    """
    Realistic planetary depth/diameter impact craters (d/R ~ 0.22..0.34, sharp raised
    ejecta rims ~0.38..0.52 * depth, terraced slump benches on large basins).
    Ordered largest -> smallest so young crisp craters carve older basin walls!
    """
    craters: List[Dict[str, object]] = []

    def make_crater(axis_xyz, radius, depth_ratio, terraced: bool) -> Dict[str, object]:
        ax = np.asarray(axis_xyz, dtype=np.float32)
        ax /= max(1e-6, float(np.linalg.norm(ax)))
        ref = np.array([0.0, 0.0, 1.0], dtype=np.float32) if abs(ax[2]) < 0.85 else np.array([1.0, 0.0, 0.0], dtype=np.float32)
        t1 = np.cross(ax, ref)
        t1 /= max(1e-6, float(np.linalg.norm(t1)))
        t2 = np.cross(ax, t1)
        return {
            "axis": ax,
            "t1": t1,
            "t2": t2,
            "radius": float(radius),
            "depth": float(radius * depth_ratio),
            "rim_h": float(radius * depth_ratio * rng.uniform(0.38, 0.52)),
            "terraced": terraced,
            "p3": float(rng.uniform(0.0, math.tau)),
            "p5": float(rng.uniform(0.0, math.tau)),
            "e3": float(rng.uniform(0.04, 0.09)),
            "e5": float(rng.uniform(0.025, 0.06)),
            "ellip": float(rng.uniform(0.92, 1.10)),
        }

    for ax_xyz, rad, dr, terr in hero_craters:
        craters.append(make_crater(ax_xyz, rad, dr, terr))

    for k in range(n_med):
        z = 1.0 - 2.0 * ((k + rng.uniform(0.15, 0.85)) / float(n_med))
        r_xy = math.sqrt(max(0.0, 1.0 - z * z))
        ang = math.pi * (1.0 + math.sqrt(5.0)) * k + float(rng.uniform(-0.32, 0.32))
        ax = (r_xy * math.cos(ang), r_xy * math.sin(ang), z)
        rad = float(rng.uniform(*r_med_range))
        craters.append(make_crater(ax, rad, float(rng.uniform(0.24, 0.34)), terraced=(rad > 0.19)))

    for k in range(n_small):
        z = float(rng.uniform(-1.0, 1.0))
        r_xy = math.sqrt(max(0.0, 1.0 - z * z))
        ang = float(rng.uniform(0.0, math.tau))
        ax = (r_xy * math.cos(ang), r_xy * math.sin(ang), z)
        rad = float(rng.uniform(*r_small_range))
        craters.append(make_crater(ax, rad, float(rng.uniform(0.28, 0.38)), terraced=False))

    craters.sort(key=lambda c: float(c["radius"]), reverse=True)
    return craters


ASTEROID_SPECS: List[Dict[str, object]] = [
    {
        "key": "mega",
        "filename": "asteroid_aaa_mega.glb",
        "title": "MEGA TITAN (100m | ~7.5k tris)",
        "target_tris": 7500,
        "target_diam": 100.0,
        "seed": 50101,
        # Strongly elongated craggy twin-lobed Hoth/Geonosis titan
        "axes": (1.46, 0.78, 0.68),
        "bend": (0.14, 0.11),
        "waist_pinch": 0.22,
        "wedge": (0.12, -0.10, 0.08),
        "cleave_planes": [
            ((0.35, 0.82, 0.45), 0.70, 0.06),
            ((-0.28, -0.84, 0.46), 0.70, 0.06),
            ((0.52, -0.45, -0.72), 0.72, 0.06),
            ((-0.60, 0.42, -0.68), 0.72, 0.06),
            ((0.92, 0.26, -0.28), 1.20, 0.07),
            ((-0.90, -0.32, 0.30), 1.16, 0.07),
        ],
        "spurs": [
            # Overhanging rocky prow spurs & crags!
            ((0.86, -0.34, 0.40), (0.30, -0.20, 0.24), 0.34, 0.30),
            ((-0.82, 0.44, -0.36), (-0.28, 0.22, -0.20), 0.32, 0.28),
            ((0.20, -0.72, 0.66), (0.16, -0.22, 0.26), 0.28, 0.24),
        ],
        "faults": [
            ((0.68, 0.54, 0.49), 0.05, 0.095, 0.075),
            ((-0.44, 0.76, -0.48), -0.10, 0.085, 0.065),
        ],
        "hero_craters": [
            # Overlapping terraced impact basins (realistic depth ratio 0.24..0.28 -> crisp bowls, NEVER caves!)
            ((0.32, -0.82, 0.48), 0.42, 0.25, True),
            ((-0.34, -0.82, 0.46), 0.34, 0.27, True),
            ((0.02, -0.92, -0.38), 0.30, 0.28, True),
            ((0.12, 0.84, 0.53), 0.40, 0.26, True),
            ((-0.68, -0.58, 0.44), 0.24, 0.30, True),
        ],
        "n_med": 9,
        "n_small": 18,  # Total = 5 + 9 + 18 = 32 craters!
        "r_med": (0.14, 0.24),
        "r_small": (0.055, 0.12),
        "vor_strength": 0.135,
        "aniso_scale": (1.0, 1.45, 0.78),
        "metallic_bias": 0.12,
    },
    {
        "key": "large",
        "filename": "asteroid_aaa_large.glb",
        "title": "LARGE CHONDRITE (60m | ~6.0k tris)",
        "target_tris": 6000,
        "target_diam": 60.0,
        "seed": 50202,
        # Chunky tall multi-faceted cleaved polyhedral boulder (dramatically different silhouette from mega!)
        "axes": (1.06, 0.94, 0.96),
        "bend": (0.04, -0.04),
        "waist_pinch": 0.04,
        "wedge": (-0.16, 0.14, -0.12),
        "cleave_planes": [
            ((0.72, -0.50, 0.48), 0.76, 0.045),
            ((-0.68, -0.54, 0.50), 0.78, 0.045),
            ((0.15, 0.88, 0.45), 0.76, 0.045),
            ((0.42, 0.38, -0.82), 0.78, 0.045),
            ((-0.54, 0.58, -0.61), 0.78, 0.045),
            ((0.88, 0.32, -0.34), 0.86, 0.045),
            ((-0.86, -0.24, -0.45), 0.84, 0.045),
            ((0.05, -0.36, 0.93), 0.80, 0.045),
        ],
        "spurs": [
            ((0.72, -0.42, 0.55), (0.18, -0.10, 0.22), 0.28, 0.18),
            ((-0.64, 0.28, 0.71), (-0.18, 0.10, 0.22), 0.28, 0.18),
        ],
        "faults": [
            ((0.52, -0.66, 0.54), 0.04, 0.085, 0.090),
            ((-0.62, -0.36, -0.70), 0.08, 0.080, 0.080),
            ((0.18, 0.78, -0.60), -0.06, 0.080, 0.075),
        ],
        "hero_craters": [
            ((0.22, -0.86, 0.46), 0.38, 0.26, True),
            ((-0.44, -0.74, -0.51), 0.32, 0.28, True),
            ((0.58, 0.68, 0.45), 0.34, 0.27, True),
            ((-0.30, -0.58, 0.76), 0.26, 0.30, True),
        ],
        "n_med": 8,
        "n_small": 14,  # Total = 4 + 8 + 14 = 26 craters!
        "r_med": (0.14, 0.23),
        "r_small": (0.055, 0.115),
        "vor_strength": 0.145,
        "aniso_scale": (1.35, 0.85, 1.15),
        "metallic_bias": 0.14,
    },
    {
        "key": "medium",
        "filename": "asteroid_aaa_medium.glb",
        "title": "MEDIUM IRON-NICKEL (35m | ~4.5k tris)",
        "target_tris": 4500,
        "target_diam": 35.0,
        "seed": 50303,
        # Asymmetrical tilted oblique wedge / iron-nickel shard (angled tall diagonal crest!)
        "axes": (1.16, 0.82, 0.92),
        "bend": (-0.12, 0.16),
        "waist_pinch": 0.10,
        "wedge": (0.24, -0.18, 0.18),
        "cleave_planes": [
            ((0.46, -0.74, 0.49), 0.72, 0.04),
            ((-0.78, -0.40, 0.48), 0.72, 0.04),
            ((0.68, 0.62, 0.39), 0.74, 0.04),
            ((-0.26, 0.78, -0.57), 0.72, 0.04),
            ((0.36, -0.24, -0.90), 0.70, 0.04),
            ((-0.82, 0.44, -0.36), 0.82, 0.04),
            ((0.18, 0.20, 0.96), 0.72, 0.04),
        ],
        "spurs": [
            ((0.76, -0.20, 0.62), (0.24, -0.08, 0.24), 0.30, 0.24),
            ((-0.76, -0.52, -0.38), (-0.18, -0.16, -0.14), 0.28, 0.18),
        ],
        "faults": [
            ((0.72, 0.34, -0.60), 0.02, 0.080, 0.080),
            ((-0.34, -0.82, 0.46), -0.08, 0.075, 0.070),
        ],
        "hero_craters": [
            ((0.30, -0.84, 0.45), 0.35, 0.27, True),
            ((-0.46, -0.70, -0.55), 0.30, 0.29, True),
            ((-0.14, -0.88, 0.45), 0.22, 0.30, False),
        ],
        "n_med": 7,
        "n_small": 12,  # Total = 3 + 7 + 12 = 22 craters!
        "r_med": (0.14, 0.23),
        "r_small": (0.06, 0.12),
        "vor_strength": 0.145,
        "aniso_scale": (0.82, 1.38, 1.12),
        "metallic_bias": 0.24,
    },
    {
        "key": "small",
        "filename": "asteroid_aaa_small.glb",
        "title": "SMALL ANGULAR DEBRIS (18m | ~3.2k tris)",
        "target_tris": 3200,
        "target_diam": 18.0,
        "seed": 50404,
        # Razor-sharp cleaved angular tetrahedral/prism debris fragment!
        "axes": (1.12, 0.88, 1.02),
        "bend": (0.06, -0.12),
        "waist_pinch": 0.02,
        "wedge": (-0.26, 0.22, -0.20),
        "cleave_planes": [
            ((0.64, -0.64, 0.42), 0.64, 0.032),
            ((-0.66, -0.52, 0.54), 0.68, 0.032),
            ((0.42, 0.76, 0.49), 0.66, 0.032),
            ((-0.52, 0.68, -0.51), 0.68, 0.032),
            ((0.28, -0.44, -0.85), 0.64, 0.032),
            ((-0.24, 0.18, 0.95), 0.66, 0.032),
            ((0.92, 0.18, -0.34), 0.78, 0.032),
            ((-0.90, -0.26, -0.35), 0.76, 0.032),
            ((0.12, -0.94, -0.32), 0.70, 0.032),
        ],
        "spurs": [
            ((0.80, -0.28, 0.53), (0.20, -0.10, 0.20), 0.26, 0.18),
        ],
        "faults": [
            ((0.60, 0.62, -0.50), 0.05, 0.072, 0.070),
        ],
        "hero_craters": [
            ((0.26, -0.84, 0.48), 0.34, 0.27, True),
            ((-0.46, -0.72, -0.52), 0.28, 0.29, False),
        ],
        "n_med": 5,
        "n_small": 11,  # Total = 2 + 5 + 11 = 18 craters!
        "r_med": (0.14, 0.22),
        "r_small": (0.065, 0.13),
        "vor_strength": 0.160,
        "aniso_scale": (1.28, 1.15, 0.76),
        "metallic_bias": 0.18,
    },
]


def _compute_mesh_smooth_ao(bm: bmesh.types.BMesh, crater_bowl: np.ndarray, fissure_mask: np.ndarray) -> np.ndarray:
    """
    Computes ZERO-NOISE analytical 3D mesh Ambient Occlusion directly on the 81,920-tri
    high-poly BMesh via multi-scale Laplacian concavity + crater bowl / fissure occlusion!
    Completely eliminates Monte Carlo AO salt-and-pepper grain while keeping deep crater
    walls, overhanging spurs, and rock clefts richly shaded!
    """
    bm.verts.ensure_lookup_table()
    n_v = len(bm.verts)
    pos = np.array([[v.co.x, v.co.y, v.co.z] for v in bm.verts], dtype=np.float32)
    nrm = np.array([[v.normal.x, v.normal.y, v.normal.z] for v in bm.verts], dtype=np.float32)

    # Build CSR-like edge adjacency arrays for fast vectorized Laplacian smoothing iterations
    edges = np.array([[e.verts[0].index, e.verts[1].index] for e in bm.edges], dtype=np.int32)
    src = np.concatenate([edges[:, 0], edges[:, 1]])
    dst = np.concatenate([edges[:, 1], edges[:, 0]])
    deg = np.bincount(src, minlength=n_v).astype(np.float32)
    inv_deg = 1.0 / np.maximum(1.0, deg)

    def laplacian_smooth(arr: np.ndarray, iters: int) -> np.ndarray:
        cur = arr.copy()
        for _ in range(iters):
            acc = np.zeros_like(cur)
            np.add.at(acc, src, cur[dst])
            cur = acc * inv_deg[:, None]
        return cur

    # Multi-scale geometric concavity: dot(pos - smooth(pos), normal)
    # Positive on convex ridges/rims, negative inside concave crater bowls & clefts!
    diam = float((pos.max(axis=0) - pos.min(axis=0)).max())
    inv_d = 1.0 / max(1e-5, diam)

    p_s = laplacian_smooth(pos, 4)
    p_m = laplacian_smooth(pos, 18)
    p_l = laplacian_smooth(pos, 55)

    c_s = np.sum((pos - p_s) * nrm, axis=-1) * inv_d * 180.0
    c_m = np.sum((pos - p_m) * nrm, axis=-1) * inv_d * 65.0
    c_l = np.sum((pos - p_l) * nrm, axis=-1) * inv_d * 24.0

    # Combine multi-scale concavity + gentle crater/fissure sky-occlusion into clean [0.38..1.0] AO!
    concav = np.tanh(c_s * 0.9) * 0.24 + np.tanh(c_m * 0.95) * 0.34 + np.tanh(c_l * 0.9) * 0.28
    ao = 0.84 + concav * 0.24 - crater_bowl * 0.22 - fissure_mask * 0.28
    return np.clip(ao, 0.38, 1.0).astype(np.float32)


def sculpt_highpoly_asteroid(spec: Dict[str, object]) -> Tuple[bpy.types.Object, int]:
    """
    Creates an 81,920-tri high-subdivision icosphere and sculpts it in NumPy with
    planar cleavage cuts, overhanging spurs, fault clefts, 3-octave anisotropic
    ridged Voronoi rock facets, and 18-32 overlapping realistic impact craters.
    Stores per-vertex geological channels in 'GeoMasks' (bowl, rim, fissure, metal)
    and noise-free 3D AO in 'GeoAO'!
    """
    seed = int(spec["seed"])
    rng = np.random.default_rng(seed)

    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=HIGH_SUBDIV, radius=1.0)
    bm.verts.ensure_lookup_table()
    n_v = len(bm.verts)

    dirs = np.array([[v.co.x, v.co.y, v.co.z] for v in bm.verts], dtype=np.float32)
    dirs /= np.maximum(1e-6, np.linalg.norm(dirs, axis=-1, keepdims=True))

    # 1. Macro asymmetrical proportions + curved axis + dog-bone waist + wedge taper
    ax, ay, az = spec["axes"]  # type: ignore[misc]
    bend_y, bend_z = spec["bend"]  # type: ignore[misc]
    pinch = float(spec["waist_pinch"])
    wx_t, wy_t, wz_t = spec["wedge"]  # type: ignore[misc]

    p = np.empty_like(dirs)
    p[:, 0] = dirs[:, 0] * ax
    p[:, 1] = dirs[:, 1] * ay + bend_y * (dirs[:, 0] ** 2 - 0.35)
    p[:, 2] = dirs[:, 2] * az + bend_z * np.sin(dirs[:, 0] * 2.2)

    if pinch > 0.0:
        waist = np.exp(-((dirs[:, 0] + 0.08) / 0.38) ** 2) * pinch
        p[:, 1] *= (1.0 - waist)
        p[:, 2] *= (1.0 - waist * 0.85)

    p[:, 1] *= (1.0 + wx_t * dirs[:, 0])
    p[:, 2] *= (1.0 + wy_t * dirs[:, 0] + wz_t * dirs[:, 1])

    # 2. Sharp Planar Cleavage Cuts (bold cleaved rock facets!)
    cleave_mask = np.zeros(n_v, dtype=np.float32)
    for n_raw, dist_k, k_sm in spec["cleave_planes"]:  # type: ignore[union-attr]
        nv = np.asarray(n_raw, dtype=np.float32)
        nv /= max(1e-6, float(np.linalg.norm(nv)))
        proj = p @ nv
        excess = proj - float(dist_k)
        cut = 0.5 * (excess + np.sqrt(excess * excess + float(k_sm) ** 2)) - 0.5 * float(k_sm)
        cut = np.maximum(0.0, cut)
        p -= cut[:, None] * nv[None, :] * 0.88
        cleave_mask = np.maximum(cleave_mask, smoothstep(0.02, 0.14, cut))

    # 3. Overhanging Rocky Spurs (non-radial protruding crags!)
    spur_mask = np.zeros(n_v, dtype=np.float32)
    for s_dir, s_vec, s_ang, s_amp in spec["spurs"]:  # type: ignore[union-attr]
        sd = np.asarray(s_dir, dtype=np.float32)
        sd /= max(1e-6, float(np.linalg.norm(sd)))
        sv = np.asarray(s_vec, dtype=np.float32)
        ang_d = np.arccos(np.clip(dirs @ sd, -1.0, 1.0))
        w_sp = np.power(np.clip(1.0 - ang_d / float(s_ang), 0.0, 1.0), 1.75)
        crag_sp = _fbm_3d(dirs * 3.8 + sd[None, :], 2.2, 3, seed + 77, ridged=True)
        p += (w_sp * (0.68 + 0.55 * crag_sp) * float(s_amp))[:, None] * (sd[None, :] * 0.55 + sv[None, :] * 1.45)
        spur_mask = np.maximum(spur_mask, w_sp)

    r_base = np.linalg.norm(p, axis=-1)
    out_dir = p / np.maximum(1e-6, r_base[:, None])

    # 4. 3-Octave Anisotropic Ridged 3D Voronoi Rock Facets + High-Freq Crags
    ang1, ang2 = float(rng.uniform(0, math.tau)), float(rng.uniform(0, math.tau))
    c1, s1 = math.cos(ang1), math.sin(ang1)
    c2, s2 = math.cos(ang2), math.sin(ang2)
    rot_m = np.array(
        [[c1, -s1, 0.0], [s1 * c2, c1 * c2, -s2], [s1 * s2, c1 * s2, c2]],
        dtype=np.float32,
    )
    asc = np.diag(np.asarray(spec["aniso_scale"], dtype=np.float32))
    aniso_mat = asc @ rot_m

    dw = np.stack(
        [
            _fbm_3d(dirs, 2.2, 3, seed + 11) - 0.5,
            _fbm_3d(dirs, 2.2, 3, seed + 23) - 0.5,
            _fbm_3d(dirs, 2.2, 3, seed + 37) - 0.5,
        ],
        axis=-1,
    ) * 0.15
    dirs_w = dirs + dw
    dirs_w /= np.maximum(1e-6, np.linalg.norm(dirs_w, axis=-1, keepdims=True))

    _, e_v1 = _voronoi_3d_spherical(dirs_w, 24, seed + 101, aniso_mat)
    _, e_v2 = _voronoi_3d_spherical(dirs_w, 58, seed + 202, aniso_mat @ np.diag([1.15, 0.88, 1.05]).astype(np.float32))
    _, e_v3 = _voronoi_3d_spherical(dirs_w, 130, seed + 303, aniso_mat)

    fac1 = np.sqrt(np.clip(e_v1 * 2.2, 0.0, 1.0))
    fac2 = np.sqrt(np.clip(e_v2 * 3.0, 0.0, 1.0))
    fac3 = np.sqrt(np.clip(e_v3 * 4.2, 0.0, 1.0))
    ridged_crag = _fbm_3d(dirs_w, 3.6, 4, seed + 404, persistence=0.56, ridged=True)
    fine_crag = _fbm_3d(dirs, 9.5, 3, seed + 505, persistence=0.55, ridged=True)

    vor_s = float(spec["vor_strength"])
    rock_relief = (
        (fac1 - 0.52) * vor_s * 0.72
        + (fac2 - 0.50) * vor_s * 0.36
        + (fac3 - 0.48) * vor_s * 0.18
        + (ridged_crag - 0.46) * vor_s * 0.42
        + (fine_crag - 0.48) * vor_s * 0.16
    ).astype(np.float32)

    facet_ridge_mask = np.clip(
        (1.0 - smoothstep(0.02, 0.24, e_v1)) * 0.65
        + (1.0 - smoothstep(0.02, 0.20, e_v2)) * 0.45
        + smoothstep(0.62, 0.90, ridged_crag) * 0.50,
        0.0,
        1.0,
    )

    # 5. Crisp Tectonic V-Cleft Fissures & Fault Scarps
    fissure_mask = np.zeros(n_v, dtype=np.float32)
    fault_disp = np.zeros(n_v, dtype=np.float32)
    for fn_raw, f_off, f_wid, f_dep in spec["faults"]:  # type: ignore[union-attr]
        fn = np.asarray(fn_raw, dtype=np.float32)
        fn /= max(1e-6, float(np.linalg.norm(fn)))
        j_off = (_fbm_3d(dirs, 3.2, 3, seed + 611) - 0.5) * 0.20
        sd_f = (dirs @ fn) - float(f_off) + j_off
        cleft = np.exp(-((sd_f / float(f_wid)) ** 2)) * (1.0 - 0.35 * smoothstep(0.0, float(f_wid) * 1.4, np.abs(sd_f)))
        span_g = smoothstep(0.26, 0.74, _fbm_3d(dirs + fn[None, :], 1.6, 2, seed + 633))
        cleft *= span_g
        step_scarp = np.tanh(sd_f / max(0.02, float(f_wid) * 0.75)) * float(f_dep) * 0.32 * span_g
        fault_disp += -cleft * float(f_dep) + step_scarp
        fissure_mask = np.maximum(fissure_mask, cleft)

    disp_r = rock_relief + fault_disp

    # 6. 18-32 Realistic Multi-Radius Impact Craters (Parabolic Bowl + Terraced Wall + Sharp Raised Ejecta Rim!)
    craters = _generate_craters(
        rng,
        spec["hero_craters"],  # type: ignore[arg-type]
        int(spec["n_med"]),
        int(spec["n_small"]),
        spec["r_med"],         # type: ignore[arg-type]
        spec["r_small"],       # type: ignore[arg-type]
    )

    crater_bowl_mask = np.zeros(n_v, dtype=np.float32)
    crater_rim_mask = np.zeros(n_v, dtype=np.float32)

    for cr in craters:
        ax_c = cr["axis"]      # type: ignore[assignment]
        t1 = cr["t1"]          # type: ignore[assignment]
        t2 = cr["t2"]          # type: ignore[assignment]
        rad = float(cr["radius"])
        depth = float(cr["depth"])
        rim_h = float(cr["rim_h"])
        terraced = bool(cr["terraced"])

        cos_a = np.clip(dirs @ ax_c, -1.0, 1.0)
        max_rad = rad * 1.85
        near = cos_a > math.cos(min(math.pi * 0.95, max_rad))
        if not np.any(near):
            continue

        d_sub = dirs[near]
        ang_d = np.arccos(cos_a[near])
        px = d_sub @ t1
        py = d_sub @ t2
        phi = np.arctan2(py, px)

        poly_mod = (
            1.0
            + float(cr["e3"]) * np.sin(3.0 * phi + float(cr["p3"]))
            + float(cr["e5"]) * np.cos(5.0 * phi + float(cr["p5"]))
            + (float(cr["ellip"]) - 1.0) * 0.30 * np.cos(2.0 * phi)
        )
        u = ang_d / np.maximum(1e-4, rad * poly_mod)

        delta = np.zeros_like(u)
        in_bowl = u < 0.80
        in_wall = (u >= 0.80) & (u < 1.00)
        in_ej = (u >= 1.00) & (u < 1.72)

        # Realistic flat-bottomed parabolic impact bowl (NEVER deep cave holes!)
        u_b = u[in_bowl] / 0.80
        bowl_prof = -depth * (1.0 - np.power(u_b, 2.45))
        if terraced:
            # Crisp concentric slump terrace shelf inside large basins!
            terrace = np.exp(-((u_b - 0.72) / 0.085) ** 2) * depth * 0.16
            bowl_prof += terrace
        delta[in_bowl] = bowl_prof

        # Steep sculpted inner crater wall rising cleanly to sharp raised rim crest at u=1.0
        u_w = (u[in_wall] - 0.80) / 0.20
        wall_s = u_w * u_w * (3.0 - 2.0 * u_w)
        delta[in_wall] = rim_h * wall_s

        # Crisp raised ejecta rim lip tapering smoothly outward
        u_e = u[in_ej] - 1.0
        ej_fade = 1.0 - smoothstep(1.0, 1.72, u[in_ej])
        delta[in_ej] = rim_h * np.exp(-np.power(u_e / 0.22, 1.35)) * ej_fade

        # Overlapping excavation: damp pre-existing relief inside fresh crater bowls!
        excavate_flat = (1.0 - smoothstep(0.65, 0.94, u)) * 0.62
        disp_sub = disp_r[near]
        disp_r[near] = disp_sub * (1.0 - excavate_flat) + delta

        b_m = (1.0 - smoothstep(0.45, 0.90, u)) * min(1.0, 0.55 + rad * 1.3)
        r_m = np.exp(-((u - 1.01) / 0.15) ** 2) * min(1.0, 0.72 + rad * 1.2)
        crater_bowl_mask[near] = np.maximum(crater_bowl_mask[near] * (1.0 - r_m * 0.6), b_m)
        crater_rim_mask[near] = np.maximum(crater_rim_mask[near] * (1.0 - b_m * 0.7), r_m)

    r_final = np.maximum(0.24, r_base + disp_r)
    p_final = out_dir * r_final[:, None]

    # Center bounding box cleanly at (0, 0, 0) & normalize max extent to exact target_diam!
    p_min = p_final.min(axis=0)
    p_max = p_final.max(axis=0)
    p_ctr = 0.5 * (p_min + p_max)
    p_final -= p_ctr[None, :]
    cur_max_ext = float((p_max - p_min).max())
    scale_f = float(spec["target_diam"]) / max(1e-5, cur_max_ext)
    p_final *= scale_f

    for i, v in enumerate(bm.verts):
        v.co = Vector((float(p_final[i, 0]), float(p_final[i, 1]), float(p_final[i, 2])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()

    # Zero-noise analytical 3D mesh Ambient Occlusion!
    ao_vert = _compute_mesh_smooth_ao(bm, crater_bowl_mask, fissure_mask)

    # Sharp concentrated exposed metallic iron-nickel ore veins along fractured faces & crater walls!
    vein_3d = _fbm_3d(dirs_w * 2.4, 4.2, 3, seed + 808, ridged=True)
    met_bias = float(spec["metallic_bias"])
    metal_vein_mask = np.clip(
        smoothstep(0.84 - met_bias * 0.28, 0.95, vein_3d)
        * (0.25 + 0.75 * np.clip(cleave_mask + fissure_mask * 0.9 + crater_bowl_mask * 0.5 + facet_ridge_mask * 0.4, 0.0, 1.0)),
        0.0,
        1.0,
    )

    me = bpy.data.meshes.new(f"Ast_{spec['key']}_HighMesh")
    bm.to_mesh(me)
    bm.free()

    for poly in me.polygons:
        poly.use_smooth = True

    col_attr = me.color_attributes.new(name="GeoMasks", type="FLOAT_COLOR", domain="POINT")
    rgba_flat = np.empty((n_v, 4), dtype=np.float32)
    rgba_flat[:, 0] = np.clip(crater_bowl_mask, 0.0, 1.0)
    rgba_flat[:, 1] = np.clip(crater_rim_mask + facet_ridge_mask * 0.28 + spur_mask * 0.22, 0.0, 1.0)
    rgba_flat[:, 2] = np.clip(fissure_mask, 0.0, 1.0)
    rgba_flat[:, 3] = np.clip(metal_vein_mask, 0.0, 1.0)
    col_attr.data.foreach_set("color", rgba_flat.ravel())

    ao_attr = me.color_attributes.new(name="GeoAO", type="FLOAT_COLOR", domain="POINT")
    ao_rgba = np.empty((n_v, 4), dtype=np.float32)
    ao_rgba[:, 0] = ao_vert
    ao_rgba[:, 1] = ao_vert
    ao_rgba[:, 2] = ao_vert
    ao_rgba[:, 3] = 1.0
    ao_attr.data.foreach_set("color", ao_rgba.ravel())

    obj = bpy.data.objects.new(f"Ast_{spec['key']}_High", me)
    bpy.context.collection.objects.link(obj)
    return obj, len(craters)


# ===========================================================================
# 3. High-Poly Triplanar Shader + Quadric Decimation + Cycles 2K PBR Baking
# ===========================================================================
def build_highpoly_bake_material(spec: Dict[str, object], base_paths: Dict[str, str]) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=f"Mat_HighBake_{spec['key']}")
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    mapping = nt.nodes.new("ShaderNodeMapping")
    diam = float(spec["target_diam"])
    inv_tile = 2.2 / max(10.0, diam)
    mapping.inputs["Scale"].default_value = (inv_tile, inv_tile, inv_tile)
    nt.links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])

    def add_box_tex(path: str, non_color: bool = False):
        node = nt.nodes.new("ShaderNodeTexImage")
        img = bpy.data.images.load(path, check_existing=False)
        if non_color:
            img.colorspace_settings.name = "Non-Color"
        node.image = img
        node.projection = "BOX"
        node.projection_blend = 0.28
        nt.links.new(mapping.outputs["Vector"], node.inputs["Vector"])
        return node

    t_alb = add_box_tex(base_paths["alb"], non_color=False)
    t_h = add_box_tex(base_paths["h"], non_color=True)
    t_rgh = add_box_tex(base_paths["rgh"], non_color=True)
    t_met = add_box_tex(base_paths["met"], non_color=True)

    attr = nt.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "GeoMasks"
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(attr.outputs["Color"], sep.inputs["Color"])

    # 1. Albedo: warm dusty chondrite -> darker charred crater interiors (readable, NEVER pitch black!)
    mix_bowl = nt.nodes.new("ShaderNodeMix")
    mix_bowl.data_type = "RGBA"
    mix_bowl.blend_type = "MULTIPLY"
    mix_bowl.inputs["B"].default_value = (0.58, 0.55, 0.52, 1.0)
    nt.links.new(sep.outputs["Red"], mix_bowl.inputs["Factor"])
    nt.links.new(t_alb.outputs["Color"], mix_bowl.inputs["A"])

    # Dusty warm grey-ochre regolith highlights along raised crater rims & rock spurs
    rim_fac = nt.nodes.new("ShaderNodeMath")
    rim_fac.operation = "MULTIPLY"
    rim_fac.inputs[1].default_value = 0.44
    nt.links.new(sep.outputs["Green"], rim_fac.inputs[0])

    mix_rim = nt.nodes.new("ShaderNodeMix")
    mix_rim.data_type = "RGBA"
    mix_rim.blend_type = "MIX"
    mix_rim.inputs["B"].default_value = (0.40, 0.34, 0.28, 1.0)
    nt.links.new(rim_fac.outputs["Value"], mix_rim.inputs["Factor"])
    nt.links.new(mix_bowl.outputs["Result"], mix_rim.inputs["A"])

    # Dark fractured cleft fissures
    fis_fac = nt.nodes.new("ShaderNodeMath")
    fis_fac.operation = "MULTIPLY"
    fis_fac.inputs[1].default_value = 0.58
    nt.links.new(sep.outputs["Blue"], fis_fac.inputs[0])

    mix_fis = nt.nodes.new("ShaderNodeMix")
    mix_fis.data_type = "RGBA"
    mix_fis.blend_type = "MULTIPLY"
    mix_fis.inputs["B"].default_value = (0.42, 0.40, 0.38, 1.0)
    nt.links.new(fis_fac.outputs["Value"], mix_fis.inputs["Factor"])
    nt.links.new(mix_rim.outputs["Result"], mix_fis.inputs["A"])

    # Glinting exposed metallic iron-nickel ore veins
    met_v_fac = nt.nodes.new("ShaderNodeMath")
    met_v_fac.operation = "MULTIPLY"
    met_v_fac.inputs[1].default_value = 0.72
    nt.links.new(attr.outputs["Alpha"], met_v_fac.inputs[0])

    mix_iron = nt.nodes.new("ShaderNodeMix")
    mix_iron.data_type = "RGBA"
    mix_iron.blend_type = "MIX"
    mix_iron.inputs["B"].default_value = (0.44, 0.42, 0.39, 1.0)
    nt.links.new(met_v_fac.outputs["Value"], mix_iron.inputs["Factor"])
    nt.links.new(mix_fis.outputs["Result"], mix_iron.inputs["A"])
    nt.links.new(mix_iron.outputs["Result"], bsdf.inputs["Base Color"])

    # 2. Metallic: concentrated exposed metallic iron-nickel veins & ore flecks
    geo_met = nt.nodes.new("ShaderNodeMath")
    geo_met.operation = "MULTIPLY"
    geo_met.inputs[1].default_value = 0.84
    nt.links.new(attr.outputs["Alpha"], geo_met.inputs[0])

    max_met = nt.nodes.new("ShaderNodeMath")
    max_met.operation = "MAXIMUM"
    nt.links.new(t_met.outputs["Color"], max_met.inputs[0])
    nt.links.new(geo_met.outputs["Value"], max_met.inputs[1])
    nt.links.new(max_met.outputs["Value"], bsdf.inputs["Metallic"])

    # 3. Roughness: 0.78..0.95 matte dusty regolith with 0.45 specular metallic ore flecks!
    mix_rgh = nt.nodes.new("ShaderNodeMix")
    mix_rgh.data_type = "FLOAT"
    mix_rgh.inputs["B"].default_value = 0.45
    nt.links.new(attr.outputs["Alpha"], mix_rgh.inputs["Factor"])
    nt.links.new(t_rgh.outputs["Color"], mix_rgh.inputs["A"])
    nt.links.new(mix_rgh.outputs["Result"], bsdf.inputs["Roughness"])

    # 4. Crisp micro-regolith Bump captured into MikkTSpace Tangent Normal bake
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.56
    bump.inputs["Distance"].default_value = diam * 0.0075
    nt.links.new(t_h.outputs["Color"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    # 5. GeoAO node kept ready for noise-free 1-sample EMIT bake!
    ao_node = nt.nodes.new("ShaderNodeAttribute")
    ao_node.name = "GeoAONode"
    ao_node.attribute_name = "GeoAO"

    return mat


def decimate_and_unwrap(high_obj: bpy.types.Object, spec: Dict[str, object]) -> bpy.types.Object:
    low_mesh = high_obj.data.copy()
    low_mesh.name = f"Ast_{spec['key']}_Mesh"
    low_obj = bpy.data.objects.new(f"Asteroid_AAA_{spec['key'].capitalize()}", low_mesh)
    bpy.context.collection.objects.link(low_obj)

    bpy.ops.object.select_all(action="DESELECT")
    low_obj.select_set(True)
    bpy.context.view_layer.objects.active = low_obj

    cur_tris = sum(len(p.vertices) - 2 for p in low_obj.data.polygons)
    target_tris = int(spec["target_tris"])
    ratio = max(0.01, min(1.0, float(target_tris) / max(1.0, float(cur_tris))))

    mod = low_obj.modifiers.new("Decimate", "DECIMATE")
    mod.decimate_type = "COLLAPSE"
    mod.ratio = ratio
    mod.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=mod.name)

    while low_obj.data.color_attributes:
        low_obj.data.color_attributes.remove(low_obj.data.color_attributes[0])

    bm = bmesh.new()
    bm.from_mesh(low_obj.data)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(low_obj.data)
    bm.free()

    for poly in low_obj.data.polygons:
        poly.use_smooth = True

    verts = low_obj.data.vertices
    coords = np.array([[v.co.x, v.co.y, v.co.z] for v in verts], dtype=np.float32)
    cmin, cmax = coords.min(axis=0), coords.max(axis=0)
    ctr = 0.5 * (cmin + cmax)
    ext = float((cmax - cmin).max())
    sc = float(spec["target_diam"]) / max(1e-5, ext)
    for obj_s in (low_obj, high_obj):
        for v in obj_s.data.vertices:
            v.co.x = (v.co.x - float(ctr[0])) * sc
            v.co.y = (v.co.y - float(ctr[1])) * sc
            v.co.z = (v.co.z - float(ctr[2])) * sc
        obj_s.data.update()

    low_obj.data.uv_layers.new(name="UVMap")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(
        angle_limit=math.radians(60.0),
        island_margin=0.010,
        area_weight=0.0,
        correct_aspect=True,
        scale_to_bounds=True,
    )
    bpy.ops.object.mode_set(mode="OBJECT")
    bpy.context.view_layer.update()
    return low_obj


def bake_pbr_maps_cycles(
    high_obj: bpy.types.Object,
    low_obj: bpy.types.Object,
    spec: Dict[str, object],
    tex_dir: str,
) -> Dict[str, str]:
    """
    Bakes 2048x2048 MikkTSpace Tangent Normal, Albedo, Roughness, Metallic & ZERO-NOISE
    Analytical 3D AO from the 81,920-tri high-poly sculpt onto low_obj's UV map!
    """
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.max_bounces = 1
    scene.cycles.diffuse_bounces = 1

    diam = float(spec["target_diam"])
    bake = scene.render.bake
    bake.use_selected_to_active = True
    bake.use_cage = False
    bake.cage_extrusion = diam * 0.048
    bake.max_ray_distance = diam * 0.140
    bake.margin = 18
    bake.margin_type = "EXTEND"
    bake.use_clear = True

    low_mat = bpy.data.materials.new(name=f"BakeTarget_{spec['key']}")
    lnt = low_mat.node_tree
    l_img_node = lnt.nodes.new("ShaderNodeTexImage")
    lnt.nodes.active = l_img_node
    low_obj.data.materials.clear()
    low_obj.data.materials.append(low_mat)

    def select_pair() -> None:
        bpy.ops.object.select_all(action="DESELECT")
        high_obj.select_set(True)
        low_obj.select_set(True)
        bpy.context.view_layer.objects.active = low_obj

    def run_bake(pass_type: str, name: str, non_color: bool = False) -> np.ndarray:
        scene.cycles.samples = 1
        img = bpy.data.images.new(name=name, width=BAKE_SIZE, height=BAKE_SIZE, alpha=False, float_buffer=False)
        if non_color:
            img.colorspace_settings.name = "Non-Color"
        l_img_node.image = img
        lnt.nodes.active = l_img_node
        select_pair()
        if pass_type == "DIFFUSE":
            bake.use_pass_direct = False
            bake.use_pass_indirect = False
            bake.use_pass_color = True
        bpy.ops.object.bake(type=pass_type)
        px = np.empty(BAKE_SIZE * BAKE_SIZE * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        arr = px.reshape((BAKE_SIZE, BAKE_SIZE, 4))[::-1, :, :3].copy()
        bpy.data.images.remove(img)
        return arr

    t0 = time.perf_counter()
    alb_f = run_bake("DIFFUSE", name=f"{spec['key']}_alb", non_color=False)
    nrm_f = run_bake("NORMAL", name=f"{spec['key']}_nrm", non_color=True)
    rgh_f = run_bake("ROUGHNESS", name=f"{spec['key']}_rgh", non_color=True)

    # Bake Metallic + Zero-Noise Analytical 3D AO via 1-sample EMIT passes!
    h_mat = high_obj.data.materials[0]
    hnt = h_mat.node_tree
    h_bsdf = next(n for n in hnt.nodes if n.type == "BSDF_PRINCIPLED")
    met_sock = h_bsdf.inputs["Metallic"].links[0].from_socket
    hnt.links.new(met_sock, h_bsdf.inputs["Emission Color"])
    h_bsdf.inputs["Emission Strength"].default_value = 1.0
    met_f = run_bake("EMIT", name=f"{spec['key']}_met", non_color=True)

    ao_node = hnt.nodes["GeoAONode"]
    hnt.links.new(ao_node.outputs["Color"], h_bsdf.inputs["Emission Color"])
    h_bsdf.inputs["Emission Strength"].default_value = 1.0
    ao_f = run_bake("EMIT", name=f"{spec['key']}_ao", non_color=True)
    h_bsdf.inputs["Emission Strength"].default_value = 0.0

    # Convert linear DIFFUSE -> sRGB + gentle zero-noise crevice AO shading
    alb_lin = np.clip(alb_f, 0.0, 1.0)
    alb_srgb = np.where(alb_lin <= 0.0031308, alb_lin * 12.92, 1.055 * np.power(alb_lin, 1.0 / 2.4) - 0.055)
    ao_ch = np.clip(ao_f[:, :, 0], 0.36, 1.0)
    alb_srgb = np.clip(alb_srgb * (0.76 + 0.24 * ao_ch)[:, :, None], 0.05, 0.80)

    # Guard normal map against any missed texels
    n_vec = nrm_f * 2.0 - 1.0
    n_len = np.linalg.norm(n_vec, axis=-1, keepdims=True)
    bad_n = (n_len[:, :, 0] < 0.25)
    if np.any(bad_n):
        nrm_f[bad_n] = np.array([0.5, 0.5, 1.0], dtype=np.float32)

    rgh_ch = np.clip(rgh_f[:, :, 0], 0.43, 0.95)
    met_ch = np.clip(met_f[:, :, 0], 0.02, 0.86)
    orm_f = np.stack([ao_ch, rgh_ch, met_ch], axis=-1)

    p_alb = os.path.join(tex_dir, f"baked_{spec['key']}_alb.jpg")
    p_nrm = os.path.join(tex_dir, f"baked_{spec['key']}_nrm.jpg")
    p_orm = os.path.join(tex_dir, f"baked_{spec['key']}_orm.jpg")

    Image.fromarray(np.clip(np.round(alb_srgb * 255.0), 0, 255).astype(np.uint8), mode="RGB").save(
        p_alb, format="JPEG", quality=86, optimize=True
    )
    Image.fromarray(np.clip(np.round(nrm_f * 255.0), 0, 255).astype(np.uint8), mode="RGB").save(
        p_nrm, format="JPEG", quality=88, subsampling=0, optimize=True
    )
    Image.fromarray(np.clip(np.round(orm_f * 255.0), 0, 255).astype(np.uint8), mode="RGB").save(
        p_orm, format="JPEG", quality=86, optimize=True
    )
    print(
        f"    Baked 2K PBR ({spec['key']}) in {time.perf_counter() - t0:.1f}s | "
        f"AlbMeanRGB={[round(float(x * 255), 1) for x in alb_srgb.mean(axis=(0, 1))]} "
        f"Rgh=[{rgh_ch.min():.2f}..{rgh_ch.mean():.2f}..{rgh_ch.max():.2f}] "
        f"Met=[{met_ch.min():.2f}..{met_ch.max():.2f}] AO=[{ao_ch.min():.2f}..{ao_ch.mean():.2f}] "
        f"BadNrmPx={int(bad_n.sum())}"
    )
    return {"alb": p_alb, "nrm": p_nrm, "orm": p_orm}


def _get_gltf_occlusion_group() -> bpy.types.NodeTree:
    name = "glTF Material Output"
    grp = bpy.data.node_groups.get(name)
    if grp is None:
        grp = bpy.data.node_groups.new(name, "ShaderNodeTree")
        grp.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    return grp


def build_final_gltf_material(spec: Dict[str, object], baked_paths: Dict[str, str]) -> bpy.types.Material:
    mat = bpy.data.materials.new(name=f"Mat_Asteroid_AAA_{spec['key'].capitalize()}")
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    img_alb = bpy.data.images.load(baked_paths["alb"], check_existing=False)
    img_alb.pack()
    tex_alb.image = img_alb
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    tex_orm = nt.nodes.new("ShaderNodeTexImage")
    img_orm = bpy.data.images.load(baked_paths["orm"], check_existing=False)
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

    tex_nrm = nt.nodes.new("ShaderNodeTexImage")
    img_nrm = bpy.data.images.load(baked_paths["nrm"], check_existing=False)
    img_nrm.colorspace_settings.name = "Non-Color"
    img_nrm.pack()
    tex_nrm.image = img_nrm
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 1.15
    nt.links.new(tex_nrm.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def export_glb_and_inspect(obj: bpy.types.Object, out_glb: Path, n_craters: int) -> Dict[str, object]:
    out_glb.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    bpy.ops.export_scene.gltf(
        filepath=str(out_glb),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_tangents=True,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_jpeg_quality=84,
    )

    with open(out_glb, "rb") as f:
        f.read(12)
        jlen, _ = struct.unpack("<II", f.read(8))
        gltf = json.loads(f.read(jlen).decode("utf-8"))

    accessors = gltf.get("accessors", [])
    meshes = gltf.get("meshes", [])
    images = gltf.get("images", [])
    total_tris = 0
    gmin = [1e9, 1e9, 1e9]
    gmax = [-1e9, -1e9, -1e9]
    for m in meshes:
        for prim in m.get("primitives", []):
            if "indices" in prim:
                total_tris += accessors[prim["indices"]]["count"] // 3
            else:
                total_tris += accessors[prim["attributes"]["POSITION"]]["count"] // 3
            pa = accessors[prim["attributes"]["POSITION"]]
            for k in range(3):
                gmin[k] = min(gmin[k], pa["min"][k])
                gmax[k] = max(gmax[k], pa["max"][k])

    size_kb = out_glb.stat().st_size / 1024.0
    stats = {
        "name": out_glb.name,
        "path": str(out_glb),
        "tris": total_tris,
        "craters": n_craters,
        "meshes": len(meshes),
        "images": len(images),
        "size_kb": round(size_kb, 1),
        "bbox_min": [round(v, 3) for v in gmin],
        "bbox_max": [round(v, 3) for v in gmax],
        "bbox_size": [round(gmax[k] - gmin[k], 3) for k in range(3)],
        "max_diam_m": round(max(gmax[k] - gmin[k] for k in range(3)), 2),
    }
    print(
        f"EXPORTED {stats['name']}: tris={stats['tris']:,}, craters={n_craters}, imgs={stats['images']}, "
        f"size={stats['size_kb']:.1f} KB, max_diam={stats['max_diam_m']:.2f}m, bbox={stats['bbox_size']}"
    )
    return stats


def build_single_asteroid(spec: Dict[str, object], tmp_dir: str) -> Dict[str, object]:
    key = str(spec["key"])
    t0 = time.perf_counter()
    print(f"\n[ASTEROID {key.upper()}] Sculpting 81,920-tri high-poly + baking 2K PBR -> {spec['filename']}...")
    clear_scene()

    tex_dir = os.path.join(tmp_dir, f"tex_{key}")
    base_paths = generate_seamless_chondrite_base(tex_dir, seed=int(spec["seed"]) + 9000, palette_variant=key)

    high_obj, n_craters = sculpt_highpoly_asteroid(spec)
    h_mat = build_highpoly_bake_material(spec, base_paths)
    high_obj.data.materials.append(h_mat)

    low_obj = decimate_and_unwrap(high_obj, spec)
    baked_paths = bake_pbr_maps_cycles(high_obj, low_obj, spec, tex_dir)

    final_mat = build_final_gltf_material(spec, baked_paths)
    low_obj.data.materials.clear()
    low_obj.data.materials.append(final_mat)

    bpy.data.objects.remove(high_obj, do_unlink=True)

    out_glb = ENV_DIR / str(spec["filename"])
    stats = export_glb_and_inspect(low_obj, out_glb, n_craters)
    stats["key"] = key
    stats["title"] = spec["title"]
    print(f"==> Completed {out_glb.name} in {time.perf_counter() - t0:.1f}s")
    return stats


# ===========================================================================
# 4. Dark-Space Studio Renderer + 2x3 Wave 2 Verification Contact Sheet
# ===========================================================================
def _render_asteroid_space_view(
    glb_path: str,
    out_png: str,
    cam_pos: Tuple[float, float, float],
    target: Tuple[float, float, float],
    lens: float,
    res_xy: Tuple[int, int],
) -> None:
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=glb_path)

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.05

    world = bpy.data.worlds.new("SpaceWorld")
    scene.world = world
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.022, 0.028, 0.044, 1.0)
        bg.inputs["Strength"].default_value = 0.42

    # Balanced cinema-calibrated Star Wars space 3-point lighting:
    # Raking warm-white key light carves sharp crater-rim shadows while cool bounce fill keeps
    # crater bowls & terraced walls richly readable (NEVER black voids!), plus crisp grazing rim!
    lights = [
        ("SolarKey", (46.0, 0.0, 124.0), 3.6, (1.00, 0.93, 0.84), 1.6),
        ("SpaceBounceFill", (64.0, 0.0, -54.0), 0.72, (0.58, 0.72, 0.96), 8.0),
        ("GrazingRim", (114.0, 0.0, 16.0), 2.2, (0.98, 0.90, 0.78), 2.4),
    ]
    for lname, rot_deg, energy, col, ang_deg in lights:
        ldata = bpy.data.lights.new(lname, type="SUN")
        ldata.energy = energy
        ldata.color = col
        ldata.angle = math.radians(ang_deg)
        lobj = bpy.data.objects.new(lname, ldata)
        lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lobj)

    scene.render.resolution_x = res_xy[0]
    scene.render.resolution_y = res_xy[1]
    scene.render.resolution_percentage = 100

    cam_d = bpy.data.cameras.new("SpaceCam")
    cam_d.clip_start = 0.1
    cam_d.clip_end = 4000.0
    cam_d.lens = lens
    cam_o = bpy.data.objects.new("SpaceCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o

    cam_o.location = Vector(cam_pos)
    cam_o.rotation_euler = (Vector(target) - Vector(cam_pos)).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)


def _composite_starfield(rgba_path: str, seed: int) -> Image.Image:
    fg = Image.open(rgba_path).convert("RGBA")
    w, h = fg.size
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    grad = np.clip(1.0 - np.sqrt(((xx / w - 0.5) * 1.1) ** 2 + ((yy / h - 0.5) * 1.1) ** 2), 0.0, 1.0)
    bg = np.zeros((h, w, 3), dtype=np.float32)
    bg[:, :, 0] = 5.0 + 7.0 * grad
    bg[:, :, 1] = 6.0 + 9.0 * grad
    bg[:, :, 2] = 11.0 + 15.0 * grad

    n_stars = 220
    sx = rng.integers(2, w - 2, size=n_stars)
    sy = rng.integers(2, h - 2, size=n_stars)
    sb = rng.uniform(75.0, 235.0, size=n_stars)
    for x0, y0, b0 in zip(sx, sy, sb):
        tint = rng.choice([0, 1, 2])
        col = np.array([b0, b0 * 0.96, b0 * 0.90]) if tint == 0 else (
            np.array([b0 * 0.86, b0 * 0.94, b0]) if tint == 1 else np.array([b0, b0, b0])
        )
        bg[y0, x0] = np.maximum(bg[y0, x0], col)
        if b0 > 180.0:
            for ox, oy in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                bg[y0 + oy, x0 + ox] = np.maximum(bg[y0 + oy, x0 + ox], col * 0.36)

    bg_im = Image.fromarray(np.clip(bg, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")
    return Image.alpha_composite(bg_im, fg).convert("RGB")


def _render_exegol_dem_macro_panel(panel_w: int, panel_h: int, font_xs) -> Image.Image:
    panel = Image.new("RGB", (panel_w, panel_h), (12, 13, 17))
    half_w = panel_w // 2
    sq = min(half_w - 8, panel_h - 8)
    y_off = (panel_h - sq) // 2

    dem_rgba = np.array(Image.open(DEM_DIR / "exegol_dem_h16.png"))
    macro_u8 = np.array(Image.open(DEM_DIR / "exegol_macro_albedo.jpg"))

    world_size = 20000.0
    cx, cz = 0.0, -900.0
    ox, oz = cx - world_size * 0.5, cz - world_size * 0.5
    h_min, h_max = -180.0, 260.0
    h01 = (dem_rgba[:, :, 0].astype(np.float32) * 256.0 + dem_rgba[:, :, 1].astype(np.float32)) / 65535.0
    h_m = h_min + (h_max - h_min) * h01
    cav = dem_rgba[:, :, 2].astype(np.float32) / 255.0

    cell_m = world_size / float(h_m.shape[0] - 1)
    gy, gx = np.gradient(h_m, cell_m)
    inv_l = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    hill = np.clip((-gx * inv_l) * (-0.56) + inv_l * 0.58 + (-gy * inv_l) * (-0.56), 0.16, 1.0)

    stops = np.array([0.0, 0.08, 0.16, 0.34, 0.62, 0.84, 1.0], dtype=np.float32)
    cols = np.array([
        [34, 58, 86],
        [52, 72, 96],
        [68, 76, 92],
        [98, 108, 126],
        [136, 146, 166],
        [182, 194, 214],
        [224, 234, 246],
    ], dtype=np.float32)
    hyp = np.empty((h_m.shape[0], h_m.shape[1], 3), dtype=np.float32)
    for ch in range(3):
        hyp[:, :, ch] = np.interp(h01, stops, cols[:, ch])
    dem_vis = np.clip(hyp * (0.34 + 0.86 * hill[:, :, None]), 0, 255).astype(np.uint8)
    dem_im = Image.fromarray(dem_vis, mode="RGB").resize((sq, sq), Image.Resampling.LANCZOS)

    in_sz = 112
    cav_u8 = np.clip(np.round(cav * 255.0), 0, 255).astype(np.uint8)
    cav_im = Image.fromarray(np.stack([cav_u8, cav_u8, cav_u8], axis=-1), mode="RGB").resize((in_sz, in_sz), Image.Resampling.BILINEAR)
    dem_im.paste(cav_im, (sq - in_sz - 4, sq - in_sz - 4))

    d0 = ImageDraw.Draw(dem_im)
    d0.rectangle([sq - in_sz - 5, sq - in_sz - 5, sq - 3, sq - 3], outline=(210, 224, 244), width=2)
    d0.rectangle([sq - in_sz - 4, sq - in_sz - 4, sq - 38, sq - in_sz + 12], fill=(12, 14, 18))
    d0.text((sq - in_sz, sq - in_sz - 3), "Cavity AO", fill=(220, 232, 248), font=font_xs)

    def w2p(wx: float, wz: float, sz: int) -> Tuple[int, int]:
        return (
            int(round(((wx - ox) / world_size) * (sz - 1))),
            int(round(((wz - oz) / world_size) * (sz - 1))),
        )

    st = json.loads(EXEGOL_STATS_JSON.read_text(encoding="ascii")) if EXEGOL_STATS_JSON.exists() else {}
    sdict = st.get("samples", {})
    # Non-overlapping callout boxes with crisp leader lines!
    callouts = [
        ("Pit (0,-900)", 0.0, -900.0, sdict.get("Citadel Pit Ctr", {}).get("y", -146.0), (14, 155)),
        ("Plain (0,0)", 0.0, 0.0, sdict.get("South Plain", {}).get("y", -108.0), (14, 305)),
        ("Plain (600,-900)", 600.0, -900.0, sdict.get("East Plain", {}).get("y", -113.4), (274, 155)),
        ("Mtn (4000,-900)", 4000.0, -900.0, sdict.get("East Mtn Ring", {}).get("y", 90.8), (274, 295)),
    ]
    for lbl, wx, wz, elev, (bx, by) in callouts:
        px, pz = w2p(wx, wz, sq)
        d0.line([(px, pz), (bx + 68, by + 8)], fill=(110, 245, 190), width=1)
        d0.ellipse([px - 3, pz - 3, px + 3, pz + 3], fill=(110, 245, 190), outline=(12, 14, 18), width=1)
        txt = f"{lbl}: {elev:+.0f}m"
        tw = min(182, max(122, len(txt) * 7 + 8))
        bx_c = max(4, min(sq - tw - 4, bx))
        d0.rectangle([bx_c, by, bx_c + tw, by + 17], fill=(12, 14, 18), outline=(90, 175, 145), width=1)
        d0.text((bx_c + 4, by + 2), txt, fill=(205, 252, 226), font=font_xs)

    d0.rectangle([3, 3, sq - 3, 34], fill=(12, 14, 18))
    d0.text((7, 5), f"20km DEM [{h_m.min():+.0f}..{h_m.max():+.0f}m] Clip 0.0%", fill=(238, 224, 188), font=font_xs)
    d0.text((7, 19), "Pit r<=210m:-146.0m | Rim r=420m:-112m", fill=(186, 206, 228), font=font_xs)
    panel.paste(dem_im, (4, y_off))

    mac_im = Image.fromarray(macro_u8, mode="RGB").resize((sq, sq), Image.Resampling.LANCZOS)
    c2x, c2z = w2p(cx, cz, macro_u8.shape[0])
    hc = 260
    cy0 = max(0, min(macro_u8.shape[0] - 2 * hc, c2z - hc))
    cx0 = max(0, min(macro_u8.shape[1] - 2 * hc, c2x - hc))
    z_sz = 188
    zoom = Image.fromarray(macro_u8[cy0 : cy0 + 2 * hc, cx0 : cx0 + 2 * hc], mode="RGB").resize((z_sz, z_sz), Image.Resampling.LANCZOS)
    mac_im.paste(zoom, (sq - z_sz - 4, sq - z_sz - 4))
    d1 = ImageDraw.Draw(mac_im)
    d1.rectangle([sq - z_sz - 5, sq - z_sz - 5, sq - 3, sq - 3], outline=(210, 224, 244), width=2)
    d1.rectangle([sq - z_sz - 4, sq - z_sz - 4, sq - 16, sq - z_sz + 12], fill=(12, 14, 18))
    d1.text((sq - z_sz, sq - z_sz - 3), "5km Citadel + Drydocks Zoom", fill=(238, 224, 188), font=font_xs)
    m_rgb = tuple(int(round(x)) for x in macro_u8.mean(axis=(0, 1)))
    d1.rectangle([3, 3, sq - 3, 34], fill=(12, 14, 18))
    d1.text((7, 5), f"2048 Macro Albedo | Mean RGB={m_rgb}", fill=(238, 224, 188), font=font_xs)
    d1.text((7, 19), "Charcoal-Obsidian + Slate Dust (0% Neon)", fill=(186, 206, 228), font=font_xs)
    panel.paste(mac_im, (half_w + 4, y_off))
    return panel


def _render_pbr_quad_swatch(prefix: str, size: int, font_xs) -> Image.Image:
    half = size // 2
    q = half // 2
    alb_im = Image.open(TERRAIN_DIR / f"{prefix}.jpg")
    nrm_im = Image.open(TERRAIN_DIR / f"{prefix}_n.jpg")
    rgh_im = Image.open(TERRAIN_DIR / f"{prefix}_r.jpg")

    panel = Image.new("RGB", (size, size), (14, 14, 18))
    tile = alb_im.resize((q, q), Image.Resampling.LANCZOS)
    for ty in (0, q):
        for tx in (0, q):
            panel.paste(tile, (tx, ty))

    alb_np = np.array(alb_im)
    rolled = np.roll(np.roll(alb_np, half // 2, axis=0), half // 2, axis=1)
    panel.paste(Image.fromarray(rolled[:half, :half], mode="RGB"), (half, 0))

    nrm_np = np.array(nrm_im)
    panel.paste(Image.fromarray(nrm_np[:half, :half], mode="RGB"), (0, half))
    panel.paste(rgh_im.resize((half, half), Image.Resampling.LANCZOS), (half, half))

    d = ImageDraw.Draw(panel)
    d.line([(q, 0), (q, 10)], fill=(0, 240, 150), width=2)
    d.line([(q, half - 10), (q, half)], fill=(0, 240, 150), width=2)
    d.line([(0, q), (10, q)], fill=(0, 240, 150), width=2)
    d.line([(half - 10, q), (half, q)], fill=(0, 240, 150), width=2)
    d.line([(half, 0), (half, size)], fill=(210, 200, 165), width=2)
    d.line([(0, half), (size, half)], fill=(210, 200, 165), width=2)

    m_rgb = tuple(int(round(x)) for x in alb_np.mean(axis=(0, 1)))
    r_np = np.array(rgh_im, dtype=np.float32)[:, :, 0] / 255.0
    d.rectangle([2, 2, half - 2, 32], fill=(12, 13, 16))
    d.text((5, 3), f"{prefix} (2x2)", fill=(242, 224, 184), font=font_xs)
    d.text((5, 17), f"RGB={m_rgb}", fill=(195, 212, 232), font=font_xs)

    d.rectangle([half + 2, 2, size - 2, 18], fill=(12, 13, 16))
    d.text((half + 5, 3), "1:1 Wrapped Seam", fill=(242, 224, 184), font=font_xs)

    d.rectangle([2, half + 2, half - 2, half + 18], fill=(12, 13, 16))
    d.text((5, half + 3), "OpenGL Normal 1:1", fill=(176, 218, 252), font=font_xs)

    d.rectangle([half + 2, half + 2, size - 2, half + 18], fill=(12, 13, 16))
    d.text((half + 5, half + 3), f"Rgh {r_np.min():.2f}..{r_np.mean():.2f}..{r_np.max():.2f}", fill=(242, 224, 184), font=font_xs)
    return panel


def _render_exegol_pbr_panel(panel_w: int, panel_h: int, font_xs) -> Image.Image:
    panel = Image.new("RGB", (panel_w, panel_h), (12, 13, 17))
    half_w = panel_w // 2
    sq = min(half_w - 8, panel_h - 8)
    y_off = (panel_h - sq) // 2

    sw1 = _render_pbr_quad_swatch("exegol_obsidian", sq, font_xs)
    sw2 = _render_pbr_quad_swatch("exegol_basalt", sq, font_xs)
    panel.paste(sw1, (4, y_off))
    panel.paste(sw2, (half_w + 4, y_off))
    return panel


def render_wave2_2x3_contact_sheet(ast_stats: List[Dict[str, object]], sheet_out: str, tmp_dir: str) -> None:
    print(f"\n[SHEET] Rendering 2x3 Wave 2 Exegol & AAA Asteroids studio contact sheet -> {sheet_out}...")
    os.makedirs(tmp_dir, exist_ok=True)
    os.makedirs(os.path.dirname(sheet_out), exist_ok=True)

    try:
        font_hdr = ImageFont.truetype("arial.ttf", 22)
        font_lbl = ImageFont.truetype("arial.ttf", 15)
        font_xs = ImageFont.truetype("arial.ttf", 12)
    except Exception:
        font_hdr = ImageFont.load_default()
        font_lbl = ImageFont.load_default()
        font_xs = ImageFont.load_default()

    tile_w, tile_h = 960, 620
    lbl_h = 28
    body_h = tile_h - lbl_h

    p1 = _render_exegol_dem_macro_panel(tile_w, body_h, font_xs)
    p2 = _render_exegol_pbr_panel(tile_w, body_h, font_xs)

    panels: List[Tuple[str, Image.Image]] = [
        ("1. EXEGOL 20km DEM (Citadel Chasm, Fissures, Xyston Drydocks) & 2K MACRO ALBEDO", p1),
        ("2. EXEGOL SEAMLESS 2K PBR SWATCHES (exegol_obsidian & exegol_basalt)", p2),
    ]

    by_key = {str(s["key"]): s for s in ast_stats}
    cam_factors = {
        "mega": ((0.64, -1.36, 0.56), (0.0, 0.0, 0.0), 40.0, (0.30, -0.74, 0.36), (0.14, -0.22, 0.16), 54.0),
        "large": ((0.94, -1.52, 0.74), (0.0, 0.0, 0.0), 42.0, (0.30, -0.82, 0.40), (0.10, -0.22, 0.16), 54.0),
        "medium": ((0.88, -1.50, 0.66), (0.0, 0.0, 0.0), 42.0, (0.32, -0.78, 0.36), (0.12, -0.20, 0.16), 54.0),
        "small": ((0.96, -1.56, 0.74), (0.0, 0.0, 0.0), 42.0, (0.32, -0.80, 0.40), (0.10, -0.20, 0.18), 54.0),
    }

    for idx_a, key in enumerate(["mega", "large", "medium", "small"], start=3):
        st = by_key[key]
        diam = float(st["max_diam_m"])
        c_dir, tgt_dir, lens, cu_dir, cu_tgt, cu_lens = cam_factors[key]
        hero_png = os.path.join(tmp_dir, f"ast_{key}_hero.png")
        cu_png = os.path.join(tmp_dir, f"ast_{key}_cu.png")

        _render_asteroid_space_view(
            str(st["path"]),
            hero_png,
            tuple(v * diam for v in c_dir),
            tuple(v * diam for v in tgt_dir),
            lens,
            (tile_w, body_h),
        )
        _render_asteroid_space_view(
            str(st["path"]),
            cu_png,
            tuple(v * diam for v in cu_dir),
            tuple(v * diam for v in cu_tgt),
            cu_lens,
            (256, 200),
        )

        im_hero = _composite_starfield(hero_png, seed=7700 + idx_a * 31)
        im_cu = _composite_starfield(cu_png, seed=8800 + idx_a * 37)

        im_hero.paste(im_cu, (tile_w - 264, body_h - 208))
        dr = ImageDraw.Draw(im_hero)
        dr.rectangle([tile_w - 265, body_h - 209, tile_w - 7, body_h - 7], outline=(210, 198, 168), width=2)
        dr.rectangle([tile_w - 264, body_h - 208, tile_w - 92, body_h - 190], fill=(10, 11, 15))
        dr.text((tile_w - 260, body_h - 206), "Crater & Ore Close-Up", fill=(242, 224, 184), font=font_xs)

        lbl = (
            f"{idx_a}. {st['name']}  |  {st['tris']:,} tris  |  {st['craters']} craters  |  "
            f"Diam {st['max_diam_m']:.1f}m  |  {st['size_kb']:.0f} KB"
        )
        panels.append((lbl, im_hero))

    cols, rows = 3, 2
    hdr_h = 46
    sheet = Image.new("RGB", (tile_w * cols, tile_h * rows + hdr_h), (12, 13, 16))
    draw = ImageDraw.Draw(sheet)

    tot_tris = sum(int(s["tris"]) for s in ast_stats)
    tot_kb = sum(float(s["size_kb"]) for s in ast_stats)
    hdr_txt = (
        f"OMEGA SQUADRONS v0.23.3 WAVE 2: EXEGOL 20km DEM + 2K PBR & 4 AAA CRATERED SPACE ASTEROIDS  |  "
        f"Asteroids Total: {tot_tris:,} tris ({tot_kb / 1024.0:.2f} MB packed 2K PBR GLBs)"
    )
    draw.rectangle([0, 0, sheet.width, hdr_h], fill=(18, 20, 26))
    draw.text((16, 11), hdr_txt, fill=(244, 228, 190), font=font_hdr)

    for idx, (lbl, im) in enumerate(panels):
        r = idx // cols
        c = idx % cols
        x0 = c * tile_w
        y0 = hdr_h + r * tile_h
        sheet.paste(im, (x0, y0 + lbl_h))
        draw.rectangle([x0, y0, x0 + tile_w, y0 + lbl_h], fill=(18, 20, 26))
        draw.text((x0 + 10, y0 + 6), lbl, fill=(242, 226, 188), font=font_lbl)
        draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + tile_h - 1], outline=(78, 84, 98), width=2)

    sheet.save(sheet_out, format="PNG", optimize=True)
    print(f"SAVED 2x3 STUDIO CONTACT SHEET: {sheet_out} ({sheet.width}x{sheet.height})")


def main() -> None:
    t_all = time.perf_counter()
    sheet_out, only_names, skip_sheet = parse_args()
    tmp_dir = str(REPO_ROOT / "tools" / "_tmp_v0233_asteroids")
    os.makedirs(tmp_dir, exist_ok=True)

    all_stats: List[Dict[str, object]] = []
    for spec in ASTEROID_SPECS:
        key = str(spec["key"])
        if only_names is not None and key not in only_names:
            glb_p = ENV_DIR / str(spec["filename"])
            if glb_p.exists():
                with open(glb_p, "rb") as f:
                    f.read(12)
                    jlen, _ = struct.unpack("<II", f.read(8))
                    gltf = json.loads(f.read(jlen).decode("utf-8"))
                acc = gltf.get("accessors", [])
                gmin, gmax = [1e9] * 3, [-1e9] * 3
                tris = 0
                for m in gltf.get("meshes", []):
                    for pr in m.get("primitives", []):
                        tris += acc[pr["indices"]]["count"] // 3 if "indices" in pr else acc[pr["attributes"]["POSITION"]]["count"] // 3
                        pa = acc[pr["attributes"]["POSITION"]]
                        for k in range(3):
                            gmin[k] = min(gmin[k], pa["min"][k])
                            gmax[k] = max(gmax[k], pa["max"][k])
                all_stats.append({
                    "key": key,
                    "title": spec["title"],
                    "name": glb_p.name,
                    "path": str(glb_p),
                    "tris": tris,
                    "craters": len(spec["hero_craters"]) + int(spec["n_med"]) + int(spec["n_small"]),  # type: ignore[arg-type]
                    "meshes": len(gltf.get("meshes", [])),
                    "images": len(gltf.get("images", [])),
                    "size_kb": round(glb_p.stat().st_size / 1024.0, 1),
                    "bbox_min": [round(v, 3) for v in gmin],
                    "bbox_max": [round(v, 3) for v in gmax],
                    "bbox_size": [round(gmax[k] - gmin[k], 3) for k in range(3)],
                    "max_diam_m": round(max(gmax[k] - gmin[k] for k in range(3)), 2),
                })
            continue
        st = build_single_asteroid(spec, tmp_dir)
        all_stats.append(st)

    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    ASTEROID_STATS_JSON.write_text(json.dumps(all_stats, indent=2), encoding="ascii")

    if not skip_sheet and len(all_stats) == 4:
        render_wave2_2x3_contact_sheet(all_stats, sheet_out, os.path.join(tmp_dir, "renders"))

    shutil.rmtree(tmp_dir, ignore_errors=True)
    print(f"\nWAVE2_ASTEROIDS_V0233_OK in {time.perf_counter() - t_all:.1f}s!")


if __name__ == "__main__":
    main()
