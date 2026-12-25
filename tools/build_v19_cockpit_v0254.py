# ==============================================================================
# Omega Squadrons v0.25.4 - XHigh Film-Reference AAA V-19 Torrent Cockpit
# Slayn & Korpil V-19 Torrent Starfighter (Star Wars: The Clone Wars)
#
# Built for Blender 5.3.1 -> Packed GLB for Godot 4 (assets/fotg/cockpits/v19.glb)
# Strictly 7-bit ASCII. Zero primitive placeholders. Target: 40,000-55,000 tris.
# ==============================================================================

import os
import math
import tempfile
import bpy
import bmesh
from mathutils import Vector, Matrix
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

OUT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\cockpits\v19.glb"
OUT_STUDIO = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0254_v19_cockpit_studio.png"
)

TEX_DIR = os.path.join(tempfile.gettempdir(), "v19_cockpit_v0254_tex")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(os.path.dirname(OUT_STUDIO), exist_ok=True)

# Exact 512x512 non-overlapping pixel rect dictionary for V19_cockpit-HUD
# UV conversion: u = x / 512.0, v = 1.0 - (y / 512.0)
HUD_RECTS = {
    "V19_RING_UL":    (  8,   8, 172, 136),  # 164x128 upper-left (~10:15) curved golden throttle fan gauge
    "V19_TOP_CAP":    (184,   8, 328, 136),  # 144x128 12 o'clock pentagonal/house top capstone tactical readout
    "V19_RING_UC":    (340,   8, 504, 136),  # 164x128 upper-center (~12 o'clock) dual sub-window + crimson bar
    "V19_RING_LL":    (  8, 152, 156, 328),  # 148x176 lower-left (~8:15) golden Aurebesh telemetry readout
    "V19_CENTER_HUB": (168, 152, 344, 328),  # 176x176 (1:1 disc) center display: amber Aurebesh + violet 3D vector grid
    "V19_RING_UR":    (356, 152, 504, 328),  # 148x176 upper-right (~2:15) crimson-red 3-spoke shield/weapon reticle
    "V19_RING_BOT":   (  8, 344, 168, 504),  # 160x160 bottom (~6 o'clock) crimson-orange thruster/hull schematic
    "V19_RING_LR":    (180, 344, 344, 504),  # 164x160 lower-right (~4:15) golden tactical radar globe + ladder
    "V19_SIDE_PODS":  (356, 344, 504, 504),  # 148x160 flanking upper-left/right outer pods + side console mini-strips
}

# Shared geometric constants for the Clone Wars circular radial rosette console
# Pilot eye at (0, 0, 0), +Y forward, +Z up, +X right
ROS_CENTER = Vector((0.0, 0.700, -0.278))
ROS_TILT_DEG = 36.0  # Tilted back 36 deg from vertical so face looks squarely toward pilot eye
ROS_R_OUTER = 0.144  # Outer radius of main circular gunmetal rosette bezel
ROS_R_WEDGE_OUT = 0.128
ROS_R_WEDGE_IN = 0.079
ROS_R_HUB_OUT = 0.067
ROS_R_HUB_RX = 0.057
ROS_R_HUB_RZ = 0.051

# Exact angular spans (deg, standard math: 0=+X right, 90=+Z top, 180=-X left, -90=-Z bottom)
# 6 radial wedge instrument bays separated by thick machined gunmetal radial spokes!
WEDGE_DEFS = [
    # (key, a_start_deg, a_end_deg)
    ("V19_RING_UC",   64.0,  116.0),   # 12 o'clock dual sub-window + crimson status bar
    ("V19_RING_UL",  131.0,  175.0),   # ~10 o'clock curved golden-cream fan gauge
    ("V19_RING_LL",  190.0,  238.0),   # ~8 o'clock warm amber Aurebesh readout
    ("V19_RING_BOT", 252.0,  288.0),   # ~6 o'clock crimson-orange thruster schematic
    ("V19_RING_LR",  302.0,  347.0),   # ~4 o'clock golden attitude globe + ladder
    ("V19_RING_UR",    2.0,   49.0),   # ~2 o'clock crimson 3-spoke shield/weapon reticle
]

SPOKE_ANGLES_DEG = [56.5, 123.5, 182.5, 245.0, 295.0, 354.5]


def _ros_frame():
    tilt = math.radians(ROS_TILT_DEG)
    right = Vector((1.0, 0.0, 0.0))
    up = Vector((0.0, math.sin(tilt), math.cos(tilt))).normalized()
    fwd = Vector((0.0, math.cos(tilt), -math.sin(tilt))).normalized()
    # -fwd points out of console face toward pilot eye
    return ROS_CENTER.copy(), right, up, fwd


def _wedge_local_bounds(a0_deg, a1_deg, r_in, r_out, steps=24):
    xs, zs = [], []
    for i in range(steps + 1):
        a = math.radians(a0_deg + (a1_deg - a0_deg) * (i / float(steps)))
        ca, sa = math.cos(a), math.sin(a)
        xs.append(ca * r_in)
        xs.append(ca * r_out)
        zs.append(sa * r_in)
        zs.append(sa * r_out)
    return min(xs), max(xs), min(zs), max(zs)


# ==============================================================================
# 1. PROCEDURAL 2K / 1K / 512 PBR TEXTURE SYNTHESIS (NumPy + PIL)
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
    # 2048x2048 Anodized dark charcoal-titanium aerospace gunmetal alloy
    # metallic = 0.58..0.72 -> 0.94 on worn edges; roughness = 0.24..0.40, 0.62 in crevices
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=101)
    n2 = _fbm_noise(S, S, 5, seed=107)
    n3 = _fbm_noise(S, S, 4, seed=113)

    rng_b = np.random.default_rng(127)
    br = rng_b.normal(0.0, 1.0, (S, 80)).astype(np.float32)
    brush = np.asarray(
        Image.fromarray(np.clip(br * 42 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    sc_im = Image.new("L", (S, S), 0)
    sd = ImageDraw.Draw(sc_im)
    rng_s = np.random.default_rng(131)
    for _ in range(1400):
        x0 = int(rng_s.integers(0, S))
        y0 = int(rng_s.integers(0, S))
        ang = float(rng_s.uniform(0.0, math.pi * 2.0))
        ln = float(rng_s.uniform(12.0, 82.0))
        sd.line([(x0, y0), (int(x0 + math.cos(ang) * ln), int(y0 + math.sin(ang) * ln))],
                fill=int(rng_s.integers(85, 225)), width=1)

    panel_im = Image.new("L", (S, S), 214)
    edge_im = Image.new("L", (S, S), 0)
    crev_im = Image.new("L", (S, S), 0)
    pd = ImageDraw.Draw(panel_im)
    ed = ImageDraw.Draw(edge_im)
    cd = ImageDraw.Draw(crev_im)

    step = 256
    for k in range(0, S, step):
        pd.line([(k, 0), (k, S)], fill=28, width=5)
        pd.line([(0, k), (S, k)], fill=28, width=5)
        cd.line([(k, 0), (k, S)], fill=225, width=9)
        cd.line([(0, k), (S, k)], fill=225, width=9)
        ed.line([(k + 5, 0), (k + 5, S)], fill=205, width=4)
        ed.line([(0, k + 5), (S, k + 5)], fill=205, width=4)

    for gy in range(0, S, 512):
        for gx in range(0, S, 512):
            pd.rectangle([gx + 40, gy + 40, gx + 472, gy + 232], outline=48, width=4)
            ed.rectangle([gx + 44, gy + 44, gx + 468, gy + 228], outline=170, width=3)
            for si in range(3):
                sy = gy + 300 + si * 32
                pd.rectangle([gx + 64, sy, gx + 224, sy + 11], fill=46)
                cd.rectangle([gx + 62, sy - 2, gx + 226, sy + 13], fill=200)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(0.9)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.4)), dtype=np.float32) / 255.0
    crev = np.asarray(crev_im.filter(ImageFilter.GaussianBlur(2.2)), dtype=np.float32) / 255.0
    scratches = np.asarray(sc_im.filter(ImageFilter.GaussianBlur(0.4)), dtype=np.float32) / 255.0

    wear = np.clip(edge * (0.30 + 1.35 * np.clip(n2 - 0.38, 0.0, 1.0)) + scratches * 0.48, 0.0, 1.0)
    grime = np.clip(crev * 0.82 + np.clip((n1 - 0.58) * 1.4, 0.0, 1.0) * 0.28, 0.0, 1.0)

    # Warm-slate dark gunmetal matching Clone Wars V-19 rosette housing
    base_r = 40.0 + (n1 - 0.5) * 14.0 + brush * 10.0 - grime * 14.0
    base_g = 43.0 + (n1 - 0.5) * 14.0 + brush * 10.0 - grime * 14.0
    base_b = 49.0 + (n1 - 0.5) * 15.0 + brush * 11.0 - grime * 13.0

    r = base_r * (1.0 - wear * 0.72) + 178.0 * (wear * 0.72)
    g = base_g * (1.0 - wear * 0.72) + 182.0 * (wear * 0.72)
    b = base_b * (1.0 - wear * 0.72) + 190.0 * (wear * 0.72)

    ao = np.clip(0.36 + 0.64 * panel, 0.28, 1.0)
    albedo_u8 = np.clip(np.stack([r * ao, g * ao, b * ao], axis=-1), 0, 255).astype(np.uint8)

    rough = 0.31 + (n2 - 0.5) * 0.14 + brush * 0.06
    rough = rough * (1.0 - grime * 0.80) + 0.62 * (grime * 0.80)
    rough = rough * (1.0 - wear * 0.62) + 0.17 * (wear * 0.62)
    rough = np.clip(rough, 0.16, 0.66)

    metal = 0.64 + (n3 - 0.5) * 0.14 - grime * 0.26
    metal = metal * (1.0 - wear) + 0.94 * wear
    metal = np.clip(metal, 0.28, 0.95)

    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    height = panel * 0.56 + n2 * 0.18 + brush * 0.14 + n3 * 0.08 - scratches * 0.14
    normal_u8 = _height_to_normal(height, strength=3.1)

    return (
        _save_tex(albedo_u8, "v19_gunmetal_col.jpg", quality=92),
        _save_tex(orm, "v19_gunmetal_orm.jpg", quality=90),
        _save_tex(normal_u8, "v19_gunmetal_nrm.png", is_png=True),
    )


def _gen_brushed_steel_1k():
    # 1024x1024 Machined Brushed Steel / Titanium Hardware
    # metallic = 0.92..0.96, roughness = 0.14..0.28
    S = 1024
    n1 = _fbm_noise(S, S, 4, seed=211)
    rng = np.random.default_rng(223)
    st1 = rng.normal(0.0, 1.0, (S, 40)).astype(np.float32)
    streak = np.asarray(
        Image.fromarray(np.clip(st1 * 46 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5
    st2 = rng.normal(0.0, 1.0, (S, 120)).astype(np.float32)
    fine_s = np.asarray(
        Image.fromarray(np.clip(st2 * 40 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    v = np.clip(184.0 + streak * 34.0 + fine_s * 16.0 + (n1 - 0.5) * 16.0, 114, 242)
    col_u8 = np.stack([v * 0.98, v, v * 1.03], axis=-1).clip(0, 255).astype(np.uint8)
    rough = np.clip(0.20 + streak * 0.08 + fine_s * 0.05 + (n1 - 0.5) * 0.05, 0.14, 0.28)
    metal = np.clip(0.94 + streak * 0.03, 0.92, 0.96)
    ao = np.clip(0.92 + streak * 0.08, 0.80, 1.0)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    nrm_u8 = _height_to_normal(0.5 + streak * 0.40 + fine_s * 0.22 + n1 * 0.12, strength=2.4)

    return (
        _save_tex(col_u8, "v19_steel_col.jpg", quality=92),
        _save_tex(orm, "v19_steel_orm.jpg", quality=90),
        _save_tex(nrm_u8, "v19_steel_nrm.png", is_png=True),
    )


def _gen_republic_hull_1k():
    # 1024x1024 Republic weathered off-white (u=0..0.50), maroon-crimson (u=0.50..0.85),
    # and canon olive-green nose coaming sensor accent (u=0.85..1.00)
    # metallic = 0.14 enamel -> 0.86 chipped edges; roughness = 0.26..0.42
    S = 1024
    n1 = _fbm_noise(S, S, 5, seed=307)
    n2 = _fbm_noise(S, S, 4, seed=313)

    panel_im = Image.new("L", (S, S), 212)
    edge_im = Image.new("L", (S, S), 0)
    pd = ImageDraw.Draw(panel_im)
    ed = ImageDraw.Draw(edge_im)
    for k in range(0, S, 128):
        pd.line([(k, 0), (k, S)], fill=44, width=3)
        pd.line([(0, k), (S, k)], fill=44, width=3)
        ed.line([(k + 3, 0), (k + 3, S)], fill=205, width=3)
        ed.line([(0, k + 3), (S, k + 3)], fill=205, width=3)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
    chip = np.clip(edge * np.clip((n1 - 0.45) * 3.0, 0.0, 1.0), 0.0, 1.0)
    grime = np.clip((n1 - 0.46) * 1.7, 0.0, 1.0)

    col = np.zeros((S, S, 3), dtype=np.float32)
    s1 = int(S * 0.50)
    s2 = int(S * 0.85)

    # Zone 1 (0.00..0.50): Republic off-white hull enamel
    col[:, :s1, 0] = 218.0 - grime[:, :s1] * 34.0 + (n2[:, :s1] - 0.5) * 14.0
    col[:, :s1, 1] = 214.0 - grime[:, :s1] * 35.0 + (n2[:, :s1] - 0.5) * 14.0
    col[:, :s1, 2] = 204.0 - grime[:, :s1] * 32.0 + (n2[:, :s1] - 0.5) * 13.0

    # Zone 2 (0.50..0.85): Deep weathered Republic maroon-crimson cowl & fin enamel (Ref 1/2/3!)
    col[:, s1:s2, 0] = 104.0 - grime[:, s1:s2] * 24.0 + (n2[:, s1:s2] - 0.5) * 14.0
    col[:, s1:s2, 1] =  28.0 - grime[:, s1:s2] * 10.0 + (n2[:, s1:s2] - 0.5) *  8.0
    col[:, s1:s2, 2] =  24.0 - grime[:, s1:s2] *  9.0 + (n2[:, s1:s2] - 0.5) *  7.0

    # Zone 3 (0.85..1.00): Canon Republic olive-lime nose accent plate (Ref 2 & Ref 3!)
    col[:, s2:, 0] = 126.0 - grime[:, s2:] * 20.0 + (n2[:, s2:] - 0.5) * 12.0
    col[:, s2:, 1] = 142.0 - grime[:, s2:] * 22.0 + (n2[:, s2:] - 0.5) * 12.0
    col[:, s2:, 2] =  44.0 - grime[:, s2:] * 10.0 + (n2[:, s2:] - 0.5) *  8.0

    # Chipped bare alloy exposure on panel edges
    col = col * (1.0 - chip[..., None] * 0.76) + np.array([164.0, 168.0, 174.0], dtype=np.float32) * (chip[..., None] * 0.76)

    ao = np.clip(0.50 + 0.50 * panel, 0.42, 1.0)
    albedo_u8 = np.clip(col * ao[..., None], 0, 255).astype(np.uint8)
    rough = np.clip(0.32 + grime * 0.10 + (n2 - 0.5) * 0.08 - chip * 0.12, 0.24, 0.44)
    metal = np.clip(0.14 + chip * 0.72, 0.14, 0.86)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    nrm_u8 = _height_to_normal(panel * 0.62 + n2 * 0.28 - chip * 0.16, strength=2.5)

    return (
        _save_tex(albedo_u8, "v19_republic_hull_col.jpg", quality=92),
        _save_tex(orm, "v19_republic_hull_orm.jpg", quality=90),
        _save_tex(nrm_u8, "v19_republic_hull_nrm.png", is_png=True),
    )


def _gen_molded_plastic_512():
    # 512x512 True Dielectric Dark Charcoal/Olive Molded Aerospace ABS Plastic
    # metallic = 0.0 everywhere, roughness = 0.18..0.30, paired with Coat 0.78 / 0.09!
    S = 512
    n1 = _fbm_noise(S, S, 4, seed=401)
    n2 = _fbm_noise(S, S, 5, seed=409)

    mold_im = Image.new("L", (S, S), 228)
    md = ImageDraw.Draw(mold_im)
    for k in range(0, S, 128):
        md.line([(k, 0), (k, S)], fill=104, width=2)
        md.line([(0, k), (S, k)], fill=104, width=2)
    mold = np.asarray(mold_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0

    r = np.clip((26.0 + (n1 - 0.5) * 7.0) * (0.68 + 0.32 * mold), 14, 42)
    g = np.clip((28.0 + (n1 - 0.5) * 7.0) * (0.68 + 0.32 * mold), 15, 44)
    b = np.clip((25.0 + (n1 - 0.5) * 7.0) * (0.68 + 0.32 * mold), 14, 41)
    albedo_u8 = np.stack([r, g, b], axis=-1).astype(np.uint8)

    rough = np.clip(0.22 + (n1 - 0.5) * 0.08 + (1.0 - mold) * 0.10, 0.18, 0.30)
    metal = np.zeros((S, S), dtype=np.float32)
    ao = np.clip(0.70 + 0.30 * mold, 0.54, 1.0)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    nrm_u8 = _height_to_normal(mold * 0.74 + n2 * 0.16 + n1 * 0.10, strength=1.1)

    return (
        _save_tex(albedo_u8, "v19_molded_plastic_col.jpg", quality=90),
        _save_tex(orm, "v19_molded_plastic_orm.jpg", quality=88),
        _save_tex(nrm_u8, "v19_molded_plastic_nrm.png", is_png=True),
    )


def _gen_seat_leather_512():
    # 512x512 Pebbled Reddish-Brown / Dark Maroon Republic Seat Leather (Ref 2 & Ref 3!)
    # metallic = 0.0 everywhere, roughness = 0.56..0.70
    S = 512
    n1 = _fbm_noise(S, S, 5, seed=503)
    n2 = _fbm_noise(S, S, 6, seed=509)

    stitch_im = Image.new("L", (S, S), 216)
    sd = ImageDraw.Draw(stitch_im)
    for y in range(64, S, 128):
        sd.line([(0, y), (S, y)], fill=58, width=5)
        for x in range(8, S, 16):
            sd.line([(x, y - 5), (x + 7, y - 5)], fill=160, width=2)
    stitch = np.asarray(stitch_im.filter(ImageFilter.GaussianBlur(1.3)), dtype=np.float32) / 255.0

    # Rich reddish-brown / rust-maroon Republic pilot seat cushion tone
    r = np.clip((118.0 + (n1 - 0.5) * 22.0 + (n2 - 0.5) * 12.0) * (0.56 + 0.44 * stitch), 42, 152)
    g = np.clip(( 46.0 + (n1 - 0.5) * 12.0 + (n2 - 0.5) *  8.0) * (0.56 + 0.44 * stitch), 16,  68)
    b = np.clip(( 28.0 + (n1 - 0.5) *  8.0 + (n2 - 0.5) *  6.0) * (0.56 + 0.44 * stitch), 10,  46)
    albedo_u8 = np.stack([r, g, b], axis=-1).astype(np.uint8)

    rough = np.clip(0.62 + (n2 - 0.5) * 0.14 + (1.0 - stitch) * 0.08, 0.56, 0.70)
    metal = np.zeros((S, S), dtype=np.float32)
    ao = np.clip(0.54 + 0.46 * stitch, 0.44, 1.0)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    nrm_u8 = _height_to_normal(stitch * 0.54 + n2 * 0.36 + n1 * 0.10, strength=2.4)

    return (
        _save_tex(albedo_u8, "v19_seat_leather_col.jpg", quality=90),
        _save_tex(orm, "v19_seat_leather_orm.jpg", quality=88),
        _save_tex(nrm_u8, "v19_seat_leather_nrm.png", is_png=True),
    )


def _gen_v19_hud_preview_512():
    # Crisp 512x512 Clone Wars V-19 Torrent Rosette Console Preview Atlas
    # Matches exact primary hero reference (amber-gold / olive-cream / violet-magenta / crimson!)
    S = 512
    im = Image.new("RGB", (S, S), (10, 9, 8))
    dr = ImageDraw.Draw(im)
    f_md = _load_pil_font(12)
    f_sm = _load_pil_font(10)
    f_xs = _load_pil_font(8)

    bg_olive = (18, 17, 10)
    olive_dim = (88, 78, 34)
    olive_mid = (146, 132, 62)
    gold = (242, 198, 74)
    gold_hi = (255, 236, 156)
    cream = (252, 244, 198)
    amber = (246, 168, 48)
    crim = (242, 66, 48)
    crim_hi = (255, 118, 82)
    vio = (188, 126, 255)
    vio_hi = (228, 178, 255)

    def _wedge_px_mapper(key, a0_deg, a1_deg):
        x0, y0, x1, y1 = HUD_RECTS[key]
        xmin, xmax, zmin, zmax = _wedge_local_bounds(a0_deg, a1_deg, ROS_R_WEDGE_IN, ROS_R_WEDGE_OUT)
        dx = max(xmax - xmin, 1e-6)
        dz = max(zmax - zmin, 1e-6)

        def to_px(lx, lz):
            fx = (lx - xmin) / dx
            fz = (lz - zmin) / dz
            px = x0 + fx * (x1 - x0)
            py = y1 - fz * (y1 - y0)
            return (px, py)

        def polar_px(a_deg, r):
            ar = math.radians(a_deg)
            return to_px(math.cos(ar) * r, math.sin(ar) * r)

        return x0, y0, x1, y1, to_px, polar_px

    def _draw_wedge_shell(key, a0_deg, a1_deg, fill_c=bg_olive, border_c=olive_mid):
        x0, y0, x1, y1, to_px, polar_px = _wedge_px_mapper(key, a0_deg, a1_deg)
        dr.rectangle([x0, y0, x1, y1], fill=fill_c)
        pts_out = [polar_px(a0_deg + (a1_deg - a0_deg) * (i / 18.0), ROS_R_WEDGE_OUT - 0.0025) for i in range(19)]
        pts_in = [polar_px(a1_deg - (a1_deg - a0_deg) * (i / 18.0), ROS_R_WEDGE_IN + 0.0025) for i in range(19)]
        poly = pts_out + pts_in
        dr.polygon(poly, fill=(28, 24, 12), outline=border_c)
        dr.line(poly + [poly[0]], fill=border_c, width=3)
        return x0, y0, x1, y1, to_px, polar_px

    def _draw_aurebesh_line(px, py, count, w_g=6, h_g=8, col=gold, gap=2):
        # Stylized Clone Wars Aurebesh-like geometric bar glyphs
        for gi in range(count):
            gx = px + gi * (w_g + gap)
            kind = (gi * 7 + int(px)) % 5
            if kind == 0:
                dr.rectangle([gx, py, gx + w_g, py + 2], fill=col)
                dr.rectangle([gx, py + h_g - 2, gx + w_g, py + h_g], fill=col)
                dr.rectangle([gx + w_g - 2, py, gx + w_g, py + h_g], fill=col)
            elif kind == 1:
                dr.polygon([(gx, py + h_g), (gx + w_g // 2, py), (gx + w_g, py + h_g)], outline=col)
                dr.rectangle([gx + 1, py + h_g - 3, gx + w_g - 1, py + h_g - 1], fill=col)
            elif kind == 2:
                dr.rectangle([gx, py, gx + 2, py + h_g], fill=col)
                dr.rectangle([gx, py + h_g // 2 - 1, gx + w_g, py + h_g // 2 + 1], fill=col)
                dr.rectangle([gx + w_g - 2, py, gx + w_g, py + h_g // 2], fill=col)
            elif kind == 3:
                dr.rectangle([gx, py, gx + w_g, py + 2], fill=col)
                dr.line([(gx + w_g, py), (gx, py + h_g)], fill=col, width=2)
                dr.rectangle([gx, py + h_g - 2, gx + w_g, py + h_g], fill=col)
            else:
                dr.rectangle([gx, py + 1, gx + w_g, py + h_g - 1], outline=col, width=2)
                dr.rectangle([gx + 2, py + 3, gx + w_g - 2, py + 5], fill=col)

    # ------------------------------------------------------------------
    # 1. V19_CENTER_HUB (176x176 disc): Warm amber Aurebesh + Violet 3D Vector Grid (Ref 1!)
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["V19_CENTER_HUB"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    rad = (x1 - x0) // 2 - 2
    dr.rectangle([x0, y0, x1, y1], fill=(12, 11, 8))
    dr.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(14, 13, 10), outline=olive_mid, width=5)
    dr.ellipse([cx - rad + 9, cy - rad + 9, cx + rad - 9, cy + rad - 9], outline=olive_dim, width=2)

    # Subtle internal tactical frame ticks
    for deg in range(0, 360, 30):
        ar = math.radians(deg)
        dr.line([
            (cx + math.cos(ar) * (rad - 10), cy + math.sin(ar) * (rad - 10)),
            (cx + math.cos(ar) * (rad - 16), cy + math.sin(ar) * (rad - 16)),
        ], fill=olive_dim, width=2)

    # Left side of hub: two warm golden-amber Aurebesh telemetry blocks (exact Ref 1!)
    dr.rectangle([cx - 64, cy - 30, cx - 8, cy - 12], fill=(42, 34, 14), outline=olive_mid, width=1)
    _draw_aurebesh_line(cx - 60, cy - 26, 7, w_g=5, h_g=9, col=gold_hi, gap=2)
    _draw_aurebesh_line(cx - 60, cy - 4,  6, w_g=5, h_g=7, col=gold, gap=2)
    _draw_aurebesh_line(cx - 58, cy + 9,  6, w_g=5, h_g=7, col=amber, gap=2)
    _draw_aurebesh_line(cx - 56, cy + 22, 5, w_g=5, h_g=6, col=olive_mid, gap=2)

    # Right side of hub: iconic VIOLET / MAGENTA 3D wireframe vector trajectory diamonds (exact Ref 1!)
    for di, (ox, oy) in enumerate([(cx + 12, cy - 26), (cx + 18, cy - 4), (cx + 24, cy + 18)]):
        # Perspective diamond/parallelogram wireframe
        pts = [
            (ox - 20, oy - 12),
            (ox + 18, oy - 22),
            (ox + 34, oy + 4),
            (ox - 4,  oy + 14),
        ]
        c_line = vio_hi if di == 1 else vio
        dr.line(pts + [pts[0]], fill=c_line, width=2)
        dr.line([pts[0], pts[2]], fill=(136, 78, 198), width=1)
        dr.line([pts[1], pts[3]], fill=(136, 78, 198), width=1)
        # Vertical connector struts between trajectory planes
        if di < 2:
            dr.line([(ox - 20, oy - 12), (ox - 14, oy + 10)], fill=vio, width=1)
            dr.line([(ox + 34, oy + 4),  (ox + 40, oy + 26)], fill=vio, width=1)

    # Bottom small golden telemetry underline inside hub
    dr.line([(cx - 42, cy + 52), (cx + 42, cy + 52)], fill=gold, width=2)
    dr.rectangle([cx - 18, cy + 58, cx + 18, cy + 63], fill=amber)

    # ------------------------------------------------------------------
    # 2. V19_TOP_CAP (144x128 pentagon/house): Pale olive-cream Republic capstone (Ref 1!)
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["V19_TOP_CAP"]
    cx = (x0 + x1) // 2
    dr.rectangle([x0, y0, x1, y1], fill=(54, 52, 34))
    pent = [
        (x0 + 8,  y1 - 8),
        (x1 - 8,  y1 - 8),
        (x1 - 8,  y0 + 46),
        (cx,      y0 + 8),
        (x0 + 8,  y0 + 46),
    ]
    dr.polygon(pent, fill=(134, 130, 88), outline=cream)
    dr.line(pent + [pent[0]], fill=gold_hi, width=3)
    # Bright glowing golden-cream tactical readout bars inside house pentagon (Ref 1!)
    dr.rectangle([x0 + 18, y0 + 50, x0 + 34, y1 - 24], fill=cream)
    dr.rectangle([x0 + 44, y0 + 28, x0 + 62, y0 + 62], fill=gold_hi)
    dr.rectangle([x0 + 38, y0 + 92, x1 - 30, y1 - 18], fill=cream)
    dr.rectangle([x1 - 48, y0 + 56, x1 - 18, y0 + 70], fill=gold_hi)
    dr.rectangle([x1 - 56, y0 + 76, x1 - 20, y0 + 84], fill=olive_mid)
    dr.rectangle([cx - 6,  y0 + 16, cx + 6,  y0 + 24], fill=cream)

    # ------------------------------------------------------------------
    # 3. V19_RING_UL (~10:15): Curved glowing golden-cream segmented fan gauge (Ref 1!)
    # ------------------------------------------------------------------
    x0, y0, x1, y1, to_px, polar_px = _draw_wedge_shell("V19_RING_UL", 131.0, 175.0)
    # 6 bright segmented curved fan strips stepping from warm amber to blazing cream-white!
    fan_cols = [
        (255, 246, 206),
        (255, 224, 132),
        (246, 198,  86),
        (228, 172,  66),
        (182, 134,  48),
        (132,  98,  36),
    ]
    n_seg = 6
    for si in range(n_seg):
        a_s = 134.5 + si * (37.0 / n_seg)
        a_e = a_s + (37.0 / n_seg) - 1.4
        r_lo = ROS_R_WEDGE_IN + 0.008
        r_hi = ROS_R_WEDGE_OUT - 0.008
        p_fan = [
            polar_px(a_s, r_lo), polar_px(a_e, r_lo),
            polar_px(a_e, r_hi), polar_px(a_s, r_hi),
        ]
        dr.polygon(p_fan, fill=fan_cols[si], outline=(24, 18, 10))
    # Inner dark curved meter notch
    dr.line([polar_px(134.0 + i * 2.0, ROS_R_WEDGE_IN + 0.018) for i in range(20)], fill=(38, 28, 14), width=3)

    # ------------------------------------------------------------------
    # 4. V19_RING_UC (~12 o'clock): Small glowing square icon + crimson status bar (Ref 1!)
    # ------------------------------------------------------------------
    x0, y0, x1, y1, to_px, polar_px = _draw_wedge_shell("V19_RING_UC", 64.0, 116.0)
    # Left small dim square badge
    p_sq1 = polar_px(105.0, 0.106)
    dr.rectangle([p_sq1[0] - 8, p_sq1[1] - 8, p_sq1[0] + 8, p_sq1[1] + 8], fill=(32, 28, 16), outline=olive_mid, width=2)
    # Center-left bright golden double-square icon (exact Ref 1!)
    p_sq2 = polar_px(94.0, 0.108)
    dr.rectangle([p_sq2[0] - 13, p_sq2[1] - 13, p_sq2[0] + 13, p_sq2[1] + 13], fill=(42, 36, 18), outline=gold_hi, width=3)
    dr.rectangle([p_sq2[0] - 7,  p_sq2[1] - 7,  p_sq2[0] + 7,  p_sq2[1] + 7],  outline=cream, width=2)
    # Center-right vivid crimson-orange horizontal status bar (exact Ref 1!)
    p_bar = polar_px(80.0, 0.114)
    dr.rectangle([p_bar[0] - 18, p_bar[1] - 6, p_bar[0] + 18, p_bar[1] + 6], fill=crim, outline=crim_hi, width=2)
    for bi in range(4):
        dr.rectangle([p_bar[0] - 14 + bi * 8, p_bar[1] - 3, p_bar[0] - 9 + bi * 8, p_bar[1] + 3], fill=crim_hi)
    # Right olive telemetry trapezoid block
    p_rt = polar_px(71.0, 0.100)
    dr.rectangle([p_rt[0] - 12, p_rt[1] - 7, p_rt[0] + 14, p_rt[1] + 7], fill=(56, 48, 22), outline=olive_mid, width=2)

    # ------------------------------------------------------------------
    # 5. V19_RING_UR (~2:15): Glowing crimson-red 3-spoke shield/weapon indicator (Ref 1!)
    # ------------------------------------------------------------------
    x0, y0, x1, y1, to_px, polar_px = _draw_wedge_shell("V19_RING_UR", 2.0, 49.0)
    p_c = polar_px(26.0, 0.106)
    rcx, rcy = int(p_c[0]), int(p_c[1])
    rr = 26
    dr.ellipse([rcx - rr - 6, rcy - rr - 6, rcx + rr + 6, rcy + rr + 6], outline=(112, 32, 24), width=2)
    dr.ellipse([rcx - rr, rcy - rr, rcx + rr, rcy + rr], fill=(42, 12, 12), outline=crim, width=6)
    dr.ellipse([rcx - rr + 7, rcy - rr + 7, rcx + rr - 7, rcy + rr - 7], outline=crim_hi, width=2)
    # Iconic 3 radial crimson spokes + 3 outer node pips!
    for sd_deg in (-90, 30, 150):
        ar = math.radians(sd_deg)
        dr.line([
            (rcx + math.cos(ar) * 8, rcy + math.sin(ar) * 8),
            (rcx + math.cos(ar) * (rr + 4), rcy + math.sin(ar) * (rr + 4)),
        ], fill=crim_hi, width=4)
        nx = rcx + math.cos(ar) * (rr + 4)
        ny = rcy + math.sin(ar) * (rr + 4)
        dr.ellipse([nx - 4, ny - 4, nx + 4, ny + 4], fill=crim_hi)
    # Subtle amber-gold telemetry strip right under the red indicator
    p_sub = polar_px(13.0, 0.102)
    _draw_aurebesh_line(int(p_sub[0]) - 24, int(p_sub[1]) + 10, 6, w_g=5, h_g=6, col=olive_mid, gap=2)

    # ------------------------------------------------------------------
    # 6. V19_RING_LR (~4:15): Golden tactical radar/attitude globe + segmented ladder (Ref 1!)
    # ------------------------------------------------------------------
    x0, y0, x1, y1, to_px, polar_px = _draw_wedge_shell("V19_RING_LR", 302.0, 347.0)
    p_g = polar_px(326.0, 0.107)
    gcx, gcy = int(p_g[0]), int(p_g[1])
    gr = 28
    dr.ellipse([gcx - gr, gcy - gr, gcx + gr, gcy + gr], fill=(32, 26, 10), outline=gold_hi, width=4)
    dr.ellipse([gcx - int(gr * 0.52), gcy - gr, gcx + int(gr * 0.52), gcy + gr], outline=gold, width=2)
    dr.arc([gcx - gr, gcy - 12, gcx + gr, gcy + 12], 0, 360, fill=gold_hi, width=2)
    dr.line([(gcx - gr + 4, gcy - 12), (gcx + gr - 4, gcy + 12)], fill=cream, width=2)
    dr.line([(gcx - gr + 4, gcy + 12), (gcx + gr - 4, gcy - 12)], fill=amber, width=2)
    dr.ellipse([gcx - 5, gcy - 5, gcx + 5, gcy + 5], fill=cream)
    # Curved segmented golden ladder along lower edge (exact Ref 1!)
    for li in range(6):
        p_l = polar_px(306.5 + li * 2.2, 0.088 + li * 0.0065)
        dr.rectangle([p_l[0] - 7, p_l[1] - 3, p_l[0] + 7, p_l[1] + 3], fill=cream if li < 4 else gold)

    # ------------------------------------------------------------------
    # 7. V19_RING_BOT (~6 o'clock): Glowing crimson-orange circular thruster schematic (Ref 1!)
    # ------------------------------------------------------------------
    x0, y0, x1, y1, to_px, polar_px = _draw_wedge_shell("V19_RING_BOT", 252.0, 288.0)
    p_b = polar_px(270.0, 0.105)
    bcx, bcy = int(p_b[0]), int(p_b[1])
    br = 30
    dr.ellipse([bcx - br, bcy - br, bcx + br, bcy + br], fill=(38, 14, 10), outline=crim_hi, width=4)
    dr.ellipse([bcx - 16, bcy - 16, bcx + 16, bcy + 16], outline=crim, width=3)
    dr.line([(bcx - br - 5, bcy), (bcx + br + 5, bcy)], fill=crim_hi, width=3)
    dr.line([(bcx, bcy - br - 5), (bcx, bcy + br + 5)], fill=crim_hi, width=3)
    dr.polygon([(bcx, bcy - 12), (bcx + 10, bcy + 8), (bcx - 10, bcy + 8)], fill=amber, outline=cream)
    # Side status ticks
    for sx in (-1, 1):
        for ti in range(3):
            dr.rectangle([bcx + sx * 42 - 6, bcy - 14 + ti * 12, bcx + sx * 42 + 6, bcy - 7 + ti * 12], fill=gold)

    # ------------------------------------------------------------------
    # 8. V19_RING_LL (~8:15): Warm golden Aurebesh telemetry block + badge (Ref 1!)
    # ------------------------------------------------------------------
    x0, y0, x1, y1, to_px, polar_px = _draw_wedge_shell("V19_RING_LL", 190.0, 238.0)
    p_t1 = polar_px(212.0, 0.107)
    tx, ty = int(p_t1[0]), int(p_t1[1])
    # Iconic bold glowing amber glyphs + rounded badge square (exact Ref 1!)
    _draw_aurebesh_line(tx - 38, ty - 22, 4, w_g=9, h_g=14, col=gold_hi, gap=3)
    dr.rounded_rectangle([tx + 12, ty - 23, tx + 34, ty - 5], radius=4, fill=(44, 34, 14), outline=gold, width=3)
    _draw_aurebesh_line(tx - 32, ty + 4,  7, w_g=7, h_g=9, col=amber, gap=2)
    _draw_aurebesh_line(tx - 24, ty + 20, 6, w_g=6, h_g=7, col=olive_mid, gap=2)

    # ------------------------------------------------------------------
    # 9. V19_SIDE_PODS (148x160): Flanking upper-left/right angled side pods + side strips
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["V19_SIDE_PODS"]
    dr.rectangle([x0, y0, x1, y1], fill=(24, 22, 14), outline=olive_mid, width=3)
    # Upper section: flanking side-pod golden-cream tactical bars (exact Ref 1!)
    dr.rectangle([x0 + 8, y0 + 8, x1 - 8, y0 + 96], fill=(38, 36, 22), outline=gold, width=2)
    for ri in range(4):
        ry = y0 + 18 + ri * 18
        bw = 42 + ((ri * 29) % 72)
        dr.rectangle([x0 + 16, ry, x0 + 16 + bw, ry + 10], fill=cream if ri % 2 == 0 else gold_hi)
        dr.rectangle([x1 - 30, ry, x1 - 16, ry + 10], fill=amber if ri != 2 else crim_hi)
    # Lower section: side-console status strip LEDs
    dr.rectangle([x0 + 8, y0 + 106, x1 - 8, y1 - 8], fill=(16, 14, 10), outline=olive_dim, width=2)
    cols_strip = [gold_hi, amber, crim_hi, cream, gold, olive_mid, amber, crim]
    for si in range(8):
        sx = x0 + 14 + si * 15
        dr.rectangle([sx, y0 + 114, sx + 11, y1 - 16], fill=cols_strip[si])

    return _save_tex(np.asarray(im, dtype=np.uint8), "v19_hud_preview_512.png", is_png=True)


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
    hul_c, hul_orm, hul_n = _gen_republic_hull_1k()
    pla_c, pla_orm, pla_n = _gen_molded_plastic_512()
    lth_c, lth_orm, lth_n = _gen_seat_leather_512()
    hud_p = _gen_v19_hud_preview_512()

    mats = {
        # 1. Anodized Gunmetal Alloy (2K): metallic 0.58..0.72 -> 0.94 edges, rough 0.24..0.40 / 0.62 crevices
        "gunmetal":      _make_pbr_mat("V19_Gunmetal_Alloy", gun_c, gun_orm, gun_n,
                                       normal_strength=1.08, coat_weight=0.0, coat_rough=0.20, spec_ior=0.56),
        # 2. Machined Brushed Steel (1K): metallic 0.92..0.96, crisp brushed roughness 0.14..0.28
        "steel":         _make_pbr_mat("V19_Brushed_Steel", stl_c, stl_orm, stl_n,
                                       normal_strength=0.92, coat_weight=0.0, coat_rough=0.12, spec_ior=0.62),
        # 3. Republic Weathered Off-White & Maroon-Crimson Hull (1K): paint 0.14 -> chipped 0.86, Coat 0.45 / 0.16
        "republic_hull": _make_pbr_mat("V19_Republic_Hull", hul_c, hul_orm, hul_n,
                                       normal_strength=0.90, coat_weight=0.45, coat_rough=0.16, spec_ior=0.54),
        # 4. True Dielectric Molded ABS Plastic (512): metallic=0.0, rough 0.18..0.30, Spec 0.60, Coat 0.78 / 0.09
        "molded_plastic": _make_pbr_mat("V19_Molded_Plastic", pla_c, pla_orm, pla_n,
                                        normal_strength=0.65, coat_weight=0.78, coat_rough=0.09, spec_ior=0.60),
        # 5. Pebbled Reddish-Brown / Maroon Republic Seat Leather (512): metallic=0.0, rough 0.56..0.70
        "seat_leather":  _make_pbr_mat("V19_Seat_Leather", lth_c, lth_orm, lth_n,
                                       normal_strength=1.05, coat_weight=0.06, coat_rough=0.36, spec_ior=0.46),
        # 6. Synthetic Rubber Grip / Corrugated Boot / Canopy Seal: metallic=0.0, rough 0.38, Coat 0.24
        "rubber_grip":   _make_solid_mat("V19_Rubber_Grip", (0.022, 0.023, 0.026),
                                         rough=0.38, metal=0.0, coat_weight=0.24, coat_rough=0.22, spec_ior=0.54),
        # 6b. Matte Black Woven Seat Harness Webbing (crisp dark contrast against maroon seat, Ref 2/3!)
        "harness_strap": _make_solid_mat("V19_Harness_Webbing", (0.012, 0.013, 0.015),
                                         rough=0.68, metal=0.0, coat_weight=0.04, coat_rough=0.40, spec_ior=0.40),
        # 7. Polished Dark Optical Sensor Lens (12 o'clock rosette sensor eye!)
        "optic_lens":    _make_solid_mat("V19_Optic_Lens", (0.010, 0.014, 0.022),
                                         rough=0.05, metal=0.0, coat_weight=1.0, coat_rough=0.03, spec_ior=0.70),
        # 8. Polished Acrylic Indicator Jewels & Spoke Micro-Glow Bars (metallic=0.0, rough=0.05, Coat=1.0/0.03)
        "led_amber":     _make_solid_mat("V19_LED_Amber", (1.0, 0.76, 0.22),
                                         rough=0.05, metal=0.0, emissive=(1.0, 0.78, 0.24), em_str=3.0,
                                         coat_weight=1.0, coat_rough=0.03, spec_ior=0.66),
        "led_gold":      _make_solid_mat("V19_LED_Gold", (1.0, 0.90, 0.48),
                                         rough=0.05, metal=0.0, emissive=(1.0, 0.90, 0.50), em_str=2.9,
                                         coat_weight=1.0, coat_rough=0.03, spec_ior=0.66),
        "led_crimson":   _make_solid_mat("V19_LED_Crimson", (1.0, 0.18, 0.14),
                                         rough=0.05, metal=0.0, emissive=(1.0, 0.20, 0.14), em_str=3.1,
                                         coat_weight=1.0, coat_rough=0.03, spec_ior=0.66),
        "led_cyan":      _make_solid_mat("V19_LED_Cyan", (0.28, 0.86, 1.0),
                                         rough=0.05, metal=0.0, emissive=(0.28, 0.86, 1.0), em_str=2.6,
                                         coat_weight=1.0, coat_rough=0.03, spec_ior=0.66),
        # 9. Matte-Gloss Red Molded Polymer (Fire button / Master Arm safety cover!)
        "red_plastic":   _make_solid_mat("V19_Red_Polymer", (0.68, 0.07, 0.06),
                                         rough=0.20, metal=0.0, coat_weight=0.80, coat_rough=0.08, spec_ior=0.60),
    }

    # Strict Godot HUD material: V19_cockpit-HUD
    hud_mat = bpy.data.materials.new(name="V19_cockpit-HUD")
    hud_mat.use_nodes = True
    nt = hud_mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex_h = nt.nodes.new("ShaderNodeTexImage")
    tex_h.image = bpy.data.images.load(hud_p, check_existing=True)
    tex_h.image.colorspace_settings.name = "sRGB"
    tex_h.image.pack()
    bsdf.inputs["Roughness"].default_value = 0.14
    bsdf.inputs["Metallic"].default_value = 0.0
    _set_bsdf_input(bsdf, "Coat Weight", 0.36)
    _set_bsdf_input(bsdf, "Coat Roughness", 0.06)
    _set_bsdf_input(bsdf, "Specular IOR Level", 0.48)
    bsdf.inputs["Emission Strength"].default_value = 2.45
    nt.links.new(tex_h.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex_h.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["hud"] = hud_mat

    # Strict Godot Glass material: V19_Canopy_Glass
    g_mat = bpy.data.materials.new(name="V19_Canopy_Glass")
    g_mat.use_nodes = True
    g_bsdf = g_mat.node_tree.nodes.get("Principled BSDF")
    g_bsdf.inputs["Base Color"].default_value = (0.68, 0.80, 0.92, 1.0)
    g_bsdf.inputs["Roughness"].default_value = 0.03
    g_bsdf.inputs["Metallic"].default_value = 0.0
    _set_bsdf_input(g_bsdf, "Coat Weight", 1.0)
    _set_bsdf_input(g_bsdf, "Coat Roughness", 0.02)
    _set_bsdf_input(g_bsdf, "Specular IOR Level", 0.70)
    g_bsdf.inputs["Alpha"].default_value = 0.12
    g_mat.blend_method = "BLEND"
    mats["glass"] = g_mat
    return mats


# ==============================================================================
# 3. XHIGH BMESH SCULPTING HELPERS (>=24-48 SEGS, BEVELED, KNURLED, GUARDED)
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


def _apply_box_uv(bm, scale=2.4, u_min=0.0, u_max=1.0, v_min=0.0, v_max=1.0, faces=None):
    uv_layer = bm.loops.layers.uv.verify()
    du = u_max - u_min
    dv = v_max - v_min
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
            lp[uv_layer].uv = (u_min + (u % 1.0) * du, v_min + (v % 1.0) * dv)


def _add_bevel_box_frame(bm, origin, right, up, fwd, local_center, size,
                         bevel_w=0.0035, bevel_segs=2, mat_idx=0, uv_rect=None, uv_scale=2.4):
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
    if uv_rect is not None:
        _apply_box_uv(bm, scale=uv_scale, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=uv_scale, faces=faces)
    return faces


def _add_cylinder(bm, p0, p1, r0, r1=None, segs=24, cap=True, bevel_caps=0.0018,
                  mat_idx=0, uv_rect=None, uv_scale=2.6):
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
    if uv_rect is not None:
        _apply_box_uv(bm, scale=uv_scale, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=uv_scale, faces=faces)
    return faces


def _add_profiled_ring(bm, center, right, up, normal_out, prof_rz, segs=48,
                       rx_scale=1.0, rz_scale=1.0, mat_idx=0, uv_rect=None):
    # Revolves a closed 2D profile [(radius, axial_offset_along_normal_out), ...] around normal_out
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
    if uv_rect is not None:
        _apply_box_uv(bm, scale=3.2, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=3.2, faces=faces)
    return faces


def _add_hex_screw(bm, pos, normal, r=0.0028, h=0.0020, mat_idx=1):
    c = Vector(pos)
    n = Vector(normal).normalized()
    _add_cylinder(bm, c - n * 0.0008, c + n * 0.0005, r * 1.28, r * 1.16,
                  segs=8, bevel_caps=0.0, mat_idx=mat_idx)
    _add_cylinder(bm, c + n * 0.0004, c + n * h, r, r * 0.86,
                  segs=6, bevel_caps=0.0, mat_idx=mat_idx)


def _add_knurled_dial(bm, center, normal, r=0.0105, h=0.015, flutes=16, mat_metal=1, mat_cap=3):
    c = Vector(center)
    n = Vector(normal).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = ref.cross(n).normalized()
    v = n.cross(u).normalized()

    base_segs = 24 if r >= 0.009 else 16
    _add_cylinder(bm, c - n * 0.002, c + n * (h * 0.24), r * 1.18, r * 1.06,
                  segs=base_segs, bevel_caps=0.0, mat_idx=mat_metal)

    n_pts = flutes * 2
    r_lo = r * 0.87
    r_hi = r
    z0 = h * 0.22
    z1 = h * 0.85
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

    _add_cylinder(bm, c + n * (h * 0.84), c + n * h, r * 0.86, r * 0.72,
                  segs=base_segs, bevel_caps=0.0, mat_idx=mat_cap)
    _add_bevel_box_frame(bm, c + n * (h + 0.0006), u, v, n,
                         (r * 0.20, 0.0, 0.0), (r * 0.58, 0.0018, r * 0.22),
                         bevel_w=0.0, bevel_segs=1, mat_idx=mat_metal)


def _add_guarded_toggle(bm, origin, right, up, fwd, lx, ly, lz,
                        tilt_up=True, mat_metal=1, mat_guard=3):
    tc = origin + right * lx + fwd * ly + up * lz
    n_out = -fwd
    _add_cylinder(bm, tc - n_out * 0.002, tc + n_out * 0.0028, 0.0048, 0.0042,
                  segs=6, bevel_caps=0.0, mat_idx=mat_metal)
    sgn = 1.0 if tilt_up else -1.0
    tip = tc + n_out * 0.0135 + up * (sgn * 0.0044)
    _add_cylinder(bm, tc + n_out * 0.002, tip, 0.0015, 0.0024,
                  segs=10, bevel_caps=0.0004, mat_idx=mat_metal)
    for sx in (-1.0, 1.0):
        _add_bevel_box_frame(bm, origin, right, up, fwd,
                             (lx + sx * 0.0058, ly - 0.0062, lz),
                             (0.0018, 0.0125, 0.0125), bevel_w=0.0004, bevel_segs=1, mat_idx=mat_guard)


def _eval_bezier(p0, p1, p2, p3, t):
    u = 1.0 - t
    return (u ** 3) * p0 + 3.0 * (u ** 2) * t * p1 + 3.0 * u * (t ** 2) * p2 + (t ** 3) * p3


def _eval_bezier_tan(p0, p1, p2, p3, t):
    u = 1.0 - t
    return 3.0 * (u ** 2) * (p1 - p0) + 6.0 * u * t * (p2 - p1) + 3.0 * (t ** 2) * (p3 - p2)


def _add_tube_curve(bm, p0, p1, p2, p3, r_base=0.006, r_amp=0.0, ribs=0,
                    steps=28, segs=16, r_end=None, mat_idx=0):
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


def _add_extruded_poly(bm, origin, right, up, normal_out, pts_2d, z_back, z_front,
                       bevel_w=0.0025, bevel_segs=2, mat_idx=0, uv_rect=None, uv_scale=3.0):
    prev = set(bm.faces)
    v_back = [bm.verts.new(origin + right * x + up * z + normal_out * z_back) for (x, z) in pts_2d]
    v_front = [bm.verts.new(origin + right * x + up * z + normal_out * z_front) for (x, z) in pts_2d]
    n = len(pts_2d)
    new_f = []
    new_f.append(bm.faces.new(list(reversed(v_back))))
    new_f.append(bm.faces.new(v_front))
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
    if uv_rect is not None:
        _apply_box_uv(bm, scale=uv_scale, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=uv_scale, faces=faces)
    return faces


# ==============================================================================
# 4. HERO CIRCULAR ROSETTE INSTRUMENT CONSOLE (V19_Rosette_Console)
# ==============================================================================

def _build_rosette_console(mats):
    # Materials slot index order for V19_Rosette_Console:
    # 0=gunmetal, 1=steel, 2=republic_hull, 3=molded_plastic, 4=optic_lens,
    # 5=led_amber, 6=led_gold, 7=led_crimson, 8=led_cyan, 9=red_plastic, 10=rubber_grip
    mat_list = [
        mats["gunmetal"], mats["steel"], mats["republic_hull"], mats["molded_plastic"],
        mats["optic_lens"], mats["led_amber"], mats["led_gold"], mats["led_crimson"],
        mats["led_cyan"], mats["red_plastic"], mats["rubber_grip"],
    ]
    obj = _new_mesh_obj("V19_Rosette_Console", mat_list)
    bm = bmesh.new()

    c_ros, r_v, u_v, fwd = _ros_frame()
    n_out = -fwd  # Points squarely toward pilot eye!

    # 1. SOLID REAR CONSOLE DRUM BACKING PLATE (48 segs, recessed dark gunmetal cavity floor)
    _add_cylinder(bm, c_ros - n_out * 0.058, c_ros - n_out * 0.004,
                  ROS_R_OUTER + 0.004, ROS_R_OUTER - 0.002, segs=48, bevel_caps=0.004, mat_idx=0)
    # Recessed dark molded polymer backing plane right behind all radial screens
    _add_cylinder(bm, c_ros - n_out * 0.006, c_ros - n_out * 0.001,
                  ROS_R_WEDGE_OUT + 0.002, ROS_R_WEDGE_OUT + 0.002, segs=48, bevel_caps=0.0, mat_idx=3)

    # 2. ICONIC THICK MACHINED OUTER CIRCULAR GUNMETAL ROSETTE BEZEL RING (48 segs!)
    # Multi-stepped chamfered aerospace cross-section catching crisp specular rim highlights
    outer_prof = [
        (ROS_R_WEDGE_OUT - 0.001, -0.004),
        (ROS_R_OUTER + 0.006,     -0.012),
        (ROS_R_OUTER + 0.006,      0.004),
        (ROS_R_OUTER + 0.001,      0.013),
        (ROS_R_OUTER - 0.005,      0.017),
        (ROS_R_WEDGE_OUT + 0.005,  0.017),
        (ROS_R_WEDGE_OUT + 0.001,  0.012),
        (ROS_R_WEDGE_OUT - 0.001,  0.002),
    ]
    _add_profiled_ring(bm, c_ros, r_v, u_v, n_out, outer_prof, segs=48, mat_idx=0)

    # Brushed steel machined inner trim accent ring & outer fastener groove ring (48 segs!)
    steel_ring_prof = [
        (ROS_R_WEDGE_OUT + 0.001, 0.0125),
        (ROS_R_WEDGE_OUT + 0.004, 0.0155),
        (ROS_R_WEDGE_OUT + 0.004, 0.0182),
        (ROS_R_WEDGE_OUT + 0.0015, 0.0182),
    ]
    _add_profiled_ring(bm, c_ros, r_v, u_v, n_out, steel_ring_prof, segs=48, mat_idx=1)

    # 18 Machined Brushed-Steel Hex Fasteners around outer rosette bezel perimeter!
    for ki in range(18):
        ang = math.radians(10.0 + ki * 20.0)
        # Skip 90 deg where top capstone overlaps
        if abs((10.0 + ki * 20.0) - 90.0) < 12.0:
            continue
        r_b = (ROS_R_WEDGE_OUT + ROS_R_OUTER) * 0.5 + 0.001
        bp = c_ros + r_v * (math.cos(ang) * r_b) + u_v * (math.sin(ang) * r_b) + n_out * 0.017
        _add_hex_screw(bm, bp, n_out, r=0.0026, h=0.0020, mat_idx=1)

    # 3. INNER CONCENTRIC RING DIVIDING OUTER WEDGE BAY FROM CENTER DISPLAY HUB (48 segs!)
    mid_prof = [
        (ROS_R_HUB_OUT,            -0.004),
        (ROS_R_WEDGE_IN + 0.001,   -0.004),
        (ROS_R_WEDGE_IN + 0.001,    0.011),
        (ROS_R_WEDGE_IN - 0.0025,   0.0155),
        (ROS_R_HUB_OUT + 0.003,     0.0155),
        (ROS_R_HUB_OUT,             0.011),
    ]
    _add_profiled_ring(bm, c_ros, r_v, u_v, n_out, mid_prof, segs=48, mat_idx=0)

    # Stepped elliptical center hub bezel framing V19_CENTER_HUB (48 segs!)
    hub_bezel_prof = [
        (0.99,  -0.004),
        (1.14,  -0.004),
        (1.14,   0.012),
        (1.10,   0.0155),
        (1.02,   0.0155),
        (0.99,   0.010),
    ]
    _add_profiled_ring(bm, c_ros, r_v, u_v, n_out, hub_bezel_prof, segs=48,
                       rx_scale=ROS_R_HUB_RX, rz_scale=ROS_R_HUB_RZ, mat_idx=0)
    # Fine brushed-steel inner lip around center hub display
    hub_lip_prof = [
        (0.995, 0.008),
        (1.032, 0.0135),
        (1.032, 0.0160),
        (1.005, 0.0160),
    ]
    _add_profiled_ring(bm, c_ros, r_v, u_v, n_out, hub_lip_prof, segs=48,
                       rx_scale=ROS_R_HUB_RX, rz_scale=ROS_R_HUB_RZ, mat_idx=1)

    # 8 micro hex screws around center hub collar (avoiding 90 deg optic sensor eye!)
    for deg in (0, 45, 135, 180, 225, 270, 315):
        ar = math.radians(deg)
        bp = (c_ros + r_v * (math.cos(ar) * (ROS_R_HUB_OUT + 0.0055))
              + u_v * (math.sin(ar) * (ROS_R_HUB_OUT + 0.0055)) + n_out * 0.0155)
        _add_hex_screw(bm, bp, n_out, r=0.0022, h=0.0017, mat_idx=1)

    # 4. ICONIC 12 O'CLOCK RECESSED OPTICAL SENSOR EYE POD (Ref 1!)
    # Nestled right at 12 o'clock between the center circular display hub & upper ring!
    opt_c = c_ros + u_v * 0.068 + n_out * 0.006
    opt_prof = [
        (0.0115, -0.004),
        (0.0175, -0.004),
        (0.0175,  0.009),
        (0.0155,  0.013),
        (0.0125,  0.013),
        (0.0115,  0.008),
    ]
    _add_profiled_ring(bm, opt_c, r_v, u_v, n_out, opt_prof, segs=32, mat_idx=0)
    # Brushed steel thin lens retaining ring
    ret_prof = [
        (0.0108, 0.007),
        (0.0126, 0.0115),
        (0.0126, 0.0136),
        (0.0112, 0.0136),
    ]
    _add_profiled_ring(bm, opt_c, r_v, u_v, n_out, ret_prof, segs=32, mat_idx=1)
    # Recessed glossy dark domed optic glass lens (V19_Optic_Lens!)
    lens_rings = []
    n_l_rad, n_l_seg = 5, 28
    v_tip = bm.verts.new(opt_c + n_out * 0.0105)
    for ri in range(1, n_l_rad + 1):
        frac = ri / float(n_l_rad)
        rr = 0.0112 * frac
        zz = 0.0105 - 0.0042 * (frac * frac)
        row = []
        for si in range(n_l_seg):
            a = 2.0 * math.pi * si / n_l_seg
            row.append(bm.verts.new(opt_c + r_v * (math.cos(a) * rr) + u_v * (math.sin(a) * rr) + n_out * zz))
        lens_rings.append(row)
    lens_faces = []
    for si in range(n_l_seg):
        nsi = (si + 1) % n_l_seg
        f = bm.faces.new((v_tip, lens_rings[0][si], lens_rings[0][nsi]))
        f.material_index = 4
        lens_faces.append(f)
    for ri in range(n_l_rad - 1):
        for si in range(n_l_seg):
            nsi = (si + 1) % n_l_seg
            f = bm.faces.new((lens_rings[ri][si], lens_rings[ri + 1][si],
                              lens_rings[ri + 1][nsi], lens_rings[ri][nsi]))
            f.material_index = 4
            lens_faces.append(f)
    bmesh.ops.recalc_face_normals(bm, faces=lens_faces)

    # 5. SIX BEVELED MACHINED RADIAL SPOKES DIVIDING THE OUTER BEZEL RING!
    for si, s_deg in enumerate(SPOKE_ANGLES_DEG):
        ar = math.radians(s_deg)
        s_dir = (r_v * math.cos(ar) + u_v * math.sin(ar)).normalized()
        s_tan = (-r_v * math.sin(ar) + u_v * math.cos(ar)).normalized()
        r_mid = (ROS_R_WEDGE_IN + ROS_R_WEDGE_OUT) * 0.5
        s_len = (ROS_R_WEDGE_OUT - ROS_R_WEDGE_IN) + 0.009
        sp_c = c_ros + s_dir * r_mid + n_out * 0.009

        # Sculpted tapered beveled spoke housing (wider toward outer rim!)
        pts_sp = [
            (-0.0068, -s_len * 0.5),
            ( 0.0068, -s_len * 0.5),
            ( 0.0112,  s_len * 0.5),
            (-0.0112,  s_len * 0.5),
        ]
        _add_extruded_poly(bm, sp_c, s_tan, s_dir, n_out, pts_sp, -0.009, 0.0075,
                           bevel_w=0.0020, bevel_segs=2, mat_idx=0)
        # Raised machined brushed-steel spine inlay down the center of each radial spoke!
        pts_inlay = [
            (-0.0022, -s_len * 0.36),
            ( 0.0022, -s_len * 0.36),
            ( 0.0032,  s_len * 0.36),
            (-0.0032,  s_len * 0.36),
        ]
        _add_extruded_poly(bm, sp_c, s_tan, s_dir, n_out, pts_inlay, 0.0068, 0.0092,
                           bevel_w=0.0007, bevel_segs=1, mat_idx=1)

        # Dual hex fasteners anchoring each radial spoke
        for r_off in (-s_len * 0.36, s_len * 0.36):
            _add_hex_screw(bm, sp_c + s_dir * r_off + n_out * 0.0078, n_out, r=0.0020, h=0.0016, mat_idx=1)

        # Ref 1 iconic spoke micro-lights:
        # At ~56.5 deg (1:45 spoke): twin glowing golden-amber pill bars!
        if abs(s_deg - 56.5) < 2.0:
            for r_off in (-0.009, 0.009):
                _add_bevel_box_frame(bm, sp_c, s_tan, s_dir, fwd,
                                     (0.0, -0.0086, r_off), (0.0068, 0.0026, 0.0115),
                                     bevel_w=0.0006, bevel_segs=1, mat_idx=6)
        # At ~295 deg (5:10 spoke): 6 crisp glowing golden-cream segmented ladder bars!
        elif abs(s_deg - 295.0) < 2.0:
            for li in range(6):
                r_off = -0.017 + li * 0.0068
                _add_bevel_box_frame(bm, sp_c, s_tan, s_dir, fwd,
                                     (0.0, -0.0086, r_off), (0.0110, 0.0024, 0.0036),
                                     bevel_w=0.0004, bevel_segs=1, mat_idx=6 if li < 4 else 5)

    # 6. TOP CAPSTONE PENTAGONAL / HOUSE-SHAPED BEZEL (V19_TOP_CAP at 12 o'clock rim! Ref 1!)
    # Sits proudly crowning the circular outer bezel rim: bold Ref 1 pentagonal crest!
    cap_c = c_ros + u_v * 0.163 + n_out * 0.010
    cap_w = 0.066
    cap_h_bot = -0.024
    cap_h_eave = 0.011
    cap_h_apex = 0.036
    pts_cap_outer = [
        (-cap_w * 0.52, cap_h_bot),
        ( cap_w * 0.52, cap_h_bot),
        ( cap_w * 0.52, cap_h_eave),
        ( 0.0,          cap_h_apex),
        (-cap_w * 0.52, cap_h_eave),
    ]
    # Heavy chamfered gunmetal capstone housing + stepped glare hood
    _add_extruded_poly(bm, cap_c, r_v, u_v, n_out, pts_cap_outer, -0.026, 0.007,
                       bevel_w=0.0028, bevel_segs=2, mat_idx=0)
    # Molded aerospace ABS polymer bezel lip framing the pentagonal display (dielectric contrast!)
    pts_cap_rim = [
        (-cap_w * 0.48, cap_h_bot + 0.003),
        ( cap_w * 0.48, cap_h_bot + 0.003),
        ( cap_w * 0.48, cap_h_eave - 0.001),
        ( 0.0,          cap_h_apex - 0.0035),
        (-cap_w * 0.48, cap_h_eave - 0.001),
    ]
    _add_extruded_poly(bm, cap_c, r_v, u_v, n_out, pts_cap_rim, 0.005, 0.0125,
                       bevel_w=0.0016, bevel_segs=2, mat_idx=3)
    # Recessed dark screen backer cavity
    pts_cap_scr = [
        (-cap_w * 0.41, cap_h_bot + 0.007),
        ( cap_w * 0.41, cap_h_bot + 0.007),
        ( cap_w * 0.41, cap_h_eave - 0.002),
        ( 0.0,          cap_h_apex - 0.0075),
        (-cap_w * 0.41, cap_h_eave - 0.002),
    ]
    _add_extruded_poly(bm, cap_c, r_v, u_v, n_out, pts_cap_scr, 0.007, 0.0134,
                       bevel_w=0.0, bevel_segs=1, mat_idx=3)
    # 5 Brushed-steel fasteners around the top capstone bezel!
    for bx, bz in [(-cap_w * 0.44, cap_h_bot + 0.006), (cap_w * 0.44, cap_h_bot + 0.006),
                   (-cap_w * 0.44, cap_h_eave - 0.002), (cap_w * 0.44, cap_h_eave - 0.002),
                   (0.0, cap_h_apex - 0.005)]:
        _add_hex_screw(bm, cap_c + r_v * bx + u_v * bz + n_out * 0.0126, n_out, r=0.0019, h=0.0016, mat_idx=1)

    # 7. FLANKING UPPER-LEFT & UPPER-RIGHT ANGLED SIDE PODS (~10:25 & ~1:35) + LOWER CORNER PODS!
    # Flush-mounted trapezoidal Clone Wars winglet pods hugging the outer rosette rim (Ref 1!)
    side_pod_specs = []
    pod_configs = [
        # (name, angle_deg, radius_center, width, height, cant_toward_center_deg)
        ("V19_SIDE_PODS_UL", 138.0, ROS_R_OUTER + 0.026, 0.056, 0.042,  11.0),
        ("V19_SIDE_PODS_UR",  42.0, ROS_R_OUTER + 0.026, 0.056, 0.042, -11.0),
        ("V19_SIDE_PODS_LL", 218.0, ROS_R_OUTER + 0.025, 0.048, 0.032,   9.0),
        ("V19_SIDE_PODS_LR", 322.0, ROS_R_OUTER + 0.025, 0.048, 0.032,  -9.0),
    ]
    for pname, a_deg, rad_p, pw, ph, cant_deg in pod_configs:
        ar = math.radians(a_deg)
        p_ctr = c_ros + r_v * (math.cos(ar) * rad_p) + u_v * (math.sin(ar) * rad_p) + n_out * 0.006
        rot_c = Matrix.Rotation(math.radians(cant_deg), 3, u_v)
        p_r = (rot_c @ r_v).normalized()
        p_u = (rot_c @ u_v).normalized()
        p_n = (rot_c @ n_out).normalized()
        p_f = -p_n

        sgn_x = -1.0 if math.cos(ar) < 0 else 1.0
        pts_pod = [
            (-pw * 0.50, -ph * 0.46),
            ( pw * 0.50, -ph * 0.52 if sgn_x > 0 else -ph * 0.40),
            ( pw * 0.46,  ph * 0.48 if sgn_x < 0 else  ph * 0.36),
            (-pw * 0.46,  ph * 0.36 if sgn_x < 0 else  ph * 0.48),
        ]
        _add_extruded_poly(bm, p_ctr, p_r, p_u, p_n, pts_pod, -0.026, 0.0085,
                           bevel_w=0.0024, bevel_segs=2, mat_idx=0)
        _add_bevel_box_frame(bm, p_ctr, p_r, p_u, p_f, (0.0, -0.009, 0.0),
                             (pw * 0.88, 0.006, ph * 0.84), bevel_w=0.0014, bevel_segs=1, mat_idx=3)
        # Solid angled cowling Gusset anchoring pod cleanly into circular outer bezel
        b_dir = (c_ros - p_ctr)
        b_dir = (b_dir - n_out * b_dir.dot(n_out)).normalized()
        _add_bevel_box_frame(bm, p_ctr + b_dir * 0.018, r_v, u_v, fwd,
                             (0.0, 0.010, 0.0), (0.032, 0.022, 0.030), bevel_w=0.002, bevel_segs=1, mat_idx=0)
        for sx in (-0.42, 0.42):
            for sz in (-0.36, 0.36):
                _add_hex_screw(bm, p_ctr + p_r * (sx * pw) + p_u * (sz * ph) + p_n * 0.0095,
                               p_n, r=0.0017, h=0.0014, mat_idx=1)
        if "UL" in pname or "UR" in pname:
            dial_p = p_ctr + p_r * (sgn_x * (pw * 0.56)) + p_u * (-ph * 0.10) + p_n * 0.004
            _add_knurled_dial(bm, dial_p, p_n, r=0.0088, h=0.012, flutes=16, mat_metal=1, mat_cap=3)

        side_pod_specs.append((pname, p_ctr + p_n * 0.0130, p_r, p_u, p_n, pw * 0.74, ph * 0.68))

    # 8. LOWER CHIN AVIONICS DECK & CONTROL BANK (beneath circular rosette)
    chin_c = c_ros + u_v * (-ROS_R_OUTER - 0.044) + fwd * 0.010
    _add_bevel_box_frame(bm, chin_c, r_v, u_v, fwd, (0.0, 0.012, 0.0),
                         (0.320, 0.042, 0.068), bevel_w=0.004, bevel_segs=2, mat_idx=0)
    # Recessed molded-plastic switch sub-panels (left & right of stick clearance notch)
    for sx in (-1.0, 1.0):
        px = sx * 0.105
        _add_bevel_box_frame(bm, chin_c, r_v, u_v, fwd, (px, -0.010, 0.0),
                             (0.088, 0.010, 0.052), bevel_w=0.0018, bevel_segs=1, mat_idx=3)
        # 3 Guarded metallic toggle switches per side
        for ti in range(3):
            tx = px + (-0.024 + ti * 0.024)
            _add_guarded_toggle(bm, chin_c, r_v, u_v, fwd, tx, -0.015, 0.008,
                                tilt_up=((ti + (1 if sx > 0 else 0)) % 2 == 0), mat_metal=1, mat_guard=3)
        # 4 Molded ABS illuminated keycaps + polished jewel LED indicators
        for ki in range(4):
            kx = px + (-0.027 + ki * 0.018)
            _add_bevel_box_frame(bm, chin_c, r_v, u_v, fwd, (kx, -0.017, -0.012),
                                 (0.012, 0.008, 0.010), bevel_w=0.0012, bevel_segs=1, mat_idx=3)
            led_m = [5, 6, 7, 8][(ki + (2 if sx > 0 else 0)) % 4]
            _add_bevel_box_frame(bm, chin_c, r_v, u_v, fwd, (kx, -0.0215, -0.012),
                                 (0.007, 0.002, 0.004), bevel_w=0.0004, bevel_segs=1, mat_idx=led_m)
        # Knurled rotary trim dial flanking chin deck
        d_pos = chin_c + r_v * (sx * 0.148) + fwd * (-0.008) + u_v * 0.004
        _add_knurled_dial(bm, d_pos, n_out, r=0.0095, h=0.014, flutes=16, mat_metal=1, mat_cap=3)

    # Center chin master-arm red guarded switch & dual warning jewel LEDs
    _add_bevel_box_frame(bm, chin_c, r_v, u_v, fwd, (0.0, -0.014, 0.006),
                         (0.044, 0.008, 0.036), bevel_w=0.0014, bevel_segs=1, mat_idx=3)
    _add_guarded_toggle(bm, chin_c, r_v, u_v, fwd, 0.0, -0.018, 0.006,
                        tilt_up=True, mat_metal=1, mat_guard=9)
    for sx_l, lm in ((-0.014, 7), (0.014, 5)):
        p_led = chin_c + r_v * sx_l + fwd * (-0.019) + u_v * (-0.006)
        _add_cylinder(bm, p_led - n_out * 0.001, p_led + n_out * 0.0035, 0.0040, 0.0032, segs=16, mat_idx=1)
        _add_cylinder(bm, p_led + n_out * 0.0025, p_led + n_out * 0.0052, 0.0028, 0.0020, segs=16, mat_idx=lm)

    # 9. COLLECT ALL HUD SCREEN SPECIFICATIONS (exact world coords, pilot-facing normal!)
    hud_specs = {
        "V19_CENTER_HUB": ("disc", c_ros + n_out * 0.0045, r_v, u_v, n_out, ROS_R_HUB_RX * 1.98, ROS_R_HUB_RZ * 1.98),
        "V19_TOP_CAP":    ("pent", cap_c + n_out * 0.0142, r_v, u_v, n_out, pts_cap_scr),
    }
    for wkey, a0_d, a1_d in WEDGE_DEFS:
        hud_specs[wkey] = ("wedge", c_ros + n_out * 0.0038, r_v, u_v, n_out, a0_d, a1_d, ROS_R_WEDGE_IN, ROS_R_WEDGE_OUT)
    for pname, pctr, pr, pu, pn, pw, ph in side_pod_specs:
        hud_specs[pname] = ("quad", pctr, pr, pu, pn, pw, ph)

    _finish_bm(bm, obj, smooth=True)
    return obj, hud_specs


# ==============================================================================
# 5. MAROON CONSOLE COWL, COMPACT WHITE/MAROON FUSELAGE RIM & REAR HINGE ARCH
# ==============================================================================

def _build_coaming_frame(mats):
    # Materials: 0=republic_hull, 1=gunmetal, 2=steel, 3=rubber_grip, 4=molded_plastic
    mat_list = [mats["republic_hull"], mats["gunmetal"], mats["steel"], mats["rubber_grip"], mats["molded_plastic"]]
    obj = _new_mesh_obj("V19_Coaming_Frame", mat_list)
    bm = bmesh.new()

    UV_WHITE = (0.02, 0.48, 0.02, 0.98)
    UV_MAROON = (0.52, 0.83, 0.02, 0.98)
    UV_OLIVE = (0.87, 0.98, 0.02, 0.98)

    c_ros, r_v, u_v, fwd = _ros_frame()
    n_out = -fwd

    # 1. SEAMLESSLY INTEGRATED DARK-MAROON CONSOLE COWL COLLAR & GUNMETAL DASH SHROUD (Ref 1, 2 & 3!)
    # Sculpted flush fairing bridging cleanly from rosette drum out to cockpit sidewalls & white nose lip!
    # Stays cleanly LOWER behind V19_TOP_CAP so the pentagonal capstone crowns the rosette heroically!
    cowl_steps = 36
    shroud_rings = []
    collar_rings = []
    for si in range(cowl_steps + 1):
        frac = si / float(cowl_steps)
        # Full upper-to-lower dashboard shroud sweep (-34 deg to +214 deg)
        ang = math.radians(-34.0 + frac * 248.0)
        ca, sa = math.cos(ang), math.sin(ang)
        rad_dir = (r_v * ca + u_v * sa).normalized()

        # Inner rim hugs tightly behind the rosette drum; outer flange blends into ovoid tub wall!
        r_inner = ROS_R_OUTER - 0.006
        r_outer_x = 0.255 if sa > 0.2 else 0.305
        r_outer_z = 0.162 if sa > 0.0 else 0.205
        p_in = c_ros + r_v * (ca * r_inner) + u_v * (sa * r_inner) + fwd * 0.008
        p_mid = c_ros + r_v * (ca * (r_inner + 0.048)) + u_v * (sa * (r_inner + 0.024)) + fwd * 0.032
        p_out = c_ros + r_v * (ca * r_outer_x) + u_v * (sa * r_outer_z) + fwd * 0.068

        def _clamp_cowl(pt):
            p = pt.copy()
            if p.y > 0.12 and abs(p.x) < 0.34:
                p.z = min(p.z, -p.y * math.tan(math.radians(8.6)))
            if p.y > -0.25 and abs(p.x) > 0.28:
                p.z = min(p.z, -0.229)
            p.y = min(p.y, 0.878)
            return p

        # Flush dark gunmetal dashboard backing shroud (eliminates any hollow gap behind rosette!)
        s_prof = [
            _clamp_cowl(p_in + fwd * 0.035),
            _clamp_cowl(p_in - fwd * 0.004),
            _clamp_cowl(p_mid - fwd * 0.002),
            _clamp_cowl(p_out),
            _clamp_cowl(p_out + fwd * 0.045),
        ]
        shroud_rings.append([bm.verts.new(p) for p in s_prof])

        # Integrated curved maroon-crimson front console cowl collar band (smooth Ref 1/2/3 arch 10..170 deg!)
        if 10.0 <= (-34.0 + frac * 248.0) <= 170.0:
            p_m0 = _clamp_cowl(c_ros + r_v * (ca * 0.176) + u_v * (sa * 0.152) + fwd * 0.026)
            p_m1 = _clamp_cowl(c_ros + r_v * (ca * 0.188) + u_v * (sa * 0.160) + fwd * 0.012)
            p_m2 = _clamp_cowl(c_ros + r_v * (ca * 0.214) + u_v * (sa * 0.170) + fwd * 0.022)
            p_m3 = _clamp_cowl(c_ros + r_v * (ca * 0.236) + u_v * (sa * 0.176) + fwd * 0.056)
            p_m4 = _clamp_cowl(c_ros + r_v * (ca * 0.205) + u_v * (sa * 0.156) + fwd * 0.068)
            collar_rings.append([bm.verts.new(p) for p in (p_m0, p_m1, p_m2, p_m3, p_m4)])

    shroud_faces = []
    for si in range(cowl_steps):
        rA, rB = shroud_rings[si], shroud_rings[si + 1]
        for j in range(5):
            nj = (j + 1) % 5
            f = bm.faces.new((rA[j], rB[j], rB[nj], rA[nj]))
            f.material_index = 1  # Dark gunmetal dash shroud
            shroud_faces.append(f)
    bmesh.ops.recalc_face_normals(bm, faces=shroud_faces)
    _apply_box_uv(bm, scale=2.4, faces=shroud_faces)

    cowl_faces = []
    for si in range(len(collar_rings) - 1):
        rA, rB = collar_rings[si], collar_rings[si + 1]
        for j in range(5):
            nj = (j + 1) % 5
            f = bm.faces.new((rA[j], rB[j], rB[nj], rA[nj]))
            f.material_index = 0  # Republic maroon-crimson collar
            cowl_faces.append(f)
    if collar_rings:
        f0 = bm.faces.new(list(reversed(collar_rings[0])))
        f1 = bm.faces.new(collar_rings[-1])
        f0.material_index = 0
        f1.material_index = 0
        cowl_faces.extend([f0, f1])
    bmesh.ops.recalc_face_normals(bm, faces=cowl_faces)
    _apply_box_uv(bm, scale=2.6, u_min=UV_MAROON[0], u_max=UV_MAROON[1],
                  v_min=UV_MAROON[2], v_max=UV_MAROON[3], faces=cowl_faces)

    # Recessed gunmetal defogger louvers & braided cables tucked behind rosette shroud
    for li in range(9):
        ang = math.radians(24.0 + li * 16.5)
        p_l = c_ros + r_v * (math.cos(ang) * 0.190) + u_v * (math.sin(ang) * 0.152) + fwd * 0.018
        if p_l.y > 0.12:
            p_l.z = min(p_l.z, -p_l.y * math.tan(math.radians(8.8)))
        if abs(p_l.x) > 0.28:
            p_l.z = min(p_l.z, -0.232)
        _add_bevel_box_frame(bm, p_l, r_v, u_v, fwd, (0.0, 0.0, 0.0),
                             (0.020, 0.022, 0.007), bevel_w=0.0014, bevel_segs=1, mat_idx=1)

    # 2. COMPACT REPUBLIC OFF-WHITE AERODYNAMIC OVOID COCKPIT RIM LIP (Ref 2 & Ref 3!)
    # Strictly compact: |x| <= 0.54m, y in [-0.94..+0.91m], side sills z <= -0.225m for y > -0.25!
    # Parametric ovoid rim curve sweeping from forward nose (y=+0.895) around both sides to rear hinge (y=-0.68)
    rim_stations = [
        # (y, x_inner, x_outer, z_top, z_bot)  -- mirrored symmetrically for left & right
        ( 0.895, 0.000, 0.065, -0.140, -0.220),
        ( 0.865, 0.135, 0.205, -0.150, -0.245),
        ( 0.785, 0.245, 0.320, -0.185, -0.285),
        ( 0.650, 0.335, 0.415, -0.226, -0.330),
        ( 0.450, 0.402, 0.482, -0.230, -0.345),
        ( 0.200, 0.436, 0.516, -0.232, -0.352),
        (-0.050, 0.448, 0.530, -0.232, -0.352),
        (-0.240, 0.444, 0.526, -0.226, -0.345),
        (-0.420, 0.415, 0.500, -0.155, -0.315),
        (-0.580, 0.345, 0.440, -0.055, -0.265),
        (-0.720, 0.230, 0.340,  0.035, -0.215),
        (-0.840, 0.115, 0.225,  0.085, -0.175),
        (-0.915, 0.052, 0.135,  0.098, -0.145),
    ]

    for sgn in (-1.0, 1.0):
        side_rings = []
        seal_rings = []
        for (yy, xi, xo, zt, zb) in rim_stations:
            # Strict safety clamp for panoramic window bay
            if yy > -0.25 and xo > 0.28:
                zt = min(zt, -0.226)
            if yy > 0.12 and xi < 0.30:
                zt = min(zt, -yy * math.tan(math.radians(8.2)))
            xm = (xi + xo) * 0.5
            # Smooth aerodynamic rounded-chamfer cross section of white Republic hull lip
            prof = [
                Vector((sgn * xi,              yy, zt - 0.016)),
                Vector((sgn * (xi + 0.008),    yy, zt)),
                Vector((sgn * (xm),            yy, zt + 0.004 if yy <= -0.25 else zt)),
                Vector((sgn * (xo - 0.010),    yy, zt - 0.014)),
                Vector((sgn * xo,              yy, (zt + zb) * 0.5)),
                Vector((sgn * (xo - 0.018),    yy, zb)),
                Vector((sgn * (xi + 0.014),    yy, zb + 0.010)),
                Vector((sgn * xi,              yy, zb + 0.028)),
            ]
            side_rings.append([bm.verts.new(p) for p in prof])

            # Continuous black synthetic rubber canopy gasket strip along inner sill top!
            if yy >= -0.60 and xi > 0.01:
                g_prof = [
                    Vector((sgn * (xi - 0.004), yy, zt - 0.012)),
                    Vector((sgn * (xi + 0.007), yy, zt - 0.002)),
                    Vector((sgn * (xi + 0.012), yy, zt - 0.009)),
                    Vector((sgn * (xi - 0.002), yy, zt - 0.020)),
                ]
                seal_rings.append([bm.verts.new(p) for p in g_prof])

        rim_faces = []
        np_r = len(side_rings[0])
        for si in range(len(side_rings) - 1):
            rA, rB = side_rings[si], side_rings[si + 1]
            for j in range(np_r):
                nj = (j + 1) % np_r
                f = bm.faces.new((rA[j], rB[j], rB[nj], rA[nj]))
                f.material_index = 0
                rim_faces.append(f)
        f_cap0 = bm.faces.new(list(reversed(side_rings[0])))
        f_cap1 = bm.faces.new(side_rings[-1])
        f_cap0.material_index = 0
        f_cap1.material_index = 0
        rim_faces.extend([f_cap0, f_cap1])
        bmesh.ops.recalc_face_normals(bm, faces=rim_faces)
        _apply_box_uv(bm, scale=2.2, u_min=UV_WHITE[0], u_max=UV_WHITE[1],
                      v_min=UV_WHITE[2], v_max=UV_WHITE[3], faces=rim_faces)

        # Gasket faces (rubber_grip = mat 3)
        seal_faces = []
        for si in range(len(seal_rings) - 1):
            rA, rB = seal_rings[si], seal_rings[si + 1]
            for j in range(4):
                nj = (j + 1) % 4
                f = bm.faces.new((rA[j], rB[j], rB[nj], rA[nj]))
                f.material_index = 3
                seal_faces.append(f)
        bmesh.ops.recalc_face_normals(bm, faces=seal_faces)

        # Brushed-steel canopy locking latches along port & starboard sills (strictly <= -0.232!)
        for ly, lx in [(0.32, 0.422), (-0.02, 0.448), (-0.30, 0.428)]:
            lz = -0.238 if ly > -0.25 else -0.215
            _add_bevel_box_frame(bm, Vector((sgn * lx, ly, lz)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                                 (0.0, 0.0, 0.0), (0.018, 0.044, 0.012), bevel_w=0.002, bevel_segs=1, mat_idx=2)
            _add_hex_screw(bm, Vector((sgn * (lx + 0.010), ly - 0.014, lz + 0.006)), Vector((0, 0, 1)), r=0.0022, h=0.0018, mat_idx=2)
            _add_hex_screw(bm, Vector((sgn * (lx + 0.010), ly + 0.014, lz + 0.006)), Vector((0, 0, 1)), r=0.0022, h=0.0018, mat_idx=2)

        # Contoured maroon-crimson exterior flank accent band swept cleanly along outer ovoid rim (ZERO clipping!)
        accent_rings = []
        for (yy, xi, xo, zt, zb) in rim_stations[2:10]:
            za = (zt + zb) * 0.52
            a_prof = [
                Vector((sgn * (xo - 0.004), yy, za - 0.018)),
                Vector((sgn * (xo + 0.006), yy, za - 0.014)),
                Vector((sgn * (xo + 0.007), yy, za + 0.014)),
                Vector((sgn * (xo - 0.004), yy, za + 0.018)),
            ]
            accent_rings.append([bm.verts.new(p) for p in a_prof])
        acc_faces = []
        for si in range(len(accent_rings) - 1):
            rA, rB = accent_rings[si], accent_rings[si + 1]
            for j in range(4):
                nj = (j + 1) % 4
                f = bm.faces.new((rA[j], rB[j], rB[nj], rA[nj]))
                f.material_index = 0
                acc_faces.append(f)
        fa0 = bm.faces.new(list(reversed(accent_rings[0])))
        fa1 = bm.faces.new(accent_rings[-1])
        fa0.material_index = 0
        fa1.material_index = 0
        acc_faces.extend([fa0, fa1])
        bmesh.ops.recalc_face_normals(bm, faces=acc_faces)
        _apply_box_uv(bm, scale=2.4, u_min=UV_MAROON[0], u_max=UV_MAROON[1],
                      v_min=UV_MAROON[2], v_max=UV_MAROON[3], faces=acc_faces)

    # 3. FORWARD NOSE COAMING BRIDGE & CANON OLIVE-GREEN SENSOR PANEL (Ref 2 & Ref 3!)
    # Compact white nose bridge right forward of maroon cowl (y = 0.80 .. 0.915, z <= -0.145)
    _add_bevel_box_frame(bm, Vector((0.0, 0.855, -0.188)), Vector((1, 0, 0)), Vector((0, 0.24, 0.97)).normalized(),
                         Vector((0, 0.97, -0.24)).normalized(), (0.0, 0.0, 0.0),
                         (0.245, 0.115, 0.056), bevel_w=0.012, bevel_segs=2, mat_idx=0, uv_rect=UV_WHITE)
    # Iconic trapezoid olive-green Republic sensor panel right forward of the maroon collar!
    n_up = Vector((0.0, 0.28, 0.96)).normalized()
    n_fwd = Vector((0.0, 0.96, -0.28)).normalized()
    pts_olive = [(-0.072, -0.042), (0.072, -0.042), (0.050, 0.044), (-0.050, 0.044)]
    _add_extruded_poly(bm, Vector((0.0, 0.858, -0.156)), Vector((1, 0, 0)), n_fwd, n_up, pts_olive,
                       -0.004, 0.006, bevel_w=0.002, bevel_segs=2, mat_idx=0, uv_rect=UV_OLIVE)

    # 4. REAR CANOPY HINGE ARCH, ACTUATOR CHANNEL & COMPACT DORSAL FIN ROOT FAIRING (Ref 2 & Ref 3!)
    # Sculpted curved rear arch bridging port & starboard white cheeks behind headrest (y = -0.60 .. -0.92)
    arch_steps = 18
    arch_rings = []
    for si in range(arch_steps + 1):
        a = math.radians(-10.0 + (si / float(arch_steps)) * 200.0)
        ca, sa = math.cos(a), math.sin(a)
        ax = ca * 0.315
        az = -0.03 + sa * 0.265
        ay = -0.62 - sa * 0.12
        rdir = Vector((ca, 0.0, sa)).normalized()
        prof = [
            Vector((ax, ay - 0.055, az)) - rdir * 0.022,
            Vector((ax, ay + 0.035, az)) - rdir * 0.018,
            Vector((ax, ay + 0.042, az)) + rdir * 0.024,
            Vector((ax, ay - 0.068, az)) + rdir * 0.030,
        ]
        arch_rings.append([bm.verts.new(p) for p in prof])
    arch_faces = []
    for si in range(arch_steps):
        rA, rB = arch_rings[si], arch_rings[si + 1]
        for j in range(4):
            nj = (j + 1) % 4
            f = bm.faces.new((rA[j], rB[j], rB[nj], rA[nj]))
            f.material_index = 1
            arch_faces.append(f)
    bmesh.ops.recalc_face_normals(bm, faces=arch_faces)
    _apply_box_uv(bm, scale=2.6, faces=arch_faces)

    # Recessed gunmetal hinge bay & brushed-steel canopy hydraulic hinge actuator (Ref 3!)
    _add_bevel_box_frame(bm, Vector((0.0, -0.78, 0.145)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (0.092, 0.26, 0.088), bevel_w=0.006, bevel_segs=2, mat_idx=1)
    _add_cylinder(bm, Vector((0.0, -0.84, 0.165)), Vector((0.0, -0.64, 0.225)), 0.012, 0.010, segs=24, mat_idx=2)
    _add_cylinder(bm, Vector((-0.038, -0.66, 0.215)), Vector((0.038, -0.66, 0.215)), 0.011, 0.011, segs=24, mat_idx=2)

    # Compact maroon-crimson dorsal fin root fairing stub (strictly y >= -0.94m, Ref 2 & Ref 3!)
    pts_fin = [(-0.018, -0.095), (0.018, -0.095), (0.012, 0.095), (-0.012, 0.095)]
    _add_extruded_poly(bm, Vector((0.0, -0.835, 0.220)), Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)),
                       pts_fin, -0.050, 0.135, bevel_w=0.004, bevel_segs=2, mat_idx=0, uv_rect=UV_MAROON)

    _finish_bm(bm, obj, smooth=True)
    return obj


# ==============================================================================
# 6. OVOID TUB, S-CURVED FLIGHT STICK, SIDE CONSOLES & MAROON ARMORED SEAT
# ==============================================================================

def _build_cockpit_tub(mats):
    # Materials: 0=gunmetal, 1=steel, 2=republic_hull, 3=molded_plastic, 4=seat_leather,
    # 5=rubber_grip, 6=led_amber, 7=led_crimson, 8=led_cyan, 9=red_plastic, 10=harness_strap
    mat_list = [
        mats["gunmetal"], mats["steel"], mats["republic_hull"], mats["molded_plastic"],
        mats["seat_leather"], mats["rubber_grip"], mats["led_amber"], mats["led_crimson"],
        mats["led_cyan"], mats["red_plastic"], mats["harness_strap"],
    ]
    obj = _new_mesh_obj("V19_Cockpit_Tub", mat_list)
    bm = bmesh.new()

    UV_MAROON = (0.52, 0.83, 0.02, 0.98)

    # 1. STREAMLINED OVOID DARK GUNMETAL COCKPIT TUB SHELL (Ref 2 & Ref 3!)
    tub_stations = [
        # (y, half_width, z_top_rim, z_floor)
        ( 0.84, 0.195, -0.230, -0.580),
        ( 0.68, 0.320, -0.236, -0.640),
        ( 0.45, 0.402, -0.238, -0.675),
        ( 0.18, 0.436, -0.240, -0.685),
        (-0.10, 0.448, -0.240, -0.685),
        (-0.28, 0.440, -0.228, -0.675),
        (-0.48, 0.398, -0.125, -0.645),
        (-0.68, 0.315,  0.015, -0.590),
        (-0.82, 0.210,  0.075, -0.510),
    ]
    n_arc = 22
    tub_rings_in = []
    tub_rings_out = []
    wall_t = 0.022
    for (yy, hw, zt, zf) in tub_stations:
        row_in, row_out = [], []
        for i in range(n_arc + 1):
            t = i / float(n_arc)  # 0=left top rim -> 0.5=bottom center -> 1.0=right top rim
            ang = math.pi * (1.0 - t)  # pi -> 0
            # Ovoid cross-section with flat-ish floor deck & curved sides
            px = -math.cos(ang) * hw
            pz = zt - math.sin(ang) * (zt - zf)
            if abs(px) < hw * 0.46 and pz < zf + 0.04:
                pz = zf
            row_in.append(bm.verts.new(Vector((px, yy, pz))))
            # Outer hull wall thickness
            out_dir = Vector((px, 0.0, pz - zt * 0.5)).normalized()
            p_out = Vector((px, yy, pz)) + Vector((out_dir.x * wall_t, 0.0, min(0.0, out_dir.z * wall_t)))
            if yy > -0.25 and abs(p_out.x) > 0.28:
                p_out.z = min(p_out.z, -0.232)
            row_out.append(bm.verts.new(p_out))
        tub_rings_in.append(row_in)
        tub_rings_out.append(row_out)

    tub_faces = []
    for si in range(len(tub_stations) - 1):
        rAi, rBi = tub_rings_in[si], tub_rings_in[si + 1]
        rAo, rBo = tub_rings_out[si], tub_rings_out[si + 1]
        for ci in range(n_arc):
            fi = bm.faces.new((rAi[ci], rBi[ci], rBi[ci + 1], rAi[ci + 1]))
            fo = bm.faces.new((rAo[ci + 1], rBo[ci + 1], rBo[ci], rAo[ci]))
            fi.material_index = 0
            fo.material_index = 0
            tub_faces.extend([fi, fo])
        # Rim thickness cap left & right
        for idx_e in (0, n_arc):
            fe = bm.faces.new((rAi[idx_e], rAo[idx_e], rBo[idx_e], rBi[idx_e]))
            fe.material_index = 0
            tub_faces.append(fe)

    # Close forward firewall & rear armored bulkhead
    for cap_r, rev in [(tub_rings_in[0], False), (tub_rings_out[0], True),
                       (tub_rings_in[-1], True), (tub_rings_out[-1], False)]:
        fc = bm.faces.new(list(reversed(cap_r)) if rev else cap_r)
        fc.material_index = 0
        tub_faces.append(fc)

    bmesh.ops.recalc_face_normals(bm, faces=tub_faces)
    _apply_box_uv(bm, scale=2.2, faces=tub_faces)

    # Contoured internal circumferential C-channel fuselage ribs hugging EXACT ovoid inner curve!
    # Zero protrusion outside the curved cockpit tub belly!
    rib_faces = []
    for (ry, hw, zt, zf) in [(0.56, 0.362, -0.250, -0.652), (0.32, 0.415, -0.252, -0.672),
                             (0.06, 0.436, -0.252, -0.678), (-0.22, 0.434, -0.246, -0.672),
                             (-0.46, 0.390, -0.145, -0.642), (-0.64, 0.322, -0.025, -0.592)]:
        rib_rings = []
        n_rb = 20
        for ri_step in range(n_rb + 1):
            t = ri_step / float(n_rb)
            ang = math.pi * (1.0 - t)
            px = -math.cos(ang) * (hw - 0.004)
            pz = zt - math.sin(ang) * (zt - zf)
            if abs(px) < hw * 0.46 and pz < zf + 0.036:
                pz = zf + 0.004
            in_dir = Vector((-px, 0.0, (zt - pz) * 0.45)).normalized()
            p0 = Vector((px, ry - 0.011, pz))
            p1 = Vector((px, ry + 0.011, pz))
            p2 = p1 + in_dir * 0.018
            p3 = p0 + in_dir * 0.018
            rib_rings.append([bm.verts.new(p) for p in (p0, p1, p2, p3)])
        for ri_step in range(n_rb):
            rA, rB = rib_rings[ri_step], rib_rings[ri_step + 1]
            for j in range(4):
                nj = (j + 1) % 4
                f = bm.faces.new((rA[j], rB[j], rB[nj], rA[nj]))
                f.material_index = 0
                rib_faces.append(f)
    bmesh.ops.recalc_face_normals(bm, faces=rib_faces)
    _apply_box_uv(bm, scale=2.6, faces=rib_faces)

    # Slotted metallic floor deck grating strictly inside curved floor belly (no bottom poke-through!)
    for fi in range(9):
        fy = 0.50 - fi * 0.092
        gw = 0.30 if abs(fy) < 0.30 else 0.21
        fz = -0.662 if fy > -0.25 else -0.648
        _add_bevel_box_frame(bm, Vector((0.0, fy, fz)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (gw, 0.052, 0.013), bevel_w=0.0022, bevel_segs=1, mat_idx=0)
    # Brushed-steel floor heel-slide rails (strictly inside flat mid-floor zone!)
    for sx in (-0.105, 0.105):
        _add_bevel_box_frame(bm, Vector((sx, 0.18, -0.652)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.015, 0.48, 0.010), bevel_w=0.002, bevel_segs=1, mat_idx=1)

    # Twin sculpted brushed-steel rudder pedals in forward footwell
    for sx in (-0.155, 0.155):
        _add_cylinder(bm, Vector((sx, 0.72, -0.62)), Vector((sx, 0.62, -0.50)), 0.009, 0.009, segs=16, mat_idx=1)
        _add_bevel_box_frame(bm, Vector((sx, 0.61, -0.50)), Vector((1, 0, 0)),
                             Vector((0, 0.30, 0.95)).normalized(), Vector((0, 0.95, -0.30)).normalized(),
                             (0.0, 0.0, 0.0), (0.082, 0.016, 0.110), bevel_w=0.003, bevel_segs=1, mat_idx=1)
        for ri in range(4):
            _add_bevel_box_frame(bm, Vector((sx, 0.60, -0.535 + ri * 0.022)), Vector((1, 0, 0)),
                                 Vector((0, 0.30, 0.95)).normalized(), Vector((0, 0.95, -0.30)).normalized(),
                                 (0.0, 0.0, 0.0), (0.068, 0.008, 0.008), bevel_w=0.001, bevel_segs=1, mat_idx=5)

    # 2. ICONIC S-CURVED CENTER-MOUNTED FLIGHT CONTROL STICK (Ref 3!)
    # Rising cleanly from center floor well between pilot's knees, top peeking cleanly at z=-0.228!
    stick_base = Vector((0.0, 0.425, -0.660))
    # Bolted octagonal floor mounting flange (gunmetal + 8 steel hex bolts)
    _add_cylinder(bm, stick_base - Vector((0, 0, 0.010)), stick_base + Vector((0, 0, 0.016)),
                  0.068, 0.062, segs=8, bevel_caps=0.003, mat_idx=0)
    for bi in range(8):
        a = math.radians(22.5 + bi * 45.0)
        _add_hex_screw(bm, stick_base + Vector((math.cos(a) * 0.052, math.sin(a) * 0.052, 0.016)),
                       Vector((0, 0, 1)), r=0.0028, h=0.0022, mat_idx=1)

    # Multi-ribbed corrugated rubber floor gaiter boot (32 radial segs!)
    boot_steps = 20
    boot_rings = []
    for bi in range(boot_steps + 1):
        s = bi / float(boot_steps)
        zz = -0.646 + s * 0.105
        yy = 0.425 + s * 0.016
        r_base = 0.048 * (1.0 - s) + 0.019 * s
        rib = 0.0055 * math.sin(s * math.pi * 10.0) * math.sin(s * math.pi)
        rr = r_base + rib
        boot_rings.append([bm.verts.new(Vector((math.cos(2.0 * math.pi * k / 32.0) * rr,
                                                yy + math.sin(2.0 * math.pi * k / 32.0) * rr, zz)))
                           for k in range(32)])
    boot_faces = []
    for bi in range(boot_steps):
        rA, rB = boot_rings[bi], boot_rings[bi + 1]
        for k in range(32):
            nk = (k + 1) % 32
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = 5
            boot_faces.append(f)
    bmesh.ops.recalc_face_normals(bm, faces=boot_faces)

    # Sweeping S-Curved Machined Steel Control Column (24 radial segs!)
    s_p0 = Vector((0.0, 0.440, -0.545))
    s_p1 = Vector((0.0, 0.495, -0.455))
    s_p2 = Vector((0.0, 0.340, -0.390))
    s_p3 = Vector((0.0, 0.375, -0.312))
    _add_tube_curve(bm, s_p0, s_p1, s_p2, s_p3, r_base=0.0135, r_end=0.0120, steps=26, segs=24, mat_idx=1)
    # Brushed steel machined hydraulic collar sleeves along S-shaft
    _add_cylinder(bm, Vector((0.0, 0.440, -0.550)), Vector((0.0, 0.450, -0.525)), 0.020, 0.018, segs=24, mat_idx=1)
    _add_cylinder(bm, Vector((0.0, 0.378, -0.332)), Vector((0.0, 0.375, -0.308)), 0.017, 0.019, segs=24, mat_idx=0)

    # Sculpted Ergonomic Dark Rubberized Flight Stick Grip (contoured 24-seg grip!)
    grip_p0 = Vector((0.0, 0.375, -0.312))
    grip_p1 = Vector((0.0, 0.382, -0.282))
    grip_p2 = Vector((0.0, 0.380, -0.256))
    grip_p3 = Vector((0.0, 0.372, -0.236))
    _add_tube_curve(bm, grip_p0, grip_p1, grip_p2, grip_p3, r_base=0.0175, r_end=0.0195,
                    r_amp=0.0014, ribs=5, steps=18, segs=24, mat_idx=5)
    # Ergonomic palm rest flange at base of grip
    _add_bevel_box_frame(bm, Vector((0.014, 0.376, -0.305)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (0.036, 0.030, 0.009), bevel_w=0.0025, bevel_segs=2, mat_idx=3)

    # Molded Aerospace ABS Plastic Control Head (peaking cleanly at z = -0.228, y = 0.372 -> v_ndc = -0.94!)
    head_c = Vector((0.0, 0.372, -0.238))
    h_up = Vector((0.0, -0.24, 0.97)).normalized()
    h_fwd = Vector((0.0, 0.97, 0.24)).normalized()
    _add_bevel_box_frame(bm, head_c, Vector((1, 0, 0)), h_up, h_fwd, (0.0, 0.004, 0.0),
                         (0.044, 0.042, 0.026), bevel_w=0.005, bevel_segs=2, mat_idx=3)
    # 4-Way Molded Plastic Thumb Castle Hat Switch (top-left of grip head)
    hat_c = head_c + Vector((-0.009, -0.008, 0.012))
    _add_cylinder(bm, hat_c - Vector((0, 0, 0.004)), hat_c + Vector((0, 0, 0.005)), 0.0055, 0.0075, segs=16, mat_idx=1)
    _add_cylinder(bm, hat_c + Vector((0, 0, 0.004)), hat_c + Vector((0, 0, 0.010)), 0.0085, 0.0072, segs=8, mat_idx=3)
    # Glossy Red Molded Weapon Release Push-Button (top-right of grip head)
    btn_c = head_c + Vector((0.011, -0.009, 0.011))
    _add_cylinder(bm, btn_c - Vector((0, 0, 0.002)), btn_c + Vector((0, 0, 0.007)), 0.0056, 0.0048, segs=16, mat_idx=9)
    # Curved Brushed-Steel Trigger & Protective Trigger Guard on forward face of grip
    _add_bevel_box_frame(bm, Vector((0.0, 0.398, -0.256)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (0.007, 0.014, 0.024), bevel_w=0.0018, bevel_segs=1, mat_idx=1)
    _add_tube_curve(bm, Vector((0.0, 0.390, -0.236)), Vector((0.0, 0.422, -0.244)),
                    Vector((0.0, 0.420, -0.278)), Vector((0.0, 0.392, -0.284)),
                    r_base=0.0026, steps=14, segs=10, mat_idx=1)

    # 3. COMPACT LOW-PROFILE PORT & STARBOARD SIDE AVIONICS CONSOLES (strictly z <= -0.245!)
    side_strip_specs = []
    for sgn in (-1.0, 1.0):
        sc_orig = Vector((sgn * 0.345, 0.14, -0.345))
        # Angled slightly inward toward pilot for tactile legibility
        sc_r = Vector((0.0, -sgn, 0.0))  # along length
        sc_n = Vector((-sgn * 0.42, 0.0, 0.91)).normalized()  # up & inward toward pilot
        sc_u = sc_n.cross(sc_r).normalized()
        if sc_u.x * sgn < 0:
            sc_u = -sc_u
        sc_f = -sc_n

        # Main beveled gunmetal side console body
        _add_bevel_box_frame(bm, sc_orig, sc_r, sc_u, sc_f, (0.0, 0.036, 0.0),
                             (0.68, 0.072, 0.138), bevel_w=0.006, bevel_segs=2, mat_idx=0)

        # Molded aerospace ABS sub-panels & illuminated keycap matrices along both consoles
        for pi, py_off in enumerate([-0.22, -0.02, 0.18]):
            _add_bevel_box_frame(bm, sc_orig, sc_r, sc_u, sc_f, (py_off, -0.004, 0.0),
                                 (0.165, 0.008, 0.112), bevel_w=0.002, bevel_segs=1, mat_idx=3)
            # 2x4 molded plastic tactile keycap grid + jewel LEDs
            for ri in range(2):
                for ci in range(4):
                    kx = py_off - 0.048 + ci * 0.032
                    kz = -0.024 + ri * 0.028
                    _add_bevel_box_frame(bm, sc_orig, sc_r, sc_u, sc_f, (kx, -0.011, kz),
                                         (0.018, 0.009, 0.016), bevel_w=0.0018, bevel_segs=1, mat_idx=3)
                    if (ri + ci + pi) % 2 == 0:
                        lm = [6, 7, 8][(ci + pi) % 3]
                        _add_bevel_box_frame(bm, sc_orig, sc_r, sc_u, sc_f, (kx, -0.016, kz),
                                             (0.010, 0.002, 0.005), bevel_w=0.0004, bevel_segs=1, mat_idx=lm)

            # Knurled rotary tuning dials & guarded toggles on outer edge
            dp = sc_orig + sc_r * (py_off + 0.056) + sc_u * 0.038 + sc_n * 0.008
            _add_knurled_dial(bm, dp, sc_n, r=0.010, h=0.015, flutes=16, mat_metal=1, mat_cap=3)
            _add_guarded_toggle(bm, sc_orig, sc_r, sc_u, sc_f, py_off - 0.055, -0.009, 0.036,
                                tilt_up=(pi % 2 == 0), mat_metal=1, mat_guard=3)

        # Port side (sgn < 0): Republic Sliding Throttle Quadrant & Twin-Grip Throttle Handle!
        if sgn < 0:
            tq_c = Vector((-0.345, 0.28, -0.320))
            _add_bevel_box_frame(bm, tq_c, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                                 (0.0, 0.0, 0.0), (0.068, 0.165, 0.032), bevel_w=0.003, bevel_segs=2, mat_idx=0)
            # Brushed steel toothed detent track
            for di in range(7):
                _add_bevel_box_frame(bm, tq_c + Vector((-0.022, -0.060 + di * 0.020, 0.018)),
                                     Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                                     (0.0, 0.0, 0.0), (0.012, 0.008, 0.008), bevel_w=0.001, bevel_segs=1, mat_idx=1)
            # Angled throttle arm & contoured rubber/plastic T-grip handle (strictly z <= -0.255!)
            _add_cylinder(bm, tq_c + Vector((0.0, 0.010, 0.010)), tq_c + Vector((0.012, 0.035, 0.055)),
                          0.008, 0.007, segs=16, mat_idx=1)
            _add_cylinder(bm, tq_c + Vector((-0.028, 0.035, 0.055)), tq_c + Vector((0.052, 0.035, 0.055)),
                          0.014, 0.013, segs=24, mat_idx=5)
            _add_bevel_box_frame(bm, tq_c + Vector((0.054, 0.035, 0.055)),
                                 Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                                 (0.0, 0.0, 0.0), (0.012, 0.024, 0.022), bevel_w=0.002, bevel_segs=1, mat_idx=3)
            _add_cylinder(bm, tq_c + Vector((0.058, 0.035, 0.055)), tq_c + Vector((0.065, 0.035, 0.055)),
                          0.0055, 0.0045, segs=14, mat_idx=9)
        else:
            # Starboard side: Republic S-Foil / Wing-Fold Master Lever + Crimson Guarded Switches!
            wf_c = Vector((0.345, 0.28, -0.320))
            _add_bevel_box_frame(bm, wf_c, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                                 (0.0, 0.0, 0.0), (0.068, 0.165, 0.032), bevel_w=0.003, bevel_segs=2, mat_idx=0)
            _add_cylinder(bm, wf_c + Vector((0.0, -0.010, 0.012)), wf_c + Vector((-0.014, -0.022, 0.052)),
                          0.007, 0.006, segs=16, mat_idx=1)
            _add_cylinder(bm, wf_c + Vector((-0.032, -0.022, 0.052)), wf_c + Vector((0.008, -0.022, 0.052)),
                          0.011, 0.011, segs=20, mat_idx=9)
            for gi in range(3):
                _add_guarded_toggle(bm, wf_c, Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, -1)),
                                    0.0, 0.016 + gi * 0.022, 0.018, tilt_up=(gi != 1), mat_metal=1, mat_guard=9)

        # Braided hydraulic/avionics conduit bundles tucked strictly INSIDE curved inner tub walls (ZERO poke-through!)
        _add_tube_curve(bm,
                        Vector((sgn * 0.275, -0.50, -0.42)),
                        Vector((sgn * 0.345, -0.18, -0.45)),
                        Vector((sgn * 0.335,  0.22, -0.45)),
                        Vector((sgn * 0.255,  0.54, -0.41)),
                        r_base=0.011, r_amp=0.0016, ribs=26, steps=32, segs=14, mat_idx=5)
        _add_tube_curve(bm,
                        Vector((sgn * 0.265, -0.48, -0.46)),
                        Vector((sgn * 0.330, -0.16, -0.49)),
                        Vector((sgn * 0.320,  0.22, -0.48)),
                        Vector((sgn * 0.242,  0.52, -0.45)),
                        r_base=0.0070, steps=24, segs=12, mat_idx=1)

        # Forward side-console illuminated HUD strip (angled toward pilot so normal.y < 0!)
        strip_c = Vector((sgn * 0.315, 0.455, -0.325))
        st_n = Vector((-sgn * 0.38, -0.42, 0.82)).normalized()
        st_r = Vector((0.42, -0.38, 0.0)).normalized() if sgn > 0 else Vector((0.42, 0.38, 0.0)).normalized()
        st_u = st_n.cross(st_r).normalized()
        if st_u.z < 0:
            st_u = -st_u
            st_r = -st_r
        _add_bevel_box_frame(bm, strip_c, st_r, st_u, -st_n, (0.0, 0.006, 0.0),
                             (0.088, 0.014, 0.044), bevel_w=0.002, bevel_segs=1, mat_idx=3)
        side_strip_specs.append((f"V19_SIDE_PODS_STRIP_{'L' if sgn < 0 else 'R'}",
                                 strip_c + st_n * 0.0035, st_r, st_u, st_n, 0.072, 0.030))

    # 4. SCULPTED REDDISH-BROWN / DARK MAROON ARMORED REPUBLIC PILOT SEAT (Ref 2 & Ref 3!)
    # Positioned anatomically behind pilot eye (0,0,0): seat pan y=[-0.42..-0.02], backrest y=[-0.54..-0.34]
    seat_tilt = math.radians(16.0)
    s_up = Vector((0.0, -math.sin(seat_tilt), math.cos(seat_tilt))).normalized()
    s_fwd = Vector((0.0, math.cos(seat_tilt), math.sin(seat_tilt))).normalized()
    s_r = Vector((1.0, 0.0, 0.0))

    # Heavy dark gunmetal seat mounting pedestal & twin vertical ejection rails (strictly inside belly!)
    _add_bevel_box_frame(bm, Vector((0.0, -0.32, -0.575)), s_r, Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (0.31, 0.32, 0.115), bevel_w=0.008, bevel_segs=2, mat_idx=0)
    for sx in (-0.130, 0.130):
        _add_cylinder(bm, Vector((sx, -0.50, -0.56)), Vector((sx, -0.60, 0.08)), 0.013, 0.013, segs=18, mat_idx=1)

    # Dark maroon armored backrest shell (sculpted tapered Republic fighter bucket!)
    bk_c = Vector((0.0, -0.44, -0.22))
    pts_shell = [
        (-0.215, -0.30), ( 0.215, -0.30),
        ( 0.235,  0.04), ( 0.185,  0.22),
        ( 0.125,  0.34), (-0.125,  0.34),
        (-0.185,  0.22), (-0.235,  0.04),
    ]
    _add_extruded_poly(bm, bk_c, s_r, s_up, s_fwd, pts_shell, -0.055, 0.010,
                       bevel_w=0.012, bevel_segs=2, mat_idx=2, uv_rect=UV_MAROON)

    # Flared sculpted armored shoulder & lumbar side bolsters (maroon armor + leather inner pad!)
    for sgn in (-1.0, 1.0):
        b_rot = Matrix.Rotation(math.radians(sgn * 24.0), 3, s_up)
        br_r = (b_rot @ s_r).normalized()
        br_f = (b_rot @ s_fwd).normalized()
        # Main side lumbar & shoulder armor wing
        _add_bevel_box_frame(bm, bk_c + s_r * (sgn * 0.218) + s_fwd * 0.048 + s_up * (-0.04),
                             br_r, s_up, br_f, (0.0, 0.0, 0.0),
                             (0.048, 0.115, 0.42), bevel_w=0.010, bevel_segs=2, mat_idx=2, uv_rect=UV_MAROON)
        # Inner pebbled reddish-brown leather bolster cushion
        _add_bevel_box_frame(bm, bk_c + s_r * (sgn * 0.188) + s_fwd * 0.052 + s_up * (-0.04),
                             br_r, s_up, br_f, (0.0, 0.0, 0.0),
                             (0.026, 0.088, 0.36), bevel_w=0.008, bevel_segs=2, mat_idx=4)
        # Thigh bolsters flanking seat pan
        _add_bevel_box_frame(bm, Vector((sgn * 0.215, -0.22, -0.475)),
                             s_r, Vector((0, 0, 1)), Vector((0, 1, 0)), (0.0, 0.0, 0.0),
                             (0.052, 0.38, 0.115), bevel_w=0.010, bevel_segs=2, mat_idx=2, uv_rect=UV_MAROON)
        _add_bevel_box_frame(bm, Vector((sgn * 0.185, -0.22, -0.465)),
                             s_r, Vector((0, 0, 1)), Vector((0, 1, 0)), (0.0, 0.0, 0.0),
                             (0.026, 0.34, 0.085), bevel_w=0.008, bevel_segs=2, mat_idx=4)

    # 5 Ribbed Pebbled Reddish-Brown / Maroon Leather Backrest Cushions (Ref 2 & Ref 3!)
    for ri in range(5):
        rz = -0.22 + ri * 0.095
        rw = 0.34 - (0.04 if ri == 4 else 0.0)
        _add_bevel_box_frame(bm, bk_c + s_up * rz + s_fwd * 0.024, s_r, s_up, s_fwd,
                             (0.0, 0.0, 0.0), (rw, 0.042, 0.082), bevel_w=0.011, bevel_segs=2, mat_idx=4)

    # Contoured Faceted Headrest Cushion & Maroon Armored Headrest Box (Ref 2 & Ref 3!)
    hr_c = bk_c + s_up * 0.315 + s_fwd * 0.018
    _add_bevel_box_frame(bm, hr_c, s_r, s_up, s_fwd, (0.0, -0.020, 0.0),
                         (0.245, 0.072, 0.145), bevel_w=0.014, bevel_segs=2, mat_idx=2, uv_rect=UV_MAROON)
    _add_bevel_box_frame(bm, hr_c, s_r, s_up, s_fwd, (0.0, 0.026, 0.0),
                         (0.205, 0.042, 0.118), bevel_w=0.012, bevel_segs=2, mat_idx=4)

    # 3 Ribbed Pebbled Leather Seat Pan Cushions
    for pi in range(3):
        py = -0.35 + pi * 0.125
        _add_bevel_box_frame(bm, Vector((0.0, py, -0.505)), s_r, Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.35, 0.112, 0.056), bevel_w=0.012, bevel_segs=2, mat_idx=4)

    # ICONIC DUAL MATTE-BLACK VERTICAL SHOULDER HARNESS STRAPS + MACHINED STEEL BUCKLES (Ref 2 & Ref 3!)
    for sgn in (-1.0, 1.0):
        sx = sgn * 0.078
        # Brushed-steel pass-through slot bezel at top of backrest
        slot_p = bk_c + s_r * sx + s_up * 0.235 + s_fwd * 0.036
        _add_bevel_box_frame(bm, slot_p, s_r, s_up, s_fwd, (0.0, 0.0, 0.0),
                             (0.052, 0.016, 0.024), bevel_w=0.002, bevel_segs=1, mat_idx=1)
        # Vertical matte-black harness strap hugging ribbed cushions down to lap latch!
        _add_bevel_box_frame(bm, bk_c + s_r * sx + s_up * 0.005 + s_fwd * 0.048, s_r, s_up, s_fwd,
                             (0.0, 0.0, 0.0), (0.042, 0.010, 0.455), bevel_w=0.002, bevel_segs=1, mat_idx=10)
        # Lap belt segment curving forward onto seat pan
        _add_bevel_box_frame(bm, Vector((sx * 0.92, -0.25, -0.472)), s_r, Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.042, 0.20, 0.010), bevel_w=0.002, bevel_segs=1, mat_idx=10)
        # Machined brushed-steel chest adjuster buckle plate!
        _add_bevel_box_frame(bm, bk_c + s_r * sx + s_up * 0.065 + s_fwd * 0.055, s_r, s_up, s_fwd,
                             (0.0, 0.0, 0.0), (0.048, 0.012, 0.034), bevel_w=0.0025, bevel_segs=1, mat_idx=1)
        _add_bevel_box_frame(bm, bk_c + s_r * sx + s_up * 0.065 + s_fwd * 0.061, s_r, s_up, s_fwd,
                             (0.0, 0.0, 0.0), (0.030, 0.006, 0.012), bevel_w=0.001, bevel_segs=1, mat_idx=3)

    # Center circular machined brushed-steel rotary quick-release harness latch
    latch_c = Vector((0.0, -0.27, -0.460))
    _add_cylinder(bm, latch_c - Vector((0, 0, 0.008)), latch_c + Vector((0, 0, 0.012)), 0.032, 0.028, segs=24, mat_idx=1)
    _add_cylinder(bm, latch_c + Vector((0, 0, 0.010)), latch_c + Vector((0, 0, 0.016)), 0.018, 0.016, segs=20, mat_idx=3)

    # 5. REAR BULKHEAD RIBS, PRESSURIZED LIFE-SUPPORT CANISTERS & BREATHING HOSES
    for sgn in (-1.0, 1.0):
        # Twin vertical pressurized life-support cylinders behind seat shoulders
        _add_cylinder(bm, Vector((sgn * 0.245, -0.64, -0.44)), Vector((sgn * 0.245, -0.66, -0.14)),
                      0.044, 0.044, segs=24, bevel_caps=0.008, mat_idx=0)
        for cz in (-0.36, -0.22):
            _add_cylinder(bm, Vector((sgn * 0.245, -0.65, cz - 0.009)), Vector((sgn * 0.245, -0.65, cz + 0.009)),
                          0.048, 0.048, segs=24, bevel_caps=0.002, mat_idx=1)
        # Sweeping corrugated pilot breathing/life-support hose into side console
        _add_tube_curve(bm,
                        Vector((sgn * 0.245, -0.64, -0.15)),
                        Vector((sgn * 0.340, -0.58, -0.18)),
                        Vector((sgn * 0.370, -0.42, -0.26)),
                        Vector((sgn * 0.345, -0.24, -0.32)),
                        r_base=0.014, r_amp=0.0026, ribs=22, steps=28, segs=16, mat_idx=5)

    _finish_bm(bm, obj, smooth=True)
    return obj, side_strip_specs


# ==============================================================================
# 7. SMOOTH SWEEPING TEARDROP BUBBLE CANOPY GLASS (V19_Canopy_Glass)
# ==============================================================================

def _build_canopy_glass(mats):
    obj = _new_mesh_obj("V19_Canopy_Glass", [mats["glass"]])
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    # Smooth continuous teardrop bubble canopy arching overhead & down to the curved side sills!
    # Unobstructed Clone Wars starfighter view (Ref 1 & Ref 3!)
    stations = [
        # (y, half_width, z_sill, z_crown) -- ultra-smooth 15-station teardrop bubble loft
        ( 0.862, 0.028, -0.146, -0.132),
        ( 0.820, 0.135, -0.160, -0.080),
        ( 0.760, 0.220, -0.184,  0.005),
        ( 0.680, 0.296, -0.212,  0.105),
        ( 0.580, 0.352, -0.228,  0.198),
        ( 0.460, 0.394, -0.232,  0.280),
        ( 0.320, 0.424, -0.234,  0.344),
        ( 0.160, 0.442, -0.234,  0.386),
        ( 0.000, 0.448, -0.234,  0.402),
        (-0.160, 0.445, -0.229,  0.398),
        (-0.300, 0.432, -0.204,  0.378),
        (-0.420, 0.406, -0.152,  0.342),
        (-0.520, 0.370, -0.092,  0.298),
        (-0.600, 0.330, -0.036,  0.252),
        (-0.660, 0.295,  0.008,  0.215),
    ]
    n_arc = 40
    rings = []
    for (yy, hw, zs, zc) in stations:
        row = []
        for i in range(n_arc + 1):
            t = i / float(n_arc)  # 0=left sill -> 0.5=top crown -> 1.0=right sill
            ang = math.pi * (1.0 - t)
            px = -math.cos(ang) * hw
            # Smooth teardrop bubble arch profile (slightly fuller shoulder curve like Ref 1!)
            s_a = math.sin(ang)
            pz = zs + (s_a ** 0.86) * (zc - zs)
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

    # Close forward teardrop nose tip smoothly
    c_tip = bm.verts.new(Vector((0.0, 0.875, -0.140)))
    r_front = rings[0]
    for ci in range(n_arc):
        f = bm.faces.new((r_front[ci + 1], c_tip, r_front[ci]))
        f.material_index = 0
        for lp in f.loops:
            lp[uv_layer].uv = (0.5, 0.02)

    _finish_bm(bm, obj, smooth=True)
    return obj


# ==============================================================================
# 8. NATIVE DIEGETIC HUD MESH (V19_Console_HUD -> V19_cockpit-HUD)
# ==============================================================================

def _build_hud_mesh(mats, hud_specs):
    obj = _new_mesh_obj("V19_Console_HUD", [mats["hud"]])
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    for key, spec in hud_specs.items():
        atlas_key = "V19_SIDE_PODS" if key.startswith("V19_SIDE_PODS") else key
        x0, y0, x1, y1 = HUD_RECTS[atlas_key]
        # Sub-rect split for V19_SIDE_PODS: upper section for outer angled pods, lower section for side strips!
        if key.startswith("V19_SIDE_PODS_STRIP"):
            y0 = y0 + 104
            y1 = y1 - 6
        elif key.startswith("V19_SIDE_PODS_"):
            y0 = y0 + 6
            y1 = y0 + 92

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

        elif kind == "pent":
            _, ctr, r_v, u_v, n_v, pts_2d = spec
            xs = [p[0] for p in pts_2d]
            zs = [p[1] for p in pts_2d]
            xmin, xmax = min(xs), max(xs)
            zmin, zmax = min(zs), max(zs)
            dx = max(xmax - xmin, 1e-6)
            dz = max(zmax - zmin, 1e-6)
            verts = [bm.verts.new(ctr + r_v * x + u_v * z) for (x, z) in pts_2d]
            f = bm.faces.new(verts)
            if f.normal.dot(n_v) < 0.0:
                f.normal_flip()
            f.material_index = 0
            uv_map = {}
            for v, (x, z) in zip(verts, pts_2d):
                fx = (x - xmin) / dx
                fz = (z - zmin) / dz
                uv_map[v] = (u0 + fx * (u1 - u0), v_bot + fz * (v_top - v_bot))
            for lp in f.loops:
                lp[uv_layer].uv = uv_map[lp.vert]

        elif kind == "wedge":
            _, ctr, r_v, u_v, n_v, a0_d, a1_d, r_in, r_out = spec
            xmin, xmax, zmin, zmax = _wedge_local_bounds(a0_d, a1_d, r_in, r_out)
            dx = max(xmax - xmin, 1e-6)
            dz = max(zmax - zmin, 1e-6)
            arc_steps = 10
            v_in, v_out = [], []
            uv_map = {}
            for i in range(arc_steps + 1):
                a = math.radians(a0_d + (a1_d - a0_d) * (i / float(arc_steps)))
                ca, sa = math.cos(a), math.sin(a)
                for rr, lst in ((r_in, v_in), (r_out, v_out)):
                    lx, lz = ca * rr, sa * rr
                    vv = bm.verts.new(ctr + r_v * lx + u_v * lz)
                    lst.append(vv)
                    fx = (lx - xmin) / dx
                    fz = (lz - zmin) / dz
                    uv_map[vv] = (u0 + fx * (u1 - u0), v_bot + fz * (v_top - v_bot))
            for i in range(arc_steps):
                f = bm.faces.new((v_in[i], v_out[i], v_out[i + 1], v_in[i + 1]))
                if f.normal.dot(n_v) < 0.0:
                    f.normal_flip()
                f.material_index = 0
                for lp in f.loops:
                    lp[uv_layer].uv = uv_map[lp.vert]

        else:  # quad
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
# 9. STUDIO 6-PANEL CONTACT SHEET RENDERER (2400x900)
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

    w = bpy.data.worlds.new("V19StudioWorld")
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
    ramp.color_ramp.elements[0].color = (0.03, 0.04, 0.07, 1.0)
    ramp.color_ramp.elements[1].position = 0.48
    ramp.color_ramp.elements[1].color = (0.12, 0.17, 0.28, 1.0)
    e_top = ramp.color_ramp.elements.new(0.88)
    e_top.color = (0.04, 0.08, 0.18, 1.0)
    map_r = w_nt.nodes.new("ShaderNodeMapRange")
    map_r.inputs["From Min"].default_value = -0.3
    map_r.inputs["From Max"].default_value = 0.8
    bg.inputs["Strength"].default_value = 0.65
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

    add_light("KeySun", "SUN", (2.0, 2.5, 2.8), (38.0, 18.0, -132.0), 3.6, (1.0, 0.95, 0.88))
    add_light("SpecRimL", "AREA", (-0.78, 0.45, 0.56), (52.0, 0.0, -68.0), 34.0, (0.90, 0.96, 1.0), 0.72)
    add_light("SpecRimR", "AREA", ( 0.78, 0.45, 0.56), (52.0, 0.0,  68.0), 30.0, (1.0, 0.92, 0.82), 0.72)
    add_light("WarmConsoleBounce", "POINT", (0.0, 0.56, -0.18), (0, 0, 0), 5.5, (1.0, 0.78, 0.36))
    add_light("DashFill", "AREA", (0.0, 0.14, 0.22), (118.0, 0.0, 0.0), 12.0, (0.86, 0.92, 1.0), 0.50)
    add_light("TopDownFill", "AREA", (0.25, -0.20, 1.25), (14.0, 16.0, 0.0), 38.0, (0.98, 0.96, 0.94), 0.95)

    cam_d = bpy.data.cameras.new("StudioCam")
    cam_d.clip_start = 0.02
    cam_o = bpy.data.objects.new("StudioCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o

    glass_obj = bpy.data.objects.get("V19_Canopy_Glass")
    font_lbl = _load_pil_font(14)
    font_sm = _load_pil_font(11)

    views = [
        ("1. PILOT EYE POV (0,0,0) 66 FOV + COMBAT WINDOW",        (0.0, 0.0, 0.0),       (0.0, 1.0, 0.0),        66.0, True,  True),
        ("2. ROSETTE CONSOLE + S-CURVED FLIGHT STICK CLOSE-UP",    (0.0, 0.16, -0.06),    (0.0, 0.70, -0.29),     52.0, False, False),
        ("3. CLONE WARS REF 1 SHOULDER POV (BUBBLE + ROSETTE)",    (-0.14, 0.14, -0.02),  (0.04, 0.70, -0.25),    56.0, True,  False),
        ("4. TOP-DOWN OPEN TUB, MAROON SEAT & HARNESS (REF 2/3)",  (0.0, 0.02, 1.72),     (0.0, -0.02, -0.35),    58.0, False, False),
        ("5. SPECULAR MATERIAL CLOSE-UP (METAL VS PLASTIC/OPTIC)", (-0.12, 0.42, -0.10),  (0.04, 0.71, -0.24),    38.0, False, False),
        ("6. SIDE QUARTER SILHOUETTE (TEARDROP BUBBLE + SEAT)",    (1.62, -0.08, 0.22),   (0.0, 0.02, -0.22),     46.0, True,  False),
    ]

    panel_w, panel_h = 800, 450
    imgs = []
    for idx, (title, loc, tgt, fov_v, show_glass, draw_ret) in enumerate(views):
        if glass_obj is not None:
            glass_obj.hide_render = not show_glass
        _point_camera(cam_o, loc, tgt, fov_v)
        tmp_p = os.path.join(TEX_DIR, f"v19_panel_{idx + 1}.png")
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
# 10. MAIN BUILD, STRICT AUTOMATED AUDIT & PACKED GLB EXPORT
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
            if len(violations) >= 12:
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
            overlap = (ax0 < bx1 and ax1 > bx0 and ay0 < by1 and ay1 > by0)
            assert not overlap, f"HUD_RECTS overlap: {keys[i]} vs {keys[j]}"


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _audit_hud_rects_no_overlap()

    print("[V19 v0.25.4 XHigh] Synthesizing 2K/1K/512 PBR textures & materials...")
    mats = _build_all_materials()

    print("[V19 v0.25.4 XHigh] Sculpting film-reference Clone Wars V-19 Torrent cockpit...")
    ros_obj, hud_specs = _build_rosette_console(mats)
    coam_obj = _build_coaming_frame(mats)
    tub_obj, side_strip_specs = _build_cockpit_tub(mats)
    for sname, sctr, sr, su, sn, sw, sh in side_strip_specs:
        hud_specs[sname] = ("quad", sctr, sr, su, sn, sw, sh)
    glass_obj = _build_canopy_glass(mats)
    hud_obj = _build_hud_mesh(mats, hud_specs)

    export_objs = [ros_obj, coam_obj, tub_obj, glass_obj, hud_obj]

    tot_tris = 0
    bb_min = Vector((1e9, 1e9, 1e9))
    bb_max = Vector((-1e9, -1e9, -1e9))
    for obj in export_objs:
        nlow = obj.name.lower()
        if obj.name != "V19_Canopy_Glass":
            assert not any(k in nlow for k in ("glass", "canopy", "window")), f"Forbidden glass name: {obj.name}"
        if obj.name != "V19_Console_HUD":
            assert "hud" not in nlow, f"Forbidden hud name: {obj.name}"
        for mat in obj.data.materials:
            mlow = mat.name.lower()
            if mat.name != "V19_Canopy_Glass":
                assert not any(k in mlow for k in ("glass", "canopy", "window")), f"Forbidden glass mat: {mat.name}"
            if mat.name != "V19_cockpit-HUD":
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
        print(f"  Mesh {obj.name:22s}: {tris:6d} tris | mats={[m.name for m in obj.data.materials]}")

    neg_y = sum(1 for p in hud_obj.data.polygons if p.normal.y < 0.0)
    print(f"[AUDIT] Total Triangles: {tot_tris} (target 40,000 - 55,000)")
    print(f"[AUDIT] BBox Blender: min=({bb_min.x:.3f}, {bb_min.y:.3f}, {bb_min.z:.3f}) "
          f"max=({bb_max.x:.3f}, {bb_max.y:.3f}, {bb_max.z:.3f})")
    print(f"[AUDIT] HUD faces_toward_pilot={neg_y}/{len(hud_obj.data.polygons)}")
    assert neg_y == len(hud_obj.data.polygons), "HUD face not facing pilot!"

    opaque_objs = [o for o in export_objs if o.name != "V19_Canopy_Glass"]
    viols = _audit_clear_combat_window(opaque_objs)
    print(f"[AUDIT] Clear Combat Window (+-17H x [-7..+23V]) violations: {len(viols)}")
    for v_info in viols:
        print("  VIOLATION:", v_info)
    assert len(viols) == 0, f"Combat window obstructed! {viols[:4]}"

    # Audit compact bounds & low side sills (|x| <= 0.56, y in [-0.95..+0.92], side sills z <= -0.22 for y > -0.25)
    assert abs(bb_min.x) <= 0.565 and abs(bb_max.x) <= 0.565, f"X bounds exceeded: {bb_min.x}..{bb_max.x}"
    assert bb_min.y >= -0.955 and bb_max.y <= 0.925, f"Y bounds exceeded: {bb_min.y}..{bb_max.y}"
    sill_max_z = -999.0
    for obj in (coam_obj, tub_obj):
        mw = obj.matrix_world
        for v in obj.data.vertices:
            p = mw @ v.co
            if p.y > -0.25 and abs(p.x) > 0.28:
                sill_max_z = max(sill_max_z, p.z)
    print(f"[AUDIT] Side sill max Z (y>-0.25, |x|>0.28): {sill_max_z:.4f} (limit <= -0.2200)")
    assert sill_max_z <= -0.220, f"Side sill too high! {sill_max_z}"

    # Audit framing of circular rosette HUD screens inside 66 deg 16:9 Pilot Eye POV (uncropped!)
    print("[AUDIT] HUD_RECTS (512x512 non-overlapping):")
    for k, rect in HUD_RECTS.items():
        print(f"  {k:16s}: {rect}")
    for skey in ("V19_TOP_CAP", "V19_CENTER_HUB", "V19_RING_UC", "V19_RING_UL",
                 "V19_RING_UR", "V19_RING_LL", "V19_RING_LR", "V19_RING_BOT",
                 "V19_SIDE_PODS_UL", "V19_SIDE_PODS_UR"):
        spec = hud_specs[skey]
        kind = spec[0]
        pts = []
        if kind == "disc":
            _, ctr, r_v, u_v, _, w, h = spec
            for a_d in range(0, 360, 45):
                ar = math.radians(a_d)
                pts.append(ctr + r_v * (math.cos(ar) * w * 0.5) + u_v * (math.sin(ar) * h * 0.5))
        elif kind == "pent":
            _, ctr, r_v, u_v, _, pts_2d = spec
            pts = [ctr + r_v * x + u_v * z for (x, z) in pts_2d]
        elif kind == "wedge":
            _, ctr, r_v, u_v, _, a0_d, a1_d, r_in, r_out = spec
            for a_d in (a0_d, (a0_d + a1_d) * 0.5, a1_d):
                ar = math.radians(a_d)
                pts.append(ctr + r_v * (math.cos(ar) * r_in) + u_v * (math.sin(ar) * r_in))
                pts.append(ctr + r_v * (math.cos(ar) * r_out) + u_v * (math.sin(ar) * r_out))
        else:
            _, ctr, r_v, u_v, _, w, h = spec
            for sx in (-0.5, 0.5):
                for sz in (-0.5, 0.5):
                    pts.append(ctr + r_v * (sx * w) + u_v * (sz * h))
        vs = [_proj_66_16x9(p)[1] for p in pts]
        us = [_proj_66_16x9(p)[0] for p in pts]
        print(f"  Framing {skey:18s}: u=[{min(us):+.3f}, {max(us):+.3f}] v=[{min(vs):+.3f}, {max(vs):+.3f}]")
        assert min(vs) > -0.97, f"{skey} cropped at bottom! min_v={min(vs)}"

    bpy.ops.object.select_all(action="DESELECT")
    for obj in export_objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = ros_obj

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
