#!/usr/bin/env python3
"""
Omega Squadrons - Starkiller Base AAA Overhaul (Specialist Agent 13 of 18)
Asset: First Order Armored Comms Spire & Planetary Targeting Radar Array
Export: C:/Users/roese/Documents/godot-squadrons/assets/env/sk_comms_spire_aaa.glb

Architecture & Technical Spec:
- Scale: ~42m wide brutalist terraced bunker base (Z = -12.0m embed skirt to Z = +26.0m),
  rising into a dramatic swept-angle dark-steel First Order sensor/comms tower soaring
  to Z = +118.0m.
- Centerpiece: Colossal 28.0m-diameter hexagonal First Order targeting radar dish
  (36-segment parabolic hex reflector, radial armor ribs, heavy beveled hex shroud,
  3D spaceframe back-truss, hydraulic elevation rams, tripod truss feed horn, glowing
  crimson targeting emitter & perimeter alignment beacons).
- Detail: Multi-tier chamfered brutalist bunker base with glowing crimson/white slit
  windows, snow-draped ledges, 8 diagonal steel buttress fins, tapered spaceframe
  lattice & swept armored spine mast, 4 cylindrical 32-segment microwave relay drums,
  2 lateral EW sensor wings, 2 secondary parabolic tracker dishes, upper telemetry
  crown, phased-array dipole spire, and 5 caged glowing crimson aviation warning beacons.
- PBR Textures: 1024x1024 procedural PBR maps saved to scratch/starkiller_v273/tex_agent13/
  before packing into the exported GLB.
- Verification: Clean Blender 5.3 EEVEE re-import, geometry/bounds audit, and hero
  render saved to agent13_comms_spire_hero.png.
- Encoding: Strictly 7-bit ASCII.
"""

import math
import os
import sys
import traceback

import bpy
import bmesh
import numpy as np
from mathutils import Euler, Matrix, Vector


# =============================================================================
# 1. PATHS & CONFIGURATION
# =============================================================================

EXPORT_PATH = r"C:\Users\roese\Documents\godot-squadrons\assets\env\sk_comms_spire_aaa.glb"
SCRATCH_ROOT = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\starkiller_v273"
)
TEX_DIR = os.path.join(SCRATCH_ROOT, "tex_agent13")
HERO_RENDER_PATH = os.path.join(SCRATCH_ROOT, "agent13_comms_spire_hero.png")

TEX_SIZE = 1024
MIN_TRIANGLES = 16000

# Material slot indices (fixed ordering across all sub-meshes)
MAT_DARK_STEEL = 0
MAT_FERROCRETE = 1
MAT_RADAR_HEX = 2
MAT_TRUSS_DARK = 3
MAT_SNOW_DRIFT = 4
MAT_EMISSIVE_WHITE = 5
MAT_EMISSIVE_CRIMSON = 6
MAT_EMISSIVE_AMBER = 7
MAT_RADOME_LIGHT = 8


# =============================================================================
# 2. BLENDER 5.3 DEFENSIVE HELPERS
# =============================================================================

def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def get_eevee_engine_name():
    prop = bpy.types.RenderSettings.bl_rna.properties["engine"]
    available = [item.identifier for item in prop.enum_items]
    for candidate in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT", "CYCLES"):
        if candidate in available:
            return candidate
    return available[0]


def set_colorspace_safe(image, preferred_names):
    prop = image.colorspace_settings.bl_rna.properties["name"]
    valid = {item.identifier for item in prop.enum_items}
    for name in preferred_names:
        if name in valid:
            image.colorspace_settings.name = name
            return


def set_bsdf_input(bsdf, names, value):
    if isinstance(names, str):
        names = (names,)
    for n in names:
        if n in bsdf.inputs:
            bsdf.inputs[n].default_value = value
            return True
    return False


def get_bsdf_input(bsdf, names):
    if isinstance(names, str):
        names = (names,)
    for n in names:
        if n in bsdf.inputs:
            return bsdf.inputs[n]
    return None


def make_rgba_multiply(nodes, links, color_a_socket, color_b_or_socket, factor=1.0, loc=(0, 0)):
    mix = nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.location = loc
    mix.inputs[0].default_value = factor
    rgba_ins = [s for s in mix.inputs if s.type == "RGBA"]
    rgba_outs = [s for s in mix.outputs if s.type == "RGBA"]
    links.new(color_a_socket, rgba_ins[0])
    if hasattr(color_b_or_socket, "bl_idname"):
        links.new(color_b_or_socket, rgba_ins[1])
    else:
        rgba_ins[1].default_value = color_b_or_socket
    return rgba_outs[0]


def make_separate_color_node(nodes):
    for node_type in ("ShaderNodeSeparateColor", "ShaderNodeSeparateRGB"):
        try:
            node = nodes.new(node_type)
            return node
        except Exception:
            pass
    raise RuntimeError("Could not create SeparateColor/SeparateRGB shader node")


def set_view_transform_safe(scene, preferred=("AgX", "Filmic", "Standard")):
    try:
        prop = scene.view_settings.bl_rna.properties["view_transform"]
        valid = {item.identifier for item in prop.enum_items}
        for vt in preferred:
            if vt in valid:
                scene.view_settings.view_transform = vt
                break
    except Exception:
        pass


# =============================================================================
# 3. PROCEDURAL 1024x1024 PBR TEXTURE GENERATOR (PURE NUMPY -> PNG -> PACK)
# =============================================================================

def tileable_value_noise(size, grid, seed):
    rng = np.random.default_rng(seed)
    base = rng.random((grid, grid), dtype=np.float32)
    coords = np.linspace(0.0, float(grid), size, endpoint=False, dtype=np.float32)
    ix = np.floor(coords).astype(np.int32)
    fx = coords - ix
    # Quintic smoothstep
    sx = fx * fx * fx * (fx * (fx * 6.0 - 15.0) + 10.0)
    ix0 = ix % grid
    ix1 = (ix + 1) % grid

    v00 = base[np.ix_(ix0, ix0)]
    v10 = base[np.ix_(ix0, ix1)]
    v01 = base[np.ix_(ix1, ix0)]
    v11 = base[np.ix_(ix1, ix1)]

    vx0 = v00 * (1.0 - sx[None, :]) + v10 * sx[None, :]
    vx1 = v01 * (1.0 - sx[None, :]) + v11 * sx[None, :]
    return vx0 * (1.0 - sx[:, None]) + vx1 * sx[:, None]


def tileable_fbm(size, base_grid=8, octaves=5, persistence=0.5, seed=100):
    acc = np.zeros((size, size), dtype=np.float32)
    amp = 1.0
    norm = 0.0
    grid = base_grid
    for o in range(octaves):
        acc += amp * tileable_value_noise(size, min(grid, size // 2), seed + o * 37)
        norm += amp
        amp *= persistence
        grid *= 2
    return acc / max(norm, 1e-6)


def height_to_normal(height_map, strength=2.4):
    # Tileable Sobel gradient -> OpenGL tangent-space normal map in [0, 1]
    h = height_map.astype(np.float32)
    xm = np.roll(h, 1, axis=1)
    xp = np.roll(h, -1, axis=1)
    ym = np.roll(h, 1, axis=0)
    yp = np.roll(h, -1, axis=0)

    xym = np.roll(xm, 1, axis=0)
    xyp = np.roll(xm, -1, axis=0)
    xpym = np.roll(xp, 1, axis=0)
    xpyp = np.roll(xp, -1, axis=0)

    dx = (xp - xm) * 2.0 + (xpym - xym) + (xpyp - xyp)
    dy = (yp - ym) * 2.0 + (xpyp - xpym) + (xyp - xym)

    nx = -dx * strength
    ny = -dy * strength
    nz = np.ones_like(h, dtype=np.float32)

    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    nx = nx * inv_len * 0.5 + 0.5
    ny = ny * inv_len * 0.5 + 0.5
    nz = nz * inv_len * 0.5 + 0.5
    return np.stack([nx, ny, nz, np.ones_like(h)], axis=-1)


def save_rgba_png_and_load(rgba_array, filepath, is_srgb=True):
    """
    Save an (H, W, 4) float32 array in [0, 1] to PNG via Blender's native image
    writer, then load it back cleanly and pack it into the blend file.
    """
    h, w, _ = rgba_array.shape
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    # Blender pixel buffer is bottom-to-top
    flipped = np.ascontiguousarray(np.clip(rgba_array[::-1, :, :], 0.0, 1.0), dtype=np.float32)

    tmp_name = "_tmp_" + os.path.basename(filepath)
    tmp_img = bpy.data.images.new(tmp_name, width=w, height=h, alpha=True, float_buffer=False)
    tmp_img.pixels.foreach_set(flipped.ravel())
    tmp_img.filepath_raw = filepath
    tmp_img.file_format = "PNG"
    tmp_img.save()
    bpy.data.images.remove(tmp_img)

    img = bpy.data.images.load(filepath, check_existing=False)
    if is_srgb:
        set_colorspace_safe(img, ("sRGB", "Standard"))
    else:
        set_colorspace_safe(img, ("Non-Color", "Raw", "Linear Rec.709"))
    img.pack()
    return img


def generate_all_pbr_textures():
    """
    Generate 1024x1024 PBR texture sets (Albedo, ORM [R=AO, G=Rough, B=Metal], Normal,
    and Emissive maps) saved into TEX_DIR and packed into Blender memory.
    """
    os.makedirs(TEX_DIR, exist_ok=True)
    n = TEX_SIZE
    u = np.linspace(0.0, 1.0, n, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, n, endpoint=False, dtype=np.float32)
    uu, vv = np.meshgrid(u, v)

    textures = {}

    # -------------------------------------------------------------------------
    # SET 1: First Order Dark Gunmetal Armor Plating (fo_dark_steel)
    # -------------------------------------------------------------------------
    fbm_macro = tileable_fbm(n, base_grid=6, octaves=5, seed=101)
    fbm_fine = tileable_fbm(n, base_grid=32, octaves=4, seed=149)
    # Anisotropic directional steel brushing
    brush = tileable_value_noise(n, 16, 177) * 0.4 + tileable_value_noise(n, 128, 193) * 0.6
    brush = np.mean(
        [np.roll(brush, shift, axis=1) for shift in (-3, -1, 0, 1, 3)], axis=0
    ).astype(np.float32)

    # Interlocking armor panel grid (4 horizontal bands x 8/4 staggered panels)
    rows = 4
    cols = 4
    ry = (vv * rows)
    row_idx = np.floor(ry).astype(np.int32)
    row_f = ry - row_idx
    stagger = (row_idx % 2) * 0.5
    rx = (uu * cols + stagger) % cols
    col_idx = np.floor(rx).astype(np.int32)
    col_f = rx - col_idx

    # Sub-panels for extra industrial complexity
    sub_ry = (vv * 8.0) % 1.0
    sub_rx = (uu * 8.0 + (np.floor(vv * 8.0) % 2) * 0.25) % 1.0

    # Deep primary panel seam mask
    seam_w = 0.018
    edge_x = np.minimum(col_f, 1.0 - col_f)
    edge_y = np.minimum(row_f, 1.0 - row_f)
    prim_seam = np.clip(1.0 - np.minimum(edge_x, edge_y) / seam_w, 0.0, 1.0)

    # Secondary micro-seam mask
    sec_edge = np.minimum(np.minimum(sub_rx, 1.0 - sub_rx), np.minimum(sub_ry, 1.0 - sub_ry))
    sec_seam = np.clip(1.0 - sec_edge / 0.010, 0.0, 1.0) * 0.55

    # Per-panel tonal variation (deterministic hash)
    panel_hash = ((row_idx * 73 + col_idx * 151) % 29) / 29.0
    sub_hash = (((np.floor(vv * 8).astype(np.int32)) * 31 + (np.floor(uu * 8).astype(np.int32)) * 97) % 19) / 19.0

    # Corner bolt dimples inside each panel
    bolt_dx = np.minimum(np.abs(col_f - 0.065), np.abs(col_f - 0.935))
    bolt_dy = np.minimum(np.abs(row_f - 0.085), np.abs(row_f - 0.915))
    bolt_dist = np.sqrt(bolt_dx * bolt_dx + bolt_dy * bolt_dy)
    bolts = np.clip(1.0 - bolt_dist / 0.016, 0.0, 1.0)

    # Vertical frost/soot streaks near horizontal seams
    streak_noise = tileable_fbm(n, base_grid=16, octaves=4, seed=211)
    frost_ledge = np.clip((1.0 - row_f * 5.2) * (streak_noise * 1.15 - 0.35), 0.0, 1.0)
    soot_drip = np.clip(((row_f - 0.80) * 5.0) * (streak_noise * 1.2 - 0.25), 0.0, 1.0)

    # Height map for dark steel
    h_steel = (
        0.70
        - prim_seam * 0.42
        - sec_seam * 0.16
        - bolts * 0.14
        + (panel_hash - 0.5) * 0.04
        + (fbm_fine - 0.5) * 0.035
        + (brush - 0.5) * 0.025
    )

    # Albedo (iconic dark blue-charcoal First Order armor with baked seam AO)
    ao_st = np.clip(1.0 - prim_seam * 0.72 - sec_seam * 0.35 - bolts * 0.40 - soot_drip * 0.25, 0.12, 1.0)
    base_val = 0.135 + panel_hash * 0.042 + sub_hash * 0.016 + (fbm_macro - 0.5) * 0.032 + (brush - 0.5) * 0.018
    base_val = base_val * (0.55 + 0.45 * ao_st) * (1.0 - prim_seam * 0.45 - soot_drip * 0.25)
    # Subtle edge highlight near panel bevels
    bevel_edge = np.clip(1.0 - np.abs(np.minimum(edge_x, edge_y) - seam_w * 1.35) / 0.012, 0.0, 1.0) * 0.055
    r_st = np.clip(base_val * 0.90 + bevel_edge + frost_ledge * 0.44, 0.02, 0.90)
    g_st = np.clip(base_val * 0.97 + bevel_edge + frost_ledge * 0.50, 0.02, 0.93)
    b_st = np.clip(base_val * 1.12 + bevel_edge * 1.1 + frost_ledge * 0.58, 0.03, 0.96)
    steel_albedo = np.stack([r_st, g_st, b_st, np.ones_like(r_st)], axis=-1)

    rough_st = np.clip(0.30 + (fbm_macro - 0.5) * 0.16 + prim_seam * 0.34 + frost_ledge * 0.42 + soot_drip * 0.25 - bevel_edge * 2.0, 0.16, 0.92)
    metal_st = np.clip(0.88 - prim_seam * 0.35 - frost_ledge * 0.78 - soot_drip * 0.45, 0.08, 0.96)
    steel_orm = np.stack([ao_st, rough_st, metal_st, np.ones_like(ao_st)], axis=-1)
    steel_norm = height_to_normal(h_steel, strength=3.0)

    textures["steel_albedo"] = save_rgba_png_and_load(steel_albedo, os.path.join(TEX_DIR, "fo_dark_steel_albedo.png"), True)
    textures["steel_orm"] = save_rgba_png_and_load(steel_orm, os.path.join(TEX_DIR, "fo_dark_steel_orm.png"), False)
    textures["steel_normal"] = save_rgba_png_and_load(steel_norm, os.path.join(TEX_DIR, "fo_dark_steel_normal.png"), False)

    # -------------------------------------------------------------------------
    # SET 2: Brutalist Starkiller Ferrocrete (fo_ferrocrete)
    # -------------------------------------------------------------------------
    fc_macro = tileable_fbm(n, base_grid=6, octaves=6, seed=307)
    fc_grit = tileable_fbm(n, base_grid=48, octaves=4, seed=353)
    fc_streaks = tileable_value_noise(n, 32, 389)
    fc_streaks = np.mean([np.roll(fc_streaks, s, axis=0) for s in range(-10, 11, 2)], axis=0).astype(np.float32)

    # Concrete formwork horizontal courses & tie holes
    fc_ry = (vv * 6.0) % 1.0
    fc_rx = (uu * 3.0 + (np.floor(vv * 6.0) % 2) * 0.5) % 1.0
    fc_seam_y = np.clip(1.0 - np.minimum(fc_ry, 1.0 - fc_ry) / 0.022, 0.0, 1.0)
    fc_seam_x = np.clip(1.0 - np.minimum(fc_rx, 1.0 - fc_rx) / 0.015, 0.0, 1.0)
    fc_seam = np.maximum(fc_seam_y, fc_seam_x * 0.85)

    # Formwork tie-holes (2 per slab)
    th_x = np.minimum(np.abs(fc_rx - 0.25), np.abs(fc_rx - 0.75))
    th_y = np.abs(fc_ry - 0.50)
    tie_holes = np.clip(1.0 - np.sqrt(th_x * th_x + th_y * th_y) / 0.028, 0.0, 1.0)

    fc_frost = np.clip((1.0 - fc_ry * 4.5) * (fc_macro * 1.1 - 0.35), 0.0, 1.0)
    slab_var = (((np.floor(vv * 6.0).astype(np.int32)) * 17 + (np.floor(uu * 3.0).astype(np.int32)) * 43) % 13) / 13.0

    ao_fc = np.clip(1.0 - fc_seam * 0.65 - tie_holes * 0.70 - (1.0 - fc_grit) * 0.12, 0.15, 1.0)
    h_fc = 0.65 - fc_seam * 0.38 - tie_holes * 0.28 + (fc_grit - 0.5) * 0.14 + (fc_macro - 0.5) * 0.08
    v_fc = 0.33 + slab_var * 0.070 + (fc_macro - 0.5) * 0.085 + (fc_grit - 0.5) * 0.050 - fc_streaks * 0.065
    v_fc = v_fc * (0.52 + 0.48 * ao_fc)

    r_fc = np.clip(v_fc * 0.89 + fc_frost * 0.42, 0.06, 0.92)
    g_fc = np.clip(v_fc * 0.96 + fc_frost * 0.48, 0.07, 0.94)
    b_fc = np.clip(v_fc * 1.08 + fc_frost * 0.56, 0.08, 0.98)
    fc_albedo = np.stack([r_fc, g_fc, b_fc, np.ones_like(r_fc)], axis=-1)

    rough_fc = np.clip(0.78 + (fc_grit - 0.5) * 0.16 + fc_seam * 0.14 - fc_streaks * 0.08, 0.58, 0.96)
    metal_fc = np.full_like(ao_fc, 0.06, dtype=np.float32)
    fc_orm = np.stack([ao_fc, rough_fc, metal_fc, np.ones_like(ao_fc)], axis=-1)
    fc_norm = height_to_normal(h_fc, strength=3.4)

    textures["fc_albedo"] = save_rgba_png_and_load(fc_albedo, os.path.join(TEX_DIR, "fo_ferrocrete_albedo.png"), True)
    textures["fc_orm"] = save_rgba_png_and_load(fc_orm, os.path.join(TEX_DIR, "fo_ferrocrete_orm.png"), False)
    textures["fc_normal"] = save_rgba_png_and_load(fc_norm, os.path.join(TEX_DIR, "fo_ferrocrete_normal.png"), False)

    # -------------------------------------------------------------------------
    # SET 3: First Order Phased-Array Hexagonal Radar Steel (fo_radar_hex)
    # -------------------------------------------------------------------------
    # Tileable hexagonal cell distance field
    hx_scale = 24.0
    hy_scale = 24.0 * 0.8660254
    gx = uu * hx_scale
    gy = vv * hy_scale
    # Two offset rectangular grids -> Voronoi hex centers
    ax = np.mod(gx, 1.0) - 0.5
    ay = np.mod(gy, 1.0) - 0.5
    bx = np.mod(gx + 0.5, 1.0) - 0.5
    by = np.mod(gy + 0.5, 1.0) - 0.5
    da = np.maximum(np.abs(ax) * 1.1547, np.abs(ax) * 0.57735 + np.abs(ay))
    db = np.maximum(np.abs(bx) * 1.1547, np.abs(bx) * 0.57735 + np.abs(by))
    hex_r = np.minimum(da, db)
    hex_groove = np.clip((hex_r - 0.44) / 0.10, 0.0, 1.0)

    # Macro armor tile seams overlaid on hex mesh
    r_seam_x = np.clip(1.0 - np.minimum((uu * 4.0) % 1.0, 1.0 - ((uu * 4.0) % 1.0)) / 0.015, 0.0, 1.0)
    r_seam_y = np.clip(1.0 - np.minimum((vv * 4.0) % 1.0, 1.0 - ((vv * 4.0) % 1.0)) / 0.015, 0.0, 1.0)
    r_seam = np.maximum(r_seam_x, r_seam_y)

    rad_noise = tileable_fbm(n, base_grid=12, octaves=4, seed=509)
    rad_tile_var = (((np.floor(uu * 4).astype(np.int32)) * 13 + (np.floor(vv * 4).astype(np.int32)) * 29) % 11) / 11.0

    ao_rad = np.clip(1.0 - hex_groove * 0.35 - r_seam * 0.65, 0.18, 1.0)
    h_rad = 0.72 - hex_groove * 0.22 - r_seam * 0.36 + (rad_noise - 0.5) * 0.04
    v_rad = (0.42 + rad_tile_var * 0.075 + (rad_noise - 0.5) * 0.055) * (0.52 + 0.48 * ao_rad)

    r_rad = np.clip(v_rad * 0.93, 0.06, 0.88)
    g_rad = np.clip(v_rad * 1.00, 0.07, 0.92)
    b_rad = np.clip(v_rad * 1.11, 0.08, 0.96)
    rad_albedo = np.stack([r_rad, g_rad, b_rad, np.ones_like(r_rad)], axis=-1)

    rough_rad = np.clip(0.25 + hex_groove * 0.24 + r_seam * 0.30 + (rad_noise - 0.5) * 0.12, 0.16, 0.86)
    metal_rad = np.clip(0.90 - r_seam * 0.35 - hex_groove * 0.12, 0.35, 0.97)
    rad_orm = np.stack([ao_rad, rough_rad, metal_rad, np.ones_like(ao_rad)], axis=-1)
    rad_norm = height_to_normal(h_rad, strength=2.8)

    textures["rad_albedo"] = save_rgba_png_and_load(rad_albedo, os.path.join(TEX_DIR, "fo_radar_hex_albedo.png"), True)
    textures["rad_orm"] = save_rgba_png_and_load(rad_orm, os.path.join(TEX_DIR, "fo_radar_hex_orm.png"), False)
    textures["rad_normal"] = save_rgba_png_and_load(rad_norm, os.path.join(TEX_DIR, "fo_radar_hex_normal.png"), False)

    # -------------------------------------------------------------------------
    # SET 4: Wind-Sculpted Starkiller Glacial Snow Drift (fo_snow_drift)
    # -------------------------------------------------------------------------
    sn_macro = tileable_fbm(n, base_grid=6, octaves=5, seed=701)
    sn_grain = tileable_fbm(n, base_grid=64, octaves=3, seed=743)
    # Wind-carved sastrugi wave ripples
    warp = sn_macro * 2.5
    sastrugi = 0.5 + 0.5 * np.sin((uu * 4.0 + vv * 1.0) * 2.0 * math.pi + warp)
    h_snow = 0.5 + (sastrugi - 0.5) * 0.32 + (sn_macro - 0.5) * 0.28 + (sn_grain - 0.5) * 0.08

    # Pale icy-blue tint in wind troughs, bright crisp snow on crests
    crest = np.clip(h_snow, 0.0, 1.0)
    r_sn = np.clip(0.78 + crest * 0.19, 0.72, 0.98)
    g_sn = np.clip(0.84 + crest * 0.14, 0.78, 0.99)
    b_sn = np.clip(0.91 + crest * 0.08, 0.86, 1.00)
    sn_albedo = np.stack([r_sn, g_sn, b_sn, np.ones_like(r_sn)], axis=-1)

    ao_sn = np.clip(0.82 + crest * 0.18, 0.75, 1.0)
    # Sparkling micro-roughness variation for snow crust
    sparkle = (tileable_value_noise(n, 256, 787) > 0.92).astype(np.float32)
    rough_sn = np.clip(0.74 - crest * 0.12 + (sn_grain - 0.5) * 0.14 - sparkle * 0.42, 0.22, 0.90)
    metal_sn = np.zeros_like(ao_sn, dtype=np.float32)
    sn_orm = np.stack([ao_sn, rough_sn, metal_sn, np.ones_like(ao_sn)], axis=-1)
    sn_norm = height_to_normal(h_snow, strength=2.2)

    textures["snow_albedo"] = save_rgba_png_and_load(sn_albedo, os.path.join(TEX_DIR, "fo_snow_drift_albedo.png"), True)
    textures["snow_orm"] = save_rgba_png_and_load(sn_orm, os.path.join(TEX_DIR, "fo_snow_drift_orm.png"), False)
    textures["snow_normal"] = save_rgba_png_and_load(sn_norm, os.path.join(TEX_DIR, "fo_snow_drift_normal.png"), False)

    # -------------------------------------------------------------------------
    # SET 5: First Order Backlit Slit Emissives (White & Crimson)
    # -------------------------------------------------------------------------
    # Vertical internal bay ribs + top/bottom armored bezel fade
    rib_u = np.abs(((uu * 12.0) % 1.0) - 0.5)
    rib_mask = np.clip((rib_u - 0.05) / 0.04, 0.18, 1.0)
    bezel_v = np.clip(np.minimum(vv, 1.0 - vv) / 0.14, 0.12, 1.0)
    core_glow = 0.65 + 0.35 * np.sin(vv * math.pi)
    slit_mask = rib_mask * bezel_v * core_glow

    em_w = np.stack([
        np.clip(slit_mask * 0.88, 0.0, 1.0),
        np.clip(slit_mask * 0.95, 0.0, 1.0),
        np.clip(slit_mask * 1.00, 0.0, 1.0),
        np.ones_like(slit_mask),
    ], axis=-1)

    em_c = np.stack([
        np.clip(slit_mask * 1.00, 0.0, 1.0),
        np.clip(slit_mask * 0.06, 0.0, 1.0),
        np.clip(slit_mask * 0.08, 0.0, 1.0),
        np.ones_like(slit_mask),
    ], axis=-1)

    textures["em_white"] = save_rgba_png_and_load(em_w, os.path.join(TEX_DIR, "fo_slit_white_emissive.png"), True)
    textures["em_crimson"] = save_rgba_png_and_load(em_c, os.path.join(TEX_DIR, "fo_slit_crimson_emissive.png"), True)

    return textures


# =============================================================================
# 4. MATERIAL LIBRARY BUILDER
# =============================================================================

def build_pbr_material(
    name,
    albedo_img=None,
    orm_img=None,
    normal_img=None,
    emissive_img=None,
    base_tint=(1.0, 1.0, 1.0, 1.0),
    rough_mult=1.0,
    metal_mult=1.0,
    normal_strength=0.85,
    emission_color=(0.0, 0.0, 0.0, 1.0),
    emission_strength=0.0,
    coat_weight=0.0,
):
    mat = bpy.data.materials.new(name=name)
    if not mat.use_nodes:
        mat.use_nodes = True
    nt = mat.node_tree
    nodes = nt.nodes
    links = nt.links
    nodes.clear()

    out = nodes.new("ShaderNodeOutputMaterial")
    out.location = (650, 0)

    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (320, 0)
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # ORM map: R=AO (baked into albedo + native glTF ORM layout), G=Roughness, B=Metallic
    if orm_img is not None:
        tex_orm = nodes.new("ShaderNodeTexImage")
        tex_orm.image = orm_img
        tex_orm.location = (-520, -40)
        sep = make_separate_color_node(nodes)
        sep.location = (-220, -40)
        links.new(tex_orm.outputs["Color"], sep.inputs[0])

        if abs(rough_mult - 1.0) > 1e-3:
            rm = nodes.new("ShaderNodeMath")
            rm.operation = "MULTIPLY"
            rm.use_clamp = True
            rm.inputs[1].default_value = rough_mult
            rm.location = (40, -60)
            links.new(sep.outputs[1], rm.inputs[0])
            links.new(rm.outputs["Value"], bsdf.inputs["Roughness"])
        else:
            links.new(sep.outputs[1], bsdf.inputs["Roughness"])

        if abs(metal_mult - 1.0) > 1e-3:
            mm = nodes.new("ShaderNodeMath")
            mm.operation = "MULTIPLY"
            mm.use_clamp = True
            mm.inputs[1].default_value = metal_mult
            mm.location = (40, -210)
            links.new(sep.outputs[2], mm.inputs[0])
            links.new(mm.outputs["Value"], bsdf.inputs["Metallic"])
        else:
            links.new(sep.outputs[2], bsdf.inputs["Metallic"])
    else:
        set_bsdf_input(bsdf, "Roughness", min(max(rough_mult, 0.05), 1.0))
        set_bsdf_input(bsdf, "Metallic", min(max(metal_mult, 0.0), 1.0))

    if albedo_img is not None:
        tex_alb = nodes.new("ShaderNodeTexImage")
        tex_alb.image = albedo_img
        tex_alb.location = (-520, 260)
        color_out = tex_alb.outputs["Color"]

        if any(abs(base_tint[i] - 1.0) > 1e-3 for i in range(3)):
            color_out = make_rgba_multiply(nodes, links, color_out, base_tint, factor=1.0, loc=(-140, 260))

        links.new(color_out, bsdf.inputs["Base Color"])
    else:
        set_bsdf_input(bsdf, "Base Color", base_tint)

    if normal_img is not None:
        tex_nrm = nodes.new("ShaderNodeTexImage")
        tex_nrm.image = normal_img
        tex_nrm.location = (-520, -340)
        nrm_node = nodes.new("ShaderNodeNormalMap")
        nrm_node.inputs["Strength"].default_value = normal_strength
        nrm_node.location = (40, -340)
        links.new(tex_nrm.outputs["Color"], nrm_node.inputs["Color"])
        links.new(nrm_node.outputs["Normal"], bsdf.inputs["Normal"])

    if emissive_img is not None:
        tex_em = nodes.new("ShaderNodeTexImage")
        tex_em.image = emissive_img
        tex_em.location = (-220, -560)
        em_in = get_bsdf_input(bsdf, ("Emission Color", "Emission"))
        if em_in is not None:
            links.new(tex_em.outputs["Color"], em_in)
        set_bsdf_input(bsdf, "Emission Strength", emission_strength)
    elif emission_strength > 0.0:
        set_bsdf_input(bsdf, ("Emission Color", "Emission"), emission_color)
        set_bsdf_input(bsdf, "Emission Strength", emission_strength)

    if coat_weight > 0.0:
        set_bsdf_input(bsdf, ("Coat Weight", "Clearcoat"), coat_weight)

    return mat


def create_material_library(textures):
    mats = [None] * 9

    mats[MAT_DARK_STEEL] = build_pbr_material(
        "FO_Armor_DarkSteel",
        albedo_img=textures["steel_albedo"],
        orm_img=textures["steel_orm"],
        normal_img=textures["steel_normal"],
        base_tint=(1.0, 1.0, 1.0, 1.0),
        rough_mult=1.0,
        metal_mult=1.0,
        normal_strength=0.95,
    )

    mats[MAT_FERROCRETE] = build_pbr_material(
        "FO_Ferrocrete_Bunker",
        albedo_img=textures["fc_albedo"],
        orm_img=textures["fc_orm"],
        normal_img=textures["fc_normal"],
        base_tint=(1.0, 1.0, 1.0, 1.0),
        rough_mult=1.0,
        metal_mult=1.0,
        normal_strength=1.05,
    )

    mats[MAT_RADAR_HEX] = build_pbr_material(
        "FO_Radar_HexSteel",
        albedo_img=textures["rad_albedo"],
        orm_img=textures["rad_orm"],
        normal_img=textures["rad_normal"],
        base_tint=(1.05, 1.05, 1.08, 1.0),
        rough_mult=0.95,
        metal_mult=1.0,
        normal_strength=0.95,
    )

    mats[MAT_TRUSS_DARK] = build_pbr_material(
        "FO_Structural_TrussSteel",
        albedo_img=textures["steel_albedo"],
        orm_img=textures["steel_orm"],
        normal_img=textures["steel_normal"],
        base_tint=(0.68, 0.70, 0.74, 1.0),
        rough_mult=1.18,
        metal_mult=1.0,
        normal_strength=0.75,
    )

    mats[MAT_SNOW_DRIFT] = build_pbr_material(
        "FO_Starkiller_SnowDrift",
        albedo_img=textures["snow_albedo"],
        orm_img=textures["snow_orm"],
        normal_img=textures["snow_normal"],
        base_tint=(1.0, 1.0, 1.0, 1.0),
        rough_mult=1.0,
        metal_mult=0.0,
        normal_strength=0.80,
        coat_weight=0.18,
    )

    mats[MAT_EMISSIVE_WHITE] = build_pbr_material(
        "FO_Slit_EmissiveWhite",
        albedo_img=textures["em_white"],
        emissive_img=textures["em_white"],
        rough_mult=0.15,
        metal_mult=0.05,
        emission_strength=7.5,
    )

    mats[MAT_EMISSIVE_CRIMSON] = build_pbr_material(
        "FO_Beacon_EmissiveCrimson",
        albedo_img=textures["em_crimson"],
        emissive_img=textures["em_crimson"],
        rough_mult=0.12,
        metal_mult=0.05,
        emission_strength=14.0,
    )

    mats[MAT_EMISSIVE_AMBER] = build_pbr_material(
        "FO_Node_EmissiveAmber",
        base_tint=(1.0, 0.45, 0.08, 1.0),
        rough_mult=0.20,
        metal_mult=0.05,
        emission_color=(1.0, 0.42, 0.06, 1.0),
        emission_strength=6.5,
    )

    mats[MAT_RADOME_LIGHT] = build_pbr_material(
        "FO_Radome_Composite",
        albedo_img=textures["rad_albedo"],
        orm_img=textures["rad_orm"],
        normal_img=textures["rad_normal"],
        base_tint=(1.65, 1.70, 1.78, 1.0),
        rough_mult=1.55,
        metal_mult=0.18,
        normal_strength=0.40,
    )

    return mats


# =============================================================================
# 5. ANALYTICAL BMESH HARD-SURFACE GEOMETRY PRIMITIVES
# =============================================================================

def make_oct_profile(rx, ry, chamfer_ratio=0.28):
    """
    Create an 8-point counter-clockwise chamfered rectangle / octagon profile in XY.
    """
    cx = rx * (1.0 - chamfer_ratio)
    cy = ry * (1.0 - chamfer_ratio)
    return [
        Vector((cx, -ry, 0.0)),
        Vector((rx, -cy, 0.0)),
        Vector((rx, cy, 0.0)),
        Vector((cx, ry, 0.0)),
        Vector((-cx, ry, 0.0)),
        Vector((-rx, cy, 0.0)),
        Vector((-rx, -cy, 0.0)),
        Vector((-cx, -ry, 0.0)),
    ]


def make_circle_profile(radius, segments=24, phase=0.0):
    pts = []
    for i in range(segments):
        ang = phase + (2.0 * math.pi * i) / segments
        pts.append(Vector((radius * math.cos(ang), radius * math.sin(ang), 0.0)))
    return pts


def make_hex_bevel_profile(radius, bevel_frac=0.08):
    """
    Create a 12-point beveled regular hexagon profile (pointy-top or flat-top).
    Flat top/bottom aligns cleanly with First Order brutalist horizons.
    """
    corners = []
    for i in range(6):
        ang = (math.pi / 3.0) * i
        corners.append(Vector((radius * math.cos(ang), radius * math.sin(ang), 0.0)))
    pts = []
    for i in range(6):
        p_prev = corners[(i - 1) % 6]
        p_curr = corners[i]
        p_next = corners[(i + 1) % 6]
        pts.append(p_curr.lerp(p_prev, bevel_frac))
        pts.append(p_curr.lerp(p_next, bevel_frac))
    return pts


def add_lofted_solid(
    bm,
    rings,
    mat_idx,
    cap_bottom=True,
    cap_top=True,
    smooth_sides=False,
    smooth_caps=False,
    mat_top=None,
    mat_bottom=None,
    ring_mats=None,
):
    """
    Loft a closed tube/solid through consecutive 3D vertex rings of equal length N.
    Returns created faces.
    """
    if len(rings) < 2:
        return []
    n = len(rings[0])
    v_rings = [[bm.verts.new(p) for p in ring] for ring in rings]
    faces = []

    for r in range(len(v_rings) - 1):
        r0 = v_rings[r]
        r1 = v_rings[r + 1]
        m = ring_mats[r] if (ring_mats is not None and r < len(ring_mats)) else mat_idx
        for i in range(n):
            ni = (i + 1) % n
            try:
                f = bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
                f.material_index = m
                f.smooth = smooth_sides
                faces.append(f)
            except ValueError:
                pass

    if cap_bottom and n >= 3:
        try:
            f_bot = bm.faces.new(tuple(reversed(v_rings[0])))
            f_bot.material_index = mat_bottom if mat_bottom is not None else mat_idx
            f_bot.smooth = smooth_caps
            faces.append(f_bot)
        except ValueError:
            pass

    if cap_top and n >= 3:
        try:
            f_top = bm.faces.new(tuple(v_rings[-1]))
            f_top.material_index = mat_top if mat_top is not None else mat_idx
            f_top.smooth = smooth_caps
            faces.append(f_top)
        except ValueError:
            pass

    return faces


def add_beveled_block(bm, mat_idx, matrix, sx, sy, sz, chamfer=0.08, smooth=False, mat_top=None):
    """
    Analytically chamfered 3D box (beveled on all 12 edges) centered at local origin
    with full dimensions (sx, sy, sz), transformed by `matrix`.
    """
    hx = max(sx * 0.5, 1e-4)
    hy = max(sy * 0.5, 1e-4)
    hz = max(sz * 0.5, 1e-4)
    c = min(chamfer, hx * 0.35, hy * 0.35, hz * 0.35)

    def rect_ring(rx, ry, z_val, ch):
        pts = [
            Vector((rx - ch, -ry, z_val)),
            Vector((rx, -ry + ch, z_val)),
            Vector((rx, ry - ch, z_val)),
            Vector((rx - ch, ry, z_val)),
            Vector((-rx + ch, ry, z_val)),
            Vector((-rx, ry - ch, z_val)),
            Vector((-rx, -ry + ch, z_val)),
            Vector((-rx + ch, -ry, z_val)),
        ]
        return [matrix @ p for p in pts]

    rings = [
        rect_ring(hx - c, hy - c, -hz, max(c * 0.45, 1e-4)),
        rect_ring(hx, hy, -hz + c, c),
        rect_ring(hx, hy, hz - c, c),
        rect_ring(hx - c, hy - c, hz, max(c * 0.45, 1e-4)),
    ]
    return add_lofted_solid(
        bm,
        rings,
        mat_idx,
        cap_bottom=True,
        cap_top=True,
        smooth_sides=smooth,
        mat_top=mat_top,
    )


def add_beveled_cylinder(
    bm,
    mat_idx,
    matrix,
    r_bot,
    r_top,
    length,
    segments=24,
    bevel=0.05,
    smooth=True,
    cap_bottom=True,
    cap_top=True,
    mat_top=None,
):
    """
    Analytically beveled frustum/cylinder along local Z from -length/2 to +length/2.
    """
    hz = length * 0.5
    b = min(bevel, r_bot * 0.3, r_top * 0.3, hz * 0.35)
    base_dir = make_circle_profile(1.0, segments=segments)

    def scaled_ring(rad, z_val):
        return [matrix @ Vector((p.x * rad, p.y * rad, z_val)) for p in base_dir]

    if b > 1e-4:
        rings = [
            scaled_ring(max(r_bot - b, 1e-4), -hz),
            scaled_ring(r_bot, -hz + b),
            scaled_ring(r_top, hz - b),
            scaled_ring(max(r_top - b, 1e-4), hz),
        ]
    else:
        rings = [
            scaled_ring(r_bot, -hz),
            scaled_ring(r_top, hz),
        ]
    return add_lofted_solid(
        bm,
        rings,
        mat_idx,
        cap_bottom=cap_bottom,
        cap_top=cap_top,
        smooth_sides=smooth,
        smooth_caps=False,
        mat_top=mat_top,
    )


def make_basis_from_segment(p0, p1):
    """
    Build a 4x4 transform matrix whose origin is the midpoint of (p0, p1)
    and whose local +Z axis points from p0 to p1.
    """
    p0 = Vector(p0)
    p1 = Vector(p1)
    delta = p1 - p0
    length = delta.length
    if length < 1e-6:
        return Matrix.Translation(p0), 0.0
    z_axis = delta / length
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    x_axis = ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    rot = Matrix((
        (x_axis.x, y_axis.x, z_axis.x, 0.0),
        (x_axis.y, y_axis.y, z_axis.y, 0.0),
        (x_axis.z, y_axis.z, z_axis.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    mid = (p0 + p1) * 0.5
    return Matrix.Translation(mid) @ rot, length


def add_beam(bm, mat_idx, p0, p1, radius, segments=8, smooth=False, bevel=0.0):
    """
    Add a structural strut/pipe/truss member spanning cleanly between p0 and p1.
    """
    mat, length = make_basis_from_segment(p0, p1)
    if length < 1e-4:
        return []
    return add_beveled_cylinder(
        bm,
        mat_idx,
        mat,
        r_bot=radius,
        r_top=radius,
        length=length,
        segments=segments,
        bevel=bevel,
        smooth=smooth,
        cap_bottom=True,
        cap_top=True,
    )


def oct_diag_dist(hw, chamfer_ratio):
    return (1.0 - chamfer_ratio * 0.5) * math.sqrt(2.0) * hw


def add_clean_dome(bm, mat_idx, matrix, radius, height, segments=24, rings_n=8, smooth=True, cap_bottom=True):
    """
    Single-pass watertight dome from local Z=0 to Z=+height with clean apex.
    """
    rings = []
    for r_i in range(rings_n):
        t = r_i / float(rings_n)
        phi = (math.pi * 0.5) * t
        rad = radius * math.cos(phi)
        zv = height * math.sin(phi)
        pts = []
        for s_i in range(segments):
            ang = (2.0 * math.pi * s_i) / segments
            pts.append(matrix @ Vector((rad * math.cos(ang), rad * math.sin(ang), zv)))
        rings.append(pts)
    # Final small apex cap ring
    apex_r = max(radius * 0.018, 0.005)
    apex_ring = []
    for s_i in range(segments):
        ang = (2.0 * math.pi * s_i) / segments
        apex_ring.append(matrix @ Vector((apex_r * math.cos(ang), apex_r * math.sin(ang), height)))
    rings.append(apex_ring)

    return add_lofted_solid(
        bm,
        rings,
        mat_idx,
        cap_bottom=cap_bottom,
        cap_top=True,
        smooth_sides=smooth,
        smooth_caps=smooth,
    )


def add_extruded_polygon_beveled(bm, mat_idx, pts_2d_xz, half_width_y, matrix, bevel=0.08, smooth=False):
    """
    Extrude a convex/star 2D polygon defined in local (X, Z) across local Y in [-half_width_y, +half_width_y],
    with beveled side edges along Y! Ideal for swept First Order buttress fins, sensor blades, and armor cheeks.
    """
    if len(pts_2d_xz) < 3:
        return []
    cx = sum(p[0] for p in pts_2d_xz) / len(pts_2d_xz)
    cz = sum(p[1] for p in pts_2d_xz) / len(pts_2d_xz)

    # Ensure counter-clockwise winding in (X, Z)
    area = 0.0
    for i in range(len(pts_2d_xz)):
        x0, z0 = pts_2d_xz[i]
        x1, z1 = pts_2d_xz[(i + 1) % len(pts_2d_xz)]
        area += (x0 * z1 - x1 * z0)
    poly = list(pts_2d_xz) if area > 0 else list(reversed(pts_2d_xz))

    b = min(bevel, half_width_y * 0.42)

    def shrink_pt(px, pz, amt):
        vx = px - cx
        vz = pz - cz
        d = math.hypot(vx, vz)
        if d < 1e-4:
            return px, pz
        s = max(0.2, (d - amt) / d)
        return cx + vx * s, cz + vz * s

    outer_y0 = [matrix @ Vector((x, -half_width_y + b, z)) for x, z in poly]
    outer_y1 = [matrix @ Vector((x, half_width_y - b, z)) for x, z in poly]
    inner_y0 = [matrix @ Vector((shrink_pt(x, z, b)[0], -half_width_y, shrink_pt(x, z, b)[1])) for x, z in poly]
    inner_y1 = [matrix @ Vector((shrink_pt(x, z, b)[0], half_width_y, shrink_pt(x, z, b)[1])) for x, z in poly]

    rings = [inner_y0, outer_y0, outer_y1, inner_y1]
    return add_lofted_solid(
        bm,
        rings,
        mat_idx,
        cap_bottom=True,
        cap_top=True,
        smooth_sides=smooth,
        smooth_caps=False,
    )


def add_snow_ledge_ring(
    bm,
    r_inner,
    r_outer,
    z_base,
    thickness=0.55,
    chamfer_ratio=0.28,
    subdiv=6,
    seed=11,
    y_offset=0.0,
):
    """
    Build a sculpted wind-drifted snow blanket capping an octagonal terrace ledge,
    with organic wind-pillow undulation, rounded overhang lip, and smooth shading.
    """
    oct_in = make_oct_profile(r_inner, r_inner, chamfer_ratio)
    oct_out = make_oct_profile(r_outer, r_outer, chamfer_ratio)

    # Subdivide perimeter for smooth organic snow drifts
    ring_in_2d = []
    ring_out_2d = []
    for i in range(8):
        p0i, p1i = oct_in[i], oct_in[(i + 1) % 8]
        p0o, p1o = oct_out[i], oct_out[(i + 1) % 8]
        for s in range(subdiv):
            t = s / float(subdiv)
            ring_in_2d.append(p0i.lerp(p1i, t))
            ring_out_2d.append(p0o.lerp(p1o, t))

    n = len(ring_in_2d)
    radial_steps = 5  # inner tucked edge -> rise -> drift crown -> rounded lip -> tucked bottom

    def drift_h(px, py, rad_t):
        ang = math.atan2(py, px)
        wave = (
            0.55
            + 0.25 * math.sin(ang * 3.0 + seed * 0.7)
            + 0.14 * math.cos(ang * 7.0 - seed * 1.3)
            + 0.08 * math.sin(px * 0.35 + py * 0.28 + seed)
        )
        # Pillow cross-section: thick inside/mid, smoothly rounding off at outer lip
        profile = math.sin(rad_t * math.pi) ** 0.65
        return thickness * wave * profile

    # Create closed ring loft around the annular snow blanket
    # Cross-section loop around the snow pillow: 6 profile stations per perimeter angle
    prof_t = [0.0, 0.08, 0.35, 0.72, 0.96, 1.0, 0.92, 0.05]
    prof_z_sign = [-0.08, 0.35, 1.0, 0.92, 0.38, -0.04, -0.10, -0.10]

    rings = []
    for k in range(len(prof_t)):
        t = prof_t[k]
        zs = prof_z_sign[k]
        ring = []
        for i in range(n):
            p = ring_in_2d[i].lerp(ring_out_2d[i], t)
            if zs > 0.0:
                zh = z_base + drift_h(p.x, p.y, max(0.08, min(0.95, t))) * zs
            else:
                zh = z_base + zs
            ring.append(Vector((p.x, p.y + y_offset, zh)))
        rings.append(ring)

    # Close cross-section loop smoothly (toroidal annular mesh)
    v_rings = [[bm.verts.new(p) for p in r] for r in rings]
    m_rings = len(v_rings)
    for k in range(m_rings):
        r0 = v_rings[k]
        r1 = v_rings[(k + 1) % m_rings]
        for i in range(n):
            ni = (i + 1) % n
            try:
                f = bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
                f.material_index = MAT_SNOW_DRIFT
                f.smooth = True
            except ValueError:
                pass


# =============================================================================
# 6. SWEPT SPINE AXIS LAW (CONTINUOUS MATHEMATICAL ALIGNMENT)
# =============================================================================

def spine_y(z):
    """
    Swept-angle First Order tower centerline offset in Y as a function of Z.
    Anchor is centered at Y=0 up to the bunker collar (Z=26m), then sweeps smoothly
    backward (-Y) to create an aggressive Starkiller / Star Destroyer superstructure rake.
    """
    if z <= 26.0:
        return 0.0
    t = (z - 26.0) / 84.0
    return -3.6 * (t ** 1.15)


def spine_tangent(z):
    dz = 0.25
    dy = spine_y(z + dz) - spine_y(z - dz)
    return Vector((0.0, dy, 2.0 * dz)).normalized()


# =============================================================================
# 7. ZONE 1: SUB-TERRAIN EMBED SKIRT & TIER-1 BRUTALIST BUNKER (Z = -12m..+10.5m)
# =============================================================================

def build_zone1_bunker_base(bm):
    # 1A. Main Battered Brutalist Caisson & Tier-1 Armor Bastion
    # Z = -12.0m (embed skirt, 42.0m wide) -> Z = 0.0m (39.3m) -> Z = +10.5m (33.9m)
    # Multi-stepped with recessed horizontal shadow reveals & beveled strakes!
    cr1 = 0.44
    profile_specs = [
        # (z, half_width, chamfer_ratio, mat_for_band_above)
        (-12.00, 21.00, cr1, MAT_FERROCRETE),
        (-11.40, 20.90, cr1, MAT_FERROCRETE),
        (-4.50,  20.15, cr1, MAT_FERROCRETE),
        (-4.20,  19.75, cr1, MAT_DARK_STEEL),  # Anchor belt recess
        (-3.60,  19.75, cr1, MAT_FERROCRETE),
        (-3.30,  19.95, cr1, MAT_FERROCRETE),
        (0.00,   19.65, cr1, MAT_FERROCRETE),
        (0.35,   19.45, cr1, MAT_FERROCRETE),
        (3.10,   18.85, cr1, MAT_TRUSS_DARK),  # Recessed shadow groove 1
        (3.30,   18.40, cr1, MAT_TRUSS_DARK),
        (3.70,   18.40, cr1, MAT_DARK_STEEL),
        (3.95,   18.70, cr1, MAT_FERROCRETE),
        (6.85,   18.00, cr1, MAT_TRUSS_DARK),  # Recessed shadow groove 2
        (7.05,   17.55, cr1, MAT_TRUSS_DARK),
        (7.45,   17.55, cr1, MAT_DARK_STEEL),
        (7.70,   17.85, cr1, MAT_DARK_STEEL),  # Upper Tier-1 heavy dark-steel armor cap
        (9.95,   17.30, cr1, MAT_DARK_STEEL),
        (10.50,  16.95, cr1, MAT_DARK_STEEL),
    ]

    rings = []
    ring_mats = []
    for z, hw, cr, m in profile_specs:
        pts = make_oct_profile(hw, hw, cr)
        rings.append([Vector((p.x, p.y, z)) for p in pts])
        ring_mats.append(m)

    add_lofted_solid(
        bm,
        rings,
        MAT_FERROCRETE,
        cap_bottom=True,
        cap_top=True,
        smooth_sides=False,
        mat_top=MAT_DARK_STEEL,
        mat_bottom=MAT_FERROCRETE,
        ring_mats=ring_mats[:-1],
    )

    # 1B. 8 Heavy Vertical Seismic Pilaster Ribs flush on the exact 8 octagonal corners
    oct_pil_bot = make_oct_profile(21.05, 21.05, cr1)
    oct_pil_top = make_oct_profile(17.10, 17.10, cr1)
    for i in range(8):
        p0 = Vector((oct_pil_bot[i].x, oct_pil_bot[i].y, -12.0))
        p1 = Vector((oct_pil_top[i].x, oct_pil_top[i].y, 10.2))
        mat_seg, seg_len = make_basis_from_segment(p0, p1)
        add_beveled_block(bm, MAT_DARK_STEEL, mat_seg, sx=1.75, sy=1.45, sz=seg_len, chamfer=0.18)

    # 1C. 4 Cardinal Armored Blast-Door & Cryo-Intake Bays (N, S, E, W)
    for k in range(4):
        ang = k * (math.pi * 0.5)
        rot_z = Matrix.Rotation(ang, 4, "Z")

        # Heavy cantilevered armored frame hood around blast bay
        hood_m = rot_z @ Matrix.Translation((0.0, 18.60, 4.9)) @ Matrix.Rotation(math.radians(-10.0), 4, "X")
        # Left & right thick armored jamb piers
        for sx_sign in (-1.0, 1.0):
            jamb_m = hood_m @ Matrix.Translation((sx_sign * 4.35, 0.25, -0.35))
            add_beveled_block(bm, MAT_DARK_STEEL, jamb_m, sx=1.55, sy=2.35, sz=8.2, chamfer=0.16)
        # Overhead overhanging armored lintel visor
        lintel_m = hood_m @ Matrix.Translation((0.0, 0.65, 3.65))
        add_beveled_block(bm, MAT_DARK_STEEL, lintel_m, sx=10.6, sy=2.95, sz=1.55, chamfer=0.18)
        # Snow drift on flanking wings of lintel visor (clear of buttress anchor at center!)
        for sx_sign in (-1.0, 1.0):
            snow_m = hood_m @ Matrix.Translation((sx_sign * 3.25, 0.72, 4.55))
            add_beveled_block(bm, MAT_SNOW_DRIFT, snow_m, sx=3.6, sy=2.35, sz=0.45, chamfer=0.16, smooth=True)

        # Recessed dark blast door panel + twin vertical locking ribs
        door_m = hood_m @ Matrix.Translation((0.0, -0.45, -1.2))
        add_beveled_block(bm, MAT_TRUSS_DARK, door_m, sx=7.2, sy=0.75, sz=5.4, chamfer=0.10)
        for rx_pos in (-1.6, 0.0, 1.6):
            rib_m = door_m @ Matrix.Translation((rx_pos, 0.42, 0.0))
            add_beveled_block(bm, MAT_DARK_STEEL, rib_m, sx=0.42, sy=0.35, sz=5.1, chamfer=0.06)

        # Angled Cryo-Intake Louver Grille above the blast door (6 crisp slanted blades)
        for blade_i in range(6):
            bz = 1.45 + blade_i * 0.28
            bl_m = hood_m @ Matrix.Translation((0.0, -0.10, bz)) @ Matrix.Rotation(math.radians(32.0), 4, "X")
            add_beveled_block(bm, MAT_RADAR_HEX, bl_m, sx=6.8, sy=0.65, sz=0.10, chamfer=0.02)

        # Overhead crisp sterile-white bay floodlight strip + flanking crimson status beacons
        light_m = hood_m @ Matrix.Translation((0.0, 0.20, 2.75))
        add_beveled_block(bm, MAT_EMISSIVE_WHITE, light_m, sx=5.8, sy=0.25, sz=0.22, chamfer=0.03)
        for sx_sign in (-1.0, 1.0):
            st_m = hood_m @ Matrix.Translation((sx_sign * 4.35, 1.38, 2.85))
            add_beveled_block(bm, MAT_EMISSIVE_CRIMSON, st_m, sx=0.36, sy=0.22, sz=0.65, chamfer=0.04)

    # 1D. 4 Diagonal Chamfered Sensor/Power Alcoves (NE, NW, SE, SW) with Glowing Slit Windows
    diag_mid_r = oct_diag_dist(18.30, cr1)
    diag_bot_r = oct_diag_dist(19.65, cr1) + 0.35
    diag_top_r = oct_diag_dist(17.20, cr1) + 0.35
    for k in range(4):
        ang = k * (math.pi * 0.5) + (math.pi * 0.25)
        rot_z = Matrix.Rotation(ang, 4, "Z")
        alc_m = rot_z @ Matrix.Translation((0.0, diag_mid_r + 0.25, 5.4)) @ Matrix.Rotation(math.radians(-11.0), 4, "X")

        # Armored beveled window frame hood
        add_beveled_block(bm, MAT_DARK_STEEL, alc_m @ Matrix.Translation((0.0, 0.45, 1.35)), sx=7.4, sy=1.65, sz=0.85, chamfer=0.12)
        add_beveled_block(bm, MAT_DARK_STEEL, alc_m @ Matrix.Translation((0.0, 0.20, -1.35)), sx=7.4, sy=1.35, sz=0.75, chamfer=0.12)
        for sx_sign in (-1.0, 1.0):
            add_beveled_block(bm, MAT_DARK_STEEL, alc_m @ Matrix.Translation((sx_sign * 3.4, 0.25, 0.0)), sx=0.85, sy=1.45, sz=2.6, chamfer=0.10)

        # Glowing twin-tier slit windows (Upper Crimson tactical slit, Lower Ice-White command slit)
        add_beveled_block(bm, MAT_EMISSIVE_CRIMSON, alc_m @ Matrix.Translation((0.0, 0.04, 0.56)), sx=6.1, sy=0.28, sz=0.56, chamfer=0.03)
        add_beveled_block(bm, MAT_EMISSIVE_WHITE, alc_m @ Matrix.Translation((0.0, 0.04, -0.45)), sx=6.1, sy=0.28, sz=0.58, chamfer=0.03)
        # Horizontal armored divider bar & 5 vertical blast mullions
        add_beveled_block(bm, MAT_DARK_STEEL, alc_m @ Matrix.Translation((0.0, 0.24, 0.06)), sx=6.4, sy=0.52, sz=0.30, chamfer=0.05)
        for m_i in range(-2, 3):
            add_beveled_block(bm, MAT_DARK_STEEL, alc_m @ Matrix.Translation((m_i * 1.15, 0.26, 0.0)), sx=0.22, sy=0.50, sz=2.2, chamfer=0.04)

        # Flanking vertical 24-segment armored cryo-coolant pipes hugging the diagonal wall
        for sx_sign in (-1.0, 1.0):
            p_bot = rot_z @ Vector((sx_sign * 4.45, diag_bot_r, -1.0))
            p_top = rot_z @ Vector((sx_sign * 4.45, diag_top_r, 9.8))
            add_beam(bm, MAT_RADAR_HEX, p_bot, p_top, radius=0.38, segments=24, smooth=True, bevel=0.03)
            bm_p, p_len = make_basis_from_segment(p_bot, p_top)
            for cz in (1.5, 4.5, 7.5):
                t_c = (cz + 1.0) / 10.8
                offset_z = (t_c - 0.5) * p_len
                add_beveled_cylinder(
                    bm,
                    MAT_DARK_STEEL,
                    bm_p @ Matrix.Translation((0.0, 0.0, offset_z)),
                    0.50,
                    0.50,
                    0.35,
                    segments=24,
                    bevel=0.04,
                    smooth=True,
                )

    # 1E. Tier-1 Perimeter Parapet Blocks aligned flush to all 8 terrace edges & Snow Drift (Z = +10.5m)
    oct_par = make_oct_profile(16.45, 16.45, cr1)
    for i in range(8):
        p_a = oct_par[i]
        p_b = oct_par[(i + 1) % 8]
        mid_e = (p_a + p_b) * 0.5
        edge_v = p_b - p_a
        edge_len = edge_v.length
        yaw_e = math.atan2(edge_v.y, edge_v.x)
        # Split parapet cleanly around center buttress entry on cardinal/diagonal faces
        for side_s in (-1.0, 1.0):
            seg_len = edge_len * 0.28
            seg_off = edge_v.normalized() * (side_s * edge_len * 0.27)
            pm = Matrix.Translation((mid_e.x + seg_off.x, mid_e.y + seg_off.y, 10.85)) @ Matrix.Rotation(yaw_e, 4, "Z")
            add_beveled_block(bm, MAT_DARK_STEEL, pm, sx=seg_len, sy=0.82, sz=0.92, chamfer=0.10)

    add_snow_ledge_ring(
        bm,
        r_inner=13.5,
        r_outer=16.85,
        z_base=10.50,
        thickness=0.68,
        chamfer_ratio=cr1,
        subdiv=6,
        seed=17,
    )


# =============================================================================
# 8. ZONE 2: TIER-2 COMMAND CITADEL & OBSERVATION SLIT DECK (Z = 10.5m..19.5m)
# =============================================================================

def build_zone2_command_citadel(bm):
    # 2A. Stepped Battered Command Citadel Core
    # Deeply recessed First Order bridge/observation brow between Z=14.6 and Z=16.8!
    cr2 = 0.44
    specs = [
        (10.20, 14.20, cr2, MAT_FERROCRETE),
        (13.80, 13.35, cr2, MAT_DARK_STEEL),
        (14.55, 13.15, cr2, MAT_TRUSS_DARK),   # Lower window sill bevel
        (14.75, 12.15, cr2, MAT_EMISSIVE_WHITE),  # Glowing perimeter slit lower band
        (15.45, 12.15, cr2, MAT_DARK_STEEL),   # Mid armored transom divider
        (15.72, 12.35, cr2, MAT_EMISSIVE_CRIMSON),  # Glowing crimson command upper slit!
        (16.25, 12.35, cr2, MAT_DARK_STEEL),   # Deep cantilevered brow overhang!
        (16.65, 13.55, cr2, MAT_DARK_STEEL),
        (17.45, 13.35, cr2, MAT_DARK_STEEL),
        (17.70, 12.80, cr2, MAT_TRUSS_DARK),   # Upper shadow seam
        (18.00, 12.80, cr2, MAT_DARK_STEEL),
        (18.25, 12.95, cr2, MAT_DARK_STEEL),
        (19.50, 12.35, cr2, MAT_DARK_STEEL),
    ]
    rings = []
    ring_mats = []
    for z, hw, cr, m in specs:
        pts = make_oct_profile(hw, hw, cr)
        rings.append([Vector((p.x, p.y, z)) for p in pts])
        ring_mats.append(m)

    add_lofted_solid(
        bm,
        rings,
        MAT_DARK_STEEL,
        cap_bottom=True,
        cap_top=True,
        smooth_sides=False,
        mat_top=MAT_DARK_STEEL,
        ring_mats=ring_mats[:-1],
    )

    # 2B. 32 Angled Armored Blast Mullions Wrapping the Command Observation Slit Deck
    oct_bot = make_oct_profile(13.05, 13.05, cr2)
    oct_top = make_oct_profile(13.45, 13.45, cr2)
    for edge_i in range(8):
        p0b, p1b = oct_bot[edge_i], oct_bot[(edge_i + 1) % 8]
        p0t, p1t = oct_top[edge_i], oct_top[(edge_i + 1) % 8]
        edge_dir = (p1b - p0b).normalized()
        out_nrm = Vector((edge_dir.y, -edge_dir.x, 0.0)).normalized()
        for m_i in range(4):
            t = (m_i + 0.5) / 4.0
            pb = p0b.lerp(p1b, t) + Vector((0.0, 0.0, 14.45)) - out_nrm * 0.25
            pt = p0t.lerp(p1t, t) + Vector((0.0, 0.0, 16.75)) + out_nrm * 0.05
            mat_m, len_m = make_basis_from_segment(pb, pt)
            add_beveled_block(bm, MAT_DARK_STEEL, mat_m, sx=0.38, sy=0.72, sz=len_m, chamfer=0.05)

    # 2C. 8 Cryo-Radiator Cooling Fin Banks flanking the Cardinal Buttresses on Tier-2 Roof (Z = +19.5m)
    for k in range(4):
        ang = k * (math.pi * 0.5)
        rot_z = Matrix.Rotation(ang, 4, "Z")
        for sx_s in (-1.0, 1.0):
            rad_m = rot_z @ Matrix.Translation((sx_s * 4.15, 10.95, 20.15))
            add_beveled_block(bm, MAT_TRUSS_DARK, rad_m, sx=3.4, sy=2.1, sz=1.30, chamfer=0.10)
            for f_i in range(8):
                fx = -1.35 + f_i * 0.385
                fin_m = rad_m @ Matrix.Translation((fx, 0.0, 0.42))
                add_beveled_block(bm, MAT_RADAR_HEX, fin_m, sx=0.11, sy=1.95, sz=1.18, chamfer=0.02)
            add_beveled_block(bm, MAT_EMISSIVE_AMBER, rad_m @ Matrix.Translation((0.0, 1.08, 0.15)), sx=0.72, sy=0.15, sz=0.22, chamfer=0.02)

    # 2D. Tier-2 Snow-Draped Terrace Ledge (Z = +19.5m)
    add_snow_ledge_ring(
        bm,
        r_inner=9.3,
        r_outer=12.25,
        z_base=19.50,
        thickness=0.58,
        chamfer_ratio=cr2,
        subdiv=5,
        seed=41,
    )


# =============================================================================
# 9. ZONE 3: TIER-3 COLLAR, 8 DIAGONAL BUTTRESS FINS & TRACKER DISHES (Z=19.5..44m)
# =============================================================================

def build_small_tracker_dish(bm, base_pos, yaw_deg, pitch_deg, radius=3.1):
    """
    Secondary compact First Order shrouded parabolic tracker dish (24 segments)
    mounted on a heavy flanged armored pedestal.
    """
    base_pos = Vector(base_pos)
    # Flanged pedestal base
    add_beveled_cylinder(
        bm,
        MAT_DARK_STEEL,
        Matrix.Translation(base_pos + Vector((0, 0, 1.1))),
        1.25,
        0.92,
        2.2,
        segments=24,
        bevel=0.08,
        smooth=True,
    )
    # Azimuth turntable ring
    add_beveled_cylinder(
        bm,
        MAT_TRUSS_DARK,
        Matrix.Translation(base_pos + Vector((0, 0, 2.35))),
        1.05,
        1.05,
        0.45,
        segments=24,
        bevel=0.05,
        smooth=True,
    )
    # Elevation yoke forks
    yaw_m = Matrix.Translation(base_pos + Vector((0, 0, 2.55))) @ Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
    for sx_s in (-1.0, 1.0):
        add_beveled_block(bm, MAT_DARK_STEEL, yaw_m @ Matrix.Translation((sx_s * 0.72, 0.0, 0.85)), sx=0.34, sy=0.75, sz=1.65, chamfer=0.05)

    # Dish local frame (local +Z points along dish boresight)
    dish_m = (
        yaw_m
        @ Matrix.Translation((0.0, 0.0, 1.45))
        @ Matrix.Rotation(math.radians(90.0 - pitch_deg), 4, "X")
        @ Matrix.Translation((0.0, 0.0, 0.55))
    )
    # Parabolic reflector shell (24 segments, 5 radial rings)
    segs = 24
    focal = radius * 0.88
    front_rings = []
    back_rings = []
    for ri in range(5):
        t = (ri + 0.15) / 4.15
        r_cur = radius * t
        z_f = (r_cur * r_cur) / (4.0 * focal)
        z_b = z_f - (0.34 - 0.14 * t)
        fr = []
        br = []
        for si in range(segs):
            a = (2.0 * math.pi * si) / segs
            fr.append(dish_m @ Vector((r_cur * math.cos(a), r_cur * math.sin(a), z_f)))
            br.append(dish_m @ Vector((r_cur * math.cos(a), r_cur * math.sin(a), z_b)))
        front_rings.append(fr)
        back_rings.append(br)

    # Build thick dish shell (front face + rim + back face)
    all_rings = [front_rings[0]] + front_rings[1:] + list(reversed(back_rings))
    add_lofted_solid(
        bm,
        all_rings,
        MAT_RADAR_HEX,
        cap_bottom=True,
        cap_top=True,
        smooth_sides=True,
        smooth_caps=False,
    )
    # Dark steel armored outer shroud lip
    rim_z = (radius * radius) / (4.0 * focal)
    add_beveled_cylinder(
        bm,
        MAT_DARK_STEEL,
        dish_m @ Matrix.Translation((0, 0, rim_z - 0.08)),
        radius + 0.16,
        radius + 0.22,
        0.55,
        segments=24,
        bevel=0.05,
        smooth=True,
        cap_bottom=False,
        cap_top=False,
    )
    # Rear counterweight electronics box
    add_beveled_block(bm, MAT_DARK_STEEL, dish_m @ Matrix.Translation((0, 0, -0.65)), sx=1.45, sy=1.45, sz=0.95, chamfer=0.10)
    # Central feed tripod + emitter pod
    feed_z = focal * 0.92
    for ti in range(3):
        a = (2.0 * math.pi * ti) / 3.0 + 0.5
        p0 = dish_m @ Vector((radius * 0.72 * math.cos(a), radius * 0.72 * math.sin(a), (radius * 0.72) ** 2 / (4.0 * focal)))
        p1 = dish_m @ Vector((0.28 * math.cos(a), 0.28 * math.sin(a), feed_z))
        add_beam(bm, MAT_TRUSS_DARK, p0, p1, radius=0.085, segments=8, smooth=False)
    add_beveled_cylinder(bm, MAT_DARK_STEEL, dish_m @ Matrix.Translation((0, 0, feed_z)), 0.42, 0.26, 0.95, segments=24, bevel=0.04, smooth=True)
    add_beveled_cylinder(bm, MAT_EMISSIVE_CRIMSON, dish_m @ Matrix.Translation((0, 0, feed_z - 0.48)), 0.24, 0.24, 0.16, segments=24, bevel=0.02, smooth=True)


def build_zone3_collar_and_buttresses(bm):
    # 3A. Tier-3 Armored Comms Collar Pedestal (Z = +19.2m to Z = +26.0m)
    cr3 = 0.44
    collar_specs = [
        (19.20, 9.65, cr3, MAT_DARK_STEEL),
        (22.40, 8.75, cr3, MAT_TRUSS_DARK),
        (22.65, 8.30, cr3, MAT_TRUSS_DARK),
        (23.10, 8.30, cr3, MAT_DARK_STEEL),
        (23.35, 8.60, cr3, MAT_DARK_STEEL),
        (24.90, 8.20, cr3, MAT_DARK_STEEL),
        (25.30, 9.10, cr3, MAT_DARK_STEEL),  # Cantilevered observation ring lip at Z=26m!
        (26.00, 8.85, cr3, MAT_DARK_STEEL),
    ]
    rings = []
    ring_mats = []
    for z, hw, cr, m in collar_specs:
        pts = make_oct_profile(hw, hw, cr)
        rings.append([Vector((p.x, p.y, z)) for p in pts])
        ring_mats.append(m)
    add_lofted_solid(
        bm,
        rings,
        MAT_DARK_STEEL,
        cap_bottom=True,
        cap_top=True,
        smooth_sides=False,
        ring_mats=ring_mats[:-1],
    )

    # Perimeter tactical crimson/white collar lights flush on all 8 octagonal collar edges
    oct_lit = make_oct_profile(9.05, 9.05, cr3)
    for i in range(8):
        p_a = oct_lit[i]
        p_b = oct_lit[(i + 1) % 8]
        mid_e = (p_a + p_b) * 0.5
        edge_v = p_b - p_a
        yaw_e = math.atan2(edge_v.y, edge_v.x)
        lm = Matrix.Translation((mid_e.x, mid_e.y, 25.60)) @ Matrix.Rotation(yaw_e, 4, "Z")
        mat_l = MAT_EMISSIVE_CRIMSON if (i % 2 == 0) else MAT_EMISSIVE_WHITE
        add_beveled_block(bm, mat_l, lm, sx=2.6, sy=0.22, sz=0.26, chamfer=0.03)

    # Snow drift on Tier-3 collar top deck (Z = +26.0m)
    add_snow_ledge_ring(
        bm,
        r_inner=5.2,
        r_outer=8.70,
        z_base=26.00,
        thickness=0.48,
        chamfer_ratio=cr3,
        subdiv=5,
        seed=73,
    )

    # 3B. 4 MONUMENTAL SWEPT DIAGONAL STEEL BUTTRESS FINS (N, S, E, W)
    # Anchor solidly onto the Tier-1 armored roof & blast-bay lintel bridge (Z = 9.5m, R = 17.6m)
    # leaving the cardinal blast doors completely unobstructed below, and sweep steeply upward
    # to lock into the tower armored core at Z = +45.5m!
    for k in range(4):
        ang = k * (math.pi * 0.5)
        rot_z = Matrix.Rotation(ang, 4, "Z")

        top_r_anchor = 3.8
        outer_fin_poly = [
            (17.75, 9.40),
            (17.15, 13.60),
            (14.55, 15.20),   # Pronounced lower shoulder ledge (collects snow!)
            (13.60, 15.65),
            (10.80, 26.20),
            (8.60,  28.60),   # Secondary armored setback notch
            (6.40,  40.00),
            (4.80,  45.50),
            (top_r_anchor, 45.50),
            (top_r_anchor, 25.50),
            (8.50,  19.00),
            (12.20, 10.20),
            (14.50, 9.40),
        ]
        add_extruded_polygon_beveled(
            bm,
            MAT_DARK_STEEL,
            outer_fin_poly,
            half_width_y=1.18,
            matrix=rot_z,
            bevel=0.16,
        )

        # Heavy chamfered anchor plinth locking fin onto the blast-bay lintel deck
        add_beveled_block(
            bm,
            MAT_DARK_STEEL,
            rot_z @ Matrix.Translation((16.1, 0.0, 9.9)),
            sx=3.8,
            sy=3.15,
            sz=1.35,
            chamfer=0.18,
        )

        # Raised outer dorsal armor spine rail along the diagonal leading edge
        for p0_2d, p1_2d, rw in [
            ((17.25, 13.30), (14.45, 15.30), 0.72),
            ((13.65, 15.65), (10.75, 26.25), 0.68),
            ((8.65, 28.50), (5.05, 45.00), 0.58),
        ]:
            p0 = rot_z @ Vector((p0_2d[0], 0.0, p0_2d[1]))
            p1 = rot_z @ Vector((p1_2d[0], 0.0, p1_2d[1]))
            m_sp, l_sp = make_basis_from_segment(p0, p1)
            add_beveled_block(bm, MAT_RADAR_HEX, m_sp, sx=1.15, sy=rw * 2.0, sz=l_sp + 0.4, chamfer=0.12)

        # Structural side web ribs & gusset flanges on both faces of each buttress
        for rib_z, r_in, r_out in [
            (12.2, 12.6, 17.0),
            (18.0, 9.8, 12.8),
            (23.5, 8.0, 11.1),
            (32.5, 4.4, 7.6),
            (39.0, 4.1, 6.4),
        ]:
            rm = rot_z @ Matrix.Translation(((r_in + r_out) * 0.5, 0.0, rib_z))
            add_beveled_block(bm, MAT_TRUSS_DARK, rm, sx=(r_out - r_in), sy=2.72, sz=0.58, chamfer=0.07)

        # Twin heavy diagonal coolant/power conduits nestled along inner flanks
        for side_s in (-1.0, 1.0):
            cp0 = rot_z @ Vector((14.2, side_s * 1.28, 10.6))
            cp1 = rot_z @ Vector((6.2, side_s * 1.18, 37.0))
            add_beam(bm, MAT_RADAR_HEX, cp0, cp1, radius=0.24, segments=16, smooth=True, bevel=0.02)

        # Sculpted snow drift resting on the angled buttress shoulder steps
        sh_m = rot_z @ Matrix.Translation((14.25, 0.0, 15.55)) @ Matrix.Rotation(math.radians(-18.0), 4, "Y")
        add_beveled_block(bm, MAT_SNOW_DRIFT, sh_m, sx=2.15, sy=2.15, sz=0.46, chamfer=0.18, smooth=True)
        sh2_m = rot_z @ Matrix.Translation((9.70, 0.0, 27.65)) @ Matrix.Rotation(math.radians(-26.0), 4, "Y")
        add_beveled_block(bm, MAT_SNOW_DRIFT, sh2_m, sx=1.95, sy=1.95, sz=0.42, chamfer=0.16, smooth=True)

        # Recessed crimson warning accent strip on upper buttress flank
        for side_s in (-1.0, 1.0):
            em_m = rot_z @ Matrix.Translation((7.1, side_s * 1.19, 34.8)) @ Matrix.Rotation(math.radians(-14.0), 4, "Y")
            add_beveled_block(bm, MAT_EMISSIVE_CRIMSON, em_m, sx=0.35, sy=0.14, sz=3.2, chamfer=0.03)

    # 3C. 4 Secondary Diagonal Stabilizer Fins (NE, NW, SE, SW: Z = 10.5m..34.0m)
    for k in range(4):
        ang = k * (math.pi * 0.5) + (math.pi * 0.25)
        rot_z = Matrix.Rotation(ang, 4, "Z")
        sub_poly = [
            (17.60, 10.40),
            (14.50, 19.20),
            (11.40, 21.80),
            (6.50,  34.00),
            (4.30,  34.00),
            (4.30,  24.00),
            (9.80,  18.50),
            (13.80, 10.40),
        ]
        add_extruded_polygon_beveled(
            bm,
            MAT_DARK_STEEL,
            sub_poly,
            half_width_y=0.72,
            matrix=rot_z,
            bevel=0.12,
        )
        for side_s in (-1.0, 1.0):
            sm = rot_z @ Matrix.Translation((8.8, side_s * 0.74, 25.0)) @ Matrix.Rotation(math.radians(-20.0), 4, "Y")
            add_beveled_block(bm, MAT_EMISSIVE_WHITE, sm, sx=0.25, sy=0.12, sz=2.1, chamfer=0.02)

    # 3D. 2 Secondary Shrouded Parabolic Tracker Dishes on Cantilevered Tier-2 Armored Sponsons
    for sx_s, yaw_d, pitch_d in [(-1.0, -135.0, 34.0), (1.0, 142.0, 26.0)]:
        sponson_pos = Vector((sx_s * 14.3, -4.6, 19.4))
        # Cantilevered armored sponson deck & angled support bracket anchored into Tier-2 wall
        add_beveled_block(bm, MAT_DARK_STEEL, Matrix.Translation(sponson_pos + Vector((0, 0, -0.45))), sx=3.8, sy=3.8, sz=0.95, chamfer=0.14)
        add_beam(
            bm,
            MAT_TRUSS_DARK,
            Vector((sx_s * 11.8, -4.6, 15.8)),
            sponson_pos + Vector((sx_s * 0.8, 0.0, -0.8)),
            radius=0.42,
            segments=8,
        )
        build_small_tracker_dish(bm, base_pos=sponson_pos, yaw_deg=yaw_d, pitch_deg=pitch_d, radius=3.0)


# =============================================================================
# 10. ZONE 4: SWEPT ARMORED SPINE, TAPERED LATTICE MAST & GIMBAL YOKE (Z=24..108m)
# =============================================================================

def build_zone4_tower_spine_and_lattice(bm):
    # 4A. Tapered 4-Chord Structural Space-Frame Lattice Core (Z = 24.0m to Z = 104.0m)
    z_levels = [24.0, 30.0, 36.0, 42.0, 48.0, 54.0, 60.0, 66.0, 72.0, 78.0, 84.0, 90.0, 96.0, 102.0]

    def chord_half_width(z):
        t = (z - 24.0) / 78.0
        # Tapers smoothly from 4.4m half-width (8.8m wide) down to 1.35m half-width (2.7m wide)
        return 4.40 * (1.0 - t) + 1.35 * t

    def corner_pts(z):
        hw_x = chord_half_width(z)
        hw_y = hw_x * 0.92
        cy = spine_y(z)
        return [
            Vector((-hw_x, cy - hw_y, z)),
            Vector((hw_x,  cy - hw_y, z)),
            Vector((hw_x,  cy + hw_y, z)),
            Vector((-hw_x, cy + hw_y, z)),
        ]

    for b_i in range(len(z_levels) - 1):
        z0 = z_levels[b_i]
        z1 = z_levels[b_i + 1]
        c0 = corner_pts(z0)
        c1 = corner_pts(z1)
        t_bay = b_i / float(len(z_levels) - 1)
        chord_r = 0.42 * (1.0 - t_bay) + 0.19 * t_bay
        brace_r = 0.17 * (1.0 - t_bay) + 0.09 * t_bay

        # 4 heavy corner chords + gusset joint collars
        for ci in range(4):
            add_beam(bm, MAT_TRUSS_DARK, c0[ci], c1[ci], radius=chord_r, segments=8, smooth=False)
            # Collar block at level node
            add_beveled_block(
                bm,
                MAT_DARK_STEEL,
                Matrix.Translation(c1[ci]),
                sx=chord_r * 2.45,
                sy=chord_r * 2.45,
                sz=chord_r * 1.9,
                chamfer=0.05,
            )

        # Horizontal diaphragm frame & X-bracing on all 4 lattice faces
        for ci in range(4):
            ni = (ci + 1) % 4
            add_beam(bm, MAT_TRUSS_DARK, c1[ci], c1[ni], radius=brace_r * 1.15, segments=8, smooth=False)
            add_beam(bm, MAT_TRUSS_DARK, c0[ci], c1[ni], radius=brace_r, segments=8, smooth=False)
            add_beam(bm, MAT_TRUSS_DARK, c0[ni], c1[ci], radius=brace_r, segments=8, smooth=False)

        # Internal horizontal X-tie every second bay for visual depth
        if b_i % 2 == 1:
            add_beam(bm, MAT_TRUSS_DARK, c1[0], c1[2], radius=brace_r * 0.9, segments=6, smooth=False)
            add_beam(bm, MAT_TRUSS_DARK, c1[1], c1[3], radius=brace_r * 0.9, segments=6, smooth=False)

    # 4B. Central Pressurized 32-Segment Waveguide Riser Conduit (Z = 24.0m to Z = 104.0m)
    riser_segs = 32
    riser_rings = []
    for z_step in range(17):
        z = 24.0 + z_step * 5.0
        t = (z - 24.0) / 80.0
        rad = 1.45 * (1.0 - t) + 0.58 * t
        cy = spine_y(z)
        base_c = make_circle_profile(rad, segments=riser_segs)
        riser_rings.append([Vector((p.x, p.y + cy, z)) for p in base_c])
    add_lofted_solid(bm, riser_rings, MAT_RADAR_HEX, cap_bottom=True, cap_top=True, smooth_sides=True)

    # Flanged expansion collar rings along the central waveguide riser every 8m
    for z in range(28, 102, 8):
        t = (z - 24.0) / 80.0
        rad = 1.45 * (1.0 - t) + 0.58 * t
        cy = spine_y(z)
        tang = spine_tangent(z)
        m_f, _ = make_basis_from_segment(Vector((0, cy, z)) - tang * 0.25, Vector((0, cy, z)) + tang * 0.25)
        add_beveled_cylinder(bm, MAT_DARK_STEEL, m_f, rad + 0.34, rad + 0.34, 0.52, segments=32, bevel=0.06, smooth=True)

    # 4C. Dramatic Swept Armored Dorsal Spine Fin (-Y side, Z = 25.0m to Z = 103.0m)
    # Multi-stepped razor-edged First Order dark-steel fin giving iconic Star Wars silhouette!
    spine_tiers = [
        # (z_bot, z_top, y_back_bot, y_back_top, half_w_x)
        (24.5, 48.0, -7.8, -7.6, 2.35),
        (47.0, 74.0, -7.4, -7.2, 1.85),
        (73.0, 94.0, -6.9, -6.5, 1.35),
        (93.0, 103.5, -6.0, -4.9, 0.95),
    ]
    for zb, zt, ybb, ybt, hwx in spine_tiers:
        # Anchor front of fin into the lattice core
        yfb = spine_y(zb) - chord_half_width(zb) * 0.55
        yft = spine_y(zt) - chord_half_width(zt) * 0.55
        # Build polygon in (Y, Z) plane rotated into world space via +90 deg Z rotation!
        # Wait: add_extruded_polygon_beveled extrudes (X, Z) across Y; rotating +90 deg around Z
        # maps local X -> world Y and local Y -> world -X!
        poly_yz = [
            (yfb, zb),
            (ybb, zb),
            (ybt, zt - 1.2),
            (ybt + 0.85, zt),
            (yft, zt),
        ]
        add_extruded_polygon_beveled(
            bm,
            MAT_DARK_STEEL,
            poly_yz,
            half_width_y=hwx,
            matrix=Matrix.Rotation(math.pi * 0.5, 4, "Z"),
            bevel=0.14,
        )
        # Snow cap resting on each dorsal spine setback shelf!
        snow_y = (ybt + yft) * 0.5
        add_beveled_block(
            bm,
            MAT_SNOW_DRIFT,
            Matrix.Translation((0.0, snow_y - 0.35, zt + 0.16)),
            sx=hwx * 1.75,
            sy=abs(yft - ybt) * 0.72,
            sz=0.38,
            chamfer=0.14,
            smooth=True,
        )

    # Recessed crimson & white vertical deck slits along the dorsal spine flanks
    for z_slit in (34.0, 41.0, 56.0, 65.0, 81.0, 88.0):
        cy = spine_y(z_slit)
        t_s = (z_slit - 24.0) / 80.0
        hwx = 2.35 if z_slit < 48 else (1.85 if z_slit < 74 else 1.35)
        y_pos = cy - (3.8 * (1.0 - t_s) + 2.4 * t_s)
        mat_s = MAT_EMISSIVE_CRIMSON if (int(z_slit) % 2 == 0) else MAT_EMISSIVE_WHITE
        for sx_s in (-1.0, 1.0):
            add_beveled_block(
                bm,
                mat_s,
                Matrix.Translation((sx_s * (hwx + 0.02), y_pos, z_slit)),
                sx=0.14,
                sy=1.65,
                sz=0.34,
                chamfer=0.02,
            )

    # 4D. Twin Swept Armored Side Flank Cheek Shrouds (+X and -X, Z = 26.0m to Z = 86.0m)
    for sx_s in (-1.0, 1.0):
        # Segmented overlapping dark-steel armor plates framing the lattice tower
        for pb_z, pt_z in [(26.0, 42.0), (43.2, 60.0), (61.2, 76.0), (77.2, 87.5)]:
            hb = chord_half_width(pb_z)
            ht = chord_half_width(pt_z)
            p0 = Vector((sx_s * (hb + 0.48), spine_y(pb_z) - 0.35, pb_z))
            p1 = Vector((sx_s * (ht + 0.48), spine_y(pt_z) - 0.35, pt_z))
            m_pl, l_pl = make_basis_from_segment(p0, p1)
            plate_depth = (hb + ht) * 0.56
            add_beveled_block(bm, MAT_DARK_STEEL, m_pl, sx=0.68, sy=plate_depth, sz=l_pl, chamfer=0.10)
            # Outer mid-grey trim rib
            add_beveled_block(
                bm,
                MAT_RADAR_HEX,
                m_pl @ Matrix.Translation((sx_s * 0.32, 0.0, 0.0)),
                sx=0.22,
                sy=plate_depth * 0.45,
                sz=l_pl * 0.86,
                chamfer=0.04,
            )

    # 4E. 4 Cantilevered Maintenance Catwalk Ring Decks (Z = 42m, 60m, 78m, 96m) with Railings
    for z_deck in (42.0, 60.0, 78.0, 96.0):
        hw = chord_half_width(z_deck) + 1.45
        cy = spine_y(z_deck)
        deck_oct_b = [Vector((p.x, p.y + cy, z_deck - 0.45)) for p in make_oct_profile(hw - 0.35, hw - 0.35, 0.28)]
        deck_oct_t = [Vector((p.x, p.y + cy, z_deck)) for p in make_oct_profile(hw, hw, 0.28)]
        add_lofted_solid(bm, [deck_oct_b, deck_oct_t], MAT_DARK_STEEL, cap_bottom=True, cap_top=True)

        # Perimeter stanchions & double safety rails
        rail_pts = make_oct_profile(hw - 0.14, hw - 0.14, 0.28)
        for ri in range(8):
            p_a = Vector((rail_pts[ri].x, rail_pts[ri].y + cy, z_deck))
            p_b = Vector((rail_pts[(ri + 1) % 8].x, rail_pts[(ri + 1) % 8].y + cy, z_deck))
            # Corner stanchion
            add_beam(bm, MAT_TRUSS_DARK, p_a, p_a + Vector((0, 0, 1.15)), radius=0.055, segments=6)
            # Top & mid rails
            add_beam(bm, MAT_TRUSS_DARK, p_a + Vector((0, 0, 1.10)), p_b + Vector((0, 0, 1.10)), radius=0.045, segments=6)
            add_beam(bm, MAT_TRUSS_DARK, p_a + Vector((0, 0, 0.58)), p_b + Vector((0, 0, 0.58)), radius=0.038, segments=6)

        # Light snow dusting along outer deck lip
        add_snow_ledge_ring(
            bm,
            r_inner=hw - 1.15,
            r_outer=hw - 0.10,
            z_base=z_deck + 0.02,
            thickness=0.22,
            chamfer_ratio=0.28,
            subdiv=3,
            seed=int(z_deck),
            y_offset=cy,
        )

    # 4F. Heavy Forward Armored Gimbal Mount Housing & Elevation Yoke (Z = 54m..70m, +Y face)
    # Supports the colossal 28m hexagonal First Order radar dish!
    gimbal_z = 64.5
    gy = spine_y(gimbal_z)
    # Massive armored housing block protruding forward (+Y) from the tower core
    add_beveled_block(
        bm,
        MAT_DARK_STEEL,
        Matrix.Translation((0.0, gy + 2.8, gimbal_z)),
        sx=7.4,
        sy=7.6,
        sz=10.8,
        chamfer=0.32,
    )
    # Armored sloped under-chin bracket bracing into the tower at Z = 54m
    chin_poly = [
        (gy + 1.8, 52.5),
        (gy + 6.4, 59.5),
        (gy + 6.4, 64.0),
        (gy + 1.8, 64.0),
    ]
    add_extruded_polygon_beveled(
        bm,
        MAT_DARK_STEEL,
        chin_poly,
        half_width_y=2.95,
        matrix=Matrix.Rotation(math.pi * 0.5, 4, "Z"),
        bevel=0.18,
    )
    # Rear counterweight electronics housing (-Y) with heat-sink fins
    add_beveled_block(
        bm,
        MAT_DARK_STEEL,
        Matrix.Translation((0.0, gy - 5.2, gimbal_z + 0.8)),
        sx=5.4,
        sy=4.2,
        sz=7.4,
        chamfer=0.24,
    )
    for fi in range(-4, 5):
        add_beveled_block(
            bm,
            MAT_RADAR_HEX,
            Matrix.Translation((fi * 0.52, gy - 7.35, gimbal_z + 0.8)),
            sx=0.14,
            sy=0.85,
            sz=5.6,
            chamfer=0.02,
        )
    # Glowing crimson targeting telemetry slits on gimbal cheek flanks
    for sx_s in (-1.0, 1.0):
        add_beveled_block(
            bm,
            MAT_EMISSIVE_CRIMSON,
            Matrix.Translation((sx_s * 3.74, gy + 3.4, gimbal_z + 2.2)),
            sx=0.16,
            sy=3.2,
            sz=0.45,
            chamfer=0.03,
        )
        add_beveled_block(
            bm,
            MAT_EMISSIVE_WHITE,
            Matrix.Translation((sx_s * 3.74, gy + 3.4, gimbal_z + 1.3)),
            sx=0.16,
            sy=3.2,
            sz=0.35,
            chamfer=0.03,
        )

    # Twin heavy forward yoke cheek arms holding the horizontal 32-segment trunnion axle
    trunnion_pos = Vector((0.0, gy + 8.8, gimbal_z + 1.2))
    for sx_s in (-1.0, 1.0):
        arm_poly = [
            (gy + 4.8, gimbal_z - 3.6),
            (trunnion_pos.y + 1.35, trunnion_pos.z - 1.5),
            (trunnion_pos.y + 1.35, trunnion_pos.z + 1.5),
            (gy + 4.8, gimbal_z + 4.4),
        ]
        add_extruded_polygon_beveled(
            bm,
            MAT_DARK_STEEL,
            arm_poly,
            half_width_y=0.72,
            matrix=Matrix.Translation((sx_s * 3.25, 0.0, 0.0)) @ Matrix.Rotation(math.pi * 0.5, 4, "Z"),
            bevel=0.12,
        )
        # Flanged bearing cap on outer face of yoke arm
        cap_m = Matrix.Translation((sx_s * 4.08, trunnion_pos.y, trunnion_pos.z)) @ Matrix.Rotation(math.pi * 0.5, 4, "Y")
        add_beveled_cylinder(bm, MAT_RADAR_HEX, cap_m, 1.45, 1.25, 0.65, segments=32, bevel=0.08, smooth=True)

    # Central horizontal 32-segment machined trunnion axle spanning between yoke arms
    axle_m = Matrix.Translation(trunnion_pos) @ Matrix.Rotation(math.pi * 0.5, 4, "Y")
    add_beveled_cylinder(bm, MAT_TRUSS_DARK, axle_m, 1.08, 1.08, 7.6, segments=32, bevel=0.08, smooth=True)

    return trunnion_pos


# =============================================================================
# 11. ZONE 5: COLOSSAL 28M-DIAMETER HEXAGONAL FIRST ORDER TARGETING RADAR DISH
# =============================================================================

def hex_radius_scale(angle_rad):
    """
    Exact polar radius ratio R_hex(theta) / R_circumradius for a regular hexagon
    with flat top/bottom edges (vertices at 0, 60, 120, 180, 240, 300 deg).
    """
    a_edge = (angle_rad % (math.pi / 3.0)) - (math.pi / 6.0)
    return math.cos(math.pi / 6.0) / max(math.cos(a_edge), 1e-4)


def build_zone5_colossal_radar_dish(bm, trunnion_pos):
    """
    Build the centerpiece 28.0m-diameter hexagonal First Order targeting radar dish:
    - 36 circumferential segments x 7 parabolic radial rings blending circular core into
      crisp hexagonal armored outer silhouette (R_outer = 14.0m -> 28.0m tip-to-tip!).
    - Raised beveled radial armor ribs & concentric stiffening rings.
    - Thick chamfered outer hexagonal armor shroud + 6 corner crimson alignment beacons +
      lower-rim wind-drifted snow cap.
    - Intricate 3D spaceframe back-truss + 32-segment central elevation hub + dual
      hydraulic pitch-actuator rams bracing back to the tower gimbal!
    - Central 32-segment crimson targeting emitter + 3 heavy aerodynamic truss tripod
      feed struts converging on a multi-tier 32-segment First Order focal feed horn!
    """
    R_OUTER = 14.0      # 28.0m tip-to-tip diameter!
    FOCAL_LEN = 11.4    # Crisp dramatic parabolic curvature (rim depth ~4.3m)
    SEGS = 36           # 6 subdivisions per hex side (>= 32 segments!)
    RAD_RINGS = 7
    PITCH_DEG = 28.0    # Aimed 28 deg upward toward orbit (+Y / +Z)

    # Dish boresight local +Z points along (0, cos(28), sin(28))
    # Rotate +X by -(90 - 28) = -62 deg maps local +Z (0,0,1) -> (0, sin(62), cos(62)) = (0, cos(28), sin(28))!
    dish_rot = Matrix.Rotation(math.radians(-(90.0 - PITCH_DEG)), 4, "X")
    # Dish apex sits 3.8m forward along boresight from the trunnion pivot so the deep back-truss
    # wraps solidly around the trunnion hub!
    boresight = (dish_rot @ Vector((0.0, 0.0, 1.0))).normalized()
    dish_origin = trunnion_pos + boresight * 3.65
    dish_m = Matrix.Translation(dish_origin) @ dish_rot

    def dish_point(t_rad, angle_rad, z_offset=0.0):
        # Blend from circular central emitter hub (t <= 0.20) to razor-crisp hexagon (t = 1.0)
        hex_s = hex_radius_scale(angle_rad)
        blend = max(0.0, min(1.0, (t_rad - 0.16) / 0.84))
        r_eff = R_OUTER * t_rad * (1.0 * (1.0 - blend) + hex_s * blend)
        z_parab = (r_eff * r_eff) / (4.0 * FOCAL_LEN)
        return Vector((r_eff * math.cos(angle_rad), r_eff * math.sin(angle_rad), z_parab + z_offset))

    # 5A. Parabolic Hexagonal Reflector Bowl (Front Hex-Steel Face + Dark-Steel Back Skin)
    front_rings = []
    back_rings = []
    t_vals = [0.16, 0.28, 0.42, 0.56, 0.70, 0.85, 0.975]
    for idx_r, t_rad in enumerate(t_vals):
        f_ring = []
        b_ring = []
        thick = 0.62 * (1.0 - t_rad * 0.45)
        for s_i in range(SEGS):
            ang = (2.0 * math.pi * s_i) / SEGS
            f_ring.append(dish_m @ dish_point(t_rad, ang, 0.0))
            b_ring.append(dish_m @ dish_point(t_rad, ang, -thick))
        front_rings.append(f_ring)
        back_rings.append(b_ring)

    # Loft front reflector bowl (MAT_RADAR_HEX, smooth)
    add_lofted_solid(
        bm,
        front_rings,
        MAT_RADAR_HEX,
        cap_bottom=False,
        cap_top=False,
        smooth_sides=True,
    )
    # Loft back armored dish shell (MAT_DARK_STEEL, reversed order for outward normals)
    add_lofted_solid(
        bm,
        list(reversed(back_rings)),
        MAT_DARK_STEEL,
        cap_bottom=False,
        cap_top=False,
        smooth_sides=True,
    )

    # 5B. Heavy Multi-Beveled Outer Hexagonal Armored Shroud Rim (Full 28.0m Diameter!)
    rim_profile = [
        # (t_rad, z_off, mat_after)
        (0.960,  0.10, MAT_DARK_STEEL),   # Inner front lip
        (0.978,  0.58, MAT_DARK_STEEL),   # Raised armored brow
        (1.015,  0.58, MAT_DARK_STEEL),   # Outer beveled crown
        (1.032,  0.22, MAT_DARK_STEEL),   # Outer armor wall (true 28m+ silhouette!)
        (1.032, -0.78, MAT_TRUSS_DARK),
        (1.005, -1.08, MAT_DARK_STEEL),   # Rear outer bevel
        (0.955, -0.92, MAT_DARK_STEEL),   # Rear inner flange
        (0.955, -0.35, MAT_DARK_STEEL),   # Connects solidly into back skin
    ]
    shroud_rings = []
    shroud_mats = []
    for t_r, zo, m in rim_profile:
        ring = []
        for s_i in range(SEGS):
            ang = (2.0 * math.pi * s_i) / SEGS
            # Keep strict crisp hexagonal contour on shroud
            r_eff = R_OUTER * t_r * hex_radius_scale(ang)
            z_p = (R_OUTER * hex_radius_scale(ang)) ** 2 / (4.0 * FOCAL_LEN)
            ring.append(dish_m @ Vector((r_eff * math.cos(ang), r_eff * math.sin(ang), z_p + zo)))
        shroud_rings.append(ring)
        shroud_mats.append(m)
    # Close shroud ring loop around the perimeter
    shroud_rings.append(shroud_rings[0])
    add_lofted_solid(
        bm,
        shroud_rings,
        MAT_DARK_STEEL,
        cap_bottom=False,
        cap_top=False,
        smooth_sides=False,
        ring_mats=shroud_mats,
    )

    # 5C. 6 Reinforced Hex Corner Bumper Pods + Glowing Crimson Alignment Beacons!
    for ci in range(6):
        ang = (math.pi / 3.0) * ci
        p_corner = dish_point(1.01, ang, 0.10)
        cm = dish_m @ Matrix.Translation(p_corner) @ Matrix.Rotation(ang, 4, "Z")
        # Armored corner bumper housing
        add_beveled_block(bm, MAT_DARK_STEEL, cm, sx=1.55, sy=2.05, sz=1.55, chamfer=0.18)
        # Forward-facing glowing crimson alignment optic pod
        add_beveled_block(bm, MAT_EMISSIVE_CRIMSON, cm @ Matrix.Translation((0.28, 0.0, 0.72)), sx=0.58, sy=0.72, sz=0.28, chamfer=0.05)
        # Side white calibration strip
        add_beveled_block(bm, MAT_EMISSIVE_WHITE, cm @ Matrix.Translation((0.76, 0.0, 0.05)), sx=0.18, sy=1.15, sz=0.24, chamfer=0.03)

    # 5D. 12 Raised Beveled Radial Armor Ribs & 3 Concentric Stiffening Rings on Dish Face
    for rib_i in range(12):
        ang = (math.pi / 6.0) * rib_i
        is_major = (rib_i % 2 == 0)  # Major ribs run into the 6 hex vertices!
        rib_w = 0.42 if is_major else 0.24
        rib_h = 0.34 if is_major else 0.20
        for ri in range(len(t_vals) - 1):
            p0 = dish_m @ dish_point(t_vals[ri], ang, rib_h * 0.45)
            p1 = dish_m @ dish_point(t_vals[ri + 1], ang, rib_h * 0.45)
            m_seg, l_seg = make_basis_from_segment(p0, p1)
            add_beveled_block(bm, MAT_DARK_STEEL, m_seg, sx=rib_w, sy=rib_h, sz=l_seg + 0.14, chamfer=0.04)

    # 3 concentric hexagonal-blended stiffening ribs across the reflector face
    for t_ring, r_thk in ((0.42, 0.24), (0.70, 0.28), (0.85, 0.22)):
        for s_i in range(SEGS):
            a0 = (2.0 * math.pi * s_i) / SEGS
            a1 = (2.0 * math.pi * ((s_i + 1) % SEGS)) / SEGS
            p0 = dish_m @ dish_point(t_ring, a0, 0.14)
            p1 = dish_m @ dish_point(t_ring, a1, 0.14)
            add_beam(bm, MAT_TRUSS_DARK, p0, p1, radius=r_thk * 0.55, segments=6, smooth=False)

    # 5E. Wind-Drifted Snow Accumulation on the Lower Hexagonal Rim Ledge!
    # In dish local coordinates with -62 deg X rotation, local +Y (+90 deg) points DOWNWARD!
    snow_angles = [math.radians(a) for a in range(40, 141, 5)]
    snow_rings_dish = []
    for k_prof, (dr_off, dz_off) in enumerate([(-0.45, 0.05), (-0.15, 0.62), (0.28, 0.72), (0.48, 0.38), (0.15, -0.05)]):
        sr = []
        for idx_a, ang in enumerate(snow_angles):
            fade = math.sin((idx_a / float(len(snow_angles) - 1)) * math.pi) ** 0.65
            r_base = R_OUTER * 0.99 * hex_radius_scale(ang) + dr_off * fade
            z_p = (R_OUTER * hex_radius_scale(ang)) ** 2 / (4.0 * FOCAL_LEN) + 0.48 + dz_off * fade
            sr.append(dish_m @ Vector((r_base * math.cos(ang), r_base * math.sin(ang), z_p)))
        snow_rings_dish.append(sr)
    # Build smooth snow ribbon along lower rim
    sn_v = [[bm.verts.new(p) for p in r] for r in snow_rings_dish]
    m_sr = len(sn_v)
    n_sa = len(snow_angles)
    for k in range(m_sr):
        r0 = sn_v[k]
        r1 = sn_v[(k + 1) % m_sr]
        for i in range(n_sa - 1):
            try:
                f = bm.faces.new((r0[i], r0[i + 1], r1[i + 1], r1[i]))
                f.material_index = MAT_SNOW_DRIFT
                f.smooth = True
            except ValueError:
                pass

    # 5F. Heavy 32-Segment Central Elevation Hub & Intricate 3D Spaceframe Back-Truss
    hub_back_z = -3.65  # Aligns directly onto trunnion_pos!
    add_beveled_cylinder(
        bm,
        MAT_DARK_STEEL,
        dish_m @ Matrix.Translation((0.0, 0.0, -1.95)),
        3.25,
        3.65,
        3.55,
        segments=32,
        bevel=0.14,
        smooth=True,
    )
    # Rear heavy azimuth-style bolted flange ring (16 bolt bosses around central hub)
    add_beveled_cylinder(
        bm,
        MAT_TRUSS_DARK,
        dish_m @ Matrix.Translation((0.0, 0.0, hub_back_z + 0.15)),
        2.75,
        3.15,
        0.85,
        segments=32,
        bevel=0.08,
        smooth=True,
    )
    for bi in range(16):
        a = (2.0 * math.pi * bi) / 16.0
        bm_b = dish_m @ Matrix.Translation((2.92 * math.cos(a), 2.92 * math.sin(a), -2.55))
        add_beveled_cylinder(bm, MAT_RADAR_HEX, bm_b, 0.22, 0.22, 1.35, segments=12, bevel=0.03, smooth=True)

    # Twin heavy yoke cheek brackets clamping dish hub firmly onto the horizontal trunnion axle!
    for sx_s in (-1.0, 1.0):
        add_beveled_block(
            bm,
            MAT_DARK_STEEL,
            dish_m @ Matrix.Translation((sx_s * 1.95, 0.0, hub_back_z + 0.45)),
            sx=0.85,
            sy=2.65,
            sz=2.45,
            chamfer=0.12,
        )

    # 12 Radial 3D Spaceframe Back-Truss Girders + 3 Concentric Rear Ring Beams + K-Braces!
    truss_rings_t = [0.42, 0.68, 0.92]
    truss_back_depths = [-3.15, -2.55, -1.35]  # Deepest near hub, tapering crisply to hex rim!

    rear_nodes = []  # [ring_idx][12]
    front_nodes = [] # [ring_idx][12]
    for r_idx, (t_r, d_z) in enumerate(zip(truss_rings_t, truss_back_depths)):
        r_pts = []
        f_pts = []
        for s_i in range(12):
            ang = (math.pi / 6.0) * s_i
            pf = dish_m @ dish_point(t_r, ang, -0.35)
            pr = dish_m @ dish_point(t_r, ang, d_z)
            f_pts.append(pf)
            r_pts.append(pr)
        front_nodes.append(f_pts)
        rear_nodes.append(r_pts)

    # Connect hub -> ring 0 -> ring 1 -> ring 2 with radial chords, verticals & diagonal K-braces
    for s_i in range(12):
        ang = (math.pi / 6.0) * s_i
        hub_f = dish_m @ Vector((3.1 * math.cos(ang), 3.1 * math.sin(ang), -0.45))
        hub_r = dish_m @ Vector((2.8 * math.cos(ang), 2.8 * math.sin(ang), -3.25))
        # Hub to ring 0
        add_beam(bm, MAT_TRUSS_DARK, hub_r, rear_nodes[0][s_i], radius=0.26, segments=8)
        add_beam(bm, MAT_TRUSS_DARK, hub_f, rear_nodes[0][s_i], radius=0.18, segments=8)
        add_beam(bm, MAT_TRUSS_DARK, hub_r, front_nodes[0][s_i], radius=0.18, segments=8)

        # Ring 0 -> Ring 1 -> Ring 2
        for r_idx in range(2):
            add_beam(bm, MAT_TRUSS_DARK, rear_nodes[r_idx][s_i], rear_nodes[r_idx + 1][s_i], radius=0.22 - r_idx * 0.04, segments=8)
            add_beam(bm, MAT_TRUSS_DARK, front_nodes[r_idx][s_i], rear_nodes[r_idx][s_i], radius=0.17, segments=8)
            add_beam(bm, MAT_TRUSS_DARK, rear_nodes[r_idx][s_i], front_nodes[r_idx + 1][s_i], radius=0.15, segments=8)
            add_beam(bm, MAT_TRUSS_DARK, front_nodes[r_idx][s_i], rear_nodes[r_idx + 1][s_i], radius=0.14, segments=8)

        # Outer vertical strut at ring 2
        add_beam(bm, MAT_TRUSS_DARK, front_nodes[2][s_i], rear_nodes[2][s_i], radius=0.16, segments=8)

    # Concentric rear ring beams + tangential cross-bracing
    for r_idx in range(3):
        rad_b = 0.24 - r_idx * 0.04
        for s_i in range(12):
            ni = (s_i + 1) % 12
            add_beam(bm, MAT_TRUSS_DARK, rear_nodes[r_idx][s_i], rear_nodes[r_idx][ni], radius=rad_b, segments=8)
            if r_idx < 2:
                # Diagonal torsional brace between concentric rings
                add_beam(bm, MAT_TRUSS_DARK, rear_nodes[r_idx][s_i], rear_nodes[r_idx + 1][ni], radius=0.12, segments=6)

    # Dual Heavy Hydraulic Elevation Pitch-Actuator Rams connecting Tower to Dish Lower Back-Truss!
    for sx_s in (-1.0, 1.0):
        # Anchor on lower tower gimbal bracket (Z = 54.5m)
        p_tower = Vector((sx_s * 3.15, spine_y(54.5) + 4.35, 54.5))
        # Anchor on lower back-truss ring (+Y local points downward: angles 115 deg & 65 deg!)
        ang_anchor = math.radians(115.0 if sx_s < 0 else 65.0)
        p_dish = dish_m @ dish_point(0.62, ang_anchor, -2.45)
        p_mid = p_tower.lerp(p_dish, 0.54)
        # Outer dark-steel hydraulic cylinder barrel
        add_beam(bm, MAT_DARK_STEEL, p_tower, p_mid, radius=0.46, segments=24, smooth=True, bevel=0.05)
        # Inner polished titanium-grey chrome piston rod
        add_beam(bm, MAT_RADAR_HEX, p_mid, p_dish, radius=0.28, segments=24, smooth=True, bevel=0.03)
        # Clevis pivot brackets at both ends
        add_beveled_block(bm, MAT_DARK_STEEL, Matrix.Translation(p_tower), sx=1.15, sy=1.15, sz=1.15, chamfer=0.12)
        add_beveled_block(bm, MAT_DARK_STEEL, Matrix.Translation(p_dish), sx=1.05, sy=1.05, sz=1.05, chamfer=0.10)

    # 5G. Central 32-Segment Waveguide Emitter Hub & Glowing Crimson Targeting Core
    add_beveled_cylinder(bm, MAT_DARK_STEEL, dish_m @ Matrix.Translation((0, 0, 0.55)), 2.55, 2.25, 1.15, segments=32, bevel=0.10, smooth=True)
    add_beveled_cylinder(bm, MAT_RADAR_HEX, dish_m @ Matrix.Translation((0, 0, 1.32)), 1.95, 1.55, 0.65, segments=32, bevel=0.08, smooth=True)
    add_beveled_cylinder(bm, MAT_TRUSS_DARK, dish_m @ Matrix.Translation((0, 0, 1.78)), 1.35, 1.05, 0.42, segments=32, bevel=0.05, smooth=True)
    # Recessed glowing crimson targeting lock core!
    add_beveled_cylinder(bm, MAT_EMISSIVE_CRIMSON, dish_m @ Matrix.Translation((0, 0, 1.98)), 0.82, 0.68, 0.26, segments=32, bevel=0.04, smooth=True)
    # 6 radial waveguide flanges around central hub
    for wi in range(6):
        a = (math.pi / 3.0) * wi + math.pi / 6.0
        wm = dish_m @ Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((2.35, 0.0, 0.55))
        add_beveled_block(bm, MAT_DARK_STEEL, wm, sx=1.1, sy=0.45, sz=0.72, chamfer=0.06)

    # 5H. Heavy 3-Leg Swept Truss Tripod Feed Struts & Multi-Tier Focal Feed Horn Assembly!
    FEED_Z = 11.15  # Focal point out in front of the 28m parabolic bowl
    tripod_angles = [math.radians(90.0), math.radians(210.0), math.radians(330.0)]

    for t_ang in tripod_angles:
        # Each tripod leg is a dual-chord beveled truss girder with cross-lacing + waveguide coax!
        ca, sa = math.cos(t_ang), math.sin(t_ang)
        tx, ty = -sa, ca  # Tangential unit vector

        base_center = dish_point(0.70, t_ang, 0.15)
        tip_center = Vector((1.22 * ca, 1.22 * sa, FEED_Z - 0.35))

        # Flanged armored foot pad bolted onto the dish rib
        foot_m = dish_m @ Matrix.Translation(base_center) @ Matrix.Rotation(t_ang, 4, "Z")
        add_beveled_block(bm, MAT_DARK_STEEL, foot_m, sx=1.45, sy=1.35, sz=0.65, chamfer=0.08)

        # Twin splayed chord tubes + outer spine tube forming a rigid triangular space-truss leg
        p0_l = dish_m @ (base_center + Vector((tx * 0.45, ty * 0.45, 0.0)))
        p0_r = dish_m @ (base_center - Vector((tx * 0.45, ty * 0.45, 0.0)))
        p0_o = dish_m @ (base_center + Vector((ca * 0.52, sa * 0.52, -0.10)))

        p1_l = dish_m @ (tip_center + Vector((tx * 0.22, ty * 0.22, 0.0)))
        p1_r = dish_m @ (tip_center - Vector((tx * 0.22, ty * 0.22, 0.0)))
        p1_o = dish_m @ (tip_center + Vector((ca * 0.28, sa * 0.28, 0.25)))

        add_beam(bm, MAT_DARK_STEEL, p0_l, p1_l, radius=0.19, segments=12, smooth=True)
        add_beam(bm, MAT_DARK_STEEL, p0_r, p1_r, radius=0.19, segments=12, smooth=True)
        add_beam(bm, MAT_RADAR_HEX, p0_o, p1_o, radius=0.16, segments=12, smooth=True)

        # Cross-lacing struts along the tripod leg (6 bays)
        for bi in range(6):
            u0 = (bi + 0.12) / 6.2
            u1 = (bi + 1.05) / 6.2
            l0, l1 = p0_l.lerp(p1_l, u0), p0_l.lerp(p1_l, u1)
            r0, r1 = p0_r.lerp(p1_r, u0), p0_r.lerp(p1_r, u1)
            o0, o1 = p0_o.lerp(p1_o, u0), p0_o.lerp(p1_o, u1)
            add_beam(bm, MAT_TRUSS_DARK, l0, r0, radius=0.09, segments=6)
            add_beam(bm, MAT_TRUSS_DARK, l0, o0, radius=0.09, segments=6)
            add_beam(bm, MAT_TRUSS_DARK, r0, o0, radius=0.09, segments=6)
            add_beam(bm, MAT_TRUSS_DARK, l0, o1, radius=0.075, segments=6)
            add_beam(bm, MAT_TRUSS_DARK, r0, o1, radius=0.075, segments=6)

    # Multi-Tier 32-Segment First Order Focal Feed Horn Receiver Pod!
    feed_m = dish_m @ Matrix.Translation((0.0, 0.0, FEED_Z))
    # Rear corrugated reflector horn bell facing back into the dish (-Z local)
    add_beveled_cylinder(bm, MAT_RADAR_HEX, feed_m @ Matrix.Translation((0, 0, -1.35)), 1.52, 0.92, 1.05, segments=32, bevel=0.06, smooth=True)
    add_beveled_cylinder(bm, MAT_TRUSS_DARK, feed_m @ Matrix.Translation((0, 0, -1.92)), 1.25, 1.48, 0.35, segments=32, bevel=0.04, smooth=True)
    # Glowing crimson sub-reflector emitter aperture inside horn bell
    add_beveled_cylinder(bm, MAT_EMISSIVE_CRIMSON, feed_m @ Matrix.Translation((0, 0, -2.02)), 0.85, 0.85, 0.18, segments=32, bevel=0.03, smooth=True)

    # Central heavy armored receiver drum housing
    add_beveled_cylinder(bm, MAT_DARK_STEEL, feed_m @ Matrix.Translation((0, 0, 0.05)), 1.42, 1.32, 1.95, segments=32, bevel=0.10, smooth=True)
    # Glowing white telemetry calibration band around drum
    add_beveled_cylinder(bm, MAT_EMISSIVE_WHITE, feed_m @ Matrix.Translation((0, 0, 0.58)), 1.38, 1.38, 0.26, segments=32, bevel=0.02, smooth=True)
    # Forward tapered armored nosecone + twin targeting probe tips (+Z local)
    add_beveled_cylinder(bm, MAT_DARK_STEEL, feed_m @ Matrix.Translation((0, 0, 1.62)), 1.18, 0.45, 1.35, segments=32, bevel=0.08, smooth=True)
    add_beveled_cylinder(bm, MAT_RADAR_HEX, feed_m @ Matrix.Translation((0, 0, 2.75)), 0.32, 0.09, 1.25, segments=24, bevel=0.02, smooth=True)
    # Crimson nose targeting laser beacon tip
    add_clean_dome(bm, MAT_EMISSIVE_CRIMSON, feed_m @ Matrix.Translation((0, 0, 3.32)), 0.14, 0.24, segments=24, rings_n=6, smooth=True)

    # 6 Radial Armored Heat-Sink Vanes around the focal feed horn housing
    for vi in range(6):
        a = (math.pi / 3.0) * vi
        vm = feed_m @ Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((1.62, 0.0, 0.05))
        add_beveled_block(bm, MAT_DARK_STEEL, vm, sx=0.72, sy=0.22, sz=2.15, chamfer=0.04)


# =============================================================================
# 12. ZONE 6: MICROWAVE RELAY DRUMS & ELECTRONIC WARFARE SENSOR WINGS
# =============================================================================

def build_microwave_relay_drum(bm, mount_origin, boom_end, aim_yaw_deg, aim_pitch_deg, drum_r=2.5, drum_len=2.1):
    """
    High-detail 32-segment cylindrical First Order microwave relay drum with:
    - Cantilevered armored mounting boom + diagonal brace strut back to tower chord
    - Heavy 32-segment dark-steel drum shroud with flanged rear & front bevel rims
    - Smooth 32-segment domed composite radome front cover
    - Rear tuning housing, dual flanged waveguide feed elbows & crimson status LED!
    """
    mount_origin = Vector(mount_origin)
    boom_end = Vector(boom_end)

    # Horizontal main cantilever boom + underside diagonal brace
    add_beam(bm, MAT_DARK_STEEL, mount_origin, boom_end, radius=0.38, segments=12, smooth=False, bevel=0.04)
    brace_root = mount_origin + Vector((0.0, 0.0, -3.2))
    add_beam(bm, MAT_TRUSS_DARK, brace_root, mount_origin.lerp(boom_end, 0.78), radius=0.22, segments=8)
    # Mounting flange collar on boom end
    add_beveled_block(bm, MAT_DARK_STEEL, Matrix.Translation(boom_end), sx=1.15, sy=1.15, sz=1.15, chamfer=0.10)

    # Drum local frame: local +Z points along microwave beam boresight
    drum_m = (
        Matrix.Translation(boom_end)
        @ Matrix.Rotation(math.radians(aim_yaw_deg), 4, "Z")
        @ Matrix.Rotation(math.radians(-(90.0 - aim_pitch_deg)), 4, "X")
        @ Matrix.Translation((0.0, 0.0, 0.45))
    )

    # Main 32-segment cylindrical armored microwave drum shell
    add_beveled_cylinder(bm, MAT_DARK_STEEL, drum_m, drum_r, drum_r, drum_len, segments=32, bevel=0.10, smooth=True)
    # Front heavy protruding shroud rim collar
    add_beveled_cylinder(
        bm,
        MAT_RADAR_HEX,
        drum_m @ Matrix.Translation((0, 0, drum_len * 0.44)),
        drum_r + 0.16,
        drum_r + 0.20,
        0.46,
        segments=32,
        bevel=0.06,
        smooth=True,
    )
    # Rear stiffening collar & bolt flange
    add_beveled_cylinder(
        bm,
        MAT_TRUSS_DARK,
        drum_m @ Matrix.Translation((0, 0, -drum_len * 0.46)),
        drum_r + 0.12,
        drum_r + 0.12,
        0.38,
        segments=32,
        bevel=0.05,
        smooth=True,
    )
    # Domed protective radome cover (32 segments x 8 rings)
    add_clean_dome(
        bm,
        MAT_RADOME_LIGHT,
        drum_m @ Matrix.Translation((0, 0, drum_len * 0.46)),
        radius=drum_r * 0.92,
        height=drum_r * 0.34,
        segments=32,
        rings_n=8,
        smooth=True,
        cap_bottom=False,
    )
    # Subtle snow cap on top side of drum shroud
    snow_pos = boom_end + Vector((0.0, 0.0, drum_r * 0.95))
    add_beveled_block(bm, MAT_SNOW_DRIFT, Matrix.Translation(snow_pos), sx=drum_r * 1.15, sy=drum_len * 0.82, sz=0.32, chamfer=0.12, smooth=True)

    # Rear electronics & dual waveguide feed elbows
    add_beveled_block(bm, MAT_DARK_STEEL, drum_m @ Matrix.Translation((0, 0, -drum_len * 0.68)), sx=drum_r * 0.72, sy=drum_r * 0.72, sz=0.95, chamfer=0.10)
    add_beveled_cylinder(bm, MAT_EMISSIVE_AMBER, drum_m @ Matrix.Translation((drum_r * 0.35, 0.0, -drum_len * 0.98)), 0.16, 0.16, 0.14, segments=16, smooth=True)
    # Dual armored waveguide cables arcing from rear of drum back to boom root
    for wg_s in (-1.0, 1.0):
        p_wg0 = drum_m @ Vector((wg_s * drum_r * 0.28, 0.0, -drum_len * 0.85))
        p_wg1 = boom_end.lerp(mount_origin, 0.55) + Vector((0.0, wg_s * 0.35, -0.55))
        add_beam(bm, MAT_RADAR_HEX, p_wg0, p_wg1, radius=0.12, segments=12, smooth=True)


def build_zone6_relays_and_sensor_wings(bm):
    # 6A. Lower Pair of Large Microwave Relay Drums (Z = +44.5m, X = +/-8.6m)
    z_low = 44.5
    cy_low = spine_y(z_low)
    build_microwave_relay_drum(
        bm,
        mount_origin=(-3.2, cy_low + 0.8, z_low),
        boom_end=(-8.6, cy_low + 2.2, z_low),
        aim_yaw_deg=38.0,
        aim_pitch_deg=8.0,
        drum_r=2.55,
        drum_len=2.15,
    )
    build_microwave_relay_drum(
        bm,
        mount_origin=(3.2, cy_low + 0.8, z_low),
        boom_end=(8.6, cy_low + 2.2, z_low),
        aim_yaw_deg=-38.0,
        aim_pitch_deg=8.0,
        drum_r=2.55,
        drum_len=2.15,
    )

    # 6B. Upper Pair of High-Altitude Orbital Telemetry Relay Drums (Z = +94.8m, X = +/-5.6m)
    z_hi = 94.8
    cy_hi = spine_y(z_hi)
    build_microwave_relay_drum(
        bm,
        mount_origin=(-1.5, cy_hi + 0.3, z_hi),
        boom_end=(-5.6, cy_hi + 1.4, z_hi),
        aim_yaw_deg=48.0,
        aim_pitch_deg=22.0,
        drum_r=1.80,
        drum_len=1.65,
    )
    build_microwave_relay_drum(
        bm,
        mount_origin=(1.5, cy_hi + 0.3, z_hi),
        boom_end=(5.6, cy_hi + 1.4, z_hi),
        aim_yaw_deg=-48.0,
        aim_pitch_deg=22.0,
        drum_r=1.80,
        drum_len=1.65,
    )

    # 6C. 2 Swept Lateral First Order Electronic Warfare / Comms Sensor Wings (Z = 78m..93m)
    # Extending dramatically outward to X = +/-11.2m with dipole prongs & wingtip red beacons!
    cy_w = spine_y(84.0)
    for sx_s in (-1.0, 1.0):
        wing_poly = [
            (1.65 * sx_s, 78.2),
            (11.0 * sx_s, 86.2),
            (11.0 * sx_s, 90.5),
            (8.20 * sx_s, 92.2),
            (1.65 * sx_s, 88.4),
        ]
        add_extruded_polygon_beveled(
            bm,
            MAT_DARK_STEEL,
            wing_poly,
            half_width_y=0.48,
            matrix=Matrix.Translation((0.0, cy_w - 0.65, 0.0)),
            bevel=0.10,
        )
        # Raised horizontal mid-grey structural stiffener spar across each wing
        p_sp0 = Vector((1.8 * sx_s, cy_w - 0.65, 83.5))
        p_sp1 = Vector((10.6 * sx_s, cy_w - 0.65, 88.2))
        m_sp, l_sp = make_basis_from_segment(p_sp0, p_sp1)
        add_beveled_block(bm, MAT_RADAR_HEX, m_sp, sx=0.75, sy=1.18, sz=l_sp, chamfer=0.08)

        # Row of 5 vertical phased-array dipole prongs along the upper wing spine
        for dp_i in range(5):
            t_d = (dp_i + 0.5) / 5.0
            px = (2.6 + t_d * 7.2) * sx_s
            pz_base = 88.6 + t_d * 3.1
            add_beam(
                bm,
                MAT_TRUSS_DARK,
                Vector((px, cy_w - 0.65, pz_base - 0.3)),
                Vector((px, cy_w - 0.65, pz_base + 3.6 - t_d * 0.8)),
                radius=0.075,
                segments=12,
                smooth=True,
            )
            # Small dipole crossbars
            for cz_off in (1.2, 2.2):
                add_beam(
                    bm,
                    MAT_RADAR_HEX,
                    Vector((px, cy_w - 0.65 - 0.55, pz_base + cz_off)),
                    Vector((px, cy_w - 0.65 + 0.55, pz_base + cz_off)),
                    radius=0.04,
                    segments=8,
                )

        # 3 vertical structural sensor ribs dividing each EW wing into armored bays
        for rib_x, rib_zb, rib_zt in [(3.8, 80.2, 89.2), (6.4, 82.4, 90.6), (9.0, 84.6, 91.2)]:
            add_beveled_block(
                bm,
                MAT_TRUSS_DARK,
                Matrix.Translation((rib_x * sx_s, cy_w - 0.65, (rib_zb + rib_zt) * 0.5)),
                sx=0.38,
                sy=1.18,
                sz=(rib_zt - rib_zb),
                chamfer=0.05,
            )

        # Beveled upper & lower wing edge armor rails + snow crust along upper sloped edge
        for p_e0, p_e1, mat_e, sy_e in [
            (Vector((1.7 * sx_s, cy_w - 0.65, 88.4)), Vector((8.2 * sx_s, cy_w - 0.65, 92.2)), MAT_DARK_STEEL, 1.12),
            (Vector((1.7 * sx_s, cy_w - 0.65, 78.2)), Vector((11.0 * sx_s, cy_w - 0.65, 86.2)), MAT_TRUSS_DARK, 1.12),
            (Vector((2.2 * sx_s, cy_w - 0.65, 88.95)), Vector((8.0 * sx_s, cy_w - 0.65, 92.42)), MAT_SNOW_DRIFT, 0.88),
        ]:
            me_s, le_s = make_basis_from_segment(p_e0, p_e1)
            add_beveled_block(bm, mat_e, me_s, sx=0.32, sy=sy_e, sz=le_s, chamfer=0.08, smooth=(mat_e == MAT_SNOW_DRIFT))

        # 3 segmented recessed horizontal telemetry slit ports with armored eyebrows (front & rear)
        for sy_s in (-1.0, 1.0):
            for port_i, (px_p, pz_p, m_p) in enumerate([
                (5.1, 85.4, MAT_EMISSIVE_WHITE),
                (7.7, 87.2, MAT_EMISSIVE_CRIMSON),
                (9.9, 88.4, MAT_EMISSIVE_WHITE),
            ]):
                pm_w = Matrix.Translation((px_p * sx_s, cy_w - 0.65 + sy_s * 0.50, pz_p))
                add_beveled_block(bm, m_p, pm_w, sx=1.45, sy=0.12, sz=0.22, chamfer=0.02)
                add_beveled_block(bm, MAT_DARK_STEEL, pm_w @ Matrix.Translation((0.0, sy_s * 0.14, 0.19)), sx=1.65, sy=0.34, sz=0.14, chamfer=0.03)

        # Wingtip Caged Glowing Crimson Aviation Warning Beacon!
        tip_pos = Vector((11.05 * sx_s, cy_w - 0.65, 90.85))
        build_caged_crimson_beacon(bm, tip_pos, scale=0.68)


# =============================================================================
# 13. ZONE 7: UPPER CROWN, NEEDLE MAST & CAGED CRIMSON AVIATION BEACONS (Z=98..118m)
# =============================================================================

def build_caged_crimson_beacon(bm, base_pos, scale=1.0):
    """
    High-detail First Order aviation warning beacon:
    - Flanged 24-segment dark-steel mounting base collar
    - 24-segment glowing crimson Fresnel glass dome
    - 6 protective dark-steel meridian cage ribs + top finial ring!
    """
    base_pos = Vector(base_pos)
    r_base = 0.52 * scale
    h_base = 0.36 * scale
    r_dome = 0.40 * scale
    h_dome = 0.68 * scale

    # Flanged armored base collar
    add_beveled_cylinder(
        bm,
        MAT_DARK_STEEL,
        Matrix.Translation(base_pos + Vector((0, 0, h_base * 0.5))),
        r_base,
        r_base * 0.88,
        h_base,
        segments=24,
        bevel=0.04 * scale,
        smooth=True,
    )
    # Glowing crimson Fresnel dome
    dome_z0 = base_pos.z + h_base * 0.85
    add_clean_dome(
        bm,
        MAT_EMISSIVE_CRIMSON,
        Matrix.Translation((base_pos.x, base_pos.y, dome_z0)),
        radius=r_dome,
        height=h_dome,
        segments=24,
        rings_n=8,
        smooth=True,
        cap_bottom=True,
    )
    # Protective meridian cage ribs (6 vertical curved guards + mid hoop + apex ring)
    mid_r = r_dome * 1.14
    for ri in range(6):
        a = (math.pi / 3.0) * ri
        p0 = Vector((base_pos.x + mid_r * math.cos(a), base_pos.y + mid_r * math.sin(a), dome_z0))
        p1 = Vector((base_pos.x + mid_r * 0.92 * math.cos(a), base_pos.y + mid_r * 0.92 * math.sin(a), dome_z0 + h_dome * 0.58))
        p2 = Vector((base_pos.x + mid_r * 0.28 * math.cos(a), base_pos.y + mid_r * 0.28 * math.sin(a), dome_z0 + h_dome * 1.06))
        add_beam(bm, MAT_TRUSS_DARK, p0, p1, radius=0.036 * scale, segments=6)
        add_beam(bm, MAT_TRUSS_DARK, p1, p2, radius=0.032 * scale, segments=6)

    # Mid protective horizontal ring
    for ri in range(12):
        a0 = (2.0 * math.pi * ri) / 12.0
        a1 = (2.0 * math.pi * ((ri + 1) % 12)) / 12.0
        pz = dome_z0 + h_dome * 0.55
        p0 = Vector((base_pos.x + mid_r * 0.94 * math.cos(a0), base_pos.y + mid_r * 0.94 * math.sin(a0), pz))
        p1 = Vector((base_pos.x + mid_r * 0.94 * math.cos(a1), base_pos.y + mid_r * 0.94 * math.sin(a1), pz))
        add_beam(bm, MAT_TRUSS_DARK, p0, p1, radius=0.028 * scale, segments=6)

    # Top finial cap ring
    add_beveled_cylinder(
        bm,
        MAT_DARK_STEEL,
        Matrix.Translation((base_pos.x, base_pos.y, dome_z0 + h_dome * 1.07)),
        0.16 * scale,
        0.10 * scale,
        0.12 * scale,
        segments=16,
        bevel=0.02 * scale,
        smooth=True,
    )


def build_zone7_crown_and_beacons(bm):
    z_crown = 102.0
    cy_top = spine_y(z_crown)

    # 7A. Octagonal Armored Telemetry Crown Head (Z = 100.0m to Z = 105.6m)
    crown_specs = [
        (100.0, 2.35, 0.30, MAT_DARK_STEEL),
        (101.4, 2.95, 0.30, MAT_DARK_STEEL),  # Flared octagonal sensor brow
        (102.0, 2.75, 0.30, MAT_TRUSS_DARK),
        (102.2, 2.45, 0.30, MAT_EMISSIVE_CRIMSON),  # Recessed crimson telemetry slit ring!
        (102.75, 2.45, 0.30, MAT_DARK_STEEL),
        (103.1, 2.95, 0.30, MAT_DARK_STEEL),
        (104.6, 2.25, 0.30, MAT_DARK_STEEL),
        (105.6, 1.45, 0.30, MAT_RADAR_HEX),
    ]
    c_rings = []
    c_mats = []
    for z, hw, cr, m in crown_specs:
        pts = make_oct_profile(hw, hw, cr)
        c_rings.append([Vector((p.x, p.y + cy_top, z)) for p in pts])
        c_mats.append(m)
    add_lofted_solid(bm, c_rings, MAT_DARK_STEEL, cap_bottom=True, cap_top=True, ring_mats=c_mats[:-1])

    # 4 Swept Armored Lightning Arrestor Blades radiating from the Telemetry Crown
    for k in range(4):
        ang = k * (math.pi * 0.5)
        rot_z = Matrix.Translation((0.0, cy_top, 0.0)) @ Matrix.Rotation(ang, 4, "Z")
        blade_poly = [
            (2.1, 100.8),
            (4.8, 102.2),
            (4.3, 104.8),
            (2.0, 104.4),
        ]
        add_extruded_polygon_beveled(bm, MAT_DARK_STEEL, blade_poly, half_width_y=0.22, matrix=rot_z, bevel=0.05)
        # Front/back crown cardinal crimson aviation beacons (North & South arms)
        if k in (1, 3):
            b_pos = rot_z @ Vector((4.45, 0.0, 104.85))
            build_caged_crimson_beacon(bm, b_pos, scale=0.62)

    # 32-segment Circular Catwalk Maintenance Halo around the Crown at Z = 101.6m
    halo_r = 3.65
    for si in range(32):
        a0 = (2.0 * math.pi * si) / 32.0
        a1 = (2.0 * math.pi * ((si + 1) % 32)) / 32.0
        p0 = Vector((halo_r * math.cos(a0), cy_top + halo_r * math.sin(a0), 101.6))
        p1 = Vector((halo_r * math.cos(a1), cy_top + halo_r * math.sin(a1), 101.6))
        add_beam(bm, MAT_TRUSS_DARK, p0, p1, radius=0.095, segments=8)
        if si % 4 == 0:
            p_in = Vector((2.5 * math.cos(a0), cy_top + 2.5 * math.sin(a0), 101.2))
            add_beam(bm, MAT_TRUSS_DARK, p_in, p0, radius=0.08, segments=6)

    # 7B. Multi-Stage Tapered 24-Segment Upper Comms Needle Spire (Z = 105.4m to Z = 117.15m)
    # Topped cleanly by the Primary Caged Glowing Crimson Aviation Warning Beacon reaching Z = +118.0m!
    mast_stages = [
        (105.4, 109.2, 1.05, 0.72, MAT_DARK_STEEL),
        (109.2, 113.0, 0.68, 0.44, MAT_RADAR_HEX),
        (113.0, 116.85, 0.40, 0.24, MAT_DARK_STEEL),
    ]
    for zb, zt, rb, rt, m_s in mast_stages:
        add_beveled_cylinder(
            bm,
            m_s,
            Matrix.Translation((0.0, cy_top, (zb + zt) * 0.5)),
            rb,
            rt,
            zt - zb,
            segments=24,
            bevel=0.05,
            smooth=True,
        )
        # Flanged step collar between mast sections
        add_beveled_cylinder(
            bm,
            MAT_TRUSS_DARK,
            Matrix.Translation((0.0, cy_top, zt)),
            rt + 0.20,
            rt + 0.16,
            0.28,
            segments=24,
            bevel=0.04,
            smooth=True,
        )

    # 4 Parallel Slender Phased-Array Vertical Whip Rods surrounding the Needle Mast
    for k in range(4):
        ang = k * (math.pi * 0.5) + math.pi * 0.25
        r_whip = 1.65
        wx = r_whip * math.cos(ang)
        wy = cy_top + r_whip * math.sin(ang)
        z_top_w = 115.6 if (k % 2 == 0) else 114.2
        add_beveled_cylinder(
            bm,
            MAT_RADAR_HEX,
            Matrix.Translation((wx, wy, (104.2 + z_top_w) * 0.5)),
            0.11,
            0.04,
            z_top_w - 104.2,
            segments=16,
            bevel=0.01,
            smooth=True,
        )
        # Horizontal standoff brackets anchoring whips to central mast
        for zb_w in (106.8, 110.2, 113.4):
            add_beam(bm, MAT_TRUSS_DARK, Vector((0.0, cy_top, zb_w)), Vector((wx, wy, zb_w)), radius=0.06, segments=6)

    # 3 Tiers of Concentric Cross-Dipole High-Frequency Antenna Arrays (Z = 108.4, 111.6, 114.6)
    for z_dip, span_r, n_arms in [(108.4, 3.8, 8), (111.6, 2.9, 8), (114.6, 1.95, 4)]:
        for ai in range(n_arms):
            a = (2.0 * math.pi * ai) / n_arms
            p_in = Vector((0.0, cy_top, z_dip))
            p_out = Vector((span_r * math.cos(a), cy_top + span_r * math.sin(a), z_dip + 0.25))
            add_beam(bm, MAT_RADAR_HEX, p_in, p_out, radius=0.055, segments=8, smooth=True)
            # Vertical dipole element at tip of each arm
            add_beam(
                bm,
                MAT_DARK_STEEL,
                p_out + Vector((0, 0, -0.58)),
                p_out + Vector((0, 0, 0.58)),
                radius=0.042,
                segments=8,
                smooth=True,
            )

    # 7C. PRIMARY APEX CAGED GLOWING CRIMSON AVIATION WARNING BEACON!
    # Base at Z = 116.82m, scale = 1.12 -> top finial cap lands right at Z = +118.00m!
    build_caged_crimson_beacon(bm, Vector((0.0, cy_top, 116.82)), scale=1.12)


# =============================================================================
# 14. TANGENT-ALIGNED WORLD-SPACE BOX UV MAPPER & MESH FINALIZATION
# =============================================================================

def assign_clean_uvs(bm):
    """
    Assign distortion-free, right-handed world-scale box-projected UVs based on each
    face's dominant normal and material scale, with face-fitted [0, 1] UVs on emissive
    slit window panes so backlit mullion masks align crisply!
    """
    uv_layer = bm.loops.layers.uv.verify()

    # World-space meters per UV tile by material
    mat_scales = {
        MAT_DARK_STEEL: 7.5,
        MAT_FERROCRETE: 8.0,
        MAT_RADAR_HEX: 5.5,
        MAT_TRUSS_DARK: 5.0,
        MAT_SNOW_DRIFT: 6.0,
        MAT_RADOME_LIGHT: 5.0,
        MAT_EMISSIVE_WHITE: 3.5,
        MAT_EMISSIVE_CRIMSON: 3.5,
        MAT_EMISSIVE_AMBER: 2.0,
    }

    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        scale = mat_scales.get(f.material_index, 6.0)
        inv_s = 1.0 / scale

        # Special face-local [0, 1] mapping for emissive slits so bezel/ribs align cleanly
        if f.material_index in (MAT_EMISSIVE_WHITE, MAT_EMISSIVE_CRIMSON):
            coords = [l.vert.co for l in f.loops]
            if az >= ax and az >= ay:
                us = [c.x for c in coords]
                vs = [c.y for c in coords]
            elif ax >= ay:
                us = [c.y for c in coords]
                vs = [c.z for c in coords]
            else:
                us = [c.x for c in coords]
                vs = [c.z for c in coords]
            u_min, u_max = min(us), max(us)
            v_min, v_max = min(vs), max(vs)
            du = max(u_max - u_min, 1e-4)
            dv = max(v_max - v_min, 1e-4)
            # Repeat horizontally along long slits, fit vertically in [0, 1]
            u_rep = max(1.0, round(du / max(dv * 3.0, 0.5)))
            for loop, uc, vc in zip(f.loops, us, vs):
                loop[uv_layer].uv = (((uc - u_min) / du) * u_rep, (vc - v_min) / dv)
            continue

        # Right-handed box projection aligned to dominant face normal
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u_val = (co.x if n.z >= 0.0 else -co.x) * inv_s
                v_val = co.y * inv_s
            elif ax >= ay:
                u_val = (co.y if n.x >= 0.0 else -co.y) * inv_s
                v_val = co.z * inv_s
            else:
                u_val = (-co.x if n.y >= 0.0 else co.x) * inv_s
                v_val = co.z * inv_s
            loop[uv_layer].uv = (u_val, v_val)


def build_asset_scene():
    clear_scene()
    print("[Agent 13] Generating 1024x1024 procedural PBR texture suite...")
    textures = generate_all_pbr_textures()
    materials = create_material_library(textures)

    # Root parent empty for clean Godot scene hierarchy
    root = bpy.data.objects.new("SK_Comms_Spire_AAA", None)
    bpy.context.scene.collection.objects.link(root)

    # Build logical architectural sub-meshes so material slots, culling, and inspection are super clean
    parts = [
        ("SK_Spire_Zone1_BunkerBase", build_zone1_bunker_base),
        ("SK_Spire_Zone2_CommandCitadel", build_zone2_command_citadel),
        ("SK_Spire_Zone3_CollarButtresses", build_zone3_collar_and_buttresses),
    ]

    created_objs = []
    trunnion_pos = None

    def finalize_part(name, bm):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        assign_clean_uvs(bm)
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        obj.parent = root
        for m in materials:
            obj.data.materials.append(m)
        created_objs.append(obj)
        return obj

    for part_name, builder_fn in parts:
        print(f"[Agent 13] Building {part_name}...")
        bm = bmesh.new()
        builder_fn(bm)
        finalize_part(part_name, bm)

    print("[Agent 13] Building SK_Spire_Zone4_SpineLatticeGimbal...")
    bm4 = bmesh.new()
    trunnion_pos = build_zone4_tower_spine_and_lattice(bm4)
    finalize_part("SK_Spire_Zone4_SpineLatticeGimbal", bm4)

    print("[Agent 13] Building SK_Spire_Zone5_TargetingRadarDish28m...")
    bm5 = bmesh.new()
    build_zone5_colossal_radar_dish(bm5, trunnion_pos)
    finalize_part("SK_Spire_Zone5_TargetingRadarDish28m", bm5)

    print("[Agent 13] Building SK_Spire_Zone6_RelayDrumsSensorWings...")
    bm6 = bmesh.new()
    build_zone6_relays_and_sensor_wings(bm6)
    finalize_part("SK_Spire_Zone6_RelayDrumsSensorWings", bm6)

    print("[Agent 13] Building SK_Spire_Zone7_CrownMastBeacons...")
    bm7 = bmesh.new()
    build_zone7_crown_and_beacons(bm7)
    finalize_part("SK_Spire_Zone7_CrownMastBeacons", bm7)

    # Pack all generated images into blend memory before export
    try:
        bpy.ops.file.pack_all()
    except Exception:
        pass

    return root, created_objs


def compute_scene_mesh_stats():
    total_verts = 0
    total_tris = 0
    min_co = Vector((1e9, 1e9, 1e9))
    max_co = Vector((-1e9, -1e9, -1e9))
    mesh_count = 0

    bpy.context.view_layer.update()
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH":
            continue
        mesh_count += 1
        me = obj.data
        me.calc_loop_triangles()
        total_verts += len(me.vertices)
        total_tris += len(me.loop_triangles)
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
        "mesh_count": mesh_count,
        "verts": total_verts,
        "tris": total_tris,
        "min": min_co,
        "max": max_co,
        "size": max_co - min_co,
        "materials": len(bpy.data.materials),
        "images": len(bpy.data.images),
    }


def export_glb():
    os.makedirs(os.path.dirname(EXPORT_PATH), exist_ok=True)
    rna_props = {p.identifier for p in bpy.ops.export_scene.gltf.get_rna_type().properties}

    kwargs = {
        "filepath": EXPORT_PATH,
        "export_format": "GLB",
        "export_yup": True,
        "export_apply": True,
        "export_texcoords": True,
        "export_normals": True,
        "export_materials": "EXPORT",
        "export_image_format": "AUTO",
        "export_lights": False,
        "export_cameras": False,
        "use_selection": False,
    }
    filtered = {k: v for k, v in kwargs.items() if k in rna_props}
    print(f"[Agent 13] Exporting GLB to: {EXPORT_PATH}")
    bpy.ops.export_scene.gltf(**filtered)

    if not os.path.isfile(EXPORT_PATH):
        raise RuntimeError(f"GLB export failed - file not found: {EXPORT_PATH}")
    size_mb = os.path.getsize(EXPORT_PATH) / (1024.0 * 1024.0)
    print(f"[Agent 13] Exported GLB successfully ({size_mb:.2f} MB)")


# =============================================================================
# 15. BLENDER 5.3 EEVEE RE-IMPORT & HERO RENDER VERIFICATION
# =============================================================================

def verify_reimport_and_render_hero():
    print("[Agent 13] Starting clean Blender 5.3 EEVEE re-import & render verification...")
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=EXPORT_PATH)

    stats = compute_scene_mesh_stats()
    print(
        "[Agent 13] Re-imported GLB Audit: "
        f"meshes={stats['mesh_count']}, verts={stats['verts']}, tris={stats['tris']}, "
        f"materials={stats['materials']}, images={stats['images']}"
    )
    print(
        "[Agent 13] Re-imported World Bounds: "
        f"X=[{stats['min'].x:.2f}, {stats['max'].x:.2f}] ({stats['size'].x:.2f}m), "
        f"Y=[{stats['min'].y:.2f}, {stats['max'].y:.2f}] ({stats['size'].y:.2f}m), "
        f"Z=[{stats['min'].z:.2f}, {stats['max'].z:.2f}] ({stats['size'].z:.2f}m)"
    )

    if stats["tris"] < MIN_TRIANGLES:
        raise RuntimeError(f"Triangle count {stats['tris']} is below required minimum {MIN_TRIANGLES}!")
    if stats["min"].z > -11.0 or stats["max"].z < 115.0:
        raise RuntimeError(
            f"Z height range [{stats['min'].z:.2f}, {stats['max'].z:.2f}] outside expected [-12m, +118m] envelope!"
        )

    scene = bpy.context.scene
    engine = get_eevee_engine_name()
    scene.render.engine = engine
    print(f"[Agent 13] Verification render engine: {engine}")

    if hasattr(scene, "eevee"):
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = 64
        if hasattr(scene.eevee, "use_gtao"):
            scene.eevee.use_gtao = True
        if hasattr(scene.eevee, "use_raytracing"):
            scene.eevee.use_raytracing = True

    set_view_transform_safe(scene, ("AgX", "Filmic", "Standard"))
    try:
        scene.view_settings.exposure = 0.25
    except Exception:
        pass

    scene.render.resolution_x = 1280
    scene.render.resolution_y = 1600
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = HERO_RENDER_PATH

    # Dramatic Starkiller Base Alpine Twilight Sky World
    world = bpy.data.worlds.new("Starkiller_Twilight_World")
    scene.world = world
    if not world.use_nodes:
        world.use_nodes = True
    w_nt = world.node_tree
    w_nodes = w_nt.nodes
    w_links = w_nt.links
    w_nodes.clear()

    w_out = w_nodes.new("ShaderNodeOutputWorld")
    w_bg = w_nodes.new("ShaderNodeBackground")
    w_bg.inputs["Strength"].default_value = 1.15
    w_tc = w_nodes.new("ShaderNodeTexCoord")
    w_sep = w_nodes.new("ShaderNodeSeparateXYZ")
    w_ramp = w_nodes.new("ShaderNodeValToRGB")
    cr = w_ramp.color_ramp
    cr.elements[0].position = 0.0
    cr.elements[0].color = (0.14, 0.19, 0.27, 1.0)  # Cold alpine horizon mist
    cr.elements[1].position = 0.45
    cr.elements[1].color = (0.04, 0.07, 0.13, 1.0)  # Deep Starkiller twilight zenith
    e_mid = cr.elements.new(0.10)
    e_mid.color = (0.22, 0.25, 0.34, 1.0)

    w_links.new(w_tc.outputs["Generated"], w_sep.inputs["Vector"])
    w_links.new(w_sep.outputs["Z"], w_ramp.inputs["Fac"])
    w_links.new(w_ramp.outputs["Color"], w_bg.inputs["Color"])
    w_links.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    # Snow-covered Starkiller ground plane at Z = 0.0m (naturally burying the -12m embed skirt!)
    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=48, y_segments=48, size=240.0)
    for v in bm_g.verts:
        r_dist = math.hypot(v.co.x, v.co.y)
        # Keep terrain gently flat near bunker base, gently rolling alpine snowdrifts further out
        blend_r = max(0.0, min(1.0, (r_dist - 22.0) / 35.0))
        v.co.z = blend_r * (
            1.4 * math.sin(v.co.x * 0.045) * math.cos(v.co.y * 0.042)
            + 0.7 * math.cos((v.co.x + v.co.y) * 0.08)
        )
    for f in bm_g.faces:
        f.smooth = True
    me_g = bpy.data.meshes.new("Starkiller_Snow_Ground")
    bm_g.to_mesh(me_g)
    bm_g.free()
    obj_g = bpy.data.objects.new("Starkiller_Snow_Ground", me_g)
    scene.collection.objects.link(obj_g)

    mat_g = bpy.data.materials.new("Ground_Snow_Verify")
    if not mat_g.use_nodes:
        mat_g.use_nodes = True
    g_bsdf = mat_g.node_tree.nodes.get("Principled BSDF")
    if g_bsdf is not None:
        set_bsdf_input(g_bsdf, "Base Color", (0.76, 0.83, 0.91, 1.0))
        set_bsdf_input(g_bsdf, "Roughness", 0.78)
        set_bsdf_input(g_bsdf, "Metallic", 0.0)
    obj_g.data.materials.append(mat_g)

    # Dramatic Three-Point Starkiller Base Lighting Rig
    # 1. Low-angle cold pale blue-white Starkiller Sun (key light)
    sun_data = bpy.data.lights.new("SK_Sun_Key", type="SUN")
    sun_data.energy = 4.6
    sun_data.color = (0.88, 0.94, 1.0)
    if hasattr(sun_data, "angle"):
        sun_data.angle = math.radians(1.8)
    sun_obj = bpy.data.objects.new("SK_Sun_Key", sun_data)
    sun_obj.rotation_euler = Euler((math.radians(58.0), math.radians(14.0), math.radians(-38.0)), "XYZ")
    scene.collection.objects.link(sun_obj)

    # 2. Cool Arctic Sky Fill Light from front-left
    fill_data = bpy.data.lights.new("SK_Arctic_Fill", type="AREA")
    fill_data.energy = 120000.0
    fill_data.color = (0.58, 0.74, 0.98)
    fill_data.size = 45.0
    fill_obj = bpy.data.objects.new("SK_Arctic_Fill", fill_data)
    fill_obj.location = (-75.0, 95.0, 72.0)
    fill_dir = (Vector((0.0, 4.0, 56.0)) - fill_obj.location).to_track_quat("-Z", "Y")
    fill_obj.rotation_euler = fill_dir.to_euler()
    scene.collection.objects.link(fill_obj)

    # 3. Subtle Dramatic Rim Light (Starkiller crimson-tinted horizon bounce from behind-right)
    rim_data = bpy.data.lights.new("SK_Rim_Back", type="AREA")
    rim_data.energy = 160000.0
    rim_data.color = (1.0, 0.36, 0.28)
    rim_data.size = 40.0
    rim_obj = bpy.data.objects.new("SK_Rim_Back", rim_data)
    rim_obj.location = (82.0, -78.0, 88.0)
    rim_dir = (Vector((0.0, 0.0, 62.0)) - rim_obj.location).to_track_quat("-Z", "Y")
    rim_obj.rotation_euler = rim_dir.to_euler()
    scene.collection.objects.link(rim_obj)

    # Hero 3/4 Establishing Camera framing the entire 118m Spire & 28m Targeting Radar Dish
    cam_data = bpy.data.cameras.new("Hero_Camera")
    cam_data.lens = 40.0
    cam_data.sensor_fit = "VERTICAL"
    cam_data.sensor_height = 36.0
    cam_data.clip_start = 0.5
    cam_data.clip_end = 1500.0
    cam_obj = bpy.data.objects.new("Hero_Camera", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    cam_pos = Vector((86.0, 128.0, 46.0))
    cam_target = Vector((0.0, 3.0, 58.0))
    cam_obj.location = cam_pos
    cam_obj.rotation_euler = (cam_target - cam_pos).to_track_quat("-Z", "Y").to_euler()

    os.makedirs(os.path.dirname(HERO_RENDER_PATH), exist_ok=True)
    print(f"[Agent 13] Rendering hero verification screenshot to: {HERO_RENDER_PATH}")
    bpy.ops.render.render(write_still=True)

    if not os.path.isfile(HERO_RENDER_PATH) or os.path.getsize(HERO_RENDER_PATH) < 20000:
        raise RuntimeError(f"Hero verification render failed or file too small: {HERO_RENDER_PATH}")
    print(f"[Agent 13] Hero render saved cleanly ({os.path.getsize(HERO_RENDER_PATH) / 1024.0:.1f} KB)")

    # Bonus Close-Up Verification Render inspecting the 28m Hex Dish, Gimbal & Bunker Slit Detail
    closeup_path = os.path.join(SCRATCH_ROOT, "agent13_comms_spire_closeup.png")
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 960
    scene.render.filepath = closeup_path
    cam_data.lens = 45.0
    cam_data.sensor_fit = "HORIZONTAL"
    cam_data.sensor_width = 36.0
    cam_pos_cu = Vector((44.0, 56.0, 62.0))
    cam_tgt_cu = Vector((0.0, 8.0, 68.0))
    cam_obj.location = cam_pos_cu
    cam_obj.rotation_euler = (cam_tgt_cu - cam_pos_cu).to_track_quat("-Z", "Y").to_euler()
    bpy.ops.render.render(write_still=True)
    print(f"[Agent 13] Closeup verification render saved cleanly: {closeup_path}")

    return stats


# =============================================================================
# 16. MAIN ENTRY POINT
# =============================================================================

def main():
    print("=" * 72)
    print("Omega Squadrons - Starkiller Base AAA Comms Spire & Targeting Radar Builder")
    print("=" * 72)
    build_asset_scene()

    pre_stats = compute_scene_mesh_stats()
    print(
        "[Agent 13] Pre-Export Stats: "
        f"meshes={pre_stats['mesh_count']}, verts={pre_stats['verts']}, tris={pre_stats['tris']}, "
        f"bounds_Z=[{pre_stats['min'].z:.2f}m, {pre_stats['max'].z:.2f}m], "
        f"width_X={pre_stats['size'].x:.2f}m, depth_Y={pre_stats['size'].y:.2f}m"
    )
    export_glb()
    post_stats = verify_reimport_and_render_hero()
    print("=" * 72)
    print(
        f"[Agent 13] COMPLETE! GLB={EXPORT_PATH} | "
        f"Tris={post_stats['tris']} | "
        f"Height={post_stats['min'].z:.2f}m..{post_stats['max'].z:.2f}m | "
        f"Hero={HERO_RENDER_PATH}"
    )
    print("=" * 72)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)
