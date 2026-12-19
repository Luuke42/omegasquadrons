# Build film-grade AAA hero landmark GLBs for Godot Squadrons v0.15.0 in Blender 5.3.1
# Exports:
#   assets/env/scarif_citadel.glb   (Rogue One Scarif Imperial Data Vault Citadel Tower)
#   assets/env/tipoca_city.glb      (Episode II Kamino Tipoca City multi-pod cloning complex)
#   assets/env/umbara_flora.glb     (Clone Wars Umbara arched glowing tendril flora & spore pods)
#   assets/env/umbara_spire.glb     (Clone Wars Umbara sculpted twisting obsidian monolith spire)
#   assets/env/umbara_airbase.glb   (Clone Wars Umbaran circular sunken airbase + 4 dome hangars + needle tower)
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


def height_to_normal(height_2d, strength=3.6):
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


def save_rgb_image(rgb_float, filepath, is_data=False, quality=86):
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


def make_orm_mat(name, base_col=(1.0, 1.0, 1.0), metallic=0.2, roughness=0.45,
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


def generate_all_landmark_textures():
    imgs = {}
    w, h = 1024, 1024
    u = np.linspace(0.0, 1.0, w, endpoint=False, dtype=np.float32)[None, :]
    v = np.linspace(0.0, 1.0, h, endpoint=False, dtype=np.float32)[:, None]

    # ------------------------------------------------------------------
    # 1. Scarif Citadel: Fine weathered brutalist Imperial concrete/durasteel
    #    ZERO coarse checkerboard! Subtle formwork lines & salt streaks.
    # ------------------------------------------------------------------
    f_mac = tileable_fbm(h, w, 5, (8, 8), 20161)
    f_mic = tileable_fbm(h, w, 4, (40, 40), 20162)
    f_stk = tileable_fbm(h, w, 4, (20, 4), 20163)

    # Subtle architectural cast-concrete pour seams (horizontal dominant, ultra-thin!)
    fy = (v * 16.0) % 1.0
    iy = (v * 16.0).astype(np.int32)
    fx = ((u * 8.0) + (iy % 2) * 0.5) % 1.0
    ix = (((u * 8.0) + (iy % 2) * 0.5) % 8.0).astype(np.int32)
    seam_h = ((fy < 0.009) | (fy > 0.991)).astype(np.float32)
    seam_v = ((fx < 0.006) | (fx > 0.994)).astype(np.float32) * 0.65
    seam = np.maximum(seam_h, seam_v)

    rng_s = np.random.default_rng(20164)
    # Very gentle +/- 2.5% tonal variance across slabs (NEVER checkerboard!)
    slab_tint = rng_s.uniform(-0.024, 0.024, size=(16, 8)).astype(np.float32)[iy % 16, ix % 8]
    rain_streak = np.clip((f_stk - 0.52) * 1.4, 0.0, 1.0) * 0.055

    # Warm sunlit brutalist pale concrete-durasteel grey
    base = 0.66 + slab_tint + (f_mac - 0.5) * 0.075 + (f_mic - 0.5) * 0.032 - rain_streak
    base = base * (1.0 - seam * 0.24)
    salb = np.empty((h, w, 3), dtype=np.float32)
    salb[:, :, 0] = np.clip(base * 0.985, 0.28, 0.88)
    salb[:, :, 1] = np.clip(base * 0.995, 0.28, 0.89)
    salb[:, :, 2] = np.clip(base * 1.015, 0.30, 0.91)

    sht = 0.55 + slab_tint * 0.8 + (f_mic - 0.5) * 0.16 - seam * 0.34 - rain_streak * 0.25
    snrm = height_to_normal(sht, strength=3.2)
    srgh = np.clip(0.62 + (f_mac - 0.5) * 0.16 + rain_streak * 1.6 + seam * 0.20, 0.42, 0.88)
    smet = np.clip(0.14 - rain_streak * 0.6 - seam * 0.10 + (f_mic - 0.5) * 0.04, 0.04, 0.28)
    sorm = np.stack([np.ones_like(srgh), srgh, smet], axis=-1)

    imgs["scarif_alb"] = save_rgb_image(salb, os.path.join(TEX_TMP_DIR, "scarif_concrete_alb.jpg"), is_data=False, quality=86)
    imgs["scarif_nrm"] = save_rgb_image(snrm, os.path.join(TEX_TMP_DIR, "scarif_concrete_nrm.jpg"), is_data=True, quality=90)
    imgs["scarif_orm"] = save_rgb_image(sorm, os.path.join(TEX_TMP_DIR, "scarif_concrete_orm.jpg"), is_data=True, quality=88)

    # Scarif brushed metallic dish surface (512x512)
    dw, dh = 512, 512
    df1 = tileable_fbm(dh, dw, 4, (12, 12), 20168)
    du = np.linspace(0.0, 1.0, dw, endpoint=False, dtype=np.float32)[None, :]
    dv = np.linspace(0.0, 1.0, dh, endpoint=False, dtype=np.float32)[:, None]
    dseam = (((du * 12.0) % 1.0 < 0.012) | ((dv * 8.0) % 1.0 < 0.012)).astype(np.float32)
    dbase = (0.74 + (df1 - 0.5) * 0.06) * (1.0 - dseam * 0.22)
    dalb = np.stack([dbase * 0.98, dbase * 1.0, dbase * 1.03], axis=-1)
    dnrm = height_to_normal(0.55 + (df1 - 0.5) * 0.10 - dseam * 0.35, strength=3.0)
    drgh = np.clip(0.40 + (df1 - 0.5) * 0.12 + dseam * 0.24, 0.25, 0.72)
    dmet = np.clip(0.46 - dseam * 0.25, 0.15, 0.65)
    dorm = np.stack([np.ones_like(drgh), drgh, dmet], axis=-1)
    imgs["dish_alb"] = save_rgb_image(dalb, os.path.join(TEX_TMP_DIR, "scarif_dish_alb.jpg"), is_data=False, quality=86)
    imgs["dish_nrm"] = save_rgb_image(dnrm, os.path.join(TEX_TMP_DIR, "scarif_dish_nrm.jpg"), is_data=True, quality=90)
    imgs["dish_orm"] = save_rgb_image(dorm, os.path.join(TEX_TMP_DIR, "scarif_dish_orm.jpg"), is_data=True, quality=88)

    # ------------------------------------------------------------------
    # 2. Kamino Tipoca City: Rain-slicked pearl-silver ceramic + fine storm window ribbon
    #    Low roughness ~0.18-0.28, ultra-fine panel seams, subtle rain-runoff streaks!
    # ------------------------------------------------------------------
    k_mac = tileable_fbm(h, w, 4, (8, 8), 20021)
    k_rain = tileable_fbm(h, w, 4, (36, 4), 20022)
    k_fine = tileable_fbm(h, w, 3, (32, 32), 20023)

    # Delicate architectural ceramic panel hairlines (ZERO heavy grid blocks!)
    kfy = (v * 10.0) % 1.0
    kfx = (u * 12.0) % 1.0
    kseam = np.maximum(((kfy < 0.008) | (kfy > 0.992)).astype(np.float32),
                       ((kfx < 0.007) | (kfx > 0.993)).astype(np.float32) * 0.7)
    rain_wet = np.clip((k_rain - 0.46) * 2.1, 0.0, 1.0)

    kbase = 0.80 + (k_mac - 0.5) * 0.045 + (k_fine - 0.5) * 0.018 - rain_wet * 0.04
    kbase = kbase * (1.0 - kseam * 0.16)
    kalb = np.empty((h, w, 3), dtype=np.float32)
    kalb[:, :, 0] = np.clip(kbase * 0.94, 0.50, 0.94)
    kalb[:, :, 1] = np.clip(kbase * 0.975, 0.52, 0.96)
    kalb[:, :, 2] = np.clip(kbase * 1.02, 0.56, 0.99)

    kht = 0.58 + (k_fine - 0.5) * 0.06 - kseam * 0.28
    knrm = height_to_normal(kht, strength=2.6)
    # Glossy wet rain-slicked ceramic roughness (~0.14..0.28)!
    krgh = np.clip(0.24 + (k_mac - 0.5) * 0.08 - rain_wet * 0.11 + kseam * 0.26, 0.11, 0.52)
    kmet = np.clip(0.22 + (k_mac - 0.5) * 0.04 - kseam * 0.12, 0.06, 0.34)
    korm = np.stack([np.ones_like(krgh), krgh, kmet], axis=-1)

    imgs["kam_alb"] = save_rgb_image(kalb, os.path.join(TEX_TMP_DIR, "kamino_pearl_alb.jpg"), is_data=False, quality=86)
    imgs["kam_nrm"] = save_rgb_image(knrm, os.path.join(TEX_TMP_DIR, "kamino_pearl_nrm.jpg"), is_data=True, quality=90)
    imgs["kam_orm"] = save_rgb_image(korm, os.path.join(TEX_TMP_DIR, "kamino_pearl_orm.jpg"), is_data=True, quality=88)

    # Kamino finely subdivided continuous panoramic cyan-ice window ribbon (1024x128)
    kww, kwh = 1024, 128
    kwu = np.linspace(0.0, 1.0, kww, endpoint=False, dtype=np.float32)[None, :]
    kwv = np.linspace(0.0, 1.0, kwh, endpoint=False, dtype=np.float32)[:, None]
    # 96 ultra-slim architectural mullions + horizontal mid-transom hairline
    slot = (kwu * 96.0) % 1.0
    cid = (kwu * 96.0).astype(np.int32)
    mull = ((slot < 0.085) | (slot > 0.915) | (kwv < 0.12) | (kwv > 0.88) | (np.abs(kwv - 0.52) < 0.035)).astype(np.float32)
    rng_kw = np.random.default_rng(20028)
    klit_lut = rng_kw.uniform(0.55, 1.0, size=96).astype(np.float32)
    klit_lut[rng_kw.uniform(0.0, 1.0, size=96) < 0.15] = 0.22
    klit = klit_lut[cid % 96] * (1.0 - mull)
    vgrad = np.clip(1.08 - np.abs(kwv - 0.50) * 0.9, 0.45, 1.05)

    kwalb = np.empty((kwh, kww, 3), dtype=np.float32)
    kwemi = np.empty((kwh, kww, 3), dtype=np.float32)
    kwalb[:, :, 0] = 0.16 * mull + (0.28 + 0.36 * klit) * (1.0 - mull)
    kwalb[:, :, 1] = 0.20 * mull + (0.48 + 0.40 * klit) * (1.0 - mull)
    kwalb[:, :, 2] = 0.26 * mull + (0.62 + 0.36 * klit) * (1.0 - mull)
    kwemi[:, :, 0] = np.clip(klit * vgrad * 0.48, 0.0, 1.0)
    kwemi[:, :, 1] = np.clip(klit * vgrad * 0.86, 0.0, 1.0)
    kwemi[:, :, 2] = np.clip(klit * vgrad * 1.00, 0.0, 1.0)

    imgs["kam_win_alb"] = save_rgb_image(kwalb, os.path.join(TEX_TMP_DIR, "kamino_win_alb.jpg"), is_data=False, quality=88)
    imgs["kam_win_emi"] = save_rgb_image(kwemi, os.path.join(TEX_TMP_DIR, "kamino_win_emi.jpg"), is_data=False, quality=88)

    # ------------------------------------------------------------------
    # 3. Umbara Obsidian Basalt + Delicate Recessed Violet-Blue Mineral Veins
    # ------------------------------------------------------------------
    u_rdg = tileable_ridged(h, w, 5, (8, 8), 20111)
    u_fin = tileable_fbm(h, w, 5, (28, 28), 20112)
    u_crk = tileable_ridged(h, w, 4, (9, 9), 20113)
    ustrata = np.sin((v * 20.0 + u * 2.5 + u_fin * 1.4) * math.tau) * 0.5 + 0.5
    urock = np.clip(u_rdg * 0.52 + ustrata * 0.24 + u_fin * 0.24, 0.0, 1.0)

    # Delicate mineral veins in deep rock fissures (selective, never overwhelming!)
    vein = np.clip((u_crk - 0.82) / 0.15, 0.0, 1.0) ** 2.4 * np.clip((ustrata - 0.25) * 1.5, 0.0, 1.0)
    ualb = np.empty((h, w, 3), dtype=np.float32)
    ualb[:, :, 0] = np.clip(0.068 + urock * 0.085 + vein * 0.30, 0.03, 0.55)
    ualb[:, :, 1] = np.clip(0.075 + urock * 0.095 + vein * 0.26, 0.03, 0.55)
    ualb[:, :, 2] = np.clip(0.118 + urock * 0.145 + vein * 0.65, 0.05, 0.85)

    unrm = height_to_normal(np.clip(urock - vein * 0.25, 0.0, 1.0), strength=5.4)
    urgh = np.clip(0.62 - u_rdg * 0.28 + (u_fin - 0.5) * 0.14 - vein * 0.35, 0.22, 0.80)
    umet = np.clip(0.12 + u_rdg * 0.12, 0.04, 0.28)
    uorm = np.stack([np.ones_like(urgh), urgh, umet], axis=-1)

    uemi = np.empty((h, w, 3), dtype=np.float32)
    uemi[:, :, 0] = np.clip(vein * 0.58, 0.0, 1.0)
    uemi[:, :, 1] = np.clip(vein * 0.38, 0.0, 1.0)
    uemi[:, :, 2] = np.clip(vein * 1.00, 0.0, 1.0)

    imgs["umb_rock_alb"] = save_rgb_image(ualb, os.path.join(TEX_TMP_DIR, "umbara_rock_alb.jpg"), is_data=False, quality=86)
    imgs["umb_rock_nrm"] = save_rgb_image(unrm, os.path.join(TEX_TMP_DIR, "umbara_rock_nrm.jpg"), is_data=True, quality=90)
    imgs["umb_rock_orm"] = save_rgb_image(uorm, os.path.join(TEX_TMP_DIR, "umbara_rock_orm.jpg"), is_data=True, quality=88)
    imgs["umb_rock_emi"] = save_rgb_image(uemi, os.path.join(TEX_TMP_DIR, "umbara_rock_emi.jpg"), is_data=False, quality=86)

    # ------------------------------------------------------------------
    # 4. Umbara Alien Flora Chitin-Bark & Bioluminescent Veined Tissue (512x512)
    # ------------------------------------------------------------------
    fw, fh = 512, 512
    fu = np.linspace(0.0, 1.0, fw, endpoint=False, dtype=np.float32)[None, :]
    fv = np.linspace(0.0, 1.0, fh, endpoint=False, dtype=np.float32)[:, None]
    fn1 = tileable_fbm(fh, fw, 4, (12, 6), 20121)
    # Longitudinal organic chitin ribs along stalks/fronds
    ribs = np.sin((fu * 14.0 + fn1 * 1.2) * math.tau) * 0.5 + 0.5
    falb = np.empty((fh, fw, 3), dtype=np.float32)
    falb[:, :, 0] = 0.075 + ribs * 0.055 + fn1 * 0.03
    falb[:, :, 1] = 0.058 + ribs * 0.042 + fn1 * 0.025
    falb[:, :, 2] = 0.125 + ribs * 0.095 + fn1 * 0.045
    fnrm = height_to_normal(ribs * 0.65 + fn1 * 0.35, strength=4.2)
    frgh = np.clip(0.32 + (1.0 - ribs) * 0.22, 0.20, 0.62)
    fmet = np.full_like(frgh, 0.14)
    form = np.stack([np.ones_like(frgh), frgh, fmet], axis=-1)

    imgs["flora_bark_alb"] = save_rgb_image(falb, os.path.join(TEX_TMP_DIR, "umbara_bark_alb.jpg"), is_data=False, quality=86)
    imgs["flora_bark_nrm"] = save_rgb_image(fnrm, os.path.join(TEX_TMP_DIR, "umbara_bark_nrm.jpg"), is_data=True, quality=90)
    imgs["flora_bark_orm"] = save_rgb_image(form, os.path.join(TEX_TMP_DIR, "umbara_bark_orm.jpg"), is_data=True, quality=88)

    # Bioluminescent magenta-violet veined organic petal/pod texture (512x512)
    # V=0 base (dark indigo-violet) -> V=1 tip (radiant neon magenta-pink!)
    v_tip = 1.0 - fv
    bvein = np.clip((np.sin((fu * 16.0 + fn1 * 1.1) * math.tau) * 0.5 + 0.5) ** 1.6, 0.0, 1.0)
    glow_m = np.clip(0.28 + v_tip * 0.78 + bvein * 0.28, 0.0, 1.0)
    malb = np.empty((fh, fw, 3), dtype=np.float32)
    malb[:, :, 0] = np.clip(0.18 + glow_m * 0.80, 0.0, 1.0)
    malb[:, :, 1] = np.clip(0.04 + glow_m * 0.14 + (v_tip ** 2) * 0.24, 0.0, 1.0)
    malb[:, :, 2] = np.clip(0.24 + glow_m * 0.68, 0.0, 1.0)
    memi = np.empty((fh, fw, 3), dtype=np.float32)
    memi[:, :, 0] = np.clip((v_tip * 0.82 + bvein * 0.34) * 1.00, 0.0, 1.0)
    memi[:, :, 1] = np.clip((v_tip * 0.12 + (v_tip ** 2.4) * 0.22 + bvein * 0.06), 0.0, 1.0)
    memi[:, :, 2] = np.clip((v_tip * 0.64 + bvein * 0.42) * 0.92, 0.0, 1.0)

    imgs["flora_mag_alb"] = save_rgb_image(malb, os.path.join(TEX_TMP_DIR, "umbara_mag_alb.jpg"), is_data=False, quality=86)
    imgs["flora_mag_emi"] = save_rgb_image(memi, os.path.join(TEX_TMP_DIR, "umbara_mag_emi.jpg"), is_data=False, quality=86)

    # ------------------------------------------------------------------
    # 5. Umbara Airbase: Sleek Dark Midnight-Steel Organic Alloy Armor
    # ------------------------------------------------------------------
    a_mac = tileable_fbm(h, w, 4, (8, 8), 20131)
    a_mic = tileable_fbm(h, w, 4, (32, 32), 20132)
    afy = (v * 10.0) % 1.0
    afx = ((u * 8.0) + ((v * 10.0).astype(np.int32) % 2) * 0.5) % 1.0
    aseam = np.maximum(((afy < 0.012) | (afy > 0.988)).astype(np.float32),
                       ((afx < 0.010) | (afx > 0.990)).astype(np.float32))
    aedge = (((afy >= 0.012) & (afy < 0.025)) | ((afx >= 0.010) & (afx < 0.022))).astype(np.float32) * (1.0 - aseam)
    abase = (0.145 + (a_mac - 0.5) * 0.045 + (a_mic - 0.5) * 0.020) * (1.0 - aseam * 0.55) + aedge * 0.045
    aalb = np.empty((h, w, 3), dtype=np.float32)
    aalb[:, :, 0] = np.clip(abase * 0.80, 0.04, 0.36)
    aalb[:, :, 1] = np.clip(abase * 0.94, 0.05, 0.42)
    aalb[:, :, 2] = np.clip(abase * 1.24, 0.07, 0.54)

    anrm = height_to_normal(0.56 + (a_mic - 0.5) * 0.08 - aseam * 0.40 + aedge * 0.06, strength=3.8)
    argh = np.clip(0.30 + (a_mac - 0.5) * 0.14 + aseam * 0.28 - aedge * 0.08, 0.18, 0.72)
    amet = np.clip(0.80 - aseam * 0.34 + aedge * 0.10, 0.30, 0.94)
    aorm = np.stack([np.ones_like(argh), argh, amet], axis=-1)

    imgs["air_alb"] = save_rgb_image(aalb, os.path.join(TEX_TMP_DIR, "umbara_alloy_alb.jpg"), is_data=False, quality=86)
    imgs["air_nrm"] = save_rgb_image(anrm, os.path.join(TEX_TMP_DIR, "umbara_alloy_nrm.jpg"), is_data=True, quality=90)
    imgs["air_orm"] = save_rgb_image(aorm, os.path.join(TEX_TMP_DIR, "umbara_alloy_orm.jpg"), is_data=True, quality=88)

    return imgs


# ---------------------------------------------------------------------------
# Clean BMesh Geometry Primitives with Proper Continuous UVs
# ---------------------------------------------------------------------------

def assign_box_uvs(faces, uv_layer, uv_scale=0.05):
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
        is_flat_horiz = (dz_seg < 0.04 * max(dr_seg, 0.001))
        seg_smooth = smooth and not is_flat_horiz
        for si in range(segs):
            sn = (si + 1) % segs
            try:
                f = bm.faces.new((rings[ri][si], rings[ri][sn], rings[ri + 1][sn], rings[ri + 1][si]))
                f.material_index = mat_idx
                f.smooth = seg_smooth
                if uv_layer is not None:
                    if is_flat_horiz:
                        for lp in f.loops:
                            lp[uv_layer].uv = ((lp.vert.co.x - ox) * 0.04, (lp.vert.co.y - oy) * 0.04)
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
                f.material_index = mat_idx; f.smooth = False
                if uv_layer is not None:
                    for lp in f.loops:
                        lp[uv_layer].uv = ((lp.vert.co.x - ox) * 0.04, (lp.vert.co.y - oy) * 0.04)
            except ValueError:
                pass
    if cap_top and n_r > 0:
        vc = bm.verts.new((ox, oy, oz + profile_rz[-1][1]))
        for si in range(segs):
            sn = (si + 1) % segs
            try:
                f = bm.faces.new((rings[-1][si], rings[-1][sn], vc))
                f.material_index = mat_idx; f.smooth = False
                if uv_layer is not None:
                    for lp in f.loops:
                        lp[uv_layer].uv = ((lp.vert.co.x - ox) * 0.04, (lp.vert.co.y - oy) * 0.04)
            except ValueError:
                pass


def add_bevel_box(bm, center, size, rot_x=0.0, rot_y=0.0, rot_z=0.0,
                  mat_idx=0, uv_layer=None, uv_scale=0.045, bevel=0.0):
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


def add_beam_between(bm, p0, p1, w0, h0, w1=None, h1=None, mat_idx=0, uv_layer=None, uv_scale=0.06):
    if w1 is None:
        w1 = w0
    if h1 is None:
        h1 = h0
    v0 = Vector(p0)
    v1 = Vector(p1)
    diff = v1 - v0
    length = diff.length
    if length < 0.005:
        return
    d = diff / length
    up_ref = Vector((0.0, 0.0, 1.0)) if abs(d.z) < 0.92 else Vector((0.0, 1.0, 0.0))
    side = d.cross(up_ref).normalized()
    up = d.cross(side).normalized()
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
            f.material_index = mat_idx; f.smooth = False
            new_f.append(f)
        except ValueError:
            pass
    for cap in (tuple(reversed(r0)), tuple(r1)):
        try:
            f = bm.faces.new(cap)
            f.material_index = mat_idx; f.smooth = False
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
    if length < 0.005:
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
    v_len = max(0.5, length * 0.06)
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


def add_tube_along_path(bm, pts, radii, segs=14, mat_idx=0, uv_layer=None,
                        flute_amp=0.0, flute_freq=6, twist_total=0.0,
                        cap_start=False, cap_end=False, smooth=True, u_tile=2.0, v_tile=1.0):
    n = len(pts)
    if n < 2:
        return []
    rings = []
    # Parallel-transport Frenet frames along curve so curved tendrils never pinch or flip!
    prev_n = None
    prev_t = None
    for i in range(n):
        p = Vector(pts[i])
        if i == 0:
            tang = (Vector(pts[1]) - p).normalized()
        elif i == n - 1:
            tang = (p - Vector(pts[n - 2])).normalized()
        else:
            tang = (Vector(pts[i + 1]) - Vector(pts[i - 1])).normalized()
        if prev_n is None:
            ref = Vector((0.0, 0.0, 1.0)) if abs(tang.z) < 0.90 else Vector((1.0, 0.0, 0.0))
            nrm = tang.cross(ref).normalized()
        else:
            rot_q = prev_t.rotation_difference(tang)
            nrm = (rot_q @ prev_n).normalized()
        binrm = tang.cross(nrm).normalized()
        prev_t = tang
        prev_n = nrm

        t_param = i / float(max(1, n - 1))
        twist = t_param * twist_total
        r_base = max(0.002, radii[i])
        ring = []
        for si in range(segs):
            a = (si / float(segs)) * math.tau + twist
            fl = 1.0 + flute_amp * math.cos(a * flute_freq)
            rad = nrm * math.cos(a) + binrm * math.sin(a)
            ring.append(bm.verts.new(p + rad * (r_base * fl)))
        rings.append(ring)

    for i in range(n - 1):
        v0 = (i / float(n - 1)) * v_tile
        v1 = ((i + 1) / float(n - 1)) * v_tile
        for si in range(segs):
            sn = (si + 1) % segs
            try:
                f = bm.faces.new((rings[i][si], rings[i][sn], rings[i + 1][sn], rings[i + 1][si]))
                f.material_index = mat_idx
                f.smooth = smooth
                if uv_layer is not None:
                    u0 = (si / float(segs)) * u_tile
                    u1 = ((si + 1) / float(segs)) * u_tile
                    for lp, uv_c in zip(f.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                        lp[uv_layer].uv = uv_c
            except ValueError:
                pass

    if cap_start:
        vc = bm.verts.new(Vector(pts[0]))
        for si in range(segs):
            sn = (si + 1) % segs
            try:
                f = bm.faces.new((rings[0][sn], rings[0][si], vc))
                f.material_index = mat_idx; f.smooth = smooth
            except ValueError:
                pass
    if cap_end:
        vc = bm.verts.new(Vector(pts[-1]))
        for si in range(segs):
            sn = (si + 1) % segs
            try:
                f = bm.faces.new((rings[-1][si], rings[-1][sn], vc))
                f.material_index = mat_idx; f.smooth = smooth
            except ValueError:
                pass
    return rings


def eval_cubic_bezier(p0, p1, p2, p3, t):
    u = 1.0 - t
    return (p0 * (u ** 3) + p1 * (3.0 * u * u * t) + p2 * (3.0 * u * t * t) + p3 * (t ** 3))


# ---------------------------------------------------------------------------
# Asset 2A: Rogue One Scarif Imperial Data Vault Citadel Tower
# ---------------------------------------------------------------------------

def build_scarif_citadel(imgs):
    m_conc = make_orm_mat("ScarifBrutalistConcrete", (1.0, 1.0, 1.0), 0.16, 0.62,
                          imgs["scarif_alb"], imgs["scarif_orm"], imgs["scarif_nrm"], nrm_str=0.85)
    m_dark = make_orm_mat("ScarifDarkDurasteel", (0.24, 0.26, 0.29), 0.72, 0.44,
                          None, imgs["scarif_orm"], imgs["scarif_nrm"], nrm_str=0.75)
    m_dish = make_orm_mat("ScarifDishAlloy", (1.0, 1.0, 1.0), 0.46, 0.40,
                          imgs["dish_alb"], imgs["dish_orm"], imgs["dish_nrm"], nrm_str=0.90)
    m_amber = make_orm_mat("ScarifCommandAmber", (1.0, 0.76, 0.34), 0.10, 0.20,
                           None, None, None, None, (1.0, 0.68, 0.24), emi_str=3.8)
    m_cyan = make_orm_mat("ScarifDataBeaconCyan", (0.28, 0.92, 1.0), 0.10, 0.16,
                          None, None, None, None, (0.22, 0.90, 1.0), emi_str=5.6)
    mats = [m_conc, m_dark, m_dish, m_amber, m_cyan]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    oct_rot = math.pi / 8.0

    # 1. Wide Stepped Octagonal Fortified Bunker Complex grounded cleanly at Z=0.0m..20.0m
    bunker_prof = [
        (24.5, 0.0),
        (22.2, 6.2),
        (20.6, 6.8),
        (19.6, 12.2),
        (16.8, 12.8),
        (14.6, 16.5),
        (11.8, 19.6),
    ]
    add_lathe(bm, bunker_prof, 8, rot_z=oct_rot, mat_idx=0, uv_layer=uv, u_tile=6.0, v_tile=2.2,
              cap_bot=True, cap_top=True, smooth=False)
    # Dark armored sea-wall trim bands at base & tier transitions
    add_lathe(bm, [(24.65, 0.0), (24.0, 1.8)], 8, rot_z=oct_rot, mat_idx=1, uv_layer=uv, smooth=False)
    add_lathe(bm, [(20.9, 6.1), (20.9, 7.1)], 8, rot_z=oct_rot, mat_idx=1, uv_layer=uv, smooth=False)
    add_lathe(bm, [(17.1, 12.1), (17.1, 13.0)], 8, rot_z=oct_rot, mat_idx=1, uv_layer=uv, smooth=False)

    # 8 Heavy Battered Corner Sea-Wall Buttresses grounded cleanly at Z=0
    for i in range(8):
        a = i * (math.tau / 8.0) + oct_rot
        ca, sa = math.cos(a), math.sin(a)
        add_bevel_box(bm, (ca * 21.8, sa * 21.8, 4.8), (6.5, 2.8, 9.6),
                      rot_z=a, rot_y=0.22, mat_idx=0, uv_layer=uv, bevel=0.18)

    # 4 Cardinal Recessed Bunker Blast Portals + 4 Diagonal Cantilevered Hexagonal Landing Pad Spurs!
    for i in range(4):
        a = i * (math.pi * 0.5)
        ca, sa = math.cos(a), math.sin(a)
        # Armored portal bunker hood protruding slightly from lower seawall
        add_bevel_box(bm, (ca * 21.8, sa * 21.8, 3.4), (5.5, 9.6, 6.8), rot_z=a, mat_idx=0, uv_layer=uv, bevel=0.20)
        # Recessed dark armored blast gate
        add_bevel_box(bm, (ca * 24.4, sa * 24.4, 2.8), (0.8, 6.2, 4.6), rot_z=a, mat_idx=1, uv_layer=uv)
        # Subtle warm amber portal lintel light strip
        add_bevel_box(bm, (ca * 24.6, sa * 24.6, 5.4), (0.6, 5.8, 0.45), rot_z=a, mat_idx=3, uv_layer=uv)

        # Diagonal Cantilevered Hexagonal Landing Pad Spurs (45, 135, 225, 315 deg)
        da = a + math.pi * 0.25
        dca, dsa = math.cos(da), math.sin(da)
        pad_x, pad_y, pad_z = dca * 25.5, dsa * 25.5, 8.6
        # Connecting causeway bridge
        add_bevel_box(bm, (dca * 18.8, dsa * 18.8, pad_z - 0.6), (11.0, 5.2, 1.8), rot_z=da, mat_idx=0, uv_layer=uv, bevel=0.12)
        # Hexagonal landing pad deck (6-sided chamfered Imperial pad)
        add_lathe(bm, [(3.6, -2.4), (6.2, -0.7), (6.6, 0.0), (6.6, 0.75), (6.0, 0.95), (2.2, 0.95)],
                  6, offset=(pad_x, pad_y, pad_z), rot_z=da, mat_idx=0, uv_layer=uv, cap_top=True, cap_bot=True, smooth=False)
        add_lathe(bm, [(5.0, 1.02), (5.35, 1.02)], 6, offset=(pad_x, pad_y, pad_z), rot_z=da, mat_idx=1, uv_layer=uv, smooth=False)
        # Tiny amber corner beacons on landing pad
        for bi in range(6):
            ba = da + bi * (math.tau / 6.0)
            add_bevel_box(bm, (pad_x + math.cos(ba) * 6.05, pad_y + math.sin(ba) * 6.05, pad_z + 1.15),
                          (0.45, 0.45, 0.30), rot_z=ba, mat_idx=3, uv_layer=uv)
        # Twin heavy angled support pylons grounded cleanly at Z=0.0m!
        perp = Vector((-dsa, dca, 0.0))
        for sgn in (-1.0, 1.0):
            p_f = Vector((dca * 22.8, dsa * 22.8, 0.0)) + perp * (sgn * 3.0)
            p_t = Vector((pad_x, pad_y, pad_z - 0.8)) + perp * (sgn * 2.6)
            add_beam_between(bm, p_f, p_t, 1.6, 1.8, 1.2, 1.4, mat_idx=1, uv_layer=uv)

    # 8 Perimeter Turbolaser Turret Pedestals on the Tier-2 Bunker Deck (Z=12.6m)
    for i in range(8):
        a = i * (math.tau / 8.0) + math.pi / 16.0
        tx, ty = math.cos(a) * 16.8, math.sin(a) * 16.8
        add_lathe(bm, [(1.65, 12.2), (1.35, 14.2)], 8, offset=(tx, ty, 0.0), mat_idx=1, uv_layer=uv, cap_top=True, smooth=False)
        add_bevel_box(bm, (tx, ty, 14.8), (1.8, 1.5, 1.1), rot_z=a, mat_idx=0, uv_layer=uv, bevel=0.08)
        for sgn in (-0.35, 0.35):
            perp = Vector((-math.sin(a), math.cos(a), 0.0)) * sgn
            p0 = Vector((tx, ty, 14.9)) + perp + Vector((math.cos(a) * 0.7, math.sin(a) * 0.7, 0.0))
            p1 = p0 + Vector((math.cos(a) * 2.6, math.sin(a) * 2.6, 0.55))
            add_cyl_between(bm, p0, p1, 0.16, 0.11, segs=8, mat_idx=1, uv_layer=uv, cap=True)

    # 2. Iconic Razor-Sharp Tapered 4-Sided Chamfered Monolith Shaft (Z=18.0m..83.0m)
    #    ZERO goofy mid-tower triangular wing fins! Pure brutalist Rogue One obelisk!
    def build_chamfered_ring(z_val, half_w, chamfer_ratio=0.22):
        c = half_w * (1.0 - chamfer_ratio)
        pts_2d = [
            (half_w, -c), (half_w, c),
            (c, half_w), (-c, half_w),
            (-half_w, c), (-half_w, -c),
            (-c, -half_w), (c, -half_w),
        ]
        return [bm.verts.new((px, py, z_val)) for px, py in pts_2d]

    shaft_levels = [
        (18.0, 9.2),
        (28.0, 8.3),
        (38.0, 7.5),
        (48.0, 6.75),
        (58.0, 6.05),
        (65.0, 5.55),
        (71.5, 5.15),
        (83.0, 4.55),
    ]
    shaft_rings = [build_chamfered_ring(zl, hw, 0.24) for zl, hw in shaft_levels]
    for ri in range(len(shaft_rings) - 1):
        v0 = (shaft_levels[ri][0] - 18.0) * 0.045
        v1 = (shaft_levels[ri + 1][0] - 18.0) * 0.045
        for si in range(8):
            sn = (si + 1) % 8
            f = bm.faces.new((shaft_rings[ri][si], shaft_rings[ri][sn], shaft_rings[ri + 1][sn], shaft_rings[ri + 1][si]))
            f.material_index = 0
            f.smooth = False
            u0 = si * 0.5
            u1 = (si + 1) * 0.5
            for lp, uv_c in zip(f.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                lp[uv].uv = uv_c
    # Cap monolith top cleanly
    f_top = bm.faces.new(tuple(shaft_rings[-1]))
    f_top.material_index = 1; f_top.smooth = False
    assign_box_uvs([f_top], uv, uv_scale=0.05)

    # Deeply Grooved Crisp Vertical Concrete/Durasteel Architectural Ribs along all 4 broad monolith faces!
    # Built as tapered vertical structural pilasters hugging the exact shaft slope cleanly from Z=18..82m!
    z_bot_s, hw_bot_s = 18.0, 9.2
    z_top_s, hw_top_s = 82.0, 4.60
    for face_i in range(4):
        a = face_i * (math.pi * 0.5)
        fn = Vector((math.cos(a), math.sin(a), 0.0))
        ft = Vector((-math.sin(a), math.cos(a), 0.0))
        # 5 prominent vertical brutalist ribs separated by deep recessed vertical shadow flutes
        for rib_k in (-2, -1, 0, 1, 2):
            frac = rib_k * 0.29
            p_b = fn * (hw_bot_s + 0.42) + ft * (frac * hw_bot_s * 0.72) + Vector((0.0, 0.0, z_bot_s))
            p_t = fn * (hw_top_s + 0.34) + ft * (frac * hw_top_s * 0.72) + Vector((0.0, 0.0, z_top_s))
            w_b = 1.15 if rib_k == 0 else 0.85
            w_t = 0.68 if rib_k == 0 else 0.52
            add_beam_between(bm, p_b, p_t, w_b, 0.95, w_t, 0.72, mat_idx=0, uv_layer=uv, uv_scale=0.045)
        # Sleek vertical recessed dark durasteel central data-conduit seam groove on each broad face
        p_cb = fn * (hw_bot_s + 0.06) + Vector((0.0, 0.0, z_bot_s + 2.0))
        p_ct = fn * (hw_top_s + 0.06) + Vector((0.0, 0.0, z_top_s - 1.0))
        add_beam_between(bm, p_cb, p_ct, 2.2, 0.25, 1.25, 0.20, mat_idx=1, uv_layer=uv)

    # Flush tapered corner spine armor ribs hugging the 4 chamfered diagonals smoothly
    for ci in range(4):
        ca_ang = ci * (math.pi * 0.5) + math.pi * 0.25
        cn = Vector((math.cos(ca_ang), math.sin(ca_ang), 0.0))
        p_b = cn * (hw_bot_s * 1.24) + Vector((0.0, 0.0, 16.5))
        p_t = cn * (hw_top_s * 1.24) + Vector((0.0, 0.0, 82.0))
        add_beam_between(bm, p_b, p_t, 2.4, 1.2, 1.25, 0.75, mat_idx=1, uv_layer=uv, uv_scale=0.045)

    # Subtle recessed armored horizontal structural seam bands along shaft (crisp & sleek, not bulky!)
    for sz in (27.5, 37.5, 47.5, 57.5, 76.5):
        t_s = (sz - z_bot_s) / (z_top_s - z_bot_s)
        hw_here = hw_bot_s + (hw_top_s - hw_bot_s) * t_s
        r_lo = build_chamfered_ring(sz - 0.55, hw_here + 0.55, 0.24)
        r_hi = build_chamfered_ring(sz + 0.55, hw_here + 0.48, 0.24)
        for si in range(8):
            sn = (si + 1) % 8
            f = bm.faces.new((r_lo[si], r_lo[sn], r_hi[sn], r_hi[si]))
            f.material_index = 1; f.smooth = False
            assign_box_uvs([f], uv, uv_scale=0.05)

    # 3. Subtle Cantilevered Upper-Mid Command Observation Deck Collar (Z=65.0..71.5m)
    obs_levels = [
        (64.8, 5.65, 0),
        (66.4, 7.65, 0),
        (67.2, 7.70, 1),
        (67.3, 7.15, 1),  # Recessed panoramic window bay floor
        (69.1, 7.15, 1),  # Window bay top
        (69.2, 7.90, 0),  # Overhanging sharp brutalist brow
        (70.6, 7.65, 0),
        (72.0, 5.20, 0),
    ]
    obs_rings = [build_chamfered_ring(zl, hw, 0.24) for zl, hw, _ in obs_levels]
    for ri in range(len(obs_rings) - 1):
        mi = obs_levels[ri][2]
        for si in range(8):
            sn = (si + 1) % 8
            f = bm.faces.new((obs_rings[ri][si], obs_rings[ri][sn], obs_rings[ri + 1][sn], obs_rings[ri + 1][si]))
            f.material_index = mi; f.smooth = False
            assign_box_uvs([f], uv, uv_scale=0.05)
    # Fine vertical mullions + sparse tiny warm amber interior command lights inside the observation slit
    for fi in range(4):
        a = fi * (math.pi * 0.5)
        fn = Vector((math.cos(a), math.sin(a), 0.0))
        ft = Vector((-math.sin(a), math.cos(a), 0.0))
        for mk in range(-4, 5):
            mp = fn * 7.30 + ft * (mk * 1.12) + Vector((0.0, 0.0, 68.2))
            add_bevel_box(bm, mp, (0.35, 0.22, 1.95), rot_z=a, mat_idx=1, uv_layer=uv)
            if mk in (-3, -1, 1, 2):
                lp = fn * 7.20 + ft * (mk * 1.12 + 0.56) + Vector((0.0, 0.0, 68.15))
                add_bevel_box(bm, lp, (0.14, 0.72, 0.42), rot_z=a, mat_idx=3, uv_layer=uv)

    # 4. Summit Mechanical Circular Hub/Collar Drum + Exposed Cantilevered Manual-Control Gantry Catwalk
    hub_prof = [
        (4.6, 82.2),
        (6.4, 83.4),
        (6.8, 85.2),
        (6.2, 86.0),
        (6.2, 88.2),
        (5.4, 89.4),
        (4.2, 89.8),
    ]
    add_lathe(bm, hub_prof, 36, mat_idx=1, uv_layer=uv, u_tile=6.0, v_tile=1.4, cap_top=True, smooth=True)
    # Concrete armored turntable outer sleeve rings + 12 radial hydraulic bracing ribs
    add_lathe(bm, [(6.85, 83.6), (6.95, 85.0)], 36, mat_idx=0, uv_layer=uv, smooth=True)
    for i in range(12):
        a = i * (math.tau / 12.0)
        ca, sa = math.cos(a), math.sin(a)
        add_beam_between(bm, (ca * 4.5, sa * 4.5, 79.5), (ca * 6.7, sa * 6.7, 84.5), 0.55, 0.65, mat_idx=1, uv_layer=uv)

    # Exposed Cantilevered Manual-Control Gantry Catwalk jutting +Y from Z=85.2m (Rogue One alignment catwalk!)
    g_len = 13.5
    add_bevel_box(bm, (0.0, 6.2 + g_len * 0.5, 85.2), (2.4, g_len, 0.55), mat_idx=1, uv_layer=uv, bevel=0.05)
    # Open diagonal under-truss supporting the cantilevered catwalk
    for sgn in (-1.0, 1.0):
        add_beam_between(bm, (sgn * 1.1, 5.2, 79.8), (sgn * 1.0, 6.2 + g_len * 0.78, 84.9), 0.35, 0.35, mat_idx=1, uv_layer=uv)
        # Thin side safety handrails & stanchions
        add_beam_between(bm, (sgn * 1.15, 6.2, 86.35), (sgn * 1.15, 6.2 + g_len, 86.35), 0.12, 0.12, mat_idx=1, uv_layer=uv)
        for st_i in range(6):
            sy = 6.8 + st_i * (g_len - 1.2) / 5.0
            add_beam_between(bm, (sgn * 1.15, sy, 85.45), (sgn * 1.15, sy, 86.40), 0.10, 0.10, mat_idx=1, uv_layer=uv)
    # Alignment control console at the tip of the catwalk with glowing cyan indicator
    add_bevel_box(bm, (0.0, 6.2 + g_len - 0.8, 86.2), (1.3, 1.1, 1.4), mat_idx=1, uv_layer=uv, bevel=0.06)
    add_bevel_box(bm, (0.0, 6.2 + g_len - 0.8, 87.05), (0.65, 0.45, 0.35), mat_idx=4, uv_layer=uv)

    # 5. HUGE Iconic Angled Concave Parabolic Communications Dish (36+ seg curved dish bowl, R=13.5m!)
    dish_center = Vector((0.8, 0.0, 95.8))
    dish_tilt = math.radians(36.0)  # Aimed dynamically up into Scarif orbit toward the Shield Gate!
    dish_yaw = math.radians(-22.0)
    dish_rot = Matrix.Rotation(dish_yaw, 4, "Z") @ Matrix.Rotation(dish_tilt, 4, "Y")
    dish_xf = Matrix.Translation(dish_center) @ dish_rot

    dish_r = 13.5
    dish_depth = 3.8
    d_segs = 40
    d_rings = 10
    # Build solid double-sided curved paraboloid shell (front concave dish + rear armored shell + chamfered rim!)
    front_rings = []
    back_rings = []
    for ri in range(d_rings + 1):
        t = ri / float(d_rings)
        rr = max(0.35, t * dish_r)
        zf = (t * t) * dish_depth
        # Thicker near central structural hub, tapering smoothly toward rim
        thick = 1.45 * (1.0 - t * 0.58)
        zb = zf - thick
        fr, br = [], []
        for si in range(d_segs):
            a = (si / float(d_segs)) * math.tau
            ca, sa = math.cos(a), math.sin(a)
            fr.append(bm.verts.new(dish_xf @ Vector((ca * rr, sa * rr, zf))))
            br.append(bm.verts.new(dish_xf @ Vector((ca * rr, sa * rr, zb))))
        front_rings.append(fr)
        back_rings.append(br)

    for ri in range(d_rings):
        v0 = ri / float(d_rings) * 2.0
        v1 = (ri + 1) / float(d_rings) * 2.0
        for si in range(d_segs):
            sn = (si + 1) % d_segs
            u0 = si / float(d_segs) * 4.0
            u1 = (si + 1) / float(d_segs) * 4.0
            # Concave inner face (material 2: metallic dish alloy)
            ff = bm.faces.new((front_rings[ri][si], front_rings[ri][sn], front_rings[ri + 1][sn], front_rings[ri + 1][si]))
            ff.material_index = 2; ff.smooth = True
            for lp, uv_c in zip(ff.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                lp[uv].uv = uv_c
            # Rear armored shell (material 1: dark durasteel)
            fb = bm.faces.new((back_rings[ri][sn], back_rings[ri][si], back_rings[ri + 1][si], back_rings[ri + 1][sn]))
            fb.material_index = 1; fb.smooth = True
            for lp, uv_c in zip(fb.loops, [(u1, v0), (u0, v0), (u0, v1), (u1, v1)]):
                lp[uv].uv = uv_c
    # Thickened outer dish rim flange
    for si in range(d_segs):
        sn = (si + 1) % d_segs
        frim = bm.faces.new((front_rings[-1][si], front_rings[-1][sn], back_rings[-1][sn], back_rings[-1][si]))
        frim.material_index = 0; frim.smooth = True
        assign_box_uvs([frim], uv, uv_scale=0.06)

    # 12 Radial Rear Structural Truss Ribs + Rear Counterweight Hub + Twin Hydraulic Elevation Pistons!
    rear_hub_c = dish_xf @ Vector((0.0, 0.0, -3.2))
    rear_hub_f = dish_xf @ Vector((0.0, 0.0, -0.5))
    add_cyl_between(bm, rear_hub_c, rear_hub_f, 3.8, 4.4, segs=24, mat_idx=1, uv_layer=uv, cap=True)
    for i in range(12):
        a = i * (math.tau / 12.0)
        ca, sa = math.cos(a), math.sin(a)
        p_in = dish_xf @ Vector((ca * 3.2, sa * 3.2, -2.5))
        p_mid = dish_xf @ Vector((ca * (dish_r * 0.60), sa * (dish_r * 0.60), (0.36 * dish_depth) - 1.1))
        p_out = dish_xf @ Vector((ca * (dish_r * 0.96), sa * (dish_r * 0.96), dish_depth - 0.65))
        add_beam_between(bm, p_in, p_mid, 0.72, 1.35, 0.55, 1.05, mat_idx=1, uv_layer=uv)
        add_beam_between(bm, p_mid, p_out, 0.55, 0.95, 0.42, 0.55, mat_idx=1, uv_layer=uv)
    # Heavy central elevation gimbal yoke + twin hydraulic pistons anchoring dish to hub drum!
    add_cyl_between(bm, Vector((0.0, 0.0, 88.5)), rear_hub_c, 2.2, 2.4, segs=18, mat_idx=1, uv_layer=uv, cap=True)
    for sgn in (-1.0, 1.0):
        p_base = Vector((math.cos(dish_yaw + sgn * 1.1) * 5.0, math.sin(dish_yaw + sgn * 1.1) * 5.0, 88.6))
        p_dish = dish_xf @ Vector((-4.5, sgn * 4.5, -0.8))
        add_cyl_between(bm, p_base, p_dish, 0.65, 0.52, segs=12, mat_idx=1, uv_layer=uv, cap=True)

    # Central Data-Transmission Focal Feed Horn Tripod + Narrow Glowing Cyan Data Beacon!
    focus_pt = dish_xf @ Vector((0.0, 0.0, 9.6))
    emitter_tip = dish_xf @ Vector((0.0, 0.0, 12.2))
    # Central focal emitter housing & transmitter needle
    add_cyl_between(bm, dish_xf @ Vector((0.0, 0.0, 0.0)), dish_xf @ Vector((0.0, 0.0, 2.4)),
                    2.1, 1.3, segs=20, mat_idx=1, uv_layer=uv, cap=True)
    add_cyl_between(bm, dish_xf @ Vector((0.0, 0.0, 7.6)), focus_pt, 1.35, 0.78, segs=18, mat_idx=1, uv_layer=uv, cap=True)
    add_cyl_between(bm, focus_pt, emitter_tip, 0.48, 0.16, segs=14, mat_idx=0, uv_layer=uv, cap=True)
    # Narrow glowing cyan data-transmission beacon ring & focal core!
    add_cyl_between(bm, dish_xf @ Vector((0.0, 0.0, 7.2)), dish_xf @ Vector((0.0, 0.0, 7.8)),
                    1.05, 1.05, segs=18, mat_idx=4, uv_layer=uv, cap=True)
    add_cyl_between(bm, emitter_tip, dish_xf @ Vector((0.0, 0.0, 13.4)), 0.22, 0.10, segs=12, mat_idx=4, uv_layer=uv, cap=True)
    # 3 Slender tapered focal tripod legs from outer dish rim cleanly meeting the focal housing
    for ti in range(3):
        ta = ti * (math.tau / 3.0) + 0.3
        p_rim = dish_xf @ Vector((math.cos(ta) * (dish_r * 0.88), math.sin(ta) * (dish_r * 0.88), dish_depth * 0.77))
        p_foc = dish_xf @ Vector((math.cos(ta) * 0.85, math.sin(ta) * 0.85, 8.6))
        add_beam_between(bm, p_rim, p_foc, 0.45, 0.55, 0.28, 0.32, mat_idx=1, uv_layer=uv)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("ScarifCitadelMesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("ScarifCitadel", mesh)
    for m in mats:
        obj.data.materials.append(m)
    bpy.context.collection.objects.link(obj)
    return obj


# ---------------------------------------------------------------------------
# Asset 2B: Episode II Kamino Tipoca City Multi-Pod Cloning Complex
# ---------------------------------------------------------------------------

def build_tipoca_city(imgs):
    m_pearl = make_orm_mat("TipocaPearlCeramic", (1.0, 1.0, 1.0), 0.22, 0.22,
                           imgs["kam_alb"], imgs["kam_orm"], imgs["kam_nrm"], nrm_str=0.65)
    m_steel = make_orm_mat("TipocaStormSteel", (0.32, 0.39, 0.46), 0.62, 0.28,
                           None, imgs["kam_orm"], imgs["kam_nrm"], nrm_str=0.70)
    m_deck = make_orm_mat("TipocaWetDeck", (0.46, 0.54, 0.62), 0.42, 0.24,
                          imgs["kam_alb"], imgs["kam_orm"], imgs["kam_nrm"], nrm_str=0.60)
    m_win = make_orm_mat("TipocaWindowRibbon", (1.0, 1.0, 1.0), 0.14, 0.12,
                         imgs["kam_win_alb"], None, None, imgs["kam_win_emi"], None, emi_str=3.4)
    m_cyan = make_orm_mat("TipocaCyanBeacon", (0.42, 0.92, 1.0), 0.08, 0.15,
                          None, None, None, None, (0.38, 0.90, 1.0), emi_str=4.8)
    mats = [m_pearl, m_steel, m_deck, m_win, m_cyan]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    def add_smooth_dome(cx, cy, cz, r_base, h_dome, segs=48, rings=16, mat_idx=0, u_tile=4.0, v_tile=1.5):
        # Proper continuous polar/meridian UVs on every loop corner (FIXES old checker bug!)
        sub = []
        for ri in range(rings + 1):
            el = (ri / float(rings)) * (math.pi * 0.5)
            # Graceful sleek Kaminoan oblate dome curve
            r = max(0.06, math.cos(el) * r_base)
            z = cz + math.sin(el) * h_dome
            ring = []
            for si in range(segs):
                a = (si / float(segs)) * math.tau
                ring.append(bm.verts.new((cx + math.cos(a) * r, cy + math.sin(a) * r, z)))
            sub.append(ring)
        for ri in range(rings):
            v0 = (ri / float(rings)) * v_tile
            v1 = ((ri + 1) / float(rings)) * v_tile
            for si in range(segs):
                sn = (si + 1) % segs
                u0 = (si / float(segs)) * u_tile
                u1 = ((si + 1) / float(segs)) * u_tile
                f = bm.faces.new((sub[ri][si], sub[ri][sn], sub[ri + 1][sn], sub[ri + 1][si]))
                f.material_index = mat_idx
                f.smooth = True
                for lp, uv_c in zip(f.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                    lp[uv].uv = uv_c

    def add_curved_dome_rib(cx, cy, cz, ang, r_base, h_dome, r_tube, segs_arc=12, mat_idx=1):
        pts = []
        rads = []
        for i in range(segs_arc + 1):
            t = i / float(segs_arc)
            el = 0.04 + t * (math.pi * 0.44)
            rr = math.cos(el) * (r_base + r_tube * 0.35)
            zz = cz + math.sin(el) * (h_dome + r_tube * 0.35)
            pts.append((cx + math.cos(ang) * rr, cy + math.sin(ang) * rr, zz))
            rads.append(r_tube * (1.0 - t * 0.42))
        add_tube_along_path(bm, pts, rads, segs=8, mat_idx=mat_idx, uv_layer=uv, smooth=True)

    def add_kamino_pod(cx, cy, z_deck, r_saucer, is_main=False):
        # 1. Detailed Braced Ribbed Marine Stilt Column grounded strictly at Z=0.0m!
        r_stilt = r_saucer * 0.165
        stilt_prof = [
            (r_stilt * 2.15, 0.0),          # Hydrodynamic flared wave-breaker foot grounded at Z=0!
            (r_stilt * 1.65, 6.5),
            (r_stilt * 1.25, 13.0),
            (r_stilt * 1.05, 22.0),
            (r_stilt * 1.48, 24.0),         # Lower storm collar wave-breaker ring (near sea level!)
            (r_stilt * 1.56, 25.5),
            (r_stilt * 1.10, 27.2),
            (r_stilt * 1.02, 31.0),
            (r_stilt * 1.38, 32.5),         # Upper storm spray collar
            (r_stilt * 1.05, 34.0),
            (r_stilt * 1.08, z_deck - r_saucer * 0.36),
            (r_stilt * 1.85, z_deck - r_saucer * 0.22),
        ]
        add_lathe(bm, stilt_prof, 24, offset=(cx, cy, 0.0), mat_idx=1, uv_layer=uv,
                  u_tile=4.0, v_tile=3.0, cap_bot=True, smooth=True)
        # Subtle cyan storm marker ring on wave-break collar
        add_lathe(bm, [(r_stilt * 1.58, 25.1), (r_stilt * 1.58, 25.7)], 24,
                  offset=(cx, cy, 0.0), mat_idx=4, uv_layer=uv, smooth=True)
        # 6 Vertical hydrodynamic fluting ribs + diagonal under-saucer bracing struts!
        n_br = 6 if is_main else 4
        for bi in range(n_br):
            a = bi * (math.tau / n_br)
            ca, sa = math.cos(a), math.sin(a)
            add_beam_between(bm,
                             (cx + ca * r_stilt * 1.50, cy + sa * r_stilt * 1.50, 2.0),
                             (cx + ca * r_stilt * 1.06, cy + sa * r_stilt * 1.06, z_deck - r_saucer * 0.32),
                             r_stilt * 0.32, r_stilt * 0.45, mat_idx=1, uv_layer=uv)
            # Sweeping diagonal brace strut flaring smoothly from storm collar up into saucer belly!
            add_cyl_between(bm,
                            (cx + ca * r_stilt * 1.15, cy + sa * r_stilt * 1.15, 29.0),
                            (cx + ca * r_saucer * 0.64, cy + sa * r_saucer * 0.64, z_deck - r_saucer * 0.10),
                            r_stilt * 0.24, r_stilt * 0.18, segs=12, mat_idx=1, uv_layer=uv)

        # 2. 48-seg Smoothly Curved Rain-Slicked Pearl-Silver Saucer Hull + Thin Drip Rim!
        under_prof = [
            (r_saucer * 0.22, -r_saucer * 0.34),
            (r_saucer * 0.38, -r_saucer * 0.25),
            (r_saucer * 0.58, -r_saucer * 0.16),
            (r_saucer * 0.78, -r_saucer * 0.09),
            (r_saucer * 0.94, -r_saucer * 0.03),
            (r_saucer * 1.02, 0.0),         # Crisp thin cantilevered drip rim!
            (r_saucer * 1.03, r_saucer * 0.018),
            (r_saucer * 0.97, r_saucer * 0.036),
            (r_saucer * 0.92, r_saucer * 0.038),
            (r_saucer * 0.88, r_saucer * 0.028),  # Clean recessed shadow drip groove
            (r_saucer * 0.78, r_saucer * 0.045),
        ]
        add_lathe(bm, under_prof, 48, offset=(cx, cy, z_deck), mat_idx=0, uv_layer=uv,
                  u_tile=6.0, v_tile=1.6, smooth=True)
        # Ultra-sleek recessed dark drip groove + crisp fine cyan rim accent
        add_lathe(bm, [(r_saucer * 1.028, r_saucer * 0.004), (r_saucer * 1.028, r_saucer * 0.014)], 48,
                  offset=(cx, cy, z_deck), mat_idx=4, uv_layer=uv, smooth=True)

        # 3. Finely Recessed Continuous Panoramic Cyan-Blue Storm-Lit Window Ribbon + Slim 3D Mullions!
        w_r = r_saucer * 0.755
        w_z0 = z_deck + r_saucer * 0.044
        w_z1 = z_deck + r_saucer * 0.128
        add_lathe(bm, [(w_r, w_z0), (w_r, w_z1)], 48, offset=(cx, cy, 0.0), mat_idx=3, uv_layer=uv,
                  u_tile=3.0 if is_main else 2.0, v_tile=1.0, smooth=True)
        # Overhanging sleek ceramic eave brow above window ribbon
        eave_prof = [
            (w_r, w_z1),
            (r_saucer * 0.84, w_z1 + r_saucer * 0.015),
            (r_saucer * 0.84, w_z1 + r_saucer * 0.034),
            (r_saucer * 0.76, w_z1 + r_saucer * 0.052),
        ]
        add_lathe(bm, eave_prof, 48, offset=(cx, cy, 0.0), mat_idx=0, uv_layer=uv, u_tile=5.0, v_tile=0.5, smooth=True)
        # Fine slim 3D dark-steel mullions around window gallery
        n_mul = 36 if is_main else 24
        for mi in range(n_mul):
            a = mi * (math.tau / n_mul)
            add_beam_between(bm,
                             (cx + math.cos(a) * (w_r + 0.16), cy + math.sin(a) * (w_r + 0.16), w_z0 - 0.1),
                             (cx + math.cos(a) * (w_r + 0.16), cy + math.sin(a) * (w_r + 0.16), w_z1 + 0.1),
                             r_saucer * 0.011, r_saucer * 0.014, mat_idx=1, uv_layer=uv)

        # 4. Gracefully Curved Sleek Ribbed Cloning Dome (48-seg!)
        dome_z = w_z1 + r_saucer * 0.048
        dome_r = r_saucer * 0.755
        dome_h = r_saucer * (0.48 if is_main else 0.42)
        add_smooth_dome(cx, cy, dome_z, dome_r, dome_h, segs=48, rings=16, mat_idx=0, u_tile=4.0, v_tile=1.4)
        # Sleek curved meridian ribs hugging the dome surface smoothly!
        n_ribs = 16 if is_main else 12
        for ri in range(n_ribs):
            a = ri * (math.tau / n_ribs)
            add_curved_dome_rib(cx, cy, dome_z, a, dome_r, dome_h, r_saucer * 0.016, segs_arc=12, mat_idx=1)

        # 5. Slender Tapered Communications Needle Spire with Delicate Horizontal Ring Fins (NO fat bowling-pin!)
        if is_main:
            # Upper secondary observation collar tucked cleanly on dome crown
            z_top_d = dome_z + dome_h - 1.2
            add_lathe(bm, [(r_saucer * 0.25, z_top_d - 0.8), (r_saucer * 0.24, z_top_d + 1.4)], 36,
                      offset=(cx, cy, 0.0), mat_idx=3, uv_layer=uv, u_tile=2.0, v_tile=1.0, smooth=True)
            # Graceful slender concave neck fairing -> razor-slender needle spire rising to Z=118m!
            spire_prof = [
                (r_saucer * 0.28, z_top_d + 1.2),
                (r_saucer * 0.19, z_top_d + 4.0),
                (r_saucer * 0.115, z_top_d + 9.0),
                (r_saucer * 0.072, z_top_d + 16.0),
                (r_saucer * 0.048, z_top_d + 25.0),
                (r_saucer * 0.028, z_top_d + 36.0),
                (r_saucer * 0.012, z_top_d + 46.5),
            ]
            add_lathe(bm, spire_prof, 32, offset=(cx, cy, 0.0), mat_idx=0, uv_layer=uv,
                      u_tile=3.0, v_tile=3.0, cap_top=True, smooth=True)
            # 5 Delicate cantilevered horizontal disc ring fins along the slender needle!
            for dz_fin, rf_in, rf_out, is_lit in [
                (9.5, 3.3, 6.2, True),
                (16.5, 2.1, 4.8, False),
                (23.5, 1.5, 3.7, True),
                (30.5, 1.1, 2.7, False),
                (37.5, 0.75, 1.8, True),
            ]:
                fz = z_top_d + dz_fin
                add_lathe(bm, [(rf_in, fz - 0.35), (rf_out, fz - 0.12), (rf_out, fz + 0.12), (rf_in, fz + 0.35)],
                          32, offset=(cx, cy, 0.0), mat_idx=0, uv_layer=uv, smooth=True)
                if is_lit:
                    add_lathe(bm, [(rf_out + 0.06, fz - 0.09), (rf_out + 0.06, fz + 0.09)],
                              32, offset=(cx, cy, 0.0), mat_idx=4, uv_layer=uv, smooth=True)
            # Glowing cyan storm beacon crowning needle tip
            add_lathe(bm, [(0.45, z_top_d + 46.2), (0.62, z_top_d + 47.4), (0.20, z_top_d + 48.6)],
                      16, offset=(cx, cy, 0.0), mat_idx=4, uv_layer=uv, cap_top=True, smooth=True)
        else:
            # Satellite pod sleek slender antenna needle with 2 delicate disc rings
            z_top_d = dome_z + dome_h - 0.5
            add_lathe(bm, [
                (r_saucer * 0.14, z_top_d),
                (r_saucer * 0.055, z_top_d + 4.5),
                (r_saucer * 0.025, z_top_d + 11.0),
                (r_saucer * 0.009, z_top_d + 18.0),
            ], 24, offset=(cx, cy, 0.0), mat_idx=0, uv_layer=uv, cap_top=True, smooth=True)
            for dz_f, rf_o in [(5.5, 2.2), (10.5, 1.35)]:
                add_lathe(bm, [(0.4, z_top_d + dz_f - 0.16), (rf_o, z_top_d + dz_f), (0.4, z_top_d + dz_f + 0.16)],
                          24, offset=(cx, cy, 0.0), mat_idx=1, uv_layer=uv, smooth=True)
            add_lathe(bm, [(0.35, z_top_d + 17.8), (0.45, z_top_d + 18.6), (0.15, z_top_d + 19.2)],
                      12, offset=(cx, cy, 0.0), mat_idx=4, uv_layer=uv, cap_top=True, smooth=True)

    def add_landing_pad(pod_x, pod_y, pod_z, pod_r, pad_ang, pad_r=11.0, reach_mult=1.50):
        ca, sa = math.cos(pad_ang), math.sin(pad_ang)
        px = pod_x + ca * (pod_r * reach_mult)
        py = pod_y + sa * (pod_r * reach_mult)
        pz = pod_z + 1.0
        # Sleek causeway walkway + diagonal curved arch strut
        p0 = Vector((pod_x + ca * (pod_r * 0.90), pod_y + sa * (pod_r * 0.90), pz))
        p1 = Vector((px - ca * (pad_r * 0.85), py - sa * (pad_r * 0.85), pz))
        add_beam_between(bm, p0, p1, 3.8, 1.25, mat_idx=0, uv_layer=uv)
        add_beam_between(bm,
                         Vector((pod_x + ca * (pod_r * 0.42), pod_y + sa * (pod_r * 0.42), pod_z - 12.0)),
                         Vector((px, py, pz - 2.2)),
                         1.4, 1.6, mat_idx=1, uv_layer=uv)
        # 36-seg Kaminoan saucer landing platform with flat crisp wet deck
        pad_prof = [
            (2.2, -3.4),
            (6.5, -1.5),
            (pad_r, -0.4),
            (pad_r + 0.35, 0.25),
            (pad_r - 0.5, 0.65),
            (2.5, 0.65),
        ]
        add_lathe(bm, pad_prof, 36, offset=(px, py, pz), mat_idx=2, uv_layer=uv,
                  u_tile=4.0, v_tile=1.0, cap_top=True, cap_bot=True, smooth=True)
        # Concentric glowing cyan-white deck lighting rings!
        for rr_l in (pad_r * 0.46, pad_r * 0.80):
            add_lathe(bm, [(rr_l - 0.28, 0.72), (rr_l + 0.28, 0.72)], 36,
                      offset=(px, py, pz), mat_idx=4, uv_layer=uv, smooth=False)
        add_lathe(bm, [(pad_r + 0.38, 0.05), (pad_r + 0.38, 0.32)], 36,
                  offset=(px, py, pz), mat_idx=4, uv_layer=uv, smooth=True)
        # 8 Perimeter storm beacon stanchions
        for bi in range(8):
            ba = bi * (math.tau / 8.0)
            bx = px + math.cos(ba) * (pad_r - 0.35)
            by = py + math.sin(ba) * (pad_r - 0.35)
            add_cyl_between(bm, (bx, by, pz + 0.6), (bx, by, pz + 1.8), 0.16, 0.12, segs=8, mat_idx=1, uv_layer=uv)
            add_cyl_between(bm, (bx, by, pz + 1.8), (bx, by, pz + 2.25), 0.22, 0.18, segs=8, mat_idx=4, uv_layer=uv, cap=True)

    def add_skybridge(p_a, p_b, z_stilt_a, z_stilt_b):
        va = Vector(p_a)
        vb = Vector(p_b)
        mid = (va + vb) * 0.5 + Vector((0.0, 0.0, 2.2))
        # Smooth gently arched tubular glass-and-steel skybridge (10 spline steps x 16 radial segs!)
        pts = [eval_cubic_bezier(va, va.lerp(mid, 0.65), vb.lerp(mid, 0.65), vb, i / 10.0) for i in range(11)]
        rads_outer = [2.35] * 11
        add_tube_along_path(bm, pts, rads_outer, segs=16, mat_idx=0, uv_layer=uv, smooth=True)
        # Continuous glowing glass gallery band embedded slightly higher along bridge sides
        pts_win = [p + Vector((0.0, 0.0, 0.55)) for p in pts]
        add_tube_along_path(bm, pts_win, [2.05] * 11, segs=12, mat_idx=3, uv_layer=uv, smooth=True, u_tile=2.0, v_tile=3.0)
        # Periodic external steel collar ribs along bridge
        for ci in (2, 4, 6, 8):
            d_b = (pts[ci + 1] - pts[ci - 1]).normalized()
            add_cyl_between(bm, pts[ci] - d_b * 0.45, pts[ci] + d_b * 0.45, 2.68, 2.68, segs=16, mat_idx=1, uv_layer=uv, cap=True)
        # Diagonal under-truss arch springing cleanly from both stilt collars up to mid-span!
        p_anc_a = Vector((va.x, va.y, z_stilt_a))
        p_anc_b = Vector((vb.x, vb.y, z_stilt_b))
        arch_apex = mid - Vector((0.0, 0.0, 2.5))
        add_cyl_between(bm, p_anc_a, arch_apex, 1.05, 0.72, segs=12, mat_idx=1, uv_layer=uv)
        add_cyl_between(bm, p_anc_b, arch_apex, 1.05, 0.72, segs=12, mat_idx=1, uv_layer=uv)
        # Vertical truss hangers linking arch ribs up to bridge belly
        for frac in (0.28, 0.50, 0.72):
            p_top = pts[int(frac * 10)] - Vector((0.0, 0.0, 2.0))
            p_arch = p_anc_a.lerp(arch_apex, frac * 2.0) if frac <= 0.5 else arch_apex.lerp(p_anc_b, (frac - 0.5) * 2.0)
            add_cyl_between(bm, p_arch, p_top, 0.45, 0.45, segs=8, mat_idx=1, uv_layer=uv)

    # Central Hero Cloning Pod (Z_deck=54m, spire tip reaches Z=118m!)
    add_kamino_pod(0.0, 0.0, 54.0, 30.0, is_main=True)

    # 4 Satellite Cloning Pods arranged around central hub + curved tubular skybridges!
    satellites = [
        (58.0, 20.0, 50.0, 18.5),
        (-52.0, 30.0, 48.0, 17.5),
        (-36.0, -48.0, 49.0, 18.0),
        (38.0, -46.0, 47.0, 16.5),
    ]
    for sx, sy, sz, sr in satellites:
        add_kamino_pod(sx, sy, sz, sr, is_main=False)
        ang = math.atan2(sy, sx)
        p_hub = (math.cos(ang) * 22.0, math.sin(ang) * 22.0, 55.8)
        p_sat = (sx - math.cos(ang) * (sr * 0.72), sy - math.sin(ang) * (sr * 0.72), sz + 1.5)
        add_skybridge(p_hub, p_sat, 31.0, 30.0)

    # 3 Elevated Circular Ship Landing Pads (main hero Delta-7 pad + 2 flanking satellite pads)
    add_landing_pad(0.0, 0.0, 54.0, 30.0, math.radians(82.0), pad_r=12.5, reach_mult=1.55)
    add_landing_pad(58.0, 20.0, 50.0, 18.5, math.radians(-18.0), pad_r=9.8, reach_mult=1.65)
    add_landing_pad(-52.0, 30.0, 48.0, 17.5, math.radians(170.0), pad_r=9.5, reach_mult=1.65)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("TipocaCityMesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("TipocaCity", mesh)
    for m in mats:
        obj.data.materials.append(m)
    bpy.context.collection.objects.link(obj)
    return obj


# ---------------------------------------------------------------------------
# Asset 2C: Umbara Bioluminescent Alien Tendril Flora & Spore Pods
#           ZERO flat 5-triangle bouquets!
# ---------------------------------------------------------------------------

def build_umbara_flora(imgs):
    m_bark = make_orm_mat("UmbaraObsidianTendril", (1.0, 1.0, 1.0), 0.14, 0.34,
                          imgs["flora_bark_alb"], imgs["flora_bark_orm"], imgs["flora_bark_nrm"], nrm_str=1.05)
    m_mag = make_orm_mat("UmbaraBioMagenta", (1.0, 1.0, 1.0), 0.06, 0.22,
                         imgs["flora_mag_alb"], None, imgs["flora_bark_nrm"],
                         imgs["flora_mag_emi"], None, emi_str=4.4, nrm_str=0.65)
    m_cyan = make_orm_mat("UmbaraBioSporeCyan", (0.28, 0.90, 1.0), 0.04, 0.16,
                          None, None, imgs["flora_bark_nrm"],
                          None, (0.22, 0.88, 1.0), emi_str=4.8, nrm_str=0.50)
    m_pod_mag = make_orm_mat("UmbaraBioSporeMagenta", (1.0, 0.28, 0.88), 0.04, 0.16,
                             None, None, imgs["flora_bark_nrm"],
                             None, (1.0, 0.22, 0.82), emi_str=5.2, nrm_str=0.50)
    mats = [m_bark, m_mag, m_cyan, m_pod_mag]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    def add_calyx_and_spore_pod(attach_pt, hang_dir, scale_p, pod_mat_idx=3):
        # 1. Bulbous ribbed glowing semi-translucent spore pod hanging gracefully!
        hd = Vector(hang_dir).normalized()
        pod_c = Vector(attach_pt) + hd * (scale_p * 1.15)
        # Smooth organic teardrop/lantern spore bulb (20 segs)
        pod_prof = [
            (scale_p * 0.12, scale_p * 1.05),
            (scale_p * 0.42, scale_p * 0.78),
            (scale_p * 0.72, scale_p * 0.38),
            (scale_p * 0.82, -scale_p * 0.05),
            (scale_p * 0.68, -scale_p * 0.48),
            (scale_p * 0.36, -scale_p * 0.82),
            (scale_p * 0.08, -scale_p * 1.00),
        ]
        add_lathe(bm, pod_prof, 20, offset=(pod_c.x, pod_c.y, pod_c.z),
                  mat_idx=pod_mat_idx, uv_layer=uv, u_tile=2.0, v_tile=1.0, cap_top=True, cap_bot=True, smooth=True)

        # 2. Two-tier crown of 6 gracefully curled 3D bioluminescent calyx petals embracing the pod!
        for tier_i, (n_pet, r_spread, z_off, curl_out) in enumerate([(6, 1.38, 0.72, 1.15), (6, 1.08, 0.45, 0.85)]):
            for pi in range(n_pet):
                pa = (pi / float(n_pet)) * math.tau + tier_i * (math.pi / n_pet)
                rad_v = Vector((math.cos(pa), math.sin(pa), 0.0))
                tang_v = Vector((-math.sin(pa), math.cos(pa), 0.0))
                # Build sculpted 3D curved petal (8 lengthwise steps x 4 cross-section verts for thickness!)
                p0 = pod_c + Vector((0.0, 0.0, scale_p * z_off)) + rad_v * (scale_p * 0.25)
                p1 = pod_c + Vector((0.0, 0.0, scale_p * (z_off - 0.18))) + rad_v * (scale_p * r_spread * 0.65)
                p2 = pod_c + Vector((0.0, 0.0, scale_p * (z_off - 0.65))) + rad_v * (scale_p * r_spread)
                p3 = pod_c + Vector((0.0, 0.0, scale_p * (z_off - 0.28))) + rad_v * (scale_p * r_spread * curl_out * 1.25)
                rings_p = []
                n_st = 7
                for si in range(n_st + 1):
                    t = si / float(n_st)
                    c = eval_cubic_bezier(p0, p1, p2, p3, t)
                    w_p = scale_p * 0.34 * math.sin(max(0.08, t) * math.pi * 0.92)
                    th_p = scale_p * 0.055 * (1.0 - t * 0.6)
                    # Curved cupped cross-section (center ridge + 2 upturned edges + underside)
                    rings_p.append([
                        bm.verts.new(c - tang_v * w_p + Vector((0.0, 0.0, th_p))),
                        bm.verts.new(c + Vector((0.0, 0.0, th_p * 1.4))),
                        bm.verts.new(c + tang_v * w_p + Vector((0.0, 0.0, th_p))),
                        bm.verts.new(c - Vector((0.0, 0.0, th_p))),
                    ])
                for si in range(n_st):
                    v0 = si / float(n_st)
                    v1 = (si + 1) / float(n_st)
                    for k in range(4):
                        kn = (k + 1) % 4
                        try:
                            f = bm.faces.new((rings_p[si][k], rings_p[si][kn], rings_p[si + 1][kn], rings_p[si + 1][k]))
                            f.material_index = 1  # Glowing magenta-violet gradient calyx!
                            f.smooth = True
                            for lp, uv_c in zip(f.loops, [(k * 0.25, v0), ((k + 1) * 0.25, v0), ((k + 1) * 0.25, v1), (k * 0.25, v1)]):
                                lp[uv].uv = uv_c
                        except ValueError:
                            pass

        # 3. Delicate dangling luminous spore filaments beneath the glowing bulb!
        for fi in range(5):
            fa = (fi / 5.0) * math.tau + pod_c.x
            fp0 = pod_c + Vector((math.cos(fa) * scale_p * 0.32, math.sin(fa) * scale_p * 0.32, -scale_p * 0.72))
            fp1 = fp0 + Vector((math.cos(fa) * scale_p * 0.22, math.sin(fa) * scale_p * 0.22, -scale_p * 0.95))
            fp2 = fp1 + Vector((-math.cos(fa) * scale_p * 0.14, -math.sin(fa) * scale_p * 0.14, -scale_p * 1.05))
            f_pts = [eval_cubic_bezier(fp0, fp0.lerp(fp1, 0.6), fp1, fp2, k / 5.0) for k in range(6)]
            f_rads = [scale_p * (0.048 - 0.036 * (k / 5.0)) for k in range(6)]
            add_tube_along_path(bm, f_pts, f_rads, segs=6, mat_idx=pod_mat_idx, uv_layer=uv, smooth=True, cap_end=True)

    # 1. Dark Gnarled Root Buttresses grounded solidly at Z=0.0m (-0.3m skirt -> 3.5m trunk cluster)
    for ri in range(7):
        ra = (ri / 7.0) * math.tau + 0.18 * ri
        ca, sa = math.cos(ra), math.sin(ra)
        rp0 = Vector((ca * 3.4, sa * 3.4, -0.30))
        rp1 = Vector((ca * 2.1, sa * 2.1, 0.45))
        rp2 = Vector((ca * 0.95, sa * 0.95, 1.55))
        rp3 = Vector((ca * 0.25, sa * 0.25, 3.60))
        r_pts = [eval_cubic_bezier(rp0, rp1, rp2, rp3, k / 10.0) for k in range(11)]
        r_rads = [0.22 + 0.48 * math.sin((k / 10.0) * math.pi * 0.85) for k in range(11)]
        add_tube_along_path(bm, r_pts, r_rads, segs=10, mat_idx=0, uv_layer=uv, flute_amp=0.14, flute_freq=5, smooth=True, cap_start=True)

    # 2. Nine Gracefully Arched, Hooked Dark-Obsidian Alien Tendril Stalks (16 spline segs x 12 radial segs!)
    #    PLUS glowing neon-magenta/violet ribbed underside ridges hugging every stalk curve!
    stalk_specs = [
        # (yaw_deg, height, reach, hook_drop, base_r, has_pod, pod_mat)
        (18.0, 16.2, 6.2, 3.0, 0.68, True, 3),
        (92.0, 14.4, 6.8, 2.8, 0.60, True, 2),
        (168.0, 15.2, 6.4, 2.9, 0.64, True, 3),
        (246.0, 13.5, 6.0, 2.6, 0.56, True, 2),
        (312.0, 12.6, 5.8, 2.4, 0.54, True, 3),
        (55.0, 10.4, 5.4, 2.0, 0.42, False, 3),
        (134.0, 9.6, 5.2, 1.9, 0.40, False, 3),
        (210.0, 10.2, 5.5, 2.1, 0.42, False, 3),
        (282.0, 8.8, 4.9, 1.8, 0.38, False, 3),
    ]
    for si, (y_deg, sh, reach, h_drop, br, has_pod, p_mat) in enumerate(stalk_specs):
        a = math.radians(y_deg)
        rad = Vector((math.cos(a), math.sin(a), 0.0))
        tang = Vector((-math.sin(a), math.cos(a), 0.0))
        # Dramatic Umbaran shepherd's-crook S-curve + curled hook tip!
        p0 = rad * 0.45 + Vector((0.0, 0.0, 0.0))
        p1 = rad * (reach * 0.24) + tang * (0.65 * (1 if si % 2 == 0 else -1)) + Vector((0.0, 0.0, sh * 0.62))
        p2 = rad * (reach * 1.12) + tang * (-0.45 * (1 if si % 2 == 0 else -1)) + Vector((0.0, 0.0, sh * 1.18))
        p3 = rad * (reach * 0.90) + Vector((0.0, 0.0, sh - h_drop))
        n_seg = 16
        pts = [eval_cubic_bezier(p0, p1, p2, p3, k / float(n_seg)) for k in range(n_seg + 1)]
        rads = [br * math.pow(1.0 - 0.84 * (k / float(n_seg)), 0.72) for k in range(n_seg + 1)]
        add_tube_along_path(bm, pts, rads, segs=12, mat_idx=0, uv_layer=uv,
                            flute_amp=0.16, flute_freq=6, twist_total=2.4, cap_start=True, cap_end=True, smooth=True)

        # Glowing neon-magenta/violet ribbed underside ridge running cleanly along the concave underside of each stalk!
        ridge_pts = []
        ridge_rads = []
        for k in range(2, n_seg):
            t = k / float(n_seg)
            # Offset toward concave underside (inward + downward)
            off_in = (-rad * 0.55 + Vector((0.0, 0.0, -0.78))).normalized() * (rads[k] * 0.82)
            ridge_pts.append(pts[k] + off_in)
            ridge_rads.append(rads[k] * 0.42 * (0.75 + 0.35 * math.sin(t * 28.0)))
        add_tube_along_path(bm, ridge_pts, ridge_rads, segs=8, mat_idx=1, uv_layer=uv, smooth=True, cap_start=True, cap_end=True)

        # Suspend glowing bioluminescent calyx & bulbous spore pod gracefully from the hooked tip!
        if has_pod:
            pod_scale = 1.25 if si < 3 else 1.05
            add_calyx_and_spore_pod(pts[-1], Vector((0.0, 0.0, -1.0)), pod_scale, pod_mat_idx=p_mat)

    # 3. Twelve Gnarled Curving 3D Alien Fronds fanning gracefully around the lower/mid cluster (ZERO flat triangles!)
    for fi in range(12):
        fa = (fi / 12.0) * math.tau + 0.14
        frad = Vector((math.cos(fa), math.sin(fa), 0.0))
        ftang = Vector((-math.sin(fa), math.cos(fa), 0.0))
        f_len = 5.4 + (fi % 3) * 1.4
        f_h = 3.8 + (fi % 4) * 1.15
        fp0 = frad * 0.7 + Vector((0.0, 0.0, 0.3))
        fp1 = frad * (f_len * 0.45) + Vector((0.0, 0.0, f_h * 1.18))
        fp2 = frad * (f_len * 0.92) + Vector((0.0, 0.0, f_h * 0.96))
        fp3 = frad * (f_len * 1.08) + Vector((0.0, 0.0, f_h * 0.36))
        n_fs = 12
        fr_rings = []
        for k in range(n_fs + 1):
            t = k / float(n_fs)
            c = eval_cubic_bezier(fp0, fp1, fp2, fp3, t)
            w_f = (0.85 + 0.25 * (fi % 2)) * math.sin(max(0.06, t) * math.pi * 0.94) * (1.0 - t * 0.25)
            th = 0.18 * (1.0 - t * 0.72)
            # 3D sculpted V-cupped ribbed frond cross-section (dark obsidian top + glowing magenta underside!)
            fr_rings.append([
                bm.verts.new(c - ftang * w_f + Vector((0.0, 0.0, th * 1.2))),
                bm.verts.new(c + Vector((0.0, 0.0, th * 0.5))),
                bm.verts.new(c + ftang * w_f + Vector((0.0, 0.0, th * 1.2))),
                bm.verts.new(c - Vector((0.0, 0.0, th * 1.5))),
            ])
        for k in range(n_fs):
            v0 = k / float(n_fs)
            v1 = (k + 1) / float(n_fs)
            for s in range(4):
                sn = (s + 1) % 4
                try:
                    f = bm.faces.new((fr_rings[k][s], fr_rings[k][sn], fr_rings[k + 1][sn], fr_rings[k + 1][s]))
                    # Upper faces (0,1) dark obsidian chitin; underside faces (2,3) glowing magenta-violet ribs!
                    f.material_index = 0 if s in (0, 1) else 1
                    f.smooth = True
                    for lp, uv_c in zip(f.loops, [(s * 0.25, v0), ((s + 1) * 0.25, v0), ((s + 1) * 0.25, v1), (s * 0.25, v1)]):
                        lp[uv].uv = uv_c
                except ValueError:
                    pass

    # Central nestled glowing bioluminescent crown pod cluster at heart of stalks
    add_calyx_and_spore_pod(Vector((0.0, 0.0, 6.2)), Vector((0.0, 0.0, -1.0)), 1.35, pod_mat_idx=2)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("UmbaraFloraMesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("UmbaraFlora", mesh)
    for m in mats:
        obj.data.materials.append(m)
    bpy.context.collection.objects.link(obj)
    return obj


# ---------------------------------------------------------------------------
# Asset 2D: Umbara Sculpted Twisting Gnarled Obsidian-Basalt Shadow Spire
#           NO lumpy blobs! Sharp fluted twisted cliff monolith + mineral veins.
# ---------------------------------------------------------------------------

def build_umbara_spire(imgs):
    m_rock = make_orm_mat("UmbaraObsidianBasalt", (1.0, 1.0, 1.0), 0.16, 0.42,
                          imgs["umb_rock_alb"], imgs["umb_rock_orm"], imgs["umb_rock_nrm"],
                          imgs["umb_rock_emi"], None, emi_str=3.6, nrm_str=1.35)

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    def add_twisting_spire_horn(ox, oy, z0, height, rx, ry, yaw, curve_x, curve_y, twist_rad, phase, segs=36, rings=38):
        cyaw, syaw = math.cos(yaw), math.sin(yaw)
        ring_verts = []
        for hi in range(rings + 1):
            t = hi / float(rings)
            z = z0 + t * height
            # Dramatic concave gnarled cliff monolith taper with flared obsidian root apron at Z=0
            taper = math.pow(max(0.0, 1.0 - t), 0.72) * (1.0 + 0.32 * math.pow(1.0 - t, 3.0))
            # Sweeping organic S-curve claw arcing dramatically skyward
            cx = ox + curve_x * math.pow(t, 1.45) + math.sin(t * 3.6 + phase) * rx * 0.22
            cy = oy + curve_y * math.pow(t, 1.45) + math.cos(t * 2.9 - phase) * ry * 0.18
            # Stratified oblique volcanic cliff ledges
            strata = 1.0 + (0.14 * math.sin(t * 26.0 + phase) + 0.06 * math.sin(t * 58.0 - phase)) * (1.0 - t * 0.45)
            twist = t * twist_rad

            ring = []
            for si in range(segs):
                a = (si / float(segs)) * math.tau
                # Sharp helical fluted cliff ribs (abs(sin) carves dramatic concave obsidian flutes!)
                flute_a = 1.0 - 0.34 * abs(math.sin((a + twist) * 3.5 + phase))
                flute_b = 1.0 - 0.18 * abs(math.cos((a - twist * 0.6) * 5.0 - phase * 1.4))
                # Sharp volcanic crag variation
                crag = 1.0 + 0.12 * math.sin(a * 7.0 + t * 14.0 + phase) * math.cos(t * 11.0 - a * 3.0)
                rm = taper * strata * (0.58 + 0.56 * flute_a) * (0.84 + 0.24 * flute_b) * crag
                if hi == rings:
                    rm = 0.02
                lx = math.cos(a) * rx * rm
                ly = math.sin(a) * ry * rm * (1.0 - 0.35 * t)
                wx = lx * cyaw - ly * syaw
                wy = lx * syaw + ly * cyaw
                dz = math.sin(a * 4.0 + phase) * 1.8 * (1.0 - abs(t - 0.5) * 1.6) if hi > 0 and hi < rings else 0.0
                ring.append(bm.verts.new((cx + wx, cy + wy, max(z0, z + dz))))
            ring_verts.append(ring)

        for hi in range(rings):
            v0 = (hi / float(rings)) * 3.0
            v1 = ((hi + 1) / float(rings)) * 3.0
            for si in range(segs):
                sn = (si + 1) % segs
                u0 = (si / float(segs)) * 2.5
                u1 = ((si + 1) / float(segs)) * 2.5
                f = bm.faces.new((ring_verts[hi][si], ring_verts[hi][sn], ring_verts[hi + 1][sn], ring_verts[hi + 1][si]))
                f.material_index = 0
                f.smooth = True
                for lp, uv_c in zip(f.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                    lp[uv].uv = uv_c

        vt = bm.verts.new((ox + curve_x, oy + curve_y, z0 + height + 1.4))
        vb = bm.verts.new((ox, oy, z0))
        for si in range(segs):
            sn = (si + 1) % segs
            ft = bm.faces.new((ring_verts[rings][si], ring_verts[rings][sn], vt))
            ft.material_index = 0; ft.smooth = False
            fb = bm.faces.new((ring_verts[0][sn], ring_verts[0][si], vb))
            fb.material_index = 0; fb.smooth = False

    # Hero gnarled obsidian-basalt monolith grounded strictly at Z=0.0m -> Z=100.0m
    add_twisting_spire_horn(0.0, 0.0, 0.0, 99.0, 17.5, 13.5, 0.25, 11.5, -6.5, 2.2, 0.3, segs=36, rings=40)
    # 3 Asymmetric jagged curved flanking fang buttresses fused into base!
    add_twisting_spire_horn(-11.5, 6.5, 0.0, 58.0, 11.0, 8.5, 1.35, -10.5, 5.5, -1.8, 1.7, segs=28, rings=26)
    add_twisting_spire_horn(12.0, 5.0, 0.0, 44.0, 10.5, 7.8, -0.80, 12.0, 4.0, 1.6, 3.1, segs=26, rings=22)
    add_twisting_spire_horn(3.5, -11.5, 0.0, 34.0, 9.8, 7.5, 2.10, 4.5, -10.0, -1.5, 4.5, segs=24, rings=18)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("UmbaraSpireMesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("UmbaraSpire", mesh)
    obj.data.materials.append(m_rock)
    bpy.context.collection.objects.link(obj)
    # Crisp edge-split at 32 deg makes the twisted fluted obsidian cliff crests catch dramatic moonlight!
    mod = obj.modifiers.new("ObsidianFluteSharp", "EDGE_SPLIT")
    mod.split_angle = math.radians(32.0)
    return obj


# ---------------------------------------------------------------------------
# Asset 2E: Clone Wars Season 4 Umbaran Capital Airbase (~336m outer diameter, Z=0 base)
#           Replaces the bare CylinderMesh + TorusMesh + BoxMesh airbase stick!
# ---------------------------------------------------------------------------

def build_umbara_airbase(imgs):
    m_alloy = make_orm_mat("UmbaraAirbaseAlloy", (1.0, 1.0, 1.0), 0.80, 0.30,
                           imgs["air_alb"], imgs["air_orm"], imgs["air_nrm"], nrm_str=1.05)
    m_deck = make_orm_mat("UmbaraArenaDeck", (0.085, 0.105, 0.155), 0.68, 0.42,
                          None, imgs["air_orm"], imgs["air_nrm"], nrm_str=0.85)
    m_dark = make_orm_mat("UmbaraHangarShadow", (0.04, 0.05, 0.08), 0.72, 0.46,
                          None, imgs["air_orm"], imgs["air_nrm"], nrm_str=0.65)
    m_cyan = make_orm_mat("UmbaraCyanEnergy", (0.18, 0.92, 1.0), 0.08, 0.16,
                          None, None, None, None, (0.14, 0.88, 1.0), emi_str=5.2)
    m_violet = make_orm_mat("UmbaraVioletBeacon", (0.64, 0.28, 1.0), 0.08, 0.18,
                            None, None, None, None, (0.58, 0.24, 1.0), emi_str=4.2)
    mats = [m_alloy, m_deck, m_dark, m_cyan, m_violet]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # 1. Wide Circular Metallic Sunken Landing Arena (336m outer diameter, R=168m, Z=0 base skirt!)
    arena_prof = [
        (168.0, 0.0),      # Flared armored base skirt grounded cleanly at Z=0.0m!
        (164.0, 6.5),
        (160.0, 12.5),
        (158.0, 16.5),     # Outer armored parapet crown
        (151.0, 16.5),
        (146.5, 13.5),     # Stepped beveled terraced rim down into sunken arena!
        (141.0, 13.5),
        (137.0, 10.5),     # Wide sunken circular metallic landing arena floor (Z=10.5m)
        (36.0, 10.5),
        (33.5, 12.4),      # Raised beveled central needle-tower command apron
        (24.0, 12.4),
    ]
    add_lathe(bm, arena_prof, 48, mat_idx=0, uv_layer=uv, u_tile=16.0, v_tile=3.0,
              cap_bot=True, cap_top=True, smooth=True)
    # Recessed darker metallic arena floor plating disc at Z=10.65m
    add_lathe(bm, [(136.0, 10.62), (36.5, 10.62)], 48, mat_idx=1, uv_layer=uv, smooth=False)

    # 24 Angled Outer Armored Retaining Buttresses gripping the flared base skirt around Z=0..16.5m!
    for i in range(24):
        a = i * (math.tau / 24.0)
        ca, sa = math.cos(a), math.sin(a)
        add_bevel_box(bm, (ca * 163.5, sa * 163.5, 8.0), (10.5, 4.2, 16.2),
                      rot_z=a, rot_y=0.22, mat_idx=0, uv_layer=uv, bevel=0.30)

    # 2. Three Concentric Recessed Glowing Cyan Runway Rings (R=54m, R=92m, R=130m) + Outer Parapet Ring!
    for rr, rw in [(54.0, 2.2), (92.0, 2.6), (130.0, 2.8)]:
        # Beveled dark metallic curb channel flanking each glowing runway ring
        add_lathe(bm, [(rr - rw - 1.4, 10.65), (rr - rw - 0.6, 11.35), (rr - rw, 11.35), (rr - rw, 10.65)],
                  48, mat_idx=0, uv_layer=uv, smooth=True)
        add_lathe(bm, [(rr + rw, 10.65), (rr + rw, 11.35), (rr + rw + 0.6, 11.35), (rr + rw + 1.4, 10.65)],
                  48, mat_idx=0, uv_layer=uv, smooth=True)
        # Recessed glowing cyan runway energy strip
        add_lathe(bm, [(rr - rw + 0.15, 11.05), (rr + rw - 0.15, 11.05)], 48, mat_idx=3, uv_layer=uv, smooth=False)
    # Subtle outer parapet rim warning cyan ring
    add_lathe(bm, [(158.4, 15.6), (158.4, 16.4)], 48, mat_idx=3, uv_layer=uv, smooth=True)

    # 3. Six Radial Beveled Deck Armor Seams & Recessed Cyan Taxiway Guide Lanes
    for ri in range(6):
        a = ri * (math.tau / 6.0)
        ca, sa = math.cos(a), math.sin(a)
        perp = Vector((-sa, ca, 0.0))
        # Flanking raised beveled armor deck divider ribs
        for sgn in (-1.0, 1.0):
            p0 = Vector((ca * 36.0, sa * 36.0, 11.0)) + perp * (sgn * 3.0)
            p1 = Vector((ca * 136.0, sa * 136.0, 11.0)) + perp * (sgn * 3.0)
            add_beam_between(bm, p0, p1, 1.35, 0.85, mat_idx=0, uv_layer=uv)
        # Central recessed cyan guide line
        add_bevel_box(bm, (ca * 86.0, sa * 86.0, 11.02), (96.0, 1.65, 0.32), rot_z=a, mat_idx=3, uv_layer=uv)

    # 4. Eight Recessed Perimeter Hangar Bays tucked around the stepped arena walls (between the 4 hero domes)
    bay_angles = [0.0, 22.0, 68.0, 90.0, 112.0, 158.0, 180.0, 202.0, 248.0, 270.0, 292.0, 338.0]
    for bd in bay_angles:
        # Place 8 perimeter bays cleanly in the non-dome sectors (0, 90, 180, 270 and flanking pairs)
        if bd in (22.0, 68.0, 112.0, 158.0, 202.0, 248.0, 292.0, 338.0):
            a = math.radians(bd)
            ca, sa = math.cos(a), math.sin(a)
            # Angled armored overhead hangar bay hood projecting inward from parapet rim
            add_bevel_box(bm, (ca * 145.0, sa * 145.0, 19.5), (14.0, 20.0, 11.5),
                          rot_z=a, rot_y=0.14, mat_idx=0, uv_layer=uv, bevel=0.35)
            # Shadowed recessed bay entrance opening
            add_bevel_box(bm, (ca * 138.2, sa * 138.2, 16.5), (2.5, 14.5, 7.2), rot_z=a, mat_idx=2, uv_layer=uv)
            # Glowing cyan docking lintel bar above each perimeter bay
            add_bevel_box(bm, (ca * 137.4, sa * 137.4, 21.2), (1.2, 15.2, 1.15), rot_z=a, mat_idx=3, uv_layer=uv)

    # 5. FOUR Organic Curved-Ribbed Dark-Metallic Umbaran Dome Hangars around the Rim (45, 135, 225, 315 deg!)
    for hi in range(4):
        ha = math.radians(45.0 + hi * 90.0)
        ca, sa = math.cos(ha), math.sin(ha)
        hx, hy, hz = ca * 124.0, sa * 124.0, 11.5
        # Local hangar frame: +X points radially OUTWARD, -X points INWARD toward center arena!
        h_rot = Matrix.Rotation(ha, 4, "Z")
        h_xf = Matrix.Translation(Vector((hx, hy, hz))) @ h_rot

        # Sculpted vaulted Umbaran ovoid-dome carapace shell (24 arch rings x 20 cross-section segs!)
        dom_len = 46.0   # radial depth (-23..+23)
        dom_w = 27.0     # half-width
        dom_h = 34.0     # peak dome height above Z=11.5 (reaches Z=45.5m!)
        n_u = 16
        n_v = 20
        shell_rings = []
        for ui in range(n_u + 1):
            tu = ui / float(n_u)  # 0 = inward mouth, 1 = outward rear anchor
            lx = -dom_len * 0.48 + tu * dom_len
            # Sleek curved Umbaran carapace profile: open wide arch at mouth -> swelling mid -> curving down to rear!
            env_w = math.sin(0.18 * math.pi + tu * 0.80 * math.pi)
            env_h = math.sin(0.24 * math.pi + tu * 0.74 * math.pi)
            ring = []
            for vi in range(n_v + 1):
                tv = vi / float(n_v)
                ang_a = tv * math.pi  # 0..pi vaulted arch
                ly = math.cos(ang_a) * dom_w * max(0.25, env_w)
                lz = math.sin(ang_a) * dom_h * max(0.15, env_h)
                # Subtle organic Umbaran ridge flare at shoulders
                lz += 1.4 * math.sin(ang_a * 3.0) * env_h
                ring.append(bm.verts.new(h_xf @ Vector((lx, ly, max(0.0, lz)))))
            shell_rings.append(ring)

        for ui in range(n_u):
            for vi in range(n_v):
                f = bm.faces.new((shell_rings[ui][vi], shell_rings[ui][vi + 1],
                                  shell_rings[ui + 1][vi + 1], shell_rings[ui + 1][vi]))
                f.material_index = 0
                f.smooth = True
                for lp, uv_c in zip(f.loops, [
                    (vi / float(n_v) * 3.0, ui / float(n_u) * 2.5),
                    ((vi + 1) / float(n_v) * 3.0, ui / float(n_u) * 2.5),
                    ((vi + 1) / float(n_v) * 3.0, (ui + 1) / float(n_u) * 2.5),
                    (vi / float(n_v) * 3.0, (ui + 1) / float(n_u) * 2.5),
                ]):
                    lp[uv].uv = uv_c

        # Shadowed dark recessed hangar mouth bulkhead inside the vaulted dome
        mouth_back = h_xf @ Vector((-dom_len * 0.34, 0.0, 0.0))
        mouth_c = bm.verts.new(mouth_back + Vector((0.0, 0.0, 4.0)))
        for vi in range(n_v):
            try:
                fm = bm.faces.new((shell_rings[2][vi + 1], shell_rings[2][vi], mouth_c))
                fm.material_index = 2; fm.smooth = False
            except ValueError:
                pass

        # 7 Sweeping External Curved Metallic Carapace Ribs arcing cleanly over each dome!
        for ri in range(1, n_u, 2):
            rib_pts = [v.co + (v.co - (h_xf @ Vector((0.0, 0.0, 2.0)))).normalized() * 0.85 for v in shell_rings[ri]]
            rib_rads = [1.35 * (0.75 + 0.35 * math.sin((k / float(n_v)) * math.pi)) for k in range(n_v + 1)]
            add_tube_along_path(bm, rib_pts, rib_rads, segs=8, mat_idx=0, uv_layer=uv, smooth=True)

        # Signature Glowing Cyan Ogive Entrance Arch framing the inward-facing hangar mouth!
        arch_pts = [v.co for v in shell_rings[0]]
        add_tube_along_path(bm, arch_pts, [1.55] * len(arch_pts), segs=10, mat_idx=3, uv_layer=uv, smooth=True)
        # Flanking armored hangar prow fins + subtle violet sensor nodes
        for sgn in (-1.0, 1.0):
            p_fin0 = h_xf @ Vector((-dom_len * 0.48, sgn * dom_w * 0.62, 1.0))
            p_fin1 = h_xf @ Vector((-dom_len * 0.36, sgn * dom_w * 0.72, 16.0))
            add_beam_between(bm, p_fin0, p_fin1, 3.2, 5.5, 1.6, 3.2, mat_idx=0, uv_layer=uv)
            add_bevel_box(bm, h_xf @ Vector((-dom_len * 0.44, sgn * dom_w * 0.66, 12.5)),
                          (1.2, 1.2, 4.0), rot_z=ha, mat_idx=4, uv_layer=uv)

    # 6. Signature Sleek Curved-Tapered Ribbed Umbaran Control Needle Tower (Z=12m..206m, 48-seg!)
    #    Graceful organic hyperbolic needle silhouette with upper command swell & razor spire!
    tower_prof = []
    n_tz = 34
    for i in range(n_tz + 1):
        t = i / float(n_tz)
        z = 12.0 + t * 194.0
        # Sweeping concave flared base (R=26m) -> slender organic waist (R=10.5m) ->
        # sleek sculpted command pod swell at t=0.68 (R=14.0m) -> razor needle spire tip!
        base_flare = 15.5 * math.pow(max(0.0, 1.0 - t * 2.6), 2.2) if t < 0.385 else 0.0
        core_taper = 11.8 * math.pow(1.0 - t, 0.62) + 0.55
        pod_swell = 6.2 * math.exp(-((t - 0.69) / 0.085) ** 2)
        collar_ring = 1.6 * math.exp(-((t - 0.84) / 0.025) ** 2)
        r = base_flare + core_taper + pod_swell + collar_ring
        if i == n_tz:
            r = 0.25
        tower_prof.append((r, z))
    add_lathe(bm, tower_prof, 48, mat_idx=0, uv_layer=uv, u_tile=8.0, v_tile=8.0, cap_top=True, smooth=True)

    # Recessed glowing 360-degree cyan command observation slits around the upper command pod swell (Z=143..150m)
    for z_slit, r_slit in [(142.5, 13.7), (146.0, 14.35), (149.5, 13.5)]:
        add_lathe(bm, [(r_slit, z_slit - 0.65), (r_slit, z_slit + 0.65)], 48, mat_idx=3, uv_layer=uv, smooth=True)

    # 6 Sweeping Organic Curved Vertical Fin Buttresses springing from deck (R=44m) up to Z=138m!
    # PLUS 6 Recessed Glowing Vertical Cyan Energy Vents running cleanly up the needle faces!
    for fi in range(6):
        fa = fi * (math.tau / 6.0) + math.pi / 6.0
        fn = Vector((math.cos(fa), math.sin(fa), 0.0))
        ft = Vector((-math.sin(fa), math.cos(fa), 0.0))
        # Sculpted curved crescent-blade fin buttress (16 spline steps of tapered blade section!)
        fp0 = fn * 44.0 + Vector((0.0, 0.0, 10.5))
        fp1 = fn * 28.0 + Vector((0.0, 0.0, 48.0))
        fp2 = fn * 14.5 + Vector((0.0, 0.0, 96.0))
        fp3 = fn * 13.5 + Vector((0.0, 0.0, 138.0))
        fin_pts = [eval_cubic_bezier(fp0, fp1, fp2, fp3, k / 16.0) for k in range(17)]
        for k in range(16):
            tk = k / 16.0
            # Wide deep curved buttress blade anchored smoothly into tower core
            p_in0 = Vector((0.0, 0.0, fin_pts[k].z)) + fn * 7.0
            p_in1 = Vector((0.0, 0.0, fin_pts[k + 1].z)) + fn * 7.0
            p_mid0 = (fin_pts[k] + p_in0) * 0.5
            p_mid1 = (fin_pts[k + 1] + p_in1) * 0.5
            depth0 = (fin_pts[k] - p_in0).length
            depth1 = (fin_pts[k + 1] - p_in1).length
            w_fin = 2.8 * (1.0 - tk * 0.52)
            # Add beveled fin segment along buttress spine
            add_beam_between(bm, p_mid0, p_mid1, w_fin, depth0, w_fin * 0.94, depth1, mat_idx=0, uv_layer=uv)
        # Sleek curved metallic leading-edge spine tube along outer fin edge
        add_tube_along_path(bm, fin_pts, [1.55 * (1.0 - k / 22.0) for k in range(17)],
                            segs=8, mat_idx=0, uv_layer=uv, smooth=True, cap_end=True)

        # Glowing Vertical Cyan Energy Vent running between adjacent fin buttresses (Z=24m..176m!)
        va = fa + math.pi / 6.0
        vn = Vector((math.cos(va), math.sin(va), 0.0))
        vent_pts = []
        vent_rads = []
        for k in range(18):
            tv = 0.08 + (k / 17.0) * 0.78
            zv = 12.0 + tv * 194.0
            # Evaluate tower radius at tv
            bf = 15.5 * math.pow(max(0.0, 1.0 - tv * 2.6), 2.2) if tv < 0.385 else 0.0
            ct = 11.8 * math.pow(1.0 - tv, 0.62) + 0.55
            ps = 6.2 * math.exp(-((tv - 0.69) / 0.085) ** 2)
            cr = 1.6 * math.exp(-((tv - 0.84) / 0.025) ** 2)
            rv = bf + ct + ps + cr + 0.28
            vent_pts.append(vn * rv + Vector((0.0, 0.0, zv)))
            vent_rads.append(1.15 * (1.0 - tv * 0.42))
        add_tube_along_path(bm, vent_pts, vent_rads, segs=8, mat_idx=3, uv_layer=uv, smooth=True)
        # Dark metallic louver collar bands segmenting the glowing vertical energy vent!
        for lk in range(2, 16, 2):
            add_bevel_box(bm, vent_pts[lk], (2.6, 2.8, 1.2), rot_z=va, mat_idx=0, uv_layer=uv, bevel=0.10)

    # 7. Crowning Umbaran Sensor Halo & Crescent Fin Crown (Z=172..206m)
    # Glowing upper energy ring halo + 3 sweeping organic upper crescent sensor blades!
    add_lathe(bm, [(10.2, 174.2), (12.2, 175.2), (12.2, 176.8), (10.2, 177.8)], 36, mat_idx=0, uv_layer=uv, smooth=True)
    add_lathe(bm, [(12.35, 175.4), (12.35, 176.6)], 36, mat_idx=3, uv_layer=uv, smooth=True)
    for ci in range(3):
        ca_ang = ci * (math.tau / 3.0)
        cn = Vector((math.cos(ca_ang), math.sin(ca_ang), 0.0))
        add_beam_between(bm, cn * 5.2 + Vector((0.0, 0.0, 176.0)), cn * 11.5 + Vector((0.0, 0.0, 176.0)),
                         1.4, 1.6, mat_idx=0, uv_layer=uv)
        # Curved crescent sensor fin rising sharply alongside tower apex
        cp_pts = [
            eval_cubic_bezier(
                cn * 11.8 + Vector((0.0, 0.0, 166.0)),
                cn * 15.2 + Vector((0.0, 0.0, 178.0)),
                cn * 10.5 + Vector((0.0, 0.0, 192.0)),
                cn * 3.8 + Vector((0.0, 0.0, 202.0)),
                k / 10.0,
            )
            for k in range(11)
        ]
        add_tube_along_path(bm, cp_pts, [1.35 * (1.0 - k / 13.0) for k in range(11)],
                            segs=8, mat_idx=0, uv_layer=uv, smooth=True, cap_start=True, cap_end=True)
    # Razor cyan tip beacon crowning the needle spire at Z=206m
    add_lathe(bm, [(0.9, 204.2), (1.25, 205.6), (0.35, 207.2)], 16, mat_idx=3, uv_layer=uv, cap_top=True, smooth=True)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("UmbaraAirbaseMesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("UmbaraAirbase", mesh)
    for m in mats:
        obj.data.materials.append(m)
    bpy.context.collection.objects.link(obj)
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


def render_studio_preview(obj, out_png, cam_loc, target_loc, bg_col, bg_str,
                          key_col, key_eng, rim_col, rim_eng, fill_col, fill_eng,
                          ground_z=0.0, ground_col=None, ground_rgh=0.55, exposure=0.15):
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
    scene.view_settings.exposure = exposure

    studio_objs = []
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (*bg_col, 1.0)
        bg.inputs[1].default_value = bg_str

    if ground_col is not None:
        bpy.ops.mesh.primitive_plane_add(size=2400.0, location=(0.0, 0.0, ground_z))
        g_obj = bpy.context.active_object
        gmat = bpy.data.materials.new("PreviewGround")
        gmat.use_nodes = True
        gbsdf = gmat.node_tree.nodes.get("Principled BSDF")
        gbsdf.inputs["Base Color"].default_value = (*ground_col, 1.0)
        gbsdf.inputs["Roughness"].default_value = ground_rgh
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
    add_sun("RimSun", (36.0, -18.0, 144.0), rim_col, rim_eng)
    add_sun("FillSun", (68.0, -10.0, 62.0), fill_col, fill_eng)

    cam_d = bpy.data.cameras.new("PreviewCam")
    cam_d.lens = 36.0
    cam_d.clip_end = 8000.0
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
    imgs = generate_all_landmark_textures()

    # 1. Scarif Citadel Tower (Rogue One hero silhouette + huge angled parabolic dish!)
    citadel = build_scarif_citadel(imgs)
    report_and_export(citadel, os.path.join(ENV_DIR, "scarif_citadel.glb"))
    render_studio_preview(
        citadel,
        os.path.join(AUDIT_DIR, "scarif_citadel_hero.png"),
        cam_loc=(86.0, 118.0, 74.0),
        target_loc=(0.0, 2.0, 56.0),
        bg_col=(0.38, 0.64, 0.86), bg_str=1.05,
        key_col=(1.0, 0.96, 0.88), key_eng=4.6,
        rim_col=(0.68, 0.88, 1.0), rim_eng=2.2,
        fill_col=(0.76, 0.88, 0.96), fill_eng=1.4,
        ground_z=0.0, ground_col=(0.56, 0.54, 0.44), ground_rgh=0.82, exposure=0.05,
    )
    bpy.data.objects.remove(citadel, do_unlink=True)

    # 2. Kamino Tipoca City (smooth curved pods, fine window ribbons, slender spire, braced stilts!)
    tipoca = build_tipoca_city(imgs)
    report_and_export(tipoca, os.path.join(ENV_DIR, "tipoca_city.glb"))
    render_studio_preview(
        tipoca,
        os.path.join(AUDIT_DIR, "tipoca_city_hero.png"),
        cam_loc=(130.0, 165.0, 88.0),
        target_loc=(2.0, 4.0, 56.0),
        bg_col=(0.14, 0.22, 0.28), bg_str=1.2,
        key_col=(0.82, 0.92, 1.0), key_eng=4.2,
        rim_col=(0.50, 0.82, 1.0), rim_eng=3.0,
        fill_col=(0.34, 0.52, 0.64), fill_eng=1.8,
        ground_z=24.0, ground_col=(0.06, 0.14, 0.20), ground_rgh=0.14, exposure=0.20,
    )
    bpy.data.objects.remove(tipoca, do_unlink=True)

    # 3. Umbara Bioluminescent Flora (curved hooked tendrils, glowing magenta ribs & spore pods!)
    flora = build_umbara_flora(imgs)
    report_and_export(flora, os.path.join(ENV_DIR, "umbara_flora.glb"))
    render_studio_preview(
        flora,
        os.path.join(AUDIT_DIR, "umbara_flora_closeup.png"),
        cam_loc=(15.5, 19.5, 10.5),
        target_loc=(0.0, 0.0, 7.2),
        bg_col=(0.04, 0.055, 0.12), bg_str=0.85,
        key_col=(0.55, 0.72, 1.0), key_eng=2.6,
        rim_col=(0.95, 0.32, 0.90), rim_eng=2.8,
        fill_col=(0.24, 0.76, 1.0), fill_eng=1.6,
        ground_z=0.0, ground_col=(0.03, 0.04, 0.09), ground_rgh=0.65, exposure=0.22,
    )
    bpy.data.objects.remove(flora, do_unlink=True)

    # 4. Umbara Obsidian Basalt Shadow Spire
    spire = build_umbara_spire(imgs)
    report_and_export(spire, os.path.join(ENV_DIR, "umbara_spire.glb"))
    render_studio_preview(
        spire,
        os.path.join(AUDIT_DIR, "umbara_spire_closeup.png"),
        cam_loc=(86.0, 108.0, 56.0),
        target_loc=(4.0, -2.0, 44.0),
        bg_col=(0.05, 0.075, 0.16), bg_str=1.0,
        key_col=(0.64, 0.78, 1.0), key_eng=3.6,
        rim_col=(0.42, 0.68, 1.0), rim_eng=3.4,
        fill_col=(0.74, 0.36, 0.92), fill_eng=1.6,
        ground_z=0.0, ground_col=(0.035, 0.045, 0.095), ground_rgh=0.55, exposure=0.28,
    )
    bpy.data.objects.remove(spire, do_unlink=True)

    # 5. Umbara Capital Airbase (circular cyan runway arena, 4 curved dome hangars, curved needle tower!)
    airbase = build_umbara_airbase(imgs)
    report_and_export(airbase, os.path.join(ENV_DIR, "umbara_airbase.glb"))
    render_studio_preview(
        airbase,
        os.path.join(AUDIT_DIR, "umbara_airbase_hero.png"),
        cam_loc=(255.0, 315.0, 195.0),
        target_loc=(0.0, 0.0, 68.0),
        bg_col=(0.045, 0.070, 0.145), bg_str=1.05,
        key_col=(0.68, 0.84, 1.0), key_eng=3.8,
        rim_col=(0.24, 0.84, 1.0), rim_eng=3.2,
        fill_col=(0.56, 0.42, 0.92), fill_eng=1.8,
        ground_z=0.0, ground_col=(0.025, 0.038, 0.082), ground_rgh=0.60, exposure=0.25,
    )
    bpy.data.objects.remove(airbase, do_unlink=True)


if __name__ == "__main__":
    main()
