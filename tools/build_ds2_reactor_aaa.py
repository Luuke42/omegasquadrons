import bpy
import bmesh
import math
import mathutils
import os
import sys
import tempfile
import numpy as np
from PIL import Image, ImageDraw

# =============================================================================
# Build Film-Reference Return of the Jedi Death Star II Reactor Chamber & Shaft
#   Exports:
#     1) assets/env/ds2_reactor_chamber.glb (<= 4.5 MB)
#     2) assets/env/ds2_shaft_module.glb    (<= 1.8 MB)
#   Coordinate convention (Blender -> Godot glTF Y-up):
#     Blender X -> Godot +X  (lateral flight corridor width)
#     Blender Y -> Godot -Z  (flight shaft & chamber entry/exit axis)
#     Blender Z -> Godot +Y  (vertical Polar Column / North Power Tower axis)
#   Strictly 7-bit ASCII.
# =============================================================================

REPO_ROOT = r"C:\Users\roese\Documents\godot-squadrons"
OUT_CHAMBER_GLB = os.path.join(REPO_ROOT, "assets", "env", "ds2_reactor_chamber.glb")
OUT_SHAFT_GLB = os.path.join(REPO_ROOT, "assets", "env", "ds2_shaft_module.glb")

DS_ALBEDO = os.path.join(REPO_ROOT, "assets", "textures", "deathstar_hull_albedo.jpg")
DS_NORMAL = os.path.join(REPO_ROOT, "assets", "textures", "deathstar_hull_normal.jpg")
DS_ROUGH = os.path.join(REPO_ROOT, "assets", "textures", "deathstar_hull_roughness.jpg")
DS_EMISSIVE = os.path.join(REPO_ROOT, "assets", "textures", "deathstar_hull_emissive.jpg")
IMP_ALBEDO = os.path.join(REPO_ROOT, "assets", "textures", "imperial_hull_albedo.jpg")
IMP_NORMAL = os.path.join(REPO_ROOT, "assets", "textures", "imperial_hull_normal.jpg")
IMP_ROUGH = os.path.join(REPO_ROOT, "assets", "textures", "imperial_hull_roughness.jpg")
MICRO_ALBEDO = os.path.join(REPO_ROOT, "assets", "textures", "micro_metal_albedo.jpg")
MICRO_NORMAL = os.path.join(REPO_ROOT, "assets", "textures", "micro_metal_normal.jpg")

SCRATCH_AUDIT_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\audit_builder_a"
)
if not os.path.exists(os.path.dirname(SCRATCH_AUDIT_DIR)):
    SCRATCH_AUDIT_DIR = os.path.join(tempfile.gettempdir(), "godot_squadrons_audit_a")
TEX_TMP_DIR = os.path.join(SCRATCH_AUDIT_DIR, "tex_tmp")
os.makedirs(TEX_TMP_DIR, exist_ok=True)
os.makedirs(SCRATCH_AUDIT_DIR, exist_ok=True)

_CACHE_ARR = {}


# -----------------------------------------------------------------------------
# Bespoke DS2 PBR Texture Synthesis
# -----------------------------------------------------------------------------

def _load_arr(path, size, gray=False):
    key = (path, size, gray)
    if key in _CACHE_ARR:
        return _CACHE_ARR[key]
    im = Image.open(path)
    im = im.convert("L" if gray else "RGB").resize((size, size), Image.Resampling.LANCZOS)
    arr = np.asarray(im, dtype=np.float32) / 255.0
    _CACHE_ARR[key] = arr
    return arr


def _save_and_load_img(name, arr_u8, non_color=False, quality=85):
    p = os.path.join(TEX_TMP_DIR, name)
    mode = "L" if arr_u8.ndim == 2 else "RGB"
    Image.fromarray(arr_u8, mode=mode).save(p, format="JPEG", quality=quality)
    img = bpy.data.images.load(p, check_existing=False)
    img.name = name
    if non_color:
        img.colorspace_settings.name = "Non-Color"
    return img


def _height_to_normal(h_map, strength=3.0):
    gx = np.roll(h_map, -1, axis=1) - np.roll(h_map, 1, axis=1)
    gy = np.roll(h_map, -1, axis=0) - np.roll(h_map, 1, axis=0)
    nx = -gx * strength
    ny = gy * strength
    nz = np.ones_like(h_map)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    nrm = np.stack([nx * inv_len * 0.5 + 0.5, ny * inv_len * 0.5 + 0.5, nz * inv_len * 0.5 + 0.5], axis=-1)
    return np.clip(nrm * 255.0, 0, 255).astype(np.uint8)


def _blend_normals(n1_f, n2_f, w2=0.45):
    v1 = n1_f * 2.0 - 1.0
    v2 = n2_f * 2.0 - 1.0
    out = np.stack([v1[:, :, 0] + v2[:, :, 0] * w2, v1[:, :, 1] + v2[:, :, 1] * w2, v1[:, :, 2]], axis=-1)
    l = np.sqrt(np.sum(out * out, axis=-1, keepdims=True) + 1e-8)
    out = out / l
    return np.clip((out * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)


def build_pbr_mat(
    name,
    alb_img,
    nrm_img=None,
    orm_img=None,
    emi_img=None,
    metallic=0.76,
    roughness=0.40,
    normal_strength=0.90,
    emit_strength=0.0,
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf is None:
        return mat

    if alb_img is not None:
        ta = nt.nodes.new("ShaderNodeTexImage")
        ta.image = alb_img
        ta.location = (-460, 260)
        nt.links.new(ta.outputs["Color"], bsdf.inputs["Base Color"])

    if orm_img is not None:
        to = nt.nodes.new("ShaderNodeTexImage")
        to.image = orm_img
        to.location = (-680, 0)
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        sep.location = (-380, 0)
        nt.links.new(to.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    else:
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness

    if nrm_img is not None:
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = nrm_img
        tn.location = (-680, -260)
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = normal_strength
        nm.location = (-360, -260)
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    if emi_img is not None and emit_strength > 0.0:
        te = nt.nodes.new("ShaderNodeTexImage")
        te.image = emi_img
        te.location = (-460, -480)
        nt.links.new(te.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emit_strength
    return mat


def make_accent_mat(name, base_col, metallic=0.20, roughness=0.28, emit_col=None, emit_str=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs["Base Color"].default_value = (*base_col, 1.0)
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness
        if emit_col is not None and emit_str > 0.0:
            bsdf.inputs["Emission Color"].default_value = (*emit_col, 1.0)
            bsdf.inputs["Emission Strength"].default_value = emit_str
    return mat


def synth_ds2_steel_pbr(
    prefix,
    tint_rgb,
    src_a=DS_ALBEDO,
    src_n=DS_NORMAL,
    src_r=DS_ROUGH,
    src_e=None,
    size=512,
    met_base=0.78,
    rough_lo=0.28,
    rough_hi=0.54,
    normal_strength=0.95,
    emi_str=0.0,
    brushed=False,
):
    a_arr = _load_arr(src_a, size, gray=False)
    n_arr = _load_arr(src_n, size, gray=False)
    r_arr = _load_arr(src_r, size, gray=True)
    m_arr = _load_arr(MICRO_ALBEDO, size, gray=True)

    if brushed:
        rng = np.random.default_rng(abs(hash(prefix)) % 99991)
        streaks = np.repeat(rng.normal(0.0, 0.055, (size, 1)).astype(np.float32), size, axis=1)
        seam = np.repeat(((np.arange(size) % 96) < 4).astype(np.float32)[:, None], size, axis=1)
        detail = np.clip(0.56 + (m_arr - 0.5) * 0.52 + streaks, 0.20, 1.0)
        alb = np.clip(detail[:, :, None] * np.array(tint_rgb, dtype=np.float32)[None, None, :] * 1.15, 0.0, 1.0)
        alb *= (1.0 - seam[:, :, None] * 0.34)
        n_u8 = _blend_normals(_load_arr(MICRO_NORMAL, size, gray=False), _height_to_normal(np.clip(detail - seam * 0.35, 0, 1), 2.4) / 255.0, 0.55)
        rough = np.clip(rough_lo + (1.0 - detail) * (rough_hi - rough_lo) + seam * 0.18, 0.16, 0.88)
        met = np.clip(met_base - seam * 0.20, 0.15, 0.96)
        ao = np.clip(1.0 - seam * 0.36, 0.50, 1.0)
    else:
        luma = 0.299 * a_arr[:, :, 0] + 0.587 * a_arr[:, :, 1] + 0.114 * a_arr[:, :, 2]
        crevice = np.clip((luma - 0.12) / 0.72, 0.24, 1.0)
        tint = np.array(tint_rgb, dtype=np.float32)[None, None, :]
        alb = np.clip((0.12 + a_arr * 1.12) * tint * (0.85 + m_arr[:, :, None] * 0.30), 0.0, 1.0)
        n_u8 = _blend_normals(n_arr, _load_arr(MICRO_NORMAL, size, gray=False), 0.32)
        rough = np.clip(rough_lo + r_arr * (rough_hi - rough_lo) + (1.0 - m_arr) * 0.09, 0.18, 0.90)
        met = np.clip(met_base + (luma - 0.5) * 0.14 - (1.0 - crevice) * 0.18, 0.10, 0.95)
        ao = np.clip(0.52 + crevice * 0.48, 0.42, 1.0)

    alb_img = _save_and_load_img(f"{prefix}_albedo.jpg", (alb * 255.0).astype(np.uint8), False, 85)
    nrm_img = _save_and_load_img(f"{prefix}_normal.jpg", n_u8, True, 84)
    orm_u8 = np.stack([ao * 255.0, rough * 255.0, met * 255.0], axis=-1).clip(0, 255).astype(np.uint8)
    orm_img = _save_and_load_img(f"{prefix}_orm.jpg", orm_u8, True, 84)

    emi_img = None
    if src_e is not None and emi_str > 0.0:
        e_arr = _load_arr(src_e, size, gray=False)
        # Keep pinpoint industrial cyan + warm tungsten deck windows crisp & restrained
        e_luma = np.max(e_arr, axis=-1)
        mask = np.clip((e_luma - 0.28) * 2.6, 0.0, 1.0)
        yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / float(size)
        warm_pick = ((np.sin(xx * 29.0 + yy * 17.0) > 0.15).astype(np.float32))[:, :, None]
        c_cyan = np.array([0.48, 0.84, 1.00], dtype=np.float32)[None, None, :]
        c_warm = np.array([1.00, 0.78, 0.42], dtype=np.float32)[None, None, :]
        e_out = mask[:, :, None] * (c_warm * warm_pick + c_cyan * (1.0 - warm_pick))
        emi_img = _save_and_load_img(f"{prefix}_emi.jpg", (np.clip(e_out, 0, 1) * 255.0).astype(np.uint8), False, 85)

    return build_pbr_mat(
        prefix,
        alb_img,
        nrm_img=nrm_img,
        orm_img=orm_img,
        emi_img=emi_img,
        normal_strength=normal_strength,
        emit_strength=emi_str,
    )


def synth_grate_pbr(prefix="Ds2DeckGrate", size=512):
    """Heavy industrial slotted steel walkway & shaft floor grating PBR set."""
    im = Image.new("RGB", (size, size), (22, 25, 30))
    dr = ImageDraw.Draw(im)
    h_im = Image.new("L", (size, size), 36)
    hdr = ImageDraw.Draw(h_im)

    step = 32
    for y in range(0, size, step):
        dr.rectangle([0, y, size, y + 8], fill=(78, 84, 92))
        hdr.rectangle([0, y, size, y + 8], fill=205)
    for x in range(0, size, step * 2):
        dr.rectangle([x, 0, x + 10, size], fill=(88, 94, 104))
        hdr.rectangle([x, 0, x + 10, size], fill=225)
    # Cross hatch micro-bars
    for x in range(16, size, 16):
        dr.rectangle([x, 0, x + 3, size], fill=(56, 62, 70))
        hdr.rectangle([x, 0, x + 3, size], fill=150)

    alb = np.asarray(im, dtype=np.float32) / 255.0
    h_arr = np.asarray(h_im, dtype=np.float32) / 255.0
    micro = _load_arr(MICRO_ALBEDO, size, gray=True)
    alb = np.clip(alb * (0.78 + micro[:, :, None] * 0.36), 0.0, 1.0)
    n_u8 = _blend_normals(_height_to_normal(h_arr, 3.8) / 255.0, _load_arr(MICRO_NORMAL, size, gray=False), 0.30)
    rough = np.clip(0.30 + (1.0 - h_arr) * 0.45 + (1.0 - micro) * 0.10, 0.24, 0.90)
    met = np.clip(0.55 + h_arr * 0.35, 0.25, 0.92)
    ao = np.clip(0.32 + h_arr * 0.68, 0.28, 1.0)

    alb_img = _save_and_load_img(f"{prefix}_albedo.jpg", (alb * 255).astype(np.uint8), False, 85)
    nrm_img = _save_and_load_img(f"{prefix}_normal.jpg", n_u8, True, 84)
    orm_img = _save_and_load_img(
        f"{prefix}_orm.jpg",
        np.stack([ao * 255, rough * 255, met * 255], axis=-1).clip(0, 255).astype(np.uint8),
        True,
        84,
    )
    return build_pbr_mat(prefix, alb_img, nrm_img=nrm_img, orm_img=orm_img, normal_strength=1.0)


def synth_hypermatter_core_pbr(prefix="Ds2HypermatterCore", size=512):
    """Intense ROTJ electric blue-white hypermatter plasma reaction core texture."""
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / float(size)
    micro = _load_arr(MICRO_ALBEDO, size, gray=True)
    w1 = 0.5 + 0.5 * np.sin((yy * 18.0 + micro * 1.6) * math.tau)
    w2 = 0.5 + 0.5 * np.cos((xx * 8.0 + yy * 12.0 - micro * 2.0) * math.tau)
    lattice = 0.72 + 0.28 * np.sin(yy * 28.0 * math.tau) ** 2
    eq_hot = np.exp(-((yy - 0.5) / 0.34) ** 2)
    val = np.clip((0.35 + 0.38 * w1 + 0.27 * w2) * lattice * (0.55 + 0.45 * eq_hot), 0.0, 1.0)

    c_deep = np.array([0.02, 0.24, 0.82], dtype=np.float32)
    c_mid = np.array([0.16, 0.72, 1.00], dtype=np.float32)
    c_hot = np.array([0.82, 0.96, 1.00], dtype=np.float32)
    t1 = np.clip(val * 1.65, 0.0, 1.0)[:, :, None]
    t2 = np.clip((val - 0.56) * 2.2, 0.0, 1.0)[:, :, None]
    col = c_deep * (1.0 - t1) + c_mid * t1
    col = col * (1.0 - t2) + c_hot * t2
    u8 = (np.clip(col, 0.0, 1.0) * 255.0).astype(np.uint8)
    img = _save_and_load_img(f"{prefix}_emi.jpg", u8, False, 86)
    return build_pbr_mat(prefix, img, emi_img=img, metallic=0.05, roughness=0.18, emit_strength=3.2)


def build_ds2_material_suite():
    return [
        synth_ds2_steel_pbr(
            "Ds2ImperialSteel",
            (0.56, 0.60, 0.66),
            src_a=DS_ALBEDO,
            src_n=DS_NORMAL,
            src_r=DS_ROUGH,
            src_e=DS_EMISSIVE,
            size=512,
            met_base=0.76,
            rough_lo=0.30,
            rough_hi=0.56,
            normal_strength=0.95,
            emi_str=0.85,
        ),  # 0
        synth_ds2_steel_pbr(
            "Ds2DarkSuperstruct",
            (0.28, 0.31, 0.36),
            src_a=IMP_ALBEDO,
            src_n=IMP_NORMAL,
            src_r=IMP_ROUGH,
            size=512,
            met_base=0.84,
            rough_lo=0.32,
            rough_hi=0.58,
            normal_strength=0.92,
        ),  # 1
        synth_ds2_steel_pbr(
            "Ds2CoolantMetal",
            (0.46, 0.50, 0.56),
            size=512,
            met_base=0.88,
            rough_lo=0.22,
            rough_hi=0.40,
            normal_strength=0.78,
            brushed=True,
        ),  # 2
        synth_ds2_steel_pbr(
            "Ds2RegulatorCopper",
            (0.86, 0.52, 0.24),
            size=512,
            met_base=0.88,
            rough_lo=0.20,
            rough_hi=0.38,
            normal_strength=0.75,
            brushed=True,
        ),  # 3
        synth_grate_pbr("Ds2DeckGrate", size=512),  # 4
        synth_hypermatter_core_pbr("Ds2HypermatterCore", size=512),  # 5
        make_accent_mat("Ds2NavCyan", (0.20, 0.78, 1.0), metallic=0.10, roughness=0.20, emit_col=(0.18, 0.76, 1.0), emit_str=2.6),  # 6
        make_accent_mat("Ds2NavAmber", (1.0, 0.58, 0.14), metallic=0.10, roughness=0.24, emit_col=(1.0, 0.52, 0.10), emit_str=2.4),  # 7
        make_accent_mat("Ds2DarkLouver", (0.08, 0.09, 0.11), metallic=0.75, roughness=0.62),  # 8
    ]


# -----------------------------------------------------------------------------
# Hard-Surface Geometry Helpers (Beveled Boxes, I-Beams, Lathes, Bezier Pipes)
# -----------------------------------------------------------------------------

def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def _tag_faces_of_verts(verts, mat_idx, smooth=False, quad_smooth_only=False):
    seen = set()
    for v in verts:
        for f in v.link_faces:
            if f not in seen:
                seen.add(f)
                f.material_index = mat_idx
                f.smooth = (smooth and len(f.verts) == 4) if quad_smooth_only else smooth


def add_box_mat(bm, mat4, sz, mat_idx=0, bevel_w=0.0):
    if bevel_w > 0.0:
        sx, sy, szz = sz
        bw = min(bevel_w, sx * 0.24, sy * 0.24, szz * 0.24)
        bm_loc = bmesh.new()
        bmesh.ops.create_cube(bm_loc, size=1.0, matrix=mathutils.Matrix.Diagonal((sx, sy, szz, 1.0)))
        bmesh.ops.bevel(
            bm_loc,
            geom=list(bm_loc.edges),
            offset=bw,
            segments=1,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        bmesh.ops.transform(bm_loc, matrix=mat4, verts=bm_loc.verts)
        vmap = {v: bm.verts.new(v.co) for v in bm_loc.verts}
        for f in bm_loc.faces:
            try:
                nf = bm.faces.new([vmap[v] for v in f.verts])
                nf.material_index = mat_idx
                nf.smooth = False
            except ValueError:
                pass
        bm_loc.free()
    else:
        m = mat4 @ mathutils.Matrix.Diagonal((sz[0], sz[1], sz[2], 1.0))
        ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
        _tag_faces_of_verts(ret["verts"], mat_idx, smooth=False)


def add_box(bm, sz, pos=(0, 0, 0), rot=(0, 0, 0), mat_idx=0, bevel_w=0.0):
    m = mathutils.Matrix.Translation(pos) @ mathutils.Euler(rot, "XYZ").to_matrix().to_4x4()
    add_box_mat(bm, m, sz, mat_idx=mat_idx, bevel_w=bevel_w)


def add_cyl_mat(bm, mat4, r1, r2, depth, segs=24, mat_idx=0, cap_ends=True, smooth=True):
    ret = bmesh.ops.create_cone(
        bm,
        cap_ends=cap_ends,
        cap_tris=False,
        segments=segs,
        radius1=r1,
        radius2=r2,
        depth=depth,
        matrix=mat4,
    )
    _tag_faces_of_verts(ret["verts"], mat_idx, smooth=smooth, quad_smooth_only=True)


def add_cyl(bm, r1, r2, depth, segs=24, pos=(0, 0, 0), rot=(0, 0, 0), mat_idx=0, cap_ends=True, smooth=True):
    m = mathutils.Matrix.Translation(pos) @ mathutils.Euler(rot, "XYZ").to_matrix().to_4x4()
    add_cyl_mat(bm, m, r1, r2, depth, segs=segs, mat_idx=mat_idx, cap_ends=cap_ends, smooth=smooth)


def add_lathe_profile(
    bm,
    profile_rz,
    segs=32,
    pos=(0, 0, 0),
    rot=(0, 0, 0),
    mat_idx=0,
    cap_bot=True,
    cap_top=True,
    smooth=True,
    uv_cyl=False,
):
    m = mathutils.Matrix.Translation(pos) @ mathutils.Euler(rot, "XYZ").to_matrix().to_4x4()
    rings = []
    for r, z in profile_rz:
        ring = []
        for s in range(segs):
            a = (s / float(segs)) * math.tau
            p = m @ mathutils.Vector((math.cos(a) * r, math.sin(a) * r, z))
            ring.append(bm.verts.new(p))
        rings.append(ring)

    uv_layer = bm.loops.layers.uv.verify() if uv_cyl else None
    n_rings = len(rings)
    for ri in range(n_rings - 1):
        r0, r1 = rings[ri], rings[ri + 1]
        v0 = ri / float(max(1, n_rings - 1))
        v1 = (ri + 1) / float(max(1, n_rings - 1))
        for s in range(segs):
            sn = (s + 1) % segs
            try:
                f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
                f.material_index = mat_idx
                f.smooth = smooth
                if uv_layer is not None:
                    u0 = s / float(segs)
                    u1 = (s + 1) / float(segs)
                    for lp, uv in zip(f.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                        lp[uv_layer].uv = uv
            except ValueError:
                pass
    if cap_bot and profile_rz[0][0] > 1e-4:
        try:
            f = bm.faces.new(list(reversed(rings[0])))
            f.material_index = mat_idx
            f.smooth = False
        except ValueError:
            pass
    if cap_top and profile_rz[-1][0] > 1e-4:
        try:
            f = bm.faces.new(list(rings[-1]))
            f.material_index = mat_idx
            f.smooth = False
        except ValueError:
            pass


def add_strut_between(bm, p0, p1, w, h, mat_idx=0, bevel_w=0.0):
    v0, v1 = mathutils.Vector(p0), mathutils.Vector(p1)
    diff = v1 - v0
    dlen = diff.length
    if dlen < 0.05:
        return
    mid = (v0 + v1) * 0.5
    quat = diff.normalized().to_track_quat("Z", "X")
    m = mathutils.Matrix.Translation(mid) @ quat.to_matrix().to_4x4()
    add_box_mat(bm, m, (w, h, dlen), mat_idx=mat_idx, bevel_w=bevel_w)


def add_cyl_between(bm, p0, p1, r, segs=16, mat_idx=0, smooth=True):
    v0, v1 = mathutils.Vector(p0), mathutils.Vector(p1)
    diff = v1 - v0
    dlen = diff.length
    if dlen < 0.05:
        return
    mid = (v0 + v1) * 0.5
    quat = diff.normalized().to_track_quat("Z", "X")
    m = mathutils.Matrix.Translation(mid) @ quat.to_matrix().to_4x4()
    add_cyl_mat(bm, m, r, r, dlen, segs=segs, mat_idx=mat_idx, cap_ends=True, smooth=smooth)


def add_ibeam_between(bm, p0, p1, width, depth, flange_t, web_t, mat_idx=0, up_hint=(0.0, 0.0, 1.0)):
    v0, v1 = mathutils.Vector(p0), mathutils.Vector(p1)
    diff = v1 - v0
    dlen = diff.length
    if dlen < 0.05:
        return
    d = diff / dlen
    uh = mathutils.Vector(up_hint)
    if abs(d.dot(uh)) > 0.96:
        uh = mathutils.Vector((1.0, 0.0, 0.0))
    rt = d.cross(uh).normalized()
    up = rt.cross(d).normalized()
    rot_m = mathutils.Matrix((
        (rt.x, up.x, d.x, 0.0),
        (rt.y, up.y, d.y, 0.0),
        (rt.z, up.z, d.z, 0.0),
        (0.0,  0.0,  0.0, 1.0),
    ))
    base = mathutils.Matrix.Translation((v0 + v1) * 0.5) @ rot_m
    add_box_mat(bm, base, (web_t, depth - flange_t * 1.4, dlen), mat_idx=mat_idx)
    off = 0.5 * (depth - flange_t)
    add_box_mat(bm, base @ mathutils.Matrix.Translation((0.0,  off, 0.0)), (width, flange_t, dlen), mat_idx=mat_idx)
    add_box_mat(bm, base @ mathutils.Matrix.Translation((0.0, -off, 0.0)), (width, flange_t, dlen), mat_idx=mat_idx)


def add_swept_flanged_pipe(
    bm,
    p0,
    p1,
    p2,
    p3,
    radius,
    path_segs=20,
    circ_segs=20,
    mat_pipe=3,
    mat_flange=1,
    flange_every=4,
):
    v0, v1, v2, v3 = map(mathutils.Vector, (p0, p1, p2, p3))
    pts, tans = [], []
    for i in range(path_segs + 1):
        t = i / float(path_segs)
        u = 1.0 - t
        pt = (u ** 3) * v0 + 3 * (u ** 2) * t * v1 + 3 * u * (t ** 2) * v2 + (t ** 3) * v3
        tn = (3 * (u ** 2) * (v1 - v0) + 6 * u * t * (v2 - v1) + 3 * (t ** 2) * (v3 - v2)).normalized()
        pts.append(pt)
        tans.append(tn)

    ref = mathutils.Vector((0, 0, 1)) if abs(tans[0].z) < 0.92 else mathutils.Vector((1, 0, 0))
    n0 = (ref - tans[0] * ref.dot(tans[0])).normalized()
    norms = [n0]
    binorms = [tans[0].cross(n0).normalized()]
    for i in range(1, path_segs + 1):
        ax = tans[i - 1].cross(tans[i])
        if ax.length > 1e-6:
            ang = math.acos(max(-1.0, min(1.0, tans[i - 1].dot(tans[i]))))
            ni = (mathutils.Quaternion(ax.normalized(), ang) @ norms[-1]).normalized()
        else:
            ni = norms[-1].copy()
        norms.append(ni)
        binorms.append(tans[i].cross(ni).normalized())

    rings = []
    for i in range(path_segs + 1):
        pt, ni, bi = pts[i], norms[i], binorms[i]
        rings.append([
            bm.verts.new(pt + (ni * math.cos(s / float(circ_segs) * math.tau) + bi * math.sin(s / float(circ_segs) * math.tau)) * radius)
            for s in range(circ_segs)
        ])
    for i in range(path_segs):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(circ_segs):
            sn = (s + 1) % circ_segs
            f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            f.material_index = mat_pipe
            f.smooth = True

    for idx in range(2, path_segs - 1, flange_every):
        pt, tn, ni, bi = pts[idx], tans[idx], norms[idx], binorms[idx]
        fm = mathutils.Matrix((
            (ni.x, bi.x, tn.x, pt.x),
            (ni.y, bi.y, tn.y, pt.y),
            (ni.z, bi.z, tn.z, pt.z),
            (0.0,  0.0,  0.0,  1.0),
        ))
        add_cyl_mat(bm, fm, radius * 1.26, radius * 1.26, radius * 0.56, segs=circ_segs, mat_idx=mat_flange, smooth=True)


def add_parabolic_dish(bm, base_pos, aim_dir, radius, mat_dish=0, mat_dark=1):
    """Subtle ILM Death Star parabolic sensor/telemetry dish mounted on an articulated boom."""
    aim = mathutils.Vector(aim_dir).normalized()
    q = aim.to_track_quat("Z", "X")
    m = mathutils.Matrix.Translation(base_pos) @ q.to_matrix().to_4x4()
    # Mounting stalk
    add_cyl_mat(bm, m @ mathutils.Matrix.Translation((0, 0, -radius * 0.45)), radius * 0.14, radius * 0.22, radius * 0.9, segs=12, mat_idx=mat_dark, smooth=True)
    # Concave parabolic dish profile (24 segs)
    prof = [
        (radius * 0.12, 0.0),
        (radius * 0.42, radius * 0.06),
        (radius * 0.74, radius * 0.18),
        (radius * 1.00, radius * 0.36),
        (radius * 0.98, radius * 0.40),
        (radius * 0.70, radius * 0.23),
        (radius * 0.38, radius * 0.11),
        (radius * 0.12, radius * 0.06),
    ]
    add_lathe_profile(bm, prof, segs=24, pos=base_pos, rot=q.to_euler("XYZ"), mat_idx=mat_dish, cap_bot=True, cap_top=True, smooth=True)
    # Central feed horn + 3 tripod struts
    add_cyl_mat(bm, m @ mathutils.Matrix.Translation((0, 0, radius * 0.36)), radius * 0.06, radius * 0.09, radius * 0.58, segs=10, mat_idx=mat_dark, smooth=True)
    for ti in range(3):
        ta = (ti / 3.0) * math.tau
        p_rim = m @ mathutils.Vector((math.cos(ta) * radius * 0.88, math.sin(ta) * radius * 0.88, radius * 0.32))
        p_tip = m @ mathutils.Vector((0.0, 0.0, radius * 0.62))
        add_cyl_between(bm, p_rim, p_tip, radius * 0.025, segs=6, mat_idx=mat_dark, smooth=False)


def add_greeble_cluster(bm, center, rot_z, scale_xy, scale_z, seed, mats_idx):
    """Dense ILM miniature-style industrial greeble block cluster (transformer boxes,
    capacitor tanks, vertical conduits, stepped armor plinths & subtle work lights)."""
    m_steel, m_dark, m_pipe, m_cyan, m_amber = mats_idx
    rng = np.random.default_rng(seed)
    base = mathutils.Matrix.Translation(center) @ mathutils.Matrix.Rotation(rot_z, 4, "Z")
    # Stepped base foundation deck
    add_box_mat(bm, base, (scale_xy, scale_xy * 0.78, scale_z * 0.22), m_dark, bevel_w=scale_xy * 0.03)
    # 5 varied industrial machinery housings
    for i in range(5):
        ox = float(rng.uniform(-0.34, 0.34)) * scale_xy
        oy = float(rng.uniform(-0.26, 0.26)) * scale_xy
        bw = float(rng.uniform(0.18, 0.34)) * scale_xy
        bd = float(rng.uniform(0.16, 0.30)) * scale_xy
        bh = float(rng.uniform(0.32, 0.85)) * scale_z
        mi = m_steel if i % 2 == 0 else m_dark
        add_box_mat(
            bm,
            base @ mathutils.Matrix.Translation((ox, oy, scale_z * 0.11 + bh * 0.5)),
            (bw, bd, bh),
            mi,
        )
    # 2 cylindrical capacitor/coolant tanks
    for ti in range(2):
        tx = (-0.28 + ti * 0.56) * scale_xy
        ty = 0.24 * scale_xy * (1.0 if ti == 0 else -1.0)
        tr = float(rng.uniform(0.08, 0.12)) * scale_xy
        th = float(rng.uniform(0.45, 0.88)) * scale_z
        add_cyl_mat(
            bm,
            base @ mathutils.Matrix.Translation((tx, ty, scale_z * 0.11 + th * 0.5)),
            tr,
            tr,
            th,
            segs=12,
            mat_idx=m_pipe,
            smooth=True,
        )
    # Tiny recessed industrial work light dot
    add_box_mat(
        bm,
        base @ mathutils.Matrix.Translation((0.0, -scale_xy * 0.38, scale_z * 0.24)),
        (scale_xy * 0.16, scale_xy * 0.04, scale_z * 0.08),
        m_amber if seed % 2 == 0 else m_cyan,
    )


def finish_ds2_bmesh(name, bm, mats, uv_scale=0.015, preserve_custom_uv_mats=()):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        if f.material_index in preserve_custom_uv_mats:
            continue
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            co = lp.vert.co
            if ax >= ay and ax >= az:
                u, v = co.y * uv_scale, co.z * uv_scale
            elif ay >= ax and ay >= az:
                u, v = co.x * uv_scale, co.z * uv_scale
            else:
                u, v = co.x * uv_scale, co.y * uv_scale
            lp[uv_layer].uv = (u, v)

    thresh = math.radians(40.0)
    sharp_edges = [
        e for e in bm.edges
        if len(e.link_faces) == 2
        and (e.link_faces[0].smooth or e.link_faces[1].smooth)
        and (e.link_faces[0].smooth != e.link_faces[1].smooth or e.calc_face_angle(0.0) > thresh)
    ]
    if sharp_edges:
        bmesh.ops.split_edges(bm, edges=sharp_edges)

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    for m in mats:
        obj.data.materials.append(m)
    bpy.context.collection.objects.link(obj)
    return obj


# -----------------------------------------------------------------------------
# PART 1: Death Star II Main Reactor Chamber (ds2_reactor_chamber.glb <= 4.5 MB)
# -----------------------------------------------------------------------------

def build_ds2_reactor_chamber():
    clear_scene()
    mats = build_ds2_material_suite()
    m_steel = 0
    m_dark = 1
    m_pipe = 2
    m_copper = 3
    m_grate = 4
    m_core = 5
    m_cyan = 6
    m_amber = 7
    m_louver = 8

    bm = bmesh.new()

    # =========================================================================
    # 1. MONUMENTAL FLOOR-TO-CEILING POLAR COLUMN (Z = -220 .. +220)
    # =========================================================================
    # 1a. Lower Polar Shaft Core (Z = -220 .. -50, 32-seg stepped dark-gunmetal)
    lower_prof = [
        (46.0, -220.0),
        (46.0, -206.0),
        (36.0, -198.0),
        (30.0, -192.0),
        (26.0, -184.0),
        (25.0, -148.0),
        (28.5, -144.0),
        (28.5, -134.0),
        (24.0, -128.0),
        (23.5,  -84.0),
        (28.0,  -78.0),
        (28.0,  -66.0),
        (32.0,  -56.0),
        (38.0,  -50.0),
    ]
    add_lathe_profile(bm, lower_prof, segs=32, mat_idx=m_dark, cap_bot=True, cap_top=True, smooth=True)

    # 8 Vertical Bundled Coolant Pipe Stacks wrapping Lower Polar Shaft (3 parallel pipes each!)
    for pi in range(8):
        pa = math.radians(22.5 + pi * 45.0)
        ca, sa = math.cos(pa), math.sin(pa)
        tx, ty = -sa, ca
        r_stack = 27.6
        # Center thick coolant pipe + two flanking feeder pipes
        for off_t, pr, p_seg in ((0.0, 2.3, 14), (-3.8, 1.35, 10), (3.8, 1.35, 10)):
            px = ca * r_stack + tx * off_t
            py = sa * r_stack + ty * off_t
            add_cyl(bm, pr, pr, 146.0, segs=p_seg, pos=(px, py, -126.0), mat_idx=m_pipe, smooth=True)
        # Heavy bolted pipe manifold clamp brackets every 28m
        for cz in (-180.0, -152.0, -124.0, -96.0, -68.0):
            cm = mathutils.Matrix.Translation((ca * r_stack, sa * r_stack, cz)) @ mathutils.Matrix.Rotation(pa, 4, "Z")
            add_box_mat(bm, cm, (6.2, 11.4, 3.6), m_steel)

    # 8 Armored Radial Heat-Exchanger Fins on Lower Polar Shaft (Z = -146 .. -86)
    for fi in range(8):
        fa = math.radians(fi * 45.0)
        fm = mathutils.Matrix.Translation((math.cos(fa) * 32.0, math.sin(fa) * 32.0, -114.0)) @ mathutils.Matrix.Rotation(fa, 4, "Z")
        add_box_mat(bm, fm, (14.5, 2.2, 54.0), m_steel, bevel_w=0.35)
        # Subtle recessed amber thermal vent strip along outer edge
        add_box_mat(bm, fm @ mathutils.Matrix.Translation((7.1, 0.0, 0.0)), (0.6, 0.65, 42.0), m_amber)

    # 3 Cantilevered Ringed Maintenance Catwalks around Lower Polar Shaft (Z = -172, -118, -66)
    for cw_z, r_in_c, r_out_c in [(-172.0, 28.0, 41.0), (-118.0, 26.5, 40.5), (-66.0, 31.0, 44.5)]:
        segs_cw = 24
        for k in range(segs_cw):
            a0 = (k / float(segs_cw)) * math.tau
            a1 = ((k + 1) / float(segs_cw)) * math.tau
            am = 0.5 * (a0 + a1)
            rm = 0.5 * (r_in_c + r_out_c)
            arc = rm * (a1 - a0) * 1.04
            add_box(bm, (r_out_c - r_in_c, arc, 1.4), (math.cos(am) * rm, math.sin(am) * rm, cw_z), (0, 0, am), m_grate)
            # Outer chamfered rim girder + safety railing
            add_box(
                bm,
                (1.2, r_out_c * (a1 - a0) * 1.04, 2.2),
                (math.cos(am) * (r_out_c - 0.5), math.sin(am) * (r_out_c - 0.5), cw_z - 0.3),
                (0, 0, am),
                m_steel,
            )
            for rh in (2.2, 4.2):
                add_strut_between(
                    bm,
                    (math.cos(a0) * (r_out_c - 0.4), math.sin(a0) * (r_out_c - 0.4), cw_z + rh),
                    (math.cos(a1) * (r_out_c - 0.4), math.sin(a1) * (r_out_c - 0.4), cw_z + rh),
                    0.46,
                    0.46,
                    mat_idx=m_steel,
                )
            if k % 2 == 0:
                add_box(bm, (0.50, 0.50, 4.4), (math.cos(a0) * (r_out_c - 0.4), math.sin(a0) * (r_out_c - 0.4), cw_z + 2.2), (0, 0, a0), m_steel)
                # Diagonal cantilevered under-strut back to column
                add_strut_between(
                    bm,
                    (math.cos(am) * (r_out_c - 1.5), math.sin(am) * (r_out_c - 1.5), cw_z - 1.0),
                    (math.cos(am) * (r_in_c - 2.5), math.sin(am) * (r_in_c - 2.5), cw_z - 13.0),
                    1.3,
                    1.6,
                    mat_idx=m_dark,
                )

    # =========================================================================
    # 2. CENTRAL HYPERMATTER CORE CHAMBER (Z = -52 .. +52)
    # =========================================================================
    # Lower & Upper Stepped Containment Drums (32-seg smooth machined Imperial steel)
    for sz_sign in (-1.0, 1.0):
        d_prof = [
            (31.0, sz_sign * 52.0),
            (40.5, sz_sign * 49.0),
            (42.5, sz_sign * 43.0),
            (42.5, sz_sign * 37.5),
            (38.0, sz_sign * 35.0),
            (30.0, sz_sign * 34.0),
        ]
        if sz_sign < 0:
            d_prof = list(reversed(d_prof))
        add_lathe_profile(bm, d_prof, segs=32, mat_idx=m_steel, cap_bot=True, cap_top=True, smooth=True)
        # 12 radial buttress fins around each containment drum
        for bi in range(12):
            ba = math.radians(15.0 + bi * 30.0)
            bm_f = mathutils.Matrix.Translation((math.cos(ba) * 41.0, math.sin(ba) * 41.0, sz_sign * 42.0)) @ mathutils.Matrix.Rotation(ba, 4, "Z")
            add_box_mat(bm, bm_f, (6.5, 2.8, 12.5), m_dark, bevel_w=0.45)

    # Recessed Inner Electric Blue-White Hypermatter Core Chamber (Z = -34 .. +34, R = 24.5)
    core_prof = [
        (19.0, -34.0),
        (23.5, -24.0),
        (25.5, -10.0),
        (26.0,   0.0),
        (25.5,  10.0),
        (23.5,  24.0),
        (19.0,  34.0),
    ]
    add_lathe_profile(bm, core_prof, segs=32, mat_idx=m_core, cap_bot=True, cap_top=True, smooth=True, uv_cyl=True)

    # Inner Dark Stasis Baffle Rings hugging Hypermatter Core (creates dramatic horizontal glow slits!)
    for bz in (-24.0, -14.0, -5.0, 5.0, 14.0, 24.0):
        add_lathe_profile(
            bm,
            [(25.6, bz - 1.1), (27.8, bz - 0.65), (27.8, bz + 0.65), (25.6, bz + 1.1)],
            segs=32,
            mat_idx=m_louver,
            cap_bot=False,
            cap_top=False,
            smooth=True,
        )

    # 12 Thick Vertical Beveled Steel Containment Cage Ribs (offset +15 deg so flight axis looks BETWEEN ribs!)
    for ri in range(12):
        ra = math.radians(15.0 + ri * 30.0)
        ca, sa = math.cos(ra), math.sin(ra)
        rm = mathutils.Matrix.Translation((ca * 32.8, sa * 32.8, 0.0)) @ mathutils.Matrix.Rotation(ra, 4, "Z")
        add_box_mat(bm, rm, (5.8, 3.6, 72.0), m_dark, bevel_w=0.55)
        # Outer machined steel rib spine flange
        rm_out = mathutils.Matrix.Translation((ca * 35.8, sa * 35.8, 0.0)) @ mathutils.Matrix.Rotation(ra, 4, "Z")
        add_box_mat(bm, rm_out, (1.8, 2.0, 68.0), m_steel, bevel_w=0.25)

    # 3 Heavy Flanged Horizontal Containment Collars clamping the vertical cage (Z = -22, 0, +22)
    for hz in (-22.0, 0.0, 22.0):
        add_lathe_profile(
            bm,
            [(29.2, hz - 2.6), (36.8, hz - 2.6), (38.0, hz - 1.4), (38.0, hz + 1.4), (36.8, hz + 2.6), (29.2, hz + 2.6)],
            segs=32,
            mat_idx=m_steel,
            cap_bot=False,
            cap_top=False,
            smooth=True,
        )
        # Narrow recessed electric-cyan telemetry ring on middle collar
        if abs(hz) < 1.0:
            add_lathe_profile(
                bm,
                [(38.15, -0.45), (38.15, 0.45)],
                segs=32,
                mat_idx=m_cyan,
                cap_bot=False,
                cap_top=False,
                smooth=True,
            )

    # 4 Subtle ILM Parabolic Sensor Dishes mounted on the Containment Drum Shoulders!
    for di, (ang_d, z_d, r_d) in enumerate([
        (38.0,  46.0, 44.5),
        (142.0, -45.0, 44.5),
        (218.0,  46.0, 44.5),
        (322.0, -45.0, 44.5),
    ]):
        ar = math.radians(ang_d)
        pos_d = (math.cos(ar) * r_d, math.sin(ar) * r_d, z_d)
        aim_d = (math.cos(ar), math.sin(ar), 0.25 if z_d > 0 else -0.25)
        add_parabolic_dish(bm, pos_d, aim_d, radius=8.5, mat_dish=m_steel, mat_dark=m_dark)

    # =========================================================================
    # 3. DISTINCT SCULPTED UPPER NORTH POWER REGULATOR TOWER (Z = +52 .. +220)
    # =========================================================================
    north_prof = [
        (30.5,  52.0),
        (25.5,  56.0),
        (24.5, 126.0),
        (29.0, 130.0),
        (29.0, 138.0),
        (21.5, 144.0),
        (19.5, 188.0),
        (28.0, 198.0),
        (39.0, 208.0),
        (46.0, 220.0),
    ]
    add_lathe_profile(bm, north_prof, segs=32, mat_idx=m_dark, cap_bot=False, cap_top=True, smooth=True)

    # 6 Stacked Sculpted Copper-Bronze & Steel Toroidal Power Regulator Coils (Z = +62 .. +122)!
    for ci, cz in enumerate((62.0, 74.0, 86.0, 98.0, 110.0, 122.0)):
        c_mat = m_copper if ci % 2 == 0 else m_steel
        r_coil = 32.5 if ci % 2 == 0 else 30.2
        add_lathe_profile(
            bm,
            [
                (24.2, cz - 3.6),
                (r_coil - 1.6, cz - 3.4),
                (r_coil, cz - 1.8),
                (r_coil, cz + 1.8),
                (r_coil - 1.6, cz + 3.4),
                (24.2, cz + 3.6),
            ],
            segs=32,
            mat_idx=c_mat,
            cap_bot=False,
            cap_top=False,
            smooth=True,
        )
        # Subtle recessed cyan/amber cooling vent grid between coils!
        if ci < 5:
            vz = cz + 6.0
            add_lathe_profile(
                bm,
                [(25.8, vz - 1.0), (25.8, vz + 1.0)],
                segs=32,
                mat_idx=m_cyan if ci % 2 == 0 else m_amber,
                cap_bot=False,
                cap_top=False,
                smooth=True,
            )

    # 8 Vertical Dark Stator Spines + 8 Sweeping Flanged Copper Energy Conduits arcing from Regulator to Reactor!
    for ei in range(8):
        ea = math.radians(22.5 + ei * 45.0)
        ca, sa = math.cos(ea), math.sin(ea)
        # Vertical stator spine clamping the 6 regulator coils
        sm = mathutils.Matrix.Translation((ca * 31.8, sa * 31.8, 92.0)) @ mathutils.Matrix.Rotation(ea, 4, "Z")
        add_box_mat(bm, sm, (4.2, 3.2, 68.0), m_dark, bevel_w=0.40)

        # Sweeping flanged copper energy conduit arcing outward from upper regulator down into reactor drum!
        p0 = (ca * 27.5, sa * 27.5, 118.0)
        p1 = (ca * 42.5, sa * 42.5, 112.0)
        p2 = (ca * 45.0, sa * 45.0,  68.0)
        p3 = (ca * 36.5, sa * 36.5,  48.0)
        add_swept_flanged_pipe(bm, p0, p1, p2, p3, radius=2.1, path_segs=18, circ_segs=18, mat_pipe=m_copper, mat_flange=m_dark, flange_every=4)

        # Upper polar spine vertical coolant pipe stacks (Z = +134 .. +206)
        add_cyl(bm, 1.9, 1.9, 72.0, segs=14, pos=(ca * 24.5, sa * 24.5, 170.0), mat_idx=m_pipe, smooth=True)

    # North Tower Cantilevered Observation Catwalk at Z = +134
    segs_nc = 24
    for k in range(segs_nc):
        a0 = (k / float(segs_nc)) * math.tau
        a1 = ((k + 1) / float(segs_nc)) * math.tau
        am = 0.5 * (a0 + a1)
        add_box(bm, (12.0, 35.0 * (a1 - a0) * 1.05, 1.4), (math.cos(am) * 35.0, math.sin(am) * 35.0, 134.0), (0, 0, am), m_grate)
        if k % 2 == 0:
            add_strut_between(
                bm,
                (math.cos(am) * 40.0, math.sin(am) * 40.0, 133.0),
                (math.cos(am) * 26.0, math.sin(am) * 26.0, 122.0),
                1.2,
                1.4,
                mat_idx=m_steel,
            )

    # =========================================================================
    # 4. INCOMPLETE DS2 SPHERICAL SKELETAL CATHEDRAL (R = 216 .. 234m)
    #    12 Open-Work I-Beam Meridian Truss Ribs (SKIPPING |X| < 96 Flight Axis!)
    # =========================================================================
    r_in_s = 216.0
    r_out_s = 234.0
    # 12 meridian angles around Z (x = R*sin(th), y = R*cos(th)):
    # closest to +-Y axis are +-28 deg & +-152 deg -> |X| = 216*sin(28) = 101.4m > 90m!
    meridian_degs = [28.0, 52.0, 76.0, 104.0, 128.0, 152.0, -28.0, -52.0, -76.0, -104.0, -128.0, -152.0]
    n_el = 12
    el_min = math.radians(-70.0)
    el_max = math.radians(70.0)

    for m_deg in meridian_degs:
        th = math.radians(m_deg)
        st, ct = math.sin(th), math.cos(th)
        in_pts = []
        out_pts = []
        for k in range(n_el + 1):
            el = el_min + (el_max - el_min) * (k / float(n_el))
            ce, se = math.cos(el), math.sin(el)
            in_pts.append((st * r_in_s * ce, ct * r_in_s * ce, r_in_s * se))
            out_pts.append((st * r_out_s * ce, ct * r_out_s * ce, r_out_s * se))
        for k in range(n_el):
            # Inner & outer structural I-beam chords
            add_ibeam_between(bm, in_pts[k], in_pts[k + 1], 6.4, 5.2, 1.1, 1.5, mat_idx=m_steel)
            add_ibeam_between(bm, out_pts[k], out_pts[k + 1], 7.4, 5.8, 1.2, 1.6, mat_idx=m_dark)
            # Radial cross-web strut + diagonal space-frame truss brace!
            add_strut_between(bm, in_pts[k], out_pts[k], 3.2, 3.2, mat_idx=m_dark)
            if k % 2 == 0:
                add_strut_between(bm, in_pts[k], out_pts[k + 1], 2.4, 2.4, mat_idx=m_steel)
            else:
                add_strut_between(bm, out_pts[k], in_pts[k + 1], 2.4, 2.4, mat_idx=m_steel)
        add_strut_between(bm, in_pts[-1], out_pts[-1], 3.2, 3.2, mat_idx=m_dark)

    # Polar Crown Superstructure Hubs at Z = -206 & Z = +206 connecting all 12 ribs to Polar Column
    for pz_sign in (-1.0, 1.0):
        pz = pz_sign * 206.0
        r_hub = r_in_s * math.cos(math.radians(70.0))  # ~73.9m
        segs_h = 24
        for k in range(segs_h):
            a0 = (k / float(segs_h)) * math.tau
            a1 = ((k + 1) / float(segs_h)) * math.tau
            add_ibeam_between(
                bm,
                (math.sin(a0) * r_hub, math.cos(a0) * r_hub, pz),
                (math.sin(a1) * r_hub, math.cos(a1) * r_hub, pz),
                7.0,
                7.5,
                1.4,
                1.8,
                mat_idx=m_dark,
            )
            if k % 3 == 0:
                add_ibeam_between(
                    bm,
                    (math.sin(a0) * 42.0, math.cos(a0) * 42.0, pz),
                    (math.sin(a0) * r_hub, math.cos(a0) * r_hub, pz),
                    5.2,
                    6.0,
                    1.1,
                    1.4,
                    mat_idx=m_steel,
                )

    # Concentric Horizontal Pipe Galleries & Ring Girders (full 360 at Z=+-150, +-96; lateral-only at Z=+-40, 0!)
    gallery_specs = [
        (-152.0, True),
        ( -96.0, True),
        ( -40.0, False),
        (   0.0, False),
        (  40.0, False),
        (  96.0, True),
        ( 152.0, True),
    ]
    for gz, full_ring in gallery_specs:
        r_ring = math.sqrt(max(100.0, r_in_s ** 2 - gz * gz))
        segs_r = 28
        for k in range(segs_r):
            a0 = (k / float(segs_r)) * math.tau
            a1 = ((k + 1) / float(segs_r)) * math.tau
            am = 0.5 * (a0 + a1)
            xm = math.sin(am) * r_ring
            # Skip front/rear flight channel portals (|X| < 96) on mid-height galleries!
            if not full_ring and abs(xm) < 96.0:
                continue
            p0 = (math.sin(a0) * r_ring, math.cos(a0) * r_ring, gz)
            p1 = (math.sin(a1) * r_ring, math.cos(a1) * r_ring, gz)
            add_ibeam_between(bm, p0, p1, 5.2, 6.2, 1.1, 1.4, mat_idx=m_steel)
            # Twin horizontal coolant pipes riding inside the gallery ring!
            for zp_off in (-3.2, 3.2):
                add_cyl_between(
                    bm,
                    (math.sin(a0) * (r_ring - 4.2), math.cos(a0) * (r_ring - 4.2), gz + zp_off),
                    (math.sin(a1) * (r_ring - 4.2), math.cos(a1) * (r_ring - 4.2), gz + zp_off),
                    1.55,
                    segs=8,
                    mat_idx=m_pipe,
                )

    # Cantilevered Maintenance/Docking Platforms + Dense ILM Greeble Clusters bolted cleanly into horizontal galleries!
    seed_i = 4201
    for sx in (-1.0, 1.0):
        for py in (-78.0, 0.0, 78.0):
            for pz, z_brace in ((-40.0, -96.0), (40.0, 0.0)):
                # Anchor platform deck directly at horizontal gallery Z=+-40, diagonal knee-brace to lower gallery!
                r_wall = math.sqrt(max(100.0, r_in_s ** 2 - pz * pz - py * py))
                r_wall_b = math.sqrt(max(100.0, r_in_s ** 2 - z_brace * z_brace - py * py))
                px_wall = sx * (r_wall + 6.0)
                px_tip = sx * max(154.0, r_wall - 40.0)
                pm_x = 0.5 * (px_wall + px_tip)
                p_len = abs(px_wall - px_tip)
                if p_len < 16.0:
                    continue
                # Heavy cantilevered platform deck + underside girder + anchored knee brackets!
                add_box(bm, (p_len, 34.0, 4.2), (pm_x, py, pz), (0, 0, 0), m_grate)
                add_box(bm, (p_len + 2.0, 36.0, 2.6), (pm_x, py, pz - 2.6), (0, 0, 0), m_dark)
                for dy_s in (-13.0, 13.0):
                    add_strut_between(bm, (px_tip + sx * 3.0, py + dy_s, pz - 2.5), (sx * r_wall_b, py + dy_s, z_brace), 2.4, 2.8, mat_idx=m_steel)
                # Recessed industrial edge beacon light
                add_box(bm, (1.2, 22.0, 1.4), (px_tip - sx * 0.4, py, pz + 0.4), (0, 0, 0), m_amber if pz < 0 else m_cyan)
                # Dense ILM greeble cluster mounted atop the cantilevered platform
                add_greeble_cluster(
                    bm,
                    (pm_x - sx * 4.0, py, pz + 2.2),
                    0.0 if sx < 0 else math.pi,
                    min(26.0, p_len * 0.68),
                    14.0,
                    seed_i,
                    (m_steel, m_dark, m_pipe, m_cyan, m_amber),
                )
                seed_i += 17

    # Massive Entry/Exit Portal Bulkhead Arches at Y = +-206 framing connection to ds2_shaft_module.glb!
    # Clear portal inner opening matches shaft: |X| <= 76, |Z| <= 67!
    for sy in (-1.0, 1.0):
        py = sy * 204.0
        oct_pts = [
            (-62.0, -68.0), ( 62.0, -68.0), ( 78.0, -52.0), ( 78.0,  52.0),
            ( 62.0,  68.0), (-62.0,  68.0), (-78.0,  52.0), (-78.0, -52.0),
        ]
        for k in range(8):
            x0, z0 = oct_pts[k]
            x1, z1 = oct_pts[(k + 1) % 8]
            add_ibeam_between(bm, (x0, py, z0), (x1, py, z1), 12.0, 14.0, 2.6, 3.2, mat_idx=m_dark, up_hint=(0.0, 1.0, 0.0))
        # Subtle recessed portal approach nav lights
        for sx in (-1.0, 1.0):
            add_box(bm, (1.6, 8.0, 16.0), (sx * 76.0, py, 24.0), (0, 0, 0), m_cyan)
            add_box(bm, (1.6, 8.0, 16.0), (sx * 76.0, py, -24.0), (0, 0, 0), m_amber)

    obj = finish_ds2_bmesh("Ds2ReactorChamber", bm, mats, uv_scale=0.014, preserve_custom_uv_mats=(m_core,))
    return obj


# -----------------------------------------------------------------------------
# PART 2: Death Star II Modular Shaft Segment (ds2_shaft_module.glb <= 1.8 MB)
# -----------------------------------------------------------------------------

def build_ds2_shaft_module():
    """145.0m long chamfered octagonal Death Star II superstructure access shaft
    along Blender Y (-> Godot Z). Clear inner bore >= 136m wide x 127m tall
    (every flight point inside |X| <= 65, |Z| <= 62.5 is 100% clear!)."""
    clear_scene()
    mats = build_ds2_material_suite()
    m_steel = 0
    m_dark = 1
    m_pipe = 2
    m_copper = 3
    m_grate = 4
    m_cyan = 6
    m_amber = 7
    m_louver = 8

    bm = bmesh.new()

    mod_len = 145.0
    y0 = -0.5 * mod_len  # -72.5
    y1 =  0.5 * mod_len  # +72.5

    # Chamfered octagonal cross-section (inner rib clearance vs outer bulkhead armor shell)
    # Inner face at flat floor/ceil Z=+-68, walls X=+-76, 45-deg chamfers connecting (+-60, +-68) <-> (+-76, +-52)
    # Outer armor shell sits 10m outward so recessed bays between arches have deep dramatic structural relief!
    oct_in = [
        (-60.0, -68.0), ( 60.0, -68.0),
        ( 76.0, -52.0), ( 76.0,  52.0),
        ( 60.0,  68.0), (-60.0,  68.0),
        (-76.0,  52.0), (-76.0, -52.0),
    ]
    oct_out = [
        (-65.0, -76.5), ( 65.0, -76.5),
        ( 84.5, -57.0), ( 84.5,  57.0),
        ( 65.0,  76.5), (-65.0,  76.5),
        (-84.5,  57.0), (-84.5, -57.0),
    ]

    # 1. Outer Armored Octagonal Shell Panels (8 stepped chamfered faces spanning full 145m)
    for k in range(8):
        p0 = mathutils.Vector((oct_out[k][0], 0.0, oct_out[k][1]))
        p1 = mathutils.Vector((oct_out[(k + 1) % 8][0], 0.0, oct_out[(k + 1) % 8][1]))
        mid = (p0 + p1) * 0.5
        edge = p1 - p0
        elen = edge.length
        # Outward normal in XZ plane
        ang_y = math.atan2(edge.z, edge.x)
        # Rotate box so local X aligns with edge, local Y = length (145m), local Z = thickness (4.0m)
        m = (
            mathutils.Matrix.Translation((mid.x, 0.0, mid.z))
            @ mathutils.Matrix.Rotation(-ang_y, 4, "Y")
        )
        mat_wall = m_steel if (k % 2 == 0) else m_dark
        add_box_mat(bm, m, (elen + 2.5, mod_len, 4.2), mat_wall)

    # 2. 6 Layered Ribbed I-Beam Bulkhead Arches every 24.167m (seamless module tiling!)
    n_ribs = 6
    pitch = mod_len / float(n_ribs)
    rib_ys = [y0 + (i + 0.5) * pitch for i in range(n_ribs)]

    for ri, ry in enumerate(rib_ys):
        for k in range(8):
            ia = (oct_in[k][0], ry, oct_in[k][1])
            ib = (oct_in[(k + 1) % 8][0], ry, oct_in[(k + 1) % 8][1])
            oa = (oct_out[k][0], ry, oct_out[k][1])
            ob = (oct_out[(k + 1) % 8][0], ry, oct_out[(k + 1) % 8][1])
            # Heavy octagonal I-beam inner arch chord
            add_ibeam_between(bm, ia, ib, 6.2, 7.6, 1.5, 1.8, mat_idx=m_dark, up_hint=(0.0, 1.0, 0.0))
            # Corner radial gusset plate connecting inner arch corner to outer shell corner!
            add_strut_between(bm, ia, oa, 5.4, 4.8, mat_idx=m_steel, bevel_w=0.45)

    # 3. Diagonal Girder Cross-Bracing inside Recessed Side Wall, Chamfer & Ceiling Bays!
    for ri in range(n_ribs):
        ry0 = y0 + ri * pitch
        ry1 = y0 + (ri + 1) * pitch
        for k in (1, 2, 3, 5, 6, 7):
            # Mid-depth bay between oct_in and oct_out (leaves inner bore 100% untouched!)
            mx0 = 0.35 * oct_in[k][0] + 0.65 * oct_out[k][0]
            mz0 = 0.35 * oct_in[k][1] + 0.65 * oct_out[k][1]
            kn = (k + 1) % 8
            mx1 = 0.35 * oct_in[kn][0] + 0.65 * oct_out[kn][0]
            mz1 = 0.35 * oct_in[kn][1] + 0.65 * oct_out[kn][1]
            # X-brace girders spanning each 24.17m structural bay
            add_strut_between(bm, (mx0, ry0 + 1.5, mz0), (mx1, ry1 - 1.5, mz1), 2.1, 2.2, mat_idx=m_steel)
            add_strut_between(bm, (mx1, ry0 + 1.5, mz1), (mx0, ry1 - 1.5, mz0), 2.1, 2.2, mat_idx=m_dark)

    # 4. Wall-Mounted Heavy Coolant Pipe Bundles + Bolted Clamp Brackets running full 145m!
    #    Tucked cleanly in the recessed bays along all 4 octagonal chamfers & mid-walls (outside |X| >= 72!)
    pipe_bundles = [
        # (center_x, center_z, normal_angle_deg, pipe_mat)
        (-74.0, -57.0,  45.0, m_pipe),
        ( 74.0, -57.0, 135.0, m_pipe),
        (-74.0,  57.0, -45.0, m_pipe),
        ( 74.0,  57.0, -135.0, m_pipe),
        (-79.5,   0.0,   0.0, m_copper),
        ( 79.5,   0.0, 180.0, m_copper),
    ]
    for bx, bz, bang, pmat in pipe_bundles:
        br = math.radians(bang)
        tx, tz = -math.sin(br), math.cos(br)  # tangent along wall
        # 3-pipe parallel cluster (center heavy + 2 flanking)
        for off, pr in ((0.0, 2.15), (-4.6, 1.35), (4.6, 1.35)):
            px = bx + tx * off
            pz = bz + tz * off
            add_cyl_between(bm, (px, y0, pz), (px, y1, pz), pr, segs=16, mat_idx=pmat, smooth=True)
        # Heavy bolted pipe clamp brackets at every bulkhead arch!
        for ry in rib_ys:
            cm = mathutils.Matrix.Translation((bx, ry, bz)) @ mathutils.Matrix.Rotation(-br, 4, "Y")
            add_box_mat(bm, cm, (5.4, 4.2, 13.5), m_dark, bevel_w=0.35)

    # 5. Recessed Floor & Ceiling Deck Grates + Dense Greeble Panels (Z = -75..-69 and +69..+75)!
    # Floor & ceiling longitudinal heavy deck catwalk rails flanking central grated machinery trench
    for sz_s in (-1.0, 1.0):
        z_grate = sz_s * 71.2
        # Central slotted grate deck spanning X in [-44, +44], recessed behind inner rib face (68m)!
        add_box(bm, (86.0, mod_len, 2.2), (0.0, 0.0, z_grate), (0, 0, 0), m_grate)
        # Flanking heavy longitudinal I-beam stringer rails at X = +-46
        for sx in (-1.0, 1.0):
            add_ibeam_between(bm, (sx * 46.0, y0, sz_s * 70.0), (sx * 46.0, y1, sz_s * 70.0), 4.6, 5.4, 1.1, 1.4, mat_idx=m_steel)
        # Dense recessed floor/ceiling machinery greeble bays between every pair of ribs!
        for ri in range(n_ribs):
            ym = y0 + (ri + 0.5) * pitch
            for sx in (-1.0, 1.0):
                # Stepped machinery boxes & capacitor drums tucked cleanly between X=22..56, Z=71..74 (strictly outside |Z|<=68!)
                add_box(bm, (22.0, 14.5, 4.6), (sx * 32.0, ym, sz_s * 72.8), (0, 0, 0), m_steel if (ri % 2 == 0) else m_dark, bevel_w=0.45)
                add_box(bm, (12.0, 9.5, 3.8), (sx * 14.0, ym + (3.5 if ri % 2 == 0 else -3.5), sz_s * 72.4), (0, 0, 0), m_dark, bevel_w=0.35)
                add_cyl(
                    bm,
                    2.6,
                    2.6,
                    12.5,
                    segs=14,
                    pos=(sx * 54.0, ym, sz_s * 71.8),
                    rot=(math.radians(90.0), 0.0, 0.0),
                    mat_idx=m_pipe,
                    smooth=True,
                )

    # 6. Narrow Recessed Amber (lower) & Cyan (upper) Navigation Guide Strips!
    #    Tucked cleanly INSIDE beveled dark armored housings (NO thick flat neon slabs!)
    for sx in (-1.0, 1.0):
        # Upper electric-cyan recessed navigation cove (X=+-76.4, Z=+36.0)
        add_box(bm, (2.2, mod_len, 3.2), (sx * 76.6, 0.0, 36.0), (0, 0, 0), m_louver, bevel_w=0.22)
        add_box(bm, (0.5, mod_len, 1.05), (sx * 75.5, 0.0, 36.0), (0, 0, 0), m_cyan)
        # Lower warm-amber recessed navigation cove (X=+-76.4, Z=-36.0)
        add_box(bm, (2.2, mod_len, 3.2), (sx * 76.6, 0.0, -36.0), (0, 0, 0), m_louver, bevel_w=0.22)
        add_box(bm, (0.5, mod_len, 1.05), (sx * 75.5, 0.0, -36.0), (0, 0, 0), m_amber)
        # Subtle recessed rib-mounted vertical marker slits at every 2nd arch
        for ri in (0, 2, 4):
            ry = rib_ys[ri]
            add_box(bm, (0.7, 1.2, 14.0), (sx * 73.2, ry, 0.0), (0, 0, 0), m_louver)
            add_box(bm, (0.3, 0.65, 12.2), (sx * 72.8, ry, 0.0), (0, 0, 0), m_cyan if ri % 4 == 0 else m_amber)

    obj = finish_ds2_bmesh("Ds2ShaftModule", bm, mats, uv_scale=0.018)
    return obj


# -----------------------------------------------------------------------------
# Studio EEVEE Close-Up Preview Renderer
# -----------------------------------------------------------------------------

def _setup_render_scene(bg_col=(0.008, 0.011, 0.018)):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 576
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = 0.20

    world = bpy.data.worlds.new("Ds2AuditWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (*bg_col, 1.0)
        bg.inputs["Strength"].default_value = 0.25
    return scene


def _add_point_light(name, loc, energy, color=(1.0, 1.0, 1.0), radius=8.0):
    ld = bpy.data.lights.new(name, type="POINT")
    ld.energy = energy
    ld.color = color
    ld.shadow_soft_size = radius
    lo = bpy.data.objects.new(name, ld)
    lo.location = loc
    bpy.context.collection.objects.link(lo)
    return lo


def _render_view(cam_loc, target, lens_mm, out_png, clip_end=4000.0):
    scene = bpy.context.scene
    cd = bpy.data.cameras.new("Ds2Cam")
    cd.lens = lens_mm
    cd.clip_start = 0.5
    cd.clip_end = clip_end
    co = bpy.data.objects.new("Ds2Cam", cd)
    co.location = cam_loc
    direction = mathutils.Vector(target) - mathutils.Vector(cam_loc)
    co.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(co)
    scene.camera = co
    scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(co, do_unlink=True)
    bpy.data.cameras.remove(cd, do_unlink=True)
    print(f"PREVIEW_RENDERED={out_png}")


def render_ds2_chamber_preview():
    _setup_render_scene((0.005, 0.008, 0.014))
    lights = [
        _add_point_light("CoreBlueGlow", (0.0, 62.0, 0.0), 1900000.0, (0.24, 0.76, 1.0), 18.0),
        _add_point_light("NorthTowerKey", (65.0, 105.0, 118.0), 2600000.0, (1.0, 0.80, 0.58), 22.0),
        _add_point_light("LowerShaftRim", (-75.0, 115.0, -108.0), 2600000.0, (0.48, 0.78, 1.0), 22.0),
        _add_point_light("SideCathedralL", (-150.0, 45.0, 35.0), 1800000.0, (0.95, 0.76, 0.52), 25.0),
        _add_point_light("SideCathedralR", (150.0, 45.0, -35.0), 1800000.0, (0.46, 0.78, 1.0), 25.0),
        _add_point_light("PortalBackRim", (0.0, -140.0, 40.0), 1600000.0, (0.60, 0.82, 1.0), 22.0),
    ]
    # Look down unobstructed flight axis framing Lower Polar Shaft + Hypermatter Core + North Power Tower + skeletal ribs!
    _render_view(
        (18.0, 238.0, 10.0),
        (0.0, 0.0, 14.0),
        19.0,
        os.path.join(SCRATCH_AUDIT_DIR, "ds2_reactor_chamber_closeup.png"),
    )
    for l in lights:
        bpy.data.objects.remove(l, do_unlink=True)


def render_ds2_shaft_preview():
    _setup_render_scene((0.006, 0.009, 0.015))
    # Temporarily instance a second shaft tile behind it (-145m along Y) so the tunnel looks deep & continuous!
    base_obj = bpy.data.objects.get("Ds2ShaftModule")
    clone = None
    if base_obj is not None:
        clone = bpy.data.objects.new("Ds2ShaftTile2", base_obj.data)
        clone.location = (0.0, -145.0, 0.0)
        bpy.context.collection.objects.link(clone)

    lights = [
        _add_point_light("ShaftL1", (0.0,  36.0, 28.0), 1600000.0, (0.45, 0.82, 1.0), 14.0),
        _add_point_light("ShaftL2", (0.0, -24.0, -24.0), 1400000.0, (1.0, 0.76, 0.44), 14.0),
        _add_point_light("ShaftL3", (0.0, -96.0, 26.0), 1800000.0, (0.42, 0.82, 1.0), 16.0),
        _add_point_light("ShaftL4", (0.0, -175.0, 0.0), 2400000.0, (0.36, 0.85, 1.0), 18.0),
    ]
    _render_view(
        (10.0, 74.0, 4.0),
        (0.0, -120.0, -2.0),
        24.0,
        os.path.join(SCRATCH_AUDIT_DIR, "ds2_shaft_module_closeup.png"),
    )
    for l in lights:
        bpy.data.objects.remove(l, do_unlink=True)
    if clone is not None:
        bpy.data.objects.remove(clone, do_unlink=True)


def _print_bbox(label, obj):
    vs = obj.data.vertices
    mn = (min(v.co.x for v in vs), min(v.co.y for v in vs), min(v.co.z for v in vs))
    mx = (max(v.co.x for v in vs), max(v.co.y for v in vs), max(v.co.z for v in vs))
    print(
        f"{label}_POLYS={len(obj.data.polygons)} "
        f"BBOX_BLENDER=({mn[0]:.1f}..{mx[0]:.1f}, {mn[1]:.1f}..{mx[1]:.1f}, {mn[2]:.1f}..{mx[2]:.1f})"
    )


def main():
    do_render = "--no-render" not in sys.argv
    os.makedirs(os.path.dirname(OUT_CHAMBER_GLB), exist_ok=True)

    # 1. Build, verify & export ds2_reactor_chamber.glb
    ch_obj = build_ds2_reactor_chamber()
    _print_bbox("DS2_CHAMBER", ch_obj)
    bpy.ops.export_scene.gltf(
        filepath=OUT_CHAMBER_GLB,
        export_format="GLB",
        export_yup=True,
        export_image_format="JPEG",
        export_jpeg_quality=84,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
    )
    mb_c = os.path.getsize(OUT_CHAMBER_GLB) / (1024.0 * 1024.0)
    print(f"EXPORTED_OK={OUT_CHAMBER_GLB} SIZE_MB={mb_c:.2f}")
    if do_render:
        render_ds2_chamber_preview()

    # 2. Build, verify & export ds2_shaft_module.glb
    sh_obj = build_ds2_shaft_module()
    _print_bbox("DS2_SHAFT", sh_obj)
    bpy.ops.export_scene.gltf(
        filepath=OUT_SHAFT_GLB,
        export_format="GLB",
        export_yup=True,
        export_image_format="JPEG",
        export_jpeg_quality=84,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
    )
    mb_s = os.path.getsize(OUT_SHAFT_GLB) / (1024.0 * 1024.0)
    print(f"EXPORTED_OK={OUT_SHAFT_GLB} SIZE_MB={mb_s:.2f}")
    if do_render:
        render_ds2_shaft_preview()


if __name__ == "__main__":
    main()
