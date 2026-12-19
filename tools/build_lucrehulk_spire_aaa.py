# Build AAA Film-Reference EC Henry Trade Federation Lucrehulk Orbital Docking Spire
# AND Sith Eternal Xyston-Class Ventral Axial Superlaser Cannon Pod in Blender 5.3.1.
# Exports:
#   1) C:\Users\roese\Documents\godot-squadrons\assets\env\lucrehulk_docking_spire.glb (<= 4.5 MB)
#      - 3600m tall centered at (0,0,0), Godot Y: -1800..+1800 (Blender Z: -1800..+1800)
#      - 6 Docking Rings at exact Godot Y = [-720, -410, -120, 180, 480, 790]
#        with nominal radii [420, 340, 460, 380, 430, 310]
#   2) C:\Users\roese\Documents\godot-squadrons\assets\env\xyston_axial_cannon.glb (<= 0.4 MB)
#      - Forward muzzle along Godot +Z (Blender -Y), matching isd.glb & finalizer.glb nose axis!
#      - Dorsal hull mount at Godot +Y (Blender +Z), ventral barrel below.
# Renders:
#   <scratch>\audit_builder_b\lucrehulk_spire_hero.png
#   <scratch>\audit_builder_b\lucrehulk_spire_ring_closeup.png
#   <scratch>\audit_builder_b\xyston_cannon_closeup.png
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
OUT_SPIRE = os.path.join(ROOT_DIR, "assets", "env", "lucrehulk_docking_spire.glb")
OUT_XYSTON = os.path.join(ROOT_DIR, "assets", "env", "xyston_axial_cannon.glb")
SCRATCH_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch"
)
AUDIT_DIR = os.path.join(SCRATCH_DIR, "audit_builder_b")
TEX_DIR = os.path.join(AUDIT_DIR, "tex_tmp")
os.makedirs(TEX_DIR, exist_ok=True)

RING_ZS = [-720.0, -410.0, -120.0, 180.0, 480.0, 790.0]
RING_RS = [420.0, 340.0, 460.0, 380.0, 430.0, 310.0]


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def save_jpg(path, arr_u8, quality=84):
    Image.fromarray(arr_u8, mode="RGB").save(path, format="JPEG", quality=quality, subsampling=0, optimize=True)


# ---------------------------------------------------------------------------
# Fast Vectorized Procedural PBR Texture Generators
# ---------------------------------------------------------------------------
def _make_perm(seed=1999):
    rng = np.random.default_rng(seed)
    p = np.arange(256, dtype=np.int32)
    rng.shuffle(p)
    return np.concatenate([p, p])


PERM = _make_perm(1999)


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
        tot += amp * noise2(x * freq + i * 11.3, y * freq - i * 7.9, s + i * 13)
        norm += amp
        freq *= 2.06
        amp *= 0.5
    return tot / norm


def generate_tf_spire_textures():
    """1024x1024 Weathered Trade Federation Steel-Blue Hull & Industrial Bronze Trim PBR maps."""
    t0 = time.time()
    W, H = 1024, 1024
    u = (np.arange(W, dtype=np.float32) + 0.5) / W
    v = (np.arange(H, dtype=np.float32) + 0.5) / H
    uu, vv = np.meshgrid(u, v)

    gx1, gy1 = np.floor(uu * 10.0).astype(np.int32), np.floor(vv * 10.0).astype(np.int32)
    fx1, fy1 = (uu * 10.0) - gx1, (vv * 10.0) - gy1
    h1 = _h2(gx1, gy1, 7)
    h1b = _h2(gx1, gy1, 23)

    gx2, gy2 = np.floor(uu * 30.0).astype(np.int32), np.floor(vv * 30.0).astype(np.int32)
    fx2, fy2 = (uu * 30.0) - gx2, (vv * 30.0) - gy2
    h2 = _h2(gx2, gy2, 41)

    seam1 = ((fx1 < 0.022) | (fx1 > 0.978) | (fy1 < 0.022) | (fy1 > 0.978)).astype(np.float32)
    bevel1 = ((fx1 < 0.042) | (fx1 > 0.958) | (fy1 < 0.042) | (fy1 > 0.958)).astype(np.float32) * (1.0 - seam1)
    seam2 = ((fx2 < 0.040) | (fy2 < 0.040)).astype(np.float32) * 0.55
    seam = np.clip(seam1 + seam2, 0.0, 1.0)

    rx = (np.abs(fx1 - 0.065) < 0.010) | (np.abs(fx1 - 0.935) < 0.010)
    ry = (np.abs(fy1 - 0.065) < 0.010) | (np.abs(fy1 - 0.935) < 0.010)
    r_dots = ((rx & ((np.floor(fy1 * 10.0) % 2) == 0)) | (ry & ((np.floor(fx1 * 10.0) % 2) == 0)))
    rivets = (r_dots & (seam < 0.2)).astype(np.float32)

    weather = fbm2(uu * 8.5, vv * 8.5, octaves=4, s=55)
    streak = fbm2(uu * 24.0, vv * 5.0, octaves=3, s=79)
    brush = noise2(uu * 120.0, vv * 32.0, s=97)

    # Weathered Steel-Blue Trade Federation Hull with subtle bronze trim inlay bands
    bronze_stripe = ((fy1 > 0.14) & (fy1 < 0.21) & (h1 > 0.64)).astype(np.float32) * (1.0 - seam)
    luma = 0.27 + 0.075 * (h1 - 0.5) + 0.035 * (h2 - 0.5) + 0.035 * bevel1 - 0.11 * seam - 0.055 * weather * streak + 0.022 * brush + 0.022 * rivets

    sb_r = np.clip(luma * 0.72, 0.05, 0.65)
    sb_g = np.clip(luma * 0.92, 0.06, 0.74)
    sb_b = np.clip(luma * 1.18, 0.08, 0.86)

    br_r = np.clip(luma * 1.32, 0.08, 0.78)
    br_g = np.clip(luma * 1.06, 0.06, 0.65)
    br_b = np.clip(luma * 0.70, 0.04, 0.45)

    alb_r = sb_r * (1.0 - bronze_stripe) + br_r * bronze_stripe
    alb_g = sb_g * (1.0 - bronze_stripe) + br_g * bronze_stripe
    alb_b = sb_b * (1.0 - bronze_stripe) + br_b * bronze_stripe

    rough = np.clip(0.36 + 0.14 * h1b + 0.13 * weather * streak + 0.20 * seam - 0.05 * bronze_stripe, 0.24, 0.80)
    metal = np.clip(0.76 + 0.07 * h1 - 0.20 * seam + 0.08 * bronze_stripe - 0.10 * weather * streak, 0.40, 0.92)
    ht = np.clip(0.55 + 0.12 * h1 + 0.06 * h2 - 0.28 * seam + 0.09 * rivets + 0.04 * bronze_stripe, 0.0, 1.0)
    ao = np.clip(0.90 - 0.34 * seam - 0.09 * weather, 0.42, 1.0)

    # Crisp tiny cyan-amber Trade Federation architectural viewport slits
    win_row = ((fy1 > 0.46) & (fy1 < 0.52) & (h1b > 0.60)).astype(np.float32)
    mull = (((uu * 200.0) % 1.0) > 0.28).astype(np.float32)
    wid = np.floor(uu * 200.0).astype(np.int32)
    wlit = (_h2(wid, gy1, 137) > 0.38).astype(np.float32)
    win = win_row * mull * wlit * (1.0 - seam)
    amber = (_h2(wid, gy1, 163) > 0.48).astype(np.float32)
    emi_r = win * (0.48 * (1.0 - amber) + 1.00 * amber)
    emi_g = win * (0.86 * (1.0 - amber) + 0.66 * amber)
    emi_b = win * (1.00 * (1.0 - amber) + 0.18 * amber)

    gx = (np.roll(ht, -1, axis=1) - np.roll(ht, 1, axis=1)) * 0.5
    gy = (np.roll(ht, -1, axis=0) - np.roll(ht, 1, axis=0)) * 0.5
    nx, ny, nz = -gx * 8.0, gy * 8.0, np.ones_like(gx)
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)

    hull_paths = {
        "alb": os.path.join(TEX_DIR, "tf_hull_albedo.jpg"),
        "nrm": os.path.join(TEX_DIR, "tf_hull_normal.jpg"),
        "orm": os.path.join(TEX_DIR, "tf_hull_orm.jpg"),
        "emi": os.path.join(TEX_DIR, "tf_hull_emit.jpg"),
    }
    save_jpg(hull_paths["alb"], np.stack([alb_r * 255, alb_g * 255, alb_b * 255], axis=-1).astype(np.uint8), 84)
    save_jpg(hull_paths["nrm"], np.stack([(nx * inv_l * 0.5 + 0.5) * 255, (ny * inv_l * 0.5 + 0.5) * 255, (nz * inv_l * 0.5 + 0.5) * 255], axis=-1).astype(np.uint8), 84)
    save_jpg(hull_paths["orm"], np.stack([ao * 255, rough * 255, metal * 255], axis=-1).astype(np.uint8), 82)
    save_jpg(hull_paths["emi"], np.stack([emi_r * 255, emi_g * 255, emi_b * 255], axis=-1).astype(np.uint8), 82)

    # Trade Federation Aged Bronze / Industrial Gunmetal Trim (512px albedo, shares exact normal & ORM!)
    bronze_paths = {
        "alb": os.path.join(TEX_DIR, "tf_bronze_albedo.jpg"),
        "nrm": hull_paths["nrm"],
        "orm": hull_paths["orm"],
    }
    bz_r = np.clip(luma * 1.24, 0.06, 0.72)
    bz_g = np.clip(luma * 1.00, 0.05, 0.60)
    bz_b = np.clip(luma * 0.72, 0.04, 0.46)
    bz_img = Image.fromarray(np.stack([bz_r * 255, bz_g * 255, bz_b * 255], axis=-1).astype(np.uint8), mode="RGB").resize((512, 512), Image.LANCZOS)
    bz_img.save(bronze_paths["alb"], format="JPEG", quality=82, subsampling=0, optimize=True)

    print("Generated Trade Federation Spire PBR maps in %.2fs" % (time.time() - t0))
    return hull_paths, bronze_paths


def generate_xyston_textures():
    """Compact 512x512 Sith Eternal Gunmetal PBR maps for xyston_axial_cannon.glb (<= 0.4 MB)."""
    W, H = 512, 512
    u = (np.arange(W, dtype=np.float32) + 0.5) / W
    v = (np.arange(H, dtype=np.float32) + 0.5) / H
    uu, vv = np.meshgrid(u, v)

    gx, gy = np.floor(uu * 8.0).astype(np.int32), np.floor(vv * 8.0).astype(np.int32)
    fx, fy = (uu * 8.0) - gx, (vv * 8.0) - gy
    h1 = _h2(gx, gy, 19)
    h2 = _h2(np.floor(uu * 24.0).astype(np.int32), np.floor(vv * 24.0).astype(np.int32), 37)
    seam = ((fx < 0.03) | (fx > 0.97) | (fy < 0.03) | (fy > 0.97)).astype(np.float32)
    grime = fbm2(uu * 10.0, vv * 10.0, octaves=3, s=61)

    luma = np.clip(0.18 + 0.06 * (h1 - 0.5) + 0.03 * (h2 - 0.5) - 0.07 * seam - 0.04 * grime, 0.04, 0.42)
    alb_r = luma * 0.94
    alb_g = luma * 0.98
    alb_b = luma * 1.08

    rough = np.clip(0.32 + 0.14 * h2 + 0.18 * seam + 0.10 * grime, 0.22, 0.74)
    metal = np.clip(0.84 - 0.18 * seam, 0.50, 0.94)
    ht = np.clip(0.55 + 0.14 * h1 + 0.06 * h2 - 0.28 * seam, 0.0, 1.0)
    ao = np.clip(0.90 - 0.34 * seam, 0.45, 1.0)

    gx_h = (np.roll(ht, -1, axis=1) - np.roll(ht, 1, axis=1)) * 0.5
    gy_h = (np.roll(ht, -1, axis=0) - np.roll(ht, 1, axis=0)) * 0.5
    nx, ny, nz = -gx_h * 7.5, gy_h * 7.5, np.ones_like(gx_h)
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)

    paths = {
        "alb": os.path.join(TEX_DIR, "xy_hull_albedo.jpg"),
        "nrm": os.path.join(TEX_DIR, "xy_hull_normal.jpg"),
        "orm": os.path.join(TEX_DIR, "xy_hull_orm.jpg"),
    }
    save_jpg(paths["alb"], np.stack([alb_r * 255, alb_g * 255, alb_b * 255], axis=-1).astype(np.uint8), 78)
    save_jpg(paths["nrm"], np.stack([(nx * inv_l * 0.5 + 0.5) * 255, (ny * inv_l * 0.5 + 0.5) * 255, (nz * inv_l * 0.5 + 0.5) * 255], axis=-1).astype(np.uint8), 78)
    save_jpg(paths["orm"], np.stack([ao * 255, rough * 255, metal * 255], axis=-1).astype(np.uint8), 76)
    return paths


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


def build_solid_mat(name, base_col, metal=0.80, rough=0.30, emit_col=None, emit_strength=0.0):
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
def add_box_uvs(bm, uv_layer, scale=0.012):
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


def bm_strut(bm, p0, p1, w, h=None, mat_idx=0, bevel=0.0):
    if h is None:
        h = w
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    length = d.length
    if length < 0.05:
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
    bm_chamfer_box(bm, Matrix.Translation((p0 + p1) * 0.5) @ rot, w, h, length, bevel=bevel, mat_idx=mat_idx)


def bm_cyl_between(bm, p0, p1, r0, r1=None, segs=24, mat_idx=0):
    if r1 is None:
        r1 = r0
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    length = d.length
    if length < 0.05:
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


def bm_revolve_profile(bm, z_center, profile_rz, segs=36, mat_idx=0, mat_override_face=None):
    n_p = len(profile_rz)
    rings = []
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        ca, sa = math.cos(a), math.sin(a)
        rings.append([bm.verts.new((r * ca, r * sa, z_center + lz)) for (r, lz) in profile_rz])
    for i in range(segs):
        ni = (i + 1) % segs
        for j in range(n_p):
            nj = (j + 1) % n_p
            f = bm.faces.new((rings[i][j], rings[ni][j], rings[ni][nj], rings[i][nj]))
            f.material_index = mat_override_face(i, j) if mat_override_face is not None else mat_idx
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
        if collar_mat is not None and 0 < i < len(pts) - 1:
            bm_cyl_between(bm, p - tang * 0.45, p + tang * 0.45, radius * 1.28, radius * 1.28, segs=segs, mat_idx=collar_mat)
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(segs):
            ns = (s + 1) % segs
            f = bm.faces.new((r0[s], r0[ns], r1[ns], r1[s]))
            f.material_index = mat_idx
            f.smooth = True
    bm.faces.new(list(reversed(rings[0]))).material_index = mat_idx
    bm.faces.new(rings[-1]).material_index = mat_idx


# ===========================================================================
# PART 1: EC HENRY LUCREHULK ORBITAL DOCKING SPIRE (3600m tall, <= 4.5 MB!)
# ===========================================================================
def build_lucrehulk_spire(mats):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    # 1. Fluted 8-Buttressed Tapered Central Armored Core (Z: -1800..+1800m)
    core_sections = [
        (-1520.0, -1000.0, 60.0, 56.0),
        (-1000.0, -450.0, 56.0, 52.0),
        (-450.0, 100.0, 52.0, 49.0),
        (100.0, 650.0, 49.0, 46.0),
        (650.0, 1150.0, 46.0, 42.0),
        (1150.0, 1520.0, 42.0, 36.0),
    ]
    for z0, z1, r0, r1 in core_sections:
        bm_cyl_between(bm, (0.0, 0.0, z0), (0.0, 0.0, z1), r0, r1, segs=24, mat_idx=0)

    # Sculpted Upper (+1520..+1800m) & Lower (-1800..-1520m) Orbital Anchor & Comms Crowns!
    bm_cyl_between(bm, (0.0, 0.0, 1520.0), (0.0, 0.0, 1600.0), 46.0, 32.0, segs=16, mat_idx=1)
    bm_cyl_between(bm, (0.0, 0.0, 1600.0), (0.0, 0.0, 1685.0), 26.0, 14.0, segs=16, mat_idx=0)
    bm_cyl_between(bm, (0.0, 0.0, 1685.0), (0.0, 0.0, 1800.0), 9.0, 2.2, segs=16, mat_idx=1)
    bm_cyl_between(bm, (0.0, 0.0, -1520.0), (0.0, 0.0, -1620.0), 66.0, 46.0, segs=16, mat_idx=1)
    bm_cyl_between(bm, (0.0, 0.0, -1620.0), (0.0, 0.0, -1720.0), 34.0, 16.0, segs=16, mat_idx=0)
    bm_cyl_between(bm, (0.0, 0.0, -1720.0), (0.0, 0.0, -1800.0), 11.0, 3.0, segs=16, mat_idx=1)

    def core_r_at(z):
        t = (z + 1520.0) / 3040.0
        return 60.0 * (1.0 - t) + 38.0 * t

    for bi in range(8):
        ang = bi * 0.25 * math.pi
        rot_z = Matrix.Rotation(ang, 4, "Z")

        for seg_i in range(5):
            za = -1500.0 + seg_i * 600.0
            zb = za + 580.0
            zm = 0.5 * (za + zb)
            rc = core_r_at(zm)
            bm_chamfer_box(bm, rot_z @ Matrix.Translation((rc + 4.5, 0.0, zm)), 19.0, 15.0, zb - za, bevel=2.2, mat_idx=0)
            bm_chamfer_box(bm, rot_z @ Matrix.Translation((rc + 12.0, 0.0, zm)), 7.5, 9.0, zb - za - 20.0, bevel=0.0, mat_idx=1)
            if seg_i in (1, 2, 3):
                for slit_k in range(4):
                    sz = za + 80.0 + slit_k * 135.0
                    bm_chamfer_box(bm, rot_z @ Matrix.Translation((rc + 15.0, 0.0, sz)), 1.8, 2.8, 68.0, bevel=0.0, mat_idx=3 if (bi % 2 == 0) else 2)

        # Recessed Structural Truss Bays + External Cargo Elevator Guide Rails between buttresses!
        ang_mid = ang + 0.125 * math.pi
        rot_m = Matrix.Rotation(ang_mid, 4, "Z")
        for tz in range(-1400, 1400, 200):
            zm = tz + 100.0
            rc = core_r_at(zm) + 3.0
            p00 = rot_m @ Vector((rc, -12.0, float(tz)))
            p01 = rot_m @ Vector((rc, 12.0, float(tz)))
            p10 = rot_m @ Vector((rc, -12.0, float(tz + 200)))
            p11 = rot_m @ Vector((rc, 12.0, float(tz + 200)))
            bm_strut(bm, p00, p11, 2.8, 2.8, mat_idx=1, bevel=0.0)
            bm_strut(bm, p01, p10, 2.8, 2.8, mat_idx=1, bevel=0.0)

        if bi % 2 == 0:
            for dy in (-4.5, 4.5):
                bm_strut(
                    bm,
                    rot_m @ Vector((core_r_at(-1450.0) + 6.5, dy, -1450.0)),
                    rot_m @ Vector((core_r_at(1450.0) + 6.5, dy, 1450.0)),
                    2.6, 2.6, mat_idx=1, bevel=0.0,
                )
            for lift_z in (-960.0 + bi * 65.0, -180.0 + bi * 55.0, 560.0 - bi * 40.0):
                rl = core_r_at(lift_z) + 7.5
                bm_chamfer_box(bm, rot_m @ Matrix.Translation((rl, 0.0, lift_z)), 10.0, 14.0, 34.0, bevel=1.4, mat_idx=1)
                bm_chamfer_box(bm, rot_m @ Matrix.Translation((rl + 4.8, 0.0, lift_z)), 1.5, 7.0, 9.0, bevel=0.0, mat_idx=2)

    # 18 Tiered Armored Collar Decks + Radar / Comms Mast Arrays & Antenna Spars!
    collar_zs = [
        -1480.0, -1240.0, -1000.0, -720.0, -560.0, -410.0, -265.0, -120.0,
        30.0, 180.0, 330.0, 480.0, 635.0, 790.0, 980.0, 1180.0, 1380.0, 1520.0,
    ]
    for ci, cz in enumerate(collar_zs):
        rc = core_r_at(cz)
        is_ring_hub = cz in RING_ZS
        hub_r = rc + (28.0 if is_ring_hub else 18.0)
        hub_h = 46.0 if is_ring_hub else 26.0
        prof_hub = [
            (rc - 2.0, -hub_h * 0.50),
            (hub_r - 8.0, -hub_h * 0.50),
            (hub_r, -hub_h * 0.25),
            (hub_r, hub_h * 0.25),
            (hub_r - 8.0, hub_h * 0.50),
            (rc - 2.0, hub_h * 0.50),
        ]
        bm_revolve_profile(bm, cz, prof_hub, segs=16, mat_idx=1 if is_ring_hub else 0)

        if not is_ring_hub and ci % 2 == 1:
            for ai in range(4):
                aa = ai * 0.5 * math.pi + ci * 0.35
                rot_a = Matrix.Rotation(aa, 4, "Z")
                p_in = rot_a @ Vector((hub_r - 2.0, 0.0, cz))
                p_out = rot_a @ Vector((hub_r + 54.0, 0.0, cz + 6.0))
                bm_strut(bm, p_in, p_out, 4.2, 4.2, mat_idx=1, bevel=0.0)
                bm_strut(bm, rot_a @ Vector((hub_r - 4.0, 0.0, cz - 26.0)), p_out, 2.8, 2.8, mat_idx=1, bevel=0.0)
                bm_cyl_between(bm, p_out, p_out + rot_a @ Vector((10.0, 0.0, 0.0)), 14.0, 4.0, segs=12, mat_idx=0)
                bm_cyl_between(bm, p_out - Vector((0, 0, 18.0)), p_out + Vector((0, 0, 56.0)), 2.2, 0.5, segs=8, mat_idx=1)

    # -----------------------------------------------------------------------
    # 2. 6 SCULPTED TRADE FEDERATION DOCKING RING ASSEMBLIES
    # -----------------------------------------------------------------------
    for ri, (rz, rr) in enumerate(zip(RING_ZS, RING_RS)):
        # A) Chamfered Octagonal Armored Box-Girder Ring Cross-Section (36 segs, recessed golden-amber channel!)
        ring_prof = [
            (rr - 24.0, -10.0),
            (rr - 14.0, -19.0),
            (rr + 12.0, -19.0),
            (rr + 24.0, -9.5),
            (rr + 21.2, -2.6),   # tighter hooded amber channel lip
            (rr + 21.2, 2.6),
            (rr + 24.0, 9.5),
            (rr + 12.0, 19.0),
            (rr - 14.0, 19.0),
            (rr - 24.0, 10.0),
        ]

        def ring_face_mat(seg_i, prof_j):
            if prof_j == 4:
                return 2 if (seg_i % 3 != 0) else 1
            if prof_j in (9, 0):
                return 1
            return 0

        bm_revolve_profile(bm, rz, ring_prof, segs=36, mat_idx=0, mat_override_face=ring_face_mat)

        # B) 36 Panel-Ribbed Bulkhead Collar Frames (hero bevel on 12 fortress bulkheads, crisp ribs on rest!)
        for fi in range(36):
            fa = 2.0 * math.pi * fi / 36.0
            rot_f = Matrix.Rotation(fa, 4, "Z")
            is_maj = (fi % 3 == 0)
            bm_chamfer_box(
                bm,
                rot_f @ Matrix.Translation((rr, 0.0, rz)),
                54.0 if is_maj else 50.5,
                9.5 if is_maj else 4.2,
                42.5 if is_maj else 40.0,
                bevel=1.6 if is_maj else 0.0,
                mat_idx=1,
            )

        # C) 6 Radial Open-Lattice Truss Spoke Bridges (lean crisp Warren-truss web + underslung pipes!)
        r_inner_spoke = core_r_at(rz) + 22.0
        r_outer_spoke = rr - 21.0
        spoke_len = r_outer_spoke - r_inner_spoke
        n_truss_bays = max(5, int(round(spoke_len / 58.0)))
        for si in range(6):
            sa = si * math.pi / 3.0 + (ri % 2) * (math.pi / 6.0)
            rot_s = Matrix.Rotation(sa, 4, "Z")
            hw_s = 11.0
            hh_s = 9.5

            for dy in (-hw_s, hw_s):
                for dz in (-hh_s, hh_s):
                    bm_strut(bm, rot_s @ Vector((r_inner_spoke, dy, rz + dz)), rot_s @ Vector((r_outer_spoke, dy, rz + dz)), 3.8, 3.8, mat_idx=0, bevel=0.0)

            dr_bay = spoke_len / n_truss_bays
            for k in range(n_truss_bays):
                r0 = r_inner_spoke + k * dr_bay
                r1 = r0 + dr_bay
                for dy in (-hw_s, hw_s):
                    if k % 2 == 0:
                        bm_strut(bm, rot_s @ Vector((r0, dy, rz - hh_s)), rot_s @ Vector((r1, dy, rz + hh_s)), 2.5, 2.5, mat_idx=1, bevel=0.0)
                    else:
                        bm_strut(bm, rot_s @ Vector((r0, dy, rz + hh_s)), rot_s @ Vector((r1, dy, rz - hh_s)), 2.5, 2.5, mat_idx=1, bevel=0.0)
                    bm_strut(bm, rot_s @ Vector((r0, dy, rz - hh_s)), rot_s @ Vector((r0, dy, rz + hh_s)), 2.6, 2.6, mat_idx=1, bevel=0.0)
                bm_strut(bm, rot_s @ Vector((r0, -hw_s, rz + hh_s)), rot_s @ Vector((r0, hw_s, rz + hh_s)), 2.4, 2.4, mat_idx=1, bevel=0.0)
                bm_strut(bm, rot_s @ Vector((r0, -hw_s, rz - hh_s)), rot_s @ Vector((r0, hw_s, rz - hh_s)), 2.4, 2.4, mat_idx=1, bevel=0.0)
                bm_strut(bm, rot_s @ Vector((r0, -hw_s, rz + hh_s)), rot_s @ Vector((r1, hw_s, rz + hh_s)), 1.9, 1.9, mat_idx=1, bevel=0.0)

            # Diagonal Haunch Knee Braces at core hub
            for dy in (-hw_s * 0.7, hw_s * 0.7):
                bm_strut(bm, rot_s @ Vector((r_inner_spoke - 6.0, dy, rz - 44.0)), rot_s @ Vector((r_inner_spoke + 58.0, dy, rz - hh_s)), 3.6, 3.6, mat_idx=1, bevel=0.0)
                bm_strut(bm, rot_s @ Vector((r_inner_spoke - 6.0, dy, rz + 44.0)), rot_s @ Vector((r_inner_spoke + 58.0, dy, rz + hh_s)), 3.6, 3.6, mat_idx=1, bevel=0.0)

            # Twin Underslung Cylindrical Utility Pipes with Periodic Clamps!
            for dy in (-5.5, 5.5):
                bm_cyl_between(bm, rot_s @ Vector((r_inner_spoke - 4.0, dy, rz - hh_s - 5.2)), rot_s @ Vector((r_outer_spoke + 4.0, dy, rz - hh_s - 5.2)), 3.0, 3.0, segs=8, mat_idx=1)
            for ck in range(1, n_truss_bays, 2):
                rc_p = r_inner_spoke + ck * dr_bay
                bm_chamfer_box(bm, rot_s @ Matrix.Translation((rc_p, 0.0, rz - hh_s - 5.2)), 4.5, 18.0, 8.2, bevel=0.0, mat_idx=0)

        # D) 6 Articulated Trade Federation Grapple Clamp Arms + 6 Hanging Modular Cargo Bay Pods!
        for gi in range(6):
            ga = gi * math.pi / 3.0 + math.pi / 6.0 + (ri % 2) * (math.pi / 6.0)
            rot_g = Matrix.Rotation(ga, 4, "Z")

            bm_chamfer_box(bm, rot_g @ Matrix.Translation((rr + 24.0, 0.0, rz)), 22.0, 32.0, 34.0, bevel=2.4, mat_idx=0)
            for sz_arm in (-1.0, 1.0):
                p_sh = rot_g @ Vector((rr + 32.0, 0.0, rz + sz_arm * 12.0))
                p_el = rot_g @ Vector((rr + 50.0, 0.0, rz + sz_arm * 22.0))
                p_jw = rot_g @ Vector((rr + 62.0, 0.0, rz + sz_arm * 11.0))
                bm_strut(bm, p_sh, p_el, 7.5, 9.0, mat_idx=1, bevel=0.0)
                bm_strut(bm, p_el, p_jw, 6.2, 8.0, mat_idx=0, bevel=0.0)
                bm_cyl_between(bm, rot_g @ Vector((rr + 28.0, 0.0, rz + sz_arm * 3.5)), p_el - rot_g @ Vector((4.0, 0.0, sz_arm * 3.0)), 2.6, 2.2, segs=8, mat_idx=1)
                bm_chamfer_box(bm, rot_g @ Matrix.Translation((rr + 64.0, 0.0, rz + sz_arm * 9.5)), 6.0, 14.0, 8.0, bevel=0.0, mat_idx=1)
                bm_chamfer_box(bm, rot_g @ Matrix.Translation((rr + 66.8, 0.0, rz + sz_arm * 9.5)), 1.4, 8.0, 2.8, bevel=0.0, mat_idx=2)

            pod_z = rz - 46.0
            for dy_p in (-14.0, 14.0):
                bm_strut(bm, rot_g @ Vector((rr - 8.0, dy_p, rz - 16.0)), rot_g @ Vector((rr - 4.0, dy_p * 0.85, pod_z + 12.0)), 5.5, 7.0, mat_idx=1, bevel=0.0)
                bm_strut(bm, rot_g @ Vector((rr + 8.0, dy_p, rz - 16.0)), rot_g @ Vector((rr + 4.0, dy_p * 0.85, pod_z + 12.0)), 5.5, 7.0, mat_idx=1, bevel=0.0)
            bm_chamfer_box(bm, rot_g @ Matrix.Translation((rr, 0.0, pod_z)), 34.0, 48.0, 26.0, bevel=3.2, mat_idx=0)
            bm_chamfer_box(bm, rot_g @ Matrix.Translation((rr, 0.0, pod_z - 12.0)), 24.0, 38.0, 8.0, bevel=0.0, mat_idx=1)
            bm_chamfer_box(bm, rot_g @ Matrix.Translation((rr + 16.6, 0.0, pod_z + 2.0)), 1.5, 20.0, 3.2, bevel=0.0, mat_idx=2)
            bm_chamfer_box(bm, rot_g @ Matrix.Translation((rr - 16.6, 0.0, pod_z + 2.0)), 1.5, 20.0, 3.2, bevel=0.0, mat_idx=2)

    add_box_uvs(bm, uv_layer, scale=0.011)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("Lucrehulk_Docking_Spire")
    bm.to_mesh(mesh)
    bm.free()
    for m in mats:
        mesh.materials.append(m)

    obj = bpy.data.objects.new("Lucrehulk_Docking_Spire", mesh)
    bpy.context.scene.collection.objects.link(obj)
    mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    mod.split_angle = math.radians(38.0)
    return obj


# ===========================================================================
# PART 2: SITH ETERNAL XYSTON VENTRAL AXIAL SUPERLASER CANNON POD (<= 0.4 MB)
# ===========================================================================
def build_xyston_cannon(mats):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    # Forward muzzle = Blender -Y (Godot +Z)! Rear breech = Blender +Y (Godot -Z).
    stations = [
        (34.0, 8.8, 10.2, 6.2, 8.2, 2.8, -3.4),
        (26.0, 9.8, 11.2, 7.0, 8.5, 2.8, -4.0),
        (8.0,  8.6, 9.8,  6.2, 8.5, 2.6, -3.8),
        (-8.0, 5.4, 6.4,  4.2, 8.2, 2.4, -2.6),
        (-16.0, 3.0, 3.6, 2.4, 7.2, 2.8, -1.2),
    ]
    shroud_rings = []
    for y_v, wt, wm, wb, zt, zm, zb in stations:
        pts = [
            (-wt, y_v, zt),
            (wt,  y_v, zt),
            (wm,  y_v, zm),
            (wb,  y_v, zb),
            (-wb, y_v, zb),
            (-wm, y_v, zm),
        ]
        shroud_rings.append([bm.verts.new(p) for p in pts])
    for i in range(len(shroud_rings) - 1):
        r0, r1 = shroud_rings[i], shroud_rings[i + 1]
        for j in range(6):
            nj = (j + 1) % 6
            f = bm.faces.new((r0[j], r0[nj], r1[nj], r1[j]))
            f.material_index = 0
            f.smooth = True
    bm.faces.new(list(reversed(shroud_rings[0]))).material_index = 1
    bm.faces.new(shroud_rings[-1]).material_index = 1

    # Bolted dorsal mounting flange plate (Godot +Y = Blender +Z = +8.5)
    bm_chamfer_box(bm, Matrix.Translation((0.0, 12.0, 8.2)), 14.5, 38.0, 1.4, bevel=0.35, mat_idx=1)

    # Sith Eternal crimson angled hull stripes + lateral armor radiator louvers
    for sx in (-1.0, 1.0):
        m_str = Matrix.Translation((sx * 9.0, 14.0, 3.2)) @ Matrix.Rotation(sx * math.radians(-10.0), 4, "Z") @ Matrix.Rotation(sx * math.radians(-22.0), 4, "Y")
        bm_chamfer_box(bm, m_str, 0.9, 28.0, 1.6, bevel=0.15, mat_idx=2)
        for vi in range(6):
            vy = 22.0 - vi * 3.8
            bm_chamfer_box(bm, Matrix.Translation((sx * 9.2, vy, 5.2)), 2.2, 1.2, 3.2, bevel=0.0, mat_idx=1)

    bm_cyl_between(bm, (0.0, 34.0, -1.8), (0.0, 20.0, -1.8), 4.6, 5.2, segs=24, mat_idx=1)
    for sx in (-1.0, 1.0):
        bm_cyl_between(bm, (sx * 5.2, 33.5, 0.8), (sx * 5.2, 14.0, 0.8), 1.8, 2.0, segs=16, mat_idx=0)

    # 2. Stepped Cylindrical Accelerator Barrel (24-seg, ventral Z = -2.2, pointing to -Y!)
    z_bar = -2.2
    bm_cyl_between(bm, (0.0, 22.0, z_bar), (0.0, 6.0, z_bar), 4.6, 4.4, segs=24, mat_idx=0)
    bm_cyl_between(bm, (0.0, 6.0, z_bar), (0.0, -14.0, z_bar), 3.85, 3.65, segs=24, mat_idx=0)
    bm_cyl_between(bm, (0.0, -14.0, z_bar), (0.0, -29.0, z_bar), 3.20, 3.05, segs=24, mat_idx=1)

    # 3. 4 Flanged Cooling Radiator Collar Rings around the Accelerator Barrel!
    collar_specs = [
        (4.5, 5.4, 3.6),
        (-4.0, 5.1, 3.2),
        (-13.5, 4.7, 3.0),
        (-22.5, 4.3, 2.8),
    ]
    for cy, cr, clen in collar_specs:
        bm_cyl_between(bm, (0.0, cy + clen * 0.5, z_bar), (0.0, cy - clen * 0.5, z_bar), cr * 0.94, cr * 0.94, segs=24, mat_idx=0)
        for dy_f in (-clen * 0.38, 0.0, clen * 0.38):
            bm_cyl_between(bm, (0.0, cy + dy_f + 0.28, z_bar), (0.0, cy + dy_f - 0.28, z_bar), cr * 1.08, cr * 1.08, segs=24, mat_idx=1)
        bm_cyl_between(bm, (0.0, cy - clen * 0.52, z_bar), (0.0, cy - clen * 0.52 - 0.55, z_bar), cr * 0.78, cr * 0.78, segs=24, mat_idx=3)
        for ki in range(8):
            ka = ki * 0.25 * math.pi
            m_g = Matrix.Translation((0.0, cy, z_bar)) @ Matrix.Rotation(ka, 4, "Y") @ Matrix.Translation((cr * 0.88, 0.0, 0.0))
            bm_chamfer_box(bm, m_g, 1.4, clen * 1.15, 0.65, bevel=0.0, mat_idx=1)

    bm_chamfer_box(bm, Matrix.Translation((0.0, -3.0, z_bar - 4.4)), 2.2, 34.0, 2.4, bevel=0.35, mat_idx=0)

    # 4. Side Coolant Bypass Pipes (Port & Starboard twin bent cryo-conduits with clamps!)
    for sx in (-1.0, 1.0):
        p_up = [
            (sx * 6.8, 16.0, z_bar + 3.2),
            (sx * 6.8, 8.0, z_bar + 2.8),
            (sx * 5.8, 2.0, z_bar + 2.4),
            (sx * 5.6, -12.0, z_bar + 2.0),
            (sx * 4.8, -19.5, z_bar + 1.8),
            (sx * 3.8, -22.5, z_bar + 1.4),
        ]
        bm_pipe_curve(bm, p_up, radius=0.72, segs=12, mat_idx=1, collar_mat=0)
        p_lo = [
            (sx * 6.4, 14.0, z_bar - 1.2),
            (sx * 6.4, 6.0, z_bar - 1.6),
            (sx * 5.5, -2.0, z_bar - 1.8),
            (sx * 5.2, -14.0, z_bar - 1.8),
            (sx * 4.4, -20.5, z_bar - 1.5),
            (sx * 3.6, -22.5, z_bar - 1.2),
        ]
        bm_pipe_curve(bm, p_lo, radius=0.62, segs=12, mat_idx=1, collar_mat=0)

    # 5. 4 Sculpted Focusing Emitter Petals at the Muzzle (Y: -23..-34 = Godot Z: +23..+34!)
    for pi in range(4):
        pa = pi * 0.5 * math.pi + 0.25 * math.pi
        m_rot = Matrix.Translation((0.0, 0.0, z_bar)) @ Matrix.Rotation(pa, 4, "Y")
        m_pet = m_rot @ Matrix.Translation((3.65, -28.6, 0.0)) @ Matrix.Rotation(math.radians(-8.0), 4, "Z")
        bm_chamfer_box(bm, m_pet, 2.0, 11.2, 2.4, bevel=0.30, mat_idx=0)
        m_rib = m_rot @ Matrix.Translation((4.55, -27.2, 0.0)) @ Matrix.Rotation(math.radians(-8.0), 4, "Z")
        bm_chamfer_box(bm, m_rib, 0.9, 8.6, 1.3, bevel=0.14, mat_idx=1)
        m_em = m_rot @ Matrix.Translation((2.65, -29.2, 0.0)) @ Matrix.Rotation(math.radians(-6.0), 4, "Z")
        bm_chamfer_box(bm, m_em, 0.55, 8.8, 0.85, bevel=0.0, mat_idx=3)
        bm_strut(bm, m_rot @ Vector((4.2, -22.5, 0.0)), m_rot @ Vector((4.1, -27.5, 0.0)), 0.75, 0.75, mat_idx=1, bevel=0.0)

    # 6. Recessed Glowing Crimson Plasma Bore inside Muzzle!
    bm_cyl_between(bm, (0.0, -28.0, z_bar), (0.0, -30.2, z_bar), 3.35, 2.95, segs=24, mat_idx=1)
    bm_cyl_between(bm, (0.0, -27.0, z_bar), (0.0, -30.25, z_bar), 2.35, 2.15, segs=24, mat_idx=3)
    bm_cyl_between(bm, (0.0, -29.5, z_bar), (0.0, -30.45, z_bar), 1.45, 1.10, segs=24, mat_idx=3)

    add_box_uvs(bm, uv_layer, scale=0.055)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("Xyston_Axial_Cannon")
    bm.to_mesh(mesh)
    bm.free()
    for m in mats:
        mesh.materials.append(m)

    obj = bpy.data.objects.new("Xyston_Axial_Cannon", mesh)
    bpy.context.scene.collection.objects.link(obj)
    mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    mod.split_angle = math.radians(38.0)
    return obj


# ---------------------------------------------------------------------------
# Cycles Studio Preview Helper
# ---------------------------------------------------------------------------
def look_at(cam_obj, target_pt):
    direction = Vector(target_pt) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def setup_studio(bg_col=(0.008, 0.014, 0.026), bg_str=0.55, exposure=0.20, sun_e=5.2):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 576
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX" if "AgX" in [e.identifier for e in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    scene.view_settings.exposure = exposure

    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (*bg_col, 1.0)
    bg.inputs["Strength"].default_value = bg_str

    sun_d = bpy.data.lights.new("KeySun", type="SUN")
    sun_d.energy = sun_e
    sun_d.color = (1.0, 0.96, 0.90)
    sun_d.angle = math.radians(1.0)
    sun_o = bpy.data.objects.new("KeySun", sun_d)
    scene.collection.objects.link(sun_o)
    sun_o.rotation_euler = Euler((math.radians(48.0), math.radians(-22.0), math.radians(-38.0)), "XYZ")

    rim_d = bpy.data.lights.new("RimSun", type="SUN")
    rim_d.energy = 1.4
    rim_d.color = (0.46, 0.70, 1.0)
    rim_o = bpy.data.objects.new("RimSun", rim_d)
    scene.collection.objects.link(rim_o)
    rim_o.rotation_euler = Euler((math.radians(-42.0), math.radians(18.0), math.radians(142.0)), "XYZ")

    cam_d = bpy.data.cameras.new("PreviewCam")
    cam_d.clip_start = 0.5
    cam_d.clip_end = 25000.0
    cam_o = bpy.data.objects.new("PreviewCam", cam_d)
    scene.collection.objects.link(cam_o)
    scene.camera = cam_o

    return [sun_o, rim_o, cam_o], cam_o, cam_d


def build_and_export_spire():
    t0 = time.time()
    clear_scene()
    _IMG_CACHE.clear()
    tf_hull, tf_bronze = generate_tf_spire_textures()

    mats = [
        build_pbr_mat("Mat_TF_SteelBlueHull", tf_hull, emit_strength=2.2, normal_strength=1.18),
        build_pbr_mat("Mat_TF_BronzeArmor", tf_bronze, emit_strength=0.0, normal_strength=1.15),
        build_solid_mat("Mat_TF_AmberBeacon_Glow", (1.0, 0.58, 0.14), metal=0.12, rough=0.24, emit_col=(1.0, 0.48, 0.08), emit_strength=2.6),
        build_solid_mat("Mat_TF_CyanSlit_Glow", (0.48, 0.86, 1.0), metal=0.12, rough=0.22, emit_col=(0.34, 0.78, 1.0), emit_strength=3.0),
    ]

    obj = build_lucrehulk_spire(mats)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    for m in list(obj.modifiers):
        bpy.ops.object.modifier_apply(modifier=m.name)

    verts = len(obj.data.vertices)
    tris = sum(len(p.vertices) - 2 for p in obj.data.polygons)
    dims = obj.dimensions
    print("SPIRE DIMS (Blender X,Y,Z = Godot X,Z,Y): %.1f x %.1f x %.1f" % (dims.x, dims.y, dims.z))

    studio_objs, cam_o, cam_d = setup_studio(bg_col=(0.008, 0.014, 0.026), bg_str=0.60, exposure=0.22, sun_e=5.2)
    scene = bpy.context.scene

    # Shot 1: Full Monumental Orbital Spire Hero Shot showing all 6 docking rings + fluted buttressed shaft + upper/lower crowns!
    cam_d.lens = 34.0
    cam_o.location = Vector((-1680.0, -2980.0, 680.0))
    look_at(cam_o, (0.0, 0.0, 50.0))
    p_hero = os.path.join(AUDIT_DIR, "lucrehulk_spire_hero.png")
    scene.render.filepath = p_hero
    bpy.ops.render.render(write_still=True)
    print("Rendered:", p_hero)

    # Shot 2: Close-up on Ring #3 (Z=180, R=380) & Grapple Clamp Arm + Hanging Cargo Pod + Truss Spokes + Fluted Core!
    cam_d.lens = 45.0
    cam_o.location = Vector((-280.0, -680.0, 325.0))
    look_at(cam_o, (40.0, -180.0, 145.0))
    p_close = os.path.join(AUDIT_DIR, "lucrehulk_spire_ring_closeup.png")
    scene.render.filepath = p_close
    bpy.ops.render.render(write_still=True)
    print("Rendered:", p_close)

    for o in studio_objs:
        bpy.data.objects.remove(o, do_unlink=True)

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(
        filepath=OUT_SPIRE,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_image_format="AUTO",
        export_image_quality=82,
        export_normals=True,
        export_tangents=False,
        export_materials="EXPORT",
    )

    sz_mb = os.path.getsize(OUT_SPIRE) / (1024.0 * 1024.0)
    print("EXPORTED SPIRE: %s (%.2f MB, verts=%d, tris=%d, total=%.1fs)" % (OUT_SPIRE, sz_mb, verts, tris, time.time() - t0))
    assert sz_mb <= 4.5, "Spire GLB exceeds 4.5 MB limit: %.2f MB" % sz_mb


def build_and_export_xyston():
    t0 = time.time()
    clear_scene()
    _IMG_CACHE.clear()
    xy_tex = generate_xyston_textures()

    mats = [
        build_pbr_mat("Mat_XY_SithHull", xy_tex, emit_strength=0.0, normal_strength=1.15),
        build_solid_mat("Mat_XY_DarkAlloy", (0.09, 0.10, 0.12), metal=0.88, rough=0.34),
        build_solid_mat("Mat_XY_SithRedTrim", (0.58, 0.06, 0.05), metal=0.35, rough=0.46),
        build_solid_mat("Mat_XY_Plasma_Glow", (1.0, 0.14, 0.08), metal=0.05, rough=0.18, emit_col=(1.0, 0.10, 0.06), emit_strength=9.0),
    ]

    obj = build_xyston_cannon(mats)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    for m in list(obj.modifiers):
        bpy.ops.object.modifier_apply(modifier=m.name)

    verts = len(obj.data.vertices)
    tris = sum(len(p.vertices) - 2 for p in obj.data.polygons)
    dims = obj.dimensions
    print("XYSTON DIMS (Blender X,Y,Z = Godot X,Z,Y): %.1f x %.1f x %.1f" % (dims.x, dims.y, dims.z))

    studio_objs, cam_o, cam_d = setup_studio(bg_col=(0.012, 0.022, 0.052), bg_str=0.75, exposure=0.25, sun_e=4.8)
    scene = bpy.context.scene

    pt_d = bpy.data.lights.new("MuzzleBounce", type="POINT")
    pt_d.energy = 160000.0
    pt_d.color = (1.0, 0.14, 0.08)
    pt_d.shadow_soft_size = 2.5
    pt_o = bpy.data.objects.new("MuzzleBounce", pt_d)
    scene.collection.objects.link(pt_o)
    pt_o.location = Vector((0.0, -35.0, -2.2))

    cam_d.lens = 48.0
    cam_o.location = Vector((-44.0, -68.0, -16.0))
    look_at(cam_o, (0.0, -2.0, -0.5))
    p_xy = os.path.join(AUDIT_DIR, "xyston_cannon_closeup.png")
    scene.render.filepath = p_xy
    bpy.ops.render.render(write_still=True)
    print("Rendered:", p_xy)

    for o in studio_objs + [pt_o]:
        bpy.data.objects.remove(o, do_unlink=True)

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(
        filepath=OUT_XYSTON,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_image_format="AUTO",
        export_image_quality=78,
        export_normals=True,
        export_tangents=False,
        export_materials="EXPORT",
    )

    sz_mb = os.path.getsize(OUT_XYSTON) / (1024.0 * 1024.0)
    print("EXPORTED XYSTON: %s (%.3f MB, verts=%d, tris=%d, total=%.1fs)" % (OUT_XYSTON, sz_mb, verts, tris, time.time() - t0))
    assert sz_mb <= 0.40, "Xyston GLB exceeds 0.40 MB limit: %.3f MB" % sz_mb


def main():
    import sys
    if "--xyston-only" not in sys.argv:
        build_and_export_spire()
    build_and_export_xyston()


if __name__ == "__main__":
    main()
