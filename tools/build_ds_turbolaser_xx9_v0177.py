#!/usr/bin/env python3
r"""
Build Episode IV (A New Hope) film-reference AAA XX-9 Heavy Turbolaser Tower
for Omega Squadrons v0.17.7.

Hierarchy (Blender Z-up, cannons facing +Y -> Godot -Z on glTF export_yup=True):
  TowerBase   (origin at bottom center 0,0,0; height 24.0)
    TurretHead (local 0, 0, 24.0; rotates yaw in Godot Y)
      GunPivot (local 0, 0.4, 4.2; pitches elevation in Godot X)
        MuzzleL (local -1.12, 10.6, 0.0)
        MuzzleR (local +1.12, 10.6, 0.0)

Usage:
  blender --background --python tools/build_ds_turbolaser_xx9_v0177.py -- \
    --out-root C:\Users\roese\Documents\godot-squadrons \
    --preview-dir <dir>

Strictly 7-bit ASCII. Requires Blender 5.x (with numpy & PIL).
"""

import math
import os
import shutil
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector
from PIL import Image, ImageFilter


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1 :]
    else:
        argv = []
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    preview_dir = ""
    i = 0
    while i < len(argv):
        if argv[i] == "--out-root" and i + 1 < len(argv):
            repo_root = os.path.abspath(argv[i + 1])
            i += 2
        elif argv[i] == "--preview-dir" and i + 1 < len(argv):
            preview_dir = os.path.abspath(argv[i + 1])
            i += 2
        else:
            i += 1
    return repo_root, preview_dir


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def smooth_fbm(h, w, seed, freqs=(8, 16, 32, 64)):
    acc = np.zeros((h, w), dtype=np.float32)
    amp = 0.5
    norm = 0.0
    rng = np.random.default_rng(seed)
    for freq in freqs:
        g = rng.uniform(-1.0, 1.0, size=(freq, freq)).astype(np.float32)
        im = Image.fromarray(((g * 0.5 + 0.5) * 255.0).astype(np.uint8), mode="L")
        up = np.asarray(im.resize((w, h), Image.BICUBIC), dtype=np.float32) / 255.0 * 2.0 - 1.0
        acc += up * amp
        norm += amp
        amp *= 0.5
    return np.clip(acc / max(1e-5, norm), -1.0, 1.0)


def sobel_normal(height, strength=3.2):
    gx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5 * strength
    gy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5 * strength
    nx = -gx
    ny = gy
    nz = np.ones_like(height)
    inv_len = 1.0 / np.maximum(1e-6, np.sqrt(nx * nx + ny * ny + nz * nz))
    vec = np.stack([nx * inv_len, ny * inv_len, nz * inv_len], axis=2)
    return np.clip((vec * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)


def save_rgb(path, arr_u8, quality=92):
    Image.fromarray(arr_u8, mode="RGB").save(path, format="JPEG", quality=quality, optimize=True)


def generate_textures(tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    sz = 1024

    # ------------------------------------------------------------------
    # 1. ds_xx9_armor: Bright weathered ANH Death Star silver-grey plating
    # ------------------------------------------------------------------
    rng = np.random.default_rng(1977)
    seam = np.zeros((sz, sz), dtype=np.float32)
    bevel = np.zeros((sz, sz), dtype=np.float32)
    pvar = np.zeros((sz, sz), dtype=np.float32)
    height = np.zeros((sz, sz), dtype=np.float32)
    rivet = np.zeros((sz, sz), dtype=np.float32)

    y_cuts = [0]
    cy = 0
    while cy < sz:
        cy += int(rng.integers(56, 120))
        if cy < sz:
            y_cuts.append(cy)
    y_cuts.append(sz)

    for iy in range(len(y_cuts) - 1):
        y0, y1 = y_cuts[iy], y_cuts[iy + 1]
        seam[max(0, y0) : min(sz, y0 + 2), :] = 1.0
        if y0 + 4 < sz:
            bevel[y0 + 2 : min(sz, y0 + 4), :] += 0.45
        if y0 - 2 >= 0:
            bevel[y0 - 2 : y0, :] -= 0.25
        brng = np.random.default_rng(800 + iy * 19)
        x_cuts = [0]
        cx = 0
        while cx < sz:
            cx += int(brng.integers(64, 156))
            if cx < sz:
                x_cuts.append(cx)
        x_cuts.append(sz)
        for ix in range(len(x_cuts) - 1):
            x0, x1 = x_cuts[ix], x_cuts[ix + 1]
            v = float(brng.uniform(-0.075, 0.075))
            pvar[y0:y1, x0:x1] = v
            height[y0:y1, x0:x1] += v * 2.4
            seam[y0:y1, max(0, x0) : min(sz, x0 + 2)] = np.maximum(
                seam[y0:y1, max(0, x0) : min(sz, x0 + 2)], 0.92
            )
            if x0 + 4 < sz:
                bevel[y0:y1, x0 + 2 : min(sz, x0 + 4)] += 0.36
            if (y1 - y0) >= 60 and (x1 - x0) >= 72:
                for ry in (y0 + 7, y1 - 9):
                    for rx in (x0 + 7, x1 - 9):
                        rivet[ry : ry + 2, rx : rx + 2] = 1.0
            if brng.random() < 0.28 and (y1 - y0) >= 68 and (x1 - x0) >= 84:
                hy0 = y0 + int((y1 - y0) * 0.25)
                hy1 = y1 - int((y1 - y0) * 0.25)
                hx0 = x0 + int((x1 - x0) * 0.22)
                hx1 = x1 - int((x1 - x0) * 0.22)
                height[hy0:hy1, hx0:hx1] -= 0.30
                seam[hy0 : hy0 + 2, hx0:hx1] = 1.0
                seam[hy1 - 2 : hy1, hx0:hx1] = 1.0
                seam[hy0:hy1, hx0 : hx0 + 2] = 1.0
                seam[hy0:hy1, hx1 - 2 : hx1] = 1.0

    # Vertical oil/exhaust streaking down armor pedestal matching ANH studio model
    fbm_a = smooth_fbm(sz, sz, 101, freqs=(8, 16, 32, 64))
    streak_raw = smooth_fbm(64, sz, 202, freqs=(4, 8, 16, 32))
    streak_img = Image.fromarray(((streak_raw * 0.5 + 0.5) * 255.0).astype(np.uint8), mode="L")
    streak = np.asarray(streak_img.resize((sz, sz), Image.BILINEAR), dtype=np.float32) / 255.0 * 2.0 - 1.0
    grime = np.clip((fbm_a * 0.45 + streak * 0.55) * 0.85 + 0.12, 0.0, 1.0)

    # Bright silver-grey ANH ceramic durasteel (mean ~180/255, warm olive-slate weathering)
    base_rgb = np.stack([
        np.full((sz, sz), 0.725, dtype=np.float32),
        np.full((sz, sz), 0.742, dtype=np.float32),
        np.full((sz, sz), 0.748, dtype=np.float32),
    ], axis=2)
    alb = base_rgb * (1.0 + pvar[:, :, None])
    alb *= (1.0 - seam[:, :, None] * 0.38)
    alb += bevel[:, :, None] * 0.055
    alb *= (1.0 - rivet[:, :, None] * 0.34)
    # Subtle warm weathered olive-brown grime in streaks matching Bradford's auction studio prop
    grime_col = np.array([0.40, 0.41, 0.36], dtype=np.float32)
    alb = alb * (1.0 - grime[:, :, None] * 0.24) + grime_col * (grime[:, :, None] * 0.24)
    armor_alb_u8 = np.clip(alb * 255.0, 28, 232).astype(np.uint8)

    h_armor = height - seam * 0.72 - rivet * 0.42 + fbm_a * 0.12
    armor_nrm_u8 = sobel_normal(h_armor, strength=3.6)

    ao_a = np.clip(1.0 - seam * 0.48 - grime * 0.18 - rivet * 0.24, 0.42, 1.0)
    rough_a = np.clip(0.68 + grime * 0.14 + seam * 0.12 - pvar * 0.35, 0.58, 0.86)
    metal_a = np.clip(0.24 - grime * 0.08 + pvar * 0.18, 0.12, 0.34)
    armor_orm_u8 = np.clip(np.stack([ao_a, rough_a, metal_a], axis=2) * 255.0, 0, 255).astype(np.uint8)

    # ------------------------------------------------------------------
    # 2. ds_xx9_gunmetal: Dark brushed Imperial heavy cannon alloy
    # ------------------------------------------------------------------
    g_fbm = smooth_fbm(sz, sz, 303, freqs=(16, 32, 64))
    brush_1d = smooth_fbm(sz, 32, 404, freqs=(16, 32))
    brush = np.asarray(
        Image.fromarray(((brush_1d * 0.5 + 0.5) * 255.0).astype(np.uint8), mode="L").resize((sz, sz), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 * 2.0 - 1.0
    yy = np.arange(sz, dtype=np.int32)
    rib = ((yy % 32) < 3).astype(np.float32)[:, None] * np.ones((1, sz), dtype=np.float32)

    gm_rgb = np.stack([
        np.full((sz, sz), 0.285, dtype=np.float32),
        np.full((sz, sz), 0.300, dtype=np.float32),
        np.full((sz, sz), 0.315, dtype=np.float32),
    ], axis=2)
    gm_alb = gm_rgb * (1.0 + g_fbm[:, :, None] * 0.16 + brush[:, :, None] * 0.08) * (1.0 - rib[:, :, None] * 0.28)
    gun_alb_u8 = np.clip(gm_alb * 255.0, 16, 130).astype(np.uint8)
    gun_nrm_u8 = sobel_normal(g_fbm * 0.18 + brush * 0.10 - rib * 0.55, strength=3.4)
    ao_g = np.clip(1.0 - rib * 0.45, 0.52, 1.0)
    rough_g = np.clip(0.42 + g_fbm * 0.08 + rib * 0.12, 0.32, 0.58)
    metal_g = np.clip(0.78 - rib * 0.10 + g_fbm * 0.06, 0.62, 0.88)
    gun_orm_u8 = np.clip(np.stack([ao_g, rough_g, metal_g], axis=2) * 255.0, 0, 255).astype(np.uint8)

    # ------------------------------------------------------------------
    # 3. ds_xx9_optics: Recessed Imperial sensor slits / emerald glow
    # ------------------------------------------------------------------
    opt_alb_u8 = np.full((256, 256, 3), (30, 68, 42), dtype=np.uint8)
    opt_emi_u8 = np.zeros((256, 256, 3), dtype=np.uint8)
    opt_emi_u8[64:192, 32:224] = (64, 245, 110)

    paths = {
        "armor_alb": os.path.join(tex_dir, "ds_xx9_armor_alb.jpg"),
        "armor_nrm": os.path.join(tex_dir, "ds_xx9_armor_nrm.jpg"),
        "armor_orm": os.path.join(tex_dir, "ds_xx9_armor_orm.jpg"),
        "gun_alb": os.path.join(tex_dir, "ds_xx9_gun_alb.jpg"),
        "gun_nrm": os.path.join(tex_dir, "ds_xx9_gun_nrm.jpg"),
        "gun_orm": os.path.join(tex_dir, "ds_xx9_gun_orm.jpg"),
        "opt_alb": os.path.join(tex_dir, "ds_xx9_opt_alb.jpg"),
        "opt_emi": os.path.join(tex_dir, "ds_xx9_opt_emi.jpg"),
    }
    save_rgb(paths["armor_alb"], armor_alb_u8, 92)
    save_rgb(paths["armor_nrm"], armor_nrm_u8, 92)
    save_rgb(paths["armor_orm"], armor_orm_u8, 90)
    save_rgb(paths["gun_alb"], gun_alb_u8, 92)
    save_rgb(paths["gun_nrm"], gun_nrm_u8, 92)
    save_rgb(paths["gun_orm"], gun_orm_u8, 90)
    save_rgb(paths["opt_alb"], opt_alb_u8, 92)
    save_rgb(paths["opt_emi"], opt_emi_u8, 92)
    return paths


def make_pbr_mat(name, alb_path, nrm_path=None, orm_path=None, emi_path=None, metallic=0.2, roughness=0.72, emi_str=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    img_alb = bpy.data.images.load(alb_path)
    img_alb.pack()
    tex_alb.image = img_alb
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    if orm_path:
        tex_orm = nt.nodes.new("ShaderNodeTexImage")
        img_orm = bpy.data.images.load(orm_path)
        img_orm.colorspace_settings.name = "Non-Color"
        img_orm.pack()
        tex_orm.image = img_orm
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    else:
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness

    if nrm_path:
        tex_nrm = nt.nodes.new("ShaderNodeTexImage")
        img_nrm = bpy.data.images.load(nrm_path)
        img_nrm.colorspace_settings.name = "Non-Color"
        img_nrm.pack()
        tex_nrm.image = img_nrm
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = 1.15
        nt.links.new(tex_nrm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if emi_path and emi_str > 0.0:
        tex_emi = nt.nodes.new("ShaderNodeTexImage")
        img_emi = bpy.data.images.load(emi_path)
        img_emi.pack()
        tex_emi.image = img_emi
        nt.links.new(tex_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emi_str

    return mat


def box_project_uv(bm, scale=0.14):
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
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


def add_box(bm, mat_idx, size_xyz, center_xyz, bevel_w=0.0, rot_euler=None):
    sx, sy, sz = size_xyz
    m = Matrix.Diagonal((sx, sy, sz, 1.0))
    if rot_euler is not None:
        m = rot_euler.to_matrix().to_4x4() @ m
    m = Matrix.Translation(center_xyz) @ m
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    verts = ret["verts"]
    faces = list({f for v in verts for f in v.link_faces})
    edges = list({e for v in verts for e in v.link_edges})
    for f in faces:
        f.material_index = mat_idx
    if bevel_w > 0.0:
        res = bmesh.ops.bevel(
            bm, geom=edges, offset=bevel_w, offset_type="OFFSET",
            segments=1, profile=0.5, affect="EDGES", clamp_overlap=True,
        )
        for f in res.get("faces", []):
            f.material_index = mat_idx


def add_frustum(bm, mat_idx, bot_xy, top_xy, z0, z1, bevel_w=0.14):
    bx, by = bot_xy[0] * 0.5, bot_xy[1] * 0.5
    tx, ty = top_xy[0] * 0.5, top_xy[1] * 0.5
    vs = [
        bm.verts.new((-bx, -by, z0)),
        bm.verts.new((bx, -by, z0)),
        bm.verts.new((bx, by, z0)),
        bm.verts.new((-bx, by, z0)),
        bm.verts.new((-tx, -ty, z1)),
        bm.verts.new((tx, -ty, z1)),
        bm.verts.new((tx, ty, z1)),
        bm.verts.new((-tx, ty, z1)),
    ]
    quads = [
        (vs[0], vs[3], vs[2], vs[1]),
        (vs[4], vs[5], vs[6], vs[7]),
        (vs[0], vs[1], vs[5], vs[4]),
        (vs[1], vs[2], vs[6], vs[5]),
        (vs[2], vs[3], vs[7], vs[6]),
        (vs[3], vs[0], vs[4], vs[7]),
    ]
    faces = []
    for q in quads:
        f = bm.faces.new(q)
        f.material_index = mat_idx
        faces.append(f)
    if bevel_w > 0.0:
        edges = list({e for f in faces for e in f.edges})
        res = bmesh.ops.bevel(
            bm, geom=edges, offset=bevel_w, offset_type="OFFSET",
            segments=1, profile=0.5, affect="EDGES", clamp_overlap=True,
        )
        for f in res.get("faces", []):
            f.material_index = mat_idx


def add_cyl(bm, mat_idx, r0, r1, length, segs, xform, cap=True):
    ret = bmesh.ops.create_cone(
        bm, cap_ends=cap, cap_tris=False, segments=segs,
        radius1=r0, radius2=r1, depth=length, matrix=xform,
    )
    for v in ret["verts"]:
        for f in v.link_faces:
            f.material_index = mat_idx


def finish_mesh_obj(name, bm, mats, uv_scale=0.14):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    box_project_uv(bm, scale=uv_scale)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)
    # Crisp flat-bevel shading on hard-surface armor, smooth on cylinders
    for p in me.polygons:
        p.use_smooth = (p.material_index == 1)
    return obj


def build_tower_base(mats):
    """Build tall tapered ANH XX-9 armored pedestal + plinth + 24-seg azimuth ring (z=0..24.0)."""
    bm = bmesh.new()

    # Stepped beveled armored mounting plinth (11.8x11.8 -> 10.6x10.6)
    add_box(bm, 0, (11.8, 11.8, 0.9), (0.0, 0.0, 0.45), bevel_w=0.14)
    add_box(bm, 0, (10.6, 10.6, 0.9), (0.0, 0.0, 1.35), bevel_w=0.12)
    # 8 perimeter anchor gusset blocks + floor conduits
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            add_box(bm, 1, (1.4, 1.4, 1.1), (sx * 5.2, sy * 5.2, 0.55), bevel_w=0.06)
            add_box(bm, 0, (1.6, 0.8, 1.4), (sx * 4.5, sy * 4.5, 1.65), bevel_w=0.06)
    for ang_deg in (0, 90, 180, 270):
        rad = math.radians(ang_deg)
        px, py = math.sin(rad) * 5.3, math.cos(rad) * 5.3
        sx, sy = (2.6, 1.1) if ang_deg in (0, 180) else (1.1, 2.6)
        add_box(bm, 1, (sx, sy, 0.65), (px, py, 0.55), bevel_w=0.05)

    # Tall tapered 4-tier armored frustum pedestal (z=1.8 .. 22.8)
    tiers = [
        ((9.6, 9.6), (8.85, 8.85), 1.8, 7.1),
        ((8.72, 8.72), (8.00, 8.00), 7.22, 12.4),
        ((7.88, 7.88), (7.16, 7.16), 12.52, 17.6),
        ((7.04, 7.04), (6.40, 6.40), 17.72, 22.8),
    ]
    for bot_xy, top_xy, z0, z1 in tiers:
        add_frustum(bm, 0, bot_xy, top_xy, z0, z1, bevel_w=0.14)
        # Recessed dark gunmetal seam collar between tiers
        add_box(bm, 1, (top_xy[0] - 0.16, top_xy[1] - 0.16, 0.24), (0.0, 0.0, z1 + 0.06), bevel_w=0.02)

    # Layered side armor plates, vertical twin conduits, louvered vents & upper mechanical clusters
    for side_idx in range(4):
        rot = Matrix.Rotation(math.radians(side_idx * 90.0), 4, "Z")

        def p_box(mat_i, sz, loc, bev=0.04):
            m = rot @ Matrix.Translation(loc) @ Matrix.Diagonal((sz[0], sz[1], sz[2], 1.0))
            ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
            verts = ret["verts"]
            for v in verts:
                for f in v.link_faces:
                    f.material_index = mat_i
            if bev > 0.0:
                edges = list({e for v in verts for e in v.link_edges})
                res = bmesh.ops.bevel(bm, geom=edges, offset=bev, offset_type="OFFSET", segments=1, profile=0.5, affect="EDGES", clamp_overlap=True)
                for f in res.get("faces", []):
                    f.material_index = mat_i

        # Upper-mid greeble mechanical box cluster (iconic ANH reference detail)
        p_box(0, (2.4, 0.55, 2.2), (0.0, 3.62, 17.2), 0.05)
        p_box(1, (1.6, 0.48, 0.45), (0.0, 3.82, 18.0), 0.03)
        p_box(1, (0.9, 0.45, 1.35), (1.35, 3.60, 16.5), 0.03)
        # Lower maintenance hatch & louvered vent strips
        p_box(0, (2.8, 0.42, 3.0), (-0.6, 4.32, 6.2), 0.05)
        p_box(1, (2.2, 0.28, 0.26), (-0.6, 4.46, 5.2), 0.02)
        p_box(1, (2.2, 0.28, 0.26), (-0.6, 4.46, 5.8), 0.02)
        p_box(1, (2.2, 0.28, 0.26), (-0.6, 4.46, 6.4), 0.02)
        # Mid-tier protruding armor plates
        p_box(0, (2.1, 0.36, 3.4), (1.5, 4.02, 11.4), 0.04)
        p_box(0, (1.6, 0.34, 2.4), (-1.7, 3.98, 12.2), 0.04)
        # Tiny vertical twin armored conduit pipes + mounting collars flush along tapered face
        if side_idx % 2 == 0:
            for cx in (-2.05, -1.55):
                xf = rot @ Matrix.Translation((cx, 3.82, 11.8)) @ Matrix.Rotation(math.radians(4.8), 4, "X")
                add_cyl(bm, 1, 0.14, 0.14, 15.6, 12, xf)
                for cz in (-5.2, -1.6, 2.0, 5.6):
                    cf = xf @ Matrix.Translation((0.0, 0.0, cz))
                    add_cyl(bm, 0, 0.22, 0.22, 0.34, 12, cf)
        else:
            # Tiny recessed green status slit on side upper armor
            p_box(2, (0.75, 0.18, 0.18), (0.0, 3.38, 20.6), 0.0)
            # Vertical exhaust louver bank
            for lz in range(4):
                p_box(1, (1.8, 0.32, 0.22), (0.0, 3.66, 14.0 + lz * 0.65), 0.02)

    # 24-segment circular azimuth turret bearing ring (z=22.8 .. 24.0)
    add_cyl(bm, 1, 3.22, 3.12, 0.85, 24, Matrix.Translation((0.0, 0.0, 23.22)))
    add_cyl(bm, 0, 3.38, 3.24, 0.36, 24, Matrix.Translation((0.0, 0.0, 23.82)))
    # 12 recessed bearing bolt lugs around azimuth collar
    for bi in range(12):
        ang = math.radians(bi * 30.0)
        bx, by = math.cos(ang) * 3.20, math.sin(ang) * 3.20
        m = Matrix.Translation((bx, by, 23.35)) @ Matrix.Rotation(ang, 4, "Z") @ Matrix.Diagonal((0.38, 0.28, 0.52, 1.0))
        ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
        for v in ret["verts"]:
            for f in v.link_faces:
                f.material_index = 0

    return finish_mesh_obj("TowerBase", bm, mats, uv_scale=0.11)


def build_turret_head(mats):
    """
    Build iconic ANH XX-9 gunhouse (local origin at z=0 seated on TowerBase top z=24.0).
    Split through upper-front center by deep recessed twin-gun elevation cradle slot (width 2.9).
    """
    bm = bmesh.new()

    # Lower armored deck ring & skirt (z=0..2.2)
    add_frustum(bm, 0, (7.4, 8.0), (7.1, 7.6), 0.0, 2.25, bevel_w=0.16)

    # Left & Right tall armored cheeks flanking the deep central gun elevation cradle slot (width 3.0)
    for sx in (-1.0, 1.0):
        # Main cheek block (x centered at +/-2.45, width 2.1, y=-1.0..+3.25, z=2.1..7.8)
        cx = sx * 2.52
        add_box(bm, 0, (2.15, 6.2, 5.5), (cx, 0.35, 4.9), bevel_w=0.14)
        # Tapered upper sloped armor cap over each cheek
        add_box(bm, 0, (1.85, 5.6, 0.85), (sx * 2.40, 0.25, 7.65), bevel_w=0.10)
        # Stepped outer cheek armor plates + access hatch
        add_box(bm, 0, (0.38, 4.1, 3.4), (sx * 3.62, -0.35, 4.65), bevel_w=0.06)
        add_box(bm, 1, (0.30, 1.8, 0.32), (sx * 3.68, -1.0, 3.6), bevel_w=0.02)
        add_box(bm, 1, (0.30, 1.8, 0.32), (sx * 3.68, -1.0, 4.2), bevel_w=0.02)
        add_box(bm, 0, (0.42, 1.4, 2.2), (sx * 3.62, 1.85, 4.4), bevel_w=0.05)
        # Front cheek rangefinder hood + recessed emerald optic sensor lens
        add_box(bm, 1, (1.15, 0.55, 1.05), (sx * 2.48, 3.38, 5.85), bevel_w=0.04)
        add_box(bm, 2, (0.72, 0.14, 0.34), (sx * 2.48, 3.62, 5.85), bevel_w=0.0)
        # Lower front cheek chamfer armor plate & vent grill
        add_box(bm, 1, (1.42, 0.36, 1.25), (sx * 2.48, 3.42, 3.35), bevel_w=0.03)
        # Top cheek maintenance hatch
        add_box(bm, 1, (1.05, 1.45, 0.24), (sx * 2.40, -0.75, 8.08), bevel_w=0.03)

    # Solid rear armored bustle wall closing back of gun slot (x=-3.2..3.2, y=-3.75..-1.25)
    add_box(bm, 0, (6.5, 2.8, 5.6), (0.0, -2.52, 4.95), bevel_w=0.14)
    add_box(bm, 0, (5.8, 2.4, 0.85), (0.0, -2.42, 7.65), bevel_w=0.10)
    # Recessed rear cooling radiator vents + armored louvers
    add_box(bm, 1, (4.4, 0.38, 3.1), (0.0, -3.86, 4.8), bevel_w=0.04)
    for lz in range(5):
        add_box(bm, 0, (4.0, 0.24, 0.24), (0.0, -3.98, 3.65 + lz * 0.56), bevel_w=0.02)
    # Inner gun cradle armored recess floor & side gear housings
    add_box(bm, 1, (3.1, 4.6, 0.45), (0.0, 0.75, 2.28), bevel_w=0.03)
    for sx in (-1.0, 1.0):
        # Elevation curved rack teeth ribs inside cheek slot
        for ri in range(5):
            ang = math.radians(-18.0 + ri * 20.0)
            ry = 0.4 + math.cos(ang) * 1.95
            rz = 4.2 + math.sin(ang) * 1.95
            add_box(bm, 1, (0.36, 0.48, 0.34), (sx * 1.48, ry, rz), bevel_w=0.02)
    # Small top central rangefinder bridge box behind gun slot
    add_box(bm, 0, (3.0, 1.65, 1.15), (0.0, -1.95, 8.22), bevel_w=0.06)
    add_box(bm, 2, (1.2, 0.16, 0.20), (0.0, -1.16, 8.38), bevel_w=0.0)

    obj = finish_mesh_obj("TurretHead", bm, mats, uv_scale=0.12)
    obj.location = (0.0, 0.0, 24.0)
    return obj


def build_gun_pivot(mats):
    """
    Build heavy trunnion drum + twin finned XX-9 turbolaser barrels pointing +Y.
    Local origin sits at elevation pivot (0, 0.4, 4.2) inside TurretHead.
    """
    bm = bmesh.new()

    # Heavy 24-segment horizontal armored trunnion drum (aligned along X axis)
    tr_xf = Matrix.Rotation(math.radians(90.0), 4, "Y")
    add_cyl(bm, 1, 1.42, 1.42, 3.12, 24, tr_xf)
    for sx in (-1.0, 1.0):
        add_cyl(bm, 0, 1.56, 1.56, 0.32, 24, Matrix.Translation((sx * 1.24, 0.0, 0.0)) @ tr_xf)

    # Central connecting yoke bridge between twin barrels
    add_box(bm, 1, (2.24, 1.85, 1.10), (0.0, 1.05, 0.0), bevel_w=0.06)

    # Twin parallel heavy XX-9 turbolaser barrels (x = +/- 1.04, pointing +Y)
    fwd_xf = Matrix.Rotation(math.radians(-90.0), 4, "X")  # cylinder +Z -> +Y
    for sx in (-1.0, 1.0):
        bx = sx * 1.04
        # 1. Heavy armored breech housing (y = -0.3 .. +2.1)
        add_box(bm, 1, (1.12, 2.40, 1.28), (bx, 0.90, 0.0), bevel_w=0.06)
        add_box(bm, 0, (1.24, 0.72, 1.40), (bx, 1.62, 0.0), bevel_w=0.05)

        # 2. 8 finned recoil cooling collars along barrel jacket (y = 2.0 .. 4.9)
        add_cyl(bm, 1, 0.44, 0.42, 3.20, 24, Matrix.Translation((bx, 3.50, 0.0)) @ fwd_xf)
        for fi in range(8):
            fy = 2.15 + fi * 0.38
            add_cyl(bm, 1, 0.60, 0.60, 0.14, 24, Matrix.Translation((bx, fy, 0.0)) @ fwd_xf)

        # 3. Stepped tapered mid-barrel jacket + clamping flange rings (y = 4.9 .. 7.8)
        add_cyl(bm, 1, 0.38, 0.30, 2.95, 24, Matrix.Translation((bx, 6.38, 0.0)) @ fwd_xf)
        for ry, rr in ((5.35, 0.46), (6.50, 0.41), (7.62, 0.38)):
            add_cyl(bm, 0, rr, rr, 0.24, 24, Matrix.Translation((bx, ry, 0.0)) @ fwd_xf)

        # Under-barrel power feed conduit tube & brackets
        add_cyl(bm, 1, 0.12, 0.12, 5.20, 12, Matrix.Translation((bx, 4.45, -0.58)) @ fwd_xf)
        for sy_b in (2.6, 4.4, 6.2):
            add_box(bm, 0, (0.26, 0.28, 0.48), (bx, sy_b, -0.34), bevel_w=0.02)

        # 4. Slender forward barrel tube + flared slotted muzzle flash suppressor (y = 7.8 .. 10.45)
        add_cyl(bm, 1, 0.24, 0.22, 2.15, 24, Matrix.Translation((bx, 8.88, 0.0)) @ fwd_xf)
        add_cyl(bm, 1, 0.34, 0.42, 0.56, 24, Matrix.Translation((bx, 10.08, 0.0)) @ fwd_xf)
        # Flared muzzle lip ring + dark recessed bore collar
        add_cyl(bm, 0, 0.45, 0.45, 0.14, 24, Matrix.Translation((bx, 10.36, 0.0)) @ fwd_xf)
        # Recessed tiny green charge ring deep inside bore
        add_cyl(bm, 2, 0.16, 0.16, 0.08, 16, Matrix.Translation((bx, 10.28, 0.0)) @ fwd_xf)

    obj = finish_mesh_obj("GunPivot", bm, mats, uv_scale=0.18)
    obj.location = (0.0, 0.4, 4.2)
    return obj


def render_closeup(preview_path):
    os.makedirs(os.path.dirname(preview_path), exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 960
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.2

    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.035, 0.042, 0.058, 1.0)
        bg.inputs["Strength"].default_value = 0.9

    # Bright studio key + cool fill + rim matching ANH Death Star orbital sun
    def add_sun(name, rot_deg, energy, col):
        ldata = bpy.data.lights.new(name, type="SUN")
        ldata.energy = energy
        ldata.color = col
        lobj = bpy.data.objects.new(name, ldata)
        lobj.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lobj)

    add_sun("KeySun", (52, 0, 145), 3.4, (1.0, 0.99, 0.97))
    add_sun("FillSun", (68, 0, -45), 1.0, (0.68, 0.78, 0.96))
    add_sun("RimSun", (125, 0, 20), 0.9, (0.85, 0.92, 1.0))

    cam_d = bpy.data.cameras.new("AuditCam")
    cam_d.lens = 34.0
    cam_o = bpy.data.objects.new("AuditCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    cam_o.location = (38.0, 46.0, 26.5)
    target = Vector((0.0, 3.0, 17.5))
    cam_o.rotation_euler = (target - cam_o.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_o

    # Temporarily raise barrels +18 deg to showcase elevation articulation
    gp = bpy.data.objects.get("GunPivot")
    saved_rx = gp.rotation_euler.x if gp else 0.0
    if gp:
        gp.rotation_euler.x = math.radians(18.0)

    scene.render.filepath = preview_path
    bpy.ops.render.render(write_still=True)

    if gp:
        gp.rotation_euler.x = saved_rx


def main():
    repo_root, preview_dir = parse_args()
    out_glb = os.path.join(repo_root, "assets", "env", "ds_turbolaser_xx9.glb")
    tex_dir = os.path.join(repo_root, "tools", "_tmp_ds_xx9_tex")
    os.makedirs(os.path.dirname(out_glb), exist_ok=True)

    clear_scene()
    paths = generate_textures(tex_dir)

    mat_armor = make_pbr_mat(
        "ds_xx9_armor",
        paths["armor_alb"], paths["armor_nrm"], paths["armor_orm"],
    )
    mat_gun = make_pbr_mat(
        "ds_xx9_gunmetal",
        paths["gun_alb"], paths["gun_nrm"], paths["gun_orm"],
    )
    mat_opt = make_pbr_mat(
        "ds_xx9_optics",
        paths["opt_alb"], None, None, paths["opt_emi"],
        metallic=0.2, roughness=0.18, emi_str=3.5,
    )
    mats = [mat_armor, mat_gun, mat_opt]

    base_obj = build_tower_base(mats)
    head_obj = build_turret_head(mats)
    head_obj.parent = base_obj
    head_obj.matrix_parent_inverse = Matrix.Identity(4)

    gun_obj = build_gun_pivot(mats)
    gun_obj.parent = head_obj
    gun_obj.matrix_parent_inverse = Matrix.Identity(4)

    mz_l = bpy.data.objects.new("MuzzleL", None)
    mz_l.location = (-1.04, 10.60, 0.0)
    mz_l.parent = gun_obj
    mz_l.matrix_parent_inverse = Matrix.Identity(4)
    bpy.context.collection.objects.link(mz_l)

    mz_r = bpy.data.objects.new("MuzzleR", None)
    mz_r.location = (1.04, 10.60, 0.0)
    mz_r.parent = gun_obj
    mz_r.matrix_parent_inverse = Matrix.Identity(4)
    bpy.context.collection.objects.link(mz_r)

    # Export clean articulated GLB (export_apply=False preserves pivot origins!)
    bpy.ops.object.select_all(action="DESELECT")
    for o in (base_obj, head_obj, gun_obj, mz_l, mz_r):
        o.select_set(True)
    bpy.context.view_layer.objects.active = base_obj

    bpy.ops.export_scene.gltf(
        filepath=out_glb,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=False,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_jpeg_quality=88,
    )

    total_tris = sum(
        sum(max(0, len(p.vertices) - 2) for p in o.data.polygons)
        for o in (base_obj, head_obj, gun_obj)
    )
    print(f"EXPORTED ds_turbolaser_xx9.glb: tris={total_tris}, size={os.path.getsize(out_glb)/1024:.1f} KB")

    if preview_dir:
        render_closeup(os.path.join(preview_dir, "ds_turbolaser_xx9_closeup.png"))
        print(f"RENDERED {os.path.join(preview_dir, 'ds_turbolaser_xx9_closeup.png')}")

    if os.path.isdir(tex_dir):
        shutil.rmtree(tex_dir, ignore_errors=True)
    print("DS_TURBOLASER_XX9_OK")


if __name__ == "__main__":
    main()
