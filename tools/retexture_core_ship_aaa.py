import bpy
import bmesh
import math
import os
import tempfile
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# =============================================================================
# Film-Reference Episode II Lucrehulk Core Ship AAA PBR Retexture (v0.17.4)
#   Preserves 100% of existing assets/fotg/core_ship.glb geometry, pivot &
#   orientation while replacing the broken white graph-paper projection with
#   distortion-free Spherical/Box UV-mapped 2K Trade Federation hull armor PBR
#   (albedo, tangent normal, packed ORM, subtle bridge viewport emissive) and
#   1K weathered gunmetal PBR for landing claw struts & mechanical trusses.
#   Strictly 7-bit ASCII.
# =============================================================================

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CORE_GLB = os.path.join(REPO_ROOT, "assets", "fotg", "core_ship.glb")
IMP_ALB = os.path.join(REPO_ROOT, "assets", "textures", "imperial_hull_albedo.jpg")
IMP_NRM = os.path.join(REPO_ROOT, "assets", "textures", "imperial_hull_normal.jpg")
IMP_RGH = os.path.join(REPO_ROOT, "assets", "textures", "imperial_hull_roughness.jpg")
DS_ALB = os.path.join(REPO_ROOT, "assets", "textures", "deathstar_hull_albedo.jpg")
DS_RGH = os.path.join(REPO_ROOT, "assets", "textures", "deathstar_hull_roughness.jpg")
MICRO_ALB = os.path.join(REPO_ROOT, "assets", "textures", "micro_metal_albedo.jpg")

TMP_DIR = os.path.join(tempfile.gettempdir(), "core_ship_aaa_tex")
os.makedirs(TMP_DIR, exist_ok=True)


def _load_rgb(path, size):
    im = Image.open(path).convert("RGB").resize((size, size), Image.Resampling.LANCZOS)
    return np.asarray(im, dtype=np.float32) / 255.0


def _load_gray(path, size):
    im = Image.open(path).convert("L").resize((size, size), Image.Resampling.LANCZOS)
    return np.asarray(im, dtype=np.float32) / 255.0


def _tile_smooth(arr, period_px):
    # Seamless cosine cross-fade wrap
    h, w = arr.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    tx = np.clip(np.minimum(xx, w - 1 - xx) / float(period_px), 0.0, 1.0)
    ty = np.clip(np.minimum(yy, h - 1 - yy) / float(period_px), 0.0, 1.0)
    wx = 0.5 - 0.5 * np.cos(tx * np.pi)
    wy = 0.5 - 0.5 * np.cos(ty * np.pi)
    if arr.ndim == 3:
        w2 = (wx * wy)[:, :, None]
    else:
        w2 = wx * wy
    shifted = np.roll(np.roll(arr, h // 2, axis=0), w // 2, axis=1)
    return arr * w2 + shifted * (1.0 - w2)


def _fbm_tileable(size, seed=42, octaves=5):
    rng = np.random.default_rng(seed)
    acc = np.zeros((size, size), dtype=np.float32)
    amp = 0.5
    tot = 0.0
    freq = 4
    for _ in range(octaves):
        grid = rng.random((freq, freq), dtype=np.float32)
        im = Image.fromarray((grid * 255.0).astype(np.uint8), mode="L")
        up = np.asarray(im.resize((size, size), Image.Resampling.BICUBIC), dtype=np.float32) / 255.0
        acc += up * amp
        tot += amp
        amp *= 0.52
        freq = min(size, freq * 2)
    acc /= max(1e-6, tot)
    return acc


def _height_to_normal(h_map, strength=2.6):
    gx = np.roll(h_map, -1, axis=1) - np.roll(h_map, 1, axis=1)
    gy = np.roll(h_map, -1, axis=0) - np.roll(h_map, 1, axis=0)
    nx = -gx * strength
    ny = gy * strength
    nz = np.ones_like(h_map)
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    nrm = np.stack([nx * inv_l * 0.5 + 0.5, ny * inv_l * 0.5 + 0.5, nz * inv_l * 0.5 + 0.5], axis=-1)
    return np.clip(nrm * 255.0, 0, 255).astype(np.uint8)


def _blend_normals(n1_u8, n2_u8, w2=0.45):
    v1 = (n1_u8.astype(np.float32) / 255.0) * 2.0 - 1.0
    v2 = (n2_u8.astype(np.float32) / 255.0) * 2.0 - 1.0
    out = np.stack([v1[:, :, 0] + v2[:, :, 0] * w2, v1[:, :, 1] + v2[:, :, 1] * w2, v1[:, :, 2]], axis=-1)
    l = np.sqrt(np.sum(out * out, axis=-1, keepdims=True) + 1e-8)
    out = out / l
    return np.clip((out * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)


def _save_img(name, arr_u8, non_color=False, quality=88):
    path = os.path.join(TMP_DIR, name)
    mode = "L" if arr_u8.ndim == 2 else "RGB"
    Image.fromarray(arr_u8, mode=mode).save(path, format="JPEG", quality=quality, optimize=True)
    img = bpy.data.images.load(path, check_existing=False)
    img.name = name
    if non_color:
        img.colorspace_settings.name = "Non-Color"
    return img


def _make_sphere_hull_maps(size=2048):
    imp_a = _tile_smooth(_load_rgb(IMP_ALB, size), 96)
    ds_a = _tile_smooth(_load_rgb(DS_ALB, size), 96)
    imp_r = _tile_smooth(_load_gray(IMP_RGH, size), 96)
    ds_r = _tile_smooth(_load_gray(DS_RGH, size), 96)
    imp_n = np.asarray(Image.open(IMP_NRM).convert("RGB").resize((size, size), Image.Resampling.LANCZOS), dtype=np.uint8)

    # Combine panel detail with warm Trade Federation tan-grey armor palette
    base_luma = (imp_a.mean(axis=2) * 0.58 + ds_a.mean(axis=2) * 0.42)
    base_luma = np.clip((base_luma - 0.35) * 1.15 + 0.56, 0.20, 0.88)

    grime = _fbm_tileable(size, seed=17, octaves=5)
    streak = _fbm_tileable(size, seed=31, octaves=4)
    panel_rng = np.random.default_rng(2002)

    # Trade Federation weathered tan-grey plating colors
    tan_light = np.array([0.62, 0.59, 0.53], dtype=np.float32)
    tan_mid = np.array([0.48, 0.46, 0.42], dtype=np.float32)
    tan_dark = np.array([0.28, 0.27, 0.26], dtype=np.float32)
    trench_col = np.array([0.11, 0.12, 0.13], dtype=np.float32)

    # Latitude (v) & Longitude (u) paneling grid + height map
    h_map = np.full((size, size), 0.56, dtype=np.float32)
    ao_map = np.full((size, size), 0.96, dtype=np.float32)
    alb = np.zeros((size, size, 3), dtype=np.float32)
    alb[:, :] = tan_mid

    # Per-panel tonal variation across latitude x longitude plates
    n_lat = 16
    n_lon = 32
    panel_tint = panel_rng.uniform(-0.075, 0.075, (n_lat, n_lon))
    panel_elev = panel_rng.uniform(-0.06, 0.08, (n_lat, n_lon))
    yy, xx = np.mgrid[0:size, 0:size]
    u = xx.astype(np.float32) / float(size)
    v = yy.astype(np.float32) / float(size)

    lat_idx = np.clip((v * n_lat).astype(np.int32), 0, n_lat - 1)
    lon_idx = np.clip((u * n_lon).astype(np.int32), 0, n_lon - 1)
    pt = panel_tint[lat_idx, lon_idx]
    pe = panel_elev[lat_idx, lon_idx]

    h_map += pe * 0.65 + (base_luma - 0.55) * 0.28

    # Subtle blue-grey / rust-tan plating variation
    tint_mix = np.clip(0.5 + pt * 6.0 + (base_luma - 0.55) * 0.8, 0.0, 1.0)[:, :, None]
    alb = tan_mid[None, None, :] * (1.0 - tint_mix) + tan_light[None, None, :] * tint_mix
    alb = alb * (0.78 + 0.36 * base_luma[:, :, None])
    # Subtle grime weathering concentrated near panel seams & poles
    grime_f = np.clip((grime - 0.36) * 1.4, 0.0, 0.42)[:, :, None]
    alb = alb * (1.0 - grime_f * 0.46) + tan_dark[None, None, :] * (grime_f * 0.46)

    # Crisp Trade Federation latitude & longitude armor ribs + recessed seams
    lat_f = (v * n_lat) % 1.0
    lon_f = (u * n_lon) % 1.0
    lat_seam = (lat_f < 0.032) | (lat_f > 0.968)
    lon_seam = (lon_f < 0.024) | (lon_f > 0.976)
    major_lat = (np.abs(v - 0.25) < 0.008) | (np.abs(v - 0.75) < 0.008) | (np.abs(v - 0.375) < 0.006) | (np.abs(v - 0.625) < 0.006)
    major_lon = ((u * 8.0) % 1.0 < 0.018) | ((u * 8.0) % 1.0 > 0.982)

    seam_mask = lat_seam | lon_seam
    alb[seam_mask] *= 0.48
    h_map[seam_mask] -= 0.28
    ao_map[seam_mask] *= 0.54

    rib_mask = major_lat | major_lon
    alb[rib_mask] = alb[rib_mask] * 0.80 + tan_dark * 0.20
    h_map[rib_mask] += 0.22
    ao_map[rib_mask] *= 0.86

    # Recessed equatorial docking/sensor trench band (v in [0.458, 0.542])
    eq_outer = np.abs(v - 0.5) < 0.044
    eq_inner = np.abs(v - 0.5) < 0.028
    eq_lip = eq_outer & (~eq_inner)
    alb[eq_lip] = tan_dark * 1.10
    h_map[eq_lip] -= 0.14
    ao_map[eq_lip] *= 0.62

    # Fine vertical docking ribs inside the dark equatorial trench
    tr_rib = eq_inner & (((u * 128.0) % 1.0) < 0.30)
    alb[eq_inner] = trench_col * (0.75 + 0.55 * streak[eq_inner, None])
    alb[tr_rib] = tan_dark * 0.88
    h_map[eq_inner] -= 0.42
    h_map[tr_rib] += 0.20
    ao_map[eq_inner] *= 0.38
    ao_map[tr_rib] = 0.72

    # Subtle polar sensor cap detailing
    polar = (v < 0.09) | (v > 0.91)
    alb[polar] = alb[polar] * 0.68 + tan_dark * 0.32
    ao_map[polar] *= 0.76

    # Fine micro-greeble lines & scattered window lights inside equatorial trench
    emi = np.zeros((size, size, 3), dtype=np.float32)
    win_rng = np.random.default_rng(7701)
    win_grid_u = (u * 256.0).astype(np.int32)
    win_grid_v = (v * 256.0).astype(np.int32)
    win_hash = win_rng.random((256, 256), dtype=np.float32)[np.clip(win_grid_v, 0, 255), np.clip(win_grid_u, 0, 255)]
    win_on = eq_inner & (~tr_rib) & (np.abs(v - 0.5) < 0.018) & (win_hash > 0.925)
    emi[win_on] = np.array([1.0, 0.82, 0.46], dtype=np.float32)
    alb[win_on] = np.array([0.92, 0.84, 0.64], dtype=np.float32)

    # Also crisp subtle light rows just below/above the major latitude ribs
    hi_band = (np.abs(v - 0.355) < 0.005) | (np.abs(v - 0.645) < 0.005)
    hi_win = hi_band & (win_hash > 0.945)
    emi[hi_win] = np.array([0.95, 0.80, 0.50], dtype=np.float32)

    # Compute realistic Trade Federation armored hull ORM (AO, Roughness, Metallic)
    rough = np.clip(0.50 + (imp_r * 0.5 + ds_r * 0.5 - 0.5) * 0.24 + grime * 0.14 - pt * 0.18, 0.44, 0.82)
    rough[eq_inner] = 0.78
    rough[seam_mask] = 0.84
    metal = np.clip(0.32 + (base_luma - 0.52) * 0.24 + pe * 0.4, 0.18, 0.52)
    metal[eq_inner] = 0.22
    metal[seam_mask] = 0.16

    orm = np.stack([
        np.clip(ao_map * 255.0, 0, 255).astype(np.uint8),
        np.clip(rough * 255.0, 0, 255).astype(np.uint8),
        np.clip(metal * 255.0, 0, 255).astype(np.uint8),
    ], axis=-1)

    n_proc = _height_to_normal(h_map, strength=3.4)
    n_final = _blend_normals(n_proc, imp_n, w2=0.35)
    alb_u8 = np.clip(alb * 255.0, 0, 255).astype(np.uint8)
    emi_u8 = np.clip(emi * 255.0, 0, 255).astype(np.uint8)
    return alb_u8, n_final, orm, emi_u8


def _make_panel_plating_maps(size=1024):
    # Seamless box-projected Trade Federation armor plating (NO equatorial stripe)
    imp_a = _tile_smooth(_load_rgb(IMP_ALB, size), 64)
    ds_a = _tile_smooth(_load_rgb(DS_ALB, size), 64)
    imp_r = _tile_smooth(_load_gray(IMP_RGH, size), 64)
    imp_n = np.asarray(Image.open(IMP_NRM).convert("RGB").resize((size, size), Image.Resampling.LANCZOS), dtype=np.uint8)

    luma = np.clip((imp_a.mean(axis=2) * 0.55 + ds_a.mean(axis=2) * 0.45 - 0.35) * 1.15 + 0.55, 0.22, 0.86)
    grime = _fbm_tileable(size, seed=91, octaves=5)
    tan_light = np.array([0.60, 0.57, 0.51], dtype=np.float32)
    tan_mid = np.array([0.46, 0.44, 0.40], dtype=np.float32)
    tan_dark = np.array([0.26, 0.25, 0.24], dtype=np.float32)

    yy, xx = np.mgrid[0:size, 0:size]
    u = xx.astype(np.float32) / float(size)
    v = yy.astype(np.float32) / float(size)
    rng = np.random.default_rng(404)
    n_p = 12
    pt = rng.uniform(-0.07, 0.07, (n_p, n_p))
    pi = np.clip((v * n_p).astype(np.int32), 0, n_p - 1)
    pj = np.clip((u * n_p).astype(np.int32), 0, n_p - 1)
    tv = pt[pi, pj]
    tmix = np.clip(0.5 + tv * 5.0 + (luma - 0.55) * 0.7, 0.0, 1.0)[:, :, None]
    alb = tan_mid[None, None, :] * (1.0 - tmix) + tan_light[None, None, :] * tmix
    alb = alb * (0.78 + 0.36 * luma[:, :, None])
    gf = np.clip((grime - 0.38) * 1.3, 0.0, 0.38)[:, :, None]
    alb = alb * (1.0 - gf * 0.44) + tan_dark[None, None, :] * (gf * 0.44)

    seam = ((u * n_p) % 1.0 < 0.03) | ((u * n_p) % 1.0 > 0.97) | ((v * n_p) % 1.0 < 0.03) | ((v * n_p) % 1.0 > 0.97)
    h_map = 0.55 + (luma - 0.55) * 0.3 + tv * 0.6
    ao = np.full((size, size), 0.95, dtype=np.float32)
    alb[seam] *= 0.50
    h_map[seam] -= 0.25
    ao[seam] *= 0.58

    rough = np.clip(0.52 + (imp_r - 0.5) * 0.22 + grime * 0.14, 0.46, 0.80)
    rough[seam] = 0.84
    metal = np.clip(0.32 + (luma - 0.52) * 0.22, 0.18, 0.48)
    orm = np.stack([
        np.clip(ao * 255.0, 0, 255).astype(np.uint8),
        np.clip(rough * 255.0, 0, 255).astype(np.uint8),
        np.clip(metal * 255.0, 0, 255).astype(np.uint8),
    ], axis=-1)
    n_final = _blend_normals(_height_to_normal(h_map, 3.0), imp_n, 0.35)
    return np.clip(alb * 255.0, 0, 255).astype(np.uint8), n_final, orm


def _make_gunmetal_maps(size=1024):
    mic = _tile_smooth(_load_rgb(MICRO_ALB, size), 64).mean(axis=2)
    grime = _fbm_tileable(size, seed=123, octaves=4)
    luma = np.clip(0.16 + (mic - 0.5) * 0.18 + (grime - 0.5) * 0.10, 0.08, 0.34)
    alb = np.stack([luma * 0.94, luma * 0.96, luma * 1.04], axis=-1)
    rough = np.clip(0.54 + grime * 0.22 - (mic - 0.5) * 0.16, 0.40, 0.78)
    metal = np.clip(0.62 - grime * 0.18, 0.38, 0.74)
    ao = np.clip(0.88 - grime * 0.16, 0.62, 1.0)
    orm = np.stack([
        (ao * 255.0).astype(np.uint8),
        (rough * 255.0).astype(np.uint8),
        (metal * 255.0).astype(np.uint8),
    ], axis=-1)
    nrm = _height_to_normal(mic * 0.6 + grime * 0.4, strength=2.2)
    return np.clip(alb * 255.0, 0, 255).astype(np.uint8), nrm, orm


def _build_pbr_mat(name, alb_img, nrm_img, orm_img, emi_img=None, emit_str=0.0, norm_scale=1.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    ta = nt.nodes.new("ShaderNodeTexImage")
    ta.image = alb_img
    nt.links.new(ta.outputs["Color"], bsdf.inputs["Base Color"])

    to = nt.nodes.new("ShaderNodeTexImage")
    to.image = orm_img
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(to.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    tn = nt.nodes.new("ShaderNodeTexImage")
    tn.image = nrm_img
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nm.inputs["Strength"].default_value = norm_scale
    nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    if emi_img is not None and emit_str > 0.0:
        te = nt.nodes.new("ShaderNodeTexImage")
        te.image = emi_img
        nt.links.new(te.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emit_str
    return mat


def _box_uv(p, n, scale):
    ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
    if az >= ax and az >= ay:
        return (p.x * scale, p.y * scale)
    elif ax >= ay:
        return (p.y * scale, p.z * scale)
    return (p.x * scale, p.z * scale)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=CORE_GLB)
    obj = next((o for o in bpy.context.scene.objects if o.type == "MESH"), None)
    if obj is None:
        raise RuntimeError("No mesh found in core_ship.glb")

    print("Generating Trade Federation Core Ship PBR maps...")
    sp_alb_u8, sp_nrm_u8, sp_orm_u8, sp_emi_u8 = _make_sphere_hull_maps(2048)
    pl_alb_u8, pl_nrm_u8, pl_orm_u8 = _make_panel_plating_maps(1024)
    gm_alb_u8, gm_nrm_u8, gm_orm_u8 = _make_gunmetal_maps(1024)

    sp_alb = _save_img("core_tf_sphere_bc.jpg", sp_alb_u8, False, 86)
    sp_nrm = _save_img("core_tf_sphere_n.jpg", sp_nrm_u8, True, 85)
    sp_orm = _save_img("core_tf_sphere_orm.jpg", sp_orm_u8, True, 84)
    sp_emi = _save_img("core_tf_sphere_emi.jpg", sp_emi_u8, False, 82)

    pl_alb = _save_img("core_tf_panel_bc.jpg", pl_alb_u8, False, 86)
    pl_nrm = _save_img("core_tf_panel_n.jpg", pl_nrm_u8, True, 85)
    pl_orm = _save_img("core_tf_panel_orm.jpg", pl_orm_u8, True, 84)

    gm_alb = _save_img("core_tf_gunmetal_bc.jpg", gm_alb_u8, False, 85)
    gm_nrm = _save_img("core_tf_gunmetal_n.jpg", gm_nrm_u8, True, 84)
    gm_orm = _save_img("core_tf_gunmetal_orm.jpg", gm_orm_u8, True, 84)

    # Identify original material indices
    old_mats = list(obj.data.materials)
    hull_mat_idxs = set()
    metal_mat_idxs = set()
    for i, m in enumerate(old_mats):
        if m and m.name.startswith("Material.001"):
            metal_mat_idxs.add(i)
        else:
            hull_mat_idxs.add(i)

    # Create 3 clean materials: [0] Sphere Armor, [1] Bridge/Dish/Leg Armor, [2] Gunmetal Struts
    mat_sphere = _build_pbr_mat("CoreShip_Sphere_TF", sp_alb, sp_nrm, sp_orm, sp_emi, 1.4, 1.05)
    mat_panel = _build_pbr_mat("CoreShip_Panel_TF", pl_alb, pl_nrm, pl_orm, None, 0.0, 1.0)
    mat_metal = _build_pbr_mat("CoreShip_Struts_GM", gm_alb, gm_nrm, gm_orm, None, 0.0, 0.95)

    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    # Estimate central sphere center & radius robustly from hull vertices (median radius in middle Z band)
    M = obj.matrix_world
    Mi = M.inverted()
    hull_world = []
    for f in bm.faces:
        if f.material_index in hull_mat_idxs:
            c = M @ f.calc_center_median()
            hull_world.append(c)

    # Bounding box of mesh in world space (Blender Z is UP!)
    xs = [p.x for p in hull_world]
    ys = [p.y for p in hull_world]
    zs = [p.z for p in hull_world]
    cx = (min(xs) + max(xs)) * 0.5
    cy = (min(ys) + max(ys)) * 0.5
    # Core sphere sits slightly below full bbox midpoint because of the tall bridge tower (+Z)
    z_min, z_max = min(zs), max(zs)
    h_tot = z_max - z_min
    # Use iterative center from lower 72% of hull verts
    mid_verts = [p for p in hull_world if p.z < z_min + h_tot * 0.68]
    sx = [p.x for p in mid_verts]
    sy = [p.y for p in mid_verts]
    sz = [p.z for p in mid_verts]
    cx = (min(sx) + max(sx)) * 0.5
    cy = (min(sy) + max(sy)) * 0.5
    cz = (min(sz) + max(sz)) * 0.5
    dists = sorted([(p - type(p)((cx, cy, cz))).length for p in mid_verts])
    r_sph = dists[int(len(dists) * 0.55)]
    print(f"Detected core sphere center=({cx:.3f},{cy:.3f},{cz:.3f}) r_sph={r_sph:.3f} h_tot={h_tot:.3f}")

    # Assign clean UV layer and per-face materials (sphere vs bridge/dish/legs vs struts)
    uv_layer = bm.loops.layers.uv.active
    if uv_layer is None:
        uv_layer = bm.loops.layers.uv.new("UVMap")

    panel_scale = 1.0 / max(0.05, r_sph * 0.95)
    sph_faces = 0
    pnl_faces = 0
    met_faces = 0
    for f in bm.faces:
        orig_mi = f.material_index
        cw = M @ f.calc_center_median()
        rel = cw - type(cw)((cx, cy, cz))
        dist = rel.length
        if orig_mi in metal_mat_idxs:
            f.material_index = 2
            met_faces += 1
            n_w = (M.to_3x3() @ f.normal).normalized()
            for l in f.loops:
                pw = M @ l.vert.co
                l[uv_layer].uv = _box_uv(pw, n_w, panel_scale * 1.45)
        elif abs(dist - r_sph) <= r_sph * 0.14 and rel.z < r_sph * 0.96 and rel.z > -r_sph * 0.96:
            # Main spherical Trade Federation core hull -> clean spherical UV (avoiding atan2 seam wrap per face!)
            f.material_index = 0
            sph_faces += 1
            raw_us = []
            raw_vs = []
            for l in f.loops:
                rp = (M @ l.vert.co) - type(cw)((cx, cy, cz))
                rl = max(1e-5, rp.length)
                u_val = (math.atan2(rp.y, rp.x) + math.pi) / (2.0 * math.pi)
                v_val = math.acos(max(-1.0, min(1.0, rp.z / rl))) / math.pi
                raw_us.append(u_val)
                raw_vs.append(v_val)
            # Fix date-line wrap discontinuity so no triangle streaks across the entire texture
            if max(raw_us) - min(raw_us) > 0.5:
                raw_us = [uu + 1.0 if uu < 0.5 else uu for uu in raw_us]
            for l, uu, vv in zip(f.loops, raw_us, raw_vs):
                l[uv_layer].uv = (uu, vv)
        else:
            # Bridge tower, radar dish, outer leg fins -> clean distortion-free box-projected plating!
            f.material_index = 1
            pnl_faces += 1
            n_w = (M.to_3x3() @ f.normal).normalized()
            for l in f.loops:
                pw = M @ l.vert.co
                l[uv_layer].uv = _box_uv(pw, n_w, panel_scale)

    bm.to_mesh(me)
    bm.free()
    me.materials.clear()
    me.materials.append(mat_sphere)
    me.materials.append(mat_panel)
    me.materials.append(mat_metal)
    me.update()
    print(f"Assigned faces: sphere={sph_faces} panel={pnl_faces} gunmetal={met_faces}")

    bpy.ops.export_scene.gltf(
        filepath=CORE_GLB,
        export_format="GLB",
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_jpeg_quality=88,
        export_apply=False,
    )
    print(f"Exported {CORE_GLB} ({os.path.getsize(CORE_GLB)/1024.0:.1f} KB)")


if __name__ == "__main__":
    main()
