import bpy
import bmesh
import math
import os
import shutil
import numpy as np
from mathutils import Vector, Matrix, Euler

# Omega Squadrons - Film-Reference Rogue One AT-ACT AAA Sculptor & Rigger (v4)
# Strictly 7-bit ASCII. Built for Blender 5.3 -> Packed GLB for Godot 4.8.
# 100% drop-in replacement for assets/fotg/atact.glb matching scarif_walker.gd
# exact 16-bone skeleton names, rest positions, Identity Godot axes, and full
# per-segment vertex weights (zero runtime skinning repair needed).

OUT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\atact.glb"
SCRATCH_DIR = r"C:\Users\roese\.t3\userdata\providers\antigravity\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch\atact_v2"
TEX_DIR = os.path.join(SCRATCH_DIR, "tex")

# Exact Armature & Bone Coordinates (Blender world space, Z-up, -Y forward, +X left)
ARM_LOC = Vector((0.0, 4.793, 32.790))
BODY_HEAD_W = Vector((0.0, 4.793, 30.790))
NECK_PIVOT_W = Vector((0.0, -10.807, 31.990))
HEAD_REST_PITCH = 0.98  # scarif_walker.gd applies +0.98 rad around +X to bring head level

# Exact leg specs matching scarif_walker.gd ATAT_LEG_SPECS
LEG_SPECS = [
    {"key": "fl", "sx": 1.0,  "is_front": True,  "hx":  4.12, "hy": -4.557, "kdz": -0.17},
    {"key": "fr", "sx": -1.0, "is_front": False, "hx": -4.12, "hy": -4.557, "kdz":  1.80},
    {"key": "rl", "sx": 1.0,  "is_front": False, "hx":  4.12, "hy": 14.143, "kdz": -1.77},
    {"key": "rr", "sx": -1.0, "is_front": False, "hx": -4.12, "hy": 14.143, "kdz":  0.22},
]
HIP_Z = 22.990
KNEE_Z = 13.290
ANKLE_Z = 2.990
SHIN_LEN = KNEE_Z - ANKLE_Z  # 10.300
THIGH_DZ = HIP_Z - KNEE_Z    # 9.700

# Cheek gun pivot in horizontal posed head space (predatory Rogue One AT-ACT head)
CHEEK_GUN_X = 3.26
CHEEK_GUN_Y = -15.88
CHEEK_GUN_Z = 28.34
BARREL_TIP_LEN = 7.80  # exact tip at gy - 7.80 -> Godot bone local (0.0, 6.478, 4.345)


# ---------------------------------------------------------------------------
# 1. Procedural 2K PBR Texture Generators (ILM Durasteel + Burnt-Orange Cargo)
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
    # ILM Rogue One weathered Imperial durasteel (#AEACA7 average):
    # Crisp staggered architectural hull plating, hairline seam grooves + micro edge-wear
    # highlights, brushed rolled steel grain, subtle downward tropical rain/salt streaks.
    # ZERO blurry watercolor Perlin clouds and ZERO (0.5, 0.5) crosshair seams!
    u = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)
    U, V = np.meshgrid(u, v)

    n_broad = _fbm_2d(res, seed=111, octaves=(4, 8, 16), weights=(0.42, 0.34, 0.24))
    n_grain = _fbm_2d(res, seed=177, octaves=(32, 64, 128, 256), weights=(0.24, 0.28, 0.28, 0.20))
    n_brush_h = _streak_noise(res, seed=213, x_freq=18, y_freq=220)
    n_streaks = _streak_noise(res, seed=313, x_freq=96, y_freq=7) * 0.58 + \
                _streak_noise(res, seed=314, x_freq=192, y_freq=12) * 0.42

    # Asymmetric Imperial armor panel layout (offset away from 0.25/0.50 cap centers!)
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
        (0.022, -0.018, 0.012, -0.008),
        (-0.014, 0.025, -0.020, 0.014),
        (0.015, -0.012, 0.020, -0.016),
    ]

    # Horizontal seams + downward salt-rain trails directly underneath each horizontal seam
    for pos in h_seams:
        dv = np.minimum(np.abs(V - pos), 1.0 - np.abs(V - pos))
        seam_mask = np.maximum(seam_mask, np.clip(1.0 - dv / 0.0014, 0.0, 1.0))
        # Subtle worn metallic edge highlight immediately flanking seam
        edge_hi = np.maximum(edge_hi, np.exp(-((dv - 0.0030) / 0.0022) ** 2) * 0.55)
        # Downward weathering trail below horizontal seam (smaller V = lower in UV)
        below = np.mod(pos - V, 1.0)
        trail = np.exp(-below / 0.055) * (below > 0.001) * (below < 0.18) * np.clip((n_streaks - 0.34) * 1.85, 0.0, 1.0)
        seam_drip = np.maximum(seam_drip, trail)

    # Staggered vertical seams + subtle per-panel tone shift + micro fastener rivets near intersections
    for r_idx, vs_list in enumerate(v_seams_by_row):
        rmask = (row_id == r_idx)
        col_idx = np.zeros((res, res), dtype=np.int32)
        for ci, vpos in enumerate(vs_list):
            col_idx += (U >= vpos).astype(np.int32)
            du = np.minimum(np.abs(U - vpos), 1.0 - np.abs(U - vpos))
            seam_mask = np.where(rmask, np.maximum(seam_mask, np.clip(1.0 - du / 0.0014, 0.0, 1.0)), seam_mask)
            edge_hi = np.where(rmask, np.maximum(edge_hi, np.exp(-((du - 0.0030) / 0.0022) ** 2) * 0.45), edge_hi)
            # Corner fastener dimples near seam intersections
            for hpos in h_seams:
                for off_u, off_v in ((-0.011, 0.011), (0.011, 0.011), (-0.011, -0.011), (0.011, -0.011)):
                    du_r = np.minimum(np.abs(U - (vpos + off_u) % 1.0), 1.0 - np.abs(U - (vpos + off_u) % 1.0))
                    dv_r = np.minimum(np.abs(V - (hpos + off_v) % 1.0), 1.0 - np.abs(V - (hpos + off_v) % 1.0))
                    rr = np.sqrt(du_r * du_r + dv_r * dv_r)
                    rivet_dimple = np.maximum(rivet_dimple, np.clip(1.0 - rr / 0.0022, 0.0, 1.0))
        for ci in range(4):
            panel_tone = np.where(rmask & (col_idx == ci), tone_table[r_idx][ci], panel_tone)

    # Fine rolled durasteel grain + subtle tonal aging (crisp, NEVER blurry clouds!)
    surface_var = (n_broad - 0.5) * 0.085 + (n_grain - 0.5) * 0.075 + (n_brush_h - 0.5) * 0.025 + panel_tone
    general_streaks = np.clip((n_streaks - 0.54) * 1.8, 0.0, 1.0) * 0.065
    grime = np.clip(seam_mask * 0.44 + seam_drip * 0.24 + rivet_dimple * 0.30 + general_streaks, 0.0, 0.62)
    wear_bright = edge_hi * (0.45 + 0.55 * n_grain) * 0.075

    # Warm-neutral Rogue One Imperial Durasteel Grey (#AEACA7 base)
    r = 0.688 + surface_var + wear_bright - grime * 0.38
    g = 0.682 + surface_var + wear_bright - grime * 0.39
    b = 0.668 + surface_var + wear_bright - grime * 0.41
    albedo = np.stack([r, g, b], axis=-1)

    # Cooler darker weathered gunmetal-grey accent variant (bulkheads, recessed chin, inner drums)
    albedo_dark = np.stack([r * 0.74, g * 0.75, b * 0.76], axis=-1)

    # Lower-leg / foot subtle coastal weathered durasteel variant (matches ref_crop_foot.png -- neutral weathered steel!)
    salt_patina = np.clip((n_broad - 0.42) * 1.4, 0.0, 1.0) * 0.10 + seam_drip * 0.10
    fr = (r * 0.92) * (1.0 - salt_patina) + 0.49 * salt_patina
    fg = (g * 0.92) * (1.0 - salt_patina) + 0.49 * salt_patina
    fb = (b * 0.92) * (1.0 - salt_patina) + 0.48 * salt_patina
    albedo_foot = np.stack([fr, fg, fb], axis=-1)

    # Crisp micro-beveled panel seam normals + rolled steel grain
    height = n_grain * 0.16 + n_brush_h * 0.06 + edge_hi * 0.08 - seam_mask * 0.68 - rivet_dimple * 0.45
    normal = _height_to_normal(height, strength=2.9)

    # True Metallic-Roughness PBR contrast (preserved in Godot!)
    ao = np.clip(1.0 - seam_mask * 0.48 - rivet_dimple * 0.34 - seam_drip * 0.24 - np.clip(0.48 - n_broad, 0.0, 0.48) * 0.18, 0.42, 1.0)
    rough = np.clip(0.56 + (n_broad - 0.5) * 0.14 + (n_grain - 0.5) * 0.10 + grime * 0.24 - edge_hi * 0.14, 0.42, 0.86)
    metal = np.clip(0.28 + edge_hi * 0.18 - grime * 0.14 + (n_grain - 0.5) * 0.07, 0.12, 0.48)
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
    # Iconic Rogue One weathered industrial burnt-orange / sandy copper-ochre (#D28447 base)!
    # Engineered to stay unmistakably warm weathered Imperial orange on BOTH sunlit AND
    # deep cyan-sky shadow sides on Scarif (low linear blue prevents olive-grey shift!),
    # with sun-bleached center patina, burnt-sienna slot rust streaks, chipped bare-steel
    # perimeter wear, and strong crevice AO!
    u = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)
    U, V = np.meshgrid(u, v)

    n_macro = _fbm_2d(res, seed=511, octaves=(4, 8, 16, 32), weights=(0.36, 0.30, 0.22, 0.12))
    n_mid = _fbm_2d(res, seed=512, octaves=(16, 32, 64, 128), weights=(0.30, 0.30, 0.24, 0.16))
    n_fine = _fbm_2d(res, seed=519, octaves=(96, 192), weights=(0.55, 0.45))
    n_streaks = _streak_noise(res, seed=523, x_freq=72, y_freq=6) * 0.56 + \
                _streak_noise(res, seed=524, x_freq=160, y_freq=10) * 0.44

    # Sun-baked warm sandy copper-ochre highlight across center panel (matches ref_crop_cargo.png 1:1!)
    center_sun = np.exp(-(((U - 0.54) / 0.40) ** 2 + ((V - 0.54) / 0.44) ** 2))
    mottle = (n_macro - 0.5) * 0.11 + (n_mid - 0.5) * 0.08 + (n_fine - 0.5) * 0.032

    # Authentic Rogue One weathered industrial copper-ochre (#DC9456 mid -> #E6AB72 sun-warmed center)!
    # Velvety weathered paint stays rich in blazing Scarif sunlight (no ACES white-out!) AND unmistakable orange in cyan shadow!
    base_r = 0.848 + 0.042 * center_sun + mottle
    base_g = 0.592 + 0.068 * center_sun + mottle * 0.84
    base_b = 0.352 + 0.072 * center_sun + mottle * 0.70

    # Strong top roof-overhang shadow grime, bottom rail dirt & side chamfer wear
    top_grime = np.exp(-((1.0 - V) / 0.065)) * (0.50 + 0.52 * n_mid)
    bot_grime = np.exp(-(V / 0.085)) * (0.44 + 0.56 * n_macro)
    side_grime = (np.exp(-(U / 0.048)) + np.exp(-((1.0 - U) / 0.048))) * (0.30 + 0.48 * n_mid)

    # Realistic burnt-sienna & rust-oil drips streaking below the 2 capsule slots & 3 circular bolt bores!
    slot_drips = np.zeros((res, res), dtype=np.float32)
    slot_ao = np.zeros((res, res), dtype=np.float32)
    drip_sources = [
        (0.305, 0.65, 0.024, 0.44, 0.62),
        (0.695, 0.65, 0.024, 0.44, 0.58),
        (0.500, 0.76, 0.017, 0.34, 0.50),
        (0.365, 0.32, 0.015, 0.24, 0.40),
        (0.635, 0.32, 0.015, 0.24, 0.40),
    ]
    for su, sv, width_u, drop_v, inten in drip_sources:
        below = np.clip(sv - V, 0.0, 1.0)
        in_below = (V <= sv)
        du = np.abs(U - su) / (width_u * (1.0 + below * 1.55))
        streak = in_below * np.exp(-du * du * 2.2) * np.exp(-below / max(0.05, drop_v * 0.52))
        slot_drips = np.maximum(slot_drips, streak * inten * (0.48 + 0.72 * n_streaks))

    # Downward weathering drips beneath the top shadow overhang
    top_drips = np.exp(-((1.0 - V) / 0.14)) * np.clip((n_streaks - 0.46) * 1.8, 0.0, 1.0) * 0.32

    # Deep contact AO halo around the 2 capsule slots, 3 bolt holes & louver columns
    for cu in (0.305, 0.695):
        du = np.abs(U - cu) / 0.024
        dv = np.abs(V - 0.735) / 0.105
        slot_ao = np.maximum(slot_ao, np.exp(-(du * du + dv * dv) * 1.8) * 0.56)
    for cu, cv in ((0.500, 0.76), (0.365, 0.32), (0.635, 0.32)):
        dr = np.sqrt(((U - cu) / 0.022) ** 2 + ((V - cv) / 0.034) ** 2)
        slot_ao = np.maximum(slot_ao, np.exp(-dr * dr * 2.0) * 0.54)
    # Subtle louver recess AO bands along front & rear louver columns
    for lu in (0.115, 0.885):
        du_l = np.abs(U - lu) / 0.072
        in_l = (V >= 0.14) & (V <= 0.78)
        slot_ao = np.maximum(slot_ao, np.where(in_l, np.exp(-du_l * du_l * 1.8) * 0.22, 0.0))

    # Chipped bare durasteel paint wear along perimeter bevels & corners!
    edge_dist = np.minimum(np.minimum(U, 1.0 - U), np.minimum(V, 1.0 - V))
    chip_mask = np.clip((0.028 - edge_dist) / 0.022, 0.0, 1.0) * np.clip((n_mid - 0.48) * 3.0, 0.0, 1.0)
    chip_mask = np.clip(chip_mask + np.clip((n_fine - 0.80) * 4.5, 0.0, 1.0) * np.clip((0.065 - edge_dist) / 0.065, 0.0, 1.0), 0.0, 0.80)

    # Blend copper-ochre into rich warm umber/burnt-sienna grime (#5C351B) - NEVER grey mud!
    rust_dirt = np.clip(top_grime * 0.52 + bot_grime * 0.42 + side_grime * 0.28 + slot_drips + top_drips + slot_ao * 0.34, 0.0, 0.80)
    r = base_r * (1.0 - rust_dirt * 0.54) + 0.38 * (rust_dirt * 0.54)
    g = base_g * (1.0 - rust_dirt * 0.60) + 0.22 * (rust_dirt * 0.60)
    b = base_b * (1.0 - rust_dirt * 0.68) + 0.11 * (rust_dirt * 0.68)

    # Overlay subtle chipped weathered steel edges (#727476)
    r = r * (1.0 - chip_mask * 0.65) + 0.48 * (chip_mask * 0.65)
    g = g * (1.0 - chip_mask * 0.65) + 0.48 * (chip_mask * 0.65)
    b = b * (1.0 - chip_mask * 0.65) + 0.49 * (chip_mask * 0.65)
    albedo = np.stack([r, g, b], axis=-1)

    # Matching lower cradle weathered copper-ochre albedo (slightly deeper warm ochre, 1024x1024)
    cradle_drips = np.zeros((res, res), dtype=np.float32)
    for su in (0.37, 0.50, 0.63):
        du = np.abs(U - su) / 0.030
        cradle_drips = np.maximum(cradle_drips, np.exp(-du * du * 1.9) * np.clip(0.84 - V, 0.0, 1.0) * 0.48 * (0.55 + 0.65 * n_streaks))
    c_dirt = np.clip(top_grime * 0.46 + bot_grime * 0.34 + cradle_drips + top_drips * 0.5, 0.0, 0.76)
    cr = (base_r * 0.92) * (1.0 - c_dirt * 0.50) + 0.35 * (c_dirt * 0.50)
    cg = (base_g * 0.90) * (1.0 - c_dirt * 0.56) + 0.20 * (c_dirt * 0.56)
    cb = (base_b * 0.86) * (1.0 - c_dirt * 0.64) + 0.10 * (c_dirt * 0.64)
    cr = cr * (1.0 - chip_mask * 0.55) + 0.46 * (chip_mask * 0.55)
    cg = cg * (1.0 - chip_mask * 0.55) + 0.46 * (chip_mask * 0.55)
    cb = cb * (1.0 - chip_mask * 0.55) + 0.47 * (chip_mask * 0.55)
    albedo_cradle_1k = np.stack([cr, cg, cb], axis=-1)[::2, ::2, :]

    # Crisp painted industrial steel micro-relief + paint-chip step normal!
    height = n_mid * 0.18 + n_fine * 0.14 - chip_mask * 0.36 - rust_dirt * 0.08
    normal = _height_to_normal(height, strength=2.4)

    ao = np.clip(1.0 - top_grime * 0.46 - bot_grime * 0.38 - side_grime * 0.24 - slot_ao * 0.58, 0.32, 1.0)
    rough = np.clip(0.68 + (n_macro - 0.5) * 0.14 + rust_dirt * 0.18 - chip_mask * 0.28, 0.42, 0.92)
    metal = np.clip(0.11 - rust_dirt * 0.05 + chip_mask * 0.44 + (n_mid - 0.5) * 0.04, 0.04, 0.56)
    orm = np.stack([ao, rough, metal], axis=-1)

    return (
        _save_and_load_image("ATACT_Cargo_Albedo", albedo, "sRGB"),
        _save_and_load_image("ATACT_Cradle_Albedo", albedo_cradle_1k, "sRGB"),
        _save_and_load_image("ATACT_Cargo_Normal", normal, "Non-Color"),
        _save_and_load_image("ATACT_Cargo_ORM", orm, "Non-Color"),
    )


def _build_mech_textures(res=1024):
    # Machined dark Imperial gunmetal steel (#52565C -- readable metallic highlights, NEVER black blob!)
    n_macro = _fbm_2d(res, seed=711, octaves=(4, 8, 16, 32), weights=(0.38, 0.30, 0.20, 0.12))
    n_micro = _fbm_2d(res, seed=712, octaves=(64, 128), weights=(0.60, 0.40))
    n_brush = _streak_noise(res, seed=713, x_freq=180, y_freq=18)

    v_base = 0.425 + (n_macro - 0.5) * 0.09 + (n_micro - 0.5) * 0.04 + (n_brush - 0.5) * 0.035
    albedo = np.stack([v_base * 0.96, v_base * 0.99, v_base * 1.04], axis=-1)
    normal = _height_to_normal(n_micro * 0.18 + n_brush * 0.14, strength=2.2)

    ao = np.clip(0.88 + (n_macro - 0.5) * 0.20, 0.55, 1.0)
    rough = np.clip(0.45 + (n_macro - 0.5) * 0.14 + (n_micro - 0.5) * 0.08, 0.36, 0.66)
    metal = np.clip(0.58 + (n_micro - 0.5) * 0.10, 0.44, 0.72)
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
    # Pure deep ruby-crimson optical visor (stays intense crimson under Godot ACES!)
    mat = bpy.data.materials.new("ATACT_Visor_Crimson")
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.16, 0.004, 0.004, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.08
    bsdf.inputs["Roughness"].default_value = 0.10
    bsdf.inputs["Emission Color"].default_value = (1.0, 0.012, 0.010, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 3.6
    return mat


def _make_deep_cavity_material():
    mat = bpy.data.materials.new("ATACT_Deep_Cavity")
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.016, 0.017, 0.019, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.08
    bsdf.inputs["Roughness"].default_value = 0.92
    return mat


# ---------------------------------------------------------------------------
# 2. Hard-Surface Geometry Builder (Smooth Cylindrical UVs & Clean Bevels!)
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

    def add_arc_arm(self, center, r_mid, thick_r, width_x, a0_deg, a1_deg, bone_name, mat_idx=MAT_ARMOR, segs=16, bevel=0.028):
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
# 3. Module A: Sharp Trapezoidal Superstructure Hull, Bulkhead & Recessed Axle Bay
# ---------------------------------------------------------------------------

def build_upper_hull_and_underbelly(pc: PartCollector):
    bn = "atat_body"

    # Taut, sharp Rogue One AT-ACT hull profile (1:1 silhouette with uploaded_media_1798291119902.jpg!):
    #   Hip drum center Z = 22.99
    #   Upper hull sill Z = 25.45 (|X| = 5.48)
    #   Main sloped shoulder Z = 25.45 .. 33.48 (|X| = 5.48 -> 4.24)
    #   Crisp overhanging roof spine Z = 33.48 .. 35.62 (|X| = 4.24 -> 2.84)
    z_sill = 25.45
    z_shld = 33.48
    z_roof = 35.62
    flank_ang = math.atan2(5.48 - 4.24, z_shld - z_sill)

    # --- A1. Front Armored Shoulder Module (Y = -9.85 .. -3.05) ---
    pts_front = [
        (-5.36, -9.85, z_sill), ( 5.36, -9.85, z_sill),
        ( 5.48, -3.05, z_sill), (-5.48, -3.05, z_sill),
        (-4.04, -7.80, z_shld), ( 4.04, -7.80, z_shld),
        ( 4.24, -3.05, z_shld), (-4.24, -3.05, z_shld),
    ]
    pc.add_frustum_8(pts_front, bn, MAT_ARMOR, bevel=0.075, bevel_segs=2)

    pts_froof = [
        (-4.04, -7.80, z_shld - 0.04), ( 4.04, -7.80, z_shld - 0.04),
        ( 4.24, -3.05, z_shld - 0.04), (-4.24, -3.05, z_shld - 0.04),
        (-2.56, -6.50, z_roof - 0.14), ( 2.56, -6.50, z_roof - 0.14),
        ( 2.84, -3.05, z_roof),        (-2.84, -3.05, z_roof),
    ]
    pc.add_frustum_8(pts_froof, bn, MAT_ARMOR, bevel=0.065, bevel_segs=2)

    # Twin crisp recessed dark dorsal roof exhaust vents on front roof deck
    for sx in (-1.0, 1.0):
        pc.add_box((sx * 1.12, -4.85, z_roof - 0.03), (1.30, 2.28, 0.22), bn, MAT_ARMOR, bevel=0.03)
        pc.add_box((sx * 1.12, -4.85, z_roof + 0.05), (0.98, 1.84, 0.16), bn, MAT_CAVITY, bevel=0.012)
        for vi in (-0.42, 0.0, 0.42):
            pc.add_box((sx * 1.12, -4.85 + vi, z_roof + 0.08), (0.94, 0.08, 0.10), bn, MAT_ARMOR_DARK, bevel=0.008)

    # Deep Framed Front Recessed Windshield / Neck Baffle Bulkhead (ref_crop_head.png!)
    pts_brow_frame = [
        (-3.84, -9.98, 26.10), ( 3.84, -9.98, 26.10),
        ( 3.98, -9.10, 26.10), (-3.98, -9.10, 26.10),
        (-3.24, -8.04, 33.24), ( 3.24, -8.04, 33.24),
        ( 3.38, -7.28, 33.24), (-3.38, -7.28, 33.24),
    ]
    pc.add_frustum_8(pts_brow_frame, bn, MAT_ARMOR_DARK, bevel=0.06)
    pts_brow_cav = [
        (-3.18, -9.42, 26.42), ( 3.18, -9.42, 26.42),
        ( 3.30, -8.62, 26.42), (-3.30, -8.62, 26.42),
        (-2.66, -7.82, 32.86), ( 2.66, -7.82, 32.86),
        ( 2.78, -7.10, 32.86), (-2.78, -7.10, 32.86),
    ]
    pc.add_frustum_8(pts_brow_cav, bn, MAT_MECH, bevel=0.04)
    # Recessed twin baffle frames & crisp vertical center bulkhead divider
    pc.add_box((0.0, -8.65, 30.15), (0.36, 0.34, 5.10), bn, MAT_ARMOR_DARK, bevel=0.025, rot_euler=(-0.24, 0.0, 0.0))
    for sx in (-1.0, 1.0):
        pc.add_box((sx * 1.48, -8.52, 30.55), (2.10, 0.16, 3.80), bn, MAT_ARMOR_DARK, bevel=0.025, rot_euler=(-0.24, 0.0, 0.0))
    # Armored front neck socket collar
    pc.add_ring((0.0, -9.05, 28.55), 2.38, 1.92, 1.15, "Y", bn, MAT_ARMOR_DARK, segs=32, bevel=0.04)
    pc.add_cyl((0.0, -8.85, 28.55), 1.95, 1.90, 1.60, "Y", bn, MAT_CAVITY, segs=32, bevel=0.03)

    # Front shoulder side armor appliques, crisp lower overhang sill lip, vents & cargo lock latch
    for sx in (-1.0, 1.0):
        x_lo, x_hi = 5.12, 4.54
        pts_ap = [
            (sx * (x_lo - 0.20), -7.60, 27.85), (sx * (x_lo + 0.14), -7.60, 27.85),
            (sx * (x_lo + 0.14), -5.28, 27.85), (sx * (x_lo - 0.20), -5.28, 27.85),
            (sx * (x_hi - 0.20), -6.90, 31.68), (sx * (x_hi + 0.14), -6.90, 31.68),
            (sx * (x_hi + 0.14), -5.12, 31.68), (sx * (x_hi - 0.20), -5.12, 31.68),
        ]
        if sx < 0:
            pts_ap = [pts_ap[1], pts_ap[0], pts_ap[3], pts_ap[2], pts_ap[5], pts_ap[4], pts_ap[7], pts_ap[6]]
        pc.add_frustum_8(pts_ap, bn, MAT_ARMOR, bevel=0.035)

        # Crisp stepped horizontal sill trim lip running along front flank bottom
        pc.add_box((sx * 5.52, -6.45, z_sill + 0.14), (0.30, 6.82, 0.30), bn, MAT_ARMOR, bevel=0.03)
        # 3 sharp vertical dark cooling slits near front-bottom corner
        for vi in range(3):
            pc.add_box((sx * 5.36, -8.78 + vi * 0.28, 26.25), (0.14, 0.11, 0.78), bn, MAT_CAVITY, bevel=0.01,
                       rot_euler=(0.0, -sx * flank_ang, 0.0))
        # Cargo-bay front mechanical locking latch & circular rotary clamp knob (ref_crop_cargo.png!)
        pc.add_box((sx * 5.38, -4.18, 26.62), (0.24, 0.64, 1.08), bn, MAT_ARMOR_DARK, bevel=0.03,
                   rot_euler=(0.0, -sx * flank_ang, 0.0))
        pc.add_cyl((sx * 5.53, -4.02, 26.82), 0.23, 0.21, 0.20, "X", bn, MAT_ARMOR, segs=24, bevel=0.025)
        pc.add_box((sx * 5.38, -5.08, 26.22), (0.14, 0.12, 0.68), bn, MAT_CAVITY, bevel=0.01,
                   rot_euler=(0.0, -sx * flank_ang, 0.0))

    # --- A2. Mid-Hull Recessed Bay Core & Overhanging Roof Spine (Y = -3.12 .. +10.62) ---
    pts_core = [
        (-4.02, -3.12, 25.40), ( 4.02, -3.12, 25.40),
        ( 4.02, 10.62, 25.40), (-4.02, 10.62, 25.40),
        (-3.72, -3.12, z_shld + 0.05), ( 3.72, -3.12, z_shld + 0.05),
        ( 3.72, 10.62, z_shld + 0.05), (-3.72, 10.62, z_shld + 0.05),
    ]
    pc.add_frustum_8(pts_core, bn, MAT_CAVITY, bevel=0.05)

    # Crisp Overhanging Armored Roof Spine above cargo bay (casts deep dark top shadow gap!)
    pts_spine = [
        (-4.46, -3.12, z_shld), ( 4.46, -3.12, z_shld),
        ( 4.46, 10.62, z_shld), (-4.46, 10.62, z_shld),
        (-2.86, -3.12, z_roof), ( 2.86, -3.12, z_roof),
        ( 2.86, 10.62, z_roof), (-2.86, 10.62, z_roof),
    ]
    pc.add_frustum_8(pts_spine, bn, MAT_ARMOR, bevel=0.06, bevel_segs=2)
    # Layered central dorsal roof deck plates & armored inspection hatches
    pc.add_box((0.0, 3.75, z_roof + 0.06), (5.26, 13.55, 0.18), bn, MAT_ARMOR, bevel=0.035)
    for hy_d in (-0.8, 3.75, 8.2):
        pc.add_box((0.0, hy_d, z_roof + 0.16), (3.40, 3.30, 0.12), bn, MAT_ARMOR, bevel=0.03)
        pc.add_box((0.0, hy_d, z_roof + 0.21), (1.80, 1.65, 0.07), bn, MAT_ARMOR_DARK, bevel=0.02)

    # Crisp roof spine vertical armor panel seams & paired top-edge dark vents (flush, clean ref_crop_cargo!)
    ang_sp = math.atan2(4.46 - 2.86, z_roof - z_shld)
    for sx in (-1.0, 1.0):
        for ry in (-1.55, 1.55, 4.65, 7.65, 9.65):
            pc.add_box((sx * 3.65, ry, 0.5 * (z_shld + z_roof)), (0.10, 0.14, 2.48), bn, MAT_ARMOR_DARK, bevel=0.015,
                       rot_euler=(0.0, -sx * ang_sp, 0.0))
        for ny in (-2.25, -1.96, 2.15, 2.44, 6.45, 6.74, 9.35, 9.64):
            pc.add_box((sx * 3.04, ny, z_roof - 0.28), (0.12, 0.11, 0.44), bn, MAT_CAVITY, bevel=0.01,
                       rot_euler=(0.0, -sx * ang_sp, 0.0))

    # --- A3. Rear Armored Sloped Tail Section (Y = +10.55 .. +17.65) ---
    pts_rear = [
        (-5.48, 10.55, z_sill), ( 5.48, 10.55, z_sill),
        ( 5.02, 17.55, z_sill), (-5.02, 17.55, z_sill),
        (-4.24, 10.55, z_shld), ( 4.24, 10.55, z_shld),
        ( 3.70, 15.05, z_shld), (-3.70, 15.05, z_shld),
    ]
    pc.add_frustum_8(pts_rear, bn, MAT_ARMOR, bevel=0.075, bevel_segs=2)

    pts_rroof = [
        (-4.24, 10.55, z_shld - 0.04), ( 4.24, 10.55, z_shld - 0.04),
        ( 3.70, 15.05, z_shld - 0.04), (-3.70, 15.05, z_shld - 0.04),
        (-2.86, 10.55, z_roof),        ( 2.86, 10.55, z_roof),
        ( 2.46, 13.90, z_roof - 0.40), (-2.46, 13.90, z_roof - 0.40),
    ]
    pc.add_frustum_8(pts_rroof, bn, MAT_ARMOR, bevel=0.065, bevel_segs=2)

    for sx in (-1.0, 1.0):
        pc.add_box((sx * 5.30, 14.05, z_sill + 0.14), (0.28, 6.82, 0.30), bn, MAT_ARMOR, bevel=0.03)
        for ly in (11.55, 12.75, 15.15):
            pc.add_box((sx * 5.26, ly, 26.22), (0.18, 0.34, 0.48), bn, MAT_ARMOR_DARK, bevel=0.025,
                       rot_euler=(0.0, -sx * flank_ang, 0.0))
        for ly in (12.06, 12.32, 14.68):
            pc.add_box((sx * 5.28, ly, 26.14), (0.14, 0.11, 0.66), bn, MAT_CAVITY, bevel=0.01,
                       rot_euler=(0.0, -sx * flank_ang, 0.0))
        x_lo, x_hi = 4.98, 4.38
        pts_rp = [
            (sx * (x_lo - 0.20), 12.35, 28.15), (sx * (x_lo + 0.14), 12.35, 28.15),
            (sx * (x_lo + 0.14), 15.30, 28.15), (sx * (x_lo - 0.20), 15.30, 28.15),
            (sx * (x_hi - 0.20), 12.15, 31.85), (sx * (x_hi + 0.14), 12.15, 31.85),
            (sx * (x_hi + 0.14), 14.35, 31.85), (sx * (x_hi - 0.20), 14.35, 31.85),
        ]
        if sx < 0:
            pts_rp = [pts_rp[1], pts_rp[0], pts_rp[3], pts_rp[2], pts_rp[5], pts_rp[4], pts_rp[7], pts_rp[6]]
        pc.add_frustum_8(pts_rp, bn, MAT_ARMOR, bevel=0.035)

    # Rear Armored Cargo Ramp Door & Slatted Exhaust Grilles
    pts_rdoor = [
        (-2.72, 16.68, 26.40), ( 2.72, 16.68, 26.40),
        ( 2.72, 17.28, 26.40), (-2.72, 17.28, 26.40),
        (-2.20, 14.55, 32.65), ( 2.20, 14.55, 32.65),
        ( 2.20, 15.15, 32.65), (-2.20, 15.15, 32.65),
    ]
    pc.add_frustum_8(pts_rdoor, bn, MAT_ARMOR_DARK, bevel=0.05)
    for zi in range(5):
        zf = 27.25 + zi * 0.96
        yf = 16.96 - zi * 0.37
        pc.add_box((0.0, yf, zf), (3.36, 0.28, 0.24), bn, MAT_CAVITY, bevel=0.012)

    # --- A4. Armored Mechanical Underbelly & Tucked Recessed Concentric Front Axle Bay ---
    # Encloses the under-chest cleanly (NO naked giant protruding black water-boiler drum!)
    pts_belly = [
        (-3.40, -6.30, 21.05), ( 3.40, -6.30, 21.05),
        ( 3.40, 15.40, 21.05), (-3.40, 15.40, 21.05),
        (-4.52, -8.35, 25.52), ( 4.52, -8.35, 25.52),
        ( 4.52, 16.10, 25.52), (-4.52, 16.10, 25.52),
    ]
    pc.add_frustum_8(pts_belly, bn, MAT_ARMOR, bevel=0.10, bevel_segs=2)
    pc.add_box((0.0, 4.70, 20.88), (3.10, 17.60, 0.80), bn, MAT_ARMOR_DARK, bevel=0.06)

    # Armored Front Under-Chest Cowling Collar framing the recessed concentric axle bay cleanly!
    pts_chest_cowl = [
        (-3.28, -7.85, 22.90), ( 3.28, -7.85, 22.90),
        ( 3.28, -5.60, 22.90), (-3.28, -5.60, 22.90),
        (-4.35, -9.05, 25.50), ( 4.35, -9.05, 25.50),
        ( 4.35, -5.60, 25.50), (-4.35, -5.60, 25.50),
    ]
    pc.add_frustum_8(pts_chest_cowl, bn, MAT_ARMOR_DARK, bevel=0.08)

    # Layered Recessed Concentric Mechanical Front Axle Drum (ref_crop_head.png & ref_crop_cargo.png!)
    # Central axle tucked neatly inside front armored bay; layered concentric circular rings read cleanly on BOTH flanks!
    cy_f, cz_f = -6.75, 22.92
    pc.add_cyl((0.0, cy_f + 0.35, cz_f), 1.48, 1.48, 6.60, "X", bn, MAT_ARMOR_DARK, segs=32, bevel=0.04)
    for sx in (-1.0, 1.0):
        # Outer beveled armor flange ring (readable weathered grey catching light cleanly ahead of hip drum!)
        pc.add_ring((sx * 3.44, cy_f, cz_f), 1.92, 1.54, 0.42, "X", bn, MAT_ARMOR, segs=32, bevel=0.035)
        # Deep circular shadow groove
        pc.add_ring((sx * 3.54, cy_f, cz_f), 1.56, 1.42, 0.18, "X", bn, MAT_CAVITY, segs=28, bevel=0.012)
        # Raised machined weathered-steel intermediate disc (readable layered detail in 3/4 view!)
        pc.add_cyl((sx * 3.56, cy_f, cz_f), 1.42, 1.38, 0.34, "X", bn, MAT_ARMOR_DARK, segs=32, bevel=0.03)
        pc.add_ring((sx * 3.72, cy_f, cz_f), 1.36, 1.06, 0.18, "X", bn, MAT_ARMOR, segs=28, bevel=0.022)
        # Inner recessed groove + raised central circular axle hub & cap
        pc.add_ring((sx * 3.74, cy_f, cz_f), 1.06, 0.92, 0.12, "X", bn, MAT_CAVITY, segs=24, bevel=0.01)
        pc.add_cyl((sx * 3.78, cy_f, cz_f), 0.70, 0.64, 0.24, "X", bn, MAT_ARMOR_DARK, segs=24, bevel=0.025)
        pc.add_ring((sx * 3.90, cy_f, cz_f), 0.42, 0.25, 0.14, "X", bn, MAT_MECH, segs=24, bevel=0.015)

    # Twin Circular Mid-Underbelly Armored Coupling Hubs directly beneath ochre cradle (ref_crop_cargo.png!)
    for sx in (-1.0, 1.0):
        for dy_d in (1.42, 5.78):
            pc.add_cyl((sx * 3.82, dy_d, 22.52), 1.48, 1.46, 0.72, "X", bn, MAT_ARMOR, segs=36, bevel=0.045)
            pc.add_ring((sx * 4.18, dy_d, 22.52), 1.44, 1.12, 0.24, "X", bn, MAT_ARMOR, segs=36, bevel=0.025)
            pc.add_ring((sx * 4.14, dy_d, 22.52), 1.14, 1.04, 0.10, "X", bn, MAT_CAVITY, segs=32, bevel=0.01)
            pc.add_cyl((sx * 4.19, dy_d, 22.52), 0.86, 0.82, 0.16, "X", bn, MAT_ARMOR_DARK, segs=32, bevel=0.02)
            for by in (-0.38, 0.38):
                pc.add_cyl((sx * 4.28, dy_d + by, 22.52), 0.18, 0.18, 0.14, "X", bn, MAT_CAVITY, segs=24, bevel=0.012)

    # Inner Hip Bearing Sockets & Stepped Axle Collars (weighted to atat_body)
    for hy in (-4.557, 14.143):
        pc.add_cyl((0.0, hy, HIP_Z), 2.38, 2.38, 8.10, "X", bn, MAT_ARMOR_DARK, segs=36, bevel=0.05)
        for sx in (-1.0, 1.0):
            pc.add_ring((sx * 3.84, hy, HIP_Z), 2.60, 2.16, 0.62, "X", bn, MAT_ARMOR_DARK, segs=36, bevel=0.035)
            pc.add_ring((sx * 4.02, hy, HIP_Z), 2.20, 2.02, 0.28, "X", bn, MAT_MECH, segs=32, bevel=0.02)


# ---------------------------------------------------------------------------
# 4. Module B: Iconic Deep-Beveled Weathered Burnt-Orange Cargo Pod & Cradle
# ---------------------------------------------------------------------------

def _add_rounded_cutout_panel(pc: PartCollector, sx, y0, y1, z0, z1, x_bot, x_top, bone_name, mat_face, mat_hole, holes, uv_params, depth=0.42):
    """Build sloped outer panel with REAL 3D extruded-inward beveled rounded-capsule / circular / rect openings!
    holes: list of (u0, u1, v0, v1, shape) where shape in ('rect', 'circle', 'capsule')."""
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
                # Clean beveled rectangular pocket (handles any grid splits on perimeter!)
                cu, cv = 0.5 * (u0 + u1), 0.5 * (v0 + v1)
                du_c = (u1 - u0) * 0.44
                dv_c = (v1 - v0) * 0.44
                b_pts = [
                    _pt(cu - du_c, cv - dv_c, 0.055),
                    _pt(cu + du_c, cv - dv_c, 0.055),
                    _pt(cu + du_c, cv + dv_c, 0.055),
                    _pt(cu - du_c, cv + dv_c, 0.055),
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
                # TRUE smooth 20-segment strictly-convex stadium capsule OR true circle with beveled rim!
                # Immune to grid slicing by neighboring holes & 100% zero T-junctions!
                uc, vc = 0.5 * (u0 + u1), 0.5 * (v0 + v1)
                hy_m = 0.5 * (u1 - u0) * ylen
                hz_m = 0.5 * (v1 - v0) * zlen
                rad_m = min(hy_m, hz_m) * 0.74
                straight_half_z = max(0.0, hz_m * 0.86 - rad_m) if shape == "capsule" else 0.0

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

                n_seg = len(pts_2d)  # 20
                inner_uv = [(uc + py / ylen, vc + pz / zlen) for py, pz in pts_2d]
                bevel_uv = [(uc + py / ylen, vc + pz / zlen) for py, pz in pts_2d_b]

                iverts = [bm_face.verts.new(_pt(pu, pv, 0.0)) for pu, pv in inner_uv]
                bverts = [bm_face.verts.new(_pt(pu, pv, 0.055)) for pu, pv in bevel_uv]

                # Watertight strictly-convex corner fans + segmented outer edge bridges (ZERO T-junctions!)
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

                # Smooth 20-segment beveled orange chamfer lip around aperture
                for k in range(n_seg):
                    kn = (k + 1) % n_seg
                    _emit_face(bm_face, (iverts[k], iverts[kn], bverts[kn], bverts[k]))

                # Deep recessed 20-segment dark cavity sleeve + back wall
                hf_v = [bm_hole.verts.new(_pt(pu, pv, 0.052)) for pu, pv in bevel_uv]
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

    # Boldly overhanging Rogue One weathered burnt-orange cargo container (ref_crop_cargo.png 1:1!)
    # Top edge Z = 33.16 sits cleanly 0.32m BELOW overhanging roof lip Z = 33.48 -> deep black shadow gap!
    y0, y1 = -2.98, 10.52
    z0, z1 = 26.14, 33.16
    ymid = 0.5 * (y0 + y1)
    ylen = y1 - y0   # 13.50
    zlen = z1 - z0   # 7.02 -> sleek wide horizontal proportion 1.92
    x_bot = 5.72     # boldly protruding proud of hull flank (5.48) with wide beveled perimeter!
    x_top = 4.62
    slope_ang = math.atan2(x_bot - x_top, zlen)

    def _x_at_z(z_val, offset=0.0):
        t = (z_val - z0) / zlen
        return x_bot * (1.0 - t) + x_top * t + offset

    uv_cargo = {"y0": y0, "y1": y1, "z0": z0, "z1": z1}

    # Exact 5 CNC-machined openings cut cleanly into the cargo face:
    # 2 smooth rounded-end vertical capsule slots + 3 crisp true-circular bolt sockets!
    cargo_holes = [
        (0.282, 0.328, 0.625, 0.845, "capsule"),  # front upper vertical capsule slot
        (0.672, 0.718, 0.625, 0.845, "capsule"),  # rear upper vertical capsule slot
        (0.480, 0.520, 0.728, 0.798, "circle"),   # center upper circular bolt bore
        (0.345, 0.385, 0.284, 0.354, "circle"),   # front lower circular bolt bore
        (0.615, 0.655, 0.284, 0.354, "circle"),   # rear lower circular bolt bore
    ]

    for sx in (-1.0, 1.0):
        # 1. Heavy Deeply-Beveled Overhanging Burnt-Orange Cargo Container Body (inset 0.50 behind face)
        pts_pod = [
            (sx * 3.78, y0, z0), (sx * (x_bot - 0.50), y0, z0),
            (sx * (x_bot - 0.50), y1, z0), (sx * 3.78, y1, z0),
            (sx * 3.60, y0 + 0.14, z1), (sx * (x_top - 0.50), y0 + 0.14, z1),
            (sx * (x_top - 0.50), y1 - 0.14, z1), (sx * 3.60, y1 - 0.14, z1),
        ]
        if sx < 0:
            pts_pod = [pts_pod[1], pts_pod[0], pts_pod[3], pts_pod[2], pts_pod[5], pts_pod[4], pts_pod[7], pts_pod[6]]
        pc.add_frustum_8(pts_pod, bn, MAT_CARGO, bevel=0.34, bevel_segs=3, uv_mode="cargo_flank", uv_params=uv_cargo)

        # Outer flat sloped face plate with REAL smooth 24-seg beveled capsule slots & circular bores!
        _add_rounded_cutout_panel(
            pc, sx, y0 + 0.36, y1 - 0.36, z0 + 0.34, z1 - 0.30,
            x_bot, x_top, bn, MAT_CARGO, MAT_CAVITY, cargo_holes, uv_cargo, depth=0.44
        )

        # Thick Chamfered Perimeter Frame bridging outer face smoothly to overhanging container bulk!
        # Top heavy rounded lip (catches warm sunlight right below the black roof overhang shadow gap!)
        pc.add_box((sx * (x_top - 0.26), ymid, z1 - 0.16), (0.64, ylen - 0.26, 0.36), bn, MAT_CARGO, bevel=0.11, bevel_segs=2,
                   rot_euler=(0.0, -sx * slope_ang, 0.0), uv_mode="cargo_flank", uv_params=uv_cargo)
        # Bottom heavy chamfered frame rail
        pc.add_box((sx * (x_bot - 0.26), ymid, z0 + 0.18), (0.64, ylen - 0.26, 0.38), bn, MAT_CARGO, bevel=0.11, bevel_segs=2,
                   rot_euler=(0.0, -sx * slope_ang, 0.0), uv_mode="cargo_flank", uv_params=uv_cargo)
        # Front & Rear deep chamfered end-frame shoulders (signature chunky shadow edges in ref_crop_cargo!)
        for fy in (y0 + 0.20, y1 - 0.20):
            pc.add_box((sx * (0.5 * (x_bot + x_top) - 0.26), fy, 0.5 * (z0 + z1)), (0.64, 0.44, zlen - 0.14), bn, MAT_CARGO, bevel=0.12, bevel_segs=2,
                       rot_euler=(0.0, -sx * slope_ang, 0.0), uv_mode="cargo_flank", uv_params=uv_cargo)

        # 2. Stepped Lower Locking Channel, Dark Shadow Divider & Twin 3-Ribbed Corner Clamps
        pts_rail = [
            (sx * 3.85, y0 + 0.08, z0 - 0.38), (sx * (x_bot + 0.06), y0 + 0.08, z0 - 0.38),
            (sx * (x_bot + 0.06), y1 - 0.08, z0 - 0.38), (sx * 3.85, y1 - 0.08, z0 - 0.38),
            (sx * 3.85, y0 + 0.04, z0 + 0.28), (sx * (x_bot - 0.02), y0 + 0.04, z0 + 0.28),
            (sx * (x_bot - 0.02), y1 - 0.04, z0 + 0.28), (sx * 3.85, y1 - 0.04, z0 + 0.28),
        ]
        if sx < 0:
            pts_rail = [pts_rail[1], pts_rail[0], pts_rail[3], pts_rail[2], pts_rail[5], pts_rail[4], pts_rail[7], pts_rail[6]]
        pc.add_frustum_8(pts_rail, bn, MAT_CARGO, bevel=0.06, bevel_segs=2, uv_mode="cargo_flank", uv_params=uv_cargo)

        # Crisp dark shadow slot separating bottom of cargo container from lower cradle apron!
        pc.add_box((sx * (x_bot - 0.28), ymid, z0 - 0.45), (0.52, ylen - 0.24, 0.14), bn, MAT_CAVITY, bevel=0.01)

        # Twin 3-ribbed corner clamp blocks at front & rear bottom corners (ref_crop_cargo.png!)
        for lug_y in (y0 + 1.12, y1 - 1.12):
            pc.add_box((sx * (x_bot + 0.06), lug_y, z0 + 0.12), (0.36, 1.16, 0.68), bn, MAT_CARGO,
                       bevel=0.05, bevel_segs=2, uv_mode="cargo_flank", uv_params=uv_cargo)
            for ri in (-1, 0, 1):
                pc.add_box((sx * (x_bot + 0.20), lug_y + ri * 0.29, z0 + 0.12), (0.12, 0.11, 0.58), bn, MAT_CAVITY, bevel=0.01)

        # 3. Bold 3D Sculpted Stamped Horizontal Louver Ribs (7 crisp molded louvers front & rear!)
        for col_y in (y0 + 1.62, y1 - 1.62):
            for li in range(7):
                zf = z0 + 1.24 + li * 0.56
                xf = _x_at_z(zf, 0.04)
                # Raised thick chamfered stamped metal louver hood catching top specular highlights!
                pc.add_box((sx * xf, col_y, zf), (0.16, 1.66, 0.24), bn, MAT_CARGO, bevel=0.055, bevel_segs=1,
                           rot_euler=(0.0, -sx * slope_ang, 0.0), uv_mode="cargo_flank", uv_params=uv_cargo)
                # Crisp dark recessed air-intake slot immediately beneath each stamped louver rib
                pc.add_box((sx * (xf - 0.03), col_y, zf - 0.13), (0.12, 1.54, 0.085), bn, MAT_CAVITY, bevel=0.01,
                           rot_euler=(0.0, -sx * slope_ang, 0.0))

        # 4. Matching Beveled Weathered Burnt-Orange Lower Cargo Bay Cradle Apron (Z = 22.78 .. 25.64)
        cy0, cy1 = y0 + 0.04, y1 - 0.04
        cz_top, cz_mid, cz_bot = 25.64, 24.84, 22.78
        uv_cradle = {"y0": cy0, "y1": cy1, "z0": cz_bot, "z1": cz_top}

        pts_cr_top = [
            (sx * 3.68, cy0, cz_mid), (sx * 5.38, cy0, cz_mid),
            (sx * 5.38, cy1, cz_mid), (sx * 3.68, cy1, cz_mid),
            (sx * 3.68, cy0, cz_top), (sx * 5.58, cy0, cz_top),
            (sx * 5.58, cy1, cz_top), (sx * 3.68, cy1, cz_top),
        ]
        if sx < 0:
            pts_cr_top = [pts_cr_top[1], pts_cr_top[0], pts_cr_top[3], pts_cr_top[2], pts_cr_top[5], pts_cr_top[4], pts_cr_top[7], pts_cr_top[6]]
        pc.add_frustum_8(pts_cr_top, bn, MAT_CRADLE, bevel=0.06, bevel_segs=2, uv_mode="cargo_flank", uv_params=uv_cradle)

        # Lower cradle backing core (inset cleanly behind perforated outer face)
        pts_cr_bot = [
            (sx * 3.58, cy0 + 2.52, cz_bot), (sx * 4.42, cy0 + 2.52, cz_bot),
            (sx * 4.42, cy1 - 2.52, cz_bot), (sx * 3.58, cy1 - 2.52, cz_bot),
            (sx * 3.62, cy0 + 0.82, cz_mid + 0.05), (sx * 4.92, cy0 + 0.82, cz_mid + 0.05),
            (sx * 4.92, cy1 - 0.82, cz_mid + 0.05), (sx * 3.62, cy1 - 0.82, cz_mid + 0.05),
        ]
        if sx < 0:
            pts_cr_bot = [pts_cr_bot[1], pts_cr_bot[0], pts_cr_bot[3], pts_cr_bot[2], pts_cr_bot[5], pts_cr_bot[4], pts_cr_bot[7], pts_cr_bot[6]]
        pc.add_frustum_8(pts_cr_bot, bn, MAT_CRADLE, bevel=0.06, uv_mode="cargo_flank", uv_params=uv_cradle)

        # Perforated outer lower cradle face with 3 deep crisp beveled dark recessed slots!
        cradle_holes = [
            (0.305, 0.378, 0.20, 0.82, "rect"),
            (0.463, 0.537, 0.20, 0.82, "rect"),
            (0.622, 0.695, 0.20, 0.82, "rect"),
        ]
        _add_rounded_cutout_panel(
            pc, sx, cy0 + 2.52, cy1 - 2.52, cz_bot + 0.06, cz_mid - 0.02,
            4.86, 5.34, bn, MAT_CRADLE, MAT_CAVITY, cradle_holes, uv_cradle, depth=0.40
        )

        # Angled left/right cradle wing cheeks bridging cleanly to chamfered corners
        for wing_s, wy0, wy1 in ((-1.0, cy0 + 0.86, cy0 + 2.56), (1.0, cy1 - 2.56, cy1 - 0.86)):
            pts_w = [
                (sx * 4.40, cy0 + 2.52 if wing_s < 0 else cy1 - 2.52, cz_bot + 0.04),
                (sx * 4.86, cy0 + 2.52 if wing_s < 0 else cy1 - 2.52, cz_bot + 0.04),
                (sx * 4.86, cy0 + 2.62 if wing_s < 0 else cy1 - 2.42, cz_bot + 0.04),
                (sx * 4.40, cy0 + 2.62 if wing_s < 0 else cy1 - 2.42, cz_bot + 0.04),
                (sx * 4.90, wy0, cz_mid),
                (sx * 5.34, wy0, cz_mid),
                (sx * 5.34, wy1, cz_mid),
                (sx * 4.90, wy1, cz_mid),
            ]
            if sx < 0:
                pts_w = [pts_w[1], pts_w[0], pts_w[3], pts_w[2], pts_w[5], pts_w[4], pts_w[7], pts_w[6]]
            pc.add_frustum_8(pts_w, bn, MAT_CRADLE, bevel=0.04, uv_mode="cargo_flank", uv_params=uv_cradle)

        # Sculpted horizontal stepped relief ribs flanking the 3 recessed slots
        cr_ang = math.atan2(5.32 - 4.84, cz_mid - cz_bot)
        for ri in range(3):
            rz = 23.48 + ri * 0.46
            t_r = (rz - cz_bot) / (cz_mid - cz_bot)
            rx = 4.84 + t_r * (5.32 - 4.84) + 0.05
            for side_y in (ymid - 3.55, ymid + 3.55):
                pc.add_box((sx * rx, side_y, rz), (0.14, 1.92 - (2 - ri) * 0.25, 0.16), bn, MAT_CRADLE, bevel=0.03,
                           rot_euler=(0.0, sx * cr_ang, 0.0), uv_mode="cargo_flank", uv_params=uv_cradle)


# ---------------------------------------------------------------------------
# 5. Module C: Predatory Sleek Rogue One AT-ACT Head, Razor Visor & Cheek Guns
# ---------------------------------------------------------------------------

def build_head_and_cheek_guns(pc: PartCollector):
    bn = "atat_neckHead"

    # --- C1. Tight Articulated Ribbed Flexible Neck Bellows ---
    pc.add_cyl((0.0, -9.80, 28.55), 1.62, 1.65, 3.30, "Y", bn, MAT_MECH, segs=32, bevel=0.03)
    for ri in range(6):
        ry = -8.62 - ri * 0.42
        rad_r = 1.98 - (ri % 2) * 0.10
        pc.add_cyl((0.0, ry, 28.55), rad_r, rad_r, 0.22, "Y", bn, MAT_ARMOR_DARK if ri % 2 == 0 else MAT_MECH, segs=32, bevel=0.04)
        if ri < 5:
            pc.add_cyl((0.0, ry - 0.21, 28.55), 1.72, 1.72, 0.12, "Y", bn, MAT_CAVITY, segs=28, bevel=0.01)

    # --- C2. Sleek Predatory Tapered Head Armor Shell (ref_crop_head.png 1:1!) ---
    # Lower, leaner vertical silhouette (Z = 26.95..31.12) + swept-back lower rear corner
    pts_h_rear = [
        (-3.26, -15.85, 26.95), ( 3.26, -15.85, 26.95),
        ( 3.42, -10.30, 26.95), (-3.42, -10.30, 26.95),
        (-2.24, -15.85, 31.12), ( 2.24, -15.85, 31.12),
        ( 2.42, -11.45, 31.12), (-2.42, -11.45, 31.12),
    ]
    pc.add_frustum_8(pts_h_rear, bn, MAT_ARMOR, bevel=0.07, bevel_segs=2)

    # Long predatory forward sloping forehead hood tapering sharply down to the visor brow!
    pts_h_front = [
        (-2.36, -19.88, 26.95), ( 2.36, -19.88, 26.95),
        ( 3.26, -15.78, 26.95), (-3.26, -15.78, 26.95),
        (-1.88, -20.14, 29.74), ( 1.88, -20.14, 29.74),
        ( 2.24, -15.78, 31.12), (-2.24, -15.78, 31.12),
    ]
    pc.add_frustum_8(pts_h_front, bn, MAT_ARMOR, bevel=0.065, bevel_segs=2)

    # Angled light-grey lower jaw hull tapering cleanly inward underneath (matches ref_crop_head.png!)
    pts_jaw = [
        (-1.98, -19.22, 25.88), ( 1.98, -19.22, 25.88),
        ( 2.44, -11.00, 26.05), (-2.44, -11.00, 26.05),
        (-2.36, -19.85, 27.00), ( 2.36, -19.85, 27.00),
        ( 3.38, -10.38, 27.00), (-3.38, -10.38, 27.00),
    ]
    pc.add_frustum_8(pts_jaw, bn, MAT_ARMOR, bevel=0.06)

    # Crisp trapezoidal forward-sloping nose glacis plate below visor with 3 dark slits!
    pts_nose = [
        (-2.14, -20.42, 27.68), ( 2.14, -20.42, 27.68),
        ( 2.24, -19.35, 27.68), (-2.24, -19.35, 27.68),
        (-1.86, -19.86, 29.36), ( 1.86, -19.86, 29.36),
        ( 1.98, -19.00, 29.36), (-1.98, -19.00, 29.36),
    ]
    pc.add_frustum_8(pts_nose, bn, MAT_ARMOR, bevel=0.045, bevel_segs=2)
    nose_slope = math.atan2(20.42 - 19.86, 29.36 - 27.68)
    for si in (-1, 0, 1):
        pc.add_box((si * 0.46, -20.16, 28.52), (0.13, 0.16, 0.62), bn, MAT_CAVITY, bevel=0.01,
                   rot_euler=(-nose_slope, 0.0, 0.0))

    # Recessed Dark-Gunmetal Chin Armor Bay framed by Signature Light-Grey Side Flanges! (NO chin cannons!)
    pts_chin = [
        (-1.66, -19.48, 25.88), ( 1.66, -19.48, 25.88),
        ( 1.94, -18.55, 25.88), (-1.94, -18.55, 25.88),
        (-2.06, -20.28, 27.70), ( 2.06, -20.28, 27.70),
        ( 2.20, -19.20, 27.70), (-2.20, -19.20, 27.70),
    ]
    pc.add_frustum_8(pts_chin, bn, MAT_MECH, bevel=0.045)
    # Recessed beveled center chin hatch door with fine seam grooves (ref_crop_head.png!)
    chin_ang = math.atan2(20.28 - 19.48, 27.70 - 25.88)
    pc.add_box((0.0, -19.90, 26.78), (1.58, 0.16, 1.32), bn, MAT_ARMOR_DARK, bevel=0.03, rot_euler=(chin_ang, 0.0, 0.0))
    for sx in (-1.0, 1.0):
        # Signature angled light-grey armored cheek side-flanges framing the recessed dark chin!
        pts_cfl = [
            (sx * 1.64, -19.56, 25.92), (sx * 1.98, -19.35, 25.92),
            (sx * 2.10, -18.60, 25.92), (sx * 1.64, -18.60, 25.92),
            (sx * 1.88, -20.36, 27.68), (sx * 2.18, -20.36, 27.68),
            (sx * 2.34, -19.20, 27.68), (sx * 1.88, -19.20, 27.68),
        ]
        if sx < 0:
            pts_cfl = [pts_cfl[1], pts_cfl[0], pts_cfl[3], pts_cfl[2], pts_cfl[5], pts_cfl[4], pts_cfl[7], pts_cfl[6]]
        pc.add_frustum_8(pts_cfl, bn, MAT_ARMOR, bevel=0.03)
        # Vertical chin panel shadow seam
        pc.add_box((sx * 0.82, -19.94, 26.78), (0.06, 0.12, 1.30), bn, MAT_CAVITY, bevel=0.008, rot_euler=(chin_ang, 0.0, 0.0))

    # Compact tucked-in slatted under-chin radiator vent (shallow & clean, NOT a dangling black box!)
    pc.add_box((0.0, -17.65, 25.72), (1.74, 1.56, 0.34), bn, MAT_ARMOR_DARK, bevel=0.03)
    for vi in range(4):
        pc.add_box((0.0, -18.18 + vi * 0.35, 25.58), (1.42, 0.12, 0.14), bn, MAT_CAVITY, bevel=0.008)

    # --- C3. Razor-Thin Deeply Recessed Glowing Crimson Visor under Overhanging Brow! ---
    # Deep dark recessed cockpit slot
    pc.add_box((0.0, -19.90, 29.52), (3.80, 0.80, 0.34), bn, MAT_CAVITY, bevel=0.012)
    # Razor-thin fiercely glowing ruby-crimson visor lens (clearly visible under brow in 3/4 view!)
    pc.add_box((0.0, -20.22, 29.51), (3.68, 0.28, 0.16), bn, MAT_VISOR, bevel=0.01)
    # Sharp overhanging chamfered armored brow ridge casting clean dark shadow directly above visor
    pts_brow = [
        (-1.94, -20.38, 29.68), ( 1.94, -20.38, 29.68),
        ( 2.04, -19.42, 29.88), (-2.04, -19.42, 29.88),
        (-1.90, -20.18, 29.96), ( 1.90, -20.18, 29.96),
        ( 2.02, -19.25, 30.20), (-2.02, -19.25, 30.20),
    ]
    pc.add_frustum_8(pts_brow, bn, MAT_ARMOR, bevel=0.032, bevel_segs=2)

    # --- C4. Layered Roof Armor Hatch Plates, 3D Sculpted Rear Cheek Louvers & Jaw Gills ---
    hood_ang = math.atan2(31.12 - 29.74, 20.14 - 15.78)
    # Large beveled front sloped roof access hatch
    pc.add_box((0.0, -17.42, 30.68), (2.78, 2.55, 0.16), bn, MAT_ARMOR, bevel=0.035, rot_euler=(hood_ang, 0.0, 0.0))
    # Twin small brow sensor/periscope vents right behind visor ridge (ref_crop_head.png!)
    for sx in (-1.0, 1.0):
        pc.add_box((sx * 0.78, -19.26, 30.14), (0.58, 0.34, 0.14), bn, MAT_ARMOR_DARK, bevel=0.018, rot_euler=(hood_ang, 0.0, 0.0))
        pc.add_box((sx * 0.78, -19.34, 30.16), (0.42, 0.16, 0.08), bn, MAT_CAVITY, bevel=0.008, rot_euler=(hood_ang, 0.0, 0.0))
    # Central & rear stepped roof hatches
    pc.add_box((0.0, -14.65, 31.20), (2.54, 2.15, 0.16), bn, MAT_ARMOR, bevel=0.035)
    pc.add_box((0.0, -14.65, 31.30), (1.24, 1.06, 0.09), bn, MAT_ARMOR_DARK, bevel=0.02)
    for sx in (-1.0, 1.0):
        pc.add_box((sx * 1.32, -12.60, 31.18), (1.22, 1.48, 0.16), bn, MAT_ARMOR, bevel=0.035)

    cheek_slope = math.atan2(3.34 - 2.33, 31.12 - 26.95)
    jaw_ang = math.atan2(2.88 - 2.21, 27.00 - 25.96)
    for sx in (-1.0, 1.0):
        # Raised beveled upper-rear trapezoidal cheek armor pad (ref_crop_head.png!)
        pc.add_box((sx * 2.74, -12.18, 29.78), (0.18, 1.48, 1.56), bn, MAT_ARMOR, bevel=0.035,
                   rot_euler=(0.0, -sx * cheek_slope, 0.0))
        # 6 crisp 3D sculpted horizontal cheek louvers (raised armor slats over dark slots!)
        for li in range(6):
            t_l = (li + 0.5) / 6.2
            lz = 27.26 + li * 0.36
            ly = -11.35 - t_l * 0.82
            x_front_z = 3.26 + (2.24 - 3.26) * ((lz - 26.95) / 4.17)
            x_rear_z = 3.42 + (2.42 - 3.42) * ((lz - 26.95) / 4.17)
            y_rear_z = -10.30 + (-11.45 - (-10.30)) * ((lz - 26.95) / 4.17)
            u_y = max(0.0, min(1.0, (ly - y_rear_z) / (-15.85 - y_rear_z)))
            lx = x_rear_z * (1.0 - u_y) + x_front_z * u_y + 0.04
            pc.add_box((sx * lx, ly, lz + 0.06), (0.11, 0.86, 0.11), bn, MAT_ARMOR, bevel=0.02,
                       rot_euler=(0.0, -sx * cheek_slope, 0.0))
            pc.add_box((sx * (lx - 0.02), ly, lz - 0.05), (0.10, 0.82, 0.085), bn, MAT_CAVITY, bevel=0.008,
                       rot_euler=(0.0, -sx * cheek_slope, 0.0))
        # Lower-rear square access latch with recessed center dimple
        pc.add_box((sx * 3.26, -13.15, 27.62), (0.16, 0.64, 0.60), bn, MAT_ARMOR, bevel=0.025,
                   rot_euler=(0.0, -sx * cheek_slope, 0.0))
        pc.add_box((sx * 3.34, -13.15, 27.62), (0.08, 0.24, 0.24), bn, MAT_CAVITY, bevel=0.008,
                   rot_euler=(0.0, -sx * cheek_slope, 0.0))
        # 4 crisp beveled dark cooling gills along slanted lower jawline
        for ji in range(4):
            pc.add_box((sx * 2.68, -14.75 + ji * 0.66, 26.42), (0.18, 0.19, 0.78), bn, MAT_CAVITY, bevel=0.012,
                       rot_euler=(0.0, sx * jaw_ang, 0.0))
        # Clean flush recessed circular cheek-turret socket collar (sleek shadow ring, NOT thick black donut!)
        pc.add_ring((sx * 2.98, CHEEK_GUN_Y, CHEEK_GUN_Z), 1.44, 1.24, 0.28, "X", bn, MAT_ARMOR_DARK, segs=36, bevel=0.025)
        pc.add_ring((sx * 3.06, CHEEK_GUN_Y, CHEEK_GUN_Z), 1.32, 1.16, 0.22, "X", bn, MAT_CAVITY, segs=32, bevel=0.012)

    # --- C5. Sculpted Circular Cheek Turret Domes & Long Sleek Twin Medium Blasters ---
    for sx, gun_bn in ((-1.0, "atat_side_gun_l"), (1.0, "atat_side_gun_r")):
        gx = sx * CHEEK_GUN_X
        gy = CHEEK_GUN_Y
        gz = CHEEK_GUN_Z

        # Stepped circular armored turret housing + smooth faceted hemisphere dome
        pc.add_cyl((sx * 3.12, gy, gz), 1.28, 1.22, 0.44, "X", gun_bn, MAT_ARMOR, segs=36, bevel=0.04, bevel_segs=2)
        pc.add_dome((sx * 3.28, gy, gz), 1.22, 0.56, "+X" if sx > 0 else "-X", gun_bn, MAT_ARMOR, segs=36, rings=10)
        # Subtle machined steel outer trim collar & front vertical gun-cradle flange
        pc.add_ring((sx * 3.18, gy, gz), 1.29, 1.20, 0.12, "X", gun_bn, MAT_ARMOR_DARK, segs=36, bevel=0.015)
        pc.add_box((gx, gy - 0.96, gz), (0.52, 0.48, 0.88), gun_bn, MAT_ARMOR_DARK, bevel=0.03)

        # Machined gun receiver + crisp tiny recessed ruby targeting sensor LED
        pc.add_cyl((gx, gy - 1.20, gz), 0.28, 0.24, 0.92, "Y", gun_bn, MAT_MECH, segs=24, bevel=0.025)
        pc.add_cyl((gx + sx * 0.14, gy - 1.32, gz - 0.28), 0.10, 0.10, 0.14, "Y", gun_bn, MAT_VISOR, segs=24, bevel=0.012)

        # Long sleek stepped gunmetal light blaster barrel (exact tip at gy - BARREL_TIP_LEN = gy - 7.80!)
        pc.add_cyl((gx, gy - 2.06, gz), 0.21, 0.19, 1.18, "Y", gun_bn, MAT_MECH, segs=24, bevel=0.02)
        for ci in range(3):
            pc.add_cyl((gx, gy - 1.76 - ci * 0.26, gz), 0.245, 0.245, 0.085, "Y", gun_bn, MAT_ARMOR_DARK, segs=24, bevel=0.01)
        pc.add_cyl((gx, gy - 4.78, gz), 0.135, 0.115, 4.44, "Y", gun_bn, MAT_MECH, segs=24, bevel=0.012)
        # Stepped flash suppressor sleeve & open muzzle bore ring (ends at exact gy - 7.800!)
        pc.add_cyl((gx, gy - 7.16, gz), 0.175, 0.162, 0.64, "Y", gun_bn, MAT_ARMOR_DARK, segs=24, bevel=0.018)
        pc.add_ring((gx, gy - 7.63, gz), 0.165, 0.095, 0.34, "Y", gun_bn, MAT_MECH, segs=24, bevel=0.012)

    # Rotate ALL head & cheek gun geometry by -HEAD_REST_PITCH (-0.98 rad) around +X through NECK_PIVOT_W!
    m_rot = (
        Matrix.Translation(NECK_PIVOT_W)
        @ Matrix.Rotation(-HEAD_REST_PITCH, 4, "X")
        @ Matrix.Translation(-NECK_PIVOT_W)
    )
    pc.transform_bone_parts(["atat_neckHead", "atat_side_gun_l", "atat_side_gun_r"], m_rot)


# ---------------------------------------------------------------------------
# 6. Module D: Beefy Sharp-Beveled Legs, Concentric Drums, Yokes & 4-Toed Feet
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

    # --- D1. CONCENTRIC MULTI-RING HIP DRUM + BEEFY SHARPLY-BEVELED THIGH ---
    u_pc = PartCollector()
    # Outer circular hip housing drum (36 segs, crisp concentric rings!)
    u_pc.add_cyl((0.52, 0.0, 0.0), 2.52, 2.52, 1.42, "X", bn_u, MAT_ARMOR, segs=36, bevel=0.05, bevel_segs=2)
    u_pc.add_ring((1.24, 0.0, 0.0), 2.52, 2.02, 0.28, "X", bn_u, MAT_ARMOR, segs=36, bevel=0.035)
    u_pc.add_ring((1.19, 0.0, 0.0), 2.04, 1.88, 0.14, "X", bn_u, MAT_CAVITY, segs=32, bevel=0.015)
    # Recessed inner circular face disc + subtle concentric bolt collar
    u_pc.add_cyl((1.14, 0.0, 0.0), 1.88, 1.88, 0.14, "X", bn_u, MAT_ARMOR, segs=32, bevel=0.02)
    # Bold raised beveled horizontal armor locking bar across hip drum face (ref_crop_cargo.png!)
    u_pc.add_box((1.30, 0.0, 0.0), (0.30, 4.34, 1.28), bn_u, MAT_ARMOR, bevel=0.045, bevel_segs=2)
    u_pc.add_box((1.43, -1.42, 0.0), (0.10, 0.44, 0.24), bn_u, MAT_CAVITY, bevel=0.012)
    u_pc.add_box((1.43, -0.94, 0.0), (0.10, 0.16, 0.24), bn_u, MAT_CAVITY, bevel=0.01)
    u_pc.add_box((1.23, 0.0,  1.26), (0.12, 0.11, 1.14), bn_u, MAT_CAVITY, bevel=0.008)
    u_pc.add_box((1.23, 0.0, -1.26), (0.12, 0.11, 1.14), bn_u, MAT_CAVITY, bevel=0.008)

    # Beefier Sharply-Beveled 2-Section Tapered Thigh Beam with Deep Recessed Track Channel
    zt_top = -1.22
    zt_mid = -thigh_len * 0.40
    zt_bot = -thigh_len + 0.50

    pts_tu = [
        (-0.34, -1.42, zt_mid), ( 1.22, -1.42, zt_mid),
        ( 1.22,  1.42, zt_mid), (-0.34,  1.42, zt_mid),
        (-0.34, -1.62, zt_top), ( 1.22, -1.62, zt_top),
        ( 1.22,  1.62, zt_top), (-0.34,  1.62, zt_top),
    ]
    u_pc.add_frustum_8(pts_tu, bn_u, MAT_ARMOR, bevel=0.06, bevel_segs=2)

    pts_tl = [
        (-0.28, -1.20, zt_bot), ( 1.10, -1.20, zt_bot),
        ( 1.10,  1.20, zt_bot), (-0.28,  1.20, zt_bot),
        (-0.30, -1.34, zt_mid + 0.08), ( 1.14, -1.34, zt_mid + 0.08),
        ( 1.14,  1.34, zt_mid + 0.08), (-0.30,  1.34, zt_mid + 0.08),
    ]
    u_pc.add_frustum_8(pts_tl, bn_u, MAT_ARMOR, bevel=0.06, bevel_segs=2)

    # Outer & inner sculpted recessed vertical hydraulic channels in unified MAT_ARMOR (crisp 3D shadow rails, ref_crop_foot!)
    for side_x, x_pos in ((1.0, 1.16), (-1.0, -0.30)):
        for fy in (-0.94, 0.94):
            u_pc.add_box((x_pos, fy, 0.5 * (zt_top + zt_bot)), (0.18, 0.38, abs(zt_bot - zt_top) - 0.52),
                         bn_u, MAT_ARMOR, bevel=0.032)
        # Stepped mid-thigh armored horizontal collar joint
        u_pc.add_box((x_pos + side_x * 0.03, 0.0, zt_mid), (0.20, 2.86, 0.28), bn_u, MAT_ARMOR, bevel=0.03)
        u_pc.add_box((x_pos - side_x * 0.01, 0.0, zt_mid - 0.14), (0.08, 2.74, 0.07), bn_u, MAT_CAVITY, bevel=0.008)

    # Recessed front & rear machined hydraulic slide tracks + steel piston rods
    for fy in (-1.34, 1.34):
        u_pc.add_box((0.44, fy, 0.5 * (zt_top + zt_bot)), (0.64, 0.22, abs(zt_bot - zt_top) - 0.55), bn_u, MAT_ARMOR_DARK, bevel=0.025)
        u_pc.add_cyl((0.44, fy + (0.08 if fy > 0 else -0.08), 0.5 * (zt_top + zt_bot)),
                     0.15, 0.15, abs(zt_bot - zt_top) - 0.62, "Z", bn_u, MAT_MECH, segs=24, bevel=0.015)

    # Inner knee pivot core drum
    u_pc.add_cyl((0.40, 0.0, -thigh_len), 1.74, 1.74, 1.44, "X", bn_u, MAT_ARMOR_DARK, segs=36, bevel=0.04)

    mat_upper = Matrix.Translation(hip_w) @ Matrix.Rotation(-rest_thigh_a, 4, "X")
    _place_leg_parts(u_pc, bn_u, mat_upper)

    # --- D2. CONCENTRIC KNEE DRUM + BEEFY SHIN + SLEEK ANKLE HOUSING & CLEVIS YOKES ---
    l_pc = PartCollector()

    # Thick Layered Concentric Circular Knee Drum (ref_crop_foot.png!)
    l_pc.add_cyl((0.48, 0.0, 0.0), 1.98, 1.98, 1.56, "X", bn_l, MAT_ARMOR, segs=36, bevel=0.055, bevel_segs=2)
    l_pc.add_ring((1.26, 0.0, 0.0), 1.98, 1.54, 0.26, "X", bn_l, MAT_ARMOR, segs=36, bevel=0.032)
    l_pc.add_ring((1.22, 0.0, 0.0), 1.56, 1.42, 0.12, "X", bn_l, MAT_CAVITY, segs=32, bevel=0.012)
    # Beveled diagonal locking bar + stepped raised central circular hub cap
    l_pc.add_box((1.28, 0.0, 0.0), (0.18, 2.92, 0.56), bn_l, MAT_ARMOR, bevel=0.03, rot_euler=(0.44, 0.0, 0.0))
    l_pc.add_cyl((1.37, 0.0, 0.0), 0.56, 0.50, 0.26, "X", bn_l, MAT_ARMOR, segs=28, bevel=0.04)
    l_pc.add_ring((1.48, 0.0, 0.0), 0.36, 0.28, 0.06, "X", bn_l, MAT_ARMOR_DARK, segs=24, bevel=0.01)
    # Clean smooth circular inner knee armor cap (NO cross-seam UV bug!)
    l_pc.add_cyl((-0.30, 0.0, 0.0), 1.72, 1.72, 0.22, "X", bn_l, MAT_ARMOR, segs=36, bevel=0.035)
    l_pc.add_ring((-0.40, 0.0, 0.0), 1.74, 1.38, 0.16, "X", bn_l, MAT_ARMOR, segs=36, bevel=0.025)
    l_pc.add_ring((-0.37, 0.0, 0.0), 1.38, 1.28, 0.08, "X", bn_l, MAT_CAVITY, segs=32, bevel=0.01)

    # Beefier Flat-Sided Tapered Shin Beam with Sculpted Center Hydraulic Channel
    zs_top = -1.12
    zs_bot = -7.85
    pts_shin = [
        (-0.28, -1.04, zs_bot), ( 1.04, -1.04, zs_bot),
        ( 1.04,  1.04, zs_bot), (-0.28,  1.04, zs_bot),
        (-0.30, -1.26, zs_top), ( 1.10, -1.26, zs_top),
        ( 1.10,  1.26, zs_top), (-0.30,  1.26, zs_top),
    ]
    l_pc.add_frustum_8(pts_shin, bn_l, MAT_ARMOR, bevel=0.055, bevel_segs=2)

    for side_x, x_r in ((1.0, 1.08), (-1.0, -0.28)):
        # Raised beveled side armor rails in unified MAT_ARMOR casting crisp natural shadow recess (ref_crop_foot!)
        for fy in (-0.84, 0.84):
            l_pc.add_box((x_r, fy, 0.5 * (zs_top + zs_bot)), (0.16, 0.34, abs(zs_bot - zs_top) - 0.38),
                         bn_l, MAT_ARMOR, bevel=0.032)

    # Recessed front & rear hydraulic guide rails & steel piston shafts
    for fy in (-1.12, 1.12):
        l_pc.add_box((0.38, fy, 0.5 * (zs_top + zs_bot)), (0.60, 0.22, abs(zs_bot - zs_top) - 0.28), bn_l, MAT_ARMOR_DARK, bevel=0.025)
        l_pc.add_cyl((0.38, fy + (0.08 if fy > 0 else -0.08), 0.5 * (zs_top + zs_bot)),
                     0.14, 0.14, abs(zs_bot - zs_top) - 0.32, "Z", bn_l, MAT_MECH, segs=24, bevel=0.015)

    # Sharp Beveled Trapezoidal Ankle Housing Block + Authentic Twin Durasteel Medallion Discs (ref_crop_foot.png!)
    za_top, za_bot = -7.45, -9.42
    pts_ank = [
        (-0.56, -1.66, za_bot), ( 1.30, -1.66, za_bot),
        ( 1.30,  1.66, za_bot), (-0.56,  1.66, za_bot),
        (-0.46, -1.32, za_top), ( 1.20, -1.32, za_top),
        ( 1.20,  1.32, za_top), (-0.46,  1.32, za_top),
    ]
    l_pc.add_frustum_8(pts_ank, bn_l, MAT_ARMOR, bevel=0.06, bevel_segs=2)

    # Twin Large Chamfered Circular Durasteel Medallion Discs (clean beveled steel, NO googly-eye dots!)
    for by in (-0.78, 0.78):
        l_pc.add_ring((1.30, by, -8.48), 0.72, 0.65, 0.12, "X", bn_l, MAT_CAVITY, segs=32, bevel=0.01)
        l_pc.add_cyl((1.36, by, -8.48), 0.68, 0.60, 0.26, "X", bn_l, MAT_ARMOR, segs=32, bevel=0.05, bevel_segs=2)
        # Subtle crisp radial key-notch near edge of medallion (authentic ref_crop_foot detail!)
        l_pc.add_box((1.48, by + (0.34 if by > 0 else -0.34), -8.48), (0.07, 0.18, 0.09), bn_l, MAT_ARMOR_DARK, bevel=0.01)

    # Inner-Side Conical Hydraulic Damper Boss & Vertical Stabilizer Piston Rod (ref_crop_foot.png middle leg!)
    l_pc.add_cyl((-0.86, 0.0, -8.32), 0.34, 0.22, 0.94, "X", bn_l, MAT_ARMOR, segs=24, bevel=0.03)
    l_pc.add_cyl((-1.26, 0.0, -8.32), 0.24, 0.24, 0.34, "X", bn_l, MAT_ARMOR_DARK, segs=24, bevel=0.02)
    l_pc.add_cyl((-1.26, 0.0, -9.84), 0.16, 0.15, 2.98, "Z", bn_l, MAT_MECH, segs=24, bevel=0.015)

    # Twin Sculpted Arched Front & Rear Clevis Yoke Struts clamping ankle collar!
    l_pc.add_arc_arm((0.38, 0.0, -SHIN_LEN), 2.04, 0.40, 1.08, 128.0, 202.0, bn_l, MAT_ARMOR, segs=16, bevel=0.032)
    l_pc.add_arc_arm((0.38, 0.0, -SHIN_LEN), 2.04, 0.40, 1.08, -22.0,  52.0, bn_l, MAT_ARMOR, segs=16, bevel=0.032)
    l_pc.add_arc_arm((0.38, 0.0, -SHIN_LEN), 2.20, 0.12, 0.38, 134.0, 196.0, bn_l, MAT_ARMOR_DARK, segs=12, bevel=0.012)
    l_pc.add_arc_arm((0.38, 0.0, -SHIN_LEN), 2.20, 0.12, 0.38, -16.0,  46.0, bn_l, MAT_ARMOR_DARK, segs=12, bevel=0.012)
    for py in (-1.94, 1.94):
        l_pc.add_cyl((0.38, py, -SHIN_LEN - 0.56), 0.31, 0.31, 1.28, "X", bn_l, MAT_ARMOR, segs=24, bevel=0.028)
        l_pc.add_cyl((0.38, py, -SHIN_LEN - 0.56), 0.16, 0.16, 1.38, "X", bn_l, MAT_MECH, segs=24, bevel=0.015)

    # Clean Armored Lower Ankle Neck Collar Sleeve (eliminates ugly dark gap under ankle block!)
    l_pc.add_cyl((0.38, 0.0, -9.62), 1.18, 1.12, 0.96, "Z", bn_l, MAT_ARMOR_DARK, segs=32, bevel=0.035)

    _place_leg_parts(l_pc, bn_l, Matrix.Translation(knee_w))

    # --- D3. WIDE MULTI-TIERED CIRCULAR FOOT DRUM & 4 LOW-SLUNG BEVELED STABILIZER TOES ---
    f_pc = PartCollector()
    z_gnd = -ANKLE_Z  # exact world Z = 0.000!
    fx = 0.38

    # Smooth 36-segment multi-stepped cylindrical ankle turret & tidal-weathered foot bell!
    f_pc.add_cyl((fx, 0.0, z_gnd + 2.76), 1.66, 1.52, 1.42, "Z", bn_f, MAT_ARMOR, segs=36, bevel=0.065, bevel_segs=2)
    f_pc.add_cyl((fx, 0.0, z_gnd + 2.12), 1.94, 1.94, 0.34, "Z", bn_f, MAT_CAVITY, segs=36, bevel=0.025)
    f_pc.add_cyl((fx, 0.0, z_gnd + 1.84), 2.74, 2.02, 0.78, "Z", bn_f, MAT_FOOT, segs=36, bevel=0.07, bevel_segs=2)
    f_pc.add_cyl((fx, 0.0, z_gnd + 0.88), 2.90, 2.74, 1.34, "Z", bn_f, MAT_FOOT, segs=36, bevel=0.055, bevel_segs=2)
    f_pc.add_cyl((fx, 0.0, z_gnd + 0.14), 2.80, 2.86, 0.28, "Z", bn_f, MAT_ARMOR_DARK, segs=36, bevel=0.025)

    # 4 Wide Low-Slung Beveled Trapezoidal Stabilizer Toes + Twin-Slotted Toe Hinge Housings (ref_crop_foot.png!)
    for ang_deg in (0.0, 90.0, 180.0, 270.0):
        rad_a = math.radians(ang_deg)
        ca, sa = math.cos(rad_a), math.sin(rad_a)
        rot_z = Matrix.Rotation(rad_a, 4, "Z")

        bm_toe = bmesh.new()
        pts_toe = [
            (2.50, -0.62, z_gnd + 0.00), (4.06, -0.44, z_gnd + 0.00),
            (4.06,  0.44, z_gnd + 0.00), (2.50,  0.62, z_gnd + 0.00),
            (2.50, -0.54, z_gnd + 0.58), (4.00, -0.38, z_gnd + 0.14),
            (4.00,  0.38, z_gnd + 0.14), (2.50,  0.54, z_gnd + 0.58),
        ]
        vs = [bm_toe.verts.new(Vector(p)) for p in pts_toe]
        for fi in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            bm_toe.faces.new([vs[i] for i in fi])
        bmesh.ops.recalc_face_normals(bm_toe, faces=bm_toe.faces)
        bmesh.ops.bevel(bm_toe, geom=list(bm_toe.edges), offset=0.04, segments=2, affect="EDGES", clamp_overlap=True)
        bmesh.ops.transform(bm_toe, matrix=Matrix.Translation((fx, 0.0, 0.0)) @ rot_z, verts=bm_toe.verts)
        f_pc.add_bm(bm_toe, bn_f, MAT_FOOT)

        # Raised twin-slotted toe hinge bracket on circular drum wall
        hx_loc = fx + ca * 2.82
        hy_loc = sa * 2.82
        f_pc.add_box((hx_loc, hy_loc, z_gnd + 0.88), (0.28, 0.74, 1.04), bn_f, MAT_FOOT, bevel=0.03,
                     rot_euler=(0.0, 0.0, rad_a))
        for sy_off in (-0.18, 0.18):
            sl_x = fx + ca * 2.95 - sa * sy_off
            sl_y = sa * 2.95 + ca * sy_off
            f_pc.add_box((sl_x, sl_y, z_gnd + 0.88), (0.10, 0.095, 0.84), bn_f, MAT_CAVITY, bevel=0.008,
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
        # Offset circular cap center to (0.24, 0.21) -- cleanly inside an armor plate, NEVER on a seam!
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
            else:  # cyl_y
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

    print("[AT-ACT v4] Generating 2K Rogue One weathered durasteel & burnt-orange cargo PBR maps...")
    arm_alb, arm_d_alb, foot_alb, arm_nrm, arm_orm = _build_armor_textures(2048)
    crg_alb, crd_alb, crg_nrm, crg_orm = _build_cargo_textures(2048)
    mch_alb, mch_nrm, mch_orm = _build_mech_textures(1024)

    mats = [
        _make_pbr_material("ATACT_Hull_Armor", arm_alb, arm_nrm, arm_orm, normal_str=0.82),
        _make_pbr_material("ATACT_Cargo_Ochre", crg_alb, crg_nrm, crg_orm, normal_str=0.85),
        _make_pbr_material("ATACT_Cargo_Cradle", crd_alb, crg_nrm, crg_orm, normal_str=0.85),
        _make_pbr_material("ATACT_Dark_Mechanical", mch_alb, mch_nrm, mch_orm, normal_str=0.75),
        _make_visor_material(),
        _make_pbr_material("ATACT_Armor_Accent", arm_d_alb, arm_nrm, arm_orm, normal_str=0.80),
        _make_deep_cavity_material(),
        _make_pbr_material("ATACT_Foot_Weathered", foot_alb, arm_nrm, arm_orm, normal_str=0.85),
    ]

    print("[AT-ACT v4] Sculpting Rogue One film-reference AAA hard-surface geometry...")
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

    # Exact Godot side-gun local muzzle tip audit
    godot_tip_y = BARREL_TIP_LEN * math.sin(HEAD_REST_PITCH)
    godot_tip_z = BARREL_TIP_LEN * math.cos(HEAD_REST_PITCH)
    print(f"[AT-ACT v4] Exact Godot cheek gun bone-local tip: (0.0, {godot_tip_y:.4f}, {godot_tip_z:.4f})")

    tri_count = len(mesh_data.polygons)
    print(f"[AT-ACT v4] Mesh Audit: verts={len(mesh_data.vertices)}, tris={tri_count}, unweighted={unweighted}")
    print(f"[AT-ACT v4] World Z bounds: min={z_min_w:.4f}, max={z_max_w:.4f}")
    print(f"[AT-ACT v4] Bone weights: {vg_counts}")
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
    print(f"[AT-ACT v4] EXPORTED {OUT_GLB} ({kb:.1f} KB, {tri_count} tris)")
    return tri_count, kb, vg_counts


# ---------------------------------------------------------------------------
# 8. Studio Reference Comparison Renders (1-to-1 Match to uploaded_media_1798291119902.jpg!)
# ---------------------------------------------------------------------------

def render_studio_verification():
    os.makedirs(SCRATCH_DIR, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=OUT_GLB)

    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")

    # Pose head horizontal (+0.98 rad around bone X, subtle -2 deg turn matching ref!)
    pb_head = arm.pose.bones["atat_neckHead"]
    pb_head.rotation_mode = "YXZ"
    pb_head.rotation_euler = Euler((HEAD_REST_PITCH, math.radians(-2.0), 0.0), "YXZ")

    # Exact mid-stride stance of uploaded_media_1798291119902.jpg!
    target_z_offs = {"fl": 3.8, "fr": -1.2, "rl": -0.6, "rr": 1.6}
    for spec in LEG_SPECS:
        k = spec["key"]
        kdz = spec["kdz"]
        l1 = math.hypot(THIGH_DZ, kdz)
        l2 = SHIN_LEN
        rest_ta = math.atan2(kdz, THIGH_DZ)
        dz = target_z_offs[k]
        dy_down = 19.35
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
    pb_body.location = Vector((0.0, -0.65, 0.0))
    bpy.ops.object.mode_set(mode="OBJECT")

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"

    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.11, 0.112, 0.116, 1.0)
    bg.inputs[1].default_value = 0.80

    def _add_sun(name, rot_deg, energy, color=(1.0, 0.99, 0.97), angle_deg=16.0):
        ld = bpy.data.lights.new(name, "SUN")
        ld.energy = energy
        ld.color = color
        ld.angle = math.radians(angle_deg)
        lo = bpy.data.objects.new(name, ld)
        lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        scene.collection.objects.link(lo)

    _add_sun("KeySun",  (40.0,  16.0,  58.0), 3.9, (1.00, 0.98, 0.95), angle_deg=16.0)
    _add_sun("FillSun", (66.0, -12.0, 125.0), 1.4, (0.90, 0.94, 1.00), angle_deg=34.0)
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
        print(f"[AT-ACT v4] Rendered {out_p}")

    # 1. Exact Full-Body 3/4 Hero Reference Camera matching uploaded_media_1798291119902.jpg!
    _shoot("atact_studio_34_hero.png", (54.0, -45.0, 23.6), (0.0, 0.6, 17.5), lens=42.0, rx=1440, ry=1080)
    # 2. Tight Close-Up: Predatory Head + Razor Visor + Recessed Axle Bay + Burnt-Orange Cargo Pod
    _shoot("atact_studio_head_cargo.png", (30.0, -30.5, 29.0), (0.0, -5.2, 28.2), lens=48.0, rx=1280, ry=900)
    # 3. Tight Close-Up: Concentric Knee Drums, Shins, Medallions, Clevis Yokes & 4-Toed Feet
    _shoot("atact_studio_foot_ankle.png", (26.0, -16.0, 9.0), (0.6, 3.8, 6.2), lens=46.0, rx=1280, ry=900)


def main():
    build_rigged_atact()
    render_studio_verification()
    print("ATACT_FILM_REF_AAA_V4_DONE")


if __name__ == "__main__":
    main()
