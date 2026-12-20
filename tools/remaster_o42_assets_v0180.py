#!/usr/bin/env python3
"""
Omega Squadrons v0.18.0 - Phase A Film-Reference PBR Asset Remastering.

Remasters visually flagged GLB assets from Order 42 vs Omega Squadrons audit,
patches remaining BOGUS_EMI (emissiveTexture == baseColorTexture) on
cis-shuttle.glb and munificent.glb, fixes broken B=254 metallic ORM maps on
hammerhead.glb / atst.glb / btlb_ywing.glb, strips full-hull emissive glare on
gauntlet.glb, eliminates center cross seam on deathstar_hull_albedo.jpg, and
adds triplanar UVs + Battleship-Grey PBR plating to death_star_ii.glb while
preserving its 71,598-tri superstructure lattice.

Preserves exact glTF node names, pivots, subsystem hierarchy, geometry, and UV
mappings across all modified assets. Strictly 7-bit ASCII.
"""

from io import BytesIO
import json
import os
import struct
import sys
import numpy as np
from PIL import Image, ImageFilter

GLB_MAGIC = 0x46546C67
GLB_VERSION = 2
CHUNK_JSON = 0x4E4F534A
CHUNK_BIN = 0x004E4942

OS_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
LANCZOS = getattr(Image, "Resampling", Image).LANCZOS
BILINEAR = getattr(Image, "Resampling", Image).BILINEAR
BICUBIC = getattr(Image, "Resampling", Image).BICUBIC


# ---------------------------------------------------------------------------
# GLB Binary / JSON Helpers
# ---------------------------------------------------------------------------

def parse_glb(path):
    with open(path, "rb") as rf:
        data = rf.read()
    magic, version, total_len = struct.unpack_from("<III", data, 0)
    if magic != GLB_MAGIC or version != GLB_VERSION or total_len > len(data):
        raise ValueError(f"Invalid GLB header in {path}")
    off = 12
    json_bytes = None
    bin_bytes = None
    while off + 8 <= total_len:
        clen, ctype = struct.unpack_from("<II", data, off)
        off += 8
        payload = data[off : off + clen]
        off += clen
        if ctype == CHUNK_JSON and json_bytes is None:
            json_bytes = payload
        elif ctype == CHUNK_BIN and bin_bytes is None:
            bin_bytes = payload
    if json_bytes is None or bin_bytes is None:
        raise ValueError(f"Missing JSON or BIN chunk in {path}")
    return json.loads(json_bytes.decode("utf-8")), bin_bytes


def write_glb(path, gltf, bin_bytes):
    json_bytes = json.dumps(gltf, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    jpad = (-len(json_bytes)) % 4
    if jpad:
        json_bytes += b" " * jpad
    bpad = (-len(bin_bytes)) % 4
    if bpad:
        bin_bytes = bin_bytes + (b"\x00" * bpad)
    total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_bytes)
    tmp = path + ".v0180_tmp"
    with open(tmp, "wb") as wf:
        wf.write(struct.pack("<III", GLB_MAGIC, GLB_VERSION, total_len))
        wf.write(struct.pack("<II", len(json_bytes), CHUNK_JSON))
        wf.write(json_bytes)
        wf.write(struct.pack("<II", len(bin_bytes), CHUNK_BIN))
        wf.write(bin_bytes)
    os.replace(tmp, path)


def load_embedded_image(gltf, bin_bytes, img_idx):
    im_info = gltf["images"][img_idx]
    bv = gltf["bufferViews"][im_info["bufferView"]]
    off = int(bv.get("byteOffset", 0))
    blen = int(bv["byteLength"])
    return Image.open(BytesIO(bin_bytes[off : off + blen])).convert("RGB")


def encode_jpeg(arr_u8, quality=90):
    buf = BytesIO()
    Image.fromarray(arr_u8, mode="RGB").save(
        buf, format="JPEG", quality=quality, optimize=True, subsampling=0
    )
    return buf.getvalue()


def ensure_default_sampler(gltf):
    samplers = gltf.setdefault("samplers", [])
    if not samplers:
        samplers.append(
            {
                "magFilter": 9729,
                "minFilter": 9987,
                "wrapS": 10497,
                "wrapT": 10497,
            }
        )
    return 0


def add_new_texture_image(gltf, extra_bvs, payload, name, mime="image/jpeg"):
    """Append a new bufferView, image, and texture entry; return (tex_idx, img_idx)."""
    sampler_idx = ensure_default_sampler(gltf)
    bvs = gltf.setdefault("bufferViews", [])
    bvi = len(bvs)
    bvs.append({"buffer": 0, "byteOffset": 0, "byteLength": len(payload)})
    extra_bvs[bvi] = payload

    imgs = gltf.setdefault("images", [])
    img_idx = len(imgs)
    imgs.append({"bufferView": bvi, "mimeType": mime, "name": name})

    texs = gltf.setdefault("textures", [])
    tex_idx = len(texs)
    texs.append({"sampler": sampler_idx, "source": img_idx})
    return tex_idx, img_idx


def ensure_texture_for_image(gltf, img_idx):
    texs = gltf.setdefault("textures", [])
    for ti, t in enumerate(texs):
        if t.get("source") == img_idx:
            return ti
    sampler_idx = ensure_default_sampler(gltf)
    ti = len(texs)
    texs.append({"sampler": sampler_idx, "source": img_idx})
    return ti


def cleanup_unused_extensions(gltf):
    used = set()
    for mat in gltf.get("materials") or []:
        exts = mat.get("extensions")
        if isinstance(exts, dict):
            used.update(exts.keys())
    for key in ("extensionsUsed", "extensionsRequired"):
        arr = gltf.get(key)
        if not isinstance(arr, list):
            continue
        # Preserve non-material extensions; strip unused material extensions
        mat_exts = {
            "KHR_materials_emissive_strength",
            "KHR_materials_specular",
            "KHR_materials_clearcoat",
            "KHR_materials_ior",
        }
        new_arr = [e for e in arr if (e not in mat_exts) or (e in used)]
        if new_arr:
            gltf[key] = new_arr
        else:
            del gltf[key]


def strip_material_ext(mat, ext_name):
    exts = mat.get("extensions")
    if isinstance(exts, dict) and ext_name in exts:
        del exts[ext_name]
        if not exts:
            del mat["extensions"]


def repack_glb(path, gltf, bin_bytes, bv_replacements, drop_bvs=None):
    """Rebuild BIN chunk cleanly with 4-byte alignment, optionally dropping unused BVs."""
    drop_bvs = set(drop_bvs or ())
    bvs = gltf.get("bufferViews") or []

    # Remap BV indices if any are dropped
    if drop_bvs:
        old_to_new = {}
        new_bvs = []
        for old_i, bv in enumerate(bvs):
            if old_i in drop_bvs:
                continue
            old_to_new[old_i] = len(new_bvs)
            new_bvs.append(bv)
        for acc in gltf.get("accessors") or []:
            if isinstance(acc.get("bufferView"), int):
                acc["bufferView"] = old_to_new[acc["bufferView"]]
            sp = acc.get("sparse")
            if isinstance(sp, dict):
                for sk in ("indices", "values"):
                    if isinstance(sp.get(sk), dict) and isinstance(sp[sk].get("bufferView"), int):
                        sp[sk]["bufferView"] = old_to_new[sp[sk]["bufferView"]]
        for im in gltf.get("images") or []:
            if isinstance(im.get("bufferView"), int):
                im["bufferView"] = old_to_new[im["bufferView"]]
        new_repl = {}
        for k, v in bv_replacements.items():
            if k in old_to_new:
                new_repl[old_to_new[k]] = v
        bv_replacements = new_repl
        gltf["bufferViews"] = new_bvs
        bvs = new_bvs

    new_bin = bytearray()
    for bvi, bv in enumerate(bvs):
        pad = (-len(new_bin)) % 4
        if pad:
            new_bin.extend(b"\x00" * pad)
        if bvi in bv_replacements:
            payload = bv_replacements[bvi]
        else:
            off = int(bv.get("byteOffset", 0))
            blen = int(bv["byteLength"])
            payload = bin_bytes[off : off + blen]
        bv["byteOffset"] = len(new_bin)
        bv["byteLength"] = len(payload)
        new_bin.extend(payload)

    end_pad = (-len(new_bin)) % 4
    if end_pad:
        new_bin.extend(b"\x00" * end_pad)
    if gltf.get("buffers"):
        gltf["buffers"][0]["byteLength"] = len(new_bin)
    else:
        gltf["buffers"] = [{"byteLength": len(new_bin)}]

    cleanup_unused_extensions(gltf)
    write_glb(path, gltf, bytes(new_bin))


def drop_unused_images(gltf):
    """Remove images and textures no longer referenced by any material; return dropped BVs."""
    mats = gltf.get("materials") or []
    texs = gltf.get("textures") or []
    imgs = gltf.get("images") or []

    used_texs = set()
    for m in mats:
        pbr = m.get("pbrMetallicRoughness") or {}
        for k in ("baseColorTexture", "metallicRoughnessTexture"):
            ti = (pbr.get(k) or {}).get("index")
            if isinstance(ti, int):
                used_texs.add(ti)
        for k in ("normalTexture", "occlusionTexture", "emissiveTexture"):
            ti = (m.get(k) or {}).get("index")
            if isinstance(ti, int):
                used_texs.add(ti)

    used_imgs = set()
    for ti in used_texs:
        if 0 <= ti < len(texs):
            src = texs[ti].get("source")
            if isinstance(src, int):
                used_imgs.add(src)

    dropped_bvs = set()
    used_bvs = set()
    for ii, im in enumerate(imgs):
        bvi = im.get("bufferView")
        if ii in used_imgs and isinstance(bvi, int):
            used_bvs.add(bvi)
    for ii, im in enumerate(imgs):
        bvi = im.get("bufferView")
        if ii not in used_imgs and isinstance(bvi, int) and bvi not in used_bvs:
            dropped_bvs.add(bvi)

    if len(used_imgs) == len(imgs) and len(used_texs) == len(texs):
        return dropped_bvs

    img_map = {}
    new_imgs = []
    for ii, im in enumerate(imgs):
        if ii in used_imgs:
            img_map[ii] = len(new_imgs)
            new_imgs.append(im)

    tex_map = {}
    new_texs = []
    for ti, t in enumerate(texs):
        if ti in used_texs:
            t = dict(t)
            if isinstance(t.get("source"), int) and t["source"] in img_map:
                t["source"] = img_map[t["source"]]
            tex_map[ti] = len(new_texs)
            new_texs.append(t)

    for m in mats:
        pbr = m.get("pbrMetallicRoughness") or {}
        for k in ("baseColorTexture", "metallicRoughnessTexture"):
            if isinstance(pbr.get(k), dict) and isinstance(pbr[k].get("index"), int):
                pbr[k]["index"] = tex_map[pbr[k]["index"]]
        for k in ("normalTexture", "occlusionTexture", "emissiveTexture"):
            if isinstance(m.get(k), dict) and isinstance(m[k].get("index"), int):
                m[k]["index"] = tex_map[m[k]["index"]]

    gltf["images"] = new_imgs
    gltf["textures"] = new_texs
    return dropped_bvs


# ---------------------------------------------------------------------------
# Procedural Star Wars PBR Surface Building Blocks
# ---------------------------------------------------------------------------

def smooth_fbm(h, w, seed, freqs=(12, 24, 48, 96)):
    acc = np.zeros((h, w), dtype=np.float32)
    amp = 0.5
    norm = 0.0
    rng = np.random.default_rng(seed)
    for freq in freqs:
        g = rng.uniform(-1.0, 1.0, size=(freq, freq)).astype(np.float32)
        im = Image.fromarray(((g * 0.5 + 0.5) * 255.0).astype(np.uint8), mode="L")
        up = np.asarray(im.resize((w, h), BICUBIC), dtype=np.float32) / 255.0 * 2.0 - 1.0
        acc += up * amp
        norm += amp
        amp *= 0.5
    return np.clip(acc / max(1e-5, norm), -1.0, 1.0)


def directional_streaks(h, w, seed, horizontal=False):
    if horizontal:
        s1 = smooth_fbm(48, w, seed, freqs=(6, 12, 24))
    else:
        s1 = smooth_fbm(h, 48, seed, freqs=(6, 12, 24))
    im = Image.fromarray(((s1 * 0.5 + 0.5) * 255.0).astype(np.uint8), mode="L")
    up = np.asarray(im.resize((w, h), BILINEAR), dtype=np.float32) / 255.0 * 2.0 - 1.0
    return np.clip(up, -1.0, 1.0)


def build_varied_hull_plates(h, w, seed=1977, scale=1.0, hatch_prob=0.22, var_amp=0.055):
    """
    Generate varied-aspect Star Wars durasteel hull plates (non-brick staggered
    layout), recessed dark seams, crisp top/bottom bevels, sparse service hatches,
    and fine fasteners. Returns (seam, bevel, plate_var, height, rivet).
    """
    seam = np.zeros((h, w), dtype=np.float32)
    bevel = np.zeros((h, w), dtype=np.float32)
    plate_var = np.zeros((h, w), dtype=np.float32)
    height = np.zeros((h, w), dtype=np.float32)
    rivet = np.zeros((h, w), dtype=np.float32)

    s_fac = max(0.35, float(scale) * (min(h, w) / 1024.0))
    seam_w = max(1, int(round(1.4 * s_fac)))

    def irregular_lines(total, min_st, max_st, s_off):
        r2 = np.random.default_rng(s_off)
        pts = [0]
        cur = 0
        lo = max(8, int(round(min_st * s_fac)))
        hi = max(lo + 4, int(round(max_st * s_fac)))
        while cur < total:
            cur += int(r2.integers(lo, hi + 1))
            if cur < total - lo // 2:
                pts.append(cur)
        pts.append(total)
        return pts

    y_cuts = irregular_lines(h, 36, 96, seed + 11)
    x_global = irregular_lines(w, 48, 128, seed + 23)

    for iy in range(len(y_cuts) - 1):
        y0, y1 = y_cuts[iy], y_cuts[iy + 1]
        brng = np.random.default_rng(seed + 100 + iy * 31)
        x_cuts = [0]
        cx = 0
        lo_x = max(10, int(round(42 * s_fac)))
        hi_x = max(lo_x + 6, int(round(124 * s_fac)))
        while cx < w:
            cx += int(brng.integers(lo_x, hi_x + 1))
            if cx < w - lo_x // 2:
                x_cuts.append(cx)
        x_cuts.append(w)

        seam[y0 : min(h, y0 + seam_w), :] = np.maximum(seam[y0 : min(h, y0 + seam_w), :], 1.0)
        if y0 + seam_w + 1 < h:
            bevel[y0 + seam_w : min(h, y0 + seam_w + 2), :] += 0.42
        if y0 >= 2:
            bevel[y0 - 2 : y0, :] -= 0.28

        for ix in range(len(x_cuts) - 1):
            x0, x1 = x_cuts[ix], x_cuts[ix + 1]
            v = float(brng.uniform(-var_amp, var_amp))
            plate_var[y0:y1, x0:x1] += v
            height[y0:y1, x0:x1] += v * 2.6

            seam[y0:y1, x0 : min(w, x0 + seam_w)] = np.maximum(
                seam[y0:y1, x0 : min(w, x0 + seam_w)], 0.92
            )
            if x0 + seam_w + 1 < w:
                bevel[y0:y1, x0 + seam_w : min(w, x0 + seam_w + 2)] += 0.36

            ph = y1 - y0
            pw = x1 - x0
            if ph >= int(32 * s_fac) and pw >= int(36 * s_fac):
                pad = max(3, int(round(5 * s_fac)))
                for ry in (y0 + pad, y1 - pad - 1):
                    for rx in (x0 + pad, x1 - pad - 1):
                        if 0 <= ry < h - 1 and 0 <= rx < w - 1:
                            rivet[ry : ry + 1, rx : rx + 1] = 1.0

            if brng.random() < hatch_prob and ph >= int(46 * s_fac) and pw >= int(52 * s_fac):
                hy0 = y0 + int(ph * 0.27)
                hy1 = y1 - int(ph * 0.27)
                hx0 = x0 + int(pw * 0.24)
                hx1 = x1 - int(pw * 0.24)
                height[hy0:hy1, hx0:hx1] -= 0.24
                plate_var[hy0:hy1, hx0:hx1] -= var_amp * 0.45
                seam[hy0 : hy0 + 1, hx0:hx1] = np.maximum(seam[hy0 : hy0 + 1, hx0:hx1], 0.80)
                seam[hy1 - 1 : hy1, hx0:hx1] = np.maximum(seam[hy1 - 1 : hy1, hx0:hx1], 0.80)
                seam[hy0:hy1, hx0 : hx0 + 1] = np.maximum(seam[hy0:hy1, hx0 : hx0 + 1], 0.80)
                seam[hy0:hy1, hx1 - 1 : hx1] = np.maximum(seam[hy0:hy1, hx1 - 1 : hx1], 0.80)

    # Secondary crisp micro-seams
    y2 = irregular_lines(h, 18, 42, seed + 503)
    for y0 in y2:
        seam[y0 : min(h, y0 + 1), :] = np.maximum(seam[y0 : min(h, y0 + 1), :], 0.50)
    for x0 in x_global:
        seam[:, x0 : min(w, x0 + 1)] = np.maximum(seam[:, x0 : min(w, x0 + 1)], 0.34)

    fine_n = smooth_fbm(h, w, seed + 709, freqs=(24, 48, 96))
    height = height - seam * 0.62 - rivet * 0.30 + fine_n * 0.12
    return (
        np.clip(seam, 0.0, 1.0),
        np.clip(bevel, -1.0, 1.0),
        np.clip(plate_var, -0.14, 0.14),
        height,
        rivet,
    )


def build_hex_solar_array(h, w, cell_px=12, seed=77):
    """
    Generate authentic Star Wars matte obsidian-charcoal hexagonal / fine-ribbed
    TIE solar collector cells. Returns (rgb_f32 [0..1], height_f32, rib_mask).
    """
    yy = np.arange(h, dtype=np.float32)[:, None]
    xx = np.arange(w, dtype=np.float32)[None, :]

    # Axial hex grid coordinates
    s = float(max(6, cell_px))
    q = (xx * (2.0 / 3.0)) / s
    r = (-xx / 3.0 + yy * (np.sqrt(3.0) / 3.0)) / s
    # Cube rounding
    cx = q
    cz = r
    cy = -cx - cz
    rx = np.round(cx)
    ry = np.round(cy)
    rz = np.round(cz)
    dx = np.abs(rx - cx)
    dy = np.abs(ry - cy)
    dz = np.abs(rz - cz)
    m_x = (dx > dy) & (dx > dz)
    m_y = (~m_x) & (dy > dz)
    rx = np.where(m_x, -ry - rz, rx)
    ry = np.where(m_y, -rx - rz, ry)
    rz = np.where(~(m_x | m_y), -rx - ry, rz)

    # Distance from hex cell center in hex metric (max(|dx|,|dy|,|dz|) -> 0.5 at edge)
    fx = np.abs(cx - rx)
    fy = np.abs(cy - ry)
    fz = np.abs(cz - rz)
    edge_d = np.maximum(np.maximum(fx, fy), fz)
    # Crisp hex border groove
    hex_rib = np.clip((edge_d - 0.39) / 0.11, 0.0, 1.0)

    # Fine vertical photovoltaic busbar micro-lines every ~cell_px//2
    micro_v = ((np.arange(w, dtype=np.int32)[None, :] % max(3, int(cell_px // 2))) == 0).astype(np.float32) * 0.45
    major_rib = (((np.arange(h, dtype=np.int32)[:, None] % (cell_px * 4)) < 2) |
                 ((np.arange(w, dtype=np.int32)[None, :] % (cell_px * 4)) < 2)).astype(np.float32)

    # Deterministic per-hex slight tonal variation
    h_hash = np.sin(rx * 12.9898 + rz * 78.233 + seed) * 43758.5453
    cell_var = (h_hash - np.floor(h_hash) - 0.5) * 0.032

    # Deep matte obsidian-charcoal (#161a20..#242a34) with subtle photovoltaic sheen
    base_r = 0.086 + cell_var - hex_rib * 0.036 - micro_v * 0.012 + major_rib * 0.018
    base_g = 0.095 + cell_var - hex_rib * 0.038 - micro_v * 0.013 + major_rib * 0.020
    base_b = 0.114 + cell_var * 1.1 - hex_rib * 0.042 - micro_v * 0.014 + major_rib * 0.022
    rgb = np.clip(np.stack([base_r, base_g, base_b], axis=2), 0.038, 0.19)
    height = -hex_rib * 0.42 - micro_v * 0.14 + major_rib * 0.38 + cell_var * 1.6
    rib = np.clip(np.maximum(hex_rib * 0.65, major_rib * 0.85), 0.0, 1.0)
    return rgb, height, rib


def sobel_normal_from_height(height, strength=3.0):
    hp = np.pad(height, 1, mode="wrap")
    gx = (
        (hp[:-2, 2:] + 2.0 * hp[1:-1, 2:] + hp[2:, 2:])
        - (hp[:-2, :-2] + 2.0 * hp[1:-1, :-2] + hp[2:, :-2])
    ) * 0.25
    gy = (
        (hp[2:, :-2] + 2.0 * hp[2:, 1:-1] + hp[2:, 2:])
        - (hp[:-2, :-2] + 2.0 * hp[:-2, 1:-1] + hp[:-2, 2:])
    ) * 0.25
    nx = -gx * strength
    ny = gy * strength
    nz = np.ones_like(height, dtype=np.float32)
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    rgb = np.stack([nx * inv_l * 0.5 + 0.5, ny * inv_l * 0.5 + 0.5, nz * inv_l * 0.5 + 0.5], axis=2)
    return np.clip(rgb * 255.0, 0.0, 255.0).astype(np.uint8)


def blend_normals_rnm(base_u8, det_u8, base_w=0.68, det_w=0.65):
    a = base_u8.astype(np.float32) / 255.0 * 2.0 - 1.0
    b = det_u8.astype(np.float32) / 255.0 * 2.0 - 1.0
    nx = a[:, :, 0] * base_w + b[:, :, 0] * det_w
    ny = a[:, :, 1] * base_w + b[:, :, 1] * det_w
    nz = np.maximum(0.25, a[:, :, 2] * 0.65 + b[:, :, 2] * 0.35)
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    out = np.stack([nx * inv_l * 0.5 + 0.5, ny * inv_l * 0.5 + 0.5, nz * inv_l * 0.5 + 0.5], axis=2)
    return np.clip(out * 255.0, 0.0, 255.0).astype(np.uint8)


def resize_f32(arr, size_wh, resample=BILINEAR):
    im = Image.fromarray(np.clip(arr * 255.0, 0.0, 255.0).astype(np.uint8), mode="L")
    return np.asarray(im.resize(size_wh, resample), dtype=np.float32) / 255.0


def dilate_rgb_islands(rgb_u8, active_mask, iters=3):
    """Push active UV island colors outward into black gutters to prevent mip bleed."""
    out = rgb_u8.copy()
    mask = active_mask.copy()
    for _ in range(iters):
        cur = out.copy()
        cur_m = mask.copy()
        acc = np.zeros(out.shape, dtype=np.float32)
        cnt = np.zeros(mask.shape, dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            sh_m = np.roll(np.roll(cur_m, dy, axis=0), dx, axis=1)
            sh_c = np.roll(np.roll(cur, dy, axis=0), dx, axis=1)
            acc += sh_c * sh_m[:, :, None]
            cnt += sh_m.astype(np.float32)
        fill = (~cur_m) & (cnt > 0.5)
        if not np.any(fill):
            break
        out[fill] = np.clip(acc[fill] / cnt[fill, None], 0.0, 255.0).astype(np.uint8)
        mask[fill] = True
    return out


def pack_orm(ao, rough, metal, size_wh):
    ao_s = resize_f32(np.clip(ao, 0.0, 1.0), size_wh, BILINEAR)
    r_s = resize_f32(np.clip(rough, 0.0, 1.0), size_wh, BILINEAR)
    m_s = resize_f32(np.clip(metal, 0.0, 1.0), size_wh, BILINEAR)
    return np.clip(np.stack([ao_s, r_s, m_s], axis=2) * 255.0, 0.0, 255.0).astype(np.uint8)


def log_result(rel, orig_kb, new_kb, bc_u8, orm_u8=None, note=""):
    orm_str = ""
    if orm_u8 is not None:
        orm_str = (
            f" orm=[{orm_u8[:,:,0].mean():.0f},{orm_u8[:,:,1].mean():.0f},{orm_u8[:,:,2].mean():.0f}]"
        )
    print(
        f"  OK {rel:34s} {orig_kb:7.1f}KB -> {new_kb:7.1f}KB | "
        f"bc_mean={bc_u8.mean():5.1f} std={bc_u8.std():4.1f} max={int(bc_u8.max()):3d}"
        f"{orm_str} {note}"
    )


# ---------------------------------------------------------------------------
# 1. Patch CIS-Shuttle BOGUS_EMI
# ---------------------------------------------------------------------------

def patch_cis_shuttle():
    rel = "assets/fotg/cis-shuttle.glb"
    path = os.path.join(OS_ROOT, rel)
    orig_kb = os.path.getsize(path) / 1024.0
    gltf, bb = parse_glb(path)
    mat = gltf["materials"][1]  # cis_shuttle_lights
    pbr = mat.setdefault("pbrMetallicRoughness", {})
    if "baseColorTexture" in pbr:
        del pbr["baseColorTexture"]
    pbr["baseColorFactor"] = [0.06, 0.06, 0.08, 1.0]
    pbr["metallicFactor"] = 0.15
    pbr["roughnessFactor"] = 0.28
    mat["emissiveFactor"] = [1.4, 1.25, 0.85]
    repack_glb(path, gltf, bb, {})
    new_kb = os.path.getsize(path) / 1024.0
    bc0 = np.asarray(load_embedded_image(gltf, bb, 0), dtype=np.uint8)
    log_result(rel, orig_kb, new_kb, bc0, note="[BOGUS_EMI stripped on cis_shuttle_lights]")


# ---------------------------------------------------------------------------
# 2. Imperial Interdictor (flat white 512px -> crisp 1024px Imperial hull)
# ---------------------------------------------------------------------------

def remaster_interdictor():
    rel = "assets/fotg/interdictor.glb"
    path = os.path.join(OS_ROOT, rel)
    orig_kb = os.path.getsize(path) / 1024.0
    gltf, bb = parse_glb(path)

    # img[0]=emi, img[1]=nrm, img[2]=mr, img[3]=bc
    emi_im = load_embedded_image(gltf, bb, 0)
    nrm_im = load_embedded_image(gltf, bb, 1)
    mr_im = load_embedded_image(gltf, bb, 2)
    bc_im = load_embedded_image(gltf, bb, 3)

    W, H = 1024, 1024
    bc0 = np.asarray(bc_im.resize((W, H), LANCZOS), dtype=np.float32) / 255.0
    mr0 = np.asarray(mr_im.resize((W, H), LANCZOS), dtype=np.float32) / 255.0
    nrm0 = np.asarray(nrm_im.resize((W, H), LANCZOS), dtype=np.uint8)

    # Existing MR map encodes structural panels/trench/grav-well landmarks!
    ao_hint = mr0[:, :, 0]
    rgh_hint = mr0[:, :, 1]
    lum0 = bc0.mean(axis=2)
    dark_bay = np.clip((0.55 - lum0) / 0.35, 0.0, 1.0)
    recess_hint = np.clip((0.88 - ao_hint) / 0.45, 0.0, 1.0)

    seam, bevel, pvar, height, rivet = build_varied_hull_plates(H, W, seed=418, scale=0.85, hatch_prob=0.25, var_amp=0.075)
    fbm = smooth_fbm(H, W, 419, freqs=(12, 24, 48, 96))

    # Imperial Star Destroyer cool battleship-grey (#86909c..#b8c2ce)
    hull_lum = 0.625 + pvar * 1.35 + (rgh_hint - 0.68) * 0.14 + fbm * 0.045 - recess_hint * 0.18
    hull_rgb = np.stack([hull_lum * 0.96, hull_lum * 0.99, hull_lum * 1.04], axis=2)

    # Recessed engine bays / dark superstructure trenches
    bay_rgb = np.stack([
        0.22 + pvar * 0.40 + fbm * 0.03,
        0.24 + pvar * 0.40 + fbm * 0.03,
        0.27 + pvar * 0.42 + fbm * 0.03,
    ], axis=2)

    out_bc = hull_rgb * (1.0 - dark_bay[:, :, None]) + bay_rgb * dark_bay[:, :, None]
    out_bc *= (1.0 - seam[:, :, None] * 0.42)
    out_bc += bevel[:, :, None] * 0.055
    out_bc *= (1.0 - rivet[:, :, None] * 0.25)
    out_bc_u8 = np.clip(out_bc * 255.0, 14.0, 200.0).astype(np.uint8)

    det_nrm = sobel_normal_from_height(height - recess_hint * 0.35, strength=3.4)
    out_nrm_u8 = blend_normals_rnm(nrm0, det_nrm, base_w=0.62, det_w=0.72)

    ao_out = np.clip(np.minimum(ao_hint, 0.98) * (1.0 - seam * 0.45) - dark_bay * 0.15, 0.40, 1.0)
    rough_out = np.clip(0.66 + pvar * 0.35 + seam * 0.14 - dark_bay * 0.12 + fbm * 0.05, 0.48, 0.86)
    metal_out = np.clip(0.30 + dark_bay * 0.24 + recess_hint * 0.10 - seam * 0.12, 0.18, 0.62)
    out_orm_u8 = pack_orm(ao_out, rough_out, metal_out, (512, 512))

    emi_arr = np.asarray(emi_im.resize((512, 512), LANCZOS), dtype=np.float32)
    emi_u8 = np.clip(np.where(emi_arr < 24.0, 0.0, emi_arr * 0.95), 0.0, 255.0).astype(np.uint8)

    repl = {
        gltf["images"][0]["bufferView"]: encode_jpeg(emi_u8, 88),
        gltf["images"][1]["bufferView"]: encode_jpeg(out_nrm_u8, 88),
        gltf["images"][2]["bufferView"]: encode_jpeg(out_orm_u8, 88),
        gltf["images"][3]["bufferView"]: encode_jpeg(out_bc_u8, 90),
    }
    for ii in range(4):
        gltf["images"][ii]["mimeType"] = "image/jpeg"
    mat = gltf["materials"][0]
    mat["pbrMetallicRoughness"]["metallicFactor"] = 1.0
    mat["pbrMetallicRoughness"]["roughnessFactor"] = 1.0
    mat["emissiveFactor"] = [1.0, 1.0, 1.0]
    strip_material_ext(mat, "KHR_materials_emissive_strength")

    repack_glb(path, gltf, bb, repl)
    log_result(rel, orig_kb, os.path.getsize(path) / 1024.0, out_bc_u8, out_orm_u8)


# ---------------------------------------------------------------------------
# 3. YT-1300 Millennium Falcon (washed-out white -> iconic weathered patchwork)
# ---------------------------------------------------------------------------

def remaster_yt1300():
    rel = "assets/fotg/yt1300.glb"
    path = os.path.join(OS_ROOT, rel)
    orig_kb = os.path.getsize(path) / 1024.0
    gltf, bb = parse_glb(path)

    bc_im = load_embedded_image(gltf, bb, 0)
    nrm_im = load_embedded_image(gltf, bb, 1)
    mr_im = load_embedded_image(gltf, bb, 2)
    emi_im = load_embedded_image(gltf, bb, 3)

    W, H = 1024, 1024
    bc0 = np.asarray(bc_im.resize((W, H), LANCZOS), dtype=np.float32) / 255.0
    bc_sharp = np.asarray(
        bc_im.resize((W, H), LANCZOS).filter(ImageFilter.UnsharpMask(radius=1.5, percent=130, threshold=2)),
        dtype=np.float32,
    ) / 255.0
    nrm0 = np.asarray(nrm_im.resize((W, H), LANCZOS), dtype=np.uint8)
    mr0 = np.asarray(mr_im.resize((W, H), LANCZOS), dtype=np.float32) / 255.0

    r, g, b = bc_sharp[:, :, 0], bc_sharp[:, :, 1], bc_sharp[:, :, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    redness = r - 0.5 * (g + b)
    orig_red = np.clip((redness - 0.06) / 0.10, 0.0, 1.0)
    dark_mech = np.clip((0.48 - lum) / 0.24, 0.0, 1.0) * (1.0 - orig_red)
    hull_mask = np.clip(1.0 - dark_mech - orig_red * 0.8, 0.0, 1.0)

    # Tame washed-out white (~0.75..1.0) to warm Corellian freighter off-white (~0.62..0.72)
    hull_warm = np.stack([
        bc_sharp[:, :, 0] * 0.84,
        bc_sharp[:, :, 1] * 0.825,
        bc_sharp[:, :, 2] * 0.79,
    ], axis=2)

    seam, bevel, pvar, height, rivet = build_varied_hull_plates(H, W, seed=1300, scale=0.88, hatch_prob=0.24, var_amp=0.068)

    # Iconic Falcon hull patchwork: subtle weathered crimson & cool blue-grey plates
    rng = np.random.default_rng(1301)
    gh, gw = 16, 16
    p_code = rng.random((gh, gw))
    yy = (np.arange(H) * gh // H)[:, None]
    xx = (np.arange(W) * gw // W)[None, :]
    patch_red = ((p_code[yy, xx] < 0.075).astype(np.float32)) * hull_mask * (lum > 0.62)
    patch_blu = (((p_code[yy, xx] >= 0.075) & (p_code[yy, xx] < 0.17)).astype(np.float32)) * hull_mask * (lum > 0.60)
    # Soften only slightly at boundaries so patches look painted on plates
    patch_red = np.asarray(Image.fromarray((patch_red * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    patch_blu = np.asarray(Image.fromarray((patch_blu * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0

    crimson_col = np.array([0.56, 0.23, 0.20], dtype=np.float32)[None, None, :]
    slate_col = np.array([0.48, 0.52, 0.56], dtype=np.float32)[None, None, :]
    out_bc = hull_warm * (1.0 - patch_red[:, :, None] * 0.58) + crimson_col * (patch_red[:, :, None] * 0.58)
    out_bc = out_bc * (1.0 - patch_blu[:, :, None] * 0.45) + slate_col * (patch_blu[:, :, None] * 0.45)

    # Deepen existing Falcon markings and dark mechanical bays
    red_rich = np.stack([
        np.clip(bc_sharp[:, :, 0] * 0.88 + 0.05, 0.35, 0.66),
        np.clip(bc_sharp[:, :, 1] * 0.62, 0.10, 0.26),
        np.clip(bc_sharp[:, :, 2] * 0.60, 0.09, 0.24),
    ], axis=2)
    out_bc = out_bc * (1.0 - orig_red[:, :, None]) + red_rich * orig_red[:, :, None]
    out_bc = out_bc * (1.0 - dark_mech[:, :, None]) + np.clip(bc_sharp * 0.86, 0.06, 0.52) * dark_mech[:, :, None]

    # Exhaust soot halo radiating around stern vents & dark bays + directional grime
    vent_glow = np.asarray(
        Image.fromarray((dark_mech * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(14.0)),
        dtype=np.float32,
    ) / 255.0
    fbm = smooth_fbm(H, W, 1302, freqs=(12, 24, 48, 96))
    streaks = directional_streaks(H, W, 1303, horizontal=False)
    soot = np.clip(vent_glow * 0.65 + np.clip(fbm * 0.45 + streaks * 0.35, 0.0, 1.0) * 0.50, 0.0, 1.0)

    out_bc *= (1.0 + pvar[:, :, None] * 1.15)
    out_bc *= (1.0 - seam[:, :, None] * 0.38)
    out_bc += bevel[:, :, None] * 0.048
    out_bc *= (1.0 - rivet[:, :, None] * 0.26)
    out_bc = out_bc * (1.0 - soot[:, :, None] * 0.26) + np.array([0.22, 0.20, 0.18], dtype=np.float32) * (soot[:, :, None] * 0.26)
    out_bc_u8 = np.clip(out_bc * 255.0, 12.0, 202.0).astype(np.uint8)

    det_nrm = sobel_normal_from_height(height, strength=3.3)
    out_nrm_u8 = blend_normals_rnm(nrm0, det_nrm, base_w=0.68, det_w=0.62)

    ao_out = np.clip(mr0[:, :, 0] * (1.0 - seam * 0.42) * (1.0 - soot * 0.18), 0.45, 1.0)
    rough_out = np.clip(0.68 + (mr0[:, :, 1] - 0.65) * 0.28 + soot * 0.14 + seam * 0.10 - dark_mech * 0.14, 0.48, 0.88)
    metal_out = np.clip(0.18 * (1.0 - dark_mech) + 0.54 * dark_mech - soot * 0.08, 0.12, 0.64)
    out_orm_u8 = pack_orm(ao_out, rough_out, metal_out, (512, 512))

    emi_arr = np.asarray(emi_im.resize((512, 512), LANCZOS), dtype=np.float32)
    emi_u8 = np.clip(np.where(emi_arr < 24.0, 0.0, emi_arr * 0.90), 0.0, 255.0).astype(np.uint8)

    repl = {
        gltf["images"][0]["bufferView"]: encode_jpeg(out_bc_u8, 90),
        gltf["images"][1]["bufferView"]: encode_jpeg(out_nrm_u8, 88),
        gltf["images"][2]["bufferView"]: encode_jpeg(out_orm_u8, 88),
        gltf["images"][3]["bufferView"]: encode_jpeg(emi_u8, 88),
    }
    for ii in range(4):
        gltf["images"][ii]["mimeType"] = "image/jpeg"
    mat = gltf["materials"][0]
    mat["pbrMetallicRoughness"]["metallicFactor"] = 1.0
    mat["pbrMetallicRoughness"]["roughnessFactor"] = 1.0
    mat["emissiveFactor"] = [1.0, 1.0, 1.0]

    repack_glb(path, gltf, bb, repl)
    log_result(rel, orig_kb, os.path.getsize(path) / 1024.0, out_bc_u8, out_orm_u8)


# ---------------------------------------------------------------------------
# 4. CIS Munificent Frigate (strip BOGUS_EMI + lift murky hull + add NRM & ORM)
# ---------------------------------------------------------------------------

def remaster_munificent():
    rel = "assets/fotg/munificent.glb"
    path = os.path.join(OS_ROOT, rel)
    orig_kb = os.path.getsize(path) / 1024.0
    gltf, bb = parse_glb(path)

    # Strip bogus emissive on BL_mat (mat[4]) first
    for m in gltf["materials"]:
        if "emissiveTexture" in m:
            del m["emissiveTexture"]
        if "emissiveFactor" in m:
            del m["emissiveFactor"]
        strip_material_ext(m, "KHR_materials_emissive_strength")

    # Material config: (img_idx, out_size, lift_base, lift_gain, rib_boost, add_cyan_emi)
    cfgs = [
        (0, 1024, 0.25, 1.65, 0.14, False),  # ArmorShape
        (1, 512,  0.14, 1.45, 0.10, False),  # EngineShape
        (2, 1024, 0.20, 1.75, 0.16, True),   # SuperstructureShape
        (3, 512,  0.22, 1.65, 0.14, False),  # WeaponsShape
        (4, 1024, 0.22, 1.65, 0.16, True),   # BL_mat (bridge/superstructure)
        (5, 1024, 0.18, 1.45, 0.14, False),  # Shields_Mat
        (6, 1024, 0.19, 1.45, 0.14, False),  # SecAr
    ]

    repl = {}
    bc_sample = None
    orm_sample = None

    for mi, sz, lift_base, lift_gain, rib_boost, add_cyan_emi in cfgs:
        im0 = load_embedded_image(gltf, bb, mi)
        arr = np.asarray(im0.resize((sz, sz), LANCZOS), dtype=np.float32) / 255.0
        sharp = np.asarray(
            im0.resize((sz, sz), LANCZOS).filter(ImageFilter.UnsharpMask(radius=1.4, percent=140, threshold=2)),
            dtype=np.float32,
        ) / 255.0
        r, g, b = sharp[:, :, 0], sharp[:, :, 1], sharp[:, :, 2]
        lum = 0.299 * r + 0.587 * g + 0.114 * b

        # Detect CIS blue heraldry, cyan bridge windows, and warm orange engine cores
        cis_blue = np.clip(((b - 0.5 * (r + g)) - 0.04) / 0.10, 0.0, 1.0)
        cyan_win = np.clip(((0.5 * (g + b) - r) - 0.08) / 0.14, 0.0, 1.0) * (lum > 0.18)
        warm_eng = np.clip(((r - b) - 0.12) / 0.16, 0.0, 1.0) * (lum > 0.22) if mi == 1 else np.zeros_like(lum)
        bright_rib = np.clip((lum - 0.24) / 0.28, 0.0, 1.0) * (1.0 - cis_blue) * (1.0 - cyan_win)

        # Lift dark murky charcoal -> crisp CIS slate-blue / armored steel plating
        lifted = np.clip(np.power(np.clip(lum, 0.0, 1.0), 0.72) * lift_gain * 0.52 + lift_base, 0.10, 0.76)
        hull_rgb = np.stack([
            lifted * 0.90 + bright_rib * rib_boost * 0.92,
            lifted * 0.96 + bright_rib * rib_boost * 0.97,
            lifted * 1.07 + bright_rib * rib_boost * 1.06,
        ], axis=2)

        # Clean CIS navy-blue stripes/emblem
        navy_l = np.clip(lifted * 1.10, 0.20, 0.62)
        blue_rgb = np.stack([navy_l * 0.36, navy_l * 0.48, navy_l * 1.05], axis=2)
        out_bc = hull_rgb * (1.0 - cis_blue[:, :, None]) + blue_rgb * cis_blue[:, :, None]

        # Preserve warm orange engine thruster cores on EngineShape
        if mi == 1:
            eng_col = np.stack([
                np.clip(r * 1.35 + 0.18, 0.45, 0.92),
                np.clip(g * 1.20 + 0.08, 0.25, 0.72),
                np.clip(b * 0.70, 0.05, 0.28),
            ], axis=2)
            out_bc = out_bc * (1.0 - warm_eng[:, :, None]) + eng_col * warm_eng[:, :, None]

        # Layer crisp staggered CIS armor plating, ribs & micro-seams
        seam, bevel, pvar, height, rivet = build_varied_hull_plates(
            sz, sz, seed=2000 + mi * 37, scale=0.82, hatch_prob=0.22, var_amp=0.065
        )
        fbm = smooth_fbm(sz, sz, 2100 + mi * 19, freqs=(12, 24, 48))

        out_bc *= (1.0 + pvar[:, :, None] * 1.15 + fbm[:, :, None] * 0.06)
        out_bc *= (1.0 - seam[:, :, None] * 0.42)
        out_bc += bevel[:, :, None] * 0.055
        out_bc *= (1.0 - rivet[:, :, None] * 0.24)

        # Crisp cyan micro-window highlights on bridge/superstructure
        if add_cyan_emi:
            win_col = np.array([0.48, 0.84, 0.96], dtype=np.float32)[None, None, :]
            out_bc = out_bc * (1.0 - cyan_win[:, :, None] * 0.85) + win_col * (cyan_win[:, :, None] * 0.85)

        out_bc_u8 = np.clip(out_bc * 255.0, 14.0, 200.0).astype(np.uint8)
        repl[gltf["images"][mi]["bufferView"]] = encode_jpeg(out_bc_u8, 88)
        gltf["images"][mi]["mimeType"] = "image/jpeg"

        # Derive Sobel Normal from original structural luminance + new hull plate relief
        det_h = height + lum * 0.85 + bright_rib * 0.35
        nrm_u8 = sobel_normal_from_height(det_h, strength=3.2)
        nrm_ti, _ = add_new_texture_image(gltf, repl, encode_jpeg(nrm_u8, 86), f"munificent_nrm_{mi}")

        # Calibrated ORM (512x512): R=AO, G=Roughness, B=Metallic
        ao = np.clip(0.95 - seam * 0.45 - np.clip(0.30 - lum, 0.0, 0.30) * 0.7, 0.42, 1.0)
        rough = np.clip(0.64 + pvar * 0.35 + seam * 0.14 - bright_rib * 0.08 - cis_blue * 0.06, 0.46, 0.84)
        metal = np.clip(0.36 + bright_rib * 0.10 - cis_blue * 0.14 - seam * 0.14, 0.18, 0.56)
        orm_u8 = pack_orm(ao, rough, metal, (512, 512))
        orm_ti, _ = add_new_texture_image(gltf, repl, encode_jpeg(orm_u8, 86), f"munificent_orm_{mi}")

        mat = gltf["materials"][mi]
        pbr = mat.setdefault("pbrMetallicRoughness", {})
        pbr["metallicFactor"] = 1.0
        pbr["roughnessFactor"] = 1.0
        pbr["metallicRoughnessTexture"] = {"index": orm_ti}
        mat["normalTexture"] = {"index": nrm_ti, "scale": 1.0}
        mat["occlusionTexture"] = {"index": orm_ti}

        # Faint dedicated cyan micro-window emissive ONLY on bridge/superstructure (distinct image!)
        if add_cyan_emi and float(cyan_win.mean()) > 0.0002:
            cw_512 = resize_f32((cyan_win > 0.25).astype(np.float32) * cyan_win, (512, 512), BILINEAR)
            emi_rgb = np.stack([cw_512 * 0.36, cw_512 * 0.82, cw_512 * 0.98], axis=2)
            emi_u8 = np.clip(emi_rgb * 255.0, 0.0, 255.0).astype(np.uint8)
            emi_ti, _ = add_new_texture_image(gltf, repl, encode_jpeg(emi_u8, 86), f"munificent_win_emi_{mi}")
            mat["emissiveTexture"] = {"index": emi_ti}
            mat["emissiveFactor"] = [0.75, 0.95, 1.10]

        if mi == 0:
            bc_sample = out_bc_u8
            orm_sample = orm_u8

    repack_glb(path, gltf, bb, repl)
    log_result(rel, orig_kb, os.path.getsize(path) / 1024.0, bc_sample, orm_sample, note="[7 mats + NRM/ORM, 0 BOGUS_EMI]")


# ---------------------------------------------------------------------------
# 5. Blown-out White Standard-UV GLBs: Nebulon-B, AT-AT, Lambda
# ---------------------------------------------------------------------------

def remaster_white_hull_glb(rel, bc_idx, nrm_idx, mr_idx, emi_idx, tone_rgb, seed,
                            plate_scale=0.9, metal_hull=0.22, rough_hull=0.66, grime_amt=0.14):
    path = os.path.join(OS_ROOT, rel)
    orig_kb = os.path.getsize(path) / 1024.0
    gltf, bb = parse_glb(path)

    bc_im = load_embedded_image(gltf, bb, bc_idx)
    nrm_im = load_embedded_image(gltf, bb, nrm_idx)
    mr_im = load_embedded_image(gltf, bb, mr_idx)
    emi_im = load_embedded_image(gltf, bb, emi_idx) if emi_idx is not None else None

    W, H = 1024, 1024
    bc_sharp = np.asarray(
        bc_im.resize((W, H), LANCZOS).filter(ImageFilter.UnsharpMask(radius=1.5, percent=135, threshold=2)),
        dtype=np.float32,
    ) / 255.0
    nrm0 = np.asarray(nrm_im.resize((W, H), LANCZOS), dtype=np.uint8)
    mr0 = np.asarray(mr_im.resize((W, H), LANCZOS), dtype=np.float32) / 255.0

    lum = 0.299 * bc_sharp[:, :, 0] + 0.587 * bc_sharp[:, :, 1] + 0.114 * bc_sharp[:, :, 2]
    dark_mask = np.clip((0.46 - lum) / 0.26, 0.0, 1.0)
    hull_mask = 1.0 - dark_mask

    # Softly compress top highlights so nothing clips near 255 while keeping crisp structural contrast
    bc_toned = np.stack([
        bc_sharp[:, :, 0] * tone_rgb[0],
        bc_sharp[:, :, 1] * tone_rgb[1],
        bc_sharp[:, :, 2] * tone_rgb[2],
    ], axis=2)
    # Gentle local contrast lift around midtones
    bc_blur = np.asarray(bc_im.resize((W, H), LANCZOS).filter(ImageFilter.GaussianBlur(8.0)), dtype=np.float32) / 255.0
    hp = (bc_sharp - bc_blur) * 0.45
    hull_base = np.clip(bc_toned + hp * 0.65, 0.06, 0.80)

    seam, bevel, pvar, height, rivet = build_varied_hull_plates(
        H, W, seed=seed, scale=plate_scale, hatch_prob=0.24, var_amp=0.072
    )
    fbm = smooth_fbm(H, W, seed + 7, freqs=(12, 24, 48, 96))
    streaks = directional_streaks(H, W, seed + 13, horizontal=False)
    grime = np.clip((fbm * 0.6 + streaks * 0.4) * 0.5 + 0.5, 0.0, 1.0)
    grime = np.clip((grime - 0.35) / 0.65, 0.0, 1.0)

    out_bc = hull_base * (1.0 + pvar[:, :, None] * 1.25)
    out_bc *= (1.0 - seam[:, :, None] * 0.40 * (0.5 + 0.5 * hull_mask[:, :, None]))
    out_bc += bevel[:, :, None] * 0.052 * hull_mask[:, :, None]
    out_bc *= (1.0 - rivet[:, :, None] * 0.26)
    out_bc = out_bc * (1.0 - grime[:, :, None] * grime_amt) + np.array([0.26, 0.25, 0.24], dtype=np.float32) * (grime[:, :, None] * grime_amt)
    out_bc_u8 = np.clip(out_bc * 255.0, 12.0, 202.0).astype(np.uint8)

    det_nrm = sobel_normal_from_height(height, strength=3.3)
    out_nrm_u8 = blend_normals_rnm(nrm0, det_nrm, base_w=0.68, det_w=0.62)

    ao_out = np.clip(mr0[:, :, 0] * (1.0 - seam * 0.44) * (1.0 - grime * 0.14), 0.45, 1.0)
    rough_out = np.clip(rough_hull + (mr0[:, :, 1] - 0.65) * 0.24 + seam * 0.12 + grime * 0.10 - dark_mask * 0.14, 0.46, 0.86)
    metal_out = np.clip(metal_hull * hull_mask + 0.48 * dark_mask - seam * 0.08, 0.14, 0.60)
    out_orm_u8 = pack_orm(ao_out, rough_out, metal_out, (512, 512))

    repl = {
        gltf["images"][bc_idx]["bufferView"]: encode_jpeg(out_bc_u8, 90),
        gltf["images"][nrm_idx]["bufferView"]: encode_jpeg(out_nrm_u8, 88),
        gltf["images"][mr_idx]["bufferView"]: encode_jpeg(out_orm_u8, 88),
    }
    for ii in (bc_idx, nrm_idx, mr_idx):
        gltf["images"][ii]["mimeType"] = "image/jpeg"
    if emi_im is not None:
        emi_arr = np.asarray(emi_im.resize((512, 512), LANCZOS), dtype=np.float32)
        emi_u8 = np.clip(np.where(emi_arr < 24.0, 0.0, emi_arr * 0.90), 0.0, 255.0).astype(np.uint8)
        repl[gltf["images"][emi_idx]["bufferView"]] = encode_jpeg(emi_u8, 88)
        gltf["images"][emi_idx]["mimeType"] = "image/jpeg"

    mat = gltf["materials"][0]
    mat["pbrMetallicRoughness"]["metallicFactor"] = 1.0
    mat["pbrMetallicRoughness"]["roughnessFactor"] = 1.0
    if "emissiveFactor" in mat:
        mat["emissiveFactor"] = [1.0, 1.0, 1.0]
    strip_material_ext(mat, "KHR_materials_emissive_strength")

    repack_glb(path, gltf, bb, repl)
    log_result(rel, orig_kb, os.path.getsize(path) / 1024.0, out_bc_u8, out_orm_u8)


# ---------------------------------------------------------------------------
# 6. UnifiedAtlas GLBs: Shield-Gate, Sentinel Shuttle, TIE Advanced
# ---------------------------------------------------------------------------

def remaster_unified_atlas_white(rel, seed, target_mid=0.61, tone=(0.98, 1.00, 1.02),
                                 rough_base=0.68, metal_base=0.30, atlas_sz=1024):
    """
    Remaster sparse-island UnifiedAtlas GLBs (shield-gate, sentinel_shuttle):
    operates strictly inside active UV islands, dilates 3px to kill black-gutter
    mip bleed, tames flat white into rich midtone Imperial hull paneling.
    """
    path = os.path.join(OS_ROOT, rel)
    orig_kb = os.path.getsize(path) / 1024.0
    gltf, bb = parse_glb(path)

    # 0=emit, 1=normal, 2=albedo, 3=orm
    emi_im = load_embedded_image(gltf, bb, 0)
    nrm_im = load_embedded_image(gltf, bb, 1)
    bc_im = load_embedded_image(gltf, bb, 2)
    mr_im = load_embedded_image(gltf, bb, 3)

    W, H = atlas_sz, atlas_sz
    bc0 = np.asarray(bc_im.resize((W, H), LANCZOS), dtype=np.float32) / 255.0
    nrm0 = np.asarray(nrm_im.resize((W, H), LANCZOS), dtype=np.uint8)
    mr0 = np.asarray(mr_im.resize((W, H), LANCZOS), dtype=np.float32) / 255.0

    # Active UV island mask (background has bc == 0 and mr == (255,0,0))
    active = (bc0.max(axis=2) > 0.025) | (mr0[:, :, 1] > 0.04) | (mr0[:, :, 2] > 0.04)
    lum = 0.299 * bc0[:, :, 0] + 0.587 * bc0[:, :, 1] + 0.114 * bc0[:, :, 2]
    dark_det = np.clip((0.36 - lum) / 0.22, 0.0, 1.0) * active

    # Fine-scale plating suited to packed UV islands
    seam, bevel, pvar, height, rivet = build_varied_hull_plates(
        H, W, seed=seed, scale=0.45, hatch_prob=0.18, var_amp=0.075
    )
    fbm = smooth_fbm(H, W, seed + 19, freqs=(24, 48, 96, 160))

    # Map bright flat island luminance (0.55..0.95) into rich calibrated midtone (~0.52..0.72)
    act_p50 = float(np.percentile(lum[active & (lum > 0.30)], 50)) if np.any(active & (lum > 0.30)) else 0.72
    scale_gain = target_mid / max(0.35, act_p50)
    base_toned = np.stack([
        bc0[:, :, 0] * scale_gain * tone[0],
        bc0[:, :, 1] * scale_gain * tone[1],
        bc0[:, :, 2] * scale_gain * tone[2],
    ], axis=2)

    out_bc = base_toned * (1.0 + pvar[:, :, None] * 1.30 + fbm[:, :, None] * 0.075)
    out_bc *= (1.0 - seam[:, :, None] * 0.36)
    out_bc += bevel[:, :, None] * 0.045
    out_bc *= (1.0 - rivet[:, :, None] * 0.22)
    # Preserve dark recesses cleanly
    out_bc = out_bc * (1.0 - dark_det[:, :, None] * 0.55) + np.clip(bc0 * 0.85, 0.05, 0.35) * (dark_det[:, :, None] * 0.55)
    out_bc_u8 = np.clip(out_bc * 255.0, 10.0, 200.0).astype(np.uint8)
    out_bc_u8[~active] = 0
    out_bc_u8 = dilate_rgb_islands(out_bc_u8, active, iters=3)

    det_nrm = sobel_normal_from_height(height, strength=3.0)
    out_nrm_u8 = blend_normals_rnm(nrm0, det_nrm, base_w=0.68, det_w=0.58)
    out_nrm_u8[~active] = np.array([128, 128, 255], dtype=np.uint8)
    out_nrm_u8 = dilate_rgb_islands(out_nrm_u8, active, iters=2)

    ao = np.clip(0.96 - seam * 0.40 - dark_det * 0.22, 0.44, 1.0)
    rough = np.clip(rough_base + pvar * 0.38 + seam * 0.12 - dark_det * 0.10 + fbm * 0.05, 0.48, 0.86)
    metal = np.clip(metal_base + dark_det * 0.22 - seam * 0.10 + pvar * 0.15, 0.18, 0.62)
    orm_full = np.clip(np.stack([ao, rough, metal], axis=2) * 255.0, 0.0, 255.0).astype(np.uint8)
    orm_full[~active] = np.array([255, int(rough_base * 255), int(metal_base * 255)], dtype=np.uint8)
    orm_full = dilate_rgb_islands(orm_full, active, iters=2)
    out_orm_u8 = np.asarray(Image.fromarray(orm_full).resize((1024, 1024), BILINEAR), dtype=np.uint8)

    emi_arr = np.asarray(emi_im.resize((1024, 1024), LANCZOS), dtype=np.float32)
    emi_u8 = np.clip(np.where(emi_arr < 24.0, 0.0, emi_arr * 0.90), 0.0, 255.0).astype(np.uint8)

    repl = {
        gltf["images"][0]["bufferView"]: encode_jpeg(emi_u8, 86),
        gltf["images"][1]["bufferView"]: encode_jpeg(out_nrm_u8, 88),
        gltf["images"][2]["bufferView"]: encode_jpeg(out_bc_u8, 90),
        gltf["images"][3]["bufferView"]: encode_jpeg(out_orm_u8, 88),
    }
    for ii in range(4):
        gltf["images"][ii]["mimeType"] = "image/jpeg"
    mat = gltf["materials"][0]
    mat["pbrMetallicRoughness"]["metallicFactor"] = 1.0
    mat["pbrMetallicRoughness"]["roughnessFactor"] = 1.0
    mat["occlusionTexture"] = {"index": ensure_texture_for_image(gltf, 3)}
    mat["emissiveFactor"] = [1.0, 1.0, 1.0]

    repack_glb(path, gltf, bb, repl)
    act_vals = out_bc_u8[active]
    log_result(rel, orig_kb, os.path.getsize(path) / 1024.0, act_vals, out_orm_u8, note="[active UV stats]")


def remaster_tie_advanced():
    """
    Fix blotchy mottled noise on Darth Vader's TIE Advanced x1 (UnifiedAtlas):
    de-mottle frames into crisp matte Imperial blue-grey durasteel plating, and
    rebuild dark solar islands as deep obsidian hex solar wings.
    """
    rel = "assets/fotg/tie_advanced.glb"
    path = os.path.join(OS_ROOT, rel)
    orig_kb = os.path.getsize(path) / 1024.0
    gltf, bb = parse_glb(path)

    emi_im = load_embedded_image(gltf, bb, 0)
    nrm_im = load_embedded_image(gltf, bb, 1)
    bc_im = load_embedded_image(gltf, bb, 2)
    mr_im = load_embedded_image(gltf, bb, 3)

    W, H = 2048, 2048
    bc0 = np.asarray(bc_im.resize((W, H), LANCZOS), dtype=np.float32) / 255.0
    nrm0 = np.asarray(nrm_im.resize((W, H), LANCZOS), dtype=np.uint8)
    mr0 = np.asarray(mr_im.resize((W, H), LANCZOS), dtype=np.float32) / 255.0

    active = (bc0.max(axis=2) > 0.025) | (mr0[:, :, 1] > 0.04) | (mr0[:, :, 2] > 0.04)
    lum = 0.299 * bc0[:, :, 0] + 0.587 * bc0[:, :, 1] + 0.114 * bc0[:, :, 2]

    # Separate dark solar collector islands vs mottled grey frame/hull islands using
    # BOTH albedo lum and original ORM metallic channel (solar: lum<0.14 & mr.B<0.12)
    lum = 0.299 * bc0[:, :, 0] + 0.587 * bc0[:, :, 1] + 0.114 * bc0[:, :, 2]
    solar_raw = ((lum < 0.145) & (mr0[:, :, 2] < 0.135) & active).astype(np.float32)
    solar_w = np.asarray(
        Image.fromarray((solar_raw * 255.0).astype(np.uint8)).filter(ImageFilter.MedianFilter(5)),
        dtype=np.float32,
    ) / 255.0
    solar_w = np.clip(solar_w, 0.0, 1.0) * active
    hull_w = (1.0 - solar_w) * active

    # Crisp blotch-free matte Imperial TIE blue-grey durasteel hull (#687688..#94a3b5)
    # Completely discard mottled perlin clouds from bc0; drive clean plating relief instead!
    seam, bevel, pvar, pheight, rivet = build_varied_hull_plates(
        H, W, seed=501, scale=0.44, hatch_prob=0.18, var_amp=0.055
    )
    hull_lum = np.clip(0.515 + pvar * 1.20, 0.38, 0.66)
    hull_rgb = np.stack([hull_lum * 0.90, hull_lum * 0.96, hull_lum * 1.07], axis=2)
    hull_rgb *= (1.0 - seam[:, :, None] * 0.40)
    hull_rgb += bevel[:, :, None] * 0.048
    hull_rgb *= (1.0 - rivet[:, :, None] * 0.24)

    # Deep obsidian hex solar wings
    solar_rgb, sheight, srib = build_hex_solar_array(H, W, cell_px=10, seed=502)

    out_bc = hull_rgb * hull_w[:, :, None] + solar_rgb * solar_w[:, :, None]
    out_bc_u8 = np.clip(out_bc * 255.0, 10.0, 198.0).astype(np.uint8)
    out_bc_u8[~active] = 0
    out_bc_u8 = dilate_rgb_islands(out_bc_u8, active, iters=3)

    comb_h = pheight * hull_w + sheight * solar_w
    det_nrm = sobel_normal_from_height(comb_h, strength=3.2)
    out_nrm_u8 = blend_normals_rnm(nrm0, det_nrm, base_w=0.60, det_w=0.72)
    out_nrm_u8[~active] = np.array([128, 128, 255], dtype=np.uint8)
    out_nrm_u8 = dilate_rgb_islands(out_nrm_u8, active, iters=2)

    ao = np.clip(0.96 - seam * 0.38 * hull_w - srib * 0.25 * solar_w, 0.46, 1.0)
    rough = np.clip((0.62 + pvar * 0.26 + seam * 0.12) * hull_w + (0.41 + srib * 0.12) * solar_w, 0.34, 0.80)
    metal = np.clip((0.36 + pvar * 0.14 - seam * 0.10) * hull_w + (0.26 - srib * 0.06) * solar_w, 0.18, 0.50)
    orm_full = np.clip(np.stack([ao, rough, metal], axis=2) * 255.0, 0.0, 255.0).astype(np.uint8)
    orm_full[~active] = np.array([255, 148, 86], dtype=np.uint8)
    orm_full = dilate_rgb_islands(orm_full, active, iters=2)
    out_orm_u8 = np.asarray(Image.fromarray(orm_full).resize((1024, 1024), BILINEAR), dtype=np.uint8)

    emi_arr = np.asarray(emi_im.resize((1024, 1024), LANCZOS), dtype=np.float32)
    emi_u8 = np.clip(np.where(emi_arr < 24.0, 0.0, emi_arr * 0.90), 0.0, 255.0).astype(np.uint8)

    repl = {
        gltf["images"][0]["bufferView"]: encode_jpeg(emi_u8, 86),
        gltf["images"][1]["bufferView"]: encode_jpeg(out_nrm_u8, 88),
        gltf["images"][2]["bufferView"]: encode_jpeg(out_bc_u8, 90),
        gltf["images"][3]["bufferView"]: encode_jpeg(out_orm_u8, 88),
    }
    for ii in range(4):
        gltf["images"][ii]["mimeType"] = "image/jpeg"
    mat = gltf["materials"][0]
    mat["pbrMetallicRoughness"]["metallicFactor"] = 1.0
    mat["pbrMetallicRoughness"]["roughnessFactor"] = 1.0
    mat["occlusionTexture"] = {"index": ensure_texture_for_image(gltf, 3)}
    mat["emissiveFactor"] = [1.0, 1.0, 1.0]

    repack_glb(path, gltf, bb, repl)
    log_result(rel, orig_kb, os.path.getsize(path) / 1024.0, out_bc_u8[active], out_orm_u8, note="[de-mottled blue-grey + hex solar]")


# ---------------------------------------------------------------------------
# 7. Death Star II (triplanar UVs + Battleship-Grey PBR plating, lattice intact!)
# ---------------------------------------------------------------------------

def _read_accessor_f32(gltf, bin_bytes, acc_idx):
    acc = gltf["accessors"][acc_idx]
    bv = gltf["bufferViews"][acc["bufferView"]]
    off = int(bv.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
    cnt = acc["count"]
    ncomp = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[acc["type"]]
    arr = np.frombuffer(bin_bytes, dtype=np.float32, count=cnt * ncomp, offset=off)
    return arr.reshape((cnt, ncomp))


def remaster_death_star_ii():
    """
    Tame blown-out flat white Death Star II while preserving 100% of the
    71,598-tri superstructure lattice, dish, trench, and cool/warm city lights.
    Adds seamless triplanar TEXCOORD_0 + shared 1024px Battleship-Grey Death Star
    hull plating (BC + Sobel Normal + calibrated ORM) to all 6 hull/lattice mats.
    """
    rel = "assets/fotg/death_star_ii.glb"
    path = os.path.join(OS_ROOT, rel)
    orig_kb = os.path.getsize(path) / 1024.0
    gltf, bb = parse_glb(path)

    # Build crisp seamless 1024x1024 Death Star II hull greeble plating texture
    W, H = 1024, 1024
    seam, bevel, pvar, height, rivet = build_varied_hull_plates(
        H, W, seed=1983, scale=0.72, hatch_prob=0.34, var_amp=0.095
    )
    # Add fine secondary grid trenches characteristic of Death Star surface city blocks
    yy = np.arange(H, dtype=np.int32)[:, None]
    xx = np.arange(W, dtype=np.int32)[None, :]
    trench = (((yy % 128) < 4) | ((xx % 128) < 4)).astype(np.float32) * 0.55
    fbm = smooth_fbm(H, W, 1984, freqs=(16, 32, 64, 128))

    # Neutral mid-bright steel plating (~165-196 sRGB) so per-material baseColorFactor scales cleanly
    lum = 0.72 + pvar * 1.45 + fbm * 0.05 - trench * 0.22
    bc_rgb = np.stack([lum * 0.96, lum * 0.99, lum * 1.04], axis=2)
    bc_rgb *= (1.0 - seam[:, :, None] * 0.46)
    bc_rgb += bevel[:, :, None] * 0.06
    bc_rgb *= (1.0 - rivet[:, :, None] * 0.28)
    bc_u8 = np.clip(bc_rgb * 255.0, 22.0, 202.0).astype(np.uint8)

    nrm_u8 = sobel_normal_from_height(height - trench * 0.65, strength=3.6)
    ao = np.clip(0.96 - seam * 0.48 - trench * 0.30, 0.35, 1.0)
    rough = np.clip(0.66 + pvar * 0.35 + seam * 0.14 + trench * 0.12, 0.50, 0.86)
    metal = np.clip(0.32 + pvar * 0.14 - seam * 0.12, 0.20, 0.48)
    orm_u8 = pack_orm(ao, rough, metal, (512, 512))

    repl = {}
    bc_ti, _ = add_new_texture_image(gltf, repl, encode_jpeg(bc_u8, 90), "ds2_hull_bc")
    nrm_ti, _ = add_new_texture_image(gltf, repl, encode_jpeg(nrm_u8, 88), "ds2_hull_nrm")
    orm_ti, _ = add_new_texture_image(gltf, repl, encode_jpeg(orm_u8, 86), "ds2_hull_orm")

    # Calibrated LINEAR baseColorFactors for all 9 materials (taming 0.76 linear blown-out white!)
    # Effective linear = bcf * sRGB_to_linear(bc_u8 ~ 0.68 -> ~0.42 linear)
    # Wait: with bc_u8 ~ 172/255 (~0.42 linear), bcf=0.72 gives ~0.30 linear (~150 sRGB)!
    # That yields crisp Imperial battleship-grey (~145-182 sRGB) with zero blowout!
    textured_mat_bcf = {
        "DS2_Armor":       [0.74, 0.77, 0.82, 1.0],  # Iconic Imperial light battleship-grey
        "DS2_SurfaceCity": [0.58, 0.62, 0.67, 1.0],  # Midtone city greeble layer
        "DS2_Dish":        [0.54, 0.58, 0.64, 1.0],  # Superlaser concave dish steel
        "DS2_ArmorDark":   [0.42, 0.46, 0.52, 1.0],  # Darker contrast armor plates
        "DS2_Skeleton":    [0.48, 0.52, 0.58, 1.0],  # Exposed superstructure lattice girders
        "DS2_Trench":      [0.24, 0.27, 0.32, 1.0],  # Shadowed equatorial trench
    }

    textured_mat_indices = set()
    for mi, m in enumerate(gltf["materials"]):
        mname = m.get("name", "")
        pbr = m.setdefault("pbrMetallicRoughness", {})
        if mname in textured_mat_bcf:
            textured_mat_indices.add(mi)
            pbr["baseColorFactor"] = textured_mat_bcf[mname]
            pbr["baseColorTexture"] = {"index": bc_ti}
            pbr["metallicRoughnessTexture"] = {"index": orm_ti}
            pbr["metallicFactor"] = 1.0
            pbr["roughnessFactor"] = 1.0
            m["normalTexture"] = {"index": nrm_ti, "scale": 1.15}
            m["occlusionTexture"] = {"index": orm_ti}
        elif mname == "DS2_InnerCore":
            pbr["baseColorFactor"] = [0.06, 0.075, 0.10, 1.0]
            pbr["metallicFactor"] = 0.28
            pbr["roughnessFactor"] = 0.82
        # DS2_LightsCool and DS2_LightsWarm left untouched!

    # Compute seamless triplanar/box-projected TEXCOORD_0 for textured meshes
    bvs = gltf["bufferViews"]
    accs = gltf["accessors"]
    tile_inv = 1.0 / 72.0  # crisp plating scale across r=380 sphere

    for mesh in gltf["meshes"]:
        for prim in mesh["primitives"]:
            if prim.get("material") not in textured_mat_indices:
                continue
            attrs = prim["attributes"]
            if "TEXCOORD_0" in attrs:
                continue
            pos = _read_accessor_f32(gltf, bb, attrs["POSITION"])
            nrm = _read_accessor_f32(gltf, bb, attrs["NORMAL"])
            an = np.abs(nrm)
            # Dominant normal axis projection (zero polar stretching!)
            dom_x = (an[:, 0] >= an[:, 1]) & (an[:, 0] >= an[:, 2])
            dom_y = (~dom_x) & (an[:, 1] >= an[:, 2])
            uv = np.empty((len(pos), 2), dtype=np.float32)
            # X-dominant -> (z, y)
            uv[dom_x, 0] = pos[dom_x, 2] * tile_inv
            uv[dom_x, 1] = pos[dom_x, 1] * tile_inv
            # Y-dominant -> (x, z)
            uv[dom_y, 0] = pos[dom_y, 0] * tile_inv
            uv[dom_y, 1] = pos[dom_y, 2] * tile_inv
            # Z-dominant -> (x, y)
            dom_z = ~(dom_x | dom_y)
            uv[dom_z, 0] = pos[dom_z, 0] * tile_inv
            uv[dom_z, 1] = pos[dom_z, 1] * tile_inv

            uv_bytes = np.ascontiguousarray(uv, dtype=np.float32).tobytes()
            bvi = len(bvs)
            bvs.append({"buffer": 0, "byteOffset": 0, "byteLength": len(uv_bytes), "target": 34962})
            repl[bvi] = uv_bytes

            ai = len(accs)
            accs.append(
                {
                    "bufferView": bvi,
                    "componentType": 5126,
                    "count": len(uv),
                    "type": "VEC2",
                    "min": [float(uv[:, 0].min()), float(uv[:, 1].min())],
                    "max": [float(uv[:, 0].max()), float(uv[:, 1].max())],
                }
            )
            attrs["TEXCOORD_0"] = ai

    repack_glb(path, gltf, bb, repl)
    log_result(rel, orig_kb, os.path.getsize(path) / 1024.0, bc_u8, orm_u8, note="[triplanar UVs + lattice preserved]")


# ---------------------------------------------------------------------------
# 8. First Order TIE & TIE Interceptor (obsidian hex solar + slate frames + crimson)
# ---------------------------------------------------------------------------

def remaster_fo_tie():
    rel = "assets/og/fo_tie.glb"
    path = os.path.join(OS_ROOT, rel)
    orig_kb = os.path.getsize(path) / 1024.0
    gltf, bb = parse_glb(path)

    bc_im = load_embedded_image(gltf, bb, 0)
    W, H = 1024, 1024
    bc0 = np.asarray(bc_im.resize((W, H), LANCZOS), dtype=np.float32) / 255.0
    r, g, b = bc0[:, :, 0], bc0[:, :, 1], bc0[:, :, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    red_exc = r - 0.5 * (g + b)

    yy = np.arange(H, dtype=np.float32)[:, None] / H
    xx = np.arange(W, dtype=np.float32)[None, :] / W

    # Identify exact noisy white-grey hexagonal solar cell wedges on right side (excluding red box & bottom-right viewport)
    in_wing_box = (xx > 0.50) & (yy > 0.12) & (yy < 0.72)
    red_mark = np.clip((red_exc - 0.10) / 0.12, 0.0, 1.0)
    solar_mask = np.clip((lum - 0.28) / 0.14, 0.0, 1.0) * in_wing_box.astype(np.float32) * (1.0 - red_mark)
    # Softly clean tiny isolated pixels in solar mask
    solar_mask = np.asarray(
        Image.fromarray((solar_mask * 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(3)),
        dtype=np.float32,
    ) / 255.0

    # Struts / wing borders immediately framing the solar wedges (dark border inside wing box)
    wing_border = in_wing_box.astype(np.float32) * (1.0 - solar_mask) * (1.0 - red_mark)
    # Bottom-right viewport hatch & cockpit frame
    viewport_box = (xx > 0.74) & (yy > 0.74)
    # Main fuselage & cockpit pod
    frame_mask = np.clip(1.0 - solar_mask - red_mark, 0.0, 1.0)

    seam, bevel, pvar, pheight, rivet = build_varied_hull_plates(H, W, seed=701, scale=0.68, hatch_prob=0.18, var_amp=0.055)
    solar_rgb, sheight, srib = build_hex_solar_array(H, W, cell_px=10, seed=702)

    # Crisp satin slate-grey frames (#687280..#98a2b0) contrasting cleanly with obsidian solar arrays
    # Lift dark charcoal hull plates while retaining engraved mechanical panel details from bc0
    lum_struct = np.clip(lum * 2.2, 0.0, 0.72)
    pod_lum = np.clip(0.36 + lum_struct * 0.40 + pvar * 0.95, 0.24, 0.68)
    strut_lum = np.clip(0.56 + lum_struct * 0.22 + pvar * 0.72, 0.44, 0.74)
    vp_lum = np.clip(0.38 + lum * 0.50 + pvar * 0.52, 0.18, 0.72)

    frame_lum = pod_lum * (1.0 - wing_border * 0.75) + strut_lum * (wing_border * 0.75)
    frame_lum = np.where(viewport_box, vp_lum, frame_lum)
    frame_rgb = np.stack([frame_lum * 0.94, frame_lum * 0.98, frame_lum * 1.05], axis=2)
    frame_rgb *= (1.0 - seam[:, :, None] * 0.36)
    frame_rgb += bevel[:, :, None] * 0.045
    frame_rgb *= (1.0 - rivet[:, :, None] * 0.22)

    # Vibrant First Order crimson accent panel
    crimson_rgb = np.stack([
        np.full((H, W), 0.76, dtype=np.float32) + pvar * 0.4,
        np.full((H, W), 0.12, dtype=np.float32),
        np.full((H, W), 0.14, dtype=np.float32),
    ], axis=2)

    out_bc = (
        frame_rgb * frame_mask[:, :, None]
        + solar_rgb * solar_mask[:, :, None]
        + crimson_rgb * red_mark[:, :, None]
    )
    out_bc_u8 = np.clip(out_bc * 255.0, 10.0, 206.0).astype(np.uint8)

    # Normal map from combined solar hex relief + fuselage plating + original baked lines
    comb_h = (pheight + lum * 0.75) * frame_mask + sheight * solar_mask
    nrm_u8 = sobel_normal_from_height(comb_h, strength=3.3)

    # Calibrated ORM (512x512)
    ao = np.clip(0.96 - seam * 0.38 * frame_mask - srib * 0.28 * solar_mask, 0.44, 1.0)
    rough = np.clip((0.54 + pvar * 0.24 + seam * 0.10) * frame_mask + (0.42 + srib * 0.12) * solar_mask + 0.44 * red_mark, 0.34, 0.76)
    metal = np.clip((0.40 + wing_border * 0.08 - seam * 0.10) * frame_mask + (0.28 - srib * 0.06) * solar_mask + 0.34 * red_mark, 0.18, 0.56)
    orm_u8 = pack_orm(ao, rough, metal, (512, 512))

    repl = {gltf["images"][0]["bufferView"]: encode_jpeg(out_bc_u8, 90)}
    gltf["images"][0]["mimeType"] = "image/jpeg"
    nrm_ti, _ = add_new_texture_image(gltf, repl, encode_jpeg(nrm_u8, 88), "fo_tie_nrm")
    orm_ti, _ = add_new_texture_image(gltf, repl, encode_jpeg(orm_u8, 88), "fo_tie_orm")

    mat = gltf["materials"][0]
    pbr = mat["pbrMetallicRoughness"]
    pbr["metallicFactor"] = 1.0
    pbr["roughnessFactor"] = 1.0
    pbr["metallicRoughnessTexture"] = {"index": orm_ti}
    mat["normalTexture"] = {"index": nrm_ti, "scale": 1.0}
    mat["occlusionTexture"] = {"index": orm_ti}
    strip_material_ext(mat, "KHR_materials_specular")

    repack_glb(path, gltf, bb, repl)
    log_result(rel, orig_kb, os.path.getsize(path) / 1024.0, out_bc_u8, orm_u8)


def remaster_fo_tie_interceptor():
    rel = "assets/og/fo_tie_interceptor.glb"
    path = os.path.join(OS_ROOT, rel)
    orig_kb = os.path.getsize(path) / 1024.0
    gltf, bb = parse_glb(path)

    bc_im = load_embedded_image(gltf, bb, 0)
    W, H = 1024, 1024
    bc0 = np.asarray(bc_im.resize((W, H), LANCZOS), dtype=np.float32) / 255.0
    lum = 0.299 * bc0[:, :, 0] + 0.587 * bc0[:, :, 1] + 0.114 * bc0[:, :, 2]

    # Noisy bright grey-white solar wedges in middle wing layout (lum > 0.22)
    solar_mask = np.clip((lum - 0.20) / 0.12, 0.0, 1.0)
    solar_mask = np.asarray(
        Image.fromarray((solar_mask * 255).astype(np.uint8)).filter(ImageFilter.MedianFilter(3)),
        dtype=np.float32,
    ) / 255.0
    frame_mask = 1.0 - solar_mask

    seam, bevel, pvar, pheight, rivet = build_varied_hull_plates(H, W, seed=711, scale=0.68, hatch_prob=0.18, var_amp=0.058)
    solar_rgb, sheight, srib = build_hex_solar_array(H, W, cell_px=10, seed=712)

    # Lift dark wing frames & cockpit fuselage into crisp satin slate-grey (#4c5462..#8c96a4)
    # Detect edge frame border immediately around solar wedges for bright satin slate-grey struts
    solar_dil = np.asarray(
        Image.fromarray((solar_mask * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(25)),
        dtype=np.float32,
    ) / 255.0
    strut_ring = np.clip(solar_dil - solar_mask, 0.0, 1.0)

    lum_det = np.clip(lum * 3.8, 0.0, 0.55)
    base_lum = np.clip(0.32 + lum_det * 0.40 + strut_ring * 0.18 + pvar * 1.0, 0.20, 0.68)
    frame_rgb = np.stack([base_lum * 0.94, base_lum * 0.98, base_lum * 1.05], axis=2)
    frame_rgb *= (1.0 - seam[:, :, None] * 0.36)
    frame_rgb += bevel[:, :, None] * 0.048
    frame_rgb *= (1.0 - rivet[:, :, None] * 0.24)

    # First Order Special Forces / Interceptor vibrant crimson trim markings
    yy = np.arange(H, dtype=np.float32)[:, None] / H
    xx = np.arange(W, dtype=np.float32)[None, :] / W
    crimson_col = np.stack([
        np.clip(0.76 + pvar * 0.5, 0.64, 0.84),
        np.clip(0.11 + pvar * 0.15, 0.07, 0.16),
        np.clip(0.13 + pvar * 0.15, 0.08, 0.18),
    ], axis=2)

    # Wing dagger crimson stripe trim on mat[1] (Interceptor wings)
    wing_crimson = (
        ((yy > 0.06) & (yy < 0.13)) | ((yy > 0.86) & (yy < 0.93))
    ).astype(np.float32) * frame_mask
    out_wing = frame_rgb * frame_mask[:, :, None] + solar_rgb * solar_mask[:, :, None]
    out_wing = out_wing * (1.0 - wing_crimson[:, :, None] * 0.88) + crimson_col * (wing_crimson[:, :, None] * 0.88)
    out_wing_u8 = np.clip(out_wing * 255.0, 10.0, 208.0).astype(np.uint8)

    # Elite Special Forces crimson cockpit/pod livery on mat[0] (IMP_TIE_FIGHTER_FO_ELITE_diff)
    elite_crimson = (
        ((xx > 0.12) & (xx < 0.24)) | ((xx > 0.76) & (xx < 0.88)) | ((yy > 0.44) & (yy < 0.56))
    ).astype(np.float32) * frame_mask
    out_elite = frame_rgb * frame_mask[:, :, None] + solar_rgb * solar_mask[:, :, None]
    out_elite = out_elite * (1.0 - elite_crimson[:, :, None] * 0.90) + crimson_col * (elite_crimson[:, :, None] * 0.90)
    out_elite_u8 = np.clip(out_elite * 255.0, 10.0, 208.0).astype(np.uint8)

    comb_h = (pheight + lum * 0.85) * frame_mask + sheight * solar_mask
    nrm_u8 = sobel_normal_from_height(comb_h, strength=3.3)

    ao = np.clip(0.96 - seam * 0.38 * frame_mask - srib * 0.28 * solar_mask, 0.44, 1.0)
    rough = np.clip((0.52 + pvar * 0.22 + seam * 0.10) * frame_mask + (0.41 + srib * 0.12) * solar_mask, 0.34, 0.74)
    metal = np.clip((0.40 + strut_ring * 0.08 - seam * 0.10) * frame_mask + (0.28 - srib * 0.06) * solar_mask, 0.18, 0.56)
    orm_u8 = pack_orm(ao, rough, metal, (512, 512))

    # Replace img[0] with wing texture; add dedicated elite pod texture + shared normal + ORM
    repl = {gltf["images"][0]["bufferView"]: encode_jpeg(out_wing_u8, 90)}
    gltf["images"][0]["mimeType"] = "image/jpeg"
    elite_ti, _ = add_new_texture_image(gltf, repl, encode_jpeg(out_elite_u8, 90), "fo_tie_elite_bc")
    nrm_ti, _ = add_new_texture_image(gltf, repl, encode_jpeg(nrm_u8, 88), "fo_tie_int_nrm")
    orm_ti, _ = add_new_texture_image(gltf, repl, encode_jpeg(orm_u8, 88), "fo_tie_int_orm")

    for mi, mat in enumerate(gltf["materials"]):
        pbr = mat["pbrMetallicRoughness"]
        if mi == 0:
            pbr["baseColorTexture"] = {"index": elite_ti}
        pbr["metallicFactor"] = 1.0
        pbr["roughnessFactor"] = 1.0
        pbr["metallicRoughnessTexture"] = {"index": orm_ti}
        mat["normalTexture"] = {"index": nrm_ti, "scale": 1.0}
        mat["occlusionTexture"] = {"index": orm_ti}
        strip_material_ext(mat, "KHR_materials_specular")

    repack_glb(path, gltf, bb, repl)
    log_result(rel, orig_kb, os.path.getsize(path) / 1024.0, out_wing_u8, orm_u8, note="[obsidian hex + SF crimson]")


# ---------------------------------------------------------------------------
# 9. Mandalorian Gauntlet Fighter (kill full-hull emissive + Mandalorian slate)
# ---------------------------------------------------------------------------

def remaster_gauntlet():
    rel = "assets/og/gauntlet.glb"
    path = os.path.join(OS_ROOT, rel)
    orig_kb = os.path.getsize(path) / 1024.0
    gltf, bb = parse_glb(path)

    # 0=EMI (bogus full-hull copy!), 1=N, 2=BC, 3=ORM
    nrm_im = load_embedded_image(gltf, bb, 1)
    bc_im = load_embedded_image(gltf, bb, 2)
    orm_im = load_embedded_image(gltf, bb, 3)

    W, H = 2048, 2048
    bc0 = np.asarray(bc_im.resize((W, H), LANCZOS), dtype=np.float32) / 255.0
    nrm0 = np.asarray(nrm_im.resize((W, H), LANCZOS), dtype=np.uint8)
    orm0 = np.asarray(orm_im.resize((W, H), LANCZOS), dtype=np.float32) / 255.0

    r, g, b = bc0[:, :, 0], bc0[:, :, 1], bc0[:, :, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    # Detect existing blue/teal Mandalorian stripe & warm cockpit/sensor accent vs dark trim vs pale armor
    teal_mark = np.clip(((0.5 * (g + b) - r) - 0.14) / 0.14, 0.0, 1.0)
    yellow_mark = np.clip(((0.5 * (r + g) - b) - 0.18) / 0.16, 0.0, 1.0)
    dark_trim = np.clip((0.42 - lum) / 0.18, 0.0, 1.0) * (1.0 - teal_mark) * (1.0 - yellow_mark)
    armor_mask = np.clip(1.0 - teal_mark - yellow_mark - dark_trim, 0.0, 1.0)

    seam, bevel, pvar, height, rivet = build_varied_hull_plates(H, W, seed=1979, scale=0.85, hatch_prob=0.26, var_amp=0.072)
    fbm = smooth_fbm(H, W, 1980, freqs=(12, 24, 48, 96))
    streaks = directional_streaks(H, W, 1981, horizontal=False)
    grime = np.clip((fbm * 0.55 + streaks * 0.45) * 0.5 + 0.5, 0.0, 1.0)
    rust_mask = np.clip((grime - 0.58) / 0.42, 0.0, 1.0) * armor_mask
    soot_mask = np.clip((grime - 0.40) / 0.60, 0.0, 1.0)

    # Weathered Mandalorian slate-blue-grey armor plates (rich blue-grey, ~132..178 sRGB, max <= 210)
    # Calibrated to read film-authentic both standalone AND under ship_catalog.gd's slate tint!
    slate_lum = np.clip(lum * 0.88 + pvar * 1.25 + fbm * 0.045, 0.36, 0.74)
    armor_rgb = np.stack([slate_lum * 0.86, slate_lum * 0.96, slate_lum * 1.10], axis=2)

    # Darker beskar gunmetal trim (#384452..#566474)
    trim_rgb = np.stack([
        np.clip(lum * 0.82, 0.10, 0.38),
        np.clip(lum * 0.90, 0.12, 0.42),
        np.clip(lum * 1.02, 0.14, 0.48),
    ], axis=2)

    # Rich Mandalorian teal/cobalt accent stripe (toned from neon cyan to weathered painted steel-blue)
    teal_rgb = np.stack([
        np.full((H, W), 0.18, dtype=np.float32) + pvar * 0.3,
        np.full((H, W), 0.48, dtype=np.float32) + pvar * 0.4,
        np.full((H, W), 0.64, dtype=np.float32) + pvar * 0.4,
    ], axis=2)

    # Weathered ochre/gold sensor mark
    ochre_rgb = np.stack([
        np.full((H, W), 0.72, dtype=np.float32),
        np.full((H, W), 0.56, dtype=np.float32),
        np.full((H, W), 0.22, dtype=np.float32),
    ], axis=2)

    out_bc = (
        armor_rgb * armor_mask[:, :, None]
        + trim_rgb * dark_trim[:, :, None]
        + teal_rgb * teal_mark[:, :, None]
        + ochre_rgb * yellow_mark[:, :, None]
    )
    out_bc *= (1.0 - seam[:, :, None] * 0.44)
    out_bc += bevel[:, :, None] * 0.055 * armor_mask[:, :, None]
    out_bc *= (1.0 - rivet[:, :, None] * 0.28)
    # Subtle Mandalore iron-oxide rust & combat soot weathering
    out_bc = out_bc * (1.0 - rust_mask[:, :, None] * 0.16) + np.array([0.42, 0.24, 0.17], dtype=np.float32) * (rust_mask[:, :, None] * 0.16)
    out_bc = out_bc * (1.0 - soot_mask[:, :, None] * 0.15) + np.array([0.18, 0.20, 0.22], dtype=np.float32) * (soot_mask[:, :, None] * 0.15)
    out_bc_u8 = np.clip(out_bc * 255.0, 12.0, 202.0).astype(np.uint8)

    det_nrm = sobel_normal_from_height(height, strength=3.4)
    out_nrm_u8 = blend_normals_rnm(nrm0, det_nrm, base_w=0.66, det_w=0.64)

    # Calibrated ORM (1024x1024): works cleanly both standalone AND with ship_catalog.gd multipliers
    ao = np.clip(orm0[:, :, 0] * (1.0 - seam * 0.45) * (1.0 - soot_mask * 0.16), 0.45, 1.0)
    rough = np.clip(0.74 + pvar * 0.24 + seam * 0.12 + rust_mask * 0.12 - dark_trim * 0.10, 0.56, 0.92)
    metal = np.clip(0.46 * armor_mask + 0.56 * dark_trim + 0.24 * teal_mark - rust_mask * 0.18 - seam * 0.12, 0.20, 0.64)
    out_orm_u8 = pack_orm(ao, rough, metal, (1024, 1024))

    # Strip bogus full-hull emissive from Mat0 (Mat1=gauntlet_Light stays intact!)
    mat0 = gltf["materials"][0]
    for k in ("emissiveTexture", "emissiveFactor"):
        if k in mat0:
            del mat0[k]
    strip_material_ext(mat0, "KHR_materials_emissive_strength")
    mat0["pbrMetallicRoughness"]["metallicFactor"] = 1.0
    mat0["pbrMetallicRoughness"]["roughnessFactor"] = 1.0
    mat0["occlusionTexture"] = {"index": ensure_texture_for_image(gltf, 3)}

    repl = {
        gltf["images"][1]["bufferView"]: encode_jpeg(out_nrm_u8, 88),
        gltf["images"][2]["bufferView"]: encode_jpeg(out_bc_u8, 90),
        gltf["images"][3]["bufferView"]: encode_jpeg(out_orm_u8, 88),
    }
    for ii in (1, 2, 3):
        gltf["images"][ii]["mimeType"] = "image/jpeg"

    dropped = drop_unused_images(gltf)
    repack_glb(path, gltf, bb, repl, drop_bvs=dropped)
    log_result(rel, orig_kb, os.path.getsize(path) / 1024.0, out_bc_u8, out_orm_u8, note="[full-hull EMI stripped + PNG->JPEG]")


# ---------------------------------------------------------------------------
# 10. Republic T-6 Jedi Shuttle (kill green tint -> Republic cream + burgundy bands)
# ---------------------------------------------------------------------------

def remaster_t6_shuttle():
    rel = "assets/og/t6_shuttle.glb"
    path = os.path.join(OS_ROOT, rel)
    orig_kb = os.path.getsize(path) / 1024.0
    gltf, bb = parse_glb(path)

    bc_im = load_embedded_image(gltf, bb, 0)
    nrm_im = load_embedded_image(gltf, bb, 1)

    W, H = 1024, 1024
    bc0 = np.asarray(
        bc_im.resize((W, H), LANCZOS).filter(ImageFilter.UnsharpMask(radius=1.4, percent=130, threshold=2)),
        dtype=np.float32,
    ) / 255.0
    nrm0 = np.asarray(nrm_im.resize((W, H), LANCZOS), dtype=np.uint8)

    r, g, b = bc0[:, :, 0], bc0[:, :, 1], bc0[:, :, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    yy = np.arange(H, dtype=np.float32)[:, None] / H
    xx = np.arange(W, dtype=np.float32)[None, :] / W

    # Engine glow pill at Mat1 UV region (u=0.22..0.27, v=0.74..0.85)
    eng_pill = ((xx > 0.21) & (xx < 0.28) & (yy > 0.73) & (yy < 0.86) & (lum > 0.45)).astype(np.float32)
    # Original yellow-green Jedi emblem & accent trim (high r+g relative to b, excluding engine pill)
    yel_accent = np.clip(((0.5 * (r + g) - b) - 0.10) / 0.14, 0.0, 1.0) * (1.0 - eng_pill) * (lum > 0.30)
    # Dark mechanical vents/windows
    dark_mech = np.clip((0.24 - lum) / 0.14, 0.0, 1.0) * (1.0 - eng_pill)
    hull_mask = np.clip(1.0 - eng_pill - dark_mech, 0.0, 1.0)

    # Neutralize sickly green cast completely -> Republic off-white / warm-light-grey ceramic hull
    # Preserve drawn line-work detail via lum normalized cleanly
    hull_lum = np.clip(0.56 + (lum - 0.38) * 0.92, 0.34, 0.78)
    hull_rgb = np.stack([hull_lum * 1.02, hull_lum * 1.00, hull_lum * 0.95], axis=2)

    # Authentic Republic T-6 burgundy/crimson-red stripe bands + Jedi emblem!
    # Clean architectural bands along wing/fuselage UV strips + original emblem/accent regions
    band_geom = (
        ((yy > 0.04) & (yy < 0.11))
        | ((yy > 0.88) & (yy < 0.94))
        | ((xx > 0.46) & (xx < 0.52) & (yy > 0.14) & (yy < 0.84))
    ).astype(np.float32) * hull_mask
    burgundy_mask = np.clip(np.maximum(yel_accent, band_geom * 0.92), 0.0, 1.0) * (1.0 - dark_mech)

    burgundy_rgb = np.stack([
        np.clip(0.58 + (lum - 0.38) * 0.45, 0.40, 0.68),
        np.clip(0.14 + (lum - 0.38) * 0.18, 0.08, 0.22),
        np.clip(0.15 + (lum - 0.38) * 0.18, 0.09, 0.23),
    ], axis=2)

    mech_rgb = np.stack([
        np.clip(lum * 0.95, 0.07, 0.28),
        np.clip(lum * 0.96, 0.07, 0.29),
        np.clip(lum * 1.02, 0.08, 0.31),
    ], axis=2)

    eng_rgb = np.stack([
        np.full((H, W), 0.78, dtype=np.float32),
        np.full((H, W), 0.86, dtype=np.float32),
        np.full((H, W), 0.96, dtype=np.float32),
    ], axis=2)

    seam, bevel, pvar, height, rivet = build_varied_hull_plates(H, W, seed=606, scale=0.76, hatch_prob=0.22, var_amp=0.055)
    fbm = smooth_fbm(H, W, 607, freqs=(12, 24, 48))

    out_bc = hull_rgb * (1.0 - burgundy_mask[:, :, None]) + burgundy_rgb * burgundy_mask[:, :, None]
    out_bc = out_bc * (1.0 - dark_mech[:, :, None]) + mech_rgb * dark_mech[:, :, None]
    out_bc *= (1.0 + pvar[:, :, None] * 1.05 + fbm[:, :, None] * 0.04)
    out_bc *= (1.0 - seam[:, :, None] * 0.36 * hull_mask[:, :, None])
    out_bc += bevel[:, :, None] * 0.045 * hull_mask[:, :, None]
    out_bc *= (1.0 - rivet[:, :, None] * 0.22 * hull_mask[:, :, None])
    out_bc = out_bc * (1.0 - eng_pill[:, :, None]) + eng_rgb * eng_pill[:, :, None]
    out_bc_u8 = np.clip(out_bc * 255.0, 12.0, 202.0).astype(np.uint8)

    det_nrm = sobel_normal_from_height(height, strength=3.1)
    out_nrm_u8 = blend_normals_rnm(nrm0, det_nrm, base_w=0.68, det_w=0.60)

    ao = np.clip(0.96 - seam * 0.42 - dark_mech * 0.28, 0.44, 1.0)
    rough = np.clip(0.62 + pvar * 0.26 + seam * 0.12 - burgundy_mask * 0.06 - dark_mech * 0.14, 0.44, 0.84)
    metal = np.clip(0.18 * (1.0 - dark_mech) + 0.50 * dark_mech + burgundy_mask * 0.04 - seam * 0.08, 0.12, 0.60)
    orm_u8 = pack_orm(ao, rough, metal, (512, 512))

    repl = {
        gltf["images"][0]["bufferView"]: encode_jpeg(out_bc_u8, 90),
        gltf["images"][1]["bufferView"]: encode_jpeg(out_nrm_u8, 88),
    }
    gltf["images"][0]["mimeType"] = "image/jpeg"
    gltf["images"][1]["mimeType"] = "image/jpeg"
    orm_ti, _ = add_new_texture_image(gltf, repl, encode_jpeg(orm_u8, 88), "t6_shuttle_orm")

    for mat in gltf["materials"]:
        pbr = mat["pbrMetallicRoughness"]
        pbr["metallicFactor"] = 1.0
        pbr["roughnessFactor"] = 1.0
        pbr["metallicRoughnessTexture"] = {"index": orm_ti}
        mat["occlusionTexture"] = {"index": orm_ti}
        strip_material_ext(mat, "KHR_materials_specular")

    repack_glb(path, gltf, bb, repl)
    log_result(rel, orig_kb, os.path.getsize(path) / 1024.0, out_bc_u8, orm_u8, note="[green tint fixed -> Republic cream+burgundy]")


# ---------------------------------------------------------------------------
# 11. Royal Guard TIE Interceptor (vibrant glossy crimson #8e1418..#c41d24)
# ---------------------------------------------------------------------------

def remaster_tie_interceptor_royal():
    rel = "assets/og/tie_interceptor_royal.glb"
    path = os.path.join(OS_ROOT, rel)
    orig_kb = os.path.getsize(path) / 1024.0
    gltf, bb = parse_glb(path)

    bc_im = load_embedded_image(gltf, bb, 0)
    W, H = 1024, 1024
    bc0 = np.asarray(
        bc_im.resize((W, H), LANCZOS).filter(ImageFilter.UnsharpMask(radius=1.4, percent=130, threshold=2)),
        dtype=np.float32,
    ) / 255.0

    r, g, b = bc0[:, :, 0], bc0[:, :, 1], bc0[:, :, 2]
    red_exc = r - 0.5 * (g + b)

    # Cleanly separate obsidian solar wings (low redness & dark) vs Royal Guard crimson armor
    solar_mask = np.clip((0.10 - red_exc) / 0.08, 0.0, 1.0) * np.clip((0.24 - r) / 0.12, 0.0, 1.0)
    crimson_mask = 1.0 - solar_mask

    seam, bevel, pvar, pheight, rivet = build_varied_hull_plates(H, W, seed=181, scale=0.72, hatch_prob=0.20, var_amp=0.055)
    solar_rgb, sheight, srib = build_hex_solar_array(H, W, cell_px=10, seed=182)

    # Preserve drawn mechanical details from original red channel, lifting dark #541a1d -> #8e1418..#c41d24
    r_norm = np.clip((r - 0.10) / 0.52, 0.0, 1.0)
    # Target vibrant Royal Guard crimson: R=150..202 (0.588..0.792), G=21..33 (0.082..0.129), B=25..38 (0.098..0.149)
    crim_r = np.clip(0.585 + r_norm * 0.215 + pvar * 0.90, 0.48, 0.795)
    crim_g = np.clip(0.082 + r_norm * 0.044 + pvar * 0.14, 0.052, 0.142)
    crim_b = np.clip(0.098 + r_norm * 0.050 + pvar * 0.15, 0.062, 0.160)
    crimson_rgb = np.stack([crim_r, crim_g, crim_b], axis=2)

    # Crisp dark recessed panel seams and metallic bevels on crimson lacquer
    crimson_rgb *= (1.0 - seam[:, :, None] * 0.38)
    crimson_rgb += bevel[:, :, None] * np.array([0.075, 0.018, 0.020], dtype=np.float32)
    crimson_rgb *= (1.0 - rivet[:, :, None] * 0.24)

    out_bc = crimson_rgb * crimson_mask[:, :, None] + solar_rgb * solar_mask[:, :, None]
    out_bc_u8 = np.clip(out_bc * 255.0, 10.0, 204.0).astype(np.uint8)

    comb_h = (pheight + r * 0.90) * crimson_mask + sheight * solar_mask
    nrm_u8 = sobel_normal_from_height(comb_h, strength=3.3)

    # Calibrated Royal Guard glossy crimson ORM: roughness 0.36..0.52, metallic 0.38..0.50!
    ao = np.clip(0.96 - seam * 0.36 * crimson_mask - srib * 0.24 * solar_mask, 0.50, 1.0)
    rough = np.clip(
        (0.45 + pvar * 0.40 + seam * 0.08) * crimson_mask + (0.42 + srib * 0.10) * solar_mask,
        0.36, 0.52,
    )
    metal = np.clip(
        (0.43 + pvar * 0.32 - seam * 0.08) * crimson_mask + (0.26 - srib * 0.05) * solar_mask,
        0.22, 0.50,
    )
    orm_u8 = pack_orm(ao, rough, metal, (512, 512))

    repl = {gltf["images"][0]["bufferView"]: encode_jpeg(out_bc_u8, 92)}
    gltf["images"][0]["mimeType"] = "image/jpeg"
    nrm_ti, _ = add_new_texture_image(gltf, repl, encode_jpeg(nrm_u8, 88), "royal_int_nrm")
    orm_ti, _ = add_new_texture_image(gltf, repl, encode_jpeg(orm_u8, 88), "royal_int_orm")

    for mat in gltf["materials"]:
        pbr = mat.get("pbrMetallicRoughness") or {}
        if "baseColorTexture" in pbr:
            pbr["metallicFactor"] = 1.0
            pbr["roughnessFactor"] = 1.0
            pbr["metallicRoughnessTexture"] = {"index": orm_ti}
            mat["normalTexture"] = {"index": nrm_ti, "scale": 1.0}
            mat["occlusionTexture"] = {"index": orm_ti}
            strip_material_ext(mat, "KHR_materials_specular")

    repack_glb(path, gltf, bb, repl)
    crim_px = out_bc_u8[crimson_mask > 0.5]
    log_result(
        rel, orig_kb, os.path.getsize(path) / 1024.0, out_bc_u8, orm_u8,
        note=f"[crimsonRGB=({crim_px[:,0].mean():.0f},{crim_px[:,1].mean():.0f},{crim_px[:,2].mean():.0f})]",
    )


# ---------------------------------------------------------------------------
# 12. Hammerhead Corvette, AT-ST, BTL-B Y-Wing (FIX BROKEN B=254 PINK ORMs!)
# ---------------------------------------------------------------------------

def remaster_hammerhead():
    """
    Fix broken hot-pink B=254 ORM that turned Hammerhead dark bronze in OS,
    and calibrate bright Rogue One off-white/cream hull with warm ochre accents.
    """
    rel = "assets/fotg/hammerhead.glb"
    path = os.path.join(OS_ROOT, rel)
    orig_kb = os.path.getsize(path) / 1024.0
    gltf, bb = parse_glb(path)

    # 0=N, 1=BC, 2=R(broken pink B=254)
    nrm_im = load_embedded_image(gltf, bb, 0)
    bc_im = load_embedded_image(gltf, bb, 1)
    r_im = load_embedded_image(gltf, bb, 2)

    W, H = 2048, 2048
    bc_sharp = np.asarray(
        bc_im.resize((W, H), LANCZOS).filter(ImageFilter.UnsharpMask(radius=1.6, percent=130, threshold=2)),
        dtype=np.float32,
    ) / 255.0
    nrm0 = np.asarray(nrm_im.resize((W, H), LANCZOS), dtype=np.uint8)
    r0 = np.asarray(r_im.resize((W, H), LANCZOS), dtype=np.float32) / 255.0

    r, g, b = bc_sharp[:, :, 0], bc_sharp[:, :, 1], bc_sharp[:, :, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    ochre_exc = (0.5 * (r + g) - b)
    ochre_mask = np.clip((ochre_exc - 0.08) / 0.14, 0.0, 1.0) * (lum > 0.25)
    dark_mech = np.clip((0.36 - lum) / 0.20, 0.0, 1.0) * (1.0 - ochre_mask)
    cream_mask = np.clip(1.0 - ochre_mask - dark_mech, 0.0, 1.0)

    # Lift & warm Rebel Rogue One ceramic off-white/cream plates (#b0aa9e..#d2cab8)
    cream_l = np.clip(np.power(np.clip(lum, 0.0, 1.0), 0.78) * 0.90 + 0.10, 0.36, 0.80)
    cream_rgb = np.stack([cream_l * 1.03, cream_l * 1.00, cream_l * 0.93], axis=2)

    # Rich warm Rogue One ochre/gold markings
    ochre_rgb = np.stack([
        np.clip(r * 1.15 + 0.12, 0.52, 0.84),
        np.clip(g * 1.06 + 0.07, 0.38, 0.68),
        np.clip(b * 0.78 + 0.02, 0.16, 0.34),
    ], axis=2)

    mech_rgb = np.stack([
        np.clip(r * 1.05 + 0.04, 0.10, 0.42),
        np.clip(g * 1.05 + 0.04, 0.10, 0.42),
        np.clip(b * 1.08 + 0.05, 0.11, 0.44),
    ], axis=2)

    seam, bevel, pvar, height, rivet = build_varied_hull_plates(H, W, seed=2016, scale=0.95, hatch_prob=0.18, var_amp=0.045)

    out_bc = (
        cream_rgb * cream_mask[:, :, None]
        + ochre_rgb * ochre_mask[:, :, None]
        + mech_rgb * dark_mech[:, :, None]
    )
    out_bc *= (1.0 + pvar[:, :, None] * 0.95)
    out_bc *= (1.0 - seam[:, :, None] * 0.30)
    out_bc += bevel[:, :, None] * 0.036
    out_bc_u8 = np.clip(out_bc * 255.0, 14.0, 202.0).astype(np.uint8)

    det_nrm = sobel_normal_from_height(height, strength=2.6)
    out_nrm_u8 = blend_normals_rnm(nrm0, det_nrm, base_w=0.76, det_w=0.46)

    # Calibrated ORM (1024x1024): FIX broken B=254 -> painted ceramic hull B=0.14..0.22!
    r_hint = r0[:, :, 1]  # original roughness channel was ~0.41
    ao = np.clip(0.96 - seam * 0.36 - dark_mech * 0.24, 0.48, 1.0)
    rough = np.clip(0.66 + (r_hint - 0.41) * 0.45 + seam * 0.10 - dark_mech * 0.14, 0.48, 0.84)
    metal = np.clip(0.16 * (cream_mask + ochre_mask) + 0.52 * dark_mech - seam * 0.06, 0.12, 0.58)
    out_orm_u8 = pack_orm(ao, rough, metal, (1024, 1024))

    repl = {
        gltf["images"][0]["bufferView"]: encode_jpeg(out_nrm_u8, 88),
        gltf["images"][1]["bufferView"]: encode_jpeg(out_bc_u8, 90),
        gltf["images"][2]["bufferView"]: encode_jpeg(out_orm_u8, 88),
    }
    for ii in range(3):
        gltf["images"][ii]["mimeType"] = "image/jpeg"
    mat = gltf["materials"][0]
    mat["pbrMetallicRoughness"]["metallicFactor"] = 1.0
    mat["pbrMetallicRoughness"]["roughnessFactor"] = 1.0
    mat["occlusionTexture"] = {"index": ensure_texture_for_image(gltf, 2)}

    repack_glb(path, gltf, bb, repl)
    log_result(rel, orig_kb, os.path.getsize(path) / 1024.0, out_bc_u8, out_orm_u8, note="[fixed B=254 bronze bug -> cream+ochre]")


def remaster_atst():
    """
    Fix broken hot-pink B=254 ORMs on all 3 AT-ST materials (Head/Neck/Chassis)
    that caused dark chrome/charcoal look -> crisp matte Imperial battleship-grey.
    """
    rel = "assets/fotg/atst.glb"
    path = os.path.join(OS_ROOT, rel)
    orig_kb = os.path.getsize(path) / 1024.0
    gltf, bb = parse_glb(path)

    # (mat_idx, nrm_i, bc_i, mr_i, target_sz, lift_add, is_joint)
    sets = [
        (0, 0, 1, 2, (1024, 1024), 0.10, False),  # AtstHead
        (1, 3, 4, 5, (512, 1024),  0.14, True),   # AtstNeck
        (2, 6, 7, 8, (1024, 1024), 0.13, False),  # AtstChassis
    ]
    repl = {}
    bc_sample = None
    orm_sample = None

    for mi, n_i, b_i, r_i, (W, H), lift_add, is_joint in sets:
        nrm_im = load_embedded_image(gltf, bb, n_i)
        bc_im = load_embedded_image(gltf, bb, b_i)
        r_im = load_embedded_image(gltf, bb, r_i)

        bc_sharp = np.asarray(
            bc_im.resize((W, H), LANCZOS).filter(ImageFilter.UnsharpMask(radius=1.4, percent=125, threshold=2)),
            dtype=np.float32,
        ) / 255.0
        nrm0 = np.asarray(nrm_im.resize((W, H), LANCZOS), dtype=np.uint8)
        r0 = np.asarray(r_im.resize((W, H), LANCZOS), dtype=np.float32) / 255.0

        lum = 0.299 * bc_sharp[:, :, 0] + 0.587 * bc_sharp[:, :, 1] + 0.114 * bc_sharp[:, :, 2]
        dark_mech = np.clip((0.32 - lum) / 0.18, 0.0, 1.0)

        # Crisp matte Imperial battleship-grey (cool neutral steel, lifting crushed midtones)
        l_out = np.clip(np.power(np.clip(lum, 0.0, 1.0), 0.82) * 0.78 + lift_add, 0.08, 0.78)
        # Preserve mild original weathering tint while keeping Imperial cool battleship-grey
        chroma = bc_sharp - lum[:, :, None]
        out_bc = np.stack([l_out * 0.965, l_out * 0.99, l_out * 1.035], axis=2) + chroma * 0.55

        seam, bevel, pvar, height, _riv = build_varied_hull_plates(H, W, seed=800 + mi * 29, scale=0.80, hatch_prob=0.14, var_amp=0.042)
        out_bc *= (1.0 + pvar[:, :, None] * 0.85)
        out_bc *= (1.0 - seam[:, :, None] * 0.24)
        out_bc += bevel[:, :, None] * 0.032
        out_bc_u8 = np.clip(out_bc * 255.0, 12.0, 202.0).astype(np.uint8)

        det_nrm = sobel_normal_from_height(height, strength=2.4)
        out_nrm_u8 = blend_normals_rnm(nrm0, det_nrm, base_w=0.80, det_w=0.40)

        # FIX broken B=254 ORM: matte Imperial painted armor (G=0.66..0.82, B=0.18..0.28)
        r_hint = r0[:, :, 1]
        ao = np.clip(0.96 - seam * 0.34 - dark_mech * 0.24, 0.46, 1.0)
        base_rgh = 0.62 if is_joint else 0.72
        base_met = 0.38 if is_joint else 0.22
        rough = np.clip(base_rgh + (r_hint - 0.42) * 0.42 + seam * 0.10 - dark_mech * 0.10, 0.50, 0.88)
        metal = np.clip(base_met * (1.0 - dark_mech) + 0.50 * dark_mech - seam * 0.06, 0.16, 0.58)
        orm_sz = (min(512, W), min(512, H))
        out_orm_u8 = pack_orm(ao, rough, metal, orm_sz)

        repl[gltf["images"][n_i]["bufferView"]] = encode_jpeg(out_nrm_u8, 88)
        repl[gltf["images"][b_i]["bufferView"]] = encode_jpeg(out_bc_u8, 90)
        repl[gltf["images"][r_i]["bufferView"]] = encode_jpeg(out_orm_u8, 88)
        for ii in (n_i, b_i, r_i):
            gltf["images"][ii]["mimeType"] = "image/jpeg"

        mat = gltf["materials"][mi]
        mat["pbrMetallicRoughness"]["metallicFactor"] = 1.0
        mat["pbrMetallicRoughness"]["roughnessFactor"] = 1.0
        mat["occlusionTexture"] = {"index": ensure_texture_for_image(gltf, r_i)}

        if mi == 0:
            bc_sample = out_bc_u8
            orm_sample = out_orm_u8

    repack_glb(path, gltf, bb, repl)
    log_result(rel, orig_kb, os.path.getsize(path) / 1024.0, bc_sample, orm_sample, note="[fixed 3x B=254 ORMs -> matte Imp grey]")


def remaster_btlb_ywing():
    """
    Fix broken hot-pink B=254 ORM + excessive clearcoat on BTL-B Y-Wing ->
    crisp Clone Wars Republic white-cream hull with vibrant yellow-gold markings!
    """
    rel = "assets/og/btlb_ywing.glb"
    path = os.path.join(OS_ROOT, rel)
    orig_kb = os.path.getsize(path) / 1024.0
    gltf, bb = parse_glb(path)

    # 0=nrm, 1=diff, 2=rgh(broken pink B=254)
    nrm_im = load_embedded_image(gltf, bb, 0)
    bc_im = load_embedded_image(gltf, bb, 1)
    r_im = load_embedded_image(gltf, bb, 2)

    W, H = 1024, 1024
    bc_sharp = np.asarray(
        bc_im.resize((W, H), LANCZOS).filter(ImageFilter.UnsharpMask(radius=1.5, percent=135, threshold=2)),
        dtype=np.float32,
    ) / 255.0
    nrm0 = np.asarray(nrm_im.resize((W, H), LANCZOS), dtype=np.uint8)
    r0 = np.asarray(r_im.resize((W, H), LANCZOS), dtype=np.float32) / 255.0

    r, g, b = bc_sharp[:, :, 0], bc_sharp[:, :, 1], bc_sharp[:, :, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    gold_exc = 0.5 * (r + g) - b
    gold_mask = np.clip((gold_exc - 0.08) / 0.12, 0.0, 1.0) * (r > 0.35)
    dark_pipe = np.clip((0.40 - lum) / 0.20, 0.0, 1.0) * (1.0 - gold_mask)
    hull_mask = np.clip(1.0 - gold_mask - dark_pipe, 0.0, 1.0)

    # Crisp Clone Wars Republic off-white/cream armor (~164..194 sRGB, max <= 214)
    hull_l = np.clip(0.56 + (lum - 0.45) * 0.72, 0.42, 0.79)
    hull_rgb = np.stack([hull_l * 1.02, hull_l * 1.00, hull_l * 0.94], axis=2)

    # Vibrant Clone Wars Republic yellow-gold markings (#e0ab1c..#f2c52e)
    gold_rgb = np.stack([
        np.clip(0.84 + (lum - 0.50) * 0.25, 0.70, 0.92),
        np.clip(0.66 + (lum - 0.50) * 0.22, 0.52, 0.76),
        np.clip(0.11 + (lum - 0.50) * 0.08, 0.06, 0.18),
    ], axis=2)

    pipe_rgb = np.stack([
        np.clip(lum * 0.95 + 0.04, 0.14, 0.46),
        np.clip(lum * 0.97 + 0.05, 0.15, 0.47),
        np.clip(lum * 1.04 + 0.06, 0.16, 0.50),
    ], axis=2)

    seam, bevel, pvar, height, rivet = build_varied_hull_plates(H, W, seed=212, scale=0.76, hatch_prob=0.18, var_amp=0.048)

    out_bc = (
        hull_rgb * hull_mask[:, :, None]
        + gold_rgb * gold_mask[:, :, None]
        + pipe_rgb * dark_pipe[:, :, None]
    )
    out_bc *= (1.0 + pvar[:, :, None] * 0.95)
    out_bc *= (1.0 - seam[:, :, None] * 0.34 * (hull_mask + gold_mask)[:, :, None])
    out_bc += bevel[:, :, None] * 0.040 * hull_mask[:, :, None]
    out_bc *= (1.0 - rivet[:, :, None] * 0.22 * hull_mask[:, :, None])
    out_bc_u8 = np.clip(out_bc * 255.0, 14.0, 204.0).astype(np.uint8)

    det_nrm = sobel_normal_from_height(height, strength=2.8)
    out_nrm_u8 = blend_normals_rnm(nrm0, det_nrm, base_w=0.74, det_w=0.52)

    # FIX broken B=254 pink ORM: painted Republic armor B=0.15..0.22, pipes B=0.52!
    r_hint = r0[:, :, 1]
    ao = np.clip(0.96 - seam * 0.38 - dark_pipe * 0.22, 0.46, 1.0)
    rough = np.clip(0.62 + (r_hint - 0.44) * 0.45 + seam * 0.10 - gold_mask * 0.06 - dark_pipe * 0.14, 0.44, 0.82)
    metal = np.clip(0.16 * hull_mask + 0.20 * gold_mask + 0.54 * dark_pipe - seam * 0.06, 0.12, 0.62)
    out_orm_u8 = pack_orm(ao, rough, metal, (512, 512))

    repl = {
        gltf["images"][0]["bufferView"]: encode_jpeg(out_nrm_u8, 88),
        gltf["images"][1]["bufferView"]: encode_jpeg(out_bc_u8, 90),
        gltf["images"][2]["bufferView"]: encode_jpeg(out_orm_u8, 88),
    }
    for ii in range(3):
        gltf["images"][ii]["mimeType"] = "image/jpeg"

    for mat in gltf["materials"]:
        mn = mat.get("name", "")
        pbr = mat.setdefault("pbrMetallicRoughness", {})
        if mn == "BTLB_CW_Armor":
            pbr["metallicFactor"] = 1.0
            pbr["roughnessFactor"] = 1.0
            mat["occlusionTexture"] = {"index": ensure_texture_for_image(gltf, 2)}
            strip_material_ext(mat, "KHR_materials_clearcoat")
        elif mn == "BTLB_TurretDark":
            pbr["metallicFactor"] = 0.42
            pbr["roughnessFactor"] = 0.56
            strip_material_ext(mat, "KHR_materials_clearcoat")
        elif mn == "BTLB_R2White":
            pbr["baseColorFactor"] = [0.76, 0.77, 0.79, 1.0]
            pbr["metallicFactor"] = 0.18
            pbr["roughnessFactor"] = 0.42

    repack_glb(path, gltf, bb, repl)
    log_result(rel, orig_kb, os.path.getsize(path) / 1024.0, out_bc_u8, out_orm_u8, note="[fixed B=254 + Republic cream & gold]")


# ---------------------------------------------------------------------------
# 13. Seamless Center-Cross Seam Removal on deathstar_hull_albedo.jpg
# ---------------------------------------------------------------------------


def remaster_deathstar_hull_albedo():
    """
    Eliminate the center cross smear at u=0.5 / v=0.5 on deathstar_hull_albedo.jpg.
    The source tile is half-shift diagonally periodic: img[y,x] ~= img[y+1024, x+1024],
    so shifting by (1024, 1024) provides exact sub-pixel-aligned, un-smeared greeble
    geometry for both the vertical x=1024 and horizontal y=1024 smeared bands while
    keeping deathstar_hull_normal.jpg and deathstar_hull_roughness.jpg 100% aligned!
    """
    rel = "assets/textures/deathstar_hull_albedo.jpg"
    path = os.path.join(OS_ROOT, rel)
    orig_kb = os.path.getsize(path) / 1024.0
    im = Image.open(path).convert("RGB")
    arr = np.asarray(im, dtype=np.float32)
    h, w, _ = arr.shape
    assert h == 2048 and w == 2048, f"Expected 2048x2048, got {w}x{h}"

    rolled = np.roll(np.roll(arr, h // 2, axis=0), w // 2, axis=1)

    yy = np.arange(h, dtype=np.float32)[:, None]
    xx = np.arange(w, dtype=np.float32)[None, :]
    dx = np.abs(xx - (w * 0.5))
    dy = np.abs(yy - (h * 0.5))
    wx = np.clip((64.0 - dx) / 24.0, 0.0, 1.0)
    wy = np.clip((64.0 - dy) / 24.0, 0.0, 1.0)
    wx = wx * wx * (3.0 - 2.0 * wx)
    wy = wy * wy * (3.0 - 2.0 * wy)
    w_cross = np.maximum(wx, wy)

    # Restore exact crisp un-smeared plating across the entire u=0.5 / v=0.5 cross
    fixed = arr * (1.0 - w_cross[:, :, None]) + rolled * w_cross[:, :, None]

    # Repair the two tiny 80x80 border-crossing spots where rolled pulls from the
    # orthogonal smear ((x~1024, y~0/2048) and (y~1024, x~0/2048)) using crisp
    # matching-luminance donor tiles from clean non-seam regions
    for cy, cx, src_y, src_x in (
        (0, 1024, 512, 512),
        (1024, 0, 1536, 512),
    ):
        rad = 44
        for iy in range(-rad, rad):
            wy_loc = max(0.0, min(1.0, (rad - abs(iy)) / 14.0))
            wy_loc = wy_loc * wy_loc * (3.0 - 2.0 * wy_loc)
            ty = (cy + iy) % h
            sy = (src_y + iy) % h
            ix_arr = np.arange(-rad, rad, dtype=np.int32)
            wx_loc = np.clip((rad - np.abs(ix_arr)) / 14.0, 0.0, 1.0)
            wx_loc = wx_loc * wx_loc * (3.0 - 2.0 * wx_loc)
            a_loc = (wy_loc * wx_loc)[:, None]
            tx = (cx + ix_arr) % w
            sx = (src_x + ix_arr) % w
            fixed[ty, tx, :] = fixed[ty, tx, :] * (1.0 - a_loc) + arr[sy, sx, :] * a_loc

    out_u8 = np.clip(fixed, 0.0, 255.0).astype(np.uint8)
    tmp = path + ".v0180_tmp"
    Image.fromarray(out_u8, mode="RGB").save(tmp, format="JPEG", quality=92, optimize=True, subsampling=0)
    os.replace(tmp, path)
    log_result(rel, orig_kb, os.path.getsize(path) / 1024.0, out_u8, note="[u=0.5/v=0.5 seam eliminated, 2048px tile]")


# ---------------------------------------------------------------------------
# Main Entrypoint
# ---------------------------------------------------------------------------

def main():
    print("=== Omega Squadrons v0.18.0 - Phase A Film-Reference PBR Remaster ===")
    patch_cis_shuttle()
    remaster_interdictor()
    remaster_yt1300()
    remaster_munificent()
    remaster_white_hull_glb(
        "assets/fotg/nebulon-b.glb", bc_idx=0, nrm_idx=1, mr_idx=2, emi_idx=3,
        tone_rgb=(0.79, 0.785, 0.765), seed=402, plate_scale=0.86, metal_hull=0.22, rough_hull=0.68, grime_amt=0.14
    )
    remaster_unified_atlas_white(
        "assets/fotg/shield-gate.glb", seed=1999, target_mid=0.60,
        tone=(0.97, 0.99, 1.03), rough_base=0.70, metal_base=0.32, atlas_sz=2048
    )
    remaster_death_star_ii()
    remaster_white_hull_glb(
        "assets/fotg/atat.glb", bc_idx=0, nrm_idx=1, mr_idx=2, emi_idx=None,
        tone_rgb=(0.93, 0.94, 0.96), seed=1980, plate_scale=0.88, metal_hull=0.24, rough_hull=0.72, grime_amt=0.16
    )
    remaster_white_hull_glb(
        "assets/fotg/lambda.glb", bc_idx=0, nrm_idx=1, mr_idx=2, emi_idx=3,
        tone_rgb=(0.82, 0.82, 0.805), seed=1983, plate_scale=0.84, metal_hull=0.22, rough_hull=0.64, grime_amt=0.10
    )
    remaster_unified_atlas_white(
        "assets/fotg/sentinel_shuttle.glb", seed=1997, target_mid=0.62,
        tone=(0.98, 0.99, 1.02), rough_base=0.66, metal_base=0.28, atlas_sz=2048
    )
    remaster_tie_advanced()
    remaster_fo_tie()
    remaster_fo_tie_interceptor()
    remaster_gauntlet()
    remaster_t6_shuttle()
    remaster_tie_interceptor_royal()
    remaster_hammerhead()
    remaster_atst()
    remaster_btlb_ywing()
    remaster_deathstar_hull_albedo()
    print("=== DONE: 19 GLBs + deathstar_hull_albedo.jpg remastered ===")


if __name__ == "__main__":
    main()
