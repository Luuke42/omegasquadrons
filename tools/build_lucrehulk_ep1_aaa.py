import bpy
import bmesh
import math
import mathutils
from mathutils.bvhtree import BVHTree
import os
import sys
import tempfile
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# =============================================================================
# Build Film-Reference Episode I Flyable Lucrehulk + CIS Shield Generator (v0.15.0)
#   Exports:
#     1) assets/env/lucrehulk_ep1_flyable.glb (<= 6.5 MB)
#     2) assets/env/cis_shield_generator.glb  (<= 1.2 MB)
#   Preserves 100% untouched exterior shell of assets/fotg/lucrehulk.glb
#   (0 exterior-visible faces deleted, buried-only bulkhead carving),
#   CORE_CENTER = (0.0, -3.0, -5.0), CORE_DOME_R = 33.2,
#   EXTERIOR_PROTRUSION_VERTS = 0, FLIGHT_PATH_OBSTRUCTIONS = 0.
#   Strictly 7-bit ASCII.
# =============================================================================

REPO_ROOT = r"C:\Users\roese\Documents\godot-squadrons"
SRC_GLB = os.path.join(REPO_ROOT, "assets", "fotg", "lucrehulk.glb")
OUT_LUCRE_GLB = os.path.join(REPO_ROOT, "assets", "env", "lucrehulk_ep1_flyable.glb")
OUT_SHIELD_GLB = os.path.join(REPO_ROOT, "assets", "env", "cis_shield_generator.glb")

DS_ALBEDO = os.path.join(REPO_ROOT, "assets", "textures", "deathstar_hull_albedo.jpg")
DS_NORMAL = os.path.join(REPO_ROOT, "assets", "textures", "deathstar_hull_normal.jpg")
DS_ROUGH = os.path.join(REPO_ROOT, "assets", "textures", "deathstar_hull_roughness.jpg")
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

CORE_CENTER = (0.0, -3.0, -5.0)
CORE_DOME_R = 33.2

_CACHE_ARR = {}
_CACHE_IMG = {}


# -----------------------------------------------------------------------------
# PBR Texture Synthesis (Albedo + Normal + Packed ORM + Emissive)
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


def _height_to_normal(h_map, strength=2.8):
    # Sobel-like periodic gradient -> tangent-space OpenGL normal map
    gx = np.roll(h_map, -1, axis=1) - np.roll(h_map, 1, axis=1)
    gy = np.roll(h_map, -1, axis=0) - np.roll(h_map, 1, axis=0)
    nx = -gx * strength
    ny = gy * strength
    nz = np.ones_like(h_map)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    nrm = np.stack([nx * inv_len * 0.5 + 0.5, ny * inv_len * 0.5 + 0.5, nz * inv_len * 0.5 + 0.5], axis=-1)
    return np.clip(nrm * 255.0, 0, 255).astype(np.uint8)


def _blend_normals(n1_f, n2_f, w2=0.5):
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
    metallic=0.72,
    roughness=0.40,
    normal_strength=0.85,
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


def make_accent_mat(name, base_col, metallic=0.25, roughness=0.30, emit_col=None, emit_str=0.0):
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


def synth_hull_pbr(
    prefix,
    tint_rgb,
    src_a=DS_ALBEDO,
    src_n=DS_NORMAL,
    src_r=DS_ROUGH,
    size=512,
    met_base=0.74,
    met_var=0.14,
    rough_lo=0.28,
    rough_hi=0.56,
    normal_strength=0.85,
    brushed=False,
    add_slit_emi=False,
    emi_rgb=(1.0, 0.56, 0.14),
    emi_str=1.8,
):
    a_arr = _load_arr(src_a, size, gray=False)
    n_arr = _load_arr(src_n, size, gray=False)
    r_arr = _load_arr(src_r, size, gray=True)
    m_arr = _load_arr(MICRO_ALBEDO, size, gray=True)

    luma = 0.299 * a_arr[:, :, 0] + 0.587 * a_arr[:, :, 1] + 0.114 * a_arr[:, :, 2]
    # Add fine panel grain & brushed streaks if metallic pipe/trim
    if brushed:
        rng = np.random.default_rng(abs(hash(prefix)) % 99991)
        streaks = rng.normal(0.0, 0.06, (size, 1)).astype(np.float32)
        streaks = np.repeat(streaks, size, axis=1)
        band_y = np.sin(np.linspace(0, math.tau * 8.0, size, dtype=np.float32))[:, None] * 0.04
        detail = np.clip(0.55 + (m_arr - 0.5) * 0.55 + streaks + band_y, 0.18, 1.0)
        alb = np.clip(detail[:, :, None] * np.array(tint_rgb, dtype=np.float32)[None, None, :] * 1.18, 0.0, 1.0)
        # Subtle heat-patina / oil dark bands along pipe seams
        seam_mask = np.repeat(((np.arange(size) % 128) < 4).astype(np.float32)[:, None], size, axis=1)
        alb *= (1.0 - seam_mask[:, :, None] * 0.32)
        h_n = np.clip(detail - seam_mask * 0.35, 0.0, 1.0)
        n_u8 = _blend_normals(_load_arr(MICRO_NORMAL, size, gray=False), _height_to_normal(h_n, 2.5) / 255.0, 0.55)
        rough = np.clip(rough_lo + (1.0 - detail) * (rough_hi - rough_lo) + seam_mask * 0.16, 0.14, 0.88)
        met = np.clip(met_base - seam_mask * 0.22 + (detail - 0.5) * met_var, 0.10, 0.96)
        ao = np.clip(1.0 - seam_mask * 0.35, 0.55, 1.0)
    else:
        tint = np.array(tint_rgb, dtype=np.float32)[None, None, :]
        # Combine base hull texture + micro metal grit + crevice AO darkening
        crevice = np.clip((luma - 0.14) / 0.72, 0.25, 1.0)
        alb = np.clip((0.14 + a_arr * 1.08) * tint * (0.86 + m_arr[:, :, None] * 0.28), 0.0, 1.0)
        n_u8 = _blend_normals(n_arr, _load_arr(MICRO_NORMAL, size, gray=False), 0.28)
        rough = np.clip(rough_lo + r_arr * (rough_hi - rough_lo) + (1.0 - m_arr) * 0.08, 0.18, 0.90)
        met = np.clip(met_base + (luma - 0.5) * met_var - (1.0 - crevice) * 0.18, 0.05, 0.95)
        ao = np.clip(0.55 + crevice * 0.45, 0.45, 1.0)

    alb_u8 = (alb * 255.0).astype(np.uint8)
    orm_u8 = np.stack([ao * 255.0, rough * 255.0, met * 255.0], axis=-1).clip(0, 255).astype(np.uint8)

    alb_img = _save_and_load_img(f"{prefix}_albedo.jpg", alb_u8, non_color=False, quality=84)
    nrm_key = (src_n, size, brushed)
    if nrm_key in _CACHE_IMG and _CACHE_IMG[nrm_key] is not None:
        nrm_img = _CACHE_IMG[nrm_key]
    else:
        nrm_img = _save_and_load_img(f"{prefix}_normal.jpg", n_u8, non_color=True, quality=82)
        _CACHE_IMG[nrm_key] = nrm_img
    orm_img = _save_and_load_img(f"{prefix}_orm.jpg", orm_u8, non_color=True, quality=82)

    emi_img = None
    if add_slit_emi:
        # Subtle narrow architectural indicator slits aligned to panel grid
        emi = np.zeros((size, size, 3), dtype=np.float32)
        rng = np.random.default_rng(abs(hash(prefix + "_emi")) % 99991)
        for _ in range(36):
            rx = int(rng.integers(2, 16)) * (size // 16) + 8
            ry = int(rng.integers(2, 16)) * (size // 16) + 10
            rw = int(rng.integers(6, 22))
            rh = int(rng.integers(2, 4))
            col = np.array(emi_rgb, dtype=np.float32) * float(rng.uniform(0.55, 1.0))
            emi[ry : min(size, ry + rh), rx : min(size, rx + rw)] = col
        emi_img = _save_and_load_img(f"{prefix}_emi.jpg", (np.clip(emi, 0, 1) * 255).astype(np.uint8), False, 85)

    return build_pbr_mat(
        prefix,
        alb_img,
        nrm_img=nrm_img,
        orm_img=orm_img,
        emi_img=emi_img,
        normal_strength=normal_strength,
        emit_strength=emi_str if add_slit_emi else 0.0,
    )


def synth_hangar_deck_pbr(prefix="Ep1HangarDeck", size=1024):
    """Dedicated high-detail Trade Federation hangar deck texture with flush painted
    runway lane dashes, weathered amber chevron hazard stripes, bolted plating & oil scuffs."""
    im = Image.new("RGB", (size, size), (42, 46, 50))
    dr = ImageDraw.Draw(im)
    h_im = Image.new("L", (size, size), 140)
    hdr = ImageDraw.Draw(h_im)
    paint_mask = Image.new("L", (size, size), 0)
    pdr = ImageDraw.Draw(paint_mask)

    rng = np.random.default_rng(1999)
    # Interlocking armor deck tiles across U (width) and V (length)
    cols = 16
    rows = 16
    cw = size // cols
    rh = size // rows
    for gy in range(rows):
        for gx in range(cols):
            x0, y0 = gx * cw, gy * rh
            x1, y1 = x0 + cw - 1, y0 + rh - 1
            dv = int(rng.integers(-10, 12))
            c = (max(24, 46 + dv), max(26, 50 + dv), max(28, 54 + dv))
            dr.rectangle([x0 + 1, y0 + 1, x1 - 1, y1 - 1], fill=c)
            dr.rectangle([x0, y0, x1, y1], outline=(30, 33, 37), width=1)
            hdr.rectangle([x0 + 1, y0 + 1, x1 - 1, y1 - 1], fill=int(146 + dv * 0.6))
            hdr.rectangle([x0, y0, x1, y1], outline=96, width=1)
            # Corner bolts
            for bx, by in ((x0 + 7, y0 + 7), (x1 - 7, y0 + 7), (x0 + 7, y1 - 7), (x1 - 7, y1 - 7)):
                dr.ellipse([bx - 2, by - 2, bx + 2, by + 2], fill=(28, 31, 35))
                hdr.ellipse([bx - 2, by - 2, bx + 2, by + 2], fill=190)

    # Recessed drainage grate trenches near edges (u ~ 0.14 and 0.86)
    for gx_f in (0.145, 0.855):
        gx0 = int(size * (gx_f - 0.018))
        gx1 = int(size * (gx_f + 0.018))
        dr.rectangle([gx0, 0, gx1, size], fill=(22, 24, 27))
        hdr.rectangle([gx0, 0, gx1, size], fill=45)
        for yy in range(0, size, 12):
            dr.rectangle([gx0 + 3, yy, gx1 - 3, yy + 5], fill=(54, 58, 63))
            hdr.rectangle([gx0 + 3, yy, gx1 - 3, yy + 5], fill=135)

    # Worn yellow-amber hazard chevron edge stripes (u ~ 0.075 and 0.925)
    for u_c in (0.075, 0.925):
        x0 = int(size * (u_c - 0.022))
        x1 = int(size * (u_c + 0.022))
        dr.rectangle([x0, 0, x1, size], fill=(162, 108, 28))
        pdr.rectangle([x0, 0, x1, size], fill=210)
        # Diagonal dark hazard chevrons
        step = 48
        for yy in range(-size, size * 2, step):
            poly = [(x0, yy), (x1, yy + 22), (x1, yy + 38), (x0, yy + 16)]
            dr.polygon(poly, fill=(32, 34, 38))
            pdr.polygon(poly, fill=30)
        # Crisp thin flanking border line
        dr.rectangle([x0 - 4, 0, x0 - 2, size], fill=(150, 102, 28))
        dr.rectangle([x1 + 2, 0, x1 + 4, size], fill=(150, 102, 28))

    # Flush off-white runway centerline & flanking taxi lane dashes (u = 0.34, 0.50, 0.66)
    for u_c, w_f, dash_len, gap_len, col_l in [
        (0.34, 0.010, 190, 150, (166, 168, 164)),
        (0.50, 0.016, 260, 252, (186, 184, 174)),
        (0.66, 0.010, 190, 150, (166, 168, 164)),
    ]:
        x0 = int(size * (u_c - w_f))
        x1 = int(size * (u_c + w_f))
        yy = 48
        while yy < size:
            y_end = min(size - 24, yy + dash_len)
            dr.rectangle([x0, yy, x1, y_end], fill=col_l)
            pdr.rectangle([x0, yy, x1, y_end], fill=220)
            yy += dash_len + gap_len

    # Blend micro-metal wear, repulsor scorch grime & chipped paint edges
    base_arr = np.asarray(im, dtype=np.float32) / 255.0
    pm_arr = np.asarray(paint_mask, dtype=np.float32) / 255.0
    h_arr = np.asarray(h_im, dtype=np.float32) / 255.0
    micro = _load_arr(MICRO_ALBEDO, size, gray=True)
    ds_r = _load_arr(DS_ROUGH, size, gray=True)

    # Scuffing chips away paint randomly where micro noise is low
    chip = np.clip((micro - 0.24) * 3.8, 0.0, 1.0)
    scuff = 0.78 + 0.36 * micro
    # Center corridor soot / thruster darkening
    u_lin = np.linspace(0.0, 1.0, size, dtype=np.float32)[None, :]
    corridor_grime = 1.0 - 0.14 * np.exp(-((u_lin - 0.5) / 0.22) ** 2) * (1.0 - micro * 0.6)
    metal_base = np.array([0.16, 0.18, 0.20], dtype=np.float32)[None, None, :] * scuff[:, :, None]
    eff_paint = pm_arr * chip
    alb = base_arr * (1.0 - pm_arr[:, :, None]) * scuff[:, :, None] + (
        base_arr * eff_paint[:, :, None] + metal_base * (pm_arr - eff_paint)[:, :, None]
    )
    alb = np.clip(alb * corridor_grime[:, :, None], 0.0, 1.0)

    rough = np.clip(0.32 + ds_r * 0.24 + eff_paint * 0.28 + (1.0 - micro) * 0.12, 0.24, 0.92)
    met = np.clip((0.68 - eff_paint * 0.58) * (0.85 + micro * 0.2), 0.05, 0.85)
    ao = np.clip(0.65 + h_arr * 0.35, 0.45, 1.0)

    n_small = 512
    h_small = np.asarray(h_im.resize((n_small, n_small), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    n_u8 = _blend_normals(_height_to_normal(h_small, 3.6) / 255.0, _load_arr(MICRO_NORMAL, n_small, gray=False), 0.35)
    orm_img_pil = Image.fromarray(np.stack([ao * 255, rough * 255, met * 255], axis=-1).clip(0, 255).astype(np.uint8), "RGB")
    orm_small = np.asarray(orm_img_pil.resize((n_small, n_small), Image.Resampling.LANCZOS), dtype=np.uint8)

    alb_img = _save_and_load_img(f"{prefix}_albedo.jpg", (alb * 255).astype(np.uint8), False, 86)
    nrm_img = _save_and_load_img(f"{prefix}_normal.jpg", n_u8, True, 84)
    orm_img = _save_and_load_img(f"{prefix}_orm.jpg", orm_small, True, 84)
    return build_pbr_mat(prefix, alb_img, nrm_img=nrm_img, orm_img=orm_img, normal_strength=0.92)


def synth_reactor_plasma_pbr(prefix="Ep1ReactorPlasma", size=512, fiery=True):
    """Incandescent Episode I fiery-amber/orange plasma chamber texture with turbulent
    filaments and horizontal magnetic containment bands."""
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / float(size)
    micro = _load_arr(MICRO_ALBEDO, size, gray=True)
    # Multi-frequency plasma turbulence
    w1 = 0.5 + 0.5 * np.sin((yy * 14.0 + micro * 1.4) * math.tau)
    w2 = 0.5 + 0.5 * np.sin((xx * 6.0 - yy * 9.0 + micro * 2.2) * math.tau)
    bands = 0.72 + 0.28 * np.sin(yy * 22.0 * math.tau) ** 2
    # Hot core center band along height
    v_glow = np.exp(-((yy - 0.5) / 0.38) ** 2)
    plasma = np.clip((0.36 + 0.42 * w1 + 0.22 * w2) * bands * (0.58 + 0.42 * v_glow), 0.0, 1.0)

    if fiery:
        c_deep = np.array([0.48, 0.06, 0.005], dtype=np.float32)
        c_mid = np.array([1.00, 0.30, 0.015], dtype=np.float32)
        c_hot = np.array([1.00, 0.78, 0.22], dtype=np.float32)
    else:
        c_deep = np.array([0.04, 0.34, 0.82], dtype=np.float32)
        c_mid = np.array([0.20, 0.78, 1.00], dtype=np.float32)
        c_hot = np.array([0.84, 0.96, 1.00], dtype=np.float32)

    t1 = np.clip(plasma * 1.65, 0.0, 1.0)[:, :, None]
    t2 = np.clip((plasma - 0.58) * 2.3, 0.0, 1.0)[:, :, None]
    col = c_deep * (1.0 - t1) + c_mid * t1
    col = col * (1.0 - t2) + c_hot * t2
    u8 = (np.clip(col, 0.0, 1.0) * 255.0).astype(np.uint8)
    img = _save_and_load_img(f"{prefix}_emi.jpg", u8, False, 86)
    return build_pbr_mat(prefix, img, emi_img=img, metallic=0.05, roughness=0.22, emit_strength=2.2)


def synth_bridge_window_pbr(prefix="Ep1BridgeWindow", size=512):
    """Dark armored viewport glass with recessed warm interior bridge consoles and cool cyan holo depth."""
    alb = np.zeros((size, size, 3), dtype=np.float32)
    emi = np.zeros((size, size, 3), dtype=np.float32)
    alb[:, :] = np.array([0.04, 0.06, 0.08], dtype=np.float32)

    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / float(size)
    # Interior ceiling light strip + floor bounce + console banks
    ceil_glow = np.exp(-((yy - 0.18) / 0.09) ** 2) * 0.55
    console_band = np.exp(-((yy - 0.72) / 0.14) ** 2) * (0.45 + 0.55 * (0.5 + 0.5 * np.sin(xx * 24.0)))
    holo_cyan = np.exp(-((yy - 0.48) / 0.22) ** 2) * (0.35 + 0.35 * np.cos(xx * 18.0))
    # Subtle window pane vertical framing shadow
    mullion_shadow = 0.65 + 0.35 * np.abs(np.sin(xx * math.pi * 6.0))

    warm = np.array([1.0, 0.64, 0.24], dtype=np.float32)[None, None, :]
    cyan = np.array([0.18, 0.74, 0.96], dtype=np.float32)[None, None, :]
    emi = (warm * (console_band[:, :, None] * 0.85 + ceil_glow[:, :, None] * 0.35) + cyan * holo_cyan[:, :, None] * 0.72) * mullion_shadow[:, :, None]
    # Crisp console button pips
    rng = np.random.default_rng(7711)
    for _ in range(90):
        px = int(rng.integers(12, size - 12))
        py = int(rng.integers(int(size * 0.60), int(size * 0.86)))
        pw = int(rng.integers(4, 14))
        ph = int(rng.integers(2, 5))
        c = np.array([1.0, 0.72, 0.22], dtype=np.float32) if rng.random() < 0.55 else np.array([0.28, 0.88, 1.0], dtype=np.float32)
        emi[py : py + ph, px : px + pw] = c * 1.1

    alb_img = _save_and_load_img(f"{prefix}_alb.jpg", (np.clip(alb + emi * 0.35, 0, 1) * 255).astype(np.uint8), False, 86)
    emi_img = _save_and_load_img(f"{prefix}_emi.jpg", (np.clip(emi, 0, 1) * 255).astype(np.uint8), False, 86)
    return build_pbr_mat(prefix, alb_img, emi_img=emi_img, metallic=0.18, roughness=0.14, emit_strength=1.85)


def synth_cis_emitter_pbr(prefix="CisEmitterCyan", size=512):
    """High-tech cyan deflector emitter matrix texture with crisp horizontal scan-bars."""
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / float(size)
    bars = 0.55 + 0.45 * np.sin(yy * 28.0 * math.tau) ** 2
    cells = 0.78 + 0.22 * np.cos(xx * 14.0 * math.tau) ** 2
    center_hot = 0.65 + 0.35 * np.exp(-((xx - 0.5) / 0.35) ** 2)
    val = np.clip(bars * cells * center_hot, 0.0, 1.0)
    c_lo = np.array([0.05, 0.38, 0.65], dtype=np.float32)[None, None, :]
    c_hi = np.array([0.55, 0.96, 1.00], dtype=np.float32)[None, None, :]
    col = c_lo * (1.0 - val[:, :, None]) + c_hi * val[:, :, None]
    u8 = (np.clip(col, 0, 1) * 255).astype(np.uint8)
    img = _save_and_load_img(f"{prefix}_emi.jpg", u8, False, 88)
    return build_pbr_mat(prefix, img, emi_img=img, metallic=0.15, roughness=0.20, emit_strength=3.4)


# -----------------------------------------------------------------------------
# Exterior Recolor & Surgical Buried-Only Carving (Preserved 100% from v0.14.3)
# -----------------------------------------------------------------------------

def clear_scene():
    _CACHE_IMG.clear()
    bpy.ops.wm.read_factory_settings(use_empty=True)


def recolor_cw_blue_to_ep1_alloy():
    """Convert Clone Wars CIS blue paint patches into warm Episode I Trade Federation
    silvery-bronze alloy while preserving 100% of crisp panel lines & weathering."""
    for img in list(bpy.data.images):
        nm = img.name.lower()
        if not any(k in nm for k in ("bc", "albedo", "tex_0", "base", "lucrehulk")) or any(
            k in nm for k in ("_n", "normal", "orm", "emi", "_r")
        ):
            continue
        w, h = img.size[0], img.size[1]
        if w < 128 or h < 128:
            continue
        try:
            px = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)
            rgb = px[:, :, :3]
            r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
            luma = 0.299 * r + 0.587 * g + 0.114 * b
            chroma_b = b - np.maximum(r, g)
            blue_mask = np.clip((chroma_b - 0.012) * 16.0, 0.0, 1.0)
            dark_navy = np.clip((b - r * 1.15) * 8.0, 0.0, 1.0) * np.clip(0.45 - luma, 0.0, 1.0) * 3.0
            blue_mask = np.clip(np.maximum(blue_mask, dark_navy), 0.0, 1.0)
            lift = np.where(blue_mask > 0.25, 0.24, 0.0)
            ep1_r = (luma + lift * blue_mask) * 1.03 + 0.015
            ep1_g = (luma + lift * blue_mask) * 0.99 + 0.010
            ep1_b = (luma + lift * blue_mask) * 0.89
            luma_w = np.clip((luma - 0.72) * 4.5, 0.0, 1.0)
            rep_rgb = np.stack([ep1_r, ep1_g, ep1_b], axis=-1)
            warm_rgb = np.stack([r * 1.03, g * 0.99, b * 0.90], axis=-1)
            bm3 = blue_mask[:, :, None]
            out_rgb = warm_rgb * (1.0 - bm3) + rep_rgb * bm3
            out_rgb = out_rgb * (1.0 - luma_w[:, :, None] * 0.35) + np.array([0.48, 0.45, 0.39], dtype=np.float32) * (
                luma_w[:, :, None] * 0.35
            )
            out_rgb = np.clip(out_rgb, 0.0, 1.0)
            out_u8 = (out_rgb[::-1] * 255.0).astype(np.uint8)
            pil_im = Image.fromarray(out_u8, mode="RGB")
            max_dim = 1536
            if max(w, h) > max_dim:
                sc = max_dim / float(max(w, h))
                pil_im = pil_im.resize((int(w * sc), int(h * sc)), Image.Resampling.LANCZOS)
            out_p = os.path.join(TEX_TMP_DIR, f"ep1_{nm.replace(' ', '_').replace('.', '_')}.jpg")
            pil_im.save(out_p, format="JPEG", quality=86)
            new_img = bpy.data.images.load(out_p)
            for mat in bpy.data.materials:
                if not mat.use_nodes:
                    continue
                for n in mat.node_tree.nodes:
                    if n.type == "TEX_IMAGE" and n.image == img:
                        n.image = new_img
            print(f"RECOLORED_EP1_TEX: {img.name} -> {out_p} ({pil_im.size})")
        except Exception as exc:
            print(f"RECOLOR_SKIP {img.name}: {exc}")


def downscale_heavy_textures():
    for img in list(bpy.data.images):
        w, h = img.size[0], img.size[1]
        if max(w, h) <= 1024:
            continue
        nm = img.name.lower()
        if nm.startswith("ep1_"):
            continue
        try:
            sc = 1024.0 / float(max(w, h))
            img.scale(int(w * sc), int(h * sc))
        except Exception:
            pass


def build_combined_bvh(objs):
    bm_all = bmesh.new()
    for obj in objs:
        if obj.type != "MESH":
            continue
        bm_tmp = bmesh.new()
        bm_tmp.from_mesh(obj.data)
        bmesh.ops.transform(bm_tmp, matrix=obj.matrix_world, verts=bm_tmp.verts)
        vmap = {v: bm_all.verts.new(v.co) for v in bm_tmp.verts}
        for f in bm_tmp.faces:
            try:
                bm_all.faces.new([vmap[v] for v in f.verts])
            except ValueError:
                pass
        bm_tmp.free()
    bmesh.ops.triangulate(bm_all, faces=bm_all.faces)
    bvh = BVHTree.FromBMesh(bm_all)
    bm_all.free()
    return bvh


def _bisect_cut_hole_by_tag(bm, tag_layer, tag_val, mw, x_lim, z_min, z_max):
    if not any(f[tag_layer] == tag_val for f in bm.faces):
        return 0
    inv_mw = mw.inverted()
    planes = [
        (mathutils.Vector((-x_lim, 0.0, 0.0)), mathutils.Vector((1.0, 0.0, 0.0))),
        (mathutils.Vector((x_lim, 0.0, 0.0)), mathutils.Vector((-1.0, 0.0, 0.0))),
        (mathutils.Vector((0.0, 0.0, z_min)), mathutils.Vector((0.0, 0.0, 1.0))),
        (mathutils.Vector((0.0, 0.0, z_max)), mathutils.Vector((0.0, 0.0, -1.0))),
    ]
    for p_co_w, p_no_w in planes:
        p_co = inv_mw @ p_co_w
        p_no = (inv_mw.to_3x3() @ p_no_w).normalized()
        tagged_faces = [f for f in bm.faces if f[tag_layer] == tag_val]
        if not tagged_faces:
            break
        geom = list(tagged_faces)
        edges = set()
        verts = set()
        for f in tagged_faces:
            edges.update(f.edges)
            verts.update(f.verts)
        geom.extend(edges)
        geom.extend(verts)
        bmesh.ops.bisect_plane(
            bm,
            geom=geom,
            dist=0.001,
            plane_co=p_co,
            plane_no=p_no,
            clear_inner=False,
            clear_outer=False,
        )
    del_sub = []
    for f in bm.faces:
        if f[tag_layer] != tag_val:
            continue
        wc = mw @ f.calc_center_median()
        if abs(wc.x) <= x_lim + 0.05 and z_min - 0.05 <= wc.z <= z_max + 0.05:
            del_sub.append(f)
    if del_sub:
        bmesh.ops.delete(bm, geom=del_sub, context="FACES")
    return len(del_sub)


def _bisect_cut_ring_z(bm, tag_layer, tag_val, mw, z_min, z_max, r_min, r_max):
    if not any(f[tag_layer] == tag_val for f in bm.faces):
        return 0
    inv_mw = mw.inverted()
    planes = [
        (mathutils.Vector((0.0, 0.0, z_min)), mathutils.Vector((0.0, 0.0, 1.0))),
        (mathutils.Vector((0.0, 0.0, z_max)), mathutils.Vector((0.0, 0.0, -1.0))),
    ]
    for p_co_w, p_no_w in planes:
        p_co = inv_mw @ p_co_w
        p_no = (inv_mw.to_3x3() @ p_no_w).normalized()
        tagged_faces = [f for f in bm.faces if f[tag_layer] == tag_val]
        if not tagged_faces:
            break
        geom = list(tagged_faces)
        edges = set()
        verts = set()
        for f in tagged_faces:
            edges.update(f.edges)
            verts.update(f.verts)
        geom.extend(edges)
        geom.extend(verts)
        bmesh.ops.bisect_plane(
            bm,
            geom=geom,
            dist=0.001,
            plane_co=p_co,
            plane_no=p_no,
            clear_inner=False,
            clear_outer=False,
        )
    del_sub = []
    for f in bm.faces:
        if f[tag_layer] != tag_val:
            continue
        wc = mw @ f.calc_center_median()
        r_xy = math.hypot(wc.x, wc.y)
        if r_min <= r_xy <= r_max and z_min - 0.05 <= wc.z <= z_max + 0.05:
            del_sub.append(f)
    if del_sub:
        bmesh.ops.delete(bm, geom=del_sub, context="FACES")
    return len(del_sub)


def carve_flight_apertures_surgical(ext_bvh):
    total_before = 0
    total_after = 0
    total_eff_removed = 0.0
    for obj in list(bpy.context.scene.objects):
        if obj.type != "MESH":
            continue
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        before_cnt = len(bm.faces)
        total_before += before_cnt
        mw = obj.matrix_world
        nmw = mw.to_3x3().inverted().transposed()
        tag_layer = bm.faces.layers.int.new("cut_tag")

        to_del = []
        n_bisect_rear = 0
        n_bisect_core = 0
        n_bisect_ring = 0

        for f in bm.faces:
            f[tag_layer] = 0
            wc = mw @ f.calc_center_median()
            wn = (nmw @ f.normal).normalized()
            x, y, z = wc.x, wc.y, wc.z
            r_xy = math.hypot(x, y)
            ang_deg = math.degrees(math.atan2(abs(x), -y))
            v_zs = [(mw @ v.co).z for v in f.verts]
            z_lo, z_hi = min(v_zs), max(v_zs)

            in_alcove_endcap = (
                abs(wn.z) < 0.35
                and 52.0 <= ang_deg <= 63.0
                and 124.0 <= r_xy <= 156.5
                and z_lo >= -14.2
                and z_hi <= 2.6
                and abs(x) >= 110.0
                and y <= -58.0
                and abs(wn.x) > 0.70
            )
            in_curved_bulkhead = (
                abs(wn.z) < 0.35
                and 62.0 <= ang_deg <= 172.0
                and 114.0 <= r_xy <= 152.0
                and z_lo <= -14.0
                and z_hi >= 2.0
            )
            in_rear_bridge_tall = abs(wn.y) > 0.70 and 90.0 <= y <= 95.0 and abs(x) <= 17.5
            in_core_rear_cap = (
                abs(wn.y) > 0.45
                and 28.0 <= y <= 39.0
                and abs(x) <= 16.5
                and z_lo <= 5.0
                and z_hi >= -18.0
            )

            if in_alcove_endcap:
                to_del.append(f)
            elif in_curved_bulkhead:
                f[tag_layer] = 3
                n_bisect_ring += 1
            elif in_rear_bridge_tall:
                f[tag_layer] = 1
                n_bisect_rear += 1
            elif in_core_rear_cap:
                f[tag_layer] = 2
                n_bisect_core += 1

        del_direct = len(to_del)
        if to_del:
            bmesh.ops.delete(bm, geom=to_del, context="FACES")

        del_b1 = _bisect_cut_hole_by_tag(bm, tag_layer, 1, mw, x_lim=11.4, z_min=-13.5, z_max=2.0)
        del_b2 = _bisect_cut_hole_by_tag(bm, tag_layer, 2, mw, x_lim=11.4, z_min=-13.5, z_max=2.0)
        del_b3 = _bisect_cut_ring_z(bm, tag_layer, 3, mw, z_min=-14.2, z_max=2.6, r_min=114.0, r_max=150.0)
        bm.faces.layers.int.remove(tag_layer)

        after_cnt = len(bm.faces)
        total_after += after_cnt
        if del_direct or del_b1 or del_b2 or del_b3:
            bm.to_mesh(obj.data)
            obj.data.update()
        bm.free()

        eff_removed = del_direct + 0.5 * (n_bisect_rear + n_bisect_core + n_bisect_ring)
        total_eff_removed += eff_removed
        kept_pct = 100.0 * (before_cnt - eff_removed) / max(1, before_cnt)
        print(
            f"CARVE_MESH {obj.name}: before={before_cnt} after={after_cnt} "
            f"direct_del={del_direct} bisect_ring={n_bisect_ring}(sub_del={del_b3}) "
            f"bisect_rear={n_bisect_rear}(sub_del={del_b1}) "
            f"bisect_core={n_bisect_core}(sub_del={del_b2}) kept_pct={kept_pct:.2f}%"
        )

    tot_pct = 100.0 * (total_before - total_eff_removed) / max(1, total_before)
    print(f"CARVE_TOTAL: before={total_before} after={total_after} kept_pct={tot_pct:.2f}%")
    return tot_pct


# -----------------------------------------------------------------------------
# AAA Hard-Surface Geometry Primitives (Bevels, Flanges, Lathes, Swept Pipes)
# -----------------------------------------------------------------------------

def _tag_faces_of_verts(verts, mat_idx, smooth=False, quad_smooth_only=False):
    seen = set()
    for v in verts:
        for f in v.link_faces:
            if f not in seen:
                seen.add(f)
                f.material_index = mat_idx
                f.smooth = (smooth and len(f.verts) == 4) if quad_smooth_only else smooth


def add_box_mat(bm, mat4, sz, mat_idx=0, bevel_w=0.0):
    """Create an oriented box or cleanly chamfered hard-surface block."""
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


def add_quad_slab(bm, p0, p1, z0, z1, thickness, mat_idx=0, bevel_w=0.0):
    dx = p1[0] - p0[0]
    dy = p1[1] - p0[1]
    length = math.hypot(dx, dy)
    if length < 0.01:
        return
    mx = 0.5 * (p0[0] + p1[0])
    my = 0.5 * (p0[1] + p1[1])
    mz = 0.5 * (z0 + z1)
    yaw = math.atan2(dy, dx)
    add_box(bm, (length, thickness, z1 - z0), (mx, my, mz), (0.0, 0.0, yaw), mat_idx, bevel_w=bevel_w)


def add_lathe_profile(
    bm,
    profile_rz,
    segs=24,
    pos=(0, 0, 0),
    rot=(0, 0, 0),
    mat_idx=0,
    cap_bot=True,
    cap_top=True,
    smooth=True,
    mat_list=None,
    uv_cyl=False,
):
    """Revolve a list of (radius, z) points around local Z. Optional mat_list gives per-segment material."""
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
        r0 = rings[ri]
        r1 = rings[ri + 1]
        mi = mat_list[ri] if (mat_list is not None and ri < len(mat_list)) else mat_idx
        v0 = ri / float(max(1, n_rings - 1))
        v1 = (ri + 1) / float(max(1, n_rings - 1))
        for s in range(segs):
            sn = (s + 1) % segs
            try:
                f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
                f.material_index = mi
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
            f.material_index = mat_list[0] if mat_list else mat_idx
            f.smooth = False
        except ValueError:
            pass
    if cap_top and profile_rz[-1][0] > 1e-4:
        try:
            f = bm.faces.new(list(rings[-1]))
            f.material_index = mat_list[-1] if mat_list else mat_idx
            f.smooth = False
        except ValueError:
            pass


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


def add_strut_between(bm, p0, p1, w, h, mat_idx=0, bevel_w=0.0):
    v0 = mathutils.Vector(p0)
    v1 = mathutils.Vector(p1)
    diff = v1 - v0
    dlen = diff.length
    if dlen < 0.01:
        return
    mid = (v0 + v1) * 0.5
    quat = diff.normalized().to_track_quat("Z", "X")
    m = mathutils.Matrix.Translation(mid) @ quat.to_matrix().to_4x4()
    add_box_mat(bm, m, (w, h, dlen), mat_idx=mat_idx, bevel_w=bevel_w)


def add_cyl_between(bm, p0, p1, r, segs=16, mat_idx=0, smooth=True):
    v0 = mathutils.Vector(p0)
    v1 = mathutils.Vector(p1)
    diff = v1 - v0
    dlen = diff.length
    if dlen < 0.01:
        return
    mid = (v0 + v1) * 0.5
    quat = diff.normalized().to_track_quat("Z", "X")
    m = mathutils.Matrix.Translation(mid) @ quat.to_matrix().to_4x4()
    add_cyl_mat(bm, m, r, r, dlen, segs=segs, mat_idx=mat_idx, cap_ends=True, smooth=smooth)


def add_ibeam_between(bm, p0, p1, width, depth, flange_t, web_t, mat_idx=0, up_hint=(0.0, 0.0, 1.0)):
    """True 3-part structural I-beam connecting p0 -> p1."""
    v0 = mathutils.Vector(p0)
    v1 = mathutils.Vector(p1)
    diff = v1 - v0
    dlen = diff.length
    if dlen < 0.02:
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
    mid = (v0 + v1) * 0.5
    base = mathutils.Matrix.Translation(mid) @ rot_m
    # Central web
    add_box_mat(bm, base, (web_t, depth - flange_t * 1.4, dlen), mat_idx=mat_idx)
    # Top and bottom flanges
    off = 0.5 * (depth - flange_t)
    add_box_mat(bm, base @ mathutils.Matrix.Translation((0.0,  off, 0.0)), (width, flange_t, dlen), mat_idx=mat_idx)
    add_box_mat(bm, base @ mathutils.Matrix.Translation((0.0, -off, 0.0)), (width, flange_t, dlen), mat_idx=mat_idx)


def add_louver_bay(bm, mat4, w, h, d, n_slats, mat_frame, mat_slat, mat_back):
    """Recessed armored ventilation louver bay with outer frame, dark backing, and angled slats."""
    ft = min(w, h) * 0.10
    # Dark interior backing plate
    add_box_mat(bm, mat4 @ mathutils.Matrix.Translation((0.0, -d * 0.42, 0.0)), (w - ft, d * 0.16, h - ft), mat_back)
    # Perimeter frame (clean crisp architectural quads)
    add_box_mat(bm, mat4 @ mathutils.Matrix.Translation((0.0, 0.0,  0.5 * (h - ft))), (w, d, ft), mat_frame)
    add_box_mat(bm, mat4 @ mathutils.Matrix.Translation((0.0, 0.0, -0.5 * (h - ft))), (w, d, ft), mat_frame)
    add_box_mat(bm, mat4 @ mathutils.Matrix.Translation(( 0.5 * (w - ft), 0.0, 0.0)), (ft, d, h - ft * 2.0), mat_frame)
    add_box_mat(bm, mat4 @ mathutils.Matrix.Translation((-0.5 * (w - ft), 0.0, 0.0)), (ft, d, h - ft * 2.0), mat_frame)
    # Angled horizontal slats
    usable_h = h - ft * 2.2
    slat_pitch = usable_h / float(max(1, n_slats))
    tilt = mathutils.Matrix.Rotation(math.radians(32.0), 4, "X")
    for si in range(n_slats):
        sz_off = -0.5 * usable_h + (si + 0.5) * slat_pitch
        sm = mat4 @ mathutils.Matrix.Translation((0.0, -d * 0.06, sz_off)) @ tilt
        add_box_mat(bm, sm, (w - ft * 2.05, d * 0.72, slat_pitch * 0.34), mat_slat)


def _bezier_pt_tan(p0, p1, p2, p3, t):
    u = 1.0 - t
    pt = (u ** 3) * p0 + 3.0 * (u ** 2) * t * p1 + 3.0 * u * (t ** 2) * p2 + (t ** 3) * p3
    tan = (
        3.0 * (u ** 2) * (p1 - p0)
        + 6.0 * u * t * (p2 - p1)
        + 3.0 * (t ** 2) * (p3 - p2)
    )
    if tan.length < 1e-6:
        tan = (p3 - p0)
    return pt, tan.normalized()


def add_swept_flanged_pipe(
    bm,
    p0,
    p1,
    p2,
    p3,
    radius,
    path_segs=26,
    circ_segs=24,
    mat_pipe=8,
    mat_flange=2,
    mat_bellows=9,
    flange_every=4,
    bellows_at=(),
    add_bolts=True,
):
    """Sweep a smooth high-segment cubic Bezier pipe with parallel-transport frames,
    3D bolted collar flanges, and optional corrugated expansion bellows."""
    v0, v1, v2, v3 = map(mathutils.Vector, (p0, p1, p2, p3))
    pts = []
    tans = []
    for i in range(path_segs + 1):
        t = i / float(path_segs)
        pt, tn = _bezier_pt_tan(v0, v1, v2, v3, t)
        pts.append(pt)
        tans.append(tn)

    # Parallel-transport (Bishop) frames along curve
    norms = []
    binorms = []
    ref = mathutils.Vector((0.0, 0.0, 1.0))
    if abs(tans[0].dot(ref)) > 0.92:
        ref = mathutils.Vector((1.0, 0.0, 0.0))
    n0 = (ref - tans[0] * ref.dot(tans[0])).normalized()
    b0 = tans[0].cross(n0).normalized()
    norms.append(n0)
    binorms.append(b0)
    for i in range(1, path_segs + 1):
        axis = tans[i - 1].cross(tans[i])
        if axis.length > 1e-6:
            ang = math.acos(max(-1.0, min(1.0, tans[i - 1].dot(tans[i]))))
            q = mathutils.Quaternion(axis.normalized(), ang)
            ni = (q @ norms[-1]).normalized()
        else:
            ni = norms[-1].copy()
        bi = tans[i].cross(ni).normalized()
        norms.append(ni)
        binorms.append(bi)

    # Sweep main pipe tube
    rings = []
    for i in range(path_segs + 1):
        pt, ni, bi = pts[i], norms[i], binorms[i]
        ring = []
        for s in range(circ_segs):
            a = (s / float(circ_segs)) * math.tau
            v = bm.verts.new(pt + (ni * math.cos(a) + bi * math.sin(a)) * radius)
            ring.append(v)
        rings.append(ring)

    for i in range(path_segs):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(circ_segs):
            sn = (s + 1) % circ_segs
            f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            f.material_index = mat_pipe
            f.smooth = True

    # Add 3D bolted collar flanges every flange_every steps
    flange_indices = list(range(2, path_segs - 1, flange_every))
    for idx in flange_indices:
        pt, tn, ni, bi = pts[idx], tans[idx], norms[idx], binorms[idx]
        frame_m = mathutils.Matrix((
            (ni.x, bi.x, tn.x, pt.x),
            (ni.y, bi.y, tn.y, pt.y),
            (ni.z, bi.z, tn.z, pt.z),
            (0.0,  0.0,  0.0,  1.0),
        ))
        rf = radius * 1.24
        ri_f = radius * 1.01
        hl = radius * 0.24
        prof = [
            (ri_f, -hl * 1.25),
            (rf, -hl * 0.85),
            (rf,  hl * 0.85),
            (ri_f,  hl * 1.25),
        ]
        # Revolve collar locally
        c_rings = []
        for rr, zz in prof:
            c_ring = []
            for s in range(circ_segs):
                a = (s / float(circ_segs)) * math.tau
                p_loc = mathutils.Vector((math.cos(a) * rr, math.sin(a) * rr, zz))
                c_ring.append(bm.verts.new(frame_m @ p_loc))
            c_rings.append(c_ring)
        for ri in range(len(c_rings) - 1):
            for s in range(circ_segs):
                sn = (s + 1) % circ_segs
                f = bm.faces.new((c_rings[ri][s], c_rings[ri][sn], c_rings[ri + 1][sn], c_rings[ri + 1][s]))
                f.material_index = mat_flange
                f.smooth = True
        if add_bolts:
            n_bolts = 6
            rb = radius * 1.14
            for bi_i in range(n_bolts):
                ba = (bi_i / float(n_bolts)) * math.tau
                bp = frame_m @ mathutils.Vector((math.cos(ba) * rb, math.sin(ba) * rb, 0.0))
                bm_b = frame_m.copy()
                bm_b.translation = bp
                add_cyl_mat(bm, bm_b, radius * 0.085, radius * 0.085, hl * 2.45, segs=6, mat_idx=mat_bellows, cap_ends=True, smooth=False)

    # Corrugated expansion bellows rings at selected path indices
    for b_idx in bellows_at:
        if 1 <= b_idx <= path_segs - 2:
            pt, tn, ni, bi = pts[b_idx], tans[b_idx], norms[b_idx], binorms[b_idx]
            frame_m = mathutils.Matrix((
                (ni.x, bi.x, tn.x, pt.x),
                (ni.y, bi.y, tn.y, pt.y),
                (ni.z, bi.z, tn.z, pt.z),
                (0.0,  0.0,  0.0,  1.0),
            ))
            for kb in (-1, 0, 1):
                bm_r = frame_m @ mathutils.Matrix.Translation((0.0, 0.0, kb * radius * 0.34))
                add_cyl_mat(bm, bm_r, radius * 1.14, radius * 1.14, radius * 0.16, segs=min(20, circ_segs), mat_idx=mat_bellows, cap_ends=False, smooth=True)

    return pts, norms, binorms


def add_lofted_sections(bm, base_m, sections, mat_idx=0, cap_start=True, cap_end=True, smooth=True):
    """Loft a list of cross-sections; each section is a list of 3D local (x, y, z) tuples with identical count."""
    rings = []
    for sec in sections:
        ring = [bm.verts.new(base_m @ mathutils.Vector(p)) for p in sec]
        rings.append(ring)
    n_pts = len(sections[0])
    for ri in range(len(rings) - 1):
        r0, r1 = rings[ri], rings[ri + 1]
        for s in range(n_pts):
            sn = (s + 1) % n_pts
            try:
                f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
                f.material_index = mat_idx
                f.smooth = smooth
            except ValueError:
                pass
    if cap_start:
        try:
            f = bm.faces.new(list(reversed(rings[0])))
            f.material_index = mat_idx
            f.smooth = False
        except ValueError:
            pass
    if cap_end:
        try:
            f = bm.faces.new(list(rings[-1]))
            f.material_index = mat_idx
            f.smooth = False
        except ValueError:
            pass


def apply_hard_surface_uvs_and_normals(bm, uv_scale=0.06, preserve_custom_uv_mats=(), split_deg=42.0):
    """Assign clean box UVs (preserving explicit UV mats like HangarDeck & PlasmaCore),
    recalculate outward normals, and split sharp crease edges > split_deg on smooth faces
    so hard-surface speculars render identically crisp in Blender EEVEE and Godot 4."""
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

    # Split edges where smooth curved faces meet sharp angles (flanges, caps, hard chamfers)
    thresh = math.radians(split_deg)
    sharp_edges = []
    for e in bm.edges:
        if len(e.link_faces) == 2:
            f0, f1 = e.link_faces[0], e.link_faces[1]
            if f0.smooth or f1.smooth:
                if f0.smooth != f1.smooth or e.calc_face_angle(0.0) > thresh:
                    sharp_edges.append(e)
    if sharp_edges:
        bmesh.ops.split_edges(bm, edges=sharp_edges)


def finish_bmesh(name, bm, mats, uv_scale=0.06, preserve_custom_uv_mats=(), recalc_normals=True):
    if recalc_normals:
        apply_hard_surface_uvs_and_normals(bm, uv_scale=uv_scale, preserve_custom_uv_mats=preserve_custom_uv_mats)
    else:
        # Used when dome inner faces were intentionally flipped inward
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
        thresh = math.radians(42.0)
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
# Sculpted Film-Grade Episode I Props (MTT + C-9979 + Control Bridge)
# -----------------------------------------------------------------------------

def build_mtt_carrier_aaa(bm, pos, yaw_rad, mats_idx, scale=0.70):
    """Film-accurate Episode I Trade Federation MTT (Multi-Troop Transport):
    smooth curved rounded battering-ram carapace, recessed arched droid-rack bay door
    with dual hydraulic pistons, twin lateral armored thruster nacelles with exhaust nozzles,
    twin chin blaster turrets, rear engine louvers. ZERO stacked bare boxes!"""
    m_brown, m_dark, m_trim, m_grate, m_amber = mats_idx
    rot = mathutils.Matrix.Rotation(yaw_rad, 4, "Z")
    # Z=0 in local MTT space rests at deck surface (z_floor)
    base = mathutils.Matrix.Translation(pos) @ rot @ mathutils.Matrix.Scale(scale, 4)

    # 1. Sculpted lofted main carapace + sweeping rounded battering-ram prow
    #    Local -Y = forward nose, +Y = aft engine deck, Z = 0..4.6 above deck
    #    Cross-section has 12 rounded profile points (smooth arched top + tucked lower hull)
    profile_specs = [
        # (y_pos, half_w, z_bot, z_mid, z_top, crown_w_frac)
        ( 5.4, 1.45, 0.85, 2.30, 3.25, 0.65),
        ( 4.6, 1.78, 0.58, 2.50, 3.85, 0.72),
        ( 2.8, 1.92, 0.45, 2.60, 4.18, 0.75),
        ( 0.5, 1.96, 0.42, 2.62, 4.24, 0.76),
        (-1.8, 1.90, 0.44, 2.50, 4.02, 0.72),
        (-3.8, 1.76, 0.48, 2.25, 3.48, 0.68),
        (-5.4, 1.56, 0.54, 1.90, 2.74, 0.64),
        (-6.6, 1.32, 0.64, 1.54, 2.04, 0.58),
        (-7.35, 0.96, 0.80, 1.24, 1.52, 0.52),
    ]
    sections = []
    for yp, hw, zb, zm, zt, cwf in profile_specs:
        sec = [
            (-hw * 0.62, yp, zb),
            ( hw * 0.62, yp, zb),
            ( hw * 0.92, yp, zb + (zm - zb) * 0.45),
            ( hw * 1.00, yp, zm),
            ( hw * 0.95, yp, zm + (zt - zm) * 0.46),
            ( hw * cwf,  yp, zt - (zt - zm) * 0.12),
            ( hw * 0.30, yp, zt),
            (-hw * 0.30, yp, zt),
            (-hw * cwf,  yp, zt - (zt - zm) * 0.12),
            (-hw * 0.95, yp, zm + (zt - zm) * 0.46),
            (-hw * 1.00, yp, zm),
            (-hw * 0.92, yp, zb + (zm - zb) * 0.45),
        ]
        sections.append(sec)
    add_lofted_sections(bm, base, sections, mat_idx=m_brown, cap_start=True, cap_end=True, smooth=True)

    # 2. Armored lower repulsorlift chassis plinth & shadow skirt
    add_box_mat(bm, base @ mathutils.Matrix.Translation((0.0, 0.2, 0.30)), (2.55, 9.4, 0.55), m_dark, bevel_w=0.14)
    # Recessed repulsor emitter pads underneath
    for py in (-3.2, 0.2, 3.4):
        add_box_mat(bm, base @ mathutils.Matrix.Translation((0.0, py, 0.08)), (1.95, 1.85, 0.16), m_grate)

    # 3. Dorsal armored spine plates + rear command hatch & sensor blister
    add_box_mat(bm, base @ mathutils.Matrix.Translation((0.0, 1.4, 4.30)), (1.65, 5.2, 0.42), m_dark, bevel_w=0.12)
    add_box_mat(bm, base @ mathutils.Matrix.Translation((0.0, 2.8, 4.58)), (1.20, 2.2, 0.36), m_trim, bevel_w=0.09)
    # Curved dorsal armor seam ribs across carapace
    for ry, hz in ((-2.4, 3.88), (-0.4, 4.24), (1.8, 4.22), (3.8, 3.96)):
        add_box_mat(bm, base @ mathutils.Matrix.Translation((0.0, ry, hz)), (3.35, 0.24, 0.22), m_dark, bevel_w=0.05)

    # 4. Iconic Recessed Forward Droid-Rack Bay Door Frame + Dual Hydraulic Pistons!
    door_pitch = mathutils.Matrix.Rotation(math.radians(32.0), 4, "X")
    door_m = base @ mathutils.Matrix.Translation((0.0, -6.55, 1.42)) @ door_pitch
    # Heavy chamfered bay door surround frame
    add_box_mat(bm, door_m @ mathutils.Matrix.Translation((0.0, -0.18, 0.0)), (1.95, 0.45, 1.55), m_dark, bevel_w=0.10)
    # Dark recessed droid deployment cavity + interior folded battle-droid rack silhouette
    add_box_mat(bm, door_m @ mathutils.Matrix.Translation((0.0, -0.34, 0.0)), (1.42, 0.26, 1.12), m_grate)
    add_box_mat(bm, door_m @ mathutils.Matrix.Translation((0.0, -0.44, 0.0)), (1.10, 0.14, 0.14), m_trim)
    # Dual angled metallic hydraulic actuator pistons flanking the deployment bay door!
    for sx in (-1.0, 1.0):
        p_top = base @ mathutils.Vector((sx * 1.16, -5.05, 2.38))
        p_bot = base @ mathutils.Vector((sx * 1.02, -6.82, 1.24))
        p_mid = p_top.lerp(p_bot, 0.56)
        add_cyl_between(bm, p_top, p_mid, 0.14 * scale, segs=12, mat_idx=m_dark, smooth=True)
        add_cyl_between(bm, p_mid, p_bot, 0.085 * scale, segs=12, mat_idx=m_trim, smooth=True)

    # 5. Twin Lateral Armored Thruster Nacelles with Exhaust Nozzles (flanking mid-rear hull)
    for sx in (-1.0, 1.0):
        nac_m = base @ mathutils.Matrix.Translation((sx * 2.12, 1.55, 1.48))
        # Tapered beveled thruster pod cowling
        add_box_mat(bm, nac_m, (0.76, 5.2, 1.32), m_brown, bevel_w=0.16)
        add_box_mat(bm, nac_m @ mathutils.Matrix.Translation((sx * 0.12, -0.4, 0.0)), (0.58, 3.6, 0.92), m_dark, bevel_w=0.10)
        # Forward intake grille
        add_box_mat(bm, nac_m @ mathutils.Matrix.Translation((0.0, -2.62, 0.0)), (0.52, 0.18, 0.78), m_grate)
        # Aft twin cylindrical thruster exhaust nozzles
        for nz in (-0.28, 0.28):
            nm = nac_m @ mathutils.Matrix.Translation((0.0, 2.72, nz)) @ mathutils.Matrix.Rotation(math.radians(90.0), 4, "X")
            add_cyl_mat(bm, nm, 0.28, 0.22, 0.55, segs=16, mat_idx=m_dark, smooth=True)
            nm_in = nac_m @ mathutils.Matrix.Translation((0.0, 2.94, nz)) @ mathutils.Matrix.Rotation(math.radians(90.0), 4, "X")
            add_cyl_mat(bm, nm_in, 0.18, 0.18, 0.14, segs=14, mat_idx=m_amber, smooth=True)

    # 6. Twin Chin Anti-Personnel Blaster Turrets flanking the lower prow
    for sx in (-1.0, 1.0):
        tm = base @ mathutils.Matrix.Translation((sx * 1.38, -5.65, 1.02))
        add_cyl_mat(bm, tm @ mathutils.Matrix.Rotation(math.radians(90.0), 4, "Y"), 0.30, 0.26, 0.48, segs=14, mat_idx=m_dark, smooth=True)
        for bz in (-0.08, 0.08):
            bm_gun = tm @ mathutils.Matrix.Translation((sx * 0.12, -0.68, bz)) @ mathutils.Matrix.Rotation(math.radians(90.0), 4, "X")
            add_cyl_mat(bm, bm_gun, 0.055, 0.042, 1.15, segs=10, mat_idx=m_trim, smooth=True)

    # 7. Aft Armored Engine Exhaust Louver Array
    aft_m = base @ mathutils.Matrix.Translation((0.0, 5.42, 1.92)) @ mathutils.Matrix.Rotation(math.radians(180.0), 4, "Z")
    add_louver_bay(bm, aft_m, 2.45, 1.65, 0.36, 5, m_dark, m_trim, m_grate)


def build_c9979_craft_aaa(bm, pos, yaw_rad, mats_idx, scale=0.66):
    """Film-accurate Episode I Trade Federation C-9979 Landing Craft:
    wide chamfered H-frame twin wings with recessed panel grooves, 4 recessed wing-root
    thruster pods with glowing cyan nozzles, vertical strut-supported central hammerhead
    command bridge tower, twin beveled ventral cargo hulls & landing skids."""
    m_tan, m_dark, m_trim, m_grate, m_cyan = mats_idx
    rot = mathutils.Matrix.Rotation(yaw_rad, 4, "Z")
    # Z=0 in local C-9979 space sits cleanly on deck surface (z_floor)
    base = mathutils.Matrix.Translation(pos) @ rot @ mathutils.Matrix.Scale(scale, 4)

    # 1. Wide Chamfered H-Frame Twin Wings (port & starboard at x = +-4.2, sweeping along Y)
    for sx in (-1.0, 1.0):
        # Tapered airfoil/chamfered wing loft along X from inner root (sx*1.9) to outer tip (sx*6.2)
        wing_stations = [
            # (x, y_front, y_back, z_bot, z_top)
            (sx * 1.95, -4.45, 4.25, 1.55, 2.38),
            (sx * 2.55, -4.85, 4.55, 1.60, 2.36),
            (sx * 5.25, -4.70, 4.35, 1.68, 2.26),
            (sx * 6.05, -3.90, 3.65, 1.76, 2.14),
        ]
        # Order stations so normals point consistently outward
        if sx < 0:
            wing_stations = list(reversed(wing_stations))
        w_secs = []
        for xw, yf, yb, zb, zt in wing_stations:
            zm = 0.5 * (zb + zt)
            w_secs.append([
                (xw, yf, zm),
                (xw, yf + 0.55, zt),
                (xw, yb - 0.55, zt),
                (xw, yb, zm),
                (xw, yb - 0.55, zb),
                (xw, yf + 0.55, zb),
            ])
        add_lofted_sections(bm, base, w_secs, mat_idx=m_tan, cap_start=True, cap_end=True, smooth=False)

        # Raised armor panel ribs & dark recessed panel grooves across wing upper deck
        for gy in (-2.4, 0.0, 2.4):
            add_box_mat(bm, base @ mathutils.Matrix.Translation((sx * 4.05, gy, 2.32)), (3.35, 0.24, 0.14), m_dark)
        # Wingtip armored stabilizer pod
        add_box_mat(bm, base @ mathutils.Matrix.Translation((sx * 6.02, -0.1, 1.95)), (0.58, 5.4, 0.62), m_dark, bevel_w=0.10)

        # 2. Twin Beveled Ventral Cargo Hull Barges + Forward Loading Ramp + Landing Skids!
        add_box_mat(bm, base @ mathutils.Matrix.Translation((sx * 3.85, -0.35, 0.96)), (2.05, 7.2, 1.16), m_tan, bevel_w=0.18)
        add_box_mat(bm, base @ mathutils.Matrix.Translation((sx * 3.85, -3.85, 0.84)), (1.55, 0.65, 0.88), m_dark, bevel_w=0.10)
        # Recessed front cargo loading gate
        add_box_mat(bm, base @ mathutils.Matrix.Translation((sx * 3.85, -4.16, 0.72)), (1.18, 0.14, 0.62), m_grate)
        # Landing skids resting cleanly at Z=0
        for sy_sk in (-2.2, 1.8):
            add_box_mat(bm, base @ mathutils.Matrix.Translation((sx * 3.85, sy_sk, 0.22)), (1.45, 0.95, 0.44), m_dark, bevel_w=0.06)
            add_box_mat(bm, base @ mathutils.Matrix.Translation((sx * 3.85, sy_sk, 0.06)), (1.68, 1.25, 0.12), m_trim)

        # 3. 4 Recessed Wing-Root Thruster Engine Pods (2 per wing along aft edge!)
        for tx_off, ty_off in ((2.75, 4.35), (4.65, 4.22)):
            pm = base @ mathutils.Matrix.Translation((sx * tx_off, ty_off, 1.92)) @ mathutils.Matrix.Rotation(math.radians(90.0), 4, "X")
            add_cyl_mat(bm, pm, 0.56, 0.48, 1.35, segs=20, mat_idx=m_dark, smooth=True)
            pm_ring = base @ mathutils.Matrix.Translation((sx * tx_off, ty_off + 0.58, 1.92)) @ mathutils.Matrix.Rotation(math.radians(90.0), 4, "X")
            add_cyl_mat(bm, pm_ring, 0.46, 0.50, 0.24, segs=20, mat_idx=m_trim, smooth=True)
            pm_glow = base @ mathutils.Matrix.Translation((sx * tx_off, ty_off + 0.66, 1.92)) @ mathutils.Matrix.Rotation(math.radians(90.0), 4, "X")
            add_cyl_mat(bm, pm_glow, 0.34, 0.34, 0.14, segs=18, mat_idx=m_cyan, smooth=True)

    # 4. Central Horizontal H-Frame Cross-Spar + Ventral Spine Truss
    add_box_mat(bm, base @ mathutils.Matrix.Translation((0.0, 0.45, 1.96)), (4.55, 2.35, 0.88), m_tan, bevel_w=0.14)
    add_box_mat(bm, base @ mathutils.Matrix.Translation((0.0, 0.45, 1.48)), (4.20, 1.45, 0.46), m_dark, bevel_w=0.08)
    # Central forward cargo nose pod
    add_box_mat(bm, base @ mathutils.Matrix.Translation((0.0, -1.65, 1.65)), (2.05, 3.65, 1.24), m_tan, bevel_w=0.18)
    add_box_mat(bm, base @ mathutils.Matrix.Translation((0.0, -3.45, 1.56)), (1.50, 0.55, 0.82), m_dark, bevel_w=0.08)

    # 5. Iconic Tall Vertical Strut-Supported Central Command Bridge Tower!
    add_box_mat(bm, base @ mathutils.Matrix.Translation((0.0, 0.65, 3.25)), (0.95, 1.85, 2.15), m_dark, bevel_w=0.12)
    # Angled side buttress struts supporting bridge neck
    for sx in (-1.0, 1.0):
        add_strut_between(
            bm,
            base @ mathutils.Vector((sx * 1.45, 0.65, 2.25)),
            base @ mathutils.Vector((sx * 0.45, 0.65, 3.85)),
            0.22 * scale,
            0.34 * scale,
            mat_idx=m_trim,
        )
    # Wide sculpted beveled hammerhead command bridge head
    add_box_mat(bm, base @ mathutils.Matrix.Translation((0.0, 0.35, 4.48)), (2.85, 2.25, 0.92), m_tan, bevel_w=0.18)
    add_box_mat(bm, base @ mathutils.Matrix.Translation((0.0, 0.55, 4.96)), (1.85, 1.45, 0.34), m_dark, bevel_w=0.08)
    # Recessed dark bridge viewport slit + faint cyan command glint
    add_box_mat(bm, base @ mathutils.Matrix.Translation((0.0, -0.78, 4.46)), (1.95, 0.14, 0.24), m_grate)
    add_box_mat(bm, base @ mathutils.Matrix.Translation((0.0, -0.82, 4.46)), (1.55, 0.08, 0.12), m_cyan)


def build_recessed_control_bridge(bm, pos, rot_z, bay_len, mats_idx):
    """Recessed multi-pane Trade Federation Hangar Control Observation Bridge
    mounted flush into the curved inner bulkhead wall with chamfered steel frames,
    5 vertical mullions, horizontal transom, and recessed lit interior depth!"""
    m_wall, m_trim, m_grate, m_win = mats_idx
    # Local +X = radial outward (into hangar bay!), Local +Y = tangential along wall
    base = mathutils.Matrix.Translation(pos) @ mathutils.Matrix.Rotation(rot_z, 4, "Z")
    bw = min(10.6, bay_len * 0.64)
    bh = 3.25
    # Heavy chamfered outer armored bezel flush with inner wall
    add_box_mat(bm, base @ mathutils.Matrix.Translation((0.28, 0.0,  bh * 0.52)), (1.15, bw + 1.2, 0.58), m_trim, bevel_w=0.12)
    add_box_mat(bm, base @ mathutils.Matrix.Translation((0.36, 0.0, -bh * 0.54)), (1.28, bw + 1.4, 0.66), m_trim, bevel_w=0.14)
    # Angled cantilevered lower console support brackets
    for by in (-bw * 0.42, 0.0, bw * 0.42):
        add_box_mat(
            bm,
            base @ mathutils.Matrix.Translation((0.52, by, -bh * 0.72)) @ mathutils.Matrix.Rotation(math.radians(-26.0), 4, "Y"),
            (0.95, 0.55, 0.68),
            m_wall,
            bevel_w=0.08,
        )
    # Side armored cheek piers framing the recessed window bay
    for sy in (-1.0, 1.0):
        add_box_mat(bm, base @ mathutils.Matrix.Translation((0.32, sy * (bw * 0.5 + 0.34), 0.0)), (1.12, 0.72, bh + 0.65), m_trim, bevel_w=0.10)
    # Recessed interior viewport glass plane (tucked INSIDE frame at x = +0.08!)
    add_box_mat(bm, base @ mathutils.Matrix.Translation((0.06, 0.0, 0.0)), (0.16, bw - 0.12, bh - 0.24), m_win)
    # Recessed dark interior shadow hood above glass
    add_box_mat(bm, base @ mathutils.Matrix.Translation((0.46, 0.0, bh * 0.36)), (0.82, bw, 0.16), m_grate)
    # 5 crisp vertical steel mullions + horizontal transom bar dividing individual panes!
    n_mullions = 5
    for mi in range(n_mullions):
        my = -bw * 0.40 + (bw * 0.80) * (mi / float(n_mullions - 1))
        add_box_mat(bm, base @ mathutils.Matrix.Translation((0.28, my, 0.0)), (0.34, 0.18, bh - 0.12), m_trim, bevel_w=0.03)
    # Horizontal mid-lower transom rail
    add_box_mat(bm, base @ mathutils.Matrix.Translation((0.30, 0.0, -bh * 0.22)), (0.36, bw, 0.16), m_trim, bevel_w=0.03)


# -----------------------------------------------------------------------------
# Curved Hangar Ring + Rear Connector Tunnel (AAA Upgrade)
# -----------------------------------------------------------------------------

def _finish_prefab_mesh(name, bm, mats, uv_scale=0.06):
    apply_hard_surface_uvs_and_normals(bm, uv_scale=uv_scale)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for m in mats:
        mesh.materials.append(m)
    return mesh


def _spawn_instance(name, mesh, loc, rot_z=0.0):
    obj = bpy.data.objects.new(name, mesh)
    obj.location = loc
    obj.rotation_euler = (0.0, 0.0, rot_z)
    bpy.context.collection.objects.link(obj)
    return obj


def build_curved_hangar_and_props(mats):
    bm = bmesh.new()
    m_deck = 0
    m_wall = 1
    m_trim = 2
    m_grate = 3
    m_c99 = 4
    m_mtt = 5
    m_bronze = 6
    m_win = 7
    m_amber = 8
    m_cyan = 9

    uv_layer = bm.loops.layers.uv.verify()

    r_in = 118.0
    r_out = 146.0
    r_mid = 0.5 * (r_in + r_out)   # 132.0
    bay_w = r_out - r_in           # 28.0
    z_floor = -13.5
    z_ceil = 1.5
    z_mid = 0.5 * (z_floor + z_ceil)  # -6.0
    bay_h = z_ceil - z_floor       # 15.0
    wall_t = 1.2
    slab_t = 1.0

    steps = 15
    ang_start = math.radians(60.0)
    ang_end = math.radians(180.0)
    da_seg = (ang_end - ang_start) / float(steps)

    # Build 3 shared native glTF 2.0 instanced prop meshes (1x vertex data -> 32 scene instances!)
    bm_mtt = bmesh.new()
    build_mtt_carrier_aaa(bm_mtt, (0.0, 0.0, 0.0), 0.0, (m_mtt, m_wall, m_trim, m_grate, m_amber), scale=0.70)
    mtt_mesh = _finish_prefab_mesh("Ep1MTTPrefabMesh", bm_mtt, mats, uv_scale=0.14)

    bm_c99 = bmesh.new()
    build_c9979_craft_aaa(bm_c99, (0.0, 0.0, 0.0), 0.0, (m_c99, m_wall, m_trim, m_grate, m_cyan), scale=0.66)
    c99_mesh = _finish_prefab_mesh("Ep1C9979PrefabMesh", bm_c99, mats, uv_scale=0.12)

    bm_brg = bmesh.new()
    build_recessed_control_bridge(bm_brg, (0.0, 0.0, 0.0), 0.0, r_in * da_seg, (m_wall, m_trim, m_grate, m_win))
    brg_mesh = _finish_prefab_mesh("Ep1CtrlBridgePrefabMesh", bm_brg, mats, uv_scale=0.09)

    inst_objs = []
    n_mtt = 0
    n_c99 = 0
    n_brg = 0

    def _radial_rot_z(ang, s):
        return math.atan2(-math.cos(ang), s * math.sin(ang))

    def _add_textured_deck_quad(p_in0, p_out0, p_out1, p_in1, z_top, thickness, v0=0.0, v1=1.0):
        # Top textured deck face with exact [0..1] U across bay width (flush runway & hazard markings!)
        vt = [bm.verts.new((p[0], p[1], z_top)) for p in (p_in0, p_out0, p_out1, p_in1)]
        vb = [bm.verts.new((p[0], p[1], z_top - thickness)) for p in (p_in0, p_out0, p_out1, p_in1)]
        # Ensure upward normal
        n_test = (vt[1].co - vt[0].co).cross(vt[2].co - vt[0].co)
        if n_test.z < 0.0:
            vt = [vt[0], vt[3], vt[2], vt[1]]
            vb = [vb[0], vb[3], vb[2], vb[1]]
            uvs = ((0.0, v0), (0.0, v1), (1.0, v1), (1.0, v0))
        else:
            uvs = ((0.0, v0), (1.0, v0), (1.0, v1), (0.0, v1))
        ft = bm.faces.new(vt)
        ft.material_index = m_deck
        ft.smooth = False
        for lp, uv in zip(ft.loops, uvs):
            lp[uv_layer].uv = uv
        fb = bm.faces.new(list(reversed(vb)))
        fb.material_index = m_wall
        fb.smooth = False
        for k in range(4):
            kn = (k + 1) % 4
            fs = bm.faces.new((vb[k], vb[kn], vt[kn], vt[k]))
            fs.material_index = m_wall
            fs.smooth = False

    for side in (-1.0, 1.0):
        # Seamless buried transition collar joining built-in jaw vestibule end
        p_in_a = (side * 113.2, -62.2)
        p_in_b = (side * math.sin(ang_start) * r_in, -math.cos(ang_start) * r_in)
        p_out_a = (side * 124.6, -94.2)
        p_out_b = (side * math.sin(ang_start) * r_out, -math.cos(ang_start) * r_out)
        add_quad_slab(bm, p_in_a, p_in_b, z_floor - slab_t, z_ceil + slab_t, wall_t, m_wall)
        add_quad_slab(bm, p_out_a, p_out_b, z_floor - slab_t, z_ceil + slab_t, wall_t, m_wall)

        # Transition floor & ceiling bridge plate sealing ang=53..61 (strictly buried inside hull!)
        a_tr = math.radians(56.5)
        tx = math.sin(a_tr) * 135.5 * side
        ty = -math.cos(a_tr) * 135.5
        trz = _radial_rot_z(a_tr, side)
        add_box(bm, (32.0, 22.0, slab_t), (tx, ty, z_floor - 0.5 * slab_t - 0.04), (0, 0, trz), m_wall)
        add_box(bm, (32.0, 22.0, slab_t), (tx, ty, z_ceil + 0.5 * slab_t + 0.04), (0, 0, trz), m_wall)

        # Chamfered Episode I Entry Portal Arch at ang = 60.5 deg
        a_por = math.radians(60.5)
        prz = _radial_rot_z(a_por, side)
        p_por_in = (math.sin(a_por) * (r_in + 0.6) * side, -math.cos(a_por) * (r_in + 0.6), z_ceil - 0.7)
        p_por_out = (math.sin(a_por) * (r_out - 0.6) * side, -math.cos(a_por) * (r_out - 0.6), z_ceil - 0.7)
        add_ibeam_between(bm, p_por_in, p_por_out, 1.5, 1.4, 0.28, 0.36, mat_idx=m_trim)
        for pr, s_in in ((r_in + 1.0, 1.0), (r_out - 1.0, -1.0)):
            px_p = math.sin(a_por) * pr * side
            py_p = -math.cos(a_por) * pr
            add_box(bm, (1.6, 1.8, bay_h), (px_p, py_p, z_mid), (0, 0, prz), m_trim, bevel_w=0.16)
            # Narrow recessed cyan docking guide channel tucked inside armored housing
            add_box(
                bm,
                (0.28, 0.34, bay_h - 4.2),
                (math.sin(a_por) * (pr + s_in * 0.78) * side, -math.cos(a_por) * (pr + s_in * 0.78), z_mid),
                (0, 0, prz),
                m_cyan,
            )

        for i in range(steps):
            t0 = i / float(steps)
            t1 = (i + 1) / float(steps)
            a0 = ang_start + (ang_end - ang_start) * t0
            a1 = ang_start + (ang_end - ang_start) * t1
            am = 0.5 * (a0 + a1)
            da = a1 - a0
            seg_len = r_out * da * 1.06
            px = math.sin(am) * r_mid * side
            py = -math.cos(am) * r_mid
            rot_z = _radial_rot_z(am, side)

            # Flush UV-mapped curved Hangar Deck (with baked runway dashes & amber hazard borders!)
            # Overlap ends slightly by 0.25 deg so curved seam is 100% watertight
            ae0 = a0 - math.radians(0.18)
            ae1 = a1 + math.radians(0.18)
            q_in0 = (math.sin(ae0) * (r_in - 0.5) * side, -math.cos(ae0) * (r_in - 0.5))
            q_out0 = (math.sin(ae0) * (r_out + 0.5) * side, -math.cos(ae0) * (r_out + 0.5))
            q_out1 = (math.sin(ae1) * (r_out + 0.5) * side, -math.cos(ae1) * (r_out + 0.5))
            q_in1 = (math.sin(ae1) * (r_in - 0.5) * side, -math.cos(ae1) * (r_in - 0.5))
            _add_textured_deck_quad(q_in0, q_out0, q_out1, q_in1, z_floor, slab_t, v0=0.0, v1=1.0)

            # Ceiling structural deck plate
            add_box(bm, (bay_w + wall_t * 2.0, seg_len, slab_t), (px, py, z_ceil + 0.5 * slab_t), (0, 0, rot_z), m_wall)

            # Outer curved bulkhead wall + lower armored wainscot & recessed horizontal conduit runs
            ox = math.sin(am) * (r_out + 0.5 * wall_t) * side
            oy = -math.cos(am) * (r_out + 0.5 * wall_t)
            add_box(bm, (wall_t, seg_len * 1.04, bay_h), (ox, oy, z_mid), (0, 0, rot_z), m_wall)
            # Outer wall armored bumper ledges & conduit pipe
            for wz in (z_floor + 1.0, z_ceil - 1.2):
                add_box(
                    bm,
                    (0.72, seg_len * 0.96, 1.35),
                    (math.sin(am) * (r_out - 0.26) * side, -math.cos(am) * (r_out - 0.26), wz),
                    (0, 0, rot_z),
                    m_trim,
                )
            p_pipe0 = (math.sin(a0) * (r_out - 0.72) * side, -math.cos(a0) * (r_out - 0.72), z_floor + 3.2)
            p_pipe1 = (math.sin(a1) * (r_out - 0.72) * side, -math.cos(a1) * (r_out - 0.72), z_floor + 3.2)
            add_cyl_between(bm, p_pipe0, p_pipe1, 0.34, segs=12, mat_idx=m_bronze, smooth=True)

            # Inner curved wall: LEAVE OPEN at i == steps - 1 (Rear Connector Tunnel entry!)
            if i < steps - 1:
                ix = math.sin(am) * (r_in - 0.5 * wall_t) * side
                iy = -math.cos(am) * (r_in - 0.5 * wall_t)
                add_box(bm, (wall_t, seg_len * 0.94, bay_h), (ix, iy, z_mid), (0, 0, rot_z), m_wall)
                add_box(
                    bm,
                    (0.68, seg_len * 0.88, 1.25),
                    (math.sin(am) * (r_in + 0.24) * side, -math.cos(am) * (r_in + 0.24), z_floor + 0.85),
                    (0, 0, rot_z),
                    m_trim,
                )
            else:
                p_flank0 = (side * math.sin(a0) * r_in, -math.cos(a0) * r_in)
                p_flank1 = (side * 11.0, 118.0)
                add_quad_slab(bm, p_flank0, p_flank1, z_floor, z_ceil, wall_t, m_wall)

            # Multi-layered Ribbed Arch Trusses + 45-deg Knee Haunches every segment
            if i > 0:
                rz0 = _radial_rot_z(a0, side)
                c_in = (math.sin(a0) * (r_in + 0.9) * side, -math.cos(a0) * (r_in + 0.9), z_ceil - 0.68)
                c_out = (math.sin(a0) * (r_out - 0.9) * side, -math.cos(a0) * (r_out - 0.9), z_ceil - 0.68)
                add_ibeam_between(bm, c_in, c_out, 1.45, 1.35, 0.26, 0.34, mat_idx=m_trim)
                # Outer wall pilaster + upper diagonal knee brace
                add_box(
                    bm,
                    (1.55, 1.45, bay_h),
                    (math.sin(a0) * (r_out - 0.78) * side, -math.cos(a0) * (r_out - 0.78), z_mid),
                    (0, 0, rz0),
                    m_trim,
                )
                add_strut_between(
                    bm,
                    (math.sin(a0) * (r_out - 1.2) * side, -math.cos(a0) * (r_out - 1.2), z_ceil - 3.6),
                    (math.sin(a0) * (r_out - 4.4) * side, -math.cos(a0) * (r_out - 4.4), z_ceil - 0.7),
                    0.75,
                    0.85,
                    mat_idx=m_trim,
                )
                if i < steps - 1:
                    add_box(
                        bm,
                        (1.55, 1.45, bay_h),
                        (math.sin(a0) * (r_in + 0.78) * side, -math.cos(a0) * (r_in + 0.78), z_mid),
                        (0, 0, rz0),
                        m_trim,
                    )
                    add_strut_between(
                        bm,
                        (math.sin(a0) * (r_in + 1.2) * side, -math.cos(a0) * (r_in + 1.2), z_ceil - 3.6),
                        (math.sin(a0) * (r_in + 4.4) * side, -math.cos(a0) * (r_in + 4.4), z_ceil - 0.7),
                        0.75,
                        0.85,
                        mat_idx=m_trim,
                    )

            # Diagonal overhead ceiling truss cross-bracing & twin overhead gantry crane rails!
            for r_rail in (r_in + 6.8, r_out - 6.8):
                rp0 = (math.sin(a0) * r_rail * side, -math.cos(a0) * r_rail, z_ceil - 0.95)
                rp1 = (math.sin(a1) * r_rail * side, -math.cos(a1) * r_rail, z_ceil - 0.95)
                add_ibeam_between(bm, rp0, rp1, 0.78, 0.75, 0.16, 0.22, mat_idx=m_trim)
            # Diagonal ceiling X-braces tucked right under ceiling slab (z_ceil - 0.45)
            d_in0 = (math.sin(a0) * (r_in + 6.8) * side, -math.cos(a0) * (r_in + 6.8), z_ceil - 0.42)
            d_out0 = (math.sin(a0) * (r_out - 6.8) * side, -math.cos(a0) * (r_out - 6.8), z_ceil - 0.42)
            d_in1 = (math.sin(a1) * (r_in + 6.8) * side, -math.cos(a1) * (r_in + 6.8), z_ceil - 0.42)
            d_out1 = (math.sin(a1) * (r_out - 6.8) * side, -math.cos(a1) * (r_out - 6.8), z_ceil - 0.42)
            add_strut_between(bm, d_in0, d_out1, 0.34, 0.34, mat_idx=m_grate)
            add_strut_between(bm, d_out0, d_in1, 0.34, 0.34, mat_idx=m_grate)

            # Overhead mobile gantry crane hoist bridge (parked high above flight lane z = +0.25!)
            if i in (3, 7, 11):
                g_in = (math.sin(am) * (r_in + 6.6) * side, -math.cos(am) * (r_in + 6.6), z_ceil - 1.38)
                g_out = (math.sin(am) * (r_out - 6.6) * side, -math.cos(am) * (r_out - 6.6), z_ceil - 1.38)
                add_ibeam_between(bm, g_in, g_out, 0.95, 0.65, 0.14, 0.22, mat_idx=m_bronze)
                # Hoist trolley carriage offset slightly off-center (r_mid + 3.5)
                hx = math.sin(am) * (r_mid + 3.5) * side
                hy = -math.cos(am) * (r_mid + 3.5)
                add_box(bm, (2.2, 1.5, 0.78), (hx, hy, z_ceil - 1.72), (0, 0, rot_z), m_trim, bevel_w=0.10)
                add_box(bm, (0.85, 0.85, 0.55), (hx, hy, z_ceil - 2.25), (0, 0, rot_z), m_grate)

            # Recessed Multi-Pane Hangar Control Observation Bridges along inner wall (instanced!)
            if i % 2 == 0 and i < steps - 1:
                wx = math.sin(am) * (r_in + 0.05) * side
                wy = -math.cos(am) * (r_in + 0.05)
                inst_objs.append(_spawn_instance(f"Ep1CtrlBridge_{n_brg}", brg_mesh, (wx, wy, z_floor + 6.8), rot_z))
                n_brg += 1
                # Recessed warm-amber industrial ceiling light coffer (beveled frame + recessed glow)
                ax = math.sin(am) * r_mid * side
                ay = -math.cos(am) * r_mid
                add_box(bm, (9.8, 1.35, 0.42), (ax, ay, z_ceil - 0.22), (0, 0, rot_z), m_grate)
                add_box(bm, (8.8, 0.52, 0.18), (ax, ay, z_ceil - 0.42), (0, 0, rot_z), m_amber)

            # Park 6 Sculpted Film-Grade C-9979 Landing Craft along outer deck (instanced; clears outer Vultures!)
            if i in (2, 4, 6, 8, 10, 12):
                cr = r_out - 5.6  # 140.4
                cx = math.sin(am) * cr * side
                cy = -math.cos(am) * cr
                craft_yaw = rot_z - math.pi * 0.5
                inst_objs.append(_spawn_instance(f"Ep1C9979_{n_c99}", c99_mesh, (cx, cy, z_floor + 0.02), craft_yaw))
                n_c99 += 1

            # Park 3 Sculpted Film-Grade Brown MTT Troop Carriers along inner deck (instanced; clears AATs!)
            if i in (1, 5, 9):
                mr = r_in + 4.4  # 122.4
                mx = math.sin(am) * mr * side
                my = -math.cos(am) * mr
                mtt_yaw = rot_z
                inst_objs.append(_spawn_instance(f"Ep1MTT_{n_mtt}", mtt_mesh, (mx, my, z_floor + 0.02), mtt_yaw))
                n_mtt += 1

    # Rear Connector Tunnel tucked strictly INSIDE rear bridge neck (|X| <= 11.6, Z in [-14.35, +2.35])
    tun_y0 = 29.5
    tun_y1 = 119.5
    tun_len = tun_y1 - tun_y0       # 90.0
    tun_ym = 0.5 * (tun_y0 + tun_y1)
    tun_hw = 10.6
    tun_wt = 1.0
    tun_st = 0.85

    # UV-mapped Rear Connector Tunnel floor (6 tiled deck modules with flush centerline & hazard stripes!)
    n_tun_seg = 6
    for ti in range(n_tun_seg):
        ty0 = tun_y0 + (tun_len / n_tun_seg) * ti
        ty1 = tun_y0 + (tun_len / n_tun_seg) * (ti + 1)
        _add_textured_deck_quad(
            (-tun_hw - tun_wt, ty0),
            ( tun_hw + tun_wt, ty0),
            ( tun_hw + tun_wt, ty1),
            (-tun_hw - tun_wt, ty1),
            z_floor,
            tun_st,
            v0=0.0,
            v1=1.0,
        )

    add_box(bm, ((tun_hw + tun_wt) * 2.0, tun_len, tun_st), (0.0, tun_ym, z_ceil + 0.5 * tun_st), (0, 0, 0), m_wall)
    for sx in (-1.0, 1.0):
        add_box(bm, (tun_wt, tun_len, bay_h), (sx * (tun_hw + 0.5 * tun_wt), tun_ym, z_mid), (0, 0, 0), m_wall)
        # Upper & lower chamfered corner coves (industrial octagonal feel, strictly inside tunnel!)
        add_box(
            bm,
            (2.2, tun_len, 1.4),
            (sx * (tun_hw - 0.55), tun_ym, z_ceil - 0.55),
            (0.0, sx * math.radians(45.0), 0.0),
            m_trim,
        )
        # Wall-mounted horizontal bronze coolant conduit runs along tunnel flanks
        for pz in (z_floor + 2.4, z_floor + 4.2):
            add_cyl_between(bm, (sx * (tun_hw - 0.45), tun_y0 + 1.0, pz), (sx * (tun_hw - 0.45), tun_y1 - 1.0, pz), 0.32, segs=14, mat_idx=m_bronze)

    # Structural I-beam tunnel bulkhead arches + diagonal knee struts + narrow recessed cyan sconces
    for ti in range(6):
        ty = 34.0 + ti * 16.0
        add_ibeam_between(bm, (-tun_hw + 0.4, ty, z_ceil - 0.68), (tun_hw - 0.4, ty, z_ceil - 0.68), 1.4, 1.3, 0.25, 0.34, mat_idx=m_trim)
        for sx in (-1.0, 1.0):
            add_box(bm, (1.35, 1.45, bay_h), (sx * (tun_hw - 0.65), ty, z_mid), (0, 0, 0), m_trim, bevel_w=0.14)
            add_strut_between(
                bm,
                (sx * (tun_hw - 1.0), ty, z_ceil - 3.4),
                (sx * (tun_hw - 3.6), ty, z_ceil - 0.7),
                0.65,
                0.72,
                mat_idx=m_trim,
            )
            if ti % 2 == 0:
                add_box(bm, (0.28, 0.55, bay_h - 4.8), (sx * (tun_hw - 1.32), ty, z_mid), (0, 0, 0), m_grate)
                add_box(bm, (0.14, 0.28, bay_h - 5.4), (sx * (tun_hw - 1.40), ty, z_mid), (0, 0, 0), m_cyan)

    ring_obj = finish_bmesh("Ep1CurvedHangarRing", bm, mats, uv_scale=0.055, preserve_custom_uv_mats=(m_deck,))
    return [ring_obj] + inst_objs


# -----------------------------------------------------------------------------
# Film-Grade Episode I Core Ship Main Reactor Cathedral (AAA Upgrade)
# -----------------------------------------------------------------------------

def build_core_reactor_cathedral_aaa(mats):
    """Monumental Film-Grade Episode I Trade Federation Main Reactor Assembly
    strictly INSIDE untouched Core Sphere (CORE_CENTER=(0,-3,-5), R=33.2):
      - Armored dark-gunmetal floor-to-ceiling central reactor column with 12 vertical
        beveled structural cage ribs, multi-tier 32-seg flanged containment collars,
        recessed turbine louver rings, upper power-collector turbine crown with 12 radial
        heat-sink fins, pedestal base plinth with 12 riveted gusset brackets, AND recessed
        incandescent fiery-amber plasma core chamber visible THROUGH the armored cage slits!
      - 8 silky-smooth 24-seg cubic-Bezier flanged bronze-copper coolant manifolds with
        3D bolted collar flanges every ~15 deg, expansion bellows, secondary bypass feeder
        pipes & clamp brackets anchored into multi-tiered beveled gunmetal generator housings
        with recessed ventilation louvers & subtle recessed amber status slits!
      - Ribbed curved cathedral dome armor walls + 2 multi-tier industrial catwalks with
        vertical stanchions, diagonal support struts, and twin safety rails!
    """
    bm = bmesh.new()
    m_deck = 0
    m_wall = 1
    m_trim = 2
    m_grate = 3
    m_bronze = 6
    m_amber = 8
    m_cyan = 9
    m_plasma = 10

    cx, cy, cz = CORE_CENTER
    dome_r = CORE_DOME_R
    z_cat_floor = -15.5  # 10.5 below cz=-5.0; dome radius at z=-15.5 is 31.5

    # 1. Circular Cathedral Grated Floor Deck + Concentric Floor Expansion Rings
    add_lathe_profile(
        bm,
        [
            (30.2, z_cat_floor - 1.2),
            (30.2, z_cat_floor),
            (29.8, z_cat_floor + 0.08),
            (12.2, z_cat_floor + 0.08),
            (12.2, z_cat_floor),
        ],
        segs=36,
        pos=(cx, cy, 0.0),
        mat_idx=m_wall,
        cap_bot=True,
        cap_top=True,
        smooth=True,
    )
    # Recessed concentric dark floor trench grating rings (r = 14.5 & r = 24.0)
    for tr_r in (15.0, 24.4):
        add_lathe_profile(
            bm,
            [
                (tr_r - 0.75, z_cat_floor + 0.06),
                (tr_r - 0.65, z_cat_floor + 0.22),
                (tr_r + 0.65, z_cat_floor + 0.22),
                (tr_r + 0.75, z_cat_floor + 0.06),
            ],
            segs=36,
            pos=(cx, cy, 0.0),
            mat_idx=m_grate,
            cap_bot=False,
            cap_top=False,
            smooth=True,
        )
    # Rear entry apron step joining rear tunnel floor (z=-13.5 at Y=+29.5) to cathedral floor
    add_box(bm, (21.2, 6.4, 2.1), (cx, cy + 30.4, -14.55), (0, 0, 0), m_wall, bevel_w=0.15)

    # 2. Monumental Central Reactor Column (z = -15.5 .. +23.2)
    # 2a. Stepped Pedestal Base Plinth (32-seg smooth chamfered tiers)
    plinth_prof = [
        (11.6, -15.5),
        (11.6, -14.5),
        (11.1, -14.2),
        (10.5, -14.2),
        (10.3, -12.8),
        ( 9.5, -12.4),
        ( 9.2, -11.0),
        ( 9.8, -10.7),
        ( 9.8, -10.1),
        ( 8.6,  -9.9),
    ]
    add_lathe_profile(bm, plinth_prof, segs=32, pos=(cx, cy, 0.0), mat_idx=m_wall, cap_bot=True, cap_top=True, smooth=True)
    # Bolted foundation collar ring + 24 anchor bolts
    add_lathe_profile(
        bm,
        [(11.9, -15.5), (11.9, -14.85), (11.45, -14.65)],
        segs=32,
        pos=(cx, cy, 0.0),
        mat_idx=m_trim,
        cap_bot=True,
        cap_top=False,
        smooth=True,
    )
    for bi in range(16):
        ba = (bi / 16.0) * math.tau
        bx = cx + math.sin(ba) * 11.45
        by = cy + math.cos(ba) * 11.45
        add_cyl(bm, 0.25, 0.25, 0.44, segs=6, pos=(bx, by, -14.62), mat_idx=m_trim, smooth=False)

    # 12 Riveted Radial Gusset Brackets anchoring the pedestal plinth to the deck!
    for gi in range(12):
        ga = math.radians(15.0 + gi * 30.0)
        gm = (
            mathutils.Matrix.Translation((cx + math.sin(ga) * 10.6, cy + math.cos(ga) * 10.6, -13.1))
            @ mathutils.Matrix.Rotation(-ga, 4, "Z")
        )
        # Angled chamfered gusset fin
        add_box_mat(bm, gm @ mathutils.Matrix.Rotation(math.radians(-22.0), 4, "X"), (0.72, 2.8, 4.4), m_trim, bevel_w=0.09)
        # Heavy bolted footplate
        add_box_mat(
            bm,
            mathutils.Matrix.Translation((cx + math.sin(ga) * 11.9, cy + math.cos(ga) * 11.9, -15.18))
            @ mathutils.Matrix.Rotation(-ga, 4, "Z"),
            (1.35, 1.55, 0.65),
            m_grate,
            bevel_w=0.08,
        )
        # Recessed lower plinth cooling louver between alternate gussets
        if gi % 2 == 0:
            la = ga + math.radians(15.0)
            lm = (
                mathutils.Matrix.Translation((cx + math.sin(la) * 10.1, cy + math.cos(la) * 10.1, -13.1))
                @ mathutils.Matrix.Rotation(-la, 4, "Z")
            )
            add_louver_bay(bm, lm, 2.3, 1.85, 0.65, 5, m_trim, m_wall, m_grate)

    # 2b. Recessed Inner Incandescent Fiery-Amber Plasma Core Chamber (z = -10.0 .. +1.6)
    #     Visible DRAMATICALLY through the 12 vertical armored steel cage ribs!
    plasma_prof = [
        (4.8, -10.0),
        (5.5,  -8.4),
        (5.85, -6.2),
        (5.95, -4.2),
        (5.85, -2.2),
        (5.5,   0.0),
        (4.8,   1.6),
    ]
    add_lathe_profile(
        bm,
        plasma_prof,
        segs=32,
        pos=(cx, cy, 0.0),
        mat_idx=m_plasma,
        cap_bot=True,
        cap_top=True,
        smooth=True,
        uv_cyl=True,
    )
    # Inner dark magnetic baffle rings tightly hugging the glowing plasma core (adds depth & layered film look!)
    for bz in (-8.4, -6.0, -4.2, -2.4, 0.0):
        add_lathe_profile(
            bm,
            [(5.92, bz - 0.24), (6.38, bz - 0.14), (6.38, bz + 0.14), (5.92, bz + 0.24)],
            segs=32,
            pos=(cx, cy, 0.0),
            mat_idx=m_grate,
            cap_bot=False,
            cap_top=False,
            smooth=True,
        )

    # 2c. 12 Vertical Beveled Armored Steel Cage Ribs + Multi-Tier 32-seg Flanged Containment Collars!
    #     Angles offset by +15 deg so the +Y doorway sightline looks cleanly BETWEEN two flanking ribs!
    for ri in range(12):
        ra = math.radians(15.0 + ri * 30.0)
        # Main vertical armored structural rib (z = -10.4 .. +2.0, r = 7.4..8.8)
        rm = (
            mathutils.Matrix.Translation((cx + math.sin(ra) * 8.05, cy + math.cos(ra) * 8.05, -4.2))
            @ mathutils.Matrix.Rotation(-ra, 4, "Z")
        )
        add_box_mat(bm, rm, (0.95, 1.55, 12.6), m_wall, bevel_w=0.14)
        # Outer raised brushed-steel spine flange on every rib
        rm_sp = (
            mathutils.Matrix.Translation((cx + math.sin(ra) * 8.75, cy + math.cos(ra) * 8.75, -4.2))
            @ mathutils.Matrix.Rotation(-ra, 4, "Z")
        )
        add_box_mat(bm, rm_sp, (0.48, 0.55, 12.0), m_trim, bevel_w=0.06)
        # Inner dark clamp saddle bracing toward plasma baffle
        rm_in = (
            mathutils.Matrix.Translation((cx + math.sin(ra) * 6.85, cy + math.cos(ra) * 6.85, -4.2))
            @ mathutils.Matrix.Rotation(-ra, 4, "Z")
        )
        add_box_mat(bm, rm_in, (0.42, 0.95, 11.4), m_grate)

    # Multi-tier 32-seg flanged containment collars clamping the cage ribs (with recessed narrow amber indicator slits!)
    for cz_col, r_out_c, h_col, add_slit in [
        (-10.1, 9.65, 1.25, True),
        ( -7.1, 9.25, 0.82, False),
        ( -1.3, 9.25, 0.82, False),
        (  1.7, 9.75, 1.30, True),
    ]:
        c_prof = [
            (6.95, cz_col - h_col * 0.5),
            (r_out_c - 0.35, cz_col - h_col * 0.5),
            (r_out_c, cz_col - h_col * 0.28),
            (r_out_c, cz_col + h_col * 0.28),
            (r_out_c - 0.35, cz_col + h_col * 0.5),
            (6.95, cz_col + h_col * 0.5),
        ]
        add_lathe_profile(bm, c_prof, segs=28, pos=(cx, cy, 0.0), mat_idx=m_trim, cap_bot=False, cap_top=False, smooth=True)
        # 16 bold hex bolt heads on primary hero containment collars
        if add_slit:
            for bi in range(16):
                ba = (bi / 16.0) * math.tau
                bm_bolt = (
                    mathutils.Matrix.Translation((cx + math.sin(ba) * (r_out_c - 0.02), cy + math.cos(ba) * (r_out_c - 0.02), cz_col))
                    @ mathutils.Matrix.Rotation(-ba, 4, "Z")
                    @ mathutils.Matrix.Rotation(math.radians(90.0), 4, "X")
                )
                add_cyl_mat(bm, bm_bolt, 0.16, 0.16, 0.26, segs=6, mat_idx=m_grate, smooth=False)
            # Narrow recessed amber telemetry ring tucked under beveled lip
            add_lathe_profile(
                bm,
                [(r_out_c + 0.02, cz_col - 0.11), (r_out_c + 0.02, cz_col + 0.11)],
                segs=28,
                pos=(cx, cy, 0.0),
                mat_idx=m_amber,
                cap_bot=False,
                cap_top=False,
                smooth=True,
            )

    # 2d. Upper Turbine & Pipe-Manifold Housing (z = +2.3 .. +12.4, 32-seg stepped drum)
    upper_prof = [
        ( 8.6,  2.3),
        ( 9.5,  2.8),
        ( 9.5,  4.4),
        ( 8.8,  4.6),
        ( 8.8,  5.6),  # recessed turbine louver channel 1
        (10.6,  6.0),
        (10.8,  8.6),  # heavy bronze pipe manifold waist
        ( 9.6,  9.2),
        ( 8.4,  9.5),
        ( 8.4, 10.6),  # recessed turbine louver channel 2
        ( 9.4, 11.0),
        ( 9.2, 12.1),
        ( 7.4, 12.6),
    ]
    add_lathe_profile(bm, upper_prof, segs=32, pos=(cx, cy, 0.0), mat_idx=m_wall, cap_bot=True, cap_top=True, smooth=True)
    # Recessed angled turbine cooling louver vanes around both upper recesses!
    for lz, lr in ((5.1, 9.25), (10.05, 8.85)):
        for vi in range(24):
            va = (vi / 24.0) * math.tau
            vm = (
                mathutils.Matrix.Translation((cx + math.sin(va) * lr, cy + math.cos(va) * lr, lz))
                @ mathutils.Matrix.Rotation(-va, 4, "Z")
                @ mathutils.Matrix.Rotation(math.radians(28.0), 4, "Z")
            )
            add_box_mat(bm, vm, (0.24, 1.05, 1.05), m_trim)
    # 12 vertical armored buttress ribs hugging the upper drum
    for ri in range(12):
        ra = math.radians(ri * 30.0)
        rm = (
            mathutils.Matrix.Translation((cx + math.sin(ra) * 10.2, cy + math.cos(ra) * 10.2, 7.3))
            @ mathutils.Matrix.Rotation(-ra, 4, "Z")
        )
        add_box_mat(bm, rm, (0.62, 1.35, 6.2), m_trim, bevel_w=0.09)

    # 2e. Upper Ceiling Power-Collector Turbine Crown (z = +12.5 .. +23.2)
    #     Check dome clearance: at z=+23.2, dz=28.2 -> r <= 7.2 -> 3D r = 29.1 < 33.2!
    crown_prof = [
        (7.4, 12.5),
        (7.6, 13.4),
        (6.4, 14.0),
        (6.0, 17.6),
        (6.8, 18.2),
        (6.8, 19.4),
        (5.5, 20.0),
        (5.4, 22.4),
        (6.6, 23.0),
        (6.6, 23.4),
    ]
    add_lathe_profile(bm, crown_prof, segs=24, pos=(cx, cy, 0.0), mat_idx=m_wall, cap_bot=False, cap_top=True, smooth=True)
    # Stacked bronze induction rings around power collector spine
    for iz in (14.8, 16.0, 17.2, 20.8):
        add_lathe_profile(
            bm,
            [(5.9, iz - 0.34), (6.75, iz - 0.22), (6.75, iz + 0.22), (5.9, iz + 0.34)],
            segs=24,
            pos=(cx, cy, 0.0),
            mat_idx=m_bronze,
            cap_bot=False,
            cap_top=False,
            smooth=True,
        )
    # 12 Radial Beveled Heat-Sink Fins radiating from the power-collector crown!
    for fi in range(12):
        fa = math.radians(15.0 + fi * 30.0)
        fm = (
            mathutils.Matrix.Translation((cx + math.sin(fa) * 7.8, cy + math.cos(fa) * 7.8, 16.6))
            @ mathutils.Matrix.Rotation(-fa, 4, "Z")
            @ mathutils.Matrix.Rotation(math.radians(14.0), 4, "X")
        )
        add_box_mat(bm, fm, (0.44, 3.2, 7.6), m_trim, bevel_w=0.07)

    # 3. 8 Iconic Smooth 24-Seg Flanged Bronze Coolant Manifolds + Generator Housings (1 shared glTF prefab x 8!)
    bm_cond = bmesh.new()
    drum_r = 19.8
    # Local space centered at CORE_CENTER=(cx, cy, cz), oriented along +Y (a = 0)!
    # World z_w corresponds to local z_loc = z_w - cz (so z_loc = z_w + 5.0).
    def _zl(zw):
        return zw - cz

    # 3a. Armored Pipe Junction Socket Boss on upper reactor housing
    boss_m = (
        mathutils.Matrix.Translation((0.0, 10.2, _zl(7.2)))
        @ mathutils.Matrix.Rotation(math.radians(82.0), 4, "X")
    )
    add_cyl_mat(bm_cond, boss_m, 2.25, 1.85, 2.2, segs=20, mat_idx=m_trim, smooth=True)

    # 3b. Smooth 24-seg Cubic Bezier Bronze Coolant Manifold with 3D Bolted Flanges & Bellows!
    p0 = (0.0,  9.4, _zl(7.3))
    p1 = (0.0, 19.4, _zl(8.1))
    p2 = (0.0, 23.2, _zl(0.4))
    p3 = (0.0, drum_r, _zl(-7.6))
    main_pts, _, _ = add_swept_flanged_pipe(
        bm_cond,
        p0,
        p1,
        p2,
        p3,
        radius=1.34,
        path_segs=24,
        circ_segs=24,
        mat_pipe=m_bronze,
        mat_flange=m_trim,
        mat_bellows=m_grate,
        flange_every=4,
        bellows_at=(8, 16),
        add_bolts=True,
    )

    # 3c. Secondary Parallel Bypass Feeder Pipe (16-seg flanged copper-steel) + Clamp Brackets!
    bp0 = (0.0,  9.2, _zl(5.2))
    bp1 = (0.0, 17.2, _zl(5.8))
    bp2 = (0.0, 20.6, _zl(-0.4))
    bp3 = (0.0, drum_r - 1.5, _zl(-8.6))
    sub_pts, _, _ = add_swept_flanged_pipe(
        bm_cond,
        bp0,
        bp1,
        bp2,
        bp3,
        radius=0.40,
        path_segs=18,
        circ_segs=16,
        mat_pipe=m_trim,
        mat_flange=m_bronze,
        mat_bellows=m_grate,
        flange_every=5,
        bellows_at=(),
        add_bolts=False,
    )
    for k_frac in (0.28, 0.56, 0.80):
        mp = main_pts[int(k_frac * (len(main_pts) - 1))]
        sp = sub_pts[int(k_frac * (len(sub_pts) - 1))]
        add_strut_between(bm_cond, mp, sp, 0.42, 0.55, mat_idx=m_grate)

    # 3d. Multi-Tiered Beveled Gunmetal Generator Housing anchored on floor z = -15.5!
    gen_prof = [
        (4.15, _zl(-15.5)),
        (4.15, _zl(-14.4)),
        (3.70, _zl(-14.1)),
        (3.55, _zl( -9.4)),
        (3.75, _zl( -9.1)),
        (3.75, _zl( -8.5)),
        (3.15, _zl( -8.1)),
        (2.25, _zl( -7.8)),
        (2.25, _zl( -7.1)),
        (1.55, _zl( -6.9)),
    ]
    add_lathe_profile(bm_cond, gen_prof, segs=12, pos=(0.0, drum_r, 0.0), mat_idx=m_wall, cap_bot=True, cap_top=True, smooth=False)
    add_lathe_profile(
        bm_cond,
        [(1.42, _zl(-7.25)), (2.38, _zl(-7.25)), (2.48, _zl(-7.0)), (2.38, _zl(-6.75)), (1.42, _zl(-6.75))],
        segs=24,
        pos=(0.0, drum_r, 0.0),
        mat_idx=m_trim,
        cap_bot=False,
        cap_top=False,
        smooth=True,
    )
    for bi in range(4):
        ba = math.radians(45.0 + bi * 90.0)
        bm_fin = (
            mathutils.Matrix.Translation((math.sin(ba) * 3.55, drum_r + math.cos(ba) * 3.55, _zl(-11.9)))
            @ mathutils.Matrix.Rotation(-ba, 4, "Z")
        )
        add_box_mat(bm_cond, bm_fin, (0.58, 1.15, 6.2), m_trim, bevel_w=0.08)
    lv_m = (
        mathutils.Matrix.Translation((0.0, drum_r - 3.52, _zl(-11.7)))
        @ mathutils.Matrix.Rotation(math.pi, 4, "Z")
    )
    add_louver_bay(bm_cond, lv_m, 2.35, 3.25, 0.48, 6, m_trim, m_wall, m_grate)
    sl_m = (
        mathutils.Matrix.Translation((0.0, drum_r - 3.66, _zl(-9.25)))
        @ mathutils.Matrix.Rotation(math.pi, 4, "Z")
    )
    add_box_mat(bm_cond, sl_m @ mathutils.Matrix.Translation((0.0, 0.08, 0.22)), (2.15, 0.44, 0.22), m_trim, bevel_w=0.04)
    add_box_mat(bm_cond, sl_m @ mathutils.Matrix.Translation((0.0, 0.02, 0.0)), (1.75, 0.16, 0.22), m_amber)
    add_strut_between(
        bm_cond,
        (0.0, 11.4, _zl(z_cat_floor + 0.55)),
        (0.0, 16.5, _zl(z_cat_floor + 0.55)),
        1.65,
        1.05,
        mat_idx=m_grate,
        bevel_w=0.10,
    )

    cond_mesh = _finish_prefab_mesh("Ep1CoolantAssemblyPrefabMesh", bm_cond, mats, uv_scale=0.065)
    cond_objs = []
    for ci in range(8):
        a = math.radians(22.5 + ci * 45.0)
        cond_objs.append(_spawn_instance(f"Ep1CoolantAssembly_{ci}", cond_mesh, CORE_CENTER, -a))

    # 4. Ribbed Curved Cathedral Dome Armor Wall Panels & Structural Meridian Arches!
    #    Strictly follows dome sphere curvature r(z) <= 32.3 (< CORE_DOME_R=33.2!)
    r_arch = 31.8
    for i in range(12):
        a = (i / 12.0) * math.tau
        sa, ca = math.sin(a), math.cos(a)
        # Skip rib crossing rear doorway opening (+Y)
        if ca > 0.72 and abs(sa * 28.0) < 14.0:
            continue
        # Build curved meridian arch from z=-15.2 up to z=+24.2 in 10 smooth segments
        elev_pts = []
        for k in range(11):
            el = math.radians(-19.0 + k * 8.6)  # -19 deg .. +67 deg around CORE_CENTER
            er = r_arch * math.cos(el)
            ez = cz + r_arch * math.sin(el)
            elev_pts.append((cx + sa * er, cy + ca * er, ez))
        for k in range(len(elev_pts) - 1):
            add_ibeam_between(bm, elev_pts[k], elev_pts[k + 1], 1.65, 1.85, 0.34, 0.44, mat_idx=m_trim)
        # Recessed industrial sconce housing tucked on rib face at mid-height (z = -3.0)
        sc_r = 29.8
        sc_m = (
            mathutils.Matrix.Translation((cx + sa * sc_r, cy + ca * sc_r, -2.5))
            @ mathutils.Matrix.Rotation(-a, 4, "Z")
        )
        add_box_mat(bm, sc_m, (1.15, 0.72, 4.6), m_grate, bevel_w=0.08)
        add_box_mat(
            bm,
            sc_m @ mathutils.Matrix.Translation((0.0, -0.34, 0.0)),
            (0.42, 0.14, 3.6),
            m_amber if i % 2 == 0 else m_cyan,
        )

    # Horizontal dome compression rings at z = -1.5, +13.5, +21.5
    for hz in (-1.5, 13.5, 21.5):
        dz = hz - cz
        hr = math.sqrt(max(1.0, (r_arch + 0.35) ** 2 - dz * dz))
        segs_h = 28
        for k in range(segs_h):
            a0 = (k / float(segs_h)) * math.tau
            a1 = ((k + 1) / float(segs_h)) * math.tau
            am = 0.5 * (a0 + a1)
            px = cx + math.sin(am) * hr
            py = cy + math.cos(am) * hr
            if hz < 4.0 and py > cy + 12.0 and abs(px) < 13.8:
                continue
            p0 = (cx + math.sin(a0) * hr, cy + math.cos(a0) * hr, hz)
            p1 = (cx + math.sin(a1) * hr, cy + math.cos(a1) * hr, hz)
            add_strut_between(bm, p0, p1, 1.15, 1.05, mat_idx=m_trim)

    # 5. Multi-Tier Industrial Catwalks with Vertical Stanchions, Diagonal Support Struts & Twin Rails!
    for ring_z, ri, ro in [(-7.8, 24.4, 29.8), (7.6, 22.6, 27.2)]:
        segs_c = 24
        for k in range(segs_c):
            a0 = (k / float(segs_c)) * math.tau
            a1 = ((k + 1) / float(segs_c)) * math.tau
            am = 0.5 * (a0 + a1)
            rm = 0.5 * (ri + ro)
            px = cx + math.sin(am) * rm
            py = cy + math.cos(am) * rm
            if py > cy + 12.0 and abs(px) < 13.5:
                continue
            seg_arc = rm * (a1 - a0) * 1.05
            # Grated deck walkway slab
            add_box(bm, (seg_arc, ro - ri, 0.42), (px, py, ring_z), (0, 0, -am), m_grate)
            # Inner & outer steel edge fascia girders
            for edge_r in (ri + 0.22, ro - 0.22):
                add_box(
                    bm,
                    (edge_r * (a1 - a0) * 1.04, 0.36, 0.72),
                    (cx + math.sin(am) * edge_r, cy + math.cos(am) * edge_r, ring_z - 0.14),
                    (0, 0, -am),
                    m_trim,
                )
            # Twin safety guardrails (mid rail + top rail) along inner catwalk edge!
            for rail_h in (0.72, 1.42):
                rp0 = (cx + math.sin(a0) * (ri + 0.18), cy + math.cos(a0) * (ri + 0.18), ring_z + rail_h)
                rp1 = (cx + math.sin(a1) * (ri + 0.18), cy + math.cos(a1) * (ri + 0.18), ring_z + rail_h)
                add_strut_between(bm, rp0, rp1, 0.14, 0.14, mat_idx=m_trim)
            # Vertical handrail stanchion post at segment boundary
            st_x = cx + math.sin(a0) * (ri + 0.18)
            st_y = cy + math.cos(a0) * (ri + 0.18)
            add_box(bm, (0.16, 0.16, 1.50), (st_x, st_y, ring_z + 0.75), (0, 0, -a0), m_trim)
            # Diagonal under-deck cantilevered support strut anchored back to dome wall every 2nd seg!
            if k % 2 == 0:
                dz_w = (ring_z - 3.6) - cz
                r_wall = min(31.2, math.sqrt(max(1.0, 31.6 ** 2 - dz_w * dz_w)))
                p_top_s = (cx + math.sin(am) * (ri + 0.8), cy + math.cos(am) * (ri + 0.8), ring_z - 0.28)
                p_bot_s = (cx + math.sin(am) * r_wall, cy + math.cos(am) * r_wall, ring_z - 3.6)
                add_strut_between(bm, p_top_s, p_bot_s, 0.38, 0.44, mat_idx=m_trim)

    # 6. Dark Brooding Spherical Dome Lining Shell (R=33.2; FRONT 100% CLOSED, ONLY REAR DOORWAY OPEN!)
    ret = bmesh.ops.create_uvsphere(
        bm,
        u_segments=32,
        v_segments=18,
        radius=dome_r,
        matrix=mathutils.Matrix.Translation((cx, cy, cz)),
    )
    verts = set(ret["verts"])
    del_f = []
    for f in bm.faces:
        if all(v in verts for v in f.verts):
            fc = f.calc_center_median()
            if fc.y > cy + 20.0 and abs(fc.x) < 11.4 and -14.2 <= fc.z <= 2.2:
                del_f.append(f)
            else:
                f.material_index = m_wall
                f.smooth = True
                f.normal_flip()
    if del_f:
        bmesh.ops.delete(bm, geom=del_f, context="FACES")

    # 7. Multi-Layered Armored Rear Blast-Doorway Frame at Y = +29.0 (joins tunnel at Y=29.5!)
    rear_y = cy + 32.0
    add_box(bm, (24.0, 2.2, 1.55), (cx, rear_y, 2.1), (0, 0, 0), m_trim, bevel_w=0.16)
    add_box(bm, (24.0, 2.2, 1.55), (cx, rear_y, -14.1), (0, 0, 0), m_trim, bevel_w=0.16)
    for sx in (-11.2, 11.2):
        add_box(bm, (1.7, 2.4, 16.5), (sx, rear_y, -6.0), (0, 0, 0), m_trim, bevel_w=0.16)
        add_box(bm, (0.34, 0.55, 12.2), (sx * 0.91, rear_y - 0.65, -6.0), (0, 0, 0), m_grate)
        add_box(bm, (0.18, 0.24, 11.6), (sx * 0.91, rear_y - 0.85, -6.0), (0, 0, 0), m_cyan)

    core_obj = finish_bmesh(
        "Ep1ReactorCathedral",
        bm,
        mats,
        uv_scale=0.058,
        preserve_custom_uv_mats=(m_plasma,),
        recalc_normals=False,
    )
    return [core_obj] + cond_objs


# -----------------------------------------------------------------------------
# Standalone CIS Dorsal Shield Generator (cis_shield_generator.glb <= 1.2 MB)
# -----------------------------------------------------------------------------

def build_cis_shield_generator_scene():
    """Trade Federation / CIS Armored Dorsal Shield Projector Dome:
    Z = 0 base in Blender (-> Y = 0 in Godot), outer radius ~ 1.0 normalized.
    - Chamfered octagonal armored skirt base with recessed cooling intake louvers & bolted flanges
    - 28-segment ribbed hemispherical projector dome with recessed meridian armor seams
    - 4 radially angled armored emitter cowlings with flanged bronze energy conduits curving down
      into the base + recessed glowing cyan deflector emitter grilles
    - Subtle apex focusing sensor mast"""
    clear_scene()

    m_armor = synth_hull_pbr(
        "CisGenArmor",
        (0.76, 0.72, 0.64),
        src_a=DS_ALBEDO,
        src_n=DS_NORMAL,
        src_r=DS_ROUGH,
        size=512,
        met_base=0.76,
        rough_lo=0.28,
        rough_hi=0.52,
        normal_strength=0.90,
    )
    m_dark = synth_hull_pbr(
        "CisGenDarkSteel",
        (0.32, 0.34, 0.36),
        src_a=IMP_ALBEDO,
        src_n=IMP_NORMAL,
        src_r=IMP_ROUGH,
        size=512,
        met_base=0.82,
        rough_lo=0.30,
        rough_hi=0.56,
        normal_strength=0.90,
    )
    m_copper = synth_hull_pbr(
        "CisGenCopper",
        (0.86, 0.50, 0.22),
        size=512,
        met_base=0.88,
        rough_lo=0.22,
        rough_hi=0.40,
        normal_strength=0.75,
        brushed=True,
    )
    m_grate = make_accent_mat("CisGenGrate", (0.10, 0.11, 0.13), metallic=0.78, roughness=0.58)
    m_cyan = synth_cis_emitter_pbr("CisEmitterCyan", size=512)

    mats = [m_armor, m_dark, m_copper, m_grate, m_cyan]
    bm = bmesh.new()

    # 1. Chamfered Octagonal Armored Skirt Base (z = 0.0 .. 0.34, R = 1.00 -> 0.84)
    skirt_prof = [
        (1.00, 0.00),
        (1.00, 0.07),
        (0.95, 0.11),
        (0.93, 0.25),
        (0.86, 0.32),
        (0.80, 0.35),
    ]
    add_lathe_profile(bm, skirt_prof, segs=8, pos=(0, 0, 0), rot=(0, 0, math.radians(22.5)), mat_idx=1, cap_bot=True, cap_top=True, smooth=False)

    # Heavy circular bolted mounting flange ring at base z = 0.0..0.06
    add_lathe_profile(
        bm,
        [(1.02, 0.00), (1.02, 0.045), (0.97, 0.065)],
        segs=32,
        pos=(0, 0, 0),
        mat_idx=0,
        cap_bot=True,
        cap_top=False,
        smooth=True,
    )
    # 16 base foundation bolts
    for bi in range(16):
        ba = (bi / 16.0) * math.tau
        add_cyl(bm, 0.018, 0.018, 0.045, segs=6, pos=(math.cos(ba) * 0.985, math.sin(ba) * 0.985, 0.055), mat_idx=0, smooth=False)

    # 8 Corner Armored Buttress Piers + 8 Recessed Cooling Intake Louver Bays around octagonal skirt!
    for oi in range(8):
        oa = math.radians(oi * 45.0)
        # Corner pier at oa + 22.5 deg
        pa = oa + math.radians(22.5)
        pm = (
            mathutils.Matrix.Translation((math.cos(pa) * 0.92, math.sin(pa) * 0.92, 0.18))
            @ mathutils.Matrix.Rotation(pa - math.pi * 0.5, 4, "Z")
            @ mathutils.Matrix.Rotation(math.radians(-16.0), 4, "X")
        )
        add_box_mat(bm, pm, (0.14, 0.16, 0.32), 0, bevel_w=0.022)

        # Recessed intake louver bay centered on each flat octagonal side (at oa)
        lm = (
            mathutils.Matrix.Translation((math.cos(oa) * 0.87, math.sin(oa) * 0.87, 0.175))
            @ mathutils.Matrix.Rotation(oa - math.pi * 0.5, 4, "Z")
            @ mathutils.Matrix.Rotation(math.radians(-14.0), 4, "X")
        )
        add_louver_bay(bm, lm, 0.40, 0.18, 0.08, 4, 0, 1, 3)

    # 2. Stepped Equatorial Containment Collar (32-seg smooth machined ring, z = 0.31 .. 0.41)
    collar_prof = [
        (0.84, 0.31),
        (0.86, 0.34),
        (0.86, 0.38),
        (0.81, 0.41),
        (0.76, 0.41),
    ]
    add_lathe_profile(bm, collar_prof, segs=32, pos=(0, 0, 0), mat_idx=0, cap_bot=False, cap_top=False, smooth=True)
    # Recessed narrow cyan equatorial diagnostic band
    add_lathe_profile(
        bm,
        [(0.864, 0.352), (0.864, 0.368)],
        segs=32,
        pos=(0, 0, 0),
        mat_idx=4,
        cap_bot=False,
        cap_top=False,
        smooth=True,
    )

    # 3. 28-Segment Ribbed Hemispherical Projector Dome (z = 0.38 .. 1.05, r = 0.76)
    dome_prof = []
    n_el = 14
    for k in range(n_el + 1):
        el = (k / float(n_el)) * (math.pi * 0.46)  # 0..83 deg
        r_d = 0.76 * math.cos(el)
        z_d = 0.38 + 0.67 * math.sin(el)
        # Subtle stepped armor seam groove at el ~ 42 deg
        if k in (6, 7):
            r_d -= 0.014
        dome_prof.append((r_d, z_d))
    add_lathe_profile(bm, dome_prof, segs=28, pos=(0, 0, 0), mat_idx=0, cap_bot=False, cap_top=True, smooth=True)

    # 8 Smooth Continuous Meridian Armor Ribs hugging the projector dome
    for ri in range(8):
        ra = math.radians(ri * 45.0)
        ca_r, sa_r = math.cos(ra), math.sin(ra)
        tx_r, ty_r = -sa_r, ca_r
        rib_secs = []
        for k in range(9):
            el = math.radians(4.0 + k * 9.8)
            r_in_r = 0.745 * math.cos(el)
            r_out_r = 0.790 * math.cos(el)
            z_in_r = 0.38 + 0.655 * math.sin(el)
            z_out_r = 0.38 + 0.695 * math.sin(el)
            hw = 0.032
            rib_secs.append([
                (ca_r * r_in_r - tx_r * hw, sa_r * r_in_r - ty_r * hw, z_in_r),
                (ca_r * r_in_r + tx_r * hw, sa_r * r_in_r + ty_r * hw, z_in_r),
                (ca_r * r_out_r + tx_r * hw * 0.72, sa_r * r_out_r + ty_r * hw * 0.72, z_out_r),
                (ca_r * r_out_r - tx_r * hw * 0.72, sa_r * r_out_r - ty_r * hw * 0.72, z_out_r),
            ])
        add_lofted_sections(bm, mathutils.Matrix.Identity(4), rib_secs, mat_idx=1, cap_start=True, cap_end=True, smooth=True)

    # 4. 4 Radially Angled Armored Emitter Cowlings + Outward/Upward Recessed Glowing Cyan Emitter Grilles + Curved Conduits!
    for ei in range(4):
        ea = math.radians(45.0 + ei * 90.0)
        ca, sa = math.cos(ea), math.sin(ea)
        # Local +Y = radial outward; RotX(+34 deg) tilts emitter grille proudly OUTWARD & UPWARD at 34 deg!
        hood_m = (
            mathutils.Matrix.Translation((ca * 0.64, sa * 0.64, 0.67))
            @ mathutils.Matrix.Rotation(ea - math.pi * 0.5, 4, "Z")
            @ mathutils.Matrix.Rotation(math.radians(34.0), 4, "X")
        )
        # Main chamfered emitter housing hood
        add_box_mat(bm, hood_m, (0.36, 0.28, 0.32), 1, bevel_w=0.034)
        # Sculpted upper armored brow visor + flanking side cheek armor plates framing recessed emitter bay
        add_box_mat(bm, hood_m @ mathutils.Matrix.Translation((0.0, 0.05, 0.165)), (0.40, 0.36, 0.065), 0, bevel_w=0.014)
        add_box_mat(bm, hood_m @ mathutils.Matrix.Translation((0.0, 0.04, -0.155)), (0.38, 0.32, 0.055), 0, bevel_w=0.012)
        for sx in (-1.0, 1.0):
            add_box_mat(bm, hood_m @ mathutils.Matrix.Translation((sx * 0.18, 0.03, 0.0)), (0.065, 0.34, 0.32), 0, bevel_w=0.012)
        # Recessed glowing cyan deflector emitter core plate facing proudly outward (+Y) + 4 dark horizontal grille bars!
        add_box_mat(bm, hood_m @ mathutils.Matrix.Translation((0.0, 0.135, 0.0)), (0.28, 0.035, 0.22), 4)
        for gi in range(4):
            gz = -0.072 + gi * 0.048
            add_box_mat(bm, hood_m @ mathutils.Matrix.Translation((0.0, 0.162, gz)), (0.30, 0.022, 0.015), 3)

        # Curved 20-seg Flanged Bronze-Copper Energy Conduit sweeping from emitter cowling down into base socket!
        cp0 = (ca * 0.72, sa * 0.72, 0.55)
        cp1 = (ca * 0.96, sa * 0.96, 0.47)
        cp2 = (ca * 0.99, sa * 0.99, 0.26)
        cp3 = (ca * 0.88, sa * 0.88, 0.14)
        add_swept_flanged_pipe(
            bm,
            cp0,
            cp1,
            cp2,
            cp3,
            radius=0.046,
            path_segs=14,
            circ_segs=20,
            mat_pipe=2,
            mat_flange=0,
            mat_bellows=3,
            flange_every=4,
            bellows_at=(7,),
            add_bolts=False,
        )
        # Armored conduit junction socket on skirt
        sm_j = (
            mathutils.Matrix.Translation((ca * 0.89, sa * 0.89, 0.14))
            @ mathutils.Matrix.Rotation(ea - math.pi * 0.5, 4, "Z")
        )
        add_box_mat(bm, sm_j, (0.18, 0.16, 0.16), 0, bevel_w=0.020)

    # 5. Subtle Apex Focusing Crown & Sensor Mast (z = 1.00 .. 1.38)
    apex_prof = [
        (0.26, 0.99),
        (0.24, 1.05),
        (0.18, 1.09),
        (0.16, 1.15),
        (0.09, 1.18),
        (0.075, 1.28),
        (0.045, 1.32),
        (0.032, 1.38),
    ]
    add_lathe_profile(bm, apex_prof, segs=24, pos=(0, 0, 0), mat_idx=1, cap_bot=False, cap_top=True, smooth=True)
    # Glowing cyan focusing ring tucked around apex crown collar
    add_lathe_profile(
        bm,
        [(0.185, 1.095), (0.185, 1.135)],
        segs=24,
        pos=(0, 0, 0),
        mat_idx=4,
        cap_bot=False,
        cap_top=False,
        smooth=True,
    )
    # 4 mini radial stabilizer fins + twin micro telemetry spikes
    for fi in range(4):
        fa = math.radians(fi * 90.0)
        fm = (
            mathutils.Matrix.Translation((math.cos(fa) * 0.14, math.sin(fa) * 0.14, 1.16))
            @ mathutils.Matrix.Rotation(fa, 4, "Z")
        )
        add_box_mat(bm, fm, (0.16, 0.025, 0.14), 0)
    for sx in (-1.0, 1.0):
        add_cyl(bm, 0.009, 0.005, 0.22, segs=8, pos=(sx * 0.065, 0.0, 1.34), mat_idx=0, smooth=True)

    obj = finish_bmesh("CisShieldGenerator", bm, mats, uv_scale=0.82, preserve_custom_uv_mats=())
    return obj


# -----------------------------------------------------------------------------
# Automated Containment & Flight Corridor Verification (Strict Zero Tolerance)
# -----------------------------------------------------------------------------

def verify_zero_protrusions(ext_bvh, interior_objs):
    protrusions = []
    total_checked = 0
    core_c = mathutils.Vector(CORE_CENTER)

    for obj in interior_objs:
        mw = obj.matrix_world
        for v in obj.data.vertices:
            total_checked += 1
            p = mw @ v.co
            bad_reason = None

            lt, _, _, _ = ext_bvh.ray_cast(mathutils.Vector((p.x, p.y, 200.0)), mathutils.Vector((0.0, 0.0, -1.0)), 400.0)
            lb, _, _, _ = ext_bvh.ray_cast(mathutils.Vector((p.x, p.y, -200.0)), mathutils.Vector((0.0, 0.0, 1.0)), 400.0)
            if lt is None or lb is None:
                bad_reason = "OUTSIDE_XY_FOOTPRINT"
            elif p.z > lt.z - 0.4 or p.z < lb.z + 0.4:
                bad_reason = f"Z_PROTRUDE(z={p.z:.2f},ext=[{lb.z:.2f},{lt.z:.2f}])"

            if bad_reason is None:
                if obj.name.startswith("Ep1ReactorCathedral") or obj.name.startswith("Ep1CoolantAssembly"):
                    dv = p - core_c
                    r_p = dv.length
                    if r_p > 0.5:
                        dn = dv / r_p
                        hit_rs = []
                        for jx in (0.0, 0.04, -0.04):
                            d_j = (dn + mathutils.Vector((jx, 0.0, 0.0))).normalized()
                            loc, _, _, _ = ext_bvh.ray_cast(core_c + d_j * 90.0, -d_j, 90.0)
                            if loc is not None:
                                hit_rs.append((loc - core_c).length)
                        if not hit_rs or r_p > min(hit_rs) - 0.5:
                            ext_r = min(hit_rs) if hit_rs else 0.0
                            bad_reason = f"CORE_PROTRUDE(r={r_p:.2f},ext_r={ext_r:.2f})"
                else:
                    r_xy = math.hypot(p.x, p.y)
                    if r_xy < 95.0:
                        lx_pos, _, _, _ = ext_bvh.ray_cast(mathutils.Vector((60.0, p.y, p.z)), mathutils.Vector((-1.0, 0.0, 0.0)), 120.0)
                        lx_neg, _, _, _ = ext_bvh.ray_cast(mathutils.Vector((-60.0, p.y, p.z)), mathutils.Vector((1.0, 0.0, 0.0)), 120.0)
                        if lx_pos is None or lx_neg is None or p.x > lx_pos.x - 0.5 or p.x < lx_neg.x + 0.5:
                            bad_reason = f"BRIDGE_X_PROTRUDE(x={p.x:.2f},y={p.y:.1f})"
                    else:
                        rd = mathutils.Vector((p.x / r_xy, p.y / r_xy, 0.0))
                        lo, _, _, _ = ext_bvh.ray_cast(mathutils.Vector((rd.x * 260.0, rd.y * 260.0, p.z)), -rd, 260.0)
                        if lo is None or r_xy > math.hypot(lo.x, lo.y) - 1.0:
                            bad_reason = f"RING_OUTER_PROTRUDE(r={r_xy:.2f})"

            if bad_reason is not None:
                protrusions.append((obj.name, (round(p.x, 2), round(p.y, 2), round(p.z, 2)), bad_reason))

    print(f"EXTERIOR_PROTRUSION_CHECK: checked_verts={total_checked} EXTERIOR_PROTRUSION_VERTS={len(protrusions)}")
    for item in protrusions[:20]:
        print(f"  PROTRUSION: {item}")
    return len(protrusions)


def verify_flight_corridor_final():
    final_bvh = build_combined_bvh(list(bpy.context.scene.objects))
    blocked = 0
    for side_name, s in [("STBD", 1.0), ("PORT", -1.0)]:
        wps = [
            ("front_gap",   mathutils.Vector((0.0, -230.0, -6.0))),
            ("jaw_gap",     mathutils.Vector((s * 18.0, -162.0, -6.0))),
            ("mouth_in",    mathutils.Vector((s * 56.0, -134.0, -6.0))),
            ("alcove_mid",  mathutils.Vector((s * 82.0, -122.0, -6.0))),
            ("alcove_deep", mathutils.Vector((s * 105.0, -104.0, -6.0))),
            ("alcove_turn", mathutils.Vector((s * 116.0, -82.0, -6.0))),
        ]
        for ang in range(60, 176, 8):
            ar = math.radians(ang)
            wps.append((f"bay_{ang}", mathutils.Vector((s * math.sin(ar) * 132.0, -math.cos(ar) * 132.0, -6.0))))
        wps.extend([
            ("rear_tjunc",   mathutils.Vector((0.0, 128.0, -6.0))),
            ("tunnel_mid",   mathutils.Vector((0.0, 74.0, -6.0))),
            ("core_entry",   mathutils.Vector((0.0, 26.0, -6.0))),
            ("reactor_view", mathutils.Vector((0.0, 12.0, -5.0))),
        ])
        for i in range(len(wps) - 1):
            n0, p0 = wps[i]
            n1, p1 = wps[i + 1]
            diff = p1 - p0
            loc, norm, _, _ = final_bvh.ray_cast(p0, diff.normalized(), diff.length)
            if loc is not None:
                blocked += 1
                print(
                    f"  FLIGHT_BLOCKED [{side_name}] {n0}->{n1}: "
                    f"hit=({loc.x:+.1f},{loc.y:+.1f},{loc.z:+.1f}) n=({norm.x:+.2f},{norm.y:+.2f})"
                )
    print(f"FLIGHT_PATH_OBSTRUCTIONS={blocked}")
    return blocked


# -----------------------------------------------------------------------------
# Studio EEVEE Close-Up Preview Renderer
# -----------------------------------------------------------------------------

def _setup_render_scene(bg_col=(0.012, 0.015, 0.022)):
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
    scene.view_settings.exposure = 0.25

    world = bpy.data.worlds.new("AuditWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (*bg_col, 1.0)
        bg.inputs["Strength"].default_value = 0.35
    return scene


def _add_point_light(name, loc, energy, color=(1.0, 1.0, 1.0), radius=1.5):
    ld = bpy.data.lights.new(name, type="POINT")
    ld.energy = energy
    ld.color = color
    ld.shadow_soft_size = radius
    lo = bpy.data.objects.new(name, ld)
    lo.location = loc
    bpy.context.collection.objects.link(lo)
    return lo


def _add_area_light(name, loc, target, energy, color=(1.0, 1.0, 1.0), size=2.0):
    ld = bpy.data.lights.new(name, type="AREA")
    ld.energy = energy
    ld.color = color
    ld.size = size
    lo = bpy.data.objects.new(name, ld)
    lo.location = loc
    direction = mathutils.Vector(target) - mathutils.Vector(loc)
    lo.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(lo)
    return lo


def _render_view(cam_loc, target, lens_mm, out_png, clip_end=2000.0):
    scene = bpy.context.scene
    cd = bpy.data.cameras.new("PreviewCam")
    cd.lens = lens_mm
    cd.clip_start = 0.05
    cd.clip_end = clip_end
    co = bpy.data.objects.new("PreviewCam", cd)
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


def render_lucrehulk_previews():
    _setup_render_scene((0.008, 0.010, 0.014))
    lights = []
    # 1. Reactor Cathedral closeup from rear doorway looking straight at Central Column + 8 flanged bronze conduits
    cx, cy, cz = CORE_CENTER
    lights.append(_add_point_light("CorePlasmaLight", (cx, cy + 7.5, cz), 10500.0, (1.0, 0.40, 0.06), 3.0))
    lights.append(_add_point_light("CoreKeyWarm", (cx + 13.0, cy + 20.0, cz + 6.0), 16000.0, (1.0, 0.78, 0.54), 4.5))
    lights.append(_add_point_light("CoreRimCool", (cx - 15.0, cy + 16.0, cz + 12.0), 14000.0, (0.46, 0.78, 1.0), 5.0))
    lights.append(_add_point_light("CoreFillLow", (cx, cy + 23.0, cz - 7.5), 11000.0, (0.95, 0.62, 0.30), 4.0))
    lights.append(_add_point_light("CoreCrownLight", (cx, cy + 12.0, cz + 21.0), 16000.0, (0.72, 0.84, 1.0), 4.0))
    lights.append(_add_point_light("CoreDomeBackL", (cx - 20.0, cy - 8.0, cz + 6.0), 12000.0, (0.50, 0.72, 0.96), 5.0))
    lights.append(_add_point_light("CoreDomeBackR", (cx + 20.0, cy - 8.0, cz + 6.0), 12000.0, (1.0, 0.68, 0.34), 5.0))
    _render_view(
        (cx, cy + 29.5, cz - 1.2),
        (cx, cy, cz + 1.6),
        19.0,
        os.path.join(SCRATCH_AUDIT_DIR, "lucrehulk_reactor_closeup.png"),
    )
    for l in lights:
        bpy.data.objects.remove(l, do_unlink=True)
    lights.clear()

    # 2. Hangar Bay closeup framing MTT prow/pistons (i=1, ang=72), C-9979 H-wing craft (i=2, ang=80),
    #    recessed multi-pane glowing Control Bridge (i=2, ang=80), flush deck markings, and ribbed truss arches!
    a_cam = math.radians(66.5)
    a_tgt = math.radians(79.5)
    cam_h = (math.sin(a_cam) * 131.5, -math.cos(a_cam) * 131.5, -8.2)
    tgt_h = (math.sin(a_tgt) * 132.2, -math.cos(a_tgt) * 132.2, -10.2)
    for la_deg, lr, lz, e, col in [
        (69.5, 131.0, -2.0, 20000.0, (1.0, 0.84, 0.64)),
        (76.0, 125.0, -3.5, 22000.0, (0.58, 0.86, 1.0)),
        (82.0, 137.0, -2.5, 25000.0, (1.0, 0.82, 0.58)),
        (91.0, 132.0, -2.0, 20000.0, (0.62, 0.86, 1.0)),
    ]:
        ar = math.radians(la_deg)
        lights.append(_add_point_light(f"HangarL_{la_deg}", (math.sin(ar) * lr, -math.cos(ar) * lr, lz), e, col, 3.2))
    _render_view(
        cam_h,
        tgt_h,
        24.0,
        os.path.join(SCRATCH_AUDIT_DIR, "lucrehulk_hangar_closeup.png"),
    )
    for l in lights:
        bpy.data.objects.remove(l, do_unlink=True)


def render_shield_gen_preview():
    _setup_render_scene((0.015, 0.020, 0.030))
    bpy.ops.mesh.primitive_cylinder_add(vertices=32, radius=1.8, depth=0.04, location=(0.0, 0.0, -0.02))
    gnd = bpy.context.active_object
    gnd.data.materials.append(make_accent_mat("StudioFloor", (0.06, 0.07, 0.09), metallic=0.65, roughness=0.45))

    l1 = _add_area_light("Key", (2.6, -2.4, 2.8), (0, 0, 0.55), 160.0, (1.0, 0.90, 0.78), 1.8)
    l2 = _add_area_light("Rim", (-2.6, 2.0, 2.2), (0, 0, 0.65), 120.0, (0.42, 0.82, 1.0), 1.6)
    l3 = _add_area_light("Fill", (-1.8, -2.4, 1.1), (0, 0, 0.45), 55.0, (0.72, 0.84, 1.0), 2.2)

    _render_view(
        (2.65, -2.65, 1.55),
        (0.0, 0.0, 0.58),
        42.0,
        os.path.join(SCRATCH_AUDIT_DIR, "cis_shield_generator_closeup.png"),
        clip_end=100.0,
    )
    for o in (gnd, l1, l2, l3):
        bpy.data.objects.remove(o, do_unlink=True)


def main():
    do_render = "--no-render" not in sys.argv

    # =========================================================================
    # PART 1: Build & Export Episode I Flyable Lucrehulk
    # =========================================================================
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=SRC_GLB)

    orig_objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    ext_bvh = build_combined_bvh(orig_objs)

    recolor_cw_blue_to_ep1_alloy()
    downscale_heavy_textures()
    kept_pct = carve_flight_apertures_surgical(ext_bvh)

    mats = [
        synth_hangar_deck_pbr("Ep1HangarDeck", size=768),                                                   # 0
        synth_hull_pbr("Ep1CathedralArmor", (0.40, 0.41, 0.42), src_a=DS_ALBEDO, src_n=DS_NORMAL, src_r=DS_ROUGH,
                       size=512, met_base=0.72, rough_lo=0.34, rough_hi=0.58, add_slit_emi=False),          # 1
        synth_hull_pbr("Ep1SilverAlloyTrim", (0.70, 0.68, 0.63), src_a=IMP_ALBEDO, src_n=IMP_NORMAL, src_r=IMP_ROUGH,
                       size=512, met_base=0.82, rough_lo=0.26, rough_hi=0.46),                              # 2
        make_accent_mat("Ep1DarkGrate", (0.12, 0.13, 0.15), metallic=0.78, roughness=0.56),                 # 3
        synth_hull_pbr("Ep1C9979Tan", (0.84, 0.74, 0.56), src_a=DS_ALBEDO, src_n=DS_NORMAL, src_r=DS_ROUGH,
                       size=512, met_base=0.52, rough_lo=0.38, rough_hi=0.64),                              # 4
        synth_hull_pbr("Ep1MTTBronze", (0.56, 0.36, 0.21), src_a=IMP_ALBEDO, src_n=IMP_NORMAL, src_r=IMP_ROUGH,
                       size=512, met_base=0.62, rough_lo=0.34, rough_hi=0.58),                              # 5
        synth_hull_pbr("Ep1CopperBronzePipe", (0.90, 0.52, 0.22), size=512, met_base=0.88,
                       rough_lo=0.20, rough_hi=0.38, brushed=True),                                         # 6
        synth_bridge_window_pbr("Ep1BridgeWindow", size=512),                                               # 7
        make_accent_mat("Ep1AmberSlit", (1.0, 0.60, 0.14), metallic=0.10, roughness=0.25,
                        emit_col=(1.0, 0.52, 0.10), emit_str=2.4),                                          # 8
        make_accent_mat("Ep1CyanSlit", (0.22, 0.84, 1.0), metallic=0.10, roughness=0.22,
                        emit_col=(0.20, 0.80, 1.0), emit_str=2.2),                                          # 9
        synth_reactor_plasma_pbr("Ep1ReactorPlasma", size=512, fiery=True),                                 # 10
    ]

    ring_objs = build_curved_hangar_and_props(mats)
    core_objs = build_core_reactor_cathedral_aaa(mats)
    bpy.context.view_layer.update()

    all_interior = ring_objs + core_objs
    protrusions = verify_zero_protrusions(ext_bvh, all_interior)
    obstructions = verify_flight_corridor_final()

    # Count unique mesh polygons + total scene instance polygons
    uniq_meshes = set(o.data for o in bpy.context.scene.objects if o.type == "MESH")
    unique_polys = sum(len(m.polygons) for m in uniq_meshes)
    total_inst_polys = sum(len(o.data.polygons) for o in bpy.context.scene.objects if o.type == "MESH")
    print(f"LUCREHULK_POLYS unique={unique_polys} scene_instances={total_inst_polys} objects={len(all_interior)} kept_pct={kept_pct:.2f}%")

    if protrusions > 0:
        raise RuntimeError(f"ABORT: {protrusions} exterior protrusion vertices detected!")
    if obstructions > 0:
        raise RuntimeError(f"ABORT: {obstructions} flight path obstructions detected!")

    os.makedirs(os.path.dirname(OUT_LUCRE_GLB), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=OUT_LUCRE_GLB,
        export_format="GLB",
        export_yup=True,
        export_image_format="JPEG",
        export_jpeg_quality=82,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
    )
    mb_l = os.path.getsize(OUT_LUCRE_GLB) / (1024.0 * 1024.0)
    print(f"EXPORTED_OK={OUT_LUCRE_GLB} SIZE_MB={mb_l:.2f}")

    if do_render:
        render_lucrehulk_previews()

    # =========================================================================
    # PART 2: Build & Export Standalone CIS Dorsal Shield Generator
    # =========================================================================
    sg_obj = build_cis_shield_generator_scene()
    sg_polys = len(sg_obj.data.polygons)
    bb_min = mathutils.Vector((min(v.co.x for v in sg_obj.data.vertices),
                               min(v.co.y for v in sg_obj.data.vertices),
                               min(v.co.z for v in sg_obj.data.vertices)))
    bb_max = mathutils.Vector((max(v.co.x for v in sg_obj.data.vertices),
                               max(v.co.y for v in sg_obj.data.vertices),
                               max(v.co.z for v in sg_obj.data.vertices)))
    print(f"CIS_SHIELD_GEN_POLYS={sg_polys} BBOX_BLENDER=({bb_min.x:.2f}..{bb_max.x:.2f}, {bb_min.y:.2f}..{bb_max.y:.2f}, {bb_min.z:.2f}..{bb_max.z:.2f})")

    bpy.ops.export_scene.gltf(
        filepath=OUT_SHIELD_GLB,
        export_format="GLB",
        export_yup=True,
        export_image_format="JPEG",
        export_jpeg_quality=85,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
    )
    mb_s = os.path.getsize(OUT_SHIELD_GLB) / (1024.0 * 1024.0)
    print(f"EXPORTED_OK={OUT_SHIELD_GLB} SIZE_MB={mb_s:.2f}")

    if do_render:
        render_shield_gen_preview()


if __name__ == "__main__":
    main()
