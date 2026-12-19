# Build film-grade AAA Mustafar landmark GLBs for Godot Squadrons v0.15.0 in Blender 5.3.1
# Exports:
#   assets/env/mustafar_mining_complex.glb  (Ep III Klegger Corp Mining Facility + twin collector arms)
#   assets/env/mustafar_volcanic_crags.glb  (Sculpted jagged obsidian-basalt volcanic massif + magma veins)
# Also renders 1024x576 Blender studio previews into <scratch>/audit_builder_c/.
# Strictly 7-bit ASCII.

import os
import math
import random
import numpy as np
import bpy
import bmesh
from mathutils import Vector, Matrix

ROOT_DIR = r"C:\Users\roese\Documents\godot-squadrons"
ENV_DIR = os.path.join(ROOT_DIR, "assets", "env")
SCRATCH_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch"
)
AUDIT_DIR = os.path.join(SCRATCH_DIR, "audit_builder_c")
TEX_TMP_DIR = os.path.join(AUDIT_DIR, "tex_tmp")
os.makedirs(ENV_DIR, exist_ok=True)
os.makedirs(AUDIT_DIR, exist_ok=True)
os.makedirs(TEX_TMP_DIR, exist_ok=True)


# ---------------------------------------------------------------------------
# Fast numpy procedural PBR texture generation + JPEG saving via Blender
# ---------------------------------------------------------------------------

def tileable_value_noise(h, w, gh, gw, rng):
    grid = rng.uniform(0.0, 1.0, size=(gh, gw)).astype(np.float32)
    ys = np.linspace(0.0, gh, h, endpoint=False, dtype=np.float32)
    xs = np.linspace(0.0, gw, w, endpoint=False, dtype=np.float32)
    y0 = np.floor(ys).astype(np.int32) % gh
    x0 = np.floor(xs).astype(np.int32) % gw
    y1 = (y0 + 1) % gh
    x1 = (x0 + 1) % gw
    fy = ys - np.floor(ys)
    fx = xs - np.floor(xs)
    sy = fy * fy * (3.0 - 2.0 * fy)
    sx = fx * fx * (3.0 - 2.0 * fx)
    v00 = grid[y0[:, None], x0[None, :]]
    v10 = grid[y0[:, None], x1[None, :]]
    v01 = grid[y1[:, None], x0[None, :]]
    v11 = grid[y1[:, None], x1[None, :]]
    top = v00 * (1.0 - sx[None, :]) + v10 * sx[None, :]
    bot = v01 * (1.0 - sx[None, :]) + v11 * sx[None, :]
    return top * (1.0 - sy[:, None]) + bot * sy[:, None]


def tileable_fbm(h, w, octaves, base_grid, seed):
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    amp = 0.5
    norm = 0.0
    gh, gw = base_grid
    for _ in range(octaves):
        acc += tileable_value_noise(h, w, gh, gw, rng) * amp
        norm += amp
        amp *= 0.5
        gh = min(h, gh * 2)
        gw = min(w, gw * 2)
    return acc / max(norm, 1e-6)


def tileable_ridged(h, w, octaves, base_grid, seed):
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    amp = 0.55
    norm = 0.0
    gh, gw = base_grid
    for _ in range(octaves):
        n = tileable_value_noise(h, w, gh, gw, rng)
        r = 1.0 - np.abs(n * 2.0 - 1.0)
        acc += (r * r) * amp
        norm += amp
        amp *= 0.52
        gh = min(h, gh * 2)
        gw = min(w, gw * 2)
    return acc / max(norm, 1e-6)


def height_to_normal(height_2d, strength=4.0):
    dx = (np.roll(height_2d, -1, axis=1) - np.roll(height_2d, 1, axis=1)) * 0.5 * strength
    dy = (np.roll(height_2d, -1, axis=0) - np.roll(height_2d, 1, axis=0)) * 0.5 * strength
    nx = -dx
    ny = -dy
    nz = np.ones_like(height_2d)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    out = np.empty((height_2d.shape[0], height_2d.shape[1], 3), dtype=np.float32)
    out[:, :, 0] = np.clip(nx * inv * 0.5 + 0.5, 0.0, 1.0)
    out[:, :, 1] = np.clip(ny * inv * 0.5 + 0.5, 0.0, 1.0)
    out[:, :, 2] = np.clip(nz * inv * 0.5 + 0.5, 0.0, 1.0)
    return out


def save_rgb_image(rgb_float, filepath, is_data=False, quality=88):
    h, w, _ = rgb_float.shape
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(rgb_float, 0.0, 1.0)
    flat = np.ascontiguousarray(rgba[::-1, :, :]).ravel()
    img = bpy.data.images.new(name=os.path.basename(filepath), width=w, height=h, alpha=False)
    img.pixels.foreach_set(flat)
    img.filepath_raw = filepath
    img.file_format = "JPEG" if filepath.lower().endswith((".jpg", ".jpeg")) else "PNG"
    scene = bpy.context.scene
    prev_fmt = scene.render.image_settings.file_format
    prev_q = scene.render.image_settings.quality
    scene.render.image_settings.file_format = img.file_format
    scene.render.image_settings.quality = quality
    img.save()
    scene.render.image_settings.file_format = prev_fmt
    scene.render.image_settings.quality = prev_q
    bpy.data.images.remove(img)

    loaded = bpy.data.images.load(filepath, check_existing=True)
    if is_data:
        loaded.colorspace_settings.name = "Non-Color"
    return loaded


def generate_mustafar_textures():
    w = 1024
    h = 1024
    imgs = {}

    # 1. Scorched Separatist weathered gunmetal hull plating (rich readable charcoal-steel!)
    f_macro = tileable_fbm(h, w, 5, (8, 8), 3001)
    f_micro = tileable_fbm(h, w, 4, (32, 32), 3002)
    f_soot = tileable_fbm(h, w, 4, (6, 12), 3003)

    u = np.linspace(0.0, 1.0, w, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, h, endpoint=False, dtype=np.float32)[:, None]

    iy = (v * 12.0).astype(np.int32)
    pv = (v * 12.0) % 1.0
    u_stag = (u * 8.0 + (iy % 2) * 0.5) % 8.0
    pu_s = u_stag % 1.0
    ix_s = u_stag.astype(np.int32)

    seam_x = (pu_s < 0.013) | (pu_s > 0.987)
    seam_y = (pv < 0.016) | (pv > 0.984)
    sub_seam = ((np.abs(pu_s - 0.5) < 0.007) & (((ix_s + iy) % 3) == 0))
    seam = (seam_x | seam_y | sub_seam).astype(np.float32)

    # Edge wear highlights along panel chamfers for crisp metallic silhouette read
    edge_hi = (((pu_s >= 0.013) & (pu_s < 0.028)) | ((pv >= 0.016) & (pv < 0.032))).astype(np.float32) * (1.0 - seam)

    riv_u = ((pu_s * 12.0) % 1.0 - 0.5) ** 2
    riv_v_edge = np.minimum((pv - 0.055) ** 2, (pv - 0.945) ** 2)
    rivet = (riv_u + riv_v_edge * 64.0 < 0.032).astype(np.float32) * (1.0 - seam)

    rng_p = np.random.default_rng(3010)
    ptable = rng_p.uniform(-0.035, 0.035, size=(12, 8)).astype(np.float32)
    ptint = ptable[iy % 12, ix_s % 8]

    soot_mask = np.clip((f_soot - 0.48) * 1.8, 0.0, 1.0)
    # Lifted weathered gunmetal base (0.25-0.36) so bevels & armor panels read crisply!
    base_val = 0.28 + ptint + (f_macro - 0.5) * 0.075 + (f_micro - 0.5) * 0.035
    base_val = base_val * (1.0 - seam * 0.58) + edge_hi * 0.055 + rivet * 0.035 - soot_mask * 0.075

    alb = np.empty((h, w, 3), dtype=np.float32)
    alb[:, :, 0] = base_val * 1.03 + soot_mask * 0.025
    alb[:, :, 1] = base_val * 0.98 + soot_mask * 0.006
    alb[:, :, 2] = base_val * 0.96 - soot_mask * 0.015
    alb = np.clip(alb, 0.06, 0.56)

    ht = 0.58 + ptint * 1.4 + (f_micro - 0.5) * 0.14 - seam * 0.45 + rivet * 0.14 + edge_hi * 0.06
    nrm = height_to_normal(ht, strength=4.4)

    rgh = np.clip(0.38 + (f_macro - 0.5) * 0.18 + soot_mask * 0.24 + seam * 0.28 - edge_hi * 0.10, 0.22, 0.84)
    met = np.clip(0.76 - soot_mask * 0.24 - seam * 0.34 + edge_hi * 0.12, 0.24, 0.92)
    orm = np.stack([np.ones_like(rgh), rgh, met], axis=-1)

    imgs["gun_alb"] = save_rgb_image(alb, os.path.join(TEX_TMP_DIR, "mustafar_gunmetal_alb.jpg"), is_data=False, quality=88)
    imgs["gun_nrm"] = save_rgb_image(nrm, os.path.join(TEX_TMP_DIR, "mustafar_gunmetal_nrm.jpg"), is_data=True, quality=92)
    imgs["gun_orm"] = save_rgb_image(orm, os.path.join(TEX_TMP_DIR, "mustafar_gunmetal_orm.jpg"), is_data=True, quality=90)

    # 2. Heat-weathered industrial bronze / copper heat-shield trim (512x512)
    bw = 512
    bh = 512
    bf1 = tileable_fbm(bh, bw, 4, (8, 8), 3021)
    bf2 = tileable_fbm(bh, bw, 4, (24, 24), 3022)
    bu = np.linspace(0.0, 1.0, bw, endpoint=False, dtype=np.float32)[None, :]
    bv = np.linspace(0.0, 1.0, bh, endpoint=False, dtype=np.float32)[:, None]
    bseam = (((bu * 6.0) % 1.0 < 0.018) | ((bv * 8.0) % 1.0 < 0.018)).astype(np.float32)
    oxid = np.clip((bf1 - 0.52) * 2.0, 0.0, 1.0)
    balb = np.empty((bh, bw, 3), dtype=np.float32)
    balb[:, :, 0] = (0.54 + (bf2 - 0.5) * 0.10 - oxid * 0.14) * (1.0 - bseam * 0.5)
    balb[:, :, 1] = (0.35 + (bf2 - 0.5) * 0.07 - oxid * 0.10) * (1.0 - bseam * 0.5)
    balb[:, :, 2] = (0.20 + (bf2 - 0.5) * 0.05 - oxid * 0.06) * (1.0 - bseam * 0.5)
    bht = 0.55 + (bf2 - 0.5) * 0.18 - bseam * 0.42
    bnrm = height_to_normal(bht, strength=3.8)
    brgh = np.clip(0.32 + oxid * 0.28 + bseam * 0.25 + (bf2 - 0.5) * 0.10, 0.20, 0.78)
    bmet = np.clip(0.84 - oxid * 0.26 - bseam * 0.34, 0.30, 0.94)
    borm = np.stack([np.ones_like(brgh), brgh, bmet], axis=-1)

    imgs["brz_alb"] = save_rgb_image(balb, os.path.join(TEX_TMP_DIR, "mustafar_bronze_alb.jpg"), is_data=False, quality=88)
    imgs["brz_nrm"] = save_rgb_image(bnrm, os.path.join(TEX_TMP_DIR, "mustafar_bronze_nrm.jpg"), is_data=True, quality=92)
    imgs["brz_orm"] = save_rgb_image(borm, os.path.join(TEX_TMP_DIR, "mustafar_bronze_orm.jpg"), is_data=True, quality=90)

    # 3. Separatist control deck crimson-amber panoramic viewport texture (1024x256)
    vw, vh = 1024, 256
    vu = np.linspace(0.0, 1.0, vw, endpoint=False, dtype=np.float32)[None, :]
    vv = np.linspace(0.0, 1.0, vh, endpoint=False, dtype=np.float32)[:, None]
    vslot = (vu * 44.0) % 1.0
    vcid = (vu * 44.0).astype(np.int32)
    mull = ((vslot < 0.11) | (vslot > 0.89) | (vv < 0.14) | (vv > 0.86)).astype(np.float32)
    rng_v = np.random.default_rng(3033)
    lit_lut = rng_v.uniform(0.38, 1.0, size=44).astype(np.float32)
    lit_lut[rng_v.uniform(0.0, 1.0, size=44) < 0.16] = 0.08
    lit = lit_lut[vcid % 44] * (1.0 - mull)
    grad = np.clip(1.15 - np.abs(vv - 0.56) * 1.4, 0.32, 1.1)
    valb = np.empty((vh, vw, 3), dtype=np.float32)
    vemi = np.empty((vh, vw, 3), dtype=np.float32)
    valb[:, :, 0] = 0.10 * mull + (0.34 + 0.52 * lit) * (1.0 - mull)
    valb[:, :, 1] = 0.10 * mull + (0.12 + 0.28 * lit) * (1.0 - mull)
    valb[:, :, 2] = 0.11 * mull + (0.04 + 0.08 * lit) * (1.0 - mull)
    vemi[:, :, 0] = np.clip(lit * grad * 1.00, 0.0, 1.0)
    vemi[:, :, 1] = np.clip(lit * grad * 0.36, 0.0, 1.0)
    vemi[:, :, 2] = np.clip(lit * grad * 0.07, 0.0, 1.0)

    imgs["win_alb"] = save_rgb_image(valb, os.path.join(TEX_TMP_DIR, "mustafar_win_alb.jpg"), is_data=False, quality=88)
    imgs["win_emi"] = save_rgb_image(vemi, os.path.join(TEX_TMP_DIR, "mustafar_win_emi.jpg"), is_data=False, quality=88)

    # 4. Volcanic obsidian-basalt rock + vivid fractured orange-crimson magma veins near Z=0 base!
    rw, rh = 1024, 1024
    r_ridge = tileable_ridged(rh, rw, 5, (8, 8), 3051)
    r_fine = tileable_fbm(rh, rw, 5, (28, 28), 3052)
    r_crack1 = tileable_ridged(rh, rw, 4, (7, 7), 3053)
    r_crack2 = tileable_ridged(rh, rw, 4, (13, 13), 3057)
    ru = np.linspace(0.0, 1.0, rw, endpoint=False, dtype=np.float32)[None, :]
    rv = np.linspace(0.0, 1.0, rh, endpoint=False, dtype=np.float32)[:, None]

    # Tilted basalt cooling strata bands
    strata = np.sin((rv * 22.0 + ru * 3.0 + r_fine * 1.6) * math.tau) * 0.5 + 0.5
    rock_h = np.clip(r_ridge * 0.48 + strata * 0.24 + r_fine * 0.28, 0.0, 1.0)

    # UV V=0 is bottom (Z=-4m); V=1 is top (Z=+76m). Row h-1 maps to V=0 after vertical flip!
    v_from_bot = 1.0 - rv
    base_heat = np.clip(1.0 - (v_from_bot - 0.04) / 0.34, 0.0, 1.0) ** 1.45
    # Crisp branching magma fissures crawling up the lower third of the volcanic rock
    crack_a = np.clip((r_crack1 - 0.72) / 0.20, 0.0, 1.0) ** 1.9
    crack_b = np.clip((r_crack2 - 0.77) / 0.17, 0.0, 1.0) ** 2.2
    vein_mask = np.clip((crack_a * 1.35 + crack_b * 0.85) * base_heat + np.clip(1.0 - v_from_bot / 0.065, 0.0, 1.0) * 0.70 * r_crack1, 0.0, 1.0)

    # Charcoal-obsidian basalt with warm sulfur/ash highlights so rock facets read vividly
    ralb = np.empty((rh, rw, 3), dtype=np.float32)
    ash = np.clip((r_fine - 0.52) * 1.7, 0.0, 1.0) * 0.085
    ralb[:, :, 0] = 0.095 + rock_h * 0.115 + ash * 1.1 + vein_mask * 0.78
    ralb[:, :, 1] = 0.084 + rock_h * 0.096 + ash * 0.85 + vein_mask * 0.26
    ralb[:, :, 2] = 0.088 + rock_h * 0.092 + ash * 0.75 + vein_mask * 0.06
    ralb = np.clip(ralb, 0.04, 0.98)

    rht_total = np.clip(rock_h - vein_mask * 0.36, 0.0, 1.0)
    rnrm = height_to_normal(rht_total, strength=6.2)

    rrgh = np.clip(0.84 - r_ridge * 0.34 + ash * 1.6 - vein_mask * 0.50, 0.26, 0.94)
    rmet = np.clip(0.08 + r_ridge * 0.14 - vein_mask * 0.08, 0.0, 0.24)
    rorm = np.stack([np.ones_like(rrgh), rrgh, rmet], axis=-1)

    remi = np.empty((rh, rw, 3), dtype=np.float32)
    hot_core = np.clip((vein_mask - 0.30) / 0.70, 0.0, 1.0)
    remi[:, :, 0] = np.clip(vein_mask * 1.00, 0.0, 1.0)
    remi[:, :, 1] = np.clip(vein_mask * 0.28 + hot_core * 0.58, 0.0, 1.0)
    remi[:, :, 2] = np.clip(hot_core * 0.18, 0.0, 1.0)

    imgs["rock_alb"] = save_rgb_image(ralb, os.path.join(TEX_TMP_DIR, "mustafar_basalt_alb.jpg"), is_data=False, quality=86)
    imgs["rock_nrm"] = save_rgb_image(rnrm, os.path.join(TEX_TMP_DIR, "mustafar_basalt_nrm.jpg"), is_data=True, quality=90)
    imgs["rock_orm"] = save_rgb_image(rorm, os.path.join(TEX_TMP_DIR, "mustafar_basalt_orm.jpg"), is_data=True, quality=88)
    imgs["rock_emi"] = save_rgb_image(remi, os.path.join(TEX_TMP_DIR, "mustafar_basalt_emi.jpg"), is_data=False, quality=88)

    return imgs


def make_orm_mat(name, base_col=(1.0, 1.0, 1.0), metallic=0.75, roughness=0.45,
                 alb_img=None, orm_img=None, nrm_img=None, emi_img=None,
                 emi_col=None, emi_str=0.0, nrm_str=1.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = (*base_col, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness

    if alb_img is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = alb_img
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])

    if orm_img is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = orm_img
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(tex.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    if nrm_img is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = nrm_img
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = nrm_str
        nt.links.new(tex.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    if emi_img is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = emi_img
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emi_str
    elif emi_col is not None and emi_str > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emi_col, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emi_str
    return mat


# ---------------------------------------------------------------------------
# Clean BMesh architectural & mechanical primitives with proper UVs
# ---------------------------------------------------------------------------

def assign_box_uvs(faces, uv_layer, uv_scale=0.055):
    for f in faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            co = lp.vert.co
            if az >= ax and az >= ay:
                lp[uv_layer].uv = (co.x * uv_scale, co.y * uv_scale)
            elif ax >= ay:
                lp[uv_layer].uv = (co.y * uv_scale, co.z * uv_scale)
            else:
                lp[uv_layer].uv = (co.x * uv_scale, co.z * uv_scale)


def add_lathe(bm, profile_rz, segs, offset=(0.0, 0.0, 0.0), rot_z=0.0, mat_idx=0,
              uv_layer=None, u_tile=4.0, v_tile=2.0, cap_top=False, cap_bot=False, smooth=True):
    ox, oy, oz = offset
    rings = []
    arc_v = [0.0]
    for i in range(1, len(profile_rz)):
        dr = profile_rz[i][0] - profile_rz[i - 1][0]
        dz = profile_rz[i][1] - profile_rz[i - 1][1]
        arc_v.append(arc_v[-1] + math.hypot(dr, dz))
    tot_v = max(arc_v[-1], 1e-4)

    for r, z in profile_rz:
        ring = []
        rr = max(0.002, r)
        for si in range(segs):
            a = (si / float(segs)) * math.tau + rot_z
            ring.append(bm.verts.new((ox + math.cos(a) * rr, oy + math.sin(a) * rr, oz + z)))
        rings.append(ring)

    n_r = len(rings)
    for ri in range(n_r - 1):
        v0 = (arc_v[ri] / tot_v) * v_tile
        v1 = (arc_v[ri + 1] / tot_v) * v_tile
        dr_seg = abs(profile_rz[ri + 1][0] - profile_rz[ri][0])
        dz_seg = abs(profile_rz[ri + 1][1] - profile_rz[ri][1])
        # Keep flat horizontal decks crisp/flat-shaded so circular pads have zero fan smear!
        seg_smooth = smooth and not (dz_seg < 0.04 * max(dr_seg, 0.001))
        for si in range(segs):
            sn = (si + 1) % segs
            try:
                f = bm.faces.new((rings[ri][si], rings[ri][sn], rings[ri + 1][sn], rings[ri + 1][si]))
                f.material_index = mat_idx
                f.smooth = seg_smooth
                if uv_layer is not None:
                    if not seg_smooth and dz_seg < 0.04 * max(dr_seg, 0.001):
                        for lp in f.loops:
                            lp[uv_layer].uv = ((lp.vert.co.x - ox) * 0.045, (lp.vert.co.y - oy) * 0.045)
                    else:
                        u0 = (si / float(segs)) * u_tile
                        u1 = ((si + 1) / float(segs)) * u_tile
                        for lp, uv_c in zip(f.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                            lp[uv_layer].uv = uv_c
            except ValueError:
                pass

    if cap_bot and n_r > 0:
        vc = bm.verts.new((ox, oy, oz + profile_rz[0][1]))
        for si in range(segs):
            sn = (si + 1) % segs
            try:
                f = bm.faces.new((rings[0][sn], rings[0][si], vc))
                f.material_index = mat_idx
                f.smooth = False
                if uv_layer is not None:
                    for lp in f.loops:
                        lp[uv_layer].uv = ((lp.vert.co.x - ox) * 0.045, (lp.vert.co.y - oy) * 0.045)
            except ValueError:
                pass
    if cap_top and n_r > 0:
        vc = bm.verts.new((ox, oy, oz + profile_rz[-1][1]))
        for si in range(segs):
            sn = (si + 1) % segs
            try:
                f = bm.faces.new((rings[-1][si], rings[-1][sn], vc))
                f.material_index = mat_idx
                f.smooth = False
                if uv_layer is not None:
                    for lp in f.loops:
                        lp[uv_layer].uv = ((lp.vert.co.x - ox) * 0.045, (lp.vert.co.y - oy) * 0.045)
            except ValueError:
                pass


def add_bevel_box(bm, center, size, rot_x=0.0, rot_y=0.0, rot_z=0.0,
                  mat_idx=0, uv_layer=None, uv_scale=0.055, bevel=0.0):
    m_rot = Matrix.Rotation(rot_z, 4, "Z") @ Matrix.Rotation(rot_y, 4, "Y") @ Matrix.Rotation(rot_x, 4, "X")
    m_scl = Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    xf = Matrix.Translation(center) @ m_rot @ m_scl
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=xf)
    vset = set(ret["verts"])
    faces = [f for f in bm.faces if all(v in vset for v in f.verts)]
    if bevel > 0.001:
        edges = list({e for f in faces for e in f.edges})
        b_ret = bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=1, affect="EDGES", clamp_overlap=True)
        faces = list(set(faces) | set(b_ret.get("faces", [])))
    for f in faces:
        if f.is_valid:
            f.material_index = mat_idx
            f.smooth = False
            f.normal_update()
    if uv_layer is not None:
        assign_box_uvs([f for f in faces if f.is_valid], uv_layer, uv_scale=uv_scale)


def add_beam_between(bm, p0, p1, w0, h0, w1=None, h1=None, mat_idx=0, uv_layer=None, uv_scale=0.075):
    if w1 is None:
        w1 = w0
    if h1 is None:
        h1 = h0
    v0 = Vector(p0)
    v1 = Vector(p1)
    diff = v1 - v0
    length = diff.length
    if length < 0.01:
        return
    d = diff / length
    up_ref = Vector((0.0, 0.0, 1.0)) if abs(d.z) < 0.92 else Vector((0.0, 1.0, 0.0))
    side = d.cross(up_ref).normalized()
    up = side.cross(d).normalized()
    hw0, hh0 = w0 * 0.5, h0 * 0.5
    hw1, hh1 = w1 * 0.5, h1 * 0.5
    r0 = [
        bm.verts.new(v0 - side * hw0 - up * hh0),
        bm.verts.new(v0 + side * hw0 - up * hh0),
        bm.verts.new(v0 + side * hw0 + up * hh0),
        bm.verts.new(v0 - side * hw0 + up * hh0),
    ]
    r1 = [
        bm.verts.new(v1 - side * hw1 - up * hh1),
        bm.verts.new(v1 + side * hw1 - up * hh1),
        bm.verts.new(v1 + side * hw1 + up * hh1),
        bm.verts.new(v1 - side * hw1 + up * hh1),
    ]
    new_f = []
    for i in range(4):
        ni = (i + 1) % 4
        try:
            f = bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
            f.material_index = mat_idx
            f.smooth = False
            new_f.append(f)
        except ValueError:
            pass
    for cap in (tuple(reversed(r0)), tuple(r1)):
        try:
            f = bm.faces.new(cap)
            f.material_index = mat_idx
            f.smooth = False
            new_f.append(f)
        except ValueError:
            pass
    for f in new_f:
        f.normal_update()
    if uv_layer is not None:
        assign_box_uvs(new_f, uv_layer, uv_scale=uv_scale)


def add_cyl_between(bm, p0, p1, r0, r1, segs=16, mat_idx=0, uv_layer=None, smooth=True, cap=False):
    v0 = Vector(p0)
    v1 = Vector(p1)
    diff = v1 - v0
    length = diff.length
    if length < 0.01:
        return
    d = diff / length
    ref = Vector((0.0, 0.0, 1.0)) if abs(d.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    sa = d.cross(ref).normalized()
    sb = d.cross(sa).normalized()
    ring0 = []
    ring1 = []
    for si in range(segs):
        a = (si / float(segs)) * math.tau
        radial = sa * math.cos(a) + sb * math.sin(a)
        ring0.append(bm.verts.new(v0 + radial * r0))
        ring1.append(bm.verts.new(v1 + radial * r1))
    v_len = length * 0.08
    for si in range(segs):
        sn = (si + 1) % segs
        try:
            f = bm.faces.new((ring0[si], ring0[sn], ring1[sn], ring1[si]))
            f.material_index = mat_idx
            f.smooth = smooth
            if uv_layer is not None:
                u0 = si / float(segs) * 2.0
                u1 = (si + 1) / float(segs) * 2.0
                for lp, uv_c in zip(f.loops, [(u0, 0.0), (u1, 0.0), (u1, v_len), (u0, v_len)]):
                    lp[uv_layer].uv = uv_c
        except ValueError:
            pass
    if cap:
        vc0 = bm.verts.new(v0)
        vc1 = bm.verts.new(v1)
        for si in range(segs):
            sn = (si + 1) % segs
            try:
                f0 = bm.faces.new((ring0[sn], ring0[si], vc0))
                f0.material_index = mat_idx; f0.smooth = False
                f1 = bm.faces.new((ring1[si], ring1[sn], vc1))
                f1.material_index = mat_idx; f1.smooth = False
            except ValueError:
                pass


# ---------------------------------------------------------------------------
# Asset 1A: Mustafar Klegger Corp Mining Complex (Episode III film reference)
# ---------------------------------------------------------------------------

def build_mustafar_mining_complex(imgs):
    m_gun = make_orm_mat("MustafarGunmetal", (1.0, 1.0, 1.0), 0.74, 0.42,
                         imgs["gun_alb"], imgs["gun_orm"], imgs["gun_nrm"], nrm_str=1.05)
    m_brz = make_orm_mat("MustafarBronze", (1.0, 1.0, 1.0), 0.82, 0.36,
                         imgs["brz_alb"], imgs["brz_orm"], imgs["brz_nrm"], nrm_str=0.95)
    m_truss = make_orm_mat("MustafarDarkSteel", (0.18, 0.175, 0.185), 0.78, 0.46,
                           None, imgs["gun_orm"], imgs["gun_nrm"], nrm_str=0.85)
    m_win = make_orm_mat("MustafarControlViewports", (1.0, 1.0, 1.0), 0.12, 0.16,
                         imgs["win_alb"], None, None, imgs["win_emi"], None, emi_str=3.6)
    m_amber = make_orm_mat("MustafarHeatAmber", (1.0, 0.50, 0.12), 0.10, 0.20,
                           None, None, None, None, (1.0, 0.44, 0.08), emi_str=5.2)
    m_cyan = make_orm_mat("MustafarRepulsorCyan", (0.30, 0.88, 1.0), 0.12, 0.18,
                          None, None, None, None, (0.24, 0.86, 1.0), emi_str=4.5)
    mats = [m_gun, m_brz, m_truss, m_win, m_amber, m_cyan]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    oct_rot = math.pi / 8.0

    # 1. Battered flared octagonal foundation plinth anchored at Z=-8m..22m (Z=0 nominal lava datum)
    plinth_prof = [
        (42.0, -8.0),
        (39.0, 0.0),
        (36.0, 7.0),
        (34.5, 8.2),
        (32.0, 15.0),
        (33.4, 16.5),
        (33.4, 19.5),
        (29.8, 22.0),
    ]
    add_lathe(bm, plinth_prof, 8, rot_z=oct_rot, mat_idx=0, uv_layer=uv, u_tile=8.0, v_tile=3.0,
              cap_bot=True, cap_top=True, smooth=False)
    add_lathe(bm, [(33.8, 16.6), (33.8, 19.2)], 8, rot_z=oct_rot, mat_idx=1, uv_layer=uv,
              u_tile=6.0, v_tile=0.6, smooth=False)

    # 8 Heavy lava-shield deflector fins & armor buttress pylons anchored at Z=-8m
    for i in range(8):
        a = i * (math.tau / 8.0) + oct_rot
        ca, sa = math.cos(a), math.sin(a)
        add_bevel_box(bm, (ca * 36.5, sa * 36.5, 6.0), (14.0, 4.6, 28.0),
                      rot_z=a, rot_y=0.22, mat_idx=2, uv_layer=uv, bevel=0.35)
        add_bevel_box(bm, (ca * 39.2, sa * 39.2, 2.5), (6.5, 5.4, 16.0),
                      rot_z=a, rot_y=0.30, mat_idx=1, uv_layer=uv, bevel=0.25)
        add_bevel_box(bm, (ca * 33.9, sa * 33.9, 17.8), (1.2, 3.2, 1.6),
                      rot_z=a, mat_idx=4, uv_layer=uv)

    # 2. Multi-Tier Octagonal Separatist Control Citadel (Z=22m..84m)
    tier1_prof = [
        (28.5, 22.0),
        (27.0, 32.0),
        (28.6, 33.4),
        (28.6, 35.8),
        (25.4, 37.2),
        (24.6, 44.0),
    ]
    add_lathe(bm, tier1_prof, 8, rot_z=oct_rot, mat_idx=0, uv_layer=uv, u_tile=6.0, v_tile=2.5,
              cap_top=True, smooth=False)

    # 16 Heavy beveled vertical armor ribs clasping Tier 1
    for i in range(16):
        a = i * (math.tau / 16.0)
        ca, sa = math.cos(a), math.sin(a)
        r_rib = 27.6 if (i % 2 == 0) else 25.8
        add_bevel_box(bm, (ca * r_rib, sa * r_rib, 33.0), (3.8, 2.2, 22.5),
                      rot_z=a, rot_y=0.08, mat_idx=2 if (i % 2 == 0) else 1, uv_layer=uv, bevel=0.22)

    # Cantilevered walkway gallery ring at Z=34.5m with diagonal knee-braces
    add_lathe(bm, [(28.2, 33.6), (31.4, 34.4), (31.4, 35.4), (27.8, 35.6)], 16,
              mat_idx=2, uv_layer=uv, u_tile=8.0, v_tile=0.6, smooth=False)
    for i in range(16):
        a = i * (math.tau / 16.0)
        ca, sa = math.cos(a), math.sin(a)
        add_beam_between(bm, (ca * 26.8, sa * 26.8, 27.5), (ca * 30.8, sa * 30.8, 34.0),
                         1.1, 1.3, mat_idx=2, uv_layer=uv)
        add_beam_between(bm, (ca * 31.1, sa * 31.1, 35.2), (ca * 31.1, sa * 31.1, 37.4),
                         0.4, 0.4, mat_idx=1, uv_layer=uv)
    add_lathe(bm, [(31.1, 37.1), (31.1, 37.5)], 32, mat_idx=1, uv_layer=uv, smooth=True)

    # Tier 2 Cantilevered Main Separatist Control Room Deck (Z=44..64.5m)
    tier2_under = [
        (23.5, 43.5),
        (28.2, 47.0),
        (29.0, 49.0),
        (25.6, 49.4),
    ]
    add_lathe(bm, tier2_under, 8, rot_z=oct_rot, mat_idx=0, uv_layer=uv, u_tile=6.0, v_tile=1.4,
              cap_top=True, smooth=False)
    # Recessed glowing crimson-amber panoramic viewport gallery (Z=49.2..55.4m)
    add_lathe(bm, [(25.5, 49.2), (25.5, 55.4)], 16, rot_z=oct_rot, mat_idx=3, uv_layer=uv,
              u_tile=4.0, v_tile=1.0, smooth=False)
    for i in range(24):
        a = i * (math.tau / 24.0)
        ca, sa = math.cos(a), math.sin(a)
        is_corner = (i % 3 == 0)
        add_bevel_box(bm, (ca * 26.8, sa * 26.8, 52.3),
                      (2.8 if is_corner else 1.4, 2.2 if is_corner else 0.85, 7.2),
                      rot_z=a, mat_idx=2 if is_corner else 1, uv_layer=uv, bevel=0.14)
    tier2_roof = [
        (25.6, 55.2),
        (29.6, 56.2),
        (29.8, 58.6),
        (25.5, 61.5),
        (20.2, 64.5),
    ]
    add_lathe(bm, tier2_roof, 8, rot_z=oct_rot, mat_idx=0, uv_layer=uv, u_tile=6.0, v_tile=1.8,
              cap_top=True, smooth=False)
    add_lathe(bm, [(30.0, 56.4), (30.0, 58.3)], 8, rot_z=oct_rot, mat_idx=1, uv_layer=uv,
              u_tile=6.0, v_tile=0.4, smooth=False)

    # Tier 3 Upper Command Cupola & Communications Crown (Z=64..84.5m)
    tier3_prof = [
        (19.5, 64.2),
        (18.6, 70.5),
        (19.4, 71.5),
        (16.6, 71.8),
    ]
    add_lathe(bm, tier3_prof, 8, rot_z=oct_rot, mat_idx=0, uv_layer=uv, u_tile=5.0, v_tile=1.4, smooth=False)
    add_lathe(bm, [(16.5, 71.8), (16.5, 75.2)], 16, rot_z=oct_rot, mat_idx=3, uv_layer=uv,
              u_tile=3.0, v_tile=1.0, smooth=False)
    for i in range(16):
        a = i * (math.tau / 16.0)
        add_bevel_box(bm, (math.cos(a) * 17.3, math.sin(a) * 17.3, 73.5),
                      (1.6, 0.9, 4.0), rot_z=a, mat_idx=2, uv_layer=uv, bevel=0.10)
    crown_prof = [
        (16.6, 75.0),
        (19.6, 76.2),
        (19.0, 78.6),
        (14.5, 81.8),
        (10.0, 84.5),
    ]
    add_lathe(bm, crown_prof, 8, rot_z=oct_rot, mat_idx=0, uv_layer=uv, u_tile=4.0, v_tile=1.5,
              cap_top=True, smooth=False)
    add_bevel_box(bm, (0.0, -3.5, 87.5), (11.0, 9.0, 6.5), mat_idx=2, uv_layer=uv, bevel=0.4)
    add_lathe(bm, [(4.2, 84.5), (3.4, 92.0), (2.2, 99.0), (1.1, 108.0), (0.35, 118.0)], 24,
              offset=(0.0, -3.5, 0.0), mat_idx=2, uv_layer=uv, cap_top=True, smooth=True)
    for hz in (94.0, 102.0, 110.0):
        hr = 3.8 - (hz - 94.0) * 0.11
        add_lathe(bm, [(hr, hz - 0.5), (hr * 1.45, hz), (hr, hz + 0.5)], 24,
                  offset=(0.0, -3.5, 0.0), mat_idx=1, uv_layer=uv, smooth=True)
    add_lathe(bm, [(0.85, 117.6), (0.95, 119.2), (0.45, 120.0)], 16,
              offset=(0.0, -3.5, 0.0), mat_idx=4, uv_layer=uv, cap_top=True, smooth=True)
    add_cyl_between(bm, (6.5, 4.5, 82.0), (6.5, 4.5, 106.0), 1.4, 0.35, segs=14, mat_idx=2, uv_layer=uv, cap=True)
    add_lathe(bm, [(0.9, 98.0), (4.6, 99.5), (5.2, 100.6), (4.6, 100.8)], 24,
              offset=(6.5, 4.5, 0.0), mat_idx=1, uv_layer=uv, smooth=True)

    # 3. Four Tall Industrial Exhaust Stacks with Flanged Caps & Heat-Radiator Fins
    stacks = [
        (-16.0, -24.0, 18.0, 114.0, 4.2),
        (16.0, -24.0, 18.0, 106.0, 3.8),
        (-21.0, 18.0, 20.0, 92.0, 3.4),
        (19.0, -14.0, 22.0, 96.0, 3.2),
    ]
    for sx, sy, sz0, sz1, sr in stacks:
        add_lathe(bm, [(sr * 1.9, sz0 - 8.0), (sr * 1.65, sz0 + 10.0), (sr * 1.25, sz0 + 14.0)], 8,
                  offset=(sx, sy, 0.0), mat_idx=2, uv_layer=uv, cap_top=True, smooth=False)
        add_lathe(bm, [
            (sr * 1.15, sz0 + 12.0),
            (sr * 1.04, (sz0 + sz1) * 0.5),
            (sr * 0.90, sz1 - 8.0),
            (sr * 1.24, sz1 - 6.8),
            (sr * 1.24, sz1 - 4.5),
            (sr * 0.94, sz1 - 3.8),
            (sr * 0.94, sz1),
            (sr * 0.72, sz1),
            (sr * 0.68, sz1 - 3.5),
        ], 24, offset=(sx, sy, 0.0), mat_idx=0, uv_layer=uv, u_tile=4.0, v_tile=4.0, smooth=True)
        add_lathe(bm, [(sr * 0.96, sz1 - 6.4), (sr * 0.96, sz1 - 4.9)], 24,
                  offset=(sx, sy, 0.0), mat_idx=4, uv_layer=uv, smooth=True)
        for fi in range(10):
            fz = sz0 + 28.0 + fi * ((sz1 - sz0 - 38.0) / 10.0)
            t = (fz - sz0) / max(sz1 - sz0, 1.0)
            fr = sr * (1.12 - 0.18 * t)
            add_lathe(bm, [(fr, fz - 0.45), (fr * 1.50, fz - 0.25), (fr * 1.50, fz + 0.25), (fr, fz + 0.45)],
                      24, offset=(sx, sy, 0.0), mat_idx=1, uv_layer=uv, u_tile=4.0, v_tile=0.25, smooth=True)
        for tz in (sz0 + 24.0, sz0 + 48.0):
            ang_in = math.atan2(-sy, -sx)
            p_out = (sx + math.cos(ang_in) * sr, sy + math.sin(ang_in) * sr, tz)
            p_in = (math.cos(ang_in) * 20.0, math.sin(ang_in) * 20.0, tz)
            add_beam_between(bm, p_out, p_in, 1.8, 2.0, mat_idx=2, uv_layer=uv)
        ang_p = math.atan2(sy, sx) + 0.55
        px = sx + math.cos(ang_p) * sr * 1.32
        py = sy + math.sin(ang_p) * sr * 1.32
        add_cyl_between(bm, (px, py, sz0 + 4.0), (px, py, sz1 - 9.0), 0.78, 0.78, segs=12, mat_idx=1, uv_layer=uv)

    # 4. Cantilevered Circular Landing Pad (+Y front flank at Z=36m) with Crisp Flat Deck & Rim Lights
    pad_cx, pad_cy, pad_cz = 14.0, 62.0, 36.0
    pad_r = 21.5
    ang_pad = math.atan2(pad_cy, pad_cx)
    p_cit = Vector((math.cos(ang_pad) * 25.0, math.sin(ang_pad) * 25.0, pad_cz))
    p_pad = Vector((pad_cx - math.cos(ang_pad) * (pad_r - 2.0), pad_cy - math.sin(ang_pad) * (pad_r - 2.0), pad_cz))
    add_beam_between(bm, p_cit, p_pad, 10.5, 3.2, mat_idx=0, uv_layer=uv)
    p_cit_lo = Vector((math.cos(ang_pad) * 32.0, math.sin(ang_pad) * 32.0, 12.0))
    add_beam_between(bm, p_cit_lo, p_pad - Vector((0.0, 0.0, 2.5)), 2.4, 2.8, mat_idx=2, uv_layer=uv)

    # 36-seg beveled circular landing pad disc (flat deck rings now properly flat-shaded!)
    pad_prof = [
        (5.5, -9.5),
        (12.0, -5.0),
        (19.5, -2.2),
        (pad_r, -0.6),
        (pad_r, 1.2),
        (pad_r - 1.2, 1.8),
        (pad_r - 2.2, 1.25),
        (12.0, 1.25),
        (4.0, 1.25),
    ]
    add_lathe(bm, pad_prof, 36, offset=(pad_cx, pad_cy, pad_cz), mat_idx=0, uv_layer=uv,
              u_tile=6.0, v_tile=2.0, cap_top=True, cap_bot=True, smooth=True)
    # Recessed inner glowing amber landing circle + crosshairs + bronze rim collar
    add_lathe(bm, [(pad_r - 4.4, 1.38), (pad_r - 3.4, 1.38)], 36,
              offset=(pad_cx, pad_cy, pad_cz), mat_idx=4, uv_layer=uv, smooth=False)
    add_lathe(bm, [(9.2, 1.38), (10.0, 1.38)], 36,
              offset=(pad_cx, pad_cy, pad_cz), mat_idx=1, uv_layer=uv, smooth=False)
    add_lathe(bm, [(pad_r + 0.18, -0.1), (pad_r + 0.18, 0.8)], 36,
              offset=(pad_cx, pad_cy, pad_cz), mat_idx=1, uv_layer=uv, smooth=True)
    for i in range(4):
        a = ang_pad + i * (math.pi * 0.5)
        add_bevel_box(bm, (pad_cx + math.cos(a) * 13.5, pad_cy + math.sin(a) * 13.5, pad_cz + 1.32),
                      (6.0, 0.85, 0.16), rot_z=a, mat_idx=1, uv_layer=uv)
    # 16 Amber perimeter hazard beacon housings + 8 radial under-deck truss brackets
    for i in range(16):
        a = i * (math.tau / 16.0)
        ca, sa = math.cos(a), math.sin(a)
        add_bevel_box(bm, (pad_cx + ca * (pad_r - 0.6), pad_cy + sa * (pad_r - 0.6), pad_cz + 2.1),
                      (1.3, 1.5, 1.2), rot_z=a, mat_idx=2, uv_layer=uv, bevel=0.10)
        add_bevel_box(bm, (pad_cx + ca * (pad_r - 0.2), pad_cy + sa * (pad_r - 0.2), pad_cz + 2.4),
                      (0.8, 0.9, 0.6), rot_z=a, mat_idx=4, uv_layer=uv)
        if i % 2 == 0:
            add_beam_between(bm,
                             (pad_cx + ca * 6.0, pad_cy + sa * 6.0, pad_cz - 8.5),
                             (pad_cx + ca * (pad_r - 1.5), pad_cy + sa * (pad_r - 1.5), pad_cz - 1.2),
                             1.2, 1.5, mat_idx=2, uv_layer=uv)
    for sgn in (-1.0, 1.0):
        perp = Vector((-math.sin(ang_pad), math.cos(ang_pad), 0.0)) * sgn
        p_foot = Vector((math.cos(ang_pad) * 35.0, math.sin(ang_pad) * 35.0, 4.0)) + perp * 11.0
        p_head = Vector((pad_cx, pad_cy, pad_cz - 5.5)) + perp * 9.5
        add_beam_between(bm, p_foot, p_head, 2.6, 2.8, mat_idx=2, uv_layer=uv)

    # 5. TWO Dramatic Cantilevered Open-Truss Lava Collector Arms extending out over the caldera!
    def build_collector_arm(yaw_deg, arm_len, slope_deg, z_attach, n_bays):
        yaw = math.radians(yaw_deg)
        slope = math.radians(slope_deg)
        fwd = Vector((math.cos(yaw) * math.cos(slope), math.sin(yaw) * math.cos(slope), math.sin(slope)))
        right = Vector((-math.sin(yaw), math.cos(yaw), 0.0))
        # Correct right-handed UP vector (+Z)! (fwd x right = +Z)
        up = fwd.cross(right).normalized()

        root = Vector((math.cos(yaw) * 24.0, math.sin(yaw) * 24.0, z_attach))
        add_bevel_box(bm, root - fwd * 1.5, (14.0, 16.0, 15.0), rot_z=yaw, mat_idx=0, uv_layer=uv, bevel=0.5)
        # Tall suspension crane pylon tower on citadel shoulder supporting upper tension cables/beams
        pylon_top = Vector((math.cos(yaw) * 23.0, math.sin(yaw) * 23.0, z_attach + 32.0))
        for sgn in (-1.0, 1.0):
            add_beam_between(bm,
                             root + right * (sgn * 5.8) - Vector((0.0, 0.0, 2.0)),
                             pylon_top + right * (sgn * 4.2),
                             2.2, 2.4, mat_idx=2, uv_layer=uv)
        add_beam_between(bm, pylon_top - right * 4.5, pylon_top + right * 4.5, 2.4, 2.6, mat_idx=1, uv_layer=uv)

        bay_pts = []
        for bi in range(n_bays + 1):
            t = bi / float(n_bays)
            dist = t * arm_len
            c = root + fwd * dist
            hw = 5.6 * (1.0 - t * 0.34)
            hh = 4.8 * (1.0 - t * 0.36)
            corners = (
                c - right * hw - up * hh,  # 0: bot-left
                c + right * hw - up * hh,  # 1: bot-right
                c + right * hw + up * hh,  # 2: top-right
                c - right * hw + up * hh,  # 3: top-left
            )
            bay_pts.append((c, hw, hh, corners))

        for bi in range(n_bays):
            _, hw0, hh0, c0 = bay_pts[bi]
            _, hw1, hh1, c1 = bay_pts[bi + 1]
            chord_sz = 1.25 - 0.35 * (bi / float(n_bays))
            for k in range(4):
                add_beam_between(bm, c0[k], c1[k], chord_sz, chord_sz, mat_idx=2, uv_layer=uv)
                kn = (k + 1) % 4
                add_beam_between(bm, c1[k], c1[kn], chord_sz * 0.72, chord_sz * 0.72, mat_idx=2, uv_layer=uv)
                if k in (0, 2):
                    add_beam_between(bm, c0[k], c1[kn], chord_sz * 0.52, chord_sz * 0.52,
                                     mat_idx=1 if k == 2 else 2, uv_layer=uv)
                else:
                    add_beam_between(bm, c0[k], c1[kn], chord_sz * 0.58, chord_sz * 0.58, mat_idx=2, uv_layer=uv)
                    add_beam_between(bm, c0[kn], c1[k], chord_sz * 0.58, chord_sz * 0.58, mat_idx=2, uv_layer=uv)

            mid_bot = (c0[0] + c0[1] + c1[0] + c1[1]) * 0.25
            bay_len = (bay_pts[bi + 1][0] - bay_pts[bi][0]).length
            # Top maintenance catwalk deck plate along upper chords
            add_beam_between(bm, (c0[2] + c0[3]) * 0.5 - up * 0.3, (c1[2] + c1[3]) * 0.5 - up * 0.3,
                             hw0 * 1.10, 0.55, hw1 * 1.10, 0.55, mat_idx=0, uv_layer=uv)
            # Subtle recessed cyan repulsor-shield emitter pad mounted UNDERNEATH the collector truss!
            if bi >= 2 and bi % 2 == 0:
                add_bevel_box(bm, mid_bot - up * 1.1, (bay_len * 0.50, hw0 * 1.10, 1.3),
                              rot_z=yaw, rot_y=-slope, mat_idx=1, uv_layer=uv, bevel=0.12)
                add_bevel_box(bm, mid_bot - up * 1.80, (bay_len * 0.34, hw0 * 0.72, 0.45),
                              rot_z=yaw, rot_y=-slope, mat_idx=5, uv_layer=uv)

        # Heavy twin hydraulic support pistons anchored back into the armored plinth
        for bi_anc, z_anc, r_anc in [(3, 10.0, 34.0), (5, 2.0, 38.0)]:
            if bi_anc < len(bay_pts):
                _, _, _, cb = bay_pts[bi_anc]
                for sgn, ci in [(-1.0, 0), (1.0, 1)]:
                    p_base = Vector((math.cos(yaw) * r_anc, math.sin(yaw) * r_anc, z_anc)) + right * (sgn * 7.5)
                    p_mid = p_base.lerp(cb[ci], 0.55)
                    add_cyl_between(bm, p_base, p_mid, 1.65, 1.55, segs=14, mat_idx=2, uv_layer=uv, cap=True)
                    d_p = (cb[ci] - p_base).normalized()
                    add_cyl_between(bm, p_mid - d_p * 1.2, p_mid + d_p * 0.6,
                                    2.15, 2.15, segs=14, mat_idx=1, uv_layer=uv, cap=True)
                    add_cyl_between(bm, p_mid, cb[ci], 1.05, 1.05, segs=14, mat_idx=1, uv_layer=uv, cap=True)

        # Upper tension suspension stay-beams from shoulder crane pylon to mid & outer bays
        for bi_top in (4, min(n_bays - 2, 7)):
            if bi_top < len(bay_pts):
                _, _, _, ct = bay_pts[bi_top]
                for sgn, ci in [(-1.0, 3), (1.0, 2)]:
                    add_cyl_between(bm, pylon_top + right * (sgn * 4.0), ct[ci], 0.68, 0.55, segs=10, mat_idx=2, uv_layer=uv)

        # Twin heat-shielded cylindrical siphon pipes with expansion flanges slung along both flanks
        for sgn in (-1.0, 1.0):
            p_start = root + right * (sgn * 6.8) - up * 1.0
            p_end = bay_pts[-1][0] + right * (sgn * 4.4) - up * 0.6
            add_cyl_between(bm, p_start, p_end, 1.28, 1.05, segs=16, mat_idx=1, uv_layer=uv, cap=True)
            for fi in range(1, n_bays):
                ft = fi / float(n_bays)
                pf = p_start.lerp(p_end, ft)
                d_pipe = (p_end - p_start).normalized()
                add_cyl_between(bm, pf - d_pipe * 0.6, pf + d_pipe * 0.6, 1.78, 1.78, segs=16, mat_idx=2, uv_layer=uv, cap=True)

        # Articulated Overhead Crane Gantries & Trolley Hoists + Hanging Lava Collector Scoop Heads!
        for gi in (max(3, n_bays // 2), n_bays - 1):
            gc, ghw, ghh, g_c = bay_pts[gi]
            arch_top = gc + up * (ghh + 8.5)
            # Straddling gantry legs rising ABOVE top chords
            add_beam_between(bm, g_c[3], arch_top - right * (ghw * 0.85), 1.45, 1.45, mat_idx=1, uv_layer=uv)
            add_beam_between(bm, g_c[2], arch_top + right * (ghw * 0.85), 1.45, 1.45, mat_idx=1, uv_layer=uv)
            add_beam_between(bm, arch_top - right * (ghw * 1.25), arch_top + right * (ghw * 1.25), 2.4, 2.2, mat_idx=0, uv_layer=uv)
            # Crane trolley control cabin & amber beacon sitting proudly atop gantry
            add_bevel_box(bm, arch_top + up * 2.4, (6.2, 5.2, 3.6), rot_z=yaw, mat_idx=2, uv_layer=uv, bevel=0.25)
            add_bevel_box(bm, arch_top + up * 4.5, (1.5, 1.5, 0.9), rot_z=yaw, mat_idx=4, uv_layer=uv)

            # Hanging Lava Energy Collector Scoop Head suspended below gantry toward caldera
            scoop_drop = 16.5 if gi == n_bays - 1 else 12.5
            scoop_top = Vector((gc.x, gc.y, gc.z - ghh - 1.2))
            scoop_bot = Vector((gc.x, gc.y, gc.z - ghh - scoop_drop))
            for sgn in (-1.0, 1.0):
                add_cyl_between(bm, scoop_top + right * (sgn * 2.5),
                                scoop_bot + right * (sgn * 2.2) + Vector((0.0, 0.0, 6.2)),
                                0.70, 0.58, segs=12, mat_idx=2, uv_layer=uv)
            sc_r = 5.6 if gi == n_bays - 1 else 4.4
            add_lathe(bm, [
                (sc_r * 0.45, 7.2),
                (sc_r * 0.70, 5.2),
                (sc_r * 0.98, 2.2),
                (sc_r * 1.06, 0.4),
                (sc_r * 0.88, 0.0),
                (sc_r * 0.72, 1.8),
            ], 24, offset=(scoop_bot.x, scoop_bot.y, scoop_bot.z), mat_idx=0, uv_layer=uv,
                      u_tile=4.0, v_tile=1.5, cap_top=True, smooth=True)
            add_lathe(bm, [(sc_r * 0.70, 0.5), (sc_r * 0.80, 1.6), (sc_r * 0.44, 2.6)], 24,
                      offset=(scoop_bot.x, scoop_bot.y, scoop_bot.z), mat_idx=4, uv_layer=uv, cap_bot=True, smooth=True)
            for fi in range(4):
                fa = yaw + fi * (math.pi * 0.5)
                add_bevel_box(bm, (scoop_bot.x + math.cos(fa) * sc_r * 0.96,
                                   scoop_bot.y + math.sin(fa) * sc_r * 0.96,
                                   scoop_bot.z + 3.6),
                              (2.8, 0.95, 5.6), rot_z=fa, rot_y=0.20, mat_idx=1, uv_layer=uv, bevel=0.10)

        tip_c = bay_pts[-1][0]
        add_beam_between(bm, tip_c, tip_c + fwd * 12.0, 1.8, 1.6, 0.7, 0.7, mat_idx=1, uv_layer=uv)
        add_bevel_box(bm, tip_c + fwd * 12.4, (1.6, 1.6, 1.6), rot_z=yaw, mat_idx=4, uv_layer=uv)

    build_collector_arm(yaw_deg=8.0, arm_len=116.0, slope_deg=-6.5, z_attach=42.0, n_bays=10)
    build_collector_arm(yaw_deg=162.0, arm_len=92.0, slope_deg=-4.5, z_attach=38.0, n_bays=8)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("MustafarMiningComplexMesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("MustafarMiningComplex", mesh)
    for m in mats:
        obj.data.materials.append(m)
    bpy.context.collection.objects.link(obj)
    return obj


# ---------------------------------------------------------------------------
# Asset 1B: Mustafar Sculpted Jagged Obsidian-Basalt Volcanic Massif
# Uses isotropic subdivided icospheres deformed with 3D volcanic ridge +
# Voronoi fracture facets + tilted basalt strata ledges (ZERO smooth cones,
# ZERO stacked grid rings!)
# ---------------------------------------------------------------------------

def _ridged_3d(x, y, z, octaves=4):
    acc = 0.0
    amp = 0.55
    freq = 1.0
    norm = 0.0
    for oi in range(octaves):
        n = (
            math.sin(x * freq * 1.63 + y * freq * 1.17 + oi * 1.91) * 0.44 +
            math.cos(y * freq * 2.09 - z * freq * 1.37 + oi * 2.53) * 0.34 +
            math.sin(z * freq * 1.87 + x * freq * 1.49 - oi * 1.27) * 0.22
        )
        r = 1.0 - abs(n)
        acc += (r * r) * amp
        norm += amp
        amp *= 0.50
        freq *= 2.07
    return acc / max(norm, 1e-6)


def _fracture_3d(x, y, z):
    # Sharp angular basalt cleavage planes using multi-plane min-fold distance
    planes = (
        (0.82, 0.51, 0.26, 0.0),
        (-0.64, 0.72, 0.27, 1.3),
        (0.28, -0.89, 0.36, 2.7),
        (-0.77, -0.46, 0.44, 4.1),
        (0.42, 0.35, -0.84, 5.2),
    )
    acc = 0.0
    for px, py, pz, ph in planes:
        d = x * px + y * py + z * pz + ph
        # Triangle wave cleavage ridge
        tri = abs((d % 2.0) - 1.0)
        acc += tri
    return acc / float(len(planes))


def build_mustafar_volcanic_crags(imgs):
    m_rock = make_orm_mat("MustafarBasaltRock", (1.0, 1.0, 1.0), 0.14, 0.70,
                          imgs["rock_alb"], imgs["rock_orm"], imgs["rock_nrm"],
                          imgs["rock_emi"], None, emi_str=6.2, nrm_str=1.40)

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    def add_sculpted_ridge(ox, oy, z_base, height, rx, ry, yaw, lean_x, lean_y, seed_ph, subdiv=5):
        ret = bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0)
        verts = ret["verts"]
        vset = set(verts)
        cyaw, syaw = math.cos(yaw), math.sin(yaw)

        for v in verts:
            ux, uy, uz = v.co.x, v.co.y, v.co.z
            # Map upper hemisphere (uz >= 0) to full peak height t in [0..1];
            # lower hemisphere (uz < 0) folds cleanly into a flared grounded basalt plinth at z_base!
            if uz <= 0.0:
                t = 0.0
                # Flared angular talus skirt spreading firmly into the caldera (ZERO bulbous pinch!)
                h_len = math.hypot(ux, uy)
                if h_len > 1e-4:
                    hx, hy = ux / h_len, uy / h_len
                else:
                    hx, hy = 0.0, 0.0
                # Map lower hemisphere toward outer foot rim + flat bottom cap
                foot_scale = max(0.0, 1.0 + uz)  # 1.0 at equator -> 0.0 at bottom pole
                radial_env = (1.18 + 0.16 * math.cos(math.atan2(hy, hx) * 3.0 + seed_ph)) * foot_scale
                lx = hx * rx * radial_env
                ly = hy * ry * radial_env
                wx = lx * cyaw - ly * syaw
                wy = lx * syaw + ly * cyaw
                v.co = Vector((ox + wx, oy + wy, z_base))
                continue

            # Height parameter t in (0..1]
            t = uz
            h_len = math.hypot(ux, uy)
            hx = ux / h_len if h_len > 1e-4 else math.cos(seed_ph)
            hy = uy / h_len if h_len > 1e-4 else math.sin(seed_ph)
            ang_h = math.atan2(hy, hx)

            # Broad flared talus skirt at t=0 tapering into jagged knife-edge basalt ridge crest!
            # Notice at t=0, radial_profile == 1.18 matching the skirt equator seamlessly.
            radial_profile = 1.18 * math.pow(1.0 - t, 0.68) + 0.06 * (1.0 - t)
            # Compress minor axis strongly toward peak to form sharp fractured volcanic blades (not cones!)
            blade_y = 1.0 - 0.62 * math.pow(t, 0.85)
            # Angular columnar basalt radial ribbing (sharp crag buttresses radiating from spine)
            rib_ang = (
                0.20 * math.cos(ang_h * 3.0 + seed_ph + t * 1.6) +
                0.14 * (1.0 - 2.0 * abs(math.sin(ang_h * 2.5 - t * 2.2 + seed_ph))) +
                0.10 * math.cos(ang_h * 5.0 + t * 3.1)
            )
            r_mult = radial_profile * (1.0 + rib_ang * (0.45 + 0.55 * (1.0 - t)))

            lx = hx * rx * r_mult
            ly = hy * ry * r_mult * blade_y
            wx = lx * cyaw - ly * syaw
            wy = lx * syaw + ly * cyaw

            # Jagged asymmetric ridge profile along the peak crest (multi-tooth ridge line!)
            z_raw = z_base + math.pow(t, 0.88) * height
            ridge_teeth = (
                math.sin(hx * 3.4 + seed_ph) * 0.12 +
                math.cos(hx * 6.8 - hy * 2.2 + seed_ph * 1.7) * 0.05
            ) * height * math.pow(t, 1.25)
            z = max(z_base + 0.2, z_raw + ridge_teeth)

            cx = ox + lean_x * math.pow(t, 1.35) + math.sin(t * 3.6 + seed_ph) * rx * 0.10
            cy = oy + lean_y * math.pow(t, 1.35) + math.cos(t * 3.0 - seed_ph) * ry * 0.08
            px = cx + wx
            py = cy + wy

            # 1. Sharp oblique stratified volcanic cliff ledges (stair-stepped basalt terraces!)
            tilt_s = z * 0.22 + px * 0.048 - py * 0.036 + seed_ph
            # Sawtooth-like terrace shelf wave for crisp overhanging volcanic ledges
            terrace = (math.sin(tilt_s) + 0.42 * math.sin(tilt_s * 2.0 + 0.5) + 0.18 * math.sin(tilt_s * 3.0))
            strata_push = terrace * 1.85 * (0.30 + 0.70 * (1.0 - t * 0.55))

            # 2. Sharp Voronoi/cleavage basalt cliff fracture facets
            cleav = _fracture_3d(px * 0.072 + seed_ph, py * 0.072, z * 0.080)
            # 3. High-frequency ridged crag noise
            crag = _ridged_3d(px * 0.064 + seed_ph, py * 0.064 - seed_ph, z * 0.070, octaves=4)

            rad_len = math.hypot(wx, wy)
            dxn = wx / rad_len if rad_len > 1e-4 else math.cos(seed_ph)
            dyn = wy / rad_len if rad_len > 1e-4 else math.sin(seed_ph)

            disp_env = math.sin(min(1.0, t * 1.05) * math.pi * 0.92)
            disp = ((crag - 0.42) * 7.8 + (cleav - 0.50) * 6.8 + strata_push) * (0.35 + 0.65 * disp_env)
            fx = px + dxn * disp
            fy = py + dyn * disp
            fz = z + (crag - 0.48) * 3.8 * (1.0 - abs(t - 0.52) * 1.4)
            v.co = Vector((fx, fy, max(z_base + 0.15, fz)))

        faces = [f for f in bm.faces if all(v in vset for v in f.verts)]
        for f in faces:
            f.material_index = 0
            f.normal_update()
            f.smooth = True
            angles = [math.atan2(lp.vert.co.y - oy, lp.vert.co.x - ox) for lp in f.loops]
            a_ref = angles[0]
            for lp, ang in zip(f.loops, angles):
                da = ang - a_ref
                if da > math.pi:
                    ang -= math.tau
                elif da < -math.pi:
                    ang += math.tau
                u_c = (ang / math.tau) * 2.5 + seed_ph * 0.3
                v_c = max(0.0, min(1.0, (lp.vert.co.z + 4.0) / 78.0))
                lp[uv].uv = (u_c, v_c)

    # Fused basalt volcanic island plinth & 5 jagged asymmetric volcanic ridges (ZERO onion pinch, ZERO cones!)
    add_sculpted_ridge(0.0, 0.0, -4.0, 74.0, 27.0, 17.5, 0.32, 10.0, -5.5, 0.4, subdiv=5)
    add_sculpted_ridge(-18.5, 9.5, -4.0, 54.0, 22.0, 14.5, 1.42, -8.5, 4.5, 1.9, subdiv=5)
    add_sculpted_ridge(20.5, 7.0, -4.0, 45.0, 20.5, 13.5, -0.78, 10.5, 3.0, 3.3, subdiv=4)
    add_sculpted_ridge(6.5, -18.5, -4.0, 38.0, 19.5, 13.5, 2.15, 4.5, -9.0, 4.7, subdiv=4)
    add_sculpted_ridge(-13.5, -14.5, -4.0, 28.0, 17.0, 12.0, -1.85, -7.0, -5.5, 5.8, subdiv=4)
    # Jagged cooled-basalt shore buttresses fusing the massif seamlessly into the lava caldera
    add_sculpted_ridge(29.0, -9.5, -4.0, 19.0, 16.0, 10.5, 0.88, 6.0, -3.0, 2.6, subdiv=4)
    add_sculpted_ridge(-27.0, -5.5, -4.0, 17.0, 15.0, 10.0, -2.35, -5.5, -2.0, 1.1, subdiv=4)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("MustafarVolcanicCragsMesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("MustafarVolcanicCrags", mesh)
    obj.data.materials.append(m_rock)
    bpy.context.collection.objects.link(obj)
    # Crisp angular basalt cliff edge breaks at 34 deg while keeping organic flow
    mod = obj.modifiers.new("BasaltSharpRidges", "EDGE_SPLIT")
    mod.split_angle = math.radians(34.0)
    return obj


# ---------------------------------------------------------------------------
# Export & Studio Preview Render Helpers
# ---------------------------------------------------------------------------

def report_and_export(obj, glb_path):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.gltf(
        filepath=glb_path,
        use_selection=True,
        export_format="GLB",
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_image_quality=86,
    )
    depsgraph = bpy.context.evaluated_depsgraph_get()
    eval_obj = obj.evaluated_get(depsgraph)
    eval_mesh = eval_obj.to_mesh()
    tris = sum(max(0, len(p.vertices) - 2) for p in eval_mesh.polygons)
    cos = [v.co for v in eval_mesh.vertices]
    xs = [c.x for c in cos]; ys = [c.y for c in cos]; zs = [c.z for c in cos]
    eval_obj.to_mesh_clear()
    sz_mb = os.path.getsize(glb_path) / (1024.0 * 1024.0)
    print(
        f"EXPORTED: {glb_path} | size={sz_mb:.2f} MB | tris={tris} | "
        f"X=[{min(xs):.2f},{max(xs):.2f}] Y=[{min(ys):.2f},{max(ys):.2f}] Z=[{min(zs):.2f},{max(zs):.2f}]"
    )


def render_studio_preview(obj, out_png, cam_loc, target_loc, bg_col, key_col, key_eng, rim_col, rim_eng, fill_col, fill_eng, ground_col=None):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 576
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Punchy"
    except Exception:
        pass
    scene.view_settings.exposure = 0.25

    studio_objs = []
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (*bg_col, 1.0)
        bg.inputs[1].default_value = 1.15

    if ground_col is not None:
        bpy.ops.mesh.primitive_plane_add(size=1400.0, location=(0.0, 0.0, 0.0))
        g_obj = bpy.context.active_object
        gmat = bpy.data.materials.new("PreviewGround")
        gmat.use_nodes = True
        gbsdf = gmat.node_tree.nodes.get("Principled BSDF")
        gbsdf.inputs["Base Color"].default_value = (*ground_col, 1.0)
        gbsdf.inputs["Roughness"].default_value = 0.65
        gbsdf.inputs["Emission Color"].default_value = (ground_col[0] * 1.5, ground_col[1] * 0.7, ground_col[2] * 0.15, 1.0)
        gbsdf.inputs["Emission Strength"].default_value = 0.65
        g_obj.data.materials.append(gmat)
        studio_objs.append(g_obj)

    def add_sun(name, rot_deg, col, eng):
        ld = bpy.data.lights.new(name=name, type="SUN")
        ld.color = col
        ld.energy = eng
        lo = bpy.data.objects.new(name=name, object_data=ld)
        lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lo)
        studio_objs.append(lo)

    add_sun("KeySun", (48.0, 14.0, -34.0), key_col, key_eng)
    add_sun("RimSun", (36.0, -18.0, 142.0), rim_col, rim_eng)
    add_sun("UnderLavaFill", (148.0, 0.0, 24.0), fill_col, fill_eng)

    cam_d = bpy.data.cameras.new("PreviewCam")
    cam_d.lens = 35.0
    cam_d.clip_end = 5000.0
    cam_o = bpy.data.objects.new("PreviewCam", cam_d)
    cam_o.location = Vector(cam_loc)
    direction = Vector(target_loc) - Vector(cam_loc)
    cam_o.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o
    studio_objs.append(cam_o)

    scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)

    for so in studio_objs:
        bpy.data.objects.remove(so, do_unlink=True)
    bpy.data.worlds.remove(world)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    imgs = generate_mustafar_textures()

    # 1. Mustafar Klegger Corp Mining Complex
    mine = build_mustafar_mining_complex(imgs)
    report_and_export(mine, os.path.join(ENV_DIR, "mustafar_mining_complex.glb"))
    render_studio_preview(
        mine,
        os.path.join(AUDIT_DIR, "mustafar_complex_closeup.png"),
        cam_loc=(152.0, 248.0, 118.0),
        target_loc=(14.0, 8.0, 48.0),
        bg_col=(0.24, 0.085, 0.045),
        key_col=(1.0, 0.80, 0.58), key_eng=4.6,
        rim_col=(1.0, 0.52, 0.22), rim_eng=3.8,
        fill_col=(1.0, 0.42, 0.12), fill_eng=3.0,
        ground_col=(0.36, 0.09, 0.02),
    )
    bpy.data.objects.remove(mine, do_unlink=True)

    # 2. Mustafar Volcanic Basalt Crags
    crags = build_mustafar_volcanic_crags(imgs)
    report_and_export(crags, os.path.join(ENV_DIR, "mustafar_volcanic_crags.glb"))
    render_studio_preview(
        crags,
        os.path.join(AUDIT_DIR, "mustafar_crags_closeup.png"),
        cam_loc=(112.0, 132.0, 56.0),
        target_loc=(2.0, -2.0, 32.0),
        bg_col=(0.24, 0.085, 0.045),
        key_col=(1.0, 0.84, 0.66), key_eng=4.8,
        rim_col=(1.0, 0.54, 0.20), rim_eng=4.0,
        fill_col=(1.0, 0.38, 0.08), fill_eng=2.8,
        ground_col=(0.40, 0.10, 0.02),
    )
    bpy.data.objects.remove(crags, do_unlink=True)


if __name__ == "__main__":
    main()
