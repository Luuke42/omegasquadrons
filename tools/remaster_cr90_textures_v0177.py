#!/usr/bin/env python3
"""
Remaster assets/fotg/cr90.glb embedded PBR textures to Episode IV Tantive IV
film-reference AAA quality (Omega Squadrons v0.17.7).

Fixes the blown-out pure-white baseColor (mean ~209 -> ~162 ceramic off-white),
removes blotchy low-res smudges while keeping authentic Corellian panel wear,
deepens crimson diplomatic stripes, adds varied-aspect hull plating + seams +
hatches + fasteners, blends tangent-space Sobel normals, calibrates ORM
roughness/metallic so harsh orbital sun does not blow out the hull, and lowers
emissiveFactor from [1.4,1.4,1.4] to [0.95,0.95,0.95].

Preserves exact glTF UV mappings, geometry, node hierarchy, and materials.
Strictly 7-bit ASCII.
"""

from io import BytesIO
import json
import os
import struct
import numpy as np
from PIL import Image, ImageFilter

GLB_MAGIC = 0x46546C67
GLB_VERSION = 2
CHUNK_JSON = 0x4E4F534A
CHUNK_BIN = 0x004E4942

CR90_PATH = r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\cr90.glb"
SCRATCH_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\diag_v0177"
)


def parse_glb(path):
    with open(path, "rb") as rf:
        data = rf.read()
    magic, version, total_len = struct.unpack_from("<III", data, 0)
    assert magic == GLB_MAGIC and version == GLB_VERSION
    off = 12
    json_bytes = None
    bin_bytes = None
    while off + 8 <= total_len:
        clen, ctype = struct.unpack_from("<II", data, off)
        off += 8
        payload = data[off : off + clen]
        off += clen
        if ctype == CHUNK_JSON:
            json_bytes = payload
        elif ctype == CHUNK_BIN:
            bin_bytes = payload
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
    tmp = path + ".v0177_tmp"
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


def encode_jpeg(arr_u8, quality=92):
    buf = BytesIO()
    Image.fromarray(arr_u8, mode="RGB").save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def smooth_fbm(h, w, seed, freqs=(12, 24, 48, 96)):
    acc = np.zeros((h, w), dtype=np.float32)
    amp = 0.5
    rng = np.random.default_rng(seed)
    norm = 0.0
    for freq in freqs:
        g = rng.uniform(-1.0, 1.0, size=(freq, freq)).astype(np.float32)
        im = Image.fromarray(((g * 0.5 + 0.5) * 255.0).astype(np.uint8), mode="L")
        up = np.asarray(im.resize((w, h), Image.BICUBIC), dtype=np.float32) / 255.0 * 2.0 - 1.0
        acc += up * amp
        norm += amp
        amp *= 0.5
    return np.clip(acc / max(1e-5, norm), -1.0, 1.0)


def build_corellian_plate_layers(h, w):
    """
    Generate varied-aspect Corellian hull plate seams, bevels, subtle plate tint
    variation, recessed hatch frames, and fine fastener dots (non-brick pattern).
    """
    rng = np.random.default_rng(1977)
    seam = np.zeros((h, w), dtype=np.float32)
    bevel = np.zeros((h, w), dtype=np.float32)
    plate_var = np.zeros((h, w), dtype=np.float32)
    height = np.zeros((h, w), dtype=np.float32)
    rivet = np.zeros((h, w), dtype=np.float32)

    # Irregular strip boundaries to avoid brick-wall repetition
    def irregular_lines(total, min_step, max_step, seed_off):
        r2 = np.random.default_rng(seed_off)
        pts = [0]
        cur = 0
        while cur < total:
            step = int(r2.integers(min_step, max_step + 1))
            cur += step
            if cur < total:
                pts.append(cur)
        pts.append(total)
        return pts

    # Layer 1: major irregular hull plates
    y_cuts = irregular_lines(h, 48, 128, 301)
    x_cuts_global = irregular_lines(w, 64, 176, 302)
    cell_id = np.zeros((h, w), dtype=np.int32)
    cid = 1
    for iy in range(len(y_cuts) - 1):
        y0, y1 = y_cuts[iy], y_cuts[iy + 1]
        # Each band gets its own subdivided vertical cuts
        band_rng = np.random.default_rng(400 + iy * 17)
        x_cuts = [0]
        cx = 0
        while cx < w:
            cx += int(band_rng.integers(56, 168))
            if cx < w:
                x_cuts.append(cx)
        x_cuts.append(w)
        # Draw horizontal seam
        seam[max(0, y0) : min(h, y0 + 2), :] = np.maximum(seam[max(0, y0) : min(h, y0 + 2), :], 1.0)
        if y0 + 3 < h:
            bevel[y0 + 2 : min(h, y0 + 4), :] += 0.45
        if y0 - 2 >= 0:
            bevel[y0 - 2 : y0, :] -= 0.30
        for ix in range(len(x_cuts) - 1):
            x0, x1 = x_cuts[ix], x_cuts[ix + 1]
            cell_id[y0:y1, x0:x1] = cid
            v = float(band_rng.uniform(-0.045, 0.045))
            plate_var[y0:y1, x0:x1] += v
            height[y0:y1, x0:x1] += v * 2.2
            seam[y0:y1, max(0, x0) : min(w, x0 + 2)] = np.maximum(
                seam[y0:y1, max(0, x0) : min(w, x0 + 2)], 0.95
            )
            if x0 + 3 < w:
                bevel[y0:y1, x0 + 2 : min(w, x0 + 4)] += 0.38
            # Sparse corner fasteners inside larger plates
            if (y1 - y0) >= 56 and (x1 - x0) >= 64:
                for ry in (y0 + 6, y1 - 8):
                    for rx in (x0 + 6, x1 - 8):
                        if 0 <= ry < h - 1 and 0 <= rx < w - 1:
                            rivet[ry : ry + 2, rx : rx + 2] = 1.0
            # Occasional recessed service hatch
            if band_rng.random() < 0.24 and (y1 - y0) >= 72 and (x1 - x0) >= 84:
                hy0 = y0 + int((y1 - y0) * 0.28)
                hy1 = y1 - int((y1 - y0) * 0.28)
                hx0 = x0 + int((x1 - x0) * 0.26)
                hx1 = x1 - int((x1 - x0) * 0.26)
                height[hy0:hy1, hx0:hx1] -= 0.22
                seam[hy0 : hy0 + 2, hx0:hx1] = np.maximum(seam[hy0 : hy0 + 2, hx0:hx1], 0.85)
                seam[hy1 - 2 : hy1, hx0:hx1] = np.maximum(seam[hy1 - 2 : hy1, hx0:hx1], 0.85)
                seam[hy0:hy1, hx0 : hx0 + 2] = np.maximum(seam[hy0:hy1, hx0 : hx0 + 2], 0.85)
                seam[hy0:hy1, hx1 - 2 : hx1] = np.maximum(seam[hy0:hy1, hx1 - 2 : hx1], 0.85)
            cid += 1

    # Layer 2: finer crisp micro-seams (24-64px spaced)
    y2 = irregular_lines(h, 24, 56, 501)
    for y0 in y2:
        seam[max(0, y0) : min(h, y0 + 1), :] = np.maximum(seam[max(0, y0) : min(h, y0 + 1), :], 0.55)
    for x0 in x_cuts_global:
        seam[:, max(0, x0) : min(w, x0 + 1)] = np.maximum(seam[:, max(0, x0) : min(w, x0 + 1)], 0.35)

    # Combine fine panel variation with height
    fine_n = smooth_fbm(h, w, 777, freqs=(32, 64, 128))
    height = height - seam * 0.55 - rivet * 0.35 + fine_n * 0.14
    return (
        np.clip(seam, 0.0, 1.0),
        np.clip(bevel, -1.0, 1.0),
        np.clip(plate_var, -0.09, 0.09),
        height,
        rivet,
    )


def sobel_normal_from_height(height, strength=3.0):
    gx = (
        np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    ) * 0.5 * strength
    gy = (
        np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    ) * 0.5 * strength
    nx = -gx
    ny = gy
    nz = np.ones_like(height)
    inv_len = 1.0 / np.maximum(1e-6, np.sqrt(nx * nx + ny * ny + nz * nz))
    return np.stack([nx * inv_len, ny * inv_len, nz * inv_len], axis=2)


def blend_normals_rnm(base_rgb_u8, detail_nvec, detail_weight=0.55):
    bn = base_rgb_u8.astype(np.float32) / 255.0 * 2.0 - 1.0
    bn_len = np.maximum(1e-6, np.sqrt(np.sum(bn * bn, axis=2, keepdims=True)))
    bn = bn / bn_len
    out = np.empty_like(bn)
    out[:, :, 0] = bn[:, :, 0] + detail_nvec[:, :, 0] * detail_weight
    out[:, :, 1] = bn[:, :, 1] + detail_nvec[:, :, 1] * detail_weight
    out[:, :, 2] = np.maximum(0.25, bn[:, :, 2] * (1.0 - detail_weight * 0.15) + detail_nvec[:, :, 2] * detail_weight * 0.15)
    olen = np.maximum(1e-6, np.sqrt(np.sum(out * out, axis=2, keepdims=True)))
    out = out / olen
    return np.clip((out * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)


def remaster_cr90():
    os.makedirs(SCRATCH_DIR, exist_ok=True)
    orig_sz = os.path.getsize(CR90_PATH)
    gltf, bin_bytes = parse_glb(CR90_PATH)

    bc_im = load_embedded_image(gltf, bin_bytes, 0)
    nrm_im = load_embedded_image(gltf, bin_bytes, 1)
    orm_im = load_embedded_image(gltf, bin_bytes, 2)
    emi_im = load_embedded_image(gltf, bin_bytes, 3)

    target_sz = (2048, 2048)
    orm_sz = (1024, 1024)
    emi_sz = (1024, 1024)
    H, W = target_sz[1], target_sz[0]

    bc_up = np.asarray(bc_im.resize(target_sz, Image.LANCZOS), dtype=np.float32) / 255.0
    # Smooth reference to soften blotchy low-res smudges while keeping structural lines
    bc_soft = (
        np.asarray(bc_im.resize(target_sz, Image.LANCZOS).filter(ImageFilter.GaussianBlur(radius=6.0)), dtype=np.float32)
        / 255.0
    )
    bc_sharp = (
        np.asarray(
            bc_im.resize(target_sz, Image.LANCZOS).filter(
                ImageFilter.UnsharpMask(radius=1.8, percent=135, threshold=2)
            ),
            dtype=np.float32,
        )
        / 255.0
    )

    r, g, b = bc_up[:, :, 0], bc_up[:, :, 1], bc_up[:, :, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    redness = r - 0.5 * (g + b)

    # Detect authentic Tantive IV crimson diplomatic stripes & darker metal fittings
    red_mask = np.clip((redness - 0.085) / 0.10, 0.0, 1.0)
    teal_mask = np.clip(((g + b) * 0.5 - r - 0.05) / 0.08, 0.0, 1.0)
    dark_mask = np.clip((0.58 - lum) / 0.22, 0.0, 1.0) * (1.0 - red_mask)
    white_hull_mask = np.clip(1.0 - red_mask - teal_mask - dark_mask * 0.85, 0.0, 1.0)

    # De-smudge overly blotchy grey clouds on bright white hull areas while keeping crisp drawn lines
    detail_hp = bc_sharp - bc_soft
    local_smudge = np.clip((bc_soft.mean(axis=2) - 0.62) / 0.28, 0.0, 1.0)
    # Ceramic warm off-white target luminance (~0.66 linear-looking sRGB ~168)
    clean_white_base = np.stack([
        np.full((H, W), 0.72, dtype=np.float32),
        np.full((H, W), 0.71, dtype=np.float32),
        np.full((H, W), 0.685, dtype=np.float32),
    ], axis=2)

    # Tone down blown-out white (mean 209/255 = 0.82 -> ~0.64-0.70 warm off-white)
    hull_toned = bc_sharp * np.array([0.82, 0.81, 0.79], dtype=np.float32)
    hull_clean = hull_toned * 0.56 + clean_white_base * 0.44 + detail_hp * 0.42
    # Slightly retain original blotches only mildly as weathered tonal breakup
    hull_clean = hull_clean * (1.0 - local_smudge[:, :, None] * 0.18) + hull_toned * (local_smudge[:, :, None] * 0.18)

    # Deepen and saturate authentic Tantive IV crimson stripes (RGB ~ 146, 46, 44 / 0.57, 0.18, 0.17)
    red_rich = np.stack([
        np.clip(bc_sharp[:, :, 0] * 0.92 + 0.06, 0.38, 0.64),
        np.clip(bc_sharp[:, :, 1] * 0.68, 0.10, 0.24),
        np.clip(bc_sharp[:, :, 2] * 0.68, 0.10, 0.23),
    ], axis=2)

    # Crisp cool-warm gunmetal fittings
    dark_rich = np.clip(bc_sharp * np.array([0.86, 0.86, 0.88], dtype=np.float32), 0.06, 0.60)

    out_bc = (
        hull_clean * white_hull_mask[:, :, None]
        + red_rich * red_mask[:, :, None]
        + dark_rich * dark_mask[:, :, None]
        + bc_sharp * 0.84 * teal_mask[:, :, None]
    )

    # Layer crisp Corellian plating, seams, bevels, fasteners, and directional grime streaks
    seam, bevel, plate_var, height, rivet = build_corellian_plate_layers(H, W)
    fbm_grime = smooth_fbm(H, W, 991, freqs=(16, 32, 64))
    streak_1d = smooth_fbm(H, 64, 992, freqs=(8, 16, 32))
    streak = np.asarray(
        Image.fromarray(((streak_1d * 0.5 + 0.5) * 255.0).astype(np.uint8), mode="L").resize((W, H), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 * 2.0 - 1.0
    weathering = np.clip(fbm_grime * 0.55 + streak * 0.45, -1.0, 1.0)
    soot_mask = np.clip((weathering - 0.15) / 0.85, 0.0, 1.0)

    out_bc *= (1.0 + plate_var[:, :, None] * 1.10)
    out_bc *= (1.0 - seam[:, :, None] * 0.34)
    out_bc += bevel[:, :, None] * 0.045
    out_bc *= (1.0 - rivet[:, :, None] * 0.28)
    # Subtle warm carbon-scorch / space-dust streaks
    out_bc = out_bc * (1.0 - soot_mask[:, :, None] * 0.14) + np.array([0.34, 0.31, 0.28], dtype=np.float32) * (soot_mask[:, :, None] * 0.14)

    # Hard ceiling well below pure white so orbital sunlight never blows out panels
    out_bc_u8 = np.clip(out_bc * 255.0, 12.0, 224.0).astype(np.uint8)

    # Remaster Normal (2048x2048 blended RNM)
    nrm_up = np.asarray(nrm_im.resize(target_sz, Image.LANCZOS), dtype=np.uint8)
    det_nvec = sobel_normal_from_height(height, strength=3.4)
    out_nrm_u8 = blend_normals_rnm(nrm_up, det_nvec, detail_weight=0.58)

    # Remaster ORM (1024x1024): R=AO, G=Roughness, B=Metallic
    orm_up = np.asarray(orm_im.resize(orm_sz, Image.LANCZOS), dtype=np.float32) / 255.0
    seam_o = np.asarray(
        Image.fromarray((seam * 255.0).astype(np.uint8), mode="L").resize(orm_sz, Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    soot_o = np.asarray(
        Image.fromarray((soot_mask * 255.0).astype(np.uint8), mode="L").resize(orm_sz, Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    dark_o = np.asarray(
        Image.fromarray((dark_mask * 255.0).astype(np.uint8), mode="L").resize(orm_sz, Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    red_o = np.asarray(
        Image.fromarray((red_mask * 255.0).astype(np.uint8), mode="L").resize(orm_sz, Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0

    # R: AO (0.55..1.0)
    ao_out = np.clip(orm_up[:, :, 0] * (1.0 - seam_o * 0.42) * (1.0 - soot_o * 0.14), 0.50, 1.0)
    # G: Roughness (painted ceramic 0.60..0.82, metal fittings 0.46..0.58, soot matte 0.78..0.86)
    rough_base = 0.66 + (orm_up[:, :, 1] - 0.55) * 0.30
    rough_out = rough_base * (1.0 - dark_o * 0.24) + 0.50 * (dark_o * 0.24)
    rough_out = rough_out + soot_o * 0.12 + seam_o * 0.10 - red_o * 0.04
    rough_out = np.clip(rough_out, 0.46, 0.86)
    # B: Metallic (painted hull 0.14..0.22, bare metal/nozzles 0.45..0.68)
    metal_base = 0.17 * (1.0 - dark_o) + 0.58 * dark_o
    metal_out = np.clip(metal_base * (1.0 - soot_o * 0.35), 0.10, 0.70)
    out_orm_u8 = np.clip(np.stack([ao_out, rough_out, metal_out], axis=2) * 255.0, 0, 255).astype(np.uint8)

    # Clean Emissive (1024x1024): suppress stray haze, preserve crisp viewport windows
    emi_up = np.asarray(emi_im.resize(emi_sz, Image.LANCZOS), dtype=np.float32)
    emi_up = np.where(emi_up < 28.0, 0.0, emi_up * 0.90)
    out_emi_u8 = np.clip(emi_up, 0, 255).astype(np.uint8)

    # Save diagnostic crops before repacking
    Image.fromarray(out_bc_u8, mode="RGB").resize((1024, 1024), Image.LANCZOS).save(
        os.path.join(SCRATCH_DIR, "cr90_remaster_bc.png")
    )
    # Crop centered on bow/diplomatic stripe + panel detail region
    Image.fromarray(out_bc_u8[260:772, 320:832], mode="RGB").save(
        os.path.join(SCRATCH_DIR, "cr90_remaster_crop512.png")
    )

    # Encode and rebuild BIN chunk cleanly preserving non-image bufferViews
    new_blobs = {
        0: encode_jpeg(out_bc_u8, quality=92),
        1: encode_jpeg(out_nrm_u8, quality=92),
        2: encode_jpeg(out_orm_u8, quality=90),
        3: encode_jpeg(out_emi_u8, quality=90),
    }

    img_bvs = {}
    for ii in new_blobs:
        img_bvs[gltf["images"][ii]["bufferView"]] = ii

    new_bin = bytearray()
    for bvi, bv in enumerate(gltf["bufferViews"]):
        pad = (-len(new_bin)) % 4
        if pad:
            new_bin.extend(b"\x00" * pad)
        if bvi in img_bvs:
            blob = new_blobs[img_bvs[bvi]]
            bv["byteOffset"] = len(new_bin)
            bv["byteLength"] = len(blob)
            gltf["images"][img_bvs[bvi]]["mimeType"] = "image/jpeg"
            new_bin.extend(blob)
        else:
            old_off = int(bv.get("byteOffset", 0))
            old_len = int(bv["byteLength"])
            bv["byteOffset"] = len(new_bin)
            new_bin.extend(bin_bytes[old_off : old_off + old_len])

    if gltf.get("buffers"):
        gltf["buffers"][0]["byteLength"] = len(new_bin)

    # Lower emissiveFactor from [1.4, 1.4, 1.4] to [0.95, 0.95, 0.95]
    if gltf.get("materials"):
        gltf["materials"][0]["emissiveFactor"] = [0.95, 0.95, 0.95]

    write_glb(CR90_PATH, gltf, bytes(new_bin))
    new_sz = os.path.getsize(CR90_PATH)
    print(
        f"REMASTERED cr90.glb: {orig_sz/1024/1024:.2f} MB -> {new_sz/1024/1024:.2f} MB | "
        f"bc_mean={out_bc_u8.mean():.1f} bc_max={out_bc_u8.max()} "
        f"orm_mean=[{out_orm_u8[:,:,0].mean():.1f},{out_orm_u8[:,:,1].mean():.1f},{out_orm_u8[:,:,2].mean():.1f}] "
        f"emi_max={out_emi_u8.max()}"
    )


if __name__ == "__main__":
    remaster_cr90()
