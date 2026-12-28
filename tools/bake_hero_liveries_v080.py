# Bake high-resolution hero starfighter livery PNGs from embedded GLB textures
# (including film/LEGO-reference Ahsoka Eta-2 maroon/white/grey louver overhaul + R7-A7 dome).
# Strictly 7-bit ASCII.
#
# Run with:
#   blender --background --python tools/bake_hero_liveries_v080.py

import os
import json
import math
import struct
import tempfile
import bpy
import numpy as np
from mathutils import Vector

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT_DIR = os.path.join(REPO_ROOT, "assets", "liveries")
TMP_DIR = os.path.join(tempfile.gettempdir(), "omega_livery_src_tmp")


def bl_to_gltf(v):
    return Vector((v.x, v.z, -v.y))


def extract_glb_material_basecolor(rel_glb, mat_hint, fallback_idx, out_name):
    os.makedirs(TMP_DIR, exist_ok=True)
    path = os.path.join(REPO_ROOT, rel_glb)
    with open(path, "rb") as f:
        data = f.read()
    jlen, _jtype = struct.unpack_from("<II", data, 12)
    gltf = json.loads(data[20:20 + jlen].decode("utf-8"))
    bin_off = 20 + jlen
    blen, _btype = struct.unpack_from("<II", data, bin_off)
    bin_data = data[bin_off + 8:bin_off + 8 + blen]

    img_index = None
    hint_low = mat_hint.lower()
    for mat in gltf.get("materials", []):
        mname = str(mat.get("name", "")).lower()
        if mname == hint_low or hint_low in mname:
            pbr = mat.get("pbrMetallicRoughness", {})
            bct = pbr.get("baseColorTexture", {})
            if "index" in bct:
                tex = gltf["textures"][bct["index"]]
                if "source" in tex:
                    img_index = tex["source"]
                    break
    if img_index is None:
        img_index = fallback_idx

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
    print(f"EXTRACTED: {rel_glb} mat='{mat_hint}' -> img[{img_index}] {out_p}")
    return out_p


def load_rgba_topdown(img_path):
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


def dilate_fields(valid_mask, fields, iters=3):
    # Push valid pixel values into UV seam gutters to avoid mipmap bleeding
    cur_v = valid_mask.copy()
    cur_f = [f.copy() for f in fields]
    for _ in range(iters):
        for dy, dx in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            nv = np.roll(np.roll(cur_v, dy, axis=0), dx, axis=1)
            fill = (~cur_v) & nv
            if np.any(fill):
                for fi in range(len(cur_f)):
                    nf = np.roll(np.roll(cur_f[fi], dy, axis=0), dx, axis=1)
                    cur_f[fi][fill] = nf[fill]
                cur_v |= fill
    return cur_v, cur_f


def rasterize_3d_coords(w, h, tri_records):
    # Rasterize per-pixel interpolated 3D attributes (a, b, c) across UV triangles.
    # Each record: ((u0,v0), (u1,v1), (u2,v2), (a0,b0,c0), (a1,b1,c1), (a2,b2,c2))
    fa = np.zeros((h, w), dtype=np.float32)
    fb = np.zeros((h, w), dtype=np.float32)
    fc = np.zeros((h, w), dtype=np.float32)
    valid = np.zeros((h, w), dtype=bool)
    for (u0, v0), (u1, v1), (u2, v2), p0, p1, p2 in tri_records:
        x0, y0 = u0 * (w - 1), v0 * (h - 1)
        x1, y1 = u1 * (w - 1), v1 * (h - 1)
        x2, y2 = u2 * (w - 1), v2 * (h - 1)
        min_x = max(0, int(math.floor(min(x0, x1, x2))))
        max_x = min(w - 1, int(math.ceil(max(x0, x1, x2))))
        min_y = max(0, int(math.floor(min(y0, y1, y2))))
        max_y = min(h - 1, int(math.ceil(max(y0, y1, y2))))
        if min_x > max_x or min_y > max_y:
            continue
        denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(denom) < 1e-6:
            continue
        inv_d = 1.0 / denom
        xs = np.arange(min_x, max_x + 1, dtype=np.float32)[None, :]
        ys = np.arange(min_y, max_y + 1, dtype=np.float32)[:, None]
        w0 = ((y1 - y2) * (xs - x2) + (x2 - x1) * (ys - y2)) * inv_d
        w1 = ((y2 - y0) * (xs - x2) + (x0 - x2) * (ys - y2)) * inv_d
        w2 = 1.0 - w0 - w1
        inside = (w0 >= -0.008) & (w1 >= -0.008) & (w2 >= -0.008)
        if not np.any(inside):
            continue
        sl_y = slice(min_y, max_y + 1)
        sl_x = slice(min_x, max_x + 1)
        va = w0 * p0[0] + w1 * p1[0] + w2 * p2[0]
        vb = w0 * p0[1] + w1 * p1[1] + w2 * p2[1]
        vc = w0 * p0[2] + w1 * p1[2] + w2 * p2[2]
        fa[sl_y, sl_x][inside] = va[inside]
        fb[sl_y, sl_x][inside] = vb[inside]
        fc[sl_y, sl_x][inside] = vc[inside]
        valid[sl_y, sl_x] |= inside
    return valid, fa, fb, fc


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

    u = np.broadcast_to((np.arange(w, dtype=np.float32) / float(w))[None, :], (h, w))
    v = np.broadcast_to((np.arange(h, dtype=np.float32) / float(h))[:, None], (h, w))

    if is_wing_map:
        protected = is_inside_eta2_wing_emblem(u, v)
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


def extract_clean_panel_detail(arr):
    # Extract ONLY dark engraved panel seams & rivets (suppressing Obi-Wan paint color edges!)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    sat = (mx - mn) / np.maximum(mx, 1e-3)
    lum = r * 0.2126 + g * 0.7152 + b * 0.0722

    # Compute local 5x5 average of luminance & saturation gradient
    blur = np.zeros_like(lum)
    sblur = np.zeros_like(sat)
    for dy in (-2, -1, 0, 1, 2):
        blur += np.roll(lum, dy, axis=0)
        sblur += np.roll(sat, dy, axis=0)
    blur /= 5.0
    sblur /= 5.0
    blur2 = np.zeros_like(lum)
    sblur2 = np.zeros_like(sat)
    for dx in (-2, -1, 0, 1, 2):
        blur2 += np.roll(blur, dx, axis=1)
        sblur2 += np.roll(sblur, dx, axis=1)
    blur2 /= 5.0
    sblur2 /= 5.0

    # Wherever saturation transitions abruptly (Obi-Wan decals/stripes/circles), suppress high-pass seam ghost!
    sat_edge = np.abs(sat - sblur2) > 0.045
    ratio = lum / np.maximum(blur2, 0.08)
    # Keep ONLY dark panel lines & rivets (ratio < 0.96) where saturation is steady
    detail = np.where(sat_edge, 1.0, np.clip(0.98 + (ratio - 1.0) * 1.10, 0.56, 1.03))
    return detail


def draw_republic_open_circle(rgb, u, v, cu, cv, rad):
    du = u - cu
    dv = v - cv
    dist = np.sqrt(du * du + dv * dv)
    ang = np.arctan2(dv, du)
    in_disc = dist <= rad
    rgb[in_disc] = np.array([0.93, 0.92, 0.89], dtype=np.float32)
    outer_ring = (dist >= rad * 0.74) & (dist <= rad * 0.91)
    hub_ring = (dist >= rad * 0.24) & (dist <= rad * 0.39)
    spokes = (dist >= rad * 0.34) & (dist <= rad * 0.78) & (np.abs(np.sin(ang * 4.0)) < 0.22)
    rgb[outer_ring | hub_ring | spokes] = np.array([0.07, 0.08, 0.10], dtype=np.float32)


def paint_ahsoka_under_flap_bay(rgb, detail, u, v, u0, u1, v0, v1):
    su = (u - u0) / max(1e-5, (u1 - u0))
    sv = (v - v0) / max(1e-5, (v1 - v0))
    in_bay = (su >= -0.02) & (su <= 1.02) & (sv >= -0.02) & (sv <= 1.02)
    if not np.any(in_bay):
        return

    mech_grey = np.array([0.370, 0.400, 0.435], dtype=np.float32)    # #5E666F matte mechanical grey
    bay_dark = np.array([0.185, 0.205, 0.230], dtype=np.float32)
    louver_dark = np.array([0.052, 0.060, 0.070], dtype=np.float32)
    louver_hi = np.array([0.525, 0.555, 0.590], dtype=np.float32)
    bevel_rim = np.array([0.275, 0.300, 0.330], dtype=np.float32)

    d_mod = detail[:, :, None]
    rgb[in_bay] = (mech_grey * d_mod)[in_bay]

    rim = in_bay & ((su < 0.06) | (su > 0.94) | (sv < 0.07) | (sv > 0.93))
    rgb[rim] = (bevel_rim * d_mod)[rim]

    # Centered recessed mechanical radiator louver bay (matching LEGO exposed grey bay!)
    vent_box = (su >= 0.24) & (su <= 0.76) & (sv >= 0.25) & (sv <= 0.75)
    rgb[vent_box] = bay_dark
    n_louvers = 8.0
    lphase = ((sv - 0.27) / 0.46) * n_louvers
    lfrac = lphase - np.floor(lphase)
    in_slots = (su >= 0.27) & (su <= 0.73) & (sv >= 0.27) & (sv <= 0.73)
    ribs = in_slots & ((np.abs(su - 0.50) < 0.024) | (np.abs(su - 0.38) < 0.014) | (np.abs(su - 0.62) < 0.014))
    rgb[in_slots & (~ribs) & (lfrac < 0.56)] = louver_dark
    rgb[in_slots & (~ribs) & (lfrac >= 0.56) & (lfrac < 0.72)] = louver_hi
    rgb[ribs] = mech_grey * 0.92

    # Crisp mechanical stud bolts flanking the radiator louver vent
    for bu, bv in [(0.15, 0.36), (0.15, 0.64), (0.85, 0.36), (0.85, 0.64), (0.50, 0.15), (0.50, 0.85)]:
        dr = np.sqrt(((su - bu) * 1.1) ** 2 + (sv - bv) ** 2)
        rgb[in_bay & (dr < 0.040)] = bevel_rim
        rgb[in_bay & (dr < 0.024)] = mech_grey * 1.14


def paint_eta2_ahsoka_r7(out_path, size=512):
    # Crisp R7-A7 astromech dome texture matching split_astromech_domes_v0161.py UV layout
    # (u = 0.75 front photoreceptor, v = 0 crown -> v = 1 skirt)
    h = size
    w = size
    u = np.broadcast_to((np.arange(w, dtype=np.float32) / float(w))[None, :], (h, w))
    v = np.broadcast_to((np.arange(h, dtype=np.float32) / float(h))[:, None], (h, w))

    white_dome = np.array([0.93, 0.93, 0.90], dtype=np.float32)
    lime_green = np.array([0.46, 0.76, 0.14], dtype=np.float32)
    lime_dark = np.array([0.32, 0.56, 0.09], dtype=np.float32)
    charcoal = np.array([0.16, 0.18, 0.20], dtype=np.float32)
    gunmetal = np.array([0.36, 0.39, 0.42], dtype=np.float32)

    img = np.zeros((h, w, 4), dtype=np.float32)
    img[:, :, :3] = white_dome[None, None, :]
    img[:, :, 3] = 1.0
    rgb = img[:, :, :3]

    rgb += (np.sin(u * 180.0 + v * 30.0) * 0.008)[:, :, None]

    # Crown green circular cap & 6 curved lime-green radiating panels (matching LEGO R7-A7!)
    rgb[v < 0.065] = lime_green
    crown_band = (v >= 0.085) & (v <= 0.28)
    wedge_phase = (u * 6.0 + 0.25) % 1.0
    rgb[crown_band & (np.abs(wedge_phase - 0.5) < 0.36)] = lime_green

    # Equatorial lime-green trapezoidal chevron panels (v in 0.35..0.64)
    eq_band = (v >= 0.35) & (v <= 0.64)
    eq_phase = (u * 8.0) % 1.0
    half_w = 0.24 + 0.14 * np.clip((v - 0.35) / 0.29, 0.0, 1.0)
    rgb[eq_band & (np.abs(eq_phase - 0.5) < half_w)] = lime_green
    rgb[(v >= 0.61) & (v <= 0.64) & (np.abs(eq_phase - 0.5) < half_w)] = lime_dark

    # Lower mechanical trim ring & green skirt stripe
    rgb[(v >= 0.69) & (v <= 0.76)] = gunmetal
    rgb[(v >= 0.77) & (v <= 0.84)] = lime_green * 0.92
    rgb[v > 0.85] = np.array([0.13, 0.15, 0.18], dtype=np.float32)

    # Front Primary Photoreceptor Housing at u=0.75
    du_front = np.abs(((u - 0.75 + 0.5) % 1.0) - 0.5)
    rgb[(du_front < 0.075) & (v >= 0.35) & (v <= 0.57)] = charcoal
    lens_r = np.sqrt((du_front / 0.042) ** 2 + ((v - 0.46) / 0.068) ** 2)
    rgb[lens_r < 1.0] = np.array([0.04, 0.05, 0.07], dtype=np.float32)
    glint_r = np.sqrt(((du_front - 0.012) / 0.014) ** 2 + ((v - 0.435) / 0.020) ** 2)
    rgb[glint_r < 1.0] = np.array([0.46, 0.56, 0.66], dtype=np.float32)

    # Secondary radar eye at u=0.85
    du_led = np.abs(((u - 0.85 + 0.5) % 1.0) - 0.5)
    led_ring = np.sqrt((du_led / 0.024) ** 2 + ((v - 0.61) / 0.036) ** 2)
    rgb[led_ring < 1.0] = charcoal
    rgb[led_ring < 0.62] = np.array([0.92, 0.72, 0.14], dtype=np.float32)

    # Front logic function display bar at u=0.64
    du_log = np.abs(((u - 0.64 + 0.5) % 1.0) - 0.5)
    rgb[(du_log < 0.038) & (v >= 0.57) & (v <= 0.65)] = charcoal
    rgb[(du_log < 0.028) & (v >= 0.59) & (v <= 0.63) & (((u * 120.0).astype(np.int32) % 2) == 0)] = np.array([0.45, 0.92, 0.30], dtype=np.float32)

    for sv in [0.072, 0.30, 0.665, 0.765, 0.855]:
        rgb[np.abs(v - sv) < 0.0045] *= 0.36
    rgb[(v > 0.30) & (v < 0.67) & (np.abs(((u * 8.0) % 1.0) - 0.5) > 0.488)] *= 0.44

    save_rgba_topdown(img, w, h, out_path)


def paint_eta2_ahsoka(body_src, wing_src, out_hull, out_wing, out_r7):
    body_arr, bw, bh = load_rgba_topdown(body_src)
    wing_arr, ww, wh = load_rgba_topdown(wing_src)

    # Import assets/fotg/eta2_obiwan.glb to get EXACT per-pixel 3D coordinates across ALL surfaces!
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(REPO_ROOT, "assets", "fotg", "eta2_obiwan.glb"))
    hull = bpy.data.objects["hull"]
    h_mesh = hull.data
    h_mw = hull.matrix_world
    h_uv = h_mesh.uv_layers.active.data
    h_mats = [m.name if m else "" for m in h_mesh.materials]
    h_gv = [bl_to_gltf(h_mw @ v.co) for v in h_mesh.vertices]

    # Collect canopy glass vertices for smooth per-pixel distance to glass struts
    glass_pts = []
    for p in h_mesh.polygons:
        if h_mats[p.material_index] == "Eta2_Glass":
            for vi in p.vertices:
                glass_pts.append(h_gv[vi])
    glass_arr = np.array([[p.x, p.y, p.z] for p in glass_pts], dtype=np.float32)

    body_tris = []
    wing_tris = []
    for p in h_mesh.polygons:
        mn = h_mats[p.material_index]
        if mn not in ("Eta2_Body", "Eta2_Wings"):
            continue
        l_idxs = list(p.loop_indices)
        uvs = [(h_uv[li].uv.x % 1.0, (1.0 - h_uv[li].uv.y) % 1.0) for li in l_idxs]
        pts = [h_gv[h_mesh.loops[li].vertex_index] for li in l_idxs]
        if mn == "Eta2_Body":
            for k in range(1, len(uvs) - 1):
                body_tris.append((
                    uvs[0], uvs[k], uvs[k + 1],
                    (pts[0].x, pts[0].y, pts[0].z),
                    (pts[k].x, pts[k].y, pts[k].z),
                    (pts[k + 1].x, pts[k + 1].y, pts[k + 1].z),
                ))
        else:
            for k in range(1, len(uvs) - 1):
                wing_tris.append((
                    uvs[0], uvs[k], uvs[k + 1],
                    (pts[0].x, pts[0].y, pts[0].z),
                    (pts[k].x, pts[k].y, pts[k].z),
                    (pts[k + 1].x, pts[k + 1].y, pts[k + 1].z),
                ))

    # Collect ALL outward-facing flap triangles across all 4 Wing* objects!
    # Map each vertex directly into normalized flap (s, t, outward_flag):
    #   s = 0.0 at outer wingtip hinge -> 1.0 at inner free tip
    #   t = -1.0 at rear edge (Z=-2.519) -> +1.0 at front edge (Z=-0.200)
    flap_outer_tris = []
    flap_edge_tris = []
    for fn in ["WingTopLeft", "WingTopRight", "WingBottomLeft", "WingBottomRight"]:
        fobj = bpy.data.objects.get(fn)
        if fobj is None:
            continue
        fm = fobj.data
        fmw = fobj.matrix_world
        fuv = fm.uv_layers.active.data
        is_left = "Left" in fn
        is_top = "Top" in fn
        fgv = [bl_to_gltf(fmw @ v.co) for v in fm.vertices]

        def flap_st(gv):
            if is_top:
                s_val = (gv.y - (-0.304)) / (1.551 - (-0.304))
            else:
                s_val = (-0.368 - gv.y) / (-0.368 - (-2.268))
            t_val = 2.0 * (gv.z - (-2.519)) / (-0.200 - (-2.519)) - 1.0
            return (s_val, t_val, 1.0)

        for p in fm.polygons:
            n_g = bl_to_gltf((fmw.to_3x3() @ p.normal).normalized())
            outward = (n_g.x > 0.30) if is_left else (n_g.x < -0.30)
            inward = (n_g.x < -0.30) if is_left else (n_g.x > 0.30)
            if inward:
                continue
            l_idxs = list(p.loop_indices)
            uvs = [(fuv[li].uv.x % 1.0, (1.0 - fuv[li].uv.y) % 1.0) for li in l_idxs]
            sts = [flap_st(fgv[fm.loops[li].vertex_index]) for li in l_idxs]
            # Exclude faces mapped inside the dark inner radiator box or inner hex frames
            au = sum(t[0] for t in uvs) / float(len(uvs))
            av = sum(t[1] for t in uvs) / float(len(uvs))
            if (0.615 <= au <= 0.768 and av <= 0.615) or (au <= 0.615 and av >= 0.785):
                continue
            target = flap_outer_tris if outward else flap_edge_tris
            for k in range(1, len(uvs) - 1):
                target.append((uvs[0], uvs[k], uvs[k + 1], sts[0], sts[k], sts[k + 1]))

    # Rasterize per-pixel 3D positions!
    b_val, b_px, b_py, b_pz = rasterize_3d_coords(bw, bh, body_tris)
    b_val, (b_px, b_py, b_pz) = dilate_fields(b_val, [b_px, b_py, b_pz], iters=4)

    f_val, f_s, f_t, _f_d = rasterize_3d_coords(bw, bh, flap_outer_tris)
    f_val, (f_s, f_t) = dilate_fields(f_val, [f_s, f_t], iters=5)

    fe_val, fe_s, fe_t, _fe_d = rasterize_3d_coords(bw, bh, flap_edge_tris)
    fe_val, (fe_s, fe_t) = dilate_fields(fe_val, [fe_s, fe_t], iters=3)

    w_val, w_px, w_py, w_pz = rasterize_3d_coords(ww, wh, wing_tris)
    w_val, (w_px, w_py, w_pz) = dilate_fields(w_val, [w_px, w_py, w_pz], iters=4)

    # Color Palette matching Ahsoka Eta-2 LEGO & Clone Wars reference
    maroon = np.array([0.365, 0.096, 0.076], dtype=np.float32)       # #5D1813 rich deep burgundy-maroon
    maroon_dark = np.array([0.140, 0.034, 0.028], dtype=np.float32)  # crisp dark flap seam lines
    white = np.array([0.925, 0.915, 0.885], dtype=np.float32)        # crisp Republic off-white
    cowl_grey = np.array([0.560, 0.590, 0.625], dtype=np.float32)    # rear dome grey dorsal cap
    light_trim = np.array([0.820, 0.835, 0.855], dtype=np.float32)   # crisp light-grey inner flap frame
    charcoal = np.array([0.095, 0.108, 0.125], dtype=np.float32)     # dark charcoal-gunmetal solar mesh
    rib_grey = np.array([0.245, 0.265, 0.290], dtype=np.float32)
    nozzle_dark = np.array([0.200, 0.215, 0.238], dtype=np.float32)
    yellow = np.array([0.960, 0.770, 0.120], dtype=np.float32)       # tiny warm yellow corner notches

    # =========================================================================
    # 1. PAINT AHSOKA HULL / BODY / FLAPS (eta2_ahsoka_hull.png)
    # =========================================================================
    ub = np.broadcast_to((np.arange(bw, dtype=np.float32) / float(bw))[None, :], (bh, bw))
    vb = np.broadcast_to((np.arange(bh, dtype=np.float32) / float(bh))[:, None], (bh, bw))
    b_detail = extract_clean_panel_detail(body_arr)
    bd3 = b_detail[:, :, None]

    out_b = body_arr.copy()
    rb = out_b[:, :, :3]
    br, bg, bb = body_arr[:, :, 0], body_arr[:, :, 1], body_arr[:, :, 2]
    b_mx = np.maximum(np.maximum(br, bg), bb)
    b_mn = np.minimum(np.minimum(br, bg), bb)
    b_sat = (b_mx - b_mn) / np.maximum(b_mx, 1e-3)
    b_lum = br * 0.2126 + bg * 0.7152 + bb * 0.0722

    # Deduplicate canopy glass vertices + add dense edge midpoints so white canopy struts have ZERO scallops!
    g_pts_dense = list(glass_pts)
    for p in h_mesh.polygons:
        if h_mats[p.material_index] == "Eta2_Glass":
            vs = [h_gv[vi] for vi in p.vertices]
            for k in range(len(vs)):
                a = vs[k]
                b = vs[(k + 1) % len(vs)]
                for frac in (0.25, 0.5, 0.75):
                    g_pts_dense.append(a.lerp(b, frac))
    g_arr_all = np.array([[p.x, p.y, p.z] for p in g_pts_dense], dtype=np.float32)
    g_sub = np.unique(np.round(g_arr_all, 3), axis=0)
    main_body_px = b_val & (ub < 0.618) & (vb < 0.782)
    cockpit_cand = main_body_px & (b_pz >= -2.55) & (b_pz <= -0.35) & (b_py > -0.05)
    min_gdist = np.full((bh, bw), 9.9, dtype=np.float32)
    cy, cx = np.where(cockpit_cand)
    if len(cy) > 0:
        pts_c = np.stack([b_px[cy, cx], b_py[cy, cx], b_pz[cy, cx]], axis=1)
        chunk = 8192
        d_out = np.empty(len(cy), dtype=np.float32)
        for i0 in range(0, len(cy), chunk):
            sub = pts_c[i0:i0 + chunk]
            d2 = np.sum((sub[:, None, :] - g_sub[None, :, :]) ** 2, axis=2)
            d_out[i0:i0 + chunk] = np.sqrt(np.min(d2, axis=1))
        min_gdist[cy, cx] = d_out

    # Main fuselage & cockpit painting (ZERO jagged triangle sawtooth, ZERO strut scallops!)
    is_nozzle = main_body_px & (b_pz <= -3.64)
    is_rear_cowl = main_body_px & (b_pz > -3.64) & (b_pz < -2.88)
    is_rear_cap = is_rear_cowl & (np.abs(b_px) < 0.29) & (b_py > 0.56) & (b_pz < -3.00)
    is_canopy_strut = cockpit_cand & (
        ((min_gdist < 0.148) & (b_py > 0.50) & (b_pz >= -2.44))
        | ((min_gdist < 0.130) & (b_pz > -0.82) & (b_py > 0.04))
    )
    is_belly = main_body_px & (b_pz >= -2.88) & (b_py < -0.18) & (~is_canopy_strut)
    is_fuselage_maroon = main_body_px & (~is_nozzle) & (~is_rear_cowl) & (~is_canopy_strut) & (~is_belly)

    rb[is_fuselage_maroon] = (maroon * bd3)[is_fuselage_maroon]
    rb[is_belly] = (white * np.clip(bd3, 0.76, 1.03))[is_belly]
    rb[is_rear_cowl] = (white * np.clip(bd3, 0.78, 1.03))[is_rear_cowl]
    rb[is_rear_cap] = (cowl_grey * bd3)[is_rear_cap]
    rb[is_canopy_strut] = (white * np.clip(bd3, 0.82, 1.03))[is_canopy_strut]
    rb[is_nozzle] = (nozzle_dark * bd3)[is_nozzle]

    # Subtle crisp dark hairline seam separating white rear dome cowl from maroon collar
    cowl_seam = main_body_px & (np.abs(b_pz - (-2.88)) < 0.022) & (b_py > 0.0)
    rb[cowl_seam] = maroon_dark

    # Small flap-edge maroon strips at bottom-left (u < 0.095, v in 0.63..0.81)
    edge_strips = (ub < 0.095) & (vb >= 0.630) & (vb <= 0.815) & (b_sat > 0.14)
    rb[edge_strips] = (maroon * bd3)[edge_strips]

    # Two crisp Republic Open Circle Fleet roundels sitting cleanly on the dark maroon rear canopy collar!
    draw_republic_open_circle(rb, ub, vb, 0.520, 0.274, 0.0175)
    draw_republic_open_circle(rb, ub, vb, 0.520, 0.350, 0.0175)

    # =========================================================================
    # 1B. PAINT ALL 4 OUTER WING FLAPS SEAMLESSLY IN EXACT 3D (s, t) SPACE!
    # Covers BOTH the perimeter island (u=0.77..0.99) AND center rectangle (u=0.615..0.825)!
    # =========================================================================
    # First paint base flap edges crisp off-white/maroon
    rb[fe_val & (~f_val)] = (white * np.clip(bd3, 0.80, 1.03))[fe_val & (~f_val)]
    # Fallback maroon on top-right flap column gutter
    rb[(ub >= 0.766) & (vb <= 0.645) & (~f_val) & (~fe_val)] = maroon

    # Now compute the exact LEGO-reference outer flap pattern directly on f_val using per-pixel (f_s, f_t)!
    # f_s = 0.0 at outer wingtip hinge -> 1.0 at inner free tip
    # f_t = -1.0 at rear edge -> +1.0 at front edge
    half_w = np.where(
        f_s < 0.25,
        0.72 + np.clip(f_s / 0.25, 0.0, 1.0) * 0.28,
        1.00 - np.clip((f_s - 0.25) / 0.75, 0.0, 1.0) * 0.44,
    )
    d_side = (half_w - np.abs(f_t)) * 0.82
    d_edge = np.minimum(np.minimum(f_s, 1.0 - f_s), d_side)

    # Base deep dark maroon field across ENTIRE outer flap (perimeter + center rectangle!)
    rb[f_val] = (maroon * bd3)[f_val]

    # Crisp WHITE outer border rim around entire hexagonal flap contour
    border_w = np.where(f_s < 0.12, 0.048, 0.070)
    is_f_border = f_val & (d_edge <= border_w)
    rb[is_f_border] = (white * np.clip(bd3, 0.82, 1.03))[is_f_border]

    # Crisp dark maroon inner pinstripe hugging the white outer rim
    is_f_pin = f_val & (d_edge > border_w) & (d_edge <= border_w + 0.015)
    rb[is_f_pin] = maroon_dark

    inner_f = f_val & (d_edge > border_w + 0.012)

    # Iconic sweeping curved WHITE wedge / boomerang arc (matching uploaded_media_1797713664076.jpg!):
    # - Dark maroon strip along outer hinge edge (f_s < s_top)
    # - Bold sweeping white boomerang widest at REAR (f_t ~ -0.85, s in 0.14..0.70),
    #   curving cleanly across outer half and tapering to a razor-sharp point at FRONT-OUTER (f_t ~ +0.72)!
    s_top = 0.14 + 0.06 * f_t + 0.08 * f_t * f_t
    s_bot = 0.36 - 0.31 * f_t + 0.14 * f_t * f_t
    is_boomerang = inner_f & (f_s >= s_top) & (f_s <= s_bot) & (f_t <= 0.74)
    rb[is_boomerang] = (white * np.clip(bd3, 0.82, 1.03))[is_boomerang]

    # Hairline dark maroon outlines hugging the curved edges of the white boomerang
    is_boom_edge = inner_f & (f_t <= 0.74) & (s_bot > s_top) & (
        (np.abs(f_s - s_top) < 0.013) | (np.abs(f_s - s_bot) < 0.013)
    )
    rb[is_boom_edge] = maroon_dark

    # Two crisp dark radial seam lines crossing straight hinge-to-tip (matching LEGO flap!)
    f_seam1 = inner_f & (np.abs(f_t - (-0.22)) < 0.014)
    f_seam2 = inner_f & (np.abs(f_t - 0.26) < 0.014)
    rb[f_seam1 | f_seam2] = maroon_dark

    # Two tiny WARM YELLOW triangular corner notches near the two inner narrow-edge corners!
    in_y_zone = inner_f & (f_s >= 0.78) & (f_s <= 0.925) & (d_side <= 0.20)
    y_tri = (f_s - 0.78) * 1.15 > (half_w - np.abs(f_t) - 0.070)
    rb[in_y_zone & y_tri] = yellow

    # =========================================================================
    # 1C. PAINT ALL 4 INNER FLAP SOLAR RADIATOR GRIDS & CRISP LIGHT-GREY FRAMES!
    # =========================================================================
    in_rad = (ub >= 0.618) & (ub <= 0.768) & (vb <= 0.612)
    gx = np.abs(np.sin(ub * 480.0 * math.pi))
    gy = np.abs(np.sin(vb * 480.0 * math.pi))
    mesh_pat = 0.72 + 0.38 * np.minimum(gx, gy)
    rad_rgb = charcoal[None, None, :] * mesh_pat[:, :, None]
    ribs = (np.abs(((ub - 0.618) / 0.150) - 0.50) < 0.032) | (np.abs(((vb * 4.0) % 1.0) - 0.50) < 0.025)
    rb[in_rad] = rad_rgb[in_rad]
    rb[in_rad & ribs] = rib_grey

    in_hex_zone = (ub <= 0.615) & (vb >= 0.785)
    hex_border = in_hex_zone & (b_sat > 0.14) & (br > bb * 1.15)
    hex_interior = in_hex_zone & (~hex_border) & (b_lum > 0.35)
    gx_h = np.abs(np.sin((ub + vb) * 260.0 * math.pi))
    gy_h = np.abs(np.sin((ub - vb) * 260.0 * math.pi))
    mesh_h = 0.74 + 0.34 * np.minimum(gx_h, gy_h)
    rb[hex_interior] = (charcoal[None, None, :] * mesh_h[:, :, None])[hex_interior]
    hex_ribs = hex_interior & ((np.abs(((ub * 8.0) % 1.0) - 0.5) < 0.035) | (np.abs(vb - 0.895) < 0.004))
    rb[hex_ribs] = rib_grey * 1.08
    rb[hex_border] = (light_trim * np.clip(bd3, 0.84, 1.03))[hex_border]

    out_b[:, :, :3] = np.clip(rb, 0.0, 1.0)
    save_rgba_topdown(out_b, bw, bh, out_hull)

    # =========================================================================
    # 2. PAINT AHSOKA WINGS & UNDER-FLAP RECESSED GREY BAYS (eta2_ahsoka_wing.png)
    # =========================================================================
    uw = np.broadcast_to((np.arange(ww, dtype=np.float32) / float(ww))[None, :], (wh, ww))
    vw = np.broadcast_to((np.arange(wh, dtype=np.float32) / float(wh))[:, None], (wh, ww))
    w_detail = extract_clean_panel_detail(wing_arr)
    wd3 = w_detail[:, :, None]

    out_w = wing_arr.copy()
    rw = out_w[:, :, :3]
    wr, wg, wb = wing_arr[:, :, 0], wing_arr[:, :, 1], wing_arr[:, :, 2]
    w_lum = wr * 0.2126 + wg * 0.7152 + wb * 0.0722

    droid_sq = (uw >= 0.482) & (uw <= 0.600) & (vw >= 0.646) & (vw <= 0.748)
    gunmetal_zone = (uw >= 0.460) & (vw >= 0.750)
    emblem_dist = np.sqrt((uw - 0.195) ** 2 + (vw - 0.608) ** 2)
    roundel_zone = emblem_dist <= 0.019

    # Base upper & lower wings -> uniform rich dark burgundy-maroon with clean panel seams & rivets!
    wing_paintable = (uw <= 0.765) & (vw <= 0.655) & (~droid_sq) & (~gunmetal_zone) & (~roundel_zone) & (w_lum > 0.08)
    rw[wing_paintable] = (maroon * wd3)[wing_paintable]

    # Per-pixel razor-sharp WHITE wing markings matching uploaded_media_1797713664076.jpg:
    # 1) Rear outer wingtip triangular shoulders behind the flaps (pure crisp off-white!)
    ax = np.abs(w_px)
    rear_w_px = wing_paintable & w_val & (w_pz < -2.18) & (ax > 0.96) & (w_pz < -1.72 - 0.28 * ax)
    rw[rear_w_px] = (white * np.clip(wd3, 0.84, 1.02))[rear_w_px]

    # 2) Inner forward angled white trim wedges flanking cockpit/droid socket
    inner_w_px = wing_paintable & w_val & (w_py > 0.02) & (w_pz >= -1.25) & (w_pz <= 0.35) & (ax >= 0.50) & (ax <= 1.24 - (w_pz + 1.25) * 0.40)
    rw[inner_w_px] = (white * np.clip(wd3, 0.84, 1.02))[inner_w_px]

    # 3) White inner gun-channel lip edge along twin forward forks!
    gun_lip_px = wing_paintable & w_val & (w_py > 0.0) & (w_pz >= 0.62) & (w_pz <= 2.38) & (ax >= 0.38) & (ax <= 0.61)
    rw[gun_lip_px] = (white * np.clip(wd3, 0.84, 1.02))[gun_lip_px]

    # Wing-edge strips at bottom-left
    edge_strip_w = (uw < 0.460) & (vw >= 0.655) & (w_lum > 0.14)
    rw[edge_strip_w] = (maroon * wd3)[edge_strip_w]

    # Crisp port-wing Republic Open Circle Fleet roundel
    draw_republic_open_circle(rw, uw, vw, 0.195, 0.608, 0.0165)

    # ALL 4 UNDER-FLAP RECESSED BAYS on far-right column: matte mechanical GREY + dark horizontal louvers!
    right_col = (uw >= 0.765) & (vw <= 0.745)
    rw[right_col] = (np.array([0.370, 0.400, 0.435], dtype=np.float32) * wd3)[right_col]
    paint_ahsoka_under_flap_bay(rw, w_detail, uw, vw, 0.835, 0.992, 0.012, 0.205)
    paint_ahsoka_under_flap_bay(rw, w_detail, uw, vw, 0.835, 0.992, 0.175, 0.368)
    paint_ahsoka_under_flap_bay(rw, w_detail, uw, vw, 0.835, 0.992, 0.335, 0.528)
    paint_ahsoka_under_flap_bay(rw, w_detail, uw, vw, 0.835, 0.992, 0.495, 0.688)

    # Under-flap bay side wall bars
    bay_bars = (uw >= 0.480) & (uw <= 0.622) & (vw >= 0.818) & (vw <= 0.996)
    rw[bay_bars] = (np.array([0.32, 0.35, 0.385], dtype=np.float32) * wd3)[bay_bars]
    bar_slats = bay_bars & (np.abs(np.sin(uw * 180.0)) < 0.35) & (np.abs(((vw - 0.818) / 0.044) % 1.0 - 0.5) < 0.26)
    rw[bar_slats] = np.array([0.08, 0.09, 0.105], dtype=np.float32)

    out_w[:, :, :3] = np.clip(rw, 0.0, 1.0)
    save_rgba_topdown(out_w, ww, wh, out_wing)

    # =========================================================================
    # 3. PAINT AHSOKA R7-A7 ASTROMECH DOME (eta2_ahsoka_r7.png)
    # =========================================================================
    paint_eta2_ahsoka_r7(out_r7, size=512)


def paint_vulture_tpm(src_path, out_path):
    arr, w, h = load_rgba_topdown(src_path)
    r = arr[:, :, 0]
    g = arr[:, :, 1]
    b = arr[:, :, 2]
    lum = r * 0.299 + g * 0.587 + b * 0.114
    blue_ex = np.maximum(0.0, b - r)

    u = np.broadcast_to((np.arange(w, dtype=np.float32) / float(w))[None, :], (h, w))
    v = np.broadcast_to((np.arange(h, dtype=np.float32) / float(h))[:, None], (h, w))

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
    k_tan = np.clip(0.84 + (lum - 0.40) * 0.48, 0.48, 1.12)[:, :, None]

    out = arr.copy()
    rgb = out[:, :, :3]
    rgb[is_void] = (dark_void * k_void)[is_void]
    rgb[is_gm] = (gunmetal * k_gm)[is_gm]
    rgb[is_tan] = (hull_tan * k_tan)[is_tan]
    out[:, :, :3] = np.clip(rgb, 0.0, 1.0)
    save_rgba_topdown(out, w, h, out_path)


if __name__ == "__main__":
    import sys
    ahsoka_only = "--ahsoka-only" in sys.argv
    os.makedirs(OUT_DIR, exist_ok=True)
    obi_body = extract_glb_material_basecolor("assets/fotg/eta2_obiwan.glb", "Eta2_Body", 1, "eta2_obi_body")
    obi_wing = extract_glb_material_basecolor("assets/fotg/eta2_obiwan.glb", "Eta2_Wings", 7, "eta2_obi_wing")

    paint_eta2_ahsoka(
        obi_body,
        obi_wing,
        os.path.join(OUT_DIR, "eta2_ahsoka_hull.png"),
        os.path.join(OUT_DIR, "eta2_ahsoka_wing.png"),
        os.path.join(OUT_DIR, "eta2_ahsoka_r7.png"),
    )

    if not ahsoka_only:
        xw_src = extract_glb_material_basecolor("assets/fotg/x-wing.glb", "xwing", 2, "xwing_bc")
        ana_body = extract_glb_material_basecolor("assets/fotg/eta2_anakin.glb", "Eta2_Body", 1, "eta2_ana_body")
        ana_wing = extract_glb_material_basecolor("assets/fotg/eta2_anakin.glb", "Eta2_Wings", 7, "eta2_ana_wing")
        vul_src = extract_glb_material_basecolor("assets/fotg/vulture.glb", "vulture", 2, "vulture_bc")

        paint_black_one_xwing(xw_src, os.path.join(OUT_DIR, "xwing_black_one.png"))
        paint_eta2_variant(ana_body, os.path.join(OUT_DIR, "eta2_mace_hull.png"), False, True, [0.310, 0.145, 0.550], [0.405, 0.205, 0.680], [0.770, 0.780, 0.800])
        paint_eta2_variant(ana_wing, os.path.join(OUT_DIR, "eta2_mace_wing.png"), True, True, [0.310, 0.145, 0.550], [0.405, 0.205, 0.680], [0.770, 0.780, 0.800])
        paint_eta2_variant(obi_body, os.path.join(OUT_DIR, "eta2_mustafar_hull.png"), False, False, [0.105, 0.355, 0.210], [0.145, 0.440, 0.270], [0.690, 0.720, 0.750])
        paint_eta2_variant(obi_wing, os.path.join(OUT_DIR, "eta2_mustafar_wing.png"), True, False, [0.105, 0.355, 0.210], [0.145, 0.440, 0.270], [0.690, 0.720, 0.750])
        paint_eta2_variant(obi_body, os.path.join(OUT_DIR, "eta2_utapau_hull.png"), False, False, [0.095, 0.320, 0.625], [0.150, 0.440, 0.785], [0.735, 0.760, 0.790])
        paint_eta2_variant(obi_wing, os.path.join(OUT_DIR, "eta2_utapau_wing.png"), True, False, [0.095, 0.320, 0.625], [0.150, 0.440, 0.785], [0.735, 0.760, 0.790])
        paint_vulture_tpm(vul_src, os.path.join(OUT_DIR, "vulture_tpm.png"))
    print("ALL_LIVERIES_BAKED")
