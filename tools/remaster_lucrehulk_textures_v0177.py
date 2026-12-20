#!/usr/bin/env python3
"""
Remaster assets/fotg/lucrehulk.glb embedded PBR textures to crisp AAA hull plating,
clean anti-aliased CIS stripes/emblem, crisp multi-deck bay slits, matching normal
maps, and AO/Roughness/Metallic ORM maps (Omega Squadrons v0.17.7).

Preserves exact glTF UV mappings, geometry, node hierarchy, materials, and
lucrehulk_eng_EMI_85. Saves 1:1 512x512 inspection crops to scratch/diag_v0177.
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


def encode_jpeg(arr_u8, quality=90):
    buf = BytesIO()
    Image.fromarray(arr_u8, mode="RGB").save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def hash_noise_grid(h, w, cell, seed):
    rng = np.random.default_rng(seed)
    gh = max(2, h // cell + 1)
    gw = max(2, w // cell + 1)
    g = rng.uniform(-1.0, 1.0, size=(gh, gw)).astype(np.float32)
    yy = (np.arange(h, dtype=np.int32) // cell) % gh
    xx = (np.arange(w, dtype=np.int32) // cell) % gw
    return g[yy[:, None], xx[None, :]]


def smooth_fbm(h, w, seed):
    acc = np.zeros((h, w), dtype=np.float32)
    amp = 0.5
    rng = np.random.default_rng(seed)
    for freq in (16, 32, 64, 128):
        g = rng.uniform(-1.0, 1.0, size=(freq, freq)).astype(np.float32)
        im = Image.fromarray(((g * 0.5 + 0.5) * 255.0).astype(np.uint8), mode="L")
        up = np.asarray(im.resize((w, h), Image.BICUBIC), dtype=np.float32) / 255.0 * 2.0 - 1.0
        acc += up * amp
        amp *= 0.5
    return np.clip(acc, -1.0, 1.0)


def build_hull_plate_layers(h, w):
    """Build crisp staggered durasteel plating, recessed dark seams, bevels, vents, and rivets."""
    seam = np.zeros((h, w), dtype=np.float32)
    bevel = np.zeros((h, w), dtype=np.float32)
    plate_var = np.zeros((h, w), dtype=np.float32)
    height = np.zeros((h, w), dtype=np.float32)
    rivet = np.zeros((h, w), dtype=np.float32)

    configs = [
        # (cell_h, cell_w, seam_px, var_amp, depth_amp, seed)
        (64, 128, 2, 0.060, 0.55, 101),
        (32, 64, 1, 0.042, 0.36, 202),
        (16, 32, 1, 0.024, 0.22, 303),
    ]
    yy = np.arange(h, dtype=np.int32)[:, None]
    xx = np.arange(w, dtype=np.int32)[None, :]

    for ch, cw, spx, vamp, damp, seed in configs:
        row_idx = yy // ch
        stag = (row_idx % 2) * (cw // 2)
        x_s = (xx + stag) % w
        ly = yy % ch
        lx = x_s % cw

        rng = np.random.default_rng(seed)
        nr = (h + ch - 1) // ch
        nc = (w + cw - 1) // cw
        vals = rng.uniform(-1.0, 1.0, size=(nr, nc)).astype(np.float32)
        pv = vals[row_idx % nr, (x_s // cw) % nc]
        plate_var += pv * vamp
        height += pv * damp * 0.22

        s_mask = (ly < spx) | (lx < spx)
        seam = np.maximum(seam, s_mask.astype(np.float32) * damp)
        height -= s_mask.astype(np.float32) * damp * 0.90

        b_hi = (ly == spx) | (lx == spx)
        b_lo = (ly == ch - 1) | (lx == cw - 1)
        bevel += b_hi.astype(np.float32) * damp * 0.32
        bevel -= b_lo.astype(np.float32) * damp * 0.20

        if ch == 64:
            # Fine corner fasteners / rivets along major plate borders
            r_cond = (
                ((ly == 5) | (ly == ch - 6))
                & ((lx == 8) | (lx == 24) | (lx == cw - 24) | (lx == cw - 8))
            )
            rivet = np.maximum(rivet, r_cond.astype(np.float32))
            # Recessed micro-vents inside ~14% of major plates
            vmask_plate = rng.random((nr, nc)) < 0.14
            in_vp = vmask_plate[row_idx % nr, (x_s // cw) % nc]
            in_box = in_vp & (ly >= 18) & (ly < 30) & (lx >= 18) & (lx < 46)
            slit = in_box & ((ly % 3) == 0)
            seam = np.maximum(seam, slit.astype(np.float32) * 0.72)
            height -= slit.astype(np.float32) * 0.45

    return plate_var, seam, bevel, rivet, height


def clean_albedo_edges(pil_rgb):
    """De-block low-res upscaled stripes while keeping macro color regions crisp."""
    # Down-edge smooth on chroma only to kill 4x4 / 8x8 staircase blocks on blue diagonals
    ycbcr = pil_rgb.convert("YCbCr")
    y, cb, cr = ycbcr.split()
    y_clean = y.filter(ImageFilter.MedianFilter(size=3))
    cb_clean = cb.filter(ImageFilter.MedianFilter(size=5)).filter(ImageFilter.GaussianBlur(radius=1.1))
    cr_clean = cr.filter(ImageFilter.MedianFilter(size=5)).filter(ImageFilter.GaussianBlur(radius=1.1))
    # Subtle blend to preserve razor emblem edges in luminance
    y_arr = np.asarray(y, dtype=np.float32)
    yc_arr = np.asarray(y_clean, dtype=np.float32)
    y_sharp = np.asarray(y.filter(ImageFilter.UnsharpMask(radius=2.2, percent=135, threshold=3)), dtype=np.float32)
    # Use clean median where contrast is modest (kills JPEG stairsteps), sharp near high edges
    grad = np.abs(np.gradient(y_arr, axis=0)) + np.abs(np.gradient(y_arr, axis=1))
    edge_w = np.clip((grad - 10.0) / 28.0, 0.0, 1.0)
    y_out = yc_arr * (1.0 - edge_w) + y_sharp * edge_w
    y_img = Image.fromarray(np.clip(y_out, 0, 255).astype(np.uint8), mode="L")
    return Image.merge("YCbCr", (y_img, cb_clean, cr_clean)).convert("RGB")


def height_to_normal(height, strength=3.6):
    # Sobel periodic gradients
    hp = np.pad(height, 1, mode="wrap")
    gx = (
        (hp[:-2, 2:] + 2.0 * hp[1:-1, 2:] + hp[2:, 2:])
        - (hp[:-2, :-2] + 2.0 * hp[1:-1, :-2] + hp[2:, :-2])
    )
    gy = (
        (hp[2:, :-2] + 2.0 * hp[2:, 1:-1] + hp[2:, 2:])
        - (hp[:-2, :-2] + 2.0 * hp[:-2, 1:-1] + hp[:-2, 2:])
    )
    nx = -gx * strength
    ny = gy * strength
    nz = np.ones_like(height, dtype=np.float32)
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    rgb = np.stack([nx * inv_l * 0.5 + 0.5, ny * inv_l * 0.5 + 0.5, nz * inv_l * 0.5 + 0.5], axis=-1)
    return np.clip(rgb * 255.0, 0.0, 255.0).astype(np.uint8)


def blend_normals(orig_nrm_u8, detail_nrm_u8, detail_weight=0.72):
    # Reoriented / partial-derivative normal blend
    a = orig_nrm_u8.astype(np.float32) / 255.0 * 2.0 - 1.0
    b = detail_nrm_u8.astype(np.float32) / 255.0 * 2.0 - 1.0
    nx = a[:, :, 0] * 0.55 + b[:, :, 0] * detail_weight
    ny = a[:, :, 1] * 0.55 + b[:, :, 1] * detail_weight
    nz = np.maximum(0.25, a[:, :, 2] * 0.65 + b[:, :, 2] * 0.35)
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    out = np.stack([nx * inv_l * 0.5 + 0.5, ny * inv_l * 0.5 + 0.5, nz * inv_l * 0.5 + 0.5], axis=-1)
    return np.clip(out * 255.0, 0.0, 255.0).astype(np.uint8)


def remaster_main_hull(bc_pil, nrm_pil, orm_pil):
    w, h = bc_pil.size
    clean_rgb = np.asarray(clean_albedo_edges(bc_pil), dtype=np.float32) / 255.0

    # Sharpen CIS navy stripe edges via soft chroma sigmoid (keeps white emblem untouched)
    r, g, b = clean_rgb[:, :, 0], clean_rgb[:, :, 1], clean_rgb[:, :, 2]
    blue_excess = b - 0.5 * (r + g)
    # Remove mild compression fringe inside stripes while keeping crisp anti-aliased edge
    blue_mask = np.clip((blue_excess - 0.035) / 0.085, 0.0, 1.0)
    # Smoothstep anti-aliased mask
    blue_mask = blue_mask * blue_mask * (3.0 - 2.0 * blue_mask)
    lum = 0.299 * r + 0.587 * g + 0.114 * b

    # Detect bright Trade Federation / CIS emblem (high lum, low chroma)
    emblem_mask = np.clip((lum - 0.62) / 0.18, 0.0, 1.0) * (1.0 - blue_mask)

    # Rebalance steel base + rich weathered CIS navy stripes
    steel = np.stack([lum * 0.96, lum * 0.985, lum * 1.015], axis=-1)
    navy_val = np.clip(lum * 1.25 + 0.10, 0.16, 0.58)
    cis_blue = np.stack([navy_val * 0.34, navy_val * 0.42, navy_val * 0.92], axis=-1)
    base = steel * (1.0 - blue_mask[:, :, None]) + cis_blue * blue_mask[:, :, None]
    base = base * (1.0 - emblem_mask[:, :, None]) + clean_rgb * emblem_mask[:, :, None]

    # Add multi-scale razor-sharp durasteel hull plating + seams + bevels + rivets
    plate_var, seam, bevel, rivet, height = build_hull_plate_layers(h, w)
    soot = smooth_fbm(h, w, 777) * 0.055
    fine_grain = hash_noise_grid(h, w, 2, 888) * 0.016

    # Protect bright emblem slightly from heavy dark seams
    seam_w = seam * (1.0 - emblem_mask * 0.45)
    mod = 1.0 + plate_var + soot + fine_grain + bevel * 0.12 - rivet * 0.18
    out_rgb = base * mod[:, :, None] * (1.0 - seam_w[:, :, None] * 0.56)
    # Slight directional brushed metal highlight along horizontal ring plates
    out_u8 = np.clip(out_rgb * 255.0, 0.0, 255.0).astype(np.uint8)

    # Normal map from crisp hull plating blended over original macro relief
    orig_nrm_u8 = np.asarray(nrm_pil.resize((w, h), Image.BICUBIC), dtype=np.uint8)
    det_nrm_u8 = height_to_normal(height, strength=3.4)
    nrm_out_u8 = blend_normals(orig_nrm_u8, det_nrm_u8, detail_weight=0.82)

    # ORM map (1024x1024): R=AO, G=Roughness, B=Metallic
    ow, oh = 1024, 1024
    seam_s = np.asarray(Image.fromarray((seam_w * 255).astype(np.uint8)).resize((ow, oh), Image.BILINEAR), dtype=np.float32) / 255.0
    pvar_s = np.asarray(Image.fromarray(np.clip((plate_var + 0.15) / 0.30 * 255.0, 0, 255).astype(np.uint8)).resize((ow, oh), Image.BILINEAR), dtype=np.float32) / 255.0 - 0.5
    bmask_s = np.asarray(Image.fromarray((blue_mask * 255).astype(np.uint8)).resize((ow, oh), Image.BILINEAR), dtype=np.float32) / 255.0
    ao = np.clip(0.98 - seam_s * 0.55 - np.abs(pvar_s) * 0.12, 0.25, 1.0)
    # Weathered painted hull: steel roughness ~0.58-0.74, painted blue slightly smoother ~0.52-0.66
    rough = np.clip(0.66 + pvar_s * 0.24 - bmask_s * 0.08 + seam_s * 0.18, 0.46, 0.90)
    # Metallic: bare steel ~0.44, painted CIS stripes ~0.26
    metal = np.clip(0.44 + pvar_s * 0.12 - bmask_s * 0.18 - seam_s * 0.20, 0.16, 0.58)
    orm_out_u8 = np.clip(np.stack([ao, rough, metal], axis=-1) * 255.0, 0.0, 255.0).astype(np.uint8)
    return out_u8, nrm_out_u8, orm_out_u8


def remaster_parts_greebles(bc_pil, nrm_pil, orm_pil):
    """Replace smeared low-res bay blobs with crisp multi-deck girder ribs and slit windows."""
    w, h = bc_pil.size
    orig_rgb = np.asarray(clean_albedo_edges(bc_pil), dtype=np.float32) / 255.0
    lum = 0.299 * orig_rgb[:, :, 0] + 0.587 * orig_rgb[:, :, 1] + 0.114 * orig_rgb[:, :, 2]

    # Identify original warm-lit window regions (bright spots in original smeared texture)
    lit_region = np.clip((lum - 0.46) / 0.28, 0.0, 1.0)

    yy = np.arange(h, dtype=np.int32)[:, None]
    xx = np.arange(w, dtype=np.int32)[None, :]

    # Crisp horizontal deck ribs every 16px & 64px
    deck_band = (yy % 16)
    major_girder = (yy % 64) < 8
    sub_girder = (deck_band >= 12) | (deck_band < 2)
    vert_rib = ((xx + (yy // 16) * 23) % 48) < 3

    # Dark crisp recessed deck floor/trench + cool steel girders
    plate_var, seam, bevel, _rivet, pheight = build_hull_plate_layers(h, w)
    trench_col = np.stack([
        0.10 + plate_var * 0.28 + lum * 0.26,
        0.11 + plate_var * 0.28 + lum * 0.27,
        0.12 + plate_var * 0.30 + lum * 0.28,
    ], axis=-1)
    rib_col = np.stack([
        0.24 + plate_var * 0.35 + lum * 0.28,
        0.25 + plate_var * 0.35 + lum * 0.28,
        0.26 + plate_var * 0.36 + lum * 0.29,
    ], axis=-1)
    girder_mask = (major_girder | sub_girder | vert_rib).astype(np.float32)
    base = trench_col * (1.0 - girder_mask[:, :, None]) + rib_col * girder_mask[:, :, None]
    base *= (1.0 - seam[:, :, None] * 0.48)
    base *= (1.0 + bevel[:, :, None] * 0.10)

    # Crisp recessed multi-deck slit windows ONLY where original texture had bright bay windows
    win_cell_x = (xx + (yy // 16) * 11) % 14
    win_slit = ((deck_band >= 5) & (deck_band <= 8)) & (win_cell_x >= 3) & (win_cell_x <= 10)
    rng = np.random.default_rng(4242)
    win_keep = rng.random((h // 16 + 1, w // 14 + 1)) < 0.72
    win_on = win_slit & win_keep[yy // 16, ((xx + (yy // 16) * 11) // 14) % win_keep.shape[1]]
    win_mask = win_on.astype(np.float32) * (lit_region > 0.28).astype(np.float32)
    win_col = np.array([0.88, 0.84, 0.66], dtype=np.float32)[None, None, :]
    out_rgb = base * (1.0 - win_mask[:, :, None]) + win_col * win_mask[:, :, None]
    out_u8 = np.clip(out_rgb * 255.0, 0.0, 255.0).astype(np.uint8)

    # Crisp normal map matching deck ribs and recessed window bays
    g_height = pheight * 0.45 + major_girder.astype(np.float32) * 0.85 + sub_girder.astype(np.float32) * 0.42 + vert_rib.astype(np.float32) * 0.35 - win_mask * 0.55
    orig_nrm_u8 = np.asarray(nrm_pil.resize((w, h), Image.BICUBIC), dtype=np.uint8)
    det_nrm_u8 = height_to_normal(g_height, strength=3.6)
    nrm_out_u8 = blend_normals(orig_nrm_u8, det_nrm_u8, detail_weight=0.86)

    # ORM (1024x1024)
    ow, oh = 1024, 1024
    gm_s = np.asarray(Image.fromarray((girder_mask * 255).astype(np.uint8)).resize((ow, oh), Image.BILINEAR), dtype=np.float32) / 255.0
    wm_s = np.asarray(Image.fromarray((win_mask * 255).astype(np.uint8)).resize((ow, oh), Image.BILINEAR), dtype=np.float32) / 255.0
    ao = np.clip(0.56 + gm_s * 0.40 - wm_s * 0.15, 0.24, 1.0)
    rough = np.clip(0.72 - gm_s * 0.10 - wm_s * 0.38, 0.25, 0.88)
    metal = np.clip(0.46 + gm_s * 0.08 - wm_s * 0.34, 0.10, 0.58)
    orm_out_u8 = np.clip(np.stack([ao, rough, metal], axis=-1) * 255.0, 0.0, 255.0).astype(np.uint8)
    return out_u8, nrm_out_u8, orm_out_u8


def main():
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    glb_path = os.path.join(root, "assets", "fotg", "lucrehulk.glb")
    orig_sz = os.path.getsize(glb_path)
    gltf, bin_bytes = parse_glb(glb_path)
    os.makedirs(SCRATCH_DIR, exist_ok=True)

    # Verify expected indices
    names = [str(im.get("name", "")) for im in gltf.get("images", [])]
    print("LUCREHULK IMAGES:", list(enumerate(names)))

    parts_nrm = load_embedded_image(gltf, bin_bytes, 0)
    parts_bc = load_embedded_image(gltf, bin_bytes, 1)
    parts_orm = load_embedded_image(gltf, bin_bytes, 2)
    hull_nrm = load_embedded_image(gltf, bin_bytes, 3)
    hull_bc = load_embedded_image(gltf, bin_bytes, 4)
    hull_orm = load_embedded_image(gltf, bin_bytes, 5)

    new_hull_bc, new_hull_nrm, new_hull_orm = remaster_main_hull(hull_bc, hull_nrm, hull_orm)
    new_parts_bc, new_parts_nrm, new_parts_orm = remaster_parts_greebles(parts_bc, parts_nrm, parts_orm)

    # Save 1:1 512x512 inspection crops
    hw, hh = hull_bc.size
    Image.fromarray(new_hull_bc).crop((hw // 4, hh // 4, hw // 4 + 512, hh // 4 + 512)).save(
        os.path.join(SCRATCH_DIR, "lucrehulk_remaster_bc_crop512.png")
    )
    Image.fromarray(new_hull_bc).resize((512, 512)).save(
        os.path.join(SCRATCH_DIR, "lucrehulk_remaster_bc_full.png")
    )
    Image.fromarray(new_hull_nrm).crop((hw // 4, hh // 4, hw // 4 + 512, hh // 4 + 512)).save(
        os.path.join(SCRATCH_DIR, "lucrehulk_remaster_nrm_crop512.png")
    )
    pw, ph = parts_bc.size
    Image.fromarray(new_parts_bc).crop((pw // 4, ph // 4, pw // 4 + 512, ph // 4 + 512)).save(
        os.path.join(SCRATCH_DIR, "lucrehulk_remaster_parts_crop512.png")
    )

    # Map image index -> replacement JPEG bytes
    bv_repl = {}
    img_updates = {
        0: (encode_jpeg(new_parts_nrm, quality=88), "image/jpeg"),
        1: (encode_jpeg(new_parts_bc, quality=90), "image/jpeg"),
        2: (encode_jpeg(new_parts_orm, quality=86), "image/jpeg"),
        3: (encode_jpeg(new_hull_nrm, quality=88), "image/jpeg"),
        4: (encode_jpeg(new_hull_bc, quality=90), "image/jpeg"),
        5: (encode_jpeg(new_hull_orm, quality=86), "image/jpeg"),
    }
    for ii, (payload, mime) in img_updates.items():
        im = gltf["images"][ii]
        bvi = im["bufferView"]
        bv_repl[bvi] = payload
        im["mimeType"] = mime

    # Rebuild BIN with 4-byte alignment
    bvs = gltf["bufferViews"]
    spans = sorted((int(bv.get("byteOffset", 0)), int(bv.get("byteOffset", 0)) + int(bv["byteLength"]), i) for i, bv in enumerate(bvs))
    new_bin = bytearray()
    for _off, _end, bvi in spans:
        pad = (-len(new_bin)) % 4
        if pad:
            new_bin.extend(b"\x00" * pad)
        bv = bvs[bvi]
        if bvi in bv_repl:
            payload = bv_repl[bvi]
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
    gltf["buffers"][0]["byteLength"] = len(new_bin)

    write_glb(glb_path, gltf, bytes(new_bin))
    new_sz = os.path.getsize(glb_path)
    print(f"REMASTERED lucrehulk.glb: {orig_sz / 1e6:.2f} MB -> {new_sz / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
