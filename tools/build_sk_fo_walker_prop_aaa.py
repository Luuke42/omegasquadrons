# -*- coding: ascii -*-
"""
Starkiller Base AAA Overhaul - Specialist Agent 14
First Order Heavy Armored Assault Walker (AT-M6 / Heavy Garrison Walker)

Film-reference Sequel-Era First Order AT-M6 Gorilla Walker:
  - Height: ~36.0 m (Z = 0.0 m flat snow contact -> +36.0 m MegaCaliber Six dorsal crown)
  - Length: ~34.5 m (Y = -15.0 m stern/rear haunches -> +19.5 m MC6 muzzle & chin cannons)
  - Width : ~16.2 m across massive knuckle-walking gorilla forelegs
  - Silhouette: Iconic forward-hunched simian torso deeply cradling the dorsal
    MegaCaliber Six heavy turbolaser cannon, massive bent gorilla forelegs with
    sweeping armored cable-cutter prows & clenched knuckle-walking forefeet,
    sleek low-slung angular First Order head with deep crimson slit visor & twin
    chin heavy blasters, heavy rear stride legs with 28-32 seg circular drums &
    twin hydraulic pistons, snow-dusted dorsal armor plates.
  - Mesh  : >= 22,000 triangles (hero game-ready ~60k-95k tris), multi-layered
            chamfered armor, >= 24-32 seg circular drums/barrels/coils.
  - PBR   : 1024x1024 procedural PBR maps saved to scratch/starkiller_v273/tex_agent14/
            before packing into sk_fo_walker_prop_aaa.glb.
  - Verify: Blender 5.3 EEVEE re-import + Starkiller Base snow hero render.

Strictly 7-bit ASCII. Runs headless via:
  blender --background --python-exit-code 1 --python build_sk_fo_walker_prop_aaa.py
"""

import math
import os

import bpy
import bmesh
from mathutils import Euler, Matrix, Vector
import numpy as np


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
EXPORT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\env\sk_fo_walker_prop_aaa.glb"
SCRATCH_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\starkiller_v273"
)
TEX_DIR = os.path.join(SCRATCH_DIR, "tex_agent14")
HERO_RENDER_PNG = os.path.join(SCRATCH_DIR, "agent14_fo_walker_hero.png")

TEX_RES = 1024

# Material index table shared across all walker sub-assemblies
MAT_ARMOR_DARK = 0
MAT_ARMOR_SNOW = 1
MAT_MECH_FRAME = 2
MAT_TRIM_OBSIDIAN = 3
MAT_CHROME_PISTON = 4
MAT_VISOR_CRIMSON = 5
MAT_VENT_GLOW = 6
MAT_OPTIC_ICE = 7


# ---------------------------------------------------------------------------
# Procedural 1K PBR Texture Synthesis (pure NumPy + bpy.data.images)
# ---------------------------------------------------------------------------
def _tile_noise(res, grid_n, seed):
    rng = np.random.default_rng(seed)
    base = rng.random((grid_n, grid_n), dtype=np.float32)
    coords = np.linspace(0.0, float(grid_n), res, endpoint=False, dtype=np.float32)
    i0 = np.floor(coords).astype(np.int32) % grid_n
    i1 = (i0 + 1) % grid_n
    f = coords - np.floor(coords)
    u = f * f * (3.0 - 2.0 * f)
    uy = u[:, None]
    ux = u[None, :]
    c00 = base[i0[:, None], i0[None, :]]
    c10 = base[i0[:, None], i1[None, :]]
    c01 = base[i1[:, None], i0[None, :]]
    c11 = base[i1[:, None], i1[None, :]]
    return (c00 * (1.0 - ux) + c10 * ux) * (1.0 - uy) + (c01 * (1.0 - ux) + c11 * ux) * uy


def _fbm(res, octaves, base_grid=8, seed=101):
    acc = np.zeros((res, res), dtype=np.float32)
    amp = 0.5
    norm = 0.0
    for k in range(octaves):
        g = min(res, base_grid * (2 ** k))
        acc += amp * _tile_noise(res, g, seed + k * 37)
        norm += amp
        amp *= 0.5
    return acc / max(norm, 1e-6)


def _height_to_normal(h, strength=2.6):
    dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * 0.5 * strength
    dy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * 0.5 * strength
    nx = -dx
    ny = -dy
    nz = np.ones_like(h, dtype=np.float32)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    rgb = np.empty((h.shape[0], h.shape[1], 3), dtype=np.float32)
    rgb[..., 0] = nx * inv_len * 0.5 + 0.5
    rgb[..., 1] = ny * inv_len * 0.5 + 0.5
    rgb[..., 2] = nz * inv_len * 0.5 + 0.5
    return np.clip(rgb, 0.0, 1.0)


def _save_and_pack_image(name, rgb_or_gray, filepath, is_srgb=True):
    h, w = rgb_or_gray.shape[0], rgb_or_gray.shape[1]
    rgba = np.ones((h, w, 4), dtype=np.float32)
    if rgb_or_gray.ndim == 2:
        rgba[..., 0] = rgb_or_gray
        rgba[..., 1] = rgb_or_gray
        rgba[..., 2] = rgb_or_gray
    else:
        rgba[..., :3] = rgb_or_gray
    rgba = np.clip(rgba, 0.0, 1.0)

    if name in bpy.data.images:
        bpy.data.images.remove(bpy.data.images[name])

    img = bpy.data.images.new(name=name, width=w, height=h, alpha=False, float_buffer=False)
    try:
        img.colorspace_settings.name = "sRGB" if is_srgb else "Non-Color"
    except Exception:
        pass
    img.pixels.foreach_set(rgba.ravel())
    img.filepath_raw = filepath
    img.file_format = "PNG"
    img.save()
    img.pack()
    return img


def _build_large_durasteel_plates(res, seed=14):
    """Build large-scale ILM-style heavy First Order durasteel armor slabs.

    Uses broad asymmetric 2x2 major armor plates with crisp hairline seams,
    subtle inspection hatches, brushed metal grain, vertical meltwater streaks,
    and fine bevel edge wear (NO noisy small-tile brick grid!).
    """
    y_idx = np.arange(res, dtype=np.int32)[:, None]
    x_idx = np.arange(res, dtype=np.int32)[None, :]

    # Large 2x2 staggered primary hull slabs
    cell_y = res // 2
    row_id = y_idx // cell_y
    x_shift = (row_id % 2) * (res // 3)
    xs = (x_idx + x_shift) % res
    cell_x = res // 2
    col_id = xs // cell_x

    ly = y_idx % cell_y
    lx = xs % cell_x
    dy_edge = np.minimum(ly, cell_y - 1 - ly).astype(np.float32)
    dx_edge = np.minimum(lx, cell_x - 1 - lx).astype(np.float32)
    d_edge = np.minimum(dx_edge, dy_edge)

    # Selective asymmetric sub-plate seam (only cuts horizontally at 62% of plate)
    d_sub_h = np.abs(ly.astype(np.float32) - float(cell_y) * 0.62)
    d_sub_v = np.abs(lx.astype(np.float32) - float(cell_x) * 0.38)
    sub_mask_h = (col_id == 0).astype(np.float32)
    sub_mask_v = (ly > int(cell_y * 0.62)).astype(np.float32) * sub_mask_h

    # Crisp hairline panel grooves (2.5 px wide, authentic scale on 36m walker!)
    seam_main = np.clip(1.0 - d_edge / 2.8, 0.0, 1.0)
    seam_sub = np.maximum(
        np.clip(1.0 - d_sub_h / 2.2, 0.0, 1.0) * sub_mask_h,
        np.clip(1.0 - d_sub_v / 2.2, 0.0, 1.0) * sub_mask_v,
    ) * 0.72
    seam = np.maximum(seam_main, seam_sub)

    # Subtle metallic edge highlight hugging major seams
    wear_noise = _fbm(res, 5, base_grid=16, seed=seed + 7)
    wear_band = np.exp(-((d_edge - 4.5) ** 2) / 9.0) + 0.45 * np.exp(-((d_sub_h - 3.5) ** 2) / 6.0) * sub_mask_h
    edge_wear = np.clip(wear_band * (0.35 + 0.85 * wear_noise), 0.0, 1.0)

    # Subtle per-slab tonal variation (large distinct durasteel plates)
    plate_id = row_id * 7 + col_id * 13 + (ly > int(cell_y * 0.62)).astype(np.int32) * 3
    plate_hash = (plate_id % 11).astype(np.float32) / 10.0
    plate_tone = (plate_hash - 0.5) * 0.075

    # Small crisp flush fastener dots spaced along major seams
    riv_step = 48
    rx = ((xs + 16) % riv_step) - (riv_step * 0.5)
    ry = ((y_idx + 16) % riv_step) - (riv_step * 0.5)
    r_dist = np.sqrt(rx * rx + ry * ry)
    rivet_zone = ((d_edge > 8.0) & (d_edge < 17.0)).astype(np.float32)
    rivets = np.clip(1.0 - r_dist / 2.4, 0.0, 1.0) * rivet_zone

    # Fine vertical weathering streaks & brushed metal directional grain
    streak_raw = _tile_noise(res, 48, seed=seed + 23)
    streaks = (
        streak_raw
        + np.roll(streak_raw, 10, axis=0)
        + np.roll(streak_raw, 22, axis=0)
        + np.roll(streak_raw, 38, axis=0)
    ) * 0.25
    grime_broad = _fbm(res, 5, base_grid=8, seed=seed + 31)
    micro_grain = _fbm(res, 5, base_grid=32, seed=seed + 47)

    height = (
        0.74
        + plate_tone * 0.16
        - seam * 0.36
        - rivets * 0.12
        + (micro_grain - 0.5) * 0.035
    )
    return {
        "height": np.clip(height, 0.0, 1.0),
        "seam": seam,
        "edge_wear": edge_wear,
        "plate_tone": plate_tone,
        "rivets": rivets,
        "streaks": streaks,
        "grime": grime_broad,
        "micro": micro_grain,
    }


def generate_all_textures(tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    res = TEX_RES
    imgs = {}

    # 1. FO Dark Charcoal-Gunmetal & Weathered Slate Armor (large clean durasteel plates)
    af = _build_large_durasteel_plates(res, seed=1401)
    frost_hint = np.clip((_fbm(res, 5, base_grid=16, seed=1409) - 0.72) * 3.0, 0.0, 1.0)
    base_l = 0.175 + af["plate_tone"] * 0.35 - af["seam"] * 0.085 - af["streaks"] * 0.032 - (af["grime"] - 0.5) * 0.035
    alb = np.empty((res, res, 3), dtype=np.float32)
    alb[..., 0] = base_l * 0.94
    alb[..., 1] = base_l * 0.99
    alb[..., 2] = base_l * 1.10

    # Brushed steel edge wear along bevels & subtle Starkiller frost inside hairline seams
    alb += af["edge_wear"][..., None] * np.array([0.095, 0.105, 0.120], dtype=np.float32)
    alb += (af["micro"][..., None] - 0.5) * 0.022
    rime = frost_hint * (0.12 + 0.65 * af["seam"])
    alb = alb * (1.0 - rime[..., None] * 0.40) + rime[..., None] * 0.40 * np.array(
        [0.82, 0.89, 0.96], dtype=np.float32
    )

    rough = (
        0.48
        + af["seam"] * 0.30
        + af["streaks"] * 0.12
        + (af["grime"] - 0.5) * 0.14
        - af["edge_wear"] * 0.22
        + (af["micro"] - 0.5) * 0.08
    )
    metal = (
        0.68
        - af["seam"] * 0.36
        - af["streaks"] * 0.10
        + af["edge_wear"] * 0.24
        - rime * 0.45
    )
    norm = _height_to_normal(af["height"], strength=3.4)

    imgs["armor_dark_alb"] = _save_and_pack_image(
        "sk_fo_walker_armor_dark_albedo", alb, os.path.join(tex_dir, "fo_armor_dark_albedo.png"), True
    )
    imgs["armor_dark_nrm"] = _save_and_pack_image(
        "sk_fo_walker_armor_dark_normal", norm, os.path.join(tex_dir, "fo_armor_dark_normal.png"), False
    )
    imgs["armor_dark_rgh"] = _save_and_pack_image(
        "sk_fo_walker_armor_dark_roughness", np.clip(rough, 0.20, 0.90),
        os.path.join(tex_dir, "fo_armor_dark_roughness.png"), False
    )
    imgs["armor_dark_met"] = _save_and_pack_image(
        "sk_fo_walker_armor_dark_metallic", np.clip(metal, 0.06, 0.95),
        os.path.join(tex_dir, "fo_armor_dark_metallic.png"), False
    )

    # 2. Snow-Dusted Dorsal First Order Armor Plates (crisp wind-drifted Starkiller snow!)
    snow_broad = _fbm(res, 5, base_grid=6, seed=1421)
    snow_detail = _fbm(res, 5, base_grid=24, seed=1429)
    # Wind-swept snow blanket across dorsal surfaces, leaving clean dark scraped edges
    snow_field = snow_broad * 0.74 + snow_detail * 0.26 + af["seam"] * 0.18 - af["edge_wear"] * 0.62
    snow_mask = np.clip((snow_field - 0.34) * 3.6, 0.0, 1.0)
    snow_mask = snow_mask * snow_mask * (3.0 - 2.0 * snow_mask)

    snow_alb = np.empty((res, res, 3), dtype=np.float32)
    snow_alb[..., 0] = 0.86 + snow_detail * 0.11
    snow_alb[..., 1] = 0.90 + snow_detail * 0.08
    snow_alb[..., 2] = 0.95 + snow_detail * 0.04

    alb_snow = alb * (1.0 - snow_mask[..., None]) + snow_alb * snow_mask[..., None]
    rgh_snow = rough * (1.0 - snow_mask) + (0.80 + snow_detail * 0.14) * snow_mask
    met_snow = metal * (1.0 - snow_mask) + 0.01 * snow_mask
    h_snow = af["height"] * (1.0 - snow_mask * 0.60) + (0.80 + snow_detail * 0.16) * snow_mask * 0.60
    nrm_snow = _height_to_normal(h_snow, strength=3.0)

    imgs["armor_snow_alb"] = _save_and_pack_image(
        "sk_fo_walker_armor_snow_albedo", alb_snow, os.path.join(tex_dir, "fo_armor_snow_albedo.png"), True
    )
    imgs["armor_snow_nrm"] = _save_and_pack_image(
        "sk_fo_walker_armor_snow_normal", nrm_snow, os.path.join(tex_dir, "fo_armor_snow_normal.png"), False
    )
    imgs["armor_snow_rgh"] = _save_and_pack_image(
        "sk_fo_walker_armor_snow_roughness", np.clip(rgh_snow, 0.22, 0.95),
        os.path.join(tex_dir, "fo_armor_snow_roughness.png"), False
    )
    imgs["armor_snow_met"] = _save_and_pack_image(
        "sk_fo_walker_armor_snow_metallic", np.clip(met_snow, 0.0, 0.94),
        os.path.join(tex_dir, "fo_armor_snow_metallic.png"), False
    )

    # 3. Heavy Mechanical Endoskeleton Frame, Joint Drums, Hydraulics & Power Coils
    y_lin = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)[:, None]
    x_lin = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)[None, :]
    ribs_h = 0.5 + 0.5 * np.cos(y_lin * math.pi * 2.0 * 24.0)
    ribs_sharp = np.clip((ribs_h - 0.35) * 2.1, 0.0, 1.0)
    cross_band = np.clip((np.cos(x_lin * math.pi * 2.0 * 6.0) - 0.76) * 4.5, 0.0, 1.0)
    mech_noise = _fbm(res, 5, base_grid=16, seed=1451)
    oil_grime = _fbm(res, 5, base_grid=12, seed=1463)

    h_mech = 0.46 + ribs_sharp * 0.24 + cross_band * 0.16 + (mech_noise - 0.5) * 0.07
    mech_alb = np.empty((res, res, 3), dtype=np.float32)
    base_m = 0.088 + ribs_sharp * 0.050 + cross_band * 0.045 - oil_grime * 0.030
    mech_alb[..., 0] = base_m * 0.95
    mech_alb[..., 1] = base_m * 0.99
    mech_alb[..., 2] = base_m * 1.08
    mech_rgh = 0.42 - ribs_sharp * 0.12 - cross_band * 0.09 + oil_grime * 0.26
    mech_met = 0.86 - oil_grime * 0.22 + cross_band * 0.08
    mech_nrm = _height_to_normal(h_mech, strength=4.0)

    imgs["mech_alb"] = _save_and_pack_image(
        "sk_fo_walker_mech_albedo", mech_alb, os.path.join(tex_dir, "fo_mech_frame_albedo.png"), True
    )
    imgs["mech_nrm"] = _save_and_pack_image(
        "sk_fo_walker_mech_normal", mech_nrm, os.path.join(tex_dir, "fo_mech_frame_normal.png"), False
    )
    imgs["mech_rgh"] = _save_and_pack_image(
        "sk_fo_walker_mech_roughness", np.clip(mech_rgh, 0.18, 0.86),
        os.path.join(tex_dir, "fo_mech_frame_roughness.png"), False
    )
    imgs["mech_met"] = _save_and_pack_image(
        "sk_fo_walker_mech_metallic", np.clip(mech_met, 0.28, 0.97),
        os.path.join(tex_dir, "fo_mech_frame_metallic.png"), False
    )

    # 4. Obsidian Stealth Armor Trim (Head Brow, Cannon Shroud, Cable-Cutter Blade Spine)
    tf = _build_large_durasteel_plates(res, seed=1481)
    obs_alb = np.empty((res, res, 3), dtype=np.float32)
    obs_base = 0.072 + tf["plate_tone"] * 0.18 - tf["seam"] * 0.042 - (tf["grime"] - 0.5) * 0.02
    obs_alb[..., 0] = obs_base * 0.95 + tf["edge_wear"] * 0.095
    obs_alb[..., 1] = obs_base * 1.00 + tf["edge_wear"] * 0.105
    obs_alb[..., 2] = obs_base * 1.12 + tf["edge_wear"] * 0.125
    obs_rgh = 0.34 + tf["seam"] * 0.28 - tf["edge_wear"] * 0.14 + (tf["micro"] - 0.5) * 0.09
    obs_met = 0.80 - tf["seam"] * 0.32 + tf["edge_wear"] * 0.16
    obs_nrm = _height_to_normal(tf["height"], strength=3.2)

    imgs["trim_alb"] = _save_and_pack_image(
        "sk_fo_walker_trim_obsidian_albedo", obs_alb,
        os.path.join(tex_dir, "fo_trim_obsidian_albedo.png"), True
    )
    imgs["trim_nrm"] = _save_and_pack_image(
        "sk_fo_walker_trim_obsidian_normal", obs_nrm,
        os.path.join(tex_dir, "fo_trim_obsidian_normal.png"), False
    )
    imgs["trim_rgh"] = _save_and_pack_image(
        "sk_fo_walker_trim_obsidian_roughness", np.clip(obs_rgh, 0.15, 0.84),
        os.path.join(tex_dir, "fo_trim_obsidian_roughness.png"), False
    )
    imgs["trim_met"] = _save_and_pack_image(
        "sk_fo_walker_trim_obsidian_metallic", np.clip(obs_met, 0.16, 0.96),
        os.path.join(tex_dir, "fo_trim_obsidian_metallic.png"), False
    )

    return imgs


# ---------------------------------------------------------------------------
# Material Creation (Zero Deprecation Warnings in Blender 5.3)
# ---------------------------------------------------------------------------
def _get_material_tree(mat):
    nt = getattr(mat, "node_tree", None)
    if nt is None:
        mat.use_nodes = True
        nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (420, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (80, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return nt, bsdf


def _make_pbr_mat(name, alb_img, nrm_img, rgh_img, met_img, normal_strength=0.80):
    mat = bpy.data.materials.new(name=name)
    nt, bsdf = _get_material_tree(mat)

    def _add_tex(img, loc):
        node = nt.nodes.new("ShaderNodeTexImage")
        node.image = img
        node.location = loc
        return node

    t_alb = _add_tex(alb_img, (-380, 260))
    t_met = _add_tex(met_img, (-380, 20))
    t_rgh = _add_tex(rgh_img, (-380, -220))
    t_nrm = _add_tex(nrm_img, (-380, -480))

    nrm_map = nt.nodes.new("ShaderNodeNormalMap")
    nrm_map.location = (-120, -440)
    nrm_map.inputs["Strength"].default_value = normal_strength

    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(t_met.outputs["Color"], bsdf.inputs["Metallic"])
    nt.links.new(t_rgh.outputs["Color"], bsdf.inputs["Roughness"])
    nt.links.new(t_nrm.outputs["Color"], nrm_map.inputs["Color"])
    nt.links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _make_solid_or_emissive_mat(name, base_rgba, metallic, roughness,
                                emit_rgb=None, emit_strength=0.0):
    mat = bpy.data.materials.new(name=name)
    nt, bsdf = _get_material_tree(mat)
    bsdf.inputs["Base Color"].default_value = base_rgba
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness

    if emit_rgb is not None and emit_strength > 0.0:
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (emit_rgb[0], emit_rgb[1], emit_rgb[2], 1.0)
        elif "Emission" in bsdf.inputs:
            bsdf.inputs["Emission"].default_value = (emit_rgb[0], emit_rgb[1], emit_rgb[2], 1.0)
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = emit_strength

    return mat


def build_materials(imgs):
    mats = [None] * 8
    mats[MAT_ARMOR_DARK] = _make_pbr_mat(
        "FO_Armor_Charcoal_Slate",
        imgs["armor_dark_alb"], imgs["armor_dark_nrm"],
        imgs["armor_dark_rgh"], imgs["armor_dark_met"],
        normal_strength=0.82,
    )
    mats[MAT_ARMOR_SNOW] = _make_pbr_mat(
        "FO_Armor_Dorsal_Snow",
        imgs["armor_snow_alb"], imgs["armor_snow_nrm"],
        imgs["armor_snow_rgh"], imgs["armor_snow_met"],
        normal_strength=0.78,
    )
    mats[MAT_MECH_FRAME] = _make_pbr_mat(
        "FO_Mech_Joint_Frame",
        imgs["mech_alb"], imgs["mech_nrm"],
        imgs["mech_rgh"], imgs["mech_met"],
        normal_strength=0.88,
    )
    mats[MAT_TRIM_OBSIDIAN] = _make_pbr_mat(
        "FO_Armor_Trim_Obsidian",
        imgs["trim_alb"], imgs["trim_nrm"],
        imgs["trim_rgh"], imgs["trim_met"],
        normal_strength=0.80,
    )
    mats[MAT_CHROME_PISTON] = _make_solid_or_emissive_mat(
        "FO_Hydraulic_Chrome_Steel",
        base_rgba=(0.64, 0.69, 0.75, 1.0),
        metallic=0.95, roughness=0.22,
    )
    # Deep saturated blood-crimson so AgX keeps rich menacing First Order red (no pink washout)
    mats[MAT_VISOR_CRIMSON] = _make_solid_or_emissive_mat(
        "FO_Visor_Crimson_Emissive",
        base_rgba=(0.12, 0.005, 0.005, 1.0),
        metallic=0.08, roughness=0.06,
        emit_rgb=(1.0, 0.012, 0.006), emit_strength=5.2,
    )
    mats[MAT_VENT_GLOW] = _make_solid_or_emissive_mat(
        "FO_Reactor_Vent_Glow",
        base_rgba=(0.10, 0.01, 0.005, 1.0),
        metallic=0.15, roughness=0.28,
        emit_rgb=(1.0, 0.045, 0.012), emit_strength=3.2,
    )
    mats[MAT_OPTIC_ICE] = _make_solid_or_emissive_mat(
        "FO_Sensor_Optic_Ice",
        base_rgba=(0.45, 0.68, 0.85, 1.0),
        metallic=0.10, roughness=0.12,
        emit_rgb=(0.55, 0.82, 1.0), emit_strength=3.0,
    )
    return mats


# ---------------------------------------------------------------------------
# BMesh Hard-Surface Geometry Primitives (Film-Reference Quality)
# ---------------------------------------------------------------------------
def _merge_bm(dst, src, mat_idx=0, matrix=None):
    if matrix is not None:
        bmesh.ops.transform(src, matrix=matrix, verts=src.verts)
        if matrix.determinant() < 0.0:
            bmesh.ops.reverse_faces(src, faces=src.faces)
    v_map = {v: dst.verts.new(v.co) for v in src.verts}
    for f in src.faces:
        try:
            nf = dst.faces.new([v_map[v] for v in f.verts])
            nf.material_index = mat_idx
            nf.smooth = f.smooth
        except ValueError:
            pass
    src.free()


def _merge_bm_preserve_mats(dst, src, matrix=None):
    if matrix is not None:
        bmesh.ops.transform(src, matrix=matrix, verts=src.verts)
        if matrix.determinant() < 0.0:
            bmesh.ops.reverse_faces(src, faces=src.faces)
    v_map = {v: dst.verts.new(v.co) for v in src.verts}
    for f in src.faces:
        try:
            nf = dst.faces.new([v_map[v] for v in f.verts])
            nf.material_index = f.material_index
            nf.smooth = f.smooth
        except ValueError:
            pass
    src.free()


def _limb_basis(p_top, p_bot):
    """Exact right-handed basis: +Z up along limb, +X world-right, +Y world-forward."""
    z_axis = (Vector(p_top) - Vector(p_bot)).normalized()
    fwd_ref = Vector((0.0, 1.0, 0.0))
    if abs(z_axis.dot(fwd_ref)) > 0.95:
        fwd_ref = Vector((0.0, 0.0, 1.0))
    x_axis = fwd_ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    return Matrix((
        (x_axis.x, y_axis.x, z_axis.x, 0.0),
        (x_axis.y, y_axis.y, z_axis.y, 0.0),
        (x_axis.z, y_axis.z, z_axis.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))


def _basis_from_z(z_dir):
    z_axis = Vector(z_dir).normalized()
    up_ref = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    x_axis = up_ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    return Matrix((
        (x_axis.x, y_axis.x, z_axis.x, 0.0),
        (x_axis.y, y_axis.y, z_axis.y, 0.0),
        (x_axis.z, y_axis.z, z_axis.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))


def add_beveled_box(dst, center, size, rot_euler=(0.0, 0.0, 0.0),
                    bevel=0.06, segs=1, mat_idx=MAT_ARMOR_DARK):
    sx, sy, sz = float(size[0]), float(size[1]), float(size[2])
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0)
    bmesh.ops.scale(tmp, vec=(sx, sy, sz), verts=tmp.verts)
    max_bev = min(sx, sy, sz) * 0.36
    bw = min(float(bevel), max_bev)
    if bw > 1e-4 and segs >= 1:
        bmesh.ops.bevel(
            tmp, geom=list(tmp.edges), offset=bw, offset_type="OFFSET",
            segments=segs, profile=0.5, affect="EDGES", clamp_overlap=True,
        )
    for f in tmp.faces:
        f.smooth = True
    mat = Matrix.Translation(Vector(center)) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    _merge_bm(dst, tmp, mat_idx=mat_idx, matrix=mat)


def add_lofted_solid(dst, rings, mat_idx=MAT_ARMOR_DARK, bevel=0.0, bevel_segs=2,
                     cap_start=True, cap_end=True, bevel_angle_deg=24.0):
    tmp = bmesh.new()
    n_rings = len(rings)
    n_pts = len(rings[0])
    v_rings = [[tmp.verts.new(Vector(p)) for p in ring] for ring in rings]

    for i in range(n_rings - 1):
        r0 = v_rings[i]
        r1 = v_rings[i + 1]
        for j in range(n_pts):
            jn = (j + 1) % n_pts
            try:
                tmp.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            except ValueError:
                pass

    if cap_start:
        try:
            tmp.faces.new(list(reversed(v_rings[0])))
        except ValueError:
            pass
    if cap_end:
        try:
            tmp.faces.new(list(v_rings[-1]))
        except ValueError:
            pass

    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    tmp.normal_update()

    if bevel > 1e-4:
        thr = math.radians(bevel_angle_deg)
        sharp_edges = [
            e for e in tmp.edges
            if len(e.link_faces) == 2 and e.calc_face_angle(0.0) >= thr
        ]
        if sharp_edges:
            bmesh.ops.bevel(
                tmp, geom=sharp_edges, offset=bevel, offset_type="OFFSET",
                segments=bevel_segs, profile=0.5, affect="EDGES", clamp_overlap=True,
            )

    for f in tmp.faces:
        f.smooth = True
    _merge_bm(dst, tmp, mat_idx=mat_idx)


def add_cylinder_between(dst, p0, p1, r0, r1=None, segs=28,
                         cap_bevel=0.04, bevel_segs=1, mat_idx=MAT_MECH_FRAME, cap_ends=True):
    v0 = Vector(p0)
    v1 = Vector(p1)
    delta = v1 - v0
    length = delta.length
    if length < 1e-5:
        return
    if r1 is None:
        r1 = r0

    tmp = bmesh.new()
    bmesh.ops.create_cone(
        tmp, cap_ends=cap_ends, cap_tris=False, segments=segs,
        radius1=float(r0), radius2=float(r1), depth=length,
    )
    if cap_ends and cap_bevel > 1e-4:
        bw = min(cap_bevel, min(r0, r1) * 0.34, length * 0.24)
        cap_edges = [
            e for e in tmp.edges
            if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > math.radians(40.0)
        ]
        if cap_edges:
            bmesh.ops.bevel(
                tmp, geom=cap_edges, offset=bw, offset_type="OFFSET",
                segments=bevel_segs, profile=0.5, affect="EDGES", clamp_overlap=True,
            )
    for f in tmp.faces:
        f.smooth = True

    mid = (v0 + v1) * 0.5
    mat = Matrix.Translation(mid) @ _basis_from_z(delta)
    _merge_bm(dst, tmp, mat_idx=mat_idx, matrix=mat)


def add_ring_collar(dst, p0, p1, r_outer, r_inner, segs=32, bevel=0.03, mat_idx=MAT_MECH_FRAME):
    v0 = Vector(p0)
    v1 = Vector(p1)
    delta = v1 - v0
    length = delta.length
    if length < 1e-5:
        return
    hz = length * 0.5
    tmp = bmesh.new()
    o0, o1, i0, i1 = [], [], [], []
    for k in range(segs):
        ang = (2.0 * math.pi * k) / segs
        ca, sa = math.cos(ang), math.sin(ang)
        o0.append(tmp.verts.new((r_outer * ca, r_outer * sa, -hz)))
        o1.append(tmp.verts.new((r_outer * ca, r_outer * sa, hz)))
        i0.append(tmp.verts.new((r_inner * ca, r_inner * sa, -hz)))
        i1.append(tmp.verts.new((r_inner * ca, r_inner * sa, hz)))
    for k in range(segs):
        kn = (k + 1) % segs
        tmp.faces.new((o0[k], o0[kn], o1[kn], o1[k]))
        tmp.faces.new((i1[k], i1[kn], i0[kn], i0[k]))
        tmp.faces.new((o1[k], o1[kn], i1[kn], i1[k]))
        tmp.faces.new((i0[k], i0[kn], o0[kn], o0[k]))
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    if bevel > 1e-4:
        bw = min(bevel, (r_outer - r_inner) * 0.28, length * 0.24)
        sharp = [
            e for e in tmp.edges
            if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > math.radians(45.0)
        ]
        if sharp:
            bmesh.ops.bevel(
                tmp, geom=sharp, offset=bw, offset_type="OFFSET",
                segments=1, profile=0.5, affect="EDGES", clamp_overlap=True,
            )
    for f in tmp.faces:
        f.smooth = True
    mid = (v0 + v1) * 0.5
    mat = Matrix.Translation(mid) @ _basis_from_z(delta)
    _merge_bm(dst, tmp, mat_idx=mat_idx, matrix=mat)


def add_joint_drum(dst, center, axis_vec, radius, width, segs=32,
                   mat_body=MAT_MECH_FRAME, mat_flange=MAT_TRIM_OBSIDIAN,
                   mat_cap=MAT_ARMOR_DARK, bolt_count=12):
    """Multi-layered >= 24-32 segment circular mechanical drum with flanges & bolts."""
    c = Vector(center)
    ax = Vector(axis_vec).normalized()
    p0 = c - ax * (width * 0.5)
    p1 = c + ax * (width * 0.5)

    add_cylinder_between(dst, p0, p1, radius, radius, segs=segs,
                         cap_bevel=radius * 0.05, mat_idx=mat_body)

    fl_w = width * 0.16
    add_cylinder_between(
        dst, p0 - ax * 0.02, p0 + ax * fl_w,
        radius * 1.07, radius * 1.07, segs=segs, cap_bevel=0.04, mat_idx=mat_flange
    )
    add_cylinder_between(
        dst, p1 - ax * fl_w, p1 + ax * 0.02,
        radius * 1.07, radius * 1.07, segs=segs, cap_bevel=0.04, mat_idx=mat_flange
    )

    for sgn in (-1.0, 1.0):
        face_pt = c + ax * (sgn * width * 0.5)
        add_cylinder_between(
            dst, face_pt, face_pt + ax * (sgn * width * 0.10),
            radius * 0.72, radius * 0.64, segs=segs, cap_bevel=0.03, mat_idx=mat_cap
        )
        add_cylinder_between(
            dst, face_pt + ax * (sgn * width * 0.09), face_pt + ax * (sgn * width * 0.17),
            radius * 0.36, radius * 0.30, segs=24, cap_bevel=0.025, mat_idx=mat_flange
        )
        if bolt_count > 0:
            basis = _basis_from_z(ax)
            u_vec = Vector((basis[0][0], basis[1][0], basis[2][0]))
            v_vec = Vector((basis[0][1], basis[1][1], basis[2][1]))
            b_rad = radius * 0.85
            b_sz = max(0.055, radius * 0.062)
            for k in range(bolt_count):
                ang = (2.0 * math.pi * k) / bolt_count
                b_pos = face_pt + (u_vec * math.cos(ang) + v_vec * math.sin(ang)) * b_rad
                add_cylinder_between(
                    dst, b_pos, b_pos + ax * (sgn * b_sz * 1.15),
                    b_sz, b_sz * 0.90, segs=6, cap_bevel=0.0, mat_idx=MAT_CHROME_PISTON
                )


def add_hydraulic_piston(dst, p0, p1, cyl_radius=0.24, rod_radius=0.13,
                         mat_cyl=MAT_MECH_FRAME, mat_rod=MAT_CHROME_PISTON):
    v0 = Vector(p0)
    v1 = Vector(p1)
    delta = v1 - v0
    length = delta.length
    if length < 0.25:
        return
    d = delta.normalized()

    for end_pt, dir_sgn in ((v0, 1.0), (v1, -1.0)):
        add_cylinder_between(
            dst, end_pt - d * (0.04 * dir_sgn), end_pt + d * (0.26 * dir_sgn),
            cyl_radius * 1.18, cyl_radius * 1.06, segs=24, cap_bevel=0.02, mat_idx=MAT_TRIM_OBSIDIAN
        )
    p_mid = v0 + d * (length * 0.58)
    add_cylinder_between(
        dst, v0 + d * 0.20, p_mid,
        cyl_radius, cyl_radius, segs=24, cap_bevel=0.025, mat_idx=mat_cyl
    )
    add_cylinder_between(
        dst, p_mid - d * 0.14, p_mid + d * 0.14,
        cyl_radius * 1.22, cyl_radius * 1.14, segs=24, cap_bevel=0.02, mat_idx=MAT_TRIM_OBSIDIAN
    )
    add_cylinder_between(
        dst, p_mid - d * 0.05, v1 - d * 0.16,
        rod_radius, rod_radius, segs=24, cap_bevel=0.015, mat_idx=mat_rod
    )


def _eval_catmull_rom(pts, samples):
    p_ext = [pts[0]] + list(pts) + [pts[-1]]
    n_seg = len(pts) - 1
    out = []
    for s in range(samples + 1):
        u = (float(s) / float(samples)) * n_seg
        idx = min(int(math.floor(u)), n_seg - 1)
        t = u - idx
        p0, p1, p2, p3 = p_ext[idx], p_ext[idx + 1], p_ext[idx + 2], p_ext[idx + 3]
        t2 = t * t
        t3 = t2 * t
        pt = 0.5 * (
            (2.0 * p1)
            + (-p0 + p2) * t
            + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
            + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
        )
        out.append(pt)
    return out


def add_coiled_power_cable(dst, ctrl_pts, radius=0.38, segs=24, path_samples=28,
                           coil_rings=22, mat_tube=MAT_MECH_FRAME, mat_ring=MAT_TRIM_OBSIDIAN):
    pts = [Vector(p) for p in ctrl_pts]
    curve = _eval_catmull_rom(pts, path_samples)
    n = len(curve)

    tangents = []
    for i in range(n):
        if i == 0:
            t = (curve[1] - curve[0]).normalized()
        elif i == n - 1:
            t = (curve[-1] - curve[-2]).normalized()
        else:
            t = (curve[i + 1] - curve[i - 1]).normalized()
        tangents.append(t)

    up_ref = Vector((0.0, 0.0, 1.0)) if abs(tangents[0].z) < 0.9 else Vector((1.0, 0.0, 0.0))
    normals = [up_ref.cross(tangents[0]).normalized()]
    for i in range(1, n):
        prev_t = tangents[i - 1]
        cur_t = tangents[i]
        rot_axis = prev_t.cross(cur_t)
        if rot_axis.length > 1e-6:
            rot_m = Matrix.Rotation(prev_t.angle(cur_t), 3, rot_axis.normalized())
            normals.append((rot_m @ normals[-1]).normalized())
        else:
            normals.append(normals[-1].copy())

    rings = []
    for i in range(n):
        u = normals[i]
        v = tangents[i].cross(u).normalized()
        rings.append([
            curve[i] + (u * math.cos(2.0 * math.pi * k / segs) + v * math.sin(2.0 * math.pi * k / segs)) * radius
            for k in range(segs)
        ])
    add_lofted_solid(dst, rings, mat_idx=mat_tube, bevel=0.0, cap_start=True, cap_end=True)

    for r_i in range(1, coil_rings + 1):
        frac = float(r_i) / float(coil_rings + 1)
        f_idx = frac * (n - 1)
        i0 = min(int(math.floor(f_idx)), n - 2)
        t_sub = f_idx - i0
        pos = curve[i0].lerp(curve[i0 + 1], t_sub)
        tan = tangents[i0].lerp(tangents[i0 + 1], t_sub).normalized()
        half_r = radius * 0.24
        add_cylinder_between(
            dst, pos - tan * half_r, pos + tan * half_r,
            radius * 1.24, radius * 1.24, segs=segs, cap_bevel=radius * 0.06, mat_idx=mat_ring
        )


def add_louver_bay(dst, center, size, rot_euler=(0.0, 0.0, 0.0),
                   slats=8, mat_frame=MAT_TRIM_OBSIDIAN, mat_slat=MAT_MECH_FRAME):
    w, d, h = float(size[0]), float(size[1]), float(size[2])
    tmp = bmesh.new()
    ft = min(w, h) * 0.11

    add_beveled_box(tmp, (0.0, 0.0, (h - ft) * 0.5), (w, d, ft), bevel=0.02, segs=1, mat_idx=mat_frame)
    add_beveled_box(tmp, (0.0, 0.0, -(h - ft) * 0.5), (w, d, ft), bevel=0.02, segs=1, mat_idx=mat_frame)
    add_beveled_box(tmp, (-(w - ft) * 0.5, 0.0, 0.0), (ft, d, h), bevel=0.02, segs=1, mat_idx=mat_frame)
    add_beveled_box(tmp, ((w - ft) * 0.5, 0.0, 0.0), (ft, d, h), bevel=0.02, segs=1, mat_idx=mat_frame)
    add_beveled_box(tmp, (0.0, -d * 0.34, 0.0), (w - ft * 1.4, d * 0.22, h - ft * 1.4),
                    bevel=0.01, segs=1, mat_idx=MAT_MECH_FRAME)

    inner_h = h - ft * 2.2
    inner_w = w - ft * 2.1
    for i in range(slats):
        z_pos = -inner_h * 0.5 + ((float(i) + 0.5) / float(slats)) * inner_h
        add_beveled_box(
            tmp, (0.0, d * 0.08, z_pos), (inner_w, d * 0.62, max(0.055, inner_h / (slats * 2.3))),
            rot_euler=(math.radians(-26.0), 0.0, 0.0), bevel=0.012, segs=1, mat_idx=mat_slat
        )

    mat = Matrix.Translation(Vector(center)) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    _merge_bm_preserve_mats(dst, tmp, matrix=mat)


# ---------------------------------------------------------------------------
# Triplanar World-Scale UVs + Blender 5.3 Safe Crease Edge Splitting
# ---------------------------------------------------------------------------
def finalize_bmesh_to_object(bm, name, materials, parent=None, uv_scale_armor=0.095,
                             uv_scale_mech=0.28, sharp_angle_deg=36.0):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.normal_update()

    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        sc = uv_scale_mech if f.material_index in (MAT_MECH_FRAME, MAT_CHROME_PISTON) else uv_scale_armor
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * sc, co.y * sc
            elif ax >= ay and ax >= az:
                u, v = co.y * sc, co.z * sc
            else:
                u, v = co.x * sc, co.z * sc
            loop[uv_layer].uv = (u, v)

    thr = math.radians(sharp_angle_deg)
    sharp_edges = [
        e for e in bm.edges
        if len(e.link_faces) == 2 and e.calc_face_angle(0.0) >= thr
    ]
    if sharp_edges:
        bmesh.ops.split_edges(bm, edges=sharp_edges)

    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    for m in materials:
        mesh.materials.append(m)

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    return obj


# ---------------------------------------------------------------------------
# Sub-Assembly 1: Heavy Hunched Gorilla Torso Hull (Steep Simian Back Profile!)
# ---------------------------------------------------------------------------
def build_walker_hull(materials, root):
    bm = bmesh.new()

    # Pronounced simian gorilla back slope:
    # Low rear haunches (Z=21.2m) rising dramatically into broad muscular shoulders (Z=29.2m)
    hull_stations = [
        # (y, z_bot, z_chine_lo, z_chine_hi, z_top, w_bot, w_mid, w_top)
        (-13.4, 16.2, 17.5, 19.9, 21.2, 2.0, 3.1, 2.0),
        (-10.5, 15.6, 17.0, 21.6, 23.4, 2.5, 3.8, 2.7),
        (-6.2,  15.2, 16.9, 23.4, 25.6, 2.8, 4.2, 3.1),
        (-1.2,  15.2, 17.0, 25.2, 27.6, 3.0, 4.4, 3.4),
        ( 4.0,  15.6, 17.8, 26.8, 29.1, 3.2, 4.7, 3.6),
        ( 7.4,  16.6, 18.8, 26.0, 27.9, 2.8, 4.2, 3.0),
        ( 9.4,  18.2, 19.8, 24.4, 25.8, 2.1, 3.2, 2.2),
    ]
    rings = []
    for (y, zb, zcl, zch, zt, wb, wm, wt) in hull_stations:
        rings.append([
            (-wb, y, zb), ( wb, y, zb), ( wm, y, zcl), ( wm, y, zch),
            ( wt, y, zt), (-wt, y, zt), (-wm, y, zch), (-wm, y, zcl),
        ])
    add_lofted_solid(bm, rings, mat_idx=MAT_ARMOR_DARK, bevel=0.14, bevel_segs=2)

    # Massive Sweeping Sloped Gorilla Shoulder Cowlings hugging the Dorsal Cannon Cradle!
    for side in (-1.0, 1.0):
        hump_rings = [
            [(side * 2.55, -5.0, 24.8), (side * 4.35, -5.0, 23.2), (side * 4.35, -5.0, 20.6), (side * 2.55, -5.0, 20.6)],
            [(side * 2.60,  0.5, 28.0), (side * 4.75,  0.5, 25.8), (side * 4.75,  0.5, 22.0), (side * 2.60,  0.5, 22.0)],
            [(side * 2.65,  5.6, 29.3), (side * 4.95,  5.6, 26.8), (side * 4.95,  5.6, 22.6), (side * 2.65,  5.6, 22.6)],
            [(side * 2.40,  8.4, 27.6), (side * 4.15,  8.4, 25.4), (side * 4.15,  8.4, 22.8), (side * 2.40,  8.4, 22.8)],
        ]
        add_lofted_solid(bm, hump_rings, mat_idx=MAT_ARMOR_DARK, bevel=0.12, bevel_segs=2)

    # Dorsal Snow-Dusted Carapace Armor Plates following the steep gorilla spine
    dorsal_slabs = [
        (-11.0, 22.6, 23.0, 5.2, 3.8, 0.52),
        (-7.0,  24.8, 20.0, 6.2, 4.3, 0.56),
        (-2.2,  27.2, 16.5, 7.2, 4.8, 0.60),
        ( 3.0,  29.0,  9.0, 7.8, 5.2, 0.64),
        ( 7.2,  27.8, -22.0, 6.4, 3.2, 0.58),
    ]
    for (yc, zc, pitch, w, l, t) in dorsal_slabs:
        for side in (-1.0, 1.0):
            add_beveled_box(
                bm, center=(side * (w * 0.30), yc, zc), size=(w * 0.42, l, t),
                rot_euler=(math.radians(pitch), math.radians(-side * 16.0), 0.0),
                bevel=0.09, segs=2, mat_idx=MAT_ARMOR_SNOW,
            )

    # Heavy Overlapping Layered Flank Armor Panels (Left & Right)
    flank_panels = [
        (-9.4, 19.6, 3.6, 4.4,  8.0, 4.05),
        (-5.2, 20.3, 4.2, 5.6,  5.0, 4.42),
        (-0.8, 21.1, 4.4, 6.6,  3.0, 4.60),
        ( 3.8, 22.2, 4.4, 7.2, -2.0, 4.80),
    ]
    for side in (-1.0, 1.0):
        for (yc, zc, fl, fh, pitch, x_off) in flank_panels:
            add_beveled_box(
                bm, center=(side * x_off, yc, zc), size=(0.64, fl, fh),
                rot_euler=(math.radians(pitch), math.radians(-side * 7.5), 0.0),
                bevel=0.08, segs=2, mat_idx=MAT_ARMOR_DARK,
            )
            add_beveled_box(
                bm, center=(side * (x_off + 0.14), yc - fl * 0.52, zc),
                size=(0.46, 0.36, fh * 0.90),
                rot_euler=(0.0, math.radians(-side * 7.5), 0.0),
                bevel=0.04, segs=1, mat_idx=MAT_TRIM_OBSIDIAN,
            )

        # Side Troop-Bay Armored Access Hatch + Outward-Facing Intake Cooling Louvres
        add_beveled_box(
            bm, center=(side * 4.76, -1.0, 20.6), size=(0.30, 3.4, 3.7),
            rot_euler=(0.0, math.radians(-side * 7.5), 0.0),
            bevel=0.05, segs=1, mat_idx=MAT_TRIM_OBSIDIAN
        )
        add_beveled_box(
            bm, center=(side * 4.90, -1.0, 20.6), size=(0.18, 2.7, 3.0),
            rot_euler=(0.0, math.radians(-side * 7.5), 0.0),
            bevel=0.04, segs=1, mat_idx=MAT_ARMOR_DARK
        )
        add_louver_bay(
            bm, center=(side * 4.62, -5.4, 20.8), size=(2.9, 0.55, 2.5),
            rot_euler=(0.0, math.radians(-side * 7.5), math.radians(-side * 90.0)),
            slats=8, mat_frame=MAT_TRIM_OBSIDIAN, mat_slat=MAT_MECH_FRAME,
        )

        # Lower Flank Chine Armor Skirt Plates
        for yc in (-8.2, -3.6, 1.0):
            add_beveled_box(
                bm, center=(side * 3.90, yc, 16.4), size=(0.88, 3.9, 1.9),
                rot_euler=(0.0, math.radians(side * 24.0), 0.0),
                bevel=0.07, segs=1, mat_idx=MAT_TRIM_OBSIDIAN,
            )

    # Front Armored Chest Glacis (stealth angular grilles & subtle recessed sensor vents - no bright white "eyes"!)
    add_beveled_box(
        bm, center=(0.0, 9.35, 20.0), size=(5.6, 1.05, 3.6),
        rot_euler=(math.radians(-18.0), 0.0, 0.0), bevel=0.09, segs=2, mat_idx=MAT_TRIM_OBSIDIAN
    )
    add_louver_bay(
        bm, center=(0.0, 9.72, 19.65), size=(3.4, 0.42, 1.45),
        rot_euler=(math.radians(-18.0), 0.0, 0.0),
        slats=6, mat_frame=MAT_ARMOR_DARK, mat_slat=MAT_MECH_FRAME,
    )
    add_beveled_box(
        bm, center=(0.0, 9.05, 25.4), size=(5.6, 1.45, 1.25),
        rot_euler=(math.radians(-26.0), 0.0, 0.0), bevel=0.08, segs=2, mat_idx=MAT_ARMOR_SNOW
    )
    for side in (-1.0, 1.0):
        add_beveled_box(
            bm, center=(side * 2.95, 8.75, 22.8), size=(1.65, 1.95, 4.4),
            rot_euler=(0.0, 0.0, math.radians(-side * 22.0)),
            bevel=0.08, segs=2, mat_idx=MAT_ARMOR_DARK
        )

    # Ventral Mechanical Undercarriage Spine, Twin Fuel/Reactor Drums & Thermal Exhausts
    add_beveled_box(
        bm, center=(0.0, -1.8, 14.75), size=(4.5, 15.8, 1.25),
        bevel=0.08, segs=1, mat_idx=MAT_MECH_FRAME
    )
    for side in (-1.0, 1.0):
        add_cylinder_between(
            bm, (side * 1.48, -8.2, 14.25), (side * 1.48, 2.8, 14.45),
            0.78, 0.78, segs=28, cap_bevel=0.05, mat_idx=MAT_MECH_FRAME
        )
        for yc in (-6.6, -3.8, -1.0, 1.6):
            add_cylinder_between(
                bm, (side * 1.48, yc - 0.22, 14.32), (side * 1.48, yc + 0.22, 14.33),
                0.88, 0.88, segs=28, cap_bevel=0.03, mat_idx=MAT_TRIM_OBSIDIAN
            )
    for yc in (-9.6, -5.0, -0.4, 4.0):
        add_beveled_box(
            bm, center=(0.0, yc, 14.15), size=(5.5, 0.65, 0.75),
            bevel=0.05, segs=1, mat_idx=MAT_TRIM_OBSIDIAN
        )
    add_beveled_box(
        bm, center=(0.0, -2.5, 14.02), size=(1.55, 2.6, 0.20),
        bevel=0.02, segs=1, mat_idx=MAT_VENT_GLOW
    )

    # Rear Stern Engine Block, Radiator Fin Bays & Exhaust Thruster Grates
    add_beveled_box(
        bm, center=(0.0, -13.45, 19.0), size=(5.5, 1.5, 4.3),
        rot_euler=(math.radians(14.0), 0.0, 0.0), bevel=0.10, segs=2, mat_idx=MAT_TRIM_OBSIDIAN
    )
    add_beveled_box(
        bm, center=(0.0, -13.2, 21.55), size=(4.9, 2.1, 0.65),
        rot_euler=(math.radians(22.0), 0.0, 0.0), bevel=0.08, segs=2, mat_idx=MAT_ARMOR_SNOW
    )
    for side in (-1.0, 1.0):
        add_beveled_box(
            bm, center=(side * 1.55, -14.25, 18.6), size=(1.85, 1.25, 2.50),
            bevel=0.06, segs=1, mat_idx=MAT_ARMOR_DARK
        )
        add_beveled_box(
            bm, center=(side * 1.55, -14.74, 18.6), size=(1.25, 0.24, 1.80),
            bevel=0.02, segs=1, mat_idx=MAT_VENT_GLOW
        )
        for k in range(7):
            x_fin = side * 1.55 - 0.60 + k * 0.20
            add_beveled_box(
                bm, center=(x_fin, -14.86, 18.6), size=(0.055, 0.40, 2.00),
                bevel=0.01, segs=1, mat_idx=MAT_TRIM_OBSIDIAN
            )
    add_beveled_box(
        bm, center=(0.0, -14.4, 16.5), size=(5.9, 0.85, 0.68),
        bevel=0.06, segs=1, mat_idx=MAT_MECH_FRAME
    )

    return finalize_bmesh_to_object(bm, "Walker_Hull_Torso", materials, parent=root)


# ---------------------------------------------------------------------------
# Sub-Assembly 2: Dorsal MegaCaliber Six (MC6) Heavy Turbolaser Cannon
# ---------------------------------------------------------------------------
def build_megacaliber_six_cannon(materials, root):
    bm = bmesh.new()

    # Deeply Integrated Dorsal Weapon Saddle nestled right into the Gorilla Shoulder Hump!
    add_beveled_box(
        bm, center=(0.0, -0.8, 28.0), size=(5.2, 12.0, 2.6),
        bevel=0.12, segs=2, mat_idx=MAT_TRIM_OBSIDIAN
    )

    # Sloped Armored Trunnion Cheek Shields + 32-Segment Elevation Gear Drums
    for side in (-1.0, 1.0):
        cheek_rings = [
            [(side * 2.25, -5.2, 27.6), (side * 2.25,  4.8, 28.2),
             (side * 2.25,  3.4, 33.2), (side * 2.25, -4.0, 32.8)],
            [(side * 3.18, -4.6, 27.9), (side * 3.18,  4.2, 28.5),
             (side * 2.95,  3.0, 32.5), (side * 2.95, -3.5, 32.1)],
        ]
        add_lofted_solid(bm, cheek_rings, mat_idx=MAT_ARMOR_DARK, bevel=0.10, bevel_segs=2)

        # Snow-dusted upper cheek cap
        add_beveled_box(
            bm, center=(side * 2.65, -0.2, 33.05), size=(0.95, 6.8, 0.45),
            rot_euler=(0.0, math.radians(-side * 12.0), 0.0),
            bevel=0.06, segs=1, mat_idx=MAT_ARMOR_SNOW
        )

        # Giant 32-segment Circular Elevation Gear Drum
        add_joint_drum(
            bm, center=(side * 3.30, 0.4, 30.9), axis_vec=(1.0, 0.0, 0.0),
            radius=1.58, width=1.18, segs=32,
            mat_body=MAT_MECH_FRAME, mat_flange=MAT_TRIM_OBSIDIAN,
            mat_cap=MAT_ARMOR_DARK, bolt_count=12,
        )

        # Heavy Hydraulic Elevation Rams anchoring to forward shoulder carapace
        add_hydraulic_piston(
            bm, (side * 3.65, 4.2, 27.8), (side * 3.20, 2.4, 31.8),
            cyl_radius=0.30, rod_radius=0.17
        )

    # Rear Kyber-Plasma Power Generator Drum, Radiator Fin Arrays & Coiled Power Feed Conduits
    add_cylinder_between(
        bm, (0.0, -11.2, 28.4), (0.0, -3.6, 29.5),
        1.98, 2.08, segs=32, cap_bevel=0.09, mat_idx=MAT_MECH_FRAME
    )
    add_cylinder_between(
        bm, (0.0, -11.9, 28.3), (0.0, -11.15, 28.42),
        1.48, 1.94, segs=32, cap_bevel=0.07, mat_idx=MAT_TRIM_OBSIDIAN
    )
    for yc in (-10.4, -9.2, -8.0, -6.8, -5.6, -4.4):
        z_y = 28.4 + (yc + 11.2) / 7.6 * 1.1
        add_cylinder_between(
            bm, (0.0, yc - 0.18, z_y), (0.0, yc + 0.18, z_y + 0.05),
            2.20, 2.20, segs=32, cap_bevel=0.04, mat_idx=MAT_TRIM_OBSIDIAN
        )
    # Snow-dusted dorsal generator hood
    add_beveled_box(
        bm, center=(0.0, -7.4, 31.25), size=(3.9, 7.2, 0.58),
        rot_euler=(math.radians(8.5), 0.0, 0.0), bevel=0.08, segs=2, mat_idx=MAT_ARMOR_SNOW
    )

    for side in (-1.0, 1.0):
        add_beveled_box(
            bm, center=(side * 2.20, -7.5, 28.4), size=(0.55, 5.6, 1.65),
            bevel=0.05, segs=1, mat_idx=MAT_TRIM_OBSIDIAN
        )
        add_beveled_box(
            bm, center=(side * 2.44, -7.5, 28.4), size=(0.12, 4.6, 0.36),
            bevel=0.02, segs=1, mat_idx=MAT_VENT_GLOW
        )
        for k in range(12):
            y_fin = -9.9 + k * 0.44
            add_beveled_box(
                bm, center=(side * 2.50, y_fin, 28.4), size=(0.45, 0.09, 1.85),
                bevel=0.012, segs=1, mat_idx=MAT_MECH_FRAME
            )

        # Signature Twin Massive Coiled Armored Power Feed Conduits!
        add_coiled_power_cable(
            bm,
            [
                (side * 2.75, -11.6, 23.2),
                (side * 3.50, -10.8, 25.8),
                (side * 3.60,  -8.2, 28.2),
                (side * 3.30,  -5.2, 30.2),
                (side * 2.35,  -2.8, 31.2),
            ],
            radius=0.40, segs=24, path_samples=30, coil_rings=22,
            mat_tube=MAT_MECH_FRAME, mat_ring=MAT_TRIM_OBSIDIAN,
        )
        add_coiled_power_cable(
            bm,
            [
                (side * 2.25, -10.4, 24.0),
                (side * 2.95,  -8.8, 26.2),
                (side * 2.88,  -5.8, 27.5),
                (side * 2.15,  -3.4, 28.6),
            ],
            radius=0.24, segs=20, path_samples=24, coil_rings=16,
            mat_tube=MAT_MECH_FRAME, mat_ring=MAT_ARMOR_DARK,
        )

    # --- Elevated MegaCaliber Six Breech & Long Heavy Artillery Barrel (+1.8 deg pitch) ---
    c_bm = bmesh.new()

    # Heavy Faceted Armored Breech Receiver (local Y: -4.6 -> +5.2)
    breech_rings = [
        [(-2.2, -4.6, -1.8), ( 2.2, -4.6, -1.8), ( 2.5, -4.6, -0.3), ( 2.3, -4.6,  2.3),
         ( 1.5, -4.6,  3.2), (-1.5, -4.6,  3.2), (-2.3, -4.6,  2.3), (-2.5, -4.6, -0.3)],
        [(-2.3,  1.6, -1.9), ( 2.3,  1.6, -1.9), ( 2.6,  1.6, -0.1), ( 2.4,  1.6,  2.5),
         ( 1.6,  1.6,  3.4), (-1.6,  1.6,  3.4), (-2.4,  1.6,  2.5), (-2.6,  1.6, -0.1)],
        [(-1.85, 5.4, -1.6), ( 1.85, 5.4, -1.6), ( 2.15, 5.4,  0.0), ( 1.95, 5.4,  2.1),
         ( 1.35, 5.4,  2.9), (-1.35, 5.4,  2.9), (-1.95, 5.4,  2.1), (-2.15, 5.4,  0.0)],
    ]
    add_lofted_solid(c_bm, breech_rings, mat_idx=MAT_ARMOR_DARK, bevel=0.11, bevel_segs=2)

    # Snow-dusted dorsal breech deck & elevated targeting rangefinder crown (Z = 36.05 m!)
    add_beveled_box(
        c_bm, center=(0.0, -0.2, 3.55), size=(3.2, 8.2, 0.50),
        bevel=0.08, segs=2, mat_idx=MAT_ARMOR_SNOW
    )
    add_beveled_box(
        c_bm, center=(0.0, 1.6, 4.15), size=(2.05, 3.6, 0.92),
        bevel=0.07, segs=2, mat_idx=MAT_TRIM_OBSIDIAN
    )
    add_beveled_box(
        c_bm, center=(0.0, 1.4, 4.62), size=(1.72, 3.0, 0.24),
        bevel=0.04, segs=1, mat_idx=MAT_ARMOR_SNOW
    )
    # Recessed deep-crimson targeting rangefinder optic slit
    add_beveled_box(
        c_bm, center=(0.0, 3.42, 4.15), size=(1.15, 0.14, 0.26),
        bevel=0.02, segs=1, mat_idx=MAT_VISOR_CRIMSON
    )

    # Outward-facing Breech Side Cooling Louvres & Heavy Recoil Guide Rails
    for side in (-1.0, 1.0):
        add_louver_bay(
            c_bm, center=(side * 2.58, -1.2, 1.0), size=(4.8, 0.42, 1.65),
            rot_euler=(0.0, 0.0, math.radians(-side * 90.0)),
            slats=8, mat_frame=MAT_TRIM_OBSIDIAN, mat_slat=MAT_MECH_FRAME,
        )
        add_beveled_box(
            c_bm, center=(side * 2.48, 2.4, -0.65), size=(0.56, 6.6, 0.64),
            bevel=0.05, segs=1, mat_idx=MAT_MECH_FRAME
        )

    # Heavy Angular Outer Armored Barrel Shroud (long commanding silhouette Y = 5.0 -> 13.0)
    shroud_rings = [
        [(-1.60,  5.0, -1.15), ( 1.60,  5.0, -1.15), ( 1.84,  5.0,  0.40), ( 1.48,  5.0,  1.95),
         ( 0.88,  5.0,  2.42), (-0.88,  5.0,  2.42), (-1.48,  5.0,  1.95), (-1.84,  5.0,  0.40)],
        [(-1.36, 13.0, -0.95), ( 1.36, 13.0, -0.95), ( 1.56, 13.0,  0.40), ( 1.26, 13.0,  1.64),
         ( 0.74, 13.0,  2.02), (-0.74, 13.0,  2.02), (-1.26, 13.0,  1.64), (-1.56, 13.0,  0.40)],
    ]
    add_lofted_solid(c_bm, shroud_rings, mat_idx=MAT_TRIM_OBSIDIAN, bevel=0.08, bevel_segs=2)

    # Snow-dusted upper shroud dorsal rib
    add_beveled_box(
        c_bm, center=(0.0, 8.9, 2.25), size=(1.60, 7.6, 0.30),
        rot_euler=(math.radians(-2.5), 0.0, 0.0), bevel=0.05, segs=1, mat_idx=MAT_ARMOR_SNOW
    )
    # Recessed Barrel Cooling Vent Louvres with subtle deep-crimson inner plasma glow
    for side in (-1.0, 1.0):
        for y_sl in (6.4, 8.2, 10.0, 11.8):
            add_beveled_box(
                c_bm, center=(side * 1.56, y_sl, 0.78), size=(0.16, 1.15, 0.32),
                bevel=0.02, segs=1, mat_idx=MAT_VENT_GLOW
            )
            for dy_bar in (-0.30, 0.0, 0.30):
                add_beveled_box(
                    c_bm, center=(side * 1.66, y_sl + dy_bar, 0.78), size=(0.12, 0.09, 0.44),
                    bevel=0.01, segs=1, mat_idx=MAT_TRIM_OBSIDIAN
                )

    # Main Massive 32-Segment Turbolaser Barrel Tube (local Y: 4.5 -> 18.6)
    add_cylinder_between(
        c_bm, (0.0, 4.5, 0.55), (0.0, 13.6, 0.55),
        1.20, 1.06, segs=32, cap_bevel=0.05, mat_idx=MAT_MECH_FRAME
    )
    add_cylinder_between(
        c_bm, (0.0, 13.2, 0.55), (0.0, 18.2, 0.55),
        0.98, 0.88, segs=32, cap_bevel=0.05, mat_idx=MAT_TRIM_OBSIDIAN
    )

    # 8 Heavy Beveled Cooling Flange Collars along Forward Barrel
    for k in range(8):
        yc = 12.8 + k * 0.68
        r_col = 1.26 - k * 0.022
        add_cylinder_between(
            c_bm, (0.0, yc - 0.14, 0.55), (0.0, yc + 0.14, 0.55),
            r_col, r_col, segs=32, cap_bevel=0.03, mat_idx=MAT_ARMOR_DARK
        )

    # Twin Heavy Lower Recoil-Absorber Tubes + Chrome Slide Rods
    for side in (-1.0, 1.0):
        add_cylinder_between(
            c_bm, (side * 0.98, 4.4, -0.95), (side * 0.98, 13.4, -0.95),
            0.38, 0.36, segs=24, cap_bevel=0.03, mat_idx=MAT_MECH_FRAME
        )
        add_cylinder_between(
            c_bm, (side * 0.98, 13.2, -0.95), (side * 0.98, 16.8, -0.95),
            0.22, 0.22, segs=24, cap_bevel=0.02, mat_idx=MAT_CHROME_PISTON
        )
    for yc in (13.4, 16.4):
        add_beveled_box(
            c_bm, center=(0.0, yc, -0.45), size=(2.50, 0.48, 1.38),
            bevel=0.05, segs=1, mat_idx=MAT_ARMOR_DARK
        )

    # Heavy Slotted Emitter Muzzle Crown + 4 Accelerator Prongs + Deep Crimson Bore Core
    add_ring_collar(
        c_bm, (0.0, 17.9, 0.55), (0.0, 19.35, 0.55),
        r_outer=1.15, r_inner=0.68, segs=32, bevel=0.04, mat_idx=MAT_TRIM_OBSIDIAN
    )
    add_ring_collar(
        c_bm, (0.0, 18.55, 0.55), (0.0, 19.20, 0.55),
        r_outer=1.26, r_inner=1.10, segs=32, bevel=0.03, mat_idx=MAT_ARMOR_DARK
    )
    add_cylinder_between(
        c_bm, (0.0, 17.85, 0.55), (0.0, 18.25, 0.55),
        0.66, 0.66, segs=28, cap_bevel=0.01, mat_idx=MAT_VISOR_CRIMSON
    )
    for ang_deg in (0.0, 90.0, 180.0, 270.0):
        ang = math.radians(ang_deg)
        ox = math.cos(ang) * 1.18
        oz = 0.55 + math.sin(ang) * 1.18
        add_beveled_box(
            c_bm, center=(ox, 18.92, oz), size=(0.24, 1.75, 0.54),
            rot_euler=(0.0, -ang + math.pi * 0.5, 0.0),
            bevel=0.03, segs=1, mat_idx=MAT_ARMOR_DARK
        )

    # Transform cannon assembly into world space (+1.8 deg menacing horizon elevation, crown at Z=36.05m)
    pivot_mat = (
        Matrix.Translation(Vector((0.0, 0.2, 31.30)))
        @ Euler((math.radians(1.8), 0.0, 0.0), "XYZ").to_matrix().to_4x4()
    )
    _merge_bm_preserve_mats(bm, c_bm, matrix=pivot_mat)

    return finalize_bmesh_to_object(bm, "Walker_Dorsal_MC6_Cannon", materials, parent=root)


# ---------------------------------------------------------------------------
# Sub-Assembly 3: Sleek Low-Slung Angular Simian Cockpit Head
# ---------------------------------------------------------------------------
def build_cockpit_head(materials, root):
    bm = bmesh.new()

    # Short Armored Hunched Gorilla Neck Collar connecting Chest (Y=8.8) -> Head (Y=11.0)
    for i in range(4):
        frac = float(i) / 3.0
        yc = 9.0 + frac * 2.05
        zc = 22.8 - frac * 0.45
        w_n = 3.2 - frac * 0.22
        h_n = 2.75 - frac * 0.18
        add_beveled_box(
            bm, center=(0.0, yc, zc), size=(w_n, 0.58, h_n),
            bevel=0.12, segs=1, mat_idx=MAT_MECH_FRAME
        )
        add_beveled_box(
            bm, center=(0.0, yc, zc + h_n * 0.48), size=(w_n * 0.86, 0.72, 0.40),
            rot_euler=(math.radians(-12.0), 0.0, 0.0),
            bevel=0.05, segs=1, mat_idx=MAT_ARMOR_DARK
        )

    for side in (-1.0, 1.0):
        add_hydraulic_piston(
            bm, (side * 2.20, 8.8, 22.2), (side * 2.05, 11.4, 21.6),
            cyl_radius=0.22, rod_radius=0.12
        )

    # Low-Slung, Broad, Sleek Forward-Wedge First Order AT-M6 Cockpit Head (Y=10.8 -> 17.6, Z=20.0 -> 25.4)
    head_stations = [
        # (y, z_bot, z_mid, z_brow, z_top, w_bot, w_mid, w_top)
        (10.8, 20.5, 22.2, 24.2, 25.3, 2.05, 3.05, 2.05),
        (13.2, 20.0, 22.1, 24.4, 25.5, 2.20, 3.20, 2.15),
        (15.4, 20.2, 22.0, 23.9, 24.8, 1.85, 2.68, 1.82),
        (16.9, 20.6, 21.9, 23.4, 24.0, 1.38, 2.05, 1.42),
        (17.5, 21.0, 21.8, 22.8, 23.2, 1.02, 1.48, 1.05),
    ]
    h_rings = []
    for (y, zb, zm, zbr, zt, wb, wm, wt) in head_stations:
        h_rings.append([
            (-wb, y, zb), ( wb, y, zb), ( wm, y, zm), ( wm * 0.90, y, zbr),
            ( wt, y, zt), (-wt, y, zt), (-wm * 0.90, y, zbr), (-wm, y, zm),
        ])
    add_lofted_solid(bm, h_rings, mat_idx=MAT_ARMOR_DARK, bevel=0.10, bevel_segs=2)

    # Heavy Sloped Armored Gorilla Brow Hood (snow-dusted upper dome!)
    add_beveled_box(
        bm, center=(0.0, 13.8, 25.35), size=(4.35, 5.2, 0.58),
        rot_euler=(math.radians(-12.0), 0.0, 0.0), bevel=0.09, segs=2, mat_idx=MAT_ARMOR_SNOW
    )
    add_beveled_box(
        bm, center=(0.0, 16.85, 24.05), size=(3.95, 2.35, 0.62),
        rot_euler=(math.radians(-22.0), 0.0, 0.0), bevel=0.07, segs=2, mat_idx=MAT_TRIM_OBSIDIAN
    )

    # Razor-Narrow Deep-Recessed Blood-Crimson Slit Visor + Obsidian Frame + 5 Vertical Mullions
    add_beveled_box(
        bm, center=(0.0, 17.30, 22.98), size=(3.75, 0.85, 0.72),
        rot_euler=(math.radians(-8.0), 0.0, 0.0), bevel=0.05, segs=1, mat_idx=MAT_TRIM_OBSIDIAN
    )
    add_beveled_box(
        bm, center=(0.0, 17.68, 22.96), size=(3.15, 0.16, 0.30),
        rot_euler=(math.radians(-8.0), 0.0, 0.0), bevel=0.015, segs=1, mat_idx=MAT_VISOR_CRIMSON
    )
    for side in (-1.0, 1.0):
        add_beveled_box(
            bm, center=(side * 2.02, 16.72, 23.02), size=(0.18, 1.35, 0.28),
            rot_euler=(0.0, 0.0, math.radians(-side * 28.0)),
            bevel=0.015, segs=1, mat_idx=MAT_VISOR_CRIMSON
        )
    for x_mul in (-1.15, -0.58, 0.0, 0.58, 1.15):
        add_beveled_box(
            bm, center=(x_mul, 17.76, 22.96), size=(0.085, 0.16, 0.42),
            rot_euler=(math.radians(-8.0), 0.0, 0.0), bevel=0.012, segs=1, mat_idx=MAT_TRIM_OBSIDIAN
        )

    # Heavy Broad Wedge-Snout / Chin Glacis beneath Visor
    add_beveled_box(
        bm, center=(0.0, 16.05, 21.25), size=(3.75, 3.25, 1.55),
        rot_euler=(math.radians(10.0), 0.0, 0.0), bevel=0.09, segs=2, mat_idx=MAT_ARMOR_DARK
    )
    add_beveled_box(
        bm, center=(0.0, 17.55, 21.38), size=(2.55, 0.58, 1.05),
        rot_euler=(math.radians(14.0), 0.0, 0.0), bevel=0.06, segs=2, mat_idx=MAT_TRIM_OBSIDIAN
    )
    # Ventral Sensor Turret Pod under Chin (with crisp ice-blue optical sensor lens)
    add_cylinder_between(
        bm, (0.0, 14.3, 19.65), (0.0, 14.3, 20.30),
        0.78, 0.92, segs=24, cap_bevel=0.07, mat_idx=MAT_TRIM_OBSIDIAN
    )
    add_cylinder_between(
        bm, (0.0, 14.85, 19.90), (0.0, 15.22, 19.90),
        0.20, 0.17, segs=24, cap_bevel=0.02, mat_idx=MAT_OPTIC_ICE
    )

    # Sleek Sloped Angular Side Cheek Shrouds + Cheek Medium Blasters
    for side in (-1.0, 1.0):
        add_beveled_box(
            bm, center=(side * 2.98, 13.5, 22.5), size=(0.58, 4.4, 2.75),
            rot_euler=(0.0, math.radians(-side * 12.0), math.radians(-side * 10.0)),
            bevel=0.08, segs=2, mat_idx=MAT_ARMOR_DARK
        )
        add_joint_drum(
            bm, center=(side * 3.30, 13.5, 22.0), axis_vec=(1.0, 0.0, 0.0),
            radius=0.62, width=0.52, segs=24,
            mat_body=MAT_MECH_FRAME, mat_flange=MAT_TRIM_OBSIDIAN,
            mat_cap=MAT_ARMOR_DARK, bolt_count=6,
        )
        add_beveled_box(
            bm, center=(side * 3.58, 14.2, 22.0), size=(0.48, 1.55, 0.52),
            bevel=0.04, segs=1, mat_idx=MAT_TRIM_OBSIDIAN
        )
        add_cylinder_between(
            bm, (side * 3.58, 14.85, 22.0), (side * 3.58, 17.25, 22.0),
            0.17, 0.12, segs=24, cap_bevel=0.02, mat_idx=MAT_MECH_FRAME
        )
        add_ring_collar(
            bm, (side * 3.58, 17.05, 22.0), (side * 3.58, 17.55, 22.0),
            r_outer=0.18, r_inner=0.10, segs=24, bevel=0.015, mat_idx=MAT_TRIM_OBSIDIAN
        )

    # Twin Heavy Chin-Mounted Laser Cannons
    for side in (-1.0, 1.0):
        xc = side * 1.32
        zc = 20.55
        add_beveled_box(
            bm, center=(xc, 15.4, zc + 0.14), size=(0.78, 2.45, 0.80),
            bevel=0.05, segs=1, mat_idx=MAT_TRIM_OBSIDIAN
        )
        add_cylinder_between(
            bm, (xc, 16.2, zc), (xc, 17.85, zc),
            0.30, 0.27, segs=24, cap_bevel=0.03, mat_idx=MAT_MECH_FRAME
        )
        add_cylinder_between(
            bm, (xc, 17.75, zc), (xc, 19.35, zc),
            0.22, 0.18, segs=24, cap_bevel=0.02, mat_idx=MAT_TRIM_OBSIDIAN
        )
        for yc in (16.65, 17.15, 17.60):
            add_cylinder_between(
                bm, (xc, yc - 0.08, zc), (xc, yc + 0.08, zc),
                0.35, 0.35, segs=24, cap_bevel=0.018, mat_idx=MAT_ARMOR_DARK
            )
        add_ring_collar(
            bm, (xc, 19.15, zc), (xc, 19.65, zc),
            r_outer=0.25, r_inner=0.14, segs=24, bevel=0.02, mat_idx=MAT_ARMOR_DARK
        )

    # Dorsal Escape Hatch + Twin Swept Comm Blade Antennas
    add_cylinder_between(
        bm, (0.0, 12.6, 25.55), (0.0, 12.6, 25.85),
        0.85, 0.78, segs=24, cap_bevel=0.04, mat_idx=MAT_TRIM_OBSIDIAN
    )
    for side in (-1.0, 1.0):
        add_beveled_box(
            bm, center=(side * 1.55, 11.8, 26.25), size=(0.12, 0.52, 1.85),
            rot_euler=(math.radians(-22.0), math.radians(side * 10.0), 0.0),
            bevel=0.02, segs=1, mat_idx=MAT_TRIM_OBSIDIAN
        )

    return finalize_bmesh_to_object(bm, "Walker_Cockpit_Head", materials, parent=root)


# ---------------------------------------------------------------------------
# Sub-Assembly 4: Massive Gorilla Forelegs with Sweeping Cable-Cutter Prows
# ---------------------------------------------------------------------------
def build_gorilla_foreleg(side, foot_y, materials, root):
    """Film-reference AT-M6 simian knuckle-walking foreleg:
    - Dramatic forward-jutting elbow (+3.4m ahead of wrist!) for unmistakable gorilla bend
    - Continuous sweeping beveled armored cable-cutter shin prow (sleek wedge, NOT brick teeth!)
    - Clenched gorilla knuckle-walking armored forefoot firmly planted at Z = 0.00 m
    """
    bm = bmesh.new()
    tag = "L" if side < 0.0 else "R"

    # Pronounced Gorilla-Stance Kinematics
    p_shoulder = Vector((side * 5.05, 4.4, 22.4))
    p_elbow = Vector((side * 6.15, foot_y + 2.95, 14.4))
    p_wrist = Vector((side * 6.20, foot_y - 0.65, 3.85))
    p_foot = Vector((side * 6.25, foot_y + 0.15, 0.0))

    # 1. Massive Armored Shoulder Drum & Broad Sloped Snow-Dusted Gorilla Pauldron
    add_cylinder_between(
        bm, Vector((side * 3.8, 4.4, 22.4)), Vector((side * 5.3, 4.4, 22.4)),
        2.25, 2.15, segs=32, cap_bevel=0.08, mat_idx=MAT_MECH_FRAME
    )
    add_joint_drum(
        bm, center=p_shoulder, axis_vec=(1.0, 0.0, 0.0),
        radius=2.22, width=2.55, segs=32,
        mat_body=MAT_MECH_FRAME, mat_flange=MAT_TRIM_OBSIDIAN,
        mat_cap=MAT_ARMOR_DARK, bolt_count=12,
    )
    # Huge First Order Armored Shoulder Pauldron Shield (snow-dusted upper ridge!)
    add_beveled_box(
        bm, center=(side * 5.45, 4.55, 25.15), size=(3.45, 5.6, 1.30),
        rot_euler=(math.radians(8.0), math.radians(-side * 18.0), 0.0),
        bevel=0.14, segs=2, mat_idx=MAT_ARMOR_SNOW
    )
    add_beveled_box(
        bm, center=(side * 6.50, 4.55, 23.35), size=(1.05, 5.2, 3.85),
        rot_euler=(0.0, math.radians(-side * 12.0), 0.0),
        bevel=0.10, segs=2, mat_idx=MAT_ARMOR_DARK
    )
    add_hydraulic_piston(
        bm, (side * 3.75, 1.6, 26.2), (side * 5.65, 2.5, 23.0),
        cyl_radius=0.30, rod_radius=0.17
    )

    # 2. Broad Muscular Upper Arm (Shoulder -> Forward-Bent Elbow)
    u_len = (p_elbow - p_shoulder).length
    u_mid = (p_shoulder + p_elbow) * 0.5
    u_mat = Matrix.Translation(u_mid) @ _limb_basis(p_shoulder, p_elbow)

    ua_bm = bmesh.new()
    add_beveled_box(
        ua_bm, center=(0.0, 0.0, 0.0), size=(2.25, 2.95, u_len * 0.92),
        bevel=0.10, segs=1, mat_idx=MAT_MECH_FRAME
    )
    # Heavy outer & inner beveled armor slabs
    add_beveled_box(
        ua_bm, center=(side * 1.22, 0.12, 0.0), size=(0.76, 3.45, u_len * 0.86),
        bevel=0.10, segs=2, mat_idx=MAT_ARMOR_DARK
    )
    add_beveled_box(
        ua_bm, center=(-side * 1.12, 0.0, 0.0), size=(0.54, 2.75, u_len * 0.80),
        bevel=0.07, segs=1, mat_idx=MAT_TRIM_OBSIDIAN
    )
    # Heavy front armored bicep prow + snow-dusted upper edge
    add_beveled_box(
        ua_bm, center=(0.0, 1.58, 0.0), size=(1.95, 0.72, u_len * 0.84),
        bevel=0.09, segs=2, mat_idx=MAT_ARMOR_DARK
    )
    add_beveled_box(
        ua_bm, center=(side * 0.45, 1.48, u_len * 0.14), size=(1.85, 0.72, u_len * 0.42),
        bevel=0.07, segs=2, mat_idx=MAT_ARMOR_SNOW
    )
    _merge_bm_preserve_mats(bm, ua_bm, matrix=u_mat)

    for x_off in (-0.56, 0.56):
        add_hydraulic_piston(
            bm,
            p_shoulder + Vector((x_off * 0.85, -1.75, -0.4)),
            p_elbow + Vector((x_off * 0.85, -1.75, 0.9)),
            cyl_radius=0.30, rod_radius=0.17,
        )

    # 3. Massive 32-Segment Elbow Joint Drum + Heavy Forward Armored Elbow Cowl
    add_joint_drum(
        bm, center=p_elbow, axis_vec=(1.0, 0.0, 0.0),
        radius=2.02, width=2.95, segs=32,
        mat_body=MAT_MECH_FRAME, mat_flange=MAT_TRIM_OBSIDIAN,
        mat_cap=MAT_ARMOR_DARK, bolt_count=12,
    )
    add_beveled_box(
        bm, center=p_elbow + Vector((0.0, 1.85, 0.55)), size=(2.75, 1.35, 2.65),
        rot_euler=(math.radians(-16.0), 0.0, 0.0), bevel=0.10, segs=2, mat_idx=MAT_ARMOR_DARK
    )
    add_beveled_box(
        bm, center=p_elbow + Vector((0.0, 1.65, 1.88)), size=(2.65, 1.65, 0.48),
        rot_euler=(math.radians(14.0), 0.0, 0.0), bevel=0.08, segs=2, mat_idx=MAT_ARMOR_SNOW
    )

    # 4. Massive Backward-Sweeping Lower Forearm + SLEEK FILM-REFERENCE CABLE-CUTTER PROW!
    f_len = (p_wrist - p_elbow).length
    f_mid = (p_elbow + p_wrist) * 0.5
    f_mat = Matrix.Translation(f_mid) @ _limb_basis(p_elbow, p_wrist)

    fa_bm = bmesh.new()
    # Heavy internal forearm structural beam
    add_beveled_box(
        fa_bm, center=(0.0, -0.25, 0.0), size=(2.30, 2.55, f_len * 0.94),
        bevel=0.10, segs=1, mat_idx=MAT_MECH_FRAME
    )
    # Thick outer & inner armored forearm cheek fairings
    add_beveled_box(
        fa_bm, center=(side * 1.26, 0.15, 0.0), size=(0.64, 3.15, f_len * 0.88),
        bevel=0.09, segs=2, mat_idx=MAT_ARMOR_DARK
    )
    add_beveled_box(
        fa_bm, center=(-side * 1.18, 0.10, 0.0), size=(0.56, 2.85, f_len * 0.86),
        bevel=0.08, segs=2, mat_idx=MAT_ARMOR_DARK
    )

    # ICONIC AT-M6 SWEEPING CONTINUOUS ARMORED CABLE-CUTTER COWLING (sleek angular prow!)
    # Curved heavy durasteel blade-wedge sweeping cleanly from elbow down to knuckle-wrist
    cutter_stations = [
        # (z_local, y_back, y_mid, y_tip, w_back, w_mid, w_tip)
        ( f_len * 0.45, 0.65, 1.95, 2.75, 1.44, 0.94, 0.24),
        ( f_len * 0.22, 0.65, 2.45, 3.55, 1.52, 1.02, 0.20),
        (-f_len * 0.05, 0.65, 2.55, 3.72, 1.50, 0.98, 0.18),
        (-f_len * 0.30, 0.65, 2.15, 3.05, 1.38, 0.88, 0.20),
        (-f_len * 0.48, 0.60, 1.45, 2.05, 1.22, 0.78, 0.26),
    ]
    c_rings = []
    for (zl, yb, ym, yt, wb, wm, wt) in cutter_stations:
        c_rings.append([
            (-wb, yb, zl), ( wb, yb, zl), ( wm, ym, zl),
            ( wt, yt, zl), (-wt, yt, zl), (-wm, ym, zl),
        ])
    add_lofted_solid(fa_bm, c_rings, mat_idx=MAT_ARMOR_DARK, bevel=0.08, bevel_segs=2)

    # Continuous Hardened Obsidian Cable-Shearing Spine Blade along the Prow Edge!
    blade_stations = [
        ( f_len * 0.40, 2.40, 3.00, 0.28, 0.07),
        ( f_len * 0.20, 3.15, 3.88, 0.26, 0.06),
        (-f_len * 0.05, 3.32, 4.08, 0.25, 0.06),
        (-f_len * 0.30, 2.70, 3.38, 0.26, 0.07),
        (-f_len * 0.44, 1.85, 2.40, 0.28, 0.09),
    ]
    b_rings = []
    for (zl, yb, yt, wb, wt) in blade_stations:
        b_rings.append([(-wb, yb, zl), (wb, yb, zl), (wt, yt, zl), (-wt, yt, zl)])
    add_lofted_solid(fa_bm, b_rings, mat_idx=MAT_TRIM_OBSIDIAN, bevel=0.03, bevel_segs=1)

    # 4 Flush Armored Structural Straps bracing the Cable-Cutter Fairing (clean, flush!)
    for frac in (-0.30, -0.08, 0.14, 0.34):
        zl = frac * f_len
        y_strap = 1.95 + 0.32 * math.cos(frac * math.pi * 1.2)
        add_beveled_box(
            fa_bm, center=(0.0, y_strap, zl), size=(2.95, 1.55, 0.32),
            bevel=0.04, segs=1, mat_idx=MAT_TRIM_OBSIDIAN
        )

    _merge_bm_preserve_mats(bm, fa_bm, matrix=f_mat)

    # Twin Heavy Rear Forearm Hydraulic Shock Struts + Elbow Hose
    for x_off in (-0.68, 0.68):
        add_hydraulic_piston(
            bm,
            p_elbow + Vector((x_off, -1.75, -0.75)),
            p_wrist + Vector((x_off, -1.55, 0.90)),
            cyl_radius=0.32, rod_radius=0.18,
        )
    add_coiled_power_cable(
        bm,
        [
            p_elbow + Vector((side * 1.05, -1.55, 2.3)),
            p_elbow + Vector((side * 1.35, -2.55, 0.2)),
            p_elbow + Vector((side * 1.15, -1.95, -2.3)),
        ],
        radius=0.22, segs=20, path_samples=18, coil_rings=12,
        mat_tube=MAT_MECH_FRAME, mat_ring=MAT_TRIM_OBSIDIAN,
    )

    # 5. Massive 28-Segment Wrist Drum + Clenched Gorilla Knuckle-Walking Forefoot (Z = 0.00 m!)
    add_joint_drum(
        bm, center=p_wrist, axis_vec=(1.0, 0.0, 0.0),
        radius=1.52, width=2.75, segs=28,
        mat_body=MAT_MECH_FRAME, mat_flange=MAT_TRIM_OBSIDIAN,
        mat_cap=MAT_ARMOR_DARK, bolt_count=10,
    )

    # Massive Forward-Curving Gorilla Fist / Knuckle-Arch Cowl (Wrist Z=3.85 -> Foot Z=1.15)
    knuckle_rings = [
        [(p_foot.x - 1.65, p_foot.y - 2.05, 1.05), (p_foot.x + 1.65, p_foot.y - 2.05, 1.05),
         (p_foot.x + 1.85, p_foot.y + 1.85, 1.05), (p_foot.x - 1.85, p_foot.y + 1.85, 1.05)],
        [(p_foot.x - 1.55, p_foot.y - 1.95, 2.65), (p_foot.x + 1.55, p_foot.y - 1.95, 2.65),
         (p_foot.x + 1.72, p_foot.y + 1.55, 2.75), (p_foot.x - 1.72, p_foot.y + 1.55, 2.75)],
        [(p_wrist.x - 1.32, p_wrist.y - 1.25, 4.05), (p_wrist.x + 1.32, p_wrist.y - 1.25, 4.05),
         (p_wrist.x + 1.38, p_wrist.y + 1.45, 4.15), (p_wrist.x - 1.38, p_wrist.y + 1.45, 4.15)],
    ]
    add_lofted_solid(bm, knuckle_rings, mat_idx=MAT_ARMOR_DARK, bevel=0.12, bevel_segs=2)

    # Snow-dusted heavy forward knuckle shield
    add_beveled_box(
        bm, center=(p_foot.x, p_foot.y + 0.85, 2.85), size=(3.65, 2.35, 0.56),
        rot_euler=(math.radians(24.0), 0.0, 0.0), bevel=0.09, segs=2, mat_idx=MAT_ARMOR_SNOW
    )

    # Heavy Broad Beveled Forefoot Base Sole (STRICTLY Z = 0.00 m!)
    sole_h = 1.12
    add_beveled_box(
        bm, center=(p_foot.x, p_foot.y - 0.10, sole_h * 0.5), size=(3.95, 4.45, sole_h),
        bevel=0.11, segs=2, mat_idx=MAT_TRIM_OBSIDIAN
    )

    # 3 Broad Clenched Gorilla Knuckle-Blocks + 2 Flanking Side Stabilizers + Rear Heel (ALL flat at Z=0.00m!)
    knuckle_pads = [
        # (dx, dy, yaw_deg, w, l, h)
        (-1.12,  2.25,   8.0, 1.38, 1.85, 1.05),
        ( 0.00,  2.42,   0.0, 1.35, 1.90, 1.08),
        ( 1.12,  2.25,  -8.0, 1.38, 1.85, 1.05),
        (-1.95,  0.25,  22.0, 1.05, 1.85, 0.92),
        ( 1.95,  0.25, -22.0, 1.05, 1.85, 0.92),
        ( 0.00, -2.35,   0.0, 2.35, 1.55, 0.96),
    ]
    for (dx, dy, yaw, tw, tl, th) in knuckle_pads:
        add_beveled_box(
            bm, center=(p_foot.x + dx, p_foot.y + dy, th * 0.5),
            size=(tw, tl, th), rot_euler=(0.0, 0.0, math.radians(yaw)),
            bevel=0.09, segs=2, mat_idx=MAT_ARMOR_DARK,
        )
        add_beveled_box(
            bm, center=(p_foot.x + dx * 0.90, p_foot.y + dy * 0.90, th + 0.16),
            size=(tw * 0.80, tl * 0.72, 0.34), rot_euler=(0.0, 0.0, math.radians(yaw)),
            bevel=0.05, segs=1, mat_idx=MAT_ARMOR_SNOW,
        )
    for dx, dy in ((-1.10, 2.0), (0.0, 2.15), (1.10, 2.0), (0.0, -2.0)):
        add_hydraulic_piston(
            bm,
            (p_foot.x + dx * 0.55, p_foot.y + dy * 0.45, 2.45),
            (p_foot.x + dx * 0.92, p_foot.y + dy * 0.92, 1.15),
            cyl_radius=0.14, rod_radius=0.08,
        )

    return finalize_bmesh_to_object(bm, "Walker_Foreleg_" + tag, materials, parent=root)


# ---------------------------------------------------------------------------
# Sub-Assembly 5: Heavy Rear Stride Legs (Left & Right)
# ---------------------------------------------------------------------------
def build_rear_leg(side, foot_y, materials, root):
    bm = bmesh.new()
    tag = "L" if side < 0.0 else "R"

    p_hip = Vector((side * 4.35, -7.8, 17.8))
    p_knee = Vector((side * 5.25, foot_y - 1.55, 10.1))
    p_ankle = Vector((side * 5.45, foot_y - 0.10, 2.75))
    p_foot = Vector((side * 5.50, foot_y + 0.15, 0.0))

    # 1. Rear Hip Drum & Armored Hip Skirt Guard
    add_cylinder_between(
        bm, Vector((side * 3.1, -7.8, 17.8)), Vector((side * 4.6, -7.8, 17.8)),
        1.70, 1.62, segs=28, cap_bevel=0.06, mat_idx=MAT_MECH_FRAME
    )
    add_joint_drum(
        bm, center=p_hip, axis_vec=(1.0, 0.0, 0.0),
        radius=1.74, width=2.15, segs=28,
        mat_body=MAT_MECH_FRAME, mat_flange=MAT_TRIM_OBSIDIAN,
        mat_cap=MAT_ARMOR_DARK, bolt_count=10,
    )
    add_beveled_box(
        bm, center=(side * 4.85, -7.8, 20.15), size=(2.30, 4.35, 0.95),
        rot_euler=(math.radians(10.0), math.radians(-side * 16.0), 0.0),
        bevel=0.10, segs=2, mat_idx=MAT_ARMOR_SNOW
    )

    # 2. Heavy Angled Upper Thigh Strut (Hip -> Knee)
    t_mid = (p_hip + p_knee) * 0.5
    t_len = (p_knee - p_hip).length
    t_mat = Matrix.Translation(t_mid) @ _limb_basis(p_hip, p_knee)

    th_bm = bmesh.new()
    add_beveled_box(
        th_bm, center=(0.0, 0.0, 0.0), size=(1.78, 2.45, t_len * 0.92),
        bevel=0.09, segs=1, mat_idx=MAT_MECH_FRAME
    )
    add_beveled_box(
        th_bm, center=(side * 0.98, 0.10, 0.0), size=(0.60, 2.85, t_len * 0.85),
        bevel=0.08, segs=2, mat_idx=MAT_ARMOR_DARK
    )
    add_beveled_box(
        th_bm, center=(0.0, 1.34, 0.0), size=(1.55, 0.56, t_len * 0.82),
        bevel=0.07, segs=2, mat_idx=MAT_ARMOR_DARK
    )
    add_beveled_box(
        th_bm, center=(side * 1.24, 0.0, 0.0), size=(0.24, 1.65, t_len * 0.45),
        bevel=0.04, segs=1, mat_idx=MAT_TRIM_OBSIDIAN
    )
    _merge_bm_preserve_mats(bm, th_bm, matrix=t_mat)

    add_hydraulic_piston(
        bm, p_hip + Vector((0.0, -1.55, -0.35)), p_knee + Vector((0.0, -1.45, 0.75)),
        cyl_radius=0.26, rod_radius=0.15
    )

    # 3. 28-Segment Circular Rear Knee Drum + Armored Knee Shield
    add_joint_drum(
        bm, center=p_knee, axis_vec=(1.0, 0.0, 0.0),
        radius=1.54, width=2.28, segs=28,
        mat_body=MAT_MECH_FRAME, mat_flange=MAT_TRIM_OBSIDIAN,
        mat_cap=MAT_ARMOR_DARK, bolt_count=10,
    )
    add_beveled_box(
        bm, center=p_knee + Vector((0.0, 1.45, 0.25)), size=(2.15, 0.96, 2.05),
        rot_euler=(math.radians(-14.0), 0.0, 0.0), bevel=0.08, segs=2, mat_idx=MAT_ARMOR_DARK
    )
    add_beveled_box(
        bm, center=p_knee + Vector((0.0, 1.22, 1.32)), size=(2.05, 1.22, 0.36),
        rot_euler=(math.radians(10.0), 0.0, 0.0), bevel=0.06, segs=1, mat_idx=MAT_ARMOR_SNOW
    )

    # 4. Lower Rear Shin Strut (Knee -> Ankle) + Twin Parallel Hydraulic Pistons
    s_mid = (p_knee + p_ankle) * 0.5
    s_len = (p_ankle - p_knee).length
    s_mat = Matrix.Translation(s_mid) @ _limb_basis(p_knee, p_ankle)

    sh_bm = bmesh.new()
    add_beveled_box(
        sh_bm, center=(0.0, 0.0, 0.0), size=(1.65, 2.05, s_len * 0.92),
        bevel=0.08, segs=1, mat_idx=MAT_MECH_FRAME
    )
    add_beveled_box(
        sh_bm, center=(0.0, 1.15, 0.0), size=(1.88, 0.76, s_len * 0.86),
        bevel=0.08, segs=2, mat_idx=MAT_ARMOR_DARK
    )
    add_beveled_box(
        sh_bm, center=(0.0, 1.50, 0.0), size=(0.76, 0.48, s_len * 0.80),
        bevel=0.06, segs=1, mat_idx=MAT_TRIM_OBSIDIAN
    )
    for sx in (-1.0, 1.0):
        add_beveled_box(
            sh_bm, center=(sx * 0.94, 0.15, 0.0), size=(0.44, 2.10, s_len * 0.84),
            bevel=0.06, segs=1, mat_idx=MAT_ARMOR_DARK
        )
    _merge_bm_preserve_mats(bm, sh_bm, matrix=s_mat)

    for x_off in (-0.50, 0.50):
        add_hydraulic_piston(
            bm,
            p_knee + Vector((x_off, -1.35, -0.55)),
            p_ankle + Vector((x_off, -1.22, 0.55)),
            cyl_radius=0.23, rod_radius=0.13,
        )

    # 5. 28-Segment Ankle Drum + Heavy 4-Toed Rear Armored Foot (STRICTLY Z = 0.00 m!)
    add_joint_drum(
        bm, center=p_ankle, axis_vec=(1.0, 0.0, 0.0),
        radius=1.24, width=2.15, segs=28,
        mat_body=MAT_MECH_FRAME, mat_flange=MAT_TRIM_OBSIDIAN,
        mat_cap=MAT_ARMOR_DARK, bolt_count=8,
    )
    add_beveled_box(
        bm, center=(p_foot.x, p_foot.y - 0.15, 1.80), size=(2.35, 2.45, 1.48),
        bevel=0.09, segs=2, mat_idx=MAT_ARMOR_DARK
    )

    r_sole_h = 0.98
    add_beveled_box(
        bm, center=(p_foot.x, p_foot.y, r_sole_h * 0.5), size=(3.25, 3.80, r_sole_h),
        bevel=0.09, segs=2, mat_idx=MAT_TRIM_OBSIDIAN
    )
    add_beveled_box(
        bm, center=(p_foot.x, p_foot.y, 1.15), size=(2.85, 3.15, 0.42),
        bevel=0.06, segs=1, mat_idx=MAT_ARMOR_SNOW
    )

    rear_toes = [
        ( 0.00,  2.20,   0.0, 1.30, 1.70, 0.88),
        (-1.45,  1.65,  30.0, 1.18, 1.58, 0.82),
        ( 1.45,  1.65, -30.0, 1.18, 1.58, 0.82),
        ( 0.00, -2.10,   0.0, 1.85, 1.52, 0.88),
    ]
    for (dx, dy, yaw, tw, tl, th) in rear_toes:
        add_beveled_box(
            bm, center=(p_foot.x + dx, p_foot.y + dy, th * 0.5),
            size=(tw, tl, th), rot_euler=(0.0, 0.0, math.radians(yaw)),
            bevel=0.08, segs=2, mat_idx=MAT_ARMOR_DARK,
        )
        add_beveled_box(
            bm, center=(p_foot.x + dx * 0.88, p_foot.y + dy * 0.88, th + 0.14),
            size=(tw * 0.78, tl * 0.68, 0.28), rot_euler=(0.0, 0.0, math.radians(yaw)),
            bevel=0.04, segs=1, mat_idx=MAT_ARMOR_SNOW,
        )
        add_hydraulic_piston(
            bm,
            (p_foot.x + dx * 0.45, p_foot.y + dy * 0.40, 2.05),
            (p_foot.x + dx * 0.84, p_foot.y + dy * 0.84, th + 0.08),
            cyl_radius=0.12, rod_radius=0.07,
        )

    return finalize_bmesh_to_object(bm, "Walker_RearLeg_" + tag, materials, parent=root)


# ---------------------------------------------------------------------------
# Sub-Assembly 6: Garrison Greebles, Sensors, Antennas & Armored Conduits
# ---------------------------------------------------------------------------
def build_greebles_and_sensors(materials, root):
    bm = bmesh.new()

    for side in (-1.0, 1.0):
        # Rear Dorsal Communications Mast & Tactical Dipole Array
        add_beveled_box(
            bm, center=(side * 3.25, -9.8, 24.1), size=(0.82, 1.35, 0.85),
            bevel=0.05, segs=1, mat_idx=MAT_TRIM_OBSIDIAN
        )
        add_cylinder_between(
            bm, (side * 3.25, -9.8, 24.45), (side * 3.25, -10.35, 29.6),
            0.14, 0.045, segs=24, cap_bevel=0.012, mat_idx=MAT_MECH_FRAME
        )
        for z_bar in (27.4, 28.6):
            add_cylinder_between(
                bm, (side * 3.25 - 0.55, -10.15, z_bar), (side * 3.25 + 0.55, -10.15, z_bar),
                0.04, 0.04, segs=16, cap_bevel=0.0, mat_idx=MAT_TRIM_OBSIDIAN
            )

        # Heavy Drop-Ship Lifting Lugs along Dorsal Carapace
        for yc, zc in ((-8.0, 24.6), (-2.0, 27.5), (4.6, 29.1)):
            add_beveled_box(
                bm, center=(side * 3.05, yc, zc), size=(0.35, 0.95, 0.55),
                bevel=0.04, segs=1, mat_idx=MAT_TRIM_OBSIDIAN
            )
            add_cylinder_between(
                bm, (side * 2.80, yc, zc + 0.12), (side * 3.30, yc, zc + 0.12),
                0.12, 0.12, segs=16, cap_bevel=0.01, mat_idx=MAT_CHROME_PISTON
            )

        # Armored External Flank Conduit Pipes
        add_coiled_power_cable(
            bm,
            [
                (side * 4.45, -8.5, 22.8),
                (side * 4.72, -4.5, 23.8),
                (side * 4.85,  0.5, 25.0),
                (side * 4.75,  4.8, 25.8),
            ],
            radius=0.18, segs=20, path_samples=20, coil_rings=14,
            mat_tube=MAT_MECH_FRAME, mat_ring=MAT_TRIM_OBSIDIAN,
        )

        # Maintenance Ladder Grab-Handles
        for z_rung in (18.2, 18.8, 19.4, 20.0):
            add_beveled_box(
                bm, center=(side * 4.92, 1.45, z_rung), size=(0.16, 0.65, 0.08),
                bevel=0.015, segs=1, mat_idx=MAT_CHROME_PISTON
            )

    return finalize_bmesh_to_object(bm, "Walker_Greebles_Sensors", materials, parent=root)


# ---------------------------------------------------------------------------
# Scene Utility, Stats, Export & Blender 5.3 EEVEE Re-Import Hero Render
# ---------------------------------------------------------------------------
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def compute_scene_stats():
    min_co = Vector((1e9, 1e9, 1e9))
    max_co = Vector((-1e9, -1e9, -1e9))
    total_verts = 0
    total_polys = 0
    total_tris = 0
    mesh_objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]

    for obj in mesh_objs:
        me = obj.data
        total_verts += len(me.vertices)
        total_polys += len(me.polygons)
        for p in me.polygons:
            total_tris += max(1, len(p.vertices) - 2)
        mw = obj.matrix_world
        for v in me.vertices:
            wco = mw @ v.co
            if wco.x < min_co.x: min_co.x = wco.x
            if wco.y < min_co.y: min_co.y = wco.y
            if wco.z < min_co.z: min_co.z = wco.z
            if wco.x > max_co.x: max_co.x = wco.x
            if wco.y > max_co.y: max_co.y = wco.y
            if wco.z > max_co.z: max_co.z = wco.z

    return {
        "mesh_count": len(mesh_objs),
        "verts": total_verts,
        "polys": total_polys,
        "tris": total_tris,
        "min": min_co,
        "max": max_co,
        "size": max_co - min_co,
    }


def export_walker_glb(filepath):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    try:
        bpy.ops.file.pack_all()
    except Exception:
        pass

    valid_props = set(bpy.ops.export_scene.gltf.get_rna_type().properties.keys())
    kwargs = {
        "filepath": filepath,
        "export_format": "GLB",
        "export_yup": True,
        "export_texcoords": True,
        "export_normals": True,
        "export_materials": "EXPORT",
        "export_apply": True,
        "export_image_format": "AUTO",
    }
    bpy.ops.export_scene.gltf(**{k: v for k, v in kwargs.items() if k in valid_props})


def _create_snow_ground_plane(size=280.0):
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=48, y_segments=48, size=size * 0.5)
    for v in bm.verts:
        dist = math.hypot(v.co.x, v.co.y)
        if dist > 18.0:
            blend = min(1.0, (dist - 18.0) / 36.0)
            drift = (
                0.75 * math.sin(v.co.x * 0.055) * math.cos(v.co.y * 0.048)
                + 0.45 * math.sin((v.co.x + v.co.y) * 0.09)
            )
            v.co.z = blend * (drift + 0.15)
        else:
            v.co.z = 0.0
    for f in bm.faces:
        f.smooth = True

    mesh = bpy.data.meshes.new("Starkiller_Snow_Ground_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    mat = bpy.data.materials.new("Starkiller_Snow_Backdrop_Mat")
    _, bsdf = _get_material_tree(mat)
    bsdf.inputs["Base Color"].default_value = (0.76, 0.83, 0.91, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.0
    bsdf.inputs["Roughness"].default_value = 0.84
    mesh.materials.append(mat)

    obj = bpy.data.objects.new("Starkiller_Snow_Ground", mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def reimport_and_render_hero(glb_path, render_png_path):
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=glb_path)

    stats = compute_scene_stats()
    print("=== RE-IMPORTED GLB VERIFICATION ===")
    print("  Meshes :", stats["mesh_count"])
    print("  Verts  :", stats["verts"])
    print("  Polys  :", stats["polys"])
    print("  Tris   :", stats["tris"])
    print("  Min XYZ: (%.2f, %.2f, %.2f)" % (stats["min"].x, stats["min"].y, stats["min"].z))
    print("  Max XYZ: (%.2f, %.2f, %.2f)" % (stats["max"].x, stats["max"].y, stats["max"].z))
    print("  Size   : %.2fm W x %.2fm L x %.2fm H" % (stats["size"].x, stats["size"].y, stats["size"].z))
    print("  Packed Images:", len(bpy.data.images))

    if stats["tris"] < 22000:
        raise RuntimeError("Triangle count %d below required >= 22,000!" % stats["tris"])
    if abs(stats["min"].z) > 0.15:
        raise RuntimeError("Walker feet not planted at Z=0.0m (min_z=%.3f)!" % stats["min"].z)
    if not (33.5 <= stats["max"].z <= 38.5):
        raise RuntimeError("Walker height %.2fm outside hero canon ~36m!" % stats["max"].z)

    _create_snow_ground_plane(size=280.0)

    scene = bpy.context.scene
    avail_engines = [item.identifier for item in scene.render.bl_rna.properties["engine"].enum_items]
    if "BLENDER_EEVEE" in avail_engines:
        scene.render.engine = "BLENDER_EEVEE"
    elif "BLENDER_EEVEE_NEXT" in avail_engines:
        scene.render.engine = "BLENDER_EEVEE_NEXT"
    else:
        scene.render.engine = "CYCLES"

    if hasattr(scene, "eevee"):
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = 64
        if hasattr(scene.eevee, "use_gtao"):
            scene.eevee.use_gtao = True

    scene.render.resolution_x = 1600
    scene.render.resolution_y = 1000
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = render_png_path

    try:
        scene.view_settings.view_transform = "AgX"
    except Exception:
        try:
            scene.view_settings.view_transform = "Filmic"
        except Exception:
            pass
    scene.view_settings.exposure = 0.20

    # Starkiller Base Glacial Twilight Sky World
    world = bpy.data.worlds.new("Starkiller_Twilight_World")
    scene.world = world
    wnt = getattr(world, "node_tree", None)
    if wnt is None:
        world.use_nodes = True
        wnt = world.node_tree
    wnt.nodes.clear()
    w_out = wnt.nodes.new("ShaderNodeOutputWorld")
    w_bg = wnt.nodes.new("ShaderNodeBackground")
    w_ramp = wnt.nodes.new("ShaderNodeValToRGB")
    w_tc = wnt.nodes.new("ShaderNodeTexCoord")
    w_sep = wnt.nodes.new("ShaderNodeSeparateXYZ")

    w_ramp.color_ramp.elements[0].position = 0.0
    w_ramp.color_ramp.elements[0].color = (0.14, 0.20, 0.29, 1.0)
    w_ramp.color_ramp.elements[1].position = 0.36
    w_ramp.color_ramp.elements[1].color = (0.30, 0.40, 0.53, 1.0)
    e2 = w_ramp.color_ramp.elements.new(0.86)
    e2.color = (0.07, 0.12, 0.20, 1.0)

    w_bg.inputs["Strength"].default_value = 1.15
    wnt.links.new(w_tc.outputs["Generated"], w_sep.inputs["Vector"])
    wnt.links.new(w_sep.outputs["Z"], w_ramp.inputs["Fac"])
    wnt.links.new(w_ramp.outputs["Color"], w_bg.inputs["Color"])
    wnt.links.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    # Starkiller Cinematography 3-Point Lighting
    sun_data = bpy.data.lights.new("SK_Key_Sun", type="SUN")
    sun_data.energy = 4.5
    sun_data.color = (0.94, 0.96, 1.0)
    sun_data.angle = math.radians(1.5)
    sun_obj = bpy.data.objects.new("SK_Key_Sun", sun_data)
    bpy.context.collection.objects.link(sun_obj)
    sun_obj.rotation_euler = Euler((math.radians(52.0), math.radians(-18.0), math.radians(-42.0)), "XYZ")

    fill_data = bpy.data.lights.new("SK_Glacial_Fill", type="AREA")
    fill_data.energy = 68000.0
    fill_data.color = (0.62, 0.80, 1.0)
    fill_data.size = 38.0
    fill_obj = bpy.data.objects.new("SK_Glacial_Fill", fill_data)
    bpy.context.collection.objects.link(fill_obj)
    fill_obj.location = (44.0, 28.0, 28.0)
    fill_obj.rotation_euler = (Vector((0.0, 1.0, 16.0)) - fill_obj.location).to_track_quat("-Z", "Y").to_euler()

    rim_data = bpy.data.lights.new("SK_Oscillator_Rim", type="AREA")
    rim_data.energy = 90000.0
    rim_data.color = (1.0, 0.32, 0.16)
    rim_data.size = 28.0
    rim_obj = bpy.data.objects.new("SK_Oscillator_Rim", rim_data)
    bpy.context.collection.objects.link(rim_obj)
    rim_obj.location = (-36.0, -40.0, 26.0)
    rim_obj.rotation_euler = (Vector((0.0, 0.0, 18.0)) - rim_obj.location).to_track_quat("-Z", "Y").to_euler()

    # Heroic Low-Angle 3/4 Front-Left Camera showing full 36m x 34.5m AT-M6 Silhouette
    cam_data = bpy.data.cameras.new("SK_Hero_Cam")
    cam_data.lens = 35.0
    cam_data.clip_start = 0.5
    cam_data.clip_end = 500.0
    cam_obj = bpy.data.objects.new("SK_Hero_Cam", cam_data)
    bpy.context.collection.objects.link(cam_obj)

    center = (stats["min"] + stats["max"]) * 0.5
    target = Vector((center.x, center.y + 1.0, center.z - 0.6))
    cam_obj.location = Vector((-49.0, 48.0, 12.2))
    cam_obj.rotation_euler = (target - cam_obj.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_obj

    os.makedirs(os.path.dirname(render_png_path), exist_ok=True)
    bpy.ops.render.render(write_still=True)
    print("Hero verification render saved to:", render_png_path)


# ---------------------------------------------------------------------------
# Main Build Entrypoint
# ---------------------------------------------------------------------------
def main():
    clear_scene()

    print("Generating 1K PBR textures in:", TEX_DIR)
    imgs = generate_all_textures(TEX_DIR)
    materials = build_materials(imgs)

    root = bpy.data.objects.new("SK_FO_Walker_AT_M6", None)
    bpy.context.collection.objects.link(root)

    build_walker_hull(materials, root)
    build_megacaliber_six_cannon(materials, root)
    build_cockpit_head(materials, root)

    # Slight heroic patrolling stride asymmetry (ALL 4 feet strictly planted at Z = 0.00 m!)
    build_gorilla_foreleg(side=-1.0, foot_y=7.4, materials=materials, root=root)
    build_gorilla_foreleg(side=1.0,  foot_y=5.4, materials=materials, root=root)
    build_rear_leg(side=-1.0, foot_y=-9.5, materials=materials, root=root)
    build_rear_leg(side=1.0,  foot_y=-6.9, materials=materials, root=root)

    build_greebles_and_sensors(materials, root)

    bpy.context.view_layer.update()
    stats = compute_scene_stats()
    if abs(stats["min"].z) > 1e-4:
        root.location.z -= stats["min"].z
        bpy.context.view_layer.update()
        stats = compute_scene_stats()

    print("=== BUILT AT-M6 HEAVY ASSAULT WALKER STATS ===")
    print("  Meshes :", stats["mesh_count"])
    print("  Verts  :", stats["verts"])
    print("  Polys  :", stats["polys"])
    print("  Tris   :", stats["tris"])
    print("  Min XYZ: (%.2f, %.2f, %.2f)" % (stats["min"].x, stats["min"].y, stats["min"].z))
    print("  Max XYZ: (%.2f, %.2f, %.2f)" % (stats["max"].x, stats["max"].y, stats["max"].z))
    print("  Size   : %.2fm W x %.2fm L x %.2fm H" % (stats["size"].x, stats["size"].y, stats["size"].z))

    print("Exporting packed GLB to:", EXPORT_GLB)
    export_walker_glb(EXPORT_GLB)

    print("Running Blender 5.3 EEVEE re-import & hero verification render...")
    reimport_and_render_hero(EXPORT_GLB, HERO_RENDER_PNG)
    print("DONE: Agent 14 First Order Heavy Armored Assault Walker (AT-M6) complete!")


if __name__ == "__main__":
    main()
