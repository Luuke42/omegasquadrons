#!/usr/bin/env python3
"""Bake seamless looping JONSWAP ocean wave tile atlases (8x8 = 64 frames over 8 seconds).

Usage:
    python tools/bake_wave_tiles.py [--presets calm,storm]

Outputs in assets/vfx/:
    ocean_waves_calm_8x8.png  + .import (2d_array_texture, lossless, mipmaps)
    ocean_waves_storm_8x8.png + .import (2d_array_texture, lossless, mipmaps)

Channel packing (256x256 per slice, 37 m patch, SLOPE_SCALE = 1.5):
    R = 0.5 + sx / (2 * 1.5)   -> unpacked sx = (R * 2 - 1) * 1.5
    G = 0.5 + sz / (2 * 1.5)   -> unpacked sz = (G * 2 - 1) * 1.5
    B = (sx*sx + sz*sz) / 2.25 -> LEAN slope second moment (mipmap variance = max(0, B*2.25 - sx^2 - sz^2))
    A = whitecap foam density [0, 1] from Jacobian wave folding with seamless temporal decay

Wavelengths below 0.4 m are smoothly filtered out so 8 fps playback never strobes.
Every angular frequency is snapped to an integer multiple of 2*pi/8s for an exact loop.
Strictly 7-bit ASCII. Requires only Python stdlib + numpy.
"""
import argparse
import math
import os
import struct
import zlib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
VFX_DIR = ROOT / "assets" / "vfx"
OUT_DIR = Path(os.environ.get("OMEGA_OUT", str(Path(os.environ.get("OMEGA_SCRATCH", os.environ.get("TEMP", "/tmp"))) / "waves")))

GRID = 256
PATCH_M = 37.0
FRAMES = 64
PERIOD_S = 8.0
SLOPE_SCALE = 1.5
GRAVITY = 9.81

PRESETS = {
    "calm": {
        "seed": 4201,
        "wind_speed": 8.0,
        "fetch": 45000.0,
        "wind_angle_deg": 22.0,
        "cross_weight": 0.20,
        "slope_gain": 1.15,
        "choppiness": 0.65,
        "foam_threshold": 0.55,
        "foam_gain": 1.8,
        "foam_decay": 0.84,
    },
    "storm": {
        "seed": 4207,
        "wind_speed": 18.5,
        "fetch": 180000.0,
        "wind_angle_deg": 18.0,
        "cross_weight": 0.28,
        "slope_gain": 1.35,
        "choppiness": 1.10,
        "foam_threshold": 0.72,
        "foam_gain": 2.4,
        "foam_decay": 0.88,
    },
}

ARRAY_IMPORT_TEMPLATE = """[remap]

importer="2d_array_texture"
type="CompressedTexture2DArray"
metadata={{
"imported_formats": ["s3tc_bptc", "etc2_astc"],
"vram_texture": true
}}

[deps]

source_file="res://assets/vfx/{filename}"

[params]

compress/mode=0
compress/high_quality=true
compress/lossy_quality=0.7
compress/uastc_level=0
compress/rdo_quality_loss=0.0
compress/hdr_compression=1
compress/normal_map=0
compress/channel_pack=0
mipmaps/generate=true
mipmaps/limit=-1
slices/horizontal=8
slices/vertical=8
"""


def write_png_rgba(path, arr):
    """Write an (H, W, 4) uint8 array as a lossless RGBA PNG using only stdlib zlib/struct."""
    path.parent.mkdir(parents=True, exist_ok=True)
    h, w, c = arr.shape
    assert c == 4 and arr.dtype == np.uint8

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    # PNG filter type 0 (None) prepended to each scanline
    raw = np.concatenate([np.zeros((h, 1), dtype=np.uint8), arr.reshape(h, w * 4)], axis=1).tobytes()
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, level=6)) + chunk(b"IEND", b"")
    path.write_bytes(png)


def jonswap_spectrum(kx, kz, cfg):
    k = np.sqrt(kx * kx + kz * kz)
    k_safe = np.maximum(k, 1e-6)
    omega = np.sqrt(GRAVITY * k_safe)

    u10 = cfg["wind_speed"]
    fetch = cfg["fetch"]
    alpha = 0.076 * ((u10 * u10) / (fetch * GRAVITY)) ** 0.22
    omega_p = 22.0 * ((GRAVITY * GRAVITY) / (u10 * fetch)) ** (1.0 / 3.0)
    gamma = 3.3
    sigma = np.where(omega <= omega_p, 0.07, 0.09)
    r = np.exp(-((omega - omega_p) ** 2) / (2.0 * (sigma * omega_p) ** 2))
    s_omega = (alpha * GRAVITY * GRAVITY / (omega ** 5)) * np.exp(-1.25 * (omega_p / omega) ** 4) * (gamma ** r)

    # Convert 1D frequency spectrum S(omega) to 2D wave-number spectrum E(kx, kz):
    # E(k) = S(omega) * (d_omega / dk) / k = S(omega) * (g / (2 * omega * k))
    s_k = s_omega * (GRAVITY / (2.0 * omega * k_safe))

    # Directional spreading (Hasselmann wind-aligned + secondary cross-swell)
    theta = np.arctan2(kz, kx)
    w_ang = math.radians(cfg["wind_angle_deg"])
    c1 = np.cos(0.5 * (theta - w_ang))
    spread1 = np.power(np.maximum(c1, 0.0), 6.0)
    c2 = np.cos(0.5 * (theta - (w_ang + math.radians(58.0))))
    spread2 = np.power(np.maximum(c2, 0.0), 4.0)
    spread = (1.0 - cfg["cross_weight"]) * spread1 + cfg["cross_weight"] * spread2
    # Suppress waves running strictly opposite to wind
    back = np.cos(theta - w_ang)
    spread *= np.where(back < 0.0, 0.12, 1.0)

    # Filter wavelengths below 0.4 m (k > 2*pi/0.4) with smooth cosine roll-off from 0.58 m to 0.40 m
    k_cut_hi = 2.0 * math.pi / 0.40
    k_cut_lo = 2.0 * math.pi / 0.58
    t_cut = np.clip((k - k_cut_lo) / (k_cut_hi - k_cut_lo), 0.0, 1.0)
    lowpass = 0.5 * (1.0 + np.cos(math.pi * t_cut))
    lowpass = np.where(k < 1e-5, 0.0, lowpass)

    dk = 2.0 * math.pi / PATCH_M
    return np.maximum(0.0, s_k * spread * lowpass) * (dk * dk)


def bake_preset(name, cfg):
    print("Baking JONSWAP ocean preset:", name, flush=True)
    rng = np.random.default_rng(cfg["seed"])
    freqs = np.fft.fftfreq(GRID, d=PATCH_M / GRID) * (2.0 * math.pi)
    kx, kz = np.meshgrid(freqs, freqs, indexing="ij")
    k = np.sqrt(kx * kx + kz * kz)
    k_safe = np.maximum(k, 1e-6)

    spec = jonswap_spectrum(kx, kz, cfg)
    amp = np.sqrt(0.5 * spec) * cfg["slope_gain"]
    xi_r = rng.standard_normal((GRID, GRID))
    xi_i = rng.standard_normal((GRID, GRID))
    h0 = amp * (xi_r + 1j * xi_i)
    h0[0, 0] = 0.0

    # Conjugate mirror h0(-k) for real inverse FFT
    idx_neg = np.arange(GRID)
    idx_neg = (-idx_neg) % GRID
    h0_conj_neg = np.conj(h0[np.ix_(idx_neg, idx_neg)])

    # Snap angular frequency to nearest non-zero multiple of 2*pi/PERIOD_S for exact 8s loop
    omega_0 = 2.0 * math.pi / PERIOD_S
    omega_raw = np.sqrt(GRAVITY * k_safe)
    omega = np.maximum(1.0, np.round(omega_raw / omega_0)) * omega_0
    omega[0, 0] = 0.0

    # Spectral derivative multipliers (ifft2 includes 1/N^2, multiply by N^2 so amplitudes are physical)
    norm_fft = float(GRID * GRID)
    ikx = 1j * kx * norm_fft
    ikz = 1j * kz * norm_fft
    chop = cfg["choppiness"]
    dxx_mul = (kx * kx / k_safe) * chop * norm_fft
    dzz_mul = (kz * kz / k_safe) * chop * norm_fft
    dxz_mul = (kx * kz / k_safe) * chop * norm_fft
    dxx_mul[0, 0] = 0.0
    dzz_mul[0, 0] = 0.0
    dxz_mul[0, 0] = 0.0

    sx_frames = np.empty((FRAMES, GRID, GRID), dtype=np.float32)
    sz_frames = np.empty((FRAMES, GRID, GRID), dtype=np.float32)
    foam_inst = np.empty((FRAMES, GRID, GRID), dtype=np.float32)

    for fi in range(FRAMES):
        t = (fi / float(FRAMES)) * PERIOD_S
        phase = np.exp(1j * omega * t)
        ht = h0 * phase + h0_conj_neg * np.conj(phase)

        sx = np.fft.ifft2(ikx * ht).real.astype(np.float32)
        sz = np.fft.ifft2(ikz * ht).real.astype(np.float32)
        dxx = np.fft.ifft2(dxx_mul * ht).real.astype(np.float32)
        dzz = np.fft.ifft2(dzz_mul * ht).real.astype(np.float32)
        dxz = np.fft.ifft2(dxz_mul * ht).real.astype(np.float32)

        jac = (1.0 + dxx) * (1.0 + dzz) - dxz * dxz
        fold = np.clip((cfg["foam_threshold"] - jac) * cfg["foam_gain"], 0.0, 1.0)
        sx_frames[fi] = sx
        sz_frames[fi] = sz
        foam_inst[fi] = fold

    # Seamless circular temporal decay for persistent foam trails
    decay = cfg["foam_decay"]
    foam_acc = np.zeros((GRID, GRID), dtype=np.float32)
    # Warm up two full cycles so frame 0 equals frame 64
    for _pass in range(2):
        for fi in range(FRAMES):
            foam_acc = np.maximum(foam_inst[fi], foam_acc * decay)
            if _pass == 1:
                foam_inst[fi] = foam_acc

    # Pack into 8x8 atlas (2048x2048 RGBA uint8)
    atlas = np.empty((8 * GRID, 8 * GRID, 4), dtype=np.uint8)
    b_max = SLOPE_SCALE * SLOPE_SCALE
    for fi in range(FRAMES):
        row, col = divmod(fi, 8)
        r_f = np.clip(0.5 + sx_frames[fi] / (2.0 * SLOPE_SCALE), 0.0, 1.0)
        g_f = np.clip(0.5 + sz_frames[fi] / (2.0 * SLOPE_SCALE), 0.0, 1.0)
        r_u8 = np.rint(r_f * 255.0).astype(np.uint8)
        g_u8 = np.rint(g_f * 255.0).astype(np.uint8)
        # Compute B from quantized R,G slopes so mip0 variance is strictly >= 0 without negative bias
        sx_q = (r_u8.astype(np.float32) / 255.0 * 2.0 - 1.0) * SLOPE_SCALE
        sz_q = (g_u8.astype(np.float32) / 255.0 * 2.0 - 1.0) * SLOPE_SCALE
        b_f = np.clip((sx_q * sx_q + sz_q * sz_q) / b_max, 0.0, 1.0)
        b_u8 = np.rint(b_f * 255.0).astype(np.uint8)
        a_u8 = np.rint(np.clip(foam_inst[fi], 0.0, 1.0) * 255.0).astype(np.uint8)
        tile = np.stack([r_u8, g_u8, b_u8, a_u8], axis=-1)
        atlas[row * GRID:(row + 1) * GRID, col * GRID:(col + 1) * GRID] = tile

    filename = "ocean_waves_%s_8x8.png" % name
    out_png = VFX_DIR / filename
    write_png_rgba(out_png, atlas)
    (VFX_DIR / (filename + ".import")).write_text(ARRAY_IMPORT_TEMPLATE.format(filename=filename), encoding="ascii")

    # Render quick visual preview (normal + lit sun specular + foam for 4 frames) in OMEGA_OUT
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    prev = np.zeros((2 * GRID, 4 * GRID, 4), dtype=np.uint8)
    sun = np.array([-0.4, 0.35, -0.85], dtype=np.float32)
    sun /= np.linalg.norm(sun)
    view = np.array([0.0, 0.45, 0.89], dtype=np.float32)
    view /= np.linalg.norm(view)
    half_v = sun + view
    half_v /= np.linalg.norm(half_v)
    for k_i, fi in enumerate((0, 16, 32, 48)):
        sx = sx_frames[fi]
        sz = sz_frames[fi]
        inv_l = 1.0 / np.sqrt(1.0 + sx * sx + sz * sz)
        nx, ny, nz = -sx * inv_l, inv_l, -sz * inv_l
        # Top row: shaded water + specular + foam
        ndh = np.clip(nx * half_v[0] + ny * half_v[1] + nz * half_v[2], 0.0, 1.0)
        spec = np.power(ndh, 96.0) * 1.6
        fres = np.power(1.0 - np.clip(nx * view[0] + ny * view[1] + nz * view[2], 0.0, 1.0), 4.0)
        fm = foam_inst[fi]
        col = np.stack([
            np.clip(0.05 + 0.32 * fres + spec + fm * 0.85, 0.0, 1.0),
            np.clip(0.14 + 0.40 * fres + spec * 0.95 + fm * 0.88, 0.0, 1.0),
            np.clip(0.24 + 0.50 * fres + spec * 0.88 + fm * 0.92, 0.0, 1.0),
            np.ones_like(fm),
        ], axis=-1)
        prev[0:GRID, k_i * GRID:(k_i + 1) * GRID] = np.rint(col * 255.0).astype(np.uint8)
        # Bottom row: packed RGBA channels (R=sx, G=sz, B=var, A=255)
        r0, c0 = divmod(fi, 8)
        raw_t = atlas[r0 * GRID:(r0 + 1) * GRID, c0 * GRID:(c0 + 1) * GRID].copy()
        raw_t[:, :, 3] = 255
        prev[GRID:2 * GRID, k_i * GRID:(k_i + 1) * GRID] = raw_t
    write_png_rgba(OUT_DIR / ("wave_preview_%s.png" % name), prev)

    rms = float(np.sqrt(np.mean(sx_frames * sx_frames + sz_frames * sz_frames)))
    max_s = float(np.max(np.abs(sx_frames)))
    foam_pct = float(np.mean(foam_inst > 0.15) * 100.0)
    mb = out_png.stat().st_size / 1048576.0
    print("  OK %s (%.2f MB) rms_slope=%.3f max_slope=%.3f foam_area=%.1f%%" % (
        filename, mb, rms, max_s, foam_pct), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--presets", default="calm,storm", help="Comma-separated presets: calm,storm")
    args = p.parse_args()
    for name in [x.strip() for x in args.presets.split(",") if x.strip()]:
        if name not in PRESETS:
            raise SystemExit("Unknown preset: " + name)
        bake_preset(name, PRESETS[name])


if __name__ == "__main__":
    main()
