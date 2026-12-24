#!/usr/bin/env python3
"""
Build 8 Film-Reference AAA Planetary Landmark & War-Machine GLB Assets for Omega Squadrons v0.24.0.

Exports 8 self-contained Y-up glTF 2.0 GLBs with packed 2K/1K procedural PBR textures
(Albedo, Normal, ORM, Emissive) into assets/env/:
  1. tatooine_canyon_arch.glb        (~16-20k tris, Ep. IV Beggar's Canyon Needle's Eye, Y=-5m skirt)
  2. tatooine_sandcrawler.glb        (~18-24k tris, Ep. IV Jawa Sandcrawler, Y=-2m track sink)
  3. starkiller_trench_wall_aaa.glb  (~16-20k tris, Ep. VII First Order Trench Bastion & Turbolaser, Y=-5m)
  4. starkiller_collector_pit_aaa.glb(~18-22k tris, Ep. VII Solar Collector Containment Rim, Y=-6m)
  5. mandalore_sundari_ruins_aaa.glb (~16-20k tris, TCW Fractured Sundari Dome & Cubist Ruins, Y=-5m)
  6. kamino_trident_drill_aaa.glb    (~16-22k tris, TCW S3 CIS Trident-Class Assault Ship, Y=-2.5m grip)
  7. umbara_mhc_aaa.glb              (~14-18k tris, TCW S4 Umbaran Mobile Heavy Cannon, Y=-2m feet)
  8. mustafar_lava_arch_aaa.glb      (~14-18k tris, Columnar Basalt Obsidian Lava-Tube Arch, Y=-5m)

Also re-imports all 8 exported GLBs into Blender 5.3 EEVEE and renders an 8-panel (4x2)
high-resolution studio verification contact sheet.

Usage:
  blender --background --python tools/build_planetary_landmarks_v0240.py -- [--out-root <repo>] [--studio-out <png>] [--only <keys>] [--skip-render]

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
    r"\scratch\v0240_planetary_landmarks_sheet.png"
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
            only_assets = set(x.strip().lower() for x in argv[i + 1].split(",") if x.strip())
            i += 2
        else:
            i += 1
    return repo_root, studio_out, skip_render, only_assets


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ===========================================================================
# 1. Vectorized 2K/1K Procedural PBR Texture Engine (NumPy + PIL)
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


def _voronoi_cells(size, period=18, seed=131):
    coords = np.linspace(0.0, float(period), size, endpoint=False, dtype=np.float32)
    gy, gx = np.meshgrid(coords, coords, indexing="ij")
    ix0 = np.floor(gx).astype(np.int64)
    iy0 = np.floor(gy).astype(np.int64)
    fx = gx - ix0
    fy = gy - iy0
    d1 = np.full((size, size), 10.0, dtype=np.float32)
    d2 = np.full((size, size), 10.0, dtype=np.float32)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            cx = (ix0 + dx) % period
            cy = (iy0 + dy) % period
            ox = _hash2(cx, cy, seed)
            oy = _hash2(cx, cy, seed + 911)
            rx = float(dx) + ox - fx
            ry = float(dy) + oy - fy
            dd = np.sqrt(rx * rx + ry * ry)
            closer = dd < d1
            d2 = np.where(closer, d1, np.minimum(d2, dd))
            d1 = np.where(closer, dd, d1)
    edge = np.clip(d2 - d1, 0.0, 1.0)
    return np.clip(d1, 0.0, 1.0), edge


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


def _save_jpg(arr_u8, path, quality=88):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(arr_u8, mode="RGB").save(path, format="JPEG", quality=quality, optimize=True)


def _load_terrain_rgb(repo_root, filename, size, fallback_rgb):
    p = os.path.join(repo_root, "assets", "terrain", filename)
    if os.path.isfile(p):
        im = Image.open(p).convert("RGB")
        if im.size != (size, size):
            im = im.resize((size, size), Image.LANCZOS)
        return np.asarray(im, dtype=np.float32) / 255.0
    return np.full((size, size, 3), fallback_rgb, dtype=np.float32)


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
    mix = 0.56 * col_mean + 0.44 * v_blur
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
    ledge_dust = np.zeros((S, S), dtype=np.float32)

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
        dband = min(row_h, max(12, S // 42))
        if dband > 3:
            ramp = np.exp(-np.linspace(0.0, 4.0, dband, dtype=np.float32))[:, None]
            ledge_dust[y0 : y0 + dband, :] = np.maximum(ledge_dust[y0 : y0 + dband, :], ramp)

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
    return seam, bevel, pvar, pheight, rivet, ledge_dust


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
# 3. 3D Scalar Noise & BMesh Hard-Surface / Organic Geometry Toolkit
# ===========================================================================

def _vhash3(ix, iy, iz, seed=0):
    n = (ix * 374761393 + iy * 668265263 + iz * 2147483647 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n = n ^ (n >> 16)
    return float(n) / 4294967295.0


def noise3(x, y, z, seed=0):
    ix = math.floor(x)
    iy = math.floor(y)
    iz = math.floor(z)
    fx = x - ix
    fy = y - iy
    fz = z - iz
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    uz = fz * fz * (3.0 - 2.0 * fz)
    c000 = _vhash3(ix, iy, iz, seed)
    c100 = _vhash3(ix + 1, iy, iz, seed)
    c010 = _vhash3(ix, iy + 1, iz, seed)
    c110 = _vhash3(ix + 1, iy + 1, iz, seed)
    c001 = _vhash3(ix, iy, iz + 1, seed)
    c101 = _vhash3(ix + 1, iy, iz + 1, seed)
    c011 = _vhash3(ix, iy + 1, iz + 1, seed)
    c111 = _vhash3(ix + 1, iy + 1, iz + 1, seed)
    x00 = c000 + (c100 - c000) * ux
    x10 = c010 + (c110 - c010) * ux
    x01 = c001 + (c101 - c001) * ux
    x11 = c011 + (c111 - c011) * ux
    y0 = x00 + (x10 - x00) * uy
    y1 = x01 + (x11 - x01) * uy
    return y0 + (y1 - y0) * uz


def fbm3(x, y, z, octaves=3, seed=0):
    val = 0.0
    amp = 0.5
    tot = 0.0
    freq = 1.0
    for o in range(octaves):
        val += amp * (noise3(x * freq, y * freq, z * freq, seed + o * 31) * 2.0 - 1.0)
        tot += amp
        amp *= 0.5
        freq *= 2.03
    return val / max(1e-6, tot)


def ridged3(x, y, z, octaves=3, seed=17):
    val = 0.0
    amp = 0.5
    tot = 0.0
    freq = 1.0
    for o in range(octaves):
        n = noise3(x * freq, y * freq, z * freq, seed + o * 43)
        r = 1.0 - abs(n * 2.0 - 1.0)
        val += amp * (r * r)
        tot += amp
        amp *= 0.5
        freq *= 2.05
    return val / max(1e-6, tot)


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
        (-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
        (-hx, -hy, hz),  (hx, -hy, hz),  (hx, hy, hz),  (-hx, hy, hz),
    ]
    verts = [bm.verts.new(xform @ Vector(p)) for p in local_pts]
    idx_faces = [
        (0, 3, 2, 1), (4, 5, 6, 7),
        (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    ]
    faces = []
    for fi in idx_faces:
        f = bm.faces.new([verts[k] for k in fi])
        f.material_index = mat_idx
        f.smooth = True
        faces.append(f)
    if bevel_w > 0.0:
        bw = min(bevel_w, min(sx, sy, sz) * 0.28)
        if bw > 1e-4:
            edges = list({e for f in faces for e in f.edges})
            res = bmesh.ops.bevel(
                bm, geom=edges, offset=bw, offset_type="OFFSET",
                segments=segs, profile=0.5, affect="EDGES", clamp_overlap=True,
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
    bm, uv_layer, bot_xy, top_xy, z0, z1, xform=None, mat_idx=0,
    bevel_w=0.20, segs=1, uv_scale=0.035, top_offset_xy=(0.0, 0.0),
):
    if xform is None:
        xform = Matrix.Identity(4)
    bx, by = bot_xy[0] * 0.5, bot_xy[1] * 0.5
    tx, ty = top_xy[0] * 0.5, top_xy[1] * 0.5
    ox, oy = top_offset_xy
    pts = [
        (-bx, -by, z0), (bx, -by, z0), (bx, by, z0), (-bx, by, z0),
        (-tx + ox, -ty + oy, z1), (tx + ox, -ty + oy, z1),
        (tx + ox, ty + oy, z1), (-tx + ox, ty + oy, z1),
    ]
    verts = [bm.verts.new(xform @ Vector(p)) for p in pts]
    idx_faces = [
        (0, 3, 2, 1), (4, 5, 6, 7),
        (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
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
            bm, geom=edges, offset=bevel_w, offset_type="OFFSET",
            segments=segs, profile=0.5, affect="EDGES", clamp_overlap=True,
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
            bm, geom=edges, offset=bevel_w, offset_type="OFFSET",
            segments=segs, profile=0.5, affect="EDGES", clamp_overlap=True,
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
        (-rx + c, -ry), (rx - c, -ry), (rx, -ry + c), (rx, ry - c),
        (rx - c, ry), (-rx + c, ry), (-rx, ry - c), (-rx, -ry + c),
    ]


def add_lathe(
    bm, uv_layer, profile_rz, segs=28, mat_idx=0, xform=None,
    cap_bot=True, cap_top=True, u_rep=2.0, v_scale=0.04,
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
            sc = min(0.45, r_cap * 0.03)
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
            sc = min(0.45, r_cap * 0.03)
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
        bm, uv_layer, [(r0, 0.0), (r1, length)],
        segs=max(24, segs), mat_idx=mat_idx, xform=xf,
        cap_bot=cap, cap_top=cap, u_rep=1.0, v_scale=uv_scale,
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
            tang = (t0 + t1)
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

        r_cur = radius[i] if isinstance(radius, (list, tuple)) else radius
        ring = []
        for s in range(segs):
            a = (2.0 * math.pi * s) / float(segs)
            co = p + (nvec * math.cos(a) + bvec * math.sin(a)) * r_cur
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


def add_beam_between(bm, uv_layer, p0, p1, width, height, mat_idx=0, bevel_w=0.10, segs=1, uv_scale=0.04):
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-4:
        return
    mid = (v0 + v1) * 0.5
    q = dv.normalized().to_track_quat("X", "Z")
    xf = Matrix.Translation(mid) @ q.to_matrix().to_4x4()
    add_beveled_box(bm, uv_layer, (length, width, height), xf, mat_idx=mat_idx, bevel_w=bevel_w, segs=segs, uv_scale=uv_scale)


def add_sphere_ellipsoid(bm, uv_layer, center, rad_xyz, mat_idx=0, segs_u=28, segs_v=16, uv_scale=0.12, xform=None):
    segs_u = max(24, segs_u)
    cx, cy, cz = center
    rx, ry, rz = rad_xyz
    if xform is None:
        xform = Matrix.Identity(4)
    rings = []
    for iv in range(1, segs_v):
        phi = math.pi * (iv / float(segs_v)) - math.pi * 0.5
        cp, sp = math.cos(phi), math.sin(phi)
        row = []
        for iu in range(segs_u):
            th = 2.0 * math.pi * (iu / float(segs_u))
            p = Vector((cx + rx * cp * math.cos(th), cy + ry * cp * math.sin(th), cz + rz * sp))
            row.append(bm.verts.new(xform @ p))
        rings.append(row)
    v_bot = bm.verts.new(xform @ Vector((cx, cy, cz - rz)))
    v_top = bm.verts.new(xform @ Vector((cx, cy, cz + rz)))
    for iu in range(segs_u):
        inext = (iu + 1) % segs_u
        u0 = iu / float(segs_u)
        u1 = (iu + 1) / float(segs_u)
        fb = bm.faces.new((v_bot, rings[0][inext], rings[0][iu]))
        fb.material_index = mat_idx
        fb.smooth = True
        fb.loops[0][uv_layer].uv = ((u0 + u1) * 0.5, 0.0)
        fb.loops[1][uv_layer].uv = (u1, 1.0 / segs_v)
        fb.loops[2][uv_layer].uv = (u0, 1.0 / segs_v)
        ft = bm.faces.new((v_top, rings[-1][iu], rings[-1][inext]))
        ft.material_index = mat_idx
        ft.smooth = True
        ft.loops[0][uv_layer].uv = ((u0 + u1) * 0.5, 1.0)
        ft.loops[1][uv_layer].uv = (u0, 1.0 - 1.0 / segs_v)
        ft.loops[2][uv_layer].uv = (u1, 1.0 - 1.0 / segs_v)
    for iv in range(len(rings) - 1):
        r0 = rings[iv]
        r1 = rings[iv + 1]
        v0 = (iv + 1) / float(segs_v)
        v1 = (iv + 2) / float(segs_v)
        for iu in range(segs_u):
            inext = (iu + 1) % segs_u
            u0 = iu / float(segs_u)
            u1 = (iu + 1) / float(segs_u)
            f = bm.faces.new((r0[iu], r0[inext], r1[inext], r1[iu]))
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)


def add_sculpted_rock_slab(
    bm, uv_layer, center, rad_xyz, mat_idx=0, segs_u=20, segs_v=12,
    seed=101, uv_scale=0.075, tilt_deg=(0.0, 0.0, 0.0), z_floor=-5.0, disp_func=None,
):
    cx, cy, cz = center
    rx, ry, rz = rad_xyz
    rot = Euler((math.radians(tilt_deg[0]), math.radians(tilt_deg[1]), math.radians(tilt_deg[2])), "XYZ").to_matrix().to_4x4()
    c_vec = Vector((cx, cy, cz))

    def eval_pt(ux, uy, uz):
        # Angular faceted rock profile
        ang = math.atan2(uy, ux)
        f_lobe = 1.0 + 0.16 * math.cos(ang * 3.0 + seed * 0.7) + 0.10 * math.sin(ang * 5.0 - seed * 1.1)
        lp = Vector((ux * rx * f_lobe, uy * ry * f_lobe, uz * rz))
        wp = c_vec + (rot @ lp)
        if disp_func is not None:
            d = disp_func(wp.x, wp.y, wp.z, seed)
        else:
            d = fbm3(wp.x * 0.22, wp.y * 0.22, wp.z * 0.18, octaves=3, seed=seed) * 0.55
            d += (ridged3(wp.x * 0.34, wp.y * 0.34, wp.z * 0.20, octaves=2, seed=seed + 19) - 0.45) * 0.48
        ndir = (rot @ Vector((ux, uy, uz))).normalized()
        wp += ndir * d
        if wp.z < z_floor:
            wp.z = z_floor
        return wp

    rings = []
    for iv in range(1, segs_v):
        phi = math.pi * (iv / float(segs_v)) - math.pi * 0.5
        cp, sp = math.cos(phi), math.sin(phi)
        row = []
        for iu in range(segs_u):
            th = 2.0 * math.pi * (iu / float(segs_u))
            row.append(bm.verts.new(eval_pt(cp * math.cos(th), cp * math.sin(th), sp)))
        rings.append(row)
    v_bot = bm.verts.new(eval_pt(0.0, 0.0, -1.0))
    v_top = bm.verts.new(eval_pt(0.0, 0.0, 1.0))
    if v_bot.co.z < z_floor:
        v_bot.co.z = z_floor

    def set_rock_uv(f):
        for lp in f.loops:
            vc = lp.vert.co
            lp[uv_layer].uv = ((vc.x * 0.74 + vc.y * 0.67) * uv_scale, vc.z * uv_scale)

    for iu in range(segs_u):
        inext = (iu + 1) % segs_u
        fb = bm.faces.new((v_bot, rings[0][inext], rings[0][iu]))
        fb.material_index = mat_idx
        fb.smooth = True
        set_rock_uv(fb)
        ft = bm.faces.new((v_top, rings[-1][iu], rings[-1][inext]))
        ft.material_index = mat_idx
        ft.smooth = True
        set_rock_uv(ft)
    for iv in range(len(rings) - 1):
        r0, r1 = rings[iv], rings[iv + 1]
        for iu in range(segs_u):
            inext = (iu + 1) % segs_u
            f = bm.faces.new((r0[iu], r0[inext], r1[inext], r1[iu]))
            f.material_index = mat_idx
            f.smooth = True
            set_rock_uv(f)


def add_hex_column(bm, uv_layer, base_xy, z0, z1, radius, mat_idx=0, rot_deg=0.0, tilt_xy=(0.0, 0.0), bevel_w=0.14, uv_scale=0.08):
    """Build a crisp beveled volcanic hexagonal basalt column with natural tilted fracture top."""
    cx, cy = base_xy
    rot = Matrix.Rotation(math.radians(rot_deg), 4, "Z")
    tilt = Euler((math.radians(tilt_xy[0]), math.radians(tilt_xy[1]), 0.0), "XYZ").to_matrix().to_4x4()
    xf = Matrix.Translation((cx, cy, z0)) @ tilt @ rot
    poly = [
        (radius * math.cos(math.radians(k * 60.0)), radius * math.sin(math.radians(k * 60.0)))
        for k in range(6)
    ]
    h = max(0.5, z1 - z0)
    return add_prism_extrude(bm, uv_layer, mat_idx, poly, 0.0, h, xform=xf, bevel_w=bevel_w, segs=1, uv_scale=uv_scale)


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


def inspect_glb_file(glb_path):
    with open(glb_path, "rb") as f:
        f.read(12)
        jlen, _ = struct.unpack("<II", f.read(8))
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
    size_kb = os.path.getsize(glb_path) / 1024.0
    return {
        "name": os.path.basename(glb_path),
        "path": glb_path,
        "meshes": len(meshes),
        "primitives": sum(len(m.get("primitives", [])) for m in meshes),
        "tris": total_tris,
        "images": len(images),
        "size_kb": round(size_kb, 1),
        "bbox_min": [round(v, 3) for v in gmin],
        "bbox_max": [round(v, 3) for v in gmax],
        "bbox_size": [round(gmax[k] - gmin[k], 3) for k in range(3)],
    }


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
        export_jpeg_quality=88,
    )
    stats = inspect_glb_file(out_glb)
    print(
        f"EXPORTED {stats['name']}: tris={stats['tris']:,}, imgs={stats['images']}, "
        f"size={stats['size_kb'] / 1024.0:.2f} MB, glTF_min={stats['bbox_min']}, "
        f"glTF_max={stats['bbox_max']}, ext={stats['bbox_size']}"
    )
    return stats


# ===========================================================================
# 4. ASSET 1: TATOOINE BEGGAR'S CANYON ARCH ("NEEDLE'S EYE")
#             assets/env/tatooine_canyon_arch.glb (~16-20k tris, Z_min=-5m)
# ===========================================================================

def generate_tatooine_arch_textures(repo_root, tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}

    # 1. 2K Layered Red-Ochre / Warm-Tan Desert Sandstone Strata
    S = 2048
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    terr_rock = _load_terrain_rgb(repo_root, "tatooine_sandstone.jpg", S, [0.753, 0.565, 0.400])
    terr_sand = _load_terrain_rgb(repo_root, "tatooine_sand.jpg", S, [0.804, 0.679, 0.511])

    fbm1 = _fbm_tileable(S, 6, 5, seed=1101)
    fbm2 = _fbm_tileable(S, 24, 4, seed=1123)
    fbm3 = _fbm_tileable(S, 80, 3, seed=1151)
    ridg = _ridged_tileable(S, 10, 4, seed=1171)
    streaks = _make_vertical_streaks(S, freq_x=28, seed=1187)

    # Sedimentary bedding wave (horizontal bands warped slightly by macro noise)
    strata_y = yy * 14.0 + (fbm1 - 0.5) * 1.15 + (fbm2 - 0.5) * 0.25
    band_a = 0.5 + 0.5 * np.sin(strata_y * math.pi * 2.0)
    band_b = 0.5 + 0.5 * np.sin((strata_y * 2.6 + 0.7) * math.pi * 2.0)
    grooves = np.power(np.clip(1.0 - np.abs(np.sin(strata_y * math.pi)), 0.0, 1.0), 4.0)

    c_ochre = np.array([0.74, 0.45, 0.26], dtype=np.float32)
    c_tan = np.array([0.82, 0.65, 0.45], dtype=np.float32)
    c_red = np.array([0.58, 0.30, 0.18], dtype=np.float32)
    c_crev = np.array([0.32, 0.19, 0.12], dtype=np.float32)

    alb = c_ochre[None, None, :] * (1.0 - band_a[..., None]) + c_tan * band_a[..., None]
    red_m = np.clip((band_b - 0.48) * 1.6, 0.0, 0.65)
    alb = alb * (1.0 - red_m[..., None]) + c_red * red_m[..., None]
    # Harmonize 38% with live Tatooine terrain sandstone texture
    alb = alb * 0.62 + terr_rock * 0.38
    # Darken carved horizontal sedimentary crevices & vertical desert varnish streaks
    alb = alb * (1.0 - grooves[..., None] * 0.44) + c_crev * (grooves[..., None] * 0.30)
    varnish = np.clip((streaks * 0.65 + fbm1 * 0.35 - 0.58) * 2.0, 0.0, 0.42)
    alb *= (1.0 - varnish[..., None] * 0.34)
    alb *= (0.90 + 0.20 * fbm3[..., None])

    h_rock = (
        band_a * 0.36 + band_b * 0.18 - grooves * 0.68
        + (ridg - 0.5) * 0.42 + (fbm2 - 0.5) * 0.24 + (fbm3 - 0.5) * 0.14
    )
    nrm = _height_to_normal(h_rock, strength=4.4)
    ao = np.clip(0.92 - grooves * 0.44 - varnish * 0.16 + (ridg - 0.5) * 0.18, 0.30, 1.0)
    rgh = np.clip(0.84 + grooves * 0.10 - varnish * 0.16 + (fbm2 - 0.5) * 0.12, 0.64, 0.96)
    met = np.full((S, S), 0.02, dtype=np.float32)
    orm = np.stack([ao, rgh, met], axis=-1)

    paths["rock_alb"] = os.path.join(tex_dir, "tat_arch_rock_alb.jpg")
    paths["rock_nrm"] = os.path.join(tex_dir, "tat_arch_rock_nrm.jpg")
    paths["rock_orm"] = os.path.join(tex_dir, "tat_arch_rock_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 12, 242).astype(np.uint8), paths["rock_alb"], 88)
    _save_jpg(nrm, paths["rock_nrm"], 88)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), paths["rock_orm"], 86)

    # 2. 1K Windblown Ochre-Sandstone Talus Scree Skirt (harmonized cleanly with arch strata!)
    ST = 1024
    tf1 = _fbm_tileable(ST, 8, 5, seed=1201)
    tr1 = _ridged_tileable(ST, 14, 4, seed=1223)
    ts_sand = terr_sand[::2, ::2]
    ts_rock = terr_rock[::2, ::2]
    c_tal_och = np.array([0.66, 0.41, 0.25], dtype=np.float32)
    sand_m = np.clip(0.24 + (tf1 - 0.48) * 0.9, 0.08, 0.48)
    t_alb = (ts_rock * 0.52 + c_tal_och[None, None, :] * 0.48) * (1.0 - sand_m[..., None]) + ts_sand * sand_m[..., None]
    t_alb *= (0.86 + 0.26 * tr1[..., None])
    t_nrm = _height_to_normal(tr1 * 0.58 + tf1 * 0.42, strength=4.0)
    t_orm = np.stack([
        np.clip(0.74 + tr1 * 0.26, 0.38, 1.0),
        np.clip(0.86 + sand_m * 0.08, 0.74, 0.96),
        np.full((ST, ST), 0.02, dtype=np.float32),
    ], axis=-1)
    paths["talus_alb"] = os.path.join(tex_dir, "tat_arch_talus_alb.jpg")
    paths["talus_nrm"] = os.path.join(tex_dir, "tat_arch_talus_nrm.jpg")
    paths["talus_orm"] = os.path.join(tex_dir, "tat_arch_talus_orm.jpg")
    _save_jpg(np.clip(t_alb * 255.0, 14, 245).astype(np.uint8), paths["talus_alb"], 88)
    _save_jpg(t_nrm, paths["talus_nrm"], 88)
    _save_jpg(np.clip(t_orm * 255.0, 0, 255).astype(np.uint8), paths["talus_orm"], 86)
    return paths


def _tat_sandstone_disp(x, y, z, seed=1401):
    """Stratified Beggar's Canyon desert sandstone displacement: carved horizontal shelves + vertical clefts."""
    wz = z + fbm3(x * 0.05, y * 0.05, z * 0.04, octaves=2, seed=seed) * 0.85
    ledge = 0.0
    for lz, lhalf, lamp in [
        (-1.2, 0.85, 0.42),
        (2.4, 0.82, 0.52),
        (6.0, 0.72, -0.44),
        (9.6, 0.90, 0.54),
        (13.2, 0.75, -0.38),
        (16.8, 0.88, 0.48),
        (20.6, 0.80, -0.30),
    ]:
        d = (wz - lz) / lhalf
        ledge += lamp * math.exp(-d * d)
    cracks = (ridged3(x * 0.14, y * 0.14, z * 0.06, octaves=3, seed=seed + 37) - 0.46) * 0.92
    detail = fbm3(x * 0.28, y * 0.28, z * 0.22, octaves=2, seed=seed + 79) * 0.36
    return ledge + cracks + detail


def build_tatooine_canyon_arch(repo_root, tmp_dir):
    clear_scene()
    tp = generate_tatooine_arch_textures(repo_root, os.path.join(tmp_dir, "tex_tat_arch"))
    mats = [
        make_pbr_mat("Mat_Tatooine_SandstoneArch", tp["rock_alb"], tp["rock_nrm"], tp["rock_orm"], nrm_strength=1.24),
        make_pbr_mat("Mat_Tatooine_TalusSkirt", tp["talus_alb"], tp["talus_nrm"], tp["talus_orm"], nrm_strength=1.18),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    Z_MIN = -5.00
    UV_SCALE = 0.072

    # A. Sweeping Beggar's Canyon Natural Sandstone Arch ("Needle's Eye")
    #    Span ~54m, Height ~25.5m above Z=0, deep roots to Z=-5.0m, aperture >= 54% width!
    def arch_center(u):
        s = u * 2.0 - 1.0
        x = 22.8 * math.sin(s * math.pi * 0.5) + 0.65 * (s ** 3) + 0.95 * (1.0 - s * s)
        y = -2.6 * (1.0 - u) + 2.4 * u + 1.85 * math.sin(u * math.pi * 1.15 - 0.2)
        ac = math.sin(u * math.pi)
        skew = 1.0 + 0.14 * math.sin((u - 0.36) * math.pi)
        z = Z_MIN + 26.2 * (ac ** 0.72) * skew
        return Vector((x, y, z))

    span_segs = 80
    cross_segs = 40
    centers = [arch_center(i / float(span_segs)) for i in range(span_segs + 1)]

    rings = []
    for si in range(span_segs + 1):
        u = si / float(span_segs)
        p = centers[si]
        p_prev = centers[max(0, si - 1)]
        p_next = centers[min(span_segs, si + 1)]
        tang = (p_next - p_prev).normalized()
        rad_out = Vector((0.0, 1.0, 0.0)).cross(tang)
        rad_out = rad_out.normalized() if rad_out.length > 1e-5 else Vector((0.0, 0.0, 1.0))
        if rad_out.dot(p - Vector((0.0, 0.0, 2.0))) < 0.0:
            rad_out = -rad_out
        side_y = tang.cross(rad_out).normalized()

        leg_fac = abs(u * 2.0 - 1.0)
        z_abv = max(0.0, p.z - Z_MIN)
        base_flare = math.exp(-z_abv * 0.20)
        right_asym = 1.0 + 0.14 * max(0.0, u - 0.5) * 2.0

        # Broader terraced canyon-wall piers flaring outward while keeping fly-through vault >= 50%!
        r_out = (2.65 + 2.60 * (leg_fac ** 2.0) + 2.85 * base_flare) * right_asym
        r_in = (1.95 + 0.65 * (leg_fac ** 2.6) + 0.85 * base_flare) * (0.94 + 0.08 * u)
        r_dep = (3.30 + 3.60 * (leg_fac ** 1.65) + 4.40 * base_flare) * right_asym

        # Wind-carved stepped Beggar's Canyon rock crown crest (NOT a smooth noodle!)
        crest = (
            2.40 * math.exp(-((u - 0.58) / 0.14) ** 2)
            + 1.55 * math.exp(-((u - 0.34) / 0.11) ** 2)
            - 0.85 * math.exp(-((u - 0.45) / 0.08) ** 2)
        )

        ring = []
        for ci in range(cross_segs):
            a = (2.0 * math.pi * ci) / float(cross_segs)
            ca, sa = math.cos(a), math.sin(a)
            if ca >= 0.0:
                rr = r_out + crest * (ca ** 1.35)
                # Craggy squared-off sandstone canyon mesa rim cross-section
                mesa_edge = 1.0 + 0.18 * (abs(sa * ca) ** 0.7)
                pinch = (1.0 - 0.18 * (ca ** 1.8) * (1.0 - 0.65 * (leg_fac ** 1.8))) * mesa_edge
                rx = ca * rr
                ry = sa * r_dep * pinch
            else:
                rx = ca * r_in
                ry = sa * r_dep * (0.95 - 0.08 * abs(ca))
            facet = 1.0 + 0.14 * math.cos(a * 4.0 + u * 5.0) + 0.08 * math.sin(a * 5.0 - u * 6.5)
            co = p + rad_out * (rx * facet) + side_y * (ry * facet)
            geo = _tat_sandstone_disp(co.x, co.y, co.z, seed=1401)
            amp = 0.58 if ca < -0.35 else 1.08
            co += (rad_out * ca + side_y * sa).normalized() * (geo * amp)
            if si == 0 or si == span_segs or co.z < Z_MIN:
                co.z = Z_MIN
            ring.append(bm.verts.new(co))
        rings.append(ring)

    for si in range(span_segs):
        r0, r1 = rings[si], rings[si + 1]
        for ci in range(cross_segs):
            cn = (ci + 1) % cross_segs
            f = bm.faces.new((r0[ci], r1[ci], r1[cn], r0[cn]))
            f.material_index = 0
            f.smooth = True
            for lp in f.loops:
                vc = lp.vert.co
                lp[uv].uv = ((vc.x * 0.76 + vc.y * 0.65) * UV_SCALE, vc.z * UV_SCALE)

    for er, fl in [(rings[0], True), (rings[-1], False)]:
        cp = sum((v.co for v in er), Vector()) / float(len(er))
        cp.z = Z_MIN
        vc = bm.verts.new(cp)
        for ci in range(cross_segs):
            cn = (ci + 1) % cross_segs
            f = bm.faces.new((vc, er[cn], er[ci]) if fl else (vc, er[ci], er[cn]))
            f.material_index = 1
            f.smooth = False
            for lp in f.loops:
                lp[uv].uv = (lp.vert.co.x * UV_SCALE, lp.vert.co.y * UV_SCALE)

    # B. Sculpted Flanking Twin Canyon Buttress Fins (extending deeply to Z=-5.0m)
    def add_canyon_fin(p_hi, p_lo, w_hi, d_hi, w_lo, d_lo, seed_b):
        segs_l, segs_c = 18, 26
        v_hi, v_lo = Vector(p_hi), Vector(p_lo)
        axis = (v_lo - v_hi).normalized()
        side = Vector((-axis.y, axis.x, 0.0))
        side = side.normalized() if side.length > 1e-4 else Vector((0.0, 1.0, 0.0))
        up_l = side.cross(axis).normalized()
        if up_l.z < 0.0:
            up_l = -up_l
        b_rings = []
        for li in range(segs_l + 1):
            t = li / float(segs_l)
            c = v_hi.lerp(v_lo, t)
            c.z -= 1.8 * math.sin(t * math.pi) * (1.0 - 0.3 * t)
            wl = w_hi * (1.0 - t) + w_lo * t
            dl = d_hi * (1.0 - t) + d_lo * t
            row = []
            for ci in range(segs_c):
                a = (2.0 * math.pi * ci) / float(segs_c)
                ca, sa = math.cos(a), math.sin(a)
                co = c + side * (ca * dl) + up_l * (sa * wl)
                geo = _tat_sandstone_disp(co.x, co.y, co.z, seed=seed_b)
                co += (side * ca + up_l * sa) * geo * 0.68
                if li == segs_l or co.z < Z_MIN:
                    co.z = Z_MIN
                row.append(bm.verts.new(co))
            b_rings.append(row)
        for li in range(segs_l):
            r0, r1 = b_rings[li], b_rings[li + 1]
            for ci in range(segs_c):
                cn = (ci + 1) % segs_c
                f = bm.faces.new((r0[ci], r1[ci], r1[cn], r0[cn]))
                f.material_index = 0
                f.smooth = True
                for lp in f.loops:
                    vc = lp.vert.co
                    lp[uv].uv = ((vc.x * 0.72 + vc.y * 0.68) * UV_SCALE, vc.z * UV_SCALE)
        for er, fl in [(b_rings[0], True), (b_rings[-1], False)]:
            cp = sum((v.co for v in er), Vector()) / float(len(er))
            vc = bm.verts.new(cp)
            for ci in range(segs_c):
                cn = (ci + 1) % segs_c
                f = bm.faces.new((vc, er[cn], er[ci]) if fl else (vc, er[ci], er[cn]))
                f.material_index = 0
                f.smooth = False
                for lp in f.loops:
                    lp[uv].uv = (lp.vert.co.x * UV_SCALE, lp.vert.co.y * UV_SCALE)

    add_canyon_fin((-20.4, -2.2, 16.0), (-24.6, -7.8, Z_MIN), 2.8, 3.6, 4.4, 5.4, 1433)
    add_canyon_fin((-20.6, -0.5, 11.4), (-23.6,  7.0, Z_MIN), 2.4, 3.0, 3.8, 4.8, 1451)
    add_canyon_fin((21.6,  2.2, 17.0),  (25.6,  8.2, Z_MIN), 3.0, 3.8, 4.6, 5.8, 1471)
    add_canyon_fin((21.4,  0.4, 12.2),  (24.4, -7.4, Z_MIN), 2.5, 3.2, 4.0, 5.0, 1489)

    # C. Terraced Canyon Wall Mesa Buttresses + Integrated Crown Ledges + Deep -5m Talus Skirt
    shoulder_specs = [
        ((-24.2, -1.8, 9.2),  (4.2, 5.0, 13.8), (4, -10, 14), 1501, 0, Z_MIN),
        ((-25.6, -5.0, 5.2),  (3.6, 4.4, 10.2), (-6, -8, -18), 1505, 0, Z_MIN),
        ((25.0,   2.0, 10.2), (4.4, 5.2, 14.8), (-5, 12, -16), 1511, 0, Z_MIN),
        ((26.2,   5.2, 6.0),  (3.8, 4.6, 10.8), (7, 9, 22), 1515, 0, Z_MIN),
        # Sculpted wind-carved stratified crown ledges integrated seamlessly atop arch spine!
        ((-12.2, -0.8, 22.8), (5.2, 3.2, 2.2), (4, -16, 8), 1517, 0, 18.0),
        (( 11.6,  0.9, 23.6), (5.4, 3.4, 2.4), (-5, 15, -10), 1519, 0, 18.5),
    ]
    for cpos, rads, tilt, bseed, midx, zf_s in shoulder_specs:
        add_sculpted_rock_slab(
            bm, uv, cpos, rads, mat_idx=midx, segs_u=22, segs_v=14,
            seed=bseed, uv_scale=UV_SCALE, tilt_deg=tilt, z_floor=zf_s, disp_func=_tat_sandstone_disp,
        )

    talus_specs = [
        ((-24.2, -2.2, -0.4), (3.2, 4.2, 5.2), (8, -14, 18), 1521),
        ((-22.4, -8.2, -0.8), (3.4, 3.8, 4.8), (-10, 12, -24), 1531),
        ((-19.4, -7.0, -1.2), (2.9, 3.2, 4.2), (12, -8, 35), 1543),
        ((-23.2,  6.4, -0.6), (3.2, 3.6, 4.6), (-8, -16, -40), 1553),
        ((-19.2,  5.6, -1.1), (2.8, 3.1, 4.0), (14, 10, 15), 1567),
        ((-25.5,  1.8, -1.4), (3.0, 3.4, 4.2), (-6, 10, 22), 1579),
        ((25.0,   2.4, -0.3), (3.4, 4.4, 5.4), (-10, 16, -22), 1583),
        ((23.4,   8.6, -0.7), (3.5, 3.9, 4.9), (12, -12, 28), 1597),
        ((20.4,   7.4, -1.2), (3.0, 3.3, 4.3), (-14, 8, -32), 1601),
        ((24.0,  -6.8, -0.6), (3.3, 3.7, 4.7), (10, 14, 42), 1607),
        ((20.2,  -5.6, -1.1), (2.9, 3.2, 4.1), (-12, -10, -18), 1613),
        ((26.2,  -1.6, -1.4), (3.1, 3.5, 4.3), (8, -12, -26), 1619),
    ]
    for cpos, rads, tilt, bseed in talus_specs:
        add_sculpted_rock_slab(
            bm, uv, cpos, rads, mat_idx=1, segs_u=20, segs_v=12,
            seed=bseed, uv_scale=UV_SCALE, tilt_deg=tilt, z_floor=Z_MIN, disp_func=_tat_sandstone_disp,
        )

    # Verify exact fly-through opening width >= 48%
    xs = [v.co.x for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    total_w = max(xs) - min(xs)
    total_h = max(zs)
    l_in = max(v.co.x for v in bm.verts if v.co.x < 0.0 and 0.4 <= v.co.z <= 10.5)
    r_in = min(v.co.x for v in bm.verts if v.co.x > 0.0 and 0.4 <= v.co.z <= 10.5)
    clear_w = r_in - l_in
    clear_h = min(v.co.z for v in bm.verts if abs(v.co.x) <= 6.0)
    print(
        f"  TATOOINE ARCH CLEARANCE: span={total_w:.1f}m, H={total_h:.1f}m, "
        f"clear_W={clear_w:.1f}m ({100.0 * clear_w / total_w:.1f}%), clear_H={clear_h:.1f}m, Z_min={min(zs):.2f}m"
    )

    obj = finalize_mesh_obj("Tatooine_Canyon_Arch", bm, mats, split_angle_deg=42.0)
    out_glb = os.path.join(repo_root, "assets", "env", "tatooine_canyon_arch.glb")
    st = export_glb_and_inspect(obj, out_glb)
    st["clear_w_pct"] = round(100.0 * clear_w / total_w, 1)
    return st


# ===========================================================================
# 5. ASSET 2: EPISODE IV JAWA SANDCRAWLER
#             assets/env/tatooine_sandcrawler.glb (~18-24k tris, Z_min=-2m)
# ===========================================================================

def generate_sandcrawler_textures(repo_root, tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}
    sand_col = np.array([0.78, 0.64, 0.46], dtype=np.float32)

    # 1. 2K Riveted Rust-Orange / Burnt-Sienna Weathered Durasteel Hull
    S = 2048
    seam, bevel, pvar, pheight, rivet, ldust = _build_panel_grid(
        S, seed=2101, row_range=(74, 152), col_range=(84, 184), hatch_prob=0.28
    )
    fbm1 = _fbm_tileable(S, 8, 5, seed=2113)
    fbm2 = _fbm_tileable(S, 48, 3, seed=2129)
    streaks = _make_vertical_streaks(S, freq_x=34, seed=2141)

    c_rust_lt = np.array([0.52, 0.25, 0.13], dtype=np.float32)
    c_rust_dk = np.array([0.27, 0.14, 0.085], dtype=np.float32)
    c_steel = np.array([0.36, 0.31, 0.27], dtype=np.float32)
    mix_r = np.clip(0.5 + pvar * 2.8 + (fbm1 - 0.5) * 0.65, 0.0, 1.0)
    alb = c_rust_dk[None, None, :] * (1.0 - mix_r[..., None]) + c_rust_lt * mix_r[..., None]
    # Bare weathered steel patches & sun-scratched edges
    steel_m = np.clip((fbm1 - 0.62) * 2.4 + bevel * 0.75, 0.0, 0.62)
    alb = alb * (1.0 - steel_m[..., None]) + c_steel * steel_m[..., None]
    alb *= (1.0 - seam[..., None] * 0.50) * (1.0 - rivet[..., None] * 0.28)
    alb += bevel[..., None] * np.array([0.09, 0.06, 0.04], dtype=np.float32)
    # Dark oil/rust rain streaks & Tatooine desert dust along ledges
    oil = np.clip((streaks * 0.6 + fbm1 * 0.4 - 0.52) * 1.8, 0.0, 0.50)
    alb *= (1.0 - oil[..., None] * 0.42)
    dust = np.clip(ldust * 0.52 + seam * 0.30 + np.clip(fbm2 - 0.62, 0.0, 1.0) * 0.65, 0.0, 0.52)
    alb = alb * (1.0 - dust[..., None] * 0.48) + sand_col * (dust[..., None] * 0.48)

    nrm = _height_to_normal(
        pheight * 0.42 - seam * 0.82 - rivet * 0.44 + bevel * 0.28 + (fbm2 - 0.5) * 0.24,
        strength=4.0,
    )
    orm = np.stack([
        np.clip(1.0 - seam * 0.48 - rivet * 0.20 - oil * 0.20, 0.26, 1.0),
        np.clip(0.68 + dust * 0.22 - steel_m * 0.24 + (fbm1 - 0.5) * 0.14, 0.34, 0.96),
        np.clip(0.46 + steel_m * 0.34 - dust * 0.38 - seam * 0.18, 0.06, 0.84),
    ], axis=-1)
    paths["hull_alb"] = os.path.join(tex_dir, "sc_hull_alb.jpg")
    paths["hull_nrm"] = os.path.join(tex_dir, "sc_hull_nrm.jpg")
    paths["hull_orm"] = os.path.join(tex_dir, "sc_hull_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 10, 232).astype(np.uint8), paths["hull_alb"], 88)
    _save_jpg(nrm, paths["hull_nrm"], 88)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), paths["hull_orm"], 86)

    # 2. 1K Heavy Dark-Iron Caterpillar Tracks, Bogies & Hydraulics
    ST = 1024
    yy_t, xx_t = np.mgrid[0:ST, 0:ST]
    tf1 = _fbm_tileable(ST, 8, 5, seed=2203)
    tf2 = _fbm_tileable(ST, 48, 3, seed=2221)
    grouser = ((yy_t % 28) < 6).astype(np.float32) * 0.72
    rib_x = ((xx_t % 96) < 4).astype(np.float32) * 0.55
    gr = np.maximum(grouser, rib_x)
    c_iron = np.array([0.16, 0.145, 0.138], dtype=np.float32)
    talb = c_iron[None, None, :] * (0.85 + 0.30 * tf1[..., None]) * (1.0 - gr[..., None] * 0.42)
    t_dust = np.clip(gr * 0.48 + np.clip(tf1 - 0.46, 0.0, 1.0) * 0.85, 0.0, 0.56)
    talb = talb * (1.0 - t_dust[..., None] * 0.44) + sand_col * (t_dust[..., None] * 0.44)
    tnrm = _height_to_normal(-gr * 0.78 + (tf2 - 0.5) * 0.24, strength=4.2)
    torm = np.stack([
        np.clip(1.0 - gr * 0.48, 0.28, 1.0),
        np.clip(0.48 + t_dust * 0.36 + gr * 0.18, 0.26, 0.94),
        np.clip(0.76 - t_dust * 0.50 - gr * 0.16, 0.14, 0.92),
    ], axis=-1)
    paths["track_alb"] = os.path.join(tex_dir, "sc_track_alb.jpg")
    paths["track_nrm"] = os.path.join(tex_dir, "sc_track_nrm.jpg")
    paths["track_orm"] = os.path.join(tex_dir, "sc_track_orm.jpg")
    _save_jpg(np.clip(talb * 255.0, 8, 210).astype(np.uint8), paths["track_alb"], 88)
    _save_jpg(tnrm, paths["track_nrm"], 88)
    _save_jpg(np.clip(torm * 255.0, 0, 255).astype(np.uint8), paths["track_orm"], 86)

    # 3. 1K Weathered Dark-Brown Patched Superstructure & Crane Armor
    rs, rb, rv, rh, rr, rld = _build_panel_grid(
        ST, seed=2301, row_range=(60, 124), col_range=(68, 138), hatch_prob=0.22
    )
    rf1 = _fbm_tileable(ST, 10, 4, seed=2317)
    c_brn = np.array([0.28, 0.18, 0.125], dtype=np.float32)
    ralb = c_brn[None, None, :] * (1.0 + rv[..., None] * 1.4 + (rf1[..., None] - 0.5) * 0.22)
    ralb *= (1.0 - rs[..., None] * 0.48) * (1.0 - rr[..., None] * 0.26)
    ralb += rb[..., None] * 0.06
    rdust = np.clip(rld * 0.45 + rs * 0.28, 0.0, 0.44)
    ralb = ralb * (1.0 - rdust[..., None] * 0.42) + sand_col * (rdust[..., None] * 0.42)
    rnrm = _height_to_normal(rh * 0.34 - rs * 0.74 - rr * 0.36 + rb * 0.24, strength=3.6)
    rorm = np.stack([
        np.clip(1.0 - rs * 0.44 - rr * 0.16, 0.30, 1.0),
        np.clip(0.62 + rdust * 0.26 + (rf1 - 0.5) * 0.14, 0.36, 0.94),
        np.clip(0.56 - rdust * 0.34 - rs * 0.18, 0.12, 0.82),
    ], axis=-1)
    paths["trim_alb"] = os.path.join(tex_dir, "sc_trim_alb.jpg")
    paths["trim_nrm"] = os.path.join(tex_dir, "sc_trim_nrm.jpg")
    paths["trim_orm"] = os.path.join(tex_dir, "sc_trim_orm.jpg")
    _save_jpg(np.clip(ralb * 255.0, 10, 224).astype(np.uint8), paths["trim_alb"], 88)
    _save_jpg(rnrm, paths["trim_nrm"], 88)
    _save_jpg(np.clip(rorm * 255.0, 0, 255).astype(np.uint8), paths["trim_orm"], 86)

    # 4. 512 Warm-Amber Bridge Viewport & Cargo Bay Emissive
    SE = 512
    ey, ex = np.mgrid[0:SE, 0:SE].astype(np.float32) / float(SE)
    wn = _fbm_tileable(SE, 10, 3, seed=2401)
    mull_x = (np.abs(((ex * 6.0) % 1.0) - 0.5) < 0.42).astype(np.float32)
    mull_y = ((ey > 0.10) & (ey < 0.90)).astype(np.float32)
    glow = mull_x * mull_y * (0.68 + 0.32 * np.sin(ey * math.pi)) * (0.76 + 0.24 * wn)
    w_emi = np.stack([
        np.clip(glow * 1.15, 0.0, 1.0),
        np.clip(glow * 0.66, 0.0, 1.0),
        np.clip(glow * 0.18, 0.0, 1.0),
    ], axis=-1)
    w_alb = np.array([0.08, 0.05, 0.03], dtype=np.float32)[None, None, :] * (1.0 - glow[..., None]) + w_emi * 0.85
    paths["win_alb"] = os.path.join(tex_dir, "sc_win_alb.jpg")
    paths["win_emi"] = os.path.join(tex_dir, "sc_win_emi.jpg")
    _save_jpg(np.clip(w_alb * 255.0, 0, 255).astype(np.uint8), paths["win_alb"], 88)
    _save_jpg(np.clip(w_emi * 255.0, 0, 255).astype(np.uint8), paths["win_emi"], 88)
    return paths


def build_tatooine_sandcrawler(repo_root, tmp_dir):
    clear_scene()
    tp = generate_sandcrawler_textures(repo_root, os.path.join(tmp_dir, "tex_sandcrawler"))
    MAT_HULL = 0
    MAT_TRACK = 1
    MAT_TRIM = 2
    MAT_WIN = 3
    mats = [
        make_pbr_mat("Mat_Sandcrawler_RustHull", tp["hull_alb"], tp["hull_nrm"], tp["hull_orm"], nrm_strength=1.22),
        make_pbr_mat("Mat_Sandcrawler_Tracks", tp["track_alb"], tp["track_nrm"], tp["track_orm"], nrm_strength=1.20),
        make_pbr_mat("Mat_Sandcrawler_TrimArmor", tp["trim_alb"], tp["trim_nrm"], tp["trim_orm"], nrm_strength=1.16),
        make_pbr_mat("Mat_Sandcrawler_AmberGlow", tp["win_alb"], emi_path=tp["win_emi"], metallic=0.18, roughness=0.22, emi_str=5.2),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # 1. FOUR MASSIVE ARMORED CATERPILLAR TRACK PODS (Z = -2.0m tread sink .. +4.6m)
    #    Prow faces -Y in Blender (glTF +Z)
    pod_specs = [
        (-7.4, -9.2), (7.4, -9.2),
        (-7.4,  9.8), (7.4,  9.8),
    ]
    for px, py in pod_specs:
        sx = 1.0 if px > 0.0 else -1.0
        # Recessed armored caterpillar track core housing (sinks cleanly to Z = -2.0m!)
        # Oval stadium profile in Y-Z extruded across X width 3.3m
        track_len = 5.4
        z_bot, z_top = -1.70, 3.30
        z_mid = 0.5 * (z_bot + z_top)
        rad_end = 0.5 * (z_top - z_bot)

        # Solid recessed inner track core & mudguard chassis
        add_beveled_box(bm, uv, (2.8, track_len * 2.0, 3.6),
                        Matrix.Translation((px, py, z_mid + 0.1)), mat_idx=MAT_TRACK, bevel_w=0.22, uv_scale=0.10)

        # Heavy overhanging beveled armored fender skirt above track pod
        add_tapered_box(bm, uv, (3.9, track_len * 2.24), (3.4, track_len * 1.92),
                        2.5, 4.7, Matrix.Translation((px, py, 0.0)), mat_idx=MAT_TRIM, bevel_w=0.22, uv_scale=0.06)
        # Outer reinforced armor sideplate with bevels
        add_beveled_box(bm, uv, (0.45, track_len * 1.85, 2.2),
                        Matrix.Translation((px + sx * 1.65, py, 1.45)), mat_idx=MAT_HULL, bevel_w=0.10, uv_scale=0.07)

        # Front & Rear 24-seg drive sprockets (cylinders along X axis)
        for dy in (-track_len * 0.88, track_len * 0.88):
            xf_w = Matrix.Translation((px, py + dy, z_mid + 0.15)) @ Matrix.Rotation(math.radians(90.0), 4, "Y")
            add_lathe(
                bm, uv,
                [(rad_end * 0.82, -1.65), (rad_end * 0.96, -1.45), (rad_end * 0.96, 1.45), (rad_end * 0.82, 1.65)],
                segs=24, mat_idx=MAT_TRACK, xform=xf_w, cap_bot=True, cap_top=True, u_rep=2.0, v_scale=0.12,
            )
            # Hubcap bolt boss on outer face
            add_lathe(
                bm, uv,
                [(0.95, 1.55 * sx), (0.72, 1.85 * sx)],
                segs=24, mat_idx=MAT_TRIM, xform=xf_w, cap_bot=False, cap_top=True,
            )

        # 5 lower road bogie wheels + 3 upper return rollers (24-seg) + hydraulic shock pistons
        for by in (-3.2, -1.6, 0.0, 1.6, 3.2):
            xf_b = Matrix.Translation((px, py + by, -0.45)) @ Matrix.Rotation(math.radians(90.0), 4, "Y")
            add_lathe(
                bm, uv,
                [(0.96, -1.56), (1.06, -1.44), (1.06, 1.44), (0.96, 1.56)],
                segs=24, mat_idx=MAT_TRACK, xform=xf_b, cap_bot=True, cap_top=True, u_rep=1.0, v_scale=0.12,
            )
        for ry in (-2.6, 0.0, 2.6):
            xf_r = Matrix.Translation((px, py + ry, 2.55)) @ Matrix.Rotation(math.radians(90.0), 4, "Y")
            add_lathe(bm, uv, [(0.52, -1.48), (0.52, 1.48)], segs=24, mat_idx=MAT_TRIM, xform=xf_r, cap_bot=True, cap_top=True)
            add_tube_between(bm, uv, (px + sx * 1.15, py + ry, 2.55), (px + sx * 1.15, py + ry, 0.25),
                             0.26, 0.22, segs=24, mat_idx=MAT_TRACK)

        # 26 Individual Beveled Caterpillar Track Grouser Shoes wrapping perimeter (bottom at Z=-2.0m!)
        for gi in range(8):
            gy = py + (-4.3 + gi * 1.23)
            add_beveled_box(bm, uv, (3.28, 0.94, 0.30), Matrix.Translation((px, gy, -1.85)),
                            mat_idx=MAT_TRACK, bevel_w=0.05, uv_scale=0.12)
        for gi in range(8):
            gy = py + (-4.3 + gi * 1.23)
            add_beveled_box(bm, uv, (3.28, 0.94, 0.28), Matrix.Translation((px, gy, 3.42)),
                            mat_idx=MAT_TRACK, bevel_w=0.05, uv_scale=0.12)
        for end_s in (-1.0, 1.0):
            for ang_deg in (-56.0, -28.0, 0.0, 28.0, 56.0):
                ar = math.radians(ang_deg)
                gy = py + end_s * (track_len * 0.88 + (rad_end + 0.14) * math.cos(ar))
                gz = (z_mid + 0.15) + (rad_end + 0.14) * math.sin(ar)
                rot_x = math.radians(90.0 - end_s * ang_deg)
                add_beveled_box(
                    bm, uv, (3.28, 0.88, 0.28),
                    Matrix.Translation((px, gy, gz)) @ Matrix.Rotation(rot_x, 4, "X"),
                    mat_idx=MAT_TRACK, bevel_w=0.05, uv_scale=0.12,
                )

        # Heavy twin hydraulic axle struts tying pod into main chassis belly
        for ay in (-2.2, 2.2):
            add_beam_between(bm, uv, (px - sx * 1.2, py + ay, 2.2), (sx * 4.4, py + ay, 3.8),
                             1.1, 1.2, mat_idx=MAT_TRACK, bevel_w=0.10)

    # 2. ICONIC SLOPED TRAPEZOIDAL ARMORED FORTRESS HULL (Z = 3.2m .. 18.2m)
    #    Classic Episode IV profile: narrow forward-raked ironclad prow (-Y) overhanging lower ramp!
    # Lower structural underbelly chassis box
    add_tapered_box(bm, uv, (11.2, 27.6), (12.8, 30.8), 3.0, 5.4,
                    Matrix.Translation((0.0, 0.6, 0.0)), mat_idx=MAT_TRIM, bevel_w=0.28, uv_scale=0.05)

    # Multi-section lofted iconic trapezoidal Sandcrawler hull with forward-leaning prow!
    hull_slices = [
        # (z, x_half, y_front, y_back, chamfer)
        (5.0,  6.7, -14.2, 16.2, 0.9),
        (8.6,  7.4, -17.6, 17.2, 1.1),
        (13.2, 6.4, -18.8, 16.4, 1.0),
        (17.6, 5.0, -16.8, 15.2, 0.85),
        (18.4, 4.4, -15.6, 14.4, 0.75),
    ]
    hull_rings = []
    for z, xh, yf, yb, ch in hull_slices:
        ring = [
            (-xh + ch, yf, z), (xh - ch, yf, z),
            (xh, yf + ch, z), (xh, yb - ch, z),
            (xh - ch, yb, z), (-xh + ch, yb, z),
            (-xh, yb - ch, z), (-xh, yf + ch, z),
        ]
        hull_rings.append(ring)
    add_lofted_solid(bm, uv, hull_rings, mat_idx=MAT_HULL, uv_scale=0.048, cap_bot=True, cap_top=True, smooth=False)

    # Layered horizontal armored rib-belt strakes & vertical riveted flank stiffeners
    for sgn in (-1.0, 1.0):
        # Prominent horizontal mid-hull bumper belt overhanging tracks
        add_beveled_box(bm, uv, (0.95, 32.6, 1.35), Matrix.Translation((sgn * 7.35, -0.3, 8.6)),
                        mat_idx=MAT_TRIM, bevel_w=0.14, uv_scale=0.06)
        add_beveled_box(bm, uv, (0.72, 31.8, 0.90), Matrix.Translation((sgn * 6.55, -0.8, 13.0)),
                        mat_idx=MAT_TRIM, bevel_w=0.10, uv_scale=0.06)
        # Staggered vertical exterior armor ribs & patch plates along sloped flanks
        for yi in range(-13, 15, 4):
            p_lo = (sgn * 7.25, float(yi), 8.6)
            p_hi = (sgn * 5.05, float(yi) * 0.95, 17.5)
            add_beam_between(bm, uv, p_lo, p_hi, 0.62, 0.55, mat_idx=MAT_TRIM, bevel_w=0.07, uv_scale=0.08)
        # Welded rust patch armor plates & recessed inspection hatches on sides
        for py_p, pz_p, pw_p, ph_p in [(-8.5, 11.4, 4.4, 2.4), (1.5, 10.8, 5.2, 2.8), (9.8, 11.8, 4.6, 2.5), (-3.2, 15.2, 4.2, 2.0)]:
            px_p = 7.4 - (pz_p - 8.6) * 0.255
            xf_p = Matrix.Translation((sgn * (px_p + 0.12), py_p, pz_p)) @ Matrix.Rotation(math.radians(sgn * 14.5), 4, "Y")
            add_beveled_box(bm, uv, (0.36, pw_p, ph_p), xf_p, mat_idx=MAT_HULL, bevel_w=0.05, uv_scale=0.07)

    # 3. FRONT MAGNETIC LOADING CHUTE, BOARDING RAMP & GLOWING AMBER BRIDGE VISOR (-Y PROW)
    # Recessed dark bow bay frame
    add_beveled_box(bm, uv, (6.8, 2.2, 5.4), Matrix.Translation((0.0, -15.4, 5.8)),
                    mat_idx=MAT_TRACK, bevel_w=0.14, uv_scale=0.08)
    # Glowing warm-amber interior cargo chute light recessed inside bow bay
    add_beveled_box(bm, uv, (5.2, 0.6, 3.8), Matrix.Translation((0.0, -16.1, 6.0)),
                    mat_idx=MAT_WIN, bevel_w=0.05, uv_scale=0.15)
    # Hinged lower heavy armored loading ramp sloping down from prow toward desert floor
    xf_ramp = Matrix.Translation((0.0, -18.2, 2.2)) @ Matrix.Rotation(math.radians(32.0), 4, "X")
    add_beveled_box(bm, uv, (6.2, 5.8, 0.65), xf_ramp, mat_idx=MAT_TRIM, bevel_w=0.10, uv_scale=0.07)
    # Flanking magnetic hoist gantry arms & hydraulic ramp chains
    for sx in (-3.4, 3.4):
        add_beam_between(bm, uv, (sx, -16.5, 9.2), (sx, -19.8, 7.6), 0.75, 0.85, mat_idx=MAT_TRIM, bevel_w=0.08)
        add_beam_between(bm, uv, (sx * 0.9, -16.2, 8.2), (sx * 0.9, -20.0, 1.4), 0.26, 0.26, mat_idx=MAT_TRACK, bevel_w=0.04)

    # Iconic Overhanging Armored Bridge Brow Hood & Recessed Glowing Warm-Amber Viewport Slit (Z ~ 15.2..16.8m)
    xf_brow = Matrix.Translation((0.0, -18.3, 16.6)) @ Matrix.Rotation(math.radians(-18.0), 4, "X")
    add_beveled_box(bm, uv, (8.6, 2.4, 1.05), xf_brow, mat_idx=MAT_TRIM, bevel_w=0.14, uv_scale=0.07)
    # Lower armored chin ledge beneath viewport
    add_beveled_box(bm, uv, (8.2, 1.8, 0.85), Matrix.Translation((0.0, -18.2, 14.3)),
                    mat_idx=MAT_TRIM, bevel_w=0.12, uv_scale=0.07)
    # Glowing recessed warm-amber Jawa bridge cockpit slit (bright unmistakable Episode IV glow!)
    xf_vp = Matrix.Translation((0.0, -18.55, 15.35)) @ Matrix.Rotation(math.radians(16.0), 4, "X")
    add_beveled_box(bm, uv, (7.8, 0.72, 1.55), xf_vp, mat_idx=MAT_WIN, bevel_w=0.04, uv_scale=0.16)
    # Vertical armored window mullions dividing the glowing amber viewport slit
    for mx in (-2.5, -0.85, 0.85, 2.5):
        add_beveled_box(bm, uv, (0.22, 0.82, 1.65),
                        Matrix.Translation((mx, -18.70, 15.35)) @ Matrix.Rotation(math.radians(16.0), 4, "X"),
                        mat_idx=MAT_TRACK, bevel_w=0.03)

    # Extra Hero Sandcrawler Greebles: Flank Droid-Intake Hatches, Side Ladders, Roof Ventilator Fans & Fuel Drums
    for sgn in (-1.0, 1.0):
        # Recessed beveled side salvage hatch door & glowing amber worklamp
        xf_sh = Matrix.Translation((sgn * 7.25, -0.5, 6.6))
        add_beveled_box(bm, uv, (0.8, 4.4, 3.0), xf_sh, mat_idx=MAT_TRACK, bevel_w=0.10)
        add_beveled_box(bm, uv, (0.4, 3.4, 2.2), Matrix.Translation((sgn * 7.55, -0.5, 6.6)), mat_idx=MAT_TRIM, bevel_w=0.06)
        add_beveled_box(bm, uv, (0.35, 1.2, 0.35), Matrix.Translation((sgn * 7.58, -0.5, 8.2)), mat_idx=MAT_WIN, bevel_w=0.03)
        # Hull climbing maintenance ladder rails + rungs on both flanks
        for ly in (-5.2, -4.1):
            add_beam_between(bm, uv, (sgn * 7.55, ly, 4.8), (sgn * 5.25, ly, 17.6), 0.14, 0.14, mat_idx=MAT_TRACK, bevel_w=0.02)
        for lr in range(8):
            ft = lr / 7.0
            lx = sgn * (7.55 - ft * 2.30)
            lz = 5.4 + ft * 11.8
            add_beam_between(bm, uv, (lx, -5.2, lz), (lx, -4.1, lz), 0.12, 0.12, mat_idx=MAT_TRACK, bevel_w=0.02)
        # Rear hull fuel/fusion coolant drums (24-seg) tucked along upper flank deck
        for fy_d in (5.2, 8.8):
            xf_fd = Matrix.Translation((sgn * 4.4, fy_d, 18.8)) @ Matrix.Rotation(math.radians(90.0), 4, "X")
            add_lathe(bm, uv, [(0.82, -1.35), (0.94, -1.15), (0.94, 1.15), (0.82, 1.35)],
                      segs=24, mat_idx=MAT_TRIM, xform=xf_fd, cap_bot=True, cap_top=True)
    # 3 Dorsal 24-seg Armored Reactor Cooling Fan Housings & Roof Pipe Runs
    for vy in (-3.2, 0.2, 6.6):
        add_lathe(bm, uv, [(1.65, 19.5), (1.52, 20.6), (1.15, 20.6), (1.15, 20.1)],
                  segs=24, mat_idx=MAT_TRACK, xform=Matrix.Translation((-1.6, vy, 0.0)), cap_bot=False, cap_top=True)
    add_curved_pipe(bm, uv, [(-1.6, 6.6, 20.1), (-1.6, 10.2, 20.1), (-2.4, 11.4, 19.8)], 0.34, segs=24, mat_idx=MAT_TRIM)

    # 4. UPPER COMMAND DECK, SALVAGE CRANE, EXHAUST STACKS & REAR ENGINE BAY (Z = 18..22m)
    # Stepped dorsal armor deckhouse & hatch copulas
    add_tapered_box(bm, uv, (7.8, 22.0), (6.6, 18.8), 18.0, 19.6,
                    Matrix.Translation((0.0, -0.4, 0.0)), mat_idx=MAT_TRIM, bevel_w=0.22, uv_scale=0.06)
    add_beveled_box(bm, uv, (5.2, 6.4, 1.4), Matrix.Translation((0.0, -8.2, 20.1)),
                    mat_idx=MAT_HULL, bevel_w=0.16, uv_scale=0.07)

    # Articulated Roof Salvage Jib Crane (rotating turntable + jib boom + winch drum + hook)
    cr_base = Vector((1.6, 2.4, 19.5))
    add_lathe(bm, uv, [(2.1, 0.0), (2.1, 0.9), (1.7, 1.3)], segs=24, mat_idx=MAT_TRACK, xform=Matrix.Translation(cr_base))
    add_beveled_box(bm, uv, (2.6, 3.2, 1.5), Matrix.Translation((1.6, 2.4, 21.1)), mat_idx=MAT_TRIM, bevel_w=0.12)
    # Boom lattice arm extending forward-starboard
    p_boom0 = Vector((1.6, 2.2, 21.6))
    p_boom1 = Vector((5.8, -5.8, 24.4))
    for off_x in (-0.42, 0.42):
        add_beam_between(bm, uv, p_boom0 + Vector((off_x, 0, 0)), p_boom1 + Vector((off_x * 0.5, 0, 0)),
                         0.24, 0.28, mat_idx=MAT_TRACK, bevel_w=0.04)
    add_beam_between(bm, uv, p_boom0 + Vector((0, 0, 0.7)), p_boom1 + Vector((0, 0, 0.45)),
                     0.22, 0.24, mat_idx=MAT_TRACK, bevel_w=0.04)
    # Cross-bracing on crane boom
    for bi in range(4):
        t0, t1 = bi / 4.0, (bi + 1) / 4.0
        add_beam_between(bm, uv, p_boom0.lerp(p_boom1, t0), p_boom0.lerp(p_boom1, t1) + Vector((0, 0, 0.55)),
                         0.16, 0.16, mat_idx=MAT_TRIM, bevel_w=0.03)
    # Winch cable + magnetic salvage grabber block hanging below jib tip
    add_tube_between(bm, uv, p_boom1, p_boom1 - Vector((0, 0, 4.2)), 0.10, 0.10, segs=24, mat_idx=MAT_TRACK)
    add_lathe(bm, uv, [(0.85, 0.0), (0.95, 0.4), (0.65, 0.9)], segs=24, mat_idx=MAT_TRIM,
              xform=Matrix.Translation(p_boom1 - Vector((0, 0, 4.9))))

    # Twin 24-seg Heavy Industrial Exhaust Stacks & Soot Shrouds on rear roof
    for sx in (-2.4, 2.4):
        xf_ex = Matrix.Translation((sx, 11.4, 18.8))
        add_lathe(
            bm, uv,
            [(1.25, 0.0), (1.10, 0.6), (0.92, 4.4), (1.12, 4.6), (1.12, 5.1), (0.86, 5.2)],
            segs=24, mat_idx=MAT_TRACK, xform=xf_ex, cap_bot=False, cap_top=True,
        )
        # Flanged exhaust pipe elbow running into rear engine deck
        add_curved_pipe(
            bm, uv,
            [(sx, 11.4, 19.8), (sx, 13.8, 19.4), (sx, 15.0, 17.5), (sx, 15.0, 14.5)],
            0.46, segs=24, mat_idx=MAT_TRIM,
        )

    # Dorsal Communication Mast & Parabolic Salvage Radar Dish (24-seg)
    add_tube_between(bm, uv, (-2.6, -5.8, 19.4), (-2.6, -5.8, 24.8), 0.34, 0.14, segs=24, mat_idx=MAT_TRACK)
    xf_dish = Matrix.Translation((-2.6, -6.2, 23.2)) @ Matrix.Rotation(math.radians(65.0), 4, "X")
    add_lathe(bm, uv, [(0.25, 0.0), (1.25, 0.25), (1.75, 0.72), (1.62, 0.78), (0.35, 0.16)],
              segs=24, mat_idx=MAT_TRIM, xform=xf_dish, cap_bot=True, cap_top=False)

    # Rear Armored Engine Radiator Deck (+Y Stern) with louvers & glowing warm vent slits
    add_beveled_box(bm, uv, (8.4, 1.6, 5.2), Matrix.Translation((0.0, 16.5, 11.2)),
                    mat_idx=MAT_TRACK, bevel_w=0.14)
    add_beveled_box(bm, uv, (6.8, 0.5, 3.6), Matrix.Translation((0.0, 17.1, 11.2)),
                    mat_idx=MAT_WIN, bevel_w=0.04, uv_scale=0.15)
    for vz in range(5):
        add_beveled_box(bm, uv, (7.4, 0.65, 0.28), Matrix.Translation((0.0, 17.35, 9.8 + vz * 0.72)),
                        mat_idx=MAT_TRIM, bevel_w=0.04)

    obj = finalize_mesh_obj("Tatooine_Sandcrawler", bm, mats, split_angle_deg=35.0)
    out_glb = os.path.join(repo_root, "assets", "env", "tatooine_sandcrawler.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 6. ASSET 3: STARKILLER OSCILLATOR TRENCH WALL & TURBOLASER PARAPET
#             assets/env/starkiller_trench_wall_aaa.glb (~16-20k tris, Z=-5m)
# ===========================================================================

def generate_starkiller_shared_textures(repo_root, tex_dir, tag="sk"):
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}
    snow_rgb = _load_terrain_rgb(repo_root, "starkiller_snow.jpg", 1024, [0.826, 0.874, 0.946])
    snow_tint = np.array([0.84, 0.89, 0.96], dtype=np.float32)

    # 1. 2K First Order Dark-Gunmetal Polygonal Titanium Armor
    S = 2048
    seam, bevel, pvar, pheight, rivet, ldust = _build_panel_grid(
        S, seed=3101 if tag == "sk" else 4101, row_range=(88, 176), col_range=(96, 200), hatch_prob=0.22
    )
    fbm1 = _fbm_tileable(S, 8, 5, seed=3113)
    fbm2 = _fbm_tileable(S, 52, 3, seed=3127)
    streaks = _make_vertical_streaks(S, freq_x=28, seed=3143)

    c_dk = np.array([0.155, 0.168, 0.192], dtype=np.float32)
    c_lt = np.array([0.265, 0.285, 0.315], dtype=np.float32)
    m_fo = np.clip(0.5 + pvar * 2.5 + (fbm1 - 0.5) * 0.35, 0.0, 1.0)
    alb = c_dk[None, None, :] * (1.0 - m_fo[..., None]) + c_lt * m_fo[..., None]
    alb *= (1.0 - seam[..., None] * 0.48) * (1.0 - rivet[..., None] * 0.22)
    alb += bevel[..., None] * np.array([0.08, 0.088, 0.102], dtype=np.float32)
    frost = np.clip(ldust * 0.36 + seam * 0.28 + np.clip(fbm1 - 0.70, 0.0, 1.0) * 0.85, 0.0, 0.30)
    alb = alb * (1.0 - frost[..., None]) + snow_tint * frost[..., None]
    soot = np.clip((streaks * 0.55 + fbm1 * 0.45 - 0.56) * 1.4, 0.0, 0.34)
    alb *= (1.0 - soot[..., None] * 0.32)

    nrm = _height_to_normal(
        pheight * 0.34 - seam * 0.78 - rivet * 0.34 + bevel * 0.28 + (fbm2 - 0.5) * 0.14,
        strength=3.7,
    )
    orm = np.stack([
        np.clip(1.0 - seam * 0.46 - rivet * 0.16 - soot * 0.18, 0.30, 1.0),
        np.clip(0.32 + frost * 0.40 + soot * 0.22 + seam * 0.18 - bevel * 0.10, 0.18, 0.88),
        np.clip(0.78 - frost * 0.58 - soot * 0.20 - seam * 0.16 + bevel * 0.10, 0.12, 0.94),
    ], axis=-1)
    paths["armor_alb"] = os.path.join(tex_dir, f"{tag}_armor_alb.jpg")
    paths["armor_nrm"] = os.path.join(tex_dir, f"{tag}_armor_nrm.jpg")
    paths["armor_orm"] = os.path.join(tex_dir, f"{tag}_armor_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 10, 234).astype(np.uint8), paths["armor_alb"], 88)
    _save_jpg(nrm, paths["armor_nrm"], 88)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), paths["armor_orm"], 86)

    # 2. 1K Dark Industrial Thermal Pipes, Louver Baffles & Turbolaser Steel
    SM = 1024
    yy_m, _ = np.mgrid[0:SM, 0:SM]
    ms, mb, mv, mh, mr, _ = _build_panel_grid(SM, seed=3201, row_range=(56, 112), col_range=(64, 128), hatch_prob=0.20)
    mf1 = _fbm_tileable(SM, 10, 4, seed=3217)
    louv = ((yy_m % 20) < 4).astype(np.float32) * 0.56
    mg = np.clip(ms * 0.72 + louv * 0.55, 0.0, 1.0)
    malb = np.array([0.12, 0.132, 0.150], dtype=np.float32)[None, None, :] * (1.0 + mv[..., None] * 0.70)
    malb *= (1.0 - mg[..., None] * 0.46)
    malb += mb[..., None] * 0.06
    mnrm = _height_to_normal(mh * 0.28 - mg * 0.74 + mb * 0.24 + (mf1 - 0.5) * 0.14, strength=3.7)
    morm = np.stack([
        np.clip(1.0 - mg * 0.46, 0.26, 1.0),
        np.clip(0.34 + mg * 0.24 - mb * 0.10, 0.18, 0.88),
        np.clip(0.84 - mg * 0.20 + mb * 0.08, 0.22, 0.95),
    ], axis=-1)
    paths["mach_alb"] = os.path.join(tex_dir, f"{tag}_mach_alb.jpg")
    paths["mach_nrm"] = os.path.join(tex_dir, f"{tag}_mach_nrm.jpg")
    paths["mach_orm"] = os.path.join(tex_dir, f"{tag}_mach_orm.jpg")
    _save_jpg(np.clip(malb * 255.0, 8, 200).astype(np.uint8), paths["mach_alb"], 88)
    _save_jpg(mnrm, paths["mach_nrm"], 88)
    _save_jpg(np.clip(morm * 255.0, 0, 255).astype(np.uint8), paths["mach_orm"], 86)

    # 3. 1K Wind-Drifted Ilum Snow Banks & Frosted Glacial Ledges
    sf1 = _fbm_tileable(SM, 6, 5, seed=3301)
    sf2 = _fbm_tileable(SM, 32, 3, seed=3319)
    salb = snow_rgb * 0.55 + np.stack([
        np.clip(0.83 + sf1 * 0.13, 0.74, 0.98),
        np.clip(0.88 + sf1 * 0.10, 0.80, 0.99),
        np.clip(0.94 + sf1 * 0.05, 0.88, 1.00),
    ], axis=-1) * 0.45
    snrm = _height_to_normal(sf1 * 0.65 + sf2 * 0.35, strength=2.6)
    sorm = np.stack([
        np.clip(0.84 + sf1 * 0.16, 0.72, 1.0),
        np.clip(0.56 + (sf2 - 0.5) * 0.18, 0.40, 0.78),
        np.full((SM, SM), 0.02, dtype=np.float32),
    ], axis=-1)
    paths["snow_alb"] = os.path.join(tex_dir, f"{tag}_snow_alb.jpg")
    paths["snow_nrm"] = os.path.join(tex_dir, f"{tag}_snow_nrm.jpg")
    paths["snow_orm"] = os.path.join(tex_dir, f"{tag}_snow_orm.jpg")
    _save_jpg(np.clip(salb * 255.0, 0, 255).astype(np.uint8), paths["snow_alb"], 88)
    _save_jpg(snrm, paths["snow_nrm"], 88)
    _save_jpg(np.clip(sorm * 255.0, 0, 255).astype(np.uint8), paths["snow_orm"], 86)

    # 4. 512 Fierce Crimson-Amber Trench Warning Strips & Solar Containment Plasma Slits
    SE = 512
    ty, tx = np.mgrid[0:SE, 0:SE].astype(np.float32) / float(SE)
    tn = _fbm_tileable(SE, 10, 4, seed=3401)
    slats = (np.abs(((ty * 10.0) % 1.0) - 0.5) < 0.38).astype(np.float32)
    ribs = (np.abs(((tx * 6.0) % 1.0) - 0.5) < 0.44).astype(np.float32)
    hot = np.clip((0.36 + 0.64 * slats * ribs) * (0.74 + 0.26 * tn), 0.16, 1.0)
    if tag == "sk_pit":
        # Fiery molten orange-gold solar containment glow
        t_emi = np.stack([
            np.clip(hot * 1.25, 0.0, 1.0),
            np.clip(np.power(hot, 1.35) * 0.76, 0.0, 1.0),
            np.clip(np.power(hot, 2.6) * 0.24, 0.0, 1.0),
        ], axis=-1)
    else:
        # Vivid crimson-amber First Order trench warning light strips
        t_emi = np.stack([
            np.clip(hot * 1.25, 0.0, 1.0),
            np.clip(np.power(hot, 1.75) * 0.44, 0.0, 1.0),
            np.clip(np.power(hot, 3.2) * 0.12, 0.0, 1.0),
        ], axis=-1)
    t_alb = np.array([0.09, 0.04, 0.03], dtype=np.float32)[None, None, :] * (1.0 - slats[..., None] * 0.65) + t_emi * 0.85
    paths["glow_alb"] = os.path.join(tex_dir, f"{tag}_glow_alb.jpg")
    paths["glow_emi"] = os.path.join(tex_dir, f"{tag}_glow_emi.jpg")
    _save_jpg(np.clip(t_alb * 255.0, 0, 255).astype(np.uint8), paths["glow_alb"], 88)
    _save_jpg(np.clip(t_emi * 255.0, 0, 255).astype(np.uint8), paths["glow_emi"], 88)
    return paths


def build_starkiller_trench_wall(repo_root, tmp_dir):
    clear_scene()
    tp = generate_starkiller_shared_textures(repo_root, os.path.join(tmp_dir, "tex_sk_trench"), tag="sk_wall")
    MAT_ARMOR = 0
    MAT_MACH = 1
    MAT_SNOW = 2
    MAT_GLOW = 3
    mats = [
        make_pbr_mat("Mat_SKWall_FOArmor", tp["armor_alb"], tp["armor_nrm"], tp["armor_orm"], nrm_strength=1.22),
        make_pbr_mat("Mat_SKWall_Machinery", tp["mach_alb"], tp["mach_nrm"], tp["mach_orm"], nrm_strength=1.20),
        make_pbr_mat("Mat_SKWall_SnowDrift", tp["snow_alb"], tp["snow_nrm"], tp["snow_orm"], nrm_strength=1.08),
        make_pbr_mat("Mat_SKWall_CrimsonWarn", tp["glow_alb"], emi_path=tp["glow_emi"], metallic=0.20, roughness=0.30, emi_str=4.2),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    Z_MIN = -5.00

    # 1. DEEP -5.0m CLIFF SKIRT & MONUMENTAL SLOPED FIRST ORDER BASTION WALL
    #    Trench face looks toward -Y; bastion spans X=-34..+34, Z=-5..+36m
    # Heavy subterranean foundation skirt & lower glacis base (-5.0 .. +9.0m)
    add_tapered_box(bm, uv, (68.0, 34.0), (64.0, 28.5), Z_MIN, 9.0,
                    Matrix.Translation((0.0, 2.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.55, segs=2, uv_scale=0.03)
    # Recessed central core wall backing behind pipe gallery (Z = 8.5 .. 27.0m)
    add_tapered_box(bm, uv, (62.0, 23.0), (58.0, 20.5), 8.5, 27.0,
                    Matrix.Translation((0.0, 4.5, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.45, uv_scale=0.03)
    # Overhanging upper armored parapet cornice bastion (Z = 26.0 .. 35.5m)
    add_tapered_box(bm, uv, (64.0, 24.5), (60.0, 22.0), 26.0, 35.5,
                    Matrix.Translation((0.0, 3.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.55, segs=2, uv_scale=0.03)

    # 5 Monumental Projecting Sloped Trapezoidal Buttress Pilasters (Z = -5.0 .. 36.2m)
    buttress_xs = [-29.0, -14.5, 0.0, 14.5, 29.0]
    for bx in buttress_xs:
        w_bot = 6.8 if bx == 0.0 else 5.4
        w_top = 4.6 if bx == 0.0 else 3.8
        add_tapered_box(bm, uv, (w_bot, 14.5), (w_top, 8.8), Z_MIN, 36.2,
                        Matrix.Translation((bx, -9.8, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.35, segs=2,
                        uv_scale=0.035, top_offset_xy=(0.0, 2.2))
        # Armored rib cap fin projecting from pilaster face
        add_tapered_box(bm, uv, (w_top * 0.55, 3.4), (w_top * 0.42, 1.8), 4.0, 34.0,
                        Matrix.Translation((bx, -15.0, 0.0)), mat_idx=MAT_MACH, bevel_w=0.18,
                        top_offset_xy=(0.0, 3.2))
        # Vertical glowing crimson warning indicator slit recessed in each pilaster face
        add_beveled_box(bm, uv, (0.75, 0.55, 9.5),
                        Matrix.Translation((bx, -15.4, 15.0)) @ Matrix.Rotation(math.radians(-8.0), 4, "X"),
                        mat_idx=MAT_GLOW, bevel_w=0.06, uv_scale=0.14)

    # Rear retaining wall buttresses (+Y cliff anchor, Z = -5.0 .. 32.0m)
    for bx in (-22.0, 0.0, 22.0):
        add_tapered_box(bm, uv, (8.0, 10.0), (5.5, 5.5), Z_MIN, 32.0,
                        Matrix.Translation((bx, 16.5, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.35)

    # 2. RECESSED THERMAL CONDUIT PIPE GALLERY & CRIMSON WARNING STRIPS (4 Bays)
    # 3 massive horizontal 24-seg flanged thermal conduit pipes spanning entire recessed trench bay!
    for pz, py_p, rad in [(12.2, -9.4, 1.25), (16.8, -8.8, 1.48), (21.6, -8.2, 1.18)]:
        add_tube_between(bm, uv, (-31.5, py_p, pz), (31.5, py_p, pz), rad, rad, segs=24, mat_idx=MAT_MACH, uv_scale=0.06)
        # Heavy bolted pipe expansion flange collars along the span
        for fx in range(-26, 28, 7):
            xf_fl = Matrix.Translation((float(fx), py_p, pz)) @ Matrix.Rotation(math.radians(90.0), 4, "Y")
            add_lathe(
                bm, uv,
                [(rad * 1.02, -0.55), (rad * 1.28, -0.40), (rad * 1.28, 0.40), (rad * 1.02, 0.55)],
                segs=24, mat_idx=MAT_ARMOR, xform=xf_fl, cap_bot=False, cap_top=False,
            )

    # Per-bay recessed louver grilles, vertical feeder risers & glowing crimson/amber warning strips
    bay_centers = [-21.75, -7.25, 7.25, 21.75]
    for bcx in bay_centers:
        # Dark recessed radiator bay frame
        add_beveled_box(bm, uv, (9.6, 2.2, 15.5), Matrix.Translation((bcx, -7.4, 17.0)),
                        mat_idx=MAT_MACH, bevel_w=0.14)
        # 5 horizontal armored radiator louver blades
        for li in range(5):
            add_beveled_box(bm, uv, (8.8, 1.2, 0.55),
                            Matrix.Translation((bcx, -8.2, 11.2 + li * 2.8)) @ Matrix.Rotation(math.radians(22.0), 4, "X"),
                            mat_idx=MAT_ARMOR, bevel_w=0.06)
        # Curved vertical conduit feeder pipe arcing from main manifold down into lower glacis
        add_curved_pipe(
            bm, uv,
            [(bcx - 2.6, -8.8, 16.8), (bcx - 2.6, -11.4, 14.5), (bcx - 2.6, -12.6, 8.5), (bcx - 2.6, -13.2, 2.0)],
            0.68, segs=24, mat_idx=MAT_MACH,
        )
        # Secondary high-pressure vertical thermal accumulator drum (24-seg) & cross-manifold inside each bay!
        add_lathe(
            bm, uv, [(1.15, 8.8), (1.35, 9.6), (1.35, 22.8), (1.10, 23.6)],
            segs=24, mat_idx=MAT_ARMOR, xform=Matrix.Translation((bcx + 2.8, -8.5, 0.0)), cap_bot=True, cap_top=True,
        )
        add_tube_between(bm, uv, (bcx + 2.8, -8.5, 14.8), (bcx - 2.6, -8.8, 16.8), 0.42, 0.42, segs=24, mat_idx=MAT_MACH)
        # Upper & lower glowing crimson-amber trench-wall warning strips!
        add_beveled_box(bm, uv, (9.8, 0.65, 1.45), Matrix.Translation((bcx, -9.8, 28.4)),
                        mat_idx=MAT_GLOW, bevel_w=0.06, uv_scale=0.12)
        add_beveled_box(bm, uv, (9.2, 0.65, 1.15), Matrix.Translation((bcx, -12.4, 6.2)),
                        mat_idx=MAT_GLOW, bevel_w=0.06, uv_scale=0.12)
        # Protective beveled visor hoods above warning strips + recessed crimson telemetry slit in bay
        add_beveled_box(bm, uv, (10.4, 1.4, 0.55), Matrix.Translation((bcx, -10.2, 29.4)),
                        mat_idx=MAT_ARMOR, bevel_w=0.08)
        add_beveled_box(bm, uv, (5.4, 0.45, 0.65), Matrix.Translation((bcx, -8.35, 24.4)),
                        mat_idx=MAT_GLOW, bevel_w=0.04, uv_scale=0.14)

    # Mid-Trench Armored Maintenance Catwalk Deck & Safety Stanchions spanning trench face!
    add_beveled_box(bm, uv, (60.0, 2.4, 0.55), Matrix.Translation((0.0, -11.4, 9.2)),
                    mat_idx=MAT_MACH, bevel_w=0.06, uv_scale=0.06)
    add_beam_between(bm, uv, (-29.5, -12.5, 10.6), (29.5, -12.5, 10.6), 0.18, 0.18, mat_idx=MAT_ARMOR, bevel_w=0.03)
    for sx_st in range(-28, 30, 4):
        add_beam_between(bm, uv, (float(sx_st), -12.5, 9.2), (float(sx_st), -12.5, 10.8), 0.16, 0.16, mat_idx=MAT_ARMOR, bevel_w=0.02)

    # 3. SMOOTH WIND-SWEPT SNOW-DRIFTED UPPER LEDGES & PARAPET BATTLEMENTS (Z = 35..39m)
    snow_drifts = [
        ((-21.5, -3.6, 35.4), (9.8, 5.4, 1.35), (2, -4, 4), 3501),
        ((21.5,  -3.6, 35.4), (9.8, 5.6, 1.40), (-2, 4, -5), 3511),
        ((-22.0,  7.4, 35.6), (12.2, 6.8, 1.75), (3, 2, -4), 3521),
        ((22.0,   7.6, 35.6), (12.2, 6.8, 1.75), (-3, -2, 6), 3531),
        ((0.0,   10.8, 35.6), (15.5, 5.6, 1.65), (2, 0, 2), 3541),
        ((-21.8, -12.4, 8.6), (6.4, 2.2, 0.92), (5, 2, -3), 3551),
        ((21.8,  -12.4, 8.6), (6.4, 2.2, 0.92), (-4, 3, 4), 3561),
    ]
    for cpos, rads, tilt, sseed in snow_drifts:
        add_sculpted_rock_slab(
            bm, uv, cpos, rads, mat_idx=MAT_SNOW, segs_u=24, segs_v=12,
            seed=sseed, uv_scale=0.07, tilt_deg=tilt, z_floor=cpos[2] - rads[2] * 0.35,
        )

    # Crenellated First Order beveled armored parapet battlements + access bunker + right sensor radar dish
    for px in (-24.5, -15.5, 15.5, 24.5):
        add_tapered_box(bm, uv, (7.4, 3.6), (6.4, 2.4), 35.2, 38.6,
                        Matrix.Translation((px, -6.4, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.18)
    # Right parapet armored command hatch bunker & parabolic tracking radar dish (24-seg)
    add_tapered_box(bm, uv, (8.4, 7.6), (6.6, 6.0), 35.2, 40.4,
                    Matrix.Translation((21.0, 2.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.22)
    add_beveled_box(bm, uv, (4.8, 0.6, 1.2), Matrix.Translation((21.0, -1.6, 38.2)), mat_idx=MAT_GLOW, bevel_w=0.04)
    xf_rad = Matrix.Translation((21.0, 1.2, 42.4)) @ Matrix.Rotation(math.radians(68.0), 4, "X")
    add_lathe(bm, uv, [(0.4, 0.0), (1.8, 0.35), (2.6, 1.05), (2.4, 1.15), (0.45, 0.22)],
              segs=24, mat_idx=MAT_MACH, xform=xf_rad, cap_bot=True, cap_top=False)
    # Side comms/sensor array pylon on left parapet wing
    add_tapered_box(bm, uv, (4.8, 4.8), (3.4, 3.4), 35.2, 39.2,
                    Matrix.Translation((-22.5, 2.5, 0.0)), mat_idx=MAT_MACH, bevel_w=0.18)
    add_tube_between(bm, uv, (-22.5, 2.5, 39.0), (-22.5, 2.5, 46.8), 0.42, 0.16, segs=24, mat_idx=MAT_MACH)
    add_beveled_box(bm, uv, (3.2, 0.45, 1.4), Matrix.Translation((-22.5, 1.8, 44.6)), mat_idx=MAT_ARMOR, bevel_w=0.06)

    # 4. HERO TWIN-BARREL FIRST ORDER HEAVY TURBOLASER TURRET (Z = 35.2 .. 47.6m)
    t_pos = Vector((0.0, -1.2, 35.2))
    xf_t = Matrix.Translation(t_pos) @ Matrix.Rotation(math.radians(-14.0), 4, "Z")

    # Stepped 32-seg circular/octagonal armored barbette pedestal + rotary turret ring
    add_lathe(
        bm, uv,
        [(8.2, 0.0), (7.6, 2.2), (6.8, 2.6), (6.8, 3.6), (6.2, 4.0)],
        segs=32, mat_idx=MAT_ARMOR, xform=xf_t, cap_bot=False, cap_top=True, u_rep=3.0,
    )
    add_lathe(
        bm, uv,
        [(6.95, 2.7), (6.95, 3.4)],
        segs=32, mat_idx=MAT_MACH, xform=xf_t, cap_bot=False, cap_top=False, u_rep=4.0,
    )

    # Angular faceted First Order armored turret casemate hood (sloped trapezoidal hull + rear ammo bustle)
    add_tapered_box(bm, uv, (11.2, 13.8), (8.0, 10.2), 3.8, 10.6,
                    xf_t, mat_idx=MAT_ARMOR, bevel_w=0.38, segs=2, uv_scale=0.05)
    # Rear counter-weight power pack bustle + glowing cooling vent
    add_tapered_box(bm, uv, (8.6, 5.2), (7.2, 3.8), 4.4, 9.6,
                    xf_t @ Matrix.Translation((0.0, 6.8, 0.0)), mat_idx=MAT_MACH, bevel_w=0.22)
    add_beveled_box(bm, uv, (5.8, 0.6, 1.8), xf_t @ Matrix.Translation((0.0, 9.2, 7.0)),
                    mat_idx=MAT_GLOW, bevel_w=0.05, uv_scale=0.14)
    # Flanking armored turret cheek plates & optic rangefinder pod
    for sx in (-1.0, 1.0):
        add_beveled_box(bm, uv, (1.4, 8.8, 4.4),
                        xf_t @ Matrix.Translation((sx * 5.2, -0.8, 6.8)) @ Matrix.Rotation(math.radians(sx * 14.0), 4, "Y"),
                        mat_idx=MAT_ARMOR, bevel_w=0.18)
    # Dorsal sensor optic cupola + crimson targeting slit
    add_tapered_box(bm, uv, (3.4, 4.2), (2.4, 3.0), 10.4, 12.4,
                    xf_t @ Matrix.Translation((2.0, 0.6, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.14)
    add_beveled_box(bm, uv, (1.8, 0.45, 0.55), xf_t @ Matrix.Translation((2.0, -1.1, 11.4)),
                    mat_idx=MAT_GLOW, bevel_w=0.03)

    # Recessed twin elevation gun-mantlet shroud facing -Y
    add_beveled_box(bm, uv, (6.4, 3.4, 3.8), xf_t @ Matrix.Translation((0.0, -5.8, 7.2)),
                    mat_idx=MAT_MACH, bevel_w=0.16)

    # Twin Massive 28-seg Heavy Turbolaser Barrels angled upward (elevated +14 deg toward -Y sky!)
    for sx in (-1.95, 1.95):
        p0 = xf_t @ Vector((sx, -5.2, 7.4))
        p1 = xf_t @ Vector((sx, -21.8, 11.6))
        # Main tapered barrel tube (28-seg)
        add_tube_between(bm, uv, p0, p1, 0.96, 0.52, segs=28, mat_idx=MAT_MACH, uv_scale=0.08)
        # Heavy armored recoil sleeve & cooling jacket
        add_tube_between(bm, uv, p0.lerp(p1, 0.04), p0.lerp(p1, 0.42), 1.38, 1.24, segs=28, mat_idx=MAT_ARMOR, uv_scale=0.07)
        # Cooling flange rings along mid-barrel
        for f_t in (0.48, 0.56, 0.64):
            add_tube_between(bm, uv, p0.lerp(p1, f_t), p0.lerp(p1, f_t + 0.04), 0.98, 0.98, segs=24, mat_idx=MAT_ARMOR)
        # Flared muzzle brake collar + glowing plasma emitter ring at barrel tip!
        add_tube_between(bm, uv, p0.lerp(p1, 0.88), p1, 0.78, 0.66, segs=24, mat_idx=MAT_ARMOR)
        add_tube_between(bm, uv, p0.lerp(p1, 0.94), p1 + (p1 - p0).normalized() * 0.25, 0.42, 0.36, segs=24, mat_idx=MAT_GLOW)

    obj = finalize_mesh_obj("Starkiller_Trench_Wall_AAA", bm, mats, split_angle_deg=34.0)
    out_glb = os.path.join(repo_root, "assets", "env", "starkiller_trench_wall_aaa.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 7. ASSET 4: STARKILLER SUPERWEAPON SOLAR COLLECTOR APERTURE RIM
#             assets/env/starkiller_collector_pit_aaa.glb (~18-22k tris, Z=-6m)
# ===========================================================================

def build_starkiller_collector_pit(repo_root, tmp_dir):
    clear_scene()
    tp = generate_starkiller_shared_textures(repo_root, os.path.join(tmp_dir, "tex_sk_pit"), tag="sk_pit")
    MAT_ARMOR = 0
    MAT_MACH = 1
    MAT_SNOW = 2
    MAT_GLOW = 3
    mats = [
        make_pbr_mat("Mat_SKPit_FOArmor", tp["armor_alb"], tp["armor_nrm"], tp["armor_orm"], nrm_strength=1.22),
        make_pbr_mat("Mat_SKPit_ContainmentSteel", tp["mach_alb"], tp["mach_nrm"], tp["mach_orm"], nrm_strength=1.20),
        make_pbr_mat("Mat_SKPit_SnowRim", tp["snow_alb"], tp["snow_nrm"], tp["snow_orm"], nrm_strength=1.08),
        make_pbr_mat("Mat_SKPit_SolarGlow", tp["glow_alb"], emi_path=tp["glow_emi"], metallic=0.12, roughness=0.28, emi_str=4.8),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    Z_MIN = -6.00

    # 1. COLOSSAL STEPPED 32-SEG ARMORED CONTAINMENT COLLAR RING (Open Pit Aperture R=36m!)
    #    Outer glacis flares cleanly to R=76m at Z=-6.0m; inner pit liner drops vertically to Z=-6.0m!
    collar_prof = [
        # Inner pit wall climbing from Z=-6.0 up to rim lip Z=29.0
        (36.0, Z_MIN), (36.0, 2.0), (37.6, 3.0), (37.6, 10.5),
        (39.4, 11.8), (39.4, 19.5), (41.2, 21.0), (41.2, 28.5),
        # Upper armored rim parapet deck
        (43.5, 30.2), (52.5, 30.2), (54.8, 27.6),
        # Stepped mid-tier heat-radiator terrace
        (61.5, 24.5), (65.0, 18.0), (69.5, 13.5),
        # Heavy sloped outer armor glacis skirt burying deep to Z=-6.0m
        (76.5, Z_MIN),
    ]
    add_lathe(bm, uv, collar_prof, segs=32, mat_idx=MAT_ARMOR, cap_bot=False, cap_top=False, u_rep=16.0, v_scale=0.025)

    # Bottom closing ring cap at Z = -6.0m (connects inner R=36m to outer R=76.5m)
    bot_in, bot_out = [], []
    for s in range(32):
        a = (2.0 * math.pi * s) / 32.0
        bot_in.append(bm.verts.new((36.0 * math.cos(a), 36.0 * math.sin(a), Z_MIN)))
        bot_out.append(bm.verts.new((76.5 * math.cos(a), 76.5 * math.sin(a), Z_MIN)))
    for s in range(32):
        sn = (s + 1) % 32
        f = bm.faces.new((bot_in[s], bot_out[s], bot_out[sn], bot_in[sn]))
        f.material_index = MAT_MACH
        f.smooth = False
        for lp in f.loops:
            lp[uv].uv = (lp.vert.co.x * 0.02, lp.vert.co.y * 0.02)

    # 2. FIERCE FIERY-ORANGE INNER CONTAINMENT GLOW SLIT RINGS & HEAT-RADIATOR LOUVER RINGS (32-seg)
    for r_g, z0_g, z1_g in [(35.85, 2.6, 6.2), (37.45, 11.4, 15.2), (39.25, 20.6, 24.4)]:
        add_lathe(
            bm, uv, [(r_g, z0_g), (r_g, z1_g)], segs=32, mat_idx=MAT_GLOW,
            cap_bot=False, cap_top=False, u_rep=18.0, v_scale=0.14,
        )
    # Upper stepped heat-radiator louver collar rings on exterior terrace
    for r_l, z_l in [(55.6, 26.8), (58.2, 25.4), (60.8, 24.0)]:
        add_lathe(
            bm, uv, [(r_l - 0.8, z_l - 0.7), (r_l + 0.8, z_l - 0.7), (r_l + 0.8, z_l + 0.9), (r_l - 0.8, z_l + 0.9)],
            segs=32, mat_idx=MAT_MACH, cap_bot=False, cap_top=False, u_rep=20.0, v_scale=0.06,
        )

    # 32 Inward-Projecting Vertical Dark-Steel Containment Baffle Fins lining the inner solar-drain pit!
    for si in range(32):
        a = (2.0 * math.pi * si) / 32.0
        rot_z = Matrix.Rotation(a, 4, "Z")
        add_tapered_box(
            bm, uv, (4.8, 1.55), (3.4, 1.15), 0.5, 29.5,
            rot_z @ Matrix.Translation((37.4, 0.0, 0.0)), mat_idx=MAT_MACH, bevel_w=0.12,
            top_offset_xy=(3.2, 0.0), uv_scale=0.05,
        )

    # 3. 8 RADIATING GIANT MAGNETIC-INDUCTOR PYLONS (Every 45 deg, towering up to Z=56m!)
    for pi in range(8):
        ang = math.radians(pi * 45.0)
        rot_p = Matrix.Rotation(ang, 4, "Z")

        # Massive lower radial foundation pier anchored to Z = -6.0m out to R = 86m
        add_tapered_box(
            bm, uv, (32.0, 17.5), (24.0, 12.8), Z_MIN, 28.0,
            rot_p @ Matrix.Translation((66.0, 0.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.55, segs=1,
            top_offset_xy=(-4.5, 0.0), uv_scale=0.025,
        )
        # Towering inward-leaning magnetic-inductor claw pylon rising from Z=25m to Z=55.5m over pit rim!
        add_tapered_box(
            bm, uv, (18.5, 11.4), (11.5, 7.6), 25.0, 55.5,
            rot_p @ Matrix.Translation((53.5, 0.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.45, segs=1,
            top_offset_xy=(-11.5, 0.0), uv_scale=0.028,
        )
        # Inner cantilevered focusing emitter jaw + twin glowing magnetic inductor rings pointing into pit!
        add_tapered_box(
            bm, uv, (10.5, 6.4), (7.6, 5.2), 45.0, 54.0,
            rot_p @ Matrix.Translation((39.5, 0.0, 0.0)), mat_idx=MAT_MACH, bevel_w=0.28,
            top_offset_xy=(-2.8, 0.0), uv_scale=0.04,
        )
        # Magnetic induction focusing emitter coil nozzle projecting inward from pylon head (24-seg)
        xf_em = rot_p @ Matrix.Translation((34.2, 0.0, 49.0)) @ Matrix.Rotation(math.radians(-90.0), 4, "Y")
        add_lathe(bm, uv, [(2.4, -2.5), (2.7, -1.6), (2.2, 1.2), (1.7, 2.2)],
                  segs=24, mat_idx=MAT_MACH, xform=xf_em, cap_bot=False, cap_top=True)
        add_lathe(bm, uv, [(1.55, 1.8), (1.35, 2.45)], segs=24, mat_idx=MAT_GLOW, xform=xf_em, cap_bot=False, cap_top=True)
        # Fierce fiery-orange inner magnetic-inductor plasma core strips facing pit axis
        add_beveled_box(
            bm, uv, (1.4, 3.6, 22.0),
            rot_p @ Matrix.Translation((40.2, 0.0, 39.0)) @ Matrix.Rotation(math.radians(-20.0), 4, "Y"),
            mat_idx=MAT_GLOW, bevel_w=0.08, uv_scale=0.10,
        )
        # Stepped armor cooling fins along outer pylon spine
        for kz in (31.0, 37.5, 44.0, 50.0):
            kx = 61.0 - (kz - 25.0) * 0.36
            add_beveled_box(
                bm, uv, (4.8, 9.2, 2.2),
                rot_p @ Matrix.Translation((kx, 0.0, kz)), mat_idx=MAT_MACH, bevel_w=0.18,
            )
        # Twin heavy 24-seg plasma-inductor feeder conduits arcing from outer capacitor drums into pylon flanks!
        for sy in (-5.8, 5.8):
            pts_c = [
                rot_p @ Vector((80.0, sy, 12.0)),
                rot_p @ Vector((74.0, sy, 23.5)),
                rot_p @ Vector((64.0, sy * 0.82, 33.0)),
                rot_p @ Vector((52.0, sy * 0.65, 38.0)),
            ]
            add_curved_pipe(bm, uv, pts_c, 1.45, segs=24, mat_idx=MAT_MACH, uv_scale=0.05)
        # Outer cylindrical high-voltage plasma capacitor drum (24-seg) with glowing vent band!
        xf_cap = rot_p @ Matrix.Translation((80.5, 0.0, Z_MIN))
        add_lathe(
            bm, uv, [(6.8, 0.0), (6.8, 17.5), (5.8, 19.2), (4.6, 19.2)],
            segs=24, mat_idx=MAT_MACH, xform=xf_cap, cap_bot=False, cap_top=True, u_rep=2.0,
        )
        add_lathe(bm, uv, [(6.92, 12.2), (6.92, 14.4)], segs=24, mat_idx=MAT_GLOW, xform=xf_cap, cap_bot=False, cap_top=False)

    # 4. 8 SNOW-DUSTED RIM BUTTRESSES, WIND-SWEPT CORNICES & 4 POINT-DEFENSE TURRETS (Offset 22.5 deg)
    # Concentric 32-seg exterior armored safety ring rail crowning the upper collar parapet!
    add_lathe(bm, uv, [(44.2, 30.2), (44.8, 32.0), (44.0, 32.0), (43.6, 30.2)],
              segs=32, mat_idx=MAT_MACH, cap_bot=False, cap_top=False, u_rep=20.0)
    for bi in range(8):
        ang = math.radians(bi * 45.0 + 22.5)
        rot_b = Matrix.Rotation(ang, 4, "Z")

        # Wide sloped First Order retaining buttress burying cleanly to Z = -6.0m (R = 64..90m)
        add_tapered_box(
            bm, uv, (24.0, 22.0), (15.5, 16.5), Z_MIN, 22.0,
            rot_b @ Matrix.Translation((76.0, 0.0, 0.0)), mat_idx=MAT_ARMOR, bevel_w=0.50,
            top_offset_xy=(-4.5, 0.0), uv_scale=0.025,
        )
        # Glowing exterior thermal exhaust slit embedded in buttress outer face
        add_beveled_box(
            bm, uv, (1.2, 11.5, 2.6),
            rot_b @ Matrix.Translation((85.2, 0.0, 11.0)) @ Matrix.Rotation(math.radians(24.0), 4, "Y"),
            mat_idx=MAT_GLOW, bevel_w=0.06, uv_scale=0.10,
        )
        # Sleek wind-swept alpine snow drift banks hugging buttress glacis & upper rim terrace!
        sc_pos = rot_b @ Vector((70.5, 0.0, 21.8))
        add_sculpted_rock_slab(
            bm, uv, (sc_pos.x, sc_pos.y, sc_pos.z), (9.8, 10.6, 1.65),
            mat_idx=MAT_SNOW, segs_u=22, segs_v=10, seed=4601 + bi * 19,
            uv_scale=0.05, tilt_deg=(0.0, 14.0, math.degrees(ang)), z_floor=20.4,
        )
        sc_rim = rot_b @ Vector((49.5, 0.0, 30.2))
        add_sculpted_rock_slab(
            bm, uv, (sc_rim.x, sc_rim.y, sc_rim.z), (4.8, 9.6, 1.05),
            mat_idx=MAT_SNOW, segs_u=18, segs_v=8, seed=4701 + bi * 23,
            uv_scale=0.06, tilt_deg=(0.0, 4.0, math.degrees(ang)), z_floor=29.5,
        )
        # 4 Perimeter First Order Anti-Air Twin Turbolaser Batteries perched on alternating upper rim platforms!
        if bi % 2 == 0:
            xf_aa = rot_b @ Matrix.Translation((48.5, 0.0, 30.2))
            add_lathe(bm, uv, [(4.2, 0.0), (3.8, 1.8), (3.2, 2.2)], segs=24, mat_idx=MAT_ARMOR, xform=xf_aa, cap_bot=False, cap_top=True)
            add_tapered_box(bm, uv, (5.4, 6.2), (3.8, 4.6), 2.0, 5.6, xf_aa, mat_idx=MAT_ARMOR, bevel_w=0.18)
            for sy_g in (-1.1, 1.1):
                p0_g = xf_aa @ Vector((2.6, sy_g, 4.0))
                p1_g = xf_aa @ Vector((10.8, sy_g, 6.6))
                add_tube_between(bm, uv, p0_g, p1_g, 0.48, 0.28, segs=24, mat_idx=MAT_MACH)

    obj = finalize_mesh_obj("Starkiller_Collector_Pit_AAA", bm, mats, split_angle_deg=34.0)
    out_glb = os.path.join(repo_root, "assets", "env", "starkiller_collector_pit_aaa.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 8. ASSET 5: MANDALORE FRACTURED SUNDARI DOME-RING & CUBIST PLAZA RUINS
#             assets/env/mandalore_sundari_ruins_aaa.glb (~16-20k tris, Z=-5m)
# ===========================================================================

def generate_mandalore_ruins_textures(repo_root, tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}
    mand_basalt = _load_terrain_rgb(repo_root, "mandalore_basalt.jpg", 1024, [0.394, 0.346, 0.304])
    soot_col = np.array([0.08, 0.08, 0.085], dtype=np.float32)

    # 1. 2K Beskar-Grey / Cool-Slate Cubist Mandalorian Monolith Architecture
    S = 2048
    seam, bevel, pvar, pheight, rivet, ldust = _build_panel_grid(
        S, seed=5101, row_range=(96, 196), col_range=(88, 184), hatch_prob=0.24
    )
    fbm1 = _fbm_tileable(S, 8, 5, seed=5113)
    fbm2 = _fbm_tileable(S, 48, 3, seed=5129)
    streaks = _make_vertical_streaks(S, freq_x=26, seed=5147)

    # Signature Mandalorian cubist architectural relief bands
    yy, xx = np.mgrid[0:S, 0:S]
    cubist_trim = (((yy % 256) < 12) & (((xx // 64) % 2) == 0)).astype(np.float32) * 0.55

    c_besk_lt = np.array([0.44, 0.455, 0.485], dtype=np.float32)
    c_besk_dk = np.array([0.23, 0.245, 0.275], dtype=np.float32)
    c_warm_ash = np.array([0.38, 0.34, 0.30], dtype=np.float32)
    mix_b = np.clip(0.5 + pvar * 2.4 + (fbm1 - 0.5) * 0.40, 0.0, 1.0)
    alb = c_besk_dk[None, None, :] * (1.0 - mix_b[..., None]) + c_besk_lt * mix_b[..., None]
    alb *= (1.0 - seam[..., None] * 0.46) * (1.0 - cubist_trim[..., None] * 0.35)
    alb += bevel[..., None] * np.array([0.09, 0.095, 0.105], dtype=np.float32)
    # Orbital bombardment blast scorch & glassed Mandalore ash dust
    scorch = np.clip((streaks * 0.62 + fbm1 * 0.38 - 0.50) * 1.65, 0.0, 0.58)
    alb = alb * (1.0 - scorch[..., None] * 0.56) + soot_col * (scorch[..., None] * 0.56)
    ash = np.clip(ldust * 0.42 + seam * 0.28 + np.clip(fbm2 - 0.65, 0.0, 1.0) * 0.5, 0.0, 0.36)
    alb = alb * (1.0 - ash[..., None] * 0.42) + c_warm_ash * (ash[..., None] * 0.42)

    nrm = _height_to_normal(
        pheight * 0.36 - seam * 0.76 - cubist_trim * 0.52 + bevel * 0.28 + (fbm2 - 0.5) * 0.16,
        strength=3.8,
    )
    orm = np.stack([
        np.clip(1.0 - seam * 0.44 - cubist_trim * 0.22 - scorch * 0.22, 0.28, 1.0),
        np.clip(0.46 + scorch * 0.28 + ash * 0.26 - bevel * 0.12 + (fbm1 - 0.5) * 0.14, 0.24, 0.92),
        np.clip(0.58 - scorch * 0.26 - ash * 0.34 - seam * 0.16 + bevel * 0.12, 0.10, 0.84),
    ], axis=-1)
    paths["mono_alb"] = os.path.join(tex_dir, "md_mono_alb.jpg")
    paths["mono_nrm"] = os.path.join(tex_dir, "md_mono_nrm.jpg")
    paths["mono_orm"] = os.path.join(tex_dir, "md_mono_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 10, 236).astype(np.uint8), paths["mono_alb"], 88)
    _save_jpg(nrm, paths["mono_nrm"], 88)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), paths["mono_orm"], 86)

    # 2. 1K Dark Structural Dome-Ring Rib Steel & Hexagonal Transplast Frame
    SM = 1024
    rs, rb, rv, rh, rr, _ = _build_panel_grid(SM, seed=5201, row_range=(58, 118), col_range=(68, 134), hatch_prob=0.18)
    rf1 = _fbm_tileable(SM, 10, 4, seed=5219)
    c_rib = np.array([0.16, 0.175, 0.20], dtype=np.float32)
    ralb = c_rib[None, None, :] * (1.0 + rv[..., None] * 0.8 + (rf1[..., None] - 0.5) * 0.20) * (1.0 - rs[..., None] * 0.48)
    ralb += rb[..., None] * 0.065
    rnrm = _height_to_normal(rh * 0.30 - rs * 0.72 + rb * 0.26, strength=3.6)
    rorm = np.stack([
        np.clip(1.0 - rs * 0.46, 0.28, 1.0),
        np.clip(0.36 + rs * 0.22 + (rf1 - 0.5) * 0.14, 0.20, 0.88),
        np.clip(0.82 - rs * 0.22 + rb * 0.08, 0.24, 0.94),
    ], axis=-1)
    paths["rib_alb"] = os.path.join(tex_dir, "md_rib_alb.jpg")
    paths["rib_nrm"] = os.path.join(tex_dir, "md_rib_nrm.jpg")
    paths["rib_orm"] = os.path.join(tex_dir, "md_rib_orm.jpg")
    _save_jpg(np.clip(ralb * 255.0, 8, 206).astype(np.uint8), paths["rib_alb"], 88)
    _save_jpg(rnrm, paths["rib_nrm"], 88)
    _save_jpg(np.clip(rorm * 255.0, 0, 255).astype(np.uint8), paths["rib_orm"], 86)

    # 3. 1K Shattered Hexagonal Transplast Dome Shards & Glassed Rubble
    yy_h, xx_h = np.mgrid[0:SM, 0:SM].astype(np.float32) / float(SM)
    v_d1, v_edge = _voronoi_cells(SM, period=12, seed=5301)
    hf1 = _fbm_tileable(SM, 12, 4, seed=5323)
    crack = (v_edge < 0.075).astype(np.float32)
    c_glass = np.array([0.34, 0.42, 0.46], dtype=np.float32)
    c_amber_tint = np.array([0.48, 0.42, 0.32], dtype=np.float32)
    galb = c_glass[None, None, :] * (1.0 - hf1[..., None] * 0.45) + c_amber_tint * (hf1[..., None] * 0.45)
    galb = galb * 0.72 + mand_basalt * 0.28
    galb *= (1.0 - crack[..., None] * 0.55)
    gnrm = _height_to_normal(-crack * 0.85 + v_d1 * 0.30 + (hf1 - 0.5) * 0.25, strength=4.2)
    gorm = np.stack([
        np.clip(0.92 - crack * 0.48, 0.32, 1.0),
        np.clip(0.24 + crack * 0.45 + hf1 * 0.24, 0.14, 0.86),
        np.clip(0.32 - crack * 0.20, 0.04, 0.55),
    ], axis=-1)
    paths["glass_alb"] = os.path.join(tex_dir, "md_glass_alb.jpg")
    paths["glass_nrm"] = os.path.join(tex_dir, "md_glass_nrm.jpg")
    paths["glass_orm"] = os.path.join(tex_dir, "md_glass_orm.jpg")
    _save_jpg(np.clip(galb * 255.0, 12, 232).astype(np.uint8), paths["glass_alb"], 88)
    _save_jpg(gnrm, paths["glass_nrm"], 88)
    _save_jpg(np.clip(gorm * 255.0, 0, 255).astype(np.uint8), paths["glass_orm"], 86)

    # 4. 512 Scorched Glowing Trinitite Blast Edges & Molten Slag Fissures
    SE = 512
    tn1 = _fbm_tileable(SE, 8, 4, seed=5401)
    tn2 = _ridged_tileable(SE, 14, 4, seed=5419)
    crust = np.clip((tn1 - 0.52) * 3.0, 0.0, 0.80)
    ember = np.clip(0.28 + 0.72 * tn2 - crust * 0.55, 0.06, 1.0)
    t_emi = np.stack([
        np.clip(ember * 1.25, 0.0, 1.0),
        np.clip(np.power(ember, 1.45) * 0.78, 0.0, 1.0),
        np.clip(np.power(ember, 2.8) * 0.24, 0.0, 1.0),
    ], axis=-1)
    t_alb = np.array([0.11, 0.09, 0.07], dtype=np.float32)[None, None, :] * crust[..., None] + t_emi * 0.82
    paths["trin_alb"] = os.path.join(tex_dir, "md_trin_alb.jpg")
    paths["trin_emi"] = os.path.join(tex_dir, "md_trin_emi.jpg")
    _save_jpg(np.clip(t_alb * 255.0, 0, 255).astype(np.uint8), paths["trin_alb"], 88)
    _save_jpg(np.clip(t_emi * 255.0, 0, 255).astype(np.uint8), paths["trin_emi"], 88)
    return paths


def build_mandalore_sundari_ruins(repo_root, tmp_dir):
    clear_scene()
    tp = generate_mandalore_ruins_textures(repo_root, os.path.join(tmp_dir, "tex_mandalore"))
    MAT_MONO = 0
    MAT_RIB = 1
    MAT_GLASS = 2
    MAT_TRIN = 3
    mats = [
        make_pbr_mat("Mat_Mandalore_BeskarCubist", tp["mono_alb"], tp["mono_nrm"], tp["mono_orm"], nrm_strength=1.22),
        make_pbr_mat("Mat_Mandalore_DomeRibSteel", tp["rib_alb"], tp["rib_nrm"], tp["rib_orm"], nrm_strength=1.18),
        make_pbr_mat("Mat_Mandalore_TransplastHex", tp["glass_alb"], tp["glass_nrm"], tp["glass_orm"], nrm_strength=1.20),
        make_pbr_mat("Mat_Mandalore_TrinititeBlast", tp["trin_alb"], emi_path=tp["trin_emi"], metallic=0.18, roughness=0.35, emi_str=4.0),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    Z_MIN = -5.00

    # 1. STEPPED CUBIST MANDALORIAN PLAZA FOUNDATION & -5.0m SUBTERRANEAN SKIRT
    base_oct = add_chamfered_ring_poly(35.0, 27.5, 9.5)
    add_prism_extrude(bm, uv, MAT_MONO, base_oct, Z_MIN, 2.2, bevel_w=0.45, uv_scale=0.025)
    # Second tiered civic plaza deck (split asymmetrically around orbital blast zone)
    add_tapered_box(bm, uv, (56.0, 18.0), (52.0, 16.0), 1.8, 4.4,
                    Matrix.Translation((-3.0, 11.5, 0.0)), mat_idx=MAT_MONO, bevel_w=0.35)
    add_tapered_box(bm, uv, (28.0, 22.0), (24.5, 19.5), 1.8, 4.2,
                    Matrix.Translation((-18.5, -9.5, 0.0)), mat_idx=MAT_MONO, bevel_w=0.35)
    add_tapered_box(bm, uv, (24.0, 18.0), (21.0, 15.5), 1.8, 3.8,
                    Matrix.Translation((20.0, -10.5, 0.0)), mat_idx=MAT_MONO, bevel_w=0.32)

    # Stepped cubist civic plaza staircases
    for si in range(4):
        add_beveled_box(bm, uv, (12.0 - si * 0.6, 1.4, 0.55),
                        Matrix.Translation((-1.0, 2.2 - si * 1.15, 4.0 - si * 0.55)),
                        mat_idx=MAT_MONO, bevel_w=0.08)

    # 2. CUBIST MANDALORIAN MONOLITH WALLS & RECESSED CIVIC DOORWAY ALCOVES
    # Helper: Mandalorian cubist monolith with iconic stepped recessed civic doorway alcove!
    def add_cubist_monolith(pos_xyz, yaw_deg, width, depth, height, has_alcove=True, blast_side=0):
        xf = Matrix.Translation(pos_xyz) @ Matrix.Rotation(math.radians(yaw_deg), 4, "Z")
        # Stepped canted main Beskar-slate monolith wall (starts at Z_MIN=-5m!)
        z_bot = Z_MIN - pos_xyz[2]
        if has_alcove:
            # Left & Right flanking piers framing deep recessed Mandalorian civic doorway alcove!
            pier_w = width * 0.30
            gap_w = width * 0.40
            for sgn in (-1.0, 1.0):
                add_tapered_box(
                    bm, uv, (pier_w, depth), (pier_w * 0.86, depth * 0.82), z_bot, height,
                    xf @ Matrix.Translation((sgn * (gap_w * 0.5 + pier_w * 0.5), 0.0, 0.0)),
                    mat_idx=MAT_MONO, bevel_w=0.28, uv_scale=0.032,
                )
                # Geometric vertical cubist pilaster fin projecting from front face
                add_beveled_box(
                    bm, uv, (pier_w * 0.34, 1.4, height * 0.88),
                    xf @ Matrix.Translation((sgn * (gap_w * 0.5 + pier_w * 0.32), -depth * 0.48, height * 0.46)),
                    mat_idx=MAT_RIB, bevel_w=0.10,
                )
            # Overhanging angled cubist doorway lintel beam above alcove
            lint_z0 = height * 0.60
            add_tapered_box(
                bm, uv, (gap_w + 1.2, depth * 0.88), (gap_w + 0.6, depth * 0.78), lint_z0, height * 0.92,
                xf, mat_idx=MAT_MONO, bevel_w=0.24, uv_scale=0.035,
            )
            # Deep recessed dark civic bulkhead doorway backdrop inside alcove
            add_beveled_box(
                bm, uv, (gap_w + 0.4, depth * 0.32, lint_z0 + 1.5),
                xf @ Matrix.Translation((0.0, depth * 0.24, lint_z0 * 0.5)),
                mat_idx=MAT_RIB, bevel_w=0.10,
            )
            # Mandalorian trapezoidal helmet-visor framed inner doorway threshold
            add_beveled_box(bm, uv, (gap_w * 0.65, 0.8, 0.8), xf @ Matrix.Translation((0.0, -depth * 0.12, lint_z0 - 0.6)),
                            mat_idx=MAT_RIB, bevel_w=0.08)
        else:
            add_tapered_box(
                bm, uv, (width, depth), (width * 0.82, depth * 0.78), z_bot, height,
                xf, mat_idx=MAT_MONO, bevel_w=0.30, uv_scale=0.032,
            )
            # Stepped cubist frieze geometric relief blocks
            for fi in range(3):
                fx = (fi - 1) * (width * 0.26)
                add_beveled_box(
                    bm, uv, (width * 0.18, 1.1, height * (0.45 + 0.12 * fi)),
                    xf @ Matrix.Translation((fx, -depth * 0.44, height * 0.48)),
                    mat_idx=MAT_MONO, bevel_w=0.12,
                )

        # Jagged shattered top silhouette + splintered rebar spikes & scorched glowing trinitite blast edge!
        if blast_side != 0:
            bx = blast_side * width * 0.22
            # Shattered stepped masonry break ledge
            add_tapered_box(
                bm, uv, (width * 0.42, depth * 0.72), (width * 0.24, depth * 0.42), height - 1.2, height + 2.6,
                xf @ Matrix.Translation((-bx * 0.9, 0.0, 0.0)), mat_idx=MAT_MONO, bevel_w=0.14,
            )
            # Jagged torn dark steel rebar & thin glowing trinitite blast-slag scar (NOT a neat flat cap!)
            for sp_i in range(2):
                sx_sp = bx + (sp_i - 0.5) * (width * 0.16)
                sy_sp = ((sp_i % 2) - 0.5) * depth * 0.30
                sh_sp = 1.9 + sp_i * 1.15
                add_tapered_box(
                    bm, uv, (0.75, 0.75), (0.18, 0.18), height - 0.6, height + sh_sp,
                    xf @ Matrix.Translation((sx_sp, sy_sp, 0.0)) @ Matrix.Rotation(math.radians(blast_side * (12 + sp_i * 9)), 4, "Y"),
                    mat_idx=MAT_RIB, bevel_w=0.05,
                )
            add_beveled_box(
                bm, uv, (width * 0.32, depth * 0.52, 0.55),
                xf @ Matrix.Translation((bx, 0.0, height - 0.25)) @ Matrix.Rotation(math.radians(blast_side * 18.0), 4, "Y"),
                mat_idx=MAT_TRIN, bevel_w=0.08, uv_scale=0.14,
            )

    add_cubist_monolith((-21.0, 12.0, 4.0),  12.0, 18.0, 8.2, 22.0, has_alcove=True, blast_side=1)
    add_cubist_monolith((1.5,   15.5, 4.0),   0.0, 21.0, 8.8, 25.5, has_alcove=True, blast_side=-1)
    add_cubist_monolith((22.5,  10.0, 4.0), -22.0, 16.5, 7.8, 18.5, has_alcove=False, blast_side=-1)
    add_cubist_monolith((-22.5, -10.5, 3.8), 64.0, 17.5, 7.6, 17.0, has_alcove=True, blast_side=1)
    add_cubist_monolith((21.5,  -12.0, 3.5), -58.0, 15.0, 7.2, 14.5, has_alcove=False, blast_side=1)

    # Iconic Clone Wars Sundari Cubist Civic Colonnade Pillars & Shattered Obelisk Towers lining the plaza!
    colonnade_pts = [
        (-13.5, 6.2, 13.5), (-6.8, 8.5, 16.2), (9.5, 8.2, 14.8), (15.5, 5.2, 11.4),
        (-14.2, -3.5, 10.6), (14.8, -4.5, 9.2),
    ]
    for cx, cy, ch in colonnade_pts:
        add_tapered_box(bm, uv, (3.2, 3.2), (2.2, 2.2), Z_MIN, ch, Matrix.Translation((cx, cy, 0.0)),
                        mat_idx=MAT_MONO, bevel_w=0.18, uv_scale=0.04)
        # Mandalorian geometric T-stepped capital frieze block
        add_beveled_box(bm, uv, (3.8, 3.8, 1.4), Matrix.Translation((cx, cy, ch - 0.8)), mat_idx=MAT_RIB, bevel_w=0.10)
        # Vertical recessed Beskar groove strips on pillar sides
        add_beveled_box(bm, uv, (0.55, 2.6, ch * 0.72), Matrix.Translation((cx, cy, ch * 0.45)), mat_idx=MAT_RIB, bevel_w=0.05)

    # 3. 5 SHATTERED HEXAGONAL TRANSPLAST DOME-RING RIB ARCHES JUTTING UPWARD (Z=0..48m!)
    rib_specs = [
        ((-27.5,  5.0),  -8.0, 7, 6.8,  7.8, 3.2, 4.6, 0.0),
        ((-12.0, 20.5), -78.0, 8, 6.6,  7.4, 3.6, 5.2, 0.0),
        ((13.5,  19.5), -106.0, 7, 6.9, 8.0, 3.4, 4.8, 0.0),
        ((27.0,   2.5), 172.0, 6, 6.5,  8.2, 3.0, 4.4, 0.0),
        ((-15.0, -18.5), 54.0, 5, 6.4,  8.5, 2.9, 4.2, 0.0),
    ]
    rib_joints_all = []
    for r_idx, (bxy, aim_deg, n_s, s_len, c_deg, rw, rd, _) in enumerate(rib_specs):
        xf_ab = Matrix.Translation((bxy[0], bxy[1], 0.0)) @ Matrix.Rotation(math.radians(aim_deg), 4, "Z")
        add_tapered_box(bm, uv, (rd * 2.1, rw * 2.2), (rd * 1.45, rw * 1.55), Z_MIN, 7.5,
                        xf_ab, mat_idx=MAT_MONO, bevel_w=0.32)
        # Flanking diagonal anchor gusset struts bracing dome rib into plaza foundation
        for sy_g in (-1.0, 1.0):
            add_beam_between(
                bm, uv, xf_ab @ Vector((rd * 0.9, sy_g * rw * 1.1, 0.5)),
                xf_ab @ Vector((0.0, sy_g * rw * 0.5, 9.5)), 1.05, 1.25, mat_idx=MAT_RIB, bevel_w=0.08,
            )

        aim_rad = math.radians(aim_deg)
        dir_xy = Vector((math.cos(aim_rad), math.sin(aim_rad), 0.0))
        side_xy = Vector((-dir_xy.y, dir_xy.x, 0.0))
        cur_p = Vector((bxy[0], bxy[1], 4.0))
        elev = math.radians(78.0)
        joints = [cur_p.copy()]

        for si in range(n_s):
            step_dir = (dir_xy * math.cos(elev) + Vector((0.0, 0.0, math.sin(elev)))).normalized()
            nxt_p = cur_p + step_dir * s_len
            t_f = si / float(max(1, n_s - 1))
            w_cur = rw * (1.0 - 0.28 * t_f)
            d_cur = rd * (1.0 - 0.24 * t_f)

            add_beam_between(bm, uv, cur_p, nxt_p, w_cur, d_cur, mat_idx=MAT_RIB, bevel_w=0.16, uv_scale=0.04)
            out_n = (-dir_xy * math.sin(elev) + Vector((0.0, 0.0, math.cos(elev)))).normalized()
            add_beam_between(bm, uv, cur_p + out_n * (d_cur * 0.42), nxt_p + out_n * (d_cur * 0.42),
                             w_cur * 1.24, d_cur * 0.32, mat_idx=MAT_MONO, bevel_w=0.10, uv_scale=0.04)
            # Bolted rib-joint collar flange at every structural dome segment joint
            add_beveled_box(
                bm, uv, (w_cur * 1.38, d_cur * 1.22, 0.85),
                Matrix.Translation(cur_p) @ step_dir.to_track_quat("Z", "Y").to_matrix().to_4x4(),
                mat_idx=MAT_MONO, bevel_w=0.08,
            )

            # Hexagonal geodesic lattice struts & jagged crystalline transplast shards clinging to ribs!
            if 1 <= si <= n_s - 1:
                for sgn in (-1.0, 1.0):
                    s_reach = 4.6 + 1.5 * ((si + r_idx) % 2)
                    p_mid_s = cur_p.lerp(nxt_p, 0.5)
                    stub_a = p_mid_s + side_xy * (sgn * s_reach) + step_dir * 1.5
                    stub_b = p_mid_s + side_xy * (sgn * s_reach * 0.82) - step_dir * 1.8
                    add_beam_between(bm, uv, cur_p, stub_b, 0.85, 1.05, mat_idx=MAT_RIB, bevel_w=0.07)
                    add_beam_between(bm, uv, stub_b, stub_a, 0.78, 0.92, mat_idx=MAT_RIB, bevel_w=0.06)
                    if si < n_s - 1:
                        add_beam_between(bm, uv, nxt_p, stub_a, 0.85, 1.05, mat_idx=MAT_RIB, bevel_w=0.07)
                    # Jagged shattered hexagonal transplast dome panel shard wedged inside hex frame!
                    if (si + r_idx) % 2 == 0 or si == n_s - 2:
                        shard_p = p_mid_s + side_xy * (sgn * s_reach * 0.48)
                        q_sh = step_dir.to_track_quat("Z", "Y")
                        xf_sh = Matrix.Translation(shard_p) @ q_sh.to_matrix().to_4x4()
                        hex_sh = [
                            (0.0, -2.1), (sgn * 3.8, -1.0), (sgn * 2.4, 1.9), (0.0, 2.4),
                        ]
                        if sgn < 0.0:
                            hex_sh = list(reversed(hex_sh))
                        add_prism_extrude(bm, uv, MAT_GLASS, hex_sh, -0.32, 0.32, xform=xf_sh, bevel_w=0.06, uv_scale=0.08)

            # Jagged blast-sheared splintered tip + glowing molten trinitite blast fracture (ZERO flat cap!)
            if si == n_s - 1:
                q_tip = step_dir.to_track_quat("Z", "Y").to_matrix().to_4x4()
                for spi, (ox_t, oy_t, h_t, a_t) in enumerate([
                    (-w_cur * 0.30,  d_cur * 0.22, 3.8, -16.0),
                    ( w_cur * 0.26, -d_cur * 0.18, 4.6,  14.0),
                    ( 0.0,           d_cur * 0.30, 2.8,  -8.0),
                ]):
                    xf_sp = Matrix.Translation(nxt_p) @ q_tip @ Matrix.Translation((ox_t, oy_t, 0.0)) @ Matrix.Rotation(math.radians(a_t), 4, "Y")
                    add_tapered_box(bm, uv, (0.95, 1.15), (0.16, 0.20), -0.8, h_t, xf_sp, mat_idx=MAT_RIB, bevel_w=0.05)
                # Irregular glowing scorched trinitite vitrified fracture collar wrapping the sheared root
                xf_tr = Matrix.Translation(nxt_p - step_dir * 0.35) @ q_tip @ Matrix.Rotation(math.radians(18.0), 4, "X")
                add_tapered_box(bm, uv, (w_cur * 1.08, d_cur * 1.05), (w_cur * 0.65, d_cur * 0.65), -0.6, 1.15,
                                xf_tr, mat_idx=MAT_TRIN, bevel_w=0.08, uv_scale=0.14)

            cur_p = nxt_p
            joints.append(cur_p.copy())
            elev -= math.radians(c_deg)
        rib_joints_all.append(joints)

    # Connect adjacent surviving Sundari dome ribs with fractured hexagonal lattice ring cross-girders!
    for idx_a, idx_b, j_levs in [(0, 1, (2, 4, 5)), (1, 2, (2, 4, 6)), (2, 3, (2, 4))]:
        ja = rib_joints_all[idx_a]
        jb = rib_joints_all[idx_b]
        for jl in j_levs:
            if jl < len(ja) and jl < len(jb):
                pa, pb = ja[jl], jb[jl]
                pmid = pa.lerp(pb, 0.5) + Vector((0.0, 0.0, 2.4))
                add_beam_between(bm, uv, pa, pmid, 1.45, 1.75, mat_idx=MAT_RIB, bevel_w=0.10)
                add_beam_between(bm, uv, pmid, pb, 1.45, 1.75, mat_idx=MAT_RIB, bevel_w=0.10)
                if jl >= 4:
                    q_g = (pb - pa).normalized().to_track_quat("X", "Z")
                    xf_hex = Matrix.Translation(pmid - Vector((0, 0, 2.0))) @ q_g.to_matrix().to_4x4()
                    add_beveled_box(bm, uv, (7.8, 0.55, 4.6), xf_hex, mat_idx=MAT_GLASS, bevel_w=0.08, uv_scale=0.09)

    # 4. CENTRAL BOMBARDMENT TRINITITE BLAST CRATER, COLLAPSED DOME RIB WRECKAGE & RUBBLE SLABS
    # Glowing vitrified trinitite blast slag veins radiating from crater center
    for fx, fy, flen, fyaw in [
        (-2.5, -2.0, 15.0, 24.0), (4.0, -5.5, 12.5, -36.0),
        (-7.5,  2.5, 10.5, -52.0), (6.5,  4.0, 11.0,  68.0),
        ( 0.5, -8.5,  8.8,  12.0),
    ]:
        xf_f = Matrix.Translation((fx, fy, 2.25)) @ Matrix.Rotation(math.radians(fyaw), 4, "Z")
        add_beveled_box(bm, uv, (flen, 1.35, 0.72), xf_f, mat_idx=MAT_TRIN, bevel_w=0.10, uv_scale=0.12)

    # Collapsed fractured Sundari dome rib segment & broken hex frame lying half-buried in the crater!
    add_beam_between(bm, uv, (-12.5, -14.5, 1.8), (6.5, -4.2, 6.2), 2.4, 3.2, mat_idx=MAT_RIB, bevel_w=0.14)
    add_beam_between(bm, uv, (6.5, -4.2, 6.2), (12.0, -1.5, 4.2), 2.0, 2.6, mat_idx=MAT_MONO, bevel_w=0.12)
    add_beam_between(bm, uv, (-4.2, -9.8, 3.8), (-1.2, -16.2, 2.2), 1.1, 1.3, mat_idx=MAT_RIB, bevel_w=0.08)

    # Jagged orbital-blast crater slabs & toppled cubist masonry blocks ringing the base skirt
    rubble_specs = [
        ((-10.5, -8.0, 1.8), (6.5, 4.2, 2.6), (12, -18, 28), MAT_MONO),
        (( 9.2,  -7.5, 1.6), (5.8, 3.8, 2.2), (-14, 15, -35), MAT_MONO),
        ((-2.0, -15.5, 0.8), (7.4, 4.6, 3.0), (8, 12, 16), MAT_GLASS),
        ((14.5, -17.5, 0.2), (6.2, 4.5, 3.2), (-10, -14, 44), MAT_MONO),
        ((-28.5,-12.0, 0.0), (5.5, 4.8, 3.8), (15, 10, -22), MAT_GLASS),
        ((28.0,  -4.5, 0.4), (5.2, 4.2, 3.4), (-12, 18, 32), MAT_MONO),
        ((-26.0, 18.5, -0.5),(6.4, 5.0, 4.4), (10, -16, 20), MAT_MONO),
        ((25.5,  17.0, -0.4),(6.0, 4.8, 4.2), (-12, 14, -26), MAT_GLASS),
    ]
    for rpos, rsz, rrot, rmat in rubble_specs:
        xf_r = Matrix.Translation(rpos) @ Euler([math.radians(a) for a in rrot], "XYZ").to_matrix().to_4x4()
        add_beveled_box(bm, uv, rsz, xf_r, mat_idx=rmat, bevel_w=0.16, uv_scale=0.05)
    # Sculpted jagged volcanic-glassed Mandalore blast scree mounds anchoring plaza skirt down to Z=-5m!
    for cpos, rads, tilt, bseed in [
        ((-28.0, -18.0, -1.6), (5.6, 4.8, 4.2), (8, -10, 22), 5701),
        (( 27.5, -17.5, -1.5), (5.4, 4.6, 4.0), (-6, 12, -18), 5711),
        ((  0.5, -24.0, -1.8), (7.8, 4.2, 3.8), (5, 8, 12), 5721),
    ]:
        add_sculpted_rock_slab(
            bm, uv, cpos, rads, mat_idx=MAT_GLASS, segs_u=10, segs_v=6,
            seed=bseed, uv_scale=0.06, tilt_deg=tilt, z_floor=Z_MIN,
        )

    obj = finalize_mesh_obj("Mandalore_Sundari_Ruins_AAA", bm, mats, split_angle_deg=34.0)
    out_glb = os.path.join(repo_root, "assets", "env", "mandalore_sundari_ruins_aaa.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 9. ASSET 6: CLONE WARS CIS TRIDENT-CLASS ASSAULT SHIP (KAMINO)
#             assets/env/kamino_trident_drill_aaa.glb (~16-22k tris, Z=-2.5m)
# ===========================================================================

def generate_trident_textures(tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}

    # 1. 2K CIS Dark-Navy / Storm-Slate Faceted Naval Hull Armor (Rain-slick Kamino sheen!)
    S = 2048
    seam, bevel, pvar, pheight, rivet, _ = _build_panel_grid(
        S, seed=6101, row_range=(92, 184), col_range=(100, 210), hatch_prob=0.22
    )
    fbm1 = _fbm_tileable(S, 8, 5, seed=6119)
    fbm2 = _fbm_tileable(S, 48, 3, seed=6137)
    streaks = _make_vertical_streaks(S, freq_x=32, seed=6151)

    yy, _ = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    # Iconic CIS Separatist tactical light-slate accent stripe bands
    cis_stripe = ((np.abs((yy * 4.0) % 1.0 - 0.5) < 0.055)).astype(np.float32)

    c_navy_dk = np.array([0.11, 0.145, 0.21], dtype=np.float32)
    c_navy_lt = np.array([0.19, 0.24, 0.33], dtype=np.float32)
    c_cis_gry = np.array([0.52, 0.56, 0.62], dtype=np.float32)
    mix_n = np.clip(0.5 + pvar * 2.5 + (fbm1 - 0.5) * 0.35, 0.0, 1.0)
    alb = c_navy_dk[None, None, :] * (1.0 - mix_n[..., None]) + c_navy_lt * mix_n[..., None]
    alb = alb * (1.0 - cis_stripe[..., None] * 0.68) + c_cis_gry * (cis_stripe[..., None] * 0.68)
    alb *= (1.0 - seam[..., None] * 0.48) * (1.0 - rivet[..., None] * 0.20)
    alb += bevel[..., None] * np.array([0.08, 0.10, 0.13], dtype=np.float32)
    # Wet Kamino rain streaks
    rain = np.clip((streaks * 0.70 + fbm1 * 0.30 - 0.48) * 1.6, 0.0, 0.48)
    alb *= (1.0 - rain[..., None] * 0.26)

    nrm = _height_to_normal(
        pheight * 0.32 - seam * 0.78 - rivet * 0.34 + bevel * 0.28 + (fbm2 - 0.5) * 0.12,
        strength=3.6,
    )
    orm = np.stack([
        np.clip(1.0 - seam * 0.46 - rivet * 0.16, 0.28, 1.0),
        np.clip(0.28 - rain * 0.12 + seam * 0.22 + (fbm1 - 0.5) * 0.10 - bevel * 0.06, 0.14, 0.66),
        np.clip(0.76 - seam * 0.22 + bevel * 0.10, 0.24, 0.94),
    ], axis=-1)
    paths["hull_alb"] = os.path.join(tex_dir, "trid_hull_alb.jpg")
    paths["hull_nrm"] = os.path.join(tex_dir, "trid_hull_nrm.jpg")
    paths["hull_orm"] = os.path.join(tex_dir, "trid_hull_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 10, 238).astype(np.uint8), paths["hull_alb"], 88)
    _save_jpg(nrm, paths["hull_nrm"], 88)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), paths["hull_orm"], 86)

    # 2. 1K Oiled Gunmetal Hydraulic Pistons, Articulated Knuckles & Fluted Drill Steel
    SM = 1024
    yy_d, xx_d = np.mgrid[0:SM, 0:SM]
    df1 = _fbm_tileable(SM, 10, 4, seed=6203)
    df2 = _fbm_tileable(SM, 56, 3, seed=6221)
    flute = ((yy_d % 24) < 5).astype(np.float32) * 0.62
    c_gun = np.array([0.22, 0.24, 0.27], dtype=np.float32)
    dalb = c_gun[None, None, :] * (0.86 + 0.28 * df1[..., None]) * (1.0 - flute[..., None] * 0.36)
    dnrm = _height_to_normal(-flute * 0.68 + (df2 - 0.5) * 0.22, strength=3.8)
    dorm = np.stack([
        np.clip(1.0 - flute * 0.42, 0.30, 1.0),
        np.clip(0.24 + flute * 0.20 + (df1 - 0.5) * 0.10, 0.14, 0.68),
        np.clip(0.88 - flute * 0.14, 0.48, 0.96),
    ], axis=-1)
    paths["drill_alb"] = os.path.join(tex_dir, "trid_drill_alb.jpg")
    paths["drill_nrm"] = os.path.join(tex_dir, "trid_drill_nrm.jpg")
    paths["drill_orm"] = os.path.join(tex_dir, "trid_drill_orm.jpg")
    _save_jpg(np.clip(dalb * 255.0, 10, 224).astype(np.uint8), paths["drill_alb"], 88)
    _save_jpg(dnrm, paths["drill_nrm"], 88)
    _save_jpg(np.clip(dorm * 255.0, 0, 255).astype(np.uint8), paths["drill_orm"], 86)

    # 3. 512 Glowing Red-Orange Sensor Eye, Hydro-Engine Ports & Plasma-Drill Thermal Grooves
    SE = 512
    ey, ex = np.mgrid[0:SE, 0:SE].astype(np.float32) / float(SE)
    dx = (ex - 0.5) * 2.0
    dy = (ey - 0.5) * 2.0
    rad = np.sqrt(dx * dx + dy * dy)
    en = _fbm_tileable(SE, 8, 3, seed=6301)
    core = np.clip(1.0 - rad * 0.62, 0.15, 1.0) * (0.78 + 0.22 * en)
    g_emi = np.stack([
        np.clip(core * 1.25, 0.0, 1.0),
        np.clip(np.power(core, 1.75) * 0.48, 0.0, 1.0),
        np.clip(np.power(core, 3.2) * 0.10, 0.0, 1.0),
    ], axis=-1)
    g_alb = np.array([0.16, 0.04, 0.03], dtype=np.float32)[None, None, :] * (1.0 - core[..., None]) + g_emi * 0.85
    paths["glow_alb"] = os.path.join(tex_dir, "trid_glow_alb.jpg")
    paths["glow_emi"] = os.path.join(tex_dir, "trid_glow_emi.jpg")
    _save_jpg(np.clip(g_alb * 255.0, 0, 255).astype(np.uint8), paths["glow_alb"], 88)
    _save_jpg(np.clip(g_emi * 255.0, 0, 255).astype(np.uint8), paths["glow_emi"], 88)
    return paths


def build_kamino_trident_drill(repo_root, tmp_dir):
    clear_scene()
    tp = generate_trident_textures(os.path.join(tmp_dir, "tex_trident"))
    MAT_HULL = 0
    MAT_DRILL = 1
    MAT_GLOW = 2
    mats = [
        make_pbr_mat("Mat_Trident_CISNavyArmor", tp["hull_alb"], tp["hull_nrm"], tp["hull_orm"], nrm_strength=1.20),
        make_pbr_mat("Mat_Trident_DrillSteel", tp["drill_alb"], tp["drill_nrm"], tp["drill_orm"], nrm_strength=1.18),
        make_pbr_mat("Mat_Trident_SensorPlasma", tp["glow_alb"], emi_path=tp["glow_emi"], metallic=0.18, roughness=0.22, emi_str=4.4),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # 1. FACETED DARK-NAVY ARMORED SQUID-BELL HULL (Z = 22.0 .. 54.0m)
    bell_prof = [
        (8.6, 22.0), (11.2, 23.2), (12.8, 25.5), (13.2, 29.0),
        (12.6, 33.0), (11.0, 37.5), (8.8, 42.0), (6.4, 46.2),
        (4.0, 49.6), (2.4, 51.8), (1.4, 53.6), (0.01, 54.2),
    ]
    add_lathe(bm, uv, bell_prof, segs=32, mat_idx=MAT_HULL, cap_bot=True, cap_top=False, u_rep=4.0, v_scale=0.04)

    # Lower armored shoulder collar & mechanical skirt ring (Z = 21.0 .. 25.8m)
    add_lathe(
        bm, uv, [(7.8, 20.8), (10.8, 21.8), (11.6, 23.8), (10.6, 25.2)],
        segs=32, mat_idx=MAT_DRILL, cap_bot=True, cap_top=False, u_rep=4.0,
    )

    # 8 Faceted Raised Beveled Armored Carapace Petal-Ribs wrapping the squid bell hull!
    for ki in range(8):
        a = math.radians(ki * 45.0)
        rot_k = Matrix.Rotation(a, 4, "Z")
        # Lower flared armored cheek petal
        add_tapered_box(
            bm, uv, (2.6, 5.4), (2.1, 3.8), 24.0, 35.5,
            rot_k @ Matrix.Translation((12.4, 0.0, 0.0)), mat_idx=MAT_HULL, bevel_w=0.24,
            top_offset_xy=(-1.4, 0.0), uv_scale=0.06,
        )
        # Upper sweeping ogive dorsal rib crest
        add_tapered_box(
            bm, uv, (2.2, 3.6), (1.2, 1.8), 35.0, 50.8,
            rot_k @ Matrix.Translation((11.0, 0.0, 0.0)), mat_idx=MAT_HULL, bevel_w=0.18,
            top_offset_xy=(-8.2, 0.0), uv_scale=0.06,
        )
        # Crown fin blade on alternate petals
        if ki % 2 == 0:
            add_tapered_box(
                bm, uv, (3.2, 1.1), (1.4, 0.55), 45.0, 55.2,
                rot_k @ Matrix.Translation((4.4, 0.0, 0.0)), mat_idx=MAT_DRILL, bevel_w=0.08,
                top_offset_xy=(-2.4, 0.0),
            )

    # Iconic Cyclopean Glowing Red-Orange Sensor Eye (-Y face) + 3 Perimeter Sensor Slits!
    for ei in range(4):
        ang_e = math.radians(ei * 90.0 - 90.0)  # ei=0 faces -Y (front hero view!)
        rot_e = Matrix.Rotation(ang_e, 4, "Z")
        is_main = (ei == 0)
        # Armored recessed eye visor hood
        add_tapered_box(
            bm, uv, (3.4 if is_main else 2.4, 6.2 if is_main else 4.2),
            (2.4 if is_main else 1.8, 4.8 if is_main else 3.2),
            29.6, 35.2 if is_main else 33.8,
            rot_e @ Matrix.Translation((12.6, 0.0, 0.0)), mat_idx=MAT_DRILL, bevel_w=0.22,
            top_offset_xy=(-0.6, 0.0),
        )
        # Glowing red-orange cyclopean sensor eye lens (24-seg)!
        eye_r = 1.95 if is_main else 1.15
        xf_eye = rot_e @ Matrix.Translation((13.9 if is_main else 13.5, 0.0, 32.4 if is_main else 31.8)) @ Matrix.Rotation(math.radians(90.0), 4, "Y")
        add_lathe(bm, uv, [(eye_r, -0.4), (eye_r * 0.85, 0.45), (eye_r * 0.45, 0.72)],
                  segs=24, mat_idx=MAT_GLOW, xform=xf_eye, cap_bot=False, cap_top=True)

    # 4 Angled Hydro-Thruster / Repulsor Engine Nacelle Pods with Glowing Red-Orange Exhaust Ports!
    for ni in range(4):
        ang_n = math.radians(ni * 90.0 + 45.0)
        rot_n = Matrix.Rotation(ang_n, 4, "Z")
        xf_nac = rot_n @ Matrix.Translation((10.6, 0.0, 39.5)) @ Matrix.Rotation(math.radians(22.0), 4, "Y")
        add_lathe(
            bm, uv, [(1.6, -4.5), (2.4, -2.0), (2.5, 2.2), (1.9, 4.6), (1.4, 5.2)],
            segs=24, mat_idx=MAT_HULL, xform=xf_nac, cap_bot=True, cap_top=True, u_rep=2.0,
        )
        # Glowing red-orange exhaust nozzle facing upward-outward
        add_lathe(
            bm, uv, [(1.32, 4.4), (1.15, 5.35)], segs=24, mat_idx=MAT_GLOW, xform=xf_nac, cap_bot=False, cap_top=True,
        )

    # 2. CENTRAL CONICAL FLUTED HYDRAULIC PLASMA-DRILL SPIRE (Z = -2.5 .. 23.0m)
    # Massive stepped hydraulic press collar + 4 exterior 24-seg hydraulic actuator rams
    add_lathe(
        bm, uv, [(6.4, 17.5), (7.6, 18.6), (7.6, 21.8), (6.6, 22.8)],
        segs=32, mat_idx=MAT_DRILL, cap_bot=True, cap_top=True, u_rep=4.0,
    )
    for hi in range(4):
        ah = math.radians(hi * 90.0)
        rx, ry = 7.6 * math.cos(ah), 7.6 * math.sin(ah)
        add_tube_between(bm, uv, (rx, ry, 23.5), (rx * 0.84, ry * 0.84, 15.8), 0.95, 0.82, segs=24, mat_idx=MAT_HULL)
        add_tube_between(bm, uv, (rx * 0.84, ry * 0.84, 16.5), (rx * 0.72, ry * 0.72, 12.2), 0.56, 0.56, segs=24, mat_idx=MAT_DRILL)

    # Sculpted 32-seg Central Conical Siege Drill Core (Z = 18.5 down to razor tip Z = -2.5m!)
    drill_prof = [
        (0.08, -2.5), (1.15, 1.0), (2.25, 4.8), (3.40, 8.8),
        (4.55, 13.0), (5.55, 16.8), (5.85, 18.4),
    ]
    add_lathe(bm, uv, drill_prof, segs=32, mat_idx=MAT_DRILL, cap_bot=True, cap_top=True, u_rep=3.0, v_scale=0.06)

    # 6 Bold Spiraling Helical Fluted Auger Cutting Blades + Glowing Plasma-Cutter Spiral Veins!
    n_flutes = 6
    h_steps = 22
    for fi in range(n_flutes):
        a0 = (2.0 * math.pi * fi) / float(n_flutes)
        blade_rings = []
        glow_pts = []
        for si in range(h_steps + 1):
            t = si / float(h_steps)  # 0=tip Z=-2.1, 1=top Z=17.8
            z = -2.1 + t * 19.9
            r_core = 0.25 + t * 5.45
            r_tip = r_core + 0.35 + 1.15 * (t ** 0.75)
            ang_s = a0 + t * math.pi * 2.6  # 1.3 full aggressive spiral revolutions!
            da = 0.16 * (0.55 + 0.45 * t)
            # 4-point beveled trapezoidal cutting blade cross-section at height z
            p_in0 = (r_core * math.cos(ang_s - da), r_core * math.sin(ang_s - da), z)
            p_out0 = (r_tip * math.cos(ang_s - da * 0.35), r_tip * math.sin(ang_s - da * 0.35), z + 0.18)
            p_out1 = (r_tip * math.cos(ang_s + da * 0.35), r_tip * math.sin(ang_s + da * 0.35), z - 0.18)
            p_in1 = (r_core * math.cos(ang_s + da), r_core * math.sin(ang_s + da), z)
            blade_rings.append([p_in0, p_out0, p_out1, p_in1])
            if fi % 2 == 0 and si % 2 == 0:
                ag = ang_s + math.pi / float(n_flutes)
                rg = r_core + 0.22
                glow_pts.append((rg * math.cos(ag), rg * math.sin(ag), z))
        add_lofted_solid(bm, uv, blade_rings, mat_idx=MAT_DRILL, uv_scale=0.08, cap_bot=True, cap_top=True, smooth=False)
        if len(glow_pts) >= 2:
            # Glowing plasma-heated auger cutter coil spiraling in alternate flutes!
            add_curved_pipe(bm, uv, glow_pts, 0.24, segs=24, mat_idx=MAT_GLOW, cap_start=True, cap_end=True)

    # 3. 4 MULTI-SEGMENTED ARTICULATED MECHANICAL TENTACLE-LEGS (Splayed to grip Tipoca domes!)
    #    Each tentacle has 7 distinct beveled armored carapace segments + 24-seg knuckle joints + 3-prong claw!
    leg_angles_deg = [45.0, 135.0, 225.0, 315.0]
    # Centerline points in radial-vertical (r, z) plane from shoulder socket to gripping claw at Z=-2.5m!
    tent_rz = [
        (10.8, 22.8),  # shoulder socket
        (16.0, 24.4),  # arching slightly upward-outward like menacing squid arms!
        (20.6, 21.8),  # wide splayed elbow
        (22.2, 16.5),  # outer sweep
        (20.8, 10.6),  # curving powerfully inward to grip Tipoca dome!
        (18.0,  4.8),  # lower gripping forearm
        (15.2, -0.2),  # wrist
        (13.6, -2.5),  # grappling claw tip planted at Z=-2.5m!
    ]
    seg_w = [3.25, 3.05, 2.80, 2.52, 2.20, 1.88, 1.52]

    for li, a_deg in enumerate(leg_angles_deg):
        a_rad = math.radians(a_deg)
        rad_dir = Vector((math.cos(a_rad), math.sin(a_rad), 0.0))
        tan_dir = Vector((-math.sin(a_rad), math.cos(a_rad), 0.0))

        # Massive armored rotary shoulder ball-socket housing (24-seg)
        sh_p = rad_dir * tent_rz[0][0] + Vector((0.0, 0.0, tent_rz[0][1]))
        add_sphere_ellipsoid(bm, uv, sh_p, (2.85, 2.85, 2.85), mat_idx=MAT_DRILL, segs_u=24, segs_v=12)

        pts3 = [rad_dir * r + Vector((0.0, 0.0, z)) for (r, z) in tent_rz]
        for si in range(len(pts3) - 1):
            p0, p1 = pts3[si], pts3[si + 1]
            dv = p1 - p0
            slen = dv.length
            mid = (p0 + p1) * 0.5
            w0 = seg_w[si]
            # Muscular overlapping armored carapace shell segment wrapping outer spine!
            q_seg = dv.normalized().to_track_quat("Z", "Y")
            xf_s = Matrix.Translation(mid) @ q_seg.to_matrix().to_4x4()
            add_tapered_box(
                bm, uv, (w0 * 1.24, w0 * 1.05), (w0 * 0.96, w0 * 0.86),
                -slen * 0.48, slen * 0.48, xf_s, mat_idx=MAT_HULL, bevel_w=0.22, uv_scale=0.08,
            )
            # Inner armored pneumatic suction/clamp grip pad facing toward the dome & drill
            in_off = -rad_dir * (w0 * 0.54)
            add_beveled_box(
                bm, uv, (w0 * 0.56, w0 * 0.50, slen * 0.54),
                Matrix.Translation(mid + in_off) @ q_seg.to_matrix().to_4x4(),
                mat_idx=MAT_DRILL, bevel_w=0.08,
            )
            # Rotary 24-seg cylindrical hinge knuckle joint between segments
            xf_kn = Matrix.Translation(p1) @ tan_dir.to_track_quat("Z", "Y").to_matrix().to_4x4()
            r_kn = w0 * 0.50
            add_lathe(
                bm, uv, [(r_kn, -w0 * 0.64), (r_kn * 1.12, -w0 * 0.48), (r_kn * 1.12, w0 * 0.48), (r_kn, w0 * 0.64)],
                segs=24, mat_idx=MAT_DRILL, xform=xf_kn, cap_bot=True, cap_top=True,
            )

        # Muscular articulated 3-pronged mechanical grappling pincer claws at each tentacle tip!
        wrist_p = pts3[-2]
        tip_p = pts3[-1]
        for ci, (t_off, r_off) in enumerate([(0.0, -2.1), (-1.95, 1.0), (1.95, 1.0)]):
            c_mid = wrist_p.lerp(tip_p, 0.55) + tan_dir * t_off + rad_dir * (r_off * 0.72)
            c_end = tip_p + tan_dir * (t_off * 0.60) + rad_dir * (r_off * 0.55)
            add_beam_between(bm, uv, wrist_p, c_mid, 0.72, 0.78, mat_idx=MAT_DRILL, bevel_w=0.08)
            add_beam_between(bm, uv, c_mid, c_end, 0.52, 0.58, mat_idx=MAT_HULL, bevel_w=0.06)

    obj = finalize_mesh_obj("Kamino_Trident_Drill_AAA", bm, mats, split_angle_deg=36.0)
    out_glb = os.path.join(repo_root, "assets", "env", "kamino_trident_drill_aaa.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 10. ASSET 7: CLONE WARS UMBARAN MOBILE HEAVY CANNON (MHC) SPIDER-TANK
#              assets/env/umbara_mhc_aaa.glb (~14-18k tris, Z_min=-2m feet)
# ===========================================================================

def generate_umbara_mhc_textures(repo_root, tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}

    # 1. 2K Dark-Obsidian / Sleek Iridescent Biomechanical Carapace Armor
    S = 2048
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    fbm1 = _fbm_tileable(S, 8, 5, seed=7101)
    fbm2 = _fbm_tileable(S, 36, 4, seed=7123)
    ridg = _ridged_tileable(S, 12, 4, seed=7147)

    # Organic sleek ribbed biomechanical seam grooves (curved alien chitin-metal!)
    rib_wave = np.sin((yy * 18.0 + np.sin(xx * math.pi * 4.0) * 0.45) * math.pi * 2.0)
    seam_rib = np.power(np.clip(1.0 - np.abs(rib_wave), 0.0, 1.0), 6.0)
    pan_x = (np.abs(((xx * 6.0) % 1.0) - 0.5) < 0.012).astype(np.float32)
    groove = np.maximum(seam_rib * 0.85, pan_x * 0.90)

    c_obs_dk = np.array([0.085, 0.105, 0.148], dtype=np.float32)
    c_obs_hi = np.array([0.175, 0.215, 0.290], dtype=np.float32)
    c_irid = np.array([0.12, 0.28, 0.38], dtype=np.float32)
    mix_o = np.clip(0.45 + (fbm1 - 0.5) * 0.55 + (ridg - 0.5) * 0.35, 0.0, 1.0)
    alb = c_obs_dk[None, None, :] * (1.0 - mix_o[..., None]) + c_obs_hi * mix_o[..., None]
    irid_m = np.clip((ridg - 0.55) * 1.8, 0.0, 0.40)
    alb = alb * (1.0 - irid_m[..., None]) + c_irid * irid_m[..., None]
    alb *= (1.0 - groove[..., None] * 0.55)

    nrm = _height_to_normal(-groove * 0.82 + (ridg - 0.5) * 0.22 + (fbm2 - 0.5) * 0.12, strength=3.4)
    orm = np.stack([
        np.clip(1.0 - groove * 0.52, 0.26, 1.0),
        np.clip(0.22 + groove * 0.32 + (fbm2 - 0.5) * 0.10, 0.14, 0.64),
        np.clip(0.84 - groove * 0.24, 0.38, 0.95),
    ], axis=-1)
    paths["obs_alb"] = os.path.join(tex_dir, "mhc_obs_alb.jpg")
    paths["obs_nrm"] = os.path.join(tex_dir, "mhc_obs_nrm.jpg")
    paths["obs_orm"] = os.path.join(tex_dir, "mhc_obs_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 6, 210).astype(np.uint8), paths["obs_alb"], 88)
    _save_jpg(nrm, paths["obs_nrm"], 88)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), paths["obs_orm"], 86)

    # 2. 2K Matte Dark-Gunmetal Spider-Leg Hydraulics & Inner Joints (crisp AAA leg plating!)
    SM = 2048
    yy_j, _ = np.mgrid[0:SM, 0:SM]
    jf1 = _fbm_tileable(SM, 12, 4, seed=7201)
    jrib = ((yy_j % 32) < 6).astype(np.float32) * 0.62
    c_j = np.array([0.14, 0.155, 0.19], dtype=np.float32)
    jalb = c_j[None, None, :] * (0.85 + 0.30 * jf1[..., None]) * (1.0 - jrib[..., None] * 0.42)
    jnrm = _height_to_normal(-jrib * 0.72 + (jf1 - 0.5) * 0.20, strength=3.6)
    jorm = np.stack([
        np.clip(1.0 - jrib * 0.44, 0.28, 1.0),
        np.clip(0.36 + jrib * 0.22, 0.22, 0.78),
        np.clip(0.76 - jrib * 0.18, 0.32, 0.92),
    ], axis=-1)
    paths["joint_alb"] = os.path.join(tex_dir, "mhc_joint_alb.jpg")
    paths["joint_nrm"] = os.path.join(tex_dir, "mhc_joint_nrm.jpg")
    paths["joint_orm"] = os.path.join(tex_dir, "mhc_joint_orm.jpg")
    _save_jpg(np.clip(jalb * 255.0, 8, 200).astype(np.uint8), paths["joint_alb"], 88)
    _save_jpg(jnrm, paths["joint_nrm"], 88)
    _save_jpg(np.clip(jorm * 255.0, 0, 255).astype(np.uint8), paths["joint_orm"], 86)

    # 3. 512 Vivid Electric-Cyan Plasma-Cannon Emitter & Ribbed Hull Veins
    SE = 512
    cy, cx = np.mgrid[0:SE, 0:SE].astype(np.float32) / float(SE)
    cn = _fbm_tileable(SE, 10, 4, seed=7301)
    bands = 0.62 + 0.38 * np.cos(cy * math.pi * 16.0)
    pulse = np.clip(bands * (0.78 + 0.22 * cn), 0.25, 1.0)
    # Saturated vivid electric cyan-aqua tuned so AgX preserves fierce #00EAFF hue without washing to white!
    c_emi = np.stack([
        np.clip(np.power(pulse, 4.0) * 0.06, 0.0, 0.10),
        np.clip(np.power(pulse, 1.15) * 0.82 + 0.14, 0.0, 0.96),
        np.clip(np.power(pulse, 0.70) * 1.00 + 0.24, 0.0, 1.00),
    ], axis=-1)
    c_alb = np.array([0.01, 0.22, 0.34], dtype=np.float32)[None, None, :] * (1.0 - pulse[..., None]) + c_emi * 0.85
    paths["cyan_alb"] = os.path.join(tex_dir, "mhc_cyan_alb.jpg")
    paths["cyan_emi"] = os.path.join(tex_dir, "mhc_cyan_emi.jpg")
    _save_jpg(np.clip(c_alb * 255.0, 0, 255).astype(np.uint8), paths["cyan_alb"], 88)
    _save_jpg(np.clip(c_emi * 255.0, 0, 255).astype(np.uint8), paths["cyan_emi"], 88)
    return paths


def build_umbara_mhc(repo_root, tmp_dir):
    clear_scene()
    tp = generate_umbara_mhc_textures(repo_root, os.path.join(tmp_dir, "tex_umbara_mhc"))
    MAT_OBS = 0
    MAT_JOINT = 1
    MAT_CYAN = 2
    mats = [
        make_pbr_mat("Mat_UmbaraMHC_ObsidianCarapace", tp["obs_alb"], tp["obs_nrm"], tp["obs_orm"], nrm_strength=1.18),
        make_pbr_mat("Mat_UmbaraMHC_LegHydraulics", tp["joint_alb"], tp["joint_nrm"], tp["joint_orm"], nrm_strength=1.16),
        make_pbr_mat("Mat_UmbaraMHC_CyanPlasma", tp["cyan_alb"], emi_path=tp["cyan_emi"], metallic=0.10, roughness=0.22, emi_str=2.7),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # 1. BULBOUS SLEEK DOMED BIOMECHANICAL CARAPACE (Z = 4.6 .. 12.6m, prow faces -Y!)
    #    Custom 32-seg organic teardrop-ovoid armored hull sculpted via smooth cross-section rings!
    u_segs = 32
    v_segs = 18
    hull_rings = []
    for iv in range(1, v_segs):
        t = iv / float(v_segs)  # 0=bottom belly Z=4.6, 1=crown Z=12.4
        phi = (t - 0.5) * math.pi
        cp = math.cos(phi)
        sp = math.sin(phi)
        # Flatter armored belly, lush domed dorsal carapace!
        z = 7.8 + (4.5 * sp if sp >= 0.0 else 3.1 * sp)
        rx_base = 6.6 * (cp ** 0.85)
        ry_base = 9.6 * (cp ** 0.88)
        row = []
        for iu in range(u_segs):
            th = (2.0 * math.pi * iu) / float(u_segs)
            ct, st = math.cos(th), math.sin(th)
            # Teardrop tapering: narrower sharp predatory prow (-Y, st<0), broader bulbous rear thorax (+Y, st>0)
            y_scale = 1.08 if st < 0.0 else 0.96
            x_pinch = (0.76 + 0.24 * (1.0 + st) * 0.5)  # sleek narrower front cheeks!
            # Subtle organic dorsal carapace ridge along centerline
            crest = 0.35 * (abs(st) ** 1.5) * max(0.0, sp)
            px = ct * rx_base * x_pinch
            py = st * ry_base * y_scale
            pz = z + crest
            row.append(bm.verts.new((px, py, pz)))
        hull_rings.append(row)

    v_bot = bm.verts.new((0.0, 0.0, 4.7))
    v_top = bm.verts.new((0.0, 0.4, 12.4))
    for iu in range(u_segs):
        inext = (iu + 1) % u_segs
        u0, u1 = iu / float(u_segs), (iu + 1) / float(u_segs)
        fb = bm.faces.new((v_bot, hull_rings[0][inext], hull_rings[0][iu]))
        fb.material_index = MAT_OBS
        fb.smooth = True
        fb.loops[0][uv].uv = (0.5, 0.0)
        fb.loops[1][uv].uv = (u1 * 2.0, 0.08)
        fb.loops[2][uv].uv = (u0 * 2.0, 0.08)
        ft = bm.faces.new((v_top, hull_rings[-1][iu], hull_rings[-1][inext]))
        ft.material_index = MAT_OBS
        ft.smooth = True
        ft.loops[0][uv].uv = (0.5, 1.0)
        ft.loops[1][uv].uv = (u0 * 2.0, 0.92)
        ft.loops[2][uv].uv = (u1 * 2.0, 0.92)
    for iv in range(len(hull_rings) - 1):
        r0, r1 = hull_rings[iv], hull_rings[iv + 1]
        v0, v1 = (iv + 1) / float(v_segs), (iv + 2) / float(v_segs)
        for iu in range(u_segs):
            inext = (iu + 1) % u_segs
            u0, u1 = (iu / float(u_segs)) * 2.0, ((iu + 1) / float(u_segs)) * 2.0
            f = bm.faces.new((r0[iu], r0[inext], r1[inext], r1[iu]))
            f.material_index = MAT_OBS
            f.smooth = True
            f.loops[0][uv].uv = (u0, v0)
            f.loops[1][uv].uv = (u1, v0)
            f.loops[2][uv].uv = (u1, v1)
            f.loops[3][uv].uv = (u0, v1)

    # Layered overlapping obsidian shoulder carapace cowls & swept biomechanical rear tail shroud
    for sgn in (-1.0, 1.0):
        cowl_pts = [
            (sgn * 4.4, -7.2, 8.2), (sgn * 6.2, -2.5, 9.2),
            (sgn * 6.4,  3.2, 9.5), (sgn * 4.5,  8.2, 8.6),
        ]
        add_curved_pipe(bm, uv, cowl_pts, [0.55, 1.15, 1.25, 0.72], segs=24, mat_idx=MAT_OBS)
        # Glowing electric-cyan ribbed hull vein contouring right above each armored shoulder cowl!
        vein_pts = [
            (sgn * 3.6, -8.2, 8.7), (sgn * 5.6, -3.0, 9.9),
            (sgn * 5.8,  2.8, 10.2), (sgn * 3.8,  8.0, 9.2),
        ]
        add_curved_pipe(bm, uv, vein_pts, [0.22, 0.32, 0.32, 0.20], segs=24, mat_idx=MAT_CYAN)
        # Second upper dorsal glowing cyan rib vein framing the cupola
        vein_hi = [
            (sgn * 1.9, -7.4, 10.1), (sgn * 3.8, -2.2, 11.4),
            (sgn * 4.0,  3.0, 11.5), (sgn * 2.2,  7.4, 10.5),
        ]
        add_curved_pipe(bm, uv, vein_hi, [0.16, 0.24, 0.24, 0.16], segs=24, mat_idx=MAT_CYAN)

    # Curved glowing cyan forward optical sensor crescent tucked under armored prow hood (-Y)!
    visor_pts = [
        (-3.2, -8.4, 7.6), (-1.8, -9.8, 7.9), (0.0, -10.35, 8.0),
        (1.8, -9.8, 7.9),  (3.2, -8.4, 7.6),
    ]
    add_curved_pipe(bm, uv, visor_pts, [0.18, 0.34, 0.42, 0.34, 0.18], segs=24, mat_idx=MAT_CYAN)
    # Armored prow hood brow overhanging cyan optical crescent
    brow_pts = [
        (-3.6, -8.0, 8.35), (-1.9, -9.7, 8.7), (0.0, -10.5, 8.8),
        (1.9, -9.7, 8.7),   (3.6, -8.0, 8.35),
    ]
    add_curved_pipe(bm, uv, brow_pts, [0.35, 0.56, 0.65, 0.56, 0.35], segs=24, mat_idx=MAT_OBS)

    # Ventral glowing cyan repulsor/reactor stabilizer ring under carapace belly (Z=4.7m)
    add_lathe(bm, uv, [(3.6, 4.7), (3.1, 4.25), (2.2, 4.25), (2.2, 4.6)],
              segs=28, mat_idx=MAT_JOINT, cap_bot=True, cap_top=False)
    add_lathe(bm, uv, [(2.15, 4.18), (0.8, 4.10)], segs=24, mat_idx=MAT_CYAN, cap_bot=True, cap_top=True)

    # 2. GLOWING ELECTRIC-CYAN PLASMA-CANNON TURRET CUPOLA & EMITTER (Z = 11.4 .. 16.8m)
    # Sleek 32-seg domed dorsal turret cupola
    add_lathe(
        bm, uv,
        [(4.2, 11.2), (4.4, 12.0), (3.8, 13.4), (2.7, 14.5), (1.3, 15.1), (0.01, 15.3)],
        segs=32, mat_idx=MAT_OBS, xform=Matrix.Translation((0.0, 0.2, 0.0)), cap_bot=False, cap_top=False, u_rep=2.0,
    )
    # Glowing cyan turret collar energy ring
    add_lathe(
        bm, uv, [(4.35, 11.8), (4.42, 12.25), (4.22, 12.35)],
        segs=32, mat_idx=MAT_CYAN, xform=Matrix.Translation((0.0, 0.2, 0.0)), cap_bot=False, cap_top=False,
    )

    # Forward-projecting Umbaran Electromagnetic Plasma Cannon (angled +11 deg upward toward -Y!)
    c_orig = Vector((0.0, -2.4, 13.6))
    c_dir = Vector((0.0, -math.cos(math.radians(11.0)), math.sin(math.radians(11.0)))).normalized()
    c_tip = c_orig + c_dir * 12.2

    # Central glowing electric-cyan plasma accelerator core tube (24-seg)!
    add_tube_between(bm, uv, c_orig, c_tip, 0.88, 0.68, segs=24, mat_idx=MAT_CYAN, uv_scale=0.14)
    # 6 armored dark-obsidian electromagnetic containment collar rings spaced along plasma barrel
    for ti in range(6):
        tf = 0.14 + ti * 0.145
        p_a = c_orig.lerp(c_tip, tf)
        p_b = c_orig.lerp(c_tip, tf + 0.045)
        r_ring = 1.22 - ti * 0.06
        add_tube_between(bm, uv, p_a, p_b, r_ring, r_ring * 0.94, segs=24, mat_idx=MAT_OBS)

    # Triple sleek curved biomechanical obsidian rail claws enveloping the glowing cyan cannon!
    c_up = Vector((0.0, math.sin(math.radians(11.0)), math.cos(math.radians(11.0)))).normalized()
    c_right = Vector((1.0, 0.0, 0.0))
    for rail_ang_deg in (0.0, 125.0, -125.0):
        ar = math.radians(rail_ang_deg)
        r_vec = c_up * math.cos(ar) + c_right * math.sin(ar)
        rail_pts = [
            c_orig + r_vec * 1.45 - c_dir * 0.8,
            c_orig.lerp(c_tip, 0.35) + r_vec * 1.55,
            c_orig.lerp(c_tip, 0.78) + r_vec * 1.32,
            c_tip + c_dir * 1.15 + r_vec * 0.96,
        ]
        add_curved_pipe(bm, uv, rail_pts, [0.58, 0.48, 0.36, 0.16], segs=24, mat_idx=MAT_OBS)
    # Glowing cyan plasma focusing aperture halo at muzzle tip!
    add_tube_between(bm, uv, c_tip - c_dir * 0.25, c_tip + c_dir * 0.55, 0.92, 0.45, segs=24, mat_idx=MAT_CYAN)

    # 3. 6 ARTICULATED INSECTOID ARMORED SPIDER-LEGS (Planting firmly to Z = -2.0m!)
    #    3 port, 3 starboard in classic aggressive arachnid stance!
    leg_configs = [
        # (hip_xyz, knee_xyz, foot_xyz)
        ((-4.6, -5.0, 6.6), (-11.0, -10.8, 12.2), (-13.6, -14.8, -2.0)),  # Front-Left
        (( 4.6, -5.0, 6.6), ( 11.0, -10.8, 12.2), ( 13.6, -14.8, -2.0)),  # Front-Right
        ((-5.8,  0.2, 6.8), (-13.6,   0.4, 12.8), (-15.8,   0.6, -2.0)),  # Mid-Left
        (( 5.8,  0.2, 6.8), ( 13.6,   0.4, 12.8), ( 15.8,   0.6, -2.0)),  # Mid-Right
        ((-4.8,  5.6, 6.6), (-11.2,  11.4, 12.0), (-13.8,  15.2, -2.0)),  # Rear-Left
        (( 4.8,  5.6, 6.6), ( 11.2,  11.4, 12.0), ( 13.8,  15.2, -2.0)),  # Rear-Right
    ]

    for hip, knee, foot in leg_configs:
        v_hip = Vector(hip)
        v_knee = Vector(knee)
        v_foot = Vector(foot)
        v_ankle = v_knee.lerp(v_foot, 0.84) + (v_knee - v_hip).normalized() * 0.45
        v_ankle.z = 0.25  # ankle sits right at ground plane; spiked talon anchors to Z=-2.0m!

        # Armored 24-seg spherical hip ball-joint socket
        add_sphere_ellipsoid(bm, uv, v_hip, (1.45, 1.45, 1.35), mat_idx=MAT_JOINT, segs_u=24, segs_v=8)

        # Upward-sweeping biomechanical armored FEMUR (beveled carapace dorsal shell + inner hydraulic spine!)
        v_fem_mid = v_hip.lerp(v_knee, 0.5) + Vector((0.0, 0.0, 0.75))
        add_curved_pipe(bm, uv, [v_hip, v_fem_mid, v_knee], [1.05, 1.32, 0.92], segs=24, mat_idx=MAT_OBS)
        # Inner mechanical hydraulic piston strut underneath femur
        add_tube_between(bm, uv, v_hip - Vector((0, 0, 0.7)), v_knee - Vector((0, 0, 1.0)), 0.42, 0.36, segs=24, mat_idx=MAT_JOINT)
        # Glowing electric-cyan power vein along outer femur flank!
        add_curved_pipe(bm, uv, [v_hip + Vector((0, 0, 0.45)), v_fem_mid + Vector((0, 0, 0.55)), v_knee + Vector((0, 0, 0.35))],
                        [0.16, 0.22, 0.16], segs=24, mat_idx=MAT_CYAN)

        # Articulated 24-seg armored KNEE knuckle + glowing cyan joint accent!
        add_sphere_ellipsoid(bm, uv, v_knee, (1.32, 1.32, 1.38), mat_idx=MAT_JOINT, segs_u=24, segs_v=8)
        add_sphere_ellipsoid(bm, uv, v_knee + Vector((0.0, 0.0, 0.95)), (0.62, 0.62, 0.45), mat_idx=MAT_CYAN, segs_u=24, segs_v=6)

        # Sweeping blade-like insectoid TIBIA armor leg plunging steeply down to ankle & subterranean foot (-2.0m)!
        out_dir = Vector((v_foot.x, v_foot.y, 0.0)).normalized()
        v_tib_mid = v_knee.lerp(v_ankle, 0.45) + out_dir * 0.95
        add_curved_pipe(bm, uv, [v_knee, v_tib_mid, v_ankle, v_foot], [0.98, 1.12, 0.64, 0.32], segs=24, mat_idx=MAT_OBS)
        # Outer armored shin ridge fin + cyan knee-to-shin energy stripe
        add_beam_between(bm, uv, v_knee + out_dir * 0.6, v_tib_mid + out_dir * 0.72, 0.52, 0.88, mat_idx=MAT_OBS, bevel_w=0.08)
        add_beam_between(bm, uv, v_tib_mid + out_dir * 0.72, v_ankle + out_dir * 0.35, 0.42, 0.68, mat_idx=MAT_OBS, bevel_w=0.06)
        add_tube_between(bm, uv, v_knee - out_dir * 0.45, v_ankle - out_dir * 0.35, 0.30, 0.24, segs=24, mat_idx=MAT_JOINT)

        # Biomechanical flared talon ground-anchor foot sinking cleanly from Z=+0.4 to Z=-2.0m!
        add_tapered_box(
            bm, uv, (2.2, 2.2), (1.3, 1.3), -2.0, 0.55,
            Matrix.Translation((v_foot.x, v_foot.y, 0.0)), mat_idx=MAT_JOINT, bevel_w=0.14,
        )

    obj = finalize_mesh_obj("Umbara_MHC_AAA", bm, mats, split_angle_deg=38.0)
    out_glb = os.path.join(repo_root, "assets", "env", "umbara_mhc_aaa.glb")
    return export_glb_and_inspect(obj, out_glb)


# ===========================================================================
# 11. ASSET 8: MUSTAFAR COLUMNAR BASALT OBSIDIAN LAVA-TUBE ARCH
#              assets/env/mustafar_lava_arch_aaa.glb (~14-18k tris, Z=-5m)
# ===========================================================================

def generate_mustafar_arch_textures(repo_root, tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}

    # 1. 2K Dark Volcanic Columnar Basalt & Glassy Obsidian Fractured Rock
    S = 2048
    terr_bas = _load_terrain_rgb(repo_root, "mustafar_basalt.jpg", S, [0.290, 0.251, 0.241])
    fbm1 = _fbm_tileable(S, 8, 5, seed=8101)
    fbm2 = _fbm_tileable(S, 32, 4, seed=8123)
    fbm3 = _fbm_tileable(S, 96, 3, seed=8147)
    ridg = _ridged_tileable(S, 12, 4, seed=8171)
    v_d1, v_edge = _voronoi_cells(S, period=16, seed=8191)

    crack = np.clip((0.085 - v_edge) / 0.085, 0.0, 1.0)
    c_obs = np.array([0.070, 0.072, 0.082], dtype=np.float32)
    c_bas = np.array([0.165, 0.165, 0.180], dtype=np.float32)
    c_ash = np.array([0.24, 0.18, 0.15], dtype=np.float32)

    alb = c_obs[None, None, :] * (1.0 - ridg[..., None]) + c_bas * ridg[..., None]
    alb = alb * 0.78 + terr_bas * 0.22
    alb *= (1.0 - crack[..., None] * 0.55)
    ash_m = np.clip(crack * 0.45 + np.clip(fbm1 - 0.62, 0.0, 1.0) * 0.72, 0.0, 0.38)
    alb = alb * (1.0 - ash_m[..., None]) + c_ash * ash_m[..., None]
    alb *= (0.88 + 0.24 * fbm3[..., None])

    h_bas = ridg * 0.50 + v_d1 * 0.26 - crack * 0.75 + (fbm2 - 0.5) * 0.24 + (fbm3 - 0.5) * 0.12
    nrm = _height_to_normal(h_bas, strength=4.5)
    ao = np.clip(0.92 - crack * 0.50 + (ridg - 0.5) * 0.20, 0.26, 1.0)
    # Glassy dark obsidian facets catch dramatic lava rim highlights!
    rgh = np.clip(0.56 - ridg * 0.22 + crack * 0.26 + ash_m * 0.28 + (fbm2 - 0.5) * 0.12, 0.28, 0.92)
    met = np.clip(0.18 + ridg * 0.14 - ash_m * 0.14, 0.04, 0.36)
    orm = np.stack([ao, rgh, met], axis=-1)

    paths["bas_alb"] = os.path.join(tex_dir, "mf_arch_bas_alb.jpg")
    paths["bas_nrm"] = os.path.join(tex_dir, "mf_arch_bas_nrm.jpg")
    paths["bas_orm"] = os.path.join(tex_dir, "mf_arch_bas_orm.jpg")
    _save_jpg(np.clip(alb * 255.0, 6, 215).astype(np.uint8), paths["bas_alb"], 88)
    _save_jpg(nrm, paths["bas_nrm"], 88)
    _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), paths["bas_orm"], 86)

    # 2. 1K Magma-Cracked Scorched Root Basalt (dark crust + glowing molten orange veins!)
    SM = 1024
    mf1 = _fbm_tileable(SM, 8, 5, seed=8201)
    mv_d, mv_e = _voronoi_cells(SM, period=10, seed=8219)
    mr1 = _ridged_tileable(SM, 12, 4, seed=8237)
    vein = np.clip((0.105 - mv_e) / 0.105, 0.0, 1.0) ** 1.35
    vein = np.clip(vein * (0.55 + 0.45 * mr1) + np.clip(mr1 - 0.78, 0.0, 1.0) * 1.4, 0.0, 1.0)

    m_emi = np.stack([
        np.clip(vein * 1.35, 0.0, 1.0),
        np.clip(np.power(vein, 1.45) * 0.85, 0.0, 1.0),
        np.clip(np.power(vein, 2.8) * 0.28, 0.0, 1.0),
    ], axis=-1)
    m_alb = np.array([0.095, 0.088, 0.092], dtype=np.float32)[None, None, :] * (0.85 + 0.30 * mf1[..., None])
    m_alb = m_alb * (1.0 - vein[..., None] * 0.75) + m_emi * 0.82
    m_nrm = _height_to_normal(mv_d * 0.42 - vein * 0.85 + (mf1 - 0.5) * 0.25, strength=4.2)
    m_orm = np.stack([
        np.clip(0.86 - vein * 0.35, 0.30, 1.0),
        np.clip(0.58 - vein * 0.30 + (mf1 - 0.5) * 0.14, 0.22, 0.88),
        np.clip(0.18 * (1.0 - vein), 0.02, 0.28),
    ], axis=-1)
    paths["magma_alb"] = os.path.join(tex_dir, "mf_arch_magma_alb.jpg")
    paths["magma_nrm"] = os.path.join(tex_dir, "mf_arch_magma_nrm.jpg")
    paths["magma_orm"] = os.path.join(tex_dir, "mf_arch_magma_orm.jpg")
    paths["magma_emi"] = os.path.join(tex_dir, "mf_arch_magma_emi.jpg")
    _save_jpg(np.clip(m_alb * 255.0, 6, 255).astype(np.uint8), paths["magma_alb"], 88)
    _save_jpg(m_nrm, paths["magma_nrm"], 88)
    _save_jpg(np.clip(m_orm * 255.0, 0, 255).astype(np.uint8), paths["magma_orm"], 86)
    _save_jpg(np.clip(m_emi * 255.0, 0, 255).astype(np.uint8), paths["magma_emi"], 88)

    # 3. 512 Blazing Molten-Orange Magma Crack Core Veins
    SE = 512
    ln1 = _fbm_tileable(SE, 6, 4, seed=8301)
    ln2 = _ridged_tileable(SE, 10, 4, seed=8321)
    hot = np.clip(0.45 + 0.55 * ln2 - np.clip(ln1 - 0.62, 0.0, 1.0) * 0.9, 0.18, 1.0)
    l_emi = np.stack([
        np.clip(hot * 1.25, 0.0, 1.0),
        np.clip(np.power(hot, 1.40) * 0.86, 0.0, 1.0),
        np.clip(np.power(hot, 2.7) * 0.32, 0.0, 1.0),
    ], axis=-1)
    l_alb = np.array([0.14, 0.05, 0.02], dtype=np.float32)[None, None, :] * (1.0 - hot[..., None] * 0.5) + l_emi * 0.85
    paths["lava_alb"] = os.path.join(tex_dir, "mf_arch_lava_alb.jpg")
    paths["lava_emi"] = os.path.join(tex_dir, "mf_arch_lava_emi.jpg")
    _save_jpg(np.clip(l_alb * 255.0, 0, 255).astype(np.uint8), paths["lava_alb"], 88)
    _save_jpg(np.clip(l_emi * 255.0, 0, 255).astype(np.uint8), paths["lava_emi"], 88)
    return paths


def _basalt_disp(x, y, z, seed=8401):
    """Crisp angular volcanic obsidian-basalt cleavage displacement."""
    r1 = (ridged3(x * 0.14, y * 0.14, z * 0.10, octaves=3, seed=seed) - 0.45) * 1.15
    f1 = fbm3(x * 0.24, y * 0.24, z * 0.20, octaves=2, seed=seed + 37) * 0.42
    # Vertical volcanic cooling joint ribs
    rib = math.cos(x * 0.62 + y * 0.45 + f1 * 2.0) * 0.26
    return r1 + f1 + rib


def build_mustafar_lava_arch(repo_root, tmp_dir):
    clear_scene()
    tp = generate_mustafar_arch_textures(repo_root, os.path.join(tmp_dir, "tex_mustafar_arch"))
    MAT_BAS = 0
    MAT_MAGMA = 1
    MAT_LAVA = 2
    mats = [
        make_pbr_mat("Mat_MustafarArch_ColumnarBasalt", tp["bas_alb"], tp["bas_nrm"], tp["bas_orm"], nrm_strength=1.26),
        make_pbr_mat("Mat_MustafarArch_MagmaRootBasalt", tp["magma_alb"], tp["magma_nrm"], tp["magma_orm"], emi_path=tp["magma_emi"], nrm_strength=1.22, emi_str=3.4),
        make_pbr_mat("Mat_MustafarArch_MoltenVeins", tp["lava_alb"], emi_path=tp["lava_emi"], metallic=0.08, roughness=0.35, emi_str=4.8),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    Z_MIN = -5.00
    UV_SCALE = 0.075

    # 1. SWEEPING ANGULAR VOLCANIC OBSIDIAN LAVA-TUBE ARCH VAULT (Z_min=-5.0m, span~56m, clear_W >= 50%!)
    def arch_center(u):
        s = u * 2.0 - 1.0
        x = 23.6 * math.sin(s * math.pi * 0.5) - 0.55 * (s ** 3) - 0.85 * (1.0 - s * s)
        y = 2.2 * (1.0 - u) - 2.0 * u - 1.65 * math.sin(u * math.pi * 1.2)
        ac = math.sin(u * math.pi)
        skew = 1.0 + 0.12 * math.sin((u - 0.62) * math.pi)
        z = Z_MIN + 26.8 * (ac ** 0.74) * skew
        return Vector((x, y, z))

    span_segs = 70
    cross_segs = 34
    centers = [arch_center(i / float(span_segs)) for i in range(span_segs + 1)]
    rings = []
    for si in range(span_segs + 1):
        u = si / float(span_segs)
        p = centers[si]
        p_prev = centers[max(0, si - 1)]
        p_next = centers[min(span_segs, si + 1)]
        tang = (p_next - p_prev).normalized()
        rad_out = Vector((0.0, 1.0, 0.0)).cross(tang)
        rad_out = rad_out.normalized() if rad_out.length > 1e-5 else Vector((0.0, 0.0, 1.0))
        if rad_out.dot(p - Vector((0.0, 0.0, 2.0))) < 0.0:
            rad_out = -rad_out
        side_y = tang.cross(rad_out).normalized()

        leg_fac = abs(u * 2.0 - 1.0)
        z_abv = max(0.0, p.z - Z_MIN)
        base_flare = math.exp(-z_abv * 0.24)

        r_out = 2.45 + 1.85 * (leg_fac ** 2.2) + 2.10 * base_flare
        r_in = 1.95 + 0.70 * (leg_fac ** 2.5) + 0.90 * base_flare
        r_dep = 3.05 + 2.85 * (leg_fac ** 1.8) + 3.60 * base_flare
        crest = 2.15 * math.exp(-((u - 0.42) / 0.14) ** 2) + 1.10 * math.exp(-((u - 0.66) / 0.12) ** 2)

        ring = []
        for ci in range(cross_segs):
            a = (2.0 * math.pi * ci) / float(cross_segs)
            ca, sa = math.cos(a), math.sin(a)
            # Jagged hexagonal-faceted volcanic basalt arch cross-section!
            hex_f = 1.0 + 0.13 * math.cos(a * 6.0 + u * 2.5) + 0.07 * math.sin(a * 3.0)
            if ca >= 0.0:
                rx = ca * (r_out + crest * (ca ** 1.4)) * hex_f
                ry = sa * r_dep * (1.0 - 0.30 * (ca ** 1.6)) * hex_f
            else:
                # Vault soffit with subtle jagged cooled-lava ceiling ribs
                drip = 0.35 * max(0.0, math.cos(u * math.pi * 12.0)) * ((-ca) ** 2.0) * (1.0 - leg_fac)
                rx = (ca * r_in - drip) * hex_f
                ry = sa * r_dep * 0.94 * hex_f
            co = p + rad_out * rx + side_y * ry
            geo = _basalt_disp(co.x, co.y, co.z, seed=8401)
            amp = 0.50 if ca < -0.35 else 0.88
            co += (rad_out * ca + side_y * sa).normalized() * (geo * amp)
            if si == 0 or si == span_segs or co.z < Z_MIN:
                co.z = Z_MIN
            ring.append(bm.verts.new(co))
        rings.append(ring)

    for si in range(span_segs):
        r0, r1 = rings[si], rings[si + 1]
        u_mid = (si + 0.5) / float(span_segs)
        # Lower volcanic roots glow with magma-cracked basalt; upper vault is dark obsidian basalt!
        mid_z = 0.5 * (centers[si].z + centers[si + 1].z)
        f_mat = MAT_MAGMA if mid_z < 6.2 else MAT_BAS
        for ci in range(cross_segs):
            cn = (ci + 1) % cross_segs
            f = bm.faces.new((r0[ci], r1[ci], r1[cn], r0[cn]))
            f.material_index = f_mat
            f.smooth = True
            for lp in f.loops:
                vc = lp.vert.co
                lp[uv].uv = ((vc.x * 0.72 + vc.y * 0.68) * UV_SCALE, vc.z * UV_SCALE)

    for er, fl in [(rings[0], True), (rings[-1], False)]:
        cp = sum((v.co for v in er), Vector()) / float(len(er))
        cp.z = Z_MIN
        vc = bm.verts.new(cp)
        for ci in range(cross_segs):
            cn = (ci + 1) % cross_segs
            f = bm.faces.new((vc, er[cn], er[ci]) if fl else (vc, er[ci], er[cn]))
            f.material_index = MAT_BAS
            f.smooth = False
            for lp in f.loops:
                lp[uv].uv = (lp.vert.co.x * UV_SCALE, lp.vert.co.y * UV_SCALE)

    # 2. CLUSTERED HEXAGONAL BASALT COLUMNS (Volcanic Organ-Pipes around both buttresses!)
    #    Dense honeycomb of stepped beveled hexagonal obsidian columns rooting cleanly at Z = -5.0m!
    rng = np.random.default_rng(8501)
    for side_s in (-1.0, 1.0):
        cx_base = side_s * 23.2
        cy_base = -2.0 * side_s
        # Generate dense volcanic organ-pipe hexagonal column clusters strictly OUTSIDE fly-through gap!
        col_r = 1.55
        dx_hex = col_r * 1.72
        dy_hex = col_r * 1.50
        for gx in range(-4, 5):
            for gy in range(-4, 5):
                px = cx_base + gx * dx_hex + (0.5 * dx_hex if (gy % 2) else 0.0)
                py = cy_base + gy * dy_hex
                if abs(px) < 18.2:
                    continue
                dist_c = math.hypot((px - cx_base) * 0.92, (py - cy_base) * 0.80)
                if dist_c > 9.4:
                    continue
                h_base = 18.8 * math.exp(-((dist_c / 6.6) ** 1.60))
                h_col = max(1.4, h_base + float(rng.uniform(-2.6, 3.4)))
                r_cur = col_r * float(rng.uniform(0.84, 1.12))
                tilt = (float(rng.uniform(-5.5, 5.5)), float(rng.uniform(-5.5, 5.5)))
                c_mat = MAT_MAGMA if (h_col < 7.4 and dist_c > 3.6) else MAT_BAS
                add_hex_column(
                    bm, uv, (px, py), Z_MIN, h_col, r_cur,
                    mat_idx=c_mat, rot_deg=float(rng.uniform(0.0, 30.0)),
                    tilt_xy=tilt, bevel_w=0.14, uv_scale=0.08,
                )

    # Angled fractured hexagonal basalt column ribs arching dramatically over BOTH shoulders & crown!
    for side_s in (-1.0, 1.0):
        for bx, by, bz, tx, ty, tz, rad_b, cmat in [
            (side_s * 22.0, -3.2 * side_s, 10.5, side_s * 14.2, -1.8 * side_s, 20.8, 1.50, MAT_BAS),
            (side_s * 20.8,  2.6 * side_s,  9.0, side_s * 12.6,  1.2 * side_s, 21.8, 1.44, MAT_BAS),
            (side_s * 24.4,  0.4 * side_s,  6.5, side_s * 17.6, -0.4 * side_s, 17.6, 1.60, MAT_BAS),
            (side_s * 15.2, -2.0 * side_s, 19.2, side_s *  5.5, -0.8 * side_s, 24.2, 1.35, MAT_BAS),
            (side_s * 14.0,  2.0 * side_s, 19.8, side_s *  4.2,  1.0 * side_s, 24.6, 1.32, MAT_BAS),
            (side_s * 25.8, -4.6 * side_s,  2.5, side_s * 19.8, -2.8 * side_s, 14.2, 1.55, MAT_MAGMA),
            (side_s * 25.2,  4.8 * side_s,  2.5, side_s * 19.2,  2.6 * side_s, 13.8, 1.52, MAT_MAGMA),
        ]:
            v0, v1 = Vector((bx, by, bz)), Vector((tx, ty, tz))
            dv = v1 - v0
            q_b = dv.normalized().to_track_quat("Z", "Y")
            xf_h = Matrix.Translation(v0) @ q_b.to_matrix().to_4x4()
            hex_p = [(rad_b * math.cos(math.radians(k * 60)), rad_b * math.sin(math.radians(k * 60))) for k in range(6)]
            add_prism_extrude(bm, uv, cmat, hex_p, 0.0, dv.length, xform=xf_h, bevel_w=0.14, uv_scale=0.08)

    # 3. GLOWING MOLTEN-ORANGE MAGMA CRACK VEINS ALONG LOWER ROOTS & INNER VAULT FRACTURES (Z = -4.5 .. +11.5m)
    for side_s in (-1.0, 1.0):
        vein_paths = [
            [(side_s * 18.4, -2.6 * side_s, -3.5), (side_s * 19.6, -1.4 * side_s, 1.6),
             (side_s * 20.4, -0.4 * side_s, 6.2),  (side_s * 18.8,  0.6 * side_s, 11.2)],
            [(side_s * 23.0, -5.8 * side_s, -4.0), (side_s * 23.6, -3.2 * side_s, 0.8),
             (side_s * 24.0, -1.2 * side_s, 5.4),  (side_s * 22.8,  0.2 * side_s, 9.2)],
            [(side_s * 21.6,  4.8 * side_s, -4.0), (side_s * 22.8,  3.2 * side_s, 1.0),
             (side_s * 22.0,  1.6 * side_s, 5.6),  (side_s * 20.6,  0.4 * side_s, 9.6)],
            [(side_s * 19.5,  2.2 * side_s, -3.8), (side_s * 18.6,  1.2 * side_s, 2.2),
             (side_s * 17.8,  0.2 * side_s, 7.6)],
        ]
        for vp in vein_paths:
            add_curved_pipe(bm, uv, vp, [0.78, 0.62, 0.48, 0.28][:len(vp)], segs=24, mat_idx=MAT_LAVA, uv_scale=0.12)

    # 4. JAGGED SCORCHED BASALT LAVA-CRUST TALUS SKIRT SLABS (embedding cleanly to Z=-5.0m)
    talus_b = [
        ((-27.5,  1.5, -1.2), (3.6, 4.4, 4.6), (8, -12, 18), 8601),
        ((-25.5, -6.8, -1.5), (3.4, 3.8, 4.2), (-10, 14, -25), 8611),
        ((-24.8,  6.5, -1.4), (3.2, 3.6, 4.0), (12, 8, 32), 8623),
        (( 27.6, -1.8, -1.2), (3.8, 4.5, 4.8), (-8, 12, -20), 8637),
        (( 25.4,  6.6, -1.5), (3.5, 3.9, 4.3), (10, -14, 28), 8647),
        (( 24.6, -6.8, -1.4), (3.3, 3.7, 4.1), (-12, -8, -34), 8663),
    ]
    for cpos, rads, tilt, bseed in talus_b:
        add_sculpted_rock_slab(
            bm, uv, cpos, rads, mat_idx=MAT_MAGMA, segs_u=18, segs_v=10,
            seed=bseed, uv_scale=UV_SCALE, tilt_deg=tilt, z_floor=Z_MIN, disp_func=_basalt_disp,
        )

    # Verify exact fly-through gap >= 45% width
    xs = [v.co.x for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    total_w = max(xs) - min(xs)
    total_h = max(zs)
    l_in = max(v.co.x for v in bm.verts if v.co.x < 0.0 and 0.4 <= v.co.z <= 10.5)
    r_in = min(v.co.x for v in bm.verts if v.co.x > 0.0 and 0.4 <= v.co.z <= 10.5)
    clear_w = r_in - l_in
    clear_h = min(v.co.z for v in bm.verts if abs(v.co.x) <= 6.0)
    print(
        f"  MUSTAFAR ARCH CLEARANCE: span={total_w:.1f}m, H={total_h:.1f}m, "
        f"clear_W={clear_w:.1f}m ({100.0 * clear_w / total_w:.1f}%), clear_H={clear_h:.1f}m, Z_min={min(zs):.2f}m"
    )

    obj = finalize_mesh_obj("Mustafar_Lava_Arch_AAA", bm, mats, split_angle_deg=38.0)
    out_glb = os.path.join(repo_root, "assets", "env", "mustafar_lava_arch_aaa.glb")
    st = export_glb_and_inspect(obj, out_glb)
    st["clear_w_pct"] = round(100.0 * clear_w / total_w, 1)
    return st


# ===========================================================================
# 12. 8-PANEL (4x2) HIGH-RES BLENDER 5.3 EEVEE STUDIO CONTACT SHEET RENDERER
# ===========================================================================

def _setup_studio_lighting(theme="neutral", ground_size=800.0):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"

    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")

    themes = {
        "tatooine": (
            0.18, (0.58, 0.46, 0.34, 1.0), 0.95, (0.64, 0.49, 0.34, 1.0),
            [("Key", (42, 0, 136), 4.0, (1.00, 0.92, 0.78)),
             ("Fill", (65, 0, -42), 1.4, (0.85, 0.72, 0.56)),
             ("Rim", (112, 0, 24), 1.6, (1.00, 0.84, 0.62))],
        ),
        "starkiller": (
            0.22, (0.28, 0.34, 0.44, 1.0), 0.95, (0.68, 0.74, 0.82, 1.0),
            [("Key", (46, 0, 136), 3.6, (1.00, 0.96, 0.92)),
             ("Fill", (64, 0, -48), 1.5, (0.72, 0.84, 1.00)),
             ("Rim", (114, 0, 22), 1.5, (1.00, 0.88, 0.78))],
        ),
        "mandalore": (
            0.24, (0.22, 0.21, 0.22, 1.0), 0.92, (0.30, 0.27, 0.25, 1.0),
            [("Key", (45, 0, 134), 3.7, (1.00, 0.93, 0.84)),
             ("Fill", (64, 0, -46), 1.5, (0.72, 0.80, 0.92)),
             ("Rim", (114, 0, 20), 1.7, (1.00, 0.78, 0.54))],
        ),
        "kamino": (
            0.30, (0.16, 0.22, 0.30, 1.0), 1.00, (0.18, 0.24, 0.32, 1.0),
            [("Key", (42, 0, 132), 3.8, (0.84, 0.92, 1.00)),
             ("Fill", (66, 0, -50), 1.8, (0.64, 0.78, 0.98)),
             ("Rim", (116, 0, 18), 2.0, (0.94, 0.96, 1.00))],
        ),
        "umbara": (
            0.34, (0.09, 0.12, 0.19, 1.0), 0.95, (0.14, 0.17, 0.24, 1.0),
            [("Key", (44, 0, 136), 3.6, (0.78, 0.92, 1.00)),
             ("Fill", (64, 0, -48), 1.8, (0.54, 0.78, 1.00)),
             ("Rim", (114, 0, 20), 2.2, (0.74, 0.95, 1.00))],
        ),
        "mustafar": (
            0.28, (0.17, 0.11, 0.09, 1.0), 0.90, (0.16, 0.09, 0.07, 1.0),
            [("Key", (46, 0, 134), 3.7, (1.00, 0.84, 0.68)),
             ("Fill", (64, 0, -46), 1.6, (0.96, 0.54, 0.32)),
             ("Rim", (112, 0, 22), 1.9, (1.00, 0.72, 0.44))],
        ),
    }
    exp, bg_c, bg_s, g_col, lights = themes.get(theme, themes["starkiller"])
    scene.view_settings.exposure = exp
    if bg:
        bg.inputs["Color"].default_value = bg_c
        bg.inputs["Strength"].default_value = bg_s

    for lname, rot_deg, energy, col in lights:
        ldata = bpy.data.lights.new(lname, type="SUN")
        ldata.energy = energy
        ldata.color = col
        ldata.angle = math.radians(2.8)
        lobj = bpy.data.objects.new(lname, ldata)
        lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lobj)

    # Ground plane strictly at Z = 0.0 (glTF Y = 0.0) so subterranean skirts embed cleanly!
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=ground_size)
    for v in bm.verts:
        v.co.z = 0.0
    me = bpy.data.meshes.new("StudioGroundMesh")
    bm.to_mesh(me)
    bm.free()
    mat_g = bpy.data.materials.new("StudioGroundMat")
    mat_g.use_nodes = True
    bsdf = mat_g.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = g_col
    bsdf.inputs["Roughness"].default_value = 0.88
    me.materials.append(mat_g)
    gobj = bpy.data.objects.new("StudioGround", me)
    bpy.context.collection.objects.link(gobj)


def _render_single_view(glb_path, out_png, cam_pos, target, lens, res_xy, theme, ground_size=800.0):
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=glb_path)
    _setup_studio_lighting(theme=theme, ground_size=ground_size)

    scene = bpy.context.scene
    scene.render.resolution_x = res_xy[0]
    scene.render.resolution_y = res_xy[1]
    scene.render.resolution_percentage = 100

    cam_d = bpy.data.cameras.new("StudioCam")
    cam_d.clip_start = 0.25
    cam_d.clip_end = 4000.0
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
    tile_w, tile_h = 840, 640

    panel_specs = [
        (
            "tatooine_canyon_arch.glb",
            "1. TATOOINE BEGGAR'S CANYON ARCH",
            (24.0, -72.0, 22.0), (0.0, 0.0, 10.5), 38.0, "tatooine", 600.0,
        ),
        (
            "tatooine_sandcrawler.glb",
            "2. EP. IV JAWA SANDCRAWLER",
            (38.0, -44.0, 19.5), (0.0, -0.5, 9.5), 40.0, "tatooine", 400.0,
        ),
        (
            "starkiller_trench_wall_aaa.glb",
            "3. STARKILLER TRENCH WALL & TURBOLASER",
            (46.0, -78.0, 38.0), (0.0, -2.0, 21.0), 38.0, "starkiller", 700.0,
        ),
        (
            "starkiller_collector_pit_aaa.glb",
            "4. STARKILLER SOLAR COLLECTOR RIM",
            (135.0, -185.0, 118.0), (0.0, 0.0, 18.0), 38.0, "starkiller", 1200.0,
        ),
        (
            "mandalore_sundari_ruins_aaa.glb",
            "5. MANDALORE SUNDARI RUINS & DOME RIBS",
            (54.0, -82.0, 36.0), (0.0, 2.0, 19.0), 38.0, "mandalore", 700.0,
        ),
        (
            "kamino_trident_drill_aaa.glb",
            "6. KAMINO CIS TRIDENT ASSAULT SHIP",
            (52.0, -82.0, 35.0), (0.0, 0.0, 21.5), 38.0, "kamino", 500.0,
        ),
        (
            "umbara_mhc_aaa.glb",
            "7. UMBARA MOBILE HEAVY CANNON (MHC)",
            (32.0, -44.0, 21.0), (0.0, -0.8, 7.2), 38.0, "umbara", 350.0,
        ),
        (
            "mustafar_lava_arch_aaa.glb",
            "8. MUSTAFAR COLUMNAR BASALT LAVA ARCH",
            (26.0, -76.0, 23.0), (0.0, 0.0, 10.5), 38.0, "mustafar", 600.0,
        ),
    ]

    try:
        font_hdr = ImageFont.truetype("arial.ttf", 22)
        font_lbl = ImageFont.truetype("arial.ttf", 14)
    except Exception:
        font_hdr = ImageFont.load_default()
        font_lbl = ImageFont.load_default()

    cols, rows = 4, 2
    hdr_h = 46
    lbl_h = 28
    sheet = Image.new("RGB", (tile_w * cols, tile_h * rows + hdr_h), (14, 15, 18))
    draw = ImageDraw.Draw(sheet)

    tot_tris = sum(s["tris"] for s in all_stats)
    tot_mb = sum(s["size_kb"] for s in all_stats) / 1024.0
    hdr_txt = (
        f"OMEGA SQUADRONS v0.24.0 FILM-REFERENCE AAA PLANETARY LANDMARKS & WAR-MACHINES  |  "
        f"8 Packed PBR GLBs  |  Total {tot_tris:,} tris  |  {tot_mb:.2f} MB"
    )
    draw.rectangle([0, 0, sheet.width, hdr_h], fill=(20, 21, 26))
    draw.text((16, 11), hdr_txt, fill=(248, 228, 192), font=font_hdr)

    for idx, (fname, title, cpos, tgt, lens, theme, gsz) in enumerate(panel_specs):
        if fname not in by_name:
            continue
        st = by_name[fname]
        png_p = os.path.join(tmp_dir, f"panel_{idx}.png")
        _render_single_view(st["path"], png_p, cpos, tgt, lens, (tile_w, tile_h - lbl_h), theme, ground_size=gsz)
        im = Image.open(png_p).convert("RGB").resize((tile_w, tile_h - lbl_h), Image.LANCZOS)

        r = idx // cols
        c = idx % cols
        x0 = c * tile_w
        y0 = hdr_h + r * tile_h
        sheet.paste(im, (x0, y0 + lbl_h))

        extra = f" | gap {st['clear_w_pct']:.0f}%" if "clear_w_pct" in st else ""
        lbl = (
            f"{title}  [{st['tris']:,} tris | {st['size_kb'] / 1024.0:.2f} MB | "
            f"Y={st['bbox_min'][1]:.1f}..{st['bbox_max'][1]:.1f}m{extra}]"
        )
        draw.rectangle([x0, y0, x0 + tile_w, y0 + lbl_h], fill=(18, 19, 24))
        draw.text((x0 + 9, y0 + 6), lbl, fill=(242, 224, 190), font=font_lbl)
        draw.rectangle([x0, y0, x0 + tile_w - 1, y0 + tile_h - 1], outline=(78, 72, 66), width=2)

    sheet.save(studio_out, format="PNG", optimize=True)
    print(f"RENDERED 8-PANEL STUDIO CONTACT SHEET: {studio_out} ({sheet.width}x{sheet.height})")


def main():
    repo_root, studio_out, skip_render, only_assets = parse_args()
    tmp_dir = os.path.join(repo_root, "tools", "_tmp_v0240_planetary")
    os.makedirs(tmp_dir, exist_ok=True)

    builders = [
        ("tatooine_canyon_arch", build_tatooine_canyon_arch),
        ("tatooine_sandcrawler", build_tatooine_sandcrawler),
        ("starkiller_trench_wall_aaa", build_starkiller_trench_wall),
        ("starkiller_collector_pit_aaa", build_starkiller_collector_pit),
        ("mandalore_sundari_ruins_aaa", build_mandalore_sundari_ruins),
        ("kamino_trident_drill_aaa", build_kamino_trident_drill),
        ("umbara_mhc_aaa", build_umbara_mhc),
        ("mustafar_lava_arch_aaa", build_mustafar_lava_arch),
    ]

    all_stats = []
    for key, fn in builders:
        if only_assets is not None and key not in only_assets:
            glb_p = os.path.join(repo_root, "assets", "env", f"{key}.glb")
            if os.path.isfile(glb_p):
                all_stats.append(inspect_glb_file(glb_p))
            continue
        st = fn(repo_root, tmp_dir)
        all_stats.append(st)

    if not skip_render and len(all_stats) > 0:
        render_studio_contact_sheet(all_stats, studio_out, os.path.join(tmp_dir, "renders"))

    summary_json = os.path.splitext(studio_out)[0] + "_stats.json"
    os.makedirs(os.path.dirname(summary_json), exist_ok=True)
    with open(summary_json, "w", encoding="utf-8") as f:
        json.dump(all_stats, f, indent=2)

    if os.path.isdir(tmp_dir):
        shutil.rmtree(tmp_dir, ignore_errors=True)
    print("PLANETARY_LANDMARKS_V0240_OK")


if __name__ == "__main__":
    main()
