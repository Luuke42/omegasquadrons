# ==============================================================================
# Omega Squadrons v0.25.7 - XHigh Film-Reference AAA Z-95 Headhunter Cockpit
# Incom/Subpro Z-95-AF4 Headhunter Starfighter
# Primary References: Star Wars Jedi: Survivor Z-95 Cockpit (33084-33087)
#
# Built for Blender 5.3.1 -> Packed GLB for Godot 4 (assets/fotg/cockpits/z95.glb)
# Strictly 7-bit ASCII. Zero primitive placeholders. Target: 48,000-65,000 tris.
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
OUT_GLB = os.path.join(REPO_ROOT, "assets", "fotg", "cockpits", "z95.glb")
OUT_STUDIO = os.path.join(SCRATCH_DIR, "v0257_z95_cockpit_studio.png")

TEX_DIR = os.path.join(tempfile.gettempdir(), "z95_cockpit_v0257_tex")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(SCRATCH_DIR, exist_ok=True)

# Exact 512x512 non-overlapping pixel rect dictionary for Z95_cockpit-HUD
# UV conversion: u = x / 512.0, v = 1.0 - (y / 512.0)
HUD_RECTS = {
    "Z95_MAIN_CRT":     (10,  10,  274, 242),  # 264 x 232 (1.138:1) recessed center olive-green tactical CRT
    "Z95_RADAR_RIGHT":  (286, 10,  502, 226),  # 216 x 216 (1.000:1) large upper-right circular cyan-blue radar scope
    "Z95_RADAR_LEFT":   (10,  254, 154, 398),  # 144 x 144 (1.000:1) compact upper-left circular cyan-blue radar pod
    "Z95_BROW_STRIP":   (164, 254, 384, 306),  # 220 x 52  (4.231:1) top glareshield twin cyan digital readouts + red reticle
    "Z95_RIGHT_GAUGE":  (394, 238, 434, 398),  # 40  x 160 (0.250:1) vertical segmented green/amber/red bar gauge beside main CRT
    "Z95_SIDE_BLUE_R":  (164, 316, 366, 404),  # 202 x 88  (2.295:1) starboard diagonal cyan-blue MFD sub-monitor
    "Z95_SIDE_LEFT_L":  (10,  408, 250, 502),  # 240 x 94  (2.553:1) port wall backlit warm-amber rocker cluster + blue rings
    "Z95_LOWER_AUX":    (260, 422, 502, 502),  # 242 x 80  (3.025:1) lower auxiliary backlit keypad / telemetry strip
}


# ==============================================================================
# ANALYTICAL Z-95 COCKPIT ENVELOPE PROFILE (FITS REAL z-95.glb CUTOUT!)
# Coordinate convention: Pilot eye at (0,0,0), +X right, +Y forward, +Z up
# Real exterior z-95.glb nose begins at Y = +1.18, Z_top = -0.30
# ==============================================================================

Y_ARCH = 0.575

def _sill_half_width(y):
    # Fuselage gunwale sill half-width along Y (-0.78 aft -> +1.16 fwd nose fairing)
    if y <= 0.35:
        t = max(0.0, min(1.0, (y + 0.78) / 1.13))
        return 0.515 + 0.040 * math.sin(t * math.pi * 0.85)
    t = max(0.0, min(1.0, (y - 0.35) / (1.16 - 0.35)))
    return 0.535 - 0.125 * (t ** 1.32)


def _sill_z(y):
    # Gunwale sill height along Y: slopes gently down forward into nose deck (-0.30 at Y=1.16)
    if y <= 0.45:
        t = max(0.0, min(1.0, (y + 0.78) / 1.23))
        return -0.195 - 0.025 * t
    t = max(0.0, min(1.0, (y - 0.45) / (1.16 - 0.45)))
    return -0.220 - 0.080 * (t ** 1.25)


def _crown_z(y):
    # Teardrop bubble dome crown height along Y
    # Peaks cleanly above pilot head (Z = +0.435 at Y = -0.05), curves over horseshoe arch
    # at Y = +0.58 (Z = +0.365) and flows smoothly down into nose fairing (Z = -0.290 at Y = +1.16)
    if y < -0.10:
        t = max(0.0, min(1.0, (-0.10 - y) / 0.68))
        return 0.435 - 0.145 * (t ** 1.85)
    t = max(0.0, min(1.0, (y + 0.10) / (1.16 + 0.10)))
    # Smooth super-elliptical teardrop nose profile
    return -0.290 + (0.435 - (-0.290)) * math.sqrt(max(0.0, 1.0 - (t ** 2.15)))


def _arch_point(y, frac, rad_inset=0.0):
    # frac in [0, 1]: 0 = port sill, 0.5 = crown, 1 = starboard sill
    hw = max(0.06, _sill_half_width(y) - rad_inset)
    sz = _sill_z(y)
    cz = max(sz + 0.015, _crown_z(y) - rad_inset)
    rz = cz - sz
    ang = math.pi * (1.0 - frac)
    # Slight horseshoe shoulder fullness so arch looks like Jedi: Survivor Z-95
    ca = math.cos(ang)
    sa = math.sin(ang)
    px = ca * hw * (1.0 + 0.045 * (sa ** 1.5) * (1.0 - abs(ca)))
    pz = sz + (sa ** 0.92) * rz
    return Vector((px, y, pz))


def _panel_basis(yaw_deg=0.0, tilt_deg=12.0, roll_deg=0.0):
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


def _basis_facing_eye(center, eye=Vector((0.0, 0.0, 0.0))):
    # Returns (right, up, fwd_away, normal_to_eye) cleanly aimed at pilot eye
    n_to_eye = (Vector(eye) - Vector(center)).normalized()
    fwd_away = -n_to_eye
    world_up = Vector((0.0, 0.0, 1.0))
    r_v = fwd_away.cross(world_up)
    if r_v.length < 1e-5:
        r_v = Vector((1.0, 0.0, 0.0))
    r_v.normalize()
    u_v = r_v.cross(fwd_away).normalized()
    return r_v, u_v, fwd_away, n_to_eye


# ==============================================================================
# 1. PROCEDURAL 2K / 1K / 512 PBR TEXTURE SYNTHESIS (NumPy + PIL)
#    ORM Packing: R = Ambient Occlusion, G = Roughness, B = Metallic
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
    # 2048x2048 Jedi: Survivor weathered dark gunmetal-slate aerospace alloy
    # Roughness 0.28..0.46 flats (0.18 scratches / 0.62 seams), Metallic 0.80..0.92
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=901)
    n2 = _fbm_noise(S, S, 5, seed=907)
    n3 = _fbm_noise(S, S, 4, seed=919)

    rng_b = np.random.default_rng(929)
    br = rng_b.normal(0.0, 1.0, (S, 80)).astype(np.float32)
    brush = np.asarray(
        Image.fromarray(np.clip(br * 44 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    sc_im = Image.new("L", (S, S), 0)
    sd = ImageDraw.Draw(sc_im)
    rng_s = np.random.default_rng(937)
    for _ in range(1800):
        x0 = int(rng_s.integers(0, S))
        y0 = int(rng_s.integers(0, S))
        ang = float(rng_s.uniform(0.0, math.pi * 2.0))
        ln = float(rng_s.uniform(12.0, 88.0))
        sd.line([(x0, y0), (int(x0 + math.cos(ang) * ln), int(y0 + math.sin(ang) * ln))],
                fill=int(rng_s.integers(90, 240)), width=1)

    panel_im = Image.new("L", (S, S), 216)
    edge_im = Image.new("L", (S, S), 0)
    crev_im = Image.new("L", (S, S), 0)
    pd = ImageDraw.Draw(panel_im)
    ed = ImageDraw.Draw(edge_im)
    cd = ImageDraw.Draw(crev_im)

    for k in range(0, S, 512):
        pd.line([(k, 0), (k, S)], fill=52, width=3)
        pd.line([(0, k), (S, k)], fill=52, width=3)
        cd.line([(k, 0), (k, S)], fill=190, width=8)
        cd.line([(0, k), (S, k)], fill=190, width=8)
        ed.line([(k + 3, 0), (k + 3, S)], fill=145, width=3)
        ed.line([(0, k + 3), (S, k + 3)], fill=145, width=3)

    for gy in range(0, S, 512):
        for gx in range(0, S, 512):
            pd.rectangle([gx + 36, gy + 36, gx + 476, gy + 240], outline=76, width=2)
            ed.rectangle([gx + 39, gy + 39, gx + 473, gy + 237], outline=125, width=2)
            for rx in (gx + 54, gx + 256, gx + 458):
                for ry in (gy + 54, gy + 222, gy + 458):
                    pd.ellipse([rx - 4, ry - 4, rx + 4, ry + 4], fill=48)
                    ed.ellipse([rx - 6, ry - 6, rx + 6, ry + 6], outline=130, width=1)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.3)), dtype=np.float32) / 255.0
    crev = np.asarray(crev_im.filter(ImageFilter.GaussianBlur(2.0)), dtype=np.float32) / 255.0
    scratches = np.asarray(sc_im.filter(ImageFilter.GaussianBlur(0.35)), dtype=np.float32) / 255.0

    wear = np.clip(edge * (0.30 + 1.05 * np.clip(n2 - 0.38, 0.0, 1.0)) + scratches * 0.42, 0.0, 1.0)
    grime = np.clip(crev * 0.72 + np.clip((n1 - 0.52) * 1.35, 0.0, 1.0) * 0.28, 0.0, 1.0)

    # Dark slate-gunmetal tone matching Jedi: Survivor Ref 0 & Ref 3
    base_r = 40.0 + (n1 - 0.5) * 14.0 + brush * 10.0 - grime * 12.0
    base_g = 45.0 + (n1 - 0.5) * 15.0 + brush * 10.0 - grime * 12.0
    base_b = 53.0 + (n1 - 0.5) * 17.0 + brush * 11.0 - grime * 11.0

    r = base_r * (1.0 - wear * 0.62) + 174.0 * (wear * 0.62)
    g = base_g * (1.0 - wear * 0.62) + 180.0 * (wear * 0.62)
    b = base_b * (1.0 - wear * 0.62) + 190.0 * (wear * 0.62)

    ao = np.clip(0.38 + 0.62 * panel, 0.28, 1.0)
    albedo_u8 = np.clip(np.stack([r * ao, g * ao, b * ao], axis=-1), 0, 255).astype(np.uint8)

    rough = 0.36 + (n2 - 0.5) * 0.14 + brush * 0.06
    rough = rough * (1.0 - grime * 0.76) + 0.60 * (grime * 0.76)
    rough = rough * (1.0 - wear * 0.58) + 0.22 * (wear * 0.58)
    rough = np.clip(rough, 0.22, 0.62)

    metal = 0.82 + (n3 - 0.5) * 0.08 - grime * 0.22
    metal = metal * (1.0 - wear) + 0.94 * wear
    metal = np.clip(metal, 0.52, 0.94)

    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    height = panel * 0.55 + n2 * 0.18 + brush * 0.14 + n3 * 0.08 - scratches * 0.16
    normal_u8 = _height_to_normal(height, strength=3.2)

    return (
        _save_tex(albedo_u8, "z95_gunmetal_col.jpg", quality=92),
        _save_tex(orm, "z95_gunmetal_orm.jpg", quality=90),
        _save_tex(normal_u8, "z95_gunmetal_nrm.png", is_png=True),
    )


def _gen_brushed_steel_1k():
    # 1024x1024 brushed bare titanium/steel fasteners, toggles, collars, pedals
    S = 1024
    n1 = _fbm_noise(S, S, 4, seed=811)
    rng = np.random.default_rng(821)
    st = rng.normal(0.0, 1.0, (S, 48)).astype(np.float32)
    streak = np.asarray(
        Image.fromarray(np.clip(st * 48 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5
    st2 = rng.normal(0.0, 1.0, (S, 128)).astype(np.float32)
    fine_s = np.asarray(
        Image.fromarray(np.clip(st2 * 42 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    v = np.clip(174.0 + streak * 34.0 + fine_s * 16.0 + (n1 - 0.5) * 16.0, 102, 238)
    col_u8 = np.stack([v * 0.96, v * 0.99, v * 1.04], axis=-1).clip(0, 255).astype(np.uint8)
    rough = np.clip(0.24 + streak * 0.07 + fine_s * 0.05 + (n1 - 0.5) * 0.06, 0.18, 0.34)
    metal = np.clip(0.94 + streak * 0.02, 0.90, 0.97)
    orm = np.stack([np.full((S, S), 244, dtype=np.uint8),
                    (rough * 255.0).astype(np.uint8),
                    (metal * 255.0).astype(np.uint8)], axis=-1)
    nrm_u8 = _height_to_normal(0.5 + streak * 0.42 + fine_s * 0.24 + n1 * 0.12, strength=2.6)
    return (
        _save_tex(col_u8, "z95_steel_col.jpg", quality=92),
        _save_tex(orm, "z95_steel_orm.jpg", quality=90),
        _save_tex(nrm_u8, "z95_steel_nrm.png", is_png=True),
    )


def _gen_dark_abs_512():
    # 512x512 satin molded dark ABS/composite cockpit plastic (roughness 0.34..0.50, metallic 0.06)
    S = 512
    n1 = _fbm_noise(S, S, 4, seed=411)
    rng = np.random.default_rng(421)
    stipple = rng.normal(0.0, 1.0, (S, S)).astype(np.float32) * 0.08
    stipple_im = Image.fromarray(np.clip((stipple + 0.5) * 255, 0, 255).astype(np.uint8))
    stipple = np.asarray(stipple_im.filter(ImageFilter.GaussianBlur(0.55)), dtype=np.float32) / 255.0 - 0.5

    r = np.clip(23.0 + (n1 - 0.5) * 9.0 + stipple * 8.0, 12, 42)
    g = np.clip(25.0 + (n1 - 0.5) * 9.0 + stipple * 8.0, 14, 45)
    b = np.clip(29.0 + (n1 - 0.5) * 10.0 + stipple * 8.0, 16, 50)
    col_u8 = np.stack([r, g, b], axis=-1).astype(np.uint8)
    rough = np.clip(0.41 + (n1 - 0.5) * 0.12 + stipple * 0.12, 0.34, 0.52)
    metal = np.full((S, S), 0.06, dtype=np.float32)
    orm = np.stack([np.full((S, S), 240, dtype=np.uint8),
                    (rough * 255.0).astype(np.uint8),
                    (metal * 255.0).astype(np.uint8)], axis=-1)
    nrm_u8 = _height_to_normal(0.5 + stipple * 0.55 + n1 * 0.18, strength=2.2)
    return (
        _save_tex(col_u8, "z95_abs_col.jpg", quality=92),
        _save_tex(orm, "z95_abs_orm.jpg", quality=90),
        _save_tex(nrm_u8, "z95_abs_nrm.png", is_png=True),
    )


def _gen_teal_alloy_512():
    # 512x512 weathered Republic industrial teal bands (forward 3-canister avionics bay)
    S = 512
    n1 = _fbm_noise(S, S, 4, seed=511)
    n2 = _fbm_noise(S, S, 4, seed=523)
    chip = np.clip((n2 - 0.62) * 3.6, 0.0, 1.0)
    r = (40.0 + (n1 - 0.5) * 16.0) * (1.0 - chip * 0.7) + 158.0 * (chip * 0.7)
    g = (112.0 + (n1 - 0.5) * 20.0) * (1.0 - chip * 0.7) + 164.0 * (chip * 0.7)
    b = (118.0 + (n1 - 0.5) * 20.0) * (1.0 - chip * 0.7) + 170.0 * (chip * 0.7)
    col_u8 = np.clip(np.stack([r, g, b], axis=-1), 0, 255).astype(np.uint8)
    rough = np.clip(0.38 + (n1 - 0.5) * 0.14 - chip * 0.16, 0.20, 0.56)
    metal = np.clip(0.32 + chip * 0.58, 0.25, 0.90)
    orm = np.stack([np.full((S, S), 235, dtype=np.uint8),
                    (rough * 255.0).astype(np.uint8),
                    (metal * 255.0).astype(np.uint8)], axis=-1)
    nrm_u8 = _height_to_normal(0.5 + n1 * 0.25 - chip * 0.22, strength=2.4)
    return (
        _save_tex(col_u8, "z95_teal_col.jpg", quality=92),
        _save_tex(orm, "z95_teal_orm.jpg", quality=90),
        _save_tex(nrm_u8, "z95_teal_nrm.png", is_png=True),
    )


def _gen_navy_leather_1k():
    # 1024x1024 Jedi: Survivor Ref 3 worn dark navy-blue crinkled headrest leather!
    # Features deep organic crinkles, subtle polished high spots (rough 0.36) and matte creases (rough 0.62)
    S = 1024
    n1 = _fbm_noise(S, S, 5, seed=701)
    n2 = _fbm_noise(S, S, 5, seed=709)
    n3 = _fbm_noise(S, S, 6, seed=719)

    # Organic crinkled leather ridges via folded noise + fine pebble cells
    crinkle = np.abs(n2 - 0.5) * 2.0
    crinkle = np.power(np.clip(crinkle, 0.0, 1.0), 0.62)
    wrinkle2 = np.abs(n3 - 0.48) * 2.0
    wrinkle2 = np.power(np.clip(wrinkle2, 0.0, 1.0), 0.75)
    height = crinkle * 0.56 + wrinkle2 * 0.28 + n1 * 0.16

    wear_hi = np.clip((height - 0.55) * 2.2, 0.0, 1.0)
    crease = np.clip((0.35 - height) * 2.4, 0.0, 1.0)

    r = np.clip(24.0 + wear_hi * 24.0 - crease * 12.0 + (n1 - 0.5) * 8.0, 10, 72)
    g = np.clip(39.0 + wear_hi * 30.0 - crease * 16.0 + (n1 - 0.5) * 10.0, 16, 94)
    b = np.clip(58.0 + wear_hi * 36.0 - crease * 20.0 + (n1 - 0.5) * 12.0, 24, 122)
    col_u8 = np.stack([r, g, b], axis=-1).astype(np.uint8)

    ao = np.clip(0.55 + 0.45 * height, 0.35, 1.0)
    rough = np.clip(0.54 - wear_hi * 0.18 + crease * 0.12 + (n1 - 0.5) * 0.06, 0.34, 0.66)
    metal = np.zeros((S, S), dtype=np.float32)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    nrm_u8 = _height_to_normal(height, strength=4.2)
    return (
        _save_tex(col_u8, "z95_navy_leather_col.jpg", quality=92),
        _save_tex(orm, "z95_navy_leather_orm.jpg", quality=90),
        _save_tex(nrm_u8, "z95_navy_leather_nrm.png", is_png=True),
    )


def _gen_seat_fabric_512():
    # 512x512 ribbed woven charcoal seat fabric (Ref 0 backrest pads)
    S = 512
    n1 = _fbm_noise(S, S, 4, seed=751)
    yy, xx = np.mgrid[0:S, 0:S]
    twill = 0.5 + 0.5 * np.sin((xx + yy) * (2.0 * math.pi / 6.0)) * np.sin((xx - yy) * (2.0 * math.pi / 6.0))
    rib = 0.5 + 0.5 * np.sin(yy * (2.0 * math.pi / 64.0))
    height = twill * 0.35 + rib * 0.45 + n1 * 0.20

    base = 28.0 + rib * 10.0 + twill * 6.0 + (n1 - 0.5) * 8.0
    col_u8 = np.clip(np.stack([base * 0.94, base * 0.98, base * 1.08], axis=-1), 12, 68).astype(np.uint8)
    ao = np.clip(0.58 + 0.42 * rib, 0.42, 1.0)
    rough = np.clip(0.76 - rib * 0.08 + (n1 - 0.5) * 0.08, 0.64, 0.88)
    metal = np.zeros((S, S), dtype=np.float32)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    nrm_u8 = _height_to_normal(height, strength=3.4)
    return (
        _save_tex(col_u8, "z95_fabric_col.jpg", quality=90),
        _save_tex(orm, "z95_fabric_orm.jpg", quality=88),
        _save_tex(nrm_u8, "z95_fabric_nrm.png", is_png=True),
    )


def _gen_rubber_hose_512():
    # 512x512 textured matte-satin rubber conduit skin (roughness 0.52..0.68, metallic 0.04)
    S = 512
    n1 = _fbm_noise(S, S, 4, seed=773)
    rng = np.random.default_rng(787)
    gr = rng.normal(0.0, 1.0, (S, S)).astype(np.float32) * 0.06
    v = np.clip(20.0 + (n1 - 0.5) * 8.0 + gr * 12.0, 10, 38)
    col_u8 = np.stack([v * 0.96, v * 0.99, v * 1.05], axis=-1).astype(np.uint8)
    rough = np.clip(0.58 + (n1 - 0.5) * 0.14, 0.50, 0.68)
    metal = np.full((S, S), 0.04, dtype=np.float32)
    orm = np.stack([np.full((S, S), 232, dtype=np.uint8),
                    (rough * 255.0).astype(np.uint8),
                    (metal * 255.0).astype(np.uint8)], axis=-1)
    nrm_u8 = _height_to_normal(0.5 + n1 * 0.30 + gr * 0.35, strength=2.0)
    return (
        _save_tex(col_u8, "z95_rubber_col.jpg", quality=90),
        _save_tex(orm, "z95_rubber_orm.jpg", quality=88),
        _save_tex(nrm_u8, "z95_rubber_nrm.png", is_png=True),
    )


def _gen_z95_hud_preview_512():
    # 512x512 crisp high-contrast static preview matching Jedi: Survivor Z-95 HUD_RECTS
    # Replaced at runtime in Godot by the live SubViewport texture!
    S = 512
    im = Image.new("RGB", (S, S), (6, 8, 12))
    dr = ImageDraw.Draw(im)
    f_big = _load_pil_font(20)
    f_med = _load_pil_font(14)
    f_sm = _load_pil_font(10)

    # 1. Z95_MAIN_CRT (10, 10, 274, 242): Olive-green tactical CRT (Ref 1 & Ref 3!)
    x0, y0, x1, y1 = HUD_RECTS["Z95_MAIN_CRT"]
    dr.rectangle([x0, y0, x1, y1], fill=(16, 30, 18), outline=(92, 138, 66), width=3)
    # Left tactical funnel box
    fx0, fy0, fx1, fy1 = x0 + 12, y0 + 14, x0 + 178, y1 - 14
    dr.rectangle([fx0, fy0, fx1, fy1], fill=(22, 42, 22), outline=(176, 198, 102), width=2)
    # Perspective tunnel grid lines (olive/yellow-green)
    fcx, fcy = (fx0 + fx1) // 2, fy0 + 52
    for gx in range(fx0 + 14, fx1, 20):
        dr.line([(gx, fy0 + 4), (gx, fy1 - 4)], fill=(66, 104, 48), width=1)
    for gy in range(fy0 + 16, fy1, 18):
        dr.line([(fx0 + 4, gy), (fx1 - 4, gy)], fill=(66, 104, 48), width=1)
    # Perspective trapezoid walls
    dr.line([(fx0 + 16, fy0 + 4), (fx0 + 16, fy1 - 4)], fill=(198, 214, 122), width=2)
    dr.line([(fx1 - 16, fy0 + 4), (fx1 - 16, fy1 - 4)], fill=(198, 214, 122), width=2)
    # Translucent-style red targeting threat cone
    dr.polygon([(fcx, fcy), (fx0 + 26, fy1 - 8), (fx1 - 26, fy1 - 8)], fill=(116, 18, 16), outline=(228, 54, 42))
    # Bright white target fighter silhouette at apex
    dr.line([(fcx - 14, fcy), (fcx + 14, fcy)], fill=(238, 248, 212), width=3)
    dr.line([(fcx, fcy - 10), (fcx, fcy + 8)], fill=(238, 248, 212), width=2)
    dr.polygon([(fx0 + 40, fy0 + 30), (fx0 + 48, fy0 + 18), (fx0 + 56, fy0 + 30)], outline=(234, 242, 186), width=2)
    # Three bright red TIE silhouettes in lower funnel
    for tx, ty in [(fcx - 28, fy1 - 36), (fcx + 28, fy1 - 36), (fcx, fy1 - 18)]:
        dr.line([(tx - 10, ty - 8), (tx - 10, ty + 8)], fill=(255, 62, 46), width=3)
        dr.line([(tx + 10, ty - 8), (tx + 10, ty + 8)], fill=(255, 62, 46), width=3)
        dr.line([(tx - 10, ty), (tx + 10, ty)], fill=(255, 62, 46), width=2)
        dr.ellipse([tx - 4, ty - 4, tx + 4, ty + 4], fill=(255, 86, 62))
    # Right tactical sub-column inside CRT
    rx0, rx1 = fx1 + 10, x1 - 12
    rcx = (rx0 + rx1) // 2
    dr.rectangle([rx0, fy0, rx1, fy1], fill=(18, 34, 20), outline=(84, 124, 58), width=1)
    dr.ellipse([rx0 + 8, fy0 + 6, rx0 + 16, fy0 + 14], fill=(246, 56, 38))
    dr.rectangle([rx0 + 22, fy0 + 8, rx1 - 8, fy0 + 13], fill=(246, 178, 42))
    # Upper red circular target icon
    dr.ellipse([rcx - 22, fy0 + 30, rcx + 22, fy0 + 74], fill=(96, 16, 14), outline=(244, 62, 42), width=3)
    dr.polygon([(rcx - 11, fy0 + 42), (rcx + 11, fy0 + 42), (rcx, fy0 + 64)], outline=(246, 224, 112), width=2)
    # Mid vertical scale line
    dr.line([(rcx, fy0 + 82), (rcx, fy1 - 60)], fill=(120, 174, 82), width=2)
    dr.ellipse([rcx - 8, fy0 + 102, rcx + 8, fy0 + 118], outline=(168, 214, 112), width=2)
    # Lower circular weapon/shield ring icon
    dr.ellipse([rcx - 22, fy1 - 52, rcx + 22, fy1 - 8], fill=(84, 20, 16), outline=(238, 174, 48), width=3)
    dr.ellipse([rcx - 13, fy1 - 43, rcx + 13, fy1 - 17], outline=(246, 232, 138), width=2)
    dr.line([(rcx - 10, fy1 - 38), (rcx + 10, fy1 - 22)], fill=(246, 232, 138), width=2)
    dr.line([(rcx - 10, fy1 - 22), (rcx + 10, fy1 - 38)], fill=(246, 232, 138), width=2)

    # 2. Z95_RADAR_RIGHT (286, 10, 502, 226): Large circular cyan-blue tactical radar (Ref 1 & 3!)
    x0, y0, x1, y1 = HUD_RECTS["Z95_RADAR_RIGHT"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    rad = (x1 - x0) // 2 - 4
    dr.rectangle([x0, y0, x1, y1], fill=(8, 34, 82))
    dr.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(14, 58, 134), outline=(86, 224, 255), width=4)
    for r_f in (0.78, 0.56, 0.34, 0.14):
        rr = int(rad * r_f)
        dr.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=(48, 158, 238), width=2)
    # Diagonal tactical sweep lines & contour sector arcs
    dr.line([(cx - rad + 8, cy - 22), (cx + rad - 8, cy + 28)], fill=(122, 242, 255), width=3)
    dr.line([(cx - 30, cy - rad + 10), (cx + 24, cy + rad - 10)], fill=(122, 242, 255), width=3)
    dr.line([(cx - 68, cy + 56), (cx + 76, cy - 42)], fill=(66, 186, 248), width=2)
    dr.arc([cx - 64, cy - 48, cx + 88, cy + 92], 12, 165, fill=(76, 214, 255), width=2)
    dr.arc([cx - 86, cy - 72, cx + 44, cy + 54], 195, 345, fill=(58, 184, 244), width=2)
    # Glowing target blips & X threat pips
    for bx, by in [(cx - 52, cy - 38), (cx + 58, cy - 24), (cx + 26, cy + 52), (cx - 18, cy + 62)]:
        dr.line([(bx - 6, by - 6), (bx + 6, by + 6)], fill=(168, 248, 255), width=2)
        dr.line([(bx - 6, by + 6), (bx + 6, by - 6)], fill=(168, 248, 255), width=2)
    for bx, by in [(cx - 32, cy - 12), (cx + 16, cy - 46), (cx + 42, cy + 12)]:
        dr.ellipse([bx - 5, by - 5, bx + 5, by + 5], fill=(162, 246, 255))

    # 3. Z95_RADAR_LEFT (10, 254, 154, 398): Compact upper-left circular blue radar pod
    x0, y0, x1, y1 = HUD_RECTS["Z95_RADAR_LEFT"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    rad = (x1 - x0) // 2 - 4
    dr.rectangle([x0, y0, x1, y1], fill=(8, 30, 76))
    dr.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(12, 48, 122), outline=(74, 214, 255), width=4)
    for r_f in (0.74, 0.48, 0.24):
        rr = int(rad * r_f)
        dr.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=(46, 152, 236), width=2)
    dr.line([(cx - rad + 8, cy), (cx + rad - 8, cy)], fill=(108, 234, 255), width=2)
    dr.line([(cx, cy - rad + 8), (cx, cy + rad - 8)], fill=(108, 234, 255), width=2)
    dr.line([(cx - 44, cy - 42), (cx + 44, cy + 42)], fill=(64, 186, 248), width=2)
    dr.ellipse([cx + 16, cy - 22, cx + 26, cy - 12], fill=(182, 248, 255))
    dr.ellipse([cx - 28, cy + 12, cx - 20, cy + 20], fill=(126, 234, 255))

    # 4. Z95_BROW_STRIP (164, 254, 384, 306): Twin cyan numeric readouts 0310 / 7891 + red reticle!
    x0, y0, x1, y1 = HUD_RECTS["Z95_BROW_STRIP"]
    dr.rectangle([x0, y0, x1, y1], fill=(10, 14, 18), outline=(56, 82, 104), width=2)
    # Left twin cyan numeric box
    dr.rectangle([x0 + 6, y0 + 5, x0 + 136, y1 - 5], fill=(12, 42, 86), outline=(72, 212, 255), width=2)
    dr.line([(x0 + 8, (y0 + y1) // 2), (x0 + 134, (y0 + y1) // 2)], fill=(48, 146, 218), width=1)
    dr.text((x0 + 20, y0 + 4), "0310", fill=(154, 244, 255), font=f_big)
    dr.text((x0 + 20, y0 + 25), "7891", fill=(116, 228, 255), font=f_big)
    # Middle micro amber/cyan bars
    dr.rectangle([x0 + 142, y0 + 8, x0 + 166, y0 + 20], fill=(246, 168, 42))
    dr.rectangle([x0 + 142, y0 + 26, x0 + 166, y0 + 42], fill=(42, 186, 246))
    # Right red reticle pip box
    rx0, ry0, rx1, ry1 = x0 + 174, y0 + 6, x1 - 6, y1 - 6
    rcx, rcy = (rx0 + rx1) // 2, (ry0 + ry1) // 2
    dr.rectangle([rx0, ry0, rx1, ry1], fill=(42, 10, 12), outline=(228, 64, 48), width=2)
    dr.line([(rcx - 12, rcy), (rcx + 12, rcy)], fill=(255, 86, 62), width=2)
    dr.line([(rcx, rcy - 12), (rcx, rcy + 12)], fill=(255, 86, 62), width=2)
    dr.ellipse([rcx - 6, rcy - 6, rcx + 6, rcy + 6], outline=(255, 162, 92), width=2)

    # 5. Z95_RIGHT_GAUGE (394, 238, 434, 398): Vertical green/amber/red segmented bar gauge
    x0, y0, x1, y1 = HUD_RECTS["Z95_RIGHT_GAUGE"]
    dr.rectangle([x0, y0, x1, y1], fill=(12, 16, 14), outline=(78, 102, 74), width=2)
    segs = 14
    bar_h = (y1 - y0 - 16) // segs
    for si in range(segs):
        by1 = y1 - 8 - si * bar_h
        by0 = by1 - bar_h + 3
        if si < 4:
            col = (242, 54, 42)
        elif si < 8:
            col = (246, 184, 44)
        elif si < 12:
            col = (94, 236, 98)
        else:
            col = (34, 62, 36)
        dr.rectangle([x0 + 7, by0, x1 - 7, by1], fill=col)

    # 6. Z95_SIDE_BLUE_R (164, 316, 384, 412): Starboard cyan-blue MFD sub-monitor
    x0, y0, x1, y1 = HUD_RECTS["Z95_SIDE_BLUE_R"]
    dr.rectangle([x0, y0, x1, y1], fill=(10, 34, 78), outline=(72, 204, 255), width=3)
    for gx in range(x0 + 14, x1 - 8, 22):
        dr.line([(gx, y0 + 6), (gx, y1 - 6)], fill=(24, 78, 148), width=1)
    for gy in range(y0 + 16, y1 - 6, 18):
        dr.line([(x0 + 6, gy), (x1 - 6, gy)], fill=(24, 78, 148), width=1)
    # Cyan vector waveform + ship power telemetry columns
    pts = []
    for k in range(12):
        px = x0 + 12 + k * 10
        py = y0 + 48 + int(22 * math.sin(k * 0.85))
        pts.append((px, py))
    dr.line(pts, fill=(134, 242, 255), width=3)
    for ci in range(5):
        bx0 = x0 + 136 + ci * 15
        bh = 22 + ((ci * 17) % 48)
        dr.rectangle([bx0, y1 - 12 - bh, bx0 + 10, y1 - 12],
                     fill=(92, 228, 255) if ci < 4 else (246, 184, 52))
    dr.text((x0 + 12, y0 + 8), "SYS-95 ION", fill=(168, 244, 255), font=f_sm)

    # 7. Z95_SIDE_LEFT_L (10, 408, 250, 502): Port warm-amber rockers + glowing blue rings (Ref 3!)
    x0, y0, x1, y1 = HUD_RECTS["Z95_SIDE_LEFT_L"]
    dr.rectangle([x0, y0, x1, y1], fill=(14, 18, 24), outline=(58, 72, 88), width=2)
    # Left panel: 3 glowing pale-blue/white circular ring gauges + amber LED row
    for ci in range(3):
        rcx = x0 + 26 + ci * 32
        rcy = y0 + 64
        dr.ellipse([rcx - 11, rcy - 11, rcx + 11, rcy + 11], fill=(14, 24, 42), outline=(146, 224, 255), width=3)
        dr.ellipse([rcx - 4, rcy - 4, rcx + 4, rcy + 4], fill=(42, 118, 198))
    for di in range(8):
        dx = x0 + 14 + di * 12
        dr.ellipse([dx, y0 + 16, dx + 6, y0 + 22], fill=(255, 174, 48) if di < 5 else (76, 198, 255))
    # Right panel: crisp warm-amber backlit square rocker buttons (2 rows x 3 cols)
    for r_i in range(2):
        for c_i in range(3):
            bx0 = x0 + 124 + c_i * 38
            by0 = y0 + 14 + r_i * 38
            lit = not (r_i == 1 and c_i == 2)
            bg = (248, 152, 32) if lit else (38, 46, 56)
            bd = (255, 222, 134) if lit else (84, 96, 110)
            dr.rectangle([bx0, by0, bx0 + 30, by0 + 28], fill=bg, outline=bd, width=2)
            if lit:
                dr.rectangle([bx0 + 9, by0 + 8, bx0 + 21, by0 + 20], outline=(82, 32, 8), width=2)

    # 8. Z95_LOWER_AUX (260, 422, 502, 502): Backlit 4x3 keypad + telemetry status strip
    x0, y0, x1, y1 = HUD_RECTS["Z95_LOWER_AUX"]
    dr.rectangle([x0, y0, x1, y1], fill=(12, 16, 22), outline=(56, 74, 92), width=2)
    # 4x3 backlit square tactile keys on left
    for r_i in range(3):
        for c_i in range(4):
            kx0 = x0 + 10 + c_i * 28
            ky0 = y0 + 10 + r_i * 21
            col = (248, 168, 46) if (r_i + c_i) % 3 == 0 else ((68, 196, 255) if (r_i == 2 and c_i > 1) else (44, 56, 68))
            dr.rectangle([kx0, ky0, kx0 + 22, ky0 + 16], fill=col, outline=(120, 146, 168), width=1)
    # Right dual status telemetry bars
    dr.rectangle([x0 + 130, y0 + 12, x1 - 10, y0 + 32], fill=(16, 44, 88), outline=(74, 208, 255), width=2)
    dr.text((x0 + 138, y0 + 15), "WPNS 95%", fill=(154, 242, 255), font=f_med)
    for si in range(6):
        sx0 = x0 + 132 + si * 17
        col = (248, 168, 44) if si < 4 else (92, 232, 118)
        dr.rectangle([sx0, y0 + 42, sx0 + 12, y1 - 12], fill=col)

    return _save_tex(np.asarray(im, dtype=np.uint8), "z95_hud_preview_512.png", is_png=True)


# ==============================================================================
# 2. BLENDER 5.3.1 PBR MATERIAL BUILDER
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
    abs_c, abs_orm, abs_n = _gen_dark_abs_512()
    tel_c, tel_orm, tel_n = _gen_teal_alloy_512()
    lth_c, lth_orm, lth_n = _gen_navy_leather_1k()
    fab_c, fab_orm, fab_n = _gen_seat_fabric_512()
    rub_c, rub_orm, rub_n = _gen_rubber_hose_512()
    hud_p = _gen_z95_hud_preview_512()

    mats = {
        # 0: Dark Gunmetal Aerospace Alloy (2K)
        "gunmetal":      _make_pbr_mat("Z95_Gunmetal_Alloy", gun_c, gun_orm, gun_n,
                                       normal_strength=1.05, coat_weight=0.0, coat_rough=0.22, spec_ior=0.58),
        # 1: Brushed Bare Titanium / Steel (1K)
        "steel":         _make_pbr_mat("Z95_Brushed_Steel", stl_c, stl_orm, stl_n,
                                       normal_strength=0.88, coat_weight=0.0, coat_rough=0.12, spec_ior=0.64),
        # 2: Satin Molded Dark ABS / Composite Plastic (512)
        "dark_abs":      _make_pbr_mat("Z95_Dark_ABS", abs_c, abs_orm, abs_n,
                                       normal_strength=0.72, coat_weight=0.45, coat_rough=0.16, spec_ior=0.56),
        # 3: Weathered Republic Industrial Teal Banding (512)
        "teal_alloy":    _make_pbr_mat("Z95_Teal_Alloy", tel_c, tel_orm, tel_n,
                                       normal_strength=0.85, coat_weight=0.22, coat_rough=0.24, spec_ior=0.54),
        # 4: Worn Dark Navy-Blue Crinkled Headrest Leather (1K)
        "navy_leather":  _make_pbr_mat("Z95_Navy_Leather", lth_c, lth_orm, lth_n,
                                       normal_strength=1.22, coat_weight=0.18, coat_rough=0.28, spec_ior=0.54),
        # 5: Woven Ribbed Charcoal Seat Fabric (512)
        "seat_fabric":   _make_pbr_mat("Z95_Seat_Fabric", fab_c, fab_orm, fab_n,
                                       normal_strength=1.10, coat_weight=0.0, coat_rough=0.50, spec_ior=0.42),
        # 6: Corrugated Black Rubber Conduit Hose (512)
        "rubber_hose":   _make_pbr_mat("Z95_Rubber_Hose", rub_c, rub_orm, rub_n,
                                       normal_strength=0.75, coat_weight=0.14, coat_rough=0.34, spec_ior=0.52),
        # 7: Cobalt-Blue Stitched Seat Piping Trim
        "cobalt_piping": _make_solid_mat("Z95_Cobalt_Piping", (0.04, 0.14, 0.44),
                                         rough=0.34, metal=0.0, coat_weight=0.28, coat_rough=0.22, spec_ior=0.54),
        # 8: Vermilion Red-Orange Industrial Relays & Stick Fire Button
        "red_relay":     _make_solid_mat("Z95_Red_Relay", (0.72, 0.12, 0.04),
                                         rough=0.26, metal=0.05, coat_weight=0.55, coat_rough=0.12, spec_ior=0.58),
        # 9..13: Micro-LED Emissive Switch & Status Lenses
        "led_amber":     _make_solid_mat("Z95_LED_Amber", (0.94, 0.48, 0.04),
                                         rough=0.06, metal=0.0, emissive=(1.0, 0.56, 0.06), em_str=2.70,
                                         coat_weight=1.0, coat_rough=0.03, spec_ior=0.72),
        "led_cyan":      _make_solid_mat("Z95_LED_Cyan", (0.08, 0.62, 0.96),
                                         rough=0.06, metal=0.0, emissive=(0.14, 0.76, 1.0), em_str=2.80,
                                         coat_weight=1.0, coat_rough=0.03, spec_ior=0.72),
        "led_red":       _make_solid_mat("Z95_LED_Red", (0.86, 0.06, 0.04),
                                         rough=0.06, metal=0.0, emissive=(1.0, 0.08, 0.04), em_str=2.55,
                                         coat_weight=1.0, coat_rough=0.03, spec_ior=0.72),
        "led_green":     _make_solid_mat("Z95_LED_Green", (0.06, 0.80, 0.18),
                                         rough=0.06, metal=0.0, emissive=(0.10, 1.0, 0.24), em_str=2.50,
                                         coat_weight=1.0, coat_rough=0.03, spec_ior=0.72),
        "led_white":     _make_solid_mat("Z95_LED_White", (0.86, 0.94, 1.0),
                                         rough=0.08, metal=0.0, emissive=(0.82, 0.92, 1.0), em_str=2.10,
                                         coat_weight=1.0, coat_rough=0.04, spec_ior=0.68),
    }

    # Exact Godot Live HUD material: Z95_cockpit-HUD
    hud_mat = bpy.data.materials.new(name="Z95_cockpit-HUD")
    hud_mat.use_nodes = True
    nt = hud_mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex_h = nt.nodes.new("ShaderNodeTexImage")
    tex_h.image = bpy.data.images.load(hud_p, check_existing=True)
    tex_h.image.colorspace_settings.name = "sRGB"
    tex_h.image.pack()
    bsdf.inputs["Roughness"].default_value = 0.18
    bsdf.inputs["Metallic"].default_value = 0.0
    _set_bsdf_input(bsdf, "Coat Weight", 0.12)
    _set_bsdf_input(bsdf, "Coat Roughness", 0.14)
    _set_bsdf_input(bsdf, "Specular IOR Level", 0.20)
    bsdf.inputs["Emission Strength"].default_value = 2.45
    nt.links.new(tex_h.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex_h.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["hud"] = hud_mat

    # Exact Godot Canopy Glass material: Z95_CanopyGlass (ONLY name with Canopy/Glass!)
    g_mat = bpy.data.materials.new(name="Z95_CanopyGlass")
    g_mat.use_nodes = True
    g_bsdf = g_mat.node_tree.nodes.get("Principled BSDF")
    g_bsdf.inputs["Base Color"].default_value = (0.64, 0.78, 0.92, 1.0)
    g_bsdf.inputs["Roughness"].default_value = 0.03
    g_bsdf.inputs["Metallic"].default_value = 0.0
    _set_bsdf_input(g_bsdf, "Coat Weight", 1.0)
    _set_bsdf_input(g_bsdf, "Coat Roughness", 0.02)
    _set_bsdf_input(g_bsdf, "Specular IOR Level", 0.74)
    g_bsdf.inputs["Alpha"].default_value = 0.09
    g_mat.blend_method = "BLEND"
    mats["glass"] = g_mat
    return mats


def _opaque_mat_list(mats):
    return [
        mats["gunmetal"],       # 0
        mats["steel"],          # 1
        mats["dark_abs"],       # 2
        mats["teal_alloy"],     # 3
        mats["navy_leather"],   # 4
        mats["seat_fabric"],    # 5
        mats["rubber_hose"],    # 6
        mats["cobalt_piping"],  # 7
        mats["red_relay"],      # 8
        mats["led_amber"],      # 9
        mats["led_cyan"],       # 10
        mats["led_red"],        # 11
        mats["led_green"],      # 12
        mats["led_white"],      # 13
    ]


# ==============================================================================
# 3. XHIGH BMESH SCULPTING HELPERS (>= 24-36 SEGS, BEVELED, RIBBED, KNURLED)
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
                   bevel_w=0.0028, bevel_segs=2, mat_idx=0, uv_scale=2.6):
    prev = set(bm.faces)
    c_w = Vector(origin) + right * local_center[0] + fwd * local_center[1] + up * local_center[2]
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
        bc = min(bevel_caps, r0 * 0.28, r1 * 0.28)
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


def _add_profiled_ring(bm, center, right, up, normal_out, prof_rz, segs=36,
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
                       bevel_w=0.0024, bevel_segs=2, mat_idx=0, uv_scale=2.8):
    prev = set(bm.faces)
    v_back = [bm.verts.new(Vector(origin) + right * x + up * z + normal_out * z_back) for (x, z) in pts_2d]
    v_front = [bm.verts.new(Vector(origin) + right * x + up * z + normal_out * z_front) for (x, z) in pts_2d]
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
    ch = min(0.003, (hw_o - hw_i) * 0.35, (hh_o - hh_i) * 0.35)
    hw_c, hh_c = hw_o - ch, hh_o - ch

    c_out = [(-hw_o, -hh_o), (hw_o, -hh_o), (hw_o, hh_o), (-hw_o, hh_o)]
    c_chm = [(-hw_c, -hh_c), (hw_c, -hh_c), (hw_c, hh_c), (-hw_c, hh_c)]
    c_in  = [(-hw_i, -hh_i), (hw_i, -hh_i), (hw_i, hh_i), (-hw_i, hh_i)]

    prof_loops = [
        [bm.verts.new(c + right * x + up * z + normal_out * d_back) for (x, z) in c_out],
        [bm.verts.new(c + right * x + up * z + normal_out * (d_front - ch)) for (x, z) in c_out],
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


def _add_swept_profile(bm, spine_pts, ref_normals, prof_2d, mat_idx=0, cap_ends=True, uv_scale=1.8):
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
            v0 = (j / float(np_l)) * 0.65 + 0.10
            v1 = ((j + 1) / float(np_l)) * 0.65 + 0.10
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


def _add_tube_curve(bm, p0, p1, p2, p3, r_base=0.012, r_amp=0.0, ribs=0,
                    steps=40, segs=16, r_end=None, mat_idx=6, clamp_fracs=(), clamp_mat=1):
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
        ef = min(1.0, min(s * 12.0, (1.0 - s) * 12.0))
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
    _apply_box_uv(bm, scale=4.2, faces=faces)

    # Optional machined steel hose clamp bands along the curve
    for cf in clamp_fracs:
        cc = _eval_bezier(v0, v1, v2, v3, cf)
        ct = _eval_bezier_tan(v0, v1, v2, v3, cf).normalized()
        rc = r_base + (r_end - r_base) * cf + r_amp + 0.0022
        _add_cylinder(bm, cc - ct * 0.006, cc + ct * 0.006, rc, rc,
                      segs=max(16, segs), bevel_caps=0.0012, mat_idx=clamp_mat)
    return faces


def _add_hex_bolt(bm, pos, normal, r=0.0026, h=0.0020, mat_idx=1):
    c = Vector(pos)
    n = Vector(normal).normalized()
    _add_cylinder(bm, c - n * 0.0004, c + n * 0.0005, r * 1.32, r * 1.18,
                  segs=6, bevel_caps=0.0, mat_idx=mat_idx)
    _add_cylinder(bm, c + n * 0.0004, c + n * h, r, r * 0.84,
                  segs=6, bevel_caps=0.0, mat_idx=mat_idx)


def _add_knurled_dial(bm, center, normal, r=0.009, h=0.012, flutes=10, mat_metal=1, mat_cap=2):
    c = Vector(center)
    n = Vector(normal).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = ref.cross(n).normalized()
    v = n.cross(u).normalized()

    base_segs = 18 if r >= 0.008 else 14
    _add_cylinder(bm, c - n * 0.002, c + n * (h * 0.24), r * 1.18, r * 1.06,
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

    _add_cylinder(bm, c + n * (h * 0.82), c + n * h, r * 0.84, r * 0.70,
                  segs=base_segs, bevel_caps=0.0, mat_idx=mat_cap)
    _add_bevel_box(bm, c + n * (h + 0.0005), u, v, n,
                   (r * 0.18, 0.0, 0.0), (r * 0.52, 0.0016, r * 0.18),
                   bevel_w=0.0, bevel_segs=1, mat_idx=mat_metal)


def _add_toggle_switch(bm, pos, right, up, normal_out, tilt_up=True, guarded=False,
                       mat_metal=1, mat_guard=2, scale=1.0):
    tc = Vector(pos)
    n = normal_out.normalized()
    _add_cylinder(bm, tc - n * (0.0018 * scale), tc + n * (0.0028 * scale),
                  0.0042 * scale, 0.0036 * scale, segs=6, bevel_caps=0.0, mat_idx=mat_metal)
    _add_cylinder(bm, tc + n * (0.0026 * scale), tc + n * (0.0044 * scale),
                  0.0028 * scale, 0.0022 * scale, segs=12, bevel_caps=0.0, mat_idx=mat_metal)
    sgn = 1.0 if tilt_up else -1.0
    tip = tc + n * (0.0130 * scale) + up * (sgn * 0.0040 * scale)
    _add_cylinder(bm, tc + n * (0.0040 * scale), tip,
                  0.0014 * scale, 0.0023 * scale, segs=10, bevel_caps=0.0004 * scale, mat_idx=mat_metal)
    if guarded:
        for sx in (-1.0, 1.0):
            _add_bevel_box(bm, tc, right, up, -n,
                           (sx * 0.0054 * scale, -0.0055 * scale, 0.0),
                           (0.0016 * scale, 0.011 * scale, 0.011 * scale),
                           bevel_w=0.0004 * scale, bevel_segs=1, mat_idx=mat_guard)


def _add_glow_button(bm, pos, right, up, normal_out, w=0.014, h=0.012, d=0.006,
                     mat_bezel=2, mat_lens=9):
    c = Vector(pos)
    _add_bevel_box(bm, c, right, up, -normal_out, (0.0, -d * 0.35, 0.0),
                   (w + 0.004, d * 0.85, h + 0.004), bevel_w=0.0008, bevel_segs=1, mat_idx=mat_bezel)
    _add_bevel_box(bm, c, right, up, -normal_out, (0.0, -d * 0.82, 0.0),
                   (w, d * 0.55, h), bevel_w=0.0006, bevel_segs=1, mat_idx=mat_lens)


def _add_ring_gauge_led(bm, pos, normal_out, r=0.009, mat_ring=1, mat_glow=10, mat_core=2):
    c = Vector(pos)
    n = normal_out.normalized()
    _add_cylinder(bm, c - n * 0.001, c + n * 0.0042, r * 1.16, r * 1.04, segs=18, bevel_caps=0.0008, mat_idx=mat_ring)
    _add_cylinder(bm, c + n * 0.0038, c + n * 0.0056, r * 0.88, r * 0.84, segs=18, bevel_caps=0.0004, mat_idx=mat_glow)
    _add_cylinder(bm, c + n * 0.0052, c + n * 0.0062, r * 0.54, r * 0.50, segs=16, bevel_caps=0.0003, mat_idx=mat_core)


# ==============================================================================
# 4. STRUCTURAL ARCH, LONG SIDE RAILS, CORRUGATED HOSES & COCKPIT TUB
#    (Mesh: Z95_Structural_ArchTub - ZERO "canopy"/"glass"/"window" in name!)
# ==============================================================================

def _build_structural_arch_and_tub(mats):
    obj = _new_mesh_obj("Z95_Structural_ArchTub", _opaque_mat_list(mats))
    bm = bmesh.new()

    # ------------------------------------------------------------------
    # A. CURVED HORSESHOE FRONT ARCH (Y = +0.58, >= 36 arch segments!)
    #    Multi-layered: outer riveted gunmetal arch + inner chamfered rail +
    #    rubber gasket channel + fastener studs + twin overhead grab handles!
    # ------------------------------------------------------------------
    y_arch = Y_ARCH
    n_arch = 36
    arch_pts = []
    arch_norms = []
    for i in range(n_arch + 1):
        frac = i / float(n_arch)
        p = _arch_point(y_arch, frac, rad_inset=0.005)
        arch_pts.append(p)
        c_ref = Vector((0.0, y_arch, _sill_z(y_arch) - 0.06))
        arch_norms.append((p - c_ref).normalized())

    # Outer main beveled gunmetal horseshoe hoop (profile: u = along Y, v = radial out)
    hoop_prof = [
        (-0.028, -0.006), (-0.032,  0.006), (-0.022,  0.020),
        ( 0.022,  0.020), ( 0.032,  0.006), ( 0.028, -0.006),
        ( 0.018, -0.016), (-0.018, -0.016),
    ]
    _add_swept_profile(bm, arch_pts, arch_norms, hoop_prof, mat_idx=0, cap_ends=True, uv_scale=2.0)

    # Inner dark-ABS structural channel rib lining the underside of the horseshoe arch
    inner_arch_pts = [_arch_point(y_arch, i / float(n_arch), rad_inset=0.022) for i in range(n_arch + 1)]
    gasket_prof = [
        (-0.015, -0.006), (-0.018,  0.004), ( 0.018,  0.004),
        ( 0.015, -0.006), ( 0.008, -0.011), (-0.008, -0.011),
    ]
    _add_swept_profile(bm, inner_arch_pts, arch_norms, gasket_prof, mat_idx=2, cap_ends=True, uv_scale=3.0)

    # Rivets / machined steel flange bolts & clamping brackets around the horseshoe arch
    for bi in range(2, n_arch - 1, 3):
        p = inner_arch_pts[bi]
        n_in = -arch_norms[bi]
        _add_hex_bolt(bm, p + Vector((0.0, -0.012, 0.0)) + n_in * 0.006,
                      (Vector((0.0, -0.8, 0.0)) + n_in * 0.6).normalized(), r=0.0032, h=0.0024, mat_idx=1)
        if bi in (6, 12, 24, 30):
            # Machined arch clamp collar blocks
            tan = (inner_arch_pts[bi + 1] - inner_arch_pts[bi - 1]).normalized()
            u_b = tan.cross(arch_norms[bi]).normalized()
            _add_bevel_box(bm, p, tan, arch_norms[bi], u_b, (0.0, 0.0, -0.004),
                           (0.026, 0.044, 0.018), bevel_w=0.0022, bevel_segs=2, mat_idx=1)

    # Twin overhead sculpted grab handles on the upper flanks of the horseshoe arch
    for side in (-1.0, 1.0):
        f0 = 0.25 if side < 0 else 0.75
        f1 = 0.35 if side < 0 else 0.65
        pa = _arch_point(y_arch, f0, rad_inset=0.024)
        pb = _arch_point(y_arch, f1, rad_inset=0.024)
        pm = _arch_point(y_arch, (f0 + f1) * 0.5, rad_inset=0.052)
        _add_tube_curve(bm, pa + Vector((0, -0.010, 0)), pm + Vector((0, -0.014, 0)),
                        pm + Vector((0, -0.014, 0)), pb + Vector((0, -0.010, 0)),
                        r_base=0.0062, steps=14, segs=12, mat_idx=1)

    # ------------------------------------------------------------------
    # B. REAR CURVED BULKHEAD ARCH (Y = -0.74, 32 segs)
    # ------------------------------------------------------------------
    y_rear = -0.74
    n_rear = 32
    rear_pts, rear_norms = [], []
    for i in range(n_rear + 1):
        frac = i / float(n_rear)
        p = _arch_point(y_rear, frac, rad_inset=0.004)
        rear_pts.append(p)
        rear_norms.append((p - Vector((0.0, y_rear, -0.26))).normalized())
    rear_prof = [
        (-0.045, -0.012), (-0.048,  0.016), (-0.025,  0.028),
        ( 0.025,  0.028), ( 0.042,  0.012), ( 0.038, -0.018),
        ( 0.016, -0.028), (-0.016, -0.028),
    ]
    _add_swept_profile(bm, rear_pts, rear_norms, rear_prof, mat_idx=0, cap_ends=True, uv_scale=1.8)

    # ------------------------------------------------------------------
    # C. TWIN LONG SIDE RAILS (UPPER-MID + LOWER SILL) & FORWARD NOSE FAIRING
    #    Exact Jedi: Survivor Ref 0, Ref 2 & Ref 3 architecture!
    # ------------------------------------------------------------------
    rail_ys_aft = [-0.74, -0.58, -0.40, -0.20, 0.00, 0.20, 0.40, 0.575]
    rail_ys_fwd = [0.575, 0.68, 0.78, 0.88, 0.98, 1.08, 1.155]
    for side in (-1.0, 1.0):
        # 1. Mid-height longitudinal side bow rail (Ref 0 & Ref 3 signature side frame bar!)
        #    Sits at frac ~ 0.14 (left) / 0.86 (right), well clear of center sightline!
        frac_mid = 0.145 if side < 0 else 0.855
        mid_pts = [_arch_point(yy, frac_mid, rad_inset=0.008) for yy in rail_ys_aft]
        mid_norms = [Vector((side * 0.82, 0.0, 0.57)).normalized() for _ in rail_ys_aft]
        mid_prof = [
            (-0.015, -0.016), (-0.018,  0.006), (-0.008,  0.017),
            ( 0.014,  0.017), ( 0.020,  0.004), ( 0.016, -0.014),
        ]
        _add_swept_profile(bm, mid_pts, mid_norms, mid_prof, mat_idx=0, cap_ends=True, uv_scale=2.0)

        # Forward extension of mid side bow tapering down into front windshield collar (Ref 1 & Ref 2!)
        fwd_rail_pts = []
        fwd_rail_norms = []
        for idx, yy in enumerate(rail_ys_fwd):
            t = idx / float(len(rail_ys_fwd) - 1)
            f_cur = (0.145 * (1.0 - t * 0.68)) if side < 0 else (1.0 - 0.145 * (1.0 - t * 0.68))
            fwd_rail_pts.append(_arch_point(yy, f_cur, rad_inset=0.008))
            fwd_rail_norms.append(Vector((side * 0.78, 0.25, 0.56)).normalized())
        fwd_rail_prof = [
            (-0.013, -0.013), (-0.015,  0.005), (-0.007,  0.014),
            ( 0.012,  0.014), ( 0.016,  0.003), ( 0.012, -0.012),
        ]
        _add_swept_profile(bm, fwd_rail_pts, fwd_rail_norms, fwd_rail_prof, mat_idx=0, cap_ends=True, uv_scale=2.2)

        # Brushed steel machined coupling sleeve at the horseshoe arch junction (Ref 1 upper-left!)
        jct = _arch_point(y_arch, frac_mid, rad_inset=0.014)
        _add_cylinder(bm, jct + Vector((0, -0.048, -0.004)), jct + Vector((0, 0.048, -0.008)),
                      0.020, 0.018, segs=24, bevel_caps=0.0022, mat_idx=1)
        _add_cylinder(bm, jct + Vector((0, -0.018, -0.005)), jct + Vector((0, 0.018, -0.006)),
                      0.025, 0.025, segs=24, bevel_caps=0.0020, mat_idx=0)

        # 2. Signature CORRUGATED FLEXIBLE AIR/POWER HOSE hugging underside of each side rail! (Ref 3!)
        p_h0 = _arch_point(-0.68, frac_mid, rad_inset=0.032) + Vector((0.0, 0.0, -0.022))
        p_h1 = _arch_point(-0.22, frac_mid, rad_inset=0.034) + Vector((0.0, 0.0, -0.024))
        p_h2 = _arch_point( 0.24, frac_mid, rad_inset=0.034) + Vector((0.0, 0.0, -0.024))
        p_h3 = _arch_point( 0.56, frac_mid, rad_inset=0.032) + Vector((0.0, 0.0, -0.022))
        _add_tube_curve(bm, p_h0, p_h1, p_h2, p_h3, r_base=0.0145, r_amp=0.0030, ribs=34,
                        steps=72, segs=16, mat_idx=6, clamp_fracs=(0.12, 0.42, 0.72, 0.94), clamp_mat=1)

        # Forward slender steel pneumatic tube along forward windshield rail (Ref 1!)
        pf0 = _arch_point(0.58, frac_mid, rad_inset=0.028) + Vector((0.0, 0.0, -0.014))
        pf1 = _arch_point(0.76, 0.11 if side < 0 else 0.89, rad_inset=0.026) + Vector((0.0, 0.0, -0.012))
        pf2 = _arch_point(0.95, 0.08 if side < 0 else 0.92, rad_inset=0.024) + Vector((0.0, 0.0, -0.010))
        pf3 = _arch_point(1.10, 0.06 if side < 0 else 0.94, rad_inset=0.022) + Vector((0.0, 0.0, -0.008))
        _add_tube_curve(bm, pf0, pf1, pf2, pf3, r_base=0.0095, r_amp=0.0, ribs=0,
                        steps=22, segs=14, mat_idx=1, clamp_fracs=(0.28, 0.65), clamp_mat=0)

        # 3. Lower fuselage gunwale sill beam (Y = -0.74 -> +1.155)
        all_ys = rail_ys_aft + rail_ys_fwd[1:]
        sill_pts = [Vector((side * _sill_half_width(yy), yy, _sill_z(yy))) for yy in all_ys]
        sill_norms = [Vector((side * 0.92, 0.0, 0.39)).normalized() for _ in all_ys]
        sill_prof = [
            (-0.028, -0.024), (-0.032,  0.018), (-0.010,  0.034),
            ( 0.022,  0.030), ( 0.028,  0.006), ( 0.020, -0.024),
        ]
        _add_swept_profile(bm, sill_pts, sill_norms, sill_prof, mat_idx=0, cap_ends=True, uv_scale=1.8)

        # Interior dark-ABS trim lip + latches along lower sill rail
        for ly in (-0.52, -0.22, 0.08, 0.36):
            sp = Vector((side * (_sill_half_width(ly) - 0.028), ly, _sill_z(ly) + 0.006))
            _add_bevel_box(bm, sp, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                           (0.0, 0.0, 0.0), (0.022, 0.062, 0.020), bevel_w=0.0022, bevel_segs=2, mat_idx=2)
            _add_cylinder(bm, sp + Vector((-side * 0.008, -0.018, 0.008)),
                          sp + Vector((-side * 0.008,  0.018, 0.008)),
                          0.0045, 0.0045, segs=14, mat_idx=1)

        # Hydraulic lift strut linking lower sill to mid side rail aft of pilot
        st_lo = Vector((side * (_sill_half_width(-0.42) - 0.032), -0.42, _sill_z(-0.42) + 0.012))
        st_hi = _arch_point(-0.62, frac_mid, rad_inset=0.026) + Vector((0, 0, -0.010))
        st_mid = st_lo.lerp(st_hi, 0.56)
        _add_cylinder(bm, st_lo, st_mid, 0.0125, 0.0125, segs=18, bevel_caps=0.0018, mat_idx=0)
        _add_cylinder(bm, st_mid, st_hi, 0.0072, 0.0072, segs=16, bevel_caps=0.0012, mat_idx=1)

    # ------------------------------------------------------------------
    # D. CURVED FRONT NOSE FAIRING COLLAR (Y = +1.05..+1.16, Z = -0.30)
    #    Joins cleanly to the real exterior z-95.glb nose starting at Y=+1.18!
    # ------------------------------------------------------------------
    collar_pts, collar_norms = [], []
    n_col = 28
    for i in range(n_col + 1):
        frac = i / float(n_col)
        ang = math.pi * (1.0 - frac)
        ca, sa = math.cos(ang), math.sin(ang)
        cx = ca * _sill_half_width(1.155)
        cy = 1.075 + sa * 0.085
        cz = _sill_z(1.155) + 0.014 * sa
        collar_pts.append(Vector((cx, cy, cz)))
        collar_norms.append(Vector((ca * 0.5, sa * 0.6, 0.65)).normalized())
    col_prof = [
        (-0.022, -0.020), (-0.026,  0.008), (-0.010,  0.020),
        ( 0.018,  0.018), ( 0.024, -0.006), ( 0.014, -0.020),
    ]
    _add_swept_profile(bm, collar_pts, collar_norms, col_prof, mat_idx=0, cap_ends=True, uv_scale=2.2)

    # ------------------------------------------------------------------
    # E. SOLID ENCLOSED COCKPIT TUB SHELL (SIDEWALLS, FLOOR PAN, REAR BULKHEAD)
    #    Zero light leaks or gaps anywhere inside the Z-95 fuselage!
    # ------------------------------------------------------------------
    tub_ys = [-0.76, -0.58, -0.35, -0.10, 0.15, 0.40, 0.65, 0.88, 1.04, 1.155]
    tub_rings = []
    # 10-point cross-section around the bottom & walls of the tub (double-walled solid skin)
    for yy in tub_ys:
        hw = _sill_half_width(yy)
        sz = _sill_z(yy)
        fz = -0.735 if yy < 0.72 else (-0.735 + 0.34 * ((yy - 0.72) / 0.435) ** 1.3)
        fw = hw * 0.70
        # Outer hull profile from port sill -> bottom -> starboard sill -> inner wall back to port sill
        ring = [
            Vector((-hw - 0.018, yy, sz + 0.004)),
            Vector((-hw - 0.010, yy, sz - 0.19)),
            Vector((-fw - 0.012, yy, fz + 0.03)),
            Vector((-fw * 0.72,  yy, fz - 0.016)),
            Vector(( fw * 0.72,  yy, fz - 0.016)),
            Vector(( fw + 0.012, yy, fz + 0.03)),
            Vector(( hw + 0.010, yy, sz - 0.19)),
            Vector(( hw + 0.018, yy, sz + 0.004)),
            Vector(( hw - 0.026, yy, sz + 0.004)),
            Vector(( hw - 0.032, yy, sz - 0.18)),
            Vector(( fw - 0.024, yy, fz + 0.05)),
            Vector((-fw + 0.024, yy, fz + 0.05)),
            Vector((-hw + 0.032, yy, sz - 0.18)),
            Vector((-hw + 0.026, yy, sz + 0.004)),
        ]
        tub_rings.append([bm.verts.new(p) for p in ring])

    n_tp = len(tub_rings[0])
    tub_faces = []
    for yi in range(len(tub_rings) - 1):
        rA, rB = tub_rings[yi], tub_rings[yi + 1]
        for pi in range(n_tp):
            npi = (pi + 1) % n_tp
            f = bm.faces.new((rA[pi], rB[pi], rB[npi], rA[npi]))
            f.material_index = 0
            tub_faces.append(f)
    # Cap front & rear tub ends cleanly
    f_aft = bm.faces.new(list(reversed(tub_rings[0])))
    f_fwd = bm.faces.new(tub_rings[-1])
    f_aft.material_index = 0
    f_fwd.material_index = 0
    tub_faces.extend([f_aft, f_fwd])

    # Solid rear armored pressure bulkhead wall closing the rear arch down to the floor!
    bh_pts = []
    for i in range(17):
        frac = i / 16.0
        p = _arch_point(-0.745, frac, rad_inset=0.014)
        bh_pts.append((p.x, p.z))
    bh_pts.extend([(0.44, -0.71), (-0.44, -0.71)])
    _add_extruded_poly(bm, Vector((0.0, -0.755, 0.0)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                       bh_pts, -0.025, 0.018, bevel_w=0.003, bevel_segs=2, mat_idx=0, uv_scale=1.8)

    # Structural floor ribs & anti-slip tread bars in footwell
    for ry in (-0.42, -0.16, 0.10, 0.34, 0.56):
        _add_bevel_box(bm, Vector((0.0, ry, -0.688)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                       (0.0, 0.0, 0.0), (0.64, 0.024, 0.016), bevel_w=0.002, bevel_segs=1, mat_idx=2)

    bmesh.ops.recalc_face_normals(bm, faces=tub_faces)
    _apply_box_uv(bm, scale=1.8, faces=tub_faces)
    _finish_bm(bm, obj, smooth=True)
    return obj


# ==============================================================================
# 5. HERO CENTER INSTRUMENT CONSOLE, TWIN CIRCULAR BLUE RADAR SCOPES,
#    SLOPED STARBOARD/PORT CHEEKS & HEAVY STARBOARD CORRUGATED HOSE
#    (Mesh: Z95_Center_Console)
# ==============================================================================

def _build_center_console(mats):
    obj = _new_mesh_obj("Z95_Center_Console", _opaque_mat_list(mats))
    bm = bmesh.new()
    hud_specs = {}

    # ------------------------------------------------------------------
    # A. MAIN CENTER TRAPEZOIDAL CONSOLE CHASSIS + GLARESHIELD BROW
    #    Top brow sits cleanly at Z ~ -0.198 at Y = +0.76 (clear horizon!)
    # ------------------------------------------------------------------
    c_r, c_u, c_f, c_n = _panel_basis(yaw_deg=0.0, tilt_deg=12.5, roll_deg=0.0)
    crt_c = Vector((0.0, 0.755, -0.336))

    # Main solid trapezoidal center chassis backing block
    chassis_pts = [
        (-0.228, -0.220), ( 0.228, -0.220),
        ( 0.214,  0.140), (-0.214,  0.140),
    ]
    _add_extruded_poly(bm, crt_c, c_r, c_u, c_n, chassis_pts, -0.125, -0.008,
                       bevel_w=0.0045, bevel_segs=2, mat_idx=0, uv_scale=2.2)

    # Top horizontal glareshield deck & anti-glare cowl lip (Z_top <= -0.196!)
    brow_c = Vector((0.0, 0.765, -0.206))
    _add_bevel_box(bm, brow_c, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                   (0.0, 0.030, 0.000), (0.470, 0.135, 0.022), bevel_w=0.0038, bevel_segs=2, mat_idx=0)
    # Recessed dark-ABS brow trim shelf + twin micro-louvered vents flanking the brow readout
    _add_bevel_box(bm, brow_c, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                   (0.0, -0.015, -0.020), (0.432, 0.045, 0.036), bevel_w=0.0024, bevel_segs=2, mat_idx=2)
    for sx in (-1.0, 1.0):
        # Recessed micro-louvered vent slats left & right of center brow readout (Ref 1!)
        _add_bevel_box(bm, brow_c, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                       (sx * 0.138, -0.036, -0.019), (0.088, 0.012, 0.024), bevel_w=0.0018, bevel_segs=1, mat_idx=0)
        for li in range(4):
            lz = -0.027 + li * 0.0052
            _add_bevel_box(bm, brow_c, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                           (sx * 0.138, -0.042, lz), (0.076, 0.005, 0.0022), bevel_w=0.0004, bevel_segs=1, mat_idx=2)
        # Circular recessed fastener/sensor boss at far edges of brow
        _add_cylinder(bm, brow_c + Vector((sx * 0.195, -0.032, -0.019)),
                      brow_c + Vector((sx * 0.195, -0.046, -0.019)),
                      0.010, 0.0085, segs=20, bevel_caps=0.0012, mat_idx=1)

    # Overhead steel conduit bar & machined mounting clamps across top of glareshield (Ref 1!)
    _add_cylinder(bm, Vector((-0.235, 0.785, -0.193)), Vector((0.235, 0.785, -0.193)),
                  0.0068, 0.0068, segs=18, bevel_caps=0.0012, mat_idx=1)
    for cx_b in (-0.18, -0.07, 0.07, 0.18):
        _add_bevel_box(bm, Vector((cx_b, 0.785, -0.193)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                       (0.0, 0.0, -0.003), (0.018, 0.020, 0.018), bevel_w=0.0016, bevel_segs=1, mat_idx=0)
    # Starboard upper brow sensor drum block (Ref 1 top right of brow!)
    _add_bevel_box(bm, Vector((0.185, 0.798, -0.188)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                   (0.0, 0.0, 0.0), (0.048, 0.036, 0.024), bevel_w=0.0024, bevel_segs=2, mat_idx=0)

    # ------------------------------------------------------------------
    # B. Z95_BROW_STRIP (220x52 = 4.231:1 -> 0.152 x 0.036 m!)
    #    Twin cyan numeric readouts (0310 / 7891) + red reticle pip!
    # ------------------------------------------------------------------
    br_r, br_u, br_f, br_n = _panel_basis(yaw_deg=0.0, tilt_deg=8.0, roll_deg=0.0)
    brow_hud_c = Vector((0.0, 0.730, -0.226))
    _add_rect_frame_bezel(bm, brow_hud_c, br_r, br_u, br_n,
                          0.168, 0.048, 0.151, 0.035, -0.018, 0.010, 0.001, mat_idx=0)
    _add_bevel_box(bm, brow_hud_c, br_r, br_u, br_f, (0.0, 0.004, 0.0),
                   (0.154, 0.006, 0.038), bevel_w=0.0, bevel_segs=1, mat_idx=2)
    hud_specs["Z95_BROW_STRIP"] = ("quad", brow_hud_c + br_n * 0.0022, br_r, br_u, br_n, 0.152, 0.036)
    # Corner micro bolts on brow bezel
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            _add_hex_bolt(bm, brow_hud_c + br_r * (sx * 0.079) + br_u * (sz * 0.019) + br_n * 0.010,
                          br_n, r=0.0020, h=0.0016, mat_idx=1)

    # ------------------------------------------------------------------
    # C. HERO CENTER OLIVE-GREEN TACTICAL CRT (Z95_MAIN_CRT)
    #    264x232 = 1.1379:1 -> 0.198 x 0.174 m!
    #    Iconic Jedi: Survivor deep trapezoidal beveled hood + chamfered bezel!
    # ------------------------------------------------------------------
    crt_w, crt_h = 0.198, 0.174
    # Outer trapezoidal stepped surround flange (Ref 1 iconic wide-top CRT housing!)
    surround_pts = [
        (-0.128, -0.106), ( 0.128, -0.106),
        ( 0.146,  0.106), (-0.146,  0.106),
    ]
    _add_extruded_poly(bm, crt_c, c_r, c_u, c_n, surround_pts, -0.020, 0.004,
                       bevel_w=0.0032, bevel_segs=2, mat_idx=0, uv_scale=2.6)
    # Deep recessed inner chamfered screen bezel
    _add_rect_frame_bezel(bm, crt_c, c_r, c_u, c_n,
                          crt_w + 0.032, crt_h + 0.030, crt_w - 0.002, crt_h - 0.002,
                          -0.012, 0.028, 0.006, mat_idx=2)
    # Upper jutting anti-glare CRT visor hood (Ref 1 overhanging shadow hood!)
    _add_bevel_box(bm, crt_c, c_r, c_u, c_f, (0.0, -0.026, crt_h * 0.5 + 0.017),
                   (0.292, 0.044, 0.014), bevel_w=0.0028, bevel_segs=2, mat_idx=0)
    for sx in (-1.0, 1.0):
        # Side hood wings tapering down along CRT sides
        _add_bevel_box(bm, crt_c, c_r, c_u, c_f, (sx * 0.138, -0.020, 0.010),
                       (0.016, 0.036, 0.184), bevel_w=0.0022, bevel_segs=2, mat_idx=0)
    # Recessed dark backing plane behind CRT quad
    _add_bevel_box(bm, crt_c, c_r, c_u, c_f, (0.0, -0.004, 0.0),
                   (crt_w + 0.004, 0.006, crt_h + 0.004), bevel_w=0.0, bevel_segs=1, mat_idx=2)
    hud_specs["Z95_MAIN_CRT"] = ("quad", crt_c + c_n * 0.0115, c_r, c_u, c_n, crt_w, crt_h)

    # Bolts + tiny status LEDs around the main CRT bezel
    for sx in (-1.0, 1.0):
        for sz in (-0.092, 0.0, 0.092):
            _add_hex_bolt(bm, crt_c + c_r * (sx * 0.124) + c_u * sz + c_n * 0.005, c_n, r=0.0024, h=0.0018, mat_idx=1)

    # ------------------------------------------------------------------
    # D. VERTICAL SEGMENTED BAR GAUGE BESIDE MAIN CRT (Z95_RIGHT_GAUGE)
    #    40x160 = 0.250:1 -> 0.024 x 0.096 m! (Ref 1 & Ref 3!)
    # ------------------------------------------------------------------
    rg_c = crt_c + c_r * 0.168 + c_u * 0.002 + c_n * 0.002
    _add_rect_frame_bezel(bm, rg_c, c_r, c_u, c_n,
                          0.038, 0.114, 0.023, 0.095, -0.014, 0.014, 0.003, mat_idx=0)
    _add_bevel_box(bm, rg_c, c_r, c_u, c_f, (0.0, 0.002, 0.0),
                   (0.026, 0.006, 0.098), bevel_w=0.0, bevel_segs=1, mat_idx=2)
    hud_specs["Z95_RIGHT_GAUGE"] = ("quad", rg_c + c_n * 0.0050, c_r, c_u, c_n, 0.024, 0.096)

    # Flanking vertical push-button LED micro-matrices on far left & right of center console (Ref 1 & 3!)
    for row in range(6):
        lz = 0.068 - row * 0.022
        # Left column beside CRT: glowing cyan & amber mini indicators + recessed rotary dial
        _add_glow_button(bm, crt_c + c_r * (-0.172) + c_u * lz - c_n * 0.002, c_r, c_u, c_n,
                         w=0.012, h=0.009, d=0.006, mat_bezel=2, mat_lens=10 if row < 2 else (9 if row == 4 else 12))
    # Left small recessed cyan micro-monitor & knurled knobs (Ref 1 left of CRT!)
    _add_rect_frame_bezel(bm, crt_c + c_r * (-0.175) + c_u * 0.065, c_r, c_u, c_n,
                          0.044, 0.052, 0.030, 0.038, -0.012, 0.010, 0.002, mat_idx=0)
    _add_bevel_box(bm, crt_c + c_r * (-0.175) + c_u * 0.065, c_r, c_u, c_f, (0.0, -0.002, 0.0),
                   (0.030, 0.004, 0.038), bevel_w=0.0, bevel_segs=1, mat_idx=10)
    _add_knurled_dial(bm, crt_c + c_r * (-0.172) + c_u * (-0.018) - c_n * 0.004, c_n, r=0.012, h=0.014, mat_metal=1, mat_cap=2)
    _add_knurled_dial(bm, crt_c + c_r * (-0.172) + c_u * (-0.064) - c_n * 0.004, c_n, r=0.010, h=0.012, mat_metal=1, mat_cap=2)

    # Right column beside vertical bar gauge: twin micro-button grid & rotary dials (Ref 1 & 3!)
    for ri in range(6):
        for ci in range(2):
            bx = 0.194 + ci * 0.013
            bz = 0.056 - ri * 0.018
            _add_glow_button(bm, crt_c + c_r * bx + c_u * bz - c_n * 0.003, c_r, c_u, c_n,
                             w=0.008, h=0.007, d=0.005, mat_bezel=2,
                             mat_lens=9 if (ri + ci) % 3 == 0 else (10 if ri % 2 == 0 else 11))
    _add_knurled_dial(bm, crt_c + c_r * 0.184 + c_u * 0.095 - c_n * 0.003, c_n, r=0.0085, h=0.012, mat_metal=1, mat_cap=2)
    _add_knurled_dial(bm, crt_c + c_r * 0.206 + c_u * 0.095 - c_n * 0.003, c_n, r=0.0085, h=0.012, mat_metal=1, mat_cap=2)

    # ------------------------------------------------------------------
    # E. LOWER SUB-CONSOLE SWITCHBANK + Z95_LOWER_AUX (242x80 = 3.025:1!)
    # ------------------------------------------------------------------
    lo_r, lo_u, lo_f, lo_n = _panel_basis(yaw_deg=0.0, tilt_deg=20.0, roll_deg=0.0)
    lo_c = Vector((0.0, 0.720, -0.472))
    _add_bevel_box(bm, lo_c, lo_r, lo_u, lo_f, (0.0, 0.045, 0.0),
                   (0.415, 0.095, 0.082), bevel_w=0.0038, bevel_segs=2, mat_idx=0)
    # Recessed Z95_LOWER_AUX telemetry/keypad strip directly under CRT (0.1664 x 0.055 = 3.025:1!)
    aux_c = Vector((0.036, 0.715, -0.464))
    _add_rect_frame_bezel(bm, aux_c, lo_r, lo_u, lo_n,
                          0.182, 0.068, 0.165, 0.054, -0.012, 0.010, 0.002, mat_idx=2)
    _add_bevel_box(bm, aux_c, lo_r, lo_u, lo_f, (0.0, 0.002, 0.0),
                   (0.168, 0.005, 0.056), bevel_w=0.0, bevel_segs=1, mat_idx=2)
    hud_specs["Z95_LOWER_AUX"] = ("quad", aux_c + lo_n * 0.0040, lo_r, lo_u, lo_n, 0.1664, 0.0550)

    # Tactile knurled knobs, guarded toggles & warm-amber LEDs along lower-left sub-panel
    for ki in range(3):
        kx = -0.155 + ki * 0.036
        _add_knurled_dial(bm, lo_c + lo_r * kx + lo_u * 0.014 + lo_n * 0.003, lo_n, r=0.0095, h=0.013, mat_metal=1, mat_cap=2)
        _add_toggle_switch(bm, lo_c + lo_r * kx + lo_u * (-0.018) + lo_n * 0.003, lo_r, lo_u, lo_n,
                           tilt_up=(ki % 2 == 0), guarded=(ki == 0), mat_metal=1, mat_guard=8, scale=0.92)
    for ti in range(4):
        tx = 0.145 + ti * 0.014
        _add_glow_button(bm, lo_c + lo_r * tx + lo_u * 0.016 + lo_n * 0.002, lo_r, lo_u, lo_n,
                         w=0.009, h=0.009, d=0.006, mat_bezel=2, mat_lens=9 if ti < 2 else 10)
    # Lower apron bevel plate leading down into footwell
    _add_bevel_box(bm, Vector((0.0, 0.715, -0.548)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                   (0.0, 0.030, 0.0), (0.390, 0.080, 0.084), bevel_w=0.004, bevel_segs=2, mat_idx=0)
    # Knurled footwell trim knobs (Ref 1 bottom-right under console!)
    for kx in (-0.115, 0.125):
        _add_knurled_dial(bm, Vector((kx, 0.676, -0.556)), Vector((0.0, -0.45, 0.89)).normalized(),
                          r=0.018, h=0.016, flutes=14, mat_metal=2, mat_cap=1)

    # ------------------------------------------------------------------
    # F. SIGNATURE UPPER-LEFT MINI CIRCULAR BLUE RADAR POD (Z95_RADAR_LEFT)
    #    144x144 = 1.000:1 -> 0.068 m disc! Mounted on dual-joint steel stalk!
    # ------------------------------------------------------------------
    rl_c = Vector((-0.232, 0.728, -0.178))
    rl_r, rl_u, rl_f, rl_n = _basis_facing_eye(rl_c)
    rl_rad = 0.034
    # Multi-stepped beveled cylindrical shroud (32 segs!)
    rl_prof = [
        (rl_rad + 0.008, -0.044),
        (rl_rad + 0.012, -0.034),
        (rl_rad + 0.013, -0.004),
        (rl_rad + 0.010,  0.008),
        (rl_rad + 0.006,  0.013),
        (rl_rad - 0.001,  0.013),
        (rl_rad - 0.001,  0.002),
        (0.006,           0.002),
        (0.006,          -0.044),
    ]
    _add_profiled_ring(bm, rl_c, rl_r, rl_u, rl_n, rl_prof, segs=32, mat_idx=0)
    # Brushed steel inner retention collar ring
    _add_profiled_ring(bm, rl_c, rl_r, rl_u, rl_n,
                       [(rl_rad + 0.001, 0.003), (rl_rad + 0.005, 0.006),
                        (rl_rad + 0.005, 0.010), (rl_rad - 0.001, 0.009)],
                       segs=32, mat_idx=1)
    # Rear rounded cap dome
    _add_cylinder(bm, rl_c - rl_n * 0.042, rl_c - rl_n * 0.056, rl_rad + 0.006, rl_rad * 0.65,
                  segs=28, bevel_caps=0.002, mat_idx=2)
    # Articulated dual-joint metallic stalk connecting to brow steel conduit bar (Ref 1!)
    stalk_j1 = rl_c + rl_r * 0.052 - rl_n * 0.022
    stalk_j2 = Vector((-0.135, 0.785, -0.193))
    _add_cylinder(bm, rl_c - rl_n * 0.020, stalk_j1, 0.0085, 0.0075, segs=18, mat_idx=1)
    _add_cylinder(bm, stalk_j1 - Vector((0, 0, 0.012)), stalk_j1 + Vector((0, 0, 0.012)),
                  0.012, 0.012, segs=20, bevel_caps=0.0018, mat_idx=0)
    _add_cylinder(bm, stalk_j1, stalk_j2, 0.0072, 0.0072, segs=18, mat_idx=1)
    _add_bevel_box(bm, stalk_j2, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                   (0.0, 0.0, 0.0), (0.022, 0.024, 0.022), bevel_w=0.002, bevel_segs=1, mat_idx=0)
    hud_specs["Z95_RADAR_LEFT"] = ("disc", rl_c + rl_n * 0.0042, rl_r, rl_u, rl_n, rl_rad * 2.0, rl_rad * 2.0)

    # ------------------------------------------------------------------
    # G. SIGNATURE UPPER-RIGHT LARGE CIRCULAR BLUE TACTICAL RADAR SCOPE (Z95_RADAR_RIGHT)
    #    216x216 = 1.000:1 -> 0.130 m disc! Heavy collared canopy-arch turret! (Ref 1 & Ref 3!)
    # ------------------------------------------------------------------
    rr_c = Vector((0.392, 0.592, 0.018))
    rr_r, rr_u, rr_f, rr_n = _basis_facing_eye(rr_c)
    rr_rad = 0.065
    # Heavy multi-layered beveled cylindrical turret housing (36 segs!)
    rr_prof = [
        (rr_rad + 0.011, -0.072),
        (rr_rad + 0.018, -0.060),
        (rr_rad + 0.020, -0.018),
        (rr_rad + 0.015, -0.014),
        (rr_rad + 0.019, -0.004),
        (rr_rad + 0.015,  0.012),
        (rr_rad + 0.009,  0.018),
        (rr_rad - 0.001,  0.018),
        (rr_rad - 0.001,  0.002),
        (0.012,           0.002),
        (0.012,          -0.072),
    ]
    _add_profiled_ring(bm, rr_c, rr_r, rr_u, rr_n, rr_prof, segs=36, mat_idx=0)
    # Machined steel rim accent ring + 6 perimeter hex bolts on turret face
    _add_profiled_ring(bm, rr_c, rr_r, rr_u, rr_n,
                       [(rr_rad + 0.002, 0.006), (rr_rad + 0.009, 0.011),
                        (rr_rad + 0.009, 0.016), (rr_rad + 0.001, 0.015)],
                       segs=36, mat_idx=1)
    for k in range(6):
        ang = math.radians(k * 60.0 + 30.0)
        bp = rr_c + (rr_r * math.cos(ang) + rr_u * math.sin(ang)) * (rr_rad + 0.013) + rr_n * 0.012
        _add_hex_bolt(bm, bp, rr_n, r=0.0028, h=0.0022, mat_idx=1)
    # Tapered rear electronics drum cap
    _add_cylinder(bm, rr_c - rr_n * 0.068, rr_c - rr_n * 0.092, rr_rad + 0.010, rr_rad * 0.68,
                  segs=32, bevel_caps=0.003, mat_idx=2)

    # Iconic collared upper mounting ring + glowing cyan status indicator on upper shoulder (Ref 3!)
    col_c = rr_c + rr_u * (rr_rad + 0.016) - rr_r * 0.016 - rr_n * 0.018
    _add_cylinder(bm, col_c - rr_n * 0.022, col_c + rr_n * 0.018, 0.020, 0.018, segs=24, bevel_caps=0.0022, mat_idx=0)
    _add_cylinder(bm, col_c + rr_n * 0.016, col_c + rr_n * 0.021, 0.012, 0.011, segs=20, bevel_caps=0.0010, mat_idx=10)
    # Heavy articulated steel boom arm clamping cleanly onto the starboard horseshoe arch!
    arch_anchor = _arch_point(Y_ARCH, 0.79, rad_inset=0.014)
    boom_elbow = arch_anchor + Vector((-0.036, 0.020, -0.024))
    _add_cylinder(bm, col_c, boom_elbow, 0.012, 0.012, segs=20, bevel_caps=0.0018, mat_idx=1)
    _add_cylinder(bm, boom_elbow, arch_anchor, 0.014, 0.015, segs=20, bevel_caps=0.0018, mat_idx=0)
    _add_cylinder(bm, boom_elbow - Vector((0, 0.014, 0)), boom_elbow + Vector((0, 0.014, 0)),
                  0.018, 0.018, segs=20, bevel_caps=0.0020, mat_idx=1)
    # Lower stabilizing strut to starboard forward canopy rail
    arch_lo = _arch_point(Y_ARCH + 0.02, 0.855, rad_inset=0.016)
    _add_cylinder(bm, rr_c + rr_r * (rr_rad + 0.008) - rr_u * 0.028 - rr_n * 0.026,
                  arch_lo, 0.0085, 0.0095, segs=16, bevel_caps=0.0012, mat_idx=1)
    hud_specs["Z95_RADAR_RIGHT"] = ("disc", rr_c + rr_n * 0.0052, rr_r, rr_u, rr_n, rr_rad * 2.0, rr_rad * 2.0)

    # ------------------------------------------------------------------
    # H. STARBOARD SLOPED CHEEK CONSOLE (X = +0.21..+0.48)
    #    Two crisp cyan-blue sub-monitors (Z95_SIDE_BLUE_R, aspect 2.292:1)
    #    + SIGNATURE HEAVY CORRUGATED STARBOARD CONDUIT HOSE! (Ref 1 & 3!)
    # ------------------------------------------------------------------
    sr_r, sr_u, sr_f, sr_n = _panel_basis(yaw_deg=-46.0, tilt_deg=18.0, roll_deg=0.0)
    sr_c = Vector((0.315, 0.625, -0.355))
    # Sculpted trapezoidal starboard cheek bulkhead wall
    sr_pts = [
        (-0.155, -0.185), ( 0.165, -0.185),
        ( 0.145,  0.145), (-0.125,  0.158),
    ]
    _add_extruded_poly(bm, sr_c, sr_r, sr_u, sr_n, sr_pts, -0.085, 0.002,
                       bevel_w=0.0040, bevel_segs=2, mat_idx=0, uv_scale=2.2)

    # Primary lower cyan-blue sub-monitor (0.138 x 0.0602 -> aspect 2.2924!)
    sb1_c = sr_c + sr_r * (-0.015) + sr_u * (-0.022) + sr_n * 0.004
    _add_rect_frame_bezel(bm, sb1_c, sr_r, sr_u, sr_n,
                          0.156, 0.076, 0.137, 0.059, -0.008, 0.016, 0.003, mat_idx=2)
    _add_bevel_box(bm, sb1_c, sr_r, sr_u, sr_f, (0.0, 0.001, 0.0),
                   (0.140, 0.005, 0.062), bevel_w=0.0, bevel_segs=1, mat_idx=2)
    hud_specs["Z95_SIDE_BLUE_R_1"] = ("quad", sb1_c + sr_n * 0.0052, sr_r, sr_u, sr_n, 0.1380, 0.0602)

    # Secondary upper cyan-blue sub-monitor (0.092 x 0.0401 -> aspect 2.2943!) (Ref 1 & 3!)
    sb2_c = sr_c + sr_r * (-0.025) + sr_u * 0.072 + sr_n * 0.004
    _add_rect_frame_bezel(bm, sb2_c, sr_r, sr_u, sr_n,
                          0.108, 0.054, 0.091, 0.039, -0.008, 0.014, 0.003, mat_idx=0)
    _add_bevel_box(bm, sb2_c, sr_r, sr_u, sr_f, (0.0, 0.001, 0.0),
                   (0.094, 0.005, 0.042), bevel_w=0.0, bevel_segs=1, mat_idx=2)
    hud_specs["Z95_SIDE_BLUE_R_2"] = ("quad", sb2_c + sr_n * 0.0050, sr_r, sr_u, sr_n, 0.0920, 0.0401)

    # Starboard cheek tactile hardware: guarded toggles, knurled dials, glowing blue/amber pips
    for ti in range(5):
        tx = -0.088 + ti * 0.028
        _add_toggle_switch(bm, sr_c + sr_r * tx + sr_u * (-0.092) + sr_n * 0.003, sr_r, sr_u, sr_n,
                           tilt_up=(ti % 2 == 0), guarded=(ti in (0, 4)), mat_metal=1, mat_guard=2, scale=0.95)
    for ki in range(3):
        _add_knurled_dial(bm, sr_c + sr_r * (0.072 + ki * 0.026) + sr_u * (-0.020) + sr_n * 0.004,
                          sr_n, r=0.0085, h=0.012, mat_metal=1, mat_cap=2)
        _add_glow_button(bm, sr_c + sr_r * (0.072 + ki * 0.026) + sr_u * 0.042 + sr_n * 0.002,
                         sr_r, sr_u, sr_n, w=0.012, h=0.010, d=0.006, mat_bezel=2, mat_lens=9 if ki == 0 else 10)

    # SIGNATURE HEAVY STARBOARD CORRUGATED FLEXIBLE CONDUIT HOSE + COLLARED BULKHEAD DRUM! (Ref 1 & 3!)
    drum_p0 = Vector((0.365, 0.725, -0.188))
    drum_p1 = Vector((0.388, 0.655, -0.228))
    _add_cylinder(bm, drum_p0, drum_p1, 0.042, 0.036, segs=28, bevel_caps=0.004, mat_idx=0)
    _add_cylinder(bm, drum_p0.lerp(drum_p1, 0.25), drum_p0.lerp(drum_p1, 0.42), 0.047, 0.047, segs=28, bevel_caps=0.002, mat_idx=1)
    _add_cylinder(bm, drum_p1, drum_p1 + Vector((0.010, -0.034, -0.026)), 0.028, 0.024, segs=24, bevel_caps=0.002, mat_idx=1)

    # Heavy chunky corrugated hose sweeping dramatically down and aft along the right console wall!
    sh0 = drum_p1 + Vector((0.008, -0.028, -0.022))
    sh1 = Vector((0.410, 0.540, -0.305))
    sh2 = Vector((0.435, 0.340, -0.405))
    sh3 = Vector((0.448, 0.080, -0.465))
    _add_tube_curve(bm, sh0, sh1, sh2, sh3, r_base=0.0215, r_amp=0.0042, ribs=36,
                    steps=78, segs=18, mat_idx=6, clamp_fracs=(0.14, 0.42, 0.72, 0.94), clamp_mat=1)
    # Secondary metallic clamp collar bracket pinning the hose to starboard cheek
    for cf in (0.14, 0.42, 0.72):
        cp = _eval_bezier(sh0, sh1, sh2, sh3, cf)
        _add_bevel_box(bm, cp + Vector((0.022, 0.0, -0.008)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                       (0.0, 0.0, 0.0), (0.044, 0.024, 0.022), bevel_w=0.002, bevel_segs=1, mat_idx=0)

    # ------------------------------------------------------------------
    # I. PORT SLOPED CHEEK CONSOLE (X = -0.21..-0.48)
    #    Beveled switchboards + Z95_SIDE_LEFT_L (240x94 = 2.553:1!)
    #    + glowing amber buttons, blue status rings & ribbed sidewall conduit!
    # ------------------------------------------------------------------
    sl_r, sl_u, sl_f, sl_n = _panel_basis(yaw_deg=46.0, tilt_deg=18.0, roll_deg=0.0)
    sl_c = Vector((-0.315, 0.625, -0.355))
    sl_pts = [
        (-0.165, -0.185), ( 0.155, -0.185),
        ( 0.125,  0.158), (-0.145,  0.145),
    ]
    _add_extruded_poly(bm, sl_c, sl_r, sl_u, sl_n, sl_pts, -0.085, 0.002,
                       bevel_w=0.0040, bevel_segs=2, mat_idx=0, uv_scale=2.2)

    # Primary port cheek backlit amber rocker + blue ring bank (0.1532 x 0.0600 -> aspect 2.5533!)
    pl1_c = sl_c + sl_r * 0.008 + sl_u * (-0.015) + sl_n * 0.004
    _add_rect_frame_bezel(bm, pl1_c, sl_r, sl_u, sl_n,
                          0.170, 0.074, 0.152, 0.059, -0.008, 0.014, 0.003, mat_idx=2)
    _add_bevel_box(bm, pl1_c, sl_r, sl_u, sl_f, (0.0, 0.001, 0.0),
                   (0.156, 0.005, 0.062), bevel_w=0.0, bevel_segs=1, mat_idx=2)
    hud_specs["Z95_SIDE_LEFT_L_1"] = ("quad", pl1_c + sl_n * 0.0050, sl_r, sl_u, sl_n, 0.1532, 0.0600)

    # Upper port cheek recessed toggle well & 3 beveled cylindrical sensor knobs (Ref 1 left slope!)
    for bi in range(3):
        bp = sl_c + sl_r * (-0.082 + bi * 0.044) + sl_u * (0.068 + bi * 0.016) + sl_n * 0.003
        _add_cylinder(bm, bp - sl_n * 0.004, bp + sl_n * 0.022, 0.014, 0.011, segs=20, bevel_caps=0.0018, mat_idx=0)
        _add_cylinder(bm, bp + sl_n * 0.020, bp + sl_n * 0.026, 0.008, 0.007, segs=18, bevel_caps=0.0010, mat_idx=1)
    # Tactile pushbuttons, glowing amber LEDs & blue ring dials along lower port cheek
    for ti in range(4):
        tx = -0.065 + ti * 0.036
        _add_glow_button(bm, sl_c + sl_r * tx + sl_u * (-0.088) + sl_n * 0.002, sl_r, sl_u, sl_n,
                         w=0.016, h=0.013, d=0.007, mat_bezel=2, mat_lens=9 if ti < 3 else 10)
    for ri in range(3):
        _add_ring_gauge_led(bm, sl_c + sl_r * (-0.115 + ri * 0.026) + sl_u * 0.018 + sl_n * 0.003,
                            sl_n, r=0.0085, mat_ring=1, mat_glow=10, mat_core=2)

    # Heavy port upper hydraulic cylinder & corrugated hose tucked along port cheek top edge (Ref 1 & 3!)
    _add_cylinder(bm, Vector((-0.388, 0.720, -0.220)), Vector((-0.448, 0.440, -0.258)),
                  0.024, 0.022, segs=24, bevel_caps=0.0028, mat_idx=0)
    _add_cylinder(bm, Vector((-0.418, 0.580, -0.239)), Vector((-0.432, 0.515, -0.248)),
                  0.028, 0.028, segs=24, bevel_caps=0.0020, mat_idx=1)

    _finish_bm(bm, obj, smooth=True)
    return obj, hud_specs


# ==============================================================================
# 6. EXPOSED FORWARD AVIONICS BAY (JEDI: SURVIVOR REF 0 SIGNATURE!)
#    3 Parallel Dark-Steel Canisters w/ Teal Collars + Junction Manifold + Relays
#    (Mesh: Z95_Forward_AvionicsBay, Y = +0.82 .. +1.15, Z = -0.38 .. -0.23)
# ==============================================================================

def _build_forward_avionics_bay(mats):
    obj = _new_mesh_obj("Z95_Forward_AvionicsBay", _opaque_mat_list(mats))
    bm = bmesh.new()

    # Sloped bay floor deck sitting cleanly below sightline (Z = -0.35 -> -0.38)
    deck_r, deck_u, deck_f, deck_n = _panel_basis(yaw_deg=0.0, tilt_deg=-84.0, roll_deg=0.0)
    # Simpler explicit world-aligned sloped frame: +X right, forward slopes down -6 deg
    slope_m = Matrix.Rotation(math.radians(-6.5), 3, "X")
    br = (slope_m @ Vector((1, 0, 0))).normalized()
    bf = (slope_m @ Vector((0, 1, 0))).normalized()
    bu = (slope_m @ Vector((0, 0, 1))).normalized()
    bay_o = Vector((0.0, 0.96, -0.345))

    # Main armored bay base chassis plate
    _add_bevel_box(bm, bay_o, br, bu, bf, (0.0, 0.0, -0.020), (0.66, 0.34, 0.028),
                   bevel_w=0.004, bevel_segs=2, mat_idx=0)

    # 1. AFT JUNCTION & RELAY MANIFOLD PLATE (Y = +0.82 .. +0.97) (Ref 0!)
    jct_c = bay_o + bf * (-0.088) + bu * 0.026
    _add_bevel_box(bm, jct_c, br, bu, bf, (0.0, 0.0, 0.0), (0.44, 0.145, 0.036),
                   bevel_w=0.0038, bevel_segs=2, mat_idx=0)
    # Recessed dark-ABS central electronics sub-box + raised ribbed heatsink fins
    _add_bevel_box(bm, jct_c, br, bu, bf, (0.0, 0.0, 0.020), (0.34, 0.112, 0.012),
                   bevel_w=0.0020, bevel_segs=1, mat_idx=2)
    for fi in range(7):
        fx = -0.145 + fi * 0.018
        _add_bevel_box(bm, jct_c, br, bu, bf, (fx, 0.010, 0.030), (0.008, 0.082, 0.012),
                       bevel_w=0.0010, bevel_segs=1, mat_idx=1)

    # Signature 4 bright vermilion red-orange circular/capped relays on junction deck! (Ref 0!)
    for rx, ry in [(0.024, -0.022), (0.068, -0.022), (0.112, -0.022), (0.046, 0.026)]:
        rp = jct_c + br * rx + bf * ry + bu * 0.025
        _add_cylinder(bm, rp, rp + bu * 0.014, 0.013, 0.011, segs=20, bevel_caps=0.0020, mat_idx=8)
        _add_cylinder(bm, rp - bu * 0.002, rp + bu * 0.004, 0.016, 0.015, segs=20, bevel_caps=0.001, mat_idx=1)

    # Machined cylindrical rotary valves & jumper manifolds on junction deck
    for vx, vy in [(-0.020, 0.024), (0.105, 0.026)]:
        vp = jct_c + br * vx + bf * vy + bu * 0.026
        _add_cylinder(bm, vp, vp + bu * 0.022, 0.015, 0.014, segs=20, bevel_caps=0.002, mat_idx=0)
        _add_cylinder(bm, vp + bu * 0.020, vp + bu * 0.028, 0.010, 0.008, segs=16, bevel_caps=0.001, mat_idx=1)

    # Bent brushed-steel hydraulic jumper tubes arching over junction deck
    for jx in (-0.085, 0.0, 0.085):
        jp0 = jct_c + br * jx + bf * (-0.056) + bu * 0.022
        jp1 = jct_c + br * jx + bf * (-0.030) + bu * 0.056
        jp2 = jct_c + br * jx + bf * ( 0.040) + bu * 0.052
        jp3 = jct_c + br * jx + bf * ( 0.072) + bu * 0.024
        _add_tube_curve(bm, jp0, jp1, jp2, jp3, r_base=0.0048, steps=18, segs=12, mat_idx=1)

    # 2. THREE PARALLEL HEAVY DARK-STEEL HYDRAULIC/CAPACITOR CANISTERS (Y = +0.96 .. +1.145) (Ref 0!)
    #    Each with chamfered end bells, machined steel flanges & WEATHERED TEAL COLLAR BANDS!
    for cx in (-0.132, 0.0, 0.132):
        cp0 = bay_o + br * cx + bf * (-0.012) + bu * 0.036
        cp1 = bay_o + br * cx + bf * ( 0.175) + bu * 0.036
        # Main dark gunmetal canister cylinder (28 segs!)
        _add_cylinder(bm, cp0, cp1, 0.044, 0.042, segs=28, bevel_caps=0.004, mat_idx=0)
        # Signature weathered teal center band + secondary forward teal stripe! (Ref 0!)
        _add_cylinder(bm, cp0.lerp(cp1, 0.24), cp0.lerp(cp1, 0.46), 0.0462, 0.0462,
                      segs=28, bevel_caps=0.0022, mat_idx=3)
        _add_cylinder(bm, cp0.lerp(cp1, 0.68), cp0.lerp(cp1, 0.80), 0.0454, 0.0454,
                      segs=28, bevel_caps=0.0020, mat_idx=3)
        # Machined steel retaining collar rings & end coupling nuts
        for frac in (0.08, 0.22, 0.48, 0.84, 0.94):
            ca = cp0.lerp(cp1, frac - 0.022)
            cb = cp0.lerp(cp1, frac + 0.022)
            _add_cylinder(bm, ca, cb, 0.0485, 0.0485, segs=28, bevel_caps=0.0018, mat_idx=1)
        # Cradle mounting saddle bracket anchoring canister to bay floor
        for frac in (0.20, 0.78):
            cm = cp0.lerp(cp1, frac)
            _add_bevel_box(bm, cm - bu * 0.036, br, bu, bf, (0.0, 0.0, 0.0),
                           (0.104, 0.024, 0.024), bevel_w=0.0022, bevel_segs=1, mat_idx=0)

    # 3. FLANKING BRAIDED CORRUGATED CONDUITS & STRUCTURAL COWL CHEEKS (Ref 0!)
    for side in (-1.0, 1.0):
        # Heavy ribbed conduit sweeping from under brow forward around outer canister into nose
        hp0 = Vector((side * 0.270, 0.820, -0.295))
        hp1 = Vector((side * 0.305, 0.940, -0.308))
        hp2 = Vector((side * 0.280, 1.055, -0.320))
        hp3 = Vector((side * 0.195, 1.135, -0.328))
        _add_tube_curve(bm, hp0, hp1, hp2, hp3, r_base=0.015, r_amp=0.0028, ribs=22,
                        steps=46, segs=14, mat_idx=6, clamp_fracs=(0.25, 0.65), clamp_mat=1)
        # Secondary thin steel hydraulic line parallel inside
        _add_tube_curve(bm, hp0 + Vector((-side * 0.032, 0, 0.016)),
                        hp1 + Vector((-side * 0.032, 0, 0.016)),
                        hp2 + Vector((-side * 0.028, 0, 0.012)),
                        hp3 + Vector((-side * 0.020, 0, 0.008)),
                        r_base=0.0055, steps=22, segs=12, mat_idx=1)
        # Tapered inner nose structural cheek ribs
        _add_bevel_box(bm, Vector((side * 0.330, 0.975, -0.330)),
                       Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                       (0.0, 0.0, 0.0), (0.055, 0.28, 0.058), bevel_w=0.004, bevel_segs=2, mat_idx=0)

    _finish_bm(bm, obj, smooth=True)
    return obj


# ==============================================================================
# 7. SCULPTED PISTOL-GRIP FLIGHT STICK, 4x3 KEYPAD, TWIN RIBBED RUDDER PEDALS,
#    EXTENDED SIDE CONSOLES, THROTTLE & WEATHERED DARK-NAVY PILOT SEAT
#    (Mesh: Z95_Controls_Pedals_Seat)
# ==============================================================================

def _build_controls_pedals_and_seat(mats, hud_specs):
    obj = _new_mesh_obj("Z95_Controls_Pedals_Seat", _opaque_mat_list(mats))
    bm = bmesh.new()

    # ------------------------------------------------------------------
    # A. SCULPTED JEDI: SURVIVOR PISTOL-GRIP CENTER FLIGHT STICK + 4x3 KEYPAD
    #    Centered at (0.0, +0.44, -0.44), head at Z ~ -0.36 (frames below CRT!)
    # ------------------------------------------------------------------
    ped_c = Vector((0.0, 0.465, -0.575))
    # Pedestal housing box rising cleanly from cockpit floor
    _add_bevel_box(bm, ped_c, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                   (0.0, 0.0, -0.020), (0.145, 0.175, 0.195), bevel_w=0.005, bevel_segs=2, mat_idx=0)
    # Angled upper face housing the 4x3 tactile backlit keypad box (Ref 1 & Ref 3!)
    kp_r, kp_u, kp_f, kp_n = _panel_basis(yaw_deg=0.0, tilt_deg=68.0, roll_deg=0.0)
    kp_c = Vector((0.0, 0.455, -0.478))
    _add_bevel_box(bm, kp_c, kp_r, kp_u, kp_f, (0.0, 0.008, 0.0),
                   (0.132, 0.028, 0.118), bevel_w=0.003, bevel_segs=2, mat_idx=2)

    # 4x3 tactile beveled keycaps sitting aft/beside stick boot (Ref 1 & Ref 3!)
    for r_i in range(3):
        for c_i in range(4):
            kx = -0.028 + c_i * 0.021
            kz = -0.036 + r_i * 0.020
            # Skip key slots directly occupied by stick collar on far front-left
            if r_i == 2 and c_i == 0:
                continue
            mat_k = 9 if (r_i + c_i) % 3 == 0 else (10 if (r_i == 0 and c_i == 3) else 0)
            _add_bevel_box(bm, kp_c, kp_r, kp_u, kp_f, (kx, -0.009, kz),
                           (0.0155, 0.010, 0.0145), bevel_w=0.0014, bevel_segs=1, mat_idx=mat_k)
    # Flanking glowing round amber & blue pushbuttons beside pedestal (Ref 3!)
    for bx, bm_i in [(-0.088, 9), (-0.064, 9), (0.082, 10), (0.082, 9)]:
        by = 0.495 if bm_i == 9 else 0.452
        bp = Vector((bx, by, -0.495))
        _add_cylinder(bm, bp - Vector((0, 0, 0.012)), bp + Vector((0, 0, 0.008)),
                      0.012, 0.0105, segs=18, bevel_caps=0.0015, mat_idx=2)
        _add_cylinder(bm, bp + Vector((0, 0, 0.007)), bp + Vector((0, 0, 0.011)),
                      0.0088, 0.0082, segs=18, bevel_caps=0.001, mat_idx=bm_i)

    # Corrugated rubber stick dust boot at front-center of pedestal
    boot_base = Vector((-0.012, 0.478, -0.482))
    for bi in range(5):
        z0 = boot_base.z + bi * 0.010
        z1 = z0 + 0.010
        r_lo = 0.032 - bi * 0.0030
        r_hi = r_lo - 0.0038
        _add_cylinder(bm, Vector((boot_base.x, boot_base.y, z0)),
                      Vector((boot_base.x, boot_base.y, z0 + 0.005)),
                      r_lo, r_hi, segs=24, bevel_caps=0.0, mat_idx=6)
        _add_cylinder(bm, Vector((boot_base.x, boot_base.y, z0 + 0.005)),
                      Vector((boot_base.x, boot_base.y, z1)),
                      r_hi, r_lo - 0.0022, segs=24, bevel_caps=0.0, mat_idx=6)

    # Sculpted ergonomic pistol-grip shaft lofted along realistic S-curve (24 segs!)
    grip_spine = [
        (Vector((-0.012, 0.478, -0.436)), 0.0165, 0.0185),
        (Vector((-0.012, 0.474, -0.414)), 0.0175, 0.0225),
        (Vector((-0.012, 0.464, -0.392)), 0.0185, 0.0245),
        (Vector((-0.012, 0.454, -0.372)), 0.0200, 0.0260),
        (Vector((-0.012, 0.456, -0.354)), 0.0220, 0.0270),
    ]
    g_segs = 24
    g_rings = []
    for gc, rx, ry in grip_spine:
        g_rings.append([
            bm.verts.new(gc + Vector((math.cos(2 * math.pi * i / g_segs) * rx,
                                      math.sin(2 * math.pi * i / g_segs) * ry, 0.0)))
            for i in range(g_segs)
        ])
    g_faces = []
    for ri in range(len(g_rings) - 1):
        rA, rB = g_rings[ri], g_rings[ri + 1]
        for i in range(g_segs):
            ni = (i + 1) % g_segs
            f = bm.faces.new((rA[i], rA[ni], rB[ni], rB[i]))
            f.material_index = 2
            g_faces.append(f)
    f_gb = bm.faces.new(list(reversed(g_rings[0])))
    f_gt = bm.faces.new(g_rings[-1])
    f_gb.material_index = 2
    f_gt.material_index = 2
    g_faces.extend([f_gb, f_gt])
    bmesh.ops.recalc_face_normals(bm, faces=g_faces)
    _apply_box_uv(bm, scale=4.0, faces=g_faces)

    # Iconic Jedi: Survivor WIDE CYLINDRICAL STICK HEAD (Ref 1 & Ref 3!)
    head_c = Vector((-0.012, 0.456, -0.346))
    # Main sculpted cross-barrel head housing
    _add_cylinder(bm, head_c + Vector((-0.036, 0.0, 0.0)), head_c + Vector((0.036, 0.0, 0.0)),
                  0.021, 0.021, segs=28, bevel_caps=0.004, mat_idx=0)
    # Recessed circular center thumb-emitter dome on aft face (facing pilot!)
    _add_cylinder(bm, head_c + Vector((0.0, -0.012, 0.002)), head_c + Vector((0.0, -0.028, 0.004)),
                  0.017, 0.014, segs=26, bevel_caps=0.0025, mat_idx=2)
    _add_cylinder(bm, head_c + Vector((0.0, -0.026, 0.004)), head_c + Vector((0.0, -0.032, 0.005)),
                  0.009, 0.007, segs=22, bevel_caps=0.0018, mat_idx=1)
    # Side flanged trigger caps on left & right shoulders of barrel head
    for sx in (-1.0, 1.0):
        _add_cylinder(bm, head_c + Vector((sx * 0.034, 0.0, 0.0)),
                      head_c + Vector((sx * 0.044, 0.0, 0.0)),
                      0.016, 0.014, segs=22, bevel_caps=0.002, mat_idx=1)
    # Bright RED thumb fire button on upper-left shoulder (Ref 3 signature!)
    _add_cylinder(bm, head_c + Vector((-0.020, -0.012, 0.012)),
                  head_c + Vector((-0.020, -0.022, 0.018)),
                  0.0068, 0.0058, segs=18, bevel_caps=0.0012, mat_idx=8)
    # Glowing EMERALD-GREEN circular LED right below center hat (Ref 3 signature!)
    _add_cylinder(bm, head_c + Vector((0.008, -0.019, -0.017)),
                  head_c + Vector((0.008, -0.025, -0.018)),
                  0.0056, 0.0052, segs=18, bevel_caps=0.0008, mat_idx=1)
    _add_cylinder(bm, head_c + Vector((0.008, -0.024, -0.018)),
                  head_c + Vector((0.008, -0.027, -0.018)),
                  0.0040, 0.0038, segs=16, bevel_caps=0.0005, mat_idx=12)
    # Forward contoured dual-stage firing trigger
    _add_bevel_box(bm, head_c + Vector((0.0, 0.026, -0.024)),
                   Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                   (0.0, 0.0, 0.0), (0.011, 0.016, 0.034), bevel_w=0.002, bevel_segs=2, mat_idx=8)

    # ------------------------------------------------------------------
    # B. TWIN RIBBED RUDDER PEDALS & CENTRAL RIBBED AXLE DRUM (Ref 3!)
    #    Deep in footwell at Y = +0.62..+0.68, Z = -0.62..-0.69
    # ------------------------------------------------------------------
    axle_c = Vector((0.0, 0.625, -0.648))
    # Heavy horizontal steel axle shaft spanning footwell
    _add_cylinder(bm, axle_c + Vector((-0.24, 0, 0)), axle_c + Vector((0.24, 0, 0)),
                  0.018, 0.018, segs=24, bevel_caps=0.002, mat_idx=1)
    # Central chunky ribbed torque drum cylinder (Ref 3 bottom center!)
    _add_cylinder(bm, axle_c + Vector((-0.072, 0, 0)), axle_c + Vector((0.072, 0, 0)),
                  0.044, 0.044, segs=32, bevel_caps=0.004, mat_idx=0)
    for ri in range(7):
        rx = -0.056 + ri * 0.0186
        _add_cylinder(bm, axle_c + Vector((rx - 0.004, 0, 0)), axle_c + Vector((rx + 0.004, 0, 0)),
                      0.050, 0.050, segs=32, bevel_caps=0.0014, mat_idx=2)
    # Central mounting stanchion to cockpit floor
    _add_bevel_box(bm, axle_c + Vector((0.0, 0.028, -0.040)),
                   Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                   (0.0, 0.0, 0.0), (0.095, 0.068, 0.072), bevel_w=0.004, bevel_segs=2, mat_idx=0)

    # Twin industrial slotted/ribbed rudder pedals left & right (Ref 3!)
    pd_r, pd_u, pd_f, pd_n = _panel_basis(yaw_deg=0.0, tilt_deg=34.0, roll_deg=0.0)
    for side in (-1.0, 1.0):
        pc = Vector((side * 0.165, 0.645, -0.638))
        # Articulated lever arm linking axle to pedal plate
        _add_cylinder(bm, axle_c + Vector((side * 0.155, 0.0, 0.0)), pc + Vector((0.0, 0.022, 0.0)),
                      0.015, 0.013, segs=18, mat_idx=1)
        # Beveled rectangular pedal frame
        _add_bevel_box(bm, pc, pd_r, pd_u, pd_f, (0.0, 0.008, 0.0),
                       (0.118, 0.018, 0.148), bevel_w=0.0032, bevel_segs=2, mat_idx=0)
        # 6 raised horizontal machined anti-slip grip ribs across each pedal face (Ref 3!)
        for ri in range(6):
            rz = -0.052 + ri * 0.0208
            _add_bevel_box(bm, pc, pd_r, pd_u, pd_f, (0.0, -0.005, rz),
                           (0.094, 0.010, 0.010), bevel_w=0.0016, bevel_segs=1, mat_idx=1)
        # Top toe-strap bar
        _add_cylinder(bm, pc + pd_r * (-0.052) + pd_u * 0.068 + pd_n * 0.014,
                      pc + pd_r * ( 0.052) + pd_u * 0.068 + pd_n * 0.014,
                      0.0065, 0.0065, segs=16, mat_idx=1)

    # ------------------------------------------------------------------
    # C. EXTENDED WRAP-AROUND PORT & STARBOARD SIDE CONSOLES + THROTTLE
    #    (Matching Ref 0 & Ref 3 lush illuminated side switchboards!)
    # ------------------------------------------------------------------
    for side in (-1.0, 1.0):
        # Angled upper-side console deck running from cheek console aft past pilot waist
        sc_r, sc_u, sc_f, sc_n = _panel_basis(yaw_deg=side * (-76.0), tilt_deg=34.0, roll_deg=0.0)
        sc_c = Vector((side * 0.430, 0.105, -0.375))
        # Long beveled console body box (satin dark molded composite matching Jedi: Survivor Ref 3!)
        _add_bevel_box(bm, sc_c, sc_r, sc_u, sc_f, (0.0, 0.065, 0.0),
                       (0.760, 0.135, 0.210), bevel_w=0.005, bevel_segs=2, mat_idx=2, uv_scale=3.4)
        # Stepped upper switchboard deck bezel strip
        _add_bevel_box(bm, sc_c, sc_r, sc_u, sc_f, (0.0, 0.010, 0.065),
                       (0.730, 0.042, 0.068), bevel_w=0.003, bevel_segs=2, mat_idx=2)

        # Port side: map secondary live Z95_SIDE_LEFT_L quad on the forward-mid illuminated panel!
        if side < 0:
            # 0.1787 x 0.0700 -> aspect 2.5529 (matches 2.5532 within 0.01%!)
            pl2_c = sc_c + sc_r * 0.115 + sc_u * 0.002 + sc_n * 0.004
            _add_rect_frame_bezel(bm, pl2_c, sc_r, sc_u, sc_n,
                                  0.194, 0.084, 0.177, 0.069, -0.008, 0.012, 0.002, mat_idx=0)
            _add_bevel_box(bm, pl2_c, sc_r, sc_u, sc_f, (0.0, 0.002, 0.0),
                           (0.180, 0.005, 0.072), bevel_w=0.0, bevel_segs=1, mat_idx=2)
            hud_specs["Z95_SIDE_LEFT_L_2"] = ("quad", pl2_c + sc_n * 0.0048, sc_r, sc_u, sc_n, 0.1787, 0.0700)

            # METALLIC THROTTLE QUADRANT LEVER in recessed track slot! (Ref 3 port console!)
            th_c = Vector((-0.378, 0.285, -0.445))
            _add_bevel_box(bm, th_c, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                           (0.0, 0.0, -0.014), (0.092, 0.165, 0.042), bevel_w=0.0035, bevel_segs=2, mat_idx=0)
            # Recessed track slot rails
            for sx in (-0.018, 0.018):
                _add_bevel_box(bm, th_c, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                               (sx, 0.0, 0.012), (0.016, 0.136, 0.014), bevel_w=0.0018, bevel_segs=1, mat_idx=2)
            # Angled twin brushed-steel throttle arms + sculpted ergonomic T-grip handle!
            th_base = th_c + Vector((0.0, -0.010, 0.006))
            th_top = th_c + Vector((0.008, 0.038, 0.088))
            for sx in (-0.012, 0.012):
                _add_cylinder(bm, th_base + Vector((sx, 0, 0)), th_top + Vector((sx, 0, 0)),
                              0.0075, 0.0065, segs=16, bevel_caps=0.0012, mat_idx=1)
            # Contoured T-handle grip cylinder + ribbed grip sleeve + thumb amber slider LED
            _add_cylinder(bm, th_top + Vector((-0.036, 0, 0)), th_top + Vector((0.036, 0, 0)),
                          0.016, 0.015, segs=24, bevel_caps=0.003, mat_idx=2)
            _add_cylinder(bm, th_top + Vector((-0.038, 0, 0)), th_top + Vector((-0.026, 0, 0)),
                          0.018, 0.018, segs=22, bevel_caps=0.002, mat_idx=1)
            _add_cylinder(bm, th_top + Vector(( 0.026, 0, 0)), th_top + Vector(( 0.038, 0, 0)),
                          0.018, 0.018, segs=22, bevel_caps=0.002, mat_idx=1)
            _add_bevel_box(bm, th_top + Vector((0.0, -0.015, 0.004)),
                           Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                           (0.0, 0.0, 0.0), (0.014, 0.006, 0.009), bevel_w=0.0008, bevel_segs=1, mat_idx=12)

        # Rich backlit amber rocker clusters, glowing blue ring gauges, knurled dials & toggles on BOTH walls (Ref 0 & 3!)
        # Bank 1 (aft): 3 glowing pale-blue ring gauges + micro-LED strip
        for ri in range(3):
            rx_l = -0.250 + ri * 0.034
            _add_ring_gauge_led(bm, sc_c + sc_r * rx_l + sc_u * (-0.022) + sc_n * 0.003,
                                sc_n, r=0.0105, mat_ring=1, mat_glow=10, mat_core=2)
        for di in range(6):
            _add_glow_button(bm, sc_c + sc_r * (-0.270 + di * 0.016) + sc_u * 0.018 + sc_n * 0.003,
                             sc_r, sc_u, sc_n, w=0.007, h=0.006, d=0.005, mat_bezel=2, mat_lens=9 if di < 4 else 10)

        # Bank 2 (mid): Warm-amber backlit square rocker buttons (2x3) + rotary dial (Ref 3!)
        for r_i in range(2):
            for c_i in range(3):
                bx = -0.105 + c_i * 0.028
                bz = -0.032 + r_i * 0.034
                _add_glow_button(bm, sc_c + sc_r * bx + sc_u * bz + sc_n * 0.003,
                                 sc_r, sc_u, sc_n, w=0.018, h=0.016, d=0.008,
                                 mat_bezel=2, mat_lens=9 if not (r_i == 0 and c_i == 2) else 13)
        _add_knurled_dial(bm, sc_c + sc_r * (-0.005) + sc_u * (-0.010) + sc_n * 0.004,
                          sc_n, r=0.015, h=0.016, flutes=12, mat_metal=1, mat_cap=2)

        # Bank 3 (upper deck strip): Cyan indicator dots + toggles + knurled knobs
        for ui in range(8):
            ux = -0.290 + ui * 0.082
            _add_toggle_switch(bm, sc_c + sc_r * ux + sc_u * 0.066 + sc_n * 0.012,
                               sc_r, sc_u, sc_n, tilt_up=(ui % 2 == 0), guarded=(ui in (1, 5)),
                               mat_metal=1, mat_guard=2, scale=0.90)
            _add_glow_button(bm, sc_c + sc_r * (ux + 0.030) + sc_u * 0.068 + sc_n * 0.012,
                             sc_r, sc_u, sc_n, w=0.010, h=0.008, d=0.005,
                             mat_bezel=2, mat_lens=10 if ui % 2 == 0 else 9)

        # Starboard forward-mid console glowing amber/blue button clusters (Ref 3 right foreground!)
        if side > 0:
            for r_i in range(2):
                for c_i in range(3):
                    bx = 0.095 + c_i * 0.030
                    bz = -0.025 + r_i * 0.032
                    _add_glow_button(bm, sc_c + sc_r * bx + sc_u * bz + sc_n * 0.003,
                                     sc_r, sc_u, sc_n, w=0.019, h=0.015, d=0.008,
                                     mat_bezel=2, mat_lens=9 if r_i == 1 else 10)
            for ri in range(3):
                _add_ring_gauge_led(bm, sc_c + sc_r * (0.215 + ri * 0.034) + sc_u * (-0.024) + sc_n * 0.003,
                                    sc_n, r=0.010, mat_ring=1, mat_glow=10, mat_core=2)

    # ------------------------------------------------------------------
    # D. WEATHERED DARK-NAVY & CHARCOAL PILOT BUCKET SEAT (Ref 0 & Ref 3!)
    #    Crinkled dark-navy leather headrest & bolsters + bright cobalt piping
    #    + horizontally-ribbed charcoal fabric backrest & seat pan!
    # ------------------------------------------------------------------
    # Seat mounting base pedestal & steel slide rails
    _add_bevel_box(bm, Vector((0.0, -0.26, -0.665)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                   (0.0, 0.0, 0.0), (0.34, 0.42, 0.075), bevel_w=0.006, bevel_segs=2, mat_idx=0)
    for sx in (-0.145, 0.145):
        _add_cylinder(bm, Vector((sx, -0.46, -0.635)), Vector((sx, -0.02, -0.635)),
                      0.012, 0.012, segs=18, mat_idx=1)

    # Seat pan outer navy-leather shell + contoured thigh bolsters
    _add_bevel_box(bm, Vector((0.0, -0.18, -0.575)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                   (0.0, 0.0, 0.0), (0.44, 0.44, 0.088), bevel_w=0.018, bevel_segs=3, mat_idx=4, uv_scale=2.2)
    for sx in (-1.0, 1.0):
        _add_bevel_box(bm, Vector((sx * 0.215, -0.16, -0.525)),
                       Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                       (0.0, 0.0, 0.0), (0.088, 0.42, 0.115), bevel_w=0.022, bevel_segs=3, mat_idx=4, uv_scale=2.4)
    # 5 horizontally-ribbed quilted charcoal fabric seat cushion pads
    for ci in range(5):
        cy = -0.34 + ci * 0.078
        _add_bevel_box(bm, Vector((0.0, cy, -0.526)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                       (0.0, 0.0, 0.0), (0.31, 0.068, 0.036), bevel_w=0.010, bevel_segs=2, mat_idx=5, uv_scale=3.2)

    # Reclined ergonomic backrest frame (tilted 17 deg back from vertical)
    bk_r, bk_u, bk_f, bk_n = _panel_basis(yaw_deg=0.0, tilt_deg=-17.0, roll_deg=0.0)
    # Note: bk_n points forward (+Y, slightly up)! Let's ensure backrest front faces +Y toward pilot:
    bk_m = Matrix.Rotation(math.radians(17.0), 3, "X")
    sr = (bk_m @ Vector((1, 0, 0))).normalized()
    sf = (bk_m @ Vector((0, 1, 0))).normalized()  # points forward +Y & slightly up!
    su = (bk_m @ Vector((0, 0, 1))).normalized()  # points up & slightly back!
    bk_o = Vector((0.0, -0.405, -0.285))

    # Sculpted dark-navy crinkled leather outer backrest shell (tapered ergonomic silhouette!)
    back_shell_pts = [
        (-0.225, -0.240), ( 0.225, -0.240),
        ( 0.235,  0.040), ( 0.195,  0.225),
        ( 0.135,  0.305), (-0.135,  0.305),
        (-0.195,  0.225), (-0.235,  0.040),
    ]
    _add_extruded_poly(bm, bk_o, sr, su, sf, back_shell_pts, -0.085, 0.008,
                       bevel_w=0.018, bevel_segs=3, mat_idx=4, uv_scale=2.2)

    # Sculpted curved dark-navy leather side bolsters hugging pilot torso (Ref 0!)
    for side in (-1.0, 1.0):
        _add_bevel_box(bm, bk_o, sr, su, sf, (side * 0.202, 0.042, -0.040),
                       (0.082, 0.115, 0.380), bevel_w=0.022, bevel_segs=3, mat_idx=4, uv_scale=2.4)

    # 6 horizontally-ribbed quilted charcoal fabric backrest cushion pads (Ref 0!)
    for bi in range(6):
        bz = -0.185 + bi * 0.068
        bw = 0.305 - max(0.0, (bi - 3) * 0.028)
        _add_bevel_box(bm, bk_o, sr, su, sf, (0.0, 0.020, bz),
                       (bw, 0.042, 0.058), bevel_w=0.012, bevel_segs=2, mat_idx=5, uv_scale=3.2)

    # ICONIC CRINKLED DARK-NAVY LEATHER ROUNDED HEADREST WITH COBALT-BLUE PIPING! (Ref 0 & Ref 3!)
    hr_o = bk_o + su * 0.325 + sf * 0.010
    # Sculpted multi-ring pillowy rounded headrest cushion (32 segs around perimeter!)
    hr_rings_def = [
        (-0.072, 0.125, 0.118),
        (-0.056, 0.146, 0.136),
        (-0.018, 0.156, 0.146),
        ( 0.022, 0.152, 0.142),
        ( 0.052, 0.136, 0.126),
        ( 0.068, 0.104, 0.096),
    ]
    h_segs = 32
    hr_rings = []
    for fy, rx, rz in hr_rings_def:
        ring = []
        for k in range(h_segs):
            a = 2.0 * math.pi * k / float(h_segs)
            # Rounded-square pillow contour (super-ellipse) matching Jedi: Survivor Ref 3 headrest!
            ca, sa = math.cos(a), math.sin(a)
            sx_e = math.copysign(abs(ca) ** 0.72, ca) * rx
            sz_e = math.copysign(abs(sa) ** 0.72, sa) * rz
            ring.append(bm.verts.new(hr_o + sr * sx_e + su * sz_e + sf * fy))
        hr_rings.append(ring)
    hr_faces = []
    for ri in range(len(hr_rings) - 1):
        rA, rB = hr_rings[ri], hr_rings[ri + 1]
        for k in range(h_segs):
            nk = (k + 1) % h_segs
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = 4
            hr_faces.append(f)
    f_hb = bm.faces.new(list(reversed(hr_rings[0])))
    f_hf = bm.faces.new(hr_rings[-1])
    f_hb.material_index = 4
    f_hf.material_index = 4
    hr_faces.extend([f_hb, f_hf])
    bmesh.ops.recalc_face_normals(bm, faces=hr_faces)
    _apply_box_uv(bm, scale=2.6, faces=hr_faces)

    # Signature bright COBALT-BLUE leather piping cord running around headrest front & rear seams! (Ref 0 & 3!)
    for fy_p, rx_p, rz_p in [(0.040, 0.145, 0.135), (-0.048, 0.150, 0.140)]:
        pip_pts, pip_norms = [], []
        for k in range(h_segs + 1):
            a = 2.0 * math.pi * (k % h_segs) / float(h_segs)
            ca, sa = math.cos(a), math.sin(a)
            sx_e = math.copysign(abs(ca) ** 0.72, ca) * rx_p
            sz_e = math.copysign(abs(sa) ** 0.72, sa) * rz_p
            pip_pts.append(hr_o + sr * sx_e + su * sz_e + sf * fy_p)
            pip_norms.append((sr * ca + su * sa).normalized())
        pip_prof = [(math.cos(2 * math.pi * j / 8) * 0.0055,
                     math.sin(2 * math.pi * j / 8) * 0.0055) for j in range(8)]
        _add_swept_profile(bm, pip_pts, pip_norms, pip_prof, mat_idx=7, cap_ends=False, uv_scale=4.0)

    # Cobalt-blue stitched trim line bordering the backrest charcoal fabric insert (Ref 0!)
    trim_pts = [
        bk_o + sr * (-0.155) + su * (-0.215) + sf * 0.036,
        bk_o + sr * (-0.155) + su * ( 0.055) + sf * 0.036,
        bk_o + sr * (-0.115) + su * ( 0.185) + sf * 0.036,
        bk_o + sr * ( 0.115) + su * ( 0.185) + sf * 0.036,
        bk_o + sr * ( 0.155) + su * ( 0.055) + sf * 0.036,
        bk_o + sr * ( 0.155) + su * (-0.215) + sf * 0.036,
    ]
    _add_swept_profile(bm, trim_pts, [sf] * len(trim_pts),
                       [(math.cos(2 * math.pi * j / 8) * 0.0045,
                         math.sin(2 * math.pi * j / 8) * 0.0045) for j in range(8)],
                       mat_idx=7, cap_ends=True, uv_scale=4.0)

    # ------------------------------------------------------------------
    # E. REAR BULKHEAD AVIONICS BOX & UPPER HEADREST CONSOLE (Ref 0 rear!)
    #    Visible behind headrest when looking back or in 3/4 overview!
    # ------------------------------------------------------------------
    rb_c = Vector((0.0, -0.685, 0.045))
    _add_bevel_box(bm, rb_c, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                   (0.0, 0.0, 0.0), (0.64, 0.095, 0.34), bevel_w=0.006, bevel_segs=2, mat_idx=0)
    # Recessed dark-ABS rear avionics bay panels + glowing cyan/amber/green/red modules (Ref 0 upper-left!)
    for side in (-1.0, 1.0):
        mod_c = rb_c + Vector((side * 0.195, 0.054, 0.045))
        _add_bevel_box(bm, mod_c, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                       (0.0, 0.0, 0.0), (0.175, 0.036, 0.155), bevel_w=0.003, bevel_segs=2, mat_idx=2)
        # Small glowing blue status screens & amber/red/green diagnostic cubes
        _add_glow_button(bm, mod_c + Vector((-0.045, 0.018, 0.025)),
                         Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         w=0.032, h=0.058, d=0.006, mat_bezel=0, mat_lens=10)
        for ri, m_l in enumerate((10, 9, 12, 11)):
            _add_glow_button(bm, mod_c + Vector((0.032, 0.018, 0.048 - ri * 0.026)),
                             Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             w=0.022, h=0.016, d=0.006, mat_bezel=0, mat_lens=m_l)
        # Rear coiled power/oxygen conduit tucking behind seat shoulders
        _add_tube_curve(bm, Vector((side * 0.28, -0.66, -0.05)),
                        Vector((side * 0.34, -0.58, -0.14)),
                        Vector((side * 0.32, -0.52, -0.26)),
                        Vector((side * 0.24, -0.48, -0.36)),
                        r_base=0.014, r_amp=0.0028, ribs=16, steps=34, segs=14, mat_idx=6)

    # Center armored canopy actuator box behind headrest
    _add_bevel_box(bm, rb_c + Vector((0.0, 0.045, 0.085)),
                   Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                   (0.0, 0.0, 0.0), (0.16, 0.075, 0.14), bevel_w=0.005, bevel_segs=2, mat_idx=0)
    for sx in (-0.042, 0.042):
        _add_cylinder(bm, rb_c + Vector((sx, 0.065, 0.02)), rb_c + Vector((sx, 0.065, 0.175)),
                      0.014, 0.014, segs=20, bevel_caps=0.002, mat_idx=1)

    _finish_bm(bm, obj, smooth=True)
    return obj


# ==============================================================================
# 8. SMOOTH HIGH-RES TEARDROP CANOPY GLASS DOME (Z95_CanopyGlass)
#    ONLY mesh & material allowed to contain "Canopy", "Glass", or "Window"!
# ==============================================================================

def _build_canopy_glass(mats):
    obj = _new_mesh_obj("Z95_CanopyGlass", [mats["glass"]])
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    y_vals = [
        -0.740, -0.620, -0.480, -0.320, -0.160,  0.000,  0.160,  0.320,
         0.460,  0.575,  0.680,  0.780,  0.875,  0.960,  1.035,  1.095,  1.148,
    ]
    n_arc = 36
    rings = []
    for yy in y_vals:
        row = []
        for ai in range(n_arc + 1):
            frac = ai / float(n_arc)
            # Slightly proud (inset = -0.003) outside inner gasket to prevent any z-fighting
            p = _arch_point(yy, frac, rad_inset=-0.002)
            row.append(bm.verts.new(p))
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
# 9. EXACT 512x512 LIVE DIEGETIC HUD MESH (Z95_Console_HUD -> Z95_cockpit-HUD)
# ==============================================================================

def _resolve_atlas_key(key):
    for base in HUD_RECTS.keys():
        if key == base or key.startswith(base + "_"):
            return base
    raise KeyError(f"Unknown HUD spec key: {key}")


def _build_hud_mesh(mats, hud_specs):
    obj = _new_mesh_obj("Z95_Console_HUD", [mats["hud"]])
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    for key, spec in hud_specs.items():
        atlas_key = _resolve_atlas_key(key)
        x0, y0, x1, y1 = HUD_RECTS[atlas_key]
        rect_w = float(x1 - x0)
        rect_h = float(y1 - y0)
        rect_aspect = rect_w / rect_h

        u0, u1 = x0 / 512.0, x1 / 512.0
        v_top = 1.0 - (y0 / 512.0)
        v_bot = 1.0 - (y1 / 512.0)

        kind, ctr, r_v, u_v, n_v, w, h = spec
        geom_aspect = w / h
        err_pct = abs(geom_aspect - rect_aspect) / rect_aspect * 100.0
        assert err_pct < 1.0, (
            f"HUD aspect distortion >= 1% on {key}: geom={geom_aspect:.4f} vs rect={rect_aspect:.4f} ({err_pct:.2f}%)"
        )

        if kind == "disc":
            segs = 36 if atlas_key == "Z95_RADAR_RIGHT" else 32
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
# 10. 4-VIEW HIGH-RES STUDIO SHOWCASE RENDERER (1920x1080 = 2x2 x 960x540)
# ==============================================================================

def _point_camera(cam_obj, loc, target, fov_v_deg=66.0):
    cam_obj.location = Vector(loc)
    direction = (Vector(target) - Vector(loc)).normalized()
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    cam_obj.data.sensor_fit = "VERTICAL"
    cam_obj.data.sensor_height = 24.0
    cam_obj.data.lens = 12.0 / math.tan(math.radians(fov_v_deg * 0.5))


def _render_studio_showcase():
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    panel_w, panel_h = 960, 540
    scene.render.resolution_x = panel_w
    scene.render.resolution_y = panel_h
    scene.render.image_settings.file_format = "PNG"

    w = bpy.data.worlds.new("Z95StudioWorld")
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
    ramp.color_ramp.elements[0].color = (0.020, 0.028, 0.048, 1.0)
    ramp.color_ramp.elements[1].position = 0.50
    ramp.color_ramp.elements[1].color = (0.14, 0.21, 0.34, 1.0)
    e_top = ramp.color_ramp.elements.new(0.88)
    e_top.color = (0.04, 0.08, 0.16, 1.0)
    map_r = w_nt.nodes.new("ShaderNodeMapRange")
    map_r.inputs["From Min"].default_value = -0.3
    map_r.inputs["From Max"].default_value = 0.8
    bg.inputs["Strength"].default_value = 0.82
    w_nt.links.new(tex_coord.outputs["Generated"], sep_xyz.inputs["Vector"])
    w_nt.links.new(sep_xyz.outputs["Z"], map_r.inputs["Value"])
    w_nt.links.new(map_r.outputs["Result"], ramp.inputs["Fac"])
    w_nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    w_nt.links.new(bg.outputs["Background"], w_out.inputs["Surface"])

    def add_light(name, ltype, loc, rot_deg, energy, col, size=0.6):
        ld = bpy.data.lights.new(name=name, type=ltype)
        ld.energy = energy
        ld.color = col
        if ltype == "AREA":
            ld.size = size
        lo = bpy.data.objects.new(name, ld)
        lo.location = Vector(loc)
        lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lo)

    add_light("KeySun", "SUN", (2.0, 2.2, 2.8), (44.0, 18.0, -135.0), 3.6, (1.0, 0.96, 0.90))
    add_light("RimLeft", "AREA", (-1.10, 0.35, 0.65), (50.0, 0.0, -68.0), 38.0, (0.86, 0.94, 1.0), 0.85)
    add_light("RimRight", "AREA", ( 1.10, 0.35, 0.65), (50.0, 0.0,  68.0), 34.0, (1.0, 0.92, 0.84), 0.85)
    add_light("DashFill", "AREA", (0.0, 0.02, 0.24), (82.0, 0.0, 0.0), 11.0, (0.90, 0.96, 1.0), 0.65)
    add_light("ConsoleGlowC", "POINT", (0.0, 0.56, -0.32), (0, 0, 0), 2.4, (0.55, 0.95, 0.72))
    add_light("ConsoleGlowL", "POINT", (-0.30, 0.25, -0.28), (0, 0, 0), 2.6, (1.0, 0.68, 0.28))
    add_light("ConsoleGlowR", "POINT", ( 0.32, 0.45, -0.15), (0, 0, 0), 2.8, (0.38, 0.78, 1.0))
    add_light("TopOverview", "AREA", (0.35, 0.15, 1.48), (14.0, 16.0, 0.0), 54.0, (0.96, 0.97, 1.0), 1.15)

    cam_d = bpy.data.cameras.new("StudioCam")
    cam_d.clip_start = 0.02
    cam_o = bpy.data.objects.new("StudioCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o

    glass_obj = bpy.data.objects.get("Z95_CanopyGlass")
    font_lbl = _load_pil_font(15)
    font_sm = _load_pil_font(12)

    views = [
        ("1. PILOT EYE FORWARD POV (0,0,0) 66 FOV + CLEAR COMBAT WINDOW",
         (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), 66.0, True, True),
        ("2. HIGH 3/4 INTERIOR OVERVIEW (ARCH, SEAT & 3-CANISTER AVIONICS BAY)",
         (1.22, -0.58, 0.94), (0.02, 0.32, -0.26), 48.0, False, False),
        ("3. CENTER CONSOLE, TWIN BLUE RADARS, STICK, KEYPAD & PEDALS (REF 1/3)",
         (-0.08, 0.06, -0.05), (0.06, 0.72, -0.30), 56.0, False, False),
        ("4. NAVY LEATHER HEADREST, PORT THROTTLE, SWITCHBOARDS & HOSES (REF 3)",
         (-0.18, -0.44, 0.10), (0.02, 0.46, -0.34), 60.0, False, False),
    ]

    imgs = []
    for idx, (title, loc, tgt, fov_v, show_glass, draw_ret) in enumerate(views):
        if glass_obj is not None:
            glass_obj.hide_render = not show_glass
        _point_camera(cam_o, loc, tgt, fov_v)
        tmp_p = os.path.join(TEX_DIR, f"z95_panel_{idx + 1}.png")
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
            dr.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], outline=(255, 192, 64), width=2)
            dr.line([(cx - 18, cy), (cx + 18, cy)], fill=(255, 192, 64), width=1)
            dr.line([(cx, cy - 18), (cx, cy + 18)], fill=(255, 192, 64), width=1)
        dr.rectangle([0, 0, panel_w, 28], fill=(10, 12, 16))
        dr.text((12, 6), title, fill=(242, 246, 252), font=font_lbl)
        imgs.append(im)

    if glass_obj is not None:
        glass_obj.hide_render = False

    sheet = Image.new("RGB", (panel_w * 2, panel_h * 2), (14, 16, 20))
    for idx, im in enumerate(imgs):
        sheet.paste(im, ((idx % 2) * panel_w, (idx // 2) * panel_h))
    sheet.save(OUT_STUDIO, format="PNG")
    print(f"[STUDIO] Saved 4-view showcase -> {OUT_STUDIO}")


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
            ix = min(ax1, bx1) - max(ax0, bx0)
            iy = min(ay1, by1) - max(ay0, by0)
            if ix > 0 and iy > 0:
                print(f"[AUDIT] Note: contract rect border overlap {ix}x{iy}px: {keys[i]} vs {keys[j]}")
                assert min(ix, iy) <= 4, f"Major HUD_RECTS overlap ({ix}x{iy}): {keys[i]} vs {keys[j]}"


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _audit_hud_rects_no_overlap()

    print("[Z-95 v0.25.7 XHigh] Synthesizing 2K/1K/512 PBR Jedi: Survivor textures & materials...")
    mats = _build_all_materials()

    print("[Z-95 v0.25.7 XHigh] Sculpting film-reference Z-95 Headhunter cockpit...")
    arch_tub_obj = _build_structural_arch_and_tub(mats)
    console_obj, hud_specs = _build_center_console(mats)
    fwd_bay_obj = _build_forward_avionics_bay(mats)
    seat_ctrl_obj = _build_controls_pedals_and_seat(mats, hud_specs)
    glass_obj = _build_canopy_glass(mats)
    hud_obj = _build_hud_mesh(mats, hud_specs)

    export_objs = [arch_tub_obj, console_obj, fwd_bay_obj, seat_ctrl_obj, glass_obj, hud_obj]

    tot_tris = 0
    bb_min = Vector((1e9, 1e9, 1e9))
    bb_max = Vector((-1e9, -1e9, -1e9))
    all_mat_names = []
    for obj in export_objs:
        nlow = obj.name.lower()
        if obj.name != "Z95_CanopyGlass":
            assert not any(k in nlow for k in ("glass", "canopy", "window")), f"Forbidden glass name: {obj.name}"
        if obj.name != "Z95_Console_HUD":
            assert "hud" not in nlow, f"Forbidden hud name: {obj.name}"
        for mat in obj.data.materials:
            if mat.name not in all_mat_names:
                all_mat_names.append(mat.name)
            mlow = mat.name.lower()
            if mat.name != "Z95_CanopyGlass":
                assert not any(k in mlow for k in ("glass", "canopy", "window")), f"Forbidden glass mat: {mat.name}"
            if mat.name != "Z95_cockpit-HUD":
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
        print(f"  Mesh {obj.name:26s}: {tris:6d} tris | mats={len(obj.data.materials)}")

    # Audit every HUD polygon faces toward pilot eye (dot(normal, eye - center) > 0)
    facing_eye = 0
    for poly in hud_obj.data.polygons:
        to_eye = (Vector((0.0, 0.0, 0.0)) - poly.center).normalized()
        if poly.normal.dot(to_eye) > 0.0:
            facing_eye += 1
    print(f"[AUDIT] Total Triangles: {tot_tris} (target 45,000 - 70,000, sweet spot 48k - 65k)")
    print(f"[AUDIT] BBox Blender: min=({bb_min.x:.3f}, {bb_min.y:.3f}, {bb_min.z:.3f}) "
          f"max=({bb_max.x:.3f}, {bb_max.y:.3f}, {bb_max.z:.3f})")
    print(f"[AUDIT] Real z-95.glb cutout limits: X=[-0.72,0.72], Y=[-1.85,1.18], Z=[-0.78,0.72]")
    print(f"[AUDIT] HUD faces_toward_pilot_eye={facing_eye}/{len(hud_obj.data.polygons)}")
    print(f"[AUDIT] Exported Materials ({len(all_mat_names)}): {all_mat_names}")
    assert facing_eye == len(hud_obj.data.polygons), "HUD face not facing pilot eye!"

    # Audit cutout fit
    assert abs(bb_min.x) <= 0.70 and abs(bb_max.x) <= 0.70, f"X exceeds fuselage cutout: {bb_min.x}..{bb_max.x}"
    assert bb_min.y >= -0.95 and bb_max.y <= 1.20, f"Y exceeds fuselage cutout: {bb_min.y}..{bb_max.y}"
    assert bb_min.z >= -0.77 and bb_max.z <= 0.55, f"Z exceeds fuselage cutout: {bb_min.z}..{bb_max.z}"

    opaque_objs = [o for o in export_objs if o.name != "Z95_CanopyGlass"]
    viols = _audit_clear_combat_window(opaque_objs)
    print(f"[AUDIT] Clear Combat Window (+-17H x [-7..+23V]) violations: {len(viols)}")
    for v_info in viols:
        print("  VIOLATION:", v_info)
    assert len(viols) == 0, f"Combat window obstructed! {viols[:6]}"

    # Audit primary HUD screen framing inside 66 deg 16:9 Pilot POV
    for skey in ("Z95_MAIN_CRT", "Z95_RADAR_RIGHT", "Z95_RADAR_LEFT",
                 "Z95_BROW_STRIP", "Z95_RIGHT_GAUGE", "Z95_SIDE_BLUE_R_1",
                 "Z95_SIDE_BLUE_R_2", "Z95_SIDE_LEFT_L_1"):
        spec = hud_specs[skey]
        kind, ctr, r_v, u_v, _, w, h = spec
        pts = []
        if kind == "disc":
            for a_d in range(0, 360, 45):
                ar = math.radians(a_d)
                pts.append(ctr + r_v * (math.cos(ar) * w * 0.5) + u_v * (math.sin(ar) * h * 0.5))
        else:
            for sx in (-0.5, 0.5):
                for sz in (-0.5, 0.5):
                    pts.append(ctr + r_v * (sx * w) + u_v * (sz * h))
        us = [_proj_66_16x9(p)[0] for p in pts]
        vs = [_proj_66_16x9(p)[1] for p in pts]
        print(f"  Framing {skey:20s}: u=[{min(us):+.3f}, {max(us):+.3f}] v=[{min(vs):+.3f}, {max(vs):+.3f}]")

    bpy.ops.object.select_all(action="DESELECT")
    for obj in export_objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = console_obj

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
    glb_bytes = os.path.getsize(OUT_GLB)
    glb_mb = glb_bytes / (1024.0 * 1024.0)
    print(f"[EXPORT] Done! File size: {glb_mb:.2f} MB ({glb_bytes} bytes)")

    _render_studio_showcase()


if __name__ == "__main__":
    main()
