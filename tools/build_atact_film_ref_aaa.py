import bpy
import bmesh
import math
import os
import shutil
import numpy as np
from mathutils import Vector, Matrix, Euler

# Omega Squadrons - Film-Reference Rogue One AT-ACT AAA Sculptor & Rigger (v5)
# Strictly 7-bit ASCII. Built for Blender 5.3 -> Packed GLB for Godot 4.8.
# Photogrammetrically matched 1:1 to Rogue One AT-ACT reference silhouette:
#   Total Height H = 42.55 | Hip Height = 28.00 (65.8% H) | Hull Sill->Roof = 12.60 (29.6% H)
#   Wheelbase = 17.20 (Hip/WB = 1.628) | Hull Length = 26.20 (H/L = 1.624, HullH/L = 0.481)
#   Sun-bleached pale weathered sandy-ochre cargo bay (#D2B496 -> #E8C9AA center),
#   light Imperial grey arched underbelly girder, sleek tall legs & tight hip/knee hubs.

OUT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\atact.glb"
SCRATCH_DIR = r"C:\Users\roese\.t3\userdata\providers\antigravity\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch\atact_v3"
TEX_DIR = os.path.join(SCRATCH_DIR, "tex")
REF_IMG = r"C:\Users\roese\.t3\userdata\attachments\79538652-70f3-40d7-a49c-4a3aa2b40cbe-bc4087ab-7872-49e6-89eb-ae1279989804.jpg"

# Exact v5 Armature & Bone Coordinates (Blender world space, Z-up, -Y forward, +X left)
ARM_LOC = Vector((0.0, 4.40, 38.60))
BODY_HEAD_W = Vector((0.0, 4.40, 36.60))
NECK_PIVOT_W = Vector((0.0, -9.85, 33.10))
HEAD_REST_PITCH = 0.98  # scarif_walker.gd applies +0.98 rad around +X to bring head level

# Tall, sleek Rogue One AT-ACT leg specs (scarif_walker.gd reads rest bones directly for atact!)
LEG_SPECS = [
    {"key": "fl", "sx":  1.0, "is_front": True,  "hx":  3.82, "hy": -4.20, "kdz": -0.15},
    {"key": "fr", "sx": -1.0, "is_front": True,  "hx": -3.82, "hy": -4.20, "kdz":  1.45},
    {"key": "rl", "sx":  1.0, "is_front": False, "hx":  3.82, "hy": 13.00, "kdz": -1.45},
    {"key": "rr", "sx": -1.0, "is_front": False, "hx": -3.82, "hy": 13.00, "kdz":  0.18},
]
HIP_Z = 28.00
KNEE_Z = 15.60
ANKLE_Z = 3.20
SHIN_LEN = KNEE_Z - ANKLE_Z   # 12.400
THIGH_DZ = HIP_Z - KNEE_Z     # 12.400

# Cheek gun pivot in horizontal posed head space (compact Rogue One AT-ACT head)
CHEEK_GUN_X = 3.08
CHEEK_GUN_Y = -15.35
CHEEK_GUN_Z = 31.80
BARREL_TIP_LEN = 7.00  # exact tip at gy - 7.00 -> Godot bone local (0.0, 5.8133, 3.8992)


# ---------------------------------------------------------------------------
# 1. Procedural 2K PBR Texture Generators (ILM Durasteel + Pale Sandy-Ochre Cargo)
# ---------------------------------------------------------------------------

def _fbm_2d(res, seed, octaves=(4, 8, 16, 32, 64, 128), weights=(0.38, 0.26, 0.16, 0.10, 0.06, 0.04)):
    rng = np.random.default_rng(seed)
    acc = np.zeros((res, res), dtype=np.float32)
    w_sum = 0.0
    for freq, w in zip(octaves, weights):
        grid = rng.random((freq, freq), dtype=np.float32)
        ys = np.linspace(0.0, float(freq), res, endpoint=False, dtype=np.float32)
        xs = np.linspace(0.0, float(freq), res, endpoint=False, dtype=np.float32)
        y0 = np.floor(ys).astype(np.int32) % freq
        x0 = np.floor(xs).astype(np.int32) % freq
        y1 = (y0 + 1) % freq
        x1 = (x0 + 1) % freq
        fy = ys - np.floor(ys)
        fx = xs - np.floor(xs)
        fy = fy * fy * (3.0 - 2.0 * fy)
        fx = fx * fx * (3.0 - 2.0 * fx)
        g00 = grid[np.ix_(y0, x0)]
        g01 = grid[np.ix_(y0, x1)]
        g10 = grid[np.ix_(y1, x0)]
        g11 = grid[np.ix_(y1, x1)]
        val = (g00 * (1.0 - fx)[None, :] + g01 * fx[None, :]) * (1.0 - fy)[:, None] + \
              (g10 * (1.0 - fx)[None, :] + g11 * fx[None, :]) * fy[:, None]
        acc += val * w
        w_sum += w
    return acc / max(1e-6, w_sum)


def _streak_noise(res, seed, x_freq=64, y_freq=6):
    rng = np.random.default_rng(seed)
    grid = rng.random((y_freq, x_freq), dtype=np.float32)
    ys = np.linspace(0.0, float(y_freq), res, endpoint=False, dtype=np.float32)
    xs = np.linspace(0.0, float(x_freq), res, endpoint=False, dtype=np.float32)
    y0 = np.floor(ys).astype(np.int32) % y_freq
    x0 = np.floor(xs).astype(np.int32) % x_freq
    y1 = (y0 + 1) % y_freq
    x1 = (x0 + 1) % x_freq
    fy = ys - np.floor(ys)
    fx = xs - np.floor(xs)
    fy = fy * fy * (3.0 - 2.0 * fy)
    fx = fx * fx * (3.0 - 2.0 * fx)
    g00 = grid[np.ix_(y0, x0)]
    g01 = grid[np.ix_(y0, x1)]
    g10 = grid[np.ix_(y1, x0)]
    g11 = grid[np.ix_(y1, x1)]
    return (g00 * (1.0 - fx)[None, :] + g01 * fx[None, :]) * (1.0 - fy)[:, None] + \
           (g10 * (1.0 - fx)[None, :] + g11 * fx[None, :]) * fy[:, None]


def _height_to_normal(height, strength=2.6):
    dhdx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5 * strength
    dhdy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5 * strength
    nx = -dhdx
    ny = -dhdy
    nz = np.ones_like(height)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    rgb = np.stack([nx * inv_len * 0.5 + 0.5, ny * inv_len * 0.5 + 0.5, nz * inv_len * 0.5 + 0.5], axis=-1)
    return np.clip(rgb, 0.0, 1.0)


def _save_and_load_image(name, rgb_arr, colorspace="sRGB"):
    os.makedirs(TEX_DIR, exist_ok=True)
    h, w, _ = rgb_arr.shape
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(rgb_arr, 0.0, 1.0)

    if colorspace == "sRGB":
        s = rgba[:, :, :3]
        lin = np.where(s <= 0.04045, s / 12.92, np.power((s + 0.055) / 1.055, 2.4))
        rgba[:, :, :3] = lin

    tmp_img = bpy.data.images.new(name + "_tmp", width=w, height=h, alpha=False, float_buffer=False)
    tmp_img.colorspace_settings.name = colorspace
    tmp_img.pixels.foreach_set(rgba.ravel())
    fpath = os.path.join(TEX_DIR, f"{name}.png")
    tmp_img.filepath_raw = fpath
    tmp_img.file_format = "PNG"
    tmp_img.save()
    bpy.data.images.remove(tmp_img)

    img = bpy.data.images.load(fpath, check_existing=False)
    img.name = name
    img.colorspace_settings.name = colorspace
    img.pack()
    return img


def _build_armor_textures(res=2048):
    # ILM Rogue One weathered Imperial durasteel (#B3B0AA warm-light neutral grey):
    # Staggered armored hull plating, crisp hairline panel seams + metallic edge wear,
    # brushed rolled steel grain, realistic downward tropical rain/salt weathering streaks.
    u = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)
    U, V = np.meshgrid(u, v)

    n_broad = _fbm_2d(res, seed=111, octaves=(4, 8, 16), weights=(0.42, 0.34, 0.24))
    n_grain = _fbm_2d(res, seed=177, octaves=(32, 64, 128, 256), weights=(0.24, 0.28, 0.28, 0.20))
    n_brush_h = _streak_noise(res, seed=213, x_freq=18, y_freq=220)
    n_streaks = _streak_noise(res, seed=313, x_freq=96, y_freq=7) * 0.58 + \
                _streak_noise(res, seed=314, x_freq=192, y_freq=12) * 0.42

    h_seams = (0.04, 0.37, 0.69)
    v_seams_by_row = [
        (0.08, 0.43, 0.78),
        (0.19, 0.57, 0.88),
        (0.03, 0.34, 0.67),
    ]
    row_id = np.zeros((res, res), dtype=np.int32)
    row_id[(V >= h_seams[0]) & (V < h_seams[1])] = 0
    row_id[(V >= h_seams[1]) & (V < h_seams[2])] = 1
    row_id[(V >= h_seams[2]) | (V < h_seams[0])] = 2

    seam_mask = np.zeros((res, res), dtype=np.float32)
    edge_hi = np.zeros((res, res), dtype=np.float32)
    seam_drip = np.zeros((res, res), dtype=np.float32)
    panel_tone = np.zeros((res, res), dtype=np.float32)
    rivet_dimple = np.zeros((res, res), dtype=np.float32)

    tone_table = [
        (0.024, -0.020, 0.014, -0.010),
        (-0.016, 0.026, -0.022, 0.015),
        (0.016, -0.014, 0.022, -0.018),
    ]

    for pos in h_seams:
        dv = np.minimum(np.abs(V - pos), 1.0 - np.abs(V - pos))
        seam_mask = np.maximum(seam_mask, np.clip(1.0 - dv / 0.0014, 0.0, 1.0))
        edge_hi = np.maximum(edge_hi, np.exp(-((dv - 0.0030) / 0.0022) ** 2) * 0.58)
        below = np.mod(pos - V, 1.0)
        trail = np.exp(-below / 0.055) * (below > 0.001) * (below < 0.18) * np.clip((n_streaks - 0.34) * 1.85, 0.0, 1.0)
        seam_drip = np.maximum(seam_drip, trail)

    for r_idx, vs_list in enumerate(v_seams_by_row):
        rmask = (row_id == r_idx)
        col_idx = np.zeros((res, res), dtype=np.int32)
        for ci, vpos in enumerate(vs_list):
            col_idx += (U >= vpos).astype(np.int32)
            du = np.minimum(np.abs(U - vpos), 1.0 - np.abs(U - vpos))
            seam_mask = np.where(rmask, np.maximum(seam_mask, np.clip(1.0 - du / 0.0014, 0.0, 1.0)), seam_mask)
            edge_hi = np.where(rmask, np.maximum(edge_hi, np.exp(-((du - 0.0030) / 0.0022) ** 2) * 0.48), edge_hi)
            for hpos in h_seams:
                for off_u, off_v in ((-0.011, 0.011), (0.011, 0.011), (-0.011, -0.011), (0.011, -0.011)):
                    du_r = np.minimum(np.abs(U - (vpos + off_u) % 1.0), 1.0 - np.abs(U - (vpos + off_u) % 1.0))
                    dv_r = np.minimum(np.abs(V - (hpos + off_v) % 1.0), 1.0 - np.abs(V - (hpos + off_v) % 1.0))
                    rr = np.sqrt(du_r * du_r + dv_r * dv_r)
                    rivet_dimple = np.maximum(rivet_dimple, np.clip(1.0 - rr / 0.0022, 0.0, 1.0))
        for ci in range(4):
            panel_tone = np.where(rmask & (col_idx == ci), tone_table[r_idx][ci], panel_tone)

    surface_var = (n_broad - 0.5) * 0.095 + (n_grain - 0.5) * 0.075 + (n_brush_h - 0.5) * 0.025 + panel_tone
    general_streaks = np.clip((n_streaks - 0.52) * 1.85, 0.0, 1.0) * 0.070
    grime = np.clip(seam_mask * 0.44 + seam_drip * 0.25 + rivet_dimple * 0.30 + general_streaks, 0.0, 0.62)
    wear_bright = edge_hi * (0.45 + 0.55 * n_grain) * 0.080

    # Light weathered warm-neutral Imperial durasteel (#B3B0AA matching reference hull & legs!)
    r = 0.718 + surface_var + wear_bright - grime * 0.37
    g = 0.708 + surface_var + wear_bright - grime * 0.38
    b = 0.688 + surface_var + wear_bright - grime * 0.40
    albedo = np.stack([r, g, b], axis=-1)

    # Medium-dark weathered durasteel grey (barrels, cheek collar, bulkheads -- NOT pitch black!)
    albedo_dark = np.stack([r * 0.68, g * 0.69, b * 0.70], axis=-1)

    # Coastal salt-weathered foot durasteel
    salt_patina = np.clip((n_broad - 0.42) * 1.4, 0.0, 1.0) * 0.11 + seam_drip * 0.10
    fr = (r * 0.90) * (1.0 - salt_patina) + 0.50 * salt_patina
    fg = (g * 0.90) * (1.0 - salt_patina) + 0.49 * salt_patina
    fb = (b * 0.90) * (1.0 - salt_patina) + 0.47 * salt_patina
    albedo_foot = np.stack([fr, fg, fb], axis=-1)

    height = n_grain * 0.16 + n_brush_h * 0.06 + edge_hi * 0.08 - seam_mask * 0.68 - rivet_dimple * 0.45
    normal = _height_to_normal(height, strength=3.0)

    ao = np.clip(1.0 - seam_mask * 0.48 - rivet_dimple * 0.34 - seam_drip * 0.24 - np.clip(0.48 - n_broad, 0.0, 0.48) * 0.18, 0.42, 1.0)
    rough = np.clip(0.58 + (n_broad - 0.5) * 0.14 + (n_grain - 0.5) * 0.10 + grime * 0.24 - edge_hi * 0.14, 0.42, 0.88)
    metal = np.clip(0.24 + edge_hi * 0.18 - grime * 0.12 + (n_grain - 0.5) * 0.06, 0.10, 0.46)
    orm = np.stack([ao, rough, metal], axis=-1)

    albedo_dark_1k = albedo_dark[::2, ::2, :]
    albedo_foot_1k = albedo_foot[::2, ::2, :]

    return (
        _save_and_load_image("ATACT_Armor_Albedo", albedo, "sRGB"),
        _save_and_load_image("ATACT_Armor_Dark_Albedo", albedo_dark_1k, "sRGB"),
        _save_and_load_image("ATACT_Foot_Albedo", albedo_foot_1k, "sRGB"),
        _save_and_load_image("ATACT_Armor_Normal", normal, "Non-Color"),
        _save_and_load_image("ATACT_Armor_ORM", orm, "Non-Color"),
    )


def _build_cargo_textures(res=2048):
    # Photogrammetrically sampled Rogue One AT-ACT sun-bleached sandy-ochre cargo bay:
    # Measured directly from user's reference photo:
    #   Sun-bleached pale center: #E8C7A6 (0.910, 0.780, 0.651)
    #   Mid weathered sandy-tan:  #CFA782 (0.812, 0.655, 0.510)
    #   Lower cradle weathered:   #BD9674 (0.741, 0.588, 0.455)
    #   Weathered soot/edge rust: #684933 (warm desaturated umber, ZERO neon orange!)
    u = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)
    U, V = np.meshgrid(u, v)

    n_macro = _fbm_2d(res, seed=511, octaves=(4, 8, 16, 32), weights=(0.38, 0.30, 0.20, 0.12))
    n_mid = _fbm_2d(res, seed=512, octaves=(16, 32, 64, 128), weights=(0.30, 0.30, 0.24, 0.16))
    n_fine = _fbm_2d(res, seed=519, octaves=(96, 192), weights=(0.55, 0.45))
    n_streaks = _streak_noise(res, seed=523, x_freq=72, y_freq=6) * 0.56 + \
                _streak_noise(res, seed=524, x_freq=160, y_freq=10) * 0.44

    # Broad sun-bleached warm-sand patina across center-upper face (exact reference #EAD0B5 center!)
    center_sun = np.exp(-(((U - 0.54) / 0.46) ** 2 + ((V - 0.56) / 0.48) ** 2))
    mottle = (n_macro - 0.5) * 0.11 + (n_mid - 0.5) * 0.075 + (n_fine - 0.5) * 0.028

    base_r = 0.875 + 0.088 * center_sun + mottle
    base_g = 0.760 + 0.112 * center_sun + mottle * 0.92
    base_b = 0.640 + 0.128 * center_sun + mottle * 0.85

    # Top overhang shadow grime, bottom salt-mud scuffs & subtle side patina
    top_grime = np.exp(-((1.0 - V) / 0.068)) * (0.48 + 0.52 * n_mid)
    bot_grime = np.exp(-(V / 0.095)) * (0.50 + 0.50 * n_macro)
    side_grime = (np.exp(-(U / 0.055)) + np.exp(-((1.0 - U) / 0.055))) * (0.34 + 0.46 * n_mid)

    # Subtle weathered oil/rain streaks below the 2 capsule slots & 3 bolt bores
    slot_drips = np.zeros((res, res), dtype=np.float32)
    slot_ao = np.zeros((res, res), dtype=np.float32)
    drip_sources = [
        (0.305, 0.65, 0.022, 0.42, 0.50),
        (0.695, 0.65, 0.022, 0.42, 0.48),
        (0.500, 0.76, 0.016, 0.30, 0.42),
        (0.365, 0.32, 0.014, 0.22, 0.34),
        (0.635, 0.32, 0.014, 0.22, 0.34),
    ]
    for su, sv, width_u, drop_v, inten in drip_sources:
        below = np.clip(sv - V, 0.0, 1.0)
        in_below = (V <= sv)
        du = np.abs(U - su) / (width_u * (1.0 + below * 1.55))
        streak = in_below * np.exp(-du * du * 2.2) * np.exp(-below / max(0.05, drop_v * 0.52))
        slot_drips = np.maximum(slot_drips, streak * inten * (0.48 + 0.72 * n_streaks))

    top_drips = np.exp(-((1.0 - V) / 0.14)) * np.clip((n_streaks - 0.46) * 1.8, 0.0, 1.0) * 0.30

    for cu in (0.305, 0.695):
        du = np.abs(U - cu) / 0.022
        dv = np.abs(V - 0.735) / 0.100
        slot_ao = np.maximum(slot_ao, np.exp(-(du * du + dv * dv) * 1.8) * 0.52)
    for cu, cv in ((0.500, 0.76), (0.365, 0.32), (0.635, 0.32)):
        dr = np.sqrt(((U - cu) / 0.020) ** 2 + ((V - cv) / 0.030) ** 2)
        slot_ao = np.maximum(slot_ao, np.exp(-dr * dr * 2.0) * 0.48)
    for lu in (0.115, 0.885):
        du_l = np.abs(U - lu) / 0.070
        in_l = (V >= 0.14) & (V <= 0.78)
        slot_ao = np.maximum(slot_ao, np.where(in_l, np.exp(-du_l * du_l * 1.8) * 0.18, 0.0))

    edge_dist = np.minimum(np.minimum(U, 1.0 - U), np.minimum(V, 1.0 - V))
    chip_mask = np.clip((0.026 - edge_dist) / 0.020, 0.0, 1.0) * np.clip((n_mid - 0.48) * 2.8, 0.0, 1.0)
    chip_mask = np.clip(chip_mask + np.clip((n_fine - 0.82) * 4.5, 0.0, 1.0) * np.clip((0.060 - edge_dist) / 0.060, 0.0, 1.0), 0.0, 0.75)

    # Blend sun-bleached sandy-tan into subtle warm weathered umber grime (#745B47)
    rust_dirt = np.clip(top_grime * 0.44 + bot_grime * 0.42 + side_grime * 0.26 + slot_drips * 0.85 + top_drips * 0.85 + slot_ao * 0.28, 0.0, 0.72)
    r = base_r * (1.0 - rust_dirt * 0.46) + 0.45 * (rust_dirt * 0.46)
    g = base_g * (1.0 - rust_dirt * 0.50) + 0.36 * (rust_dirt * 0.50)
    b = base_b * (1.0 - rust_dirt * 0.54) + 0.28 * (rust_dirt * 0.54)

    r = r * (1.0 - chip_mask * 0.55) + 0.58 * (chip_mask * 0.55)
    g = g * (1.0 - chip_mask * 0.55) + 0.57 * (chip_mask * 0.55)
    b = b * (1.0 - chip_mask * 0.55) + 0.55 * (chip_mask * 0.55)
    albedo = np.stack([r, g, b], axis=-1)

    # Matching lower cradle weathered pale sandy-tan (slightly deeper matte sand, 1024x1024)
    cradle_drips = np.zeros((res, res), dtype=np.float32)
    for su in (0.37, 0.50, 0.63):
        du = np.abs(U - su) / 0.028
        cradle_drips = np.maximum(cradle_drips, np.exp(-du * du * 1.9) * np.clip(0.84 - V, 0.0, 1.0) * 0.38 * (0.55 + 0.65 * n_streaks))
    c_dirt = np.clip(top_grime * 0.38 + bot_grime * 0.32 + cradle_drips + top_drips * 0.40, 0.0, 0.66)
    cr = (base_r * 0.93) * (1.0 - c_dirt * 0.42) + 0.44 * (c_dirt * 0.42)
    cg = (base_g * 0.92) * (1.0 - c_dirt * 0.46) + 0.35 * (c_dirt * 0.46)
    cb = (base_b * 0.91) * (1.0 - c_dirt * 0.50) + 0.27 * (c_dirt * 0.50)
    cr = cr * (1.0 - chip_mask * 0.52) + 0.52 * (chip_mask * 0.52)
    cg = cg * (1.0 - chip_mask * 0.52) + 0.51 * (chip_mask * 0.52)
    cb = cb * (1.0 - chip_mask * 0.52) + 0.49 * (chip_mask * 0.52)
    albedo_cradle_1k = np.stack([cr, cg, cb], axis=-1)[::2, ::2, :]

    height = n_mid * 0.18 + n_fine * 0.14 - chip_mask * 0.36 - rust_dirt * 0.08
    normal = _height_to_normal(height, strength=2.3)

    ao = np.clip(1.0 - top_grime * 0.44 - bot_grime * 0.38 - side_grime * 0.22 - slot_ao * 0.54, 0.35, 1.0)
    rough = np.clip(0.72 + (n_macro - 0.5) * 0.14 + rust_dirt * 0.16 - chip_mask * 0.26, 0.46, 0.94)
    metal = np.clip(0.08 - rust_dirt * 0.04 + chip_mask * 0.42 + (n_mid - 0.5) * 0.03, 0.03, 0.52)
    orm = np.stack([ao, rough, metal], axis=-1)

    return (
        _save_and_load_image("ATACT_Cargo_Albedo", albedo, "sRGB"),
        _save_and_load_image("ATACT_Cradle_Albedo", albedo_cradle_1k, "sRGB"),
        _save_and_load_image("ATACT_Cargo_Normal", normal, "Non-Color"),
        _save_and_load_image("ATACT_Cargo_ORM", orm, "Non-Color"),
    )


def _build_mech_textures(res=1024):
    # Machined dark Imperial gunmetal steel (#4B4F55)
    n_macro = _fbm_2d(res, seed=711, octaves=(4, 8, 16, 32), weights=(0.38, 0.30, 0.20, 0.12))
    n_micro = _fbm_2d(res, seed=712, octaves=(64, 128), weights=(0.60, 0.40))
    n_brush = _streak_noise(res, seed=713, x_freq=180, y_freq=18)

    v_base = 0.405 + (n_macro - 0.5) * 0.09 + (n_micro - 0.5) * 0.04 + (n_brush - 0.5) * 0.035
    albedo = np.stack([v_base * 0.96, v_base * 0.99, v_base * 1.03], axis=-1)
    normal = _height_to_normal(n_micro * 0.18 + n_brush * 0.14, strength=2.2)

    ao = np.clip(0.88 + (n_macro - 0.5) * 0.20, 0.55, 1.0)
    rough = np.clip(0.46 + (n_macro - 0.5) * 0.14 + (n_micro - 0.5) * 0.08, 0.36, 0.68)
    metal = np.clip(0.56 + (n_micro - 0.5) * 0.10, 0.42, 0.70)
    orm = np.stack([ao, rough, metal], axis=-1)

    return (
        _save_and_load_image("ATACT_Mech_Albedo", albedo, "sRGB"),
        _save_and_load_image("ATACT_Mech_Normal", normal, "Non-Color"),
        _save_and_load_image("ATACT_Mech_ORM", orm, "Non-Color"),
    )


def _make_pbr_material(name, img_albedo, img_normal, img_orm, normal_str=0.80):
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (500, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (180, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.image = img_albedo
    tex_alb.location = (-360, 260)
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    tex_orm = nt.nodes.new("ShaderNodeTexImage")
    tex_orm.image = img_orm
    tex_orm.location = (-360, -20)
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-80, -20)
    nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    gltf_grp_name = "glTF Material Output"
    if gltf_grp_name not in bpy.data.node_groups:
        ng = bpy.data.node_groups.new(gltf_grp_name, "ShaderNodeTree")
        ng.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    ao_node = nt.nodes.new("ShaderNodeGroup")
    ao_node.node_tree = bpy.data.node_groups[gltf_grp_name]
    ao_node.location = (180, -340)
    nt.links.new(sep.outputs["Red"], ao_node.inputs["Occlusion"])

    tex_nrm = nt.nodes.new("ShaderNodeTexImage")
    tex_nrm.image = img_normal
    tex_nrm.location = (-360, -320)
    nrm_map = nt.nodes.new("ShaderNodeNormalMap")
    nrm_map.inputs["Strength"].default_value = normal_str
    nrm_map.location = (-80, -320)
    nt.links.new(tex_nrm.outputs["Color"], nrm_map.inputs["Color"])
    nt.links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _make_visor_material():
    mat = bpy.data.materials.new("ATACT_Visor_Crimson")
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.18, 0.004, 0.004, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.08
    bsdf.inputs["Roughness"].default_value = 0.10
    bsdf.inputs["Emission Color"].default_value = (1.0, 0.015, 0.012, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 4.2
    return mat


def _make_deep_cavity_material():
    mat = bpy.data.materials.new("ATACT_Deep_Cavity")
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.018, 0.019, 0.022, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.08
    bsdf.inputs["Roughness"].default_value = 0.92
    return mat


# ---------------------------------------------------------------------------
# 2. Hard-Surface Geometry Builder
# ---------------------------------------------------------------------------

MAT_ARMOR = 0
MAT_CARGO = 1
MAT_CRADLE = 2
MAT_MECH = 3
MAT_VISOR = 4
MAT_ARMOR_DARK = 5
MAT_CAVITY = 6
MAT_FOOT = 7


class PartCollector:
    def __init__(self):
        self.parts = []

    def add_bm(self, bm, bone_name, mat_idx=MAT_ARMOR, uv_mode="box", uv_params=None, smooth_angle_deg=38.0):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        self.parts.append((bm, bone_name, mat_idx, uv_mode, uv_params or {}, smooth_angle_deg))

    def add_box(self, center, size, bone_name, mat_idx=MAT_ARMOR, bevel=0.04, bevel_segs=1, rot_euler=None, uv_mode="box", uv_params=None):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        sx, sy, sz = size
        bmesh.ops.transform(bm, matrix=Matrix.Diagonal((sx, sy, sz, 1.0)), verts=bm.verts)
        if bevel > 0.0:
            b = min(bevel, min(sx, sy, sz) * 0.36)
            if b > 0.002:
                bmesh.ops.bevel(bm, geom=list(bm.edges), offset=b, segments=bevel_segs, affect="EDGES", clamp_overlap=True)
        m = Matrix.Translation(Vector(center))
        if rot_euler is not None:
            m = m @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        bmesh.ops.transform(bm, matrix=m, verts=bm.verts)
        self.add_bm(bm, bone_name, mat_idx, uv_mode, uv_params)

    def add_frustum_8(self, pts, bone_name, mat_idx=MAT_ARMOR, bevel=0.06, bevel_segs=1, uv_mode="box", uv_params=None):
        bm = bmesh.new()
        vs = [bm.verts.new(Vector(p)) for p in pts]
        for fi in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            bm.faces.new([vs[i] for i in fi])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        if bevel > 0.003:
            bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=bevel_segs, affect="EDGES", clamp_overlap=True)
        self.add_bm(bm, bone_name, mat_idx, uv_mode, uv_params)

    def add_cyl(self, center, r1, r2, depth, axis, bone_name, mat_idx=MAT_ARMOR, segs=36, bevel=0.035, bevel_segs=1, cap=True, rot_euler=None, uv_mode=None):
        bm = bmesh.new()
        bmesh.ops.create_cone(
            bm, cap_ends=cap, cap_tris=False, segments=max(24, segs),
            radius1=r1, radius2=r2, depth=depth
        )
        if bevel > 0.002 and cap:
            cap_edges = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-4]
            b = min(bevel, min(r1, r2, depth) * 0.30)
            if b > 0.002:
                bmesh.ops.bevel(bm, geom=cap_edges, offset=b, segments=bevel_segs, affect="EDGES", clamp_overlap=True)
        if axis == "X":
            bmesh.ops.transform(bm, matrix=Matrix.Rotation(math.pi * 0.5, 4, "Y"), verts=bm.verts)
        elif axis == "Y":
            bmesh.ops.transform(bm, matrix=Matrix.Rotation(math.pi * 0.5, 4, "X"), verts=bm.verts)
        m = Matrix.Translation(Vector(center))
        if rot_euler is not None:
            m = m @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        bmesh.ops.transform(bm, matrix=m, verts=bm.verts)
        if uv_mode is None:
            uv_mode = f"cyl_{axis.lower()}"
        self.add_bm(bm, bone_name, mat_idx, uv_mode, {"center": Vector(center)}, smooth_angle_deg=42.0)

    def add_ring(self, center, r_outer, r_inner, depth, axis, bone_name, mat_idx=MAT_ARMOR, segs=36, bevel=0.025, rot_euler=None):
        segs = max(24, segs)
        bm = bmesh.new()
        hz = depth * 0.5
        rings = []
        for r in (r_outer, r_inner):
            for z in (-hz, hz):
                ring = []
                for i in range(segs):
                    a = (i / segs) * math.tau
                    ring.append(bm.verts.new((math.cos(a) * r, math.sin(a) * r, z)))
                rings.append(ring)
        ro_b, ro_t, ri_b, ri_t = rings
        for i in range(segs):
            j = (i + 1) % segs
            bm.faces.new((ro_b[i], ro_b[j], ro_t[j], ro_t[i]))
            bm.faces.new((ri_b[j], ri_b[i], ri_t[i], ri_t[j]))
            bm.faces.new((ro_t[i], ro_t[j], ri_t[j], ri_t[i]))
            bm.faces.new((ri_b[i], ri_b[j], ro_b[j], ro_b[i]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        if bevel > 0.002:
            rim_e = [e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-4]
            b = min(bevel, (r_outer - r_inner) * 0.28, depth * 0.28)
            if b > 0.002:
                bmesh.ops.bevel(bm, geom=rim_e, offset=b, segments=1, affect="EDGES", clamp_overlap=True)
        if axis == "X":
            bmesh.ops.transform(bm, matrix=Matrix.Rotation(math.pi * 0.5, 4, "Y"), verts=bm.verts)
        elif axis == "Y":
            bmesh.ops.transform(bm, matrix=Matrix.Rotation(math.pi * 0.5, 4, "X"), verts=bm.verts)
        m = Matrix.Translation(Vector(center))
        if rot_euler is not None:
            m = m @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        bmesh.ops.transform(bm, matrix=m, verts=bm.verts)
        self.add_bm(bm, bone_name, mat_idx, f"cyl_{axis.lower()}", {"center": Vector(center)}, smooth_angle_deg=42.0)

    def add_dome(self, center, radius, depth_scale, axis, bone_name, mat_idx=MAT_ARMOR, segs=36, rings=10):
        segs = max(24, segs)
        bm = bmesh.new()
        ring_vs = []
        for ri in range(rings):
            phi = (ri / float(rings)) * (math.pi * 0.5)
            r = math.cos(phi) * radius
            z = math.sin(phi) * radius * depth_scale
            rv = []
            for si in range(segs):
                th = (si / float(segs)) * math.tau
                rv.append(bm.verts.new((math.cos(th) * r, math.sin(th) * r, z)))
            ring_vs.append(rv)
        pole = bm.verts.new((0.0, 0.0, radius * depth_scale))
        for ri in range(rings - 1):
            for si in range(segs):
                sj = (si + 1) % segs
                bm.faces.new((ring_vs[ri][si], ring_vs[ri][sj], ring_vs[ri + 1][sj], ring_vs[ri + 1][si]))
        for si in range(segs):
            sj = (si + 1) % segs
            bm.faces.new((ring_vs[-1][si], ring_vs[-1][sj], pole))
        bm.faces.new(list(reversed(ring_vs[0])))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        if axis == "+X":
            bmesh.ops.transform(bm, matrix=Matrix.Rotation(math.pi * 0.5, 4, "Y"), verts=bm.verts)
        elif axis == "-X":
            bmesh.ops.transform(bm, matrix=Matrix.Rotation(-math.pi * 0.5, 4, "Y"), verts=bm.verts)
        elif axis == "-Y":
            bmesh.ops.transform(bm, matrix=Matrix.Rotation(math.pi * 0.5, 4, "X"), verts=bm.verts)
        bmesh.ops.transform(bm, matrix=Matrix.Translation(Vector(center)), verts=bm.verts)
        self.add_bm(bm, bone_name, mat_idx, "box", {}, smooth_angle_deg=50.0)

    def add_arc_arm(self, center, r_mid, thick_r, width_x, a0_deg, a1_deg, bone_name, mat_idx=MAT_ARMOR, segs=16, bevel=0.025):
        bm = bmesh.new()
        r_in = r_mid - thick_r * 0.5
        r_out = r_mid + thick_r * 0.5
        hx = width_x * 0.5
        slices = []
        for i in range(segs + 1):
            t = i / float(segs)
            a = math.radians(a0_deg + (a1_deg - a0_deg) * t)
            cy = math.cos(a)
            cz = math.sin(a)
            v0 = bm.verts.new((-hx, cy * r_in,  cz * r_in))
            v1 = bm.verts.new(( hx, cy * r_in,  cz * r_in))
            v2 = bm.verts.new(( hx, cy * r_out, cz * r_out))
            v3 = bm.verts.new((-hx, cy * r_out, cz * r_out))
            slices.append((v0, v1, v2, v3))
        for i in range(segs):
            a0, a1, a2, a3 = slices[i]
            b0, b1, b2, b3 = slices[i + 1]
            bm.faces.new((a0, a1, b1, b0))
            bm.faces.new((a1, a2, b2, b1))
            bm.faces.new((a2, a3, b3, b2))
            bm.faces.new((a3, a0, b0, b3))
        bm.faces.new((slices[0][0], slices[0][3], slices[0][2], slices[0][1]))
        bm.faces.new((slices[-1][0], slices[-1][1], slices[-1][2], slices[-1][3]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        if bevel > 0.002:
            bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(bevel, thick_r * 0.24, width_x * 0.24), segments=1, affect="EDGES", clamp_overlap=True)
        bmesh.ops.transform(bm, matrix=Matrix.Translation(Vector(center)), verts=bm.verts)
        self.add_bm(bm, bone_name, mat_idx)

    def transform_bone_parts(self, bone_names, mat4):
        target = set(bone_names)
        for bm, bn, _, _, uv_params, _ in self.parts:
            if bn in target:
                bmesh.ops.transform(bm, matrix=mat4, verts=bm.verts)
                if "center" in uv_params:
                    uv_params["center"] = mat4 @ uv_params["center"]


# ---------------------------------------------------------------------------
# 3. Module A: Sleek Compact Trapezoidal Superstructure & Light-Grey Underbelly
# ---------------------------------------------------------------------------

def build_upper_hull_and_underbelly(pc: PartCollector):
    bn = "atat_body"

    # Exact sleek lower-slung Rogue One AT-ACT hull (sill=29.85 -> shld=37.15 -> roof=39.65 -> 9.8m hull!):
    z_sill = 29.85
    z_shld = 37.15
    z_roof = 39.65
    flank_ang = math.atan2(4.95 - 3.85, z_shld - z_sill)

    # --- A1. Steeply Raked Front Armored Shoulder Module (Y = -9.65 .. -2.95) ---
    pts_front = [
        (-4.82, -9.65, z_sill), ( 4.82, -9.65, z_sill),
        ( 4.95, -2.95, z_sill), (-4.95, -2.95, z_sill),
        (-3.68, -7.55, z_shld), ( 3.68, -7.55, z_shld),
        ( 3.85, -2.95, z_shld), (-3.85, -2.95, z_shld),
    ]
    pc.add_frustum_8(pts_front, bn, MAT_ARMOR, bevel=0.07, bevel_segs=2)

    pts_froof = [
        (-3.68, -7.55, z_shld - 0.04), ( 3.68, -7.55, z_shld - 0.04),
        ( 3.85, -2.95, z_shld - 0.04), (-3.85, -2.95, z_shld - 0.04),
        (-2.22, -5.85, z_roof - 0.12), ( 2.22, -5.85, z_roof - 0.12),
        ( 2.48, -2.95, z_roof),        (-2.48, -2.95, z_roof),
    ]
    pc.add_frustum_8(pts_froof, bn, MAT_ARMOR, bevel=0.06, bevel_segs=2)

    for sx in (-1.0, 1.0):
        pc.add_box((sx * 0.98, -4.35, z_roof - 0.02), (1.10, 2.00, 0.18), bn, MAT_ARMOR, bevel=0.028)
        pc.add_box((sx * 0.98, -4.35, z_roof + 0.05), (0.84, 1.60, 0.13), bn, MAT_CAVITY, bevel=0.01)
        for vi in (-0.38, 0.0, 0.38):
            pc.add_box((sx * 0.98, -4.35 + vi, z_roof + 0.08), (0.80, 0.07, 0.09), bn, MAT_ARMOR_DARK, bevel=0.008)

    # Prominent Framed Dark Recessed Front Windshield / Neck Alcove
    pts_brow_frame = [
        (-3.42, -9.75, 30.55), ( 3.42, -9.75, 30.55),
        ( 3.55, -8.92, 30.55), (-3.55, -8.92, 30.55),
        (-2.88, -7.75, 36.90), ( 2.88, -7.75, 36.90),
        ( 3.02, -7.02, 36.90), (-3.02, -7.02, 36.90),
    ]
    pc.add_frustum_8(pts_brow_frame, bn, MAT_ARMOR_DARK, bevel=0.055)
    pts_brow_cav = [
        (-2.82, -9.18, 30.88), ( 2.82, -9.18, 30.88),
        ( 2.94, -8.45, 30.88), (-2.94, -8.45, 30.88),
        (-2.36, -7.54, 36.55), ( 2.36, -7.54, 36.55),
        ( 2.48, -6.88, 36.55), (-2.48, -6.88, 36.55),
    ]
    pc.add_frustum_8(pts_brow_cav, bn, MAT_MECH, bevel=0.04)
    pc.add_box((0.0, -8.42, 34.10), (0.30, 0.30, 4.30), bn, MAT_ARMOR_DARK, bevel=0.02, rot_euler=(-0.26, 0.0, 0.0))
    for sx in (-1.0, 1.0):
        pc.add_box((sx * 1.28, -8.32, 34.45), (1.82, 0.14, 3.25), bn, MAT_ARMOR_DARK, bevel=0.02, rot_euler=(-0.26, 0.0, 0.0))
    pc.add_ring((0.0, -8.95, 32.15), 2.15, 1.72, 1.05, "Y", bn, MAT_ARMOR_DARK, segs=32, bevel=0.035)
    pc.add_cyl((0.0, -8.75, 32.15), 1.74, 1.68, 1.45, "Y", bn, MAT_CAVITY, segs=32, bevel=0.025)

    for sx in (-1.0, 1.0):
        x_lo, x_hi = 4.62, 4.10
        pts_ap = [
            (sx * (x_lo - 0.18), -7.45, 32.15), (sx * (x_lo + 0.13), -7.45, 32.15),
            (sx * (x_lo + 0.13), -5.20, 32.15), (sx * (x_lo - 0.18), -5.20, 32.15),
            (sx * (x_hi - 0.18), -6.75, 35.55), (sx * (x_hi + 0.13), -6.75, 35.55),
            (sx * (x_hi + 0.13), -5.05, 35.55), (sx * (x_hi - 0.18), -5.05, 35.55),
        ]
        if sx < 0:
            pts_ap = [pts_ap[1], pts_ap[0], pts_ap[3], pts_ap[2], pts_ap[5], pts_ap[4], pts_ap[7], pts_ap[6]]
        pc.add_frustum_8(pts_ap, bn, MAT_ARMOR, bevel=0.032)

        pc.add_box((sx * 4.98, -6.30, z_sill + 0.12), (0.26, 6.72, 0.26), bn, MAT_ARMOR, bevel=0.025)
        for vi in range(3):
            pc.add_box((sx * 4.82, -8.55 + vi * 0.26, 30.60), (0.12, 0.10, 0.68), bn, MAT_CAVITY, bevel=0.008,
                       rot_euler=(0.0, -sx * flank_ang, 0.0))
        pc.add_box((sx * 4.84, -4.02, 30.92), (0.22, 0.56, 0.92), bn, MAT_ARMOR_DARK, bevel=0.025,
                   rot_euler=(0.0, -sx * flank_ang, 0.0))
        pc.add_cyl((sx * 4.98, -3.86, 31.10), 0.20, 0.18, 0.18, "X", bn, MAT_ARMOR, segs=24, bevel=0.02)
        pc.add_box((sx * 4.84, -4.90, 30.58), (0.12, 0.10, 0.58), bn, MAT_CAVITY, bevel=0.008,
                   rot_euler=(0.0, -sx * flank_ang, 0.0))

    # --- A2. Mid-Hull Recessed Cargo Core & Raised Stepped Overhanging Roof Spine (Y = -3.02 .. +10.22) ---
    pts_core = [
        (-3.65, -3.02, 29.80), ( 3.65, -3.02, 29.80),
        ( 3.65, 10.22, 29.80), (-3.65, 10.22, 29.80),
        (-3.36, -3.02, z_shld + 0.04), ( 3.36, -3.02, z_shld + 0.04),
        ( 3.36, 10.22, z_shld + 0.04), (-3.36, 10.22, z_shld + 0.04),
    ]
    pc.add_frustum_8(pts_core, bn, MAT_CAVITY, bevel=0.04)

    pts_spine = [
        (-4.08, -3.02, z_shld), ( 4.08, -3.02, z_shld),
        ( 4.08, 10.22, z_shld), (-4.08, 10.22, z_shld),
        (-2.54, -3.02, z_roof + 0.10), ( 2.54, -3.02, z_roof + 0.10),
        ( 2.54, 10.22, z_roof + 0.10), (-2.54, 10.22, z_roof + 0.10),
    ]
    pc.add_frustum_8(pts_spine, bn, MAT_ARMOR, bevel=0.055, bevel_segs=2)
    pc.add_box((0.0, 3.60, z_roof + 0.14), (4.72, 13.08, 0.15), bn, MAT_ARMOR, bevel=0.03)
    for hy_d in (-0.8, 3.60, 8.0):
        pc.add_box((0.0, hy_d, z_roof + 0.22), (3.00, 3.00, 0.10), bn, MAT_ARMOR, bevel=0.025)
        pc.add_box((0.0, hy_d, z_roof + 0.27), (1.58, 1.48, 0.06), bn, MAT_ARMOR_DARK, bevel=0.015)

    ang_sp = math.atan2(4.08 - 2.54, (z_roof + 0.10) - z_shld)
    for sx in (-1.0, 1.0):
        for ry in (-1.45, 1.35, 4.15, 6.95, 9.25):
            pc.add_box((sx * 3.30, ry, 0.5 * (z_shld + z_roof + 0.10)), (0.09, 0.13, 2.75), bn, MAT_ARMOR_DARK, bevel=0.014,
                       rot_euler=(0.0, -sx * ang_sp, 0.0))
        for ny in (-2.10, -1.82, 2.05, 2.33, 6.15, 6.43, 8.95, 9.23):
            pc.add_box((sx * 2.74, ny, z_roof - 0.20), (0.11, 0.10, 0.40), bn, MAT_CAVITY, bevel=0.008,
                       rot_euler=(0.0, -sx * ang_sp, 0.0))

    # --- A3. Sleek Tapered Rear Armored Tail Section (Y = +10.15 .. +16.65) ---
    pts_rear = [
        (-4.95, 10.15, z_sill), ( 4.95, 10.15, z_sill),
        ( 4.46, 16.65, z_sill), (-4.46, 16.65, z_sill),
        (-3.85, 10.15, z_shld), ( 3.85, 10.15, z_shld),
        ( 3.28, 14.35, z_shld), (-3.28, 14.35, z_shld),
    ]
    pc.add_frustum_8(pts_rear, bn, MAT_ARMOR, bevel=0.07, bevel_segs=2)

    pts_rroof = [
        (-3.85, 10.15, z_shld - 0.04), ( 3.85, 10.15, z_shld - 0.04),
        ( 3.28, 14.35, z_shld - 0.04), (-3.28, 14.35, z_shld - 0.04),
        (-2.54, 10.15, z_roof + 0.04), ( 2.54, 10.15, z_roof + 0.04),
        ( 2.12, 13.15, z_roof - 0.36), (-2.12, 13.15, z_roof - 0.36),
    ]
    pc.add_frustum_8(pts_rroof, bn, MAT_ARMOR, bevel=0.06, bevel_segs=2)

    for sx in (-1.0, 1.0):
        pc.add_box((sx * 4.76, 13.40, z_sill + 0.12), (0.24, 6.45, 0.26), bn, MAT_ARMOR, bevel=0.025)
        for ly in (11.15, 12.25, 14.35):
            pc.add_box((sx * 4.74, ly, 30.58), (0.16, 0.30, 0.42), bn, MAT_ARMOR_DARK, bevel=0.02,
                       rot_euler=(0.0, -sx * flank_ang, 0.0))
        for ly in (11.62, 11.86, 13.92):
            pc.add_box((sx * 4.76, ly, 30.50), (0.12, 0.10, 0.58), bn, MAT_CAVITY, bevel=0.008,
                       rot_euler=(0.0, -sx * flank_ang, 0.0))
        x_lo, x_hi = 4.46, 3.92
        pts_rp = [
            (sx * (x_lo - 0.18), 11.75, 32.35), (sx * (x_lo + 0.12), 11.75, 32.35),
            (sx * (x_lo + 0.12), 14.45, 32.35), (sx * (x_lo - 0.18), 14.45, 32.35),
            (sx * (x_hi - 0.18), 11.55, 35.65), (sx * (x_hi + 0.12), 11.55, 35.65),
            (sx * (x_hi + 0.12), 13.65, 35.65), (sx * (x_hi - 0.18), 13.65, 35.65),
        ]
        if sx < 0:
            pts_rp = [pts_rp[1], pts_rp[0], pts_rp[3], pts_rp[2], pts_rp[5], pts_rp[4], pts_rp[7], pts_rp[6]]
        pc.add_frustum_8(pts_rp, bn, MAT_ARMOR, bevel=0.032)

    pts_rdoor = [
        (-2.45, 15.82, 30.80), ( 2.45, 15.82, 30.80),
        ( 2.45, 16.38, 30.80), (-2.45, 16.38, 30.80),
        (-1.98, 13.88, 36.25), ( 1.98, 13.88, 36.25),
        ( 1.98, 14.44, 36.25), (-1.98, 14.44, 36.25),
    ]
    pc.add_frustum_8(pts_rdoor, bn, MAT_ARMOR_DARK, bevel=0.045)
    for zi in range(5):
        zf = 31.65 + zi * 0.92
        yf = 16.08 - zi * 0.34
        pc.add_box((0.0, yf, zf), (3.00, 0.24, 0.20), bn, MAT_CAVITY, bevel=0.01)

    # --- A4. Light-Grey Arched Underbelly Chassis Girder & Recessed Front Chest Axle Drum ---
    pts_belly = [
        (-3.26, -5.20, 26.15), ( 3.26, -5.20, 26.15),
        ( 3.26, 14.15, 26.15), (-3.26, 14.15, 26.15),
        (-4.18, -6.20, 29.92), ( 4.18, -6.20, 29.92),
        ( 4.18, 14.85, 29.92), (-4.18, 14.85, 29.92),
    ]
    pc.add_frustum_8(pts_belly, bn, MAT_ARMOR, bevel=0.08, bevel_segs=2)
    pc.add_box((0.0, 4.40, 26.02), (2.55, 16.20, 0.62), bn, MAT_ARMOR_DARK, bevel=0.05)

    pts_chest_cowl = [
        (-2.95, -7.85, 27.60), ( 2.95, -7.85, 27.60),
        ( 2.95, -4.90, 27.60), (-2.95, -4.90, 27.60),
        (-3.95, -8.85, 29.90), ( 3.95, -8.85, 29.90),
        ( 3.95, -4.90, 29.90), (-3.95, -4.90, 29.90),
    ]
    pc.add_frustum_8(pts_chest_cowl, bn, MAT_ARMOR_DARK, bevel=0.07)

    cy_f, cz_f = -6.75, 27.55
    pc.add_cyl((0.0, cy_f + 0.30, cz_f), 1.32, 1.32, 5.80, "X", bn, MAT_MECH, segs=32, bevel=0.035)
    for sx in (-1.0, 1.0):
        pc.add_ring((sx * 2.95, cy_f, cz_f), 1.64, 1.32, 0.34, "X", bn, MAT_ARMOR_DARK, segs=32, bevel=0.028)
        pc.add_ring((sx * 3.04, cy_f, cz_f), 1.34, 1.22, 0.16, "X", bn, MAT_CAVITY, segs=28, bevel=0.01)
        pc.add_cyl((sx * 3.08, cy_f, cz_f), 1.22, 1.18, 0.28, "X", bn, MAT_MECH, segs=32, bevel=0.025)
        pc.add_ring((sx * 3.20, cy_f, cz_f), 1.16, 0.90, 0.14, "X", bn, MAT_ARMOR_DARK, segs=28, bevel=0.018)
        pc.add_ring((sx * 3.22, cy_f, cz_f), 0.90, 0.78, 0.10, "X", bn, MAT_CAVITY, segs=24, bevel=0.008)
        pc.add_cyl((sx * 3.26, cy_f, cz_f), 0.58, 0.54, 0.20, "X", bn, MAT_ARMOR_DARK, segs=24, bevel=0.02)

    # Twin Light-Grey Circular Coupling Discs under the ochre cradle (ref_grid.png col 10.6..11.8 row 7.4!)
    for sx in (-1.0, 1.0):
        for dy_d in (1.45, 5.55):
            pc.add_cyl((sx * 3.44, dy_d, 27.45), 1.22, 1.20, 0.56, "X", bn, MAT_ARMOR, segs=36, bevel=0.04)
            pc.add_ring((sx * 3.72, dy_d, 27.45), 1.18, 0.92, 0.20, "X", bn, MAT_ARMOR, segs=36, bevel=0.02)
            pc.add_ring((sx * 3.69, dy_d, 27.45), 0.94, 0.85, 0.08, "X", bn, MAT_CAVITY, segs=32, bevel=0.008)
            pc.add_cyl((sx * 3.74, dy_d, 27.45), 0.72, 0.68, 0.14, "X", bn, MAT_ARMOR, segs=32, bevel=0.016)
            for by in (-0.30, 0.30):
                pc.add_cyl((sx * 3.82, dy_d + by, 27.45), 0.14, 0.14, 0.12, "X", bn, MAT_ARMOR_DARK, segs=24, bevel=0.01)

    # Compact Inner Hip Bearing Sockets & Axle Collars (sleeker matching tight R=1.96 hip hubs!)
    for hy in (-4.20, 13.00):
        pc.add_cyl((0.0, hy, HIP_Z), 1.84, 1.84, 7.50, "X", bn, MAT_ARMOR, segs=36, bevel=0.04)
        for sx in (-1.0, 1.0):
            pc.add_ring((sx * 3.55, hy, HIP_Z), 2.02, 1.68, 0.48, "X", bn, MAT_ARMOR_DARK, segs=36, bevel=0.03)
            pc.add_ring((sx * 3.70, hy, HIP_Z), 1.72, 1.56, 0.22, "X", bn, MAT_MECH, segs=32, bevel=0.018)


# ---------------------------------------------------------------------------
# 4. Module B: Iconic Sun-Bleached Sandy-Ochre Recessed Cargo Pod & Shallow Cradle
# ---------------------------------------------------------------------------

def _add_rounded_cutout_panel(pc: PartCollector, sx, y0, y1, z0, z1, x_bot, x_top, bone_name, mat_face, mat_hole, holes, uv_params, depth=0.38):
    us = sorted({0.0, 1.0} | {u for h in holes for u in (h[0], h[1])})
    vs = sorted({0.0, 1.0} | {v for h in holes for v in (h[2], h[3])})
    nu, nv = len(us), len(vs)
    ylen = y1 - y0
    zlen = z1 - z0

    def _pt(u, v, x_in=0.0):
        y = y0 + u * ylen
        z = z0 + v * zlen
        x = (x_bot * (1.0 - v) + x_top * v - x_in) * sx
        return Vector((x, y, z))

    bm_face = bmesh.new()
    grid_v = [[bm_face.verts.new(_pt(us[iu], vs[iv], 0.0)) for iu in range(nu)] for iv in range(nv)]
    bm_hole = bmesh.new()

    def _find_hole(iu, iv):
        uc = 0.5 * (us[iu] + us[iu + 1])
        vc = 0.5 * (vs[iv] + vs[iv + 1])
        for h in holes:
            if h[0] < uc < h[1] and h[2] < vc < h[3]:
                return h
        return None

    def _emit_face(bm_t, verts):
        if sx > 0:
            bm_t.faces.new(verts)
        else:
            bm_t.faces.new(list(reversed(verts)))

    done_holes = set()
    for iv in range(nv - 1):
        for iu in range(nu - 1):
            h = _find_hole(iu, iv)
            if h is None:
                _emit_face(bm_face, (grid_v[iv][iu], grid_v[iv][iu + 1], grid_v[iv + 1][iu + 1], grid_v[iv + 1][iu]))
                continue
            if h in done_holes:
                continue
            done_holes.add(h)

            u0, u1, v0, v1, shape = h
            iu0, iu1 = us.index(u0), us.index(u1)
            iv0, iv1 = vs.index(v0), vs.index(v1)
            c0 = grid_v[iv0][iu0]
            c1 = grid_v[iv0][iu1]
            c2 = grid_v[iv1][iu1]
            c3 = grid_v[iv1][iu0]
            bot_edge = [grid_v[iv0][k] for k in range(iu0, iu1 + 1)]
            rgt_edge = [grid_v[k][iu1] for k in range(iv0, iv1 + 1)]
            top_edge = [grid_v[iv1][k] for k in range(iu1, iu0 - 1, -1)]
            lft_edge = [grid_v[k][iu0] for k in range(iv1, iv0 - 1, -1)]

            if shape == "rect":
                cu, cv = 0.5 * (u0 + u1), 0.5 * (v0 + v1)
                du_c = (u1 - u0) * 0.44
                dv_c = (v1 - v0) * 0.44
                b_pts = [
                    _pt(cu - du_c, cv - dv_c, 0.050),
                    _pt(cu + du_c, cv - dv_c, 0.050),
                    _pt(cu + du_c, cv + dv_c, 0.050),
                    _pt(cu - du_c, cv + dv_c, 0.050),
                ]
                bv = [bm_face.verts.new(p) for p in b_pts]
                for k in range(len(bot_edge) - 1):
                    _emit_face(bm_face, (bot_edge[k], bot_edge[k + 1], bv[1] if k == len(bot_edge) - 2 else bv[0]))
                _emit_face(bm_face, (bot_edge[-2], bv[1], bv[0]))
                for k in range(len(rgt_edge) - 1):
                    _emit_face(bm_face, (rgt_edge[k], rgt_edge[k + 1], bv[2] if k == len(rgt_edge) - 2 else bv[1]))
                _emit_face(bm_face, (rgt_edge[-2], bv[2], bv[1]))
                for k in range(len(top_edge) - 1):
                    _emit_face(bm_face, (top_edge[k], top_edge[k + 1], bv[3] if k == len(top_edge) - 2 else bv[2]))
                _emit_face(bm_face, (top_edge[-2], bv[3], bv[2]))
                for k in range(len(lft_edge) - 1):
                    _emit_face(bm_face, (lft_edge[k], lft_edge[k + 1], bv[0] if k == len(lft_edge) - 2 else bv[3]))
                _emit_face(bm_face, (lft_edge[-2], bv[0], bv[3]))

                q_pts = [
                    _pt(cu - du_c, cv - dv_c, depth),
                    _pt(cu + du_c, cv - dv_c, depth),
                    _pt(cu + du_c, cv + dv_c, depth),
                    _pt(cu - du_c, cv + dv_c, depth),
                ]
                hv = [bm_hole.verts.new(p) for p in (b_pts + q_pts)]
                _emit_face(bm_hole, (hv[4], hv[5], hv[6], hv[7]))
                for k in range(4):
                    kn = (k + 1) % 4
                    _emit_face(bm_hole, (hv[k], hv[kn], hv[4 + kn], hv[4 + k]))
            else:
                uc, vc = 0.5 * (u0 + u1), 0.5 * (v0 + v1)
                hy_m = 0.5 * (u1 - u0) * ylen
                hz_m = 0.5 * (v1 - v0) * zlen
                rad_m = min(hy_m, hz_m) * 0.72
                straight_half_z = max(0.0, hz_m * 0.84 - rad_m) if shape == "capsule" else 0.0

                pts_2d = []
                pts_2d_b = []
                for j in range(9):
                    ang = -math.pi + (j / 8.0) * math.pi
                    ca, sa = math.cos(ang), math.sin(ang)
                    pts_2d.append((ca * rad_m, sa * rad_m - straight_half_z))
                    pts_2d_b.append((ca * rad_m * 0.80, sa * rad_m * 0.80 - straight_half_z * 0.96))
                pts_2d.append((rad_m, 0.0))
                pts_2d_b.append((rad_m * 0.80, 0.0))
                for j in range(9):
                    ang = (j / 8.0) * math.pi
                    ca, sa = math.cos(ang), math.sin(ang)
                    pts_2d.append((ca * rad_m, sa * rad_m + straight_half_z))
                    pts_2d_b.append((ca * rad_m * 0.80, sa * rad_m * 0.80 + straight_half_z * 0.96))
                pts_2d.append((-rad_m, 0.0))
                pts_2d_b.append((-rad_m * 0.80, 0.0))

                n_seg = len(pts_2d)
                inner_uv = [(uc + py / ylen, vc + pz / zlen) for py, pz in pts_2d]
                bevel_uv = [(uc + py / ylen, vc + pz / zlen) for py, pz in pts_2d_b]

                iverts = [bm_face.verts.new(_pt(pu, pv, 0.0)) for pu, pv in inner_uv]
                bverts = [bm_face.verts.new(_pt(pu, pv, 0.050)) for pu, pv in bevel_uv]

                corner_ranges = [
                    (c0, [19, 0, 1, 2, 3, 4]),
                    (c1, [4, 5, 6, 7, 8, 9]),
                    (c2, [9, 10, 11, 12, 13, 14]),
                    (c3, [14, 15, 16, 17, 18, 19]),
                ]
                for cv_node, idxs in corner_ranges:
                    for j in range(len(idxs) - 1):
                        _emit_face(bm_face, (cv_node, iverts[idxs[j + 1]], iverts[idxs[j]]))
                for k in range(len(bot_edge) - 1):
                    _emit_face(bm_face, (bot_edge[k], bot_edge[k + 1], iverts[4]))
                for k in range(len(rgt_edge) - 1):
                    _emit_face(bm_face, (rgt_edge[k], rgt_edge[k + 1], iverts[9]))
                for k in range(len(top_edge) - 1):
                    _emit_face(bm_face, (top_edge[k], top_edge[k + 1], iverts[14]))
                for k in range(len(lft_edge) - 1):
                    _emit_face(bm_face, (lft_edge[k], lft_edge[k + 1], iverts[19]))

                for k in range(n_seg):
                    kn = (k + 1) % n_seg
                    _emit_face(bm_face, (iverts[k], iverts[kn], bverts[kn], bverts[k]))

                hf_v = [bm_hole.verts.new(_pt(pu, pv, 0.048)) for pu, pv in bevel_uv]
                hb_v = [bm_hole.verts.new(_pt(pu, pv, depth)) for pu, pv in bevel_uv]
                for k in range(n_seg):
                    kn = (k + 1) % n_seg
                    _emit_face(bm_hole, (hf_v[k], hf_v[kn], hb_v[kn], hb_v[k]))
                _emit_face(bm_hole, hb_v)

    unused = [v for v in bm_face.verts if not v.link_faces]
    if unused:
        bmesh.ops.delete(bm_face, geom=unused, context="VERTS")

    pc.add_bm(bm_face, bone_name, mat_face, uv_mode="cargo_flank", uv_params=uv_params, smooth_angle_deg=36.0)
    if len(bm_hole.faces) > 0:
        pc.add_bm(bm_hole, bone_name, mat_hole, uv_mode="box", smooth_angle_deg=40.0)
    else:
        bm_hole.free()


def build_cargo_module_and_cradle(pc: PartCollector):
    bn = "atat_body"

    # Sleek tapered horizontal Rogue One sandy-ochre cargo container (2.05:1 wide aspect ratio matching ref!)
    y0, y1 = -2.92, 10.12
    z0, z1 = 30.40, 36.82
    ymid = 0.5 * (y0 + y1)
    ylen = y1 - y0   # 13.04
    zlen = z1 - z0   # 6.42
    x_bot = 5.14
    x_top = 4.06
    slope_ang = math.atan2(x_bot - x_top, zlen)

    def _x_at_z(z_val, offset=0.0):
        t = (z_val - z0) / zlen
        return x_bot * (1.0 - t) + x_top * t + offset

    uv_cargo = {"y0": y0, "y1": y1, "z0": z0, "z1": z1}

    cargo_holes = [
        (0.284, 0.326, 0.625, 0.840, "capsule"),
        (0.674, 0.716, 0.625, 0.840, "capsule"),
        (0.483, 0.517, 0.730, 0.790, "circle"),
        (0.348, 0.382, 0.286, 0.348, "circle"),
        (0.618, 0.652, 0.286, 0.348, "circle"),
    ]

    for sx in (-1.0, 1.0):
        pts_pod = [
            (sx * 3.40, y0, z0), (sx * (x_bot - 0.44), y0, z0),
            (sx * (x_bot - 0.44), y1, z0), (sx * 3.40, y1, z0),
            (sx * 3.24, y0 + 0.14, z1), (sx * (x_top - 0.44), y0 + 0.14, z1),
            (sx * (x_top - 0.44), y1 - 0.14, z1), (sx * 3.24, y1 - 0.14, z1),
        ]
        if sx < 0:
            pts_pod = [pts_pod[1], pts_pod[0], pts_pod[3], pts_pod[2], pts_pod[5], pts_pod[4], pts_pod[7], pts_pod[6]]
        pc.add_frustum_8(pts_pod, bn, MAT_CARGO, bevel=0.30, bevel_segs=3, uv_mode="cargo_flank", uv_params=uv_cargo)

        _add_rounded_cutout_panel(
            pc, sx, y0 + 0.34, y1 - 0.34, z0 + 0.32, z1 - 0.28,
            x_bot, x_top, bn, MAT_CARGO, MAT_CAVITY, cargo_holes, uv_cargo, depth=0.38
        )

        # Chamfered perimeter frame rails
        pc.add_box((sx * (x_top - 0.24), ymid, z1 - 0.15), (0.58, ylen - 0.24, 0.34), bn, MAT_CARGO, bevel=0.10, bevel_segs=2,
                   rot_euler=(0.0, -sx * slope_ang, 0.0), uv_mode="cargo_flank", uv_params=uv_cargo)
        pc.add_box((sx * (x_bot - 0.24), ymid, z0 + 0.16), (0.58, ylen - 0.24, 0.36), bn, MAT_CARGO, bevel=0.10, bevel_segs=2,
                   rot_euler=(0.0, -sx * slope_ang, 0.0), uv_mode="cargo_flank", uv_params=uv_cargo)
        for fy in (y0 + 0.18, y1 - 0.18):
            pc.add_box((sx * (0.5 * (x_bot + x_top) - 0.24), fy, 0.5 * (z0 + z1)), (0.58, 0.40, zlen - 0.12), bn, MAT_CARGO, bevel=0.10, bevel_segs=2,
                       rot_euler=(0.0, -sx * slope_ang, 0.0), uv_mode="cargo_flank", uv_params=uv_cargo)

        # Stepped lower locking channel & crisp dark shadow divider
        pts_rail = [
            (sx * 3.45, y0 + 0.06, z0 - 0.34), (sx * (x_bot + 0.05), y0 + 0.06, z0 - 0.34),
            (sx * (x_bot + 0.05), y1 - 0.06, z0 - 0.34), (sx * 3.45, y1 - 0.06, z0 - 0.34),
            (sx * 3.45, y0 + 0.03, z0 + 0.24), (sx * (x_bot - 0.02), y0 + 0.03, z0 + 0.24),
            (sx * (x_bot - 0.02), y1 - 0.03, z0 + 0.24), (sx * 3.45, y1 - 0.03, z0 + 0.24),
        ]
        if sx < 0:
            pts_rail = [pts_rail[1], pts_rail[0], pts_rail[3], pts_rail[2], pts_rail[5], pts_rail[4], pts_rail[7], pts_rail[6]]
        pc.add_frustum_8(pts_rail, bn, MAT_CARGO, bevel=0.055, bevel_segs=2, uv_mode="cargo_flank", uv_params=uv_cargo)
        pc.add_box((sx * (x_bot - 0.24), ymid, z0 - 0.41), (0.48, ylen - 0.22, 0.12), bn, MAT_CAVITY, bevel=0.01)

        # Twin 3-ribbed corner clamp blocks
        for lug_y in (y0 + 1.05, y1 - 1.05):
            pc.add_box((sx * (x_bot + 0.05), lug_y, z0 + 0.10), (0.32, 1.04, 0.62), bn, MAT_CARGO,
                       bevel=0.045, bevel_segs=2, uv_mode="cargo_flank", uv_params=uv_cargo)
            for ri in (-1, 0, 1):
                pc.add_box((sx * (x_bot + 0.17), lug_y + ri * 0.26, z0 + 0.10), (0.10, 0.095, 0.52), bn, MAT_CAVITY, bevel=0.008)

        # 7 crisp stamped horizontal side louvers (front & rear columns)
        for col_y in (y0 + 1.48, y1 - 1.48):
            for li in range(7):
                zf = z0 + 1.02 + li * 0.50
                xf = _x_at_z(zf, 0.035)
                pc.add_box((sx * xf, col_y, zf), (0.14, 1.50, 0.20), bn, MAT_CARGO, bevel=0.045, bevel_segs=1,
                           rot_euler=(0.0, -sx * slope_ang, 0.0), uv_mode="cargo_flank", uv_params=uv_cargo)
                pc.add_box((sx * (xf - 0.025), col_y, zf - 0.11), (0.10, 1.38, 0.070), bn, MAT_CAVITY, bevel=0.008,
                           rot_euler=(0.0, -sx * slope_ang, 0.0))

        # Shallow, Sleek Tapered Lower Sandy-Tan Cradle Apron (Z = 27.60 .. 30.00, matches ref_grid.png!)
        cy0, cy1 = y0 + 0.06, y1 - 0.06
        cz_top, cz_mid, cz_bot = 30.00, 29.28, 27.62
        uv_cradle = {"y0": cy0, "y1": cy1, "z0": cz_bot, "z1": cz_top}

        pts_cr_top = [
            (sx * 3.30, cy0, cz_mid), (sx * 4.84, cy0, cz_mid),
            (sx * 4.84, cy1, cz_mid), (sx * 3.30, cy1, cz_mid),
            (sx * 3.30, cy0, cz_top), (sx * 5.02, cy0, cz_top),
            (sx * 5.02, cy1, cz_top), (sx * 3.30, cy1, cz_top),
        ]
        if sx < 0:
            pts_cr_top = [pts_cr_top[1], pts_cr_top[0], pts_cr_top[3], pts_cr_top[2], pts_cr_top[5], pts_cr_top[4], pts_cr_top[7], pts_cr_top[6]]
        pc.add_frustum_8(pts_cr_top, bn, MAT_CRADLE, bevel=0.055, bevel_segs=2, uv_mode="cargo_flank", uv_params=uv_cradle)

        pts_cr_bot = [
            (sx * 3.24, cy0 + 2.38, cz_bot), (sx * 3.98, cy0 + 2.38, cz_bot),
            (sx * 3.98, cy1 - 2.38, cz_bot), (sx * 3.24, cy1 - 2.38, cz_bot),
            (sx * 3.28, cy0 + 0.78, cz_mid + 0.04), (sx * 4.44, cy0 + 0.78, cz_mid + 0.04),
            (sx * 4.44, cy1 - 0.78, cz_mid + 0.04), (sx * 3.28, cy1 - 0.78, cz_mid + 0.04),
        ]
        if sx < 0:
            pts_cr_bot = [pts_cr_bot[1], pts_cr_bot[0], pts_cr_bot[3], pts_cr_bot[2], pts_cr_bot[5], pts_cr_bot[4], pts_cr_bot[7], pts_cr_bot[6]]
        pc.add_frustum_8(pts_cr_bot, bn, MAT_CRADLE, bevel=0.055, uv_mode="cargo_flank", uv_params=uv_cradle)

        cradle_holes = [
            (0.305, 0.378, 0.22, 0.80, "rect"),
            (0.463, 0.537, 0.22, 0.80, "rect"),
            (0.622, 0.695, 0.22, 0.80, "rect"),
        ]
        _add_rounded_cutout_panel(
            pc, sx, cy0 + 2.38, cy1 - 2.38, cz_bot + 0.05, cz_mid - 0.02,
            4.34, 4.80, bn, MAT_CRADLE, MAT_CAVITY, cradle_holes, uv_cradle, depth=0.34
        )

        for wing_s, wy0, wy1 in ((-1.0, cy0 + 0.80, cy0 + 2.40), (1.0, cy1 - 2.40, cy1 - 0.80)):
            pts_w = [
                (sx * 3.96, cy0 + 2.38 if wing_s < 0 else cy1 - 2.38, cz_bot + 0.04),
                (sx * 4.34, cy0 + 2.38 if wing_s < 0 else cy1 - 2.38, cz_bot + 0.04),
                (sx * 4.34, cy0 + 2.48 if wing_s < 0 else cy1 - 2.28, cz_bot + 0.04),
                (sx * 3.96, cy0 + 2.48 if wing_s < 0 else cy1 - 2.28, cz_bot + 0.04),
                (sx * 4.42, wy0, cz_mid),
                (sx * 4.80, wy0, cz_mid),
                (sx * 4.80, wy1, cz_mid),
                (sx * 4.42, wy1, cz_mid),
            ]
            if sx < 0:
                pts_w = [pts_w[1], pts_w[0], pts_w[3], pts_w[2], pts_w[5], pts_w[4], pts_w[7], pts_w[6]]
            pc.add_frustum_8(pts_w, bn, MAT_CRADLE, bevel=0.035, uv_mode="cargo_flank", uv_params=uv_cradle)

        cr_ang = math.atan2(4.78 - 4.32, cz_mid - cz_bot)
        for ri in range(3):
            rz = cz_bot + 0.45 + ri * 0.38
            t_r = (rz - cz_bot) / (cz_mid - cz_bot)
            rx = 4.32 + t_r * (4.78 - 4.32) + 0.04
            for side_y in (ymid - 3.25, ymid + 3.25):
                pc.add_box((sx * rx, side_y, rz), (0.12, 1.75 - (2 - ri) * 0.24, 0.13), bn, MAT_CRADLE, bevel=0.025,
                           rot_euler=(0.0, sx * cr_ang, 0.0), uv_mode="cargo_flank", uv_params=uv_cradle)


# ---------------------------------------------------------------------------
# 5. Module C: Predatory Compact Rogue One AT-ACT Head, Razor Visor & Grey Cheek Guns
# ---------------------------------------------------------------------------

def build_head_and_cheek_guns(pc: PartCollector):
    bn = "atat_neckHead"

    # --- C1. Stout Tucked Ribbed Flexible Neck Bellows (Zero Floating Gap!) ---
    pc.add_cyl((0.0, -9.45, 32.15), 1.54, 1.58, 2.85, "Y", bn, MAT_MECH, segs=32, bevel=0.03)
    for ri in range(5):
        ry = -8.55 - ri * 0.36
        rad_r = 1.85 - (ri % 2) * 0.09
        pc.add_cyl((0.0, ry, 32.15), rad_r, rad_r, 0.20, "Y", bn, MAT_ARMOR_DARK if ri % 2 == 0 else MAT_MECH, segs=32, bevel=0.035)
        if ri < 4:
            pc.add_cyl((0.0, ry - 0.18, 32.15), 1.62, 1.62, 0.10, "Y", bn, MAT_CAVITY, segs=28, bevel=0.01)

    # --- C2. Sleek Predatory Rogue One Head Shell (lower-hung chin aligned cleanly with hip hub!) ---
    pts_h_rear = [
        (-3.12, -15.30, 30.35), ( 3.12, -15.30, 30.35),
        ( 3.28,  -9.95, 30.35), (-3.28,  -9.95, 30.35),
        (-2.18, -15.30, 34.48), ( 2.18, -15.30, 34.48),
        ( 2.36, -11.05, 34.48), (-2.36, -11.05, 34.48),
    ]
    pc.add_frustum_8(pts_h_rear, bn, MAT_ARMOR, bevel=0.065, bevel_segs=2)

    pts_h_front = [
        (-2.26, -19.30, 30.35), ( 2.26, -19.30, 30.35),
        ( 3.12, -15.22, 30.35), (-3.12, -15.22, 30.35),
        (-1.84, -19.58, 33.12), ( 1.84, -19.58, 33.12),
        ( 2.18, -15.22, 34.48), (-2.18, -15.22, 34.48),
    ]
    pc.add_frustum_8(pts_h_front, bn, MAT_ARMOR, bevel=0.06, bevel_segs=2)

    pts_jaw = [
        (-1.90, -18.66, 29.28), ( 1.90, -18.66, 29.28),
        ( 2.36, -10.65, 29.45), (-2.36, -10.65, 29.45),
        (-2.26, -19.28, 30.40), ( 2.26, -19.28, 30.40),
        ( 3.24, -10.02, 30.40), (-3.24, -10.02, 30.40),
    ]
    pc.add_frustum_8(pts_jaw, bn, MAT_ARMOR, bevel=0.055)

    pts_nose = [
        (-2.06, -19.82, 31.08), ( 2.06, -19.82, 31.08),
        ( 2.16, -18.80, 31.08), (-2.16, -18.80, 31.08),
        (-1.82, -19.28, 32.74), ( 1.82, -19.28, 32.74),
        ( 1.92, -18.45, 32.74), (-1.92, -18.45, 32.74),
    ]
    pc.add_frustum_8(pts_nose, bn, MAT_ARMOR, bevel=0.04, bevel_segs=2)
    nose_slope = math.atan2(19.82 - 19.28, 32.74 - 31.08)
    for si in (-1, 0, 1):
        pc.add_box((si * 0.45, -19.56, 31.90), (0.13, 0.15, 0.60), bn, MAT_CAVITY, bevel=0.008,
                   rot_euler=(-nose_slope, 0.0, 0.0))

    pts_chin = [
        (-1.60, -18.90, 29.28), ( 1.60, -18.90, 29.28),
        ( 1.86, -18.00, 29.28), (-1.86, -18.00, 29.28),
        (-1.98, -19.68, 31.10), ( 1.98, -19.68, 31.10),
        ( 2.12, -18.62, 31.10), (-2.12, -18.62, 31.10),
    ]
    pc.add_frustum_8(pts_chin, bn, MAT_MECH, bevel=0.04)
    chin_ang = math.atan2(19.68 - 18.90, 31.10 - 29.28)
    pc.add_box((0.0, -19.30, 30.18), (1.52, 0.15, 1.30), bn, MAT_ARMOR_DARK, bevel=0.025, rot_euler=(chin_ang, 0.0, 0.0))
    for sx in (-1.0, 1.0):
        pts_cfl = [
            (sx * 1.58, -18.98, 29.32), (sx * 1.90, -18.78, 29.32),
            (sx * 2.02, -18.04, 29.32), (sx * 1.58, -18.04, 29.32),
            (sx * 1.80, -19.76, 31.08), (sx * 2.10, -19.76, 31.08),
            (sx * 2.26, -18.62, 31.08), (sx * 1.80, -18.62, 31.08),
        ]
        if sx < 0:
            pts_cfl = [pts_cfl[1], pts_cfl[0], pts_cfl[3], pts_cfl[2], pts_cfl[5], pts_cfl[4], pts_cfl[7], pts_cfl[6]]
        pc.add_frustum_8(pts_cfl, bn, MAT_ARMOR, bevel=0.028)
        pc.add_box((sx * 0.78, -19.34, 30.18), (0.06, 0.12, 1.28), bn, MAT_CAVITY, bevel=0.006, rot_euler=(chin_ang, 0.0, 0.0))

    pc.add_box((0.0, -17.10, 29.12), (1.66, 1.50, 0.30), bn, MAT_ARMOR_DARK, bevel=0.025)
    for vi in range(4):
        pc.add_box((0.0, -17.60 + vi * 0.34, 29.00), (1.36, 0.12, 0.12), bn, MAT_CAVITY, bevel=0.008)

    # --- C3. Full-Width Razor-Thin Glowing Crimson Visor under Overhanging Brow! ---
    pc.add_box((0.0, -19.32, 32.90), (3.72, 0.76, 0.32), bn, MAT_CAVITY, bevel=0.01)
    pc.add_box((0.0, -19.66, 32.89), (3.62, 0.28, 0.16), bn, MAT_VISOR, bevel=0.008)
    pts_brow = [
        (-1.88, -19.82, 33.06), ( 1.88, -19.82, 33.06),
        ( 1.98, -18.88, 33.26), (-1.98, -18.88, 33.26),
        (-1.84, -19.62, 33.34), ( 1.84, -19.62, 33.34),
        ( 1.96, -18.70, 33.56), (-1.96, -18.70, 33.56),
    ]
    pc.add_frustum_8(pts_brow, bn, MAT_ARMOR, bevel=0.028, bevel_segs=2)

    # --- C4. Roof Hatches, Sculpted Rear Cheek Wings & Jaw Gills ---
    hood_ang = math.atan2(34.48 - 33.12, 19.58 - 15.22)
    pc.add_box((0.0, -16.85, 34.04), (2.66, 2.48, 0.15), bn, MAT_ARMOR, bevel=0.03, rot_euler=(hood_ang, 0.0, 0.0))
    for sx in (-1.0, 1.0):
        pc.add_box((sx * 0.75, -18.68, 33.50), (0.54, 0.32, 0.13), bn, MAT_ARMOR_DARK, bevel=0.015, rot_euler=(hood_ang, 0.0, 0.0))
        pc.add_box((sx * 0.75, -18.74, 33.52), (0.38, 0.15, 0.07), bn, MAT_CAVITY, bevel=0.006, rot_euler=(hood_ang, 0.0, 0.0))
    pc.add_box((0.0, -14.12, 34.56), (2.44, 2.08, 0.15), bn, MAT_ARMOR, bevel=0.03)
    pc.add_box((0.0, -14.12, 34.66), (1.18, 1.02, 0.08), bn, MAT_ARMOR_DARK, bevel=0.018)
    for sx in (-1.0, 1.0):
        pc.add_box((sx * 1.26, -12.15, 34.54), (1.16, 1.42, 0.15), bn, MAT_ARMOR, bevel=0.03)

    cheek_slope = math.atan2(3.20 - 2.27, 34.48 - 30.35)
    jaw_ang = math.atan2(2.75 - 2.13, 30.40 - 29.36)
    for sx in (-1.0, 1.0):
        pc.add_box((sx * 2.64, -11.75, 33.15), (0.17, 1.42, 1.52), bn, MAT_ARMOR, bevel=0.03,
                   rot_euler=(0.0, -sx * cheek_slope, 0.0))
        for li in range(5):
            t_l = (li + 0.5) / 5.2
            lz = 30.72 + li * 0.38
            ly = -10.92 - t_l * 0.78
            x_front_z = 3.12 + (2.18 - 3.12) * ((lz - 30.35) / 4.13)
            x_rear_z = 3.28 + (2.36 - 3.28) * ((lz - 30.35) / 4.13)
            y_rear_z = -9.95 + (-11.05 - (-9.95)) * ((lz - 30.35) / 4.13)
            u_y = max(0.0, min(1.0, (ly - y_rear_z) / (-15.30 - y_rear_z)))
            lx = x_rear_z * (1.0 - u_y) + x_front_z * u_y + 0.035
            pc.add_box((sx * lx, ly, lz + 0.05), (0.10, 0.84, 0.10), bn, MAT_ARMOR, bevel=0.018,
                       rot_euler=(0.0, -sx * cheek_slope, 0.0))
            pc.add_box((sx * (lx - 0.02), ly, lz - 0.045), (0.09, 0.80, 0.075), bn, MAT_CAVITY, bevel=0.008,
                       rot_euler=(0.0, -sx * cheek_slope, 0.0))
        pc.add_box((sx * 3.12, -12.70, 31.02), (0.15, 0.60, 0.56), bn, MAT_ARMOR, bevel=0.022,
                   rot_euler=(0.0, -sx * cheek_slope, 0.0))
        pc.add_box((sx * 3.20, -12.70, 31.02), (0.07, 0.22, 0.22), bn, MAT_CAVITY, bevel=0.006,
                   rot_euler=(0.0, -sx * cheek_slope, 0.0))
        for ji in range(4):
            pc.add_box((sx * 2.58, -14.22 + ji * 0.64, 29.82), (0.17, 0.18, 0.74), bn, MAT_CAVITY, bevel=0.01,
                       rot_euler=(0.0, sx * jaw_ang, 0.0))
        pc.add_ring((sx * 2.86, CHEEK_GUN_Y, CHEEK_GUN_Z), 1.24, 1.08, 0.24, "X", bn, MAT_ARMOR_DARK, segs=36, bevel=0.02)
        pc.add_ring((sx * 2.92, CHEEK_GUN_Y, CHEEK_GUN_Z), 1.14, 1.00, 0.18, "X", bn, MAT_CAVITY, segs=32, bevel=0.01)

    # --- C5. Compact Flatter Cheek Turret Pods & Medium-Grey Stepped Laser Barrels ---
    for sx, gun_bn in ((-1.0, "atat_side_gun_l"), (1.0, "atat_side_gun_r")):
        gx = sx * CHEEK_GUN_X
        gy = CHEEK_GUN_Y
        gz = CHEEK_GUN_Z

        pc.add_cyl((sx * 2.96, gy, gz), 1.10, 1.05, 0.36, "X", gun_bn, MAT_ARMOR, segs=36, bevel=0.035, bevel_segs=2)
        pc.add_dome((sx * 3.08, gy, gz), 1.05, 0.50, "+X" if sx > 0 else "-X", gun_bn, MAT_ARMOR, segs=36, rings=10)
        pc.add_ring((sx * 3.02, gy, gz), 1.11, 1.02, 0.10, "X", gun_bn, MAT_ARMOR_DARK, segs=36, bevel=0.012)
        pc.add_box((gx, gy - 0.84, gz), (0.46, 0.42, 0.78), gun_bn, MAT_ARMOR_DARK, bevel=0.025)

        # Receiver + micro ruby targeting optic
        pc.add_cyl((gx, gy - 1.02, gz), 0.24, 0.20, 0.80, "Y", gun_bn, MAT_ARMOR_DARK, segs=24, bevel=0.02)
        pc.add_cyl((gx + sx * 0.12, gy - 1.12, gz - 0.22), 0.085, 0.085, 0.12, "Y", gun_bn, MAT_VISOR, segs=24, bevel=0.01)

        # Medium-grey durasteel stepped laser barrel (exact tip at gy - BARREL_TIP_LEN = gy - 7.00!)
        pc.add_cyl((gx, gy - 1.78, gz), 0.185, 0.165, 1.02, "Y", gun_bn, MAT_ARMOR_DARK, segs=24, bevel=0.018)
        for ci in range(3):
            pc.add_cyl((gx, gy - 1.50 - ci * 0.23, gz), 0.215, 0.215, 0.075, "Y", gun_bn, MAT_ARMOR, segs=24, bevel=0.008)
        pc.add_cyl((gx, gy - 4.24, gz), 0.120, 0.102, 4.02, "Y", gun_bn, MAT_ARMOR_DARK, segs=24, bevel=0.010)
        # Stepped flash suppressor sleeve & open muzzle bore ring (ends at exact gy - 7.000!)
        pc.add_cyl((gx, gy - 6.44, gz), 0.155, 0.145, 0.56, "Y", gun_bn, MAT_ARMOR, segs=24, bevel=0.015)
        pc.add_ring((gx, gy - 6.86, gz), 0.148, 0.085, 0.28, "Y", gun_bn, MAT_ARMOR_DARK, segs=24, bevel=0.010)

    # Rotate ALL head & cheek gun geometry by -HEAD_REST_PITCH (-0.98 rad) around +X through NECK_PIVOT_W!
    m_rot = (
        Matrix.Translation(NECK_PIVOT_W)
        @ Matrix.Rotation(-HEAD_REST_PITCH, 4, "X")
        @ Matrix.Translation(-NECK_PIVOT_W)
    )
    pc.transform_bone_parts(["atat_neckHead", "atat_side_gun_l", "atat_side_gun_r"], m_rot)


# ---------------------------------------------------------------------------
# 6. Module D: Tall, Slender Giraffe-Legged AT-ACT Legs, Tight Hubs & 4-Toed Feet
# ---------------------------------------------------------------------------

def _build_single_leg(pc: PartCollector, spec: dict):
    key = spec["key"]
    sx = spec["sx"]
    hx = spec["hx"]
    hy = spec["hy"]
    kdz = spec["kdz"]

    bn_u = f"atat_{key}_upper"
    bn_l = f"atat_{key}_lower"
    bn_f = f"atat_{key}_foot"

    hip_w = Vector((hx, hy, HIP_Z))
    knee_w = Vector((hx, hy - kdz, KNEE_Z))
    ankle_w = Vector((hx, hy - kdz, ANKLE_Z))

    thigh_len = math.hypot(THIGH_DZ, kdz)
    rest_thigh_a = math.atan2(kdz, THIGH_DZ)

    def _place_leg_parts(local_pc: PartCollector, bone_name: str, target_mat: Matrix):
        mirror_m = Matrix.Diagonal((sx, 1.0, 1.0, 1.0))
        full_m = target_mat @ mirror_m
        for bm, _, mat_idx, uv_mode, uv_params, sm_ang in local_pc.parts:
            bmesh.ops.transform(bm, matrix=full_m, verts=bm.verts)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            if "center" in uv_params:
                uv_params = dict(uv_params)
                uv_params["center"] = full_m @ uv_params["center"]
            pc.add_bm(bm, bone_name, mat_idx, uv_mode, uv_params, sm_ang)

    # --- D1. TIGHT CONCENTRIC HIP HUB (R=1.96) + TALL SLENDER BEVELED THIGH ---
    u_pc = PartCollector()
    u_pc.add_cyl((0.40, 0.0, 0.0), 1.96, 1.96, 1.12, "X", bn_u, MAT_ARMOR, segs=36, bevel=0.045, bevel_segs=2)
    u_pc.add_ring((0.96, 0.0, 0.0), 1.96, 1.58, 0.22, "X", bn_u, MAT_ARMOR, segs=36, bevel=0.028)
    u_pc.add_ring((0.92, 0.0, 0.0), 1.60, 1.48, 0.12, "X", bn_u, MAT_CAVITY, segs=32, bevel=0.012)
    u_pc.add_cyl((0.88, 0.0, 0.0), 1.48, 1.48, 0.12, "X", bn_u, MAT_ARMOR, segs=32, bevel=0.018)
    # Crisp horizontal armor locking bar across hip drum face
    u_pc.add_box((1.01, 0.0, 0.0), (0.24, 3.38, 0.96), bn_u, MAT_ARMOR, bevel=0.036, bevel_segs=2)
    u_pc.add_box((1.12, -1.10, 0.0), (0.08, 0.34, 0.19), bn_u, MAT_CAVITY, bevel=0.01)
    u_pc.add_box((1.12, -0.72, 0.0), (0.08, 0.13, 0.19), bn_u, MAT_CAVITY, bevel=0.008)
    u_pc.add_box((0.96, 0.0,  0.98), (0.10, 0.09, 0.88), bn_u, MAT_CAVITY, bevel=0.008)
    u_pc.add_box((0.96, 0.0, -0.98), (0.10, 0.09, 0.88), bn_u, MAT_CAVITY, bevel=0.008)

    # Tall, Lean, Sharply-Beveled 2-Section Tapered Thigh Beam (~35% slimmer than v4!)
    zt_top = -0.96
    zt_mid = -thigh_len * 0.42
    zt_bot = -thigh_len + 0.40

    pts_tu = [
        (-0.22, -0.98, zt_mid), ( 0.92, -0.98, zt_mid),
        ( 0.92,  0.98, zt_mid), (-0.22,  0.98, zt_mid),
        (-0.22, -1.14, zt_top), ( 0.92, -1.14, zt_top),
        ( 0.92,  1.14, zt_top), (-0.22,  1.14, zt_top),
    ]
    u_pc.add_frustum_8(pts_tu, bn_u, MAT_ARMOR, bevel=0.048, bevel_segs=2)

    pts_tl = [
        (-0.18, -0.82, zt_bot), ( 0.84, -0.82, zt_bot),
        ( 0.84,  0.82, zt_bot), (-0.18,  0.82, zt_bot),
        (-0.20, -0.92, zt_mid + 0.06), ( 0.88, -0.92, zt_mid + 0.06),
        ( 0.88,  0.92, zt_mid + 0.06), (-0.20,  0.92, zt_mid + 0.06),
    ]
    u_pc.add_frustum_8(pts_tl, bn_u, MAT_ARMOR, bevel=0.048, bevel_segs=2)

    for side_x, x_pos in ((1.0, 0.88), (-1.0, -0.20)):
        for fy in (-0.66, 0.66):
            u_pc.add_box((x_pos, fy, 0.5 * (zt_top + zt_bot)), (0.14, 0.26, abs(zt_bot - zt_top) - 0.48),
                         bn_u, MAT_ARMOR, bevel=0.025)
        u_pc.add_box((x_pos + side_x * 0.02, 0.0, zt_mid), (0.16, 2.02, 0.22), bn_u, MAT_ARMOR, bevel=0.024)
        u_pc.add_box((x_pos - side_x * 0.01, 0.0, zt_mid - 0.11), (0.06, 1.94, 0.06), bn_u, MAT_CAVITY, bevel=0.006)

    for fy in (-0.94, 0.94):
        u_pc.add_box((0.34, fy, 0.5 * (zt_top + zt_bot)), (0.48, 0.16, abs(zt_bot - zt_top) - 0.52), bn_u, MAT_ARMOR_DARK, bevel=0.02)
        u_pc.add_cyl((0.34, fy + (0.06 if fy > 0 else -0.06), 0.5 * (zt_top + zt_bot)),
                     0.11, 0.11, abs(zt_bot - zt_top) - 0.58, "Z", bn_u, MAT_MECH, segs=24, bevel=0.012)

    # Inner knee pivot core drum
    u_pc.add_cyl((0.32, 0.0, -thigh_len), 1.32, 1.32, 1.12, "X", bn_u, MAT_ARMOR_DARK, segs=36, bevel=0.032)

    mat_upper = Matrix.Translation(hip_w) @ Matrix.Rotation(-rest_thigh_a, 4, "X")
    _place_leg_parts(u_pc, bn_u, mat_upper)

    # --- D2. SLEEK CONCENTRIC KNEE HUB (R=1.56) + TALL SLENDER SHIN + ANKLE CALIPERS ---
    l_pc = PartCollector()

    l_pc.add_cyl((0.38, 0.0, 0.0), 1.56, 1.56, 1.24, "X", bn_l, MAT_ARMOR, segs=36, bevel=0.045, bevel_segs=2)
    l_pc.add_ring((1.00, 0.0, 0.0), 1.56, 1.22, 0.20, "X", bn_l, MAT_ARMOR, segs=36, bevel=0.026)
    l_pc.add_ring((0.97, 0.0, 0.0), 1.24, 1.12, 0.10, "X", bn_l, MAT_CAVITY, segs=32, bevel=0.01)
    l_pc.add_box((1.02, 0.0, 0.0), (0.14, 2.30, 0.44), bn_l, MAT_ARMOR, bevel=0.024, rot_euler=(0.44, 0.0, 0.0))
    l_pc.add_cyl((1.09, 0.0, 0.0), 0.45, 0.40, 0.22, "X", bn_l, MAT_ARMOR, segs=28, bevel=0.032)
    l_pc.add_ring((1.18, 0.0, 0.0), 0.29, 0.22, 0.05, "X", bn_l, MAT_ARMOR_DARK, segs=24, bevel=0.008)
    l_pc.add_cyl((-0.24, 0.0, 0.0), 1.36, 1.36, 0.18, "X", bn_l, MAT_ARMOR, segs=36, bevel=0.028)
    l_pc.add_ring((-0.32, 0.0, 0.0), 1.38, 1.08, 0.13, "X", bn_l, MAT_ARMOR, segs=36, bevel=0.02)
    l_pc.add_ring((-0.30, 0.0, 0.0), 1.08, 1.00, 0.06, "X", bn_l, MAT_CAVITY, segs=32, bevel=0.008)

    # Tall Lean Tapered Shin Beam (zs_top = -0.92 .. zs_bot = -9.95, 12.40 total shin!)
    zs_top = -0.92
    zs_bot = -9.95
    pts_shin = [
        (-0.18, -0.74, zs_bot), ( 0.80, -0.74, zs_bot),
        ( 0.80,  0.74, zs_bot), (-0.18,  0.74, zs_bot),
        (-0.20, -0.90, zs_top), ( 0.86, -0.90, zs_top),
        ( 0.86,  0.90, zs_top), (-0.20,  0.90, zs_top),
    ]
    l_pc.add_frustum_8(pts_shin, bn_l, MAT_ARMOR, bevel=0.045, bevel_segs=2)

    for side_x, x_r in ((1.0, 0.83), (-1.0, -0.18)):
        for fy in (-0.60, 0.60):
            l_pc.add_box((x_r, fy, 0.5 * (zs_top + zs_bot)), (0.13, 0.24, abs(zs_bot - zs_top) - 0.36),
                         bn_l, MAT_ARMOR, bevel=0.024)

    for fy in (-0.80, 0.80):
        l_pc.add_box((0.30, fy, 0.5 * (zs_top + zs_bot)), (0.44, 0.16, abs(zs_bot - zs_top) - 0.28), bn_l, MAT_ARMOR_DARK, bevel=0.02)
        l_pc.add_cyl((0.30, fy + (0.06 if fy > 0 else -0.06), 0.5 * (zs_top + zs_bot)),
                     0.105, 0.105, abs(zs_bot - zs_top) - 0.34, "Z", bn_l, MAT_MECH, segs=24, bevel=0.012)

    # Crisp Trapezoidal Ankle Housing Block + Twin Sculpted Medallion Discs (ref_grid.png rows 14.2..16.2!)
    za_top, za_bot = -9.60, -11.45
    pts_ank = [
        (-0.44, -1.42, za_bot), ( 1.06, -1.42, za_bot),
        ( 1.06,  1.42, za_bot), (-0.44,  1.42, za_bot),
        (-0.36, -1.12, za_top), ( 0.98, -1.12, za_top),
        ( 0.98,  1.12, za_top), (-0.36,  1.12, za_top),
    ]
    l_pc.add_frustum_8(pts_ank, bn_l, MAT_ARMOR, bevel=0.05, bevel_segs=2)

    for by in (-0.66, 0.66):
        l_pc.add_ring((1.06, by, -10.56), 0.58, 0.52, 0.10, "X", bn_l, MAT_CAVITY, segs=32, bevel=0.008)
        l_pc.add_cyl((1.11, by, -10.56), 0.54, 0.48, 0.22, "X", bn_l, MAT_ARMOR, segs=32, bevel=0.04, bevel_segs=2)
        l_pc.add_box((1.21, by + (0.26 if by > 0 else -0.26), -10.56), (0.06, 0.14, 0.08), bn_l, MAT_ARMOR_DARK, bevel=0.008)

    # Inner-Side Hydraulic Damper Boss & Vertical Stabilizer Piston Rod (ref_grid.png middle leg!)
    l_pc.add_cyl((-0.68, 0.0, -10.42), 0.28, 0.18, 0.78, "X", bn_l, MAT_ARMOR, segs=24, bevel=0.025)
    l_pc.add_cyl((-1.02, 0.0, -10.42), 0.20, 0.20, 0.28, "X", bn_l, MAT_ARMOR_DARK, segs=24, bevel=0.018)
    l_pc.add_cyl((-1.02, 0.0, -11.98), 0.13, 0.125, 3.10, "Z", bn_l, MAT_MECH, segs=24, bevel=0.012)

    # Twin Sculpted Arched Front & Rear Caliper Yoke Arms clamping ankle turret!
    l_pc.add_arc_arm((0.30, 0.0, -SHIN_LEN), 1.80, 0.34, 0.88, 128.0, 202.0, bn_l, MAT_ARMOR, segs=16, bevel=0.026)
    l_pc.add_arc_arm((0.30, 0.0, -SHIN_LEN), 1.80, 0.34, 0.88, -22.0,  52.0, bn_l, MAT_ARMOR, segs=16, bevel=0.026)
    l_pc.add_arc_arm((0.30, 0.0, -SHIN_LEN), 1.94, 0.10, 0.30, 134.0, 196.0, bn_l, MAT_ARMOR_DARK, segs=12, bevel=0.01)
    l_pc.add_arc_arm((0.30, 0.0, -SHIN_LEN), 1.94, 0.10, 0.30, -16.0,  46.0, bn_l, MAT_ARMOR_DARK, segs=12, bevel=0.01)
    for py in (-1.72, 1.72):
        l_pc.add_cyl((0.30, py, -SHIN_LEN - 0.50), 0.26, 0.26, 1.06, "X", bn_l, MAT_ARMOR, segs=24, bevel=0.022)
        l_pc.add_cyl((0.30, py, -SHIN_LEN - 0.50), 0.14, 0.14, 1.16, "X", bn_l, MAT_MECH, segs=24, bevel=0.012)

    # Clean Armored Lower Ankle Neck Collar Sleeve
    l_pc.add_cyl((0.30, 0.0, -11.68), 1.02, 0.96, 0.92, "Z", bn_l, MAT_ARMOR_DARK, segs=32, bevel=0.03)

    _place_leg_parts(l_pc, bn_l, Matrix.Translation(knee_w))

    # --- D3. WIDE CIRCULAR ARMORED FOOT DRUM & 4 BOLD SPLAYED TRAPEZOIDAL TOE-CLAWS ---
    f_pc = PartCollector()
    z_gnd = -ANKLE_Z  # exact world Z = 0.000!
    fx = 0.30

    # Multi-tiered circular ankle turret bell & wide armored foot drum (ref_grid.png rows 15.8..18.4!)
    f_pc.add_cyl((fx, 0.0, z_gnd + 2.84), 1.48, 1.36, 1.38, "Z", bn_f, MAT_ARMOR, segs=36, bevel=0.055, bevel_segs=2)
    f_pc.add_cyl((fx, 0.0, z_gnd + 2.18), 1.72, 1.72, 0.32, "Z", bn_f, MAT_CAVITY, segs=36, bevel=0.02)
    f_pc.add_cyl((fx, 0.0, z_gnd + 1.88), 2.52, 1.82, 0.78, "Z", bn_f, MAT_FOOT, segs=36, bevel=0.06, bevel_segs=2)
    f_pc.add_cyl((fx, 0.0, z_gnd + 0.88), 2.66, 2.52, 1.34, "Z", bn_f, MAT_FOOT, segs=36, bevel=0.05, bevel_segs=2)
    f_pc.add_cyl((fx, 0.0, z_gnd + 0.14), 2.58, 2.62, 0.28, "Z", bn_f, MAT_ARMOR_DARK, segs=36, bevel=0.022)

    # 4 Bold Wide Beveled Trapezoidal Toe-Claws + Tall Twin-Slotted Drum Hinge Brackets
    for ang_deg in (0.0, 90.0, 180.0, 270.0):
        rad_a = math.radians(ang_deg)
        ca, sa = math.cos(rad_a), math.sin(rad_a)
        rot_z = Matrix.Rotation(rad_a, 4, "Z")

        bm_toe = bmesh.new()
        pts_toe = [
            (2.26, -0.62, z_gnd + 0.00), (3.88, -0.44, z_gnd + 0.00),
            (3.88,  0.44, z_gnd + 0.00), (2.26,  0.62, z_gnd + 0.00),
            (2.26, -0.54, z_gnd + 0.64), (3.82, -0.38, z_gnd + 0.18),
            (3.82,  0.38, z_gnd + 0.18), (2.26,  0.54, z_gnd + 0.64),
        ]
        vs = [bm_toe.verts.new(Vector(p)) for p in pts_toe]
        for fi in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            bm_toe.faces.new([vs[i] for i in fi])
        bmesh.ops.recalc_face_normals(bm_toe, faces=bm_toe.faces)
        bmesh.ops.bevel(bm_toe, geom=list(bm_toe.edges), offset=0.038, segments=2, affect="EDGES", clamp_overlap=True)
        bmesh.ops.transform(bm_toe, matrix=Matrix.Translation((fx, 0.0, 0.0)) @ rot_z, verts=bm_toe.verts)
        f_pc.add_bm(bm_toe, bn_f, MAT_FOOT)

        # Tall vertical double-ribbed slotted drum bracket above each toe
        hx_loc = fx + ca * 2.58
        hy_loc = sa * 2.58
        f_pc.add_box((hx_loc, hy_loc, z_gnd + 0.94), (0.26, 0.72, 1.12), bn_f, MAT_FOOT, bevel=0.028,
                     rot_euler=(0.0, 0.0, rad_a))
        for sy_off in (-0.17, 0.17):
            sl_x = fx + ca * 2.70 - sa * sy_off
            sl_y = sa * 2.70 + ca * sy_off
            f_pc.add_box((sl_x, sl_y, z_gnd + 0.94), (0.09, 0.09, 0.92), bn_f, MAT_CAVITY, bevel=0.008,
                         rot_euler=(0.0, 0.0, rad_a))

    _place_leg_parts(f_pc, bn_f, Matrix.Translation(ankle_w))


def build_four_legs(pc: PartCollector):
    for spec in LEG_SPECS:
        _build_single_leg(pc, spec)


# ---------------------------------------------------------------------------
# 7. Merge Parts, Clean Seam-Free UVs, Build Exact 16-Bone Rig & Export GLB
# ---------------------------------------------------------------------------

def _apply_uvs(bm, uv_layer, uv_mode, uv_params):
    sc = 0.068
    if uv_mode == "cargo_flank":
        y0, y1 = uv_params["y0"], uv_params["y1"]
        z0, z1 = uv_params["z0"], uv_params["z1"]
        ylen = max(1e-4, y1 - y0)
        zlen = max(1e-4, z1 - z0)
        for f in bm.faces:
            for l in f.loops:
                co = l.vert.co
                u = (co.y - y0) / ylen
                v = (co.z - z0) / zlen
                l[uv_layer].uv = (max(0.0, min(1.0, u)), max(0.0, min(1.0, v)))
    elif uv_mode in ("cyl_x", "cyl_y", "cyl_z"):
        ctr = uv_params.get("center", Vector((0.0, 0.0, 0.0)))
        for f in bm.faces:
            n = f.normal
            if uv_mode == "cyl_z":
                is_cap = abs(n.z) > 0.72
                for l in f.loops:
                    d = l.vert.co - ctr
                    if is_cap:
                        l[uv_layer].uv = (d.x * sc + 0.24, d.y * sc + 0.21)
                    else:
                        ang = math.atan2(d.y, d.x) / math.tau + 0.5
                        l[uv_layer].uv = (ang, d.z * sc + 0.21)
            elif uv_mode == "cyl_x":
                is_cap = abs(n.x) > 0.72
                for l in f.loops:
                    d = l.vert.co - ctr
                    if is_cap:
                        l[uv_layer].uv = (d.y * sc + 0.24, d.z * sc + 0.21)
                    else:
                        ang = math.atan2(d.z, d.y) / math.tau + 0.5
                        l[uv_layer].uv = (ang, d.x * sc + 0.21)
            else:
                is_cap = abs(n.y) > 0.72
                for l in f.loops:
                    d = l.vert.co - ctr
                    if is_cap:
                        l[uv_layer].uv = (d.x * sc + 0.24, d.z * sc + 0.21)
                    else:
                        ang = math.atan2(d.z, d.x) / math.tau + 0.5
                        l[uv_layer].uv = (ang, d.y * sc + 0.21)
    else:
        for f in bm.faces:
            n = f.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for l in f.loops:
                co = l.vert.co
                if ax >= ay and ax >= az:
                    u, v = co.y * sc + 0.13, co.z * sc + 0.11
                elif ay >= ax and ay >= az:
                    u, v = co.x * sc + 0.13, co.z * sc + 0.11
                else:
                    u, v = co.x * sc + 0.13, co.y * sc + 0.11
                l[uv_layer].uv = (u, v)


def _split_sharp_edges(bm, angle_deg=38.0):
    thresh = math.radians(angle_deg)
    sharp = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0.0) >= thresh]
    if sharp:
        bmesh.ops.split_edges(bm, edges=sharp)


def build_rigged_atact():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    print("[AT-ACT v5] Generating 2K Rogue One weathered durasteel & sun-bleached sandy-ochre cargo PBR maps...")
    arm_alb, arm_d_alb, foot_alb, arm_nrm, arm_orm = _build_armor_textures(2048)
    crg_alb, crd_alb, crg_nrm, crg_orm = _build_cargo_textures(2048)
    mch_alb, mch_nrm, mch_orm = _build_mech_textures(1024)

    mats = [
        _make_pbr_material("ATACT_Hull_Armor", arm_alb, arm_nrm, arm_orm, normal_str=0.82),
        _make_pbr_material("ATACT_Cargo_Ochre", crg_alb, crg_nrm, crg_orm, normal_str=0.82),
        _make_pbr_material("ATACT_Cargo_Cradle", crd_alb, crg_nrm, crg_orm, normal_str=0.82),
        _make_pbr_material("ATACT_Dark_Mechanical", mch_alb, mch_nrm, mch_orm, normal_str=0.75),
        _make_visor_material(),
        _make_pbr_material("ATACT_Armor_Accent", arm_d_alb, arm_nrm, arm_orm, normal_str=0.80),
        _make_deep_cavity_material(),
        _make_pbr_material("ATACT_Foot_Weathered", foot_alb, arm_nrm, arm_orm, normal_str=0.85),
    ]

    print("[AT-ACT v5] Sculpting photogrammetric 1:1 Rogue One AT-ACT hard-surface geometry...")
    pc = PartCollector()
    build_upper_hull_and_underbelly(pc)
    build_cargo_module_and_cradle(pc)
    build_head_and_cheek_guns(pc)
    build_four_legs(pc)

    bone_names = [
        "atat_body",
        "atat_neckHead", "atat_side_gun_l", "atat_side_gun_r",
        "atat_fl_upper", "atat_fl_lower", "atat_fl_foot",
        "atat_fr_upper", "atat_fr_lower", "atat_fr_foot",
        "atat_rl_upper", "atat_rl_lower", "atat_rl_foot",
        "atat_rr_upper", "atat_rr_lower", "atat_rr_foot",
    ]
    bone_to_idx = {n: i for i, n in enumerate(bone_names)}

    final_bm = bmesh.new()
    uv_layer = final_bm.loops.layers.uv.new("UVMap")
    deform_layer = final_bm.verts.layers.deform.new()

    for bm_part, bone_name, mat_idx, uv_mode, uv_params, sm_ang in pc.parts:
        _split_sharp_edges(bm_part, sm_ang)
        p_uv = bm_part.loops.layers.uv.new("UVMap")
        _apply_uvs(bm_part, p_uv, uv_mode, uv_params)
        b_idx = bone_to_idx[bone_name]

        v_map = {}
        for v in bm_part.verts:
            nv = final_bm.verts.new(v.co - ARM_LOC)
            nv[deform_layer][b_idx] = 1.0
            v_map[v.index] = nv
        for f in bm_part.faces:
            try:
                nf = final_bm.faces.new([v_map[v.index] for v in f.verts])
            except ValueError:
                continue
            nf.material_index = mat_idx
            nf.smooth = True
            for src_l, dst_l in zip(f.loops, nf.loops):
                dst_l[uv_layer].uv = src_l[p_uv].uv
        bm_part.free()

    bmesh.ops.triangulate(final_bm, faces=final_bm.faces)

    scene = bpy.context.scene
    root_empty = bpy.data.objects.new("atact", None)
    root_empty.location = (0.0, 0.0, 0.0)
    scene.collection.objects.link(root_empty)

    arm_data = bpy.data.armatures.new("AtActHullHolder")
    arm_obj = bpy.data.objects.new("AtActHullHolder", arm_data)
    arm_obj.parent = root_empty
    arm_obj.location = ARM_LOC
    scene.collection.objects.link(arm_obj)

    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones

    def _add_bone(name, head_w, length, parent_name=None):
        b = eb.new(name)
        hl = head_w - ARM_LOC
        b.head = hl
        b.tail = hl + Vector((0.0, 0.0, length))
        b.roll = 0.0
        if parent_name:
            b.parent = eb[parent_name]
            b.use_connect = False
        return b

    _add_bone("atat_body", BODY_HEAD_W, 12.854, None)
    _add_bone("atat_neckHead", NECK_PIVOT_W, 8.670, "atat_body")

    m_head_rest = (
        Matrix.Translation(NECK_PIVOT_W)
        @ Matrix.Rotation(-HEAD_REST_PITCH, 4, "X")
        @ Matrix.Translation(-NECK_PIVOT_W)
    )
    piv_gun_l = m_head_rest @ Vector((-CHEEK_GUN_X, CHEEK_GUN_Y, CHEEK_GUN_Z))
    piv_gun_r = m_head_rest @ Vector(( CHEEK_GUN_X, CHEEK_GUN_Y, CHEEK_GUN_Z))
    _add_bone("atat_side_gun_l", piv_gun_l, 8.670, "atat_neckHead")
    _add_bone("atat_side_gun_r", piv_gun_r, 8.670, "atat_neckHead")

    for spec in LEG_SPECS:
        k = spec["key"]
        hx, hy, kdz = spec["hx"], spec["hy"], spec["kdz"]
        thigh_len = math.hypot(THIGH_DZ, kdz)
        _add_bone(f"atat_{k}_upper", Vector((hx, hy, HIP_Z)), thigh_len, "atat_body")
        _add_bone(f"atat_{k}_lower", Vector((hx, hy - kdz, KNEE_Z)), SHIN_LEN, f"atat_{k}_upper")
        _add_bone(f"atat_{k}_foot",  Vector((hx, hy - kdz, ANKLE_Z)), SHIN_LEN, f"atat_{k}_lower")

    bpy.ops.object.mode_set(mode="OBJECT")

    mesh_data = bpy.data.meshes.new("atat_skinned_hull")
    for m in mats:
        mesh_data.materials.append(m)
    final_bm.to_mesh(mesh_data)
    final_bm.free()
    mesh_data.update()

    mesh_obj = bpy.data.objects.new("atat_skinned_hull", mesh_data)
    mesh_obj.parent = arm_obj
    mesh_obj.location = (0.0, 0.0, 0.0)
    scene.collection.objects.link(mesh_obj)

    for bn in bone_names:
        mesh_obj.vertex_groups.new(name=bn)

    arm_mod = mesh_obj.modifiers.new("Armature", "ARMATURE")
    arm_mod.object = arm_obj

    vg_counts = {bn: 0 for bn in bone_names}
    unweighted = 0
    z_min_w, z_max_w = 1e9, -1e9
    for v in mesh_data.vertices:
        zw = (ARM_LOC + v.co).z
        z_min_w = min(z_min_w, zw)
        z_max_w = max(z_max_w, zw)
        if not v.groups:
            unweighted += 1
        else:
            for g in v.groups:
                if g.weight > 0.5:
                    vg_counts[bone_names[g.group]] += 1

    godot_tip_y = BARREL_TIP_LEN * math.sin(HEAD_REST_PITCH)
    godot_tip_z = BARREL_TIP_LEN * math.cos(HEAD_REST_PITCH)
    print(f"[AT-ACT v5] Exact Godot cheek gun bone-local tip: (0.0, {godot_tip_y:.4f}, {godot_tip_z:.4f})")

    tri_count = len(mesh_data.polygons)
    print(f"[AT-ACT v5] Mesh Audit: verts={len(mesh_data.vertices)}, tris={tri_count}, unweighted={unweighted}")
    print(f"[AT-ACT v5] World Z bounds: min={z_min_w:.4f}, max={z_max_w:.4f} (Hip/H={HIP_Z/max(1.0, z_max_w):.3f})")
    print(f"[AT-ACT v5] Bone weights: {vg_counts}")
    assert unweighted == 0, f"Found {unweighted} unweighted vertices!"
    for bn, cnt in vg_counts.items():
        assert cnt > 0, f"Bone {bn} has ZERO weighted vertices!"

    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    tmp_glb = OUT_GLB + ".tmp.glb"
    bpy.ops.export_scene.gltf(
        filepath=tmp_glb,
        export_format="GLB",
        export_image_format="JPEG",
        export_image_quality=92,
        export_texcoords=True,
        export_normals=True,
        export_tangents=True,
        export_materials="EXPORT",
        export_skins=True,
        export_yup=True,
    )
    shutil.move(tmp_glb, OUT_GLB)
    kb = os.path.getsize(OUT_GLB) / 1024.0
    print(f"[AT-ACT v5] EXPORTED {OUT_GLB} ({kb:.1f} KB, {tri_count} tris)")
    return tri_count, kb, vg_counts


# ---------------------------------------------------------------------------
# 8. Studio Reference Comparison Renders & Side-by-Side Composite Sheet!
# ---------------------------------------------------------------------------

def render_studio_verification():
    os.makedirs(SCRATCH_DIR, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=OUT_GLB)

    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")

    pb_head = arm.pose.bones["atat_neckHead"]
    pb_head.rotation_mode = "YXZ"
    pb_head.rotation_euler = Euler((HEAD_REST_PITCH, math.radians(-2.0), 0.0), "YXZ")

    # Exact mid-stride stance of reference photo!
    target_z_offs = {"fl": 4.2, "fr": -1.4, "rl": -0.8, "rr": 2.0}
    for spec in LEG_SPECS:
        k = spec["key"]
        kdz = spec["kdz"]
        l1 = math.hypot(THIGH_DZ, kdz)
        l2 = SHIN_LEN
        rest_ta = math.atan2(kdz, THIGH_DZ)
        dz = target_z_offs[k]
        dy_down = (HIP_Z - ANKLE_Z) - 0.55
        d = max(abs(l1 - l2) + 0.4, min(l1 + l2 - 0.08, math.hypot(dz, dy_down)))
        base_a = math.atan2(dz, dy_down)
        cos_b = max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2.0 * l1 * d)))
        alpha1 = base_a + math.acos(cos_b)
        knee_z = l1 * math.sin(alpha1)
        knee_d = l1 * math.cos(alpha1)
        alpha2 = math.atan2(dz - knee_z, dy_down - knee_d)
        rx1 = rest_ta - alpha1
        rx2 = -alpha2 - rx1
        rx_ft = -(rx1 + rx2)

        for suf, rx in (("upper", rx1), ("lower", rx2), ("foot", rx_ft)):
            pb = arm.pose.bones[f"atat_{k}_{suf}"]
            pb.rotation_mode = "XYZ"
            pb.rotation_euler = Euler((rx, 0.0, 0.0), "XYZ")

    pb_body = arm.pose.bones["atat_body"]
    pb_body.location = Vector((0.0, -0.55, 0.0))
    bpy.ops.object.mode_set(mode="OBJECT")

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"

    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.11, 0.112, 0.116, 1.0)
    bg.inputs[1].default_value = 0.85

    def _add_sun(name, rot_deg, energy, color=(1.0, 0.99, 0.97), angle_deg=16.0):
        ld = bpy.data.lights.new(name, "SUN")
        ld.energy = energy
        ld.color = color
        ld.angle = math.radians(angle_deg)
        lo = bpy.data.objects.new(name, ld)
        lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        scene.collection.objects.link(lo)

    _add_sun("KeySun",  (40.0,  16.0,  58.0), 4.1, (1.00, 0.98, 0.95), angle_deg=16.0)
    _add_sun("FillSun", (66.0, -12.0, 125.0), 1.5, (0.92, 0.95, 1.00), angle_deg=34.0)
    _add_sun("RimSun",  (34.0, -22.0, -60.0), 1.8, (0.96, 0.98, 1.00), angle_deg=20.0)

    cam_d = bpy.data.cameras.new("StudioCam")
    cam_d.clip_start = 0.5
    cam_d.clip_end = 500.0
    cam_o = bpy.data.objects.new("StudioCam", cam_d)
    scene.collection.objects.link(cam_o)
    scene.camera = cam_o

    def _shoot(fname, loc, target, lens=46.0, rx=1440, ry=1080):
        scene.render.resolution_x = rx
        scene.render.resolution_y = ry
        cam_d.lens = lens
        cam_o.location = Vector(loc)
        cam_o.rotation_euler = (Vector(target) - cam_o.location).to_track_quat("-Z", "Y").to_euler()
        out_p = os.path.join(SCRATCH_DIR, fname)
        scene.render.filepath = out_p
        bpy.ops.render.render(write_still=True)
        print(f"[AT-ACT v5] Rendered {out_p}")
        return out_p

    p_hero = _shoot("atact_v5_studio_34_hero.png", (62.0, -50.0, 26.8), (0.0, 0.6, 20.6), lens=44.0, rx=1440, ry=1080)
    _shoot("atact_v5_head_cargo.png", (31.0, -31.0, 34.0), (0.0, -4.5, 33.4), lens=48.0, rx=1280, ry=900)
    _shoot("atact_v5_foot_ankle.png", (28.0, -17.0, 10.5), (0.5, 3.6, 7.6), lens=46.0, rx=1280, ry=900)

    # Compose side-by-side comparison PNG (Reference LEFT vs AT-ACT v5 RIGHT)
    if os.path.exists(REF_IMG) and os.path.exists(p_hero):
        im_ref = bpy.data.images.load(REF_IMG)
        im_new = bpy.data.images.load(p_hero)
        im_ref.scale(960, 720)
        im_new.scale(960, 720)
        px_r = np.array(im_ref.pixels[:], dtype=np.float32).reshape((720, 960, 4))
        px_n = np.array(im_new.pixels[:], dtype=np.float32).reshape((720, 960, 4))
        comb = np.concatenate([px_r, px_n], axis=1)
        out_im = bpy.data.images.new("SideBySide", width=1920, height=720, alpha=False)
        out_im.pixels.foreach_set(comb.ravel())
        sbs_path = os.path.join(SCRATCH_DIR, "atact_v5_vs_ref_sidebyside.png")
        out_im.filepath_raw = sbs_path
        out_im.file_format = "PNG"
        out_im.save()
        print(f"[AT-ACT v5] Saved side-by-side comparison -> {sbs_path}")


def main():
    build_rigged_atact()
    render_studio_verification()
    print("ATACT_FILM_REF_AAA_V5_DONE")


if __name__ == "__main__":
    main()
