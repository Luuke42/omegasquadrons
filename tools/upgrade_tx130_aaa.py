import os
import math
import struct
import zlib
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix, Euler

# Omega Squadrons - TX-130 Saber-Class Republic Fighter Tank AAA Processor
# Built for Blender 5.3.1 -> Packed GLB for Godot 4.8 (assets/env/tx130_saber_tank_aaa.glb)
# Features:
#   - Preserves Sketchfab TX-130 Saber Tank silhouette & UV bake while upgrading textures to 2048x2048 PBR
#   - Normalizes orientation: +Z forward in Godot (-Y in Blender), Y=0 bottom hover plane (Z=0 in Blender)
#   - Canonical Saber Tank proportions (~8.2m long, uniform scale so turret ring & barrels remain perfectly circular)
#   - Separates clean mechanical combat pivots: CannonPod_L, CannonPod_R, DorsalTurret (+ DorsalGunPitch)
#   - Adds sculpted AAA film-reference details: recessed ventral cyan repulsorlift arrays, glowing cockpit visor
#     glass + mullions, glowing rear reactor radiator core + dual rear impulse thruster vents, beveled 32-seg
#     machined muzzle collars + inner plasma coils, bolted cupola bearing ring, targeting optic, comms whip antenna.
# Strictly 7-bit ASCII.

SRC_GLB = r"C:\Users\roese\.t3\userdata\providers\antigravity\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch\sketchfab\tx130\tx130_glb.glb"
OUT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\env\tx130_saber_tank_aaa.glb"
QA_DIR = r"C:\Users\roese\.t3\userdata\providers\antigravity\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch\tx130_aaa"

TARGET_LENGTH_M = 8.20


# ---------------------------------------------------------------------------
# Pure NumPy 2K PBR Texture Enhancement Pipeline (strictly 7-bit ASCII)
# ---------------------------------------------------------------------------

def _hash2(ix, iy, seed):
    n = (ix.astype(np.int64) * 374761393 + iy.astype(np.int64) * 668265263 + int(seed) * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)).astype(np.float32)) / 4294967295.0


def value_noise2(x, y, seed=0):
    ix = np.floor(x).astype(np.int64)
    iy = np.floor(y).astype(np.int64)
    fx = (x - np.floor(x)).astype(np.float32)
    fy = (y - np.floor(y)).astype(np.float32)
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    n00 = _hash2(ix, iy, seed)
    n10 = _hash2(ix + 1, iy, seed)
    n01 = _hash2(ix, iy + 1, seed)
    n11 = _hash2(ix + 1, iy + 1, seed)
    return (n00 * (1.0 - ux) + n10 * ux) * (1.0 - uy) + (n01 * (1.0 - ux) + n11 * ux) * uy


def fbm2(x, y, octaves=4, seed=11):
    val = np.zeros_like(x, dtype=np.float32)
    amp = 0.5
    freq = 1.0
    norm = 0.0
    for o in range(octaves):
        val += amp * value_noise2(x * freq, y * freq, seed + o * 37)
        norm += amp
        freq *= 2.04
        amp *= 0.5
    return val / max(1e-6, norm)


def smoothstep_np(e0, e1, x):
    t = np.clip((x - e0) / max(1e-6, (e1 - e0)), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def upscale_bilinear(arr, tw, th):
    h, w, _c = arr.shape
    if h == th and w == tw:
        return arr.copy()
    ys = np.linspace(0.0, h - 1.0, th, dtype=np.float32)
    xs = np.linspace(0.0, w - 1.0, tw, dtype=np.float32)
    y0 = np.floor(ys).astype(np.int32)
    x0 = np.floor(xs).astype(np.int32)
    y1 = np.minimum(y0 + 1, h - 1)
    x1 = np.minimum(x0 + 1, w - 1)
    wy = (ys - y0)[:, None, None]
    wx = (xs - x0)[None, :, None]
    top = arr[y0[:, None], x0[None, :]] * (1.0 - wx) + arr[y0[:, None], x1[None, :]] * wx
    bot = arr[y1[:, None], x0[None, :]] * (1.0 - wx) + arr[y1[:, None], x1[None, :]] * wx
    return (top * (1.0 - wy) + bot * wy).astype(np.float32)


def box_blur(arr, radius=1):
    out = arr.astype(np.float32)
    k = 2 * radius + 1
    for axis in (0, 1):
        pad_cfg = [(0, 0), (0, 0), (0, 0)]
        pad_cfg[axis] = (radius, radius)
        p = np.pad(out, pad_cfg, mode="edge")
        zshape = list(p.shape)
        zshape[axis] = 1
        p = np.concatenate([np.zeros(zshape, dtype=np.float32), p], axis=axis)
        cs = np.cumsum(p, axis=axis)
        if axis == 0:
            out = (cs[k:, :, :] - cs[:-k, :, :]) / float(k)
        else:
            out = (cs[:, k:, :] - cs[:, :-k, :]) / float(k)
    return out


def image_to_np(img):
    w, h = img.size[:]
    return np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)


def write_png_rgba(path, rgba_float):
    # Pure Python+NumPy+zlib lossless 8-bit PNG writer (100% deterministic, zero Blender ibuf save quirks)
    # Note: Blender images are bottom-up (row 0 = bottom), PNG is top-down (row 0 = top), so flip vertically!
    arr = np.clip(rgba_float * 255.0 + 0.5, 0.0, 255.0).astype(np.uint8)
    arr = np.ascontiguousarray(arr[::-1, :, :])
    h, w, _c = arr.shape
    raw_rows = b"".join(b"\x00" + arr[y].tobytes() for y in range(h))
    compressed = zlib.compress(raw_rows, level=6)

    def _chunk(ctype, data):
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", compressed)
        + _chunk(b"IEND", b"")
    )
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png_bytes)


def np_to_blender_image(name, rgba, colorspace="sRGB", save_path=None):
    assert save_path is not None
    write_png_rgba(save_path, rgba)
    if name in bpy.data.images:
        bpy.data.images.remove(bpy.data.images[name])
    img = bpy.data.images.load(save_path, check_existing=False)
    img.name = name
    img.colorspace_settings.name = colorspace
    img.pack()
    return img


def upgrade_pbr_textures(img_alb, img_orm, img_nrm):
    # Upgrade 1024x1024 Sketchfab maps to crisp 2048x2048 Clone Wars Republic AAA PBR maps
    tw, th = 2048, 2048
    alb_raw = upscale_bilinear(image_to_np(img_alb), tw, th)
    orm_raw = upscale_bilinear(image_to_np(img_orm), tw, th)
    nrm_raw = upscale_bilinear(image_to_np(img_nrm), tw, th)

    # Procedural multi-scale micro-weathering & brushed metal fields at 2K
    yy, xx = np.mgrid[0:th, 0:tw].astype(np.float32)
    u = xx / float(tw)
    v = yy / float(th)
    n_macro = fbm2(u * 14.0, v * 14.0, octaves=4, seed=101)
    n_fine = fbm2(u * 68.0, v * 68.0, octaves=4, seed=211)
    n_brush = value_noise2(u * 320.0, v * 46.0, seed=307) * 0.65 + value_noise2(u * 48.0, v * 310.0, seed=409) * 0.35
    n_chip = fbm2(u * 42.0 + 3.1, v * 42.0 - 1.7, octaves=3, seed=523)

    # Extract curvature / panel crease mask directly from the baked normal map
    nx = nrm_raw[:, :, 0] * 2.0 - 1.0
    ny = nrm_raw[:, :, 1] * 2.0 - 1.0
    nz = np.maximum(0.05, nrm_raw[:, :, 2] * 2.0 - 1.0)
    n_slope = np.sqrt(nx * nx + ny * ny)
    # High-pass normal divergence highlights beveled edges & panel seam grooves
    n_blur = box_blur(nrm_raw[:, :, :3], radius=3)
    n_edge = np.linalg.norm(nrm_raw[:, :, :3] - n_blur, axis=2)
    seam_mask = smoothstep_np(0.06, 0.28, n_edge)
    edge_wear = smoothstep_np(0.10, 0.32, n_slope) * smoothstep_np(0.46, 0.72, n_chip)

    # Edge-preserving anti-aliasing + subtle unsharp detail on Albedo
    rgb = alb_raw[:, :, :3].copy()
    rgb_b1 = box_blur(rgb, radius=1)
    rgb_b3 = box_blur(rgb, radius=3)
    edge_diff = np.abs(rgb - rgb_b1).mean(axis=2, keepdims=True)
    aa_w = smoothstep_np(0.03, 0.20, edge_diff)
    rgb = rgb * (1.0 - aa_w * 0.36) + rgb_b1 * (aa_w * 0.36)
    rgb = rgb + (rgb - rgb_b3) * (0.22 * (1.0 - aa_w))
    rgb = np.clip(rgb, 0.0, 1.0)

    r_ch = rgb[:, :, 0]
    g_ch = rgb[:, :, 1]
    b_ch = rgb[:, :, 2]
    lum = 0.299 * r_ch + 0.587 * g_ch + 0.114 * b_ch
    max_c = np.maximum(np.maximum(r_ch, g_ch), b_ch)
    min_c = np.minimum(np.minimum(r_ch, g_ch), b_ch)
    sat = (max_c - min_c) / np.maximum(max_c, 1e-4)

    # Segment Republic material zones cleanly in UV space
    is_red = smoothstep_np(0.32, 0.55, sat) * smoothstep_np(0.06, 0.16, r_ch - g_ch) * smoothstep_np(0.06, 0.16, r_ch - b_ch)
    is_gold = smoothstep_np(0.28, 0.50, sat) * smoothstep_np(0.04, 0.14, r_ch - b_ch) * smoothstep_np(0.02, 0.10, g_ch - b_ch) * (1.0 - is_red)
    is_dark_metal = (1.0 - smoothstep_np(0.18, 0.30, lum)) * (1.0 - is_red) * (1.0 - is_gold)
    is_hull = np.clip((1.0 - is_red) * (1.0 - is_gold) * (1.0 - is_dark_metal), 0.0, 1.0)

    # 1. Lift & warm Republic hull armor from dull flat grey to crisp weathered Republic white/warm light-grey
    hull_lifted = np.empty_like(rgb)
    hull_lifted[:, :, 0] = np.clip(rgb[:, :, 0] * 1.24 + 0.085, 0.0, 0.92)
    hull_lifted[:, :, 1] = np.clip(rgb[:, :, 1] * 1.22 + 0.080, 0.0, 0.90)
    hull_lifted[:, :, 2] = np.clip(rgb[:, :, 2] * 1.18 + 0.072, 0.0, 0.87)

    # 2. Enrich Clone Wars Republic Crimson liveries (deep authoritative GAR crimson with subtle wear)
    red_rich = np.empty_like(rgb)
    red_rich[:, :, 0] = np.clip(rgb[:, :, 0] * 1.22 + 0.055, 0.0, 0.72)
    red_rich[:, :, 1] = np.clip(rgb[:, :, 1] * 0.76, 0.0, 0.24)
    red_rich[:, :, 2] = np.clip(rgb[:, :, 2] * 0.72, 0.0, 0.22)

    # 3. Enrich Republic gold/ochre unit markings on forward sponsons
    gold_rich = np.empty_like(rgb)
    gold_rich[:, :, 0] = np.clip(rgb[:, :, 0] * 1.28 + 0.06, 0.0, 0.88)
    gold_rich[:, :, 1] = np.clip(rgb[:, :, 1] * 1.18 + 0.04, 0.0, 0.72)
    gold_rich[:, :, 2] = np.clip(rgb[:, :, 2] * 0.78, 0.0, 0.30)

    # 4. Crisp gunmetal dark mechanicals
    metal_rich = np.empty_like(rgb)
    metal_rich[:, :, 0] = np.clip(rgb[:, :, 0] * 0.92 + 0.025, 0.03, 0.34)
    metal_rich[:, :, 1] = np.clip(rgb[:, :, 1] * 0.94 + 0.027, 0.03, 0.35)
    metal_rich[:, :, 2] = np.clip(rgb[:, :, 2] * 0.98 + 0.032, 0.03, 0.38)

    # Recombine enhanced zones cleanly
    rgb_up = (
        hull_lifted * is_hull[:, :, None]
        + red_rich * is_red[:, :, None]
        + gold_rich * is_gold[:, :, None]
        + metal_rich * is_dark_metal[:, :, None]
    )

    # Add battle weathering: crevice grime/AO, subtle scorch variation, and chipped bare-metal edges
    grime = (0.90 + 0.18 * n_macro) * (0.95 + 0.10 * n_fine)
    seam_ao = 1.0 - seam_mask * 0.34
    rgb_up = rgb_up * grime[:, :, None] * seam_ao[:, :, None]

    # Subtle bare brushed titanium paint chips along sharp armor corners & crimson stripe borders
    chip_color = np.array([0.52, 0.54, 0.57], dtype=np.float32)[None, None, :]
    chip_amt = np.clip(edge_wear * (0.38 * is_red + 0.22 * is_hull), 0.0, 0.52)
    rgb_up = rgb_up * (1.0 - chip_amt[:, :, None]) + chip_color * chip_amt[:, :, None]

    alb_out = np.concatenate([np.clip(rgb_up, 0.0, 1.0), np.ones((th, tw, 1), dtype=np.float32)], axis=2)

    # Upgrade ORM (R=AO, G=Roughness, B=Metallic)
    ao_orig = orm_raw[:, :, 0]
    rgh_orig = orm_raw[:, :, 1]
    met_orig = orm_raw[:, :, 2]

    ao_out = np.clip(ao_orig * (1.0 - seam_mask * 0.28) * (0.93 + 0.09 * n_macro), 0.18, 1.0)

    # Calibrated physical metallic: low on ceramic-painted hull/crimson, high on gunmetal & chipped metal edges
    met_base = met_orig * 0.55 + is_dark_metal * 0.52 + chip_amt * 0.72
    met_out = np.clip(
        met_base * (1.0 - 0.70 * is_red) * (1.0 - 0.55 * is_hull) + chip_amt * 0.65 + is_dark_metal * 0.45,
        0.04, 0.92
    )

    # Calibrated physical roughness: satin-matte ceramic armor (0.44..0.68), crisper specular on barrels/metal (0.24..0.44)
    rgh_painted = np.clip(0.46 + (rgh_orig - 0.5) * 0.45 + (n_macro - 0.5) * 0.14 + (n_fine - 0.5) * 0.08 + seam_mask * 0.16, 0.34, 0.78)
    rgh_metal = np.clip(0.28 + (rgh_orig - 0.4) * 0.35 + (n_brush - 0.5) * 0.10, 0.18, 0.52)
    rgh_out = rgh_painted * (1.0 - met_out) + rgh_metal * met_out
    rgh_out = np.clip(rgh_out, 0.18, 0.84)

    orm_out = np.stack([ao_out, rgh_out, met_out, np.ones((th, tw), dtype=np.float32)], axis=2)

    # Upgrade Normal Map: blend fine micro-brushed metal & subtle panel grain onto original tangent-space normal
    # Compute finite difference gradients of micro height field
    h_micro = n_brush * 0.55 + n_fine * 0.45
    dh_dx = (np.roll(h_micro, -1, axis=1) - np.roll(h_micro, 1, axis=1)) * 0.14
    dh_dy = (np.roll(h_micro, -1, axis=0) - np.roll(h_micro, 1, axis=0)) * 0.14
    # Sharpen original panel bevels mildly
    nx_sh = nx + (nx - (n_blur[:, :, 0] * 2.0 - 1.0)) * 0.25 + dh_dx
    ny_sh = ny + (ny - (n_blur[:, :, 1] * 2.0 - 1.0)) * 0.25 + dh_dy
    nz_sh = nz
    inv_len = 1.0 / np.maximum(1e-5, np.sqrt(nx_sh * nx_sh + ny_sh * ny_sh + nz_sh * nz_sh))
    nrm_out = np.stack([
        nx_sh * inv_len * 0.5 + 0.5,
        ny_sh * inv_len * 0.5 + 0.5,
        nz_sh * inv_len * 0.5 + 0.5,
        np.ones((th, tw), dtype=np.float32),
    ], axis=2)

    os.makedirs(QA_DIR, exist_ok=True)
    img_alb_2k = np_to_blender_image("TX130_Albedo_2K", alb_out, "sRGB", os.path.join(QA_DIR, "tx130_albedo_2k.png"))
    img_orm_2k = np_to_blender_image("TX130_ORM_2K", orm_out, "Non-Color", os.path.join(QA_DIR, "tx130_orm_2k.png"))
    img_nrm_2k = np_to_blender_image("TX130_Normal_2K", nrm_out, "Non-Color", os.path.join(QA_DIR, "tx130_normal_2k.png"))
    return img_alb_2k, img_orm_2k, img_nrm_2k


# ---------------------------------------------------------------------------
# AAA Material Factory
# ---------------------------------------------------------------------------

def make_main_pbr_material(img_alb, img_orm, img_nrm):
    mat = bpy.data.materials.new("TX130_RepublicHull_AAA")
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Albedo
    t_alb = nt.nodes.new("ShaderNodeTexImage")
    t_alb.image = img_alb
    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    # ORM (R=AO -> glTF occlusion, G=Roughness, B=Metallic)
    t_orm = nt.nodes.new("ShaderNodeTexImage")
    t_orm.image = img_orm
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    # glTF Occlusion group so exporter packs R=AO cleanly alongside G=Roughness, B=Metallic
    gltf_ng = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
    gltf_ng.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    gltf_in = gltf_ng.nodes.new("NodeGroupInput")
    gltf_node = nt.nodes.new("ShaderNodeGroup")
    gltf_node.node_tree = gltf_ng
    nt.links.new(sep.outputs["Red"], gltf_node.inputs["Occlusion"])

    # Normal Map
    t_nrm = nt.nodes.new("ShaderNodeTexImage")
    t_nrm.image = img_nrm
    nrm_node = nt.nodes.new("ShaderNodeNormalMap")
    nrm_node.inputs["Strength"].default_value = 1.05
    nt.links.new(t_nrm.outputs["Color"], nrm_node.inputs["Color"])
    nt.links.new(nrm_node.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def make_accent_material(name, base_col, metallic=0.5, roughness=0.4, emit_col=None, emit_strength=0.0):
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_col, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emit_col is not None and emit_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emit_col, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emit_strength
    return mat


# ---------------------------------------------------------------------------
# Sculpted AAA Geometry Builders (beveled, >=24-seg rounds, clean normals)
# ---------------------------------------------------------------------------

def add_beveled_box(bm, center, size, bevel_w=0.012, segs=2, mat_idx=0, rot_euler=None):
    b_tmp = bmesh.new()
    bmesh.ops.create_cube(b_tmp, size=1.0)
    for v in b_tmp.verts:
        v.co.x *= size[0]
        v.co.y *= size[1]
        v.co.z *= size[2]
    if bevel_w > 0.0:
        bmesh.ops.bevel(
            b_tmp,
            geom=list(b_tmp.edges),
            offset=bevel_w,
            segments=segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
    xf = Matrix.Translation(Vector(center))
    if rot_euler is not None:
        xf = xf @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(b_tmp, matrix=xf, verts=b_tmp.verts)
    bmesh.ops.recalc_face_normals(b_tmp, faces=b_tmp.faces)
    _merge_bmesh(bm, b_tmp, mat_idx)
    b_tmp.free()


def add_beveled_cyl(bm, center, r_bot, r_top, depth, segs=28, axis="Z", bevel_w=0.008, mat_idx=0, hollow_r=0.0):
    b_tmp = bmesh.new()
    if hollow_r > 0.0 and hollow_r < min(r_bot, r_top):
        # Machined hollow ring / barrel collar
        v_bot_out = []
        v_top_out = []
        v_bot_in = []
        v_top_in = []
        hz = depth * 0.5
        for i in range(segs):
            a = (i / float(segs)) * math.tau
            ca, sa = math.cos(a), math.sin(a)
            v_bot_out.append(b_tmp.verts.new((ca * r_bot, sa * r_bot, -hz)))
            v_top_out.append(b_tmp.verts.new((ca * r_top, sa * r_top, hz)))
            v_bot_in.append(b_tmp.verts.new((ca * hollow_r, sa * hollow_r, -hz)))
            v_top_in.append(b_tmp.verts.new((ca * hollow_r, sa * hollow_r, hz)))
        for i in range(segs):
            ni = (i + 1) % segs
            b_tmp.faces.new((v_bot_out[i], v_bot_out[ni], v_top_out[ni], v_top_out[i]))
            b_tmp.faces.new((v_top_in[i], v_top_in[ni], v_bot_in[ni], v_bot_in[i]))
            b_tmp.faces.new((v_top_out[i], v_top_out[ni], v_top_in[ni], v_top_in[i]))
            b_tmp.faces.new((v_bot_in[i], v_bot_in[ni], v_bot_out[ni], v_bot_out[i]))
        bmesh.ops.recalc_face_normals(b_tmp, faces=b_tmp.faces)
    else:
        bmesh.ops.create_cone(
            b_tmp,
            cap_ends=True,
            cap_tris=False,
            segments=segs,
            radius1=r_bot,
            radius2=r_top,
            depth=depth,
        )
        if bevel_w > 0.0:
            cap_edges = [e for e in b_tmp.edges if abs(e.verts[0].co.z - e.verts[1].co.z) < 1e-4]
            if cap_edges:
                bmesh.ops.bevel(
                    b_tmp,
                    geom=cap_edges,
                    offset=bevel_w,
                    segments=2,
                    profile=0.5,
                    affect="EDGES",
                    clamp_overlap=True,
                )
    rot_m = Matrix.Identity(4)
    if axis == "Y":
        rot_m = Matrix.Rotation(math.radians(90.0), 4, "X")
    elif axis == "X":
        rot_m = Matrix.Rotation(math.radians(90.0), 4, "Y")
    xf = Matrix.Translation(Vector(center)) @ rot_m
    bmesh.ops.transform(b_tmp, matrix=xf, verts=b_tmp.verts)
    bmesh.ops.recalc_face_normals(b_tmp, faces=b_tmp.faces)
    for f in b_tmp.faces:
        f.smooth = True
    _merge_bmesh(bm, b_tmp, mat_idx)
    b_tmp.free()


def _merge_bmesh(dst_bm, src_bm, mat_idx):
    uv_dst = dst_bm.loops.layers.uv.verify()
    vmap = {}
    for v in src_bm.verts:
        vmap[v.index] = dst_bm.verts.new(v.co)
    for f in src_bm.faces:
        try:
            nf = dst_bm.faces.new([vmap[v.index] for v in f.verts])
            nf.material_index = mat_idx
            nf.smooth = f.smooth
            for loop in nf.loops:
                loop[uv_dst].uv = (0.5, 0.5)
        except ValueError:
            pass


def create_mesh_object(name, bm, materials, parent=None, location=(0.0, 0.0, 0.0)):
    # NEVER call recalc_face_normals on imported open-seam Sketchfab faces!
    # Triangulate cleanly before exporting so glTF computes 100% MikkTSpace tangents with zero warnings.
    bmesh.ops.triangulate(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name + "_Mesh")
    for m in materials:
        me.materials.append(m)
    bm.to_mesh(me)
    bm.free()

    # Clean shading: smooth curved barrels/drums while EdgeSplit keeps faceted armor seams razor-sharp
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.update()

    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = Vector(location)
    if parent is not None:
        obj.parent = parent

    mod = obj.modifiers.new("SharpArmorNormals", "EDGE_SPLIT")
    mod.split_angle = math.radians(36.0)
    mod.use_edge_angle = True
    mod.use_edge_sharp = True

    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    bpy.ops.object.modifier_apply(modifier=mod.name)
    obj.select_set(False)
    return obj


# ---------------------------------------------------------------------------
# Main Upgrade Pipeline
# ---------------------------------------------------------------------------

def build_tx130_aaa():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=SRC_GLB)

    src_obj = [o for o in bpy.data.objects if o.type == "MESH"][0]
    mw = src_obj.matrix_world.copy()

    # Extract & upgrade the 3 original PBR maps to 2K Republic AAA quality BEFORE deleting raw scene objects
    img_alb_src = bpy.data.images["Image_0"]
    img_orm_src = bpy.data.images["Image_1"]
    img_nrm_src = bpy.data.images["Image_2"]
    img_alb_2k, img_orm_2k, img_nrm_2k = upgrade_pbr_textures(img_alb_src, img_orm_src, img_nrm_src)

    # Create AAA material palette
    mat_hull = make_main_pbr_material(img_alb_2k, img_orm_2k, img_nrm_2k)
    mat_gunmetal = make_accent_material("TX130_Gunmetal_AAA", (0.14, 0.15, 0.17), metallic=0.86, roughness=0.30)
    mat_armor_lt = make_accent_material("TX130_HullTrim_AAA", (0.64, 0.63, 0.60), metallic=0.16, roughness=0.48)
    mat_crimson = make_accent_material("TX130_CrimsonTrim_AAA", (0.48, 0.08, 0.07), metallic=0.16, roughness=0.46)
    mat_visor = make_accent_material(
        "TX130_CockpitVisor_AAA",
        (0.012, 0.055, 0.105),
        metallic=0.38,
        roughness=0.06,
        emit_col=(0.10, 0.68, 1.0),
        emit_strength=1.65,
    )
    mat_repulsor = make_accent_material(
        "TX130_RepulsorCyan_AAA",
        (0.32, 0.88, 1.0),
        metallic=0.10,
        roughness=0.18,
        emit_col=(0.14, 0.84, 1.0),
        emit_strength=4.6,
    )
    mat_engine = make_accent_material(
        "TX130_EngineHeat_AAA",
        (0.95, 0.40, 0.10),
        metallic=0.20,
        roughness=0.25,
        emit_col=(1.0, 0.44, 0.09),
        emit_strength=4.2,
    )
    mat_muzzle_glow = make_accent_material(
        "TX130_MuzzleCore_AAA",
        (0.18, 0.65, 0.85),
        metallic=0.25,
        roughness=0.22,
        emit_col=(0.16, 0.78, 1.0),
        emit_strength=2.2,
    )
    all_mats = [mat_hull, mat_gunmetal, mat_armor_lt, mat_crimson, mat_visor, mat_repulsor, mat_engine, mat_muzzle_glow]
    MAT_HULL = 0
    MAT_GUNMETAL = 1
    MAT_ARMOR_LT = 2
    MAT_CRIMSON = 3
    MAT_VISOR = 4
    MAT_REPULSOR = 5
    MAT_ENGINE = 6
    MAT_MUZZLE_GLOW = 7

    # Read raw source mesh in world space WITHOUT disturbing UV seams
    bm_src = bmesh.new()
    bm_src.from_mesh(src_obj.data)
    bm_src.transform(mw)
    bm_src.normal_update()
    bm_src.verts.ensure_lookup_table()
    bm_src.faces.ensure_lookup_table()

    # Compute exact raw bounding box for uniform canonical normalization
    # Reserve +0.036m bottom clearance for sculpted ventral repulsorlift emitter bays so final min_Z == 0.000!
    xs_all = [v.co.x for v in bm_src.verts]
    ys_all = [v.co.y for v in bm_src.verts]
    zs_all = [v.co.z for v in bm_src.verts]
    cx_raw = 0.5 * (min(xs_all) + max(xs_all))
    cy_raw = 0.5 * (min(ys_all) + max(ys_all))
    min_z_raw = min(zs_all)
    len_y_raw = max(ys_all) - min(ys_all)
    s_norm = TARGET_LENGTH_M / len_y_raw
    VENTRAL_PAD_DROP = 0.036

    def norm_pt(p):
        return Vector((
            (p[0] - cx_raw) * s_norm,
            (p[1] - cy_raw) * s_norm,
            (p[2] - min_z_raw) * s_norm + VENTRAL_PAD_DROP,
        ))

    # Build spatial weld lookup purely to group logically connected sub-parts (preserving original UVs!)
    pos_to_faces = {}
    for f in bm_src.faces:
        for v in f.verts:
            key = (int(round(v.co.x * 1.5)), int(round(v.co.y * 1.5)), int(round(v.co.z * 1.5)))
            pos_to_faces.setdefault(key, []).append(f.index)

    face_island = [-1] * len(bm_src.faces)
    islands = []
    for f in bm_src.faces:
        if face_island[f.index] >= 0:
            continue
        iid = len(islands)
        stack = [f.index]
        face_island[f.index] = iid
        f_list = []
        while stack:
            fi = stack.pop()
            f_list.append(fi)
            cf = bm_src.faces[fi]
            for v in cf.verts:
                key = (int(round(v.co.x * 1.5)), int(round(v.co.y * 1.5)), int(round(v.co.z * 1.5)))
                for nfi in pos_to_faces[key]:
                    if face_island[nfi] < 0:
                        face_island[nfi] = iid
                        stack.append(nfi)
        pts = [v.co for fi in f_list for v in bm_src.faces[fi].verts]
        ixs = [p.x for p in pts]
        iys = [p.y for p in pts]
        izs = [p.z for p in pts]
        islands.append({
            "id": iid,
            "faces": f_list,
            "cx": 0.5 * (min(ixs) + max(ixs)),
            "cy": 0.5 * (min(iys) + max(iys)),
            "cz": 0.5 * (min(izs) + max(izs)),
            "min": (min(ixs), min(iys), min(izs)),
            "max": (max(ixs), max(iys), max(izs)),
        })

    # Classify each island cleanly into: hull, cannon_l (+X), cannon_r (-X), dorsal_turret, dorsal_gun
    part_assign = {}
    for isl in islands:
        cx, cy, cz = isl["cx"], isl["cy"], isl["cz"]
        min_x, min_y, min_z = isl["min"]
        max_x, max_y, max_z = isl["max"]
        n_f = len(isl["faces"])
        if cx > 155.0 and cz > -65.0:
            part_assign[isl["id"]] = "cannon_l"
        elif cx < -155.0 and cz > -65.0:
            part_assign[isl["id"]] = "cannon_r"
        elif abs(cx) < 35.0 and cz > 105.0 and max_y < 248.0 and (max_x - min_x) < 55.0:
            # Twin dorsal barrels + breech housing + rear gun grip -> elevates cleanly inside DorsalGunPitch!
            part_assign[isl["id"]] = "dorsal_gun"
        elif (
            (abs(cx) < 85.0 and cz > 72.0 and min_y > 155.0)
            or (abs(cx) < 5.0 and 250.0 < cy < 310.0 and 35.0 < cz < 75.0 and n_f > 500)
        ):
            # Circular cupola ring + crimson horned gun shield + cradle + hinged commander hatch -> rotates in DorsalTurret!
            part_assign[isl["id"]] = "dorsal_turret"
        else:
            part_assign[isl["id"]] = "hull"

    # Compute exact mechanical pivot centers in normalized meters (Blender Z-up, -Y forward)
    piv_cannon_l = norm_pt((217.0, 277.3, -4.2))
    piv_cannon_r = norm_pt((-217.0, 277.3, -4.2))
    piv_dorsal_turret = norm_pt((0.0, 279.0, 92.0))
    piv_dorsal_gun = norm_pt((0.0, 198.0, 114.0))

    # Extract separated BMesh containers preserving 100% of original UVs!
    bms = {
        "hull": bmesh.new(),
        "cannon_l": bmesh.new(),
        "cannon_r": bmesh.new(),
        "dorsal_turret": bmesh.new(),
        "dorsal_gun": bmesh.new(),
    }
    pivots = {
        "hull": Vector((0.0, 0.0, 0.0)),
        "cannon_l": piv_cannon_l,
        "cannon_r": piv_cannon_r,
        "dorsal_turret": piv_dorsal_turret,
        "dorsal_gun": piv_dorsal_gun,
    }
    uv_src = bm_src.loops.layers.uv.active
    uv_dsts = {k: bm.loops.layers.uv.verify() for k, bm in bms.items()}
    vmaps = {k: {} for k in bms}

    visor_reassigned = 0
    for f in bm_src.faces:
        pname = part_assign[face_island[f.index]]
        dst_bm = bms[pname]
        dst_uv = uv_dsts[pname]
        piv = pivots[pname]
        vmap = vmaps[pname]

        new_verts = []
        for v in f.verts:
            if v.index not in vmap:
                wp = norm_pt(v.co) - piv
                vmap[v.index] = dst_bm.verts.new(wp)
            new_verts.append(vmap[v.index])
        try:
            nf = dst_bm.faces.new(new_verts)
        except ValueError:
            continue

        # Assign glowing armored cockpit visor glass directly to the exact vertical forward-facing visor slot faces!
        # After bm_src.normal_update(), visor glass faces have world normal (+-0.39, -0.92, 0.0) at Z=15..32, Y=90..122!
        c_raw = f.calc_center_median()
        is_visor_face = (
            pname == "hull"
            and 22.0 < abs(c_raw.x) < 96.0
            and 88.0 < c_raw.y < 124.0
            and 14.0 < c_raw.z < 33.0
            and f.normal.y < -0.70
            and abs(f.normal.z) < 0.35
        )
        if is_visor_face:
            nf.material_index = MAT_VISOR
            visor_reassigned += 1
        else:
            nf.material_index = MAT_HULL
        nf.smooth = True
        for loop_s, loop_d in zip(f.loops, nf.loops):
            loop_d[dst_uv].uv = loop_s[uv_src].uv.copy()

    bm_src.free()
    print(f"Visor faces upgraded to emissive armored glass: {visor_reassigned}")

    # -----------------------------------------------------------------------
    # Sculpted Film-Reference AAA Geometry Upgrades
    # -----------------------------------------------------------------------

    # A. HULL AAA DETAILS (Ventral Repulsorlift Emitter Bays, Cockpit Visor Mullions, Rear Reactor Glow & Thrusters,
    #    Hull Comms Antenna, Forward Sensor/Rangefinder Pods, Side Trunnion Hydraulic Actuators)
    bm_h = bms["hull"]

    # A1. Glowing Warm-Amber Reactor Radiator Vents seated cleanly inside the 13.5-deg tilted rear hexagonal grille!
    rear_tilt = (-math.radians(13.5), 0.0, 0.0)
    # 4 recessed glowing radiator louver bands flanking the central cross-strut inside the hexagonal recess
    for sx in (-1.0, 1.0):
        for raw_z, w_slot in [(-66.0, 0.30), (-50.0, 0.34), (-22.0, 0.34), (-6.0, 0.30)]:
            # Linear surface depth from raycast: y_surf ~= 404.8 + (raw_z + 40.0) * 0.24
            raw_y = 405.5 + (raw_z + 40.0) * 0.24
            sl_c = norm_pt((sx * 38.0, raw_y, raw_z))
            add_beveled_box(
                bm_h,
                sl_c,
                (w_slot, 0.032, 0.068),
                bevel_w=0.004,
                segs=1,
                mat_idx=MAT_ENGINE,
                rot_euler=rear_tilt,
            )
    # Central circular reactor exhaust hub glowing plasma ring recessed inside the center grille hub
    hub_c = norm_pt((0.0, 412.5, -40.0))
    add_beveled_cyl(bm_h, hub_c, 0.145, 0.135, 0.045, segs=28, axis="Y", bevel_w=0.005, mat_idx=MAT_GUNMETAL, hollow_r=0.088)
    add_beveled_cyl(bm_h, hub_c + Vector((0.0, 0.012, 0.0)), 0.086, 0.086, 0.035, segs=24, axis="Y", bevel_w=0.003, mat_idx=MAT_ENGINE)

    # A2. Twin Rear Sponson Impulse Thruster Nozzles with Cyan-Blue Repulsor-Drive Vents (visible at rear sponson tips)
    for sx in (-1.0, 1.0):
        thr_c = norm_pt((sx * 225.0, 488.0, -126.0))
        add_beveled_box(bm_h, thr_c, (0.72, 0.20, 0.24), bevel_w=0.016, segs=2, mat_idx=MAT_GUNMETAL)
        for sub_x in (-0.18, 0.18):
            add_beveled_box(
                bm_h,
                thr_c + Vector((sub_x, 0.085, 0.0)),
                (0.26, 0.09, 0.14),
                bevel_w=0.008,
                segs=2,
                mat_idx=MAT_GUNMETAL,
            )
            add_beveled_box(
                bm_h,
                thr_c + Vector((sub_x, 0.118, 0.0)),
                (0.19, 0.035, 0.085),
                bevel_w=0.005,
                segs=1,
                mat_idx=MAT_REPULSOR,
            )

    # A3. 4 Main Sculpted Ventral Repulsorlift Thruster Bays + 2 Forward Hover Strips Seated Flush Below Sponson Floor!
    # Hull flat sponson floor sits at Z = VENTRAL_PAD_DROP (0.036m), so emitter shrouds span Z = 0.000..0.068m cleanly!
    for sx in (-1.0, 1.0):
        for raw_y, pad_len, pad_w in [(-185.0, 1.44, 0.84), (145.0, 1.66, 0.90)]:
            rp_c = norm_pt((sx * 246.0, raw_y, -171.1))
            rp_c.z = 0.036
            # Beveled gunmetal emitter frame sitting flush on underside plate (bottom at Z=0.004)
            add_beveled_box(bm_h, rp_c, (pad_w, pad_len, 0.064), bevel_w=0.012, segs=2, mat_idx=MAT_GUNMETAL)
            # Glowing recessed cyan repulsorlift plasma core cleanly exposed on bottom face (Z=0.008..0.032)
            add_beveled_box(
                bm_h,
                Vector((rp_c.x, rp_c.y, 0.018)),
                (pad_w * 0.74, pad_len * 0.80, 0.028),
                bevel_w=0.004,
                segs=1,
                mat_idx=MAT_REPULSOR,
            )
            # 5 Transverse beveled gunmetal radiator vanes straddling the glowing cyan plasma strip (bottom Z=0.000)
            for bi in range(-2, 3):
                by = rp_c.y + bi * (pad_len * 0.16)
                add_beveled_box(
                    bm_h,
                    Vector((rp_c.x, by, 0.011)),
                    (pad_w * 0.82, 0.040, 0.022),
                    bevel_w=0.003,
                    segs=1,
                    mat_idx=MAT_GUNMETAL,
                )
        # Forward outer skid trim repulsor strip under tapered prow (raw Z=-168 -> norm Z=0.062)
        skid_c = norm_pt((sx * 244.0, -355.0, -168.0))
        add_beveled_box(bm_h, skid_c + Vector((0.0, 0.0, -0.005)), (0.44, 0.66, 0.056), bevel_w=0.009, segs=2, mat_idx=MAT_GUNMETAL)
        add_beveled_box(bm_h, skid_c + Vector((0.0, 0.0, -0.024)), (0.30, 0.48, 0.024), bevel_w=0.003, segs=1, mat_idx=MAT_REPULSOR)

    # Center belly auxiliary circular repulsor stabilizer vent (center belly floor raw Z=-156.6 -> norm Z=0.155)
    belly_c = norm_pt((0.0, 75.0, -156.6))
    add_beveled_cyl(bm_h, belly_c + Vector((0.0, 0.0, -0.012)), 0.50, 0.56, 0.082, segs=32, axis="Z", bevel_w=0.010, mat_idx=MAT_GUNMETAL, hollow_r=0.37)
    add_beveled_cyl(bm_h, belly_c + Vector((0.0, 0.0, -0.026)), 0.365, 0.365, 0.036, segs=28, axis="Z", bevel_w=0.004, mat_idx=MAT_REPULSOR)
    add_beveled_box(bm_h, belly_c + Vector((0.0, 0.0, -0.044)), (0.76, 0.048, 0.024), bevel_w=0.003, segs=1, mat_idx=MAT_GUNMETAL)
    add_beveled_box(bm_h, belly_c + Vector((0.0, 0.0, -0.044)), (0.048, 0.76, 0.024), bevel_w=0.003, segs=1, mat_idx=MAT_GUNMETAL)

    # A4. Armored Cockpit Visor Recessed Vertical Mullions & Forward Brow Rangefinder Micro-Optics
    for sx in (-1.0, 1.0):
        # Structural visor mullion seated cleanly flush across the sloped recessed viewport glass (Y~105, Z~22)
        mul_c = norm_pt((sx * 58.0, 104.5, 22.0))
        add_beveled_box(
            bm_h,
            mul_c,
            (0.024, 0.034, 0.145),
            bevel_w=0.003,
            segs=1,
            mat_idx=MAT_GUNMETAL,
            rot_euler=(0.0, 0.0, sx * math.radians(22.5)),
        )
        # Armored forward glacis optical sensor housing flanking nose ridge
        sens_c = norm_pt((sx * 58.0, -78.0, -18.0))
        add_beveled_box(bm_h, sens_c, (0.13, 0.24, 0.095), bevel_w=0.010, segs=2, mat_idx=MAT_GUNMETAL)
        add_beveled_cyl(bm_h, sens_c + Vector((0.0, -0.115, 0.0)), 0.032, 0.032, 0.03, segs=24, axis="Y", bevel_w=0.004, mat_idx=MAT_VISOR)

        # Side trunnion drum reinforced armored flange bolts (8 radial bolts per drum!)
        drum_c = norm_pt((sx * 145.0, 277.3, -4.2))
        for bi in range(8):
            ang = bi * (math.tau / 8.0)
            bc = drum_c + Vector((sx * 0.19, math.cos(ang) * 0.34, math.sin(ang) * 0.34))
            add_beveled_cyl(bm_h, bc, 0.034, 0.030, 0.05, segs=12, axis="X", bevel_w=0.004, mat_idx=MAT_GUNMETAL)

    # A5. Republic Tactical Comms Whip Antenna on Rear-Left Upper Deck
    ant_base = norm_pt((88.0, 355.0, 62.0))
    add_beveled_cyl(bm_h, ant_base, 0.068, 0.052, 0.14, segs=24, axis="Z", bevel_w=0.008, mat_idx=MAT_GUNMETAL)
    add_beveled_cyl(bm_h, ant_base + Vector((0.0, 0.0, 0.62)), 0.018, 0.006, 1.16, segs=16, axis="Z", bevel_w=0.002, mat_idx=MAT_GUNMETAL)
    # Crimson tactical whip tip band
    add_beveled_cyl(bm_h, ant_base + Vector((0.0, 0.0, 1.15)), 0.012, 0.012, 0.075, segs=16, axis="Z", bevel_w=0.002, mat_idx=MAT_CRIMSON)

    # B. TWIN SIDE HEAVY LASER CANNON PODS (CannonPod_L & CannonPod_R)
    # Exact muzzle tip in raw coords: X = +-217.1, Y = -247.0, Z = 4.8
    for pname, sx in [("cannon_l", 1.0), ("cannon_r", -1.0)]:
        bm_c = bms[pname]
        piv = pivots[pname]
        tip_loc = norm_pt((sx * 217.1, -247.0, 4.8)) - piv
        mid_loc = norm_pt((sx * 217.1, -95.0, 4.8)) - piv
        root_loc = norm_pt((sx * 217.1, 45.0, 4.8)) - piv

        # 32-segment beveled machined muzzle-brake collar & recoil dampener rings
        add_beveled_cyl(bm_c, tip_loc + Vector((0.0, 0.12, 0.0)), 0.118, 0.108, 0.18, segs=32, axis="Y", bevel_w=0.008, mat_idx=MAT_GUNMETAL, hollow_r=0.072)
        add_beveled_cyl(bm_c, tip_loc + Vector((0.0, 0.34, 0.0)), 0.112, 0.112, 0.08, segs=28, axis="Y", bevel_w=0.006, mat_idx=MAT_ARMOR_LT, hollow_r=0.078)
        # Inner glowing cyan-blue plasma accelerator ring recessed cleanly inside barrel muzzle
        add_beveled_cyl(bm_c, tip_loc + Vector((0.0, 0.075, 0.0)), 0.064, 0.064, 0.05, segs=24, axis="Y", bevel_w=0.003, mat_idx=MAT_MUZZLE_GLOW, hollow_r=0.042)
        # Mid-barrel heavy heat-sink clamping ring + crimson Republic barrel identification band
        add_beveled_cyl(bm_c, mid_loc, 0.118, 0.118, 0.13, segs=28, axis="Y", bevel_w=0.007, mat_idx=MAT_GUNMETAL, hollow_r=0.082)
        add_beveled_cyl(bm_c, mid_loc + Vector((0.0, 0.14, 0.0)), 0.108, 0.108, 0.09, segs=28, axis="Y", bevel_w=0.005, mat_idx=MAT_CRIMSON, hollow_r=0.082)
        # Breech hydraulic recoil sleeve ring
        add_beveled_cyl(bm_c, root_loc, 0.145, 0.132, 0.16, segs=28, axis="Y", bevel_w=0.008, mat_idx=MAT_GUNMETAL, hollow_r=0.090)

        # Trunnion armored elevation actuator cap on outer pod flank
        cap_loc = norm_pt((sx * 244.0, 277.3, -4.2)) - piv
        add_beveled_cyl(bm_c, cap_loc, 0.18, 0.15, 0.09, segs=24, axis="X", bevel_w=0.010, mat_idx=MAT_GUNMETAL)

    # C. DORSAL GUNNER TURRET (DorsalTurret + DorsalGunPitch)
    bm_dt = bms["dorsal_turret"]
    # 32-segment reinforced cupola turret bearing flange + 16 hex armor bolts at cupola base
    ring_base_loc = norm_pt((0.0, 279.0, 62.0)) - piv_dorsal_turret
    add_beveled_cyl(bm_dt, ring_base_loc, 0.68, 0.65, 0.075, segs=32, axis="Z", bevel_w=0.008, mat_idx=MAT_GUNMETAL, hollow_r=0.56)
    for bi in range(16):
        ang = bi * (math.tau / 16.0)
        bx = math.cos(ang) * 0.62
        by = math.sin(ang) * 0.62
        add_beveled_cyl(bm_dt, ring_base_loc + Vector((bx, by, 0.042)), 0.022, 0.018, 0.032, segs=12, axis="Z", bevel_w=0.003, mat_idx=MAT_ARMOR_LT)

    # Dorsal twin rapid-beam gun barrels + holo-sight targeting lens inside DorsalGunPitch
    bm_dg = bms["dorsal_gun"]
    for sx in (-1.0, 1.0):
        dtip = norm_pt((sx * 7.0, 75.7, 113.8)) - piv_dorsal_gun
        add_beveled_cyl(bm_dg, dtip + Vector((0.0, 0.05, 0.0)), 0.058, 0.054, 0.09, segs=24, axis="Y", bevel_w=0.005, mat_idx=MAT_GUNMETAL, hollow_r=0.032)
        add_beveled_cyl(bm_dg, dtip + Vector((0.0, 0.04, 0.0)), 0.028, 0.028, 0.03, segs=20, axis="Y", bevel_w=0.002, mat_idx=MAT_MUZZLE_GLOW, hollow_r=0.015)
    # Armored targeting holo-optic box atop dorsal breech
    opt_loc = norm_pt((0.0, 195.0, 141.0)) - piv_dorsal_gun
    add_beveled_box(bm_dg, opt_loc, (0.14, 0.22, 0.085), bevel_w=0.008, segs=2, mat_idx=MAT_GUNMETAL)
    add_beveled_box(bm_dg, opt_loc + Vector((0.0, -0.105, 0.0)), (0.095, 0.025, 0.048), bevel_w=0.003, segs=1, mat_idx=MAT_MUZZLE_GLOW)

    # -----------------------------------------------------------------------
    # Clean Scene Rebuild with Explicit Articulated Hierarchy
    # -----------------------------------------------------------------------
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)

    root_empty = bpy.data.objects.new("Tx130SaberTankRoot", None)
    bpy.context.scene.collection.objects.link(root_empty)

    hull_obj = create_mesh_object("Tx130Hull", bms["hull"], all_mats, parent=root_empty, location=(0.0, 0.0, 0.0))
    pod_l_obj = create_mesh_object("CannonPod_L", bms["cannon_l"], all_mats, parent=root_empty, location=piv_cannon_l)
    pod_r_obj = create_mesh_object("CannonPod_R", bms["cannon_r"], all_mats, parent=root_empty, location=piv_cannon_r)
    turret_obj = create_mesh_object("DorsalTurret", bms["dorsal_turret"], all_mats, parent=root_empty, location=piv_dorsal_turret)
    gun_obj = create_mesh_object(
        "DorsalGunPitch",
        bms["dorsal_gun"],
        all_mats,
        parent=turret_obj,
        location=(piv_dorsal_gun - piv_dorsal_turret),
    )

    # Exact muzzle socket empties so tx130_tank.gd spawns bolts & muzzle flashes from exact barrel tips!
    muz_l = bpy.data.objects.new("Muzzle_L", None)
    bpy.context.scene.collection.objects.link(muz_l)
    muz_l.parent = pod_l_obj
    muz_l.location = norm_pt((217.1, -252.0, 4.8)) - piv_cannon_l

    muz_r = bpy.data.objects.new("Muzzle_R", None)
    bpy.context.scene.collection.objects.link(muz_r)
    muz_r.parent = pod_r_obj
    muz_r.location = norm_pt((-217.1, -252.0, 4.8)) - piv_cannon_r

    muz_d = bpy.data.objects.new("Muzzle_Dorsal", None)
    bpy.context.scene.collection.objects.link(muz_d)
    muz_d.parent = gun_obj
    muz_d.location = norm_pt((0.0, 70.0, 113.8)) - piv_dorsal_gun

    # Remove orphaned raw data blocks (materials/images/meshes) before export
    valid_mat_names = {m.name for m in all_mats}
    for m in list(bpy.data.materials):
        if m.name not in valid_mat_names:
            bpy.data.materials.remove(m)
    for im in list(bpy.data.images):
        if im.name not in ("TX130_Albedo_2K", "TX130_ORM_2K", "TX130_Normal_2K"):
            bpy.data.images.remove(im)

    # Compute final metrics
    bpy.context.view_layer.update()
    total_tris = 0
    total_verts = 0
    gmin = [1e9, 1e9, 1e9]
    gmax = [-1e9, -1e9, -1e9]
    for o in [hull_obj, pod_l_obj, pod_r_obj, turret_obj, gun_obj]:
        o.data.calc_loop_triangles()
        tris = len(o.data.loop_triangles)
        verts = len(o.data.vertices)
        total_tris += tris
        total_verts += verts
        mw_o = o.matrix_world
        for v in o.data.vertices:
            w = mw_o @ v.co
            for i in range(3):
                if w[i] < gmin[i]:
                    gmin[i] = w[i]
                if w[i] > gmax[i]:
                    gmax[i] = w[i]
        print(f"  PART {o.name:16s}: verts={verts:5d} tris={tris:5d} loc={tuple(round(x,3) for x in o.location)}")
    print(f"FINAL AAA TX-130: total_verts={total_verts} total_tris={total_tris}")
    print(f"FINAL BLENDER BBOX: min={tuple(round(x,3) for x in gmin)} max={tuple(round(x,3) for x in gmax)} size={tuple(round(gmax[i]-gmin[i],3) for i in range(3))}")
    print(f"FINAL GODOT BBOX (yup): X={gmin[0]:.3f}..{gmax[0]:.3f} Y={gmin[2]:.3f}..{gmax[2]:.3f} Z={-gmax[1]:.3f}..{-gmin[1]:.3f}")

    # Export Packed GLB (Godot Y-up -> Blender -Y nose becomes Godot +Z forward, Blender Z=0 becomes Godot Y=0!)
    # Use JPEG quality 90 for 2K PBR maps (matches all other *_aaa.glb assets in assets/env/, ~2.5-3.5 MB crisp!)
    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        export_format="GLB",
        export_yup=True,
        export_apply=False,
        export_normals=True,
        export_tangents=True,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_jpeg_quality=90,
        export_texcoords=True,
        export_lights=False,
        export_cameras=False,
    )
    print(f"EXPORTED GLB: {OUT_GLB} ({os.path.getsize(OUT_GLB) / (1024.0 * 1024.0):.2f} MB)")

    # -----------------------------------------------------------------------
    # High-Craft Close-Up Blender QA Renders (Front 3/4, Rear 3/4, Underside)
    # -----------------------------------------------------------------------
    render_qa_views(QA_DIR)


def render_qa_views(qa_dir):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1440
    scene.render.resolution_y = 900
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.15

    # Warm desert-sky studio environment so metallic highlights & Republic white/crimson shine realistically
    world = bpy.data.worlds.new("TX130QAWorld")
    scene.world = world
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.16, 0.17, 0.21, 1.0)
        bg.inputs[1].default_value = 0.85

    # Studio shadow catcher / matte desert pad hovering 0.55m below tank hull
    bpy.ops.mesh.primitive_plane_add(size=28.0, location=(0.0, 0.0, -0.55))
    pad = bpy.context.active_object
    pad.name = "QAGroundPad"
    pad_mat = make_accent_material("QAGroundMat", (0.28, 0.22, 0.18), metallic=0.02, roughness=0.88)
    pad.data.materials.append(pad_mat)

    # Subtle cyan under-tank repulsor bounce light for hover drama
    rep_l = bpy.data.lights.new("RepulsorBounce", type="AREA")
    rep_l.energy = 180.0
    rep_l.size = 4.2
    rep_l.color = (0.18, 0.84, 1.0)
    rep_o = bpy.data.objects.new("RepulsorBounce", rep_l)
    rep_o.location = (0.0, -0.1, 0.12)
    rep_o.rotation_euler = (0.0, 0.0, 0.0)
    scene.collection.objects.link(rep_o)

    # Key sunlight (warm golden Geonosis rim) + Cool sky fill + Rear rim
    key_l = bpy.data.lights.new("KeySun", type="SUN")
    key_l.energy = 4.2
    key_l.color = (1.0, 0.94, 0.86)
    key_o = bpy.data.objects.new("KeySun", key_l)
    key_o.rotation_euler = (math.radians(46.0), math.radians(14.0), math.radians(-135.0))
    scene.collection.objects.link(key_o)

    fill_l = bpy.data.lights.new("FillArea", type="AREA")
    fill_l.energy = 650.0
    fill_l.size = 10.0
    fill_l.color = (0.72, 0.84, 1.0)
    fill_o = bpy.data.objects.new("FillArea", fill_l)
    fill_o.location = (7.0, -5.0, 5.5)
    fill_o.rotation_euler = (Vector((0.0, 0.0, 1.2)) - fill_o.location).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(fill_o)

    rim_l = bpy.data.lights.new("RimArea", type="AREA")
    rim_l.energy = 520.0
    rim_l.size = 8.0
    rim_l.color = (1.0, 0.82, 0.68)
    rim_o = bpy.data.objects.new("RimArea", rim_l)
    rim_o.location = (-6.5, 8.5, 4.8)
    rim_o.rotation_euler = (Vector((0.0, 0.5, 1.2)) - rim_o.location).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(rim_o)

    cam_d = bpy.data.cameras.new("QACam")
    cam_d.lens = 48.0
    cam_o = bpy.data.objects.new("QACam", cam_d)
    scene.collection.objects.link(cam_o)
    scene.camera = cam_o

    def snap(fname, loc, tgt):
        cam_o.location = Vector(loc)
        d = Vector(tgt) - cam_o.location
        cam_o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = os.path.join(qa_dir, fname)
        bpy.ops.render.render(write_still=True)

    # 1. Hero Front-3/4 Close-Up (facing -Y nose, seeing Republic markings, visor glow, twin cannons, dorsal turret)
    snap("tx130_blender_34.png", (-6.2, -7.8, 3.35), (0.0, -0.15, 1.15))
    # 2. Hero Rear-3/4 Close-Up (seeing glowing rear reactor radiator grille, twin impulse vents, cupola hatch)
    snap("tx130_blender_rear.png", (6.0, 7.6, 3.25), (0.0, 0.65, 1.20))
    # 3. Underside / Low-Hover Inspection (verifying sculpted cyan ventral repulsorlift emitter bays)
    pad.hide_render = True
    snap("tx130_blender_under.png", (-5.2, -5.8, -2.85), (0.0, -0.1, 0.35))
    print("BLENDER AAA QA RENDERS SAVED")


if __name__ == "__main__":
    build_tx130_aaa()
