#!/usr/bin/env python3
"""Download and pack CC0 PBR terrain scans from Poly Haven and ambientCG, plus blend noise LUT.

Usage:
    python tools/fetch_scans.py --thumbs all
    python tools/fetch_scans.py --assets gravelly_sand,rock_face_03,dirt_aerial_03 --ambientcg Lava004
    python tools/fetch_scans.py --make-blend-noise

Outputs per scan in assets/terrain/:
    scan_<name>_alb.jpg   2K diffuse albedo (sRGB)
    scan_<name>_n.jpg     2K OpenGL normal map (nor_gl)
    scan_<name>_r.jpg     2K packed PBR map: R=roughness, G=AO, B=height/displacement
    + Godot .import sidecars (without uid/path/dest_files)

Also generates assets/terrain/scan_blend_noise.png (256x256 tileable 3-octave noise LUT).
Saves incremental progress in OMEGA_OUT/scan_means.json and caches raw files in OMEGA_SCRATCH.
Strictly 7-bit ASCII.
"""
import argparse
import hashlib
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
import zlib
from pathlib import Path

import numpy as np

try:
    from PIL import Image as PILImage
except ImportError:
    PILImage = None

ROOT = Path(__file__).resolve().parent.parent
TERRAIN_DIR = ROOT / "assets" / "terrain"
SCRATCH = Path(os.environ.get("OMEGA_SCRATCH", os.environ.get("TEMP", "/tmp"))) / "scan_cache"
OUT_DIR = Path(os.environ.get("OMEGA_OUT", str(SCRATCH / "out")))
USER_AGENT = "texture-fetch/1.0"
MIN_FREE_BYTES = 1 * 1024 * 1024 * 1024

# Verified CC0 Poly Haven scans and real-world patch sizes (meters)
CATALOG = {
    "gravelly_sand": 2.5,
    "sandy_gravel_02": 2.5,
    "rock_face_03": 2.7,
    "rock_06": 1.5,
    "dirt_aerial_03": 25.0,
    "aerial_sand": 15.0,
    "sand_03": 2.0,
    "dense_sand": 1.8,
    "sandstone_cracks": 2.0,
    "aerial_beach_01": 30.0,
    "dry_ground_rocks": 4.0,
    "rock_boulder_cracked": 1.4,
    "tiger_rock": 2.5,
    "aerial_ground_rock": 20.0,
    "snow_02": 2.0,
    "dark_rock": 2.4,
    "dry_riverbed_rock": 2.0,
    "aerial_rocks_02": 50.0,
    "seaside_rock": 2.0,
    "aerial_rocks_04": 80.0,
    "coast_sand_01": 15.0,
    "damp_beach_sand": 2.0,
    "coast_land_rocks_01": 2.0,
    "aerial_beach_02": 20.0,
}

IMPORT_TEMPLATE = """[remap]

importer="texture"
type="CompressedTexture2D"
metadata={{
"imported_formats": ["s3tc_bptc", "etc2_astc"],
"vram_texture": true
}}

[deps]

source_file="res://assets/terrain/{filename}"

[params]

compress/mode={compress_mode}
compress/high_quality=true
compress/high_quality_mode=0
compress/lossy_quality=0.7
compress/uastc_level=0
compress/rdo_quality_loss=0.0
compress/hdr_compression=1
compress/normal_map={normal_map}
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
process/fix_alpha_border=true
process/premult_alpha=false
process/normal_map_invert_y=false
process/hdr_as_srgb=false
process/hdr_clamp_exposure=false
process/size_limit=0
detect_3d/compress_to=1
"""


def fail(msg):
    print("ERROR [fetch_scans]: " + msg, file=sys.stderr, flush=True)
    raise SystemExit(1)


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


def http_get(url, retries=3):
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=90) as resp:
                return resp.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_err = exc
            print("  WARN HTTP attempt %d/%d failed for %s: %s" % (attempt, retries, url, exc), flush=True)
            if attempt < retries:
                time.sleep(2.5 * attempt)
    fail("HTTP request failed after %d tries for %s: %s" % (retries, url, last_err))


def http_json(url):
    raw = http_get(url)
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception as exc:
        fail("Invalid JSON from %s: %s" % (url, exc))


def md5_file(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download_cached(url, dest, expected_md5="", retries=3):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.is_file() and dest.stat().st_size > 0 and (not expected_md5 or md5_file(dest) == expected_md5):
        return dest
    last_err = None
    for attempt in range(1, retries + 1):
        tmp = dest.with_suffix(dest.suffix + ".part")
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=180) as resp, open(tmp, "wb") as f:
                shutil.copyfileobj(resp, f, 1 << 20)
            if tmp.stat().st_size == 0:
                raise RuntimeError("empty response body")
            if expected_md5:
                got = md5_file(tmp)
                if got != expected_md5:
                    raise RuntimeError("MD5 mismatch: got %s expected %s" % (got, expected_md5))
            os.replace(str(tmp), str(dest))
            return dest
        except Exception as exc:
            tmp.unlink(missing_ok=True)
            last_err = exc
            print("  WARN download attempt %d/%d failed for %s: %s" % (attempt, retries, dest.name, exc), flush=True)
            if attempt < retries:
                time.sleep(3.0 * attempt)
    fail("Download failed after %d tries for %s (%s): %s" % (retries, dest.name, url, last_err))


def probe_image_size(path):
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
            marker = data[i]
            i += 1
            if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                continue
            if i + 2 > len(data):
                break
            seg_len = struct.unpack(">H", data[i:i + 2])[0]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB):
                h, w = struct.unpack(">HH", data[i + 3:i + 7])
                return w, h
            i += seg_len
    fail("Cannot probe image dimensions for %s (corrupt or unsupported format)" % path.name)


def load_rgb(path, target_size=None):
    if PILImage is not None:
        with PILImage.open(path) as im:
            im = im.convert("RGB")
            if target_size is not None and im.size != target_size:
                im = im.resize(target_size, getattr(PILImage, "Resampling", PILImage).LANCZOS)
            return np.asarray(im, dtype=np.uint8)
    w, h = target_size if target_size is not None else probe_image_size(path)
    cmd = [FFMPEG, "-v", "error", "-i", str(path)]
    if target_size is not None:
        cmd += ["-vf", "scale=%d:%d:flags=lanczos" % (w, h)]
    cmd += ["-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    res = subprocess.run(cmd, capture_output=True)
    if res.returncode != 0:
        fail("ffmpeg decode failed for %s: %s" % (path.name, res.stderr.decode("utf-8", "replace").strip()))
    if len(res.stdout) != w * h * 3:
        fail("ffmpeg decoded %d bytes for %s, expected %d (%dx%dx3)" % (len(res.stdout), path.name, w * h * 3, w, h))
    return np.frombuffer(res.stdout, dtype=np.uint8).reshape((h, w, 3)).copy()


def save_jpg(arr, path, quality=92):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    if PILImage is not None:
        PILImage.fromarray(arr, mode="RGB").save(tmp, format="JPEG", quality=quality, subsampling=0)
        os.replace(str(tmp), str(path))
        return
    h, w, _ = arr.shape
    qv = max(2, min(12, int(round((100 - quality) / 3.5)) + 1))
    cmd = [FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (w, h),
           "-i", "-", "-q:v", str(qv), "-f", "image2", str(tmp)]
    res = subprocess.run(cmd, input=arr.tobytes(), capture_output=True)
    if res.returncode != 0 or not tmp.is_file() or tmp.stat().st_size == 0:
        tmp.unlink(missing_ok=True)
        fail("ffmpeg JPEG encode failed for %s: %s" % (path.name, res.stderr.decode("utf-8", "replace").strip()))
    os.replace(str(tmp), str(path))


def save_png_rgb(arr, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    h, w, c = arr.shape
    assert c == 3 and arr.dtype == np.uint8

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = np.concatenate([np.zeros((h, 1), dtype=np.uint8), arr.reshape(h, w * 3)], axis=1).tobytes()
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, level=6)) + chunk(b"IEND", b"")
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(png)
    os.replace(str(tmp), str(path))


def write_import(filename, is_normal=False, lossless=False):
    imp_path = TERRAIN_DIR / (filename + ".import")
    imp_path.write_text(
        IMPORT_TEMPLATE.format(
            filename=filename,
            normal_map=1 if is_normal else 0,
            compress_mode=0 if lossless else 2,
        ),
        encoding="ascii",
    )


def mean_srgb_and_linear(arr):
    s = arr.astype(np.float64) / 255.0
    mean_s = s.mean(axis=(0, 1))
    lin = np.where(s <= 0.04045, s / 12.92, np.power((s + 0.055) / 1.055, 2.4))
    mean_l = lin.mean(axis=(0, 1))
    mean_ls = np.where(mean_l <= 0.0031308, mean_l * 12.92, 1.055 * np.power(np.clip(mean_l, 0.0, 1.0), 1.0 / 2.4) - 0.055)
    return tuple(float(x) for x in mean_s), tuple(float(x) for x in mean_ls)


def make_blend_noise_lut():
    """Generate 256x256 seamless 3-octave tileable smooth noise LUT (R=1x, G=2.7x, B=6.5x)."""
    n = 256
    fx = np.fft.fftfreq(n)[:, None] * n
    fy = np.fft.rfftfreq(n)[None, :] * n
    r = np.sqrt(fx * fx + fy * fy)

    def make_band(seed, k_peak, k_sigma):
        rng = np.random.default_rng(seed)
        w = rng.standard_normal((n, n)).astype(np.float32)
        fk = np.fft.rfft2(w)
        filt = np.exp(-((r - k_peak) ** 2) / (2.0 * k_sigma * k_sigma))
        filt[0, 0] = 0.0
        img = np.fft.irfft2(fk * filt, s=(n, n)).astype(np.float32)
        lo, hi = np.percentile(img, 1.5), np.percentile(img, 98.5)
        img = np.clip((img - lo) / max(float(hi - lo), 1e-5), 0.0, 1.0)
        return np.rint(img * 255.0).astype(np.uint8)

    ch_r = make_band(4201, 2.2, 1.1)
    ch_g = make_band(4217, 6.0, 2.4)
    ch_b = make_band(4231, 14.0, 5.0)
    rgb = np.stack([ch_r, ch_g, ch_b], axis=-1)

    fname = "scan_blend_noise.png"
    save_png_rgb(rgb, TERRAIN_DIR / fname)
    write_import(fname, is_normal=False, lossless=True)
    print("  OK %s (256x256 tileable 3-octave anti-tiling LUT)" % fname, flush=True)


def pick_polyhaven_entry(files_json, keys, res="2k", fmts=("jpg", "png")):
    for k in keys:
        block = files_json.get(k)
        if not isinstance(block, dict):
            continue
        rblock = block.get(res) or block.get("1k") or block.get("4k")
        if not isinstance(rblock, dict):
            continue
        for fmt in fmts:
            entry = rblock.get(fmt)
            if isinstance(entry, dict) and entry.get("url"):
                return k, fmt, entry["url"], entry.get("md5", "")
    return None


def load_saved_means():
    mp = OUT_DIR / "scan_means.json"
    if mp.is_file():
        try:
            items = json.loads(mp.read_text(encoding="ascii"))
            return {r["name"]: r for r in items if isinstance(r, dict) and "name" in r}
        except Exception:
            return {}
    return {}


def save_means(by_name):
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ordered = [by_name[k] for k in sorted(by_name.keys())]
    tmp = OUT_DIR / "scan_means.json.part"
    tmp.write_text(json.dumps(ordered, indent=2) + "\n", encoding="ascii")
    os.replace(str(tmp), str(OUT_DIR / "scan_means.json"))


def fetch_polyhaven(name, res="2k", force=False):
    alb_name = "scan_%s_alb.jpg" % name
    nrm_name = "scan_%s_n.jpg" % name
    rgh_name = "scan_%s_r.jpg" % name
    all_exist = all((TERRAIN_DIR / fn).is_file() and (TERRAIN_DIR / (fn + ".import")).is_file() for fn in (alb_name, nrm_name, rgh_name))
    if all_exist and not force:
        alb_arr = load_rgb(TERRAIN_DIR / alb_name)
        h, w, _ = alb_arr.shape
        ms, mls = mean_srgb_and_linear(alb_arr)
        print("  SKIP (cached) %s (%dx%d) mean_srgb=Color(%.4f, %.4f, %.4f)" % (name, w, h, ms[0], ms[1], ms[2]), flush=True)
        return {
            "name": name,
            "source": "https://polyhaven.com/a/" + name,
            "license": "CC0",
            "patch_m": CATALOG.get(name, 2.0),
            "size": [w, h],
            "mean_srgb": [round(x, 4) for x in ms],
            "mean_lin_srgb": [round(x, 4) for x in mls],
        }

    print("Fetching Poly Haven scan:", name, flush=True)
    meta = http_json("https://api.polyhaven.com/files/" + name)
    cache_dir = SCRATCH / "polyhaven" / name

    diff_info = pick_polyhaven_entry(meta, ("Diffuse", "diff", "Albedo"), res, ("jpg", "png"))
    norm_info = pick_polyhaven_entry(meta, ("nor_gl", "Normal"), res, ("jpg", "png"))
    arm_info = pick_polyhaven_entry(meta, ("arm",), res, ("jpg", "png"))
    rough_info = pick_polyhaven_entry(meta, ("Rough", "rough"), res, ("jpg", "png")) if not arm_info else None
    ao_info = pick_polyhaven_entry(meta, ("AO", "ao"), res, ("jpg", "png")) if not arm_info else None
    disp_info = pick_polyhaven_entry(meta, ("Displacement", "disp"), res, ("png", "jpg"))

    if not diff_info or not norm_info:
        fail("Missing Diffuse or nor_gl in Poly Haven metadata for '%s' (keys: %s)" % (name, sorted(meta.keys())))

    diff_p = download_cached(diff_info[2], cache_dir / ("diffuse." + diff_info[1]), diff_info[3])
    norm_p = download_cached(norm_info[2], cache_dir / ("nor_gl." + norm_info[1]), norm_info[3])

    alb_arr = load_rgb(diff_p)
    h, w, _ = alb_arr.shape
    if w < 512 or h < 512:
        fail("Unexpectedly small texture for '%s': %dx%d" % (name, w, h))
    nrm_arr = load_rgb(norm_p, (w, h))

    # Pack R=roughness, G=AO, B=displacement/height
    r_ch = np.full((h, w), 204, dtype=np.uint8)
    g_ch = np.full((h, w), 255, dtype=np.uint8)
    b_ch = np.full((h, w), 128, dtype=np.uint8)

    if arm_info:
        arm_p = download_cached(arm_info[2], cache_dir / ("arm." + arm_info[1]), arm_info[3])
        arm_arr = load_rgb(arm_p, (w, h))
        g_ch = arm_arr[:, :, 0]  # Poly Haven ARM R = AO
        r_ch = arm_arr[:, :, 1]  # Poly Haven ARM G = Roughness
    else:
        if rough_info:
            rp = download_cached(rough_info[2], cache_dir / ("rough." + rough_info[1]), rough_info[3])
            r_ch = load_rgb(rp, (w, h))[:, :, 0]
        if ao_info:
            ap = download_cached(ao_info[2], cache_dir / ("ao." + ao_info[1]), ao_info[3])
            g_ch = load_rgb(ap, (w, h))[:, :, 0]

    if disp_info:
        dp = download_cached(disp_info[2], cache_dir / ("disp." + disp_info[1]), disp_info[3])
        b_ch = load_rgb(dp, (w, h))[:, :, 0]

    rgh_arr = np.stack([r_ch, g_ch, b_ch], axis=-1)

    TERRAIN_DIR.mkdir(parents=True, exist_ok=True)
    save_jpg(alb_arr, TERRAIN_DIR / alb_name, quality=90)
    save_jpg(nrm_arr, TERRAIN_DIR / nrm_name, quality=94)
    save_jpg(rgh_arr, TERRAIN_DIR / rgh_name, quality=90)

    write_import(alb_name, is_normal=False)
    write_import(nrm_name, is_normal=True)
    write_import(rgh_name, is_normal=False)

    ms, mls = mean_srgb_and_linear(alb_arr)
    print("  OK %s (%dx%d) mean_srgb=Color(%.4f, %.4f, %.4f) mean_lin_srgb=Color(%.4f, %.4f, %.4f) patch=%.1fm" % (
        name, w, h, ms[0], ms[1], ms[2], mls[0], mls[1], mls[2], CATALOG.get(name, 2.0)), flush=True)
    return {
        "name": name,
        "source": "https://polyhaven.com/a/" + name,
        "license": "CC0",
        "patch_m": CATALOG.get(name, 2.0),
        "size": [w, h],
        "mean_srgb": [round(x, 4) for x in ms],
        "mean_lin_srgb": [round(x, 4) for x in mls],
        "has_disp": bool(disp_info),
    }


def fetch_ambientcg(asset_id, res="2K-JPG", force=False):
    slug = asset_id.lower()
    alb_name = "scan_%s_alb.jpg" % slug
    nrm_name = "scan_%s_n.jpg" % slug
    rgh_name = "scan_%s_r.jpg" % slug
    if not force and all((TERRAIN_DIR / fn).is_file() and (TERRAIN_DIR / (fn + ".import")).is_file() for fn in (alb_name, nrm_name, rgh_name)):
        alb_arr = load_rgb(TERRAIN_DIR / alb_name)
        h, w, _ = alb_arr.shape
        ms, mls = mean_srgb_and_linear(alb_arr)
        print("  SKIP (cached) %s (%dx%d)" % (asset_id, w, h), flush=True)
        return {
            "name": asset_id,
            "source": "https://ambientcg.com/view?id=" + asset_id,
            "license": "CC0",
            "size": [w, h],
            "mean_srgb": [round(x, 4) for x in ms],
            "mean_lin_srgb": [round(x, 4) for x in mls],
        }

    print("Fetching ambientCG scan:", asset_id, flush=True)
    url = "https://ambientcg.com/api/v2/full_json?id=%s&include=downloadData" % asset_id
    data = http_json(url)
    assets = data.get("foundAssets") or []
    if not assets:
        fail("ambientCG asset not found: " + asset_id)
    dl_list = assets[0].get("downloadFolders", {}).get("default", {}).get("downloadFiletypeCategories", {}).get("zip", {}).get("downloads", [])
    if not dl_list:
        fail("No zip downloads listed by ambientCG for: " + asset_id)
    pick = next((d for d in dl_list if d.get("attribute") == res), None)
    if not pick:
        pick = next((d for d in dl_list if "2K" in str(d.get("attribute", ""))), dl_list[0])
    cache_dir = SCRATCH / "ambientcg" / asset_id
    zip_path = download_cached(pick["fullDownloadPath"], cache_dir / (asset_id + "_" + res + ".zip"))

    extract_dir = cache_dir / "extracted"
    extract_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(extract_dir)

    def find_map(tag):
        for p in sorted(extract_dir.iterdir()):
            if p.suffix.lower() in (".jpg", ".png") and ("_" + tag + ".") in p.name:
                return p
        return None

    col_p = find_map("Color")
    nrm_p = find_map("NormalGL")
    rgh_p = find_map("Roughness")
    ao_p = find_map("AmbientOcclusion")
    dsp_p = find_map("Displacement")
    emi_p = find_map("Emission")
    if not col_p or not nrm_p:
        fail("Missing Color or NormalGL in ambientCG archive for %s" % asset_id)

    alb_arr = load_rgb(col_p)
    h, w, _ = alb_arr.shape
    nrm_arr = load_rgb(nrm_p, (w, h))
    r_ch = load_rgb(rgh_p, (w, h))[:, :, 0] if rgh_p else np.full((h, w), 204, dtype=np.uint8)
    g_ch = load_rgb(ao_p, (w, h))[:, :, 0] if ao_p else np.full((h, w), 255, dtype=np.uint8)
    b_ch = load_rgb(dsp_p, (w, h))[:, :, 0] if dsp_p else np.full((h, w), 128, dtype=np.uint8)
    rgh_arr = np.stack([r_ch, g_ch, b_ch], axis=-1)

    TERRAIN_DIR.mkdir(parents=True, exist_ok=True)
    save_jpg(alb_arr, TERRAIN_DIR / alb_name, quality=90)
    save_jpg(nrm_arr, TERRAIN_DIR / nrm_name, quality=94)
    save_jpg(rgh_arr, TERRAIN_DIR / rgh_name, quality=90)
    write_import(alb_name, is_normal=False)
    write_import(nrm_name, is_normal=True)
    write_import(rgh_name, is_normal=False)
    if emi_p:
        emi_arr = load_rgb(emi_p, (w, h))
        emi_name = "scan_%s_emi.jpg" % slug
        save_jpg(emi_arr, TERRAIN_DIR / emi_name, quality=90)
        write_import(emi_name, is_normal=False)

    ms, mls = mean_srgb_and_linear(alb_arr)
    print("  OK %s (%dx%d) mean_srgb=Color(%.4f, %.4f, %.4f) emi=%s" % (asset_id, w, h, ms[0], ms[1], ms[2], bool(emi_p)), flush=True)
    return {
        "name": asset_id,
        "source": "https://ambientcg.com/view?id=" + asset_id,
        "license": "CC0",
        "size": [w, h],
        "mean_srgb": [round(x, 4) for x in ms],
        "mean_lin_srgb": [round(x, 4) for x in mls],
        "has_emission": bool(emi_p),
    }


def fetch_thumbs(names):
    print("Fetching Poly Haven texture index for thumbnails...", flush=True)
    index = http_json("https://api.polyhaven.com/assets?t=textures")
    tdir = SCRATCH / "thumbs"
    tiles = []
    for name in names:
        info = index.get(name)
        if not info or not info.get("thumbnail_url"):
            print("  WARN no thumbnail for", name, flush=True)
            continue
        p = download_cached(info["thumbnail_url"], tdir / (name + ".png"))
        tiles.append((name, load_rgb(p, (320, 320))))
    if not tiles:
        return
    cols = min(4, len(tiles))
    rows = (len(tiles) + cols - 1) // cols
    sheet = np.full((rows * 320, cols * 320, 3), 24, dtype=np.uint8)
    for idx, (_name, img) in enumerate(tiles):
        r, c = divmod(idx, cols)
        sheet[r * 320:(r + 1) * 320, c * 320:(c + 1) * 320] = img
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_p = OUT_DIR / "polyhaven_thumbs.jpg"
    save_jpg(sheet, out_p, quality=90)
    (OUT_DIR / "polyhaven_thumbs_order.txt").write_text("\n".join(n for n, _ in tiles) + "\n", encoding="ascii")
    print("Saved thumbnail contact sheet (%d tiles, %dx%d): %s" % (len(tiles), cols, rows, out_p.name), flush=True)


def make_preview_sheet(names):
    tiles = []
    for name in names:
        p = TERRAIN_DIR / ("scan_%s_alb.jpg" % name.lower())
        if p.is_file():
            tiles.append((name, load_rgb(p, (256, 256))))
    if not tiles:
        return
    cols = min(4, len(tiles))
    rows = (len(tiles) + cols - 1) // cols
    sheet = np.full((rows * 256, cols * 256, 3), 20, dtype=np.uint8)
    for idx, (_n, img) in enumerate(tiles):
        r, c = divmod(idx, cols)
        sheet[r * 256:(r + 1) * 256, c * 256:(c + 1) * 256] = img
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    save_jpg(sheet, OUT_DIR / "scans_albedo_sheet.jpg", quality=90)
    (OUT_DIR / "scans_albedo_order.txt").write_text("\n".join(n for n, _ in tiles) + "\n", encoding="ascii")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--assets", default="", help="Comma-separated Poly Haven texture IDs")
    p.add_argument("--all", action="store_true", help="Fetch full planned Poly Haven catalog")
    p.add_argument("--ambientcg", default="", help="Comma-separated ambientCG asset IDs (e.g. Lava004)")
    p.add_argument("--thumbs", default="", help="Comma-separated Poly Haven IDs (or 'all') to preview thumbnails")
    p.add_argument("--make-blend-noise", action="store_true", help="Generate scan_blend_noise.png LUT")
    p.add_argument("--res", default="2k", help="Resolution (default 2k)")
    p.add_argument("--force", action="store_true", help="Re-pack even if output files already exist")
    args = p.parse_args()

    TERRAIN_DIR.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(str(TERRAIN_DIR)).free < MIN_FREE_BYTES:
        fail("Less than 1 GB free disk space on target drive")

    if args.thumbs:
        names = list(CATALOG.keys()) if args.thumbs == "all" else [x.strip() for x in args.thumbs.split(",") if x.strip()]
        fetch_thumbs(names)

    by_name = load_saved_means()
    fetched_names = []

    ph_list = list(CATALOG.keys()) if args.all else [x.strip() for x in args.assets.split(",") if x.strip()]
    for name in ph_list:
        rec = fetch_polyhaven(name, res=args.res, force=args.force)
        by_name[rec["name"]] = rec
        fetched_names.append(rec["name"])
        save_means(by_name)

    acg_list = [x.strip() for x in args.ambientcg.split(",") if x.strip()]
    for aid in acg_list:
        rec = fetch_ambientcg(aid, force=args.force)
        by_name[rec["name"]] = rec
        fetched_names.append(rec["name"])
        save_means(by_name)

    if args.make_blend_noise or ph_list or acg_list:
        make_blend_noise_lut()

    if fetched_names:
        make_preview_sheet(fetched_names)
        print("Wrote scan_means.json (%d total entries) and scans_albedo_sheet.jpg." % len(by_name), flush=True)


if __name__ == "__main__":
    main()
