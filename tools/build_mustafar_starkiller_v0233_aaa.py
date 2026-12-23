#!/usr/bin/env python3
"""
Build 5 Film-Reference AAA Landmarks for Mustafar, Starkiller Base & Exegol
(Omega Squadrons v0.23.3).

Exports 5 packed PBR GLB assets (Y-up glTF 2.0, grounded cleanly at Y=0.0m):
  1. assets/env/mustafar_mining_complex.glb  (~320m span, Ep. III Klegger Corp Refinery)
  2. assets/env/mustafar_vader_castle.glb    (~260m tall, Rogue One Fortress Vader)
  3. assets/env/starkiller_oscillator.glb    (~380m wide, 145m tall, Ep. VII Thermal Oscillator)
  4. assets/env/snow_pine.glb                (~24m tall, 3-tree snow-laden alpine spruce cluster)
  5. assets/env/exegol_citadel.glb           (~340m tall, Ep. IX Floating Sith Citadel)

Also re-imports all 5 exported GLBs and renders a 6-panel (3x2) Blender 5.3
EEVEE studio verification contact sheet including close-up inspection panels.

Usage:
  blender --background --python tools/build_mustafar_starkiller_v0233_aaa.py -- [--out-root <repo>] [--studio-out <png>] [--skip-render]

Strictly 7-bit ASCII. Requires Blender 5.3+ (bundled numpy & PIL).
"""

import json
import math
import os
import shutil
import struct
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Euler, Matrix, Vector
from PIL import Image, ImageDraw, ImageFont


DEFAULT_STUDIO_OUT = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0233_mustafar_starkiller_studio.png"
)


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    studio_out = DEFAULT_STUDIO_OUT
    skip_render = False
    only_assets = None
    i = 0
    while i < len(argv):
        if argv[i] == "--out-root" and i + 1 < len(argv):
            repo_root = os.path.abspath(argv[i + 1])
            i += 2
        elif argv[i] == "--studio-out" and i + 1 < len(argv):
            studio_out = os.path.abspath(argv[i + 1])
            i += 2
        elif argv[i] == "--skip-render":
            skip_render = True
            i += 1
        elif argv[i] == "--only" and i + 1 < len(argv):
            only_assets = set(x.strip() for x in argv[i + 1].split(",") if x.strip())
            i += 2
        else:
            i += 1
    return repo_root, studio_out, skip_render, only_assets


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ===========================================================================
# 1. Vectorized Procedural PBR Texture Engine (NumPy + PIL)
# ===========================================================================

def _hash2(ix, iy, seed=0):
    n = (
        ix.astype(np.int64) * 374761393
        + iy.astype(np.int64) * 668265263
        + int(seed) * 1442695041
    ) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n = n ^ (n >> 16)
    return n.astype(np.float32) / 4294967295.0


def _tileable_noise(size, period, seed=0):
    coords = np.linspace(0.0, float(period), size, endpoint=False, dtype=np.float32)
    gy, gx = np.meshgrid(coords, coords, indexing="ij")
    ix = np.floor(gx).astype(np.int64) % period
    iy = np.floor(gy).astype(np.int64) % period
    ix1 = (ix + 1) % period
    iy1 = (iy + 1) % period
    fx = gx - np.floor(gx)
    fy = gy - np.floor(gy)
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    a = _hash2(ix, iy, seed)
    b = _hash2(ix1, iy, seed)
    c = _hash2(ix, iy1, seed)
    d = _hash2(ix1, iy1, seed)
    return (a * (1.0 - ux) + b * ux) * (1.0 - uy) + (c * (1.0 - ux) + d * ux) * uy


def _fbm_tileable(size, base_period=4, octaves=5, seed=11, persistence=0.5):
    out = np.zeros((size, size), dtype=np.float32)
    amp = 0.5
    tot = 0.0
    p = base_period
    for o in range(octaves):
        out += amp * _tileable_noise(size, p, seed + o * 29)
        tot += amp
        amp *= persistence
        p = min(size // 2, p * 2)
    return np.clip(out / max(1e-6, tot), 0.0, 1.0)


def _ridged_tileable(size, base_period=6, octaves=4, seed=41, persistence=0.52):
    out = np.zeros((size, size), dtype=np.float32)
    amp = 0.5
    tot = 0.0
    p = base_period
    for o in range(octaves):
        n = _tileable_noise(size, p, seed + o * 37)
        r = 1.0 - np.abs(n * 2.0 - 1.0)
        out += amp * (r * r)
        tot += amp
        amp *= persistence
        p = min(size // 2, p * 2)
    return np.clip(out / max(1e-6, tot), 0.0, 1.0)


def _height_to_normal(height_map, strength=3.4):
    gx = (
        np.roll(height_map, -1, axis=1)
        - np.roll(height_map, 1, axis=1)
        + 0.5
        * (
            np.roll(np.roll(height_map, -1, axis=1), -1, axis=0)
            - np.roll(np.roll(height_map, 1, axis=1), -1, axis=0)
        )
        + 0.5
        * (
            np.roll(np.roll(height_map, -1, axis=1), 1, axis=0)
            - np.roll(np.roll(height_map, 1, axis=1), 1, axis=0)
        )
    ) * 0.5
    gy = (
        np.roll(height_map, -1, axis=0)
        - np.roll(height_map, 1, axis=0)
        + 0.5
        * (
            np.roll(np.roll(height_map, -1, axis=0), -1, axis=1)
            - np.roll(np.roll(height_map, 1, axis=0), -1, axis=1)
        )
        + 0.5
        * (
            np.roll(np.roll(height_map, -1, axis=0), 1, axis=1)
            - np.roll(np.roll(height_map, 1, axis=0), 1, axis=1)
        )
    ) * 0.5
    nx = -gx * strength
    ny = gy * strength
    nz = np.ones_like(height_map)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    rgb = np.stack([nx / ln * 0.5 + 0.5, ny / ln * 0.5 + 0.5, nz / ln * 0.5 + 0.5], axis=-1)
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def _save_jpg(arr_u8, path, quality=90):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(arr_u8, mode="RGB").save(path, format="JPEG", quality=quality, optimize=True)


def _make_vertical_streaks(size, freq_x=24, seed=901):
    s_small = max(64, size // 4)
    n = _fbm_tileable(s_small, freq_x, 4, seed=seed)
    v_blur = (
        np.roll(n, -2, axis=0)
        + np.roll(n, -1, axis=0)
        + n
        + np.roll(n, 1, axis=0)
        + np.roll(n, 2, axis=0)
    ) * 0.2
    col_mean = np.mean(v_blur, axis=0, keepdims=True)
    mix = 0.55 * col_mean + 0.45 * v_blur
    im = Image.fromarray(np.clip(mix * 255.0, 0, 255).astype(np.uint8), mode="L")
    return np.asarray(im.resize((size, size), Image.BILINEAR), dtype=np.float32) / 255.0


def _build_panel_grid(size, seed=2002, row_range=(84, 172), col_range=(92, 210), hatch_prob=0.22):
    S = size
    rng = np.random.default_rng(seed)
    seam = np.zeros((S, S), dtype=np.float32)
    bevel = np.zeros((S, S), dtype=np.float32)
    pvar = np.zeros((S, S), dtype=np.float32)
    pheight = np.zeros((S, S), dtype=np.float32)
    rivet = np.zeros((S, S), dtype=np.float32)

    y_cuts = [0]
    cy = 0
    while cy < S - row_range[0]:
        cy += int(rng.integers(row_range[0], row_range[1]))
        if cy < S - 40:
            y_cuts.append(cy)
    y_cuts.append(S)

    sw = max(2, S // 384)
    bw = max(2, S // 340)

    for iy in range(len(y_cuts) - 1):
        y0, y1 = y_cuts[iy], y_cuts[iy + 1]
        row_h = y1 - y0
        seam[y0 : min(S, y0 + sw), :] = 1.0
        if y0 + sw + bw < S:
            bevel[y0 + sw : min(S, y0 + sw + bw), :] += 0.52
        if y0 - bw >= 0:
            bevel[y0 - bw : y0, :] -= 0.30

        brng = np.random.default_rng(seed + 1700 + iy * 37)
        x_cuts = [0]
        cx = 0
        while cx < S - col_range[0]:
            cx += int(brng.integers(col_range[0], col_range[1]))
            if cx < S - 44:
                x_cuts.append(cx)
        x_cuts.append(S)

        for ix in range(len(x_cuts) - 1):
            x0, x1 = x_cuts[ix], x_cuts[ix + 1]
            pw = x1 - x0
            v = float(brng.uniform(-0.095, 0.095))
            pvar[y0:y1, x0:x1] = v
            pheight[y0:y1, x0:x1] += v * 1.8
            seam[y0:y1, x0 : min(S, x0 + sw)] = np.maximum(seam[y0:y1, x0 : min(S, x0 + sw)], 0.92)
            if x0 + sw + bw < S:
                bevel[y0:y1, x0 + sw : min(S, x0 + sw + bw)] += 0.40
            if row_h >= 54 and pw >= 60:
                step_r = max(18, row_h // 4)
                step_c = max(22, pw // 4)
                for ry in range(y0 + 10, y1 - 10, step_r):
                    rivet[ry : ry + 3, x0 + 9 : x0 + 12] = 1.0
                    rivet[ry : ry + 3, x1 - 12 : x1 - 9] = 1.0
                for rx in range(x0 + 16, x1 - 14, step_c):
                    rivet[y0 + 9 : y0 + 12, rx : rx + 3] = 1.0
                    rivet[y1 - 12 : y1 - 9, rx : rx + 3] = 1.0
            if brng.random() < hatch_prob and row_h >= 78 and pw >= 84:
                hy0 = y0 + int(row_h * 0.24)
                hy1 = y1 - int(row_h * 0.24)
                hx0 = x0 + int(pw * 0.22)
                hx1 = x1 - int(pw * 0.22)
                pheight[hy0:hy1, hx0:hx1] -= 0.30
                seam[hy0 : hy0 + sw, hx0:hx1] = 1.0
                seam[hy1 - sw : hy1, hx0:hx1] = 1.0
                seam[hy0:hy1, hx0 : hx0 + sw] = 1.0
                seam[hy0:hy1, hx1 - sw : hx1] = 1.0
    return seam, bevel, pvar, pheight, rivet


# ===========================================================================
# 2. Blender 5.3 PBR + glTF 2.0 ORM Material Builder
# ===========================================================================

def _get_gltf_occlusion_group():
    name = "glTF Material Output"
    grp = bpy.data.node_groups.get(name)
    if grp is None:
        grp = bpy.data.node_groups.new(name, "ShaderNodeTree")
        grp.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    return grp


def make_pbr_mat(
    name,
    alb_path,
    nrm_path=None,
    orm_path=None,
    emi_path=None,
    metallic=0.10,
    roughness=0.65,
    nrm_strength=1.15,
    emi_str=0.0,
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    img_alb = bpy.data.images.load(alb_path, check_existing=True)
    img_alb.pack()
    tex_alb.image = img_alb
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    if orm_path:
        tex_orm = nt.nodes.new("ShaderNodeTexImage")
        img_orm = bpy.data.images.load(orm_path, check_existing=True)
        img_orm.colorspace_settings.name = "Non-Color"
        img_orm.pack()
        tex_orm.image = img_orm
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

        gltf_ao = nt.nodes.new("ShaderNodeGroup")
        gltf_ao.node_tree = _get_gltf_occlusion_group()
        nt.links.new(sep.outputs["Red"], gltf_ao.inputs["Occlusion"])
    else:
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness

    if nrm_path:
        tex_nrm = nt.nodes.new("ShaderNodeTexImage")
        img_nrm = bpy.data.images.load(nrm_path, check_existing=True)
        img_nrm.colorspace_settings.name = "Non-Color"
        img_nrm.pack()
        tex_nrm.image = img_nrm
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = nrm_strength
        nt.links.new(tex_nrm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if emi_path and emi_str > 0.0:
        tex_emi = nt.nodes.new("ShaderNodeTexImage")
        img_emi = bpy.data.images.load(emi_path, check_existing=True)
        img_emi.pack()
        tex_emi.image = img_emi
        nt.links.new(tex_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emi_str

    return mat


# ===========================================================================
# 3. BMesh Architectural & Sculpted Geometry Helpers (>= 24 Segs on Curves)
# ===========================================================================

def _apply_local_box_uv(faces, uv_layer, inv_xform, uv_scale=0.04):
    for f in faces:
        if not f.is_valid:
            continue
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            p = inv_xform @ lp.vert.co
            if az >= ax and az >= ay:
                lp[uv_layer].uv = (p.x * uv_scale, p.y * uv_scale)
            elif ax >= ay:
                lp[uv_layer].uv = (p.y * uv_scale, p.z * uv_scale)
            else:
                lp[uv_layer].uv = (p.x * uv_scale, p.z * uv_scale)


def add_beveled_box(bm, uv_layer, size_xyz, xform, mat_idx=0, bevel_w=0.18, segs=1, uv_scale=0.04):
    sx, sy, sz = size_xyz
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    local_pts = [
        (-hx, -hy, -hz),
        (hx, -hy, -hz),
        (hx, hy, -hz),
        (-hx, hy, -hz),
        (-hx, -hy, hz),
        (hx, -hy, hz),
        (hx, hy, hz),
        (-hx, hy, hz),
    ]
    verts = [bm.verts.new(xform @ Vector(p)) for p in local_pts]
    idx_faces = [
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (1, 2, 6, 5),
        (2, 3, 7, 6),
        (3, 0, 4, 7),
    ]
    faces = []
    for fi in idx_faces:
        f = bm.faces.new([verts[k] for k in fi])
        f.material_index = mat_idx
        f.smooth = True
        faces.append(f)
    if bevel_w > 0.0:
        max_b = min(sx, sy, sz) * 0.28
        bw = min(bevel_w, max_b)
        if bw > 1e-4:
            edges = list({e for f in faces for e in f.edges})
            res = bmesh.ops.bevel(
                bm,
                geom=edges,
                offset=bw,
                offset_type="OFFSET",
                segments=segs,
                profile=0.5,
                affect="EDGES",
                clamp_overlap=True,
            )
            bfaces = res.get("faces", [])
            for f in bfaces:
                if f.is_valid:
                    f.material_index = mat_idx
                    f.smooth = True
            faces = [f for f in set(faces) | set(bfaces) if f.is_valid]
    _apply_local_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale=uv_scale)
    return faces


def add_prism_extrude(bm, uv_layer, mat_idx, poly_2d, z0, z1, xform=None, bevel_w=0.14, segs=1, uv_scale=0.04):
    if xform is None:
        xform = Matrix.Identity(4)
    bot_v = [bm.verts.new(xform @ Vector((x, y, z0))) for (x, y) in poly_2d]
    top_v = [bm.verts.new(xform @ Vector((x, y, z1))) for (x, y) in poly_2d]
    n = len(poly_2d)
    faces = []
    f_bot = bm.faces.new(list(reversed(bot_v)))
    f_top = bm.faces.new(top_v)
    f_bot.material_index = mat_idx
    f_top.material_index = mat_idx
    f_bot.smooth = True
    f_top.smooth = True
    faces.extend([f_bot, f_top])
    for i in range(n):
        j = (i + 1) % n
        f = bm.faces.new((bot_v[i], bot_v[j], top_v[j], top_v[i]))
        f.material_index = mat_idx
        f.smooth = True
        faces.append(f)
    if bevel_w > 0.0:
        edges = list({e for f in faces for e in f.edges})
        res = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bevel_w,
            offset_type="OFFSET",
            segments=segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        bfaces = res.get("faces", [])
        for f in bfaces:
            if f.is_valid:
                f.material_index = mat_idx
                f.smooth = True
        faces = [f for f in set(faces) | set(bfaces) if f.is_valid]
    _apply_local_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale=uv_scale)
    return faces


def add_tapered_box(
    bm,
    uv_layer,
    bot_xy,
    top_xy,
    z0,
    z1,
    xform=None,
    mat_idx=0,
    bevel_w=0.22,
    segs=1,
    uv_scale=0.035,
    top_offset_xy=(0.0, 0.0),
):
    """Build a sloped trapezoidal/pyramidal frustum block with clean edge bevels."""
    if xform is None:
        xform = Matrix.Identity(4)
    bx, by = bot_xy[0] * 0.5, bot_xy[1] * 0.5
    tx, ty = top_xy[0] * 0.5, top_xy[1] * 0.5
    ox, oy = top_offset_xy
    pts = [
        (-bx, -by, z0),
        (bx, -by, z0),
        (bx, by, z0),
        (-bx, by, z0),
        (-tx + ox, -ty + oy, z1),
        (tx + ox, -ty + oy, z1),
        (tx + ox, ty + oy, z1),
        (-tx + ox, ty + oy, z1),
    ]
    verts = [bm.verts.new(xform @ Vector(p)) for p in pts]
    idx_faces = [
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (1, 2, 6, 5),
        (2, 3, 7, 6),
        (3, 0, 4, 7),
    ]
    faces = []
    for fi in idx_faces:
        f = bm.faces.new([verts[k] for k in fi])
        f.material_index = mat_idx
        f.smooth = True
        faces.append(f)
    if bevel_w > 0.0:
        edges = list({e for f in faces for e in f.edges})
        res = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bevel_w,
            offset_type="OFFSET",
            segments=segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        bfaces = res.get("faces", [])
        for f in bfaces:
            if f.is_valid:
                f.material_index = mat_idx
                f.smooth = True
        faces = [f for f in set(faces) | set(bfaces) if f.is_valid]
    _apply_local_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale=uv_scale)
    return faces


def add_chamfered_ring_poly(rx, ry, chamfer):
    c = min(chamfer, rx * 0.45, ry * 0.45)
    return [
        (-rx + c, -ry),
        (rx - c, -ry),
        (rx, -ry + c),
        (rx, ry - c),
        (rx - c, ry),
        (-rx + c, ry),
        (-rx, ry - c),
        (-rx, -ry + c),
    ]


def add_lathe(
    bm,
    uv_layer,
    profile_rz,
    segs=28,
    mat_idx=0,
    xform=None,
    cap_bot=True,
    cap_top=True,
    u_rep=2.0,
    v_scale=0.04,
):
    segs = max(24, segs)
    if xform is None:
        xform = Matrix.Identity(4)

    arc_v = [0.0]
    for i in range(1, len(profile_rz)):
        dr = profile_rz[i][0] - profile_rz[i - 1][0]
        dz = profile_rz[i][1] - profile_rz[i - 1][1]
        arc_v.append(arc_v[-1] + math.hypot(dr, dz))

    rings = []
    for r, z in profile_rz:
        ring = []
        for s in range(segs):
            a = (2.0 * math.pi * s) / float(segs)
            co = xform @ Vector((r * math.cos(a), r * math.sin(a), z))
            ring.append(bm.verts.new(co))
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0 = rings[i]
        r1 = rings[i + 1]
        v0 = arc_v[i] * v_scale
        v1 = arc_v[i + 1] * v_scale
        for s in range(segs):
            sn = (s + 1) % segs
            u0 = (s / float(segs)) * u_rep
            u1 = ((s + 1) / float(segs)) * u_rep
            f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)

    if cap_bot and profile_rz[0][0] > 1e-4:
        c0 = bm.verts.new(xform @ Vector((0.0, 0.0, profile_rz[0][1])))
        r_cap = profile_rz[0][0]
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((c0, rings[0][sn], rings[0][s]))
            f.material_index = mat_idx
            f.smooth = False
            a0 = (2.0 * math.pi * s) / float(segs)
            a1 = (2.0 * math.pi * sn) / float(segs)
            sc = min(0.45, r_cap * 0.025)
            f.loops[0][uv_layer].uv = (0.5, 0.5)
            f.loops[1][uv_layer].uv = (0.5 + sc * math.cos(a1), 0.5 + sc * math.sin(a1))
            f.loops[2][uv_layer].uv = (0.5 + sc * math.cos(a0), 0.5 + sc * math.sin(a0))

    if cap_top and profile_rz[-1][0] > 1e-4:
        c1 = bm.verts.new(xform @ Vector((0.0, 0.0, profile_rz[-1][1])))
        r_cap = profile_rz[-1][0]
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((c1, rings[-1][s], rings[-1][sn]))
            f.material_index = mat_idx
            f.smooth = False
            a0 = (2.0 * math.pi * s) / float(segs)
            a1 = (2.0 * math.pi * sn) / float(segs)
            sc = min(0.45, r_cap * 0.025)
            f.loops[0][uv_layer].uv = (0.5, 0.5)
            f.loops[1][uv_layer].uv = (0.5 + sc * math.cos(a0), 0.5 + sc * math.sin(a0))
            f.loops[2][uv_layer].uv = (0.5 + sc * math.cos(a1), 0.5 + sc * math.sin(a1))


def add_tube_between(bm, uv_layer, p0, p1, r0, r1, segs=24, mat_idx=0, uv_scale=0.05, cap=True):
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-4:
        return
    q = dv.normalized().to_track_quat("Z", "Y")
    xf = Matrix.Translation(v0) @ q.to_matrix().to_4x4()
    add_lathe(
        bm,
        uv_layer,
        [(r0, 0.0), (r1, length)],
        segs=max(24, segs),
        mat_idx=mat_idx,
        xform=xf,
        cap_bot=cap,
        cap_top=cap,
        u_rep=1.0,
        v_scale=uv_scale,
    )


def add_curved_pipe(bm, uv_layer, pts, radius, segs=24, mat_idx=0, uv_scale=0.05, cap_start=True, cap_end=True):
    segs = max(24, segs)
    vecs = [Vector(p) for p in pts]
    if len(vecs) < 2:
        return
    arc = [0.0]
    for i in range(1, len(vecs)):
        arc.append(arc[-1] + (vecs[i] - vecs[i - 1]).length)

    rings = []
    prev_n = None
    for i, p in enumerate(vecs):
        if i == 0:
            tang = (vecs[1] - vecs[0]).normalized()
        elif i == len(vecs) - 1:
            tang = (vecs[-1] - vecs[-2]).normalized()
        else:
            t0 = (vecs[i] - vecs[i - 1]).normalized()
            t1 = (vecs[i + 1] - vecs[i]).normalized()
            tang = t0 + t1
            tang = tang.normalized() if tang.length > 1e-5 else t1
        if prev_n is None:
            ref = Vector((0.0, 0.0, 1.0)) if abs(tang.z) < 0.9 else Vector((1.0, 0.0, 0.0))
            nvec = tang.cross(ref).normalized()
        else:
            nvec = prev_n - tang * prev_n.dot(tang)
            if nvec.length < 1e-5:
                ref = Vector((0.0, 0.0, 1.0)) if abs(tang.z) < 0.9 else Vector((1.0, 0.0, 0.0))
                nvec = tang.cross(ref).normalized()
            else:
                nvec.normalize()
        bvec = tang.cross(nvec).normalized()
        prev_n = nvec

        ring = []
        for s in range(segs):
            a = (2.0 * math.pi * s) / float(segs)
            co = p + (nvec * math.cos(a) + bvec * math.sin(a)) * radius
            ring.append(bm.verts.new(co))
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0 = rings[i]
        r1 = rings[i + 1]
        v0 = arc[i] * uv_scale
        v1 = arc[i + 1] * uv_scale
        for s in range(segs):
            sn = (s + 1) % segs
            u0 = (s / float(segs)) * 2.0
            u1 = ((s + 1) / float(segs)) * 2.0
            f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)

    if cap_start:
        c0 = bm.verts.new(vecs[0])
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((c0, rings[0][sn], rings[0][s]))
            f.material_index = mat_idx
            f.smooth = False
            for lp in f.loops:
                lp[uv_layer].uv = (0.5, 0.5)
    if cap_end:
        c1 = bm.verts.new(vecs[-1])
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((c1, rings[-1][s], rings[-1][sn]))
            f.material_index = mat_idx
            f.smooth = False
            for lp in f.loops:
                lp[uv_layer].uv = (0.5, 0.5)


def add_lofted_solid(bm, uv_layer, ring_verts_list, mat_idx=0, uv_scale=0.03, cap_bot=True, cap_top=True, smooth=True):
    n_rings = len(ring_verts_list)
    if n_rings < 2:
        return []
    n_pts = len(ring_verts_list[0])
    bm_rings = [[bm.verts.new(Vector(p)) for p in ring] for ring in ring_verts_list]
    faces = []
    for i in range(n_rings - 1):
        r0 = bm_rings[i]
        r1 = bm_rings[i + 1]
        for j in range(n_pts):
            jn = (j + 1) % n_pts
            f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            f.material_index = mat_idx
            f.smooth = smooth
            faces.append(f)
    if cap_bot:
        f0 = bm.faces.new(list(reversed(bm_rings[0])))
        f0.material_index = mat_idx
        f0.smooth = False
        faces.append(f0)
    if cap_top:
        f1 = bm.faces.new(bm_rings[-1])
        f1.material_index = mat_idx
        f1.smooth = False
        faces.append(f1)
    _apply_local_box_uv(faces, uv_layer, Matrix.Identity(4), uv_scale=uv_scale)
    return faces


def add_beam_between(bm, uv_layer, p0, p1, width, height, mat_idx=0, bevel_w=0.10, uv_scale=0.04):
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-4:
        return
    mid = (v0 + v1) * 0.5
    q = dv.normalized().to_track_quat("X", "Z")
    xf = Matrix.Translation(mid) @ q.to_matrix().to_4x4()
    add_beveled_box(bm, uv_layer, (length, width, height), xf, mat_idx=mat_idx, bevel_w=bevel_w, segs=1, uv_scale=uv_scale)


def ground_bmesh_to_z0(bm):
    """Ensure minimum Z vertex in the BMesh sits cleanly at Z = 0.000m."""
    if not bm.verts:
        return 0.0
    min_z = min(v.co.z for v in bm.verts)
    if abs(min_z) > 1e-5:
        for v in bm.verts:
            v.co.z -= min_z
    return min_z


def finalize_mesh_obj(name, bm, mats, split_angle_deg=36.0):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)
    if split_angle_deg > 0.0:
        mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
        mod.use_edge_angle = True
        mod.split_angle = math.radians(split_angle_deg)
        mod.use_edge_sharp = True
    return obj


def export_glb_and_inspect(objs, out_glb):
    if not isinstance(objs, (list, tuple)):
        objs = [objs]
    os.makedirs(os.path.dirname(out_glb), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]

    bpy.ops.export_scene.gltf(
        filepath=out_glb,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_jpeg_quality=86,
    )

    with open(out_glb, "rb") as f:
        magic, ver, length = struct.unpack("<4sII", f.read(12))
        jlen, jtype = struct.unpack("<II", f.read(8))
        gltf = json.loads(f.read(jlen).decode("utf-8"))

    accessors = gltf.get("accessors", [])
    meshes = gltf.get("meshes", [])
    images = gltf.get("images", [])
    total_tris = 0
    gmin = [1e9, 1e9, 1e9]
    gmax = [-1e9, -1e9, -1e9]
    for m in meshes:
        for prim in m.get("primitives", []):
            if "indices" in prim:
                total_tris += accessors[prim["indices"]]["count"] // 3
            else:
                total_tris += accessors[prim["attributes"]["POSITION"]]["count"] // 3
            pa = accessors[prim["attributes"]["POSITION"]]
            pmin = pa.get("min", [0, 0, 0])
            pmax = pa.get("max", [0, 0, 0])
            for k in range(3):
                gmin[k] = min(gmin[k], pmin[k])
                gmax[k] = max(gmax[k], pmax[k])

    size_kb = os.path.getsize(out_glb) / 1024.0
    stats = {
        "name": os.path.basename(out_glb),
        "path": out_glb,
        "meshes": len(meshes),
        "primitives": sum(len(m.get("primitives", [])) for m in meshes),
        "tris": total_tris,
        "images": len(images),
        "size_kb": round(size_kb, 1),
        "bbox_min": [round(v, 3) for v in gmin],
        "bbox_max": [round(v, 3) for v in gmax],
        "bbox_size": [round(gmax[k] - gmin[k], 3) for k in range(3)],
    }
    print(
        f"EXPORTED {stats['name']}: tris={stats['tris']}, meshes={stats['meshes']}, "
        f"prims={stats['primitives']}, imgs={stats['images']}, size={stats['size_kb']:.1f} KB, "
        f"glTF_min={stats['bbox_min']}, glTF_max={stats['bbox_max']}, size={stats['bbox_size']}"
    )
    return stats


# ===========================================================================
# 4. ASSET 1: EPISODE III MUSTAFAR KLEGGER CORP MINING COMPLEX (~320m span)
# ===========================================================================

def generate_mustafar_complex_textures(tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}

    soot_col = np.array([0.07, 0.06, 0.055], dtype=np.float32)
    ash_col = np.array([0.22, 0.13, 0.09], dtype=np.float32)

    # 1. Scorched Dark Volcanic Iron-Steel Industrial Hull (2048)
    S = 2048
    seam, bevel, pvar, pheight, rivet = _build_panel_grid(
        S, seed=4101, row_range=(96, 196), col_range=(110, 230), hatch_prob=0.22
    )
    fbm1 = _fbm_tileable(S, 8, 5, seed=4111)
    fbm2 = _fbm_tileable(S, 48, 3, seed=4123)
    streaks = _make_vertical_streaks(S, freq_x=32, seed=4133)

    c_iron = np.array([0.24, 0.23, 0.225], dtype=np.float32)
    c_blue = np.array([0.19, 0.21, 0.245], dtype=np.float32)
    heat_m = np.clip((fbm1 - 0.52) * 2.2, 0.0, 0.55)
    alb = c_iron[None, None, :] * (1.0 - heat_m[..., None]) + c_blue * heat_m[..., None]
    alb *= (1.0 + pvar[..., None] * 0.85 + (fbm2[..., None] - 0.5) * 0.14)
    alb *= (1.0 - seam[..., None] * 0.45) * (1.0 - rivet[..., None] * 0.25)
    alb += bevel[..., None] * np.array([0.07, 0.062, 0.055], dtype=np.float32)
    soot_m = np.clip((streaks * 0.62 + fbm1 * 0.38 - 0.46) * 1.65, 0.0, 0.56)
    alb = alb * (1.0 - soot_m[..., None] * 0.52) + soot_col * (soot_m[..., None] * 0.52)
    ash_m = np.clip(seam * 0.40 + np.clip(fbm1 - 0.64, 0.0, 1.0) * 0.72, 0.0, 0.38)
    alb = alb * (1.0 - ash_m[..., None] * 0.40) + ash_col * (ash_m[..., None] * 0.40)

    nrm = _height_to_normal(
        pheight * 0.34 - seam * 0.76 - rivet * 0.36 + bevel * 0.24 + (fbm2 - 0.5) * 0.18,
        strength=3.6,
    )
    orm = np.stack(
        [
            np.clip(1.0 - seam * 0.46 - rivet * 0.18 - soot_m * 0.24, 0.28, 1.0),
            np.clip(0.36 + soot_m * 0.28 + ash_m * 0.34 + (fbm1 - 0.5) * 0.18 - bevel * 0.12, 0.22, 0.92),
            np.clip(0.76 - soot_m * 0.28 - ash_m * 0.42 - seam * 0.18 + bevel * 0.10, 0.16, 0.92),
        ],
        axis=-1,
    )
    paths["iron_alb"] = os.path.join(tex_dir, "mf_iron_alb.jpg")
    paths["iron_nrm"] = os.path.join(tex_dir, "mf_iron_nrm.jpg")
    paths["iron_orm"] = os.path.join(tex_dir, "mf_iron_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 10, 225).astype(np.uint8), paths["iron_alb"], 90)
    _save_jpg(nrm, paths["iron_nrm"], 90)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), paths["iron_orm"], 88)

    # 2. Copper-Soot / Heat-Blued Refinery Cladding (1024)
    SC = 1024
    sc_s, sc_b, sc_v, sc_h, sc_r = _build_panel_grid(
        SC, seed=4201, row_range=(64, 130), col_range=(76, 150), hatch_prob=0.18
    )
    fb_c1 = _fbm_tileable(SC, 8, 5, seed=4217)
    fb_c2 = _fbm_tileable(SC, 48, 3, seed=4229)
    str_c = _make_vertical_streaks(SC, freq_x=22, seed=4241)

    c_cop = np.array([0.46, 0.27, 0.17], dtype=np.float32)
    c_cop_dk = np.array([0.21, 0.13, 0.09], dtype=np.float32)
    c_mix = np.clip((fb_c1 - 0.38) * 1.5, 0.0, 0.72)
    calb = c_cop[None, None, :] * (1.0 - c_mix[..., None] * 0.48) + c_cop_dk * (c_mix[..., None] * 0.48)
    calb *= (1.0 + sc_v[..., None] * 0.72 + (fb_c2[..., None] - 0.5) * 0.12)
    calb *= (1.0 - sc_s[..., None] * 0.42) * (1.0 - sc_r[..., None] * 0.24)
    calb += sc_b[..., None] * np.array([0.11, 0.07, 0.04], dtype=np.float32)
    csoot = np.clip((str_c * 0.6 + fb_c1 * 0.4 - 0.48) * 1.6, 0.0, 0.52)
    calb = calb * (1.0 - csoot[..., None] * 0.55) + soot_col * (csoot[..., None] * 0.55)

    cnrm = _height_to_normal(
        sc_h * 0.32 - sc_s * 0.72 - sc_r * 0.34 + sc_b * 0.24 + (fb_c2 - 0.5) * 0.15,
        strength=3.4,
    )
    corm = np.stack(
        [
            np.clip(1.0 - sc_s * 0.42 - csoot * 0.24 - sc_r * 0.16, 0.30, 1.0),
            np.clip(0.30 + csoot * 0.32 + sc_s * 0.20 + (fb_c1 - 0.5) * 0.16 - sc_b * 0.10, 0.18, 0.88),
            np.clip(0.84 - csoot * 0.34 - sc_s * 0.18 + sc_b * 0.08, 0.22, 0.94),
        ],
        axis=-1,
    )
    paths["copper_alb"] = os.path.join(tex_dir, "mf_copper_alb.jpg")
    paths["copper_nrm"] = os.path.join(tex_dir, "mf_copper_nrm.jpg")
    paths["copper_orm"] = os.path.join(tex_dir, "mf_copper_orm.jpg")
    _save_jpg(np.clip(calb * 255.0, 10, 232).astype(np.uint8), paths["copper_alb"], 90)
    _save_jpg(cnrm, paths["copper_nrm"], 90)
    _save_jpg(np.clip(corm * 255.0, 0, 255).astype(np.uint8), paths["copper_orm"], 88)

    # 3. Heavy Charred Structural Cast-Iron / Girder Truss (1024)
    yy_d, xx_d = np.mgrid[0:SC, 0:SC].astype(np.float32)
    sd_s, sd_b, sd_v, sd_h, sd_r = _build_panel_grid(
        SC, seed=4301, row_range=(58, 118), col_range=(68, 136), hatch_prob=0.20
    )
    fb_d1 = _fbm_tileable(SC, 10, 5, seed=4313)
    fb_d2 = _fbm_tileable(SC, 56, 3, seed=4327)
    rib = (((yy_d.astype(np.int64) % 24) < 3) | ((xx_d.astype(np.int64) % 48) < 2)).astype(np.float32) * 0.42
    d_gr = np.clip(sd_s * 0.72 + rib * 0.50, 0.0, 1.0)
    c_dk = np.array([0.135, 0.130, 0.128], dtype=np.float32)
    dalb = c_dk[None, None, :] * (1.0 + sd_v[..., None] * 0.70 + (fb_d1[..., None] - 0.5) * 0.24)
    dalb *= (1.0 - d_gr[..., None] * 0.44) * (1.0 - sd_r[..., None] * 0.24)
    dalb += sd_b[..., None] * 0.048
    dnrm = _height_to_normal(
        sd_h * 0.30 - d_gr * 0.70 - sd_r * 0.30 + sd_b * 0.22 + (fb_d2 - 0.5) * 0.18,
        strength=3.6,
    )
    dorm = np.stack(
        [
            np.clip(1.0 - d_gr * 0.44 - sd_r * 0.16, 0.26, 1.0),
            np.clip(0.46 + (fb_d1 - 0.5) * 0.18 + d_gr * 0.22 - sd_b * 0.10, 0.28, 0.94),
            np.clip(0.68 - d_gr * 0.22 + sd_b * 0.10, 0.18, 0.88),
        ],
        axis=-1,
    )
    paths["truss_alb"] = os.path.join(tex_dir, "mf_truss_alb.jpg")
    paths["truss_nrm"] = os.path.join(tex_dir, "mf_truss_nrm.jpg")
    paths["truss_orm"] = os.path.join(tex_dir, "mf_truss_orm.jpg")
    _save_jpg(np.clip(dalb * 255.0, 8, 195).astype(np.uint8), paths["truss_alb"], 90)
    _save_jpg(dnrm, paths["truss_nrm"], 90)
    _save_jpg(np.clip(dorm * 255.0, 0, 255).astype(np.uint8), paths["truss_orm"], 88)

    # 4. Warm Amber / Crimson Control Room Viewport & Beacon Strips (512)
    SE = 512
    ey, ex = np.mgrid[0:SE, 0:SE].astype(np.float32) / float(SE)
    wn = _fbm_tileable(SE, 12, 3, seed=4401)
    mull_x = (np.abs(((ex * 8.0) % 1.0) - 0.5) < 0.41).astype(np.float32)
    mull_y = ((ey > 0.12) & (ey < 0.88) & (np.abs(((ey * 2.0) % 1.0) - 0.5) < 0.40)).astype(np.float32)
    pane = mull_x * mull_y
    v_grad = 0.65 + 0.35 * np.sin(ey * math.pi)
    glow = pane * v_grad * (0.72 + 0.28 * wn)
    w_emi = np.stack(
        [
            np.clip(glow * 1.00, 0.0, 1.0),
            np.clip(glow * 0.50, 0.0, 1.0),
            np.clip(glow * 0.14, 0.0, 1.0),
        ],
        axis=-1,
    )
    w_alb = np.array([0.07, 0.065, 0.06], dtype=np.float32)[None, None, :] * (1.0 - glow[..., None]) + w_emi * 0.85
    paths["win_alb"] = os.path.join(tex_dir, "mf_win_alb.jpg")
    paths["win_emi"] = os.path.join(tex_dir, "mf_win_emi.jpg")
    _save_jpg(np.clip(w_alb * 255.0, 0, 255).astype(np.uint8), paths["win_alb"], 90)
    _save_jpg(np.clip(w_emi * 255.0, 0, 255).astype(np.uint8), paths["win_emi"], 90)

    # 5. Blazing Molten Orange-Gold Lava Slag & Smelter Furnace Core (512)
    ln1 = _fbm_tileable(SE, 6, 5, seed=4501)
    ln2 = _ridged_tileable(SE, 8, 4, seed=4519)
    crust = np.clip((ln1 - 0.54) * 3.4, 0.0, 0.85)
    hot = np.clip(0.35 + 0.65 * ln2 - crust * 0.62, 0.08, 1.0)
    l_emi = np.stack(
        [
            np.clip(hot * 1.25, 0.0, 1.0),
            np.clip(np.power(hot, 1.55) * 0.92, 0.0, 1.0),
            np.clip(np.power(hot, 3.0) * 0.45, 0.0, 1.0),
        ],
        axis=-1,
    )
    l_alb = np.array([0.09, 0.04, 0.02], dtype=np.float32)[None, None, :] * crust[..., None] + l_emi * (1.0 - crust[..., None] * 0.5)
    paths["lava_alb"] = os.path.join(tex_dir, "mf_lava_alb.jpg")
    paths["lava_emi"] = os.path.join(tex_dir, "mf_lava_emi.jpg")
    _save_jpg(np.clip(l_alb * 255.0, 0, 255).astype(np.uint8), paths["lava_alb"], 90)
    _save_jpg(np.clip(l_emi * 255.0, 0, 255).astype(np.uint8), paths["lava_emi"], 90)

    return paths


def build_mustafar_mining_complex(repo_root, tmp_dir):
    """
    Episode III Klegger Corp Mustafar Lava Mining Complex:
      - Span ~320m (X: -158 .. +162m), Height ~168m (Z: 0.0 .. 168.0m)
      - 4 massive splayed armored support piers grounded cleanly at Z=0.0
      - Heat-shielded cantilevered refinery main hull, separation silos, catwalks & manifolds
      - Iconic sweeping arched Lava Collector Arm Crane with 3 suspended glowing magma buckets
      - Tall Control Room / Conference Spire with angled amber-crimson viewports & comms mast
      - Industrial furnace stacks with glowing orange smelter vents
      - Extended octagonal landing pad on -X flank with glowing amber beacon strips
    """
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_mustafar_complex")
    tp = generate_mustafar_complex_textures(tex_dir)

    MAT_IRON = 0
    MAT_COPPER = 1
    MAT_TRUSS = 2
    MAT_WIN = 3
    MAT_LAVA = 4

    mats = [
        make_pbr_mat("Mat_Mustafar_IronHull", tp["iron_alb"], tp["iron_nrm"], tp["iron_orm"], nrm_strength=1.18),
        make_pbr_mat("Mat_Mustafar_CopperBronze", tp["copper_alb"], tp["copper_nrm"], tp["copper_orm"], nrm_strength=1.16),
        make_pbr_mat("Mat_Mustafar_DarkTruss", tp["truss_alb"], tp["truss_nrm"], tp["truss_orm"], nrm_strength=1.15),
        make_pbr_mat("Mat_Mustafar_WindowAmber", tp["win_alb"], emi_path=tp["win_emi"], metallic=0.35, roughness=0.28, emi_str=2.9),
        make_pbr_mat("Mat_Mustafar_LavaSlag", tp["lava_alb"], emi_path=tp["lava_emi"], metallic=0.10, roughness=0.45, emi_str=4.4),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # -----------------------------------------------------------------------
    # 1. MASSIVE REINFORCED VOLCANIC-STEEL SUPPORT PIERS (Z = 0.0 .. 54m)
    # -----------------------------------------------------------------------
    main_piers = [
        (-56.0, -24.0, 22.0, 20.0, 50.0),
        (-56.0, 24.0, 22.0, 20.0, 50.0),
        (16.0, -26.0, 25.0, 22.0, 52.0),
        (16.0, 26.0, 25.0, 22.0, 52.0),
    ]
    for px, py, w0, d0, h0 in main_piers:
        # Wide stepped lava-breaker plinth grounded cleanly at Z = 0.0
        add_tapered_box(bm, uv, (w0 * 1.48, d0 * 1.42), (w0 * 1.15, d0 * 1.12), 0.0, 12.0,
                        Matrix.Translation((px, py, 0.0)), mat_idx=MAT_TRUSS, bevel_w=0.45, uv_scale=0.03)
        # Main tapered volcanic-steel column shaft
        add_tapered_box(bm, uv, (w0 * 1.05, d0 * 1.02), (w0 * 0.72, d0 * 0.74), 11.5, h0 - 4.0,
                        Matrix.Translation((px, py, 0.0)), mat_idx=MAT_IRON, bevel_w=0.40, uv_scale=0.03)
        # Flared armored capital collar under main refinery deck
        add_tapered_box(bm, uv, (w0 * 0.76, d0 * 0.78), (w0 * 1.12, d0 * 1.08), h0 - 5.0, h0 + 2.0,
                        Matrix.Translation((px, py, 0.0)), mat_idx=MAT_COPPER, bevel_w=0.35, uv_scale=0.035)
        # Heavy exterior cooling ribs along pier sides
        for sgn in (-1.0, 1.0):
            add_tapered_box(bm, uv, (4.2, 3.6), (2.4, 2.2), 0.0, h0 - 5.0,
                            Matrix.Translation((px + sgn * (w0 * 0.56), py, 0.0)), mat_idx=MAT_TRUSS, bevel_w=0.22)
            add_tapered_box(bm, uv, (3.6, 4.2), (2.2, 2.4), 0.0, h0 - 5.0,
                            Matrix.Translation((px, py + sgn * (d0 * 0.54), 0.0)), mat_idx=MAT_TRUSS, bevel_w=0.22)
        # Angled magma splash-deflector prow facing +X (toward lava channel)
        prow_poly = [
            (px + w0 * 0.55, py - d0 * 0.40),
            (px + w0 * 1.12, py),
            (px + w0 * 0.55, py + d0 * 0.40),
            (px + w0 * 0.35, py),
        ]
        add_prism_extrude(bm, uv, MAT_COPPER, prow_poly, 0.0, 14.0, bevel_w=0.35, uv_scale=0.035)

    # Heavy horizontal & X-braced cross-girders connecting the 4 main piers
    for z_g in (20.0, 38.0):
        add_beam_between(bm, uv, (-56.0, -24.0, z_g), (16.0, -26.0, z_g), 3.6, 4.2, mat_idx=MAT_TRUSS, bevel_w=0.20)
        add_beam_between(bm, uv, (-56.0, 24.0, z_g), (16.0, 26.0, z_g), 3.6, 4.2, mat_idx=MAT_TRUSS, bevel_w=0.20)
        add_beam_between(bm, uv, (-56.0, -24.0, z_g), (-56.0, 24.0, z_g), 3.8, 4.0, mat_idx=MAT_TRUSS, bevel_w=0.20)
        add_beam_between(bm, uv, (16.0, -26.0, z_g), (16.0, 26.0, z_g), 4.0, 4.4, mat_idx=MAT_TRUSS, bevel_w=0.20)
    # Diagonal seismic cross-braces
    for y_s in (-25.0, 25.0):
        add_beam_between(bm, uv, (-54.0, y_s, 14.0), (14.0, y_s, 42.0), 2.4, 2.8, mat_idx=MAT_TRUSS, bevel_w=0.14)
        add_beam_between(bm, uv, (-54.0, y_s, 42.0), (14.0, y_s, 14.0), 2.4, 2.8, mat_idx=MAT_TRUSS, bevel_w=0.14)

    # Under-deck suspended industrial magma heat-exchanger drums (24 segs) & curved cooling pipes
    for y_d in (-12.0, 12.0):
        xf_drum = Matrix.Translation((-20.0, y_d, 38.0)) @ Matrix.Rotation(math.radians(90.0), 4, "Y")
        drum_prof = [
            (4.8, -28.0), (6.2, -25.5), (6.2, -14.0), (6.9, -13.2), (6.9, -11.5), (6.2, -10.8),
            (6.2, 10.8), (6.9, 11.5), (6.9, 13.2), (6.2, 14.0), (6.2, 25.5), (4.8, 28.0),
        ]
        add_lathe(bm, uv, drum_prof, segs=24, mat_idx=MAT_COPPER, xform=xf_drum, cap_bot=True, cap_top=True, u_rep=2.0, v_scale=0.04)
        # Curved pipe feeding down into pier cooling intake
        add_curved_pipe(
            bm, uv,
            [(-44.0, y_d, 38.0), (-52.0, y_d, 34.0), (-55.0, y_d * 1.6, 26.0), (-55.0, y_d * 1.9, 12.0)],
            1.7, segs=24, mat_idx=MAT_TRUSS, uv_scale=0.05,
        )
        add_curved_pipe(
            bm, uv,
            [(4.0, y_d, 38.0), (13.0, y_d, 34.0), (16.0, y_d * 1.7, 25.0), (16.0, y_d * 2.0, 12.0)],
            1.7, segs=24, mat_idx=MAT_TRUSS, uv_scale=0.05,
        )

    # -----------------------------------------------------------------------
    # 2. HEAVY CANTILEVERED REFINERY MAIN BUILDING & HEAT-SHIELDED HULL
    # -----------------------------------------------------------------------
    # Heavy underbelly structural platform girder deck (Z = 48 .. 56m)
    deck_poly = add_chamfered_ring_poly(62.0, 38.0, 12.0)
    add_prism_extrude(bm, uv, MAT_TRUSS, deck_poly, 48.0, 56.0,
                      Matrix.Translation((-16.0, 0.0, 0.0)), bevel_w=0.45, uv_scale=0.03)

    # Lower cantilevered armored smelter hall (X = -74..+42, Z = 55..78m)
    add_tapered_box(bm, uv, (112.0, 68.0), (98.0, 58.0), 55.0, 78.0,
                    Matrix.Translation((-15.0, 0.0, 0.0)), mat_idx=MAT_IRON, bevel_w=0.60, uv_scale=0.025)

    # Upper stepped industrial command refinery block (X = -68..+24, Z = 76..95m)
    add_tapered_box(bm, uv, (92.0, 50.0), (78.0, 42.0), 76.0, 95.0,
                    Matrix.Translation((-22.0, -2.0, 0.0)), mat_idx=MAT_IRON, bevel_w=0.55, uv_scale=0.028)

    # Iconic slanted overlapping Copper-Bronze Heat-Shield Deflector Plates flanking the hull
    for sgn in (-1.0, 1.0):
        for xi in range(-58, 32, 18):
            xf_sh = (
                Matrix.Translation((xi, sgn * 34.5, 66.5))
                @ Matrix.Rotation(math.radians(-sgn * 16.0), 4, "X")
            )
            add_beveled_box(bm, uv, (15.5, 2.4, 21.0), xf_sh, mat_idx=MAT_COPPER, bevel_w=0.25, uv_scale=0.04)
            # Glowing molten smelter exhaust vent recess between lower heat shields
            add_beveled_box(bm, uv, (9.5, 1.6, 5.2),
                            Matrix.Translation((xi, sgn * 32.8, 60.5)), mat_idx=MAT_LAVA, bevel_w=0.10, uv_scale=0.08)
            # Louver bars across the glowing smelter vent
            for vz in (-1.4, 0.0, 1.4):
                add_beveled_box(bm, uv, (10.2, 2.2, 0.65),
                                Matrix.Translation((xi, sgn * 33.6, 60.5 + vz)), mat_idx=MAT_TRUSS, bevel_w=0.06)

    # Front cantilevered magma intake bay (+X overhang, X = +28..+52m, Z = 56..80m)
    add_tapered_box(bm, uv, (28.0, 42.0), (34.0, 36.0), 56.0, 78.0,
                    Matrix.Translation((36.0, 0.0, 0.0)), mat_idx=MAT_COPPER, bevel_w=0.50, uv_scale=0.03)
    # Recessed glowing furnace intake mouth facing +X over the lava river
    add_beveled_box(bm, uv, (3.2, 24.0, 10.5), Matrix.Translation((51.2, 0.0, 66.0)), mat_idx=MAT_LAVA, bevel_w=0.15)
    for k in range(-3, 4):
        add_beveled_box(bm, uv, (4.4, 1.2, 12.5), Matrix.Translation((52.0, k * 3.4, 66.0)), mat_idx=MAT_TRUSS, bevel_w=0.10)

    # Exterior cantilevered catwalk galleries around refinery perimeter (Z = 56m & Z = 78m)
    for sgn in (-1.0, 1.0):
        add_beveled_box(bm, uv, (106.0, 5.4, 1.4), Matrix.Translation((-16.0, sgn * 39.5, 56.2)), mat_idx=MAT_TRUSS, bevel_w=0.12)
        add_beveled_box(bm, uv, (86.0, 4.6, 1.2), Matrix.Translation((-22.0, sgn * 28.5, 78.2)), mat_idx=MAT_TRUSS, bevel_w=0.12)
        # Catwalk safety rail & stanchions
        add_beveled_box(bm, uv, (106.0, 0.55, 0.55), Matrix.Translation((-16.0, sgn * 41.8, 59.0)), mat_idx=MAT_COPPER, bevel_w=0.06)
        for sx in range(-66, 38, 13):
            add_beveled_box(bm, uv, (0.7, 0.7, 3.2), Matrix.Translation((sx, sgn * 41.8, 57.6)), mat_idx=MAT_TRUSS, bevel_w=0.06)

    # Twin Heavy Armored Ore-Separation Silos on +Y upper deck (28 segs)
    for sx in (-6.0, 12.0):
        silo_prof = [
            (7.8, 76.0), (8.4, 77.2), (8.4, 84.0), (9.0, 84.8), (9.0, 86.6),
            (8.2, 87.4), (8.2, 98.0), (8.8, 98.8), (8.8, 100.5), (7.6, 102.5), (5.2, 105.0), (2.4, 106.2),
        ]
        add_lathe(bm, uv, silo_prof, segs=28, mat_idx=MAT_COPPER, xform=Matrix.Translation((sx, 16.5, 0.0)), cap_bot=True, cap_top=True)
        # Overhead connecting pressure pipe into main refinery
        add_curved_pipe(
            bm, uv,
            [(sx, 16.5, 103.0), (sx, 8.0, 106.5), (sx - 4.0, 0.0, 102.0), (sx - 4.0, -4.0, 94.0)],
            1.4, segs=24, mat_idx=MAT_IRON, uv_scale=0.05,
        )

    # -----------------------------------------------------------------------
    # 3. ICONIC SWEEPING ARCHED LAVA COLLECTOR ARM CRANE (X = +16 .. +162m)
    # -----------------------------------------------------------------------
    # Rotating armored turret knuckle base mounted on upper +X refinery terrace
    turret_prof = [
        (14.5, 76.0), (15.2, 77.5), (15.2, 84.0), (13.8, 86.0), (13.8, 92.0), (11.5, 95.5), (8.2, 97.5),
    ]
    add_lathe(bm, uv, turret_prof, segs=28, mat_idx=MAT_IRON, xform=Matrix.Translation((20.0, 0.0, 0.0)), cap_bot=True, cap_top=True)
    # Armored rear counterweight housing behind crane shoulder
    add_tapered_box(bm, uv, (20.0, 16.0), (16.0, 12.0), 86.0, 99.0,
                    Matrix.Translation((5.0, 0.0, 0.0)), mat_idx=MAT_COPPER, bevel_w=0.40)

    # Sweeping parabolic arched main Lava Collector Crane Arm (14 spline stations from X=16 to X=162m!)
    arm_pts = []
    n_arm = 14
    for i in range(n_arm + 1):
        t = i / float(n_arm)
        ax = 16.0 + 146.0 * t
        # Dramatic Episode III sweeping high arch cresting near X=78m, Z=124m then curving out over magma to Z=86m!
        az = 88.0 + 36.5 * math.sin(t * math.pi * 0.88) - 10.0 * (t ** 2.1)
        arm_pts.append(Vector((ax, 0.0, az)))

    # Dual parallel upper & lower curved box-truss chord beams + transverse cross-frames & diagonal bracing
    arm_top_l, arm_top_r, arm_bot_l, arm_bot_r = [], [], [], []
    for i, p in enumerate(arm_pts):
        t = i / float(n_arm)
        half_w = 6.6 * (1.0 - 0.58 * t)
        depth_h = 8.4 * (1.0 - 0.56 * t)
        arm_top_l.append(p + Vector((0.0, -half_w, depth_h * 0.5)))
        arm_top_r.append(p + Vector((0.0, half_w, depth_h * 0.5)))
        arm_bot_l.append(p + Vector((0.0, -half_w * 0.82, -depth_h * 0.5)))
        arm_bot_r.append(p + Vector((0.0, half_w * 0.82, -depth_h * 0.5)))

    for i in range(n_arm):
        # 4 main curved spine girders
        add_beam_between(bm, uv, arm_top_l[i], arm_top_l[i + 1], 1.5, 1.6, mat_idx=MAT_IRON, bevel_w=0.14)
        add_beam_between(bm, uv, arm_top_r[i], arm_top_r[i + 1], 1.5, 1.6, mat_idx=MAT_IRON, bevel_w=0.14)
        add_beam_between(bm, uv, arm_bot_l[i], arm_bot_l[i + 1], 1.4, 1.5, mat_idx=MAT_TRUSS, bevel_w=0.12)
        add_beam_between(bm, uv, arm_bot_r[i], arm_bot_r[i + 1], 1.4, 1.5, mat_idx=MAT_TRUSS, bevel_w=0.12)
        # Side diagonal truss web
        add_beam_between(bm, uv, arm_bot_l[i], arm_top_l[i + 1], 0.9, 0.9, mat_idx=MAT_TRUSS, bevel_w=0.08)
        add_beam_between(bm, uv, arm_bot_r[i], arm_top_r[i + 1], 0.9, 0.9, mat_idx=MAT_TRUSS, bevel_w=0.08)
        # Transverse box frames & dorsal curved armored heat-shield cowl panels
        add_beam_between(bm, uv, arm_top_l[i], arm_top_r[i], 1.2, 1.3, mat_idx=MAT_COPPER, bevel_w=0.10)
        add_beam_between(bm, uv, arm_bot_l[i], arm_bot_r[i], 1.1, 1.1, mat_idx=MAT_TRUSS, bevel_w=0.10)
        add_beam_between(bm, uv, arm_bot_l[i], arm_top_l[i], 1.0, 1.0, mat_idx=MAT_TRUSS, bevel_w=0.08)
        add_beam_between(bm, uv, arm_bot_r[i], arm_top_r[i], 1.0, 1.0, mat_idx=MAT_TRUSS, bevel_w=0.08)

        # Iconic dorsal heat-deflector fins & curved copper spine cowling along the sweeping arm!
        mid_top = (arm_top_l[i] + arm_top_r[i] + arm_top_l[i + 1] + arm_top_r[i + 1]) * 0.25
        tang = (arm_pts[i + 1] - arm_pts[i]).normalized()
        q_arm = tang.to_track_quat("X", "Z")
        t_mid = (i + 0.5) / float(n_arm)
        cowl_w = 11.8 * (1.0 - 0.55 * t_mid)
        seg_l = (arm_pts[i + 1] - arm_pts[i]).length * 0.92
        xf_cowl = Matrix.Translation(mid_top + Vector((0.0, 0.0, 0.9))) @ q_arm.to_matrix().to_4x4()
        add_beveled_box(bm, uv, (seg_l, cowl_w, 1.6), xf_cowl, mat_idx=MAT_COPPER, bevel_w=0.16)
        if i % 2 == 1 and i < n_arm - 1:
            # Dorsal radiator deflector fin crest
            xf_fin = Matrix.Translation(mid_top + Vector((0.0, 0.0, 3.8 * (1.0 - 0.35 * t_mid)))) @ q_arm.to_matrix().to_4x4()
            add_beveled_box(bm, uv, (seg_l * 0.65, 1.2, 4.6 * (1.0 - 0.35 * t_mid)), xf_fin, mat_idx=MAT_IRON, bevel_w=0.12)

    # Tip collector sensor & winch housing at end of arm (X = +162m)
    tip_p = arm_pts[-1]
    add_beveled_box(bm, uv, (7.5, 6.2, 5.2), Matrix.Translation(tip_p), mat_idx=MAT_COPPER, bevel_w=0.25)

    # Heavy under-arm curved diagonal support arch anchoring arm back into +X main piers
    add_beam_between(bm, uv, (24.0, -14.0, 56.0), arm_bot_l[4], 3.2, 3.6, mat_idx=MAT_IRON, bevel_w=0.20)
    add_beam_between(bm, uv, (24.0, 14.0, 56.0), arm_bot_r[4], 3.2, 3.6, mat_idx=MAT_IRON, bevel_w=0.20)

    # 3 SUSPENDED ARTICULATED LAVA COLLECTOR BUCKETS / CRUCIBLE SCOOPS WITH GLOWING MAGMA & DEFLECTOR FINS!
    bucket_stations = [
        (7, 26.0, 1.15),   # X ~ 89m, hanging ~26m below arm
        (10, 31.0, 1.05),  # X ~ 120m, hanging ~31m below arm
        (13, 35.0, 0.98),  # X ~ 151m, hanging ~35m below arm
    ]
    for st_idx, drop_h, bscale in bucket_stations:
        top_anchor = (arm_bot_l[st_idx] + arm_bot_r[st_idx]) * 0.5
        bx, by, bz_top = top_anchor.x, top_anchor.y, top_anchor.z
        bz_bkt = bz_top - drop_h

        # Overhead winch trolley carriage
        add_beveled_box(bm, uv, (6.4 * bscale, 7.6 * bscale, 3.2 * bscale),
                        Matrix.Translation((bx, by, bz_top - 1.5)), mat_idx=MAT_COPPER, bevel_w=0.18)
        # Twin heavy articulated suspension cables / hydraulic collector struts
        for sy in (-2.4 * bscale, 2.4 * bscale):
            add_tube_between(bm, uv, (bx, by + sy, bz_top - 2.2), (bx, by + sy * 1.15, bz_bkt + 5.5 * bscale),
                             0.55 * bscale, 0.48 * bscale, segs=24, mat_idx=MAT_TRUSS)
        # Upper curved heat-shield deflector canopy above the glowing lava crucible!
        def_prof = [
            (7.4 * bscale, bz_bkt + 6.4 * bscale),
            (6.4 * bscale, bz_bkt + 8.6 * bscale),
            (3.2 * bscale, bz_bkt + 10.2 * bscale),
            (1.6 * bscale, bz_bkt + 10.6 * bscale),
        ]
        add_lathe(bm, uv, def_prof, segs=24, mat_idx=MAT_COPPER, xform=Matrix.Translation((bx, by, 0.0)), cap_bot=True, cap_top=True)
        # 4 radial heat-deflector fin blades around the collector yoke
        for k in range(4):
            a = math.radians(k * 90.0 + 45.0)
            xf_bf = Matrix.Translation((bx + math.cos(a) * 5.8 * bscale, by + math.sin(a) * 5.8 * bscale, bz_bkt + 4.0 * bscale)) @ Matrix.Rotation(a, 4, "Z")
            add_beveled_box(bm, uv, (4.8 * bscale, 0.75 * bscale, 6.2 * bscale), xf_bf, mat_idx=MAT_IRON, bevel_w=0.10)
        # Heavy armored outer crucible bucket shell (24 segs)
        bkt_prof = [
            (2.8 * bscale, bz_bkt - 5.2 * bscale),
            (4.8 * bscale, bz_bkt - 3.6 * bscale),
            (6.4 * bscale, bz_bkt + 1.8 * bscale),
            (7.0 * bscale, bz_bkt + 2.6 * bscale),
            (6.2 * bscale, bz_bkt + 3.2 * bscale),
        ]
        add_lathe(bm, uv, bkt_prof, segs=24, mat_idx=MAT_IRON, xform=Matrix.Translation((bx, by, 0.0)), cap_bot=True, cap_top=True)
        # Blazing molten orange-gold lava pool brimming inside the collector crucible + glowing side slag vents!
        lava_prof = [
            (5.6 * bscale, bz_bkt + 2.4 * bscale),
            (5.4 * bscale, bz_bkt + 4.0 * bscale),
            (3.4 * bscale, bz_bkt + 4.8 * bscale),
        ]
        add_lathe(bm, uv, lava_prof, segs=24, mat_idx=MAT_LAVA, xform=Matrix.Translation((bx, by, 0.0)), cap_bot=False, cap_top=True)
        # Glowing slag pouring slots around bucket waist
        for k in range(4):
            a = math.radians(k * 90.0)
            xf_sl = Matrix.Translation((bx + math.cos(a) * 5.7 * bscale, by + math.sin(a) * 5.7 * bscale, bz_bkt - 0.5 * bscale)) @ Matrix.Rotation(a, 4, "Z")
            add_beveled_box(bm, uv, (1.2 * bscale, 3.4 * bscale, 2.2 * bscale), xf_sl, mat_idx=MAT_LAVA, bevel_w=0.06)

    # Secondary smaller lateral Lava Collector Jib Arm angled out over -Y/+X (for 3D depth)
    jib_pts = [
        Vector((26.0, -24.0, 82.0)),
        Vector((48.0, -44.0, 96.0)),
        Vector((72.0, -60.0, 92.0)),
        Vector((92.0, -72.0, 80.0)),
    ]
    for i in range(len(jib_pts) - 1):
        add_beam_between(bm, uv, jib_pts[i], jib_pts[i + 1], 3.4 * (1.0 - 0.2 * i), 3.8 * (1.0 - 0.2 * i),
                         mat_idx=MAT_COPPER, bevel_w=0.18)
    # Suspended auxiliary magma bucket at jib tip
    jp = jib_pts[-1]
    add_tube_between(bm, uv, jp, jp - Vector((0.0, 0.0, 19.0)), 0.55, 0.45, segs=24, mat_idx=MAT_TRUSS)
    add_lathe(bm, uv, [(2.4, jp.z - 24.0), (4.6, jp.z - 19.5), (5.0, jp.z - 18.0)], segs=24,
              mat_idx=MAT_IRON, xform=Matrix.Translation((jp.x, jp.y, 0.0)), cap_bot=True, cap_top=True)
    add_lathe(bm, uv, [(4.2, jp.z - 18.2), (3.8, jp.z - 16.8)], segs=24,
              mat_idx=MAT_LAVA, xform=Matrix.Translation((jp.x, jp.y, 0.0)), cap_bot=False, cap_top=True)

    # -----------------------------------------------------------------------
    # 4. ICONIC TALL CONTROL ROOM / CONFERENCE SPIRE & COMMS TOWER (Z = 86..168m)
    # -----------------------------------------------------------------------
    cx, cy = -24.0, -6.0
    # Heavy tapered armored spire neck pedestal (Z = 92 .. 118m)
    add_tapered_box(bm, uv, (30.0, 26.0), (20.0, 18.0), 92.0, 118.0,
                    Matrix.Translation((cx, cy, 0.0)), mat_idx=MAT_IRON, bevel_w=0.45)
    # 4 sweeping vertical structural buttress fins bracing the Control Spire
    for k in range(4):
        a = math.radians(k * 90.0 + 45.0)
        xf_f = Matrix.Translation((cx + math.cos(a) * 14.5, cy + math.sin(a) * 14.5, 104.0)) @ Matrix.Rotation(a, 4, "Z")
        add_tapered_box(bm, uv, (8.0, 2.8), (3.6, 2.0), -12.0, 14.0, xf_f, mat_idx=MAT_COPPER, bevel_w=0.18)

    # Iconic Faceted Cantilevered Control Room / Separatist Conference Deck (Z = 116 .. 134m)
    # Flared octagonal armored lower hull bowl
    oct_lo = add_chamfered_ring_poly(14.5, 12.5, 4.5)
    oct_mid = add_chamfered_ring_poly(22.5, 18.5, 6.8)
    oct_win_bot = add_chamfered_ring_poly(23.2, 19.2, 7.0)
    oct_win_top = add_chamfered_ring_poly(21.4, 17.6, 6.4)
    oct_roof = add_chamfered_ring_poly(18.0, 14.8, 5.4)
    rings_ctrl = [
        [(cx + x, cy + y, 115.0) for (x, y) in oct_lo],
        [(cx + x, cy + y, 121.0) for (x, y) in oct_mid],
        [(cx + x, cy + y, 122.4) for (x, y) in oct_win_bot],
    ]
    add_lofted_solid(bm, uv, rings_ctrl, mat_idx=MAT_IRON, uv_scale=0.04, cap_bot=True, cap_top=True)

    # Recessed Panoramic Angled Armored Viewport Window Band (Z = 122.0 .. 128.4m) glowing warm amber-crimson!
    rings_win = [
        [(cx + x * 0.94, cy + y * 0.94, 122.0) for (x, y) in oct_win_bot],
        [(cx + x * 0.94, cy + y * 0.94, 128.6) for (x, y) in oct_win_top],
    ]
    add_lofted_solid(bm, uv, rings_win, mat_idx=MAT_WIN, uv_scale=0.06, cap_bot=False, cap_top=False)
    # Heavy vertical armored window mullion ribs around the panoramic conference deck
    for i in range(len(oct_win_bot)):
        p0 = Vector((cx + oct_win_bot[i][0] * 0.97, cy + oct_win_bot[i][1] * 0.97, 121.6))
        p1 = Vector((cx + oct_win_top[i][0] * 0.97, cy + oct_win_top[i][1] * 0.97, 129.2))
        add_beam_between(bm, uv, p0, p1, 1.5, 1.6, mat_idx=MAT_TRUSS, bevel_w=0.12)

    # Heavy overhanging armored brow visor & angular ribbed cupola roof (Z = 128.4 .. 139.0m)
    rings_brow = [
        [(cx + x * 1.06, cy + y * 1.06, 128.4) for (x, y) in oct_win_top],
        [(cx + x * 1.04, cy + y * 1.04, 130.8) for (x, y) in oct_win_top],
        [(cx + x * 0.94, cy + y * 0.94, 135.2) for (x, y) in oct_roof],
        [(cx + x * 0.56, cy + y * 0.56, 138.8) for (x, y) in oct_roof],
    ]
    add_lofted_solid(bm, uv, rings_brow, mat_idx=MAT_IRON, uv_scale=0.04, cap_bot=True, cap_top=True)
    # 8 heavy radial armored cupola roof ribs + exterior conference deck perimeter walkway collar
    for i in range(8):
        p_out = Vector((cx + oct_win_top[i][0] * 1.06, cy + oct_win_top[i][1] * 1.06, 130.6))
        p_in = Vector((cx + oct_roof[i][0] * 0.58, cy + oct_roof[i][1] * 0.58, 139.2))
        add_beam_between(bm, uv, p_out, p_in, 1.8, 2.2, mat_idx=MAT_COPPER, bevel_w=0.14)
        # Stepped armor parapet block along lower control room catwalk ring
        pw0 = Vector((cx + oct_mid[i][0] * 1.05, cy + oct_mid[i][1] * 1.05, 121.2))
        pw1 = Vector((cx + oct_mid[(i + 1) % 8][0] * 1.05, cy + oct_mid[(i + 1) % 8][1] * 1.05, 121.2))
        add_beam_between(bm, uv, pw0, pw1, 1.4, 1.6, mat_idx=MAT_TRUSS, bevel_w=0.10)
    # Twin slanted industrial comms sensor wing fins flanking the spire neck
    for sgn in (-1.0, 1.0):
        xf_sw = Matrix.Translation((cx, cy + sgn * 16.5, 108.0)) @ Matrix.Rotation(math.radians(sgn * 18.0), 4, "X")
        add_beveled_box(bm, uv, (8.5, 2.4, 18.0), xf_sw, mat_idx=MAT_COPPER, bevel_w=0.18)

    # Tall Communications Antenna Mast Spire & Relay Dishes (Z = 138 .. 168.0m)
    spire_prof = [
        (5.2, 138.0), (4.6, 141.0), (3.4, 142.5), (3.0, 148.0), (2.2, 149.5),
        (1.6, 158.0), (0.95, 164.0), (0.42, 168.0),
    ]
    add_lathe(bm, uv, spire_prof, segs=24, mat_idx=MAT_TRUSS, xform=Matrix.Translation((cx, cy, 0.0)), cap_bot=True, cap_top=True)
    # 3 horizontal sensor crossbar arrays & beacon rings on comms spire
    for z_cb, span_cb in ((146.0, 14.0), (153.5, 10.5), (160.5, 7.0)):
        add_beveled_box(bm, uv, (span_cb, 1.1, 1.1), Matrix.Translation((cx, cy, z_cb)), mat_idx=MAT_COPPER, bevel_w=0.10)
        add_beveled_box(bm, uv, (1.1, span_cb * 0.85, 1.1), Matrix.Translation((cx, cy, z_cb)), mat_idx=MAT_COPPER, bevel_w=0.10)
    # Amber comms tip beacon collar
    add_lathe(bm, uv, [(1.1, 165.2), (1.1, 166.6)], segs=24, mat_idx=MAT_WIN, xform=Matrix.Translation((cx, cy, 0.0)))
    # Flanking parabolic communications dish (24 segs) angled toward +X/-Y
    xf_dish = Matrix.Translation((cx + 10.5, cy - 8.5, 142.0)) @ Matrix.Rotation(math.radians(52.0), 4, "Y")
    add_lathe(bm, uv, [(0.8, 0.0), (3.4, 0.9), (5.2, 2.4), (4.8, 2.6), (2.8, 1.2)], segs=24, mat_idx=MAT_IRON, xform=xf_dish)

    # Overhead Industrial Refinery Pipe Manifolds linking Furnace Stacks, Main Roof & Crane Shoulder!
    add_curved_pipe(
        bm, uv,
        [(-56.0, -14.0, 104.0), (-48.0, -22.0, 102.0), (-26.0, -24.0, 98.0), (4.0, -16.0, 95.0), (18.0, -8.0, 90.0)],
        1.55, segs=24, mat_idx=MAT_COPPER, uv_scale=0.05,
    )
    add_curved_pipe(
        bm, uv,
        [(-58.0, 6.0, 106.0), (-44.0, 20.0, 103.0), (-18.0, 24.0, 99.0), (8.0, 18.0, 96.0), (18.0, 9.0, 90.0)],
        1.45, segs=24, mat_idx=MAT_IRON, uv_scale=0.05,
    )
    # Upper Refinery Facade Glowing Amber Observation & Furnace Slit Strips (both flanks!)
    for sgn in (-1.0, 1.0):
        for xi in (-44.0, -20.0, 4.0):
            add_beveled_box(bm, uv, (14.5, 1.4, 3.2),
                            Matrix.Translation((xi, -2.0 + sgn * 23.2, 85.5)), mat_idx=MAT_WIN, bevel_w=0.08)
            add_beveled_box(bm, uv, (16.5, 3.2, 1.6),
                            Matrix.Translation((xi, -2.0 + sgn * 24.0, 88.2)), mat_idx=MAT_COPPER, bevel_w=0.10)

    # -----------------------------------------------------------------------
    # 5. INDUSTRIAL FURNACE STACKS & GLOWING SMELTER CHIMNEYS (X = -66..-46m)
    # -----------------------------------------------------------------------
    stacks = [
        (-60.0, -14.0, 4.6, 138.0),
        (-62.0, 6.0, 5.2, 144.0),
        (-48.0, 18.0, 4.0, 128.0),
    ]
    for fx, fy, fr, fh in stacks:
        st_prof = [
            (fr * 1.38, 76.0), (fr * 1.22, 82.0), (fr * 1.05, fh - 16.0),
            (fr * 1.24, fh - 14.5), (fr * 1.24, fh - 11.0), (fr * 1.02, fh - 9.5),
            (fr * 0.96, fh - 2.0), (fr * 1.12, fh), (fr * 0.78, fh), (fr * 0.75, fh - 4.0),
        ]
        add_lathe(bm, uv, st_prof, segs=24, mat_idx=MAT_IRON, xform=Matrix.Translation((fx, fy, 0.0)), cap_bot=True, cap_top=True)
        # Glowing molten smelter exhaust collar & crown glow
        add_lathe(bm, uv, [(fr * 1.06, fh - 9.2), (fr * 1.06, fh - 3.6)], segs=24, mat_idx=MAT_LAVA,
                  xform=Matrix.Translation((fx, fy, 0.0)), cap_bot=False, cap_top=False)
        # 6 vertical heat-radiator cooling fins wrapping the glowing exhaust collar
        for k in range(6):
            a = math.radians(k * 60.0)
            xf_cf = Matrix.Translation((fx + math.cos(a) * fr * 1.18, fy + math.sin(a) * fr * 1.18, fh - 6.4)) @ Matrix.Rotation(a, 4, "Z")
            add_beveled_box(bm, uv, (1.6, 0.85, 8.2), xf_cf, mat_idx=MAT_TRUSS, bevel_w=0.08)

    # -----------------------------------------------------------------------
    # 6. EXTENDED OCTAGONAL LANDING PLATFORM PAD (X = -158..-82m, Y = +8m)
    # -----------------------------------------------------------------------
    lx, ly, lz = -124.0, 8.0, 58.0
    # Heavy grounded volcanic-steel pad support pylon at Z = 0.0 .. 52m
    add_tapered_box(bm, uv, (28.0, 26.0), (18.0, 18.0), 0.0, 52.0,
                    Matrix.Translation((lx, ly, 0.0)), mat_idx=MAT_TRUSS, bevel_w=0.45)
    add_tapered_box(bm, uv, (32.0, 30.0), (26.0, 24.0), 0.0, 10.0,
                    Matrix.Translation((lx, ly, 0.0)), mat_idx=MAT_IRON, bevel_w=0.40)

    # Triangulated radial under-deck support trusses radiating from central pylon to octagonal rim
    for k in range(8):
        a = math.radians(k * 45.0 + 22.5)
        p_hub = Vector((lx + math.cos(a) * 8.5, ly + math.sin(a) * 8.5, 36.0))
        p_rim = Vector((lx + math.cos(a) * 32.0, ly + math.sin(a) * 32.0, lz - 3.0))
        add_beam_between(bm, uv, p_hub, p_rim, 2.2, 2.8, mat_idx=MAT_TRUSS, bevel_w=0.14)

    # Iconic Episode III Octagonal Landing Deck (outer radius ~35m, X spans to -158m!)
    pad_lo = add_chamfered_ring_poly(31.0, 31.0, 11.5)
    pad_hi = add_chamfered_ring_poly(35.0, 35.0, 13.0)
    pad_top = add_chamfered_ring_poly(33.2, 33.2, 12.2)
    rings_pad = [
        [(lx + x, ly + y, lz - 4.8) for (x, y) in pad_lo],
        [(lx + x, ly + y, lz - 1.2) for (x, y) in pad_hi],
        [(lx + x, ly + y, lz + 1.0) for (x, y) in pad_hi],
        [(lx + x, ly + y, lz + 1.8) for (x, y) in pad_top],
    ]
    add_lofted_solid(bm, uv, rings_pad, mat_idx=MAT_IRON, uv_scale=0.03, cap_bot=True, cap_top=True)

    # Stepped inner circular recessed landing target ring (24 segs) & illuminated amber guide ring
    add_lathe(bm, uv, [(19.5, lz + 1.6), (21.2, lz + 2.4), (18.2, lz + 2.4), (17.5, lz + 1.7)],
              segs=24, mat_idx=MAT_COPPER, xform=Matrix.Translation((lx, ly, 0.0)), cap_bot=False, cap_top=False)
    add_lathe(bm, uv, [(14.2, lz + 1.8), (15.4, lz + 2.2), (13.4, lz + 2.2), (12.8, lz + 1.8)],
              segs=24, mat_idx=MAT_WIN, xform=Matrix.Translation((lx, ly, 0.0)), cap_bot=False, cap_top=False)

    # Glowing Amber Perimeter Landing Beacon Strips around all 8 octagon edges!
    for i in range(8):
        p0 = Vector((lx + pad_top[i][0] * 0.94, ly + pad_top[i][1] * 0.94, lz + 2.3))
        p1 = Vector((lx + pad_top[(i + 1) % 8][0] * 0.94, ly + pad_top[(i + 1) % 8][1] * 0.94, lz + 2.3))
        mid = (p0 + p1) * 0.5
        dvec = p1 - p0
        q_e = dvec.normalized().to_track_quat("X", "Z")
        xf_e = Matrix.Translation(mid) @ q_e.to_matrix().to_4x4()
        add_beveled_box(bm, uv, (dvec.length * 0.68, 2.1, 1.05), xf_e, mat_idx=MAT_WIN, bevel_w=0.08)
        # Corner blast deflector bumper bollard
        add_beveled_box(bm, uv, (3.4, 2.6, 2.8), Matrix.Translation(p0 + Vector((0.0, 0.0, 0.6))) @ q_e.to_matrix().to_4x4(),
                        mat_idx=MAT_COPPER, bevel_w=0.14)

    # Enclosed Armored Boarding Bridge / Catwalk linking Octagonal Pad to Main Refinery
    add_beveled_box(bm, uv, (34.0, 11.0, 7.6), Matrix.Translation((-82.0, 6.0, lz + 3.2)), mat_idx=MAT_IRON, bevel_w=0.30)
    # Glowing amber bridge corridor viewport strips on both sides
    for sgn in (-1.0, 1.0):
        add_beveled_box(bm, uv, (26.0, 0.8, 2.4), Matrix.Translation((-82.0, 6.0 + sgn * 5.3, lz + 3.8)), mat_idx=MAT_WIN, bevel_w=0.06)
    # Under-bridge structural truss beams
    add_beam_between(bm, uv, (-98.0, 2.0, lz - 2.0), (-64.0, 2.0, 48.0), 2.2, 2.6, mat_idx=MAT_TRUSS, bevel_w=0.14)
    add_beam_between(bm, uv, (-98.0, 10.0, lz - 2.0), (-64.0, 10.0, 48.0), 2.2, 2.6, mat_idx=MAT_TRUSS, bevel_w=0.14)
    # Flanking Docking Control Booth & Fuel Umbilical Mast on pad edge
    add_tapered_box(bm, uv, (9.5, 8.5), (7.5, 7.0), lz + 1.5, lz + 11.5,
                    Matrix.Translation((lx + 18.0, ly - 22.0, 0.0)), mat_idx=MAT_COPPER, bevel_w=0.22)
    add_beveled_box(bm, uv, (6.2, 1.2, 2.6), Matrix.Translation((lx + 18.0, ly - 18.2, lz + 8.6)), mat_idx=MAT_WIN, bevel_w=0.06)
    add_lathe(bm, uv, [(1.2, lz + 1.5), (0.85, lz + 24.0), (0.45, lz + 27.0)], segs=24,
              mat_idx=MAT_TRUSS, xform=Matrix.Translation((lx - 22.0, ly + 18.0, 0.0)))

    ground_bmesh_to_z0(bm)
    obj = finalize_mesh_obj("Mustafar_Mining_Complex", bm, mats, split_angle_deg=36.0)
    out_glb = os.path.join(repo_root, "assets", "env", "mustafar_mining_complex.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 5. ASSET 2: ROGUE ONE / OBI-WAN FORTRESS VADER (~260m tall)
# ===========================================================================

def generate_vader_castle_textures(tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}

    # 1. Brooding Glossy-Weathered Dark Obsidian & Sith Architectural Armor (2048)
    S = 2048
    seam, bevel, pvar, pheight, rivet = _build_panel_grid(
        S, seed=5101, row_range=(110, 220), col_range=(95, 195), hatch_prob=0.14
    )
    fbm1 = _fbm_tileable(S, 8, 5, seed=5113)
    fbm2 = _fbm_tileable(S, 48, 3, seed=5129)
    streaks = _make_vertical_streaks(S, freq_x=28, seed=5147)

    # Sharp vertical obsidian architectural grooves
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    v_flute = ((xx.astype(np.int64) % 128) < 4).astype(np.float32) * 0.72
    all_seam = np.clip(seam * 0.72 + v_flute * 0.65, 0.0, 1.0)

    c_obs = np.array([0.088, 0.092, 0.106], dtype=np.float32)
    c_obs_hi = np.array([0.168, 0.174, 0.194], dtype=np.float32)
    mix_o = np.clip(0.5 + pvar * 2.8 + (fbm1 - 0.5) * 0.45, 0.0, 1.0)
    alb = c_obs[None, None, :] * (1.0 - mix_o[..., None]) + c_obs_hi * mix_o[..., None]
    alb *= (1.0 - all_seam[..., None] * 0.48)
    alb += bevel[..., None] * np.array([0.072, 0.076, 0.088], dtype=np.float32)
    soot_o = np.clip((streaks * 0.6 + fbm1 * 0.4 - 0.52) * 1.5, 0.0, 0.45)
    alb *= (1.0 - soot_o[..., None] * 0.30)

    nrm = _height_to_normal(
        pheight * 0.32 - all_seam * 0.80 + bevel * 0.30 + (fbm2 - 0.5) * 0.16,
        strength=3.6,
    )
    # Glossy dark obsidian specular highlights (low roughness 0.20..0.48 on polished beveled faces!)
    orm = np.stack(
        [
            np.clip(1.0 - all_seam * 0.48 - soot_o * 0.18, 0.32, 1.0),
            np.clip(0.22 + soot_o * 0.26 + all_seam * 0.24 + (fbm1 - 0.5) * 0.14 - bevel * 0.10, 0.15, 0.76),
            np.clip(0.62 - soot_o * 0.20 - all_seam * 0.16 + bevel * 0.14, 0.26, 0.84),
        ],
        axis=-1,
    )
    paths["obs_alb"] = os.path.join(tex_dir, "vc_obsidian_alb.jpg")
    paths["obs_nrm"] = os.path.join(tex_dir, "vc_obsidian_nrm.jpg")
    paths["obs_orm"] = os.path.join(tex_dir, "vc_obsidian_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 8, 160).astype(np.uint8), paths["obs_alb"], 90)
    _save_jpg(nrm, paths["obs_nrm"], 90)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), paths["obs_orm"], 88)

    # 2. Jagged Volcanic Basalt Foundation Podium Rock Strata (1024)
    SB = 1024
    fb_b1 = _fbm_tileable(SB, 6, 5, seed=5201)
    rg_b = _ridged_tileable(SB, 8, 4, seed=5219)
    fb_b2 = _fbm_tileable(SB, 40, 3, seed=5231)
    byy, _ = np.mgrid[0:SB, 0:SB].astype(np.float32) / float(SB)
    strata = np.sin(byy * math.pi * 22.0 + fb_b1 * 3.8) * 0.5 + 0.5
    h_bas = rg_b * 0.55 + strata * 0.25 + fb_b2 * 0.20

    c_bas_dk = np.array([0.065, 0.060, 0.062], dtype=np.float32)
    c_bas_lt = np.array([0.155, 0.135, 0.125], dtype=np.float32)
    balb = c_bas_dk[None, None, :] * (1.0 - h_bas[..., None]) + c_bas_lt * h_bas[..., None]
    # Subtle ember ash dust in deep basalt cracks
    crack = np.clip((0.30 - rg_b) * 3.0, 0.0, 0.5)
    balb += crack[..., None] * np.array([0.08, 0.03, 0.015], dtype=np.float32)

    bnrm = _height_to_normal(h_bas, strength=5.2)
    borm = np.stack(
        [
            np.clip(0.45 + h_bas * 0.55, 0.30, 1.0),
            np.clip(0.82 + (0.5 - rg_b) * 0.16, 0.68, 0.96),
            np.full((SB, SB), 0.12, dtype=np.float32),
        ],
        axis=-1,
    )
    paths["basalt_alb"] = os.path.join(tex_dir, "vc_basalt_alb.jpg")
    paths["basalt_nrm"] = os.path.join(tex_dir, "vc_basalt_nrm.jpg")
    paths["basalt_orm"] = os.path.join(tex_dir, "vc_basalt_orm.jpg")
    _save_jpg(np.clip(balb * 255.0, 8, 170).astype(np.uint8), paths["basalt_alb"], 90)
    _save_jpg(bnrm, paths["basalt_nrm"], 90)
    _save_jpg(np.clip(borm * 255.0, 0, 255).astype(np.uint8), paths["basalt_orm"], 88)

    # 3. Recessed Glowing Sith Crimson-Red Energy Slit Windows (512)
    SE = 512
    ey, ex = np.mgrid[0:SE, 0:SE].astype(np.float32) / float(SE)
    sn = _fbm_tileable(SE, 10, 3, seed=5301)
    core = np.clip(1.0 - np.abs(ex - 0.5) * 2.1, 0.15, 1.0) * (0.72 + 0.28 * sn)
    bar_y = (np.abs(((ey * 10.0) % 1.0) - 0.5) < 0.42).astype(np.float32)
    g = np.clip(core * (0.35 + 0.65 * bar_y), 0.12, 1.0)
    c_emi = np.stack(
        [
            np.clip(g * 1.00, 0.0, 1.0),
            np.clip(np.power(g, 2.2) * 0.22, 0.0, 1.0),
            np.clip(np.power(g, 3.0) * 0.10, 0.0, 1.0),
        ],
        axis=-1,
    )
    c_alb = np.array([0.05, 0.02, 0.02], dtype=np.float32)[None, None, :] * (1.0 - g[..., None]) + c_emi * 0.85
    paths["crimson_alb"] = os.path.join(tex_dir, "vc_crimson_alb.jpg")
    paths["crimson_emi"] = os.path.join(tex_dir, "vc_crimson_emi.jpg")
    _save_jpg(np.clip(c_alb * 255.0, 0, 255).astype(np.uint8), paths["crimson_alb"], 90)
    _save_jpg(np.clip(c_emi * 255.0, 0, 255).astype(np.uint8), paths["crimson_emi"], 90)

    # 4. Molten Crimson-Orange Lava Canal Torrent (512)
    ln1 = _fbm_tileable(SE, 6, 5, seed=5401)
    ln2 = _ridged_tileable(SE, 8, 4, seed=5417)
    flow = np.sin(ex * math.pi * 6.0 + ln1 * 4.2) * 0.5 + 0.5
    hot = np.clip(0.32 + 0.45 * ln2 + 0.28 * flow, 0.12, 1.0)
    l_emi = np.stack(
        [
            np.clip(hot * 1.25, 0.0, 1.0),
            np.clip(np.power(hot, 1.8) * 0.72, 0.0, 1.0),
            np.clip(np.power(hot, 3.2) * 0.22, 0.0, 1.0),
        ],
        axis=-1,
    )
    l_alb = l_emi * 0.85
    paths["lava_alb"] = os.path.join(tex_dir, "vc_lava_alb.jpg")
    paths["lava_emi"] = os.path.join(tex_dir, "vc_lava_emi.jpg")
    _save_jpg(np.clip(l_alb * 255.0, 0, 255).astype(np.uint8), paths["lava_alb"], 90)
    _save_jpg(np.clip(l_emi * 255.0, 0, 255).astype(np.uint8), paths["lava_emi"], 90)

    return paths


def build_mustafar_vader_castle(repo_root, tmp_dir):
    """
    Rogue One / Obi-Wan Kenobi Fortress Vader (~260m tall, grounded at Z=0.0):
      - Jagged stepped volcanic basalt lava-duct podium with open central molten lava canal arch
      - Brooding faceted black-obsidian fortress keep with sweeping triangular Sith buttresses
      - Recessed crimson-red energy slit windows & Vader sanctum gallery
      - Iconic twin towering razor-edged curved obsidian tuning-fork horns sweeping to Z=260.0m!
    """
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_vader_castle")
    tp = generate_vader_castle_textures(tex_dir)

    MAT_OBS = 0
    MAT_BASALT = 1
    MAT_CRIMSON = 2
    MAT_LAVA = 3

    mats = [
        make_pbr_mat("Mat_Vader_Obsidian", tp["obs_alb"], tp["obs_nrm"], tp["obs_orm"], nrm_strength=1.22),
        make_pbr_mat("Mat_Vader_Basalt", tp["basalt_alb"], tp["basalt_nrm"], tp["basalt_orm"], nrm_strength=1.35),
        make_pbr_mat("Mat_Vader_CrimsonSlit", tp["crimson_alb"], emi_path=tp["crimson_emi"], metallic=0.25, roughness=0.22, emi_str=4.2),
        make_pbr_mat("Mat_Vader_LavaCanal", tp["lava_alb"], emi_path=tp["lava_emi"], metallic=0.08, roughness=0.40, emi_str=4.6),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # -----------------------------------------------------------------------
    # 1. JAGGED STEPPED BASALT LAVA-DUCT PODIUM & OPEN CENTRAL MOLTEN ARCH
    # -----------------------------------------------------------------------
    # Left & Right monumental volcanic basalt foundation massifs flanking a tall wide lava canal (X = -17..+17 open!)
    for sgn in (-1.0, 1.0):
        # Lower jagged basalt cliff skirt grounded at Z = 0.0 .. 28m
        add_tapered_box(bm, uv, (60.0, 114.0), (48.0, 90.0), 0.0, 28.0,
                        Matrix.Translation((sgn * 45.0, 0.0, 0.0)), mat_idx=MAT_BASALT, bevel_w=0.95, segs=2, uv_scale=0.024)
        # Stepped basalt terrace tier 2 (Z = 25 .. 52m), leaning inward toward central arch
        add_tapered_box(bm, uv, (46.0, 86.0), (36.0, 68.0), 25.0, 52.0,
                        Matrix.Translation((sgn * 37.0, 0.0, 0.0)), mat_idx=MAT_BASALT, bevel_w=0.80, segs=2,
                        uv_scale=0.025, top_offset_xy=(-sgn * 4.5, 0.0))

        # Sculpted faceted jagged basalt cliff outcrops & stratified volcanic crag spires around base!
        crag_defs = [
            (66.0, -40.0, 26.0, 24.0, 36.0, 24.0),
            (72.0, -14.0, 28.0, 26.0, 44.0, 8.0),
            (72.0, 14.0, 28.0, 26.0, 42.0, -8.0),
            (64.0, 40.0, 25.0, 24.0, 34.0, -24.0),
            (42.0, -58.0, 28.0, 22.0, 30.0, 46.0),
            (40.0, 58.0, 28.0, 22.0, 28.0, -46.0),
            (25.0, -64.0, 18.0, 18.0, 22.0, 18.0),
            (25.0, 64.0, 18.0, 18.0, 20.0, -18.0),
        ]
        for rx, ry, rw, rd, rh, ang in crag_defs:
            xf_c = Matrix.Translation((sgn * rx, ry, 0.0)) @ Matrix.Rotation(math.radians(sgn * ang), 4, "Z")
            # Two-tier jagged basalt rock pinnacle with sculpted stepped facets
            add_tapered_box(bm, uv, (rw, rd), (rw * 0.62, rd * 0.64), 0.0, rh * 0.62, xf_c,
                            mat_idx=MAT_BASALT, bevel_w=0.70, segs=2, uv_scale=0.028)
            add_tapered_box(bm, uv, (rw * 0.60, rd * 0.62), (rw * 0.20, rd * 0.24), rh * 0.58, rh,
                            xf_c @ Matrix.Translation((-sgn * 2.0, 0.0, 0.0)), mat_idx=MAT_BASALT, bevel_w=0.45, segs=1, uv_scale=0.03)

        # Heavy beveled black-obsidian lava-canal sluice retaining embankments lining the central arch
        add_tapered_box(bm, uv, (12.0, 108.0), (14.5, 86.0), 0.0, 42.0,
                        Matrix.Translation((sgn * 20.5, 0.0, 0.0)), mat_idx=MAT_OBS, bevel_w=0.55, segs=2,
                        uv_scale=0.028, top_offset_xy=(-sgn * 3.8, 0.0))
        # Stepped obsidian rib pylons framing the arch portals at front (-Y) and rear (+Y)
        for y_sgn in (-1.0, 1.0):
            add_tapered_box(bm, uv, (9.5, 11.0), (6.0, 7.5), 0.0, 56.0,
                            Matrix.Translation((sgn * 21.5, y_sgn * 44.0, 0.0)), mat_idx=MAT_OBS, bevel_w=0.42, segs=2,
                            top_offset_xy=(-sgn * 4.5, -y_sgn * 5.0))
            # Dramatic cascading bright molten lava waterfall spillway pouring down the front & rear basalt flanks!
            xf_sp = Matrix.Translation((sgn * 37.5, y_sgn * 46.5, 17.0)) @ Matrix.Rotation(math.radians(-y_sgn * 22.0), 4, "X")
            add_beveled_box(bm, uv, (7.4, 2.8, 38.0), xf_sp, mat_idx=MAT_LAVA, bevel_w=0.18, uv_scale=0.035)
            # Lava pool basin glowing at the foot of each spillway!
            add_beveled_box(bm, uv, (14.0, 16.0, 2.6), Matrix.Translation((sgn * 37.5, y_sgn * 56.0, 1.3)), mat_idx=MAT_LAVA, bevel_w=0.20)
            for sx_fl in (-4.8, 4.8):
                add_beveled_box(bm, uv, (2.6, 4.8, 39.5),
                                Matrix.Translation((sgn * 37.5 + sx_fl, y_sgn * 46.0, 17.5)) @ Matrix.Rotation(math.radians(-y_sgn * 22.0), 4, "X"),
                                mat_idx=MAT_OBS, bevel_w=0.22, segs=2)

    # Central Wide Blazing Molten Crimson Lava Canal flowing cleanly through the foundation arch (Z = 0.0 .. 4.0m)
    add_beveled_box(bm, uv, (34.0, 138.0, 4.0), Matrix.Translation((0.0, 0.0, 2.0)), mat_idx=MAT_LAVA, bevel_w=0.30, uv_scale=0.022)
    # Tall dramatic pointed Gothic-Sith obsidian arch vault spanning above the lava canal (clear opening Z = 0..50m!)
    arch_poly = [
        (-30.0, 36.0), (-16.5, 36.0), (-10.0, 48.0), (0.0, 52.5), (10.0, 48.0), (16.5, 36.0), (30.0, 36.0),
        (28.0, 62.0), (-28.0, 62.0),
    ]
    xf_arch = Matrix.Rotation(math.radians(90.0), 4, "X")
    add_prism_extrude(bm, uv, MAT_OBS, arch_poly, -37.0, 37.0, xf_arch, bevel_w=0.65, segs=2, uv_scale=0.026)
    # Glowing crimson energy arch conduit framing the towering pointed lava duct entrance
    for y_face in (-37.4, 37.4):
        for sgn in (-1.0, 1.0):
            add_beam_between(bm, uv, (sgn * 15.8, y_face, 36.5), (sgn * 9.4, y_face, 47.6), 1.8, 2.2, mat_idx=MAT_CRIMSON, bevel_w=0.10)
            add_beam_between(bm, uv, (sgn * 9.4, y_face, 47.6), (0.0, y_face, 52.2), 1.8, 2.2, mat_idx=MAT_CRIMSON, bevel_w=0.10)

    # -----------------------------------------------------------------------
    # 2. MONOLITHIC FACETED OBSIDIAN FORTRESS KEEP & STEPPED SITH SHOULDERS (Z=48..126m)
    # -----------------------------------------------------------------------
    def make_sith_oct(rx, ry, ch):
        return [
            (-rx + ch, -ry), (rx - ch, -ry), (rx, -ry + ch), (rx, ry - ch),
            (rx - ch, ry), (-rx + ch, ry), (-rx, ry - ch), (-rx, -ry + ch),
        ]

    # Broad menacing stepped Gothic-Sith obsidian shoulder tiers (exact Rogue One silhouette!)
    keep_rings = [
        (48.0, 50.0, 35.0, 11.5),
        (72.0, 44.5, 30.0, 10.5),
        (76.0, 41.0, 27.5, 9.8),
        (98.0, 36.5, 23.5, 8.8),
        (102.0, 33.0, 21.0, 8.0),
        (120.0, 29.0, 18.5, 7.0),
    ]
    ring_pts = [[(x, y, z) for (x, y) in make_sith_oct(rx, ry, ch)] for (z, rx, ry, ch) in keep_rings]
    add_lofted_solid(bm, uv, ring_pts, mat_idx=MAT_OBS, uv_scale=0.025, cap_bot=True, cap_top=True)

    # Crisp horizontal beveled obsidian cornice stringcourses wrapping the 3 ziggurat tiers!
    for z_sc, rx_sc, ry_sc, ch_sc in ((73.5, 45.8, 31.2, 10.8), (99.5, 37.8, 24.8, 9.0), (118.0, 30.4, 19.8, 7.2)):
        sc_p = make_sith_oct(rx_sc, ry_sc, ch_sc)
        add_prism_extrude(bm, uv, MAT_OBS, sc_p, z_sc - 1.6, z_sc + 1.8, bevel_w=0.45, segs=2, uv_scale=0.03)

    # Monumental Multi-Layered Razor-Beveled Sweeping Sith Obsidian Fin Buttresses (Rogue One tiered shoulders!)
    for sgn in (-1.0, 1.0):
        # Primary broad shoulder wing blade (Z = 18 .. 138m)
        wing_poly = [
            (sgn * 22.0, 18.0), (sgn * 66.0, 18.0), (sgn * 60.0, 52.0),
            (sgn * 50.0, 86.0), (sgn * 40.0, 118.0), (sgn * 32.0, 138.0), (sgn * 22.0, 132.0),
        ]
        if sgn < 0:
            wing_poly = list(reversed(wing_poly))
        add_prism_extrude(bm, uv, MAT_OBS, wing_poly, -8.5, 8.5, xf_arch, bevel_w=0.75, segs=2, uv_scale=0.026)

        # Stepped secondary outer armored razor blade rib
        sub_poly = [
            (sgn * 38.0, 14.0), (sgn * 74.0, 14.0), (sgn * 65.0, 46.0), (sgn * 52.0, 84.0), (sgn * 38.0, 78.0),
        ]
        if sgn < 0:
            sub_poly = list(reversed(sub_poly))
        add_prism_extrude(bm, uv, MAT_OBS, sub_poly, -4.4, 4.4, xf_arch, bevel_w=0.42, segs=2, uv_scale=0.028)

        # Twin flanking diagonal armored chevron buttresses on front & rear quarters
        for y_sgn in (-1.0, 1.0):
            ang = math.atan2(y_sgn * 0.72, sgn * 1.0)
            xf_cb = Matrix.Translation((sgn * 33.0, y_sgn * 23.0, 0.0)) @ Matrix.Rotation(ang, 4, "Z")
            add_tapered_box(bm, uv, (26.0, 9.2), (11.0, 4.8), 24.0, 114.0, xf_cb,
                            mat_idx=MAT_OBS, bevel_w=0.52, segs=2, uv_scale=0.028, top_offset_xy=(-6.5, 0.0))
            # Secondary vertical fluted pilaster rib on outer keep flank
            add_tapered_box(bm, uv, (6.5, 8.0), (4.2, 5.2), 48.0, 116.0,
                            Matrix.Translation((sgn * 25.5, y_sgn * 29.0, 0.0)), mat_idx=MAT_OBS, bevel_w=0.35, segs=2,
                            top_offset_xy=(-sgn * 4.5, -y_sgn * 9.5))

    # Recessed Front & Rear Vader Sanctum Observation Galleries with Glowing Crimson Slit Windows!
    for y_sgn in (-1.0, 1.0):
        # Twin massive faceted vertical spire ribs flanking the central sanctum bay
        for x_off in (-13.5, 13.5):
            add_tapered_box(bm, uv, (6.2, 10.0), (4.4, 6.2), 50.0, 124.0,
                            Matrix.Translation((x_off, y_sgn * 27.5, 0.0)), mat_idx=MAT_OBS, bevel_w=0.38, segs=2,
                            top_offset_xy=(0.0, -y_sgn * 9.5))
        # Overhanging brutalist obsidian lintel brows + mullioned horizontal crimson viewport slits
        for z_slit, w_slit, y_pos in ((68.0, 24.0, 28.8), (86.0, 20.5, 25.0), (103.0, 17.0, 21.4)):
            add_beveled_box(bm, uv, (w_slit, 2.4, 3.0), Matrix.Translation((0.0, y_sgn * y_pos, z_slit)),
                            mat_idx=MAT_CRIMSON, bevel_w=0.08)
            add_beveled_box(bm, uv, (w_slit + 5.5, 6.2, 2.8), Matrix.Translation((0.0, y_sgn * (y_pos + 1.6), z_slit + 2.8)),
                            mat_idx=MAT_OBS, bevel_w=0.26, segs=2)
            for mx in (-w_slit * 0.28, 0.0, w_slit * 0.28):
                add_beveled_box(bm, uv, (1.4, 3.4, 3.6), Matrix.Translation((mx, y_sgn * (y_pos + 0.6), z_slit)),
                                mat_idx=MAT_OBS, bevel_w=0.10)
        # Tall narrow vertical crimson Force-conduit energy slit running up centerline of keep
        add_beveled_box(bm, uv, (2.4, 2.4, 48.0),
                        Matrix.Translation((0.0, y_sgn * 24.2, 88.0)) @ Matrix.Rotation(math.radians(y_sgn * 11.0), 4, "X"),
                        mat_idx=MAT_CRIMSON, bevel_w=0.08)

    # Rear cantilevered Imperial Shuttle Landing Apron projecting from +Y terrace (Z = 50m)
    apron_poly = add_chamfered_ring_poly(21.0, 16.5, 6.0)
    add_prism_extrude(bm, uv, MAT_OBS, apron_poly, 47.0, 52.0,
                      Matrix.Translation((0.0, 47.0, 0.0)), bevel_w=0.40, segs=2, uv_scale=0.03)
    add_beveled_box(bm, uv, (20.0, 1.2, 0.9), Matrix.Translation((0.0, 62.0, 52.3)), mat_idx=MAT_CRIMSON, bevel_w=0.06)
    add_beam_between(bm, uv, (-11.0, 34.0, 22.0), (-13.0, 54.0, 48.0), 3.6, 4.4, mat_idx=MAT_OBS, bevel_w=0.24)
    add_beam_between(bm, uv, (11.0, 34.0, 22.0), (13.0, 54.0, 48.0), 3.6, 4.4, mat_idx=MAT_OBS, bevel_w=0.24)

    # -----------------------------------------------------------------------
    # 3. ICONIC TWIN TOWERING CURVED OBSIDIAN TUNING-FORK HORNS (Z = 112..260m)
    #    EXACT ROGUE ONE SILHOUETTE: Wide dramatic unmistakable vertical tuning-fork cleft
    #    (~11..15m clear air gap!), concave sweeping outer blades & razor-beveled spires!
    # -----------------------------------------------------------------------
    # Central recessed Bacta/Meditation Sanctum Bridge & Ocular Crimson Window at the base of the fork (Z = 114..128m)
    add_tapered_box(bm, uv, (26.0, 26.0), (19.0, 20.0), 114.0, 126.0,
                    Matrix.Translation((0.0, 0.0, 0.0)), mat_idx=MAT_OBS, bevel_w=0.45, segs=2)
    add_beveled_box(bm, uv, (11.5, 22.4, 5.8), Matrix.Translation((0.0, 0.0, 122.0)), mat_idx=MAT_CRIMSON, bevel_w=0.10)
    # Overhanging triangular Sith sanctum crown gable above the ocular window
    add_tapered_box(bm, uv, (16.5, 23.0), (8.0, 16.0), 125.0, 130.5,
                    Matrix.Translation((0.0, 0.0, 0.0)), mat_idx=MAT_OBS, bevel_w=0.35, segs=2)

    n_h = 22
    for sgn in (-1.0, 1.0):
        horn_rings = []
        slit_pts = []
        for i in range(n_h + 1):
            t = i / float(n_h)
            z = 112.0 + 148.0 * t  # 112.0 -> 260.0m EXACT!
            # WIDE UNMISTAKABLE TUNING-FORK CLEFT (total gap 2*x_in = 11.6m .. 15.6m clear sky!)
            # Curves slightly inward in lower half then runs cleanly vertical-skyward like Rogue One's tuning fork!
            x_in = 6.4 - 0.75 * math.sin(t * math.pi * 0.80) + 1.35 * (t ** 1.9)
            # Sweeping concave outer obsidian blade silhouette with 2 sharp architectural stepped setbacks!
            step_notch = 0.0
            if t > 0.30:
                step_notch -= 2.2
            if t > 0.62:
                step_notch -= 1.8
            x_out = max(x_in + 2.2, 33.5 * ((1.0 - t) ** 0.88) + 8.6 * (1.0 - t * 0.40) + step_notch)
            if i == n_h:
                x_in = 7.7
                x_out = 9.9

            # Faceted diamond-hexagonal obsidian spire blade cross-section (10 crisp beveled facets!)
            y_mid = max(1.4, 18.0 * ((1.0 - t) ** 0.78) + 1.3)
            y_inner = y_mid * 0.74
            y_outer = y_mid * 0.34
            x_mid = x_in * 0.42 + x_out * 0.58
            x_sh = x_in * 0.16 + x_out * 0.84

            pts_raw = [
                (sgn * x_in, -y_inner),
                (sgn * x_mid, -y_mid),
                (sgn * x_sh, -y_mid * 0.72),
                (sgn * x_out, -y_outer),
                (sgn * (x_out + 0.9 * (1.0 - t * 0.65)), 0.0),
                (sgn * x_out, y_outer),
                (sgn * x_sh, y_mid * 0.72),
                (sgn * x_mid, y_mid),
                (sgn * x_in, y_inner),
                (sgn * (x_in - 0.45 * (1.0 - t * 0.45)), 0.0),
            ]
            if sgn < 0:
                pts_raw = list(reversed(pts_raw))
            horn_rings.append([(px, py, z) for (px, py) in pts_raw])
            slit_pts.append(Vector((sgn * (x_in - 0.18), 0.0, z)))

        add_lofted_solid(bm, uv, horn_rings, mat_idx=MAT_OBS, uv_scale=0.024, cap_bot=True, cap_top=True)

        # Recessed vertical glowing Sith crimson Force-conduit energy slits running up the inner walls of the tuning fork!
        for i in range(1, n_h - 2):
            p0 = slit_pts[i]
            p1 = slit_pts[i + 1]
            sc = 1.0 - (i / float(n_h)) * 0.55
            for y_s in (-2.8, 2.8):
                add_beam_between(bm, uv, p0 + Vector((0.0, y_s * sc, 0.0)), p1 + Vector((0.0, y_s * sc, 0.0)),
                                 1.25 * sc, 1.25 * sc, mat_idx=MAT_CRIMSON, bevel_w=0.06)

        # Heavy beveled armored spine ribs & architectural notch collar flanges along outer blade edges!
        for i in range(0, n_h - 1, 2):
            t = i / float(n_h)
            z0 = 112.0 + 148.0 * t
            z1 = 112.0 + 148.0 * (min(n_h, i + 2) / float(n_h))
            idx_o = 4 if sgn > 0 else 5
            p0 = Vector((horn_rings[i][idx_o][0], 0.0, z0))
            p1 = Vector((horn_rings[min(n_h, i + 2)][idx_o][0], 0.0, z1))
            add_beam_between(bm, uv, p0, p1, 3.0 * (1.0 - 0.48 * t), 2.8 * (1.0 - 0.48 * t),
                             mat_idx=MAT_OBS, bevel_w=0.20)
        # Stepped armored collar ledges at the two iconic architectural setback notches on each horn
        for notch_i in (7, 14):
            nz = 112.0 + 148.0 * (notch_i / float(n_h))
            nx_m = 0.5 * (horn_rings[notch_i][0][0] + horn_rings[notch_i][4][0])
            nw = abs(horn_rings[notch_i][4][0] - horn_rings[notch_i][0][0]) * 1.06
            nd = abs(horn_rings[notch_i][1][1]) * 2.08
            add_beveled_box(bm, uv, (nw, nd, 3.2), Matrix.Translation((nx_m, 0.0, nz)),
                            mat_idx=MAT_OBS, bevel_w=0.35, segs=2)

    ground_bmesh_to_z0(bm)
    obj = finalize_mesh_obj("Mustafar_Fortress_Vader", bm, mats, split_angle_deg=32.0)
    out_glb = os.path.join(repo_root, "assets", "env", "mustafar_vader_castle.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 6. ASSET 3: EPISODE VII STARKILLER BASE THERMAL OSCILLATOR (~380m x 145m)
# ===========================================================================

def generate_starkiller_oscillator_textures(tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}

    snow_tint = np.array([0.84, 0.89, 0.96], dtype=np.float32)

    # 1. Crisp First Order Charcoal-Titanium Polygonal Armor (2048)
    S = 2048
    seam, bevel, pvar, pheight, rivet = _build_panel_grid(
        S, seed=6101, row_range=(92, 188), col_range=(100, 210), hatch_prob=0.22
    )
    fbm1 = _fbm_tileable(S, 8, 5, seed=6113)
    fbm2 = _fbm_tileable(S, 52, 3, seed=6127)
    streaks = _make_vertical_streaks(S, freq_x=28, seed=6143)

    c_fo_dk = np.array([0.165, 0.178, 0.198], dtype=np.float32)
    c_fo_lt = np.array([0.265, 0.282, 0.308], dtype=np.float32)
    mix_fo = np.clip(0.5 + pvar * 2.6 + (fbm1 - 0.5) * 0.35, 0.0, 1.0)
    alb = c_fo_dk[None, None, :] * (1.0 - mix_fo[..., None]) + c_fo_lt * mix_fo[..., None]
    alb *= (1.0 - seam[..., None] * 0.48) * (1.0 - rivet[..., None] * 0.22)
    alb += bevel[..., None] * np.array([0.075, 0.082, 0.095], dtype=np.float32)
    # Subtle cold frost dusting inside seams & streaks
    frost = np.clip(seam * 0.34 + np.clip(fbm1 - 0.68, 0.0, 1.0) * 0.85, 0.0, 0.28)
    alb = alb * (1.0 - frost[..., None]) + snow_tint * frost[..., None]
    soot = np.clip((streaks * 0.55 + fbm1 * 0.45 - 0.55) * 1.4, 0.0, 0.36)
    alb *= (1.0 - soot[..., None] * 0.34)

    nrm = _height_to_normal(
        pheight * 0.32 - seam * 0.78 - rivet * 0.34 + bevel * 0.28 + (fbm2 - 0.5) * 0.14,
        strength=3.6,
    )
    orm = np.stack(
        [
            np.clip(1.0 - seam * 0.46 - rivet * 0.16 - soot * 0.18, 0.30, 1.0),
            np.clip(0.34 + frost * 0.38 + soot * 0.22 + seam * 0.18 - bevel * 0.10, 0.20, 0.88),
            np.clip(0.76 - frost * 0.56 - soot * 0.20 - seam * 0.16 + bevel * 0.10, 0.12, 0.92),
        ],
        axis=-1,
    )
    paths["armor_alb"] = os.path.join(tex_dir, "sk_armor_alb.jpg")
    paths["armor_nrm"] = os.path.join(tex_dir, "sk_armor_nrm.jpg")
    paths["armor_orm"] = os.path.join(tex_dir, "sk_armor_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 10, 232).astype(np.uint8), paths["armor_alb"], 90)
    _save_jpg(nrm, paths["armor_nrm"], 90)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), paths["armor_orm"], 88)

    # 2. Snow-Frosted Upper Glacis & Ledge Titanium Armor (1024)
    SF = 1024
    sf_s, sf_b, sf_v, sf_h, sf_r = _build_panel_grid(
        SF, seed=6201, row_range=(68, 134), col_range=(76, 152), hatch_prob=0.18
    )
    fb_f1 = _fbm_tileable(SF, 6, 5, seed=6217)
    fb_f2 = _fbm_tileable(SF, 36, 3, seed=6229)
    falb = c_fo_lt[None, None, :] * (1.0 + sf_v[..., None] * 0.65)
    falb *= (1.0 - sf_s[..., None] * 0.42)
    snow_cov = np.clip((fb_f1 - 0.34) * 2.4 + sf_s * 0.35, 0.0, 0.88)
    falb = falb * (1.0 - snow_cov[..., None]) + snow_tint * (0.94 + 0.06 * fb_f2[..., None]) * snow_cov[..., None]
    fnrm = _height_to_normal(
        sf_h * 0.24 - sf_s * 0.55 + snow_cov * 0.42 + (fb_f2 - 0.5) * 0.22,
        strength=3.0,
    )
    form = np.stack(
        [
            np.clip(1.0 - sf_s * 0.32 * (1.0 - snow_cov), 0.42, 1.0),
            np.clip(0.38 * (1.0 - snow_cov) + 0.72 * snow_cov, 0.26, 0.88),
            np.clip(0.72 * (1.0 - snow_cov), 0.02, 0.82),
        ],
        axis=-1,
    )
    paths["frost_alb"] = os.path.join(tex_dir, "sk_frost_alb.jpg")
    paths["frost_nrm"] = os.path.join(tex_dir, "sk_frost_nrm.jpg")
    paths["frost_orm"] = os.path.join(tex_dir, "sk_frost_orm.jpg")
    _save_jpg(np.clip(falb * 255.0, 12, 248).astype(np.uint8), paths["frost_alb"], 90)
    _save_jpg(fnrm, paths["frost_nrm"], 90)
    _save_jpg(np.clip(form * 255.0, 0, 255).astype(np.uint8), paths["frost_orm"], 88)

    # 3. Deep Charcoal First Order Machinery / Baffles / Turbolasers (1024)
    yy_m, _ = np.mgrid[0:SF, 0:SF].astype(np.float32)
    sm_s, sm_b, sm_v, sm_h, sm_r = _build_panel_grid(
        SF, seed=6301, row_range=(58, 110), col_range=(64, 126), hatch_prob=0.22
    )
    fb_m1 = _fbm_tileable(SF, 10, 4, seed=6319)
    louv = ((yy_m.astype(np.int64) % 20) < 4).astype(np.float32) * 0.55
    mg = np.clip(sm_s * 0.72 + louv * 0.55, 0.0, 1.0)
    malb = np.array([0.115, 0.125, 0.142], dtype=np.float32)[None, None, :] * (1.0 + sm_v[..., None] * 0.68)
    malb *= (1.0 - mg[..., None] * 0.45)
    malb += sm_b[..., None] * 0.055
    mnrm = _height_to_normal(sm_h * 0.28 - mg * 0.72 + sm_b * 0.24 + (fb_m1 - 0.5) * 0.14, strength=3.6)
    morm = np.stack(
        [
            np.clip(1.0 - mg * 0.46, 0.26, 1.0),
            np.clip(0.36 + mg * 0.24 - sm_b * 0.10, 0.20, 0.88),
            np.clip(0.80 - mg * 0.20 + sm_b * 0.08, 0.22, 0.94),
        ],
        axis=-1,
    )
    paths["mach_alb"] = os.path.join(tex_dir, "sk_mach_alb.jpg")
    paths["mach_nrm"] = os.path.join(tex_dir, "sk_mach_nrm.jpg")
    paths["mach_orm"] = os.path.join(tex_dir, "sk_mach_orm.jpg")
    _save_jpg(np.clip(malb * 255.0, 8, 196).astype(np.uint8), paths["mach_alb"], 90)
    _save_jpg(mnrm, paths["mach_nrm"], 90)
    _save_jpg(np.clip(morm * 255.0, 0, 255).astype(np.uint8), paths["mach_orm"], 88)

    # 4. Crisp Ilum Alpine Snow Banks & Drifted Ice Cornices (1024)
    fb_s1 = _fbm_tileable(SF, 6, 5, seed=6401)
    fb_s2 = _fbm_tileable(SF, 32, 3, seed=6419)
    salb = np.stack(
        [
            np.clip(0.82 + fb_s1 * 0.14 + (fb_s2 - 0.5) * 0.04, 0.72, 0.98),
            np.clip(0.87 + fb_s1 * 0.11 + (fb_s2 - 0.5) * 0.03, 0.78, 0.99),
            np.clip(0.93 + fb_s1 * 0.06 + (fb_s2 - 0.5) * 0.02, 0.86, 1.00),
        ],
        axis=-1,
    )
    snrm = _height_to_normal(fb_s1 * 0.65 + fb_s2 * 0.35, strength=2.4)
    sorm = np.stack(
        [
            np.clip(0.82 + fb_s1 * 0.18, 0.70, 1.0),
            np.clip(0.58 + (fb_s2 - 0.5) * 0.18, 0.42, 0.80),
            np.full((SF, SF), 0.02, dtype=np.float32),
        ],
        axis=-1,
    )
    paths["snow_alb"] = os.path.join(tex_dir, "sk_snow_alb.jpg")
    paths["snow_nrm"] = os.path.join(tex_dir, "sk_snow_nrm.jpg")
    paths["snow_orm"] = os.path.join(tex_dir, "sk_snow_orm.jpg")
    _save_jpg(np.clip(salb * 255.0, 0, 255).astype(np.uint8), paths["snow_alb"], 90)
    _save_jpg(snrm, paths["snow_nrm"], 90)
    _save_jpg(np.clip(sorm * 255.0, 0, 255).astype(np.uint8), paths["snow_orm"], 88)

    # 5. Blazing Crimson-Orange Thermal Radiator Vents & Energy Conduits (1024)
    ty, tx = np.mgrid[0:SF, 0:SF].astype(np.float32) / float(SF)
    tn = _fbm_tileable(SF, 10, 4, seed=6501)
    slats = (np.abs(((ty * 14.0) % 1.0) - 0.5) < 0.38).astype(np.float32)
    ribs = (np.abs(((tx * 6.0) % 1.0) - 0.5) < 0.44).astype(np.float32)
    hot = np.clip((0.32 + 0.68 * slats * ribs) * (0.72 + 0.28 * tn), 0.12, 1.0)
    t_emi = np.stack(
        [
            np.clip(hot * 1.25, 0.0, 1.0),
            np.clip(np.power(hot, 1.55) * 0.62, 0.0, 1.0),
            np.clip(np.power(hot, 2.8) * 0.18, 0.0, 1.0),
        ],
        axis=-1,
    )
    t_alb = np.array([0.08, 0.04, 0.03], dtype=np.float32)[None, None, :] * (1.0 - slats[..., None] * 0.65) + t_emi * 0.85
    paths["therm_alb"] = os.path.join(tex_dir, "sk_therm_alb.jpg")
    paths["therm_emi"] = os.path.join(tex_dir, "sk_therm_emi.jpg")
    _save_jpg(np.clip(t_alb * 255.0, 0, 255).astype(np.uint8), paths["therm_alb"], 90)
    _save_jpg(np.clip(t_emi * 255.0, 0, 255).astype(np.uint8), paths["therm_emi"], 90)

    return paths


def _add_fo_turbolaser_turret(bm, uv, pos, yaw_deg, scale, mat_armor, mat_mach):
    """Build a crisp First Order armored twin-barrel heavy turbolaser battery on octagonal barbette."""
    px, py, pz = pos
    xf_base = Matrix.Translation((px, py, pz)) @ Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
    # Octagonal armored barbette pedestal
    oct_p = add_chamfered_ring_poly(6.8 * scale, 6.8 * scale, 2.4 * scale)
    add_prism_extrude(bm, uv, mat_armor, oct_p, 0.0, 4.4 * scale, xf_base, bevel_w=0.22 * scale, uv_scale=0.05)
    # Rotating armored First Order faceted turret hood
    add_tapered_box(bm, uv, (10.5 * scale, 11.2 * scale), (7.6 * scale, 8.2 * scale),
                    4.2 * scale, 9.6 * scale, xf_base, mat_idx=mat_armor, bevel_w=0.28 * scale, uv_scale=0.05)
    # Recessed twin elevation gun-mantlet slots
    add_beveled_box(bm, uv, (5.2 * scale, 3.2 * scale, 3.2 * scale),
                    xf_base @ Matrix.Translation((0.0, -4.8 * scale, 6.8 * scale)), mat_idx=mat_mach, bevel_w=0.10 * scale)
    # Twin heavy tapered 24-seg turbolaser barrels angled slightly upward (-Y = forward)
    for sx in (-1.65 * scale, 1.65 * scale):
        p0 = xf_base @ Vector((sx, -4.5 * scale, 7.0 * scale))
        p1 = xf_base @ Vector((sx, -15.5 * scale, 9.4 * scale))
        add_tube_between(bm, uv, p0, p1, 0.85 * scale, 0.46 * scale, segs=24, mat_idx=mat_mach, uv_scale=0.08)
        # Barrel cooling jacket collar
        p_mid = p0.lerp(p1, 0.36)
        add_tube_between(bm, uv, p0.lerp(p1, 0.08), p_mid, 1.15 * scale, 1.05 * scale, segs=24, mat_idx=mat_armor, uv_scale=0.08)


def build_starkiller_oscillator(repo_root, tmp_dir):
    """
    Episode VII First Order Starkiller Base Thermal Oscillator (~380m wide, ~145m tall, Z_min=0.0):
      - Colossal brutalist First Order dark-titanium polygonal fortress bastion straddling the canyon trench
      - Open central recessed fly-through thermal conduit bay along Y (glTF Z) at X=0 (56m wide x 46m clear height!)
      - Steeply sloped trapezoidal armored glacis walls with deep recessed blazing crimson-orange thermal radiator vents
      - Multi-tiered armored cooling towers, central exhaust crown citadel (Z=145m), industrial exhaust stacks
      - 8 perimeter twin-barrel heavy turbolaser battery turrets, 4 recessed blast doors, snow-frosted upper ledges!
    """
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_starkiller_osc")
    tp = generate_starkiller_oscillator_textures(tex_dir)

    MAT_ARMOR = 0
    MAT_FROST = 1
    MAT_MACH = 2
    MAT_SNOW = 3
    MAT_THERM = 4

    mats = [
        make_pbr_mat("Mat_Starkiller_CharcoalArmor", tp["armor_alb"], tp["armor_nrm"], tp["armor_orm"], nrm_strength=1.20),
        make_pbr_mat("Mat_Starkiller_FrostArmor", tp["frost_alb"], tp["frost_nrm"], tp["frost_orm"], nrm_strength=1.12),
        make_pbr_mat("Mat_Starkiller_DarkMachinery", tp["mach_alb"], tp["mach_nrm"], tp["mach_orm"], nrm_strength=1.18),
        make_pbr_mat("Mat_Starkiller_SnowDrift", tp["snow_alb"], tp["snow_nrm"], tp["snow_orm"], nrm_strength=1.05),
        make_pbr_mat("Mat_Starkiller_ThermalCore", tp["therm_alb"], emi_path=tp["therm_emi"], metallic=0.18, roughness=0.35, emi_str=4.0),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # -----------------------------------------------------------------------
    # 1. COLOSSAL SYMMETRICAL BRUTALIST FORTRESS WINGS & SLOPED GLACIS WALLS
    #    (Central X = -32..+32m left OPEN up to Z=52m for dramatic fly-through conduit bay!)
    # -----------------------------------------------------------------------
    for sgn in (-1.0, 1.0):
        # Main massive sloped trapezoidal armored fortress wing (X = 32 .. 184m, Y = -92 .. +92m, Z = 0 .. 70m)
        add_tapered_box(bm, uv, (152.0, 184.0), (132.0, 148.0), 0.0, 70.0,
                        Matrix.Translation((sgn * 108.0, 0.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.95, segs=2, uv_scale=0.02)
        # Stepped mid-wall armored glacis apron collar wrapping lower flank (Z = 0 .. 26m)
        add_tapered_box(bm, uv, (158.0, 194.0), (146.0, 174.0), 0.0, 26.0,
                        Matrix.Translation((sgn * 108.0, 0.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.75, segs=2, uv_scale=0.022)
        # Snow-frosted upper main wing glacis roof deck slab (Z = 69 .. 74.5m)
        add_tapered_box(bm, uv, (134.0, 150.0), (126.0, 140.0), 69.0, 74.5,
                        Matrix.Translation((sgn * 108.0, 0.0, 0.0)), mat_idx=MAT_FROST, bevel_w=0.55, segs=2, uv_scale=0.022)

        # Heavy chamfered outer flank end-bastion prow (reaches X = +/-190m -> EXACT ~380m span!)
        prow_b = add_chamfered_ring_poly(22.0, 64.0, 15.0)
        prow_t = add_chamfered_ring_poly(14.0, 44.0, 11.0)
        add_lofted_solid(
            bm, uv,
            [[(sgn * (172.0 + x * sgn), y, 0.0) for (x, y) in prow_b],
             [(sgn * (168.0 + x * sgn), y, 58.0) for (x, y) in prow_t]],
            mat_idx=MAT_ARMOR, uv_scale=0.022, cap_bot=True, cap_top=True,
        )
        # Snow-draped outer bastion cap ledge + armored parapet walls
        add_beveled_box(bm, uv, (20.0, 74.0, 4.0), Matrix.Translation((sgn * 168.0, 0.0, 59.0)), mat_idx=MAT_SNOW, bevel_w=0.55)
        add_beveled_box(bm, uv, (5.5, 68.0, 7.5), Matrix.Translation((sgn * 176.5, 0.0, 62.0)), mat_idx=MAT_ARMOR, bevel_w=0.28)

        # Front & Rear Steeply Sloped Trapezoidal Armored Glacis Buttresses (framing the radiator trench bays!)
        for y_sgn in (-1.0, 1.0):
            # Corner hexagonal bastion turrets at X = +/-154m, Y = +/-76m
            add_tapered_box(bm, uv, (48.0, 44.0), (33.0, 31.0), 0.0, 62.0,
                            Matrix.Translation((sgn * 154.0, y_sgn * 76.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.75, segs=2, uv_scale=0.025)
            # Inner portal flanking bastion towers framing the fly-through bay entrance (X = +/-46m, Y = +/-84m)
            add_tapered_box(bm, uv, (32.0, 38.0), (23.0, 27.0), 0.0, 82.0,
                            Matrix.Translation((sgn * 46.0, y_sgn * 84.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.65, segs=2, uv_scale=0.025)
            # Snow-frosted sloped top armor cap on portal bastions
            add_tapered_box(bm, uv, (24.0, 28.0), (18.5, 21.5), 81.0, 86.0,
                            Matrix.Translation((sgn * 46.0, y_sgn * 84.0, 0.0)), mat_idx=MAT_FROST, bevel_w=0.40, segs=2)

            # Diagonal anti-bombardment armored glacis buttress fins along the lower rampart wall
            for bx_fin in (68.0, 90.0, 118.0, 140.0):
                add_tapered_box(bm, uv, (6.5, 16.0), (4.2, 6.0), 0.0, 28.0,
                                Matrix.Translation((sgn * bx_fin, y_sgn * 93.5, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.25)

            # DEEP BEVELED RECESSED BLAZING CRIMSON-ORANGE THERMAL RADIATOR TRENCH VENTS ALONG BOTH FLANKS!
            xf_tr = Matrix.Translation((sgn * 104.0, y_sgn * 81.2, 42.5)) @ Matrix.Rotation(math.radians(-y_sgn * 14.0), 4, "X")
            # Heavy overhanging armored trench coffer shadow frame (top, bottom, left, right)
            add_beveled_box(bm, uv, (88.0, 15.0, 6.2),
                            Matrix.Translation((sgn * 104.0, y_sgn * 81.5, 56.2)), mat_idx=MAT_FROST, bevel_w=0.45, segs=2)
            add_beveled_box(bm, uv, (88.0, 16.0, 6.4),
                            Matrix.Translation((sgn * 104.0, y_sgn * 87.8, 27.5)), mat_idx=MAT_ARMOR, bevel_w=0.45, segs=2)
            # Blazing crimson-orange thermal core radiator panel recessed deeply inside shadow bay!
            add_beveled_box(bm, uv, (78.0, 3.6, 20.5), xf_tr, mat_idx=MAT_THERM, bevel_w=0.14, uv_scale=0.035)
            # Double-layered First Order armored cooling louver grid (13 vertical baffles + 3 horizontal deflector vanes!)
            for bi in range(-6, 7):
                bx = sgn * (104.0 + bi * 6.2)
                xf_bf = Matrix.Translation((bx, y_sgn * 85.4, 42.5)) @ Matrix.Rotation(math.radians(-y_sgn * 14.0), 4, "X")
                add_beveled_box(bm, uv, (2.1, 8.8, 25.0), xf_bf, mat_idx=MAT_MACH, bevel_w=0.14)
            for hz in (-6.5, 0.0, 6.5):
                add_beveled_box(bm, uv, (82.0, 7.2, 1.9),
                                Matrix.Translation((sgn * 104.0, y_sgn * (86.4 - hz * 0.24), 42.5 + hz)), mat_idx=MAT_ARMOR, bevel_w=0.14)

            # Deep Recessed First Order Polygonal Armored Hangar / Blast Doors on lower flank glacis (Z = 0 .. 24m)
            add_beveled_box(bm, uv, (22.0, 6.0, 22.0),
                            Matrix.Translation((sgn * 104.0, y_sgn * 93.0, 11.0)), mat_idx=MAT_MACH, bevel_w=0.30)
            for ds in (-1.0, 1.0):
                add_tapered_box(bm, uv, (5.8, 10.0), (4.2, 8.2), 0.0, 24.5,
                                Matrix.Translation((sgn * 104.0 + ds * 13.5, y_sgn * 94.2, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.25)
            add_beveled_box(bm, uv, (20.0, 1.8, 1.6),
                            Matrix.Translation((sgn * 104.0, y_sgn * 96.2, 23.0)), mat_idx=MAT_THERM, bevel_w=0.08)

        # Outer Wing End-Face Thermal Radiator Trench Vent (facing +/-X at X = +/-184m)
        add_beveled_box(bm, uv, (4.2, 66.0, 15.0),
                        Matrix.Translation((sgn * 181.5, 0.0, 32.0)), mat_idx=MAT_THERM, bevel_w=0.15, uv_scale=0.03)
        for bi in range(-5, 6):
            add_beveled_box(bm, uv, (7.4, 2.2, 18.0),
                            Matrix.Translation((sgn * 184.2, bi * 6.0, 32.0)), mat_idx=MAT_MACH, bevel_w=0.12)

        # Sculpted Wind-Drifted Alpine Snow Banks piled around base apron & roof cornices!
        add_tapered_box(bm, uv, (70.0, 28.0), (48.0, 8.0), 0.0, 12.5,
                        Matrix.Translation((sgn * 146.0, -98.0, 0.0)), mat_idx=MAT_SNOW, bevel_w=0.95, segs=2)
        add_tapered_box(bm, uv, (70.0, 28.0), (48.0, 8.0), 0.0, 12.5,
                        Matrix.Translation((sgn * 146.0, 98.0, 0.0)), mat_idx=MAT_SNOW, bevel_w=0.95, segs=2)
        add_tapered_box(bm, uv, (28.0, 84.0), (10.0, 62.0), 0.0, 14.5,
                        Matrix.Translation((sgn * 186.0, 0.0, 0.0)), mat_idx=MAT_SNOW, bevel_w=0.95, segs=2)
        add_beveled_box(bm, uv, (86.0, 18.0, 3.8), Matrix.Translation((sgn * 108.0, -64.0, 75.6)), mat_idx=MAT_SNOW, bevel_w=0.65)
        add_beveled_box(bm, uv, (86.0, 18.0, 3.8), Matrix.Translation((sgn * 108.0, 64.0, 75.6)), mat_idx=MAT_SNOW, bevel_w=0.65)

    # -----------------------------------------------------------------------
    # 2. DRAMATIC CENTRAL RECESSED FLY-THROUGH THERMAL CONDUIT BAY (X=-32..+32m)
    # -----------------------------------------------------------------------
    add_beveled_box(bm, uv, (72.0, 206.0, 3.6), Matrix.Translation((0.0, 0.0, 1.8)), mat_idx=MAT_MACH, bevel_w=0.25)
    add_beveled_box(bm, uv, (16.0, 202.0, 1.6), Matrix.Translation((0.0, 0.0, 3.8)), mat_idx=MAT_THERM, bevel_w=0.10, uv_scale=0.025)
    for sgn in (-1.0, 1.0):
        add_beveled_box(bm, uv, (3.0, 186.0, 18.0), Matrix.Translation((sgn * 32.0, 0.0, 25.0)), mat_idx=MAT_THERM, bevel_w=0.12, uv_scale=0.025)
        for ry in range(-84, 85, 21):
            add_beveled_box(bm, uv, (7.0, 4.2, 48.0), Matrix.Translation((sgn * 30.2, ry, 26.0)), mat_idx=MAT_ARMOR, bevel_w=0.25)

    arch_span_poly = [
        (-36.0, 44.0), (-26.0, 50.5), (26.0, 50.5), (36.0, 44.0),
        (38.0, 68.0), (-38.0, 68.0),
    ]
    xf_arch = Matrix.Rotation(math.radians(90.0), 4, "X")
    for ry in (-88.0, -54.0, -20.0, 20.0, 54.0, 88.0):
        add_prism_extrude(bm, uv, MAT_ARMOR, arch_span_poly, ry - 5.2, ry + 5.2, xf_arch, bevel_w=0.45, segs=2, uv_scale=0.025)
    add_tapered_box(bm, uv, (78.0, 182.0), (70.0, 158.0), 54.0, 74.0,
                    Matrix.Translation((0.0, 0.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.75, segs=2, uv_scale=0.022)
    for y_sgn in (-1.0, 1.0):
        add_beveled_box(bm, uv, (48.0, 2.2, 2.6), Matrix.Translation((0.0, y_sgn * 93.4, 52.2)), mat_idx=MAT_THERM, bevel_w=0.10)

    # -----------------------------------------------------------------------
    # 3. EPISODE VII CENTRAL THERMAL REACTOR DRUM, COOLANT MANIFOLDS & FLANK TOWERS (Z=72..145m)
    # -----------------------------------------------------------------------
    # Colossal Central Octagonal / Cylindrical Armored Thermal Oscillator Core Drum (28 segs!)
    # Breaks up any boxy silhouette with iconic Episode VII circular inner reactor containment ring + 8 radial blast buttresses!
    add_tapered_box(bm, uv, (88.0, 114.0), (76.0, 96.0), 72.0, 96.0,
                    Matrix.Translation((0.0, 0.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.80, segs=2, uv_scale=0.022)
    drum_prof = [
        (42.0, 92.0), (41.0, 108.0), (38.0, 112.0), (36.5, 126.0),
        (39.0, 128.0), (38.0, 133.0), (31.0, 136.5), (24.0, 137.0), (22.0, 132.0),
    ]
    add_lathe(bm, uv, drum_prof, segs=28, mat_idx=MAT_ARMOR, cap_bot=True, cap_top=True, u_rep=4.0, v_scale=0.025)
    # Recessed glowing crimson-orange annular thermal core ring inside central reactor drum crown!
    add_lathe(bm, uv, [(37.2, 114.0), (37.2, 124.5)], segs=28, mat_idx=MAT_THERM, cap_bot=False, cap_top=False)
    add_lathe(bm, uv, [(22.5, 132.5), (22.5, 135.5), (8.0, 136.0)], segs=28, mat_idx=MAT_THERM, cap_bot=False, cap_top=True)
    # Snow-frosted armored reactor crown shroud collar ring
    add_lathe(bm, uv, [(38.5, 132.2), (39.5, 134.8), (30.5, 138.2), (24.5, 138.2)], segs=28, mat_idx=MAT_FROST, cap_bot=False, cap_top=False)

    # 8 Heavy Radial Sloped First Order Armored Blast Buttresses gripping the Central Reactor Drum!
    for k in range(8):
        a = math.radians(k * 45.0 + 22.5)
        xf_rb = Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((39.5, 0.0, 0.0))
        add_tapered_box(bm, uv, (18.0, 7.6), (8.5, 5.2), 90.0, 137.5, xf_rb,
                        mat_idx=MAT_ARMOR, bevel_w=0.38, segs=2, top_offset_xy=(-5.5, 0.0))
        # Outer radial heat-sink louver fin on each drum buttress
        add_beveled_box(bm, uv, (5.5, 2.4, 28.0),
                        Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((41.5, 0.0, 114.0)), mat_idx=MAT_MACH, bevel_w=0.14)

    # Heavy First Order Armored Command Bridge Visor & Targeting Sensor Mast protruding from Central Citadel (-Y front)
    add_tapered_box(bm, uv, (44.0, 26.0), (36.0, 18.0), 74.0, 106.0,
                    Matrix.Translation((0.0, -52.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.55, segs=2)
    add_beveled_box(bm, uv, (32.0, 2.6, 3.6), Matrix.Translation((0.0, -61.8, 95.5)), mat_idx=MAT_THERM, bevel_w=0.08)
    add_beveled_box(bm, uv, (38.0, 7.5, 3.0), Matrix.Translation((0.0, -62.8, 99.0)), mat_idx=MAT_FROST, bevel_w=0.25)

    # Twin Heavy Armored Industrial Thermal Exhaust Stacks + Dorsal Targeting Spire peaking cleanly at Z = 145.0m!
    for sgn in (-1.0, 1.0):
        ex_prof = [
            (7.8, 124.0), (7.2, 130.0), (6.8, 138.5), (7.8, 139.8), (7.8, 141.8),
            (6.6, 142.8), (7.0, 145.0), (5.0, 145.0), (4.8, 140.0),
        ]
        add_lathe(bm, uv, ex_prof, segs=24, mat_idx=MAT_MACH, xform=Matrix.Translation((sgn * 24.0, 16.0, 0.0)), cap_bot=True, cap_top=True)
        add_lathe(bm, uv, [(7.1, 136.0), (7.1, 139.0)], segs=24, mat_idx=MAT_THERM,
                  xform=Matrix.Translation((sgn * 24.0, 16.0, 0.0)), cap_bot=False, cap_top=False)

    # Heavy Armored Overhead Coolant Conduit Pipes (24 segs) & Dorsal Thermal Radiator Spine linking Drum to Flank Towers!
    for sgn in (-1.0, 1.0):
        # Recessed dorsal thermal spine trench across X = +/-44 .. +/-96m
        add_beveled_box(bm, uv, (56.0, 24.0, 12.0), Matrix.Translation((sgn * 70.0, 0.0, 79.5)), mat_idx=MAT_ARMOR, bevel_w=0.45)
        add_beveled_box(bm, uv, (48.0, 12.0, 4.0), Matrix.Translation((sgn * 70.0, 0.0, 86.2)), mat_idx=MAT_THERM, bevel_w=0.12, uv_scale=0.03)
        for bi in range(-4, 5):
            add_beveled_box(bm, uv, (2.2, 16.5, 6.0), Matrix.Translation((sgn * (70.0 + bi * 5.8), 0.0, 87.6)), mat_idx=MAT_MACH, bevel_w=0.12)

        # Twin massive curved industrial coolant manifold pipes (24 segs!) arching between Central Drum & Flank Cooling Towers!
        for py_p in (-24.0, 24.0):
            add_curved_pipe(
                bm, uv,
                [(sgn * 34.0, py_p, 108.0), (sgn * 54.0, py_p, 114.0), (sgn * 76.0, py_p, 112.0), (sgn * 98.0, py_p, 104.0)],
                3.2, segs=24, mat_idx=MAT_MACH, uv_scale=0.04,
            )
            # Pipe expansion flange collar rings
            for fx_p, fz_p in ((54.0, 114.0), (76.0, 112.0)):
                add_beveled_box(bm, uv, (3.2, 8.2, 8.2), Matrix.Translation((sgn * fx_p, py_p, fz_p)), mat_idx=MAT_ARMOR, bevel_w=0.22)

        # MULTI-TIERED FLANK ARMORED COOLING TOWERS (X = +/-118m, Z = 72 .. 130m) with Recessed Cylindrical Heat Wells!
        tx = sgn * 118.0
        t1_b = add_chamfered_ring_poly(35.0, 44.0, 12.0)
        t1_t = add_chamfered_ring_poly(27.0, 35.0, 9.5)
        add_lofted_solid(
            bm, uv,
            [[(tx + x, y, 71.0) for (x, y) in t1_b], [(tx + x, y, 104.0) for (x, y) in t1_t]],
            mat_idx=MAT_ARMOR, uv_scale=0.024, cap_bot=True, cap_top=True,
        )
        # Heavy vertical corner armor fins wrapping each flank cooling tower
        for y_sgn in (-1.0, 1.0):
            add_beveled_box(bm, uv, (22.0, 3.0, 24.0),
                            Matrix.Translation((tx, y_sgn * 34.8, 89.0)) @ Matrix.Rotation(math.radians(-y_sgn * 11.0), 4, "X"),
                            mat_idx=MAT_THERM, bevel_w=0.12)
            for lv in range(-3, 4):
                add_beveled_box(bm, uv, (25.5, 5.8, 1.9),
                                Matrix.Translation((tx, y_sgn * (37.2 - lv * 0.65), 89.0 + lv * 3.6)), mat_idx=MAT_MACH, bevel_w=0.10)
            for xs_b in (-22.0, 22.0):
                add_tapered_box(bm, uv, (7.5, 11.0), (5.0, 7.0), 72.0, 108.0,
                                Matrix.Translation((tx + xs_b, y_sgn * 31.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.30)

        # Upper recessed circular heat-exchanger turbine well (24 segs!) crowning each flank tower
        well_prof = [
            (24.0, 103.0), (22.5, 114.0), (20.5, 122.0), (22.0, 123.5), (21.5, 127.0), (16.5, 127.5), (15.5, 120.0),
        ]
        add_lathe(bm, uv, well_prof, segs=24, mat_idx=MAT_FROST, xform=Matrix.Translation((tx, 0.0, 0.0)), cap_bot=True, cap_top=True, u_rep=4.0, v_scale=0.04)
        add_lathe(bm, uv, [(15.8, 121.0), (15.8, 125.0), (4.0, 125.0)], segs=24, mat_idx=MAT_THERM,
                  xform=Matrix.Translation((tx, 0.0, 0.0)), cap_bot=False, cap_top=True)
        # Heavy armored cross-louver blast cap beams spanning over the glowing cooling well
        for bx in (-10.0, 0.0, 10.0):
            add_beveled_box(bm, uv, (3.8, 34.0, 6.2), Matrix.Translation((tx + bx, 0.0, 127.8)), mat_idx=MAT_ARMOR, bevel_w=0.22)

    # -----------------------------------------------------------------------
    # 4. 12 PERIMETER & DORSAL HEAVY TWIN-BARREL FIRST ORDER TURBOLASER TURRETS
    # -----------------------------------------------------------------------
    turret_specs = [
        (-154.0, -76.0, 61.5, -24.0, 1.05),
        (154.0, -76.0, 61.5, 24.0, 1.05),
        (-154.0, 76.0, 61.5, -156.0, 1.05),
        (154.0, 76.0, 61.5, 156.0, 1.05),
        (-46.0, -84.0, 85.5, -8.0, 1.15),
        (46.0, -84.0, 85.5, 8.0, 1.15),
        (-46.0, 84.0, 85.5, -172.0, 1.15),
        (46.0, 84.0, 85.5, 172.0, 1.15),
        (-74.0, -48.0, 74.0, -16.0, 0.88),
        (74.0, -48.0, 74.0, 16.0, 0.88),
        (-74.0, 48.0, 74.0, -164.0, 0.88),
        (74.0, 48.0, 74.0, 164.0, 0.88),
    ]
    for tx, ty, tz, yaw, sc in turret_specs:
        _add_fo_turbolaser_turret(bm, uv, (tx, ty, tz), yaw, sc, MAT_ARMOR, MAT_MACH)

    ground_bmesh_to_z0(bm)
    obj = finalize_mesh_obj("Starkiller_Thermal_Oscillator", bm, mats, split_angle_deg=34.0)
    out_glb = os.path.join(repo_root, "assets", "env", "starkiller_oscillator.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 7. ASSET 4: SNOW-LADEN ALPINE PINE CLUSTER (~24m tall, 3 staggered trees)
# ===========================================================================

def generate_snow_pine_textures(tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}

    # 1. Dark Gnarled Weathered Spruce Bark (512)
    SB = 512
    yy, xx = np.mgrid[0:SB, 0:SB].astype(np.float32) / float(SB)
    fb1 = _fbm_tileable(SB, 8, 5, seed=7101)
    rg1 = _ridged_tileable(SB, 12, 4, seed=7117)
    # Stretch vertically for rugged conifer bark fissures
    bark_r = np.sin(xx * math.pi * 34.0 + fb1 * 5.2) * 0.5 + 0.5
    h_bark = bark_r * 0.55 + rg1 * 0.30 + fb1 * 0.15
    c_bk_dk = np.array([0.11, 0.085, 0.072], dtype=np.float32)
    c_bk_lt = np.array([0.27, 0.21, 0.17], dtype=np.float32)
    balb = c_bk_dk[None, None, :] * (1.0 - h_bark[..., None]) + c_bk_lt * h_bark[..., None]
    # Subtle alpine frost specks caught in vertical bark crevices
    bfrost = np.clip((fb1 - 0.68) * 3.0 * bark_r, 0.0, 0.38)
    balb = balb * (1.0 - bfrost[..., None]) + np.array([0.82, 0.88, 0.94], dtype=np.float32) * bfrost[..., None]

    bnrm = _height_to_normal(h_bark, strength=4.8)
    borm = np.stack(
        [
            np.clip(0.45 + h_bark * 0.55, 0.30, 1.0),
            np.clip(0.88 - bfrost * 0.18, 0.68, 0.96),
            np.full((SB, SB), 0.02, dtype=np.float32),
        ],
        axis=-1,
    )
    paths["bark_alb"] = os.path.join(tex_dir, "sp_bark_alb.jpg")
    paths["bark_nrm"] = os.path.join(tex_dir, "sp_bark_nrm.jpg")
    paths["bark_orm"] = os.path.join(tex_dir, "sp_bark_orm.jpg")
    _save_jpg(np.clip(balb * 255.0, 8, 235).astype(np.uint8), paths["bark_alb"], 90)
    _save_jpg(bnrm, paths["bark_nrm"], 90)
    _save_jpg(np.clip(borm * 255.0, 0, 255).astype(np.uint8), paths["bark_orm"], 88)

    # 2. Dual-Zone Snow-Blanketed Pine Boughs Texture (1024)
    #    V in [0.00 .. 0.48]: Lush deep dark boreal spruce pine needles (underside / inner boughs)
    #    V in [0.48 .. 0.56]: Organic ragged feathered snow-over-needle overhang edge!
    #    V in [0.56 .. 1.00]: Thick crisp bright white-blue alpine snow pillow blanket (upper bough faces)
    SF = 1024
    fy, fx = np.mgrid[0:SF, 0:SF].astype(np.float32) / float(SF)
    v_coord = 1.0 - fy  # Blender V=0 at bottom row, V=1 at top row
    fb_f1 = _fbm_tileable(SF, 8, 5, seed=7201)
    fb_f2 = _fbm_tileable(SF, 32, 4, seed=7219)
    rg_f = _ridged_tileable(SF, 24, 3, seed=7237)

    # Directional feathered pine-needle herringbone texture along U/V
    needle_pat = np.sin((fx * 46.0 + np.abs(fx - 0.5) * 18.0 + fy * 22.0 + fb_f2 * 3.5) * math.pi) * 0.5 + 0.5
    needle_fine = np.sin((fx * 92.0 - fy * 48.0 + fb_f2 * 4.0) * math.pi) * 0.5 + 0.5
    needle_h = needle_pat * 0.52 + needle_fine * 0.28 + rg_f * 0.20

    # Deep dark forest-green spruce needles (calibrated so Godot's MultiMesh tinting keeps rich contrast!)
    c_pine_dk = np.array([0.07, 0.16, 0.11], dtype=np.float32)
    c_pine_md = np.array([0.16, 0.31, 0.21], dtype=np.float32)
    c_pine_hi = np.array([0.24, 0.42, 0.29], dtype=np.float32)
    pine_col = (
        c_pine_dk[None, None, :] * (1.0 - needle_h[..., None])
        + c_pine_md[None, None, :] * (needle_h[..., None] * 0.72)
        + c_pine_hi[None, None, :] * (np.power(needle_h[..., None], 2.0) * 0.45)
    )
    # Subtle frosty needle tips near outer underside edge
    tip_frost = np.clip((fb_f1 - 0.62) * 2.2 * needle_h, 0.0, 0.35)
    pine_col = pine_col * (1.0 - tip_frost[..., None]) + np.array([0.76, 0.85, 0.90], dtype=np.float32) * tip_frost[..., None]

    # Thick crisp bright alpine snow blanket
    snow_col = np.stack(
        [
            np.clip(0.88 + fb_f1 * 0.10 + (fb_f2 - 0.5) * 0.04, 0.80, 0.99),
            np.clip(0.92 + fb_f1 * 0.07 + (fb_f2 - 0.5) * 0.03, 0.85, 1.00),
            np.clip(0.96 + fb_f1 * 0.04 + (fb_f2 - 0.5) * 0.02, 0.90, 1.00),
        ],
        axis=-1,
    )

    # Organic ragged snow-to-pine transition band centered around V = 0.51
    snow_edge = 0.50 + (fb_f1 - 0.5) * 0.12 + (needle_pat - 0.5) * 0.06
    snow_mask = np.clip((v_coord - snow_edge) / 0.055, 0.0, 1.0)

    falb = pine_col * (1.0 - snow_mask[..., None]) + snow_col * snow_mask[..., None]
    h_bough = needle_h * 0.85 * (1.0 - snow_mask) + (0.65 + fb_f1 * 0.25 + fb_f2 * 0.12) * snow_mask
    fnrm = _height_to_normal(h_bough, strength=3.6)
    form = np.stack(
        [
            np.clip((0.52 + needle_h * 0.42) * (1.0 - snow_mask) + (0.86 + fb_f1 * 0.14) * snow_mask, 0.35, 1.0),
            np.clip(0.84 * (1.0 - snow_mask) + 0.62 * snow_mask + (fb_f2 - 0.5) * 0.10, 0.48, 0.94),
            np.full((SF, SF), 0.02, dtype=np.float32),
        ],
        axis=-1,
    )
    paths["bough_alb"] = os.path.join(tex_dir, "sp_bough_alb.jpg")
    paths["bough_nrm"] = os.path.join(tex_dir, "sp_bough_nrm.jpg")
    paths["bough_orm"] = os.path.join(tex_dir, "sp_bough_orm.jpg")
    _save_jpg(np.clip(falb * 255.0, 8, 255).astype(np.uint8), paths["bough_alb"], 90)
    _save_jpg(fnrm, paths["bough_nrm"], 90)
    _save_jpg(np.clip(form * 255.0, 0, 255).astype(np.uint8), paths["bough_orm"], 88)

    return paths


def _add_gnarled_trunk(bm, uv, base_xy, height, r_bot, r_top, lean_xy, rng, mat_idx=0):
    """Build an organically curved, gnarled 24-segment conifer trunk grounded at Z=0.0."""
    segs = 24
    z_fracs = [0.0, 0.16, 0.52, 0.94]
    rings = []
    for ri, fz in enumerate(z_fracs):
        z = height * fz
        flare = 1.44 if ri == 0 else (1.08 if ri == 1 else 1.0)
        r_base = (r_bot * (1.0 - fz) + r_top * fz) * flare
        cx = base_xy[0] + lean_xy[0] * (fz ** 1.35) + math.sin(fz * 4.5 + rng.uniform(0, 6.28)) * 0.10 * (1.0 - fz)
        cy = base_xy[1] + lean_xy[1] * (fz ** 1.35) + math.cos(fz * 4.2 + rng.uniform(0, 6.28)) * 0.10 * (1.0 - fz)
        ring = []
        for s in range(segs):
            a = (2.0 * math.pi * s) / float(segs)
            flute = 1.0 + (0.16 * math.sin(a * 5.0 + 0.7) if ri == 0 else 0.04 * math.sin(a * 4.0 + ri))
            co = Vector((cx + math.cos(a) * r_base * flute, cy + math.sin(a) * r_base * flute, z))
            ring.append(bm.verts.new(co))
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0 = rings[i]
        r1 = rings[i + 1]
        v0 = z_fracs[i] * 3.0
        v1 = z_fracs[i + 1] * 3.0
        for s in range(segs):
            sn = (s + 1) % segs
            u0 = (s / float(segs)) * 2.0
            u1 = ((s + 1) / float(segs)) * 2.0
            f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv].uv = (u0, v0)
            f.loops[1][uv].uv = (u1, v0)
            f.loops[2][uv].uv = (u1, v1)
            f.loops[3][uv].uv = (u0, v1)


def _add_sculpted_snow_bough(bm, uv, origin, yaw_rad, length, width, thickness, droop, lift_tip, mat_idx=1):
    """
    Build a lush, wide, volumetric 3D drooping alpine spruce bough pad heavily blanketed
    with a domed white snow pillow on top and deep dark forest-green pine needles visibly
    flaring underneath and along its outer drooping edges (28 tris per sculpted bough!).
    """
    fwd = Vector((math.cos(yaw_rad), math.sin(yaw_rad), 0.0))
    right = Vector((-math.sin(yaw_rad), math.cos(yaw_rad), 0.0))
    up = Vector((0.0, 0.0, 1.0))

    # 3 radial stations with broad lush evergreen fan profile & heavy snow droop:
    # (frac_len, width_mult, snow_dome_h, needle_drop_h, z_droop_frac)
    stations = [
        (0.00, 0.42, 0.56, 0.50, 0.00),
        (0.46, 1.10, 1.08, 0.86, 0.44),
        (0.80, 0.88, 0.72, 0.64, 0.94),
    ]

    rings = []
    for fl, wm, sh, nh, df in stations:
        c = origin + fwd * (length * fl) - up * (droop * df)
        hw = width * 0.5 * wm
        th_top = thickness * sh
        th_bot = thickness * nh
        # 5-vert sculpted snow-pillow-over-pine-frond cross section:
        # 0: top_center (thick domed snow ridge)
        # 1: top_right_shoulder (overhanging snow cap lip)
        # 2: bot_right_fringe (flared dark forest-green pine needles peeking past snow!)
        # 3: bot_left_fringe (flared dark forest-green pine needles peeking past snow!)
        # 4: top_left_shoulder (overhanging snow cap lip)
        pts = [
            c + up * th_top,
            c + right * (hw * 0.80) + up * (th_top * 0.34),
            c + right * (hw * 1.04) - up * (th_bot * 0.82),
            c - right * (hw * 1.04) - up * (th_bot * 0.82),
            c - right * (hw * 0.80) + up * (th_top * 0.34),
        ]
        rings.append([bm.verts.new(p) for p in pts])

    tip_co = origin + fwd * length - up * (droop - lift_tip)
    v_tip = bm.verts.new(tip_co)

    def _set_bough_uv(face, zone, u0, u1):
        # zone: "snow" -> bright alpine white snow, "rim" -> ragged snow-over-needle edge, "needle" -> dark green needles
        if zone == "snow":
            v_lo, v_hi = 0.70, 0.96
        elif zone == "rim":
            v_lo, v_hi = 0.14, 0.44
        else:
            v_lo, v_hi = 0.05, 0.34
        if len(face.loops) == 4:
            face.loops[0][uv].uv = (u0, v_lo)
            face.loops[1][uv].uv = (u0, v_hi)
            face.loops[2][uv].uv = (u1, v_hi)
            face.loops[3][uv].uv = (u1, v_lo)
        elif len(face.loops) == 3:
            face.loops[0][uv].uv = (u0, v_lo)
            face.loops[1][uv].uv = (u0, v_hi)
            face.loops[2][uv].uv = (u1, 0.5 * (v_lo + v_hi))

    # 5 faces around cross-section:
    # j=0: (0->1) snow right dome [snow]
    # j=1: (1->2) right drooping needle skirt [rim -> dark green pine needles!]
    # j=2: (2->3) broad dark evergreen needle underside [needle]
    # j=3: (3->4) left drooping needle skirt [rim -> dark green pine needles!]
    # j=4: (4->0) snow left dome [snow]
    zones = ("snow", "rim", "needle", "rim", "snow")
    for i in range(len(rings) - 1):
        r0 = rings[i]
        r1 = rings[i + 1]
        u0 = 0.08 + 0.40 * i
        u1 = 0.08 + 0.40 * (i + 1)
        for j in range(5):
            jn = (j + 1) % 5
            f = bm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
            f.material_index = mat_idx
            f.smooth = True
            _set_bough_uv(f, zones[j], u0, u1)

    r_last = rings[-1]
    for j in range(5):
        jn = (j + 1) % 5
        f = bm.faces.new((r_last[j], r_last[jn], v_tip))
        f.material_index = mat_idx
        f.smooth = True
        _set_bough_uv(f, zones[j], 0.78, 0.96)

    f_root = bm.faces.new(list(reversed(rings[0])))
    f_root.material_index = mat_idx
    f_root.smooth = False
    for lp in f_root.loops:
        lp[uv].uv = (0.25, 0.18)


def _add_snow_pine_tree(bm, uv, base_xy, height, max_rad, n_whorls, lean_xy, seed, mat_bark=0, mat_bough=1):
    rng = np.random.default_rng(seed)
    r_bot = 0.44 * (height / 24.0)
    r_top = 0.09 * (height / 24.0)
    _add_gnarled_trunk(bm, uv, base_xy, height, r_bot, r_top, lean_xy, rng, mat_idx=mat_bark)

    # Dense overlapping alpine spruce whorls sweeping from low snow skirt (12% height) to 93% crown!
    z_start = height * 0.12
    z_end = height * 0.93
    golden_ang = 2.39996323
    ang_base = float(rng.uniform(0.0, math.tau))

    for wi in range(n_whorls):
        t = wi / float(max(1, n_whorls - 1))
        z_w = z_start + (z_end - z_start) * (t ** 0.94)
        fz = z_w / height
        trunk_cx = base_xy[0] + lean_xy[0] * (fz ** 1.35)
        trunk_cy = base_xy[1] + lean_xy[1] * (fz ** 1.35)

        # Full lush conical-organic spruce silhouette with natural irregularity (zero bare gaps!)
        env = math.sin(min(1.0, (t + 0.18) * 0.85) * math.pi * 0.5)
        rad_t = max_rad * ((1.0 - t) ** 0.80) * (0.86 + 0.22 * env) + 0.65
        n_boughs = 7 if t < 0.34 else (6 if t < 0.70 else 5)
        whorl_rot = ang_base + wi * golden_ang

        for bi in range(n_boughs):
            a = whorl_rot + (math.tau * bi) / float(n_boughs) + float(rng.uniform(-0.22, 0.22))
            b_len = rad_t * float(rng.uniform(0.84, 1.18))
            b_wid = max(1.05, b_len * float(rng.uniform(0.86, 1.12)))
            b_thk = max(0.42, (0.96 - 0.46 * t) * (height / 24.0))
            b_droop = b_len * (0.46 - 0.16 * t) * float(rng.uniform(0.86, 1.14))
            b_lift = b_len * 0.09
            z_jit = z_w + float(rng.uniform(-0.30, 0.30)) * (1.0 - 0.4 * t)
            # Keep lowest bough undersides cleanly above Z = 0.25m so trunks remain solidly grounded at Z = 0.000!
            max_droop = max(0.35, z_jit - b_thk * 0.95 - 0.28)
            b_droop = min(b_droop, max_droop)
            org = Vector((trunk_cx, trunk_cy, z_jit))
            _add_sculpted_snow_bough(bm, uv, org, a, b_len, b_wid, b_thk, b_droop, b_lift, mat_idx=mat_bough)

    # Sculpted snowy spruce crown leader tuft peaking cleanly at exact tree `height`!
    cx_top = base_xy[0] + lean_xy[0]
    cy_top = base_xy[1] + lean_xy[1]
    z_crown_base = height * 0.90
    for k in range(4):
        a = ang_base + k * (math.tau / 4.0)
        _add_sculpted_snow_bough(
            bm, uv,
            Vector((cx_top, cy_top, z_crown_base + 0.30 * k)),
            a, 1.25 * (height / 24.0), 1.10 * (height / 24.0), 0.45 * (height / 24.0),
            0.36, 0.14, mat_idx=mat_bough,
        )
    lead_r = 0.66 * (height / 24.0)
    lead_pts = [
        (cx_top + math.cos(a) * lead_r, cy_top + math.sin(a) * lead_r, z_crown_base + 0.72)
        for a in [i * math.tau / 6.0 for i in range(6)]
    ]
    v_ring = [bm.verts.new(Vector(p)) for p in lead_pts]
    v_apex = bm.verts.new(Vector((cx_top, cy_top, height)))
    for i in range(6):
        f = bm.faces.new((v_ring[i], v_ring[(i + 1) % 6], v_apex))
        f.material_index = mat_bough
        f.smooth = True
        f.loops[0][uv].uv = (0.2, 0.65)
        f.loops[1][uv].uv = (0.8, 0.65)
        f.loops[2][uv].uv = (0.5, 0.95)
    f_bot = bm.faces.new(list(reversed(v_ring)))
    f_bot.material_index = mat_bough
    for lp in f_bot.loops:
        lp[uv].uv = (0.25, 0.20)


def build_snow_pine(repo_root, tmp_dir):
    """
    Natural 3-tree staggered alpine spruce/pine cluster (~24m tall, grounded at Z=0.0):
      - 3 trees: 24.0m (hero), 20.8m (mid), 16.2m (sapling-mid)
      - 24-segment gnarled trunks + 7-9 tiered overlapping snow-blanketed pine bough whorls
      - ZERO primitive smooth cones!
      - Target ~3,800 - 4,900 tris, 1 merged mesh, 2 materials (Bark + Snow-Dusted Pine Boughs)
    """
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_snow_pine")
    tp = generate_snow_pine_textures(tex_dir)

    mats = [
        make_pbr_mat("Mat_SnowPine_Bark", tp["bark_alb"], tp["bark_nrm"], tp["bark_orm"], nrm_strength=1.20),
        make_pbr_mat("Mat_SnowPine_Boughs", tp["bough_alb"], tp["bough_nrm"], tp["bough_orm"], nrm_strength=1.18),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # 3 staggered natural alpine spruce trees in one cohesive dense boreal cluster!
    _add_snow_pine_tree(bm, uv, (0.35, -0.55), 24.0, 4.35, 9, (0.42, -0.28), seed=7701)
    _add_snow_pine_tree(bm, uv, (-2.65, 1.75), 20.8, 3.80, 8, (-0.50, 0.32), seed=7719)
    _add_snow_pine_tree(bm, uv, (2.55, 1.85), 16.2, 3.25, 7, (0.46, 0.36), seed=7737)

    ground_bmesh_to_z0(bm)
    obj = finalize_mesh_obj("Starkiller_Snow_Pine_Cluster", bm, mats, split_angle_deg=52.0)
    out_glb = os.path.join(repo_root, "assets", "env", "snow_pine.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 8. ASSET 5: EPISODE IX EXEGOL SITH CITADEL MONOLITH (~340m tall)
# ===========================================================================

def generate_exegol_citadel_textures(tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}

    # 1. Weathered Ancient Carved Fluted Obsidian-Basalt Monolith (2048)
    S = 2048
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    fb1 = _fbm_tileable(S, 8, 5, seed=8101)
    fb2 = _fbm_tileable(S, 40, 4, seed=8117)
    rg1 = _ridged_tileable(S, 10, 4, seed=8131)
    streaks = _make_vertical_streaks(S, freq_x=36, seed=8147)

    # Carved vertical Sith monolith flutes + jagged horizontal basalt strata fractures!
    flutes = np.power(np.abs(np.cos(xx * math.pi * 24.0)), 6.0) * 0.72
    strata = np.sin(yy * math.pi * 18.0 + fb1 * 2.6) * 0.5 + 0.5
    seam_h = (np.abs(((yy * 12.0) % 1.0) - 0.5) > 0.482).astype(np.float32) * 0.85
    h_mono = rg1 * 0.35 + strata * 0.25 - flutes * 0.45 - seam_h * 0.55 + (fb2 - 0.5) * 0.22

    # Dark storm-weathered Exegol obsidian-slate with crisp cold blue-grey architectural highlight contrast
    c_dk = np.array([0.095, 0.108, 0.132], dtype=np.float32)
    c_lt = np.array([0.215, 0.236, 0.275], dtype=np.float32)
    m_mix = np.clip(0.5 + (strata - 0.5) * 0.45 + (rg1 - 0.5) * 0.55 - flutes * 0.38, 0.0, 1.0)
    alb = c_dk[None, None, :] * (1.0 - m_mix[..., None]) + c_lt * m_mix[..., None]
    alb *= (1.0 - seam_h[..., None] * 0.46) * (1.0 - flutes[..., None] * 0.22)
    rain = np.clip((streaks * 0.6 + fb1 * 0.4 - 0.48) * 1.4, 0.0, 0.42)
    alb *= (1.0 - rain[..., None] * 0.28)

    nrm = _height_to_normal(h_mono, strength=4.2)
    orm = np.stack(
        [
            np.clip(1.0 - flutes * 0.38 - seam_h * 0.42 - rain * 0.18, 0.28, 1.0),
            np.clip(0.42 + (0.5 - rg1) * 0.24 + seam_h * 0.24 - rain * 0.14, 0.24, 0.88),
            np.clip(0.36 + (rg1 - 0.4) * 0.22 - seam_h * 0.18, 0.14, 0.64),
        ],
        axis=-1,
    )
    paths["mono_alb"] = os.path.join(tex_dir, "ex_mono_alb.jpg")
    paths["mono_nrm"] = os.path.join(tex_dir, "ex_mono_nrm.jpg")
    paths["mono_orm"] = os.path.join(tex_dir, "ex_mono_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 8, 185).astype(np.uint8), paths["mono_alb"], 90)
    _save_jpg(nrm, paths["mono_nrm"], 90)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), paths["mono_orm"], 88)

    # 2. Fractured Storm-Scorched Exegol Chasm Basalt Rock (1024)
    SC = 1024
    fb_c1 = _fbm_tileable(SC, 6, 5, seed=8201)
    rg_c = _ridged_tileable(SC, 10, 4, seed=8219)
    fb_c2 = _fbm_tileable(SC, 44, 3, seed=8231)
    h_cr = rg_c * 0.60 + fb_c1 * 0.25 + fb_c2 * 0.15
    c_cr_dk = np.array([0.055, 0.062, 0.078], dtype=np.float32)
    c_cr_lt = np.array([0.145, 0.162, 0.195], dtype=np.float32)
    calb = c_cr_dk[None, None, :] * (1.0 - h_cr[..., None]) + c_cr_lt * h_cr[..., None]
    cnrm = _height_to_normal(h_cr, strength=5.0)
    corm = np.stack(
        [
            np.clip(0.42 + h_cr * 0.58, 0.28, 1.0),
            np.clip(0.76 + (0.5 - rg_c) * 0.22, 0.58, 0.96),
            np.full((SC, SC), 0.14, dtype=np.float32),
        ],
        axis=-1,
    )
    paths["chasm_alb"] = os.path.join(tex_dir, "ex_chasm_alb.jpg")
    paths["chasm_nrm"] = os.path.join(tex_dir, "ex_chasm_nrm.jpg")
    paths["chasm_orm"] = os.path.join(tex_dir, "ex_chasm_orm.jpg")
    _save_jpg(np.clip(calb * 255.0, 6, 175).astype(np.uint8), paths["chasm_alb"], 90)
    _save_jpg(cnrm, paths["chasm_nrm"], 90)
    _save_jpg(np.clip(corm * 255.0, 0, 255).astype(np.uint8), paths["chasm_orm"], 88)

    # 3. Cold-Cyan Sith Lightning Energy Fissures (512)
    SE = 512
    ey, ex = np.mgrid[0:SE, 0:SE].astype(np.float32) / float(SE)
    en1 = _ridged_tileable(SE, 8, 4, seed=8301)
    vein = np.clip(np.power(en1, 2.2) * 1.35 + (1.0 - np.abs(ex - 0.5) * 2.0) * 0.45, 0.15, 1.0)
    cy_emi = np.stack(
        [
            np.clip(np.power(vein, 2.2) * 0.55, 0.0, 1.0),
            np.clip(vein * 0.92, 0.0, 1.0),
            np.clip(vein * 1.15, 0.0, 1.0),
        ],
        axis=-1,
    )
    cy_alb = cy_emi * 0.88
    paths["cyan_alb"] = os.path.join(tex_dir, "ex_cyan_alb.jpg")
    paths["cyan_emi"] = os.path.join(tex_dir, "ex_cyan_emi.jpg")
    _save_jpg(np.clip(cy_alb * 255.0, 0, 255).astype(np.uint8), paths["cyan_alb"], 90)
    _save_jpg(np.clip(cy_emi * 255.0, 0, 255).astype(np.uint8), paths["cyan_emi"], 90)

    # 4. Sith-Crimson Sanctum Energy Fissures & Core Runes (512)
    rn1 = _ridged_tileable(SE, 8, 4, seed=8401)
    rvein = np.clip(np.power(rn1, 2.0) * 1.25 + (1.0 - np.abs(ex - 0.5) * 2.0) * 0.40, 0.15, 1.0)
    cr_emi = np.stack(
        [
            np.clip(rvein * 1.15, 0.0, 1.0),
            np.clip(np.power(rvein, 2.4) * 0.24, 0.0, 1.0),
            np.clip(np.power(rvein, 2.8) * 0.16, 0.0, 1.0),
        ],
        axis=-1,
    )
    cr_alb = cr_emi * 0.82
    paths["crim_alb"] = os.path.join(tex_dir, "ex_crim_alb.jpg")
    paths["crim_emi"] = os.path.join(tex_dir, "ex_crim_emi.jpg")
    _save_jpg(np.clip(cr_alb * 255.0, 0, 255).astype(np.uint8), paths["crim_alb"], 90)
    _save_jpg(np.clip(cr_emi * 255.0, 0, 255).astype(np.uint8), paths["crim_emi"], 90)

    return paths


def build_exegol_citadel(repo_root, tmp_dir):
    """
    Episode IX Exegol Sith Citadel Monolith (~340m tall, pedestal grounded at Z=0.0):
      - Carved circular fractured Sith lightning-chasm pedestal ring (diam ~230m) at Z=0.0
      - 8 sharp beveled perimeter Sith lightning-rod obelisks ringing the chasm
      - Colossal floating inverted stepped obsidian pyramid / truncated monolith hovering
        cleanly in midair (under-apex at Z=50m -> ~32m clear hover gap above central dais!)
      - Deeply carved fluted vertical monolith ribs, jagged basalt strata & cold-cyan + Sith-crimson fissures!
    """
    clear_scene()
    tex_dir = os.path.join(tmp_dir, "tex_exegol_citadel")
    tp = generate_exegol_citadel_textures(tex_dir)

    MAT_MONO = 0
    MAT_CHASM = 1
    MAT_CYAN = 2
    MAT_CRIM = 3

    mats = [
        make_pbr_mat("Mat_Exegol_ObsidianMonolith", tp["mono_alb"], tp["mono_nrm"], tp["mono_orm"], nrm_strength=1.28),
        make_pbr_mat("Mat_Exegol_ChasmRock", tp["chasm_alb"], tp["chasm_nrm"], tp["chasm_orm"], nrm_strength=1.35),
        make_pbr_mat("Mat_Exegol_CyanFissure", tp["cyan_alb"], emi_path=tp["cyan_emi"], metallic=0.18, roughness=0.26, emi_str=4.5),
        make_pbr_mat("Mat_Exegol_CrimsonRunes", tp["crim_alb"], emi_path=tp["crim_emi"], metallic=0.18, roughness=0.28, emi_str=3.8),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # -----------------------------------------------------------------------
    # 1. CIRCULAR FRACTURED SITH LIGHTNING-CHASM PEDESTAL RING (Z = 0.0 .. 34m)
    # -----------------------------------------------------------------------
    # Sunken dark ceremonial chasm basin floor grounded cleanly at Z = 0.0
    add_lathe(
        bm, uv,
        [(116.0, 0.0), (112.0, 4.0), (88.0, 5.5), (72.0, 2.8), (28.0, 2.2)],
        segs=32, mat_idx=MAT_CHASM, cap_bot=True, cap_top=True, u_rep=6.0, v_scale=0.025,
    )

    # Sculpted jagged outer chasm crater rim (32 segments with organic fractured height & radial displacement!)
    n_seg = 32
    rim_rings = []
    # 4 cross-sectional rings forming a hollowed annular fractured rock rim around the central chasm pit
    rim_prof = [
        (72.0, 2.0, 0.0),    # inner pit base
        (78.0, 22.0, 1.0),   # inner sheer chasm lip
        (96.0, 26.5, 1.2),   # fractured ceremonial rim plateau
        (118.0, 0.0, 0.4),   # outer skirt grounded cleanly at Z=0.0
    ]
    for r_base, z_base, jag_amp in rim_prof:
        ring = []
        for s in range(n_seg):
            a = (math.tau * s) / float(n_seg)
            # Deterministic angular fracture profile (peaks near 8 obelisk bearings, dipped at 4 causeways)
            jag_z = jag_amp * (4.2 * math.sin(a * 4.0 + 0.4) + 2.8 * math.cos(a * 7.0) + 1.8 * math.sin(a * 11.0))
            jag_r = jag_amp * (4.5 * math.cos(a * 8.0) + 2.5 * math.sin(a * 5.0))
            z_fin = max(0.0, z_base + jag_z) if z_base > 0.5 else 0.0
            r_fin = r_base + jag_r
            ring.append(bm.verts.new(Vector((math.cos(a) * r_fin, math.sin(a) * r_fin, z_fin))))
        rim_rings.append(ring)

    rim_faces = []
    for i in range(len(rim_rings) - 1):
        r0 = rim_rings[i]
        r1 = rim_rings[i + 1]
        for s in range(n_seg):
            sn = (s + 1) % n_seg
            f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            f.material_index = MAT_CHASM
            f.smooth = True
            rim_faces.append(f)
    _apply_local_box_uv(rim_faces, uv, Matrix.Identity(4), uv_scale=0.022)

    # Central Stepped Sith Throne Elevator Pedestal Dais rising in the heart of the chasm (Z = 0.0 .. 18m)
    dais_oct1 = add_chamfered_ring_poly(26.0, 26.0, 9.0)
    dais_oct2 = add_chamfered_ring_poly(18.0, 18.0, 6.2)
    dais_oct3 = add_chamfered_ring_poly(11.5, 11.5, 4.0)
    add_prism_extrude(bm, uv, MAT_MONO, dais_oct1, 0.0, 7.5, bevel_w=0.45, uv_scale=0.03)
    add_prism_extrude(bm, uv, MAT_MONO, dais_oct2, 7.2, 13.5, bevel_w=0.35, uv_scale=0.03)
    add_prism_extrude(bm, uv, MAT_MONO, dais_oct3, 13.2, 17.8, bevel_w=0.25, uv_scale=0.035)
    # Glowing central Sith-crimson & cyan levitation focusing rings atop the dais (directly beneath floating apex!)
    add_lathe(bm, uv, [(7.2, 17.6), (8.4, 18.2), (6.0, 18.4), (5.0, 17.8)], segs=24, mat_idx=MAT_CYAN)
    add_lathe(bm, uv, [(3.6, 17.8), (3.8, 18.5), (0.6, 18.5)], segs=24, mat_idx=MAT_CRIM)

    # 8 Radial Glowing Cold-Cyan & Sith-Crimson Energy Fissures radiating across the chasm floor + 4 ceremonial stone causeways
    for k in range(8):
        a = math.radians(k * 45.0)
        xf_r = Matrix.Rotation(a, 4, "Z")
        mat_fis = MAT_CYAN if (k % 2 == 0) else MAT_CRIM
        add_beveled_box(bm, uv, (52.0, 2.2, 1.4), xf_r @ Matrix.Translation((48.0, 0.0, 3.2)), mat_idx=mat_fis, bevel_w=0.08)
        if k % 2 == 0:
            # Ancient stepped Sith ceremonial stone causeway ribs bridging outward from chasm rim
            add_tapered_box(bm, uv, (46.0, 14.0), (42.0, 10.5), 0.0, 12.0,
                            xf_r @ Matrix.Translation((106.0, 0.0, 0.0)), mat_idx=MAT_MONO, bevel_w=0.45)

    # -----------------------------------------------------------------------
    # 2. 8 SHARP PERIMETER SITH LIGHTNING-ROD OBELISKS (grounded at Z = 0.0)
    # -----------------------------------------------------------------------
    for k in range(8):
        a = math.radians(k * 45.0 + 22.5)
        is_primary = (k % 2 == 0)
        r_ob = 96.0 if is_primary else 102.0
        h_ob = 96.0 if is_primary else 66.0
        w_ob = 16.0 if is_primary else 11.5
        ox, oy = math.cos(a) * r_ob, math.sin(a) * r_ob
        # Lean dramatically inward toward the hovering monolith!
        tilt_rad = math.radians(-8.5 if is_primary else -6.0)
        xf_ob = Matrix.Translation((ox, oy, 0.0)) @ Matrix.Rotation(a, 4, "Z")
        # Grounded heavy basalt-obsidian socket plinth (Z = 0.0 .. 18m)
        add_tapered_box(bm, uv, (w_ob * 1.45, w_ob * 1.35), (w_ob * 1.08, w_ob * 1.02), 0.0, 18.0,
                        xf_ob, mat_idx=MAT_CHASM, bevel_w=0.55)
        # Tall razor-tapered leaning Sith lightning-rod shaft
        xf_sh = xf_ob @ Matrix.Translation((0.0, 0.0, 14.0)) @ Matrix.Rotation(tilt_rad, 4, "Y")
        add_tapered_box(bm, uv, (w_ob * 0.96, w_ob * 0.88), (w_ob * 0.24, w_ob * 0.28), 0.0, h_ob - 14.0,
                        xf_sh, mat_idx=MAT_MONO, bevel_w=0.35, uv_scale=0.025)
        # Twin razor-forked lightning conductor horns crowning each primary obelisk!
        if is_primary:
            for ys in (-1.0, 1.0):
                add_tapered_box(bm, uv, (3.2, 2.8), (0.85, 0.95), h_ob - 24.0, h_ob + 4.0,
                                xf_sh @ Matrix.Translation((0.0, ys * 2.8, 0.0)), mat_idx=MAT_MONO, bevel_w=0.14)
        # Vertical glowing cold-cyan lightning channel inset on the inner face facing the floating monolith!
        add_beveled_box(bm, uv, (1.4, 1.8, (h_ob - 24.0) * 0.78),
                        xf_sh @ Matrix.Translation((-w_ob * 0.34, 0.0, (h_ob - 24.0) * 0.50)),
                        mat_idx=MAT_CYAN, bevel_w=0.06)

    # -----------------------------------------------------------------------
    # 3. COLOSSAL FLOATING INVERTED STEPPED OBSIDIAN PYRAMID MONOLITH (Z=64..340m)
    #    ZERO ground columns! Unmistakable ~46m clear levitation void above central dais (Z=18..64m)!
    # -----------------------------------------------------------------------
    # 7 dramatic expanding stepped megalithic tiers from fractured under-apex (Z=64m, r=20m)
    # up to colossal looming inverted plateau crown (Z=340.0m, r=112m -> ~224m wide Ep. IX monolith!)
    # Format: (z_bot, z_top, rx_bot, rx_top, chamfer_frac, rib_count)
    tiers = [
        (64.0, 96.0, 20.0, 36.0, 0.24, 4),
        (95.0, 132.0, 34.5, 54.0, 0.22, 6),
        (131.0, 172.0, 52.0, 71.0, 0.20, 8),
        (171.0, 214.0, 69.0, 86.0, 0.18, 10),
        (213.0, 256.0, 84.0, 98.0, 0.16, 10),
        (255.0, 298.0, 96.0, 107.0, 0.15, 12),
        (297.0, 336.0, 105.0, 112.0, 0.14, 12),
    ]

    for ti, (z0, z1, r0, r1, cf, n_ribs) in enumerate(tiers):
        # Main inverted chamfered octagonal-square monolithic core frustum
        p_bot = add_chamfered_ring_poly(r0, r0, r0 * cf)
        p_top = add_chamfered_ring_poly(r1, r1, r1 * cf)
        add_lofted_solid(
            bm, uv,
            [[(x, y, z0) for (x, y) in p_bot], [(x, y, z1) for (x, y) in p_top]],
            mat_idx=MAT_MONO, uv_scale=0.015, cap_bot=(ti == 0), cap_top=(ti == len(tiers) - 1),
        )
        # Stepped overhanging weathered horizontal stone strata cornice band at top of each tier!
        r_lip = r1 + 3.2
        p_lip_lo = add_chamfered_ring_poly(r1 + 0.5, r1 + 0.5, (r1 + 0.5) * cf)
        p_lip_hi = add_chamfered_ring_poly(r_lip, r_lip, r_lip * cf)
        add_lofted_solid(
            bm, uv,
            [[(x, y, z1 - 5.6) for (x, y) in p_lip_lo],
             [(x, y, z1 - 1.0) for (x, y) in p_lip_hi],
             [(x, y, z1 + 0.6) for (x, y) in p_top]],
            mat_idx=MAT_MONO, uv_scale=0.017, cap_bot=False, cap_top=False,
        )

        # CARVED FLUTED VERTICAL MONOLITH RIBS + CENTRAL RECESSED SITH TEMPLE CLEFT on all 4 faces!
        dz_t = z1 - z0
        dr_t = r1 - r0
        slope_ang = math.atan2(dr_t, dz_t)
        rib_len = math.hypot(dr_t, dz_t) * 1.01
        r_mid = 0.5 * (r0 + r1)
        z_mid = 0.5 * (z0 + z1)
        face_span = r_mid * (1.0 - cf) * 1.74

        for side_idx in range(4):
            a_side = math.radians(side_idx * 90.0)
            rot_side = Matrix.Rotation(a_side, 4, "Z")
            # Carved central vertical recessed Sith temple lightning fissure on lower 4 tiers
            if ti < 4:
                xf_cf = (
                    rot_side
                    @ Matrix.Translation((r_mid + 1.4, 0.0, z_mid))
                    @ Matrix.Rotation(slope_ang, 4, "Y")
                )
                add_beveled_box(bm, uv, (1.8, 2.4, rib_len * 0.90), xf_cf, mat_idx=MAT_CYAN, bevel_w=0.08)
            for ri in range(n_ribs):
                frac = (ri / float(max(1, n_ribs - 1))) - 0.5 if n_ribs > 1 else 0.0
                # Leave central vertical cleft open & flank it with colossal projecting pylon jamb ribs!
                if abs(frac) < 0.06:
                    continue
                is_jamb = abs(frac) < 0.16
                is_heavy = is_jamb or (ri % 2 == 0)
                rib_w = (face_span / max(2.0, n_ribs * 1.50)) * (1.35 if is_jamb else (1.12 if is_heavy else 0.76))
                rib_d = (7.4 if is_jamb else (5.0 if is_heavy else 3.2)) * (0.74 + 0.07 * ti)
                off_y = frac * face_span
                xf_rib = (
                    rot_side
                    @ Matrix.Translation((r_mid + rib_d * 0.26, off_y, z_mid))
                    @ Matrix.Rotation(slope_ang, 4, "Y")
                )
                add_beveled_box(bm, uv, (rib_d, rib_w, rib_len), xf_rib, mat_idx=MAT_MONO, bevel_w=0.38, uv_scale=0.020)

        # Massive Chamfered Corner Buttress Ribs + Glowing Energy Fissure Veins on lower 4 tiers!
        for c_idx in range(4):
            a_cor = math.radians(c_idx * 90.0 + 45.0)
            r_cor = r_mid * (1.4142 * (1.0 - cf * 0.5))
            xf_cor = (
                Matrix.Rotation(a_cor, 4, "Z")
                @ Matrix.Translation((r_cor, 0.0, z_mid))
                @ Matrix.Rotation(slope_ang * 1.25, 4, "Y")
            )
            add_beveled_box(bm, uv, (8.0, 9.4 + ti * 0.9, rib_len * 1.02), xf_cor, mat_idx=MAT_MONO, bevel_w=0.55)
            if ti < 4:
                fis_mat = MAT_CYAN if (ti % 2 == 0) else MAT_CRIM
                xf_fis = (
                    Matrix.Rotation(a_cor, 4, "Z")
                    @ Matrix.Translation((r_cor + 3.2, 0.0, z_mid))
                    @ Matrix.Rotation(slope_ang * 1.25, 4, "Y")
                )
                add_beveled_box(bm, uv, (1.8, 2.5, rib_len * 0.86), xf_fis, mat_idx=fis_mat, bevel_w=0.08)

    # -----------------------------------------------------------------------
    # 4. UNDER-APEX LEVITATION CONDUIT VAULT & FRACTURED STALACTITE TEETH (Z=56..70m)
    # -----------------------------------------------------------------------
    add_lathe(
        bm, uv,
        [(18.5, 64.8), (16.0, 60.5), (11.5, 59.0), (7.0, 61.2)],
        segs=24, mat_idx=MAT_MONO, cap_bot=False, cap_top=False,
    )
    add_lathe(
        bm, uv,
        [(13.0, 60.5), (11.2, 58.6), (4.8, 58.6), (2.0, 60.8)],
        segs=24, mat_idx=MAT_CYAN, cap_bot=True, cap_top=False,
    )
    add_lathe(
        bm, uv,
        [(19.8, 66.2), (19.8, 63.6)],
        segs=24, mat_idx=MAT_CRIM, cap_bot=False, cap_top=False,
    )
    for k in range(8):
        a = math.radians(k * 45.0)
        r_st = 18.2 if (k % 2 == 0) else 14.8
        z_tip = 56.0 if (k % 2 == 0) else 58.5
        xf_st = Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((r_st, 0.0, 0.0))
        add_tapered_box(bm, uv, (2.4, 2.8), (7.0, 7.8), z_tip, 70.0, xf_st, mat_idx=MAT_MONO, bevel_w=0.28)

    # -----------------------------------------------------------------------
    # 5. MONUMENTAL CROWN PLATEAU PARAPETS & SANCTUM FISSURE (Z = 335 .. 340.0m)
    # -----------------------------------------------------------------------
    for side_idx in range(4):
        rot_s = Matrix.Rotation(math.radians(side_idx * 90.0), 4, "Z")
        for ys in (-54.0, 54.0):
            add_beveled_box(bm, uv, (14.0, 68.0, 5.4), rot_s @ Matrix.Translation((102.0, ys, 337.3)),
                            mat_idx=MAT_MONO, bevel_w=0.55)
        add_tapered_box(bm, uv, (24.0, 24.0), (18.0, 18.0), 334.0, 340.0,
                        rot_s @ Matrix.Translation((94.0, 94.0, 0.0)), mat_idx=MAT_MONO, bevel_w=0.60)
    add_beveled_box(bm, uv, (48.0, 4.0, 1.4), Matrix.Translation((0.0, 0.0, 336.3)), mat_idx=MAT_CRIM, bevel_w=0.10)
    add_beveled_box(bm, uv, (4.0, 48.0, 1.4), Matrix.Translation((0.0, 0.0, 336.3)), mat_idx=MAT_CRIM, bevel_w=0.10)

    ground_bmesh_to_z0(bm)
    obj = finalize_mesh_obj("Exegol_Sith_Citadel", bm, mats, split_angle_deg=34.0)
    out_glb = os.path.join(repo_root, "assets", "env", "exegol_citadel.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 9. 6-PANEL BLENDER 5.3 EEVEE STUDIO VERIFICATION CONTACT SHEET RENDERER
# ===========================================================================

def _setup_studio_lighting(theme="neutral", ground_size=1200.0):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"

    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")

    if theme == "mustafar":
        scene.view_settings.exposure = 0.25
        if bg:
            bg.inputs["Color"].default_value = (0.18, 0.11, 0.09, 1.0)
            bg.inputs["Strength"].default_value = 0.85
        g_col = (0.16, 0.08, 0.06, 1.0)
        lights = [
            ("Key", (48, 0, 134), 3.6, (1.00, 0.84, 0.68)),
            ("Fill", (65, 0, -45), 1.4, (0.95, 0.54, 0.34)),
            ("Rim", (112, 0, 22), 1.7, (1.00, 0.70, 0.42)),
        ]
    elif theme == "starkiller":
        scene.view_settings.exposure = 0.22
        if bg:
            bg.inputs["Color"].default_value = (0.28, 0.34, 0.44, 1.0)
            bg.inputs["Strength"].default_value = 0.95
        g_col = (0.64, 0.70, 0.78, 1.0)
        lights = [
            ("Key", (46, 0, 138), 3.5, (1.00, 0.96, 0.92)),
            ("Fill", (64, 0, -48), 1.5, (0.72, 0.84, 1.00)),
            ("Rim", (115, 0, 24), 1.4, (1.00, 0.88, 0.78)),
        ]
    elif theme == "exegol":
        scene.view_settings.exposure = 0.32
        if bg:
            bg.inputs["Color"].default_value = (0.11, 0.14, 0.20, 1.0)
            bg.inputs["Strength"].default_value = 0.92
        g_col = (0.10, 0.12, 0.16, 1.0)
        lights = [
            ("Key", (44, 0, 132), 3.4, (0.78, 0.90, 1.00)),
            ("Fill", (66, 0, -52), 1.6, (0.58, 0.76, 1.00)),
            ("Rim", (116, 0, 20), 1.8, (0.82, 0.94, 1.00)),
        ]
    else:
        scene.view_settings.exposure = 0.25
        if bg:
            bg.inputs["Color"].default_value = (0.28, 0.28, 0.30, 1.0)
            bg.inputs["Strength"].default_value = 0.90
        g_col = (0.28, 0.28, 0.30, 1.0)
        lights = [
            ("Key", (48, 0, 132), 3.5, (1.00, 0.96, 0.90)),
            ("Fill", (65, 0, -45), 1.4, (0.78, 0.86, 1.00)),
            ("Rim", (116, 0, 22), 1.4, (1.00, 0.90, 0.80)),
        ]

    for lname, rot_deg, energy, col in lights:
        ldata = bpy.data.lights.new(lname, type="SUN")
        ldata.energy = energy
        ldata.color = col
        ldata.angle = math.radians(2.8)
        lobj = bpy.data.objects.new(lname, ldata)
        lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lobj)

    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=ground_size)
    for v in bm.verts:
        v.co.z = -0.02
    me = bpy.data.meshes.new("StudioGroundMesh")
    bm.to_mesh(me)
    bm.free()
    mat_g = bpy.data.materials.new("StudioGroundMat")
    mat_g.use_nodes = True
    bsdf = mat_g.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = g_col
    bsdf.inputs["Roughness"].default_value = 0.90
    me.materials.append(mat_g)
    gobj = bpy.data.objects.new("StudioGround", me)
    bpy.context.collection.objects.link(gobj)


def _render_single_view(glb_path, out_png, cam_pos, target, lens, res_xy, theme, ground_size=1200.0):
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=glb_path)
    _setup_studio_lighting(theme=theme, ground_size=ground_size)

    scene = bpy.context.scene
    scene.render.resolution_x = res_xy[0]
    scene.render.resolution_y = res_xy[1]
    scene.render.resolution_percentage = 100

    cam_d = bpy.data.cameras.new("StudioCam")
    cam_d.clip_start = 0.25
    cam_d.clip_end = 6000.0
    cam_d.lens = lens
    cam_o = bpy.data.objects.new("StudioCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o

    cam_o.location = Vector(cam_pos)
    cam_o.rotation_euler = (Vector(target) - Vector(cam_pos)).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)


def render_studio_contact_sheet(all_stats, studio_out, tmp_dir):
    os.makedirs(tmp_dir, exist_ok=True)
    os.makedirs(os.path.dirname(studio_out), exist_ok=True)

    by_name = {s["name"]: s for s in all_stats}
    tile_w, tile_h = 900, 700

    # Panels 1..5: Full hero studio shots of all 5 re-imported GLB landmarks!
    hero_specs = [
        (
            "mustafar_mining_complex.glb",
            "1. MUSTAFAR MINING COMPLEX (Ep. III Klegger Corp)",
            (185.0, -345.0, 175.0),
            (2.0, 0.0, 78.0),
            40.0,
            "mustafar",
            1400.0,
        ),
        (
            "mustafar_vader_castle.glb",
            "2. FORTRESS VADER (Rogue One Tuning-Fork Horns & Lava Arch)",
            (135.0, -415.0, 152.0),
            (0.0, 0.0, 128.0),
            38.0,
            "mustafar",
            1200.0,
        ),
        (
            "starkiller_oscillator.glb",
            "3. STARKILLER THERMAL OSCILLATOR (Ep. VII Trench Bastion)",
            (210.0, -455.0, 215.0),
            (0.0, 0.0, 60.0),
            40.0,
            "starkiller",
            1600.0,
        ),
        (
            "snow_pine.glb",
            "4. SNOW-LADEN ALPINE PINE CLUSTER (3 Staggered Spruces)",
            (25.5, -38.0, 17.5),
            (0.0, 0.6, 11.8),
            42.0,
            "starkiller",
            260.0,
        ),
        (
            "exegol_citadel.glb",
            "5. EXEGOL SITH CITADEL (Ep. IX Floating Inverted Monolith)",
            (310.0, -520.0, 128.0),
            (0.0, 0.0, 174.0),
            36.0,
            "exegol",
            1800.0,
        ),
    ]

    rendered_panels = []
    for idx, (fname, title, cpos, tgt, lens, theme, gsz) in enumerate(hero_specs):
        st = by_name[fname]
        png_p = os.path.join(tmp_dir, f"panel_{idx}.png")
        _render_single_view(st["path"], png_p, cpos, tgt, lens, (tile_w, tile_h), theme, ground_size=gsz)
        lbl = f"{title}  [{st['tris']:,} tris | {st['size_kb']:.0f} KB | Y={st['bbox_min'][1]:.1f}..{st['bbox_max'][1]:.1f}m]"
        rendered_panels.append((lbl, png_p))

    # Panel 6: 2x2 High-Detail Close-Up Inspection Quad across the landmarks!
    cu_w, cu_h = tile_w // 2, (tile_h - 28) // 2
    closeup_specs = [
        (
            "mustafar_mining_complex.glb",
            "A. Mustafar Collector Arm, Buckets & Spire",
            (118.0, -162.0, 128.0),
            (32.0, -2.0, 96.0),
            42.0,
            "mustafar",
            1200.0,
        ),
        (
            "starkiller_oscillator.glb",
            "B. Oscillator Reactor Drum, Pipes & Trench Bay",
            (120.0, -248.0, 118.0),
            (12.0, -36.0, 74.0),
            42.0,
            "starkiller",
            1400.0,
        ),
        (
            "snow_pine.glb",
            "C. Snow-Blanketed Boughs & Pine Undersides",
            (10.0, -14.2, 8.8),
            (0.2, 0.5, 8.4),
            46.0,
            "starkiller",
            200.0,
        ),
        (
            "exegol_citadel.glb",
            "D. Exegol Hovering Apex, Cyan Fissures & Obelisks",
            (132.0, -212.0, 52.0),
            (0.0, 0.0, 62.0),
            40.0,
            "exegol",
            1400.0,
        ),
    ]

    cu_panel = Image.new("RGB", (tile_w, tile_h - 28), (18, 18, 20))
    cu_draw = ImageDraw.Draw(cu_panel)
    try:
        font_hdr = ImageFont.truetype("arial.ttf", 21)
        font_lbl = ImageFont.truetype("arial.ttf", 15)
        font_sm = ImageFont.truetype("arial.ttf", 13)
    except Exception:
        font_hdr = ImageFont.load_default()
        font_lbl = ImageFont.load_default()
        font_sm = ImageFont.load_default()

    for ci, (fname, clbl, cpos, tgt, lens, theme, gsz) in enumerate(closeup_specs):
        st = by_name[fname]
        cpng = os.path.join(tmp_dir, f"closeup_{ci}.png")
        _render_single_view(st["path"], cpng, cpos, tgt, lens, (cu_w, cu_h), theme, ground_size=gsz)
        cim = Image.open(cpng).convert("RGB").resize((cu_w, cu_h), Image.LANCZOS)
        cx0 = (ci % 2) * cu_w
        cy0 = (ci // 2) * cu_h
        cu_panel.paste(cim, (cx0, cy0))
        cu_draw.rectangle([cx0, cy0 + cu_h - 22, cx0 + cu_w, cy0 + cu_h], fill=(14, 15, 18))
        cu_draw.text((cx0 + 8, cy0 + cu_h - 19), clbl, fill=(238, 224, 198), font=font_sm)
        cu_draw.rectangle([cx0, cy0, cx0 + cu_w - 1, cy0 + cu_h - 1], outline=(72, 68, 62), width=1)

    cu_full_png = os.path.join(tmp_dir, "panel_5_closeups.png")
    cu_panel.save(cu_full_png, format="PNG")
    rendered_panels.append(("6. CLOSE-UP DETAIL INSPECTION (Mustafar Arm, Oscillator Reactor, Snow Pine, Exegol Apex)", cu_full_png))

    # Assemble 3x2 Contact Sheet
    cols, rows = 3, 2
    hdr_h = 44
    sheet = Image.new("RGB", (tile_w * cols, tile_h * rows + hdr_h), (16, 16, 18))
    draw = ImageDraw.Draw(sheet)

    tot_tris = sum(s["tris"] for s in all_stats)
    tot_kb = sum(s["size_kb"] for s in all_stats)
    hdr_txt = (
        f"OMEGA SQUADRONS v0.23.3 AAA LANDMARKS: MUSTAFAR, STARKILLER BASE & EXEGOL  |  "
        f"5 Film-Reference GLBs  |  Total {tot_tris:,} tris  |  {tot_kb / 1024.0:.2f} MB packed PBR"
    )
    draw.rectangle([0, 0, sheet.width, hdr_h], fill=(22, 20, 22))
    draw.text((16, 10), hdr_txt, fill=(248, 226, 188), font=font_hdr)

    for idx, (lbl, png_p) in enumerate(rendered_panels):
        r = idx // cols
        c = idx % cols
        x0 = c * tile_w
        y0 = hdr_h + r * tile_h
        im = Image.open(png_p).convert("RGB")
        if idx == 5:
            sheet.paste(im, (x0, y0 + 28))
        else:
            im = im.resize((tile_w, tile_h - 28), Image.LANCZOS)
            sheet.paste(im, (x0, y0 + 28))
        draw.rectangle([x0, y0, x0 + tile_w, y0 + 28], fill=(20, 19, 22))
        draw.text((x0 + 10, y0 + 5), lbl, fill=(242, 222, 186), font=font_lbl)
        draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + tile_h - 1], outline=(78, 70, 62), width=2)

    sheet.save(studio_out, format="PNG", optimize=True)
    print(f"RENDERED 6-PANEL STUDIO SHEET: {studio_out} ({sheet.width}x{sheet.height})")


def main():
    repo_root, studio_out, skip_render, only_assets = parse_args()
    tmp_dir = os.path.join(repo_root, "tools", "_tmp_v0233_landmarks")
    os.makedirs(tmp_dir, exist_ok=True)

    builders = [
        ("mustafar_mining_complex", build_mustafar_mining_complex),
        ("mustafar_vader_castle", build_mustafar_vader_castle),
        ("starkiller_oscillator", build_starkiller_oscillator),
        ("snow_pine", build_snow_pine),
        ("exegol_citadel", build_exegol_citadel),
    ]

    all_stats = []
    for key, fn in builders:
        if only_assets is not None and key not in only_assets:
            glb_p = os.path.join(repo_root, "assets", "env", f"{key}.glb")
            if os.path.isfile(glb_p):
                with open(glb_p, "rb") as f:
                    f.read(12)
                    jlen, _ = struct.unpack("<II", f.read(8))
                    gltf = json.loads(f.read(jlen).decode("utf-8"))
                acc = gltf.get("accessors", [])
                gmin = [1e9, 1e9, 1e9]
                gmax = [-1e9, -1e9, -1e9]
                tris = 0
                for m in gltf.get("meshes", []):
                    for pr in m.get("primitives", []):
                        tris += acc[pr["indices"]]["count"] // 3 if "indices" in pr else acc[pr["attributes"]["POSITION"]]["count"] // 3
                        pa = acc[pr["attributes"]["POSITION"]]
                        for k in range(3):
                            gmin[k] = min(gmin[k], pa["min"][k])
                            gmax[k] = max(gmax[k], pa["max"][k])
                all_stats.append({
                    "name": f"{key}.glb",
                    "path": glb_p,
                    "meshes": len(gltf.get("meshes", [])),
                    "primitives": sum(len(m.get("primitives", [])) for m in gltf.get("meshes", [])),
                    "tris": tris,
                    "images": len(gltf.get("images", [])),
                    "size_kb": round(os.path.getsize(glb_p) / 1024.0, 1),
                    "bbox_min": [round(v, 3) for v in gmin],
                    "bbox_max": [round(v, 3) for v in gmax],
                    "bbox_size": [round(gmax[k] - gmin[k], 3) for k in range(3)],
                })
            continue
        st = fn(repo_root, tmp_dir)
        all_stats.append(st)

    if not skip_render and len(all_stats) == 5:
        render_studio_contact_sheet(all_stats, studio_out, os.path.join(tmp_dir, "renders"))

    summary_json = os.path.splitext(studio_out)[0] + "_stats.json"
    os.makedirs(os.path.dirname(summary_json), exist_ok=True)
    with open(summary_json, "w", encoding="utf-8") as f:
        json.dump(all_stats, f, indent=2)

    if os.path.isdir(tmp_dir):
        shutil.rmtree(tmp_dir, ignore_errors=True)
    print("MUSTAFAR_STARKILLER_EXEGOL_V0233_OK")


if __name__ == "__main__":
    main()
