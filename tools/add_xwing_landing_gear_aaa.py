# Film-reference AAA animated retractable 3-point landing gear builder
# for all 5 Omega Squadrons X-Wing GLBs:
#   - assets/og/xj_wing.glb
#   - assets/og/xwing_t70_poe.glb
#   - assets/og/xwing_t70_blue.glb
#   - assets/og/xwing_t70_orange.glb
#   - assets/fotg/x-wing.glb
#
# Strictly 7-bit ASCII.
#
# Run with:
#   blender --background --python tools/add_xwing_landing_gear_aaa.py

import os
import math
import json
import shutil
import numpy as np
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler

REPO_ROOT = r"C:\Users\roese\Documents\godot-squadrons"
SCRATCH_DIR = r"C:\Users\roese\.t3\userdata\providers\antigravity\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch\gear_v273"
BACKUP_DIR = os.path.join(SCRATCH_DIR, "backups")

# Exact per-ship engineering specs verified against closed-wing raycasts.
# Coordinate system: Blender Z-up (+X = Left/WingBottomLeft, -Y = Forward/Nose, +Z = Up)
# glTF Y-up mapping: gx = bx, gy = bz, gz = -by
SHIP_SPECS = [
    {
        "id": "xj_wing",
        "rel_path": os.path.join("assets", "og", "xj_wing.glb"),
        "family": "t65_xj",
        "export_image_format": "JPEG",
        "door_rgb": (0.89, 0.90, 0.92),
        "door_accent_rgb": (0.14, 0.36, 0.66),
        "door_grime": 0.10,
        "z_deck": -1.780,
        "front_pivot": (0.0, -3.42, -0.275),
        "front_foot_xy": (0.0, -3.48),
        "front_well": {"x0": -0.20, "x1": 0.20, "y0": -3.66, "y1": -2.74, "z_front": -0.332, "z_back": -0.370},
        "front_door_hinge": (0.20, -3.20, -0.352),
        "rear_pivot": (0.50, 2.76, -0.715),
        "rear_foot_xy": (0.74, 2.82),
        "rear_well": {"x_in": 0.24, "x_out": 0.66, "y0": 2.52, "y1": 3.56, "z_in": -0.856, "z_out": -0.726},
    },
    {
        "id": "x-wing",
        "rel_path": os.path.join("assets", "fotg", "x-wing.glb"),
        "family": "t65_xj",
        "export_image_format": "AUTO",
        "door_rgb": (0.76, 0.75, 0.72),
        "door_accent_rgb": (0.58, 0.16, 0.14),
        "door_grime": 0.26,
        "z_deck": -1.780,
        "front_pivot": (0.0, -3.42, -0.275),
        "front_foot_xy": (0.0, -3.48),
        "front_well": {"x0": -0.20, "x1": 0.20, "y0": -3.66, "y1": -2.74, "z_front": -0.332, "z_back": -0.370},
        "front_door_hinge": (0.20, -3.20, -0.352),
        "rear_pivot": (0.50, 2.76, -0.715),
        "rear_foot_xy": (0.74, 2.82),
        "rear_well": {"x_in": 0.24, "x_out": 0.66, "y0": 2.52, "y1": 3.56, "z_in": -0.856, "z_out": -0.726},
    },
    {
        "id": "xwing_t70_poe",
        "rel_path": os.path.join("assets", "og", "xwing_t70_poe.glb"),
        "family": "t70",
        "export_image_format": "AUTO",
        "door_rgb": (0.165, 0.180, 0.205),
        "door_accent_rgb": (0.82, 0.34, 0.10),
        "door_grime": 0.14,
        "z_deck": -1.620,
        "front_pivot": (0.0, -3.44, -0.275),
        "front_foot_xy": (0.0, -3.50),
        "front_well": {"x0": -0.19, "x1": 0.19, "y0": -3.66, "y1": -2.76, "z_front": -0.330, "z_back": -0.386},
        "front_door_hinge": (0.19, -3.21, -0.354),
        "rear_pivot": (0.42, 2.62, -0.725),
        "rear_foot_xy": (0.66, 2.68),
        "rear_well": {"x_in": 0.17, "x_out": 0.54, "y0": 2.40, "y1": 3.42, "z_in": -0.910, "z_out": -0.720},
    },
    {
        "id": "xwing_t70_blue",
        "rel_path": os.path.join("assets", "og", "xwing_t70_blue.glb"),
        "family": "t70",
        "export_image_format": "AUTO",
        "door_rgb": (0.80, 0.82, 0.84),
        "door_accent_rgb": (0.18, 0.36, 0.58),
        "door_grime": 0.18,
        "z_deck": -1.620,
        "front_pivot": (0.0, -3.44, -0.275),
        "front_foot_xy": (0.0, -3.50),
        "front_well": {"x0": -0.19, "x1": 0.19, "y0": -3.66, "y1": -2.76, "z_front": -0.330, "z_back": -0.386},
        "front_door_hinge": (0.19, -3.21, -0.354),
        "rear_pivot": (0.42, 2.62, -0.725),
        "rear_foot_xy": (0.66, 2.68),
        "rear_well": {"x_in": 0.17, "x_out": 0.54, "y0": 2.40, "y1": 3.42, "z_in": -0.910, "z_out": -0.720},
    },
    {
        "id": "xwing_t70_orange",
        "rel_path": os.path.join("assets", "og", "xwing_t70_orange.glb"),
        "family": "t70",
        "export_image_format": "AUTO",
        "door_rgb": (0.81, 0.81, 0.79),
        "door_accent_rgb": (0.80, 0.36, 0.11),
        "door_grime": 0.20,
        "z_deck": -1.620,
        "front_pivot": (0.0, -3.44, -0.275),
        "front_foot_xy": (0.0, -3.50),
        "front_well": {"x0": -0.19, "x1": 0.19, "y0": -3.66, "y1": -2.76, "z_front": -0.330, "z_back": -0.386},
        "front_door_hinge": (0.19, -3.21, -0.354),
        "rear_pivot": (0.42, 2.62, -0.725),
        "rear_foot_xy": (0.66, 2.68),
        "rear_well": {"x_in": 0.17, "x_out": 0.54, "y0": 2.40, "y1": 3.42, "z_in": -0.910, "z_out": -0.720},
    },
]


def reset_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def ensure_backup(rel_path):
    src = os.path.join(REPO_ROOT, rel_path)
    dst = os.path.join(BACKUP_DIR, os.path.basename(rel_path))
    os.makedirs(BACKUP_DIR, exist_ok=True)
    if not os.path.exists(dst):
        shutil.copy2(src, dst)
        print("BACKUP_CREATED:", dst)
    return dst, src


# ============================================================================
# PROCEDURAL PACKED PBR TEXTURE SYNTHESIS (512x512 Albedo / ORM / Normal)
# ============================================================================

def _tile_noise(h, w, seed, freqs=(8, 24, 64)):
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    amp = 1.0
    norm = 0.0
    for f in freqs:
        gh = max(2, h // f)
        gw = max(2, w // f)
        grid = rng.random((gh, gw), dtype=np.float32)
        ys = np.linspace(0, gh, h, endpoint=False)
        xs = np.linspace(0, gw, w, endpoint=False)
        y0 = np.floor(ys).astype(np.int32) % gh
        x0 = np.floor(xs).astype(np.int32) % gw
        y1 = (y0 + 1) % gh
        x1 = (x0 + 1) % gw
        ty = (ys - np.floor(ys))[:, None]
        tx = (xs - np.floor(xs))[None, :]
        ty = ty * ty * (3.0 - 2.0 * ty)
        tx = tx * tx * (3.0 - 2.0 * tx)
        v00 = grid[y0[:, None], x0[None, :]]
        v10 = grid[y0[:, None], x1[None, :]]
        v01 = grid[y1[:, None], x0[None, :]]
        v11 = grid[y1[:, None], x1[None, :]]
        interp = (v00 * (1.0 - tx) + v10 * tx) * (1.0 - ty) + (v01 * (1.0 - tx) + v11 * tx) * ty
        acc += interp * amp
        norm += amp
        amp *= 0.52
    return acc / max(1e-6, norm)


def _height_to_normal(height_map, strength=2.2):
    dx = (np.roll(height_map, -1, axis=1) - np.roll(height_map, 1, axis=1)) * 0.5 * strength
    dy = (np.roll(height_map, -1, axis=0) - np.roll(height_map, 1, axis=0)) * 0.5 * strength
    nx = -dx
    ny = -dy
    nz = np.ones_like(height_map)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    nx *= inv_len
    ny *= inv_len
    nz *= inv_len
    rgb = np.stack([nx * 0.5 + 0.5, ny * 0.5 + 0.5, nz * 0.5 + 0.5], axis=-1)
    return np.clip(rgb, 0.0, 1.0)


def _make_packed_image(name, rgb_arr, is_srgb=True, file_format="JPEG"):
    # CRITICAL for Blender 5.3: write pixels to disk via save() before pack()
    # so the packed buffer contains actual image bytes rather than an empty zero buffer!
    tex_tmp_dir = os.path.join(SCRATCH_DIR, "tex_tmp")
    os.makedirs(tex_tmp_dir, exist_ok=True)
    ext = ".jpg" if file_format == "JPEG" else ".png"
    tmp_path = os.path.join(tex_tmp_dir, f"{name}{ext}")

    h, w, _ = rgb_arr.shape
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(rgb_arr, 0.0, 1.0)
    # Note: Blender image.pixels expects linear values when saving sRGB images!
    # Convert sRGB values to linear so saved JPEG/PNG matches exact intended sRGB swatch!
    if is_srgb:
        c = rgba[:, :, :3]
        rgba[:, :, :3] = np.where(c <= 0.04045, c / 12.92, np.power((c + 0.055) / 1.055, 2.4))

    img = bpy.data.images.new(name=name, width=w, height=h, alpha=False)
    img.colorspace_settings.name = "sRGB" if is_srgb else "Non-Color"
    img.pixels.foreach_set(rgba.ravel())
    img.filepath_raw = tmp_path
    img.file_format = file_format
    img.save()
    img.reload()
    img.colorspace_settings.name = "sRGB" if is_srgb else "Non-Color"
    img.pack()
    return img


def _build_pbr_material(name, img_albedo, img_orm, img_normal, normal_strength=0.72):
    mat = bpy.data.materials.new(name=name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (500, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (180, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_bc = nt.nodes.new("ShaderNodeTexImage")
    tex_bc.location = (-360, 260)
    tex_bc.image = img_albedo
    nt.links.new(tex_bc.outputs["Color"], bsdf.inputs["Base Color"])

    tex_orm = nt.nodes.new("ShaderNodeTexImage")
    tex_orm.location = (-360, -20)
    tex_orm.image = img_orm
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-80, -20)
    nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    if img_normal is not None:
        tex_n = nt.nodes.new("ShaderNodeTexImage")
        tex_n.location = (-360, -320)
        tex_n.image = img_normal
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (-80, -320)
        nmap.inputs["Strength"].default_value = normal_strength
        nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def create_gear_materials(spec):
    sz = 512
    sid = spec["id"]
    n_base = _tile_noise(sz, sz, 101, (4, 12, 32, 96))
    n_fine = _tile_noise(sz, sz, 202, (2, 6, 18))
    rng = np.random.default_rng(303)
    brushed = rng.normal(0.0, 0.035, (sz, 1)).astype(np.float32) + _tile_noise(sz, sz, 404, (2, 8)) * 0.07
    brushed_h = np.repeat(rng.normal(0.0, 0.025, (1, sz)).astype(np.float32), sz, axis=0)

    yy, xx = np.mgrid[0:sz, 0:sz]
    seam = np.zeros((sz, sz), dtype=np.float32)
    for pos in (0, 128, 256, 384):
        seam = np.maximum(seam, (np.abs(yy - pos) <= 1).astype(np.float32))
        seam = np.maximum(seam, (np.abs(xx - pos) <= 1).astype(np.float32))
    rivets = np.zeros((sz, sz), dtype=np.float32)
    for gy in range(12, sz, 32):
        for gx in (10, 118, 138, 246, 266, 374, 394, 502):
            d2 = (yy - gy) ** 2 + (xx - gx) ** 2
            rivets = np.maximum(rivets, np.clip(1.0 - d2 / 7.5, 0.0, 1.0))

    # 1. GearMetal: readable weathered gunmetal-titanium alloy (metallic 0.78, roughness ~0.36)
    gm_h = n_base * 0.35 + n_fine * 0.25 + brushed * 0.50 - seam * 0.45 + rivets * 0.28
    edge_wear = np.clip((n_base - 0.55) * 2.1 + seam * 0.25, 0.0, 1.0)
    gm_r = 0.28 + 0.11 * n_base + 0.12 * edge_wear - 0.08 * seam
    gm_g = 0.30 + 0.11 * n_base + 0.12 * edge_wear - 0.08 * seam
    gm_b = 0.33 + 0.11 * n_base + 0.12 * edge_wear - 0.08 * seam
    gm_alb = np.stack([gm_r, gm_g, gm_b], axis=-1)
    gm_ao = np.clip(1.0 - seam * 0.32 - (1.0 - n_base) * 0.12, 0.50, 1.0)
    gm_rough = np.clip(0.35 + 0.10 * (1.0 - n_base) + 0.12 * seam - 0.08 * edge_wear + brushed * 0.20, 0.24, 0.56)
    gm_met = np.clip(0.76 + 0.08 * edge_wear - 0.16 * seam, 0.58, 0.86)
    gm_orm = np.stack([gm_ao, gm_rough, gm_met], axis=-1)
    gm_norm = _height_to_normal(gm_h, 2.0)

    mat_metal = _build_pbr_material(
        "GearMetal",
        _make_packed_image(f"{sid}_GearMetal_BC", gm_alb, True, "JPEG"),
        _make_packed_image(f"{sid}_GearMetal_ORM", gm_orm, False, "PNG"),
        _make_packed_image(f"{sid}_GearMetal_N", gm_norm, False, "PNG"),
        normal_strength=0.68,
    )

    # 2. GearChrome: bright brushed hydraulic chrome oleo (metallic 0.94, roughness ~0.16)
    # Brushed satin-chrome reads bright gleaming silver even in hangar shadow!
    ch_h = brushed_h * 0.40 + n_fine * 0.08
    ch_alb = np.ones((sz, sz, 3), dtype=np.float32) * np.array([0.92, 0.94, 0.97], dtype=np.float32)
    ch_alb *= (0.95 + 0.06 * n_fine[:, :, None])
    ch_ao = np.ones((sz, sz), dtype=np.float32)
    ch_rough = np.clip(0.14 + 0.05 * n_fine + np.abs(brushed_h) * 0.55, 0.11, 0.22)
    ch_met = np.full((sz, sz), 0.92, dtype=np.float32)
    ch_orm = np.stack([ch_ao, ch_rough, ch_met], axis=-1)
    ch_norm = _height_to_normal(ch_h, 0.85)

    mat_chrome = _build_pbr_material(
        "GearChrome",
        _make_packed_image(f"{sid}_GearChrome_BC", ch_alb, True, "JPEG"),
        _make_packed_image(f"{sid}_GearChrome_ORM", ch_orm, False, "PNG"),
        _make_packed_image(f"{sid}_GearChrome_N", ch_norm, False, "PNG"),
        normal_strength=0.25,
    )

    # 3. GearDoorPaint: hull-matched painted exterior armor with subtle weathering & rivets
    br, bg, bb = spec["door_rgb"]
    ar, ag, ab = spec["door_accent_rgb"]
    grime = spec["door_grime"]
    dp_h = n_base * 0.20 + n_fine * 0.10 - seam * 0.55 + rivets * 0.26
    grime_mask = np.clip((1.0 - n_base) * 1.10 + seam * 0.50, 0.0, 1.0) * grime
    chip = np.clip((n_fine - 0.78) * 4.2 * (seam * 0.8 + 0.20), 0.0, 1.0)
    # Subtle aerospace warning / squadron accent edge band along one strip of tile
    stripe = ((xx >= 42) & (xx <= 66)).astype(np.float32) * 0.85
    base_r = br * (1.0 - stripe) + ar * stripe
    base_g = bg * (1.0 - stripe) + ag * stripe
    base_b = bb * (1.0 - stripe) + ab * stripe
    dp_r = base_r * (1.0 - grime_mask * 0.48) * (1.0 - chip) + 0.50 * chip
    dp_g = base_g * (1.0 - grime_mask * 0.50) * (1.0 - chip) + 0.52 * chip
    dp_b = base_b * (1.0 - grime_mask * 0.54) * (1.0 - chip) + 0.55 * chip
    dp_alb = np.stack([dp_r, dp_g, dp_b], axis=-1)
    dp_ao = np.clip(1.0 - seam * 0.30 - grime_mask * 0.22, 0.55, 1.0)
    dp_rough = np.clip(0.42 + 0.16 * grime_mask - 0.18 * chip + 0.05 * n_fine, 0.24, 0.68)
    dp_met = np.clip(0.08 + 0.68 * chip, 0.06, 0.80)
    dp_orm = np.stack([dp_ao, dp_rough, dp_met], axis=-1)
    dp_norm = _height_to_normal(dp_h, 1.7)

    mat_door = _build_pbr_material(
        "GearDoorPaint",
        _make_packed_image(f"{sid}_GearDoorPaint_BC", dp_alb, True, "JPEG"),
        _make_packed_image(f"{sid}_GearDoorPaint_ORM", dp_orm, False, "PNG"),
        _make_packed_image(f"{sid}_GearDoorPaint_N", dp_norm, False, "PNG"),
        normal_strength=0.60,
    )

    # 4. GearWellDark: dark recessed mechanical bay shadow alloy
    wd_alb = np.stack([
        0.075 + 0.035 * n_base - 0.02 * seam,
        0.082 + 0.035 * n_base - 0.02 * seam,
        0.095 + 0.040 * n_base - 0.02 * seam,
    ], axis=-1)
    wd_orm = np.stack([
        np.clip(0.85 - seam * 0.3, 0.45, 1.0),
        np.clip(0.52 + 0.12 * n_fine, 0.40, 0.68),
        np.full((sz, sz), 0.62, dtype=np.float32),
    ], axis=-1)
    mat_well = _build_pbr_material(
        "GearWellDark",
        _make_packed_image(f"{sid}_GearWellDark_BC", wd_alb, True, "JPEG"),
        _make_packed_image(f"{sid}_GearWellDark_ORM", wd_orm, False, "PNG"),
        None,
        normal_strength=0.0,
    )

    # 5. GearTread: rugged heavy dark charcoal rubber/steel landing pad tread
    tr_alb = np.stack([
        0.11 + 0.045 * n_fine,
        0.115 + 0.045 * n_fine,
        0.125 + 0.048 * n_fine,
    ], axis=-1)
    tr_orm = np.stack([
        np.clip(0.90 - 0.15 * (1.0 - n_fine), 0.6, 1.0),
        np.clip(0.72 + 0.10 * n_fine, 0.60, 0.84),
        np.full((sz, sz), 0.25, dtype=np.float32),
    ], axis=-1)
    mat_tread = _build_pbr_material(
        "GearTread",
        _make_packed_image(f"{sid}_GearTread_BC", tr_alb, True, "JPEG"),
        _make_packed_image(f"{sid}_GearTread_ORM", tr_orm, False, "PNG"),
        None,
        normal_strength=0.0,
    )

    return {
        "metal": mat_metal,
        "chrome": mat_chrome,
        "door": mat_door,
        "well": mat_well,
        "tread": mat_tread,
    }


# ============================================================================
# BMESH AEROSPACE HARD-SURFACE GEOMETRY HELPERS (COMPACT ~8K-9.5K TRIS BUDGET)
# ============================================================================

def _mat_index_list():
    return ["metal", "chrome", "door", "well", "tread"]


def _align_matrix(p0, p1):
    p0 = Vector(p0)
    p1 = Vector(p1)
    vec = p1 - p0
    length = vec.length
    if length < 1e-6:
        return Matrix.Translation(p0), 0.0
    z_axis = vec.normalized()
    ref = Vector((1.0, 0.0, 0.0)) if abs(z_axis.x) < 0.9 else Vector((0.0, 1.0, 0.0))
    x_axis = ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    rot = Matrix((
        (x_axis.x, y_axis.x, z_axis.x, 0.0),
        (x_axis.y, y_axis.y, z_axis.y, 0.0),
        (x_axis.z, y_axis.z, z_axis.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    return Matrix.Translation(p0) @ rot, length


def add_cylinder_between(bm, p0, p1, r0, r1=None, segs=24, mat_idx=0, cap_ends=True, bevel_caps=0.0):
    if r1 is None:
        r1 = r0
    xf, length = _align_matrix(p0, p1)
    if length < 1e-5:
        return
    if bevel_caps > 0.0 and length > 3.0 * bevel_caps:
        rings_z = [
            (0.0, max(1e-4, r0 - bevel_caps)),
            (bevel_caps, r0),
            (length - bevel_caps, r1),
            (length, max(1e-4, r1 - bevel_caps)),
        ]
    else:
        rings_z = [(0.0, r0), (length, r1)]

    ring_verts = []
    for rz, rr in rings_z:
        rv = []
        for i in range(segs):
            ang = 2.0 * math.pi * i / float(segs)
            co = xf @ Vector((rr * math.cos(ang), rr * math.sin(ang), rz))
            rv.append(bm.verts.new(co))
        ring_verts.append(rv)

    for ri in range(len(ring_verts) - 1):
        a = ring_verts[ri]
        b = ring_verts[ri + 1]
        is_bevel_band = (bevel_caps > 0.0 and (ri == 0 or ri == len(ring_verts) - 2))
        for i in range(segs):
            j = (i + 1) % segs
            f = bm.faces.new((a[i], a[j], b[j], b[i]))
            f.material_index = mat_idx
            f.smooth = not is_bevel_band

    if cap_ends:
        f0 = bm.faces.new(list(reversed(ring_verts[0])))
        f0.material_index = mat_idx
        f0.smooth = False
        f1 = bm.faces.new(ring_verts[-1])
        f1.material_index = mat_idx
        f1.smooth = False


def add_collar_ring(bm, p0, p1, t_frac, r_outer, width, bevel=0.007, segs=24, mat_idx=0):
    p0 = Vector(p0)
    p1 = Vector(p1)
    d = (p1 - p0).normalized()
    ctr = p0.lerp(p1, t_frac)
    add_cylinder_between(
        bm,
        ctr - d * (width * 0.5),
        ctr + d * (width * 0.5),
        r_outer,
        r_outer,
        segs=segs,
        mat_idx=mat_idx,
        cap_ends=True,
        bevel_caps=min(bevel, width * 0.26) if bevel > 0.0 else 0.0,
    )


def add_beveled_box(bm, center, size, rot_euler=(0.0, 0.0, 0.0), bevel=0.008, mat_idx=0):
    sx, sy, sz = size
    m = Matrix.Translation(Vector(center)) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    for v in verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    if bevel > 0.0:
        max_b = min(sx, sy, sz) * 0.36
        b_amt = min(bevel, max_b)
        edges = list({e for v in verts for e in v.link_edges})
        b_ret = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=b_amt,
            offset_type="OFFSET",
            segments=1,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        all_verts = [v for v in b_ret["verts"] if v.is_valid]
    else:
        all_verts = verts

    faces = list({f for v in all_verts for f in v.link_faces if f.is_valid})
    for v in all_verts:
        v.co = m @ v.co
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
    return faces


def add_beveled_beam_between(bm, p0, p1, wx, wy, bevel=0.007, mat_idx=0):
    xf, length = _align_matrix(p0, p1)
    if length < 1e-5:
        return
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    for v in verts:
        v.co.x *= wx
        v.co.y *= wy
        v.co.z = (v.co.z + 0.5) * length
    if bevel > 0.0:
        b_amt = min(bevel, min(wx, wy, length) * 0.34)
        edges = list({e for v in verts for e in v.link_edges})
        b_ret = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=b_amt,
            offset_type="OFFSET",
            segments=1,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        all_verts = [v for v in b_ret["verts"] if v.is_valid]
    else:
        all_verts = verts
    faces = list({f for v in all_verts for f in v.link_faces if f.is_valid})
    for v in all_verts:
        v.co = xf @ v.co
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False


def add_curved_hose(bm, ctrl_pts, radius=0.011, segs=12, mat_idx=0):
    pts = [Vector(p) for p in ctrl_pts]
    if len(pts) < 2:
        return
    rings = []
    prev_x = None
    for idx, p in enumerate(pts):
        if idx == 0:
            tang = (pts[1] - pts[0]).normalized()
        elif idx == len(pts) - 1:
            tang = (pts[-1] - pts[-2]).normalized()
        else:
            tang = (pts[idx + 1] - pts[idx - 1]).normalized()
        if prev_x is None:
            ref = Vector((1.0, 0.0, 0.0)) if abs(tang.x) < 0.9 else Vector((0.0, 1.0, 0.0))
            x_ax = ref.cross(tang).normalized()
        else:
            x_ax = prev_x - tang * prev_x.dot(tang)
            if x_ax.length < 1e-5:
                ref = Vector((1.0, 0.0, 0.0)) if abs(tang.x) < 0.9 else Vector((0.0, 1.0, 0.0))
                x_ax = ref.cross(tang).normalized()
            else:
                x_ax.normalize()
        y_ax = tang.cross(x_ax).normalized()
        prev_x = x_ax
        rv = []
        for s in range(segs):
            ang = 2.0 * math.pi * s / float(segs)
            co = p + (x_ax * math.cos(ang) + y_ax * math.sin(ang)) * radius
            rv.append(bm.verts.new(co))
        rings.append(rv)
    for ri in range(len(rings) - 1):
        a, b = rings[ri], rings[ri + 1]
        for s in range(segs):
            s2 = (s + 1) % segs
            f = bm.faces.new((a[s], a[s2], b[s2], b[s]))
            f.material_index = mat_idx
            f.smooth = True
    f0 = bm.faces.new(list(reversed(rings[0])))
    f0.material_index = mat_idx
    f1 = bm.faces.new(rings[-1])
    f1.material_index = mat_idx


def add_star_wars_footpad(bm, center_xy, z_bottom, w_front, w_back, length, height=0.088, is_front=False):
    # Iconic Star Wars Incom X-Wing armored trapezoidal ski-footpad:
    # - Bottom contact tread ribs sit STRICTLY at z_bottom!
    # - Sculpted heavy 3-tier chamfered armor ski hull, upturned front toe-bevel,
    #   dorsal spine ribs, ankle saddle plate, and twin heavy beveled ankle clevis brackets!
    cx, cy = center_xy
    tread_h = 0.016
    z_sole = z_bottom + tread_h
    z_mid = z_sole + height * 0.44
    z_top = z_sole + height

    y_f = cy - length * 0.55
    y_f_toe = cy - length * 0.39
    y_b_heel = cy + length * 0.37
    y_b = cy + length * 0.45

    wf_b = w_front * 0.50
    wb_b = w_back * 0.50
    wf_t = w_front * 0.37
    wb_t = w_back * 0.38

    r0 = [
        bm.verts.new((cx - wf_b * 0.85, y_f, z_sole + 0.032)),
        bm.verts.new((cx + wf_b * 0.85, y_f, z_sole + 0.032)),
        bm.verts.new((cx + wf_b, y_f_toe, z_sole)),
        bm.verts.new((cx + wb_b, y_b_heel, z_sole)),
        bm.verts.new((cx + wb_b * 0.88, y_b, z_sole + 0.020)),
        bm.verts.new((cx - wb_b * 0.88, y_b, z_sole + 0.020)),
        bm.verts.new((cx - wb_b, y_b_heel, z_sole)),
        bm.verts.new((cx - wf_b, y_f_toe, z_sole)),
    ]
    r1 = [
        bm.verts.new((cx - wf_b * 0.84, y_f - 0.014, z_mid + 0.016)),
        bm.verts.new((cx + wf_b * 0.84, y_f - 0.014, z_mid + 0.016)),
        bm.verts.new((cx + wf_b * 1.03, y_f_toe, z_mid)),
        bm.verts.new((cx + wb_b * 1.03, y_b_heel, z_mid)),
        bm.verts.new((cx + wb_b * 0.88, y_b + 0.012, z_mid + 0.010)),
        bm.verts.new((cx - wb_b * 0.88, y_b + 0.012, z_mid + 0.010)),
        bm.verts.new((cx - wb_b * 1.03, y_b_heel, z_mid)),
        bm.verts.new((cx - wf_b * 1.03, y_f_toe, z_mid)),
    ]
    r2 = [
        bm.verts.new((cx - wf_t * 0.84, y_f + 0.036, z_top)),
        bm.verts.new((cx + wf_t * 0.84, y_f + 0.036, z_top)),
        bm.verts.new((cx + wf_t, y_f_toe + 0.026, z_top)),
        bm.verts.new((cx + wb_t, y_b_heel - 0.022, z_top)),
        bm.verts.new((cx + wb_t * 0.86, y_b - 0.026, z_top)),
        bm.verts.new((cx - wb_t * 0.86, y_b - 0.026, z_top)),
        bm.verts.new((cx - wb_t, y_b_heel - 0.022, z_top)),
        bm.verts.new((cx - wf_t, y_f_toe + 0.026, z_top)),
    ]

    for ring_a, ring_b in ((r0, r1), (r1, r2)):
        for i in range(8):
            j = (i + 1) % 8
            f = bm.faces.new((ring_a[i], ring_a[j], ring_b[j], ring_b[i]))
            f.material_index = 0
            f.smooth = False

    f_bot = bm.faces.new(list(reversed(r0)))
    f_bot.material_index = 4
    f_bot.smooth = False
    f_top = bm.faces.new(r2)
    f_top.material_index = 0
    f_top.smooth = False

    # 5 Heavy anti-slip transverse tread ribs resting DEAD FLAT at z_bottom!
    n_ribs = 5
    y_rib_0 = y_f_toe + 0.035
    y_rib_1 = y_b_heel - 0.035
    for k in range(n_ribs):
        t = k / float(max(1, n_ribs - 1))
        ry = y_rib_0 + (y_rib_1 - y_rib_0) * t
        half_w = (wf_b * (1.0 - t) + wb_b * t) * 0.88
        add_beveled_box(
            bm,
            (cx, ry, z_bottom + tread_h * 0.5),
            (half_w * 2.0, 0.048, tread_h),
            bevel=0.0,
            mat_idx=4,
        )

    # Raised armored central saddle plate & dorsal gusset ribs
    add_beveled_box(
        bm,
        (cx, cy + 0.01, z_top + 0.016),
        (w_back * 0.60, length * 0.54, 0.032),
        bevel=0.008,
        mat_idx=0,
    )
    for sx in (-1.0, 1.0):
        add_beveled_beam_between(
            bm,
            (cx + sx * w_front * 0.24, y_f_toe + 0.04, z_top + 0.018),
            (cx + sx * w_back * 0.30, y_b_heel - 0.04, z_top + 0.018),
            0.036,
            0.030,
            bevel=0.0,
            mat_idx=0,
        )

    # Twin heavy beveled ankle clevis brackets + chrome horizontal ankle pin!
    ankle_z = z_top + 0.095
    clevis_sep = 0.072 if not is_front else 0.060
    for sx in (-1.0, 1.0):
        add_beveled_box(
            bm,
            (cx + sx * clevis_sep, cy + 0.01, z_top + 0.072),
            (0.038, 0.165, 0.125),
            bevel=0.007,
            mat_idx=0,
        )
    add_cylinder_between(
        bm,
        (cx - clevis_sep - 0.036, cy + 0.01, ankle_z),
        (cx + clevis_sep + 0.036, cy + 0.01, ankle_z),
        0.028,
        0.028,
        segs=24,
        mat_idx=1,
        bevel_caps=0.0,
    )
    add_cylinder_between(
        bm,
        (cx - clevis_sep + 0.018, cy + 0.01, ankle_z),
        (cx + clevis_sep - 0.018, cy + 0.01, ankle_z),
        0.048,
        0.048,
        segs=24,
        mat_idx=0,
        bevel_caps=0.0,
    )
    return Vector((cx, cy + 0.01, ankle_z))


def _box_project_uvs(bm, scale=1.4):
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            co = lp.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * scale, co.y * scale
            elif ax >= ay:
                u, v = co.y * scale, co.z * scale
            else:
                u, v = co.x * scale, co.z * scale
            lp[uv_layer].uv = (u, v)


def _finalize_mesh_object(name, bm, mat_dict, parent_obj, world_loc):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    _box_project_uvs(bm, scale=1.4)
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    for mk in _mat_index_list():
        mesh.materials.append(mat_dict[mk])
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.parent = parent_obj
    obj.location = Vector(world_loc)
    obj.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
    obj.scale = Vector((1.0, 1.0, 1.0))
    bpy.context.scene.collection.objects.link(obj)
    return obj


# ============================================================================
# STRUT, DOOR, AND WHEEL WELL BUILDERS
# ============================================================================

def build_front_strut(spec, mat_dict, parent_obj):
    piv = Vector(spec["front_pivot"])
    fx, fy = spec["front_foot_xy"]
    z_deck = spec["z_deck"]
    local_foot_xy = (fx - piv.x, fy - piv.y)
    local_z_bottom = z_deck - piv.z

    bm = bmesh.new()

    # 1. Iconic Armored Nose Ski Footpad resting DEAD FLAT at local_z_bottom!
    ankle_pt = add_star_wars_footpad(
        bm,
        center_xy=local_foot_xy,
        z_bottom=local_z_bottom,
        w_front=0.30,
        w_back=0.40,
        length=0.72,
        height=0.084,
        is_front=True,
    )

    top_pt = Vector((0.0, 0.0, 0.0))
    mid_pt = top_pt.lerp(ankle_pt, 0.56)
    seal_pt = top_pt.lerp(ankle_pt, 0.62)

    # 2. Upper Trunnion Yoke & Chrome Hinge Cross-Axle (at local 0,0,0)
    add_cylinder_between(bm, (-0.165, 0.0, 0.0), (0.165, 0.0, 0.0), 0.032, 0.032, segs=24, mat_idx=1)
    add_cylinder_between(bm, (-0.115, 0.0, 0.0), (0.115, 0.0, 0.0), 0.058, 0.058, segs=24, mat_idx=0)
    for sx in (-1.0, 1.0):
        add_beveled_box(bm, (sx * 0.135, 0.0, -0.025), (0.036, 0.140, 0.125), bevel=0.007, mat_idx=0)

    # 3. Main Tapered Armored Upper Oleo Cylinder Barrel (24-seg)
    add_cylinder_between(bm, top_pt, seal_pt, 0.078, 0.068, segs=24, mat_idx=0, bevel_caps=0.008)
    for tf, rr, wd in ((0.16, 0.095, 0.052), (0.50, 0.090, 0.056), (0.94, 0.088, 0.062)):
        add_collar_ring(bm, top_pt, seal_pt, tf, rr, wd, bevel=0.0, segs=24, mat_idx=0)
    add_collar_ring(bm, top_pt, seal_pt, 0.995, 0.064, 0.026, bevel=0.0, segs=24, mat_idx=1)

    # Chunky sculpted forward armored fairing shroud (unmistakable Star Wars leg profile!)
    add_beveled_beam_between(
        bm,
        top_pt + Vector((0.0, -0.068, -0.04)),
        mid_pt + Vector((0.0, -0.050, 0.04)),
        0.125,
        0.064,
        bevel=0.012,
        mat_idx=0,
    )
    for sx in (-1.0, 1.0):
        add_beveled_beam_between(
            bm,
            top_pt + Vector((sx * 0.072, -0.015, -0.06)),
            top_pt.lerp(seal_pt, 0.72) + Vector((sx * 0.062, -0.010, 0.0)),
            0.030,
            0.098,
            bevel=0.0,
            mat_idx=0,
        )

    # 4. Bright Brushed Chrome Hydraulic Oleo Piston Rod (24-seg!)
    add_cylinder_between(bm, seal_pt + Vector((0.0, 0.0, 0.03)), ankle_pt, 0.050, 0.050, segs=24, mat_idx=1)
    add_cylinder_between(bm, ankle_pt + Vector((0.0, 0.0, 0.11)), ankle_pt + Vector((0.0, 0.0, 0.02)), 0.064, 0.068, segs=24, mat_idx=0)

    # 5. Articulated Scissor Torque Links (aft apex knee with chrome pin)
    tq_top = seal_pt + Vector((0.0, 0.078, 0.025))
    tq_bot = ankle_pt + Vector((0.0, 0.068, 0.072))
    tq_knee = tq_top.lerp(tq_bot, 0.50) + Vector((0.0, 0.145, 0.0))
    add_beveled_box(bm, (0.0, tq_top.y - 0.026, tq_top.z), (0.076, 0.072, 0.048), bevel=0.0, mat_idx=0)
    add_beveled_box(bm, (0.0, tq_bot.y - 0.026, tq_bot.z), (0.076, 0.072, 0.048), bevel=0.0, mat_idx=0)
    for sx in (-1.0, 1.0):
        add_beveled_beam_between(bm, tq_top + Vector((sx * 0.026, 0, 0)), tq_knee + Vector((sx * 0.022, 0, 0)), 0.022, 0.038, bevel=0.0, mat_idx=0)
        add_beveled_beam_between(bm, tq_bot + Vector((sx * 0.026, 0, 0)), tq_knee + Vector((sx * 0.022, 0, 0)), 0.022, 0.038, bevel=0.0, mat_idx=0)
    add_cylinder_between(bm, tq_knee + Vector((-0.048, 0, 0)), tq_knee + Vector((0.048, 0, 0)), 0.020, 0.020, segs=24, mat_idx=1)

    # 6. Angled Rear Folding Drag-Brace Strut + Folding Knuckle + Hydraulic Retraction Actuator!
    db_bot = top_pt.lerp(seal_pt, 0.62) + Vector((0.0, 0.072, 0.0))
    db_top = Vector((0.0, 0.44, -0.025))
    db_mid = db_bot.lerp(db_top, 0.52) + Vector((0.0, 0.038, 0.0))
    for sx in (-1.0, 1.0):
        add_beveled_beam_between(bm, db_bot + Vector((sx * 0.036, 0, 0)), db_mid + Vector((sx * 0.032, 0, 0)), 0.024, 0.042, bevel=0.0, mat_idx=0)
        add_beveled_beam_between(bm, db_mid + Vector((sx * 0.030, 0, 0)), db_top + Vector((sx * 0.044, 0, 0)), 0.024, 0.040, bevel=0.0, mat_idx=0)
    add_cylinder_between(bm, db_mid + Vector((-0.058, 0, 0)), db_mid + Vector((0.058, 0, 0)), 0.024, 0.024, segs=24, mat_idx=1)
    add_cylinder_between(bm, db_top + Vector((-0.074, 0, 0)), db_top + Vector((0.074, 0, 0)), 0.024, 0.024, segs=24, mat_idx=1)
    # Parallel hydraulic actuator cylinder + chrome piston shaft
    act_top = Vector((0.0, 0.29, -0.015))
    act_mid = act_top.lerp(db_mid, 0.55)
    add_cylinder_between(bm, act_top, act_mid, 0.028, 0.028, segs=24, mat_idx=0)
    add_cylinder_between(bm, act_mid, db_mid, 0.015, 0.015, segs=24, mat_idx=1)

    # 7. Hydraulic Flex Hoses cleanly routed into upper collar and lower seal block
    hose_pts = [
        top_pt + Vector((0.068, 0.032, -0.06)),
        top_pt.lerp(seal_pt, 0.35) + Vector((0.088, 0.042, 0.0)),
        top_pt.lerp(seal_pt, 0.72) + Vector((0.086, 0.045, 0.0)),
        seal_pt + Vector((0.064, 0.036, 0.04)),
    ]
    add_curved_hose(bm, hose_pts, radius=0.011, segs=12, mat_idx=0)
    hose_pts2 = [Vector((-p.x, p.y, p.z)) for p in hose_pts]
    add_curved_hose(bm, hose_pts2, radius=0.0095, segs=12, mat_idx=1)

    return _finalize_mesh_object("GearStrutFront", bm, mat_dict, parent_obj, piv)


def build_rear_strut(spec, mat_dict, parent_obj, side_sign):
    name = "GearStrutLeft" if side_sign > 0 else "GearStrutRight"
    rp = spec["rear_pivot"]
    rf = spec["rear_foot_xy"]
    piv = Vector((rp[0] * side_sign, rp[1], rp[2]))
    foot_w_x = rf[0] * side_sign
    foot_w_y = rf[1]
    z_deck = spec["z_deck"]

    local_foot_xy = (foot_w_x - piv.x, foot_w_y - piv.y)
    local_z_bottom = z_deck - piv.z

    bm = bmesh.new()

    is_t70 = (spec["family"] == "t70")
    pad_wf = 0.40 if not is_t70 else 0.36
    pad_wb = 0.48 if not is_t70 else 0.44
    pad_len = 0.80 if not is_t70 else 0.74
    ankle_pt = add_star_wars_footpad(
        bm,
        center_xy=local_foot_xy,
        z_bottom=local_z_bottom,
        w_front=pad_wf,
        w_back=pad_wb,
        length=pad_len,
        height=0.090,
        is_front=False,
    )

    top_pt = Vector((0.0, 0.0, 0.0))
    seal_pt = top_pt.lerp(ankle_pt, 0.56)
    mid_pt = top_pt.lerp(ankle_pt, 0.42)
    s = side_sign

    # 2. Heavy Upper Trunnion Bulkhead Mount & Chrome Hinge Axle (at local 0,0,0)
    add_cylinder_between(bm, (-0.175, 0.0, 0.0), (0.175, 0.0, 0.0), 0.036, 0.036, segs=24, mat_idx=1)
    add_cylinder_between(bm, (-0.125, 0.0, 0.0), (0.125, 0.0, 0.0), 0.066, 0.066, segs=24, mat_idx=0)
    for sx in (-1.0, 1.0):
        add_beveled_box(bm, (sx * 0.145, 0.0, -0.025), (0.038, 0.155, 0.135), bevel=0.007, mat_idx=0)

    # 3. Heavy Armored Main Upper Oleo Barrel (24-seg) + Sculpted Outer Armor Fairing
    add_cylinder_between(bm, top_pt, seal_pt, 0.088, 0.078, segs=24, mat_idx=0, bevel_caps=0.009)
    for tf, rr, wd in ((0.16, 0.106, 0.056), (0.50, 0.100, 0.060), (0.93, 0.098, 0.064)):
        add_collar_ring(bm, top_pt, seal_pt, tf, rr, wd, bevel=0.0, segs=24, mat_idx=0)
    add_collar_ring(bm, top_pt, seal_pt, 0.995, 0.074, 0.028, bevel=0.0, segs=24, mat_idx=1)

    add_beveled_beam_between(
        bm,
        top_pt + Vector((s * 0.044, -0.062, -0.04)),
        seal_pt + Vector((s * 0.038, -0.054, 0.05)),
        0.132,
        0.066,
        bevel=0.012,
        mat_idx=0,
    )
    add_beveled_beam_between(
        bm,
        top_pt + Vector((s * 0.082, 0.008, -0.05)),
        seal_pt + Vector((s * 0.072, 0.008, 0.05)),
        0.038,
        0.118,
        bevel=0.0,
        mat_idx=0,
    )

    # 4. Heavy Brushed Chrome Telescopic Oleo Piston Cylinder (24-seg!)
    add_cylinder_between(bm, seal_pt + Vector((0.0, 0.0, 0.03)), ankle_pt, 0.058, 0.058, segs=24, mat_idx=1)
    add_cylinder_between(bm, ankle_pt + Vector((0.0, 0.0, 0.11)), ankle_pt + Vector((0.0, 0.0, 0.02)), 0.074, 0.078, segs=24, mat_idx=0)

    # 5. Aft Scissor Torque Link Arms + Chrome Knee Pin
    tq_top = seal_pt + Vector((0.0, 0.088, 0.020))
    tq_bot = ankle_pt + Vector((0.0, 0.078, 0.070))
    tq_knee = tq_top.lerp(tq_bot, 0.50) + Vector((0.0, 0.150, 0.0))
    add_beveled_box(bm, (tq_top.x, tq_top.y - 0.028, tq_top.z), (0.088, 0.080, 0.050), bevel=0.0, mat_idx=0)
    add_beveled_box(bm, (tq_bot.x, tq_bot.y - 0.028, tq_bot.z), (0.088, 0.080, 0.050), bevel=0.0, mat_idx=0)
    for sx in (-1.0, 1.0):
        add_beveled_beam_between(bm, tq_top + Vector((sx * 0.030, 0, 0)), tq_knee + Vector((sx * 0.026, 0, 0)), 0.024, 0.040, bevel=0.0, mat_idx=0)
        add_beveled_beam_between(bm, tq_bot + Vector((sx * 0.030, 0, 0)), tq_knee + Vector((sx * 0.026, 0, 0)), 0.024, 0.040, bevel=0.0, mat_idx=0)
    add_cylinder_between(bm, tq_knee + Vector((-0.054, 0, 0)), tq_knee + Vector((0.054, 0, 0)), 0.022, 0.022, segs=24, mat_idx=1)

    # 6. Angled Aft-Inboard Stabilization Drag-Brace Strut + Side Stay!
    db_bot = mid_pt + Vector((-s * 0.02, 0.080, 0.0))
    db_top = Vector((-s * 0.06, 0.42, -0.02))
    db_mid = db_bot.lerp(db_top, 0.50) + Vector((0.0, 0.035, 0.0))
    for sx in (-1.0, 1.0):
        add_beveled_beam_between(bm, db_bot + Vector((sx * 0.038, 0, 0)), db_mid + Vector((sx * 0.034, 0, 0)), 0.026, 0.044, bevel=0.0, mat_idx=0)
        add_beveled_beam_between(bm, db_mid + Vector((sx * 0.032, 0, 0)), db_top + Vector((sx * 0.044, 0, 0)), 0.026, 0.042, bevel=0.0, mat_idx=0)
    add_cylinder_between(bm, db_mid + Vector((-0.060, 0, 0)), db_mid + Vector((0.060, 0, 0)), 0.024, 0.024, segs=24, mat_idx=1)
    add_cylinder_between(bm, db_top + Vector((-0.074, 0, 0)), db_top + Vector((0.074, 0, 0)), 0.024, 0.024, segs=24, mat_idx=1)

    side_top = Vector((-s * 0.14, 0.02, -0.03))
    side_bot = seal_pt + Vector((-s * 0.072, 0.0, 0.06))
    side_mid = side_top.lerp(side_bot, 0.55)
    add_cylinder_between(bm, side_top, side_mid, 0.028, 0.026, segs=24, mat_idx=0)
    add_cylinder_between(bm, side_mid, side_bot, 0.017, 0.017, segs=24, mat_idx=1)

    # 7. Twin Hydraulic Brake/Actuator Lines along inboard face of upper barrel
    for y_off, rad, m_i in [(-0.026, 0.012, 0), (0.024, 0.010, 1)]:
        pts = [
            Vector((-s * 0.084, y_off, -0.05)),
            top_pt.lerp(seal_pt, 0.45) + Vector((-s * 0.102, y_off, 0.0)),
            seal_pt + Vector((-s * 0.082, y_off, 0.02)),
        ]
        add_curved_hose(bm, pts, radius=rad, segs=12, mat_idx=m_i)

    return _finalize_mesh_object(name, bm, mat_dict, parent_obj, piv)


def _build_hinged_door_mesh(name, hinge_world, length_y, width_span, closed_dir_xz, open_angle_rad, mat_dict, parent_obj):
    cx, cz = closed_dir_xz
    clen = math.hypot(cx, cz)
    cx /= clen
    cz /= clen
    ca = math.cos(open_angle_rad)
    sa = math.sin(open_angle_rad)
    ux = cx * ca - cz * sa
    uz = cx * sa + cz * ca
    nx_c, nz_c = -cz, cx
    if nz_c > 0.0:
        nx_c, nz_c = cz, -cx
    nx = nx_c * ca - nz_c * sa
    nz = nx_c * sa + nz_c * ca

    u_vec = Vector((ux, 0.0, uz))
    v_vec = Vector((0.0, 1.0, 0.0))
    w_vec = Vector((nx, 0.0, nz))

    def local_pt(u, v, w):
        return u_vec * u + v_vec * v + w_vec * w

    bm = bmesh.new()

    def add_door_box(u0, u1, v0, v1, w0, w1, bevel=0.005, mat_idx=2):
        du = abs(u1 - u0)
        dv = abs(v1 - v0)
        dw = abs(w1 - w0)
        um = 0.5 * (u0 + u1)
        vm = 0.5 * (v0 + v1)
        wm = 0.5 * (w0 + w1)
        ret = bmesh.ops.create_cube(bm, size=1.0)
        verts = ret["verts"]
        for v in verts:
            v.co.x *= du
            v.co.y *= dv
            v.co.z *= dw
        if bevel > 0.0:
            b_amt = min(bevel, min(du, dv, dw) * 0.35)
            edges = list({e for v in verts for e in v.link_edges})
            b_ret = bmesh.ops.bevel(
                bm,
                geom=edges,
                offset=b_amt,
                offset_type="OFFSET",
                segments=1,
                profile=0.5,
                affect="EDGES",
                clamp_overlap=True,
            )
            all_verts = [v for v in b_ret["verts"] if v.is_valid]
        else:
            all_verts = verts
        faces = list({f for v in all_verts for f in v.link_faces if f.is_valid})
        for v in all_verts:
            v.co = local_pt(um + v.co.x, vm + v.co.y, wm + v.co.z)
        for f in faces:
            f.material_index = mat_idx
            f.smooth = False

    # 1. Outer hull-matched painted armor skin panel (thick beveled aerospace hatch!)
    add_door_box(0.006, width_span, -length_y * 0.5, length_y * 0.5, -0.004, 0.022, bevel=0.007, mat_idx=2)
    # Recessed exterior service hatch accent bevel on painted skin
    add_door_box(width_span * 0.16, width_span * 0.84, -length_y * 0.36, length_y * 0.36, 0.018, 0.028, bevel=0.003, mat_idx=2)

    # 2. Inner dark gunmetal structural backing frame & crisp waffle ribs
    add_door_box(0.016, width_span - 0.014, -length_y * 0.485, length_y * 0.485, -0.022, -0.003, bevel=0.0, mat_idx=0)
    for k in range(4):
        vy = -length_y * 0.38 + (length_y * 0.76) * (k / 3.0)
        add_door_box(0.024, width_span - 0.024, vy - 0.016, vy + 0.016, -0.038, -0.018, bevel=0.0, mat_idx=0)
    for uf in (0.28, 0.72):
        uu = width_span * uf
        add_door_box(uu - 0.014, uu + 0.014, -length_y * 0.42, length_y * 0.42, -0.032, -0.018, bevel=0.0, mat_idx=0)

    # 3. Twin machined hinge barrels & chrome pins on the EXACT local hinge line (u=0, w=0)
    for vy in (-length_y * 0.32, length_y * 0.32):
        add_cylinder_between(
            bm,
            local_pt(0.0, vy - 0.075, 0.0),
            local_pt(0.0, vy + 0.075, 0.0),
            0.018,
            0.018,
            segs=24,
            mat_idx=0,
        )
        add_cylinder_between(
            bm,
            local_pt(0.0, vy - 0.095, 0.0),
            local_pt(0.0, vy + 0.095, 0.0),
            0.010,
            0.010,
            segs=16,
            mat_idx=1,
        )
        add_door_box(0.0, 0.080, vy - 0.026, vy + 0.026, -0.028, 0.006, bevel=0.0, mat_idx=0)

    # 4. Miniature door-actuation hydraulic link stub
    add_cylinder_between(
        bm,
        local_pt(0.055, 0.0, -0.024),
        local_pt(0.140, 0.0, -0.068),
        0.011,
        0.011,
        segs=16,
        mat_idx=1,
    )

    return _finalize_mesh_object(name, bm, mat_dict, parent_obj, hinge_world)


def build_wheel_well(name, x0, x1, y0, y1, z_x0_y0, z_x1_y0, z_x0_y1, z_x1_y1, depth, mat_dict, parent_obj):
    cx = 0.5 * (x0 + x1)
    cy = 0.5 * (y0 + y1)
    cz = 0.25 * (z_x0_y0 + z_x1_y0 + z_x0_y1 + z_x1_y1)
    piv = Vector((cx, cy, cz))

    def lp(x, y, z):
        return Vector((x - cx, y - cy, z - cz))

    bm = bmesh.new()

    p00 = lp(x0, y0, z_x0_y0 - 0.003)
    p10 = lp(x1, y0, z_x1_y0 - 0.003)
    p11 = lp(x1, y1, z_x1_y1 - 0.003)
    p01 = lp(x0, y1, z_x0_y1 - 0.003)

    ins = 0.030
    def bilerp(u, v):
        a = p00.lerp(p10, u)
        b = p01.lerp(p11, u)
        return a.lerp(b, v)

    w_span = max(0.1, abs(x1 - x0))
    l_span = max(0.1, abs(y1 - y0))
    iu = min(0.18, ins / w_span)
    iv = min(0.10, ins / l_span)

    q00 = bilerp(iu, iv)
    q10 = bilerp(1.0 - iu, iv)
    q11 = bilerp(1.0 - iu, 1.0 - iv)
    q01 = bilerp(iu, 1.0 - iv)

    up = Vector((0.0, 0.0, depth))
    c00, c10, c11, c01 = q00 + up, q10 + up, q11 + up, q01 + up

    vp = [bm.verts.new(p) for p in (p00, p10, p11, p01)]
    vq = [bm.verts.new(q) for q in (q00, q10, q11, q01)]
    vc = [bm.verts.new(c) for c in (c00, c10, c11, c01)]

    for i in range(4):
        j = (i + 1) % 4
        f = bm.faces.new((vp[j], vp[i], vq[i], vq[j]))
        f.material_index = 0
        f.smooth = False
        fw = bm.faces.new((vq[i], vq[j], vc[j], vc[i]))
        fw.material_index = 3
        fw.smooth = False

    fc = bm.faces.new((vc[3], vc[2], vc[1], vc[0]))
    fc.material_index = 3
    fc.smooth = False

    for k in range(3):
        tv = 0.22 + 0.28 * k
        ra = bilerp(iu + 0.02, tv) + Vector((0.0, 0.0, depth * 0.72))
        rb = bilerp(1.0 - iu - 0.02, tv) + Vector((0.0, 0.0, depth * 0.72))
        add_beveled_beam_between(bm, ra, rb, 0.028, 0.026, bevel=0.0, mat_idx=0)
    ha = bilerp(0.28, iv + 0.05) + Vector((0.0, 0.0, depth * 0.80))
    hb = bilerp(0.28, 1.0 - iv - 0.05) + Vector((0.0, 0.0, depth * 0.80))
    add_cylinder_between(bm, ha, hb, 0.011, 0.011, segs=12, mat_idx=1)

    return _finalize_mesh_object(name, bm, mat_dict, parent_obj, piv)


# ============================================================================
# PER-SHIP INSTALLATION & VERIFICATION
# ============================================================================

def install_landing_gear_on_xwing(spec):
    src_glb, dst_glb = ensure_backup(spec["rel_path"])
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=src_glb)
    bpy.context.view_layer.update()

    orig_nodes = sorted([o.name for o in bpy.context.scene.objects])
    orig_img_count = len(bpy.data.images)

    root_empty = None
    hull_obj = bpy.data.objects.get("hull")
    if hull_obj and hull_obj.parent:
        root_empty = hull_obj.parent
    else:
        empties = [o for o in bpy.context.scene.objects if o.type == "EMPTY" and o.parent is None]
        if empties:
            root_empty = empties[0]
    root_name = root_empty.name if root_empty else None

    lg_root = bpy.data.objects.new("LandingGear", None)
    lg_root.empty_display_type = "PLAIN_AXES"
    lg_root.empty_display_size = 0.5
    lg_root.parent = root_empty
    lg_root.location = Vector((0.0, 0.0, 0.0))
    lg_root.rotation_euler = Euler((0.0, 0.0, 0.0), "XYZ")
    lg_root.scale = Vector((1.0, 1.0, 1.0))
    bpy.context.scene.collection.objects.link(lg_root)

    mat_dict = create_gear_materials(spec)

    # 1. Three Articulated Struts
    o_sf = build_front_strut(spec, mat_dict, lg_root)
    o_sl = build_rear_strut(spec, mat_dict, lg_root, +1.0)
    o_sr = build_rear_strut(spec, mat_dict, lg_root, -1.0)

    # 2. Three Hinged Belly Bay Doors (OPEN = deploy_t = 1.0)
    fw = spec["front_well"]
    fw_width = fw["x1"] - fw["x0"]
    fw_len = fw["y1"] - fw["y0"]
    open_85 = math.radians(85.0)
    o_df = _build_hinged_door_mesh(
        "GearDoorFront",
        hinge_world=spec["front_door_hinge"],
        length_y=fw_len,
        width_span=fw_width,
        closed_dir_xz=(-1.0, 0.0),
        open_angle_rad=+open_85,
        mat_dict=mat_dict,
        parent_obj=lg_root,
    )

    rw = spec["rear_well"]
    rw_len = rw["y1"] - rw["y0"]
    rw_dx = rw["x_in"] - rw["x_out"]
    rw_dz = rw["z_in"] - rw["z_out"]
    rw_span = math.hypot(rw_dx, rw_dz)
    rw_ymid = 0.5 * (rw["y0"] + rw["y1"])

    o_dl = _build_hinged_door_mesh(
        "GearDoorLeft",
        hinge_world=(rw["x_out"], rw_ymid, rw["z_out"]),
        length_y=rw_len,
        width_span=rw_span,
        closed_dir_xz=(rw_dx, rw_dz),
        open_angle_rad=+open_85,
        mat_dict=mat_dict,
        parent_obj=lg_root,
    )

    o_dr = _build_hinged_door_mesh(
        "GearDoorRight",
        hinge_world=(-rw["x_out"], rw_ymid, rw["z_out"]),
        length_y=rw_len,
        width_span=rw_span,
        closed_dir_xz=(-rw_dx, rw_dz),
        open_angle_rad=-open_85,
        mat_dict=mat_dict,
        parent_obj=lg_root,
    )

    # 3. Three Dark Recessed Wheel Well Cavities mounted flush on belly
    o_wf = build_wheel_well(
        "GearWellFront",
        fw["x0"], fw["x1"], fw["y0"], fw["y1"],
        fw["z_front"], fw["z_front"], fw["z_back"], fw["z_back"],
        depth=0.16,
        mat_dict=mat_dict,
        parent_obj=lg_root,
    )
    o_wl = build_wheel_well(
        "GearWellLeft",
        rw["x_in"], rw["x_out"], rw["y0"], rw["y1"],
        rw["z_in"], rw["z_out"], rw["z_in"], rw["z_out"],
        depth=0.18,
        mat_dict=mat_dict,
        parent_obj=lg_root,
    )
    o_wr = build_wheel_well(
        "GearWellRight",
        -rw["x_out"], -rw["x_in"], rw["y0"], rw["y1"],
        rw["z_out"], rw["z_in"], rw["z_out"], rw["z_in"],
        depth=0.18,
        mat_dict=mat_dict,
        parent_obj=lg_root,
    )

    bpy.context.view_layer.update()

    gear_children = [o_sf, o_sl, o_sr, o_df, o_dl, o_dr, o_wf, o_wl, o_wr]
    strut_objs = [o_sf, o_sl, o_sr]
    pad_mins = {}
    tri_counts = {}
    total_tris = 0
    for obj in gear_children:
        tris = sum(len(p.vertices) - 2 for p in obj.data.polygons)
        tri_counts[obj.name] = tris
        total_tris += tris
    for s_obj in strut_objs:
        mw = s_obj.matrix_world
        min_z = min((mw @ v.co).z for v in s_obj.data.vertices)
        pad_mins[s_obj.name] = round(min_z, 6)

    z_vals = list(pad_mins.values())
    max_pad_err = max(z_vals) - min(z_vals)
    target_err = max(abs(z - spec["z_deck"]) for z in z_vals)

    print(f"[{spec['id']}] total_gear_tris={total_tris} pad_mins={pad_mins} max_pad_err={max_pad_err:.6f} target_err={target_err:.6f}")
    if max_pad_err > 0.002 or target_err > 0.002:
        raise RuntimeError(f"Pad alignment error too large on {spec['id']}: {pad_mins}")

    exp_kwargs = {
        "filepath": dst_glb,
        "export_format": "GLB",
        "export_materials": "EXPORT",
        "export_image_format": spec["export_image_format"],
        "export_yup": True,
        "export_texcoords": True,
        "export_normals": True,
        "export_tangents": False,
        "export_apply": False,
    }
    if spec["export_image_format"] == "JPEG":
        exp_kwargs["export_image_quality"] = 88
    bpy.ops.export_scene.gltf(**exp_kwargs)

    out_bytes = os.path.getsize(dst_glb)
    reset_scene()
    bpy.ops.import_scene.gltf(filepath=dst_glb)
    final_nodes = sorted([o.name for o in bpy.context.scene.objects])
    missing_orig = [n for n in orig_nodes if n not in final_nodes]
    if missing_orig:
        raise RuntimeError(f"Original nodes missing after export on {spec['id']}: {missing_orig}")
    # Verify ALL packed Gear* PBR images have real non-zero pixel data!
    for img in bpy.data.images:
        if "Gear" in img.name:
            mean_rgb = float(np.mean(np.array(img.pixels[:], dtype=np.float32).reshape(-1, 4)[:, :3]))
            if mean_rgb < 0.005:
                raise RuntimeError(f"Empty/black packed PBR texture detected: {img.name} mean={mean_rgb}")

    return {
        "id": spec["id"],
        "path": dst_glb,
        "bytes": out_bytes,
        "root": root_name,
        "orig_nodes_preserved": len(orig_nodes),
        "orig_images": orig_img_count,
        "final_images": len(bpy.data.images),
        "z_deck_blender": spec["z_deck"],
        "pad_min_z_blender": pad_mins,
        "max_pad_err": round(max_pad_err, 6),
        "gear_tris_total": total_tris,
        "gear_tris_by_part": tri_counts,
        "pivots_blender": {
            "GearStrutFront": list(spec["front_pivot"]),
            "GearStrutLeft": list(spec["rear_pivot"]),
            "GearStrutRight": [-spec["rear_pivot"][0], spec["rear_pivot"][1], spec["rear_pivot"][2]],
            "GearDoorFront": list(spec["front_door_hinge"]),
            "GearDoorLeft": [rw["x_out"], rw_ymid, rw["z_out"]],
            "GearDoorRight": [-rw["x_out"], rw_ymid, rw["z_out"]],
        },
        "pivots_gltf": {
            "GearStrutFront": [spec["front_pivot"][0], spec["front_pivot"][2], -spec["front_pivot"][1]],
            "GearStrutLeft": [spec["rear_pivot"][0], spec["rear_pivot"][2], -spec["rear_pivot"][1]],
            "GearStrutRight": [-spec["rear_pivot"][0], spec["rear_pivot"][2], -spec["rear_pivot"][1]],
            "GearDoorFront": [spec["front_door_hinge"][0], spec["front_door_hinge"][2], -spec["front_door_hinge"][1]],
            "GearDoorLeft": [rw["x_out"], rw["z_out"], -rw_ymid],
            "GearDoorRight": [-rw["x_out"], rw["z_out"], -rw_ymid],
        },
    }


def main():
    results = []
    for spec in SHIP_SPECS:
        results.append(install_landing_gear_on_xwing(spec))
    rep_path = os.path.join(SCRATCH_DIR, "xwing_gear_build_report.json")
    with open(rep_path, "w", encoding="ascii") as f:
        json.dump(results, f, indent=2)
    print("ALL_5_XWINGS_DONE:", rep_path)


if __name__ == "__main__":
    main()
