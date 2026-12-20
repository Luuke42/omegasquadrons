# Build v0.17.0 Film-Reference AAA Blender 5.3.1 Environment Assets
# Deliverables:
#   1. assets/env/mandalore_sundari_dome.glb (42k-62k tris, 10x megacity density, extent ~2.18, Y=0 datum)
#   2. assets/env/jakku_crashed_isd.glb      (28k-42k tris, Crashed ISD Inflictor + barchan sand, Y=0 flush)
#   3. assets/hangars/rebel_briefing_room.glb (18k-28k tris, Home One Briefing Room, 24x18x9.5m, Y=0 floor)
# Cycles Audit Renders (scratch/v0170_env_renders):
#   1. mandalore_megacity_ref.png
#   2. mandalore_megacity_canyon.png
#   3. jakku_crashed_isd_ref.png
#   4. rebel_briefing_room_wide.png
#   5. rebel_briefing_room_table.png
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
HANGAR_DIR = os.path.join(ROOT_DIR, "assets", "hangars")
TERRAIN_DIR = os.path.join(ROOT_DIR, "assets", "terrain")
SCRATCH_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch"
)
RENDER_DIR = os.path.join(SCRATCH_DIR, "v0170_env_renders")
TEX_DIR = os.path.join(RENDER_DIR, "tex_tmp")

os.makedirs(ENV_DIR, exist_ok=True)
os.makedirs(HANGAR_DIR, exist_ok=True)
os.makedirs(RENDER_DIR, exist_ok=True)
os.makedirs(TEX_DIR, exist_ok=True)


# ---------------------------------------------------------------------------
# Common Utilities, Noise & 2048px PBR Texture Helpers
# ---------------------------------------------------------------------------
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def save_jpg(path, arr_u8, quality=88, subsampling=2):
    Image.fromarray(arr_u8, mode="RGB").save(
        path, format="JPEG", quality=quality, subsampling=subsampling, optimize=True
    )


def save_png_rgba(path, arr_u8):
    Image.fromarray(arr_u8, mode="RGBA").save(path, format="PNG", optimize=True)


def make_uv_grid(w, h):
    u = (np.arange(w, dtype=np.float32) + 0.5) / w
    v = 1.0 - (np.arange(h, dtype=np.float32) + 0.5) / h
    return np.meshgrid(u, v)


def _make_perm(seed=1703):
    rng = np.random.default_rng(seed)
    p = np.arange(256, dtype=np.int32)
    rng.shuffle(p)
    return np.concatenate([p, p])


PERM = _make_perm(1703)


def hash2(ix, iy, salt=17):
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
        total += amp * noise2_tile(u, v, px, py, salt + i * 41)
        norm += amp
        px *= 2
        py *= 2
        amp *= 0.5
    return total / norm


def ridge2_tile(u, v, base_px, base_py, octaves=4, salt=0):
    total = np.zeros_like(u, dtype=np.float32)
    amp = 0.5
    norm = 0.0
    px, py = int(base_px), int(base_py)
    for i in range(octaves):
        n = noise2_tile(u, v, px, py, salt + i * 53)
        r = 1.0 - np.abs(2.0 * n - 1.0)
        total += amp * (r * r)
        norm += amp
        px *= 2
        py *= 2
        amp *= 0.5
    return total / norm


def height_to_normal(ht, strength=6.0):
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


def pack_orm(ao, rough, metal):
    return np.stack(
        [
            np.clip(ao * 255.0, 0, 255),
            np.clip(rough * 255.0, 0, 255),
            np.clip(metal * 255.0, 0, 255),
        ],
        axis=-1,
    ).astype(np.uint8)


def build_pbr_material(
    name,
    tex_paths,
    emit_strength=0.0,
    normal_strength=1.0,
    double_sided=False,
    alpha_blend=False,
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
    t_alb.location = (-360, 280)
    img_alb = bpy.data.images.load(tex_paths["alb"])
    img_alb.colorspace_settings.name = "sRGB"
    img_alb.pack()
    t_alb.image = img_alb
    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    if alpha_blend:
        nt.links.new(t_alb.outputs["Alpha"], bsdf.inputs["Alpha"])
        if hasattr(mat, "blend_method"):
            mat.blend_method = "BLEND"
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "BLENDED"
        bsdf.inputs["Roughness"].default_value = 0.15
        bsdf.inputs["Metallic"].default_value = 0.0

    if "orm" in tex_paths:
        t_orm = nt.nodes.new("ShaderNodeTexImage")
        t_orm.location = (-360, 20)
        img_orm = bpy.data.images.load(tex_paths["orm"])
        img_orm.colorspace_settings.name = "Non-Color"
        img_orm.pack()
        t_orm.image = img_orm

        sep = nt.nodes.new("ShaderNodeSeparateColor")
        sep.location = (-60, 20)
        nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    if "nrm" in tex_paths:
        t_nrm = nt.nodes.new("ShaderNodeTexImage")
        t_nrm.location = (-360, -240)
        img_nrm = bpy.data.images.load(tex_paths["nrm"])
        img_nrm.colorspace_settings.name = "Non-Color"
        img_nrm.pack()
        t_nrm.image = img_nrm

        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.location = (-40, -240)
        nmap.inputs["Strength"].default_value = normal_strength
        nt.links.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if "emi" in tex_paths and emit_strength > 0.0:
        t_emi = nt.nodes.new("ShaderNodeTexImage")
        t_emi.location = (-360, -500)
        img_emi = bpy.data.images.load(tex_paths["emi"])
        img_emi.colorspace_settings.name = "sRGB"
        img_emi.pack()
        t_emi.image = img_emi
        nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emit_strength

    return mat


def look_at(cam_obj, target_pt):
    direction = Vector(target_pt) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def configure_cycles_render(res_x=1280, res_y=720, samples=40):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transmission_bounces = 2
    scene.cycles.transparent_max_bounces = 4
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.image_settings.file_format = "PNG"
    vt_items = [e.identifier for e in scene.view_settings.bl_rna.properties["view_transform"].enum_items]
    scene.view_settings.view_transform = "AgX" if "AgX" in vt_items else "Filmic"
    scene.view_settings.exposure = 0.0


def export_glb(filepath, objs, image_quality=86):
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


def compute_godot_aabb(objs):
    # Blender (bx, by, bz) -> Godot (bx, bz, -by)
    min_x, max_x = 1e9, -1e9
    min_y, max_y = 1e9, -1e9
    min_z, max_z = 1e9, -1e9
    for o in objs:
        if o.type != "MESH":
            continue
        mw = o.matrix_world
        for v in o.data.vertices:
            p = mw @ v.co
            gx, gy, gz = p.x, p.z, -p.y
            if gx < min_x:
                min_x = gx
            if gx > max_x:
                max_x = gx
            if gy < min_y:
                min_y = gy
            if gy > max_y:
                max_y = gy
            if gz < min_z:
                min_z = gz
            if gz > max_z:
                max_z = gz
    return (min_x, max_x, min_y, max_y, min_z, max_z)


def g2b(gx, gy, gz):
    """Convert Godot (X right, Y up, Z back) -> Blender (X right, Y forward=-Z, Z up=Y)."""
    return Vector((gx, -gz, gy))


# ---------------------------------------------------------------------------
# BMesh Geometric Building Primitives (With Clean Local UVs & Bevels)
# ---------------------------------------------------------------------------
def _apply_local_box_uv(faces, uv_layer, inv_mat4, u_scale, v_scale, u_off=0.0, v_off=0.0):
    inv_r = inv_mat4.to_3x3()
    for f in faces:
        n_loc = (inv_r @ f.normal).normalized()
        ax, ay, az = abs(n_loc.x), abs(n_loc.y), abs(n_loc.z)
        for loop in f.loops:
            p = inv_mat4 @ loop.vert.co
            if az >= ax and az >= ay:
                loop[uv_layer].uv = (p.x * u_scale + u_off, p.y * v_scale + v_off)
            elif ax >= ay and ax >= az:
                loop[uv_layer].uv = (p.y * u_scale + u_off, p.z * v_scale + v_off)
            else:
                loop[uv_layer].uv = (p.x * u_scale + u_off, p.z * v_scale + v_off)


def bm_add_bevel_box(
    bm,
    uv_layer,
    mat4,
    sx,
    sy,
    sz,
    bevel_amt=0.0,
    mat_idx=0,
    uv_scale=(3.5, 3.5),
    uv_off=(0.0, 0.0),
    top_mat_idx=None,
):
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    for v in verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    if bevel_amt > 1e-5:
        edges = list({e for v in verts for e in v.link_edges})
        ret_b = bmesh.ops.bevel(
            bm, geom=edges, offset=bevel_amt, segments=1, affect="EDGES", clamp_overlap=True
        )
        verts = list({v for v in verts if v.is_valid} | {v for v in ret_b["verts"] if v.is_valid})
    faces = list({f for v in verts for f in v.link_faces})
    for v in verts:
        v.co = mat4 @ v.co
    inv_m = mat4.inverted_safe()
    inv_r = inv_m.to_3x3()
    for f in faces:
        f.smooth = False
        f.normal_update()
        if top_mat_idx is not None:
            n_loc = (inv_r @ f.normal).normalized()
            f.material_index = top_mat_idx if abs(n_loc.z) > 0.55 else mat_idx
        else:
            f.material_index = mat_idx
    _apply_local_box_uv(faces, uv_layer, inv_m, uv_scale[0], uv_scale[1], uv_off[0], uv_off[1])
    return faces


def bm_add_sheared_tower_tier(
    bm,
    uv_layer,
    mat4,
    bx0,
    by0,
    bx1,
    by1,
    h,
    shear_dx=0.0,
    shear_dy=0.0,
    jagged_seed=0,
    bevel_amt=0.002,
    mat_idx=2,
    roof_mat_idx=0,
    uv_scale=(6.5, 7.2),
    uv_off=(0.0, 0.0),
    chamfer_ratio=0.76,
):
    """Build a beveled chamfered Mandalorian Cubist building tier where walls get mat_idx
    and roof/parapet faces strictly get roof_mat_idx (NEVER windows on roofs!)."""
    rng = random.Random(jagged_seed)
    hx0, hy0 = bx0 * 0.5, by0 * 0.5
    hx1, hy1 = bx1 * 0.5, by1 * 0.5

    def top_z(x, y):
        z = h + shear_dx * (x / max(hx1, 1e-4)) + shear_dy * (y / max(hy1, 1e-4))
        if jagged_seed != 0:
            z += rng.uniform(-0.075 * h, 0.075 * h)
        return max(0.010, z)

    c0x, c0y = hx0 * chamfer_ratio, hy0 * chamfer_ratio
    c1x, c1y = hx1 * chamfer_ratio, hy1 * chamfer_ratio
    bot_xy = [
        (-c0x, -hy0), (c0x, -hy0), (hx0, -c0y), (hx0, c0y),
        (c0x, hy0), (-c0x, hy0), (-hx0, c0y), (-hx0, -c0y),
    ]
    top_xy = [
        (-c1x, -hy1), (c1x, -hy1), (hx1, -c1y), (hx1, c1y),
        (c1x, hy1), (-c1x, hy1), (-hx1, c1y), (-hx1, -c1y),
    ]
    v_bot = [bm.verts.new((x, y, 0.0)) for (x, y) in bot_xy]
    v_top = [bm.verts.new((x, y, top_z(x, y))) for (x, y) in top_xy]

    side_faces = []
    n = len(bot_xy)
    for i in range(n):
        ni = (i + 1) % n
        side_faces.append(bm.faces.new([v_bot[i], v_bot[ni], v_top[ni], v_top[i]]))
    f_bot = bm.faces.new(list(reversed(v_bot)))
    f_top = bm.faces.new(v_top)
    faces = side_faces + [f_bot, f_top]

    verts = list(v_bot) + list(v_top)
    if bevel_amt > 1e-5:
        top_edges = [e for e in list({e for f in faces for e in f.edges}) if all(v in v_top for v in e.verts)]
        if top_edges:
            ret_b = bmesh.ops.bevel(
                bm, geom=top_edges, offset=bevel_amt, segments=1, affect="EDGES", clamp_overlap=True
            )
            verts = list({v for v in verts if v.is_valid} | {v for v in ret_b["verts"] if v.is_valid})
            faces = list({f for v in verts for f in v.link_faces})

    for v in verts:
        v.co = mat4 @ v.co
    inv_m = mat4.inverted_safe()
    inv_r = inv_m.to_3x3()
    for f in faces:
        f.smooth = False
        f.normal_update()
        n_loc = (inv_r @ f.normal).normalized()
        if abs(n_loc.z) > 0.45:
            f.material_index = roof_mat_idx
        else:
            f.material_index = mat_idx
    _apply_local_box_uv(faces, uv_layer, inv_m, uv_scale[0], uv_scale[1], uv_off[0], uv_off[1])
    return faces


def bm_add_beam(bm, uv_layer, p0, p1, w, h, mat_idx=1, uv_u_scale=7.0, uv_v_scale=12.0, twist_deg=0.0, taper=1.0):
    v0 = Vector(p0)
    v1 = Vector(p1)
    diff = v1 - v0
    length = diff.length
    if length < 1e-5:
        return []
    fwd = diff / length
    ref = Vector((0.0, 0.0, 1.0)) if abs(fwd.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    rt = ref.cross(fwd).normalized()
    up = fwd.cross(rt).normalized()

    hw, hh = w * 0.5, h * 0.5
    prof = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
    tw = math.radians(twist_deg)
    ct, st = math.cos(tw), math.sin(tw)

    ring0 = []
    ring1 = []
    for px, py in prof:
        ring0.append(bm.verts.new(v0 + rt * px + up * py))
        px1 = (px * ct - py * st) * taper
        py1 = (px * st + py * ct) * taper
        ring1.append(bm.verts.new(v1 + rt * px1 + up * py1))

    faces = []
    for i in range(4):
        ni = (i + 1) % 4
        f = bm.faces.new([ring0[i], ring0[ni], ring1[ni], ring1[i]])
        f.material_index = mat_idx
        f.smooth = False
        u0 = 0.0
        u1 = length * uv_u_scale
        v_a = (i * 0.25) * uv_v_scale * (w + h)
        v_b = ((i + 1) * 0.25) * uv_v_scale * (w + h)
        f.loops[0][uv_layer].uv = (u0, v_a)
        f.loops[1][uv_layer].uv = (u0, v_b)
        f.loops[2][uv_layer].uv = (u1, v_b)
        f.loops[3][uv_layer].uv = (u1, v_a)
        faces.append(f)

    f0 = bm.faces.new(list(reversed(ring0)))
    f1 = bm.faces.new(ring1)
    for fc in (f0, f1):
        fc.material_index = mat_idx
        fc.smooth = False
        for li, lp in enumerate(fc.loops):
            lp[uv_layer].uv = (0.1 + 0.1 * (li & 1), 0.1 + 0.1 * ((li >> 1) & 1))
        faces.append(fc)
    return faces


def bm_add_bent_girder(bm, uv_layer, p_start, seg_vecs, w0, h0, mat_idx=1):
    cur = Vector(p_start)
    n = len(seg_vecs)
    for idx, sv in enumerate(seg_vecs):
        nxt = cur + Vector(sv)
        sc = 1.0 - 0.55 * (idx / float(max(1, n)))
        taper = 0.65 if idx == n - 1 else 0.85
        bm_add_beam(bm, uv_layer, cur, nxt, w0 * sc, h0 * sc, mat_idx=mat_idx, twist_deg=18.0 * (idx + 1), taper=taper)
        cur = nxt


def bm_add_torn_shard(bm, uv_layer, p_anchor, v_down, v_side, length, width, thick=0.005, mat_idx=0):
    a = Vector(p_anchor)
    d = Vector(v_down).normalized()
    s = Vector(v_side).normalized()
    n = d.cross(s).normalized()
    if n.length < 1e-5:
        return
    pts = [
        a - s * (width * 0.50),
        a + s * (width * 0.50),
        a + s * (width * 0.36) + d * (length * 0.58),
        a + s * (width * 0.08) + d * length,
        a - s * (width * 0.32) + d * (length * 0.72),
    ]
    vf = [bm.verts.new(p + n * (thick * 0.5)) for p in pts]
    vb = [bm.verts.new(p - n * (thick * 0.5)) for p in pts]
    ff = bm.faces.new(vf)
    fb = bm.faces.new(list(reversed(vb)))
    for fc in (ff, fb):
        fc.material_index = mat_idx
        fc.smooth = False
        for i, lp in enumerate(fc.loops):
            lp[uv_layer].uv = (0.2 * (i % 3), 0.25 * (i // 2))
    m = len(pts)
    for i in range(m):
        ni = (i + 1) % m
        fe = bm.faces.new([vf[i], vb[i], vb[ni], vf[ni]])
        fe.material_index = mat_idx
        fe.smooth = False
        for li, lp in enumerate(fe.loops):
            lp[uv_layer].uv = (0.1 * (li & 1), 0.1 * ((li >> 1) & 1))


def bm_add_swept_profile(
    bm, uv_layer, points, normals_out, profile_2d, mat_idx=1, uv_u_scale=5.0, uv_v_scale=8.0, cap_ends=True, smooth=False, scale_along=None
):
    n_pts = len(points)
    n_prof = len(profile_2d)
    if n_pts < 2 or n_prof < 3:
        return []

    rings = []
    arc_lens = [0.0]
    for i in range(1, n_pts):
        arc_lens.append(arc_lens[-1] + (points[i] - points[i - 1]).length)

    p_perim = [0.0]
    for j in range(n_prof):
        a = profile_2d[j]
        b = profile_2d[(j + 1) % n_prof]
        p_perim.append(p_perim[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))

    for i in range(n_pts):
        if i == 0:
            tan = (points[1] - points[0]).normalized()
        elif i == n_pts - 1:
            tan = (points[-1] - points[-2]).normalized()
        else:
            tan = (points[i + 1] - points[i - 1]).normalized()
        nout = normals_out[i]
        nout = nout - tan * nout.dot(tan)
        if nout.length < 1e-5:
            ref = Vector((0.0, 0.0, 1.0)) if abs(tan.z) < 0.9 else Vector((1.0, 0.0, 0.0))
            nout = ref.cross(tan).normalized()
        else:
            nout.normalize()
        side = tan.cross(nout).normalized()
        sc = scale_along[i] if scale_along is not None else 1.0

        ring = []
        for (pr, ps) in profile_2d:
            ring.append(bm.verts.new(points[i] + nout * (pr * sc) + side * (ps * sc)))
        rings.append(ring)

    faces = []
    for i in range(n_pts - 1):
        u0 = arc_lens[i] * uv_u_scale
        u1 = arc_lens[i + 1] * uv_u_scale
        r0 = rings[i]
        r1 = rings[i + 1]
        for j in range(n_prof):
            nj = (j + 1) % n_prof
            v0 = p_perim[j] * uv_v_scale
            v1 = p_perim[j + 1] * uv_v_scale
            f = bm.faces.new([r0[j], r0[nj], r1[nj], r1[j]])
            f.material_index = mat_idx
            f.smooth = smooth
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u0, v1)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u1, v0)
            faces.append(f)

    if cap_ends:
        f_start = bm.faces.new(list(reversed(rings[0])))
        f_end = bm.faces.new(rings[-1])
        for fc in (f_start, f_end):
            fc.material_index = mat_idx
            fc.smooth = False
            for j, lp in enumerate(fc.loops):
                px, py = profile_2d[j % n_prof]
                lp[uv_layer].uv = (px * uv_v_scale + 0.5, py * uv_v_scale + 0.5)
            faces.append(fc)
    return faces


def bm_add_catenary_cable(bm, uv_layer, p0, p1, sag, radius, segs=8, sides=6, mat_idx=2):
    """Build a sagging catenary cable or torn wire between p0 and p1."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    pts = []
    norms = []
    for i in range(segs + 1):
        t = i / float(segs)
        p = v0.lerp(v1, t)
        p.z -= sag * 4.0 * t * (1.0 - t)
        pts.append(p)
        norms.append(Vector((0.0, 0.0, 1.0)))
    prof = [(radius * math.cos(math.tau * k / sides), radius * math.sin(math.tau * k / sides)) for k in range(sides)]
    return bm_add_swept_profile(bm, uv_layer, pts, norms, prof, mat_idx=mat_idx, uv_u_scale=4.0, uv_v_scale=10.0, cap_ends=True, smooth=True)


def bm_add_rubble_mound(bm, uv_layer, center, rx, ry, rz, seed, mat_idx=3, uv_scale=4.2, floor_clamp_z=-0.015, subdiv=2):
    rng = random.Random(seed)
    ret = bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0)
    verts = ret["verts"]
    rot_z = rng.uniform(0.0, math.tau)
    cz, sz = math.cos(rot_z), math.sin(rot_z)
    for v in verts:
        p = v.co
        n1 = math.sin(p.x * 5.7 + seed) * math.cos(p.y * 4.9 - seed * 0.7)
        n2 = math.sin((p.x + p.y) * 9.3 + p.z * 6.7 + seed * 1.3)
        disp = 1.0 + 0.28 * n1 + 0.16 * n2
        lx = p.x * rx * disp
        ly = p.y * ry * disp
        if p.z < -0.15:
            lz = floor_clamp_z
        else:
            lz = max(floor_clamp_z, (p.z + 0.15) / 1.15 * rz * (0.78 + 0.42 * abs(n1)))
        wx = center[0] + lx * cz - ly * sz
        wy = center[1] + lx * sz + ly * cz
        wz = max(floor_clamp_z, center[2] + lz)
        v.co = Vector((wx, wy, wz))
    faces = list({f for v in verts for f in v.link_faces})
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
        f.normal_update()
        for lp in f.loops:
            c = lp.vert.co
            lp[uv_layer].uv = (c.x * uv_scale + c.z * uv_scale * 0.5, c.y * uv_scale)
    return faces


def bm_add_lathe(bm, uv_layer, mat4, prof_rz_m, segs=36, smooth=True, cap_bot=False, cap_top=False, u_tiles=2.0):
    """Lathe a profile [(r, z, mat_idx, v_coord), ...] around local Z axis."""
    rings = []
    for (r, z, mi, vc) in prof_rz_m:
        ring = []
        for s in range(segs):
            a = math.tau * s / segs
            p = mat4 @ Vector((r * math.cos(a), r * math.sin(a), z))
            ring.append(bm.verts.new(p))
        rings.append((ring, mi, vc))

    faces = []
    for pi in range(len(rings) - 1):
        r0, mi0, v0 = rings[pi]
        r1, mi1, v1 = rings[pi + 1]
        z_flat = abs(prof_rz_m[pi][1] - prof_rz_m[pi + 1][1]) < 1e-4
        for s in range(segs):
            ns = (s + 1) % segs
            f = bm.faces.new([r0[s], r0[ns], r1[ns], r1[s]])
            f.material_index = mi0
            f.smooth = smooth and (not z_flat)
            u0 = u_tiles * s / segs
            u1 = u_tiles * (s + 1) / segs
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)
            faces.append(f)

    if cap_bot and prof_rz_m[0][0] > 1e-4:
        fb = bm.faces.new(list(reversed(rings[0][0])))
        fb.material_index = rings[0][1]
        fb.smooth = False
        for s, lp in enumerate(fb.loops):
            a = math.tau * s / segs
            lp[uv_layer].uv = (0.5 + 0.45 * math.cos(a), 0.5 + 0.45 * math.sin(a))
        faces.append(fb)
    if cap_top and prof_rz_m[-1][0] > 1e-4:
        ft = bm.faces.new(rings[-1][0])
        ft.material_index = rings[-1][1]
        ft.smooth = False
        for s, lp in enumerate(ft.loops):
            a = math.tau * s / segs
            lp[uv_layer].uv = (0.5 + 0.45 * math.cos(a), 0.5 + 0.45 * math.sin(a))
        faces.append(ft)
    return faces


# ===========================================================================
# ASSET 1: MANDALORE SUNDARI 10x MEGACITY BIODOME (42k-62k tris, extent ~2.18)
# ===========================================================================
def generate_mandalore_textures():
    t0 = time.time()
    W, H = 2048, 2048
    uu, vv = make_uv_grid(W, H)
    paths = {}

    # 1. MandoDomeArmor (Charred beskar-steel gunmetal + beveled panels + ash frost)
    px1, py1 = 22, 16
    c1x = np.floor(uu * px1).astype(np.int32)
    c1y = np.floor(vv * py1).astype(np.int32)
    f1x = uu * px1 - c1x
    f1y = vv * py1 - c1y
    h1 = hash2(c1x, c1y, 19)

    stagger = uu + hash2(c1y, c1y, 43) * (0.5 / px1)
    c2x = np.floor(stagger * 44).astype(np.int32)
    c2y = np.floor(vv * 32).astype(np.int32)
    f2x = stagger * 44 - c2x
    f2y = vv * 32 - c2y
    h2 = hash2(c2x, c2y, 71)

    seam1 = np.minimum(np.minimum(f1x, 1.0 - f1x), np.minimum(f1y, 1.0 - f1y))
    seam2 = np.minimum(np.minimum(f2x, 1.0 - f2x), np.minimum(f2y, 1.0 - f2y))
    groove1 = np.clip((seam1 - 0.015) / 0.025, 0.0, 1.0)
    groove2 = np.clip((seam2 - 0.011) / 0.021, 0.0, 1.0)
    plate_bev = 0.58 * groove1 + 0.42 * groove2

    vent_mask = (h2 > 0.83).astype(np.float32) * np.clip((seam2 - 0.14) / 0.06, 0.0, 1.0)
    vent_slats = 0.5 + 0.5 * np.sin(f2y * math.tau * 6.0)
    vent_dep = vent_mask * (1.0 - vent_slats) * 0.48

    soot_streak = fbm2_tile(uu, vv, 24, 6, octaves=4, salt=101)
    ash_patch = fbm2_tile(uu, vv, 7, 7, octaves=5, salt=137)
    micro_grit = fbm2_tile(uu, vv, 64, 64, octaves=3, salt=173)
    blast_pit = ridge2_tile(uu, vv, 14, 14, octaves=4, salt=211)

    soot_mask = np.clip((soot_streak - 0.42) * 2.5, 0.0, 1.0)
    ash_mask = np.clip((ash_patch - 0.56) * 2.8, 0.0, 1.0) * (1.0 - 0.65 * soot_mask)
    edge_wear = np.clip((0.060 - seam1) / 0.050, 0.0, 1.0) * groove1

    base_val = 0.14 + 0.09 * h1 + 0.06 * h2 + 0.05 * micro_grit
    base_val = base_val * (1.0 - 0.55 * soot_mask) + 0.18 * ash_mask + 0.12 * edge_wear
    ao = np.clip(0.50 + 0.50 * plate_bev - 0.35 * vent_dep - 0.18 * soot_mask, 0.20, 1.0)
    r_c = np.clip(base_val * 0.91 * (0.72 + 0.28 * ao), 0.025, 0.62)
    g_c = np.clip(base_val * 0.98 * (0.72 + 0.28 * ao), 0.030, 0.66)
    b_c = np.clip(base_val * 1.08 * (0.72 + 0.28 * ao), 0.035, 0.72)
    alb_u8 = np.clip(np.stack([r_c, g_c, b_c], axis=-1) * 255.0, 0, 255).astype(np.uint8)

    ht = (
        0.48 * plate_bev
        + 0.14 * h1
        + 0.10 * h2
        - 0.34 * vent_dep
        + 0.12 * micro_grit
        - 0.16 * np.clip(blast_pit - 0.55, 0.0, 1.0)
    )
    nrm_u8 = height_to_normal(ht, strength=8.2)
    rough = np.clip(
        0.46 + 0.38 * soot_mask + 0.30 * ash_mask - 0.20 * edge_wear + 0.10 * (1.0 - plate_bev),
        0.28,
        0.92,
    )
    metal = np.clip(0.76 - 0.52 * soot_mask - 0.48 * ash_mask + 0.16 * edge_wear, 0.12, 0.90)

    p_armor = {
        "alb": os.path.join(TEX_DIR, "mando17_armor_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "mando17_armor_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "mando17_armor_orm.jpg"),
    }
    save_jpg(p_armor["alb"], alb_u8, quality=88)
    save_jpg(p_armor["nrm"], nrm_u8, quality=92, subsampling=0)
    save_jpg(p_armor["orm"], pack_orm(ao, rough, metal), quality=88)
    paths["armor"] = p_armor

    # 2. MandoDomeSteel (Dark charred riveted structural trusses & hero arch)
    band_v = (vv * 16.0) % 1.0
    rib_u = (uu * 32.0) % 1.0
    flange = np.clip((np.minimum(band_v, 1.0 - band_v) - 0.08) / 0.06, 0.0, 1.0)
    rib_g = np.clip((np.minimum(rib_u, 1.0 - rib_u) - 0.04) / 0.05, 0.0, 1.0)
    rv_x = np.abs(((uu * 128.0) % 1.0) - 0.5)
    rv_y = np.minimum(np.abs(band_v - 0.18), np.abs(band_v - 0.82))
    rivet = np.clip(1.0 - np.hypot(rv_x, rv_y * 3.0) * 4.5, 0.0, 1.0)

    grime = fbm2_tile(uu, vv, 14, 14, octaves=4, salt=251)
    scratch = fbm2_tile(uu, vv, 56, 10, octaves=3, salt=283)
    shear_glint = np.clip((scratch - 0.58) * 3.2, 0.0, 1.0)
    soot_st = np.clip((grime - 0.46) * 2.4, 0.0, 1.0)

    st_val = 0.13 + 0.08 * flange + 0.06 * rib_g + 0.15 * shear_glint - 0.08 * soot_st + 0.04 * rivet
    st_ao = np.clip(0.50 + 0.34 * flange + 0.16 * rib_g - 0.16 * soot_st, 0.22, 1.0)
    st_alb = np.stack(
        [
            np.clip(st_val * 0.92 * (0.76 + 0.24 * st_ao), 0.025, 0.60),
            np.clip(st_val * 0.97 * (0.76 + 0.24 * st_ao), 0.030, 0.64),
            np.clip(st_val * 1.06 * (0.76 + 0.24 * st_ao), 0.035, 0.68),
        ],
        axis=-1,
    )
    st_ht = 0.36 * flange + 0.28 * rib_g + 0.22 * rivet + 0.12 * scratch - 0.08 * grime
    st_rough = np.clip(0.38 + 0.38 * soot_st - 0.14 * shear_glint + 0.08 * (1.0 - flange), 0.26, 0.86)
    st_metal = np.clip(0.86 - 0.36 * soot_st + 0.08 * shear_glint, 0.38, 0.94)

    p_steel = {
        "alb": os.path.join(TEX_DIR, "mando17_steel_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "mando17_steel_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "mando17_steel_orm.jpg"),
    }
    save_jpg(p_steel["alb"], np.clip(st_alb * 255.0, 0, 255).astype(np.uint8), quality=88)
    save_jpg(p_steel["nrm"], height_to_normal(st_ht, strength=7.4), quality=92, subsampling=0)
    save_jpg(p_steel["orm"], pack_orm(st_ao, st_rough, st_metal), quality=88)
    paths["steel"] = p_steel

    # 3. MandoRuins (10x MEGACITY SCALE: 24 stories x 16 bays Mandalorian Skyscraper Facades!)
    fl_y = vv * 24.0
    fl_idx = np.floor(fl_y).astype(np.int32)
    fl_f = fl_y - fl_idx

    bay_x = uu * 16.0
    bay_idx = np.floor(bay_x).astype(np.int32)
    bay_f = bay_x - bay_idx

    mech_floor = ((fl_idx % 4) == 0)
    wy_d = np.minimum(fl_f - 0.24, 0.58 - fl_f)
    wx_d = np.minimum(bay_f - 0.12, 0.88 - bay_f)
    mull_f = (bay_f * 3.0) % 1.0
    mull_d = np.minimum(mull_f - 0.09, 0.91 - mull_f)
    win_open = np.clip(np.minimum(wy_d * 20.0, np.minimum(wx_d * 16.0, mull_d * 18.0)), 0.0, 1.0)
    win_soft = win_open * (~mech_floor).astype(np.float32)

    pilaster = np.clip(1.0 - np.minimum(bay_f, 1.0 - bay_f) * 9.5, 0.0, 1.0)
    slab_lip = np.clip(1.0 - np.abs(fl_f - 0.80) * 10.0, 0.0, 1.0)
    belt_rib = mech_floor.astype(np.float32) * (0.5 + 0.5 * np.sin(bay_f * math.tau * 2.0)) * 0.25

    b_hash = hash2(bay_idx, fl_idx, 31)
    fl_hash = hash2(fl_idx, fl_idx, 67)
    soot_plume = fbm2_tile(uu, vv, 18, 6, octaves=4, salt=311)
    r_grit = fbm2_tile(uu, vv, 56, 56, octaves=3, salt=347)
    soot_r = np.clip((soot_plume - 0.40) * 2.35, 0.0, 1.0)
    ash_r = np.clip((0.40 - soot_plume) * 2.25, 0.0, 1.0)

    wall_val = 0.145 + 0.06 * b_hash + 0.05 * fl_hash + 0.04 * r_grit + 0.055 * pilaster + 0.075 * slab_lip + 0.04 * belt_rib
    wall_val = wall_val * (1.0 - 0.52 * soot_r) + 0.11 * ash_r
    surf_val = wall_val * (1.0 - 0.89 * win_soft)
    ruin_ao = np.clip(1.0 - 0.80 * win_soft - 0.22 * soot_r + 0.10 * slab_lip, 0.12, 1.0)

    ruin_alb = np.stack(
        [
            np.clip(surf_val * 0.90, 0.015, 0.56),
            np.clip(surf_val * 0.97, 0.018, 0.60),
            np.clip(surf_val * 1.07, 0.022, 0.65),
        ],
        axis=-1,
    )
    ruin_ht = 0.54 - 0.52 * win_soft + 0.25 * slab_lip + 0.20 * pilaster + 0.08 * belt_rib + 0.05 * b_hash + 0.05 * r_grit
    ruin_rough = np.clip(0.62 + 0.26 * soot_r + 0.14 * ash_r - 0.26 * win_soft, 0.28, 0.94)
    ruin_metal = np.clip(0.50 - 0.26 * ash_r - 0.20 * soot_r + 0.22 * slab_lip + 0.14 * pilaster, 0.10, 0.78)

    # Sparse tiny localized amber interior fire embers in ~16% of gutted window bays
    sub_bay = np.floor(uu * 48.0).astype(np.int32)
    fire_cell = hash2(sub_bay, fl_idx, 199)
    fire_cluster = fbm2_tile(uu, vv, 8, 8, octaves=2, salt=227)
    lit_win = ((fire_cell > 0.81) & (fire_cluster > 0.48)).astype(np.float32)
    slit_y = np.clip(1.0 - np.abs(fl_f - 0.40) * 12.0, 0.0, 1.0)
    fire_int = lit_win * win_soft * slit_y * (0.52 + 0.48 * hash2(sub_bay, fl_idx, 241))
    ruin_emi = np.stack(
        [
            np.clip(fire_int * 1.00, 0.0, 1.0),
            np.clip(fire_int * 0.44, 0.0, 1.0),
            np.clip(fire_int * 0.10, 0.0, 1.0),
        ],
        axis=-1,
    )

    p_ruins = {
        "alb": os.path.join(TEX_DIR, "mando17_ruins_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "mando17_ruins_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "mando17_ruins_orm.jpg"),
        "emi": os.path.join(TEX_DIR, "mando17_ruins_emi.jpg"),
    }
    save_jpg(p_ruins["alb"], np.clip(ruin_alb * 255.0, 0, 255).astype(np.uint8), quality=88)
    save_jpg(p_ruins["nrm"], height_to_normal(ruin_ht, strength=8.8), quality=92, subsampling=0)
    save_jpg(p_ruins["orm"], pack_orm(ruin_ao, ruin_rough, ruin_metal), quality=88)
    save_jpg(p_ruins["emi"], np.clip(ruin_emi * 255.0, 0, 255).astype(np.uint8), quality=88)
    paths["ruins"] = p_ruins

    # 4. MandoGlassedFloor (Vitrified Beskar-Obsidian Trinitite + Radial Metropolitan Street Grids)
    cx = uu - 0.5
    cy = vv - 0.5
    rad = np.hypot(cx, cy)
    ang = np.arctan2(cy, cx)
    ring_paver = np.clip((0.5 + 0.5 * np.cos(rad * 144.0)) ** 1.7, 0.0, 1.0)
    spoke_paver = np.clip((0.5 + 0.5 * np.cos(ang * 48.0)) ** 1.8, 0.0, 1.0)
    street_grid = np.clip(ring_paver * 0.55 + spoke_paver * 0.45, 0.0, 1.0)

    crater_n = fbm2_tile(uu, vv, 14, 14, octaves=5, salt=401)
    fract_r = ridge2_tile(uu, vv, 26, 26, octaves=4, salt=433)
    fine_glass = fbm2_tile(uu, vv, 64, 64, octaves=4, salt=467)
    rubble_speck = ridge2_tile(uu, vv, 52, 52, octaves=3, salt=491)

    glass_patch = np.clip((crater_n - 0.42) * 3.0, 0.0, 1.0)
    ash_drift = np.clip((0.44 - crater_n) * 2.6, 0.0, 1.0)
    crack_line = np.clip((fract_r - 0.77) / 0.21, 0.0, 1.0)

    fl_val = 0.085 + 0.075 * glass_patch + 0.135 * ash_drift + 0.06 * street_grid + 0.065 * fine_glass + 0.05 * rubble_speck
    fl_val = fl_val * (1.0 - 0.62 * crack_line)
    fl_ao = np.clip(0.84 - 0.52 * crack_line + 0.14 * street_grid, 0.22, 1.0)

    fl_alb = np.stack(
        [
            np.clip(fl_val * 0.88, 0.024, 0.55),
            np.clip(fl_val * 0.95, 0.028, 0.58),
            np.clip(fl_val * 1.07, 0.034, 0.64),
        ],
        axis=-1,
    )
    fl_ht = 0.36 * crater_n + 0.24 * street_grid + 0.18 * fine_glass + 0.16 * rubble_speck - 0.48 * crack_line
    fl_rough = np.clip(0.50 - 0.32 * glass_patch + 0.36 * ash_drift + 0.18 * crack_line, 0.18, 0.92)
    fl_metal = np.clip(0.20 + 0.22 * glass_patch - 0.14 * ash_drift, 0.04, 0.42)

    ember_zone = np.clip((fbm2_tile(uu, vv, 7, 7, octaves=2, salt=509) - 0.56) * 4.0, 0.0, 1.0)
    fl_ember = np.clip((fract_r - 0.91) / 0.08, 0.0, 1.0) * ember_zone
    fl_emi = np.stack(
        [
            np.clip(fl_ember * 0.95, 0.0, 1.0),
            np.clip(fl_ember * 0.38, 0.0, 1.0),
            np.clip(fl_ember * 0.06, 0.0, 1.0),
        ],
        axis=-1,
    )

    p_floor = {
        "alb": os.path.join(TEX_DIR, "mando17_floor_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "mando17_floor_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "mando17_floor_orm.jpg"),
        "emi": os.path.join(TEX_DIR, "mando17_floor_emi.jpg"),
    }
    save_jpg(p_floor["alb"], np.clip(fl_alb * 255.0, 0, 255).astype(np.uint8), quality=88)
    save_jpg(p_floor["nrm"], height_to_normal(fl_ht, strength=8.8), quality=92, subsampling=0)
    save_jpg(p_floor["orm"], pack_orm(fl_ao, fl_rough, fl_metal), quality=88)
    save_jpg(p_floor["emi"], np.clip(fl_emi * 255.0, 0, 255).astype(np.uint8), quality=88)
    paths["floor"] = p_floor

    # 5. MandoMoltenSlag (Recessed warm-amber volcanic slag fissures)
    slag_n = fbm2_tile(uu, vv, 12, 24, octaves=4, salt=571)
    slag_r = ridge2_tile(uu, vv, 16, 32, octaves=3, salt=601)
    dist_center = np.abs((uu - 0.5) + 0.09 * (slag_n - 0.5))
    vein_core = np.clip(1.0 - dist_center / 0.14, 0.0, 1.0) ** 2.1
    vein_pulse = 0.58 + 0.42 * np.clip((slag_r - 0.28) * 1.8, 0.0, 1.0)
    vein = vein_core * vein_pulse

    crust_val = 0.075 + 0.07 * slag_n + 0.05 * slag_r
    slag_alb = np.stack(
        [
            np.clip(crust_val * 1.05 + 0.38 * vein, 0.024, 0.65),
            np.clip(crust_val * 0.92 + 0.16 * vein, 0.020, 0.36),
            np.clip(crust_val * 0.88 + 0.03 * vein, 0.020, 0.16),
        ],
        axis=-1,
    )
    slag_ht = 0.60 * slag_n + 0.25 * slag_r - 0.58 * vein_core
    slag_rough = np.clip(0.84 - 0.44 * vein_core, 0.34, 0.90)
    slag_metal = np.clip(0.08 + 0.08 * (1.0 - vein_core), 0.04, 0.18)
    slag_emi = np.stack(
        [
            np.clip(vein * 1.00, 0.0, 1.0),
            np.clip(vein * 0.47 + (vein ** 2) * 0.30, 0.0, 1.0),
            np.clip((vein ** 2.4) * 0.16, 0.0, 1.0),
        ],
        axis=-1,
    )

    p_slag = {
        "alb": os.path.join(TEX_DIR, "mando17_slag_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "mando17_slag_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "mando17_slag_orm.jpg"),
        "emi": os.path.join(TEX_DIR, "mando17_slag_emi.jpg"),
    }
    save_jpg(p_slag["alb"], np.clip(slag_alb * 255.0, 0, 255).astype(np.uint8), quality=88)
    save_jpg(p_slag["nrm"], height_to_normal(slag_ht, strength=7.5), quality=92, subsampling=0)
    save_jpg(p_slag["orm"], pack_orm(np.clip(0.85 - 0.25 * vein_core, 0.4, 1.0), slag_rough, slag_metal), quality=88)
    save_jpg(p_slag["emi"], np.clip(slag_emi * 255.0, 0, 255).astype(np.uint8), quality=88)
    paths["slag"] = p_slag

    print("Generated Mandalore Megacity 2048px PBR textures in %.1fs" % (time.time() - t0))
    return paths


def _dome_point(theta, phi, r_base=0.925, z_base=0.145, dome_h=0.525):
    cp = math.cos(phi)
    sp = math.sin(phi)
    r = r_base * (cp ** 0.94)
    z = z_base + dome_h * (sp ** 0.92)
    return Vector((r * math.cos(theta), r * math.sin(theta), z))


def _dome_shell_max_phi(theta_deg):
    a = theta_deg % 360.0
    if a < 78.0 or a > 242.0:
        return 0.0
    u = (a - 78.0) / 164.0
    env = math.sin(u * math.pi) ** 0.55
    p1 = 0.24 * math.exp(-((a - 134.0) / 21.0) ** 2)
    p2 = 0.30 * math.exp(-((a - 196.0) / 19.0) ** 2)
    notch = -0.18 * math.exp(-((a - 165.0) / 11.5) ** 2)
    jag = (
        0.056 * math.sin(a * 0.48 + 0.7)
        + 0.038 * math.cos(a * 1.12 - 1.2)
        + 0.022 * math.sin(a * 2.15 + 2.4)
    )
    phi_rad = (0.58 * env + p1 + p2 + notch + jag) * 1.14
    return max(0.0, min(math.radians(66.0), phi_rad))


def _perimeter_wall_height(theta_deg):
    a = theta_deg % 360.0
    if 74.0 <= a <= 248.0:
        edge_t = min((a - 74.0) / 22.0, (248.0 - a) / 22.0, 1.0)
        base_h = 0.088 + 0.082 * edge_t
        jag = 0.015 * math.sin(a * 0.23) + 0.008 * math.cos(a * 0.61)
        return base_h + jag
    else:
        dist = a if a < 74.0 else (a - 360.0)
        breach_dip = 0.038 * math.exp(-((dist + 30.0) / 36.0) ** 2)
        right_pier = 0.042 * math.exp(-((dist - 18.0) / 16.0) ** 2)
        jag = 0.011 * math.sin(a * 0.37 + 1.0) + 0.006 * math.cos(a * 0.89)
        return max(0.036, 0.078 - breach_dip + right_pier + jag)


def _floor_elevation(x, y):
    r = math.hypot(x, y)
    ang = math.atan2(y, x)
    # Concentric Sundari city plateaus stepping down to grand sunken central plaza
    if r > 0.68:
        terrace = 0.030
    elif r > 0.48:
        terrace = 0.020
    elif r > 0.28:
        terrace = 0.011
    elif r > 0.14:
        terrace = 0.004
    else:
        terrace = -0.004  # Sunken central devastated plaza!

    # Twin bombardment impact craters
    dc = math.hypot(x - 0.04, y + 0.06)
    crater = -0.022 * math.exp(-(dc / 0.19) ** 2) + 0.011 * math.exp(-((dc - 0.22) / 0.07) ** 2)
    dc2 = math.hypot(x + 0.22, y + 0.26)
    crater += -0.014 * math.exp(-(dc2 / 0.14) ** 2) + 0.007 * math.exp(-((dc2 - 0.17) / 0.05) ** 2)

    undul = 0.0055 * math.sin(x * 14.0 + y * 9.0) * math.cos(y * 11.0 - x * 7.0)
    undul += 0.003 * math.sin(ang * 6.0 + r * 18.0)
    return max(0.001, 0.018 + terrace + crater + undul)


def build_mandalore_megacity_mesh(mats):
    MAT_ARMOR = 0
    MAT_STEEL = 1
    MAT_RUINS = 2
    MAT_FLOOR = 3
    MAT_SLAG = 4

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    # -----------------------------------------------------------------------
    # 1. COLOSSAL 72-SEG OUTER BASTION RING WALL, STEPPED RAMPARTS & 36 BUTTRESSES
    # -----------------------------------------------------------------------
    n_ring = 72
    ring_verts = []
    r_outer_skirt = 1.076  # Total extent ~2.18 matching v0.16.6!
    r_talus_mid = 1.004
    r_wall_out_bot = 0.968
    r_wall_mid_step = 0.952
    r_wall_out_top = 0.934
    r_wall_in_top = 0.878
    r_wall_in_bot = 0.854
    r_inner_skirt = 0.816

    for i in range(n_ring):
        a_deg = 360.0 * i / n_ring
        a = math.radians(a_deg)
        ca, sa = math.cos(a), math.sin(a)
        wh = _perimeter_wall_height(a_deg)
        jit_out = 0.015 * math.sin(a * 9.0 + 0.5) + 0.009 * math.cos(a * 17.0)
        jit_in = 0.010 * math.cos(a * 11.0 - 0.8)
        talus_h = 0.034 + 0.016 * (0.5 + 0.5 * math.sin(a * 7.0 + 1.2))
        if wh < 0.075:
            talus_h = min(talus_h, wh * 0.52)
        step_h = talus_h + (wh - talus_h) * 0.52

        prof_rz = [
            (r_outer_skirt + jit_out, -0.018),
            (r_talus_mid + jit_out * 0.5, talus_h * 0.62),
            (r_wall_out_bot + 0.014, talus_h),
            (r_wall_mid_step, step_h),
            (r_wall_mid_step - 0.008, step_h + 0.007),
            (r_wall_out_top, wh),
            (r_wall_out_top - 0.014, wh + 0.010),
            (r_wall_in_top + 0.012, wh + 0.006),
            (r_wall_in_top, wh - 0.008),
            (r_wall_in_bot, 0.044),
            (r_inner_skirt + jit_in, -0.016),
        ]
        col = [bm.verts.new((r * ca, r * sa, z)) for (r, z) in prof_rz]
        ring_verts.append(col)

    seg_mats = [
        MAT_FLOOR, MAT_FLOOR, MAT_ARMOR, MAT_ARMOR, MAT_ARMOR,
        MAT_ARMOR, MAT_ARMOR, MAT_ARMOR, MAT_ARMOR, MAT_FLOOR,
    ]
    seg_v = [0.0, 0.22, 0.42, 0.78, 0.86, 1.20, 1.30, 1.48, 1.58, 2.08, 2.38]
    for i in range(n_ring):
        ni = (i + 1) % n_ring
        u0 = 14.0 * i / n_ring
        u1 = 14.0 * (i + 1) / n_ring
        for k in range(len(seg_mats)):
            f = bm.faces.new([ring_verts[i][k], ring_verts[i][k + 1], ring_verts[ni][k + 1], ring_verts[ni][k]])
            f.material_index = seg_mats[k]
            f.smooth = (k in (0, 1, 9))
            f.loops[0][uv_layer].uv = (u0, seg_v[k])
            f.loops[1][uv_layer].uv = (u0, seg_v[k + 1])
            f.loops[2][uv_layer].uv = (u1, seg_v[k + 1])
            f.loops[3][uv_layer].uv = (u1, seg_v[k])

    # 36 Stepped Outer Docking Buttresses & Fortress Piers
    n_butt = 36
    for bi in range(n_butt):
        a_deg = 360.0 * bi / n_butt + 2.5
        a = math.radians(a_deg)
        wh = _perimeter_wall_height(a_deg)
        norm_a = ((a_deg + 180.0) % 360.0) - 180.0
        if -48.0 < norm_a < -12.0 and (bi % 2 == 0):
            continue
        butt_h = wh * (0.98 if (74.0 <= a_deg <= 248.0) else 0.82)
        ca, sa = math.cos(a), math.sin(a)
        mat_b = Matrix.Translation(Vector((0.962 * ca, 0.962 * sa, -0.016))) @ Matrix.Rotation(a, 4, "Z")
        bm_add_sheared_tower_tier(
            bm, uv_layer, mat_b,
            bx0=0.078, by0=0.048, bx1=0.036, by1=0.030,
            h=butt_h,
            shear_dx=-0.018, shear_dy=0.0,
            jagged_seed=(bi * 17 if wh < 0.11 else 0),
            bevel_amt=0.003,
            mat_idx=MAT_ARMOR, roof_mat_idx=MAT_ARMOR,
            uv_scale=(5.0, 5.0), uv_off=(bi * 0.17, 0.0),
        )
        if wh > 0.120:
            mat_cap = Matrix.Translation(Vector((0.922 * ca, 0.922 * sa, wh - 0.012))) @ Matrix.Rotation(a, 4, "Z")
            bm_add_bevel_box(
                bm, uv_layer, mat_cap, 0.056, 0.044, 0.036, bevel_amt=0.003,
                mat_idx=MAT_ARMOR, uv_scale=(5.5, 5.5), uv_off=(bi * 0.21, 0.3)
            )
        # Outer docking wing flange on every 3rd buttress
        if bi % 3 == 0 and not (-55.0 < norm_a < -5.0):
            mat_dk = Matrix.Translation(Vector((1.015 * ca, 1.015 * sa, 0.016))) @ Matrix.Rotation(a, 4, "Z")
            bm_add_bevel_box(
                bm, uv_layer, mat_dk, 0.068, 0.072, 0.026, bevel_amt=0.003,
                mat_idx=MAT_ARMOR, uv_scale=(5.0, 5.0), uv_off=(bi * 0.11, 0.2)
            )

    # -----------------------------------------------------------------------
    # 2. 60x10 DOUBLE-WALLED GEODESIC CARAPACE (~45% REAR/LEFT SHELL)
    # -----------------------------------------------------------------------
    n_az = 60
    n_el = 10
    az_start = 80.0
    az_end = 240.0
    shell_thick = 0.024

    v_out = [[None] * (n_el + 1) for _ in range(n_az + 1)]
    v_in = [[None] * (n_el + 1) for _ in range(n_az + 1)]
    hole_cells = set()
    for ia in range(n_az):
        a_mid = az_start + (az_end - az_start) * (ia + 0.5) / n_az
        if 152.0 < a_mid < 170.0:
            hole_cells.add((ia, 6))
            hole_cells.add((ia, 7))
        if 108.0 < a_mid < 121.0:
            hole_cells.add((ia, 6))
            hole_cells.add((ia, 7))
        if 204.0 < a_mid < 216.0:
            hole_cells.add((ia, 5))
            hole_cells.add((ia, 6))

    for ia in range(n_az + 1):
        a_deg = az_start + (az_end - az_start) * ia / n_az
        a = math.radians(a_deg)
        max_p = max(math.radians(6.0), _dome_shell_max_phi(a_deg))
        for ie in range(n_el + 1):
            frac = ie / float(n_el)
            phi = max_p * frac
            curl = 0.020 * ((frac - 0.72) / 0.28) ** 2 * math.sin(a * 13.0 + 0.6) if frac > 0.72 else 0.0
            p_out = _dome_point(a, phi, r_base=0.930 + curl, z_base=0.142, dome_h=0.520)
            n_in = (Vector((0.0, 0.0, 0.14)) - p_out).normalized()
            p_in = p_out + n_in * shell_thick
            v_out[ia][ie] = bm.verts.new(p_out)
            v_in[ia][ie] = bm.verts.new(p_in)

    def is_alive(ia, ie):
        return (0 <= ia < n_az) and (0 <= ie < n_el) and ((ia, ie) not in hole_cells)

    for ia in range(n_az):
        for ie in range(n_el):
            if not is_alive(ia, ie):
                continue
            o00, i00 = v_out[ia][ie], v_in[ia][ie]
            o10, i10 = v_out[ia + 1][ie], v_in[ia + 1][ie]
            o11, i11 = v_out[ia + 1][ie + 1], v_in[ia + 1][ie + 1]
            o01, i01 = v_out[ia][ie + 1], v_in[ia][ie + 1]

            u0 = ia * 0.20
            u1 = (ia + 1) * 0.20
            v0 = ie * 0.26
            v1 = (ie + 1) * 0.26

            fo = bm.faces.new([o00, o10, o11, o01])
            fo.material_index = MAT_ARMOR
            fo.smooth = False
            fo.loops[0][uv_layer].uv = (u0, v0)
            fo.loops[1][uv_layer].uv = (u1, v0)
            fo.loops[2][uv_layer].uv = (u1, v1)
            fo.loops[3][uv_layer].uv = (u0, v1)

            fi = bm.faces.new([i00, i01, i11, i10])
            fi.material_index = MAT_STEEL
            fi.smooth = False
            fi.loops[0][uv_layer].uv = (u0, v0)
            fi.loops[1][uv_layer].uv = (u0, v1)
            fi.loops[2][uv_layer].uv = (u1, v1)
            fi.loops[3][uv_layer].uv = (u1, v0)

            def add_edge_cap(a_o, b_o, b_i, a_i):
                fe = bm.faces.new([a_o, b_o, b_i, a_i])
                fe.material_index = MAT_STEEL
                fe.smooth = False
                for li, lp in enumerate(fe.loops):
                    lp[uv_layer].uv = (0.25 * (li & 1), 0.15 * ((li >> 1) & 1))

            if not is_alive(ia, ie + 1):
                add_edge_cap(o01, o11, i11, i01)
            if not is_alive(ia, ie - 1):
                add_edge_cap(o10, o00, i00, i10)
            if not is_alive(ia + 1, ie):
                add_edge_cap(o10, o11, i11, i10)
            if not is_alive(ia - 1, ie):
                add_edge_cap(o01, o00, i00, i01)

    # Torn jagged durasteel shards along the serrated dome breach crest
    rng_sh = random.Random(17077)
    for ia in range(2, n_az - 1, 2):
        a_deg = az_start + (az_end - az_start) * ia / n_az
        a = math.radians(a_deg)
        p_crest = v_out[ia][n_el].co
        side_v = Vector((-math.sin(a), math.cos(a), 0.0))
        up_dir = (Vector((-math.cos(a) * 0.45, -math.sin(a) * 0.45, 0.85))).normalized()
        if rng_sh.random() < 0.76:
            bm_add_torn_shard(
                bm, uv_layer, p_crest,
                up_dir + Vector((rng_sh.uniform(-0.22, 0.22), rng_sh.uniform(-0.22, 0.22), rng_sh.uniform(-0.30, 0.20))),
                side_v,
                length=rng_sh.uniform(0.038, 0.088),
                width=rng_sh.uniform(0.024, 0.052),
                thick=0.008,
                mat_idx=MAT_ARMOR,
            )

    # -----------------------------------------------------------------------
    # 3. DOUBLE-CHORD WARREN-TRUSS MERIDIAN RIBS, LATITUDE RINGS & HERO ARCH
    # -----------------------------------------------------------------------
    def build_geodesic_truss_rib(
        theta_deg,
        phi_start,
        phi_end,
        n_segs=10,
        chord_w=0.017,
        chord_h=0.014,
        depth=0.046,
        r_base=0.938,
        z_base=0.140,
        dome_h=0.525,
        bend_tip=None,
        fray_seed=0,
        hanging_shreds=False,
    ):
        a = math.radians(theta_deg)
        pts_out = []
        pts_in = []
        norms = []
        scales = []
        for s in range(n_segs + 1):
            t = s / float(n_segs)
            phi = phi_start + (phi_end - phi_start) * t
            p = _dome_point(a, phi, r_base=r_base, z_base=z_base, dome_h=dome_h)
            if bend_tip is not None and t > 0.62:
                bt = ((t - 0.62) / 0.38) ** 1.8
                p = p + Vector(bend_tip) * bt
            n_out = (p - Vector((0.0, 0.0, 0.12))).normalized()
            cur_depth = depth * (1.0 - 0.42 * (t ** 1.4))
            pts_out.append(p)
            pts_in.append(p - n_out * cur_depth)
            norms.append(n_out)
            scales.append(1.0 - 0.35 * (t ** 1.5))

        cw = chord_w * 0.5
        ch = chord_h * 0.5
        prof_c = [(-ch, -cw), (ch, -cw * 0.85), (ch, cw * 0.85), (-ch, cw)]
        bm_add_swept_profile(
            bm, uv_layer, pts_out, norms, prof_c, mat_idx=MAT_STEEL, uv_u_scale=6.0, uv_v_scale=12.0, scale_along=scales
        )
        in_end = max(2, len(pts_in) - (1 if fray_seed else 0))
        prof_in = [(-ch * 0.8, -cw * 0.85), (ch * 0.8, -cw * 0.85), (ch * 0.8, cw * 0.85), (-ch * 0.8, cw * 0.85)]
        bm_add_swept_profile(
            bm, uv_layer, pts_in[:in_end], norms[:in_end], prof_in, mat_idx=MAT_STEEL,
            uv_u_scale=6.0, uv_v_scale=12.0, scale_along=scales[:in_end],
        )

        for s in range(in_end - 1):
            bm_add_beam(bm, uv_layer, pts_out[s], pts_in[s], chord_w * 0.46, chord_w * 0.46, mat_idx=MAT_STEEL)
            if s % 2 == 0:
                bm_add_beam(bm, uv_layer, pts_out[s], pts_in[s + 1], chord_w * 0.38, chord_w * 0.38, mat_idx=MAT_STEEL)
            else:
                bm_add_beam(bm, uv_layer, pts_in[s], pts_out[s + 1], chord_w * 0.38, chord_w * 0.38, mat_idx=MAT_STEEL)

        if fray_seed != 0:
            rng_f = random.Random(fray_seed)
            tip_tan = (pts_out[-1] - pts_out[-2]).normalized()
            side_v = Vector((-math.sin(a), math.cos(a), 0.0))
            for k in range(2):
                seg1 = (tip_tan * 0.85 + side_v * rng_f.uniform(-0.35, 0.35) + Vector((0, 0, rng_f.uniform(-0.3, 0.2)))).normalized() * rng_f.uniform(0.026, 0.050)
                seg2 = (seg1.normalized() + Vector((0, 0, -0.55))).normalized() * rng_f.uniform(0.020, 0.042)
                bm_add_bent_girder(bm, uv_layer, pts_out[-1 - (k % 2)], [seg1, seg2], chord_w * 0.36, chord_w * 0.28, mat_idx=MAT_STEEL)

        if hanging_shreds:
            rng_h = random.Random(fray_seed + 77)
            side_v = Vector((-math.sin(a), math.cos(a), 0.0))
            for s in range(max(3, n_segs - 4), n_segs):
                if rng_h.random() < 0.70:
                    anc = pts_in[min(s, len(pts_in) - 1)]
                    bm_add_torn_shard(
                        bm, uv_layer, anc,
                        Vector((rng_h.uniform(-0.22, 0.22), rng_h.uniform(-0.22, 0.22), -1.0)),
                        side_v,
                        length=rng_h.uniform(0.042, 0.088),
                        width=rng_h.uniform(0.020, 0.040),
                        thick=0.005,
                        mat_idx=MAT_ARMOR,
                    )
                    seg1 = Vector((rng_h.uniform(-0.02, 0.02), rng_h.uniform(-0.02, 0.02), -rng_h.uniform(0.025, 0.052)))
                    seg2 = Vector((rng_h.uniform(-0.02, 0.02), rng_h.uniform(-0.02, 0.02), -rng_h.uniform(0.020, 0.044)))
                    bm_add_bent_girder(bm, uv_layer, anc, [seg1, seg2], 0.0055, 0.0045, mat_idx=MAT_STEEL)

    meridian_angles = [82, 92, 102, 112, 122, 132, 142, 152, 162, 172, 182, 192, 202, 212, 222, 232, 240]
    for idx_m, ma in enumerate(meridian_angles):
        base_phi = _dome_shell_max_phi(ma)
        rib_phi = min(math.radians(74.0), base_phi + math.radians(6.5 + (idx_m % 3) * 4.0))
        if ma in (82, 240):
            rib_phi = math.radians(34.0)
        bend = (
            0.025 * math.cos(math.radians(ma + 50)),
            0.025 * math.sin(math.radians(ma + 50)),
            -0.024 if idx_m % 2 == 0 else 0.012,
        )
        build_geodesic_truss_rib(
            ma, phi_start=0.0, phi_end=rib_phi, n_segs=9,
            chord_w=0.016, chord_h=0.014, depth=0.044,
            bend_tip=bend, fray_seed=1000 + idx_m * 31,
            hanging_shreds=(ma in (102, 132, 162, 192, 212)),
        )

    lat_phis = [math.radians(10.0), math.radians(20.0), math.radians(31.0), math.radians(42.0), math.radians(53.0)]
    for li, lp in enumerate(lat_phis):
        for ia in range(len(meridian_angles) - 1):
            a0 = meridian_angles[ia]
            a1 = meridian_angles[ia + 1]
            pmax0 = _dome_shell_max_phi(a0) + math.radians(6.0)
            pmax1 = _dome_shell_max_phi(a1) + math.radians(6.0)
            if pmax0 >= lp and pmax1 >= lp:
                q0 = _dome_point(math.radians(a0), lp, r_base=0.938, z_base=0.140, dome_h=0.525)
                q1 = _dome_point(math.radians(a1), lp, r_base=0.938, z_base=0.140, dome_h=0.525)
                bm_add_beam(bm, uv_layer, q0, q1, 0.014, 0.012, mat_idx=MAT_STEEL)
                q0_in = q0 - (q0 - Vector((0, 0, 0.12))).normalized() * 0.040
                q1_in = q1 - (q1 - Vector((0, 0, 0.12))).normalized() * 0.040
                bm_add_beam(bm, uv_layer, q0_in, q1_in, 0.010, 0.010, mat_idx=MAT_STEEL)
                if li > 0 and (ia % 2 == 0):
                    q0_lo = _dome_point(math.radians(a0), lat_phis[li - 1], r_base=0.932, z_base=0.140, dome_h=0.525)
                    bm_add_beam(bm, uv_layer, q0_lo, q1, 0.0075, 0.0075, mat_idx=MAT_STEEL)

    # Iconic Sweeping Hero Broken Meridian Arch (24 segs, high-detail shredded Warren truss)
    hero_pts_out = []
    hero_pts_in = []
    hero_norms = []
    hero_scales = []
    hero_segs = 24
    hero_az = math.radians(156.0)
    ca_h, sa_h = math.cos(hero_az), math.sin(hero_az)
    side_h = Vector((-sa_h, ca_h, 0.0))
    for s in range(hero_segs + 1):
        t = s / float(hero_segs)
        phi = math.radians(112.0) * t
        r_m = 0.932 * math.cos(phi)
        z_m = 0.142 + 0.562 * (math.sin(min(phi, math.pi * 0.5)) ** 0.88)
        if phi > math.pi * 0.5:
            over = phi - math.pi * 0.5
            z_m = 0.142 + 0.562 * math.cos(over * 0.80) - 0.048 * (over ** 2)
        lat_off = 0.025 * math.sin(t * math.pi) + (0.022 * ((t - 0.72) / 0.28) ** 2 if t > 0.72 else 0.0)
        p = Vector((r_m * ca_h, r_m * sa_h, z_m)) + side_h * lat_off
        n_out = Vector((math.cos(phi) * ca_h, math.cos(phi) * sa_h, max(0.25, math.sin(phi)))).normalized()
        depth_t = 0.058 * (1.0 - 0.72 * (t ** 1.35))
        hero_pts_out.append(p)
        hero_pts_in.append(p - n_out * depth_t)
        hero_norms.append(n_out)
        hero_scales.append(1.15 - 0.65 * (t ** 1.35))

    bm_add_swept_profile(
        bm, uv_layer, hero_pts_out, hero_norms,
        [(-0.009, -0.012), (0.011, -0.009), (0.011, 0.009), (-0.009, 0.012)],
        mat_idx=MAT_STEEL, uv_u_scale=6.5, uv_v_scale=12.0, scale_along=hero_scales,
    )
    bm_add_swept_profile(
        bm, uv_layer, hero_pts_in[:-3], hero_norms[:-3],
        [(-0.006, -0.009), (0.006, -0.009), (0.006, 0.009), (-0.006, 0.009)],
        mat_idx=MAT_STEEL, uv_u_scale=6.5, uv_v_scale=12.0, scale_along=hero_scales[:-3],
    )
    for s in range(hero_segs - 3):
        sw = 0.0085 * hero_scales[s]
        bm_add_beam(bm, uv_layer, hero_pts_out[s], hero_pts_in[s], sw, sw, mat_idx=MAT_STEEL)
        if s % 2 == 0:
            bm_add_beam(bm, uv_layer, hero_pts_out[s], hero_pts_in[s + 1], sw * 0.78, sw * 0.78, mat_idx=MAT_STEEL)
        else:
            bm_add_beam(bm, uv_layer, hero_pts_in[s], hero_pts_out[s + 1], sw * 0.78, sw * 0.78, mat_idx=MAT_STEEL)

    rng_ha = random.Random(17111)
    for s in range(10, hero_segs):
        anc = hero_pts_in[min(s, len(hero_pts_in) - 1)]
        if s in (11, 13, 15):
            ang_tw = rng_ha.uniform(-1.1, 1.1)
            v_side_tw = (side_h * math.cos(ang_tw) + Vector((ca_h, sa_h, 0.0)) * math.sin(ang_tw)).normalized()
            v_down_tw = Vector((rng_ha.uniform(-0.35, 0.35), rng_ha.uniform(-0.35, 0.35), -1.0)).normalized()
            bm_add_torn_shard(
                bm, uv_layer, anc, v_down_tw, v_side_tw,
                length=rng_ha.uniform(0.055, 0.115),
                width=rng_ha.uniform(0.018, 0.036),
                thick=0.005, mat_idx=MAT_ARMOR,
            )
            for _ in range(2):
                seg1 = Vector((rng_ha.uniform(-0.025, 0.025), rng_ha.uniform(-0.025, 0.025), -rng_ha.uniform(0.028, 0.068)))
                seg2 = Vector((rng_ha.uniform(-0.030, 0.030), rng_ha.uniform(-0.030, 0.030), -rng_ha.uniform(0.024, 0.056)))
                bm_add_bent_girder(bm, uv_layer, anc, [seg1, seg2], 0.0055, 0.0045, mat_idx=MAT_STEEL)
        elif s >= 16 and rng_ha.random() < 0.72:
            seg1 = Vector((rng_ha.uniform(-0.014, 0.014), rng_ha.uniform(-0.014, 0.014), -rng_ha.uniform(0.016, 0.038)))
            seg2 = Vector((rng_ha.uniform(-0.014, 0.014), rng_ha.uniform(-0.014, 0.014), -rng_ha.uniform(0.012, 0.028)))
            bm_add_bent_girder(bm, uv_layer, hero_pts_out[s], [seg1, seg2], 0.004, 0.0035, mat_idx=MAT_STEEL)

    tip_p = hero_pts_out[-1]
    tip_t = (hero_pts_out[-1] - hero_pts_out[-2]).normalized()
    for k in range(3):
        s1 = (tip_t * 0.9 + Vector((rng_ha.uniform(-0.2, 0.2), rng_ha.uniform(-0.2, 0.2), rng_ha.uniform(-0.35, -0.05)))).normalized() * rng_ha.uniform(0.028, 0.052)
        s2 = (s1.normalized() + Vector((0, 0, -0.55))).normalized() * rng_ha.uniform(0.020, 0.042)
        bm_add_bent_girder(bm, uv_layer, tip_p - tip_t * (k * 0.014), [s1, s2], 0.0045, 0.0038, mat_idx=MAT_STEEL)

    # 4 Far-Right Broken Arch Stubs framing the wide-open front-right fly-through breach!
    for ma_r, p_end_d, n_sr, zb_r, bnd_r, sd_r, hs_r in (
        (18.0, 38.0, 8, 0.086, (-0.03, 0.04, -0.03), 2011, True),
        (-16.0, 24.0, 6, 0.072, (0.02, -0.04, -0.04), 2029, True),
        (54.0, 30.0, 7, 0.094, (0.04, -0.03, -0.02), 2053, False),
        (-52.0, 20.0, 5, 0.068, (-0.02, -0.03, -0.03), 2081, False),
    ):
        build_geodesic_truss_rib(
            ma_r, phi_start=0.0, phi_end=math.radians(p_end_d), n_segs=n_sr,
            chord_w=0.015, chord_h=0.013, depth=0.038, z_base=zb_r,
            bend_tip=bnd_r, fray_seed=sd_r, hanging_shreds=hs_r,
        )

    # -----------------------------------------------------------------------
    # 4. VITRIFIED CRATERED FLOOR, TERRACE CURBS & 7 MOLTEN SLAG CANYONS
    # -----------------------------------------------------------------------
    n_fl_rad = 56
    n_fl_rings = 16
    r_floor_max = 0.908
    fl_center = bm.verts.new((0.0, 0.0, _floor_elevation(0.0, 0.0)))
    fl_rings = []
    for ir in range(1, n_fl_rings + 1):
        rr = r_floor_max * (ir / float(n_fl_rings)) ** 0.92
        ring = []
        for ia in range(n_fl_rad):
            a = math.tau * ia / n_fl_rad
            x, y = rr * math.cos(a), rr * math.sin(a)
            ring.append(bm.verts.new((x, y, _floor_elevation(x, y))))
        fl_rings.append(ring)

    for ia in range(n_fl_rad):
        nia = (ia + 1) % n_fl_rad
        f = bm.faces.new([fl_center, fl_rings[0][ia], fl_rings[0][nia]])
        f.material_index = MAT_FLOOR
        f.smooth = True
        for lp in f.loops:
            p = lp.vert.co
            lp[uv_layer].uv = (p.x * 1.4 + 0.5, p.y * 1.4 + 0.5)

    for ir in range(n_fl_rings - 1):
        r0 = fl_rings[ir]
        r1 = fl_rings[ir + 1]
        for ia in range(n_fl_rad):
            nia = (ia + 1) % n_fl_rad
            f = bm.faces.new([r0[ia], r1[ia], r1[nia], r0[nia]])
            f.material_index = MAT_FLOOR
            f.smooth = True
            for lp in f.loops:
                p = lp.vert.co
                lp[uv_layer].uv = (p.x * 1.4 + 0.5, p.y * 1.4 + 0.5)

    # Stepped concentric Sundari ring-avenue terrace curbs
    rng_st = random.Random(17055)
    for r_curb, n_seg_c in ((0.155, 16), (0.345, 24), (0.610, 32)):
        for ci in range(n_seg_c):
            if rng_st.random() < 0.38:
                continue
            a0 = math.tau * ci / n_seg_c
            a1 = math.tau * (ci + 0.72) / n_seg_c
            am = 0.5 * (a0 + a1)
            cx_c = r_curb * math.cos(am)
            cy_c = r_curb * math.sin(am)
            arc_l = r_curb * (a1 - a0)
            cz_c = _floor_elevation(cx_c, cy_c)
            m_c = Matrix.Translation((cx_c, cy_c, cz_c + 0.005)) @ Matrix.Rotation(am + math.pi * 0.5, 4, "Z")
            bm_add_bevel_box(
                bm, uv_layer, m_c, arc_l, 0.018, rng_st.uniform(0.012, 0.022),
                bevel_amt=0.0, mat_idx=MAT_ARMOR, uv_scale=(5.0, 5.0)
            )

    # 7 Recessed Warm-Amber Molten Slag Canyons radiating from devastated central plaza!
    fissure_specs = [
        [(0.02, -0.05), (0.14, -0.14), (0.28, -0.22), (0.44, -0.30), (0.62, -0.38)],   # Main Breach Canyon
        [(0.04, -0.04), (0.16,  0.04), (0.30,  0.12), (0.48,  0.18), (0.66,  0.22)],   # East-North Canyon
        [(0.02, -0.06), (-0.10, -0.16), (-0.24, -0.28), (-0.38, -0.42), (-0.52, -0.54)], # SW Canyon
        [(0.00, -0.04), (-0.14,  0.04), (-0.28,  0.14), (-0.44,  0.22)],               # NW Citadel Canyon
        [(0.05, -0.07), (0.08, -0.22), (0.12, -0.40), (0.16, -0.58)],                  # South Boulevard Rift
        [(0.03, -0.02), (0.01,  0.16), (-0.02,  0.34), (-0.05,  0.54)],                # North Ceremonial Rift
        [(-0.04, -0.06), (-0.22, -0.08), (-0.40, -0.10), (-0.58, -0.12)],              # West Industrial Rift
    ]
    for f_pts in fissure_specs:
        dense = []
        for idx_p in range(len(f_pts) - 1):
            p0 = Vector((f_pts[idx_p][0], f_pts[idx_p][1], 0.0))
            p1 = Vector((f_pts[idx_p + 1][0], f_pts[idx_p + 1][1], 0.0))
            for sub in range(3):
                dense.append(p0.lerp(p1, sub / 3.0))
        dense.append(Vector((f_pts[-1][0], f_pts[-1][1], 0.0)))

        rows = []
        arc = 0.0
        arcs = []
        for k, q in enumerate(dense):
            if k > 0:
                arc += (q - dense[k - 1]).length
            arcs.append(arc)
            if k == 0:
                tan = (dense[1] - dense[0]).normalized()
            elif k == len(dense) - 1:
                tan = (dense[-1] - dense[-2]).normalized()
            else:
                tan = (dense[k + 1] - dense[k - 1]).normalized()
            side = Vector((-tan.y, tan.x, 0.0))
            taper = math.sin(math.pi * k / float(len(dense) - 1)) ** 0.52
            w_out = (0.020 + 0.008 * math.sin(k * 1.7)) * max(0.25, taper)
            w_in = w_out * 0.38
            z0 = _floor_elevation(q.x, q.y)
            p_ol = q - side * w_out
            p_il = q - side * w_in
            p_ir = q + side * w_in
            p_or = q + side * w_out
            row = [
                bm.verts.new((p_ol.x, p_ol.y, z0 - 0.002)),
                bm.verts.new((p_il.x, p_il.y, z0 + 0.0055 * taper)),
                bm.verts.new((q.x, q.y, z0 + 0.0018 * taper)),
                bm.verts.new((p_ir.x, p_ir.y, z0 + 0.0055 * taper)),
                bm.verts.new((p_or.x, p_or.y, z0 - 0.002)),
            ]
            rows.append(row)

        u_cols = [0.05, 0.34, 0.50, 0.66, 0.95]
        for k in range(len(rows) - 1):
            v0 = arcs[k] * 5.0
            v1 = arcs[k + 1] * 5.0
            for c in range(4):
                f = bm.faces.new([rows[k][c], rows[k][c + 1], rows[k + 1][c + 1], rows[k + 1][c]])
                f.material_index = MAT_SLAG
                f.smooth = False
                f.loops[0][uv_layer].uv = (u_cols[c], v0)
                f.loops[1][uv_layer].uv = (u_cols[c + 1], v0)
                f.loops[2][uv_layer].uv = (u_cols[c + 1], v1)
                f.loops[3][uv_layer].uv = (u_cols[c], v1)

    # Fallen broken geodesic girder truss sections across avenues & sunken plaza
    fallen_ribs = [
        ((-0.34, -0.52, 0.030), (-0.08, -0.58, 0.042)),
        ((0.28, -0.54, 0.032), (0.50, -0.40, 0.046)),
        ((-0.08, -0.14, 0.022), (0.12, -0.22, 0.034)),
        ((0.44, -0.12, 0.034), (0.64, -0.20, 0.048)),
        ((-0.48,  0.04, 0.030), (-0.28,  0.14, 0.040)),
        ((0.18,  0.48, 0.034), (0.38,  0.42, 0.044)),
        ((0.52, -0.34, 0.028), (0.72, -0.26, 0.042)),
        ((-0.18,  0.34, 0.030), (-0.02,  0.46, 0.040)),
    ]
    for fp0, fp1 in fallen_ribs:
        p0v = Vector(fp0)
        p1v = Vector(fp1)
        bm_add_beam(bm, uv_layer, p0v, p1v, 0.014, 0.012, mat_idx=MAT_STEEL, twist_deg=12.0)
        bm_add_beam(bm, uv_layer, p0v + Vector((0, 0.026, 0.007)), p1v + Vector((0, 0.022, -0.005)), 0.010, 0.010, mat_idx=MAT_STEEL)
        bm_add_beam(bm, uv_layer, p0v.lerp(p1v, 0.35), p0v.lerp(p1v, 0.65) + Vector((0, 0.024, 0.003)), 0.007, 0.007, mat_idx=MAT_STEEL)

    # -----------------------------------------------------------------------
    # 5. 10x METROPOLITAN MEGACITY: 200+ VARIED MULTI-TIER MANDALORIAN BUILDINGS
    # -----------------------------------------------------------------------
    # Organized into radial grand boulevards, grand sunken central plaza, concentric
    # ring avenues, inner downtown skyscraper canyons, mid-city districts, & outer industrial zone!
    def build_megacity_building(cx, cy, fw, fd, th, rot_z, archetype, seed, is_hero=False):
        rng_t = random.Random(seed)
        gz = _floor_elevation(cx, cy) - 0.014
        rot_m = Matrix.Rotation(rot_z, 4, "Z")
        bev = 0.0020 if is_hero else 0.0015  # Crisp bevels across entire megacity skyline!
        uvs = (6.8, 7.6)

        if archetype == "gutted_shell":
            h1 = th * 0.56
            h_wall = th * 0.44
            m1 = Matrix.Translation((cx, cy, gz)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, m1, fw, fd, fw * 0.94, fd * 0.94,
                h1, shear_dx=rng_t.uniform(-0.004, 0.004), bevel_amt=bev,
                mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR, uv_scale=uvs, uv_off=(seed * 0.13, 0.0),
                chamfer_ratio=0.82,
            )
            m_deck = Matrix.Translation((cx, cy, gz + h1 - 0.002)) @ rot_m
            bm_add_bevel_box(
                bm, uv_layer, m_deck, fw * 1.05, fd * 1.03, 0.008,
                bevel_amt=0.0012, mat_idx=MAT_ARMOR, uv_scale=(5.0, 5.0)
            )
            wall_t = max(0.009, fw * 0.18)
            off_w1 = rot_m @ Vector((0.0, fd * 0.38, 0.0))
            mw1 = Matrix.Translation((cx + off_w1.x, cy + off_w1.y, gz + h1 - 0.004)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, mw1, fw * 0.90, wall_t, fw * 0.78, wall_t * 0.88,
                h_wall, shear_dx=rng_t.uniform(0.010, 0.024) * rng_t.choice([-1.0, 1.0]),
                jagged_seed=seed + 11, bevel_amt=0.0, mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR,
                uv_scale=uvs, uv_off=(seed * 0.21, 0.3), chamfer_ratio=0.90,
            )
            off_w2 = rot_m @ Vector((-fw * 0.38, 0.0, 0.0))
            mw2 = Matrix.Translation((cx + off_w2.x, cy + off_w2.y, gz + h1 - 0.004)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, mw2, wall_t, fd * 0.82, wall_t * 0.88, fd * 0.68,
                h_wall * rng_t.uniform(0.58, 0.88), shear_dy=rng_t.uniform(-0.018, 0.018),
                jagged_seed=seed + 23, bevel_amt=0.0, mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR,
                uv_scale=uvs, uv_off=(seed * 0.31, 0.1), chamfer_ratio=0.90,
            )
            off_fl = rot_m @ Vector((-fw * 0.14, fd * 0.14, 0.0))
            m_fl = Matrix.Translation((cx + off_fl.x, cy + off_fl.y, gz + h1 + h_wall * 0.42)) @ rot_m
            bm_add_bevel_box(bm, uv_layer, m_fl, fw * 0.56, fd * 0.52, 0.006, bevel_amt=0.0, mat_idx=MAT_ARMOR, uv_scale=(5.0, 5.0))
            if is_hero:
                p0 = Vector((cx, cy, gz + h1)) + (rot_m @ Vector((rng_t.uniform(-0.22, 0.22) * fw, rng_t.uniform(-0.22, 0.22) * fd, 0.0)))
                bm_add_bent_girder(
                    bm, uv_layer, p0,
                    [Vector((0, 0, h_wall * 0.55)), Vector((rng_t.uniform(-0.018, 0.018), rng_t.uniform(-0.018, 0.018), h_wall * 0.35))],
                    0.0055, 0.0055, mat_idx=MAT_STEEL
                )

        elif archetype == "citadel_spire":
            h1 = th * 0.40
            h2 = th * 0.36
            h3 = th * 0.26
            m1 = Matrix.Translation((cx, cy, gz)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, m1, fw * 1.06, fd * 1.06, fw * 0.94, fd * 0.94,
                h1, bevel_amt=0.0, mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR,
                uv_scale=uvs, uv_off=(seed * 0.13, 0.0), chamfer_ratio=0.76,
            )
            m_deck = Matrix.Translation((cx, cy, gz + h1 - 0.003)) @ rot_m
            bm_add_bevel_box(bm, uv_layer, m_deck, fw * 1.02, fd * 1.02, 0.009, bevel_amt=0.0012, mat_idx=MAT_ARMOR, uv_scale=(5.0, 5.0))
            m2 = Matrix.Translation((cx, cy, gz + h1)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, m2, fw * 0.82, fd * 0.82, fw * 0.72, fd * 0.72,
                h2, shear_dx=rng_t.uniform(-0.006, 0.006), bevel_amt=bev,
                mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR, uv_scale=(7.2, 8.0), uv_off=(seed * 0.19, 0.25),
                chamfer_ratio=0.78,
            )
            m3 = Matrix.Translation((cx, cy, gz + h1 + h2 - 0.005)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, m3, fw * 0.62, fd * 0.60, fw * 0.46, fd * 0.44,
                h3, shear_dx=rng_t.uniform(-0.012, 0.012), shear_dy=rng_t.uniform(-0.010, 0.010),
                jagged_seed=seed + 5, bevel_amt=bev, mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR,
                uv_scale=(7.5, 8.2), uv_off=(seed * 0.31, 0.5), chamfer_ratio=0.74,
            )
            for sgn in (-1.0, 1.0):
                off_v = rot_m @ Vector((sgn * fw * 0.46, 0.0, 0.0))
                mf = Matrix.Translation((cx + off_v.x, cy + off_v.y, gz)) @ rot_m
                bm_add_sheared_tower_tier(
                    bm, uv_layer, mf, fw * 0.22, fd * 0.36, fw * 0.14, fd * 0.22,
                    th * 0.62, shear_dx=-sgn * 0.010, bevel_amt=0.0,
                    mat_idx=MAT_ARMOR, roof_mat_idx=MAT_ARMOR, uv_scale=(5.0, 5.5),
                )

        elif archetype == "twin_citadel":
            hp = th * 0.28
            m_pod = Matrix.Translation((cx, cy, gz)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, m_pod, fw * 1.18, fd * 0.86, fw * 1.10, fd * 0.80,
                hp, bevel_amt=bev, mat_idx=MAT_ARMOR, roof_mat_idx=MAT_ARMOR, uv_scale=(5.5, 5.5), chamfer_ratio=0.80,
            )
            for sgn, hf in ((-1.0, 0.74), (1.0, rng_t.uniform(0.50, 0.68))):
                off_t = rot_m @ Vector((sgn * fw * 0.29, 0.0, 0.0))
                mt = Matrix.Translation((cx + off_t.x, cy + off_t.y, gz + hp - 0.004)) @ rot_m
                bm_add_sheared_tower_tier(
                    bm, uv_layer, mt, fw * 0.46, fd * 0.66, fw * 0.40, fd * 0.58,
                    th * hf, shear_dx=sgn * rng_t.uniform(0.006, 0.014), jagged_seed=seed + int(sgn * 13),
                    bevel_amt=bev, mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR,
                    uv_scale=(7.4, 8.2), uv_off=(seed * 0.17 + sgn * 0.3, 0.2), chamfer_ratio=0.78,
                )
            p_b0 = Vector((cx, cy, gz + th * 0.54)) + (rot_m @ Vector((-fw * 0.24, 0.0, 0.0)))
            p_b1 = Vector((cx, cy, gz + th * 0.51)) + (rot_m @ Vector((fw * 0.20, 0.0, 0.0)))
            bm_add_beam(bm, uv_layer, p_b0, p_b1, 0.012, 0.008, mat_idx=MAT_STEEL, twist_deg=5.0)

        elif archetype == "cubist_block":
            h1 = th * 0.58
            h2 = th * 0.44
            m1 = Matrix.Translation((cx, cy, gz)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, m1, fw * 1.08, fd * 1.04, fw * 1.02, fd * 0.98,
                h1, shear_dx=rng_t.uniform(-0.004, 0.004), bevel_amt=bev,
                mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR, uv_scale=uvs, uv_off=(seed * 0.11, 0.1),
                chamfer_ratio=0.84,
            )
            m_slab = Matrix.Translation((cx, cy, gz + h1 * 0.96)) @ rot_m
            bm_add_bevel_box(bm, uv_layer, m_slab, fw * 1.12, fd * 1.08, 0.008, bevel_amt=0.0012, mat_idx=MAT_ARMOR, uv_scale=(5.0, 5.0))
            off2 = rot_m @ Vector((rng_t.uniform(-0.16, 0.16) * fw, rng_t.uniform(-0.12, 0.12) * fd, 0.0))
            m2 = Matrix.Translation((cx + off2.x, cy + off2.y, gz + h1 - 0.004)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, m2, fw * 0.72, fd * 0.76, fw * 0.66, fd * 0.70,
                h2, shear_dx=rng_t.uniform(-0.011, 0.011), shear_dy=rng_t.uniform(-0.009, 0.009),
                jagged_seed=seed + 13, bevel_amt=bev, mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR,
                uv_scale=(7.2, 8.0), uv_off=(seed * 0.23, 0.4), chamfer_ratio=0.86,
            )
            # Rooftop armored mechanical penthouse / HVAC housing
            m_ph = Matrix.Translation((cx + off2.x, cy + off2.y, gz + h1 + h2 * 0.94)) @ rot_m
            bm_add_bevel_box(bm, uv_layer, m_ph, fw * 0.36, fd * 0.32, 0.016, bevel_amt=0.0015, mat_idx=MAT_ARMOR, uv_scale=(6.0, 6.0))

        elif archetype == "needle_spire":
            h1 = th * 0.22
            h2 = th * 0.78
            m1 = Matrix.Translation((cx, cy, gz)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, m1, fw * 1.32, fd * 1.32, fw * 0.88, fd * 0.88,
                h1, bevel_amt=bev, mat_idx=MAT_ARMOR, roof_mat_idx=MAT_ARMOR, uv_scale=(5.5, 5.5)
            )
            m2 = Matrix.Translation((cx, cy, gz + h1 - 0.004)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, m2, fw * 0.72, fd * 0.72, fw * 0.48, fd * 0.48,
                h2, shear_dx=rng_t.uniform(-0.009, 0.009), shear_dy=rng_t.uniform(-0.008, 0.008),
                jagged_seed=seed + 29, bevel_amt=bev, mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR,
                uv_scale=(7.8, 8.8), uv_off=(seed * 0.27, 0.2), chamfer_ratio=0.76,
            )
            m_col = Matrix.Translation((cx, cy, gz + th * 0.56)) @ rot_m
            bm_add_bevel_box(bm, uv_layer, m_col, fw * 0.94, fd * 0.94, 0.008, bevel_amt=0.0012, mat_idx=MAT_ARMOR, uv_scale=(5.5, 5.5))

        elif archetype == "collapsed_chunk":
            tilt_x = rng_t.uniform(0.32, 0.68) * rng_t.choice([-1.0, 1.0])
            tilt_y = rng_t.uniform(-0.30, 0.30)
            m_tilt = Matrix.Translation((cx, cy, gz - 0.008)) @ rot_m @ Euler((tilt_x, tilt_y, 0.0), "XYZ").to_matrix().to_4x4()
            bm_add_sheared_tower_tier(
                bm, uv_layer, m_tilt, fw, fd, fw * 0.90, fd * 0.90,
                th, shear_dx=rng_t.uniform(-0.012, 0.012), jagged_seed=seed + 41,
                bevel_amt=bev, mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR,
                uv_scale=uvs, uv_off=(seed * 0.37, 0.0), chamfer_ratio=0.84,
            )

        elif archetype == "industrial_bunker":
            m1 = Matrix.Translation((cx, cy, gz)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, m1, fw * 1.18, fd * 1.12, fw * 1.04, fd * 0.98,
                th * 0.66, bevel_amt=bev, mat_idx=MAT_ARMOR, roof_mat_idx=MAT_ARMOR,
                uv_scale=(5.5, 5.5), chamfer_ratio=0.72,
            )
            m2 = Matrix.Translation((cx, cy, gz + th * 0.62)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, m2, fw * 0.76, fd * 0.68, fw * 0.68, fd * 0.60,
                th * 0.38, shear_dx=rng_t.uniform(-0.007, 0.007), jagged_seed=seed + 53,
                bevel_amt=bev, mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR,
                uv_scale=(7.0, 7.5), chamfer_ratio=0.80,
            )
            # Rooftop cooling exhaust duct bank
            m_v = Matrix.Translation((cx, cy, gz + th * 0.98)) @ rot_m
            bm_add_bevel_box(bm, uv_layer, m_v, fw * 0.42, fd * 0.24, 0.014, bevel_amt=0.0015, mat_idx=MAT_STEEL, uv_scale=(6.0, 6.0))

        else:  # "terrace_ruin"
            m1 = Matrix.Translation((cx, cy, gz)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, m1, fw * 1.08, fd * 1.04, fw * 1.02, fd * 0.98,
                th * 0.72, shear_dx=rng_t.uniform(-0.008, 0.008), shear_dy=rng_t.uniform(-0.008, 0.008),
                jagged_seed=seed + 7, bevel_amt=bev, mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR,
                uv_scale=uvs, uv_off=(seed * 0.17, 0.3), chamfer_ratio=0.84,
            )
            m_par = Matrix.Translation((cx, cy, gz + th * 0.72)) @ rot_m
            bm_add_bevel_box(bm, uv_layer, m_par, fw * 0.64, fd * 0.58, th * 0.28, bevel_amt=0.0015, mat_idx=MAT_ARMOR, uv_scale=(5.5, 5.5))

    def _in_grand_boulevard(x, y):
        """Keep clear grand radial avenues & central sunken plaza so starfighters fly through REAL urban canyons!"""
        r = math.hypot(x, y)
        # Sunken Central Devastated Civic Plaza
        if math.hypot(x - 0.03, y + 0.05) < 0.135:
            return True
        # Wide Hero Fly-Through Canyon Avenue from Front-Right Breach (+0.85, -0.49) to Central Plaza!
        ang = math.atan2(y, x)
        ang_deg = math.degrees(ang) % 360.0
        for b_deg, half_w in ((330.0, 0.058), (30.0, 0.032), (90.0, 0.034), (150.0, 0.032), (210.0, 0.032), (270.0, 0.036)):
            da = abs(((ang_deg - b_deg + 180.0) % 360.0) - 180.0)
            perp_dist = r * math.sin(math.radians(min(da, 90.0)))
            if da < 35.0 and perp_dist < half_w and r > 0.12:
                return True
        if abs(r - 0.340) < 0.022 or abs(r - 0.610) < 0.020:
            return True
        return False

    # 16 Curated Hero Megacity Landmark Citadels & Spires (matching uploaded_media_1797746780871.jpg!)
    hero_buildings = [
        ( 0.25, -0.06, 0.112, 0.102, 0.365, 0.35, "citadel_spire"),
        ( 0.56,  0.14, 0.048, 0.046, 0.435, 0.80, "needle_spire"),
        (-0.08,  0.14, 0.108, 0.098, 0.355, 0.25, "gutted_shell"),
        ( 0.18,  0.42, 0.116, 0.090, 0.345, 1.15, "twin_citadel"),
        (-0.46,  0.26, 0.114, 0.102, 0.340, 0.60, "citadel_spire"),
        ( 0.44, -0.16, 0.094, 0.086, 0.305, 0.48, "gutted_shell"),
        ( 0.36, -0.34, 0.096, 0.082, 0.290, 0.52, "twin_citadel"),
        (-0.34,  0.48, 0.104, 0.092, 0.315, 1.35, "citadel_spire"),
        ( 0.12, -0.42, 0.046, 0.044, 0.280, 0.22, "needle_spire"),
        (-0.54, -0.22, 0.106, 0.094, 0.285, 0.95, "gutted_shell"),
        ( 0.42,  0.44, 0.108, 0.088, 0.305, 0.50, "twin_citadel"),
        (-0.08,  0.54, 0.048, 0.046, 0.370, 0.40, "needle_spire"),
        (-0.26, -0.04, 0.094, 0.086, 0.310, 1.05, "gutted_shell"),
        (-0.28, -0.44, 0.096, 0.086, 0.245, 0.65, "citadel_spire"),
        ( 0.68, -0.08, 0.046, 0.044, 0.265, 0.18, "needle_spire"),
        ( 0.22, -0.24, 0.082, 0.074, 0.285, 0.55, "gutted_shell"),
    ]

    placed_xy = []
    b_idx = 0
    for (bx, by, bw, bd, bh, brot, barch) in hero_buildings:
        build_megacity_building(bx, by, bw, bd, bh, brot, barch, seed=3000 + b_idx * 19, is_hero=True)
        placed_xy.append((bx, by, max(bw, bd) * 0.58))
        b_idx += 1

    # Shattered Royal Monument Plinth Stubs inside the sunken Central Plaza
    for mx, my, mr, mh, mrot in (
        (0.03, -0.05, 0.042, 0.048, 0.4),
        (-0.04, -0.09, 0.024, 0.032, 1.1),
        (0.09, -0.02, 0.022, 0.028, 2.2),
    ):
        gz_m = _floor_elevation(mx, my) - 0.012
        mm = Matrix.Translation((mx, my, gz_m)) @ Matrix.Rotation(mrot, 4, "Z")
        bm_add_sheared_tower_tier(
            bm, uv_layer, mm, mr, mr, mr * 0.72, mr * 0.72, mh,
            shear_dx=0.008, jagged_seed=3900 + int(mrot * 100), bevel_amt=0.002,
            mat_idx=MAT_ARMOR, roof_mat_idx=MAT_ARMOR, uv_scale=(5.0, 5.0),
        )

    # Procedural 10x Megacity Urban Districts: ~190 MORE varied broad brutalist blocks (-> ~206 TOTAL!)
    rng_city = random.Random(17009)
    ring_specs = [
        # Inner Downtown High-Rise Canyon Ring (broad stepped towers & gutted skyscrapers!)
        (0.155, 0.315, 42, (0.14, 0.31), (0.046, 0.076),
         ["cubist_block", "gutted_shell", "citadel_spire", "twin_citadel", "cubist_block", "collapsed_chunk"]),
        # Mid-City Metropolitan High-Rise Ring (dense brutalist blocks!)
        (0.365, 0.585, 78, (0.09, 0.25), (0.042, 0.072),
         ["cubist_block", "gutted_shell", "citadel_spire", "twin_citadel", "terrace_ruin", "cubist_block", "collapsed_chunk", "needle_spire"]),
        # Outer Industrial, Refinery & Garrison Ring (wall-hugging dense districts!)
        (0.635, 0.835, 76, (0.050, 0.165), (0.040, 0.068),
         ["industrial_bunker", "terrace_ruin", "cubist_block", "industrial_bunker", "gutted_shell", "collapsed_chunk"]),
    ]

    for (r_lo, r_hi, target_n, h_rng, w_rng, archs) in ring_specs:
        attempts = 0
        made = 0
        while made < target_n and attempts < 2400:
            attempts += 1
            ang = rng_city.uniform(0.0, math.tau)
            rr = math.sqrt(rng_city.uniform(r_lo * r_lo, r_hi * r_hi))
            x = rr * math.cos(ang)
            y = rr * math.sin(ang)
            if _in_grand_boulevard(x, y):
                continue
            w = rng_city.uniform(w_rng[0], w_rng[1])
            d = w * rng_city.uniform(0.75, 1.15)
            rad_need = max(w, d) * 0.54
            if any(math.hypot(x - px, y - py) < (rad_need + pr) for (px, py, pr) in placed_xy):
                continue
            arch = rng_city.choice(archs)
            h = rng_city.uniform(h_rng[0], h_rng[1])
            if arch == "collapsed_chunk":
                h *= 0.72
            elif arch == "terrace_ruin":
                h *= 0.66
            elif arch == "industrial_bunker":
                h *= 0.58
            elif arch == "needle_spire":
                w *= 0.66
                d *= 0.66
                h *= 1.24

            a_deg = math.degrees(ang) % 360.0
            if 80.0 <= a_deg <= 240.0 and rr > 0.52:
                shell_p = _dome_shell_max_phi(a_deg)
                if shell_p > 0.18:
                    h = min(h, 0.12 + max(0.0, 0.86 - rr) * 0.72)

            rot_z = ang + rng_city.choice([0.0, math.pi * 0.5]) + rng_city.uniform(-0.08, 0.08)
            build_megacity_building(x, y, w, d, h, rot_z, arch, seed=4000 + b_idx * 23, is_hero=False)
            placed_xy.append((x, y, rad_need * 0.82))
            b_idx += 1
            made += 1

    print("Mandalore 10x Megacity buildings built: %d" % b_idx)

    # 14 Elevated Broken Skybridge Spans bridging across skyscraper canyons!
    bridge_pairs = [
        ((-0.08,  0.14, 0.17), ( 0.08,  0.16, 0.155)),
        (( 0.25, -0.06, 0.18), ( 0.40, -0.14, 0.165)),
        (( 0.44, -0.16, 0.16), ( 0.36, -0.34, 0.142)),
        ((-0.46,  0.26, 0.16), (-0.34,  0.18, 0.152)),
        (( 0.18,  0.42, 0.18), ( 0.32,  0.43, 0.168)),
        ((-0.26, -0.04, 0.15), (-0.16, -0.15, 0.130)),
        ((-0.28, -0.44, 0.12), (-0.14, -0.40, 0.105)),
        (( 0.22, -0.24, 0.15), ( 0.34, -0.28, 0.138)),
        (( 0.48,  0.04, 0.14), ( 0.56,  0.14, 0.152)),
        ((-0.34,  0.48, 0.16), (-0.20,  0.50, 0.148)),
        ((-0.54, -0.22, 0.14), (-0.42, -0.28, 0.125)),
        (( 0.12, -0.42, 0.13), ( 0.26, -0.40, 0.118)),
        ((-0.14,  0.34, 0.15), ( 0.02,  0.38, 0.140)),
        (( 0.50, -0.24, 0.12), ( 0.62, -0.16, 0.112)),
    ]
    for p0, p1 in bridge_pairs:
        bm_add_beam(bm, uv_layer, p0, p1, 0.016, 0.009, mat_idx=MAT_STEEL, twist_deg=5.0)
        bm_add_beam(bm, uv_layer, (p0[0], p0[1], p0[2] - 0.022), (p1[0], p1[1], p1[2] - 0.008), 0.006, 0.006, mat_idx=MAT_STEEL)

    # Helper: keep rubble mounds strictly clear of all 7 glowing molten slag canyons!
    def _near_fissure(rx_c, ry_c, min_d=0.072):
        p = Vector((rx_c, ry_c))
        for f_pts in fissure_specs:
            for k in range(len(f_pts) - 1):
                a = Vector(f_pts[k])
                b = Vector(f_pts[k + 1])
                ab = b - a
                l2 = ab.length_squared
                t = max(0.0, min(1.0, (p - a).dot(ab) / max(l2, 1e-8)))
                if (p - (a + ab * t)).length < min_d:
                    return True
        return False

    # 46 Sculpted Angular Charred Rubble Mounds around perimeter & collapsed blocks (clear of fissures!)
    rng_rub = random.Random(17042)
    made_rub = 0
    rub_att = 0
    while made_rub < 46 and rub_att < 240:
        rub_att += 1
        ang = rng_rub.uniform(0.0, math.tau)
        if made_rub < 18:
            rr = rng_rub.uniform(0.76, 0.89)
        elif made_rub < 36:
            rr = rng_rub.uniform(0.20, 0.72)
        else:
            rr = rng_rub.uniform(0.95, 1.04)
        cx = rr * math.cos(ang)
        cy = rr * math.sin(ang)
        if _near_fissure(cx, cy, min_d=0.075):
            continue
        cz = _floor_elevation(cx, cy) - 0.006 if rr < 0.88 else -0.002
        rx = rng_rub.uniform(0.036, 0.084)
        ry = rng_rub.uniform(0.032, 0.076)
        rz = rng_rub.uniform(0.016, 0.042)
        r_mat = MAT_FLOOR if (made_rub % 3 != 0) else MAT_ARMOR
        sub_lv = 2 if made_rub < 18 else 1
        bm_add_rubble_mound(bm, uv_layer, (cx, cy, cz), rx, ry, rz, seed=7000 + made_rub * 37, mat_idx=r_mat, floor_clamp_z=-0.018, subdiv=sub_lv)
        made_rub += 1

    # Clean foundation grounding clamp: outer talus skirt rests cleanly at Y = -0.018 below Y=0 datum
    for v in bm.verts:
        if v.co.z < -0.018:
            v.co.z = -0.018

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("MandaloreSundariDomeMesh")
    bm.to_mesh(mesh)
    bm.free()

    for m in mats:
        mesh.materials.append(m)

    obj = bpy.data.objects.new("MandaloreSundariDome", mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def render_mandalore_audits(obj):
    configure_cycles_render(res_x=1280, res_y=720, samples=36)
    scene = bpy.context.scene
    scene.view_settings.exposure = 0.28

    world = bpy.data.worlds.new("MandaloreSkyWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    sep_xyz = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.56, 0.61, 0.66, 1.0)
    ramp.color_ramp.elements[1].position = 0.45
    ramp.color_ramp.elements[1].color = (0.30, 0.37, 0.45, 1.0)
    e_mid = ramp.color_ramp.elements.new(0.14)
    e_mid.color = (0.78, 0.80, 0.80, 1.0)
    nt.links.new(tex_coord.outputs["Generated"], sep_xyz.inputs["Vector"])
    nt.links.new(sep_xyz.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.50
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    temp_objs = []
    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=16, y_segments=16, size=18.0)
    m_g = bpy.data.meshes.new("TmpMandoGlassGround")
    bm_g.to_mesh(m_g)
    bm_g.free()
    mat_g = bpy.data.materials.new("TmpMandoGroundMat")
    mat_g.use_nodes = True
    bsdf_g = mat_g.node_tree.nodes.get("Principled BSDF")
    bsdf_g.inputs["Base Color"].default_value = (0.11, 0.13, 0.16, 1.0)
    bsdf_g.inputs["Roughness"].default_value = 0.24
    bsdf_g.inputs["Metallic"].default_value = 0.22
    m_g.materials.append(mat_g)
    o_g = bpy.data.objects.new("TmpMandoGlassGround", m_g)
    o_g.location = Vector((0.0, 0.0, -0.002))
    scene.collection.objects.link(o_g)
    temp_objs.append(o_g)

    sun_d = bpy.data.lights.new("MandoKeySun", type="SUN")
    sun_d.energy = 5.4
    sun_d.color = (1.0, 0.91, 0.78)
    sun_d.angle = math.radians(3.2)
    sun_o = bpy.data.objects.new("MandoKeySun", sun_d)
    scene.collection.objects.link(sun_o)
    sun_o.rotation_euler = Vector((0.52, 0.48, -0.70)).normalized().to_track_quat("-Z", "Y").to_euler()
    temp_objs.append(sun_o)

    rim_d = bpy.data.lights.new("MandoRimSun", type="SUN")
    rim_d.energy = 2.8
    rim_d.color = (0.82, 0.90, 1.0)
    rim_d.angle = math.radians(5.5)
    rim_o = bpy.data.objects.new("MandoRimSun", rim_d)
    scene.collection.objects.link(rim_o)
    rim_o.rotation_euler = Vector((-0.25, -0.82, -0.52)).normalized().to_track_quat("-Z", "Y").to_euler()
    temp_objs.append(rim_o)

    cam_d = bpy.data.cameras.new("MandoRefCam")
    cam_d.lens = 42.0
    cam_o = bpy.data.objects.new("MandoRefCam", cam_d)
    scene.collection.objects.link(cam_o)
    cam_o.location = Vector((0.76, -2.35, 0.74))
    look_at(cam_o, (-0.02, 0.02, 0.24))
    scene.camera = cam_o
    temp_objs.append(cam_o)

    # Render 1: Film reference establishing shot verifying 10x metropolitan density!
    out1 = os.path.join(RENDER_DIR, "mandalore_megacity_ref.png")
    scene.render.filepath = out1
    bpy.ops.render.render(write_still=True)
    print("Rendered Mandalore Megacity Ref:", out1)

    # Render 2: Low starfighter canyon fly-through close-up diving down the breach boulevard between skyscrapers!
    cam_d.lens = 28.0
    cam_o.location = Vector((0.78, -0.45, 0.165))
    look_at(cam_o, (-0.05, 0.04, 0.145))
    out2 = os.path.join(RENDER_DIR, "mandalore_megacity_canyon.png")
    scene.render.filepath = out2
    bpy.ops.render.render(write_still=True)
    print("Rendered Mandalore Megacity Canyon:", out2)

    for to in temp_objs:
        bpy.data.objects.remove(to, do_unlink=True)


def build_asset_mandalore():
    t0 = time.time()
    clear_scene()
    tex = generate_mandalore_textures()
    mats = [
        build_pbr_material("MandoDomeArmor", tex["armor"], emit_strength=0.0, normal_strength=1.15),
        build_pbr_material("MandoDomeSteel", tex["steel"], emit_strength=0.0, normal_strength=1.18),
        build_pbr_material("MandoRuins", tex["ruins"], emit_strength=2.4, normal_strength=1.22),
        build_pbr_material("MandoGlassedFloor", tex["floor"], emit_strength=1.6, normal_strength=1.15),
        build_pbr_material("MandoMoltenSlag", tex["slag"], emit_strength=3.6, normal_strength=1.15),
    ]
    obj = build_mandalore_megacity_mesh(mats)

    verts, tris = count_mesh_stats([obj])
    aabb = compute_godot_aabb([obj])
    print(
        "Mandalore Megacity Godot AABB: X=[%.3f, %.3f] (%.3f) | Y=[%.3f, %.3f] (%.3f) | Z=[%.3f, %.3f] (%.3f)"
        % (aabb[0], aabb[1], aabb[1] - aabb[0], aabb[2], aabb[3], aabb[3] - aabb[2], aabb[4], aabb[5], aabb[5] - aabb[4])
    )
    print("Mandalore Megacity stats: verts=%d | tris=%d | mats=%s" % (verts, tris, [m.name for m in obj.data.materials]))

    render_mandalore_audits(obj)

    out_glb = os.path.join(ENV_DIR, "mandalore_sundari_dome.glb")
    export_glb(out_glb, [obj], image_quality=86)
    sz_b = os.path.getsize(out_glb)
    print(
        "EXPORTED MANDALORE MEGACITY: %s | %d bytes (%.2f MB) | verts=%d | tris=%d | %.1fs"
        % (out_glb, sz_b, sz_b / (1024.0 * 1024.0), verts, tris, time.time() - t0)
    )
    assert 42000 <= tris <= 62000, "Mandalore Megacity tris outside 42000-62000 budget: %d" % tris


# ===========================================================================
# ASSET 2: JAKKU CRASHED IMPERIAL STAR DESTROYER "INFLICTOR" (28k-42k tris)
# ===========================================================================
def generate_jakku_isd_textures():
    t0 = time.time()
    W, H = 2048, 2048
    uu, vv = make_uv_grid(W, H)
    paths = {}

    # 1. JakkuISDHull (Sun-bleached dusty matte Imperial grey-bone durasteel + subtle sand/soot!)
    c1x = np.floor(uu * 6).astype(np.int32)
    c1y = np.floor(vv * 10).astype(np.int32)
    f1x = uu * 6 - c1x
    f1y = vv * 10 - c1y
    h1 = hash2(c1x, c1y, 29)

    stg = uu + hash2(c1y, c1y, 61) * (0.5 / 6.0)
    c2x = np.floor(stg * 14).astype(np.int32)
    c2y = np.floor(vv * 20).astype(np.int32)
    f2x = stg * 14 - c2x
    f2y = vv * 20 - c2y
    h2 = hash2(c2x, c2y, 97)

    s1 = np.minimum(np.minimum(f1x, 1.0 - f1x), np.minimum(f1y, 1.0 - f1y))
    s2 = np.minimum(np.minimum(f2x, 1.0 - f2x), np.minimum(f2y, 1.0 - f2y))
    g1 = np.clip((s1 - 0.009) / 0.018, 0.0, 1.0)
    g2 = np.clip((s2 - 0.008) / 0.016, 0.0, 1.0)
    plate = 0.62 * g1 + 0.38 * g2

    hatch = (h2 > 0.82).astype(np.float32) * np.clip((s2 - 0.14) / 0.05, 0.0, 1.0)
    louver = (h2 < 0.12).astype(np.float32) * np.clip((s2 - 0.16) / 0.05, 0.0, 1.0)
    louver_bars = louver * (0.5 + 0.5 * np.sin(f2y * math.tau * 7.0))

    sand_n = fbm2_tile(uu, vv, 7, 7, octaves=4, salt=613)
    rust_n = fbm2_tile(uu, vv, 10, 6, octaves=4, salt=647)
    scorch_n = fbm2_tile(uu, vv, 8, 12, octaves=4, salt=683)
    grit = fbm2_tile(uu, vv, 52, 52, octaves=3, salt=719)

    crevice = 1.0 - plate
    # Subtle warm sand dust in panel seams & broad sun-bleached desert haze (NO orange tiger-stripes!)
    sand_mask = np.clip(crevice * 0.80 + np.clip((sand_n - 0.48) * 1.9, 0.0, 1.0) * 0.42, 0.0, 0.82)
    rust_mask = np.clip((rust_n - 0.64) * 2.4, 0.0, 1.0) * 0.45 * (1.0 - 0.5 * sand_mask)
    scorch_mask = np.clip((scorch_n - 0.52) * 2.5, 0.0, 1.0)

    # Authentic bleached-grey / dusty warm-bone KDY durasteel matching TFA film reference!
    base = 0.46 + 0.09 * h1 + 0.06 * h2 + 0.04 * grit - 0.07 * hatch - 0.15 * louver_bars
    r_c = base * 1.00
    g_c = base * 0.98
    b_c = base * 0.94

    # Subtle weathered iron-oxide staining (restrained, realistic desert oxidation!)
    r_c = r_c * (1.0 - 0.34 * rust_mask) + 0.34 * rust_mask
    g_c = g_c * (1.0 - 0.48 * rust_mask) + 0.21 * rust_mask
    b_c = b_c * (1.0 - 0.62 * rust_mask) + 0.13 * rust_mask

    # Crisp dark charcoal battle scorch streaks
    r_c = r_c * (1.0 - 0.68 * scorch_mask) + 0.065 * scorch_mask
    g_c = g_c * (1.0 - 0.70 * scorch_mask) + 0.062 * scorch_mask
    b_c = b_c * (1.0 - 0.72 * scorch_mask) + 0.060 * scorch_mask

    # Fine golden-tan desert dust settled in crevices
    r_c = r_c * (1.0 - sand_mask * 0.50) + 0.72 * (sand_mask * 0.50)
    g_c = g_c * (1.0 - sand_mask * 0.50) + 0.60 * (sand_mask * 0.50)
    b_c = b_c * (1.0 - sand_mask * 0.50) + 0.44 * (sand_mask * 0.50)

    ao = np.clip(0.56 + 0.44 * plate - 0.18 * hatch - 0.24 * louver_bars - 0.22 * scorch_mask, 0.20, 1.0)
    alb = np.stack([r_c * (0.78 + 0.22 * ao), g_c * (0.78 + 0.22 * ao), b_c * (0.78 + 0.22 * ao)], axis=-1)
    ht = 0.50 * plate + 0.13 * h1 + 0.09 * h2 - 0.22 * hatch - 0.28 * louver_bars + 0.09 * grit
    rough = np.clip(0.60 + 0.28 * sand_mask + 0.20 * scorch_mask + 0.14 * rust_mask, 0.54, 0.96)
    metal = np.clip(0.42 - 0.36 * sand_mask - 0.22 * scorch_mask - 0.18 * rust_mask, 0.04, 0.58)

    p_hull = {
        "alb": os.path.join(TEX_DIR, "jisd_hull_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "jisd_hull_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "jisd_hull_orm.jpg"),
    }
    save_jpg(p_hull["alb"], np.clip(alb * 255.0, 0, 255).astype(np.uint8), quality=88)
    save_jpg(p_hull["nrm"], height_to_normal(ht, strength=8.2), quality=92, subsampling=0)
    save_jpg(p_hull["orm"], pack_orm(ao, rough, metal), quality=88)
    paths["hull"] = p_hull

    # 2. JakkuISDSuperstructure (Sleek Horizontal Star Destroyer Terraced Trench Courses & Gallery Bays!)
    # Bold horizontal architectural deck fascia bands alternating with recessed shadowed mechanical galleries!
    deck_y = vv * 8.0
    d_idx = np.floor(deck_y).astype(np.int32)
    dfy = deck_y - d_idx

    bay_x = uu * 12.0
    b_idx = np.floor(bay_x).astype(np.int32)
    bfx = bay_x - b_idx
    bh = hash2(b_idx, d_idx, 131)

    # Thick armored horizontal deck fascia (dfy > 0.62 or < 0.16), deep shadowed trench gallery (0.18..0.60)!
    trench_band = np.clip(np.minimum((dfy - 0.16) * 16.0, (0.62 - dfy) * 16.0), 0.0, 1.0)
    pier_v = np.clip(1.0 - np.minimum(bfx, 1.0 - bfx) * 9.0, 0.0, 1.0)
    conduit_h = trench_band * (0.5 + 0.5 * np.sin(dfy * math.tau * 7.0)) * 0.45
    dark_port = ((dfy > 0.24) & (dfy < 0.52) & (bfx > 0.16) & (bfx < 0.84) & (bh > 0.35)).astype(np.float32)
    fascia_seam = np.clip(1.0 - np.minimum(bfx, 1.0 - bfx) * 28.0, 0.0, 1.0)

    s_soot = np.clip((fbm2_tile(uu, vv, 12, 8, octaves=4, salt=733) - 0.42) * 2.3, 0.0, 1.0)
    s_dust = np.clip((fbm2_tile(uu, vv, 8, 8, octaves=4, salt=751) - 0.52) * 2.0, 0.0, 1.0)
    s_grit = fbm2_tile(uu, vv, 48, 48, octaves=3, salt=769)

    gv = 0.42 + 0.08 * bh + 0.08 * pier_v - 0.18 * trench_band + 0.06 * conduit_h - 0.06 * fascia_seam + 0.03 * s_grit
    gv = gv * (1.0 - 0.78 * dark_port) * (1.0 - 0.52 * s_soot)
    gr = gv * 1.00 * (1.0 - 0.38 * s_dust) + 0.70 * (0.38 * s_dust)
    gg = gv * 0.98 * (1.0 - 0.38 * s_dust) + 0.59 * (0.38 * s_dust)
    gb = gv * 0.94 * (1.0 - 0.38 * s_dust) + 0.44 * (0.38 * s_dust)

    g_ao = np.clip(0.88 - 0.58 * dark_port - 0.26 * trench_band - 0.20 * s_soot + 0.12 * pier_v, 0.12, 1.0)
    g_alb = np.stack([gr * (0.76 + 0.24 * g_ao), gg * (0.76 + 0.24 * g_ao), gb * (0.76 + 0.24 * g_ao)], axis=-1)
    g_ht = 0.62 - 0.38 * trench_band - 0.44 * dark_port + 0.24 * pier_v + 0.14 * conduit_h - 0.12 * fascia_seam + 0.06 * s_grit
    g_rough = np.clip(0.62 + 0.24 * s_dust + 0.22 * s_soot, 0.54, 0.96)
    g_metal = np.clip(0.46 - 0.32 * s_dust - 0.22 * s_soot + 0.10 * pier_v, 0.06, 0.66)

    p_sup = {
        "alb": os.path.join(TEX_DIR, "jisd_sup_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "jisd_sup_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "jisd_sup_orm.jpg"),
    }
    save_jpg(p_sup["alb"], np.clip(g_alb * 255.0, 0, 255).astype(np.uint8), quality=88)
    save_jpg(p_sup["nrm"], height_to_normal(g_ht, strength=8.8), quality=92, subsampling=0)
    save_jpg(p_sup["orm"], pack_orm(g_ao, g_rough, g_metal), quality=88)
    paths["super"] = p_sup

    # 3. JakkuISDSteel (Dark charred oxidized steel ribs, bridge skeleton, shield cage, cables)
    fl_v = (vv * 10.0) % 1.0
    stiff_u = (uu * 18.0) % 1.0
    flange = np.clip((np.minimum(fl_v, 1.0 - fl_v) - 0.06) / 0.05, 0.0, 1.0)
    stiff = np.clip((np.minimum(stiff_u, 1.0 - stiff_u) - 0.03) / 0.04, 0.0, 1.0)

    ox_n = fbm2_tile(uu, vv, 12, 12, octaves=4, salt=787)
    dust_n = fbm2_tile(uu, vv, 10, 10, octaves=4, salt=811)
    wear_n = fbm2_tile(uu, vv, 40, 10, octaves=3, salt=829)

    ox_m = np.clip((ox_n - 0.52) * 2.4, 0.0, 1.0) * 0.55
    du_m = np.clip((dust_n - 0.54) * 2.2, 0.0, 1.0)
    sh_m = np.clip((wear_n - 0.62) * 3.0, 0.0, 1.0)

    sv = 0.16 + 0.08 * flange + 0.05 * stiff + 0.11 * sh_m
    sr = sv * 1.01 * (1.0 - 0.36 * ox_m) + 0.30 * ox_m
    sg = sv * 0.99 * (1.0 - 0.52 * ox_m) + 0.17 * ox_m
    sb = sv * 0.96 * (1.0 - 0.68 * ox_m) + 0.10 * ox_m
    sr = sr * (1.0 - 0.42 * du_m) + 0.72 * (0.42 * du_m)
    sg = sg * (1.0 - 0.42 * du_m) + 0.60 * (0.42 * du_m)
    sb = sb * (1.0 - 0.42 * du_m) + 0.43 * (0.42 * du_m)

    s_ao = np.clip(0.50 + 0.32 * flange + 0.16 * stiff, 0.22, 1.0)
    s_alb = np.stack([sr * (0.76 + 0.24 * s_ao), sg * (0.76 + 0.24 * s_ao), sb * (0.76 + 0.24 * s_ao)], axis=-1)
    s_ht = 0.36 * flange + 0.24 * stiff + 0.16 * wear_n - 0.10 * ox_m
    s_rough = np.clip(0.54 + 0.28 * ox_m + 0.32 * du_m - 0.12 * sh_m, 0.42, 0.94)
    s_metal = np.clip(0.74 - 0.38 * ox_m - 0.48 * du_m + 0.08 * sh_m, 0.12, 0.86)

    p_steel = {
        "alb": os.path.join(TEX_DIR, "jisd_steel_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "jisd_steel_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "jisd_steel_orm.jpg"),
    }
    save_jpg(p_steel["alb"], np.clip(s_alb * 255.0, 0, 255).astype(np.uint8), quality=88)
    save_jpg(p_steel["nrm"], height_to_normal(s_ht, strength=7.4), quality=92, subsampling=0)
    save_jpg(p_steel["orm"], pack_orm(s_ao, s_rough, s_metal), quality=88)
    paths["steel"] = p_steel

    # 4. JakkuISDCharredInterior (Deep soot-blackened ribbed interior breach cavities)
    rib_c = np.clip((0.5 + 0.5 * np.sin(uu * math.tau * 22.0)) ** 2.0, 0.0, 1.0)
    bay_c = np.clip((0.5 + 0.5 * np.sin(vv * math.tau * 14.0)) ** 2.0, 0.0, 1.0)
    ch_n = fbm2_tile(uu, vv, 16, 16, octaves=4, salt=859)
    ch_v = 0.028 + 0.042 * rib_c + 0.028 * bay_c + 0.030 * ch_n
    ch_alb = np.stack([ch_v * 1.04, ch_v * 0.98, ch_v * 0.93], axis=-1)
    ch_ht = 0.40 * rib_c + 0.30 * bay_c + 0.20 * ch_n
    ch_ao = np.clip(0.28 + 0.35 * rib_c + 0.25 * bay_c, 0.14, 0.82)
    ch_rough = np.clip(0.84 + 0.10 * ch_n - 0.12 * rib_c, 0.68, 0.96)
    ch_metal = np.clip(0.30 + 0.18 * rib_c, 0.12, 0.52)

    p_char = {
        "alb": os.path.join(TEX_DIR, "jisd_char_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "jisd_char_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "jisd_char_orm.jpg"),
    }
    save_jpg(p_char["alb"], np.clip(ch_alb * 255.0, 0, 255).astype(np.uint8), quality=88)
    save_jpg(p_char["nrm"], height_to_normal(ch_ht, strength=7.0), quality=92, subsampling=0)
    save_jpg(p_char["orm"], pack_orm(ch_ao, ch_rough, ch_metal), quality=88)
    paths["char"] = p_char

    # 5. JakkuSandDrift (Warm Golden-Ochre Barchan Sand blending tatooine_sand.jpg + tatooine_sand_n.jpg!)
    t_sand_path = os.path.join(TERRAIN_DIR, "tatooine_sand.jpg")
    t_sand_n_path = os.path.join(TERRAIN_DIR, "tatooine_sand_n.jpg")
    if os.path.exists(t_sand_path):
        base_sand = np.asarray(
            Image.open(t_sand_path).convert("RGB").resize((W, H), Image.BILINEAR), dtype=np.float32
        ) / 255.0
    else:
        n_s = fbm2_tile(uu, vv, 16, 16, octaves=5, salt=977)
        base_sand = np.stack([0.78 + 0.08 * n_s, 0.64 + 0.07 * n_s, 0.44 + 0.06 * n_s], axis=-1)

    warp = fbm2_tile(uu, vv, 6, 6, octaves=3, salt=1013) * 0.14
    rip_phase = (uu * 24.0 + vv * 14.0 + warp * 18.0) * math.tau
    ripple = 0.5 + 0.36 * np.sin(rip_phase) + 0.14 * np.sin(2.0 * rip_phase + 0.7)
    fine_grain = fbm2_tile(uu, vv, 64, 64, octaves=3, salt=1049)

    rip_mod = (0.94 + 0.11 * ripple + 0.04 * (fine_grain - 0.5))[..., None]
    # Gentle warm Jakku ochre bias while preserving seamless match to tatooine_sand.jpg!
    ochre_tint = np.array([1.03, 0.96, 0.87], dtype=np.float32)[None, None, :]
    sd_alb = np.clip(base_sand * rip_mod * ochre_tint, 0.0, 1.0)
    sd_ao = np.clip(0.86 + 0.14 * ripple, 0.72, 1.0)

    rip_ht = 0.55 * ripple + 0.18 * fine_grain + 0.25 * fbm2_tile(uu, vv, 10, 10, octaves=3, salt=1087)
    rip_nrm_u8 = height_to_normal(rip_ht, strength=5.8)
    if os.path.exists(t_sand_n_path):
        tn = np.asarray(
            Image.open(t_sand_n_path).convert("RGB").resize((W, H), Image.BILINEAR), dtype=np.float32
        ) / 255.0 * 2.0 - 1.0
        rn = rip_nrm_u8.astype(np.float32) / 255.0 * 2.0 - 1.0
        bx = rn[..., 0] * 0.70 + tn[..., 0] * 0.58
        by = rn[..., 1] * 0.70 + tn[..., 1] * 0.58
        bz = np.maximum(0.25, rn[..., 2] * tn[..., 2])
        inv_b = 1.0 / np.sqrt(bx * bx + by * by + bz * bz + 1e-8)
        sd_nrm_u8 = np.stack(
            [
                np.clip((bx * inv_b * 0.5 + 0.5) * 255.0, 0, 255),
                np.clip((by * inv_b * 0.5 + 0.5) * 255.0, 0, 255),
                np.clip((bz * inv_b * 0.5 + 0.5) * 255.0, 0, 255),
            ],
            axis=-1,
        ).astype(np.uint8)
    else:
        sd_nrm_u8 = rip_nrm_u8

    sd_rough = np.clip(0.89 + 0.06 * (1.0 - ripple) + 0.04 * (fine_grain - 0.5), 0.83, 0.97)
    sd_metal = np.zeros_like(sd_rough)

    p_sand = {
        "alb": os.path.join(TEX_DIR, "jisd_sand_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "jisd_sand_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "jisd_sand_orm.jpg"),
    }
    save_jpg(p_sand["alb"], np.clip(sd_alb * 255.0, 0, 255).astype(np.uint8), quality=88)
    save_jpg(p_sand["nrm"], sd_nrm_u8, quality=92, subsampling=0)
    save_jpg(p_sand["orm"], pack_orm(sd_ao, sd_rough, sd_metal), quality=88)
    paths["sand"] = p_sand

    print("Generated Jakku Crashed ISD 2048px PBR textures in %.1fs" % (time.time() - t0))
    return paths


def _jakku_isd_sand_height(x, y):
    """Low sweeping wind-carved golden-ochre barchan dunes & impact bow-shock berm that bury the
    crashed ISD's plunging nose and aft keel cleanly while KEEPING the iconic triangular main wedge
    hull & terraced superstructure gloriously exposed (matching TFA film ref!), strictly z=0 at rim!"""
    nx = x / 0.995
    ny = y / 0.825
    ang = math.atan2(ny, nx)
    edge_warp = 1.0 + 0.048 * math.sin(ang * 3.0 + 0.4) + 0.026 * math.cos(ang * 5.0 - 0.8)
    r_ell = math.hypot(nx, ny) / edge_warp
    if r_ell >= 1.0:
        return 0.0

    env = (1.0 - r_ell * r_ell) ** 1.35

    # 1. Broad rear-left sand drift banking smoothly against aft stern keel (x ~ -0.72, y ~ +0.16)
    d_stern = math.hypot((x + 0.70) / 0.36, (y - 0.16) / 0.44)
    mound_stern = 0.145 * math.exp(-d_stern * d_stern)

    # 2. Impact bow-shock sand wave piled up in front of the plunging nose (+X, slightly -Y)
    d_bow = math.hypot((x - 0.56) / 0.34, (y + 0.14) / 0.34)
    mound_bow = 0.118 * math.exp(-d_bow * d_bow)

    # 3. Low flanking leeward/windward desert drifts hugging outer hull edges (NEVER blocking main wedge!)
    d_port = math.hypot((x + 0.20) / 0.56, (y + 0.48) / 0.24)
    mound_port = 0.068 * math.exp(-d_port * d_port)
    d_stbd = math.hypot((x - 0.02) / 0.56, (y - 0.44) / 0.28)
    mound_stbd = 0.115 * math.exp(-d_stbd * d_stbd)

    # 4. Crisp Low Asymmetric Wind-Carved BARCHAN SLIP-FACE CRESTS sweeping diagonally across foreground!
    d_c1 = (y + 0.50) - 0.10 * math.sin(x * 3.2 + 0.4) + 0.14 * x
    crest1 = 0.056 * math.exp(-abs(d_c1) / (0.14 if d_c1 < 0 else 0.062))
    d_c2 = (y + 0.26) - 0.11 * math.sin(x * 2.8 - 0.7) + 0.16 * x
    crest2 = 0.044 * math.exp(-abs(d_c2) / (0.15 if d_c2 < 0 else 0.068))
    d_c3 = (x - 0.48) + 0.30 * y - 0.07 * math.sin(y * 4.5)
    crest3 = 0.058 * math.exp(-abs(d_c3) / (0.15 if d_c3 > 0 else 0.072))

    # 5. Subtle drifted sand tongues lapping organically over the very lowest buried forward hull edge
    d_lap = math.hypot((x - 0.36) / 0.26, (y + 0.16) / 0.20)
    sand_lap = 0.048 * math.exp(-d_lap * d_lap)

    rip = 0.0032 * math.sin(x * 34.0 + y * 22.0 + 0.7 * math.sin(y * 9.0))
    total = (mound_stern + mound_bow + mound_port + mound_stbd + crest1 + crest2 + crest3 + sand_lap + rip) * env
    return max(0.0, total)


def _bm_add_isd_wedge_slab(
    bm, uv_layer, M_ship, x0, x1, w0, w1, z_bot, z_top_edge, z_top_ridge,
    mat_top=0, mat_side=1, uv_s=3.2, breach_fn=None, wall_batter=0.0, nx=14, ny=8
):
    """Build a crisp multi-segmented chamfered Star Destroyer dagger-wedge deck tier with angled
    sloped armor walls (wall_batter > 0 widens base relative to top!) and optional blast breaches."""
    v_top = [[None] * (ny + 1) for _ in range(nx + 1)]
    v_bot = [[None] * (ny + 1) for _ in range(nx + 1)]

    for ix in range(nx + 1):
        tx = ix / float(nx)
        x = x0 + (x1 - x0) * tx
        hw_top = 0.5 * (w0 + (w1 - w0) * tx)
        hw_bot = hw_top + wall_batter
        xb = x + (wall_batter * 0.5 if ix == nx else (-wall_batter * 0.3 if ix == 0 else 0.0))
        for iy in range(ny + 1):
            ty = (iy / float(ny)) * 2.0 - 1.0  # -1..+1
            yt = hw_top * ty
            yb = hw_bot * ty
            ay = abs(ty)
            zt = z_top_ridge * (1.0 - ay) + z_top_edge * ay
            zb = z_bot
            if breach_fn is not None:
                dz_b = breach_fn(x, yt, tx, ty)
                if dz_b != 0.0:
                    zt += dz_b
            v_top[ix][iy] = bm.verts.new(M_ship @ Vector((x, yt, zt)))
            v_bot[ix][iy] = bm.verts.new(M_ship @ Vector((xb, yb, zb)))

    inv_ship = M_ship.inverted_safe()
    for ix in range(nx):
        for iy in range(ny):
            ft = bm.faces.new([v_top[ix][iy], v_top[ix + 1][iy], v_top[ix + 1][iy + 1], v_top[ix][iy + 1]])
            ft.material_index = mat_top
            ft.smooth = False
            for lp in ft.loops:
                p = inv_ship @ lp.vert.co
                lp[uv_layer].uv = (p.x * uv_s, p.y * uv_s)

            fb = bm.faces.new([v_bot[ix][iy], v_bot[ix][iy + 1], v_bot[ix + 1][iy + 1], v_bot[ix + 1][iy]])
            fb.material_index = mat_side
            fb.smooth = False
            for lp in fb.loops:
                p = inv_ship @ lp.vert.co
                lp[uv_layer].uv = (p.x * uv_s, p.y * uv_s)

    for ix in range(nx):
        fp = bm.faces.new([v_bot[ix][0], v_bot[ix + 1][0], v_top[ix + 1][0], v_top[ix][0]])
        fp.material_index = mat_side
        fp.smooth = False
        for lp in fp.loops:
            p = inv_ship @ lp.vert.co
            lp[uv_layer].uv = (p.x * uv_s * 1.1, p.z * uv_s * 2.6)

        fs = bm.faces.new([v_bot[ix + 1][ny], v_bot[ix][ny], v_top[ix][ny], v_top[ix + 1][ny]])
        fs.material_index = mat_side
        fs.smooth = False
        for lp in fs.loops:
            p = inv_ship @ lp.vert.co
            lp[uv_layer].uv = (p.x * uv_s * 1.1, p.z * uv_s * 2.6)

    for iy in range(ny):
        fa = bm.faces.new([v_bot[0][iy + 1], v_bot[0][iy], v_top[0][iy], v_top[0][iy + 1]])
        fa.material_index = mat_side
        fa.smooth = False
        for lp in fa.loops:
            p = inv_ship @ lp.vert.co
            lp[uv_layer].uv = (p.y * uv_s * 1.1, p.z * uv_s * 2.6)

        ff = bm.faces.new([v_bot[nx][iy], v_bot[nx][iy + 1], v_top[nx][iy + 1], v_top[nx][iy]])
        ff.material_index = mat_side
        ff.smooth = False
        for lp in ff.loops:
            p = inv_ship @ lp.vert.co
            lp[uv_layer].uv = (p.y * uv_s * 1.1, p.z * uv_s * 2.6)


def _add_isd_shield_globe(bm, uv_layer, M_base, radius, shattered=False, mat_hull=0, mat_steel=2, mat_char=3):
    """Build a 32-segment Imperial KDY ISD-72x Deflector Shield Generator Geodesic Globe on octagonal stalk.
    If shattered=True, blasts away >62% of the outer shell to expose a jagged listing skeletal truss cage!"""
    stalk_prof = [
        (radius * 0.44, -radius * 1.18, mat_steel, 0.0),
        (radius * 0.36, -radius * 0.90, mat_hull, 0.3),
        (radius * 0.28, -radius * 0.56, mat_steel, 0.65),
        (radius * 0.36, -radius * 0.42, mat_hull, 0.85),
    ]
    bm_add_lathe(bm, uv_layer, M_base, stalk_prof, segs=16, smooth=False, cap_bot=True, cap_top=True, u_tiles=2.0)

    n_lon = 32
    n_lat = 12
    rings_o = []
    rings_i = []
    r_in = radius * 0.84
    for il in range(n_lat + 1):
        phi = -math.pi * 0.44 + math.pi * 0.88 * (il / float(n_lat))
        cp, sp = math.cos(phi), math.sin(phi)
        ro = []
        ri = []
        for ic in range(n_lon):
            th = math.tau * ic / n_lon
            dent = 1.0 - (0.09 if (shattered and ic in (4, 5, 6, 7, 8)) else 0.0)
            p_o = M_base @ Vector((radius * dent * cp * math.cos(th), radius * dent * cp * math.sin(th), radius * sp))
            p_i = M_base @ Vector((r_in * cp * math.cos(th), r_in * cp * math.sin(th), r_in * sp))
            ro.append(bm.verts.new(p_o))
            ri.append(bm.verts.new(p_i))
        rings_o.append(ro)
        rings_i.append(ri)

    def _cell_alive(il, ic):
        if not shattered:
            if il >= 7 and (ic in (1, 2, 3, 4, 29, 30, 31)):
                return False
            return True
        else:
            if il <= 2 and (ic < 18 or ic > 25):
                return True
            if il in (3, 4, 5, 6) and (7 <= ic <= 16):
                return True
            return False

    for il in range(n_lat):
        for ic in range(n_lon):
            nic = (ic + 1) % n_lon
            if _cell_alive(il, ic):
                fo = bm.faces.new([rings_o[il][ic], rings_o[il][nic], rings_o[il + 1][nic], rings_o[il + 1][ic]])
                fo.material_index = mat_hull
                fo.smooth = False
                u0, u1 = 2.0 * ic / n_lon, 2.0 * (ic + 1) / n_lon
                v0, v1 = il / float(n_lat), (il + 1) / float(n_lat)
                fo.loops[0][uv_layer].uv = (u0, v0)
                fo.loops[1][uv_layer].uv = (u1, v0)
                fo.loops[2][uv_layer].uv = (u1, v1)
                fo.loops[3][uv_layer].uv = (u0, v1)

                fi = bm.faces.new([rings_i[il][ic], rings_i[il + 1][ic], rings_i[il + 1][nic], rings_i[il][nic]])
                fi.material_index = mat_char
                fi.smooth = False
                for lp in fi.loops:
                    lp[uv_layer].uv = (0.3, 0.3)

    rib_cols = list(range(0, n_lon, 4)) if shattered else list(range(0, n_lon, 8))
    for ic in rib_cols:
        max_il = n_lat - (2 if (shattered and ic in (0, 4, 28)) else 0)
        for il in range(max_il):
            if shattered or (il >= 6):
                bm_add_beam(bm, uv_layer, rings_o[il][ic].co, rings_o[il + 1][ic].co, radius * 0.085, radius * 0.075, mat_idx=mat_steel)
    if shattered:
        for il in (3, 6, 9):
            for ic in range(0, n_lon, 2):
                if ic in (22, 24, 26) and il == 9:
                    continue
                nic = (ic + 2) % n_lon
                bm_add_beam(bm, uv_layer, rings_o[il][ic].co, rings_o[il][nic].co, radius * 0.072, radius * 0.062, mat_idx=mat_steel)
        bm_add_beam(
            bm, uv_layer,
            M_base @ Vector((0, 0, -radius * 0.55)),
            M_base @ Vector((radius * 0.08, -radius * 0.06, radius * 0.68)),
            radius * 0.24, radius * 0.24, mat_idx=mat_steel, twist_deg=15.0
        )


def build_jakku_crashed_isd_mesh(mats):
    MAT_HULL = 0
    MAT_SUPER = 1
    MAT_STEEL = 2
    MAT_CHAR = 3
    MAT_SAND = 4

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    # -----------------------------------------------------------------------
    # 1. DEFORMED GOLDEN-OCHRE BARCHAN SAND IMPACT APRON (84x66, STRICT Y=0.000!)
    # -----------------------------------------------------------------------
    nx_g, ny_g = 84, 66
    grid_v = [[None] * (ny_g + 1) for _ in range(nx_g + 1)]
    for ix in range(nx_g + 1):
        tx = ix / float(nx_g)
        for iy in range(ny_g + 1):
            ty = iy / float(ny_g)
            ux = 2.0 * tx - 1.0
            uy = 2.0 * ty - 1.0
            ex = ux * math.sqrt(max(0.0, 1.0 - 0.5 * uy * uy))
            ey = uy * math.sqrt(max(0.0, 1.0 - 0.5 * ux * ux))
            ang = math.atan2(ey, ex)
            warp = 1.0 + 0.050 * math.sin(ang * 3.0 + 0.4) + 0.028 * math.cos(ang * 5.0 - 0.8)
            wx = max(-1.00, min(1.00, ex * 0.995 * warp))
            wy = max(-0.83, min(0.83, ey * 0.825 * warp))
            if ix == 0 or ix == nx_g or iy == 0 or iy == ny_g:
                wz = 0.0
            else:
                wz = _jakku_isd_sand_height(wx, wy)
            grid_v[ix][iy] = bm.verts.new((wx, wy, wz))

    for ix in range(nx_g):
        for iy in range(ny_g):
            f = bm.faces.new([grid_v[ix][iy], grid_v[ix + 1][iy], grid_v[ix + 1][iy + 1], grid_v[ix][iy + 1]])
            f.material_index = MAT_SAND
            f.smooth = True
            for lp in f.loops:
                p = lp.vert.co
                lp[uv_layer].uv = (p.x * 1.85 + 0.5, p.y * 1.85 + 0.5)

    # -----------------------------------------------------------------------
    # 2. CRASHED IMPERIAL STAR DESTROYER "INFLICTOR" TRANSFORM
    # -----------------------------------------------------------------------
    # Nose (+X_s) plunges diagonally down-right at 21.5 deg pitch, listing 11.5 deg toward camera (-Y),
    # yawed -22 deg so BOTH the iconic colossal triangular main wedge hull AND the wide shattered
    # trapezoidal Command Bridge Tower match uploaded_media_1797752185824.jpg 1-to-1!
    M_ship = (
        Matrix.Translation(Vector((-0.14, 0.04, 0.095)))
        @ Matrix.Rotation(math.radians(-22.0), 4, "Z")
        @ Matrix.Rotation(math.radians(21.5), 4, "Y")
        @ Matrix.Rotation(math.radians(11.5), 4, "X")
    )

    # -----------------------------------------------------------------------
    # 3. MAIN TRIANGULAR WEDGE HULL, RECESSED BRIM TRENCH & 4 GAPING BREACHES
    # -----------------------------------------------------------------------
    def hull_breach_disp(x, y, tx, ty):
        d1 = math.hypot((x - 0.14) / 0.15, (y + 0.16) / 0.12)
        d2 = math.hypot((x + 0.22) / 0.16, (y + 0.28) / 0.12)
        d3 = math.hypot((x - 0.34) / 0.13, (y - 0.08) / 0.10)
        dep = 0.0
        if d1 < 1.0:
            dep -= 0.036 * ((1.0 - d1) ** 1.4)
        if d2 < 1.0:
            dep -= 0.040 * ((1.0 - d2) ** 1.4)
        if d3 < 1.0:
            dep -= 0.032 * ((1.0 - d3) ** 1.4)
        return dep

    # Upper dorsal wedge hull carapace (sleek authentic KDY dagger wedge!)
    _bm_add_isd_wedge_slab(
        bm, uv_layer, M_ship,
        x0=-0.76, x1=0.92, w0=1.08, w1=0.08,
        z_bot=0.012, z_top_edge=0.036, z_top_ridge=0.096,
        mat_top=MAT_HULL, mat_side=MAT_SUPER, uv_s=2.4, breach_fn=hull_breach_disp, wall_batter=0.014, nx=16, ny=10,
    )
    # Recessed dark mid-hull Imperial brim trench core (inset by 0.055!)
    _bm_add_isd_wedge_slab(
        bm, uv_layer, M_ship,
        x0=-0.75, x1=0.88, w0=0.98, w1=0.07,
        z_bot=-0.030, z_top_edge=0.016, z_top_ridge=0.020,
        mat_top=MAT_CHAR, mat_side=MAT_SUPER, uv_s=3.4, nx=14, ny=6,
    )
    # Lower beveled ventral wedge hull (angled inward toward keel -> authentic razor-sharp ISD silhouette!)
    _bm_add_isd_wedge_slab(
        bm, uv_layer, M_ship,
        x0=-0.76, x1=0.86, w0=1.05, w1=0.10,
        z_bot=-0.160, z_top_edge=-0.028, z_top_ridge=-0.024,
        mat_top=MAT_HULL, mat_side=MAT_HULL, uv_s=2.4, wall_batter=-0.14, nx=14, ny=6,
    )

    # Structural cross-ribs, sensor bays & armored manifolds inside BOTH Port & Starboard mid-hull brim trenches!
    for side_sgn in (-1.0, 1.0):
        for bi in range(22):
            t = bi / 21.0
            bx = -0.72 + t * 1.54
            hw = 0.5 * (1.04 + (0.08 - 1.04) * t)
            by = side_sgn * (hw - 0.024)
            ang_w = side_sgn * math.radians(-16.5)
            m_rib = M_ship @ Matrix.Translation((bx, by, -0.005)) @ Matrix.Rotation(ang_w, 4, "Z")
            rw = 0.018 if (bi % 3 == 0) else 0.009
            bm_add_bevel_box(bm, uv_layer, m_rib, rw, 0.044, 0.042, bevel_amt=0.0, mat_idx=MAT_STEEL, uv_scale=(5.0, 5.0))
            if bi % 3 == 1:
                m_pod = M_ship @ Matrix.Translation((bx + 0.024, side_sgn * (hw - 0.030), -0.004)) @ Matrix.Rotation(ang_w, 4, "Z")
                bm_add_bevel_box(bm, uv_layer, m_pod, 0.032, 0.030, 0.026, bevel_amt=0.002, mat_idx=MAT_SUPER, uv_scale=(5.0, 5.0))

    # Central Dorsal Armored Spine & Raised Forward Armored Plate Strips
    _bm_add_isd_wedge_slab(
        bm, uv_layer, M_ship,
        x0=-0.08, x1=0.78, w0=0.22, w1=0.042,
        z_bot=0.068, z_top_edge=0.095, z_top_ridge=0.114,
        mat_top=MAT_HULL, mat_side=MAT_SUPER, uv_s=3.0, wall_batter=0.010, nx=10, ny=4,
    )

    # 3 Gaping Hull Breaches: charred dark cavities + exposed transverse hull ribs + peeled armor shards!
    breach_specs = [
        ( 0.14, -0.16, 0.060, 0.17, 0.12, 901),
        (-0.22, -0.28, 0.052, 0.18, 0.13, 902),
        ( 0.34,  0.08, 0.056, 0.14, 0.11, 903),
    ]
    for (bx, by, bz, blen, bwid, bseed) in breach_specs:
        rng_br = random.Random(bseed)
        m_cav = M_ship @ Matrix.Translation((bx, by, bz - 0.018))
        bm_add_bevel_box(bm, uv_layer, m_cav, blen * 0.92, bwid * 0.88, 0.012, bevel_amt=0.0, mat_idx=MAT_CHAR, uv_scale=(4.0, 4.0))
        for ri in range(6):
            rx = bx - blen * 0.42 + ri * (blen * 0.168)
            p_a = M_ship @ Vector((rx, by - bwid * 0.46, bz - 0.005))
            p_b = M_ship @ Vector((rx + rng_br.uniform(-0.008, 0.008), by + bwid * 0.46, bz - 0.008))
            bm_add_beam(bm, uv_layer, p_a, p_b, 0.009, 0.012, mat_idx=MAT_STEEL, twist_deg=rng_br.uniform(-10, 10))
        for k in range(3):
            anc = M_ship @ Vector((bx + rng_br.uniform(-0.4, 0.4) * blen, by + rng_br.uniform(-0.4, 0.4) * bwid, bz + 0.004))
            v_up = (M_ship.to_3x3() @ Vector((rng_br.uniform(-0.35, 0.35), rng_br.uniform(-0.35, 0.35), 0.85))).normalized()
            v_sd = (M_ship.to_3x3() @ Vector((1.0, rng_br.uniform(-0.5, 0.5), 0.0))).normalized()
            bm_add_torn_shard(bm, uv_layer, anc, v_up, v_sd, length=rng_br.uniform(0.032, 0.058), width=rng_br.uniform(0.024, 0.044), thick=0.007, mat_idx=MAT_HULL)

    # Low-profile Dorsal Hull Armor Greeble Hatch Pads & Forward Maintenance Plates
    rng_dg = random.Random(17205)
    for gi in range(44):
        tx = rng_dg.uniform(0.14, 0.84)
        gx = -0.70 + tx * 1.48
        hw = 0.5 * (1.00 + (0.10 - 1.00) * tx) * 0.84
        gy = rng_dg.uniform(-hw, hw)
        if gx < 0.12 and abs(gy) < 0.34:
            continue
        gz_s = 0.036 + (0.096 - 0.036) * max(0.0, 1.0 - abs(gy) / max(0.05, hw / 0.84))
        gw = rng_dg.uniform(0.036, 0.098)
        gd = rng_dg.uniform(0.026, 0.068)
        gh = rng_dg.uniform(0.006, 0.014)
        m_pad = M_ship @ Matrix.Translation((gx, gy, gz_s + gh * 0.35))
        bm_add_bevel_box(bm, uv_layer, m_pad, gw, gd, gh, bevel_amt=0.002, mat_idx=MAT_HULL, top_mat_idx=MAT_HULL, uv_scale=(4.0, 4.0))

    # -----------------------------------------------------------------------
    # 4. SLEEK MULTI-TIERED ANGLED DORSAL SUPERSTRUCTURE + DENSE GREEBLE CITY!
    # -----------------------------------------------------------------------
    tiers = [
        # (x0, x1, w0, w1, z_bot, z_top_edge, z_top_ridge, batter, n_ribs)
        (-0.74,  0.18, 0.72, 0.24, 0.058, 0.118, 0.132, 0.024, 18),
        (-0.71,  0.02, 0.56, 0.19, 0.114, 0.168, 0.180, 0.020, 15),
        (-0.67, -0.14, 0.42, 0.15, 0.164, 0.214, 0.224, 0.016, 12),
        (-0.63, -0.32, 0.27, 0.13, 0.210, 0.258, 0.264, 0.014,  8),
    ]

    rng_sup_g = random.Random(17411)
    for ti, (tx0, tx1, tw0, tw1, zb, zte, ztr, bat, n_ribs) in enumerate(tiers):
        _bm_add_isd_wedge_slab(
            bm, uv_layer, M_ship,
            x0=tx0 + 0.01, x1=tx1 - 0.01, w0=tw0 - 0.022, w1=tw1 - 0.018,
            z_bot=zb, z_top_edge=zb + (zte - zb) * 0.48, z_top_ridge=zb + (zte - zb) * 0.50,
            mat_top=MAT_CHAR, mat_side=MAT_SUPER, uv_s=3.8, wall_batter=0.0, nx=10, ny=4,
        )
        _bm_add_isd_wedge_slab(
            bm, uv_layer, M_ship,
            x0=tx0, x1=tx1, w0=tw0, w1=tw1,
            z_bot=zb + (zte - zb) * 0.42, z_top_edge=zte, z_top_ridge=ztr,
            mat_top=MAT_HULL, mat_side=MAT_HULL, uv_s=3.2 + ti * 0.3, wall_batter=bat * 0.55, nx=12, ny=6,
        )

        # Dense Star Destroyer KDY Dorsal Deck Greeble Blocks on every terrace ledge! (Eliminates bare slabs!)
        n_gb = 18 - ti * 3
        for gi in range(n_gb):
            f_x = rng_sup_g.uniform(0.06, 0.92)
            gx = tx0 + (tx1 - tx0) * f_x
            hw_loc = 0.5 * (tw0 + (tw1 - tw0) * f_x)
            # Keep clear of next upper tier footprint so greebles pack the exposed terrace perimeter & bow!
            if ti < 3 and gx < tiers[ti + 1][1] - 0.02:
                next_hw = 0.5 * (tiers[ti + 1][2] + (tiers[ti + 1][3] - tiers[ti + 1][2]) * max(0.0, (gx - tiers[ti + 1][0]) / max(0.05, tiers[ti + 1][1] - tiers[ti + 1][0])))
                if hw_loc - next_hw < 0.025:
                    continue
                gy = rng_sup_g.choice([-1.0, 1.0]) * rng_sup_g.uniform(next_hw + 0.014, hw_loc - 0.014)
            else:
                gy = rng_sup_g.uniform(-(hw_loc - 0.018), (hw_loc - 0.018))
            gz_top = ztr * (1.0 - abs(gy) / max(hw_loc, 0.05)) + zte * (abs(gy) / max(hw_loc, 0.05))
            gw = rng_sup_g.uniform(0.024, 0.068)
            gd = rng_sup_g.uniform(0.020, 0.048)
            gh = rng_sup_g.uniform(0.010, 0.024)
            m_gb = M_ship @ Matrix.Translation((gx, gy, gz_top + gh * 0.42))
            bm_add_bevel_box(bm, uv_layer, m_gb, gw, gd, gh, bevel_amt=0.002, mat_idx=MAT_SUPER if (gi % 3 == 0) else MAT_HULL, top_mat_idx=MAT_HULL, uv_scale=(5.0, 5.0))

        th = zte - zb
        for side_sgn in (-1.0, 1.0):
            p_pipe0 = M_ship @ Vector((tx0 + 0.03, side_sgn * (tw0 * 0.5 - 0.008), zb + th * 0.28))
            p_pipe1 = M_ship @ Vector((tx1 - 0.03, side_sgn * (tw1 * 0.5 - 0.006), zb + th * 0.28))
            bm_add_beam(bm, uv_layer, p_pipe0, p_pipe1, 0.007, 0.007, mat_idx=MAT_STEEL)
            for ri in range(n_ribs):
                frac = (ri + 0.5) / float(n_ribs)
                rx = tx0 + (tx1 - tx0) * frac
                hw = 0.5 * (tw0 + (tw1 - tw0) * frac)
                ry = side_sgn * (hw - 0.006)
                ang_s = side_sgn * math.radians(-14.0)
                m_b = M_ship @ Matrix.Translation((rx, ry, zb + th * 0.26)) @ Matrix.Rotation(ang_s, 4, "Z")
                bw_r = 0.011 if (ri % 3 == 0) else 0.006
                bm_add_bevel_box(bm, uv_layer, m_b, bw_r, 0.018, th * 0.56, bevel_amt=0.0, mat_idx=MAT_STEEL, uv_scale=(5.0, 5.0))

    # 8 Authentic Domed Octuple Heavy Turbolaser Turrets flanking Tier 1/Tier 2!
    for side_sgn in (-1.0, 1.0):
        for bi in range(4):
            bx = -0.58 + bi * 0.145
            by = side_sgn * (0.32 - bi * 0.038)
            m_tb = M_ship @ Matrix.Translation((bx, by, 0.130))
            bm_add_bevel_box(bm, uv_layer, m_tb, 0.044, 0.036, 0.022, bevel_amt=0.004, mat_idx=MAT_HULL, uv_scale=(5.0, 5.0))
            for g_off in (-0.008, 0.008):
                p0 = M_ship @ Vector((bx + 0.010, by + g_off, 0.138))
                p1 = M_ship @ Vector((bx + 0.044, by + g_off + side_sgn * 0.006, 0.142 + (0.010 if bi == 2 else 0.0)))
                bm_add_beam(bm, uv_layer, p0, p1, 0.0045, 0.0045, mat_idx=MAT_STEEL)

    # Battle-Torn Superstructure Port Flank Breach (exposed interior steel girders & torn plates!)
    rng_sb = random.Random(17299)
    for k in range(9):
        px = -0.40 + k * 0.068
        py = -0.26 + k * 0.016
        pz = 0.118 + (k % 2) * 0.042
        s1 = (M_ship.to_3x3() @ Vector((rng_sb.uniform(0.015, 0.040), -rng_sb.uniform(0.035, 0.065), rng_sb.uniform(-0.015, 0.015))))
        s2 = (M_ship.to_3x3() @ Vector((rng_sb.uniform(-0.015, 0.025), -rng_sb.uniform(0.018, 0.042), -rng_sb.uniform(0.018, 0.042))))
        bm_add_bent_girder(bm, uv_layer, M_ship @ Vector((px, py, pz)), [s1, s2], 0.009, 0.007, mat_idx=MAT_STEEL)
        if k % 2 == 0:
            bm_add_torn_shard(
                bm, uv_layer, M_ship @ Vector((px, py - 0.014, pz + 0.010)),
                (M_ship.to_3x3() @ Vector((0.2, -0.8, -0.5))).normalized(),
                (M_ship.to_3x3() @ Vector((1.0, 0.0, 0.1))).normalized(),
                length=rng_sb.uniform(0.044, 0.072), width=rng_sb.uniform(0.026, 0.046),
                thick=0.007, mat_idx=MAT_HULL,
            )

    # -----------------------------------------------------------------------
    # 5. ICONIC SHATTERED TAPERED CHEVRON COMMAND BRIDGE TOWER (Film Ref!)
    # -----------------------------------------------------------------------
    # 5A. Stout Tapered Armored Bridge Tower Neck (z_s = 0.252 -> 0.415)
    neck_x = -0.52
    m_neck = M_ship @ Matrix.Translation((neck_x, 0.0, 0.250))
    bm_add_sheared_tower_tier(
        bm, uv_layer, m_neck,
        bx0=0.195, by0=0.160, bx1=0.140, by1=0.116,
        h=0.172, shear_dx=0.0, shear_dy=0.0,
        bevel_amt=0.004, mat_idx=MAT_SUPER, roof_mat_idx=MAT_HULL,
        uv_scale=(3.6, 4.0), chamfer_ratio=0.72,
    )
    # Heavy rear swept armored spine fin + flanking diagonal neck buttresses!
    m_spine = M_ship @ Matrix.Translation((neck_x - 0.070, 0.0, 0.332)) @ Matrix.Rotation(math.radians(-14.0), 4, "Y")
    bm_add_bevel_box(bm, uv_layer, m_spine, 0.068, 0.072, 0.165, bevel_amt=0.003, mat_idx=MAT_HULL, uv_scale=(4.2, 4.2))
    for ny_sgn in (-1.0, 1.0):
        for nr in range(3):
            m_nr = M_ship @ Matrix.Translation((neck_x - 0.038 + nr * 0.038, ny_sgn * 0.064, 0.335))
            bm_add_bevel_box(bm, uv_layer, m_nr, 0.015, 0.018, 0.155, bevel_amt=0.002, mat_idx=MAT_STEEL, uv_scale=(5.0, 5.0))

    m_ng = M_ship @ Matrix.Translation((neck_x + 0.052, -0.046, 0.320))
    bm_add_bevel_box(bm, uv_layer, m_ng, 0.038, 0.034, 0.070, bevel_amt=0.0, mat_idx=MAT_CHAR, uv_scale=(4.0, 4.0))
    for k in range(3):
        bm_add_beam(
            bm, uv_layer,
            M_ship @ Vector((neck_x + 0.060, -0.052 + k * 0.013, 0.280)),
            M_ship @ Vector((neck_x + 0.056, -0.050 + k * 0.013, 0.365)),
            0.008, 0.008, mat_idx=MAT_STEEL, twist_deg=14.0 * k
        )

    # 5B. TRUE TAPERED CHEVRON TRAPEZOIDAL COMMAND BRIDGE HEAD (NOT a straight plank!)
    # Authentic KDY ISD bridge tapers gracefully upward along its lower chin from thick center (z=0.0)
    # to sleek armored wingtips (z=0.045) and sweeps slightly aft in a fierce chevron V-plan!
    M_bridge = (
        M_ship
        @ Matrix.Translation((neck_x + 0.014, 0.0, 0.414))
        @ Matrix.Rotation(math.radians(4.0), 4, "X")
        @ Matrix.Rotation(math.radians(6.5), 4, "Y")
    )

    def _add_tapered_bridge_section(y0, y1, zb0, zb1, zt0, zt1, xf0, xf1, xb0, xb1, mat_side=MAT_SUPER, mat_top=MAT_HULL):
        """Build a clean chamfered trapezoidal bridge wing prism spanning y0..y1."""
        p00 = M_bridge @ Vector((xb0, y0, zb0))
        p01 = M_bridge @ Vector((xf0, y0, zb0))
        p02 = M_bridge @ Vector((xf0, y0, zt0))
        p03 = M_bridge @ Vector((xb0, y0, zt0))
        p10 = M_bridge @ Vector((xb1, y1, zb1))
        p11 = M_bridge @ Vector((xf1, y1, zb1))
        p12 = M_bridge @ Vector((xf1, y1, zt1))
        p13 = M_bridge @ Vector((xb1, y1, zt1))
        vs = [bm.verts.new(p) for p in (p00, p01, p02, p03, p10, p11, p12, p13)]
        quads = [
            ([vs[0], vs[1], vs[5], vs[4]], mat_top),   # bottom sloped chin
            ([vs[3], vs[7], vs[6], vs[2]], mat_top),   # top armored deck
            ([vs[1], vs[2], vs[6], vs[5]], mat_side),  # front chevron face
            ([vs[4], vs[7], vs[3], vs[0]], mat_side),  # rear armored bulkhead
            ([vs[0], vs[3], vs[2], vs[1]], mat_side),  # y0 cap
            ([vs[4], vs[5], vs[6], vs[7]], mat_side),  # y1 cap
        ]
        inv_b = M_bridge.inverted_safe()
        for qv, mi in quads:
            f = bm.faces.new(qv)
            f.material_index = mi
            f.smooth = False
            f.normal_update()
            for lp in f.loops:
                pl = inv_b @ lp.vert.co
                lp[uv_layer].uv = (pl.y * 4.2 + pl.x * 2.0, pl.z * 5.0 + pl.x * 2.0)

    # Center armored command bridge chin (sloped trapezoid!)
    _add_tapered_bridge_section(-0.18, 0.16, 0.008, 0.012, 0.048, 0.048, 0.072, 0.068, -0.074, -0.072, MAT_SUPER, MAT_HULL)
    # Recessed charred black interior command bridge viewport deck bay!
    bm_add_bevel_box(bm, uv_layer, M_bridge @ Matrix.Translation((-0.010, -0.01, 0.068)), 0.112, 0.340, 0.040, bevel_amt=0.0, mat_idx=MAT_CHAR, uv_scale=(4.5, 4.5))
    # 7 Broken armored vertical command viewport mullion pillars
    for mi in range(7):
        my = -0.145 + mi * 0.048
        if mi == 4:
            continue
        bm_add_beam(
            bm, uv_layer,
            M_bridge @ Vector((0.062, my, 0.044)),
            M_bridge @ Vector((0.052, my, 0.092)),
            0.007, 0.010, mat_idx=MAT_STEEL, twist_deg=(18.0 if mi == 5 else 0.0)
        )
    # Upper overhanging beveled chevron bridge roof brow!
    _add_tapered_bridge_section(-0.20, 0.18, 0.088, 0.088, 0.132, 0.130, 0.076, 0.070, -0.078, -0.074, MAT_SUPER, MAT_HULL)

    # Port (-Y, left-upper) Swept Tapered Trapezoidal Bridge Wing (iconic thick-to-tapered ISD wedge wing!)
    _add_tapered_bridge_section(-0.34, -0.17, 0.046, 0.008, 0.126, 0.132, 0.032, 0.072, -0.082, -0.074, MAT_SUPER, MAT_HULL)
    _add_tapered_bridge_section(-0.38, -0.33, 0.056, 0.046, 0.118, 0.126, 0.016, 0.032, -0.078, -0.082, MAT_HULL, MAT_HULL)
    # Armored raised dorsal terrace blisters atop the port bridge roof
    bm_add_bevel_box(bm, uv_layer, M_bridge @ Matrix.Translation((-0.016, -0.10, 0.142)), 0.095, 0.140, 0.022, bevel_amt=0.003, mat_idx=MAT_HULL, uv_scale=(4.8, 4.8))
    bm_add_bevel_box(bm, uv_layer, M_bridge @ Matrix.Translation((-0.020, -0.24, 0.138)), 0.082, 0.105, 0.020, bevel_amt=0.003, mat_idx=MAT_HULL, uv_scale=(4.8, 4.8))

    # Starboard (+Y, right-upper) SHATTERED TAPERED SKELETAL BRIDGE WING (matches photo right-wing ruin!)
    bm_add_beam(bm, uv_layer, M_bridge @ Vector((-0.068, 0.15, 0.126)), M_bridge @ Vector((-0.072, 0.36, 0.114)), 0.022, 0.018, mat_idx=MAT_STEEL)
    bm_add_beam(bm, uv_layer, M_bridge @ Vector(( 0.058, 0.15, 0.122)), M_bridge @ Vector(( 0.024, 0.34, 0.108)), 0.018, 0.016, mat_idx=MAT_STEEL)
    bm_add_beam(bm, uv_layer, M_bridge @ Vector((-0.064, 0.15, 0.016)), M_bridge @ Vector((-0.068, 0.34, 0.048)), 0.020, 0.017, mat_idx=MAT_STEEL)
    bm_add_beam(bm, uv_layer, M_bridge @ Vector(( 0.054, 0.15, 0.018)), M_bridge @ Vector(( 0.022, 0.31, 0.048)), 0.016, 0.015, mat_idx=MAT_STEEL)

    for wi in range(7):
        t_w = wi / 6.0
        wy = 0.165 + t_w * 0.175
        zb_w = 0.018 + t_w * 0.030
        zt_w = 0.122 - t_w * 0.012
        xf_w = 0.054 - t_w * 0.030
        bm_add_beam(bm, uv_layer, M_bridge @ Vector((-0.066, wy, zb_w)), M_bridge @ Vector((-0.068, wy, zt_w)), 0.010, 0.010, mat_idx=MAT_STEEL)
        bm_add_beam(bm, uv_layer, M_bridge @ Vector(( xf_w,  wy, zb_w)), M_bridge @ Vector(( xf_w,  wy, zt_w)), 0.009, 0.009, mat_idx=MAT_STEEL)
        bm_add_beam(bm, uv_layer, M_bridge @ Vector((-0.066, wy, 0.5 * (zb_w + zt_w))), M_bridge @ Vector((xf_w, wy, 0.5 * (zb_w + zt_w))), 0.011, 0.009, mat_idx=MAT_STEEL)
        if wi < 6:
            bm_add_beam(bm, uv_layer, M_bridge @ Vector((xf_w, wy, zb_w)), M_bridge @ Vector((xf_w - 0.005, wy + 0.029, zt_w)), 0.007, 0.007, mat_idx=MAT_STEEL)

    # Partial jagged torn armor backing clinging to the blasted starboard bridge wing
    bm_add_bevel_box(bm, uv_layer, M_bridge @ Matrix.Translation((-0.072, 0.24, 0.078)), 0.014, 0.145, 0.072, bevel_amt=0.002, mat_idx=MAT_HULL, uv_scale=(4.5, 4.5))
    bm_add_bevel_box(bm, uv_layer, M_bridge @ Matrix.Translation((-0.012, 0.24, 0.126)), 0.105, 0.130, 0.016, bevel_amt=0.002, mat_idx=MAT_HULL, uv_scale=(4.5, 4.5))

    # Dangling Twisted Trusses & Torn Armor Shards drooping beneath BOTH shattered bridge wings!
    rng_bw = random.Random(17355)
    for anc_loc in (
        Vector(( 0.01,  0.31, 0.044)),
        Vector((-0.04,  0.33, 0.046)),
        Vector(( 0.03,  0.24, 0.032)),
        Vector((-0.03,  0.19, 0.024)),
        Vector(( 0.02, -0.28, 0.034)),
        Vector((-0.03, -0.21, 0.022)),
    ):
        p_anc = M_bridge @ anc_loc
        s1 = Vector((rng_bw.uniform(-0.016, 0.020), rng_bw.uniform(-0.016, 0.020), -rng_bw.uniform(0.034, 0.064)))
        s2 = Vector((rng_bw.uniform(-0.018, 0.018), rng_bw.uniform(-0.018, 0.018), -rng_bw.uniform(0.022, 0.048)))
        bm_add_bent_girder(bm, uv_layer, p_anc, [s1, s2], 0.0085, 0.0065, mat_idx=MAT_STEEL)
        bm_add_torn_shard(
            bm, uv_layer, p_anc,
            Vector((rng_bw.uniform(-0.22, 0.22), rng_bw.uniform(-0.22, 0.22), -1.0)).normalized(),
            (M_bridge.to_3x3() @ Vector((1.0, 0.0, 0.0))).normalized(),
            length=rng_bw.uniform(0.038, 0.072), width=rng_bw.uniform(0.020, 0.038),
            thick=0.006, mat_idx=MAT_HULL,
        )

    # 5C. TWIN 32-SEG DEFLECTOR SHIELD GENERATOR GLOBES (Left battered, Right shattered skeletal cage!)
    M_globe_l = M_bridge @ Matrix.Translation((-0.022, -0.245, 0.202))
    _add_isd_shield_globe(bm, uv_layer, M_globe_l, radius=0.058, shattered=False, mat_hull=MAT_HULL, mat_steel=MAT_STEEL, mat_char=MAT_CHAR)

    M_globe_r = (
        M_bridge
        @ Matrix.Translation((-0.018, 0.255, 0.192))
        @ Matrix.Rotation(math.radians(17.0), 4, "X")
        @ Matrix.Rotation(math.radians(10.0), 4, "Y")
    )
    _add_isd_shield_globe(bm, uv_layer, M_globe_r, radius=0.056, shattered=True, mat_hull=MAT_HULL, mat_steel=MAT_STEEL, mat_char=MAT_CHAR)

    # Authentic ISD Central Targeting / Tractor-Beam Communications Array (stepped base + tapered tower + slotted radar frame!)
    bm_add_bevel_box(bm, uv_layer, M_bridge @ Matrix.Translation((-0.018, 0.0, 0.150)), 0.078, 0.095, 0.038, bevel_amt=0.003, mat_idx=MAT_HULL, uv_scale=(4.8, 4.8))
    p_m0 = M_bridge @ Vector((-0.016, 0.0, 0.165))
    p_m1 = M_bridge @ Vector((-0.008, 0.008, 0.245))
    p_m2 = M_bridge @ Vector(( 0.006, 0.022, 0.285))
    bm_add_beam(bm, uv_layer, p_m0, p_m1, 0.022, 0.018, mat_idx=MAT_STEEL)
    bm_add_beam(bm, uv_layer, p_m1, p_m2, 0.015, 0.012, mat_idx=MAT_STEEL, twist_deg=10.0)
    # Tiered Imperial slotted tractor-beam sensor array bars (NO plain wooden cross!)
    for z_off, span_y, bw_a in ((0.228, 0.078, 0.012), (0.254, 0.058, 0.010), (0.274, 0.036, 0.008)):
        pa = M_bridge @ Vector((-0.005, -span_y, z_off))
        pb = M_bridge @ Vector((-0.005,  span_y, z_off))
        bm_add_beam(bm, uv_layer, pa, pb, bw_a, bw_a, mat_idx=MAT_STEEL)
    for sy_s in (-0.055, -0.025, 0.025, 0.055):
        bm_add_beam(bm, uv_layer, M_bridge @ Vector((-0.005, sy_s, 0.224)), M_bridge @ Vector((-0.005, sy_s * 0.72, 0.258)), 0.006, 0.006, mat_idx=MAT_STEEL)

    # 6 Sagging Catenary Steel Cables draped organically across the shattered bridge top & wings!
    bm_add_catenary_cable(bm, uv_layer, p_m2, M_globe_r @ Vector((0.0, -0.02, 0.048)), sag=0.034, radius=0.0028, segs=10, sides=8, mat_idx=MAT_STEEL)
    bm_add_catenary_cable(bm, uv_layer, p_m1, M_globe_r @ Vector((0.03, 0.01, -0.01)), sag=0.028, radius=0.0024, segs=10, sides=8, mat_idx=MAT_STEEL)
    bm_add_catenary_cable(bm, uv_layer, p_m1, M_globe_l @ Vector((0.02, 0.03, 0.036)), sag=0.024, radius=0.0024, segs=10, sides=8, mat_idx=MAT_STEEL)
    bm_add_catenary_cable(bm, uv_layer, M_bridge @ Vector((0.03, 0.14, 0.026)), M_bridge @ Vector((0.02, 0.33, 0.03)), sag=0.042, radius=0.0026, segs=10, sides=8, mat_idx=MAT_STEEL)
    bm_add_catenary_cable(bm, uv_layer, M_bridge @ Vector((0.04, -0.05, 0.02)), M_ship @ Vector((neck_x + 0.08, -0.08, 0.28)), sag=0.032, radius=0.0028, segs=10, sides=8, mat_idx=MAT_STEEL)
    bm_add_catenary_cable(bm, uv_layer, M_globe_r @ Vector((0.0, 0.04, 0.01)), M_bridge @ Vector((0.01, 0.34, 0.10)), sag=0.026, radius=0.0022, segs=8, sides=8, mat_idx=MAT_STEEL)

    # -----------------------------------------------------------------------
    # 6. STERN SUBLIGHT THRUSTER BAY (3 Main 32-Seg KDY Engine Bells + 4 Aux!)
    # -----------------------------------------------------------------------
    bm_add_bevel_box(bm, uv_layer, M_ship @ Matrix.Translation((-0.755, 0.0, -0.025)), 0.035, 0.88, 0.12, bevel_amt=0.0, mat_idx=MAT_CHAR, uv_scale=(4.0, 4.0))

    def _add_stern_bell(sy, sz, r_exit, length, segs=32):
        M_b = M_ship @ Matrix.Translation((-0.745, sy, sz)) @ Matrix.Rotation(math.radians(-90.0), 4, "Y")
        prof = [
            (r_exit * 0.74, 0.00, MAT_STEEL, 0.00),
            (r_exit * 0.88, 0.35 * length, MAT_STEEL, 0.35),
            (r_exit * 1.00, 0.96 * length, MAT_STEEL, 0.95),
            (r_exit * 0.96, 1.00 * length, MAT_STEEL, 1.00),
            (r_exit * 0.84, 0.94 * length, MAT_CHAR, 0.88),
            (r_exit * 0.42, 0.24 * length, MAT_CHAR, 0.22),
        ]
        bm_add_lathe(bm, uv_layer, M_b, prof, segs=segs, smooth=True, cap_bot=False, cap_top=True, u_tiles=2.0)

    for sy in (-0.255, 0.0, 0.255):
        _add_stern_bell(sy, -0.022, r_exit=0.068, length=0.115, segs=32)
    for sy, sz in ((-0.132, 0.018), (-0.132, -0.056), (0.132, 0.018), (0.132, -0.056)):
        _add_stern_bell(sy, sz, r_exit=0.030, length=0.075, segs=24)

    # -----------------------------------------------------------------------
    # 7. SCATTERED HALF-BURIED HULL ARMOR DEBRIS & FALLEN GIRDERS IN SAND!
    # -----------------------------------------------------------------------
    debris_plates = [
        (( 0.56, -0.34, 0.012), (0.15, 0.095, 0.015), (0.58, -0.30, 0.32), MAT_HULL),
        (( 0.20, -0.56, 0.010), (0.17, 0.105, 0.015), (0.52,  0.22, -0.28), MAT_HULL),
        ((-0.34, -0.58, 0.012), (0.14, 0.088, 0.015), (0.64, -0.18, 0.48), MAT_SUPER),
        (( 0.68,  0.14, 0.014), (0.13, 0.082, 0.015), (-0.54, 0.32, 0.72), MAT_HULL),
        (( 0.04,  0.54, 0.016), (0.16, 0.092, 0.015), (-0.60, -0.20, 0.18), MAT_HULL),
        ((-0.66, -0.42, 0.016), (0.15, 0.096, 0.015), (0.48,  0.28, -0.52), MAT_SUPER),
    ]
    for pos, dim, rot_e, mat_i in debris_plates:
        m_dp = Matrix.Translation(pos) @ Euler(rot_e, "XYZ").to_matrix().to_4x4()
        bm_add_bevel_box(bm, uv_layer, m_dp, dim[0], dim[1], dim[2], bevel_amt=0.003, mat_idx=mat_i, uv_scale=(3.5, 3.5))

    for fp0, fp1 in (
        (( 0.42, -0.44, 0.004), ( 0.54, -0.32, 0.095)),
        ((-0.14, -0.56, 0.004), (-0.02, -0.48, 0.082)),
        (( 0.62, -0.10, 0.006), ( 0.74, -0.16, 0.088)),
    ):
        bm_add_beam(bm, uv_layer, fp0, fp1, 0.015, 0.013, mat_idx=MAT_STEEL, twist_deg=14.0)

    # STRICT GROUND SAFETY CLAMP: NO vertex ever dips below Y=0.000!
    for v in bm.verts:
        if v.co.z < 0.0:
            v.co.z = 0.002

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("JakkuCrashedISDMesh")
    bm.to_mesh(mesh)
    bm.free()

    for m in mats:
        mesh.materials.append(m)

    obj = bpy.data.objects.new("JakkuCrashedISD", mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def render_jakku_isd_audit(obj, sand_tex_paths):
    configure_cycles_render(res_x=1280, res_y=720, samples=36)
    scene = bpy.context.scene
    scene.view_settings.exposure = 0.08

    world = bpy.data.worlds.new("JakkuISDSkyWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.86, 0.74, 0.56, 1.0)
    ramp.color_ramp.elements[1].position = 0.52
    ramp.color_ramp.elements[1].color = (0.50, 0.64, 0.78, 1.0)
    e_h = ramp.color_ramp.elements.new(0.14)
    e_h.color = (0.92, 0.84, 0.70, 1.0)
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.25
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    temp_objs = []
    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=12, y_segments=12, size=18.0)
    uv_g = bm_g.loops.layers.uv.new("UVMap")
    for f in bm_g.faces:
        for lp in f.loops:
            p = lp.vert.co
            lp[uv_g].uv = (p.x * 1.85 + 0.5, p.y * 1.85 + 0.5)
    m_g = bpy.data.meshes.new("TmpJakkuISDGround")
    bm_g.to_mesh(m_g)
    bm_g.free()
    mat_g = build_pbr_material("TmpJakkuISDGroundMat", sand_tex_paths, emit_strength=0.0, normal_strength=0.85)
    m_g.materials.append(mat_g)
    o_g = bpy.data.objects.new("TmpJakkuISDGround", m_g)
    o_g.location = Vector((0.0, 0.0, 0.0003))
    scene.collection.objects.link(o_g)
    temp_objs.append(o_g)

    sun_d = bpy.data.lights.new("JakkuISDSun", type="SUN")
    sun_d.energy = 6.2
    sun_d.color = (1.0, 0.89, 0.70)
    sun_d.angle = math.radians(1.6)
    sun_o = bpy.data.objects.new("JakkuISDSun", sun_d)
    scene.collection.objects.link(sun_o)
    sun_o.rotation_euler = Vector((-0.58, 0.62, -0.52)).normalized().to_track_quat("-Z", "Y").to_euler()
    temp_objs.append(sun_o)

    fill_d = bpy.data.lights.new("JakkuISDSkyFill", type="SUN")
    fill_d.energy = 1.35
    fill_d.color = (0.76, 0.85, 0.98)
    fill_d.angle = math.radians(14.0)
    fill_o = bpy.data.objects.new("JakkuISDSkyFill", fill_d)
    scene.collection.objects.link(fill_o)
    fill_o.rotation_euler = Vector((0.55, -0.55, -0.62)).normalized().to_track_quat("-Z", "Y").to_euler()
    temp_objs.append(fill_o)

    # Hero film-reference camera angle: sweeps across the FULL triangular Star Destroyer wedge hull
    # plunging diagonally into crisp golden barchan dunes + towering shattered Command Bridge Tower!
    cam_d = bpy.data.cameras.new("JakkuISDCam")
    cam_d.lens = 36.0
    cam_o = bpy.data.objects.new("JakkuISDCam", cam_d)
    scene.collection.objects.link(cam_o)
    cam_o.location = Vector((0.68, -2.02, 0.34))
    look_at(cam_o, (-0.16, 0.00, 0.34))
    scene.camera = cam_o
    temp_objs.append(cam_o)

    out_png = os.path.join(RENDER_DIR, "jakku_crashed_isd_ref.png")
    scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)
    print("Rendered Jakku Crashed ISD Ref:", out_png)

    for to in temp_objs:
        bpy.data.objects.remove(to, do_unlink=True)


def build_asset_jakku_isd():
    t0 = time.time()
    clear_scene()
    tex = generate_jakku_isd_textures()
    mats = [
        build_pbr_material("JakkuISDHull", tex["hull"], emit_strength=0.0, normal_strength=1.15),
        build_pbr_material("JakkuISDSuperstructure", tex["super"], emit_strength=0.0, normal_strength=1.20),
        build_pbr_material("JakkuISDSteel", tex["steel"], emit_strength=0.0, normal_strength=1.15),
        build_pbr_material("JakkuISDCharredInterior", tex["char"], emit_strength=0.0, normal_strength=1.05),
        build_pbr_material("JakkuSandDrift", tex["sand"], emit_strength=0.0, normal_strength=1.05),
    ]
    obj = build_jakku_crashed_isd_mesh(mats)

    verts, tris = count_mesh_stats([obj])
    aabb = compute_godot_aabb([obj])
    print(
        "Jakku Crashed ISD Godot AABB: X=[%.3f, %.3f] (%.3f) | Y=[%.3f, %.3f] (%.3f) | Z=[%.3f, %.3f] (%.3f)"
        % (aabb[0], aabb[1], aabb[1] - aabb[0], aabb[2], aabb[3], aabb[3] - aabb[2], aabb[4], aabb[5], aabb[5] - aabb[4])
    )
    print("Jakku Crashed ISD stats: verts=%d | tris=%d | mats=%s" % (verts, tris, [m.name for m in obj.data.materials]))

    render_jakku_isd_audit(obj, tex["sand"])

    out_glb = os.path.join(ENV_DIR, "jakku_crashed_isd.glb")
    export_glb(out_glb, [obj], image_quality=86)
    sz_b = os.path.getsize(out_glb)
    print(
        "EXPORTED JAKKU CRASHED ISD: %s | %d bytes (%.2f MB) | verts=%d | tris=%d | %.1fs"
        % (out_glb, sz_b, sz_b / (1024.0 * 1024.0), verts, tris, time.time() - t0)
    )
    assert 28000 <= tris <= 42000, "Jakku Crashed ISD tris outside 28000-42000 budget: %d" % tris


# ===========================================================================
# ASSET 3: HOME ONE REBEL BRIEFING ROOM (18k-28k tris, 24m x 18m x 9.5m)
# ===========================================================================
def generate_briefing_room_textures():
    t0 = time.time()
    W, H = 2048, 2048
    uu, vv = make_uv_grid(W, H)
    paths = {}

    # 1. HomeOneBulkhead (Warm Mon Calamari cream-taupe curved brushed hull paneling!)
    px, py = 8, 8
    cx = np.floor(uu * px).astype(np.int32)
    cy = np.floor(vv * py).astype(np.int32)
    fx = uu * px - cx
    fy = vv * py - cy
    hc = hash2(cx, cy, 41)

    seam_x = np.minimum(fx, 1.0 - fx)
    seam_y = np.minimum(fy, 1.0 - fy)
    seam = np.minimum(seam_x, seam_y)
    groove = np.clip((seam - 0.012) / 0.020, 0.0, 1.0)
    sub_y = np.clip((np.abs(fy - 0.35) - 0.008) / 0.012, 0.0, 1.0)
    panel = 0.72 * groove + 0.28 * sub_y

    brush = fbm2_tile(uu, vv, 48, 12, octaves=3, salt=1103)
    wear = fbm2_tile(uu, vv, 10, 10, octaves=4, salt=1129)
    # Warm Mon Calamari ivory-taupe / brushed champagne naval hull (harmonizes with Home One!)
    bv = 0.62 + 0.06 * hc + 0.04 * (brush - 0.5) + 0.06 * (wear - 0.5)
    ao = np.clip(0.62 + 0.38 * panel, 0.28, 1.0)
    alb = np.stack(
        [
            np.clip(bv * 1.04 * (0.78 + 0.22 * ao), 0.08, 0.90),
            np.clip(bv * 0.98 * (0.78 + 0.22 * ao), 0.08, 0.86),
            np.clip(bv * 0.88 * (0.78 + 0.22 * ao), 0.07, 0.78),
        ],
        axis=-1,
    )
    ht = 0.52 * panel + 0.14 * hc + 0.12 * brush + 0.08 * wear
    rough = np.clip(0.42 + 0.14 * (1.0 - panel) + 0.10 * (wear - 0.5), 0.30, 0.72)
    metal = np.clip(0.32 + 0.14 * panel - 0.08 * (1.0 - wear), 0.16, 0.52)

    p_bulk = {
        "alb": os.path.join(TEX_DIR, "h1br_bulk_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "h1br_bulk_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "h1br_bulk_orm.jpg"),
    }
    save_jpg(p_bulk["alb"], np.clip(alb * 255.0, 0, 255).astype(np.uint8), quality=90)
    save_jpg(p_bulk["nrm"], height_to_normal(ht, strength=6.0), quality=92, subsampling=0)
    save_jpg(p_bulk["orm"], pack_orm(ao, rough, metal), quality=90)
    paths["bulkhead"] = p_bulk

    # 2. HomeOneDeckSteel (Brushed dark warm-slate tactical floor decking with machined treads!)
    dx = np.floor(uu * 12).astype(np.int32)
    dy = np.floor(vv * 12).astype(np.int32)
    dfx = uu * 12 - dx
    dfy = vv * 12 - dy
    dh = hash2(dx, dy, 83)

    d_seam = np.minimum(np.minimum(dfx, 1.0 - dfx), np.minimum(dfy, 1.0 - dfy))
    d_groove = np.clip((d_seam - 0.015) / 0.022, 0.0, 1.0)
    tread = (0.5 + 0.5 * np.sin((uu + vv) * math.tau * 72.0)) * (0.5 + 0.5 * np.sin((uu - vv) * math.tau * 72.0))
    scuff = fbm2_tile(uu, vv, 14, 14, octaves=4, salt=1163)

    dv = 0.18 + 0.05 * dh + 0.03 * tread + 0.06 * (scuff - 0.5)
    d_ao = np.clip(0.54 + 0.46 * d_groove - 0.08 * (1.0 - tread), 0.24, 1.0)
    d_alb = np.stack(
        [
            np.clip(dv * 0.94 * (0.76 + 0.24 * d_ao), 0.04, 0.50),
            np.clip(dv * 0.99 * (0.76 + 0.24 * d_ao), 0.04, 0.52),
            np.clip(dv * 1.05 * (0.76 + 0.24 * d_ao), 0.05, 0.56),
        ],
        axis=-1,
    )
    d_ht = 0.48 * d_groove + 0.22 * tread + 0.12 * dh + 0.10 * scuff
    d_rough = np.clip(0.46 + 0.18 * (1.0 - d_groove) + 0.12 * scuff - 0.08 * tread, 0.30, 0.78)
    d_metal = np.clip(0.68 - 0.18 * (1.0 - d_groove) - 0.12 * scuff, 0.36, 0.84)

    p_deck = {
        "alb": os.path.join(TEX_DIR, "h1br_deck_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "h1br_deck_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "h1br_deck_orm.jpg"),
    }
    save_jpg(p_deck["alb"], np.clip(d_alb * 255.0, 0, 255).astype(np.uint8), quality=90)
    save_jpg(p_deck["nrm"], height_to_normal(d_ht, strength=6.8), quality=92, subsampling=0)
    save_jpg(p_deck["orm"], pack_orm(d_ao, d_rough, d_metal), quality=90)
    paths["deck"] = p_deck

    # 3. HomeOneTrimMetal (Machined brushed gunmetal-titanium for Holotable, Baffle Ring, Rails)
    tx = np.floor(uu * 16).astype(np.int32)
    ty = np.floor(vv * 8).astype(np.int32)
    tfx = uu * 16 - tx
    tfy = vv * 8 - ty
    th = hash2(tx, ty, 127)
    ts = np.minimum(np.minimum(tfx, 1.0 - tfx), np.minimum(tfy, 1.0 - tfy))
    t_gr = np.clip((ts - 0.015) / 0.025, 0.0, 1.0)
    t_br = fbm2_tile(uu, vv, 64, 12, octaves=3, salt=1187)
    t_grime = fbm2_tile(uu, vv, 12, 12, octaves=3, salt=1213)

    tv = 0.25 + 0.07 * th + 0.05 * t_br + 0.04 * (t_grime - 0.5)
    t_ao = np.clip(0.56 + 0.44 * t_gr, 0.26, 1.0)
    t_alb = np.stack(
        [
            np.clip(tv * 0.96 * (0.78 + 0.22 * t_ao), 0.05, 0.62),
            np.clip(tv * 1.00 * (0.78 + 0.22 * t_ao), 0.05, 0.64),
            np.clip(tv * 1.04 * (0.78 + 0.22 * t_ao), 0.06, 0.68),
        ],
        axis=-1,
    )
    t_ht = 0.44 * t_gr + 0.24 * t_br + 0.14 * th + 0.08 * t_grime
    t_rough = np.clip(0.32 + 0.16 * (1.0 - t_gr) + 0.12 * t_grime, 0.22, 0.66)
    t_metal = np.clip(0.84 - 0.14 * (1.0 - t_gr) - 0.08 * t_grime, 0.56, 0.94)

    p_trim = {
        "alb": os.path.join(TEX_DIR, "h1br_trim_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "h1br_trim_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "h1br_trim_orm.jpg"),
    }
    save_jpg(p_trim["alb"], np.clip(t_alb * 255.0, 0, 255).astype(np.uint8), quality=90)
    save_jpg(p_trim["nrm"], height_to_normal(t_ht, strength=6.5), quality=92, subsampling=0)
    save_jpg(p_trim["orm"], pack_orm(t_ao, t_rough, t_metal), quality=90)
    paths["trim"] = p_trim

    # 4. HomeOneUpholstery (Warm-slate padded ribbed amphitheater seating fabric/leather!)
    rib_v = (vv * 18.0) % 1.0
    bolster = np.sin(rib_v * math.pi) ** 0.55
    stitch_u = np.clip((np.abs(((uu * 10.0) % 1.0) - 0.5) - 0.015) / 0.025, 0.0, 1.0)
    grain = fbm2_tile(uu, vv, 96, 96, octaves=3, salt=1249)
    mottle = fbm2_tile(uu, vv, 8, 8, octaves=3, salt=1277)

    uv_v = 0.22 + 0.07 * bolster + 0.03 * (grain - 0.5) + 0.04 * (mottle - 0.5)
    u_ao = np.clip(0.55 + 0.45 * bolster * stitch_u, 0.26, 1.0)
    # Warm olive-slate / Rebel military taupe-blue upholstery
    u_alb = np.stack(
        [
            np.clip(uv_v * 0.98 * (0.76 + 0.24 * u_ao), 0.05, 0.46),
            np.clip(uv_v * 0.94 * (0.76 + 0.24 * u_ao), 0.05, 0.44),
            np.clip(uv_v * 0.90 * (0.76 + 0.24 * u_ao), 0.05, 0.42),
        ],
        axis=-1,
    )
    u_ht = 0.62 * bolster * stitch_u + 0.22 * grain + 0.10 * mottle
    u_rough = np.clip(0.80 + 0.10 * (1.0 - bolster) + 0.06 * grain, 0.72, 0.94)
    u_metal = np.full_like(u_rough, 0.03)

    p_uph = {
        "alb": os.path.join(TEX_DIR, "h1br_uph_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "h1br_uph_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "h1br_uph_orm.jpg"),
    }
    save_jpg(p_uph["alb"], np.clip(u_alb * 255.0, 0, 255).astype(np.uint8), quality=90)
    save_jpg(p_uph["nrm"], height_to_normal(u_ht, strength=7.2), quality=92, subsampling=0)
    save_jpg(p_uph["orm"], pack_orm(u_ao, u_rough, u_metal), quality=90)
    paths["upholstery"] = p_uph

    # 5. HomeOneAmberLights (Recessed warm-amber Mon Calamari wall sconce strips & step lights!)
    slat = np.clip((np.abs(((vv * 28.0) % 1.0) - 0.5) - 0.10) / 0.08, 0.0, 1.0)
    edge_u = np.clip(np.minimum(uu, 1.0 - uu) / 0.14, 0.0, 1.0)
    glow_m = slat * (0.35 + 0.65 * edge_u)
    a_alb = np.stack(
        [
            0.16 + 0.84 * glow_m,
            0.12 + 0.64 * glow_m,
            0.08 + 0.26 * glow_m,
        ],
        axis=-1,
    )
    a_emi = np.stack(
        [
            np.clip(glow_m * 1.00, 0.0, 1.0),
            np.clip(glow_m * 0.66, 0.0, 1.0),
            np.clip(glow_m * 0.22, 0.0, 1.0),
        ],
        axis=-1,
    )
    a_ht = 0.70 * (1.0 - slat) + 0.20 * edge_u
    p_amb = {
        "alb": os.path.join(TEX_DIR, "h1br_amber_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "h1br_amber_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "h1br_amber_orm.jpg"),
        "emi": os.path.join(TEX_DIR, "h1br_amber_emi.jpg"),
    }
    save_jpg(p_amb["alb"], np.clip(a_alb * 255.0, 0, 255).astype(np.uint8), quality=90)
    save_jpg(p_amb["nrm"], height_to_normal(a_ht, strength=6.0), quality=92, subsampling=0)
    save_jpg(p_amb["orm"], pack_orm(np.full_like(uu, 0.90), np.full_like(uu, 0.24), np.full_like(uu, 0.10)), quality=88)
    save_jpg(p_amb["emi"], np.clip(a_emi * 255.0, 0, 255).astype(np.uint8), quality=90)
    paths["amber"] = p_amb

    # 6. HomeOneHoloDisplay (2048px 3-Screen Bespoke Rebel Tactical Atlas + Console Keys!)
    # Quadrant UV Atlas:
    #   [u: 0.0..0.5, v: 0.25..1.0] -> HERO CENTER SCREEN: Death Star II / Endor Orbital Radar Schematic!
    #   [u: 0.5..1.0, v: 0.50..1.0] -> LEFT WING SCREEN: Rebel Fleet Formation & Fighter Vector Chart!
    #   [u: 0.5..1.0, v: 0.00..0.5] -> RIGHT WING SCREEN: Hyperlane Waveforms & Reactor Core Cross-Section!
    #   [u: 0.0..0.5, v: 0.00..0.25]-> CONSOLE & PEDESTAL RIM: Optical Reticle, Emitter Slits & Status Keys!
    bg_r = np.full_like(uu, 0.018)
    bg_g = np.full_like(uu, 0.044)
    bg_b = np.full_like(uu, 0.072)

    cyan_sig = np.zeros_like(uu)
    amber_sig = np.zeros_like(uu)

    # --- REGION A: Hero Center Screen (u in [0.0, 0.5], v in [0.25, 1.0]) ---
    mA = (uu < 0.5) & (vv >= 0.25)
    au = np.clip(uu * 2.0, 0.0, 1.0)
    av = np.clip((vv - 0.25) / 0.75, 0.0, 1.0)
    gA = np.maximum(
        np.clip(1.0 - np.abs(((au * 16.0) % 1.0) - 0.5) * 26.0, 0.0, 1.0),
        np.clip(1.0 - np.abs(((av * 12.0) % 1.0) - 0.5) * 26.0, 0.0, 1.0),
    ) * 0.20
    frA = np.maximum(
        np.clip(1.0 - np.minimum(au, 1.0 - au) * 38.0, 0.0, 1.0),
        np.clip(1.0 - np.minimum(av, 1.0 - av) * 34.0, 0.0, 1.0),
    ) * 0.85
    duA = (au - 0.50) * 1.38
    dvA = av - 0.54
    radA = np.hypot(duA, dvA)
    angA = np.arctan2(dvA, duA)
    ringsA = (
        np.clip(1.0 - np.abs(radA - 0.29) * 105.0, 0.0, 1.0)
        + np.clip(1.0 - np.abs(radA - 0.21) * 115.0, 0.0, 1.0) * 0.75
        + np.clip(1.0 - np.abs(radA - 0.11) * 115.0, 0.0, 1.0) * 0.85
    )
    eqA = ((radA < 0.29) & (np.abs(dvA) < 0.008)).astype(np.float32) * 0.92
    dishA = np.clip(1.0 - np.abs(np.hypot(duA - 0.095, dvA - 0.095) - 0.058) * 105.0, 0.0, 1.0) * 0.95
    # Endor forest moon & deflector shield arc to the left of Death Star II!
    moonA = np.clip(1.0 - np.abs(np.hypot(duA + 0.44, dvA + 0.06) - 0.095) * 95.0, 0.0, 1.0) * 0.90
    beamA = ((duA > -0.40) & (duA < -0.18) & (np.abs(dvA + 0.02 - (duA + 0.30) * 0.15) < 0.012)).astype(np.float32) * 0.85
    crossA = (((radA < 0.35) & (np.abs(duA) < 0.004)) | ((radA < 0.35) & (np.abs(dvA) < 0.004))).astype(np.float32) * 0.42
    ticksA = ((radA > 0.28) & (radA < 0.32) & (np.abs(np.sin(angA * 12.0)) < 0.09)).astype(np.float32) * 0.80
    barA = ((au > 0.80) & (au < 0.95) & (av > 0.24) & (av < 0.82)).astype(np.float32) * np.clip(1.0 - np.abs(((av * 28.0) % 1.0) - 0.5) * 5.0, 0.0, 1.0) * 0.72
    botA = ((av > 0.06) & (av < 0.13) & (au > 0.08) & (au < 0.92) & ((np.floor(au * 24.0) % 2) == 0)).astype(np.float32) * 0.78
    cyan_sig = np.where(mA, np.clip(gA + frA + ringsA + crossA + ticksA + moonA + barA, 0.0, 1.0), cyan_sig)
    amber_sig = np.where(mA, np.clip(eqA + dishA + beamA + botA, 0.0, 1.0), amber_sig)

    # --- REGION B: Left Wing Screen - Fleet Formation & Squadron Vectors (u >= 0.5, v >= 0.5) ---
    mB = (uu >= 0.5) & (vv >= 0.5)
    bu = np.clip((uu - 0.5) * 2.0, 0.0, 1.0)
    bv = np.clip((vv - 0.5) * 2.0, 0.0, 1.0)
    gB = np.maximum(
        np.clip(1.0 - np.abs(((bu * 14.0) % 1.0) - 0.5) * 24.0, 0.0, 1.0),
        np.clip(1.0 - np.abs(((bv * 10.0) % 1.0) - 0.5) * 24.0, 0.0, 1.0),
    ) * 0.20
    frB = np.maximum(
        np.clip(1.0 - np.minimum(bu, 1.0 - bu) * 36.0, 0.0, 1.0),
        np.clip(1.0 - np.minimum(bv, 1.0 - bv) * 36.0, 0.0, 1.0),
    ) * 0.85
    # Sweeping Rebel fleet approach vector arcs (3 parallel parabolic strike trajectories!)
    arcB = (
        np.clip(1.0 - np.abs(bv - (0.28 + 0.50 * (bu ** 1.35))) * 55.0, 0.0, 1.0)
        + np.clip(1.0 - np.abs(bv - (0.18 + 0.44 * (bu ** 1.55))) * 60.0, 0.0, 1.0) * 0.85
        + np.clip(1.0 - np.abs(bv - (0.42 + 0.36 * (bu ** 1.15))) * 60.0, 0.0, 1.0) * 0.80
    )
    # 5 Capital ship / squadron diamond markers along the approach trajectories!
    markB = np.zeros_like(bu)
    for (mx, my, mr) in ((0.22, 0.34, 0.036), (0.38, 0.46, 0.030), (0.56, 0.54, 0.042), (0.72, 0.66, 0.032), (0.48, 0.32, 0.028)):
        d_dia = np.abs(bu - mx) + np.abs(bv - my)
        markB = np.maximum(markB, np.clip(1.0 - np.abs(d_dia - mr) * 95.0, 0.0, 1.0))
    # Squadron status bars along left column
    sq_bar = ((bu > 0.06) & (bu < 0.24) & (bv > 0.52) & (bv < 0.90)).astype(np.float32) * np.clip(1.0 - np.abs(((bv * 22.0) % 1.0) - 0.5) * 4.5, 0.0, 1.0) * 0.78
    cyan_sig = np.where(mB, np.clip(gB + frB + arcB + sq_bar, 0.0, 1.0), cyan_sig)
    amber_sig = np.where(mB, np.clip(markB * 0.95, 0.0, 1.0), amber_sig)

    # --- REGION C: Right Wing Screen - Telemetry Waveforms & Core Cross-Section (u >= 0.5, v < 0.5) ---
    mC = (uu >= 0.5) & (vv < 0.5)
    cu = np.clip((uu - 0.5) * 2.0, 0.0, 1.0)
    cv = np.clip(vv * 2.0, 0.0, 1.0)
    gC = np.maximum(
        np.clip(1.0 - np.abs(((cu * 14.0) % 1.0) - 0.5) * 24.0, 0.0, 1.0),
        np.clip(1.0 - np.abs(((cv * 10.0) % 1.0) - 0.5) * 24.0, 0.0, 1.0),
    ) * 0.20
    frC = np.maximum(
        np.clip(1.0 - np.minimum(cu, 1.0 - cu) * 36.0, 0.0, 1.0),
        np.clip(1.0 - np.minimum(cv, 1.0 - cv) * 36.0, 0.0, 1.0),
    ) * 0.85
    # Upper dual harmonic telemetry waveforms
    w1C = ((cv > 0.54) & (cv < 0.90) & (cu > 0.08) & (cu < 0.92)).astype(np.float32)
    sig1 = 0.74 + 0.10 * np.sin(cu * 34.0) * np.cos(cu * 9.0)
    sig2 = 0.66 + 0.07 * np.cos(cu * 48.0 + 1.0)
    waveC1 = w1C * np.clip(1.0 - np.abs(cv - sig1) * 75.0, 0.0, 1.0) * 0.95
    waveC2 = w1C * np.clip(1.0 - np.abs(cv - sig2) * 80.0, 0.0, 1.0) * 0.88
    # Lower reactor shaft target profile + stepped power spectrum bars
    barsC = ((cv > 0.10) & (cv < 0.46) & (cu > 0.08) & (cu < 0.56)).astype(np.float32)
    bcol = np.floor(cu * 24.0).astype(np.int32)
    bh_c = 0.14 + 0.28 * hash2(bcol, bcol, 241)
    bar_fill = barsC * ((cv < bh_c) & (np.abs(((cu * 24.0) % 1.0) - 0.5) < 0.34)).astype(np.float32) * 0.82
    # Right-bottom octagonal core reticle
    rc_d = np.hypot((cu - 0.76) * 1.2, cv - 0.28)
    coreC = np.clip(1.0 - np.abs(rc_d - 0.14) * 90.0, 0.0, 1.0) + np.clip(1.0 - np.abs(rc_d - 0.07) * 90.0, 0.0, 1.0)
    cyan_sig = np.where(mC, np.clip(gC + frC + waveC1 + bar_fill + coreC * 0.85, 0.0, 1.0), cyan_sig)
    amber_sig = np.where(mC, np.clip(waveC2 + ((rc_d < 0.04).astype(np.float32) * 0.9), 0.0, 1.0), amber_sig)

    # --- REGION D: Console Keys & Optical Holotable Rim Slit (u < 0.5, v < 0.25) ---
    mD = (uu < 0.5) & (vv < 0.25)
    du_d = np.clip(uu * 2.0, 0.0, 1.0)
    dv_d = np.clip(vv * 4.0, 0.0, 1.0)
    rim_glow = np.clip(1.0 - np.abs(dv_d - 0.50) * 3.0, 0.0, 1.0) * 0.90
    key_ticks = ((np.floor(du_d * 28.0) % 3) != 0).astype(np.float32)
    key_amb = ((np.floor(du_d * 28.0) % 7) == 0).astype(np.float32) * ((dv_d > 0.25) & (dv_d < 0.75)).astype(np.float32)
    cyan_sig = np.where(mD, np.clip(rim_glow * key_ticks + 0.25, 0.0, 1.0), cyan_sig)
    amber_sig = np.where(mD, np.clip(key_amb * 0.95, 0.0, 1.0), amber_sig)

    scan = 0.89 + 0.11 * np.sin(vv * math.tau * 240.0)
    er = np.clip((bg_r + 0.12 * cyan_sig + 1.00 * amber_sig) * scan, 0.0, 1.0)
    eg = np.clip((bg_g + 0.86 * cyan_sig + 0.56 * amber_sig) * scan, 0.0, 1.0)
    eb = np.clip((bg_b + 1.00 * cyan_sig + 0.10 * amber_sig) * scan, 0.0, 1.0)

    h_alb = np.stack([er, eg, eb], axis=-1)
    h_emi = np.stack([
        np.clip((0.10 * cyan_sig + 1.00 * amber_sig) * scan, 0.0, 1.0),
        np.clip((0.86 * cyan_sig + 0.54 * amber_sig) * scan, 0.0, 1.0),
        np.clip((1.00 * cyan_sig + 0.08 * amber_sig) * scan, 0.0, 1.0),
    ], axis=-1)

    p_holo = {
        "alb": os.path.join(TEX_DIR, "h1br_holo_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "h1br_holo_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "h1br_holo_orm.jpg"),
        "emi": os.path.join(TEX_DIR, "h1br_holo_emi.jpg"),
    }
    save_jpg(p_holo["alb"], np.clip(h_alb * 255.0, 0, 255).astype(np.uint8), quality=92)
    save_jpg(p_holo["nrm"], height_to_normal(0.5 + 0.12 * (frA + frB + frC), strength=3.0), quality=92, subsampling=0)
    save_jpg(p_holo["orm"], pack_orm(np.full_like(uu, 0.95), np.full_like(uu, 0.14), np.full_like(uu, 0.06)), quality=88)
    save_jpg(p_holo["emi"], np.clip(h_emi * 255.0, 0, 255).astype(np.uint8), quality=92)
    paths["holo"] = p_holo

    # 7. HomeOneHoloCone (Gentle Cinematic Translucent Cyan Hologram Beam Cone RGBA PNG!)
    Wc, Hc = 512, 512
    uc, vc = make_uv_grid(Wc, Hc)
    v_fade = np.clip(vc / 0.12, 0.0, 1.0) * np.clip((1.0 - vc) ** 2.1, 0.0, 1.0)
    ray_streak = 0.72 + 0.28 * (0.5 + 0.5 * np.sin(uc * math.tau * 28.0))
    scan_c = 0.86 + 0.14 * np.sin(vc * math.tau * 56.0)
    alpha_c = np.clip(v_fade * ray_streak * scan_c * 0.16, 0.0, 0.19)
    cone_rgba = np.stack(
        [
            np.full_like(uc, 0.16),
            np.full_like(uc, 0.82),
            np.full_like(uc, 1.00),
            alpha_c,
        ],
        axis=-1,
    )
    cone_emi = np.stack(
        [
            np.clip(0.16 * v_fade * ray_streak, 0.0, 1.0),
            np.clip(0.84 * v_fade * ray_streak, 0.0, 1.0),
            np.clip(1.00 * v_fade * ray_streak, 0.0, 1.0),
        ],
        axis=-1,
    )
    p_cone = {
        "alb": os.path.join(TEX_DIR, "h1br_cone_alb.png"),
        "emi": os.path.join(TEX_DIR, "h1br_cone_emi.jpg"),
    }
    save_png_rgba(p_cone["alb"], np.clip(cone_rgba * 255.0, 0, 255).astype(np.uint8))
    save_jpg(p_cone["emi"], np.clip(cone_emi * 255.0, 0, 255).astype(np.uint8), quality=90)
    paths["cone"] = p_cone

    print("Generated Home One Briefing Room 2048px PBR textures in %.1fs" % (time.time() - t0))
    return paths


def _bm_add_curved_arc_extrude(bm, uv_layer, center_gx, center_gz, ang_start_deg, ang_end_deg, n_segs, prof_ry_m, uv_u_scale=0.35, smooth_wall=True, cap_ends=True):
    """Sweep a 2D cross-section [(radius, gy, mat_idx, v_coord), ...] along a circular arc
    measured clockwise from Godot +Z (rear aisle = 0 deg, +X = +90 deg, -X = -90 deg, -Z = 180 deg)."""
    rings = []
    arc_r_ref = sum(p[0] for p in prof_ry_m) / float(len(prof_ry_m))
    for s in range(n_segs + 1):
        t = s / float(n_segs)
        a_deg = ang_start_deg + (ang_end_deg - ang_start_deg) * t
        a = math.radians(a_deg)
        sa, ca = math.sin(a), math.cos(a)
        ring = []
        for (rad, gy, mi, vc) in prof_ry_m:
            gx = center_gx + rad * sa
            gz = center_gz + rad * ca
            ring.append(bm.verts.new(g2b(gx, gy, gz)))
        rings.append(ring)

    n_p = len(prof_ry_m)
    tot_arc = arc_r_ref * abs(math.radians(ang_end_deg - ang_start_deg))
    for s in range(n_segs):
        u0 = (s / float(n_segs)) * tot_arc * uv_u_scale
        u1 = ((s + 1) / float(n_segs)) * tot_arc * uv_u_scale
        for j in range(n_p):
            nj = (j + 1) % n_p
            mi = prof_ry_m[j][2]
            v0 = prof_ry_m[j][3]
            v1 = prof_ry_m[nj][3]
            f = bm.faces.new([rings[s][j], rings[s + 1][j], rings[s + 1][nj], rings[s][nj]])
            f.material_index = mi
            f.smooth = smooth_wall and (abs(prof_ry_m[j][1] - prof_ry_m[nj][1]) > 0.08)
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)

    if cap_ends and n_p >= 3:
        for end_ring, rev in ((rings[0], True), (rings[-1], False)):
            verts_c = list(reversed(end_ring)) if rev else end_ring
            fc = bm.faces.new(verts_c)
            fc.material_index = prof_ry_m[0][2]
            fc.smooth = False
            for j, lp in enumerate(fc.loops):
                pr, py, _, _ = prof_ry_m[j % n_p]
                lp[uv_layer].uv = (pr * 0.4, py * 0.4)


def build_rebel_briefing_room_objects(mats):
    MAT_BULK = 0
    MAT_DECK = 1
    MAT_TRIM = 2
    MAT_UPH = 3
    MAT_AMBER = 4
    MAT_HOLO = 5
    MAT_CONE = 6

    # =======================================================================
    # OBJECT 1: RebelBriefingRoom (24m wide x 18m deep x 9.5m tall, Y=0 floor)
    # =======================================================================
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    RX = 12.0   # Total X width = 24.0 m (-12..+12)
    RZ = 9.0    # Total Z depth = 18.0 m (-9..+9)
    H_CEIL = 9.5

    # 1. CURVED ELLIPTICAL MON CALAMARI ARCHITECTURAL SHELL & DOMED CEILING
    # Profile smoothly curves from flat floor plinth up vertical lower wall, inward domed bulkhead,
    # to the central 9.6m brushed-steel recessed ceiling baffle ring!
    shell_prof = [
        # (rad_scale, gy, mat_idx, v_coord)
        (1.000, 0.00, MAT_BULK, 0.00),
        (1.000, 2.35, MAT_BULK, 0.65),
        (0.985, 4.40, MAT_BULK, 1.22),
        (0.920, 6.20, MAT_BULK, 1.75),
        (0.790, 7.65, MAT_BULK, 2.25),
        (0.610, 8.65, MAT_BULK, 2.75),
        (0.455, 9.10, MAT_TRIM, 3.15),
        (0.430, 8.70, MAT_TRIM, 3.35),
        (0.410, 9.48, MAT_TRIM, 3.65),
    ]
    n_sh = 48
    sh_rings = []
    for (rs, gy, mi, vc) in shell_prof:
        ring = []
        for s in range(n_sh):
            a = math.tau * s / n_sh
            gx = RX * rs * math.sin(a)
            gz = RZ * rs * math.cos(a)
            ring.append(bm.verts.new(g2b(gx, gy, gz)))
        sh_rings.append((ring, mi, vc))

    # Build interior shell faces facing INWARD cleanly!
    for pi in range(len(sh_rings) - 1):
        r0, mi0, v0 = sh_rings[pi]
        r1, mi1, v1 = sh_rings[pi + 1]
        for s in range(n_sh):
            ns = (s + 1) % n_sh
            # Inward facing normal order!
            f = bm.faces.new([r0[s], r1[s], r1[ns], r0[ns]])
            f.material_index = mi0
            f.smooth = True
            u0 = 12.0 * s / n_sh
            u1 = 12.0 * (s + 1) / n_sh
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u0, v1)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u1, v0)

    # Recessed upper ceiling skylight/baffle dome cap at gy = 9.48
    top_center = bm.verts.new(g2b(0.0, H_CEIL, 0.0))
    top_ring = sh_rings[-1][0]
    for s in range(n_sh):
        ns = (s + 1) % n_sh
        f = bm.faces.new([top_center, top_ring[ns], top_ring[s]])
        f.material_index = MAT_TRIM
        f.smooth = False
        for lp in f.loops:
            p = lp.vert.co
            lp[uv_layer].uv = (p.x * 0.25 + 0.5, p.y * 0.25 + 0.5)

    # Flat Main Room Floor Disc at exact Y = 0.0 (48 segs, concentric rings for clean shading!)
    fl_c = bm.verts.new(g2b(0.0, 0.0, 0.0))
    fl_mid = [bm.verts.new(g2b(4.6 * math.sin(math.tau * s / n_sh), 0.0, 4.6 * math.cos(math.tau * s / n_sh))) for s in range(n_sh)]
    fl_out = sh_rings[0][0]
    for s in range(n_sh):
        ns = (s + 1) % n_sh
        f1 = bm.faces.new([fl_c, fl_mid[s], fl_mid[ns]])
        f1.material_index = MAT_DECK
        f1.smooth = False
        for lp in f1.loops:
            p = lp.vert.co
            lp[uv_layer].uv = (p.x * 0.22 + 0.5, p.y * 0.22 + 0.5)
        f2 = bm.faces.new([fl_mid[s], fl_out[s], fl_out[ns], fl_mid[ns]])
        f2.material_index = MAT_DECK
        f2.smooth = False
        for lp in f2.loops:
            p = lp.vert.co
            lp[uv_layer].uv = (p.x * 0.22 + 0.5, p.y * 0.22 + 0.5)

    # Recessed circular floor trim ring framing the Central Command Well (r = 4.35..4.62m)
    well_ring_prof = [
        (4.32, 0.00, MAT_TRIM, 0.0),
        (4.36, 0.035, MAT_TRIM, 0.2),
        (4.56, 0.035, MAT_AMBER, 0.5),
        (4.60, 0.00, MAT_TRIM, 0.8),
    ]
    _bm_add_curved_arc_extrude(bm, uv_layer, 0.0, -0.20, 0.0, 360.0, 48, well_ring_prof, uv_u_scale=0.6, smooth_wall=False, cap_ends=False)

    # 2. 18 SCULPTED CURVED MON CALAMARI ARCHITECTURAL BULKHEAD RIBS & AMBER WALL SCONCES!
    n_ribs = 18
    rib_prof_2d = [
        (-0.28, -0.24), (0.30, -0.18), (0.38, -0.10),
        (0.38,  0.10), (0.30,  0.18), (-0.28,  0.24),
    ]
    for ri in range(n_ribs):
        a_deg = ri * (360.0 / n_ribs) + 10.0
        # Keep clear center rear doorway (a_deg ~ 0) and central forward screen face (a_deg ~ 180)!
        if abs(((a_deg + 180.0) % 360.0) - 180.0) < 12.0:
            continue
        if abs(a_deg - 180.0) < 14.0:
            continue
        a = math.radians(a_deg)
        sa, ca = math.sin(a), math.cos(a)
        pts = []
        norms = []
        for (rs, gy, _, _) in shell_prof[:7]:
            gx = RX * rs * sa
            gz = RZ * rs * ca
            pts.append(g2b(gx, gy, gz))
            # Point inward toward room center
            nin = g2b(-sa * 0.85, -0.25 if gy > 5.0 else 0.0, -ca * 0.85).normalized()
            norms.append(nin)
        bm_add_swept_profile(
            bm, uv_layer, pts, norms, rib_prof_2d,
            mat_idx=MAT_BULK, uv_u_scale=0.35, uv_v_scale=0.8, cap_ends=True, smooth=False,
        )

        # Recessed Vertical Warm-Amber Wall Sconce Light Strip nestled beside each wall bay!
        a_mid = math.radians(a_deg + (180.0 / n_ribs))
        a_mid_deg = (a_deg + (180.0 / n_ribs)) % 360.0
        if abs(((a_mid_deg + 180.0) % 360.0) - 180.0) < 16.0:
            continue
        if abs(a_mid_deg - 180.0) < 34.0:
            continue  # Leave forward curved wall open for tactical screens!
        sm, cm = math.sin(a_mid), math.cos(a_mid)
        s_gx = RX * 0.978 * sm
        s_gz = RZ * 0.978 * cm
        yaw_in = math.atan2(-sm, cm)  # Blender Z rot facing inward
        m_sc_frame = Matrix.Translation(g2b(s_gx, 3.65, s_gz)) @ Matrix.Rotation(yaw_in, 4, "Z")
        bm_add_bevel_box(bm, uv_layer, m_sc_frame, 0.56, 0.16, 3.15, bevel_amt=0.03, mat_idx=MAT_TRIM, uv_scale=(0.5, 0.5))
        m_sc_glow = Matrix.Translation(g2b(RX * 0.968 * sm, 3.65, RZ * 0.968 * cm)) @ Matrix.Rotation(yaw_in, 4, "Z")
        bm_add_bevel_box(bm, uv_layer, m_sc_glow, 0.34, 0.08, 2.85, bevel_amt=0.0, mat_idx=MAT_AMBER, uv_scale=(1.0, 0.45))

    # 3. BRUSHED-STEEL RECESSED CEILING BAFFLE RING & OVERHEAD HOLO-SENSOR CROWN (48 segs!)
    # Warm-amber perimeter ceiling cove light ring + stepped metallic acoustic baffle fins!
    cove_prof = [
        (4.75, 8.72, MAT_TRIM, 0.0),
        (4.60, 8.72, MAT_AMBER, 0.35),
        (4.52, 8.95, MAT_AMBER, 0.70),
        (4.66, 9.05, MAT_TRIM, 1.0),
    ]
    _bm_add_curved_arc_extrude(bm, uv_layer, 0.0, 0.0, 0.0, 360.0, 48, cove_prof, uv_u_scale=0.35, smooth_wall=False, cap_ends=False)

    # Inner stepped brushed-steel ceiling baffle ring & overhead circular sensor halo directly over holotable!
    baffle_prof = [
        (3.45, 9.05, MAT_TRIM, 0.0),
        (3.15, 8.78, MAT_TRIM, 0.3),
        (2.85, 8.78, MAT_TRIM, 0.6),
        (2.70, 9.10, MAT_TRIM, 0.9),
        (2.95, 9.36, MAT_TRIM, 1.2),
        (3.45, 9.36, MAT_TRIM, 1.5),
    ]
    _bm_add_curved_arc_extrude(bm, uv_layer, 0.0, -0.20, 0.0, 360.0, 48, baffle_prof, uv_u_scale=0.45, smooth_wall=False, cap_ends=False)

    # 18 Radial Ceiling Acoustic Baffle Ribs bridging outer ceiling coffer to inner baffle ring!
    for bi in range(18):
        a = math.tau * bi / 18.0
        p0 = g2b(3.30 * math.sin(a), 8.98, -0.20 + 3.30 * math.cos(a))
        p1 = g2b(5.20 * math.sin(a), 8.85, 4.10 * math.cos(a))
        bm_add_beam(bm, uv_layer, p0, p1, 0.14, 0.28, mat_idx=MAT_TRIM, uv_u_scale=0.6, uv_v_scale=0.8)

    # Overhead Holographic Collector Lens Ring centered at (0, 8.45, -0.20) (well clear of hologram below!)
    M_ceil_lens = Matrix.Translation(g2b(0.0, 8.42, -0.20))
    ceil_lens_prof = [
        (1.65, 1.05, MAT_TRIM, 0.0),
        (1.42, 0.52, MAT_TRIM, 0.35),
        (1.22, 0.22, MAT_TRIM, 0.65),
        (1.06, 0.12, MAT_HOLO, 0.85),
        (0.95, 0.18, MAT_TRIM, 1.00),
        (0.75, 0.42, MAT_TRIM, 1.20),
    ]
    bm_add_lathe(bm, uv_layer, M_ceil_lens, ceil_lens_prof, segs=36, smooth=True, cap_bot=False, cap_top=True, u_tiles=3.0)

    # 4. CURVED TIERED AMPHITHEATER SEATING ROWS (3 CONCENTRIC STEPPED CURVED RISERS + PADDED BENCHES!)
    # Sweeps cleanly in Left (-18..-102 deg) and Right (+18..+102 deg) wings around the +Z center rear aisle!
    # Leaves wide clear rear aisle at a in [-18, +18 deg] for unobstructed camera sightline!
    tier_specs = [
        # (r_in, r_out, floor_y, bench_r_mid, ang_a, ang_b)
        (4.65, 6.45, 0.46, 5.58, 22.0,  96.0),  # Tier 1: Front Row
        (6.45, 8.25, 1.12, 7.38, 17.5,  99.0),  # Tier 2: Middle Row
        (8.25, 10.10, 1.78, 9.15, 14.5, 102.0), # Tier 3: Upper Row
    ]

    for ti, (r_in, r_out, fy, rb, a_lo, a_hi) in enumerate(tier_specs):
        prev_y = 0.0 if ti == 0 else tier_specs[ti - 1][2]
        # Stepped curved riser deck profile with recessed warm-amber step-edge kick-light!
        riser_prof = [
            (r_in,        prev_y,       MAT_TRIM,  0.00),
            (r_in,        fy - 0.12,    MAT_TRIM,  0.22),
            (r_in - 0.04, fy - 0.06,    MAT_AMBER, 0.32),
            (r_in - 0.04, fy - 0.01,    MAT_TRIM,  0.38),
            (r_in + 0.04, fy,           MAT_DECK,  0.42),
            (r_out,       fy,           MAT_DECK,  1.25),
            (r_out,       prev_y,       MAT_TRIM,  1.60),
        ]

        # Padded Ergonomic Warm-Slate Curved Bench Seat & Angled Bolstered Backrest!
        seat_y = fy + 0.46
        bench_prof = [
            (rb - 0.32, seat_y - 0.08, MAT_TRIM, 0.00),
            (rb - 0.34, seat_y + 0.03, MAT_UPH,  0.15),
            (rb - 0.28, seat_y + 0.08, MAT_UPH,  0.30),
            (rb + 0.18, seat_y + 0.06, MAT_UPH,  0.65),
            (rb + 0.24, seat_y + 0.12, MAT_UPH,  0.80),
            (rb + 0.38, seat_y + 0.56, MAT_UPH,  1.45),
            (rb + 0.44, seat_y + 0.58, MAT_TRIM, 1.55),
            (rb + 0.48, seat_y + 0.50, MAT_TRIM, 1.65),
            (rb + 0.32, seat_y - 0.04, MAT_TRIM, 2.00),
            (rb + 0.14, seat_y - 0.08, MAT_TRIM, 2.20),
        ]

        for wing_sgn in (-1.0, 1.0):
            ang0 = wing_sgn * a_lo if wing_sgn > 0 else -a_hi
            ang1 = wing_sgn * a_hi if wing_sgn > 0 else -a_lo
            # Curved stepped riser
            _bm_add_curved_arc_extrude(bm, uv_layer, 0.0, -0.20, ang0, ang1, 14, riser_prof, uv_u_scale=0.35, smooth_wall=False, cap_ends=True)
            # Curved padded bench (inset slightly from aisle edge for clean walkway!)
            b_ang0 = ang0 + 2.2 if wing_sgn > 0 else ang0 + 2.0
            b_ang1 = ang1 - 2.0 if wing_sgn > 0 else ang1 - 2.2
            _bm_add_curved_arc_extrude(bm, uv_layer, 0.0, -0.20, b_ang0, b_ang1, 14, bench_prof, uv_u_scale=0.55, smooth_wall=False, cap_ends=True)

            # Cantilevered Brushed-Steel Under-Bench Support Pedestals & Armrest Dividers!
            n_br = 6 + ti
            for bi in range(n_br):
                frac = (bi + 0.15) / float(n_br - 0.70)
                ba = math.radians(b_ang0 + (b_ang1 - b_ang0) * frac)
                bsa, bca = math.sin(ba), math.cos(ba)
                gx_b = rb * bsa
                gz_b = -0.20 + rb * bca
                yaw_b = math.atan2(-bsa, bca)
                m_ped = Matrix.Translation(g2b(gx_b, fy + 0.21, gz_b)) @ Matrix.Rotation(yaw_b, 4, "Z")
                bm_add_bevel_box(bm, uv_layer, m_ped, 0.09, 0.54, 0.42, bevel_amt=0.015, mat_idx=MAT_TRIM, uv_scale=(0.8, 0.8))
                if bi in (0, n_br - 1) or (bi == n_br // 2):
                    # Beveled metallic armrest divider
                    m_arm = Matrix.Translation(g2b(gx_b, seat_y + 0.20, gz_b)) @ Matrix.Rotation(yaw_b, 4, "Z")
                    bm_add_bevel_box(bm, uv_layer, m_arm, 0.075, 0.56, 0.14, bevel_amt=0.015, mat_idx=MAT_TRIM, uv_scale=(0.9, 0.9))

    # 5. CENTER REAR AISLE STAIRWAY & SLEEK BRUSHED-STEEL HANDRAILS (Clear Camera Sightline!)
    # 8 Clean wide stepped stairs climbing from gz=4.4 (gy=0.0) up to rear entry landing gz=8.5 (gy=1.78)!
    n_steps = 8
    for si in range(n_steps):
        st_y = (si + 1) * (1.78 / float(n_steps))
        st_z0 = 4.45 + si * 0.48
        st_z1 = st_z0 + 0.50 if si < n_steps - 1 else 8.95
        st_d = st_z1 - st_z0
        m_st = Matrix.Translation(g2b(0.0, st_y * 0.5, 0.5 * (st_z0 + st_z1)))
        bm_add_bevel_box(bm, uv_layer, m_st, 3.65, st_d, st_y, bevel_amt=0.015, mat_idx=MAT_DECK, top_mat_idx=MAT_DECK, uv_scale=(0.4, 0.4))
        # Glowing warm-amber step-edge safety strip
        m_sl = Matrix.Translation(g2b(0.0, st_y - 0.035, st_z0 - 0.01))
        bm_add_bevel_box(bm, uv_layer, m_sl, 3.35, 0.035, 0.045, bevel_amt=0.0, mat_idx=MAT_AMBER, uv_scale=(0.8, 0.8))

    # Brushed-Steel Tubular Aisle Handrails flanking left & right of center rear aisle!
    rail_prof = [(0.032 * math.cos(math.tau * k / 10), 0.032 * math.sin(math.tau * k / 10)) for k in range(10)]
    for sgn in (-1.0, 1.0):
        rx_a = sgn * 1.72
        rail_pts = [
            g2b(rx_a, 0.92, 4.45),
            g2b(rx_a, 1.38, 5.75),
            g2b(rx_a, 1.98, 7.15),
            g2b(rx_a, 2.66, 8.20),
            g2b(rx_a, 2.66, 8.75),
        ]
        rail_norms = [Vector((0, 0, 1))] * len(rail_pts)
        bm_add_swept_profile(bm, uv_layer, rail_pts, rail_norms, rail_prof, mat_idx=MAT_TRIM, uv_u_scale=1.2, uv_v_scale=2.0, smooth=True)
        # Vertical stanchion posts grounding the handrail cleanly into the steps!
        for pz, py_bot, py_top in ((4.50, 0.0, 0.92), (5.75, 0.66, 1.38), (7.15, 1.32, 1.98), (8.35, 1.78, 2.66)):
            bm_add_beam(bm, uv_layer, g2b(rx_a, py_bot, pz), g2b(rx_a, py_top, pz), 0.055, 0.055, mat_idx=MAT_TRIM)

        # Low curved safety balustrade rail along Tier 1 front rim overlooking the central command well!
        bal_pts = []
        bal_nrm = []
        for s in range(11):
            a_d = sgn * (23.0 + (94.0 - 23.0) * (s / 10.0))
            a_r = math.radians(a_d)
            bal_pts.append(g2b(4.78 * math.sin(a_r), 1.32, -0.20 + 4.78 * math.cos(a_r)))
            bal_nrm.append(Vector((0, 0, 1)))
        bm_add_swept_profile(bm, uv_layer, bal_pts, bal_nrm, rail_prof, mat_idx=MAT_TRIM, uv_u_scale=1.2, uv_v_scale=2.0, smooth=True)
        for s in range(0, 11, 2):
            a_d = sgn * (23.0 + (94.0 - 23.0) * (s / 10.0))
            a_r = math.radians(a_d)
            bm_add_beam(bm, uv_layer, g2b(4.78 * math.sin(a_r), 0.46, -0.20 + 4.78 * math.cos(a_r)),
                        g2b(4.78 * math.sin(a_r), 1.32, -0.20 + 4.78 * math.cos(a_r)), 0.05, 0.05, mat_idx=MAT_TRIM)

    # 6. FORWARD CURVED TACTICAL DISPLAY SCREEN WALL & FLANKING CONTROL CONSOLES (-Z Wall!)
    # Grand 3-panel curved illuminated Rebel Alliance Tactical Display Array with 3 UNIQUE atlas panels!
    screen_panels = [
        # (ang_start, ang_end, y_bot, y_top, is_center, u0_a, u1_a, v0_a, v1_a)
        (163.0, 197.0, 1.75, 5.65, True,  0.01, 0.49, 0.26, 0.99),  # Center: Death Star II / Endor Radar!
        (134.0, 159.0, 1.95, 5.10, False, 0.51, 0.99, 0.01, 0.49),  # Right Wing: Telemetry & Core Cross-Section!
        (201.0, 226.0, 1.95, 5.10, False, 0.51, 0.99, 0.51, 0.99),  # Left Wing: Fleet Approach Vectors!
    ]
    for (sa0, sa1, yb, yt, is_c, u0_a, u1_a, v0_a, v1_a) in screen_panels:
        r_scr = 8.42 if is_c else 8.50
        frame_prof = [
            (r_scr + 0.35, yb - 0.24, MAT_TRIM, 0.0),
            (r_scr - 0.14, yb - 0.20, MAT_TRIM, 0.25),
            (r_scr - 0.14, yb,        MAT_TRIM, 0.35),
            (r_scr - 0.04, yb,        MAT_HOLO, 0.00),
            (r_scr - 0.04, yt,        MAT_HOLO, 1.00),
            (r_scr - 0.14, yt,        MAT_TRIM, 0.65),
            (r_scr - 0.14, yt + 0.24, MAT_TRIM, 0.80),
            (r_scr + 0.35, yt + 0.28, MAT_TRIM, 1.00),
        ]
        n_sp = 12
        rings_s = []
        for s in range(n_sp + 1):
            t = s / float(n_sp)
            a = math.radians(sa0 + (sa1 - sa0) * t)
            sa, ca = math.sin(a), math.cos(a)
            ring = []
            for (rad, gy, _, _) in frame_prof:
                gx = rad * (RX / RZ) * 0.92 * sa
                gz = rad * ca
                ring.append(bm.verts.new(g2b(gx, gy, gz)))
            rings_s.append(ring)

        for s in range(n_sp):
            t0 = s / float(n_sp)
            t1 = (s + 1) / float(n_sp)
            # Invert U so screens read cleanly left-to-right from viewer inside room!
            ua0 = u1_a + (u0_a - u1_a) * t0
            ua1 = u1_a + (u0_a - u1_a) * t1
            for j in range(len(frame_prof)):
                nj = (j + 1) % len(frame_prof)
                mi = frame_prof[j][2]
                f = bm.faces.new([rings_s[s][j], rings_s[s + 1][j], rings_s[s + 1][nj], rings_s[s][nj]])
                f.material_index = mi
                f.smooth = False
                if mi == MAT_HOLO:
                    f.loops[0][uv_layer].uv = (ua0, v0_a)
                    f.loops[1][uv_layer].uv = (ua1, v0_a)
                    f.loops[2][uv_layer].uv = (ua1, v1_a)
                    f.loops[3][uv_layer].uv = (ua0, v1_a)
                else:
                    f.loops[0][uv_layer].uv = (t0 * 2.0, frame_prof[j][3])
                    f.loops[1][uv_layer].uv = (t1 * 2.0, frame_prof[j][3])
                    f.loops[2][uv_layer].uv = (t1 * 2.0, frame_prof[nj][3])
                    f.loops[3][uv_layer].uv = (t0 * 2.0, frame_prof[nj][3])
        for end_r, rev in ((rings_s[0], True), (rings_s[-1], False)):
            fc = bm.faces.new(list(reversed(end_r)) if rev else end_r)
            fc.material_index = MAT_TRIM
            fc.smooth = False
            for lp in fc.loops:
                lp[uv_layer].uv = (0.3, 0.3)

    # Architectural Mon Calamari Horizontal Dado Rail & Upper Mezzanine Collar Ring circling the room!
    for y_rail, r_sc, mat_r in ((1.32, 0.992, MAT_TRIM), (6.12, 0.916, MAT_TRIM)):
        rail_r_prof = [
            (r_sc + 0.015, y_rail - 0.14, mat_r, 0.0),
            (r_sc - 0.014, y_rail - 0.10, mat_r, 0.35),
            (r_sc - 0.014, y_rail + 0.10, mat_r, 0.65),
            (r_sc + 0.015, y_rail + 0.14, mat_r, 1.0),
        ]
        n_rr = 48
        r_rings = []
        for (rs_l, gy_l, _, _) in rail_r_prof:
            r_rings.append([
                bm.verts.new(g2b(RX * rs_l * math.sin(math.tau * s / n_rr), gy_l, RZ * rs_l * math.cos(math.tau * s / n_rr)))
                for s in range(n_rr)
            ])
        for s in range(n_rr):
            ns = (s + 1) % n_rr
            for j in range(len(rail_r_prof)):
                nj = (j + 1) % len(rail_r_prof)
                f = bm.faces.new([r_rings[j][s], r_rings[nj][s], r_rings[nj][ns], r_rings[j][ns]])
                f.material_index = mat_r
                f.smooth = False
                for lp in f.loops:
                    lp[uv_layer].uv = (s * 0.25, j * 0.25)

    # 12 Recessed Directional Ceiling Spotlight Canisters mounted around inner ceiling baffle ring!
    for ci in range(12):
        a = math.tau * ci / 12.0
        gx_c = 3.65 * math.sin(a)
        gz_c = -0.20 + 3.65 * math.cos(a)
        M_can = Matrix.Translation(g2b(gx_c, 8.76, gz_c))
        can_prof = [
            (0.24, 0.32, MAT_TRIM, 0.0),
            (0.22, 0.00, MAT_TRIM, 0.5),
            (0.16, 0.00, MAT_AMBER, 0.8),
            (0.04, 0.06, MAT_AMBER, 1.0),
        ]
        bm_add_lathe(bm, uv_layer, M_can, can_prof, segs=16, smooth=True, cap_bot=False, cap_top=True, u_tiles=2.0)

    # 2 Curved Flanking Officer Tactical Control Consoles below the forward display screens!
    console_prof = [
        (6.40, 0.00, MAT_TRIM, 0.00),
        (6.22, 0.00, MAT_TRIM, 0.15),
        (6.14, 0.84, MAT_TRIM, 0.55),
        (6.28, 0.98, MAT_HOLO, 0.02),
        (6.72, 1.18, MAT_HOLO, 0.23),
        (6.88, 1.24, MAT_TRIM, 0.85),
        (7.04, 1.16, MAT_TRIM, 1.00),
        (7.04, 0.00, MAT_TRIM, 1.45),
    ]
    for (ca0, ca1) in ((136.0, 168.0), (192.0, 224.0)):
        _bm_add_curved_arc_extrude(bm, uv_layer, 0.0, 0.10, ca0, ca1, 14, console_prof, uv_u_scale=0.14, smooth_wall=False, cap_ends=True)

    # 4 Sculpted Tactical Officer Swivel Stools tucked cleanly in front of the 2 Flanking Consoles!
    for st_ang_deg in (144.0, 160.0, 200.0, 216.0):
        sa_r = math.radians(st_ang_deg)
        sx_g = 5.45 * math.sin(sa_r)
        sz_g = 0.10 + 5.45 * math.cos(sa_r)
        M_st = Matrix.Translation(g2b(sx_g, 0.0, sz_g))
        stool_prof = [
            (0.36, 0.00, MAT_TRIM, 0.0),
            (0.32, 0.06, MAT_TRIM, 0.15),
            (0.09, 0.10, MAT_TRIM, 0.30),
            (0.08, 0.58, MAT_TRIM, 0.60),
            (0.32, 0.62, MAT_TRIM, 0.72),
            (0.34, 0.70, MAT_UPH,  0.88),
            (0.28, 0.74, MAT_UPH,  1.00),
            (0.02, 0.74, MAT_UPH,  1.05),
        ]
        bm_add_lathe(bm, uv_layer, M_st, stool_prof, segs=20, smooth=True, cap_bot=True, cap_top=False, u_tiles=2.0)

    # 6 Radial Beveled Floor Cable Conduits & Deck Vent Grates radiating from Holotable to Consoles & Podium!
    for ang_deg in (38.0, 90.0, 152.0, 208.0, 270.0, 322.0):
        a = math.radians(ang_deg)
        p0 = g2b(2.68 * math.sin(a), 0.028, -0.20 + 2.68 * math.cos(a))
        p1 = g2b(4.36 * math.sin(a), 0.028, -0.20 + 4.36 * math.cos(a))
        bm_add_beam(bm, uv_layer, p0, p1, 0.32, 0.052, mat_idx=MAT_TRIM, uv_u_scale=1.2, uv_v_scale=1.2)
        bm_add_beam(bm, uv_layer, p0 + Vector((0, 0, 0.026)), p1 + Vector((0, 0, 0.026)), 0.08, 0.018, mat_idx=MAT_AMBER, uv_u_scale=1.2, uv_v_scale=1.2)

    # 7. COMMANDER BRIEFING PODIUM (Overlooking Holotable & Amphitheater at gx=-3.10, gz=-2.65!)
    p_gx, p_gz = -3.10, -2.65
    p_yaw = math.radians(-42.0)
    M_pod = Matrix.Translation(g2b(p_gx, 0.0, p_gz)) @ Matrix.Rotation(p_yaw, 4, "Z")
    bm_add_bevel_box(bm, uv_layer, M_pod @ Matrix.Translation((0, 0, 0.12)), 1.65, 1.20, 0.24, bevel_amt=0.04, mat_idx=MAT_TRIM, uv_scale=(0.8, 0.8))
    bm_add_sheared_tower_tier(
        bm, uv_layer, M_pod @ Matrix.Translation((0, 0.12, 0.22)),
        bx0=1.24, by0=0.68, bx1=1.42, by1=0.78, h=1.08,
        shear_dx=0.0, shear_dy=0.14, bevel_amt=0.035,
        mat_idx=MAT_BULK, roof_mat_idx=MAT_TRIM, uv_scale=(0.75, 0.75), chamfer_ratio=0.72,
    )
    # Illuminated slanted Commander Tactical Console Display Screen atop podium + flanking side datapads!
    M_pod_scr = M_pod @ Matrix.Translation((0.0, 0.06, 1.34)) @ Matrix.Rotation(math.radians(-22.0), 4, "X")
    bm_add_bevel_box(bm, uv_layer, M_pod_scr, 1.12, 0.56, 0.05, bevel_amt=0.01, mat_idx=MAT_TRIM, top_mat_idx=MAT_HOLO, uv_scale=(0.42, 0.38), uv_off=(0.25, 0.12))
    for sgn in (-1.0, 1.0):
        bm_add_bevel_box(bm, uv_layer, M_pod @ Matrix.Translation((sgn * 0.78, 0.04, 1.18)) @ Matrix.Rotation(math.radians(sgn * -12.0), 4, "Y"),
                         0.28, 0.42, 0.06, bevel_amt=0.01, mat_idx=MAT_TRIM, uv_scale=(1.2, 1.2))
    bm_add_bevel_box(bm, uv_layer, M_pod @ Matrix.Translation((0, 0.50, 0.85)), 0.96, 0.06, 0.08, bevel_amt=0.0, mat_idx=MAT_AMBER, uv_scale=(1.0, 1.0))

    # 8. REAR ENTRY MON CALAMARI BLAST ARCHWAY (at Godot +Z, gz=+8.75m, behind rear aisle!)
    M_door = Matrix.Translation(g2b(0.0, 1.78, 8.75))
    bm_add_bevel_box(bm, uv_layer, M_door @ Matrix.Translation((-2.15, 0.0, 1.95)), 0.72, 0.65, 3.95, bevel_amt=0.08, mat_idx=MAT_BULK, uv_scale=(0.45, 0.45))
    bm_add_bevel_box(bm, uv_layer, M_door @ Matrix.Translation(( 2.15, 0.0, 1.95)), 0.72, 0.65, 3.95, bevel_amt=0.08, mat_idx=MAT_BULK, uv_scale=(0.45, 0.45))
    bm_add_bevel_box(bm, uv_layer, M_door @ Matrix.Translation(( 0.00, 0.0, 3.95)), 5.05, 0.72, 0.68, bevel_amt=0.08, mat_idx=MAT_BULK, uv_scale=(0.45, 0.45))
    bm_add_bevel_box(bm, uv_layer, M_door @ Matrix.Translation(( 0.00, -0.18, 1.85)), 3.68, 0.24, 3.65, bevel_amt=0.04, mat_idx=MAT_TRIM, uv_scale=(0.45, 0.45))
    bm_add_bevel_box(bm, uv_layer, M_door @ Matrix.Translation(( 0.00, 0.14, 3.56)), 3.40, 0.08, 0.14, bevel_amt=0.0, mat_idx=MAT_AMBER, uv_scale=(1.0, 1.0))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh_room = bpy.data.meshes.new("RebelBriefingRoomMesh")
    bm.to_mesh(mesh_room)
    bm.free()
    for m in mats[:6]:
        mesh_room.materials.append(m)
    obj_room = bpy.data.objects.new("RebelBriefingRoom", mesh_room)
    bpy.context.scene.collection.objects.link(obj_room)

    # =======================================================================
    # OBJECT 2: HoloProjectorPedestal (64-seg Ultra-Smooth Circular Dais!)
    # Strictly open center above Y = 1.35m for Wave 2 rotating hologram!
    # =======================================================================
    bm_p = bmesh.new()
    uv_p = bm_p.loops.layers.uv.new("UVMap")
    M_ht = Matrix.Translation(g2b(0.0, 0.0, -0.20))

    # Multi-tiered beveled circular dais + emitter lens ring + glowing cyan rim slits!
    # Top lip strictly reaches Y = 1.24m (< 1.35m open hologram clearance!)
    ped_prof = [
        (2.74, 0.00, MAT_TRIM, 0.00),
        (2.70, 0.14, MAT_TRIM, 0.10),
        (2.46, 0.18, MAT_DECK, 0.22),
        (2.40, 0.30, MAT_TRIM, 0.34),
        (2.28, 0.34, MAT_BULK, 0.46),
        (2.14, 0.88, MAT_BULK, 0.84),
        (2.34, 0.96, MAT_TRIM, 0.95),
        (2.36, 1.04, MAT_TRIM, 1.04),
        (2.26, 1.12, MAT_TRIM, 1.12),
        (2.08, 1.17, MAT_TRIM, 1.20),
        (1.86, 1.19, MAT_TRIM, 1.28),
        (1.76, 1.24, MAT_HOLO, 0.04),  # Outer glowing cyan optical rim slit (Region D!)
        (1.66, 1.24, MAT_HOLO, 0.21),
        (1.58, 1.16, MAT_TRIM, 1.48),
        (1.42, 0.96, MAT_TRIM, 1.65),
        (0.95, 0.88, MAT_TRIM, 1.85),
        (0.64, 1.01, MAT_HOLO, 0.06),  # Central optical projector lens core!
        (0.28, 1.06, MAT_HOLO, 0.20),
        (0.02, 1.06, MAT_TRIM, 1.00),
    ]
    bm_add_lathe(bm_p, uv_p, M_ht, ped_prof, segs=64, smooth=True, cap_bot=True, cap_top=False, u_tiles=4.0)

    # 12 Sculpted Radial Operator Console Pods & Glowing Keypads around the Circular Holotable Rim!
    for ci in range(12):
        a = math.tau * ci / 12.0
        rm = M_ht @ Matrix.Rotation(a, 4, "Z")
        bm_add_bevel_box(bm_p, uv_p, rm @ Matrix.Translation((2.20, 0.0, 0.98)) @ Matrix.Rotation(math.radians(16.0), 4, "Y"),
                         0.36, 0.56, 0.14, bevel_amt=0.02, mat_idx=MAT_TRIM, top_mat_idx=MAT_HOLO, uv_scale=(0.65, 0.35), uv_off=(0.24, 0.12))
        bm_add_bevel_box(bm_p, uv_p, rm @ Matrix.Translation((2.16, 0.0, 0.56)) @ Matrix.Rotation(math.radians(-14.0), 4, "Y"),
                         0.26, 0.14, 0.64, bevel_amt=0.015, mat_idx=MAT_TRIM, uv_scale=(1.0, 1.0))
        if ci % 2 == 0:
            bm_add_bevel_box(bm_p, uv_p, rm @ Matrix.Translation((2.44, 0.0, 0.24)),
                             0.06, 0.42, 0.07, bevel_amt=0.0, mat_idx=MAT_AMBER, uv_scale=(1.0, 1.0))

    # 32 Precision Radial Focus Vanes + Inner Optical Collector Ring inside the Projector Dish (below y=1.18m!)
    for vi in range(32):
        a = math.tau * vi / 32.0
        rm = M_ht @ Matrix.Rotation(a, 4, "Z")
        p0 = rm @ Vector((0.68, 0.0, 0.94))
        p1 = rm @ Vector((1.54, 0.0, 1.15))
        bm_add_beam(bm_p, uv_p, p0, p1, 0.032, 0.068, mat_idx=MAT_TRIM, uv_u_scale=1.5, uv_v_scale=2.0)

    bmesh.ops.recalc_face_normals(bm_p, faces=bm_p.faces)
    mesh_ped = bpy.data.meshes.new("HoloProjectorPedestalMesh")
    bm_p.to_mesh(mesh_ped)
    bm_p.free()
    for m in mats[:6]:
        mesh_ped.materials.append(m)
    obj_ped = bpy.data.objects.new("HoloProjectorPedestal", mesh_ped)
    bpy.context.scene.collection.objects.link(obj_ped)

    # =======================================================================
    # OBJECT 3: HoloEmitterCone (48-seg Subtle Translucent Cyan Beam Cone!)
    # =======================================================================
    bm_c = bmesh.new()
    uv_c = bm_c.loops.layers.uv.new("UVMap")
    cone_segs = 48
    cone_levels = [
        (1.66, 1.22, 0.00),
        (1.88, 1.85, 0.38),
        (2.18, 2.55, 0.72),
        (2.48, 3.20, 1.00),
    ]
    c_rings = []
    for (rc, zc, vc) in cone_levels:
        ring = []
        for s in range(cone_segs):
            a = math.tau * s / cone_segs
            ring.append(bm_c.verts.new(M_ht @ Vector((rc * math.cos(a), rc * math.sin(a), zc))))
        c_rings.append((ring, vc))
    for li in range(len(c_rings) - 1):
        r0, v0 = c_rings[li]
        r1, v1 = c_rings[li + 1]
        for s in range(cone_segs):
            ns = (s + 1) % cone_segs
            f = bm_c.faces.new([r0[s], r0[ns], r1[ns], r1[s]])
            f.material_index = 0
            f.smooth = True
            u0 = 2.0 * s / cone_segs
            u1 = 2.0 * (s + 1) / cone_segs
            f.loops[0][uv_c].uv = (u0, v0)
            f.loops[1][uv_c].uv = (u1, v0)
            f.loops[2][uv_c].uv = (u1, v1)
            f.loops[3][uv_c].uv = (u0, v1)

    bmesh.ops.recalc_face_normals(bm_c, faces=bm_c.faces)
    mesh_cone = bpy.data.meshes.new("HoloEmitterConeMesh")
    bm_c.to_mesh(mesh_cone)
    bm_c.free()
    mesh_cone.materials.append(mats[MAT_CONE])
    obj_cone = bpy.data.objects.new("HoloEmitterCone", mesh_cone)
    bpy.context.scene.collection.objects.link(obj_cone)

    return [obj_room, obj_ped, obj_cone]


def render_briefing_room_audits(objs):
    configure_cycles_render(res_x=1280, res_y=720, samples=36)
    scene = bpy.context.scene
    scene.view_settings.exposure = 0.35

    world = bpy.data.worlds.new("BriefingRoomWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.04, 0.05, 0.07, 1.0)
    bg.inputs["Strength"].default_value = 0.25
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    temp_objs = []

    def add_point_light(name, gx, gy, gz, energy, color, radius=0.45):
        ld = bpy.data.lights.new(name, type="POINT")
        ld.energy = energy
        ld.color = color
        ld.shadow_soft_size = radius
        lo = bpy.data.objects.new(name, ld)
        lo.location = g2b(gx, gy, gz)
        scene.collection.objects.link(lo)
        temp_objs.append(lo)

    def add_area_light(name, gx, gy, gz, target_g, energy, color, sx, sy):
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy = energy
        ld.color = color
        ld.shape = "RECTANGLE"
        ld.size = sx
        ld.size_y = sy
        lo = bpy.data.objects.new(name, ld)
        lo.location = g2b(gx, gy, gz)
        look_at(lo, g2b(*target_g))
        scene.collection.objects.link(lo)
        temp_objs.append(lo)

    # Warm Mon Calamari overhead architectural ceiling cove downlights
    add_area_light("CeilKeyTop", 0.0, 8.2, 0.0, (0.0, 0.5, 0.0), 1100.0, (1.0, 0.88, 0.72), 5.5, 5.5)
    add_area_light("CeilWarmRear", 0.0, 7.2, 5.2, (0.0, 1.2, 4.0), 650.0, (1.0, 0.84, 0.64), 4.5, 3.0)
    add_area_light("CeilWarmLeft", -7.5, 6.2, 1.2, (-4.5, 1.5, 0.5), 480.0, (1.0, 0.83, 0.62), 3.0, 3.0)
    add_area_light("CeilWarmRight", 7.5, 6.2, 1.2, (4.5, 1.5, 0.5), 480.0, (1.0, 0.83, 0.62), 3.0, 3.0)

    # Cool tactical cyan glow rising from the central HoloProjectorPedestal & forward display screens!
    add_point_light("HoloTableGlow", 0.0, 1.85, -0.20, 420.0, (0.28, 0.86, 1.0), radius=0.85)
    add_point_light("ScreenWallGlow", 0.0, 3.6, -6.5, 360.0, (0.36, 0.82, 1.0), radius=1.2)
    add_point_light("PodiumFill", -2.8, 2.2, -2.4, 140.0, (1.0, 0.85, 0.65), radius=0.4)

    # Render 1: Wide establishing shot from upper-rear aisle looking straight down over holotable to curved screen wall!
    cam_d = bpy.data.cameras.new("BriefingWideCam")
    cam_d.lens = 22.0
    cam_o = bpy.data.objects.new("BriefingWideCam", cam_d)
    scene.collection.objects.link(cam_o)
    cam_o.location = g2b(0.0, 3.65, 7.65)
    look_at(cam_o, g2b(0.0, 1.95, -2.80))
    scene.camera = cam_o
    temp_objs.append(cam_o)

    out1 = os.path.join(RENDER_DIR, "rebel_briefing_room_wide.png")
    scene.render.filepath = out1
    bpy.ops.render.render(write_still=True)
    print("Rendered Rebel Briefing Room Wide:", out1)

    # Render 2: Hero close-up on central holographic projector pedestal, commander podium & flanking officer consoles!
    cam_d.lens = 32.0
    cam_o.location = g2b(3.45, 2.35, 3.35)
    look_at(cam_o, g2b(-0.45, 1.18, -0.85))
    out2 = os.path.join(RENDER_DIR, "rebel_briefing_room_table.png")
    scene.render.filepath = out2
    bpy.ops.render.render(write_still=True)
    print("Rendered Rebel Briefing Room Table Closeup:", out2)

    for to in temp_objs:
        bpy.data.objects.remove(to, do_unlink=True)


def build_asset_briefing_room():
    t0 = time.time()
    clear_scene()
    tex = generate_briefing_room_textures()
    mats = [
        build_pbr_material("HomeOneBulkhead", tex["bulkhead"], emit_strength=0.0, normal_strength=0.95),
        build_pbr_material("HomeOneDeckSteel", tex["deck"], emit_strength=0.0, normal_strength=1.05),
        build_pbr_material("HomeOneTrimMetal", tex["trim"], emit_strength=0.0, normal_strength=1.00),
        build_pbr_material("HomeOneUpholstery", tex["upholstery"], emit_strength=0.0, normal_strength=1.10),
        build_pbr_material("HomeOneAmberLights", tex["amber"], emit_strength=2.8, normal_strength=0.80),
        build_pbr_material("HomeOneHoloDisplay", tex["holo"], emit_strength=3.0, normal_strength=0.60),
        build_pbr_material("HomeOneHoloCone", tex["cone"], emit_strength=1.8, normal_strength=0.0, double_sided=True, alpha_blend=True),
    ]
    objs = build_rebel_briefing_room_objects(mats)

    verts, tris = count_mesh_stats(objs)
    aabb = compute_godot_aabb(objs)
    all_mats = []
    for o in objs:
        for m in o.data.materials:
            if m.name not in all_mats:
                all_mats.append(m.name)
    print(
        "Rebel Briefing Room Godot AABB: X=[%.3f, %.3f] (%.3f) | Y=[%.3f, %.3f] (%.3f) | Z=[%.3f, %.3f] (%.3f)"
        % (aabb[0], aabb[1], aabb[1] - aabb[0], aabb[2], aabb[3], aabb[3] - aabb[2], aabb[4], aabb[5], aabb[5] - aabb[4])
    )
    for o in objs:
        ov, ot = count_mesh_stats([o])
        oa = compute_godot_aabb([o])
        print("  Sub-object %-22s: verts=%5d | tris=%5d | Y=[%.3f, %.3f]" % (o.name, ov, ot, oa[2], oa[3]))
    print("Rebel Briefing Room total: verts=%d | tris=%d | mats=%s" % (verts, tris, all_mats))

    render_briefing_room_audits(objs)

    out_glb = os.path.join(HANGAR_DIR, "rebel_briefing_room.glb")
    export_glb(out_glb, objs, image_quality=88)
    sz_b = os.path.getsize(out_glb)
    print(
        "EXPORTED REBEL BRIEFING ROOM: %s | %d bytes (%.2f MB) | verts=%d | tris=%d | %.1fs"
        % (out_glb, sz_b, sz_b / (1024.0 * 1024.0), verts, tris, time.time() - t0)
    )
    assert 18000 <= tris <= 28000, "Rebel Briefing Room tris outside 18000-28000 budget: %d" % tris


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

    if only in (None, "mandalore"):
        build_asset_mandalore()
    if only in (None, "jakku"):
        build_asset_jakku_isd()
    if only in (None, "briefing"):
        build_asset_briefing_room()


if __name__ == "__main__":
    main()
