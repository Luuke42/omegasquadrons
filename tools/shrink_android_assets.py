#!/usr/bin/env python3
"""
Android-Only Asset Shrinker for Omega Squadrons (v0.16.0).

Reduces Android APK size (< 180 MB target) on the CI runner workspace AFTER the
full-quality Windows Desktop build has already been exported, without modifying
any filenames or breaking Godot resource paths / .import sidecars.

Usage:
  python3 tools/shrink_android_assets.py --dry-run [--root .]
  python3 tools/shrink_android_assets.py --apply   [--root .]

Strictly 7-bit ASCII. Requires Python 3 + Pillow (PIL) + ffmpeg CLI.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time

try:
    from PIL import Image
except ImportError:
    print("ERROR: Pillow (PIL) is required. Install with: sudo apt-get install -y python3-pil", file=sys.stderr)
    sys.exit(2)


GLB_MAGIC = 0x46546C67  # "glTF"
GLB_VERSION = 2
CHUNK_JSON = 0x4E4F534A  # "JSON"
CHUNK_BIN = 0x004E4942   # "BIN\0"

STANDALONE_TEXTURE_DIRS = (
    "assets/terrain",
    "assets/textures",
    "assets/maps",
    "assets/skyboxes",
    "assets/planets",
    "assets/liveries",
    "assets/env",
    "assets/hangars",
    "assets/og",
)

GLB_DIRS = (
    "assets/fotg",
    "assets/env",
    "assets/og",
    "assets/hangars",
)

AUDIO_MUSIC_DIRS = (
    "assets/music",
)

AUDIO_SFX_DIRS = (
    "assets/fotg/audio",
    "assets/fotg/sfx",
    "assets/og/audio",
)

SECONDARY_PBR_RE = re.compile(
    r"(?:^|[_\-\s])("
    r"normal|norm|nrm|orm|rough|roughness|metal|metallic|"
    r"occlusion|occ|ao|emissive|emit|emi|specular|spec|bump|height|disp|mask"
    r")(?:$|[_\-\s\d])"
)
TRAILING_NORMAL_N_RE = re.compile(r"_n(?:_\d+)?$")

LANCZOS = getattr(Image, "Resampling", Image).LANCZOS


def fmt_mb(num_bytes: int) -> str:
    return f"{num_bytes / 1048576.0:.2f} MB"


def norm_rel(root: str, path: str) -> str:
    return os.path.relpath(path, root).replace("\\", "/")


def is_secondary_pbr_name(name: str) -> bool:
    stem = os.path.splitext(os.path.basename(name or ""))[0].lower()
    if not stem:
        return False
    if SECONDARY_PBR_RE.search(stem):
        return True
    if TRAILING_NORMAL_N_RE.search(stem):
        return True
    return False


def has_real_alpha(im: Image.Image) -> bool:
    if im.mode in ("RGBA", "LA"):
        alpha = im.getchannel("A")
        lo, _hi = alpha.getextrema()
        return lo < 250
    if im.mode == "P" and "transparency" in im.info:
        rgba = im.convert("RGBA")
        alpha = rgba.getchannel("A")
        lo, _hi = alpha.getextrema()
        return lo < 250
    return False


def est_etc2_bytes(w: int, h: int) -> int:
    # ETC2/ASTC ~1 byte/pixel average (RGBA/normal 8bpp, RGB 4bpp + mipmaps)
    return int(w * h * 1.15)


def probe_audio_info(ffprobe_bin: str, path: str):
    if not ffprobe_bin:
        return None
    cmd = [
        ffprobe_bin,
        "-v", "error",
        "-select_streams", "a:0",
        "-show_entries", "stream=bit_rate,sample_rate,channels:format=bit_rate,duration",
        "-of", "json",
        path,
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        if res.returncode != 0:
            return None
        info = json.loads(res.stdout or "{}")
        streams = info.get("streams") or []
        fmt = info.get("format") or {}
        st = streams[0] if streams else {}
        br = int(st.get("bit_rate") or fmt.get("bit_rate") or 0)
        sr = int(st.get("sample_rate") or 0)
        ch = int(st.get("channels") or 0)
        dur = float(fmt.get("duration") or 0.0)
        return {"bit_rate": br, "sample_rate": sr, "channels": ch, "duration": dur}
    except Exception:
        return None


def shrink_audio_files(root: str, apply_changes: bool) -> dict:
    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    stats = {
        "scanned": 0,
        "changed": 0,
        "skipped": 0,
        "errors": 0,
        "orig_bytes": 0,
        "new_bytes": 0,
        "ffmpeg_missing": ffmpeg_bin is None,
    }

    if apply_changes and not ffmpeg_bin:
        print("WARN: ffmpeg not found on PATH; skipping audio compression.")
        return stats

    candidates = []
    # 1. Music directories (skip excluded root assets/music/*.mp3 and midi/)
    for rel_dir in AUDIO_MUSIC_DIRS:
        abs_dir = os.path.join(root, rel_dir)
        if not os.path.isdir(abs_dir):
            continue
        for cur, _dirs, files in os.walk(abs_dir):
            for fn in sorted(files):
                ext = os.path.splitext(fn)[1].lower()
                if ext in (".ogg", ".wav"):
                    candidates.append((os.path.join(cur, fn), "music"))

    # 2. SFX / additional audio directories
    for rel_dir in AUDIO_SFX_DIRS:
        abs_dir = os.path.join(root, rel_dir)
        if not os.path.isdir(abs_dir):
            continue
        for cur, _dirs, files in os.walk(abs_dir):
            for fn in sorted(files):
                ext = os.path.splitext(fn)[1].lower()
                if ext in (".ogg", ".wav", ".mp3"):
                    candidates.append((os.path.join(cur, fn), "sfx"))

    for path, group in candidates:
        stats["scanned"] += 1
        orig_sz = os.path.getsize(path)
        stats["orig_bytes"] += orig_sz
        ext = os.path.splitext(path)[1].lower()
        rel = norm_rel(root, path)

        is_music_like = (group == "music") or (orig_sz > 512 * 1024 and ext in (".ogg", ".mp3"))
        min_skip_bytes = 64 * 1024 if is_music_like else 32 * 1024
        if orig_sz < min_skip_bytes:
            stats["skipped"] += 1
            stats["new_bytes"] += orig_sz
            continue

        probe = probe_audio_info(ffprobe_bin, path)
        if ext == ".ogg":
            target_kbps = 80 if is_music_like else 48
            skip_bps = 96000 if is_music_like else 64000
            if probe and probe["bit_rate"] > 0 and probe["bit_rate"] <= skip_bps:
                stats["skipped"] += 1
                stats["new_bytes"] += orig_sz
                continue
            ff_args = (
                ["-vn", "-ac", "2", "-ar", "32000", "-c:a", "libvorbis", "-b:a", "80k"]
                if is_music_like
                else ["-vn", "-ac", "1", "-ar", "22050", "-c:a", "libvorbis", "-b:a", "48k"]
            )
        elif ext == ".mp3":
            target_kbps = 80 if is_music_like else 48
            skip_bps = 96000 if is_music_like else 64000
            if probe and probe["bit_rate"] > 0 and probe["bit_rate"] <= skip_bps:
                stats["skipped"] += 1
                stats["new_bytes"] += orig_sz
                continue
            ff_args = (
                ["-vn", "-ac", "2", "-ar", "32000", "-c:a", "libmp3lame", "-b:a", "80k"]
                if is_music_like
                else ["-vn", "-ac", "1", "-ar", "22050", "-c:a", "libmp3lame", "-b:a", "48k"]
            )
        elif ext == ".wav":
            # Keep valid RIFF PCM WAV container so Godot's AudioStreamWAV importer never breaks
            target_kbps = 352  # 22050 Hz * 16-bit * mono
            if probe and probe["channels"] == 1 and probe["sample_rate"] > 0 and probe["sample_rate"] <= 22050:
                stats["skipped"] += 1
                stats["new_bytes"] += orig_sz
                continue
            ff_args = ["-vn", "-ac", "1", "-ar", "22050", "-c:a", "pcm_s16le"]
        else:
            stats["skipped"] += 1
            stats["new_bytes"] += orig_sz
            continue

        if not apply_changes:
            if probe and probe["duration"] > 0.0:
                est_sz = int(probe["duration"] * (target_kbps * 1000.0 / 8.0))
                est_sz = min(orig_sz, max(4096, est_sz))
            else:
                ratio = 0.52 if ext in (".ogg", ".mp3") else 0.45
                est_sz = int(orig_sz * ratio)
            if est_sz < orig_sz:
                stats["changed"] += 1
                stats["new_bytes"] += est_sz
            else:
                stats["skipped"] += 1
                stats["new_bytes"] += orig_sz
            continue

        tmp_path = f"{path}.android_tmp{ext}"
        cmd = [ffmpeg_bin, "-y", "-loglevel", "error", "-i", path] + ff_args + [tmp_path]
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            if res.returncode != 0 or not os.path.isfile(tmp_path):
                print(f"WARN: ffmpeg failed for {rel}: {(res.stderr or '').strip()}")
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
                stats["errors"] += 1
                stats["new_bytes"] += orig_sz
                continue
            new_sz = os.path.getsize(tmp_path)
            if 0 < new_sz < orig_sz:
                os.replace(tmp_path, path)
                stats["changed"] += 1
                stats["new_bytes"] += new_sz
            else:
                os.remove(tmp_path)
                stats["skipped"] += 1
                stats["new_bytes"] += orig_sz
        except Exception as exc:
            print(f"WARN: audio shrink error for {rel}: {exc}")
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
            stats["errors"] += 1
            stats["new_bytes"] += orig_sz

    return stats


def _process_single_texture(root: str, path: str, apply_changes: bool) -> dict:
    rel = norm_rel(root, path)
    orig_sz = os.path.getsize(path)
    out = {
        "changed": False,
        "resized": False,
        "skipped": False,
        "error": False,
        "orig_bytes": orig_sz,
        "new_bytes": orig_sz,
        "orig_etc2_est": 0,
        "new_etc2_est": 0,
        "warn": "",
    }
    if rel == "assets/icon.png":
        out["skipped"] = True
        return out
    # Never downscale or re-encode 16-bit packed real-world DEM heightmaps (R*256+G precision)!
    if "/terrain/dem/" in ("/" + rel) and rel.lower().endswith("_h16.png"):
        out["skipped"] = True
        return out

    fn = os.path.basename(path)
    ext = os.path.splitext(fn)[1].lower()
    is_skybox = ("/skyboxes/" in ("/" + rel)) or rel.startswith("assets/skyboxes/")
    is_dem_macro = ("/terrain/dem/" in ("/" + rel)) and ("macro" in fn.lower())
    is_terrain_pbr = rel.startswith("assets/terrain/") and not ("/terrain/dem/" in ("/" + rel))
    if is_skybox or is_dem_macro:
        max_dim = 1024
    elif is_terrain_pbr:
        max_dim = 512 if is_secondary_pbr_name(fn) else 1024
    elif is_secondary_pbr_name(fn):
        max_dim = 256
    else:
        max_dim = 512

    try:
        with Image.open(path) as im:
            ow, oh = im.size
            orig_etc2 = est_etc2_bytes(ow, oh)
            out["orig_etc2_est"] = orig_etc2
            out["new_etc2_est"] = orig_etc2

            resized = max(ow, oh) > max_dim
            if not resized and orig_sz <= 64 * 1024:
                out["skipped"] = True
                return out

            im.load()
            work = im.copy()
            if resized:
                work.thumbnail((max_dim, max_dim), LANCZOS)
            nw, nh = work.size

            buf = BytesIO()
            if ext == ".png":
                alpha_used = has_real_alpha(work)
                if alpha_used:
                    if work.mode != "RGBA":
                        work = work.convert("RGBA")
                else:
                    if work.mode != "RGB":
                        work = work.convert("RGB")
                work.save(buf, format="PNG", optimize=True, compress_level=9)
            else:
                if work.mode != "RGB":
                    work = work.convert("RGB")
                work.save(buf, format="JPEG", quality=74, optimize=True)

            out_bytes = buf.getvalue()
            new_sz = len(out_bytes)
            if resized or (new_sz < orig_sz):
                if apply_changes:
                    tmp_path = path + ".android_tmp"
                    with open(tmp_path, "wb") as wf:
                        wf.write(out_bytes)
                    os.replace(tmp_path, path)
                out["changed"] = True
                out["resized"] = resized
                out["new_bytes"] = new_sz
                out["new_etc2_est"] = est_etc2_bytes(nw, nh)
            else:
                out["skipped"] = True
    except Exception as exc:
        out["error"] = True
        out["warn"] = f"WARN: texture shrink skipped for {rel}: {exc}"
    return out


def shrink_standalone_textures(root: str, apply_changes: bool, workers: int) -> dict:
    stats = {
        "scanned": 0,
        "changed": 0,
        "resized": 0,
        "skipped": 0,
        "errors": 0,
        "orig_bytes": 0,
        "new_bytes": 0,
        "orig_etc2_est": 0,
        "new_etc2_est": 0,
    }

    paths = []
    for rel_dir in STANDALONE_TEXTURE_DIRS:
        abs_dir = os.path.join(root, rel_dir)
        if not os.path.isdir(abs_dir):
            continue
        for cur, _dirs, files in os.walk(abs_dir):
            for fn in sorted(files):
                ext = os.path.splitext(fn)[1].lower()
                if ext in (".png", ".jpg", ".jpeg"):
                    paths.append(os.path.join(cur, fn))

    with ThreadPoolExecutor(max_workers=workers) as ex:
        for r in ex.map(lambda p: _process_single_texture(root, p, apply_changes), paths):
            stats["scanned"] += 1
            stats["orig_bytes"] += r["orig_bytes"]
            stats["new_bytes"] += r["new_bytes"]
            stats["orig_etc2_est"] += r["orig_etc2_est"]
            stats["new_etc2_est"] += r["new_etc2_est"]
            if r["warn"]:
                print(r["warn"], flush=True)
            if r["error"]:
                stats["errors"] += 1
            elif r["changed"]:
                stats["changed"] += 1
                if r["resized"]:
                    stats["resized"] += 1
            else:
                stats["skipped"] += 1

    return stats


def _extract_glb_chunks(data: bytes):
    if len(data) < 20:
        return None, None, "file too small"
    magic, version, total_len = struct.unpack_from("<III", data, 0)
    if magic != GLB_MAGIC or version != GLB_VERSION:
        return None, None, f"unsupported header magic=0x{magic:08x} ver={version}"
    if total_len > len(data):
        return None, None, "truncated GLB length"

    offset = 12
    json_bytes = None
    bin_bytes = None
    extra_chunks = 0
    while offset + 8 <= total_len:
        clen, ctype = struct.unpack_from("<II", data, offset)
        offset += 8
        if offset + clen > total_len:
            return None, None, "truncated GLB chunk"
        payload = data[offset : offset + clen]
        offset += clen
        if ctype == CHUNK_JSON and json_bytes is None:
            json_bytes = payload
        elif ctype == CHUNK_BIN and bin_bytes is None:
            bin_bytes = payload
        else:
            extra_chunks += 1

    if json_bytes is None:
        return None, None, "missing JSON chunk"
    if bin_bytes is None:
        return None, None, "no BIN chunk"
    if extra_chunks > 0:
        return None, None, f"unsupported extra chunks ({extra_chunks})"

    try:
        gltf = json.loads(json_bytes.decode("utf-8"))
    except Exception as exc:
        return None, None, f"invalid JSON chunk: {exc}"
    return gltf, bin_bytes, None


def _classify_glb_images(gltf: dict):
    tex_to_img = {}
    for ti, tex in enumerate(gltf.get("textures", [])):
        src = tex.get("source")
        if src is None and isinstance(tex.get("extensions"), dict):
            for ext_val in tex["extensions"].values():
                if isinstance(ext_val, dict) and isinstance(ext_val.get("source"), int):
                    src = ext_val["source"]
                    break
        if isinstance(src, int):
            tex_to_img[ti] = src

    albedo_imgs = set()
    secondary_imgs = set()

    for mat in gltf.get("materials", []):
        if not isinstance(mat, dict):
            continue
        pbr = mat.get("pbrMetallicRoughness") or {}
        if isinstance(pbr, dict):
            bct = pbr.get("baseColorTexture")
            if isinstance(bct, dict) and bct.get("index") in tex_to_img:
                albedo_imgs.add(tex_to_img[bct["index"]])
            mrt = pbr.get("metallicRoughnessTexture")
            if isinstance(mrt, dict) and mrt.get("index") in tex_to_img:
                secondary_imgs.add(tex_to_img[mrt["index"]])
        for key in ("normalTexture", "occlusionTexture", "emissiveTexture"):
            tinfo = mat.get(key)
            if isinstance(tinfo, dict) and tinfo.get("index") in tex_to_img:
                secondary_imgs.add(tex_to_img[tinfo["index"]])
        exts = mat.get("extensions")
        if isinstance(exts, dict):
            sg = exts.get("KHR_materials_pbrSpecularGlossiness")
            if isinstance(sg, dict):
                dt = sg.get("diffuseTexture")
                if isinstance(dt, dict) and dt.get("index") in tex_to_img:
                    albedo_imgs.add(tex_to_img[dt["index"]])

    return albedo_imgs, secondary_imgs


HERO_PLAYABLE_SHIP_GLBS = {
    "laat.glb", "x-wing.glb", "a-wing.glb", "y-wing.glb", "b-wing.glb", "u-wing.glb",
    "n-1.glb", "snowspeeder.glb", "delta7.glb", "delta7b.glb", "arc170.glb",
    "yt1300.glb", "ghost_vcx100.glb", "tie-fighter.glb", "tie-interceptor.glb",
    "tie-bomber.glb", "tie-defender.glb", "tie_advanced.glb", "tie-avenger.glb",
    "tie-phantom.glb", "vulture.glb", "hyena.glb", "tridroid.glb", "lambda.glb",
    "v-wing.glb", "v19.glb", "firespray.glb", "gauntlet.glb", "eta2_anakin.glb",
    "eta2_obiwan.glb", "eta2_yoda.glb", "cloud_car.glb", "z-95.glb", "e-wing.glb",
    "nantex.glb", "belbullab22.glb", "scimitar.glb", "btlb_ywing.glb",
    "sentinel_shuttle.glb", "cis-shuttle.glb", "fo_tie.glb", "fo_tie_interceptor.glb",
    "fo_tie_sf.glb", "t6_shuttle.glb", "tie_interceptor_royal.glb",
    "xwing_t70_poe.glb", "xwing_t70_blue.glb", "xwing_t70_orange.glb",
}

HERO_CAPITAL_GLBS = {
    "lucrehulk.glb", "lucrehulk_ep1_flyable.glb", "lucrehulk_docking_spire.glb",
    "core_ship.glb", "isd.glb", "venator.glb", "homeone.glb", "providence.glb",
    "munificent.glb", "acclamator.glb", "executor.glb", "interdictor.glb",
    "shield-gate.glb", "atact.glb", "atst.glb", "atat.glb", "death_star_ii.glb",
    "scarif_citadel.glb", "scarif_citadel_podium.glb", "scarif_landing_pad.glb",
    "scarif_transit_bunker.glb", "scarif_shore_turret.glb", "scarif_coastal_spire.glb",
    "scarif_causeway_seg.glb", "cr90.glb", "nebulon-b.glb", "mc40.glb",
    "hammerhead.glb", "gr75.glb", "ds_turbolaser_xx9.glb", "tatooine_mos_eisley_cluster.glb",
    "geonosis_hardcell.glb", "geonosis_hive_spire.glb", "geonosis_rock_arch.glb",
    "geonosis_pipeline_junction.glb", "geonosis_rock_outcrop.glb", "spha_t.glb",
}


def _reencode_glb_image(raw: bytes, max_dim: int, jpeg_quality: int = 72):
    with Image.open(BytesIO(raw)) as im:
        ow, oh = im.size
        resized = max(ow, oh) > max_dim
        if not resized and len(raw) <= 32 * 1024:
            return None, None, (ow, oh), (ow, oh), False
        im.load()
        work = im.copy()
        if resized:
            work.thumbnail((max_dim, max_dim), LANCZOS)
        nw, nh = work.size

        if has_real_alpha(work):
            if work.mode != "RGBA":
                work = work.convert("RGBA")
            buf = BytesIO()
            work.save(buf, format="PNG", optimize=True, compress_level=9)
            out = buf.getvalue()
            if not resized and len(out) >= len(raw):
                return None, None, (ow, oh), (ow, oh), False
            return out, "image/png", (ow, oh), (nw, nh), resized

        if work.mode != "RGB":
            work = work.convert("RGB")
        jbuf = BytesIO()
        work.save(jbuf, format="JPEG", quality=jpeg_quality, optimize=True)
        jout = jbuf.getvalue()

        if resized and len(jout) >= len(raw):
            # Rare flat-color PNG: compare resized PNG so both pixels and bytes shrink
            pbuf = BytesIO()
            work.save(pbuf, format="PNG", optimize=True, compress_level=9)
            pout = pbuf.getvalue()
            if len(pout) < len(jout):
                return pout, "image/png", (ow, oh), (nw, nh), True

        if not resized and len(jout) >= len(raw):
            return None, None, (ow, oh), (ow, oh), False
        return jout, "image/jpeg", (ow, oh), (nw, nh), resized


def process_single_glb(path: str, rel: str, apply_changes: bool) -> dict:
    orig_sz = os.path.getsize(path)
    res = {
        "changed": False,
        "skipped": False,
        "error": False,
        "orig_bytes": orig_sz,
        "new_bytes": orig_sz,
        "images_shrunk": 0,
        "orig_etc2_est": 0,
        "new_etc2_est": 0,
    }

    with open(path, "rb") as rf:
        data = rf.read()

    gltf, bin_data, err = _extract_glb_chunks(data)
    if err is not None:
        print(f"WARN: skipping GLB {rel}: {err}")
        res["skipped"] = True
        return res

    images = gltf.get("images") or []
    buffer_views = gltf.get("bufferViews") or []
    buffers = gltf.get("buffers") or []
    if not images or not buffer_views or len(buffers) != 1 or "uri" in buffers[0]:
        if len(buffers) > 1 or (buffers and "uri" in buffers[0]):
            print(f"WARN: skipping external/multi-buffer GLB {rel}")
        res["skipped"] = True
        return res

    # Collect all bufferViews referenced by accessors (geometry, skinning, animation)
    accessor_bvs = set()
    for acc in gltf.get("accessors") or []:
        if not isinstance(acc, dict):
            continue
        if isinstance(acc.get("bufferView"), int):
            accessor_bvs.add(acc["bufferView"])
        sparse = acc.get("sparse")
        if isinstance(sparse, dict):
            for skey in ("indices", "values"):
                sub = sparse.get(skey)
                if isinstance(sub, dict) and isinstance(sub.get("bufferView"), int):
                    accessor_bvs.add(sub["bufferView"])

    # Map bufferView index -> image indices referencing it
    bv_to_imgs = {}
    for idx, im in enumerate(images):
        if not isinstance(im, dict):
            continue
        if "uri" in im and "bufferView" not in im:
            print(f"WARN: GLB {rel} image[{idx}] uses external/data URI; leaving image untouched.")
            continue
        bvi = im.get("bufferView")
        if not isinstance(bvi, int) or bvi < 0 or bvi >= len(buffer_views):
            continue
        if bvi in accessor_bvs:
            print(f"WARN: GLB {rel} image[{idx}] shares bufferView {bvi} with accessor; skipping image.")
            continue
        bv = buffer_views[bvi]
        if bv.get("buffer", 0) != 0 or "target" in bv:
            continue
        bv_to_imgs.setdefault(bvi, []).append(idx)

    if not bv_to_imgs:
        res["skipped"] = True
        return res

    # Safety check: verify no bufferView spans overlap in BIN
    spans = []
    for bvi, bv in enumerate(buffer_views):
        off = int(bv.get("byteOffset", 0))
        blen = int(bv.get("byteLength", 0))
        if off < 0 or blen < 0 or off + blen > len(bin_data):
            print(f"WARN: skipping GLB {rel}: bufferView[{bvi}] out of BIN bounds")
            res["error"] = True
            return res
        spans.append((off, off + blen, bvi))
    spans.sort()
    for i in range(1, len(spans)):
        if spans[i][0] < spans[i - 1][1]:
            print(f"WARN: skipping GLB {rel}: overlapping bufferViews {spans[i - 1][2]} and {spans[i][2]}")
            res["skipped"] = True
            return res

    albedo_imgs, secondary_imgs = _classify_glb_images(gltf)
    fname_low = os.path.basename(path).lower()
    is_hero_ship = fname_low in HERO_PLAYABLE_SHIP_GLBS
    is_hero_cap = fname_low in HERO_CAPITAL_GLBS
    is_lucrehulk = fname_low in ("lucrehulk.glb", "lucrehulk_ep1_flyable.glb", "cr90.glb")
    if is_lucrehulk:
        base_max = 1536
        sec_max = 1024
        jpeg_q = 86
    elif is_hero_ship:
        base_max = 1024
        sec_max = 512
        jpeg_q = 86
    elif is_hero_cap:
        base_max = 1024
        sec_max = 512
        jpeg_q = 84
    else:
        base_max = 384 if orig_sz > 8 * 1024 * 1024 else 512
        sec_max = 256
        jpeg_q = 72

    replacements = {}
    for bvi, img_indices in bv_to_imgs.items():
        # Choose highest required resolution among images referencing this bufferView
        target_dim = sec_max
        for ii in img_indices:
            if ii in albedo_imgs:
                cand = base_max
            elif ii in secondary_imgs:
                cand = sec_max
            elif is_secondary_pbr_name(images[ii].get("name", "")):
                cand = sec_max
            else:
                cand = base_max
            if cand > target_dim:
                target_dim = cand

        bv = buffer_views[bvi]
        off = int(bv.get("byteOffset", 0))
        blen = int(bv.get("byteLength", 0))
        raw = bin_data[off : off + blen]
        try:
            new_img_bytes, new_mime, (ow, oh), (nw, nh), _resized = _reencode_glb_image(raw, target_dim, jpeg_q)
            res["orig_etc2_est"] += est_etc2_bytes(ow, oh)
            if new_img_bytes is not None:
                replacements[bvi] = (new_img_bytes, new_mime)
                res["images_shrunk"] += len(img_indices)
                res["new_etc2_est"] += est_etc2_bytes(nw, nh)
            else:
                res["new_etc2_est"] += est_etc2_bytes(ow, oh)
        except Exception as exc:
            print(f"WARN: GLB {rel} bufferView[{bvi}] decode failed ({exc}); keeping original image.")

    if not replacements:
        res["skipped"] = True
        return res

    # Update image mimeTypes
    for bvi, (_new_img_bytes, new_mime) in replacements.items():
        for ii in bv_to_imgs[bvi]:
            images[ii]["mimeType"] = new_mime

    # Rebuild BIN chunk with strict 4-byte alignment for every bufferView
    new_bin = bytearray()
    ordered_bvis = [bvi for _off, _end, bvi in spans]
    for bvi in ordered_bvis:
        pad = (-len(new_bin)) % 4
        if pad:
            new_bin.extend(b"\x00" * pad)
        bv = buffer_views[bvi]
        if bvi in replacements:
            payload = replacements[bvi][0]
        else:
            off = int(bv.get("byteOffset", 0))
            blen = int(bv.get("byteLength", 0))
            payload = bin_data[off : off + blen]
        bv["byteOffset"] = len(new_bin)
        bv["byteLength"] = len(payload)
        new_bin.extend(payload)

    end_pad = (-len(new_bin)) % 4
    if end_pad:
        new_bin.extend(b"\x00" * end_pad)
    buffers[0]["byteLength"] = len(new_bin)

    # Rebuild JSON chunk padded to 4-byte boundary with spaces (0x20)
    json_bytes = json.dumps(gltf, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    jpad = (-len(json_bytes)) % 4
    if jpad:
        json_bytes += b" " * jpad

    total_len = 12 + 8 + len(json_bytes) + 8 + len(new_bin)
    if total_len >= orig_sz:
        res["skipped"] = True
        res["new_etc2_est"] = res["orig_etc2_est"]
        res["images_shrunk"] = 0
        return res

    if apply_changes:
        tmp_path = path + ".android_tmp"
        with open(tmp_path, "wb") as wf:
            wf.write(struct.pack("<III", GLB_MAGIC, GLB_VERSION, total_len))
            wf.write(struct.pack("<II", len(json_bytes), CHUNK_JSON))
            wf.write(json_bytes)
            wf.write(struct.pack("<II", len(new_bin), CHUNK_BIN))
            wf.write(new_bin)
        os.replace(tmp_path, path)

    res["changed"] = True
    res["new_bytes"] = total_len
    return res


def shrink_glb_assets(root: str, apply_changes: bool, workers: int) -> dict:
    stats = {
        "scanned": 0,
        "changed": 0,
        "skipped": 0,
        "errors": 0,
        "images_shrunk": 0,
        "orig_bytes": 0,
        "new_bytes": 0,
        "orig_etc2_est": 0,
        "new_etc2_est": 0,
        "top_savings": [],
    }

    items = []
    for rel_dir in GLB_DIRS:
        abs_dir = os.path.join(root, rel_dir)
        if not os.path.isdir(abs_dir):
            continue
        for cur, _dirs, files in os.walk(abs_dir):
            for fn in sorted(files):
                if fn.lower().endswith(".glb"):
                    path = os.path.join(cur, fn)
                    items.append((path, norm_rel(root, path)))

    with ThreadPoolExecutor(max_workers=workers) as ex:
        results = list(ex.map(lambda it: (it[1], process_single_glb(it[0], it[1], apply_changes)), items))

    for rel, r in results:
        stats["scanned"] += 1
        stats["orig_bytes"] += r["orig_bytes"]
        stats["new_bytes"] += r["new_bytes"]
        stats["images_shrunk"] += r["images_shrunk"]
        stats["orig_etc2_est"] += r["orig_etc2_est"]
        stats["new_etc2_est"] += r["new_etc2_est"]
        if r["error"]:
            stats["errors"] += 1
        elif r["changed"]:
            stats["changed"] += 1
            saved = r["orig_bytes"] - r["new_bytes"]
            stats["top_savings"].append((saved, r["orig_bytes"], r["new_bytes"], rel))
        else:
            stats["skipped"] += 1

    stats["top_savings"].sort(reverse=True)
    return stats


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Shrink audio, standalone textures, and embedded GLB textures for compact Android APK builds."
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--dry-run",
        action="store_true",
        help="Analyze candidates and report estimated savings without modifying any files (default).",
    )
    mode_group.add_argument(
        "--apply",
        action="store_true",
        help="Re-encode assets in place for Android export.",
    )
    parser.add_argument(
        "--root",
        default=".",
        help="Project root directory (default: current working directory).",
    )
    args = parser.parse_args()

    apply_changes = bool(args.apply)
    root = os.path.abspath(args.root)
    mode_label = "APPLY" if apply_changes else "DRY-RUN"
    workers = min(8, max(2, os.cpu_count() or 4))
    t0 = time.monotonic()

    print(f"=== Omega Squadrons Android Asset Shrinker ({mode_label}, workers={workers}) ===", flush=True)
    print(f"Root: {root}", flush=True)

    audio_stats = shrink_audio_files(root, apply_changes)
    print(f"[1/3] Audio done ({time.monotonic() - t0:.1f}s)", flush=True)
    tex_stats = shrink_standalone_textures(root, apply_changes, workers)
    print(f"[2/3] Standalone textures done ({time.monotonic() - t0:.1f}s)", flush=True)
    glb_stats = shrink_glb_assets(root, apply_changes, workers)
    print(f"[3/3] Embedded GLB textures done ({time.monotonic() - t0:.1f}s)", flush=True)

    tot_orig = audio_stats["orig_bytes"] + tex_stats["orig_bytes"] + glb_stats["orig_bytes"]
    tot_new = audio_stats["new_bytes"] + tex_stats["new_bytes"] + glb_stats["new_bytes"]
    tot_saved = tot_orig - tot_new

    tot_etc2_orig = tex_stats["orig_etc2_est"] + glb_stats["orig_etc2_est"]
    tot_etc2_new = tex_stats["new_etc2_est"] + glb_stats["new_etc2_est"]

    print("")
    print("--- Summary ---")
    ff_note = " (estimated; ffmpeg/ffprobe not on PATH)" if audio_stats["ffmpeg_missing"] else ""
    print(
        f"Audio    : scanned={audio_stats['scanned']} changed={audio_stats['changed']} "
        f"skipped={audio_stats['skipped']} errors={audio_stats['errors']} | "
        f"{fmt_mb(audio_stats['orig_bytes'])} -> {fmt_mb(audio_stats['new_bytes'])} "
        f"(saved {fmt_mb(audio_stats['orig_bytes'] - audio_stats['new_bytes'])}){ff_note}"
    )
    print(
        f"Textures : scanned={tex_stats['scanned']} changed={tex_stats['changed']} "
        f"(resized={tex_stats['resized']}) skipped={tex_stats['skipped']} errors={tex_stats['errors']} | "
        f"{fmt_mb(tex_stats['orig_bytes'])} -> {fmt_mb(tex_stats['new_bytes'])} "
        f"(saved {fmt_mb(tex_stats['orig_bytes'] - tex_stats['new_bytes'])})"
    )
    print(
        f"GLBs     : scanned={glb_stats['scanned']} changed={glb_stats['changed']} "
        f"(embedded_imgs={glb_stats['images_shrunk']}) skipped={glb_stats['skipped']} errors={glb_stats['errors']} | "
        f"{fmt_mb(glb_stats['orig_bytes'])} -> {fmt_mb(glb_stats['new_bytes'])} "
        f"(saved {fmt_mb(glb_stats['orig_bytes'] - glb_stats['new_bytes'])})"
    )
    print(
        f"TOTAL RAW: {fmt_mb(tot_orig)} -> {fmt_mb(tot_new)} "
        f"(saved {fmt_mb(tot_saved)}, {(tot_saved / tot_orig * 100.0) if tot_orig else 0.0:.1f}%)"
    )
    print(
        f"EST ETC2 : {fmt_mb(tot_etc2_orig)} -> {fmt_mb(tot_etc2_new)} "
        f"(saved {fmt_mb(tot_etc2_orig - tot_etc2_new)}, "
        f"{((tot_etc2_orig - tot_etc2_new) / tot_etc2_orig * 100.0) if tot_etc2_orig else 0.0:.1f}%)"
    )
    # Approximate compressed APK footprint:
    # ~42 MB Godot Android arm64 runtime + ~45 MB compressed .scn geometry + compressed ETC2 (~48%) + audio
    est_apk_mb = 42.0 + 45.0 + (tot_etc2_new / 1048576.0) * 0.48 + (audio_stats["new_bytes"] / 1048576.0)
    print(f"EST APK  : ~{est_apk_mb:.1f} MB (target < 180 MB)")

    if glb_stats["top_savings"]:
        print("")
        print("Top 10 GLB savings:")
        for saved, orig_b, new_b, rel in glb_stats["top_savings"][:10]:
            print(f"  {rel:45s} {fmt_mb(orig_b):>9s} -> {fmt_mb(new_b):>9s} (-{fmt_mb(saved)})")

    return 0


if __name__ == "__main__":
    sys.exit(main())
