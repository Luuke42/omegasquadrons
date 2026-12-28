"""
Omega Squadrons - Starkiller Base AAA 2K Seamless Terrain PBR Generator
========================================================================
Generates ultra-crisp 2048x2048 seamless tileable PBR terrain texture packs
matching Star Wars: The Force Awakens (Starkiller Base / Ilum volcanic basalt
and wind-carved alpine sastrugi snow):

  - assets/terrain/starkiller_snow.jpg   (Albedo: wind-carved sastrugi alpine snow)
  - assets/terrain/starkiller_snow_n.jpg (Normal: OpenGL tangent-space +Y up)
  - assets/terrain/starkiller_snow_r.jpg (Roughness: matte snow 0.72..0.88,
                                          wind-glazed icy crusts 0.28..0.45,
                                          fine crystalline sparkle grain)
  - assets/terrain/starkiller_cliff.jpg  (Albedo: jagged dark Ilum volcanic basalt
                                          and fractured granite + snow crevices)
  - assets/terrain/starkiller_cliff_n.jpg(Normal: deep chiseled basalt fractures)
  - assets/terrain/starkiller_cliff_r.jpg(Roughness: icy dark rock edges 0.35..0.55,
                                          matte fractured stone & snow 0.78..0.92)

Also writes a 2x2 tiled + 1:1 seam-center PBR verification contact sheet and
reports exact sRGB & linear mean RGB colors for RealWorldTerrain wiring.

Strictly 7-bit ASCII. Run with Blender's bundled Python:
  "C:\\Program Files\\Blender Foundation\\Blender 5.3\\5.3\\python\\bin\\python.exe"
      tools\\build_sk_terrain_pbr.py
"""

from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
from PIL import Image, ImageDraw


# ---------------------------------------------------------------------------
# Configuration & Paths
# ---------------------------------------------------------------------------
REPO_ROOT = Path(r"C:\Users\roese\Documents\godot-squadrons")
TERRAIN_DIR = REPO_ROOT / "assets" / "terrain"
CONTACT_SHEET_PATH = Path(
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\starkiller_v273\agent02_pbr_sheet.png"
)

PBR_SIZE = 2048
JPEG_QUALITY = 94
SEED_SNOW = 27311
SEED_CLIFF = 27322


# ---------------------------------------------------------------------------
# Math, Color, Periodic Noise & Periodic Sampling Primitives
# ---------------------------------------------------------------------------
def smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    denom = edge1 - edge0
    if abs(denom) < 1e-8:
        denom = -1e-8 if denom < 0.0 else 1e-8
    t = np.clip((x - edge0) / denom, 0.0, 1.0)
    return (t * t * (3.0 - 2.0 * t)).astype(np.float32)


def smootherstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    denom = edge1 - edge0
    if abs(denom) < 1e-8:
        denom = -1e-8 if denom < 0.0 else 1e-8
    t = np.clip((x - edge0) / denom, 0.0, 1.0)
    return (t * t * t * (t * (t * 6.0 - 15.0) + 10.0)).astype(np.float32)


def normalize_zscore(arr: np.ndarray) -> np.ndarray:
    mean = float(arr.mean())
    std = float(arr.std())
    if std < 1e-8:
        return np.zeros_like(arr, dtype=np.float32)
    return ((arr - mean) / std).astype(np.float32)


def normalize_01(arr: np.ndarray, p_lo: float = 0.5, p_hi: float = 99.5) -> np.ndarray:
    lo = float(np.percentile(arr, p_lo))
    hi = float(np.percentile(arr, p_hi))
    span = max(1e-6, hi - lo)
    return np.clip((arr - lo) / span, 0.0, 1.0).astype(np.float32)


def srgb_to_linear(c: np.ndarray) -> np.ndarray:
    return np.where(
        c <= 0.04045,
        c / 12.92,
        np.power(np.maximum((c + 0.055) / 1.055, 0.0), 2.4),
    ).astype(np.float32)


def linear_to_srgb(c: np.ndarray) -> np.ndarray:
    c = np.clip(c, 0.0, 1.0)
    return np.where(
        c <= 0.0031308,
        c * 12.92,
        1.055 * np.power(c, 1.0 / 2.4) - 0.055,
    ).astype(np.float32)


def gaussian_blur_periodic(arr: np.ndarray, sigma_px: float) -> np.ndarray:
    if sigma_px <= 0.15:
        return arr.astype(np.float32, copy=True)
    h, w = arr.shape
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.rfftfreq(w)[None, :]
    kernel = np.exp(-2.0 * (math.pi * sigma_px) ** 2 * (fx * fx + fy * fy)).astype(np.float32)
    out = np.fft.irfft2(np.fft.rfft2(arr.astype(np.float32)) * kernel, s=(h, w))
    return out.astype(np.float32)


def aniso_blur_periodic(
    arr: np.ndarray,
    sigma_along: float,
    sigma_across: float,
    angle_rad: float = 0.0,
) -> np.ndarray:
    """Strictly periodic oriented Gaussian blur (sigma_along stretches along angle_rad)."""
    h, w = arr.shape
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.rfftfreq(w)[None, :]
    if abs(angle_rad) > 1e-6:
        ca, sa = math.cos(angle_rad), math.sin(angle_rad)
        k_along = ca * fx + sa * fy
        k_across = -sa * fx + ca * fy
    else:
        k_along, k_across = fx, fy
    arg = -2.0 * (math.pi ** 2) * ((k_along * sigma_along) ** 2 + (k_across * sigma_across) ** 2)
    kernel = np.exp(arg).astype(np.float32)
    out = np.fft.irfft2(np.fft.rfft2(arr.astype(np.float32)) * kernel, s=(h, w))
    return out.astype(np.float32)


def upsample_periodic_fft(arr_small: np.ndarray, target_size: int) -> np.ndarray:
    """Exact band-limited periodic upsampling via FFT zero-padding (100% seamless)."""
    sh, sw = arr_small.shape
    if sh == target_size and sw == target_size:
        return arr_small.astype(np.float32, copy=True)
    spec_s = np.fft.rfft2(arr_small.astype(np.float32))
    spec_l = np.zeros((target_size, target_size // 2 + 1), dtype=np.complex64)
    half_h = sh // 2
    half_w = sw // 2 + 1
    spec_l[:half_h, :half_w] = spec_s[:half_h, :half_w]
    spec_l[target_size - half_h :, :half_w] = spec_s[sh - half_h :, :half_w]
    scale = float(target_size * target_size) / float(sh * sw)
    return (np.fft.irfft2(spec_l, s=(target_size, target_size)) * scale).astype(np.float32)


def sample_periodic_bilinear(field: np.ndarray, u_coord: np.ndarray, v_coord: np.ndarray) -> np.ndarray:
    """Strictly periodic bilinear sampling of a 2D array with UV in [0, 1)."""
    h, w = field.shape
    px = np.mod(u_coord, 1.0) * float(w)
    py = np.mod(v_coord, 1.0) * float(h)
    ix0 = np.floor(px).astype(np.int32) % w
    iy0 = np.floor(py).astype(np.int32) % h
    ix1 = (ix0 + 1) % w
    iy1 = (iy0 + 1) % h
    fx = (px - np.floor(px)).astype(np.float32)
    fy = (py - np.floor(py)).astype(np.float32)
    v00 = field[iy0, ix0]
    v10 = field[iy0, ix1]
    v01 = field[iy1, ix0]
    v11 = field[iy1, ix1]
    top = v00 + (v10 - v00) * fx
    bot = v01 + (v11 - v01) * fx
    return (top + (bot - top) * fy).astype(np.float32)


def periodic_fft_noise(
    shape: Tuple[int, int],
    beta: float,
    rng: np.random.Generator,
    min_freq: float = 1.0,
    max_freq: float = 1024.0,
    stretch_along: float = 1.0,
    stretch_across: float = 1.0,
    angle_rad: float = 0.0,
) -> np.ndarray:
    """
    Strictly periodic band-limited oriented 1/f^beta FFT noise (zero mean, unit std).
    Spatial feature length along angle_rad scales proportionally to stretch_along;
    width perpendicular to angle_rad scales proportionally to stretch_across.
    (Because attenuating higher k_along frequencies elongates spatial features along angle_rad.)
    """
    h, w = shape
    fy = np.fft.fftfreq(h) * float(h)
    fx = np.fft.rfftfreq(w) * float(w)
    FX, FY = np.meshgrid(fx, fy)
    if abs(angle_rad) > 1e-6:
        ca, sa = math.cos(angle_rad), math.sin(angle_rad)
        k_along = ca * FX + sa * FY
        k_across = -sa * FX + ca * FY
    else:
        k_along, k_across = FX, FY
    rad = np.sqrt((k_along * stretch_along) ** 2 + (k_across * stretch_across) ** 2).astype(np.float32)
    amp = np.zeros_like(rad, dtype=np.float32)
    mask = (rad >= max(0.5, min_freq * 0.65)) & (rad <= max_freq * 1.15)
    amp[mask] = np.power(rad[mask] + 0.4, -beta * 0.5)
    if min_freq > 1.0:
        amp *= smoothstep(min_freq * 0.65, min_freq * 1.35, rad)
    if max_freq < min(h, w) * 0.48:
        amp *= 1.0 - smoothstep(max_freq * 0.72, max_freq * 1.08, rad)
    phase = rng.uniform(0.0, 2.0 * math.pi, size=rad.shape).astype(np.float32)
    spec = amp * (np.cos(phase) + 1j * np.sin(phase))
    spec[0, 0] = 0.0
    out = np.fft.irfft2(spec, s=(h, w)).astype(np.float32)
    return normalize_zscore(out)


def periodic_value_noise(
    shape: Tuple[int, int],
    freq_x: int,
    freq_y: int,
    rng: np.random.Generator,
    warp_u: np.ndarray | None = None,
    warp_v: np.ndarray | None = None,
) -> np.ndarray:
    h, w = shape
    grid = rng.random((freq_y, freq_x), dtype=np.float32)
    u = np.arange(w, dtype=np.float32) / float(w)
    v = np.arange(h, dtype=np.float32) / float(h)
    U = np.broadcast_to(u[None, :], (h, w))
    V = np.broadcast_to(v[:, None], (h, w))
    if warp_u is not None:
        U = U + warp_u
    if warp_v is not None:
        V = V + warp_v
    px = np.mod(U, 1.0) * float(freq_x)
    py = np.mod(V, 1.0) * float(freq_y)
    ix0 = np.floor(px).astype(np.int32) % freq_x
    iy0 = np.floor(py).astype(np.int32) % freq_y
    ix1 = (ix0 + 1) % freq_x
    iy1 = (iy0 + 1) % freq_y
    fx = (px - np.floor(px)).astype(np.float32)
    fy = (py - np.floor(py)).astype(np.float32)
    fx = fx * fx * fx * (fx * (fx * 6.0 - 15.0) + 10.0)
    fy = fy * fy * fy * (fy * (fy * 6.0 - 15.0) + 10.0)
    g00 = grid[iy0, ix0]
    g10 = grid[iy0, ix1]
    g01 = grid[iy1, ix0]
    g11 = grid[iy1, ix1]
    nx0 = g00 + (g10 - g00) * fx
    nx1 = g01 + (g11 - g01) * fx
    return (nx0 + (nx1 - nx0) * fy).astype(np.float32)


def periodic_fbm(
    shape: Tuple[int, int],
    base_fx: int,
    base_fy: int,
    octaves: int,
    rng: np.random.Generator,
    persistence: float = 0.52,
    ridged: bool = False,
    warp_u: np.ndarray | None = None,
    warp_v: np.ndarray | None = None,
) -> np.ndarray:
    out = np.zeros(shape, dtype=np.float32)
    amp = 1.0
    amp_sum = 0.0
    fx, fy = base_fx, base_fy
    for _ in range(octaves):
        if fx >= shape[1] or fy >= shape[0]:
            break
        n = periodic_value_noise(shape, fx, fy, rng, warp_u=warp_u, warp_v=warp_v)
        if ridged:
            s = n * 2.0 - 1.0
            n = 1.0 - np.sqrt(s * s + 0.0035)
            n = n * n
        out += n * amp
        amp_sum += amp
        amp *= persistence
        fx *= 2
        fy *= 2
    return (out / max(1e-6, amp_sum)).astype(np.float32)


def periodic_faceted_voronoi(
    shape: Tuple[int, int],
    cells_x: int,
    cells_y: int,
    rng: np.random.Generator,
    jitter: float = 0.78,
    tilt_scale: float = 0.52,
    warp_u: np.ndarray | None = None,
    warp_v: np.ndarray | None = None,
    aniso_y: float = 1.0,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Strictly periodic Voronoi returning:
      - f1:      nearest-cell distance
      - edge:    f2 - f1 fracture boundary distance (0 at cell seam)
      - cid:     per-cell random height [0, 1]
      - facet_h: planar cleaved rock-face height (cid + tx*rx + ty*ry)
                 producing chiseled angular basalt/granite rock planes.
    """
    h, w = shape
    px_off = rng.uniform(0.5 - 0.5 * jitter, 0.5 + 0.5 * jitter, size=(cells_y, cells_x)).astype(np.float32)
    py_off = rng.uniform(0.5 - 0.5 * jitter, 0.5 + 0.5 * jitter, size=(cells_y, cells_x)).astype(np.float32)
    cell_h = rng.random((cells_y, cells_x), dtype=np.float32)
    cell_tx = rng.uniform(-tilt_scale, tilt_scale, size=(cells_y, cells_x)).astype(np.float32)
    cell_ty = rng.uniform(-tilt_scale, tilt_scale, size=(cells_y, cells_x)).astype(np.float32)

    u = np.arange(w, dtype=np.float32) / float(w)
    v = np.arange(h, dtype=np.float32) / float(h)
    U = np.broadcast_to(u[None, :], (h, w))
    V = np.broadcast_to(v[:, None], (h, w))
    if warp_u is not None:
        U = U + warp_u
    if warp_v is not None:
        V = V + warp_v

    Us = U * float(cells_x)
    Vs = V * float(cells_y)
    ix = np.floor(Us).astype(np.int32)
    iy = np.floor(Vs).astype(np.int32)
    fx = (Us - ix).astype(np.float32)
    fy = (Vs - iy).astype(np.float32)

    d1 = np.full((h, w), 1e9, dtype=np.float32)
    d2 = np.full((h, w), 1e9, dtype=np.float32)
    cid = np.zeros((h, w), dtype=np.float32)
    best_rx = np.zeros((h, w), dtype=np.float32)
    best_ry = np.zeros((h, w), dtype=np.float32)
    best_tx = np.zeros((h, w), dtype=np.float32)
    best_ty = np.zeros((h, w), dtype=np.float32)

    ay2 = float(aniso_y * aniso_y)
    for dy in (-1, 0, 1):
        ny = (iy + dy) % cells_y
        for dx in (-1, 0, 1):
            nx = (ix + dx) % cells_x
            rx = float(dx) + px_off[ny, nx] - fx
            ry = float(dy) + py_off[ny, nx] - fy
            dist2 = rx * rx + ry * ry * ay2
            closer1 = dist2 < d1
            closer2 = (~closer1) & (dist2 < d2)
            d2 = np.where(closer1, d1, np.where(closer2, dist2, d2))
            d1 = np.where(closer1, dist2, d1)
            cid = np.where(closer1, cell_h[ny, nx], cid)
            best_rx = np.where(closer1, rx, best_rx)
            best_ry = np.where(closer1, ry, best_ry)
            best_tx = np.where(closer1, cell_tx[ny, nx], best_tx)
            best_ty = np.where(closer1, cell_ty[ny, nx], best_ty)

    f1 = np.sqrt(np.maximum(0.0, d1))
    f2 = np.sqrt(np.maximum(0.0, d2))
    edge = f2 - f1
    facet_h = cid + best_tx * best_rx + best_ty * best_ry
    return f1.astype(np.float32), edge.astype(np.float32), cid.astype(np.float32), facet_h.astype(np.float32)


def exact_torus_sastrugi_field(
    target_size: int,
    work_size: int,
    num_mounds: int,
    wind_rad: float,
    rng: np.random.Generator,
    len_range: Tuple[float, float],
    wid_range: Tuple[float, float],
    asymmetry: float = 2.8,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    100% exact torus-periodic wind-sculpted asymmetric sastrugi whaleback drifts.
    Uses exact minimum torus distance on [0, 1)^2 (ZERO cell cutoff, ZERO seams!),
    evaluated cleanly at work_size and periodic-FFT upsampled to target_size.
    Returns (sastrugi_h, prow_undercut_mask).
    """
    u = np.arange(work_size, dtype=np.float32) / float(work_size)
    U, V = np.meshgrid(u, u)

    # Stratified jittered seed placement for balanced coverage without clumping
    gn = max(2, int(round(math.sqrt(num_mounds))))
    sx_list, sy_list = [], []
    for gy in range(gn):
        for gx in range(gn):
            sx_list.append((gx + float(rng.uniform(0.12, 0.88))) / float(gn))
            sy_list.append((gy + float(rng.uniform(0.12, 0.88))) / float(gn))
    while len(sx_list) < num_mounds:
        sx_list.append(float(rng.random()))
        sy_list.append(float(rng.random()))

    h_acc = np.zeros((work_size, work_size), dtype=np.float32)
    prow_acc = np.zeros((work_size, work_size), dtype=np.float32)

    for i in range(num_mounds):
        sx = sx_list[i]
        sy = sy_list[i]
        l_tail = float(rng.uniform(len_range[0], len_range[1]))
        l_prow = l_tail / asymmetry
        w_half = float(rng.uniform(wid_range[0], wid_range[1]))
        amp = float(rng.uniform(0.55, 1.05))
        ang = wind_rad + float(rng.uniform(-0.14, 0.14))
        ca, sa = math.cos(ang), math.sin(ang)

        # Exact torus displacement in [-0.5, 0.5)
        rx = np.mod(U - sx + 0.5, 1.0) - 0.5
        ry = np.mod(V - sy + 0.5, 1.0) - 0.5

        # Rotate into local wind frame
        u_w = ca * rx + sa * ry
        v_w = -sa * rx + ca * ry

        u_norm = np.where(u_w < 0.0, u_w / l_prow, u_w / l_tail)
        # Teardrop cross-section tapers gracefully toward downwind tail
        taper = np.clip(1.0 - np.maximum(0.0, u_norm) * 0.45, 0.32, 1.15)
        v_norm = v_w / (w_half * taper)
        r2 = u_norm * u_norm + v_norm * v_norm

        mound = np.maximum(0.0, 1.0 - r2)
        # Sculpted spine crest with smooth streamlined flanks
        crest = np.power(mound, 1.55) * (1.0 + 0.28 * np.exp(-v_norm * v_norm * 4.5))
        val = crest * amp

        # Smooth-max fusion so drifts sculpt into continuous alpine snowfields
        k = 0.16
        hb = np.clip(0.5 + 0.5 * (val - h_acc) / k, 0.0, 1.0)
        h_acc = h_acc * (1.0 - hb) + val * hb + k * hb * (1.0 - hb)

        # Steep eroded upwind prow rim (where wind carves crisp undercut crust lips)
        prow_z = np.exp(-((u_norm + 0.62) * 3.4) ** 2) * np.exp(-v_norm * v_norm * 2.2) * amp
        prow_acc = np.maximum(prow_acc, prow_z)

    h_up = np.clip(upsample_periodic_fft(h_acc, target_size), 0.0, 1.5)
    prow_up = np.clip(upsample_periodic_fft(prow_acc, target_size), 0.0, 1.0)
    return h_up.astype(np.float32), prow_up.astype(np.float32)


def multi_scale_normal_blend(
    h_macro: np.ndarray,
    str_macro: float,
    h_meso: np.ndarray,
    str_meso: float,
    h_micro: np.ndarray,
    str_micro: float,
) -> np.ndarray:
    """
    Combines multi-scale periodic Scharr slopes into an OpenGL tangent-space (+Y up)
    normal map with strong sculptural form and razor-sharp micro-detail.
    """
    def scharr_step(a: np.ndarray, step: int) -> Tuple[np.ndarray, np.ndarray]:
        def r(dy: int, dx: int) -> np.ndarray:
            return np.roll(np.roll(a, dy * step, axis=0), dx * step, axis=1)
        gx = (
            3.0 * (r(1, -1) - r(1, 1))
            + 10.0 * (r(0, -1) - r(0, 1))
            + 3.0 * (r(-1, -1) - r(-1, 1))
        ) * (1.0 / (32.0 * float(step)))
        gy = (
            3.0 * (r(-1, 1) - r(1, 1))
            + 10.0 * (r(-1, 0) - r(1, 0))
            + 3.0 * (r(-1, -1) - r(1, -1))
        ) * (1.0 / (32.0 * float(step)))
        return gx.astype(np.float32), gy.astype(np.float32)

    gx0, gy0 = scharr_step(h_macro, 6)
    gx1, gy1 = scharr_step(h_meso, 2)
    gx2, gy2 = scharr_step(h_micro, 1)

    dh_dx = gx0 * str_macro + gx1 * str_meso + gx2 * str_micro
    dh_dy = gy0 * str_macro + gy1 * str_meso + gy2 * str_micro

    nx = -dh_dx
    ny = +dh_dy
    nz = np.ones_like(nx, dtype=np.float32)
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    nx *= inv_l
    ny *= inv_l
    nz *= inv_l

    rgb = np.stack([nx * 0.5 + 0.5, ny * 0.5 + 0.5, nz * 0.5 + 0.5], axis=-1)
    return np.clip(np.round(rgb * 255.0), 0, 255).astype(np.uint8)


def save_pbr_pack(prefix: str, alb: np.ndarray, nrm_u8: np.ndarray, rgh: np.ndarray) -> None:
    TERRAIN_DIR.mkdir(parents=True, exist_ok=True)
    alb_u8 = np.clip(np.round(alb * 255.0), 0, 255).astype(np.uint8)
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


# ---------------------------------------------------------------------------
# TEXTURE 1: STARKILLER SNOW (Wind-Carved Sastrugi Alpine Snow)
# ---------------------------------------------------------------------------
def build_starkiller_snow_pbr() -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    t0 = time.perf_counter()
    print("[1/2] Building 2048x2048 seamless starkiller_snow PBR pack...")
    rng = np.random.default_rng(SEED_SNOW)
    S = PBR_SIZE
    u = np.arange(S, dtype=np.float32) / float(S)
    U, V = np.meshgrid(u, u)

    # Natural sweeping arctic wind direction (-22 deg: sweeps diagonally across snowfields)
    wind_rad = math.radians(-22.0)
    wx, wy = math.cos(wind_rad), math.sin(wind_rad)
    px_w, py_w = -wy, wx  # Cross-wind perpendicular vector

    # Strictly periodic multi-scale organic flow warp
    wu_big = periodic_fft_noise((S, S), beta=2.55, rng=rng, min_freq=1.0, max_freq=6.0) * 0.032
    wv_big = periodic_fft_noise((S, S), beta=2.55, rng=rng, min_freq=1.0, max_freq=6.0) * 0.032
    wu_med = periodic_fft_noise((S, S), beta=2.10, rng=rng, min_freq=5.0, max_freq=22.0) * 0.009
    wv_med = periodic_fft_noise((S, S), beta=2.10, rng=rng, min_freq=5.0, max_freq=22.0) * 0.009

    # Layer 1: Broad glacial snowfield swells elongated ALONG wind (stretch_along > stretch_across!)
    macro_swell = periodic_fft_noise(
        (S, S), beta=2.55, rng=rng, min_freq=1.0, max_freq=10.0,
        stretch_along=2.4, stretch_across=0.65, angle_rad=wind_rad,
    )
    macro_swell = normalize_01(macro_swell, 1.0, 99.0)

    # Layer 2: Exact torus-periodic asymmetric sastrugi whaleback drifts (ZERO cutoff, ZERO seams!)
    sast_big_raw, prow_big_raw = exact_torus_sastrugi_field(
        target_size=S, work_size=512, num_mounds=24, wind_rad=wind_rad, rng=rng,
        len_range=(0.14, 0.24), wid_range=(0.042, 0.072), asymmetry=2.8,
    )
    sast_med_raw, prow_med_raw = exact_torus_sastrugi_field(
        target_size=S, work_size=512, num_mounds=64, wind_rad=wind_rad + 0.06, rng=rng,
        len_range=(0.075, 0.14), wid_range=(0.020, 0.038), asymmetry=3.0,
    )
    # Apply periodic domain warp so every sastrugi ridge curves organically
    sast_big = sample_periodic_bilinear(sast_big_raw, U + wu_big, V + wv_big)
    prow_big = sample_periodic_bilinear(prow_big_raw, U + wu_big, V + wv_big)
    sast_med = sample_periodic_bilinear(sast_med_raw, U + wu_big * 0.7 + wu_med, V + wv_big * 0.7 + wv_med)
    prow_med = sample_periodic_bilinear(prow_med_raw, U + wu_big * 0.7 + wu_med, V + wv_big * 0.7 + wv_med)

    # Layer 3: Burgers wind-advected anisotropic sastrugi ridges (ALL aligned with wind_rad!)
    drift_wave = periodic_fft_noise(
        (S, S), beta=2.15, rng=rng, min_freq=3.0, max_freq=22.0,
        stretch_along=3.1, stretch_across=0.52, angle_rad=wind_rad - 0.04,
    )
    drift_wave = normalize_01(drift_wave, 1.5, 98.5)
    # Two-step Burgers advection steepens smooth drifts into razor-crisp wind-sculpted cornices
    u_a1 = U - (wx * 0.020 + px_w * 0.008) * (drift_wave - 0.5) + wu_med * 0.45
    v_a1 = V - (wy * 0.020 + py_w * 0.008) * (drift_wave - 0.5) + wv_med * 0.45
    drift_adv = sample_periodic_bilinear(drift_wave, u_a1, v_a1)
    u_a2 = U - (wx * 0.013 + px_w * 0.006) * (drift_adv - 0.5)
    v_a2 = V - (wy * 0.013 + py_w * 0.006) * (drift_adv - 0.5)
    drift_sharp = sample_periodic_bilinear(drift_adv, u_a2, v_a2)

    h_macro = (
        macro_swell * 0.40
        + sast_big * 0.42
        + drift_sharp * 0.36
    ).astype(np.float32)

    # Directional slopes along wind and across wind
    h_w_fwd = sample_periodic_bilinear(h_macro, U + wx * 0.0045, V + wy * 0.0045)
    h_w_bwd = sample_periodic_bilinear(h_macro, U - wx * 0.0045, V - wy * 0.0045)
    wind_slope = (h_w_fwd - h_w_bwd) * 28.0  # >0: steep wind-eroded upwind flank

    h_c_fwd = sample_periodic_bilinear(h_macro, U + px_w * 0.0040, V + py_w * 0.0040)
    h_c_bwd = sample_periodic_bilinear(h_macro, U - px_w * 0.0040, V - py_w * 0.0040)
    cross_slope = (h_c_fwd - h_c_bwd) * 24.0

    # Layer 4: Sparse crisp wind-carved snow-crust overhang ledges (like Hoth photogrammetry!)
    # Uses directional wind-aligned shear ridges ONLY on localized eroded edges -> ZERO woodgrain rings!
    erode_patch = periodic_fft_noise(
        (S, S), beta=2.20, rng=rng, min_freq=2.0, max_freq=14.0,
        stretch_along=2.4, stretch_across=0.70, angle_rad=wind_rad,
    )
    erode_mask = (
        smoothstep(0.28, 1.15, erode_patch)
        * smoothstep(0.10, 0.52, np.maximum(wind_slope * 0.75, cross_slope * 0.65) + prow_big * 0.32)
    )
    # Fine crisp wind-laminated overhang shelves (oriented along wind, warped organically)
    shelf_n = periodic_fft_noise(
        (S, S), beta=1.75, rng=rng, min_freq=16.0, max_freq=88.0,
        stretch_along=3.8, stretch_across=0.40, angle_rad=wind_rad + 0.03,
    )
    # Asymmetric sharp lip edge (bright crest lip + crisp narrow undercut shadow line)
    shelf_step = np.tanh(shelf_n * 1.45)
    shelf_lip_d = sample_periodic_bilinear(shelf_step, U + px_w * 0.0022, V + py_w * 0.0022) - shelf_step
    crust_ledge = (shelf_step * 0.24 + np.clip(shelf_lip_d, -0.8, 0.8) * 0.26) * erode_mask
    lip_rim = smoothstep(0.12, 0.42, shelf_lip_d) * erode_mask
    lip_under = smoothstep(-0.12, -0.45, shelf_lip_d) * erode_mask

    # Layer 5: Feathered wind-glazed icy crust tongues (natural soft transitions, NO cow-print camo!)
    ice_macro = periodic_fft_noise(
        (S, S), beta=2.35, rng=rng, min_freq=1.5, max_freq=10.0,
        stretch_along=2.6, stretch_across=0.68, angle_rad=wind_rad,
    )
    ice_med = periodic_fft_noise(
        (S, S), beta=1.95, rng=rng, min_freq=6.0, max_freq=34.0,
        stretch_along=2.8, stretch_across=0.60, angle_rad=wind_rad,
    )
    # Concentrates gently on wind-scoured hollows & wind-polished sastrugi tails
    ice_signal = ice_macro * 0.68 + ice_med * 0.32 + (0.48 - drift_sharp) * 0.45 + smoothstep(-0.4, 0.0, wind_slope) * 0.28
    # Soft wide transition so glazed ice crusts blend organically through packed windslab into soft snow!
    glazed_ice = smootherstep(-0.10, 1.35, ice_signal)

    # Layer 6: Directional longitudinal wind-scour flutes (STRICTLY aligned along wind_rad!)
    flute_med = periodic_fft_noise(
        (S, S), beta=1.70, rng=rng, min_freq=10.0, max_freq=78.0,
        stretch_along=4.4, stretch_across=0.36, angle_rad=wind_rad,
    )
    flute_fine = periodic_fft_noise(
        (S, S), beta=1.48, rng=rng, min_freq=36.0, max_freq=260.0,
        stretch_along=3.8, stretch_across=0.40, angle_rad=wind_rad + 0.03,
    )
    flutes = (flute_med * 0.64 + flute_fine * 0.36) * (0.40 + 0.60 * glazed_ice)

    # Layer 7: Soft packed granular alpine powder micro-relief (stronger in sheltered matte snow)
    powder_med = periodic_fbm(
        (S, S), 24, 24, 4, rng, persistence=0.55, ridged=False,
        warp_u=wu_med * 0.35, warp_v=wv_med * 0.35,
    )
    powder_fine = periodic_fft_noise((S, S), beta=1.40, rng=rng, min_freq=64.0, max_freq=360.0)
    pf1, _, pcid1, _ = periodic_faceted_voronoi(
        (S, S), 54, 54, rng, jitter=0.88, tilt_scale=0.14,
        warp_u=wu_med * 0.25, warp_v=wv_med * 0.25,
    )
    snow_clumps = np.power(np.clip(1.0 - pf1 / 0.32, 0.0, 1.0), 1.45) * smoothstep(0.68, 0.94, pcid1)
    matte_mask = 1.0 - glazed_ice * 0.62

    # Layer 8: Crisp fine ice-crystal sparkle grain (sparse pinpoint diamond facets)
    spark_f1, _, spark_cid, _ = periodic_faceted_voronoi(
        (S, S), 220, 220, rng, jitter=0.92, tilt_scale=0.0,
    )
    spark_a = smoothstep(0.32, 0.05, spark_f1) * smoothstep(0.76, 0.98, spark_cid)
    spark_hf = periodic_fft_noise((S, S), beta=0.72, rng=rng, min_freq=240.0, max_freq=820.0)
    spark_b = smoothstep(2.05, 3.15, spark_hf)
    sparkle = np.clip(spark_a * 0.88 + spark_b * 0.55, 0.0, 1.0)

    # Multi-scale heights calibrated for crisp, realistic snow normal strength (stdRG ~0.065..0.085)
    h_meso = (
        sast_med * 0.30
        + drift_sharp * 0.22
        + crust_ledge * 0.42
        + flute_med * 0.032
        + snow_clumps * 0.060 * matte_mask
    ).astype(np.float32)

    h_micro = (
        crust_ledge * 0.16
        + flutes * 0.018
        + (powder_med - 0.5) * 0.048 * matte_mask
        + powder_fine * 0.009 * matte_mask
        + snow_clumps * 0.038 * matte_mask
    ).astype(np.float32)

    h_total = (h_macro + h_meso * 0.55 + h_micro * 0.45).astype(np.float32)

    # Crisp clean OpenGL normal map (zero muddiness, zero over-bump)
    nrm_u8 = multi_scale_normal_blend(
        h_macro=h_macro, str_macro=24.0,
        h_meso=h_meso, str_meso=10.5,
        h_micro=h_micro, str_micro=4.8,
    )

    # Multi-scale curvature & hollow occlusion
    h_blur_l = gaussian_blur_periodic(h_total, 28.0)
    h_blur_m = gaussian_blur_periodic(h_total, 7.5)
    h_blur_s = gaussian_blur_periodic(h_total, 2.0)
    curv_l = h_total - h_blur_l
    curv_m = h_total - h_blur_m
    curv_s = h_total - h_blur_s

    trough_k = np.clip(
        smoothstep(0.06, -0.28, curv_l) * 0.58
        + smoothstep(0.03, -0.16, curv_m) * 0.38
        + prow_big * 0.26
        + lip_under * 0.45,
        0.0, 1.0,
    )
    crest_k = np.clip(
        smoothstep(-0.02, 0.24, curv_l) * 0.55
        + smoothstep(0.02, 0.14, curv_m) * 0.42
        + lip_rim * 0.65,
        0.0, 1.0,
    )

    # Bright natural cold alpine snow matching TFA Starkiller Base & Hoth (ZERO yellow/pink/cyan!)
    c_crest = np.array([245.0, 248.0, 253.0], dtype=np.float32) / 255.0
    c_snow_mid = np.array([232.0, 238.0, 246.0], dtype=np.float32) / 255.0
    c_ice_crust = np.array([208.0, 222.0, 237.0], dtype=np.float32) / 255.0
    c_trough_ice = np.array([189.0, 206.0, 226.0], dtype=np.float32) / 255.0
    c_deep_lip = np.array([164.0, 184.0, 209.0], dtype=np.float32) / 255.0
    c_spark = np.array([251.0, 253.0, 255.0], dtype=np.float32) / 255.0

    alb = np.broadcast_to(c_snow_mid[None, None, :], (S, S, 3)).copy()
    alb = alb * (1.0 - crest_k[:, :, None] * 0.78) + c_crest[None, None, :] * (crest_k[:, :, None] * 0.78)
    alb = alb * (1.0 - glazed_ice[:, :, None] * 0.38) + c_ice_crust[None, None, :] * (glazed_ice[:, :, None] * 0.38)
    alb = alb * (1.0 - trough_k[:, :, None] * 0.62) + c_trough_ice[None, None, :] * (trough_k[:, :, None] * 0.62)
    alb = alb * (1.0 - lip_under[:, :, None] * 0.52) + c_deep_lip[None, None, :] * (lip_under[:, :, None] * 0.52)

    # Subtle micro-relief contrast
    micro_ao = np.clip(1.0 + curv_s * 0.44 + flutes * 0.013 + powder_fine * 0.009 * matte_mask, 0.90, 1.06)
    alb *= micro_ao[:, :, None]

    # Sunlit fine ice-crystal sparkles
    spark_vis = sparkle * (0.45 + 0.55 * crest_k) * (1.0 - trough_k * 0.55)
    alb = alb * (1.0 - spark_vis[:, :, None] * 0.65) + c_spark[None, None, :] * (spark_vis[:, :, None] * 0.65)

    alb = np.clip(alb, 0.60, 0.992)
    # Strict cold-snow channel separation (guarantees 0 pink & 0 yellow even after JPEG DCT!)
    alb[:, :, 1] = np.minimum(alb[:, :, 1], alb[:, :, 2] - 0.015)
    alb[:, :, 0] = np.minimum(alb[:, :, 0], alb[:, :, 1] - 0.014)
    alb = np.clip(alb, 0.58, 0.992)

    # Roughness map:
    # - Packed matte snow: 0.72..0.88 (natural drifted snowfields)
    # - Wind-glazed icy crusts: 0.28..0.45 (softly feathered wind-scoured icy tongues)
    # - Fine crystalline sparkle grain: pinpoint dips down to 0.22..0.34
    rgh_matte = (
        0.79
        + trough_k * 0.07
        - crest_k * 0.04
        + (powder_med - 0.5) * 0.06
        + powder_fine * 0.015
    )
    rgh_matte = np.clip(rgh_matte, 0.72, 0.88)

    rgh_ice = (
        0.38
        - smoothstep(0.40, 0.95, glazed_ice) * 0.09
        + flutes * 0.028
        + lip_under * 0.05
    )
    rgh_ice = np.clip(rgh_ice, 0.28, 0.45)

    # Smooth organic feathered transition (NO hard binary cow-print patches!)
    ice_w = np.power(np.clip(glazed_ice, 0.0, 1.0), 1.35)
    rgh = rgh_matte * (1.0 - ice_w) + rgh_ice * ice_w
    rgh = rgh * (1.0 - lip_rim * 0.32) + 0.42 * (lip_rim * 0.32)
    # Crisp fine crystalline sparkle grain across sunlit snow
    rgh = rgh * (1.0 - sparkle * 0.70) + 0.22 * (sparkle * 0.70)
    rgh = np.clip(rgh, 0.22, 0.88).astype(np.float32)

    save_pbr_pack("starkiller_snow", alb, nrm_u8, rgh)
    print(f"    -> starkiller_snow saved in {time.perf_counter() - t0:.2f}s")
    return alb, nrm_u8, rgh


# ---------------------------------------------------------------------------
# TEXTURE 2: STARKILLER CLIFF (Dark Ilum Volcanic Basalt & Granite + Snow)
# ---------------------------------------------------------------------------
def build_starkiller_cliff_pbr() -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    t0 = time.perf_counter()
    print("[2/2] Building 2048x2048 seamless starkiller_cliff PBR pack...")
    rng = np.random.default_rng(SEED_CLIFF)
    S = PBR_SIZE
    u = np.arange(S, dtype=np.float32) / float(S)
    U, V = np.meshgrid(u, u)

    # -----------------------------------------------------------------------
    # 1. Tectonic Bedding Warp & Bold Horizontal Volcanic Strata Benches
    #    y=0 is TOP of cliff (+world Y), y=S-1 is BOTTOM (-world Y).
    # -----------------------------------------------------------------------
    bed_warp_l = periodic_fft_noise(
        (S, S), beta=2.50, rng=rng, min_freq=1.0, max_freq=6.0,
        stretch_along=1.8, stretch_across=0.8, angle_rad=0.0,
    ) * 0.024
    bed_warp_m = periodic_fft_noise(
        (S, S), beta=1.95, rng=rng, min_freq=6.0, max_freq=30.0,
        stretch_along=1.6, stretch_across=0.9, angle_rad=0.0,
    ) * 0.0065
    # Gentle geological dip + fault undulation across U
    fault_u = np.sin(2.0 * math.pi * U + 0.5) * 0.022 + np.sin(2.0 * math.pi * 2.0 * U - 1.3) * 0.011
    V_bed = np.mod(V + bed_warp_l + bed_warp_m + fault_u, 1.0)

    # Asymmetric stepped volcanic basalt strata profile (broad horizontal benches + sharp overhangs)
    prof_n = 2048
    tv = np.arange(prof_n, dtype=np.float32) / float(prof_n)
    strata_1d = np.zeros(prof_n, dtype=np.float32)
    bed_specs = [
        (3, 0.34, 0.5),
        (6, 0.25, 2.2),
        (10, 0.18, 4.1),
        (15, 0.12, 1.1),
        (23, 0.07, 3.0),
        (37, 0.04, 5.2),
    ]
    for freq, amp, ph in bed_specs:
        ang = 2.0 * math.pi * float(freq) * tv + ph
        wave = np.sin(ang) - 0.42 * np.sin(2.0 * ang) + 0.18 * np.sin(3.0 * ang)
        strata_1d += amp * wave
    strata_1d = normalize_01(strata_1d, 0.0, 100.0)
    # Architectural horizontal stepped rock ledges
    bench_steps = 7.0
    bp = strata_1d * bench_steps
    strata_stepped = (np.floor(bp) + smootherstep(0.20, 0.86, bp - np.floor(bp))) / bench_steps
    strata_1d = strata_1d * 0.52 + strata_stepped * 0.48

    idx_f = V_bed * float(prof_n)
    i0 = np.floor(idx_f).astype(np.int32) % prof_n
    i1 = (i0 + 1) % prof_n
    fr = (idx_f - np.floor(idx_f)).astype(np.float32)
    strata_h = (strata_1d[i0] * (1.0 - fr) + strata_1d[i1] * fr).astype(np.float32)

    # Horizontal strata ledge derivative: positive = upward-facing shelf!
    strata_up = (np.roll(strata_h, -8, axis=0) - np.roll(strata_h, 8, axis=0)) * 2.2
    strata_seam = smoothstep(0.18, 0.62, np.abs((np.roll(strata_h, -4, axis=0) - np.roll(strata_h, 4, axis=0)) * 3.0))

    # -----------------------------------------------------------------------
    # 2. Bold Chiseled Angular Volcanic Basalt & Fractured Granite Monoliths
    # -----------------------------------------------------------------------
    fw_u1 = periodic_fft_noise((S, S), beta=2.05, rng=rng, min_freq=3.0, max_freq=32.0) * 0.024
    fw_v1 = periodic_fft_noise((S, S), beta=2.05, rng=rng, min_freq=3.0, max_freq=32.0) * 0.018
    fw_u2 = periodic_fft_noise((S, S), beta=1.60, rng=rng, min_freq=14.0, max_freq=130.0) * 0.0052
    fw_v2 = periodic_fft_noise((S, S), beta=1.60, rng=rng, min_freq=14.0, max_freq=130.0) * 0.0046

    # Scale A: Massive fractured basalt cliff blocks (bold architectural rock faces!)
    _, edge_big, cid_big, facet_big = periodic_faceted_voronoi(
        (S, S), cells_x=5, cells_y=8, rng=rng, jitter=0.74, tilt_scale=0.62,
        warp_u=fw_u1 + fw_u2, warp_v=fw_v1 + fw_v2, aniso_y=1.22,
    )
    # Scale B: Meso angular cleaved granite/basalt slabs
    _, edge_med, cid_med, facet_med = periodic_faceted_voronoi(
        (S, S), cells_x=11, cells_y=16, rng=rng, jitter=0.78, tilt_scale=0.58,
        warp_u=fw_u1 * 0.55 + fw_u2 * 1.10, warp_v=fw_v1 * 0.55 + fw_v2 * 1.10, aniso_y=1.18,
    )
    # Scale C: Fine chipped basalt cleavage spalling (crisp, not noisy gravel)
    _, edge_sm, cid_sm, facet_sm = periodic_faceted_voronoi(
        (S, S), cells_x=28, cells_y=38, rng=rng, jitter=0.80, tilt_scale=0.42,
        warp_u=fw_u2 * 0.85, warp_v=fw_v2 * 0.85, aniso_y=1.10,
    )

    bev_big = smoothstep(0.0, 0.095, edge_big)
    bev_med = smoothstep(0.0, 0.085, edge_med)
    bev_sm = smoothstep(0.0, 0.075, edge_sm)

    # Organic deep dark fracture cracks & tectonic fissures
    crack_gate = smoothstep(0.24, 0.78, periodic_fbm((S, S), 6, 8, 3, rng))
    crack_big = (1.0 - smoothstep(0.003, 0.028, edge_big)) * (0.60 + 0.40 * crack_gate)
    crack_med = (1.0 - smoothstep(0.002, 0.022, edge_med)) * (0.35 + 0.65 * crack_gate)
    crack_sm = (1.0 - smoothstep(0.001, 0.015, edge_sm)) * 0.42
    cracks = np.clip(np.maximum.reduce([crack_big, crack_med * 0.82, crack_sm * 0.48, strata_seam * 0.65]), 0.0, 1.0)

    # Sharp chiseled basalt bevel edges right beside block fractures (for icy edge glint!)
    bevel_lip_big = smoothstep(0.018, 0.055, edge_big) * (1.0 - smoothstep(0.055, 0.145, edge_big))
    bevel_lip_med = smoothstep(0.015, 0.048, edge_med) * (1.0 - smoothstep(0.048, 0.130, edge_med))

    # Ridged fractured crags + HORIZONTAL basalt strata laminations (stretch_along > stretch_across!)
    crag_ridge = periodic_fbm(
        (S, S), 10, 14, 4, rng, persistence=0.56, ridged=True,
        warp_u=fw_u2, warp_v=fw_v2,
    )
    h_striation = periodic_fft_noise(
        (S, S), beta=1.60, rng=rng, min_freq=14.0, max_freq=180.0,
        stretch_along=3.6, stretch_across=0.38, angle_rad=0.03,
    )
    oblique_cleave = periodic_fft_noise(
        (S, S), beta=1.65, rng=rng, min_freq=16.0, max_freq=150.0,
        stretch_along=2.8, stretch_across=0.45, angle_rad=math.radians(32.0),
    )
    basalt_pit = periodic_fft_noise((S, S), beta=1.35, rng=rng, min_freq=55.0, max_freq=360.0)
    fine_grit = periodic_fft_noise((S, S), beta=1.05, rng=rng, min_freq=160.0, max_freq=640.0)

    # Compose bold chiseled dark volcanic rock relief
    h_rock_macro = (
        strata_h * 0.86
        + (facet_big - 0.5) * 0.72 * bev_big
        - crack_big * 0.42
    ).astype(np.float32)

    h_rock_meso = (
        (facet_med - 0.5) * 0.42 * bev_med
        + (crag_ridge - 0.44) * 0.24
        + h_striation * 0.065
        - crack_med * 0.32
        - strata_seam * 0.22
    ).astype(np.float32)

    h_rock_micro = (
        (facet_sm - 0.5) * 0.14 * bev_sm
        - crack_sm * 0.12
        + h_striation * 0.032
        + oblique_cleave * 0.018
        + basalt_pit * 0.018
        + fine_grit * 0.008
    ).astype(np.float32)

    h_rock = (h_rock_macro + h_rock_meso * 0.75 + h_rock_micro * 0.55).astype(np.float32)

    # -----------------------------------------------------------------------
    # 3. Wind-Packed Snow in Horizontal Strata Ledges & Jagged Crevices
    #    Coherent horizontal & oblique shelves (ZERO polka-dot paint blobs!)
    # -----------------------------------------------------------------------
    # Macro shelf slope from horizontal strata + major cliff monolith ledges
    h_mac_s = gaussian_blur_periodic(h_rock_macro, 6.0)
    macro_up = (np.roll(h_mac_s, -9, axis=0) - np.roll(h_mac_s, 9, axis=0)) * 1.35
    meso_up = (np.roll(h_rock_meso, -4, axis=0) - np.roll(h_rock_meso, 4, axis=0)) * 0.75

    # Horizontally-elongated wind-drift modulation breaks strata shelves naturally along U
    snow_band_n = periodic_fft_noise(
        (S, S), beta=2.10, rng=rng, min_freq=2.0, max_freq=18.0,
        stretch_along=2.8, stretch_across=0.65, angle_rad=math.radians(-6.0),
    )
    snow_edge_n = periodic_fft_noise(
        (S, S), beta=1.65, rng=rng, min_freq=14.0, max_freq=110.0,
        stretch_along=2.2, stretch_across=0.70, angle_rad=math.radians(-5.0),
    )

    # Sweeping horizontal strata snow ledges (strongest on upward-facing strata benches!)
    shelf_drive = strata_up * 0.52 + macro_up * 0.42 + meso_up * 0.16 + snow_band_n * 0.13 + snow_edge_n * 0.045
    snow_shelf_core = smoothstep(0.16, 0.44, shelf_drive)
    # Gently spread snow horizontally & slightly downward over the lip like real drifted snowpack
    snow_shelf_spr = aniso_blur_periodic(snow_shelf_core, sigma_along=7.5, sigma_across=2.6, angle_rad=0.0)
    snow_shelf_drape = np.maximum(snow_shelf_spr, np.roll(snow_shelf_spr, 5, axis=0) * 0.68)
    snow_shelf = smoothstep(0.18, 0.72, snow_shelf_drape + snow_edge_n * 0.09)

    # Crisp wind-packed snow wedged inside horizontal & oblique fracture crevices
    gx_m = np.roll(h_mac_s, -3, axis=1) - np.roll(h_mac_s, 3, axis=1)
    gy_m = np.roll(h_mac_s, -3, axis=0) - np.roll(h_mac_s, 3, axis=0)
    horiz_joint = smoothstep(0.32, 0.80, np.abs(gy_m) / (np.sqrt(gx_m * gx_m + gy_m * gy_m) + 1e-4))
    snow_crev = (
        smoothstep(0.16, 0.68, strata_seam * 0.92 + crack_big * 0.72 * horiz_joint + crack_med * 0.55 * horiz_joint)
        * smoothstep(-0.18, 0.72, snow_band_n + 0.15)
        * 0.92
    )

    # Combine horizontal strata snow shelves + packed crevice snow (~24..32% dramatic contrast!)
    snow_raw = np.clip(np.maximum(snow_shelf, snow_crev), 0.0, 1.0)
    # Feather edge slightly with wind-blown frost transition (no sticker-cutout borders!)
    snow_blend = smootherstep(0.12, 0.78, snow_raw)
    frost_halo = np.clip(
        aniso_blur_periodic(snow_blend, sigma_along=9.0, sigma_across=4.5, angle_rad=0.0) * 0.72
        + smoothstep(0.06, 0.28, shelf_drive) * 0.28,
        0.0, 0.70,
    ) * (1.0 - snow_blend)

    # Coupled heightfield: snow pillows gently on shelves & damps sharp basalt micro-noise beneath
    snow_pillow = gaussian_blur_periodic(snow_blend, 4.5) * 0.18 + snow_blend * 0.07
    snow_drift_m = periodic_fft_noise(
        (S, S), beta=1.80, rng=rng, min_freq=14.0, max_freq=140.0,
        stretch_along=3.2, stretch_across=0.48, angle_rad=math.radians(-8.0),
    ) * 0.018

    h_clf_macro = h_rock_macro + snow_pillow * 0.65
    h_clf_meso = h_rock_meso * (1.0 - snow_blend * 0.76) + snow_pillow * 0.30
    h_clf_micro = h_rock_micro * (1.0 - snow_blend * 0.86) + snow_drift_m * snow_blend

    # Deep crisp chiseled basalt fracture normal map (calibrated stdRG ~0.12..0.145)
    nrm_u8 = multi_scale_normal_blend(
        h_macro=h_clf_macro, str_macro=28.0,
        h_meso=h_clf_meso, str_meso=13.5,
        h_micro=h_clf_micro, str_micro=6.4,
    )

    # -----------------------------------------------------------------------
    # 4. Stark Dark Ilum Volcanic Basalt + Crisp Snow Crevices Albedo
    # -----------------------------------------------------------------------
    h_r_blur_l = gaussian_blur_periodic(h_rock, 20.0)
    h_r_blur_s = gaussian_blur_periodic(h_rock, 3.5)
    rock_curv_l = h_rock - h_r_blur_l
    rock_curv_s = h_rock - h_r_blur_s

    # Convex sharp basalt cleavage ridges & fractured block bevel edges
    convex_curv = np.clip(
        smoothstep(0.018, 0.14, rock_curv_s) * 0.70
        + smoothstep(0.04, 0.24, rock_curv_l) * 0.45,
        0.0, 1.0,
    )
    chiseled_edge = np.clip(
        np.maximum.reduce([
            convex_curv,
            bevel_lip_big * 0.92,
            bevel_lip_med * 0.78,
        ]),
        0.0, 1.0,
    ) * (1.0 - snow_blend * 0.90) * (1.0 - cracks * 0.82)

    # Stark TFA Ilum volcanic basalt & fractured dark granite palette
    c_crev_blk = np.array([12.0, 15.0, 20.0], dtype=np.float32) / 255.0
    c_basalt_dk = np.array([25.0, 30.0, 38.0], dtype=np.float32) / 255.0
    c_basalt_mid = np.array([44.0, 51.0, 62.0], dtype=np.float32) / 255.0
    c_granite_lt = np.array([72.0, 81.0, 95.0], dtype=np.float32) / 255.0
    c_edge_frost = np.array([112.0, 124.0, 140.0], dtype=np.float32) / 255.0
    c_snow_shd = np.array([178.0, 198.0, 222.0], dtype=np.float32) / 255.0
    c_snow_hi = np.array([236.0, 242.0, 250.0], dtype=np.float32) / 255.0

    mineral_v = np.clip(
        strata_h * 0.34
        + cid_big * 0.34
        + cid_med * 0.18
        + crag_ridge * 0.22,
        0.0, 1.0,
    )
    t1 = smoothstep(0.15, 0.56, mineral_v)[:, :, None]
    t2 = smoothstep(0.58, 0.92, mineral_v)[:, :, None]
    alb_rock = c_basalt_dk[None, None, :] * (1.0 - t1) + c_basalt_mid[None, None, :] * t1
    alb_rock = alb_rock * (1.0 - t2) + c_granite_lt[None, None, :] * t2

    # Crisp per-slab mineral tone & horizontal stratification texture
    slab_mod = (0.84 + 0.30 * cid_sm) * np.clip(1.0 + h_striation * 0.085 + basalt_pit * 0.055 + fine_grit * 0.032, 0.76, 1.24)
    alb_rock *= slab_mod[:, :, None]

    # Sharp frosted mineral highlights along chiseled basalt ridges (makes angular faces pop!)
    alb_rock = alb_rock * (1.0 - chiseled_edge[:, :, None] * 0.42) + c_edge_frost[None, None, :] * (chiseled_edge[:, :, None] * 0.42)

    # Undercut overhang shadow & deep fracture crevice AO
    overhang_shd = smoothstep(-0.04, -0.26, macro_up) * 0.48
    rock_ao = np.clip(1.0 + rock_curv_l * 0.32 + rock_curv_s * 0.38 - overhang_shd, 0.38, 1.18)
    alb_rock *= rock_ao[:, :, None]
    crack_dark = np.clip(cracks * (1.0 - snow_crev * 0.85), 0.0, 1.0)
    alb_rock = alb_rock * (1.0 - crack_dark[:, :, None] * 0.90) + c_crev_blk[None, None, :] * (crack_dark[:, :, None] * 0.90)

    # Natural feathered rime-frost transition near snow shelves
    alb_rock = alb_rock * (1.0 - frost_halo[:, :, None] * 0.38) + c_snow_shd[None, None, :] * (frost_halo[:, :, None] * 0.38)

    # Bright crisp wind-packed snow pockets (cool ice-blue shadow lip -> bright alpine white crest)
    snow_top_k = np.clip(
        smoothstep(0.18, 0.84, snow_raw) * 0.65
        + smoothstep(0.0, 0.32, shelf_drive) * 0.35
        + snow_drift_m * 3.5,
        0.0, 1.0,
    )
    alb_snow = c_snow_shd[None, None, :] * (1.0 - snow_top_k[:, :, None]) + c_snow_hi[None, None, :] * snow_top_k[:, :, None]
    alb = alb_rock * (1.0 - snow_blend[:, :, None]) + alb_snow * snow_blend[:, :, None]

    alb = np.clip(alb, 0.032, 0.975)
    # Strict cool arctic mineral hygiene (ZERO pink, ZERO yellow even post-JPEG!)
    alb[:, :, 1] = np.minimum(alb[:, :, 1], alb[:, :, 2] - 0.014)
    alb[:, :, 0] = np.minimum(alb[:, :, 0], alb[:, :, 1] - 0.012)
    alb = np.clip(alb, 0.025, 0.975)

    # -----------------------------------------------------------------------
    # 5. Physical Cliff Roughness:
    #    - Wet/icy dark rock edges & frozen meltwater glaze streaks: 0.35..0.55
    #    - Matte fractured stone & wind-packed snow pockets:         0.78..0.92
    # -----------------------------------------------------------------------
    # Vertical frozen meltwater / ice-glaze sheets weeping down dark rock below snow shelves
    melt_src = (
        np.roll(snow_blend, 12, axis=0) * 0.65
        + np.roll(snow_blend, 28, axis=0) * 0.55
        + np.roll(snow_blend, 52, axis=0) * 0.40
    )
    # Stretch vertically down cliff face (angle=pi/2 -> along vertical!)
    melt_flow = aniso_blur_periodic(melt_src, sigma_along=24.0, sigma_across=4.0, angle_rad=math.pi * 0.5)
    v_streak_n = periodic_fft_noise(
        (S, S), beta=1.65, rng=rng, min_freq=10.0, max_freq=120.0,
        stretch_along=3.2, stretch_across=0.42, angle_rad=math.pi * 0.5,
    )
    melt_glaze = smoothstep(0.10, 0.55, melt_flow) * smoothstep(-0.35, 0.85, v_streak_n) * (1.0 - snow_blend)

    # Wind-polished cleaved basalt facets on selected tilted stone slabs
    icy_slab_mask = smoothstep(0.62, 0.90, cid_med) * smoothstep(0.45, 0.85, crag_ridge) * (1.0 - snow_blend) * (1.0 - cracks)

    # Unified wet/icy dark rock edge & glaze mask (~25..32% of exposed rock catches crisp icy specular!)
    icy_rock_mask = np.clip(
        np.maximum.reduce([
            chiseled_edge * 1.05,
            melt_glaze * 0.98,
            icy_slab_mask * 0.82,
        ]),
        0.0, 1.0,
    )

    # Matte fractured basalt/granite rock (0.78..0.92)
    rgh_matte_rock = (
        0.84
        + cracks * 0.07
        + overhang_shd * 0.04
        + basalt_pit * 0.022
        + fine_grit * 0.012
        - (cid_med - 0.5) * 0.04
    )
    rgh_matte_rock = np.clip(rgh_matte_rock, 0.78, 0.92)

    # Matte wind-packed snow pockets (0.78..0.90)
    rgh_snow_pocket = np.clip(0.84 - snow_top_k * 0.05 + snow_drift_m * 0.8, 0.78, 0.90)

    # Wet/icy dark rock edges & frozen glaze streaks (0.35..0.55)
    rgh_icy_edge = np.clip(0.53 - icy_rock_mask * 0.18 + fine_grit * 0.015, 0.35, 0.55)

    rgh = rgh_matte_rock * (1.0 - snow_blend) + rgh_snow_pocket * snow_blend
    icy_w = smootherstep(0.14, 0.74, icy_rock_mask) * (1.0 - snow_blend * 0.95)
    rgh = rgh * (1.0 - icy_w) + rgh_icy_edge * icy_w
    rgh = np.clip(rgh, 0.35, 0.92).astype(np.float32)

    save_pbr_pack("starkiller_cliff", alb, nrm_u8, rgh)
    print(f"    -> starkiller_cliff saved in {time.perf_counter() - t0:.2f}s")
    return alb, nrm_u8, rgh


# ---------------------------------------------------------------------------
# Verification, Seamless Audit & 2x2 Tiled Contact Sheet with PBR Lighting
# ---------------------------------------------------------------------------
def check_seamless_ratio(arr: np.ndarray) -> Tuple[float, float, float]:
    """
    Returns (max_ratio, x_ratio, y_ratio) where ratio = mean_edge_diff / mean_interior_diff.
    A perfectly seamless periodic texture scores ~1.00 (no step discontinuity across boundary).
    """
    f = arr.astype(np.float32)
    edge_x = float(np.abs(f[:, 0] - f[:, -1]).mean())
    edge_y = float(np.abs(f[0, :] - f[-1, :]).mean())
    int_x = float(np.abs(f[:, 1:] - f[:, :-1]).mean())
    int_y = float(np.abs(f[1:, :] - f[:-1, :]).mean())
    rx = edge_x / max(1e-5, int_x)
    ry = edge_y / max(1e-5, int_y)
    return max(rx, ry), rx, ry


def compute_albedo_stats(path: Path) -> Dict[str, Tuple[float, float, float]]:
    arr = np.array(Image.open(path), dtype=np.float32) / 255.0
    srgb_mean = tuple(float(x) for x in arr.mean(axis=(0, 1)))
    lin_arr = srgb_to_linear(arr)
    lin_mean = tuple(float(x) for x in lin_arr.mean(axis=(0, 1)))
    lin_mean_as_srgb = tuple(float(x) for x in linear_to_srgb(np.array(lin_mean, dtype=np.float32)))
    return {
        "srgb_mean": srgb_mean,
        "lin_mean": lin_mean,
        "lin_mean_as_srgb": lin_mean_as_srgb,
        "rgb255_mean": tuple(float(x * 255.0) for x in srgb_mean),
    }


def render_pbr_preview(
    alb_u8: np.ndarray,
    nrm_u8: np.ndarray,
    rgh_u8: np.ndarray,
    light_dir: Tuple[float, float, float] = (-0.52, 0.54, 0.66),
    exposure: float = 1.05,
) -> np.ndarray:
    """
    Physically based GGX-approximated directional arctic sun + cold sky fill preview
    so we can judge real 3D normal crispness, specular glaze, and snow/basalt contrast.
    """
    alb_lin = srgb_to_linear(alb_u8.astype(np.float32) / 255.0)
    nrm = (nrm_u8.astype(np.float32) / 255.0) * 2.0 - 1.0
    n_len = np.sqrt(np.sum(nrm * nrm, axis=-1, keepdims=True) + 1e-8)
    nrm /= n_len
    rgh = np.clip(rgh_u8[:, :, 0].astype(np.float32) / 255.0, 0.08, 0.99)

    L = np.array(light_dir, dtype=np.float32)
    L /= float(np.linalg.norm(L))
    V = np.array([0.0, 0.0, 1.0], dtype=np.float32)
    H = L + V
    H /= float(np.linalg.norm(H))

    ndotl = np.clip(nrm[:, :, 0] * L[0] + nrm[:, :, 1] * L[1] + nrm[:, :, 2] * L[2], 0.0, 1.0)
    ndoth = np.clip(nrm[:, :, 0] * H[0] + nrm[:, :, 1] * H[1] + nrm[:, :, 2] * H[2], 0.0, 1.0)

    alpha = np.maximum(0.04, rgh * rgh)
    a2 = alpha * alpha
    denom = ndoth * ndoth * (a2 - 1.0) + 1.0
    D = a2 / (math.pi * denom * denom + 1e-6)
    spec_val = 0.045 * D * ndotl * 0.42

    sun_col = np.array([1.05, 1.07, 1.12], dtype=np.float32)
    sky_up = np.array([0.34, 0.46, 0.64], dtype=np.float32)
    sky_dn = np.array([0.14, 0.20, 0.30], dtype=np.float32)
    hemi_t = np.clip(nrm[:, :, 1] * 0.5 + 0.5, 0.0, 1.0)[:, :, None]
    amb = sky_dn[None, None, :] * (1.0 - hemi_t) + sky_up[None, None, :] * hemi_t

    lit_lin = alb_lin * (amb + sun_col[None, None, :] * ndotl[:, :, None] * 1.15) + sun_col[None, None, :] * spec_val[:, :, None]
    lit_lin *= exposure
    lit_tm = lit_lin / (lit_lin + 0.35) * 1.32
    lit_srgb = linear_to_srgb(np.clip(lit_tm, 0.0, 1.0))
    return np.clip(np.round(lit_srgb * 255.0), 0, 255).astype(np.uint8)


def tile_2x2_resize(arr_u8: np.ndarray, out_size: int) -> Image.Image:
    half = out_size // 2
    im = Image.fromarray(arr_u8, mode="RGB").resize((half, half), resample=Image.Resampling.LANCZOS)
    tiled = Image.new("RGB", (out_size, out_size))
    tiled.paste(im, (0, 0))
    tiled.paste(im, (half, 0))
    tiled.paste(im, (0, half))
    tiled.paste(im, (half, half))
    return tiled


def crop_1to1_seam_center(arr_u8: np.ndarray, crop_size: int) -> Image.Image:
    half = crop_size // 2
    rolled = np.roll(np.roll(arr_u8, half, axis=0), half, axis=1)
    return Image.fromarray(rolled[:crop_size, :crop_size], mode="RGB")


def build_contact_sheet() -> None:
    print("[3/3] Building 2x2 tiled + 1:1 seam-center verification contact sheet...")
    sn_a = np.array(Image.open(TERRAIN_DIR / "starkiller_snow.jpg"))
    sn_n = np.array(Image.open(TERRAIN_DIR / "starkiller_snow_n.jpg"))
    sn_r = np.array(Image.open(TERRAIN_DIR / "starkiller_snow_r.jpg"))
    cl_a = np.array(Image.open(TERRAIN_DIR / "starkiller_cliff.jpg"))
    cl_n = np.array(Image.open(TERRAIN_DIR / "starkiller_cliff_n.jpg"))
    cl_r = np.array(Image.open(TERRAIN_DIR / "starkiller_cliff_r.jpg"))

    sn_lit = render_pbr_preview(sn_a, sn_n, sn_r, light_dir=(-0.56, 0.56, 0.61), exposure=1.02)
    cl_lit = render_pbr_preview(cl_a, cl_n, cl_r, light_dir=(-0.48, 0.64, 0.60), exposure=1.18)

    cell = 640
    pad = 14
    hdr = 34
    cols, rows = 4, 3
    W = pad + cols * (cell + pad)
    H = pad + rows * (cell + hdr + pad)
    sheet = Image.new("RGB", (W, H), (18, 22, 30))
    draw = ImageDraw.Draw(sheet)

    panels = [
        (0, 0, "SNOW ALBEDO (2x2 TILED)", tile_2x2_resize(sn_a, cell)),
        (1, 0, "SNOW NORMAL OpenGL (2x2 TILED)", tile_2x2_resize(sn_n, cell)),
        (2, 0, "SNOW ROUGHNESS 0.22-0.88 (2x2 TILED)", tile_2x2_resize(sn_r, cell)),
        (3, 0, "SNOW PBR LIT PREVIEW (2x2 TILED)", tile_2x2_resize(sn_lit, cell)),
        (0, 1, "CLIFF ALBEDO (2x2 TILED)", tile_2x2_resize(cl_a, cell)),
        (1, 1, "CLIFF NORMAL OpenGL (2x2 TILED)", tile_2x2_resize(cl_n, cell)),
        (2, 1, "CLIFF ROUGHNESS 0.35-0.92 (2x2 TILED)", tile_2x2_resize(cl_r, cell)),
        (3, 1, "CLIFF PBR LIT PREVIEW (2x2 TILED)", tile_2x2_resize(cl_lit, cell)),
        (0, 2, "SNOW ALBEDO 1:1 (SEAM AT CENTER)", crop_1to1_seam_center(sn_a, cell)),
        (1, 2, "SNOW PBR LIT 1:1 (SEAM AT CENTER)", crop_1to1_seam_center(sn_lit, cell)),
        (2, 2, "CLIFF ALBEDO 1:1 (SEAM AT CENTER)", crop_1to1_seam_center(cl_a, cell)),
        (3, 2, "CLIFF PBR LIT 1:1 (SEAM AT CENTER)", crop_1to1_seam_center(cl_lit, cell)),
    ]

    for c_idx, r_idx, title, img in panels:
        x0 = pad + c_idx * (cell + pad)
        y0 = pad + r_idx * (cell + hdr + pad)
        draw.rectangle([x0, y0, x0 + cell - 1, y0 + hdr - 3], fill=(28, 35, 48))
        draw.text((x0 + 10, y0 + 10), title, fill=(226, 236, 248))
        sheet.paste(img, (x0, y0 + hdr))
        mid_x = x0 + cell // 2
        mid_y = y0 + hdr + cell // 2
        draw.line([(mid_x, y0 + hdr - 4), (mid_x, y0 + hdr - 1)], fill=(255, 96, 96), width=2)
        draw.line([(mid_x, y0 + hdr + cell), (mid_x, y0 + hdr + cell + 3)], fill=(255, 96, 96), width=2)
        draw.line([(x0 - 4, mid_y), (x0 - 1, mid_y)], fill=(255, 96, 96), width=2)
        draw.line([(x0 + cell, mid_y), (x0 + cell + 3, mid_y)], fill=(255, 96, 96), width=2)

    CONTACT_SHEET_PATH.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(CONTACT_SHEET_PATH, format="PNG", compress_level=6)
    print(f"    -> Contact sheet saved: {CONTACT_SHEET_PATH} ({W}x{H})")


def run_audit() -> None:
    print("\n================ STARKILLER BASE 2K PBR AUDIT REPORT ================")
    for prefix, label in [("starkiller_snow", "detail_mean_col"), ("starkiller_cliff", "cliff_mean_col")]:
        alb_p = TERRAIN_DIR / f"{prefix}.jpg"
        nrm_p = TERRAIN_DIR / f"{prefix}_n.jpg"
        rgh_p = TERRAIN_DIR / f"{prefix}_r.jpg"

        st = compute_albedo_stats(alb_p)
        sm = st["srgb_mean"]
        lm = st["lin_mean"]
        ls = st["lin_mean_as_srgb"]
        rgb255 = st["rgb255_mean"]

        alb_a = np.array(Image.open(alb_p), dtype=np.int16)
        r_c, g_c, b_c = alb_a[:, :, 0], alb_a[:, :, 1], alb_a[:, :, 2]
        pink_px = int(np.sum((r_c - g_c) > 2))
        yellow_px = int(np.sum(((r_c + g_c) * 0.5 - b_c) > 2))
        neon_blue_px = int(np.sum((b_c - r_c) > 58))

        nrm_a = np.array(Image.open(nrm_p), dtype=np.float32) / 255.0
        rgh_a = np.array(Image.open(rgh_p), dtype=np.float32)[:, :, 0] / 255.0

        print(f"\n[{prefix}] ({label})")
        print(f"  Size: {alb_a.shape[1]}x{alb_a.shape[0]}")
        print(f"  sRGB mean           : Color({sm[0]:.4f}, {sm[1]:.4f}, {sm[2]:.4f})  RGB255=({rgb255[0]:.1f}, {rgb255[1]:.1f}, {rgb255[2]:.1f})")
        print(f"  Linear mean         : Color({lm[0]:.4f}, {lm[1]:.4f}, {lm[2]:.4f})")
        print(f"  Lin-mean as sRGB    : Color({ls[0]:.4f}, {ls[1]:.4f}, {ls[2]:.4f})  (exact source_color match)")
        print(f"  Chroma audit        : pink_px={pink_px}, yellow_px={yellow_px}, neon_blue_px={neon_blue_px}, max(B-R)={int((b_c - r_c).max())}")
        print(f"  Normal mean / stdRG : mean=({nrm_a[:,:,0].mean():.3f},{nrm_a[:,:,1].mean():.3f},{nrm_a[:,:,2].mean():.3f}) stdRG=({nrm_a[:,:,0].std():.4f},{nrm_a[:,:,1].std():.4f})")
        print(
            f"  Roughness pcts      : min={rgh_a.min():.3f} p05={np.percentile(rgh_a, 5):.3f} "
            f"p15={np.percentile(rgh_a, 15):.3f} p30={np.percentile(rgh_a, 30):.3f} "
            f"p50={np.percentile(rgh_a, 50):.3f} p80={np.percentile(rgh_a, 80):.3f} "
            f"p95={np.percentile(rgh_a, 95):.3f} max={rgh_a.max():.3f}"
        )

        for suf in ("", "_n", "_r"):
            p = TERRAIN_DIR / f"{prefix}{suf}.jpg"
            arr = np.array(Image.open(p))
            rmax, rx, ry = check_seamless_ratio(arr)
            print(f"  Seamless {p.name:24s}: max_ratio={rmax:.4f} (x={rx:.4f}, y={ry:.4f}) size={p.stat().st_size:,} B")


def main() -> None:
    t_all = time.perf_counter()
    build_starkiller_snow_pbr()
    build_starkiller_cliff_pbr()
    build_contact_sheet()
    run_audit()
    print(f"\nAll Starkiller Base 2K PBR textures built & verified in {time.perf_counter() - t_all:.2f}s.")


if __name__ == "__main__":
    main()
