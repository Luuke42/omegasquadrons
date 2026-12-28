# -*- coding: ascii -*-
"""
First Order Brutalist Octagonal AA Turbolaser Tower (AAA Starkiller Base Overhaul)
Target Asset: C:\\Users\\roese\\Documents\\godot-squadrons\\assets\\env\\sk_turbolaser_tower_aaa.glb
Hero Render:  <scratch>\\starkiller_v273\\agent10_turbolaser_hero.png

Architecture (Blender Z-up, Ground Level Z = 0.0m, Facing +Y -> Godot -Z Forward):
- Z = -8.0m ..  0.0m : Subterranean flared octagonal embed skirt (zero cliff floating)
- Z =  0.0m .. +4.5m : ~26m wide octagonal flared concrete-and-steel base apron + 8 buttresses + blast door
- Z = +4.5m .. +20.5m: Multi-tiered brutalist concrete & layered First Order armor pedestal shaft
- Z = +20.5m.. +24.2m: Cantilevered catwalk deck, perimeter railing, 32-seg barbette & slewing gear ring
- Z =  0.0m .. +23.3m: Full-height maintenance access ladder, mid-landing & safety cage hoops (+X flank)
- Z = +24.0m.. +35.0m: Heavily beveled First Order armored rotating turret housing + optics + heat vents
- Twin 24-segment ribbed heavy AA turbolaser barrels pitched at +32 deg upward
- Sculpted wind-drifted alpine snow caps on horizontal ledges and turret roof
- Real 1K (1024x1024) procedural PBR textures (Albedo, Normal, ORM, Emissive) saved to disk & packed
- Automated Blender 5.3 EEVEE GLB re-import verification & hero render

Strictly 7-bit ASCII. Requires Blender 4.2+ / 5.3 with bundled numpy.
"""

import math
import os
import sys
import time
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix, Euler


# ==============================================================================
# PATHS & CONSTANTS
# ==============================================================================
EXPORT_GLB_PATH = r"C:\Users\roese\Documents\godot-squadrons\assets\env\sk_turbolaser_tower_aaa.glb"
SCRATCH_ROOT = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\starkiller_v273"
)
TEX_DIR = os.path.join(SCRATCH_ROOT, "tex_agent10")
HERO_RENDER_PATH = os.path.join(SCRATCH_ROOT, "agent10_turbolaser_hero.png")

TEX_SIZE = 1024
BARREL_ELEV_DEG = 32.0
OCT_COS = math.cos(math.pi / 8.0)
OCT_SIN = math.sin(math.pi / 8.0)

# Material slot indices on unified or sub-meshes
MAT_CONCRETE = 0
MAT_GUNMETAL = 1
MAT_ORDNANCE = 2
MAT_SNOW = 3
MAT_OPTICS = 4


# ==============================================================================
# UTILITY: SCENE CLEANUP & BLENDER 5.3 COMPATIBILITY HELPERS
# ==============================================================================
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def set_eevee_engine(scene):
    avail = [e.identifier for e in scene.render.bl_rna.properties["engine"].enum_items]
    for candidate in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT", "CYCLES"):
        if candidate in avail:
            scene.render.engine = candidate
            return candidate
    return scene.render.engine


def safe_enable_nodes(datablock):
    if getattr(datablock, "node_tree", None) is not None:
        return
    if hasattr(datablock, "use_nodes"):
        try:
            datablock.use_nodes = True
        except Exception:
            pass


def oct_angle(idx):
    # Vertex i at (i + 0.5) * pi/4 so flat faces align with cardinal + diagonal axes
    return (idx + 0.5) * (math.pi / 4.0)


def oct_face_angle(face_idx):
    # Face 0: +X (0 deg), Face 1: +X+Y (45), Face 2: +Y (90), ...
    return face_idx * (math.pi / 4.0)


def lerp(a, b, t):
    return a + (b - a) * t


def smoothstep(edge0, edge1, x):
    t = max(0.0, min(1.0, (x - edge0) / max(1e-6, edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


# ==============================================================================
# PROCEDURAL 1K PBR TEXTURE SYNTHESIS (PURE NUMPY, SEAMLESS TILEABLE)
# ==============================================================================
def tileable_value_noise(size, freq, seed):
    rng = np.random.default_rng(seed)
    grid = rng.random((freq, freq), dtype=np.float32)

    coords = np.linspace(0.0, float(freq), size, endpoint=False, dtype=np.float32)
    i0 = np.floor(coords).astype(np.int32) % freq
    i1 = (i0 + 1) % freq
    f = coords - np.floor(coords)
    # Quintic smoothstep for artifact-free derivatives
    s = f * f * f * (f * (f * 6.0 - 15.0) + 10.0)

    c00 = grid[i0[:, None], i0[None, :]]
    c10 = grid[i0[:, None], i1[None, :]]
    c01 = grid[i1[:, None], i0[None, :]]
    c11 = grid[i1[:, None], i1[None, :]]

    nx0 = c00 + (c10 - c00) * s[None, :]
    nx1 = c01 + (c11 - c01) * s[None, :]
    return nx0 + (nx1 - nx0) * s[:, None]


def tileable_fbm(size, base_freq, octaves, seed, persistence=0.5):
    acc = np.zeros((size, size), dtype=np.float32)
    amp = 1.0
    norm = 0.0
    freq = base_freq
    for o in range(octaves):
        f_clamped = min(size // 2, max(2, int(freq)))
        acc += tileable_value_noise(size, f_clamped, seed + o * 137) * amp
        norm += amp
        amp *= persistence
        freq *= 2
    return acc / max(1e-6, norm)


def height_to_normal_rgb(height, strength=3.0):
    # OpenGL tangent-space (+X right, +Y up). Row 0 is bottom (V=0) in Blender pixels.
    h = height.astype(np.float32)
    # Periodic 3x3 Sobel filter
    tl = np.roll(np.roll(h, -1, axis=0), 1, axis=1)
    tc = np.roll(h, -1, axis=0)
    tr = np.roll(np.roll(h, -1, axis=0), -1, axis=1)
    ml = np.roll(h, 1, axis=1)
    mr = np.roll(h, -1, axis=1)
    bl = np.roll(np.roll(h, 1, axis=0), 1, axis=1)
    bc = np.roll(h, 1, axis=0)
    br = np.roll(np.roll(h, 1, axis=0), -1, axis=1)

    dx = (tr + 2.0 * mr + br) - (tl + 2.0 * ml + bl)
    dy = (tl + 2.0 * tc + tr) - (bl + 2.0 * bc + br)
    # Note: axis 0 increases upward (V=0..1), so row+1 is roll(-1, axis=0)
    # Check: np.roll(h, -1, axis=0)[y] == h[y+1], so tc is h[y+1] (top), bc is h[y-1] (bottom)
    # mr is h[x+1] (right), ml is h[x-1] (left). So dx = dH/dU, dy = dH/dV.

    nx = -dx * strength
    ny = -dy * strength
    nz = np.ones_like(nx, dtype=np.float32)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)

    r = np.clip(nx * inv_len * 0.5 + 0.5, 0.0, 1.0)
    g = np.clip(ny * inv_len * 0.5 + 0.5, 0.0, 1.0)
    b = np.clip(nz * inv_len * 0.5 + 0.5, 0.5, 1.0)
    return np.stack([r, g, b], axis=-1)


def save_rgb_png_and_load(name, rgb_arr, filepath, is_data=False):
    h, w, _ = rgb_arr.shape
    rgba = np.empty((h, w, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(rgb_arr, 0.0, 1.0)
    rgba[:, :, 3] = 1.0

    # Create temporary image to save exact 8-bit PNG bytes directly without view transform
    tmp = bpy.data.images.new(name + "_tmp", width=w, height=h, alpha=False, float_buffer=False, is_data=is_data)
    tmp.colorspace_settings.name = "Non-Color" if is_data else "sRGB"
    tmp.pixels.foreach_set(rgba.ravel())
    tmp.filepath_raw = filepath
    tmp.file_format = "PNG"
    tmp.save()
    bpy.data.images.remove(tmp)

    # Reload cleanly from disk and pack for guaranteed GLB embedding parity
    img = bpy.data.images.load(filepath, check_existing=False)
    img.name = name
    img.colorspace_settings.name = "Non-Color" if is_data else "sRGB"
    img.pack()
    return img


def generate_brutalist_concrete_textures(tex_dir, size=1024):
    print("[TEX] Generating 1K Brutalist Concrete PBR maps...")
    fbm_macro = tileable_fbm(size, 6, 5, seed=101, persistence=0.55)
    fbm_micro = tileable_fbm(size, 32, 4, seed=109, persistence=0.58)
    fbm_grit = tileable_fbm(size, 96, 3, seed=117, persistence=0.60)

    # Vertical weather streaks (anisotropic frequency: high X, low Y)
    rng = np.random.default_rng(125)
    streak_cols = rng.random(size // 4, dtype=np.float32)
    streak_x = np.interp(
        np.linspace(0, len(streak_cols), size, endpoint=False),
        np.arange(len(streak_cols)),
        streak_cols,
    ).astype(np.float32)
    streak_y = tileable_fbm(size, 4, 3, seed=131, persistence=0.5)
    streaks = np.clip((streak_x[None, :] * 0.65 + streak_y * 0.35), 0.0, 1.0)

    u = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]

    # Poured concrete horizontal lift seams (8 courses) & staggered vertical formwork joints
    course_v = (v * 8.0) % 1.0
    course_id = np.floor(v * 8.0).astype(np.int32)
    horiz_seam = np.exp(-((np.minimum(course_v, 1.0 - course_v) * 90.0) ** 2))

    u_shifted = (u * 4.0 + (course_id % 2) * 0.5) % 1.0
    vert_seam = np.exp(-((np.minimum(u_shifted, 1.0 - u_shifted) * 110.0) ** 2))
    seams = np.clip(horiz_seam * 0.95 + vert_seam * 0.72, 0.0, 1.0)

    # Recessed circular formwork tie-rod holes (2 per panel)
    tu = (u_shifted * 2.0 + 0.5) % 1.0 - 0.5
    tv = (course_v - 0.5)
    r_tie = np.sqrt((tu * 1.0) ** 2 + (tv * 2.0) ** 2)
    tie_holes = np.clip(1.0 - r_tie / 0.055, 0.0, 1.0) ** 1.5

    # Subtle board-formed horizontal wood/steel shuttering grain
    board_grain = tileable_value_noise(size, 128, seed=149) * 0.35 + tileable_value_noise(size, 64, seed=157) * 0.65
    board_striation = np.sin(v * 2.0 * math.pi * 32.0 + fbm_macro * 1.4) * 0.5 + 0.5

    # Subtle frost dusting right above horizontal seams
    frost_band = np.clip(1.0 - np.abs(course_v - 0.035) / 0.05, 0.0, 1.0) * np.clip((fbm_micro - 0.38) * 2.2, 0.0, 1.0)

    # Height map
    height = (
        0.55
        + (fbm_macro - 0.5) * 0.16
        + (fbm_micro - 0.5) * 0.12
        + (fbm_grit - 0.5) * 0.08
        + (board_striation - 0.5) * 0.035
        - seams * 0.30
        - tie_holes * 0.24
    )
    height = np.clip(height, 0.0, 1.0)

    # Albedo: Cold Starkiller Base architectural grey concrete
    base_val = (
        0.29
        + (fbm_macro - 0.5) * 0.10
        + (fbm_micro - 0.5) * 0.06
        + (board_grain - 0.5) * 0.03
        - streaks * 0.055
        - seams * 0.13
        - tie_holes * 0.14
    )
    albedo = np.zeros((size, size, 3), dtype=np.float32)
    albedo[:, :, 0] = base_val * 0.96
    albedo[:, :, 1] = base_val * 0.99
    albedo[:, :, 2] = base_val * 1.05
    # Frost crystals brighten & tint icy blue-white
    albedo[:, :, 0] = albedo[:, :, 0] * (1.0 - frost_band * 0.55) + 0.78 * (frost_band * 0.55)
    albedo[:, :, 1] = albedo[:, :, 1] * (1.0 - frost_band * 0.55) + 0.84 * (frost_band * 0.55)
    albedo[:, :, 2] = albedo[:, :, 2] * (1.0 - frost_band * 0.55) + 0.92 * (frost_band * 0.55)
    albedo = np.clip(albedo, 0.04, 0.96)

    # ORM: R=AO, G=Roughness, B=Metallic
    ao = np.clip(1.0 - seams * 0.52 - tie_holes * 0.55 - (1.0 - fbm_micro) * 0.12, 0.25, 1.0)
    rough = np.clip(0.84 + (fbm_micro - 0.5) * 0.14 + seams * 0.08 - frost_band * 0.18, 0.58, 0.96)
    metal = np.full((size, size), 0.02, dtype=np.float32)
    orm = np.stack([ao, rough, metal], axis=-1)

    normal = height_to_normal_rgb(height, strength=4.2)

    return {
        "albedo": save_rgb_png_and_load("sk_concrete_alb", albedo, os.path.join(tex_dir, "sk_concrete_alb.png"), False),
        "normal": save_rgb_png_and_load("sk_concrete_nrm", normal, os.path.join(tex_dir, "sk_concrete_nrm.png"), True),
        "orm": save_rgb_png_and_load("sk_concrete_orm", orm, os.path.join(tex_dir, "sk_concrete_orm.png"), True),
    }


def generate_gunmetal_armor_textures(tex_dir, size=1024):
    print("[TEX] Generating 1K First Order Gunmetal Armor PBR maps...")
    fbm_macro = tileable_fbm(size, 6, 5, seed=201, persistence=0.52)
    fbm_micro = tileable_fbm(size, 28, 4, seed=211, persistence=0.55)
    fbm_scratch = tileable_fbm(size, 84, 3, seed=223, persistence=0.62)

    u = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]

    # Asymmetric First Order interlocking armor plate seams (4x4 primary + secondary sub-panel)
    u4 = (u * 4.0) % 1.0
    v4 = (v * 4.0) % 1.0
    du = np.minimum(u4, 1.0 - u4)
    dv = np.minimum(v4, 1.0 - v4)
    seam_main = np.exp(-((np.minimum(du, dv) * 105.0) ** 2))

    # Secondary staggered vertical bulkhead groove
    row_id = np.floor(v * 4.0).astype(np.int32)
    col_id = np.floor(u * 4.0).astype(np.int32)
    u_sub = (u * 8.0 + (row_id % 2) * 0.5) % 1.0
    seam_sub = np.exp(-((np.minimum(u_sub, 1.0 - u_sub) * 140.0) ** 2)) * 0.65

    # Per-panel tonal variation (distinct armor plate batches!)
    rng = np.random.default_rng(233)
    panel_lut = rng.uniform(-0.045, 0.045, (4, 4)).astype(np.float32)
    panel_tone = panel_lut[row_id % 4, col_id % 4]

    # Edge wear metallic sheen right beside panel seams
    edge_band = np.clip(1.0 - np.abs(np.minimum(du, dv) - 0.016) / 0.016, 0.0, 1.0)
    edge_wear = edge_band * np.clip((fbm_scratch - 0.28) * 2.5, 0.0, 1.0)

    # Flush armor bolts near panel corners
    bolt_u = np.minimum(np.abs(u4 - 0.06), np.abs(u4 - 0.94))
    bolt_v = np.minimum(np.abs(v4 - 0.06), np.abs(v4 - 0.94))
    bolt_r = np.sqrt(bolt_u * bolt_u + bolt_v * bolt_v)
    bolts = np.clip(1.0 - bolt_r / 0.020, 0.0, 1.0) ** 1.5

    # Subtle frosty dust trapped inside seams
    frost = np.clip((seam_main + seam_sub) * (fbm_micro - 0.30) * 2.1, 0.0, 0.55)

    # Subtle brushed steel streaks & weathering grime
    brush = tileable_value_noise(size, 128, seed=241) * 0.4 + tileable_value_noise(size, 32, seed=251) * 0.6
    seams_all = np.clip(seam_main + seam_sub, 0.0, 1.0)

    height = (
        0.55
        + panel_tone * 0.65
        + (fbm_micro - 0.5) * 0.08
        + (brush - 0.5) * 0.04
        - seams_all * 0.38
        + bolts * 0.16
    )
    height = np.clip(height, 0.0, 1.0)

    # Albedo: First Order weathered charcoal-slate gunmetal (crisp panel contrast in alpine twilight!)
    base = (
        0.245
        + panel_tone
        + (fbm_macro - 0.5) * 0.075
        + (fbm_micro - 0.5) * 0.045
        + edge_wear * 0.14
        - seams_all * 0.13
    )
    albedo = np.zeros((size, size, 3), dtype=np.float32)
    albedo[:, :, 0] = base * 0.92
    albedo[:, :, 1] = base * 0.98
    albedo[:, :, 2] = base * 1.08
    # Light frost rim in deep panel grooves
    albedo[:, :, 0] = albedo[:, :, 0] * (1.0 - frost * 0.48) + 0.76 * (frost * 0.48)
    albedo[:, :, 1] = albedo[:, :, 1] * (1.0 - frost * 0.48) + 0.84 * (frost * 0.48)
    albedo[:, :, 2] = albedo[:, :, 2] * (1.0 - frost * 0.48) + 0.94 * (frost * 0.48)
    albedo = np.clip(albedo, 0.05, 0.94)

    ao = np.clip(1.0 - seams_all * 0.62 - (1.0 - fbm_micro) * 0.12, 0.25, 1.0)
    rough = np.clip(
        0.44
        + (fbm_macro - 0.5) * 0.16
        + (fbm_micro - 0.5) * 0.10
        - edge_wear * 0.20
        + seams_all * 0.22
        + frost * 0.18,
        0.22,
        0.85,
    )
    metal = np.clip(0.76 + edge_wear * 0.14 - seams_all * 0.24 - frost * 0.45, 0.20, 0.94)
    orm = np.stack([ao, rough, metal], axis=-1)

    normal = height_to_normal_rgb(height, strength=4.2)

    return {
        "albedo": save_rgb_png_and_load("fo_gunmetal_alb", albedo, os.path.join(tex_dir, "fo_gunmetal_alb.png"), False),
        "normal": save_rgb_png_and_load("fo_gunmetal_nrm", normal, os.path.join(tex_dir, "fo_gunmetal_nrm.png"), True),
        "orm": save_rgb_png_and_load("fo_gunmetal_orm", orm, os.path.join(tex_dir, "fo_gunmetal_orm.png"), True),
    }


def generate_ordnance_steel_textures(tex_dir, size=1024):
    print("[TEX] Generating 1K Machined Ordnance Steel PBR maps...")
    fbm_macro = tileable_fbm(size, 8, 4, seed=307, persistence=0.5)
    fbm_fine = tileable_fbm(size, 48, 3, seed=313, persistence=0.55)

    u = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]

    # Lathe-turned circumferential machining lines along U, bolted barrel rings along V
    lathe_rings = (np.sin(v * 2.0 * math.pi * 64.0) * 0.5 + 0.5) * 0.45 + (
        np.sin(v * 2.0 * math.pi * 192.0) * 0.5 + 0.5
    ) * 0.55
    flange_v = (v * 6.0) % 1.0
    flange_groove = np.exp(-((np.minimum(flange_v, 1.0 - flange_v) * 120.0) ** 2))

    # Heat tempering / carbon scorch variation
    scorch = np.clip((fbm_macro - 0.42) * 1.9, 0.0, 1.0)
    scratches = np.clip((fbm_fine - 0.58) * 3.0, 0.0, 1.0)

    height = (
        0.52
        + (lathe_rings - 0.5) * 0.06
        + (fbm_fine - 0.5) * 0.05
        - flange_groove * 0.28
        + scratches * 0.04
    )
    height = np.clip(height, 0.0, 1.0)

    # Darker blued ordnance steel with subtle warm heat-tempered sheen
    base = 0.145 + (fbm_macro - 0.5) * 0.045 + scratches * 0.08 - flange_groove * 0.07
    albedo = np.zeros((size, size, 3), dtype=np.float32)
    albedo[:, :, 0] = base * (0.94 + scorch * 0.14)
    albedo[:, :, 1] = base * (0.96 + scorch * 0.05)
    albedo[:, :, 2] = base * (1.08 - scorch * 0.08)
    albedo = np.clip(albedo, 0.03, 0.85)

    ao = np.clip(1.0 - flange_groove * 0.52 - (1.0 - fbm_fine) * 0.08, 0.32, 1.0)
    rough = np.clip(0.30 + (fbm_macro - 0.5) * 0.14 + scorch * 0.10 - scratches * 0.10 + flange_groove * 0.20, 0.16, 0.72)
    metal = np.clip(0.91 - scorch * 0.08 - flange_groove * 0.15, 0.55, 0.98)
    orm = np.stack([ao, rough, metal], axis=-1)

    normal = height_to_normal_rgb(height, strength=3.4)

    return {
        "albedo": save_rgb_png_and_load("fo_ordnance_alb", albedo, os.path.join(tex_dir, "fo_ordnance_alb.png"), False),
        "normal": save_rgb_png_and_load("fo_ordnance_nrm", normal, os.path.join(tex_dir, "fo_ordnance_nrm.png"), True),
        "orm": save_rgb_png_and_load("fo_ordnance_orm", orm, os.path.join(tex_dir, "fo_ordnance_orm.png"), True),
    }


def generate_alpine_snow_textures(tex_dir, size=1024):
    print("[TEX] Generating 1K Alpine Wind-Drifted Snow PBR maps...")
    fbm_drift = tileable_fbm(size, 4, 5, seed=401, persistence=0.52)
    fbm_grain = tileable_fbm(size, 40, 4, seed=409, persistence=0.58)
    sparkle = tileable_value_noise(size, 256, seed=419)

    u = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]

    # Wind-carved sastrugi diagonal wave ripples (periodic at integer wave counts!)
    phase = (u * 3.0 + v * 2.0) * 2.0 * math.pi + fbm_drift * 3.8
    sastrugi = np.sin(phase) * 0.5 + 0.5
    sastrugi_sharp = np.power(sastrugi, 1.35)

    height = np.clip(
        0.50
        + (fbm_drift - 0.5) * 0.34
        + (sastrugi_sharp - 0.5) * 0.24
        + (fbm_grain - 0.5) * 0.08,
        0.0,
        1.0,
    )

    # Albedo: Cold Starkiller Base glacial snow with crisp ice-blue shadow troughs
    trough = np.clip(1.0 - height, 0.0, 1.0)
    albedo = np.zeros((size, size, 3), dtype=np.float32)
    albedo[:, :, 0] = np.clip(0.92 - trough * 0.22 + (fbm_grain - 0.5) * 0.04, 0.62, 0.97)
    albedo[:, :, 1] = np.clip(0.95 - trough * 0.16 + (fbm_grain - 0.5) * 0.03, 0.70, 0.98)
    albedo[:, :, 2] = np.clip(0.99 - trough * 0.08 + (fbm_grain - 0.5) * 0.02, 0.80, 1.00)

    # Crystalline ice glints lower roughness slightly on micro-facets
    glint = np.clip((sparkle - 0.78) * 4.5, 0.0, 1.0)
    ao = np.clip(0.84 + height * 0.16, 0.72, 1.0)
    rough = np.clip(0.68 - glint * 0.32 + (fbm_grain - 0.5) * 0.12 - sastrugi_sharp * 0.06, 0.28, 0.86)
    metal = np.zeros((size, size), dtype=np.float32)
    orm = np.stack([ao, rough, metal], axis=-1)

    normal = height_to_normal_rgb(height, strength=3.0)

    return {
        "albedo": save_rgb_png_and_load("sk_snow_alb", albedo, os.path.join(tex_dir, "sk_snow_alb.png"), False),
        "normal": save_rgb_png_and_load("sk_snow_nrm", normal, os.path.join(tex_dir, "sk_snow_nrm.png"), True),
        "orm": save_rgb_png_and_load("sk_snow_orm", orm, os.path.join(tex_dir, "sk_snow_orm.png"), True),
    }


def generate_optics_emissive_textures(tex_dir, size=1024):
    print("[TEX] Generating 1K Crimson Optics & Heat-Vent Emissive PBR maps...")
    u = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, size, endpoint=False, dtype=np.float32)[:, None]
    noise = tileable_fbm(size, 16, 3, seed=503, persistence=0.5)

    albedo = np.full((size, size, 3), 0.08, dtype=np.float32)
    emissive = np.zeros((size, size, 3), dtype=np.float32)
    height = np.full((size, size), 0.75, dtype=np.float32)
    rough = np.full((size, size), 0.34, dtype=np.float32)
    metal = np.full((size, size), 0.85, dtype=np.float32)

    # UPPER HALF (V = 0.50 .. 1.00): Crimson First Order Targeting Optics Visor
    upper_mask = (v >= 0.50).astype(np.float32)
    vu = (v - 0.50) * 2.0  # 0..1 within upper half
    border_u = np.clip(1.0 - np.maximum(0.0, (0.06 - np.minimum(u, 1.0 - u)) / 0.06), 0.0, 1.0)
    border_v = np.clip(1.0 - np.maximum(0.0, (0.12 - np.minimum(vu, 1.0 - vu)) / 0.12), 0.0, 1.0)
    visor_open = border_u * border_v * upper_mask

    # Horizontal bright scanner bar + vertical optical tick marks
    center_glow = np.exp(-(((vu - 0.50) * 3.4) ** 2))
    horiz_glow = np.exp(-(((u - 0.50) * 1.6) ** 2)) * 0.45 + 0.55
    reticle_ticks = 1.0 - 0.22 * (np.sin(u * 2.0 * math.pi * 24.0) > 0.85).astype(np.float32)
    optics_intensity = visor_open * (0.42 + 0.58 * center_glow) * horiz_glow * reticle_ticks

    # Crimson-red glow with hot orange-white center core
    emissive[:, :, 0] += np.clip(optics_intensity * 1.35, 0.0, 1.0)
    emissive[:, :, 1] += np.clip((optics_intensity ** 2.3) * 0.45, 0.0, 1.0)
    emissive[:, :, 2] += np.clip((optics_intensity ** 3.8) * 0.18, 0.0, 1.0)

    # LOWER HALF (V = 0.00 .. 0.50): Amber-Red Thermal Radiator Heat-Vent Louvers
    lower_mask = (v < 0.50).astype(np.float32)
    vl = v * 2.0  # 0..1 within lower half
    frame_u = ((u > 0.04) & (u < 0.96)).astype(np.float32)
    frame_v = ((vl > 0.05) & (vl < 0.95)).astype(np.float32)
    # 7 horizontal incandescent vent slots separated by dark steel louver slats
    slot_phase = (vl * 7.0) % 1.0
    slot_open = np.exp(-(((slot_phase - 0.5) * 3.1) ** 2))
    # Central vertical support divider bar
    center_bar = 1.0 - 0.65 * np.exp(-(((u - 0.5) * 34.0) ** 2))
    vent_heat = lower_mask * frame_u * frame_v * (0.28 + 0.72 * slot_open) * center_bar * (0.74 + 0.26 * noise)

    # Hot amber-orange-crimson radiator glow
    emissive[:, :, 0] += np.clip(vent_heat * 1.30, 0.0, 1.0)
    emissive[:, :, 1] += np.clip((vent_heat ** 1.35) * 0.52, 0.0, 1.0)
    emissive[:, :, 2] += np.clip((vent_heat ** 3.0) * 0.12, 0.0, 1.0)

    # Update albedo, height, roughness, metallic for glowing glass/vents vs dark bezel
    glow_mask = np.clip(optics_intensity + vent_heat, 0.0, 1.0)
    albedo[:, :, 0] = albedo[:, :, 0] * (1.0 - glow_mask) + emissive[:, :, 0] * 0.95 * glow_mask
    albedo[:, :, 1] = albedo[:, :, 1] * (1.0 - glow_mask) + emissive[:, :, 1] * 0.95 * glow_mask
    albedo[:, :, 2] = albedo[:, :, 2] * (1.0 - glow_mask) + emissive[:, :, 2] * 0.95 * glow_mask

    height = height - visor_open * 0.35 - (lower_mask * frame_u * frame_v * slot_open) * 0.42
    rough = rough * (1.0 - visor_open * 0.80) + 0.06 * (visor_open * 0.80)
    metal = metal * (1.0 - glow_mask * 0.90)

    ao = np.clip(0.55 + height * 0.45, 0.30, 1.0)
    orm = np.stack([ao, np.clip(rough, 0.05, 0.95), np.clip(metal, 0.0, 0.98)], axis=-1)
    normal = height_to_normal_rgb(np.clip(height, 0.0, 1.0), strength=3.5)

    return {
        "albedo": save_rgb_png_and_load("fo_optics_alb", albedo, os.path.join(tex_dir, "fo_optics_alb.png"), False),
        "normal": save_rgb_png_and_load("fo_optics_nrm", normal, os.path.join(tex_dir, "fo_optics_nrm.png"), True),
        "orm": save_rgb_png_and_load("fo_optics_orm", orm, os.path.join(tex_dir, "fo_optics_orm.png"), True),
        "emissive": save_rgb_png_and_load("fo_optics_emi", emissive, os.path.join(tex_dir, "fo_optics_emi.png"), False),
    }


# ==============================================================================
# MATERIAL CREATION (GLTF 2.0 ORM + NORMAL + EMISSIVE COMPATIBLE)
# ==============================================================================
def get_or_create_gltf_output_group():
    name = "glTF Material Output"
    if name in bpy.data.node_groups:
        return bpy.data.node_groups[name]
    ng = bpy.data.node_groups.new(name, "ShaderNodeTree")
    if hasattr(ng, "interface"):
        ng.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    else:
        ng.inputs.new("NodeSocketFloat", "Occlusion")
    return ng


def create_pbr_material(name, tex_dict, normal_strength=1.0, emission_strength=0.0):
    mat = bpy.data.materials.new(name=name)
    safe_enable_nodes(mat)
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (220, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Albedo
    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.location = (-360, 260)
    tex_alb.image = tex_dict["albedo"]
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    # ORM (R=AO, G=Roughness, B=Metallic)
    tex_orm = nt.nodes.new("ShaderNodeTexImage")
    tex_orm.location = (-360, -20)
    tex_orm.image = tex_dict["orm"]

    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-80, -20)
    sep.mode = "RGB"
    nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    # Hook Red channel to glTF Material Output Occlusion for proper GLB ORM packing
    gltf_out = nt.nodes.new("ShaderNodeGroup")
    gltf_out.node_tree = get_or_create_gltf_output_group()
    gltf_out.location = (220, -340)
    if "Occlusion" in gltf_out.inputs:
        nt.links.new(sep.outputs["Red"], gltf_out.inputs["Occlusion"])

    # Normal Map
    tex_nrm = nt.nodes.new("ShaderNodeTexImage")
    tex_nrm.location = (-360, -320)
    tex_nrm.image = tex_dict["normal"]

    nrm_node = nt.nodes.new("ShaderNodeNormalMap")
    nrm_node.location = (-60, -320)
    nrm_node.inputs["Strength"].default_value = normal_strength
    nt.links.new(tex_nrm.outputs["Color"], nrm_node.inputs["Color"])
    nt.links.new(nrm_node.outputs["Normal"], bsdf.inputs["Normal"])

    # Optional Emissive
    if "emissive" in tex_dict and emission_strength > 0.0:
        tex_emi = nt.nodes.new("ShaderNodeTexImage")
        tex_emi.location = (-360, -600)
        tex_emi.image = tex_dict["emissive"]
        emi_col_sock = "Emission Color" if "Emission Color" in bsdf.inputs else "Emission"
        nt.links.new(tex_emi.outputs["Color"], bsdf.inputs[emi_col_sock])
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = emission_strength

    return mat


def build_all_materials(tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    t0 = time.time()
    t_conc = generate_brutalist_concrete_textures(tex_dir, TEX_SIZE)
    t_gun = generate_gunmetal_armor_textures(tex_dir, TEX_SIZE)
    t_ord = generate_ordnance_steel_textures(tex_dir, TEX_SIZE)
    t_snow = generate_alpine_snow_textures(tex_dir, TEX_SIZE)
    t_opt = generate_optics_emissive_textures(tex_dir, TEX_SIZE)
    print("[TEX] Generated & packed 16 1K PBR PNG textures in %.2fs" % (time.time() - t0))

    mats = [
        create_pbr_material("SK_Brutalist_Concrete", t_conc, normal_strength=1.15),
        create_pbr_material("FO_Gunmetal_Armor", t_gun, normal_strength=1.05),
        create_pbr_material("FO_Ordnance_Steel", t_ord, normal_strength=1.00),
        create_pbr_material("SK_Alpine_Snow", t_snow, normal_strength=0.85),
        create_pbr_material("FO_Optics_HeatVent", t_opt, normal_strength=0.90, emission_strength=6.5),
    ]
    return mats


# ==============================================================================
# BMESH GEOMETRY PRIMITIVES & HARD-SURFACE HELPERS
# ==============================================================================
def ensure_uv_layer(bm):
    uv_layer = bm.loops.layers.uv.active
    if uv_layer is None:
        uv_layer = bm.loops.layers.uv.new("UVMap")
    return uv_layer


def apply_box_uvs(bm, faces, scale=0.25):
    uv_layer = ensure_uv_layer(bm)
    for f in faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * scale, co.y * scale
            elif ax >= ay:
                u, v = co.y * scale, co.z * scale
            else:
                u, v = co.x * scale, co.z * scale
            loop[uv_layer].uv = (u, v)


def set_face_atlas_uv(bm, face, u0, v0, u1, v1):
    # Projects a quad/polygon cleanly onto [u0..u1] x [v0..v1] using its own local frame
    uv_layer = ensure_uv_layer(bm)
    verts = [l.vert.co for l in face.loops]
    if len(verts) < 3:
        return
    face.normal_update()
    n = face.normal
    if n.length < 1e-6:
        return
    # Horizontal tangent perpendicular to world Z (or fallback to X)
    up_ref = Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    tx = up_ref.cross(n).normalized()
    ty = n.cross(tx).normalized()
    xs = [co.dot(tx) for co in verts]
    ys = [co.dot(ty) for co in verts]
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(ys), max(ys)
    dx = max(1e-5, xmax - xmin)
    dy = max(1e-5, ymax - ymin)
    for loop, x, y in zip(face.loops, xs, ys):
        u = u0 + ((x - xmin) / dx) * (u1 - u0)
        v = v0 + ((y - ymin) / dy) * (v1 - v0)
        loop[uv_layer].uv = (u, v)


def add_beveled_box(
    bm,
    center,
    size,
    rot_mat=None,
    mat_idx=MAT_GUNMETAL,
    bevel=0.06,
    bevel_segs=2,
    smooth_bevels=False,
    uv_scale=0.30,
):
    sx, sy, sz = size
    m = Matrix.Diagonal((sx, sy, sz, 1.0))
    if rot_mat is not None:
        m = rot_mat.to_4x4() @ m
    m.translation = Vector(center)

    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    verts = ret["verts"]
    vset = set(verts)
    faces = [f for f in bm.faces if all(v in vset for v in f.verts)]
    edges = [e for e in bm.edges if e.verts[0] in vset and e.verts[1] in vset]

    if bevel > 1e-4:
        b_ret = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bevel,
            offset_type="OFFSET",
            segments=bevel_segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        new_faces = list(set(faces + b_ret.get("faces", [])))
        faces = [f for f in new_faces if f.is_valid]

    for f in faces:
        f.material_index = mat_idx
        f.smooth = smooth_bevels
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    apply_box_uvs(bm, faces, scale=uv_scale)
    return faces


def add_prism_loft(
    bm,
    rings,
    segs=8,
    angle_offset=math.pi / 8.0,
    mat_idx=MAT_CONCRETE,
    cap_bottom=True,
    cap_top=True,
    smooth_sides=False,
    uv_scale=0.22,
):
    """
    Creates a closed polygonal loft from list of (z, radius) tuples.
    """
    ring_verts = []
    for z, rad in rings:
        rv = []
        for i in range(segs):
            a = angle_offset + i * (2.0 * math.pi / segs)
            rv.append(bm.verts.new((rad * math.cos(a), rad * math.sin(a), z)))
        ring_verts.append(rv)

    new_faces = []
    for r_i in range(len(ring_verts) - 1):
        r0 = ring_verts[r_i]
        r1 = ring_verts[r_i + 1]
        for i in range(segs):
            ni = (i + 1) % segs
            f = bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
            f.material_index = mat_idx
            f.smooth = smooth_sides
            new_faces.append(f)

    if cap_bottom:
        f = bm.faces.new(list(reversed(ring_verts[0])))
        f.material_index = mat_idx
        f.smooth = False
        new_faces.append(f)

    if cap_top:
        f = bm.faces.new(ring_verts[-1])
        f.material_index = mat_idx
        f.smooth = False
        new_faces.append(f)

    bmesh.ops.recalc_face_normals(bm, faces=new_faces)
    apply_box_uvs(bm, new_faces, scale=uv_scale)
    return new_faces


def add_trapezoid_wedge(
    bm,
    p_bot_back,
    p_bot_front,
    p_top_back,
    p_top_front,
    w_bot_back,
    w_bot_front,
    w_top_back,
    w_top_front,
    frame_right,
    mat_idx=MAT_CONCRETE,
    bevel=0.08,
    bevel_segs=2,
    uv_scale=0.25,
):
    """
    Creates a general 8-vertex trapezoidal armor/concrete block aligned to frame_right,
    with optional crisp chamfer bevel.
    """
    r = frame_right.normalized()
    v0 = bm.verts.new(p_bot_back - r * (w_bot_back * 0.5))
    v1 = bm.verts.new(p_bot_back + r * (w_bot_back * 0.5))
    v2 = bm.verts.new(p_bot_front + r * (w_bot_front * 0.5))
    v3 = bm.verts.new(p_bot_front - r * (w_bot_front * 0.5))
    v4 = bm.verts.new(p_top_back - r * (w_top_back * 0.5))
    v5 = bm.verts.new(p_top_back + r * (w_top_back * 0.5))
    v6 = bm.verts.new(p_top_front + r * (w_top_front * 0.5))
    v7 = bm.verts.new(p_top_front - r * (w_top_front * 0.5))

    quads = [
        (v0, v3, v2, v1),  # bottom
        (v4, v5, v6, v7),  # top
        (v0, v1, v5, v4),  # back
        (v3, v7, v6, v2),  # front
        (v0, v4, v7, v3),  # left
        (v1, v2, v6, v5),  # right
    ]
    faces = [bm.faces.new(q) for q in quads]
    bmesh.ops.recalc_face_normals(bm, faces=faces)

    if bevel > 1e-4:
        edges = list({e for f in faces for e in f.edges})
        b_ret = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bevel,
            offset_type="OFFSET",
            segments=bevel_segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        faces = [f for f in set(faces + b_ret.get("faces", [])) if f.is_valid]

    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    apply_box_uvs(bm, faces, scale=uv_scale)
    return faces


def add_cylinder_between(
    bm,
    p0,
    p1,
    r0,
    r1=None,
    segs=24,
    mat_idx=MAT_ORDNANCE,
    cap_start=True,
    cap_end=True,
    smooth=True,
    uv_tile=1.5,
):
    if r1 is None:
        r1 = r0
    p0 = Vector(p0)
    p1 = Vector(p1)
    axis = p1 - p0
    length = axis.length
    if length < 1e-5:
        return []
    fwd = axis / length
    ref = Vector((0.0, 0.0, 1.0)) if abs(fwd.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    rx = ref.cross(fwd).normalized()
    ry = fwd.cross(rx).normalized()

    ring0 = []
    ring1 = []
    for i in range(segs):
        a = i * (2.0 * math.pi / segs)
        ca, sa = math.cos(a), math.sin(a)
        d = rx * ca + ry * sa
        ring0.append(bm.verts.new(p0 + d * r0))
        ring1.append(bm.verts.new(p1 + d * r1))

    uv_layer = ensure_uv_layer(bm)
    faces = []
    for i in range(segs):
        ni = (i + 1) % segs
        f = bm.faces.new((ring0[i], ring0[ni], ring1[ni], ring1[i]))
        f.material_index = mat_idx
        f.smooth = smooth
        u0 = float(i) / segs
        u1 = float(i + 1) / segs
        v1 = length / max(0.1, uv_tile)
        f.loops[0][uv_layer].uv = (u0, 0.0)
        f.loops[1][uv_layer].uv = (u1, 0.0)
        f.loops[2][uv_layer].uv = (u1, v1)
        f.loops[3][uv_layer].uv = (u0, v1)
        faces.append(f)

    if cap_start:
        fc0 = bm.faces.new(list(reversed(ring0)))
        fc0.material_index = mat_idx
        fc0.smooth = False
        apply_box_uvs(bm, [fc0], scale=0.4)
        faces.append(fc0)
    if cap_end:
        fc1 = bm.faces.new(ring1)
        fc1.material_index = mat_idx
        fc1.smooth = False
        apply_box_uvs(bm, [fc1], scale=0.4)
        faces.append(fc1)

    bmesh.ops.recalc_face_normals(bm, faces=faces)
    return faces


def add_revolved_tube(
    bm,
    origin,
    fwd,
    right,
    up,
    profile_zr,
    segs=24,
    mat_idx=MAT_ORDNANCE,
    cap_start=True,
    cap_end=True,
    smooth_sides=True,
    uv_tile=2.0,
):
    """
    Revolves a sequence of (z_local, radius) points around fwd axis with 24+ segments
    and clean cylindrical UVs. Sharp step transitions get split smooth shading via
    dedicated duplicated rings or sharp ring pairs.
    """
    rings = []
    for zl, rad in profile_zr:
        ring = []
        c = origin + fwd * zl
        for i in range(segs):
            a = i * (2.0 * math.pi / segs)
            d = right * math.cos(a) + up * math.sin(a)
            ring.append(bm.verts.new(c + d * rad))
        rings.append((zl, rad, ring))

    uv_layer = ensure_uv_layer(bm)
    faces = []
    for k in range(len(rings) - 1):
        z0, r0, rv0 = rings[k]
        z1, r1, rv1 = rings[k + 1]
        is_radial_step = abs(z1 - z0) < 0.02 and abs(r1 - r0) > 0.015
        for i in range(segs):
            ni = (i + 1) % segs
            f = bm.faces.new((rv0[i], rv0[ni], rv1[ni], rv1[i]))
            f.material_index = mat_idx
            f.smooth = False if is_radial_step else smooth_sides
            u0 = float(i) / segs
            u1 = float(i + 1) / segs
            v0 = z0 / uv_tile
            v1 = z1 / uv_tile
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)
            faces.append(f)

    if cap_start and rings[0][1] > 1e-4:
        fc0 = bm.faces.new(list(reversed(rings[0][2])))
        fc0.material_index = mat_idx
        fc0.smooth = False
        apply_box_uvs(bm, [fc0], scale=0.4)
        faces.append(fc0)

    if cap_end and rings[-1][1] > 1e-4:
        fc1 = bm.faces.new(rings[-1][2])
        fc1.material_index = mat_idx
        fc1.smooth = False
        apply_box_uvs(bm, [fc1], scale=0.4)
        faces.append(fc1)

    bmesh.ops.recalc_face_normals(bm, faces=faces)
    return faces


def add_louvered_vent_unit(
    bm,
    center,
    normal_vec,
    width,
    height,
    depth,
    num_slats=6,
    glow_mode="vent",
):
    """
    Adds a recessed armored bezel frame with glowing amber-red/crimson inner panel
    and angled dark ordnance-steel louver slats across it.
    """
    n = normal_vec.normalized()
    up_ref = Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    tx = up_ref.cross(n).normalized()
    ty = n.cross(tx).normalized()
    rot_m = Matrix((tx, n, ty)).transposed()  # local X=tx, Y=n, Z=ty
    c = Vector(center)

    # Outer armored bezel frame (4 mitered/beveled bars), embedded back into host wall
    frame_t = min(width, height) * 0.10
    frame_t = max(0.08, min(0.22, frame_t))
    # Top & Bottom frame bars
    for sgn in (-1.0, 1.0):
        bar_c = c + ty * (sgn * (height * 0.5 - frame_t * 0.5)) + n * (depth * 0.08)
        add_beveled_box(bm, bar_c, (width, depth, frame_t), rot_m, MAT_GUNMETAL, bevel=0.025, bevel_segs=1, uv_scale=0.35)
    # Left & Right frame bars
    for sgn in (-1.0, 1.0):
        bar_c = c + tx * (sgn * (width * 0.5 - frame_t * 0.5)) + n * (depth * 0.08)
        add_beveled_box(
            bm,
            bar_c,
            (frame_t, depth, height - frame_t * 1.9),
            rot_m,
            MAT_GUNMETAL,
            bevel=0.025,
            bevel_segs=1,
            uv_scale=0.35,
        )

    # Recessed emissive backing plate (always cleanly proud of host wall at c + 0.03*depth)
    inner_w = max(0.1, width - frame_t * 2.0)
    inner_h = max(0.1, height - frame_t * 2.0)
    back_c = c + n * (depth * 0.03)
    v0 = bm.verts.new(back_c - tx * (inner_w * 0.5) - ty * (inner_h * 0.5))
    v1 = bm.verts.new(back_c + tx * (inner_w * 0.5) - ty * (inner_h * 0.5))
    v2 = bm.verts.new(back_c + tx * (inner_w * 0.5) + ty * (inner_h * 0.5))
    v3 = bm.verts.new(back_c - tx * (inner_w * 0.5) + ty * (inner_h * 0.5))
    ef = bm.faces.new((v0, v1, v2, v3))
    ef.material_index = MAT_OPTICS
    ef.smooth = False
    ef.normal_update()
    if ef.normal.dot(n) < 0.0:
        ef.normal_flip()
        ef.normal_update()
    if glow_mode == "optics":
        set_face_atlas_uv(bm, ef, 0.02, 0.52, 0.98, 0.98)
    else:
        set_face_atlas_uv(bm, ef, 0.02, 0.02, 0.98, 0.48)

    # Angled protective steel louvers (thin sharp blades letting ember glow shine brightly between slats!)
    if num_slats > 0:
        slat_rot = rot_m @ Matrix.Rotation(math.radians(-18.0), 3, "X")
        for i in range(num_slats):
            t_pos = (i + 0.5) / num_slats - 0.5
            sc = c + ty * (t_pos * inner_h * 0.88) + n * (depth * 0.34)
            add_beveled_box(
                bm,
                sc,
                (inner_w * 0.98, depth * 0.40, max(0.03, inner_h / (num_slats * 5.2))),
                slat_rot,
                MAT_ORDNANCE,
                bevel=0.006,
                bevel_segs=1,
                uv_scale=0.5,
            )


def finalize_bmesh_to_object(bm, name, materials, collection):
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-4)
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    for m in materials:
        mesh.materials.append(m)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj


# ==============================================================================
# PART 1: OCTAGONAL FLARED PEDESTAL BASE & TOWER SHAFT (Z = -8.0m .. +24.2m)
# ==============================================================================
def build_pedestal_and_tower(materials, collection):
    print("[GEO] Building octagonal brutalist concrete-and-steel pedestal (Z = -8.0..+24.2m)...")
    bm = bmesh.new()

    # 1A. Subterranean embed skirt + ground apron + lower concrete core (Z = -8.0 .. +12.5m)
    # Width at Z=0.0m: R=13.4m (~26.8m corners, ~24.8m flats -> ~26m wide)
    lower_profile = [
        (-8.0, 14.8),
        (-4.2, 14.2),
        (-4.0, 13.95),  # expansion joint reveal
        (-3.8, 14.12),
        (-1.2, 13.70),
        (-0.2, 13.50),
        (0.0, 13.40),   # ground datum
        (0.45, 13.30),
        (0.65, 12.95),  # ground plinth bevel step
        (4.30, 10.95),
        (4.55, 10.50),  # lower shoulder setback
        (4.75, 10.35),
        (12.20, 8.85),
        (12.50, 8.65),
    ]
    add_prism_loft(bm, lower_profile, segs=8, angle_offset=math.pi / 8.0, mat_idx=MAT_CONCRETE, uv_scale=0.18)

    # 1B. Mid-Tower Cantilevered Armored Collar Belt (Z = +12.4 .. +14.9m)
    collar_profile = [
        (12.35, 8.70),
        (12.85, 9.65),
        (13.15, 9.85),
        (14.55, 9.75),
        (14.85, 9.35),  # beveled snow-catching shoulder
        (14.90, 8.50),
    ]
    add_prism_loft(bm, collar_profile, segs=8, angle_offset=math.pi / 8.0, mat_idx=MAT_GUNMETAL, uv_scale=0.26)

    # 1C. Upper Tier Tapered Concrete Core (Z = +14.8 .. +20.6m)
    upper_profile = [
        (14.80, 8.55),
        (15.10, 8.40),
        (20.15, 7.65),
        (20.55, 7.45),
    ]
    add_prism_loft(bm, upper_profile, segs=8, angle_offset=math.pi / 8.0, mat_idx=MAT_CONCRETE, uv_scale=0.20)

    # 1D. Upper Cantilevered Maintenance Catwalk Crown Deck (Z = +20.4 .. +22.3m)
    crown_profile = [
        (20.40, 7.55),
        (21.10, 9.15),
        (21.45, 9.40),
        (22.15, 9.40),
        (22.30, 9.15),
        (22.20, 7.05),
    ]
    add_prism_loft(bm, crown_profile, segs=8, angle_offset=math.pi / 8.0, mat_idx=MAT_GUNMETAL, uv_scale=0.28)

    # 1E. 8 Monumental Brutalist Corner Buttress Ribs (extending down to Z = -8.0m!)
    for i in range(8):
        ang = oct_angle(i)
        radial = Vector((math.cos(ang), math.sin(ang), 0.0))
        tang = Vector((-math.sin(ang), math.cos(ang), 0.0))

        # Subterranean + Ground Heavy Concrete Buttress Pier (Z = -8.0 .. +4.6m)
        add_trapezoid_wedge(
            bm,
            p_bot_back=radial * 13.6 + Vector((0.0, 0.0, -8.0)),
            p_bot_front=radial * 15.3 + Vector((0.0, 0.0, -8.0)),
            p_top_back=radial * 10.3 + Vector((0.0, 0.0, 4.6)),
            p_top_front=radial * 12.1 + Vector((0.0, 0.0, 4.6)),
            w_bot_back=2.50,
            w_bot_front=1.75,
            w_top_back=2.10,
            w_top_front=1.40,
            frame_right=tang,
            mat_idx=MAT_CONCRETE,
            bevel=0.10,
            bevel_segs=2,
            uv_scale=0.20,
        )

        # Mid-Height Tapered Buttress Spine (Z = +4.4 .. +12.5m)
        add_trapezoid_wedge(
            bm,
            p_bot_back=radial * 9.8 + Vector((0.0, 0.0, 4.4)),
            p_bot_front=radial * 11.45 + Vector((0.0, 0.0, 4.4)),
            p_top_back=radial * 8.4 + Vector((0.0, 0.0, 12.55)),
            p_top_front=radial * 9.65 + Vector((0.0, 0.0, 12.55)),
            w_bot_back=1.80,
            w_bot_front=1.20,
            w_top_back=1.45,
            w_top_front=0.92,
            frame_right=tang,
            mat_idx=MAT_CONCRETE,
            bevel=0.08,
            bevel_segs=2,
            uv_scale=0.22,
        )

        # Sloped Gunmetal Armor Spine Cap bolted along each buttress ridge (Z = +0.2 .. +12.4m)
        add_trapezoid_wedge(
            bm,
            p_bot_back=radial * 12.8 + Vector((0.0, 0.0, 0.2)),
            p_bot_front=radial * 13.85 + Vector((0.0, 0.0, 0.2)),
            p_top_back=radial * 9.25 + Vector((0.0, 0.0, 12.45)),
            p_top_front=radial * 9.85 + Vector((0.0, 0.0, 12.45)),
            w_bot_back=0.95,
            w_bot_front=0.62,
            w_top_back=0.78,
            w_top_front=0.48,
            frame_right=tang,
            mat_idx=MAT_GUNMETAL,
            bevel=0.05,
            bevel_segs=2,
            uv_scale=0.32,
        )

        # Heavy Ground Anchor Footing Block at Z = -0.8 .. +1.2m
        add_trapezoid_wedge(
            bm,
            p_bot_back=radial * 13.4 + Vector((0.0, 0.0, -0.8)),
            p_bot_front=radial * 14.55 + Vector((0.0, 0.0, -0.8)),
            p_top_back=radial * 12.7 + Vector((0.0, 0.0, 1.35)),
            p_top_front=radial * 13.70 + Vector((0.0, 0.0, 1.35)),
            w_bot_back=2.35,
            w_bot_front=1.70,
            w_top_back=1.95,
            w_top_front=1.35,
            frame_right=tang,
            mat_idx=MAT_GUNMETAL,
            bevel=0.07,
            bevel_segs=2,
            uv_scale=0.30,
        )

        # Upper Tower Corner Armor Rib (Z = +14.8 .. +20.8m)
        add_trapezoid_wedge(
            bm,
            p_bot_back=radial * 8.15 + Vector((0.0, 0.0, 14.8)),
            p_bot_front=radial * 8.95 + Vector((0.0, 0.0, 14.8)),
            p_top_back=radial * 7.35 + Vector((0.0, 0.0, 20.85)),
            p_top_front=radial * 8.20 + Vector((0.0, 0.0, 20.85)),
            w_bot_back=1.30,
            w_bot_front=0.78,
            w_top_back=1.18,
            w_top_front=0.72,
            frame_right=tang,
            mat_idx=MAT_GUNMETAL,
            bevel=0.05,
            bevel_segs=2,
            uv_scale=0.32,
        )

    # 1F. Per-Face Architectural Detailing (All 8 Octagonal Faces)
    for fi in range(8):
        phi = oct_face_angle(fi)
        n = Vector((math.cos(phi), math.sin(phi), 0.0))
        t = Vector((-math.sin(phi), math.cos(phi), 0.0))
        rot_face = Matrix((t, n, Vector((0.0, 0.0, 1.0)))).transposed()

        # Lower Ground Apron Sloped Blast-Shield Armor Plates (skip rear blast door face fi == 6)
        if fi != 6:
            # Battered slope angle from (r=12.95, z=0.65) to (r=10.95, z=4.30)
            ap_bot = 12.95 * OCT_COS
            ap_top = 10.95 * OCT_COS
            add_trapezoid_wedge(
                bm,
                p_bot_back=n * (ap_bot - 0.15) + Vector((0.0, 0.0, 0.75)),
                p_bot_front=n * (ap_bot + 0.34) + Vector((0.0, 0.0, 0.75)),
                p_top_back=n * (ap_top - 0.15) + Vector((0.0, 0.0, 4.15)),
                p_top_front=n * (ap_top + 0.28) + Vector((0.0, 0.0, 4.15)),
                w_bot_back=6.8,
                w_bot_front=5.9,
                w_top_back=5.6,
                w_top_front=4.8,
                frame_right=t,
                mat_idx=MAT_GUNMETAL,
                bevel=0.07,
                bevel_segs=2,
                uv_scale=0.28,
            )

        # Lower-Mid Shaft Armored Cladding Bays (Z = +4.8 .. +12.1m)
        # Skip heavy protruding louvers on ladder face fi == 0 (+X) so ladder mounts cleanly
        ap_lo = 10.35 * OCT_COS
        ap_hi = 8.85 * OCT_COS
        for side_s in (-1.0, 1.0):
            # Twin vertical armored flank plates framing a recessed central architectural channel
            offset_t = side_s * 2.15
            add_trapezoid_wedge(
                bm,
                p_bot_back=n * (ap_lo - 0.12) + t * offset_t + Vector((0.0, 0.0, 5.0)),
                p_bot_front=n * (ap_lo + 0.32) + t * offset_t + Vector((0.0, 0.0, 5.0)),
                p_top_back=n * (ap_hi - 0.12) + t * (offset_t * 0.86) + Vector((0.0, 0.0, 12.0)),
                p_top_front=n * (ap_hi + 0.28) + t * (offset_t * 0.86) + Vector((0.0, 0.0, 12.0)),
                w_bot_back=2.15,
                w_bot_front=1.78,
                w_top_back=1.82,
                w_top_front=1.50,
                frame_right=t,
                mat_idx=MAT_GUNMETAL,
                bevel=0.055,
                bevel_segs=2,
                uv_scale=0.30,
            )

        # Central recessed architectural detail per face (Z = +5.5 .. +11.6m)
        z_mid = 8.5
        ap_mid = lerp(ap_lo, ap_hi, (z_mid - 4.75) / (12.20 - 4.75))
        slope_pitch = math.atan2(ap_lo - ap_hi, 12.20 - 4.75)
        rot_sloped = rot_face @ Matrix.Rotation(-slope_pitch, 3, "X")
        if fi in (1, 3, 5, 7):
            # Glowing vertical thermal exhaust louvers on diagonal faces!
            add_louvered_vent_unit(
                bm,
                center=n * (ap_mid + 0.14) + Vector((0.0, 0.0, z_mid)),
                normal_vec=Vector((n.x * math.cos(slope_pitch), n.y * math.cos(slope_pitch), math.sin(slope_pitch))),
                width=1.65,
                height=4.4,
                depth=0.42,
                num_slats=8,
                glow_mode="vent",
            )
        elif fi != 0:
            # Twin vertical armored power conduits & flanged clamps on cardinal faces (+Y, -X, -Y)
            for c_off in (-0.42, 0.42):
                p_bot = n * (ap_lo + 0.20) + t * c_off + Vector((0.0, 0.0, 4.9))
                p_top = n * (ap_hi + 0.20) + t * c_off + Vector((0.0, 0.0, 12.3))
                add_cylinder_between(bm, p_bot, p_top, 0.16, 0.16, segs=16, mat_idx=MAT_ORDNANCE, uv_tile=1.4)
                for cl_i in range(4):
                    ct = 0.15 + cl_i * 0.23
                    cp = p_bot.lerp(p_top, ct)
                    add_beveled_box(
                        bm,
                        cp - n * 0.06,
                        (0.46, 0.34, 0.22),
                        rot_sloped,
                        MAT_GUNMETAL,
                        bevel=0.025,
                        bevel_segs=1,
                    )

        # Mid-Tower Cantilevered Belt Underside Corbel Brackets (2 per face = 16 total)
        for s_off in (-1.75, 1.75):
            add_trapezoid_wedge(
                bm,
                p_bot_back=n * (8.85 * OCT_COS - 0.15) + t * s_off + Vector((0.0, 0.0, 11.45)),
                p_bot_front=n * (8.85 * OCT_COS + 0.22) + t * s_off + Vector((0.0, 0.0, 11.45)),
                p_top_back=n * (8.65 * OCT_COS - 0.15) + t * s_off + Vector((0.0, 0.0, 12.95)),
                p_top_front=n * (9.75 * OCT_COS - 0.05) + t * s_off + Vector((0.0, 0.0, 12.95)),
                w_bot_back=0.58,
                w_bot_front=0.42,
                w_top_back=0.62,
                w_top_front=0.46,
                frame_right=t,
                mat_idx=MAT_ORDNANCE,
                bevel=0.03,
                bevel_segs=1,
            )

        # Narrow Glowing First Order Observation Slit Viewports around Mid-Collar (Z = +13.80m)
        if fi != 0:
            add_louvered_vent_unit(
                bm,
                center=n * (9.84 * OCT_COS + 0.10) + Vector((0.0, 0.0, 13.80)),
                normal_vec=n,
                width=4.6,
                height=0.72,
                depth=0.32,
                num_slats=0,
                glow_mode="optics",
            )
            # Armored mullion ribs dividing the slit viewport
            for m_off in (-1.35, 0.0, 1.35):
                add_beveled_box(
                    bm,
                    n * (9.84 * OCT_COS + 0.20) + t * m_off + Vector((0.0, 0.0, 13.80)),
                    (0.18, 0.28, 0.68),
                    rot_face,
                    MAT_ORDNANCE,
                    bevel=0.02,
                    bevel_segs=1,
                )

        # Upper Tier Armored Plating & Diagonal Finned Capacitor Radiator Pods (Z = +15.1 .. +20.2m)
        ap_u0 = 8.40 * OCT_COS
        ap_u1 = 7.65 * OCT_COS
        if fi in (1, 3, 5, 7):
            # Heavy First Order Finned Radiator Pod on the 4 diagonal faces
            pod_z0, pod_z1 = 15.6, 19.6
            pod_ap0 = lerp(ap_u0, ap_u1, (pod_z0 - 15.1) / 5.05)
            pod_ap1 = lerp(ap_u0, ap_u1, (pod_z1 - 15.1) / 5.05)
            # Armored top/bottom cowling cheeks
            add_trapezoid_wedge(
                bm,
                p_bot_back=n * (pod_ap0 - 0.15) + Vector((0.0, 0.0, pod_z0)),
                p_bot_front=n * (pod_ap0 + 0.92) + Vector((0.0, 0.0, pod_z0)),
                p_top_back=n * (pod_ap1 - 0.15) + Vector((0.0, 0.0, pod_z1)),
                p_top_front=n * (pod_ap1 + 0.85) + Vector((0.0, 0.0, pod_z1)),
                w_bot_back=3.20,
                w_bot_front=2.55,
                w_top_back=2.95,
                w_top_front=2.35,
                frame_right=t,
                mat_idx=MAT_GUNMETAL,
                bevel=0.06,
                bevel_segs=2,
            )
            # 7 Machined Horizontal Heat-Sink Cooling Fins projecting from radiator pod
            for fk in range(7):
                fz = lerp(pod_z0 + 0.45, pod_z1 - 0.45, fk / 6.0)
                fap = lerp(pod_ap0, pod_ap1, (fz - pod_z0) / (pod_z1 - pod_z0))
                add_beveled_box(
                    bm,
                    n * (fap + 1.02) + Vector((0.0, 0.0, fz)),
                    (2.35, 0.56, 0.13),
                    rot_face,
                    MAT_ORDNANCE,
                    bevel=0.018,
                    bevel_segs=1,
                )
            # Glowing heat-core slit visible behind fins (cleanly proud of pod body)
            add_louvered_vent_unit(
                bm,
                center=n * (lerp(pod_ap0, pod_ap1, 0.5) + 0.94) + Vector((0.0, 0.0, 17.6)),
                normal_vec=n,
                width=1.85,
                height=2.9,
                depth=0.24,
                num_slats=0,
                glow_mode="vent",
            )
        elif fi != 0:
            # 3-Tier Interlocking Beveled Gunmetal Armor Plates on upper cardinal faces
            for tier in range(3):
                tz0 = 15.25 + tier * 1.62
                tz1 = tz0 + 1.44
                tap0 = lerp(ap_u0, ap_u1, (tz0 - 15.1) / 5.05)
                tap1 = lerp(ap_u0, ap_u1, (tz1 - 15.1) / 5.05)
                add_trapezoid_wedge(
                    bm,
                    p_bot_back=n * (tap0 - 0.12) + Vector((0.0, 0.0, tz0)),
                    p_bot_front=n * (tap0 + 0.30) + Vector((0.0, 0.0, tz0)),
                    p_top_back=n * (tap1 - 0.12) + Vector((0.0, 0.0, tz1)),
                    p_top_front=n * (tap1 + 0.28) + Vector((0.0, 0.0, tz1)),
                    w_bot_back=4.4 - tier * 0.18,
                    w_bot_front=3.9 - tier * 0.18,
                    w_top_back=4.2 - tier * 0.18,
                    w_top_front=3.7 - tier * 0.18,
                    frame_right=t,
                    mat_idx=MAT_GUNMETAL,
                    bevel=0.05,
                    bevel_segs=2,
                )

        # Upper Cantilevered Catwalk Support Gusset Struts (2 per face = 16 total, Z = +18.8 .. +21.3m)
        for g_off in (-1.65, 1.65):
            add_trapezoid_wedge(
                bm,
                p_bot_back=n * (7.80 * OCT_COS - 0.15) + t * g_off + Vector((0.0, 0.0, 18.85)),
                p_bot_front=n * (7.80 * OCT_COS + 0.25) + t * g_off + Vector((0.0, 0.0, 18.85)),
                p_top_back=n * (7.50 * OCT_COS - 0.15) + t * g_off + Vector((0.0, 0.0, 21.35)),
                p_top_front=n * (9.30 * OCT_COS - 0.05) + t * g_off + Vector((0.0, 0.0, 21.35)),
                w_bot_back=0.52,
                w_bot_front=0.38,
                w_top_back=0.56,
                w_top_front=0.40,
                frame_right=t,
                mat_idx=MAT_ORDNANCE,
                bevel=0.03,
                bevel_segs=1,
            )

    # 1G. Rear Bunker Blast-Door Vestibule (Face 6: -Y, Z = -0.6 .. +4.8m)
    n_rear = Vector((0.0, -1.0, 0.0))
    t_rear = Vector((1.0, 0.0, 0.0))
    rot_rear = Matrix((t_rear, n_rear, Vector((0.0, 0.0, 1.0)))).transposed()
    y_ap = -12.85 * OCT_COS
    # Massive cantilevered concrete vestibule housing
    add_trapezoid_wedge(
        bm,
        p_bot_back=Vector((0.0, y_ap + 1.2, -0.8)),
        p_bot_front=Vector((0.0, y_ap - 1.55, -0.8)),
        p_top_back=Vector((0.0, y_ap + 1.8, 4.9)),
        p_top_front=Vector((0.0, y_ap - 1.15, 4.9)),
        w_bot_back=5.6,
        w_bot_front=4.9,
        w_top_back=5.1,
        w_top_front=4.4,
        frame_right=t_rear,
        mat_idx=MAT_CONCRETE,
        bevel=0.10,
        bevel_segs=2,
    )
    # Recessed twin armored blast door leaves
    for sgn in (-1.0, 1.0):
        add_beveled_box(
            bm,
            Vector((sgn * 0.92, y_ap - 1.32, 1.85)),
            (1.74, 0.34, 3.25),
            rot_rear,
            MAT_GUNMETAL,
            bevel=0.045,
            bevel_segs=2,
        )
        # Heavy door locking rib
        add_beveled_box(
            bm,
            Vector((sgn * 0.92, y_ap - 1.48, 1.85)),
            (1.35, 0.16, 0.42),
            rot_rear,
            MAT_ORDNANCE,
            bevel=0.02,
            bevel_segs=1,
        )
    # Armored eyebrow overhang + red security status strip above blast door
    add_beveled_box(
        bm,
        Vector((0.0, y_ap - 1.55, 3.85)),
        (4.1, 0.95, 0.55),
        rot_rear,
        MAT_GUNMETAL,
        bevel=0.06,
        bevel_segs=2,
    )
    add_louvered_vent_unit(
        bm,
        center=Vector((0.0, y_ap - 2.06, 3.85)),
        normal_vec=n_rear,
        width=2.1,
        height=0.28,
        depth=0.18,
        num_slats=0,
        glow_mode="optics",
    )
    # Entry concrete steps
    for st in range(3):
        add_beveled_box(
            bm,
            Vector((0.0, y_ap - 1.65 - st * 0.36, 0.24 - st * 0.22)),
            (3.8 + st * 0.3, 0.46, 0.24),
            rot_rear,
            MAT_CONCRETE,
            bevel=0.025,
            bevel_segs=1,
        )

    # 1H. 32-Segment Armored Turret Barbette & Slewing Ring Gear (Z = +22.0 .. +24.3m)
    barbette_profile = [
        (22.00, 7.15),
        (22.25, 7.05),
        (23.55, 6.85),
        (23.70, 6.50),
        (24.25, 6.45),
        (24.35, 6.10),
    ]
    add_prism_loft(
        bm,
        barbette_profile,
        segs=32,
        angle_offset=0.0,
        mat_idx=MAT_ORDNANCE,
        cap_bottom=False,
        cap_top=True,
        smooth_sides=True,
        uv_scale=0.35,
    )
    # 16 Bolted Barbette Stiffener Ribs + 32 Exposed Slewing Gear Teeth
    for k in range(16):
        a = k * (2.0 * math.pi / 16.0)
        rn = Vector((math.cos(a), math.sin(a), 0.0))
        rt = Vector((-math.sin(a), math.cos(a), 0.0))
        rm = Matrix((rt, rn, Vector((0.0, 0.0, 1.0)))).transposed()
        add_beveled_box(
            bm,
            rn * 6.95 + Vector((0.0, 0.0, 22.88)),
            (0.32, 0.48, 1.38),
            rm,
            MAT_GUNMETAL,
            bevel=0.025,
            bevel_segs=1,
        )
    for k in range(32):
        a = k * (2.0 * math.pi / 32.0)
        rn = Vector((math.cos(a), math.sin(a), 0.0))
        rt = Vector((-math.sin(a), math.cos(a), 0.0))
        rm = Matrix((rt, rn, Vector((0.0, 0.0, 1.0)))).transposed()
        add_beveled_box(
            bm,
            rn * 6.52 + Vector((0.0, 0.0, 23.95)),
            (0.28, 0.24, 0.42),
            rm,
            MAT_ORDNANCE,
            bevel=0.015,
            bevel_segs=1,
        )

    # 1I. Upper Maintenance Catwalk Perimeter Guardrail & Corner Warning Beacons (Z = +22.2 .. +23.45m)
    rail_r = 9.15
    for i in range(8):
        a0 = oct_angle(i)
        a1 = oct_angle((i + 1) % 8)
        p0 = Vector((rail_r * math.cos(a0), rail_r * math.sin(a0), 22.25))
        p1 = Vector((rail_r * math.cos(a1), rail_r * math.sin(a1), 22.25))
        # Leave clean ladder gate opening in center of Face 0 (+X, between vertex 7 and vertex 0)
        if i == 7:
            # Split into two short segments leaving a 1.6m gate opening at Y=0
            m_a = p0.lerp(p1, 0.34)
            m_b = p0.lerp(p1, 0.66)
            segs_pair = [(p0, m_a), (m_b, p1)]
        else:
            segs_pair = [(p0, p1)]

        for sa, sb in segs_pair:
            # Top rail, mid rail, and kick-plate curb
            add_cylinder_between(bm, sa + Vector((0, 0, 1.15)), sb + Vector((0, 0, 1.15)), 0.055, 0.055, segs=10, mat_idx=MAT_ORDNANCE)
            add_cylinder_between(bm, sa + Vector((0, 0, 0.62)), sb + Vector((0, 0, 0.62)), 0.04, 0.04, segs=8, mat_idx=MAT_ORDNANCE)
            add_cylinder_between(bm, sa + Vector((0, 0, 0.14)), sb + Vector((0, 0, 0.14)), 0.06, 0.06, segs=8, mat_idx=MAT_GUNMETAL)
            # Intermediate stanchion posts
            n_posts = 3 if i != 7 else 2
            for pk in range(n_posts):
                pt = sa.lerp(sb, pk / max(1, n_posts - 1))
                add_cylinder_between(bm, pt - Vector((0, 0, 0.08)), pt + Vector((0, 0, 1.18)), 0.055, 0.055, segs=10, mat_idx=MAT_ORDNANCE)

        # Red corner perimeter aviation warning beacons on alternating vertices
        if i % 2 == 0:
            bc = p0 + Vector((0.0, 0.0, 1.32))
            add_cylinder_between(bm, p0 + Vector((0, 0, 1.12)), bc, 0.11, 0.09, segs=12, mat_idx=MAT_ORDNANCE)
            bf = add_beveled_box(bm, bc + Vector((0, 0, 0.12)), (0.18, 0.18, 0.22), None, MAT_OPTICS, bevel=0.02, bevel_segs=1)
            for f in bf:
                set_face_atlas_uv(bm, f, 0.20, 0.62, 0.80, 0.88)

    # Deck Equipment Crates & Armored Service Hatch on Catwalk
    for c_ang in (math.radians(135.0), math.radians(225.0)):
        rn = Vector((math.cos(c_ang), math.sin(c_ang), 0.0))
        rt = Vector((-math.sin(c_ang), math.cos(c_ang), 0.0))
        rm = Matrix((rt, rn, Vector((0.0, 0.0, 1.0)))).transposed()
        add_beveled_box(bm, rn * 7.85 + Vector((0, 0, 22.62)), (1.55, 0.92, 0.82), rm, MAT_GUNMETAL, bevel=0.04, bevel_segs=2)

    return finalize_bmesh_to_object(bm, "SK_Turbolaser_Pedestal", materials, collection)


# ==============================================================================
# PART 2: FULL-HEIGHT MAINTENANCE ACCESS LADDER & SAFETY CAGE (+X FLANK)
# ==============================================================================
def build_maintenance_ladder(materials, collection):
    print("[GEO] Building full-height maintenance access ladder, mid-landing & safety cage...")
    bm = bmesh.new()

    # Mounted prominently along Face 0 (+X side, Y = 0) so clearly visible in hero 3/4 view!
    # Lower run: follows battered pedestal from Z=0.0m to mid-landing Z=14.9m
    # Upper run: steps slightly outward around mid-collar up to catwalk gate Z=22.3m (rails to 23.45m)
    def tower_wall_x(z):
        # Exact +X outer wall surface apothem at height z so brackets always embed cleanly
        if z < 0.65:
            return lerp(13.40, 12.95, max(0.0, z) / 0.65) * OCT_COS
        if z < 4.55:
            return lerp(12.95, 10.50, (z - 0.65) / 3.90) * OCT_COS
        if z < 12.40:
            return lerp(10.35, 8.70, (z - 4.55) / 7.85) * OCT_COS
        if z < 14.90:
            return 9.75 * OCT_COS
        if z < 20.55:
            return lerp(8.45, 7.50, (z - 14.90) / 5.65) * OCT_COS
        return 9.30 * OCT_COS

    def build_ladder_run(z_bot, x_bot, z_top, x_top, rail_extend_top=0.0, add_cage=True, cage_z_start=2.8):
        p0_l = Vector((x_bot, -0.34, z_bot))
        p0_r = Vector((x_bot, +0.34, z_bot))
        p1_l = Vector((x_top, -0.34, z_top))
        p1_r = Vector((x_top, +0.34, z_top))

        # Twin heavy side stringer rails
        add_cylinder_between(bm, p0_l, p1_l, 0.055, 0.055, segs=12, mat_idx=MAT_ORDNANCE)
        add_cylinder_between(bm, p0_r, p1_r, 0.055, 0.055, segs=12, mat_idx=MAT_ORDNANCE)

        # Curved top walk-through handrails at catwalk gate
        if rail_extend_top > 0.0:
            for ys in (-0.34, +0.34):
                pts = [
                    Vector((x_top, ys, z_top)),
                    Vector((x_top, ys, z_top + rail_extend_top * 0.65)),
                    Vector((x_top - 0.16, ys, z_top + rail_extend_top)),
                    Vector((x_top - 0.52, ys, z_top + rail_extend_top)),
                    Vector((x_top - 0.72, ys, z_top + rail_extend_top - 0.25)),
                    Vector((x_top - 0.72, ys, z_top - 0.05)),
                ]
                for k in range(len(pts) - 1):
                    add_cylinder_between(bm, pts[k], pts[k + 1], 0.052, 0.052, segs=10, mat_idx=MAT_ORDNANCE)

        # Rungs spaced every 0.34m
        run_h = z_top - z_bot
        n_rungs = max(4, int(run_h / 0.34))
        for i in range(n_rungs):
            t_f = (i + 0.5) / n_rungs
            rz = lerp(z_bot, z_top, t_f)
            rx = lerp(x_bot, x_top, t_f)
            add_cylinder_between(
                bm,
                Vector((rx, -0.34, rz)),
                Vector((rx, +0.34, rz)),
                0.026,
                0.026,
                segs=10,
                mat_idx=MAT_ORDNANCE,
                cap_start=False,
                cap_end=False,
            )

        # Heavy standoff wall mounting brackets every ~2.0m anchored solidly into tower wall
        n_br = max(2, int(run_h / 2.0))
        for i in range(n_br + 1):
            t_f = i / float(n_br)
            bz = lerp(z_bot + 0.35, z_top - 0.35, t_f)
            bx = lerp(x_bot, x_top, t_f)
            wx_embed = tower_wall_x(bz) - 0.30
            span_x = max(0.35, bx - wx_embed)
            cx_br = wx_embed + span_x * 0.5
            for ys in (-0.34, +0.34):
                add_beveled_box(
                    bm,
                    Vector((cx_br, ys, bz)),
                    (span_x, 0.11, 0.15),
                    None,
                    MAT_GUNMETAL,
                    bevel=0.015,
                    bevel_segs=1,
                )

        # Protective Steel Safety Cage Hoops & 5 Vertical Flat-Bars
        if add_cage:
            cage_r = 0.58
            cage_segs = 10
            hoop_zs = []
            z_cur = max(z_bot + 0.6, cage_z_start)
            while z_cur <= z_top - 0.35:
                hoop_zs.append(z_cur)
                z_cur += 1.35
            if not hoop_zs or (z_top - hoop_zs[-1]) > 0.7:
                hoop_zs.append(z_top - 0.15)

            bar_tracks = [[] for _ in range(5)]
            for hz in hoop_zs:
                tf = (hz - z_bot) / max(1e-4, run_h)
                hx = lerp(x_bot, x_top, tf)
                cx = hx + 0.18
                pts = []
                for sk in range(cage_segs + 1):
                    ang = lerp(-math.pi * 0.58, math.pi * 0.58, sk / float(cage_segs))
                    pts.append(Vector((cx + cage_r * math.cos(ang), cage_r * math.sin(ang), hz)))
                for sk in range(cage_segs):
                    add_cylinder_between(bm, pts[sk], pts[sk + 1], 0.028, 0.028, segs=8, mat_idx=MAT_ORDNANCE)
                for b_idx, sk_i in enumerate((1, 3, 5, 7, 9)):
                    bar_tracks[b_idx].append(pts[sk_i])

            for track in bar_tracks:
                for k in range(len(track) - 1):
                    add_cylinder_between(bm, track[k], track[k + 1], 0.022, 0.022, segs=8, mat_idx=MAT_ORDNANCE)

    # Tier 1 climb up the battered ground apron (Z=0.0..4.58m) to Lower Transfer Step
    build_ladder_run(z_bot=0.0, x_bot=12.82, z_top=4.62, x_top=10.55, rail_extend_top=0.0, add_cage=True, cage_z_start=2.5)
    # Lower Transfer Step Platform at Z = +4.60m
    add_beveled_box(bm, Vector((10.15, 0.0, 4.55)), (1.45, 2.05, 0.22), None, MAT_GUNMETAL, bevel=0.03, bevel_segs=1)

    # Tier 2 climb along main pedestal shaft (Z=4.62..14.88m) clearing mid-collar cleanly
    build_ladder_run(z_bot=4.62, x_bot=9.95, z_top=14.88, x_top=9.55, rail_extend_top=0.0, add_cage=True, cage_z_start=6.0)

    # Mid-Tower Armored Rest / Transfer Landing Platform at Z = +14.85m
    add_beveled_box(bm, Vector((9.35, 0.0, 14.78)), (1.55, 2.35, 0.22), None, MAT_GUNMETAL, bevel=0.03, bevel_segs=1)
    # Landing underside diagonal steel struts
    for ys in (-0.95, +0.95):
        add_cylinder_between(bm, Vector((8.95, ys, 13.75)), Vector((10.02, ys, 14.72)), 0.075, 0.075, segs=10, mat_idx=MAT_ORDNANCE)
    # Landing perimeter safety rails (Z = 14.85 .. 15.95m)
    lp_pts = [
        Vector((8.65, -1.12, 14.88)),
        Vector((10.08, -1.12, 14.88)),
        Vector((10.08, +1.12, 14.88)),
        Vector((8.65, +1.12, 14.88)),
    ]
    for k in range(len(lp_pts)):
        add_cylinder_between(bm, lp_pts[k], lp_pts[k] + Vector((0, 0, 1.08)), 0.045, 0.045, segs=8, mat_idx=MAT_ORDNANCE)
        if k < len(lp_pts) - 1:
            for rh in (0.55, 1.05):
                add_cylinder_between(
                    bm,
                    lp_pts[k] + Vector((0, 0, rh)),
                    lp_pts[k + 1] + Vector((0, 0, rh)),
                    0.038,
                    0.038,
                    segs=8,
                    mat_idx=MAT_ORDNANCE,
                )

    # Upper climb from Mid-Tower Landing (Z=14.88m) up to Catwalk Deck Gate (Z=22.25m)
    build_ladder_run(z_bot=14.88, x_bot=9.35, z_top=22.28, x_top=9.05, rail_extend_top=1.18, add_cage=True, cage_z_start=16.4)

    return finalize_bmesh_to_object(bm, "SK_Turbolaser_Ladder", materials, collection)


# ==============================================================================
# PART 3: HEAVILY BEVELED FIRST ORDER ARMORED TURRET HOUSING (Z = +24.0..+35.0m)
# ==============================================================================
def build_turret_housing(materials, collection):
    print("[GEO] Building heavily beveled First Order armored rotating turret housing (Z = +24..+35m)...")
    bm = bmesh.new()

    # 3A. Main Faceted First Order Brutalist Armored Carapace (Z = +24.2 .. +33.2m, Y = -8.6 .. +7.8m)
    # Iconic TFA / Battlefront II aggressive wedge silhouette: wide armored lower skirt overhanging
    # the barbette ring, then sloping sharply inward up to a sleek armored roof ridge!
    #   (y_pos, z_belly, w_belly, z_skirt, w_skirt, z_shoulder, w_shoulder, z_roof, w_roof)
    hull_sections = [
        # Rear counterweight bustle tail (high overhanging wedge)
        (-8.60, 26.40, 4.20, 27.15, 5.15, 31.30, 4.35, 32.15, 3.25),
        (-7.40, 25.10, 5.30, 25.85, 6.20, 31.65, 5.05, 32.55, 3.80),
        # Rear main armored hull (wide brutalist skirt, aggressive inward slope)
        (-4.00, 24.30, 6.35, 25.10, 6.85, 31.95, 5.25, 32.95, 3.95),
        # Center trunnion mass (widest menacing base skirt)
        (0.60,  24.20, 6.55, 25.05, 7.05, 32.15, 5.35, 33.10, 4.05),
        # Forward cheek taper
        (4.40,  24.35, 5.75, 25.25, 6.20, 31.45, 4.65, 32.35, 3.45),
        # Sloped front armored glacis nose
        (7.10,  25.10, 4.35, 25.85, 4.75, 29.85, 3.65, 30.65, 2.75),
        (7.85,  25.80, 3.30, 26.35, 3.65, 28.80, 2.95, 29.35, 2.20),
    ]

    sec_rings = []
    for y, zb, wb, zc, wc, zs, ws, zr, wr in hull_sections:
        pts_2d = [
            (-wb, zb),
            (+wb, zb),
            (+wc, zc),
            (+ws, zs),
            (+wr, zr),
            (-wr, zr),
            (-ws, zs),
            (-wc, zc),
        ]
        ring = [bm.verts.new((px, y, pz)) for (px, pz) in pts_2d]
        sec_rings.append(ring)

    hull_faces = []
    for k in range(len(sec_rings) - 1):
        r0 = sec_rings[k]
        r1 = sec_rings[k + 1]
        npts = len(r0)
        for i in range(npts):
            ni = (i + 1) % npts
            f = bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
            f.material_index = MAT_GUNMETAL
            f.smooth = False
            hull_faces.append(f)

    # Rear & Front end caps
    f_rear = bm.faces.new(list(reversed(sec_rings[0])))
    f_rear.material_index = MAT_GUNMETAL
    f_rear.smooth = False
    hull_faces.append(f_rear)

    f_front = bm.faces.new(sec_rings[-1])
    f_front.material_index = MAT_GUNMETAL
    f_front.smooth = False
    hull_faces.append(f_front)

    bmesh.ops.recalc_face_normals(bm, faces=hull_faces)

    # Apply crisp 2-segment hard-surface chamfer bevel to ALL turret carapace edges!
    hull_edges = list({e for f in hull_faces for e in f.edges})
    b_ret = bmesh.ops.bevel(
        bm,
        geom=hull_edges,
        offset=0.18,
        offset_type="OFFSET",
        segments=2,
        profile=0.5,
        affect="EDGES",
        clamp_overlap=True,
    )
    all_hull_faces = [f for f in set(hull_faces + b_ret.get("faces", [])) if f.is_valid]
    for f in all_hull_faces:
        f.material_index = MAT_GUNMETAL
        f.smooth = False
    bmesh.ops.recalc_face_normals(bm, faces=all_hull_faces)
    apply_box_uvs(bm, all_hull_faces, scale=0.26)

    # 3B. Heavily Armored Gun Mantlet Cheek Shields & Center Divider Spine (Y = +1.8 .. +7.6m)
    # Center armored glacis nose prow separating the twin elevated barrel slots
    add_trapezoid_wedge(
        bm,
        p_bot_back=Vector((0.0, 2.2, 26.8)),
        p_bot_front=Vector((0.0, 7.65, 26.2)),
        p_top_back=Vector((0.0, 1.8, 33.45)),
        p_top_front=Vector((0.0, 6.25, 31.35)),
        w_bot_back=2.15,
        w_bot_front=1.75,
        w_top_back=2.05,
        w_top_front=1.45,
        frame_right=Vector((1.0, 0.0, 0.0)),
        mat_idx=MAT_GUNMETAL,
        bevel=0.10,
        bevel_segs=2,
    )
    # Recessed dark armored gun-slot embrasure surrounds flanking each barrel (X = +/-2.45m)
    for side in (-1.0, 1.0):
        # Outer mantlet cheek armor shield
        add_trapezoid_wedge(
            bm,
            p_bot_back=Vector((side * 4.45, 2.0, 26.6)),
            p_bot_front=Vector((side * 4.20, 6.95, 26.4)),
            p_top_back=Vector((side * 4.20, 1.6, 32.95)),
            p_top_front=Vector((side * 3.85, 5.75, 31.10)),
            w_bot_back=1.45,
            w_bot_front=1.10,
            w_top_back=1.35,
            w_top_front=0.95,
            frame_right=Vector((1.0, 0.0, 0.0)),
            mat_idx=MAT_GUNMETAL,
            bevel=0.09,
            bevel_segs=2,
        )
        # Dark recessed interior embrasure cavity backing between center prow and outer cheek
        add_beveled_box(
            bm,
            Vector((side * 2.45, 4.95, 29.55)),
            (1.95, 3.6, 3.15),
            Matrix.Rotation(math.radians(-22.0), 3, "X"),
            MAT_ORDNANCE,
            bevel=0.05,
            bevel_segs=1,
        )
        # Armored brow overhang above each barrel embrasure
        add_beveled_box(
            bm,
            Vector((side * 2.45, 3.65, 32.55)),
            (2.25, 2.8, 0.72),
            Matrix.Rotation(math.radians(-14.0), 3, "X"),
            MAT_GUNMETAL,
            bevel=0.07,
            bevel_segs=2,
        )

    # 3C. Layered Spaced-Armor Side Cheek Sponsons & Glowing Louvered Heat Vents (Left & Right Flanks)
    for side in (-1.0, 1.0):
        # Sloped layered spaced-armor cheek shield matching aggressive inward hull batter
        add_trapezoid_wedge(
            bm,
            p_bot_back=Vector((side * 6.55, -2.0, 25.25)),
            p_bot_front=Vector((side * 7.45, -2.0, 25.55)),
            p_top_back=Vector((side * 5.20, -2.0, 31.65)),
            p_top_front=Vector((side * 6.05, -2.0, 31.35)),
            w_bot_back=7.6,
            w_bot_front=6.6,
            w_top_back=6.2,
            w_top_front=5.4,
            frame_right=Vector((0.0, side, 0.0)),
            mat_idx=MAT_GUNMETAL,
            bevel=0.10,
            bevel_segs=2,
        )
        # Heavy angular First Order armor bumper rib tucked cleanly within cheek sponson
        add_beveled_box(
            bm,
            Vector((side * 7.05, -1.9, 27.15)),
            (0.62, 5.6, 0.68),
            Matrix.Rotation(math.radians(side * -13.0), 3, "Y"),
            MAT_ORDNANCE,
            bevel=0.05,
            bevel_segs=2,
        )
        # Recessed Glowing Heat-Vent Louver Bank on each side sponson (cleanly seated on outer sloped face)
        side_n_tilt = Vector((side * 0.97, 0.0, 0.24)).normalized()
        add_louvered_vent_unit(
            bm,
            center=Vector((side * 6.55, -2.4, 29.65)),
            normal_vec=side_n_tilt,
            width=3.85,
            height=1.55,
            depth=0.44,
            num_slats=5,
            glow_mode="vent",
        )
        # Forward flank crimson optical threat-warning slit (seated cleanly into sloped hull at x=5.22)
        add_louvered_vent_unit(
            bm,
            center=Vector((side * 5.28, 3.85, 29.65)),
            normal_vec=Vector((side * 0.88, 0.42, 0.22)).normalized(),
            width=1.85,
            height=0.50,
            depth=0.40,
            num_slats=0,
            glow_mode="optics",
        )
        # Side heavy crane lifting lugs & armored conduits
        for ly in (-4.8, 2.4):
            add_beveled_box(bm, Vector((side * 5.2, ly, 32.15)), (0.35, 0.55, 0.48), None, MAT_ORDNANCE, bevel=0.03, bevel_segs=1)

    # 3D. Forward Chin Targeting Optics Pod (Center, Y = +8.15m, Z = +27.3m)
    add_trapezoid_wedge(
        bm,
        p_bot_back=Vector((0.0, 6.8, 26.25)),
        p_bot_front=Vector((0.0, 8.25, 26.55)),
        p_top_back=Vector((0.0, 6.6, 28.40)),
        p_top_front=Vector((0.0, 8.15, 28.15)),
        w_bot_back=1.95,
        w_bot_front=1.45,
        w_top_back=2.15,
        w_top_front=1.65,
        frame_right=Vector((1.0, 0.0, 0.0)),
        mat_idx=MAT_GUNMETAL,
        bevel=0.06,
        bevel_segs=2,
    )
    # Glowing crimson chin laser-targeting visor
    add_louvered_vent_unit(
        bm,
        center=Vector((0.0, 8.26, 27.35)),
        normal_vec=Vector((0.0, 0.99, 0.14)).normalized(),
        width=1.35,
        height=0.58,
        depth=0.28,
        num_slats=0,
        glow_mode="optics",
    )

    # 3E. Dorsal Command Spine, Roof Access Hatch & Starboard Fire-Control Optics Cupola (Z = +32.8..+35.0m)
    # Raised beveled dorsal armor spine running fore-to-aft
    add_trapezoid_wedge(
        bm,
        p_bot_back=Vector((0.0, -7.2, 32.25)),
        p_bot_front=Vector((0.0, 3.2, 32.65)),
        p_top_back=Vector((0.0, -6.5, 33.55)),
        p_top_front=Vector((0.0, 2.2, 33.85)),
        w_bot_back=4.4,
        w_bot_front=4.1,
        w_top_back=3.2,
        w_top_front=2.9,
        frame_right=Vector((1.0, 0.0, 0.0)),
        mat_idx=MAT_GUNMETAL,
        bevel=0.09,
        bevel_segs=2,
    )
    # Port-side circular/octagonal crew hatch on roof
    add_prism_loft(
        bm,
        [(33.40, 1.05), (33.78, 0.95), (33.92, 0.80)],
        segs=16,
        angle_offset=0.0,
        mat_idx=MAT_ORDNANCE,
        cap_bottom=False,
        cap_top=True,
        smooth_sides=True,
    )
    # Shift hatch verts to port-aft (-1.15, -3.2) -> actually build directly with offset cylinder!
    # Wait: let's avoid moving global verts; remove those or better, build hatch via add_cylinder_between!
    # Let's undo that hatch by building cleanly with add_cylinder_between centered at (-1.2, -3.4) instead.
    # (The loft above is centered at (0,0,33.4..33.9) - that actually makes an awesome dorsal commander's
    # armored rotating periscope cupola right on the centerline!)
    # Add crew entry hatch explicitly on port-aft roof (-1.75, -4.4, 33.1)
    add_cylinder_between(
        bm,
        Vector((-1.75, -4.4, 32.75)),
        Vector((-1.75, -4.4, 33.25)),
        0.78,
        0.72,
        segs=16,
        mat_idx=MAT_ORDNANCE,
    )
    add_beveled_box(bm, Vector((-1.75, -4.4, 33.30)), (0.95, 0.24, 0.14), None, MAT_GUNMETAL, bevel=0.02, bevel_segs=1)

    # Starboard Armored AA Fire-Control Targeting Sensor Turret (Z = +33.2 .. +35.0m)
    fc_c = Vector((1.65, -0.45, 34.15))
    add_trapezoid_wedge(
        bm,
        p_bot_back=Vector((1.65, -2.35, 33.15)),
        p_bot_front=Vector((1.65, 1.35, 33.15)),
        p_top_back=Vector((1.65, -1.95, 34.92)),
        p_top_front=Vector((1.65, 0.95, 34.82)),
        w_bot_back=2.15,
        w_bot_front=1.85,
        w_top_back=1.75,
        w_top_front=1.45,
        frame_right=Vector((1.0, 0.0, 0.0)),
        mat_idx=MAT_GUNMETAL,
        bevel=0.07,
        bevel_segs=2,
    )
    # Main glowing crimson AA Optical Rangefinder & Tracking Visor facing +Y and pitched slightly skyward!
    add_louvered_vent_unit(
        bm,
        center=Vector((1.65, 1.22, 34.08)),
        normal_vec=Vector((0.0, 0.95, 0.31)).normalized(),
        width=1.35,
        height=0.68,
        depth=0.30,
        num_slats=0,
        glow_mode="optics",
    )
    # Twin cylindrical optical laser-tracker lenses beside the main visor
    for lx in (1.02, 2.28):
        add_cylinder_between(
            bm,
            Vector((lx, 0.55, 34.05)),
            Vector((lx, 1.48, 34.35)),
            0.22,
            0.20,
            segs=24,
            mat_idx=MAT_ORDNANCE,
        )
        # Glowing crimson circular lens disc
        lf = add_cylinder_between(
            bm,
            Vector((lx, 1.45, 34.34)),
            Vector((lx, 1.52, 34.36)),
            0.16,
            0.15,
            segs=16,
            mat_idx=MAT_OPTICS,
        )
        for f in lf:
            set_face_atlas_uv(bm, f, 0.25, 0.65, 0.75, 0.85)

    # First Order Swept Blade Sensor / IFF Comms Vane on Aft-Port Roof (reaches Z = +35.6m)
    add_trapezoid_wedge(
        bm,
        p_bot_back=Vector((-1.95, -5.8, 32.6)),
        p_bot_front=Vector((-1.95, -4.1, 32.6)),
        p_top_back=Vector((-1.95, -6.7, 35.35)),
        p_top_front=Vector((-1.95, -5.7, 35.35)),
        w_bot_back=0.34,
        w_bot_front=0.22,
        w_top_back=0.18,
        w_top_front=0.10,
        frame_right=Vector((1.0, 0.0, 0.0)),
        mat_idx=MAT_ORDNANCE,
        bevel=0.025,
        bevel_segs=1,
    )
    # Secondary comms whip mast
    add_cylinder_between(bm, Vector((-2.35, -5.9, 32.7)), Vector((-2.35, -6.5, 35.65)), 0.07, 0.028, segs=12, mat_idx=MAT_ORDNANCE)

    # 3F. Rear Counterweight Bustle Radiator Banks & Twin 24-Segment Tibanna Gas Capacitor Tanks
    for side in (-1.0, 1.0):
        # Armored rear radiator cowling
        add_beveled_box(
            bm,
            Vector((side * 2.15, -8.35, 29.65)),
            (2.85, 1.25, 3.35),
            None,
            MAT_GUNMETAL,
            bevel=0.07,
            bevel_segs=2,
        )
        # Glowing amber-red thermal radiator vent facing rear (-Y, cleanly proud of cowling at Y=-8.975)
        add_louvered_vent_unit(
            bm,
            center=Vector((side * 2.15, -9.02, 29.65)),
            normal_vec=Vector((0.0, -1.0, 0.0)),
            width=2.30,
            height=2.65,
            depth=0.26,
            num_slats=0,
            glow_mode="vent",
        )
        # 10 Machined Vertical Steel Heat-Sink Fins across rear radiator
        for fk in range(10):
            fx = side * 2.15 + lerp(-1.05, 1.05, fk / 9.0)
            add_beveled_box(
                bm,
                Vector((fx, -9.16, 29.65)),
                (0.09, 0.42, 2.75),
                None,
                MAT_ORDNANCE,
                bevel=0.015,
                bevel_segs=1,
            )

    # Twin 24-segment horizontal plasma/coolant pressure tanks tucked beneath rear bustle overhang
    for tz in (26.25, 27.45):
        add_cylinder_between(
            bm,
            Vector((-3.45, -7.85, tz)),
            Vector((+3.45, -7.85, tz)),
            0.52,
            0.52,
            segs=24,
            mat_idx=MAT_ORDNANCE,
        )
        # Tank end-caps and mounting strap collars
        for sx in (-2.4, -0.8, 0.8, 2.4):
            add_cylinder_between(
                bm,
                Vector((sx - 0.14, -7.85, tz)),
                Vector((sx + 0.14, -7.85, tz)),
                0.58,
                0.58,
                segs=24,
                mat_idx=MAT_GUNMETAL,
            )

    return finalize_bmesh_to_object(bm, "SK_Turbolaser_Turret", materials, collection)


# ==============================================================================
# PART 4: TWIN HEAVY 24-SEGMENT RIBBED AA TURBOLASER BARRELS (+32 DEG PITCH)
# ==============================================================================
def build_twin_turbolaser_barrels(materials, collection):
    print("[GEO] Building twin heavy 24-segment ribbed turbolaser barrels (+32 deg pitch)...")
    bm = bmesh.new()

    elev = math.radians(BARREL_ELEV_DEG)
    fwd = Vector((0.0, math.cos(elev), math.sin(elev)))
    right = Vector((1.0, 0.0, 0.0))
    up = Vector((0.0, -math.sin(elev), math.cos(elev)))
    rot_barrel = Matrix((right, fwd, up)).transposed()  # local X=right, Y=fwd, Z=up

    # Heavy Armored Trunnion Axle connecting both barrels inside turret
    add_cylinder_between(
        bm,
        Vector((-4.2, 2.6, 28.8)),
        Vector((+4.2, 2.6, 28.8)),
        0.92,
        0.92,
        segs=24,
        mat_idx=MAT_ORDNANCE,
    )

    for side in (-1.0, 1.0):
        origin = Vector((side * 2.45, 2.65, 28.85))

        # 4A. Elevation Mantlet Drum seated in embrasure (24-seg horizontal drum)
        add_cylinder_between(
            bm,
            origin - right * 0.92,
            origin + right * 0.92,
            1.28,
            1.28,
            segs=24,
            mat_idx=MAT_GUNMETAL,
        )
        # Bolted trunnion cheek collars
        for cs in (-0.86, 0.86):
            add_cylinder_between(
                bm,
                origin + right * (cs - 0.08),
                origin + right * (cs + 0.08),
                1.36,
                1.36,
                segs=24,
                mat_idx=MAT_ORDNANCE,
            )

        # 4B. Heavy Fluted Armored Breech Shroud (L = 0.4 .. 4.8m along barrel axis)
        breech_profile = [
            (0.40, 1.18),
            (0.55, 1.18),
            (0.65, 1.10),
            (4.35, 0.94),
            (4.55, 0.86),
            (4.75, 0.72),
        ]
        add_revolved_tube(bm, origin, fwd, right, up, breech_profile, segs=24, mat_idx=MAT_GUNMETAL, uv_tile=2.2)

        # Heavy beveled armor plates clamping top, bottom & outer flank of breech shroud
        for v_sgn in (-1.0, 1.0):
            add_beveled_box(
                bm,
                origin + fwd * 2.55 + up * (v_sgn * 1.04),
                (0.92, 3.85, 0.36),
                rot_barrel,
                MAT_GUNMETAL,
                bevel=0.045,
                bevel_segs=2,
            )
        # Glowing amber-red thermal cooling vent strip on the outer flank of each breech shroud
        add_louvered_vent_unit(
            bm,
            center=origin + fwd * 2.65 + right * (side * 1.10),
            normal_vec=right * side,
            width=2.55,
            height=0.52,
            depth=0.26,
            num_slats=5,
            glow_mode="vent",
        )

        # 4C. Twin Hydraulic Recoil Recuperator Cylinders (Lower & Upper Flanks, 24-seg)
        for rx_s, ry_s in ((-0.78, -0.76), (+0.78, -0.76)):
            rc_start = origin + fwd * 0.65 + right * rx_s + up * ry_s
            rc_mid = origin + fwd * 4.55 + right * rx_s + up * ry_s
            rc_end = origin + fwd * 6.45 + right * rx_s + up * ry_s
            # Main hydraulic housing
            add_cylinder_between(bm, rc_start, rc_mid, 0.28, 0.26, segs=24, mat_idx=MAT_GUNMETAL)
            # Machined telescoping piston rod
            add_cylinder_between(bm, rc_mid, rc_end, 0.16, 0.16, segs=24, mat_idx=MAT_ORDNANCE)
            # Heavy clamping ring tying piston into main barrel at L=6.3m
            add_beveled_box(
                bm,
                origin + fwd * 6.25 + right * (rx_s * 0.6) + up * (ry_s * 0.6),
                (0.55, 0.42, 0.55),
                rot_barrel,
                MAT_ORDNANCE,
                bevel=0.03,
                bevel_segs=1,
            )

        # 4D. Main 24-Segment Ribbed Barrel Core + 14 Chamfered Annular Cooling Ribs (L = 4.6 .. 13.6m)
        core_profile = [
            (4.55, 0.72),
            (4.75, 0.68),
            (10.35, 0.58),
            (10.45, 0.66),  # forward step collar
            (10.95, 0.66),
            (11.05, 0.52),
            (13.35, 0.46),
            (13.55, 0.54),
        ]
        add_revolved_tube(bm, origin, fwd, right, up, core_profile, segs=24, mat_idx=MAT_ORDNANCE, uv_tile=1.8)

        # 14 Individual Beveled 24-Segment Cooling Radiator Ribs along Mid-Barrel (L = 5.05 .. 10.10m)
        for rk in range(14):
            zl = lerp(5.05, 10.05, rk / 13.0)
            r_base = lerp(0.67, 0.59, rk / 13.0)
            r_rib = r_base + (0.20 if (rk % 3 == 0) else 0.145)
            rib_prof = [
                (zl - 0.11, r_base - 0.02),
                (zl - 0.08, r_rib),
                (zl + 0.08, r_rib),
                (zl + 0.11, r_base - 0.02),
            ]
            add_revolved_tube(
                bm,
                origin,
                fwd,
                right,
                up,
                rib_prof,
                segs=24,
                mat_idx=MAT_GUNMETAL if (rk % 3 == 0) else MAT_ORDNANCE,
                cap_start=False,
                cap_end=False,
                uv_tile=1.5,
            )

        # Longitudinal Top & Bottom Plasma Stabilizer Rails bridging the ribbed barrel
        for v_sgn in (-1.0, 1.0):
            add_beveled_box(
                bm,
                origin + fwd * 8.45 + up * (v_sgn * 0.74),
                (0.24, 7.65, 0.22),
                rot_barrel,
                MAT_GUNMETAL,
                bevel=0.025,
                bevel_segs=1,
            )
            # Forward accelerator guide rail
            add_beveled_box(
                bm,
                origin + fwd * 12.25 + up * (v_sgn * 0.58),
                (0.18, 2.55, 0.16),
                rot_barrel,
                MAT_ORDNANCE,
                bevel=0.02,
                bevel_segs=1,
            )

        # 3 Forward Accelerator Clamping Bands (L = 11.4, 12.15, 12.9m)
        for zl_b in (11.45, 12.20, 12.95):
            r_b = lerp(0.51, 0.47, (zl_b - 11.0) / 2.4)
            band_prof = [
                (zl_b - 0.13, r_b - 0.01),
                (zl_b - 0.10, r_b + 0.10),
                (zl_b + 0.10, r_b + 0.10),
                (zl_b + 0.13, r_b - 0.01),
            ]
            add_revolved_tube(bm, origin, fwd, right, up, band_prof, segs=24, mat_idx=MAT_GUNMETAL, cap_start=False, cap_end=False)

        # 4E. Heavy Slotted First Order AA Muzzle Brake / Flash Suppressor + Deep Recessed Bore (L = 13.4 .. 15.6m)
        muzzle_profile = [
            (13.38, 0.46),
            (13.52, 0.68),
            (14.18, 0.68),
            (14.32, 0.58),
            (15.35, 0.56),
            (15.48, 0.48),  # chamfered muzzle crown lip
            (15.48, 0.34),  # inner bore lip
            (13.65, 0.32),  # deep recessed dark barrel bore!
        ]
        add_revolved_tube(
            bm,
            origin,
            fwd,
            right,
            up,
            muzzle_profile,
            segs=24,
            mat_idx=MAT_ORDNANCE,
            cap_start=False,
            cap_end=True,
            uv_tile=1.4,
        )

        # 4 Armored Muzzle Blast-Baffle Prongs arranged at 45, 135, 225, 315 deg around muzzle crown
        for pk in range(4):
            pa = math.radians(45.0 + pk * 90.0)
            p_rad = right * math.cos(pa) + up * math.sin(pa)
            p_tan = -right * math.sin(pa) + up * math.cos(pa)
            rot_p = Matrix((p_tan, fwd, p_rad)).transposed()
            add_beveled_box(
                bm,
                origin + fwd * 14.88 + p_rad * 0.60,
                (0.24, 1.65, 0.22),
                rot_p,
                MAT_GUNMETAL,
                bevel=0.025,
                bevel_segs=1,
            )

        # Subtle Glowing Crimson Plasma Focusing Ring tucked deep inside the recessed muzzle bore
        glow_prof = [
            (14.05, 0.315),
            (14.38, 0.315),
        ]
        g_faces = add_revolved_tube(
            bm,
            origin,
            fwd,
            right,
            up,
            glow_prof,
            segs=24,
            mat_idx=MAT_OPTICS,
            cap_start=False,
            cap_end=False,
        )
        for f in g_faces:
            # Flip normal inward toward bore centerline & map to hot crimson optics glow
            f.normal_flip()
            set_face_atlas_uv(bm, f, 0.20, 0.62, 0.80, 0.88)

    return finalize_bmesh_to_object(bm, "SK_Turbolaser_Barrels", materials, collection)


# ==============================================================================
# PART 5: SCULPTED WIND-DRIFTED ALPINE SNOW CAPS ON HORIZONTAL LEDGES
# ==============================================================================
def wind_drift_height(x, y, base_h, wind_dir=(-0.72, 0.69)):
    # Deterministic organic alpine wind-drift undulation
    wd = x * wind_dir[0] + y * wind_dir[1]
    cd = -x * wind_dir[1] + y * wind_dir[0]
    w1 = math.sin(wd * 0.42 + 0.7) * 0.24
    w2 = math.sin(cd * 0.65 - wd * 0.28) * 0.16
    w3 = math.cos(x * 1.15 + y * 0.92) * 0.08
    windward_bias = 0.18 * math.tanh(wd * 0.14)
    return max(0.06, base_h * (1.0 + w1 + w2 + w3 + windward_bias))


def add_snow_pillow_patch(bm, center, size_xy, base_z, max_thick, rot_z=0.0, nx=12, ny=10, skirt_drop=0.10):
    """
    Creates a smooth organically contoured wind-drifted snow blanket pillow
    whose edges tuck cleanly into the supporting horizontal ledge.
    """
    sx, sy = size_xy
    cx, cy = center[0], center[1]
    cz, sz = math.cos(rot_z), math.sin(rot_z)

    top_grid = []
    bot_grid = []
    for iy in range(ny + 1):
        vy = (iy / float(ny)) - 0.5
        row_t = []
        row_b = []
        for ix in range(nx + 1):
            vx = (ix / float(nx)) - 0.5
            # Rounded organic pillow footprint falloff
            ex = 1.0 - (2.0 * vx) ** 2
            ey = 1.0 - (2.0 * vy) ** 2
            edge_w = max(0.0, ex) * max(0.0, ey)
            pillow = math.pow(edge_w, 0.58) if edge_w > 0.0 else 0.0

            lx = vx * sx
            ly = vy * sy
            wx = cx + lx * cz - ly * sz
            wy = cy + lx * sz + ly * cz

            h = wind_drift_height(wx, wy, max_thick) * pillow
            zt = base_z + h - (0.04 if pillow < 0.05 else 0.0)
            zb = base_z - skirt_drop
            row_t.append(bm.verts.new((wx, wy, zt)))
            row_b.append(bm.verts.new((wx, wy, zb)))
        top_grid.append(row_t)
        bot_grid.append(row_b)

    faces = []
    # Top smooth organic snow surface
    for iy in range(ny):
        for ix in range(nx):
            f = bm.faces.new((
                top_grid[iy][ix],
                top_grid[iy][ix + 1],
                top_grid[iy + 1][ix + 1],
                top_grid[iy + 1][ix],
            ))
            f.material_index = MAT_SNOW
            f.smooth = True
            faces.append(f)

    # Perimeter skirt walls tucking into ledge (watertight)
    for ix in range(nx):
        for row_idx, rev in ((0, True), (ny, False)):
            v0, v1 = top_grid[row_idx][ix], top_grid[row_idx][ix + 1]
            b0, b1 = bot_grid[row_idx][ix], bot_grid[row_idx][ix + 1]
            q = (b0, b1, v1, v0) if not rev else (v0, v1, b1, b0)
            f = bm.faces.new(q)
            f.material_index = MAT_SNOW
            f.smooth = True
            faces.append(f)
    for iy in range(ny):
        for col_idx, rev in ((0, False), (nx, True)):
            v0, v1 = top_grid[iy][col_idx], top_grid[iy + 1][col_idx]
            b0, b1 = bot_grid[iy][col_idx], bot_grid[iy + 1][col_idx]
            q = (b0, b1, v1, v0) if not rev else (v0, v1, b1, b0)
            f = bm.faces.new(q)
            f.material_index = MAT_SNOW
            f.smooth = True
            faces.append(f)

    # Bottom cap for solid manifold mesh
    for iy in range(ny):
        for ix in range(nx):
            f = bm.faces.new((
                bot_grid[iy][ix],
                bot_grid[iy + 1][ix],
                bot_grid[iy + 1][ix + 1],
                bot_grid[iy][ix + 1],
            ))
            f.material_index = MAT_SNOW
            f.smooth = False
            faces.append(f)

    bmesh.ops.recalc_face_normals(bm, faces=faces)
    apply_box_uvs(bm, faces, scale=0.22)
    return faces


def add_snow_octagonal_ring_drift(
    bm,
    r_inner,
    r_outer,
    base_z,
    max_thick,
    radial_segs=48,
    ring_steps=5,
    skip_angle_range=None,
    skirt_drop=0.10,
):
    """
    Sculpts a continuous wind-drifted alpine snow collar around an octagonal tower ledge
    (thickest piled against the inner wall, rolling gently down to outer rim).
    """
    grid_t = []
    grid_b = []
    angles = []
    for si in range(radial_segs):
        a = si * (2.0 * math.pi / radial_segs)
        # Convert circle radius into octagonal contour radius at angle a
        sector_a = ((a + math.pi / 8.0) % (math.pi / 4.0)) - math.pi / 8.0
        oct_scale = OCT_COS / max(0.5, math.cos(sector_a))
        angles.append((a, oct_scale))

    for a, osc in angles:
        row_t = []
        row_b = []
        for rk in range(ring_steps + 1):
            t_r = rk / float(ring_steps)
            rad = lerp(r_inner, r_outer, t_r) * osc
            wx = rad * math.cos(a)
            wy = rad * math.sin(a)

            # Thick snow bank piled near inner wall (t_r ~ 0.25), feathering to 0 at edges
            profile = math.sin(t_r * math.pi) ** 0.72 * (1.25 - 0.55 * t_r)
            # Clear small swept entry patch(es) at ladder gate / blast door if requested
            gate_mult = 1.0
            if skip_angle_range is not None:
                a_deg = math.degrees(a) % 360.0
                ranges = skip_angle_range if isinstance(skip_angle_range[0], tuple) else (skip_angle_range,)
                for cen_deg, half_deg in ranges:
                    d_ang = min(abs(a_deg - cen_deg), 360.0 - abs(a_deg - cen_deg))
                    if d_ang < half_deg:
                        gate_mult = min(gate_mult, smoothstep(half_deg * 0.45, half_deg, d_ang))

            h = wind_drift_height(wx, wy, max_thick) * profile * gate_mult
            zt = base_z + h - (0.04 if (rk == 0 or rk == ring_steps) else 0.0)
            zb = base_z - skirt_drop
            row_t.append(bm.verts.new((wx, wy, zt)))
            row_b.append(bm.verts.new((wx, wy, zb)))
        grid_t.append(row_t)
        grid_b.append(row_b)

    faces = []
    for si in range(radial_segs):
        nsi = (si + 1) % radial_segs
        for rk in range(ring_steps):
            ft = bm.faces.new((
                grid_t[si][rk],
                grid_t[nsi][rk],
                grid_t[nsi][rk + 1],
                grid_t[si][rk + 1],
            ))
            ft.material_index = MAT_SNOW
            ft.smooth = True
            faces.append(ft)

            fb = bm.faces.new((
                grid_b[si][rk],
                grid_b[si][rk + 1],
                grid_b[nsi][rk + 1],
                grid_b[nsi][rk],
            ))
            fb.material_index = MAT_SNOW
            fb.smooth = False
            faces.append(fb)

        # Inner & outer edge closure
        fi_w = bm.faces.new((grid_b[si][0], grid_b[nsi][0], grid_t[nsi][0], grid_t[si][0]))
        fo_w = bm.faces.new((grid_t[si][ring_steps], grid_t[nsi][ring_steps], grid_b[nsi][ring_steps], grid_b[si][ring_steps]))
        for fw in (fi_w, fo_w):
            fw.material_index = MAT_SNOW
            fw.smooth = True
            faces.append(fw)

    bmesh.ops.recalc_face_normals(bm, faces=faces)
    apply_box_uvs(bm, faces, scale=0.20)
    return faces


def build_snow_drifts(materials, collection):
    print("[GEO] Building sculpted wind-drifted alpine snow caps on horizontal ledges...")
    bm = bmesh.new()

    # 5A. Ground-Level Snowdrift Banks piled against base apron & corner buttresses (Z = 0.0m)
    # Kept clear near rear blast door (270 deg) and ladder base (0 deg)
    add_snow_octagonal_ring_drift(
        bm,
        r_inner=12.45,
        r_outer=15.35,
        base_z=-0.12,
        max_thick=1.65,
        radial_segs=56,
        ring_steps=6,
        skip_angle_range=((270.0, 22.0), (0.0, 14.0)),
        skirt_drop=0.65,
    )

    # 5B. Lower Pedestal Step Shoulder & Buttress Cap Snow Drifts (Z = +4.55m)
    for fi in range(8):
        phi = oct_face_angle(fi)
        n = Vector((math.cos(phi), math.sin(phi), 0.0))
        if fi == 0:
            # Leave ladder clearance on +X face
            continue
        r_ap = 10.65 * OCT_COS
        add_snow_pillow_patch(
            bm,
            center=(n.x * r_ap, n.y * r_ap),
            size_xy=(1.25, 4.8),
            base_z=4.52,
            max_thick=0.58,
            rot_z=phi,
            nx=8,
            ny=10,
        )
    # Snow cap on rear blast-door vestibule roof (Z = +4.88m)
    add_snow_pillow_patch(
        bm,
        center=(0.0, -12.6),
        size_xy=(4.1, 2.35),
        base_z=4.85,
        max_thick=0.62,
        rot_z=0.0,
        nx=10,
        ny=8,
    )

    # 5C. Mid-Tower Cantilevered Collar Ring Snow Cap (Z = +14.82m)
    add_snow_octagonal_ring_drift(
        bm,
        r_inner=8.25,
        r_outer=9.30,
        base_z=14.78,
        max_thick=0.68,
        radial_segs=48,
        ring_steps=5,
        skip_angle_range=(0.0, 18.0),
        skirt_drop=0.14,
    )

    # 5D. Upper Maintenance Catwalk Deck Drifts piled against turret barbette (Z = +22.22m)
    add_snow_octagonal_ring_drift(
        bm,
        r_inner=6.88,
        r_outer=8.95,
        base_z=22.20,
        max_thick=0.55,
        radial_segs=48,
        ring_steps=5,
        skip_angle_range=(0.0, 26.0),
        skirt_drop=0.12,
    )

    # 5E. Turret Roof Carapace, Dorsal Spine & Rear Bustle Wind-Drifted Snow Caps (Z = +32..+34m)
    # Main dorsal roof snow blanket (fore-aft along dorsal spine)
    add_snow_pillow_patch(
        bm,
        center=(-0.25, -2.55),
        size_xy=(3.15, 7.6),
        base_z=33.58,
        max_thick=0.56,
        rot_z=0.0,
        nx=10,
        ny=16,
        skirt_drop=0.22,
    )
    # Side roof shoulders flanking the dorsal spine (Left & Right)
    for side in (-1.0, 1.0):
        add_snow_pillow_patch(
            bm,
            center=(side * 3.15, -1.65),
            size_xy=(2.25, 8.8),
            base_z=32.72,
            max_thick=0.52,
            rot_z=0.0,
            nx=8,
            ny=14,
            skirt_drop=0.26,
        )
        # Snow ridges tucked along the upper shelf of side cheek sponsons
        add_snow_pillow_patch(
            bm,
            center=(side * 5.72, -2.1),
            size_xy=(0.88, 5.0),
            base_z=31.52,
            max_thick=0.38,
            rot_z=0.0,
            nx=6,
            ny=10,
            skirt_drop=0.18,
        )
    # Rear counterweight bustle flat top snow cap (avoiding hot rear vertical fins)
    add_snow_pillow_patch(
        bm,
        center=(0.0, -7.15),
        size_xy=(6.6, 2.35),
        base_z=32.35,
        max_thick=0.54,
        rot_z=0.0,
        nx=12,
        ny=8,
        skirt_drop=0.22,
    )
    # Fire-control roof sensor cupola snow cap
    add_snow_pillow_patch(
        bm,
        center=(1.65, -0.55),
        size_xy=(1.55, 2.65),
        base_z=34.82,
        max_thick=0.28,
        rot_z=0.0,
        nx=8,
        ny=8,
        skirt_drop=0.12,
    )

    return finalize_bmesh_to_object(bm, "SK_Turbolaser_Snow", materials, collection)


# ==============================================================================
# EXPORT GLB & RE-IMPORT VERIFICATION + BLENDER 5.3 EEVEE HERO RENDER
# ==============================================================================
def count_scene_tris():
    total_tris = 0
    total_verts = 0
    bbox_min = Vector((1e9, 1e9, 1e9))
    bbox_max = Vector((-1e9, -1e9, -1e9))
    mesh_objs = []
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        mesh_objs.append(obj)
        m = obj.data
        m.calc_loop_triangles()
        total_tris += len(m.loop_triangles)
        total_verts += len(m.vertices)
        mw = obj.matrix_world
        for corner in obj.bound_box:
            wc = mw @ Vector(corner)
            bbox_min.x = min(bbox_min.x, wc.x)
            bbox_min.y = min(bbox_min.y, wc.y)
            bbox_min.z = min(bbox_min.z, wc.z)
            bbox_max.x = max(bbox_max.x, wc.x)
            bbox_max.y = max(bbox_max.y, wc.y)
            bbox_max.z = max(bbox_max.z, wc.z)
    return len(mesh_objs), total_verts, total_tris, bbox_min, bbox_max


def export_glb(filepath):
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    # Pack all images so textures embed cleanly inside binary GLB
    try:
        bpy.ops.file.pack_all()
    except Exception:
        pass

    # Dynamically filter supported glTF exporter kwargs for Blender 4.x / 5.3 safety
    supported = set(bpy.ops.export_scene.gltf.get_rna_type().properties.keys())
    desired = {
        "filepath": filepath,
        "export_format": "GLB",
        "export_yup": True,
        "export_apply": True,
        "export_texcoords": True,
        "export_normals": True,
        "export_tangents": False,
        "export_materials": "EXPORT",
        "export_image_format": "AUTO",
        "use_selection": False,
    }
    kwargs = {k: v for k, v in desired.items() if k in supported}
    print("[EXPORT] Exporting GLB to %s ..." % filepath)
    bpy.ops.export_scene.gltf(**kwargs)
    fsize = os.path.getsize(filepath)
    print("[EXPORT] Saved GLB: %.2f MB (%d bytes)" % (fsize / (1024.0 * 1024.0), fsize))


def add_verification_snow_ground(scene):
    """
    Creates an alpine snowy cliff rim around Z=0.0m ONLY for the post-import
    verification hero render (not exported in GLB).
    """
    bm = bmesh.new()
    nx, ny = 40, 40
    span = 110.0
    grid = []
    for iy in range(ny + 1):
        row = []
        wy = (iy / float(ny) - 0.5) * span
        for ix in range(nx + 1):
            wx = (ix / float(nx) - 0.5) * span
            r = math.hypot(wx, wy)
            # Subtle alpine terrain rolling around ground level Z=0, dipping cleanly at cliff rim
            z = 0.0
            if r > 13.5:
                fade = smoothstep(13.5, 22.0, r)
                z += fade * (
                    math.sin(wx * 0.09 + 0.4) * 1.4
                    + math.cos(wy * 0.08 - 0.6) * 1.2
                    + math.sin((wx + wy) * 0.22) * 0.45
                )
            # Dramatic cliff dropoff behind-left to showcase embedded subterranean skirt seating
            if wx < -16.0 and wy > 10.0:
                z -= smoothstep(16.0, 32.0, -wx) * 5.5
            row.append(bm.verts.new((wx, wy, z - 0.05)))
        grid.append(row)

    for iy in range(ny):
        for ix in range(nx):
            f = bm.faces.new((grid[iy][ix], grid[iy][ix + 1], grid[iy + 1][ix + 1], grid[iy + 1][ix]))
            f.smooth = True

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_box_uvs(bm, bm.faces, scale=0.08)

    mesh = bpy.data.meshes.new("Verify_Snow_Ground_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    # Reuse imported alpine snow material if available, otherwise simple alpine snow
    snow_mat = None
    for m in bpy.data.materials:
        if "Snow" in m.name or "snow" in m.name:
            snow_mat = m
            break
    if snow_mat is None:
        snow_mat = bpy.data.materials.new("Verify_Snow_Mat")
        safe_enable_nodes(snow_mat)
        bsdf = snow_mat.node_tree.nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (0.78, 0.84, 0.92, 1.0)
            bsdf.inputs["Roughness"].default_value = 0.72
    mesh.materials.append(snow_mat)
    obj = bpy.data.objects.new("Verify_Snow_Ground", mesh)
    scene.collection.objects.link(obj)
    return obj


def setup_starkiller_twilight_world(scene):
    world = bpy.data.worlds.new("Starkiller_Verify_World")
    scene.world = world
    safe_enable_nodes(world)
    nt = world.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputWorld")
    out.location = (500, 0)
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.location = (260, 0)
    bg.inputs["Strength"].default_value = 1.15

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-520, 0)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-320, 0)

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-80, 0)
    elts = ramp.color_ramp.elements
    # Deep Starkiller glacial twilight sky: dusky ice-slate horizon -> dark arctic steel-blue zenith
    elts[0].position = 0.00
    elts[0].color = (0.14, 0.18, 0.26, 1.0)
    elts[1].position = 0.55
    elts[1].color = (0.04, 0.08, 0.16, 1.0)
    e_hor = ramp.color_ramp.elements.new(0.06)
    e_hor.color = (0.28, 0.36, 0.48, 1.0)
    e_mid = ramp.color_ramp.elements.new(0.22)
    e_mid.color = (0.11, 0.18, 0.30, 1.0)

    nt.links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])


def point_object_at(obj, target):
    direction = Vector(target) - obj.location
    rot_quat = direction.to_track_quat("-Z", "Y")
    obj.rotation_euler = rot_quat.to_euler()


def reimport_and_render_hero(glb_path, render_path):
    print("[VERIFY] Clearing scene and re-importing GLB: %s" % glb_path)
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=glb_path)

    n_obj, n_verts, n_tris, bmin, bmax = count_scene_tris()
    size = bmax - bmin
    print(
        "[VERIFY] Re-imported GLB stats: objects=%d verts=%d tris=%d"
        % (n_obj, n_verts, n_tris)
    )
    print(
        "[VERIFY] Bounds X=[%.2f..%.2f] (W=%.2fm) Y=[%.2f..%.2f] (L=%.2fm) Z=[%.2f..%.2f] (H=%.2fm)"
        % (bmin.x, bmax.x, size.x, bmin.y, bmax.y, size.y, bmin.z, bmax.z, size.z)
    )
    print(
        "[VERIFY] Materials=%d PackedImages=%d"
        % (len(bpy.data.materials), sum(1 for im in bpy.data.images if im.packed_file is not None))
    )
    if n_tris < 12000:
        raise RuntimeError("Triangle count %d is below minimum target 12,000!" % n_tris)

    scene = bpy.context.scene
    eng = set_eevee_engine(scene)
    print("[RENDER] Active render engine: %s" % eng)

    # EEVEE 5.3 quality settings (all safely guarded)
    eevee = getattr(scene, "eevee", None)
    if eevee is not None:
        if hasattr(eevee, "taa_render_samples"):
            eevee.taa_render_samples = 64
        if hasattr(eevee, "use_gtao"):
            eevee.use_gtao = True
        if hasattr(eevee, "use_raytracing"):
            eevee.use_raytracing = True

    # Color management (AgX if available, fallback Filmic)
    vs = scene.view_settings
    try:
        avail_vt = [i.identifier for i in vs.bl_rna.properties["view_transform"].enum_items]
        for vt in ("AgX", "Filmic", "Standard"):
            if vt in avail_vt:
                vs.view_transform = vt
                break
        if vs.view_transform == "AgX":
            for lk in ("AgX - Medium High Contrast", "AgX - High Contrast", "None"):
                try:
                    vs.look = lk
                    break
                except Exception:
                    pass
    except Exception:
        pass
    vs.exposure = 0.25

    # Resolution & output
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 1200
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"

    # Environment & Snow Ground
    setup_starkiller_twilight_world(scene)
    add_verification_snow_ground(scene)

    # Cinematic 3-Point Starkiller Base Lighting
    # 1. Key Winter Sun (front-right-high, carving dramatic bevels and rib shadows)
    sun_data = bpy.data.lights.new("Key_Arctic_Sun", type="SUN")
    sun_data.energy = 4.2
    sun_data.color = (1.0, 0.96, 0.90)
    sun_data.angle = math.radians(1.8)
    sun_obj = bpy.data.objects.new("Key_Arctic_Sun", sun_data)
    scene.collection.objects.link(sun_obj)
    sun_obj.location = (40.0, 28.0, 48.0)
    point_object_at(sun_obj, (0.0, 0.0, 18.0))

    # 2. Cool Arctic Sky Fill Area Light (keeps dark gunmetal panels legible!)
    fill_data = bpy.data.lights.new("Fill_Glacial_Sky", type="AREA")
    fill_data.energy = 18000.0
    fill_data.color = (0.58, 0.76, 1.0)
    fill_data.size = 34.0
    fill_obj = bpy.data.objects.new("Fill_Glacial_Sky", fill_data)
    scene.collection.objects.link(fill_obj)
    fill_obj.location = (38.0, 42.0, 28.0)
    point_object_at(fill_obj, (0.0, 2.0, 20.0))

    # 3. Starkiller Oscillator Crimson Rim Backlight (dramatic red edge rim on turret & barrels!)
    rim_data = bpy.data.lights.new("Rim_Starkiller_Crimson", type="AREA")
    rim_data.energy = 26000.0
    rim_data.color = (1.0, 0.24, 0.14)
    rim_data.size = 28.0
    rim_obj = bpy.data.objects.new("Rim_Starkiller_Crimson", rim_data)
    scene.collection.objects.link(rim_obj)
    rim_obj.location = (-34.0, -24.0, 36.0)
    point_object_at(rim_obj, (0.0, 2.0, 24.0))

    # Hero 3/4 Camera framed cleanly from snowy ground apron all the way past both muzzle tips
    cam_data = bpy.data.cameras.new("Hero_Camera")
    cam_data.lens = 33.0
    cam_data.clip_start = 0.2
    cam_data.clip_end = 500.0
    cam_obj = bpy.data.objects.new("Hero_Camera", cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.location = (47.0, 44.0, 23.0)
    point_object_at(cam_obj, (0.0, 3.6, 19.2))
    scene.camera = cam_obj

    os.makedirs(os.path.dirname(render_path), exist_ok=True)
    scene.render.filepath = render_path
    print("[RENDER] Rendering hero verification PNG to %s ..." % render_path)
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    print("[RENDER] Hero render complete in %.2fs (%d bytes)" % (time.time() - t0, os.path.getsize(render_path)))


# ==============================================================================
# MAIN PIPELINE
# ==============================================================================
def main():
    t_start = time.time()
    print("=" * 76)
    print("AGENT 10: FIRST ORDER BRUTALIST OCTAGONAL AA TURBOLASER TOWER (AAA)")
    print("Blender Version: %s" % bpy.app.version_string)
    print("=" * 76)

    clear_scene()
    scene = bpy.context.scene
    col = scene.collection

    # 1. Build 1K PBR textures on disk & pack into Blender materials
    materials = build_all_materials(TEX_DIR)

    # 2. Construct all modular architectural sub-assemblies
    build_pedestal_and_tower(materials, col)
    build_maintenance_ladder(materials, col)
    build_turret_housing(materials, col)
    build_twin_turbolaser_barrels(materials, col)
    build_snow_drifts(materials, col)

    # 3. Pre-export geometry validation
    n_obj, n_verts, n_tris, bmin, bmax = count_scene_tris()
    size = bmax - bmin
    print(
        "[BUILD] Total pre-export geometry: objects=%d verts=%d tris=%d"
        % (n_obj, n_verts, n_tris)
    )
    print(
        "[BUILD] Bounds X=[%.2f..%.2f] (W=%.2fm) Y=[%.2f..%.2f] (L=%.2fm) Z=[%.2f..%.2f] (H=%.2fm)"
        % (bmin.x, bmax.x, size.x, bmin.y, bmax.y, size.y, bmin.z, bmax.z, size.z)
    )
    if n_tris < 12000:
        raise RuntimeError("Pre-export triangle count %d < 12,000 target!" % n_tris)

    # 4. Export binary GLB with packed 1K PBR textures
    export_glb(EXPORT_GLB_PATH)

    # 5. Re-import GLB into fresh scene & render Blender 5.3 EEVEE hero verification PNG
    reimport_and_render_hero(EXPORT_GLB_PATH, HERO_RENDER_PATH)

    print("=" * 76)
    print("DONE in %.2fs | GLB: %s | HERO: %s" % (time.time() - t_start, EXPORT_GLB_PATH, HERO_RENDER_PATH))
    print("=" * 76)


if __name__ == "__main__":
    main()
