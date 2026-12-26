import bpy
import bmesh
import math
import os
import shutil
import numpy as np
from mathutils import Vector, Matrix, Euler

# Omega Squadrons - Film-Reference Rogue One AT-ACT AAA Sculptor & Rigger (v3)
# Strictly 7-bit ASCII. Built for Blender 5.3 -> Packed GLB for Godot 4.8.
# 100% drop-in replacement for assets/fotg/atact.glb matching scarif_walker.gd
# exact 16-bone skeleton names, rest positions, Identity Godot axes, and full
# per-segment vertex weights (zero runtime skinning repair needed).

OUT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\atact.glb"
SCRATCH_DIR = r"C:\Users\roese\.t3\userdata\providers\antigravity\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch\atact_film_ref"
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

# Cheek gun pivot in horizontal posed head space (compact Rogue One head tucked cleanly onto shoulder)
CHEEK_GUN_X = 3.45
CHEEK_GUN_Y = -15.85
CHEEK_GUN_Z = 28.55


# ---------------------------------------------------------------------------
# 1. Procedural 2K PBR Texture Generators (Numpy -> Disk PNG -> Packed Image)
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


def _height_to_normal(height, strength=2.2):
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
    # Authentic Rogue One weathered warm Imperial light-grey durasteel (#A3A09B base)
    # Soft organic cloudy tropical weathering patina (NO heavy dark tile grids!)
    n_macro = _fbm_2d(res, seed=101, octaves=(4, 8, 16, 32), weights=(0.36, 0.30, 0.20, 0.14))
    n_mid = _fbm_2d(res, seed=155, octaves=(12, 24, 48, 96), weights=(0.34, 0.30, 0.22, 0.14))
    n_micro = _fbm_2d(res, seed=202, octaves=(96, 192), weights=(0.60, 0.40))
    n_streaks = _streak_noise(res, seed=303, x_freq=64, y_freq=6) * 0.60 + \
                _streak_noise(res, seed=304, x_freq=140, y_freq=10) * 0.40

    u = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)
    U, V = np.meshgrid(u, v)

    # Very subtle, fine hairline armor panel seams (not bold black grids!)
    seam_h = np.zeros((res, res), dtype=np.float32)
    for pos in (0.0, 0.50):
        dh = np.minimum(np.abs(V - pos), 1.0 - np.abs(V - pos))
        seam_h = np.maximum(seam_h, np.clip(1.0 - dh / 0.0012, 0.0, 1.0))
    for pos in (0.0, 0.50):
        dv = np.minimum(np.abs(U - pos), 1.0 - np.abs(U - pos))
        seam_h = np.maximum(seam_h, np.clip(1.0 - dv / 0.0012, 0.0, 1.0))

    # Subtle weathered cloud blotches + delicate salt-rain streaks
    mottle = (n_macro - 0.5) * 0.17 + (n_mid - 0.5) * 0.11 + (n_micro - 0.5) * 0.045
    drips = np.clip((n_streaks - 0.46) * 1.5, 0.0, 1.0) * 0.09
    grime = np.clip(seam_h * 0.18 + drips, 0.0, 0.35)

    # Warm Imperial weathered light-grey sRGB (~0.665, 0.654, 0.635 = #AAA7A2)
    r = 0.668 + mottle - grime * 0.34
    g = 0.658 + mottle - grime * 0.36
    b = 0.640 + mottle - grime * 0.39
    albedo = np.stack([r, g, b], axis=-1)

    # Darker weathered grey accent variant (sharing same Normal & ORM!)
    albedo_dark = np.stack([r * 0.78, g * 0.77, b * 0.76], axis=-1)

    height = n_micro * 0.16 + n_mid * 0.10 - seam_h * 0.38
    normal = _height_to_normal(height, strength=2.2)

    ao = np.clip(1.0 - seam_h * 0.22 - drips * 0.16 - np.clip(0.5 - n_macro, 0.0, 0.5) * 0.25, 0.58, 1.0)
    rough = np.clip(0.70 + (n_macro - 0.5) * 0.16 + (n_mid - 0.5) * 0.10 + drips * 0.12, 0.58, 0.88)
    metal = np.clip(0.16 - drips * 0.06 + (n_micro - 0.5) * 0.06, 0.05, 0.26)
    orm = np.stack([ao, rough, metal], axis=-1)

    # Downsample dark accent albedo to 1024 for lean GLB size
    albedo_dark_1k = albedo_dark[::2, ::2, :]

    return (
        _save_and_load_image("ATACT_Armor_Albedo", albedo, "sRGB"),
        _save_and_load_image("ATACT_Armor_Dark_Albedo", albedo_dark_1k, "sRGB"),
        _save_and_load_image("ATACT_Armor_Normal", normal, "Non-Color"),
        _save_and_load_image("ATACT_Armor_ORM", orm, "Non-Color"),
    )


def _build_cargo_textures(res=2048):
    # EXACT Rogue One weathered pale sand-ochre / sun-bleached desert tan (ref_crop_cargo.png!)
    # Warm creamy dusty sand-tan (#E7C6A7 highlight, #D5B293 mid, #8A6F5A soft dusty grime)
    # ZERO harsh vertical woodgrain stripes -- authentic chalky mottled weathered painted steel!
    u = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)
    U, V = np.meshgrid(u, v)

    n_macro = _fbm_2d(res, seed=501, octaves=(4, 8, 16, 32), weights=(0.38, 0.30, 0.20, 0.12))
    n_mid = _fbm_2d(res, seed=502, octaves=(16, 32, 64, 128), weights=(0.34, 0.30, 0.22, 0.14))
    n_fine = _fbm_2d(res, seed=509, octaves=(96, 192), weights=(0.60, 0.40))
    n_streaks = _streak_noise(res, seed=503, x_freq=52, y_freq=5) * 0.60 + \
                _streak_noise(res, seed=504, x_freq=110, y_freq=8) * 0.40

    # Broad sun-bleached pale sandy highlight across center-right & mid-face (matching ref_crop_cargo!)
    center_bleach = np.exp(-(((U - 0.56) / 0.40) ** 2 + ((V - 0.54) / 0.44) ** 2))
    mottle = (n_macro - 0.5) * 0.14 + (n_mid - 0.5) * 0.09 + (n_fine - 0.5) * 0.035

    # Warm weathered sand-ochre sRGB tuned for BOTH Blender studio AgX and bright Scarif Vulkan ACES!
    base_r = 0.845 + 0.070 * center_bleach + mottle
    base_g = 0.728 + 0.075 * center_bleach + mottle * 0.94
    base_b = 0.618 + 0.075 * center_bleach + mottle * 0.88

    # Subtle weathered edge grime along top overhang, bottom rail & side chamfers
    top_grime = np.exp(-((1.0 - V) / 0.075)) * (0.45 + 0.65 * n_mid)
    bot_grime = np.exp(-(V / 0.10)) * (0.42 + 0.68 * n_macro)
    side_grime = (np.exp(-(U / 0.055)) + np.exp(-((1.0 - U) / 0.055))) * (0.30 + 0.55 * n_mid)

    # Soft realistic vertical dusty-rust drip smudges ONLY directly below the 2 capsule slots & 3 holes!
    slot_drips = np.zeros((res, res), dtype=np.float32)
    slot_ao = np.zeros((res, res), dtype=np.float32)
    drip_sources = [
        (0.305, 0.65, 0.025, 0.38, 0.48),
        (0.695, 0.65, 0.025, 0.38, 0.44),
        (0.500, 0.76, 0.018, 0.30, 0.38),
        (0.365, 0.32, 0.016, 0.22, 0.30),
        (0.635, 0.32, 0.016, 0.22, 0.30),
    ]
    for su, sv, width_u, drop_v, inten in drip_sources:
        below = np.clip(sv - V, 0.0, 1.0)
        in_below = (V <= sv)
        du = np.abs(U - su) / (width_u * (1.0 + below * 1.4))
        streak = in_below * np.exp(-du * du * 2.0) * np.exp(-below / max(0.05, drop_v * 0.55))
        slot_drips = np.maximum(slot_drips, streak * inten * (0.50 + 0.70 * n_streaks))

    for cu in (0.305, 0.695):
        du = np.abs(U - cu) / 0.022
        dv = np.abs(V - 0.735) / 0.098
        slot_ao = np.maximum(slot_ao, np.exp(-(du * du + dv * dv) * 1.8) * 0.48)
    for cu, cv in ((0.500, 0.76), (0.365, 0.32), (0.635, 0.32)):
        dr = np.sqrt(((U - cu) / 0.020) ** 2 + ((V - cv) / 0.032) ** 2)
        slot_ao = np.maximum(slot_ao, np.exp(-dr * dr * 2.0) * 0.48)

    # Organic cloudy salt/dust patches (NO harsh woodgrain stripes!)
    dust_cloud = np.clip((n_macro - 0.54) * 2.1, 0.0, 1.0) * (0.45 + 0.55 * n_mid) * 0.22
    total_dirt = np.clip(top_grime * 0.48 + bot_grime * 0.40 + side_grime * 0.26 + slot_drips + dust_cloud + slot_ao * 0.38, 0.0, 0.78)

    # Blend weathered pale sand-tan toward dusty warm umber-grey (#5E4C3E)
    r = base_r * (1.0 - total_dirt * 0.56) + 0.37 * (total_dirt * 0.56)
    g = base_g * (1.0 - total_dirt * 0.60) + 0.30 * (total_dirt * 0.60)
    b = base_b * (1.0 - total_dirt * 0.64) + 0.24 * (total_dirt * 0.64)
    albedo = np.stack([r, g, b], axis=-1)

    # Matching lower cradle weathered-tan albedo (slightly deeper shadow-weathered tone, 1024x1024)
    cradle_drips = np.zeros((res, res), dtype=np.float32)
    for su in (0.38, 0.50, 0.62):
        du = np.abs(U - su) / 0.030
        cradle_drips = np.maximum(cradle_drips, np.exp(-du * du * 1.8) * np.clip(0.82 - V, 0.0, 1.0) * 0.42)
    c_dirt = np.clip(top_grime * 0.45 + bot_grime * 0.35 + cradle_drips + dust_cloud, 0.0, 0.75)
    cr = (base_r * 0.89) * (1.0 - c_dirt * 0.52) + 0.34 * (c_dirt * 0.52)
    cg = (base_g * 0.88) * (1.0 - c_dirt * 0.56) + 0.27 * (c_dirt * 0.56)
    cb = (base_b * 0.86) * (1.0 - c_dirt * 0.60) + 0.21 * (c_dirt * 0.60)
    albedo_cradle_1k = np.stack([cr, cg, cb], axis=-1)[::2, ::2, :]

    height = n_mid * 0.20 + n_fine * 0.14 - total_dirt * 0.10
    normal = _height_to_normal(height, strength=2.0)

    ao = np.clip(1.0 - top_grime * 0.36 - bot_grime * 0.32 - side_grime * 0.20 - slot_ao * 0.50, 0.40, 1.0)
    rough = np.clip(0.68 + (n_macro - 0.5) * 0.15 + total_dirt * 0.18, 0.58, 0.90)
    metal = np.clip(0.12 - total_dirt * 0.06 + (n_mid - 0.5) * 0.05, 0.04, 0.22)
    orm = np.stack([ao, rough, metal], axis=-1)

    return (
        _save_and_load_image("ATACT_Cargo_Albedo", albedo, "sRGB"),
        _save_and_load_image("ATACT_Cradle_Albedo", albedo_cradle_1k, "sRGB"),
        _save_and_load_image("ATACT_Cargo_Normal", normal, "Non-Color"),
        _save_and_load_image("ATACT_Cargo_ORM", orm, "Non-Color"),
    )


def _build_mech_textures(res=1024):
    # Weathered dark Imperial gunmetal grey (#5E6064 -- readable sculpted metallic highlights!)
    n_macro = _fbm_2d(res, seed=701, octaves=(4, 8, 16, 32), weights=(0.40, 0.30, 0.18, 0.12))
    n_micro = _fbm_2d(res, seed=702, octaves=(64, 128), weights=(0.60, 0.40))
    n_brush = _streak_noise(res, seed=703, x_freq=140, y_freq=14)

    v_base = 0.375 + (n_macro - 0.5) * 0.11 + (n_micro - 0.5) * 0.045 + (n_brush - 0.5) * 0.03
    albedo = np.stack([v_base * 0.99, v_base * 1.00, v_base * 1.02], axis=-1)
    normal = _height_to_normal(n_micro * 0.20 + n_brush * 0.10, strength=1.9)

    ao = np.clip(0.88 + (n_macro - 0.5) * 0.20, 0.55, 1.0)
    rough = np.clip(0.60 + (n_macro - 0.5) * 0.14 + (n_micro - 0.5) * 0.08, 0.56, 0.80)
    metal = np.clip(0.40 + (n_micro - 0.5) * 0.08, 0.28, 0.46)
    orm = np.stack([ao, rough, metal], axis=-1)

    return (
        _save_and_load_image("ATACT_Mech_Albedo", albedo, "sRGB"),
        _save_and_load_image("ATACT_Mech_Normal", normal, "Non-Color"),
        _save_and_load_image("ATACT_Mech_ORM", orm, "Non-Color"),
    )


def _make_pbr_material(name, img_albedo, img_normal, img_orm):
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
    nrm_map.inputs["Strength"].default_value = 0.55
    nrm_map.location = (-80, -320)
    nt.links.new(tex_nrm.outputs["Color"], nrm_map.inputs["Color"])
    nt.links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _make_visor_material():
    mat = bpy.data.materials.new("ATACT_Visor_Crimson")
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.32, 0.01, 0.01, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.05
    bsdf.inputs["Roughness"].default_value = 0.14
    bsdf.inputs["Emission Color"].default_value = (1.0, 0.015, 0.008, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 2.6
    return mat


def _make_deep_cavity_material():
    mat = bpy.data.materials.new("ATACT_Deep_Cavity")
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.012, 0.011, 0.010, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.05
    bsdf.inputs["Roughness"].default_value = 0.94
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


class PartCollector:
    def __init__(self):
        self.parts = []

    def add_bm(self, bm, bone_name, mat_idx=MAT_ARMOR, uv_mode="box", uv_params=None, smooth_angle_deg=40.0):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        self.parts.append((bm, bone_name, mat_idx, uv_mode, uv_params or {}, smooth_angle_deg))

    def add_box(self, center, size, bone_name, mat_idx=MAT_ARMOR, bevel=0.04, bevel_segs=1, rot_euler=None, uv_mode="box", uv_params=None):
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        sx, sy, sz = size
        bmesh.ops.transform(bm, matrix=Matrix.Diagonal((sx, sy, sz, 1.0)), verts=bm.verts)
        if bevel > 0.0:
            b = min(bevel, min(sx, sy, sz) * 0.34)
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

    def add_cyl(self, center, r1, r2, depth, axis, bone_name, mat_idx=MAT_ARMOR, segs=32, bevel=0.035, bevel_segs=1, cap=True, rot_euler=None, uv_mode=None):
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
        # Smooth continuous cylindrical UVs around circular drums/bells (zero 45-deg tangent seams!)
        if uv_mode is None:
            uv_mode = f"cyl_{axis.lower()}"
        self.add_bm(bm, bone_name, mat_idx, uv_mode, {"center": Vector(center)}, smooth_angle_deg=42.0)

    def add_ring(self, center, r_outer, r_inner, depth, axis, bone_name, mat_idx=MAT_ARMOR, segs=32, bevel=0.025):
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
        bmesh.ops.transform(bm, matrix=Matrix.Translation(Vector(center)), verts=bm.verts)
        self.add_bm(bm, bone_name, mat_idx, f"cyl_{axis.lower()}", {"center": Vector(center)}, smooth_angle_deg=42.0)

    def add_dome(self, center, radius, depth_scale, axis, bone_name, mat_idx=MAT_ARMOR, segs=32, rings=8):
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
        self.add_bm(bm, bone_name, mat_idx, "box", {}, smooth_angle_deg=48.0)

    def add_arc_arm(self, center, r_mid, thick_r, width_x, a0_deg, a1_deg, bone_name, mat_idx=MAT_ARMOR, segs=12, bevel=0.025):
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
            bmesh.ops.bevel(bm, geom=list(bm.edges), offset=min(bevel, thick_r * 0.22, width_x * 0.22), segments=1, affect="EDGES", clamp_overlap=True)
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
# 3. Module A: Sleek Upper Armored Hull, Front Shoulder Bulkhead, Tail & Underbelly
# ---------------------------------------------------------------------------

def build_upper_hull_and_underbelly(pc: PartCollector):
    bn = "atat_body"

    # Sleek Rogue One AT-ACT vertical profile (legs = 64% of total height, matching reference 1:1!):
    #   Hip drum center Z = 22.99
    #   Upper hull bottom sill Z = 25.55 (|X| = 5.55)
    #   Main sloped flank Z = 25.55 .. 33.70 (|X| = 5.55 -> 4.35, exact same slope as cargo pod!)
    #   Overhanging roof spine Z = 33.70 .. 36.15 (|X| = 4.35 -> 2.95)
    #   Cargo bay spans Y = -3.15 .. +10.75 (wide sleek aspect ratio 13.9 x 7.15 = 1.94!)

    z_sill = 25.55
    z_shld = 33.70
    z_roof = 36.12
    flank_ang = math.atan2(5.55 - 4.35, z_shld - z_sill)  # positive angle: top leans inward (-X on +X side)

    # --- A1. Front Armored Shoulder Module (Y = -9.95 .. -3.10) ---
    pts_front = [
        (-5.42, -9.90, z_sill), ( 5.42, -9.90, z_sill),
        ( 5.55, -3.10, z_sill), (-5.55, -3.10, z_sill),
        (-4.15, -7.85, z_shld), ( 4.15, -7.85, z_shld),
        ( 4.35, -3.10, z_shld), (-4.35, -3.10, z_shld),
    ]
    pc.add_frustum_8(pts_front, bn, MAT_ARMOR, bevel=0.10, bevel_segs=2)

    pts_froof = [
        (-4.15, -7.85, z_shld - 0.04), ( 4.15, -7.85, z_shld - 0.04),
        ( 4.35, -3.10, z_shld - 0.04), (-4.35, -3.10, z_shld - 0.04),
        (-2.65, -6.55, z_roof - 0.16), ( 2.65, -6.55, z_roof - 0.16),
        ( 2.95, -3.10, z_roof),        (-2.95, -3.10, z_roof),
    ]
    pc.add_frustum_8(pts_froof, bn, MAT_ARMOR, bevel=0.08)

    # Twin recessed dark roof exhaust vents on front roof crown (ref_crop_cargo!)
    for sx in (-1.0, 1.0):
        pc.add_box((sx * 1.15, -4.95, z_roof - 0.02), (1.32, 2.25, 0.22), bn, MAT_ARMOR, bevel=0.035)
        pc.add_box((sx * 1.15, -4.95, z_roof + 0.06), (0.98, 1.80, 0.14), bn, MAT_CAVITY, bevel=0.015)

    # Deep Framed Front Recessed Brow / Neck Cavity (ref_crop_head!)
    pts_brow_frame = [
        (-3.86, -10.02, 26.20), ( 3.86, -10.02, 26.20),
        ( 4.00,  -9.15, 26.20), (-4.00,  -9.15, 26.20),
        (-3.28,  -8.10, 33.42), ( 3.28,  -8.10, 33.42),
        ( 3.42,  -7.35, 33.42), (-3.42,  -7.35, 33.42),
    ]
    pc.add_frustum_8(pts_brow_frame, bn, MAT_ARMOR_DARK, bevel=0.07)
    pts_brow_cav = [
        (-3.16, -9.45, 26.55), ( 3.16, -9.45, 26.55),
        ( 3.28, -8.65, 26.55), (-3.28, -8.65, 26.55),
        (-2.68, -7.85, 33.02), ( 2.68, -7.85, 33.02),
        ( 2.80, -7.15, 33.02), (-2.80, -7.15, 33.02),
    ]
    pc.add_frustum_8(pts_brow_cav, bn, MAT_MECH, bevel=0.04)
    # Recessed vertical center seam pillar (correctly pitched -0.24 rad to follow front bulkhead slope!)
    pc.add_box((0.0, -8.72, 30.30), (0.34, 0.36, 4.90), bn, MAT_ARMOR_DARK, bevel=0.025, rot_euler=(-0.24, 0.0, 0.0))
    pc.add_cyl((0.0, -9.15, 28.75), 2.15, 2.02, 2.10, "Y", bn, MAT_CAVITY, segs=28, bevel=0.04)

    # Front shoulder side armor appliques, lower trim lip, vertical vents & cargo lock latch
    for sx in (-1.0, 1.0):
        # Upper angled trapezoidal armor applique plate on front flank
        x_lo, x_hi = 5.18, 4.62
        pts_ap = [
            (sx * (x_lo - 0.22), -7.65, 27.95), (sx * (x_lo + 0.14), -7.65, 27.95),
            (sx * (x_lo + 0.14), -5.30, 27.95), (sx * (x_lo - 0.22), -5.30, 27.95),
            (sx * (x_hi - 0.22), -6.95, 31.85), (sx * (x_hi + 0.14), -6.95, 31.85),
            (sx * (x_hi + 0.14), -5.15, 31.85), (sx * (x_hi - 0.22), -5.15, 31.85),
        ]
        if sx < 0:
            pts_ap = [pts_ap[1], pts_ap[0], pts_ap[3], pts_ap[2], pts_ap[5], pts_ap[4], pts_ap[7], pts_ap[6]]
        pc.add_frustum_8(pts_ap, bn, MAT_ARMOR, bevel=0.04)

        # Lower front sill trim rail
        pc.add_box((sx * 5.56, -6.50, z_sill + 0.12), (0.28, 6.80, 0.32), bn, MAT_ARMOR, bevel=0.03)
        # 3 dark vertical louver vents near front-bottom corner (CORRECT -sx * flank_ang tilt!)
        for vi in range(3):
            pc.add_box((sx * 5.42, -8.85 + vi * 0.30, 26.32), (0.14, 0.12, 0.80), bn, MAT_CAVITY, bevel=0.012,
                       rot_euler=(0.0, -sx * flank_ang, 0.0))
        # Cargo-bay front mechanical latch box & circular knob right beside cargo pod front bottom corner!
        pc.add_box((sx * 5.44, -4.30, 26.68), (0.24, 0.66, 1.06), bn, MAT_ARMOR_DARK, bevel=0.03,
                   rot_euler=(0.0, -sx * flank_ang, 0.0))
        pc.add_cyl((sx * 5.58, -4.14, 26.86), 0.23, 0.23, 0.20, "X", bn, MAT_ARMOR, segs=24, bevel=0.025)
        pc.add_box((sx * 5.44, -5.22, 26.28), (0.14, 0.13, 0.68), bn, MAT_CAVITY, bevel=0.012,
                   rot_euler=(0.0, -sx * flank_ang, 0.0))

    # --- A2. Mid-Hull Recessed Bay Core & Overhanging Roof Spine (Y = -3.20 .. +10.75) ---
    pts_core = [
        (-4.10, -3.20, 25.45), ( 4.10, -3.20, 25.45),
        ( 4.10, 10.75, 25.45), (-4.10, 10.75, 25.45),
        (-3.80, -3.20, z_shld + 0.05), ( 3.80, -3.20, z_shld + 0.05),
        ( 3.80, 10.75, z_shld + 0.05), (-3.80, 10.75, z_shld + 0.05),
    ]
    pc.add_frustum_8(pts_core, bn, MAT_CAVITY, bevel=0.06)

    # Overhanging Armored Roof Spine directly above cargo pod (crisp dark shadow slot Z = 33.42 .. 33.72!)
    pts_spine = [
        (-4.42, -3.20, z_shld), ( 4.42, -3.20, z_shld),
        ( 4.42, 10.75, z_shld), (-4.42, 10.75, z_shld),
        (-2.98, -3.20, z_roof), ( 2.98, -3.20, z_roof),
        ( 2.98, 10.75, z_roof), (-2.98, 10.75, z_roof),
    ]
    pc.add_frustum_8(pts_spine, bn, MAT_ARMOR, bevel=0.07)
    pc.add_box((0.0, 3.78, z_roof + 0.06), (5.45, 13.75, 0.20), bn, MAT_ARMOR, bevel=0.04)

    # Roof spine flush vertical panel ribs & top-edge dark notch vents (FIXED -sx * ang_sp!)
    ang_sp = math.atan2(4.42 - 2.98, z_roof - z_shld)
    for sx in (-1.0, 1.0):
        for ry in (-1.6, 1.5, 4.6, 7.6, 9.6):
            pc.add_box((sx * 3.70, ry, 0.5 * (z_shld + z_roof)), (0.14, 0.22, 2.68), bn, MAT_ARMOR_DARK, bevel=0.02,
                       rot_euler=(0.0, -sx * ang_sp, 0.0))
        for ny in (-2.25, -1.98, 2.15, 2.42, 6.45, 6.72, 9.35, 9.62):
            pc.add_box((sx * 3.16, ny, z_roof - 0.30), (0.14, 0.11, 0.46), bn, MAT_CAVITY, bevel=0.01,
                       rot_euler=(0.0, -sx * ang_sp, 0.0))

    # --- A3. Rear Armored Sloped Tail Section (Y = +10.65 .. +17.75) ---
    pts_rear = [
        (-5.55, 10.65, z_sill), ( 5.55, 10.65, z_sill),
        ( 5.08, 17.65, z_sill), (-5.08, 17.65, z_sill),
        (-4.35, 10.65, z_shld), ( 4.35, 10.65, z_shld),
        ( 3.80, 15.10, z_shld), (-3.80, 15.10, z_shld),
    ]
    pc.add_frustum_8(pts_rear, bn, MAT_ARMOR, bevel=0.10, bevel_segs=2)

    pts_rroof = [
        (-4.35, 10.65, z_shld - 0.04), ( 4.35, 10.65, z_shld - 0.04),
        ( 3.80, 15.10, z_shld - 0.04), (-3.80, 15.10, z_shld - 0.04),
        (-2.98, 10.65, z_roof),        ( 2.98, 10.65, z_roof),
        ( 2.55, 13.95, z_roof - 0.45), (-2.55, 13.95, z_roof - 0.45),
    ]
    pc.add_frustum_8(pts_rroof, bn, MAT_ARMOR, bevel=0.08)

    for sx in (-1.0, 1.0):
        pc.add_box((sx * 5.36, 14.15, z_sill + 0.12), (0.28, 6.85, 0.32), bn, MAT_ARMOR, bevel=0.03)
        for ly in (11.6, 12.8, 15.2):
            pc.add_box((sx * 5.34, ly, 26.28), (0.18, 0.34, 0.48), bn, MAT_ARMOR_DARK, bevel=0.025,
                       rot_euler=(0.0, -sx * flank_ang, 0.0))
        for ly in (12.10, 12.36, 14.72):
            pc.add_box((sx * 5.36, ly, 26.20), (0.14, 0.11, 0.66), bn, MAT_CAVITY, bevel=0.01,
                       rot_euler=(0.0, -sx * flank_ang, 0.0))
        x_lo, x_hi = 5.05, 4.46
        pts_rp = [
            (sx * (x_lo - 0.20), 12.40, 28.25), (sx * (x_lo + 0.14), 12.40, 28.25),
            (sx * (x_lo + 0.14), 15.35, 28.25), (sx * (x_lo - 0.20), 15.35, 28.25),
            (sx * (x_hi - 0.20), 12.20, 32.00), (sx * (x_hi + 0.14), 12.20, 32.00),
            (sx * (x_hi + 0.14), 14.40, 32.00), (sx * (x_hi - 0.20), 14.40, 32.00),
        ]
        if sx < 0:
            pts_rp = [pts_rp[1], pts_rp[0], pts_rp[3], pts_rp[2], pts_rp[5], pts_rp[4], pts_rp[7], pts_rp[6]]
        pc.add_frustum_8(pts_rp, bn, MAT_ARMOR, bevel=0.04)

    pts_rdoor = [
        (-2.75, 16.75, 26.50), ( 2.75, 16.75, 26.50),
        ( 2.75, 17.36, 26.50), (-2.75, 17.36, 26.50),
        (-2.25, 14.60, 32.85), ( 2.25, 14.60, 32.85),
        ( 2.25, 15.20, 32.85), (-2.25, 15.20, 32.85),
    ]
    pc.add_frustum_8(pts_rdoor, bn, MAT_ARMOR_DARK, bevel=0.05)
    for zi in range(5):
        zf = 27.4 + zi * 0.98
        yf = 17.04 - zi * 0.38
        pc.add_box((0.0, yf, zf), (3.40, 0.30, 0.26), bn, MAT_CAVITY, bevel=0.015)

    # --- A4. Armored Mechanical Underbelly & Exposed Drive Drums ---
    pts_belly = [
        (-3.45, -6.20, 20.95), ( 3.45, -6.20, 20.95),
        ( 3.45, 15.50, 20.95), (-3.45, 15.50, 20.95),
        (-4.55, -7.85, 25.60), ( 4.55, -7.85, 25.60),
        ( 4.55, 16.20, 25.60), (-4.55, 16.20, 25.60),
    ]
    pc.add_frustum_8(pts_belly, bn, MAT_ARMOR, bevel=0.12)
    pc.add_box((0.0, 4.70, 20.80), (3.15, 17.40, 0.85), bn, MAT_MECH, bevel=0.07)

    # Iconic Front Chest Concentric Drive Drum (tucked cleanly under front shoulder, ref_crop_head!)
    pc.add_cyl((0.0, -6.15, 23.25), 2.18, 2.18, 6.50, "X", bn, MAT_MECH, segs=32, bevel=0.06)
    for sx in (-1.0, 1.0):
        pc.add_ring((sx * 3.35, -6.15, 23.25), 1.98, 1.58, 0.32, "X", bn, MAT_ARMOR_DARK, segs=32, bevel=0.03)
        pc.add_cyl((sx * 3.40, -6.15, 23.25), 1.32, 1.32, 0.30, "X", bn, MAT_MECH, segs=28, bevel=0.03)
        pc.add_ring((sx * 3.56, -6.15, 23.25), 0.66, 0.40, 0.18, "X", bn, MAT_ARMOR_DARK, segs=24, bevel=0.02)

    # Twin Circular Mid-Underbelly Coupling Drums right beneath tan cradle (ref_crop_cargo!)
    for sx in (-1.0, 1.0):
        for dy_d in (1.55, 5.85):
            pc.add_cyl((sx * 3.85, dy_d, 22.55), 1.42, 1.42, 0.68, "X", bn, MAT_ARMOR, segs=32, bevel=0.045)
            pc.add_ring((sx * 4.17, dy_d, 22.55), 1.38, 1.06, 0.22, "X", bn, MAT_ARMOR_DARK, segs=32, bevel=0.02)
            for by in (-0.36, 0.36):
                pc.add_cyl((sx * 4.24, dy_d + by, 22.55), 0.19, 0.19, 0.14, "X", bn, MAT_MECH, segs=24, bevel=0.015)

    # Inner Hip Bearing Sockets & Axle Collars (weighted to atat_body)
    for hy in (-4.557, 14.143):
        pc.add_cyl((0.0, hy, HIP_Z), 2.40, 2.40, 8.20, "X", bn, MAT_MECH, segs=32, bevel=0.05)
        for sx in (-1.0, 1.0):
            pc.add_ring((sx * 3.85, hy, HIP_Z), 2.60, 2.18, 0.62, "X", bn, MAT_MECH, segs=32, bevel=0.035)


# ---------------------------------------------------------------------------
# 4. Module B: Iconic Sand-Ochre Cargo Container & Lower Cradle (BOTH FLANKS)
# ---------------------------------------------------------------------------

def _add_recessed_face_panel(pc: PartCollector, sx, y0, y1, z0, z1, x_bot, x_top, bone_name, mat_face, mat_hole, holes, uv_params, depth=0.32):
    """Build a crisp sloped outer cargo face panel with REAL 3D extruded-inward recessed holes!
    holes: list of (u0, u1, v0, v1) normalized rect openings on [0..1]x[0..1]."""
    us = sorted({0.0, 1.0} | {u for h in holes for u in (h[0], h[1])})
    vs = sorted({0.0, 1.0} | {v for h in holes for v in (h[2], h[3])})
    nu, nv = len(us), len(vs)

    def _pt(u, v, x_in=0.0):
        y = y0 + u * (y1 - y0)
        z = z0 + v * (z1 - z0)
        x = (x_bot * (1.0 - v) + x_top * v - x_in) * sx
        return Vector((x, y, z))

    # Build front face grid
    bm_face = bmesh.new()
    grid_v = [[bm_face.verts.new(_pt(us[iu], vs[iv], 0.0)) for iu in range(nu)] for iv in range(nv)]

    bm_hole = bmesh.new()

    def _is_hole(iu, iv):
        uc = 0.5 * (us[iu] + us[iu + 1])
        vc = 0.5 * (vs[iv] + vs[iv + 1])
        for u0, u1, v0, v1 in holes:
            if u0 < uc < u1 and v0 < vc < v1:
                return True
        return False

    for iv in range(nv - 1):
        for iu in range(nu - 1):
            if _is_hole(iu, iv):
                # Build real recessed dark 3D cavity box going INWARD by depth!
                p00 = _pt(us[iu],     vs[iv],     -0.005)
                p10 = _pt(us[iu + 1], vs[iv],     -0.005)
                p11 = _pt(us[iu + 1], vs[iv + 1], -0.005)
                p01 = _pt(us[iu],     vs[iv + 1], -0.005)
                q00 = _pt(us[iu],     vs[iv],     depth)
                q10 = _pt(us[iu + 1], vs[iv],     depth)
                q11 = _pt(us[iu + 1], vs[iv + 1], depth)
                q01 = _pt(us[iu],     vs[iv + 1], depth)
                # Ensure outward normals pointing OUT of the cavity into open air
                hv = [bm_hole.verts.new(p) for p in (p00, p10, p11, p01, q00, q10, q11, q01)]
                # Back wall + 4 inner pocket side walls
                if sx > 0:
                    bm_hole.faces.new((hv[4], hv[5], hv[6], hv[7]))
                    bm_hole.faces.new((hv[0], hv[1], hv[5], hv[4]))
                    bm_hole.faces.new((hv[1], hv[2], hv[6], hv[5]))
                    bm_hole.faces.new((hv[2], hv[3], hv[7], hv[6]))
                    bm_hole.faces.new((hv[3], hv[0], hv[4], hv[7]))
                else:
                    bm_hole.faces.new((hv[7], hv[6], hv[5], hv[4]))
                    bm_hole.faces.new((hv[4], hv[5], hv[1], hv[0]))
                    bm_hole.faces.new((hv[5], hv[6], hv[2], hv[1]))
                    bm_hole.faces.new((hv[6], hv[7], hv[3], hv[2]))
                    bm_hole.faces.new((hv[7], hv[4], hv[0], hv[3]))
            else:
                v00 = grid_v[iv][iu]
                v10 = grid_v[iv][iu + 1]
                v11 = grid_v[iv + 1][iu + 1]
                v01 = grid_v[iv + 1][iu]
                if sx > 0:
                    bm_face.faces.new((v00, v10, v11, v01))
                else:
                    bm_face.faces.new((v01, v11, v10, v00))

    # Remove unused vertices from bm_face
    unused = [v for v in bm_face.verts if not v.link_faces]
    if unused:
        bmesh.ops.delete(bm_face, geom=unused, context="VERTS")

    pc.add_bm(bm_face, bone_name, mat_face, uv_mode="cargo_flank", uv_params=uv_params, smooth_angle_deg=35.0)
    if len(bm_hole.faces) > 0:
        pc.add_bm(bm_hole, bone_name, mat_hole, uv_mode="box", smooth_angle_deg=35.0)
    else:
        bm_hole.free()


def build_cargo_module_and_cradle(pc: PartCollector):
    bn = "atat_body"

    # Wide, sleek Rogue One cargo container matching ref_crop_cargo.png 1:1!
    y0, y1 = -3.05, 10.60
    z0, z1 = 26.22, 33.42
    ymid = 0.5 * (y0 + y1)
    ylen = y1 - y0   # 13.65
    zlen = z1 - z0   # 7.20 -> aspect ratio 1.90 (sleek horizontal look in 3/4 view!)
    x_bot = 5.54
    x_top = 4.48
    slope_ang = math.atan2(x_bot - x_top, zlen)

    def _x_at_z(z_val, offset=0.0):
        t = (z_val - z0) / zlen
        return x_bot * (1.0 - t) + x_top * t + offset

    uv_cargo = {"y0": y0, "y1": y1, "z0": z0, "z1": z1}

    # Exact 5 recessed fastener/latch openings cut physically INTO the cargo face!
    # 2 tall vertical dark capsule slots (upper) + 1 upper center bolt hole + 2 lower bolt holes
    cargo_holes = [
        (0.289, 0.321, 0.635, 0.835),  # front upper vertical capsule slot
        (0.679, 0.711, 0.635, 0.835),  # rear upper vertical capsule slot
        (0.488, 0.512, 0.740, 0.785),  # center upper bolt socket
        (0.352, 0.378, 0.296, 0.342),  # front lower bolt socket
        (0.622, 0.648, 0.296, 0.342),  # rear lower bolt socket
    ]

    for sx in (-1.0, 1.0):
        # 1. Main Beveled Sand-Ochre Cargo Container Shell (inset by 0.48 so deep 0.38 holes are NEVER blocked!)
        pts_pod = [
            (sx * 3.85, y0, z0), (sx * (x_bot - 0.48), y0, z0),
            (sx * (x_bot - 0.48), y1, z0), (sx * 3.85, y1, z0),
            (sx * 3.65, y0 + 0.12, z1), (sx * (x_top - 0.48), y0 + 0.12, z1),
            (sx * (x_top - 0.48), y1 - 0.12, z1), (sx * 3.65, y1 - 0.12, z1),
        ]
        if sx < 0:
            pts_pod = [pts_pod[1], pts_pod[0], pts_pod[3], pts_pod[2], pts_pod[5], pts_pod[4], pts_pod[7], pts_pod[6]]
        pc.add_frustum_8(pts_pod, bn, MAT_CARGO, bevel=0.28, bevel_segs=2, uv_mode="cargo_flank", uv_params=uv_cargo)

        # Outer chamfered tan face plate WITH REAL UNOBSTRUCTED 3D RECESSED DARK CAVITIES!
        _add_recessed_face_panel(
            pc, sx, y0 + 0.26, y1 - 0.26, z0 + 0.26, z1 - 0.22,
            x_bot, x_top, bn, MAT_CARGO, MAT_CAVITY, cargo_holes, uv_cargo, depth=0.40
        )
        # Solid beveled side/top/bottom perimeter shell bridging perforated outer face seamlessly to recessed pod!
        pc.add_box((sx * (x_top - 0.24), ymid, z1 - 0.12), (0.56, ylen - 0.24, 0.28), bn, MAT_CARGO, bevel=0.07,
                   rot_euler=(0.0, -sx * slope_ang, 0.0), uv_mode="cargo_flank", uv_params=uv_cargo)
        pc.add_box((sx * (x_bot - 0.24), ymid, z0 + 0.14), (0.56, ylen - 0.24, 0.30), bn, MAT_CARGO, bevel=0.07,
                   rot_euler=(0.0, -sx * slope_ang, 0.0), uv_mode="cargo_flank", uv_params=uv_cargo)
        for fy in (y0 + 0.16, y1 - 0.16):
            pc.add_box((sx * (0.5 * (x_bot + x_top) - 0.24), fy, 0.5 * (z0 + z1)), (0.56, 0.34, zlen - 0.18), bn, MAT_CARGO, bevel=0.07,
                       rot_euler=(0.0, -sx * slope_ang, 0.0), uv_mode="cargo_flank", uv_params=uv_cargo)
        # Round out the 2 capsule slot ends and 3 circular socket sleeves cleanly inside the recessed cavities!
        for u_c in (0.305, 0.695):
            sy_c = (y0 + 0.26) + u_c * (ylen - 0.52)
            for v_end in (0.642, 0.828):
                sz_c = (z0 + 0.26) + v_end * (zlen - 0.48)
                sx_c = _x_at_z(sz_c, -0.18)
                pc.add_cyl((sx * sx_c, sy_c, sz_c), 0.20, 0.20, 0.38, "X", bn, MAT_CAVITY, segs=24, bevel=0.01,
                           rot_euler=(0.0, -sx * slope_ang, 0.0))
        for u_c, v_c, rad_c in ((0.500, 0.762, 0.19), (0.365, 0.319, 0.20), (0.635, 0.319, 0.20)):
            sy_c = (y0 + 0.26) + u_c * (ylen - 0.52)
            sz_c = (z0 + 0.26) + v_c * (zlen - 0.48)
            sx_c = _x_at_z(sz_c, -0.18)
            pc.add_cyl((sx * sx_c, sy_c, sz_c), rad_c, rad_c, 0.38, "X", bn, MAT_CAVITY, segs=24, bevel=0.01,
                       rot_euler=(0.0, -sx * slope_ang, 0.0))

        # 2. Stepped Bottom Locking Rail & Twin 3-Ribbed Corner Bumper Lugs
        pts_rail = [
            (sx * 3.90, y0 + 0.08, z0 - 0.42), (sx * (x_bot + 0.08), y0 + 0.08, z0 - 0.42),
            (sx * (x_bot + 0.08), y1 - 0.08, z0 - 0.42), (sx * 3.90, y1 - 0.08, z0 - 0.42),
            (sx * 3.90, y0 + 0.04, z0 + 0.32), (sx * (x_bot - 0.02), y0 + 0.04, z0 + 0.32),
            (sx * (x_bot - 0.02), y1 - 0.04, z0 + 0.32), (sx * 3.90, y1 - 0.04, z0 + 0.32),
        ]
        if sx < 0:
            pts_rail = [pts_rail[1], pts_rail[0], pts_rail[3], pts_rail[2], pts_rail[5], pts_rail[4], pts_rail[7], pts_rail[6]]
        pc.add_frustum_8(pts_rail, bn, MAT_CARGO, bevel=0.06, uv_mode="cargo_flank", uv_params=uv_cargo)

        for lug_y in (y0 + 1.05, y1 - 1.05):
            pc.add_box((sx * (x_bot + 0.04), lug_y, z0 + 0.14), (0.32, 1.08, 0.66), bn, MAT_CARGO,
                       bevel=0.04, uv_mode="cargo_flank", uv_params=uv_cargo)
            for ri in (-1, 0, 1):
                pc.add_box((sx * (x_bot + 0.16), lug_y + ri * 0.27, z0 + 0.14), (0.12, 0.10, 0.56), bn, MAT_CAVITY, bevel=0.01)

        # 3. Twin Columns of 8 Crisp Stamped Horizontal Louver Vents (FIXED -sx * slope_ang!)
        for col_y in (y0 + 1.60, y1 - 1.60):
            for li in range(8):
                zf = z0 + 1.18 + li * 0.52
                xf = _x_at_z(zf, 0.02)
                pc.add_box((sx * xf, col_y, zf), (0.11, 1.56, 0.18), bn, MAT_CARGO, bevel=0.035,
                           rot_euler=(0.0, -sx * slope_ang, 0.0), uv_mode="cargo_flank", uv_params=uv_cargo)
                pc.add_box((sx * (xf - 0.01), col_y, zf - 0.095), (0.10, 1.48, 0.065), bn, MAT_CAVITY, bevel=0.008,
                           rot_euler=(0.0, -sx * slope_ang, 0.0))

        # 4. Matching Weathered Sand-Ochre Lower Cargo Bay Cradle Panel (Z = 22.85 .. 25.76)
        cy0, cy1 = y0 + 0.04, y1 - 0.04
        cz_top, cz_mid, cz_bot = 25.76, 24.94, 22.85
        uv_cradle = {"y0": cy0, "y1": cy1, "z0": cz_bot, "z1": cz_top}

        pts_cr_top = [
            (sx * 3.70, cy0, cz_mid), (sx * 5.26, cy0, cz_mid),
            (sx * 5.26, cy1, cz_mid), (sx * 3.70, cy1, cz_mid),
            (sx * 3.70, cy0, cz_top), (sx * 5.46, cy0, cz_top),
            (sx * 5.46, cy1, cz_top), (sx * 3.70, cy1, cz_top),
        ]
        if sx < 0:
            pts_cr_top = [pts_cr_top[1], pts_cr_top[0], pts_cr_top[3], pts_cr_top[2], pts_cr_top[5], pts_cr_top[4], pts_cr_top[7], pts_cr_top[6]]
        pc.add_frustum_8(pts_cr_top, bn, MAT_CRADLE, bevel=0.05, uv_mode="cargo_flank", uv_params=uv_cradle)

        # Lower cradle backing (inset 0.38 behind perforated outer face so 3 dark slots stay deep!)
        pts_cr_bot = [
            (sx * 3.60, cy0 + 2.55, cz_bot), (sx * 4.38, cy0 + 2.55, cz_bot),
            (sx * 4.38, cy1 - 2.55, cz_bot), (sx * 3.60, cy1 - 2.55, cz_bot),
            (sx * 3.65, cy0 + 0.85, cz_mid + 0.05), (sx * 4.84, cy0 + 0.85, cz_mid + 0.05),
            (sx * 4.84, cy1 - 0.85, cz_mid + 0.05), (sx * 3.65, cy1 - 0.85, cz_mid + 0.05),
        ]
        if sx < 0:
            pts_cr_bot = [pts_cr_bot[1], pts_cr_bot[0], pts_cr_bot[3], pts_cr_bot[2], pts_cr_bot[5], pts_cr_bot[4], pts_cr_bot[7], pts_cr_bot[6]]
        pc.add_frustum_8(pts_cr_bot, bn, MAT_CRADLE, bevel=0.06, uv_mode="cargo_flank", uv_params=uv_cradle)

        # Perforated outer cradle face with 3 REAL deep recessed dark slots!
        cradle_holes = [
            (0.312, 0.376, 0.22, 0.80),
            (0.468, 0.532, 0.22, 0.80),
            (0.624, 0.688, 0.22, 0.80),
        ]
        _add_recessed_face_panel(
            pc, sx, cy0 + 2.55, cy1 - 2.55, cz_bot + 0.06, cz_mid - 0.02,
            4.76, 5.22, bn, MAT_CRADLE, MAT_CAVITY, cradle_holes, uv_cradle, depth=0.36
        )
        # Angled left/right cradle wing cheeks bridging outer perforated face cleanly to chamfered corners!
        for wing_s, wy0, wy1 in ((-1.0, cy0 + 0.88, cy0 + 2.58), (1.0, cy1 - 2.58, cy1 - 0.88)):
            pts_w = [
                (sx * 4.35, cy0 + 2.55 if wing_s < 0 else cy1 - 2.55, cz_bot + 0.04),
                (sx * 4.76, cy0 + 2.55 if wing_s < 0 else cy1 - 2.55, cz_bot + 0.04),
                (sx * 4.76, cy0 + 2.65 if wing_s < 0 else cy1 - 2.45, cz_bot + 0.04),
                (sx * 4.35, cy0 + 2.65 if wing_s < 0 else cy1 - 2.45, cz_bot + 0.04),
                (sx * 4.82, wy0, cz_mid),
                (sx * 5.22, wy0, cz_mid),
                (sx * 5.22, wy1, cz_mid),
                (sx * 4.82, wy1, cz_mid),
            ]
            if sx < 0:
                pts_w = [pts_w[1], pts_w[0], pts_w[3], pts_w[2], pts_w[5], pts_w[4], pts_w[7], pts_w[6]]
            pc.add_frustum_8(pts_w, bn, MAT_CRADLE, bevel=0.04, uv_mode="cargo_flank", uv_params=uv_cradle)

        # Horizontal stepped relief ribs flanking the 3 recessed slots (FIXED +sx * cr_ang!)
        cr_ang = math.atan2(5.20 - 4.74, cz_mid - cz_bot)
        for ri in range(3):
            rz = 23.58 + ri * 0.46
            t_r = (rz - cz_bot) / (cz_mid - cz_bot)
            rx = 4.74 + t_r * (5.20 - 4.74) + 0.04
            for side_y in (ymid - 3.55, ymid + 3.55):
                pc.add_box((sx * rx, side_y, rz), (0.11, 1.85 - (2 - ri) * 0.24, 0.14), bn, MAT_CRADLE, bevel=0.02,
                           rot_euler=(0.0, sx * cr_ang, 0.0), uv_mode="cargo_flank", uv_params=uv_cradle)


# ---------------------------------------------------------------------------
# 5. Module C: Compact Sleek Rogue One AT-ACT Head, Crimson Visor & Cheek Guns
# ---------------------------------------------------------------------------

def build_head_and_cheek_guns(pc: PartCollector):
    bn = "atat_neckHead"

    # --- C1. Circular Ribbed Flexible Neck Bellows ---
    pc.add_cyl((0.0, -9.90, 28.75), 1.66, 1.70, 3.60, "Y", bn, MAT_MECH, segs=28, bevel=0.03)
    for ri in range(5):
        ry = -8.75 - ri * 0.45
        rad_r = 2.00 - (ri % 2) * 0.08
        pc.add_cyl((0.0, ry, 28.75), rad_r, rad_r, 0.28, "Y", bn, MAT_MECH, segs=28, bevel=0.04)

    # --- C2. Main Angular Tapered Head Armor Shell (ref_crop_head.png!) ---
    pts_h_rear = [
        (-3.36, -16.45, 27.00), ( 3.36, -16.45, 27.00),
        ( 3.50, -10.50, 27.00), (-3.50, -10.50, 27.00),
        (-2.30, -16.45, 31.50), ( 2.30, -16.45, 31.50),
        ( 2.50, -11.65, 31.50), (-2.50, -11.65, 31.50),
    ]
    pc.add_frustum_8(pts_h_rear, bn, MAT_ARMOR, bevel=0.09, bevel_segs=2)

    # Sharper sleek forward nose hood tapering cleanly to the crimson visor brow!
    pts_h_front = [
        (-2.58, -19.85, 27.00), ( 2.58, -19.85, 27.00),
        ( 3.36, -16.35, 27.00), (-3.36, -16.35, 27.00),
        (-1.98, -20.15, 30.15), ( 1.98, -20.15, 30.15),
        ( 2.30, -16.35, 31.50), (-2.30, -16.35, 31.50),
    ]
    pc.add_frustum_8(pts_h_front, bn, MAT_ARMOR, bevel=0.08, bevel_segs=2)

    pts_jaw = [
        (-2.16, -19.25, 25.60), ( 2.16, -19.25, 25.60),
        ( 2.55, -11.30, 25.90), (-2.55, -11.30, 25.90),
        (-2.58, -19.80, 27.05), ( 2.58, -19.80, 27.05),
        ( 3.46, -10.60, 27.05), (-3.46, -10.60, 27.05),
    ]
    pc.add_frustum_8(pts_jaw, bn, MAT_ARMOR_DARK, bevel=0.07)

    # Upper nose glacier plate directly beneath glowing crimson visor with 3 crisp dark slits!
    pts_nose = [
        (-2.18, -20.32, 27.75), ( 2.18, -20.32, 27.75),
        ( 2.28, -19.25, 27.75), (-2.28, -19.25, 27.75),
        (-1.95, -19.82, 29.52), ( 1.95, -19.82, 29.52),
        ( 2.04, -18.95, 29.52), (-2.04, -18.95, 29.52),
    ]
    pc.add_frustum_8(pts_nose, bn, MAT_ARMOR, bevel=0.05)
    nose_slope = math.atan2(20.32 - 19.82, 29.52 - 27.75)
    for si in (-1, 0, 1):
        pc.add_box((si * 0.48, -20.11, 28.64), (0.14, 0.16, 0.64), bn, MAT_CAVITY, bevel=0.01,
                   rot_euler=(-nose_slope, 0.0, 0.0))

    # Lower recessed dark armored chin block (NO twin chin cannons -- pure AT-ACT!)
    pts_chin = [
        (-1.76, -19.75, 25.70), ( 1.76, -19.75, 25.70),
        ( 2.04, -18.70, 25.70), (-2.04, -18.70, 25.70),
        (-2.08, -20.18, 27.78), ( 2.08, -20.18, 27.78),
        ( 2.22, -19.08, 27.78), (-2.22, -19.08, 27.78),
    ]
    pc.add_frustum_8(pts_chin, bn, MAT_MECH, bevel=0.05)
    pc.add_box((0.0, -19.99, 26.74), (1.66, 0.20, 1.28), bn, MAT_ARMOR_DARK, bevel=0.035, rot_euler=(0.16, 0.0, 0.0))
    pc.add_box((0.0, -17.55, 25.35), (1.88, 1.85, 0.56), bn, MAT_CAVITY, bevel=0.04)

    # --- C3. Iconic Recessed Glowing Crimson Cockpit Visor Slit (Razor-Thin Ruby Slit!) ---
    pc.add_box((0.0, -19.86, 29.74), (3.86, 0.68, 0.36), bn, MAT_CAVITY, bevel=0.015)
    pc.add_box((0.0, -20.08, 29.74), (3.78, 0.34, 0.16), bn, MAT_VISOR, bevel=0.012)
    pts_brow = [
        (-2.00, -20.36, 29.94), ( 2.00, -20.36, 29.94),
        ( 2.10, -19.45, 30.12), (-2.10, -19.45, 30.12),
        (-1.96, -20.16, 30.24), ( 1.96, -20.16, 30.24),
        ( 2.08, -19.30, 30.44), (-2.08, -19.30, 30.44),
    ]
    pc.add_frustum_8(pts_brow, bn, MAT_ARMOR, bevel=0.035)

    # --- C4. Layered Roof Armor Plates, Rear Cheek Louvers & Under-Jaw Slits ---
    pc.add_box((0.0, -17.50, 31.18), (3.00, 2.45, 0.18), bn, MAT_ARMOR, bevel=0.035, rot_euler=(0.35, 0.0, 0.0))
    pc.add_box((0.0, -14.95, 31.60), (2.64, 2.15, 0.18), bn, MAT_ARMOR, bevel=0.035)
    pc.add_box((0.0, -14.95, 31.70), (1.28, 1.08, 0.10), bn, MAT_ARMOR_DARK, bevel=0.025)
    for sx in (-1.0, 1.0):
        pc.add_box((sx * 1.40, -12.85, 31.58), (1.26, 1.46, 0.18), bn, MAT_ARMOR, bevel=0.035)
        pc.add_box((sx * 0.88, -18.98, 30.60), (0.54, 0.28, 0.10), bn, MAT_CAVITY, bevel=0.01, rot_euler=(0.35, 0.0, 0.0))

    # FIXED tilt sign (-sx * cheek_slope for upper cheek wall, +sx * jaw_ang for under-jaw!)
    cheek_slope = math.atan2(3.42 - 2.40, 31.50 - 27.00)
    jaw_ang = math.atan2(3.05 - 2.35, 27.05 - 25.75)
    for sx in (-1.0, 1.0):
        # Upper rear cheek raised shoulder plate (flush with cheek slope!)
        pc.add_box((sx * 2.84, -12.35, 30.08), (0.18, 1.54, 1.62), bn, MAT_ARMOR, bevel=0.035,
                   rot_euler=(0.0, -sx * cheek_slope, 0.0))
        # Column of 5 crisp horizontal recessed louver ribs seated cleanly flush on rear cheek wall!
        for li in range(5):
            t_l = (li + 0.6) / 5.5
            lz = 27.32 + li * 0.42
            # Exact outer X of pts_h_rear along rear cheek plane at (lz, ly)
            ly = -11.55 - t_l * 0.78
            x_front_at_z = 3.36 + (2.30 - 3.36) * ((lz - 27.00) / 4.50)
            x_rear_at_z = 3.50 + (2.50 - 3.50) * ((lz - 27.00) / 4.50)
            y_rear_at_z = -10.50 + (-11.65 - (-10.50)) * ((lz - 27.00) / 4.50)
            u_y = max(0.0, min(1.0, (ly - y_rear_at_z) / (-16.45 - y_rear_at_z)))
            lx = x_rear_at_z * (1.0 - u_y) + x_front_at_z * u_y + 0.03
            pc.add_box((sx * lx, ly, lz), (0.12, 0.88, 0.13), bn, MAT_CAVITY, bevel=0.012,
                       rot_euler=(0.0, -sx * cheek_slope, 0.0))
        # Small square raised fastener box near lower-rear cheek corner
        pc.add_box((sx * 3.36, -13.45, 27.72), (0.18, 0.66, 0.62), bn, MAT_ARMOR_DARK, bevel=0.025,
                   rot_euler=(0.0, -sx * cheek_slope, 0.0))
        # 4 dark cooling slots along angled lower jawline
        for ji in range(4):
            pc.add_box((sx * 2.82, -14.95 + ji * 0.68, 26.32), (0.18, 0.20, 0.88), bn, MAT_CAVITY, bevel=0.015,
                       rot_euler=(0.0, sx * jaw_ang, 0.0))
        # Deep circular recessed cheek gun socket ring
        pc.add_ring((sx * 3.16, CHEEK_GUN_Y, CHEEK_GUN_Z), 1.46, 1.16, 0.36, "X", bn, MAT_CAVITY, segs=32, bevel=0.025)
        pc.add_cyl((sx * 3.06, CHEEK_GUN_Y, CHEEK_GUN_Z), 1.36, 1.36, 0.30, "X", bn, MAT_CAVITY, segs=32, bevel=0.02)

    # --- C5. Twin Circular Cheek Gun Pods & Slender Medium Blasters (atat_side_gun_l / r) ---
    for sx, gun_bn in ((-1.0, "atat_side_gun_l"), (1.0, "atat_side_gun_r")):
        gx = sx * CHEEK_GUN_X
        gy = CHEEK_GUN_Y
        gz = CHEEK_GUN_Z

        pc.add_cyl((sx * 3.26, gy, gz), 1.32, 1.24, 0.50, "X", gun_bn, MAT_ARMOR, segs=32, bevel=0.04)
        pc.add_dome((sx * 3.44, gy, gz), 1.24, 0.58, "+X" if sx > 0 else "-X", gun_bn, MAT_ARMOR, segs=32, rings=8)
        pc.add_ring((sx * 3.32, gy, gz), 1.33, 1.23, 0.14, "X", gun_bn, MAT_MECH, segs=32, bevel=0.015)

        pc.add_cyl((gx, gy - 1.12, gz), 0.30, 0.26, 0.90, "Y", gun_bn, MAT_MECH, segs=24, bevel=0.025)
        pc.add_cyl((gx + sx * 0.14, gy - 1.28, gz - 0.30), 0.11, 0.11, 0.16, "Y", gun_bn, MAT_VISOR, segs=24, bevel=0.015)

        # Slender stepped Imperial medium blaster barrel (straight forward along -Y!)
        pc.add_cyl((gx, gy - 2.00, gz), 0.21, 0.19, 1.18, "Y", gun_bn, MAT_MECH, segs=24, bevel=0.02)
        for ci in range(3):
            pc.add_cyl((gx, gy - 1.70 - ci * 0.26, gz), 0.25, 0.25, 0.09, "Y", gun_bn, MAT_ARMOR_DARK, segs=24, bevel=0.01)
        pc.add_cyl((gx, gy - 4.75, gz), 0.13, 0.11, 4.48, "Y", gun_bn, MAT_MECH, segs=24, bevel=0.012)
        pc.add_cyl((gx, gy - 7.18, gz), 0.17, 0.16, 0.68, "Y", gun_bn, MAT_ARMOR_DARK, segs=24, bevel=0.018)
        pc.add_ring((gx, gy - 7.64, gz), 0.165, 0.095, 0.34, "Y", gun_bn, MAT_MECH, segs=24, bevel=0.012)

    # Rotate ALL head & cheek gun geometry by -HEAD_REST_PITCH (-0.98 rad) around +X through NECK_PIVOT_W!
    m_rot = (
        Matrix.Translation(NECK_PIVOT_W)
        @ Matrix.Rotation(-HEAD_REST_PITCH, 4, "X")
        @ Matrix.Translation(-NECK_PIVOT_W)
    )
    pc.transform_bone_parts(["atat_neckHead", "atat_side_gun_l", "atat_side_gun_r"], m_rot)


# ---------------------------------------------------------------------------
# 6. Module D: Tall, Slender Rogue One Legs, Drums, Clevis & 4-Toed Footpads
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

    # --- D1. UPPER THIGH + OUTER CIRCULAR HIP DRUM ---
    u_pc = PartCollector()
    u_pc.add_cyl((0.52, 0.0, 0.0), 2.50, 2.50, 1.36, "X", bn_u, MAT_ARMOR, segs=32, bevel=0.05)
    u_pc.add_ring((1.20, 0.0, 0.0), 2.50, 2.00, 0.26, "X", bn_u, MAT_ARMOR, segs=32, bevel=0.035)
    u_pc.add_ring((1.15, 0.0, 0.0), 2.02, 1.88, 0.12, "X", bn_u, MAT_CAVITY, segs=28, bevel=0.015)
    # Iconic Horizontal Armor Locking Bar across circular hip drum face
    u_pc.add_box((1.26, 0.0, 0.0), (0.28, 4.30, 1.24), bn_u, MAT_ARMOR, bevel=0.04)
    u_pc.add_box((1.38, -1.40, 0.0), (0.10, 0.42, 0.22), bn_u, MAT_CAVITY, bevel=0.015)
    u_pc.add_box((1.38, -0.94, 0.0), (0.10, 0.14, 0.22), bn_u, MAT_CAVITY, bevel=0.01)
    u_pc.add_box((1.20, 0.0,  1.24), (0.12, 0.10, 1.12), bn_u, MAT_CAVITY, bevel=0.008)
    u_pc.add_box((1.20, 0.0, -1.24), (0.12, 0.10, 1.12), bn_u, MAT_CAVITY, bevel=0.008)

    # Slender Tapered Upper Thigh Armored Beam (unified light weathered grey like ref_crop_foot!)
    zt_top = -1.25
    zt_mid = -thigh_len * 0.40
    zt_bot = -thigh_len + 0.55

    pts_tu = [
        (-0.28, -1.28, zt_mid), ( 1.14, -1.28, zt_mid),
        ( 1.14,  1.28, zt_mid), (-0.28,  1.28, zt_mid),
        (-0.28, -1.48, zt_top), ( 1.14, -1.48, zt_top),
        ( 1.14,  1.48, zt_top), (-0.28,  1.48, zt_top),
    ]
    u_pc.add_frustum_8(pts_tu, bn_u, MAT_ARMOR, bevel=0.06)

    pts_tl = [
        (-0.24, -1.10, zt_bot), ( 1.02, -1.10, zt_bot),
        ( 1.02,  1.10, zt_bot), (-0.24,  1.10, zt_bot),
        (-0.26, -1.22, zt_mid + 0.08), ( 1.06, -1.22, zt_mid + 0.08),
        ( 1.06,  1.22, zt_mid + 0.08), (-0.26,  1.22, zt_mid + 0.08),
    ]
    u_pc.add_frustum_8(pts_tl, bn_u, MAT_ARMOR, bevel=0.06)

    # Subtle stepped outer/inner armor channel frame rails in SAME MAT_ARMOR (realistic 3D shadow channel!)
    for side_x, x_pos in ((1.0, 1.08), (-1.0, -0.25)):
        for fy in (-0.86, 0.86):
            u_pc.add_box((x_pos, fy, 0.5 * (zt_top + zt_bot)), (0.16, 0.34, abs(zt_bot - zt_top) - 0.55), bn_u, MAT_ARMOR, bevel=0.03)
        u_pc.add_box((x_pos, 0.0, zt_mid), (0.18, 2.58, 0.24), bn_u, MAT_ARMOR, bevel=0.025)
        u_pc.add_box((x_pos - side_x * 0.02, 0.0, zt_mid), (0.06, 2.48, 0.06), bn_u, MAT_CAVITY, bevel=0.008)

    for fy in (-1.20, 1.20):
        u_pc.add_cyl((0.40, fy, 0.5 * (zt_top + zt_bot)), 0.14, 0.14, abs(zt_bot - zt_top) - 0.60, "Z", bn_u, MAT_MECH, segs=24, bevel=0.015)

    u_pc.add_cyl((0.35, 0.0, -thigh_len), 1.70, 1.70, 1.36, "X", bn_u, MAT_MECH, segs=32, bevel=0.04)

    mat_upper = Matrix.Translation(hip_w) @ Matrix.Rotation(-rest_thigh_a, 4, "X")
    _place_leg_parts(u_pc, bn_u, mat_upper)

    # --- D2. KNEE DRUM + TALL SLENDER SHIN + TWIN-BOLT ANKLE HOUSING & CLEVIS ARMS ---
    l_pc = PartCollector()

    l_pc.add_cyl((0.46, 0.0, 0.0), 1.90, 1.90, 1.46, "X", bn_l, MAT_ARMOR, segs=32, bevel=0.05)
    l_pc.add_ring((1.19, 0.0, 0.0), 1.90, 1.48, 0.22, "X", bn_l, MAT_ARMOR, segs=32, bevel=0.03)
    l_pc.add_ring((1.15, 0.0, 0.0), 1.50, 1.38, 0.10, "X", bn_l, MAT_CAVITY, segs=28, bevel=0.012)
    l_pc.add_box((1.21, 0.0, 0.0), (0.16, 2.82, 0.52), bn_l, MAT_ARMOR, bevel=0.025, rot_euler=(0.42, 0.0, 0.0))
    l_pc.add_cyl((1.29, 0.0, 0.0), 0.52, 0.46, 0.24, "X", bn_l, MAT_ARMOR, segs=24, bevel=0.035)
    # Matching light weathered grey circular inner knee cap (matches ref_crop_foot!)
    l_pc.add_cyl((-0.26, 0.0, 0.0), 1.66, 1.66, 0.20, "X", bn_l, MAT_ARMOR, segs=32, bevel=0.03)
    l_pc.add_ring((-0.34, 0.0, 0.0), 1.68, 1.34, 0.14, "X", bn_l, MAT_ARMOR, segs=32, bevel=0.025)

    zs_top = -1.15
    zs_bot = -7.95
    pts_shin = [
        (-0.24, -0.92, zs_bot), ( 0.94, -0.92, zs_bot),
        ( 0.94,  0.92, zs_bot), (-0.24,  0.92, zs_bot),
        (-0.26, -1.16, zs_top), ( 1.00, -1.16, zs_top),
        ( 1.00,  1.16, zs_top), (-0.26,  1.16, zs_top),
    ]
    l_pc.add_frustum_8(pts_shin, bn_l, MAT_ARMOR, bevel=0.05)

    # Outer & inner vertical channel frame rails in SAME MAT_ARMOR (crisp natural shadow recess, ref_crop_foot!)
    for x_r in (1.00, -0.25):
        for fy in (-0.78, 0.78):
            l_pc.add_box((x_r, fy, 0.5 * (zs_top + zs_bot)), (0.14, 0.30, abs(zs_bot - zs_top) - 0.40), bn_l, MAT_ARMOR, bevel=0.03)

    for fy in (-1.00, 1.00):
        l_pc.add_box((0.36, fy, 0.5 * (zs_top + zs_bot)), (0.54, 0.20, abs(zs_bot - zs_top) - 0.25), bn_l, MAT_MECH, bevel=0.025)
        l_pc.add_cyl((0.36, fy + (0.08 if fy > 0 else -0.08), 0.5 * (zs_top + zs_bot)), 0.13, 0.13, abs(zs_bot - zs_top) - 0.30, "Z", bn_l, MAT_MECH, segs=24, bevel=0.015)

    # Chamfered Ankle Housing Block + TWIN Raised Weathered-Grey Circular Medallion Discs (ref_crop_foot!)
    za_top, za_bot = -7.55, -9.45
    pts_ank = [
        (-0.50, -1.58, za_bot), ( 1.22, -1.58, za_bot),
        ( 1.22,  1.58, za_bot), (-0.50,  1.58, za_bot),
        (-0.42, -1.28, za_top), ( 1.14, -1.28, za_top),
        ( 1.14,  1.28, za_top), (-0.42,  1.28, za_top),
    ]
    l_pc.add_frustum_8(pts_ank, bn_l, MAT_ARMOR, bevel=0.06)

    for by in (-0.75, 0.75):
        # Clean light-grey circular bolt medallions with subtle recessed ring (NO dark bullseye!)
        l_pc.add_cyl((1.28, by, -8.52), 0.65, 0.58, 0.26, "X", bn_l, MAT_ARMOR, segs=28, bevel=0.04)
        l_pc.add_ring((1.39, by, -8.52), 0.56, 0.48, 0.06, "X", bn_l, MAT_ARMOR_DARK, segs=24, bevel=0.012)
        l_pc.add_cyl((1.41, by, -8.52), 0.16, 0.14, 0.08, "X", bn_l, MAT_ARMOR_DARK, segs=24, bevel=0.015)

    # Inner-Side Articulated Hydraulic Damper Rod (middle leg in ref_crop_foot!)
    l_pc.add_cyl((-0.80, 0.0, -8.35), 0.30, 0.21, 0.90, "X", bn_l, MAT_ARMOR, segs=24, bevel=0.025)
    l_pc.add_cyl((-1.20, 0.0, -9.85), 0.15, 0.14, 2.95, "Z", bn_l, MAT_ARMOR_DARK, segs=24, bevel=0.015)
    l_pc.add_cyl((-1.20, 0.0, -8.35), 0.23, 0.23, 0.34, "X", bn_l, MAT_ARMOR_DARK, segs=24, bevel=0.015)

    # Twin Curved Concentric Front & Rear Clevis Yoke Arms around ankle pivot!
    l_pc.add_arc_arm((0.36, 0.0, -SHIN_LEN), 2.00, 0.38, 1.02, 130.0, 200.0, bn_l, MAT_ARMOR, segs=12, bevel=0.03)
    l_pc.add_arc_arm((0.36, 0.0, -SHIN_LEN), 2.00, 0.38, 1.02, -20.0,  50.0, bn_l, MAT_ARMOR, segs=12, bevel=0.03)
    l_pc.add_arc_arm((0.36, 0.0, -SHIN_LEN), 2.15, 0.12, 0.36, 136.0, 194.0, bn_l, MAT_ARMOR_DARK, segs=10, bevel=0.01)
    l_pc.add_arc_arm((0.36, 0.0, -SHIN_LEN), 2.15, 0.12, 0.36, -14.0,  44.0, bn_l, MAT_ARMOR_DARK, segs=10, bevel=0.01)
    for py in (-1.90, 1.90):
        l_pc.add_cyl((0.36, py, -SHIN_LEN - 0.56), 0.29, 0.29, 1.22, "X", bn_l, MAT_ARMOR, segs=24, bevel=0.025)
        l_pc.add_cyl((0.36, py, -SHIN_LEN - 0.56), 0.15, 0.15, 1.32, "X", bn_l, MAT_MECH, segs=24, bevel=0.015)

    l_pc.add_cyl((0.36, 0.0, -9.65), 0.90, 0.90, 1.25, "Z", bn_l, MAT_MECH, segs=24, bevel=0.025)

    _place_leg_parts(l_pc, bn_l, Matrix.Translation(knee_w))

    # --- D3. MULTI-TIERED CYLINDRICAL ANKLE COLLAR & 4-TOED ARMORED FOOTPAD ---
    f_pc = PartCollector()
    z_gnd = -ANKLE_Z  # exact world Z = 0.000!
    fx = 0.36

    # Smooth 36-seg cylindrical ankle dome & tiered foot bell with continuous cylindrical UVs!
    f_pc.add_cyl((fx, 0.0, z_gnd + 2.74), 1.60, 1.46, 1.38, "Z", bn_f, MAT_ARMOR, segs=36, bevel=0.06)
    f_pc.add_cyl((fx, 0.0, z_gnd + 2.14), 1.86, 1.86, 0.34, "Z", bn_f, MAT_CAVITY, segs=32, bevel=0.025)
    f_pc.add_cyl((fx, 0.0, z_gnd + 1.85), 2.64, 1.96, 0.76, "Z", bn_f, MAT_ARMOR, segs=36, bevel=0.06)
    f_pc.add_cyl((fx, 0.0, z_gnd + 0.88), 2.80, 2.64, 1.32, "Z", bn_f, MAT_ARMOR, segs=36, bevel=0.05)
    f_pc.add_cyl((fx, 0.0, z_gnd + 0.14), 2.70, 2.76, 0.28, "Z", bn_f, MAT_MECH, segs=36, bevel=0.025)

    for ang_deg in (0.0, 90.0, 180.0, 270.0):
        rad_a = math.radians(ang_deg)
        ca, sa = math.cos(rad_a), math.sin(rad_a)
        rot_z = Matrix.Rotation(rad_a, 4, "Z")

        bm_toe = bmesh.new()
        pts_toe = [
            (2.42, -0.58, z_gnd + 0.00), (3.80, -0.42, z_gnd + 0.00),
            (3.80,  0.42, z_gnd + 0.00), (2.42,  0.58, z_gnd + 0.00),
            (2.42, -0.50, z_gnd + 0.60), (3.74, -0.35, z_gnd + 0.14),
            (3.74,  0.35, z_gnd + 0.14), (2.42,  0.50, z_gnd + 0.60),
        ]
        vs = [bm_toe.verts.new(Vector(p)) for p in pts_toe]
        for fi in ((0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
            bm_toe.faces.new([vs[i] for i in fi])
        bmesh.ops.recalc_face_normals(bm_toe, faces=bm_toe.faces)
        bmesh.ops.bevel(bm_toe, geom=list(bm_toe.edges), offset=0.035, segments=1, affect="EDGES", clamp_overlap=True)
        bmesh.ops.transform(bm_toe, matrix=Matrix.Translation((fx, 0.0, 0.0)) @ rot_z, verts=bm_toe.verts)
        f_pc.add_bm(bm_toe, bn_f, MAT_ARMOR)

        hx_loc = fx + ca * 2.72
        hy_loc = sa * 2.72
        f_pc.add_box((hx_loc, hy_loc, z_gnd + 0.88), (0.26, 0.70, 1.02), bn_f, MAT_ARMOR, bevel=0.025,
                     rot_euler=(0.0, 0.0, rad_a))
        for sy_off in (-0.17, 0.17):
            sl_x = fx + ca * 2.84 - sa * sy_off
            sl_y = sa * 2.84 + ca * sy_off
            f_pc.add_box((sl_x, sl_y, z_gnd + 0.88), (0.10, 0.09, 0.82), bn_f, MAT_CAVITY, bevel=0.008,
                         rot_euler=(0.0, 0.0, rad_a))

    _place_leg_parts(f_pc, bn_f, Matrix.Translation(ankle_w))


def build_four_legs(pc: PartCollector):
    for spec in LEG_SPECS:
        _build_single_leg(pc, spec)


# ---------------------------------------------------------------------------
# 7. Merge Parts, Apply Clean Box + Continuous Cylindrical UVs, Build 16-Bone Rig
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
                        l[uv_layer].uv = (d.x * sc + 0.5, d.y * sc + 0.5)
                    else:
                        ang = math.atan2(d.y, d.x) / math.tau + 0.5
                        l[uv_layer].uv = (ang, d.z * sc + 0.5)
            elif uv_mode == "cyl_x":
                is_cap = abs(n.x) > 0.72
                for l in f.loops:
                    d = l.vert.co - ctr
                    if is_cap:
                        l[uv_layer].uv = (d.y * sc + 0.5, d.z * sc + 0.5)
                    else:
                        ang = math.atan2(d.z, d.y) / math.tau + 0.5
                        l[uv_layer].uv = (ang, d.x * sc + 0.5)
            else:  # cyl_y
                is_cap = abs(n.y) > 0.72
                for l in f.loops:
                    d = l.vert.co - ctr
                    if is_cap:
                        l[uv_layer].uv = (d.x * sc + 0.5, d.z * sc + 0.5)
                    else:
                        ang = math.atan2(d.z, d.x) / math.tau + 0.5
                        l[uv_layer].uv = (ang, d.y * sc + 0.5)
    else:
        for f in bm.faces:
            n = f.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for l in f.loops:
                co = l.vert.co
                if ax >= ay and ax >= az:
                    u, v = co.y * sc, co.z * sc
                elif ay >= ax and ay >= az:
                    u, v = co.x * sc, co.z * sc
                else:
                    u, v = co.x * sc, co.y * sc
                l[uv_layer].uv = (u, v)


def _split_sharp_edges(bm, angle_deg=40.0):
    thresh = math.radians(angle_deg)
    sharp = [e for e in bm.edges if len(e.link_faces) == 2 and e.calc_face_angle(0.0) >= thresh]
    if sharp:
        bmesh.ops.split_edges(bm, edges=sharp)


def build_rigged_atact():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    print("[AT-ACT] Generating & saving 2K procedural PBR textures (shared NRM/ORM)...")
    arm_alb, arm_d_alb, arm_nrm, arm_orm = _build_armor_textures(2048)
    crg_alb, crd_alb, crg_nrm, crg_orm = _build_cargo_textures(2048)
    mch_alb, mch_nrm, mch_orm = _build_mech_textures(1024)

    mats = [
        _make_pbr_material("ATACT_Hull_Armor", arm_alb, arm_nrm, arm_orm),
        _make_pbr_material("ATACT_Cargo_Ochre", crg_alb, crg_nrm, crg_orm),
        _make_pbr_material("ATACT_Cargo_Cradle", crd_alb, crg_nrm, crg_orm),
        _make_pbr_material("ATACT_Dark_Mechanical", mch_alb, mch_nrm, mch_orm),
        _make_visor_material(),
        _make_pbr_material("ATACT_Armor_Accent", arm_d_alb, arm_nrm, arm_orm),
        _make_deep_cavity_material(),
    ]

    print("[AT-ACT] Sculpting Rogue One film-reference geometry (final AAA)...")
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

    tri_count = len(mesh_data.polygons)
    print(f"[AT-ACT] Mesh Audit: verts={len(mesh_data.vertices)}, tris={tri_count}, unweighted={unweighted}")
    print(f"[AT-ACT] World Z bounds: min={z_min_w:.4f}, max={z_max_w:.4f}")
    print(f"[AT-ACT] Bone weights: {vg_counts}")
    assert unweighted == 0, f"Found {unweighted} unweighted vertices!"
    for bn, cnt in vg_counts.items():
        assert cnt > 0, f"Bone {bn} has ZERO weighted vertices!"

    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    tmp_glb = OUT_GLB + ".tmp.glb"
    bpy.ops.export_scene.gltf(
        filepath=tmp_glb,
        export_format="GLB",
        export_image_format="JPEG",
        export_image_quality=86,
        export_texcoords=True,
        export_normals=True,
        export_tangents=True,
        export_materials="EXPORT",
        export_skins=True,
        export_yup=True,
    )
    shutil.move(tmp_glb, OUT_GLB)
    kb = os.path.getsize(OUT_GLB) / 1024.0
    print(f"[AT-ACT] EXPORTED {OUT_GLB} ({kb:.1f} KB, {tri_count} tris)")
    return tri_count, kb, vg_counts


# ---------------------------------------------------------------------------
# 8. Studio Reference Comparison Renders (EXACT Angle & Pose of Reference Photo!)
# ---------------------------------------------------------------------------

def render_studio_verification():
    os.makedirs(SCRATCH_DIR, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=OUT_GLB)

    arm = [o for o in bpy.data.objects if o.type == "ARMATURE"][0]
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")

    # Pose head LEVEL horizontal (+0.98 rad around bone X, subtle +5 deg turn toward camera!)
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
    scene.view_settings.look = "AgX - Base Contrast"

    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    bg = world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.12, 0.122, 0.126, 1.0)
    bg.inputs[1].default_value = 0.85

    def _add_sun(name, rot_deg, energy, color=(1.0, 0.99, 0.97), angle_deg=18.0):
        ld = bpy.data.lights.new(name, "SUN")
        ld.energy = energy
        ld.color = color
        ld.angle = math.radians(angle_deg)
        lo = bpy.data.objects.new(name, ld)
        lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        scene.collection.objects.link(lo)

    _add_sun("KeySun",  (40.0,  16.0,  58.0), 3.7, (1.00, 0.98, 0.95), angle_deg=18.0)
    _add_sun("FillSun", (66.0, -12.0, 125.0), 1.45, (0.92, 0.95, 1.00), angle_deg=36.0)
    _add_sun("RimSun",  (34.0, -22.0, -60.0), 1.65, (0.96, 0.98, 1.00), angle_deg=22.0)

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
        print(f"[AT-ACT] Rendered {out_p}")

    # 1. Exact Full-Body 3/4 Hero Reference Camera matching uploaded_media_1798291119902.jpg!
    _shoot("atact_blender_34.png", (54.0, -45.0, 23.6), (0.0, 0.6, 17.5), lens=42.0, rx=1440, ry=1080)
    # 2. Tight Close-Up: Head + Glowing Visor + Cheek Guns + Sand-Ochre Cargo Pod + Cradle + Hip Drums
    _shoot("atact_blender_head_cargo.png", (31.0, -31.0, 29.2), (0.0, -5.2, 28.4), lens=48.0, rx=1280, ry=900)
    # 3. Tight Close-Up: Knee Drums, Shin Beams, Twin-Bolt Ankle Housing, Clevis Arms & 4-Toed Footpads
    _shoot("atact_blender_foot_ankle.png", (26.0, -16.0, 9.0), (0.6, 3.8, 6.2), lens=46.0, rx=1280, ry=900)
    # 4. Opposite Right-Rear 3/4 View
    _shoot("atact_blender_side_rear.png", (-50.0, 36.0, 23.5), (0.0, 1.5, 18.2), lens=44.0, rx=1280, ry=900)


def main():
    build_rigged_atact()
    render_studio_verification()
    print("ATACT_FILM_REF_AAA_DONE")


if __name__ == "__main__":
    main()
