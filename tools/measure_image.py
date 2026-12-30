#!/usr/bin/env python3
"""Measure sRGB hex colors, brightness percentiles and horizon match of benchmark screenshots.

Usage:
    python tools/measure_image.py <image_or_folder> [--horizon 0.52]

Outputs per image:
    - Overall luminance percentiles (p5, p25, p50, p75, p95)
    - Horizontal band stats (sky top, sky just above horizon, ground just below horizon, midground, foreground)
    - Exact sRGB hex colors + percentage brightness (Rec.709 sRGB luma * 100) for Tatooine / desert checks

Writes summary to OMEGA_OUT/image_metrics.txt when OMEGA_OUT is set.
Strictly 7-bit ASCII.
"""
import argparse
import os
import shutil
import struct
import subprocess
from pathlib import Path

import numpy as np

try:
    from PIL import Image as PILImage
except ImportError:
    PILImage = None


def find_ffmpeg():
    cand = os.environ.get("FFMPEG", "")
    if cand and Path(cand).is_file():
        return cand
    found = shutil.which("ffmpeg")
    if found:
        return found
    fallback = Path.home() / "Tools" / "ffmpeg" / "bin" / "ffmpeg.exe"
    return str(fallback) if fallback.is_file() else "ffmpeg"


FFMPEG = find_ffmpeg()


def probe_size(path):
    data = path.read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        return struct.unpack(">II", data[16:24])
    if data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            while i < len(data) and data[i] == 0xFF:
                i += 1
            if i >= len(data):
                break
            m = data[i]
            i += 1
            if m in (0xD8, 0xD9, 0x01) or (0xD0 <= m <= 0xD7):
                continue
            seg = struct.unpack(">H", data[i:i + 2])[0]
            if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB):
                h, w = struct.unpack(">HH", data[i + 3:i + 7])
                return w, h
            i += seg
    raise RuntimeError("Cannot probe size: " + str(path))


def load_rgb(path):
    if PILImage is not None:
        with PILImage.open(path) as im:
            return np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0
    w, h = probe_size(path)
    raw = subprocess.run([FFMPEG, "-v", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.uint8).reshape((h, w, 3)).astype(np.float32) / 255.0


def fmt_box(rgb, y0, y1, x0, x1):
    h, w, _ = rgb.shape
    sub = rgb[int(h * y0):max(int(h * y0) + 1, int(h * y1)), int(w * x0):max(int(w * x0) + 1, int(w * x1))]
    mean = sub.mean(axis=(0, 1))
    luma = sub[:, :, 0] * 0.2126 + sub[:, :, 1] * 0.7152 + sub[:, :, 2] * 0.0722
    hx = "#%02x%02x%02x" % tuple(int(round(np.clip(c, 0.0, 1.0) * 255)) for c in mean)
    return "%s luma=%.1f%% (p10=%.1f%% p50=%.1f%% p90=%.1f%%)" % (
        hx, float(luma.mean() * 100.0), float(np.percentile(luma, 10) * 100.0),
        float(np.percentile(luma, 50) * 100.0), float(np.percentile(luma, 90) * 100.0))


def measure(path, hor=0.52):
    rgb = load_rgb(path)
    luma = rgb[:, :, 0] * 0.2126 + rgb[:, :, 1] * 0.7152 + rgb[:, :, 2] * 0.0722
    lines = ["=== %s ===" % path.name]
    lines.append("  overall: p5=%.1f%% p25=%.1f%% p50=%.1f%% p75=%.1f%% p95=%.1f%% black(<3%%)=%.2f%% white(>97%%)=%.2f%%" % (
        np.percentile(luma, 5) * 100, np.percentile(luma, 25) * 100, np.percentile(luma, 50) * 100,
        np.percentile(luma, 75) * 100, np.percentile(luma, 95) * 100,
        float((luma < 0.03).mean() * 100), float((luma > 0.97).mean() * 100)))
    lines.append("  sky_top (0.05..0.28):      %s" % fmt_box(rgb, 0.05, 0.28, 0.15, 0.85))
    lines.append("  sky_hor_L (%.2f..%.2f):    %s" % (hor - 0.08, hor - 0.01, fmt_box(rgb, hor - 0.08, hor - 0.01, 0.05, 0.35)))
    lines.append("  sky_hor_R (%.2f..%.2f):    %s" % (hor - 0.08, hor - 0.01, fmt_box(rgb, hor - 0.08, hor - 0.01, 0.65, 0.95)))
    lines.append("  far_gnd   (%.2f..%.2f):    %s" % (hor + 0.01, hor + 0.07, fmt_box(rgb, hor + 0.01, hor + 0.07, 0.10, 0.90)))
    lines.append("  mid_gnd   (0.60..0.74):    %s" % fmt_box(rgb, 0.60, 0.74, 0.10, 0.90))
    lines.append("  fg_gnd    (0.78..0.95):    %s" % fmt_box(rgb, 0.78, 0.95, 0.05, 0.32))
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("target", help="Image file or folder of jpg/png files")
    p.add_argument("--horizon", type=float, default=0.52)
    args = p.parse_args()

    t = Path(args.target)
    files = sorted([f for f in t.iterdir() if f.suffix.lower() in (".jpg", ".jpeg", ".png")]) if t.is_dir() else [t]
    report = "\n".join(measure(f, args.horizon) for f in files)
    print(report, flush=True)
    out = os.environ.get("OMEGA_OUT", "")
    if out:
        out_p = Path(out)
        out_p.mkdir(parents=True, exist_ok=True)
        (out_p / "image_metrics.txt").write_text(report + "\n", encoding="ascii")


if __name__ == "__main__":
    main()
