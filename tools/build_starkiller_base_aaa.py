# Build AAA Film-Reference Starkiller Base (Ilum) in Blender 5.3.1
# Reference: Star Wars Episode VII The Force Awakens - orbital Ilum with deeply
# carved equatorial trench, recessed Thermal Oscillator spires, and monumental
# recessed circular Weapon Aperture cavity.
# Exports: C:\Users\roese\Documents\godot-squadrons\assets\og\starkiller_base.glb (<= 4.5 MB)
# Renders:
#   <scratch>\audit_builder_b\starkiller_base_orbit.png
#   <scratch>\audit_builder_b\starkiller_base_aperture_closeup.png
# Strictly 7-bit ASCII.

import os
import math
import time
import numpy as np
from PIL import Image
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler

ROOT_DIR = r"C:\Users\roese\Documents\godot-squadrons"
OUT_GLB = os.path.join(ROOT_DIR, "assets", "og", "starkiller_base.glb")
SCRATCH_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch"
)
AUDIT_DIR = os.path.join(SCRATCH_DIR, "audit_builder_b")
TEX_DIR = os.path.join(AUDIT_DIR, "tex_tmp")
os.makedirs(TEX_DIR, exist_ok=True)

PLANET_R = 36.4             # Diameter 72.8 matching existing starkiller_base.glb (72.89)
PITCH_DEG = 26.0            # Axial pitch so front equator & aperture face Godot camera (+Z, +Y)
TRENCH_HALF_LAT = 0.088     # ~5.04 deg half-width (~10.1 deg carved equatorial canyon)
APERTURE_HALF_ANG = 0.220   # ~12.6 deg half-angle (~22.0% planet diameter recessed dish)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def save_jpg(path, arr_u8, quality=82):
    Image.fromarray(arr_u8, mode="RGB").save(path, format="JPEG", quality=quality, subsampling=2, optimize=True)


# ---------------------------------------------------------------------------
# Fast Vectorized 3D Value Noise + FBM + Ridged Multifractal on Unit Sphere
# ---------------------------------------------------------------------------
def _make_perm(seed=7707):
    rng = np.random.default_rng(seed)
    p = np.arange(256, dtype=np.int32)
    rng.shuffle(p)
    return np.concatenate([p, p])


PERM = _make_perm(7707)


def _hash3(ix, iy, iz):
    h = PERM[(PERM[(PERM[ix & 255] + (iy & 255)) & 255] + (iz & 255)) & 255]
    return h.astype(np.float32) * (1.0 / 255.0)


def noise3(x, y, z):
    ix = np.floor(x).astype(np.int32)
    iy = np.floor(y).astype(np.int32)
    iz = np.floor(z).astype(np.int32)
    fx = x - ix
    fy = y - iy
    fz = z - iz
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    uz = fz * fz * (3.0 - 2.0 * fz)

    c000 = _hash3(ix, iy, iz)
    c100 = _hash3(ix + 1, iy, iz)
    c010 = _hash3(ix, iy + 1, iz)
    c110 = _hash3(ix + 1, iy + 1, iz)
    c001 = _hash3(ix, iy, iz + 1)
    c101 = _hash3(ix + 1, iy, iz + 1)
    c011 = _hash3(ix, iy + 1, iz + 1)
    c111 = _hash3(ix + 1, iy + 1, iz + 1)

    x00 = c000 + (c100 - c000) * ux
    x10 = c010 + (c110 - c010) * ux
    x01 = c001 + (c101 - c001) * ux
    x11 = c011 + (c111 - c011) * ux
    y0 = x00 + (x10 - x00) * uy
    y1 = x01 + (x11 - x01) * uy
    return y0 + (y1 - y0) * uz


def fbm3(x, y, z, octaves=6, lacunarity=2.08, gain=0.50):
    total = np.zeros_like(x, dtype=np.float32)
    amp = 0.5
    freq = 1.0
    norm = 0.0
    for i in range(octaves):
        total += amp * noise3(x * freq + i * 17.3, y * freq - i * 11.7, z * freq + i * 23.1)
        norm += amp
        freq *= lacunarity
        amp *= gain
    return total / norm


def ridged3(x, y, z, octaves=6):
    total = np.zeros_like(x, dtype=np.float32)
    amp = 0.5
    freq = 1.0
    norm = 0.0
    weight = np.ones_like(x, dtype=np.float32)
    for i in range(octaves):
        n = noise3(x * freq + i * 13.7, y * freq + i * 29.3, z * freq - i * 7.9)
        r = 1.0 - np.abs(n * 2.0 - 1.0)
        r = r * r * weight
        weight = np.clip(r * 1.9, 0.22, 1.0)
        total += r * amp
        norm += amp
        freq *= 2.14
        amp *= 0.48
    return total / norm


def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / (edge1 - edge0 + 1e-8), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def evaluate_terrain_relief(ux, uy, uz):
    c = fbm3(ux * 2.8, uy * 2.8, uz * 2.8, octaves=4)
    m = ridged3(ux * 6.5 + 1.4, uy * 6.5 - 0.8, uz * 6.5 + 0.6, octaves=4)
    land = smoothstep(0.30, 0.48, c)
    return land * (0.25 + 0.75 * m)


# ---------------------------------------------------------------------------
# Procedural 2048x1024 Film-Accurate Ilum Equirectangular PBR Maps
# ---------------------------------------------------------------------------
def generate_planet_textures():
    t0 = time.time()
    W, H = 2048, 1024
    u = (np.arange(W, dtype=np.float32) + 0.5) / W
    v = 1.0 - (np.arange(H, dtype=np.float32) + 0.5) / H
    u2d, v2d = np.meshgrid(u, v)
    lon2d = u2d * (2.0 * math.pi) - math.pi
    lat2d = v2d * math.pi - (0.5 * math.pi)

    clat = np.cos(lat2d)
    ux = clat * np.cos(lon2d)
    uy = clat * np.sin(lon2d)
    uz = np.sin(lat2d)

    theta_ap = np.arccos(np.clip(-uy, -1.0, 1.0))
    abs_lat = np.abs(lat2d)

    # Crisp domain warp for realistic alpine mountain chains, fjords & glaciers
    wx = fbm3(ux * 2.6 + 3.1, uy * 2.6 - 1.7, uz * 2.6 + 0.9, octaves=3) - 0.5
    wy = fbm3(ux * 2.6 - 2.4, uy * 2.6 + 4.3, uz * 2.6 - 1.5, octaves=3) - 0.5
    wz = fbm3(ux * 2.6 + 0.7, uy * 2.6 + 2.2, uz * 2.6 + 5.1, octaves=3) - 0.5
    dux = ux + wx * 0.34
    duy = uy + wy * 0.34
    duz = uz + wz * 0.34

    # High-detail multi-scale terrain octaves (crisp alpine detail, zero muddy blur!)
    cont = fbm3(dux * 3.1, duy * 3.1, duz * 3.1, octaves=6)
    ridge_maj = ridged3(dux * 7.2 + 1.4, duy * 7.2 - 0.8, duz * 7.2 + 0.6, octaves=6)
    ridge_fine = ridged3(ux * 22.0 - 2.1, uy * 22.0 + 3.7, uz * 22.0 + 1.2, octaves=5)
    micro = fbm3(ux * 48.0, uy * 48.0, uz * 48.0, octaves=4)
    forest_n = fbm3(dux * 11.5 + 8.1, duy * 11.5 - 4.3, duz * 11.5 + 2.7, octaves=5)

    # Ilum is ~75% glacial snowfields/mountains/boreal forests, ~25% frozen polar/fjord seas!
    polar_sea_bias = -smoothstep(0.95, 1.38, abs_lat) * 0.14
    elev = cont + 0.08 + polar_sea_bias + ridge_maj * 0.12

    # Frozen steel-blue polar & fjord seas (crisp coastline transition!)
    sea_mask = 1.0 - smoothstep(0.415, 0.445, elev)
    land_mask = 1.0 - sea_mask
    ice_cracks = ridged3(ux * 19.0 + 6.2, uy * 19.0 - 3.1, uz * 19.0 + 2.4, octaves=4)
    lead_lines = smoothstep(0.74, 0.91, ice_cracks)
    coast_ice = smoothstep(0.39, 0.44, elev) * sea_mask

    # Crisp Alpine glacial mountain ranges + sharp exposed dark granite spines
    mtn_strength = land_mask * smoothstep(0.45, 0.78, elev) * (0.25 + 0.75 * ridge_maj)
    rock_exposed = (
        land_mask
        * smoothstep(0.50, 0.74, ridge_maj * 0.65 + ridge_fine * 0.42)
        * smoothstep(0.47, 0.64, elev)
        * (1.0 - smoothstep(1.08, 1.36, abs_lat))
    )

    # Iconic TFA Ilum Dark Emerald-Slate Boreal Pine Forest Belts in sheltered mid-lat valleys!
    lat_forest_zone = smoothstep(0.11, 0.24, abs_lat) * (1.0 - smoothstep(0.86, 1.10, abs_lat))
    canopy_tex = fbm3(ux * 68.0 + 1.1, uy * 68.0 - 2.3, uz * 68.0 + 4.7, octaves=4)
    forest_mask = (
        land_mask
        * lat_forest_zone
        * smoothstep(0.44, 0.56, forest_n)
        * (1.0 - smoothstep(0.44, 0.62, mtn_strength))
        * (1.0 - rock_exposed * 0.90)
    )
    forest_mask = np.clip(forest_mask * (0.76 + 0.42 * canopy_tex), 0.0, 1.0)

    # Glacial White-Blue Snowfields with subtle blue alpine shadow relief
    valley_shade = smoothstep(0.25, 0.75, ridge_maj)
    snow_r = 0.74 + 0.14 * valley_shade + 0.08 * ridge_fine + 0.04 * micro
    snow_g = 0.81 + 0.12 * valley_shade + 0.06 * ridge_fine + 0.03 * micro
    snow_b = 0.89 + 0.08 * valley_shade + 0.04 * ridge_fine + 0.02 * micro

    # Frozen Steel-Blue Polar Oceans & Pack Ice Leads
    sea_r = 0.11 + 0.06 * micro + 0.42 * lead_lines + 0.36 * coast_ice
    sea_g = 0.20 + 0.08 * micro + 0.45 * lead_lines + 0.40 * coast_ice
    sea_b = 0.31 + 0.09 * micro + 0.46 * lead_lines + 0.42 * coast_ice

    # Exposed Dark Granite Alpine Ridge Slopes
    rock_r = 0.19 + 0.12 * ridge_fine + 0.05 * micro
    rock_g = 0.21 + 0.13 * ridge_fine + 0.05 * micro
    rock_b = 0.26 + 0.14 * ridge_fine + 0.05 * micro

    # Dark Emerald-Slate Boreal Pine Forest Belts (crisp snow-dusted dark evergreen)
    for_r = 0.06 + 0.06 * canopy_tex
    for_g = 0.13 + 0.09 * canopy_tex
    for_b = 0.10 + 0.07 * canopy_tex

    alb_r = snow_r * land_mask + sea_r * sea_mask
    alb_g = snow_g * land_mask + sea_g * sea_mask
    alb_b = snow_b * land_mask + sea_b * sea_mask

    alb_r = alb_r * (1.0 - forest_mask) + for_r * forest_mask
    alb_g = alb_g * (1.0 - forest_mask) + for_g * forest_mask
    alb_b = alb_b * (1.0 - forest_mask) + for_b * forest_mask

    alb_r = alb_r * (1.0 - rock_exposed * 0.88) + rock_r * (rock_exposed * 0.88)
    alb_g = alb_g * (1.0 - rock_exposed * 0.88) + rock_g * (rock_exposed * 0.88)
    alb_b = alb_b * (1.0 - rock_exposed * 0.88) + rock_b * (rock_exposed * 0.88)

    # STRICTLY MATTE NATURAL ILUM TERRAIN (metallic = 0.0, roughness = 0.80..0.94 -> ZERO chrome!)
    rough = (
        (0.86 + 0.07 * micro) * land_mask
        + (0.72 + 0.10 * (1.0 - lead_lines) + 0.10 * coast_ice) * sea_mask
    )
    rough = rough * (1.0 - forest_mask) + (0.91 + 0.04 * canopy_tex) * forest_mask
    rough = rough * (1.0 - rock_exposed) + (0.82 + 0.06 * ridge_fine) * rock_exposed
    metal = np.zeros_like(rough, dtype=np.float32)

    height_nat = (
        0.48
        + land_mask * (0.12 + 0.28 * mtn_strength + 0.12 * ridge_fine + 0.04 * micro)
        - sea_mask * 0.10
        + sea_mask * (lead_lines * 0.04 + coast_ice * 0.05)
        + forest_mask * (canopy_tex - 0.5) * 0.05
    )

    # Delicate Wispy High-Altitude Stratospheric Ice Cloud Streaks (crisp, translucent, never blobby!)
    swirl_x = ux * 4.5 + np.sin(lat2d * 9.0) * 0.65 + wx * 1.1
    swirl_y = uy * 4.5 + np.cos(lat2d * 9.0) * 0.65 + wy * 1.1
    swirl_z = uz * 12.0 + wz * 0.55
    cloud_n = fbm3(swirl_x, swirl_y, swirl_z, octaves=5)
    cloud_streak = ridged3(swirl_x * 2.2 + 4.0, swirl_y * 2.2 - 2.0, swirl_z * 2.8, octaves=4)
    clear_zone = smoothstep(0.08, 0.20, abs_lat) * smoothstep(0.20, 0.34, theta_ap)
    cloud_alpha = smoothstep(0.56, 0.82, cloud_n * 0.60 + cloud_streak * 0.40) * 0.48 * clear_zone
    cloud_shadow = np.roll(cloud_alpha, shift=(3, 4), axis=(0, 1)) * 0.26
    alb_r = alb_r * (1.0 - cloud_shadow) * (1.0 - cloud_alpha) + 0.95 * cloud_alpha
    alb_g = alb_g * (1.0 - cloud_shadow) * (1.0 - cloud_alpha) + 0.97 * cloud_alpha
    alb_b = alb_b * (1.0 - cloud_shadow) * (1.0 - cloud_alpha) + 1.00 * cloud_alpha
    rough = rough * (1.0 - cloud_alpha) + 0.94 * cloud_alpha
    height_nat = height_nat * (1.0 - cloud_alpha * 0.30) + 0.64 * (cloud_alpha * 0.30)

    # 2. Carved Equatorial Trench & Weapon Aperture First Order Durasteel Zone
    trench_mask = 1.0 - smoothstep(TRENCH_HALF_LAT * 0.86, TRENCH_HALF_LAT * 1.04, abs_lat)
    ap_mask = 1.0 - smoothstep(APERTURE_HALF_ANG * 0.92, APERTURE_HALF_ANG * 1.04, theta_ap)
    tech_mask = np.maximum(trench_mask, ap_mask)

    # Excavated dark glacial bedrock cliff edge bordering the trench & aperture
    rim_cliff = (
        (1.0 - smoothstep(TRENCH_HALF_LAT * 0.98, TRENCH_HALF_LAT * 1.32, abs_lat))
        + (1.0 - smoothstep(APERTURE_HALF_ANG * 0.98, APERTURE_HALF_ANG * 1.18, theta_ap))
    )
    rim_cliff = np.clip(rim_cliff, 0.0, 1.0) * (1.0 - tech_mask) * (0.45 + 0.55 * ridge_fine)
    alb_r = alb_r * (1.0 - rim_cliff * 0.68) + 0.24 * (rim_cliff * 0.68)
    alb_g = alb_g * (1.0 - rim_cliff * 0.68) + 0.27 * (rim_cliff * 0.68)
    alb_b = alb_b * (1.0 - rim_cliff * 0.68) + 0.32 * (rim_cliff * 0.68)

    # Fine planetary-scale First Order Durasteel plating inside carved trench & aperture
    gu = u2d * 220.0
    gv = v2d * 110.0
    gux = np.floor(gu).astype(np.int32)
    gvy = np.floor(gv).astype(np.int32)
    fx = gu - gux
    fy = gv - gvy
    cell_h = _hash3(gux, gvy, np.zeros_like(gux))
    cell_h2 = _hash3(gux * 3 + 7, gvy * 5 + 11, np.ones_like(gux))

    gu2 = u2d * 600.0
    gv2 = v2d * 300.0
    seam1 = ((fx < 0.06) | (fx > 0.94) | (fy < 0.07) | (fy > 0.93)).astype(np.float32)
    seam2 = (((gu2 - np.floor(gu2)) < 0.10) | ((gv2 - np.floor(gv2)) < 0.10)).astype(np.float32) * 0.55
    panel_seam = np.clip(seam1 + seam2, 0.0, 1.0)

    fo_base = 0.10 + 0.06 * cell_h + 0.03 * cell_h2 - 0.05 * panel_seam
    fo_r = fo_base * 0.94
    fo_g = fo_base * 0.99
    fo_b = fo_base * 1.08
    fo_rough = 0.35 + 0.12 * cell_h2 + 0.16 * panel_seam
    fo_metal = 0.78 - 0.16 * panel_seam
    fo_height = 0.54 + 0.12 * cell_h + 0.05 * cell_h2 - 0.22 * panel_seam
    fo_height = fo_height + np.floor(np.clip(abs_lat / TRENCH_HALF_LAT, 0.0, 1.0) * 5.0) * 0.06 * trench_mask

    alb_r = alb_r * (1.0 - tech_mask) + fo_r * tech_mask
    alb_g = alb_g * (1.0 - tech_mask) + fo_g * tech_mask
    alb_b = alb_b * (1.0 - tech_mask) + fo_b * tech_mask
    rough = rough * (1.0 - tech_mask) + fo_rough * tech_mask
    metal = metal * (1.0 - tech_mask) + fo_metal * tech_mask
    height_all = height_nat * (1.0 - tech_mask) + fo_height * tech_mask

    # 3. Emissive Map: Pin-Point Illuminated Base Window Clusters + Segmented Crimson Thermal Vents!
    emi_r = np.zeros((H, W), dtype=np.float32)
    emi_g = np.zeros((H, W), dtype=np.float32)
    emi_b = np.zeros((H, W), dtype=np.float32)

    wu = np.floor(u2d * 1280.0).astype(np.int32)
    wv = np.floor(v2d * 640.0).astype(np.int32)
    wh_win = _hash3(wu, wv, np.full_like(wu, 3))
    w_cluster = _hash3(wu // 7, wv // 3, np.full_like(wu, 9))
    wall_zone = tech_mask * smoothstep(0.016, 0.028, abs_lat) * (1.0 - smoothstep(0.070, 0.088, abs_lat))
    ap_ring_win = ap_mask * smoothstep(0.085, 0.125, theta_ap) * (1.0 - smoothstep(0.195, 0.220, theta_ap))
    win_zone = np.maximum(wall_zone, ap_ring_win)
    win_on = (wh_win > 0.85) & (w_cluster > 0.44) & (panel_seam < 0.5)
    win_val = win_on.astype(np.float32) * win_zone * (0.65 + 0.35 * cell_h)
    warm_pick = (wh_win > 0.94).astype(np.float32)
    emi_r += win_val * (0.74 * (1.0 - warm_pick) + 1.00 * warm_pick) * 0.82
    emi_g += win_val * (0.87 * (1.0 - warm_pick) + 0.55 * warm_pick) * 0.82
    emi_b += win_val * (1.00 * (1.0 - warm_pick) + 0.16 * warm_pick) * 0.82

    # Segmented deep crimson-orange thermal exhaust louvers along canyon floor
    vent_band = (1.0 - smoothstep(0.008, 0.019, abs_lat)) * trench_mask
    vent_seg_u = (u2d * 108.0) % 1.0
    vent_bay = ((vent_seg_u > 0.20) & (vent_seg_u < 0.80)).astype(np.float32)
    vent_slit = ((abs_lat < 0.0045) | ((abs_lat > 0.008) & (abs_lat < 0.012))).astype(np.float32)
    vent_intensity = vent_band * vent_bay * vent_slit * (0.72 + 0.28 * cell_h2)
    emi_r += vent_intensity * 1.00
    emi_g += vent_intensity * 0.18
    emi_b += vent_intensity * 0.02

    # Deep recessed aperture crimson core glow
    core_hot = 1.0 - smoothstep(0.035, 0.082, theta_ap)
    core_mid = (1.0 - smoothstep(0.075, 0.145, theta_ap)) * (0.35 + 0.65 * np.clip(np.sin(theta_ap * 190.0), 0.0, 1.0))
    emi_r = np.clip(emi_r + core_mid * 0.80 + core_hot * 1.00, 0.0, 1.0)
    emi_g = np.clip(emi_g + core_mid * 0.14 + core_hot * 0.36, 0.0, 1.0)
    emi_b = np.clip(emi_b + core_mid * 0.02 + core_hot * 0.06, 0.0, 1.0)

    # 4. Crisp Tangent-Space Normal Map
    gx = (np.roll(height_all, -1, axis=1) - np.roll(height_all, 1, axis=1)) * 0.5
    gy = (np.roll(height_all, -1, axis=0) - np.roll(height_all, 1, axis=0)) * 0.5
    lon_scale = 1.0 / np.clip(clat, 0.25, 1.0)
    strength = np.where(tech_mask > 0.5, 9.5, 8.2)
    nx = -gx * strength * np.minimum(lon_scale, 2.2)
    ny = gy * strength
    nz = np.ones_like(nx, dtype=np.float32)
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)

    ao = np.clip(0.84 + 0.16 * height_all - 0.22 * panel_seam * tech_mask, 0.44, 1.0)

    paths = {
        "alb": os.path.join(TEX_DIR, "sk_planet_albedo.jpg"),
        "nrm": os.path.join(TEX_DIR, "sk_planet_normal.jpg"),
        "orm": os.path.join(TEX_DIR, "sk_planet_orm.jpg"),
        "emi": os.path.join(TEX_DIR, "sk_planet_emit.jpg"),
    }
    save_jpg(paths["alb"], np.stack([np.clip(alb_r * 255, 0, 255), np.clip(alb_g * 255, 0, 255), np.clip(alb_b * 255, 0, 255)], axis=-1).astype(np.uint8), 86)
    save_jpg(paths["nrm"], np.stack([np.clip((nx * inv_l * 0.5 + 0.5) * 255, 0, 255), np.clip((ny * inv_l * 0.5 + 0.5) * 255, 0, 255), np.clip((nz * inv_l * 0.5 + 0.5) * 255, 0, 255)], axis=-1).astype(np.uint8), 86)
    save_jpg(paths["orm"], np.stack([np.clip(ao * 255, 0, 255), np.clip(rough * 255, 0, 255), np.clip(metal * 255, 0, 255)], axis=-1).astype(np.uint8), 84)
    save_jpg(paths["emi"], np.stack([np.clip(emi_r * 255, 0, 255), np.clip(emi_g * 255, 0, 255), np.clip(emi_b * 255, 0, 255)], axis=-1).astype(np.uint8), 84)
    print("Generated 2048x1024 Ilum PBR maps in %.2fs" % (time.time() - t0))
    return paths


def generate_fo_arch_textures():
    """Fine planetary-megastructure 1024x1024 First Order Durasteel PBR maps."""
    t0 = time.time()
    W, H = 1024, 1024
    u = (np.arange(W, dtype=np.float32) + 0.5) / W
    v = (np.arange(H, dtype=np.float32) + 0.5) / H
    uu, vv = np.meshgrid(u, v)

    cx = np.floor(uu * 16.0).astype(np.int32)
    cy = np.floor(vv * 16.0).astype(np.int32)
    fx = (uu * 16.0) - cx
    fy = (vv * 16.0) - cy
    h1 = _hash3(cx, cy, np.full_like(cx, 17))
    h2 = _hash3(cx * 2 + 3, cy * 2 + 5, np.full_like(cx, 23))

    sx = np.floor(uu * 48.0).astype(np.int32)
    sy = np.floor(vv * 48.0).astype(np.int32)
    sfx = (uu * 48.0) - sx
    sfy = (vv * 48.0) - sy
    h3 = _hash3(sx, sy, np.full_like(sx, 41))

    seam_maj = ((fx < 0.025) | (fx > 0.975) | (fy < 0.025) | (fy > 0.975)).astype(np.float32)
    seam_min = ((sfx < 0.045) | (sfy < 0.045)).astype(np.float32) * 0.52
    seam = np.clip(seam_maj + seam_min, 0.0, 1.0)

    grain = noise3(uu * 80.0, vv * 80.0, np.zeros_like(uu))

    # Cohesive weathered First Order charcoal-slate durasteel (clean architectural tones!)
    base = 0.13 + 0.055 * h1 + 0.025 * h3 + 0.025 * grain - 0.06 * seam
    alb_r = base * 0.94
    alb_g = base * 0.99
    alb_b = base * 1.08

    rough = np.clip(0.40 + 0.14 * h2 + 0.07 * grain + 0.16 * seam, 0.32, 0.74)
    metal = np.clip(0.76 - 0.18 * seam + 0.05 * h1, 0.45, 0.88)
    ht = np.clip(0.55 + 0.12 * h1 + 0.06 * h3 - 0.24 * seam, 0.0, 1.0)
    ao = np.clip(0.88 - 0.30 * seam + 0.06 * h1, 0.45, 1.0)

    # Crisp pin-point First Order control windows & subtle deep-crimson recessed vents
    win_band = ((fy > 0.45) & (fy < 0.51) & (h2 > 0.62)).astype(np.float32)
    mullion = (((uu * 256.0) % 1.0) > 0.30).astype(np.float32)
    w_pick = (_hash3(np.floor(uu * 256.0).astype(np.int32), cy, np.full_like(cx, 59)) > 0.42).astype(np.float32)
    win = win_band * mullion * w_pick * (1.0 - seam)
    red_slit = ((fy > 0.16) & (fy < 0.20) & (h1 < 0.16) & (mullion > 0.5)).astype(np.float32) * (1.0 - seam)

    emi_r = np.clip(win * 0.74 + red_slit * 0.95, 0.0, 1.0)
    emi_g = np.clip(win * 0.86 + red_slit * 0.16, 0.0, 1.0)
    emi_b = np.clip(win * 1.00 + red_slit * 0.02, 0.0, 1.0)

    gx = (np.roll(ht, -1, axis=1) - np.roll(ht, 1, axis=1)) * 0.5
    gy = (np.roll(ht, -1, axis=0) - np.roll(ht, 1, axis=0)) * 0.5
    nx, ny, nz = -gx * 8.0, gy * 8.0, np.ones_like(gx)
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)

    paths = {
        "alb": os.path.join(TEX_DIR, "sk_fo_arch_albedo.jpg"),
        "nrm": os.path.join(TEX_DIR, "sk_fo_arch_normal.jpg"),
        "orm": os.path.join(TEX_DIR, "sk_fo_arch_orm.jpg"),
        "emi": os.path.join(TEX_DIR, "sk_fo_arch_emit.jpg"),
    }
    save_jpg(paths["alb"], np.stack([np.clip(alb_r * 255, 0, 255), np.clip(alb_g * 255, 0, 255), np.clip(alb_b * 255, 0, 255)], axis=-1).astype(np.uint8), 86)
    save_jpg(paths["nrm"], np.stack([np.clip((nx * inv_l * 0.5 + 0.5) * 255, 0, 255), np.clip((ny * inv_l * 0.5 + 0.5) * 255, 0, 255), np.clip((nz * inv_l * 0.5 + 0.5) * 255, 0, 255)], axis=-1).astype(np.uint8), 86)
    save_jpg(paths["orm"], np.stack([np.clip(ao * 255, 0, 255), np.clip(rough * 255, 0, 255), np.clip(metal * 255, 0, 255)], axis=-1).astype(np.uint8), 84)
    save_jpg(paths["emi"], np.stack([np.clip(emi_r * 255, 0, 255), np.clip(emi_g * 255, 0, 255), np.clip(emi_b * 255, 0, 255)], axis=-1).astype(np.uint8), 84)
    print("Generated 1024x1024 FO Durasteel PBR maps in %.2fs" % (time.time() - t0))
    return paths


def build_pbr_material(name, tex_paths, emit_strength=2.6, normal_strength=1.15):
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
    t_alb.location = (-360, 280)
    img_alb = bpy.data.images.load(tex_paths["alb"])
    img_alb.colorspace_settings.name = "sRGB"
    img_alb.pack()
    t_alb.image = img_alb
    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    t_orm = nt.nodes.new("ShaderNodeTexImage")
    t_orm.location = (-360, 0)
    img_orm = bpy.data.images.load(tex_paths["orm"])
    img_orm.colorspace_settings.name = "Non-Color"
    img_orm.pack()
    t_orm.image = img_orm
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-60, 20)
    nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    t_nrm = nt.nodes.new("ShaderNodeTexImage")
    t_nrm.location = (-360, -280)
    img_nrm = bpy.data.images.load(tex_paths["nrm"])
    img_nrm.colorspace_settings.name = "Non-Color"
    img_nrm.pack()
    t_nrm.image = img_nrm
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.location = (-60, -260)
    nmap.inputs["Strength"].default_value = normal_strength
    nt.links.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if "emi" in tex_paths and emit_strength > 0.0:
        t_emi = nt.nodes.new("ShaderNodeTexImage")
        t_emi.location = (-360, -540)
        img_emi = bpy.data.images.load(tex_paths["emi"])
        img_emi.colorspace_settings.name = "sRGB"
        img_emi.pack()
        t_emi.image = img_emi
        nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emit_strength

    return mat


def build_emissive_material(name, base_col, emit_col, emit_strength=6.0, rough=0.25, metal=0.05):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_col, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    bsdf.inputs["Emission Color"].default_value = (*emit_col, 1.0)
    bsdf.inputs["Emission Strength"].default_value = emit_strength
    return mat


# ---------------------------------------------------------------------------
# Geometry Helpers
# ---------------------------------------------------------------------------
def add_box_uvs(bm, uv_layer, scale=0.26):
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
        ret_b = bmesh.ops.bevel(bm, geom=edges, offset=bevel_amt, segments=1, affect="EDGES", clamp_overlap=True)
        verts = list({v for v in verts if v.is_valid} | {v for v in ret_b["verts"] if v.is_valid})
    for v in verts:
        v.co = mat4 @ v.co
    for f in {f for v in verts for f in v.link_faces}:
        f.material_index = mat_idx
        f.smooth = True


def bm_add_taper_prism(bm, mat4, r_bot, r_top, height, segs=12, mat_idx=0):
    ret = bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=r_bot,
        radius2=r_top,
        depth=height,
    )
    verts = ret["verts"]
    for v in verts:
        v.co = mat4 @ v.co
    for f in {f for v in verts for f in v.link_faces}:
        f.material_index = mat_idx
        f.smooth = True


def bm_add_revolved_ring(bm, mat4, profile_rz, segs=48, mat_idx=0, sector_skip_fn=None):
    n_prof = len(profile_rz)
    ring_verts = []
    angles = [2.0 * math.pi * i / segs for i in range(segs)]
    for a in angles:
        ca, sa = math.cos(a), math.sin(a)
        ring_verts.append([bm.verts.new(mat4 @ Vector((r * ca, r * sa, z))) for r, z in profile_rz])
    for i in range(segs):
        ni = (i + 1) % segs
        if sector_skip_fn is not None and sector_skip_fn(2.0 * math.pi * (i + 0.5) / segs):
            continue
        for j in range(n_prof):
            nj = (j + 1) % n_prof
            try:
                f = bm.faces.new((ring_verts[i][j], ring_verts[ni][j], ring_verts[ni][nj], ring_verts[i][nj]))
                f.material_index = mat_idx
                f.smooth = True
            except ValueError:
                pass


# ---------------------------------------------------------------------------
# 1. Sculpted Planet Sphere with Deep Physically Carved Trench & Crater
# ---------------------------------------------------------------------------
def build_planet_mesh(planet_mat):
    n_lon = 144
    n_lat = 72
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    us = np.linspace(0.0, 1.0, n_lon + 1, dtype=np.float32)
    vs = np.linspace(0.002, 0.998, n_lat + 1, dtype=np.float32)
    lon = us * (2.0 * math.pi) - math.pi
    lat = vs * math.pi - (0.5 * math.pi)
    lon2d, lat2d = np.meshgrid(lon, lat)

    clat = np.cos(lat2d)
    ux = clat * np.cos(lon2d)
    uy = clat * np.sin(lon2d)
    uz = np.sin(lat2d)

    relief = evaluate_terrain_relief(ux, uy, uz)
    abs_lat = np.abs(lat2d)
    theta_ap = np.arccos(np.clip(-uy, -1.0, 1.0))

    # Deep physical carved equatorial canyon (indented ~7.8% below planet sphere!)
    trench_depth = np.zeros_like(abs_lat)
    trench_depth += smoothstep(TRENCH_HALF_LAT * 1.05, TRENCH_HALF_LAT * 0.80, abs_lat) * 0.030
    trench_depth += smoothstep(TRENCH_HALF_LAT * 0.72, TRENCH_HALF_LAT * 0.50, abs_lat) * 0.028
    trench_depth += smoothstep(TRENCH_HALF_LAT * 0.36, TRENCH_HALF_LAT * 0.16, abs_lat) * 0.022

    # Deep recessed circular Weapon Aperture bowl (~20% deep carved crater!)
    ap_depth = np.zeros_like(theta_ap)
    ap_depth += smoothstep(APERTURE_HALF_ANG * 1.03, APERTURE_HALF_ANG * 0.85, theta_ap) * 0.062
    ap_depth += smoothstep(APERTURE_HALF_ANG * 0.75, APERTURE_HALF_ANG * 0.56, theta_ap) * 0.068
    ap_depth += smoothstep(APERTURE_HALF_ANG * 0.46, APERTURE_HALF_ANG * 0.28, theta_ap) * 0.075

    carve = np.maximum(trench_depth, ap_depth)
    nat_scale = 1.0 - smoothstep(0.004, 0.020, carve)
    radius_2d = PLANET_R * (1.0 + relief * 0.011 * nat_scale - carve)

    px = ux * radius_2d
    py = uy * radius_2d
    pz = uz * radius_2d

    grid = []
    for j in range(n_lat + 1):
        grid.append([bm.verts.new((float(px[j, i]), float(py[j, i]), float(pz[j, i]))) for i in range(n_lon + 1)])

    for j in range(n_lat):
        for i in range(n_lon):
            f = bm.faces.new((grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]))
            f.smooth = True
            f.loops[0][uv_layer].uv = (float(us[i]), float(vs[j]))
            f.loops[1][uv_layer].uv = (float(us[i + 1]), float(vs[j]))
            f.loops[2][uv_layer].uv = (float(us[i + 1]), float(vs[j + 1]))
            f.loops[3][uv_layer].uv = (float(us[i]), float(vs[j + 1]))

    s_pole = bm.verts.new((0.0, 0.0, -PLANET_R * 1.002))
    n_pole = bm.verts.new((0.0, 0.0, PLANET_R * 1.002))
    for i in range(n_lon):
        fs = bm.faces.new((s_pole, grid[0][i + 1], grid[0][i]))
        fs.smooth = True
        fs.loops[0][uv_layer].uv = (float(us[i]), 0.0)
        fs.loops[1][uv_layer].uv = (float(us[i + 1]), float(vs[0]))
        fs.loops[2][uv_layer].uv = (float(us[i]), float(vs[0]))
        fn = bm.faces.new((n_pole, grid[n_lat][i], grid[n_lat][i + 1]))
        fn.smooth = True
        fn.loops[0][uv_layer].uv = (float(us[i]), 1.0)
        fn.loops[1][uv_layer].uv = (float(us[i]), float(vs[n_lat]))
        fn.loops[2][uv_layer].uv = (float(us[i + 1]), float(vs[n_lat]))

    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("Starkiller_Planet_Ilum")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(planet_mat)

    obj = bpy.data.objects.new("Starkiller_Planet_Ilum", mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


# ---------------------------------------------------------------------------
# 2. Recessed Equatorial Trench Superstructure + Thermal Oscillator Spires
#    ALL structures sit cleanly RECESSED inside the carved canyon (R <= 0.992*R)
#    so the planet's snowy orbital silhouette stays crisp & film-accurate!
# ---------------------------------------------------------------------------
def build_trench_superstructure(fo_mat, glow_core_mat, glow_vent_mat):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    def in_aperture_sector(ang):
        a = ((ang + math.pi) % (2.0 * math.pi)) - math.pi
        diff = abs(((a - (-0.5 * math.pi) + math.pi) % (2.0 * math.pi)) - math.pi)
        return diff < 0.232

    # Terraced armored trench walls strictly recessed inside carved canyon!
    for sign in (-1.0, 1.0):
        # Upper terraced retaining bunker wall (flush/slightly recessed below snowy cliff edge)
        z_out = sign * PLANET_R * math.sin(TRENCH_HALF_LAT * 0.88)
        r_out = PLANET_R * 0.986 * math.cos(TRENCH_HALF_LAT * 0.88)
        prof_rim = [
            (r_out - 1.40, z_out - sign * 0.48),
            (r_out - 0.15, z_out - sign * 0.36),
            (r_out + 0.04, z_out + sign * 0.02),
            (r_out - 0.05, z_out + sign * 0.34),
            (r_out - 1.10, z_out + sign * 0.32),
            (r_out - 1.45, z_out - sign * 0.05),
        ]
        bm_add_revolved_ring(bm, Matrix.Identity(4), prof_rim, segs=72, mat_idx=0, sector_skip_fn=in_aperture_sector)

        # Lower terraced hangar bunker ledge deep inside canyon
        z_mid = sign * PLANET_R * math.sin(TRENCH_HALF_LAT * 0.50)
        r_mid = PLANET_R * 0.946 * math.cos(TRENCH_HALF_LAT * 0.50)
        prof_mid = [
            (r_mid - 0.90, z_mid - sign * 0.34),
            (r_mid + 0.48, z_mid - sign * 0.28),
            (r_mid + 0.62, z_mid + sign * 0.10),
            (r_mid + 0.28, z_mid + sign * 0.38),
            (r_mid - 0.95, z_mid + sign * 0.34),
        ]
        bm_add_revolved_ring(bm, Matrix.Identity(4), prof_mid, segs=72, mat_idx=0, sector_skip_fn=in_aperture_sector)

        # Recessed deep-crimson thermal power-conduit rails along floor
        z_ch = sign * PLANET_R * 0.015
        r_ch = PLANET_R * 0.926
        prof_ch = [
            (r_ch - 0.16, z_ch - 0.10),
            (r_ch + 0.18, z_ch - 0.08),
            (r_ch + 0.18, z_ch + 0.08),
            (r_ch - 0.16, z_ch + 0.10),
        ]
        bm_add_revolved_ring(bm, Matrix.Identity(4), prof_ch, segs=72, mat_idx=2, sector_skip_fn=in_aperture_sector)

    # 72 Recessed Armored Wall Buttress Ribs + 18 Cross-Trench Open Truss Bridges
    for i in range(72):
        ang = 2.0 * math.pi * i / 72.0
        if in_aperture_sector(ang):
            continue
        ca, sa = math.cos(ang), math.sin(ang)
        rot_z = Matrix.Rotation(ang, 4, "Z")

        for sign in (-1.0, 1.0):
            r_b = PLANET_R * 0.952
            z_b = sign * PLANET_R * 0.064
            m_but = Matrix.Translation((r_b * ca, r_b * sa, z_b)) @ rot_z @ Matrix.Rotation(sign * math.radians(24.0), 4, "Y")
            bm_add_chamfer_box(bm, m_but, 1.85, 0.52, 1.65, bevel_amt=0.08, mat_idx=0)

        if i % 4 == 0:
            r_br = PLANET_R * 0.960  # recessed well below canyon rim!
            m_br = Matrix.Translation((r_br * ca, r_br * sa, 0.0)) @ rot_z
            for dx in (-0.30, 0.30):
                bm_add_chamfer_box(bm, m_br @ Matrix.Translation((dx, -0.36, 0.0)), 0.20, 0.18, 5.6, bevel_amt=0.03, mat_idx=0)
                bm_add_chamfer_box(bm, m_br @ Matrix.Translation((dx, 0.36, 0.0)), 0.20, 0.18, 5.6, bevel_amt=0.03, mat_idx=0)
            for kz in range(-3, 3):
                zc = (kz + 0.5) * 0.85
                sgn = 1.0 if (kz % 2 == 0) else -1.0
                bm_add_chamfer_box(
                    bm,
                    m_br @ Matrix.Translation((0.0, 0.0, zc)) @ Matrix.Rotation(sgn * math.radians(42.0), 4, "X"),
                    0.65, 0.12, 1.05, bevel_amt=0.0, mat_idx=0,
                )
            bm_add_taper_prism(bm, m_br @ Matrix.Translation((-0.56, 0.0, 0.0)), 0.18, 0.18, 5.4, segs=12, mat_idx=0)

    # Physical Thermal Oscillator Spires sitting INSIDE the carved equatorial canyon
    # Top spire tips reach R ~ 0.992 * PLANET_R (towering from the deep 0.92 floor up to rim height,
    # NEVER jutting out like weird cartoon needles past the orbital silhouette!)
    spire_angles_deg = [
        -90.0 + 19.0, -90.0 - 19.0,
        -90.0 + 32.0, -90.0 - 32.0,
        -90.0 + 48.0, -90.0 - 48.0,
        -90.0 + 70.0, -90.0 - 70.0,
        -90.0 + 104.0, -90.0 - 104.0,
        -90.0 + 144.0, -90.0 - 144.0,
    ]
    for idx_s, deg in enumerate(spire_angles_deg):
        ang = math.radians(deg)
        ca, sa = math.cos(ang), math.sin(ang)
        rot_z = Matrix.Rotation(ang, 4, "Z")
        is_hero = idx_s < 4
        sc = 1.08 if is_hero else 0.85

        r_floor = PLANET_R * 0.918
        m_rad = Matrix.Translation((r_floor * ca, r_floor * sa, 0.0)) @ rot_z @ Matrix.Rotation(math.radians(90.0), 4, "Y")

        # Stepped First Order hexagonal Thermal Oscillator fortress plinth
        bm_add_taper_prism(bm, m_rad @ Matrix.Translation((0.0, 0.0, 0.45 * sc)), 2.25 * sc, 1.75 * sc, 0.95 * sc, segs=8, mat_idx=0)
        bm_add_taper_prism(bm, m_rad @ Matrix.Translation((0.0, 0.0, 1.15 * sc)), 1.55 * sc, 1.15 * sc, 0.72 * sc, segs=8, mat_idx=0)
        # Subtle recessed crimson exhaust ring inside plinth
        bm_add_taper_prism(bm, m_rad @ Matrix.Translation((0.0, 0.0, 0.92 * sc)), 1.66 * sc, 1.60 * sc, 0.16 * sc, segs=8, mat_idx=2)

        # Towering fluted central Thermal Oscillator tower rising cleanly from floor to rim! (height ~2.45*sc <= 2.65 -> R <= 36.05 < 36.4!)
        bm_add_taper_prism(bm, m_rad @ Matrix.Translation((0.0, 0.0, 1.85 * sc)), 0.85 * sc, 0.36 * sc, 1.65 * sc, segs=12, mat_idx=0)
        for cz, cr in [(1.45, 0.98), (1.92, 0.78), (2.30, 0.60)]:
            bm_add_taper_prism(bm, m_rad @ Matrix.Translation((0.0, 0.0, cz * sc)), cr * sc, cr * 0.95 * sc, 0.12 * sc, segs=12, mat_idx=0)
        bm_add_taper_prism(bm, m_rad @ Matrix.Translation((0.0, 0.0, 2.52 * sc)), 0.38 * sc, 0.30 * sc, 0.18 * sc, segs=12, mat_idx=2)

        # 4 Armored radiator buttress fins + twin flanking cooling silos
        for k in range(4):
            ka = k * 0.5 * math.pi + 0.25 * math.pi
            m_fin = m_rad @ Matrix.Rotation(ka, 4, "Z") @ Matrix.Translation((1.22 * sc, 0.0, 1.05 * sc)) @ Matrix.Rotation(math.radians(-18.0), 4, "Y")
            bm_add_chamfer_box(bm, m_fin, 0.54 * sc, 0.32 * sc, 1.55 * sc, bevel_amt=0.04 * sc, mat_idx=0)
        for sy in (-1.85 * sc, 1.85 * sc):
            bm_add_taper_prism(bm, m_rad @ Matrix.Translation((0.0, sy, 1.18 * sc)), 0.52 * sc, 0.28 * sc, 1.65 * sc, segs=12, mat_idx=0)
            bm_add_taper_prism(bm, m_rad @ Matrix.Translation((0.0, sy, 1.72 * sc)), 0.40 * sc, 0.38 * sc, 0.14 * sc, segs=12, mat_idx=2)

    add_box_uvs(bm, uv_layer, scale=0.26)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("Starkiller_Trench_Complex")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(fo_mat)
    mesh.materials.append(glow_core_mat)
    mesh.materials.append(glow_vent_mat)

    obj = bpy.data.objects.new("Starkiller_Trench_Complex", mesh)
    bpy.context.scene.collection.objects.link(obj)
    mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    mod.split_angle = math.radians(38.0)
    return obj


# ---------------------------------------------------------------------------
# 3. Deeply Recessed Circular Weapon Aperture Dish (FLUSH with Planet Sphere!)
# ---------------------------------------------------------------------------
def build_weapon_aperture(fo_mat, glow_core_mat, glow_vent_mat):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    ap_frame = Matrix.Rotation(math.radians(90.0), 4, "X")

    # Outer Beveled Aperture Retaining Collar sits FLUSH / SLIGHTLY RECESSED into the carved ice cliff!
    # At angle APERTURE_HALF_ANG (12.6 deg), sphere surface is at r = 7.94, z = 35.52.
    r_ap_out = PLANET_R * math.sin(APERTURE_HALF_ANG * 0.99)   # ~7.86
    z_ap_out = PLANET_R * math.cos(APERTURE_HALF_ANG * 0.99)   # ~35.54
    prof_outer = [
        (r_ap_out - 1.25, z_ap_out - 2.30),
        (r_ap_out + 0.12, z_ap_out - 1.80),
        (r_ap_out + 0.22, z_ap_out - 0.55),
        (r_ap_out - 0.08, z_ap_out - 0.12),   # stays strictly inside planet sphere!
        (r_ap_out - 0.85, z_ap_out - 0.15),
        (r_ap_out - 1.35, z_ap_out - 0.95),
        (r_ap_out - 1.45, z_ap_out - 1.75),
    ]
    bm_add_revolved_ring(bm, ap_frame, prof_outer, segs=48, mat_idx=0)

    # 3 Deep Stepped Concentric Metallic Containment Rings descending into the carved dish
    ring_specs = [
        (r_ap_out * 0.82, z_ap_out - 2.35, 0.90, 1.30),
        (r_ap_out * 0.63, z_ap_out - 4.15, 0.82, 1.40),
        (r_ap_out * 0.44, z_ap_out - 5.75, 0.70, 1.50),
    ]
    for r_c, z_c, w_c, h_c in ring_specs:
        prof_c = [
            (r_c - w_c * 0.45, z_c - h_c * 0.55),
            (r_c + w_c * 0.55, z_c - h_c * 0.50),
            (r_c + w_c * 0.50, z_c + h_c * 0.32),
            (r_c + w_c * 0.08, z_c + h_c * 0.52),
            (r_c - w_c * 0.55, z_c + h_c * 0.35),
            (r_c - w_c * 0.60, z_c - h_c * 0.25),
        ]
        bm_add_revolved_ring(bm, ap_frame, prof_c, segs=48, mat_idx=0)
        # Subtle recessed crimson-orange thermal glow ring tucked under each terrace lip
        r_g = r_c - w_c * 0.61
        prof_g = [
            (r_g - 0.12, z_c - 0.14),
            (r_g + 0.10, z_c - 0.12),
            (r_g + 0.10, z_c + 0.12),
            (r_g - 0.12, z_c + 0.14),
        ]
        bm_add_revolved_ring(bm, ap_frame, prof_g, segs=48, mat_idx=2)

    # 24 Recessed Armored Clamp Buttresses lining the inner aperture rim (never bulging outside sphere!)
    for i in range(24):
        a = 2.0 * math.pi * i / 24.0
        m_lug = (
            ap_frame
            @ Matrix.Rotation(a, 4, "Z")
            @ Matrix.Translation((r_ap_out - 0.42, 0.0, z_ap_out - 0.62))
            @ Matrix.Rotation(math.radians(24.0), 4, "Y")
        )
        bm_add_chamfer_box(bm, m_lug, 1.35, 0.68, 0.95, bevel_amt=0.10, mat_idx=0)

    # 12 Sculpted Radial Focusing Emitter Petals angling deeply inward toward the firing core!
    for i in range(12):
        a = 2.0 * math.pi * i / 12.0
        m_rot = ap_frame @ Matrix.Rotation(a, 4, "Z")
        m_blade = (
            m_rot
            @ Matrix.Translation((r_ap_out * 0.60, 0.0, z_ap_out - 3.55))
            @ Matrix.Rotation(math.radians(-40.0), 4, "Y")
        )
        bm_add_chamfer_box(bm, m_blade, 4.6, 0.65, 1.45, bevel_amt=0.09, mat_idx=0)
        m_cap = (
            m_rot
            @ Matrix.Translation((r_ap_out * 0.64, 0.0, z_ap_out - 2.75))
            @ Matrix.Rotation(math.radians(-40.0), 4, "Y")
        )
        bm_add_chamfer_box(bm, m_cap, 3.5, 0.36, 0.48, bevel_amt=0.06, mat_idx=0)
        # Narrow glowing crimson emitter rail along inner edge of petal
        m_emit = (
            m_rot
            @ Matrix.Translation((r_ap_out * 0.48, 0.0, z_ap_out - 4.55))
            @ Matrix.Rotation(math.radians(-40.0), 4, "Y")
        )
        bm_add_chamfer_box(bm, m_emit, 2.5, 0.18, 0.22, bevel_amt=0.02, mat_idx=2)
        m_brace = (
            m_rot
            @ Matrix.Translation((r_ap_out * 0.84, 0.0, z_ap_out - 2.10))
            @ Matrix.Rotation(math.radians(22.0), 4, "Y")
        )
        bm_add_taper_prism(bm, m_brace, 0.20, 0.17, 2.1, segs=12, mat_idx=0)

    # 4 Recessed Cross-Aperture Structural Gantry Truss Bridges
    for i in range(4):
        a = (i * 0.5 * math.pi) + (0.25 * math.pi)
        m_g = ap_frame @ Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((r_ap_out * 0.63, 0.0, z_ap_out - 1.95))
        for dz in (-0.36, 0.36):
            for dy in (-0.32, 0.32):
                bm_add_chamfer_box(bm, m_g @ Matrix.Translation((0.0, dy, dz)), 4.3, 0.14, 0.14, bevel_amt=0.02, mat_idx=0)
        for k in range(5):
            kx = -1.7 + k * 0.85
            sgn = 1.0 if (k % 2 == 0) else -1.0
            for dy in (-0.32, 0.32):
                bm_add_chamfer_box(
                    bm,
                    m_g @ Matrix.Translation((kx, dy, 0.0)) @ Matrix.Rotation(sgn * math.radians(42.0), 4, "Y"),
                    0.11, 0.11, 0.96, bevel_amt=0.0, mat_idx=0,
                )
        bm_add_chamfer_box(bm, ap_frame @ Matrix.Rotation(a, 4, "Z") @ Matrix.Translation((r_ap_out * 0.42, 0.0, z_ap_out - 2.95)), 1.25, 0.98, 2.05, bevel_amt=0.12, mat_idx=0)

    # Central Recessed Focusing Crown Ring (tucked cleanly inside crater cavity)
    prof_crown = [
        (r_ap_out * 0.28, z_ap_out - 3.95),
        (r_ap_out * 0.39, z_ap_out - 3.75),
        (r_ap_out * 0.41, z_ap_out - 2.35),
        (r_ap_out * 0.32, z_ap_out - 2.05),
        (r_ap_out * 0.26, z_ap_out - 2.75),
    ]
    bm_add_revolved_ring(bm, ap_frame, prof_crown, segs=36, mat_idx=0)

    # Deep Recessed Crimson-Orange Thermal Core Chamber + 8 Dark Iris Baffles
    bm_add_taper_prism(bm, ap_frame @ Matrix.Translation((0.0, 0.0, z_ap_out - 6.85)), r_ap_out * 0.42, r_ap_out * 0.34, 1.05, segs=36, mat_idx=2)
    bm_add_taper_prism(bm, ap_frame @ Matrix.Translation((0.0, 0.0, z_ap_out - 6.10)), r_ap_out * 0.24, r_ap_out * 0.18, 0.85, segs=36, mat_idx=1)

    for i in range(8):
        a = 2.0 * math.pi * i / 8.0
        m_ir = (
            ap_frame
            @ Matrix.Rotation(a, 4, "Z")
            @ Matrix.Translation((r_ap_out * 0.26, 0.0, z_ap_out - 5.30))
            @ Matrix.Rotation(math.radians(-24.0), 4, "Y")
        )
        bm_add_chamfer_box(bm, m_ir, 1.50, 0.38, 0.48, bevel_amt=0.05, mat_idx=0)

    add_box_uvs(bm, uv_layer, scale=0.28)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("Starkiller_Weapon_Aperture")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(fo_mat)
    mesh.materials.append(glow_core_mat)
    mesh.materials.append(glow_vent_mat)

    obj = bpy.data.objects.new("Starkiller_Weapon_Aperture", mesh)
    bpy.context.scene.collection.objects.link(obj)
    mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    mod.split_angle = math.radians(38.0)
    return obj


# ---------------------------------------------------------------------------
# Cycles Preview Studio Renders
# ---------------------------------------------------------------------------
def setup_space_render_scene():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 36
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 4
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 2
    scene.render.resolution_x = 1024
    scene.render.resolution_y = 576
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX" if "AgX" in [e.identifier for e in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
    scene.view_settings.exposure = -0.05

    world = bpy.data.worlds.new("SpaceWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.003, 0.005, 0.011, 1.0)
    bg.inputs["Strength"].default_value = 0.25

    sun_d = bpy.data.lights.new("StarKey", type="SUN")
    sun_d.energy = 5.4
    sun_d.color = (1.0, 0.97, 0.92)
    sun_d.angle = math.radians(0.6)
    sun_o = bpy.data.objects.new("StarKey", sun_d)
    scene.collection.objects.link(sun_o)
    sun_o.rotation_euler = Euler((math.radians(52.0), math.radians(-22.0), math.radians(-42.0)), "XYZ")

    rim_d = bpy.data.lights.new("ColdRim", type="SUN")
    rim_d.energy = 0.55
    rim_d.color = (0.50, 0.72, 1.0)
    rim_o = bpy.data.objects.new("ColdRim", rim_d)
    scene.collection.objects.link(rim_o)
    rim_o.rotation_euler = Euler((math.radians(-35.0), math.radians(24.0), math.radians(145.0)), "XYZ")

    # Calibrated deep-crimson glow inside aperture (rich orange-red bounce, never yellow washout!)
    rad = math.radians(PITCH_DEG)
    ap_pos = Vector((0.0, -math.cos(rad), math.sin(rad))) * (PLANET_R * 0.87)
    pt_d = bpy.data.lights.new("ApertureGlow", type="POINT")
    pt_d.energy = 32000.0
    pt_d.color = (1.0, 0.16, 0.03)
    pt_d.shadow_soft_size = 2.8
    pt_o = bpy.data.objects.new("ApertureGlow", pt_d)
    scene.collection.objects.link(pt_o)
    pt_o.location = ap_pos

    return [sun_o, rim_o, pt_o]


def look_at(cam_obj, target_pt):
    direction = Vector(target_pt) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def render_previews():
    lights = setup_space_render_scene()
    scene = bpy.context.scene
    cam_d = bpy.data.cameras.new("PreviewCam")
    cam_d.clip_start = 0.5
    cam_d.clip_end = 5000.0
    cam_o = bpy.data.objects.new("PreviewCam", cam_d)
    scene.collection.objects.link(cam_o)
    scene.camera = cam_o

    # Shot 1: Full Orbital Hero Shot showing crisp spherical Ilum limb, snowfields, pine forests,
    # recessed equatorial trench, thermal oscillator spires, and deeply recessed circular weapon aperture!
    cam_d.lens = 45.0
    cam_o.location = Vector((-54.0, -136.0, 56.0))
    look_at(cam_o, (0.0, 0.0, 0.0))
    p_orbit = os.path.join(AUDIT_DIR, "starkiller_base_orbit.png")
    scene.render.filepath = p_orbit
    bpy.ops.render.render(write_still=True)
    print("Rendered:", p_orbit)

    # Shot 2: Dramatic Close-up into the Recessed Weapon Aperture & Thermal Oscillator Trench!
    rad = math.radians(PITCH_DEG)
    ap_dir = Vector((0.0, -math.cos(rad), math.sin(rad)))
    ap_surf = ap_dir * (PLANET_R * 0.94)
    cam_d.lens = 50.0
    cam_o.location = ap_surf + Vector((-13.5, -24.5, 11.5))
    look_at(cam_o, ap_dir * (PLANET_R * 0.85))
    p_close = os.path.join(AUDIT_DIR, "starkiller_base_aperture_closeup.png")
    scene.render.filepath = p_close
    bpy.ops.render.render(write_still=True)
    print("Rendered:", p_close)

    for o in lights + [cam_o]:
        bpy.data.objects.remove(o, do_unlink=True)


def main():
    t_start = time.time()
    clear_scene()

    planet_tex = generate_planet_textures()
    fo_tex = generate_fo_arch_textures()

    mat_planet = build_pbr_material("Mat_SK_Ilum_Planet", planet_tex, emit_strength=2.8, normal_strength=1.25)
    mat_fo = build_pbr_material("Mat_SK_FO_Durasteel", fo_tex, emit_strength=2.2, normal_strength=1.15)
    mat_core = build_emissive_material(
        "Mat_SK_Thermal_Plasma_Core",
        base_col=(1.0, 0.56, 0.16),
        emit_col=(1.0, 0.34, 0.06),
        emit_strength=7.5,
        rough=0.22,
        metal=0.05,
    )
    mat_vent = build_emissive_material(
        "Mat_SK_Oscillator_Glow",
        base_col=(0.95, 0.16, 0.02),
        emit_col=(1.0, 0.16, 0.02),
        emit_strength=4.6,
        rough=0.28,
        metal=0.08,
    )

    objs = [
        build_planet_mesh(mat_planet),
        build_trench_superstructure(mat_fo, mat_core, mat_vent),
        build_weapon_aperture(mat_fo, mat_core, mat_vent),
    ]

    # Bake clean -26 deg X-axis tilt -> Godot aperture outward axis = Vector3(0.0, +0.4384, +0.8988)
    tilt_rad = math.radians(-PITCH_DEG)
    for o in objs:
        o.rotation_euler = Euler((tilt_rad, 0.0, 0.0), "XYZ")
    bpy.ops.object.select_all(action="SELECT")
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=False)

    total_verts = 0
    total_tris = 0
    for o in objs:
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        for m in list(o.modifiers):
            bpy.ops.object.modifier_apply(modifier=m.name)
        total_verts += len(o.data.vertices)
        total_tris += sum(len(p.vertices) - 2 for p in o.data.polygons)

    render_previews()

    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_image_format="AUTO",
        export_image_quality=82,
        export_normals=True,
        export_tangents=False,
        export_materials="EXPORT",
    )

    sz_mb = os.path.getsize(OUT_GLB) / (1024.0 * 1024.0)
    print("EXPORTED: %s (%.2f MB, verts=%d, tris=%d, total=%.1fs)" % (OUT_GLB, sz_mb, total_verts, total_tris, time.time() - t_start))
    assert sz_mb <= 4.5, "GLB exceeds 4.5 MB limit: %.2f MB" % sz_mb


if __name__ == "__main__":
    main()
