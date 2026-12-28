import bpy
import bmesh
import math
import mathutils
import os
import tempfile
import numpy as np
from PIL import Image

# =============================================================================
# Film-Reference Death Star I Globe Renderer (Omega Squadrons v0.16.3)
#   Outputs: assets/planets/death_star_1_globe.png (2048x2048 RGBA)
#   Reference: Rogue One Scarif Surface Death Star I rising over cloud deck
#   Features:
#     - True 3D sculpted 360x192 sphere with smooth circular dish opening
#       (zero sawtooth overlap!), precision narrow recessed equatorial trench,
#       and subtle concentric latitude bevel channels
#     - Dedicated 180-segment polar-topology deeply recessed concave superlaser
#       dish with smooth satin terraced rings, hairline convergence seams, and
#       subtle central focal emitter ring
#     - High-resolution 4096x2048 film-matched matte-satin brushed titanium
#       steel plating atlas (refined Rogue One meridional sector bands, fine
#       cityblock greebles, calibrated subtle normal relief)
#     - Cycles OPTIX raytraced grazing upper-left sunlight casting true smooth
#       self-shadow across the concave dish and soft rolloff into dark right half
#   Strictly 7-bit ASCII.
# =============================================================================

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT_PNG = os.path.join(REPO_ROOT, "assets", "planets", "death_star_1_globe.png")
DS_HULL_ALB = os.path.join(REPO_ROOT, "assets", "textures", "deathstar_hull_albedo.jpg")
DS_HULL_RGH = os.path.join(REPO_ROOT, "assets", "textures", "deathstar_hull_roughness.jpg")

TMP_DIR = os.path.join(tempfile.gettempdir(), "godot_squadrons_ds1_v0163_v2")
os.makedirs(TMP_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_PNG), exist_ok=True)

# Canonical Death Star I geometry & Rogue One Scarif orientation:
#   Equatorial trench at latitude 0 deg (narrow precision trench slot).
#   Superlaser dish in northern hemisphere at lat=+23.5 deg, lon=-33 deg
#   (clean armor plating belt separating dish rim from equatorial trench!).
#   Tilted forward (+22.5 deg X) and clockwise roll (-13 deg Z) so:
#     - North pole concentric rings & sweeping meridional bands crown the upper dome
#     - Concave superlaser dish sits prominently in mid-left / lower-left
#     - Precision equatorial trench sweeps cleanly underneath the dish
DISH_LAT_DEG = 23.5
DISH_LON_DEG = -33.0
DISH_ANG_RAD = 0.275
TRENCH_HALF_LAT = 0.0095
TRENCH_DEPTH = 0.026

SPHERE_PITCH_X_DEG = 22.5
SPHERE_ROLL_Z_DEG = -13.0
SPHERE_YAW_Y_DEG = 0.0


def _sph_to_xyz(lat, lon):
    cl = math.cos(lat)
    return mathutils.Vector((cl * math.sin(lon), math.sin(lat), cl * math.cos(lon)))


DISH_DIR_LOCAL = _sph_to_xyz(math.radians(DISH_LAT_DEG), math.radians(DISH_LON_DEG)).normalized()


def _load_clean_tile(path, size=512, gray=False):
    if not os.path.exists(path):
        return None
    im = Image.open(path).convert("L" if gray else "RGB")
    w, h = im.size
    crop = im.crop((0, 0, int(w * 0.45), int(h * 0.45))).resize((size, size), Image.Resampling.LANCZOS)
    return np.asarray(crop, dtype=np.float32) / 255.0


def _tile_seamless(tile, out_h, out_w, rep_y, rep_x):
    t_x = np.concatenate([tile, tile[:, ::-1]], axis=1)
    t_xy = np.concatenate([t_x, t_x[::-1, :]], axis=0)
    sy = max(1, int(round(out_h / float(rep_y))))
    sx = max(1, int(round(out_w / float(rep_x))))
    pil = Image.fromarray(np.clip(t_xy * 255.0, 0, 255).astype(np.uint8), mode="L")
    pil = pil.resize((sx * 2, sy * 2), Image.Resampling.LANCZOS)
    sub = np.asarray(pil, dtype=np.float32) / 255.0
    tiled = np.tile(sub, (out_h // sub.shape[0] + 2, out_w // sub.shape[1] + 2))
    return tiled[:out_h, :out_w]


def _height_to_normal_u8(h_map, strength=1.8):
    gx = np.roll(h_map, -1, axis=1) - np.roll(h_map, 1, axis=1)
    gy = np.roll(h_map, -1, axis=0) - np.roll(h_map, 1, axis=0)
    nx = -gx * strength
    ny = gy * strength
    nz = np.ones_like(h_map)
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    nrm = np.stack([nx * inv_l * 0.5 + 0.5, ny * inv_l * 0.5 + 0.5, nz * inv_l * 0.5 + 0.5], axis=-1)
    return np.clip(nrm * 255.0, 0, 255).astype(np.uint8)


def _save_img(name, arr_u8, non_color=False):
    path = os.path.join(TMP_DIR, name)
    mode = "L" if arr_u8.ndim == 2 else "RGB"
    Image.fromarray(arr_u8, mode=mode).save(path, format="PNG")
    img = bpy.data.images.load(path, check_existing=False)
    img.name = name
    if non_color:
        img.colorspace_settings.name = "Non-Color"
    return img


def generate_ds1_hull_textures():
    """
    Synthesizes refined 4096x2048 film-accurate Death Star I steel armor plating:
      - Subtle Rogue One / ANH pale-silver & steel-grey meridional wedge strips
      - Clean concentric latitude zone belts with fine dark hairline grooves
      - Delicate sub-kilometer cityblock greebles & micro-panel weathering
      - Precision dark recessed equatorial trench with fine bay detailing
    """
    W, H = 4096, 2048
    rng = np.random.default_rng(19770525)

    u = np.linspace(0.0, 1.0, W, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, H, endpoint=False, dtype=np.float32)
    lat = (0.5 - v) * math.pi

    # Refined satin brushed titanium steel base (bright, clean, NOT dark/crusty)
    albedo = np.full((H, W), 0.64, dtype=np.float32)
    height = np.full((H, W), 0.50, dtype=np.float32)
    rough = np.full((H, W), 0.56, dtype=np.float32)

    # 1. Macro Latitude Zone Bands + Long Sweeping Meridional Armor Strips
    #    (Rogue One shows long vertical/meridional bands sweeping from upper dome!)
    band_edges_deg = [
        -90.0, -80.0, -70.0, -59.0, -48.0, -37.0, -26.0, -16.0, -7.5, -0.6,
        0.6, 7.5, 16.0, 26.0, 37.0, 48.0, 59.0, 70.0, 80.0, 90.0,
    ]
    for bi in range(len(band_edges_deg) - 1):
        lat0 = math.radians(band_edges_deg[bi])
        lat1 = math.radians(band_edges_deg[bi + 1])
        lat_mid = 0.5 * (lat0 + lat1)
        rows = np.where((lat >= lat0) & (lat < lat1))[0]
        if rows.size == 0:
            continue

        cos_l = max(0.24, math.cos(lat_mid))
        # Fine elongated meridional sector strips matching Rogue One visual scale
        n_macro = max(24, int(round(96 * cos_l)))
        n_meso = max(64, int(round(310 * cos_l)))

        band_base = 0.63 + float(rng.uniform(-0.025, 0.030))
        # Subtle refined panel-to-panel tonal shift (NO checkerboard contrast!)
        macro_tones = rng.normal(0.0, 0.036, size=n_macro).astype(np.float32)
        # Occasional signature darker gunmetal structural sector strips (like Rogue One upper-left!)
        n_dark = max(3, n_macro // 7)
        dark_idx = rng.choice(n_macro, size=n_dark, replace=False)
        macro_tones[dark_idx] -= rng.uniform(0.06, 0.125, size=n_dark).astype(np.float32)
        n_bright = max(3, n_macro // 7)
        bright_idx = rng.choice(n_macro, size=n_bright, replace=False)
        macro_tones[bright_idx] += rng.uniform(0.035, 0.075, size=n_bright).astype(np.float32)

        macro_h = rng.uniform(-0.045, 0.055, size=n_macro).astype(np.float32)
        macro_r = rng.uniform(-0.06, 0.07, size=n_macro).astype(np.float32)

        phase = float(rng.uniform(0.0, 1.0))
        u_shift = (u + phase) % 1.0
        idx_macro = np.floor(u_shift * n_macro).astype(np.int32) % n_macro
        frac_macro = (u_shift * n_macro) - np.floor(u_shift * n_macro)
        seam_macro = (frac_macro < 0.018) | (frac_macro > 0.982)

        # Long unbroken meridional strips with only 1-3 subtle sub-rows per latitude belt
        n_sub_rows = max(1, min(3, int(round((band_edges_deg[bi + 1] - band_edges_deg[bi]) / 4.5))))
        sub_row_splits = np.linspace(0, rows.size, n_sub_rows + 1, dtype=np.int32)

        for sri in range(n_sub_rows):
            r_slice = rows[sub_row_splits[sri]:sub_row_splits[sri + 1]]
            if r_slice.size == 0:
                continue
            meso_tones = rng.normal(0.0, 0.022, size=n_meso).astype(np.float32)
            meso_h = rng.uniform(-0.045, 0.055, size=n_meso).astype(np.float32)
            phase_m = float(rng.uniform(0.0, 1.0))
            u_m = (u + phase_m) % 1.0
            idx_m = np.floor(u_m * n_meso).astype(np.int32) % n_meso
            frac_m = (u_m * n_meso) - np.floor(u_m * n_meso)
            seam_m = (frac_m < 0.032) | (frac_m > 0.968)

            row_alb = band_base + macro_tones[idx_macro] + meso_tones[idx_m]
            row_alb = np.where(seam_macro, row_alb * 0.80, row_alb)
            row_alb = np.where(seam_m, row_alb * 0.91, row_alb)

            row_h = 0.50 + macro_h[idx_macro] + meso_h[idx_m]
            row_h = np.where(seam_macro, row_h - 0.10, row_h)
            row_h = np.where(seam_m, row_h - 0.045, row_h)

            row_r = 0.55 + macro_r[idx_macro] + (0.06 * seam_macro.astype(np.float32))

            albedo[r_slice, :] = row_alb[None, :]
            height[r_slice, :] = row_h[None, :]
            rough[r_slice, :] = row_r[None, :]

            if r_slice.size >= 3 and sri > 0:
                albedo[r_slice[0], :] *= 0.90
                height[r_slice[0], :] -= 0.05

        # Crisp concentric latitude hairline groove between major zones
        if rows.size >= 4:
            albedo[rows[0], :] *= 0.76
            height[rows[0], :] -= 0.14
            rough[rows[0], :] += 0.10

    # 2. Delicate fine architectural cityblock micro-plating (refined scale, subtle contrast)
    for gy_n, gx_n, amp_h, amp_a in [
        (220, 440, 0.038, 0.020),
        (440, 880, 0.028, 0.014),
    ]:
        cell_vals = rng.uniform(-1.0, 1.0, size=(gy_n, gx_n)).astype(np.float32)
        pil_c = Image.fromarray(np.clip((cell_vals * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8), mode="L")
        up = (np.asarray(pil_c.resize((W, H), Image.Resampling.NEAREST), dtype=np.float32) / 255.0) * 2.0 - 1.0
        edge_x = np.abs(np.roll(up, -1, axis=1) - up) > 0.25
        edge_y = np.abs(np.roll(up, -1, axis=0) - up) > 0.25
        edge = edge_x | edge_y
        height += up * amp_h - edge.astype(np.float32) * (amp_h * 0.70)
        albedo += up * amp_a - edge.astype(np.float32) * (amp_a * 0.95)
        rough += (-up * 0.03) + edge.astype(np.float32) * 0.04

    # 3. Blend subtle real Death Star PBR micro-greeble texture (no visible tiling!)
    hull_alb_tile = _load_clean_tile(DS_HULL_ALB, size=512, gray=True)
    hull_rgh_tile = _load_clean_tile(DS_HULL_RGH, size=512, gray=True)
    if hull_alb_tile is not None:
        micro_tex = _tile_seamless(hull_alb_tile, H, W, rep_y=16, rep_x=32)
        micro_delta = micro_tex - float(np.mean(micro_tex))
        albedo += micro_delta * 0.19
        height += micro_delta * 0.14
    if hull_rgh_tile is not None:
        micro_r = _tile_seamless(hull_rgh_tile, H, W, rep_y=16, rep_x=32)
        rough = rough * 0.78 + micro_r * 0.22

    # 4. Precision narrow dark Equatorial Trench cavity + ultra-fine bay structure
    abs_lat = np.abs(lat)[:, None]
    trench_in = np.clip(1.0 - (abs_lat - TRENCH_HALF_LAT * 0.68) / (TRENCH_HALF_LAT * 0.42), 0.0, 1.0)
    rib_wave = (np.sin(u[None, :] * 2.0 * math.pi * 240.0) * 0.5 + 0.5)
    trench_alb = 0.05 + 0.055 * rib_wave
    albedo = albedo * (1.0 - trench_in) + trench_alb * trench_in
    height = height * (1.0 - trench_in) + (0.06 + 0.10 * rib_wave) * trench_in
    rough = rough * (1.0 - trench_in) + 0.74 * trench_in

    lip_band = np.exp(-np.power((abs_lat - TRENCH_HALF_LAT * 1.24) / 0.0032, 2.0))
    albedo *= (1.0 - 0.12 * lip_band)

    # 5. Cool Imperial satin titanium-steel palette
    albedo = np.clip(albedo, 0.05, 0.90)
    r_ch = albedo * 0.96
    g_ch = albedo * 0.99
    b_ch = np.clip(albedo * 1.045, 0.0, 1.0)
    alb_rgb = np.stack([r_ch, g_ch, b_ch], axis=-1)

    alb_u8 = np.clip(alb_rgb * 255.0, 0, 255).astype(np.uint8)
    rgh_u8 = np.clip(rough * 255.0, 95, 225).astype(np.uint8)
    nrm_u8 = _height_to_normal_u8(np.clip(height, 0.0, 1.0), strength=1.85)

    return (
        _save_img("ds1_hull_albedo.png", alb_u8, non_color=False),
        _save_img("ds1_hull_rough.png", rgh_u8, non_color=True),
        _save_img("ds1_hull_normal.png", nrm_u8, non_color=True),
    )


def generate_ds1_dish_textures():
    """
    Synthesizes a refined 2048x2048 polar PBR texture set for the concave
    superlaser dish matching Rogue One & ROTJ clean satin architectural steel:
    subtle concentric terraced rings, hairline radial panel joints, and a
    delicate understated central emitter ring (zero cartoonish black spokes!).
    """
    S = 2048
    rng = np.random.default_rng(19771983)
    y_i, x_i = np.mgrid[0:S, 0:S].astype(np.float32)
    nx = (x_i / float(S - 1)) * 2.0 - 1.0
    ny = (y_i / float(S - 1)) * 2.0 - 1.0
    r = np.sqrt(nx * nx + ny * ny)
    phi = np.arctan2(ny, nx)
    phi_u = (phi + math.pi) / (2.0 * math.pi)

    albedo = np.full((S, S), 0.62, dtype=np.float32)
    height = np.full((S, S), 0.50, dtype=np.float32)
    rough = np.full((S, S), 0.54, dtype=np.float32)

    # 8 subtle concentric terraced dish rings
    ring_radii = [0.0, 0.11, 0.21, 0.33, 0.46, 0.59, 0.72, 0.85, 0.955, 1.05]
    for ri in range(len(ring_radii) - 1):
        r0, r1 = ring_radii[ri], ring_radii[ri + 1]
        rmask = (r >= r0) & (r < r1)
        if not np.any(rmask):
            continue
        n_seg = 16 if ri < 2 else (32 if ri < 5 else 64)
        seg_tones = rng.normal(0.0, 0.018, size=n_seg).astype(np.float32)
        seg_h = rng.uniform(-0.028, 0.032, size=n_seg).astype(np.float32)
        ring_base = 0.61 + (0.018 if (ri % 2 == 0) else -0.014)
        seg_idx = np.floor(phi_u * n_seg).astype(np.int32) % n_seg
        seg_frac = (phi_u * n_seg) - np.floor(phi_u * n_seg)
        seg_seam = (seg_frac < 0.022) | (seg_frac > 0.978)

        val_a = ring_base + seg_tones[seg_idx]
        val_a = np.where(seg_seam, val_a * 0.90, val_a)
        val_h = 0.50 + seg_h[seg_idx] - seg_seam.astype(np.float32) * 0.045

        albedo = np.where(rmask, val_a, albedo)
        height = np.where(rmask, val_h, height)
        rough = np.where(rmask, 0.52 + (0.04 if (ri % 2 == 1) else 0.0), rough)

        # Delicate concentric terrace hairline shadow groove
        groove = np.abs(r - r1) < 0.0032
        albedo = np.where(groove, albedo * 0.78, albedo)
        height = np.where(groove, height - 0.11, height)
        rough = np.where(groove, 0.64, rough)

    # 8 delicate hairline convergence ribs (NOT thick black cartoon spokes!)
    spoke_phase = np.abs(((phi_u * 8.0 + 0.5) % 1.0) - 0.5)
    spoke_width = np.where(r > 0.11, 0.0045 / np.maximum(0.18, r), 0.0)
    spoke_mask = (r > 0.11) & (r < 0.95) & (spoke_phase < spoke_width)
    albedo = np.where(spoke_mask, albedo * 0.80, albedo)
    height = np.where(spoke_mask, height - 0.09, height)

    # Understated refined central emitter ring & aperture (matches DS1/DS2 film stills)
    ring_collar = (r >= 0.082) & (r <= 0.112)
    albedo = np.where(ring_collar, 0.68, albedo)
    height = np.where(ring_collar, 0.62, height)
    rough = np.where(ring_collar, 0.44, rough)

    inner_groove = (r >= 0.070) & (r < 0.082)
    albedo = np.where(inner_groove, 0.36, albedo)
    height = np.where(inner_groove, 0.34, height)

    center_disc = r < 0.070
    albedo = np.where(center_disc, 0.48 + 0.08 * (r / 0.070), albedo)
    height = np.where(center_disc, 0.46, height)

    # Crisp clean outer bevel rim
    outer_rim = (r >= 0.945) & (r <= 0.992)
    albedo = np.where(outer_rim, 0.67, albedo)
    height = np.where(outer_rim, 0.60, height)
    rough = np.where(outer_rim, 0.44, rough)

    # Ultra-subtle micro hull weathering
    hull_tile = _load_clean_tile(DS_HULL_ALB, size=512, gray=True)
    if hull_tile is not None:
        mtex = _tile_seamless(hull_tile, S, S, rep_y=8, rep_x=8)
        md = mtex - float(np.mean(mtex))
        albedo += md * 0.11
        height += md * 0.08

    albedo = np.clip(albedo, 0.16, 0.88)
    alb_rgb = np.stack([albedo * 0.95, albedo * 0.99, np.clip(albedo * 1.05, 0.0, 1.0)], axis=-1)
    alb_u8 = np.clip(alb_rgb * 255.0, 0, 255).astype(np.uint8)
    rgh_u8 = np.clip(rough * 255.0, 95, 220).astype(np.uint8)
    nrm_u8 = _height_to_normal_u8(np.clip(height, 0.0, 1.0), strength=1.55)

    return (
        _save_img("ds1_dish_albedo.png", alb_u8, non_color=False),
        _save_img("ds1_dish_rough.png", rgh_u8, non_color=True),
        _save_img("ds1_dish_normal.png", nrm_u8, non_color=True),
    )


def _make_pbr_mat(name, alb_img, rgh_img, nrm_img, metallic=0.22, nrm_str=0.45):
    mat = bpy.data.materials.new(name=name)
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Metallic"].default_value = metallic
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.45

    tex_a = nt.nodes.new("ShaderNodeTexImage")
    tex_a.image = alb_img
    tex_a.location = (-520, 280)
    nt.links.new(tex_a.outputs["Color"], bsdf.inputs["Base Color"])

    tex_r = nt.nodes.new("ShaderNodeTexImage")
    tex_r.image = rgh_img
    tex_r.location = (-520, 0)
    nt.links.new(tex_r.outputs["Color"], bsdf.inputs["Roughness"])

    tex_n = nt.nodes.new("ShaderNodeTexImage")
    tex_n.image = nrm_img
    tex_n.location = (-520, -280)
    nrm_node = nt.nodes.new("ShaderNodeNormalMap")
    nrm_node.location = (-220, -280)
    nrm_node.inputs["Strength"].default_value = nrm_str
    nt.links.new(tex_n.outputs["Color"], nrm_node.inputs["Color"])
    nt.links.new(nrm_node.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _build_main_sphere(mat_hull):
    """
    Builds a high-density 360x192 sculpted sphere with:
      - Precision narrow beveled equatorial trench
      - Clean strictly-outside circular opening for the superlaser dish (zero
        protruding sawtooth vertices inside the dish cavity!)
    """
    n_lon = 360
    lat_deg_list = []
    lat_deg_list.extend(np.linspace(-90.0, -2.0, 86, endpoint=False).tolist())
    lat_deg_list.extend([
        -2.0, -1.1, -0.76, -0.60, -0.48, -0.30, 0.0, 0.30, 0.48, 0.60, 0.76, 1.1, 2.0
    ])
    lat_deg_list.extend(np.linspace(2.0, 90.0, 88, endpoint=True)[1:].tolist())
    lats = [math.radians(a) for a in lat_deg_list]
    n_lat = len(lats)

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    # Exact safe outer radius of the circular opening so NO main-sphere quad ever enters the concave bowl!
    hole_ang = DISH_ANG_RAD + 0.008
    hole_cos = math.cos(hole_ang)

    grid_verts = []
    for iy, lat in enumerate(lats):
        abs_lat = abs(lat)
        if abs_lat <= TRENCH_HALF_LAT * 0.82:
            rad = 1.0 - TRENCH_DEPTH
        elif abs_lat <= TRENCH_HALF_LAT * 1.28:
            t = (abs_lat - TRENCH_HALF_LAT * 0.82) / (TRENCH_HALF_LAT * 0.46)
            t = t * t * (3.0 - 2.0 * t)
            rad = (1.0 - TRENCH_DEPTH) + TRENCH_DEPTH * t
        else:
            rad = 1.0
            for belt_deg in (26.0, 48.0, 70.0, -26.0, -48.0):
                dl = abs(math.degrees(lat) - belt_deg)
                if dl < 0.55:
                    rad -= 0.0014 * (1.0 - dl / 0.55)

        row_v = []
        cl = math.cos(lat)
        sl = math.sin(lat)
        for ix in range(n_lon):
            lon = (float(ix) / float(n_lon)) * 2.0 * math.pi - math.pi
            d_unit = mathutils.Vector((cl * math.sin(lon), sl, cl * math.cos(lon)))
            # Snap any vertex inside the dish hole cleanly onto the exact circular rim boundary
            # so the cutout edge is 100% smooth circular and hidden strictly underneath the dish lip!
            dot_d = d_unit.dot(DISH_DIR_LOCAL)
            if dot_d > hole_cos and dot_d < 0.9999:
                perp = d_unit - DISH_DIR_LOCAL * dot_d
                if perp.length > 1e-6:
                    perp.normalize()
                    d_unit = (DISH_DIR_LOCAL * math.cos(hole_ang) + perp * math.sin(hole_ang)).normalized()
            row_v.append(bm.verts.new(d_unit * rad))
        grid_verts.append(row_v)

    bm.verts.ensure_lookup_table()

    # Skip every face whose original un-snapped quad lies inside the dish opening
    for iy in range(n_lat - 1):
        v0 = 0.5 - lats[iy] / math.pi
        v1 = 0.5 - lats[iy + 1] / math.pi
        lat_mid = 0.5 * (lats[iy] + lats[iy + 1])
        cl_m = math.cos(lat_mid)
        sl_m = math.sin(lat_mid)
        for ix in range(n_lon):
            ix_n = (ix + 1) % n_lon
            lon_m = ((float(ix) + 0.5) / float(n_lon)) * 2.0 * math.pi - math.pi
            c_orig = mathutils.Vector((cl_m * math.sin(lon_m), sl_m, cl_m * math.cos(lon_m)))
            if c_orig.dot(DISH_DIR_LOCAL) > hole_cos:
                continue

            va = grid_verts[iy][ix]
            vb = grid_verts[iy][ix_n]
            vc = grid_verts[iy + 1][ix_n]
            vd = grid_verts[iy + 1][ix]

            # Guard against degenerate zero-area faces if all 4 vertices snapped onto the rim arc
            if (va.co - vc.co).length < 1e-5 or (vb.co - vd.co).length < 1e-5:
                continue

            u0 = float(ix) / float(n_lon)
            u1 = float(ix + 1) / float(n_lon)
            try:
                f = bm.faces.new((va, vb, vc, vd))
                f.smooth = True
                f.loops[0][uv_layer].uv = (u0, 1.0 - v0)
                f.loops[1][uv_layer].uv = (u1, 1.0 - v0)
                f.loops[2][uv_layer].uv = (u1, 1.0 - v1)
                f.loops[3][uv_layer].uv = (u0, 1.0 - v1)
            except ValueError:
                pass

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("DS1_MainSphere")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("DS1_MainSphere", mesh)
    obj.data.materials.append(mat_hull)
    bpy.context.collection.objects.link(obj)
    return obj


def _build_superlaser_dish(mat_dish):
    """
    Builds a dedicated 180-segment polar-topology deeply recessed concave
    superlaser dish whose smooth circular outer collar cleanly overlaps the
    sphere cutout at theta = DISH_ANG_RAD + 0.014 (100% razor-sharp circular
    rim with zero sawtooth artifacts!).
    """
    axis = DISH_DIR_LOCAL.normalized()
    up_hint = mathutils.Vector((0.0, 1.0, 0.0))
    right = up_hint.cross(axis).normalized()
    up = axis.cross(right).normalized()

    n_phi = 180
    # s = 1.00 is the crisp flush circular lip carved cleanly INTO the sphere hull (no raised rim!);
    # outer skirt blends flush at R=1.000 over the smooth circular cutout
    stations = [
        (1.055, 0.0003),   # Outer skirt submerged flush into R=1.0 sphere
        (1.026, -0.0001),  # Strictly flush hull transition covering sphere seam
        (1.002, 0.0002),   # Razor-clean carved hull lip edge
        (0.986, 0.0045),   # Crisp beveled drop into concave crater
        (0.955, 0.0175),   # Deep concave entry curve (casts crisp curved shadow!)
        (0.895, 0.0365),
        (0.830, 0.0545),   # Subtle terrace 1
        (0.816, 0.0585),
        (0.700, 0.0785),   # Subtle terrace 2
        (0.686, 0.0820),
        (0.570, 0.0985),   # Subtle terrace 3
        (0.556, 0.1018),
        (0.440, 0.1155),   # Subtle terrace 4
        (0.426, 0.1182),
        (0.310, 0.1290),   # Subtle terrace 5
        (0.296, 0.1312),
        (0.195, 0.1385),   # Subtle terrace 6
        (0.180, 0.1402),
        (0.110, 0.1438),   # Subtle central emitter collar outer base
        (0.090, 0.1415),   # Delicate central emitter ring crest
        (0.072, 0.1455),   # Subtle emitter recess
        (0.030, 0.1472),   # Emitter center floor
    ]

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    rings = []
    for s_frac, depth in stations:
        theta = s_frac * DISH_ANG_RAD
        rad = 1.0 - depth
        sin_t = math.sin(theta)
        cos_t = math.cos(theta)
        ring_v = []
        for ip in range(n_phi):
            phi = (float(ip) / float(n_phi)) * 2.0 * math.pi
            d_vec = axis * cos_t + (right * math.cos(phi) + up * math.sin(phi)) * sin_t
            ring_v.append(bm.verts.new(d_vec * rad))
        rings.append((s_frac, ring_v))

    center_v = bm.verts.new(axis * (1.0 - 0.1462))
    bm.verts.ensure_lookup_table()

    for ir in range(len(rings) - 1):
        s0, r0 = rings[ir]
        s1, r1 = rings[ir + 1]
        for ip in range(n_phi):
            ip_n = (ip + 1) % n_phi
            phi0 = (float(ip) / float(n_phi)) * 2.0 * math.pi
            phi1 = (float(ip + 1) / float(n_phi)) * 2.0 * math.pi
            f = bm.faces.new((r0[ip], r1[ip], r1[ip_n], r0[ip_n]))
            f.smooth = True
            u0_a = 0.5 + 0.47 * min(1.0, s0) * math.cos(phi0)
            v0_a = 0.5 + 0.47 * min(1.0, s0) * math.sin(phi0)
            u1_a = 0.5 + 0.47 * min(1.0, s1) * math.cos(phi0)
            v1_a = 0.5 + 0.47 * min(1.0, s1) * math.sin(phi0)
            u1_b = 0.5 + 0.47 * min(1.0, s1) * math.cos(phi1)
            v1_b = 0.5 + 0.47 * min(1.0, s1) * math.sin(phi1)
            u0_b = 0.5 + 0.47 * min(1.0, s0) * math.cos(phi1)
            v0_b = 0.5 + 0.47 * min(1.0, s0) * math.sin(phi1)
            f.loops[0][uv_layer].uv = (u0_a, v0_a)
            f.loops[1][uv_layer].uv = (u1_a, v1_a)
            f.loops[2][uv_layer].uv = (u1_b, v1_b)
            f.loops[3][uv_layer].uv = (u0_b, v0_b)

    s_last, r_last = rings[-1]
    for ip in range(n_phi):
        ip_n = (ip + 1) % n_phi
        phi0 = (float(ip) / float(n_phi)) * 2.0 * math.pi
        phi1 = (float(ip + 1) / float(n_phi)) * 2.0 * math.pi
        f = bm.faces.new((r_last[ip], center_v, r_last[ip_n]))
        f.smooth = True
        f.loops[0][uv_layer].uv = (0.5 + 0.47 * s_last * math.cos(phi0), 0.5 + 0.47 * s_last * math.sin(phi0))
        f.loops[1][uv_layer].uv = (0.5, 0.5)
        f.loops[2][uv_layer].uv = (0.5 + 0.47 * s_last * math.cos(phi1), 0.5 + 0.47 * s_last * math.sin(phi1))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("DS1_SuperlaserDish")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("DS1_SuperlaserDish", mesh)
    obj.data.materials.append(mat_dish)
    bpy.context.collection.objects.link(obj)
    return obj


def _configure_cycles(scene):
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 64
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.012
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.cycles.transparent_max_bounces = 2

    try:
        prefs = bpy.context.preferences.addons["cycles"].preferences
        for dev_type in ("OPTIX", "CUDA"):
            try:
                prefs.compute_device_type = dev_type
                prefs.get_devices()
                gpu_found = False
                for dev in prefs.devices:
                    if dev.type == dev_type:
                        dev.use = True
                        gpu_found = True
                    else:
                        dev.use = False
                if gpu_found:
                    scene.cycles.device = "GPU"
                    print(f"DS1_RENDER_DEVICE: {dev_type}")
                    return
            except Exception:
                continue
    except Exception:
        pass
    scene.cycles.device = "CPU"
    print("DS1_RENDER_DEVICE: CPU")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    hull_alb, hull_rgh, hull_nrm = generate_ds1_hull_textures()
    dish_alb, dish_rgh, dish_nrm = generate_ds1_dish_textures()

    mat_hull = _make_pbr_mat("Mat_DS1_Hull", hull_alb, hull_rgh, hull_nrm, metallic=0.22, nrm_str=0.45)
    mat_dish = _make_pbr_mat("Mat_DS1_Dish", dish_alb, dish_rgh, dish_nrm, metallic=0.26, nrm_str=0.38)

    pivot = bpy.data.objects.new("DS1_Root", None)
    bpy.context.collection.objects.link(pivot)
    pivot.rotation_mode = "XYZ"
    pivot.rotation_euler = (
        math.radians(SPHERE_PITCH_X_DEG),
        math.radians(SPHERE_YAW_Y_DEG),
        math.radians(SPHERE_ROLL_Z_DEG),
    )

    sphere_obj = _build_main_sphere(mat_hull)
    dish_obj = _build_superlaser_dish(mat_dish)
    sphere_obj.parent = pivot
    dish_obj.parent = pivot

    world = bpy.data.worlds.new("SpaceWorld")
    scene.world = world
    bg = world.node_tree.nodes.get("Background")
    if bg is not None:
        bg.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
        bg.inputs["Strength"].default_value = 0.0

    cam_data = bpy.data.cameras.new("DS1_Cam")
    cam_data.type = "PERSP"
    cam_data.lens = 150.0
    cam_data.sensor_width = 36.0
    cam_data.clip_start = 0.1
    cam_data.clip_end = 100.0
    cam_obj = bpy.data.objects.new("DS1_Cam", cam_data)
    cam_obj.location = (0.0, 0.0, 9.48)
    cam_obj.rotation_euler = (0.0, 0.0, 0.0)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    # Grazing key sunlight from upper-left matching Rogue One Scarif terminator
    sun_data = bpy.data.lights.new("KeySun", type="SUN")
    sun_data.energy = 5.2
    sun_data.color = (0.98, 0.99, 1.0)
    sun_data.angle = math.radians(2.2)
    sun_obj = bpy.data.objects.new("KeySun", sun_data)
    light_travel = mathutils.Vector((0.86, -0.45, -0.24)).normalized()
    sun_obj.rotation_euler = light_travel.to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(sun_obj)

    # Very subtle Scarif lower-left atmospheric cloud-deck bounce (keeps right shadow deep dark!)
    bounce_data = bpy.data.lights.new("ScarifBounce", type="SUN")
    bounce_data.energy = 0.16
    bounce_data.color = (0.64, 0.82, 1.0)
    bounce_data.angle = math.radians(32.0)
    bounce_obj = bpy.data.objects.new("ScarifBounce", bounce_data)
    bounce_travel = mathutils.Vector((0.74, 0.58, -0.34)).normalized()
    bounce_obj.rotation_euler = bounce_travel.to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(bounce_obj)

    _configure_cycles(scene)
    scene.render.resolution_x = 2048
    scene.render.resolution_y = 2048
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "8"
    scene.render.filepath = OUT_PNG

    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Base Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = 0.08

    bpy.ops.render.render(write_still=True)

    im = Image.open(OUT_PNG).convert("RGBA")
    arr = np.asarray(im, dtype=np.float32) / 255.0
    alpha = arr[:, :, 3]
    ys, xs = np.where(alpha > 0.5)
    cx = float(xs.mean())
    cy = float(ys.mean())
    r_px = float(np.sqrt((xs - cx) ** 2 + (ys - cy) ** 2).max())
    disc_r = r_px / (im.size[0] * 0.5)
    print(f"DS1_GLOBE_OK: {OUT_PNG} size={im.size} center=({cx:.1f},{cy:.1f}) disc_r={disc_r:.4f} max_rgb={arr[:,:,:3].max():.3f}")


if __name__ == "__main__":
    main()
