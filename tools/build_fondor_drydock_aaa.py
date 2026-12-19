# Build AAA Film-Reference Fondor Imperial Shipyard Drydock in Blender 5.3.1
# Reference: Star Wars Battlefront II (2017) Fondor Orbital Shipyard Drydock
# Exact Scale (Godot 1:1 meters, export_yup=True):
#   Length = 960m along Godot Z (Blender Y: -480..+480)
#   Width  = ~552m along Godot X (Blender X: -276..+276)
#   Height = 360m along Godot Y (Blender Z: -180..+180)
#   STRICT CLEAR INNER BAY: |X| < 210m, |Y_godot| < 140m (fits 780m ISD cleanly!)
# Exports: C:\Users\roese\Documents\godot-squadrons\assets\env\fondor_drydock.glb (<= 4.5 MB)
# Renders:
#   <scratch>\audit_builder_b\fondor_drydock_hero.png
#   <scratch>\audit_builder_b\fondor_clamp_closeup.png
# Strictly 7-bit ASCII.

import os
import math
import time
import numpy as np
from PIL import Image
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler

ROOT_DIR = r"C:\Users\roese\Documents\godot-squadrons"
OUT_GLB = os.path.join(ROOT_DIR, "assets", "env", "fondor_drydock.glb")
SCRATCH_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch"
)
AUDIT_DIR = os.path.join(SCRATCH_DIR, "audit_builder_b")
TEX_DIR = os.path.join(AUDIT_DIR, "tex_tmp")
os.makedirs(TEX_DIR, exist_ok=True)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def save_jpg(path, arr_u8, quality=84):
    Image.fromarray(arr_u8, mode="RGB").save(path, format="JPEG", quality=quality, subsampling=0, optimize=True)


# ---------------------------------------------------------------------------
# Fast Vectorized 1024x1024 Imperial Shipyard PBR Texture Generator
# ---------------------------------------------------------------------------
def _make_perm(seed=1977):
    rng = np.random.default_rng(seed)
    p = np.arange(256, dtype=np.int32)
    rng.shuffle(p)
    return np.concatenate([p, p])


PERM = _make_perm(1977)


def _h2(ix, iy, s=0):
    return PERM[(PERM[(PERM[ix & 255] + (iy & 255)) & 255] + (s & 255)) & 255].astype(np.float32) * (1.0 / 255.0)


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
        tot += amp * noise2(x * freq + i * 13.7, y * freq - i * 9.3, s + i * 7)
        norm += amp
        freq *= 2.05
        amp *= 0.5
    return tot / norm


def generate_fondor_textures():
    t0 = time.time()
    W, H = 1024, 1024
    u = (np.arange(W, dtype=np.float32) + 0.5) / W
    v = (np.arange(H, dtype=np.float32) + 0.5) / H
    uu, vv = np.meshgrid(u, v)

    # Cohesive Imperial Battleship-Grey / Gunmetal Armor Plating (subtle sleek variation, NOT noisy checkerboard!)
    gx1, gy1 = np.floor(uu * 8.0).astype(np.int32), np.floor(vv * 8.0).astype(np.int32)
    fx1, fy1 = (uu * 8.0) - gx1, (vv * 8.0) - gy1
    h1 = _h2(gx1, gy1, 11)
    h1b = _h2(gx1, gy1, 29)

    gx2, gy2 = np.floor(uu * 24.0).astype(np.int32), np.floor(vv * 24.0).astype(np.int32)
    fx2, fy2 = (uu * 24.0) - gx2, (vv * 24.0) - gy2
    h2 = _h2(gx2, gy2, 43)

    seam1 = ((fx1 < 0.018) | (fx1 > 0.982) | (fy1 < 0.018) | (fy1 > 0.982)).astype(np.float32)
    bevel1 = ((fx1 < 0.036) | (fx1 > 0.964) | (fy1 < 0.036) | (fy1 > 0.964)).astype(np.float32) * (1.0 - seam1)
    seam2 = ((fx2 < 0.035) | (fy2 < 0.035)).astype(np.float32) * 0.52
    seam = np.clip(seam1 + seam2, 0.0, 1.0)

    # Fine industrial rivets along plate perimeters
    rx = (np.abs(fx1 - 0.058) < 0.009) | (np.abs(fx1 - 0.942) < 0.009)
    ry = (np.abs(fy1 - 0.058) < 0.009) | (np.abs(fy1 - 0.942) < 0.009)
    r_dots = ((rx & ((np.floor(fy1 * 12.0) % 2) == 0) & (np.abs((fy1 * 12.0) % 1.0 - 0.5) < 0.25))
              | (ry & ((np.floor(fx1 * 12.0) % 2) == 0) & (np.abs((fx1 * 12.0) % 1.0 - 0.5) < 0.25)))
    rivets = (r_dots & (seam < 0.2)).astype(np.float32)

    grime = fbm2(uu * 8.0, vv * 8.0, octaves=4, s=71)
    streak = fbm2(uu * 26.0, vv * 4.5, octaves=3, s=93)
    brush = noise2(uu * 140.0, vv * 28.0, s=107)

    # Sleek cohesive Imperial steel-grey durasteel (subtle +-0.04 plate shading -> monumental architectural look!)
    base_luma = (
        0.29
        + 0.045 * (h1 - 0.5)
        + 0.025 * (h2 - 0.5)
        + 0.032 * bevel1
        - 0.11 * seam
        - 0.055 * grime * streak
        + 0.020 * brush
        + 0.025 * rivets
    )
    alb_r = np.clip(base_luma * 0.93, 0.06, 0.68)
    alb_g = np.clip(base_luma * 0.98, 0.06, 0.72)
    alb_b = np.clip(base_luma * 1.07, 0.07, 0.78)

    rough = np.clip(0.38 + 0.12 * h1b + 0.14 * grime * streak + 0.22 * seam - 0.05 * bevel1, 0.26, 0.82)
    metal = np.clip(0.76 + 0.06 * h1 - 0.20 * seam - 0.12 * grime * streak, 0.42, 0.90)
    ht = np.clip(0.55 + 0.10 * h1 + 0.06 * h2 - 0.30 * seam + 0.10 * rivets + 0.03 * bevel1, 0.0, 1.0)
    ao = np.clip(0.90 - 0.34 * seam - 0.09 * grime * streak, 0.42, 1.0)

    # Crisp tiny Imperial recessed architectural window arrays (strictly for main habitable hull material!)
    win_row = ((fy1 > 0.45) & (fy1 < 0.50) & (h1b > 0.66)).astype(np.float32)
    mull = (((uu * 208.0) % 1.0) > 0.30).astype(np.float32)
    w_id = np.floor(uu * 208.0).astype(np.int32)
    w_lit = (_h2(w_id, gy1, 131) > 0.42).astype(np.float32)
    win = win_row * mull * w_lit * (1.0 - seam)
    amber_pick = (_h2(w_id, gy1, 149) > 0.76).astype(np.float32)
    emi_r = win * (0.76 * (1.0 - amber_pick) + 1.00 * amber_pick)
    emi_g = win * (0.89 * (1.0 - amber_pick) + 0.66 * amber_pick)
    emi_b = win * (1.00 * (1.0 - amber_pick) + 0.22 * amber_pick)

    gx = (np.roll(ht, -1, axis=1) - np.roll(ht, 1, axis=1)) * 0.5
    gy = (np.roll(ht, -1, axis=0) - np.roll(ht, 1, axis=0)) * 0.5
    nx, ny, nz = -gx * 8.2, gy * 8.2, np.ones_like(gx)
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)

    hull_paths = {
        "alb": os.path.join(TEX_DIR, "fd_hull_albedo.jpg"),
        "nrm": os.path.join(TEX_DIR, "fd_hull_normal.jpg"),
        "orm": os.path.join(TEX_DIR, "fd_hull_orm.jpg"),
        "emi": os.path.join(TEX_DIR, "fd_hull_emit.jpg"),
    }
    save_jpg(hull_paths["alb"], np.stack([alb_r * 255, alb_g * 255, alb_b * 255], axis=-1).astype(np.uint8), 84)
    save_jpg(hull_paths["nrm"], np.stack([(nx * inv_l * 0.5 + 0.5) * 255, (ny * inv_l * 0.5 + 0.5) * 255, (nz * inv_l * 0.5 + 0.5) * 255], axis=-1).astype(np.uint8), 84)
    save_jpg(hull_paths["orm"], np.stack([ao * 255, rough * 255, metal * 255], axis=-1).astype(np.uint8), 82)
    save_jpg(hull_paths["emi"], np.stack([emi_r * 255, emi_g * 255, emi_b * 255], axis=-1).astype(np.uint8), 82)

    # Windowless riveted hull plating (reuses exact same textures with ZERO extra image bytes in GLB!)
    armor_paths = {
        "alb": hull_paths["alb"],
        "nrm": hull_paths["nrm"],
        "orm": hull_paths["orm"],
    }

    # Dark structural gunmetal (512x512 compact for trusses, pistons, pipes, louvers!)
    d_base = np.clip(base_luma * 0.52, 0.04, 0.40)
    dark_paths = {
        "alb": os.path.join(TEX_DIR, "fd_dark_albedo.jpg"),
        "nrm": hull_paths["nrm"],
        "orm": hull_paths["orm"],
    }
    d_img = Image.fromarray(np.stack([d_base * 0.92 * 255, d_base * 0.97 * 255, d_base * 1.07 * 255], axis=-1).astype(np.uint8), mode="RGB").resize((512, 512), Image.LANCZOS)
    d_img.save(dark_paths["alb"], format="JPEG", quality=82, subsampling=0, optimize=True)

    # 3. Yellow/Black Imperial Hazard Chevron PBR Map (512x512)
    WH = 512
    hu = (np.arange(WH, dtype=np.float32) + 0.5) / WH
    hv = (np.arange(WH, dtype=np.float32) + 0.5) / WH
    huu, hvv = np.meshgrid(hu, hv)
    diag = ((huu * 6.0 + hvv * 6.0) % 1.0)
    yellow_stripe = (diag < 0.50).astype(np.float32)
    chip = fbm2(huu * 18.0, hvv * 18.0, octaves=4, s=211)
    wear = (chip > 0.65).astype(np.float32) * 0.72
    border = ((hvv < 0.08) | (hvv > 0.92)).astype(np.float32)

    hz_r = (0.82 * yellow_stripe + 0.07 * (1.0 - yellow_stripe)) * (1.0 - wear) + 0.24 * wear
    hz_g = (0.58 * yellow_stripe + 0.08 * (1.0 - yellow_stripe)) * (1.0 - wear) + 0.26 * wear
    hz_b = (0.07 * yellow_stripe + 0.09 * (1.0 - yellow_stripe)) * (1.0 - wear) + 0.29 * wear
    hz_r = hz_r * (1.0 - border) + 0.16 * border
    hz_g = hz_g * (1.0 - border) + 0.17 * border
    hz_b = hz_b * (1.0 - border) + 0.19 * border

    hz_rgh = np.clip(0.56 - 0.18 * wear + 0.12 * chip, 0.28, 0.80)
    hz_met = np.clip(0.12 + 0.68 * wear + 0.55 * border, 0.08, 0.85)
    hz_ht = np.clip(0.55 + 0.08 * yellow_stripe - 0.12 * wear - 0.16 * border, 0.0, 1.0)
    hgx = (np.roll(hz_ht, -1, axis=1) - np.roll(hz_ht, 1, axis=1)) * 0.5
    hgy = (np.roll(hz_ht, -1, axis=0) - np.roll(hz_ht, 1, axis=0)) * 0.5
    hnx, hny, hnz = -hgx * 6.0, hgy * 6.0, np.ones_like(hgx)
    hinv = 1.0 / np.sqrt(hnx * hnx + hny * hny + hnz * hnz + 1e-8)

    haz_paths = {
        "alb": os.path.join(TEX_DIR, "fd_hazard_albedo.jpg"),
        "nrm": os.path.join(TEX_DIR, "fd_hazard_normal.jpg"),
        "orm": os.path.join(TEX_DIR, "fd_hazard_orm.jpg"),
    }
    save_jpg(haz_paths["alb"], np.stack([np.clip(hz_r * 255, 0, 255), np.clip(hz_g * 255, 0, 255), np.clip(hz_b * 255, 0, 255)], axis=-1).astype(np.uint8), 84)
    save_jpg(haz_paths["nrm"], np.stack([np.clip((hnx * hinv * 0.5 + 0.5) * 255, 0, 255), np.clip((hny * hinv * 0.5 + 0.5) * 255, 0, 255), np.clip((hnz * hinv * 0.5 + 0.5) * 255, 0, 255)], axis=-1).astype(np.uint8), 84)
    save_jpg(haz_paths["orm"], np.stack([np.full((WH, WH), 235, dtype=np.float32), hz_rgh * 255, hz_met * 255], axis=-1).astype(np.uint8), 82)

    print("Generated Fondor Imperial Shipyard PBR maps in %.2fs" % (time.time() - t0))
    return hull_paths, armor_paths, dark_paths, haz_paths


_IMG_CACHE = {}


def load_packed_image(path, colorspace):
    key = (path, colorspace)
    if key not in _IMG_CACHE:
        img = bpy.data.images.load(path)
        img.colorspace_settings.name = colorspace
        img.pack()
        _IMG_CACHE[key] = img
    return _IMG_CACHE[key]


def build_pbr_mat(name, tex_paths, emit_strength=0.0, normal_strength=1.15):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (220, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    t_alb = nt.nodes.new("ShaderNodeTexImage")
    t_alb.location = (-360, 260)
    t_alb.image = load_packed_image(tex_paths["alb"], "sRGB")
    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    t_orm = nt.nodes.new("ShaderNodeTexImage")
    t_orm.location = (-360, 0)
    t_orm.image = load_packed_image(tex_paths["orm"], "Non-Color")
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-60, 20)
    nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    t_nrm = nt.nodes.new("ShaderNodeTexImage")
    t_nrm.location = (-360, -260)
    t_nrm.image = load_packed_image(tex_paths["nrm"], "Non-Color")
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.location = (-60, -240)
    nmap.inputs["Strength"].default_value = normal_strength
    nt.links.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if "emi" in tex_paths and emit_strength > 0.0:
        t_emi = nt.nodes.new("ShaderNodeTexImage")
        t_emi.location = (-360, -520)
        t_emi.image = load_packed_image(tex_paths["emi"], "sRGB")
        nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emit_strength

    return mat


def build_solid_mat(name, base_col, metal=0.85, rough=0.25, emit_col=None, emit_strength=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_col, 1.0)
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Roughness"].default_value = rough
    if emit_col is not None and emit_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emit_col, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emit_strength
    return mat


# ---------------------------------------------------------------------------
# Hard-Surface BMesh Primitives (Lean Vertex Budget + Crisp Hero Chamfers!)
# ---------------------------------------------------------------------------
def add_box_uvs(bm, uv_layer, scale=0.015):
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            p = loop.vert.co
            if az >= ax and az >= ay:
                loop[uv_layer].uv = (p.x * scale, p.y * scale)
            elif ax >= ay and ax >= az:
                loop[uv_layer].uv = (p.y * scale, p.z * scale)
            else:
                loop[uv_layer].uv = (p.x * scale, p.z * scale)


def bm_chamfer_box(bm, mat4, sx, sy, sz, bevel=0.0, mat_idx=0):
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    for v in verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    if bevel > 1e-4:
        edges = list({e for v in verts for e in v.link_edges})
        ret_b = bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)
        verts = list({v for v in verts if v.is_valid} | {v for v in ret_b["verts"] if v.is_valid})
    for v in verts:
        v.co = mat4 @ v.co
    for f in {f for v in verts for f in v.link_faces}:
        f.material_index = mat_idx
        f.smooth = True


def bm_extrude_profile_y(bm, profile_xz, y0, y1, bevel_cap=0.0, mat_idx=0, flip_x=1.0):
    pts = [(x * flip_x, z) for (x, z) in profile_xz]
    if flip_x < 0.0:
        pts = list(reversed(pts))
    cx = sum(p[0] for p in pts) / len(pts)
    cz = sum(p[1] for p in pts) / len(pts)

    if bevel_cap > 0.01:
        shrink = 0.85
        p_cap = [(cx + (x - cx) * shrink, cz + (z - cz) * shrink) for (x, z) in pts]
        slices = [(y0, p_cap), (y0 + bevel_cap, pts), (y1 - bevel_cap, pts), (y1, p_cap)]
    else:
        slices = [(y0, pts), (y1, pts)]

    rings = [[bm.verts.new((x, y_val, z)) for (x, z) in spts] for y_val, spts in slices]
    n = len(pts)
    for r_i in range(len(rings) - 1):
        r0, r1 = rings[r_i], rings[r_i + 1]
        for i in range(n):
            ni = (i + 1) % n
            f = bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
            f.material_index = mat_idx
            f.smooth = True
    f0 = bm.faces.new(list(reversed(rings[0])))
    f0.material_index = mat_idx
    f0.smooth = True
    f1 = bm.faces.new(rings[-1])
    f1.material_index = mat_idx
    f1.smooth = True


def bm_strut(bm, p0, p1, w, h=None, mat_idx=0, bevel=0.0):
    if h is None:
        h = w
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    length = d.length
    if length < 0.05:
        return
    z_axis = d.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    x_axis = ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    rot = Matrix((
        (x_axis.x, y_axis.x, z_axis.x, 0.0),
        (x_axis.y, y_axis.y, z_axis.y, 0.0),
        (x_axis.z, y_axis.z, z_axis.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    bm_chamfer_box(bm, Matrix.Translation((p0 + p1) * 0.5) @ rot, w, h, length, bevel=bevel, mat_idx=mat_idx)


def bm_cyl_between(bm, p0, p1, r0, r1=None, segs=24, mat_idx=0):
    if r1 is None:
        r1 = r0
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    length = d.length
    if length < 0.05:
        return
    z_axis = d.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    x_axis = ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    rot = Matrix((
        (x_axis.x, y_axis.x, z_axis.x, 0.0),
        (x_axis.y, y_axis.y, z_axis.y, 0.0),
        (x_axis.z, y_axis.z, z_axis.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    mat4 = Matrix.Translation((p0 + p1) * 0.5) @ rot
    ret = bmesh.ops.create_cone(
        bm,
        cap_ends=True,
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


def bm_pipe_curve(bm, pts, radius, segs=12, mat_idx=0, collar_mat=None):
    pts = [Vector(p) for p in pts]
    rings = []
    prev_up = Vector((0.0, 0.0, 1.0))
    for i, p in enumerate(pts):
        if i == 0:
            tang = (pts[1] - pts[0]).normalized()
        elif i == len(pts) - 1:
            tang = (pts[-1] - pts[-2]).normalized()
        else:
            tang = ((pts[i] - pts[i - 1]).normalized() + (pts[i + 1] - pts[i]).normalized()).normalized()
        if abs(tang.dot(prev_up)) > 0.94:
            prev_up = Vector((1.0, 0.0, 0.0)) if abs(tang.x) < 0.9 else Vector((0.0, 1.0, 0.0))
        right = tang.cross(prev_up).normalized()
        up = right.cross(tang).normalized()
        prev_up = up
        rings.append([bm.verts.new(p + (right * math.cos(2.0 * math.pi * s / segs) + up * math.sin(2.0 * math.pi * s / segs)) * radius) for s in range(segs)])
        if collar_mat is not None and 0 < i < len(pts) - 1 and (i % 2 == 1):
            bm_cyl_between(bm, p - tang * 0.7, p + tang * 0.7, radius * 1.28, radius * 1.28, segs=segs, mat_idx=collar_mat)
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(segs):
            ns = (s + 1) % segs
            f = bm.faces.new((r0[s], r0[ns], r1[ns], r1[s]))
            f.material_index = mat_idx
            f.smooth = True
    bm.faces.new(list(reversed(rings[0]))).material_index = mat_idx
    bm.faces.new(rings[-1]).material_index = mat_idx


def bm_fuel_silo(bm, p0, p1, radius, mat_body=6, mat_collar=1):
    """24-segment pressurized fuel/coolant tank with smooth domed ends & 4 bolted collar rings."""
    p0, p1 = Vector(p0), Vector(p1)
    tang = (p1 - p0).normalized()
    c0 = p0 + tang * (radius * 0.85)
    c1 = p1 - tang * (radius * 0.85)
    bm_cyl_between(bm, c0, c1, radius, radius, segs=24, mat_idx=mat_body)
    for end_pt, sign in [(c0, -1.0), (c1, 1.0)]:
        d0 = end_pt
        d1 = end_pt + tang * (sign * radius * 0.44)
        d2 = end_pt + tang * (sign * radius * 0.82)
        bm_cyl_between(bm, d0, d1, radius, radius * 0.76, segs=24, mat_idx=mat_body)
        bm_cyl_between(bm, d1, d2, radius * 0.76, radius * 0.24, segs=24, mat_idx=mat_collar)
    for frac in (0.18, 0.40, 0.60, 0.82):
        cp = c0.lerp(c1, frac)
        bm_cyl_between(bm, cp - tang * 1.4, cp + tang * 1.4, radius * 1.12, radius * 1.12, segs=24, mat_idx=mat_collar)


# ---------------------------------------------------------------------------
# Assemble Fondor Imperial Shipyard Drydock
# Material Slots:
#   0 = Mat_FD_ImperialHull (1024 PBR w/ subtle architectural window slits -> main habitable hulls/pylons)
#   1 = Mat_FD_DarkGunmetal (dark structural steel/truss/pipes/louvers/cylinders)
#   2 = Mat_FD_HazardChevron (512 PBR yellow/black warning stripes)
#   3 = Mat_FD_ChromePiston (machined polished chrome hydraulic rods)
#   4 = Mat_FD_BridgeGallery_Glow (backlit command bridge gallery interior glow)
#   5 = Mat_FD_WorkLamp_Glow (recessed hooded tungsten/amber work-light lenses)
#   6 = Mat_FD_ArmorPlate (windowless 1024 PBR Imperial armor -> clamps, jaws, silos, trusses, cranes!)
# ---------------------------------------------------------------------------
def build_fondor_drydock(mats):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    # 1. Port & Starboard Heavy Beveled Imperial Trapezoidal Gantry Hulls
    #    Outer height crown of side hulls = 166m so 4 Corner Imperial Bridges tower proudly up to 180m!
    upper_profile = [
        (232.0, 96.0),
        (240.0, 88.0),
        (268.0, 88.0),
        (276.0, 102.0),
        (276.0, 148.0),
        (262.0, 166.0),
        (238.0, 166.0),
        (232.0, 156.0),
    ]
    lower_profile = [(x, -z) for (x, z) in reversed(upper_profile)]

    for sx in (-1.0, 1.0):
        bm_extrude_profile_y(bm, upper_profile, -480.0, 480.0, bevel_cap=16.0, mat_idx=0, flip_x=sx)
        bm_extrude_profile_y(bm, lower_profile, -480.0, 480.0, bevel_cap=16.0, mat_idx=0, flip_x=sx)

        for sz in (-1.0, 1.0):
            bm_chamfer_box(bm, Matrix.Translation((sx * 231.0, 0.0, sz * 126.0)), 6.0, 920.0, 13.0, bevel=1.5, mat_idx=1)
            bm_chamfer_box(bm, Matrix.Translation((sx * 274.0, 0.0, sz * 126.0)), 7.0, 900.0, 20.0, bevel=1.8, mat_idx=1)
            for sy in (-1.0, 1.0):
                bm_chamfer_box(bm, Matrix.Translation((sx * 233.5, sy * 452.0, sz * 126.0)), 8.5, 22.0, 52.0, bevel=1.2, mat_idx=2)

            # Heavy vertical armor bulkhead collar ribs every 84m
            for yi in range(-420, 421, 84):
                bm_chamfer_box(bm, Matrix.Translation((sx * 255.0, float(yi), sz * 127.0)), 47.0, 14.0, 80.0, bevel=2.2, mat_idx=6)

            # Heat Exchanger & Radiator Fin Banks (clean crisp louver blades!)
            for by in (-336.0, -168.0, 0.0, 168.0, 336.0):
                bm_chamfer_box(bm, Matrix.Translation((sx * 274.5, by, sz * 126.0)), 5.0, 56.0, 32.0, bevel=0.0, mat_idx=1)
                for fi in range(9):
                    fy = by - 22.0 + fi * 5.5
                    bm_chamfer_box(bm, Matrix.Translation((sx * 276.0, fy, sz * 126.0)), 4.2, 1.5, 26.0, bevel=0.0, mat_idx=1)

        # 2. 6 Heavy Beveled Vertical Fortress Pylons + Open Diagonal Side Bays
        pylon_ys = [-420.0, -252.0, -84.0, 84.0, 252.0, 420.0]
        for pi, py in enumerate(pylon_ys):
            bm_chamfer_box(bm, Matrix.Translation((sx * 254.0, py, 0.0)), 42.0, 36.0, 188.0, bevel=4.0, mat_idx=0)
            bm_chamfer_box(bm, Matrix.Translation((sx * 234.0, py, 0.0)), 8.0, 24.0, 168.0, bevel=1.8, mat_idx=1)
            bm_chamfer_box(bm, Matrix.Translation((sx * 274.0, py, 0.0)), 8.0, 22.0, 144.0, bevel=1.8, mat_idx=1)
            # Hooded recessed tungsten/amber maintenance fixtures on inner pylon face
            for lz in (-44.0, 44.0):
                bm_chamfer_box(bm, Matrix.Translation((sx * 229.5, py, lz)), 4.5, 9.5, 13.0, bevel=0.6, mat_idx=1)
                bm_chamfer_box(bm, Matrix.Translation((sx * 227.6, py, lz)), 1.5, 5.5, 7.8, bevel=0.0, mat_idx=5)

            if pi < len(pylon_ys) - 1:
                y_a = py + 18.0
                y_b = pylon_ys[pi + 1] - 18.0
                y_mid = 0.5 * (y_a + y_b)
                bm_chamfer_box(bm, Matrix.Translation((sx * 252.0, y_mid, 0.0)), 26.0, y_b - y_a + 8.0, 18.0, bevel=2.2, mat_idx=6)
                bm_chamfer_box(bm, Matrix.Translation((sx * 238.0, y_mid, 0.0)), 6.0, y_b - y_a, 8.0, bevel=0.0, mat_idx=1)
                for sub_z0, sub_z1 in [(10.0, 88.0), (-88.0, -10.0)]:
                    bm_strut(bm, (sx * 250.0, y_a, sub_z0), (sx * 250.0, y_b, sub_z1), 5.5, 7.0, mat_idx=1, bevel=0.0)
                    bm_strut(bm, (sx * 250.0, y_a, sub_z1), (sx * 250.0, y_b, sub_z0), 5.5, 7.0, mat_idx=1, bevel=0.0)
                bm_strut(bm, (sx * 246.0, y_mid, -88.0), (sx * 246.0, y_mid, 88.0), 6.0, 8.0, mat_idx=1, bevel=0.0)

                # External Cylindrical Fuel / Coolant Silos (windowless armored shells!)
                if pi in (0, 2, 4):
                    for sz in (-1.0, 1.0):
                        bm_fuel_silo(
                            bm,
                            (sx * 265.0, y_a + 14.0, sz * 44.0),
                            (sx * 265.0, y_b - 14.0, sz * 44.0),
                            radius=11.5,
                            mat_body=6,
                            mat_collar=1,
                        )
                        for sy_s in (y_a + 32.0, y_b - 32.0):
                            bm_chamfer_box(bm, Matrix.Translation((sx * 256.0, sy_s, sz * 44.0)), 18.0, 9.0, 16.0, bevel=1.2, mat_idx=1)
                        bm_pipe_curve(
                            bm,
                            [
                                (sx * 265.0, y_a + 14.0, sz * 44.0),
                                (sx * 265.0, y_a + 4.0, sz * 44.0),
                                (sx * 256.0, y_a - 2.0, sz * 54.0),
                                (sx * 248.0, y_a - 6.0, sz * 76.0),
                            ],
                            radius=2.6,
                            segs=10,
                            mat_idx=1,
                            collar_mat=6,
                        )

        # 3. 4 Multi-Tier Recessed Illuminated Imperial Command Bridges (Z = 154..180m!)
        #    Proudly rising 14m above the 166m outer hull crown with sloped brows & vertical mullions!
        for sy in (-1.0, 1.0):
            bx = sx * 252.0
            by = sy * 432.0
            # Lower armored bridge neck pedestal
            bm_chamfer_box(bm, Matrix.Translation((bx, by, 160.0)), 44.0, 52.0, 14.0, bevel=2.8, mat_idx=6)
            # Mid stepped command deck plinth
            bm_chamfer_box(bm, Matrix.Translation((bx, by, 166.0)), 50.0, 58.0, 6.0, bevel=1.8, mat_idx=6)
            # Recessed Panoramic Illuminated Observation Gallery Band (Z = 168.5..174.5)
            bm_chamfer_box(bm, Matrix.Translation((bx, by, 171.5)), 42.0, 46.0, 6.0, bevel=0.0, mat_idx=4)
            # Overhanging Sloped Imperial Armored Command Brow Roof (Z = 174.5..179.8)
            bm_chamfer_box(bm, Matrix.Translation((bx, by, 177.2)), 48.0, 52.0, 5.4, bevel=1.8, mat_idx=6)
            # Crisp Physical Vertical Window Mullions around all 4 gallery faces!
            for mi in range(-3, 4):
                for mx in (-21.4, 21.4):
                    bm_chamfer_box(bm, Matrix.Translation((bx + mx, by + mi * 6.8, 171.5)), 2.2, 1.5, 6.6, bevel=0.0, mat_idx=1)
                for my in (-23.4, 23.4):
                    bm_chamfer_box(bm, Matrix.Translation((bx + mi * 6.0, by + my, 171.5)), 1.5, 2.2, 6.6, bevel=0.0, mat_idx=1)
            # Lateral sensor wing pods flanking bridge head
            bm_chamfer_box(bm, Matrix.Translation((bx + sx * 25.0, by, 172.0)), 8.0, 24.0, 6.5, bevel=1.0, mat_idx=1)
            bm_chamfer_box(bm, Matrix.Translation((bx - sx * 23.0, by, 172.0)), 6.0, 18.0, 5.5, bevel=0.8, mat_idx=1)

    # -----------------------------------------------------------------------
    # 4. 4 MASSIVE IMPERIAL HYDRAULIC COUPLING CLAMPS (BF2 Fondor Hero Objective!)
    #    Housing pulled cleanly to |X|=242..268 so 25m of Twin Hydraulic Cylinders
    #    & Gleaming Chrome Piston Rods + Curved Umbilical Hoses shine in full view!
    #    Inner Jaw Face strictly at |X| = 210.5m (zero intrusion into |X| < 210m!)
    # -----------------------------------------------------------------------
    for sx in (-1.0, 1.0):
        for cy in (-168.0, 168.0):
            cz = -6.0
            # Heavy armored bulkhead housing anchored into side gantry (|X| = 240..268)
            bm_chamfer_box(bm, Matrix.Translation((sx * 254.0, cy, cz)), 28.0, 62.0, 70.0, bevel=4.2, mat_idx=6)
            for dz in (-28.0, 28.0):
                bm_chamfer_box(bm, Matrix.Translation((sx * 244.0, cy, cz + dz)), 22.0, 54.0, 12.0, bevel=2.0, mat_idx=1)
            # Yellow/Black Imperial hazard warning cheek bands flanking clamp housing (proud of |X|=235 catwalk -> zero z-fight!)
            for dy in (-28.0, 28.0):
                bm_chamfer_box(bm, Matrix.Translation((sx * 238.2, cy + dy, cz)), 9.6, 8.0, 56.0, bevel=0.8, mat_idx=2)

            # Heavy Chamfered Armored Jaw Block (|X| = 211.0..222.0, windowless Mat_FD_ArmorPlate!)
            bm_chamfer_box(bm, Matrix.Translation((sx * 216.5, cy, cz)), 11.0, 42.0, 40.0, bevel=2.6, mat_idx=6)
            # Upper & lower angled armored clamping fingers gripping inward to |X| = 210.9
            for dz in (-15.0, 15.0):
                bm_chamfer_box(bm, Matrix.Translation((sx * 213.8, cy, cz + dz)), 5.8, 36.0, 9.0, bevel=1.4, mat_idx=1)
            # Serrated magnetic docking contact bumper pads on inner jaw face (|X| = 210.4..212.6)
            for dy in (-11.5, 0.0, 11.5):
                bm_chamfer_box(bm, Matrix.Translation((sx * 211.5, cy + dy, cz)), 2.2, 7.6, 17.0, bevel=0.45, mat_idx=1)
            # Hazard chevron accent trim plates on upper/lower jaw cheeks
            bm_chamfer_box(bm, Matrix.Translation((sx * 217.2, cy, cz + 20.4)), 9.5, 28.0, 3.6, bevel=0.5, mat_idx=2)
            bm_chamfer_box(bm, Matrix.Translation((sx * 217.2, cy, cz - 20.4)), 9.5, 28.0, 3.6, bevel=0.5, mat_idx=2)
            # Subtle recessed hooded amber alignment work-lights on jaw flanks
            for dy in (-18.0, 18.0):
                bm_chamfer_box(bm, Matrix.Translation((sx * 213.6, cy + dy, cz)), 4.2, 3.6, 10.0, bevel=0.4, mat_idx=1)
                bm_chamfer_box(bm, Matrix.Translation((sx * 211.8, cy + dy, cz)), 1.2, 2.2, 6.8, bevel=0.0, mat_idx=5)

            # 4 Massive Hydraulic Piston Cylinders (24-seg steel barrels + 13m GLEAMING CHROME RODS!)
            for dy in (-13.0, 13.0):
                for dz in (-9.5, 9.5):
                    # Outer stepped hydraulic cylinder barrel (|X| = 229..244)
                    bm_cyl_between(bm, (sx * 244.0, cy + dy, cz + dz), (sx * 229.0, cy + dy, cz + dz), 4.3, 4.3, segs=24, mat_idx=1)
                    # Bolted hexagonal end flange collar
                    bm_cyl_between(bm, (sx * 230.5, cy + dy, cz + dz), (sx * 228.5, cy + dy, cz + dz), 5.4, 5.4, segs=12, mat_idx=6)
                    # Gleaming machined chrome inner hydraulic piston rod (|X| = 218..229 -> clearly visible!)
                    bm_cyl_between(bm, (sx * 229.0, cy + dy, cz + dz), (sx * 217.5, cy + dy, cz + dz), 2.55, 2.55, segs=24, mat_idx=3)
                    # Rear jaw clevis socket collar receiving chrome rod
                    bm_cyl_between(bm, (sx * 221.5, cy + dy, cz + dz), (sx * 219.5, cy + dy, cz + dz), 3.6, 3.6, segs=16, mat_idx=1)

            # 4 Heavy Diagonal Structural Brace Struts pinning jaw back to gantry walls
            for dy in (-17.5, 17.5):
                bm_strut(bm, (sx * 242.0, cy + dy, cz + 56.0), (sx * 218.5, cy + dy * 0.86, cz + 18.0), 4.6, 5.8, mat_idx=1, bevel=0.5)
                bm_strut(bm, (sx * 242.0, cy + dy, cz - 56.0), (sx * 218.5, cy + dy * 0.86, cz - 18.0), 4.6, 5.8, mat_idx=1, bevel=0.5)

            # 4 Heavy Curved Utility Umbilical Conduit Bundles curving cleanly into rear jaw!
            for idx_u, (dy_s, dz_s, dy_e, dz_e) in enumerate([
                (-23.0, 34.0, -14.5, 14.0),
                (-23.0, -34.0, -14.5, -14.0),
                (23.0, 34.0, 14.5, 14.0),
                (23.0, -34.0, 14.5, -14.0),
            ]):
                arc_pts = [
                    (sx * 242.0, cy + dy_s, cz + dz_s),
                    (sx * 233.0, cy + dy_s * 1.15, cz + dz_s * 0.86),
                    (sx * 224.5, cy + (dy_s + dy_e) * 0.56, cz + (dz_s + dz_e) * 0.50),
                    (sx * 221.5, cy + dy_e, cz + dz_e),
                    (sx * 218.0, cy + dy_e, cz + dz_e),
                ]
                bm_pipe_curve(bm, arc_pts, radius=2.0, segs=10, mat_idx=1, collar_mat=2 if idx_u % 2 == 0 else 6)

    # -----------------------------------------------------------------------
    # 5. 6 Overhead & 6 Bottom Open-Lattice Cross-Gantry Truss Bridges
    #    Spanning X = -236..+236, strictly |Z| = 148..172m (leaving bridges at 180m proud!)
    #    Plus 4 Sliding Overhead Crane Trolleys & Articulated Maintenance Crane Booms!
    # -----------------------------------------------------------------------
    bridge_ys = [-420.0, -252.0, -84.0, 84.0, 252.0, 420.0]
    for bi, by in enumerate(bridge_ys):
        for sz in (-1.0, 1.0):
            z_in = sz * 149.0
            z_out = sz * 172.0
            z_mid = sz * 160.5
            hw = 10.5

            # 4 Heavy Main Box Chords (windowless Mat_FD_ArmorPlate!)
            for dy in (-hw, hw):
                bm_chamfer_box(bm, Matrix.Translation((0.0, by + dy, z_in)), 474.0, 4.8, 5.0, bevel=0.6, mat_idx=6)
                bm_chamfer_box(bm, Matrix.Translation((0.0, by + dy, z_out)), 474.0, 4.8, 5.0, bevel=0.6, mat_idx=6)

            for sx in (-1.0, 1.0):
                bm_chamfer_box(bm, Matrix.Translation((sx * 224.0, by, z_mid)), 28.0, 28.0, 29.0, bevel=2.8, mat_idx=6)
                bm_strut(bm, (sx * 234.0, by, sz * 141.5), (sx * 211.5, by, z_in), 5.0, 11.0, mat_idx=1, bevel=0.0)

            # 12 Bays of True Open Diagonal Warren-Truss Web Struts (lean crisp bars!)
            n_bays = 12
            x_start, x_end = -210.0, 210.0
            dx_bay = (x_end - x_start) / n_bays
            for k in range(n_bays):
                x0 = x_start + k * dx_bay
                x1 = x0 + dx_bay
                for dy in (-hw, hw):
                    if k % 2 == 0:
                        bm_strut(bm, (x0, by + dy, z_in), (x1, by + dy, z_out), 2.5, 2.5, mat_idx=1, bevel=0.0)
                    else:
                        bm_strut(bm, (x0, by + dy, z_out), (x1, by + dy, z_in), 2.5, 2.5, mat_idx=1, bevel=0.0)
                    bm_strut(bm, (x0, by + dy, z_in), (x0, by + dy, z_out), 2.6, 2.6, mat_idx=1, bevel=0.0)
                bm_strut(bm, (x0, by - hw, z_in), (x0, by + hw, z_in), 2.4, 2.4, mat_idx=1, bevel=0.0)
                bm_strut(bm, (x0, by - hw, z_out), (x0, by + hw, z_out), 2.4, 2.4, mat_idx=1, bevel=0.0)
                bm_strut(bm, (x0, by - hw, z_out), (x1, by + hw, z_out), 1.8, 1.8, mat_idx=1, bevel=0.0)

            if bi in (0, 5):
                bm_chamfer_box(bm, Matrix.Translation((0.0, by, z_mid)), 54.0, 26.0, 24.0, bevel=2.4, mat_idx=6)
                bm_chamfer_box(bm, Matrix.Translation((0.0, by, z_in + sz * 2.8)), 44.0, 28.0, 5.2, bevel=0.5, mat_idx=2)
                for lx in (-16.0, 16.0):
                    bm_chamfer_box(bm, Matrix.Translation((lx, by, z_in - sz * 1.4)), 6.2, 7.6, 3.0, bevel=0.0, mat_idx=1)
                    bm_chamfer_box(bm, Matrix.Translation((lx, by, z_in - sz * 2.6)), 4.0, 4.8, 1.0, bevel=0.0, mat_idx=5)

            # Overhead Sliding Crane Trolleys & Articulated Maintenance Crane Booms (Z >= +140.5m strictly!)
            if sz > 0.0 and bi in (1, 2, 3, 4):
                tx = -92.0 if (bi % 2 == 1) else 86.0
                for dy in (-7.2, 7.2):
                    bm_chamfer_box(bm, Matrix.Translation((0.0, by + dy, 146.2)), 410.0, 1.8, 2.0, bevel=0.0, mat_idx=1)
                bm_chamfer_box(bm, Matrix.Translation((tx, by, 144.0)), 24.0, 18.0, 5.2, bevel=0.8, mat_idx=6)
                bm_chamfer_box(bm, Matrix.Translation((tx, by, 143.2)), 25.0, 12.0, 2.2, bevel=0.0, mat_idx=2)
                for lx in (-6.5, 6.5):
                    bm_chamfer_box(bm, Matrix.Translation((tx + lx, by, 141.2)), 3.0, 5.0, 1.0, bevel=0.0, mat_idx=5)
                b_dir = 1.0 if tx < 0.0 else -1.0
                p_root = Vector((tx + b_dir * 10.0, by, 144.2))
                p_elbow = Vector((tx + b_dir * 38.0, by + 16.0, 146.8))
                p_tip = Vector((tx + b_dir * 60.0, by + 24.0, 142.2))
                bm_strut(bm, p_root, p_elbow, 3.0, 3.6, mat_idx=1, bevel=0.0)
                bm_strut(bm, p_elbow, p_tip, 2.2, 2.6, mat_idx=6, bevel=0.0)
                bm_cyl_between(bm, p_root + Vector((0, 0, 2.4)), p_root.lerp(p_elbow, 0.58) + Vector((0, 0, 1.5)), 1.1, 1.1, segs=12, mat_idx=1)
                bm_cyl_between(bm, p_root.lerp(p_elbow, 0.52) + Vector((0, 0, 1.6)), p_elbow + Vector((0, 0, 1.1)), 0.65, 0.65, segs=12, mat_idx=3)
                bm_chamfer_box(bm, Matrix.Translation(p_tip), 4.0, 4.0, 3.0, bevel=0.4, mat_idx=2)

    # Programmatic Clear Inner Bay Assertion
    intruding = 0
    min_x_in_y = 9999.0
    min_z_in_x = 9999.0
    for v in bm.verts:
        ax, az = abs(v.co.x), abs(v.co.z)
        if az < 139.8:
            min_x_in_y = min(min_x_in_y, ax)
        if ax < 209.8:
            min_z_in_x = min(min_z_in_x, az)
        if ax < 209.8 and az < 139.8:
            intruding += 1
    print("CLEAR INNER BAY CHECK: intruding=%d, min|X|(|Y|<140)=%.2fm, min|Y|(|X|<210)=%.2fm" % (intruding, min_x_in_y, min_z_in_x))
    assert intruding == 0, "Found %d vertices intruding into clear inner bay!" % intruding

    add_box_uvs(bm, uv_layer, scale=0.015)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("Fondor_Imperial_Drydock")
    bm.to_mesh(mesh)
    bm.free()
    for m in mats:
        mesh.materials.append(m)

    obj = bpy.data.objects.new("Fondor_Imperial_Drydock", mesh)
    bpy.context.scene.collection.objects.link(obj)
    mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    mod.split_angle = math.radians(38.0)
    return obj


def look_at(cam_obj, target_pt):
    direction = Vector(target_pt) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def render_previews():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 36
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 576
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX" if "AgX" in [e.identifier for e in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    scene.view_settings.exposure = 0.25

    world = bpy.data.worlds.new("FondorWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.010, 0.016, 0.028, 1.0)
    bg.inputs["Strength"].default_value = 0.65

    sun_d = bpy.data.lights.new("OrbitalSun", type="SUN")
    sun_d.energy = 5.4
    sun_d.color = (1.0, 0.96, 0.90)
    sun_d.angle = math.radians(1.0)
    sun_o = bpy.data.objects.new("OrbitalSun", sun_d)
    scene.collection.objects.link(sun_o)
    sun_o.rotation_euler = Euler((math.radians(48.0), math.radians(-20.0), math.radians(-42.0)), "XYZ")

    fill_d = bpy.data.lights.new("FondorPlanetBounce", type="SUN")
    fill_d.energy = 1.45
    fill_d.color = (0.45, 0.68, 1.0)
    fill_o = bpy.data.objects.new("FondorPlanetBounce", fill_d)
    scene.collection.objects.link(fill_o)
    fill_o.rotation_euler = Euler((math.radians(-50.0), math.radians(15.0), math.radians(135.0)), "XYZ")

    # Warm local bay illumination lighting up the gleaming chrome hydraulic pistons & jaw with rich metallic contrast
    pt_d = bpy.data.lights.new("ClampFill", type="POINT")
    pt_d.energy = 1.1e7
    pt_d.color = (1.0, 0.88, 0.72)
    pt_d.shadow_soft_size = 24.0
    pt_o = bpy.data.objects.new("ClampFill", pt_d)
    scene.collection.objects.link(pt_o)
    pt_o.location = Vector((-145.0, -235.0, 32.0))

    cam_d = bpy.data.cameras.new("PreviewCam")
    cam_d.clip_start = 1.0
    cam_d.clip_end = 10000.0
    cam_o = bpy.data.objects.new("PreviewCam", cam_d)
    scene.collection.objects.link(cam_o)
    scene.camera = cam_o

    # Shot 1: Dramatic 3/4 Hero Shot showing full drydock, cohesive wedge hulls, corner bridges, truss bridges, clamps, silos
    cam_d.lens = 35.0
    cam_o.location = Vector((-550.0, -775.0, 295.0))
    look_at(cam_o, (20.0, -35.0, 10.0))
    p_hero = os.path.join(AUDIT_DIR, "fondor_drydock_hero.png")
    scene.render.filepath = p_hero
    bpy.ops.render.render(write_still=True)
    print("Rendered:", p_hero)

    # Shot 2: Angled 3/4 Side-Front Close-up on Hydraulic Coupling Clamp showing jaw, 4 chrome piston rods, hazard chevrons & curved umbilicals!
    cam_d.lens = 45.0
    cam_o.location = Vector((-152.0, -258.0, 26.0))
    look_at(cam_o, (-228.0, -168.0, -6.0))
    p_clamp = os.path.join(AUDIT_DIR, "fondor_clamp_closeup.png")
    scene.render.filepath = p_clamp
    bpy.ops.render.render(write_still=True)
    print("Rendered:", p_clamp)

    for o in [sun_o, fill_o, pt_o, cam_o]:
        bpy.data.objects.remove(o, do_unlink=True)


def main():
    t_start = time.time()
    clear_scene()
    _IMG_CACHE.clear()

    hull_tex, armor_tex, dark_tex, haz_tex = generate_fondor_textures()
    mats = [
        build_pbr_mat("Mat_FD_ImperialHull", hull_tex, emit_strength=2.0, normal_strength=1.18),
        build_pbr_mat("Mat_FD_DarkGunmetal", dark_tex, emit_strength=0.0, normal_strength=1.15),
        build_pbr_mat("Mat_FD_HazardChevron", haz_tex, emit_strength=0.0, normal_strength=1.05),
        build_solid_mat("Mat_FD_ChromePiston", (0.88, 0.91, 0.96), metal=0.96, rough=0.12),
        build_solid_mat("Mat_FD_BridgeGallery_Glow", (0.82, 0.91, 1.0), metal=0.15, rough=0.22, emit_col=(0.74, 0.88, 1.0), emit_strength=3.4),
        build_solid_mat("Mat_FD_WorkLamp_Glow", (1.0, 0.78, 0.40), metal=0.10, rough=0.20, emit_col=(1.0, 0.68, 0.24), emit_strength=4.5),
        build_pbr_mat("Mat_FD_ArmorPlate", armor_tex, emit_strength=0.0, normal_strength=1.18),
    ]

    obj = build_fondor_drydock(mats)

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    for m in list(obj.modifiers):
        bpy.ops.object.modifier_apply(modifier=m.name)

    verts = len(obj.data.vertices)
    tris = sum(len(p.vertices) - 2 for p in obj.data.polygons)
    dims = obj.dimensions
    print("FONDOR DIMS (Blender X,Y,Z = Godot X,Z,Y): %.1f x %.1f x %.1f" % (dims.x, dims.y, dims.z))

    render_previews()

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_image_format="AUTO",
        export_image_quality=82,
        export_normals=True,
        export_tangents=False,
        export_materials="EXPORT",
    )

    sz_mb = os.path.getsize(OUT_GLB) / (1024.0 * 1024.0)
    print("EXPORTED: %s (%.2f MB, verts=%d, tris=%d, total=%.1fs)" % (OUT_GLB, sz_mb, verts, tris, time.time() - t_start))
    assert sz_mb <= 4.5, "GLB exceeds 4.5 MB limit: %.2f MB" % sz_mb


if __name__ == "__main__":
    main()
