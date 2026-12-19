# Bake high-resolution hero starfighter livery PNGs from embedded GLB textures
# (ported directly from order42 fotgModels.ts paint rules).
# Strictly 7-bit ASCII.
#
# Run with:
#   blender --background --python tools/bake_hero_liveries_v080.py

import os
import json
import struct
import bpy
import numpy as np

REPO_ROOT = r"C:\Users\roese\Documents\godot-squadrons"
OUT_DIR = os.path.join(REPO_ROOT, "assets", "liveries")
TMP_DIR = r"C:\Users\roese\.t3\userdata\providers\antigravity\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch\livery_src_tmp"


def extract_glb_image(rel_glb, img_index, out_name):
    os.makedirs(TMP_DIR, exist_ok=True)
    path = os.path.join(REPO_ROOT, rel_glb)
    with open(path, "rb") as f:
        data = f.read()
    jlen, _jtype = struct.unpack_from("<II", data, 12)
    gltf = json.loads(data[20:20 + jlen].decode("utf-8"))
    bin_off = 20 + jlen
    blen, _btype = struct.unpack_from("<II", data, bin_off)
    bin_data = data[bin_off + 8:bin_off + 8 + blen]
    im = gltf["images"][img_index]
    bv = gltf["bufferViews"][im["bufferView"]]
    off = bv.get("byteOffset", 0)
    ln = bv["byteLength"]
    raw = bin_data[off:off + ln]
    mime = im.get("mimeType", "image/png")
    ext = ".jpg" if "jpeg" in mime else ".png"
    out_p = os.path.join(TMP_DIR, out_name + ext)
    with open(out_p, "wb") as f:
        f.write(raw)
    return out_p


def load_rgba_topdown(img_path):
    # bpy stores pixels bottom-to-top in float32 [0..1]; flip vertically so v=0 is top (matching order42 canvas)
    img = bpy.data.images.load(img_path, check_existing=False)
    w, h = img.size[0], img.size[1]
    arr = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(arr)
    bpy.data.images.remove(img)
    arr = arr.reshape((h, w, 4))[::-1, :, :].copy()
    return arr, w, h


def save_rgba_topdown(arr, w, h, out_path):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    flipped = np.clip(arr[::-1, :, :], 0.0, 1.0).astype(np.float32)
    img = bpy.data.images.new(os.path.basename(out_path), width=w, height=h, alpha=True)
    img.pixels.foreach_set(flipped.ravel())
    img.filepath_raw = out_path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)
    print("SAVED_LIVERY:", out_path, f"({w}x{h})", "bytes=", os.path.getsize(out_path))


def paint_black_one_xwing(src_path, out_path):
    arr, w, h = load_rgba_topdown(src_path)
    r = arr[:, :, 0]
    g = arr[:, :, 1]
    b = arr[:, :, 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = (mx - mn) / np.maximum(mx, 1e-3)
    lum = r * 0.2126 + g * 0.7152 + b * 0.0722

    stealth_black = np.array([0.095, 0.105, 0.125], dtype=np.float32)
    slate_trim = np.array([0.18, 0.20, 0.24], dtype=np.float32)
    poe_orange = np.array([0.95, 0.34, 0.06], dtype=np.float32)

    valid = lum > 0.06
    is_red = valid & (sat > 0.22) & (r > g * 1.24) & (r > b * 1.24)
    is_dark = valid & (~is_red) & (lum < 0.36)
    is_bright = valid & (~is_red) & (~is_dark) & (lum > 0.62)
    is_mid = valid & (~is_red) & (~is_dark) & (~is_bright)

    k_red = np.clip(mx / 0.52, 0.55, 1.22)[:, :, None]
    k_dark = np.maximum(0.45, lum / 0.26)[:, :, None]
    k_mid = np.clip(lum / 0.52, 0.60, 1.35)[:, :, None]

    out = arr.copy()
    rgb = out[:, :, :3]
    rgb[is_red] = (poe_orange * k_red)[is_red]
    rgb[is_dark] = (stealth_black * k_dark)[is_dark]
    rgb[is_bright] = (stealth_black * k_mid)[is_bright]
    rgb[is_mid] = (slate_trim * k_mid)[is_mid]
    out[:, :, :3] = np.clip(rgb, 0.0, 1.0)
    save_rgba_topdown(out, w, h, out_path)


def is_inside_eta2_wing_emblem(u, v):
    # Protect Republic Open Circle Fleet roundel on Eta-2 wing UV map
    cu = u - 0.175
    cv = v - 0.205
    return (cu * cu + cv * cv) <= (0.095 * 0.095)


def paint_eta2_variant(src_path, out_path, is_wing_map, is_yellow_source, primary, primary_hi, hull_silver):
    arr, w, h = load_rgba_topdown(src_path)
    r = arr[:, :, 0]
    g = arr[:, :, 1]
    b = arr[:, :, 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = (mx - mn) / np.maximum(mx, 1e-3)
    lum = r * 0.2126 + g * 0.7152 + b * 0.0722

    u = (np.arange(w, dtype=np.float32) / float(w))[None, :]
    v = (np.arange(h, dtype=np.float32) / float(h))[:, None]
    u = np.broadcast_to(u, (h, w))
    v = np.broadcast_to(v, (h, w))

    if is_wing_map:
        protected = is_inside_eta2_wing_emblem(u, v)
        # Preserve crisp white Republic kill-mark tally dashes
        kill_marks = (u >= 0.045) & (u <= 0.098) & (v >= 0.320) & (v <= 0.585) & (sat <= 0.22) & (lum >= 0.54)
        protected = protected | kill_marks
    else:
        protected = ((u >= 0.618) & (u <= 0.768) & (v <= 0.612)) | ((u >= 0.42) & (u <= 0.58) & (v >= 0.16) & (v <= 0.42))

    valid = (lum > 0.12) & (~protected)
    b_ratio = 1.32 if is_yellow_source else 1.15
    is_orig_paint = valid & (sat > 0.15) & (r > b * b_ratio)

    prim = np.array(primary, dtype=np.float32)
    prim_hi = np.array(primary_hi, dtype=np.float32)
    silv = np.array(hull_silver, dtype=np.float32)

    out = arr.copy()
    rgb = out[:, :, :3]

    if is_wing_map:
        kp = np.clip(lum / 0.36, 0.55, 1.18)[:, :, None]
        ks = np.clip(lum / 0.64, 0.52, 1.15)[:, :, None]
        hi_mask = is_orig_paint & (lum > 0.44)
        lo_mask = is_orig_paint & (lum <= 0.44)
        silv_mask = valid & (~is_orig_paint) & (lum > 0.46) & (sat <= 0.16) & (u < 0.75)
        rgb[hi_mask] = (prim_hi * kp)[hi_mask]
        rgb[lo_mask] = (prim * kp)[lo_mask]
        rgb[silv_mask] = (silv * ks)[silv_mask]
    else:
        kp = np.clip(lum / 0.36, 0.55, 1.16)[:, :, None]
        ks = np.clip(lum / 0.54, 0.50, 1.14)[:, :, None]
        top_band = valid & (u >= 0.768) & (v <= 0.642)
        paint_mask = valid & (~top_band) & is_orig_paint
        silv_mask = valid & (~top_band) & (~is_orig_paint) & (u <= 0.618) & (v <= 0.615) & (lum > 0.34) & (sat <= 0.16)
        rgb[top_band] = (prim * kp)[top_band]
        rgb[paint_mask] = (prim * kp)[paint_mask]
        rgb[silv_mask] = (silv * ks)[silv_mask]

    out[:, :, :3] = np.clip(rgb, 0.0, 1.0)
    save_rgba_topdown(out, w, h, out_path)


def paint_vulture_tpm(src_path, out_path):
    arr, w, h = load_rgba_topdown(src_path)
    r = arr[:, :, 0]
    g = arr[:, :, 1]
    b = arr[:, :, 2]
    lum = r * 0.299 + g * 0.587 + b * 0.114
    blue_ex = np.maximum(0.0, b - r)

    u = (np.arange(w, dtype=np.float32) / float(w))[None, :]
    v = (np.arange(h, dtype=np.float32) / float(h))[:, None]
    u = np.broadcast_to(u, (h, w))
    v = np.broadcast_to(v, (h, w))

    hull_tan = np.array([0.76, 0.59, 0.39], dtype=np.float32)
    gunmetal = np.array([0.38, 0.40, 0.44], dtype=np.float32)
    dark_void = np.array([0.09, 0.09, 0.10], dtype=np.float32)

    preserve_red = (r > 0.42) & ((r - np.maximum(g, b)) > 0.16)
    valid = ~preserve_red
    is_void = valid & (lum < 0.14) & (blue_ex < 0.10)
    gm1 = (u < 0.355) & (v > 0.445) & (v < 0.815) & (lum < 0.36) & (blue_ex < 0.075)
    gm2 = (
        ((u > 0.675) & (v < 0.245) & (r < 0.62)) |
        ((u > 0.605) & (u <= 0.680) & (v < 0.080) & (r < 0.56)) |
        ((u > 0.730) & (v < 0.230) & (r < 0.72)) |
        ((u > 0.860) & (v < 0.310) & (lum < 0.46) & (blue_ex < 0.16))
    )
    patch_tan = ((u > 0.195) & (u < 0.265) & (v > 0.370) & (v < 0.435)) | ((u > 0.575) & (u < 0.635) & (v > 0.465) & (v < 0.530))
    is_gm = valid & (~is_void) & (gm1 | gm2) & (~patch_tan)
    is_tan = valid & (~is_void) & (~is_gm)

    k_void = np.maximum(0.25, lum / 0.14)[:, :, None]
    k_gm = np.clip(0.78 + (lum - 0.30) * 0.55, 0.50, 1.08)[:, :, None]
    # Soft tan weathering keeping subtle panel seams
    k_tan = np.clip(0.84 + (lum - 0.40) * 0.48, 0.48, 1.12)[:, :, None]

    out = arr.copy()
    rgb = out[:, :, :3]
    rgb[is_void] = (dark_void * k_void)[is_void]
    rgb[is_gm] = (gunmetal * k_gm)[is_gm]
    rgb[is_tan] = (hull_tan * k_tan)[is_tan]
    out[:, :, :3] = np.clip(rgb, 0.0, 1.0)
    save_rgba_topdown(out, w, h, out_path)


if __name__ == "__main__":
    os.makedirs(OUT_DIR, exist_ok=True)
    xw_src = extract_glb_image("assets/fotg/x-wing.glb", 2, "xwing_bc")
    obi_body = extract_glb_image("assets/fotg/eta2_obiwan.glb", 1, "eta2_obi_body")
    obi_wing = extract_glb_image("assets/fotg/eta2_obiwan.glb", 7, "eta2_obi_wing")
    ana_body = extract_glb_image("assets/fotg/eta2_anakin.glb", 1, "eta2_ana_body")
    ana_wing = extract_glb_image("assets/fotg/eta2_anakin.glb", 7, "eta2_ana_wing")
    vul_src = extract_glb_image("assets/fotg/vulture.glb", 2, "vulture_bc")

    paint_black_one_xwing(xw_src, os.path.join(OUT_DIR, "xwing_black_one.png"))

    paint_eta2_variant(obi_body, os.path.join(OUT_DIR, "eta2_ahsoka_hull.png"), False, False, [0.420, 0.080, 0.140], [0.540, 0.125, 0.195], [0.840, 0.820, 0.780])
    paint_eta2_variant(obi_wing, os.path.join(OUT_DIR, "eta2_ahsoka_wing.png"), True, False, [0.420, 0.080, 0.140], [0.540, 0.125, 0.195], [0.840, 0.820, 0.780])

    paint_eta2_variant(ana_body, os.path.join(OUT_DIR, "eta2_mace_hull.png"), False, True, [0.310, 0.145, 0.550], [0.405, 0.205, 0.680], [0.770, 0.780, 0.800])
    paint_eta2_variant(ana_wing, os.path.join(OUT_DIR, "eta2_mace_wing.png"), True, True, [0.310, 0.145, 0.550], [0.405, 0.205, 0.680], [0.770, 0.780, 0.800])

    paint_eta2_variant(obi_body, os.path.join(OUT_DIR, "eta2_mustafar_hull.png"), False, False, [0.105, 0.355, 0.210], [0.145, 0.440, 0.270], [0.690, 0.720, 0.750])
    paint_eta2_variant(obi_wing, os.path.join(OUT_DIR, "eta2_mustafar_wing.png"), True, False, [0.105, 0.355, 0.210], [0.145, 0.440, 0.270], [0.690, 0.720, 0.750])

    paint_eta2_variant(obi_body, os.path.join(OUT_DIR, "eta2_utapau_hull.png"), False, False, [0.095, 0.320, 0.625], [0.150, 0.440, 0.785], [0.735, 0.760, 0.790])
    paint_eta2_variant(obi_wing, os.path.join(OUT_DIR, "eta2_utapau_wing.png"), True, False, [0.095, 0.320, 0.625], [0.150, 0.440, 0.785], [0.735, 0.760, 0.790])

    paint_vulture_tpm(vul_src, os.path.join(OUT_DIR, "vulture_tpm.png"))
    print("ALL_LIVERIES_BAKED")
