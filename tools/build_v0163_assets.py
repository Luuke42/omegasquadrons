# Build v0.16.3 Wave 4 Film-Reference 3D Environment Assets in Blender 5.3.1
# Assets:
#   1. assets/env/death_star_ii_film.glb     (<= 45k tris, DS2_Dish child mesh)
#   2. assets/env/starkiller_oscillator.glb  (<= 35k tris, grounded at Godot y=0)
#   3. assets/env/snow_pine.glb              (600-950 tris, 1 mesh / 1 mat, Godot y=0)
# Render Audits:
#   <scratch>/v0163_asset_renders/ds2_closeup.png
#   <scratch>/v0163_asset_renders/oscillator_closeup.png
#   <scratch>/v0163_asset_renders/snow_pine_closeup.png
# Strictly 7-bit ASCII.

import os
import sys
import math
import time
import random
import numpy as np
from PIL import Image
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler

ROOT_DIR = r"C:\Users\roese\Documents\godot-squadrons"
ENV_DIR = os.path.join(ROOT_DIR, "assets", "env")
SCRATCH_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch"
)
RENDER_DIR = os.path.join(SCRATCH_DIR, "v0163_asset_renders")
TEX_DIR = os.path.join(RENDER_DIR, "tex_tmp")
os.makedirs(ENV_DIR, exist_ok=True)
os.makedirs(RENDER_DIR, exist_ok=True)
os.makedirs(TEX_DIR, exist_ok=True)


# ---------------------------------------------------------------------------
# Common Utilities & Procedural Noise (OpenGL UV convention: row 0 = v=1.0!)
# ---------------------------------------------------------------------------
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def save_jpg(path, arr_u8, quality=82):
    Image.fromarray(arr_u8, mode="RGB").save(
        path, format="JPEG", quality=quality, subsampling=2, optimize=True
    )


def make_uv_grid(w, h):
    # OpenGL / Blender / glTF UV convention: image top (row 0) is v=1.0, bottom is v=0.0!
    u = (np.arange(w, dtype=np.float32) + 0.5) / w
    v = 1.0 - (np.arange(h, dtype=np.float32) + 0.5) / h
    return np.meshgrid(u, v)


def _make_perm(seed=1631):
    rng = np.random.default_rng(seed)
    p = np.arange(256, dtype=np.int32)
    rng.shuffle(p)
    return np.concatenate([p, p])


PERM = _make_perm(1631)


def hash2(ix, iy, salt=13):
    h = PERM[(PERM[(ix + salt) & 255] + (iy & 255)) & 255]
    return h.astype(np.float32) * (1.0 / 255.0)


def noise2_tile(u, v, px, py, salt=0):
    x = u * px
    y = v * py
    ix = np.floor(x).astype(np.int32)
    iy = np.floor(y).astype(np.int32)
    fx = x - ix
    fy = y - iy
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    ix0 = ix % px
    ix1 = (ix + 1) % px
    iy0 = iy % py
    iy1 = (iy + 1) % py
    c00 = hash2(ix0, iy0, salt)
    c10 = hash2(ix1, iy0, salt)
    c01 = hash2(ix0, iy1, salt)
    c11 = hash2(ix1, iy1, salt)
    x0 = c00 + (c10 - c00) * ux
    x1 = c01 + (c11 - c01) * ux
    return x0 + (x1 - x0) * uy


def fbm2_tile(u, v, base_px, base_py, octaves=4, salt=0):
    total = np.zeros_like(u, dtype=np.float32)
    amp = 0.5
    norm = 0.0
    px, py = int(base_px), int(base_py)
    for i in range(octaves):
        total += amp * noise2_tile(u, v, px, py, salt + i * 37)
        norm += amp
        px *= 2
        py *= 2
        amp *= 0.5
    return total / norm


def height_to_normal(ht, strength=6.0):
    # OpenGL tangent-space normal map (+X right, +Y up in UV space = -row in array!)
    gx = (np.roll(ht, -1, axis=1) - np.roll(ht, 1, axis=1)) * 0.5
    gy = (np.roll(ht, 1, axis=0) - np.roll(ht, -1, axis=0)) * 0.5
    nx = -gx * strength
    ny = -gy * strength
    nz = np.ones_like(gx)
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    return np.stack(
        [
            np.clip((nx * inv_l * 0.5 + 0.5) * 255.0, 0, 255),
            np.clip((ny * inv_l * 0.5 + 0.5) * 255.0, 0, 255),
            np.clip((nz * inv_l * 0.5 + 0.5) * 255.0, 0, 255),
        ],
        axis=-1,
    ).astype(np.uint8)


def build_pbr_material(
    name,
    tex_paths,
    emit_strength=0.0,
    normal_strength=1.0,
    rough_mult=1.0,
    metal_mult=1.0,
    base_tint=(1.0, 1.0, 1.0),
    double_sided=False,
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat.use_backface_culling = not double_sided
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (640, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (260, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    t_alb = nt.nodes.new("ShaderNodeTexImage")
    t_alb.location = (-420, 300)
    img_alb = bpy.data.images.load(tex_paths["alb"])
    img_alb.colorspace_settings.name = "sRGB"
    img_alb.pack()
    t_alb.image = img_alb

    if base_tint != (1.0, 1.0, 1.0):
        mix_t = nt.nodes.new("ShaderNodeMix")
        mix_t.data_type = "RGBA"
        mix_t.blend_type = "MULTIPLY"
        mix_t.location = (-60, 280)
        mix_t.inputs["Factor"].default_value = 1.0
        mix_t.inputs["B"].default_value = (*base_tint, 1.0)
        nt.links.new(t_alb.outputs["Color"], mix_t.inputs["A"])
        nt.links.new(mix_t.outputs["Result"], bsdf.inputs["Base Color"])
    else:
        nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    if "orm" in tex_paths:
        t_orm = nt.nodes.new("ShaderNodeTexImage")
        t_orm.location = (-420, 20)
        img_orm = bpy.data.images.load(tex_paths["orm"])
        img_orm.colorspace_settings.name = "Non-Color"
        img_orm.pack()
        t_orm.image = img_orm

        sep = nt.nodes.new("ShaderNodeSeparateColor")
        sep.location = (-120, 40)
        nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])

        if abs(rough_mult - 1.0) > 1e-3:
            mr = nt.nodes.new("ShaderNodeMath")
            mr.operation = "MULTIPLY"
            mr.use_clamp = True
            mr.location = (60, 80)
            mr.inputs[1].default_value = rough_mult
            nt.links.new(sep.outputs["Green"], mr.inputs[0])
            nt.links.new(mr.outputs["Value"], bsdf.inputs["Roughness"])
        else:
            nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])

        if abs(metal_mult - 1.0) > 1e-3:
            mm = nt.nodes.new("ShaderNodeMath")
            mm.operation = "MULTIPLY"
            mm.use_clamp = True
            mm.location = (60, -20)
            mm.inputs[1].default_value = metal_mult
            nt.links.new(sep.outputs["Blue"], mm.inputs[0])
            nt.links.new(mm.outputs["Value"], bsdf.inputs["Metallic"])
        else:
            nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    if "nrm" in tex_paths:
        t_nrm = nt.nodes.new("ShaderNodeTexImage")
        t_nrm.location = (-420, -260)
        img_nrm = bpy.data.images.load(tex_paths["nrm"])
        img_nrm.colorspace_settings.name = "Non-Color"
        img_nrm.pack()
        t_nrm.image = img_nrm

        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (-60, -240)
        nmap.inputs["Strength"].default_value = normal_strength
        nt.links.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if "emi" in tex_paths and emit_strength > 0.0:
        t_emi = nt.nodes.new("ShaderNodeTexImage")
        t_emi.location = (-420, -520)
        img_emi = bpy.data.images.load(tex_paths["emi"])
        img_emi.colorspace_settings.name = "sRGB"
        img_emi.pack()
        t_emi.image = img_emi
        nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emit_strength

    return mat


def build_solid_material(name, base_col, rough=0.55, metal=0.65, emit_col=None, emit_strength=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_col, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if emit_col is not None and emit_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emit_col, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emit_strength
    return mat


def add_box_uvs(bm, uv_layer, scale=0.04):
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


def bm_add_chamfer_box(bm, mat4, sx, sy, sz, bevel_amt=0.0, mat_idx=0):
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    for v in verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    if bevel_amt > 1e-4:
        edges = list({e for v in verts for e in v.link_edges})
        ret_b = bmesh.ops.bevel(
            bm, geom=edges, offset=bevel_amt, segments=1, affect="EDGES", clamp_overlap=True
        )
        verts = list({v for v in verts if v.is_valid} | {v for v in ret_b["verts"] if v.is_valid})
    faces = list({f for v in verts for f in v.link_faces})
    for v in verts:
        v.co = mat4 @ v.co
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
    return faces


def bm_add_frustum_box(bm, mat4, bx0, by0, bx1, by1, h, bevel_amt=0.0, mat_idx=0):
    hx0, hy0 = bx0 * 0.5, by0 * 0.5
    hx1, hy1 = bx1 * 0.5, by1 * 0.5
    pts = [
        (-hx0, -hy0, 0.0), (hx0, -hy0, 0.0), (hx0, hy0, 0.0), (-hx0, hy0, 0.0),
        (-hx1, -hy1, h), (hx1, -hy1, h), (hx1, hy1, h), (-hx1, hy1, h),
    ]
    vs = [bm.verts.new(p) for p in pts]
    fdefs = [
        (0, 3, 2, 1),
        (4, 5, 6, 7),
        (0, 1, 5, 4),
        (1, 2, 6, 5),
        (2, 3, 7, 6),
        (3, 0, 4, 7),
    ]
    faces = [bm.faces.new([vs[i] for i in fd]) for fd in fdefs]
    verts = list(vs)
    if bevel_amt > 1e-4:
        edges = list({e for f in faces for e in f.edges})
        ret_b = bmesh.ops.bevel(
            bm, geom=edges, offset=bevel_amt, segments=1, affect="EDGES", clamp_overlap=True
        )
        verts = list({v for v in verts if v.is_valid} | {v for v in ret_b["verts"] if v.is_valid})
        faces = list({f for v in verts for f in v.link_faces})
    for v in verts:
        v.co = mat4 @ v.co
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
    return faces


def bm_add_cylinder(bm, mat4, r_bot, r_top, h, segs=24, cap_bot=True, cap_top=True, mat_idx=0, smooth=True):
    ring_b = []
    ring_t = []
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        ca, sa = math.cos(a), math.sin(a)
        ring_b.append(bm.verts.new(mat4 @ Vector((r_bot * ca, r_bot * sa, 0.0))))
        ring_t.append(bm.verts.new(mat4 @ Vector((r_top * ca, r_top * sa, h))))
    faces = []
    for i in range(segs):
        ni = (i + 1) % segs
        f = bm.faces.new([ring_b[i], ring_b[ni], ring_t[ni], ring_t[i]])
        f.material_index = mat_idx
        f.smooth = smooth
        faces.append(f)
    if cap_bot and r_bot > 1e-4:
        fb = bm.faces.new(list(reversed(ring_b)))
        fb.material_index = mat_idx
        fb.smooth = False
        faces.append(fb)
    if cap_top and r_top > 1e-4:
        ft = bm.faces.new(ring_t)
        ft.material_index = mat_idx
        ft.smooth = False
        faces.append(ft)
    return faces


def look_at(cam_obj, target_pt):
    direction = Vector(target_pt) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def configure_cycles_render(res_x=1280, res_y=720, samples=48):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.image_settings.file_format = "PNG"
    vt_items = [e.identifier for e in scene.view_settings.bl_rna.properties["view_transform"].enum_items]
    scene.view_settings.view_transform = "AgX" if "AgX" in vt_items else "Filmic"
    scene.view_settings.exposure = 0.0


def export_glb(filepath, objs, image_quality=80):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.export_scene.gltf(
        filepath=filepath,
        use_selection=True,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_image_format="AUTO",
        export_image_quality=image_quality,
        export_normals=True,
        export_tangents=False,
        export_materials="EXPORT",
    )


def count_mesh_stats(objs):
    verts = 0
    tris = 0
    for o in objs:
        if o.type == "MESH":
            verts += len(o.data.vertices)
            tris += sum(len(p.vertices) - 2 for p in o.data.polygons)
    return verts, tris


# ===========================================================================
# ASSET 1: DEATH STAR II (Film Reference: Return of the Jedi / Endor Orbit)
# ===========================================================================
DS2_R = 100.0
# Godot (+X right, +Y up, +Z toward camera): upper-left quadrant
# Blender mapping (bx, by, bz) -> Godot (bx, bz, -by)
DS2_DISH_AXIS_GODOT = Vector((-0.4000, 0.3800, 0.8340)).normalized()
DS2_DISH_AXIS_BL = Vector((DS2_DISH_AXIS_GODOT.x, -DS2_DISH_AXIS_GODOT.z, DS2_DISH_AXIS_GODOT.y)).normalized()
DS2_DISH_HALF_ANG = math.radians(16.2)


def ds2_frame_from_axis(axis_vec):
    z = axis_vec.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(z.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    x = ref.cross(z).normalized()
    y = z.cross(x).normalized()
    m = Matrix((
        (x.x, y.x, z.x, 0.0),
        (x.y, y.y, z.y, 0.0),
        (x.z, y.z, z.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    return m, x, y, z


def generate_ds2_textures():
    t0 = time.time()
    # 1. Outer Completed Shell PBR (2048x2048 equirectangular fine Imperial Aztec paneling!)
    # Matches uploaded_media_1797713662052.jpg: sleek pale cool-steel silver-grey mosaic,
    # hairline fine rectilinear panel strips (NOT chunky waffle squares!), tiny crisp lights!
    W, H = 2048, 2048
    uu, vv = make_uv_grid(W, H)

    # Interlocking multi-scale rectilinear Death Star II panel layers (stretched along latitude/longitude!)
    # Layer A: Wide horizontal armored deck bands (64 x 48)
    c1x = np.floor(uu * 64.0).astype(np.int32)
    c1y = np.floor(vv * 48.0).astype(np.int32)
    h1 = hash2(c1x, c1y, 11)
    h1b = hash2(c1x, c1y, 73)

    # Layer B: Staggered interlocking vertical-offset panels (128 x 64)
    stagger_u = uu + (hash2(c1y, c1y, 17) * 0.0156)
    c2x = np.floor(stagger_u * 128.0).astype(np.int32)
    c2y = np.floor(vv * 64.0).astype(np.int32)
    f2x = (stagger_u * 128.0) - c2x
    f2y = (vv * 64.0) - c2y
    h2 = hash2(c2x, c2y, 29)
    h2b = hash2(c2x, c2y, 97)

    # Layer C: Fine architectural city-plate mosaic (256 x 128)
    c3x = np.floor(uu * 256.0).astype(np.int32)
    c3y = np.floor(vv * 128.0).astype(np.int32)
    f3x = (uu * 256.0) - c3x
    f3y = (vv * 128.0) - c3y
    h3 = hash2(c3x, c3y, 53)

    # Layer D: Ultra-fine micro greeble lines (512 x 256)
    c4x = np.floor(uu * 512.0).astype(np.int32)
    c4y = np.floor(vv * 256.0).astype(np.int32)
    f4x = (uu * 512.0) - c4x
    f4y = (vv * 256.0) - c4y
    h4 = hash2(c4x, c4y, 131)

    # Razor-thin crisp panel hairlines (1-2px wide, authentic film scale, NO blurry waffle trenches!)
    seam2 = ((f2x < 0.045) | (f2y < 0.032)).astype(np.float32) * 0.55
    seam3 = ((f3x < 0.070) | (f3y < 0.055)).astype(np.float32) * 0.40
    seam4 = ((f4x < 0.11) | (f4y < 0.10)).astype(np.float32) * 0.25

    # Subtle weathered macro tonal variation across sectors
    macro_n = fbm2_tile(uu, vv, 12, 12, octaves=4, salt=19)
    # Recessed narrow service trenches running cleanly along select latitude bands
    lat_slot = ((h1b > 0.78) & (f2y > 0.42) & (f2y < 0.54)).astype(np.float32) * 0.45
    seam = np.clip(seam2 + seam3 * 0.7 + seam4 * 0.5 + lat_slot, 0.0, 1.0)

    # Razor-crisp dark equatorial trench slot around v = 0.5
    eq_dist = np.abs(vv - 0.5)
    eq_trench = np.clip(1.0 - (eq_dist - 0.0055) / 0.0035, 0.0, 1.0)

    # Pale cool-steel silver-grey Death Star II armor (matching uploaded_media_1797713662052.jpg!)
    base_val = (
        0.56
        + 0.14 * (h1 - 0.5)
        + 0.14 * (h2 - 0.5)
        + 0.09 * (h3 - 0.5)
        + 0.06 * (h4 - 0.5)
        + 0.09 * (macro_n - 0.5)
        - 0.16 * seam
    )
    base_val = base_val * (1.0 - 0.84 * eq_trench)
    base_val = np.clip(base_val, 0.04, 0.86)

    alb_r = np.clip(base_val * 0.94, 0.0, 1.0)
    alb_g = np.clip(base_val * 0.98, 0.0, 1.0)
    alb_b = np.clip(base_val * 1.06, 0.0, 1.0)

    # Crisp subtle machined panel heightfield (flat panels with sharp hairline steps!)
    ht = (
        0.52
        + 0.14 * h2
        + 0.12 * h3
        + 0.09 * h4
        - 0.22 * seam2
        - 0.15 * seam3
        - 0.10 * seam4
        - 0.20 * lat_slot
        - 0.32 * eq_trench
    )
    ht = np.clip(ht, 0.0, 1.0)

    ao = np.clip(0.94 - 0.28 * seam - 0.55 * eq_trench + 0.06 * h2, 0.22, 1.0)
    rough = np.clip(0.58 + 0.18 * (h1b - 0.5) + 0.14 * (h2b - 0.5) + 0.12 * seam, 0.38, 0.86)
    metal = np.clip(0.52 + 0.18 * (h1 - 0.5) - 0.18 * seam, 0.24, 0.78)

    # Ultra-delicate pinpoint equatorial trench lights + sparse tiny surface city window clusters
    # (Matching the subtle twinkling pinpoints in uploaded_media_1797713662052.jpg!)
    win_col = np.floor(uu * 1024.0).astype(np.int32)
    win_row = np.floor(vv * 512.0).astype(np.int32)
    hw1 = hash2(win_col, win_row, 211)
    hw2 = hash2(win_col // 5, win_row, 177)
    hw_warm = hash2(win_col, win_row, 89)

    eq_win = (
        (eq_dist > 0.0005)
        & (eq_dist < 0.0042)
        & (hw1 > 0.72)
        & (((uu * 1024.0) % 1.0) > 0.35)
        & (((vv * 512.0) % 1.0) > 0.45)
    ).astype(np.float32)

    surf_cluster = (hw2 > 0.90) & (h2 > 0.45) & (eq_dist > 0.014) & (np.abs(vv - 0.5) < 0.38)
    surf_win = (
        surf_cluster
        & (hw1 > 0.84)
        & (((uu * 1024.0) % 1.0) > 0.50)
        & (((vv * 512.0) % 1.0) > 0.62)
    ).astype(np.float32) * 0.65

    warm_k = (hw_warm > 0.55).astype(np.float32)
    light_tot = np.clip(eq_win * 0.95 + surf_win, 0.0, 1.0)
    emi_r = light_tot * (0.80 * (1.0 - warm_k) + 1.00 * warm_k)
    emi_g = light_tot * (0.93 * (1.0 - warm_k) + 0.88 * warm_k)
    emi_b = light_tot * (1.00 * (1.0 - warm_k) + 0.68 * warm_k)

    shell_paths = {
        "alb": os.path.join(TEX_DIR, "ds2_shell_albedo.jpg"),
        "nrm": os.path.join(TEX_DIR, "ds2_shell_normal.jpg"),
        "orm": os.path.join(TEX_DIR, "ds2_shell_orm.jpg"),
        "emi": os.path.join(TEX_DIR, "ds2_shell_emit.jpg"),
    }
    save_jpg(shell_paths["alb"], np.stack([alb_r * 255, alb_g * 255, alb_b * 255], axis=-1).astype(np.uint8), 82)
    save_jpg(shell_paths["nrm"], height_to_normal(ht, strength=4.2), 82)
    save_jpg(shell_paths["orm"], np.stack([ao * 255, rough * 255, metal * 255], axis=-1).astype(np.uint8), 80)
    save_jpg(shell_paths["emi"], np.stack([emi_r * 255, emi_g * 255, emi_b * 255], axis=-1).astype(np.uint8), 82)

    # 2. Concentric Polar Dish PBR (1024x1024: u=angle, v=0 center emitter -> v=1 outer rim!)
    DW, DH = 1024, 1024
    duu, dvv = make_uv_grid(DW, DH)

    r_sec = np.floor(duu * 64.0).astype(np.int32)
    r_ring = np.floor(dvv * 14.0).astype(np.int32)
    f_sec = (duu * 64.0) - r_sec
    f_ring = (dvv * 14.0) - r_ring
    dh1 = hash2(r_sec, r_ring, 43)
    dh2 = hash2(np.floor(duu * 128.0).astype(np.int32), np.floor(dvv * 36.0).astype(np.int32), 71)
    d_noise = noise2_tile(duu, dvv, 64, 32, salt=99)

    maj_spoke = ((duu * 8.0) % 1.0 < 0.020) | ((duu * 8.0) % 1.0 > 0.980)
    ring_seam = ((f_ring < 0.05) | (f_ring > 0.95)).astype(np.float32)
    sec_seam = ((f_sec < 0.045) | (f_sec > 0.955)).astype(np.float32) * 0.55
    d_seam = np.clip(ring_seam + sec_seam + maj_spoke.astype(np.float32) * 0.45, 0.0, 1.0)

    # Authentic pale cool-steel concave dish matching the outer hull brightness!
    # Smooth gradient: recessed inner basin slightly darker, upper terraced walls bright silver-steel!
    bowl_grad = 0.42 + 0.22 * np.clip(dvv, 0.0, 1.0)
    d_val = np.clip(
        bowl_grad + 0.09 * (dh1 - 0.5) + 0.05 * (dh2 - 0.5) + 0.03 * (d_noise - 0.5) - 0.14 * d_seam,
        0.10,
        0.82,
    )
    # Dark emitter core aperture at v < 0.11 (now properly at the CENTER of the dish!)
    core_mask = np.clip((0.12 - dvv) / 0.03, 0.0, 1.0)
    d_val = d_val * (1.0 - 0.62 * core_mask)

    d_ht = np.clip(0.55 + 0.12 * dh1 + 0.07 * dh2 - 0.22 * ring_seam - 0.12 * sec_seam + 0.14 * maj_spoke.astype(np.float32), 0.0, 1.0)
    d_ao = np.clip(0.86 + 0.10 * dvv - 0.26 * d_seam - 0.30 * core_mask, 0.22, 1.0)
    d_rough = np.clip(0.54 + 0.12 * dh1 + 0.12 * d_seam, 0.36, 0.85)
    d_metal = np.clip(0.56 - 0.18 * d_seam + 0.08 * dh1, 0.26, 0.80)

    dish_paths = {
        "alb": os.path.join(TEX_DIR, "ds2_dish_albedo.jpg"),
        "nrm": os.path.join(TEX_DIR, "ds2_dish_normal.jpg"),
        "orm": os.path.join(TEX_DIR, "ds2_dish_orm.jpg"),
    }
    save_jpg(
        dish_paths["alb"],
        np.stack([d_val * 0.94 * 255, d_val * 0.98 * 255, d_val * 1.06 * 255], axis=-1).astype(np.uint8),
        84,
    )
    save_jpg(dish_paths["nrm"], height_to_normal(d_ht, strength=4.5), 84)
    save_jpg(
        dish_paths["orm"],
        np.stack([d_ao * 255, d_rough * 255, d_metal * 255], axis=-1).astype(np.uint8),
        82,
    )

    # 3. Sleek Dark Charcoal-Gunmetal Superstructure PBR (1024x1024, ZERO noisy static dots!)
    SW, SH = 1024, 1024
    suu, svv = make_uv_grid(SW, SH)

    sx1 = np.floor(suu * 24.0).astype(np.int32)
    sy1 = np.floor(svv * 24.0).astype(np.int32)
    sfx1 = (suu * 24.0) - sx1
    sfy1 = (svv * 24.0) - sy1
    sh1 = hash2(sx1, sy1, 31)

    sx2 = np.floor(suu * 96.0).astype(np.int32)
    sy2 = np.floor(svv * 96.0).astype(np.int32)
    sfx2 = (suu * 96.0) - sx2
    sfy2 = (svv * 96.0) - sy2
    sh2 = hash2(sx2, sy2, 83)

    truss_bar = ((sfx1 < 0.09) | (sfx1 > 0.91) | (sfy1 < 0.11) | (sfy1 > 0.89)).astype(np.float32)
    sub_grid = ((sfx2 < 0.14) | (sfy2 < 0.14)).astype(np.float32) * 0.6
    # Deep matte charcoal-black structural steel so unfinished cavities have iconic film contrast!
    s_val = np.clip(0.045 + 0.048 * truss_bar + 0.025 * sh1 + 0.018 * sh2 - 0.022 * sub_grid, 0.018, 0.18)
    s_ht = np.clip(0.32 + 0.42 * truss_bar + 0.12 * sh1 - 0.16 * sub_grid, 0.0, 1.0)
    s_ao = np.clip(0.40 + 0.45 * truss_bar, 0.22, 0.95)
    s_rough = np.clip(0.62 + 0.16 * sh2 - 0.10 * truss_bar, 0.42, 0.88)
    s_metal = np.clip(0.68 - 0.18 * (1.0 - truss_bar), 0.35, 0.86)

    skel_paths = {
        "alb": os.path.join(TEX_DIR, "ds2_skel_albedo.jpg"),
        "nrm": os.path.join(TEX_DIR, "ds2_skel_normal.jpg"),
        "orm": os.path.join(TEX_DIR, "ds2_skel_orm.jpg"),
    }
    save_jpg(
        skel_paths["alb"],
        np.stack([s_val * 0.92 * 255, s_val * 0.96 * 255, s_val * 1.05 * 255], axis=-1).astype(np.uint8),
        82,
    )
    save_jpg(skel_paths["nrm"], height_to_normal(s_ht, strength=5.5), 82)
    save_jpg(
        skel_paths["orm"],
        np.stack([s_ao * 255, s_rough * 255, s_metal * 255], axis=-1).astype(np.uint8),
        80,
    )

    print("Generated DS2 PBR textures (2048+1024+1024) in %.2fs" % (time.time() - t0))
    return shell_paths, dish_paths, skel_paths


def ds2_keep_shell_face(lat_deg, lon_deg, row_idx, col_idx):
    """
    Movie-reference rectilinear horizontal deck-plate staircase cutout mask directly matching
    uploaded_media_1797713662052.jpg:
      - Upper-right deep jagged step-back (lat +44..+84, lon > +10..+32)
      - Mid-upper-right serrated horizontal armor fingers & dark construction slots (lat +10..+44)
      - Equatorial completed peninsula reaching far right (+62..+78)
      - Massive iconic lower-right unfinished bay (lat -76..-10, deep jagged bite back to lon -4..+22!)
      - Iconic lower-front dark unfinished rectangular bays below equator
    """
    rh1 = ((math.sin(row_idx * 12.9898 + 4.1414) * 43758.5453) % 1.0)
    rh2 = ((math.sin(row_idx * 78.233 + 1.717) * 24634.6345) % 1.0)
    rh3 = ((math.sin((row_idx // 2) * 39.346 + 9.13) * 19371.131) % 1.0)
    ch1 = ((math.sin(row_idx * 19.7 + col_idx * 53.1) * 43758.5453) % 1.0)
    strip_h = ((math.sin(row_idx * 31.3 + (col_idx // 3) * 17.9) * 31981.3) % 1.0)
    band_h = ((math.sin((row_idx // 3) * 23.7 + 5.1) * 31981.3) % 1.0)

    # Protect generous circular armor collar around the upper-left Superlaser Dish
    lat_r = math.radians(lat_deg)
    lon_r = math.radians(lon_deg)
    p_dir = Vector((
        math.cos(lat_r) * math.sin(lon_r),
        -math.cos(lat_r) * math.cos(lon_r),
        math.sin(lat_r),
    )).normalized()
    ang_dish = math.acos(max(-1.0, min(1.0, p_dir.dot(DS2_DISH_AXIS_BL))))
    if ang_dish < DS2_DISH_HALF_ANG + math.radians(6.0):
        return True

    # Compute dramatic jagged eastern edge lon_east(lat) matching movie silhouette!
    if lat_deg > 72.0:
        lon_east = 10.0 + 18.0 * rh1 - 10.0 * rh3
    elif lat_deg > 42.0:
        # Upper-right deep jagged step-back (carves out upper-right limb dramatically!)
        t = (lat_deg - 42.0) / 30.0
        lon_east = (34.0 - 24.0 * t) + 20.0 * (rh1 - 0.5) + 14.0 * (rh2 - 0.5)
    elif lat_deg > 10.0:
        # Mid-upper-right armor with cantilevered horizontal peninsulas & deep dark horizontal notches!
        t = (lat_deg - 10.0) / 32.0
        lon_east = (56.0 - 22.0 * t) + 22.0 * (rh1 - 0.45) + 14.0 * (rh3 - 0.5)
    elif lat_deg > -12.0:
        # Equatorial right armor peninsula wrapping cleanly out toward the right limb!
        lon_east = 68.0 + 12.0 * (rh1 - 0.4)
        if abs(lat_deg) < 3.6:
            lon_east = 76.0
    elif lat_deg > -46.0:
        # Iconic massive lower-right unfinished cavern biting deep into the lower hemisphere!
        t = (-12.0 - lat_deg) / 34.0
        lon_east = (44.0 - 38.0 * math.sin(t * math.pi * 0.70)) + 26.0 * (rh1 - 0.5) + 16.0 * (rh2 - 0.5)
    elif lat_deg > -74.0:
        # South-right jagged serrated deck-plate staircase
        t = (-46.0 - lat_deg) / 28.0
        lon_east = (14.0 + 18.0 * t) + 24.0 * (rh1 - 0.5) + 16.0 * (rh3 - 0.5)
    else:
        lon_east = 32.0 + 20.0 * (rh1 - 0.5)

    # Open right & back-right hemisphere (+lon_east .. +154 deg)
    if lon_deg > lon_east and lon_deg < 154.0 + 16.0 * (rh2 - 0.5):
        # Thin cantilevered horizontal armor peninsulas & floating deck strips jutting out right!
        if 12.0 < lat_deg < 54.0 and lon_deg < lon_east + 18.0 and rh2 > 0.72 and strip_h > 0.40:
            return True
        if -58.0 < lat_deg < -16.0 and lon_deg < lon_east + 22.0 and rh2 > 0.76 and strip_h > 0.46:
            return True
        return False

    # Dramatic horizontal unfinished construction slots biting LEFT into the upper-right armor!
    if 8.0 < lat_deg < 66.0 and (lon_east - 28.0) < lon_deg <= lon_east:
        if (rh1 < 0.38 and strip_h < 0.68) or (band_h < 0.28 and lon_deg > lon_east - 18.0):
            return False

    # Iconic dark unfinished construction patchwork on the lower-front & lower-right below equator!
    if -66.0 < lat_deg < -12.0 and -42.0 < lon_deg <= lon_east:
        # Primary lower-front-right dark cavity matching movie reference
        d_cav = math.hypot((lon_deg - 4.0) / 28.0, (lat_deg + 36.0) / 19.0)
        if d_cav < 0.98 + 0.38 * (rh1 - 0.5):
            if strip_h < 0.76 or rh2 < 0.58:
                return False
        # Secondary horizontal unfinished bays across lower-left/lower-center
        elif -48.0 < lon_deg < -4.0 and -56.0 < lat_deg < -16.0:
            if (rh1 < 0.36 and strip_h < 0.54) or (ch1 < 0.14):
                return False

    # Narrow dark rectangular notch cutouts just below the right equatorial trench
    if -13.0 <= lat_deg < -3.0 and 28.0 < lon_deg < lon_east:
        if rh2 < 0.36 and strip_h < 0.58:
            return False

    return True


def build_ds2_shell_and_trench(mat_shell, mat_cut):
    """
    Build the sleek high-res outer completed Death Star II shell:
      - Razor-smooth sphere (NO chunky sticking-out surface bricks!)
      - Crisp narrow recessed equatorial trench (lat = -1.25 .. +1.25 deg)
      - Exact circular vertex-snapped cutout around DS2_Dish
      - Dramatic jagged rectilinear deck-plate staircase unfinished right hemisphere
      - Thick extruded dark armor plate rims along every cutout edge
    """
    # Build sleek high-res outer completed Death Star II shell:
    # 180 x 96 grid -> razor-fine rectilinear horizontal deck-plate staircases!
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    n_lon = 180
    lat_specs = []
    # South pole to south trench lip (-89.2 .. -1.75 deg): 42 bands
    for i in range(43):
        t = i / 42.0
        lat_d = -89.2 + t * (89.2 - 1.75)
        lat_specs.append((lat_d, DS2_R))
    # Razor-crisp narrow recessed equatorial trench (-1.20 .. +1.20 deg, depth 4.6)
    lat_specs.append((-1.20, DS2_R))
    lat_specs.append((-1.14, DS2_R * 0.954))
    lat_specs.append((0.00, DS2_R * 0.952))
    lat_specs.append((1.14, DS2_R * 0.954))
    lat_specs.append((1.20, DS2_R))
    # North trench lip to north pole (+1.75 .. +89.2 deg): 42 bands
    for i in range(43):
        t = i / 42.0
        lat_d = 1.75 + t * (89.2 - 1.75)
        lat_specs.append((lat_d, DS2_R))

    n_lat = len(lat_specs)
    _, dish_u, dish_v, dish_w = ds2_frame_from_axis(DS2_DISH_AXIS_BL)

    grid = []
    for r_i, (lat_d, rad) in enumerate(lat_specs):
        lat_r = math.radians(lat_d)
        cl = math.cos(lat_r)
        sl = math.sin(lat_r)
        row_vs = []
        for c_i in range(n_lon):
            lon_d = -180.0 + (360.0 * c_i / n_lon)
            lon_r = math.radians(lon_d)
            x = cl * math.sin(lon_r) * rad
            y = -cl * math.cos(lon_r) * rad
            z = sl * rad
            row_vs.append(bm.verts.new((x, y, z)))
        grid.append(row_vs)

    # Exact circular vertex snapping around DS2_Dish perimeter for airtight rim seam!
    rim_snap_tol = math.radians(1.65)
    rim_r_outer = DS2_R * math.sin(DS2_DISH_HALF_ANG)
    rim_z_outer = DS2_R * math.cos(DS2_DISH_HALF_ANG)
    for r_i in range(n_lat):
        if abs(lat_specs[r_i][0]) < 2.5:
            continue
        for c_i in range(n_lon):
            v = grid[r_i][c_i]
            p_len = v.co.length
            if p_len < 1e-4:
                continue
            p_n = v.co / p_len
            ang = math.acos(max(-1.0, min(1.0, p_n.dot(dish_w))))
            if abs(ang - DS2_DISH_HALF_ANG) < rim_snap_tol:
                px = p_n.dot(dish_u)
                py = p_n.dot(dish_v)
                plen_t = math.hypot(px, py)
                if plen_t > 1e-5:
                    dir_t = dish_u * (px / plen_t) + dish_v * (py / plen_t)
                    v.co = dish_w * rim_z_outer + dir_t * rim_r_outer

    for r_i in range(n_lat - 1):
        lat_mid = 0.5 * (lat_specs[r_i][0] + lat_specs[r_i + 1][0])
        is_trench_wall = abs(lat_specs[r_i][1] - lat_specs[r_i + 1][1]) > 1.0
        for c_i in range(n_lon):
            nc_i = (c_i + 1) % n_lon
            lon_mid = -180.0 + (360.0 * (c_i + 0.5) / n_lon)
            if not ds2_keep_shell_face(lat_mid, lon_mid, r_i, c_i):
                continue

            v00 = grid[r_i][c_i]
            v10 = grid[r_i][nc_i]
            v11 = grid[r_i + 1][nc_i]
            v01 = grid[r_i + 1][c_i]

            f_center = (v00.co + v10.co + v11.co + v01.co) * 0.25
            ang_c = math.acos(max(-1.0, min(1.0, f_center.normalized().dot(dish_w))))
            if ang_c < DS2_DISH_HALF_ANG - math.radians(0.15):
                continue

            try:
                f = bm.faces.new((v00, v10, v11, v01))
            except ValueError:
                continue
            f.material_index = 0
            f.smooth = not is_trench_wall

            u0 = c_i / float(n_lon)
            u1 = (c_i + 1) / float(n_lon)
            vv0 = (lat_specs[r_i][0] + 90.0) / 180.0
            vv1 = (lat_specs[r_i + 1][0] + 90.0) / 180.0
            for loop, uv in zip(f.loops, [(u0, vv0), (u1, vv0), (u1, vv1), (u0, vv1)]):
                loop[uv_layer].uv = uv

    bm.verts.ensure_lookup_table()
    unused_v = [v for v in bm.verts if len(v.link_faces) == 0]
    if unused_v:
        bmesh.ops.delete(bm, geom=unused_v, context="VERTS")

    # Extrude thick dark hull-plate cut edges inward along all open cutout boundaries
    bm.edges.ensure_lookup_table()
    cut_edges = []
    for e in bm.edges:
        if len(e.link_faces) == 1:
            mid_n = ((e.verts[0].co + e.verts[1].co) * 0.5).normalized()
            if abs(mid_n.z) > 0.996:
                continue
            ang_d = math.acos(max(-1.0, min(1.0, mid_n.dot(dish_w))))
            if abs(ang_d - DS2_DISH_HALF_ANG) < math.radians(2.8):
                continue
            cut_edges.append(e)

    if cut_edges:
        v_inner_map = {}
        for e in cut_edges:
            for v in e.verts:
                if v not in v_inner_map:
                    v_inner_map[v] = bm.verts.new(v.co * 0.974)
        for e in cut_edges:
            f_adj = e.link_faces[0]
            v0, v1 = e.verts[0], e.verts[1]
            ordered = False
            for loop in f_adj.loops:
                if loop.vert == v0 and loop.link_loop_next.vert == v1:
                    ordered = True
                    break
            iv0, iv1 = v_inner_map[v0], v_inner_map[v1]
            try:
                wf = bm.faces.new((v1, v0, iv0, iv1) if ordered else (v0, v1, iv1, iv0))
                wf.material_index = 1
                wf.smooth = False
                for loop in wf.loops:
                    p = loop.vert.co
                    loop[uv_layer].uv = ((p.x + p.y) * 0.015, p.z * 0.015)
            except ValueError:
                pass

    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("DS2_Armor_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat_shell)
    mesh.materials.append(mat_cut)

    obj = bpy.data.objects.new("DS2_Armor", mesh)
    bpy.context.scene.collection.objects.link(obj)
    mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    mod.split_angle = math.radians(34.0)
    return obj


def build_ds2_dish(mat_dish, mat_dish_dark):
    """
    Build the CRITICAL separate child mesh named exactly 'DS2_Dish'.
    Strictly radially symmetric around DS2_DISH_AXIS_BL with object origin at (0,0,0),
    guaranteeing Godot's dish_aabb.get_center().normalized() == DS2_DISH_AXIS_GODOT!
    """
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    dish_m4, _, _, _ = ds2_frame_from_axis(DS2_DISH_AXIS_BL)
    rim_r = DS2_R * math.sin(DS2_DISH_HALF_ANG)
    rim_z = DS2_R * math.cos(DS2_DISH_HALF_ANG)
    bowl_depth = 15.2

    # Smooth terraced concave parabolic bowl profile (v=1.0 outer rim -> v=0.0 center emitter!)
    profile = [
        (1.032, -0.55, 1.00),
        (1.012, 0.36, 0.98),
        (0.986, 0.30, 0.96),
        (0.958, -0.82, 0.92),
        (0.840, -3.40, 0.82),
        (0.822, -4.05, 0.79),
        (0.680, -6.95, 0.66),
        (0.662, -7.55, 0.63),
        (0.515, -10.15, 0.50),
        (0.498, -10.70, 0.47),
        (0.350, -12.60, 0.34),
        (0.332, -13.10, 0.31),
        (0.205, -14.25, 0.20),
        (0.162, -13.90, 0.16),
        (0.116, -14.00, 0.12),
        (0.092, -15.30, 0.07),
        (0.025, -15.55, 0.02),
    ]

    segs = 64
    rings = []
    for rf, dz, v_uv in profile:
        rr = rim_r * rf
        zz = rim_z + dz
        ring = []
        for i in range(segs):
            a = 2.0 * math.pi * i / segs
            ring.append(bm.verts.new(dish_m4 @ Vector((rr * math.cos(a), rr * math.sin(a), zz))))
        rings.append((ring, v_uv))

    for k in range(len(rings) - 1):
        r0, v0 = rings[k]
        r1, v1 = rings[k + 1]
        is_step = abs(profile[k][0] - profile[k + 1][0]) < 0.032
        mat_i = 1 if k >= len(rings) - 3 else 0
        for i in range(segs):
            ni = (i + 1) % segs
            f = bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
            f.material_index = mat_i
            f.smooth = not is_step
            u0 = i / float(segs)
            u1 = (i + 1) / float(segs)
            for loop, uv in zip(f.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                loop[uv_layer].uv = uv

    c_vert = bm.verts.new(dish_m4 @ Vector((0.0, 0.0, rim_z - 15.60)))
    inner_r, _ = rings[-1]
    for i in range(segs):
        ni = (i + 1) % segs
        f = bm.faces.new((inner_r[i], inner_r[ni], c_vert))
        f.material_index = 1
        f.smooth = False
        for loop in f.loops:
            loop[uv_layer].uv = (0.5, 0.02)

    # 8 Sleek strictly symmetric low-profile radial emitter ribs & subtle rim emitter nodes
    for i in range(8):
        a = 2.0 * math.pi * i / 8.0
        m_ang = dish_m4 @ Matrix.Rotation(a, 4, "Z")
        for s_idx in range(4):
            rf0 = 0.20 + s_idx * 0.190
            rf1 = rf0 + 0.185
            rf_m = 0.5 * (rf0 + rf1)
            z0 = rim_z - bowl_depth * (1.0 - rf0 * rf0) * 0.94
            z1 = rim_z - bowl_depth * (1.0 - rf1 * rf1) * 0.94
            r0_v = rim_r * rf0
            r1_v = rim_r * rf1
            seg_len = math.hypot(r1_v - r0_v, z1 - z0)
            tilt = math.atan2(z1 - z0, r1_v - r0_v)
            m_rib = (
                m_ang
                @ Matrix.Translation((0.5 * (r0_v + r1_v), 0.0, 0.5 * (z0 + z1) + 0.10))
                @ Matrix.Rotation(-tilt, 4, "Y")
            )
            rfaces = bm_add_chamfer_box(bm, m_rib, seg_len * 1.02, 0.45, 0.30, bevel_amt=0.0, mat_idx=0)
            for rf_f in rfaces:
                for loop in rf_f.loops:
                    loop[uv_layer].uv = (i / 8.0, rf_m)

        m_node = m_ang @ Matrix.Translation((rim_r * 0.92, 0.0, rim_z - 1.35)) @ Matrix.Rotation(math.radians(-22.0), 4, "Y")
        nfaces = bm_add_chamfer_box(bm, m_node, 1.85, 1.15, 0.95, bevel_amt=0.10, mat_idx=1)
        for nf in nfaces:
            for loop in nf.loops:
                loop[uv_layer].uv = (i / 8.0, 0.90)

    bmesh.ops.triangulate(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("DS2_Dish_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat_dish)
    mesh.materials.append(mat_dish_dark)

    obj = bpy.data.objects.new("DS2_Dish", mesh)
    bpy.context.scene.collection.objects.link(obj)
    mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    mod.split_angle = math.radians(36.0)
    return obj


def build_ds2_superstructure(mat_skel):
    """
    Build dense dark-gunmetal internal unfinished superstructure scaffolding visible inside
    the jagged right, upper-right, and lower-right bays:
      - Deep matte dark inner core sphere (r=48) + vertical reactor tower shaft
      - 30 dense concentric notched & jagged horizontal deck slab discs (r=0.45..0.992)
      - Cantilevered serrated outer horizontal girder needle spines on the right limb
      - 18 curved meridional vertical structural frame ribs creating intricate 3D waffle bays
    """
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    rng = random.Random(4207)

    # 1. Deep Dark Inner Core Sphere (r=72 keeps inner open cavities solid black-shadowed
    # superstructure like the movie, so blue sky only breaks through at outer serrated right limb!)
    ret_c = bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=18, radius=72.0)
    for v in ret_c["verts"]:
        for f in v.link_faces:
            f.material_index = 0
            f.smooth = True

    bm_add_cylinder(bm, Matrix.Translation((0.0, 0.0, -82.0)), 18.0, 18.0, 164.0, segs=24, mat_idx=0, smooth=False)
    bm_add_cylinder(bm, Matrix.Translation((0.0, 0.0, -10.0)), 78.0, 78.0, 20.0, segs=36, mat_idx=0, smooth=False)

    # 2. 34 Dense Concentric Horizontal Notched Deck Slab Discs (z = -86 .. +84)
    n_decks = 34
    for d_i in range(n_decks):
        t = d_i / float(n_decks - 1)
        z_d = -86.0 + t * 170.0
        r_sphere_at_z = math.sqrt(max(80.0, DS2_R * DS2_R - z_d * z_d))
        r_in = max(22.0, min(68.0, r_sphere_at_z * 0.62))
        slab_h = 0.85 if (d_i % 3 != 0) else 1.45

        lon_start_deg = -48.0 if z_d < -10.0 else -6.0
        lon_end_deg = 156.0
        n_arc = 26 if z_d < -10.0 else 20

        for s_i in range(n_arc):
            a0_d = lon_start_deg + (lon_end_deg - lon_start_deg) * (s_i / float(n_arc))
            a1_d = lon_start_deg + (lon_end_deg - lon_start_deg) * ((s_i + 1) / float(n_arc))
            h_gap = ((math.sin(d_i * 17.3 + s_i * 41.7) * 43758.5453) % 1.0)
            if h_gap < 0.14 and a0_d > 26.0:
                continue

            h_rad = ((math.sin(d_i * 29.1 + s_i * 13.7) * 29413.11) % 1.0)
            # Outer jagged deck radius reaches 0.76..0.994 of sphere radius -> serrated silhouette!
            r_out = r_sphere_at_z * (0.76 + 0.234 * h_rad)
            if r_out <= r_in + 3.5:
                continue

            a0 = math.radians(a0_d)
            a1 = math.radians(a1_d)
            pts_b = [
                Vector((r_in * math.sin(a0), -r_in * math.cos(a0), z_d - slab_h * 0.5)),
                Vector((r_out * math.sin(a0), -r_out * math.cos(a0), z_d - slab_h * 0.5)),
                Vector((r_out * math.sin(a1), -r_out * math.cos(a1), z_d - slab_h * 0.5)),
                Vector((r_in * math.sin(a1), -r_in * math.cos(a1), z_d - slab_h * 0.5)),
            ]
            pts_t = [Vector((p.x, p.y, z_d + slab_h * 0.5)) for p in pts_b]
            vb = [bm.verts.new(p) for p in pts_b]
            vt = [bm.verts.new(p) for p in pts_t]
            for f in (
                bm.faces.new((vb[0], vb[3], vb[2], vb[1])),
                bm.faces.new((vt[0], vt[1], vt[2], vt[3])),
                bm.faces.new((vb[1], vb[2], vt[2], vt[1])),
                bm.faces.new((vb[0], vb[1], vt[1], vt[0])),
                bm.faces.new((vb[2], vb[3], vt[3], vt[2])),
            ):
                f.material_index = 0
                f.smooth = False

            # Dramatic serrated horizontal construction girder needles jutting out along the right limb!
            if 28.0 < a0_d < 120.0 and h_rad > 0.54 and (abs(z_d) > 10.0):
                a_mid = 0.5 * (a0 + a1)
                r_tip = r_sphere_at_z * (0.95 + 0.048 * h_gap)
                r_base = r_sphere_at_z * 0.64
                beam_len = r_tip - r_base
                r_mid = 0.5 * (r_tip + r_base)
                dir_r = Vector((math.sin(a_mid), -math.cos(a_mid), 0.0))
                tx = Vector((math.cos(a_mid), math.sin(a_mid), 0.0))
                up = Vector((0.0, 0.0, 1.0))
                pos = dir_r * r_mid + Vector((0.0, 0.0, z_d))
                m_beam = Matrix((
                    (dir_r.x, tx.x, up.x, pos.x),
                    (dir_r.y, tx.y, up.y, pos.y),
                    (dir_r.z, tx.z, up.z, pos.z),
                    (0.0, 0.0, 0.0, 1.0),
                ))
                bm_add_chamfer_box(bm, m_beam, beam_len, rng.uniform(0.7, 1.4), rng.uniform(0.55, 1.05), mat_idx=0)

    # 3. 16 Curved Meridional Vertical Frame Ribs creating deep architectural bays
    rib_lons = [-26, -12, 2, 14, 24, 34, 44, 54, 64, 74, 84, 94, 106, 118, 130, 142]
    for r_idx, lon_d in enumerate(rib_lons):
        lon_r = math.radians(lon_d)
        r_rib = DS2_R * (0.85 + 0.09 * ((r_idx * 7) % 3) / 2.0)
        lat_min = -78.0
        lat_max = 78.0 if lon_d > 4.0 else -8.0
        n_seg = 14 if lat_max > 0 else 7
        for k in range(n_seg):
            la0 = math.radians(lat_min + (lat_max - lat_min) * (k / float(n_seg)))
            la1 = math.radians(lat_min + (lat_max - lat_min) * ((k + 1) / float(n_seg)))
            p0 = Vector((math.cos(la0) * math.sin(lon_r), -math.cos(la0) * math.cos(lon_r), math.sin(la0))) * r_rib
            p1 = Vector((math.cos(la1) * math.sin(lon_r), -math.cos(la1) * math.cos(lon_r), math.sin(la1))) * r_rib
            diff = p1 - p0
            seg_l = diff.length
            if seg_l < 0.5:
                continue
            d_v = diff / seg_l
            mid = (p0 + p1) * 0.5
            rad_v = mid.normalized()
            side_v = d_v.cross(rad_v).normalized()
            rad_v = side_v.cross(d_v).normalized()
            m_r = Matrix((
                (side_v.x, rad_v.x, d_v.x, mid.x),
                (side_v.y, rad_v.y, d_v.y, mid.y),
                (side_v.z, rad_v.z, d_v.z, mid.z),
                (0.0, 0.0, 0.0, 1.0),
            ))
            bm_add_chamfer_box(bm, m_r, 1.35, 5.4, seg_l * 1.04, mat_idx=0)

    add_box_uvs(bm, uv_layer, scale=0.018)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("DS2_Superstructure_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat_skel)

    obj = bpy.data.objects.new("DS2_Superstructure", mesh)
    bpy.context.scene.collection.objects.link(obj)
    mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    mod.split_angle = math.radians(38.0)
    return obj


def render_ds2_closeup(objs):
    configure_cycles_render(res_x=1280, res_y=720, samples=48)
    scene = bpy.context.scene
    scene.view_settings.exposure = 0.05

    world = bpy.data.worlds.new("DS2SpaceWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.002, 0.004, 0.009, 1.0)
    bg.inputs["Strength"].default_value = 0.14
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    temp_objs = []

    # Render-only sunlit blue Endor curved planet horizon on right/lower-right matching photo!
    bm_e = bmesh.new()
    bmesh.ops.create_uvsphere(bm_e, u_segments=48, v_segments=24, radius=540.0)
    m_e = bpy.data.meshes.new("TmpEndorBackdrop")
    bm_e.to_mesh(m_e)
    bm_e.free()
    mat_e = build_solid_material(
        "TmpMatEndor", (0.14, 0.44, 0.78), rough=0.8, metal=0.0, emit_col=(0.20, 0.56, 0.92), emit_strength=1.55
    )
    m_e.materials.append(mat_e)
    o_e = bpy.data.objects.new("TmpEndorBackdrop", m_e)
    o_e.location = Vector((230.0, 620.0, -470.0))
    scene.collection.objects.link(o_e)
    temp_objs.append(o_e)

    # Film-accurate key sunlight from upper-right-front
    sun_d = bpy.data.lights.new("EndorSunKey", type="SUN")
    sun_d.energy = 6.2
    sun_d.color = (1.0, 0.98, 0.96)
    sun_d.angle = math.radians(0.50)
    sun_o = bpy.data.objects.new("EndorSunKey", sun_d)
    scene.collection.objects.link(sun_o)
    sun_dir = Vector((-0.66, 0.62, -0.42)).normalized()
    sun_o.rotation_euler = sun_dir.to_track_quat("-Z", "Y").to_euler()
    temp_objs.append(sun_o)

    # Subtle blue Endor planet bounce on lower-right
    rim_d = bpy.data.lights.new("EndorPlanetBounce", type="SUN")
    rim_d.energy = 0.48
    rim_d.color = (0.36, 0.68, 1.0)
    rim_o = bpy.data.objects.new("EndorPlanetBounce", rim_d)
    scene.collection.objects.link(rim_o)
    rim_dir = Vector((-0.55, -0.45, 0.70)).normalized()
    rim_o.rotation_euler = rim_dir.to_track_quat("-Z", "Y").to_euler()
    temp_objs.append(rim_o)

    # Full-sphere hero framing matching uploaded_media_1797713662052.jpg with full polar margin!
    cam_d = bpy.data.cameras.new("DS2Cam")
    cam_d.lens = 50.0
    cam_d.clip_start = 1.0
    cam_d.clip_end = 5000.0
    cam_o = bpy.data.objects.new("DS2Cam", cam_d)
    scene.collection.objects.link(cam_o)
    cam_o.location = Vector((-12.0, -510.0, -34.0))
    look_at(cam_o, (24.0, 0.0, 0.0))
    scene.camera = cam_o
    temp_objs.append(cam_o)

    out_png = os.path.join(RENDER_DIR, "ds2_closeup.png")
    scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)
    print("Rendered DS2 audit:", out_png)

    for to in temp_objs:
        bpy.data.objects.remove(to, do_unlink=True)


def build_asset_ds2():
    t0 = time.time()
    clear_scene()
    shell_tex, dish_tex, skel_tex = generate_ds2_textures()

    mat_shell = build_pbr_material("Mat_DS2_Armor", shell_tex, emit_strength=1.8, normal_strength=0.72)
    mat_dish = build_pbr_material("Mat_DS2_Dish", dish_tex, emit_strength=0.0, normal_strength=0.78)
    mat_dish_dark = build_solid_material("Mat_DS2_DishDark", (0.08, 0.09, 0.11), rough=0.62, metal=0.68)
    mat_skel = build_pbr_material("Mat_DS2_Superstructure", skel_tex, emit_strength=0.0, normal_strength=1.05)

    obj_armor = build_ds2_shell_and_trench(mat_shell, mat_skel)
    obj_dish = build_ds2_dish(mat_dish, mat_dish_dark)
    obj_skel = build_ds2_superstructure(mat_skel)
    objs = [obj_armor, obj_dish, obj_skel]

    for o in objs:
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        for m in list(o.modifiers):
            bpy.ops.object.modifier_apply(modifier=m.name)

    xs = [v.co.x for v in obj_dish.data.vertices]
    ys = [v.co.y for v in obj_dish.data.vertices]
    zs = [v.co.z for v in obj_dish.data.vertices]
    g_min = Vector((min(xs), min(zs), -max(ys)))
    g_max = Vector((max(xs), max(zs), -min(ys)))
    g_center = (g_min + g_max) * 0.5
    g_size = g_max - g_min
    g_axis = g_center.normalized()
    print(
        "DS2_Dish Godot AABB center=(%.4f, %.4f, %.4f) axis=(%.4f, %.4f, %.4f) size=(%.2f, %.2f, %.2f) target_axis=(%.4f, %.4f, %.4f)"
        % (
            g_center.x, g_center.y, g_center.z,
            g_axis.x, g_axis.y, g_axis.z,
            g_size.x, g_size.y, g_size.z,
            DS2_DISH_AXIS_GODOT.x, DS2_DISH_AXIS_GODOT.y, DS2_DISH_AXIS_GODOT.z,
        )
    )

    render_ds2_closeup(objs)

    out_glb = os.path.join(ENV_DIR, "death_star_ii_film.glb")
    export_glb(out_glb, objs, image_quality=80)
    verts, tris = count_mesh_stats(objs)
    sz_mb = os.path.getsize(out_glb) / (1024.0 * 1024.0)
    print(
        "EXPORTED DS2: %s | %.2f MB | verts=%d | tris=%d | %.1fs"
        % (out_glb, sz_mb, verts, tris, time.time() - t0)
    )
    assert tris <= 45000, "DS2 exceeds 45k tris: %d" % tris


# ===========================================================================
# ASSET 2: STARKILLER BASE THERMAL OSCILLATOR & ARMORED TRENCH FLANK
# Grounded at Godot y=0 (Blender z=0), ~240m wide x 150m deep x 95m tall
# ===========================================================================
def generate_oscillator_textures():
    t0 = time.time()
    W, H = 1024, 1024
    uu, vv = make_uv_grid(W, H)

    # 1. Sleek Authentic First Order Charcoal-Slate Durasteel Armored Panels
    # (Clean monumental armor panels, NO busy brick wallpaper red stripes!)
    cx1 = np.floor(uu * 10.0).astype(np.int32)
    cy1 = np.floor(vv * 10.0).astype(np.int32)
    fx1 = (uu * 10.0) - cx1
    fy1 = (vv * 10.0) - cy1
    h1 = hash2(cx1, cy1, 17)
    h1b = hash2(cx1, cy1, 79)

    cx2 = np.floor(uu * 30.0).astype(np.int32)
    cy2 = np.floor(vv * 30.0).astype(np.int32)
    fx2 = (uu * 30.0) - cx2
    fy2 = (vv * 30.0) - cy2
    h2 = hash2(cx2, cy2, 41)

    seam1 = ((fx1 < 0.020) | (fx1 > 0.980) | (fy1 < 0.020) | (fy1 > 0.980)).astype(np.float32)
    seam2 = ((fx2 < 0.036) | (fy2 < 0.036)).astype(np.float32) * 0.48
    seam = np.clip(seam1 + seam2, 0.0, 1.0)

    streak = fbm2_tile(uu, vv, 24, 6, octaves=4, salt=55)
    grain = noise2_tile(uu, vv, 128, 128, salt=91)

    # Sleek First Order charcoal-gunmetal steel with subtle cold blue cast
    base = 0.135 + 0.055 * h1 + 0.025 * h2 + 0.032 * (streak - 0.5) + 0.018 * grain - 0.068 * seam
    frost_seam = np.clip(seam1 * (0.40 + 0.60 * streak) * (h1b > 0.58).astype(np.float32), 0.0, 1.0)

    alb_r = np.clip(base * 0.90 + frost_seam * 0.22, 0.02, 0.65)
    alb_g = np.clip(base * 0.97 + frost_seam * 0.26, 0.02, 0.70)
    alb_b = np.clip(base * 1.10 + frost_seam * 0.34, 0.03, 0.78)

    ht = np.clip(0.56 + 0.14 * h1 + 0.07 * h2 - 0.26 * seam1 - 0.12 * seam2 + 0.04 * grain, 0.0, 1.0)
    ao = np.clip(0.90 - 0.34 * seam + 0.05 * h1, 0.38, 1.0)
    rough = np.clip(0.40 + 0.15 * h1b + 0.15 * seam + 0.07 * grain, 0.28, 0.80)
    metal = np.clip(0.78 - 0.22 * seam - 0.32 * frost_seam + 0.06 * h1, 0.24, 0.90)

    # Very restrained crisp cool-white First Order slit viewports (only ~8% of panels!)
    win_band = ((fy1 > 0.47) & (fy1 < 0.51) & (h1b > 0.86)).astype(np.float32)
    mull = (((uu * 160.0) % 1.0) > 0.36).astype(np.float32)
    wpick = (hash2(np.floor(uu * 160.0).astype(np.int32), cy1, 67) > 0.45).astype(np.float32)
    win = win_band * mull * wpick * (1.0 - seam)

    emi_r = win * 0.78
    emi_g = win * 0.90
    emi_b = win * 1.00

    armor_paths = {
        "alb": os.path.join(TEX_DIR, "osc_armor_albedo.jpg"),
        "nrm": os.path.join(TEX_DIR, "osc_armor_normal.jpg"),
        "orm": os.path.join(TEX_DIR, "osc_armor_orm.jpg"),
        "emi": os.path.join(TEX_DIR, "osc_armor_emit.jpg"),
    }
    save_jpg(armor_paths["alb"], np.stack([alb_r * 255, alb_g * 255, alb_b * 255], axis=-1).astype(np.uint8), 85)
    save_jpg(armor_paths["nrm"], height_to_normal(ht, strength=6.5), 85)
    save_jpg(armor_paths["orm"], np.stack([ao * 255, rough * 255, metal * 255], axis=-1).astype(np.uint8), 82)
    save_jpg(armor_paths["emi"], np.stack([emi_r * 255, emi_g * 255, emi_b * 255], axis=-1).astype(np.uint8), 82)

    # 2. Clean Heavy Snow-Crusted Upward-Sloped Armor (cohesive white snow blanket with faint frost ridges)
    snow_n = fbm2_tile(uu, vv, 6, 6, octaves=5, salt=107)
    snow_fine = noise2_tile(uu, vv, 96, 96, salt=137)
    snow_mask = np.clip((snow_n - 0.14) / 0.24 + 0.18 * seam, 0.55, 1.0)
    snow_mask = snow_mask * snow_mask * (3.0 - 2.0 * snow_mask)
    s_alb_r = alb_r * (1.0 - snow_mask) + (0.85 + 0.10 * snow_n + 0.03 * snow_fine) * snow_mask
    s_alb_g = alb_g * (1.0 - snow_mask) + (0.90 + 0.08 * snow_n + 0.02 * snow_fine) * snow_mask
    s_alb_b = alb_b * (1.0 - snow_mask) + (0.97 + 0.03 * snow_n) * snow_mask
    s_ht = ht * (1.0 - snow_mask * 0.72) + (0.66 + 0.26 * snow_n) * (snow_mask * 0.72)
    s_rough = rough * (1.0 - snow_mask) + (0.54 + 0.18 * (1.0 - snow_fine)) * snow_mask
    s_metal = metal * (1.0 - snow_mask)

    snow_armor_paths = {
        "alb": os.path.join(TEX_DIR, "osc_snow_armor_albedo.jpg"),
        "nrm": os.path.join(TEX_DIR, "osc_snow_armor_normal.jpg"),
        "orm": os.path.join(TEX_DIR, "osc_snow_armor_orm.jpg"),
    }
    save_jpg(snow_armor_paths["alb"], np.stack([s_alb_r * 255, s_alb_g * 255, s_alb_b * 255], axis=-1).astype(np.uint8), 84)
    save_jpg(snow_armor_paths["nrm"], height_to_normal(s_ht, strength=5.0), 84)
    save_jpg(snow_armor_paths["orm"], np.stack([ao * 255, s_rough * 255, s_metal * 255], axis=-1).astype(np.uint8), 82)

    # 3. Pure Sculpted Alpine Snow Drift Crust PBR (512x512)
    SW = 512
    suu, svv = make_uv_grid(SW, SW)
    drift = fbm2_tile(suu, svv, 6, 12, octaves=5, salt=211)
    sparkle = noise2_tile(suu, svv, 128, 128, salt=241)
    sn_r = np.clip(0.86 + 0.11 * drift + 0.03 * sparkle, 0.0, 1.0)
    sn_g = np.clip(0.91 + 0.07 * drift + 0.02 * sparkle, 0.0, 1.0)
    sn_b = np.clip(0.97 + 0.03 * drift, 0.0, 1.0)
    sn_rough = np.clip(0.48 + 0.22 * (1.0 - sparkle) - 0.12 * (sparkle > 0.85).astype(np.float32), 0.26, 0.76)
    sn_ao = np.clip(0.86 + 0.14 * drift, 0.68, 1.0)
    sn_met = np.zeros_like(sn_ao)

    snow_paths = {
        "alb": os.path.join(TEX_DIR, "osc_snow_albedo.jpg"),
        "nrm": os.path.join(TEX_DIR, "osc_snow_normal.jpg"),
        "orm": os.path.join(TEX_DIR, "osc_snow_orm.jpg"),
    }
    save_jpg(snow_paths["alb"], np.stack([sn_r * 255, sn_g * 255, sn_b * 255], axis=-1).astype(np.uint8), 85)
    save_jpg(snow_paths["nrm"], height_to_normal(drift, strength=4.5), 84)
    save_jpg(snow_paths["orm"], np.stack([sn_ao * 255, sn_rough * 255, sn_met * 255], axis=-1).astype(np.uint8), 82)

    # 4. Fiery Deep Crimson-Orange Thermal Plasma Radiator Core PBR (512x512)
    coil_y = 0.5 + 0.5 * np.sin(svv * 2.0 * math.pi * 12.0)
    heat_n = fbm2_tile(suu, svv, 8, 8, octaves=4, salt=313)
    rib_x = (((suu * 10.0) % 1.0) < 0.08).astype(np.float32)
    heat = np.clip((0.52 + 0.36 * coil_y + 0.20 * (heat_n - 0.5)) * (1.0 - 0.60 * rib_x), 0.14, 1.0)
    # Deep ominous Starkiller Base crimson-red-orange core (never washed-out pastel yellow!)
    rad_r = np.clip(0.76 + 0.24 * heat, 0.0, 1.0)
    rad_g = np.clip(0.02 + 0.20 * (heat ** 2.1), 0.0, 1.0)
    rad_b = np.clip(0.002 + 0.022 * (heat ** 3.0), 0.0, 1.0)
    rad_rough = np.full_like(rad_r, 0.24)
    rad_met = np.full_like(rad_r, 0.08)
    rad_ao = np.ones_like(rad_r)

    rad_paths = {
        "alb": os.path.join(TEX_DIR, "osc_radiator_albedo.jpg"),
        "nrm": os.path.join(TEX_DIR, "osc_radiator_normal.jpg"),
        "orm": os.path.join(TEX_DIR, "osc_radiator_orm.jpg"),
        "emi": os.path.join(TEX_DIR, "osc_radiator_emit.jpg"),
    }
    rad_rgb = np.stack([rad_r * 255, rad_g * 255, rad_b * 255], axis=-1).astype(np.uint8)
    save_jpg(rad_paths["alb"], rad_rgb, 86)
    save_jpg(rad_paths["emi"], rad_rgb, 86)
    save_jpg(rad_paths["nrm"], height_to_normal(coil_y * (1.0 - rib_x), strength=5.0), 82)
    save_jpg(rad_paths["orm"], np.stack([rad_ao * 255, rad_rough * 255, rad_met * 255], axis=-1).astype(np.uint8), 80)

    print("Generated Oscillator PBR textures in %.2fs" % (time.time() - t0))
    return armor_paths, snow_armor_paths, snow_paths, rad_paths


def bm_add_radiator_louver_bay(bm, mat4, width, height, depth=3.8, n_slats=8, mat_armor=0, mat_glow=3):
    """
    Build a PROUD-MOUNTED 3D recessed Thermal Radiator Louver Grille housing!
    Local frame:
      - Origin (0,0,0) sits flush on the bunker outer wall surface!
      - -Y is OUTWARD toward viewer/trench!
      - +Y goes into the bunker wall behind!
      - The incandescent crimson-orange plasma core sits at y = -0.55 (CLEANLY IN FRONT OF wall -> NEVER buried!).
      - Heavy beveled armored shroud casing extends outward to y = -depth (-3.8m) and anchors cleanly +2.5m back into wall!
      - Open-angled dark armor louver slats sit at y = -depth * 0.72, framing blazing crimson plasma slots!
    """
    fw = 1.65
    shroud_d = depth + 2.4
    shroud_yc = -depth * 0.5 + 1.2

    # Heavy beveled armored outer shroud hood (top, bottom, left, right)
    bm_add_chamfer_box(bm, mat4 @ Matrix.Translation((0.0, shroud_yc, height * 0.5 + fw * 0.45)), width + fw * 2.0, shroud_d, fw, bevel_amt=0.26, mat_idx=mat_armor)
    bm_add_chamfer_box(bm, mat4 @ Matrix.Translation((0.0, shroud_yc, -height * 0.5 - fw * 0.45)), width + fw * 2.0, shroud_d, fw, bevel_amt=0.26, mat_idx=mat_armor)
    bm_add_chamfer_box(bm, mat4 @ Matrix.Translation((-width * 0.5 - fw * 0.45, shroud_yc, 0.0)), fw, shroud_d, height, bevel_amt=0.26, mat_idx=mat_armor)
    bm_add_chamfer_box(bm, mat4 @ Matrix.Translation((width * 0.5 + fw * 0.45, shroud_yc, 0.0)), fw, shroud_d, height, bevel_amt=0.26, mat_idx=mat_armor)

    # Blazing crimson-orange thermal plasma core plane (proud of wall at y = -0.65!)
    bm_add_chamfer_box(bm, mat4 @ Matrix.Translation((0.0, -0.65, 0.0)), width * 0.99, 0.70, height * 0.99, bevel_amt=0.0, mat_idx=mat_glow)

    # Vertical heavy structural baffle dividers standing between core and front edge
    n_ribs = max(1, int(width / 10.0))
    for r_i in range(n_ribs):
        rx = -width * 0.5 + width * ((r_i + 1) / float(n_ribs + 1))
        bm_add_chamfer_box(bm, mat4 @ Matrix.Translation((rx, -depth * 0.55, 0.0)), 0.72, depth * 0.80, height * 0.98, bevel_amt=0.08, mat_idx=mat_armor)

    # Open-angled horizontal dark-durasteel armor louver slats (heavier sculpted depth over glowing red core!)
    step_z = height / float(n_slats + 1)
    for s_i in range(n_slats):
        sz = -height * 0.5 + step_z * (s_i + 1)
        m_slat = (
            mat4
            @ Matrix.Translation((0.0, -depth * 0.68, sz))
            @ Matrix.Rotation(math.radians(-10.0), 4, "X")
        )
        bm_add_chamfer_box(bm, m_slat, width * 0.99, depth * 0.56, max(0.42, step_z * 0.28), bevel_amt=0.06, mat_idx=mat_armor)


def bm_add_blast_door(bm, mat4, width=11.0, height=13.5, mat_armor=0, mat_glow=3):
    # Proud-mounted chamfered First Order armored blast door embrasure (-Y outward, 0 = wall face!)
    bm_add_chamfer_box(bm, mat4 @ Matrix.Translation((-width * 0.54, -1.2, 0.0)), 2.0, 4.4, height + 1.6, bevel_amt=0.26, mat_idx=mat_armor)
    bm_add_chamfer_box(bm, mat4 @ Matrix.Translation((width * 0.54, -1.2, 0.0)), 2.0, 4.4, height + 1.6, bevel_amt=0.26, mat_idx=mat_armor)
    bm_add_chamfer_box(bm, mat4 @ Matrix.Translation((0.0, -1.3, height * 0.52)), width + 3.6, 4.8, 2.4, bevel_amt=0.32, mat_idx=mat_armor)
    # Recessed twin heavy armored door leaves proud of wall at y = -0.8
    bm_add_chamfer_box(bm, mat4 @ Matrix.Translation((-width * 0.24, -0.75, 0.0)), width * 0.45, 1.2, height * 0.94, bevel_amt=0.14, mat_idx=mat_armor)
    bm_add_chamfer_box(bm, mat4 @ Matrix.Translation((width * 0.24, -0.75, 0.0)), width * 0.45, 1.2, height * 0.94, bevel_amt=0.14, mat_idx=mat_armor)
    # Crisp glowing crimson blast-door header warning slit
    bm_add_chamfer_box(bm, mat4 @ Matrix.Translation((0.0, -3.72, height * 0.52)), width * 0.60, 0.35, 0.55, bevel_amt=0.0, mat_idx=mat_glow)


def bm_add_turbolaser_turret(bm, mat4, scale=1.0, mat_armor=0):
    bm_add_cylinder(bm, mat4, 5.4 * scale, 4.5 * scale, 2.8 * scale, segs=8, mat_idx=mat_armor, smooth=False)
    bm_add_frustum_box(
        bm, mat4 @ Matrix.Translation((0.0, 0.0, 2.5 * scale)),
        6.8 * scale, 7.6 * scale, 4.8 * scale, 5.2 * scale, 4.0 * scale, bevel_amt=0.38 * scale, mat_idx=mat_armor
    )
    for sx in (-1.3 * scale, 1.3 * scale):
        m_gun = (
            mat4
            @ Matrix.Translation((sx, -2.8 * scale, 4.7 * scale))
            @ Matrix.Rotation(math.radians(72.0), 4, "X")
        )
        bm_add_cylinder(bm, m_gun, 0.55 * scale, 0.30 * scale, 8.8 * scale, segs=12, mat_idx=mat_armor, smooth=True)
        bm_add_cylinder(bm, m_gun @ Matrix.Translation((0.0, 0.0, 7.4 * scale)), 0.44 * scale, 0.40 * scale, 1.6 * scale, segs=12, mat_idx=mat_armor, smooth=True)


def bm_add_radar_mast(bm, mat4, height=18.0, mat_armor=0, mat_glow=3):
    bm_add_frustum_box(bm, mat4, 5.8, 5.8, 3.2, 3.2, height * 0.28, bevel_amt=0.28, mat_idx=mat_armor)
    bm_add_frustum_box(bm, mat4 @ Matrix.Translation((0.0, 0.0, height * 0.26)), 2.8, 2.8, 1.4, 1.4, height * 0.46, bevel_amt=0.14, mat_idx=mat_armor)
    bm_add_cylinder(bm, mat4 @ Matrix.Translation((0.0, 0.0, height * 0.70)), 0.52, 0.22, height * 0.30, segs=12, mat_idx=mat_armor, smooth=True)
    bm_add_chamfer_box(bm, mat4 @ Matrix.Translation((0.0, 0.0, height * 0.62)), 8.6, 0.8, 1.1, bevel_amt=0.10, mat_idx=mat_armor)
    bm_add_chamfer_box(bm, mat4 @ Matrix.Translation((0.0, -1.8, height * 0.76)) @ Matrix.Rotation(math.radians(-18.0), 4, "X"), 5.8, 0.5, 3.4, bevel_amt=0.12, mat_idx=mat_armor)
    bm_add_chamfer_box(bm, mat4 @ Matrix.Translation((0.0, 0.0, height * 0.98)), 0.7, 0.7, 0.9, bevel_amt=0.0, mat_idx=mat_glow)


def bm_add_snow_drift_cap(bm, mat4, sx, sy, thickness=1.5, segs_x=8, segs_y=6, seed=11, mat_snow=2):
    rng = random.Random(seed)
    verts_top = []
    verts_bot = []
    for iy in range(segs_y + 1):
        ty = iy / float(segs_y)
        row_t = []
        row_b = []
        for ix in range(segs_x + 1):
            tx = ix / float(segs_x)
            px = (tx - 0.5) * sx
            py = (ty - 0.5) * sy
            ex = min(tx, 1.0 - tx) * 2.0
            ey = min(ty, 1.0 - ty) * 2.0
            edge_k = min(1.0, min(ex, ey) * 2.6)
            edge_k = edge_k * edge_k * (3.0 - 2.0 * edge_k)
            undul = 0.55 + 0.45 * math.sin(tx * 5.2 + seed) * math.cos(ty * 4.1 + seed * 0.7)
            jitter = rng.uniform(-0.14, 0.14)
            z_top = max(0.20, thickness * (0.30 + 0.70 * edge_k) * (0.72 + 0.42 * undul) + jitter)
            row_t.append(bm.verts.new(mat4 @ Vector((px, py, z_top))))
            row_b.append(bm.verts.new(mat4 @ Vector((px, py, -0.15))))
        verts_top.append(row_t)
        verts_bot.append(row_b)

    for iy in range(segs_y):
        for ix in range(segs_x):
            f = bm.faces.new((
                verts_top[iy][ix],
                verts_top[iy][ix + 1],
                verts_top[iy + 1][ix + 1],
                verts_top[iy + 1][ix],
            ))
            f.material_index = mat_snow
            f.smooth = True

    for ix in range(segs_x):
        f1 = bm.faces.new((verts_bot[0][ix], verts_bot[0][ix + 1], verts_top[0][ix + 1], verts_top[0][ix]))
        f2 = bm.faces.new((verts_bot[segs_y][ix + 1], verts_bot[segs_y][ix], verts_top[segs_y][ix], verts_top[segs_y][ix + 1]))
        f1.material_index = mat_snow
        f2.material_index = mat_snow
    for iy in range(segs_y):
        f3 = bm.faces.new((verts_bot[iy + 1][0], verts_bot[iy][0], verts_top[iy][0], verts_top[iy + 1][0]))
        f4 = bm.faces.new((verts_bot[iy][segs_x], verts_bot[iy + 1][segs_x], verts_top[iy + 1][segs_x], verts_top[iy][segs_x]))
        f3.material_index = mat_snow
        f4.material_index = mat_snow


def build_oscillator_mesh(mat_armor, mat_snow_armor, mat_snow, mat_radiator):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    # 1. Grounded Central Assault Trench Foundation Deck (Z = 0.0 .. 2.2)
    bm_add_frustum_box(bm, Matrix.Translation((0.0, 0.0, 0.0)), 238.0, 150.0, 234.0, 148.0, 2.2, bevel_amt=0.35, mat_idx=0)
    for sx in (-12.5, 12.5):
        bm_add_chamfer_box(bm, Matrix.Translation((sx, 0.0, 2.5)), 2.8, 146.0, 1.4, bevel_amt=0.22, mat_idx=0)
    for gy in (-54.0, -28.0, -2.0, 24.0, 50.0):
        bm_add_chamfer_box(bm, Matrix.Translation((0.0, gy, 2.28)), 11.5, 14.0, 0.45, bevel_amt=0.0, mat_idx=3)
        for s_k in range(5):
            bm_add_chamfer_box(bm, Matrix.Translation((0.0, gy - 5.2 + s_k * 2.6, 2.68)), 12.2, 0.72, 0.55, bevel_amt=0.08, mat_idx=0)
        bm_add_chamfer_box(bm, Matrix.Translation((0.0, gy, 2.72)), 0.85, 14.5, 0.60, bevel_amt=0.08, mat_idx=0)

    # 2. LEFT FORTRESS WING (-X: Primary Thermal Oscillator Core, up to 94.9m!)
    # Lower sloped bunker plinth: X in [-120..-24] bottom, [-111..-33] top; Y in [-72..+72] bot, [-63..+63] top; Z 0..34
    bm_add_frustum_box(bm, Matrix.Translation((-72.0, 0.0, 0.0)), 96.0, 144.0, 78.0, 126.0, 34.0, bevel_amt=1.4, mat_idx=0)
    # Mid-tier containment bastion: Y in [-53..+61] bot, [-44..+52] top; Z 32..62 (front slope angle = atan(9/30) = 16.7 deg!)
    bm_add_frustum_box(bm, Matrix.Translation((-74.0, 4.0, 32.0)), 74.0, 114.0, 58.0, 96.0, 30.0, bevel_amt=1.2, mat_idx=0)
    # Upper Primary Turbine Vault: Y in [-31..+47] bot, [-22..+38] top; Z 60..80 (front slope = atan(9/20) = 24.2 deg!)
    bm_add_frustum_box(bm, Matrix.Translation((-76.0, 8.0, 60.0)), 52.0, 78.0, 38.0, 60.0, 20.0, bevel_amt=1.0, mat_idx=0)
    # Forward sloped prow bastion: Y in [-74..-38] bot, [-68..-44] top; Z 0..26 (front slope = atan(6/26) = 13.0 deg!)
    bm_add_frustum_box(bm, Matrix.Translation((-62.0, -56.0, 0.0)), 62.0, 36.0, 46.0, 24.0, 26.0, bevel_amt=0.95, mat_idx=0)
    # Outer flank sloped armor apron
    bm_add_frustum_box(bm, Matrix.Translation((-108.0, 0.0, 0.0)), 24.0, 124.0, 12.0, 108.0, 22.0, bevel_amt=0.75, mat_idx=0)

    # 3. RIGHT FORTRESS WING (+X: Secondary Cooling Bastion & Trench Command Overlook!)
    # Lower sloped bunker plinth: X in [+24..+120] bot, [+33..+111] top; Z 0..36
    bm_add_frustum_box(bm, Matrix.Translation((72.0, 0.0, 0.0)), 96.0, 144.0, 78.0, 126.0, 36.0, bevel_amt=1.4, mat_idx=0)
    # Mid-tier cooling bastion: Y in [-59..+51] bot, [-50..+42] top; Z 34..58 (front slope = atan(9/24) = 20.5 deg!)
    bm_add_frustum_box(bm, Matrix.Translation((75.0, -4.0, 34.0)), 72.0, 110.0, 56.0, 92.0, 24.0, bevel_amt=1.1, mat_idx=0)
    # Cantilevered Trench Command & Fire-Control Overlook Deck
    bm_add_frustum_box(bm, Matrix.Translation((44.0, -14.0, 38.0)), 34.0, 46.0, 28.0, 38.0, 16.0, bevel_amt=0.85, mat_idx=0)
    # Recessed bridge viewport glowing crimson slit proudly framed on command deck
    bm_add_chamfer_box(bm, Matrix.Translation((28.0, -14.0, 47.5)), 2.2, 28.5, 2.4, bevel_amt=0.18, mat_idx=0)
    bm_add_chamfer_box(bm, Matrix.Translation((27.0, -14.0, 47.5)), 0.7, 26.5, 1.3, bevel_amt=0.0, mat_idx=3)
    # Upper armor control vault (Z = 56..70)
    bm_add_frustum_box(bm, Matrix.Translation((78.0, 12.0, 56.0)), 48.0, 62.0, 36.0, 48.0, 14.0, bevel_amt=0.85, mat_idx=0)
    # Forward sloped prow bastion (+X, Y in [-74..-38] bot, [-68..-44] top; Z 0..24)
    bm_add_frustum_box(bm, Matrix.Translation((62.0, -56.0, 0.0)), 62.0, 36.0, 46.0, 24.0, 24.0, bevel_amt=0.95, mat_idx=0)
    bm_add_frustum_box(bm, Matrix.Translation((108.0, 0.0, 0.0)), 24.0, 124.0, 12.0, 108.0, 20.0, bevel_amt=0.75, mat_idx=0)

    # 4. High-Clearance Armored Thermal Conduit Gantry Span over rear trench (Z = 56..66 -> 56m fly-under!)
    bm_add_frustum_box(bm, Matrix.Translation((0.0, 34.0, 56.0)), 78.0, 18.0, 74.0, 14.0, 9.5, bevel_amt=0.75, mat_idx=0)
    for dy in (-4.2, 4.2):
        m_pipe = Matrix.Translation((-34.0, 34.0 + dy, 54.5)) @ Matrix.Rotation(math.radians(90.0), 4, "Y")
        bm_add_cylinder(bm, m_pipe, 2.2, 2.2, 68.0, segs=24, mat_idx=0, smooth=True)
    # Front face of gantry at Y = 26.0 (Z=60.8) -> proud mounted glowing crimson radiator slot!
    bm_add_radiator_louver_bay(
        bm, Matrix.Translation((0.0, 25.4, 60.8)) @ Matrix.Rotation(math.radians(-11.0), 4, "X"),
        width=30.0, height=5.4, depth=2.6, n_slats=4, mat_armor=0, mat_glow=3
    )

    # 5. PROUD-MOUNTED BLAZING CRIMSON-ORANGE THERMAL RADIATOR LOUVER GRILLES!
    # Every single bay's origin sits right on the exact sloped outer surface so the fiery plasma core
    # stands cleanly IN FRONT OF the bunker wall behind crisp open-angled dark steel slats!
    # A. Left Wing Front Sloped Facades:
    # Mid-tier front wall at Z=47.0 is at Y = -53 + 9*(15/30) = -48.5 (slope -16.7 deg X)
    m_fl1 = Matrix.Translation((-58.0, -48.6, 47.0)) @ Matrix.Rotation(math.radians(-16.7), 4, "X")
    bm_add_radiator_louver_bay(bm, m_fl1, width=22.0, height=18.0, depth=3.8, n_slats=8, mat_armor=0, mat_glow=3)
    m_fl2 = Matrix.Translation((-87.0, -48.6, 47.0)) @ Matrix.Rotation(math.radians(-16.7), 4, "X")
    bm_add_radiator_louver_bay(bm, m_fl2, width=20.0, height=18.0, depth=3.8, n_slats=8, mat_armor=0, mat_glow=3)
    # Lower prow front wall at Z=13.5 is at Y = -74 + 6*(13.5/26) = -70.9 (slope -13.0 deg X)
    m_fl3 = Matrix.Translation((-62.0, -71.0, 13.5)) @ Matrix.Rotation(math.radians(-13.0), 4, "X")
    bm_add_radiator_louver_bay(bm, m_fl3, width=30.0, height=13.5, depth=3.8, n_slats=7, mat_armor=0, mat_glow=3)
    # Upper vault front wall at Z=70.0 is at Y = -31 + 9*(10/20) = -26.5 (slope -24.2 deg X)
    m_fl4 = Matrix.Translation((-76.0, -26.6, 70.0)) @ Matrix.Rotation(math.radians(-24.2), 4, "X")
    bm_add_radiator_louver_bay(bm, m_fl4, width=26.0, height=10.5, depth=3.4, n_slats=5, mat_armor=0, mat_glow=3)

    # B. Right Wing Front Sloped Facades:
    # Mid-tier front wall at Z=46.0 is at Y = -59 + 9*(12/24) = -54.5 (slope -20.5 deg X)
    m_fr1 = Matrix.Translation((74.0, -54.6, 46.0)) @ Matrix.Rotation(math.radians(-20.5), 4, "X")
    bm_add_radiator_louver_bay(bm, m_fr1, width=28.0, height=15.0, depth=3.8, n_slats=7, mat_armor=0, mat_glow=3)
    # Lower prow front wall at Z=12.5 is at Y = -74 + 6*(12.5/24) = -70.9 (slope -14.0 deg X)
    m_fr2 = Matrix.Translation((62.0, -71.0, 12.5)) @ Matrix.Rotation(math.radians(-14.0), 4, "X")
    bm_add_radiator_louver_bay(bm, m_fr2, width=30.0, height=13.0, depth=3.8, n_slats=7, mat_armor=0, mat_glow=3)
    # Right Upper vault front wall at Z=63.0 is at Y = -19 + 7*(7/14) = -15.5
    m_fr3 = Matrix.Translation((78.0, -15.6, 63.0)) @ Matrix.Rotation(math.radians(-26.0), 4, "X")
    bm_add_radiator_louver_bay(bm, m_fr3, width=22.0, height=7.8, depth=3.2, n_slats=4, mat_armor=0, mat_glow=3)

    # C. Inner Central Assault Trench Wall Radiator Bays!
    # Lower plinth inner trench wall goes from X = +/-24 (Z=0) to X = +/-33 (Z=34), so at Z=17.0: X = +/-28.5 (slope 14.8 deg)
    for ty in (-38.0, 2.0, 42.0):
        # Left trench wall facing +X (local -Y rotated to +X via +90 deg Z)
        m_tl = (
            Matrix.Translation((-28.4, ty, 17.0))
            @ Matrix.Rotation(math.radians(90.0), 4, "Z")
            @ Matrix.Rotation(math.radians(-14.8), 4, "X")
        )
        bm_add_radiator_louver_bay(bm, m_tl, width=22.0, height=16.5, depth=3.6, n_slats=7, mat_armor=0, mat_glow=3)
        # Right trench wall facing -X (local -Y rotated to -X via -90 deg Z)
        m_tr = (
            Matrix.Translation((28.4, ty, 17.0))
            @ Matrix.Rotation(math.radians(-90.0), 4, "Z")
            @ Matrix.Rotation(math.radians(-14.8), 4, "X")
        )
        bm_add_radiator_louver_bay(bm, m_tr, width=22.0, height=16.5, depth=3.6, n_slats=7, mat_armor=0, mat_glow=3)

    # D. Outer Flank Cooling Radiator Bays (mounted cleanly proud on outer sloped apron at X=+/-117.0!)
    m_out_l = (
        Matrix.Translation((-117.2, 0.0, 11.5))
        @ Matrix.Rotation(math.radians(-90.0), 4, "Z")
        @ Matrix.Rotation(math.radians(-15.5), 4, "X")
    )
    bm_add_radiator_louver_bay(bm, m_out_l, width=42.0, height=12.5, depth=3.8, n_slats=6, mat_armor=0, mat_glow=3)
    m_out_r = (
        Matrix.Translation((117.2, 0.0, 11.5))
        @ Matrix.Rotation(math.radians(90.0), 4, "Z")
        @ Matrix.Rotation(math.radians(-15.5), 4, "X")
    )
    bm_add_radiator_louver_bay(bm, m_out_r, width=42.0, height=12.5, depth=3.8, n_slats=6, mat_armor=0, mat_glow=3)

    # 6. Layered Vertical Armored Cooling Buttresses (flanking trench, front & outer armor!)
    for by in (-58.0, -20.0, 20.0, 58.0):
        bm_add_frustum_box(bm, Matrix.Translation((-27.5, by, 0.0)), 12.0, 5.2, 6.0, 3.8, 35.0, bevel_amt=0.45, mat_idx=0)
        bm_add_frustum_box(bm, Matrix.Translation((27.5, by, 0.0)), 12.0, 5.2, 6.0, 3.8, 35.0, bevel_amt=0.45, mat_idx=0)
        bm_add_frustum_box(bm, Matrix.Translation((-112.0, by, 0.0)), 18.0, 6.4, 8.0, 4.4, 34.0, bevel_amt=0.52, mat_idx=0)
        bm_add_frustum_box(bm, Matrix.Translation((112.0, by, 0.0)), 18.0, 6.4, 8.0, 4.4, 34.0, bevel_amt=0.52, mat_idx=0)

    for bx in (-104.0, -82.0, -40.0, 40.0, 82.0, 104.0):
        bm_add_frustum_box(bm, Matrix.Translation((bx, -68.0, 0.0)), 6.2, 16.0, 4.2, 8.0, 34.0, bevel_amt=0.45, mat_idx=0)

    # 7. Proud-Mounted Recessed Angled Blast-Door Embrasures
    bm_add_blast_door(bm, Matrix.Translation((-26.4, -18.0, 9.2)) @ Matrix.Rotation(math.radians(90.0), 4, "Z") @ Matrix.Rotation(math.radians(-14.0), 4, "X"), 10.5, 13.0, 0, 3)
    bm_add_blast_door(bm, Matrix.Translation((26.4, -18.0, 9.2)) @ Matrix.Rotation(math.radians(-90.0), 4, "Z") @ Matrix.Rotation(math.radians(-14.0), 4, "X"), 10.5, 13.0, 0, 3)
    bm_add_blast_door(bm, Matrix.Translation((-26.4, 22.0, 9.2)) @ Matrix.Rotation(math.radians(90.0), 4, "Z") @ Matrix.Rotation(math.radians(-14.0), 4, "X"), 10.5, 13.0, 0, 3)
    bm_add_blast_door(bm, Matrix.Translation((26.4, 22.0, 9.2)) @ Matrix.Rotation(math.radians(-90.0), 4, "Z") @ Matrix.Rotation(math.radians(-14.0), 4, "X"), 10.5, 13.0, 0, 3)
    bm_add_blast_door(bm, Matrix.Translation((-94.0, -69.6, 8.8)) @ Matrix.Rotation(math.radians(-14.0), 4, "X"), 10.0, 12.0, 0, 3)
    bm_add_blast_door(bm, Matrix.Translation((94.0, -69.6, 8.8)) @ Matrix.Rotation(math.radians(-14.0), 4, "X"), 10.0, 12.0, 0, 3)

    # 8. Reinforced Cantilevered Catwalk Decks along Assault Trench
    for side in (-1.0, 1.0):
        cx = side * 24.4
        bm_add_chamfer_box(bm, Matrix.Translation((cx, -6.0, 32.5)), 5.8, 108.0, 0.85, bevel_amt=0.10, mat_idx=0)
        bm_add_chamfer_box(bm, Matrix.Translation((cx - side * 2.5, -6.0, 33.9)), 0.45, 108.0, 1.8, bevel_amt=0.06, mat_idx=0)
        for sy in range(-52, 48, 16):
            m_st = (
                Matrix.Translation((cx + side * 0.6, float(sy), 29.8))
                @ Matrix.Rotation(math.radians(side * 36.0), 4, "Y")
            )
            bm_add_chamfer_box(bm, m_st, 6.2, 0.9, 1.0, bevel_amt=0.08, mat_idx=0)

    # 9. Stepped Cylindrical Turbine Exhaust Towers (24-segment smooth vents + crimson exhaust glow!)
    exhaust_specs = [
        (-86.0, 18.0, 79.0, 6.8, 14.5),
        (-66.0, 18.0, 79.0, 6.8, 14.5),
        (76.0, 20.0, 69.0, 6.2, 13.5),
        (92.0, -14.0, 57.0, 5.4, 15.0),
        (68.0, -28.0, 57.0, 4.8, 12.5),
    ]
    for ex, ey, ez, er, eh in exhaust_specs:
        bm_add_cylinder(bm, Matrix.Translation((ex, ey, ez)), er * 1.16, er * 1.02, eh * 0.34, segs=24, mat_idx=0, smooth=True)
        bm_add_cylinder(bm, Matrix.Translation((ex, ey, ez + eh * 0.32)), er * 0.92, er * 0.78, eh * 0.56, segs=24, mat_idx=0, smooth=True)
        bm_add_cylinder(bm, Matrix.Translation((ex, ey, ez + eh * 0.86)), er * 0.96, er * 0.86, eh * 0.14, segs=24, mat_idx=0, smooth=True)
        bm_add_cylinder(bm, Matrix.Translation((ex, ey, ez + eh * 0.91)), er * 0.68, er * 0.68, 0.45, segs=24, mat_idx=3, smooth=False)
        for fi in range(4):
            fa = fi * math.pi * 0.5 + math.pi * 0.25
            fx = ex + math.cos(fa) * er * 0.94
            fy = ey + math.sin(fa) * er * 0.94
            m_f = Matrix.Translation((fx, fy, ez + eh * 0.46)) @ Matrix.Rotation(fa, 4, "Z")
            bm_add_chamfer_box(bm, m_f, 1.5, 0.85, eh * 0.82, bevel_amt=0.10, mat_idx=0)

    # 10. Heroic Armored First Order Turbolaser Turrets (4x, seated cleanly above snow caps!) & Radar Masts (3x)
    bm_add_turbolaser_turret(bm, Matrix.Translation((-54.0, -55.0, 27.1)) @ Matrix.Rotation(math.radians(-14.0), 4, "Z"), scale=1.22, mat_armor=0)
    bm_add_turbolaser_turret(bm, Matrix.Translation((54.0, -55.0, 25.1)) @ Matrix.Rotation(math.radians(16.0), 4, "Z"), scale=1.22, mat_armor=0)
    bm_add_turbolaser_turret(bm, Matrix.Translation((-54.0, -24.0, 63.1)) @ Matrix.Rotation(math.radians(-18.0), 4, "Z"), scale=1.12, mat_armor=0)
    bm_add_turbolaser_turret(bm, Matrix.Translation((44.0, -14.0, 54.8)) @ Matrix.Rotation(math.radians(18.0), 4, "Z"), scale=1.08, mat_armor=0)

    bm_add_radar_mast(bm, Matrix.Translation((-76.0, -4.0, 79.5)), height=15.4, mat_armor=0, mat_glow=3)
    bm_add_radar_mast(bm, Matrix.Translation((78.0, 4.0, 69.5)), height=14.2, mat_armor=0, mat_glow=3)
    bm_add_radar_mast(bm, Matrix.Translation((0.0, 34.0, 65.2)), height=13.5, mat_armor=0, mat_glow=3)

    # 11. Upward-Facing Snow-Crusted Armor Blending + Sculpted 3D Alpine Snow Drift Caps!
    bm.faces.ensure_lookup_table()
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        if f.material_index == 0 and f.normal.z > 0.62:
            cz = sum(v.co.z for v in f.verts) / float(len(f.verts))
            cx = sum(v.co.x for v in f.verts) / float(len(f.verts))
            if cz > 5.0 or abs(cx) > 22.0:
                f.material_index = 1

    snow_caps = [
        ((-76.0, 8.0, 80.0), 37.0, 58.0, 1.9, 7, 9, 101),
        ((-74.0, -26.0, 62.0), 56.0, 28.0, 1.7, 8, 5, 102),
        ((-74.0, 46.0, 62.0), 56.0, 22.0, 1.6, 8, 4, 103),
        ((-62.0, -56.0, 26.0), 44.0, 22.0, 1.5, 7, 4, 104),
        ((-108.0, 0.0, 22.0), 12.0, 104.0, 1.7, 4, 10, 105),
        ((78.0, 12.0, 70.0), 35.0, 47.0, 1.8, 7, 8, 106),
        ((75.0, -34.0, 58.0), 54.0, 34.0, 1.7, 8, 5, 107),
        ((44.0, -14.0, 54.0), 27.0, 36.0, 1.4, 5, 6, 108),
        ((62.0, -56.0, 24.0), 44.0, 22.0, 1.5, 7, 4, 109),
        ((108.0, 0.0, 20.0), 12.0, 104.0, 1.7, 4, 10, 110),
        ((0.0, 34.0, 65.5), 73.0, 14.0, 1.4, 9, 4, 111),
        ((-117.0, 0.0, 0.2), 12.0, 138.0, 2.8, 4, 12, 112),
        ((117.0, 0.0, 0.2), 12.0, 138.0, 2.8, 4, 12, 113),
    ]
    for pos, sx, sy, thick, gx, gy, sd in snow_caps:
        bm_add_snow_drift_cap(bm, Matrix.Translation(pos), sx, sy, thick, gx, gy, sd, mat_snow=2)

    for v in bm.verts:
        if v.co.z < 0.0:
            v.co.z = 0.0

    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        sc = 0.024 if f.material_index in (0, 1) else (0.040 if f.material_index == 2 else 0.060)
        for loop in f.loops:
            p = loop.vert.co
            if az >= ax and az >= ay:
                loop[uv_layer].uv = (p.x * sc, p.y * sc)
            elif ax >= ay and ax >= az:
                loop[uv_layer].uv = (p.y * sc, p.z * sc)
            else:
                loop[uv_layer].uv = (p.x * sc, p.z * sc)

    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("Starkiller_Oscillator_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat_armor)
    mesh.materials.append(mat_snow_armor)
    mesh.materials.append(mat_snow)
    mesh.materials.append(mat_radiator)

    obj = bpy.data.objects.new("Starkiller_Oscillator", mesh)
    bpy.context.scene.collection.objects.link(obj)
    mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    mod.split_angle = math.radians(38.0)
    return obj


def render_oscillator_closeup(objs):
    configure_cycles_render(res_x=1280, res_y=720, samples=48)
    scene = bpy.context.scene
    scene.view_settings.exposure = -0.05

    world = bpy.data.worlds.new("IlumSkyWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.14, 0.22, 0.34, 1.0)
    bg.inputs["Strength"].default_value = 0.85
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    temp_objs = []

    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=4, y_segments=4, size=800.0)
    m_g = bpy.data.meshes.new("TmpSnowGround")
    bm_g.to_mesh(m_g)
    bm_g.free()
    mat_g = build_solid_material("TmpSnowMat", (0.78, 0.85, 0.94), rough=0.58, metal=0.0)
    m_g.materials.append(mat_g)
    o_g = bpy.data.objects.new("TmpSnowGround", m_g)
    o_g.location = Vector((0.0, 0.0, -0.05))
    scene.collection.objects.link(o_g)
    temp_objs.append(o_g)

    sun_d = bpy.data.lights.new("IlumSun", type="SUN")
    sun_d.energy = 4.6
    sun_d.color = (0.94, 0.97, 1.0)
    sun_d.angle = math.radians(1.2)
    sun_o = bpy.data.objects.new("IlumSun", sun_d)
    scene.collection.objects.link(sun_o)
    sun_o.rotation_euler = Vector((0.55, 0.58, -0.60)).normalized().to_track_quat("-Z", "Y").to_euler()
    temp_objs.append(sun_o)

    # Restrained localized crimson bounce inside the assault trench only (radiator cores self-emit!)
    pt_d = bpy.data.lights.new("TrenchCrimsonGlow", type="POINT")
    pt_d.energy = 38000.0
    pt_d.color = (1.0, 0.14, 0.02)
    pt_d.shadow_soft_size = 6.0
    pt_o = bpy.data.objects.new("TrenchCrimsonGlow", pt_d)
    pt_o.location = Vector((0.0, -14.0, 18.0))
    scene.collection.objects.link(pt_o)
    temp_objs.append(pt_o)

    cam_d = bpy.data.cameras.new("OscCam")
    cam_d.lens = 36.0
    cam_d.clip_start = 1.0
    cam_d.clip_end = 5000.0
    cam_o = bpy.data.objects.new("OscCam", cam_d)
    scene.collection.objects.link(cam_o)
    cam_o.location = Vector((-142.0, -212.0, 92.0))
    look_at(cam_o, (-2.0, -6.0, 34.0))
    scene.camera = cam_o
    temp_objs.append(cam_o)

    out_png = os.path.join(RENDER_DIR, "oscillator_closeup.png")
    scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)
    print("Rendered Oscillator audit:", out_png)

    for to in temp_objs:
        bpy.data.objects.remove(to, do_unlink=True)


def build_asset_oscillator():
    t0 = time.time()
    clear_scene()
    armor_tex, snow_armor_tex, snow_tex, rad_tex = generate_oscillator_textures()

    mat_armor = build_pbr_material("Mat_Osc_FO_Armor", armor_tex, emit_strength=1.8, normal_strength=1.10)
    mat_snow_armor = build_pbr_material("Mat_Osc_FO_SnowArmor", snow_armor_tex, emit_strength=0.0, normal_strength=0.95)
    mat_snow = build_pbr_material("Mat_Osc_SnowDrift", snow_tex, emit_strength=0.0, normal_strength=0.80)
    mat_radiator = build_pbr_material("Mat_Osc_RadiatorCore", rad_tex, emit_strength=7.8, normal_strength=0.90)

    obj = build_oscillator_mesh(mat_armor, mat_snow_armor, mat_snow, mat_radiator)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    for m in list(obj.modifiers):
        bpy.ops.object.modifier_apply(modifier=m.name)

    xs = [v.co.x for v in obj.data.vertices]
    ys = [v.co.y for v in obj.data.vertices]
    zs = [v.co.z for v in obj.data.vertices]
    print(
        "Oscillator Godot bounds: X=[%.2f, %.2f] (W=%.1fm) Y=[%.2f, %.2f] (H=%.1fm) Z=[%.2f, %.2f] (D=%.1fm)"
        % (min(xs), max(xs), max(xs) - min(xs), min(zs), max(zs), max(zs) - min(zs), -max(ys), -min(ys), max(ys) - min(ys))
    )

    render_oscillator_closeup([obj])

    out_glb = os.path.join(ENV_DIR, "starkiller_oscillator.glb")
    export_glb(out_glb, [obj], image_quality=82)
    verts, tris = count_mesh_stats([obj])
    sz_mb = os.path.getsize(out_glb) / (1024.0 * 1024.0)
    print(
        "EXPORTED OSCILLATOR: %s | %.2f MB | verts=%d | tris=%d | %.1fs"
        % (out_glb, sz_mb, verts, tris, time.time() - t0)
    )
    assert tris <= 35000, "Oscillator exceeds 35k tris: %d" % tris


# ===========================================================================
# ASSET 3: LUSH SNOW-LADEN ILUM PINE CONIFER (600-950 tris, 1 mesh, 1 mat!)
# Grounded cleanly at Godot y=0, total height ~24m
# ===========================================================================
def generate_pine_atlas_textures():
    """
    Generate 1024x1024 single combined PBR atlas with CORRECT OpenGL UV orientation:
      - u in [0.00, 0.72]: Foliage & Snow Bough Gradient:
          v = 0.56 .. 1.00 -> Crisp bright white-blue alpine snow caps on TOP of every bough!
          v = 0.44 .. 0.58 -> Organic feathery clumps of snow clinging over dark pine needles!
          v = 0.20 .. 0.46 -> Deep lush evergreen Ilum pine needle fronds along drooping tips!
          v = 0.00 .. 0.22 -> Deep shadowed dark forest-pine underside needles & twigs!
      - u in [0.74, 1.00]: Vertically fissured dark conifer bark with frosty crevices.
    """
    t0 = time.time()
    W, H = 1024, 1024
    uu, vv = make_uv_grid(W, H)

    uf = uu * (1.0 / 0.72)
    n_macro = fbm2_tile(uf, vv, 8, 8, octaves=4, salt=307)
    n_needle = noise2_tile(uf, vv, 96, 24, salt=331)
    n_fine = noise2_tile(uf, vv, 192, 64, salt=359)
    n_clump = fbm2_tile(uf, vv, 16, 16, octaves=4, salt=389)

    # Organic feathered snow-cap edge: top ~45% snow cap, bottom ~55% lush dark evergreen needles!
    snow_edge = 0.62 + 0.14 * (n_macro - 0.5) + 0.11 * (n_clump - 0.5) + 0.05 * (n_needle - 0.5)
    snow_w = np.clip((vv - snow_edge) / 0.060, 0.0, 1.0)
    snow_w = snow_w * snow_w * (3.0 - 2.0 * snow_w)
    # Delicate frost/rime patches clinging onto upper pine needle clusters (v in 0.44..0.64)
    rime_fleck = ((vv > 0.44) & (vv < snow_edge) & (n_clump > 0.62) & (n_needle > 0.48)).astype(np.float32) * 0.68
    snow_blend = np.clip(snow_w + rime_fleck, 0.0, 1.0)

    # Rich deep shadowed forest-pine needles underneath, lush dark blue-green conifer needles on drooping fringe
    under_ao = np.clip(0.30 + 0.70 * np.clip(vv / 0.54, 0.0, 1.0), 0.25, 1.0)
    pine_r = (0.028 + 0.036 * n_needle + 0.024 * n_clump) * under_ao
    pine_g = (0.095 + 0.092 * n_needle + 0.048 * n_fine + 0.036 * n_clump) * under_ao
    pine_b = (0.055 + 0.048 * n_needle + 0.026 * n_clump) * under_ao

    # Crisp cool-white alpine snow cap with wind-sculpted depth & sky-blue micro-shadows
    snow_r = 0.84 + 0.12 * n_macro + 0.04 * n_fine
    snow_g = 0.89 + 0.09 * n_macro + 0.02 * n_fine
    snow_b = 0.96 + 0.04 * n_macro

    f_alb_r = pine_r * (1.0 - snow_blend) + snow_r * snow_blend
    f_alb_g = pine_g * (1.0 - snow_blend) + snow_g * snow_blend
    f_alb_b = pine_b * (1.0 - snow_blend) + snow_b * snow_blend

    f_ht = (0.28 + 0.40 * n_needle + 0.22 * n_fine) * (1.0 - snow_blend) + (0.62 + 0.28 * n_macro + 0.10 * n_clump) * snow_blend
    f_ao = np.clip((0.42 + 0.52 * under_ao) * (1.0 - snow_blend) + (0.86 + 0.14 * n_macro) * snow_blend, 0.28, 1.0)
    f_rough = np.clip((0.78 + 0.14 * (1.0 - n_fine)) * (1.0 - snow_blend) + (0.48 + 0.20 * (1.0 - n_fine)) * snow_blend, 0.34, 0.94)
    f_met = np.zeros_like(f_rough)

    # Fissured Dark Conifer Bark region (u in [0.74, 1.00])
    ub = (uu - 0.74) / 0.26
    bark_ridge = fbm2_tile(ub, vv, 16, 4, octaves=4, salt=419)
    bark_crack = noise2_tile(ub, vv, 32, 8, salt=443)
    bark_scale = noise2_tile(ub, vv, 24, 32, salt=467)
    furrow = np.clip(bark_ridge * 0.65 + bark_crack * 0.35, 0.0, 1.0)
    frost_bark = np.clip((0.30 - furrow) * 2.2, 0.0, 0.48) * (vv > 0.10).astype(np.float32)

    b_alb_r = np.clip(0.085 + 0.115 * furrow + 0.03 * bark_scale + 0.42 * frost_bark, 0.04, 0.75)
    b_alb_g = np.clip(0.058 + 0.075 * furrow + 0.02 * bark_scale + 0.48 * frost_bark, 0.03, 0.80)
    b_alb_b = np.clip(0.042 + 0.050 * furrow + 0.015 * bark_scale + 0.56 * frost_bark, 0.02, 0.86)
    b_ht = np.clip(0.22 + 0.65 * furrow + 0.13 * bark_scale, 0.0, 1.0)
    b_ao = np.clip(0.45 + 0.50 * furrow, 0.30, 1.0)
    b_rough = np.clip(0.84 + 0.10 * (1.0 - furrow), 0.72, 0.96)
    b_met = np.zeros_like(b_rough)

    is_bark = (uu >= 0.73).astype(np.float32)
    alb_r = f_alb_r * (1.0 - is_bark) + b_alb_r * is_bark
    alb_g = f_alb_g * (1.0 - is_bark) + b_alb_g * is_bark
    alb_b = f_alb_b * (1.0 - is_bark) + b_alb_b * is_bark
    ht = f_ht * (1.0 - is_bark) + b_ht * is_bark
    ao = f_ao * (1.0 - is_bark) + b_ao * is_bark
    rough = f_rough * (1.0 - is_bark) + b_rough * is_bark
    met = f_met * (1.0 - is_bark) + b_met * is_bark

    paths = {
        "alb": os.path.join(TEX_DIR, "snow_pine_atlas_albedo.jpg"),
        "nrm": os.path.join(TEX_DIR, "snow_pine_atlas_normal.jpg"),
        "orm": os.path.join(TEX_DIR, "snow_pine_atlas_orm.jpg"),
    }
    save_jpg(paths["alb"], np.stack([np.clip(alb_r * 255, 0, 255), np.clip(alb_g * 255, 0, 255), np.clip(alb_b * 255, 0, 255)], axis=-1).astype(np.uint8), 86)
    save_jpg(paths["nrm"], height_to_normal(ht, strength=7.5), 86)
    save_jpg(paths["orm"], np.stack([np.clip(ao * 255, 0, 255), np.clip(rough * 255, 0, 255), np.clip(met * 255, 0, 255)], axis=-1).astype(np.uint8), 84)
    print("Generated Snow Pine 1024x1024 PBR Atlas in %.2fs" % (time.time() - t0))
    return paths


def build_snow_pine_mesh(mat_atlas):
    """
    Build a lush ~840-tri snow-laden Ilum pine conifer (1 single mesh, 1 PBR material!):
      - Grounded cleanly at Blender Z=0.0 (Godot Y=0.0), total height = 24.0m
      - Tapered dark-bark trunk with organic 4-lobe root flare (~70 tris)
      - 7 stacked lush irregular drooping scalloped snow-capped bough tiers (~770 tris)
        with heavy outward-arching snow pillows, gracefully drooping dark-green needle tips,
        and deep shadowed evergreen undersides!
    """
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    rng = random.Random(2015)

    # 1. Tapered Dark-Bark Trunk with Subtle Organic Root Flare
    t_segs = 8
    trunk_levels = [
        (0.00, 0.88, 0.28, 0.00, 0.00),
        (1.80, 0.56, 0.06, 0.03, -0.02),
        (5.60, 0.44, 0.00, 0.07, -0.04),
        (13.0, 0.28, 0.00, 0.03, 0.05),
        (21.5, 0.10, 0.00, 0.00, 0.02),
    ]
    t_rings = []
    for z, br, flare, ox, oy in trunk_levels:
        ring = []
        for i in range(t_segs):
            a = 2.0 * math.pi * i / t_segs
            r = br + flare * max(0.0, math.cos(4.0 * a + 0.4))
            ring.append(bm.verts.new((ox + r * math.cos(a), oy + r * math.sin(a), z)))
        t_rings.append((ring, z))

    for k in range(len(t_rings) - 1):
        r0, z0 = t_rings[k]
        r1, z1 = t_rings[k + 1]
        v0 = z0 / 24.0
        v1 = z1 / 24.0
        for i in range(t_segs):
            ni = (i + 1) % t_segs
            f = bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
            f.material_index = 0
            f.smooth = True
            u0 = 0.76 + 0.22 * (i / float(t_segs))
            u1 = 0.76 + 0.22 * ((i + 1) / float(t_segs))
            for loop, uv in zip(f.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                loop[uv_layer].uv = uv

    fb = bm.faces.new(list(reversed(t_rings[0][0])))
    fb.material_index = 0
    fb.smooth = False
    for loop in fb.loops:
        loop[uv_layer].uv = (0.86, 0.05)

    # 2. 7 Stacked Irregular Horizontal-Arching & Drooping Snow-Laden Evergreen Bough Tiers!
    # Shallower, fuller alpine spruce whorls (NOT steep white tents!) with rich visible evergreen fringe
    # and distinct shadowed gaps between every snow-capped bough tier + exposed dark bark base!
    tier_specs = [
        # (z_top, z_tip, r_outer, n_lobes, droop_drop, rot_deg, ox, oy)
        (6.80, 4.00, 5.50, 8, 1.35, 12.0, 0.05, -0.02),
        (9.75, 6.95, 4.85, 8, 1.25, 38.0, 0.06, -0.03),
        (12.60, 9.85, 4.18, 8, 1.12, 72.0, 0.05, 0.02),
        (15.35, 12.70, 3.52, 7, 0.96, 108.0, 0.03, 0.04),
        (18.00, 15.45, 2.82, 7, 0.82, 146.0, 0.01, 0.03),
        (20.55, 18.10, 2.08, 6, 0.65, 186.0, 0.00, 0.02),
        (24.00, 20.85, 1.32, 6, 0.48, 228.0, 0.00, 0.01),
    ]

    for t_idx, (z_top, z_tip, r_out, n_lobes, droop, rot_deg, ox, oy) in enumerate(tier_specs):
        is_crown = (t_idx == len(tier_specs) - 1)
        n_pts = n_lobes * 2
        rot_r = math.radians(rot_deg)

        pt_specs = []
        for i in range(n_pts):
            is_lobe = (i % 2 == 0)
            ang = rot_r + (2.0 * math.pi * i / n_pts) + rng.uniform(-0.08, 0.08)
            if is_lobe:
                r_k = rng.uniform(0.92, 1.12)
                z_droop = droop * rng.uniform(0.82, 1.26)
            else:
                # Deep organic cleft between boughs exposing dark shadowed needles underneath!
                r_k = rng.uniform(0.62, 0.74)
                z_droop = droop * rng.uniform(0.18, 0.40)
            pt_specs.append((ang, is_lobe, r_k, z_droop))

        r_collar = max(0.18, r_out * 0.18) if not is_crown else 0.0
        # Broad horizontal arching snow pillow shoulder -> drooping rich dark evergreen bough tips!
        z_shoulder = z_tip + (z_top - z_tip) * 0.66
        z_under_hub = z_tip + (z_top - z_tip) * 0.25

        # UV v values:
        #   0.94..0.68 = crisp fluffy white snow cap resting on top horizontal shelf of bough
        #   0.68..0.44 = feathery snow-dappled transition along arching shoulder to branch tips
        #   0.44..0.22 = rich lush dark evergreen pine needle drooping fringe (HUGE green readability!)
        #   0.22..0.05 = deep shadowed dark forest-pine underside
        loop_vs = [0.95, 0.69, 0.42, 0.22, 0.05]
        loop_rings = []
        for l_idx in range(5):
            if l_idx == 0 and is_crown:
                loop_rings.append(None)
                continue
            ring = []
            for ang, is_lobe, r_k, z_droop in pt_specs:
                ca, sa = math.cos(ang), math.sin(ang)
                if l_idx == 0:
                    rr = r_collar
                    zz = z_top
                elif l_idx == 1:
                    # Arching horizontal snowy shelf (bows outward softly before drooping!)
                    rr = r_out * (0.68 if is_lobe else 0.56) * (0.88 + 0.12 * r_k)
                    zz = z_shoulder + (0.26 if is_lobe else 0.08) - z_droop * 0.15
                elif l_idx == 2:
                    # Outer drooping bough rim where dark pine needles burst out beneath the snow blanket!
                    rr = r_out * r_k
                    zz = z_tip - z_droop * 0.62
                elif l_idx == 3:
                    # Deep drooping evergreen needle curtain hanging below each branch tip!
                    rr = r_out * r_k * (0.94 if is_lobe else 0.88)
                    zz = z_tip - z_droop * 1.28 - (0.58 if is_lobe else 0.26)
                else:
                    rr = max(0.20, r_out * 0.20)
                    zz = z_under_hub
                ring.append(bm.verts.new((ox + rr * ca, oy + rr * sa, max(1.4, zz))))
            loop_rings.append(ring)

        if is_crown:
            apex_v = bm.verts.new((ox, oy, z_top))
            r1 = loop_rings[1]
            for i in range(n_pts):
                ni = (i + 1) % n_pts
                f = bm.faces.new((apex_v, r1[i], r1[ni]))
                f.material_index = 0
                f.smooth = True
                u0 = 0.02 + 0.66 * ((i % 4) / 4.0)
                u1 = 0.02 + 0.66 * (((i % 4) + 1) / 4.0)
                for loop, uv in zip(f.loops, [(0.5 * (u0 + u1), 0.97), (u0, loop_vs[1]), (u1, loop_vs[1])]):
                    loop[uv_layer].uv = uv
            start_band = 1
        else:
            start_band = 0

        for b_i in range(start_band, 4):
            ra = loop_rings[b_i]
            rb = loop_rings[b_i + 1]
            va = loop_vs[b_i]
            vb = loop_vs[b_i + 1]
            for i in range(n_pts):
                ni = (i + 1) % n_pts
                f = bm.faces.new((ra[i], rb[i], rb[ni], ra[ni]))
                f.material_index = 0
                # Smooth organic pillowy snow caps and curved drooping evergreen needles!
                f.smooth = True
                u0 = 0.02 + 0.66 * ((i % 4) / 4.0)
                u1 = 0.02 + 0.66 * (((i % 4) + 1) / 4.0)
                for loop, uv in zip(f.loops, [(u0, va), (u0, vb), (u1, vb), (u1, va)]):
                    loop[uv_layer].uv = uv

    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("SnowPine_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat_atlas)

    obj = bpy.data.objects.new("SnowPine", mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def render_snow_pine_closeup(obj):
    configure_cycles_render(res_x=1024, res_y=1024, samples=48)
    scene = bpy.context.scene
    scene.view_settings.exposure = 0.02

    world = bpy.data.worlds.new("PineSkyWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.24, 0.38, 0.60, 1.0)
    bg.inputs["Strength"].default_value = 0.80
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    temp_objs = []

    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=4, y_segments=4, size=120.0)
    m_g = bpy.data.meshes.new("TmpPineSnowGround")
    bm_g.to_mesh(m_g)
    bm_g.free()
    mat_g = build_solid_material("TmpPineSnowMat", (0.80, 0.87, 0.96), rough=0.58, metal=0.0)
    m_g.materials.append(mat_g)
    o_g = bpy.data.objects.new("TmpPineSnowGround", m_g)
    o_g.location = Vector((0.0, 0.0, -0.02))
    scene.collection.objects.link(o_g)
    temp_objs.append(o_g)

    sun_d = bpy.data.lights.new("WinterSun", type="SUN")
    sun_d.energy = 4.2
    sun_d.color = (1.0, 0.97, 0.93)
    sun_d.angle = math.radians(1.4)
    sun_o = bpy.data.objects.new("WinterSun", sun_d)
    scene.collection.objects.link(sun_o)
    sun_o.rotation_euler = Vector((-0.58, 0.52, -0.62)).normalized().to_track_quat("-Z", "Y").to_euler()
    temp_objs.append(sun_o)

    rim_d = bpy.data.lights.new("ArcticRim", type="SUN")
    rim_d.energy = 1.0
    rim_d.color = (0.60, 0.80, 1.0)
    rim_o = bpy.data.objects.new("ArcticRim", rim_d)
    scene.collection.objects.link(rim_o)
    rim_o.rotation_euler = Vector((0.62, -0.60, -0.48)).normalized().to_track_quat("-Z", "Y").to_euler()
    temp_objs.append(rim_o)

    cam_d = bpy.data.cameras.new("PineCam")
    cam_d.lens = 45.0
    cam_o = bpy.data.objects.new("PineCam", cam_d)
    scene.collection.objects.link(cam_o)
    cam_o.location = Vector((-16.5, -28.5, 11.2))
    look_at(cam_o, (0.0, 0.0, 11.6))
    scene.camera = cam_o
    temp_objs.append(cam_o)

    out_png = os.path.join(RENDER_DIR, "snow_pine_closeup.png")
    scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)
    print("Rendered Snow Pine audit:", out_png)

    for to in temp_objs:
        bpy.data.objects.remove(to, do_unlink=True)


def build_asset_snow_pine():
    t0 = time.time()
    clear_scene()
    pine_tex = generate_pine_atlas_textures()
    mat_atlas = build_pbr_material("Mat_SnowPine_Atlas", pine_tex, emit_strength=0.0, normal_strength=1.15)
    obj = build_snow_pine_mesh(mat_atlas)

    xs = [v.co.x for v in obj.data.vertices]
    ys = [v.co.y for v in obj.data.vertices]
    zs = [v.co.z for v in obj.data.vertices]
    print(
        "SnowPine Godot bounds: X=[%.2f, %.2f] Y=[%.2f, %.2f] (H=%.2fm) Z=[%.2f, %.2f]"
        % (min(xs), max(xs), min(zs), max(zs), max(zs) - min(zs), -max(ys), -min(ys))
    )

    render_snow_pine_closeup(obj)

    out_glb = os.path.join(ENV_DIR, "snow_pine.glb")
    export_glb(out_glb, [obj], image_quality=85)
    verts, tris = count_mesh_stats([obj])
    sz_kb = os.path.getsize(out_glb) / 1024.0
    print(
        "EXPORTED SNOW_PINE: %s | %.1f KB | verts=%d | tris=%d | mats=%d | %.1fs"
        % (out_glb, sz_kb, verts, tris, len(obj.data.materials), time.time() - t0)
    )
    assert 600 <= tris <= 950, "SnowPine tris outside 600-950 range: %d" % tris


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------
def main():
    argv = sys.argv
    only = None
    if "--only" in argv:
        idx = argv.index("--only")
        if idx + 1 < len(argv):
            only = argv[idx + 1].strip().lower()

    if only in (None, "ds2"):
        build_asset_ds2()
    if only in (None, "oscillator"):
        build_asset_oscillator()
    if only in (None, "pine"):
        build_asset_snow_pine()


if __name__ == "__main__":
    main()
