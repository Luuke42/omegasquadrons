#!/usr/bin/env python3
"""Bake Mustafar DEM lava river flow map (RG=flow direction, B=channel speed, A=river mask).

Usage:
    python tools/bake_lava_flow.py

Reads:  assets/terrain/dem/mustafar_dem_h16.png (16-bit height packed in R<<8 | G, h_min=-160, h_max=340)
Writes: assets/terrain/mustafar_lava_flow.png + .import (lossless, mipmapped)
        OMEGA_OUT/mustafar_lava_flow_preview.png (visual sanity check)

Algorithm (Plan G.2):
- Identifies river channel where DEM height <= waterline_y (-135.4 m).
- Computes Euclidean distance from riverbanks -> normalized flow speed (slow banks 0.18, fast center 1.0).
- Extracts smooth canyon-aligned flow vector by combining broad downhill valley gradient with
  tangent flow orthogonal to bank-distance gradient so magma flows smoothly along curves without
  slamming into the canyon walls.
Strictly 7-bit ASCII. Pure Python stdlib + numpy (+ Pillow or ffmpeg for PNG decode).
"""
import os
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import numpy as np

try:
    from PIL import Image as PILImage
except ImportError:
    PILImage = None

ROOT = Path(__file__).resolve().parent.parent
DEM_PATH = ROOT / "assets" / "terrain" / "dem" / "mustafar_dem_h16.png"
OUT_TEX = ROOT / "assets" / "terrain" / "mustafar_lava_flow.png"
OUT_DIR = Path(os.environ.get("OMEGA_OUT", os.environ.get("OMEGA_SCRATCH", os.environ.get("TEMP", "/tmp"))))

H_MIN = -160.0
H_MAX = 340.0
WATERLINE_Y = -135.4

IMPORT_TEMPLATE = """[remap]

importer="texture"
type="CompressedTexture2D"
metadata={
"vram_texture": true
}

[deps]

source_file="res://assets/terrain/mustafar_lava_flow.png"

[params]

compress/mode=0
compress/high_quality=true
compress/high_quality_mode=0
compress/lossy_quality=0.7
compress/uastc_level=0
compress/rdo_quality_loss=0.0
compress/hdr_compression=1
compress/normal_map=0
compress/channel_pack=0
mipmaps/generate=true
mipmaps/limit=-1
mipmaps/preserve_alpha_test_coverage=false
mipmaps/alpha_test_threshold=0.5
roughness/mode=0
roughness/src_normal=""
process/channel_remap/red=0
process/channel_remap/green=1
process/channel_remap/blue=2
process/channel_remap/alpha=3
process/fix_alpha_border=false
process/premult_alpha=false
process/normal_map_invert_y=false
process/hdr_as_srgb=false
process/hdr_clamp_exposure=false
process/size_limit=0
detect_3d/compress_to=1
"""


def fail(msg):
    print("ERROR [bake_lava_flow]: " + msg, file=sys.stderr, flush=True)
    raise SystemExit(1)


def find_ffmpeg():
    cand = os.environ.get("FFMPEG", "")
    if cand and Path(cand).is_file():
        return cand
    return shutil.which("ffmpeg") or str(Path.home() / "Tools" / "ffmpeg" / "bin" / "ffmpeg.exe")


def load_rgba_png(path):
    if not path.is_file():
        fail("DEM file not found: " + str(path))
    if PILImage is not None:
        with PILImage.open(path) as im:
            return np.asarray(im.convert("RGBA"), dtype=np.uint8)
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        fail("Not a valid PNG: " + path.name)
    w, h = struct.unpack(">II", data[16:24])
    res = subprocess.run([find_ffmpeg(), "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "rgba", "-"], capture_output=True)
    if res.returncode != 0 or len(res.stdout) != w * h * 4:
        fail("ffmpeg failed to decode %s: %s" % (path.name, res.stderr.decode("utf-8", "replace").strip()))
    return np.frombuffer(res.stdout, dtype=np.uint8).reshape((h, w, 4)).copy()


def write_png_rgba(path, arr):
    path.parent.mkdir(parents=True, exist_ok=True)
    h, w, c = arr.shape
    assert c == 4 and arr.dtype == np.uint8

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = np.concatenate([np.zeros((h, 1), dtype=np.uint8), arr.reshape(h, w * 4)], axis=1).tobytes()
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, level=6)) + chunk(b"IEND", b"")
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(png)
    os.replace(str(tmp), str(path))


def gaussian_fft(img, sigma):
    h, w = img.shape
    u = np.fft.rfftfreq(w)[None, :]
    v = np.fft.fftfreq(h)[:, None]
    g = np.exp(-2.0 * (np.pi ** 2) * (sigma ** 2) * (u * u + v * v))
    return np.fft.irfft2(np.fft.rfft2(img) * g, s=(h, w)).astype(np.float32)


def chamfer_distance(mask_inside):
    """Fast 2-pass Chamfer distance (in texels) from outside (False) into inside (True)."""
    h, w = mask_inside.shape
    big = float(h + w)
    dist = np.where(mask_inside, big, 0.0).astype(np.float32)
    diag = 1.41421356
    for y in range(h):
        for x in range(w):
            d = dist[y, x]
            if d <= 0.0:
                continue
            if x > 0:
                d = min(d, dist[y, x - 1] + 1.0)
            if y > 0:
                d = min(d, dist[y - 1, x] + 1.0)
                if x > 0:
                    d = min(d, dist[y - 1, x - 1] + diag)
                if x + 1 < w:
                    d = min(d, dist[y - 1, x + 1] + diag)
            dist[y, x] = d
    for y in range(h - 1, -1, -1):
        for x in range(w - 1, -1, -1):
            d = dist[y, x]
            if d <= 0.0:
                continue
            if x + 1 < w:
                d = min(d, dist[y, x + 1] + 1.0)
            if y + 1 < h:
                d = min(d, dist[y + 1, x] + 1.0)
                if x > 0:
                    d = min(d, dist[y + 1, x - 1] + diag)
                if x + 1 < w:
                    d = min(d, dist[y + 1, x + 1] + diag)
            dist[y, x] = d
    return dist


def main():
    rgba = load_rgba_png(DEM_PATH)
    h, w, _ = rgba.shape
    h16 = (rgba[:, :, 0].astype(np.float32) * 256.0 + rgba[:, :, 1].astype(np.float32)) / 65535.0
    world_y = H_MIN + (H_MAX - H_MIN) * h16

    river_raw = world_y <= (WATERLINE_Y + 0.8)
    coverage = float(river_raw.mean())
    if coverage < 0.002:
        fail("Lava river mask is nearly empty (%.4f%%) - check WATERLINE_Y / DEM encoding" % (coverage * 100.0))

    # Distance from banks -> channel speed (0.18 at banks, 1.0 in deep river center)
    dist_bank = chamfer_distance(river_raw)
    max_half_w = max(4.0, float(np.percentile(dist_bank[river_raw], 92)))
    speed = np.clip(0.18 + 0.82 * np.power(np.clip(dist_bank / max_half_w, 0.0, 1.0), 0.72), 0.18, 1.0)

    # Broad downhill valley direction + dominant south-southwest caldera flow bias
    h_smooth = gaussian_fft(world_y, sigma=18.0)
    gy_h, gx_h = np.gradient(h_smooth)
    # Downhill is (-gx, -gy)
    down_x = -gx_h
    down_z = -gy_h
    # Blend gentle coherent caldera current (+0.18, +0.98) so flat pools still flow smoothly downstream
    down_x = down_x * 0.45 + 0.18
    down_z = down_z * 0.45 + 0.98

    # Project flow parallel to riverbanks using bank-distance gradient (keeps magma hugging canyon bends!)
    d_smooth = gaussian_fft(dist_bank, sigma=3.5)
    bdz, bdx = np.gradient(d_smooth)
    blen = np.sqrt(bdx * bdx + bdz * bdz + 1e-6)
    bnx, bnz = bdx / blen, bdz / blen
    # Two candidate tangents along bank contour: (-bnz, bnx) and (bnz, -bnx); pick the one aligned with downhill!
    tx, tz = -bnz, bnx
    dot_d = tx * down_x + tz * down_z
    sign = np.where(dot_d >= 0.0, 1.0, -1.0)
    tx *= sign
    tz *= sign

    # Strong tangent steering near banks, smoother downhill blend in wide river centers
    bank_w = np.clip(blen * 1.4, 0.0, 1.0) * (1.0 - np.clip(dist_bank / (max_half_w * 0.9), 0.0, 0.65))
    fx = down_x * (1.0 - bank_w) + tx * bank_w
    fz = down_z * (1.0 - bank_w) + tz * bank_w

    # Smooth the vector field across river + pad smoothly into shoreline
    fx = gaussian_fft(fx, sigma=4.0)
    fz = gaussian_fft(fz, sigma=4.0)
    flen = np.sqrt(fx * fx + fz * fz + 1e-6)
    fx /= flen
    fz /= flen

    river_mask = np.clip(gaussian_fft(river_raw.astype(np.float32), sigma=1.2), 0.0, 1.0)

    out_rgba = np.stack([
        np.rint(np.clip(fx * 0.5 + 0.5, 0.0, 1.0) * 255.0).astype(np.uint8),
        np.rint(np.clip(fz * 0.5 + 0.5, 0.0, 1.0) * 255.0).astype(np.uint8),
        np.rint(np.clip(speed, 0.0, 1.0) * 255.0).astype(np.uint8),
        np.rint(np.clip(river_mask, 0.0, 1.0) * 255.0).astype(np.uint8),
    ], axis=-1)

    write_png_rgba(OUT_TEX, out_rgba)
    (OUT_TEX.parent / (OUT_TEX.name + ".import")).write_text(IMPORT_TEMPLATE, encoding="ascii")

    # Visual sanity preview (flow hue inside river, dark grey outside)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    prev = np.zeros((h, w, 4), dtype=np.uint8)
    prev[:, :, 0] = np.where(river_raw, out_rgba[:, :, 0], 24)
    prev[:, :, 1] = np.where(river_raw, out_rgba[:, :, 1], 24)
    prev[:, :, 2] = np.where(river_raw, out_rgba[:, :, 2], 28)
    prev[:, :, 3] = 255
    write_png_rgba(OUT_DIR / "mustafar_lava_flow_preview.png", prev)

    print("OK baked %s (%dx%d, river=%.1f%%, max_half_w=%.1f px)" % (
        OUT_TEX.name, w, h, coverage * 100.0, max_half_w), flush=True)


if __name__ == "__main__":
    main()
