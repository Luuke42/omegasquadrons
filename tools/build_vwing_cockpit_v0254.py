# ==============================================================================
# Omega Squadrons v0.25.4 - XHigh Film-Reference AAA Alpha-3 V-Wing Cockpit
# Kuat Systems Engineering Alpha-3 Nimbus-class V-Wing Starfighter
# Primary Reference: EA DICE Star Wars Battlefront II V-Wing Cockpit POV
#
# Built for Blender 5.3.1 -> Packed GLB for Godot 4 (assets/fotg/cockpits/vwing.glb)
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

OUT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\cockpits\vwing.glb"
OUT_STUDIO = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0254_vwing_cockpit_studio.png"
)

TEX_DIR = os.path.join(tempfile.gettempdir(), "vwing_cockpit_v0254_tex")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(os.path.dirname(OUT_STUDIO), exist_ok=True)

# Exact 512x512 non-overlapping pixel rect dictionary for VWing_cockpit-HUD
# UV conversion: u = x / 512.0, v = 1.0 - (y / 512.0)
HUD_RECTS = {
    "VW_CENTER_MAIN":   (  8,   8, 328, 228),  # 320x220 (1.45:1) Hero octagonal BF2 tactical MFD
    "VW_FLANK_PIPS":    (340,   8, 388, 228),  #  48x220 Vertical 5-pip indicator strips flanking center MFD
    "VW_LEFT_AUX":      (396,   8, 504, 116),  # 108x108 (1:1) Lower-left circular teal/amber shield/power dial
    "VW_OVERHEAD_L":    (396, 124, 504, 232),  # 108x108 (1:1) Left overhead A-pillar circular attitude reticle pod
    "VW_LEFT_RADAR":    (  8, 240, 148, 380),  # 140x140 (1:1) Upper-left circular emerald/amber radar sweep dial
    "VW_RIGHT_GYRO":    (160, 240, 300, 380),  # 140x140 (1:1) Upper-right circular horizon/vector dial
    "VW_OVERHEAD_R":    (396, 244, 504, 352),  # 108x108 (1:1) Right overhead A-pillar circular vector compass pod
    "VW_SIDE_CONSOLES": (  8, 392, 504, 504),  # 496x112 Wide angled port & starboard side-console tactical strips
}

# Shared geometric constants for the Alpha-3 V-Wing semi-circular domed console
# Coordinate convention: Pilot eye at (0,0,0), +Y forward, +Z up, +X right
DOME_BASE = Vector((0.0, 0.610, -0.334))
DOME_TILT_DEG = 20.0   # Tilted back 20 deg so instrument face points dead square toward pilot eye
DOME_RX_OUT = 0.300    # Outer maroon semi-circular arch X semi-axis
DOME_RZ_OUT = 0.244    # Outer maroon semi-circular arch Z semi-axis
DOME_RX_IN = 0.262     # Inner slate faceplate X semi-axis
DOME_RZ_IN = 0.214     # Inner slate faceplate Z semi-axis


def _dome_frame():
    tilt = math.radians(DOME_TILT_DEG)
    right = Vector((1.0, 0.0, 0.0))
    up = Vector((0.0, math.sin(tilt), math.cos(tilt))).normalized()
    fwd = Vector((0.0, math.cos(tilt), -math.sin(tilt))).normalized()
    n_out = -fwd  # Points squarely toward pilot eye (0, 0, 0)
    return DOME_BASE.copy(), right, up, fwd, n_out


def _dome_pt(lx, lz, n_off=0.0):
    orig, r_v, u_v, _, n_out = _dome_frame()
    return orig + r_v * lx + u_v * lz + n_out * n_off


# ==============================================================================
# 1. PROCEDURAL 2K / 1K / 512 PBR TEXTURE SYNTHESIS (NumPy + PIL)
#    Strict Physical Separation: Anodized Alloy vs Brushed Steel vs Enamel vs
#    Cool Slate Faceplate vs Dielectric Clearcoat Molded ABS Plastic vs Leather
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
    # 2048x2048 Anodized dark charcoal-titanium Kuat aerospace gunmetal alloy
    # metallic = 0.58..0.72 -> 0.94 edge wear; satin roughness = 0.24..0.40, 0.64 crevices
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=101)
    n2 = _fbm_noise(S, S, 5, seed=107)
    n3 = _fbm_noise(S, S, 4, seed=113)

    rng_b = np.random.default_rng(127)
    br = rng_b.normal(0.0, 1.0, (S, 84)).astype(np.float32)
    brush = np.asarray(
        Image.fromarray(np.clip(br * 42 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    sc_im = Image.new("L", (S, S), 0)
    sd = ImageDraw.Draw(sc_im)
    rng_s = np.random.default_rng(137)
    for _ in range(1500):
        x0 = int(rng_s.integers(0, S))
        y0 = int(rng_s.integers(0, S))
        ang = float(rng_s.uniform(0.0, math.pi * 2.0))
        ln = float(rng_s.uniform(14.0, 88.0))
        sd.line([(x0, y0), (int(x0 + math.cos(ang) * ln), int(y0 + math.sin(ang) * ln))],
                fill=int(rng_s.integers(90, 230)), width=1)

    panel_im = Image.new("L", (S, S), 216)
    edge_im = Image.new("L", (S, S), 0)
    crev_im = Image.new("L", (S, S), 0)
    pd = ImageDraw.Draw(panel_im)
    ed = ImageDraw.Draw(edge_im)
    cd = ImageDraw.Draw(crev_im)

    step = 512
    for k in range(0, S, step):
        pd.line([(k, 0), (k, S)], fill=68, width=3)
        pd.line([(0, k), (S, k)], fill=68, width=3)
        cd.line([(k, 0), (k, S)], fill=178, width=6)
        cd.line([(0, k), (S, k)], fill=178, width=6)
        ed.line([(k + 3, 0), (k + 3, S)], fill=115, width=2)
        ed.line([(0, k + 3), (S, k + 3)], fill=115, width=2)

    for gy in range(0, S, 512):
        for gx in range(0, S, 512):
            pd.rectangle([gx + 44, gy + 44, gx + 468, gy + 228], outline=88, width=2)
            ed.rectangle([gx + 47, gy + 47, gx + 465, gy + 225], outline=96, width=2)
            # Subtle micro-rivets near corners of sub-plates
            for rx in (gx + 60, gx + 452):
                for ry in (gy + 60, gy + 212):
                    pd.ellipse([rx - 4, ry - 4, rx + 4, ry + 4], fill=64)
                    ed.ellipse([rx - 6, ry - 6, rx + 6, ry + 6], outline=110, width=1)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(0.9)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.4)), dtype=np.float32) / 255.0
    crev = np.asarray(crev_im.filter(ImageFilter.GaussianBlur(2.2)), dtype=np.float32) / 255.0
    scratches = np.asarray(sc_im.filter(ImageFilter.GaussianBlur(0.4)), dtype=np.float32) / 255.0

    wear = np.clip(edge * (0.22 + 0.92 * np.clip(n2 - 0.42, 0.0, 1.0)) + scratches * 0.34, 0.0, 1.0)
    grime = np.clip(crev * 0.72 + np.clip((n1 - 0.56) * 1.4, 0.0, 1.0) * 0.24, 0.0, 1.0)

    # Cool Kuat anodized dark charcoal-titanium (BF2 Ref 1 overhead hoop & shroud tone)
    base_r = 34.0 + (n1 - 0.5) * 14.0 + brush * 10.0 - grime * 12.0
    base_g = 38.0 + (n1 - 0.5) * 14.0 + brush * 10.0 - grime * 12.0
    base_b = 44.0 + (n1 - 0.5) * 15.0 + brush * 11.0 - grime * 11.0

    r = base_r * (1.0 - wear * 0.52) + 158.0 * (wear * 0.52)
    g = base_g * (1.0 - wear * 0.52) + 162.0 * (wear * 0.52)
    b = base_b * (1.0 - wear * 0.52) + 170.0 * (wear * 0.52)

    ao = np.clip(0.36 + 0.64 * panel, 0.28, 1.0)
    albedo_u8 = np.clip(np.stack([r * ao, g * ao, b * ao], axis=-1), 0, 255).astype(np.uint8)

    rough = 0.31 + (n2 - 0.5) * 0.14 + brush * 0.06
    rough = rough * (1.0 - grime * 0.82) + 0.64 * (grime * 0.82)
    rough = rough * (1.0 - wear * 0.62) + 0.17 * (wear * 0.62)
    rough = np.clip(rough, 0.16, 0.66)

    metal = 0.65 + (n3 - 0.5) * 0.14 - grime * 0.26
    metal = metal * (1.0 - wear) + 0.94 * wear
    metal = np.clip(metal, 0.30, 0.95)

    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    height = panel * 0.56 + n2 * 0.18 + brush * 0.14 + n3 * 0.08 - scratches * 0.14
    normal_u8 = _height_to_normal(height, strength=3.1)

    return (
        _save_tex(albedo_u8, "vw_gunmetal_col.jpg", quality=92),
        _save_tex(orm, "vw_gunmetal_orm.jpg", quality=90),
        _save_tex(normal_u8, "vw_gunmetal_nrm.png", is_png=True),
    )


def _gen_brushed_steel_1k():
    # 1024x1024 Machined Brushed Steel / Titanium Hardware
    # metallic = 0.92..0.96, roughness = 0.14..0.28
    S = 1024
    n1 = _fbm_noise(S, S, 4, seed=211)
    rng = np.random.default_rng(223)
    st1 = rng.normal(0.0, 1.0, (S, 40)).astype(np.float32)
    streak = np.asarray(
        Image.fromarray(np.clip(st1 * 48 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5
    st2 = rng.normal(0.0, 1.0, (S, 128)).astype(np.float32)
    fine_s = np.asarray(
        Image.fromarray(np.clip(st2 * 40 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    v = np.clip(186.0 + streak * 36.0 + fine_s * 16.0 + (n1 - 0.5) * 16.0, 118, 244)
    col_u8 = np.stack([v * 0.97, v, v * 1.03], axis=-1).clip(0, 255).astype(np.uint8)
    rough = np.clip(0.20 + streak * 0.08 + fine_s * 0.05 + (n1 - 0.5) * 0.05, 0.14, 0.28)
    metal = np.clip(0.94 + streak * 0.03, 0.92, 0.96)
    ao = np.clip(0.92 + streak * 0.08, 0.80, 1.0)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    nrm_u8 = _height_to_normal(0.5 + streak * 0.42 + fine_s * 0.22 + n1 * 0.12, strength=2.4)

    return (
        _save_tex(col_u8, "vw_steel_col.jpg", quality=92),
        _save_tex(orm, "vw_steel_orm.jpg", quality=90),
        _save_tex(nrm_u8, "vw_steel_nrm.png", is_png=True),
    )


def _gen_slate_panel_1k():
    # 1024x1024 Cool Republic Medium-Dark Titanium/Slate Inner Instrument Faceplate (Ref 1 & Ref 2!)
    # metallic = 0.48..0.64, roughness = 0.28..0.42, paired with subtle satin enamel Coat 0.26 / 0.20
    S = 1024
    n1 = _fbm_noise(S, S, 5, seed=251)
    n2 = _fbm_noise(S, S, 4, seed=257)

    rng_b = np.random.default_rng(263)
    br = rng_b.normal(0.0, 1.0, (S, 72)).astype(np.float32)
    grain = np.asarray(
        Image.fromarray(np.clip(br * 32 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    panel_im = Image.new("L", (S, S), 220)
    edge_im = Image.new("L", (S, S), 0)
    pd = ImageDraw.Draw(panel_im)
    ed = ImageDraw.Draw(edge_im)
    for k in range(0, S, 256):
        pd.line([(k, 0), (k, S)], fill=48, width=3)
        pd.line([(0, k), (S, k)], fill=48, width=3)
        ed.line([(k + 3, 0), (k + 3, S)], fill=175, width=2)
        ed.line([(0, k + 3), (S, k + 3)], fill=175, width=2)
    # Subtle Republic diagonal technical seam lines matching Ref 2 faceplate!
    for d in range(-S, S * 2, 384):
        pd.line([(d, 0), (d + S // 2, S)], fill=72, width=2)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
    wear = np.clip(edge * np.clip((n2 - 0.35) * 2.2, 0.0, 1.0), 0.0, 1.0)

    # Crisp cool light-slate / titanium alloy contrast against dark gunmetal & maroon arch (Ref 2!)
    r = 104.0 + (n1 - 0.5) * 18.0 + grain * 12.0 + wear * 62.0
    g = 112.0 + (n1 - 0.5) * 18.0 + grain * 12.0 + wear * 64.0
    b = 122.0 + (n1 - 0.5) * 19.0 + grain * 13.0 + wear * 66.0

    ao = np.clip(0.46 + 0.54 * panel, 0.38, 1.0)
    albedo_u8 = np.clip(np.stack([r * ao, g * ao, b * ao], axis=-1), 0, 255).astype(np.uint8)
    rough = np.clip(0.34 + (n2 - 0.5) * 0.12 + grain * 0.05 - wear * 0.10, 0.28, 0.42)
    metal = np.clip(0.55 + (n1 - 0.5) * 0.12 + wear * 0.24, 0.48, 0.64)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    nrm_u8 = _height_to_normal(panel * 0.64 + n2 * 0.22 + grain * 0.14, strength=2.2)

    return (
        _save_tex(albedo_u8, "vw_slate_col.jpg", quality=92),
        _save_tex(orm, "vw_slate_orm.jpg", quality=90),
        _save_tex(nrm_u8, "vw_slate_nrm.png", is_png=True),
    )


def _gen_republic_maroon_1k():
    # 1024x1024 Weathered Republic Dark Maroon-Crimson Outer Dome Arch Collar & Sill Lip (Ref 2!)
    # metallic = 0.14 paint -> 0.86 chipped edges, roughness = 0.26..0.42, Coat 0.45 / 0.16
    S = 1024
    n1 = _fbm_noise(S, S, 5, seed=307)
    n2 = _fbm_noise(S, S, 4, seed=313)

    panel_im = Image.new("L", (S, S), 214)
    edge_im = Image.new("L", (S, S), 0)
    pd = ImageDraw.Draw(panel_im)
    ed = ImageDraw.Draw(edge_im)
    for k in range(0, S, 256):
        pd.line([(k, 0), (k, S)], fill=82, width=2)
        pd.line([(0, k), (S, k)], fill=82, width=2)
        ed.line([(k + 2, 0), (k + 2, S)], fill=150, width=2)
        ed.line([(0, k + 2), (S, k + 2)], fill=150, width=2)

    sc_im = Image.new("L", (S, S), 0)
    sd = ImageDraw.Draw(sc_im)
    rng = np.random.default_rng(331)
    for _ in range(380):
        x0 = int(rng.integers(0, S))
        y0 = int(rng.integers(0, S))
        ang = float(rng.uniform(0.0, math.pi * 2.0))
        ln = float(rng.uniform(10.0, 48.0))
        sd.line([(x0, y0), (int(x0 + math.cos(ang) * ln), int(y0 + math.sin(ang) * ln))],
                fill=int(rng.integers(100, 220)), width=2)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
    scratches = np.asarray(sc_im.filter(ImageFilter.GaussianBlur(0.5)), dtype=np.float32) / 255.0

    chip = np.clip(edge * np.clip((n1 - 0.45) * 2.6, 0.0, 1.0) + scratches * 0.48, 0.0, 1.0)
    grime = np.clip((n1 - 0.44) * 1.7, 0.0, 1.0)

    # Rich weathered Republic dark maroon-burgundy enamel matching Ref 2 outer dome band!
    r =  92.0 - grime * 22.0 + (n2 - 0.5) * 14.0
    g =  22.0 - grime *  8.0 + (n2 - 0.5) *  6.0
    b =  22.0 - grime *  8.0 + (n2 - 0.5) *  6.0

    col = np.stack([r, g, b], axis=-1)
    col = col * (1.0 - chip[..., None] * 0.78) + np.array([168.0, 172.0, 178.0], dtype=np.float32) * (chip[..., None] * 0.78)

    ao = np.clip(0.48 + 0.52 * panel, 0.40, 1.0)
    albedo_u8 = np.clip(col * ao[..., None], 0, 255).astype(np.uint8)
    rough = np.clip(0.34 + grime * 0.10 + (n2 - 0.5) * 0.08 - chip * 0.12, 0.26, 0.42)
    metal = np.clip(0.14 + chip * 0.72, 0.14, 0.86)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    nrm_u8 = _height_to_normal(panel * 0.62 + n2 * 0.26 - chip * 0.18, strength=2.6)

    return (
        _save_tex(albedo_u8, "vw_maroon_col.jpg", quality=92),
        _save_tex(orm, "vw_maroon_orm.jpg", quality=90),
        _save_tex(nrm_u8, "vw_maroon_nrm.png", is_png=True),
    )


def _gen_molded_plastic_512():
    # 512x512 True Dielectric Molded Dark ABS Plastic
    # metallic = 0.0 everywhere, roughness = 0.18..0.30, Spec 0.60, Coat 0.78 / 0.09
    S = 512
    n1 = _fbm_noise(S, S, 4, seed=401)
    n2 = _fbm_noise(S, S, 5, seed=409)

    mold_im = Image.new("L", (S, S), 228)
    md = ImageDraw.Draw(mold_im)
    for k in range(0, S, 128):
        md.line([(k, 0), (k, S)], fill=104, width=2)
        md.line([(0, k), (S, k)], fill=104, width=2)
    mold = np.asarray(mold_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0

    r = np.clip((24.0 + (n1 - 0.5) * 7.0) * (0.68 + 0.32 * mold), 13, 40)
    g = np.clip((26.0 + (n1 - 0.5) * 7.0) * (0.68 + 0.32 * mold), 14, 42)
    b = np.clip((29.0 + (n1 - 0.5) * 8.0) * (0.68 + 0.32 * mold), 16, 46)
    albedo_u8 = np.stack([r, g, b], axis=-1).astype(np.uint8)

    rough = np.clip(0.22 + (n1 - 0.5) * 0.08 + (1.0 - mold) * 0.10, 0.18, 0.30)
    metal = np.zeros((S, S), dtype=np.float32)
    ao = np.clip(0.70 + 0.30 * mold, 0.54, 1.0)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    nrm_u8 = _height_to_normal(mold * 0.74 + n2 * 0.16 + n1 * 0.10, strength=1.1)

    return (
        _save_tex(albedo_u8, "vw_plastic_col.jpg", quality=90),
        _save_tex(orm, "vw_plastic_orm.jpg", quality=88),
        _save_tex(nrm_u8, "vw_plastic_nrm.png", is_png=True),
    )


def _gen_seat_leather_512():
    # 512x512 Pebbled Dark Charcoal / Slate Republic Pilot Seat Leather
    # metallic = 0.0 everywhere, roughness = 0.58..0.70
    S = 512
    n1 = _fbm_noise(S, S, 5, seed=503)
    n2 = _fbm_noise(S, S, 6, seed=509)

    stitch_im = Image.new("L", (S, S), 218)
    sd = ImageDraw.Draw(stitch_im)
    for y in range(64, S, 128):
        sd.line([(0, y), (S, y)], fill=54, width=5)
        for x in range(8, S, 16):
            sd.line([(x, y - 5), (x + 7, y - 5)], fill=165, width=2)
    stitch = np.asarray(stitch_im.filter(ImageFilter.GaussianBlur(1.3)), dtype=np.float32) / 255.0

    # Deep dark slate-charcoal flight suit/seat cushion leather
    r = np.clip((40.0 + (n1 - 0.5) * 14.0 + (n2 - 0.5) * 10.0) * (0.54 + 0.46 * stitch), 16, 66)
    g = np.clip((43.0 + (n1 - 0.5) * 14.0 + (n2 - 0.5) * 10.0) * (0.54 + 0.46 * stitch), 18, 70)
    b = np.clip((48.0 + (n1 - 0.5) * 16.0 + (n2 - 0.5) * 11.0) * (0.54 + 0.46 * stitch), 20, 78)
    albedo_u8 = np.stack([r, g, b], axis=-1).astype(np.uint8)

    rough = np.clip(0.63 + (n2 - 0.5) * 0.12 + (1.0 - stitch) * 0.08, 0.58, 0.70)
    metal = np.zeros((S, S), dtype=np.float32)
    ao = np.clip(0.54 + 0.46 * stitch, 0.44, 1.0)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    nrm_u8 = _height_to_normal(stitch * 0.52 + n2 * 0.38 + n1 * 0.10, strength=2.5)

    return (
        _save_tex(albedo_u8, "vw_leather_col.jpg", quality=90),
        _save_tex(orm, "vw_leather_orm.jpg", quality=88),
        _save_tex(nrm_u8, "vw_leather_nrm.png", is_png=True),
    )


def _gen_vwing_hud_preview_512():
    # Rich 512x512 EA DICE Battlefront II Alpha-3 V-Wing Tactical HUD Atlas
    S = 512
    im = Image.new("RGB", (S, S), (7, 10, 10))
    dr = ImageDraw.Draw(im)

    bg_dk = (8, 12, 11)
    em_dk = (14, 48, 34)
    em_mid = (36, 152, 92)
    em_hi = (78, 232, 146)
    teal = (46, 194, 184)
    teal_hi = (104, 244, 236)
    gold_dk = (128, 76, 18)
    gold = (242, 168, 36)
    gold_hi = (255, 224, 96)
    orange = (246, 116, 26)
    red_hi = (255, 72, 48)
    cream = (255, 242, 184)

    # ------------------------------------------------------------------
    # 1. VW_CENTER_MAIN (320x220): Iconic Battlefront II Octagonal MFD!
    #    - Center golden-orange concentric reticle + glowing honeycomb core
    #    - Left emerald-green telemetry bars + amber V-Wing profile wireframe
    #    - Right golden status dot matrix + emerald wave graph + enemy TIE wireframe
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["VW_CENTER_MAIN"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    dr.rectangle([x0, y0, x1, y1], fill=bg_dk)

    # Subtle octagonal inner tactical border line
    ch = 24
    oct_pts = [
        (x0 + ch, y0 + 6), (x1 - ch, y0 + 6), (x1 - 6, y0 + ch), (x1 - 6, y1 - ch),
        (x1 - ch, y1 - 6), (x0 + ch, y1 - 6), (x0 + 6, y1 - ch), (x0 + 6, y0 + ch),
    ]
    dr.polygon(oct_pts, fill=(10, 14, 12), outline=(42, 74, 54))
    dr.line(oct_pts + [oct_pts[0]], fill=em_mid, width=2)

    # --- CENTER CONCENTRIC GOLDEN-ORANGE RETICLE & HONEYCOMB CORE ---
    r_out = 72
    r_mid = 54
    r_core = 34
    # Outer segmented fiery orange-gold targeting ring
    dr.ellipse([cx - r_out, cy - r_out, cx + r_out, cy + r_out], fill=(24, 16, 8), outline=orange, width=5)
    dr.ellipse([cx - r_out + 6, cy - r_out + 6, cx + r_out - 6, cy + r_out - 6], outline=gold, width=2)
    # 24 crisp radial ticks around outer ring
    for deg in range(0, 360, 15):
        ar = math.radians(deg)
        r_a = r_out - 13 if (deg % 45 == 0) else r_out - 9
        col_t = gold_hi if (deg % 45 == 0) else orange
        dr.line([
            (cx + math.cos(ar) * r_a, cy + math.sin(ar) * r_a),
            (cx + math.cos(ar) * (r_out - 2), cy + math.sin(ar) * (r_out - 2)),
        ], fill=col_t, width=2)
    # Glowing inner dark ring + golden honeycomb core (exact Ref 1 & Ref 2!)
    dr.ellipse([cx - r_mid, cy - r_mid, cx + r_mid, cy + r_mid], fill=(16, 14, 8), outline=gold_dk, width=2)
    dr.ellipse([cx - r_core - 3, cy - r_core - 3, cx + r_core + 3, cy + r_core + 3], fill=(186, 154, 34), outline=gold_hi, width=3)
    dr.ellipse([cx - r_core, cy - r_core, cx + r_core, cy + r_core], fill=(238, 214, 78))
    # Hexagonal honeycomb lattice inside glowing core
    hex_r = 9
    for row in range(-3, 4):
        for col_i in range(-3, 4):
            hx = cx + col_i * (hex_r * 1.65) + (hex_r * 0.82 if (row % 2 != 0) else 0)
            hy = cy + row * (hex_r * 1.42)
            if math.hypot(hx - cx, hy - cy) <= r_core - 4:
                hpts = [(hx + math.cos(math.radians(60 * k + 30)) * (hex_r - 1),
                         hy + math.sin(math.radians(60 * k + 30)) * (hex_r - 1)) for k in range(6)]
                dr.polygon(hpts, fill=(252, 236, 118), outline=(146, 108, 20))
    dr.ellipse([cx - 6, cy - 6, cx + 6, cy + 6], fill=cream, outline=orange, width=1)

    # --- LEFT COLUMN: EMERALD TELEMETRY BARS + WAVE + AMBER V-WING WIREFRAME ---
    lx0, lx1 = x0 + 18, cx - r_out - 10
    # 5 stacked emerald-green horizontal status/weapon bars (exact Ref 1 & Ref 2!)
    bar_lens = [0.95, 0.86, 0.78, 0.92, 0.64]
    for bi, frac in enumerate(bar_lens):
        by = y0 + 22 + bi * 14
        bw = int((lx1 - lx0) * frac)
        dr.rectangle([lx0, by, lx1, by + 9], fill=(12, 34, 24), outline=(24, 82, 54), width=1)
        dr.rectangle([lx0 + 2, by + 2, lx0 + bw, by + 7], fill=em_hi if bi < 3 else em_mid)
    # Crisp emerald horizontal divider & mini waveform ticks
    my = y0 + 102
    dr.line([(lx0, my), (lx1, my)], fill=em_hi, width=2)
    for ti in range(12):
        tx = lx0 + 3 + ti * 6
        th = 4 + ((ti * 7 + 3) % 11)
        dr.line([(tx, my + 2), (tx, my + 2 + th)], fill=gold if ti % 3 == 0 else em_mid, width=2)

    # Iconic glowing amber-orange V-Wing side-profile wireframe at bottom-left!
    vx, vy = (lx0 + lx1) // 2, y1 - 48
    vw_poly = [
        (vx - 30, vy + 4), (vx + 28, vy - 4), (vx + 32, vy + 2),
        (vx + 6, vy + 12), (vx - 26, vy + 12),
    ]
    dr.line(vw_poly + [vw_poly[0]], fill=orange, width=2)
    # Vertical radiator fin + cockpit dome wireframe
    dr.polygon([(vx - 26, vy + 4), (vx - 16, vy - 24), (vx - 6, vy - 22), (vx - 10, vy + 4)], outline=gold_hi)
    dr.arc([vx - 8, vy - 12, vx + 14, vy + 8], 190, 355, fill=gold_hi, width=2)
    dr.line([(vx - 22, vy + 12), (vx - 18, vy + 26), (vx - 10, vy + 24), (vx - 10, vy + 12)], fill=orange, width=2)

    # --- RIGHT COLUMN: GOLDEN STATUS DOT MATRIX + WAVE GRAPH + ENEMY WIREFRAME ---
    rx0, rx1 = cx + r_out + 10, x1 - 18
    # 7x5 Golden status matrix grid (top-right, exact Ref 1 & Ref 2!)
    cell_w, cell_h = 8, 8
    for r_i in range(5):
        for c_i in range(7):
            gx = rx0 + c_i * 10
            gy = y0 + 20 + r_i * 11
            if gx + cell_w <= rx1:
                lit = ((r_i * 7 + c_i * 3) % 5) != 0
                c_fill = gold_hi if (r_i < 2 and lit) else (gold if lit else (38, 30, 14))
                dr.rectangle([gx, gy, gx + cell_w, gy + cell_h], fill=c_fill, outline=(16, 14, 8))

    # Oscillating emerald/gold waveform graph (middle-right!)
    wy = y0 + 98
    dr.rectangle([rx0, wy - 12, rx1, wy + 18], fill=(10, 26, 20), outline=em_mid, width=1)
    wpts = []
    for wi in range(18):
        wx = rx0 + 2 + int((rx1 - rx0 - 4) * wi / 17.0)
        wy_off = int(math.sin(wi * 0.85) * 9.0 + math.cos(wi * 1.9) * 3.0)
        wpts.append((wx, wy + 3 + wy_off))
    dr.line(wpts, fill=em_hi, width=2)
    dr.line([(rx0 + 2, wy + 3), (rx1 - 2, wy + 3)], fill=(28, 92, 60), width=1)

    # Enemy starfighter / interceptor target wireframe at bottom-right (exact Ref 1 & Ref 2!)
    ex, ey = (rx0 + rx1) // 2, y1 - 46
    dr.ellipse([ex - 9, ey - 9, ex + 9, ey + 9], outline=gold_hi, width=2)
    dr.line([(ex - 24, ey), (ex + 24, ey)], fill=orange, width=2)
    # Twin canted solar/interceptor wing panels
    dr.line([(ex - 24, ey - 22), (ex - 28, ey), (ex - 24, ey + 22)], fill=gold, width=2)
    dr.line([(ex + 24, ey - 22), (ex + 28, ey), (ex + 24, ey + 22)], fill=gold, width=2)
    dr.line([(ex - 16, ey - 16), (ex - 24, ey - 22)], fill=orange, width=2)
    dr.line([(ex + 16, ey - 16), (ex + 24, ey - 22)], fill=orange, width=2)
    dr.line([(ex - 16, ey + 16), (ex - 24, ey + 22)], fill=orange, width=2)
    dr.line([(ex + 16, ey + 16), (ex + 24, ey + 22)], fill=orange, width=2)

    # ------------------------------------------------------------------
    # 2. VW_FLANK_PIPS (48x220): Vertical 5-pip illuminated indicator column
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["VW_FLANK_PIPS"]
    dr.rectangle([x0, y0, x1, y1], fill=(14, 12, 12))
    pip_cols = [gold_hi, cream, orange, red_hi, gold]
    step_p = (y1 - y0 - 16) // 5
    for pi in range(5):
        py0 = y0 + 10 + pi * step_p
        py1 = py0 + step_p - 10
        dr.rectangle([x0 + 5, py0, x1 - 5, py1], fill=(32, 22, 18), outline=(92, 68, 52), width=2)
        dr.rectangle([x0 + 11, py0 + 6, x1 - 11, py1 - 6], fill=pip_cols[pi])
        dr.rectangle([x0 + 15, py0 + 10, x1 - 15, py1 - 10], fill=cream if pi != 3 else (255, 168, 132))

    # ------------------------------------------------------------------
    # 3. VW_LEFT_RADAR (140x140): Upper-left circular emerald/amber radar sweep
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["VW_LEFT_RADAR"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    rad = (x1 - x0) // 2 - 4
    dr.rectangle([x0, y0, x1, y1], fill=bg_dk)
    dr.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(10, 20, 14), outline=gold, width=4)
    # Radar sweep pie wedge
    dr.pieslice([cx - rad + 8, cy - rad + 8, cx + rad - 8, cy + rad - 8], -70, -18, fill=(24, 88, 54))
    for rr in (rad - 12, rad - 30, rad - 48):
        dr.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=em_dk, width=2)
    # Radial tick marks
    for deg in range(0, 360, 30):
        ar = math.radians(deg)
        dr.line([
            (cx + math.cos(ar) * (rad - 12), cy + math.sin(ar) * (rad - 12)),
            (cx + math.cos(ar) * (rad - 4),  cy + math.sin(ar) * (rad - 4)),
        ], fill=gold_hi if deg % 90 == 0 else em_mid, width=2)
    # Sweep line & glowing orange target contact + emerald friendly chevron (Ref 1 & Ref 2!)
    dr.line([(cx, cy), (cx + int(rad * 0.72), cy - int(rad * 0.44))], fill=em_hi, width=2)
    dr.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=gold_hi)
    dr.ellipse([cx + 18, cy - 22, cx + 28, cy - 12], fill=orange, outline=cream, width=1)
    dr.polygon([(cx + 30, cy - 6), (cx + 42, cy - 16), (cx + 42, cy + 4)], fill=em_hi)

    # ------------------------------------------------------------------
    # 4. VW_LEFT_AUX (108x108): Lower-left smaller circular teal/amber shield/power dial
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["VW_LEFT_AUX"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    rad = (x1 - x0) // 2 - 4
    dr.rectangle([x0, y0, x1, y1], fill=bg_dk)
    dr.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(8, 22, 22), outline=teal, width=4)
    # 8 segmented teal-emerald power/shield wedges
    for si in range(8):
        a0 = si * 45 + 6
        a1 = a0 + 33
        col_arc = teal_hi if si in (0, 1, 2, 5, 6, 7) else (24, 78, 72)
        dr.pieslice([cx - rad + 9, cy - rad + 9, cx + rad - 9, cy + rad - 9], a0, a1, fill=col_arc)
    dr.ellipse([cx - 20, cy - 20, cx + 20, cy + 20], fill=(12, 20, 18), outline=gold, width=3)
    dr.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=orange)

    # ------------------------------------------------------------------
    # 5. VW_RIGHT_GYRO (140x140): Upper-right circular horizon/vector attitude dial
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["VW_RIGHT_GYRO"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    rad = (x1 - x0) // 2 - 4
    dr.rectangle([x0, y0, x1, y1], fill=bg_dk)
    dr.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(12, 26, 20), outline=em_hi, width=4)
    # Pitch horizon ladder & dark upper/lower hemisphere contrast
    dr.pieslice([cx - rad + 6, cy - rad + 6, cx + rad - 6, cy + rad - 6], 0, 180, fill=(18, 46, 34))
    dr.line([(cx - rad + 10, cy), (cx + rad - 10, cy)], fill=em_hi, width=2)
    for dy in (-24, -12, 12, 24):
        hw = 22 if abs(dy) == 12 else 14
        dr.line([(cx - hw, cy + dy), (cx + hw, cy + dy)], fill=em_mid, width=2)
    # Iconic bright golden-yellow upward vector/attitude chevron (exact Ref 1 & Ref 2!)
    dr.polygon([(cx, cy - 26), (cx + 22, cy + 24), (cx, cy + 12), (cx - 22, cy + 24)],
               fill=gold_hi, outline=cream)
    dr.line([(cx, cy - 26), (cx, cy + 28)], fill=orange, width=2)
    for deg in range(0, 360, 45):
        ar = math.radians(deg)
        dr.line([
            (cx + math.cos(ar) * (rad - 10), cy + math.sin(ar) * (rad - 10)),
            (cx + math.cos(ar) * (rad - 3),  cy + math.sin(ar) * (rad - 3)),
        ], fill=gold, width=2)

    # ------------------------------------------------------------------
    # 6. VW_OVERHEAD_L (108x108): Left overhead A-pillar circular attitude/target reticle
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["VW_OVERHEAD_L"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    rad = (x1 - x0) // 2 - 4
    dr.rectangle([x0, y0, x1, y1], fill=(3, 8, 5))
    dr.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(4, 14, 8), outline=em_hi, width=5)
    dr.ellipse([cx - rad + 11, cy - rad + 11, cx + rad - 11, cy + rad - 11], outline=gold, width=2)
    dr.line([(cx - rad + 8, cy), (cx - 14, cy)], fill=em_hi, width=4)
    dr.line([(cx + 14, cy), (cx + rad - 8, cy)], fill=em_hi, width=4)
    dr.line([(cx, cy - rad + 8), (cx, cy - 14)], fill=gold_hi, width=3)
    # Glowing golden center attitude triangle (exact Ref 1 & Ref 2 overhead pod!)
    dr.polygon([(cx, cy - 17), (cx + 20, cy + 12), (cx - 20, cy + 12)], fill=gold_hi, outline=orange)
    dr.ellipse([cx - 6, cy - 2, cx + 6, cy + 9], fill=(5, 16, 9))

    # ------------------------------------------------------------------
    # 7. VW_OVERHEAD_R (108x108): Right overhead A-pillar circular vector compass
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["VW_OVERHEAD_R"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    rad = (x1 - x0) // 2 - 4
    dr.rectangle([x0, y0, x1, y1], fill=(3, 8, 5))
    dr.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(4, 13, 8), outline=gold_hi, width=5)
    dr.ellipse([cx - 26, cy - 26, cx + 26, cy + 26], outline=em_hi, width=3)
    for deg in range(0, 360, 20):
        ar = math.radians(deg)
        r_in = rad - 14 if deg % 60 == 0 else rad - 9
        dr.line([
            (cx + math.cos(ar) * r_in, cy + math.sin(ar) * r_in),
            (cx + math.cos(ar) * (rad - 3), cy + math.sin(ar) * (rad - 3)),
        ], fill=gold_hi if deg % 60 == 0 else em_hi, width=3)
    # Rotating golden-emerald compass needle + cardinal markers
    dr.polygon([(cx, cy - 28), (cx + 9, cy), (cx, cy + 8), (cx - 9, cy)], fill=gold_hi)
    dr.polygon([(cx, cy + 25), (cx + 7, cy + 4), (cx - 7, cy + 4)], fill=em_hi)
    dr.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=orange)

    # ------------------------------------------------------------------
    # 8. VW_SIDE_CONSOLES (496x112): Port & Starboard side-console tactical strips
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["VW_SIDE_CONSOLES"]
    dr.rectangle([x0, y0, x1, y1], fill=(10, 14, 14), outline=em_mid, width=3)
    # 4 segmented Republic telemetry modules across wide strip
    seg_w = (x1 - x0 - 24) // 4
    for si in range(4):
        sx0 = x0 + 8 + si * (seg_w + 4)
        sx1 = sx0 + seg_w - 4
        dr.rectangle([sx0, y0 + 10, sx1, y1 - 10], fill=(14, 24, 20), outline=gold_dk, width=2)
        if si == 0:
            for bi in range(4):
                by = y0 + 20 + bi * 18
                bw = int((sx1 - sx0 - 16) * (0.92 - bi * 0.14))
                dr.rectangle([sx0 + 8, by, sx0 + 8 + bw, by + 11], fill=em_hi if bi < 3 else gold_hi)
        elif si == 1:
            for ci in range(5):
                bx = sx0 + 10 + ci * 20
                bh = 24 + ((ci * 17) % 44)
                dr.rectangle([bx, y1 - 18 - bh, bx + 13, y1 - 18], fill=teal_hi if ci % 2 == 0 else gold)
        elif si == 2:
            for ri in range(3):
                for ci in range(4):
                    px = sx0 + 12 + ci * 24
                    py = y0 + 22 + ri * 22
                    c_p = [em_hi, gold_hi, orange, teal_hi][(ri + ci) % 4]
                    dr.rectangle([px, py, px + 16, py + 14], fill=c_p)
        else:
            # S-foil & engine thermal bar readout
            dr.rectangle([sx0 + 10, y0 + 20, sx1 - 10, y0 + 44], fill=orange, outline=gold_hi, width=2)
            dr.rectangle([sx0 + 10, y0 + 54, sx1 - 24, y0 + 74], fill=em_hi)
            dr.rectangle([sx0 + 10, y0 + 82, sx1 - 36, y0 + 94], fill=teal_hi)

    return _save_tex(np.asarray(im, dtype=np.uint8), "vwing_hud_preview_512.png", is_png=True)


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
    slt_c, slt_orm, slt_n = _gen_slate_panel_1k()
    mar_c, mar_orm, mar_n = _gen_republic_maroon_1k()
    pla_c, pla_orm, pla_n = _gen_molded_plastic_512()
    lth_c, lth_orm, lth_n = _gen_seat_leather_512()
    hud_p = _gen_vwing_hud_preview_512()

    mats = {
        # 1. Anodized Gunmetal Alloy (2K): metallic 0.58..0.72 -> 0.94 edges, rough 0.24..0.40 / 0.64 crevices
        "gunmetal":       _make_pbr_mat("VWing_Gunmetal_Alloy", gun_c, gun_orm, gun_n,
                                        normal_strength=1.08, coat_weight=0.0, coat_rough=0.20, spec_ior=0.56),
        # 2. Machined Brushed Steel (1K): metallic 0.92..0.96, roughness 0.14..0.28
        "steel":          _make_pbr_mat("VWing_Brushed_Steel", stl_c, stl_orm, stl_n,
                                        normal_strength=0.92, coat_weight=0.0, coat_rough=0.12, spec_ior=0.62),
        # 3. Cool Republic Titanium/Slate Inner Faceplate (1K): metallic 0.48..0.64, rough 0.28..0.42, Coat 0.26 / 0.20
        "slate_panel":    _make_pbr_mat("VWing_Slate_Panel", slt_c, slt_orm, slt_n,
                                        normal_strength=0.88, coat_weight=0.26, coat_rough=0.20, spec_ior=0.55),
        # 4. Weathered Republic Dark Maroon-Crimson Collar & Sill Lip (1K): paint 0.14 -> 0.86 chips, Coat 0.45 / 0.16
        "maroon":         _make_pbr_mat("VWing_Republic_Maroon", mar_c, mar_orm, mar_n,
                                        normal_strength=0.92, coat_weight=0.45, coat_rough=0.16, spec_ior=0.54),
        # 5. True Dielectric Molded ABS Plastic (512): metallic=0.0, rough 0.18..0.30, Spec 0.60, Coat 0.78 / 0.09
        "molded_plastic": _make_pbr_mat("VWing_Molded_Plastic", pla_c, pla_orm, pla_n,
                                        normal_strength=0.65, coat_weight=0.78, coat_rough=0.09, spec_ior=0.60),
        # 6. Pebbled Dark Charcoal/Slate Seat Leather (512): metallic=0.0, rough 0.58..0.70
        "seat_leather":   _make_pbr_mat("VWing_Seat_Leather", lth_c, lth_orm, lth_n,
                                        normal_strength=1.05, coat_weight=0.06, coat_rough=0.38, spec_ior=0.46),
        # 7. Synthetic Rubber Grip & Corrugated Gaiter: metallic=0.0, rough 0.38, Coat 0.24
        "rubber_grip":    _make_solid_mat("VWing_Rubber_Grip", (0.022, 0.024, 0.028),
                                          rough=0.38, metal=0.0, coat_weight=0.24, coat_rough=0.22, spec_ior=0.54),
        # 8. Matte Dark Harness Webbing
        "harness_strap":  _make_solid_mat("VWing_Harness_Webbing", (0.014, 0.015, 0.018),
                                          rough=0.68, metal=0.0, coat_weight=0.04, coat_rough=0.42, spec_ior=0.40),
        # 9. Glossy Red Molded Polymer (Fire buttons / safety guards)
        "red_plastic":    _make_solid_mat("VWing_Red_Polymer", (0.72, 0.07, 0.05),
                                          rough=0.20, metal=0.0, coat_weight=0.80, coat_rough=0.08, spec_ior=0.60),
        # 10. Polished Clearcoat Optical Lens (metallic=0.0, rough=0.05, Coat=1.0 / 0.03)
        "optic_lens":     _make_solid_mat("VWing_Optic_Lens", (0.012, 0.022, 0.020),
                                          rough=0.05, metal=0.0, coat_weight=1.0, coat_rough=0.03, spec_ior=0.70),
        # 11. Polished Acrylic Emissive Indicator Lenses (metallic=0.0, rough=0.05, Coat=1.0 / 0.03)
        "led_amber":      _make_solid_mat("VWing_LED_Amber", (1.0, 0.62, 0.14),
                                          rough=0.05, metal=0.0, emissive=(1.0, 0.60, 0.14), em_str=3.4,
                                          coat_weight=1.0, coat_rough=0.03, spec_ior=0.66),
        "led_red":        _make_solid_mat("VWing_LED_Red", (1.0, 0.16, 0.10),
                                          rough=0.05, metal=0.0, emissive=(1.0, 0.16, 0.10), em_str=3.5,
                                          coat_weight=1.0, coat_rough=0.03, spec_ior=0.66),
        "led_green":      _make_solid_mat("VWing_LED_Green", (0.18, 0.96, 0.44),
                                          rough=0.05, metal=0.0, emissive=(0.18, 0.96, 0.44), em_str=3.2,
                                          coat_weight=1.0, coat_rough=0.03, spec_ior=0.66),
        "led_white":      _make_solid_mat("VWing_LED_White", (0.96, 0.98, 1.0),
                                          rough=0.05, metal=0.0, emissive=(0.94, 0.96, 1.0), em_str=2.8,
                                          coat_weight=1.0, coat_rough=0.03, spec_ior=0.66),
        "led_cyan":       _make_solid_mat("VWing_LED_Cyan", (0.20, 0.88, 0.96),
                                          rough=0.05, metal=0.0, emissive=(0.20, 0.88, 0.96), em_str=2.9,
                                          coat_weight=1.0, coat_rough=0.03, spec_ior=0.66),
    }

    # Strict Godot HUD material: VWing_cockpit-HUD
    hud_mat = bpy.data.materials.new(name="VWing_cockpit-HUD")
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
    _set_bsdf_input(bsdf, "Coat Weight", 0.06)
    _set_bsdf_input(bsdf, "Coat Roughness", 0.18)
    _set_bsdf_input(bsdf, "Specular IOR Level", 0.16)
    bsdf.inputs["Emission Strength"].default_value = 2.80
    nt.links.new(tex_h.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex_h.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["hud"] = hud_mat

    # Strict Godot Glass material: VWing_Canopy_Glass
    g_mat = bpy.data.materials.new(name="VWing_Canopy_Glass")
    g_mat.use_nodes = True
    g_bsdf = g_mat.node_tree.nodes.get("Principled BSDF")
    g_bsdf.inputs["Base Color"].default_value = (0.64, 0.78, 0.90, 1.0)
    g_bsdf.inputs["Roughness"].default_value = 0.03
    g_bsdf.inputs["Metallic"].default_value = 0.0
    _set_bsdf_input(g_bsdf, "Coat Weight", 1.0)
    _set_bsdf_input(g_bsdf, "Coat Roughness", 0.02)
    _set_bsdf_input(g_bsdf, "Specular IOR Level", 0.70)
    g_bsdf.inputs["Alpha"].default_value = 0.11
    g_mat.blend_method = "BLEND"
    mats["glass"] = g_mat
    return mats


# ==============================================================================
# 3. XHIGH BMESH SCULPTING HELPERS (>= 24-64 SEGS, BEVELED, KNURLED, GUARDED)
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


def _add_bevel_box_frame(bm, origin, right, up, fwd, local_center, size,
                         bevel_w=0.003, bevel_segs=2, mat_idx=0, uv_scale=2.5):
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


def _add_profiled_arch(bm, center, right, up, normal_out, rx_base, rz_base,
                       a0_deg, a1_deg, prof_dr_ax, steps=56, mat_idx=0, uv_scale=2.6):
    # Sweeps a closed 2D profile [(dr_radial_offset, axial_offset_along_normal_out), ...]
    # along an elliptical arch from a0_deg to a1_deg, with clean end caps
    c = Vector(center)
    rings = []
    for k in range(steps + 1):
        a = math.radians(a0_deg + (a1_deg - a0_deg) * (k / float(steps)))
        ca, sa = math.cos(a), math.sin(a)
        # Unit outward normal of ellipse at angle a
        nx, nz = ca / max(rx_base, 1e-5), sa / max(rz_base, 1e-5)
        nlen = math.hypot(nx, nz)
        nx /= nlen
        nz /= nlen
        px_base = ca * rx_base
        pz_base = sa * rz_base
        row = []
        for dr, ax in prof_dr_ax:
            p = c + right * (px_base + nx * dr) + up * (pz_base + nz * dr) + normal_out * ax
            row.append(bm.verts.new(p))
        rings.append(row)

    faces = []
    np_l = len(prof_dr_ax)
    uv_layer = bm.loops.layers.uv.verify()
    # Continuous smooth arc UV mapping (zero box-projection seams along curved maroon/gunmetal arch!)
    for k in range(steps):
        rA, rB = rings[k], rings[k + 1]
        u0 = (k / float(steps)) * uv_scale
        u1 = ((k + 1) / float(steps)) * uv_scale
        for j in range(np_l):
            nj = (j + 1) % np_l
            v0 = (j / float(np_l)) * 0.65
            v1 = ((j + 1) / float(np_l)) * 0.65
            f = bm.faces.new((rA[j], rB[j], rB[nj], rA[nj]))
            f.material_index = mat_idx
            for lp, uv in zip(f.loops, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]):
                lp[uv_layer].uv = uv
            faces.append(f)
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


def _add_swept_profile(bm, spine_pts, ref_normals, prof_2d, mat_idx=0, cap_ends=True, uv_scale=1.6):
    # Sweeps closed 2D profile [(u_side, v_normal), ...] along spine_pts with continuous tube UVs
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
        n_v = (n_v - tan * n_v.dot(tan))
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


def _add_hex_screw(bm, pos, normal, r=0.0026, h=0.0018, mat_idx=1):
    c = Vector(pos)
    n = Vector(normal).normalized()
    _add_cylinder(bm, c - n * 0.0006, c + n * 0.0005, r * 1.28, r * 1.15,
                  segs=8, bevel_caps=0.0, mat_idx=mat_idx)
    _add_cylinder(bm, c + n * 0.0004, c + n * h, r, r * 0.86,
                  segs=6, bevel_caps=0.0, mat_idx=mat_idx)


def _add_knurled_dial(bm, center, normal, r=0.010, h=0.014, flutes=16, mat_metal=1, mat_cap=4):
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
    _add_bevel_box_frame(bm, c + n * (h + 0.0005), u, v, n,
                         (r * 0.20, 0.0, 0.0), (r * 0.56, 0.0018, r * 0.20),
                         bevel_w=0.0, bevel_segs=1, mat_idx=mat_metal)


def _add_guarded_toggle(bm, origin, right, up, fwd, lx, ly, lz,
                        tilt_up=True, mat_metal=1, mat_guard=4):
    tc = origin + right * lx + fwd * ly + up * lz
    n_out = -fwd
    _add_cylinder(bm, tc - n_out * 0.002, tc + n_out * 0.0028, 0.0046, 0.0040,
                  segs=6, bevel_caps=0.0, mat_idx=mat_metal)
    sgn = 1.0 if tilt_up else -1.0
    tip = tc + n_out * 0.013 + up * (sgn * 0.0042)
    _add_cylinder(bm, tc + n_out * 0.002, tip, 0.0014, 0.0023,
                  segs=10, bevel_caps=0.0004, mat_idx=mat_metal)
    for sx in (-1.0, 1.0):
        _add_bevel_box_frame(bm, origin, right, up, fwd,
                             (lx + sx * 0.0056, ly - 0.0060, lz),
                             (0.0018, 0.012, 0.012), bevel_w=0.0004, bevel_segs=1, mat_idx=mat_guard)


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
                       bevel_w=0.0025, bevel_segs=2, mat_idx=0, uv_scale=3.0):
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
    _apply_box_uv(bm, scale=uv_scale, faces=faces)
    return faces


def _add_octagonal_bezel(bm, center, right, up, normal_out, hw_in, hh_in, ch_in,
                         border_w, z_back, z_front, mat_idx=0):
    # Multi-stepped chamfered octagonal frame around a rectangular-octagonal screen opening
    def oct_loop(hw, hh, ch):
        return [
            (-hw + ch, -hh), ( hw - ch, -hh), ( hw, -hh + ch), ( hw,  hh - ch),
            ( hw - ch,  hh), (-hw + ch,  hh), (-hw,  hh - ch), (-hw, -hh + ch),
        ]

    # 5 cross-section rings from recessed inner lip -> raised top crown -> outer beveled skirt
    ring_defs = [
        (0.000,         z_back),
        (0.000,         z_front - 0.004),
        (0.0035,        z_front),
        (border_w - 0.004, z_front),
        (border_w,      z_front - 0.005),
        (border_w + 0.003, z_back),
    ]
    rings = []
    for dr, ax in ring_defs:
        pts = oct_loop(hw_in + dr, hh_in + dr, ch_in + dr * 0.42)
        rings.append([bm.verts.new(center + right * x + up * z + normal_out * ax) for (x, z) in pts])
    faces = []
    nr = len(rings)
    for ri in range(nr):
        rA, rB = rings[ri], rings[(ri + 1) % nr]
        for k in range(8):
            nk = (k + 1) % 8
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = mat_idx
            faces.append(f)
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    _apply_box_uv(bm, scale=3.6, faces=faces)
    return faces


# ==============================================================================
# 4. HERO SEMI-CIRCULAR DOMED INSTRUMENT CONSOLE + TWIN GRIPS (VWing_Dome_Console)
# ==============================================================================

def _build_dome_console(mats):
    # Slot indices:
    # 0=gunmetal, 1=steel, 2=slate_panel, 3=maroon, 4=molded_plastic, 5=rubber_grip,
    # 6=red_plastic, 7=optic_lens, 8=led_amber, 9=led_red, 10=led_green, 11=led_white, 12=led_cyan
    mat_list = [
        mats["gunmetal"], mats["steel"], mats["slate_panel"], mats["maroon"],
        mats["molded_plastic"], mats["rubber_grip"], mats["red_plastic"], mats["optic_lens"],
        mats["led_amber"], mats["led_red"], mats["led_green"], mats["led_white"], mats["led_cyan"],
    ]
    obj = _new_mesh_obj("VWing_Dome_Console", mat_list)
    bm = bmesh.new()

    orig, r_v, u_v, fwd, n_out = _dome_frame()
    hud_specs = {}

    # ------------------------------------------------------------------
    # 1. SOLID REAR SEMI-CIRCULAR DOME HOUSING + COOL SLATE INNER FACEPLATE
    # ------------------------------------------------------------------
    # Extruded semi-circular dark gunmetal structural drum backing
    n_arc = 56
    dome_pts_back = []
    dome_pts_face = []
    for i in range(n_arc + 1):
        a = math.radians(-10.0 + 200.0 * (i / float(n_arc)))
        ca, sa = math.cos(a), math.sin(a)
        dome_pts_back.append((ca * (DOME_RX_OUT - 0.005), sa * (DOME_RZ_OUT - 0.005)))
        dome_pts_face.append((ca * (DOME_RX_IN + 0.003), sa * (DOME_RZ_IN + 0.003)))
    # Close along bottom stepped contour (slight upward cutout in center for grips!)
    dome_pts_back.extend([( 0.16, -0.055), ( 0.0, -0.048), (-0.16, -0.055)])
    dome_pts_face.extend([( 0.15, -0.028), ( 0.0, -0.022), (-0.15, -0.028)])

    # Rear gunmetal console structural body extending forward into nose bay (strictly y <= 0.88)
    _add_extruded_poly(bm, orig, r_v, u_v, n_out, dome_pts_back, -0.145, -0.003,
                       bevel_w=0.004, bevel_segs=2, mat_idx=0, uv_scale=2.2)

    # Crisp cool Republic Titanium/Slate Inner Instrument Faceplate (exact Ref 1 & Ref 2 contrast!)
    _add_extruded_poly(bm, orig, r_v, u_v, n_out, dome_pts_face, -0.004, 0.003,
                       bevel_w=0.0018, bevel_segs=1, mat_idx=2, uv_scale=2.8)

    # Subtle machined diagonal seam trim strips on left & right slate wings (Ref 2!)
    for sgn in (-1.0, 1.0):
        ang_s = math.radians(sgn * 34.0)
        sr = (r_v * math.cos(ang_s) + u_v * math.sin(ang_s)).normalized()
        su = n_out.cross(sr).normalized()
        _add_bevel_box_frame(bm, _dome_pt(sgn * 0.185, 0.072, 0.003), sr, su, fwd,
                             (0.0, 0.0, 0.0), (0.115, 0.0022, 0.0032), bevel_w=0.0005, bevel_segs=1, mat_idx=0)
        # Rivet screws along slate panel perimeter
        for fa_deg in (24, 52, 128, 156):
            if (sgn < 0 and fa_deg < 90) or (sgn > 0 and fa_deg > 90):
                continue
            ar = math.radians(fa_deg)
            _add_hex_screw(bm, _dome_pt(math.cos(ar) * 0.244, math.sin(ar) * 0.203, 0.003),
                           n_out, r=0.0022, h=0.0016, mat_idx=1)

    # ------------------------------------------------------------------
    # 2. SIGNATURE SEMI-CIRCULAR ARCHED GUNMETAL SHROUD + REPUBLIC MAROON COLLAR
    #    (Ref 1 & Ref 2: smooth sweeping arched dome rim!)
    # ------------------------------------------------------------------
    # Inner stepped dark gunmetal glare hood & bezel ring (60 smooth segments!)
    gun_arch_prof = [
        (-0.008, -0.004),
        (-0.008,  0.008),
        (-0.003,  0.017),
        ( 0.012,  0.019),
        ( 0.018,  0.012),
        ( 0.018, -0.024),
        ( 0.012, -0.115),
        (-0.004, -0.115),
    ]
    _add_profiled_arch(bm, orig, r_v, u_v, n_out, DOME_RX_IN, DOME_RZ_IN,
                       -8.0, 188.0, gun_arch_prof, steps=60, mat_idx=0, uv_scale=2.4)

    # Iconic Weathered Republic Maroon-Crimson Outer Arched Trim Band (Ref 2!)
    maroon_arch_prof = [
        ( 0.015, -0.088),
        ( 0.015,  0.013),
        ( 0.020,  0.018),
        ( 0.036,  0.014),
        ( 0.040,  0.002),
        ( 0.038, -0.092),
    ]
    _add_profiled_arch(bm, orig, r_v, u_v, n_out, DOME_RX_IN, DOME_RZ_IN,
                       -8.0, 188.0, maroon_arch_prof, steps=60, mat_idx=3, uv_scale=2.2)

    # Crisp thin brushed-steel inner arch trim wire & bolt heads along arch shoulder
    steel_arch_prof = [
        (-0.004, 0.0165),
        ( 0.001, 0.0192),
        ( 0.005, 0.0192),
        ( 0.005, 0.0165),
    ]
    _add_profiled_arch(bm, orig, r_v, u_v, n_out, DOME_RX_IN, DOME_RZ_IN,
                       -4.0, 184.0, steel_arch_prof, steps=56, mat_idx=1, uv_scale=3.8)

    # ------------------------------------------------------------------
    # 3. RECESSED 9-SLOT VERTICAL COOLING VENT GRILLE ACROSS TOP CROWN ARCH
    #    (Exact Ref 1 & Ref 2: directly above central octagonal MFD!)
    # ------------------------------------------------------------------
    # Dark recessed housing frame & 9 individual vertical louver bays
    vent_z_bot = 0.168
    vent_w_tot = 0.164
    n_slots = 9
    slot_pitch = vent_w_tot / float(n_slots)

    # Outer dark gunmetal crown vent surround bezel
    _add_bevel_box_frame(bm, _dome_pt(0.0, 0.188, 0.004), r_v, u_v, fwd,
                         (0.0, 0.0, 0.0), (vent_w_tot + 0.014, 0.012, 0.044),
                         bevel_w=0.0022, bevel_segs=2, mat_idx=0)
    # Dark recessed interior plenum cavity floor
    _add_bevel_box_frame(bm, _dome_pt(0.0, 0.188, -0.003), r_v, u_v, fwd,
                         (0.0, 0.0, 0.0), (vent_w_tot, 0.006, 0.036),
                         bevel_w=0.0, bevel_segs=1, mat_idx=4)

    for si in range(n_slots + 1):
        sx = -vent_w_tot * 0.5 + si * slot_pitch
        # Slight arch height contour following dome crown curve!
        arch_z_top = min(0.207, DOME_RZ_IN * math.sqrt(max(0.08, 1.0 - (sx / DOME_RX_IN) ** 2)) - 0.008)
        slot_h = max(0.024, arch_z_top - vent_z_bot)
        # Vertical machined gunmetal divider fin
        _add_bevel_box_frame(bm, _dome_pt(sx, vent_z_bot + slot_h * 0.5, 0.0055), r_v, u_v, fwd,
                             (0.0, 0.0, 0.0), (0.0034, 0.014, slot_h),
                             bevel_w=0.0006, bevel_segs=1, mat_idx=0)
        # Inside each bay: 3 angled machined brushed-steel cooling louver blades!
        if si < n_slots:
            bx = sx + slot_pitch * 0.5
            for li in range(3):
                lz_b = vent_z_bot + 0.006 + li * ((slot_h - 0.012) / 2.2)
                lv_rot = Matrix.Rotation(math.radians(-26.0), 3, r_v)
                lv_u = (lv_rot @ u_v).normalized()
                lv_f = (lv_rot @ fwd).normalized()
                _add_bevel_box_frame(bm, _dome_pt(bx, lz_b, 0.003), r_v, lv_u, lv_f,
                                     (0.0, 0.0, 0.0), (slot_pitch - 0.0046, 0.0085, 0.0018),
                                     bevel_w=0.0003, bevel_segs=1, mat_idx=1)

    # ------------------------------------------------------------------
    # 4. CENTRAL OCTAGONAL-CHAMFERED TACTICAL MFD (VW_CENTER_MAIN)
    #    + FLANKING LEFT & RIGHT 5-PIP ILLUMINATED COLUMNS (VW_FLANK_PIPS)
    # ------------------------------------------------------------------
    mfd_lz = 0.094
    mfd_hw = 0.081   # Screen half-width (total 0.162m)
    mfd_hh = 0.056   # Screen half-height (total 0.112m, aspect 1.446:1)
    mfd_ch = 0.0145  # 45-deg octagonal corner chamfer
    mfd_ctr = _dome_pt(0.0, mfd_lz, 0.0)

    # Dark recessed display well floor behind glass
    _add_bevel_box_frame(bm, mfd_ctr - n_out * 0.003, r_v, u_v, fwd, (0.0, 0.0, 0.0),
                         (mfd_hw * 2.0 + 0.012, 0.008, mfd_hh * 2.0 + 0.012), bevel_w=0.001, bevel_segs=1, mat_idx=4)

    # Outer heavy stepped dark gunmetal octagonal housing bezel
    _add_octagonal_bezel(bm, mfd_ctr, r_v, u_v, n_out,
                         mfd_hw, mfd_hh, mfd_ch, border_w=0.016, z_back=-0.004, z_front=0.0155, mat_idx=0)
    # Inner crisp brushed-steel machined octagonal retention ring
    _add_octagonal_bezel(bm, mfd_ctr, r_v, u_v, n_out,
                         mfd_hw - 0.001, mfd_hh - 0.001, mfd_ch - 0.001,
                         border_w=0.0045, z_back=0.003, z_front=0.0168, mat_idx=1)

    # 8 Machined brushed-steel hex socket bolts at the octagonal corners + top/bottom detent notches
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            _add_hex_screw(bm, _dome_pt(sx * (mfd_hw + 0.006), mfd_lz + sz * (mfd_hh - 0.006), 0.0155),
                           n_out, r=0.0022, h=0.0018, mat_idx=1)
            _add_hex_screw(bm, _dome_pt(sx * (mfd_hw - 0.008), mfd_lz + sz * (mfd_hh + 0.007), 0.0155),
                           n_out, r=0.0022, h=0.0018, mat_idx=1)
    # Top & bottom center molded-plastic latch tabs on MFD bezel (exact Ref 1!)
    for sz in (-1.0, 1.0):
        _add_bevel_box_frame(bm, _dome_pt(0.0, mfd_lz + sz * (mfd_hh + 0.0085), 0.0155), r_v, u_v, fwd,
                             (0.0, 0.0, 0.0), (0.036, 0.006, 0.007), bevel_w=0.0014, bevel_segs=1, mat_idx=4)

    # Register central octagonal MFD HUD surface (slightly proud of well, recessed inside bezel!)
    oct_hud_pts = [
        (-mfd_hw + mfd_ch, -mfd_hh), ( mfd_hw - mfd_ch, -mfd_hh),
        ( mfd_hw, -mfd_hh + mfd_ch), ( mfd_hw,  mfd_hh - mfd_ch),
        ( mfd_hw - mfd_ch,  mfd_hh), (-mfd_hw + mfd_ch,  mfd_hh),
        (-mfd_hw,  mfd_hh - mfd_ch), (-mfd_hw, -mfd_hh + mfd_ch),
    ]
    hud_specs["VW_CENTER_MAIN"] = ("poly", mfd_ctr + n_out * 0.0055, r_v, u_v, n_out, oct_hud_pts)

    # FLANKING LEFT & RIGHT VERTICAL 5-PIP ILLUMINATED INDICATOR COLUMNS (VW_FLANK_PIPS)
    for sgn, side_tag in ((-1.0, "L"), (1.0, "R")):
        px_col = sgn * (mfd_hw + 0.0265)
        col_c = _dome_pt(px_col, mfd_lz, 0.0)
        # Molded dark ABS vertical annunciator pod frame
        _add_bevel_box_frame(bm, col_c + n_out * 0.005, r_v, u_v, fwd, (0.0, 0.0, 0.0),
                             (0.0165, 0.013, 0.094), bevel_w=0.0020, bevel_segs=2, mat_idx=4)
        # Brushed-steel side clamp trim
        _add_bevel_box_frame(bm, col_c + n_out * 0.006, r_v, u_v, fwd, (sgn * 0.0082, 0.0, 0.0),
                             (0.0024, 0.012, 0.088), bevel_w=0.0005, bevel_segs=1, mat_idx=1)
        # 5 horizontal molded divider ribs creating 5 distinct pip windows over the HUD strip
        for di in range(6):
            dz = -0.043 + di * (0.086 / 5.0)
            _add_bevel_box_frame(bm, col_c + n_out * 0.012, r_v, u_v, fwd, (0.0, 0.0, dz),
                                 (0.0145, 0.0032, 0.0022), bevel_w=0.0004, bevel_segs=1, mat_idx=0)
        hud_specs[f"VW_FLANK_PIPS_{side_tag}"] = (
            "quad", col_c + n_out * 0.0124, r_v, u_v, n_out, 0.0125, 0.084
        )

    # ------------------------------------------------------------------
    # 5. LEFT FLANK DUAL CIRCULAR RECESSED DIALS (VW_LEFT_RADAR + VW_LEFT_AUX)
    #    + 3 CURVED GLOWING AMBER/RED INDICATOR LAMPS (Ref 1 & Ref 2!)
    # ------------------------------------------------------------------
    def _build_circular_dial_bezel(lx, lz, r_scr, bezel_w, depth_protr=0.0155, n_screws=4):
        dc = _dome_pt(lx, lz, 0.0)
        # Recessed dark backing cavity
        _add_cylinder(bm, dc - n_out * 0.004, dc + n_out * 0.0035,
                      r_scr + 0.002, r_scr + 0.002, segs=40, bevel_caps=0.0, mat_idx=4)
        # Outer dark gunmetal chamfered bezel collar (48 segs!)
        r_out = r_scr + bezel_w
        prof_gun = [
            (r_scr + 0.001, -0.003),
            (r_out + 0.003, -0.003),
            (r_out + 0.003,  0.005),
            (r_out - 0.001,  depth_protr - 0.002),
            (r_scr + 0.0035, depth_protr),
            (r_scr + 0.001,  depth_protr - 0.003),
        ]
        _add_profiled_ring(bm, dc, r_v, u_v, n_out, prof_gun, segs=48, mat_idx=0)
        # Inner machined brushed-steel chamfered lens retaining ring (48 segs!)
        prof_stl = [
            (r_scr - 0.0005, 0.005),
            (r_scr + 0.0032, depth_protr - 0.001),
            (r_scr + 0.0032, depth_protr + 0.0012),
            (r_scr + 0.0005, depth_protr + 0.0012),
        ]
        _add_profiled_ring(bm, dc, r_v, u_v, n_out, prof_stl, segs=48, mat_idx=1)
        # Micro brushed-steel fasteners around dial rim
        for ki in range(n_screws):
            ang = math.radians(45.0 + ki * (360.0 / n_screws))
            rs = r_out - 0.002
            sp = dc + r_v * (math.cos(ang) * rs) + u_v * (math.sin(ang) * rs) + n_out * (depth_protr - 0.002)
            _add_hex_screw(bm, sp, n_out, r=0.0016, h=0.0013, mat_idx=1)
        return dc + n_out * 0.0060

    # Upper-left medium circular radar/sweep dial (VW_LEFT_RADAR)
    radar_c = _build_circular_dial_bezel(-0.165, 0.116, r_scr=0.0285, bezel_w=0.0085, depth_protr=0.0155, n_screws=4)
    hud_specs["VW_LEFT_RADAR"] = ("disc", radar_c, r_v, u_v, n_out, 0.0565, 0.0565)

    # Lower-left smaller circular shield/power dial (VW_LEFT_AUX)
    aux_c = _build_circular_dial_bezel(-0.208, 0.044, r_scr=0.0205, bezel_w=0.0070, depth_protr=0.0145, n_screws=4)
    hud_specs["VW_LEFT_AUX"] = ("disc", aux_c, r_v, u_v, n_out, 0.0405, 0.0405)

    # Small recessed slate-plate mechanical rivets & micro-buttons near left flank (Ref 2!)
    for (bx, bz) in ((-0.214, 0.088), (-0.226, 0.075), (-0.132, 0.156)):
        bp = _dome_pt(bx, bz, 0.003)
        _add_cylinder(bm, bp, bp + n_out * 0.005, 0.0042, 0.0034, segs=16, mat_idx=1)
        _add_cylinder(bm, bp + n_out * 0.0045, bp + n_out * 0.0072, 0.0024, 0.0020, segs=12, mat_idx=4)

    # 3 Curved Glowing Amber/Red Indicator Lamps hugging the lower-left curve (exact Ref 1!)
    lamp_specs_l = [
        (-0.184, 0.004, 9),   # outer warm red-orange
        (-0.166, 0.011, 8),   # middle bright amber
        (-0.148, 0.018, 8),   # inner glowing amber
    ]
    for lx_l, lz_l, lm_idx in lamp_specs_l:
        lp = _dome_pt(lx_l, lz_l, 0.003)
        _add_cylinder(bm, lp - n_out * 0.002, lp + n_out * 0.0075, 0.0064, 0.0056, segs=18, mat_idx=4)
        _add_cylinder(bm, lp + n_out * 0.0070, lp + n_out * 0.0102, 0.0042, 0.0032, segs=16, mat_idx=lm_idx)

    # ------------------------------------------------------------------
    # 6. RIGHT FLANK CIRCULAR HORIZON/VECTOR DIAL (VW_RIGHT_GYRO)
    #    + TINY UPPER-LEFT COMPANION GAUGE + LOWER-RIGHT ANNUNCIATOR CLUSTER
    # ------------------------------------------------------------------
    gyro_c = _build_circular_dial_bezel(0.168, 0.114, r_scr=0.0275, bezel_w=0.0085, depth_protr=0.0155, n_screws=4)
    hud_specs["VW_RIGHT_GYRO"] = ("disc", gyro_c, r_v, u_v, n_out, 0.0545, 0.0545)

    # Tiny upper-left companion indicator gauge perched right at 10:30 of VW_RIGHT_GYRO (exact Ref 1 & Ref 2!)
    comp_c = _dome_pt(0.138, 0.149, 0.002)
    _add_cylinder(bm, comp_c - n_out * 0.002, comp_c + n_out * 0.012, 0.0125, 0.0112, segs=28, mat_idx=0)
    _add_cylinder(bm, comp_c + n_out * 0.011, comp_c + n_out * 0.0138, 0.0100, 0.0092, segs=28, mat_idx=1)
    _add_cylinder(bm, comp_c + n_out * 0.008, comp_c + n_out * 0.0115, 0.0078, 0.0078, segs=24, mat_idx=7)
    _add_cylinder(bm, comp_c + n_out * 0.011, comp_c + n_out * 0.0126, 0.0034, 0.0028, segs=16, mat_idx=8)

    # Lower-right rectangular recessed slate/plastic switch pocket (Ref 1 & Ref 2!)
    rbay_c = _dome_pt(0.172, 0.052, 0.004)
    _add_bevel_box_frame(bm, rbay_c, r_v, u_v, fwd, (0.0, 0.0, 0.0),
                         (0.054, 0.010, 0.028), bevel_w=0.0020, bevel_segs=2, mat_idx=0)
    _add_bevel_box_frame(bm, rbay_c + n_out * 0.003, r_v, u_v, fwd, (0.0, 0.0, 0.0),
                         (0.044, 0.005, 0.020), bevel_w=0.001, bevel_segs=1, mat_idx=4)
    # Recessed bright red status rocker inside right bay (Ref 2!)
    _add_bevel_box_frame(bm, rbay_c + n_out * 0.006, r_v, u_v, fwd, (0.014, 0.0, 0.0),
                         (0.010, 0.005, 0.012), bevel_w=0.001, bevel_segs=1, mat_idx=6)

    # Compact 3-button glowing white/red/amber annunciator cluster hugging lower-right shoulder (Ref 1 & Ref 2!)
    ann_c = _dome_pt(0.184, 0.012, 0.004)
    _add_bevel_box_frame(bm, ann_c, r_v, u_v, fwd, (0.0, 0.0, 0.0),
                         (0.056, 0.012, 0.020), bevel_w=0.002, bevel_segs=2, mat_idx=4)
    for bi, (bx, lm_idx) in enumerate(((-0.017, 11), (0.0, 9), (0.017, 8))):
        _add_bevel_box_frame(bm, ann_c + n_out * 0.0065, r_v, u_v, fwd, (bx, 0.0, 0.0),
                             (0.011, 0.006, 0.010), bevel_w=0.0012, bevel_segs=1, mat_idx=lm_idx)

    # Sculpted glowing orange rotary dial tucked on right lower console flank (Ref 3 detail!)
    rot_c = _dome_pt(0.228, 0.044, 0.003)
    _add_knurled_dial(bm, rot_c, n_out, r=0.0135, h=0.016, flutes=18, mat_metal=1, mat_cap=4)
    _add_profiled_ring(bm, rot_c + n_out * 0.0145, r_v, u_v, n_out,
                       [(0.006, 0.0), (0.0095, 0.0), (0.0095, 0.0022), (0.006, 0.0022)], segs=24, mat_idx=8)

    # ------------------------------------------------------------------
    # 7. LOWER SCULPTED CONSOLE SKIRT, TWIN KNEE-RIBS & TWIN ERGONOMIC FLIGHT GRIPS (Ref 1 & Ref 3!)
    # ------------------------------------------------------------------
    # Lower stepped dark gunmetal pedestal below octagonal MFD
    _add_bevel_box_frame(bm, _dome_pt(0.0, -0.028, -0.025), r_v, u_v, fwd, (0.0, 0.0, 0.0),
                         (0.24, 0.095, 0.072), bevel_w=0.006, bevel_segs=2, mat_idx=0)
    # Twin sculpted angled lower knee-ribs sweeping down & outward (exact Ref 1 lower dash!)
    for sgn in (-1.0, 1.0):
        ang_k = math.radians(sgn * -28.0)
        kr = (r_v * math.cos(ang_k) + u_v * math.sin(ang_k)).normalized()
        ku = n_out.cross(kr).normalized()
        _add_bevel_box_frame(bm, _dome_pt(sgn * 0.135, -0.036, 0.004), kr, ku, fwd, (0.0, 0.0, 0.0),
                             (0.046, 0.036, 0.095), bevel_w=0.005, bevel_segs=2, mat_idx=0)
        # Brushed-steel chamfered knee-rib accent strip
        _add_bevel_box_frame(bm, _dome_pt(sgn * 0.135, -0.036, 0.021), kr, ku, fwd, (0.0, 0.0, 0.0),
                             (0.012, 0.005, 0.078), bevel_w=0.001, bevel_segs=1, mat_idx=1)

    # TWIN LOWER ERGONOMIC FLIGHT YOKE / CONTROL GRIPS (Ref 3!)
    # Mounted cleanly on a central floor/console yoke crossbar so grip heads frame right at
    # the bottom edge of the 66 deg POV without obstructing a single pixel of VW_CENTER_MAIN!
    hub_c = Vector((0.0, 0.500, -0.565))
    # Bolted octagonal yoke floor housing + corrugated rubber gimbal boot
    _add_cylinder(bm, hub_c - Vector((0, 0, 0.090)), hub_c + Vector((0, 0, 0.018)),
                  0.062, 0.054, segs=8, bevel_caps=0.003, mat_idx=0)
    for bi in range(8):
        a = math.radians(22.5 + bi * 45.0)
        _add_hex_screw(bm, hub_c + Vector((math.cos(a) * 0.046, math.sin(a) * 0.046, 0.018)),
                       Vector((0, 0, 1)), r=0.0024, h=0.0018, mat_idx=1)

    # Corrugated rubber floor boot (28 segs!)
    boot_rings = []
    for bi in range(17):
        s = bi / 16.0
        zz = -0.548 + s * 0.095
        r_b = 0.044 * (1.0 - s) + 0.020 * s + 0.0048 * math.sin(s * math.pi * 8.0) * math.sin(s * math.pi)
        boot_rings.append([bm.verts.new(Vector((math.cos(2.0 * math.pi * k / 28.0) * r_b,
                                                0.500 + math.sin(2.0 * math.pi * k / 28.0) * r_b, zz)))
                           for k in range(28)])
    bfaces = []
    for bi in range(16):
        rA, rB = boot_rings[bi], boot_rings[bi + 1]
        for k in range(28):
            nk = (k + 1) % 28
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = 5
            bfaces.append(f)
    bmesh.ops.recalc_face_normals(bm, faces=bfaces)

    # Machined central steel steering column rising to horizontal twin-grip yoke crossbar
    _add_cylinder(bm, Vector((0.0, 0.500, -0.458)), Vector((0.0, 0.515, -0.398)), 0.018, 0.016, segs=24, mat_idx=1)
    _add_bevel_box_frame(bm, Vector((0.0, 0.512, -0.394)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (0.238, 0.036, 0.028), bevel_w=0.005, bevel_segs=2, mat_idx=0)
    _add_cylinder(bm, Vector((0.0, 0.492, -0.394)), Vector((0.0, 0.532, -0.394)), 0.020, 0.020, segs=24, mat_idx=1)

    # Twin sculpted left & right ergonomic flight grips rising to z = -0.278 at y = 0.478 (v_ndc = -0.89!)
    for sgn in (-1.0, 1.0):
        gx = sgn * 0.106
        # Curved machined steel lower yoke elbow into grip base
        _add_tube_curve(bm,
                        Vector((sgn * 0.102, 0.502, -0.394)),
                        Vector((sgn * 0.118, 0.496, -0.382)),
                        Vector((sgn * 0.114, 0.488, -0.362)),
                        Vector((gx,          0.482, -0.344)),
                        r_base=0.0125, r_end=0.0135, steps=14, segs=18, mat_idx=1)
        # Contoured ribbed dark rubber ergonomic handgrip (24 segs!)
        _add_tube_curve(bm,
                        Vector((gx,           0.482, -0.344)),
                        Vector((gx - sgn*0.003, 0.486, -0.324)),
                        Vector((gx - sgn*0.005, 0.484, -0.304)),
                        Vector((gx - sgn*0.006, 0.478, -0.286)),
                        r_base=0.0155, r_end=0.0172, r_amp=0.0014, ribs=5, steps=14, segs=24, mat_idx=5)
        # Molded dark ABS control head tilted gently inward toward pilot thumb!
        hc = Vector((gx - sgn * 0.006, 0.476, -0.280))
        h_r = Vector((math.cos(math.radians(sgn * -12.0)), math.sin(math.radians(sgn * -12.0)), 0.0)).normalized()
        h_u = Vector((0.0, -0.24, 0.97)).normalized()
        h_f = h_r.cross(h_u).normalized()
        if h_f.y < 0:
            h_f = -h_f
        _add_bevel_box_frame(bm, hc, h_r, h_u, h_f, (0.0, 0.0, 0.0),
                             (0.036, 0.034, 0.022), bevel_w=0.0045, bevel_segs=2, mat_idx=4)
        # Iconic Ref 3 Bright Red Molded Thumb Fire Button (inboard side!)
        fb = hc + h_r * (-sgn * 0.009) - h_f * 0.011 + h_u * 0.007
        _add_cylinder(bm, fb - h_f * 0.002, fb + h_u * 0.007, 0.0052, 0.0044, segs=16, mat_idx=6)
        # Iconic Ref 3 Glowing Emerald-Green LED Thumb Cap (outboard top!)
        gb = hc + h_r * (sgn * 0.008) - h_f * 0.008 + h_u * 0.009
        _add_cylinder(bm, gb - h_u * 0.002, gb + h_u * 0.005, 0.0058, 0.0050, segs=16, mat_idx=1)
        _add_cylinder(bm, gb + h_u * 0.004, gb + h_u * 0.008, 0.0040, 0.0034, segs=16, mat_idx=10)
        # Brushed-steel forward finger trigger & protective curved trigger guard!
        _add_bevel_box_frame(bm, Vector((gx - sgn * 0.004, 0.500, -0.300)),
                             Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.006, 0.012, 0.022), bevel_w=0.0015, bevel_segs=1, mat_idx=1)
        _add_tube_curve(bm,
                        Vector((gx - sgn * 0.004, 0.494, -0.282)),
                        Vector((gx - sgn * 0.004, 0.520, -0.290)),
                        Vector((gx - sgn * 0.004, 0.518, -0.320)),
                        Vector((gx - sgn * 0.004, 0.494, -0.326)),
                        r_base=0.0024, steps=10, segs=10, mat_idx=1)

    _finish_bm(bm, obj, smooth=True)
    return obj, hud_specs


# ==============================================================================
# 5. OVERHEAD ARCH HOOP, TWIN A-PILLARS & HANGING GAUGE PODS (VWing_Overhead_Frame)
#    Strictly ZERO opaque geometry inside +-17 deg H x [-7..+23 deg] V!
#    NOTE: Object & material names MUST NOT contain glass/canopy/window/hud!
# ==============================================================================

def _glazing_surface_params(y):
    # Piecewise smoothstep interpolation along Y for fuller rounded-shoulder V-Wing dome glazing
    # (y, half_width, z_sill, z_crown)
    table = [
        ( 0.875, 0.272, -0.168, -0.134),
        ( 0.800, 0.336, -0.224, -0.012),
        ( 0.700, 0.388, -0.236,  0.130),
        ( 0.560, 0.428, -0.236,  0.248),
        ( 0.420, 0.450, -0.236,  0.302),
        ( 0.220, 0.462, -0.236,  0.354),
        ( 0.000, 0.464, -0.236,  0.376),
        (-0.240, 0.452, -0.234,  0.368),
        (-0.460, 0.418, -0.152,  0.336),
        (-0.660, 0.362, -0.044,  0.278),
        (-0.780, 0.318,  0.020,  0.232),
    ]
    if y >= table[0][0]:
        return table[0][1], table[0][2], table[0][3]
    if y <= table[-1][0]:
        return table[-1][1], table[-1][2], table[-1][3]
    for i in range(len(table) - 1):
        y0, hw0, zs0, zc0 = table[i]
        y1, hw1, zs1, zc1 = table[i + 1]
        if y1 <= y <= y0:
            t = (y0 - y) / max(y0 - y1, 1e-6)
            ts = t * t * (3.0 - 2.0 * t)
            return (
                hw0 + (hw1 - hw0) * ts,
                zs0 + (zs1 - zs0) * ts,
                zc0 + (zc1 - zc0) * ts,
            )
    return table[-1][1], table[-1][2], table[-1][3]


def _glazing_point(y, theta):
    # theta in [0..pi]: 0=right sill (+X), pi/2=top crown (+Z), pi=left sill (-X)
    # Exponent 0.72 gives fuller rounded starfighter canopy shoulders (keeps overhead pods 100% inside glass!)
    hw, zs, zc = _glazing_surface_params(y)
    px = math.cos(theta) * hw
    sa = max(0.0, math.sin(theta))
    pz = zs + (sa ** 0.72) * (zc - zs)
    return Vector((px, y, pz))


def _build_overhead_frame(mats):
    # Slot indices:
    # 0=gunmetal, 1=steel, 2=slate_panel, 3=maroon, 4=molded_plastic, 5=rubber_grip, 6=led_amber, 7=led_green
    mat_list = [
        mats["gunmetal"], mats["steel"], mats["slate_panel"], mats["maroon"],
        mats["molded_plastic"], mats["rubber_grip"], mats["led_amber"], mats["led_green"],
    ]
    obj = _new_mesh_obj("VWing_Overhead_Frame", mat_list)
    bm = bmesh.new()

    pod_hud_specs = {}
    pod_centers = []

    # ------------------------------------------------------------------
    # 1. SIGNATURE WIDE CURVED OVERHEAD ARCH HOOP (Ref 1 Hero Framing!)
    #    Sweeps wide around periphery from sills (y=0.265) forward to top crown (y=0.470, z=+0.285).
    #    Leaves u_ndc in [-0.74..+0.74] at v_ndc=+0.50 WIDE OPEN for A-pillars & hanging gauge pods!
    # ------------------------------------------------------------------
    n_hoop = 60
    hoop_pts = []
    hoop_nrm = []
    for i in range(n_hoop + 1):
        theta = math.pi * (i / float(n_hoop))  # 0=right sill -> pi/2=top -> pi=left sill
        sa = math.sin(theta)
        yy = 0.265 + 0.205 * (sa ** 0.78)
        pt = _glazing_point(yy, theta)
        hoop_pts.append(pt)
        in_n = (Vector((0.0, yy - 0.10, -0.22)) - pt).normalized()
        hoop_nrm.append(in_n)

    # Multi-faceted beveled matte dark gunmetal hoop cross-section
    hoop_prof = [
        (-0.025, -0.006),
        ( 0.026, -0.006),
        ( 0.034,  0.005),
        ( 0.030,  0.017),
        ( 0.017,  0.022),
        (-0.017,  0.022),
        (-0.029,  0.015),
        (-0.030,  0.004),
    ]
    _add_swept_profile(bm, hoop_pts, hoop_nrm, hoop_prof, mat_idx=0, cap_ends=True, uv_scale=1.2)

    # Crisp machined brushed-steel inner seal trim bead
    steel_bead_prof = [
        (-0.006, 0.020),
        ( 0.006, 0.020),
        ( 0.0045, 0.0245),
        (-0.0045, 0.0245),
    ]
    _add_swept_profile(bm, hoop_pts[4:-4], hoop_nrm[4:-4], steel_bead_prof, mat_idx=1, cap_ends=True, uv_scale=2.2)

    # Sculpted molded-plastic interior grab handle pockets on left & right hoop sides (Ref 1!)
    for sgn in (-1.0, 1.0):
        idx_g = 12 if sgn > 0 else (n_hoop - 12)
        p_g0 = hoop_pts[idx_g - 4] + hoop_nrm[idx_g - 4] * 0.022
        p_g1 = hoop_pts[idx_g + 4] + hoop_nrm[idx_g + 4] * 0.022
        mid_g = (p_g0 + p_g1) * 0.5 + hoop_nrm[idx_g] * 0.011
        _add_tube_curve(bm, p_g0, p_g0.lerp(mid_g, 0.6), p_g1.lerp(mid_g, 0.6), p_g1,
                        r_base=0.0070, steps=12, segs=12, mat_idx=4)
        for ep in (p_g0, p_g1):
            _add_cylinder(bm, ep - hoop_nrm[idx_g] * 0.007, ep + hoop_nrm[idx_g] * 0.005,
                          0.010, 0.0085, segs=12, mat_idx=1)

    # ------------------------------------------------------------------
    # 2. TWIN CONVERGING FORWARD A-PILLARS (Ref 1 & Ref 2!)
    #    Join overhead hoop cleanly at theta_r=47 deg (y=0.425) and converge smoothly
    #    forward-downward along glazing right behind the maroon dome console shoulders!
    #    Strictly |h_deg| >= 18.2 deg across entire vertical span (-7..+23 deg V)!
    # ------------------------------------------------------------------
    ap_prof = [
        (-0.017, -0.004),
        ( 0.017, -0.004),
        ( 0.021,  0.006),
        ( 0.014,  0.017),
        (-0.014,  0.017),
        (-0.021,  0.006),
    ]
    ap_inner_rib = [
        (-0.0045, 0.015),
        ( 0.0045, 0.015),
        ( 0.0035, 0.0195),
        (-0.0035, 0.0195),
    ]

    ap_pod_anchors = {}
    for sgn, tag in ((-1.0, "L"), (1.0, "R")):
        ap_pts = []
        ap_nrm = []
        n_ap = 28
        for i in range(n_ap + 1):
            t = i / float(n_ap)
            yy = 0.422 + t * (0.855 - 0.422)
            # Smooth convergence from theta_r=47.5 deg at overhead hoop down to 13 deg at dome shoulder!
            th_r = math.radians(47.5 - t * 34.5)
            theta = th_r if sgn > 0 else (math.pi - th_r)
            pt = _glazing_point(yy, theta)
            if pt.z > -0.112:
                min_x = yy * math.tan(math.radians(18.6)) + 0.022
                if abs(pt.x) < min_x:
                    pt.x = sgn * min_x
            ap_pts.append(pt)
            in_n = (Vector((0.0, yy - 0.14, -0.22)) - pt).normalized()
            ap_nrm.append(in_n)

        # Tuck final anchor smoothly downward behind dome console housing (zero exposed stub cap!)
        ap_pts.append(Vector((sgn * 0.258, 0.780, -0.215)))
        ap_nrm.append(Vector((-sgn * 0.65, -0.55, 0.52)).normalized())

        _add_swept_profile(bm, ap_pts, ap_nrm, ap_prof, mat_idx=0, cap_ends=True, uv_scale=1.4)
        _add_swept_profile(bm, ap_pts[1:-2], ap_nrm[1:-2], ap_inner_rib, mat_idx=1, cap_ends=True, uv_scale=2.4)

        for ri in (6, 11, 16, 21, 25):
            rp = ap_pts[ri] + ap_nrm[ri] * 0.0175
            _add_hex_screw(bm, rp, ap_nrm[ri], r=0.0022, h=0.0016, mat_idx=1)

        # Pod anchor right at i=4 (y ~ 0.484, x ~ +-0.312, z ~ +0.180 -- right ABOVE & OUTBOARD of pod!)
        ap_pod_anchors[tag] = (ap_pts[4], ap_nrm[4], ap_pts)

    # ------------------------------------------------------------------
    # 3. TWIN HANGING OVERHEAD CIRCULAR INSTRUMENT PODS (VW_OVERHEAD_L, VW_OVERHEAD_R)
    #    100% INSIDE canopy glazing, bolted underneath the forward A-pillars,
    #    100% UNOBSTRUCTED in 66 deg 16:9 POV at u_ndc = +-0.550, v_ndc = +0.490!
    # ------------------------------------------------------------------
    for sgn, tag in ((-1.0, "L"), (1.0, "R")):
        anchor_p, anchor_n, ap_pts = ap_pod_anchors[tag]
        # Exact interior position strictly INSIDE glazing & directly under A-pillar anchor_p!
        # Check at y=0.470: u_ndc = (0.298/0.470)/1.1545 = +-0.549, v_ndc = (0.150/0.470)/0.6494 = +0.491!
        pod_c = Vector((sgn * 0.298, 0.470, 0.150))
        pod_centers.append(pod_c.copy())

        # Aim circular gauge face squarely toward pilot eye (0, 0, 0)!
        p_n = (Vector((0.0, 0.0, 0.0)) - pod_c).normalized()  # faces pilot (p_n.y < 0!)
        p_r = Vector((0.0, 0.0, 1.0)).cross(-p_n).normalized()
        if p_r.x < 0:
            p_r = -p_r
        p_u = (-p_n).cross(p_r).normalized()
        if p_u.z < 0:
            p_u = -p_u

        r_scr = 0.0235
        r_out = 0.0305

        # Rear compact molded dark-ABS tapered pod shell (strictly inside canopy glazing!)
        _add_cylinder(bm, pod_c - p_n * 0.024, pod_c - p_n * 0.002,
                      r_out * 0.76, r_out, segs=36, bevel_caps=0.0035, mat_idx=4)
        _add_cylinder(bm, pod_c - p_n * 0.029, pod_c - p_n * 0.022,
                      r_out * 0.46, r_out * 0.56, segs=24, bevel_caps=0.0018, mat_idx=1)

        # Multi-stepped machined dark gunmetal anti-glare bezel hood (48 segs, Ref 1!)
        pod_bezel_prof = [
            (r_scr + 0.0005, -0.004),
            (r_out + 0.0015, -0.004),
            (r_out + 0.0015,  0.007),
            (r_out - 0.0015,  0.0135),
            (r_scr + 0.0018,  0.0140),
            (r_scr + 0.0005,  0.0045),
        ]
        _add_profiled_ring(bm, pod_c, p_r, p_u, p_n, pod_bezel_prof, segs=48, mat_idx=0)
        # Subtle thin brushed-steel inner retention accent wire (avoids bright white washout!)
        pod_stl_prof = [
            (r_scr + 0.0004, 0.0045),
            (r_scr + 0.0018, 0.0072),
            (r_scr + 0.0018, 0.0085),
            (r_scr + 0.0004, 0.0085),
        ]
        _add_profiled_ring(bm, pod_c, p_r, p_u, p_n, pod_stl_prof, segs=48, mat_idx=1)

        for ki in range(4):
            a = math.radians(45.0 + ki * 90.0)
            sp = pod_c + p_r * (math.cos(a) * (r_out - 0.0032)) + p_u * (math.sin(a) * (r_out - 0.0032)) + p_n * 0.0125
            _add_hex_screw(bm, sp, p_n, r=0.0013, h=0.0010, mat_idx=1)

        # Machined Slate/Steel Clamp Bracket & Twin Yoke Struts firmly hanging pod from A-pillar (Ref 2!)
        cl_p = anchor_p + anchor_n * 0.012
        _add_bevel_box_frame(bm, cl_p, p_r, p_u, -p_n, (0.0, 0.0, 0.0),
                             (0.040, 0.022, 0.018), bevel_w=0.0025, bevel_segs=2, mat_idx=0)
        for sx_y in (-0.013, 0.013):
            _add_cylinder(bm, cl_p + p_r * sx_y,
                          pod_c + p_r * sx_y - p_n * 0.010 + p_u * (r_out * 0.78),
                          0.0040, 0.0036, segs=12, mat_idx=1)
            _add_hex_screw(bm, cl_p + p_r * sx_y + anchor_n * 0.008, anchor_n, r=0.0018, h=0.0014, mat_idx=1)

        pod_hud_specs[f"VW_OVERHEAD_{tag}"] = ("disc", pod_c + p_n * 0.0052, p_r, p_u, p_n, r_scr * 1.98, r_scr * 1.98)

        # Braided Overhead Harness Cable routing cleanly from pod shell down along inner A-pillar into dash (Ref 2 & 3!)
        c_rad = 0.0052 if sgn < 0 else 0.0035
        c_p0 = pod_c - p_n * 0.020 + p_r * (-sgn * 0.010)
        c_p1 = ap_pts[10] + (Vector((0.0, 0.60, -0.22)) - ap_pts[10]).normalized() * 0.022
        c_p2 = ap_pts[19] + (Vector((0.0, 0.75, -0.22)) - ap_pts[19]).normalized() * 0.022
        c_p3 = Vector((sgn * 0.258, 0.755, -0.155))
        _add_tube_curve(bm, c_p0, c_p1, c_p2, c_p3, r_base=c_rad, r_amp=0.0008, ribs=28,
                        steps=28, segs=12, mat_idx=4)
        for t_cl in (0.35, 0.68):
            cp = _eval_bezier(c_p0, c_p1, c_p2, c_p3, t_cl)
            ct = _eval_bezier_tan(c_p0, c_p1, c_p2, c_p3, t_cl).normalized()
            _add_cylinder(bm, cp - ct * 0.005, cp + ct * 0.005, c_rad + 0.0024, c_rad + 0.0024,
                          segs=12, mat_idx=1)

    # ------------------------------------------------------------------
    # 4. TWIN DORSAL ROOF SPINE RAILS + REAR ARCH HOOP (Ref 1 Top Skylight!)
    #    (NO uncanonical floating front bow bar -- A-pillars tuck directly behind dome arch!)
    # ------------------------------------------------------------------
    spine_prof = [
        (-0.019, -0.005),
        ( 0.019, -0.005),
        ( 0.023,  0.006),
        ( 0.014,  0.017),
        (-0.014,  0.017),
        (-0.023,  0.006),
    ]
    for sgn in (-1.0, 1.0):
        sp_pts = []
        sp_nrm = []
        for i in range(20):
            t = i / 19.0
            yy = 0.440 - t * (0.440 - (-0.770))
            th_r = math.radians(52.0 + t * 6.0)
            theta = th_r if sgn > 0 else (math.pi - th_r)
            pt = _glazing_point(yy, theta)
            sp_pts.append(pt)
            in_n = (Vector((0.0, yy, -0.22)) - pt).normalized()
            sp_nrm.append(in_n)
        _add_swept_profile(bm, sp_pts, sp_nrm, spine_prof, mat_idx=0, cap_ends=True, uv_scale=1.2)

    # Rear Armored Canopy Arch Hoop behind pilot headrest (y = -0.765)
    rear_pts = []
    rear_nrm = []
    for i in range(37):
        theta = math.pi * (i / 36.0)
        pt = _glazing_point(-0.765, theta)
        rear_pts.append(pt)
        rear_nrm.append((Vector((0.0, -0.72, -0.22)) - pt).normalized())
    rear_prof = [
        (-0.023, -0.007), (0.023, -0.007), (0.027, 0.012),
        ( 0.017,  0.023), (-0.017, 0.023), (-0.027, 0.012),
    ]
    _add_swept_profile(bm, rear_pts, rear_nrm, rear_prof, mat_idx=0, cap_ends=True, uv_scale=1.2)

    _finish_bm(bm, obj, smooth=True)
    return obj, pod_hud_specs, pod_centers


# ==============================================================================
# 6. COMPACT COCKPIT TUB, LOW PANORAMIC SILLS, SIDE CONSOLES & SEAT (VWing_Cockpit_Tub)
#    Strict bounds: |x| <= 0.56, y in [-0.95..+0.92], side sills max Z <= -0.220 (y>-0.25, |x|>0.30)
# ==============================================================================

def _build_cockpit_tub(mats):
    # Slot indices:
    # 0=gunmetal, 1=steel, 2=slate_panel, 3=maroon, 4=molded_plastic, 5=seat_leather,
    # 6=rubber_grip, 7=harness_strap, 8=red_plastic, 9=led_amber, 10=led_red, 11=led_green, 12=led_cyan
    mat_list = [
        mats["gunmetal"], mats["steel"], mats["slate_panel"], mats["maroon"],
        mats["molded_plastic"], mats["seat_leather"], mats["rubber_grip"], mats["harness_strap"],
        mats["red_plastic"], mats["led_amber"], mats["led_red"], mats["led_green"], mats["led_cyan"],
    ]
    obj = _new_mesh_obj("VWing_Cockpit_Tub", mat_list)
    bm = bmesh.new()

    # ------------------------------------------------------------------
    # 1. DOUBLE-WALLED CONTOURED KUAT COCKPIT TUB SHELL + MAROON EXTERIOR SILL LIPS
    #    Side sills strictly z <= -0.232 for y > -0.25!
    # ------------------------------------------------------------------
    tub_stations = [
        # (y, half_width_in, z_top, z_floor)
        ( 0.870, 0.250, -0.236, -0.585),
        ( 0.720, 0.362, -0.236, -0.635),
        ( 0.520, 0.415, -0.236, -0.662),
        ( 0.280, 0.445, -0.236, -0.674),
        ( 0.000, 0.452, -0.236, -0.676),
        (-0.230, 0.444, -0.234, -0.670),
        (-0.440, 0.410, -0.155, -0.642),
        (-0.640, 0.358, -0.048, -0.596),
        (-0.780, 0.312,  0.016, -0.550),
    ]
    n_arc = 28
    wall_t = 0.024
    rings_in, rings_out = [], []
    for (yy, hw, zt, zf) in tub_stations:
        row_in, row_out = [], []
        for i in range(n_arc + 1):
            t = i / float(n_arc)
            ang = math.pi * (1.0 - t)  # pi (-X left sill) -> pi/2 (floor) -> 0 (+X right sill)
            px = -math.cos(ang) * hw
            pz = zt - math.sin(ang) * (zt - zf)
            if abs(px) < hw * 0.48 and pz < zf + 0.036:
                pz = zf
            p_in = Vector((px, yy, pz))
            row_in.append(bm.verts.new(p_in))
            out_dir = Vector((px, 0.0, (pz - zt) * 0.75))
            if out_dir.length < 1e-5:
                out_dir = Vector((0.0, 0.0, -1.0))
            out_dir.normalize()
            p_out = p_in + out_dir * wall_t
            if yy > -0.25:
                p_out.z = min(p_out.z, -0.230)
            row_out.append(bm.verts.new(p_out))
        rings_in.append(row_in)
        rings_out.append(row_out)

    tub_faces = []
    for si in range(len(tub_stations) - 1):
        rAi, rBi = rings_in[si], rings_in[si + 1]
        rAo, rBo = rings_out[si], rings_out[si + 1]
        for ci in range(n_arc):
            fi = bm.faces.new((rAi[ci], rBi[ci], rBi[ci + 1], rAi[ci + 1]))
            fo = bm.faces.new((rAo[ci + 1], rBo[ci + 1], rBo[ci], rAo[ci]))
            fi.material_index = 0
            fo.material_index = 0
            tub_faces.extend([fi, fo])
        for idx_e in (0, n_arc):
            fe = bm.faces.new((rAi[idx_e], rAo[idx_e], rBo[idx_e], rBi[idx_e]))
            fe.material_index = 0
            tub_faces.append(fe)

    for cap_r, rev in [(rings_in[0], False), (rings_out[0], True),
                       (rings_in[-1], True), (rings_out[-1], False)]:
        fc = bm.faces.new(list(reversed(cap_r)) if rev else cap_r)
        fc.material_index = 0
        tub_faces.append(fc)
    bmesh.ops.recalc_face_normals(bm, faces=tub_faces)
    _apply_box_uv(bm, scale=2.2, faces=tub_faces)

    # Exterior Republic Maroon-Crimson Sill Trim Lips along left & right cockpit sills (Ref 2!)
    for sgn in (-1.0, 1.0):
        lip_pts = [
            Vector((sgn * 0.365,  0.70, -0.242)),
            Vector((sgn * 0.425,  0.50, -0.240)),
            Vector((sgn * 0.460,  0.22, -0.240)),
            Vector((sgn * 0.466, -0.05, -0.240)),
            Vector((sgn * 0.456, -0.24, -0.238)),
            Vector((sgn * 0.422, -0.44, -0.160)),
            Vector((sgn * 0.368, -0.64, -0.054)),
        ]
        lip_nrm = [Vector((sgn * 0.45, 0.0, 0.89)).normalized() for _ in lip_pts]
        lip_prof = [
            (-0.016, -0.008), (0.018, -0.008), (0.020, 0.005),
            ( 0.010,  0.010), (-0.010, 0.010), (-0.018, 0.003),
        ]
        _add_swept_profile(bm, lip_pts, lip_nrm, lip_prof, mat_idx=3, cap_ends=True, uv_scale=2.2)

    # Contoured Internal Circumferential C-Channel Fuselage Ribs (hugging exact inner ovoid curve!)
    rib_faces = []
    for (ry, hw, zt, zf) in [(0.54, 0.402, -0.244, -0.654), (0.28, 0.436, -0.244, -0.670),
                             (0.00, 0.444, -0.244, -0.672), (-0.24, 0.434, -0.240, -0.666),
                             (-0.46, 0.398, -0.155, -0.638), (-0.64, 0.348, -0.052, -0.592)]:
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

    # Slotted metallic floor deck grating & brushed-steel heel rails
    for fi in range(9):
        fy = 0.50 - fi * 0.095
        gw = 0.30 if abs(fy) < 0.30 else 0.21
        fz = -0.658 if fy > -0.25 else -0.644
        _add_bevel_box_frame(bm, Vector((0.0, fy, fz)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (gw, 0.052, 0.013), bevel_w=0.002, bevel_segs=1, mat_idx=0)
    for sx in (-0.110, 0.110):
        _add_bevel_box_frame(bm, Vector((sx, 0.16, -0.648)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.015, 0.48, 0.010), bevel_w=0.0018, bevel_segs=1, mat_idx=1)

    # Twin sculpted brushed-steel rudder pedals in forward footwell
    for sx in (-0.160, 0.160):
        _add_cylinder(bm, Vector((sx, 0.72, -0.61)), Vector((sx, 0.62, -0.49)), 0.009, 0.009, segs=16, mat_idx=1)
        _add_bevel_box_frame(bm, Vector((sx, 0.61, -0.49)), Vector((1, 0, 0)),
                             Vector((0, 0.30, 0.95)).normalized(), Vector((0, 0.95, -0.30)).normalized(),
                             (0.0, 0.0, 0.0), (0.082, 0.016, 0.108), bevel_w=0.003, bevel_segs=1, mat_idx=1)
        for ri in range(4):
            _add_bevel_box_frame(bm, Vector((sx, 0.60, -0.525 + ri * 0.022)), Vector((1, 0, 0)),
                                 Vector((0, 0.30, 0.95)).normalized(), Vector((0, 0.95, -0.30)).normalized(),
                                 (0.0, 0.0, 0.0), (0.068, 0.008, 0.008), bevel_w=0.001, bevel_segs=1, mat_idx=6)

    # ------------------------------------------------------------------
    # 2. COMPACT ANGLED PORT & STARBOARD SIDE AVIONICS CONSOLES (strictly z <= -0.232!)
    #    + Ref 1 Iconic Recessed Sill Switch Pockets + VW_SIDE_CONSOLES HUD Strips!
    # ------------------------------------------------------------------
    side_strip_specs = []
    for sgn, tag in ((-1.0, "L"), (1.0, "R")):
        sc_orig = Vector((sgn * 0.348, 0.14, -0.340))
        sc_r = Vector((0.0, -sgn, 0.0))
        sc_n = Vector((-sgn * 0.44, 0.0, 0.90)).normalized()
        sc_u = sc_n.cross(sc_r).normalized()
        if sc_u.x * sgn < 0:
            sc_u = -sc_u
        sc_f = -sc_n

        # Main beveled gunmetal side console body
        _add_bevel_box_frame(bm, sc_orig, sc_r, sc_u, sc_f, (0.0, 0.036, 0.0),
                             (0.72, 0.072, 0.136), bevel_w=0.006, bevel_segs=2, mat_idx=0)

        # Iconic Ref 1 Recessed Sill Switch Pocket Strip visible in lower-left & lower-right of POV!
        # Angled smoothly inward along inner upper sill shoulder (y in [0.30..0.60], strictly z <= -0.240!)
        sill_c = Vector((sgn * 0.342, 0.465, -0.300))
        sl_n = Vector((-sgn * 0.56, -0.36, 0.74)).normalized()
        sl_r = Vector((0.36, -0.56, 0.0)).normalized() if sgn > 0 else Vector((0.36, 0.56, 0.0)).normalized()
        sl_u = sl_n.cross(sl_r).normalized()
        if sl_u.z < 0:
            sl_u = -sl_u
            sl_r = -sl_r
        _add_bevel_box_frame(bm, sill_c, sl_r, sl_u, -sl_n, (0.0, 0.010, 0.0),
                             (0.185, 0.022, 0.056), bevel_w=0.003, bevel_segs=2, mat_idx=0)
        # 5 Recessed dark ABS sill switch pockets (exact Ref 1 lower-left & lower-right sill!)
        for bi in range(5):
            bx = -0.068 + bi * 0.034
            _add_bevel_box_frame(bm, sill_c + sl_n * 0.002, sl_r, sl_u, -sl_n, (bx, 0.0, 0.012),
                                 (0.024, 0.008, 0.020), bevel_w=0.0014, bevel_segs=1, mat_idx=4)
            if bi in (1, 3):
                _add_bevel_box_frame(bm, sill_c + sl_n * 0.007, sl_r, sl_u, -sl_n, (bx, 0.0, 0.012),
                                     (0.011, 0.003, 0.006), bevel_w=0.0004, bevel_segs=1, mat_idx=(9 if sgn < 0 else 11))

        # Angled Side-Console Tactical HUD Strip right below the sill pockets (VW_SIDE_CONSOLES, normal.y < 0!)
        st_c = sill_c - sl_u * 0.015 + sl_n * 0.003
        _add_bevel_box_frame(bm, st_c, sl_r, sl_u, -sl_n, (0.0, 0.005, 0.0),
                             (0.168, 0.010, 0.032), bevel_w=0.0018, bevel_segs=1, mat_idx=4)
        side_strip_specs.append((f"VW_SIDE_CONSOLES_{tag}",
                                 st_c + sl_n * 0.0025, sl_r, sl_u, sl_n, 0.156, 0.024))

        # Mid & aft molded aerospace ABS keypad banks, knurled rotary dials & guarded toggles
        for pi, py_off in enumerate([-0.22, -0.01, 0.19]):
            _add_bevel_box_frame(bm, sc_orig, sc_r, sc_u, sc_f, (py_off, -0.004, 0.0),
                                 (0.168, 0.008, 0.110), bevel_w=0.002, bevel_segs=1, mat_idx=4)
            for ri in range(2):
                for ci in range(4):
                    kx = py_off - 0.048 + ci * 0.032
                    kz = -0.024 + ri * 0.028
                    _add_bevel_box_frame(bm, sc_orig, sc_r, sc_u, sc_f, (kx, -0.011, kz),
                                         (0.018, 0.009, 0.016), bevel_w=0.0014, bevel_segs=1, mat_idx=4)
                    if (ri + ci + pi) % 2 == 0:
                        lm = [9, 10, 11, 12][(ci + pi) % 4]
                        _add_bevel_box_frame(bm, sc_orig, sc_r, sc_u, sc_f, (kx, -0.016, kz),
                                             (0.010, 0.002, 0.005), bevel_w=0.0, bevel_segs=1, mat_idx=lm)

            dp = sc_orig + sc_r * (py_off + 0.058) + sc_u * 0.036 + sc_n * 0.008
            _add_knurled_dial(bm, dp, sc_n, r=0.009, h=0.014, flutes=12, mat_metal=1, mat_cap=4)
            _add_guarded_toggle(bm, sc_orig, sc_r, sc_u, sc_f, py_off - 0.056, -0.009, 0.036,
                                tilt_up=(pi % 2 == 0), mat_metal=1, mat_guard=4)

        # Port side: Kuat Sliding Ion-Drive Throttle Quadrant (strictly z <= -0.255!)
        if sgn < 0:
            tq_c = Vector((-0.348, 0.24, -0.322))
            _add_bevel_box_frame(bm, tq_c, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                                 (0.0, 0.0, 0.0), (0.068, 0.165, 0.030), bevel_w=0.003, bevel_segs=2, mat_idx=0)
            for di in range(7):
                _add_bevel_box_frame(bm, tq_c + Vector((-0.022, -0.060 + di * 0.020, 0.017)),
                                     Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                                     (0.0, 0.0, 0.0), (0.012, 0.008, 0.008), bevel_w=0.001, bevel_segs=1, mat_idx=1)
            _add_cylinder(bm, tq_c + Vector((0.0, 0.010, 0.010)), tq_c + Vector((0.012, 0.035, 0.052)),
                          0.008, 0.007, segs=16, mat_idx=1)
            _add_cylinder(bm, tq_c + Vector((-0.026, 0.035, 0.052)), tq_c + Vector((0.050, 0.035, 0.052)),
                          0.0135, 0.0125, segs=24, mat_idx=6)
            _add_cylinder(bm, tq_c + Vector((0.052, 0.035, 0.052)), tq_c + Vector((0.060, 0.035, 0.052)),
                          0.0052, 0.0044, segs=14, mat_idx=8)
        else:
            # Starboard side: Vertical Radiator S-Foil Wing-Fold Actuator Lever + Master Arm Guarded Toggles
            wf_c = Vector((0.348, 0.24, -0.322))
            _add_bevel_box_frame(bm, wf_c, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                                 (0.0, 0.0, 0.0), (0.068, 0.165, 0.030), bevel_w=0.003, bevel_segs=2, mat_idx=0)
            _add_cylinder(bm, wf_c + Vector((0.0, -0.010, 0.012)), wf_c + Vector((-0.014, -0.022, 0.050)),
                          0.007, 0.006, segs=16, mat_idx=1)
            _add_cylinder(bm, wf_c + Vector((-0.032, -0.022, 0.050)), wf_c + Vector((0.008, -0.022, 0.050)),
                          0.011, 0.011, segs=20, mat_idx=8)
            for gi in range(3):
                _add_guarded_toggle(bm, wf_c, Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, -1)),
                                    0.0, 0.016 + gi * 0.022, 0.018, tilt_up=(gi != 1), mat_metal=1, mat_guard=8)

        # Corrugated breathing/avionics conduits tucked strictly INSIDE curved inner tub walls
        _add_tube_curve(bm,
                        Vector((sgn * 0.285, -0.52, -0.42)),
                        Vector((sgn * 0.352, -0.18, -0.45)),
                        Vector((sgn * 0.342,  0.22, -0.45)),
                        Vector((sgn * 0.265,  0.54, -0.41)),
                        r_base=0.011, r_amp=0.0016, ribs=22, steps=22, segs=12, mat_idx=6)
        _add_tube_curve(bm,
                        Vector((sgn * 0.275, -0.50, -0.46)),
                        Vector((sgn * 0.338, -0.16, -0.49)),
                        Vector((sgn * 0.328,  0.22, -0.48)),
                        Vector((sgn * 0.250,  0.52, -0.45)),
                        r_base=0.0068, steps=16, segs=10, mat_idx=1)

    # ------------------------------------------------------------------
    # 3. SCULPTED REPUBLIC DARK-SLATE/CHARCOAL ARMORED PILOT SEAT
    #    WITH PEBBLED LEATHER CUSHIONS, HARNESS STRAPS & STEEL BUCKLES
    # ------------------------------------------------------------------
    seat_tilt = math.radians(16.0)
    s_up = Vector((0.0, -math.sin(seat_tilt), math.cos(seat_tilt))).normalized()
    s_fwd = Vector((0.0, math.cos(seat_tilt), math.sin(seat_tilt))).normalized()
    s_r = Vector((1.0, 0.0, 0.0))

    # Gunmetal seat pedestal & brushed-steel twin ejection rails
    _add_bevel_box_frame(bm, Vector((0.0, -0.34, -0.575)), s_r, Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (0.31, 0.32, 0.115), bevel_w=0.008, bevel_segs=2, mat_idx=0)
    for sx in (-0.132, 0.132):
        _add_cylinder(bm, Vector((sx, -0.52, -0.56)), Vector((sx, -0.63, 0.10)), 0.013, 0.013, segs=18, mat_idx=1)

    # Sculpted Dark-Slate/Gunmetal Armored Bucket Shell
    bk_c = Vector((0.0, -0.46, -0.22))
    pts_shell = [
        (-0.215, -0.30), ( 0.215, -0.30),
        ( 0.235,  0.04), ( 0.188,  0.22),
        ( 0.128,  0.34), (-0.128,  0.34),
        (-0.188,  0.22), (-0.235,  0.04),
    ]
    _add_extruded_poly(bm, bk_c, s_r, s_up, s_fwd, pts_shell, -0.056, 0.010,
                       bevel_w=0.012, bevel_segs=2, mat_idx=2, uv_scale=2.2)

    # Armored shoulder/lumbar & thigh side bolsters (dark slate armor + dark charcoal leather!)
    for sgn in (-1.0, 1.0):
        b_rot = Matrix.Rotation(math.radians(sgn * 24.0), 3, s_up)
        br_r = (b_rot @ s_r).normalized()
        br_f = (b_rot @ s_fwd).normalized()
        _add_bevel_box_frame(bm, bk_c + s_r * (sgn * 0.218) + s_fwd * 0.048 + s_up * (-0.04),
                             br_r, s_up, br_f, (0.0, 0.0, 0.0),
                             (0.048, 0.115, 0.42), bevel_w=0.010, bevel_segs=2, mat_idx=0)
        _add_bevel_box_frame(bm, bk_c + s_r * (sgn * 0.188) + s_fwd * 0.052 + s_up * (-0.04),
                             br_r, s_up, br_f, (0.0, 0.0, 0.0),
                             (0.026, 0.088, 0.36), bevel_w=0.008, bevel_segs=2, mat_idx=5)
        _add_bevel_box_frame(bm, Vector((sgn * 0.215, -0.24, -0.475)),
                             s_r, Vector((0, 0, 1)), Vector((0, 1, 0)), (0.0, 0.0, 0.0),
                             (0.052, 0.38, 0.115), bevel_w=0.010, bevel_segs=2, mat_idx=0)
        _add_bevel_box_frame(bm, Vector((sgn * 0.185, -0.24, -0.465)),
                             s_r, Vector((0, 0, 1)), Vector((0, 1, 0)), (0.0, 0.0, 0.0),
                             (0.026, 0.34, 0.085), bevel_w=0.008, bevel_segs=2, mat_idx=5)

    # 5 Ribbed Pebbled Dark-Charcoal Leather Backrest Cushions
    for ri in range(5):
        rz = -0.22 + ri * 0.095
        rw = 0.34 - (0.04 if ri == 4 else 0.0)
        _add_bevel_box_frame(bm, bk_c + s_up * rz + s_fwd * 0.024, s_r, s_up, s_fwd,
                             (0.0, 0.0, 0.0), (rw, 0.042, 0.082), bevel_w=0.011, bevel_segs=2, mat_idx=5)

    # Contoured Armored Headrest Box (maroon accent trim cap + pebbled leather headrest cushion!)
    hr_c = bk_c + s_up * 0.315 + s_fwd * 0.018
    _add_bevel_box_frame(bm, hr_c, s_r, s_up, s_fwd, (0.0, -0.020, 0.0),
                         (0.245, 0.072, 0.145), bevel_w=0.014, bevel_segs=2, mat_idx=0)
    _add_bevel_box_frame(bm, hr_c, s_r, s_up, s_fwd, (0.0, -0.020, 0.072),
                         (0.210, 0.052, 0.018), bevel_w=0.005, bevel_segs=2, mat_idx=3)
    _add_bevel_box_frame(bm, hr_c, s_r, s_up, s_fwd, (0.0, 0.026, 0.0),
                         (0.205, 0.042, 0.118), bevel_w=0.012, bevel_segs=2, mat_idx=5)

    # 3 Ribbed Leather Seat Pan Cushions
    for pi in range(3):
        py = -0.37 + pi * 0.125
        _add_bevel_box_frame(bm, Vector((0.0, py, -0.505)), s_r, Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.35, 0.112, 0.056), bevel_w=0.012, bevel_segs=2, mat_idx=5)

    # Dual Shoulder Harness Straps + Machined Brushed-Steel Buckles & Quick-Release Latch
    for sgn in (-1.0, 1.0):
        sx = sgn * 0.078
        slot_p = bk_c + s_r * sx + s_up * 0.235 + s_fwd * 0.036
        _add_bevel_box_frame(bm, slot_p, s_r, s_up, s_fwd, (0.0, 0.0, 0.0),
                             (0.052, 0.016, 0.024), bevel_w=0.002, bevel_segs=1, mat_idx=1)
        _add_bevel_box_frame(bm, bk_c + s_r * sx + s_up * 0.005 + s_fwd * 0.048, s_r, s_up, s_fwd,
                             (0.0, 0.0, 0.0), (0.042, 0.010, 0.455), bevel_w=0.002, bevel_segs=1, mat_idx=7)
        _add_bevel_box_frame(bm, Vector((sx * 0.92, -0.27, -0.472)), s_r, Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.042, 0.20, 0.010), bevel_w=0.002, bevel_segs=1, mat_idx=7)
        _add_bevel_box_frame(bm, bk_c + s_r * sx + s_up * 0.065 + s_fwd * 0.055, s_r, s_up, s_fwd,
                             (0.0, 0.0, 0.0), (0.048, 0.012, 0.034), bevel_w=0.0025, bevel_segs=1, mat_idx=1)
        _add_bevel_box_frame(bm, bk_c + s_r * sx + s_up * 0.065 + s_fwd * 0.061, s_r, s_up, s_fwd,
                             (0.0, 0.0, 0.0), (0.030, 0.006, 0.012), bevel_w=0.001, bevel_segs=1, mat_idx=4)

    latch_c = Vector((0.0, -0.29, -0.460))
    _add_cylinder(bm, latch_c - Vector((0, 0, 0.008)), latch_c + Vector((0, 0, 0.012)), 0.032, 0.028, segs=24, mat_idx=1)
    _add_cylinder(bm, latch_c + Vector((0, 0, 0.010)), latch_c + Vector((0, 0, 0.016)), 0.018, 0.016, segs=20, mat_idx=4)

    # Rear Bulkhead Life-Support Canisters & Corrugated Breathing Hoses
    for sgn in (-1.0, 1.0):
        _add_cylinder(bm, Vector((sgn * 0.248, -0.66, -0.44)), Vector((sgn * 0.248, -0.68, -0.14)),
                      0.042, 0.042, segs=24, bevel_caps=0.008, mat_idx=0)
        for cz in (-0.36, -0.22):
            _add_cylinder(bm, Vector((sgn * 0.248, -0.67, cz - 0.009)), Vector((sgn * 0.248, -0.67, cz + 0.009)),
                          0.046, 0.046, segs=24, bevel_caps=0.002, mat_idx=1)
        _add_tube_curve(bm,
                        Vector((sgn * 0.248, -0.66, -0.15)),
                        Vector((sgn * 0.345, -0.60, -0.18)),
                        Vector((sgn * 0.375, -0.44, -0.26)),
                        Vector((sgn * 0.350, -0.24, -0.32)),
                        r_base=0.0135, r_amp=0.0024, ribs=22, steps=26, segs=14, mat_idx=6)

    _finish_bm(bm, obj, smooth=True)
    return obj, side_strip_specs


# ==============================================================================
# 7. SMOOTH CONTINUOUS CURVED DOME GLAZING (VWing_Canopy_Glass)
#    ONLY mesh & material allowed to contain "glass", "canopy", or "window"!
# ==============================================================================

def _build_canopy_glass(mats):
    obj = _new_mesh_obj("VWing_Canopy_Glass", [mats["glass"]])
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    y_vals = [
        0.875, 0.840, 0.790, 0.720, 0.640, 0.550, 0.450, 0.340,
        0.220, 0.100, -0.020, -0.140, -0.260, -0.380, -0.500, -0.620, -0.710, -0.770,
    ]
    n_arc = 40
    rings = []
    for yy in y_vals:
        row = []
        for i in range(n_arc + 1):
            theta = math.pi * (1.0 - i / float(n_arc))  # left sill -> crown -> right sill
            row.append(bm.verts.new(_glazing_point(yy, theta)))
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
# 8. NATIVE DIEGETIC HUD MESH (VWing_Console_HUD -> VWing_cockpit-HUD)
# ==============================================================================

def _build_hud_mesh(mats, hud_specs):
    obj = _new_mesh_obj("VWing_Console_HUD", [mats["hud"]])
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    for key, spec in hud_specs.items():
        if key.startswith("VW_FLANK_PIPS"):
            atlas_key = "VW_FLANK_PIPS"
        elif key.startswith("VW_SIDE_CONSOLES"):
            atlas_key = "VW_SIDE_CONSOLES"
        else:
            atlas_key = key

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

        elif kind == "poly":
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

    w = bpy.data.worlds.new("VWingStudioWorld")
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
    ramp.color_ramp.elements[0].color = (0.025, 0.035, 0.065, 1.0)
    ramp.color_ramp.elements[1].position = 0.46
    ramp.color_ramp.elements[1].color = (0.12, 0.18, 0.30, 1.0)
    e_top = ramp.color_ramp.elements.new(0.86)
    e_top.color = (0.04, 0.08, 0.18, 1.0)
    map_r = w_nt.nodes.new("ShaderNodeMapRange")
    map_r.inputs["From Min"].default_value = -0.3
    map_r.inputs["From Max"].default_value = 0.8
    bg.inputs["Strength"].default_value = 0.70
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

    add_light("KeySun", "SUN", (2.0, 2.5, 2.8), (38.0, 18.0, -132.0), 3.4, (1.0, 0.96, 0.90))
    add_light("SpecRimL", "AREA", (-0.88, 0.35, 0.56), (52.0, 0.0, -68.0), 26.0, (0.90, 0.96, 1.0), 0.72)
    add_light("SpecRimR", "AREA", ( 0.88, 0.35, 0.56), (52.0, 0.0,  68.0), 24.0, (1.0, 0.92, 0.82), 0.72)
    add_light("WarmConsoleBounce", "POINT", (0.0, 0.48, -0.20), (0, 0, 0), 4.5, (1.0, 0.76, 0.34))
    add_light("DashFill", "AREA", (0.0, -0.35, 0.26), (92.0, 0.0, 0.0), 6.5, (0.86, 0.92, 1.0), 0.55)
    add_light("TopDownFill", "AREA", (0.22, -0.18, 1.28), (14.0, 16.0, 0.0), 38.0, (0.98, 0.96, 0.94), 0.95)

    cam_d = bpy.data.cameras.new("StudioCam")
    cam_d.clip_start = 0.02
    cam_o = bpy.data.objects.new("StudioCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o

    glass_obj = bpy.data.objects.get("VWing_Canopy_Glass")
    frame_obj = bpy.data.objects.get("VWing_Overhead_Frame")
    font_lbl = _load_pil_font(14)
    font_sm = _load_pil_font(11)

    views = [
        ("1. PILOT EYE POV (0,0,0) 66 FOV + COMBAT WINDOW",        (0.0, 0.0, 0.0),       (0.0, 1.0, 0.0),        66.0, True,  True,  True),
        ("2. ARCHED DOME CONSOLE & OCTAGONAL MFD CLOSE-UP",        (0.0, 0.15, -0.08),    (0.0, 0.68, -0.25),     48.0, False, True,  False),
        ("3. OVERHEAD HOOP, TWIN A-PILLARS & HANGING GAUGE PODS",  (0.0, -0.06, -0.02),   (0.0, 0.56,  0.17),     62.0, True,  True,  False),
        ("4. SPECULAR PBR: BRUSHED STEEL / MAROON / ABS PLASTIC",  (-0.20, 0.34, -0.10),  (0.08, 0.68, -0.23),    38.0, False, True,  False),
        ("5. TOP-DOWN OPEN TUB, TWIN GRIPS & SCULPTED SEAT",       (0.0, 0.04, 1.72),     (0.0, -0.02, -0.35),    58.0, False, False, False),
        ("6. SIDE QUARTER CUTAWAY SILHOUETTE (HOOP + TUB + SEAT)", (1.64, -0.06, 0.24),   (0.0, 0.04, -0.16),     46.0, True,  True,  False),
    ]

    panel_w, panel_h = 800, 450
    imgs = []
    for idx, (title, loc, tgt, fov_v, show_glass, show_frame, draw_ret) in enumerate(views):
        if glass_obj is not None:
            glass_obj.hide_render = not show_glass
        if frame_obj is not None:
            frame_obj.hide_render = not show_frame
        _point_camera(cam_o, loc, tgt, fov_v)
        tmp_p = os.path.join(TEX_DIR, f"vw_panel_{idx + 1}.png")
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
    if frame_obj is not None:
        frame_obj.hide_render = False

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
            overlap = (ax0 < bx1 and ax1 > bx0 and ay0 < by1 and ay1 > by0)
            assert not overlap, f"HUD_RECTS overlap: {keys[i]} vs {keys[j]}"


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _audit_hud_rects_no_overlap()

    print("[VWING v0.25.4 XHigh] Synthesizing 2K/1K/512 PBR textures & materials...")
    mats = _build_all_materials()

    print("[VWING v0.25.4 XHigh] Sculpting film-reference Alpha-3 Nimbus V-Wing cockpit...")
    dome_obj, hud_specs = _build_dome_console(mats)
    frame_obj, pod_hud_specs, pod_centers = _build_overhead_frame(mats)
    hud_specs.update(pod_hud_specs)
    tub_obj, side_strip_specs = _build_cockpit_tub(mats)
    for sname, sctr, sr, su, sn, sw, sh in side_strip_specs:
        hud_specs[sname] = ("quad", sctr, sr, su, sn, sw, sh)
    glass_obj = _build_canopy_glass(mats)
    hud_obj = _build_hud_mesh(mats, hud_specs)

    export_objs = [dome_obj, frame_obj, tub_obj, glass_obj, hud_obj]

    tot_tris = 0
    bb_min = Vector((1e9, 1e9, 1e9))
    bb_max = Vector((-1e9, -1e9, -1e9))
    for obj in export_objs:
        nlow = obj.name.lower()
        if obj.name != "VWing_Canopy_Glass":
            assert not any(k in nlow for k in ("glass", "canopy", "window")), f"Forbidden glass name: {obj.name}"
        if obj.name != "VWing_Console_HUD":
            assert "hud" not in nlow, f"Forbidden hud name: {obj.name}"
        for mat in obj.data.materials:
            mlow = mat.name.lower()
            if mat.name != "VWing_Canopy_Glass":
                assert not any(k in mlow for k in ("glass", "canopy", "window")), f"Forbidden glass mat: {mat.name}"
            if mat.name != "VWing_cockpit-HUD":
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
    assert 40000 <= tot_tris <= 55000, f"Triangle count out of 40k-55k target: {tot_tris}"
    print(f"[AUDIT] BBox Blender: min=({bb_min.x:.3f}, {bb_min.y:.3f}, {bb_min.z:.3f}) "
          f"max=({bb_max.x:.3f}, {bb_max.y:.3f}, {bb_max.z:.3f})")
    print(f"[AUDIT] HUD faces_toward_pilot={neg_y}/{len(hud_obj.data.polygons)}")
    assert neg_y == len(hud_obj.data.polygons), "HUD face not facing pilot!"

    opaque_objs = [o for o in export_objs if o.name != "VWing_Canopy_Glass"]
    viols = _audit_clear_combat_window(opaque_objs)
    print(f"[AUDIT] Clear Combat Window (+-17H x [-7..+23V]) violations: {len(viols)}")
    for v_info in viols:
        print("  VIOLATION:", v_info)
    assert len(viols) == 0, f"Combat window obstructed! {viols[:6]}"

    # Audit compact tub bounds & panoramic side sills (|x| <= 0.56, y in [-0.95..+0.92], sills <= -0.220)
    assert abs(bb_min.x) <= 0.560 and abs(bb_max.x) <= 0.560, f"X bounds exceeded: {bb_min.x}..{bb_max.x}"
    assert bb_min.y >= -0.950 and bb_max.y <= 0.920, f"Y bounds exceeded: {bb_min.y}..{bb_max.y}"
    sill_max_z = -999.0
    for obj in (dome_obj, tub_obj):
        mw = obj.matrix_world
        for v in obj.data.vertices:
            p = mw @ v.co
            if p.y > -0.25 and abs(p.x) > 0.30:
                sill_max_z = max(sill_max_z, p.z)
    print(f"[AUDIT] Side sill max Z (y>-0.25, |x|>0.30): {sill_max_z:.4f} (limit <= -0.2200)")
    assert sill_max_z <= -0.220, f"Side sill too high! {sill_max_z}"

    # Audit twin overhead gauge pod framing in 66 deg 16:9 POV (target u_ndc ~ +-0.52..0.64, v_ndc ~ +0.44..0.56)
    for pi, pc in enumerate(pod_centers):
        pu, pv = _proj_66_16x9(pc)
        ph = math.degrees(math.atan2(pc.x, pc.y))
        print(f"[AUDIT] Overhead Pod {pi} NDC: u={pu:+.3f}, v={pv:+.3f} (h_deg={ph:+.1f})")
        assert 0.50 <= abs(pu) <= 0.66 and 0.42 <= pv <= 0.58, f"Overhead pod {pi} out of target framing!"

    print("[AUDIT] HUD_RECTS (512x512 non-overlapping):")
    for k, rect in HUD_RECTS.items():
        print(f"  {k:18s}: {rect}")

    for skey in ("VW_CENTER_MAIN", "VW_LEFT_RADAR", "VW_LEFT_AUX", "VW_RIGHT_GYRO",
                 "VW_FLANK_PIPS_L", "VW_FLANK_PIPS_R", "VW_OVERHEAD_L", "VW_OVERHEAD_R"):
        spec = hud_specs[skey]
        kind = spec[0]
        pts = []
        if kind == "disc":
            _, ctr, r_v, u_v, _, w, h = spec
            for a_d in range(0, 360, 45):
                ar = math.radians(a_d)
                pts.append(ctr + r_v * (math.cos(ar) * w * 0.5) + u_v * (math.sin(ar) * h * 0.5))
        elif kind == "poly":
            _, ctr, r_v, u_v, _, pts_2d = spec
            pts = [ctr + r_v * x + u_v * z for (x, z) in pts_2d]
        else:
            _, ctr, r_v, u_v, _, w, h = spec
            for sx in (-0.5, 0.5):
                for sz in (-0.5, 0.5):
                    pts.append(ctr + r_v * (sx * w) + u_v * (sz * h))
        us = [_proj_66_16x9(p)[0] for p in pts]
        vs = [_proj_66_16x9(p)[1] for p in pts]
        print(f"  Framing {skey:18s}: u=[{min(us):+.3f}, {max(us):+.3f}] v=[{min(vs):+.3f}, {max(vs):+.3f}]")
        assert min(vs) > -0.97 and max(vs) < 0.97, f"{skey} cropped vertically! v=[{min(vs)}, {max(vs)}]"

    bpy.ops.object.select_all(action="DESELECT")
    for obj in export_objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = dome_obj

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
