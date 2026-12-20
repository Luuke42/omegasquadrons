# Build v0.16.6 Film-Reference 3D Environment Assets in Blender 5.3.1 (Pass 2 AAA Polish)
# Assets:
#   1. assets/env/mandalore_sundari_dome.glb (24k-38k tris, Y-up, r~1.0, Y=0 grounded)
#   2. assets/env/jakku_wreck_ribs.glb       (14k-22k tris, Y-up, len~1.0, Y=0 grounded)
# Cycles Audit Renders (scratch/v0166_asset_renders):
#   1. mandalore_dome_ref_angle.png
#   2. mandalore_dome_breach_closeup.png
#   3. jakku_wreck_ribs_closeup.png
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
TERRAIN_DIR = os.path.join(ROOT_DIR, "assets", "terrain")
SCRATCH_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch"
)
RENDER_DIR = os.path.join(SCRATCH_DIR, "v0166_asset_renders")
TEX_DIR = os.path.join(RENDER_DIR, "tex_tmp")
os.makedirs(ENV_DIR, exist_ok=True)
os.makedirs(RENDER_DIR, exist_ok=True)
os.makedirs(TEX_DIR, exist_ok=True)


# ---------------------------------------------------------------------------
# Common Utilities, Noise & PBR Texture Helpers (OpenGL UV: row 0 = v=1.0)
# ---------------------------------------------------------------------------
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def save_jpg(path, arr_u8, quality=88, subsampling=2):
    Image.fromarray(arr_u8, mode="RGB").save(
        path, format="JPEG", quality=quality, subsampling=subsampling, optimize=True
    )


def make_uv_grid(w, h):
    u = (np.arange(w, dtype=np.float32) + 0.5) / w
    v = 1.0 - (np.arange(h, dtype=np.float32) + 0.5) / h
    return np.meshgrid(u, v)


def _make_perm(seed=1662):
    rng = np.random.default_rng(seed)
    p = np.arange(256, dtype=np.int32)
    rng.shuffle(p)
    return np.concatenate([p, p])


PERM = _make_perm(1662)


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
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat.use_backface_culling = not double_sided
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (620, 0)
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


def configure_cycles_render(res_x=1280, res_y=720, samples=44):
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


# ---------------------------------------------------------------------------
# BMesh Geometric Building Primitives (With Clean Local UVs & Bevels)
# ---------------------------------------------------------------------------
def _apply_local_box_uv(faces, uv_layer, inv_mat4, u_scale, v_scale, u_off=0.0, v_off=0.0):
    for f in faces:
        n_world = f.normal
        n_loc = (inv_mat4.to_3x3() @ n_world).normalized()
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
    bm, uv_layer, mat4, sx, sy, sz, bevel_amt=0.0, mat_idx=0, uv_scale=(3.5, 3.5), uv_off=(0.0, 0.0)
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
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
        f.normal_update()
    inv_m = mat4.inverted_safe()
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
    bevel_amt=0.003,
    mat_idx=2,
    roof_mat_idx=0,
    uv_scale=(3.8, 4.4),
    uv_off=(0.0, 0.0),
    chamfer_ratio=0.72,
):
    """Build a beveled Mandalorian Cubist building tier where walls get mat_idx (windows/cladding)
    and the sheared/blasted roof & chamfered parapet get roof_mat_idx (dark charred armor slab, NEVER windows!)."""
    rng = random.Random(jagged_seed)
    hx0, hy0 = bx0 * 0.5, by0 * 0.5
    hx1, hy1 = bx1 * 0.5, by1 * 0.5

    def top_z(x, y):
        z = h + shear_dx * (x / max(hx1, 1e-4)) + shear_dy * (y / max(hy1, 1e-4))
        if jagged_seed != 0:
            z += rng.uniform(-0.07 * h, 0.07 * h)
        return max(0.014, z)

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
        # Separate roof & bevelled parapet faces onto dark structural roof_mat_idx (NO windows on roofs!)
        n_loc = (inv_r @ f.normal).normalized()
        if abs(n_loc.z) > 0.45:
            f.material_index = roof_mat_idx
        else:
            f.material_index = mat_idx
    _apply_local_box_uv(faces, uv_layer, inv_m, uv_scale[0], uv_scale[1], uv_off[0], uv_off[1])
    return faces


def bm_add_beam(bm, uv_layer, p0, p1, w, h, mat_idx=1, uv_u_scale=7.0, uv_v_scale=12.0, twist_deg=0.0, taper=1.0):
    """Build a crisp 3D oriented structural box girder / strut between p0 and p1 with optional tip taper."""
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
    """Build a multi-segment kinked/twisted tapered hanging steel girder (avoids rigid straight sticks!)."""
    cur = Vector(p_start)
    n = len(seg_vecs)
    for idx, sv in enumerate(seg_vecs):
        nxt = cur + Vector(sv)
        sc = 1.0 - 0.55 * (idx / float(max(1, n)))
        taper = 0.65 if idx == n - 1 else 0.85
        bm_add_beam(bm, uv_layer, cur, nxt, w0 * sc, h0 * sc, mat_idx=mat_idx, twist_deg=18.0 * (idx + 1), taper=taper)
        cur = nxt


def bm_add_torn_shard(bm, uv_layer, p_anchor, v_down, v_side, length, width, thick=0.005, mat_idx=0):
    """Build a sharp ragged triangular/trapezoidal ripped durasteel carapace shard hanging off a torn edge."""
    a = Vector(p_anchor)
    d = Vector(v_down).normalized()
    s = Vector(v_side).normalized()
    n = d.cross(s).normalized()
    if n.length < 1e-5:
        return
    # Jagged 5-point asymmetric torn steel polygon extruded by real thickness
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
    """Sweep a closed 2D cross-section [(r_out, t_side), ...] along a 3D spine with optional smooth taper."""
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


def bm_add_rubble_mound(bm, uv_layer, center, rx, ry, rz, seed, mat_idx=3, uv_scale=3.8, floor_clamp_z=-0.010):
    """Build a multi-faceted sculpted charred blast rubble heap (uses floor/armor mat, NEVER window mat!)."""
    rng = random.Random(seed)
    ret = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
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


# ===========================================================================
# ASSET 1: MANDALORE SUNDARI BIODOME (Film Reference: The Mandalorian S3)
# ===========================================================================
def generate_mandalore_textures():
    t0 = time.time()
    W, H = 2048, 2048
    uu, vv = make_uv_grid(W, H)
    paths = {}

    # -----------------------------------------------------------------------
    # 1. MandoDomeArmor (Deep charred beskar-steel gunmetal + ash-frosted blast faces)
    # -----------------------------------------------------------------------
    # Rich brooding dark Mandalorian iron-charcoal matching uploaded_media_1797746780871.jpg!
    px1, py1 = 20, 14
    c1x = np.floor(uu * px1).astype(np.int32)
    c1y = np.floor(vv * py1).astype(np.int32)
    f1x = uu * px1 - c1x
    f1y = vv * py1 - c1y
    h1 = hash2(c1x, c1y, 19)

    stagger = uu + hash2(c1y, c1y, 43) * (0.5 / px1)
    c2x = np.floor(stagger * 40).astype(np.int32)
    c2y = np.floor(vv * 28).astype(np.int32)
    f2x = stagger * 40 - c2x
    f2y = vv * 28 - c2y
    h2 = hash2(c2x, c2y, 71)

    seam1 = np.minimum(np.minimum(f1x, 1.0 - f1x), np.minimum(f1y, 1.0 - f1y))
    seam2 = np.minimum(np.minimum(f2x, 1.0 - f2x), np.minimum(f2y, 1.0 - f2y))
    groove1 = np.clip((seam1 - 0.016) / 0.026, 0.0, 1.0)
    groove2 = np.clip((seam2 - 0.012) / 0.022, 0.0, 1.0)
    plate_bev = 0.58 * groove1 + 0.42 * groove2

    # Heavy recessed structural vent slats on 16% of armor panels
    vent_mask = (h2 > 0.84).astype(np.float32) * np.clip((seam2 - 0.14) / 0.06, 0.0, 1.0)
    vent_slats = 0.5 + 0.5 * np.sin(f2y * math.tau * 6.0)
    vent_dep = vent_mask * (1.0 - vent_slats) * 0.48

    soot_streak = fbm2_tile(uu, vv, 24, 6, octaves=4, salt=101)
    ash_patch = fbm2_tile(uu, vv, 7, 7, octaves=5, salt=137)
    micro_grit = fbm2_tile(uu, vv, 64, 64, octaves=3, salt=173)
    blast_pit = ridge2_tile(uu, vv, 14, 14, octaves=4, salt=211)

    soot_mask = np.clip((soot_streak - 0.42) * 2.5, 0.0, 1.0)
    ash_mask = np.clip((ash_patch - 0.56) * 2.8, 0.0, 1.0) * (1.0 - 0.65 * soot_mask)
    edge_wear = np.clip((0.060 - seam1) / 0.050, 0.0, 1.0) * groove1

    # Brooding dark charred steel-slate base (0.12 - 0.28) with crisp metallic edge glint & pale ash patches!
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
    nrm_u8 = height_to_normal(ht, strength=8.0)

    rough = np.clip(
        0.46 + 0.38 * soot_mask + 0.30 * ash_mask - 0.20 * edge_wear + 0.10 * (1.0 - plate_bev),
        0.28,
        0.92,
    )
    metal = np.clip(0.76 - 0.52 * soot_mask - 0.48 * ash_mask + 0.16 * edge_wear, 0.12, 0.90)
    orm_u8 = pack_orm(ao, rough, metal)

    p_armor = {
        "alb": os.path.join(TEX_DIR, "mando_armor_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "mando_armor_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "mando_armor_orm.jpg"),
    }
    save_jpg(p_armor["alb"], alb_u8, quality=88)
    save_jpg(p_armor["nrm"], nrm_u8, quality=92, subsampling=0)
    save_jpg(p_armor["orm"], orm_u8, quality=88)
    paths["armor"] = p_armor

    # -----------------------------------------------------------------------
    # 2. MandoDomeSteel (Dark charred structural trusses, hero arch, twisted steel)
    # -----------------------------------------------------------------------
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
        "alb": os.path.join(TEX_DIR, "mando_steel_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "mando_steel_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "mando_steel_orm.jpg"),
    }
    save_jpg(p_steel["alb"], np.clip(st_alb * 255.0, 0, 255).astype(np.uint8), quality=88)
    save_jpg(p_steel["nrm"], height_to_normal(st_ht, strength=7.2), quality=92, subsampling=0)
    save_jpg(p_steel["orm"], pack_orm(st_ao, st_rough, st_metal), quality=88)
    paths["steel"] = p_steel

    # -----------------------------------------------------------------------
    # 3. MandoRuins (Bold Dark Mandalorian Cubist Facades, Wide Visor Gallery Bands!)
    # -----------------------------------------------------------------------
    # Redesign: 14 bold architectural stories x 10 bold vertical bays (NO tiny noisy halftone dots!)
    # Wide recessed horizontal Mandalorian visor-gallery windows with thick beveled armored spandrels!
    fl_y = vv * 14.0
    fl_idx = np.floor(fl_y).astype(np.int32)
    fl_f = fl_y - fl_idx

    bay_x = uu * 12.0
    bay_idx = np.floor(bay_x).astype(np.int32)
    bay_f = bay_x - bay_idx

    # Every 3rd story is a heavy armored mechanical/citadel belt course (solid beveled beskar plate!)
    mech_floor = (fl_idx % 3) == 0
    # Wide horizontal Mandalorian recessed window gallery band (fl_f in 0.26..0.58)
    # Separated by heavy vertical armored pilasters at bay edges (bay_f < 0.14 or > 0.86)
    # Plus thin inner vertical window mullion ribs!
    wy_d = np.minimum(fl_f - 0.26, 0.58 - fl_f)
    wx_d = np.minimum(bay_f - 0.13, 0.87 - bay_f)
    mull_f = (bay_f * 3.0) % 1.0
    mull_d = np.minimum(mull_f - 0.08, 0.92 - mull_f)
    win_open = np.clip(np.minimum(wy_d * 18.0, np.minimum(wx_d * 14.0, mull_d * 16.0)), 0.0, 1.0)
    win_soft = win_open * (~mech_floor).astype(np.float32)

    # Heavy vertical fluted armor ribs along piers
    pilaster = np.clip(1.0 - np.minimum(bay_f, 1.0 - bay_f) * 9.0, 0.0, 1.0)
    # Thick horizontal concrete/durasteel cantilevered floor ledge above every window band
    slab_lip = np.clip(1.0 - np.abs(fl_f - 0.78) * 9.0, 0.0, 1.0)

    b_hash = hash2(bay_idx, fl_idx, 31)
    fl_hash = hash2(fl_idx, fl_idx, 67)
    # Dramatic vertical fire/blast soot plumes rising upward from shattered windows!
    soot_plume = fbm2_tile(uu, vv, 16, 6, octaves=4, salt=311)
    r_grit = fbm2_tile(uu, vv, 48, 48, octaves=3, salt=347)
    soot_r = np.clip((soot_plume - 0.40) * 2.3, 0.0, 1.0)
    ash_r = np.clip((0.40 - soot_plume) * 2.2, 0.0, 1.0)

    # Dark brooding Mandalorian charcoal-slate cladding (matches dark ruins in reference photo!)
    wall_val = 0.15 + 0.06 * b_hash + 0.05 * fl_hash + 0.04 * r_grit + 0.05 * pilaster + 0.07 * slab_lip
    wall_val = wall_val * (1.0 - 0.50 * soot_r) + 0.10 * ash_r
    # Deep pitch-dark recessed shattered window interiors
    surf_val = wall_val * (1.0 - 0.88 * win_soft)
    ruin_ao = np.clip(1.0 - 0.78 * win_soft - 0.22 * soot_r + 0.10 * slab_lip, 0.12, 1.0)

    ruin_alb = np.stack(
        [
            np.clip(surf_val * 0.91, 0.015, 0.56),
            np.clip(surf_val * 0.97, 0.018, 0.60),
            np.clip(surf_val * 1.06, 0.022, 0.65),
        ],
        axis=-1,
    )

    ruin_ht = 0.54 - 0.50 * win_soft + 0.24 * slab_lip + 0.18 * pilaster + 0.06 * b_hash + 0.06 * r_grit
    ruin_rough = np.clip(0.62 + 0.26 * soot_r + 0.14 * ash_r - 0.26 * win_soft, 0.30, 0.94)
    ruin_metal = np.clip(0.48 - 0.26 * ash_r - 0.20 * soot_r + 0.22 * slab_lip + 0.14 * pilaster, 0.10, 0.76)

    # Sparse tiny warm amber interior fire slits in ~24% of window bays (subtle, crisp, localized!)
    sub_bay = np.floor(uu * 36.0).astype(np.int32)
    fire_cell = hash2(sub_bay, fl_idx, 199)
    fire_cluster = fbm2_tile(uu, vv, 7, 7, octaves=2, salt=227)
    lit_win = ((fire_cell > 0.77) & (fire_cluster > 0.45)).astype(np.float32)
    slit_y = np.clip(1.0 - np.abs(fl_f - 0.40) * 11.0, 0.0, 1.0)
    fire_int = lit_win * win_soft * slit_y * (0.55 + 0.45 * hash2(sub_bay, fl_idx, 241))
    ruin_emi = np.stack(
        [
            np.clip(fire_int * 1.00, 0.0, 1.0),
            np.clip(fire_int * 0.46, 0.0, 1.0),
            np.clip(fire_int * 0.11, 0.0, 1.0),
        ],
        axis=-1,
    )

    p_ruins = {
        "alb": os.path.join(TEX_DIR, "mando_ruins_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "mando_ruins_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "mando_ruins_orm.jpg"),
        "emi": os.path.join(TEX_DIR, "mando_ruins_emi.jpg"),
    }
    save_jpg(p_ruins["alb"], np.clip(ruin_alb * 255.0, 0, 255).astype(np.uint8), quality=88)
    save_jpg(p_ruins["nrm"], height_to_normal(ruin_ht, strength=8.5), quality=92, subsampling=0)
    save_jpg(p_ruins["orm"], pack_orm(ruin_ao, ruin_rough, ruin_metal), quality=88)
    save_jpg(p_ruins["emi"], np.clip(ruin_emi * 255.0, 0, 255).astype(np.uint8), quality=88)
    paths["ruins"] = p_ruins

    # -----------------------------------------------------------------------
    # 4. MandoGlassedFloor (High-detail Vitrified Obsidian Trinitite + Sundari Plazas!)
    # -----------------------------------------------------------------------
    cx = uu - 0.5
    cy = vv - 0.5
    rad = np.hypot(cx, cy)
    ang = np.arctan2(cy, cx)
    ring_paver = np.clip((0.5 + 0.5 * np.cos(rad * 96.0)) ** 1.6, 0.0, 1.0)
    spoke_paver = np.clip((0.5 + 0.5 * np.cos(ang * 32.0)) ** 1.8, 0.0, 1.0)
    street_grid = np.clip(ring_paver * 0.55 + spoke_paver * 0.45, 0.0, 1.0)

    crater_n = fbm2_tile(uu, vv, 12, 12, octaves=5, salt=401)
    fract_r = ridge2_tile(uu, vv, 22, 22, octaves=4, salt=433)
    fine_glass = fbm2_tile(uu, vv, 64, 64, octaves=4, salt=467)
    rubble_speck = ridge2_tile(uu, vv, 48, 48, octaves=3, salt=491)

    glass_patch = np.clip((crater_n - 0.42) * 3.0, 0.0, 1.0)
    ash_drift = np.clip((0.44 - crater_n) * 2.6, 0.0, 1.0)
    crack_line = np.clip((fract_r - 0.76) / 0.22, 0.0, 1.0)

    fl_val = 0.09 + 0.08 * glass_patch + 0.14 * ash_drift + 0.06 * street_grid + 0.07 * fine_glass + 0.05 * rubble_speck
    fl_val = fl_val * (1.0 - 0.62 * crack_line)
    fl_ao = np.clip(0.84 - 0.52 * crack_line + 0.14 * street_grid, 0.22, 1.0)

    fl_alb = np.stack(
        [
            np.clip(fl_val * 0.88, 0.025, 0.55),
            np.clip(fl_val * 0.95, 0.030, 0.58),
            np.clip(fl_val * 1.06, 0.035, 0.64),
        ],
        axis=-1,
    )
    fl_ht = 0.36 * crater_n + 0.22 * street_grid + 0.18 * fine_glass + 0.16 * rubble_speck - 0.48 * crack_line
    # Dramatic glossy obsidian-glass trinitite sheen (0.20-0.34) contrasted against dusty ash (0.88)!
    fl_rough = np.clip(0.52 - 0.32 * glass_patch + 0.36 * ash_drift + 0.18 * crack_line, 0.18, 0.92)
    fl_metal = np.clip(0.18 + 0.20 * glass_patch - 0.12 * ash_drift, 0.04, 0.40)

    ember_zone = np.clip((fbm2_tile(uu, vv, 6, 6, octaves=2, salt=509) - 0.58) * 4.0, 0.0, 1.0)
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
        "alb": os.path.join(TEX_DIR, "mando_floor_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "mando_floor_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "mando_floor_orm.jpg"),
        "emi": os.path.join(TEX_DIR, "mando_floor_emi.jpg"),
    }
    save_jpg(p_floor["alb"], np.clip(fl_alb * 255.0, 0, 255).astype(np.uint8), quality=88)
    save_jpg(p_floor["nrm"], height_to_normal(fl_ht, strength=8.8), quality=92, subsampling=0)
    save_jpg(p_floor["orm"], pack_orm(fl_ao, fl_rough, fl_metal), quality=88)
    save_jpg(p_floor["emi"], np.clip(fl_emi * 255.0, 0, 255).astype(np.uint8), quality=88)
    paths["floor"] = p_floor

    # -----------------------------------------------------------------------
    # 5. MandoMoltenSlag (Dark volcanic slag fissures with narrow warm amber hairline)
    # -----------------------------------------------------------------------
    slag_n = fbm2_tile(uu, vv, 12, 24, octaves=4, salt=571)
    slag_r = ridge2_tile(uu, vv, 16, 32, octaves=3, salt=601)
    dist_center = np.abs((uu - 0.5) + 0.09 * (slag_n - 0.5))
    vein_core = np.clip(1.0 - dist_center / 0.12, 0.0, 1.0) ** 2.3
    vein_pulse = 0.55 + 0.45 * np.clip((slag_r - 0.30) * 1.8, 0.0, 1.0)
    vein = vein_core * vein_pulse

    crust_val = 0.08 + 0.07 * slag_n + 0.05 * slag_r
    slag_alb = np.stack(
        [
            np.clip(crust_val * 1.04 + 0.34 * vein, 0.025, 0.62),
            np.clip(crust_val * 0.92 + 0.14 * vein, 0.020, 0.34),
            np.clip(crust_val * 0.88 + 0.02 * vein, 0.020, 0.16),
        ],
        axis=-1,
    )
    slag_ht = 0.60 * slag_n + 0.25 * slag_r - 0.55 * vein_core
    slag_rough = np.clip(0.84 - 0.44 * vein_core, 0.34, 0.90)
    slag_metal = np.clip(0.08 + 0.08 * (1.0 - vein_core), 0.04, 0.18)
    slag_emi = np.stack(
        [
            np.clip(vein * 1.00, 0.0, 1.0),
            np.clip(vein * 0.45 + (vein ** 2) * 0.28, 0.0, 1.0),
            np.clip((vein ** 2.5) * 0.15, 0.0, 1.0),
        ],
        axis=-1,
    )

    p_slag = {
        "alb": os.path.join(TEX_DIR, "mando_slag_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "mando_slag_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "mando_slag_orm.jpg"),
        "emi": os.path.join(TEX_DIR, "mando_slag_emi.jpg"),
    }
    save_jpg(p_slag["alb"], np.clip(slag_alb * 255.0, 0, 255).astype(np.uint8), quality=88)
    save_jpg(p_slag["nrm"], height_to_normal(slag_ht, strength=7.5), quality=92, subsampling=0)
    save_jpg(p_slag["orm"], pack_orm(np.clip(0.85 - 0.25 * vein_core, 0.4, 1.0), slag_rough, slag_metal), quality=88)
    save_jpg(p_slag["emi"], np.clip(slag_emi * 255.0, 0, 255).astype(np.uint8), quality=88)
    paths["slag"] = p_slag

    print("Generated Mandalore 2048px PBR textures in %.1fs" % (time.time() - t0))
    return paths


def _dome_point(theta, phi, r_base=0.92, z_base=0.145, dome_h=0.52):
    cp = math.cos(phi)
    sp = math.sin(phi)
    r = r_base * (cp ** 0.94)
    z = z_base + dome_h * (sp ** 0.92)
    return Vector((r * math.cos(theta), r * math.sin(theta), z))


def _dome_shell_max_phi(theta_deg):
    """Smooth continuous serrated blast-destruction profile matching uploaded_media_1797746780871.jpg!"""
    a = theta_deg % 360.0
    if a < 80.0 or a > 240.0:
        return 0.0
    u = (a - 80.0) / 160.0
    env = math.sin(u * math.pi) ** 0.56
    # Twin dramatic jagged left peaks separated by a blast crater V-notch (matches photo upper-left skyline!)
    p1 = 0.24 * math.exp(-((a - 134.0) / 21.0) ** 2)
    p2 = 0.30 * math.exp(-((a - 196.0) / 19.0) ** 2)
    notch = -0.18 * math.exp(-((a - 165.0) / 11.5) ** 2)
    # Crisp serrated diagonal blast sawteeth along torn crest (NO boxy Minecraft stairsteps!)
    jag = (
        0.056 * math.sin(a * 0.48 + 0.7)
        + 0.038 * math.cos(a * 1.12 - 1.2)
        + 0.022 * math.sin(a * 2.15 + 2.4)
    )
    phi_rad = (0.58 * env + p1 + p2 + notch + jag) * 1.14
    return max(0.0, min(math.radians(66.0), phi_rad))


def _perimeter_wall_height(theta_deg):
    a = theta_deg % 360.0
    if 75.0 <= a <= 248.0:
        edge_t = min((a - 75.0) / 22.0, (248.0 - a) / 22.0, 1.0)
        base_h = 0.088 + 0.082 * edge_t
        jag = 0.015 * math.sin(a * 0.23) + 0.008 * math.cos(a * 0.61)
        return base_h + jag
    else:
        dist = a if a < 75.0 else (a - 360.0)
        breach_dip = 0.034 * math.exp(-((dist + 28.0) / 38.0) ** 2)
        right_pier = 0.040 * math.exp(-((dist - 18.0) / 16.0) ** 2)
        jag = 0.011 * math.sin(a * 0.37 + 1.0) + 0.006 * math.cos(a * 0.89)
        return max(0.038, 0.076 - breach_dip + right_pier + jag)


def _floor_elevation(x, y):
    r = math.hypot(x, y)
    ang = math.atan2(y, x)
    # Crisp concentric terraced Sundari city plateaus
    if r > 0.68:
        terrace = 0.028
    elif r > 0.46:
        terrace = 0.016
    elif r > 0.26:
        terrace = 0.008
    else:
        terrace = 0.002

    dc = math.hypot(x - 0.14, y + 0.18)
    crater = -0.028 * math.exp(-(dc / 0.24) ** 2) + 0.014 * math.exp(-((dc - 0.27) / 0.08) ** 2)
    dc2 = math.hypot(x + 0.18, y + 0.28)
    crater += -0.016 * math.exp(-(dc2 / 0.15) ** 2) + 0.008 * math.exp(-((dc2 - 0.18) / 0.06) ** 2)

    undul = 0.007 * math.sin(x * 12.0 + y * 8.0) * math.cos(y * 10.0 - x * 6.0)
    undul += 0.004 * math.sin(ang * 6.0 + r * 16.0)
    return max(0.002, 0.018 + terrace + crater + undul)


def build_mandalore_sundari_dome_mesh(mats):
    MAT_ARMOR = 0
    MAT_STEEL = 1
    MAT_RUINS = 2
    MAT_FLOOR = 3
    MAT_SLAG = 4

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    # -----------------------------------------------------------------------
    # 1. ARMORED CIRCULAR FOUNDATION RING, RUBBLE TALUS SKIRTS & 24 BUTTRESSES
    # -----------------------------------------------------------------------
    n_ring = 60
    ring_verts = []
    r_outer_skirt = 1.028
    r_wall_out_bot = 0.964
    r_wall_out_top = 0.936
    r_wall_in_top = 0.878
    r_wall_in_bot = 0.856
    r_inner_skirt = 0.818

    for i in range(n_ring):
        a_deg = 360.0 * i / n_ring
        a = math.radians(a_deg)
        ca, sa = math.cos(a), math.sin(a)
        wh = _perimeter_wall_height(a_deg)
        jit_out = 0.016 * math.sin(a * 9.0 + 0.5) + 0.009 * math.cos(a * 17.0)
        jit_in = 0.012 * math.cos(a * 11.0 - 0.8)
        talus_h = 0.038 + 0.018 * (0.5 + 0.5 * math.sin(a * 7.0 + 1.2))
        if wh < 0.075:
            talus_h = min(talus_h, wh * 0.55)

        # NOTE: vertex 8 dips to -0.012 BELOW the city floor (which extends out to r=0.90) -> ZERO GAP EVER!
        prof_rz = [
            (r_outer_skirt + jit_out, -0.012),
            (r_wall_out_bot + 0.020, talus_h),
            (r_wall_out_bot, talus_h + 0.012),
            (r_wall_out_top, wh),
            (r_wall_out_top - 0.014, wh + 0.010),
            (r_wall_in_top + 0.012, wh + 0.006),
            (r_wall_in_top, wh - 0.008),
            (r_wall_in_bot, 0.046),
            (r_inner_skirt + jit_in, -0.010),
        ]
        col = [bm.verts.new((r * ca, r * sa, z)) for (r, z) in prof_rz]
        ring_verts.append(col)

    seg_mats = [MAT_FLOOR, MAT_ARMOR, MAT_ARMOR, MAT_ARMOR, MAT_ARMOR, MAT_ARMOR, MAT_ARMOR, MAT_FLOOR]
    seg_v = [0.0, 0.25, 0.34, 1.05, 1.15, 1.32, 1.42, 1.95, 2.25]
    for i in range(n_ring):
        ni = (i + 1) % n_ring
        u0 = 10.0 * i / n_ring
        u1 = 10.0 * (i + 1) / n_ring
        for k in range(len(seg_mats)):
            f = bm.faces.new([ring_verts[i][k], ring_verts[i][k + 1], ring_verts[ni][k + 1], ring_verts[ni][k]])
            f.material_index = seg_mats[k]
            f.smooth = (k == 0 or k == 7)
            f.loops[0][uv_layer].uv = (u0, seg_v[k])
            f.loops[1][uv_layer].uv = (u0, seg_v[k + 1])
            f.loops[2][uv_layer].uv = (u1, seg_v[k + 1])
            f.loops[3][uv_layer].uv = (u1, seg_v[k])

    # 28 Sloped Armored Mandalorian Perimeter Buttresses + breached inner wall bastions!
    n_butt = 28
    for bi in range(n_butt):
        a_deg = 360.0 * bi / n_butt + 3.0
        a = math.radians(a_deg)
        wh = _perimeter_wall_height(a_deg)
        norm_a = ((a_deg + 180.0) % 360.0) - 180.0
        if -52.0 < norm_a < -8.0 and (bi % 2 == 0):
            continue
        butt_h = wh * (0.95 if (75.0 <= a_deg <= 248.0) else 0.80)
        ca, sa = math.cos(a), math.sin(a)
        mat_b = Matrix.Translation(Vector((0.955 * ca, 0.955 * sa, -0.010))) @ Matrix.Rotation(a, 4, "Z")
        bm_add_sheared_tower_tier(
            bm, uv_layer, mat_b,
            bx0=0.088, by0=0.054, bx1=0.040, by1=0.034,
            h=butt_h,
            shear_dx=-0.018, shear_dy=0.0,
            jagged_seed=(bi * 17 if wh < 0.11 else 0),
            bevel_amt=0.004,
            mat_idx=MAT_ARMOR, roof_mat_idx=MAT_ARMOR,
            uv_scale=(4.5, 4.5), uv_off=(bi * 0.17, 0.0),
        )
        if wh > 0.125:
            mat_cap = Matrix.Translation(Vector((0.922 * ca, 0.922 * sa, wh - 0.014))) @ Matrix.Rotation(a, 4, "Z")
            bm_add_bevel_box(
                bm, uv_layer, mat_cap, 0.064, 0.050, 0.042, bevel_amt=0.005,
                mat_idx=MAT_ARMOR, uv_scale=(5.0, 5.0), uv_off=(bi * 0.21, 0.3)
            )

    # -----------------------------------------------------------------------
    # 2. SMOOTH-JAGGED THICK DOUBLE-WALLED GEODESIC CARAPACE (ZERO Stair-Steps!)
    # -----------------------------------------------------------------------
    # Instead of binary grid cells (which look like stair-stepped blocks!), every azimuth slice
    # smoothly maps its elevation layers from phi=0 up to the exact continuous serrated blast curve
    # _dome_shell_max_phi(a_deg), giving razor-sharp film-VFX torn steel spikes!
    n_az = 48
    n_el = 9
    az_start = 82.0
    az_end = 238.0
    shell_thick = 0.025

    v_out = [[None] * (n_el + 1) for _ in range(n_az + 1)]
    v_in = [[None] * (n_el + 1) for _ in range(n_az + 1)]
    # Punch just 2 irregular diagonal blast holes inside the carapace (so internal steel ribs peek through!)
    hole_cells = set()
    for ia in range(n_az):
        a_mid = az_start + (az_end - az_start) * (ia + 0.5) / n_az
        if 152.0 < a_mid < 170.0:
            hole_cells.add((ia, 5))
            hole_cells.add((ia, 6))
        if 108.0 < a_mid < 120.0:
            hole_cells.add((ia, 6))
            hole_cells.add((ia, 7))

    for ia in range(n_az + 1):
        a_deg = az_start + (az_end - az_start) * ia / n_az
        a = math.radians(a_deg)
        max_p = max(math.radians(6.0), _dome_shell_max_phi(a_deg))
        for ie in range(n_el + 1):
            frac = ie / float(n_el)
            phi = max_p * frac
            # Outward blast-curling distortion strictly along upper torn edge (frac > 0.72)
            curl = 0.020 * ((frac - 0.72) / 0.28) ** 2 * math.sin(a * 13.0 + 0.6) if frac > 0.72 else 0.0
            p_out = _dome_point(a, phi, r_base=0.928 + curl, z_base=0.142, dome_h=0.515)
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

            u0 = ia * 0.18
            u1 = (ia + 1) * 0.18
            v0 = ie * 0.25
            v1 = (ie + 1) * 0.25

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

    # Torn jagged steel shards sticking up & drooping off the serrated dome breach crest!
    rng_sh = random.Random(16677)
    for ia in range(2, n_az - 1, 3):
        a_deg = az_start + (az_end - az_start) * ia / n_az
        a = math.radians(a_deg)
        p_crest = v_out[ia][n_el].co
        side_v = Vector((-math.sin(a), math.cos(a), 0.0))
        up_dir = (Vector((-math.cos(a) * 0.45, -math.sin(a) * 0.45, 0.85))).normalized()
        if rng_sh.random() < 0.72:
            bm_add_torn_shard(
                bm, uv_layer, p_crest,
                up_dir + Vector((rng_sh.uniform(-0.2, 0.2), rng_sh.uniform(-0.2, 0.2), rng_sh.uniform(-0.3, 0.2))),
                side_v,
                length=rng_sh.uniform(0.040, 0.085),
                width=rng_sh.uniform(0.028, 0.058),
                thick=0.008,
                mat_idx=MAT_ARMOR,
            )

    # -----------------------------------------------------------------------
    # 3. DOUBLE-CHORD GEODESIC TRUSS RIBS, TORN GIRDERS & HERO MERIDIAN ARCH
    # -----------------------------------------------------------------------
    def build_geodesic_truss_rib(
        theta_deg,
        phi_start,
        phi_end,
        n_segs=12,
        chord_w=0.018,
        chord_h=0.015,
        depth=0.048,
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
            bm_add_beam(bm, uv_layer, pts_out[s], pts_in[s], chord_w * 0.48, chord_w * 0.48, mat_idx=MAT_STEEL)
            if s % 2 == 0:
                bm_add_beam(bm, uv_layer, pts_out[s], pts_in[s + 1], chord_w * 0.40, chord_w * 0.40, mat_idx=MAT_STEEL)
            else:
                bm_add_beam(bm, uv_layer, pts_in[s], pts_out[s + 1], chord_w * 0.40, chord_w * 0.40, mat_idx=MAT_STEEL)

        if fray_seed != 0:
            rng_f = random.Random(fray_seed)
            tip_tan = (pts_out[-1] - pts_out[-2]).normalized()
            side_v = Vector((-math.sin(a), math.cos(a), 0.0))
            for k in range(2):
                seg1 = (tip_tan * 0.85 + side_v * rng_f.uniform(-0.35, 0.35) + Vector((0, 0, rng_f.uniform(-0.3, 0.2)))).normalized() * rng_f.uniform(0.028, 0.052)
                seg2 = (seg1.normalized() + Vector((0, 0, -0.55))).normalized() * rng_f.uniform(0.022, 0.044)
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
                        length=rng_h.uniform(0.045, 0.095),
                        width=rng_h.uniform(0.022, 0.044),
                        thick=0.005,
                        mat_idx=MAT_ARMOR,
                    )
                    seg1 = Vector((rng_h.uniform(-0.02, 0.02), rng_h.uniform(-0.02, 0.02), -rng_h.uniform(0.028, 0.055)))
                    seg2 = Vector((rng_h.uniform(-0.02, 0.02), rng_h.uniform(-0.02, 0.02), -rng_h.uniform(0.024, 0.050)))
                    bm_add_bent_girder(bm, uv_layer, anc, [seg1, seg2], 0.006, 0.005, mat_idx=MAT_STEEL)

    # 3A. 14 Heavy Arched Meridian Truss Ribs across surviving left/rear dome!
    meridian_angles = [84, 96, 108, 120, 132, 144, 156, 168, 180, 192, 204, 216, 228, 240]
    for idx_m, ma in enumerate(meridian_angles):
        base_phi = _dome_shell_max_phi(ma)
        rib_phi = min(math.radians(74.0), base_phi + math.radians(6.5 + (idx_m % 3) * 4.2))
        if ma in (84, 240):
            rib_phi = math.radians(34.0)
        bend = (
            0.026 * math.cos(math.radians(ma + 50)),
            0.026 * math.sin(math.radians(ma + 50)),
            -0.025 if idx_m % 2 == 0 else 0.012,
        )
        build_geodesic_truss_rib(
            ma, phi_start=0.0, phi_end=rib_phi, n_segs=10,
            chord_w=0.018, chord_h=0.015, depth=0.046,
            bend_tip=bend, fray_seed=1000 + idx_m * 31,
            hanging_shreds=(ma in (108, 132, 168, 192)),
        )

    # 3B. Latitude Horizontal Geodesic Ring Girders & Diagonal Cross-Bracing
    lat_phis = [math.radians(12.0), math.radians(24.0), math.radians(36.0), math.radians(48.0)]
    for li, lp in enumerate(lat_phis):
        for ia in range(len(meridian_angles) - 1):
            a0 = meridian_angles[ia]
            a1 = meridian_angles[ia + 1]
            pmax0 = _dome_shell_max_phi(a0) + math.radians(6.0)
            pmax1 = _dome_shell_max_phi(a1) + math.radians(6.0)
            if pmax0 >= lp and pmax1 >= lp:
                q0 = _dome_point(math.radians(a0), lp, r_base=0.938, z_base=0.140, dome_h=0.525)
                q1 = _dome_point(math.radians(a1), lp, r_base=0.938, z_base=0.140, dome_h=0.525)
                bm_add_beam(bm, uv_layer, q0, q1, 0.015, 0.013, mat_idx=MAT_STEEL)
                q0_in = q0 - (q0 - Vector((0, 0, 0.12))).normalized() * 0.042
                q1_in = q1 - (q1 - Vector((0, 0, 0.12))).normalized() * 0.042
                bm_add_beam(bm, uv_layer, q0_in, q1_in, 0.011, 0.011, mat_idx=MAT_STEEL)
                if li > 0:
                    q0_lo = _dome_point(math.radians(a0), lat_phis[li - 1], r_base=0.932, z_base=0.140, dome_h=0.525)
                    bm_add_beam(bm, uv_layer, q0_lo, q1, 0.008, 0.008, mat_idx=MAT_STEEL)

    # 3C. SIGNATURE HERO SILHOUETTE: ONE Iconic Sweeping Tapered Broken Meridian Arch Rib!
    # Sweeps gracefully from inner-left ruin mass high over the center sky with organic shredded
    # tattered steel hull strips & bent tapered rebar wisps draping naturally (NO rigid sticks!)
    hero_pts_out = []
    hero_pts_in = []
    hero_norms = []
    hero_scales = []
    hero_segs = 22
    hero_az = math.radians(156.0)
    ca_h, sa_h = math.cos(hero_az), math.sin(hero_az)
    side_h = Vector((-sa_h, ca_h, 0.0))
    for s in range(hero_segs + 1):
        t = s / float(hero_segs)
        phi = math.radians(110.0) * t
        r_m = 0.93 * math.cos(phi)
        z_m = 0.142 + 0.555 * (math.sin(min(phi, math.pi * 0.5)) ** 0.88)
        if phi > math.pi * 0.5:
            over = phi - math.pi * 0.5
            z_m = 0.142 + 0.555 * math.cos(over * 0.80) - 0.048 * (over ** 2)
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
        sw = 0.009 * hero_scales[s]
        bm_add_beam(bm, uv_layer, hero_pts_out[s], hero_pts_in[s], sw, sw, mat_idx=MAT_STEEL)
        if s % 2 == 0:
            bm_add_beam(bm, uv_layer, hero_pts_out[s], hero_pts_in[s + 1], sw * 0.78, sw * 0.78, mat_idx=MAT_STEEL)
        else:
            bm_add_beam(bm, uv_layer, hero_pts_in[s], hero_pts_out[s + 1], sw * 0.78, sw * 0.78, mat_idx=MAT_STEEL)

    # Organic frayed tattered steel shreds & multi-segment kinked rebar draping mid-arch (varied twist, NO parallel banners!)
    rng_ha = random.Random(16711)
    for s in range(10, hero_segs):
        is_cluster = s in (11, 12, 14)
        anc = hero_pts_in[min(s, len(hero_pts_in) - 1)]
        if is_cluster:
            # Varied twisted torn durasteel carapace strips with irregular angle & overlapping tangle
            ang_tw = rng_ha.uniform(-1.1, 1.1)
            v_side_tw = (side_h * math.cos(ang_tw) + Vector((ca_h, sa_h, 0.0)) * math.sin(ang_tw)).normalized()
            v_down_tw = Vector((rng_ha.uniform(-0.35, 0.35), rng_ha.uniform(-0.35, 0.35), -1.0)).normalized()
            bm_add_torn_shard(
                bm, uv_layer, anc,
                v_down_tw,
                v_side_tw,
                length=rng_ha.uniform(0.055, 0.115),
                width=rng_ha.uniform(0.018, 0.036),
                thick=0.005,
                mat_idx=MAT_ARMOR,
            )
            # Kinked twisted girder web hanging asymmetrically beside the torn carapace strip
            for _ in range(2):
                seg1 = Vector((rng_ha.uniform(-0.025, 0.025), rng_ha.uniform(-0.025, 0.025), -rng_ha.uniform(0.028, 0.068)))
                seg2 = Vector((rng_ha.uniform(-0.030, 0.030), rng_ha.uniform(-0.030, 0.030), -rng_ha.uniform(0.024, 0.056)))
                bm_add_bent_girder(bm, uv_layer, anc, [seg1, seg2], 0.0055, 0.0045, mat_idx=MAT_STEEL)
        elif s >= 15 and rng_ha.random() < 0.72:
            # Fine slender frayed wire/girder tendrils near snapped arch tip!
            seg1 = Vector((rng_ha.uniform(-0.014, 0.014), rng_ha.uniform(-0.014, 0.014), -rng_ha.uniform(0.016, 0.038)))
            seg2 = Vector((rng_ha.uniform(-0.014, 0.014), rng_ha.uniform(-0.014, 0.014), -rng_ha.uniform(0.012, 0.028)))
            bm_add_bent_girder(bm, uv_layer, hero_pts_out[s], [seg1, seg2], 0.004, 0.0035, mat_idx=MAT_STEEL)

    # Fine frayed snapped tip tendrils extending off the tapered end of the Hero Arch
    tip_p = hero_pts_out[-1]
    tip_t = (hero_pts_out[-1] - hero_pts_out[-2]).normalized()
    for k in range(3):
        s1 = (tip_t * 0.9 + Vector((rng_ha.uniform(-0.2, 0.2), rng_ha.uniform(-0.2, 0.2), rng_ha.uniform(-0.35, -0.05)))).normalized() * rng_ha.uniform(0.028, 0.052)
        s2 = (s1.normalized() + Vector((0, 0, -0.55))).normalized() * rng_ha.uniform(0.020, 0.042)
        bm_add_bent_girder(bm, uv_layer, tip_p - tip_t * (k * 0.014), [s1, s2], 0.0045, 0.0038, mat_idx=MAT_STEEL)

    # 3D. Far-Right Surviving Broken Perimeter Rib Stumps (framing wide-open breach!)
    build_geodesic_truss_rib(
        18.0, phi_start=0.0, phi_end=math.radians(36.0), n_segs=8,
        chord_w=0.016, chord_h=0.014, depth=0.040, z_base=0.085,
        bend_tip=(-0.03, 0.04, -0.03), fray_seed=2011, hanging_shreds=True,
    )
    build_geodesic_truss_rib(
        -22.0, phi_start=0.0, phi_end=math.radians(24.0), n_segs=6,
        chord_w=0.015, chord_h=0.013, depth=0.036, z_base=0.072,
        bend_tip=(0.02, -0.04, -0.04), fray_seed=2029, hanging_shreds=True,
    )
    build_geodesic_truss_rib(
        56.0, phi_start=0.0, phi_end=math.radians(28.0), n_segs=7,
        chord_w=0.016, chord_h=0.014, depth=0.038, z_base=0.092,
        bend_tip=(0.04, -0.03, -0.02), fray_seed=2053, hanging_shreds=False,
    )

    # -----------------------------------------------------------------------
    # 4. GLASSED OBSIDIAN-SLATE CRATERED FLOOR, TERRACE RINGS & MOLTEN FISSURES
    # -----------------------------------------------------------------------
    # Extend floor cleanly to r=0.905 tucked INSIDE the inner perimeter wall -> ZERO black seam gap!
    n_fl_rad = 44
    n_fl_rings = 14
    r_floor_max = 0.905
    fl_center = bm.verts.new((0.0, 0.0, _floor_elevation(0.0, 0.0)))
    fl_rings = []
    for ir in range(1, n_fl_rings + 1):
        rr = r_floor_max * (ir / float(n_fl_rings)) ** 0.92
        ring = []
        for ia in range(n_fl_rad):
            a = math.tau * ia / n_fl_rad
            x, y = rr * math.cos(a), rr * math.sin(a)
            z = _floor_elevation(x, y)
            ring.append(bm.verts.new((x, y, z)))
        fl_rings.append(ring)

    for ia in range(n_fl_rad):
        nia = (ia + 1) % n_fl_rad
        f = bm.faces.new([fl_center, fl_rings[0][ia], fl_rings[0][nia]])
        f.material_index = MAT_FLOOR
        f.smooth = True
        for lp in f.loops:
            p = lp.vert.co
            lp[uv_layer].uv = (p.x * 1.1 + 0.5, p.y * 1.1 + 0.5)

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
                lp[uv_layer].uv = (p.x * 1.1 + 0.5, p.y * 1.1 + 0.5)

    # Sculpted Concentric Broken Sundari Street Terrace Retaining Walls & Radial Causeway Plinths
    # Breaks up bare foreground floor into authentic stepped capital city urban blocks!
    rng_st = random.Random(16655)
    for r_curb, n_seg_c in ((0.44, 18), (0.66, 24)):
        for ci in range(n_seg_c):
            if rng_st.random() < 0.34:
                continue  # Blast-obliterated gaps!
            a0 = math.tau * ci / n_seg_c
            a1 = math.tau * (ci + 0.78) / n_seg_c
            am = 0.5 * (a0 + a1)
            cx_c = r_curb * math.cos(am)
            cy_c = r_curb * math.sin(am)
            if math.hypot(cx_c - 0.14, cy_c + 0.18) < 0.17:
                continue
            arc_l = r_curb * (a1 - a0)
            cz_c = _floor_elevation(cx_c, cy_c)
            m_c = Matrix.Translation((cx_c, cy_c, cz_c + 0.008)) @ Matrix.Rotation(am + math.pi * 0.5, 4, "Z")
            bm_add_bevel_box(
                bm, uv_layer, m_c, arc_l, 0.028, rng_st.uniform(0.018, 0.032),
                bevel_amt=0.003, mat_idx=MAT_ARMOR, uv_scale=(4.0, 4.0)
            )

    # Fallen broken geodesic dome rib truss chunks lying across the foreground crater floor!
    fallen_ribs = [
        ((-0.34, -0.52, 0.030), (-0.06, -0.58, 0.044)),
        ((0.26, -0.56, 0.032), (0.50, -0.42, 0.048)),
        ((-0.14, -0.32, 0.024), (0.04, -0.44, 0.036)),
        ((0.44, -0.10, 0.036), (0.64, -0.18, 0.052)),
    ]
    for fp0, fp1 in fallen_ribs:
        p0v = Vector(fp0)
        p1v = Vector(fp1)
        bm_add_beam(bm, uv_layer, p0v, p1v, 0.016, 0.014, mat_idx=MAT_STEEL, twist_deg=12.0)
        bm_add_beam(bm, uv_layer, p0v + Vector((0, 0.032, 0.008)), p1v + Vector((0, 0.028, -0.006)), 0.012, 0.012, mat_idx=MAT_STEEL)
        bm_add_beam(bm, uv_layer, p0v.lerp(p1v, 0.35), p0v.lerp(p1v, 0.65) + Vector((0, 0.030, 0.004)), 0.008, 0.008, mat_idx=MAT_STEEL)

    # 4 Subtle Recessed Molten Bombardment Fissure Ribbons deep inside the crater basin!
    fissure_specs = [
        [(-0.08, -0.04), (0.04, -0.14), (0.16, -0.19), (0.28, -0.26), (0.40, -0.22)],
        [(0.06, -0.16), (0.15, -0.05), (0.26, 0.04), (0.35, 0.14)],
        [(-0.24, -0.18), (-0.14, -0.26), (-0.02, -0.34), (0.12, -0.40)],
        [(-0.32, 0.12), (-0.20, 0.02), (-0.08, -0.05)],
    ]
    for f_pts in fissure_specs:
        dense = []
        for idx_p in range(len(f_pts) - 1):
            p0 = Vector((f_pts[idx_p][0], f_pts[idx_p][1], 0.0))
            p1 = Vector((f_pts[idx_p + 1][0], f_pts[idx_p + 1][1], 0.0))
            for sub in range(4):
                dense.append(p0.lerp(p1, sub / 4.0))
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
            taper = math.sin(math.pi * k / float(len(dense) - 1)) ** 0.55
            w_out = (0.024 + 0.010 * math.sin(k * 1.7)) * max(0.25, taper)
            w_in = w_out * 0.36
            z0 = _floor_elevation(q.x, q.y)
            p_ol = q - side * w_out
            p_il = q - side * w_in
            p_ir = q + side * w_in
            p_or = q + side * w_out
            row = [
                bm.verts.new((p_ol.x, p_ol.y, z0 - 0.002)),
                bm.verts.new((p_il.x, p_il.y, z0 + 0.0055 * taper)),
                bm.verts.new((q.x, q.y, z0 + 0.0022 * taper)),
                bm.verts.new((p_ir.x, p_ir.y, z0 + 0.0055 * taper)),
                bm.verts.new((p_or.x, p_or.y, z0 - 0.002)),
            ]
            rows.append(row)

        u_cols = [0.05, 0.34, 0.50, 0.66, 0.95]
        for k in range(len(rows) - 1):
            v0 = arcs[k] * 4.5
            v1 = arcs[k + 1] * 4.5
            for c in range(4):
                f = bm.faces.new([rows[k][c], rows[k][c + 1], rows[k + 1][c + 1], rows[k + 1][c]])
                f.material_index = MAT_SLAG
                f.smooth = False
                f.loops[0][uv_layer].uv = (u_cols[c], v0)
                f.loops[1][uv_layer].uv = (u_cols[c + 1], v0)
                f.loops[2][uv_layer].uv = (u_cols[c + 1], v1)
                f.loops[3][uv_layer].uv = (u_cols[c], v1)

    # -----------------------------------------------------------------------
    # 5. RUINED SUNDARI CUBIST CITY INSIDE THE DOME (56 Sculpted Diverse Buildings!)
    # -----------------------------------------------------------------------
    def build_sundari_tower(cx, cy, footprint_w, footprint_d, total_h, rot_z, archetype, seed):
        rng_t = random.Random(seed)
        gz = _floor_elevation(cx, cy) - 0.012  # Sink solidly into glassed floor -> zero floating!
        rot_m = Matrix.Rotation(rot_z, 4, "Z")

        if archetype == "gutted_shell":
            # SIGNATURE FILM RUIN: Multi-tiered Mandalorian skyscraper whose top stories are blasted
            # hollow, leaving jagged L-shaped / U-shaped standing outer walls + protruding floor decks!
            h1 = total_h * 0.54
            h_wall = total_h * 0.46
            m1 = Matrix.Translation((cx, cy, gz)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, m1, footprint_w, footprint_d, footprint_w * 0.94, footprint_d * 0.94,
                h1, shear_dx=rng_t.uniform(-0.008, 0.008), bevel_amt=0.003,
                mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR, uv_scale=(3.6, 4.2), uv_off=(seed * 0.13, 0.0),
                chamfer_ratio=0.82,
            )
            # Protruding cantilevered broken floor deck slab at blast level
            m_deck = Matrix.Translation((cx, cy, gz + h1 - 0.003)) @ rot_m
            bm_add_bevel_box(
                bm, uv_layer, m_deck, footprint_w * 1.02, footprint_d * 1.00, 0.010,
                bevel_amt=0.002, mat_idx=MAT_ARMOR, uv_scale=(4.0, 4.0)
            )
            # 2 Standing jagged shattered outer facade walls framing a gutted open upper story!
            wall_t = max(0.014, footprint_w * 0.18)
            off_w1 = rot_m @ Vector((0.0, footprint_d * 0.38, 0.0))
            mw1 = Matrix.Translation((cx + off_w1.x, cy + off_w1.y, gz + h1 - 0.006)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, mw1, footprint_w * 0.90, wall_t, footprint_w * 0.72, wall_t * 0.85,
                h_wall, shear_dx=rng_t.uniform(0.022, 0.042) * rng_t.choice([-1.0, 1.0]),
                jagged_seed=seed + 11, bevel_amt=0.002, mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR,
                uv_scale=(3.8, 4.4), uv_off=(seed * 0.21, 0.3), chamfer_ratio=0.90,
            )
            off_w2 = rot_m @ Vector((-footprint_w * 0.38, 0.0, 0.0))
            mw2 = Matrix.Translation((cx + off_w2.x, cy + off_w2.y, gz + h1 - 0.006)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, mw2, wall_t, footprint_d * 0.82, wall_t * 0.85, footprint_d * 0.62,
                h_wall * rng_t.uniform(0.65, 0.92), shear_dy=rng_t.uniform(-0.032, 0.032),
                jagged_seed=seed + 23, bevel_amt=0.002, mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR,
                uv_scale=(3.8, 4.4), uv_off=(seed * 0.31, 0.1), chamfer_ratio=0.90,
            )
            # Exposed broken interior floor girder slab jutting mid-height inside gutted shell!
            off_fl = rot_m @ Vector((-footprint_w * 0.14, footprint_d * 0.14, 0.0))
            m_fl = Matrix.Translation((cx + off_fl.x, cy + off_fl.y, gz + h1 + h_wall * 0.42)) @ rot_m
            bm_add_bevel_box(
                bm, uv_layer, m_fl, footprint_w * 0.56, footprint_d * 0.52, 0.008,
                bevel_amt=0.0015, mat_idx=MAT_ARMOR, uv_scale=(4.0, 4.0)
            )
            # Bent protruding structural column girders in gutted corner
            for k in range(2):
                p0 = Vector((cx, cy, gz + h1)) + (rot_m @ Vector((rng_t.uniform(-0.28, 0.28) * footprint_w, rng_t.uniform(-0.28, 0.28) * footprint_d, 0.0)))
                bm_add_bent_girder(
                    bm, uv_layer, p0,
                    [Vector((0, 0, h_wall * 0.55)), Vector((rng_t.uniform(-0.025, 0.025), rng_t.uniform(-0.025, 0.025), h_wall * 0.35))],
                    0.007, 0.007, mat_idx=MAT_STEEL
                )

        elif archetype == "citadel_spire":
            # Broad dark stepped Mandalorian brutalist citadel (matches big dark tower right-of-center in photo!)
            h1 = total_h * 0.40
            h2 = total_h * 0.36
            h3 = total_h * 0.26
            m1 = Matrix.Translation((cx, cy, gz)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, m1, footprint_w, footprint_d, footprint_w * 0.90, footprint_d * 0.90,
                h1, bevel_amt=0.003, mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR,
                uv_scale=(3.5, 4.0), uv_off=(seed * 0.13, 0.0), chamfer_ratio=0.76,
            )
            m_deck = Matrix.Translation((cx, cy, gz + h1 - 0.004)) @ rot_m
            bm_add_bevel_box(
                bm, uv_layer, m_deck, footprint_w * 0.96, footprint_d * 0.96, 0.011,
                bevel_amt=0.002, mat_idx=MAT_ARMOR, uv_scale=(4.5, 4.5)
            )
            m2 = Matrix.Translation((cx, cy, gz + h1)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, m2, footprint_w * 0.78, footprint_d * 0.78, footprint_w * 0.68, footprint_d * 0.68,
                h2, shear_dx=rng_t.uniform(-0.010, 0.010), bevel_amt=0.0025,
                mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR, uv_scale=(4.0, 4.4), uv_off=(seed * 0.19, 0.25),
                chamfer_ratio=0.78,
            )
            m3 = Matrix.Translation((cx, cy, gz + h1 + h2 - 0.008)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, m3, footprint_w * 0.62, footprint_d * 0.60, footprint_w * 0.42, footprint_d * 0.40,
                h3, shear_dx=rng_t.uniform(-0.024, 0.024), shear_dy=rng_t.uniform(-0.018, 0.018),
                jagged_seed=seed + 5, bevel_amt=0.002, mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR,
                uv_scale=(4.2, 4.6), uv_off=(seed * 0.31, 0.5), chamfer_ratio=0.74,
            )
            for sgn in (-1.0, 1.0):
                off_v = rot_m @ Vector((sgn * footprint_w * 0.44, 0.0, 0.0))
                mf = Matrix.Translation((cx + off_v.x, cy + off_v.y, gz)) @ rot_m
                bm_add_sheared_tower_tier(
                    bm, uv_layer, mf, footprint_w * 0.22, footprint_d * 0.36, footprint_w * 0.12, footprint_d * 0.20,
                    total_h * 0.66, shear_dx=-sgn * 0.014, bevel_amt=0.002,
                    mat_idx=MAT_ARMOR, roof_mat_idx=MAT_ARMOR, uv_scale=(4.5, 5.0),
                )

        elif archetype == "cubist_block":
            # Stepped Mandalorian brutalist Cubist palace ruin with twin offset wings!
            h1 = total_h * 0.56
            h2 = total_h * 0.46
            m1 = Matrix.Translation((cx, cy, gz)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, m1, footprint_w, footprint_d, footprint_w * 0.96, footprint_d * 0.96,
                h1, shear_dx=rng_t.uniform(-0.008, 0.008), bevel_amt=0.003,
                mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR, uv_scale=(3.6, 4.2), uv_off=(seed * 0.11, 0.1),
                chamfer_ratio=0.84,
            )
            m_slab = Matrix.Translation((cx, cy, gz + h1 * 0.96)) @ rot_m
            bm_add_bevel_box(
                bm, uv_layer, m_slab, footprint_w * 1.04, footprint_d * 1.02, 0.010,
                bevel_amt=0.002, mat_idx=MAT_ARMOR, uv_scale=(4.5, 4.5)
            )
            off2 = rot_m @ Vector((rng_t.uniform(-0.18, 0.18) * footprint_w, rng_t.uniform(-0.14, 0.14) * footprint_d, 0.0))
            m2 = Matrix.Translation((cx + off2.x, cy + off2.y, gz + h1 - 0.005)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, m2, footprint_w * 0.66, footprint_d * 0.72, footprint_w * 0.60, footprint_d * 0.66,
                h2, shear_dx=rng_t.uniform(-0.026, 0.026), shear_dy=rng_t.uniform(-0.020, 0.020),
                jagged_seed=seed + 13, bevel_amt=0.0025, mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR,
                uv_scale=(4.0, 4.4), uv_off=(seed * 0.23, 0.4), chamfer_ratio=0.86,
            )
            # Heavy vertical corner armor spine column
            off_c = rot_m @ Vector((footprint_w * 0.44, -footprint_d * 0.36, 0.0))
            mc = Matrix.Translation((cx + off_c.x, cy + off_c.y, gz)) @ rot_m
            bm_add_bevel_box(
                bm, uv_layer, mc @ Matrix.Translation((0, 0, h1 * 0.5)), 0.018, 0.018, h1 * 1.04,
                bevel_amt=0.002, mat_idx=MAT_ARMOR, uv_scale=(5.0, 5.0)
            )

        elif archetype == "needle_spire":
            # Tall slender dark needle tower (kept to iconic accents like the right-hand spire in photo!)
            h1 = total_h * 0.24
            h2 = total_h * 0.76
            m1 = Matrix.Translation((cx, cy, gz)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, m1, footprint_w * 1.30, footprint_d * 1.30, footprint_w * 0.90, footprint_d * 0.90,
                h1, bevel_amt=0.0025, mat_idx=MAT_ARMOR, roof_mat_idx=MAT_ARMOR, uv_scale=(4.5, 4.5)
            )
            m2 = Matrix.Translation((cx, cy, gz + h1 - 0.005)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, m2, footprint_w * 0.74, footprint_d * 0.74, footprint_w * 0.54, footprint_d * 0.54,
                h2, shear_dx=rng_t.uniform(-0.014, 0.014), shear_dy=rng_t.uniform(-0.012, 0.012),
                jagged_seed=seed + 29, bevel_amt=0.002, mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR,
                uv_scale=(4.6, 5.2), uv_off=(seed * 0.27, 0.2), chamfer_ratio=0.76,
            )
            m_col = Matrix.Translation((cx, cy, gz + total_h * 0.56)) @ rot_m
            bm_add_bevel_box(
                bm, uv_layer, m_col, footprint_w * 0.92, footprint_d * 0.92, 0.009,
                bevel_amt=0.002, mat_idx=MAT_ARMOR, uv_scale=(5.0, 5.0)
            )

        elif archetype == "collapsed_chunk":
            tilt_x = rng_t.uniform(0.32, 0.68) * rng_t.choice([-1.0, 1.0])
            tilt_y = rng_t.uniform(-0.32, 0.32)
            m_tilt = Matrix.Translation((cx, cy, gz - 0.010)) @ rot_m @ Euler((tilt_x, tilt_y, 0.0), "XYZ").to_matrix().to_4x4()
            bm_add_sheared_tower_tier(
                bm, uv_layer, m_tilt, footprint_w, footprint_d, footprint_w * 0.88, footprint_d * 0.88,
                total_h, shear_dx=rng_t.uniform(-0.022, 0.022), jagged_seed=seed + 41,
                bevel_amt=0.0025, mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR,
                uv_scale=(3.8, 4.4), uv_off=(seed * 0.37, 0.0), chamfer_ratio=0.84,
            )

        else:  # "terrace_ruin"
            m1 = Matrix.Translation((cx, cy, gz)) @ rot_m
            bm_add_sheared_tower_tier(
                bm, uv_layer, m1, footprint_w, footprint_d, footprint_w * 0.94, footprint_d * 0.94,
                total_h, shear_dx=rng_t.uniform(-0.018, 0.018), shear_dy=rng_t.uniform(-0.016, 0.016),
                jagged_seed=seed + 7, bevel_amt=0.0025, mat_idx=MAT_RUINS, roof_mat_idx=MAT_ARMOR,
                uv_scale=(3.6, 4.2), uv_off=(seed * 0.17, 0.3), chamfer_ratio=0.84,
            )

    # Curated hero buildings matching uploaded_media_1797746780871.jpg silhouette FIRST!
    hero_buildings = [
        # Broad dark stepped citadel right-of-center (exact hero silhouette in reference!)
        (0.28, -0.14, 0.135, 0.125, 0.365, 0.35, "citadel_spire"),
        # Iconic tall dark slender spire on right horizon (exact tall thin tower in photo!)
        (0.55, 0.18, 0.064, 0.060, 0.430, 0.80, "needle_spire"),
        # Gutted hollow-top central citadel right under the Hero Broken Arch!
        (-0.08, 0.05, 0.145, 0.132, 0.335, 0.25, "gutted_shell"),
        # Rear-center gutted skyscraper catching bright overcast horizon rim!
        (0.18, 0.36, 0.138, 0.122, 0.345, 1.15, "gutted_shell"),
        # Heavy dark brutalist citadel tucked under left-rear dome carapace
        (-0.46, 0.28, 0.138, 0.126, 0.340, 0.60, "citadel_spire"),
        # Mid-right gutted tower shell framing right breach
        (0.47, -0.25, 0.115, 0.105, 0.275, 0.45, "gutted_shell"),
        # Rear-left broad stepped palace ruin
        (-0.36, 0.48, 0.125, 0.112, 0.315, 1.35, "cubist_block"),
        # Slender broken mid-foreground spire near crater rim
        (0.04, -0.37, 0.060, 0.058, 0.235, 0.22, "needle_spire"),
        # Front-left heavy gutted armored fortress block
        (-0.56, -0.24, 0.142, 0.126, 0.275, 0.95, "gutted_shell"),
        # Right-rear broad stepped bastion
        (0.42, 0.44, 0.128, 0.115, 0.290, 0.50, "cubist_block"),
        # Rear-center slender skyline needle
        (-0.05, 0.57, 0.064, 0.060, 0.360, 0.40, "needle_spire"),
        # Left-of-center gutted skyscraper block
        (-0.28, -0.06, 0.115, 0.105, 0.290, 1.05, "gutted_shell"),
        # Foreground-left broad stepped low palace ruin (anchors foreground urban density!)
        (-0.38, -0.50, 0.135, 0.115, 0.145, 0.65, "cubist_block"),
        # Foreground-right low gutted terrace block
        (0.32, -0.52, 0.125, 0.108, 0.135, 1.20, "gutted_shell"),
    ]

    placed_xy = []
    b_idx = 0
    for (bx, by, bw, bd, bh, brot, barch) in hero_buildings:
        build_sundari_tower(bx, by, bw, bd, bh, brot, barch, seed=3000 + b_idx * 19)
        placed_xy.append((bx, by, max(bw, bd) * 0.64))
        b_idx += 1

    # Procedural Sundari Concentric Urban Districts (44 more sculpted buildings -> 58 total!)
    rng_city = random.Random(16609)
    ring_specs = [
        (0.18, 0.38, 10, (0.10, 0.22), (0.075, 0.118), ["cubist_block", "gutted_shell", "terrace_ruin", "collapsed_chunk"]),
        (0.39, 0.62, 18, (0.11, 0.27), (0.080, 0.128), ["cubist_block", "gutted_shell", "citadel_spire", "collapsed_chunk", "terrace_ruin"]),
        (0.63, 0.79, 18, (0.07, 0.19), (0.075, 0.122), ["terrace_ruin", "cubist_block", "collapsed_chunk", "gutted_shell"]),
    ]
    for (r_lo, r_hi, target_n, h_rng, w_rng, archs) in ring_specs:
        attempts = 0
        made = 0
        while made < target_n and attempts < 340:
            attempts += 1
            ang = rng_city.uniform(0.0, math.tau)
            rr = rng_city.uniform(r_lo, r_hi)
            x = rr * math.cos(ang)
            y = rr * math.sin(ang)
            if math.hypot(x - 0.14, y + 0.18) < 0.15:
                continue
            w = rng_city.uniform(w_rng[0], w_rng[1])
            d = w * rng_city.uniform(0.75, 1.12)
            rad_need = max(w, d) * 0.64
            if any(math.hypot(x - px, y - py) < (rad_need + pr) for (px, py, pr) in placed_xy):
                continue
            arch = rng_city.choice(archs)
            h = rng_city.uniform(h_rng[0], h_rng[1])
            if arch == "collapsed_chunk":
                h *= 0.78
            elif arch == "terrace_ruin":
                h *= 0.62
            a_deg = math.degrees(ang) % 360.0
            if 84.0 <= a_deg <= 236.0 and rr > 0.56:
                shell_p = _dome_shell_max_phi(a_deg)
                if shell_p > 0.20:
                    h = min(h, 0.14 + (0.85 - rr) * 0.75)
            rot_z = ang + rng_city.choice([0.0, math.pi * 0.25, math.pi * 0.5])
            build_sundari_tower(x, y, w, d, h, rot_z, arch, seed=4000 + b_idx * 23)
            placed_xy.append((x, y, rad_need * 0.82))
            b_idx += 1
            made += 1

    print("Mandalore Sundari city buildings built: %d" % b_idx)

    # Broken skybridge spans jutting between mid-city towers
    bridge_pairs = [
        ((-0.08, 0.05, 0.15), (0.05, -0.02, 0.132)),
        ((0.28, -0.14, 0.16), (0.40, -0.19, 0.138)),
        ((-0.46, 0.28, 0.15), (-0.34, 0.20, 0.145)),
        ((0.18, 0.36, 0.17), (0.30, 0.40, 0.155)),
        ((-0.28, -0.06, 0.13), (-0.17, -0.13, 0.105)),
        ((-0.38, -0.50, 0.085), (-0.24, -0.44, 0.068)),
    ]
    for p0, p1 in bridge_pairs:
        bm_add_beam(bm, uv_layer, p0, p1, 0.022, 0.012, mat_idx=MAT_STEEL, twist_deg=6.0)
        bm_add_beam(bm, uv_layer, (p0[0], p0[1], p0[2] - 0.03), (p1[0], p1[1], p1[2] - 0.01), 0.008, 0.008, mat_idx=MAT_STEEL)

    # 34 Sculpted Angular Charred Rubble Piles (MAT_FLOOR / MAT_ARMOR -- NEVER window textures!!)
    rng_rub = random.Random(16642)
    for ri in range(34):
        ang = rng_rub.uniform(0.0, math.tau)
        if ri < 14:
            rr = rng_rub.uniform(0.73, 0.88)
        elif ri < 26:
            rr = rng_rub.uniform(0.24, 0.68)
        else:
            rr = rng_rub.uniform(0.94, 1.01)
        cx = rr * math.cos(ang)
        cy = rr * math.sin(ang)
        cz = _floor_elevation(cx, cy) - 0.005 if rr < 0.86 else 0.001
        rx = rng_rub.uniform(0.048, 0.112)
        ry = rng_rub.uniform(0.042, 0.100)
        rz = rng_rub.uniform(0.022, 0.056)
        r_mat = MAT_FLOOR if (ri % 3 != 0) else MAT_ARMOR
        bm_add_rubble_mound(bm, uv_layer, (cx, cy, cz), rx, ry, rz, seed=7000 + ri * 37, mat_idx=r_mat, floor_clamp_z=-0.012)

    # Clean foundation grounding clamp: foundation skirt sits flush slightly below Y=0 (-0.014)
    for v in bm.verts:
        if v.co.z < -0.014:
            v.co.z = -0.014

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
    configure_cycles_render(res_x=1280, res_y=720, samples=44)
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
    cam_o.location = Vector((0.76, -2.30, 0.72))
    look_at(cam_o, (-0.02, 0.02, 0.25))
    scene.camera = cam_o
    temp_objs.append(cam_o)

    out1 = os.path.join(RENDER_DIR, "mandalore_dome_ref_angle.png")
    scene.render.filepath = out1
    bpy.ops.render.render(write_still=True)
    print("Rendered Mandalore Ref Angle:", out1)

    cam_d.lens = 36.0
    cam_o.location = Vector((1.18, -1.06, 0.42))
    look_at(cam_o, (-0.16, 0.14, 0.25))
    out2 = os.path.join(RENDER_DIR, "mandalore_dome_breach_closeup.png")
    scene.render.filepath = out2
    bpy.ops.render.render(write_still=True)
    print("Rendered Mandalore Breach Closeup:", out2)

    for to in temp_objs:
        bpy.data.objects.remove(to, do_unlink=True)


def build_asset_mandalore():
    t0 = time.time()
    clear_scene()
    tex = generate_mandalore_textures()
    mats = [
        build_pbr_material("MandoDomeArmor", tex["armor"], emit_strength=0.0, normal_strength=1.15),
        build_pbr_material("MandoDomeSteel", tex["steel"], emit_strength=0.0, normal_strength=1.18),
        build_pbr_material("MandoRuins", tex["ruins"], emit_strength=2.5, normal_strength=1.20),
        build_pbr_material("MandoGlassedFloor", tex["floor"], emit_strength=1.5, normal_strength=1.15),
        build_pbr_material("MandoMoltenSlag", tex["slag"], emit_strength=3.4, normal_strength=1.15),
    ]
    obj = build_mandalore_sundari_dome_mesh(mats)

    verts, tris = count_mesh_stats([obj])
    aabb = compute_godot_aabb([obj])
    print(
        "Mandalore Godot AABB: X=[%.3f, %.3f] (%.3f) | Y=[%.3f, %.3f] (%.3f) | Z=[%.3f, %.3f] (%.3f)"
        % (aabb[0], aabb[1], aabb[1] - aabb[0], aabb[2], aabb[3], aabb[3] - aabb[2], aabb[4], aabb[5], aabb[5] - aabb[4])
    )
    print("Mandalore mesh stats: verts=%d | tris=%d | mats=%d" % (verts, tris, len(obj.data.materials)))

    render_mandalore_audits(obj)

    out_glb = os.path.join(ENV_DIR, "mandalore_sundari_dome.glb")
    export_glb(out_glb, [obj], image_quality=86)
    sz_mb = os.path.getsize(out_glb) / (1024.0 * 1024.0)
    print(
        "EXPORTED MANDALORE: %s | %.2f MB | verts=%d | tris=%d | %.1fs"
        % (out_glb, sz_mb, verts, tris, time.time() - t0)
    )
    assert 24000 <= tris <= 38000, "Mandalore tris outside 24000-38000 budget: %d" % tris


# ===========================================================================
# ASSET 2: JAKKU HALF-BURIED STAR DESTROYER HULL RIBS & ENGINE BELLS
# ===========================================================================
def generate_jakku_textures():
    t0 = time.time()
    W, H = 2048, 2048
    uu, vv = make_uv_grid(W, H)
    paths = {}

    # -----------------------------------------------------------------------
    # 1. JakkuHullArmor (Bold Iconic Imperial KDY Wedge Hull Plates + Sand Crevices + Rust)
    # -----------------------------------------------------------------------
    # Larger, sleeker, iconic Imperial Star Destroyer armored hull plates (6x8 primary + 12x16 secondary!)
    c1x = np.floor(uu * 6).astype(np.int32)
    c1y = np.floor(vv * 8).astype(np.int32)
    f1x = uu * 6 - c1x
    f1y = vv * 8 - c1y
    h1 = hash2(c1x, c1y, 23)

    stg = uu + hash2(c1y, c1y, 59) * (0.5 / 6.0)
    c2x = np.floor(stg * 12).astype(np.int32)
    c2y = np.floor(vv * 16).astype(np.int32)
    f2x = stg * 12 - c2x
    f2y = vv * 16 - c2y
    h2 = hash2(c2x, c2y, 89)

    s1 = np.minimum(np.minimum(f1x, 1.0 - f1x), np.minimum(f1y, 1.0 - f1y))
    s2 = np.minimum(np.minimum(f2x, 1.0 - f2x), np.minimum(f2y, 1.0 - f2y))
    g1 = np.clip((s1 - 0.012) / 0.022, 0.0, 1.0)
    g2 = np.clip((s2 - 0.010) / 0.020, 0.0, 1.0)
    plate = 0.62 * g1 + 0.38 * g2

    # Service hatch recesses on ~18% of panels
    hatch = (h2 > 0.82).astype(np.float32) * np.clip((s2 - 0.16) / 0.05, 0.0, 1.0)
    rx = np.abs(((uu * 72.0) % 1.0) - 0.5)
    ry = np.abs(np.minimum(f1y, 1.0 - f1y) - 0.055)
    riv = np.clip(1.0 - np.hypot(rx, ry * 4.0) * 4.5, 0.0, 1.0)

    sand_n = fbm2_tile(uu, vv, 8, 8, octaves=4, salt=613)
    rust_n = fbm2_tile(uu, vv, 14, 6, octaves=4, salt=647)
    scorch_n = fbm2_tile(uu, vv, 7, 10, octaves=4, salt=683)
    grit = fbm2_tile(uu, vv, 48, 48, octaves=3, salt=719)

    crevice = 1.0 - plate
    sand_mask = np.clip(crevice * 0.90 + np.clip((sand_n - 0.46) * 2.2, 0.0, 1.0) * 0.55, 0.0, 0.92)
    rust_mask = np.clip((rust_n - 0.56) * 2.8, 0.0, 1.0) * (1.0 - 0.48 * sand_mask)
    scorch_mask = np.clip((scorch_n - 0.56) * 2.6, 0.0, 1.0)

    base = 0.48 + 0.12 * h1 + 0.08 * h2 + 0.05 * grit - 0.08 * hatch
    r_c = base * 0.99
    g_c = base * 0.97
    b_c = base * 0.94

    r_c = r_c * (1.0 - 0.44 * rust_mask) + 0.40 * rust_mask
    g_c = g_c * (1.0 - 0.68 * rust_mask) + 0.19 * rust_mask
    b_c = b_c * (1.0 - 0.82 * rust_mask) + 0.09 * rust_mask

    r_c = r_c * (1.0 - 0.68 * scorch_mask) + 0.055 * scorch_mask
    g_c = g_c * (1.0 - 0.70 * scorch_mask) + 0.050 * scorch_mask
    b_c = b_c * (1.0 - 0.72 * scorch_mask) + 0.048 * scorch_mask

    # Golden Jakku sand settled inside panel seams & crevices
    r_c = r_c * (1.0 - sand_mask * 0.65) + 0.79 * (sand_mask * 0.65)
    g_c = g_c * (1.0 - sand_mask * 0.65) + 0.67 * (sand_mask * 0.65)
    b_c = b_c * (1.0 - sand_mask * 0.65) + 0.49 * (sand_mask * 0.65)

    ao = np.clip(0.56 + 0.44 * plate - 0.18 * hatch - 0.20 * scorch_mask, 0.22, 1.0)
    alb = np.stack([r_c * (0.80 + 0.20 * ao), g_c * (0.80 + 0.20 * ao), b_c * (0.80 + 0.20 * ao)], axis=-1)
    ht = 0.50 * plate + 0.14 * h1 + 0.10 * h2 + 0.16 * riv - 0.20 * hatch + 0.10 * grit - 0.10 * rust_mask
    rough = np.clip(0.48 + 0.38 * sand_mask + 0.28 * rust_mask + 0.22 * scorch_mask, 0.36, 0.94)
    metal = np.clip(0.66 - 0.58 * sand_mask - 0.42 * rust_mask - 0.30 * scorch_mask, 0.05, 0.80)

    p_hull = {
        "alb": os.path.join(TEX_DIR, "jakku_hull_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "jakku_hull_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "jakku_hull_orm.jpg"),
    }
    save_jpg(p_hull["alb"], np.clip(alb * 255.0, 0, 255).astype(np.uint8), quality=88)
    save_jpg(p_hull["nrm"], height_to_normal(ht, strength=7.8), quality=92, subsampling=0)
    save_jpg(p_hull["orm"], pack_orm(ao, rough, metal), quality=88)
    paths["hull"] = p_hull

    # -----------------------------------------------------------------------
    # 2. JakkuHullSteel (Dark Oxidized Structural I-Beam Ribs + Rust + Sand Dust)
    # -----------------------------------------------------------------------
    fl_v = (vv * 10.0) % 1.0
    stiff_u = (uu * 18.0) % 1.0
    flange = np.clip((np.minimum(fl_v, 1.0 - fl_v) - 0.06) / 0.05, 0.0, 1.0)
    stiff = np.clip((np.minimum(stiff_u, 1.0 - stiff_u) - 0.03) / 0.04, 0.0, 1.0)
    riv2_x = np.abs(((uu * 96.0) % 1.0) - 0.5)
    riv2_y = np.abs(np.minimum(fl_v, 1.0 - fl_v) - 0.12)
    riv2 = np.clip(1.0 - np.hypot(riv2_x, riv2_y * 3.5) * 4.5, 0.0, 1.0)

    ox_n = fbm2_tile(uu, vv, 12, 12, octaves=4, salt=757)
    dust_n = fbm2_tile(uu, vv, 10, 10, octaves=4, salt=797)
    wear_n = fbm2_tile(uu, vv, 40, 10, octaves=3, salt=829)

    ox_m = np.clip((ox_n - 0.46) * 2.6, 0.0, 1.0)
    du_m = np.clip((dust_n - 0.54) * 2.4, 0.0, 1.0)
    sh_m = np.clip((wear_n - 0.62) * 3.0, 0.0, 1.0)

    sv = 0.22 + 0.09 * flange + 0.06 * stiff + 0.14 * sh_m
    sr = sv * 1.02 * (1.0 - 0.44 * ox_m) + 0.36 * ox_m
    sg = sv * 0.99 * (1.0 - 0.62 * ox_m) + 0.18 * ox_m
    sb = sv * 0.95 * (1.0 - 0.78 * ox_m) + 0.09 * ox_m
    sr = sr * (1.0 - 0.55 * du_m) + 0.77 * (0.55 * du_m)
    sg = sg * (1.0 - 0.55 * du_m) + 0.65 * (0.55 * du_m)
    sb = sb * (1.0 - 0.55 * du_m) + 0.47 * (0.55 * du_m)

    s_ao = np.clip(0.54 + 0.32 * flange + 0.14 * stiff, 0.26, 1.0)
    s_alb = np.stack([sr * (0.78 + 0.22 * s_ao), sg * (0.78 + 0.22 * s_ao), sb * (0.78 + 0.22 * s_ao)], axis=-1)
    s_ht = 0.36 * flange + 0.24 * stiff + 0.22 * riv2 + 0.14 * wear_n - 0.10 * ox_m
    s_rough = np.clip(0.44 + 0.34 * ox_m + 0.38 * du_m - 0.16 * sh_m, 0.30, 0.92)
    s_metal = np.clip(0.82 - 0.44 * ox_m - 0.58 * du_m + 0.10 * sh_m, 0.12, 0.90)

    p_steel = {
        "alb": os.path.join(TEX_DIR, "jakku_steel_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "jakku_steel_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "jakku_steel_orm.jpg"),
    }
    save_jpg(p_steel["alb"], np.clip(s_alb * 255.0, 0, 255).astype(np.uint8), quality=88)
    save_jpg(p_steel["nrm"], height_to_normal(s_ht, strength=7.2), quality=92, subsampling=0)
    save_jpg(p_steel["orm"], pack_orm(s_ao, s_rough, s_metal), quality=88)
    paths["steel"] = p_steel

    # -----------------------------------------------------------------------
    # 3. JakkuEngineBell (Sleek Heat-Blued Brushed Titanium Thruster Bells - NO Checkerboard!)
    # -----------------------------------------------------------------------
    # Bold machined concentric rings (vv * 10) + fine axial brushed titanium grain (NO small grid!)
    ring_v = (vv * 10.0) % 1.0
    c_ring = np.clip((np.minimum(ring_v, 1.0 - ring_v) - 0.04) / 0.06, 0.0, 1.0)
    seam_u = (uu * 6.0) % 1.0
    c_seam = np.clip((np.minimum(seam_u, 1.0 - seam_u) - 0.015) / 0.025, 0.0, 1.0)
    brush = fbm2_tile(uu, vv, 8, 64, octaves=3, salt=853)

    pit_n = ridge2_tile(uu, vv, 18, 18, octaves=4, salt=863)
    soot_e = fbm2_tile(uu, vv, 8, 14, octaves=4, salt=907)
    dust_e = fbm2_tile(uu, vv, 12, 12, octaves=3, salt=941)

    throat_soot = np.clip((0.58 - vv) * 1.85 + (soot_e - 0.45) * 0.9, 0.0, 1.0)
    rim_dust = np.clip((vv - 0.48) * 1.35, 0.0, 1.0) * np.clip((dust_e - 0.46) * 2.3, 0.0, 1.0)
    heat_tint = np.clip(1.0 - np.abs(vv - 0.56) * 3.0, 0.0, 1.0) * (1.0 - rim_dust)

    ev = 0.22 + 0.07 * c_ring + 0.04 * c_seam + 0.05 * brush - 0.14 * throat_soot
    er = np.clip(ev * (1.04 + 0.18 * heat_tint) * (1.0 - 0.48 * rim_dust) + 0.76 * (0.48 * rim_dust), 0.025, 0.76)
    eg = np.clip(ev * (0.98 + 0.05 * heat_tint) * (1.0 - 0.48 * rim_dust) + 0.64 * (0.48 * rim_dust), 0.025, 0.70)
    eb = np.clip(ev * (1.02 + 0.14 * heat_tint) * (1.0 - 0.48 * rim_dust) + 0.47 * (0.48 * rim_dust), 0.030, 0.66)

    e_ao = np.clip(0.56 + 0.28 * c_ring + 0.16 * c_seam - 0.24 * throat_soot, 0.18, 1.0)
    e_alb = np.stack([er * (0.76 + 0.24 * e_ao), eg * (0.76 + 0.24 * e_ao), eb * (0.76 + 0.24 * e_ao)], axis=-1)
    e_ht = 0.36 * c_ring + 0.20 * c_seam + 0.14 * brush - 0.26 * np.clip(pit_n - 0.52, 0.0, 1.0) + 0.08 * soot_e
    e_rough = np.clip(0.38 + 0.38 * throat_soot + 0.42 * rim_dust + 0.08 * (1.0 - c_ring), 0.28, 0.94)
    e_metal = np.clip(0.86 - 0.42 * throat_soot - 0.64 * rim_dust, 0.10, 0.92)

    p_eng = {
        "alb": os.path.join(TEX_DIR, "jakku_engine_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "jakku_engine_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "jakku_engine_orm.jpg"),
    }
    save_jpg(p_eng["alb"], np.clip(e_alb * 255.0, 0, 255).astype(np.uint8), quality=88)
    save_jpg(p_eng["nrm"], height_to_normal(e_ht, strength=7.2), quality=92, subsampling=0)
    save_jpg(p_eng["orm"], pack_orm(e_ao, e_rough, e_metal), quality=88)
    paths["engine"] = p_eng

    # -----------------------------------------------------------------------
    # 4. JakkuSandDrift (Wind-Rippled Golden-Ochre Sand Matching tatooine_sand.jpg!)
    # -----------------------------------------------------------------------
    t_sand_path = os.path.join(TERRAIN_DIR, "tatooine_sand.jpg")
    t_sand_n_path = os.path.join(TERRAIN_DIR, "tatooine_sand_n.jpg")
    if os.path.exists(t_sand_path):
        base_sand = np.asarray(
            Image.open(t_sand_path).convert("RGB").resize((W, H), Image.BILINEAR), dtype=np.float32
        ) / 255.0
    else:
        n_s = fbm2_tile(uu, vv, 16, 16, octaves=5, salt=977)
        base_sand = np.stack([0.78 + 0.08 * n_s, 0.67 + 0.07 * n_s, 0.49 + 0.06 * n_s], axis=-1)

    warp = fbm2_tile(uu, vv, 6, 6, octaves=3, salt=1013) * 0.14
    rip_phase = (uu * 22.0 + vv * 12.0 + warp * 18.0) * math.tau
    ripple = 0.5 + 0.36 * np.sin(rip_phase) + 0.14 * np.sin(2.0 * rip_phase + 0.7)
    fine_grain = fbm2_tile(uu, vv, 64, 64, octaves=3, salt=1049)

    rip_mod = (0.94 + 0.11 * ripple + 0.04 * (fine_grain - 0.5))[..., None]
    sd_alb = np.clip(base_sand * rip_mod, 0.0, 1.0)
    sd_ao = np.clip(0.86 + 0.14 * ripple, 0.72, 1.0)

    rip_ht = 0.55 * ripple + 0.18 * fine_grain + 0.25 * fbm2_tile(uu, vv, 10, 10, octaves=3, salt=1087)
    rip_nrm_u8 = height_to_normal(rip_ht, strength=5.8)
    if os.path.exists(t_sand_n_path):
        tn = np.asarray(
            Image.open(t_sand_n_path).convert("RGB").resize((W, H), Image.BILINEAR), dtype=np.float32
        ) / 255.0 * 2.0 - 1.0
        rn = rip_nrm_u8.astype(np.float32) / 255.0 * 2.0 - 1.0
        bx = rn[..., 0] * 0.72 + tn[..., 0] * 0.55
        by = rn[..., 1] * 0.72 + tn[..., 1] * 0.55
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

    sd_rough = np.clip(0.88 + 0.07 * (1.0 - ripple) + 0.04 * (fine_grain - 0.5), 0.82, 0.96)
    sd_metal = np.zeros_like(sd_rough)

    p_sand = {
        "alb": os.path.join(TEX_DIR, "jakku_sand_alb.jpg"),
        "nrm": os.path.join(TEX_DIR, "jakku_sand_nrm.jpg"),
        "orm": os.path.join(TEX_DIR, "jakku_sand_orm.jpg"),
    }
    save_jpg(p_sand["alb"], np.clip(sd_alb * 255.0, 0, 255).astype(np.uint8), quality=88)
    save_jpg(p_sand["nrm"], sd_nrm_u8, quality=92, subsampling=0)
    save_jpg(p_sand["orm"], pack_orm(sd_ao, sd_rough, sd_metal), quality=88)
    paths["sand"] = p_sand

    print("Generated Jakku 2048px PBR textures in %.1fs" % (time.time() - t0))
    return paths


def _jakku_sand_height(x, y):
    """Organic wind-swept desert sand-drift mound rising high around BOTH the buried engine bells AND
    all 7 curved hull rib roots, tapering cleanly to exact z = 0.0 around its entire perimeter!"""
    nx = x / 0.495
    ny = y / 0.365
    ang = math.atan2(ny, nx)
    edge_warp = 1.0 + 0.06 * math.sin(ang * 3.0 + 0.4) + 0.035 * math.cos(ang * 5.0 - 0.9)
    r_ell = math.hypot(nx, ny) / edge_warp
    if r_ell >= 1.0:
        return 0.0

    env = (1.0 - r_ell * r_ell) ** 1.35

    # Primary heaped dune banking around rear-left engine bell cluster (-0.25, +0.04)
    d_eng = math.hypot((x + 0.24) / 0.24, (y - 0.03) / 0.23)
    mound_eng = 0.148 * math.exp(-d_eng * d_eng)

    # Tall sweeping sand-drift apron banking up HIGH against the front-side & interior rib roots!
    d_rib = math.hypot((x - 0.10) / 0.36, (y + 0.08) / 0.24)
    mound_rib = 0.105 * math.exp(-d_rib * d_rib)

    # Crescent wind-drift ridge hugging the foreground rib base line (y ~ -0.18, x in [-0.15, 0.38])!
    d_front = math.hypot((x - 0.12) / 0.34, (y + 0.20) / 0.12)
    mound_front = 0.072 * math.exp(-d_front * d_front)

    # Sculpted macro wind ripples
    rip = 0.0055 * math.sin(x * 36.0 + y * 20.0 + 0.8 * math.sin(y * 9.0))
    return max(0.0, (mound_eng + mound_rib + mound_front + rip) * env)


def build_jakku_engine_bell(bm, uv_layer, mat4, r_exit, length, segs=34, dent_seed=0, mat_eng=2, mat_steel=1):
    """Film-reference KDY Destroyer-I sublight ion thruster bell:
    - Thick stepped armored shroud, external radial stiffening ribs, hydraulic collar actuators
    - Heavy dented beveled thrust nozzle rim
    - Deep recessed hollow thruster throat with 20 radial cooling vanes, twin baffle rings & injector cone!"""
    outer_prof = [
        (0.00 * length, r_exit * 0.72, 0.00),
        (0.18 * length, r_exit * 0.80, 0.20),
        (0.22 * length, r_exit * 0.90, 0.26),
        (0.38 * length, r_exit * 0.90, 0.42),
        (0.42 * length, r_exit * 0.84, 0.48),
        (0.60 * length, r_exit * 0.91, 0.66),
        (0.76 * length, r_exit * 0.97, 0.82),
        (0.95 * length, r_exit * 1.03, 0.96),
        (1.00 * length, r_exit * 1.00, 1.00),
        (1.00 * length, r_exit * 0.88, 0.92),
        (0.93 * length, r_exit * 0.83, 0.82),
        (0.55 * length, r_exit * 0.63, 0.45),
        (0.16 * length, r_exit * 0.40, 0.14),
    ]

    rings = []
    for pi, (zl, rl, v_coord) in enumerate(outer_prof):
        ring = []
        for si in range(segs):
            a = math.tau * si / segs
            dent = 1.0
            if dent_seed and pi in (7, 8, 9, 10):
                da = abs(((a - 1.1 + math.pi) % math.tau) - math.pi)
                if da < 0.48:
                    dent = 1.0 - 0.095 * math.cos(da / 0.48 * math.pi * 0.5)
            p_loc = Vector((rl * dent * math.cos(a), rl * dent * math.sin(a), zl))
            ring.append(bm.verts.new(mat4 @ p_loc))
        rings.append((ring, v_coord))

    for pi in range(len(rings) - 1):
        r0, v0 = rings[pi]
        r1, v1 = rings[pi + 1]
        is_rim_bevel = pi in (2, 4, 8, 9)
        for si in range(segs):
            nsi = (si + 1) % segs
            f = bm.faces.new([r0[si], r0[nsi], r1[nsi], r1[si]])
            f.material_index = mat_eng
            f.smooth = not is_rim_bevel
            u0 = 2.0 * si / segs
            u1 = 2.0 * (si + 1) / segs
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)

    inner_ring = rings[-1][0]
    f_back = bm.faces.new(list(reversed(inner_ring)))
    f_back.material_index = mat_eng
    f_back.smooth = False
    for lp in f_back.loops:
        lp[uv_layer].uv = (0.5, 0.05)

    # Central charred ion injector cone with stepped plasma diffuser collar!
    inj_segs = 18
    inj_prof = [
        (0.16 * length, r_exit * 0.36),
        (0.32 * length, r_exit * 0.30),
        (0.38 * length, r_exit * 0.34),
        (0.56 * length, r_exit * 0.18),
        (0.66 * length, r_exit * 0.06),
    ]
    inj_rings = []
    for zl, rl in inj_prof:
        inj_rings.append([
            bm.verts.new(mat4 @ Vector((rl * math.cos(math.tau * s / inj_segs), rl * math.sin(math.tau * s / inj_segs), zl)))
            for s in range(inj_segs)
        ])
    for pi in range(len(inj_rings) - 1):
        for s in range(inj_segs):
            ns = (s + 1) % inj_segs
            f = bm.faces.new([inj_rings[pi][s], inj_rings[pi][ns], inj_rings[pi + 1][ns], inj_rings[pi + 1][s]])
            f.material_index = mat_steel
            f.smooth = True
            for li, lp in enumerate(f.loops):
                lp[uv_layer].uv = (s * 0.15 + (li & 1) * 0.15, pi * 0.22)
    f_tip = bm.faces.new(inj_rings[-1])
    f_tip.material_index = mat_steel
    f_tip.smooth = False
    for lp in f_tip.loops:
        lp[uv_layer].uv = (0.5, 0.5)

    # 20 Recessed Internal Radial Cooling Vanes inside thruster nozzle!
    n_vanes = 20
    for vi in range(n_vanes):
        a = math.tau * vi / n_vanes
        rm = mat4 @ Matrix.Rotation(a, 4, "Z")
        p_in0 = rm @ Vector((r_exit * 0.43, 0.0, 0.22 * length))
        p_in1 = rm @ Vector((r_exit * 0.81, 0.0, 0.90 * length))
        bm_add_beam(bm, uv_layer, p_in0, p_in1, r_exit * 0.050, r_exit * 0.12, mat_idx=mat_eng, uv_u_scale=6.0, uv_v_scale=8.0)

    # 12 External Armored Structural Reinforcement Ribs + collar actuator struts around outer shroud!
    n_oribs = 12
    for oi in range(n_oribs):
        a = math.tau * oi / n_oribs + 0.15
        rm = mat4 @ Matrix.Rotation(a, 4, "Z")
        p0 = rm @ Vector((r_exit * 0.87, 0.0, 0.22 * length))
        p1 = rm @ Vector((r_exit * 1.00, 0.0, 0.92 * length))
        bm_add_beam(bm, uv_layer, p0, p1, r_exit * 0.075, r_exit * 0.070, mat_idx=mat_steel, uv_u_scale=5.0, uv_v_scale=8.0)

    # 2 Concentric Internal Throat Baffle Cooling Rings
    for frac_z, frac_r in ((0.44, 0.55), (0.72, 0.72)):
        n_cr = 20
        for ci in range(n_cr):
            a0 = math.tau * ci / n_cr
            a1 = math.tau * (ci + 1) / n_cr
            q0 = mat4 @ Vector((r_exit * frac_r * math.cos(a0), r_exit * frac_r * math.sin(a0), frac_z * length))
            q1 = mat4 @ Vector((r_exit * frac_r * math.cos(a1), r_exit * frac_r * math.sin(a1), frac_z * length))
            bm_add_beam(bm, uv_layer, q0, q1, r_exit * 0.044, r_exit * 0.044, mat_idx=mat_eng)


def build_jakku_wreck_ribs_mesh(mats):
    MAT_HULL = 0
    MAT_STEEL = 1
    MAT_ENG = 2
    MAT_SAND = 3

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    # -----------------------------------------------------------------------
    # 1. SCULPTED WIND-RIPPLED JAKKU SAND-DRIFT SKIRT MOUND (52x38, Flush Y=0!)
    # -----------------------------------------------------------------------
    nx_g, ny_g = 52, 38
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
            warp = 1.0 + 0.06 * math.sin(ang * 3.0 + 0.4) + 0.035 * math.cos(ang * 5.0 - 0.9)
            wx = max(-0.50, min(0.50, ex * 0.495 * warp))
            wy = max(-0.37, min(0.37, ey * 0.365 * warp))
            if ix == 0 or ix == nx_g or iy == 0 or iy == ny_g:
                wz = 0.0
            else:
                wz = _jakku_sand_height(wx, wy)
            grid_v[ix][iy] = bm.verts.new((wx, wy, wz))

    for ix in range(nx_g):
        for iy in range(ny_g):
            f = bm.faces.new([grid_v[ix][iy], grid_v[ix + 1][iy], grid_v[ix + 1][iy + 1], grid_v[ix][iy + 1]])
            f.material_index = MAT_SAND
            f.smooth = True
            for lp in f.loops:
                p = lp.vert.co
                lp[uv_layer].uv = (p.x * 2.2 + 0.5, p.y * 2.2 + 0.5)

    # -----------------------------------------------------------------------
    # 2. 7 MONUMENTAL CURVED BROKEN IMPERIAL HULL SUPER-FRAME RIBS (Deeply Grounded!)
    # -----------------------------------------------------------------------
    # CRITICAL FIX: Every rib starts deeply buried INSIDE the sculpted sand-drift mound (at z = 0.004,
    # well below the mound crest z ~ 0.07-0.11 at the rib root!), so ZERO rib ends EVER float!
    rib_specs = [
        (-0.12, -0.02, 0.335, 0.21, 0.05, 0.74, 10.0, 101),  # Rib 1 (aft near engine bulkhead)
        (-0.03, -0.02, 0.415, 0.24, 0.08, 0.94, 12.5, 102),  # Rib 2 (tall monumental rib)
        ( 0.06, -0.02, 0.435, 0.25, 0.09, 1.00, 14.0, 103),  # Rib 3 (tallest arching hero super-frame!)
        ( 0.15, -0.01, 0.395, 0.24, 0.07, 0.89, 15.0, 104),  # Rib 4 (jagged snapped tall rib)
        ( 0.23,  0.00, 0.345, 0.22, 0.05, 0.80, 16.5, 105),  # Rib 5 (mid-height broken rib)
        ( 0.31,  0.01, 0.285, 0.19, 0.03, 0.72, 18.0, 106),  # Rib 6 (lower fractured rib)
        ( 0.38,  0.02, 0.220, 0.16, 0.01, 0.62, 19.5, 107),  # Rib 7 (forward sheared rib plunging into dune)
    ]

    rib_curves_out = []
    rib_curves_in = []

    for ri, (rx, ry_off, rh, span_y, lean_y, stop_t, roll_deg, rseed) in enumerate(rib_specs):
        rng_r = random.Random(rseed)
        n_seg = 14
        pts_o = []
        pts_i = []
        norms = []
        roll_rad = math.radians(roll_deg)

        for s in range(n_seg + 1):
            u = (s / float(n_seg)) * stop_t
            # Start at ang = -6 deg (deep inside sand mound below sand crest!) and sweep gracefully up to 132 deg!
            ang = math.radians(-6.0 + 138.0 * u)
            ly = -span_y * math.cos(ang) + lean_y * (u ** 1.4) + ry_off
            lz = rh * (max(0.0, math.sin(ang)) ** 0.86) if ang > 0.0 else (rh * 0.35 * math.sin(ang))
            if u > 0.45:
                lz += 0.018 * math.sin((u - 0.45) * math.pi)
            lx = rx + (0.018 * ((u - 0.65) / 0.35) ** 2 * rng_r.choice([-1.0, 1.0]) if u > 0.65 else 0.0)

            cy_r = ly * math.cos(roll_rad) - lz * math.sin(roll_rad)
            cz_r = ly * math.sin(roll_rad) + lz * math.cos(roll_rad) + 0.048
            # Clamp strictly >= 0.002 so buried roots sit INSIDE the sand mound (never poking below Y=0!)
            cz_r = max(0.002, cz_r)
            p = Vector((lx, cy_r, cz_r))

            n_loc = Vector((0.0, -math.cos(max(0.0, ang)), math.sin(max(0.05, ang)))).normalized()
            n_rot = Vector((0.0, n_loc.y * math.cos(roll_rad) - n_loc.z * math.sin(roll_rad),
                            n_loc.y * math.sin(roll_rad) + n_loc.z * math.cos(roll_rad))).normalized()
            rib_depth = (0.046 - 0.015 * u) * (0.94 + 0.14 * (ri in (1, 2, 3)))
            pi_pt = p - n_rot * rib_depth
            pi_pt.z = max(0.002, pi_pt.z)
            pts_o.append(p)
            pts_i.append(pi_pt)
            norms.append(n_rot)

        rib_curves_out.append(pts_o)
        rib_curves_in.append(pts_i)

        # True Beveled I-Beam Super-Frame Flanges (chamfered 6-point outer + inner caps!)
        bm_add_swept_profile(
            bm, uv_layer, pts_o, norms,
            [(-0.006, -0.015), (0.004, -0.015), (0.007, -0.011), (0.007, 0.011), (0.004, 0.015), (-0.006, 0.015)],
            mat_idx=MAT_STEEL, uv_u_scale=6.0, uv_v_scale=12.0,
        )
        bm_add_swept_profile(
            bm, uv_layer, pts_i[:-1], norms[:-1],
            [(-0.005, -0.013), (0.005, -0.013), (0.005, 0.013), (-0.005, 0.013)],
            mat_idx=MAT_STEEL, uv_u_scale=6.0, uv_v_scale=12.0,
        )
        # Alternating solid structural web plates & triangulated lightening-hole truss bays + riveted gussets!
        for s in range(len(pts_i) - 2):
            if s % 2 == 0:
                mid_a = pts_o[s].lerp(pts_i[s], 0.5)
                mid_b = pts_o[s + 1].lerp(pts_i[s + 1], 0.5)
                web_h = max(0.012, (pts_o[s] - pts_i[s]).length * 0.88)
                bm_add_beam(bm, uv_layer, mid_a, mid_b, 0.008, web_h, mat_idx=MAT_STEEL)
            else:
                bm_add_beam(bm, uv_layer, pts_o[s], pts_i[s + 1], 0.007, 0.007, mat_idx=MAT_STEEL)
                bm_add_beam(bm, uv_layer, pts_i[s], pts_o[s + 1], 0.007, 0.007, mat_idx=MAT_STEEL)
            bm_add_beam(bm, uv_layer, pts_o[s], pts_i[s], 0.012, 0.009, mat_idx=MAT_STEEL)

        # Jagged kinked broken rib tips with bent protruding rebar/girder shards!
        tip_o = pts_o[-1]
        tip_dir = (pts_o[-1] - pts_o[-2]).normalized()
        for k in range(3):
            s1 = (tip_dir * rng_r.uniform(0.65, 1.0) + Vector((rng_r.uniform(-0.32, 0.32), rng_r.uniform(-0.22, 0.22), rng_r.uniform(-0.38, 0.14)))).normalized() * rng_r.uniform(0.024, 0.044)
            s2 = (s1.normalized() + Vector((0.0, 0.0, -0.45))).normalized() * rng_r.uniform(0.016, 0.034)
            bm_add_bent_girder(
                bm, uv_layer, pts_o[-1 - (k % 2)] + Vector((rng_r.uniform(-0.008, 0.008), 0.0, 0.0)),
                [s1, s2], 0.006, 0.005, mat_idx=MAT_STEEL,
            )

        # Leeward (+Y) buried opposite hull rib stumps emerging cleanly out of the back sand drift!
        if ri in (1, 2, 3, 4, 5):
            p_s0 = Vector((rx, 0.15 + 0.02 * math.sin(ri), 0.005))
            p_s1 = Vector((rx + rng_r.uniform(-0.015, 0.015), 0.13, rng_r.uniform(0.11, 0.20)))
            bm_add_beam(bm, uv_layer, p_s0, p_s1, 0.024, 0.018, mat_idx=MAT_STEEL, twist_deg=rng_r.uniform(-10, 10))
            bm_add_beam(bm, uv_layer, p_s0 + Vector((0, -0.030, 0)), p_s1 + Vector((0, -0.022, -0.024)), 0.014, 0.012, mat_idx=MAT_STEEL)
            bm_add_beam(bm, uv_layer, p_s0.lerp(p_s1, 0.5), p_s0.lerp(p_s1, 0.72) + Vector((0, -0.026, 0)), 0.009, 0.009, mat_idx=MAT_STEEL)

    # -----------------------------------------------------------------------
    # 3. EXPOSED FRACTURED KEEL SPINE GIRDERS & LONGITUDINAL HULL STRINGERS
    # -----------------------------------------------------------------------
    for tier_s, w_g, h_g in ((3, 0.018, 0.016), (6, 0.015, 0.014), (9, 0.013, 0.012), (11, 0.010, 0.010)):
        for ri in range(len(rib_curves_out) - 1):
            if tier_s >= 9 and ri in (3, 4):
                p_a = rib_curves_out[ri][min(tier_s, len(rib_curves_out[ri]) - 2)]
                p_b = rib_curves_out[ri + 1][min(tier_s, len(rib_curves_out[ri + 1]) - 2)]
                bm_add_beam(bm, uv_layer, p_a, p_a.lerp(p_b, 0.45) + Vector((0, 0, -0.015)), w_g, h_g, mat_idx=MAT_STEEL, twist_deg=14.0)
                continue
            if tier_s >= len(rib_curves_out[ri]) - 1 or tier_s >= len(rib_curves_out[ri + 1]) - 1:
                continue
            p_a = rib_curves_out[ri][tier_s]
            p_b = rib_curves_out[ri + 1][tier_s]
            bm_add_beam(bm, uv_layer, p_a, p_b, w_g, h_g, mat_idx=MAT_STEEL)
            if tier_s in (3, 9):
                pi_a = rib_curves_in[ri][tier_s]
                pi_b = rib_curves_in[ri + 1][tier_s]
                bm_add_beam(bm, uv_layer, pi_a, pi_b, w_g * 0.78, h_g * 0.78, mat_idx=MAT_STEEL)
            if tier_s in (3, 6) and (ri % 2 == 0):
                p_c = rib_curves_out[ri + 1][min(tier_s + 2, len(rib_curves_out[ri + 1]) - 2)]
                bm_add_beam(bm, uv_layer, p_a, p_c, 0.008, 0.008, mat_idx=MAT_STEEL)

    # Heavy fractured keel box-spine girder & interior shattered deck decks running through the ribcage!
    keel_p0 = Vector((-0.20, 0.01, 0.045))
    keel_p1 = Vector((0.14, -0.02, 0.145))
    keel_p2 = Vector((0.40, 0.02, 0.055))
    bm_add_beam(bm, uv_layer, keel_p0, keel_p1, 0.048, 0.036, mat_idx=MAT_STEEL)
    bm_add_beam(bm, uv_layer, keel_p1, keel_p2, 0.040, 0.030, mat_idx=MAT_STEEL, twist_deg=8.0)
    bm_add_beam(bm, uv_layer, keel_p0 + Vector((0, 0, 0.028)), keel_p1 + Vector((0, 0, 0.028)), 0.022, 0.016, mat_idx=MAT_HULL)
    bm_add_beam(bm, uv_layer, keel_p1 + Vector((0, 0, 0.024)), keel_p1.lerp(keel_p2, 0.78) + Vector((0, 0, 0.020)), 0.018, 0.014, mat_idx=MAT_HULL)

    # Fractured cantilevered interior deck walkways inside the hollow ribcage!
    for dx, dy, dz, dw, dd, r_e in (
        (0.02, 0.02, 0.18, 0.14, 0.12, (0.12, -0.14, 0.08)),
        (0.18, 0.04, 0.14, 0.12, 0.11, (-0.18, 0.12, -0.10)),
    ):
        md = Matrix.Translation((dx, dy, dz)) @ Euler(r_e, "XYZ").to_matrix().to_4x4()
        bm_add_bevel_box(bm, uv_layer, md, dw, dd, 0.010, bevel_amt=0.002, mat_idx=MAT_HULL, uv_scale=(3.5, 3.5))

    # -----------------------------------------------------------------------
    # 4. ASYMMETRIC TORN IMPERIAL ARMOR SKIN PANELS (Leaves Skeletal Ribcage OPEN!)
    # -----------------------------------------------------------------------
    def add_torn_hull_panel(ri0, ri1, s0, s1, peel_out=0.0, jagged_top=True, seed=0):
        rng_p = random.Random(seed)
        c0 = rib_curves_out[ri0]
        c1 = rib_curves_out[ri1]
        s0 = min(s0, len(c0) - 2, len(c1) - 2)
        s1 = min(s1, len(c0) - 1, len(c1) - 1)
        if s1 <= s0:
            return
        thick = 0.012
        o_grid = []
        i_grid = []
        for s in range(s0, s1 + 1):
            frac = (s - s0) / float(max(1, s1 - s0))
            pa = c0[s]
            pb = c1[s]
            na = (c0[s] - rib_curves_in[ri0][min(s, len(rib_curves_in[ri0]) - 1)]).normalized()
            nb = (c1[s] - rib_curves_in[ri1][min(s, len(rib_curves_in[ri1]) - 1)]).normalized()
            peel = peel_out * (frac ** 1.5)
            jag_a = rng_p.uniform(-0.014, 0.016) if (jagged_top and s == s1) else 0.0
            jag_b = rng_p.uniform(-0.016, 0.014) if (jagged_top and s == s1) else 0.0
            po_a = pa + na * (0.007 + peel) + Vector((0.0, 0.0, jag_a))
            po_b = pb + nb * (0.007 + peel * 1.25) + Vector((0.0, 0.0, jag_b))
            po_a.z = max(0.004, po_a.z)
            po_b.z = max(0.004, po_b.z)
            pm = po_a.lerp(po_b, 0.5)
            nm = (na + nb).normalized()
            if jagged_top and s == s1:
                pm = pm + Vector((0.0, 0.0, rng_p.uniform(-0.026, 0.010))) + nm * 0.008
            row_o = [bm.verts.new(po_a), bm.verts.new(pm), bm.verts.new(po_b)]
            row_i = [
                bm.verts.new(Vector((po_a.x - na.x * thick, po_a.y - na.y * thick, max(0.003, po_a.z - na.z * thick)))),
                bm.verts.new(Vector((pm.x - nm.x * thick, pm.y - nm.y * thick, max(0.003, pm.z - nm.z * thick)))),
                bm.verts.new(Vector((po_b.x - nb.x * thick, po_b.y - nb.y * thick, max(0.003, po_b.z - nb.z * thick)))),
            ]
            o_grid.append(row_o)
            i_grid.append(row_i)

        nr = len(o_grid)
        for r in range(nr - 1):
            v0 = r * 0.28
            v1 = (r + 1) * 0.28
            for c in range(2):
                u0 = c * 0.35
                u1 = (c + 1) * 0.35
                fo = bm.faces.new([o_grid[r][c], o_grid[r][c + 1], o_grid[r + 1][c + 1], o_grid[r + 1][c]])
                fo.material_index = MAT_HULL
                fo.smooth = False
                fo.loops[0][uv_layer].uv = (u0, v0)
                fo.loops[1][uv_layer].uv = (u1, v0)
                fo.loops[2][uv_layer].uv = (u1, v1)
                fo.loops[3][uv_layer].uv = (u0, v1)

                fi = bm.faces.new([i_grid[r][c], i_grid[r + 1][c], i_grid[r + 1][c + 1], i_grid[r][c + 1]])
                fi.material_index = MAT_STEEL
                fi.smooth = False
                fi.loops[0][uv_layer].uv = (u0, v0)
                fi.loops[1][uv_layer].uv = (u0, v1)
                fi.loops[2][uv_layer].uv = (u1, v1)
                fi.loops[3][uv_layer].uv = (u1, v0)

        def cap_strip(a0, a1, b1, b0):
            fe = bm.faces.new([a0, a1, b1, b0])
            fe.material_index = MAT_STEEL
            fe.smooth = False
            for li, lp in enumerate(fe.loops):
                lp[uv_layer].uv = (0.1 * (li & 1), 0.1 * ((li >> 1) & 1))

        for c in range(2):
            cap_strip(o_grid[0][c + 1], o_grid[0][c], i_grid[0][c], i_grid[0][c + 1])
            cap_strip(o_grid[-1][c], o_grid[-1][c + 1], i_grid[-1][c + 1], i_grid[-1][c])
        for r in range(nr - 1):
            cap_strip(o_grid[r][0], o_grid[r + 1][0], i_grid[r + 1][0], i_grid[r][0])
            cap_strip(o_grid[r + 1][2], o_grid[r][2], i_grid[r][2], i_grid[r + 1][2])

    # SELECTIVE asymmetric torn armor plates (~38% coverage -> ALL 7 curved skeletal ribs read clearly!)
    add_torn_hull_panel(0, 1, 0, 5, peel_out=0.012, jagged_top=True, seed=501)   # Aft stern skirt armor
    add_torn_hull_panel(1, 2, 0, 4, peel_out=0.016, jagged_top=True, seed=502)   # Low peeled flank plate
    add_torn_hull_panel(2, 3, 7, 10, peel_out=0.024, jagged_top=True, seed=504)  # Dramatic high-hanging torn upper dorsal plate!
    add_torn_hull_panel(3, 4, 0, 4, peel_out=0.014, jagged_top=True, seed=505)   # Low sand-buried mid-hull plate
    add_torn_hull_panel(4, 5, 4, 7, peel_out=0.026, jagged_top=True, seed=506)   # Mid-bay torn cantilevered armor patch
    add_torn_hull_panel(5, 6, 0, 3, peel_out=0.012, jagged_top=True, seed=507)   # Forward sand-buried armor edge

    # Half-buried fractured Imperial armor plates deeply wedged & leaning organically in the sand drift
    # (no flat loose shingles on top of the sand!)
    debris_plates = [
        ((0.35, -0.14, 0.016), (0.10, 0.072, 0.014), (0.68, -0.32, 0.25), MAT_HULL),
        ((-0.02, -0.24, 0.010), (0.11, 0.068, 0.013), (0.62, 0.22, -0.35), MAT_HULL),
        ((0.38, 0.12, 0.014), (0.10, 0.068, 0.014), (-0.58, 0.35, 0.80), MAT_HULL),
        ((0.14, 0.21, 0.014), (0.12, 0.074, 0.014), (-0.64, -0.18, 0.22), MAT_HULL),
    ]
    for pos, dim, rot_e, mat_i in debris_plates:
        m_dp = Matrix.Translation(pos) @ Euler(rot_e, "XYZ").to_matrix().to_4x4()
        bm_add_bevel_box(bm, uv_layer, m_dp, dim[0], dim[1], dim[2], bevel_amt=0.003, mat_idx=mat_i, uv_scale=(3.5, 3.5))

    # -----------------------------------------------------------------------
    # 5. 3 MASSIVE HALF-BURIED PITTED SUBLIGHT ENGINE BELLS & SCULPTED STERN TERRACE
    # -----------------------------------------------------------------------
    def bell_matrix(pos, aim_dir):
        z = Vector(aim_dir).normalized()
        ref = Vector((0.0, 0.0, 1.0))
        x = ref.cross(z).normalized()
        y = z.cross(x).normalized()
        return Matrix((
            (x.x, y.x, z.x, pos[0]),
            (x.y, y.y, z.y, pos[1]),
            (x.z, y.z, z.z, pos[2]),
            (0.0, 0.0, 0.0, 1.0),
        ))

    # Coherent parallel KDY Destroyer-I stern axis so all 3 bells have guaranteed positive structural clearance!
    z_stern = Vector((-0.880, -0.220, 0.420)).normalized()
    x_stern = Vector((0.0, 0.0, 1.0)).cross(z_stern).normalized()  # Points foreground-port (-Y/+X)
    y_stern = z_stern.cross(x_stern).normalized()                  # Points up-and-aft (+Z/+X)

    # Bell 1: Colossal Primary Central KDY Sublight Engine Bell (r_exit=0.112, outer max ~0.116)
    p_b1 = Vector((-0.128, 0.015, 0.056))
    r_b1 = 0.112
    m_bell1 = bell_matrix(p_b1, z_stern)
    build_jakku_engine_bell(bm, uv_layer, m_bell1, r_exit=r_b1, length=0.225, segs=36, dent_seed=701, mat_eng=MAT_ENG, mat_steel=MAT_STEEL)

    # Bell 2: Flanking Foreground/Port Sublight Engine Bell (r_exit=0.078 -> min clearance > 0.028 from Bell 1!)
    p_b2 = p_b1 + x_stern * 0.228 - y_stern * 0.022 + z_stern * 0.032
    r_b2 = 0.078
    m_bell2 = bell_matrix(p_b2, (z_stern + x_stern * 0.04).normalized())
    build_jakku_engine_bell(bm, uv_layer, m_bell2, r_exit=r_b2, length=0.185, segs=30, dent_seed=702, mat_eng=MAT_ENG, mat_steel=MAT_STEEL)

    # Bell 3: Flanking Upper-Rear/Starboard Sublight Engine Bell (r_exit=0.078 -> clear +0.034 air gap above Bell 1!)
    p_b3 = p_b1 - x_stern * 0.194 + y_stern * 0.132 + z_stern * 0.022
    r_b3 = 0.078
    m_bell3 = bell_matrix(p_b3, (z_stern - x_stern * 0.03 + y_stern * 0.04).normalized())
    build_jakku_engine_bell(bm, uv_layer, m_bell3, r_exit=r_b3, length=0.192, segs=30, dent_seed=703, mat_eng=MAT_ENG, mat_steel=MAT_STEEL)

    # Verify zero interpenetration between all 3 engine bell shrouds (transverse clearance > 0.020)
    for (name_a, pa, ra), (name_b, pb, rb) in (
        (("Bell1", p_b1, r_b1 * 1.03), ("Bell2", p_b2, r_b2 * 1.03)),
        (("Bell1", p_b1, r_b1 * 1.03), ("Bell3", p_b3, r_b3 * 1.03)),
        (("Bell2", p_b2, r_b2 * 1.03), ("Bell3", p_b3, r_b3 * 1.03)),
    ):
        dv = pb - pa
        dv_perp = dv - z_stern * dv.dot(z_stern)
        gap = dv_perp.length - (ra + rb)
        print("Engine clearance %s-%s: %.4f (dist=%.4f, rsum=%.4f)" % (name_a, name_b, gap, dv_perp.length, ra + rb))
        assert gap > 0.015, "Engine bell overlap detected between %s and %s: %.4f" % (name_a, name_b, gap)

    # Sculpted Multi-Tiered Star Destroyer Stern Thruster Nacelle Housing seated strictly behind bell throats!
    m_stern = Matrix.Translation((-0.095, 0.010, 0.068)) @ Euler((0.15, -0.34, 0.22), "XYZ").to_matrix().to_4x4()
    bm_add_sheared_tower_tier(
        bm, uv_layer, m_stern, bx0=0.115, by0=0.35, bx1=0.078, by1=0.25, h=0.150,
        shear_dx=-0.016, bevel_amt=0.005, mat_idx=MAT_HULL, roof_mat_idx=MAT_HULL,
        uv_scale=(3.2, 3.2), chamfer_ratio=0.78,
    )
    m_hood = Matrix.Translation((-0.140, 0.010, 0.218)) @ Euler((0.13, -0.38, 0.22), "XYZ").to_matrix().to_4x4()
    bm_add_sheared_tower_tier(
        bm, uv_layer, m_hood, bx0=0.130, by0=0.21, bx1=0.088, by1=0.14, h=0.030,
        shear_dx=0.012, jagged_seed=811, bevel_amt=0.004, mat_idx=MAT_HULL, roof_mat_idx=MAT_HULL,
        uv_scale=(3.5, 3.5), chamfer_ratio=0.74,
    )
    for fi in range(5):
        fy = -0.09 + fi * 0.045
        mf = m_stern @ Matrix.Translation((0.02, fy, 0.148))
        bm_add_bevel_box(bm, uv_layer, mf, 0.090, 0.010, 0.036, bevel_amt=0.002, mat_idx=MAT_STEEL, uv_scale=(5.0, 5.0))
    # Structural inter-bell truss collars & hydraulic gimbal pipes tying all 3 bells into stern nacelle & ribs!
    bm_add_beam(bm, uv_layer, p_b1 + z_stern * 0.07 + y_stern * 0.08, p_b3 + z_stern * 0.07 - y_stern * 0.05, 0.016, 0.014, mat_idx=MAT_STEEL)
    bm_add_beam(bm, uv_layer, p_b1 + z_stern * 0.06 + x_stern * 0.08, p_b2 + z_stern * 0.06 - x_stern * 0.05, 0.015, 0.014, mat_idx=MAT_STEEL)
    for py, pz in ((-0.12, 0.13), (-0.04, 0.18), (0.04, 0.20), (0.12, 0.16)):
        bm_add_beam(bm, uv_layer, (-0.12, py, pz), (-0.02, py * 0.85, pz + 0.025), 0.014, 0.014, mat_idx=MAT_STEEL)
        bm_add_beam(bm, uv_layer, (-0.11, py, pz - 0.022), (-0.05, py * 0.90, pz - 0.008), 0.009, 0.009, mat_idx=MAT_STEEL)

    # Final ground safety clamp on all non-sand vertices so nothing ever dips below Y=0.000!
    for v in bm.verts:
        if v.co.z < 0.0:
            v.co.z = 0.0

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("JakkuWreckRibsMesh")
    bm.to_mesh(mesh)
    bm.free()

    for m in mats:
        mesh.materials.append(m)

    obj = bpy.data.objects.new("JakkuWreckRibs", mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def render_jakku_audit(obj, sand_tex_paths):
    configure_cycles_render(res_x=1280, res_y=720, samples=44)
    scene = bpy.context.scene
    scene.view_settings.exposure = 0.05

    world = bpy.data.worlds.new("JakkuSkyWorld")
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
    ramp.color_ramp.elements[0].color = (0.85, 0.72, 0.52, 1.0)
    ramp.color_ramp.elements[1].position = 0.55
    ramp.color_ramp.elements[1].color = (0.38, 0.54, 0.74, 1.0)
    e_h = ramp.color_ramp.elements.new(0.14)
    e_h.color = (0.90, 0.80, 0.64, 1.0)
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.15
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    temp_objs = []

    bm_g = bmesh.new()
    bmesh.ops.create_grid(bm_g, x_segments=12, y_segments=12, size=14.0)
    uv_g = bm_g.loops.layers.uv.new("UVMap")
    for f in bm_g.faces:
        for lp in f.loops:
            p = lp.vert.co
            lp[uv_g].uv = (p.x * 2.2 + 0.5, p.y * 2.2 + 0.5)
    m_g = bpy.data.meshes.new("TmpJakkuGround")
    bm_g.to_mesh(m_g)
    bm_g.free()
    mat_g = build_pbr_material("TmpJakkuGroundMat", sand_tex_paths, emit_strength=0.0, normal_strength=0.85)
    m_g.materials.append(mat_g)
    o_g = bpy.data.objects.new("TmpJakkuGround", m_g)
    o_g.location = Vector((0.0, 0.0, 0.0004))
    scene.collection.objects.link(o_g)
    temp_objs.append(o_g)

    sun_d = bpy.data.lights.new("JakkuLowSun", type="SUN")
    sun_d.energy = 6.4
    sun_d.color = (1.0, 0.87, 0.66)
    sun_d.angle = math.radians(1.5)
    sun_o = bpy.data.objects.new("JakkuLowSun", sun_d)
    scene.collection.objects.link(sun_o)
    sun_o.rotation_euler = Vector((-0.62, 0.68, -0.39)).normalized().to_track_quat("-Z", "Y").to_euler()
    temp_objs.append(sun_o)

    fill_d = bpy.data.lights.new("JakkuSkyFill", type="SUN")
    fill_d.energy = 1.25
    fill_d.color = (0.72, 0.82, 0.96)
    fill_d.angle = math.radians(12.0)
    fill_o = bpy.data.objects.new("JakkuSkyFill", fill_d)
    scene.collection.objects.link(fill_o)
    fill_o.rotation_euler = Vector((0.55, -0.60, -0.58)).normalized().to_track_quat("-Z", "Y").to_euler()
    temp_objs.append(fill_o)

    # Full heroic 3/4 view framing ALL 3 half-buried engine bells + ALL 7 open curved skeletal ribs + sand drift!
    cam_d = bpy.data.cameras.new("JakkuCam")
    cam_d.lens = 38.0
    cam_o = bpy.data.objects.new("JakkuCam", cam_d)
    scene.collection.objects.link(cam_o)
    cam_o.location = Vector((-0.76, -1.28, 0.42))
    look_at(cam_o, (0.00, 0.00, 0.21))
    scene.camera = cam_o
    temp_objs.append(cam_o)

    out_png = os.path.join(RENDER_DIR, "jakku_wreck_ribs_closeup.png")
    scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)
    print("Rendered Jakku Wreck Ribs Closeup:", out_png)

    for to in temp_objs:
        bpy.data.objects.remove(to, do_unlink=True)


def build_asset_jakku():
    t0 = time.time()
    clear_scene()
    tex = generate_jakku_textures()
    mats = [
        build_pbr_material("JakkuHullArmor", tex["hull"], emit_strength=0.0, normal_strength=1.15),
        build_pbr_material("JakkuHullSteel", tex["steel"], emit_strength=0.0, normal_strength=1.18),
        build_pbr_material("JakkuEngineBell", tex["engine"], emit_strength=0.0, normal_strength=1.15),
        build_pbr_material("JakkuSandDrift", tex["sand"], emit_strength=0.0, normal_strength=1.05),
    ]
    obj = build_jakku_wreck_ribs_mesh(mats)

    verts, tris = count_mesh_stats([obj])
    aabb = compute_godot_aabb([obj])
    print(
        "Jakku Godot AABB: X=[%.3f, %.3f] (%.3f) | Y=[%.3f, %.3f] (%.3f) | Z=[%.3f, %.3f] (%.3f)"
        % (aabb[0], aabb[1], aabb[1] - aabb[0], aabb[2], aabb[3], aabb[3] - aabb[2], aabb[4], aabb[5], aabb[5] - aabb[4])
    )
    print("Jakku mesh stats: verts=%d | tris=%d | mats=%d" % (verts, tris, len(obj.data.materials)))

    render_jakku_audit(obj, tex["sand"])

    out_glb = os.path.join(ENV_DIR, "jakku_wreck_ribs.glb")
    export_glb(out_glb, [obj], image_quality=86)
    sz_mb = os.path.getsize(out_glb) / (1024.0 * 1024.0)
    print(
        "EXPORTED JAKKU: %s | %.2f MB | verts=%d | tris=%d | %.1fs"
        % (out_glb, sz_mb, verts, tris, time.time() - t0)
    )
    assert 14000 <= tris <= 22000, "Jakku tris outside 14000-22000 budget: %d" % tris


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
        build_asset_jakku()


if __name__ == "__main__":
    main()
