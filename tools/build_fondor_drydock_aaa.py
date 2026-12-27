# Build AAA Battlefront II (2017) Fondor Orbital Shipyard Drydock in Blender 5.3.1
# Reference: Star Wars Battlefront II (2017) Fondor Orbital Shipyard
# Architecture (Godot 1:1 meters, export_yup=True -> X_g = X_b, Y_g = Z_b, Z_g = -Y_b):
#   - Monumental Circular Sloped-Crater Orbital Ring Hub:
#       Inner Aperture Radius = 195m (390m open center hole, 48 segments, cyan-lit panoramic bays)
#       Sloped Armored Crater Dish = r 195m..420m (36 radial ribs, warm golden terrace window bands,
#                                    3 cantilevered beveled landing pads + recessed hangar portals)
#       3 Sweeping Outer Fan-Deck Aprons = r 420m..545m (between pier berth notches)
#       6 Radial Communications Antenna Spires = r 540m..760m (24-seg multi-stage masts + rings)
#       3 Giant Parabolic Radar Dishes = r_dish 60m (32-seg concave parabolic dish + tripod mast)
#   - 3 Monumental Radial Drydock Pier Arms (0 deg, 120 deg, 240 deg; r 415m..1140m, length 725m):
#       Hero Pier Arm #0 (0 deg -> Blender -Y -> Godot +Z):
#         * 100% UNOBSTRUCTED FLY-THROUGH INTERIOR STARFIGHTER TUNNEL!
#         * Length 700m (Y_b = -1120..-420), walls |X|=36..44m, floor Z_b=-22m, ceiling Z_b=+28m
#         * Clear flight core >= 48m wide x 32m tall (|X|<24m, Z_b in [-16,+16]) -> ZERO blocking geometry!
#         * Octagonal sloped rib walls lined with diagonal white-cyan LED light-bar strips
#         * Massive curved rusty-copper overhead & lower coolant pipes (24-seg elbows + bolted collars)
#         * 2 Suspended Faceted Geodesic Spherical Power Core Nodes (at Z_b=+23.0m, r=5.6m)
#         * 2 Giant Panoramic Beveled Side Viewing Windows on Port (-X) wall facing the Docked ISD!
#         * 4 Arched/Chamfered Glowing Cyan-White Side Hangar Bays on Starboard (+X) flank
#         * Exposed curved copper prow piping + ventral glowing cyan reactor exhausts
#         * Recessed open flight ramp slot cutting through ring crater at 0 deg (Y_b=-420..-195)
#   - 12 Massive Crimson-Red Imperial Docking Clamp Booms (#8C2420 weathered PBR steel):
#       Paired upper/lower twin booms flanking both sides of all 3 pier roots (Berth #0 locks Docked ISD!)
# Also generates photorealistic Battlefront II Fondor planet texture:
#   C:\Users\roese\Documents\godot-squadrons\assets\planets\fondor_globe.jpg (1024x1024)
# Exports:
#   C:\Users\roese\Documents\godot-squadrons\assets\env\fondor_drydock.glb
# Strictly 7-bit ASCII.

import os
import math
import time
import json
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler

ROOT_DIR = r"C:\Users\roese\Documents\godot-squadrons"
OUT_GLB = os.path.join(ROOT_DIR, "assets", "env", "fondor_drydock.glb")
OUT_PLANET = os.path.join(ROOT_DIR, "assets", "planets", "fondor_globe.jpg")
SCRATCH_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch\fondor_bf2"
)
TEX_DIR = os.path.join(SCRATCH_DIR, "tex_tmp")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_PLANET), exist_ok=True)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def save_jpg(path, arr_u8, quality=86):
    Image.fromarray(arr_u8, mode="RGB").save(
        path, format="JPEG", quality=quality, subsampling=0, optimize=True
    )


# ---------------------------------------------------------------------------
# Fast Vectorized Noise Helpers
# ---------------------------------------------------------------------------
def _make_perm(seed=2017):
    rng = np.random.default_rng(seed)
    p = np.arange(256, dtype=np.int32)
    rng.shuffle(p)
    return np.concatenate([p, p])


PERM = _make_perm(2017)


def _h2(ix, iy, s=0):
    return (
        PERM[(PERM[(PERM[ix & 255] + (iy & 255)) & 255] + (s & 255)) & 255].astype(np.float32)
        * (1.0 / 255.0)
    )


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
        tot += amp * noise2(x * freq + i * 17.3, y * freq - i * 11.7, s + i * 9)
        norm += amp
        freq *= 2.03
        amp *= 0.5
    return tot / norm


def make_normal_from_height(ht, strength=7.5):
    gx = (np.roll(ht, -1, axis=1) - np.roll(ht, 1, axis=1)) * 0.5
    gy = (np.roll(ht, -1, axis=0) - np.roll(ht, 1, axis=0)) * 0.5
    nx, ny, nz = -gx * strength, gy * strength, np.ones_like(gx)
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    return np.stack(
        [
            np.clip((nx * inv_l * 0.5 + 0.5) * 255.0, 0, 255),
            np.clip((ny * inv_l * 0.5 + 0.5) * 255.0, 0, 255),
            np.clip((nz * inv_l * 0.5 + 0.5) * 255.0, 0, 255),
        ],
        axis=-1,
    ).astype(np.uint8)


# ---------------------------------------------------------------------------
# Battlefront II Fondor Foundry Planet Globe (1024x1024)
# Matches BF2 reference: moody slate-violet swirling clouds, electric cyan-blue
# sunlit horizon limb, and glowing orange-gold/crimson circular spoke-wheel
# foundry city hubs connected by glowing industrial corridors!
# ---------------------------------------------------------------------------
def generate_fondor_planet_globe():
    t0 = time.time()
    S = 1024
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    u = (xx + 0.5) / S * 2.0 - 1.0
    v = -((yy + 0.5) / S * 2.0 - 1.0)
    r2 = u * u + v * v
    r = np.sqrt(r2)
    disc_r = 0.82
    rn = r / disc_r
    inside = rn < 1.0
    z = np.sqrt(np.clip(1.0 - np.minimum(1.0, rn * rn), 0.0, 1.0))

    # Spherical surface coordinates
    lon = np.arctan2(u / disc_r, np.maximum(z, 0.001))
    lat = np.arcsin(np.clip(v / disc_r, -1.0, 1.0))

    # Sun direction from upper-left matching BF2 establishing shot (uploaded_media_11)
    ld = np.array([-0.68, 0.54, 0.49], dtype=np.float32)
    ld /= np.linalg.norm(ld)
    nx = np.where(inside, u / disc_r, 0.0)
    ny = np.where(inside, v / disc_r, 0.0)
    nz = np.where(inside, z, 0.0)
    ndl = nx * ld[0] + ny * ld[1] + nz * ld[2]
    day = np.clip((ndl + 0.14) / 0.82, 0.0, 1.0)
    day_s = day * day * (3.0 - 2.0 * day)
    night = 1.0 - np.clip((ndl - 0.12) / 0.56, 0.0, 1.0)

    # Industrial metallic-slate crust + swirling slate-violet cloud deck
    swirl_x = lon * 3.4 + np.sin(lat * 4.5 + 0.8) * 0.55
    swirl_y = lat * 3.8 + np.cos(lon * 3.0 - 0.4) * 0.42
    crust = fbm2(lon * 5.2 + 12.0, lat * 5.2 - 4.0, octaves=5, s=31)
    cloud1 = fbm2(swirl_x * 2.2, swirl_y * 2.2, octaves=5, s=73)
    cloud2 = fbm2(swirl_x * 4.8 + cloud1 * 1.4, swirl_y * 4.8 - cloud1 * 1.2, octaves=4, s=119)
    clouds = np.clip((cloud1 * 0.60 + cloud2 * 0.40 - 0.34) * 2.1, 0.0, 1.0)

    # Dark steel-indigo industrial crust lit to moody slate-violet on sunlit side
    crust_r = (0.045 + 0.060 * crust) * (0.14 + 0.92 * day_s)
    crust_g = (0.052 + 0.068 * crust) * (0.15 + 0.94 * day_s)
    crust_b = (0.088 + 0.095 * crust) * (0.18 + 1.00 * day_s)

    # Swirling clouds: cool lavender-blue-white on sunlit crescent, smoky indigo on shadow side
    cl_lit_r = 0.52 + 0.30 * day_s
    cl_lit_g = 0.58 + 0.30 * day_s
    cl_lit_b = 0.72 + 0.24 * day_s
    cl_shd_r, cl_shd_g, cl_shd_b = 0.05, 0.06, 0.11
    cl_r = cl_shd_r + (cl_lit_r - cl_shd_r) * day_s
    cl_g = cl_shd_g + (cl_lit_g - cl_shd_g) * day_s
    cl_b = cl_shd_b + (cl_lit_b - cl_shd_b) * day_s

    img_r = crust_r * (1.0 - clouds * 0.62) + cl_r * (clouds * 0.62)
    img_g = crust_g * (1.0 - clouds * 0.62) + cl_g * (clouds * 0.62)
    img_b = crust_b * (1.0 - clouds * 0.62) + cl_b * (clouds * 0.62)

    # Crisp geometric circular spoke-wheel Fondor foundry hubs & glowing trade highways!
    hub_img = Image.new("RGB", (S, S), (0, 0, 0))
    draw = ImageDraw.Draw(hub_img)
    rng = np.random.default_rng(7701)

    # Project 3D unit-sphere hub centers onto disc
    hubs_2d = []
    # 18 prominent circular wheel-and-spoke foundry complexes distributed across planet face
    for hi in range(22):
        # Concentrate across visible hemisphere including sunlit-twilight & shadow zones
        ang_a = rng.uniform(-1.25, 1.25)
        ang_b = rng.uniform(-1.05, 1.05)
        px_u = math.sin(ang_a) * math.cos(ang_b) * disc_r * 0.92
        py_v = math.sin(ang_b) * disc_r * 0.92
        rr = math.hypot(px_u, py_v) / disc_r
        if rr > 0.90:
            continue
        zz = math.sqrt(max(0.05, 1.0 - rr * rr))
        cx = int((px_u * 0.5 + 0.5) * S)
        cy = int((-py_v * 0.5 + 0.5) * S)
        base_rad = rng.uniform(14.0, 48.0) * (0.45 + 0.55 * zz)
        hubs_2d.append((cx, cy, base_rad, zz))

    # Connect nearby hubs with glowing industrial foundry transit arteries
    for i in range(len(hubs_2d)):
        x0, y0, r0, _ = hubs_2d[i]
        for j in range(i + 1, len(hubs_2d)):
            x1, y1, r1, _ = hubs_2d[j]
            dist = math.hypot(x1 - x0, y1 - y0)
            if dist < 240.0 and rng.random() < 0.65:
                draw.line((x0, y0, x1, y1), fill=(215, 108, 36), width=1)
                # Parallel feeder spur
                if rng.random() < 0.45:
                    mx = int(0.5 * (x0 + x1) + rng.uniform(-22, 22))
                    my = int(0.5 * (y0 + y1) + rng.uniform(-22, 22))
                    draw.line((x0, y0, mx, my), fill=(175, 76, 26), width=1)

    # Draw intricate concentric rings + radial spokes + fiery foundry cores
    for cx, cy, rad, zz in hubs_2d:
        # Foreshortening tilt roughly perpendicular to radial vector from globe center
        vx = (cx / S - 0.5) * 2.0
        vy = (cy / S - 0.5) * 2.0
        n_rings = 3 if rad > 26.0 else 2
        for ri in range(n_rings):
            rr_i = rad * (0.36 + 0.32 * ri)
            bbox = (cx - rr_i, cy - rr_i * (0.65 + 0.35 * zz), cx + rr_i, cy + rr_i * (0.65 + 0.35 * zz))
            col = (255, 165, 68) if ri == 0 else ((235, 105, 38) if ri == 1 else (195, 68, 28))
            draw.ellipse(bbox, outline=col, width=1)
        # Radiating spokes (6 to 10 spokes per hub)
        n_sp = int(rng.integers(6, 11))
        a0 = rng.uniform(0.0, math.tau)
        for si in range(n_sp):
            ang = a0 + math.tau * si / n_sp
            sx = cx + math.cos(ang) * rad * 1.28
            sy = cy + math.sin(ang) * rad * (0.65 + 0.35 * zz) * 1.28
            draw.line((cx, cy, sx, sy), fill=(245, 130, 48), width=1)
        # Hot furnace core glow
        cr = max(2.0, rad * 0.14)
        draw.ellipse((cx - cr, cy - cr, cx + cr, cy + cr), fill=(255, 210, 115))
        # Tiny surrounding smelter sparks
        for _ in range(16):
            da = rng.uniform(0.0, math.tau)
            dr = rng.uniform(rad * 0.2, rad * 1.65)
            dx = int(cx + math.cos(da) * dr)
            dy = int(cy + math.sin(da) * dr * (0.65 + 0.35 * zz))
            if 2 <= dx < S - 2 and 2 <= dy < S - 2:
                draw.point((dx, dy), fill=(255, 150, 58))

    # Crisp hubs + subtle soft bloom halo veiled partially by upper clouds!
    hub_sharp = np.asarray(hub_img, dtype=np.float32) / 255.0
    hub_glow = np.asarray(hub_img.filter(ImageFilter.GaussianBlur(radius=3.5)), dtype=np.float32) / 255.0
    hub_wide = np.asarray(hub_img.filter(ImageFilter.GaussianBlur(radius=11.0)), dtype=np.float32) / 255.0

    # Foundries blaze brightest in twilight & night zones, subtly visible even through sunlit haze!
    vis_hub = (0.34 + 0.88 * night) * (1.0 - clouds * 0.52)
    hub_tot = (hub_sharp * 1.35 + hub_glow * 0.72 + hub_wide * 0.34) * vis_hub[:, :, None]

    img_r += hub_tot[:, :, 0]
    img_g += hub_tot[:, :, 1] * 0.86
    img_b += hub_tot[:, :, 2] * 0.62

    # Iconic BF2 glowing cyan-blue upper atmospheric horizon limb!
    limb_in = np.power(np.clip(1.0 - z, 0.0, 1.0), 3.4) * inside.astype(np.float32)
    limb_out = (1.0 - inside.astype(np.float32)) * np.exp(-np.power(np.maximum(rn - 1.0, 0.0) / 0.055, 2.0))
    atmo_lit = 0.08 + 0.92 * np.clip((ndl + 0.16) / 0.75, 0.0, 1.0)
    limb_e = (limb_in * 0.72 + limb_out * 1.15) * atmo_lit
    img_r = img_r * inside.astype(np.float32) + limb_e * 0.34
    img_g = img_g * inside.astype(np.float32) + limb_e * 0.78
    img_b = img_b * inside.astype(np.float32) + limb_e * 1.08

    # Soft vignette fade outside atmosphere so shader edge is seamless
    outer_fade = 1.0 - np.clip((rn - 1.02) / 0.14, 0.0, 1.0)
    rgb = np.stack([img_r, img_g, img_b], axis=-1) * outer_fade[:, :, None]
    rgb_u8 = np.clip(rgb * 255.0, 0.0, 255.0).astype(np.uint8)
    save_jpg(OUT_PLANET, rgb_u8, quality=92)
    print("Generated Battlefront II Fondor planet globe (%s) in %.2fs" % (OUT_PLANET, time.time() - t0))


# ---------------------------------------------------------------------------
# Crisp 2K Battlefront II (2017) Fondor Imperial Shipyard PBR Texture Suite
# Moody dark gunmetal-slate steel, asymmetric multi-scale hull armor plates,
# heavy directional grime streaks, exhaust soot, rust-red armor trim accents,
# deep recessed bays, and strong roughness contrast (0.18..0.82)!
# ---------------------------------------------------------------------------
def _make_irregular_panel_grid(uu, vv, rows=6, cols=6, seed=13):
    """Build asymmetric staggered rectilinear hull plates (zero uniform square tile!)."""
    # Non-uniform row heights via smooth monotonic warp of v
    row_f = vv * float(rows)
    row_id = np.floor(row_f).astype(np.int32)
    fy = row_f - row_id
    # Stagger each row horizontally by a deterministic fraction + vary column count per row
    row_shift = _h2(row_id, np.zeros_like(row_id), seed) * 0.85
    row_scale = 0.70 + 0.65 * _h2(row_id, np.ones_like(row_id) * 7, seed + 5)
    col_f = (uu * float(cols) * row_scale + row_shift)
    col_id = np.floor(col_f).astype(np.int32)
    fx = col_f - col_id
    return col_id, row_id, fx, fy


def generate_fondor_textures():
    t0 = time.time()

    # 1. 2048x2048 Battlefront II Imperial Kuat Durasteel Shipyard Armor Plating (matched to ISD hull grey!)
    W = 2048
    u = (np.arange(W, dtype=np.float32) + 0.5) / W
    v = (np.arange(W, dtype=np.float32) + 0.5) / W
    uu, vv = np.meshgrid(u, v)

    # Asymmetric multi-scale staggered hull armor plating (3 nested architectural tiers)
    gx1, gy1, fx1, fy1 = _make_irregular_panel_grid(uu, vv, rows=6, cols=5, seed=13)
    h1 = _h2(gx1, gy1, 19)
    h1b = _h2(gx1, gy1, 41)
    h1c = _h2(gx1, gy1, 71)

    gx2, gy2, fx2, fy2 = _make_irregular_panel_grid(uu, vv, rows=14, cols=12, seed=53)
    h2 = _h2(gx2, gy2, 67)
    h2b = _h2(gx2, gy2, 89)

    gx3, gy3 = np.floor(uu * 48.0).astype(np.int32), np.floor(vv * 36.0).astype(np.int32)
    fx3, fy3 = (uu * 48.0) - gx3, (vv * 36.0) - gy3
    h3 = _h2(gx3, gy3, 101)

    # Multi-tier beveled seams & deep expansion channels
    seam1 = ((fx1 < 0.014) | (fx1 > 0.986) | (fy1 < 0.016) | (fy1 > 0.984)).astype(np.float32)
    bevel1 = ((fx1 < 0.036) | (fx1 > 0.964) | (fy1 < 0.038) | (fy1 > 0.962)).astype(np.float32) * (1.0 - seam1)
    seam2 = ((fx2 < 0.024) | (fx2 > 0.976) | (fy2 < 0.024) | (fy2 > 0.976)).astype(np.float32) * 0.62
    bevel2 = ((fx2 < 0.048) | (fx2 > 0.952) | (fy2 < 0.048) | (fy2 > 0.952)).astype(np.float32) * (1.0 - np.clip(seam1 + seam2, 0.0, 1.0))
    seam3 = ((fx3 < 0.035) | (fy3 < 0.035)).astype(np.float32) * 0.26
    seam = np.clip(seam1 + seam2 + seam3, 0.0, 1.0)

    # Dark recessed mechanical service bays & louvered exhaust vents (~16% of secondary panels!)
    recess_bay = (
        (h2b > 0.80)
        & (fx2 > 0.12) & (fx2 < 0.88)
        & (fy2 > 0.14) & (fy2 < 0.86)
    ).astype(np.float32)
    louver_bars = (((fy2 * 10.0) % 1.0) < 0.42).astype(np.float32)
    vent_slats = recess_bay * louver_bars

    # Subtle warm oxidized-iron vs cool slate panel alloy shifts (ZERO random red polka-dot squares in tile;
    # crisp architectural rust-red armor trim is sculpted cleanly on real 3D trim beams & docking clamps!)
    ox_plate = ((h1c > 0.84) & (recess_bay < 0.5) & (seam < 0.25)).astype(np.float32)

    # Fine rivets & bolted collar studs along primary plate edges
    rx = (np.abs(fx1 - 0.055) < 0.006) | (np.abs(fx1 - 0.945) < 0.006)
    ry = (np.abs(fy1 - 0.055) < 0.006) | (np.abs(fy1 - 0.945) < 0.006)
    rdot = (
        (rx & (np.abs((fy1 * 18.0) % 1.0 - 0.5) < 0.20))
        | (ry & (np.abs((fx1 * 18.0) % 1.0 - 0.5) < 0.20))
    )
    rivets = (rdot & (seam < 0.15) & (recess_bay < 0.5)).astype(np.float32)

    # Heavy multi-directional orbital grime streaks, soot plumes & brushed steel micro-grain!
    macro_var = fbm2(uu * 3.0, vv * 3.0, octaves=4, s=79)
    grime = fbm2(uu * 9.0, vv * 9.0, octaves=5, s=83)
    streak_v = fbm2(uu * 28.0, vv * 4.5, octaves=4, s=107)
    streak_h = fbm2(uu * 4.5, vv * 28.0, octaves=4, s=113)
    soot_mask = np.clip((fbm2(uu * 12.0 + 3.1, vv * 6.0 - 1.7, octaves=4, s=131) - 0.44) * 2.4, 0.0, 1.0)
    # Trailing exhaust grime beneath recessed vents & along seams
    vent_trail = np.clip(
        np.roll(recess_bay, 14, axis=0) * 0.45
        + np.roll(recess_bay, 32, axis=0) * 0.30
        + np.roll(recess_bay, 54, axis=0) * 0.18,
        0.0, 1.0,
    ) * (0.45 + 0.55 * streak_v)
    brush = noise2(uu * 260.0, vv * 36.0, s=127)
    edge_wear = np.clip((bevel1 * 0.85 + bevel2 * 0.45) * (0.45 + 0.75 * grime), 0.0, 1.0)

    # Exact 1:1 Imperial Kuat Durasteel Cool-Grey matching isd.glb's rendered effective albedo
    # (isd.glb Image_0 0.756 * cap_tint Color(0.74, 0.77, 0.82) -> effective sRGB ~0.55..0.62)!
    # Preserves crisp multi-tier panel variation, deep recessed seams/vents & subtle directional orbital grime!
    luma = (
        0.605
        + 0.088 * (h1 - 0.5)
        + 0.048 * (h2 - 0.5)
        + 0.018 * (h3 - 0.5)
        + 0.042 * (macro_var - 0.5)
        + 0.046 * edge_wear
        - 0.215 * seam
        - 0.245 * recess_bay
        + 0.095 * vent_slats
        - 0.072 * grime * (0.55 * streak_v + 0.45 * streak_h)
        - 0.078 * soot_mask * streak_v
        - 0.068 * vent_trail
        + 0.018 * (brush - 0.5)
        + 0.024 * rivets
    )
    # Cool neutral-blue Imperial Kuat durasteel hue matching isd.glb Color(0.74, 0.77, 0.82) (zero beige/warm cast!)
    warm_shift = (h1b - 0.5) * 0.030 + soot_mask * 0.022 + ox_plate * 0.036
    alb_r = np.clip(luma * (0.922 + warm_shift), 0.11, 0.76)
    alb_g = np.clip(luma * (0.968 + warm_shift * 0.20), 0.12, 0.79)
    alb_b = np.clip(luma * (1.045 - warm_shift * 0.40), 0.14, 0.84)

    # Satin Imperial warship durasteel roughness & metallic response matching isd.glb + capital_aztec
    rough = np.clip(
        0.56
        + 0.18 * (h1b - 0.40)
        + 0.12 * (h2 - 0.5)
        + 0.16 * grime * streak_v
        + 0.16 * soot_mask
        + 0.18 * vent_trail
        + 0.22 * recess_bay
        + 0.20 * seam
        + 0.06 * ox_plate
        - 0.18 * edge_wear
        - 0.08 * vent_slats
        - 0.05 * rivets,
        0.26,
        0.86,
    )
    metal = np.clip(
        0.38
        + 0.12 * (h1 - 0.40)
        + 0.14 * edge_wear
        - 0.16 * seam
        - 0.14 * soot_mask
        - 0.12 * grime * streak_v
        - 0.10 * vent_trail
        - 0.08 * ox_plate
        - 0.10 * (recess_bay * (1.0 - vent_slats)),
        0.16,
        0.64,
    )
    ht = np.clip(
        0.54
        + 0.14 * h1
        + 0.08 * h2
        + 0.03 * h3
        - 0.38 * seam
        - 0.28 * recess_bay
        + 0.16 * vent_slats
        + 0.10 * rivets
        + 0.06 * bevel1
        + 0.03 * bevel2
        + 0.02 * (brush - 0.5),
        0.0,
        1.0,
    )
    ao = np.clip(
        0.95
        - 0.42 * seam
        - 0.45 * recess_bay * (1.0 - 0.45 * vent_slats)
        - 0.16 * soot_mask
        - 0.14 * vent_trail
        - 0.08 * grime * streak_v,
        0.24,
        1.0,
    )

    # Crisp tiny Imperial recessed architectural window slits (sharp white & warm-amber!)
    win_row = ((fy1 > 0.46) & (fy1 < 0.488) & (h1b > 0.68) & (recess_bay < 0.5)).astype(np.float32)
    mull = (((uu * 288.0) % 1.0) > 0.36).astype(np.float32)
    w_id = np.floor(uu * 288.0).astype(np.int32)
    w_lit = (_h2(w_id, gy1, 151) > 0.44).astype(np.float32)
    win = win_row * mull * w_lit * (1.0 - seam)
    warm_pick = (_h2(w_id, gy1, 173) > 0.42).astype(np.float32)
    emi_r = win * (0.80 * (1.0 - warm_pick) + 1.00 * warm_pick)
    emi_g = win * (0.92 * (1.0 - warm_pick) + 0.74 * warm_pick)
    emi_b = win * (1.00 * (1.0 - warm_pick) + 0.30 * warm_pick)

    hull_paths = {
        "alb": os.path.join(TEX_DIR, "fd_hull_albedo.jpg"),
        "nrm": os.path.join(TEX_DIR, "fd_hull_normal.jpg"),
        "orm": os.path.join(TEX_DIR, "fd_hull_orm.jpg"),
        "emi": os.path.join(TEX_DIR, "fd_hull_emit.jpg"),
    }
    save_jpg(hull_paths["alb"], np.stack([alb_r * 255, alb_g * 255, alb_b * 255], axis=-1).astype(np.uint8), 88)
    save_jpg(hull_paths["nrm"], make_normal_from_height(ht, strength=9.5), 88)
    save_jpg(hull_paths["orm"], np.stack([ao * 255, rough * 255, metal * 255], axis=-1).astype(np.uint8), 86)
    save_jpg(hull_paths["emi"], np.stack([emi_r * 255, emi_g * 255, emi_b * 255], axis=-1).astype(np.uint8), 86)

    # Windowless armor deck (reuses exact same 2K maps -> zero extra GLB bytes!)
    armor_paths = {
        "alb": hull_paths["alb"],
        "nrm": hull_paths["nrm"],
        "orm": hull_paths["orm"],
    }

    # 2. 1024x1024 Dark Oiled Gunmetal Structure + Industrial Floor Grating / Vents
    M = 1024
    mu = (np.arange(M, dtype=np.float32) + 0.5) / M
    mv = (np.arange(M, dtype=np.float32) + 0.5) / M
    muu, mvv = np.meshgrid(mu, mv)
    dg_x, dg_y, dfx, dfy = _make_irregular_panel_grid(muu, mvv, rows=10, cols=10, seed=211)
    dh = _h2(dg_x, dg_y, 217)
    rib_u = ((muu * 88.0) % 1.0 < 0.32).astype(np.float32)
    rib_v = ((mvv * 28.0) % 1.0 < 0.22).astype(np.float32)
    grate = np.clip(rib_u + rib_v, 0.0, 1.0)
    dseam = ((dfx < 0.028) | (dfx > 0.972) | (dfy < 0.028) | (dfy > 0.972)).astype(np.float32)
    dgrime = fbm2(muu * 12.0, mvv * 12.0, octaves=4, s=223)
    dstreak = fbm2(muu * 24.0, mvv * 5.0, octaves=3, s=239)
    dluma = np.clip(0.24 + 0.115 * grate + 0.055 * (dh - 0.5) - 0.07 * dseam - 0.050 * dgrime * dstreak, 0.08, 0.46)
    d_ht = np.clip(0.32 + 0.38 * grate + 0.09 * dh - 0.28 * dseam, 0.0, 1.0)
    d_rgh = np.clip(0.54 + 0.20 * dgrime * dstreak - 0.18 * grate + 0.16 * dseam, 0.28, 0.84)
    d_met = np.clip(0.50 + 0.12 * grate - 0.18 * dgrime * dstreak - 0.12 * dseam, 0.22, 0.72)
    d_ao = np.clip(0.52 + 0.40 * grate - 0.24 * dseam - 0.08 * dgrime, 0.24, 1.0)
    dark_paths = {
        "alb": os.path.join(TEX_DIR, "fd_dark_albedo.jpg"),
        "nrm": os.path.join(TEX_DIR, "fd_dark_normal.jpg"),
        "orm": os.path.join(TEX_DIR, "fd_dark_orm.jpg"),
    }
    save_jpg(dark_paths["alb"], np.stack([dluma * 0.90 * 255, dluma * 0.96 * 255, dluma * 1.07 * 255], axis=-1).astype(np.uint8), 86)
    save_jpg(dark_paths["nrm"], make_normal_from_height(d_ht, strength=8.8), 86)
    save_jpg(dark_paths["orm"], np.stack([d_ao * 255, d_rgh * 255, d_met * 255], axis=-1).astype(np.uint8), 84)

    # 3. 1024x1024 Weathered Battlefront II Rust-Red / Crimson Shipyard Armor Steel (#72201B)
    cgx, cgy, cfx, cfy = _make_irregular_panel_grid(muu, mvv, rows=6, cols=6, seed=307)
    ch1 = _h2(cgx, cgy, 311)
    cseam = ((cfx < 0.020) | (cfx > 0.980) | (cfy < 0.020) | (cfy > 0.980)).astype(np.float32)
    cedge = ((cfx < 0.056) | (cfx > 0.944) | (cfy < 0.056) | (cfy > 0.944)).astype(np.float32) * (1.0 - cseam)
    cwear_n = fbm2(muu * 18.0, mvv * 18.0, octaves=4, s=313)
    cstreak = fbm2(muu * 30.0, mvv * 5.0, octaves=4, s=331)
    csoot = np.clip((fbm2(muu * 10.0, mvv * 10.0, octaves=4, s=347) - 0.45) * 2.3, 0.0, 1.0)
    # Metallic edge paint-chipping revealing light Kuat durasteel beneath weathered rust-red shipyard armor!
    chip = np.clip(((cwear_n + cedge * 0.45) - 0.66) * 4.0, 0.0, 1.0)
    red_r = (0.50 + 0.08 * (ch1 - 0.5) - 0.14 * cseam - 0.10 * cstreak - 0.08 * csoot) * (1.0 - chip) + 0.64 * chip
    red_g = (0.185 + 0.032 * (ch1 - 0.5) - 0.05 * cseam - 0.04 * cstreak - 0.03 * csoot) * (1.0 - chip) + 0.66 * chip
    red_b = (0.165 + 0.028 * (ch1 - 0.5) - 0.04 * cseam - 0.035 * cstreak - 0.03 * csoot) * (1.0 - chip) + 0.70 * chip
    c_rgh = np.clip(0.58 - 0.24 * chip + 0.16 * cstreak + 0.14 * csoot + 0.20 * cseam, 0.26, 0.86)
    c_met = np.clip(0.28 + 0.26 * chip - 0.14 * cseam - 0.10 * csoot, 0.14, 0.62)
    c_ht = np.clip(0.56 + 0.10 * ch1 - 0.34 * cseam - 0.14 * chip, 0.0, 1.0)
    c_ao = np.clip(0.92 - 0.40 * cseam - 0.14 * cstreak - 0.12 * csoot, 0.34, 1.0)
    crimson_paths = {
        "alb": os.path.join(TEX_DIR, "fd_crimson_albedo.jpg"),
        "nrm": os.path.join(TEX_DIR, "fd_crimson_normal.jpg"),
        "orm": os.path.join(TEX_DIR, "fd_crimson_orm.jpg"),
    }
    save_jpg(crimson_paths["alb"], np.stack([np.clip(red_r * 255, 0, 255), np.clip(red_g * 255, 0, 255), np.clip(red_b * 255, 0, 255)], axis=-1).astype(np.uint8), 86)
    save_jpg(crimson_paths["nrm"], make_normal_from_height(c_ht, strength=8.2), 86)
    save_jpg(crimson_paths["orm"], np.stack([c_ao * 255, c_rgh * 255, c_met * 255], axis=-1).astype(np.uint8), 84)

    # 4. 1024x1024 Rusty-Copper / Oxidized Bronze Industrial Tunnel Coolant Pipe PBR (#5C3220)
    p_band = ((mvv * 10.0) % 1.0)
    weld = ((p_band < 0.035) | (p_band > 0.965)).astype(np.float32)
    p_grime = fbm2(muu * 14.0, mvv * 14.0, octaves=4, s=401)
    p_rust = fbm2(muu * 26.0, mvv * 9.0, octaves=4, s=419)
    p_brush = noise2(muu * 180.0, mvv * 24.0, s=433)
    cop_r = np.clip(0.42 + 0.12 * p_rust - 0.11 * p_grime - 0.12 * weld + 0.035 * p_brush, 0.10, 0.62)
    cop_g = np.clip(0.23 + 0.06 * p_rust - 0.07 * p_grime - 0.08 * weld + 0.02 * p_brush, 0.06, 0.42)
    cop_b = np.clip(0.15 + 0.035 * p_rust - 0.05 * p_grime - 0.05 * weld + 0.01 * p_brush, 0.04, 0.30)
    cop_rgh = np.clip(0.36 + 0.30 * p_grime + 0.16 * p_rust + 0.16 * weld, 0.22, 0.84)
    cop_met = np.clip(0.66 - 0.28 * p_grime - 0.16 * weld, 0.26, 0.82)
    cop_ht = np.clip(0.54 + 0.16 * weld - 0.18 * p_grime + 0.06 * p_rust, 0.0, 1.0)
    cop_ao = np.clip(0.92 - 0.28 * weld - 0.16 * p_grime, 0.38, 1.0)
    copper_paths = {
        "alb": os.path.join(TEX_DIR, "fd_copper_albedo.jpg"),
        "nrm": os.path.join(TEX_DIR, "fd_copper_normal.jpg"),
        "orm": os.path.join(TEX_DIR, "fd_copper_orm.jpg"),
    }
    save_jpg(copper_paths["alb"], np.stack([cop_r * 255, cop_g * 255, cop_b * 255], axis=-1).astype(np.uint8), 86)
    save_jpg(copper_paths["nrm"], make_normal_from_height(cop_ht, strength=7.8), 86)
    save_jpg(copper_paths["orm"], np.stack([cop_ao * 255, cop_rgh * 255, cop_met * 255], axis=-1).astype(np.uint8), 84)

    # Sync freshly baked textures directly into assets/env/fondor_drydock_fd_*.jpg
    env_dir = os.path.dirname(OUT_GLB)
    for grp in (hull_paths, dark_paths, crimson_paths, copper_paths):
        for p_src in grp.values():
            dst_name = "fondor_drydock_" + os.path.basename(p_src)
            p_dst = os.path.join(env_dir, dst_name)
            with open(p_src, "rb") as fs, open(p_dst, "wb") as fd:
                fd.write(fs.read())

    print("Generated Battlefront II Fondor 2K PBR texture suite in %.2fs" % (time.time() - t0))
    return hull_paths, armor_paths, dark_paths, crimson_paths, copper_paths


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


def build_solid_mat(name, base_col, metal=0.82, rough=0.28, emit_col=None, emit_strength=0.0):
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
# Hard-Surface BMesh Helpers (All >= 24 Segments on Curved Forms + Bevels!)
# ---------------------------------------------------------------------------
def add_box_uvs(bm, uv_layer, scale=0.0080):
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            p = loop.vert.co
            if az >= ax and az >= ay:
                loop[uv_layer].uv = (p.x * scale + 0.13, p.y * scale + 0.07)
            elif ax >= ay and ax >= az:
                loop[uv_layer].uv = (p.y * scale + 0.31, p.z * scale + 0.19)
            else:
                loop[uv_layer].uv = (p.x * scale + 0.47, p.z * scale + 0.29)


def bm_chamfer_box(bm, mat4, sx, sy, sz, bevel=0.0, mat_idx=0):
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    for v in verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    if bevel > 1e-4:
        edges = list({e for v in verts for e in v.link_edges})
        ret_b = bmesh.ops.bevel(
            bm, geom=edges, offset=bevel, segments=1, affect="EDGES", clamp_overlap=True
        )
        verts = list({v for v in verts if v.is_valid} | {v for v in ret_b["verts"] if v.is_valid})
    for v in verts:
        v.co = mat4 @ v.co
    for f in {f for v in verts for f in v.link_faces}:
        f.material_index = mat_idx
        f.smooth = True


def bm_strut(bm, p0, p1, w, h=None, mat_idx=0, bevel=0.0, xform=None):
    if h is None:
        h = w
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    length = d.length
    if length < 0.05:
        return
    z_axis = d.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    x_axis = ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    rot = Matrix((
        (x_axis.x, y_axis.x, z_axis.x, 0.0),
        (x_axis.y, y_axis.y, z_axis.y, 0.0),
        (x_axis.z, y_axis.z, z_axis.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    mat4 = Matrix.Translation((p0 + p1) * 0.5) @ rot
    if xform is not None:
        mat4 = xform @ mat4
    bm_chamfer_box(bm, mat4, w, h, length, bevel=bevel, mat_idx=mat_idx)


def bm_cyl_between(bm, p0, p1, r0, r1=None, segs=24, mat_idx=0, xform=None, cap_ends=True):
    if r1 is None:
        r1 = r0
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    length = d.length
    if length < 0.05:
        return
    z_axis = d.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    x_axis = ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    rot = Matrix((
        (x_axis.x, y_axis.x, z_axis.x, 0.0),
        (x_axis.y, y_axis.y, z_axis.y, 0.0),
        (x_axis.z, y_axis.z, z_axis.z, 0.0),
        (0.0, 0.0, 0.0, 1.0),
    ))
    mat4 = Matrix.Translation((p0 + p1) * 0.5) @ rot
    if xform is not None:
        mat4 = xform @ mat4
    ret = bmesh.ops.create_cone(
        bm,
        cap_ends=cap_ends,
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


def bm_pipe_curve(bm, pts, radius, segs=24, mat_idx=4, collar_mat=2, xform=None):
    """Smooth 24-segment industrial curved pipe with bolted flange collars at bends."""
    vpts = [Vector(p) for p in pts]
    if xform is not None:
        vpts = [xform @ p for p in vpts]
    rings = []
    prev_up = Vector((0.0, 0.0, 1.0))
    for i, p in enumerate(vpts):
        if i == 0:
            tang = (vpts[1] - vpts[0]).normalized()
        elif i == len(vpts) - 1:
            tang = (vpts[-1] - vpts[-2]).normalized()
        else:
            tang = ((vpts[i] - vpts[i - 1]).normalized() + (vpts[i + 1] - vpts[i]).normalized()).normalized()
        if abs(tang.dot(prev_up)) > 0.94:
            prev_up = Vector((1.0, 0.0, 0.0)) if abs(tang.x) < 0.9 else Vector((0.0, 1.0, 0.0))
        right = tang.cross(prev_up).normalized()
        up = right.cross(tang).normalized()
        prev_up = up
        ring = [
            bm.verts.new(
                p + (right * math.cos(math.tau * s / segs) + up * math.sin(math.tau * s / segs)) * radius
            )
            for s in range(segs)
        ]
        rings.append(ring)
        if collar_mat is not None and 0 < i < len(vpts) - 1:
            bm_cyl_between(
                bm, p - tang * (radius * 0.42), p + tang * (radius * 0.42),
                radius * 1.26, radius * 1.26, segs=segs, mat_idx=collar_mat
            )
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(segs):
            ns = (s + 1) % segs
            f = bm.faces.new((r0[s], r0[ns], r1[ns], r1[s]))
            f.material_index = mat_idx
            f.smooth = True
    f0 = bm.faces.new(list(reversed(rings[0])))
    f0.material_index = mat_idx
    f0.smooth = True
    f1 = bm.faces.new(rings[-1])
    f1.material_index = mat_idx
    f1.smooth = True


def bm_revolve_arc(bm, profile_rz, ang0, ang1, segs, mat_idx=0, cap_ends=True):
    """Sweep a closed (r, z) polygon profile around Z-axis from ang0 to ang1 (0 rad = -Y!)."""
    # Angle convention: theta=0 points along -Y (Hero Pier Arm #0 -> Godot +Z)!
    # x = r * sin(theta), y = -r * cos(theta)
    n_p = len(profile_rz)
    rings = []
    closed_full = abs((ang1 - ang0) - math.tau) < 1e-4
    n_steps = segs if closed_full else (segs + 1)
    for si in range(n_steps):
        t = float(si) / float(segs)
        th = ang0 + (ang1 - ang0) * t
        s_th = math.sin(th)
        c_th = math.cos(th)
        rings.append([bm.verts.new((r * s_th, -r * c_th, z)) for (r, z) in profile_rz])
    n_quads = segs
    for si in range(n_quads):
        r0 = rings[si]
        r1 = rings[(si + 1) % n_steps] if closed_full else rings[si + 1]
        for pi in range(n_p):
            npi = (pi + 1) % n_p
            f = bm.faces.new((r0[pi], r0[npi], r1[npi], r1[pi]))
            f.material_index = mat_idx
            f.smooth = True
    if not closed_full and cap_ends:
        f_start = bm.faces.new(list(reversed(rings[0])))
        f_start.material_index = mat_idx
        f_start.smooth = True
        f_end = bm.faces.new(rings[-1])
        f_end.material_index = mat_idx
        f_end.smooth = True


def bm_extrude_profile_along_neg_y(bm, profile_xz, y_start, y_end, mat_idx=0, xform=None, cap_ends=True):
    """Extrude closed (x, z) profile from y_start down to y_end (y_start > y_end)."""
    n = len(profile_xz)
    r0 = [bm.verts.new((x, y_start, z)) for (x, z) in profile_xz]
    r1 = [bm.verts.new((x, y_end, z)) for (x, z) in profile_xz]
    if xform is not None:
        for v in r0 + r1:
            v.co = xform @ v.co
    for i in range(n):
        ni = (i + 1) % n
        f = bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
        f.material_index = mat_idx
        f.smooth = True
    if cap_ends:
        f0 = bm.faces.new(list(reversed(r0)))
        f0.material_index = mat_idx
        f0.smooth = True
        f1 = bm.faces.new(r1)
        f1.material_index = mat_idx
        f1.smooth = True


def bm_fuel_tank(bm, p0, p1, radius, mat_body=1, mat_collar=2, xform=None):
    """24-segment pressurized horizontal industrial tank with domed caps & collar bands."""
    p0, p1 = Vector(p0), Vector(p1)
    tang = (p1 - p0).normalized()
    c0 = p0 + tang * (radius * 0.8)
    c1 = p1 - tang * (radius * 0.8)
    bm_cyl_between(bm, c0, c1, radius, radius, segs=24, mat_idx=mat_body, xform=xform)
    for ep, sg in ((c0, -1.0), (c1, 1.0)):
        d1 = ep + tang * (sg * radius * 0.45)
        d2 = ep + tang * (sg * radius * 0.80)
        bm_cyl_between(bm, ep, d1, radius, radius * 0.72, segs=24, mat_idx=mat_body, xform=xform)
        bm_cyl_between(bm, d1, d2, radius * 0.72, radius * 0.22, segs=24, mat_idx=mat_collar, xform=xform)
    for frac in (0.20, 0.50, 0.80):
        cp = c0.lerp(c1, frac)
        bm_cyl_between(bm, cp - tang * 0.9, cp + tang * 0.9, radius * 1.12, radius * 1.12, segs=24, mat_idx=mat_collar, xform=xform)


def bm_geodesic_power_core(bm, center, radius, mat_shell=1, mat_dark=2, mat_glow=9, xform=None):
    """Faceted icosahedral armored shield/power core node (uploaded_media_1 & 2!)."""
    ret = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=radius)
    verts = ret["verts"]
    mat_t = Matrix.Translation(center)
    if xform is not None:
        mat_t = xform @ mat_t
    for v in verts:
        v.co = mat_t @ v.co
    for f in {f for v in verts for f in v.link_faces}:
        f.material_index = mat_shell
        f.smooth = False  # Crisp faceted geodesic armor plates matching uploaded_media_2!

    # Equatorial & polar glowing cyan energy bands + bolted clamping rings (24-seg)
    c_v = Vector(center)
    for dz, rr, m_i in (
        (0.0, radius * 1.05, mat_glow),
        (radius * 0.42, radius * 0.96, mat_dark),
        (-radius * 0.42, radius * 0.96, mat_dark),
    ):
        bm_cyl_between(
            bm,
            c_v + Vector((0.0, 0.0, dz - 0.55)),
            c_v + Vector((0.0, 0.0, dz + 0.55)),
            rr, rr, segs=24, mat_idx=m_i, xform=xform
        )
    # Upper suspension pylon collar anchoring core into tunnel ceiling bay
    bm_cyl_between(
        bm,
        c_v + Vector((0.0, 0.0, radius * 0.82)),
        c_v + Vector((0.0, 0.0, radius * 1.65)),
        radius * 0.42, radius * 0.56, segs=24, mat_idx=mat_dark, xform=xform
    )


def bm_radar_dish_array(bm, base_pos, yaw_rad, tilt_rad, dish_r=60.0):
    """Giant 32-segment Battlefront II parabolic orbital radar/sensor dish on armored swivel pedestal."""
    rot_yaw = Matrix.Rotation(yaw_rad, 4, "Z")
    base_m = Matrix.Translation(base_pos) @ rot_yaw

    # Armored octagonal pedestal base + hydraulic elevation cradle
    bm_cyl_between(bm, (0, 0, -14.0), (0, 0, 14.0), 22.0, 17.5, segs=24, mat_idx=1, xform=base_m)
    bm_cyl_between(bm, (0, 0, 14.0), (0, 0, 26.0), 15.0, 12.0, segs=24, mat_idx=2, xform=base_m)
    for sx in (-1.0, 1.0):
        bm_chamfer_box(bm, base_m @ Matrix.Translation((sx * 12.5, 0.0, 29.0)), 6.5, 22.0, 24.0, bevel=1.2, mat_idx=1)
        bm_cyl_between(bm, (sx * 10.0, 8.0, 16.0), (sx * 10.0, 14.0, 38.0), 2.4, 2.4, segs=24, mat_idx=2, xform=base_m)

    # Tilted parabolic dish coordinate frame (pointing along +Z_local)
    dish_m = base_m @ Matrix.Translation((0.0, 0.0, 42.0)) @ Matrix.Rotation(tilt_rad, 4, "X")

    # Sculpt 32-segment true concave parabolic dish shell (front concave + thick beveled back)
    segs = 32
    rings_r = [0.0, 0.16, 0.34, 0.56, 0.78, 0.94, 1.00]
    depth_k = 0.28 * dish_r
    front_rings = []
    back_rings = []
    for ri, frac in enumerate(rings_r):
        rr = frac * dish_r
        zf = depth_k * (frac * frac)
        zb = zf - (4.8 - 2.6 * frac)
        if ri == 0:
            vf = bm.verts.new(dish_m @ Vector((0.0, 0.0, zf)))
            vb = bm.verts.new(dish_m @ Vector((0.0, 0.0, zb)))
            front_rings.append([vf])
            back_rings.append([vb])
        else:
            fr = []
            br = []
            for s in range(segs):
                a = math.tau * s / segs
                ca, sa = math.cos(a), math.sin(a)
                fr.append(bm.verts.new(dish_m @ Vector((rr * ca, rr * sa, zf))))
                br.append(bm.verts.new(dish_m @ Vector((rr * ca, rr * sa, zb))))
            front_rings.append(fr)
            back_rings.append(br)

    # Center triangle fans (front + back)
    cf = front_rings[0][0]
    cb = back_rings[0][0]
    for s in range(segs):
        ns = (s + 1) % segs
        f1 = bm.faces.new((cf, front_rings[1][s], front_rings[1][ns]))
        f1.material_index = 1
        f1.smooth = True
        f2 = bm.faces.new((cb, back_rings[1][ns], back_rings[1][s]))
        f2.material_index = 2
        f2.smooth = True

    # Parabolic concentric quad strips
    for ri in range(1, len(rings_r) - 1):
        for s in range(segs):
            ns = (s + 1) % segs
            ff = bm.faces.new((front_rings[ri][s], front_rings[ri + 1][s], front_rings[ri + 1][ns], front_rings[ri][ns]))
            ff.material_index = 1 if ri != 3 else 2
            ff.smooth = True
            fb = bm.faces.new((back_rings[ri][s], back_rings[ri][ns], back_rings[ri + 1][ns], back_rings[ri + 1][s]))
            fb.material_index = 2
            fb.smooth = True

    # Thick beveled outer rim closing front to back
    fo = front_rings[-1]
    bo = back_rings[-1]
    for s in range(segs):
        ns = (s + 1) % segs
        frim = bm.faces.new((fo[s], bo[s], bo[ns], fo[ns]))
        frim.material_index = 1
        frim.smooth = True

    # Rear structural radial ribs (8 back trusses reinforcing dish spine)
    for k in range(8):
        a = math.tau * k / 8.0
        p_in = (math.cos(a) * dish_r * 0.14, math.sin(a) * dish_r * 0.14, -5.5)
        p_out = (math.cos(a) * dish_r * 0.94, math.sin(a) * dish_r * 0.94, depth_k * 0.86 - 3.5)
        bm_strut(bm, p_in, p_out, 2.4, 3.6, mat_idx=2, xform=dish_m)

    # Central receiver mast + 3 tripod cantilevered feed struts + glowing emitter tip
    tip_z = depth_k + dish_r * 0.56
    bm_cyl_between(bm, (0, 0, -2.0), (0, 0, tip_z), 3.6, 1.8, segs=24, mat_idx=2, xform=dish_m)
    bm_cyl_between(bm, (0, 0, tip_z - 2.0), (0, 0, tip_z + 5.5), 4.6, 2.2, segs=24, mat_idx=1, xform=dish_m)
    bm_cyl_between(bm, (0, 0, tip_z + 5.5), (0, 0, tip_z + 9.0), 2.4, 0.8, segs=24, mat_idx=9, xform=dish_m)
    for k in range(3):
        a = math.tau * k / 3.0 + 0.35
        anchor = (math.cos(a) * dish_r * 0.72, math.sin(a) * dish_r * 0.72, depth_k * 0.52)
        bm_strut(bm, anchor, (0.0, 0.0, tip_z - 1.5), 1.8, 2.2, mat_idx=2, xform=dish_m)


def bm_antenna_spire(bm, ang_rad, r_root=532.0, length=215.0, z_off=4.0):
    """Multi-stage Battlefront II radial orbital communications spire with dish collars & pods."""
    rot_m = Matrix.Rotation(ang_rad, 4, "Z")
    # Along -Y local (radially outward from ring rim!)
    p0 = (0.0, -r_root, z_off)
    p1 = (0.0, -(r_root + length * 0.38), z_off)
    p2 = (0.0, -(r_root + length * 0.72), z_off)
    p3 = (0.0, -(r_root + length), z_off)
    bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, -(r_root + 12.0), z_off)), 22.0, 28.0, 20.0, bevel=2.0, mat_idx=1)
    bm_cyl_between(bm, p0, p1, 6.2, 4.4, segs=24, mat_idx=1, xform=rot_m)
    bm_cyl_between(bm, p1, p2, 4.2, 2.6, segs=24, mat_idx=2, xform=rot_m)
    bm_cyl_between(bm, p2, p3, 2.4, 0.7, segs=24, mat_idx=1, xform=rot_m)
    # Transverse sensor cross-arms & cylindrical relay pods (matching uploaded_media_9 & 10!)
    for idx_s, frac in enumerate((0.26, 0.48, 0.68)):
        yy = -(r_root + length * frac)
        arm_span = 26.0 - idx_s * 5.0
        bm_cyl_between(bm, (-arm_span, yy, z_off), (arm_span, yy, z_off), 1.8, 1.8, segs=24, mat_idx=2, xform=rot_m)
        bm_cyl_between(bm, (0.0, yy, z_off - arm_span * 0.55), (0.0, yy, z_off + arm_span * 0.55), 1.6, 1.6, segs=24, mat_idx=2, xform=rot_m)
        for sx in (-1.0, 1.0):
            bm_cyl_between(
                bm,
                (sx * arm_span, yy - 6.0, z_off),
                (sx * arm_span, yy + 6.0, z_off),
                4.2 - idx_s * 0.6, 4.2 - idx_s * 0.6, segs=24, mat_idx=1, xform=rot_m
            )
    # Tip beacon
    bm_cyl_between(bm, (0.0, -(r_root + length - 4.0), z_off), (0.0, -(r_root + length + 3.0), z_off), 1.8, 1.8, segs=24, mat_idx=8, xform=rot_m)


def bm_crimson_clamp_pair(bm, ang_rad, r_root=412.0, length=370.0, z_upper=38.0, z_lower=-34.0, has_lower=True):
    """Iconic Battlefront II crimson-red industrial orbital docking clamp gantry boom!"""
    rot_m = Matrix.Rotation(ang_rad, 4, "Z")
    z_list = (z_upper, z_lower) if has_lower else (z_upper,)

    # Heavy root armored junction block anchored cleanly into the circular ring collar
    bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, -(r_root + 16.0), 2.0)), 34.0, 42.0, abs(z_upper - z_lower) + 26.0, bevel=3.0, mat_idx=1)

    for zc in z_list:
        red_len = length * 0.60
        ext_len = length * 0.42
        y_red_mid = -(r_root + red_len * 0.5)
        y_ext_mid = -(r_root + red_len + ext_len * 0.45)

        # Twin parallel weathered CRIMSON-RED heavy beveled armor girder rails (mat_idx=3!)
        for sx in (-1.0, 1.0):
            bm_chamfer_box(
                bm,
                rot_m @ Matrix.Translation((sx * 11.5, y_red_mid, zc)),
                10.5, red_len, 18.0, bevel=1.6, mat_idx=3
            )
            # Upper/lower crimson reinforcing armor spine ribs
            bm_chamfer_box(
                bm,
                rot_m @ Matrix.Translation((sx * 11.5, y_red_mid + 24.0, zc + 10.5)),
                8.2, red_len * 0.72, 4.5, bevel=0.8, mat_idx=3
            )
            # Dark structural recessed channel along girder flank
            bm_chamfer_box(
                bm,
                rot_m @ Matrix.Translation((sx * 17.0, y_red_mid, zc)),
                2.4, red_len * 0.88, 7.2, bevel=0.0, mat_idx=2
            )

        # Cross-bridge crimson armor bulkheads binding twin rails every 44m
        for k in range(5):
            yk = -(r_root + 28.0 + k * (red_len - 40.0) / 4.0)
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, yk, zc)), 29.0, 12.0, 21.0, bevel=1.5, mat_idx=3)
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, yk, zc)), 32.0, 5.0, 10.0, bevel=0.6, mat_idx=2)

        # Hydraulic actuator cylinders driving the telescoping grey steel clamp tips
        for sx in (-1.0, 1.0):
            bm_cyl_between(
                bm,
                (sx * 11.5, -(r_root + red_len - 24.0), zc - 6.0),
                (sx * 11.5, -(r_root + red_len + 36.0), zc - 6.0),
                3.2, 3.2, segs=24, mat_idx=2, xform=rot_m
            )
            # Telescoping light durasteel metallic clamp extension boom (uploaded_media_10 & 11!)
            bm_chamfer_box(
                bm,
                rot_m @ Matrix.Translation((sx * 10.5, y_ext_mid, zc)),
                8.4, ext_len, 12.5, bevel=1.4, mat_idx=1
            )
            # Articulated magnetic docking jaw head at boom tip
            y_tip = -(r_root + red_len + ext_len * 0.88)
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((sx * 10.5, y_tip, zc)), 12.0, 26.0, 16.5, bevel=1.8, mat_idx=1)
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((sx * 10.5, y_tip - 12.5, zc)), 8.0, 5.5, 11.0, bevel=0.6, mat_idx=2)
            # Amber alignment work-lamp strip at clamp tip
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((sx * 10.5, y_tip - 14.5, zc)), 5.0, 2.0, 5.5, bevel=0.0, mat_idx=7)

        # Tip cross-bar linking twin grey clamp heads
        y_tip_bar = -(r_root + red_len + ext_len * 0.72)
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, y_tip_bar, zc)), 22.0, 9.0, 9.0, bevel=0.9, mat_idx=2)

    # Vertical structural stanchion struts tying upper & lower booms near root (uploaded_media_6!)
    if has_lower:
        for yr in (r_root + 52.0, r_root + 135.0):
            for sx in (-1.0, 1.0):
                bm_strut(bm, (sx * 11.5, -yr, z_lower + 8.0), (sx * 11.5, -yr, z_upper - 8.0), 4.2, 5.4, mat_idx=2, xform=rot_m)
            bm_strut(bm, (-11.5, -yr, z_lower + 10.0), (11.5, -yr, z_upper - 10.0), 3.0, 3.6, mat_idx=2, xform=rot_m)


# ---------------------------------------------------------------------------
# Hero Pier Arm #0: HOLLOW FLY-THROUGH TUNNEL + EXTERIOR BF2 ARCHITECTURE
# Extends along -Y (Blender) = +Z (Godot) from Y_b = -415m to Y_b = -1140m!
# ---------------------------------------------------------------------------
def build_hero_pier_arm(bm, is_hero_tunnel=True, ang_rad=0.0):
    rot_m = Matrix.Rotation(ang_rad, 4, "Z")

    y_root = -416.0
    y_tip = -1136.0
    y_len = y_root - y_tip  # 720m
    y_mid = 0.5 * (y_root + y_tip)  # -776.0

    # 1. DORSAL ARMORED FLIGHT DECK SHELL (Z = +27..+56m -> strictly ABOVE tunnel ceiling!)
    dorsal_prof = [
        (-84.0, 28.0),
        (-76.0, 50.0),
        (-54.0, 54.0),
        (-28.0, 44.0),  # Central recessed dorsal flight-deck trough!
        (28.0, 44.0),
        (54.0, 54.0),
        (76.0, 50.0),
        (84.0, 28.0),
        (46.0, 27.5),
        (-46.0, 27.5),
    ]
    bm_extrude_profile_along_neg_y(bm, dorsal_prof, y_root, y_tip, mat_idx=0, xform=rot_m, cap_ends=True)

    # Dorsal deck architectural tiers, recessed hexagonal radiator grates, bridge walkways, crane tracks!
    for k in range(13):
        yk = y_root - 28.0 - k * 54.0
        # Transverse armor deck ribs spanning dorsal spine
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, yk, 49.5)), 154.0, 10.0, 8.5, bevel=1.4, mat_idx=1)
        # Side deck armor coamings
        for sx in (-1.0, 1.0):
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((sx * 68.0, yk + 26.0, 53.5)), 24.0, 42.0, 5.0, bevel=1.0, mat_idx=1)
    # Recessed dark grated deck bays along dorsal shoulders (uploaded_media_11!)
    for y_gr in (-510.0, -685.0, -860.0, -1025.0):
        for sx in (-1.0, 1.0):
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((sx * 64.0, y_gr, 55.2)), 26.0, 62.0, 2.4, bevel=0.4, mat_idx=2)
        # Central dorsal skylight trench bars & illuminated work strips
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, y_gr, 45.2)), 42.0, 74.0, 3.0, bevel=0.5, mat_idx=2)
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, y_gr, 46.8)), 16.0, 56.0, 1.2, bevel=0.0, mat_idx=6)

    # Dorsal command & crane superstructure blocks near pier root & outer third (uploaded_media_10 & 11!)
    bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, -455.0, 66.0)), 96.0, 76.0, 24.0, bevel=3.5, mat_idx=0)
    bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, -455.0, 79.0)), 64.0, 48.0, 11.0, bevel=2.0, mat_idx=1)
    bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, -455.0, 72.0)), 99.0, 54.0, 4.2, bevel=0.0, mat_idx=7)
    for y_sup in (-640.0, -935.0):
        for sx in (-1.0, 1.0):
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((sx * 56.0, y_sup, 62.0)), 26.0, 44.0, 15.0, bevel=2.2, mat_idx=1)
            bm_cyl_between(bm, (sx * 64.0, y_sup, 69.0), (sx * 64.0, y_sup, 92.0), 1.6, 0.7, segs=24, mat_idx=2, xform=rot_m)

    # 2. VENTRAL ARMORED KEEL SHELL (Z = -56..-23m -> strictly BELOW tunnel floor Z=-22m!)
    ventral_prof = [
        (-46.0, -23.0),
        (46.0, -23.0),
        (84.0, -24.0),
        (72.0, -46.0),
        (46.0, -56.0),
        (-46.0, -56.0),
        (-72.0, -46.0),
        (-84.0, -24.0),
    ]
    bm_extrude_profile_along_neg_y(bm, ventral_prof, y_root, y_tip, mat_idx=0, xform=rot_m, cap_ends=True)

    # Ventral structural ribs + glowing cyan cylindrical station-keeping reactor exhaust (uploaded_media_11!)
    for k in range(10):
        yk = y_root - 48.0 - k * 68.0
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, yk, -54.0)), 112.0, 14.0, 10.0, bevel=1.8, mat_idx=1)
    # Giant glowing blue-cyan cylindrical reactor vent beneath pier root (distinctive in uploaded_media_11!)
    bm_cyl_between(bm, (56.0, -438.0, -46.0), (96.0, -438.0, -46.0), 21.0, 18.0, segs=24, mat_idx=2, xform=rot_m)
    bm_cyl_between(bm, (94.0, -438.0, -46.0), (99.0, -438.0, -46.0), 15.0, 15.0, segs=24, mat_idx=9, xform=rot_m)
    bm_cyl_between(bm, (-56.0, -438.0, -46.0), (-92.0, -438.0, -46.0), 18.0, 15.5, segs=24, mat_idx=2, xform=rot_m)
    bm_cyl_between(bm, (-90.0, -438.0, -46.0), (-95.0, -438.0, -46.0), 12.5, 12.5, segs=24, mat_idx=9, xform=rot_m)

    # Exposed curved rusty-copper industrial piping wrapping under outer prow overhang (uploaded_media_6 & 11!)
    for sx in (-1.0, 1.0):
        bm_pipe_curve(
            bm,
            [
                (sx * 48.0, y_tip + 38.0, -34.0),
                (sx * 48.0, y_tip - 8.0, -34.0),
                (sx * 36.0, y_tip - 16.0, -42.0),
                (sx * 18.0, y_tip - 14.0, -46.0),
                (sx * 18.0, y_tip + 14.0, -46.0),
            ],
            radius=4.2, segs=24, mat_idx=4, collar_mat=2, xform=rot_m
        )
        bm_pipe_curve(
            bm,
            [
                (sx * 64.0, y_tip + 46.0, -28.0),
                (sx * 64.0, y_tip - 4.0, -28.0),
                (sx * 52.0, y_tip - 12.0, -36.0),
                (sx * 36.0, y_tip + 10.0, -38.0),
            ],
            radius=3.2, segs=24, mat_idx=4, collar_mat=2, xform=rot_m
        )

    # 3. STARBOARD SIDE WALL (+X = +40..+84m) WITH 4 SCULPTED OCTAGONAL-ARCHED SIDE HANGAR BAYS!
    #    (Uploaded_media_6, 10, 11 hallmark: deep recessed arched portals + ribbed ceilings + landing lip aprons!)
    # Use windowless Mat_FD_ArmorDeck (mat_idx=1) for inner tunnel backing so ZERO exterior windows leak inside!
    bm_chamfer_box(bm, rot_m @ Matrix.Translation((45.0, y_mid, 2.5)), 12.0, y_len, 52.0, bevel=1.2, mat_idx=1)
    # Stepped beveled exterior shoulder & lower belt armor along flank (breaks up boxy silhouette!)
    bm_chamfer_box(bm, rot_m @ Matrix.Translation((79.0, y_mid, 24.5)), 16.0, y_len - 16.0, 11.0, bevel=2.4, mat_idx=1)
    bm_chamfer_box(bm, rot_m @ Matrix.Translation((79.0, y_mid, -21.5)), 16.0, y_len - 16.0, 9.0, bevel=2.2, mat_idx=1)
    hangar_ys = [-535.0, -685.0, -835.0, -995.0]
    # Vertical solid bulkheads between & around the 4 starboard hangar bays
    bulk_ranges = [
        (y_root, -482.0),
        (-588.0, -632.0),
        (-738.0, -782.0),
        (-888.0, -942.0),
        (-1052.0, y_tip),
    ]
    for ya, yb in bulk_ranges:
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((68.0, 0.5 * (ya + yb), 2.5)), 32.0, ya - yb, 46.0, bevel=2.4, mat_idx=1)
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((83.5, 0.5 * (ya + yb), 2.5)), 6.0, max(12.0, (ya - yb) - 10.0), 30.0, bevel=1.4, mat_idx=2)
        # Rows of horizontal cylindrical pressure tanks tucked into flank bays (uploaded_media_6!)
        if (ya - yb) > 40.0:
            for tz in (-9.0, 11.0):
                bm_fuel_tank(bm, (82.0, ya - 8.0, tz), (82.0, yb + 8.0, tz), radius=6.4, mat_body=1, mat_collar=2, xform=rot_m)

    for hy in hangar_ys:
        # Deeply recessed arched/octagonal hangar alcove (dark industrial interior + glowing cyan deck/arch strips!)
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((53.5, hy, 2.0)), 4.0, 88.0, 34.0, bevel=0.0, mat_idx=2)
        # Subtle recessed cool-cyan hangar rear light-band & illuminated bay deck floor (NOT giant blinding white cube!)
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((55.8, hy, 11.5)), 1.6, 78.0, 5.5, bevel=0.0, mat_idx=6)
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((55.8, hy, -9.5)), 1.6, 78.0, 4.5, bevel=0.0, mat_idx=6)
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((68.0, hy, -15.2)), 26.0, 86.0, 1.4, bevel=0.0, mat_idx=6)
        # Cantilevered beveled lower landing apron deck lip jutting outward (uploaded_media_6 & 10!)
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((77.0, hy, -18.5)), 38.0, 96.0, 6.5, bevel=1.8, mat_idx=1)
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((74.0, hy, 20.5)), 32.0, 98.0, 8.5, bevel=1.8, mat_idx=1)
        # Physical interior hangar rib dividers + slender cool-white ceiling ribs (uploaded_media_6!)
        for ri in range(-3, 4):
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((62.0, hy + ri * 12.5, 2.0)), 14.0, 2.4, 31.0, bevel=0.4, mat_idx=1)
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((66.0, hy + ri * 12.5, 15.2)), 18.0, 1.8, 1.8, bevel=0.0, mat_idx=5)
        # Chamfered octagonal arch corner gussets & crisp glowing arch rim posts!
        for sy_p, sg in ((-46.0, 1.0), (46.0, -1.0)):
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((80.0, hy + sy_p, 2.0)), 9.0, 6.5, 36.0, bevel=1.2, mat_idx=1)
            bm_strut(bm, (80.0, hy + sy_p, 9.0), (80.0, hy + sy_p + sg * 12.0, 19.0), 8.0, 5.5, mat_idx=1, xform=rot_m)
            bm_strut(bm, (80.0, hy + sy_p, -6.0), (80.0, hy + sy_p + sg * 12.0, -16.0), 8.0, 5.5, mat_idx=1, xform=rot_m)
            bm_strut(bm, (77.5, hy + sy_p + sg * 2.5, 8.5), (77.5, hy + sy_p + sg * 12.0, 17.2), 2.2, 1.4, mat_idx=5, xform=rot_m)
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((77.5, hy + sy_p + sg * 2.5, 2.0)), 2.0, 1.5, 16.0, bevel=0.0, mat_idx=5)

    # 4. PORT SIDE WALL (-X = -84..-40m):
    #    For Hero Pier Arm #0: CUT 2 GIANT PANORAMIC BEVELED SIDE VIEWING WINDOWS LOOKING OUT ONTO THE DOCKED ISD!!
    #    (Window 1: Y_b in [-750, -610], Window 2: Y_b in [-980, -850], Z in [-14, +18] -- 100% OPEN TO SPACE!)
    if is_hero_tunnel:
        port_solid_segs = [
            (y_root, -610.0),
            (-750.0, -850.0),
            (-980.0, y_tip),
        ]
        for ya, yb in port_solid_segs:
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((-62.0, 0.5 * (ya + yb), 2.5)), 44.0, ya - yb, 52.0, bevel=2.4, mat_idx=1)
            if (ya - yb) > 85.0:
                for tz in (-10.0, 12.0):
                    bm_fuel_tank(bm, (-82.0, ya - 14.0, tz), (-82.0, yb + 14.0, tz), radius=6.4, mat_body=1, mat_collar=2, xform=rot_m)

        # Frame the 2 Giant Panoramic ISD Viewing Bays (uploaded_media_1 & 2!)
        for wy0, wy1 in ((-610.0, -750.0), (-850.0, -980.0)):
            wym = 0.5 * (wy0 + wy1)
            wlen = wy0 - wy1
            # Sculpted dark gunmetal beveled window sill & upper lintel casing
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((-62.0, wym, -19.5)), 44.0, wlen + 4.0, 9.0, bevel=1.6, mat_idx=2)
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((-62.0, wym, 23.0)), 44.0, wlen + 4.0, 9.0, bevel=1.6, mat_idx=2)
            # Sleek, razor-sharp 1.0m recessed glowing white-cyan perimeter LED strip (NOT blinding white wall!)
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((-42.5, wym, 18.0)), 1.4, wlen - 8.0, 1.0, bevel=0.0, mat_idx=5)
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((-42.5, wym, -14.6)), 1.4, wlen - 8.0, 1.0, bevel=0.0, mat_idx=5)
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((-77.5, wym, 18.0)), 1.4, wlen - 8.0, 1.0, bevel=0.0, mat_idx=5)
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((-77.5, wym, -14.6)), 1.4, wlen - 8.0, 1.0, bevel=0.0, mat_idx=5)
            # Diagonal chamfered octagonal window corner gussets + slender glowing vertical corner LEDs
            for wy_e, sgn in ((wy0, -1.0), (wy1, 1.0)):
                bm_chamfer_box(bm, rot_m @ Matrix.Translation((-60.0, wy_e + sgn * 3.0, 2.0)), 40.0, 6.5, 38.0, bevel=1.4, mat_idx=2)
                bm_chamfer_box(bm, rot_m @ Matrix.Translation((-42.5, wy_e + sgn * 6.0, 2.0)), 1.3, 1.1, 21.0, bevel=0.0, mat_idx=5)
                bm_strut(bm, (-52.0, wy_e + sgn * 14.5, 18.5), (-52.0, wy_e + sgn * 4.0, 8.0), 14.0, 4.5, mat_idx=1, xform=rot_m)
                bm_strut(bm, (-52.0, wy_e + sgn * 14.5, -15.0), (-52.0, wy_e + sgn * 4.0, -4.5), 14.0, 4.5, mat_idx=1, xform=rot_m)
                bm_strut(bm, (-42.5, wy_e + sgn * 14.0, 17.6), (-42.5, wy_e + sgn * 5.2, 8.8), 1.3, 1.0, mat_idx=5, xform=rot_m)
                bm_strut(bm, (-42.5, wy_e + sgn * 14.0, -14.2), (-42.5, wy_e + sgn * 5.2, -5.2), 1.3, 1.0, mat_idx=5, xform=rot_m)
            # Sloped grated maintenance deck & cylindrical tank below window sill (strictly |X| >= 27.5m!)
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((-33.0, wym, -19.0)), 11.0, wlen - 10.0, 5.5, bevel=0.8, mat_idx=2)
            bm_fuel_tank(bm, (-31.5, wy0 - 16.0, -16.8), (-31.5, wy1 + 16.0, -16.8), radius=3.4, mat_body=1, mat_collar=2, xform=rot_m)
    else:
        # Piers #1 & #2: solid exterior flanks with mirrored sculpted arched cyan hangar bays!
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((-47.0, y_mid, 2.5)), 16.0, y_len, 52.0, bevel=1.5, mat_idx=1)
        for ya, yb in bulk_ranges:
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((-68.0, 0.5 * (ya + yb), 2.5)), 32.0, ya - yb, 46.0, bevel=2.4, mat_idx=1)
        for hy in hangar_ys:
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((-53.5, hy, 2.0)), 4.0, 88.0, 34.0, bevel=0.0, mat_idx=2)
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((-55.8, hy, 11.5)), 1.6, 78.0, 5.5, bevel=0.0, mat_idx=6)
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((-68.0, hy, -15.2)), 26.0, 86.0, 1.4, bevel=0.0, mat_idx=6)
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((-77.0, hy, -18.5)), 38.0, 96.0, 6.5, bevel=1.8, mat_idx=1)
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((-74.0, hy, 20.5)), 32.0, 98.0, 8.5, bevel=1.8, mat_idx=1)
        # Close outer & inner ends of non-hero piers cleanly with armored bulkhead & glowing recessed bay
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, y_tip + 10.0, 2.5)), 84.0, 20.0, 52.0, bevel=2.5, mat_idx=1)
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, y_tip - 1.5, 2.0)), 48.0, 3.0, 24.0, bevel=0.0, mat_idx=6)
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, y_root - 10.0, 2.5)), 84.0, 20.0, 52.0, bevel=2.5, mat_idx=1)
        return

    # -----------------------------------------------------------------------
    # 5. ICONIC BATTLEFRONT II HERO FLY-THROUGH TUNNEL INTERIOR (uploaded_media_0, 1, 2!)
    #    Strictly keeps flight core |X| < 24.5m, Z in [-16.5, +16.5] 100% OBSTRUCTION-FREE!
    # -----------------------------------------------------------------------

    # 5a. Two Monumental Beveled Octagonal Glowing Entrance/Exit Portals (Y_b = -422 & -1128)
    for yp in (y_root - 6.0, y_tip + 8.0):
        # Upper & lower horizontal portal header/sill beams
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, yp, 25.0)), 88.0, 18.0, 7.5, bevel=1.4, mat_idx=1)
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, yp, -21.0)), 88.0, 18.0, 6.0, bevel=1.2, mat_idx=1)
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, yp, 20.8)), 56.0, 10.0, 2.0, bevel=0.0, mat_idx=5)
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, yp, -17.6)), 56.0, 10.0, 1.8, bevel=0.0, mat_idx=5)
        # Octagonal angled portal cheek chamfers & bright white-cyan LED portal strips (uploaded_media_3!)
        for sx in (-1.0, 1.0):
            bm_strut(bm, (sx * 39.0, yp, 6.0), (sx * 27.0, yp, 23.0), 16.0, 7.0, mat_idx=1, xform=rot_m)
            bm_strut(bm, (sx * 39.0, yp, -4.0), (sx * 27.0, yp, -19.5), 16.0, 7.0, mat_idx=1, xform=rot_m)
            bm_strut(bm, (sx * 37.5, yp, 6.5), (sx * 26.8, yp, 21.0), 3.6, 2.0, mat_idx=5, xform=rot_m)
            bm_strut(bm, (sx * 37.5, yp, -4.5), (sx * 26.8, yp, -17.8), 3.6, 2.0, mat_idx=5, xform=rot_m)
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((sx * 38.0, yp, 1.0)), 3.6, 10.0, 13.0, bevel=0.0, mat_idx=5)
    # Battlefront II exterior pier prow armor relief: dark recessed cheek bays & weathered rust-red armor trim!
    # Strictly positioned outside tunnel bore (|X| >= 44m or Z >= +30m / Z <= -24m)!
    bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, y_tip - 0.8, 35.5)), 128.0, 3.2, 11.0, bevel=1.0, mat_idx=2)
    bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, y_tip - 1.2, 43.2)), 112.0, 2.6, 4.4, bevel=0.6, mat_idx=3)
    bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, y_tip - 0.8, -32.0)), 120.0, 3.2, 9.0, bevel=1.0, mat_idx=2)
    for sx in (-1.0, 1.0):
        # Recessed dark armor casing & weathered rust-red trim framing the outer prow cheeks
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((sx * 64.0, y_tip - 0.8, 3.0)), 32.0, 3.4, 34.0, bevel=1.2, mat_idx=2)
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((sx * 64.0, y_tip - 1.4, 18.0)), 30.0, 2.6, 4.2, bevel=0.6, mat_idx=3)
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((sx * 64.0, y_tip - 1.4, -14.0)), 30.0, 2.6, 4.2, bevel=0.6, mat_idx=3)
        # Longitudinal weathered rust-red shipyard stripe along upper outer pier flank shoulder
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((sx * 82.8, y_mid, 30.5)), 3.2, y_len - 48.0, 4.8, bevel=0.7, mat_idx=3)
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((sx * 82.8, y_mid, -26.5)), 3.2, y_len - 48.0, 4.0, bevel=0.6, mat_idx=2)

    # 5b. 26 Octagonal Sloped Heavy Rib Frames + DIAGONAL WHITE-CYAN LED LIGHT-BAR STRIPS!
    #     (Exact visual signature of uploaded_media_0, 1, 2!)
    for ri in range(26):
        yr = y_root - 28.0 - ri * 26.5
        in_port_window = (-752.0 < yr < -608.0) or (-982.0 < yr < -848.0)

        # Ceiling structural box-beam rib (Z = +25.0..+28.5 -> well above Z=+16.5!)
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, yr, 26.4)), 76.0, 4.8, 4.4, bevel=0.6, mat_idx=2)
        # Floor grated transverse structural beam (Z = -21.8 -> below Z=-16.5!)
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, yr, -21.5)), 74.0, 4.2, 2.8, bevel=0.4, mat_idx=2)

        for sx in (-1.0, 1.0):
            # Skip port (-1.0) rib struts across the 2 open panoramic ISD viewing windows!
            if sx < 0.0 and in_port_window:
                # Overhead lintel console detail with crisp red/white status lights above window (uploaded_media_1!)
                if ri % 2 == 0:
                    bm_chamfer_box(bm, rot_m @ Matrix.Translation((-34.0, yr, 23.0)), 6.0, 12.0, 4.2, bevel=0.5, mat_idx=1)
                    bm_chamfer_box(bm, rot_m @ Matrix.Translation((-30.8, yr, 23.0)), 1.0, 3.6, 1.4, bevel=0.0, mat_idx=8)
                continue

            # Sloped upper & lower octagonal armor ribs (strictly outside |X| >= 26.8m!)
            bm_strut(bm, (sx * 40.5, yr, 4.5), (sx * 27.5, yr, 24.5), 4.6, 5.2, mat_idx=1, xform=rot_m)
            bm_strut(bm, (sx * 40.5, yr, -4.5), (sx * 27.5, yr, -21.0), 4.6, 5.2, mat_idx=1, xform=rot_m)
            # Mid vertical cheek post joining upper & lower diagonal ribs
            bm_chamfer_box(bm, rot_m @ Matrix.Translation((sx * 39.2, yr, 0.0)), 4.6, 4.8, 12.0, bevel=0.5, mat_idx=2)

            # CRISP DIAGONAL WHITE-CYAN LED LIGHT-BAR STRIPS hugging the sloped inner rib faces!
            # (Creates the iconic perspective light-chevron corridor of uploaded_media_0, 1, 2!)
            bm_strut(bm, (sx * 37.8, yr, 4.8), (sx * 26.8, yr, 21.8), 1.6, 1.6, mat_idx=5, xform=rot_m)
            bm_strut(bm, (sx * 37.8, yr, -4.8), (sx * 26.8, yr, -18.8), 1.6, 1.6, mat_idx=5, xform=rot_m)

            # Recessed red/amber Imperial wall status panels every 2nd rib
            if ri % 2 == 0:
                bm_chamfer_box(bm, rot_m @ Matrix.Translation((sx * 36.8, yr + 8.0, 1.0)), 1.2, 3.2, 2.4, bevel=0.0, mat_idx=8)

    # 5c. Industrial Grated Deck Floor Panels & Side Cargo Crates / Fuel Tanks (uploaded_media_1!)
    bm_chamfer_box(bm, rot_m @ Matrix.Translation((0.0, y_mid, -22.2)), 76.0, y_len - 20.0, 1.8, bevel=0.0, mat_idx=2)
    # Subtle structural floor cross-stringers & slender curb edge rails (NO blinding white stripes!)
    for sx_g in (-24.5, 24.5):
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((sx_g, y_mid, -20.8)), 2.2, y_len - 40.0, 1.8, bevel=0.3, mat_idx=1)
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((sx_g * 0.94, y_mid, -21.2)), 0.5, y_len - 50.0, 0.5, bevel=0.0, mat_idx=6)
    # Beveled Imperial cargo crates & cylindrical pressurized deck tanks along side maintenance ledges
    crate_specs = [
        (29.5, -520.0, 6.5, 13.0, 4.8),
        (30.0, -650.0, 5.8, 11.0, 4.4),
        (29.5, -790.0, 6.4, 14.0, 5.0),
        (30.2, -940.0, 5.6, 10.5, 4.4),
        (-29.8, -515.0, 6.2, 12.0, 4.6),
        (-29.5, -800.0, 6.4, 13.5, 4.8),
        (-30.0, -1045.0, 5.8, 11.0, 4.4),
    ]
    for cx, cy, sx_c, sy_c, sz_c in crate_specs:
        bm_chamfer_box(bm, rot_m @ Matrix.Translation((cx, cy, -21.2 + sz_c * 0.5)), sx_c, sy_c, sz_c, bevel=0.55, mat_idx=1)
    # Horizontal side fuel silos along starboard lower deck ledge (|X| = 31.5m -> strictly clear of |X|<24.5!)
    for ty0, ty1 in ((-545.0, -625.0), (-820.0, -905.0), (-995.0, -1075.0)):
        bm_fuel_tank(bm, (32.0, ty0, -17.5), (32.0, ty1, -17.5), radius=3.5, mat_body=4, mat_collar=2, xform=rot_m)

    # 5d. MASSIVE CURVED RUSTY-COPPER OVERHEAD & SIDE COOLANT PIPES (24-seg smooth elbows + bolted collars!)
    #     (Iconic uploaded_media_1 & 2 foreground/ceiling centerpiece! All pipes strictly Z >= +19.5m or |X| >= 28.5m!)
    pipe_bay_ys = [-495.0, -590.0, -680.0, -785.0, -895.0, -1010.0, -1085.0]
    for idx_p, yp in enumerate(pipe_bay_ys):
        # Sweeping chunky overhead twin copper S-curve pipe arches descending from ceiling into upper wall manifolds
        for sx in (-1.0, 1.0):
            bm_pipe_curve(
                bm,
                [
                    (sx * 8.5, yp, 28.0),
                    (sx * 8.5, yp, 22.8),
                    (sx * 16.0, yp - 6.0, 21.6),
                    (sx * 24.5, yp - 6.0, 21.8),
                    (sx * 32.0, yp, 24.5),
                ],
                radius=3.15, segs=24, mat_idx=4, collar_mat=2, xform=rot_m
            )
            # Longitudinal copper header pipes connecting adjacent ceiling arches
            if idx_p < len(pipe_bay_ys) - 1:
                y_next = pipe_bay_ys[idx_p + 1]
                bm_cyl_between(
                    bm,
                    (sx * 16.5, yp, 22.8),
                    (sx * 16.5, y_next, 22.8),
                    2.6, 2.6, segs=24, mat_idx=4, xform=rot_m
                )
        # Diagonal side copper pipe elbows hugging lower sloped alcove on starboard (+X) & solid port walls
        bm_pipe_curve(
            bm,
            [
                (35.5, yp + 14.0, -17.5),
                (31.5, yp + 6.0, -14.5),
                (31.5, yp - 6.0, -14.5),
                (35.5, yp - 14.0, -17.5),
            ],
            radius=2.5, segs=24, mat_idx=4, collar_mat=2, xform=rot_m
        )
        if not (-755.0 < yp < -605.0) and not (-985.0 < yp < -845.0):
            bm_pipe_curve(
                bm,
                [
                    (-35.5, yp + 14.0, -17.5),
                    (-31.5, yp + 6.0, -14.5),
                    (-31.5, yp - 6.0, -14.5),
                    (-35.5, yp - 14.0, -17.5),
                ],
                radius=2.5, segs=24, mat_idx=4, collar_mat=2, xform=rot_m
            )

    # 5e. 2 SUSPENDED FACETED GEODESIC SPHERICAL POWER CORE NODES (uploaded_media_1 & 2!)
    #     Centered at X=0, Z=+23.8m, radius=6.4m -> bottom at Z=+17.4m -> 100% clear of [-16.5, +16.5] bore!
    for y_core in (-680.0, -915.0):
        bm_geodesic_power_core(
            bm, (0.0, y_core, 23.8), radius=6.4,
            mat_shell=1, mat_dark=2, mat_glow=9, xform=rot_m
        )
        # Twin massive curved rusty-copper coolant feed pipes plunging straight into each power core!
        for sx in (-1.0, 1.0):
            bm_pipe_curve(
                bm,
                [
                    (sx * 24.5, y_core + 20.0, 27.0),
                    (sx * 15.5, y_core + 11.0, 23.2),
                    (sx * 6.0, y_core, 23.2),
                ],
                radius=3.3, segs=24, mat_idx=4, collar_mat=2, xform=rot_m
            )
            bm_pipe_curve(
                bm,
                [
                    (sx * 24.5, y_core - 20.0, 27.0),
                    (sx * 15.5, y_core - 11.0, 23.2),
                    (sx * 6.0, y_core, 23.2),
                ],
                radius=3.3, segs=24, mat_idx=4, collar_mat=2, xform=rot_m
            )


# ---------------------------------------------------------------------------
# Assemble Complete Battlefront II Fondor Orbital Shipyard Drydock
# Material Slots:
#   0 = Mat_FD_DurasteelHull  (2K PBR + subtle architectural window slits)
#   1 = Mat_FD_ArmorDeck      (2K PBR windowless brushed durasteel)
#   2 = Mat_FD_DarkStructure  (1K PBR dark gunmetal trusses, grates, vents)
#   3 = Mat_FD_CrimsonClamp   (1K PBR weathered Imperial shipyard crimson steel #8C2420)
#   4 = Mat_FD_CopperPipe     (1K PBR oxidized rusty-copper coolant pipes #6E3E2A)
#   5 = Mat_FD_TunnelLED      (Emissive crisp white-cyan diagonal LED ribs & portal trim)
#   6 = Mat_FD_HangarGlow     (Emissive cool cyan-white ring aperture & pier hangar bays)
#   7 = Mat_FD_WarmWindow     (Emissive warm golden-amber terrace window bands & work lamps)
#   8 = Mat_FD_StatusRed      (Emissive Imperial red status beacons & console indicators)
#   9 = Mat_FD_ReactorCyan    (Emissive intense ion-cyan reactor vents & core bands)
# ---------------------------------------------------------------------------
def build_fondor_drydock(mats):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    # -----------------------------------------------------------------------
    # 1. CENTRAL CIRCULAR SLOPED-CRATER ORBITAL RING HUB (48 segments!)
    #    IMPORTANT: At angle = 0 deg (Hero Pier Arm #0), we leave a clean open
    #    recessed ramp slot ([-7.8 deg, +7.8 deg], width ~55..110m) ABOVE Z=-21m
    #    so fighters exit Hero Pier Arm #0's inner portal straight across the
    #    cantilevered landing pad (uploaded_media_3) into the open central hole!
    # -----------------------------------------------------------------------
    slot_half_ang = math.radians(8.2)
    ring_ang_start = slot_half_ang
    ring_ang_end = math.tau - slot_half_ang

    # Upper Sloped Crater Dish Profile (r = 195m -> 426m, gracefully sloping up to rim!)
    # Matches uploaded_media_3, 9, 10, 11!
    upper_ring_prof = [
        (195.0, 20.0),
        (208.0, 26.0),
        (220.0, 26.0),
        (232.0, 22.0),  # Inner recessed service moat step
        (285.0, 38.0),  # Sloped concave crater deck tier 1
        (294.0, 46.0),  # Stepped terrace wall (hosts warm golden window bands!)
        (366.0, 62.0),  # Sloped concave crater deck tier 2
        (378.0, 74.0),  # Outer raised ring parapet wall
        (418.0, 74.0),  # Flat armored outer ring crown
        (428.0, 56.0),  # Outer beveled perimeter drop
        (428.0, -24.0), # Outer lower structural skirt
        (206.0, -24.0), # Inner structural belly bridge
        (195.0, -18.0),
    ]
    # Sweep main upper crater ring around 343.6 deg (leaving 16.4 deg open ramp slot at Pier #0!)
    bm_revolve_arc(bm, upper_ring_prof, ring_ang_start, ring_ang_end, segs=46, mat_idx=0, cap_ends=True)

    # Full 360-deg lower structural ring keel BELOW Z = -22m (so ring is structurally unbroken under the ramp slot!)
    lower_keel_prof = [
        (195.0, -22.5),
        (428.0, -22.5),
        (416.0, -58.0),
        (345.0, -68.0),
        (265.0, -62.0),
        (208.0, -48.0),
        (195.0, -38.0),
    ]
    bm_revolve_arc(bm, lower_keel_prof, 0.0, math.tau, segs=48, mat_idx=0, cap_ends=True)

    # Recessed Ramp Floor & Cantilevered Octagonal Landing Pad inside the 0-deg Crater Slot (uploaded_media_3!)
    bm_chamfer_box(bm, Matrix.Translation((0.0, -308.0, -22.5)), 118.0, 226.0, 4.0, bevel=0.8, mat_idx=2)
    # Cantilevered octagonal landing deck jutting slightly into crater floor edge (Z = -21.0, safely below Z=-16.5!)
    bm_chamfer_box(bm, Matrix.Translation((0.0, -248.0, -20.2)), 62.0, 72.0, 4.2, bevel=1.8, mat_idx=1)
    bm_chamfer_box(bm, Matrix.Translation((0.0, -248.0, -20.8)), 66.0, 52.0, 3.0, bevel=0.8, mat_idx=2)
    for sx in (-28.0, 28.0):
        for sy_b in (-216.0, -280.0):
            bm_chamfer_box(bm, Matrix.Translation((sx, sy_b, -17.8)), 3.0, 3.0, 1.4, bevel=0.0, mat_idx=8)
    # Sloped flanking bevel walls lining the open crater ramp slot (|X| = 48..70m -> clear of |X|<24.5!)
    for sx in (-1.0, 1.0):
        bm_chamfer_box(bm, Matrix.Translation((sx * 58.0, -315.0, 14.0)), 18.0, 206.0, 74.0, bevel=3.0, mat_idx=1)
        for yi_l in range(6):
            bm_chamfer_box(bm, Matrix.Translation((sx * 47.0, -238.0 - yi_l * 30.0, -17.2)), 3.2, 12.0, 2.2, bevel=0.0, mat_idx=5)

    # 2. INNER CIRCULAR APERTURE BRIGHT CYAN-WHITE PANORAMIC DOCKING BAYS (uploaded_media_10 & 11!)
    #    Tall curved cyan-white illuminated panoramic bays clearly gleaming from establishing & top views!
    inner_glow_prof = [
        (196.5, -18.0),
        (196.5, 22.0),
        (202.0, 22.0),
        (202.0, -18.0),
    ]
    bm_revolve_arc(bm, inner_glow_prof, ring_ang_start + 0.04, ring_ang_end - 0.04, segs=44, mat_idx=6, cap_ends=True)

    # Upper & lower crisp dark gunmetal framing collars + bright cyan inner ring lip trim
    for z_lip in (-19.0, 23.0):
        lip_prof = [
            (190.5, z_lip - 3.2),
            (190.5, z_lip + 3.2),
            (206.0, z_lip + 3.2),
            (206.0, z_lip - 3.2),
        ]
        bm_revolve_arc(bm, lip_prof, ring_ang_start, ring_ang_end, segs=46, mat_idx=2, cap_ends=True)
    # Recessed horizontal cyan-white gallery deck strip along mid-height of inner ring aperture
    mid_strip_prof = [
        (193.0, -1.8),
        (193.0, 1.8),
        (198.0, 1.8),
        (198.0, -1.8),
    ]
    bm_revolve_arc(bm, mid_strip_prof, ring_ang_start + 0.04, ring_ang_end - 0.04, segs=44, mat_idx=2, cap_ends=True)

    # 36 vertical structural bay divider mullions around inner glowing aperture + refined recessed warm terrace windows!
    for k in range(36):
        th = math.tau * k / 36.0
        if abs(th) < slot_half_ang + 0.04 or abs(th - math.tau) < slot_half_ang + 0.04:
            continue
        rm = Matrix.Rotation(th, 4, "Z")
        if k % 3 == 0:
            bm_chamfer_box(bm, rm @ Matrix.Translation((0.0, -195.0, 2.0)), 14.0, 12.0, 44.0, bevel=1.5, mat_idx=1)
        else:
            bm_chamfer_box(bm, rm @ Matrix.Translation((0.0, -194.5, 2.0)), 4.2, 6.0, 40.0, bevel=0.5, mat_idx=2)

        # Radial armored deck ribs sweeping up the sloped concave crater dish (uploaded_media_3 & 10!)
        bm_strut(bm, (0.0, -220.0, 26.0), (0.0, -418.0, 74.5), 7.5, 6.5, mat_idx=1, bevel=0.8, xform=rm)
        # Subtle slender warm-amber terrace window slits tucked cleanly under dark overhanging brows (uploaded_media_3!)
        if k % 2 == 0:
            bm_chamfer_box(bm, rm @ Matrix.Translation((0.0, -290.5, 41.0)), 28.0, 3.0, 2.0, bevel=0.0, mat_idx=7)
            bm_chamfer_box(bm, rm @ Matrix.Translation((0.0, -372.5, 66.5)), 34.0, 3.0, 2.2, bevel=0.0, mat_idx=7)
        # Stepped armor louver fin blocks crowning outer ring parapet at r=404m (uploaded_media_3!)
        bm_chamfer_box(bm, rm @ Matrix.Translation((0.0, -402.0, 79.0)), 14.0, 26.0, 10.0, bevel=1.4, mat_idx=1)

    # 2 Secondary Cantilevered Crater Landing Pads + Recessed Hangar Portals at 120 deg & 240 deg (uploaded_media_3!)
    for pad_deg in (120.0, 240.0):
        pm = Matrix.Rotation(math.radians(pad_deg), 4, "Z")
        bm_chamfer_box(bm, pm @ Matrix.Translation((0.0, -268.0, 32.0)), 58.0, 64.0, 10.0, bevel=2.0, mat_idx=1)
        bm_chamfer_box(bm, pm @ Matrix.Translation((0.0, -328.0, 48.0)), 52.0, 24.0, 22.0, bevel=1.8, mat_idx=2)
        bm_chamfer_box(bm, pm @ Matrix.Translation((0.0, -316.0, 46.0)), 38.0, 4.0, 14.0, bevel=0.0, mat_idx=6)

    # -----------------------------------------------------------------------
    # 3. 3 SWEEPING OUTER FAN-DECK APRONS (between pier berth notches!)
    #    Centered at 60 deg, 180 deg, 300 deg, each spanning 64 deg (r=422..546m)
    #    Matches exact notched circular blueprint in uploaded_media_9, 10, 11!
    # -----------------------------------------------------------------------
    apron_prof = [
        (420.0, 48.0),
        (536.0, 44.0),
        (548.0, 32.0),
        (548.0, -24.0),
        (532.0, -40.0),
        (420.0, -46.0),
    ]
    for apron_deg in (60.0, 180.0, 300.0):
        a0 = math.radians(apron_deg - 31.0)
        a1 = math.radians(apron_deg + 31.0)
        bm_revolve_arc(bm, apron_prof, a0, a1, segs=12, mat_idx=0, cap_ends=True)

        # Radial armored deck ribs, recessed vent trenches & perimeter docking teeth on each fan apron
        for si in range(7):
            th = a0 + (a1 - a0) * (si + 0.5) / 7.0
            rm = Matrix.Rotation(th, 4, "Z")
            bm_chamfer_box(bm, rm @ Matrix.Translation((0.0, -482.0, 49.5)), 12.0, 110.0, 7.0, bevel=1.2, mat_idx=1)
            if si % 2 == 1:
                bm_chamfer_box(bm, rm @ Matrix.Translation((0.0, -478.0, 46.2)), 26.0, 88.0, 4.0, bevel=0.5, mat_idx=2)
            # Outer rim docking bumper teeth
            bm_chamfer_box(bm, rm @ Matrix.Translation((0.0, -549.0, 10.0)), 14.0, 12.0, 44.0, bevel=1.4, mat_idx=1)

        # 2 Long Radial Communication Antenna Spires per apron (6 total -> uploaded_media_8, 9, 10!)
        bm_antenna_spire(bm, math.radians(apron_deg - 11.0), r_root=542.0, length=215.0, z_off=8.0)
        bm_antenna_spire(bm, math.radians(apron_deg + 11.0), r_root=542.0, length=205.0, z_off=8.0)

    # -----------------------------------------------------------------------
    # 4. 3 GIANT PARABOLIC RADAR / SENSOR DISH ARRAYS (r_dish = 60m, 32-seg!)
    #    Mounted on outer ring parapet flanking the 3 berths (uploaded_media_9, 10, 11!)
    # -----------------------------------------------------------------------
    radar_specs = [
        # (ring_angle_deg, dish_yaw_deg, dish_tilt_deg)
        (-34.0, -14.0, 62.0),   # Hero dish right behind Docked ISD #0 (uploaded_media_10 & 11!)
        (88.0, 112.0, 58.0),    # Far starboard ring dish
        (206.0, 224.0, 64.0),   # Far rear ring dish
    ]
    for r_deg, y_deg, t_deg in radar_specs:
        th = math.radians(r_deg)
        r_mount = 408.0
        pos = Vector((r_mount * math.sin(th), -r_mount * math.cos(th), 74.0))
        bm_radar_dish_array(bm, pos, math.radians(y_deg), math.radians(t_deg), dish_r=60.0)

    # -----------------------------------------------------------------------
    # 5. 3 MONUMENTAL RADIAL DRYDOCK PIER ARMS (0 deg = HERO FLY-THROUGH TUNNEL!)
    # -----------------------------------------------------------------------
    build_hero_pier_arm(bm, is_hero_tunnel=True, ang_rad=0.0)
    build_hero_pier_arm(bm, is_hero_tunnel=False, ang_rad=math.radians(120.0))
    build_hero_pier_arm(bm, is_hero_tunnel=False, ang_rad=math.radians(240.0))

    # -----------------------------------------------------------------------
    # 6. 12 MASSIVE CRIMSON-RED INDUSTRIAL DOCKING CLAMP BOOMS!
    #    Flanking BOTH sides of all 3 pier roots inside the berth notches!
    #    Berth #0 (-15 deg & -23.5 deg): Upper Z=+54m & Lower Z=-44m lock around Docked ISD #0!
    #    Berth #0-East (+15 deg & +23.5 deg): Iconic open twin crimson clamp gantry (uploaded_media_11!)
    # -----------------------------------------------------------------------
    for pier_deg in (0.0, 120.0, 240.0):
        # Port side (-X) berth clamps (Berth #0 clamps around Docked ISD #0!)
        bm_crimson_clamp_pair(bm, math.radians(pier_deg - 15.0), r_root=414.0, length=375.0, z_upper=56.0, z_lower=-46.0, has_lower=True)
        bm_crimson_clamp_pair(bm, math.radians(pier_deg - 23.5), r_root=414.0, length=355.0, z_upper=56.0, z_lower=-46.0, has_lower=True)
        # Starboard side (+X) open berth clamps (distinctive foreground red clamps in uploaded_media_10 & 11!)
        bm_crimson_clamp_pair(bm, math.radians(pier_deg + 15.5), r_root=414.0, length=365.0, z_upper=38.0, z_lower=-36.0, has_lower=True)
        bm_crimson_clamp_pair(bm, math.radians(pier_deg + 23.5), r_root=414.0, length=340.0, z_upper=38.0, z_lower=-36.0, has_lower=True)

    # -----------------------------------------------------------------------
    # 7. HARD PROGRAMMATIC FLY-THROUGH TUNNEL CLEARANCE ASSERTION!
    #    Verify ZERO vertices intrude into the full 1,330m straight flight bore:
    #    |X| < 24.0m, Z_b in [-16.0, +16.0], Y_b in [-1145.0, +185.0]
    #    AND verify ZERO vertices block the 2 panoramic ISD side viewing windows!
    # -----------------------------------------------------------------------
    intruding_bore = []
    for v in bm.verts:
        p = v.co
        if -1145.0 <= p.y <= 185.0 and abs(p.x) < 24.0 and -16.0 < p.z < 16.0:
            intruding_bore.append((round(p.x, 2), round(p.y, 2), round(p.z, 2)))
    print("TUNNEL BORE CLEARANCE CHECK: intruding_verts=%d (box |X|<24m, Z in [-16,+16], Y_b in [-1145,+185])" % len(intruding_bore))
    if intruding_bore:
        print("FIRST INTRUDERS:", intruding_bore[:10])
    assert len(intruding_bore) == 0, "Found %d vertices intruding into fly-through tunnel bore!" % len(intruding_bore)

    # Verify panoramic viewing windows on Port (-X) side are wide open
    win_intr = []
    for v in bm.verts:
        p = v.co
        in_w1 = (-738.0 <= p.y <= -622.0)
        in_w2 = (-968.0 <= p.y <= -862.0)
        if (in_w1 or in_w2) and (-88.0 <= p.x <= -34.0) and (-12.5 < p.z < 16.0):
            win_intr.append((round(p.x, 2), round(p.y, 2), round(p.z, 2)))
    print("PANORAMIC ISD WINDOW CHECK: intruding_verts=%d" % len(win_intr))
    assert len(win_intr) == 0, "Found %d vertices blocking panoramic ISD windows!" % len(win_intr)

    # Scale entire orbital shipyard to true Battlefront II monumental capital-docking scale (2.15x = ~4.9 km span!)
    # So 1,548m radial piers, 103m x 69m fly-through tunnel & 173m-tall crimson clamp jaws comfortably dock
    # MULTIPLE full-sized 880m Imperial Star Destroyers simultaneously with zero clipping!
    SHIPYARD_WORLD_SCALE = 2.15
    bmesh.ops.scale(
        bm,
        vec=(SHIPYARD_WORLD_SCALE, SHIPYARD_WORLD_SCALE, SHIPYARD_WORLD_SCALE),
        verts=bm.verts,
    )

    # Generate crisp 1:1-meter triplanar box UVs AFTER monumental scaling (zero texture stretching!), triangulate, normals
    add_box_uvs(bm, uv_layer, scale=0.0072)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    tri_count = len(bm.faces)
    vert_count = len(bm.verts)
    print("Sculpted BF2 Fondor Orbital Shipyard: verts=%d, tris=%d" % (vert_count, tri_count))

    mesh = bpy.data.meshes.new("Fondor_BF2_Orbital_Shipyard")
    bm.to_mesh(mesh)
    bm.free()
    for m in mats:
        mesh.materials.append(m)

    obj = bpy.data.objects.new("Fondor_BF2_Orbital_Shipyard", mesh)
    bpy.context.scene.collection.objects.link(obj)
    mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    mod.split_angle = math.radians(36.0)
    return obj, tri_count


def export_glb(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_yup=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_jpeg_quality=85,
    )
    sz_mb = os.path.getsize(OUT_GLB) / (1024.0 * 1024.0)
    print("Exported %s (%.2f MB)" % (OUT_GLB, sz_mb))
    return sz_mb


def main():
    t0 = time.time()
    clear_scene()
    if not os.path.exists(OUT_PLANET):
        generate_fondor_planet_globe()
    hull_p, armor_p, dark_p, crimson_p, copper_p = generate_fondor_textures()

    mats = [
        build_pbr_mat("Mat_FD_DurasteelHull", hull_p, emit_strength=2.5, normal_strength=1.35),
        build_pbr_mat("Mat_FD_ArmorDeck", armor_p, emit_strength=0.0, normal_strength=1.35),
        build_pbr_mat("Mat_FD_DarkStructure", dark_p, emit_strength=0.0, normal_strength=1.35),
        build_pbr_mat("Mat_FD_CrimsonClamp", crimson_p, emit_strength=0.0, normal_strength=1.30),
        build_pbr_mat("Mat_FD_CopperPipe", copper_p, emit_strength=0.0, normal_strength=1.25),
        build_solid_mat("Mat_FD_TunnelLED", (0.86, 0.96, 1.0), metal=0.1, rough=0.15, emit_col=(0.82, 0.95, 1.0), emit_strength=4.8),
        build_solid_mat("Mat_FD_HangarGlow", (0.58, 0.88, 1.0), metal=0.1, rough=0.18, emit_col=(0.48, 0.86, 1.0), emit_strength=3.8),
        build_solid_mat("Mat_FD_WarmWindow", (1.0, 0.78, 0.42), metal=0.1, rough=0.22, emit_col=(1.0, 0.72, 0.30), emit_strength=3.8),
        build_solid_mat("Mat_FD_StatusRed", (1.0, 0.24, 0.16), metal=0.1, rough=0.20, emit_col=(1.0, 0.20, 0.14), emit_strength=4.4),
        build_solid_mat("Mat_FD_ReactorCyan", (0.34, 0.88, 1.0), metal=0.1, rough=0.15, emit_col=(0.24, 0.84, 1.0), emit_strength=6.2),
    ]

    obj, tri_count = build_fondor_drydock(mats)
    sz_mb = export_glb(obj)

    # Save local coordinate manifest for Godot wiring (Godot X=X_b, Y=Z_b, Z=-Y_b, scaled by 2.15x)
    sc = 2.15
    manifest = {
        "shipyard_world_scale": sc,
        "tri_count": tri_count,
        "glb_mb": round(sz_mb, 2),
        "ring_inner_r": round(195.0 * sc, 1),
        "ring_outer_r": round(428.0 * sc, 1),
        "apron_outer_r": round(548.0 * sc, 1),
        "pier_tip_z_godot": round(1136.0 * sc, 1),
        "tunnel_entry_outer_local_godot": [0.0, 0.0, round(1128.0 * sc, 1)],
        "tunnel_mid_local_godot": [0.0, 0.0, round(775.0 * sc, 1)],
        "tunnel_exit_inner_local_godot": [0.0, 0.0, round(422.0 * sc, 1)],
        "tunnel_clear_width": round(48.0 * sc, 1),
        "tunnel_clear_height": round(32.0 * sc, 1),
        "power_cores_local_godot": [[0.0, round(22.8 * sc, 1), round(680.0 * sc, 1)], [0.0, round(22.8 * sc, 1), round(915.0 * sc, 1)]],
        "panoramic_windows_z_godot": [[round(610.0 * sc, 1), round(750.0 * sc, 1)], [round(850.0 * sc, 1), round(980.0 * sc, 1)]],
    }
    man_path = os.path.join(SCRATCH_DIR, "fondor_manifest.json")
    with open(man_path, "w", encoding="ascii") as f:
        json.dump(manifest, f, indent=2)
    print("DONE in %.2fs -> manifest: %s" % (time.time() - t0, man_path))


if __name__ == "__main__":
    main()
