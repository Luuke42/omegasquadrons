# ==============================================================================
# Omega Squadrons v0.25.5 - XHigh Film-Reference AAA A/SF-01 B-Wing Cockpit
# Slayn & Korpil A/SF-01 B-Wing Heavy Assault Starfighter Cylindrical Gyro-Pod
# Primary References: Star Wars: Squadrons B-Wing Cockpit POV & ROTJ Studio Pod
#
# Built for Blender 5.3.1 -> Packed GLB for Godot 4 (bwing_v0255.glb)
# Strictly 7-bit ASCII. Zero primitive placeholders. Target: 42,000-58,000 tris.
# ==============================================================================

import os
import math
import tempfile
import bpy
import bmesh
from mathutils import Vector, Matrix
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SCRATCH_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch"
)
OUT_GLB = os.path.join(REPO_ROOT, "assets", "fotg", "cockpits", "bwing.glb")
OUT_STUDIO = os.path.join(SCRATCH_DIR, "v0255_bwing_cockpit_studio.png")

TEX_DIR = os.path.join(tempfile.gettempdir(), "bwing_cockpit_v0255_tex")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(SCRATCH_DIR, exist_ok=True)

# Exact 512x512 non-overlapping pixel rect dictionary for BWing_cockpit-HUD
# UV conversion: u = x / 512.0, v = 1.0 - (y / 512.0)
HUD_RECTS = {
    "BW_CENTER_CRT":    (  8,   8, 344, 212),  # 336x204 (1.65:1) Center olive-green starburst targeting CRT
    "BW_TOP_RIGHT":     (354,   8, 504, 112),  # 150x104 (1.44:1) Upper-right armament dials & counter windows
    "BW_AUX_ROUND":     (378, 122, 480, 224),  # 102x102 (1.00:1) Far-right circular olive crosshair dial
    "BW_RADAR_ROUND":   (  8, 224, 176, 392),  # 168x168 (1.00:1) Upper-left circular green radar drum
    "BW_SPEED_COL":     (188, 224, 294, 392),  # 106x168 (0.63:1) Lower-left vertical speed & power column
    "BW_SHIP_HOLO":     (308, 234, 476, 402),  # 168x168 (1.00:1) Lower-right square lime B-Wing shield schematic
    "BW_SIDE_CONSOLES": (  8, 412, 504, 504),  # 496x 92 (5.39:1) Port & starboard side-console tactical strips
}

# ==============================================================================
# UNIFIED ANALYTICAL CYLINDRICAL GYRO-POD PROFILE (ZERO GAPS, ZERO BLEED!)
# Coordinate convention: Pilot eye at (0,0,0), +Y forward, +Z up, +X right
# ==============================================================================

POD_Z_AXIS = -0.105


def _pod_z_center(y):
    # Cylindrical gyro-ring axis aft of y=0.16, curving smoothly into rounded nose cone at y=0.94
    if y <= 0.16:
        return POD_Z_AXIS
    t = max(0.0, min(1.0, (y - 0.16) / 0.78))
    return POD_Z_AXIS - 0.155 * (t ** 1.35)


def _pod_outer_radius(y):
    # Smooth elliptical ogive cylindrical pod profile along Y (max R <= 0.565 -> |x| <= 0.605 w/ ribs)
    if y <= -0.30:
        return 0.562
    if y <= 0.16:
        t = (y + 0.30) / 0.46
        return 0.562 - 0.014 * (t * t)
    t = max(0.0, min(1.0, (y - 0.16) / 0.785))
    return 0.548 * math.sqrt(max(0.036, 1.0 - (0.962 * t) ** 2.10))


def _pod_sill_z(y):
    # Panoramic dark-gunmetal lower canopy sill height along Y (strictly <= -0.220 for y > -0.25)
    t = max(0.0, min(1.0, (y + 0.34) / 1.16))
    return -0.246 - 0.014 * math.sin(t * math.pi * 0.62)


def _pod_sill_x(y, r_offset=0.0):
    r = max(0.10, _pod_outer_radius(y) + r_offset)
    dz = _pod_sill_z(y) - _pod_z_center(y)
    return math.sqrt(max(0.002, r * r - dz * dz))


def _pod_inner_x_at_z(y, z, margin=0.034):
    # Maximum safe |x| strictly inside cylindrical inner skin at given (y, z)
    r_in = max(0.06, _pod_outer_radius(y) - margin)
    dz = z - _pod_z_center(y)
    sq = r_in * r_in - dz * dz
    return math.sqrt(max(0.0, sq))


def _panel_basis(yaw_deg=0.0, tilt_deg=10.0, roll_deg=0.0):
    # Local orthonormal basis facing pilot eye (-Y with slight upward tilt + yaw)
    # Returns (right, up, fwd_away, normal_to_pilot)
    m = (
        Matrix.Rotation(math.radians(yaw_deg), 3, "Z")
        @ Matrix.Rotation(math.radians(tilt_deg), 3, "X")
        @ Matrix.Rotation(math.radians(roll_deg), 3, "Y")
    )
    r_v = (m @ Vector((1.0, 0.0, 0.0))).normalized()
    f_v = (m @ Vector((0.0, 1.0, 0.0))).normalized()
    u_v = (m @ Vector((0.0, 0.0, 1.0))).normalized()
    return r_v, u_v, f_v, -f_v


# ==============================================================================
# 1. PROCEDURAL 2K / 1K / 512 PBR TEXTURE SYNTHESIS (NumPy + PIL)
#    Strict Physical Separation: Gunmetal Alloy, Brushed Steel, Rebel Hull Paint,
#    Rebel Teal Paint, Red Anodized Aluminum, Molded ABS Plastic, Tan Leather
# ==============================================================================

def _fbm_noise(h, w, octaves=5, seed=42):
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w), dtype=np.float32)
    amp = 1.0
    tot = 0.0
    for oc in range(octaves):
        freq = 4 * (2 ** oc)
        gh = max(2, min(h // 2, freq))
        gw = max(2, min(w // 2, freq))
        grid = rng.random((gh, gw), dtype=np.float32)
        im = Image.fromarray((grid * 255.0).astype(np.uint8), mode="L")
        im = im.resize((w, h), resample=Image.BICUBIC)
        out += (np.asarray(im, dtype=np.float32) / 255.0) * amp
        tot += amp
        amp *= 0.5
    out /= max(tot, 1e-6)
    return np.clip(out, 0.0, 1.0)


def _height_to_normal(height_f32, strength=2.6):
    h = height_f32.astype(np.float32)
    dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * 0.5
    dy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * 0.5
    nx = -dx * strength
    ny = dy * strength
    nz = np.ones_like(h, dtype=np.float32)
    inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    nx *= inv
    ny *= inv
    nz *= inv
    return np.stack([
        np.clip((nx * 0.5 + 0.5) * 255.0, 0, 255),
        np.clip((ny * 0.5 + 0.5) * 255.0, 0, 255),
        np.clip((nz * 0.5 + 0.5) * 255.0, 0, 255),
    ], axis=-1).astype(np.uint8)


def _save_tex(arr_u8, filename, is_png=False, quality=90):
    path = os.path.join(TEX_DIR, filename)
    im = Image.fromarray(arr_u8)
    if is_png:
        im.save(path, format="PNG", optimize=True)
    else:
        im.save(path, format="JPEG", quality=quality, subsampling=0)
    return path


def _load_pil_font(size):
    for name in ("consolab.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf", "arial.ttf"):
        for root in (r"C:\Windows\Fonts", "/usr/share/fonts/truetype/dejavu"):
            p = os.path.join(root, name)
            if os.path.exists(p):
                try:
                    return ImageFont.truetype(p, size)
                except Exception:
                    pass
    return ImageFont.load_default()


def _gen_gunmetal_alloy_2k():
    # 2048x2048 Anodized dark gunmetal-slate aerospace alloy (gyro ring, sills, console body)
    # metallic = 0.58..0.72 -> 0.94 worn edges; roughness = 0.24..0.40 / 0.64 crevices
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=101)
    n2 = _fbm_noise(S, S, 5, seed=109)
    n3 = _fbm_noise(S, S, 4, seed=113)

    rng_b = np.random.default_rng(127)
    br = rng_b.normal(0.0, 1.0, (S, 84)).astype(np.float32)
    brush = np.asarray(
        Image.fromarray(np.clip(br * 42 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    sc_im = Image.new("L", (S, S), 0)
    sd = ImageDraw.Draw(sc_im)
    rng_s = np.random.default_rng(139)
    for _ in range(1600):
        x0 = int(rng_s.integers(0, S))
        y0 = int(rng_s.integers(0, S))
        ang = float(rng_s.uniform(0.0, math.pi * 2.0))
        ln = float(rng_s.uniform(14.0, 92.0))
        sd.line([(x0, y0), (int(x0 + math.cos(ang) * ln), int(y0 + math.sin(ang) * ln))],
                fill=int(rng_s.integers(95, 235)), width=1)

    panel_im = Image.new("L", (S, S), 218)
    edge_im = Image.new("L", (S, S), 0)
    crev_im = Image.new("L", (S, S), 0)
    pd = ImageDraw.Draw(panel_im)
    ed = ImageDraw.Draw(edge_im)
    cd = ImageDraw.Draw(crev_im)

    for k in range(0, S, 512):
        pd.line([(k, 0), (k, S)], fill=64, width=3)
        pd.line([(0, k), (S, k)], fill=64, width=3)
        cd.line([(k, 0), (k, S)], fill=182, width=7)
        cd.line([(0, k), (S, k)], fill=182, width=7)
        ed.line([(k + 3, 0), (k + 3, S)], fill=124, width=2)
        ed.line([(0, k + 3), (S, k + 3)], fill=124, width=2)

    for gy in range(0, S, 512):
        for gx in range(0, S, 512):
            pd.rectangle([gx + 40, gy + 40, gx + 472, gy + 236], outline=86, width=2)
            ed.rectangle([gx + 43, gy + 43, gx + 469, gy + 233], outline=105, width=2)
            for rx in (gx + 58, gx + 454):
                for ry in (gy + 58, gy + 218):
                    pd.ellipse([rx - 4, ry - 4, rx + 4, ry + 4], fill=60)
                    ed.ellipse([rx - 6, ry - 6, rx + 6, ry + 6], outline=120, width=1)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(0.9)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.4)), dtype=np.float32) / 255.0
    crev = np.asarray(crev_im.filter(ImageFilter.GaussianBlur(2.2)), dtype=np.float32) / 255.0
    scratches = np.asarray(sc_im.filter(ImageFilter.GaussianBlur(0.4)), dtype=np.float32) / 255.0

    wear = np.clip(edge * (0.24 + 0.92 * np.clip(n2 - 0.40, 0.0, 1.0)) + scratches * 0.36, 0.0, 1.0)
    grime = np.clip(crev * 0.74 + np.clip((n1 - 0.55) * 1.4, 0.0, 1.0) * 0.26, 0.0, 1.0)

    base_r = 46.0 + (n1 - 0.5) * 16.0 + brush * 11.0 - grime * 14.0
    base_g = 50.0 + (n1 - 0.5) * 16.0 + brush * 11.0 - grime * 14.0
    base_b = 56.0 + (n1 - 0.5) * 17.0 + brush * 12.0 - grime * 13.0

    r = base_r * (1.0 - wear * 0.54) + 168.0 * (wear * 0.54)
    g = base_g * (1.0 - wear * 0.54) + 172.0 * (wear * 0.54)
    b = base_b * (1.0 - wear * 0.54) + 178.0 * (wear * 0.54)

    ao = np.clip(0.36 + 0.64 * panel, 0.28, 1.0)
    albedo_u8 = np.clip(np.stack([r * ao, g * ao, b * ao], axis=-1), 0, 255).astype(np.uint8)

    rough = 0.31 + (n2 - 0.5) * 0.14 + brush * 0.06
    rough = rough * (1.0 - grime * 0.82) + 0.64 * (grime * 0.82)
    rough = rough * (1.0 - wear * 0.62) + 0.18 * (wear * 0.62)
    rough = np.clip(rough, 0.18, 0.65)

    metal = 0.65 + (n3 - 0.5) * 0.14 - grime * 0.26
    metal = metal * (1.0 - wear) + 0.94 * wear
    metal = np.clip(metal, 0.32, 0.94)

    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    height = panel * 0.56 + n2 * 0.18 + brush * 0.14 + n3 * 0.08 - scratches * 0.14
    normal_u8 = _height_to_normal(height, strength=3.1)

    return (
        _save_tex(albedo_u8, "bw_gunmetal_col.jpg", quality=92),
        _save_tex(orm, "bw_gunmetal_orm.jpg", quality=90),
        _save_tex(normal_u8, "bw_gunmetal_nrm.png", is_png=True),
    )


def _gen_brushed_steel_1k():
    # 1024x1024 Machined Brushed Steel / Chrome Hardware
    # metallic = 0.92..0.96, roughness = 0.14..0.28
    S = 1024
    n1 = _fbm_noise(S, S, 4, seed=211)
    rng = np.random.default_rng(223)
    st1 = rng.normal(0.0, 1.0, (S, 38)).astype(np.float32)
    streak = np.asarray(
        Image.fromarray(np.clip(st1 * 48 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5
    st2 = rng.normal(0.0, 1.0, (S, 128)).astype(np.float32)
    fine_s = np.asarray(
        Image.fromarray(np.clip(st2 * 40 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    v = np.clip(192.0 + streak * 36.0 + fine_s * 16.0 + (n1 - 0.5) * 16.0, 124, 246)
    col_u8 = np.stack([v * 0.98, v, v * 1.02], axis=-1).clip(0, 255).astype(np.uint8)
    rough = np.clip(0.19 + streak * 0.08 + fine_s * 0.05 + (n1 - 0.5) * 0.05, 0.14, 0.28)
    metal = np.clip(0.94 + streak * 0.03, 0.92, 0.96)
    ao = np.clip(0.92 + streak * 0.08, 0.80, 1.0)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    nrm_u8 = _height_to_normal(0.5 + streak * 0.42 + fine_s * 0.22 + n1 * 0.12, strength=2.4)

    return (
        _save_tex(col_u8, "bw_steel_col.jpg", quality=92),
        _save_tex(orm, "bw_steel_orm.jpg", quality=90),
        _save_tex(nrm_u8, "bw_steel_nrm.png", is_png=True),
    )


def _gen_rebel_hull_1k(base_rgb, prefix, seed_base):
    # 1024x1024 Weathered Rebel Exterior Pod Paint (Off-White or Muted Teal/Slate)
    # metallic = 0.14 paint -> 0.86 chipped edges, roughness = 0.28..0.44, Coat 0.42 / 0.18
    S = 1024
    n1 = _fbm_noise(S, S, 5, seed=seed_base)
    n2 = _fbm_noise(S, S, 4, seed=seed_base + 7)

    panel_im = Image.new("L", (S, S), 218)
    edge_im = Image.new("L", (S, S), 0)
    pd = ImageDraw.Draw(panel_im)
    ed = ImageDraw.Draw(edge_im)
    for k in range(0, S, 256):
        pd.line([(k, 0), (k, S)], fill=68, width=3)
        pd.line([(0, k), (S, k)], fill=68, width=3)
        ed.line([(k + 3, 0), (k + 3, S)], fill=165, width=2)
        ed.line([(0, k + 3), (S, k + 3)], fill=165, width=2)
    for gy in range(0, S, 256):
        for gx in range(0, S, 256):
            for rx in (gx + 22, gx + 234):
                for ry in (gy + 22, gy + 234):
                    pd.ellipse([rx - 3, ry - 3, rx + 3, ry + 3], fill=55)

    sc_im = Image.new("L", (S, S), 0)
    sd = ImageDraw.Draw(sc_im)
    rng = np.random.default_rng(seed_base + 19)
    for _ in range(420):
        x0 = int(rng.integers(0, S))
        y0 = int(rng.integers(0, S))
        ang = float(rng.uniform(0.0, math.pi * 2.0))
        ln = float(rng.uniform(10.0, 52.0))
        sd.line([(x0, y0), (int(x0 + math.cos(ang) * ln), int(y0 + math.sin(ang) * ln))],
                fill=int(rng.integers(95, 225)), width=2)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
    scratches = np.asarray(sc_im.filter(ImageFilter.GaussianBlur(0.5)), dtype=np.float32) / 255.0

    chip = np.clip(edge * np.clip((n1 - 0.44) * 2.5, 0.0, 1.0) + scratches * 0.44, 0.0, 1.0)
    grime = np.clip((n1 - 0.44) * 1.6, 0.0, 1.0)

    r = base_rgb[0] - grime * 28.0 + (n2 - 0.5) * 16.0
    g = base_rgb[1] - grime * 26.0 + (n2 - 0.5) * 15.0
    b = base_rgb[2] - grime * 24.0 + (n2 - 0.5) * 15.0

    col = np.stack([r, g, b], axis=-1)
    bare_metal = np.array([156.0, 160.0, 166.0], dtype=np.float32)
    col = col * (1.0 - chip[..., None] * 0.78) + bare_metal * (chip[..., None] * 0.78)

    ao = np.clip(0.46 + 0.54 * panel, 0.38, 1.0)
    albedo_u8 = np.clip(col * ao[..., None], 0, 255).astype(np.uint8)
    rough = np.clip(0.35 + grime * 0.11 + (n2 - 0.5) * 0.08 - chip * 0.14, 0.28, 0.44)
    metal = np.clip(0.14 + chip * 0.72, 0.14, 0.86)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    nrm_u8 = _height_to_normal(panel * 0.62 + n2 * 0.26 - chip * 0.18, strength=2.6)

    return (
        _save_tex(albedo_u8, f"{prefix}_col.jpg", quality=92),
        _save_tex(orm, f"{prefix}_orm.jpg", quality=90),
        _save_tex(nrm_u8, f"{prefix}_nrm.png", is_png=True),
    )


def _gen_red_anodized_512():
    # 512x512 Anodized Crimson-Red Hydraulic Strut Sleeves (metallic = 0.78, rough = 0.22, Coat 0.35 / 0.14)
    S = 512
    n1 = _fbm_noise(S, S, 4, seed=353)
    rng = np.random.default_rng(359)
    lathe = rng.normal(0.0, 1.0, (S, 24)).astype(np.float32)
    rings = np.asarray(
        Image.fromarray(np.clip(lathe * 40 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    r = np.clip(172.0 + rings * 24.0 + (n1 - 0.5) * 16.0, 114, 218)
    g = np.clip( 20.0 + rings *  7.0 + (n1 - 0.5) *  6.0,   8,  42)
    b = np.clip( 18.0 + rings *  7.0 + (n1 - 0.5) *  6.0,   8,  40)
    col_u8 = np.stack([r, g, b], axis=-1).astype(np.uint8)

    rough = np.clip(0.22 + rings * 0.04 + (n1 - 0.5) * 0.04, 0.17, 0.27)
    metal = np.clip(0.78 + rings * 0.03, 0.74, 0.82)
    ao = np.clip(0.90 + rings * 0.08, 0.78, 1.0)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    nrm_u8 = _height_to_normal(0.5 + rings * 0.45 + n1 * 0.15, strength=2.0)

    return (
        _save_tex(col_u8, "bw_red_anod_col.jpg", quality=92),
        _save_tex(orm, "bw_red_anod_orm.jpg", quality=90),
        _save_tex(nrm_u8, "bw_red_anod_nrm.png", is_png=True),
    )


def _gen_molded_plastic_512(base_rgb, prefix, seed_base, rough_mid=0.22):
    # 512x512 True Dielectric Molded ABS Plastic (metallic = 0.0 everywhere!)
    S = 512
    n1 = _fbm_noise(S, S, 4, seed=seed_base)
    n2 = _fbm_noise(S, S, 5, seed=seed_base + 11)

    mold_im = Image.new("L", (S, S), 228)
    md = ImageDraw.Draw(mold_im)
    for k in range(0, S, 128):
        md.line([(k, 0), (k, S)], fill=108, width=2)
        md.line([(0, k), (S, k)], fill=108, width=2)
    mold = np.asarray(mold_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0

    r = np.clip((base_rgb[0] + (n1 - 0.5) * 9.0) * (0.72 + 0.28 * mold), 10, 210)
    g = np.clip((base_rgb[1] + (n1 - 0.5) * 9.0) * (0.72 + 0.28 * mold), 10, 210)
    b = np.clip((base_rgb[2] + (n1 - 0.5) * 10.0) * (0.72 + 0.28 * mold), 10, 215)
    albedo_u8 = np.stack([r, g, b], axis=-1).astype(np.uint8)

    rough = np.clip(rough_mid + (n1 - 0.5) * 0.08 + (1.0 - mold) * 0.08, 0.18, 0.34)
    metal = np.zeros((S, S), dtype=np.float32)
    ao = np.clip(0.72 + 0.28 * mold, 0.56, 1.0)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    nrm_u8 = _height_to_normal(mold * 0.72 + n2 * 0.18 + n1 * 0.10, strength=1.15)

    return (
        _save_tex(albedo_u8, f"{prefix}_col.jpg", quality=90),
        _save_tex(orm, f"{prefix}_orm.jpg", quality=88),
        _save_tex(nrm_u8, f"{prefix}_nrm.png", is_png=True),
    )


def _gen_tan_leather_512():
    # 512x512 Iconic Warm Tan/Camel Pebbled Ribbed Pilot Seat Leather (Refs 2, 3, 5!)
    # metallic = 0.0 everywhere, roughness = 0.56..0.68
    S = 512
    n1 = _fbm_noise(S, S, 5, seed=503)
    n2 = _fbm_noise(S, S, 6, seed=509)

    stitch_im = Image.new("L", (S, S), 220)
    sd = ImageDraw.Draw(stitch_im)
    for x in range(64, S, 128):
        sd.line([(x, 0), (x, S)], fill=52, width=5)
        for y in range(8, S, 16):
            sd.line([(x - 6, y), (x - 6, y + 7)], fill=165, width=2)
    stitch = np.asarray(stitch_im.filter(ImageFilter.GaussianBlur(1.3)), dtype=np.float32) / 255.0

    r = np.clip((146.0 + (n1 - 0.5) * 26.0 + (n2 - 0.5) * 16.0) * (0.58 + 0.42 * stitch), 42, 198)
    g = np.clip((108.0 + (n1 - 0.5) * 22.0 + (n2 - 0.5) * 13.0) * (0.58 + 0.42 * stitch), 30, 152)
    b = np.clip(( 72.0 + (n1 - 0.5) * 16.0 + (n2 - 0.5) * 10.0) * (0.58 + 0.42 * stitch), 18, 108)
    albedo_u8 = np.stack([r, g, b], axis=-1).astype(np.uint8)

    rough = np.clip(0.61 + (n2 - 0.5) * 0.10 + (1.0 - stitch) * 0.08, 0.56, 0.68)
    metal = np.zeros((S, S), dtype=np.float32)
    ao = np.clip(0.56 + 0.44 * stitch, 0.46, 1.0)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    nrm_u8 = _height_to_normal(stitch * 0.64 + n2 * 0.28 + n1 * 0.08, strength=2.6)

    return (
        _save_tex(albedo_u8, "bw_tan_leather_col.jpg", quality=92),
        _save_tex(orm, "bw_tan_leather_orm.jpg", quality=90),
        _save_tex(nrm_u8, "bw_tan_leather_nrm.png", is_png=True),
    )


def _gen_bwing_hud_preview_512():
    # Crisp 512x512 Star Wars: Squadrons B-Wing HUD preview atlas matching Ref 1!
    S = 512
    im = Image.new("RGB", (S, S), (8, 11, 10))
    dr = ImageDraw.Draw(im)

    font_lg = _load_pil_font(28)
    font_md = _load_pil_font(18)
    font_sm = _load_pil_font(13)

    # ------------------------------------------------------------------
    # 1. BW_CENTER_CRT (336x204): Hooded olive-green starburst targeting CRT
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["BW_CENTER_CRT"]
    dr.rectangle([x0, y0, x1, y1], fill=(50, 66, 18), outline=(24, 34, 10), width=4)
    dr.rectangle([x0 + 6, y0 + 6, x1 - 6, y1 - 6], fill=(60, 78, 22), outline=(38, 52, 16), width=2)
    for sy in range(y0 + 8, y1 - 8, 4):
        dr.line([(x0 + 8, sy), (x1 - 8, sy)], fill=(50, 64, 18), width=1)

    # Left half: iconic crisp glowing WHITE 8-spoke starburst targeting reticle (Ref 1!)
    scx = x0 + 96
    scy = (y0 + y1) // 2 + 2
    white_hi = (248, 254, 236)
    for k in range(8):
        ang = math.radians(k * 45.0)
        ca, sa = math.cos(ang), math.sin(ang)
        if k % 2 == 0:
            dr.line([(scx + ca * 10, scy + sa * 10), (scx + ca * 44, scy + sa * 44)], fill=white_hi, width=3)
            tx, ty = -sa, ca
            for r_t in (24, 34):
                px, py = scx + ca * r_t, scy + sa * r_t
                dr.line([(px - tx * 5, py - ty * 5), (px + tx * 5, py + ty * 5)], fill=white_hi, width=2)
        else:
            for r_s in (12, 24, 36, 48):
                dr.line([
                    (scx + ca * r_s, scy + sa * r_s),
                    (scx + ca * (r_s + 7), scy + sa * (r_s + 7)),
                ], fill=white_hi, width=3)
    dr.ellipse([scx - 6, scy - 6, scx + 6, scy + 6], outline=white_hi, width=2)
    dr.ellipse([scx - 2, scy - 2, scx + 2, scy + 2], fill=white_hi)

    # Right half: recessed dark-olive tactical data boxes & indicator bars (Ref 1!)
    rx0, rx1 = x0 + 178, x1 - 16
    dr.rectangle([rx0, y0 + 18, rx1, y1 - 18], fill=(44, 58, 16), outline=(34, 46, 12), width=2)
    dr.rectangle([rx0 + 10, y0 + 30, rx1 - 10, y0 + 66], fill=(54, 70, 20), outline=(78, 98, 28), width=2)
    dr.rectangle([rx0 + 10, y0 + 78, rx1 - 10, y0 + 118], fill=(72, 82, 22), outline=(96, 108, 30), width=2)
    dr.rectangle([rx0 + 10, y0 + 130, rx1 - 10, y1 - 28], fill=(38, 52, 14), outline=(66, 86, 24), width=2)
    for bi in range(6):
        bx = rx0 + 18 + bi * 18
        dr.rectangle([bx, y0 + 88, bx + 11, y0 + 110], fill=(104, 118, 34))
    dr.text((rx0 + 22, y0 + 40), "TGT LOCK", fill=(108, 132, 42), font=font_sm)
    dr.text((rx0 + 22, y0 + 142), "ION / PRI", fill=(98, 122, 38), font=font_sm)

    # ------------------------------------------------------------------
    # 2. BW_RADAR_ROUND (168x168): Upper-left circular emerald-green radar drum
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["BW_RADAR_ROUND"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    rad = (x1 - x0) // 2 - 4
    dr.rectangle([x0, y0, x1, y1], fill=(16, 30, 12))
    dr.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(30, 62, 18), outline=(124, 218, 68), width=4)
    dr.ellipse([cx - int(rad * 0.62), cy - int(rad * 0.62), cx + int(rad * 0.62), cy + int(rad * 0.62)],
               outline=(86, 162, 48), width=2)
    dr.ellipse([cx - int(rad * 0.28), cy - int(rad * 0.28), cx + int(rad * 0.28), cy + int(rad * 0.28)],
               outline=(128, 224, 76), width=2)
    for deg in (45, 135, 225, 315):
        ar = math.radians(deg)
        dr.line([
            (cx + math.cos(ar) * 20, cy + math.sin(ar) * 20),
            (cx + math.cos(ar) * (rad - 4), cy + math.sin(ar) * (rad - 4)),
        ], fill=(112, 198, 62), width=2)
    dr.ellipse([cx - 3, cy - 3, cx + 3, cy + 3], fill=(240, 255, 240))
    dr.ellipse([cx + 12, cy - 10, cx + 22, cy], fill=(242, 42, 34), outline=(255, 140, 120), width=1)
    dr.ellipse([cx + 38, cy + 30, cx + 52, cy + 44], fill=(176, 186, 74), outline=(228, 240, 120), width=1)
    dr.rectangle([cx - rad + 8, cy + 4, cx - rad + 20, cy + 16], fill=(212, 232, 190), outline=(42, 64, 30), width=1)

    # ------------------------------------------------------------------
    # 3. BW_SPEED_COL (106x168): Lower-left vertical speed & power column
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["BW_SPEED_COL"]
    dr.rectangle([x0, y0, x1, y1], fill=(24, 30, 34), outline=(66, 76, 84), width=3)
    dr.rectangle([x0 + 8, y0 + 6, x1 - 36, y0 + 36], fill=(10, 22, 28), outline=(44, 82, 98), width=2)
    dr.text((x0 + 18, y0 + 6), "99", fill=(90, 246, 255), font=font_lg)

    for bi in range(9):
        by0 = y0 + 44 + bi * 13
        by1 = by0 + 9
        col_l = (242, 244, 152) if bi < 8 else (238, 252, 255)
        dr.rectangle([x0 + 8, by0, x0 + 28, by1], fill=col_l)
        col_r = (76, 222, 248) if bi >= 2 else (36, 98, 120)
        if bi == 8:
            col_r = (66, 156, 210)
        dr.rectangle([x0 + 32, by0, x0 + 58, by1], fill=col_r)

    for pi in range(9):
        py0 = y0 + 10 + pi * 11
        py1 = py0 + 7
        dr.rectangle([x0 + 66, py0, x0 + 75, py1], fill=(78, 214, 245) if pi < 7 else (218, 52, 44))
        dr.rectangle([x0 + 79, py0, x0 + 88, py1], fill=(54, 42, 42) if pi < 6 else (48, 232, 112))
        dr.rectangle([x0 + 91, py0, x0 + 99, py1], fill=(64, 52, 54) if pi < 7 else (72, 248, 128))

    ay_c = y1 - 24
    ax_c = x0 + 82
    for dx, dy in ((-14, 0), (14, 0), (0, -13), (0, 13)):
        dr.rectangle([ax_c + dx - 6, ay_c + dy - 5, ax_c + dx + 6, ay_c + dy + 5],
                     fill=(162, 168, 174), outline=(52, 56, 60), width=1)
    dr.rectangle([ax_c - 6, ay_c - 5, ax_c + 6, ay_c + 5], fill=(96, 102, 108))

    # ------------------------------------------------------------------
    # 4. BW_TOP_RIGHT (150x104): Upper-right cream/amber dials & counters ("1", "5")
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["BW_TOP_RIGHT"]
    dr.rectangle([x0, y0, x1, y1], fill=(22, 26, 28), outline=(72, 78, 84), width=3)
    for di in range(3):
        dcx = x0 + 26 + di * 48
        dcy = y0 + 28
        dr.ellipse([dcx - 20, dcy - 20, dcx + 20, dcy + 20], fill=(242, 224, 152), outline=(88, 76, 46), width=3)
        dr.ellipse([dcx - 13, dcy - 13, dcx + 13, dcy + 13], outline=(48, 42, 24), width=2)
        if di == 0:
            dr.polygon([(dcx, dcy - 9), (dcx + 7, dcy + 6), (dcx - 7, dcy + 6)], fill=(36, 32, 18))
        elif di == 1:
            for dot_x, dot_y in ((0, -7), (-6, 4), (6, 4)):
                dr.ellipse([dcx + dot_x - 3, dcy + dot_y - 3, dcx + dot_x + 3, dcy + dot_y + 3], fill=(36, 32, 18))
        else:
            dr.rectangle([dcx - 6, dcy - 6, dcx + 6, dcy + 6], outline=(36, 32, 18), width=3)
            dr.ellipse([dcx - 2, dcy - 2, dcx + 2, dcy + 2], fill=(36, 32, 18))

    dcx0, dcy0 = x0 + 26, y0 + 76
    dr.ellipse([dcx0 - 18, dcy0 - 18, dcx0 + 18, dcy0 + 18], fill=(210, 194, 134), outline=(74, 68, 44), width=3)
    for k in range(6):
        a = math.radians(k * 60.0)
        dr.line([(dcx0, dcy0), (dcx0 + math.cos(a) * 14, dcy0 + math.sin(a) * 14)], fill=(44, 40, 26), width=2)

    for ci, txt in enumerate(("1", "5")):
        ccx = x0 + 74 + ci * 48
        ccy = y0 + 76
        dr.ellipse([ccx - 18, ccy - 18, ccx + 18, ccy + 18], fill=(16, 20, 22), outline=(112, 118, 124), width=3)
        dr.text((ccx - 6, ccy - 11), txt, fill=(232, 242, 236), font=font_md)

    # ------------------------------------------------------------------
    # 5. BW_SHIP_HOLO (168x168): Lower-right square lime B-Wing shield schematic
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["BW_SHIP_HOLO"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    dr.rectangle([x0, y0, x1, y1], fill=(14, 34, 16), outline=(56, 128, 60), width=4)
    dr.ellipse([cx - 66, cy - 66, cx + 66, cy + 66], outline=(36, 138, 42), width=10)
    dr.ellipse([cx - 60, cy - 60, cx + 60, cy + 60], outline=(84, 252, 92), width=6)
    dr.ellipse([cx - 52, cy - 52, cx + 52, cy + 52], outline=(32, 108, 38), width=2)

    w_col = (242, 255, 240)
    dr.rounded_rectangle([cx - 42, cy - 11, cx - 12, cy + 12], radius=8, fill=w_col)
    dr.rectangle([cx - 18, cy - 16, cx - 4, cy + 14], fill=w_col)
    dr.polygon([
        (cx - 8, cy - 8), (cx + 38, cy - 4), (cx + 42, cy + 1),
        (cx + 36, cy + 6), (cx - 8, cy + 10),
    ], fill=w_col)
    dr.polygon([(cx - 10, cy - 16), (cx + 12, cy - 8), (cx - 10, cy - 6)], fill=w_col)
    dr.polygon([(cx - 10, cy + 16), (cx + 14, cy + 9), (cx - 10, cy + 7)], fill=w_col)
    dr.polygon([(cx - 38, cy - 8), (cx - 22, cy - 8), (cx - 24, cy - 2), (cx - 36, cy - 2)], fill=(20, 48, 22))

    # ------------------------------------------------------------------
    # 6. BW_AUX_ROUND (102x102): Far-right circular olive crosshair dial
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["BW_AUX_ROUND"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    rad = (x1 - x0) // 2 - 4
    dr.rectangle([x0, y0, x1, y1], fill=(22, 34, 16))
    dr.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(42, 60, 24), outline=(104, 146, 56), width=4)
    dr.ellipse([cx - rad + 9, cy - rad + 9, cx + rad - 9, cy + rad - 9], outline=(62, 86, 34), width=2)
    dr.line([(cx - 24, cy), (cx + 24, cy)], fill=(242, 250, 232), width=4)
    dr.line([(cx, cy - 22), (cx, cy + 22)], fill=(242, 250, 232), width=4)

    # ------------------------------------------------------------------
    # 7. BW_SIDE_CONSOLES (496x92): Port & starboard side-console telemetry strips
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["BW_SIDE_CONSOLES"]
    dr.rectangle([x0, y0, x1, y1], fill=(14, 18, 20), outline=(66, 86, 78), width=3)
    seg_w = (x1 - x0 - 24) // 4
    for si in range(4):
        sx0 = x0 + 8 + si * (seg_w + 4)
        sx1 = sx0 + seg_w - 4
        dr.rectangle([sx0, y0 + 8, sx1, y1 - 8], fill=(18, 28, 24), outline=(58, 92, 64), width=2)
        if si == 0:
            for bi in range(4):
                by = y0 + 16 + bi * 16
                bw = int((sx1 - sx0 - 16) * (0.90 - bi * 0.14))
                dr.rectangle([sx0 + 8, by, sx0 + 8 + bw, by + 10],
                             fill=(82, 242, 118) if bi < 3 else (246, 178, 42))
        elif si == 1:
            for ci in range(5):
                bx = sx0 + 10 + ci * 20
                bh = 18 + ((ci * 15) % 40)
                dr.rectangle([bx, y1 - 14 - bh, bx + 13, y1 - 14],
                             fill=(76, 224, 248) if ci % 2 == 0 else (242, 208, 72))
        elif si == 2:
            for ri in range(3):
                for ci in range(4):
                    px = sx0 + 12 + ci * 24
                    py = y0 + 16 + ri * 20
                    c_p = [(242, 54, 42), (62, 148, 252), (248, 198, 44), (72, 242, 112)][(ri + ci) % 4]
                    dr.rectangle([px, py, px + 16, py + 12], fill=c_p)
        else:
            dr.rectangle([sx0 + 10, y0 + 16, sx1 - 10, y0 + 36], fill=(214, 52, 38), outline=(248, 184, 62), width=2)
            dr.rectangle([sx0 + 10, y0 + 44, sx1 - 22, y0 + 60], fill=(82, 242, 118))
            dr.rectangle([sx0 + 10, y0 + 66, sx1 - 36, y0 + 78], fill=(76, 224, 248))

    return _save_tex(np.asarray(im, dtype=np.uint8), "bwing_hud_preview_512.png", is_png=True)


# ==============================================================================
# 2. BLENDER 5.3.1 PBR MATERIAL BUILDER (STRICT METAL VS DIELECTRIC PLASTIC!)
# ==============================================================================

def _set_bsdf_input(bsdf, name, val):
    inp = bsdf.inputs.get(name)
    if inp is not None:
        inp.default_value = val


def _make_pbr_mat(name, col_p, orm_p, nrm_p, normal_strength=0.95,
                  coat_weight=0.0, coat_rough=0.14, spec_ior=0.52):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    _set_bsdf_input(bsdf, "Coat Weight", coat_weight)
    _set_bsdf_input(bsdf, "Coat Roughness", coat_rough)
    _set_bsdf_input(bsdf, "Specular IOR Level", spec_ior)

    tex_c = nt.nodes.new("ShaderNodeTexImage")
    tex_c.image = bpy.data.images.load(col_p, check_existing=True)
    tex_c.image.colorspace_settings.name = "sRGB"
    tex_c.image.pack()
    nt.links.new(tex_c.outputs["Color"], bsdf.inputs["Base Color"])

    tex_orm = nt.nodes.new("ShaderNodeTexImage")
    tex_orm.image = bpy.data.images.load(orm_p, check_existing=True)
    tex_orm.image.colorspace_settings.name = "Non-Color"
    tex_orm.image.pack()
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    tex_n = nt.nodes.new("ShaderNodeTexImage")
    tex_n.image = bpy.data.images.load(nrm_p, check_existing=True)
    tex_n.image.colorspace_settings.name = "Non-Color"
    tex_n.image.pack()
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = normal_strength
    nt.links.new(tex_n.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def _make_solid_mat(name, base_col, rough=0.40, metal=0.0, emissive=None, em_str=0.0,
                    coat_weight=0.0, coat_rough=0.12, spec_ior=0.50):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_col, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    _set_bsdf_input(bsdf, "Coat Weight", coat_weight)
    _set_bsdf_input(bsdf, "Coat Roughness", coat_rough)
    _set_bsdf_input(bsdf, "Specular IOR Level", spec_ior)
    if emissive is not None and em_str > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emissive, 1.0)
        bsdf.inputs["Emission Strength"].default_value = em_str
    return mat


def _build_all_materials():
    gun_c, gun_orm, gun_n = _gen_gunmetal_alloy_2k()
    stl_c, stl_orm, stl_n = _gen_brushed_steel_1k()
    wht_c, wht_orm, wht_n = _gen_rebel_hull_1k((196.0, 198.0, 194.0), "bw_rebel_white", 307)
    tel_c, tel_orm, tel_n = _gen_rebel_hull_1k(( 64.0, 114.0, 120.0), "bw_rebel_teal",  331)
    red_c, red_orm, red_n = _gen_red_anodized_512()
    pla_c, pla_orm, pla_n = _gen_molded_plastic_512(( 28.0,  30.0,  34.0), "bw_dark_abs", 401, rough_mid=0.22)
    gry_c, gry_orm, gry_n = _gen_molded_plastic_512((124.0, 128.0, 134.0), "bw_grey_abs", 431, rough_mid=0.26)
    lth_c, lth_orm, lth_n = _gen_tan_leather_512()
    hud_p = _gen_bwing_hud_preview_512()

    mats = {
        # 0: Gunmetal Alloy (2K): metallic 0.58..0.72 -> 0.94 edges, rough 0.24..0.40 / 0.64 crevices
        "gunmetal":       _make_pbr_mat("BWing_Gunmetal_Alloy", gun_c, gun_orm, gun_n,
                                        normal_strength=1.08, coat_weight=0.0, coat_rough=0.20, spec_ior=0.56),
        # 1: Brushed Steel / Chrome (1K): metallic 0.92..0.96, roughness 0.14..0.28
        "steel":          _make_pbr_mat("BWing_Brushed_Steel", stl_c, stl_orm, stl_n,
                                        normal_strength=0.90, coat_weight=0.0, coat_rough=0.10, spec_ior=0.64),
        # 2: Weathered Rebel Off-White Hull Collar (1K): paint 0.14 -> 0.86 chips, Coat 0.42 / 0.18
        "rebel_hull":     _make_pbr_mat("BWing_Rebel_Hull", wht_c, wht_orm, wht_n,
                                        normal_strength=0.92, coat_weight=0.42, coat_rough=0.18, spec_ior=0.54),
        # 3: Weathered Rebel Muted Teal Exterior Collar (1K): paint 0.14 -> 0.86 chips, Coat 0.42 / 0.18
        "rebel_teal":     _make_pbr_mat("BWing_Rebel_Teal", tel_c, tel_orm, tel_n,
                                        normal_strength=0.92, coat_weight=0.42, coat_rough=0.18, spec_ior=0.54),
        # 4: Red Anodized Aluminum Hydraulic Sleeves (512): metallic 0.78, rough 0.22, Coat 0.35 / 0.14
        "red_anodized":   _make_pbr_mat("BWing_Red_Anodized", red_c, red_orm, red_n,
                                        normal_strength=0.80, coat_weight=0.35, coat_rough=0.14, spec_ior=0.62),
        # 5: True Dielectric Dark Molded ABS Plastic (512): metallic=0.0, rough 0.18..0.30, Spec 0.60, Coat 0.78/0.09
        "molded_plastic": _make_pbr_mat("BWing_Molded_Plastic", pla_c, pla_orm, pla_n,
                                        normal_strength=0.65, coat_weight=0.78, coat_rough=0.09, spec_ior=0.60),
        # 6: True Dielectric Medium-Grey Molded Polymer (throttle paddles / switch plates)
        "grey_polymer":   _make_pbr_mat("BWing_Grey_Polymer", gry_c, gry_orm, gry_n,
                                        normal_strength=0.58, coat_weight=0.62, coat_rough=0.12, spec_ior=0.58),
        # 7: Pebbled Warm Tan/Camel Ribbed Pilot Seat Leather (512): metallic=0.0, rough 0.56..0.68
        "tan_leather":    _make_pbr_mat("BWing_Tan_Leather", lth_c, lth_orm, lth_n,
                                        normal_strength=1.08, coat_weight=0.06, coat_rough=0.40, spec_ior=0.46),
        # 8: Corrugated Black Rubber Breathing Hoses & Grip Boots: metallic=0.0, rough=0.36, Coat=0.24
        "rubber_hose":    _make_solid_mat("BWing_Rubber_Hose", (0.018, 0.020, 0.022),
                                          rough=0.36, metal=0.0, coat_weight=0.24, coat_rough=0.22, spec_ior=0.54),
        # 9: Braided Yellow Wire Sheath (under-console looping cables!)
        "wire_yellow":    _make_solid_mat("BWing_Wire_Yellow", (0.82, 0.64, 0.06),
                                          rough=0.28, metal=0.0, coat_weight=0.50, coat_rough=0.14, spec_ior=0.56),
        # 10: Braided Crimson Red Wire Sheath
        "wire_red":       _make_solid_mat("BWing_Wire_Red", (0.58, 0.05, 0.04),
                                          rough=0.26, metal=0.0, coat_weight=0.52, coat_rough=0.12, spec_ior=0.56),
        # 11: Pale Grey Braided Conduit Hose (forward nose bay!)
        "wire_lightgrey": _make_solid_mat("BWing_Wire_LightGrey", (0.48, 0.51, 0.54),
                                          rough=0.42, metal=0.0, coat_weight=0.18, coat_rough=0.26, spec_ior=0.48),
        # 12: Deep Glossy Dark-Crimson Ruby Indicator Jewel Beads (11 header beads + 2 corner warning caps!)
        #     Tuned under AgX to render as authentic deep ruby glass with razor white specular glints (Ref 1!)
        "ruby_jewel":     _make_solid_mat("BWing_Ruby_Jewel", (0.20, 0.002, 0.003),
                                          rough=0.04, metal=0.0, emissive=(0.76, 0.006, 0.005), em_str=0.55,
                                          coat_weight=1.0, coat_rough=0.02, spec_ior=0.85),
        # 13..17: Rich Saturated Polished Acrylic Emissive Indicator Lenses & Cabin Strip Light
        "led_green":      _make_solid_mat("BWing_LED_Green", (0.04, 0.72, 0.12),
                                          rough=0.05, metal=0.0, emissive=(0.06, 0.96, 0.14), em_str=2.15,
                                          coat_weight=1.0, coat_rough=0.03, spec_ior=0.72),
        "led_amber":      _make_solid_mat("BWing_LED_Amber", (0.85, 0.42, 0.02),
                                          rough=0.05, metal=0.0, emissive=(1.0, 0.50, 0.02), em_str=2.25,
                                          coat_weight=1.0, coat_rough=0.03, spec_ior=0.72),
        "led_red":        _make_solid_mat("BWing_LED_Red", (0.82, 0.04, 0.02),
                                          rough=0.05, metal=0.0, emissive=(1.0, 0.06, 0.03), em_str=2.30,
                                          coat_weight=1.0, coat_rough=0.03, spec_ior=0.72),
        "led_blue":       _make_solid_mat("BWing_LED_Blue", (0.04, 0.28, 0.92),
                                          rough=0.05, metal=0.0, emissive=(0.08, 0.36, 1.0), em_str=2.35,
                                          coat_weight=1.0, coat_rough=0.03, spec_ior=0.72),
        "led_cabin":      _make_solid_mat("BWing_LED_CabinWhite", (0.92, 0.97, 1.0),
                                          rough=0.05, metal=0.0, emissive=(0.86, 0.95, 1.0), em_str=4.6,
                                          coat_weight=1.0, coat_rough=0.03, spec_ior=0.68),
    }

    # Strict Godot HUD material: BWing_cockpit-HUD
    hud_mat = bpy.data.materials.new(name="BWing_cockpit-HUD")
    hud_mat.use_nodes = True
    nt = hud_mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex_h = nt.nodes.new("ShaderNodeTexImage")
    tex_h.image = bpy.data.images.load(hud_p, check_existing=True)
    tex_h.image.colorspace_settings.name = "sRGB"
    tex_h.image.pack()
    bsdf.inputs["Roughness"].default_value = 0.20
    bsdf.inputs["Metallic"].default_value = 0.0
    _set_bsdf_input(bsdf, "Coat Weight", 0.08)
    _set_bsdf_input(bsdf, "Coat Roughness", 0.16)
    _set_bsdf_input(bsdf, "Specular IOR Level", 0.18)
    bsdf.inputs["Emission Strength"].default_value = 2.45
    nt.links.new(tex_h.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex_h.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["hud"] = hud_mat

    # Strict Godot Glass material: BWing_Canopy_Glass
    g_mat = bpy.data.materials.new(name="BWing_Canopy_Glass")
    g_mat.use_nodes = True
    g_bsdf = g_mat.node_tree.nodes.get("Principled BSDF")
    g_bsdf.inputs["Base Color"].default_value = (0.66, 0.80, 0.92, 1.0)
    g_bsdf.inputs["Roughness"].default_value = 0.03
    g_bsdf.inputs["Metallic"].default_value = 0.0
    _set_bsdf_input(g_bsdf, "Coat Weight", 1.0)
    _set_bsdf_input(g_bsdf, "Coat Roughness", 0.02)
    _set_bsdf_input(g_bsdf, "Specular IOR Level", 0.72)
    g_bsdf.inputs["Alpha"].default_value = 0.10
    g_mat.blend_method = "BLEND"
    mats["glass"] = g_mat
    return mats


def _opaque_mat_list(mats):
    return [
        mats["gunmetal"],        # 0
        mats["steel"],           # 1
        mats["rebel_hull"],      # 2
        mats["rebel_teal"],      # 3
        mats["red_anodized"],    # 4
        mats["molded_plastic"],  # 5
        mats["grey_polymer"],    # 6
        mats["tan_leather"],     # 7
        mats["rubber_hose"],     # 8
        mats["wire_yellow"],     # 9
        mats["wire_red"],        # 10
        mats["wire_lightgrey"],  # 11
        mats["ruby_jewel"],      # 12
        mats["led_green"],       # 13
        mats["led_amber"],       # 14
        mats["led_red"],         # 15
        mats["led_blue"],        # 16
        mats["led_cabin"],       # 17
    ]


# ==============================================================================
# 3. XHIGH BMESH SCULPTING HELPERS (>= 24-48 SEGS, BEVELED, KNURLED, GUARDED)
# ==============================================================================

def _new_mesh_obj(name, mat_list):
    me = bpy.data.meshes.new(name)
    obj = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(obj)
    for m in mat_list:
        obj.data.materials.append(m)
    return obj


def _finish_bm(bm, obj, smooth=True):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    for p in obj.data.polygons:
        p.use_smooth = smooth
    obj.data.update()


def _apply_box_uv(bm, scale=2.4, faces=None):
    uv_layer = bm.loops.layers.uv.verify()
    f_list = faces if faces is not None else bm.faces
    for f in f_list:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            co = lp.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * scale, co.y * scale
            elif ax >= ay and ax >= az:
                u, v = co.y * scale, co.z * scale
            else:
                u, v = co.x * scale, co.z * scale
            lp[uv_layer].uv = (u % 1.0, v % 1.0)


def _add_bevel_box(bm, origin, right, up, fwd, local_center, size,
                   bevel_w=0.003, bevel_segs=2, mat_idx=0, uv_scale=2.6):
    prev = set(bm.faces)
    c_w = origin + right * local_center[0] + fwd * local_center[1] + up * local_center[2]
    rot_m = Matrix((
        (right.x, fwd.x, up.x, c_w.x),
        (right.y, fwd.y, up.y, c_w.y),
        (right.z, fwd.z, up.z, c_w.z),
        (0.0,     0.0,   0.0,  1.0),
    ))
    sc_m = Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=rot_m @ sc_m)
    verts = res["verts"]
    edges = list({e for v in verts for e in v.link_edges})
    if bevel_w > 0.0:
        bmesh.ops.bevel(bm, geom=edges, offset=bevel_w, segments=bevel_segs,
                        profile=0.5, affect="EDGES", clamp_overlap=True)
    faces = [f for f in bm.faces if f not in prev]
    for f in faces:
        f.material_index = mat_idx
    _apply_box_uv(bm, scale=uv_scale, faces=faces)
    return faces


def _add_cylinder(bm, p0, p1, r0, r1=None, segs=24, cap=True, bevel_caps=0.0016,
                  mat_idx=0, uv_scale=2.8):
    if r1 is None:
        r1 = r0
    v0, v1 = Vector(p0), Vector(p1)
    axis = v1 - v0
    length = axis.length
    if length < 1e-6:
        return []
    z_ax = axis.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_ax.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    x_ax = ref.cross(z_ax).normalized()
    y_ax = z_ax.cross(x_ax).normalized()

    if cap and bevel_caps > 0.0 and length > bevel_caps * 3.0:
        bc = min(bevel_caps, r0 * 0.30, r1 * 0.30)
        rings_def = [(0.0, max(1e-4, r0 - bc)), (bc / length, r0),
                     (1.0 - bc / length, r1), (1.0, max(1e-4, r1 - bc))]
    else:
        rings_def = [(0.0, r0), (1.0, r1)]

    rverts = []
    for t, rad in rings_def:
        c = v0.lerp(v1, t)
        rverts.append([bm.verts.new(c + (x_ax * math.cos(2.0 * math.pi * i / segs) +
                                         y_ax * math.sin(2.0 * math.pi * i / segs)) * rad)
                       for i in range(segs)])
    faces = []
    for ri in range(len(rverts) - 1):
        rA, rB = rverts[ri], rverts[ri + 1]
        for i in range(segs):
            ni = (i + 1) % segs
            f = bm.faces.new((rA[i], rA[ni], rB[ni], rB[i]))
            f.material_index = mat_idx
            faces.append(f)
    if cap:
        f0 = bm.faces.new(list(reversed(rverts[0])))
        f1 = bm.faces.new(rverts[-1])
        f0.material_index = mat_idx
        f1.material_index = mat_idx
        faces.extend([f0, f1])
    _apply_box_uv(bm, scale=uv_scale, faces=faces)
    return faces


def _add_uv_sphere(bm, center, radius, u_segs=20, v_segs=12, scale_xyz=(1.0, 1.0, 1.0),
                   rot_mat=None, mat_idx=12):
    prev = set(bm.faces)
    m = Matrix.Translation(Vector(center))
    if rot_mat is not None:
        m = m @ rot_mat.to_4x4()
    m = m @ Matrix.Diagonal((scale_xyz[0], scale_xyz[1], scale_xyz[2], 1.0))
    bmesh.ops.create_uvsphere(bm, u_segments=u_segs, v_segments=v_segs, radius=radius, matrix=m)
    faces = [f for f in bm.faces if f not in prev]
    for f in faces:
        f.material_index = mat_idx
    _apply_box_uv(bm, scale=6.0, faces=faces)
    return faces


def _add_profiled_ring(bm, center, right, up, normal_out, prof_rz, segs=48,
                       rx_scale=1.0, rz_scale=1.0, mat_idx=0, uv_scale=3.2):
    c = Vector(center)
    rings = []
    for k in range(segs):
        a = 2.0 * math.pi * k / float(segs)
        ca, sa = math.cos(a), math.sin(a)
        row = []
        for rr, ax in prof_rz:
            p = c + right * (ca * rr * rx_scale) + up * (sa * rr * rz_scale) + normal_out * ax
            row.append(bm.verts.new(p))
        rings.append(row)
    faces = []
    np_l = len(prof_rz)
    for k in range(segs):
        nk = (k + 1) % segs
        for j in range(np_l):
            nj = (j + 1) % np_l
            f = bm.faces.new((rings[k][j], rings[nk][j], rings[nk][nj], rings[k][nj]))
            f.material_index = mat_idx
            faces.append(f)
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    _apply_box_uv(bm, scale=uv_scale, faces=faces)
    return faces


def _add_extruded_poly(bm, origin, right, up, normal_out, pts_2d, z_back, z_front,
                       bevel_w=0.0025, bevel_segs=2, mat_idx=0, uv_scale=3.0):
    prev = set(bm.faces)
    v_back = [bm.verts.new(origin + right * x + up * z + normal_out * z_back) for (x, z) in pts_2d]
    v_front = [bm.verts.new(origin + right * x + up * z + normal_out * z_front) for (x, z) in pts_2d]
    n = len(pts_2d)
    new_f = [bm.faces.new(list(reversed(v_back))), bm.faces.new(v_front)]
    for i in range(n):
        ni = (i + 1) % n
        new_f.append(bm.faces.new((v_back[i], v_back[ni], v_front[ni], v_front[i])))
    bmesh.ops.recalc_face_normals(bm, faces=new_f)
    if bevel_w > 0.0:
        edges = list({e for v in (v_back + v_front) for e in v.link_edges})
        bmesh.ops.bevel(bm, geom=edges, offset=bevel_w, segments=bevel_segs,
                        profile=0.5, affect="EDGES", clamp_overlap=True)
    faces = [f for f in bm.faces if f not in prev]
    for f in faces:
        f.material_index = mat_idx
    _apply_box_uv(bm, scale=uv_scale, faces=faces)
    return faces


def _add_rect_frame_bezel(bm, center, right, up, normal_out, w_out, h_out, w_in, h_in,
                          d_back, d_front, d_lip, mat_idx=0, uv_scale=3.2):
    c = Vector(center)
    hw_o, hh_o = w_out * 0.5, h_out * 0.5
    hw_i, hh_i = w_in * 0.5, h_in * 0.5
    hw_c, hh_c = hw_o - 0.0025, hh_o - 0.0025

    c_out = [(-hw_o, -hh_o), (hw_o, -hh_o), (hw_o, hh_o), (-hw_o, hh_o)]
    c_chm = [(-hw_c, -hh_c), (hw_c, -hh_c), (hw_c, hh_c), (-hw_c, hh_c)]
    c_in  = [(-hw_i, -hh_i), (hw_i, -hh_i), (hw_i, hh_i), (-hw_i, hh_i)]

    prof_loops = [
        [bm.verts.new(c + right * x + up * z + normal_out * d_back) for (x, z) in c_out],
        [bm.verts.new(c + right * x + up * z + normal_out * (d_front - 0.0025)) for (x, z) in c_out],
        [bm.verts.new(c + right * x + up * z + normal_out * d_front) for (x, z) in c_chm],
        [bm.verts.new(c + right * x + up * z + normal_out * d_front) for (x, z) in c_in],
        [bm.verts.new(c + right * x + up * z + normal_out * d_lip) for (x, z) in c_in],
        [bm.verts.new(c + right * x + up * z + normal_out * d_back) for (x, z) in c_in],
    ]
    faces = []
    np_l = len(prof_loops)
    for k in range(4):
        nk = (k + 1) % 4
        for j in range(np_l):
            nj = (j + 1) % np_l
            f = bm.faces.new((prof_loops[j][k], prof_loops[j][nk], prof_loops[nj][nk], prof_loops[nj][k]))
            f.material_index = mat_idx
            faces.append(f)
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    _apply_box_uv(bm, scale=uv_scale, faces=faces)
    return faces


def _add_swept_profile(bm, spine_pts, ref_normals, prof_2d, mat_idx=0, cap_ends=True, uv_scale=1.6):
    n_s = len(spine_pts)
    rings = []
    cum_len = [0.0]
    for i in range(n_s):
        p = Vector(spine_pts[i])
        if i > 0:
            cum_len.append(cum_len[-1] + (p - Vector(spine_pts[i - 1])).length)
        if i == 0:
            tan = (Vector(spine_pts[1]) - p).normalized()
        elif i == n_s - 1:
            tan = (p - Vector(spine_pts[-2])).normalized()
        else:
            tan = (Vector(spine_pts[i + 1]) - Vector(spine_pts[i - 1])).normalized()
        n_v = Vector(ref_normals[i])
        n_v = n_v - tan * n_v.dot(tan)
        if n_v.length < 1e-6:
            n_v = Vector((0.0, 0.0, 1.0))
        n_v.normalize()
        u_v = tan.cross(n_v).normalized()
        rings.append([bm.verts.new(p + u_v * pu + n_v * pv) for (pu, pv) in prof_2d])

    faces = []
    np_l = len(prof_2d)
    uv_layer = bm.loops.layers.uv.verify()
    for i in range(n_s - 1):
        rA, rB = rings[i], rings[i + 1]
        u0 = cum_len[i] * uv_scale
        u1 = cum_len[i + 1] * uv_scale
        for j in range(np_l):
            nj = (j + 1) % np_l
            v0 = (j / float(np_l)) * 0.45 + 0.10
            v1 = ((j + 1) / float(np_l)) * 0.45 + 0.10
            f = bm.faces.new((rA[j], rB[j], rB[nj], rA[nj]))
            f.material_index = mat_idx
            for lp, uv in zip(f.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                lp[uv_layer].uv = uv
            faces.append(f)
    if cap_ends:
        f0 = bm.faces.new(list(reversed(rings[0])))
        f1 = bm.faces.new(rings[-1])
        f0.material_index = mat_idx
        f1.material_index = mat_idx
        for fc in (f0, f1):
            for lp in fc.loops:
                lp[uv_layer].uv = (0.25, 0.25)
        faces.extend([f0, f1])
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    return faces


def _eval_bezier(p0, p1, p2, p3, t):
    u = 1.0 - t
    return (u ** 3) * p0 + 3.0 * (u ** 2) * t * p1 + 3.0 * u * (t ** 2) * p2 + (t ** 3) * p3


def _eval_bezier_tan(p0, p1, p2, p3, t):
    u = 1.0 - t
    return 3.0 * (u ** 2) * (p1 - p0) + 6.0 * u * t * (p2 - p1) + 3.0 * (t ** 2) * (p3 - p2)


def _add_tube_curve(bm, p0, p1, p2, p3, r_base=0.006, r_amp=0.0, ribs=0,
                    steps=20, segs=12, r_end=None, mat_idx=8):
    v0, v1, v2, v3 = Vector(p0), Vector(p1), Vector(p2), Vector(p3)
    if r_end is None:
        r_end = r_base
    t0 = _eval_bezier_tan(v0, v1, v2, v3, 0.0).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(t0.z) < 0.88 else Vector((1.0, 0.0, 0.0))
    n_v = (ref - t0 * ref.dot(t0)).normalized()
    rings = []
    for si in range(steps + 1):
        s = si / float(steps)
        c = _eval_bezier(v0, v1, v2, v3, s)
        t = _eval_bezier_tan(v0, v1, v2, v3, s).normalized()
        n_v = n_v - t * n_v.dot(t)
        if n_v.length < 1e-6:
            n_v = Vector((1.0, 0.0, 0.0))
        n_v.normalize()
        b_v = t.cross(n_v).normalized()
        ef = min(1.0, min(s * 10.0, (1.0 - s) * 10.0))
        r_cur = r_base + (r_end - r_base) * s
        rad = r_cur + (r_amp * ef * math.sin(2.0 * math.pi * ribs * s) if ribs > 0 else 0.0)
        rings.append([bm.verts.new(c + (n_v * math.cos(2.0 * math.pi * k / segs) +
                                        b_v * math.sin(2.0 * math.pi * k / segs)) * rad)
                      for k in range(segs)])
    faces = []
    for si in range(steps):
        rA, rB = rings[si], rings[si + 1]
        for k in range(segs):
            nk = (k + 1) % segs
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = mat_idx
            faces.append(f)
    f0 = bm.faces.new(list(reversed(rings[0])))
    f1 = bm.faces.new(rings[-1])
    f0.material_index = mat_idx
    f1.material_index = mat_idx
    faces.extend([f0, f1])
    _apply_box_uv(bm, scale=4.0, faces=faces)
    return faces


def _add_hex_bolt(bm, pos, normal, r=0.0024, h=0.0018, mat_idx=1):
    c = Vector(pos)
    n = Vector(normal).normalized()
    _add_cylinder(bm, c - n * 0.0005, c + n * 0.0005, r * 1.32, r * 1.18,
                  segs=6, bevel_caps=0.0, mat_idx=mat_idx)
    _add_cylinder(bm, c + n * 0.0004, c + n * h, r, r * 0.85,
                  segs=6, bevel_caps=0.0, mat_idx=mat_idx)


def _add_knurled_dial(bm, center, normal, r=0.009, h=0.013, flutes=10, mat_metal=1, mat_cap=5):
    c = Vector(center)
    n = Vector(normal).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = ref.cross(n).normalized()
    v = n.cross(u).normalized()

    base_segs = 18 if r >= 0.008 else 14
    _add_cylinder(bm, c - n * 0.002, c + n * (h * 0.24), r * 1.16, r * 1.05,
                  segs=base_segs, bevel_caps=0.0, mat_idx=mat_metal)

    n_pts = flutes * 2
    r_lo, r_hi = r * 0.86, r
    z0, z1 = h * 0.22, h * 0.84
    ring0, ring1 = [], []
    for k in range(n_pts):
        a = 2.0 * math.pi * k / n_pts
        rr = r_hi if (k % 2 == 0) else r_lo
        rdir = u * math.cos(a) + v * math.sin(a)
        ring0.append(bm.verts.new(c + rdir * rr + n * z0))
        ring1.append(bm.verts.new(c + rdir * rr + n * z1))
    faces = []
    for k in range(n_pts):
        nk = (k + 1) % n_pts
        f = bm.faces.new((ring0[k], ring0[nk], ring1[nk], ring1[k]))
        f.material_index = mat_metal
        faces.append(f)
    f_bot = bm.faces.new(list(reversed(ring0)))
    f_top = bm.faces.new(ring1)
    f_bot.material_index = mat_metal
    f_top.material_index = mat_metal
    faces.extend([f_bot, f_top])
    _apply_box_uv(bm, scale=5.0, faces=faces)

    _add_cylinder(bm, c + n * (h * 0.82), c + n * h, r * 0.86, r * 0.72,
                  segs=base_segs, bevel_caps=0.0, mat_idx=mat_cap)
    _add_bevel_box(bm, c + n * (h + 0.0005), u, v, n,
                   (r * 0.20, 0.0, 0.0), (r * 0.56, 0.0018, r * 0.20),
                   bevel_w=0.0, bevel_segs=1, mat_idx=mat_metal)


def _add_toggle_switch(bm, pos, right, up, normal_out, tilt_up=True, guarded=False,
                       mat_metal=1, mat_guard=5, scale=1.0):
    tc = Vector(pos)
    n = normal_out.normalized()
    _add_cylinder(bm, tc - n * (0.002 * scale), tc + n * (0.003 * scale),
                  0.0044 * scale, 0.0038 * scale, segs=6, bevel_caps=0.0, mat_idx=mat_metal)
    _add_cylinder(bm, tc + n * (0.0028 * scale), tc + n * (0.0048 * scale),
                  0.0030 * scale, 0.0024 * scale, segs=12, bevel_caps=0.0, mat_idx=mat_metal)
    sgn = 1.0 if tilt_up else -1.0
    tip = tc + n * (0.0135 * scale) + up * (sgn * 0.0042 * scale)
    _add_cylinder(bm, tc + n * (0.0042 * scale), tip,
                  0.0014 * scale, 0.0024 * scale, segs=10, bevel_caps=0.0004 * scale, mat_idx=mat_metal)
    if guarded:
        for sx in (-1.0, 1.0):
            _add_bevel_box(bm, tc, right, up, -n,
                           (sx * 0.0056 * scale, -0.006 * scale, 0.0),
                           (0.0018 * scale, 0.012 * scale, 0.012 * scale),
                           bevel_w=0.0004 * scale, bevel_segs=1, mat_idx=mat_guard)


# ==============================================================================
# 4. ASYMMETRIC CLUSTERED REBEL INSTRUMENT CONSOLE (BWing_Instrument_Cluster)
#    All 6 Pods + 11 Ruby Header Beads + Lower Skirt + Twin Left Throttles
#    + Twin Right Red/Chrome Hydraulic Gyro Struts + Draped Colored Wires
# ==============================================================================

def _build_instrument_cluster(mats):
    obj = _new_mesh_obj("BWing_Instrument_Cluster", _opaque_mat_list(mats))
    bm = bmesh.new()
    hud_specs = {}

    # ------------------------------------------------------------------
    # A. CENTER HOODED OLIVE-GREEN TARGETING COMPUTER + 11-RED-BEAD HEADER BAR
    #    Positioned at y = 0.548 for heroic Ref 1 scale, strictly below -7.4 deg V!
    # ------------------------------------------------------------------
    c_r, c_u, c_f, c_n = _panel_basis(yaw_deg=0.0, tilt_deg=10.5, roll_deg=0.0)
    crt_c = Vector((0.0, 0.550, -0.194))

    # Main beveled dark-gunmetal trapezoidal instrument chassis (front face recessed to +0.002!)
    hood_pts = [
        (-0.116, -0.148), ( 0.116, -0.148),
        ( 0.106,  0.056), ( 0.094,  0.070),
        (-0.094,  0.070), (-0.106,  0.056),
    ]
    _add_extruded_poly(bm, crt_c, c_r, c_u, c_n, hood_pts, -0.088, 0.002,
                       bevel_w=0.0040, bevel_segs=2, mat_idx=0, uv_scale=2.8)

    # Side armored ribs flanking the center hood
    for sgn in (-1.0, 1.0):
        _add_bevel_box(bm, crt_c, c_r, c_u, c_f, (sgn * 0.113, 0.040, -0.042),
                       (0.012, 0.084, 0.204), bevel_w=0.0025, bevel_segs=2, mat_idx=0)
        _add_bevel_box(bm, crt_c, c_r, c_u, c_f, (sgn * 0.118, 0.042, -0.010),
                       (0.006, 0.052, 0.078), bevel_w=0.0014, bevel_segs=1, mat_idx=1)

    # Signature Horizontal Header Bar holding 11 Deep Glossy Crimson Ruby Jewel Beads!
    hb_c = crt_c + c_u * 0.078 + c_n * 0.012
    _add_bevel_box(bm, hb_c, c_r, c_u, c_f, (0.0, 0.024, 0.0),
                   (0.206, 0.054, 0.025), bevel_w=0.0032, bevel_segs=2, mat_idx=0)
    _add_bevel_box(bm, hb_c, c_r, c_u, c_f, (0.0, 0.004, 0.0115),
                   (0.194, 0.016, 0.0045), bevel_w=0.001, bevel_segs=1, mat_idx=1)
    _add_bevel_box(bm, hb_c, c_r, c_u, c_f, (0.0, 0.004, -0.0115),
                   (0.194, 0.016, 0.0045), bevel_w=0.001, bevel_segs=1, mat_idx=1)
    _add_bevel_box(bm, hb_c, c_r, c_u, c_f, (0.0, 0.008, 0.0),
                   (0.184, 0.008, 0.018), bevel_w=0.001, bevel_segs=1, mat_idx=5)

    for sgn in (-1.0, 1.0):
        _add_bevel_box(bm, hb_c, c_r, c_u, c_f, (sgn * 0.105, 0.016, 0.0),
                       (0.014, 0.042, 0.028), bevel_w=0.0024, bevel_segs=2, mat_idx=1)
        _add_hex_bolt(bm, hb_c + c_r * (sgn * 0.105) + c_n * 0.008, c_n, r=0.0024, h=0.0018, mat_idx=1)

    # 11 individually sculpted glossy ruby-red spherical jewel beads inside recessed brushed-steel sockets!
    for bi in range(11):
        bx = -0.080 + bi * 0.016
        bp = hb_c + c_r * bx + c_n * 0.004
        _add_profiled_ring(bm, bp, c_r, c_u, c_n, [
            (0.0076, -0.003), (0.0078, 0.0035), (0.0066, 0.0045), (0.0056, 0.0020), (0.0056, -0.003),
        ], segs=14, mat_idx=1)
        _add_uv_sphere(bm, bp + c_n * 0.0045, radius=0.0064, u_segs=16, v_segs=10,
                       scale_xyz=(1.0, 0.92, 1.0), mat_idx=12)

    # 2 Larger Corner Glossy Crimson Warning Dome Caps on upper corners of CRT bezel (Ref 1!)
    for sgn in (-1.0, 1.0):
        wc = crt_c + c_r * (sgn * 0.094) + c_u * 0.056 + c_n * 0.009
        _add_profiled_ring(bm, wc, c_r, c_u, c_n, [
            (0.0105, -0.004), (0.0108, 0.0045), (0.0092, 0.0060), (0.0078, 0.0032), (0.0078, -0.004),
        ], segs=20, mat_idx=1)
        _add_uv_sphere(bm, wc + c_n * 0.0048, radius=0.0084, u_segs=18, v_segs=10,
                       scale_xyz=(1.0, 0.85, 1.0), mat_idx=12)

    # Recessed Hooded Rectangular CRT Bezel (BW_CENTER_CRT - front of CRT quad at +0.0085, 100% UNOCCLUDED!)
    crt_sc = crt_c + c_u * (-0.002)
    _add_rect_frame_bezel(bm, crt_sc, c_r, c_u, c_n,
                          w_out=0.196, h_out=0.120, w_in=0.174, h_in=0.102,
                          d_back=-0.006, d_front=0.019, d_lip=0.008, mat_idx=0)
    _add_rect_frame_bezel(bm, crt_sc, c_r, c_u, c_n,
                          w_out=0.176, h_out=0.104, w_in=0.168, h_in=0.096,
                          d_back=0.000, d_front=0.014, d_lip=0.007, mat_idx=5)
    # Recessed dark backing plate strictly behind CRT HUD quad (front at +0.0065)
    _add_bevel_box(bm, crt_sc, c_r, c_u, c_f, (0.0, -0.0045, 0.0),
                   (0.170, 0.004, 0.098), bevel_w=0.0, bevel_segs=1, mat_idx=5)
    hud_specs["BW_CENTER_CRT"] = ("quad", crt_sc + c_n * 0.0090, c_r, c_u, c_n, 0.167, 0.097)

    # Lower Metallic Switch Skirt below Center CRT (EXACT Ref 1 controls - 100% UNCLIPPED!)
    sk_c = crt_c + c_u * (-0.106) + c_n * 0.004
    # Left dark molded ABS rotary selector recess
    _add_bevel_box(bm, sk_c, c_r, c_u, c_f, (-0.062, -0.004, 0.0),
                   (0.064, 0.012, 0.056), bevel_w=0.0024, bevel_segs=2, mat_idx=5)
    rk_c = sk_c + c_r * (-0.072) + c_n * 0.010
    _add_profiled_ring(bm, rk_c, c_r, c_u, c_n, [
        (0.0185, -0.002), (0.0190, 0.003), (0.0165, 0.004), (0.0145, 0.001), (0.0145, -0.002),
    ], segs=24, mat_idx=0)
    _add_cylinder(bm, rk_c, rk_c + c_n * 0.011, 0.0135, 0.0120, segs=24, bevel_caps=0.0015, mat_idx=5)
    rk_rot = Matrix.Rotation(math.radians(38.0), 3, c_n)
    rk_r = (rk_rot @ c_r).normalized()
    rk_u = (rk_rot @ c_u).normalized()
    _add_bevel_box(bm, rk_c + c_n * 0.012, rk_r, rk_u, c_f, (0.0, 0.0, 0.0),
                   (0.025, 0.010, 0.0058), bevel_w=0.0012, bevel_segs=1, mat_idx=6)
    # 2 tiny vertical indicator LEDs right of rotary knob (amber top, red bottom)
    for lz, lmat in ((0.010, 14), (-0.006, 15)):
        lp = sk_c + c_r * (-0.040) + c_u * lz + c_n * 0.010
        _add_cylinder(bm, lp - c_n * 0.001, lp + c_n * 0.003, 0.0032, 0.0028, segs=12, mat_idx=1)
        _add_uv_sphere(bm, lp + c_n * 0.0028, 0.0024, u_segs=12, v_segs=8, mat_idx=lmat)

    # Center green square switch + vertical brushed-steel trim slider channel (Ref 1!)
    _add_bevel_box(bm, sk_c, c_r, c_u, c_f, (-0.014, -0.004, -0.004),
                   (0.020, 0.012, 0.032), bevel_w=0.0016, bevel_segs=1, mat_idx=5)
    _add_bevel_box(bm, sk_c, c_r, c_u, c_f, (-0.014, -0.011, -0.004),
                   (0.013, 0.006, 0.022), bevel_w=0.0012, bevel_segs=1, mat_idx=13)
    _add_bevel_box(bm, sk_c, c_r, c_u, c_f, (0.010, -0.004, -0.004),
                   (0.018, 0.012, 0.036), bevel_w=0.0016, bevel_segs=1, mat_idx=1)
    _add_bevel_box(bm, sk_c, c_r, c_u, c_f, (0.010, -0.007, -0.004),
                   (0.006, 0.010, 0.028), bevel_w=0.0005, bevel_segs=1, mat_idx=5)
    _add_bevel_box(bm, sk_c, c_r, c_u, c_f, (0.010, -0.012, 0.003),
                   (0.010, 0.006, 0.008), bevel_w=0.001, bevel_segs=1, mat_idx=6)

    # Right 3 Glowing Square Pushbuttons (AMBER / GREEN / GREEN) in brushed-steel bezel (Ref 1!)
    _add_bevel_box(bm, sk_c, c_r, c_u, c_f, (0.068, -0.004, -0.004),
                   (0.068, 0.013, 0.034), bevel_w=0.0020, bevel_segs=2, mat_idx=1)
    _add_bevel_box(bm, sk_c, c_r, c_u, c_f, (0.068, -0.008, -0.004),
                   (0.060, 0.008, 0.026), bevel_w=0.0010, bevel_segs=1, mat_idx=5)
    for bx, bmat in ((0.048, 14), (0.068, 13), (0.088, 13)):
        _add_bevel_box(bm, sk_c, c_r, c_u, c_f, (bx, -0.013, -0.004),
                       (0.0155, 0.008, 0.019), bevel_w=0.0016, bevel_segs=1, mat_idx=bmat)
    # Tiny Rebel inverted-triangle stencil plate above the 3 right square keys
    _add_bevel_box(bm, sk_c, c_r, c_u, c_f, (0.062, -0.005, 0.024),
                   (0.014, 0.004, 0.010), bevel_w=0.0006, bevel_segs=1, mat_idx=6)

    for sx in (-0.104, 0.104):
        for sz in (-0.078, -0.136):
            _add_hex_bolt(bm, crt_c + c_r * sx + c_u * sz + c_n * 0.003, c_n, r=0.0022, h=0.0016, mat_idx=1)

    # ------------------------------------------------------------------
    # B. UPPER-LEFT CIRCULAR GREEN RADAR DRUM (BW_RADAR_ROUND)
    #    Elevated 48-seg brushed-steel/gunmetal drum rising proudly above 11-bead bar!
    #    Top strictly below -7.4 deg V (0 combat window violations!)
    # ------------------------------------------------------------------
    rd_r, rd_u, rd_f, rd_n = _panel_basis(yaw_deg=-9.5, tilt_deg=7.5, roll_deg=0.0)
    rd_c = Vector((-0.158, 0.542, -0.132))
    _add_profiled_ring(bm, rd_c, rd_r, rd_u, rd_n, [
        (0.048, -0.046), (0.0495, -0.040), (0.0495, -0.008), (0.048, -0.004),
        (0.049,  0.002), (0.048,  0.013), (0.0445, 0.0165), (0.0410, 0.0145),
        (0.0400, 0.004), (0.0400, -0.040),
    ], segs=48, mat_idx=1, uv_scale=3.4)
    _add_cylinder(bm, rd_c - rd_n * 0.044, rd_c - rd_n * 0.010, 0.0505, 0.0502,
                  segs=48, cap=True, bevel_caps=0.002, mat_idx=0)
    for fi in range(2):
        fo = -0.018 - fi * 0.014
        _add_cylinder(bm, rd_c + rd_n * (fo - 0.003), rd_c + rd_n * (fo + 0.003),
                      0.0522, 0.0522, segs=36, cap=True, bevel_caps=0.001, mat_idx=0)
    _add_profiled_ring(bm, rd_c, rd_r, rd_u, rd_n, [
        (0.0415, 0.002), (0.0415, 0.0125), (0.0394, 0.0125), (0.0392, 0.004), (0.0392, 0.002),
    ], segs=36, mat_idx=5)
    for k in range(6):
        ang = math.radians(30.0 + k * 60.0)
        bp = rd_c + (rd_r * math.cos(ang) + rd_u * math.sin(ang)) * 0.0462 + rd_n * 0.0145
        _add_hex_bolt(bm, bp, rd_n, r=0.0017, h=0.0014, mat_idx=1)
    # Horizontal chrome mounting strut bridging radar drum directly into 11-bead header bar (Ref 1!)
    _add_cylinder(bm, rd_c + rd_r * 0.044 - rd_n * 0.004, hb_c - c_r * 0.100 - c_n * 0.002,
                  0.0066, 0.0066, segs=16, bevel_caps=0.001, mat_idx=1)
    _add_cylinder(bm, rd_c + rd_r * 0.040 - rd_n * 0.004, rd_c + rd_r * 0.054 - rd_n * 0.004,
                  0.0092, 0.0092, segs=16, bevel_caps=0.001, mat_idx=0)
    hud_specs["BW_RADAR_ROUND"] = ("disc", rd_c + rd_n * 0.0065, rd_r, rd_u, rd_n, 0.079, 0.079)

    # ------------------------------------------------------------------
    # C. LOWER-LEFT VERTICAL SPEED & POWER COLUMN (BW_SPEED_COL)
    # ------------------------------------------------------------------
    sp_r, sp_u, sp_f, sp_n = _panel_basis(yaw_deg=-9.0, tilt_deg=10.5, roll_deg=0.0)
    sp_c = Vector((-0.158, 0.536, -0.248))
    _add_bevel_box(bm, sp_c, sp_r, sp_u, sp_f, (0.0, 0.036, 0.0),
                   (0.086, 0.070, 0.122), bevel_w=0.0036, bevel_segs=2, mat_idx=0)
    _add_rect_frame_bezel(bm, sp_c, sp_r, sp_u, sp_n,
                          w_out=0.086, h_out=0.122, w_in=0.072, h_in=0.108,
                          d_back=-0.004, d_front=0.011, d_lip=0.003, mat_idx=1)
    _add_bevel_box(bm, sp_c, sp_r, sp_u, sp_f, (0.0, 0.001, 0.0),
                   (0.074, 0.006, 0.110), bevel_w=0.0, bevel_segs=1, mat_idx=5)
    for sx in (-0.038, 0.038):
        for sz in (-0.056, 0.056):
            _add_hex_bolt(bm, sp_c + sp_r * sx + sp_u * sz + sp_n * 0.011, sp_n, r=0.0017, h=0.0014, mat_idx=1)
    _add_cylinder(bm, sp_c + sp_u * 0.058 - sp_n * 0.022, rd_c - rd_u * 0.046 - rd_n * 0.020,
                  0.0105, 0.0105, segs=16, mat_idx=0)
    hud_specs["BW_SPEED_COL"] = ("quad", sp_c + sp_n * 0.0055, sp_r, sp_u, sp_n, 0.071, 0.107)

    # ------------------------------------------------------------------
    # D. UPPER-RIGHT RECTANGULAR BRUSHED-STEEL ARMAMENT HEADER (BW_TOP_RIGHT)
    # ------------------------------------------------------------------
    tr_r, tr_u, tr_f, tr_n = _panel_basis(yaw_deg=8.0, tilt_deg=10.0, roll_deg=-3.5)
    tr_c = Vector((0.184, 0.538, -0.144))
    _add_bevel_box(bm, tr_c, tr_r, tr_u, tr_f, (0.0, 0.030, 0.0),
                   (0.150, 0.056, 0.072), bevel_w=0.0032, bevel_segs=2, mat_idx=0)
    _add_rect_frame_bezel(bm, tr_c, tr_r, tr_u, tr_n,
                          w_out=0.150, h_out=0.072, w_in=0.138, h_in=0.060,
                          d_back=-0.006, d_front=0.012, d_lip=0.003, mat_idx=1)
    _add_bevel_box(bm, tr_c, tr_r, tr_u, tr_f, (0.0, 0.001, 0.0),
                   (0.140, 0.008, 0.062), bevel_w=0.0, bevel_segs=1, mat_idx=5)

    tr_hud_c = tr_c + tr_r * (-0.023) + tr_n * 0.0052
    hud_specs["BW_TOP_RIGHT"] = ("quad", tr_hud_c, tr_r, tr_u, tr_n, 0.088, 0.056)

    for di in range(3):
        lx = -0.052 + di * 0.0285
        for lz in (0.0135, -0.0135):
            dc = tr_c + tr_r * lx + tr_u * lz + tr_n * 0.0055
            _add_profiled_ring(bm, dc, tr_r, tr_u, tr_n, [
                (0.0128, -0.001), (0.0128, 0.0036), (0.0114, 0.0044), (0.0102, 0.0022), (0.0102, -0.001),
            ], segs=18, mat_idx=1)

    for ti, lx in enumerate((0.036, 0.056)):
        tp = tr_c + tr_r * lx + tr_u * 0.014 + tr_n * 0.005
        _add_toggle_switch(bm, tp, tr_r, tr_u, tr_n, tilt_up=(ti == 0), guarded=False,
                           mat_metal=1, mat_guard=5, scale=0.92)
    for lx in (0.036, 0.056):
        gp = tr_c + tr_r * lx + tr_u * (-0.014) + tr_n * 0.005
        _add_profiled_ring(bm, gp, tr_r, tr_u, tr_n, [
            (0.0086, -0.001), (0.0086, 0.0038), (0.0074, 0.0046), (0.0064, 0.0020), (0.0064, -0.001),
        ], segs=16, mat_idx=1)
        _add_uv_sphere(bm, gp + tr_n * 0.0036, radius=0.0068, u_segs=14, v_segs=8,
                       scale_xyz=(1.0, 0.78, 1.0), mat_idx=13)

    _add_bevel_box(bm, tr_c, tr_r, tr_u, tr_f, (-0.074, 0.026, -0.004),
                   (0.028, 0.044, 0.042), bevel_w=0.002, bevel_segs=1, mat_idx=0)
    for sx in (-0.070, 0.070):
        for sz in (-0.031, 0.031):
            _add_hex_bolt(bm, tr_c + tr_r * sx + tr_u * sz + tr_n * 0.012, tr_n, r=0.0017, h=0.0013, mat_idx=1)

    # ------------------------------------------------------------------
    # E. LOWER-RIGHT SQUARE SHIP-STATUS HOLOGRAM POD (BW_SHIP_HOLO)
    # ------------------------------------------------------------------
    sh_r, sh_u, sh_f, sh_n = _panel_basis(yaw_deg=8.5, tilt_deg=10.5, roll_deg=-2.0)
    sh_c = Vector((0.162, 0.536, -0.234))
    _add_bevel_box(bm, sh_c, sh_r, sh_u, sh_f, (0.0, 0.032, 0.0),
                   (0.092, 0.062, 0.092), bevel_w=0.0034, bevel_segs=2, mat_idx=0)
    _add_rect_frame_bezel(bm, sh_c, sh_r, sh_u, sh_n,
                          w_out=0.092, h_out=0.092, w_in=0.076, h_in=0.076,
                          d_back=-0.004, d_front=0.012, d_lip=0.003, mat_idx=1)
    _add_bevel_box(bm, sh_c, sh_r, sh_u, sh_f, (0.0, 0.001, 0.0),
                   (0.078, 0.006, 0.078), bevel_w=0.0, bevel_segs=1, mat_idx=5)
    hud_specs["BW_SHIP_HOLO"] = ("quad", sh_c + sh_n * 0.0052, sh_r, sh_u, sh_n, 0.074, 0.074)

    for lz in (0.026, -0.026):
        lp = sh_c + sh_r * 0.028 + sh_u * lz + sh_n * 0.0075
        _add_profiled_ring(bm, lp, sh_r, sh_u, sh_n, [
            (0.0074, -0.002), (0.0074, 0.0032), (0.0062, 0.0040), (0.0054, 0.0020), (0.0054, -0.002),
        ], segs=16, mat_idx=1)
        _add_uv_sphere(bm, lp + sh_n * 0.0030, radius=0.0058, u_segs=14, v_segs=8,
                       scale_xyz=(1.0, 0.72, 1.0), mat_idx=13)

    # ------------------------------------------------------------------
    # F. FAR-RIGHT CIRCULAR AUXILIARY CROSSHAIR DIAL (BW_AUX_ROUND)
    # ------------------------------------------------------------------
    ax_r, ax_u, ax_f, ax_n = _panel_basis(yaw_deg=11.5, tilt_deg=10.5, roll_deg=0.0)
    ax_c = Vector((0.237, 0.530, -0.218))
    _add_profiled_ring(bm, ax_c, ax_r, ax_u, ax_n, [
        (0.0315, -0.040), (0.0325, -0.034), (0.0325, 0.002), (0.0315, 0.011),
        (0.0285,  0.013), (0.0258,  0.011), (0.0252, 0.003), (0.0252, -0.034),
    ], segs=40, mat_idx=1, uv_scale=3.8)
    _add_cylinder(bm, ax_c - ax_n * 0.038, ax_c - ax_n * 0.008, 0.0332, 0.0330,
                  segs=36, cap=True, bevel_caps=0.0018, mat_idx=0)
    _add_bevel_box(bm, (sh_c + ax_c) * 0.5, sh_r, sh_u, sh_f, (0.0, 0.022, 0.004),
                   (0.032, 0.032, 0.034), bevel_w=0.002, bevel_segs=1, mat_idx=0)
    hud_specs["BW_AUX_ROUND"] = ("disc", ax_c + ax_n * 0.0058, ax_r, ax_u, ax_n, 0.050, 0.050)

    # ------------------------------------------------------------------
    # G. CONSOLE STRUCTURAL PEDESTAL (STRICTLY BEHIND SKIRT & INSIDE HULL!),
    #    TWIN LEFT THROTTLE PADDLES & TWIN RIGHT RED/CHROME HYDRAULIC STRUTS
    # ------------------------------------------------------------------
    # Strictly behind lower switch skirt (y >= 0.585) and well above curved nose belly (z >= -0.495!)
    _add_bevel_box(bm, Vector((0.0, 0.635, -0.398)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                   (0.0, 0.0, 0.0), (0.285, 0.105, 0.115), bevel_w=0.007, bevel_segs=2, mat_idx=0)
    _add_bevel_box(bm, Vector((0.0, 0.590, -0.478)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                   (0.0, 0.0, 0.0), (0.195, 0.110, 0.075), bevel_w=0.006, bevel_segs=2, mat_idx=0)

    # Left stepped shoulder avionics pod tucked cleanly beside BW_SPEED_COL (Ref 1!)
    lsh_c = Vector((-0.258, 0.504, -0.296))
    lsh_r, lsh_u, lsh_f, lsh_n = _panel_basis(yaw_deg=-18.0, tilt_deg=22.0, roll_deg=0.0)
    _add_bevel_box(bm, lsh_c, lsh_r, lsh_u, lsh_f, (0.0, 0.024, 0.0),
                   (0.118, 0.082, 0.052), bevel_w=0.0038, bevel_segs=2, mat_idx=0)
    for ri in range(4):
        _add_bevel_box(bm, lsh_c, lsh_r, lsh_u, lsh_f, (-0.008, 0.004 + ri * 0.015, 0.027),
                       (0.082, 0.008, 0.006), bevel_w=0.0010, bevel_segs=1, mat_idx=5)
    _add_bevel_box(bm, lsh_c, lsh_r, lsh_u, lsh_f, (-0.014, -0.018, 0.003),
                   (0.019, 0.008, 0.017), bevel_w=0.0012, bevel_segs=1, mat_idx=14)
    _add_bevel_box(bm, lsh_c, lsh_r, lsh_u, lsh_f, ( 0.014, -0.018, 0.003),
                   (0.019, 0.008, 0.017), bevel_w=0.0012, bevel_segs=1, mat_idx=13)
    _add_toggle_switch(bm, lsh_c + lsh_r * (-0.010) + lsh_u * 0.030 + lsh_f * 0.006,
                       lsh_r, -lsh_f, lsh_u, tilt_up=True, guarded=False, mat_metal=1, scale=0.96)

    # TWIN SCULPTED MATTE-GREY LEFT THROTTLE PADDLES ON CHROME/RED HYDRAULIC PISTONS (EXACT REF 1!)
    th_paddles = [
        (Vector((-0.346, 0.442, -0.278)), Vector((-0.242, 0.496, -0.320)), 0.126, 0.044, False),
        (Vector((-0.264, 0.468, -0.302)), Vector((-0.192, 0.520, -0.340)), 0.118, 0.046, True),
    ]
    for p_grip, p_base, gw, gd, has_red_plate in th_paddles:
        _add_cylinder(bm, p_base, p_grip - Vector((0.0, 0.0, 0.014)), 0.0095, 0.0085,
                      segs=20, bevel_caps=0.0015, mat_idx=1)
        mid_p = p_base.lerp(p_grip - Vector((0.0, 0.0, 0.014)), 0.58)
        _add_cylinder(bm, p_base, mid_p, 0.0145, 0.0140, segs=20, bevel_caps=0.002, mat_idx=4)
        gr_r, gr_u, gr_f, _ = _panel_basis(yaw_deg=-10.0, tilt_deg=4.0, roll_deg=-3.0)
        _add_bevel_box(bm, p_grip, gr_r, gr_u, gr_f, (0.0, 0.0, 0.0),
                       (gw, gd, 0.017), bevel_w=0.0068, bevel_segs=2, mat_idx=6)
        _add_bevel_box(bm, p_grip, gr_r, gr_u, gr_f, (0.0, 0.0, -0.007),
                       (gw * 0.86, gd * 0.78, 0.007), bevel_w=0.002, bevel_segs=1, mat_idx=5)
        if has_red_plate:
            _add_bevel_box(bm, p_grip, gr_r, gr_u, gr_f, (0.004, 0.004, -0.012),
                           (gw * 0.74, gd * 0.72, 0.008), bevel_w=0.0022, bevel_segs=1, mat_idx=4)

    # Lower-left sweeping chrome & red-anodized hydraulic linkage rod entering bottom-left corner (Ref 1!)
    _add_cylinder(bm, Vector((-0.240, 0.480, -0.332)), Vector((-0.390, 0.325, -0.395)),
                  0.013, 0.013, segs=24, bevel_caps=0.002, mat_idx=1)
    _add_cylinder(bm, Vector((-0.240, 0.480, -0.332)), Vector((-0.308, 0.412, -0.360)),
                  0.0195, 0.0195, segs=24, bevel_caps=0.0025, mat_idx=4)
    _add_cylinder(bm, Vector((-0.302, 0.418, -0.358)), Vector((-0.316, 0.404, -0.364)),
                  0.0225, 0.0225, segs=24, bevel_caps=0.002, mat_idx=0)
    _add_cylinder(bm, Vector((-0.198, 0.492, -0.348)), Vector((-0.345, 0.338, -0.408)),
                  0.011, 0.011, segs=20, bevel_caps=0.0018, mat_idx=0)

    # TWIN LOWER-RIGHT RED-ANODIZED & BRUSHED-CHROME HYDRAULIC GYRO STRUTS (EXACT REF 1!)
    # Anchored cleanly into a machined gunmetal universal clevis bracket strictly BELOW BW_SHIP_HOLO!
    s1_anchor = Vector((0.218, 0.580, -0.302))
    s1_a = Vector((0.236, 0.556, -0.306))
    s1_b = Vector((0.396, 0.380, -0.362))
    s1_c = Vector((0.432, 0.344, -0.378))
    # Machined gunmetal universal mounting clevis & collar strictly below right pod bezel!
    _add_bevel_box(bm, s1_anchor, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                   (0.0, 0.0, 0.0), (0.056, 0.048, 0.040), bevel_w=0.004, bevel_segs=1, mat_idx=0)
    _add_cylinder(bm, s1_anchor, s1_a, 0.0235, 0.0225, segs=24, bevel_caps=0.0025, mat_idx=0)
    # Red-anodized upper hydraulic cylinder body
    _add_cylinder(bm, s1_a, s1_a.lerp(s1_b, 0.50), 0.0215, 0.0215, segs=24, bevel_caps=0.0025, mat_idx=4)
    # Stepped gunmetal clamping collar + flange ring
    _add_cylinder(bm, s1_a.lerp(s1_b, 0.46), s1_a.lerp(s1_b, 0.60), 0.0255, 0.0245, segs=24, bevel_caps=0.0025, mat_idx=0)
    # Gleaming brushed-chrome piston shaft sweeping down-right
    _add_cylinder(bm, s1_a.lerp(s1_b, 0.56), s1_b, 0.0158, 0.0158, segs=24, bevel_caps=0.002, mat_idx=1)
    # Second red-anodized band & gunmetal cylindrical pivot end-cap with white triangle index marker (Ref 1!)
    _add_cylinder(bm, s1_a.lerp(s1_b, 0.64), s1_a.lerp(s1_b, 0.78), 0.0200, 0.0200, segs=24, bevel_caps=0.002, mat_idx=4)
    _add_cylinder(bm, s1_b, s1_c, 0.0250, 0.0225, segs=24, bevel_caps=0.003, mat_idx=0)
    _add_cylinder(bm, s1_c - Vector((0.0, 0.0, 0.002)), s1_c + Vector((0.004, -0.004, 0.006)),
                  0.011, 0.005, segs=3, bevel_caps=0.0005, mat_idx=2)

    # Secondary lower parallel chrome linkage rod anchored cleanly into lower chassis behind wire loop (Ref 1!)
    s2_a = Vector((0.168, 0.578, -0.326))
    s2_b = Vector((0.345, 0.352, -0.402))
    _add_cylinder(bm, s2_a, s2_b, 0.0115, 0.0115, segs=20, bevel_caps=0.002, mat_idx=1)
    _add_cylinder(bm, s2_a.lerp(s2_b, 0.14), s2_a.lerp(s2_b, 0.28), 0.0160, 0.0160, segs=20, bevel_caps=0.002, mat_idx=0)
    _add_cylinder(bm, s2_a.lerp(s2_b, 0.54), s2_a.lerp(s2_b, 0.68), 0.0160, 0.0160, segs=20, bevel_caps=0.002, mat_idx=0)

    # COLORFUL YELLOW / RED / BLACK BRAIDED WIRES LOOPING CLEANLY INTO POD UNDERSIDES (EXACT REF 1!)
    _add_tube_curve(bm,
                    Vector((0.098, 0.570, -0.300)),
                    Vector((0.140, 0.520, -0.332)),
                    Vector((0.194, 0.522, -0.322)),
                    Vector((0.204, 0.568, -0.278)),
                    r_base=0.0052, steps=16, segs=10, mat_idx=9)
    _add_tube_curve(bm,
                    Vector((0.102, 0.572, -0.294)),
                    Vector((0.144, 0.526, -0.324)),
                    Vector((0.192, 0.528, -0.314)),
                    Vector((0.198, 0.570, -0.276)),
                    r_base=0.0046, steps=16, segs=10, mat_idx=10)
    _add_tube_curve(bm,
                    Vector((0.088, 0.578, -0.314)),
                    Vector((0.136, 0.530, -0.346)),
                    Vector((0.194, 0.534, -0.336)),
                    Vector((0.214, 0.576, -0.288)),
                    r_base=0.0072, r_amp=0.0012, ribs=14, steps=18, segs=10, mat_idx=8)
    _add_tube_curve(bm,
                    Vector((-0.148, 0.546, -0.308)),
                    Vector((-0.138, 0.516, -0.334)),
                    Vector((-0.114, 0.518, -0.332)),
                    Vector((-0.098, 0.544, -0.310)),
                    r_base=0.0048, steps=14, segs=10, mat_idx=9)
    _add_tube_curve(bm,
                    Vector((-0.162, 0.550, -0.310)),
                    Vector((-0.156, 0.522, -0.342)),
                    Vector((-0.126, 0.526, -0.346)),
                    Vector((-0.100, 0.554, -0.326)),
                    r_base=0.0068, r_amp=0.0011, ribs=12, steps=14, segs=10, mat_idx=8)

    _finish_bm(bm, obj, smooth=True)
    return obj, hud_specs


# ==============================================================================
# 5. EXPOSED FORWARD AVIONICS BAY, CORRUGATED HOSES & SEAMLESS WHITE NOSE CAP
#    (BWing_Forward_Avionics_Bay: exact Refs 3, 4 & 5 forward mechanical bay!)
# ==============================================================================

def _build_forward_avionics_bay(mats):
    obj = _new_mesh_obj("BWing_Forward_Avionics_Bay", _opaque_mat_list(mats))
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    # ------------------------------------------------------------------
    # A. FORWARD RECESSED DARK GUNMETAL EQUIPMENT TRAY (y = +0.58 .. +0.84)
    #    Strictly inside curved nose hull and below z <= -0.148 everywhere!
    # ------------------------------------------------------------------
    # Tapered equipment floor tray strictly following inner hull width
    tray_pts = [
        (-0.245, 0.585), ( 0.245, 0.585),
        ( 0.215, 0.720), ( 0.145, 0.825),
        (-0.145, 0.825), (-0.215, 0.720),
    ]
    _add_extruded_poly(bm, Vector((0.0, 0.0, -0.275)),
                       Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)),
                       tray_pts, -0.022, 0.016, bevel_w=0.004, bevel_segs=1, mat_idx=0, uv_scale=2.5)

    # Central forward gyro-avionics distribution manifold + machined aluminum heatsink fins (Refs 3 & 5!)
    _add_bevel_box(bm, Vector((0.0, 0.692, -0.216)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                   (0.0, 0.0, 0.0), (0.205, 0.165, 0.088), bevel_w=0.006, bevel_segs=2, mat_idx=0)
    for fi in range(8):
        fx = -0.080 + fi * 0.0228
        _add_bevel_box(bm, Vector((fx, 0.695, -0.168)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                       (0.0, 0.0, 0.0), (0.007, 0.132, 0.016), bevel_w=0.001, bevel_segs=1, mat_idx=1)

    # Flanking forward electronics junction boxes, hydraulic bottles & heavy corrugated hoses (Refs 3 & 5!)
    for sgn in (-1.0, 1.0):
        _add_bevel_box(bm, Vector((sgn * 0.162, 0.685, -0.238)),
                       Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                       (0.0, 0.0, 0.0), (0.088, 0.135, 0.054), bevel_w=0.004, bevel_segs=2, mat_idx=5)
        _add_cylinder(bm, Vector((sgn * 0.175, 0.620, -0.238)), Vector((sgn * 0.140, 0.760, -0.238)),
                      0.022, 0.020, segs=24, bevel_caps=0.003, mat_idx=0)
        for t_s in (0.26, 0.72):
            p_s0 = Vector((sgn * 0.175, 0.620, -0.238)).lerp(Vector((sgn * 0.140, 0.760, -0.238)), t_s)
            p_s1 = Vector((sgn * 0.175, 0.620, -0.238)).lerp(Vector((sgn * 0.140, 0.760, -0.238)), t_s + 0.08)
            _add_cylinder(bm, p_s0, p_s1, 0.025, 0.025, segs=24, bevel_caps=0.001, mat_idx=1)
        _add_cylinder(bm, Vector((sgn * 0.064, 0.765, -0.212)), Vector((sgn * 0.064, 0.765, -0.170)),
                      0.015, 0.013, segs=20, bevel_caps=0.002, mat_idx=1)
        _add_cylinder(bm, Vector((sgn * 0.064, 0.765, -0.170)), Vector((sgn * 0.064, 0.765, -0.160)),
                      0.011, 0.009, segs=20, bevel_caps=0.001, mat_idx=4)

        # Heavy corrugated black breathing hoses looping cleanly inside forward nose bay
        _add_tube_curve(bm,
                        Vector((sgn * 0.072, 0.600, -0.205)),
                        Vector((sgn * 0.128, 0.675, -0.168)),
                        Vector((sgn * 0.138, 0.748, -0.196)),
                        Vector((sgn * 0.086, 0.818, -0.234)),
                        r_base=0.0145, r_amp=0.0026, ribs=20, steps=22, segs=12, mat_idx=8)
        _add_tube_curve(bm,
                        Vector((sgn * 0.205, 0.600, -0.258)),
                        Vector((sgn * 0.228, 0.672, -0.238)),
                        Vector((sgn * 0.190, 0.748, -0.242)),
                        Vector((sgn * 0.115, 0.822, -0.255)),
                        r_base=0.0112, r_amp=0.0020, ribs=16, steps=18, segs=10, mat_idx=8)
        # Iconic pale-grey braided avionics hose arching behind pods (Refs 3 & 5!)
        _add_tube_curve(bm,
                        Vector((sgn * 0.112, 0.602, -0.242)),
                        Vector((sgn * 0.162, 0.635, -0.194)),
                        Vector((sgn * 0.132, 0.715, -0.206)),
                        Vector((sgn * 0.052, 0.798, -0.230)),
                        r_base=0.0082, r_amp=0.0008, ribs=14, steps=18, segs=10, mat_idx=11)
        # Braided yellow & crimson cables tucked inside forward bay
        _add_tube_curve(bm,
                        Vector((sgn * 0.044, 0.608, -0.236)),
                        Vector((sgn * 0.090, 0.672, -0.218)),
                        Vector((sgn * 0.084, 0.748, -0.226)),
                        Vector((sgn * 0.030, 0.818, -0.245)),
                        r_base=0.0050, steps=14, segs=8, mat_idx=(9 if sgn < 0 else 10))

    _add_cylinder(bm, Vector((-0.218, 0.722, -0.228)), Vector((0.218, 0.722, -0.228)),
                  0.0082, 0.0082, segs=16, mat_idx=1)
    for sgn in (-1.0, 1.0):
        _add_tube_curve(bm,
                        Vector((sgn * 0.028, 0.610, -0.192)),
                        Vector((sgn * 0.046, 0.700, -0.175)),
                        Vector((sgn * 0.048, 0.772, -0.198)),
                        Vector((sgn * 0.024, 0.832, -0.226)),
                        r_base=0.0092, r_amp=0.0016, ribs=16, steps=18, segs=10, mat_idx=8)

    # ------------------------------------------------------------------
    # B. SEAMLESS CONTIGUOUS REBEL OFF-WHITE FORWARD NOSE CAP DOME (y = 0.76 .. 0.945)
    #    Directly continues _pod_z_center(y) & _pod_outer_radius(y) with ZERO gaps!
    #    Top lip curves smoothly to z = -0.140 at y = 0.84 (< -9.4 deg V!) & closes cleanly!
    # ------------------------------------------------------------------
    # Part 1: Lower nose continuation shell (y = 0.76 .. 0.850), matching tub seam at y = 0.76!
    y_lo = [0.760, 0.790, 0.820, 0.850]
    n_arc = 36
    out_r, in_r = [], []
    for yy in y_lo:
        r_o = _pod_outer_radius(yy)
        r_i = max(0.08, r_o - 0.024)
        zc = _pod_z_center(yy)
        t_up = max(0.0, min(1.0, (yy - 0.760) / 0.090))
        z_top = _pod_sill_z(yy) + (0.115 * (t_up ** 0.9))  # ramps smoothly from -0.258 to -0.143!
        sin_lim = max(-0.92, min(0.92, (z_top - zc) / max(r_o, 0.10)))
        th_top = math.asin(sin_lim)
        th0, th1 = th_top, -math.pi - th_top
        ro_row, ri_row = [], []
        for ai in range(n_arc + 1):
            th = th0 + (th1 - th0) * (ai / float(n_arc))
            po = Vector((math.cos(th) * r_o, yy, zc + math.sin(th) * r_o))
            pi_v = Vector((math.cos(th) * r_i, yy, zc + math.sin(th) * r_i))
            if abs(po.x) > 0.300 and po.z > -0.230:
                po.z = -0.230
                pi_v.z = min(pi_v.z, -0.238)
            ro_row.append(bm.verts.new(po))
            ri_row.append(bm.verts.new(pi_v))
        out_r.append(ro_row)
        in_r.append(ri_row)

    nose_faces = []
    for si in range(len(y_lo) - 1):
        u0, u1 = si / float(len(y_lo) - 1), (si + 1) / float(len(y_lo) - 1)
        for ai in range(n_arc):
            v0, v1 = ai / float(n_arc), (ai + 1) / float(n_arc)
            fo = bm.faces.new((out_r[si][ai], out_r[si + 1][ai], out_r[si + 1][ai + 1], out_r[si][ai + 1]))
            fo.material_index = 2
            for lp, uv in zip(fo.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                lp[uv_layer].uv = uv
            fi = bm.faces.new((in_r[si][ai + 1], in_r[si + 1][ai + 1], in_r[si + 1][ai], in_r[si][ai]))
            fi.material_index = 0
            for lp, uv in zip(fi.loops, [(u0, v1), (u1, v1), (u1, v0), (u0, v0)]):
                lp[uv_layer].uv = uv
            nose_faces.extend([fo, fi])
    for si in range(len(y_lo) - 1):
        fe0 = bm.faces.new((out_r[si][0], in_r[si][0], in_r[si + 1][0], out_r[si + 1][0]))
        fe1 = bm.faces.new((out_r[si][-1], out_r[si + 1][-1], in_r[si + 1][-1], in_r[si][-1]))
        fe0.material_index = 0
        fe1.material_index = 0
        nose_faces.extend([fe0, fe1])

    # Part 2: Full 360-deg closed rounded white nose cone dome (y = 0.850 .. 0.942)!
    # Matches outer radius & z_center at y=0.850 while capping top strictly <= -0.140m!
    y_tip = [0.850, 0.875, 0.900, 0.922, 0.940]
    segs_t = 36
    tip_rings = []
    for yi, yy in enumerate(y_tip):
        r_x = _pod_outer_radius(yy)
        zc = _pod_z_center(yy)
        # Upper semi-axis capped so nose dome top stays smoothly below z = -0.140 (< -9.4 deg V!)
        r_z_lo = r_x
        r_z_hi = min(r_x, max(0.085, -0.142 - zc))
        row = []
        for k in range(segs_t):
            th = 2.0 * math.pi * k / float(segs_t)
            ca, sa = math.cos(th), math.sin(th)
            rz = r_z_hi if sa >= 0.0 else r_z_lo
            row.append(bm.verts.new(Vector((ca * r_x, yy, zc + sa * rz))))
        tip_rings.append(row)

    for si in range(len(y_tip) - 1):
        u0, u1 = si / float(len(y_tip) - 1), (si + 1) / float(len(y_tip) - 1)
        for k in range(segs_t):
            nk = (k + 1) % segs_t
            v0, v1 = k / float(segs_t), (k + 1) / float(segs_t)
            f = bm.faces.new((tip_rings[si][k], tip_rings[si][nk], tip_rings[si + 1][nk], tip_rings[si + 1][k]))
            f.material_index = 2
            for lp, uv in zip(f.loops, [(u0, v0), (u0, v1), (u1, v1), (u1, v0)]):
                lp[uv_layer].uv = uv
            nose_faces.append(f)
    # Close rear opening of nose cap dome (dark bulkhead) and front face cleanly
    f_back_cap = bm.faces.new(list(reversed(tip_rings[0])))
    f_front_cap = bm.faces.new(tip_rings[-1])
    f_back_cap.material_index = 0
    f_front_cap.material_index = 2
    nose_faces.extend([f_back_cap, f_front_cap])
    bmesh.ops.recalc_face_normals(bm, faces=nose_faces)

    # Compact front Rebel targeting sensor block & nose stencil mounted cleanly on closed nose face (y <= 0.956!)
    zc_front = _pod_z_center(0.940)
    _add_cylinder(bm, Vector((0.0, 0.934, zc_front)), Vector((0.0, 0.948, zc_front)),
                  0.095, 0.086, segs=32, bevel_caps=0.004, mat_idx=0)
    _add_bevel_box(bm, Vector((0.0, 0.936, zc_front)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                   (0.0, 0.0, 0.0), (0.082, 0.036, 0.072), bevel_w=0.007, bevel_segs=2, mat_idx=2)
    _add_cylinder(bm, Vector((0.0, 0.945, zc_front)), Vector((0.0, 0.957, zc_front)),
                  0.020, 0.016, segs=20, bevel_caps=0.002, mat_idx=1)
    # Subtle Rebel crimson nose marking badge flush on top of rounded white nose cap (Ref 4 & 5!)
    _add_bevel_box(bm, Vector((0.0, 0.888, -0.145)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                   (0.0, 0.0, 0.0), (0.048, 0.038, 0.006), bevel_w=0.001, bevel_segs=1, mat_idx=4)

    # Flush dark-gunmetal curved canopy mating lip hugging the exact rear rim of the white nose cap!
    lip_pts = []
    lip_nrm = []
    zc_l = _pod_z_center(0.844)
    rx_l = _pod_outer_radius(0.844)
    rz_hi_l = min(rx_l, max(0.085, -0.142 - zc_l))
    for k in range(25):
        th = math.radians(170.0 - 160.0 * (k / 24.0))
        px = math.cos(th) * (rx_l - 0.008)
        pz = zc_l + math.sin(th) * rz_hi_l
        py = 0.842 - 0.080 * (abs(math.cos(th)) ** 2.0)
        if abs(px) > 0.272:
            pz = min(pz, -0.244)
        lip_pts.append(Vector((px, py, pz)))
        lip_nrm.append(Vector((math.cos(th) * 0.4, -0.25, 0.90)).normalized())
    prof_lip = [(-0.011, -0.008), (0.011, -0.008), (0.013, 0.004), (0.007, 0.009),
                (-0.007, 0.009), (-0.013, 0.004)]
    _add_swept_profile(bm, lip_pts, lip_nrm, prof_lip, mat_idx=0, cap_ends=True, uv_scale=2.4)

    _finish_bm(bm, obj, smooth=True)
    return obj


# ==============================================================================
# 6. CYLINDRICAL GYRO-POD TUB, PANORAMIC SILLS, REAR RIBBED GYRO-RING ARCH,
#    COLD-WHITE LINEAR CABIN LIGHT STRIPS & REAR BULKHEAD BAYS (BWing_Gyro_Pod_Tub)
# ==============================================================================

def _build_gyro_pod_tub(mats):
    obj = _new_mesh_obj("BWing_Gyro_Pod_Tub", _opaque_mat_list(mats))
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    # ------------------------------------------------------------------
    # A. MAIN CYLINDRICAL LOWER POD SHELL (y = -0.30 .. +0.760)
    #    Directly mates with rear gyro sleeve (-0.30) & forward nose cap (+0.760)!
    # ------------------------------------------------------------------
    y_tub = [-0.30, -0.22, -0.12, 0.00, 0.12, 0.24, 0.36, 0.48, 0.59, 0.68, 0.760]
    n_arc = 36
    out_r, in_r = [], []
    for yy in y_tub:
        r_o = _pod_outer_radius(yy)
        r_i = r_o - 0.024
        zc = _pod_z_center(yy)
        sz = _pod_sill_z(yy) - 0.005
        th_sill = math.asin(max(-0.92, min(0.92, (sz - zc) / r_o)))
        th0, th1 = th_sill, -math.pi - th_sill
        ro_row, ri_row = [], []
        for ai in range(n_arc + 1):
            th = th0 + (th1 - th0) * (ai / float(n_arc))
            ro_row.append(bm.verts.new(Vector((math.cos(th) * r_o, yy, zc + math.sin(th) * r_o))))
            ri_row.append(bm.verts.new(Vector((math.cos(th) * r_i, yy, zc + math.sin(th) * r_i))))
        out_r.append(ro_row)
        in_r.append(ri_row)

    tub_faces = []
    for si in range(len(y_tub) - 1):
        y_mid = 0.5 * (y_tub[si] + y_tub[si + 1])
        ext_mat = 2 if y_mid >= 0.08 else 3  # Off-white forward -> Muted Rebel Teal aft (Refs 3 & 5!)
        u0 = (y_tub[si] + 0.35) * 1.1
        u1 = (y_tub[si + 1] + 0.35) * 1.1
        for ai in range(n_arc):
            v0, v1 = ai / float(n_arc), (ai + 1) / float(n_arc)
            fo = bm.faces.new((out_r[si][ai], out_r[si + 1][ai], out_r[si + 1][ai + 1], out_r[si][ai + 1]))
            fo.material_index = ext_mat
            for lp, uv in zip(fo.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                lp[uv_layer].uv = uv
            fi = bm.faces.new((in_r[si][ai + 1], in_r[si + 1][ai + 1], in_r[si + 1][ai], in_r[si][ai]))
            fi.material_index = 0
            for lp, uv in zip(fi.loops, [(u0, v1), (u1, v1), (u1, v0), (u0, v0)]):
                lp[uv_layer].uv = uv
            tub_faces.extend([fo, fi])
    for si in range(len(y_tub) - 1):
        f_r = bm.faces.new((out_r[si][0], in_r[si][0], in_r[si + 1][0], out_r[si + 1][0]))
        f_l = bm.faces.new((out_r[si][-1], out_r[si + 1][-1], in_r[si + 1][-1], in_r[si][-1]))
        f_r.material_index = 0
        f_l.material_index = 0
        tub_faces.extend([f_r, f_l])
    bmesh.ops.recalc_face_normals(bm, faces=tub_faces)

    # ------------------------------------------------------------------
    # B. ICONIC SWEEPING DARK-GUNMETAL HORIZONTAL CANOPY SIDE SILLS (EXACT REF 1!)
    #    Strictly max Z <= -0.228 (well below -0.220 limit!)
    # ------------------------------------------------------------------
    sill_prof = [
        (-0.022, -0.017), ( 0.022, -0.017),
        ( 0.024,  0.004), ( 0.016,  0.014),
        (-0.016,  0.014), (-0.024,  0.004),
    ]
    for sgn in (-1.0, 1.0):
        s_pts, s_nrm = [], []
        for k in range(24):
            yy = -0.32 + 1.085 * (k / 23.0)
            sx = sgn * _pod_sill_x(yy, r_offset=-0.010)
            sz = _pod_sill_z(yy)
            s_pts.append(Vector((sx, yy, sz)))
            s_nrm.append(Vector((0.0, 0.0, 1.0)))
        _add_swept_profile(bm, s_pts, s_nrm, sill_prof, mat_idx=0, cap_ends=True, uv_scale=1.8)

        l_pts = [Vector((p.x - sgn * 0.015, p.y, p.z + 0.009)) for p in s_pts]
        l_prof = [(-0.004, -0.003), (0.004, -0.003), (0.004, 0.004), (-0.004, 0.004)]
        _add_swept_profile(bm, l_pts, s_nrm, l_prof, mat_idx=1, cap_ends=True, uv_scale=2.2)

    # ------------------------------------------------------------------
    # C. MASSIVE RIBBED CYLINDRICAL REAR GYRO-RING ARCH & SLEEVE (y = -0.29 .. -0.93)
    # ------------------------------------------------------------------
    y_rear = [-0.29, -0.33, -0.40, -0.52, -0.66, -0.80, -0.93]
    r_rear_o = [0.566, 0.576, 0.580, 0.580, 0.578, 0.572, 0.556]
    r_rear_i = [0.506, 0.496, 0.492, 0.492, 0.494, 0.496, 0.498]
    segs_c = 48
    rr_o, rr_i = [], []
    for yi, yy in enumerate(y_rear):
        ro, ri = r_rear_o[yi], r_rear_i[yi]
        row_o, row_i = [], []
        for k in range(segs_c):
            th = 2.0 * math.pi * k / float(segs_c)
            row_o.append(bm.verts.new(Vector((math.cos(th) * ro, yy, POD_Z_AXIS + math.sin(th) * ro))))
            row_i.append(bm.verts.new(Vector((math.cos(th) * ri, yy, POD_Z_AXIS + math.sin(th) * ri))))
        rr_o.append(row_o)
        rr_i.append(row_i)

    rear_faces = []
    for si in range(len(y_rear) - 1):
        ext_m = 3 if si <= 1 else (2 if si <= 3 else 0)
        u0, u1 = si / float(len(y_rear) - 1), (si + 1) / float(len(y_rear) - 1)
        for k in range(segs_c):
            nk = (k + 1) % segs_c
            v0, v1 = k / float(segs_c), (k + 1) / float(segs_c)
            fo = bm.faces.new((rr_o[si][k], rr_o[si][nk], rr_o[si + 1][nk], rr_o[si + 1][k]))
            fo.material_index = ext_m
            for lp, uv in zip(fo.loops, [(u0, v0), (u0, v1), (u1, v1), (u1, v0)]):
                lp[uv_layer].uv = uv
            fi = bm.faces.new((rr_i[si][nk], rr_i[si][k], rr_i[si + 1][k], rr_i[si + 1][nk]))
            fi.material_index = 0
            for lp, uv in zip(fi.loops, [(u0, v1), (u0, v0), (u1, v0), (u1, v1)]):
                lp[uv_layer].uv = uv
            rear_faces.extend([fo, fi])
    for k in range(segs_c):
        nk = (k + 1) % segs_c
        ff = bm.faces.new((rr_o[0][k], rr_i[0][k], rr_i[0][nk], rr_o[0][nk]))
        ff.material_index = 0
        fb = bm.faces.new((rr_o[-1][nk], rr_i[-1][nk], rr_i[-1][k], rr_o[-1][k]))
        fb.material_index = 0
        rear_faces.extend([ff, fb])
    bmesh.ops.recalc_face_normals(bm, faces=rear_faces)

    # Interior Structural Ribbed Gyro-Arch Rings inside overhead cockpit ceiling (EXACT Ref 2!)
    for ry, dr_rib, w_rib, rmat in [
        (-0.305, 0.022, 0.024, 0),
        (-0.375, 0.018, 0.020, 1),
        (-0.465, 0.022, 0.024, 0),
        (-0.565, 0.018, 0.022, 0),
        (-0.665, 0.022, 0.026, 0),
    ]:
        _add_profiled_ring(bm, Vector((0.0, ry, POD_Z_AXIS)),
                           Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)), [
                               (0.495, -w_rib * 0.5), (0.495, w_rib * 0.5),
                               (0.495 - dr_rib, w_rib * 0.35), (0.495 - dr_rib, -w_rib * 0.35),
                           ], segs=48, mat_idx=rmat, uv_scale=2.4)

    # Exterior Ribbed Gyro-Bearing Collar Teeth around outer rear sleeve (Refs 4 & 5!)
    for ry, ro_r, w_r, rm in [
        (-0.34, 0.596, 0.026, 0),
        (-0.41, 0.602, 0.024, 2),
        (-0.63, 0.598, 0.028, 2),
        (-0.79, 0.592, 0.024, 0),
    ]:
        _add_profiled_ring(bm, Vector((0.0, ry, POD_Z_AXIS)),
                           Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)), [
                               (0.574, -w_r * 0.5), (ro_r, -w_r * 0.36),
                               (ro_r,  w_r * 0.36), (0.574,  w_r * 0.5),
                           ], segs=48, mat_idx=rm, uv_scale=2.4)
    for fi in range(32):
        th = 2.0 * math.pi * fi / 32.0
        ca, sa = math.cos(th), math.sin(th)
        r_dir = Vector((ca, 0.0, sa))
        t_dir = Vector((-sa, 0.0, ca))
        c_fl = Vector((ca * 0.588, -0.520, POD_Z_AXIS + sa * 0.588))
        _add_bevel_box(bm, c_fl, t_dir, r_dir, Vector((0, 1, 0)),
                       (0.0, 0.0, 0.0), (0.014, 0.145, 0.022), bevel_w=0.0, bevel_segs=1, mat_idx=2)

    # ------------------------------------------------------------------
    # D. GLOWING COLD-WHITE INTERIOR LINEAR CABIN LIGHT STRIPS (EXACT REFS 2 & 3!)
    # ------------------------------------------------------------------
    for sgn in (-1.0, 1.0):
        lx = sgn * 0.456
        lz = -0.025
        _add_bevel_box(bm, Vector((lx, -0.445, lz)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                       (0.0, 0.0, 0.0), (0.028, 0.255, 0.040), bevel_w=0.003, bevel_segs=1, mat_idx=0)
        _add_bevel_box(bm, Vector((lx - sgn * 0.013, -0.445, lz)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                       (0.0, 0.0, 0.0), (0.008, 0.232, 0.022), bevel_w=0.0018, bevel_segs=1, mat_idx=17)

    # ------------------------------------------------------------------
    # E. DENSE REAR BULKHEAD AVIONICS BAYS & LIFE-SUPPORT CANISTERS (Ref 2!)
    # ------------------------------------------------------------------
    _add_cylinder(bm, Vector((0.0, -0.915, POD_Z_AXIS)), Vector((0.0, -0.840, POD_Z_AXIS)),
                  0.502, 0.502, segs=48, bevel_caps=0.004, mat_idx=0)
    for sgn in (-1.0, 1.0):
        _add_bevel_box(bm, Vector((sgn * 0.245, -0.795, 0.015)),
                       Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                       (0.0, 0.0, 0.0), (0.165, 0.055, 0.285), bevel_w=0.005, bevel_segs=2, mat_idx=2)
        _add_bevel_box(bm, Vector((sgn * 0.245, -0.766, 0.015)),
                       Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                       (0.0, 0.0, 0.0), (0.132, 0.012, 0.245), bevel_w=0.002, bevel_segs=1, mat_idx=0)
        for ri in range(4):
            for ci in range(3):
                bx = sgn * (0.205 + ci * 0.036)
                bz = -0.065 + ri * 0.052
                lm = [16, 15, 14, 17][(ri + ci) % 4]
                _add_bevel_box(bm, Vector((bx, -0.758, bz)),
                               Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                               (0.0, 0.0, 0.0), (0.018, 0.006, 0.014), bevel_w=0.0, bevel_segs=1, mat_idx=lm)
        _add_cylinder(bm, Vector((sgn * 0.295, -0.755, -0.440)), Vector((sgn * 0.295, -0.755, -0.155)),
                      0.044, 0.044, segs=24, bevel_caps=0.006, mat_idx=0)
        for cz in (-0.370, -0.225):
            _add_cylinder(bm, Vector((sgn * 0.295, -0.755, cz - 0.010)), Vector((sgn * 0.295, -0.755, cz + 0.010)),
                          0.048, 0.048, segs=24, bevel_caps=0.002, mat_idx=1)
        _add_tube_curve(bm,
                        Vector((sgn * 0.295, -0.750, -0.160)),
                        Vector((sgn * 0.385, -0.680, -0.195)),
                        Vector((sgn * 0.420, -0.520, -0.295)),
                        Vector((sgn * 0.395, -0.340, -0.355)),
                        r_base=0.014, r_amp=0.0024, ribs=20, steps=22, segs=12, mat_idx=8)

    _add_bevel_box(bm, Vector((0.0, -0.785, 0.055)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                   (0.0, 0.0, 0.0), (0.240, 0.068, 0.340), bevel_w=0.006, bevel_segs=2, mat_idx=0)
    for fi in range(6):
        _add_bevel_box(bm, Vector((0.0, -0.750, -0.045 + fi * 0.042)),
                       Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                       (0.0, 0.0, 0.0), (0.185, 0.014, 0.016), bevel_w=0.002, bevel_segs=1, mat_idx=1)

    # ------------------------------------------------------------------
    # F. CONTOURED RIBBED COCKPIT FLOOR DECK (100% INSIDE CYLINDER - ZERO BELLY BLEED!)
    # ------------------------------------------------------------------
    z_fl_bot = -0.555
    z_fl_top = -0.525
    fl_pts = []
    y_fl_samples = [-0.74, -0.52, -0.24, 0.08, 0.34, 0.56]
    for yy in y_fl_samples:
        xw = max(0.12, _pod_inner_x_at_z(yy, z_fl_bot, margin=0.042))
        fl_pts.append((xw, yy))
    for yy in reversed(y_fl_samples):
        xw = max(0.12, _pod_inner_x_at_z(yy, z_fl_bot, margin=0.042))
        fl_pts.append((-xw, yy))
    _add_extruded_poly(bm, Vector((0.0, 0.0, 0.0)),
                       Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)),
                       fl_pts, z_fl_bot, z_fl_top, bevel_w=0.004, bevel_segs=1, mat_idx=0, uv_scale=2.2)
    for ri in range(9):
        fy = -0.54 + ri * 0.115
        rw = min(0.420, _pod_inner_x_at_z(fy, z_fl_top, margin=0.055) * 1.85)
        _add_bevel_box(bm, Vector((0.0, fy, z_fl_top + 0.005)),
                       Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                       (0.0, 0.0, 0.0), (rw, 0.020, 0.010), bevel_w=0.002, bevel_segs=1, mat_idx=1)

    # Dual machined rudder pedals deep under forward console (strictly inside belly!)
    for sgn in (-1.0, 1.0):
        px = sgn * 0.138
        _add_cylinder(bm, Vector((px, 0.52, -0.515)), Vector((px, 0.45, -0.435)), 0.011, 0.010, segs=16, mat_idx=1)
        _add_bevel_box(bm, Vector((px, 0.445, -0.430)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                       (0.0, 0.0, 0.0), (0.084, 0.018, 0.110), bevel_w=0.003, bevel_segs=1, mat_idx=0)

    _finish_bm(bm, obj, smooth=True)
    return obj


# ==============================================================================
# 7. VERTICALLY-RIBBED TAN LEATHER PILOT SEAT & DENSE SIDE CONSOLE BANKS
#    (BWing_Pilot_Seat_Consoles: exact Refs 2, 3 & 5! 100% INSIDE CYLINDER!)
# ==============================================================================

def _build_seat_and_side_consoles(mats):
    obj = _new_mesh_obj("BWing_Pilot_Seat_Consoles", _opaque_mat_list(mats))
    bm = bmesh.new()
    side_strip_specs = []

    # ------------------------------------------------------------------
    # A. ICONIC VERTICALLY-RIBBED TAN / CAMEL LEATHER PILOT SEAT (REFS 2, 3 & 5!)
    # ------------------------------------------------------------------
    seat_tilt = math.radians(15.0)
    s_r = Vector((1.0, 0.0, 0.0))
    s_u = Vector((0.0, -math.sin(seat_tilt), math.cos(seat_tilt))).normalized()
    s_f = Vector((0.0, math.cos(seat_tilt), math.sin(seat_tilt))).normalized()

    _add_bevel_box(bm, Vector((0.0, -0.36, -0.505)), s_r, Vector((0, 0, 1)), Vector((0, 1, 0)),
                   (0.0, 0.0, 0.0), (0.350, 0.370, 0.065), bevel_w=0.007, bevel_segs=2, mat_idx=0)
    for sx in (-0.152, 0.152):
        _add_cylinder(bm, Vector((sx, -0.56, -0.49)), Vector((sx, -0.68, 0.12)), 0.014, 0.014, segs=18, mat_idx=1)

    bk_c = Vector((0.0, -0.495, -0.215))
    _add_bevel_box(bm, bk_c, s_r, s_u, s_f, (0.0, -0.026, -0.010),
                   (0.420, 0.054, 0.485), bevel_w=0.014, bevel_segs=2, mat_idx=0)

    # 8 Prominent Sculpted VERTICAL Tan/Camel Leather Backrest Ribs (Flutes) - EXACT Ref 2 & 5!
    n_vribs = 8
    rib_w = 0.047
    for vi in range(n_vribs):
        rx = -((n_vribs - 1) * 0.5) * rib_w + vi * rib_w
        depth_rib = 0.068 if (vi == 0 or vi == n_vribs - 1) else 0.056
        _add_bevel_box(bm, bk_c, s_r, s_u, s_f, (rx, 0.022, -0.048),
                       (rib_w - 0.003, depth_rib, 0.365), bevel_w=0.015, bevel_segs=2, mat_idx=7)

    # 2 Wide Horizontal Rolled Tan-Leather Shoulder Bolsters capping the vertical flutes (Ref 2!)
    for hz in (0.156, 0.214):
        _add_bevel_box(bm, bk_c, s_r, s_u, s_f, (0.0, 0.024, hz),
                       (0.392, 0.062, 0.054), bevel_w=0.016, bevel_segs=2, mat_idx=7)

    # Twin Metallic Headrest Stalks + Dual Horizontal Ribbed Tan-Leather Headrest Bolsters (Ref 2!)
    for sx in (-0.062, 0.062):
        p0 = bk_c + s_r * sx + s_u * 0.225 - s_f * 0.012
        p1 = bk_c + s_r * sx + s_u * 0.395 - s_f * 0.012
        _add_cylinder(bm, p0, p1, 0.012, 0.011, segs=16, mat_idx=0)
    hr_c = bk_c + s_u * 0.345 + s_f * 0.004
    _add_bevel_box(bm, hr_c, s_r, s_u, s_f, (0.0, -0.022, 0.0),
                   (0.215, 0.036, 0.140), bevel_w=0.008, bevel_segs=2, mat_idx=0)
    for hz in (-0.034, 0.034):
        _add_bevel_box(bm, hr_c, s_r, s_u, s_f, (0.0, 0.018, hz),
                       (0.206, 0.056, 0.062), bevel_w=0.018, bevel_segs=2, mat_idx=7)

    # Ribbed Tan-Leather Seat Pan & Sculpted Side Hip Bolsters
    for pi in range(5):
        px = -0.152 + pi * 0.076
        _add_bevel_box(bm, Vector((px, -0.280, -0.456)), s_r, Vector((0, 0, 1)), Vector((0, 1, 0)),
                       (0.0, 0.0, 0.0), (0.072, 0.395, 0.060), bevel_w=0.016, bevel_segs=2, mat_idx=7)
    for sgn in (-1.0, 1.0):
        _add_bevel_box(bm, Vector((sgn * 0.215, -0.295, -0.422)), s_r, Vector((0, 0, 1)), Vector((0, 1, 0)),
                       (0.0, 0.0, 0.0), (0.044, 0.370, 0.100), bevel_w=0.010, bevel_segs=2, mat_idx=0)
        _add_bevel_box(bm, Vector((sgn * 0.192, -0.295, -0.408)), s_r, Vector((0, 0, 1)), Vector((0, 1, 0)),
                       (0.0, 0.0, 0.0), (0.028, 0.335, 0.076), bevel_w=0.010, bevel_segs=2, mat_idx=7)

    # Dual Pilot Harness Straps & Machined Brushed-Steel Quick-Release Buckle
    for sgn in (-1.0, 1.0):
        sx = sgn * 0.082
        _add_bevel_box(bm, bk_c + s_r * sx + s_u * 0.015 + s_f * 0.055, s_r, s_u, s_f,
                       (0.0, 0.0, 0.0), (0.038, 0.008, 0.435), bevel_w=0.002, bevel_segs=1, mat_idx=8)
        _add_bevel_box(bm, bk_c + s_r * sx + s_u * 0.070 + s_f * 0.062, s_r, s_u, s_f,
                       (0.0, 0.0, 0.0), (0.046, 0.012, 0.032), bevel_w=0.0025, bevel_segs=1, mat_idx=1)
    latch_c = Vector((0.0, -0.320, -0.420))
    _add_cylinder(bm, latch_c - Vector((0, 0, 0.008)), latch_c + Vector((0, 0, 0.012)), 0.030, 0.026, segs=24, mat_idx=1)
    _add_cylinder(bm, latch_c + Vector((0, 0, 0.010)), latch_c + Vector((0, 0, 0.016)), 0.016, 0.014, segs=18, mat_idx=5)

    # ------------------------------------------------------------------
    # B. DENSE LEFT & RIGHT SIDE CONSOLE SWITCH BANKS (EXACT REFS 2, 3 & 5!)
    #    Contoured strictly INSIDE cylindrical inner hull (ZERO exterior bleed!)
    #    Top angled fascia sits cleanly PROUD on top so ALL colorful red/blue/amber/green
    #    illuminated switch arrays, dials, toggles & telemetry strips shine vividly!
    # ------------------------------------------------------------------
    for sgn, tag in ((-1.0, "L"), (1.0, "R")):
        # Contoured side-console structural body following inner cylinder radius!
        # Spans y = -0.44 .. +0.36, z = -0.460 .. -0.325 (strictly inside cylinder!)
        y_sc = [-0.44, -0.20, 0.04, 0.24, 0.36]
        sc_rings = []
        for yy in y_sc:
            x_in = sgn * 0.265
            x_out_top = sgn * min(0.450, _pod_inner_x_at_z(yy, -0.325, margin=0.038))
            x_out_bot = sgn * min(0.385, _pod_inner_x_at_z(yy, -0.455, margin=0.042))
            ring_pts = [
                Vector((x_in, yy, -0.455)),
                Vector((x_out_bot, yy, -0.455)),
                Vector((x_out_top, yy, -0.322)),
                Vector((x_in, yy, -0.352)),
            ]
            if sgn < 0:
                ring_pts = list(reversed(ring_pts))
            sc_rings.append([bm.verts.new(p) for p in ring_pts])
        sc_body_faces = []
        for si in range(len(sc_rings) - 1):
            rA, rB = sc_rings[si], sc_rings[si + 1]
            for j in range(4):
                nj = (j + 1) % 4
                f = bm.faces.new((rA[j], rB[j], rB[nj], rA[nj]))
                f.material_index = 0
                sc_body_faces.append(f)
        f0 = bm.faces.new(list(reversed(sc_rings[0])))
        f1 = bm.faces.new(sc_rings[-1])
        f0.material_index = 0
        f1.material_index = 0
        sc_body_faces.extend([f0, f1])
        bmesh.ops.recalc_face_normals(bm, faces=sc_body_faces)
        _apply_box_uv(bm, scale=2.4, faces=sc_body_faces)

        # Sloped top avionics fascia deck sitting CLEANLY ON TOP of the contoured body!
        # Slope from inner edge (x=0.270, z=-0.348) up-outward to outer edge (x=0.435, z=-0.318)
        slope_ang = math.atan2(0.030, 0.165)  # ~10.3 deg tilt facing inward & upward!
        sc_orig = Vector((sgn * 0.350, -0.04, -0.326))
        sc_r = Vector((0.0, 1.0, 0.0))  # forward along +Y
        # Vector pointing outward & slightly upward across console width
        sc_w = Vector((sgn * math.cos(slope_ang), 0.0, math.sin(slope_ang))).normalized()
        # Outward surface normal pointing UP & slightly INWARD toward pilot!
        sc_n = Vector((-sgn * math.sin(slope_ang), 0.0, math.cos(slope_ang))).normalized()
        # Local basis for _add_bevel_box: (right=sc_r, up=sc_w, fwd=-sc_n) -> local_y < 0 protrudes UP along +sc_n!
        sc_f = -sc_n

        # Weathered medium-grey top fascia trim plate proud atop console body (Ref 2 & 5!)
        _add_bevel_box(bm, sc_orig, sc_r, sc_w, sc_f, (0.0, 0.002, 0.0),
                       (0.750, 0.016, 0.148), bevel_w=0.0035, bevel_segs=1, mat_idx=6)

        # Forward angled Side-Console Tactical HUD Strip right ahead of switch banks (normal.y < 0!)
        st_c = Vector((sgn * 0.330, 0.318, -0.304))
        st_r, st_u, st_f, st_n = _panel_basis(yaw_deg=(sgn * 34.0), tilt_deg=34.0, roll_deg=0.0)
        _add_bevel_box(bm, st_c, st_r, st_u, st_f, (0.0, 0.012, 0.0),
                       (0.156, 0.022, 0.040), bevel_w=0.0025, bevel_segs=1, mat_idx=0)
        _add_bevel_box(bm, st_c, st_r, st_u, st_f, (0.0, 0.003, 0.0),
                       (0.146, 0.006, 0.030), bevel_w=0.001, bevel_segs=1, mat_idx=5)
        side_strip_specs.append((f"BW_SIDE_CONSOLES_{tag}",
                                 st_c + st_n * 0.0045, st_r, st_u, st_n, 0.142, 0.026))

        # 4 Dense Modular Avionics Switch Banks PROUD ON TOP of fascia deck (EXACT Refs 2, 3 & 5!)
        for bi, by_off in enumerate([-0.27, -0.09, 0.09, 0.25]):
            # Dark molded ABS instrument bezel frame sitting proud (+0.012 along +sc_n -> local_y = -0.010)
            _add_bevel_box(bm, sc_orig, sc_r, sc_w, sc_f, (by_off, -0.010, 0.0),
                           (0.152, 0.010, 0.126), bevel_w=0.002, bevel_segs=1, mat_idx=5)
            # Colorful Rebel illuminated switch key matrix (RED / BLUE / AMBER / GREEN / GREY)
            for ri in range(2):
                for ci in range(3):
                    kx = by_off - 0.042 + ci * 0.038
                    kw = -0.030 + ri * 0.032
                    # Dark beveled key skirt
                    _add_bevel_box(bm, sc_orig, sc_r, sc_w, sc_f, (kx, -0.017, kw),
                                   (0.022, 0.008, 0.020), bevel_w=0.0014, bevel_segs=1, mat_idx=5)
                    # Vibrant glowing acrylic key caps matching Refs 2, 3 & 5!
                    if (ri + ci + bi) % 2 == 0:
                        lm = [15, 16, 14, 13][(ci + bi) % 4]
                        _add_bevel_box(bm, sc_orig, sc_r, sc_w, sc_f, (kx, -0.022, kw),
                                       (0.017, 0.005, 0.014), bevel_w=0.0, bevel_segs=1, mat_idx=lm)
                    else:
                        _add_bevel_box(bm, sc_orig, sc_r, sc_w, sc_f, (kx, -0.021, kw),
                                       (0.017, 0.004, 0.014), bevel_w=0.0, bevel_segs=1, mat_idx=6)

            # Machined knurled rotary dial + guarded chrome toggle proud on outer console strip!
            dp = sc_orig + sc_r * (by_off + 0.052) + sc_w * 0.042 + sc_n * 0.015
            _add_knurled_dial(bm, dp, sc_n, r=0.0092, h=0.014, flutes=10, mat_metal=1, mat_cap=5)
            tp = sc_orig + sc_r * (by_off - 0.052) + sc_w * 0.042 + sc_n * 0.015
            _add_toggle_switch(bm, tp, sc_r, sc_w, sc_n, tilt_up=(bi % 2 == 0), guarded=True,
                               mat_metal=1, mat_guard=5, scale=0.95)

        # Exposed ribbed rubber breathing hoses & braided steel lines tucked cleanly inside tub floor corner
        _add_tube_curve(bm,
                        Vector((sgn * 0.255, -0.44, -0.46)),
                        Vector((sgn * 0.268, -0.14, -0.47)),
                        Vector((sgn * 0.264,  0.16, -0.46)),
                        Vector((sgn * 0.232,  0.44, -0.43)),
                        r_base=0.0110, r_amp=0.0018, ribs=20, steps=20, segs=12, mat_idx=8)
        _add_tube_curve(bm,
                        Vector((sgn * 0.245, -0.42, -0.49)),
                        Vector((sgn * 0.258, -0.12, -0.50)),
                        Vector((sgn * 0.254,  0.16, -0.49)),
                        Vector((sgn * 0.222,  0.42, -0.46)),
                        r_base=0.0062, steps=16, segs=10, mat_idx=1)

    _finish_bm(bm, obj, smooth=True)
    return obj, side_strip_specs


# ==============================================================================
# 8. SMOOTH CONTINUOUS CYLINDRICAL BUBBLE CANOPY (BWing_Canopy_Glass)
#    ONLY mesh & material allowed to contain "glass", "canopy", or "window"!
# ==============================================================================

def _build_canopy_glass(mats):
    obj = _new_mesh_obj("BWing_Canopy_Glass", [mats["glass"]])
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    # Smooth continuous cylindrical-ogive bubble curving from rear gyro-ring arch (y = -0.30)
    # seamlessly all the way down onto the curved white nose cap collar (y = +0.844)!
    y_vals = [
        -0.300, -0.210, -0.110, 0.000, 0.110, 0.220, 0.330,
         0.440,  0.540,  0.630, 0.705, 0.765, 0.810, 0.842,
    ]
    n_arc = 44
    rings = []
    for yi, yy in enumerate(y_vals):
        r_g = _pod_outer_radius(yy) - 0.008
        zc = _pod_z_center(yy)
        sz = _pod_sill_z(yy) + 0.006
        if yy > 0.760:
            t_cap = max(0.0, min(1.0, (yy - 0.760) / 0.082))
            sz = sz + 0.112 * (t_cap ** 0.9)

        # Smooth cosine-ogive upper crown height curving seamlessly into nose cap top (z = -0.142 at y=0.842)
        t_dome = max(0.0, min(1.0, (yy - 0.14) / (0.842 - 0.14)))
        z_crown_cyl = zc + r_g
        z_crown_target = -0.142 + (0.445 - (-0.142)) * math.sqrt(max(0.0, 1.0 - (t_dome ** 2.05)))
        z_crown = z_crown_cyl if yy <= 0.14 else min(z_crown_cyl, z_crown_target)
        rz_up = max(0.008, z_crown - sz)

        sin_lo = max(-0.92, min(0.88, (sz - zc) / max(r_g, 0.10)))
        rx_sill = math.cos(math.asin(sin_lo)) * r_g

        row = []
        for ai in range(n_arc + 1):
            frac = ai / float(n_arc)
            ang = math.pi * (1.0 - frac)  # pi (left sill) -> pi/2 (crown) -> 0 (right sill)
            px = math.cos(ang) * rx_sill
            pz = sz + math.sin(ang) * rz_up
            row.append(bm.verts.new(Vector((px, yy, pz))))
        rings.append(row)

    for si in range(len(rings) - 1):
        rA, rB = rings[si], rings[si + 1]
        v0, v1 = si / float(len(rings) - 1), (si + 1) / float(len(rings) - 1)
        for ci in range(n_arc):
            f = bm.faces.new((rA[ci], rB[ci], rB[ci + 1], rA[ci + 1]))
            f.material_index = 0
            u0, u1 = ci / float(n_arc), (ci + 1) / float(n_arc)
            for lp, uv in zip(f.loops, [(u0, v0), (u0, v1), (u1, v1), (u1, v0)]):
                lp[uv_layer].uv = uv

    _finish_bm(bm, obj, smooth=True)
    return obj


# ==============================================================================
# 9. NATIVE DIEGETIC HUD MESH (BWing_Console_HUD -> BWing_cockpit-HUD)
# ==============================================================================

def _build_hud_mesh(mats, hud_specs):
    obj = _new_mesh_obj("BWing_Console_HUD", [mats["hud"]])
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    for key, spec in hud_specs.items():
        atlas_key = "BW_SIDE_CONSOLES" if key.startswith("BW_SIDE_CONSOLES") else key
        x0, y0, x1, y1 = HUD_RECTS[atlas_key]
        u0, u1 = x0 / 512.0, x1 / 512.0
        v_top = 1.0 - (y0 / 512.0)
        v_bot = 1.0 - (y1 / 512.0)

        kind = spec[0]
        if kind == "disc":
            _, ctr, r_v, u_v, n_v, w, h = spec
            segs = 36
            rx, ry = w * 0.5, h * 0.5
            uc, vc = (u0 + u1) * 0.5, (v_bot + v_top) * 0.5
            ur, vr = (u1 - u0) * 0.5, (v_top - v_bot) * 0.5
            vc_v = bm.verts.new(ctr)
            ring = [bm.verts.new(ctr + r_v * (math.cos(2.0 * math.pi * i / segs) * rx) +
                                 u_v * (math.sin(2.0 * math.pi * i / segs) * ry))
                    for i in range(segs)]
            for i in range(segs):
                ni = (i + 1) % segs
                a0 = 2.0 * math.pi * i / segs
                a1 = 2.0 * math.pi * ni / segs
                f = bm.faces.new((vc_v, ring[i], ring[ni]))
                if f.normal.dot(n_v) < 0.0:
                    f.normal_flip()
                f.material_index = 0
                uv_map = {
                    vc_v: (uc, vc),
                    ring[i]: (uc + math.cos(a0) * ur, vc + math.sin(a0) * vr),
                    ring[ni]: (uc + math.cos(a1) * ur, vc + math.sin(a1) * vr),
                }
                for lp in f.loops:
                    lp[uv_layer].uv = uv_map[lp.vert]
        else:
            _, ctr, r_v, u_v, n_v, w, h = spec
            hw, hh = w * 0.5, h * 0.5
            v_bl = bm.verts.new(ctr - r_v * hw - u_v * hh)
            v_br = bm.verts.new(ctr + r_v * hw - u_v * hh)
            v_tr = bm.verts.new(ctr + r_v * hw + u_v * hh)
            v_tl = bm.verts.new(ctr - r_v * hw + u_v * hh)
            f = bm.faces.new((v_bl, v_br, v_tr, v_tl))
            if f.normal.dot(n_v) < 0.0:
                f.normal_flip()
            f.material_index = 0
            uv_map = {v_bl: (u0, v_bot), v_br: (u1, v_bot), v_tr: (u1, v_top), v_tl: (u0, v_top)}
            for lp in f.loops:
                lp[uv_layer].uv = uv_map[lp.vert]

    bm.to_mesh(obj.data)
    bm.free()
    for p in obj.data.polygons:
        p.use_smooth = False
    obj.data.update()
    return obj


# ==============================================================================
# 10. STUDIO 6-PANEL CONTACT SHEET RENDERER (2400x900)
# ==============================================================================

def _point_camera(cam_obj, loc, target, fov_v_deg=66.0):
    cam_obj.location = Vector(loc)
    direction = (Vector(target) - Vector(loc)).normalized()
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam_obj.data.sensor_fit = "VERTICAL"
    cam_obj.data.sensor_height = 24.0
    cam_obj.data.lens = 12.0 / math.tan(math.radians(fov_v_deg * 0.5))


def _render_studio_contact_sheet():
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 800
    scene.render.resolution_y = 450
    scene.render.image_settings.file_format = "PNG"

    w = bpy.data.worlds.new("BWingStudioWorld")
    scene.world = w
    w.use_nodes = True
    w_nt = w.node_tree
    w_nt.nodes.clear()
    w_out = w_nt.nodes.new("ShaderNodeOutputWorld")
    bg = w_nt.nodes.new("ShaderNodeBackground")
    tex_coord = w_nt.nodes.new("ShaderNodeTexCoord")
    sep_xyz = w_nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = w_nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.025, 0.032, 0.055, 1.0)
    ramp.color_ramp.elements[1].position = 0.48
    ramp.color_ramp.elements[1].color = (0.14, 0.20, 0.30, 1.0)
    e_top = ramp.color_ramp.elements.new(0.86)
    e_top.color = (0.04, 0.07, 0.14, 1.0)
    map_r = w_nt.nodes.new("ShaderNodeMapRange")
    map_r.inputs["From Min"].default_value = -0.3
    map_r.inputs["From Max"].default_value = 0.8
    bg.inputs["Strength"].default_value = 0.72
    w_nt.links.new(tex_coord.outputs["Generated"], sep_xyz.inputs["Vector"])
    w_nt.links.new(sep_xyz.outputs["Z"], map_r.inputs["Value"])
    w_nt.links.new(map_r.outputs["Result"], ramp.inputs["Fac"])
    w_nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    w_nt.links.new(bg.outputs["Background"], w_out.inputs["Surface"])

    def add_light(name, ltype, loc, rot_deg, energy, col, size=0.5):
        ld = bpy.data.lights.new(name=name, type=ltype)
        ld.energy = energy
        ld.color = col
        if ltype == "AREA":
            ld.size = size
        lo = bpy.data.objects.new(name, ld)
        lo.location = Vector(loc)
        lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lo)

    add_light("KeySun", "SUN", (2.0, 2.2, 2.8), (42.0, 16.0, -130.0), 3.2, (1.0, 0.96, 0.90))
    add_light("SpecRimL", "AREA", (-0.90, 0.30, 0.56), (52.0, 0.0, -68.0), 28.0, (0.90, 0.96, 1.0), 0.75)
    add_light("SpecRimR", "AREA", ( 0.90, 0.30, 0.56), (52.0, 0.0,  68.0), 26.0, (1.0, 0.92, 0.82), 0.75)
    add_light("CabinCoolL", "POINT", (-0.36, -0.44, -0.02), (0, 0, 0), 4.2, (0.80, 0.92, 1.0))
    add_light("CabinCoolR", "POINT", ( 0.36, -0.44, -0.02), (0, 0, 0), 4.2, (0.80, 0.92, 1.0))
    add_light("DashFill", "AREA", (0.0, -0.25, 0.24), (86.0, 0.0, 0.0), 8.5, (0.94, 0.96, 1.0), 0.60)
    add_light("TopDownFill", "AREA", (0.20, -0.10, 1.38), (12.0, 14.0, 0.0), 42.0, (0.98, 0.96, 0.94), 1.05)

    cam_d = bpy.data.cameras.new("StudioCam")
    cam_d.clip_start = 0.02
    cam_o = bpy.data.objects.new("StudioCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o

    glass_obj = bpy.data.objects.get("BWing_Canopy_Glass")
    font_lbl = _load_pil_font(13)
    font_sm = _load_pil_font(11)

    views = [
        ("1. PILOT EYE POV (0,0,0) 66 FOV + COMBAT WINDOW",             (0.0, 0.0, 0.0),         (0.0, 1.0, 0.0),         66.0, True,  True),
        ("2. ASYMMETRIC CONSOLE CLUSTER & 11-RED-BEAD HEADER CLOSE-UP", (0.0, 0.10, -0.07),      (0.01, 0.55, -0.21),     46.0, False, False),
        ("3. PBR SPECULAR: STEEL / RED STRUTS / ABS PLASTIC / RUBIES",  (0.24, 0.22, -0.10),     (0.11, 0.54, -0.23),     42.0, False, False),
        ("4. EXPOSED FORWARD CABLING & CYLINDRICAL GYRO ARCH 3/4 VIEW", (1.28, 0.88, 0.42),      (0.0, 0.20, -0.18),      46.0, False, False),
        ("5. TOP-DOWN OPEN TUB & VERTICALLY-RIBBED TAN LEATHER SEAT",   (0.0, 0.10, 1.66),       (0.0, -0.06, -0.30),     58.0, False, False),
        ("6. SIDE QUARTER SILHOUETTE (GYRO POD + RING + TAN SEAT)",     (1.78, 0.02, 0.24),      (0.0, -0.02, -0.14),     46.0, True,  False),
    ]

    panel_w, panel_h = 800, 450
    imgs = []
    for idx, (title, loc, tgt, fov_v, show_glass, draw_ret) in enumerate(views):
        if glass_obj is not None:
            glass_obj.hide_render = not show_glass
        _point_camera(cam_o, loc, tgt, fov_v)
        tmp_p = os.path.join(TEX_DIR, f"bw_panel_{idx + 1}.png")
        scene.render.filepath = tmp_p
        bpy.ops.render.render(write_still=True)

        im = Image.open(tmp_p).convert("RGB")
        dr = ImageDraw.Draw(im)
        if draw_ret:
            cx, cy = panel_w * 0.5, panel_h * 0.5
            fy = (panel_h * 0.5) / math.tan(math.radians(fov_v * 0.5))
            x_l = cx - fy * math.tan(math.radians(17.0))
            x_r = cx + fy * math.tan(math.radians(17.0))
            y_t = cy - fy * math.tan(math.radians(23.0))
            y_b = cy + fy * math.tan(math.radians(7.0))
            dr.rectangle([x_l, y_t, x_r, y_b], outline=(80, 255, 140), width=2)
            dr.text((x_l + 6, y_t + 4), "CLEAR COMBAT WINDOW (+-17H, -7..+23V)", fill=(130, 255, 175), font=font_sm)
            dr.ellipse([cx - 11, cy - 11, cx + 11, cy + 11], outline=(255, 192, 64), width=2)
        dr.rectangle([0, 0, panel_w, 26], fill=(10, 12, 16))
        dr.text((10, 5), title, fill=(242, 246, 252), font=font_lbl)
        imgs.append(im)

    if glass_obj is not None:
        glass_obj.hide_render = False

    sheet = Image.new("RGB", (panel_w * 3, panel_h * 2), (14, 16, 20))
    for idx, im in enumerate(imgs):
        sheet.paste(im, ((idx % 3) * panel_w, (idx // 3) * panel_h))
    sheet.save(OUT_STUDIO, format="PNG")
    print(f"[STUDIO] Saved 6-panel contact sheet -> {OUT_STUDIO}")


# ==============================================================================
# 11. MAIN BUILD, STRICT AUTOMATED AUDIT & PACKED GLB EXPORT
# ==============================================================================

def _audit_clear_combat_window(opaque_objs):
    cam = Vector((0.0, 0.0, 0.0))
    violations = []
    for obj in opaque_objs:
        mw = obj.matrix_world
        for poly in obj.data.polygons:
            pts = [mw @ obj.data.vertices[vi].co for vi in poly.vertices]
            pts.append(mw @ poly.center)
            for p in pts:
                dy = p.y - cam.y
                if dy <= 0.12:
                    continue
                h_deg = math.degrees(math.atan2(p.x - cam.x, dy))
                v_deg = math.degrees(math.atan2(p.z - cam.z, dy))
                if abs(h_deg) < 17.0 and (-7.0 < v_deg < 23.0):
                    violations.append((obj.name, round(h_deg, 1), round(v_deg, 1),
                                       round(p.x, 3), round(p.y, 3), round(p.z, 3)))
                    break
            if len(violations) >= 16:
                break
    return violations


def _audit_interior_hull_containment(interior_objs):
    bleeds = []
    for obj in interior_objs:
        mw = obj.matrix_world
        for v in obj.data.vertices:
            p = mw @ v.co
            if -0.85 <= p.y <= 0.80:
                zc = _pod_z_center(p.y)
                r_lim = _pod_outer_radius(p.y) - 0.004
                r_cur = math.hypot(p.x, p.z - zc)
                if r_cur > r_lim:
                    bleeds.append((obj.name, round(p.x, 3), round(p.y, 3), round(p.z, 3),
                                   round(r_cur, 3), round(r_lim, 3)))
                    if len(bleeds) >= 10:
                        return bleeds
    return bleeds


def _proj_66_16x9(p):
    tan_v = math.tan(math.radians(33.0))
    tan_h = tan_v * (16.0 / 9.0)
    return (p.x / p.y) / tan_h, (p.z / p.y) / tan_v


def _audit_hud_rects_no_overlap():
    keys = list(HUD_RECTS.keys())
    for i in range(len(keys)):
        ax0, ay0, ax1, ay1 = HUD_RECTS[keys[i]]
        assert 0 <= ax0 < ax1 <= 512 and 0 <= ay0 < ay1 <= 512, f"Invalid rect {keys[i]}"
        for j in range(i + 1, len(keys)):
            bx0, by0, bx1, by1 = HUD_RECTS[keys[j]]
            overlap = (ax0 < bx1 and ax1 > bx0 and ay0 < by1 and ay1 > by0)
            assert not overlap, f"HUD_RECTS overlap: {keys[i]} vs {keys[j]}"


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _audit_hud_rects_no_overlap()

    print("[BWING v0.25.5 XHigh] Synthesizing 2K/1K/512 PBR textures & materials...")
    mats = _build_all_materials()

    print("[BWING v0.25.5 XHigh] Sculpting film-reference A/SF-01 B-Wing cylindrical gyro-pod cockpit...")
    cluster_obj, hud_specs = _build_instrument_cluster(mats)
    fwd_bay_obj = _build_forward_avionics_bay(mats)
    tub_obj = _build_gyro_pod_tub(mats)
    seat_obj, side_strip_specs = _build_seat_and_side_consoles(mats)
    for sname, sctr, sr, su, sn, sw, sh in side_strip_specs:
        hud_specs[sname] = ("quad", sctr, sr, su, sn, sw, sh)
    glass_obj = _build_canopy_glass(mats)
    hud_obj = _build_hud_mesh(mats, hud_specs)

    export_objs = [cluster_obj, fwd_bay_obj, tub_obj, seat_obj, glass_obj, hud_obj]

    tot_tris = 0
    bb_min = Vector((1e9, 1e9, 1e9))
    bb_max = Vector((-1e9, -1e9, -1e9))
    for obj in export_objs:
        nlow = obj.name.lower()
        if obj.name != "BWing_Canopy_Glass":
            assert not any(k in nlow for k in ("glass", "canopy", "window")), f"Forbidden glass name: {obj.name}"
        if obj.name != "BWing_Console_HUD":
            assert "hud" not in nlow, f"Forbidden hud name: {obj.name}"
        for mat in obj.data.materials:
            mlow = mat.name.lower()
            if mat.name != "BWing_Canopy_Glass":
                assert not any(k in mlow for k in ("glass", "canopy", "window")), f"Forbidden glass mat: {mat.name}"
            if mat.name != "BWing_cockpit-HUD":
                assert "hud" not in mlow, f"Forbidden hud mat: {mat.name}"

        obj.data.calc_loop_triangles()
        tris = len(obj.data.loop_triangles)
        tot_tris += tris
        for v in obj.data.vertices:
            wco = obj.matrix_world @ v.co
            bb_min.x = min(bb_min.x, wco.x)
            bb_min.y = min(bb_min.y, wco.y)
            bb_min.z = min(bb_min.z, wco.z)
            bb_max.x = max(bb_max.x, wco.x)
            bb_max.y = max(bb_max.y, wco.y)
            bb_max.z = max(bb_max.z, wco.z)
        print(f"  Mesh {obj.name:26s}: {tris:6d} tris | mats={[m.name for m in obj.data.materials]}")

    neg_y = sum(1 for p in hud_obj.data.polygons if p.normal.y < 0.0)
    print(f"[AUDIT] Total Triangles: {tot_tris} (target 42,000 - 58,000)")
    print(f"[AUDIT] BBox Blender: min=({bb_min.x:.3f}, {bb_min.y:.3f}, {bb_min.z:.3f}) "
          f"max=({bb_max.x:.3f}, {bb_max.y:.3f}, {bb_max.z:.3f})")
    print(f"[AUDIT] HUD faces_toward_pilot={neg_y}/{len(hud_obj.data.polygons)}")
    assert neg_y == len(hud_obj.data.polygons), "HUD face not facing pilot!"

    opaque_objs = [o for o in export_objs if o.name != "BWing_Canopy_Glass"]
    viols = _audit_clear_combat_window(opaque_objs)
    print(f"[AUDIT] Clear Combat Window (+-17H x [-7..+23V]) violations: {len(viols)}")
    for v_info in viols:
        print("  VIOLATION:", v_info)
    assert len(viols) == 0, f"Combat window obstructed! {viols[:6]}"

    bleeds = _audit_interior_hull_containment([cluster_obj, seat_obj])
    print(f"[AUDIT] Interior-to-Exterior Hull Bleed violations: {len(bleeds)}")
    for b_info in bleeds:
        print("  BLEED:", b_info)
    assert len(bleeds) == 0, f"Interior protruding outside outer cylinder! {bleeds[:6]}"

    assert abs(bb_min.x) <= 0.640 and abs(bb_max.x) <= 0.640, f"X bounds exceeded: {bb_min.x}..{bb_max.x}"
    assert bb_min.y >= -0.950 and bb_max.y <= 0.960, f"Y bounds exceeded: {bb_min.y}..{bb_max.y}"

    sill_max_z = -999.0
    sill_culprit = ""
    for obj in opaque_objs:
        mw = obj.matrix_world
        for v in obj.data.vertices:
            p = mw @ v.co
            if p.y > -0.25 and abs(p.x) > 0.30:
                if p.z > sill_max_z:
                    sill_max_z = p.z
                    sill_culprit = f"{obj.name} ({p.x:.3f}, {p.y:.3f}, {p.z:.3f})"
    print(f"[AUDIT] Side sill max Z (y>-0.25, |x|>0.30): {sill_max_z:.4f} (limit <= -0.2200) | peak={sill_culprit}")
    assert sill_max_z <= -0.220, f"Side sill too high! {sill_max_z} at {sill_culprit}"

    print("[AUDIT] HUD_RECTS (512x512 non-overlapping):")
    for k, rect in HUD_RECTS.items():
        print(f"  {k:18s}: {rect}")

    for skey in ("BW_CENTER_CRT", "BW_RADAR_ROUND", "BW_SPEED_COL",
                 "BW_TOP_RIGHT", "BW_SHIP_HOLO", "BW_AUX_ROUND"):
        spec = hud_specs[skey]
        kind = spec[0]
        pts = []
        if kind == "disc":
            _, ctr, r_v, u_v, _, w, h = spec
            for a_d in range(0, 360, 45):
                ar = math.radians(a_d)
                pts.append(ctr + r_v * (math.cos(ar) * w * 0.5) + u_v * (math.sin(ar) * h * 0.5))
        else:
            _, ctr, r_v, u_v, _, w, h = spec
            for sx in (-0.5, 0.5):
                for sz in (-0.5, 0.5):
                    pts.append(ctr + r_v * (sx * w) + u_v * (sz * h))
        us = [_proj_66_16x9(p)[0] for p in pts]
        vs = [_proj_66_16x9(p)[1] for p in pts]
        print(f"  Framing {skey:18s}: u=[{min(us):+.3f}, {max(us):+.3f}] v=[{min(vs):+.3f}, {max(vs):+.3f}]")
        assert min(vs) > -0.96 and max(vs) < 0.96, f"{skey} cropped vertically! v=[{min(vs)}, {max(vs)}]"

    assert 42000 <= tot_tris <= 58000, f"Triangle count out of 42k-58k target: {tot_tris}"

    bpy.ops.object.select_all(action="DESELECT")
    for obj in export_objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = cluster_obj

    print(f"[EXPORT] Exporting packed GLB -> {OUT_GLB}")
    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_image_format="AUTO",
        export_image_quality=88,
    )
    glb_mb = os.path.getsize(OUT_GLB) / (1024.0 * 1024.0)
    print(f"[EXPORT] Done! File size: {glb_mb:.2f} MB ({os.path.getsize(OUT_GLB)} bytes)")

    _render_studio_contact_sheet()


if __name__ == "__main__":
    main()
