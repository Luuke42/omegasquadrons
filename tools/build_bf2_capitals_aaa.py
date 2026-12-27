#!/usr/bin/env python3
"""
BF2 Specialist 6: Film-Reference AAA Capital Ship Sculptor for Omega Squadrons
(Blender 5.3 + Godot 4.8 Forward+ Vulkan).

Rebuilds and replaces 3 iconic capital ships at true Battlefront II / film-miniature
AAA detail while preserving 1:1 EXACT bounding boxes, origin (0,0,0), axis orientation
(Blender -Y = Bow / Godot +Z, Blender +Y = Stern / Godot -Z, Blender +Z = Dorsal / Godot +Y),
and exact ship_catalog.gd stern engine nozzle coordinates:

  1. assets/fotg/arquitens.glb  (50k-70k tris, Imperial Arquitens Light Cruiser)
  2. assets/fotg/cr90.glb       (55k-75k tris, Corellian CR90 Corvette / Tantive IV)
  3. assets/fotg/lucrehulk.glb  (75k-100k tris, Trade Federation Lucrehulk Battleship)

Generates embedded 2K/1K PBR texture suites (Albedo + Cavity AO, Tangent Normal,
Packed ORM with real 0.18..0.84 roughness contrast, and crisp Emissive maps) on ALL
materials so Godot's capital Aztec shader preserves full color, grime, and glow.

Re-imports each exported GLB fresh into Blender 5.3 EEVEE and renders 3 beauty/close-up
verification shots per ship into the scratch inspection folder.

Strictly 7-bit ASCII.
"""

import json
import math
import os
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from PIL import Image


REPO_ROOT = r"C:\Users\roese\Documents\godot-squadrons"
FOTG_DIR = os.path.join(REPO_ROOT, "assets", "fotg")
RENDER_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\bf2_overhaul\s6_assets"
)
TEX_TMP_DIR = os.path.join(RENDER_DIR, "tex_tmp")
os.makedirs(RENDER_DIR, exist_ok=True)
os.makedirs(TEX_TMP_DIR, exist_ok=True)


# Exact BEFORE world bounding boxes in Blender space (verified from existing GLBs)
EXPECTED_BOUNDS = {
    "arquitens": {
        "min": (-27.5585, -67.5000, -12.4702),
        "max": (27.5585, 67.5000, 12.4702),
        "tri_min": 50000,
        "tri_max": 70000,
    },
    "cr90": {
        "min": (-11.9597, -39.0000, -10.0541),
        "max": (11.9597, 39.0000, 10.0541),
        "tri_min": 55000,
        "tri_max": 75000,
    },
    "lucrehulk": {
        "min": (-177.0797, -200.0000, -46.3787),
        "max": (177.0797, 200.0000, 46.3787),
        "tri_min": 75000,
        "tri_max": 100000,
    },
}


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    only = None
    skip_render = False
    i = 0
    while i < len(argv):
        if argv[i] == "--only" and i + 1 < len(argv):
            only = {x.strip().lower() for x in argv[i + 1].split(",") if x.strip()}
            i += 2
        elif argv[i] == "--skip-render":
            skip_render = True
            i += 1
        else:
            i += 1
    return only, skip_render


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ===========================================================================
# 1. Vectorized 2K/1K Procedural PBR Texture Synthesis Engine
# ===========================================================================

def _make_perm(seed=2017):
    rng = np.random.default_rng(seed)
    p = np.arange(256, dtype=np.int32)
    rng.shuffle(p)
    return np.concatenate([p, p])


PERM = _make_perm(2017)


def _h2(ix, iy, s=0):
    return (
        PERM[(PERM[(PERM[ix & 255] + (iy & 255)) & 255] + (s & 255)) & 255].astype(np.float32)
        * (1.0 / 255.0)
    )


def noise2(x, y, s=0):
    ix = np.floor(x).astype(np.int32)
    iy = np.floor(y).astype(np.int32)
    fx = x - ix
    fy = y - iy
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    a = _h2(ix, iy, s)
    b = _h2(ix + 1, iy, s)
    c = _h2(ix, iy + 1, s)
    d = _h2(ix + 1, iy + 1, s)
    return (a + (b - a) * ux) + ((c + (d - c) * ux) - (a + (b - a) * ux)) * uy


def fbm2(x, y, octaves=4, s=0):
    tot = np.zeros_like(x, dtype=np.float32)
    amp = 0.5
    freq = 1.0
    norm = 0.0
    for i in range(octaves):
        tot += amp * noise2(x * freq + i * 17.3, y * freq - i * 11.7, s + i * 13)
        norm += amp
        freq *= 2.02
        amp *= 0.5
    return tot / norm


def _make_staggered_grid(uu, vv, rows=8, cols=8, seed=11):
    row_f = vv * float(rows)
    row_id = np.floor(row_f).astype(np.int32)
    fy = row_f - row_id
    shift = _h2(row_id, np.zeros_like(row_id), seed) * 0.88
    scale = 0.68 + 0.68 * _h2(row_id, np.ones_like(row_id) * 5, seed + 7)
    col_f = uu * float(cols) * scale + shift
    col_id = np.floor(col_f).astype(np.int32)
    fx = col_f - col_id
    return col_id, row_id, fx, fy


def _height_to_normal(ht, strength=8.5):
    gx = (np.roll(ht, -1, axis=1) - np.roll(ht, 1, axis=1)) * 0.5
    gy = (np.roll(ht, -1, axis=0) - np.roll(ht, 1, axis=0)) * 0.5
    nx, ny, nz = -gx * strength, gy * strength, np.ones_like(gx)
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    return np.stack(
        [
            np.clip((nx * inv_l * 0.5 + 0.5) * 255.0, 0, 255),
            np.clip((ny * inv_l * 0.5 + 0.5) * 255.0, 0, 255),
            np.clip((nz * inv_l * 0.5 + 0.5) * 255.0, 0, 255),
        ],
        axis=-1,
    ).astype(np.uint8)


def _save_jpg(path, arr_u8, quality=86):
    Image.fromarray(arr_u8, mode="RGB").save(
        path, format="JPEG", quality=quality, subsampling=0, optimize=True
    )


def _load_packed(path, name, colorspace):
    img = bpy.data.images.load(path, check_existing=False)
    img.name = name
    img.colorspace_settings.name = colorspace
    img.pack()
    return img


def build_pbr_mat(name, paths, normal_strength=1.25, emit_strength=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (220, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    ta = nt.nodes.new("ShaderNodeTexImage")
    ta.location = (-360, 260)
    ta.image = _load_packed(paths["alb"], name + "_alb", "sRGB")
    nt.links.new(ta.outputs["Color"], bsdf.inputs["Base Color"])

    to = nt.nodes.new("ShaderNodeTexImage")
    to.location = (-360, 0)
    to.image = _load_packed(paths["orm"], name + "_orm", "Non-Color")
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-60, 20)
    nt.links.new(to.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.location = (-360, -260)
    tn.image = _load_packed(paths["nrm"], name + "_nrm", "Non-Color")
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.location = (-60, -240)
    nm.inputs["Strength"].default_value = normal_strength
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    if "emi" in paths and emit_strength > 0.0:
        te = nt.nodes.new("ShaderNodeTexImage")
        te.location = (-360, -520)
        te.image = _load_packed(paths["emi"], name + "_emi", "sRGB")
        nt.links.new(te.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emit_strength
    return mat


def gen_hull_pbr_set(
    prefix,
    size,
    base_rgb,
    panel_var=0.14,
    grime_amt=0.14,
    scorch_amt=0.10,
    rough_base=0.40,
    metal_base=0.62,
    seed=17,
    add_windows=False,
    win_rgb=(1.0, 0.86, 0.56),
    win_prob=0.66,
    chip_base_rgb=None,
):
    u = (np.arange(size, dtype=np.float32) + 0.5) / size
    v = (np.arange(size, dtype=np.float32) + 0.5) / size
    uu, vv = np.meshgrid(u, v)

    gx1, gy1, fx1, fy1 = _make_staggered_grid(uu, vv, rows=8, cols=7, seed=seed)
    h1 = _h2(gx1, gy1, seed + 11)
    h1b = _h2(gx1, gy1, seed + 23)

    gx2, gy2, fx2, fy2 = _make_staggered_grid(uu, vv, rows=20, cols=18, seed=seed + 37)
    h2 = _h2(gx2, gy2, seed + 47)
    h2b = _h2(gx2, gy2, seed + 59)

    gx3, gy3 = np.floor(uu * 64.0).astype(np.int32), np.floor(vv * 48.0).astype(np.int32)
    fx3, fy3 = (uu * 64.0) - gx3, (vv * 48.0) - gy3

    seam1 = ((fx1 < 0.014) | (fx1 > 0.986) | (fy1 < 0.014) | (fy1 > 0.986)).astype(np.float32)
    bevel1 = ((fx1 < 0.036) | (fx1 > 0.964) | (fy1 < 0.036) | (fy1 > 0.964)).astype(np.float32) * (1.0 - seam1)
    seam2 = ((fx2 < 0.024) | (fx2 > 0.976) | (fy2 < 0.024) | (fy2 > 0.976)).astype(np.float32) * 0.62
    seam3 = ((fx3 < 0.035) | (fy3 < 0.035)).astype(np.float32) * 0.25
    seam = np.clip(seam1 + seam2 + seam3, 0.0, 1.0)

    # Recessed mechanical vent bays (~12% of secondary plates)
    recess = (
        (h2b > 0.85) & (fx2 > 0.14) & (fx2 < 0.86) & (fy2 > 0.16) & (fy2 < 0.84)
    ).astype(np.float32)
    louver = recess * (((fy2 * 9.0) % 1.0) < 0.44).astype(np.float32)

    # Fine rivets along primary plate edges
    rx = (np.abs(fx1 - 0.052) < 0.006) | (np.abs(fx1 - 0.948) < 0.006)
    ry = (np.abs(fy1 - 0.052) < 0.006) | (np.abs(fy1 - 0.948) < 0.006)
    rdot = (
        (rx & (np.abs((fy1 * 18.0) % 1.0 - 0.5) < 0.20))
        | (ry & (np.abs((fx1 * 18.0) % 1.0 - 0.5) < 0.20))
    )
    rivets = (rdot & (seam < 0.15) & (recess < 0.5)).astype(np.float32)

    macro = fbm2(uu * 3.5, vv * 3.5, octaves=4, s=seed + 71)
    grime = fbm2(uu * 10.0, vv * 10.0, octaves=5, s=seed + 83)
    streak = fbm2(uu * 26.0, vv * 5.0, octaves=4, s=seed + 97)
    scorch = np.clip((fbm2(uu * 11.0 + 4.1, vv * 7.5 - 2.3, octaves=4, s=seed + 113) - 0.48) * 2.5, 0.0, 1.0)
    brush = noise2(uu * 240.0, vv * 36.0, s=seed + 131)

    mod = (
        1.0
        + panel_var * (h1 - 0.5) * 1.45
        + panel_var * 0.65 * (h2 - 0.5)
        + 0.10 * (macro - 0.5)
        + 0.12 * bevel1
        - 0.36 * seam
        - 0.38 * recess
        + 0.14 * louver
        - grime_amt * grime * streak
        - scorch_amt * scorch * (0.55 + 0.45 * streak)
        + 0.05 * (brush - 0.5)
        + 0.06 * rivets
    )
    mod = np.clip(mod, 0.16, 1.32)

    alb_r = np.clip(base_rgb[0] * mod, 0.03, 0.92)
    alb_g = np.clip(base_rgb[1] * mod, 0.03, 0.92)
    alb_b = np.clip(base_rgb[2] * mod, 0.03, 0.94)

    chip = np.zeros_like(uu)
    if chip_base_rgb is not None:
        chip = np.clip(((grime + bevel1 * 0.55 + seam1 * 0.25) - 0.68) * 4.0, 0.0, 1.0)
        alb_r = alb_r * (1.0 - chip) + chip_base_rgb[0] * chip
        alb_g = alb_g * (1.0 - chip) + chip_base_rgb[1] * chip
        alb_b = alb_b * (1.0 - chip) + chip_base_rgb[2] * chip

    rough = np.clip(
        rough_base
        + 0.24 * (h1b - 0.40)
        + 0.14 * (h2 - 0.50)
        + 0.22 * grime * streak
        + 0.22 * scorch
        + 0.26 * recess
        + 0.24 * seam
        - 0.16 * bevel1
        - 0.24 * chip,
        0.18,
        0.84,
    )
    metal = np.clip(
        metal_base
        + 0.16 * (h1 - 0.40)
        + 0.14 * bevel1
        + 0.42 * chip
        - 0.26 * seam
        - 0.24 * scorch
        - 0.18 * grime * streak,
        0.20,
        0.88,
    )
    ao = np.clip(
        0.95 - 0.40 * seam - 0.42 * recess * (1.0 - 0.45 * louver) - 0.14 * scorch - 0.08 * grime,
        0.24,
        1.0,
    )
    ht = np.clip(
        0.54
        + 0.14 * h1
        + 0.07 * h2
        - 0.36 * seam
        - 0.26 * recess
        + 0.15 * louver
        + 0.09 * rivets
        + 0.05 * bevel1
        - 0.10 * chip
        + 0.02 * (brush - 0.5),
        0.0,
        1.0,
    )

    paths = {
        "alb": os.path.join(TEX_TMP_DIR, prefix + "_albedo.jpg"),
        "nrm": os.path.join(TEX_TMP_DIR, prefix + "_normal.jpg"),
        "orm": os.path.join(TEX_TMP_DIR, prefix + "_orm.jpg"),
    }
    _save_jpg(paths["alb"], np.stack([alb_r * 255, alb_g * 255, alb_b * 255], axis=-1).astype(np.uint8), 86)
    _save_jpg(paths["nrm"], _height_to_normal(ht, strength=8.8), 86)
    _save_jpg(paths["orm"], np.stack([ao * 255, rough * 255, metal * 255], axis=-1).astype(np.uint8), 84)

    if add_windows:
        win_row = ((fy1 > 0.44) & (fy1 < 0.485) & (h1b > win_prob) & (recess < 0.5)).astype(np.float32)
        mull = (((uu * 240.0) % 1.0) > 0.36).astype(np.float32)
        w_id = np.floor(uu * 240.0).astype(np.int32)
        w_lit = (_h2(w_id, gy1, seed + 151) > 0.44).astype(np.float32)
        win = win_row * mull * w_lit * (1.0 - seam)
        er = win * win_rgb[0]
        eg = win * win_rgb[1]
        eb = win * win_rgb[2]
        paths["emi"] = os.path.join(TEX_TMP_DIR, prefix + "_emit.jpg")
        _save_jpg(paths["emi"], np.stack([er * 255, eg * 255, eb * 255], axis=-1).astype(np.uint8), 84)

    return paths


def gen_glow_pbr_set(prefix, core_rgb, edge_rgb, style="engine", size=256):
    u = (np.arange(size, dtype=np.float32) + 0.5) / size
    v = (np.arange(size, dtype=np.float32) + 0.5) / size
    uu, vv = np.meshgrid(u, v)
    if style == "engine":
        # Concentric turbine plasma glow + radial stator shimmer
        dx = (uu - 0.5) * 2.0
        dy = (vv - 0.5) * 2.0
        r = np.clip(np.sqrt(dx * dx + dy * dy), 0.0, 1.0)
        ang = np.arctan2(dy, dx)
        rings = 0.88 + 0.12 * np.cos(r * math.pi * 10.0)
        spokes = 0.90 + 0.10 * np.cos(ang * 12.0)
        core = np.clip(1.0 - r * 0.82, 0.0, 1.0)
        w = np.clip(core * rings * spokes, 0.15, 1.0)
        er = np.clip(edge_rgb[0] * (1.0 - w) + core_rgb[0] * w, 0.0, 1.0)
        eg = np.clip(edge_rgb[1] * (1.0 - w) + core_rgb[1] * w, 0.0, 1.0)
        eb = np.clip(edge_rgb[2] * (1.0 - w) + core_rgb[2] * w, 0.0, 1.0)
        ht = np.clip(0.5 + 0.25 * rings * spokes, 0.0, 1.0)
    else:
        # Illuminated command viewport strip with dark vertical mullion frames
        mull = (((uu * 14.0) % 1.0) > 0.14).astype(np.float32)
        h_band = ((vv > 0.12) & (vv < 0.88)).astype(np.float32)
        cell = np.floor(uu * 14.0).astype(np.int32)
        var = 0.72 + 0.28 * _h2(cell, np.zeros_like(cell), 77)
        mask = mull * h_band * var
        er = np.clip(edge_rgb[0] * (1.0 - mask) + core_rgb[0] * mask, 0.0, 1.0)
        eg = np.clip(edge_rgb[1] * (1.0 - mask) + core_rgb[1] * mask, 0.0, 1.0)
        eb = np.clip(edge_rgb[2] * (1.0 - mask) + core_rgb[2] * mask, 0.0, 1.0)
        ht = np.clip(0.35 + 0.45 * (1.0 - mull * h_band), 0.0, 1.0)

    alb_u8 = np.stack([er * 255, eg * 255, eb * 255], axis=-1).astype(np.uint8)
    orm_u8 = np.stack(
        [
            np.full((size, size), 245, dtype=np.uint8),
            np.full((size, size), 56, dtype=np.uint8),
            np.full((size, size), 32, dtype=np.uint8),
        ],
        axis=-1,
    )
    paths = {
        "alb": os.path.join(TEX_TMP_DIR, prefix + "_albedo.jpg"),
        "nrm": os.path.join(TEX_TMP_DIR, prefix + "_normal.jpg"),
        "orm": os.path.join(TEX_TMP_DIR, prefix + "_orm.jpg"),
        "emi": os.path.join(TEX_TMP_DIR, prefix + "_emit.jpg"),
    }
    _save_jpg(paths["alb"], alb_u8, 88)
    _save_jpg(paths["nrm"], _height_to_normal(ht, strength=4.5), 86)
    _save_jpg(paths["orm"], orm_u8, 84)
    _save_jpg(paths["emi"], alb_u8, 88)
    return paths


# ===========================================================================
# 2. Hard-Surface BMesh Sculpting Primitives (>= 24 Segments on Curves!)
# ===========================================================================

def bm_chamfer_box(bm, mat4, sx, sy, sz, bevel=0.0, segs=1, mat_idx=0):
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    for v in verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    if bevel > 1e-4:
        b_clamped = min(bevel, min(sx, sy, sz) * 0.42)
        edges = list({e for v in verts for e in v.link_edges})
        ret_b = bmesh.ops.bevel(
            bm, geom=edges, offset=b_clamped, segments=segs, affect="EDGES", clamp_overlap=True
        )
        verts = list({v for v in verts if v.is_valid} | {v for v in ret_b["verts"] if v.is_valid})
    for v in verts:
        v.co = mat4 @ v.co
    for f in {f for v in verts for f in v.link_faces}:
        f.material_index = mat_idx
        f.smooth = True


def bm_strut(bm, p0, p1, w, h=None, bevel=0.0, mat_idx=0, xform=None):
    if h is None:
        h = w
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    length = d.length
    if length < 1e-3:
        return
    z_ax = d.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_ax.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    x_ax = ref.cross(z_ax).normalized()
    y_ax = z_ax.cross(x_ax).normalized()
    rot = Matrix((
        (x_ax.x, y_ax.x, z_ax.x, 0.0),
        (x_ax.y, y_ax.y, z_ax.y, 0.0),
        (x_ax.z, y_ax.z, z_ax.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    mat4 = Matrix.Translation((p0 + p1) * 0.5) @ rot
    if xform is not None:
        mat4 = xform @ mat4
    bm_chamfer_box(bm, mat4, w, h, length, bevel=bevel, mat_idx=mat_idx)


def bm_cyl_between(bm, p0, p1, r0, r1=None, segs=24, mat_idx=0, xform=None, cap_ends=True):
    if r1 is None:
        r1 = r0
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    length = d.length
    if length < 1e-3:
        return
    z_ax = d.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_ax.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    x_ax = ref.cross(z_ax).normalized()
    y_ax = z_ax.cross(x_ax).normalized()
    rot = Matrix((
        (x_ax.x, y_ax.x, z_ax.x, 0.0),
        (x_ax.y, y_ax.y, z_ax.y, 0.0),
        (x_ax.z, y_ax.z, z_ax.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    mat4 = Matrix.Translation((p0 + p1) * 0.5) @ rot
    if xform is not None:
        mat4 = xform @ mat4
    ret = bmesh.ops.create_cone(
        bm,
        cap_ends=cap_ends,
        cap_tris=False,
        segments=segs,
        radius1=r0,
        radius2=r1,
        depth=length,
    )
    verts = ret["verts"]
    for v in verts:
        v.co = mat4 @ v.co
    for f in {f for v in verts for f in v.link_faces}:
        f.material_index = mat_idx
        f.smooth = True


def bm_loft_rings(bm, rings_pts, mat_idx=0, mat_caps=None, cap_start=True, cap_end=True, xform=None):
    if mat_caps is None:
        mat_caps = mat_idx
    rings = []
    for rpts in rings_pts:
        if xform is not None:
            rings.append([bm.verts.new(xform @ Vector(p)) for p in rpts])
        else:
            rings.append([bm.verts.new(Vector(p)) for p in rpts])
    n = len(rings[0])
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(n):
            ns = (s + 1) % n
            try:
                f = bm.faces.new((r0[s], r0[ns], r1[ns], r1[s]))
                f.material_index = mat_idx
                f.smooth = True
            except ValueError:
                pass
    if cap_start:
        try:
            f0 = bm.faces.new(list(reversed(rings[0])))
            f0.material_index = mat_caps
            f0.smooth = True
        except ValueError:
            pass
    if cap_end:
        try:
            f1 = bm.faces.new(rings[-1])
            f1.material_index = mat_caps
            f1.smooth = True
        except ValueError:
            pass


def bm_beveled_slab(bm, poly_xy, z_bot, z_top, bev_in=0.45, bev_z=0.35, mat_top=0, mat_side=None):
    """Extrude arbitrary convex/concave 2D polygon with chamfered top & bottom armor bevels."""
    if mat_side is None:
        mat_side = mat_top
    cx = sum(p[0] for p in poly_xy) / float(len(poly_xy))
    cy = sum(p[1] for p in poly_xy) / float(len(poly_xy))
    inset_poly = []
    for x, y in poly_xy:
        dx, dy = x - cx, y - cy
        d = math.hypot(dx, dy)
        if d > 1e-4:
            sc = max(0.25, (d - bev_in) / d)
            inset_poly.append((cx + dx * sc, cy + dy * sc))
        else:
            inset_poly.append((x, y))
    zb0 = z_bot
    zb1 = z_bot + min(bev_z, (z_top - z_bot) * 0.28)
    zt1 = z_top - min(bev_z, (z_top - z_bot) * 0.28)
    zt0 = z_top
    rings = [
        [(x, y, zb0) for (x, y) in inset_poly],
        [(x, y, zb1) for (x, y) in poly_xy],
        [(x, y, zt1) for (x, y) in poly_xy],
        [(x, y, zt0) for (x, y) in inset_poly],
    ]
    bm_loft_rings(bm, rings, mat_idx=mat_side, mat_caps=mat_top, cap_start=True, cap_end=True)


def bm_revolve_arc_y(bm, profile_rz, ang0, ang1, segs, center_xy=(0.0, 0.0), mat_idx=0, cap_ends=True):
    """Sweep closed (r, z) polygon around Z-axis (0 rad = +Y stern, +/-pi = -Y bow!)."""
    cx, cy = center_xy
    n_p = len(profile_rz)
    closed_full = abs((ang1 - ang0) - math.tau) < 1e-4
    n_steps = segs if closed_full else (segs + 1)
    rings = []
    for si in range(n_steps):
        th = ang0 + (ang1 - ang0) * (float(si) / float(segs))
        s_th = math.sin(th)
        c_th = math.cos(th)
        rings.append([bm.verts.new((cx + r * s_th, cy + r * c_th, z)) for (r, z) in profile_rz])
    for si in range(segs):
        r0 = rings[si]
        r1 = rings[(si + 1) % n_steps] if closed_full else rings[si + 1]
        for pi in range(n_p):
            npi = (pi + 1) % n_p
            f = bm.faces.new((r0[pi], r0[npi], r1[npi], r1[pi]))
            f.material_index = mat_idx
            f.smooth = True
    if not closed_full and cap_ends:
        f0 = bm.faces.new(list(reversed(rings[0])))
        f0.material_index = mat_idx
        f0.smooth = True
        f1 = bm.faces.new(rings[-1])
        f1.material_index = mat_idx
        f1.smooth = True


def bm_radiator_louver_bank(bm, mat4, sx, sy, sz, n_slats=5, mat_frame=1, mat_slat=0):
    """Recessed armored radiator housing packed with beveled cooling louver slats."""
    bm_chamfer_box(bm, mat4, sx, sy, sz, bevel=min(sx, sy, sz) * 0.14, mat_idx=mat_frame)
    for si in range(n_slats):
        frac = ((si + 0.5) / float(n_slats)) - 0.5
        ly = frac * sy * 0.80
        m_sl = mat4 @ Matrix.Translation((0.0, ly, sz * 0.28)) @ Matrix.Rotation(math.radians(22.0), 4, "X")
        bm_chamfer_box(bm, m_sl, sx * 0.84, max(0.08, (sy / n_slats) * 0.42), sz * 0.58, bevel=min(sx, sz) * 0.06, mat_idx=mat_slat)


def bm_pipe_manifold(bm, p0, p1, n_pipes=3, radius=0.22, spacing=0.55, segs=24, n_collars=4, mat_pipe=1, mat_collar=0):
    """Parallel multi-pipe starship coolant conduit bundle with bolted flange collars."""
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    if d.length < 1e-3:
        return
    tang = d.normalized()
    up = Vector((0.0, 0.0, 1.0)) if abs(tang.z) < 0.90 else Vector((1.0, 0.0, 0.0))
    side = tang.cross(up).normalized()
    for pi in range(n_pipes):
        off = (pi - 0.5 * (n_pipes - 1)) * spacing
        q0 = p0 + side * off
        q1 = p1 + side * off
        bm_cyl_between(bm, q0, q1, radius, radius, segs=segs, mat_idx=mat_pipe)
    for ci in range(n_collars):
        frac = (ci + 0.5) / float(n_collars)
        cm = p0.lerp(p1, frac)
        c_span = max(radius * 2.4, (n_pipes - 1) * spacing + radius * 2.5)
        rot = Matrix((
            (side.x, tang.x, up.x, 0.0),
            (side.y, tang.y, up.y, 0.0),
            (side.z, tang.z, up.z, 0.0),
            (0.0, 0.0, 0.0, 1.0),
        ))
        bm_chamfer_box(bm, Matrix.Translation(cm) @ rot, c_span, radius * 1.4, radius * 2.5, bevel=radius * 0.25, mat_idx=mat_collar)


def bm_sensor_spire(bm, base_pos, height, base_r=0.45, mat_body=0, mat_dark=1):
    """Multi-stage starship communications antenna mast with dish collars and cross-arms."""
    bx, by, bz = base_pos
    bm_cyl_between(bm, (bx, by, bz), (bx, by, bz + height * 0.45), base_r, base_r * 0.65, segs=24, mat_idx=mat_dark)
    bm_cyl_between(bm, (bx, by, bz + height * 0.45), (bx, by, bz + height), base_r * 0.55, base_r * 0.18, segs=24, mat_idx=mat_body)
    for fr, sr in ((0.35, base_r * 1.55), (0.68, base_r * 1.15)):
        zz = bz + height * fr
        bm_cyl_between(bm, (bx, by, zz - base_r * 0.35), (bx, by, zz + base_r * 0.35), sr, sr, segs=24, mat_idx=mat_body)
        bm_cyl_between(bm, (bx - sr * 1.9, by, zz), (bx + sr * 1.9, by, zz), base_r * 0.22, base_r * 0.22, segs=24, mat_idx=mat_dark)


def bm_engine_bell(
    bm,
    mouth_pos,
    r_glow,
    r_outer,
    length,
    segs=36,
    mat_body=0,
    mat_dark=1,
    mat_glow=2,
    mat_trim=None,
    n_fins=12,
    n_vanes=8,
    collar_rings=3,
):
    """Sculpt true AAA recessed ion engine nacelle pointing aft along +Y (mouth at mouth_pos)."""
    mx, my, mz = mouth_pos
    y_front = my - length
    recess = min(length * 0.14, r_glow * 0.44)
    lip_len = min(length * 0.14, r_outer * 0.42)

    # Multi-station revolved outer-to-inner recessed thruster shell (closed profile!)
    prof_yr = [
        (y_front, r_outer * 0.92),
        (y_front + length * 0.08, r_outer * 1.00),
        (my - lip_len * 1.35, r_outer * 1.00),
        (my - lip_len * 0.55, r_outer * 0.94),
        (my, r_outer * 0.89),
        (my, r_glow * 1.02),
        (my - recess * 0.48, r_glow * 0.98),
        (my - recess, r_glow * 0.92),
    ]
    rings = []
    for yv, rv in prof_yr:
        ring = []
        for s in range(segs):
            a = math.tau * s / segs
            ring.append(bm.verts.new((mx + rv * math.cos(a), yv, mz + rv * math.sin(a))))
        rings.append(ring)

    for ri in range(len(rings) - 1):
        r0, r1 = rings[ri], rings[ri + 1]
        m_slot = mat_body if ri < 3 else mat_dark
        for s in range(segs):
            ns = (s + 1) % segs
            f = bm.faces.new((r0[s], r0[ns], r1[ns], r1[s]))
            f.material_index = m_slot
            f.smooth = True

    f_fr = bm.faces.new(list(reversed(rings[0])))
    f_fr.material_index = mat_body
    f_fr.smooth = True

    # Vividly glowing convex turbine plasma dome recessed cleanly inside nozzle throat!
    y_glow = my - recess * 0.62
    vc = bm.verts.new((mx, my - recess * 0.24, mz))
    g_ring = [
        bm.verts.new((mx + r_glow * 0.96 * math.cos(math.tau * s / segs), y_glow, mz + r_glow * 0.96 * math.sin(math.tau * s / segs)))
        for s in range(segs)
    ]
    for s in range(segs):
        ns = (s + 1) % segs
        fg = bm.faces.new((vc, g_ring[s], g_ring[ns]))
        fg.material_index = mat_glow
        fg.smooth = True

    # Compact central turbine nose cone + slender radial stator vanes (never occluding glow!)
    bm_cyl_between(
        bm,
        (mx, y_glow - recess * 0.05, mz),
        (mx, my - recess * 0.14, mz),
        r_glow * 0.15,
        r_glow * 0.04,
        segs=24,
        mat_idx=mat_dark,
    )
    for vi in range(n_vanes):
        a = math.tau * vi / n_vanes
        p_in = (mx + math.cos(a) * r_glow * 0.16, my - recess * 0.34, mz + math.sin(a) * r_glow * 0.16)
        p_out = (mx + math.cos(a) * r_glow * 0.98, my - recess * 0.44, mz + math.sin(a) * r_glow * 0.98)
        bm_strut(bm, p_in, p_out, max(0.05, r_glow * 0.028), max(0.08, recess * 0.14), mat_idx=mat_dark)

    # Bolted structural armor expansion collar rings around barrel
    for ci in range(collar_rings):
        frac = 0.22 + 0.52 * (ci / max(1, collar_rings - 1)) if collar_rings > 1 else 0.55
        yc = y_front + length * frac
        cw = max(0.28, length * 0.055)
        cmat = mat_trim if (mat_trim is not None and ci == collar_rings - 1) else mat_dark
        bm_cyl_between(
            bm,
            (mx, yc - cw * 0.5, mz),
            (mx, yc + cw * 0.5, mz),
            r_outer * 1.055,
            r_outer * 1.055,
            segs=segs,
            mat_idx=cmat,
        )

    # External radial thrust-reverser cooling fins around engine casing
    fin_y0 = y_front + length * 0.14
    fin_y1 = my - lip_len * 0.95
    fin_len = max(0.5, fin_y1 - fin_y0)
    fin_ym = 0.5 * (fin_y0 + fin_y1)
    for fi in range(n_fins):
        a = math.tau * fi / n_fins
        ca, sa = math.cos(a), math.sin(a)
        rot_y = Matrix.Rotation(-a, 4, "Y")
        fx = mx + ca * (r_outer * 1.01)
        fz = mz + sa * (r_outer * 1.01)
        m_fin = Matrix.Translation((fx, fin_ym, fz)) @ rot_y
        bm_chamfer_box(
            bm,
            m_fin,
            max(0.14, r_outer * 0.12),
            fin_len,
            max(0.10, r_outer * 0.075),
            bevel=max(0.02, r_outer * 0.018),
            mat_idx=mat_dark if fi % 2 == 0 else mat_body,
        )


def bm_turbolaser_turret(
    bm,
    pos,
    z_sign=1.0,
    scale=1.0,
    yaw=0.0,
    elev=0.14,
    barrels=2,
    mat_hull=0,
    mat_dark=1,
):
    """Sculpt AAA rotating starship turbolaser battery (24-seg barbette + chamfered house + tapered barrels)."""
    px, py, pz = pos
    base_m = Matrix.Translation((px, py, pz)) @ Matrix.Rotation(yaw, 4, "Z")
    if z_sign < 0.0:
        base_m = base_m @ Matrix.Rotation(math.pi, 4, "Y")

    # 24-seg circular armored barbette mounting ring + upper rotating collar
    bm_cyl_between(bm, (0, 0, -0.35 * scale), (0, 0, 0.55 * scale), 1.65 * scale, 1.50 * scale, segs=24, mat_idx=mat_dark, xform=base_m)
    bm_cyl_between(bm, (0, 0, 0.55 * scale), (0, 0, 1.05 * scale), 1.38 * scale, 1.24 * scale, segs=24, mat_idx=mat_hull, xform=base_m)

    # Stepped beveled armored gun house (facing -Y forward by default!)
    bm_chamfer_box(bm, base_m @ Matrix.Translation((0.0, 0.15 * scale, 1.48 * scale)), 1.95 * scale, 2.50 * scale, 1.10 * scale, bevel=0.20 * scale, mat_idx=mat_hull)
    bm_chamfer_box(bm, base_m @ Matrix.Translation((0.0, 0.35 * scale, 2.02 * scale)), 1.35 * scale, 1.75 * scale, 0.45 * scale, bevel=0.12 * scale, mat_idx=mat_dark)
    # Side recoil trunnion blisters
    for sx in (-1.0, 1.0):
        bm_cyl_between(
            bm,
            (sx * 0.90 * scale, -0.25 * scale, 1.48 * scale),
            (sx * 1.24 * scale, -0.25 * scale, 1.48 * scale),
            0.44 * scale, 0.36 * scale, segs=24, mat_idx=mat_dark, xform=base_m,
        )

    # Tapered 24-seg twin or quad turbolaser barrels with recoil sleeves & muzzle collars
    gun_m = base_m @ Matrix.Translation((0.0, -0.65 * scale, 1.52 * scale)) @ Matrix.Rotation(elev, 4, "X")
    if barrels == 2:
        offsets = [(-0.46 * scale, 0.0), (0.46 * scale, 0.0)]
    else:
        offsets = [
            (-0.56 * scale, 0.16 * scale),
            (-0.20 * scale, -0.16 * scale),
            (0.20 * scale, -0.16 * scale),
            (0.56 * scale, 0.16 * scale),
        ]
    for ox, oz in offsets:
        # Heavy recoil jacket
        bm_cyl_between(bm, (ox, 0.15 * scale, oz), (ox, -1.55 * scale, oz), 0.24 * scale, 0.20 * scale, segs=24, mat_idx=mat_dark, xform=gun_m)
        # Main tapered barrel
        bm_cyl_between(bm, (ox, -1.50 * scale, oz), (ox, -4.10 * scale, oz), 0.15 * scale, 0.095 * scale, segs=24, mat_idx=mat_dark, xform=gun_m)
        # Muzzle flash collar
        bm_cyl_between(bm, (ox, -3.75 * scale, oz), (ox, -4.18 * scale, oz), 0.14 * scale, 0.12 * scale, segs=24, mat_idx=mat_hull, xform=gun_m)


def bm_curved_rect_dish(bm, xform, width, height, depth, nx=12, nz=8, mat_front=0, mat_back=1):
    """Curved parabolic rectangular sensor dish (iconic CR90 Tantive IV radar dish!)."""
    fgrid = []
    bgrid = []
    thick = max(0.14, depth * 0.24)
    for iz in range(nz + 1):
        vz = (iz / float(nz)) * 2.0 - 1.0
        frow = []
        brow = []
        for ix in range(nx + 1):
            vx = (ix / float(nx)) * 2.0 - 1.0
            y_curv = -depth * (vx * vx * 0.72 + vz * vz * 0.28)
            x_p = vx * width * 0.5
            z_p = vz * height * 0.5
            frow.append(bm.verts.new(xform @ Vector((x_p, y_curv, z_p))))
            brow.append(bm.verts.new(xform @ Vector((x_p, y_curv + thick, z_p))))
        fgrid.append(frow)
        bgrid.append(brow)
    for iz in range(nz):
        for ix in range(nx):
            ff = bm.faces.new((fgrid[iz][ix], fgrid[iz][ix + 1], fgrid[iz + 1][ix + 1], fgrid[iz + 1][ix]))
            ff.material_index = mat_front
            ff.smooth = True
            fb = bm.faces.new((bgrid[iz][ix], bgrid[iz + 1][ix], bgrid[iz + 1][ix + 1], bgrid[iz][ix + 1]))
            fb.material_index = mat_back
            fb.smooth = True
    # Stitch rim edges
    for ix in range(nx):
        bm.faces.new((fgrid[0][ix], bgrid[0][ix], bgrid[0][ix + 1], fgrid[0][ix + 1])).material_index = mat_back
        bm.faces.new((fgrid[nz][ix], fgrid[nz][ix + 1], bgrid[nz][ix + 1], bgrid[nz][ix])).material_index = mat_back
    for iz in range(nz):
        bm.faces.new((fgrid[iz][0], fgrid[iz + 1][0], bgrid[iz + 1][0], bgrid[iz][0])).material_index = mat_back
        bm.faces.new((fgrid[iz][nx], bgrid[iz][nx], bgrid[iz + 1][nx], fgrid[iz + 1][nx])).material_index = mat_back
    # Central feed horn + diagonal tripod struts
    bm_cyl_between(bm, (0, 0.1, 0), (0, -depth * 1.75, 0), height * 0.09, height * 0.04, segs=24, mat_idx=mat_back, xform=xform)
    for sx in (-1.0, 1.0):
        bm_strut(bm, (sx * width * 0.36, -depth * 0.42, 0.0), (0.0, -depth * 1.65, 0.0), height * 0.05, height * 0.05, mat_idx=mat_back, xform=xform)


def bm_circular_dish(bm, xform, radius, depth, segs=24, mat_front=0, mat_back=1):
    """True concave 24-segment circular parabolic sensor dish with feed mast."""
    fracs = [0.0, 0.25, 0.55, 0.82, 1.0]
    frings, brings = [], []
    thick = max(0.25, radius * 0.10)
    for ri, fr in enumerate(fracs):
        rr = fr * radius
        zf = depth * (fr * fr)
        zb = zf - thick * (1.2 - 0.5 * fr)
        if ri == 0:
            frings.append([bm.verts.new(xform @ Vector((0, 0, zf)))])
            brings.append([bm.verts.new(xform @ Vector((0, 0, zb)))])
        else:
            fr_l, br_l = [], []
            for s in range(segs):
                a = math.tau * s / segs
                fr_l.append(bm.verts.new(xform @ Vector((rr * math.cos(a), rr * math.sin(a), zf))))
                br_l.append(bm.verts.new(xform @ Vector((rr * math.cos(a), rr * math.sin(a), zb))))
            frings.append(fr_l)
            brings.append(br_l)
    cf, cb = frings[0][0], brings[0][0]
    for s in range(segs):
        ns = (s + 1) % segs
        bm.faces.new((cf, frings[1][s], frings[1][ns])).material_index = mat_front
        bm.faces.new((cb, brings[1][ns], brings[1][s])).material_index = mat_back
    for ri in range(1, len(fracs) - 1):
        for s in range(segs):
            ns = (s + 1) % segs
            f1 = bm.faces.new((frings[ri][s], frings[ri + 1][s], frings[ri + 1][ns], frings[ri][ns]))
            f1.material_index = mat_front
            f1.smooth = True
            f2 = bm.faces.new((brings[ri][s], brings[ri][ns], brings[ri + 1][ns], brings[ri + 1][s]))
            f2.material_index = mat_back
            f2.smooth = True
    for s in range(segs):
        ns = (s + 1) % segs
        f3 = bm.faces.new((frings[-1][s], brings[-1][s], brings[-1][ns], frings[-1][ns]))
        f3.material_index = mat_back
        f3.smooth = True
    bm_cyl_between(bm, (0, 0, 0), (0, 0, depth + radius * 0.55), radius * 0.08, radius * 0.03, segs=24, mat_idx=mat_back, xform=xform)


def add_smart_uvs(bm, uv_layer, scale=0.04, glow_mat_indices=()):
    """Triplanar box UVs for armor/hull + radial/planar UVs for glowing engines/windows."""
    glow_set = set(glow_mat_indices)
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        if f.material_index in glow_set:
            # Map glow faces nicely across [0.1..0.9] UV space
            vs = [l.vert.co for l in f.loops]
            c = sum(vs, Vector((0, 0, 0))) / float(len(vs))
            for l in f.loops:
                p = l.vert.co
                if ay >= ax and ay >= az:
                    l[uv_layer].uv = (0.5 + (p.x - c.x) * 0.14, 0.5 + (p.z - c.z) * 0.14)
                else:
                    l[uv_layer].uv = (p.x * scale * 2.5, p.y * scale * 2.5 + p.z * scale * 2.5)
        else:
            for l in f.loops:
                p = l.vert.co
                if az >= ax and az >= ay:
                    l[uv_layer].uv = (p.x * scale + 0.13, p.y * scale + 0.07)
                elif ax >= ay and ax >= az:
                    l[uv_layer].uv = (p.y * scale + 0.29, p.z * scale + 0.17)
                else:
                    l[uv_layer].uv = (p.x * scale + 0.43, p.z * scale + 0.23)


def finalize_and_export(bm, uv_layer, mats, obj_name, glb_path, uv_scale=0.04, glow_mats=(), target_key=None):
    add_smart_uvs(bm, uv_layer, scale=uv_scale, glow_mat_indices=glow_mats)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    # Check AABB before creating object
    xs = [v.co.x for v in bm.verts]
    ys = [v.co.y for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    bmin = (min(xs), min(ys), min(zs))
    bmax = (max(xs), max(ys), max(zs))
    bsize = (bmax[0] - bmin[0], bmax[1] - bmin[1], bmax[2] - bmin[2])
    bctr = (0.5 * (bmin[0] + bmax[0]), 0.5 * (bmin[1] + bmax[1]), 0.5 * (bmin[2] + bmax[2]))

    mesh = bpy.data.meshes.new(obj_name)
    bm.to_mesh(mesh)
    bm.free()
    for m in mats:
        mesh.materials.append(m)

    obj = bpy.data.objects.new(obj_name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    mod.split_angle = math.radians(38.0)

    # Evaluate final triangle count after modifier
    deps = bpy.context.evaluated_depsgraph_get()
    eo = obj.evaluated_get(deps)
    me_eval = eo.to_mesh()
    me_eval.calc_loop_triangles()
    tri_count = len(me_eval.loop_triangles)
    vert_count = len(me_eval.vertices)
    eo.to_mesh_clear()

    print(
        "[%s] tris=%d verts=%d min=(%.3f,%.3f,%.3f) max=(%.3f,%.3f,%.3f) size=(%.3f,%.3f,%.3f)"
        % (obj_name, tri_count, vert_count, bmin[0], bmin[1], bmin[2], bmax[0], bmax[1], bmax[2], bsize[0], bsize[1], bsize[2])
    )

    if target_key is not None and target_key in EXPECTED_BOUNDS:
        eb = EXPECTED_BOUNDS[target_key]
        for ax_i, ax_n in enumerate(("X", "Y", "Z")):
            exp_sz = eb["max"][ax_i] - eb["min"][ax_i]
            err_min = abs(bmin[ax_i] - eb["min"][ax_i]) / exp_sz
            err_max = abs(bmax[ax_i] - eb["max"][ax_i]) / exp_sz
            assert err_min < 0.025 and err_max < 0.025, (
                "%s %s-axis AABB mismatch! got [%.3f, %.3f] expected [%.3f, %.3f]"
                % (target_key, ax_n, bmin[ax_i], bmax[ax_i], eb["min"][ax_i], eb["max"][ax_i])
            )
        assert eb["tri_min"] <= tri_count <= eb["tri_max"], (
            "%s triangle count %d outside AAA budget [%d, %d]!"
            % (target_key, tri_count, eb["tri_min"], eb["tri_max"])
        )

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.gltf(
        filepath=glb_path,
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_yup=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_jpeg_quality=85,
    )
    mb = os.path.getsize(glb_path) / (1024.0 * 1024.0)
    print("Exported %s (%.2f MB)" % (glb_path, mb))
    return {
        "name": target_key or obj_name,
        "glb": glb_path,
        "tris": tri_count,
        "verts": vert_count,
        "mb": round(mb, 2),
        "min": [round(x, 4) for x in bmin],
        "max": [round(x, 4) for x in bmax],
        "size": [round(x, 4) for x in bsize],
        "center": [round(x, 4) for x in bctr],
    }


# ===========================================================================
# 3. SHIP 1: AAA Imperial Arquitens Light Cruiser (assets/fotg/arquitens.glb)
#    Exact Bounds: X[-27.56, +27.56], Y[-67.50, +67.50], Z[-12.47, +12.47]
#    Exact 3 Stern Nozzles (ship_catalog.gd):
#      (-19.82, +67.3, -2.91), (0.0, +67.3, -2.91), (+19.82, +67.3, -2.91), r=4.3
# ===========================================================================

def build_arquitens_aaa():
    t0 = time.time()
    clear_scene()

    p_hull = gen_hull_pbr_set(
        "arq_hull", 2048, base_rgb=(0.56, 0.59, 0.63), panel_var=0.16,
        grime_amt=0.18, scorch_amt=0.14, rough_base=0.40, metal_base=0.58,
        seed=101, add_windows=True, win_rgb=(0.90, 0.96, 1.0), win_prob=0.72,
    )
    p_dark = gen_hull_pbr_set(
        "arq_dark", 1024, base_rgb=(0.20, 0.23, 0.27), panel_var=0.12,
        grime_amt=0.16, scorch_amt=0.12, rough_base=0.44, metal_base=0.76,
        seed=131, add_windows=False,
    )
    p_trim = gen_hull_pbr_set(
        "arq_trim", 1024, base_rgb=(0.36, 0.40, 0.45), panel_var=0.14,
        grime_amt=0.18, scorch_amt=0.14, rough_base=0.36, metal_base=0.68,
        seed=157, add_windows=False,
    )
    p_eng = gen_glow_pbr_set("arq_eng_cyan", (0.78, 0.96, 1.0), (0.18, 0.66, 1.0), style="engine")
    p_win = gen_glow_pbr_set("arq_bridge_win", (0.94, 0.97, 1.0), (0.16, 0.20, 0.26), style="window")

    # Material slots: 0=Hull, 1=DarkTrench, 2=SlateTrim, 3=EngineCyan, 4=BridgeWindow
    mats = [
        build_pbr_mat("Mat_Arq_ImperialHull", p_hull, normal_strength=1.30, emit_strength=1.8),
        build_pbr_mat("Mat_Arq_DarkTrench", p_dark, normal_strength=1.25, emit_strength=0.0),
        build_pbr_mat("Mat_Arq_ArmorTrim", p_trim, normal_strength=1.20, emit_strength=0.0),
        build_pbr_mat("Mat_Arq_EngineCyan", p_eng, normal_strength=0.6, emit_strength=4.2),
        build_pbr_mat("Mat_Arq_BridgeWin", p_win, normal_strength=0.8, emit_strength=2.8),
    ]

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    # Helper: outer half-width & thickness profile of the Arquitens wedge hull along Y
    def hull_outer_x(y):
        if y <= 5.0:
            # Linear-curved arrowhead sweep from prow tip (-67.5, 7.8) to wide wingtip (+5.0, 26.8)
            t = (y + 67.5) / 72.5
            return 7.6 + 19.2 * math.pow(t, 0.94)
        elif y <= 14.0:
            # Broad wingtip shoulder
            t = (y - 5.0) / 9.0
            return 26.8 - 2.4 * t
        elif y <= 34.0:
            # Sharp inward stern waist taper
            t = (y - 14.0) / 20.0
            return 24.4 - 13.0 * t
        else:
            return 11.4

    # 1. SPLIT-PROW ARROWHEAD MAIN HULL (Multi-layered: dorsal plate, recessed trench, ventral plate!)
    #    Build left & right forward prongs (-67.5 .. -35.5) flanking the iconic central docking bay slot,
    #    then unified broad triangular mid-hull (-35.5 .. +36.0)!
    prong_ys = [-67.5, -60.0, -51.0, -42.0, -35.5]
    for sx in (-1.0, 1.0):
        # Upper dorsal beveled armor prong + lower ventral beveled prong + recessed mid-trench core
        for layer, z_off_lo, z_off_hi, x_in_d, x_out_d, m_i in (
            ("dorsal", 0.35, 1.0, 0.0, 0.0, 0),
            ("trench", -0.35, 0.38, 0.55, -1.15, 1),
            ("ventral", -1.0, -0.32, 0.0, 0.0, 0),
        ):
            rings = []
            for y in prong_ys:
                t = (y + 67.5) / 32.0
                x_in = (2.15 + 0.95 * t) + x_in_d
                x_out = hull_outer_x(y) + x_out_d
                z_top = -0.15 + 3.45 * t
                z_bot = -4.65 - 0.95 * t
                zm = 0.5 * (z_top + z_bot)
                zh = 0.5 * (z_top - z_bot)
                zl = zm + zh * z_off_lo
                zu = zm + zh * z_off_hi
                # 6-point chamfered trapezoidal cross-section per prong
                if sx > 0:
                    pts = [
                        (x_in, y, zl + 0.25),
                        (x_in + 0.45, y, zl),
                        (x_out - 0.55, y, zl + 0.15),
                        (x_out, y, 0.5 * (zl + zu)),
                        (x_out - 0.55, y, zu - 0.15),
                        (x_in + 0.45, y, zu),
                        (x_in, y, zu - 0.25),
                    ]
                else:
                    pts = [
                        (-x_in, y, zu - 0.25),
                        (-(x_in + 0.45), y, zu),
                        (-(x_out - 0.55), y, zu - 0.15),
                        (-x_out, y, 0.5 * (zl + zu)),
                        (-(x_out - 0.55), y, zl + 0.15),
                        (-(x_in + 0.45), y, zl),
                        (-x_in, y, zl + 0.25),
                    ]
                rings.append(pts)
            bm_loft_rings(bm, rings, mat_idx=m_i, mat_caps=1 if layer == "trench" else m_i)

        # Raised beveled armor shoulder plates along top of each forward prong
        for k in range(3):
            y0 = -64.0 + k * 9.5
            y1 = y0 + 7.5
            ym = 0.5 * (y0 + y1)
            t = (ym + 67.5) / 32.0
            x_in = 2.6 + 0.8 * t
            x_out = hull_outer_x(ym) - 1.8
            xm = 0.5 * (x_in + x_out)
            xw = max(1.8, (x_out - x_in) * 0.85)
            z_d = -0.15 + 3.45 * t + 0.42
            bm_chamfer_box(bm, Matrix.Translation((sx * xm, ym, z_d)), xw, 7.2, 0.95, bevel=0.22, mat_idx=2 if k == 1 else 0)

        # Forward concussion-missile launch tubes recessed in inner prow wall
        bm_cyl_between(bm, (sx * 2.55, -62.0, -2.35), (sx * 2.55, -67.1, -2.35), 0.72, 0.62, segs=24, mat_idx=1)
        # Inner docking-channel launch guide rails + amber/cyan strip
        bm_chamfer_box(bm, Matrix.Translation((sx * 2.35, -51.0, -1.6)), 0.55, 29.0, 0.65, bevel=0.12, mat_idx=1)
        bm_chamfer_box(bm, Matrix.Translation((sx * 2.25, -51.0, -0.7)), 0.25, 26.0, 0.28, bevel=0.0, mat_idx=4)

    # Recessed central forward docking bay blast doors at aft of split-prow slot (Y = -36.0)
    bm_chamfer_box(bm, Matrix.Translation((0.0, -35.8, -1.2)), 6.6, 2.2, 5.4, bevel=0.35, mat_idx=1)
    bm_chamfer_box(bm, Matrix.Translation((0.0, -37.0, -1.0)), 4.6, 0.5, 2.6, bevel=0.0, mat_idx=4)
    for sx in (-1.0, 1.0):
        bm_chamfer_box(bm, Matrix.Translation((sx * 2.4, -36.8, -1.1)), 0.65, 1.4, 4.6, bevel=0.14, mat_idx=2)

    # 2. MAIN UNIFIED ARROWHEAD MID-HULL (Y = -36.0 .. +36.0)
    mid_stations = [
        # (y, half_x, z_bot, z_top, spine_z_top, keel_z_bot)
        (-36.0, 16.5, -5.60, 3.25, 4.20, -5.90),
        (-24.0, 20.6, -5.85, 4.35, 5.55, -6.40),
        (-10.0, 24.4, -6.55, 5.20, 6.60, -8.80),
        (5.0, 26.75, -7.10, 5.65, 7.10, -12.47),
        (14.0, 24.4, -6.80, 5.40, 6.80, -10.80),
        (24.0, 17.5, -6.40, 4.60, 6.10, -9.10),
        (36.0, 11.4, -6.20, 3.60, 4.90, -7.80),
    ]

    # Dorsal beveled armored hull wedge
    d_rings, t_rings, v_rings = [], [], []
    for y, hx, zb, zt, szt, kzb in mid_stations:
        # Dorsal upper hull (Z from +0.4 to zt / szt)
        d_rings.append([
            (-hx, y, 0.55),
            (-hx * 0.88, y, zt * 0.72),
            (-hx * 0.34, y, zt),
            (0.0, y, szt),
            (hx * 0.34, y, zt),
            (hx * 0.88, y, zt * 0.72),
            (hx, y, 0.55),
            (hx * 0.92, y, 0.20),
            (-hx * 0.92, y, 0.20),
        ])
        # Recessed dark structural perimeter trench core (inset by 1.65m!)
        thx = hx - 1.65
        t_rings.append([
            (-thx, y, -2.35),
            (thx, y, -2.35),
            (thx, y, 0.45),
            (-thx, y, 0.45),
        ])
        # Ventral beveled armor hull & deep central reactor keel
        v_rings.append([
            (-hx * 0.92, y, -2.10),
            (hx * 0.92, y, -2.10),
            (hx, y, -2.55),
            (hx * 0.84, y, zb * 0.78),
            (hx * 0.32, y, zb),
            (0.0, y, kzb),
            (-hx * 0.32, y, zb),
            (-hx * 0.84, y, zb * 0.78),
            (-hx, y, -2.55),
        ])

    bm_loft_rings(bm, d_rings, mat_idx=0, mat_caps=1)
    bm_loft_rings(bm, t_rings, mat_idx=1, mat_caps=1)
    bm_loft_rings(bm, v_rings, mat_idx=0, mat_caps=1)

    # Dense perimeter trench ribs, dual coolant manifolds, louver banks & tiny illuminated viewport rows!
    for ti in range(44):
        y = -35.0 + ti * 1.60
        hx = hull_outer_x(y)
        for sx in (-1.0, 1.0):
            # Vertical dark armored stanchion rib bridging upper & lower hull lips
            bm_chamfer_box(bm, Matrix.Translation((sx * (hx - 0.95), y, -0.95)), 1.45, 0.55, 2.75, bevel=0.14, segs=2, mat_idx=2 if ti % 3 == 0 else 1)
            # Dual horizontal conduit pipe segments & tiny viewport slits tucked in trench
            if ti % 2 == 0:
                bm_cyl_between(bm, (sx * (hx - 1.25), y, -0.35), (sx * (hx - 1.25), y + 1.58, -0.35), 0.24, 0.24, segs=24, mat_idx=1)
                bm_cyl_between(bm, (sx * (hx - 1.32), y, -1.65), (sx * (hx - 1.32), y + 1.58, -1.65), 0.20, 0.20, segs=24, mat_idx=2)
            if ti % 3 == 1 and y < 24.0:
                bm_chamfer_box(bm, Matrix.Translation((sx * (hx - 1.45), y + 0.8, -1.05)), 0.35, 1.25, 0.42, bevel=0.0, mat_idx=4)

    # Detailed forward split-prow inner docking trench arches, louver vents & TIE-launch clamps!
    for di in range(11):
        dy = -64.5 + di * 2.65
        for sx in (-1.0, 1.0):
            x_in = 2.15 + 0.95 * ((dy + 67.5) / 32.0)
            bm_chamfer_box(bm, Matrix.Translation((sx * (x_in + 0.15), dy, -1.55)), 0.75, 0.65, 3.6, bevel=0.12, segs=2, mat_idx=2 if di % 2 == 0 else 1)
            if di % 3 == 1:
                bm_cyl_between(bm, (sx * (x_in + 0.4), dy, -2.6), (sx * (x_in - 0.35), dy, -2.6), 0.32, 0.18, segs=24, mat_idx=1)

    # 3. STEPPED DORSAL ARMOR DECK PLATES & CENTERLINE SPINE RIDGE
    bm_chamfer_box(bm, Matrix.Translation((0.0, -14.0, 6.2)), 5.4, 44.0, 1.8, bevel=0.45, segs=2, mat_idx=2)
    bm_chamfer_box(bm, Matrix.Translation((0.0, -16.0, 7.15)), 3.2, 36.0, 0.85, bevel=0.22, segs=2, mat_idx=0)
    for k in range(12):
        yk = -33.0 + k * 3.55
        bm_chamfer_box(bm, Matrix.Translation((0.0, yk, 7.55)), 4.1, 1.25, 0.55, bevel=0.14, segs=2, mat_idx=1)
    # Flanking angled dorsal terraced deck plates (port & starboard, strictly inset inside wedge!)
    for sx in (-1.0, 1.0):
        for y0, y1, xi, xo, zd, mi in (
            (-30.0, -16.0, 3.8, 13.6, 4.75, 0),
            (-15.0, 2.0, 4.2, 18.8, 5.75, 2),
            (3.0, 14.5, 4.8, 18.2, 5.85, 0),
            (-26.0, -18.0, 5.2, 12.6, 5.25, 1),
            (-11.0, -1.0, 6.2, 16.4, 6.25, 0),
        ):
            ym = 0.5 * (y0 + y1)
            xm = 0.5 * (xi + xo)
            bm_chamfer_box(bm, Matrix.Translation((sx * xm, ym, zd)), (xo - xi), (y1 - y0), 0.95, bevel=0.26, segs=2, mat_idx=mi)
        # Dorsal & ventral recessed radiator louver banks along armor wedges
        for ly, lx, lz in ((-46.0, 6.8, 2.2), (-22.0, 9.8, 5.3), (-4.0, 11.8, 6.3), (10.5, 12.6, 6.1)):
            bm_radiator_louver_bank(bm, Matrix.Translation((sx * lx, ly, lz)), 3.6, 5.8, 0.72, n_slats=6, mat_frame=1, mat_slat=2)
            bm_radiator_louver_bank(bm, Matrix.Translation((sx * lx, ly, -lz - 0.8)) @ Matrix.Rotation(math.pi, 4, "Y"), 3.4, 5.2, 0.68, n_slats=5, mat_frame=1, mat_slat=2)
        # Side cylindrical docking/airlock pods at wide wingtips (reaching EXACT X = +/-27.558!)
        bm_cyl_between(bm, (sx * 23.0, 5.2, -1.1), (sx * 27.558, 5.2, -1.1), 2.85, 2.45, segs=36, mat_idx=2)
        bm_cyl_between(bm, (sx * 26.8, 5.2, -1.1), (sx * 27.52, 5.2, -1.1), 1.95, 1.85, segs=36, mat_idx=1)
        bm_cyl_between(bm, (sx * 24.5, 5.2, -1.1), (sx * 25.4, 5.2, -1.1), 3.05, 3.05, segs=36, mat_idx=1)
        for ai in range(8):
            aa = math.tau * ai / 8.0
            bm_chamfer_box(bm, Matrix.Translation((sx * 26.9, 5.2 + math.cos(aa) * 2.15, -1.1 + math.sin(aa) * 2.15)), 0.65, 0.48, 0.48, bevel=0.08, mat_idx=0)
        bm_cyl_between(bm, (sx * 24.5, 1.5, 0.2), (sx * 26.8, -3.5, 0.2), 0.28, 0.14, segs=24, mat_idx=1)
        bm_cyl_between(bm, (sx * 24.5, 9.0, 0.2), (sx * 26.4, 13.5, 0.2), 0.28, 0.14, segs=24, mat_idx=1)

    # 4. ICONIC IMPERIAL ARQUITENS STEPPED SUPERSTRUCTURE & BRIDGE TOWER (Z up to +12.470!)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 15.5, 7.10)), 17.5, 21.0, 3.0, bevel=0.65, segs=2, mat_idx=0)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 17.0, 8.65)), 12.8, 15.5, 1.85, bevel=0.45, segs=2, mat_idx=2)
    # Recessed slender superstructure perimeter window slits tucked under chamfered brow
    for sx in (-1.0, 1.0):
        bm_chamfer_box(bm, Matrix.Translation((sx * 8.72, 15.5, 7.62)), 0.48, 14.4, 0.30, bevel=0.06, mat_idx=1)
        bm_chamfer_box(bm, Matrix.Translation((sx * 8.72, 15.5, 7.02)), 0.48, 14.4, 0.26, bevel=0.06, mat_idx=1)
        bm_chamfer_box(bm, Matrix.Translation((sx * 8.74, 15.5, 7.32)), 0.24, 13.6, 0.28, bevel=0.0, mat_idx=4)
        for my_s in (-4.2, -1.4, 1.4, 4.2):
            bm_chamfer_box(bm, Matrix.Translation((sx * 8.80, 15.5 + my_s, 7.32)), 0.20, 0.26, 0.44, bevel=0.04, mat_idx=1)
        bm_strut(bm, (sx * 14.0, 10.0, 5.4), (sx * 7.8, 12.0, 8.5), 2.4, 1.8, bevel=0.35, mat_idx=0)
        bm_strut(bm, (sx * 12.2, 22.0, 5.0), (sx * 6.8, 20.5, 8.4), 2.2, 1.8, bevel=0.35, mat_idx=0)
        bm_radiator_louver_bank(bm, Matrix.Translation((sx * 4.4, 27.6, 6.2)), 5.2, 7.8, 1.25, n_slats=7, mat_frame=1, mat_slat=2)
        bm_sensor_spire(bm, (sx * 6.8, 10.5, 8.4), height=2.6, base_r=0.32, mat_body=0, mat_dark=1)

    # Tapered Imperial command bridge neck
    bm_chamfer_box(bm, Matrix.Translation((0.0, 18.2, 9.85)), 5.8, 6.8, 2.35, bevel=0.42, segs=2, mat_idx=1)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 18.4, 9.95)), 4.4, 5.2, 2.10, bevel=0.35, segs=2, mat_idx=0)

    # Classic broad chamfered Imperial T-head command bridge (reaching EXACT Z = +12.470!)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 17.8, 11.38)), 13.8, 6.4, 2.18, bevel=0.48, segs=2, mat_idx=0)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 18.2, 12.26)), 10.6, 4.6, 0.42, bevel=0.14, segs=2, mat_idx=2)
    # Proud framed panoramic Imperial forward command bridge viewport (-Y face, 100% UNOBSTRUCTED!)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 14.38, 11.86)), 11.2, 0.65, 0.28, bevel=0.06, mat_idx=1)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 14.38, 10.98)), 11.2, 0.65, 0.28, bevel=0.06, mat_idx=1)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 14.38, 11.42)), 10.4, 0.30, 0.60, bevel=0.0, mat_idx=4)
    for mx_w in (-4.8, -2.4, 0.0, 2.4, 4.8):
        bm_chamfer_box(bm, Matrix.Translation((mx_w, 14.24, 11.42)), 0.28, 0.30, 0.78, bevel=0.05, mat_idx=1)
    # Dual dorsal sensor/targeting domes + aft comm-mast on bridge crown
    for sx in (-1.0, 1.0):
        bm_cyl_between(bm, (sx * 4.2, 17.8, 12.10), (sx * 4.2, 17.8, 12.47), 1.35, 0.95, segs=28, mat_idx=2)
        bm_cyl_between(bm, (sx * 6.5, 19.2, 11.4), (sx * 7.8, 19.2, 11.4), 0.72, 0.55, segs=24, mat_idx=1)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 21.6, 11.2)), 1.6, 2.2, 1.8, bevel=0.25, segs=2, mat_idx=1)

    # Ventral reactor bulb & command sensor keel (reaching EXACT Z = -12.470!)
    bm_cyl_between(bm, (0.0, 5.2, -9.2), (0.0, 5.2, -12.47), 6.2, 2.8, segs=36, mat_idx=2)
    bm_cyl_between(bm, (0.0, 5.2, -10.8), (0.0, 5.2, -11.5), 5.2, 5.2, segs=36, mat_idx=1)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 12.0, -9.4)), 9.6, 16.0, 3.2, bevel=0.75, segs=2, mat_idx=0)
    bm_chamfer_box(bm, Matrix.Translation((0.0, -5.0, -7.2)), 8.2, 18.0, 2.2, bevel=0.55, segs=2, mat_idx=2)

    # 5. 4 DUAL HEAVY TURBOLASER TURRETS (2 Dorsal + 2 Ventral) + 4 QUAD POINT-DEFENSE BATTERIES
    for sx in (-1.0, 1.0):
        bm_turbolaser_turret(bm, (sx * 8.4, -32.5, 3.45), z_sign=1.0, scale=1.22, yaw=sx * 0.14, elev=0.10, barrels=2, mat_hull=0, mat_dark=1)
        bm_turbolaser_turret(bm, (sx * 8.4, -32.5, -5.35), z_sign=-1.0, scale=1.18, yaw=-sx * 0.14, elev=0.10, barrels=2, mat_hull=0, mat_dark=1)
        bm_turbolaser_turret(bm, (sx * 13.8, -8.5, 5.35), z_sign=1.0, scale=1.35, yaw=sx * 0.22, elev=0.12, barrels=2, mat_hull=0, mat_dark=1)
        bm_turbolaser_turret(bm, (sx * 13.8, -8.5, -6.35), z_sign=-1.0, scale=1.30, yaw=-sx * 0.22, elev=0.12, barrels=2, mat_hull=0, mat_dark=1)
        bm_turbolaser_turret(bm, (sx * 19.2, 2.0, 4.90), z_sign=1.0, scale=0.78, yaw=sx * 0.45, elev=0.18, barrels=4, mat_hull=2, mat_dark=1)
        bm_turbolaser_turret(bm, (sx * 10.2, 26.0, 4.75), z_sign=1.0, scale=0.72, yaw=sx * 0.85, elev=0.16, barrels=4, mat_hull=2, mat_dark=1)

    # 6. MASSIVE ARMORED STERN ENGINE YOKE & 3 BEVELED ION ENGINE NACELLES
    #    Exact ship_catalog.gd nozzles: (-19.82, 67.3, -2.91), (0.0, 67.3, -2.91), (+19.82, 67.3, -2.91), r=4.3
    bm_chamfer_box(bm, Matrix.Translation((0.0, 50.5, -2.85)), 38.0, 17.5, 9.6, bevel=1.35, segs=2, mat_idx=0)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 51.0, -2.85)), 32.0, 12.0, 10.6, bevel=1.10, segs=2, mat_idx=2)
    for sx in (-1.0, 1.0):
        bm_strut(bm, (sx * 9.5, 31.0, -2.85), (sx * 19.5, 45.5, -2.85), 7.8, 7.2, bevel=1.0, mat_idx=0)
        bm_strut(bm, (sx * 10.5, 35.0, -2.85), (sx * 18.8, 49.0, -2.85), 4.5, 8.2, bevel=0.6, mat_idx=2)
        bm_radiator_louver_bank(bm, Matrix.Translation((sx * 10.2, 49.5, 2.3)), 7.2, 11.5, 1.35, n_slats=7, mat_frame=1, mat_slat=2)
        bm_radiator_louver_bank(bm, Matrix.Translation((sx * 10.2, 49.5, -8.0)) @ Matrix.Rotation(math.pi, 4, "Y"), 7.2, 11.5, 1.35, n_slats=7, mat_frame=1, mat_slat=2)
        # External thrust-vector hydraulic actuators bracing outboard engine pods
        for sz in (-1.0, 1.0):
            bm_cyl_between(bm, (sx * 12.5, 53.0, -2.91 + sz * 3.8), (sx * 17.2, 58.5, -2.91 + sz * 4.8), 0.72, 0.56, segs=24, mat_idx=1)

    # 3 Monumental 48-segment Beveled Ion Engine Bells!
    for sx in (-1.0, 1.0):
        bm_engine_bell(
            bm,
            mouth_pos=(sx * 19.82, 67.50, -2.91),
            r_glow=4.30,
            r_outer=5.75,
            length=25.5,
            segs=48,
            mat_body=0,
            mat_dark=1,
            mat_glow=3,
            mat_trim=2,
            n_fins=18,
            n_vanes=12,
            collar_rings=4,
        )
        bm_cyl_between(bm, (sx * 19.82, 39.2, -2.91), (sx * 19.82, 42.4, -2.91), 3.6, 5.4, segs=48, mat_idx=2)
    bm_engine_bell(
        bm,
        mouth_pos=(0.0, 67.50, -2.91),
        r_glow=4.30,
        r_outer=5.65,
        length=22.0,
        segs=48,
        mat_body=0,
        mat_dark=1,
        mat_glow=3,
        mat_trim=2,
        n_fins=18,
        n_vanes=12,
        collar_rings=4,
    )

    # 7. FINE IMPERIAL GREEBLE PASS (dorsal/ventral armor hatches, multi-pipe manifolds, escape pods!)
    rng = np.random.default_rng(701)
    for gi in range(62):
        gy = float(rng.uniform(-46.0, 35.0))
        hx = hull_outer_x(gy)
        gx_mag = float(rng.uniform(2.8, max(3.6, hx - 4.0)))
        z_surf = 3.2 + max(0.0, (gy + 36.0) / 42.0) * 2.2
        if gy > 4.0:
            z_surf = max(3.5, 5.6 - (gy - 4.0) * 0.06)
        bw = float(rng.uniform(1.1, 3.0))
        bl = float(rng.uniform(1.8, 5.0))
        bh = float(rng.uniform(0.45, 1.15))
        mi = 1 if gi % 3 == 0 else (2 if gi % 3 == 1 else 0)
        for sx in (-1.0, 1.0):
            bm_chamfer_box(bm, Matrix.Translation((sx * gx_mag, gy, z_surf)), bw, bl, bh, bevel=0.14, segs=2, mat_idx=mi)
            bm_chamfer_box(bm, Matrix.Translation((sx * gx_mag, gy, -z_surf - 1.2)), bw, bl, bh, bevel=0.14, mat_idx=mi)

    # Parallel multi-pipe coolant conduit bundles sweeping along dorsal & aft flanks
    for sx in (-1.0, 1.0):
        bm_pipe_manifold(bm, (sx * 5.6, -34.0, 5.45), (sx * 11.2, 4.0, 5.85), n_pipes=3, radius=0.28, spacing=0.68, segs=24, n_collars=6, mat_pipe=1, mat_collar=2)
        bm_pipe_manifold(bm, (sx * 6.2, 22.0, 4.75), (sx * 9.8, 42.0, 3.95), n_pipes=3, radius=0.26, spacing=0.62, segs=24, n_collars=5, mat_pipe=1, mat_collar=2)

    res = finalize_and_export(
        bm,
        uv_layer,
        mats,
        obj_name="Arquitens_AAA_Hull",
        glb_path=os.path.join(FOTG_DIR, "arquitens.glb"),
        uv_scale=0.032,
        glow_mats=(3, 4),
        target_key="arquitens",
    )
    print("Built AAA Arquitens in %.2fs" % (time.time() - t0))
    return res


# ===========================================================================
# 4. SHIP 2: AAA Corellian CR90 Corvette / Tantive IV (assets/fotg/cr90.glb)
#    Exact Bounds: X[-11.96, +11.96], Y[-39.00, +39.00], Z[-10.05, +10.05]
#    Exact 11 Stern Nozzles (ship_catalog.gd):
#      Top (Z=+4.46):  X = -9.24, -3.04, +3.04, +9.24 (Y=+39.0, r=1.9)
#      Mid (Z=-0.60):  X = -6.13,  0.00, +6.13        (Y=+39.0, r=1.9)
#      Bot (Z=-5.67):  X = -9.24, -3.04, +3.04, +9.24 (Y=+39.0, r=1.9)
# ===========================================================================

def build_cr90_aaa():
    t0 = time.time()
    clear_scene()

    p_hull = gen_hull_pbr_set(
        "cr90_hull", 2048, base_rgb=(0.74, 0.75, 0.76), panel_var=0.15,
        grime_amt=0.18, scorch_amt=0.13, rough_base=0.42, metal_base=0.44,
        seed=211, add_windows=True, win_rgb=(1.0, 0.90, 0.68), win_prob=0.75,
    )
    p_red = gen_hull_pbr_set(
        "cr90_crimson", 1024, base_rgb=(0.56, 0.13, 0.11), panel_var=0.14,
        grime_amt=0.18, scorch_amt=0.14, rough_base=0.52, metal_base=0.28,
        seed=239, add_windows=False, chip_base_rgb=(0.48, 0.50, 0.54),
    )
    p_dark = gen_hull_pbr_set(
        "cr90_dark", 1024, base_rgb=(0.20, 0.22, 0.26), panel_var=0.12,
        grime_amt=0.16, scorch_amt=0.12, rough_base=0.44, metal_base=0.76,
        seed=269, add_windows=False,
    )
    p_eng = gen_glow_pbr_set("cr90_eng_amber", (1.0, 0.86, 0.52), (1.0, 0.42, 0.10), style="engine")
    p_win = gen_glow_pbr_set("cr90_win_warm", (1.0, 0.92, 0.74), (0.14, 0.16, 0.20), style="window")

    # Material slots: 0=CorellianHull, 1=CrimsonStripe, 2=DarkMetal, 3=EngineAmber, 4=BridgeWindow
    mats = [
        build_pbr_mat("Mat_CR90_Hull", p_hull, normal_strength=1.28, emit_strength=1.2),
        build_pbr_mat("Mat_CR90_Crimson", p_red, normal_strength=1.25, emit_strength=0.0),
        build_pbr_mat("Mat_CR90_DarkMetal", p_dark, normal_strength=1.25, emit_strength=0.0),
        build_pbr_mat("Mat_CR90_EngineGlow", p_eng, normal_strength=0.6, emit_strength=3.2),
        build_pbr_mat("Mat_CR90_BridgeWin", p_win, normal_strength=0.8, emit_strength=1.8),
    ]

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    # 1. ICONIC HAMMERHEAD FORWARD COMMAND MODULE (Y = -39.00 .. -30.50, X = +/-6.45, Z = -3.85..+3.15)
    # Sculpt transverse 40-segment elliptical-beveled cylinder spanning X = -6.45 .. +6.45
    # Center front flattened cleanly at Y = -37.95 so the sculpted Tantive IV bridge visor bay sits proud to -39.00!
    hh_stations = [
        (-6.45, 0.60, 0.62, 0.0),
        (-6.05, 0.86, 0.88, 0.0),
        (-5.25, 0.96, 0.96, 0.0),
        (-3.60, 0.98, 1.00, -0.20),
        (0.00, 1.00, 1.02, -0.30),
        (3.60, 0.98, 1.00, -0.20),
        (5.25, 0.96, 0.96, 0.0),
        (6.05, 0.86, 0.88, 0.0),
        (6.45, 0.60, 0.62, 0.0),
    ]
    hh_segs = 40
    hh_rings = []
    for xv, ry_s, rz_s, y_bow_shift in hh_stations:
        ring = []
        ry = 3.55 * ry_s
        rz = 3.35 * rz_s
        for s in range(hh_segs):
            a = math.tau * s / hh_segs
            ca, sa = math.cos(a), math.sin(a)
            y_p = -34.2 + y_bow_shift + ca * ry
            y_p = max(-38.05, y_p)
            z_p = -0.35 + sa * rz
            ring.append((xv, y_p, z_p))
        hh_rings.append(ring)
    bm_loft_rings(bm, hh_rings, mat_idx=0, mat_caps=2)

    # Iconic CRIMSON-RED diplomatic trim collars & detailed armored circular endcaps on both hammerhead lobes!
    for sx in (-1.0, 1.0):
        bm_cyl_between(bm, (sx * 4.35, -34.2, -0.35), (sx * 5.45, -34.2, -0.35), 3.36, 3.32, segs=36, mat_idx=1)
        bm_cyl_between(bm, (sx * 5.45, -34.2, -0.35), (sx * 5.95, -34.2, -0.35), 3.36, 3.12, segs=36, mat_idx=2)
        bm_cyl_between(bm, (sx * 5.95, -34.2, -0.35), (sx * 6.48, -34.2, -0.35), 2.55, 2.15, segs=36, mat_idx=2)
        bm_cyl_between(bm, (sx * 6.32, -34.2, -0.35), (sx * 6.52, -34.2, -0.35), 1.65, 1.50, segs=32, mat_idx=0)
        # Recessed dark circular viewport/sensor shutter detail (zero flat sticker!)
        bm_cyl_between(bm, (sx * 6.45, -34.2, -0.35), (sx * 6.56, -34.2, -0.35), 1.08, 0.92, segs=24, mat_idx=2)
        for sh_z in (-0.75, -0.35, 0.05):
            bm_chamfer_box(bm, Matrix.Translation((sx * 6.54, -34.2, sh_z)), 0.14, 1.65, 0.16, bevel=0.03, mat_idx=0)

    # PROUD SCULPTED TANTIVE IV FORWARD BRIDGE VISOR CASEMATE (extending cleanly to EXACT Y = -39.000!)
    # Upper chamfered armor hood + crimson consular eyebrow stripe (100% UNCLIPPED!)
    bm_chamfer_box(bm, Matrix.Translation((0.0, -38.18, 1.15)), 7.2, 1.45, 0.56, bevel=0.14, segs=2, mat_idx=0)
    bm_chamfer_box(bm, Matrix.Translation((0.0, -38.32, 0.84)), 7.6, 1.25, 0.34, bevel=0.08, segs=2, mat_idx=1)
    # Lower chamfered armor chin + crimson consular lower trim stripe (reaching EXACT Y = -39.000!)
    bm_chamfer_box(bm, Matrix.Translation((0.0, -38.28, -0.92)), 7.0, 1.44, 0.58, bevel=0.14, segs=2, mat_idx=0)
    bm_chamfer_box(bm, Matrix.Translation((0.0, -38.34, -0.58)), 7.4, 1.24, 0.32, bevel=0.08, segs=2, mat_idx=1)
    # Dark beveled side cheeks framing panoramic cockpit recess
    for sx in (-1.0, 1.0):
        bm_chamfer_box(bm, Matrix.Translation((sx * 3.45, -38.30, 0.12)), 0.72, 1.22, 1.35, bevel=0.12, mat_idx=2)
    # Recessed glowing panoramic bridge cockpit visor glass (100% VISIBLE!) + 5 dark armored mullions
    bm_chamfer_box(bm, Matrix.Translation((0.0, -38.58, 0.14)), 6.1, 0.42, 0.96, bevel=0.0, mat_idx=4)
    for mx_c in (-2.2, -1.1, 0.0, 1.1, 2.2):
        bm_chamfer_box(bm, Matrix.Translation((mx_c, -38.78, 0.14)), 0.18, 0.24, 1.05, bevel=0.04, mat_idx=2)

    # Dorsal & ventral hammerhead sensor ribs, bolted straps & cooling louvers
    for sx in (-1.0, 1.0):
        bm_chamfer_box(bm, Matrix.Translation((sx * 2.1, -34.2, 2.95)), 1.2, 4.6, 0.65, bevel=0.16, segs=2, mat_idx=0)
        bm_chamfer_box(bm, Matrix.Translation((sx * 2.1, -34.2, -3.55)), 1.2, 4.6, 0.65, bevel=0.16, segs=2, mat_idx=2)
        bm_radiator_louver_bank(bm, Matrix.Translation((sx * 3.8, -33.2, 2.85)), 1.8, 3.2, 0.48, n_slats=5, mat_frame=2, mat_slat=0)

    # 2. TAPERED ARMORED NECK & SEGMENTED CYLINDRICAL MID-HULL (Y = -31.5 .. +16.5)
    body_stations = [
        # (y, rx, rz, z_ctr)
        (-31.5, 2.35, 2.75, -0.35),
        (-24.5, 2.75, 3.20, -0.35),
        (-21.5, 3.65, 3.85, -0.40),
        (-16.0, 4.45, 4.35, -0.45),
        (-4.0, 4.65, 4.45, -0.45),
        (7.5, 5.10, 4.65, -0.45),
        (15.5, 5.80, 5.10, -0.50),
    ]
    b_segs = 40
    b_rings = []
    for yv, rx, rz, zc in body_stations:
        ring = []
        for s in range(b_segs):
            a = math.tau * s / b_segs
            ring.append((math.cos(a) * rx, yv, zc + math.sin(a) * rz))
        b_rings.append(ring)
    bm_loft_rings(bm, b_rings, mat_idx=0, mat_caps=2)

    # Raised beveled bulkhead collar rings along cylindrical spine (breaks silhouette cleanly!)
    for yr in (-29.0, -26.2, -23.4, -18.5, -14.0, -9.5, -5.0, -0.5, 4.0, 8.5, 13.0):
        rr = 2.65 if yr < -22.0 else (4.62 if yr < 6.0 else 5.35)
        bm_cyl_between(bm, (0.0, yr - 0.40, -0.45), (0.0, yr + 0.40, -0.45), rr + 0.28, rr + 0.28, segs=36, mat_idx=2)
        bm_cyl_between(bm, (0.0, yr - 0.16, -0.45), (0.0, yr + 0.16, -0.45), rr + 0.42, rr + 0.42, segs=36, mat_idx=0)

    # Dorsal & ventral raised armored hull spine ridges (tapered cleanly onto neck with zero overhang!)
    bm_chamfer_box(bm, Matrix.Translation((0.0, -3.5, 3.85)), 3.2, 35.0, 1.55, bevel=0.35, segs=2, mat_idx=0)
    bm_chamfer_box(bm, Matrix.Translation((0.0, -3.5, -4.65)), 3.4, 34.0, 1.45, bevel=0.35, segs=2, mat_idx=2)
    # Smooth sloped neck transition ramps joining spine down onto the narrow hammerhead neck
    bm_strut(bm, (0.0, -29.5, 2.35), (0.0, -20.5, 3.85), 2.5, 1.15, bevel=0.22, mat_idx=0)
    bm_strut(bm, (0.0, -29.5, -3.05), (0.0, -20.5, -4.55), 2.5, 1.15, bevel=0.22, mat_idx=2)
    # Recessed dorsal spine radiator louver banks + sensor spire
    for sy_r in (-12.5, -5.5, 1.5):
        bm_radiator_louver_bank(bm, Matrix.Translation((0.0, sy_r, 4.55)), 2.2, 3.8, 0.46, n_slats=6, mat_frame=2, mat_slat=0)
        bm_radiator_louver_bank(bm, Matrix.Translation((0.0, sy_r, -5.32)) @ Matrix.Rotation(math.pi, 4, "Y"), 2.2, 3.8, 0.46, n_slats=5, mat_frame=2, mat_slat=0)
    # Tapered triangular aft dorsal armored deck fairing sweeping from mid-hull to radar base
    fair_rings = [
        [(-1.6, -5.0, 3.9), (1.6, -5.0, 3.9), (1.2, -5.0, 4.9), (-1.2, -5.0, 4.9)],
        [(-4.6, 5.5, 3.6), (4.6, 5.5, 3.6), (3.6, 5.5, 5.1), (-3.6, 5.5, 5.1)],
        [(-6.6, 13.5, 3.2), (6.6, 13.5, 3.2), (5.2, 13.5, 5.2), (-5.2, 13.5, 5.2)],
    ]
    bm_loft_rings(bm, fair_rings, mat_idx=0, mat_caps=2)

    # 3. FLANKING EQUIPMENT SPONSONS WITH ICONIC CRIMSON-RED DIPLOMATIC HULL STRIPES + 8 ESCAPE PODS!
    for sx in (-1.0, 1.0):
        spon_rings = [
            [(sx * 2.5, -20.5, -2.5), (sx * 4.4, -20.5, -1.8), (sx * 4.4, -20.5, 0.8), (sx * 2.5, -20.5, 1.8)],
            [(sx * 3.8, -16.0, -3.2), (sx * 6.80, -16.0, -1.6), (sx * 6.80, -16.0, 1.1), (sx * 3.8, -16.0, 2.3)],
            [(sx * 3.8, -1.5, -3.2), (sx * 6.80, -1.5, -1.6), (sx * 6.80, -1.5, 1.1), (sx * 3.8, -1.5, 2.3)],
            [(sx * 4.0, 6.5, -2.8), (sx * 6.20, 6.5, -1.4), (sx * 6.20, 6.5, 0.9), (sx * 4.0, 6.5, 2.0)],
        ]
        if sx < 0:
            spon_rings = [list(reversed(r)) for r in spon_rings]
        bm_loft_rings(bm, spon_rings, mat_idx=0, mat_caps=2)

        # Iconic WEATHERED CRIMSON-RED REBEL DIPLOMATIC STRIPES along outer sponson cheeks & neck flanks!
        bm_chamfer_box(bm, Matrix.Translation((sx * 6.82, -8.5, -0.25)), 0.42, 16.5, 1.45, bevel=0.10, segs=2, mat_idx=1)
        bm_chamfer_box(bm, Matrix.Translation((sx * 5.25, 2.8, -0.25)), 2.25, 8.2, 1.35, bevel=0.14, segs=2, mat_idx=1)
        bm_chamfer_box(bm, Matrix.Translation((sx * 2.95, -26.5, -0.35)), 0.45, 8.8, 1.15, bevel=0.10, segs=2, mat_idx=1)
        # Side mechanical trench & glowing porthole row tucked under crimson band
        bm_chamfer_box(bm, Matrix.Translation((sx * 6.68, -8.5, -1.25)), 0.35, 14.5, 0.65, bevel=0.06, mat_idx=2)
        for wi in range(8):
            wy = -15.2 + wi * 1.9
            bm_chamfer_box(bm, Matrix.Translation((sx * 6.88, wy, 0.65)), 0.16, 0.85, 0.34, bevel=0.0, mat_idx=4)
            bm_chamfer_box(bm, Matrix.Translation((sx * 6.72, wy, -1.35)), 0.42, 0.38, 0.72, bevel=0.06, mat_idx=0)

        # 4 ESCAPE POD HATCHES PER SIDE (2 Dorsal + 2 Ventral = 8 total! Iconic Ep IV Tantive IV blisters!)
        for ey in (-12.5, -6.8):
            for sz in (-1.0, 1.0):
                z_base = 1.65 if sz > 0 else -2.55
                bm_cyl_between(bm, (sx * 4.95, ey, z_base), (sx * 4.95, ey, z_base + sz * 1.45), 1.68, 1.42, segs=28, mat_idx=0)
                bm_cyl_between(bm, (sx * 4.95, ey, z_base + sz * 1.45), (sx * 4.95, ey, z_base + sz * 1.92), 1.40, 0.85, segs=28, mat_idx=2)
                bm_cyl_between(bm, (sx * 4.95, ey, z_base + sz * 0.55), (sx * 4.95, ey, z_base + sz * 0.85), 1.76, 1.76, segs=28, mat_idx=2)
                bm_cyl_between(bm, (sx * 4.95, ey, z_base + sz * 1.25), (sx * 4.95, ey, z_base + sz * 1.44), 1.50, 1.46, segs=28, mat_idx=1)
                # Bolted blast-hatch release clamps around escape pod perimeter
                for pi_c in range(6):
                    pa = math.tau * pi_c / 6.0
                    bm_chamfer_box(
                        bm,
                        Matrix.Translation((sx * 4.95 + math.cos(pa) * 1.48, ey + math.sin(pa) * 1.48, z_base + sz * 1.0)),
                        0.32, 0.32, 0.65, bevel=0.06, mat_idx=2,
                    )

        # TWIN CIRCULAR SIDE AIRLOCK DOCKING RINGS (X = +/-7.95, Y = +10.8, Z = -0.50)
        bm_cyl_between(bm, (sx * 4.8, 10.8, -0.50), (sx * 7.55, 10.8, -0.50), 3.35, 3.15, segs=36, mat_idx=0)
        bm_cyl_between(bm, (sx * 6.75, 10.8, -0.50), (sx * 7.72, 10.8, -0.50), 3.32, 3.24, segs=36, mat_idx=1)
        bm_cyl_between(bm, (sx * 7.55, 10.8, -0.50), (sx * 8.05, 10.8, -0.50), 2.85, 2.65, segs=36, mat_idx=2)
        bm_cyl_between(bm, (sx * 7.80, 10.8, -0.50), (sx * 7.95, 10.8, -0.50), 2.15, 2.05, segs=28, mat_idx=0)
        for li in range(10):
            la = math.tau * li / 10.0
            bm_chamfer_box(
                bm,
                Matrix.Translation((sx * 7.82, 10.8 + math.cos(la) * 2.45, -0.50 + math.sin(la) * 2.45)),
                0.42, 0.45, 0.45, bevel=0.06, segs=2, mat_idx=2,
            )

    # 4. TWIN HEAVY DORSAL & VENTRAL TURBOLASER TURRETS (Y = -19.2, Z = +9.4 dorsal / -10.05 ventral!)
    bm_cyl_between(bm, (0.0, -19.2, 3.4), (0.0, -19.2, 5.2), 2.55, 2.25, segs=32, mat_idx=0)
    bm_turbolaser_turret(bm, (0.0, -19.2, 5.15), z_sign=1.0, scale=1.18, yaw=0.0, elev=0.22, barrels=2, mat_hull=0, mat_dark=2)
    bm_sensor_spire(bm, (0.0, -19.2, 7.1), height=2.25, base_r=0.26, mat_body=0, mat_dark=2)

    bm_cyl_between(bm, (0.0, -19.2, -3.8), (0.0, -19.2, -5.8), 2.55, 2.25, segs=32, mat_idx=0)
    bm_turbolaser_turret(bm, (0.0, -19.2, -5.75), z_sign=-1.0, scale=1.22, yaw=0.0, elev=0.16, barrels=2, mat_hull=0, mat_dark=2)
    bm_cyl_between(bm, (0.0, -19.2, -7.8), (0.0, -19.2, -10.054), 0.24, 0.10, segs=24, mat_idx=2)

    # 5. DORSAL COMMUNICATIONS TURRET & CURVED RECTANGULAR DISH ANTENNA (reaching EXACT Z = +10.054!)
    bm_cyl_between(bm, (0.0, 11.4, 3.8), (0.0, 11.4, 6.2), 3.35, 2.95, segs=32, mat_idx=0)
    bm_cyl_between(bm, (0.0, 11.4, 6.2), (0.0, 11.4, 6.85), 2.65, 2.10, segs=32, mat_idx=2)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 11.4, 7.35)), 2.2, 1.4, 1.2, bevel=0.20, segs=2, mat_idx=2)
    dish_xf = Matrix.Translation((0.0, 11.1, 8.45)) @ Matrix.Rotation(math.radians(-14.0), 4, "X")
    bm_curved_rect_dish(bm, dish_xf, width=5.4, height=2.65, depth=0.72, nx=16, nz=10, mat_front=0, mat_back=2)
    bm_cyl_between(bm, (0.0, 11.4, 9.20), (0.0, 11.4, 10.054), 0.16, 0.08, segs=24, mat_idx=2)

    bm_cyl_between(bm, (0.0, 11.0, -4.4), (0.0, 11.0, -7.2), 2.95, 2.05, segs=32, mat_idx=2)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 11.0, -7.6)), 3.2, 3.8, 1.0, bevel=0.20, segs=2, mat_idx=0)

    # 6. SIGNATURE 11-ENGINE STERN TURBINE CLUSTER (Y = +15.0 .. +39.00, X = +/-11.960, Z = -8.05..+6.85)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 21.5, -0.60)), 15.2, 12.5, 11.8, bevel=1.10, segs=2, mat_idx=0)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 26.5, -0.60)), 18.8, 11.5, 10.6, bevel=0.85, segs=2, mat_idx=2)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 16.4, -0.60)), 12.6, 1.8, 9.6, bevel=0.25, segs=2, mat_idx=1)

    nozzles_11 = [
        (-9.24, 39.00, 4.46),
        (-3.04, 39.00, 4.46),
        (3.04, 39.00, 4.46),
        (9.24, 39.00, 4.46),
        (-6.13, 39.00, -0.60),
        (0.00, 39.00, -0.60),
        (6.13, 39.00, -0.60),
        (-9.24, 39.00, -5.67),
        (-3.04, 39.00, -5.67),
        (3.04, 39.00, -5.67),
        (9.24, 39.00, -5.67),
    ]

    for nx, ny, nz in nozzles_11:
        # Outer width clamp so outer nacelles reach EXACT X = +/-11.959!
        housing_w = 5.20 if abs(nx) > 8.0 else 5.05
        housing_h = 4.55
        y_start = 17.8 if abs(nx) > 7.5 else 15.6
        y_end = 31.8
        ym = 0.5 * (y_start + y_end)
        ylen = y_end - y_start
        bm_chamfer_box(bm, Matrix.Translation((nx, ym, nz)), housing_w, ylen, housing_h, bevel=0.45, segs=2, mat_idx=0)
        # Detailed top & bottom recessed radiator louver grilles on every engine turbine shroud!
        bm_radiator_louver_bank(bm, Matrix.Translation((nx, ym + 0.4, nz + housing_h * 0.48)), housing_w * 0.72, ylen * 0.68, 0.48, n_slats=6, mat_frame=2, mat_slat=0)
        bm_radiator_louver_bank(bm, Matrix.Translation((nx, ym + 0.4, nz - housing_h * 0.48)) @ Matrix.Rotation(math.pi, 4, "Y"), housing_w * 0.72, ylen * 0.68, 0.48, n_slats=6, mat_frame=2, mat_slat=0)
        # Raised armor spine ribs along housing flanks (capped strictly inside X = +/-11.959!)
        rib_w = min(housing_w + 0.22, (11.959 - abs(nx)) * 2.0) if abs(nx) > 8.0 else (housing_w + 0.24)
        for ri_y in (y_start + 3.0, ym, y_end - 2.6):
            bm_chamfer_box(bm, Matrix.Translation((nx, ri_y, nz)), rib_w, 1.35, housing_h * 0.76, bevel=0.18, segs=2, mat_idx=2)
        if abs(nx) > 8.0:
            sx_e = 1.0 if nx > 0 else -1.0
            bm_chamfer_box(bm, Matrix.Translation((nx + sx_e * (housing_w * 0.50), y_start + 3.2, nz)), 0.20, 3.8, 1.45, bevel=0.06, mat_idx=1)

        # 36-segment multi-stage beveled thruster bell ending at EXACT Y = +39.00!
        bm_engine_bell(
            bm,
            mouth_pos=(nx, ny, nz),
            r_glow=1.85,
            r_outer=2.22,
            length=7.4,
            segs=36,
            mat_body=0,
            mat_dark=2,
            mat_glow=3,
            mat_trim=1,
            n_fins=12,
            n_vanes=8,
            collar_rings=3,
        )

    # Structural inter-nacelle truss struts & coolant pipe manifolds tying all 11 engine housings together
    for z_row in (4.46, -5.67):
        bm_chamfer_box(bm, Matrix.Translation((0.0, 23.5, z_row)), 19.4, 5.2, 2.8, bevel=0.35, segs=2, mat_idx=2)
        bm_chamfer_box(bm, Matrix.Translation((0.0, 30.2, z_row)), 18.8, 2.2, 2.2, bevel=0.25, segs=2, mat_idx=0)
    for sx in (-1.0, 1.0):
        bm_strut(bm, (sx * 9.24, 21.0, -5.2), (sx * 9.24, 21.0, 4.0), 2.4, 3.2, bevel=0.25, mat_idx=2)
        bm_strut(bm, (sx * 6.13, 27.0, -4.8), (sx * 6.13, 27.0, 3.8), 2.2, 2.8, bevel=0.25, mat_idx=2)

    # 7. FINE CORELLIAN HULL GREEBLE PASS (multi-pipe manifolds, access hatches, dorsal/ventral boxes)
    for sx in (-1.0, 1.0):
        bm_pipe_manifold(bm, (sx * 2.0, -20.5, 3.85), (sx * 2.8, 9.5, 4.45), n_pipes=3, radius=0.22, spacing=0.52, segs=24, n_collars=7, mat_pipe=2, mat_collar=0)
        bm_pipe_manifold(bm, (sx * 2.3, -18.5, -4.05), (sx * 3.0, 10.5, -4.50), n_pipes=3, radius=0.22, spacing=0.52, segs=24, n_collars=6, mat_pipe=2, mat_collar=0)
        for hy in (-19.0, -15.5, -12.0, -8.5, -4.5, -0.5, 3.5, 7.5, 11.0):
            bm_chamfer_box(bm, Matrix.Translation((sx * 1.95, hy, 4.30)), 1.05, 1.75, 0.44, bevel=0.08, segs=2, mat_idx=2 if int(hy) % 2 == 0 else 0)
            bm_chamfer_box(bm, Matrix.Translation((sx * 2.05, hy, -5.05)), 1.05, 1.75, 0.44, bevel=0.08, mat_idx=2)

    res = finalize_and_export(
        bm,
        uv_layer,
        mats,
        obj_name="CR90_AAA_Corvette",
        glb_path=os.path.join(FOTG_DIR, "cr90.glb"),
        uv_scale=0.055,
        glow_mats=(3, 4),
        target_key="cr90",
    )
    print("Built AAA CR90 Corvette in %.2fs" % (time.time() - t0))
    return res


# ===========================================================================
# 5. SHIP 3: AAA Trade Federation Lucrehulk Battleship (assets/fotg/lucrehulk.glb)
#    Exact Bounds: X[-177.08, +177.08], Y[-200.00, +200.00], Z[-46.38, +46.38]
#    Exact 5 Primary Stern Nozzles (ship_catalog.gd):
#      (0.0, 199.0, -2.0, r=11.5), (+/-28.0, 197.5, -2.0, r=9.8), (+/-52.0, 194.5, -2.0, r=8.2)
# ===========================================================================

def build_lucrehulk_aaa():
    t0 = time.time()
    clear_scene()

    # Weathered bronze-taupe / battleship-slate CIS hull PBR + CIS navy accent + dark gunmetal trench
    p_hull = gen_hull_pbr_set(
        "luc_hull", 2048, base_rgb=(0.56, 0.53, 0.49), panel_var=0.18,
        grime_amt=0.20, scorch_amt=0.15, rough_base=0.42, metal_base=0.58,
        seed=307, add_windows=True, win_rgb=(1.0, 0.74, 0.32), win_prob=0.68,
    )
    p_accent = gen_hull_pbr_set(
        "luc_cis_accent", 1024, base_rgb=(0.24, 0.30, 0.39), panel_var=0.14,
        grime_amt=0.18, scorch_amt=0.14, rough_base=0.46, metal_base=0.48,
        seed=337, add_windows=False, chip_base_rgb=(0.48, 0.45, 0.42),
    )
    p_dark = gen_hull_pbr_set(
        "luc_dark", 1024, base_rgb=(0.18, 0.19, 0.22), panel_var=0.12,
        grime_amt=0.18, scorch_amt=0.14, rough_base=0.44, metal_base=0.76,
        seed=367, add_windows=False,
    )
    p_eng = gen_glow_pbr_set("luc_eng_cyan", (0.76, 0.97, 1.0), (0.14, 0.72, 1.0), style="engine")
    p_amb = gen_glow_pbr_set("luc_win_amber", (1.0, 0.78, 0.36), (0.20, 0.14, 0.08), style="window")

    # Material slots: 0=BronzeSlateHull, 1=CISAccent, 2=DarkTrench, 3=ReactorCyan, 4=WarmAmberWin
    mats = [
        build_pbr_mat("Mat_Luc_BronzeSlateHull", p_hull, normal_strength=1.35, emit_strength=1.8),
        build_pbr_mat("Mat_Luc_CISAccent", p_accent, normal_strength=1.25, emit_strength=0.0),
        build_pbr_mat("Mat_Luc_DarkTrench", p_dark, normal_strength=1.30, emit_strength=0.0),
        build_pbr_mat("Mat_Luc_ReactorCyan", p_eng, normal_strength=0.6, emit_strength=4.5),
        build_pbr_mat("Mat_Luc_WarmAmberWin", p_amb, normal_strength=0.8, emit_strength=2.8),
    ]

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    ring_cy = -2.0
    ang_span = math.radians(143.0)  # Horseshoe from -143 deg to +143 deg (0 = +Y stern!)

    # 1. MONUMENTAL 72-SEGMENT BEVELED HORSESHOE CARGO RING ARMS (r_in=103..r_out=177.08!)
    ring_prof = [
        (103.5, 4.5),
        (108.0, 14.5),
        (122.0, 21.8),
        (146.0, 22.8),
        (164.0, 16.5),
        (175.4, 6.2),
        (177.06, 3.4),   # Outer equator chamfer lip (EXACT X = +/-177.08!)
        (168.5, 2.2),
        (168.5, -11.5),
        (177.06, -13.2),
        (174.8, -17.5),
        (158.0, -30.5),
        (136.0, -34.2),
        (114.0, -29.0),
        (104.0, -18.5),
        (111.5, -13.5),
        (111.5, 1.5),
    ]
    bm_revolve_arc_y(bm, ring_prof, -ang_span, ang_span, segs=72, center_xy=(0.0, ring_cy), mat_idx=0, cap_ends=True)

    outer_tr_prof = [(167.8, -11.2), (170.2, -11.2), (170.2, 2.0), (167.8, 2.0)]
    inner_tr_prof = [(110.2, -13.0), (112.6, -13.0), (112.6, 1.2), (110.2, 1.2)]
    bm_revolve_arc_y(bm, outer_tr_prof, -ang_span + 0.04, ang_span - 0.04, segs=72, center_xy=(0.0, ring_cy), mat_idx=2, cap_ends=False)
    bm_revolve_arc_y(bm, inner_tr_prof, -ang_span + 0.04, ang_span - 0.04, segs=72, center_xy=(0.0, ring_cy), mat_idx=2, cap_ends=False)

    cis_band_prof = [(149.0, 22.4), (160.5, 18.2), (160.5, 19.8), (149.0, 23.6)]
    bm_revolve_arc_y(bm, cis_band_prof, -ang_span + 0.06, ang_span - 0.06, segs=64, center_xy=(0.0, ring_cy), mat_idx=1, cap_ends=True)

    for w_prof in (
        [(169.8, -1.8), (171.0, -1.8), (171.0, 0.2), (169.8, 0.2)],
        [(169.8, -8.8), (171.0, -8.8), (171.0, -6.8), (169.8, -6.8)],
        [(109.6, -3.5), (110.6, -3.5), (110.6, -1.2), (109.6, -1.2)],
        [(120.5, 20.6), (122.2, 21.2), (122.2, 22.3), (120.5, 21.7)],
    ):
        bm_revolve_arc_y(bm, w_prof, -ang_span + 0.10, ang_span - 0.10, segs=64, center_xy=(0.0, ring_cy), mat_idx=4, cap_ends=False)

    # 2. 56 RADIAL TRENCH RIBS, INNER RING HANGAR CRANES, RADIATOR LOUVERS & 16 QUAD TURBOLASERS!
    n_ribs = 56
    for ri in range(n_ribs):
        frac = float(ri) / float(n_ribs - 1)
        th = -ang_span + 0.06 + (2.0 * ang_span - 0.12) * frac
        rm = Matrix.Translation((0.0, ring_cy, 0.0)) @ Matrix.Rotation(-th, 4, "Z")

        bm_chamfer_box(bm, rm @ Matrix.Translation((0.0, 172.8, -4.6)), 3.2, 7.6, 14.2, bevel=0.55, mat_idx=2 if ri % 2 == 0 else 0)
        bm_chamfer_box(bm, rm @ Matrix.Translation((0.0, 108.2, -6.0)), 3.6, 8.8, 16.5, bevel=0.55, mat_idx=2)

        if ri % 2 == 0:
            bm_chamfer_box(bm, rm @ Matrix.Translation((0.0, 136.0, 23.4)), 4.6, 36.0, 2.4, bevel=0.55, segs=2, mat_idx=0)
            bm_chamfer_box(bm, rm @ Matrix.Translation((0.0, 136.0, -34.5)), 4.8, 34.0, 2.6, bevel=0.55, mat_idx=2)
            bm_chamfer_box(bm, rm @ Matrix.Translation((0.0, 126.0, 24.4)), 8.5, 11.5, 3.2, bevel=0.65, segs=2, mat_idx=2 if ri % 4 == 0 else 0)
        if ri % 4 == 1:
            bm_radiator_louver_bank(bm, rm @ Matrix.Translation((0.0, 142.0, 23.4)), 10.5, 15.0, 1.8, n_slats=6, mat_frame=2, mat_slat=0)

        if ri % 4 == 2 and abs(th) > 0.35:
            bm_chamfer_box(bm, rm @ Matrix.Translation((0.0, 110.8, -11.5)), 12.5, 4.2, 1.4, bevel=0.0, mat_idx=4)
            bm_chamfer_box(bm, rm @ Matrix.Translation((0.0, 106.5, 0.8)), 3.2, 11.5, 2.2, bevel=0.35, mat_idx=2)
            bm_strut(bm, (0.0, 109.0, -9.5), (0.0, 102.8, 0.2), 1.4, 1.6, bevel=0.2, mat_idx=2, xform=rm)

        if ri in (5, 13, 21, 35, 43, 51):
            d_pos = rm @ Vector((0.0, 146.0, 23.2))
            bm_turbolaser_turret(bm, d_pos, z_sign=1.0, scale=2.25, yaw=-th, elev=0.14, barrels=4, mat_hull=0, mat_dark=2)
            v_pos = rm @ Vector((0.0, 142.0, -34.4))
            bm_turbolaser_turret(bm, v_pos, z_sign=-1.0, scale=2.10, yaw=-th, elev=0.14, barrels=4, mat_hull=0, mat_dark=2)

    # 4 extra forward quad turbolasers guarding the docking jaws
    for sx in (-1.0, 1.0):
        bm_turbolaser_turret(bm, (sx * 102.0, -132.0, 22.6), z_sign=1.0, scale=2.35, yaw=sx * 0.35, elev=0.12, barrels=4, mat_hull=0, mat_dark=2)
        bm_turbolaser_turret(bm, (sx * 102.0, -132.0, -29.8), z_sign=-1.0, scale=2.20, yaw=-sx * 0.35, elev=0.12, barrels=4, mat_hull=0, mat_dark=2)

    # 3. TWIN ARMORED FORWARD DOCKING JAWS & FRONT HANGAR MOUTHS (extending to EXACT Y = -200.00!)
    for sx in (-1.0, 1.0):
        # Armored forward jaw prow fairing extending past horseshoe tips (-143 deg) toward -Y
        jaw_m = Matrix.Translation((sx * 82.0, -148.0, -5.5)) @ Matrix.Rotation(sx * math.radians(24.0), 4, "Z")
        bm_chamfer_box(bm, jaw_m, 48.0, 42.0, 44.0, bevel=4.2, mat_idx=0)
        # Weathered CIS slate-blue armored jaw cheek plate
        bm_chamfer_box(bm, jaw_m @ Matrix.Translation((sx * 8.0, -6.0, 19.0)), 32.0, 30.0, 7.5, bevel=1.8, mat_idx=1)

        # Deep recessed frontal main hangar bay mouth facing forward-inward (with glowing bay interior!)
        bm_chamfer_box(bm, jaw_m @ Matrix.Translation((-sx * 6.0, -19.5, -2.5)), 28.0, 6.5, 22.0, bevel=1.2, mat_idx=2)
        bm_chamfer_box(bm, jaw_m @ Matrix.Translation((-sx * 6.0, -21.2, -10.5)), 24.0, 4.5, 2.2, bevel=0.0, mat_idx=4)
        bm_chamfer_box(bm, jaw_m @ Matrix.Translation((-sx * 6.0, -21.2, 6.5)), 24.0, 3.5, 2.0, bevel=0.0, mat_idx=4)
        # Overhead hangar bay structural rib mullions
        for hri in (-8.0, 0.0, 8.0):
            bm_chamfer_box(bm, jaw_m @ Matrix.Translation((-sx * 6.0 + hri, -20.5, -2.5)), 2.2, 5.2, 21.0, bevel=0.35, mat_idx=2)

        # Iconic cantilevered forward docking claw gantry arms reaching EXACT Y = -200.00!
        # Upper & lower twin armored claw booms + cross-bracing + docking clamps
        bm_strut(bm, (sx * 84.0, -162.0, -2.0), (sx * 76.0, -197.5, -4.5), 7.5, 6.2, bevel=1.0, mat_idx=2)
        bm_strut(bm, (sx * 82.0, -160.0, -13.5), (sx * 75.0, -196.5, -11.5), 6.8, 5.4, bevel=0.9, mat_idx=0)
        bm_strut(bm, (sx * 72.0, -165.0, -7.5), (sx * 66.0, -194.0, -7.5), 4.8, 5.2, bevel=0.7, mat_idx=2)
        # Forward claw tip pincer head touching EXACT Y = -200.00!
        bm_chamfer_box(bm, Matrix.Translation((sx * 75.5, -197.0, -8.0)), 10.5, 6.0, 11.5, bevel=1.1, mat_idx=2)
        bm_chamfer_box(bm, Matrix.Translation((sx * 73.5, -198.5, -6.5)), 5.2, 3.0, 4.2, bevel=0.5, mat_idx=0)
        # Inner jaw guide prongs jutting into the horseshoe mouth
        for iz in (-11.0, -4.0, 3.0):
            bm_cyl_between(bm, (sx * 66.0, -142.0, iz), (sx * 51.0, -142.0, iz), 1.4, 0.7, segs=24, mat_idx=2)

        # Forward armored jaw sensor / docking control tower rising cleanly above each jaw cheek
        bm_chamfer_box(bm, Matrix.Translation((sx * 88.0, -142.0, 22.0)), 18.0, 26.0, 12.0, bevel=2.2, mat_idx=0)
        bm_chamfer_box(bm, Matrix.Translation((sx * 86.0, -144.0, 29.5)), 12.0, 16.0, 6.5, bevel=1.2, mat_idx=2)
        bm_chamfer_box(bm, Matrix.Translation((sx * 86.0, -152.2, 29.5)), 9.5, 0.8, 2.2, bevel=0.0, mat_idx=4)
        bm_cyl_between(bm, (sx * 86.0, -142.0, 32.5), (sx * 86.0, -142.0, 42.0), 1.1, 0.4, segs=24, mat_idx=2)

    # 4. MONUMENTAL CENTRAL CORE SHIP SPHERE (56x32 MULTI-LAYERED PLATED SPHERE! NOT A PRIMITIVE!)
    #    Centered at (0.0, -4.0, -4.0), radius 42.2 -> twin towering bridges rise majestically above dome!
    core_c = Vector((0.0, -4.0, -4.0))
    core_r = 42.2
    c_segs = 56
    c_lat = 32

    c_rings = []
    for li in range(1, c_lat):
        phi = -math.pi * 0.48 + math.pi * 0.96 * (float(li) / float(c_lat))
        cp, sp = math.cos(phi), math.sin(phi)
        r_mod = 1.0
        if -0.13 < phi < 0.10:
            r_mod = 0.915
        elif abs(phi - 0.14) < 0.04 or abs(phi + 0.17) < 0.04:
            r_mod = 1.028
        elif abs(phi - 0.58) < 0.05 or abs(phi + 0.58) < 0.05:
            r_mod = 1.020
        ring = []
        for s in range(c_segs):
            a = math.tau * s / c_segs
            mer_step = 1.0 + 0.012 * (1.0 if (s % 3) != 0 else -1.0)
            rr = core_r * r_mod * mer_step * cp
            zz = core_c.z + core_r * r_mod * sp
            ring.append(bm.verts.new((core_c.x + rr * math.cos(a), core_c.y + rr * math.sin(a), zz)))
        c_rings.append(ring)

    v_south = bm.verts.new((core_c.x, core_c.y, -46.378))  # EXACT ventral Z_min!
    v_north = bm.verts.new((core_c.x, core_c.y, core_c.z + core_r * 0.97))
    for s in range(c_segs):
        ns = (s + 1) % c_segs
        f_s = bm.faces.new((v_south, c_rings[0][ns], c_rings[0][s]))
        f_s.material_index = 2
        f_s.smooth = True
        f_n = bm.faces.new((v_north, c_rings[-1][s], c_rings[-1][ns]))
        f_n.material_index = 0
        f_n.smooth = True

    for li in range(len(c_rings) - 1):
        r0, r1 = c_rings[li], c_rings[li + 1]
        phi_mid = -math.pi * 0.48 + math.pi * 0.96 * ((li + 1.5) / float(c_lat))
        is_eq = (-0.13 < phi_mid < 0.10)
        for s in range(c_segs):
            ns = (s + 1) % c_segs
            f = bm.faces.new((r0[s], r0[ns], r1[ns], r1[s]))
            if is_eq:
                f.material_index = 2
            elif (s in (0, 1, 28, 29)) and abs(phi_mid) < 0.85:
                f.material_index = 1
            else:
                f.material_index = 0
            f.smooth = True

    # 32 Radial Armored Cooling Ribs & Glowing Warm-Amber Viewport Bands inside Core Ship Equatorial Trench!
    for ki in range(32):
        ka = math.tau * ki / 32.0
        km = Matrix.Translation((core_c.x, core_c.y, core_c.z - 0.8)) @ Matrix.Rotation(ka, 4, "Z")
        bm_chamfer_box(bm, km @ Matrix.Translation((core_r * 0.96, 0.0, 0.0)), 4.4, 2.2, 10.2, bevel=0.45, mat_idx=2 if ki % 2 == 0 else 0)
        if ki % 2 == 1:
            bm_chamfer_box(bm, km @ Matrix.Translation((core_r * 0.935, 0.0, 1.3)), 1.4, 5.4, 1.2, bevel=0.0, mat_idx=4)
            bm_chamfer_box(bm, km @ Matrix.Translation((core_r * 0.935, 0.0, -2.2)), 1.4, 5.4, 1.1, bevel=0.0, mat_idx=4)

    # 16 Smoothly Continuous Curved Meridian Armor Ribs hugging Core Ship hemispheres!
    for mi in range(16):
        ma = math.tau * mi / 16.0
        ca, sa = math.cos(ma), math.sin(ma)
        for seg_list in ((0.14, 0.44, 0.74, 1.02, 1.24), (-1.24, -1.02, -0.74, -0.44, -0.16)):
            for idx_s in range(len(seg_list) - 1):
                p0, p1 = seg_list[idx_s], seg_list[idx_s + 1]
                q0 = Vector((core_c.x + core_r * 1.004 * math.cos(p0) * ca, core_c.y + core_r * 1.004 * math.cos(p0) * sa, core_c.z + core_r * 1.004 * math.sin(p0)))
                q1 = Vector((core_c.x + core_r * 1.004 * math.cos(p1) * ca, core_c.y + core_r * 1.004 * math.cos(p1) * sa, core_c.z + core_r * 1.004 * math.sin(p1)))
                bm_strut(bm, q0, q1, 2.2, 2.0, bevel=0.28, mat_idx=2 if mi % 2 == 0 else 0)

    # Ventral Core Ship armored landing-bay collar cluster at Z = -46.378
    bm_cyl_between(bm, (core_c.x, core_c.y, -41.5), (core_c.x, core_c.y, -46.378), 18.5, 11.5, segs=32, mat_idx=2)
    bm_cyl_between(bm, (core_c.x, core_c.y, -43.5), (core_c.x, core_c.y, -45.6), 14.2, 13.8, segs=32, mat_idx=0)

    # 5. HEAVY ARMORED AFT UMBILICAL BRIDGE SPINE (connecting Core Ship sphere -> Rear Horseshoe Ring!)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 82.0, 2.5)), 38.0, 96.0, 28.0, bevel=3.5, mat_idx=0)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 86.0, 17.5)), 28.0, 86.0, 10.5, bevel=2.0, mat_idx=2)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 88.0, 23.2)), 18.0, 74.0, 5.2, bevel=1.0, mat_idx=0)
    for sx in (-1.0, 1.0):
        bm_chamfer_box(bm, Matrix.Translation((sx * 19.2, 82.0, 6.5)), 1.0, 66.0, 1.8, bevel=0.0, mat_idx=4)
        for yi_u in (48.0, 66.0, 84.0, 102.0):
            bm_chamfer_box(bm, Matrix.Translation((sx * 19.5, yi_u, 2.5)), 3.8, 5.5, 29.0, bevel=0.65, mat_idx=2)
            bm_strut(bm, (sx * 18.0, yi_u, -10.0), (sx * 26.0, yi_u + 14.0, 6.0), 3.0, 3.2, bevel=0.4, mat_idx=2)

    # 6. TWIN TOWERING EPISODE I COMMAND BRIDGES, SENSOR DISHES & ANTENNA MASTS (reaching EXACT Z = +46.378!)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 3.0, 31.5)), 26.0, 24.0, 12.0, bevel=2.2, segs=2, mat_idx=0)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 3.0, 37.8)), 18.0, 16.0, 4.6, bevel=0.9, segs=2, mat_idx=2)
    # Twin prominent elevated Episode I command bridge spires rising cleanly above the Core Ship dome!
    for sx in (-1.0, 1.0):
        # Tapered bridge tower neck pedestal
        bm_chamfer_box(bm, Matrix.Translation((sx * 16.5, 3.5, 34.5)), 7.2, 11.5, 16.0, bevel=1.2, segs=2, mat_idx=2)
        bm_chamfer_box(bm, Matrix.Translation((sx * 16.5, 2.8, 39.2)), 9.2, 10.5, 5.2, bevel=0.9, segs=2, mat_idx=0)
        # Cantilevered armored command bridge head with slender dark-mullioned warm-amber viewports!
        bm_chamfer_box(bm, Matrix.Translation((sx * 16.5, 2.0, 43.2)), 14.4, 10.8, 3.8, bevel=0.80, segs=2, mat_idx=0)
        bm_chamfer_box(bm, Matrix.Translation((sx * 16.5, 2.0, 45.2)), 10.2, 7.2, 1.25, bevel=0.28, segs=2, mat_idx=2)
        # Dark brow/sill framing slender warm-amber panoramic viewports + vertical mullions!
        bm_chamfer_box(bm, Matrix.Translation((sx * 16.5, -3.35, 43.8)), 12.4, 0.85, 0.42, bevel=0.08, mat_idx=2)
        bm_chamfer_box(bm, Matrix.Translation((sx * 16.5, -3.35, 42.6)), 12.4, 0.85, 0.42, bevel=0.08, mat_idx=2)
        bm_chamfer_box(bm, Matrix.Translation((sx * 16.5, -3.42, 43.2)), 11.4, 0.45, 0.82, bevel=0.0, mat_idx=4)
        for mx_b in (-4.0, -1.5, 1.5, 4.0):
            bm_chamfer_box(bm, Matrix.Translation((sx * 16.5 + mx_b, -3.62, 43.2)), 0.42, 0.32, 1.05, bevel=0.06, mat_idx=2)
        bm_chamfer_box(bm, Matrix.Translation((sx * 23.6, 2.0, 43.2)), 0.55, 7.8, 0.82, bevel=0.0, mat_idx=4)
        # Multi-stage communications antenna masts crowning twin bridges (hitting EXACT Z = +46.378!)
        bm_cyl_between(bm, (sx * 13.0, 4.5, 44.8), (sx * 13.0, 4.5, 46.378), 0.72, 0.24, segs=24, mat_idx=2)
        bm_cyl_between(bm, (sx * 19.5, 5.5, 44.8), (sx * 19.5, 5.5, 46.35), 0.62, 0.20, segs=24, mat_idx=2)
    # Cross-bridge skyway linking the twin command towers
    bm_chamfer_box(bm, Matrix.Translation((0.0, 3.0, 42.8)), 22.0, 5.4, 3.2, bevel=0.65, segs=2, mat_idx=2)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 0.25, 42.8)), 15.0, 0.5, 0.78, bevel=0.0, mat_idx=4)

    # Dorsal circular parabolic radar sensor dishes atop rear command spine
    bm_chamfer_box(bm, Matrix.Translation((0.0, 142.0, 26.5)), 56.0, 38.0, 14.0, bevel=2.8, mat_idx=0)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 146.0, 34.5)), 38.0, 24.0, 7.5, bevel=1.6, mat_idx=2)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 122.8, 28.0)), 44.0, 1.0, 2.6, bevel=0.0, mat_idx=4)
    for sx in (-1.0, 1.0):
        dish_m = Matrix.Translation((sx * 20.0, 140.0, 37.5)) @ Matrix.Rotation(math.radians(64.0), 4, "X") @ Matrix.Rotation(sx * math.radians(18.0), 4, "Z")
        bm_circular_dish(bm, dish_m, radius=6.8, depth=2.2, segs=24, mat_front=0, mat_back=2)

    # 7. MASSIVE AFT REACTOR BULKHEAD & CYAN-BLUE STERN ENGINE ARRAY (Y = +158 .. +200.0!)
    #    Aligned 1:1 with ship_catalog.gd 5 primary nozzles:
    #      (0.0, 199.0, -2.0, r=11.5), (+/-28.0, 197.5, -2.0, r=9.8), (+/-52.0, 194.5, -2.0, r=8.2)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 166.0, -2.5)), 142.0, 34.0, 44.0, bevel=4.5, mat_idx=0)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 174.0, -2.5)), 128.0, 22.0, 36.0, bevel=3.2, mat_idx=2)
    # Recessed glowing cyan-blue stern reactor cooling vent banks flanking the thruster bay!
    for sx in (-1.0, 1.0):
        bm_chamfer_box(bm, Matrix.Translation((sx * 64.0, 182.5, 11.0)), 14.0, 2.2, 5.2, bevel=0.0, mat_idx=3)
        bm_chamfer_box(bm, Matrix.Translation((sx * 64.0, 182.5, -14.5)), 14.0, 2.2, 4.8, bevel=0.0, mat_idx=3)
        # Armored louver slats over cyan reactor vents
        for lx in (-4.5, 0.0, 4.5):
            bm_chamfer_box(bm, Matrix.Translation((sx * 64.0 + lx, 183.6, 11.0)), 1.2, 1.2, 5.8, bevel=0.15, mat_idx=2)
            bm_chamfer_box(bm, Matrix.Translation((sx * 64.0 + lx, 183.6, -14.5)), 1.2, 1.2, 5.4, bevel=0.15, mat_idx=2)

    # 5 Massive Primary 48-Segment Ion Engine Bells (EXACT ship_catalog.gd alignment!)
    primary_engines = [
        (0.0, 200.00, -2.0, 11.5, 14.2, 34.0),
        (-28.0, 197.50, -2.0, 9.8, 12.2, 32.0),
        (28.0, 197.50, -2.0, 9.8, 12.2, 32.0),
        (-52.0, 194.50, -2.0, 8.2, 10.4, 29.0),
        (52.0, 194.50, -2.0, 8.2, 10.4, 29.0),
    ]
    for ex, ey, ez, rg, ro, elen in primary_engines:
        bm_engine_bell(
            bm,
            mouth_pos=(ex, ey, ez),
            r_glow=rg,
            r_outer=ro,
            length=elen,
            segs=48,
            mat_body=0,
            mat_dark=2,
            mat_glow=3,
            mat_trim=1,
            n_fins=20,
            n_vanes=12,
            collar_rings=4,
        )

    # 6 Auxiliary Secondary Stabilizer Thruster Bells tucked cleanly above & flanking primary bank
    aux_engines = [
        (-14.5, 188.0, 12.5, 3.8, 5.0, 18.0),
        (14.5, 188.0, 12.5, 3.8, 5.0, 18.0),
        (-40.5, 186.5, 11.5, 3.6, 4.8, 17.0),
        (40.5, 186.5, 11.5, 3.6, 4.8, 17.0),
        (-69.5, 184.0, -3.5, 4.0, 5.2, 18.0),
        (69.5, 184.0, -3.5, 4.0, 5.2, 18.0),
    ]
    for ex, ey, ez, rg, ro, elen in aux_engines:
        bm_engine_bell(
            bm,
            mouth_pos=(ex, ey, ez),
            r_glow=rg,
            r_outer=ro,
            length=elen,
            segs=32,
            mat_body=0,
            mat_dark=2,
            mat_glow=3,
            mat_trim=2,
            n_fins=12,
            n_vanes=8,
            collar_rings=3,
        )

    res = finalize_and_export(
        bm,
        uv_layer,
        mats,
        obj_name="Lucrehulk_AAA_Battleship",
        glb_path=os.path.join(FOTG_DIR, "lucrehulk.glb"),
        uv_scale=0.011,
        glow_mats=(3, 4),
        target_key="lucrehulk",
    )
    print("Built AAA Lucrehulk Battleship in %.2fs" % (time.time() - t0))
    return res


# ===========================================================================
# 6. Fresh Re-Import Beauty & Close-Up Visual Inspection Renderer (EEVEE)
# ===========================================================================

def render_ship_inspection(name, glb_path):
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=glb_path)
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    bmin = Vector((1e9, 1e9, 1e9))
    bmax = Vector((-1e9, -1e9, -1e9))
    for o in objs:
        deps = bpy.context.evaluated_depsgraph_get()
        eo = o.evaluated_get(deps)
        me = eo.to_mesh()
        mw = o.matrix_world
        for v in me.vertices:
            w = mw @ v.co
            for i in range(3):
                bmin[i] = min(bmin[i], w[i])
                bmax[i] = max(bmax[i], w[i])
        eo.to_mesh_clear()

    ctr = (bmin + bmax) * 0.5
    sz = bmax - bmin
    max_d = max(sz.x, sz.y, sz.z)

    sc = bpy.context.scene
    sc.render.engine = "BLENDER_EEVEE"
    sc.render.resolution_x = 1200
    sc.render.resolution_y = 820
    sc.render.image_settings.file_format = "PNG"
    sc.view_settings.view_transform = "AgX"

    sc.world = bpy.data.worlds.new("SpaceWorld")
    sc.world.use_nodes = True
    bg = sc.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.015, 0.022, 0.038, 1.0)
        bg.inputs[1].default_value = 0.55

    # Warm sunlight key + cool cyan orbital rim + soft fill so PBR roughness/normal breakup shines!
    def add_sun(lname, energy, color, rot_deg):
        ld = bpy.data.lights.new(lname, "SUN")
        ld.energy = energy
        ld.color = color
        lo = bpy.data.objects.new(lname, ld)
        sc.collection.objects.link(lo)
        lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)

    add_sun("KeySun", 4.2, (1.0, 0.94, 0.86), (48, 18, -32))
    add_sun("RimCyan", 1.8, (0.48, 0.78, 1.0), (-32, -25, 148))
    add_sun("FillSoft", 0.7, (0.72, 0.80, 0.95), (72, 0, 95))

    cd = bpy.data.cameras.new("Cam")
    cd.lens = 42.0
    cd.clip_start = 0.2
    cd.clip_end = 10000.0
    cam = bpy.data.objects.new("Cam", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam

    # 3 Mandatory Beauty / Inspection Shots per ship
    if name == "arquitens":
        shots = [
            ("hero_34", ctr + Vector((max_d * 0.68, -max_d * 0.80, max_d * 0.42)), ctr + Vector((0, -4, 0)), 40.0),
            ("stern_engines", ctr + Vector((-max_d * 0.56, max_d * 0.82, max_d * 0.26)), ctr + Vector((0, 32, -2)), 42.0),
            ("bridge_closeup", Vector((24.0, -8.0, 22.0)), Vector((0.0, 15.0, 7.5)), 50.0),
        ]
    elif name == "cr90":
        shots = [
            ("hero_34", ctr + Vector((max_d * 0.68, -max_d * 0.76, max_d * 0.36)), ctr + Vector((0, -2, 0)), 42.0),
            ("stern_engines", ctr + Vector((-max_d * 0.52, max_d * 0.76, max_d * 0.24)), ctr + Vector((0, 22, -1)), 42.0),
            ("bridge_closeup", Vector((12.5, -51.0, 5.8)), Vector((0.0, -34.0, 0.0)), 48.0),
        ]
    else:  # lucrehulk
        shots = [
            ("hero_34", ctr + Vector((max_d * 0.74, -max_d * 0.82, max_d * 0.44)), ctr + Vector((0, -8, 0)), 40.0),
            ("stern_engines", ctr + Vector((-max_d * 0.56, max_d * 0.82, max_d * 0.28)), ctr + Vector((0, 125, -4)), 42.0),
            ("bridge_closeup", Vector((72.0, -92.0, 66.0)), Vector((0.0, 4.0, 22.0)), 48.0),
        ]

    saved = []
    for tag, cpos, clook, lens in shots:
        cd.lens = lens
        cam.location = cpos
        cam.rotation_euler = (clook - cpos).to_track_quat("-Z", "Y").to_euler()
        out_p = os.path.join(RENDER_DIR, "%s_%s.png" % (name, tag))
        sc.render.filepath = out_p
        bpy.ops.render.render(write_still=True)
        saved.append(out_p)
    return saved


def main():
    t0 = time.time()
    only, skip_render = parse_args()
    builders = [
        ("arquitens", build_arquitens_aaa),
        ("cr90", build_cr90_aaa),
        ("lucrehulk", build_lucrehulk_aaa),
    ]
    report = {}
    for key, fn in builders:
        if only is not None and key not in only:
            continue
        info = fn()
        if not skip_render:
            info["renders"] = render_ship_inspection(key, info["glb"])
        report[key] = info

    rep_path = os.path.join(RENDER_DIR, "capitals_report.json")
    with open(rep_path, "w", encoding="ascii") as f:
        json.dump(report, f, indent=2)
    print("ALL DONE in %.2fs -> %s" % (time.time() - t0, rep_path))


if __name__ == "__main__":
    main()
