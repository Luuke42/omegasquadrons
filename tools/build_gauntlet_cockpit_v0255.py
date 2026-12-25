# ==============================================================================
# Omega Squadrons v0.25.5 - Film-Reference XHigh AAA Mandalorian Gauntlet Cockpit
# MandalMotors Kom'rk-class Fighter/Transport (Bo-Katan Kryze's Gauntlet, Mando S3)
#
# Built for Blender 5.3.1 -> Packed GLB for Godot 4 (assets/fotg/cockpits/gauntlet.glb)
# Strictly 7-bit ASCII. Zero primitive placeholders. >=24 segs on circular parts.
# ==============================================================================

import os
import math
import tempfile
import bpy
import bmesh
from mathutils import Vector, Matrix
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

OUT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\cockpits\gauntlet.glb"
OUT_STUDIO = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0255_gauntlet_cockpit_studio.png"
)

TEX_DIR = os.path.join(tempfile.gettempdir(), "gauntlet_cockpit_v0255_tex")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(os.path.dirname(OUT_STUDIO), exist_ok=True)

# Exact 512x512 non-overlapping pixel rect dictionary for Gauntlet_cockpit-HUD.
# Every 3D HUD quad matches the exact aspect ratio of its pixel rect (<0.5% error).
HUD_RECTS = {
    "GNT_CENTER_MAIN": (22,  6,   490, 162),  # 468 x 156 (3.000:1)
    "GNT_SIDE_L":      (12,  170, 236, 338),  # 224 x 168 (1.333:1)
    "GNT_SIDE_R":      (276, 170, 500, 338),  # 224 x 168 (1.333:1)
    "GNT_WING_L":      (12,  346, 138, 418),  # 126 x 72  (1.750:1)
    "GNT_WING_R":      (148, 346, 274, 418),  # 126 x 72  (1.750:1)
    "GNT_LOWER_L":     (284, 346, 500, 418),  # 216 x 72  (3.000:1)
    "GNT_LOWER_R":     (12,  426, 228, 498),  # 216 x 72  (3.000:1)
    "GNT_OVERHEAD":    (238, 444, 502, 480),  # 264 x 36  (7.333:1)
}


# ==============================================================================
# 1. PROCEDURAL 2K / 1K PHYSICALLY-BASED TEXTURE SYNTHESIS (NumPy + PIL)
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


def _height_to_normal(height_f32, strength=2.8):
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
    rgb = np.stack([
        np.clip((nx * 0.5 + 0.5) * 255.0, 0, 255),
        np.clip((ny * 0.5 + 0.5) * 255.0, 0, 255),
        np.clip((nz * 0.5 + 0.5) * 255.0, 0, 255),
    ], axis=-1).astype(np.uint8)
    return rgb


def _save_tex(arr_u8, filename, is_png=False, quality=88):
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


def _gen_dark_alloy_2k():
    # 2048x2048 Anodized Dark Mandalorian Gunmetal-Slate Armor Alloy
    # metallic = 0.58..0.72 jumping to 0.94 on chipped edges & countersunk bolts
    # satin roughness = 0.24..0.40, oil-grime panel seams = 0.64
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=101)
    n2 = _fbm_noise(S, S, 4, seed=113)
    n3 = _fbm_noise(S, S, 4, seed=127)

    rng = np.random.default_rng(131)
    brush_raw = rng.normal(0.0, 1.0, (512, 32)).astype(np.float32)
    brush = np.asarray(
        Image.fromarray(np.clip(brush_raw * 26 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5

    panel_im = Image.new("L", (S, S), 218)
    edge_im = Image.new("L", (S, S), 0)
    bolt_im = Image.new("L", (S, S), 128)
    crev_im = Image.new("L", (S, S), 0)
    pd = ImageDraw.Draw(panel_im)
    ed = ImageDraw.Draw(edge_im)
    bd = ImageDraw.Draw(bolt_im)
    cd = ImageDraw.Draw(crev_im)

    step = 512
    for x in range(0, S, step):
        pd.line([(x, 0), (x, S)], fill=32, width=6)
        cd.line([(x, 0), (x, S)], fill=236, width=10)
        ed.line([(x + 6, 0), (x + 6, S)], fill=214, width=4)
        ed.line([(x - 6, 0), (x - 6, S)], fill=186, width=4)
    for y in range(0, S, step):
        pd.line([(0, y), (S, y)], fill=32, width=6)
        cd.line([(0, y), (S, y)], fill=236, width=10)
        ed.line([(0, y + 6), (S, y + 6)], fill=210, width=4)
        ed.line([(0, y - 6), (S, y - 6)], fill=182, width=4)

    # Mandalorian angular beveled inspection hatches & slotted armor recesses
    for gy in range(0, S, 512):
        for gx in range(0, S, 512):
            poly = [
                (gx + 54, gy + 44), (gx + 458, gy + 44),
                (gx + 474, gy + 60), (gx + 474, gy + 236),
                (gx + 458, gy + 252), (gx + 54, gy + 252),
                (gx + 38, gy + 236), (gx + 38, gy + 60),
            ]
            pd.polygon(poly, outline=50, width=4)
            cd.polygon(poly, outline=186, width=6)
            ed.polygon([(px + 2, py + 2) for px, py in poly], outline=176, width=3)

            # Subtle recessed Mandalorian armor vent grooves
            for si in range(3):
                sy = gy + 312 + si * 34
                pd.rectangle([gx + 68, sy, gx + 236, sy + 12], fill=48)
                cd.rectangle([gx + 66, sy - 2, gx + 238, sy + 14], fill=212)

            # Countersunk hex fasteners at corners
            for rx, ry in [
                (gx + 24, gy + 24), (gx + 488, gy + 24),
                (gx + 24, gy + 488), (gx + 488, gy + 488),
                (gx + 256, gy + 24), (gx + 256, gy + 488),
                (gx + 24, gy + 256), (gx + 488, gy + 256),
            ]:
                bd.ellipse([rx - 5, ry - 5, rx + 5, ry + 5], fill=40)
                bd.regular_polygon((rx, ry, 3), n_sides=6, fill=222)
                cd.ellipse([rx - 6, ry - 6, rx + 6, ry + 6], outline=152, width=2)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.5)), dtype=np.float32) / 255.0
    bolt = np.asarray(bolt_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    crev = np.asarray(crev_im.filter(ImageFilter.GaussianBlur(2.4)), dtype=np.float32) / 255.0

    chip = np.clip(edge * (0.30 + 1.48 * np.clip(n2 - 0.36, 0.0, 1.0)), 0.0, 1.0)
    bolt_hi = (bolt > 0.72).astype(np.float32)
    grime_mask = np.clip(crev * 0.84 + np.clip((n1 - 0.60) * 1.4, 0.0, 1.0) * 0.30, 0.0, 1.0)
    scuff = np.clip((n3 - 0.64) * 1.7, 0.0, 1.0)

    # Dark Mandalorian charcoal-slate anodized gunmetal (Ref 4 & Ref 1)
    base_r = 38.0 + (n1 - 0.5) * 13.0 + brush * 10.0 - grime_mask * 14.0
    base_g = 43.0 + (n1 - 0.5) * 13.0 + brush * 10.0 - grime_mask * 14.0
    base_b = 51.0 + (n1 - 0.5) * 14.0 + brush * 11.0 - grime_mask * 13.0

    # Exposed bare beskar-steel highlights on worn edges & fasteners
    metal_hi = np.clip(chip * 0.74 + bolt_hi * 0.60 + scuff * 0.14, 0.0, 1.0)
    r = base_r * (1.0 - metal_hi) + 174.0 * metal_hi
    g = base_g * (1.0 - metal_hi) + 180.0 * metal_hi
    b = base_b * (1.0 - metal_hi) + 190.0 * metal_hi

    seam_ao = 0.28 + 0.72 * panel
    bolt_ao = 0.78 + 0.24 * bolt
    albedo = np.stack([r * seam_ao * bolt_ao, g * seam_ao * bolt_ao, b * seam_ao * bolt_ao], axis=-1)
    albedo_u8 = np.clip(albedo, 0, 255).astype(np.uint8)

    rough_clean = 0.30 + (n2 - 0.5) * 0.12 + brush * 0.05
    rough = rough_clean * (1.0 - grime_mask * 0.85) + 0.64 * (grime_mask * 0.85)
    rough = rough * (1.0 - metal_hi * 0.66) + 0.18 * (metal_hi * 0.66)
    rough = np.clip(rough, 0.16, 0.68)

    metal = 0.65 + (n1 - 0.5) * 0.13 - grime_mask * 0.26
    metal = metal * (1.0 - metal_hi) + 0.94 * metal_hi
    metal = np.clip(metal, 0.26, 0.96)

    ao = np.clip(seam_ao * bolt_ao, 0.25, 1.0)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)

    height = panel * 0.62 + bolt * 0.22 + n2 * 0.09 + brush * 0.07
    normal_u8 = _height_to_normal(height, strength=3.2)

    return (
        _save_tex(albedo_u8, "gnt_dark_alloy_col.jpg", quality=88),
        _save_tex(orm, "gnt_dark_alloy_orm.jpg", quality=86),
        _save_tex(normal_u8, "gnt_dark_alloy_nrm.png", is_png=True),
    )


def _gen_brushed_beskar_1k():
    # 1024x1024 Machined Bare Beskar-Steel Hardware (metallic=0.92..0.96, rough=0.14..0.26)
    S = 1024
    rng = np.random.default_rng(211)
    n1 = _fbm_noise(S, S, 4, seed=223)
    n2 = _fbm_noise(S, S, 5, seed=227)
    streak_raw = rng.normal(0.0, 1.0, (512, 16)).astype(np.float32)
    streak = np.asarray(
        Image.fromarray(np.clip(streak_raw * 40 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5

    # Subtle forged Damascus-like beskar ripple mixed with directional machined brushing
    ripple = np.sin((n2 * 10.0 + streak * 1.4) * math.pi) * 0.5
    r = np.clip(176.0 + streak * 26.0 + ripple * 10.0 + (n1 - 0.5) * 14.0, 120, 236)
    g = np.clip(182.0 + streak * 26.0 + ripple * 10.0 + (n1 - 0.5) * 14.0, 124, 240)
    b = np.clip(192.0 + streak * 28.0 + ripple * 11.0 + (n1 - 0.5) * 14.0, 130, 246)
    albedo_u8 = np.stack([r, g, b], axis=-1).astype(np.uint8)

    rough = np.clip(0.19 + streak * 0.08 + ripple * 0.03 + (n1 - 0.5) * 0.05, 0.14, 0.26)
    metal = np.clip(0.94 + (n1 - 0.5) * 0.04, 0.92, 0.96)
    ao = np.clip(0.92 + streak * 0.10, 0.78, 1.0)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)

    height = 0.5 + streak * 0.34 + ripple * 0.10 + (n1 - 0.5) * 0.10
    normal_u8 = _height_to_normal(height, strength=1.55)

    return (
        _save_tex(albedo_u8, "gnt_brushed_beskar_col.jpg", quality=88),
        _save_tex(orm, "gnt_brushed_beskar_orm.jpg", quality=86),
        _save_tex(normal_u8, "gnt_brushed_beskar_nrm.png", is_png=True),
    )


def _gen_bluegrey_hull_1k():
    # 1024x1024 Weathered Nite Owls / Mandalorian Dark Steel-Blue Outer Hull & Bulkhead Armor
    # metallic = 0.36..0.52 (higher on chipped beskar edges), roughness = 0.28..0.44
    S = 1024
    n1 = _fbm_noise(S, S, 5, seed=307)
    n2 = _fbm_noise(S, S, 4, seed=313)

    panel_im = Image.new("L", (S, S), 220)
    edge_im = Image.new("L", (S, S), 0)
    pd = ImageDraw.Draw(panel_im)
    ed = ImageDraw.Draw(edge_im)
    for k in range(0, S, 256):
        pd.line([(k, 0), (k, S)], fill=42, width=4)
        pd.line([(0, k), (S, k)], fill=42, width=4)
        ed.line([(k + 4, 0), (k + 4, S)], fill=210, width=3)
        ed.line([(0, k + 4), (S, k + 4)], fill=210, width=3)
    # Subtle Nite Owls painted tactical stripe band across u=0.72..0.96
    stripe_im = Image.new("L", (S, S), 0)
    sd = ImageDraw.Draw(stripe_im)
    sd.rectangle([int(S * 0.74), 0, int(S * 0.96), S], fill=255)
    stripe = np.asarray(stripe_im.filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.4)), dtype=np.float32) / 255.0
    chip = np.clip(edge * (0.25 + 1.55 * np.clip(n2 - 0.42, 0.0, 1.0)), 0.0, 1.0)

    # Bo-Katan Nite Owls dark steel-blue armor + pale cool grey-blue stripe zone
    r0 = 46.0 + (n1 - 0.5) * 16.0
    g0 = 64.0 + (n1 - 0.5) * 18.0
    b0 = 86.0 + (n1 - 0.5) * 20.0
    r = r0 * (1.0 - stripe * 0.65) + 122.0 * (stripe * 0.65)
    g = g0 * (1.0 - stripe * 0.65) + 138.0 * (stripe * 0.65)
    b = b0 * (1.0 - stripe * 0.65) + 156.0 * (stripe * 0.65)

    r = r * (1.0 - chip * 0.70) + 178.0 * (chip * 0.70)
    g = g * (1.0 - chip * 0.70) + 184.0 * (chip * 0.70)
    b = b * (1.0 - chip * 0.70) + 194.0 * (chip * 0.70)

    ao = np.clip(0.32 + 0.68 * panel, 0.28, 1.0)
    albedo_u8 = np.clip(np.stack([r * ao, g * ao, b * ao], axis=-1), 0, 255).astype(np.uint8)

    rough = np.clip(0.36 + (n2 - 0.5) * 0.14 - chip * 0.14 + (1.0 - panel) * 0.12, 0.24, 0.48)
    metal = np.clip(0.44 + (n1 - 0.5) * 0.14 + chip * 0.44, 0.34, 0.92)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)

    height = panel * 0.68 + n2 * 0.20 + n1 * 0.12
    normal_u8 = _height_to_normal(height, strength=2.6)

    return (
        _save_tex(albedo_u8, "gnt_bluegrey_hull_col.jpg", quality=88),
        _save_tex(orm, "gnt_bluegrey_hull_orm.jpg", quality=86),
        _save_tex(normal_u8, "gnt_bluegrey_hull_nrm.png", is_png=True),
    )


def _gen_molded_plastic_512():
    # 512x512 True Dielectric Dark Charcoal Molded ABS Polymer Plastic
    # metallic = 0.0 everywhere, roughness = 0.18..0.30
    # Paired with Specular IOR = 0.60, Coat Weight = 0.78, Coat Roughness = 0.09
    S = 512
    n1 = _fbm_noise(S, S, 4, seed=401)
    n2 = _fbm_noise(S, S, 5, seed=409)

    mold_im = Image.new("L", (S, S), 228)
    md = ImageDraw.Draw(mold_im)
    for x in range(0, S, 128):
        md.line([(x, 0), (x, S)], fill=96, width=2)
    for y in range(0, S, 128):
        md.line([(0, y), (S, y)], fill=96, width=2)
    mold = np.asarray(mold_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0

    r = np.clip((18.0 + (n1 - 0.5) * 6.0) * (0.65 + 0.35 * mold), 10, 32)
    g = np.clip((21.0 + (n1 - 0.5) * 6.0) * (0.65 + 0.35 * mold), 12, 36)
    b = np.clip((26.0 + (n1 - 0.5) * 7.0) * (0.65 + 0.35 * mold), 15, 42)
    albedo_u8 = np.stack([r, g, b], axis=-1).astype(np.uint8)

    rough = np.clip(0.22 + (n1 - 0.5) * 0.09 + (1.0 - mold) * 0.10, 0.18, 0.30)
    metal = np.zeros((S, S), dtype=np.float32)
    ao = np.clip(0.70 + 0.30 * mold, 0.54, 1.0)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)

    height = mold * 0.76 + n2 * 0.14 + n1 * 0.10
    normal_u8 = _height_to_normal(height, strength=1.1)

    return (
        _save_tex(albedo_u8, "gnt_molded_plastic_col.jpg", quality=88),
        _save_tex(orm, "gnt_molded_plastic_orm.jpg", quality=86),
        _save_tex(normal_u8, "gnt_molded_plastic_nrm.png", is_png=True),
    )


def _gen_seat_leather_512():
    # 512x512 Pebbled Charcoal Mandalorian Ribbed Leather (metallic=0.0, rough=0.56..0.70)
    S = 512
    n1 = _fbm_noise(S, S, 5, seed=503)
    n2 = _fbm_noise(S, S, 6, seed=509)
    stitch_im = Image.new("L", (S, S), 214)
    sd = ImageDraw.Draw(stitch_im)
    for y in range(64, S, 128):
        sd.line([(0, y), (S, y)], fill=62, width=4)
    stitch = np.asarray(stitch_im.filter(ImageFilter.GaussianBlur(1.4)), dtype=np.float32) / 255.0

    r = np.clip((26.0 + (n1 - 0.5) * 9.0) * (0.56 + 0.44 * stitch), 10, 44)
    g = np.clip((26.0 + (n1 - 0.5) * 9.0) * (0.56 + 0.44 * stitch), 10, 44)
    b = np.clip((30.0 + (n1 - 0.5) * 10.0) * (0.56 + 0.44 * stitch), 12, 48)
    albedo_u8 = np.stack([r, g, b], axis=-1).astype(np.uint8)

    rough = np.clip(0.63 + (n2 - 0.5) * 0.12 + (1.0 - stitch) * 0.08, 0.56, 0.70)
    metal = np.zeros((S, S), dtype=np.float32)
    ao = np.clip(0.55 + 0.45 * stitch, 0.45, 1.0)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)

    height = stitch * 0.58 + n2 * 0.32 + n1 * 0.10
    normal_u8 = _height_to_normal(height, strength=2.2)

    return (
        _save_tex(albedo_u8, "gnt_seat_leather_col.jpg", quality=88),
        _save_tex(orm, "gnt_seat_leather_orm.jpg", quality=86),
        _save_tex(normal_u8, "gnt_seat_leather_nrm.png", is_png=True),
    )


def _gen_gauntlet_hud_preview_512():
    # Crisp 512x512 Mandalorian S3 Kom'rk Gauntlet Diegetic HUD Preview Atlas
    # Exact match to Ref 4 (amber circular compass + orange bars + teal/amber radar +
    # white/amber/cobalt switch wings) & Ref 3 (left olive/amber crosshair & schematic)!
    S = 512
    im = Image.new("RGB", (S, S), (6, 8, 12))
    dr = ImageDraw.Draw(im)
    f_xs = _load_pil_font(9)
    f_sm = _load_pil_font(11)

    bg_navy = (8, 12, 20)
    bg_dark = (10, 12, 16)
    amb_hi = (255, 198, 72)
    amb = (242, 148, 28)
    amb_org = (224, 102, 18)
    amb_dim = (92, 54, 14)
    neon_or = (255, 82, 24)
    teal_hi = (78, 198, 174)
    teal_mid = (44, 134, 118)
    teal_dim = (22, 64, 58)
    olive = (176, 152, 42)
    olive_dim = (72, 68, 22)
    wht = (238, 246, 255)
    blu = (58, 142, 255)
    blu_hi = (112, 184, 255)
    red_pip = (255, 62, 32)
    grid_dim = (20, 32, 46)

    def box(key, bg=bg_navy, border=amb_dim):
        x0, y0, x1, y1 = HUD_RECTS[key]
        dr.rectangle([x0, y0, x1, y1], fill=bg, outline=border, width=2)
        return x0, y0, x1, y1

    # ------------------------------------------------------------------
    # 1. GNT_CENTER_MAIN (468 x 156): Wide Recessed Center Tactical Display
    #    Huge glowing golden-amber circular radial heading/target compass ring
    #    dead center, flanked left & right by stacked horizontal amber-orange
    #    segmented telemetry bars & bottom illuminated status pips (Ref 4!)
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = box("GNT_CENTER_MAIN", (7, 11, 20), (42, 54, 72))
    cx = (x0 + x1) // 2
    cy = (y0 + y1) // 2 + 2

    # Subtle obsidian-navy starfield/grid background
    for gx in range(x0 + 24, x1 - 12, 32):
        dr.line([(gx, y0 + 8), (gx, y1 - 8)], fill=grid_dim, width=1)
    for gy in range(y0 + 18, y1 - 8, 24):
        dr.line([(x0 + 8, gy), (x1 - 8, gy)], fill=grid_dim, width=1)

    # Center HUGE glowing golden-amber radial compass ring (Ref 4 hero centerpiece!)
    r_out = 64
    r_mid = 54
    r_in = 42
    # Outer graduated compass ring + degree ticks
    dr.ellipse([cx - r_out, cy - r_out, cx + r_out, cy + r_out], outline=amb_dim, width=2)
    dr.arc([cx - r_out, cy - r_out, cx + r_out, cy + r_out], 125, 235, fill=amb_hi, width=3)
    dr.arc([cx - r_out, cy - r_out, cx + r_out, cy + r_out], -55, 55, fill=amb_hi, width=3)
    for deg in range(0, 360, 10):
        rad = math.radians(deg)
        r0 = r_out - (7 if deg % 30 == 0 else 4)
        r1 = r_out + 1
        p0 = (cx + int(math.cos(rad) * r0), cy + int(math.sin(rad) * r0))
        p1 = (cx + int(math.cos(rad) * r1), cy + int(math.sin(rad) * r1))
        dr.line([p0, p1], fill=wht if deg % 90 == 0 else amb_hi, width=2 if deg % 30 == 0 else 1)

    # Glowing amber lower-hemisphere radial horizon fill (exact Ref 4 glowing gold arc!)
    dr.pieslice([cx - r_mid, cy - r_mid, cx + r_mid, cy + r_mid], 18, 162, fill=amb)
    dr.pieslice([cx - r_mid, cy - r_mid, cx + r_mid, cy + r_mid], 200, 340, fill=(22, 30, 44))
    # Horizontal segmented golden scanlines across the lower golden arc
    for sy in range(cy + 6, cy + r_mid, 7):
        dr.line([(cx - r_mid, sy), (cx + r_mid, sy)], fill=(116, 62, 12), width=2)
    # Crisp bright rings & inner center targeting pip
    dr.ellipse([cx - r_mid, cy - r_mid, cx + r_mid, cy + r_mid], outline=amb_hi, width=3)
    dr.ellipse([cx - r_in, cy - r_in, cx + r_in, cy + r_in], outline=wht, width=1)
    dr.ellipse([cx - 18, cy - 18, cx + 18, cy + 18], fill=(10, 16, 26), outline=amb_hi, width=2)
    dr.line([(cx - r_in, cy), (cx - 18, cy)], fill=amb_hi, width=2)
    dr.line([(cx + 18, cy), (cx + r_in, cy)], fill=amb_hi, width=2)
    dr.line([(cx, cy - r_in), (cx, cy - 18)], fill=amb_hi, width=2)
    dr.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=wht)

    # Flanking LEFT & RIGHT stacked horizontal warm amber-orange segmented telemetry bars (Ref 4!)
    bar_ws = [54, 62, 70, 78, 84, 76, 68, 60, 52]
    for side in (-1, 1):
        for bi, bw in enumerate(bar_ws):
            by = y0 + 18 + bi * 12
            if side < 0:
                bx0 = x0 + 14
                bx1 = bx0 + bw
            else:
                bx1 = x1 - 14
                bx0 = bx1 - bw
            col_b = amb_hi if bi in (2, 5) else (amb if bi < 6 else amb_org)
            dr.rectangle([bx0, by, bx1, by + 7], fill=col_b)
            # Crisp dark segment notches matching Ref 4 stepped orange columns
            for notch in range(1, 4):
                nx = bx0 + int((bx1 - bx0) * notch / 4.0)
                dr.line([(nx, by), (nx, by + 7)], fill=bg_navy, width=2)

        # Vertical outer scale ticks & inner flank telemetry blips
        vx = (x0 + 114) if side < 0 else (x1 - 114)
        for ti in range(7):
            ty = y0 + 24 + ti * 14
            dr.rectangle([vx - 8, ty, vx + 8, ty + 6], fill=amb_dim if ti % 2 else amb)

    # Bottom illuminated amber/white/cobalt status pips along lower edge of GNT_CENTER_MAIN
    bot_cols = [amb, amb_hi, wht, amb, blu, amb_hi, wht, amb, amb_hi, blu, wht, amb]
    for pi, pc in enumerate(bot_cols):
        px = x0 + 26 + pi * 36
        dr.rectangle([px, y1 - 16, px + 18, y1 - 8], fill=pc)

    # ------------------------------------------------------------------
    # 2. GNT_SIDE_R (224 x 168): Cantilevered Right Floating Monitor
    #    UNMISTAKABLE Mandalorian Teal-Green & Golden-Amber Circular Sector
    #    Radar Disc with Dark Sweep Wedge & Top Amber Telemetry Header (Ref 4!)
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = box("GNT_SIDE_R", (10, 14, 18), (54, 64, 72))
    # Top amber segmented telemetry header bar (Ref 4 far right!)
    dr.rectangle([x0 + 12, y0 + 8, x1 - 12, y0 + 28], fill=(38, 24, 8), outline=amb, width=2)
    for hi in range(6):
        hx = x0 + 18 + hi * 30
        dr.rectangle([hx, y0 + 13, hx + 22, y0 + 23], fill=amb_hi if hi in (1, 4) else amb)

    # Large circular teal-green & golden-amber sector radar disc (EXACT Ref 4 right!)
    rcx = (x0 + x1) // 2 + 2
    rcy = y0 + 102
    rr = 64
    # Full teal-green radar base disc
    dr.ellipse([rcx - rr, rcy - rr, rcx + rr, rcy + rr], fill=teal_mid, outline=teal_hi, width=3)
    # Brighter inner teal sweep band
    dr.ellipse([rcx - rr + 10, rcy - rr + 10, rcx + rr - 10, rcy + rr - 10], fill=(52, 152, 134), outline=teal_dim, width=2)
    # Golden-amber lower sector fill (exact Ref 4 deep Mandalorian gold wedge!)
    dr.pieslice([rcx - rr + 2, rcy - rr + 2, rcx + rr - 2, rcy + rr - 2], 14, 174, fill=(214, 132, 18))
    dr.pieslice([rcx - rr + 12, rcy - rr + 12, rcx + rr - 12, rcy + rr - 12], 24, 164, fill=(186, 94, 14))
    # Unmistakable DARK V-SHAPED SWEEP WEDGE cutting down from top-center to hub (Ref 4!)
    dr.pieslice([rcx - rr - 1, rcy - rr - 1, rcx + rr + 1, rcy + rr + 1], 228, 314, fill=(14, 18, 20), outline=amb_hi, width=2)
    # Fine concentric range rings inside disc
    for kr in (44, 28):
        dr.ellipse([rcx - kr, rcy - kr, rcx + kr, rcy + kr], outline=(24, 58, 52), width=1)
    # Dark central hub circle + bright center tracking pip
    dr.ellipse([rcx - 13, rcy - 13, rcx + 13, rcy + 13], fill=(12, 14, 18), outline=amb_hi, width=2)
    dr.ellipse([rcx - 4, rcy - 4, rcx + 4, rcy + 4], fill=teal_hi)
    # Subtle contact blips
    for bx, by, bc in [(rcx - 36, rcy - 16, wht), (rcx + 34, rcy - 22, amb_hi), (rcx + 18, rcy + 34, wht)]:
        dr.ellipse([bx - 3, by - 3, bx + 3, by + 3], fill=bc)

    # ------------------------------------------------------------------
    # 3. GNT_SIDE_L (224 x 168): Cantilevered Left Floating Monitor
    #    Crisp Amber/Olive Circular Crosshair Targeting & Kom'rk Schematic Scope (Ref 3 left!)
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = box("GNT_SIDE_L", (10, 12, 10), (74, 68, 28))
    # Horizontal amber-olive tactical scan grid (exact Ref 3 far left!)
    for gx in range(x0 + 16, x1 - 10, 18):
        dr.line([(gx, y0 + 28), (gx, y1 - 12)], fill=(28, 30, 16), width=1)
    for gy in range(y0 + 30, y1 - 10, 14):
        dr.line([(x0 + 10, gy), (x1 - 10, gy)], fill=(38, 40, 18), width=1)
    # Top telemetry bar
    dr.rectangle([x0 + 10, y0 + 8, x1 - 10, y0 + 24], fill=(32, 30, 12), outline=olive, width=2)
    dr.text((x0 + 16, y0 + 11), "KOM'RK TAC // TGT LOCK", fill=amb_hi, font=f_xs)

    # Main olive-amber circular crosshair scope (Ref 3 left!)
    lcx, lcy = x0 + 84, y0 + 98
    for lr, col_l, lw in [(54, olive, 2), (38, amb, 2), (20, amb_hi, 2)]:
        dr.ellipse([lcx - lr, lcy - lr, lcx + lr, lcy + lr], outline=col_l, width=lw)
    dr.line([(lcx - 62, lcy), (lcx + 62, lcy)], fill=olive, width=2)
    dr.line([(lcx, lcy - 62), (lcx, lcy + 62)], fill=olive, width=2)
    dr.arc([lcx - 46, lcy - 46, lcx + 46, lcy + 46], 200, 340, fill=amb_hi, width=3)
    dr.ellipse([lcx - 7, lcy - 7, lcx + 7, lcy + 7], fill=teal_hi, outline=wht, width=1)

    # Right sub-bay: Kom'rk Gauntlet twin-wing wireframe schematic + shield bars
    sx = x1 - 44
    sy = y0 + 80
    # Kom'rk twin swept wings + central fuselage diamond
    dr.polygon([(sx, sy - 28), (sx + 7, sy + 20), (sx, sy + 28), (sx - 7, sy + 20)], outline=amb_hi, fill=(44, 34, 12))
    dr.polygon([(sx - 7, sy - 4), (sx - 34, sy + 14), (sx - 28, sy + 22), (sx - 6, sy + 12)], outline=teal_hi, fill=(22, 46, 40))
    dr.polygon([(sx + 7, sy - 4), (sx + 34, sy + 14), (sx + 28, sy + 22), (sx + 6, sy + 12)], outline=teal_hi, fill=(22, 46, 40))
    for bi in range(4):
        by = y1 - 48 + bi * 10
        dr.rectangle([x1 - 74, by, x1 - 14 - (bi % 2) * 14, by + 6], fill=amb if bi < 3 else teal_hi)

    # ------------------------------------------------------------------
    # 4 & 5. GNT_WING_L & GNT_WING_R (126 x 72 each):
    #        Symmetric Illuminated White/Amber/Cobalt-Blue Backlit Switch Arrays
    #        inside the Glowing Orange-Red Neon Wing Frames (EXACT Ref 4!)
    # ------------------------------------------------------------------
    wing_patterns = {
        "GNT_WING_L": [
            [wht, amb_hi, blu, wht, amb],
            [blu, wht, amb, blu_hi, wht],
            [amb, blu, wht, amb_hi, blu],
        ],
        "GNT_WING_R": [
            [amb, wht, blu, amb_hi, wht],
            [wht, blu_hi, amb, wht, blu],
            [blu, amb_hi, wht, blu, amb],
        ],
    }
    for wkey, grid_cols in wing_patterns.items():
        x0, y0, x1, y1 = box(wkey, (12, 14, 20), neon_or)
        # Subtle dark machined divider frame
        pad_x, pad_y = 8, 8
        cw = (x1 - x0 - pad_x * 2) // 5
        ch = (y1 - y0 - pad_y * 2) // 3
        for ri in range(3):
            for ci in range(5):
                kx0 = x0 + pad_x + ci * cw + 3
                ky0 = y0 + pad_y + ri * ch + 3
                kx1 = kx0 + cw - 6
                ky1 = ky0 + ch - 6
                kc = grid_cols[ri][ci]
                # Dark switch collar + crisp glowing rectangular backlit key
                dr.rectangle([kx0 - 1, ky0 - 1, kx1 + 1, ky1 + 1], fill=(24, 28, 36))
                dr.rectangle([kx0, ky0, kx1, ky1], fill=kc)
                # Subtle inner bright center highlight
                dr.rectangle([kx0 + 3, ky0 + 2, kx1 - 3, ky0 + 4], fill=wht if kc != wht else (255, 255, 255))

    # ------------------------------------------------------------------
    # 6 & 7. GNT_LOWER_L & GNT_LOWER_R (216 x 72 each):
    #        Lower Angled Left & Right Sub-Console Telemetry Displays (Ref 4 bottom!)
    # ------------------------------------------------------------------
    for lkey, is_right in [("GNT_LOWER_L", False), ("GNT_LOWER_R", True)]:
        x0, y0, x1, y1 = box(lkey, (10, 12, 16), amb)
        # Amber horizon waveform / engine telemetry graphic + backlit status strips
        mid_x = (x0 + x1) // 2
        if not is_right:
            # Left lower: twin amber thruster curves + power bars
            dr.rectangle([x0 + 8, y0 + 8, mid_x + 12, y1 - 8], fill=(22, 16, 8), outline=amb_dim, width=1)
            pts = []
            for px in range(x0 + 12, mid_x + 8, 6):
                t = (px - x0) * 0.12
                py = (y0 + y1) // 2 + int(math.sin(t) * 14.0 + math.cos(t * 2.1) * 6.0)
                pts.append((px, py))
            dr.line(pts, fill=amb_hi, width=3)
            for bi in range(4):
                by = y0 + 12 + bi * 13
                dr.rectangle([mid_x + 20, by, x1 - 12 - bi * 10, by + 8], fill=amb if bi % 2 == 0 else teal_hi)
        else:
            # Right lower: weapons capacitor grid + glowing golden-amber diagnostic readout
            for bi in range(5):
                bx = x0 + 12 + bi * 22
                bh = 22 + ((bi * 17) % 28)
                dr.rectangle([bx, y1 - 10 - bh, bx + 15, y1 - 10], fill=amb_hi if bi == 2 else amb)
            dr.rectangle([mid_x + 16, y0 + 10, x1 - 10, y1 - 10], fill=(18, 22, 28), outline=teal_mid, width=2)
            dr.text((mid_x + 22, y0 + 16), "BESKAR SHD", fill=amb_hi, font=f_xs)
            dr.rectangle([mid_x + 22, y0 + 34, x1 - 18, y0 + 44], fill=teal_hi)
            dr.rectangle([mid_x + 22, y0 + 48, x1 - 30, y0 + 56], fill=amb)

    # ------------------------------------------------------------------
    # 8. GNT_OVERHEAD (264 x 36):
    #    Overhead & A-Pillar Illuminated Pinpoint LED Annunciator Strip (Ref 4 top!)
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = box("GNT_OVERHEAD", (8, 10, 14), (48, 54, 66))
    ovh_cols = [blu, blu_hi, wht, wht, wht, amb_hi, amb, wht, wht, blu, amb_hi, wht, amb, red_pip]
    n_k = len(ovh_cols)
    step_x = (x1 - x0 - 16) / float(n_k)
    for ki, kc in enumerate(ovh_cols):
        kx = int(x0 + 8 + ki * step_x)
        dr.rectangle([kx + 2, y0 + 9, kx + int(step_x) - 4, y1 - 9], fill=kc)

    return _save_tex(np.asarray(im, dtype=np.uint8), "gauntlet_hud_preview_512.png", is_png=True)


# ==============================================================================
# 2. BLENDER 5.3 PHYSICALLY-BASED MATERIAL BUILDER (METAL VS PLASTIC SEPARATION)
# ==============================================================================

def _set_bsdf_input(bsdf, name, value):
    inp = bsdf.inputs.get(name)
    if inp is not None:
        inp.default_value = value


def _make_pbr_mat(name, col_p, orm_p, nrm_p, normal_strength=0.90,
                  spec_ior=0.50, coat_w=0.0, coat_r=0.10):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    _set_bsdf_input(bsdf, "Specular IOR Level", spec_ior)
    if coat_w > 0.0:
        _set_bsdf_input(bsdf, "Coat Weight", coat_w)
        _set_bsdf_input(bsdf, "Coat Roughness", coat_r)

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


def _make_solid_mat(name, base_col, rough=0.42, metal=0.0, spec_ior=0.50,
                    coat_w=0.0, coat_r=0.10, emissive=None, em_str=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    _set_bsdf_input(bsdf, "Base Color", (*base_col, 1.0))
    _set_bsdf_input(bsdf, "Roughness", rough)
    _set_bsdf_input(bsdf, "Metallic", metal)
    _set_bsdf_input(bsdf, "Specular IOR Level", spec_ior)
    if coat_w > 0.0:
        _set_bsdf_input(bsdf, "Coat Weight", coat_w)
        _set_bsdf_input(bsdf, "Coat Roughness", coat_r)
    if emissive is not None and em_str > 0.0:
        _set_bsdf_input(bsdf, "Emission Color", (*emissive, 1.0))
        _set_bsdf_input(bsdf, "Emission Strength", em_str)
    return mat


def _build_all_materials():
    alloy_c, alloy_orm, alloy_n = _gen_dark_alloy_2k()
    besk_c, besk_orm, besk_n = _gen_brushed_beskar_1k()
    hull_c, hull_orm, hull_n = _gen_bluegrey_hull_1k()
    plas_c, plas_orm, plas_n = _gen_molded_plastic_512()
    leath_c, leath_orm, leath_n = _gen_seat_leather_512()
    hud_p = _gen_gauntlet_hud_preview_512()

    mats = {
        # 1. Anodized Dark Mandalorian Gunmetal-Slate Alloy (2K)
        "dark_alloy": _make_pbr_mat(
            "Gauntlet_Dark_Alloy", alloy_c, alloy_orm, alloy_n,
            normal_strength=0.92, spec_ior=0.55, coat_w=0.0
        ),
        # 2. Machined Bare Brushed Beskar-Steel Hardware (1K)
        "brushed_beskar": _make_pbr_mat(
            "Gauntlet_Brushed_Beskar", besk_c, besk_orm, besk_n,
            normal_strength=0.62, spec_ior=0.56, coat_w=0.0
        ),
        # 3. Weathered Nite Owls Dark Steel-Blue Outer Hull & Bulkhead Panels (1K)
        "bluegrey_hull": _make_pbr_mat(
            "Gauntlet_BlueGrey_Hull", hull_c, hull_orm, hull_n,
            normal_strength=0.84, spec_ior=0.54, coat_w=0.32, coat_r=0.18
        ),
        # 4. True Dielectric Molded Dark Charcoal ABS Plastic (Coat=0.78 / 0.09!)
        "molded_plastic": _make_pbr_mat(
            "Gauntlet_Molded_Plastic", plas_c, plas_orm, plas_n,
            normal_strength=0.52, spec_ior=0.60, coat_w=0.78, coat_r=0.09
        ),
        # 5. Pebbled Charcoal Mandalorian Ribbed Seat Leather (metallic=0.0, rough=0.56..0.70)
        "seat_leather": _make_pbr_mat(
            "Gauntlet_Seat_Leather", leath_c, leath_orm, leath_n,
            normal_strength=0.84, spec_ior=0.42, coat_w=0.0
        ),
        # 6. Matte Textured Rubber Joystick Boots & Seals (metallic=0.0, rough=0.38, Coat=0.24)
        "rubber_grip": _make_solid_mat(
            "Gauntlet_Rubber_Grip", (0.026, 0.028, 0.032),
            rough=0.38, metal=0.0, spec_ior=0.48, coat_w=0.24, coat_r=0.28
        ),
        # 7. Signature Glowing Orange-Red Neon Trim Light Pipes (AgX-saturated fiery orange-red!)
        "neon_orange": _make_solid_mat(
            "Gauntlet_Neon_Orange", (1.0, 0.09, 0.01),
            rough=0.05, metal=0.0, spec_ior=0.65, coat_w=1.0, coat_r=0.03,
            emissive=(1.0, 0.14, 0.01), em_str=3.8
        ),
        # 8. Warm Golden-Amber Overhead Louver Vent Glow & Warning Triangles (AgX-saturated gold!)
        "amber_lamp": _make_solid_mat(
            "Gauntlet_Amber_Lamp", (1.0, 0.44, 0.02),
            rough=0.05, metal=0.0, spec_ior=0.65, coat_w=1.0, coat_r=0.03,
            emissive=(1.0, 0.46, 0.02), em_str=3.9
        ),
        # 9. Iconic Glossy Clearcoat Crimson Joystick Triggers (Ref 1!)
        "red_trigger": _make_solid_mat(
            "Gauntlet_Red_Trigger", (0.76, 0.04, 0.03),
            rough=0.14, metal=0.0, spec_ior=0.64, coat_w=0.95, coat_r=0.05
        ),
        # 10. Polished Clearcoat Acrylic Indicator Jewels (White, Amber, Blue, Red)
        "led_white": _make_solid_mat(
            "Gauntlet_LED_White", (0.94, 0.97, 1.0),
            rough=0.05, metal=0.0, spec_ior=0.65, coat_w=1.0, coat_r=0.03,
            emissive=(0.94, 0.97, 1.0), em_str=3.6
        ),
        "led_amber": _make_solid_mat(
            "Gauntlet_LED_Amber", (1.0, 0.46, 0.03),
            rough=0.05, metal=0.0, spec_ior=0.65, coat_w=1.0, coat_r=0.03,
            emissive=(1.0, 0.44, 0.02), em_str=3.8
        ),
        "led_blue": _make_solid_mat(
            "Gauntlet_LED_Blue", (0.10, 0.42, 1.0),
            rough=0.05, metal=0.0, spec_ior=0.65, coat_w=1.0, coat_r=0.03,
            emissive=(0.10, 0.42, 1.0), em_str=4.2
        ),
        "led_red": _make_solid_mat(
            "Gauntlet_LED_Red", (1.0, 0.10, 0.03),
            rough=0.05, metal=0.0, spec_ior=0.65, coat_w=1.0, coat_r=0.03,
            emissive=(1.0, 0.10, 0.03), em_str=3.8
        ),
    }

    # 11. Native Backlit Display Material (EXACT naming: Gauntlet_cockpit-HUD!)
    hud_mat = bpy.data.materials.new(name="Gauntlet_cockpit-HUD")
    hud_mat.use_nodes = True
    nt = hud_mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex_h = nt.nodes.new("ShaderNodeTexImage")
    tex_h.image = bpy.data.images.load(hud_p, check_existing=True)
    tex_h.image.colorspace_settings.name = "sRGB"
    tex_h.image.pack()
    _set_bsdf_input(bsdf, "Roughness", 0.08)
    _set_bsdf_input(bsdf, "Metallic", 0.0)
    _set_bsdf_input(bsdf, "Specular IOR Level", 0.60)
    _set_bsdf_input(bsdf, "Coat Weight", 0.88)
    _set_bsdf_input(bsdf, "Coat Roughness", 0.05)
    _set_bsdf_input(bsdf, "Emission Strength", 1.65)
    nt.links.new(tex_h.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex_h.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["hud"] = hud_mat

    # 12. Native Panoramic Viewport Glazing (EXACT naming: Gauntlet_Canopy_Glass!)
    g_mat = bpy.data.materials.new(name="Gauntlet_Canopy_Glass")
    g_mat.use_nodes = True
    g_bsdf = g_mat.node_tree.nodes.get("Principled BSDF")
    _set_bsdf_input(g_bsdf, "Base Color", (0.56, 0.74, 0.88, 1.0))
    _set_bsdf_input(g_bsdf, "Roughness", 0.04)
    _set_bsdf_input(g_bsdf, "Metallic", 0.04)
    _set_bsdf_input(g_bsdf, "Specular IOR Level", 0.62)
    _set_bsdf_input(g_bsdf, "Alpha", 0.08)
    g_mat.blend_method = "BLEND"
    mats["glass"] = g_mat
    return mats


# ==============================================================================
# 3. BMESH HIGH-DETAIL SCULPTING HELPERS (>=24 SEGS, BEVELED, CLEAN NORMALS)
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


def _apply_box_uv(bm, scale=1.30, u_min=0.0, u_max=1.0, v_min=0.0, v_max=1.0, faces=None):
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
            u = u_min + (u % 1.0) * du
            v = v_min + (v % 1.0) * dv
            lp[uv_layer].uv = (u, v)


def _make_panel_frame(center, yaw_deg=0.0, pitch_deg=0.0):
    # yaw_deg > 0 rotates clockwise around Z: -fwd points back & LEFT (right monitor aimed at pilot!)
    # yaw_deg < 0 rotates CCW around Z: -fwd points back & RIGHT (left monitor aimed at pilot!)
    # pitch_deg > 0 tilts panel top backward (+Y) so -fwd aims slightly UP toward pilot eye!
    r_yaw = Matrix.Rotation(math.radians(-yaw_deg), 3, "Z")
    right = (r_yaw @ Vector((1.0, 0.0, 0.0))).normalized()
    fwd0 = (r_yaw @ Vector((0.0, 1.0, 0.0))).normalized()
    r_pitch = Matrix.Rotation(math.radians(-pitch_deg), 3, right)
    fwd = (r_pitch @ fwd0).normalized()
    up = right.cross(fwd).normalized()
    if up.z < 0.0:
        up = -up
    return Vector(center), right, up, fwd


def _add_bevel_box_frame(bm, origin, right, up, fwd, local_center, size,
                         bevel_w=0.004, bevel_segs=1, mat_idx=0, uv_rect=None, uv_scale=1.30):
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


def _add_extruded_poly_frame(bm, origin, right, up, fwd, poly_2d, y0, y1,
                             bevel_w=0.004, bevel_segs=1, mat_idx=0, uv_rect=None, uv_scale=1.30):
    # Extrude an arbitrary CCW 2D polygon in (right, up) plane from local y0 to y1 along fwd
    prev = set(bm.faces)
    n = len(poly_2d)
    v_front = [bm.verts.new(origin + right * px + fwd * y0 + up * pz) for (px, pz) in poly_2d]
    v_back = [bm.verts.new(origin + right * px + fwd * y1 + up * pz) for (px, pz) in poly_2d]
    bm.faces.new(list(reversed(v_front)))
    bm.faces.new(v_back)
    for i in range(n):
        ni = (i + 1) % n
        bm.faces.new((v_front[i], v_front[ni], v_back[ni], v_back[i]))
    new_faces = [f for f in bm.faces if f not in prev]
    bmesh.ops.recalc_face_normals(bm, faces=new_faces)
    if bevel_w > 0.0:
        edges = list({e for f in new_faces for e in f.edges})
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


def _add_trapezoid_prism(bm, origin, right, up, fwd, w_bot, w_top, depth, height,
                         bevel_w=0.006, bevel_segs=2, mat_idx=0, uv_rect=None, uv_scale=1.30):
    hwb, hwt, hh = w_bot * 0.5, w_top * 0.5, height * 0.5
    poly = [(-hwb, -hh), (hwb, -hh), (hwt, hh), (-hwt, hh)]
    return _add_extruded_poly_frame(bm, origin, right, up, fwd, poly, -depth * 0.5, depth * 0.5,
                                    bevel_w=bevel_w, bevel_segs=bevel_segs, mat_idx=mat_idx,
                                    uv_rect=uv_rect, uv_scale=uv_scale)


def _add_cylinder(bm, p0, p1, r0, r1=None, segs=24, cap=True, bevel_caps=0.0016,
                  mat_idx=0, uv_rect=None, uv_scale=2.2):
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
        rv = []
        for i in range(segs):
            a = 2.0 * math.pi * i / segs
            rv.append(bm.verts.new(c + (x_ax * math.cos(a) + y_ax * math.sin(a)) * rad))
        rverts.append(rv)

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


def _add_hex_bolt(bm, center, normal, r=0.0032, h=0.0022, mat_idx=1):
    c = Vector(center)
    n = Vector(normal).normalized()
    return _add_cylinder(bm, c - n * 0.0010, c + n * h, r, r * 0.90, segs=6, bevel_caps=0.0, mat_idx=mat_idx)


def _add_ring_bezel(bm, center, normal, r_in, r_out, depth, segs=24, mat_idx=0, uv_rect=None):
    c = Vector(center)
    n = Vector(normal).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = ref.cross(n).normalized()
    v = n.cross(u).normalized()
    b = min(depth * 0.28, (r_out - r_in) * 0.28)
    prof = [
        (r_in, -depth * 0.5),
        (r_out, -depth * 0.5),
        (r_out, depth * 0.5 - b),
        (r_out - b, depth * 0.5),
        (r_in + b * 0.7, depth * 0.5),
        (r_in, depth * 0.5 - b * 0.7),
    ]
    rings = []
    for k in range(segs):
        a = 2.0 * math.pi * k / segs
        rdir = u * math.cos(a) + v * math.sin(a)
        rings.append([bm.verts.new(c + rdir * rr + n * ax) for rr, ax in prof])

    faces = []
    np_l = len(prof)
    for k in range(segs):
        nk = (k + 1) % segs
        for j in range(np_l):
            nj = (j + 1) % np_l
            f = bm.faces.new((rings[k][j], rings[nk][j], rings[nk][nj], rings[k][nj]))
            f.material_index = mat_idx
            faces.append(f)
    if uv_rect is not None:
        _apply_box_uv(bm, scale=2.6, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=2.6, faces=faces)
    return faces


def _round_polyline(pts, corner_r=0.008, arc_steps=3, closed=False):
    # Converts sharp angular polyline corners into smooth beveled arcs for clean neon pipe sweeps
    pts = [Vector(p) for p in pts]
    n = len(pts)
    if n < 3:
        return pts
    out = []
    idx_range = range(n) if closed else range(1, n - 1)
    if not closed:
        out.append(pts[0])
    for i in idx_range:
        p_prev = pts[(i - 1) % n]
        p_curr = pts[i]
        p_next = pts[(i + 1) % n]
        v1 = p_prev - p_curr
        v2 = p_next - p_curr
        l1, l2 = v1.length, v2.length
        if l1 < 1e-5 or l2 < 1e-5:
            out.append(p_curr)
            continue
        cr = min(corner_r, l1 * 0.35, l2 * 0.35)
        pa = p_curr + v1.normalized() * cr
        pb = p_curr + v2.normalized() * cr
        for s in range(arc_steps + 1):
            t = s / float(arc_steps)
            omt = 1.0 - t
            pt = pa * (omt * omt) + p_curr * (2.0 * omt * t) + pb * (t * t)
            out.append(pt)
    if not closed:
        out.append(pts[-1])
    return out


def _add_swept_tube(bm, pts, radius, segs=24, mat_idx=0, cap_ends=True, closed=False):
    n_pts = len(pts)
    if n_pts < 2:
        return []
    rings = []
    prev_n = None
    for i in range(n_pts):
        if closed:
            tan = (pts[(i + 1) % n_pts] - pts[(i - 1) % n_pts]).normalized()
        elif i == 0:
            tan = (pts[1] - pts[0]).normalized()
        elif i == n_pts - 1:
            tan = (pts[-1] - pts[-2]).normalized()
        else:
            tan = (pts[i + 1] - pts[i - 1]).normalized()
        if prev_n is None:
            ref = Vector((0.0, 1.0, 0.0)) if abs(tan.y) < 0.85 else Vector((0.0, 0.0, 1.0))
            n_ax = (ref - tan * ref.dot(tan)).normalized()
        else:
            n_ax = prev_n - tan * prev_n.dot(tan)
            if n_ax.length < 1e-5:
                n_ax = Vector((0.0, 0.0, 1.0))
            n_ax.normalize()
        prev_n = n_ax
        b_ax = tan.cross(n_ax).normalized()
        rad = radius[i] if isinstance(radius, (list, tuple)) else radius
        rv = []
        for k in range(segs):
            a = 2.0 * math.pi * k / segs
            rv.append(bm.verts.new(pts[i] + (b_ax * math.cos(a) + n_ax * math.sin(a)) * rad))
        rings.append(rv)

    faces = []
    seg_cnt = n_pts if closed else (n_pts - 1)
    for i in range(seg_cnt):
        rA = rings[i]
        rB = rings[(i + 1) % n_pts]
        for k in range(segs):
            nk = (k + 1) % segs
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = mat_idx
            faces.append(f)
    if cap_ends and not closed:
        f0 = bm.faces.new(list(reversed(rings[0])))
        f1 = bm.faces.new(rings[-1])
        f0.material_index = mat_idx
        f1.material_index = mat_idx
        faces.extend([f0, f1])
    _apply_box_uv(bm, scale=2.6, faces=faces)
    return faces


def _add_swept_chamfer_beam(bm, pts, w_radial, d_axial, mat_idx=0, cap_ends=True):
    n_pts = len(pts)
    if n_pts < 2:
        return []
    hw, hd = w_radial * 0.5, d_axial * 0.5
    ch = min(hw, hd) * 0.28
    prof = [
        (-hw + ch, -hd), ( hw - ch, -hd),
        ( hw, -hd + ch), ( hw,  hd - ch),
        ( hw - ch,  hd), (-hw + ch,  hd),
        (-hw,  hd - ch), (-hw, -hd + ch),
    ]
    rings = []
    prev_n = None
    for i in range(n_pts):
        if i == 0:
            tan = (pts[1] - pts[0]).normalized()
        elif i == n_pts - 1:
            tan = (pts[-1] - pts[-2]).normalized()
        else:
            tan = (pts[i + 1] - pts[i - 1]).normalized()
        if prev_n is None:
            ref = Vector((0.0, 1.0, 0.0)) if abs(tan.y) < 0.85 else Vector((0.0, 0.0, 1.0))
            n_ax = (ref - tan * ref.dot(tan)).normalized()
        else:
            n_ax = prev_n - tan * prev_n.dot(tan)
            if n_ax.length < 1e-5:
                n_ax = Vector((0.0, 1.0, 0.0))
            n_ax.normalize()
        prev_n = n_ax
        b_ax = tan.cross(n_ax).normalized()
        rv = [bm.verts.new(pts[i] + b_ax * px + n_ax * py) for (px, py) in prof]
        rings.append(rv)

    faces = []
    np_l = len(prof)
    for i in range(n_pts - 1):
        rA, rB = rings[i], rings[i + 1]
        for j in range(np_l):
            nj = (j + 1) % np_l
            f = bm.faces.new((rA[j], rA[nj], rB[nj], rB[j]))
            f.material_index = mat_idx
            faces.append(f)
    if cap_ends:
        f0 = bm.faces.new(list(reversed(rings[0])))
        f1 = bm.faces.new(rings[-1])
        f0.material_index = mat_idx
        f1.material_index = mat_idx
        faces.extend([f0, f1])
    _apply_box_uv(bm, scale=1.30, faces=faces)
    return faces


def _add_recessed_bezel(bm, origin, right, up, fwd, lc_x, lc_y, lc_z, w, h,
                        frame_t=0.011, depth=0.018, mat_idx=2, bolt_mat_idx=1):
    hw, hh = w * 0.5, h * 0.5
    _add_bevel_box_frame(bm, origin, right, up, fwd, (lc_x, lc_y, lc_z + hh + frame_t * 0.5),
                         (w + frame_t * 2.0, depth, frame_t), 0.0022, 1, mat_idx)
    _add_bevel_box_frame(bm, origin, right, up, fwd, (lc_x, lc_y, lc_z - hh - frame_t * 0.5),
                         (w + frame_t * 2.0, depth, frame_t), 0.0022, 1, mat_idx)
    _add_bevel_box_frame(bm, origin, right, up, fwd, (lc_x - hw - frame_t * 0.5, lc_y, lc_z),
                         (frame_t, depth, h + frame_t * 0.4), 0.0022, 1, mat_idx)
    _add_bevel_box_frame(bm, origin, right, up, fwd, (lc_x + hw + frame_t * 0.5, lc_y, lc_z),
                         (frame_t, depth, h + frame_t * 0.4), 0.0022, 1, mat_idx)
    if bolt_mat_idx is not None:
        for sx in (-1.0, 1.0):
            for sz in (-1.0, 1.0):
                bc = (origin + right * (lc_x + sx * (hw + frame_t * 0.5))
                      + fwd * (lc_y - depth * 0.5)
                      + up * (lc_z + sz * (hh + frame_t * 0.5)))
                _add_hex_bolt(bm, bc, -fwd, r=0.0032, h=0.0020, mat_idx=bolt_mat_idx)


def _add_lofted_rings(bm, ring_list, mat_idx=0, cap_ends=True):
    rings = [[bm.verts.new(Vector(p)) for p in r] for r in ring_list]
    n_s = len(rings[0])
    faces = []
    for i in range(len(rings) - 1):
        rA, rB = rings[i], rings[i + 1]
        for k in range(n_s):
            nk = (k + 1) % n_s
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = mat_idx
            faces.append(f)
    if cap_ends:
        f0 = bm.faces.new(list(reversed(rings[0])))
        f1 = bm.faces.new(rings[-1])
        f0.material_index = mat_idx
        f1.material_index = mat_idx
        faces.extend([f0, f1])
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    _apply_box_uv(bm, scale=2.2, faces=faces)
    return faces


# ==============================================================================
# 4. HULL STRUCTURE: OVERHEAD AMBER LOUVERED HEADER, ANGLED A-PILLARS & ROOF
# ==============================================================================

def _build_hull_structure(mats):
    # Mat indices:
    # 0=dark_alloy, 1=brushed_beskar, 2=bluegrey_hull, 3=molded_plastic,
    # 4=rubber_grip, 5=neon_orange, 6=amber_lamp,
    # 7=led_white, 8=led_amber, 9=led_blue, 10=led_red
    obj = _new_mesh_obj("Gauntlet_Hull_Structure", [
        mats["dark_alloy"], mats["brushed_beskar"], mats["bluegrey_hull"],
        mats["molded_plastic"], mats["rubber_grip"], mats["neon_orange"],
        mats["amber_lamp"], mats["led_white"], mats["led_amber"],
        mats["led_blue"], mats["led_red"],
    ])
    bm = bmesh.new()
    ovh_hud = {}

    # ------------------------------------------------------------------
    # 1. SIGNATURE MANDALORIAN OVERHEAD VIEWPORT HEADER BAR (Ref 4 & Ref 3!)
    #    STRICTLY ZERO center vertical struts!
    #    Bottom lip at y=0.86..1.06, z >= +0.405 -> v_deg >= +24.8 deg (> +23.0 deg!)
    #    Hero glowing amber-gold louvered vent lamp sits 100% UNOBSTRUCTED dead center
    #    at top of 66 deg POV, flanked by pinpoint cool-white/amber/blue LEDs!
    # ------------------------------------------------------------------
    # Main wide horizontal dark-alloy header brow spanning A-pillar to A-pillar (cleanly behind lamp y>=0.89!)
    hdr_o, hdr_r, hdr_u, hdr_f = _make_panel_frame((0.0, 0.985, 0.502), yaw_deg=0.0, pitch_deg=-8.0)
    _add_trapezoid_prism(bm, hdr_o, hdr_r, hdr_u, hdr_f,
                         w_bot=1.52, w_top=1.40, depth=0.19, height=0.104,
                         bevel_w=0.010, bevel_segs=2, mat_idx=0)
    # Forward dark rubber viewport upper seal lip
    _add_bevel_box_frame(bm, hdr_o, hdr_r, hdr_u, hdr_f, (0.0, 0.088, -0.042),
                         (1.48, 0.030, 0.022), bevel_w=0.004, bevel_segs=1, mat_idx=4)
    # Thin horizontal dark-alloy lower brow fascia rail spanning left & right of center lamp
    for sx in (-1.0, 1.0):
        _add_bevel_box_frame(bm, hdr_o, hdr_r, hdr_u, hdr_f, (sx * 0.42, -0.098, -0.034),
                             (0.56, 0.044, 0.046), bevel_w=0.005, bevel_segs=1, mat_idx=0)
        _add_bevel_box_frame(bm, hdr_o, hdr_r, hdr_u, hdr_f, (sx * 0.42, -0.121, -0.052),
                             (0.52, 0.006, 0.004), 0.001, 1, 1)

    # HERO CENTER GLOWING WARM AMBER-GOLD SLOTTED OVERHEAD VENT LAMP (EXACT Ref 4 & Ref 3!)
    # Sits proudly forward & 100% unobstructed at (0.0, 0.858, 0.442), pitch = -28 deg -> v_ndc ~ +0.73..+0.85!
    # Lowest edge z = 0.410 at y = 0.844 -> atan2(0.410, 0.844) = +25.9 deg (100% outside Clear Combat Window!)
    vl_o, vl_r, vl_u, vl_f = _make_panel_frame((0.0, 0.858, 0.442), yaw_deg=0.0, pitch_deg=-28.0)
    # Outer chamfered trapezoidal dark-alloy vent bezel shroud
    outer_poly = [(-0.132, -0.036), (0.132, -0.036), (0.100, 0.038), (-0.100, 0.038)]
    _add_extruded_poly_frame(bm, vl_o, vl_r, vl_u, vl_f, outer_poly, 0.002, 0.068,
                             bevel_w=0.004, bevel_segs=2, mat_idx=0)
    # Recessed glossy dark-ABS inner bezel collar
    mid_poly = [(-0.116, -0.028), (0.116, -0.028), (0.088, 0.030), (-0.088, 0.030)]
    _add_extruded_poly_frame(bm, vl_o, vl_r, vl_u, vl_f, mid_poly, -0.003, 0.014,
                             bevel_w=0.002, bevel_segs=1, mat_idx=3)
    # Glowing warm golden-amber inner diffuser backplate (bright luminous core!)
    glow_poly = [(-0.108, -0.023), (0.108, -0.023), (0.082, 0.025), (-0.082, 0.025)]
    _add_extruded_poly_frame(bm, vl_o, vl_r, vl_u, vl_f, glow_poly, -0.006, 0.005,
                             bevel_w=0.001, bevel_segs=1, mat_idx=6)
    # Crisp glowing trapezoidal amber-gold neon rim outline tracing the vent housing (Ref 4!)
    rim_pts_local = [(-0.112, -0.025), (0.112, -0.025), (0.085, 0.027), (-0.085, 0.027)]
    rim_world = [vl_o + vl_r * px + vl_f * (-0.011) + vl_u * pz for px, pz in rim_pts_local]
    _add_swept_tube(bm, _round_polyline(rim_world, corner_r=0.005, arc_steps=2, closed=True),
                    radius=0.0030, segs=24, mat_idx=6, closed=True)
    # 5 Individual Beveled Dark-Alloy & Brushed-Beskar Horizontal Louver Fins across the glowing cavity!
    for li in range(5):
        frac = li / 4.0
        lz = -0.018 + frac * 0.036
        lw = 0.214 - frac * 0.044
        _add_bevel_box_frame(bm, vl_o, vl_r, vl_u, vl_f, (0.0, -0.013, lz),
                             (lw, 0.012, 0.0030), bevel_w=0.0007, bevel_segs=1, mat_idx=0)
        _add_bevel_box_frame(bm, vl_o, vl_r, vl_u, vl_f, (0.0, -0.018, lz),
                             (lw - 0.008, 0.003, 0.0015), bevel_w=0.0003, bevel_segs=1, mat_idx=1)
    # Twin thin vertical beskar tie-rods stabilizing the louver slats (Ref 4!)
    for rx in (-0.040, 0.040):
        _add_bevel_box_frame(bm, vl_o, vl_r, vl_u, vl_f, (rx, -0.014, 0.001),
                             (0.0032, 0.009, 0.046), bevel_w=0.0006, bevel_segs=1, mat_idx=1)
    # 4 corner machined beskar hex bolts on vent shroud
    for px, pz in [(-0.120, -0.030), (0.120, -0.030), (0.092, 0.032), (-0.092, 0.032)]:
        _add_hex_bolt(bm, vl_o + vl_r * px + vl_f * (-0.002) + vl_u * pz, -vl_f, r=0.0028, h=0.0018, mat_idx=1)

    # FLANKING OVERHEAD ILLUMINATED LED ANNUNCIATOR STRIPS (GNT_OVERHEAD, Ref 4 top!)
    for sx in (-1.0, 1.0):
        st_o, st_r, st_u, st_f = _make_panel_frame((sx * 0.305, 0.858, 0.432),
                                                   yaw_deg=sx * 5.0, pitch_deg=-22.0)
        # Molded dark-ABS recessed bar housing
        _add_bevel_box_frame(bm, st_o, st_r, st_u, st_f, (0.0, 0.014, 0.0),
                             (0.288, 0.028, 0.050), bevel_w=0.0035, bevel_segs=1, mat_idx=3)
        _add_recessed_bezel(bm, st_o, st_r, st_u, st_f, 0.0, -0.001, 0.0, 0.266, 0.038,
                            frame_t=0.006, depth=0.010, mat_idx=0, bolt_mat_idx=1)
        # Exact 7.333:1 HUD quad (0.264 x 0.036 m!)
        ovh_hud[f"GNT_OVERHEAD_{'L' if sx < 0 else 'R'}"] = (
            st_o + st_f * (-0.003), st_r, st_u, -st_f, 0.264, 0.036
        )
        # Row of crisp pinpoint physical 3D clearcoat LED jewels directly beneath the strip (Ref 4!)
        led_seq = (9, 7, 7, 8, 7, 9, 8, 7, 8) if sx < 0 else (8, 7, 8, 9, 7, 8, 7, 7, 9)
        for ji, jmat in enumerate(led_seq):
            jx = -0.112 + ji * 0.028
            _add_bevel_box_frame(bm, st_o, st_r, st_u, st_f, (jx, -0.008, -0.027),
                                 (0.012, 0.006, 0.0055), bevel_w=0.0008, bevel_segs=1, mat_idx=jmat)

    # ------------------------------------------------------------------
    # 2. SWEEPING ANGLED PORT & STARBOARD A-PILLARS + RECESSED ANNUNCIATOR POCKETS (Ref 1!)
    #    Strictly outside +-17 deg H (at +-40..48 deg H!) framing wide panoramic side windows!
    # ------------------------------------------------------------------
    for sx in (-1.0, 1.0):
        # Sweeping angled A-pillar leaning cleanly inward & slightly forward
        p_bot = Vector((sx * 0.87, 0.78, -0.235))   # h_deg = +-48.1 deg
        p_mid = Vector((sx * 0.79, 0.82,  0.105))
        p_top = Vector((sx * 0.71, 0.86,  0.445))   # h_deg = +-39.5 deg
        _add_swept_chamfer_beam(bm, [p_bot, p_mid, p_top], 0.088, 0.106, mat_idx=0)
        # Outer Nite Owls blue-grey hull fairing flange along exterior face of A-pillar
        _add_swept_chamfer_beam(bm, [
            p_bot + Vector((sx * 0.038, 0.018, 0.0)),
            p_mid + Vector((sx * 0.038, 0.018, 0.0)),
            p_top + Vector((sx * 0.038, 0.018, 0.0)),
        ], 0.036, 0.068, mat_idx=2)
        # Inner dark rubber viewport gasket
        _add_swept_chamfer_beam(bm, [
            p_bot + Vector((-sx * 0.040, 0.022, 0.0)),
            p_mid + Vector((-sx * 0.040, 0.022, 0.0)),
            p_top + Vector((-sx * 0.040, 0.022, 0.0)),
        ], 0.020, 0.022, mat_idx=4)
        # Brushed-beskar machined structural clamp collars on A-pillar
        for frac in (0.20, 0.82):
            cp = p_bot.lerp(p_top, frac) + Vector((-sx * 0.028, -0.022, 0.0))
            _add_bevel_box_frame(bm, cp, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                                 (0.0, 0.0, 0.0), (0.036, 0.058, 0.020), 0.003, 1, 1)

        # EMBEDDED VERTICAL GLOWING AMBER/BLUE/WHITE ANNUNCIATOR POCKET ON A-PILLAR (EXACT Ref 1!)
        ap_pt = p_bot.lerp(p_top, 0.46) + Vector((-sx * 0.022, -0.030, 0.0))
        ap_o, ap_r, ap_u, ap_f = _make_panel_frame(ap_pt, yaw_deg=sx * 52.0, pitch_deg=-8.0)
        # Recessed beveled dark-alloy outer pocket bezel
        _add_bevel_box_frame(bm, ap_o, ap_r, ap_u, ap_f, (0.0, 0.016, 0.0),
                             (0.066, 0.032, 0.196), bevel_w=0.005, bevel_segs=2, mat_idx=0)
        # Glossy molded dark-ABS recessed pocket face
        _add_bevel_box_frame(bm, ap_o, ap_r, ap_u, ap_f, (0.0, 0.002, 0.0),
                             (0.046, 0.012, 0.168), bevel_w=0.002, bevel_segs=1, mat_idx=3)
        # Brushed-beskar vertical accent rails flanking pocket
        for rx in (-0.025, 0.025):
            _add_bevel_box_frame(bm, ap_o, ap_r, ap_u, ap_f, (rx, -0.002, 0.0),
                                 (0.004, 0.008, 0.162), 0.001, 1, 1)
        # Vertical glowing amber, cobalt-blue, and cool-white recessed annunciator bars (Ref 1!)
        ap_leds = [
            (0.064, 0.022, 0.012, 8),   # amber bar
            (0.042, 0.016, 0.010, 8),   # amber block
            (0.018, 0.024, 0.012, 9),   # cobalt blue bar
            (-0.004, 0.014, 0.010, 7),  # cool white pip
            (-0.026, 0.022, 0.012, 8),  # amber bar
            (-0.048, 0.018, 0.010, 9),  # cobalt blue pip
            (-0.068, 0.024, 0.012, 7),  # cool white bar
        ]
        for lz, lw, lh, lmat in ap_leds:
            _add_bevel_box_frame(bm, ap_o, ap_r, ap_u, ap_f, (0.0, -0.006, lz),
                                 (lw, 0.008, lh), bevel_w=0.0012, bevel_segs=1, mat_idx=lmat)

        # Upper panoramic side window rail sweeping cleanly from A-pillar back to aft C-pillar!
        f_top = Vector((sx * 0.66, 1.04, 0.505))
        c_top = Vector((sx * 0.74, -0.26, 0.495))
        c_mid = Vector((sx * 0.86, -0.60, 0.140))
        c_bot = Vector((sx * 0.96, -0.94, -0.235))
        _add_swept_chamfer_beam(bm, [f_top, p_top, c_top], 0.074, 0.082, mat_idx=0)
        # Sleek Mandalorian aft-sloped panoramic side window C-pillar (EXACT Ref 1 background!)
        _add_swept_chamfer_beam(bm, [c_top, c_mid, c_bot], 0.096, 0.110, mat_idx=0)
        _add_swept_chamfer_beam(bm, [
            c_top + Vector((sx * 0.036, -0.020, 0.0)),
            c_mid + Vector((sx * 0.036, -0.020, 0.0)),
            c_bot + Vector((sx * 0.036, -0.020, 0.0)),
        ], 0.042, 0.072, mat_idx=2)

        # Forward nose brow corner rail tying A-pillar cleanly to nose lip (y=0.78..1.06, z <= -0.23!)
        f_bot = Vector((sx * 0.78, 1.06, -0.232))
        _add_swept_chamfer_beam(bm, [f_bot, p_bot], 0.066, 0.070, mat_idx=0)

        # Side upper ceiling LED annunciator strip right above side window (EXACT Ref 1 & Ref 3!)
        su_o, su_r, su_u, su_f = _make_panel_frame((sx * 0.67, 0.24, 0.478),
                                                   yaw_deg=sx * 86.0, pitch_deg=-18.0)
        _add_bevel_box_frame(bm, su_o, su_r, su_u, su_f, (0.0, 0.012, 0.0),
                             (0.46, 0.024, 0.038), bevel_w=0.003, bevel_segs=1, mat_idx=3)
        side_top_leds = (9, 8, 7, 7, 8, 7, 9, 8, 7, 8)
        for ki, km in enumerate(side_top_leds):
            kx = -0.19 + ki * 0.042
            _add_bevel_box_frame(bm, su_o, su_r, su_u, su_f, (kx, -0.004, 0.0),
                                 (0.014, 0.007, 0.010), 0.001, 1, km)

        # Watertight upper roof corner haunches closing gap above A-pillar & forward brow
        _add_bevel_box_frame(bm, Vector((sx * 0.62, 0.84, 0.575)),
                             Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.36, 0.50, 0.12), bevel_w=0.008, bevel_segs=1, mat_idx=0)

    # ------------------------------------------------------------------
    # 3. ENCLOSED MANDALORIAN OVERHEAD CEILING DECK, STRUCTURAL RIBS & CONDUITS
    #    Compact watertight roof: y in [-1.32 .. +1.08], |x| <= 0.84
    # ------------------------------------------------------------------
    ceil_o, ceil_r, ceil_u, ceil_f = _make_panel_frame((0.0, -0.12, 0.625), 0.0, 0.0)
    _add_bevel_box_frame(bm, ceil_o, ceil_r, ceil_u, ceil_f, (0.0, 0.0, 0.025),
                         (1.56, 2.42, 0.070), bevel_w=0.008, bevel_segs=1, mat_idx=0)
    # Recessed armored dorsal spine channel running front-to-back along ceiling
    _add_bevel_box_frame(bm, ceil_o, ceil_r, ceil_u, ceil_f, (0.0, -0.18, -0.022),
                         (0.42, 1.88, 0.036), bevel_w=0.008, bevel_segs=1, mat_idx=0)
    # Faceted transverse Mandalorian roof ribs & side haunch arches
    for ry in (0.44, -0.04, -0.52, -1.00, -1.26):
        _add_bevel_box_frame(bm, Vector((0.0, ry, 0.580)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (1.46, 0.088, 0.068), bevel_w=0.008, bevel_segs=1, mat_idx=0)
        for sx in (-1.0, 1.0):
            _add_swept_chamfer_beam(bm, [
                Vector((sx * 0.56, ry, 0.600)),
                Vector((sx * 0.74, ry, 0.465)),
            ], 0.076, 0.084, mat_idx=0)
    # Recessed overhead Mandalorian ceiling diffused cabin lamps (behind pilot)
    for ly in (-0.28, -0.76):
        _add_bevel_box_frame(bm, Vector((0.0, ly, 0.585)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.34, 0.24, 0.016), 0.003, 1, 3)
        for sx in (-1.0, 1.0):
            _add_bevel_box_frame(bm, Vector((sx * 0.105, ly, 0.576)),
                                 Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                                 (0.0, 0.0, 0.0), (0.042, 0.175, 0.007), 0.001, 1, 7)
    # Twin machined brushed-beskar hydraulic ceiling conduits + saddle clamps
    for sx in (-1.0, 1.0):
        for off_x in (0.26, 0.32):
            _add_cylinder(bm, Vector((sx * off_x, 0.72, 0.574)), Vector((sx * off_x, -1.26, 0.574)),
                          0.010, 0.010, segs=24, mat_idx=1)
            for cy in (0.20, -0.28, -0.76):
                _add_cylinder(bm, Vector((sx * off_x, cy - 0.012, 0.574)), Vector((sx * off_x, cy + 0.012, 0.574)),
                              0.014, 0.014, segs=24, bevel_caps=0.001, mat_idx=0)

    _finish_bm(bm, obj, smooth=True)
    return obj, ovh_hud


# ==============================================================================
# 5. HERO MANDALORIAN TRAPEZOIDAL COMMAND CONSOLE, NEON PIPES, MONITORS & STICKS
# ==============================================================================

def _build_ergonomic_joystick(bm, base_x, base_y, base_z, side,
                              mat_dark=0, mat_beskar=1, mat_plas=2,
                              mat_rubber=3, mat_trigger=6, mat_amber=8, mat_red=10):
    # Sculpted Twin Mandalorian Fighter Joystick with Glossy Crimson Forward Trigger (Ref 1!)
    bc = Vector((base_x, base_y, base_z))
    r_v = Vector((1.0, 0.0, 0.0))
    u_v = Vector((0.0, 0.0, 1.0))
    f_v = Vector((0.0, 1.0, 0.0))

    # 1. Stepped octagonal pedestal base plate with corner hex bolts & status LEDs
    _add_bevel_box_frame(bm, bc, r_v, u_v, f_v, (0.0, 0.0, -0.028),
                         (0.118, 0.138, 0.044), bevel_w=0.008, bevel_segs=2, mat_idx=mat_dark)
    _add_bevel_box_frame(bm, bc, r_v, u_v, f_v, (0.0, -0.004, -0.004),
                         (0.098, 0.112, 0.012), bevel_w=0.003, bevel_segs=1, mat_idx=mat_plas)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            _add_hex_bolt(bm, bc + Vector((sx * 0.044, sy * 0.048, 0.002)), u_v, r=0.0028, h=0.0018, mat_idx=mat_beskar)
    # Front base indicator micro-LEDs
    for pi, pm in enumerate((mat_amber, mat_amber, mat_red)):
        _add_bevel_box_frame(bm, bc, r_v, u_v, f_v, (-0.022 + pi * 0.022, -0.056, -0.002),
                             (0.009, 0.006, 0.005), 0.0008, 1, pm)

    # 2. Machined brushed-beskar gimbal clamp collar ring (28 segs!)
    _add_ring_bezel(bm, bc + Vector((0.0, 0.0, 0.008)), u_v, 0.030, 0.041, 0.014, segs=28, mat_idx=mat_beskar)

    # 3. Corrugated Matte-Rubber Dust Boot (7 concentric sculpted bellows ribs, 28 segs!)
    boot_rings = []
    n_s = 28
    bellow_prof = [
        (0.010, 0.032), (0.017, 0.025), (0.024, 0.030),
        (0.031, 0.022), (0.038, 0.027), (0.045, 0.019),
        (0.052, 0.023), (0.059, 0.015), (0.065, 0.018),
        (0.071, 0.013),
    ]
    for bz, rad in bellow_prof:
        ring = []
        for k in range(n_s):
            a = 2.0 * math.pi * k / n_s
            ring.append(bc + Vector((math.cos(a) * rad, math.sin(a) * rad, bz)))
        boot_rings.append(ring)
    _add_lofted_rings(bm, boot_rings, mat_idx=mat_rubber, cap_ends=True)

    # 4. Machined brushed-beskar shaft collar & neck
    _add_cylinder(bm, bc + Vector((0.0, 0.0, 0.068)), bc + Vector((0.0, 0.0, 0.092)),
                  0.0135, 0.0125, segs=24, bevel_caps=0.0014, mat_idx=mat_beskar)
    _add_ring_bezel(bm, bc + Vector((0.0, 0.0, 0.088)), u_v, 0.012, 0.018, 0.009, segs=24, mat_idx=mat_beskar)

    # 5. Sculpted Ergonomic Contoured Matte-Black Pistol Grip (Lofted organic cross-sections, 28 segs!)
    # Tilts slightly aft (-Y) toward pilot's hand & slightly inward for authentic fighter ergonomics!
    grip_stations = [
        # (offset_y, offset_z, rx, ry, back_bulge)
        ( 0.000, 0.092, 0.016, 0.020, 0.000),
        (-0.004, 0.102, 0.022, 0.028, -0.006),  # sculpted lower palm shelf flange
        (-0.005, 0.114, 0.017, 0.022, -0.002),
        (-0.008, 0.128, 0.016, 0.021,  0.001),  # finger groove 1
        (-0.011, 0.142, 0.017, 0.022,  0.002),  # finger ridge
        (-0.013, 0.156, 0.016, 0.021,  0.001),  # finger groove 2
        (-0.015, 0.170, 0.018, 0.024,  0.000),  # upper thumb neck
        (-0.012, 0.184, 0.022, 0.029,  0.004),  # flared fighter head pod
        (-0.009, 0.194, 0.020, 0.026,  0.003),  # top crown bevel
        (-0.009, 0.199, 0.014, 0.018,  0.002),
    ]
    grip_rings = []
    for oy, oz, rx, ry, bb in grip_stations:
        ring = []
        for k in range(n_s):
            a = 2.0 * math.pi * k / n_s
            ca, sa = math.cos(a), math.sin(a)
            # Slight asymmetric contour: deeper forward finger curve & sculpted back palm swell
            py = sa * ry + (bb if sa < 0.0 else 0.0)
            px = ca * rx + side * 0.002 * (oz - 0.092) / 0.10
            ring.append(bc + Vector((px, oy + py, oz)))
        grip_rings.append(ring)
    _add_lofted_rings(bm, grip_rings, mat_idx=mat_plas, cap_ends=True)

    # Rubber side grip traction inlay ribs along outer cheek
    for gi in range(4):
        gz = 0.118 + gi * 0.013
        gy = -0.006 - gi * 0.0024
        _add_bevel_box_frame(bm, bc + Vector((side * 0.0165, gy, gz)), r_v, u_v, f_v,
                             (0.0, 0.0, 0.0), (0.004, 0.022, 0.0065), 0.001, 1, mat_rubber)

    # 6. ICONIC GLOSSY CRIMSON-RED FORWARD FIRING TRIGGER (EXACT Ref 1 HERO DETAIL!)
    tr_o, tr_r, tr_u, tr_f = _make_panel_frame(bc + Vector((0.0, 0.018, 0.158)), yaw_deg=0.0, pitch_deg=-16.0)
    # Molded trigger guard shroud + bold curved glossy crimson trigger blade (clearly visible in Ref 1!)
    _add_bevel_box_frame(bm, tr_o, tr_r, tr_u, tr_f, (0.0, -0.004, 0.013),
                         (0.014, 0.015, 0.012), 0.002, 1, mat_beskar)
    trig_poly = [(-0.005, -0.022), (0.013, -0.016), (0.017, 0.004), (0.009, 0.019), (-0.005, 0.016), (-0.001, -0.002)]
    tr_pts_l = [tr_o + tr_f * px + tr_u * pz - tr_r * 0.0068 for px, pz in trig_poly]
    tr_pts_r = [tr_o + tr_f * px + tr_u * pz + tr_r * 0.0068 for px, pz in trig_poly]
    prev_f = set(bm.faces)
    vl = [bm.verts.new(p) for p in tr_pts_l]
    vr = [bm.verts.new(p) for p in tr_pts_r]
    bm.faces.new(list(reversed(vl)))
    bm.faces.new(vr)
    for i in range(len(trig_poly)):
        ni = (i + 1) % len(trig_poly)
        bm.faces.new((vl[i], vl[ni], vr[ni], vr[i]))
    new_tf = [f for f in bm.faces if f not in prev_f]
    bmesh.ops.recalc_face_normals(bm, faces=new_tf)
    edges_t = list({e for f in new_tf for e in f.edges})
    bmesh.ops.bevel(bm, geom=edges_t, offset=0.0018, segments=2, profile=0.5, affect="EDGES", clamp_overlap=True)
    for f in bm.faces:
        if f not in prev_f:
            f.material_index = mat_trigger

    # 7. Upper Fighter Grip Head: Thumb Castle Hat Switch, Brushed-Beskar Collar & Weapon Pickle Button
    hd_c = bc + Vector((0.0, -0.011, 0.194))
    _add_bevel_box_frame(bm, hd_c, r_v, u_v, f_v, (0.0, 0.0, 0.0),
                         (0.036, 0.044, 0.018), bevel_w=0.004, bevel_segs=2, mat_idx=mat_plas)
    # 4-way fluted thumb castle hat switch on pilot-facing upper slope
    hat_c = hd_c + Vector((-side * 0.006, -0.018, 0.008))
    hat_n = Vector((0.0, -0.78, 0.62)).normalized()
    _add_cylinder(bm, hat_c - hat_n * 0.006, hat_c + hat_n * 0.005, 0.0055, 0.0050, segs=24, mat_idx=mat_beskar)
    _add_cylinder(bm, hat_c + hat_n * 0.004, hat_c + hat_n * 0.010, 0.0088, 0.0096, segs=24, bevel_caps=0.0012, mat_idx=mat_plas)
    # Glossy crimson secondary weapon pickle button on top crown
    pk_c = hd_c + Vector((side * 0.008, 0.004, 0.010))
    _add_ring_bezel(bm, pk_c, u_v, 0.0048, 0.0072, 0.005, segs=24, mat_idx=mat_beskar)
    _add_cylinder(bm, pk_c, pk_c + u_v * 0.006, 0.0046, 0.0042, segs=24, bevel_caps=0.001, mat_idx=mat_trigger)
    # Side amber thumb selector button
    sb_c = hd_c + Vector((-side * 0.019, -0.002, -0.002))
    _add_cylinder(bm, sb_c, sb_c + Vector((-side * 0.006, 0.0, 0.0)), 0.0048, 0.0042, segs=24, mat_idx=mat_amber)


def _build_flight_console(mats):
    # Mat indices:
    # 0=dark_alloy, 1=brushed_beskar, 2=molded_plastic, 3=rubber_grip,
    # 4=neon_orange, 5=amber_lamp, 6=red_trigger,
    # 7=led_white, 8=led_amber, 9=led_blue, 10=led_red
    obj = _new_mesh_obj("Gauntlet_Flight_Console", [
        mats["dark_alloy"], mats["brushed_beskar"], mats["molded_plastic"],
        mats["rubber_grip"], mats["neon_orange"], mats["amber_lamp"],
        mats["red_trigger"], mats["led_white"], mats["led_amber"],
        mats["led_blue"], mats["led_red"],
    ])
    bm = bmesh.new()
    hud_specs = {}

    # ------------------------------------------------------------------
    # A. MAIN WIDE TRAPEZOIDAL MANDALORIAN COMMAND CONSOLE BODY (Ref 4!)
    #    Centered at y = 0.810, z = -0.228, pitch = +16 deg.
    #    Top armor ridge + notched blocks strictly <= -7.5 deg V (ZERO Clear Combat violations!)
    # ------------------------------------------------------------------
    co, cr, cu, cf = _make_panel_frame((0.0, 0.810, -0.228), yaw_deg=0.0, pitch_deg=16.0)

    # Full-width beveled trapezoidal armored main console silhouette (exact Ref 4 profile!)
    # Local 2D coordinates in (right, up) plane of the 16-deg pitched console face:
    # Top flat center ridge: x in [-0.255..+0.255], z_loc = +0.098
    # Sloped shoulders: dropping cleanly out to x = +-0.585, z_loc = -0.022
    # Outer vertical cheeks down to z_loc = -0.130
    main_trap_2d = [
        (-0.585, -0.132),
        ( 0.585, -0.132),
        ( 0.585, -0.028),
        ( 0.258,  0.096),
        (-0.258,  0.096),
        (-0.585, -0.028),
    ]
    _add_extruded_poly_frame(bm, co, cr, cu, cf, main_trap_2d, 0.012, 0.235,
                             bevel_w=0.010, bevel_segs=2, mat_idx=0)

    # Stepped recessed inner face plate slightly forward for layered Mandalorian armor depth
    inner_trap_2d = [
        (-0.562, -0.118),
        ( 0.562, -0.118),
        ( 0.562, -0.032),
        ( 0.250,  0.084),
        (-0.250,  0.084),
        (-0.562, -0.032),
    ]
    _add_extruded_poly_frame(bm, co, cr, cu, cf, inner_trap_2d, 0.002, 0.020,
                             bevel_w=0.004, bevel_segs=1, mat_idx=0)

    # Lower structural dark-alloy base skirt strictly BEHIND lower sub-consoles (y = 0.78..1.04!)
    _add_bevel_box_frame(bm, Vector((0.0, 0.91, -0.56)),
                         Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (1.16, 0.26, 0.42), bevel_w=0.012, bevel_segs=1, mat_idx=0)
    # Forward-sloped under-dash knee panel recessed cleanly behind GNT_LOWER_L & GNT_LOWER_R
    _add_bevel_box_frame(bm, Vector((0.0, 0.765, -0.51)),
                         Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (1.08, 0.14, 0.24), bevel_w=0.010, bevel_segs=1, mat_idx=0)

    # Forward glare-shield deck apron stretching smoothly behind console to nose lip (y <= 1.08)
    gs_o, gs_r, gs_u, gs_f = _make_panel_frame((0.0, 0.96, -0.175), 0.0, 6.0)
    _add_trapezoid_prism(bm, gs_o, gs_r, gs_u, gs_f, w_bot=1.50, w_top=1.34, depth=0.22, height=0.068,
                         bevel_w=0.008, bevel_segs=2, mat_idx=0)

    # ------------------------------------------------------------------
    # B. ICONIC NOTCHED MANDALORIAN ARMOR BLOCKS / LOUVER TEETH ALONG TOP RIDGE (Ref 4!)
    #    8 crisp individually beveled rectangular armor blocks across the flat center top
    #    + 5 stepped angled armor teeth marching FLUSH down EACH sloped console shoulder!
    #    Top surface stays strictly <= -7.5 deg V everywhere!
    # ------------------------------------------------------------------
    # 1. Flat center brow: 8 individually chamfered dark-alloy teeth with dark recessed slots
    for ti in range(8):
        tx = -0.224 + ti * 0.064
        tw = 0.048 if ti not in (3, 4) else 0.052
        _add_bevel_box_frame(bm, co, cr, cu, cf, (tx, 0.072, 0.104),
                             (tw, 0.142, 0.018), bevel_w=0.0032, bevel_segs=2, mat_idx=0)
        if ti < 7:
            _add_bevel_box_frame(bm, co, cr, cu, cf, (tx + 0.032, 0.058, 0.098),
                                 (0.008, 0.095, 0.006), bevel_w=0.001, bevel_segs=1, mat_idx=1)

    # 2. Sloped left & right shoulder armor teeth hugging EXACT downward-outward console slope!
    for sx in (-1.0, 1.0):
        p_in_w = co + cr * (sx * 0.258) + cu * 0.096
        p_out_w = co + cr * (sx * 0.585) + cu * (-0.028)
        sh_vec_w = p_out_w - p_in_w
        sh_len = sh_vec_w.length
        sh_right = sh_vec_w.normalized()
        sh_up = cf.cross(sh_right).normalized()
        if sh_up.dot(cu) < 0.0:
            sh_up = -sh_up
        # Continuous chamfered upper shoulder armor rail seated 100% flush along sloped brow
        _add_bevel_box_frame(bm, p_in_w, sh_right, sh_up, cf, (sh_len * 0.5, 0.070, 0.003),
                             (sh_len - 0.008, 0.144, 0.012), bevel_w=0.003, bevel_segs=1, mat_idx=0)
        # 5 individually beveled notched armor blocks marching flush down the sloped shoulder
        for si in range(5):
            dist = 0.044 + si * 0.064
            _add_bevel_box_frame(bm, p_in_w, sh_right, sh_up, cf, (dist, 0.068, 0.012),
                                 (0.048, 0.130, 0.015), bevel_w=0.003, bevel_segs=2, mat_idx=0)
            if si < 4:
                _add_bevel_box_frame(bm, p_in_w, sh_right, sh_up, cf, (dist + 0.032, 0.056, 0.008),
                                     (0.007, 0.090, 0.005), 0.001, 1, 1)

    # ------------------------------------------------------------------
    # C. WIDE RECESSED CENTRAL TACTICAL DISPLAY (GNT_CENTER_MAIN, Ref 4 Hero!)
    #    Exact 3.000:1 aspect ratio: 0.384m x 0.128m, recessed deeply behind dark ABS bezel
    #    flanked by iconic angled Mandalorian structural divider ribs!
    # ------------------------------------------------------------------
    # Molded glossy dark-ABS recessed main display housing & bezel (catches crisp Fresnel glare!)
    _add_recessed_bezel(bm, co, cr, cu, cf, 0.0, -0.003, 0.004, 0.388, 0.132,
                        frame_t=0.010, depth=0.022, mat_idx=2, bolt_mat_idx=1)
    # Brushed-beskar precision horizontal accent bars top & bottom of center bay
    for sz in (-0.072, 0.080):
        _add_bevel_box_frame(bm, co, cr, cu, cf, (0.0, -0.014, sz),
                             (0.402, 0.006, 0.0042), 0.0008, 1, 1)
    # Subtle lower center indicator lip with glowing amber/white micro-pips (Ref 4!)
    _add_bevel_box_frame(bm, co, cr, cu, cf, (0.0, -0.010, -0.092),
                         (0.396, 0.022, 0.026), bevel_w=0.004, bevel_segs=1, mat_idx=2)
    for pi, pm in enumerate((8, 7, 8, 9, 7, 8, 8, 7, 9, 8, 7, 8)):
        px = -0.165 + pi * 0.030
        _add_bevel_box_frame(bm, co, cr, cu, cf, (px, -0.022, -0.092),
                             (0.010, 0.005, 0.006), 0.0008, 1, pm)

    # GNT_CENTER_MAIN HUD quad: exact 3.000:1 (0.384 x 0.128 m)
    hud_specs["GNT_CENTER_MAIN"] = (
        co + cf * (-0.005) + cu * 0.004,
        cr, cu, -cf, 0.384, 0.128
    )

    # TWO HEAVY ANGLED MANDALORIAN STRUCTURAL FLANK RIBS DIVIDING CENTER SCREEN FROM WINGS (Ref 4!)
    for sx in (-1.0, 1.0):
        p_rib_bot = co + cr * (sx * 0.228) + cf * (-0.014) + cu * (-0.126)
        p_rib_top = co + cr * (sx * 0.204) + cf * (-0.010) + cu * ( 0.084)
        _add_swept_chamfer_beam(bm, [p_rib_bot, p_rib_top], 0.026, 0.032, mat_idx=0)
        # Thin machined brushed-beskar edge trim strip highlighting the angled Mandalorian rib!
        _add_swept_chamfer_beam(bm, [
            p_rib_bot - cf * 0.015,
            p_rib_top - cf * 0.015,
        ], 0.006, 0.006, mat_idx=1)
        # Top & bottom machined hex fasteners on each rib
        for frac in (0.12, 0.50, 0.88):
            bp = p_rib_bot.lerp(p_rib_top, frac) - cf * 0.016
            _add_hex_bolt(bm, bp, -cf, r=0.0030, h=0.0018, mat_idx=1)

    # ------------------------------------------------------------------
    # D. SIGNATURE GLOWING ORANGE-RED NEON TRIM LIGHT PIPES + SYMMETRIC
    #    ILLUMINATED SWITCH WINGS (GNT_WING_L, GNT_WING_R) + AMBER TRIANGLE
    #    WARNING INDICATORS & VERTICAL COOLING VENTS (EXACT Ref 4!)
    # ------------------------------------------------------------------
    for sx in (-1.0, 1.0):
        # 1. Outer sweeping upper-brow glowing ORANGE-RED NEON LIGHT PIPE tracing
        #    above the center flank corner and down the sloped trapezoidal wing shoulder (Ref 4!)
        brow_neon_2d = [
            (sx * 0.214,  0.076),
            (sx * 0.256,  0.076),
            (sx * 0.452,  0.002),
            (sx * 0.548, -0.034),
            (sx * 0.548, -0.098),
        ]
        # Dark recessed ABS mounting channel directly behind neon pipe so glow pops vividly!
        brow_ch_pts = [co + cr * px + cf * (-0.002) + cu * pz for px, pz in brow_neon_2d]
        _add_swept_tube(bm, _round_polyline(brow_ch_pts, corner_r=0.008, arc_steps=3),
                        radius=0.0068, segs=24, mat_idx=2)
        brow_glow_pts = [co + cr * px + cf * (-0.009) + cu * pz for px, pz in brow_neon_2d]
        _add_swept_tube(bm, _round_polyline(brow_glow_pts, corner_r=0.008, arc_steps=3),
                        radius=0.0038, segs=24, mat_idx=4)

        # 2. Closed Trapezoidal Glowing ORANGE-RED NEON WING FRAME tightly enclosing
        #    each illuminated white/amber/blue switch wing (EXACT Ref 4 signature!)
        wing_loop_2d = [
            (sx * 0.244,  0.056),
            (sx * 0.418, -0.008),
            (sx * 0.418, -0.098),
            (sx * 0.254, -0.098),
        ]
        # Molded dark-ABS recessed backing plate inside the neon trapezoidal frame
        poly_ord = wing_loop_2d if sx > 0 else list(reversed(wing_loop_2d))
        _add_extruded_poly_frame(bm, co, cr, cu, cf, poly_ord, -0.003, 0.008,
                                 bevel_w=0.002, bevel_segs=1, mat_idx=2)
        # Recessed channel + bright glowing orange-red closed neon loop (24 segs!)
        w_ch_pts = [co + cr * px + cf * (-0.004) + cu * pz for px, pz in wing_loop_2d]
        _add_swept_tube(bm, _round_polyline(w_ch_pts, corner_r=0.007, arc_steps=3, closed=True),
                        radius=0.0062, segs=24, mat_idx=2, closed=True)
        w_gl_pts = [co + cr * px + cf * (-0.011) + cu * pz for px, pz in wing_loop_2d]
        _add_swept_tube(bm, _round_polyline(w_gl_pts, corner_r=0.007, arc_steps=3, closed=True),
                        radius=0.0036, segs=24, mat_idx=4, closed=True)

        # 3. Recessed Illuminated Switch Wing HUD Quad (GNT_WING_L / GNT_WING_R)
        #    Exact 1.750:1 aspect ratio: 0.140m x 0.080m cleanly nested inside the neon frame!
        wc_x = sx * 0.334
        wc_z = -0.050
        _add_recessed_bezel(bm, co, cr, cu, cf, wc_x, -0.004, wc_z, 0.142, 0.082,
                            frame_t=0.005, depth=0.010, mat_idx=2, bolt_mat_idx=None)
        hud_specs[f"GNT_WING_{'L' if sx < 0 else 'R'}"] = (
            co + cr * wc_x + cf * (-0.006) + cu * wc_z,
            cr, cu, -cf, 0.140, 0.080
        )

        # Upper-inner triangular nook above GNT_WING quad inside the sloped neon frame:
        # Crisp individually sculpted 3D backlit keys (white, amber, cobalt blue) so close-ups shine!
        nook_keys = [
            (sx * 0.270, 0.022, 7),
            (sx * 0.294, 0.014, 8),
            (sx * 0.318, 0.006, 9),
            (sx * 0.270, 0.006, 8),
        ]
        for kx, kz, kmat in nook_keys:
            _add_bevel_box_frame(bm, co, cr, cu, cf, (kx, -0.006, kz),
                                 (0.016, 0.008, 0.011), 0.0012, 1, 2)
            _add_bevel_box_frame(bm, co, cr, cu, cf, (kx, -0.011, kz),
                                 (0.011, 0.005, 0.007), 0.0008, 1, kmat)

        # 4. OUTBOARD GLOWING AMBER TRIANGULAR WARNING INDICATOR directly above
        #    RECESSED DARK VERTICAL COOLING VENT GRILLE (EXACT Ref 4 far wing!)
        tri_x = sx * 0.486
        tri_z = -0.044
        # Sculpted triangular chamfered bezel housing (dark alloy + glossy ABS recess)
        tri_out = [(tri_x - 0.026, tri_z - 0.018), (tri_x + 0.026, tri_z - 0.018), (tri_x, tri_z + 0.024)]
        _add_extruded_poly_frame(bm, co, cr, cu, cf, tri_out, -0.008, 0.008,
                                 bevel_w=0.0025, bevel_segs=1, mat_idx=2)
        tri_glow = [(tri_x - 0.016, tri_z - 0.012), (tri_x + 0.016, tri_z - 0.012), (tri_x, tri_z + 0.015)]
        _add_extruded_poly_frame(bm, co, cr, cu, cf, tri_glow, -0.012, -0.004,
                                 bevel_w=0.0012, bevel_segs=1, mat_idx=5)
        # Pinpoint amber/blue/white warning micro-LEDs flanking the amber triangle
        for di, (dx, dz, dm) in enumerate([(-0.026, 0.014, 8), (0.026, 0.014, 7), (0.0, 0.032, 9)]):
            _add_bevel_box_frame(bm, co, cr, cu, cf, (tri_x + sx * dx, -0.008, tri_z + dz),
                                 (0.009, 0.006, 0.007), 0.0008, 1, dm)

        # Recessed dark vertical cooling vent slot directly below amber triangle (7 vertical louver fins!)
        vz = -0.088
        _add_recessed_bezel(bm, co, cr, cu, cf, tri_x, -0.004, vz, 0.056, 0.036,
                            frame_t=0.006, depth=0.014, mat_idx=2, bolt_mat_idx=1)
        _add_bevel_box_frame(bm, co, cr, cu, cf, (tri_x, 0.003, vz),
                             (0.054, 0.006, 0.034), 0.001, 1, 3)
        for vi in range(7):
            vx = tri_x - 0.021 + vi * 0.007
            _add_bevel_box_frame(bm, co, cr, cu, cf, (vx, -0.004, vz),
                                 (0.0026, 0.010, 0.032), 0.0005, 1, 0)
            _add_bevel_box_frame(bm, co, cr, cu, cf, (vx, -0.009, vz),
                                 (0.0014, 0.003, 0.030), 0.0003, 1, 1)

        # 5. Row of recessed lower console mechanical rocker switches & rotary dial below wing
        for bi in range(4):
            bx = sx * (0.268 + bi * 0.036)
            _add_bevel_box_frame(bm, co, cr, cu, cf, (bx, -0.008, -0.114),
                                 (0.022, 0.012, 0.014), 0.0015, 1, 2)
            _add_bevel_box_frame(bm, co, cr, cu, cf, (bx, -0.015, -0.114),
                                 (0.012, 0.007, 0.006), 0.0008, 1, 1 if bi % 2 == 0 else 8)

    # ------------------------------------------------------------------
    # E. CANTILEVERED ANGLED SIDE SENSOR MONITORS (GNT_SIDE_R, GNT_SIDE_L!)
    #    Mounted on heavy articulated chamfered gunmetal & brushed-beskar arms
    #    at the far-left & far-right console shoulders (EXACT Ref 4, Ref 1, Ref 3!)
    #    yaw_deg = sx * +32.0 aims BOTH screens cleanly inward at pilot eye (0,0,0)!
    # ------------------------------------------------------------------
    for sx in (-1.0, 1.0):
        mo, mr, mu, mf = _make_panel_frame((sx * 0.592, 0.742, -0.262),
                                           yaw_deg=sx * 32.0, pitch_deg=13.0)

        # Heavy chamfered hexagonal/trapezoidal dark-alloy armored monitor shell (Ref 4!)
        shell_2d = [
            (-0.118, -0.088),
            ( 0.118, -0.088),
            ( 0.124, -0.056),
            ( 0.104,  0.084),
            (-0.104,  0.084),
            (-0.124, -0.056),
        ]
        _add_extruded_poly_frame(bm, mo, mr, mu, mf, shell_2d, 0.006, 0.064,
                                 bevel_w=0.008, bevel_segs=2, mat_idx=0)
        # Rear armored heat-sink housing pod (clearly visible in Ref 1 side view!)
        _add_bevel_box_frame(bm, mo, mr, mu, mf, (0.0, 0.072, 0.0),
                             (0.168, 0.036, 0.122), bevel_w=0.008, bevel_segs=2, mat_idx=0)
        for fi in range(5):
            _add_bevel_box_frame(bm, mo, mr, mu, mf, (-0.056 + fi * 0.028, 0.090, 0.0),
                                 (0.008, 0.012, 0.094), 0.0015, 1, 1)

        # Molded glossy dark-ABS recessed bezel around exact 4:3 screen (0.176 x 0.132 m)
        _add_recessed_bezel(bm, mo, mr, mu, mf, sx * 0.006, -0.002, 0.0, 0.180, 0.136,
                            frame_t=0.010, depth=0.020, mat_idx=2, bolt_mat_idx=1)
        # Brushed-beskar top & bottom bezel trim strips
        for sz in (-0.076, 0.076):
            _add_bevel_box_frame(bm, mo, mr, mu, mf, (sx * 0.006, -0.012, sz),
                                 (0.176, 0.005, 0.004), 0.0008, 1, 1)

        # Inboard beveled cheek louver vent & glowing cobalt-blue/white power LEDs (EXACT Ref 4!)
        in_x = -sx * 0.096
        for vi in range(5):
            _add_bevel_box_frame(bm, mo, mr, mu, mf, (in_x, -0.004, -0.020 + vi * 0.011),
                                 (0.014, 0.008, 0.0045), 0.0008, 1, 1)
        for pi, pm in enumerate((9, 7)):
            _add_bevel_box_frame(bm, mo, mr, mu, mf, (in_x, -0.006, -0.046 - pi * 0.014),
                                 (0.010, 0.007, 0.006), 0.001, 1, pm)

        # Heavy articulated cantilever mounting arm joining monitor rear to console shoulder!
        p_arm_mon = mo + mf * 0.072 + mu * (-0.018)
        p_arm_elb = Vector((sx * 0.620, 0.855, -0.320))
        p_arm_shd = Vector((sx * 0.525, 0.865, -0.340))
        _add_swept_chamfer_beam(bm, [p_arm_mon, p_arm_elb, p_arm_shd], 0.036, 0.044, mat_idx=0)
        # Machined brushed-beskar articulated hinge barrel & side clamp flanges
        _add_cylinder(bm, p_arm_elb - Vector((0, 0, 0.030)), p_arm_elb + Vector((0, 0, 0.030)),
                      0.022, 0.022, segs=24, bevel_caps=0.002, mat_idx=1)
        _add_cylinder(bm, p_arm_mon - Vector((0, 0, 0.024)), p_arm_mon + Vector((0, 0, 0.024)),
                      0.018, 0.018, segs=24, bevel_caps=0.0018, mat_idx=1)
        # Braided rubber data conduit looping cleanly from monitor rear into console
        cable_pts = _round_polyline([
            p_arm_mon + Vector((0, 0, -0.028)),
            p_arm_elb + Vector((sx * 0.025, 0.015, -0.045)),
            p_arm_shd + Vector((0, -0.020, -0.045)),
        ], corner_r=0.018, arc_steps=4)
        _add_swept_tube(bm, cable_pts, radius=0.0085, segs=24, mat_idx=3)

        # GNT_SIDE_L / GNT_SIDE_R HUD quad: exact 1.333:1 (0.176 x 0.132 m)
        hud_specs[f"GNT_SIDE_{'L' if sx < 0 else 'R'}"] = (
            mo + mr * (sx * 0.006) + mf * (-0.004),
            mr, mu, -mf, 0.176, 0.132
        )

    # ------------------------------------------------------------------
    # F. LOWER ANGLED LEFT & RIGHT SUB-CONSOLE DISPLAYS (GNT_LOWER_L, GNT_LOWER_R!)
    #    Proudly exposed beneath central wings at x = +-0.292, y = 0.658, z = -0.354
    #    100% UNOBSTRUCTED & UNCROPPED inside 66 deg 16:9 POV (v_ndc > -0.93!)
    # ------------------------------------------------------------------
    for sx in (-1.0, 1.0):
        lo, lr, lu, lf = _make_panel_frame((sx * 0.292, 0.658, -0.354),
                                           yaw_deg=sx * 10.0, pitch_deg=32.0)
        # Chamfered dark-alloy sub-console pod strictly behind screen plane (local_y = +0.056!)
        _add_bevel_box_frame(bm, lo, lr, lu, lf, (0.0, 0.056, 0.0),
                             (0.252, 0.106, 0.102), bevel_w=0.008, bevel_segs=2, mat_idx=0)
        # Glossy molded dark-ABS recessed bezel for 3.000:1 lower telemetry display
        _add_recessed_bezel(bm, lo, lr, lu, lf, -sx * 0.012, 0.000, 0.004, 0.184, 0.064,
                            frame_t=0.008, depth=0.016, mat_idx=2, bolt_mat_idx=1)
        # Brushed-beskar accent rail crowning each lower sub-console display
        _add_bevel_box_frame(bm, lo, lr, lu, lf, (-sx * 0.012, -0.008, 0.042),
                             (0.194, 0.005, 0.004), 0.0008, 1, 1)
        # Exact 3.000:1 HUD quad: 0.180m x 0.060m cleanly seated in front of backplate!
        hud_specs[f"GNT_LOWER_{'L' if sx < 0 else 'R'}"] = (
            lo + lr * (-sx * 0.012) + lf * (-0.003) + lu * 0.004,
            lr, lu, -lf, 0.180, 0.060
        )
        # Outer bevel strip of glowing amber/white/red vertical indicator pips (EXACT Ref 4 bottom!)
        pip_x = sx * 0.104
        _add_bevel_box_frame(bm, lo, lr, lu, lf, (pip_x, -0.002, 0.004),
                             (0.022, 0.010, 0.072), 0.002, 1, 2)
        for pi, pm in enumerate((8, 7, 8, 10, 7)):
            _add_bevel_box_frame(bm, lo, lr, lu, lf, (pip_x, -0.008, 0.026 - pi * 0.012),
                                 (0.012, 0.006, 0.006), 0.0008, 1, pm)

        # Machined brushed-beskar rotary control knobs on lower-outer wing
        for ki in range(2):
            kp = lo + lr * (sx * (0.036 + ki * 0.032)) + lf * (-0.004) + lu * (-0.044)
            _add_cylinder(bm, kp + lf * 0.004, kp - lf * 0.012, 0.0085, 0.0072, segs=24, mat_idx=1)
            _add_cylinder(bm, kp - lf * 0.010, kp - lf * 0.016, 0.0064, 0.0056, segs=24, mat_idx=2)

    # Central lower joystick bridge pedestal housing tying the two lower sub-consoles cleanly
    _add_bevel_box_frame(bm, Vector((0.0, 0.565, -0.510)),
                         Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (0.370, 0.250, 0.175), bevel_w=0.012, bevel_segs=2, mat_idx=0)
    # Brushed-beskar twin throttle/power trim levers dead-center between the twin sticks
    for sx in (-1.0, 1.0):
        _add_bevel_box_frame(bm, Vector((sx * 0.022, 0.575, -0.418)),
                             Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.012, 0.078, 0.008), 0.001, 1, 2)
        p_t0 = Vector((sx * 0.022, 0.575, -0.420))
        p_t1 = Vector((sx * 0.022, 0.592, -0.368))
        _add_cylinder(bm, p_t0, p_t1, 0.0042, 0.0042, segs=24, mat_idx=1)
        _add_cylinder(bm, p_t1 - Vector((0.012, 0, 0)), p_t1 + Vector((0.012, 0, 0)),
                      0.0085, 0.0085, segs=24, bevel_caps=0.0015, mat_idx=2)

    # ------------------------------------------------------------------
    # G. TWIN ERGONOMIC MATTE-BLACK FLIGHT CONTROL JOYSTICKS WITH CRIMSON TRIGGERS (Ref 1!)
    #    Positioned at x = +-0.118, y = 0.525, base z = -0.432 -> grips rise to z = -0.233!
    #    100% cleanly framed between GNT_LOWER_L & GNT_LOWER_R in Pilot Eye POV!
    # ------------------------------------------------------------------
    _build_ergonomic_joystick(bm, -0.118, 0.525, -0.432, side=-1.0)
    _build_ergonomic_joystick(bm,  0.118, 0.525, -0.432, side= 1.0)

    _finish_bm(bm, obj, smooth=True)
    return obj, hud_specs


# ==============================================================================
# 6. MANDALORIAN CABIN INTERIOR: LOW PANORAMIC SIDE SILLS, RIBBED ARMORED SEATS
#    & WATERTIGHT BULKHEAD (STRICT max Z <= -0.220m FOR y > -0.25, |x| > 0.45!)
# ==============================================================================

def _build_mandalorian_seat(bm, cx, py, pz, is_pilot=True,
                            mat_dark=0, mat_beskar=1, mat_hull=2,
                            mat_plas=3, mat_leather=4, mat_amber=6):
    # Sculpted Charcoal-Black Ribbed Mandalorian Armored Seat (Ref 1 & Ref 3!)
    sc = 1.0 if is_pilot else 0.94
    r_v = Vector((1, 0, 0))
    u_v = Vector((0, 0, 1))
    f_v = Vector((0, 1, 0))

    # 1. Heavy cylindrical shock pedestal bolted to slotted floor deck
    _add_cylinder(bm, Vector((cx, py, -0.76)), Vector((cx, py, pz - 0.03)),
                  0.068 * sc, 0.056 * sc, segs=24, bevel_caps=0.004, mat_idx=mat_dark)
    _add_ring_bezel(bm, Vector((cx, py, -0.748)), u_v, 0.066 * sc, 0.092 * sc, 0.018, segs=24, mat_idx=mat_beskar)
    _add_ring_bezel(bm, Vector((cx, py, pz - 0.055)), u_v, 0.056 * sc, 0.070 * sc, 0.014, segs=24, mat_idx=mat_beskar)

    # 2. Contoured dark-alloy seat pan + ribbed padded charcoal leather thigh cushions
    _add_bevel_box_frame(bm, Vector((cx, py + 0.02, pz)), r_v, u_v, f_v,
                         (0.0, 0.0, 0.0), (0.43 * sc, 0.44 * sc, 0.058), bevel_w=0.012, bevel_segs=2, mat_idx=mat_dark)
    for ri in range(4):
        ry = py - 0.10 * sc + ri * 0.088 * sc
        _add_bevel_box_frame(bm, Vector((cx, ry, pz + 0.032)), r_v, u_v, f_v,
                             (0.0, 0.0, 0.0), (0.34 * sc, 0.072 * sc, 0.034), bevel_w=0.010, bevel_segs=2, mat_idx=mat_leather)
    # Armored side thigh containment bolsters
    for ax in (-1.0, 1.0):
        _add_bevel_box_frame(bm, Vector((cx + ax * 0.205 * sc, py + 0.01, pz + 0.034)), r_v, u_v, f_v,
                             (0.0, 0.0, 0.0), (0.048 * sc, 0.38 * sc, 0.078), bevel_w=0.009, bevel_segs=2, mat_idx=mat_plas)

    # 3. Sculpted Reclined Armored Mandalorian Backrest Shell (pitch = -13 deg)
    bk_o, bk_r, bk_u, bk_f = _make_panel_frame((cx, py - 0.19 * sc, pz + 0.04), yaw_deg=0.0, pitch_deg=-13.0)
    shell_2d = [
        (-0.215 * sc, 0.00),
        ( 0.215 * sc, 0.00),
        ( 0.228 * sc, 0.31 * sc),
        ( 0.165 * sc, 0.47 * sc),
        (-0.165 * sc, 0.47 * sc),
        (-0.228 * sc, 0.31 * sc),
    ]
    _add_extruded_poly_frame(bm, bk_o, bk_r, bk_u, bk_f, shell_2d, -0.064, -0.006,
                             bevel_w=0.012, bevel_segs=2, mat_idx=mat_dark)

    # Rear armored ribbed dorsal spine & Nite Owls armor accent panel (EXACT Ref 3 back of chair!)
    _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (0.0, -0.070, 0.24 * sc),
                         (0.165 * sc, 0.024, 0.39 * sc), bevel_w=0.006, bevel_segs=1, mat_idx=mat_hull)
    for ri in range(6):
        rz = (0.07 + ri * 0.062) * sc
        _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (0.0, -0.082, rz),
                             (0.118 * sc, 0.014, 0.032 * sc), bevel_w=0.003, bevel_segs=1, mat_idx=mat_plas)
        for sx in (-1.0, 1.0):
            _add_hex_bolt(bm, bk_o + bk_r * (sx * 0.068 * sc) + bk_f * (-0.082) + bk_u * rz,
                          -bk_f, r=0.0034, h=0.0020, mat_idx=mat_beskar)

    # 7 Individually Beveled Horizontal Padded Ribbed Leather Lumbar/Thoracic Bolsters (Ref 1 & Ref 3!)
    for ri in range(7):
        rz = (0.055 + ri * 0.058) * sc
        rw = (0.31 - abs(ri - 3) * 0.016) * sc
        _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (0.0, 0.008, rz),
                             (rw, 0.038, 0.044 * sc), bevel_w=0.010, bevel_segs=2, mat_idx=mat_leather)
    # Lateral armored shoulder wings wrapping around lumbar ribs
    for ax in (-1.0, 1.0):
        _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (ax * 0.185 * sc, 0.012, 0.24 * sc),
                             (0.056 * sc, 0.056, 0.32 * sc), bevel_w=0.010, bevel_segs=2, mat_idx=mat_dark)
        _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (ax * 0.172 * sc, 0.032, 0.24 * sc),
                             (0.034 * sc, 0.026, 0.28 * sc), bevel_w=0.007, bevel_segs=2, mat_idx=mat_leather)

    # 4. Tapered Trapezoidal Mandalorian Armored Headrest (Ref 1 & Ref 3!)
    for rx in (-0.048 * sc, 0.048 * sc):
        _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (rx, -0.042, 0.50 * sc),
                             (0.024, 0.030, 0.088 * sc), bevel_w=0.004, bevel_segs=1, mat_idx=mat_beskar)
    hr_2d = [
        (-0.132 * sc, 0.48 * sc),
        ( 0.132 * sc, 0.48 * sc),
        ( 0.096 * sc, 0.63 * sc),
        (-0.096 * sc, 0.63 * sc),
    ]
    _add_extruded_poly_frame(bm, bk_o, bk_r, bk_u, bk_f, hr_2d, -0.062, -0.004,
                             bevel_w=0.010, bevel_segs=2, mat_idx=mat_dark)
    hr_pad = [
        (-0.104 * sc, 0.50 * sc),
        ( 0.104 * sc, 0.50 * sc),
        ( 0.076 * sc, 0.61 * sc),
        (-0.076 * sc, 0.61 * sc),
    ]
    _add_extruded_poly_frame(bm, bk_o, bk_r, bk_u, bk_f, hr_pad, -0.006, 0.024,
                             bevel_w=0.008, bevel_segs=2, mat_idx=mat_leather)

    # 5. Sculpted Armored Armrests with tiny recessed control switches on pilot seat
    if is_pilot:
        for ax in (-1.0, 1.0):
            _add_bevel_box_frame(bm, Vector((cx + ax * 0.232, py - 0.02, pz + 0.145)), r_v, u_v, f_v,
                                 (0.0, 0.0, 0.0), (0.052, 0.28, 0.042), bevel_w=0.009, bevel_segs=2, mat_idx=mat_plas)
            _add_bevel_box_frame(bm, Vector((cx + ax * 0.232, py - 0.12, pz + 0.078)), r_v, u_v, f_v,
                                 (0.0, 0.0, 0.0), (0.036, 0.058, 0.12), bevel_w=0.005, bevel_segs=1, mat_idx=mat_dark)
            _add_bevel_box_frame(bm, Vector((cx + ax * 0.232, py + 0.07, pz + 0.168)), r_v, u_v, f_v,
                                 (0.0, 0.0, 0.0), (0.018, 0.018, 0.006), 0.001, 1, mat_amber)


def _build_cabin_interior(mats):
    # Mat indices:
    # 0=dark_alloy, 1=brushed_beskar, 2=bluegrey_hull, 3=molded_plastic,
    # 4=seat_leather, 5=led_white, 6=led_amber, 7=led_blue, 8=led_red
    obj = _new_mesh_obj("Gauntlet_Cabin_Interior", [
        mats["dark_alloy"], mats["brushed_beskar"], mats["bluegrey_hull"],
        mats["molded_plastic"], mats["seat_leather"], mats["led_white"],
        mats["led_amber"], mats["led_blue"], mats["led_red"],
    ])
    bm = bmesh.new()
    r_v = Vector((1, 0, 0))
    u_v = Vector((0, 0, 1))
    f_v = Vector((0, 1, 0))

    # ------------------------------------------------------------------
    # 1. RECESSED MANDALORIAN FLOOR DECK & BESKAR TRACTION GRATING (y = -1.32..+1.02)
    # ------------------------------------------------------------------
    _add_bevel_box_frame(bm, Vector((0.0, -0.15, -0.788)), r_v, u_v, f_v,
                         (0.0, 0.0, 0.0), (1.96, 2.36, 0.056), bevel_w=0.006, bevel_segs=1, mat_idx=0)
    # Raised armored side floor plates flanking center deck trench
    for sx in (-1.0, 1.0):
        _add_bevel_box_frame(bm, Vector((sx * 0.56, -0.22, -0.752)), r_v, u_v, f_v,
                             (0.0, 0.0, 0.0), (0.72, 2.18, 0.020), bevel_w=0.004, bevel_segs=1, mat_idx=0)
        # Machined brushed-beskar floor aisle edge rail
        _add_bevel_box_frame(bm, Vector((sx * 0.195, -0.22, -0.744)), r_v, u_v, f_v,
                             (0.0, 0.0, 0.0), (0.018, 2.16, 0.012), 0.002, 1, 1)
        # Sculpted Mandalorian rudder/thruster foot pedals in pilot footwell
        _add_bevel_box_frame(bm, Vector((sx * 0.16, 0.64, -0.68)), r_v, u_v, f_v,
                             (0.0, 0.0, 0.0), (0.082, 0.022, 0.110), 0.004, 1, 1)
        _add_cylinder(bm, Vector((sx * 0.16, 0.65, -0.68)), Vector((sx * 0.16, 0.78, -0.71)),
                      0.011, 0.011, segs=24, mat_idx=0)
    # Transverse brushed-beskar deck traction bars down the center aisle
    for gi in range(14):
        gy = -1.18 + gi * 0.145
        _add_bevel_box_frame(bm, Vector((0.0, gy, -0.752)), r_v, u_v, f_v,
                             (0.0, 0.0, 0.0), (0.35, 0.044, 0.014), 0.002, 1, 1 if gi % 2 == 0 else 0)

    # ------------------------------------------------------------------
    # 2. LOW PANORAMIC PORT & STARBOARD SIDE WINDOW SILLS + MICRO-LED CLUSTERS (Ref 1!)
    #    STRICT AUDIT: EVERY VERTEX IN (y > -0.25, |x| > 0.45) MUST HAVE Z <= -0.220m!
    #    We build top sill strictly at z <= -0.226m for 100% open panoramic side views!
    # ------------------------------------------------------------------
    for sx in (-1.0, 1.0):
        # Lower armored side cabin wall strictly below z = -0.226m (y = -0.94 .. +0.86)
        _add_bevel_box_frame(bm, Vector((sx * 0.94, -0.04, -0.505)), r_v, u_v, f_v,
                             (0.0, 0.0, 0.0), (0.11, 1.80, 0.550), bevel_w=0.008, bevel_segs=1, mat_idx=0)
        # Exterior Nite Owls dark steel-blue lower hull armor fairing along flank (|x| <= 1.02!)
        _add_bevel_box_frame(bm, Vector((sx * 0.99, -0.08, -0.490)), r_v, u_v, f_v,
                             (0.0, 0.0, 0.0), (0.048, 1.86, 0.520), bevel_w=0.008, bevel_segs=1, mat_idx=2)

        # Sleek beveled dark-metallic panoramic side window sill rail (top strictly at z = -0.228m!)
        sill_o, sill_r, sill_u, sill_f = _make_panel_frame((sx * 0.875, -0.04, -0.268),
                                                           yaw_deg=sx * 90.0, pitch_deg=14.0)
        _add_bevel_box_frame(bm, sill_o, sill_r, sill_u, sill_f, (0.0, 0.025, 0.0),
                             (1.74, 0.110, 0.072), bevel_w=0.008, bevel_segs=2, mat_idx=0)
        # Brushed-beskar machined accent strip along window sill bevel
        _add_bevel_box_frame(bm, sill_o, sill_r, sill_u, sill_f, (0.0, -0.032, 0.024),
                             (1.66, 0.008, 0.006), 0.001, 1, 1)

        # Glowing AMBER / COBALT-BLUE / COOL-WHITE MICRO-LED INDICATOR CLUSTERS along side sills (EXACT Ref 1!)
        for cy_loc in (-0.42, 0.06, 0.48):
            _add_bevel_box_frame(bm, sill_o, sill_r, sill_u, sill_f, (cy_loc, -0.031, -0.002),
                                 (0.24, 0.010, 0.034), bevel_w=0.002, bevel_segs=1, mat_idx=3)
            sill_leds = (6, 7, 5, 6, 5, 7, 6)
            for li, lm in enumerate(sill_leds):
                lx = cy_loc - 0.090 + li * 0.030
                _add_bevel_box_frame(bm, sill_o, sill_r, sill_u, sill_f, (lx, -0.038, -0.002),
                                     (0.011, 0.006, 0.009), 0.001, 1, lm)

        # Lower ribbed armored side sub-console & brushed-beskar conduit pipes (well below z = -0.35)
        _add_bevel_box_frame(bm, Vector((sx * 0.82, -0.10, -0.56)), r_v, u_v, f_v,
                             (0.0, 0.0, 0.0), (0.18, 1.66, 0.34), bevel_w=0.010, bevel_segs=1, mat_idx=0)
        for cz in (-0.42, -0.47):
            _add_cylinder(bm, Vector((sx * 0.725, -0.92, cz)), Vector((sx * 0.725, 0.62, cz)),
                          0.011, 0.011, segs=24, mat_idx=1)
        # Ribbed vertical bulkhead stiffeners along lower side walls
        for ry in (-0.72, -0.36, 0.02, 0.38):
            _add_bevel_box_frame(bm, Vector((sx * 0.85, ry, -0.46)), r_v, u_v, f_v,
                                 (0.0, 0.0, 0.0), (0.055, 0.048, 0.38), bevel_w=0.005, bevel_segs=1, mat_idx=0)

        # Enclosed aft Mandalorian side cabin wall strictly BEHIND y <= -0.92 (behind sloped C-pillar!)
        _add_bevel_box_frame(bm, Vector((sx * 0.94, -1.12, -0.06)), r_v, u_v, f_v,
                             (0.0, 0.0, 0.0), (0.11, 0.44, 1.38), bevel_w=0.008, bevel_segs=1, mat_idx=0)
        # Triangular upper aft gusset wall cleanly sealing between sloped C-pillar & rear bulkhead (y <= -0.32!)
        aft_poly = [(-1.32, -0.24), (-0.94, -0.24), (-0.30, 0.49), (-1.32, 0.56)]
        # Build in world coords on left/right cabin wall (|x| = 0.86..0.96, strictly y <= -0.30!)
        w_o = Vector((sx * 0.88, 0.0, 0.0))
        # Use plane right=(0,1,0), up=(0,0,1), fwd=(sx,0,0)
        _add_extruded_poly_frame(bm, w_o, Vector((0, 1, 0)), Vector((0, 0, 1)), Vector((sx, 0, 0)),
                                 aft_poly, 0.0, 0.08, bevel_w=0.006, bevel_segs=1, mat_idx=0)
        # Rear side-wall diagnostic annunciator bay & vertical white light slots (EXACT Ref 1 far left!)
        rw_o, rw_r, rw_u, rw_f = _make_panel_frame((sx * 0.87, -1.04, 0.02),
                                                   yaw_deg=sx * 88.0, pitch_deg=0.0)
        _add_bevel_box_frame(bm, rw_o, rw_r, rw_u, rw_f, (0.0, 0.012, 0.0),
                             (0.28, 0.024, 0.19), bevel_w=0.004, bevel_segs=1, mat_idx=3)
        for ri in range(4):
            _add_bevel_box_frame(bm, rw_o, rw_r, rw_u, rw_f, (-0.095 + ri * 0.016, -0.003, 0.0),
                                 (0.008, 0.006, 0.13), 0.001, 1, 5)
        for ri in range(3):
            for ci in range(4):
                lm = (6, 7, 5, 8)[(ri + ci) % 4]
                _add_bevel_box_frame(bm, rw_o, rw_r, rw_u, rw_f,
                                     (0.010 + ci * 0.032, -0.004, 0.044 - ri * 0.042),
                                     (0.016, 0.007, 0.014), 0.0012, 1, lm)

    # ------------------------------------------------------------------
    # 3. SCULPTED CHARCOAL-BLACK RIBBED MANDALORIAN PILOT SEAT + TWIN REAR CREW CHAIRS (Ref 1 & Ref 3!)
    # ------------------------------------------------------------------
    # Pilot hero armored chair dead-center behind controls (y = -0.14)
    _build_mandalorian_seat(bm,  0.00, -0.14, -0.52, is_pilot=True)
    # Twin rear crew/passenger armored Mandalorian chairs (Ref 1 behind Bo-Katan!)
    _build_mandalorian_seat(bm, -0.44, -0.82, -0.52, is_pilot=False)
    _build_mandalorian_seat(bm,  0.44, -0.82, -0.52, is_pilot=False)

    # ------------------------------------------------------------------
    # 4. WATERTIGHT MANDALORIAN REAR BULKHEAD & BLAST DOOR ARCH (y = -1.30!)
    #    Strict bbox: y >= -1.34!
    # ------------------------------------------------------------------
    bk_o, bk_r, bk_u, bk_f = _make_panel_frame((0.0, -1.29, -0.06), 0.0, 0.0)
    _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (0.0, -0.025, 0.0),
                         (1.94, 0.065, 1.44), bevel_w=0.008, bevel_segs=1, mat_idx=0)
    # Central recessed Mandalorian angular blast-door hatch with Nite Owls blue-grey armor panels
    for sx in (-1.0, 1.0):
        # Twin vertical recessed door leaves
        _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (sx * 0.165, 0.014, -0.06),
                             (0.32, 0.042, 1.18), bevel_w=0.008, bevel_segs=2, mat_idx=0)
        _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (sx * 0.165, 0.036, 0.14),
                             (0.24, 0.016, 0.38), bevel_w=0.006, bevel_segs=1, mat_idx=2)
        _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (sx * 0.165, 0.036, -0.32),
                             (0.24, 0.016, 0.34), bevel_w=0.006, bevel_segs=1, mat_idx=3)
        # Center brushed-beskar blast door interlock seam rail
        _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (sx * 0.008, 0.038, -0.06),
                             (0.010, 0.014, 1.16), 0.002, 1, 1)
        # Heavy angled Mandalorian doorway jamb columns
        _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (sx * 0.395, 0.044, -0.06),
                             (0.125, 0.098, 1.28), bevel_w=0.010, bevel_segs=2, mat_idx=0)
        # Glowing warm-white & amber cabin bulkhead light bars flanking doorway
        _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (sx * 0.65, 0.022, 0.08),
                             (0.14, 0.024, 0.34), bevel_w=0.004, bevel_segs=1, mat_idx=3)
        for li in range(5):
            _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (sx * 0.65, 0.036, -0.04 + li * 0.056),
                                 (0.10, 0.008, 0.014), 0.0012, 1, 5 if li != 2 else 6)
    # Heavy angular overhead doorway lintel header
    _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (0.0, 0.048, 0.56),
                         (0.94, 0.11, 0.11), bevel_w=0.010, bevel_segs=2, mat_idx=0)
    # Rear bulkhead airlock control keypad panel
    kp_o, kp_r, kp_u, kp_f = _make_panel_frame((0.395, -1.19, -0.08), 0.0, 0.0)
    _add_bevel_box_frame(bm, kp_o, kp_r, kp_u, kp_f, (0.0, 0.0, 0.0),
                         (0.072, 0.028, 0.135), 0.004, 1, 3)
    for ki, km in enumerate((8, 6, 7)):
        _add_bevel_box_frame(bm, kp_o, kp_r, kp_u, kp_f, (-0.018 + ki * 0.018, 0.016, 0.030),
                             (0.012, 0.006, 0.012), 0.001, 1, km)

    _finish_bm(bm, obj, smooth=True)
    return obj


# ==============================================================================
# 7. COMPACT MANDALORIAN EXTERIOR NOSE LIP (STRICTLY y <= 1.14, |x| <= 0.94!)
# ==============================================================================

def _build_nose_lip(mats):
    obj = _new_mesh_obj("Gauntlet_Nose_Lip", [
        mats["bluegrey_hull"], mats["dark_alloy"], mats["brushed_beskar"]
    ])
    bm = bmesh.new()

    # Compact weathered Nite Owls dark steel-blue outer nose cowling lip (y = 0.88..1.14, z <= -0.225!)
    # Strictly compact so Godot's real assets/fotg/gauntlet.glb exterior fuselage & twin wings show cleanly!
    nc_o, nc_r, nc_u, nc_f = _make_panel_frame((0.0, 1.00, -0.34), 0.0, 11.0)
    _add_trapezoid_prism(bm, nc_o, nc_r, nc_u, nc_f,
                         w_bot=1.56, w_top=1.22, depth=0.27, height=0.14,
                         bevel_w=0.014, bevel_segs=2, mat_idx=0, uv_rect=(0.02, 0.70, 0.0, 1.0))
    # Dorsal armored nose spine accent strip
    _add_bevel_box_frame(bm, nc_o, nc_r, nc_u, nc_f, (0.0, 0.01, 0.068),
                         (0.26, 0.23, 0.026), bevel_w=0.006, bevel_segs=1, mat_idx=1)
    # Lower forward chin bulkhead sealing cleanly under console
    _add_bevel_box_frame(bm, Vector((0.0, 0.98, -0.56)),
                         Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (1.62, 0.28, 0.36), bevel_w=0.014, bevel_segs=1, mat_idx=1)
    # Machined beskar forward pitot/sensor probes & Nite Owls painted flank stripes
    for sx in (-1.0, 1.0):
        _add_bevel_box_frame(bm, nc_o, nc_r, nc_u, nc_f, (sx * 0.34, 0.00, 0.068),
                             (0.11, 0.22, 0.012), bevel_w=0.003, bevel_segs=1, mat_idx=0,
                             uv_rect=(0.75, 0.96, 0.0, 1.0))
        _add_cylinder(bm, Vector((sx * 0.68, 0.96, -0.26)), Vector((sx * 0.70, 1.13, -0.28)),
                      0.012, 0.006, segs=24, mat_idx=2)

    _finish_bm(bm, obj, smooth=True)
    return obj


# ==============================================================================
# 8. CONTINUOUS PANORAMIC HORIZONTAL-SLIT GLAZING (Gauntlet_Canopy_Glass)
# ==============================================================================

def _build_canopy_glass(mats):
    obj = _new_mesh_obj("Gauntlet_Canopy_Glass", [mats["glass"]])
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    # Smooth continuous panoramic wrap-around glazing spanning aft C-pillars ->
    # wide side panoramic windows -> angled A-pillars -> unobstructed forward slit!
    bot_profile = [
        Vector((-0.95, -0.92, -0.23)),
        Vector((-0.91, -0.22, -0.23)),
        Vector((-0.86,  0.78, -0.23)),
        Vector((-0.76,  1.06, -0.225)),
        Vector((-0.38,  1.09, -0.225)),
        Vector(( 0.00,  1.10, -0.225)),
        Vector(( 0.38,  1.09, -0.225)),
        Vector(( 0.76,  1.06, -0.225)),
        Vector(( 0.86,  0.78, -0.23)),
        Vector(( 0.91, -0.22, -0.23)),
        Vector(( 0.95, -0.92, -0.23)),
    ]
    top_profile = [
        Vector((-0.74, -0.26, 0.495)),
        Vector((-0.73,  0.24, 0.475)),
        Vector((-0.71,  0.86, 0.445)),
        Vector((-0.65,  1.04, 0.498)),
        Vector((-0.34,  1.06, 0.505)),
        Vector(( 0.00,  1.07, 0.508)),
        Vector(( 0.34,  1.06, 0.505)),
        Vector(( 0.65,  1.04, 0.498)),
        Vector(( 0.71,  0.86, 0.445)),
        Vector(( 0.73,  0.24, 0.475)),
        Vector(( 0.74, -0.26, 0.495)),
    ]

    n_u = len(bot_profile) - 1
    n_v = 6
    grid = []
    for vi in range(n_v + 1):
        tv = vi / float(n_v)
        row = []
        for ui in range(n_u + 1):
            row.append(bm.verts.new(bot_profile[ui].lerp(top_profile[ui], tv)))
        grid.append(row)

    for vi in range(n_v):
        for ui in range(n_u):
            v00 = grid[vi][ui]
            v10 = grid[vi][ui + 1]
            v11 = grid[vi + 1][ui + 1]
            v01 = grid[vi + 1][ui]
            f = bm.faces.new((v00, v10, v11, v01))
            f.material_index = 0
            u0, u1 = ui / float(n_u), (ui + 1) / float(n_u)
            va, vb = vi / float(n_v), (vi + 1) / float(n_v)
            for lp, uv in zip(f.loops, [(u0, va), (u1, va), (u1, vb), (u0, vb)]):
                lp[uv_layer].uv = uv

    _finish_bm(bm, obj, smooth=True)
    return obj


# ==============================================================================
# 9. NATIVE DIEGETIC HUD MESH (Gauntlet_Console_HUD -> Gauntlet_cockpit-HUD)
# ==============================================================================

def _atlas_key_for(spec_key):
    if spec_key in HUD_RECTS:
        return spec_key
    if spec_key.startswith("GNT_OVERHEAD"):
        return "GNT_OVERHEAD"
    raise KeyError(f"Unknown HUD atlas key: {spec_key}")


def _build_hud_mesh(mats, hud_specs):
    obj = _new_mesh_obj("Gauntlet_Console_HUD", [mats["hud"]])
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    for key, spec in hud_specs.items():
        atlas_key = _atlas_key_for(key)
        x0, y0, x1, y1 = HUD_RECTS[atlas_key]
        pw, ph = float(x1 - x0), float(y1 - y0)
        u0, u1 = x0 / 512.0, x1 / 512.0
        v_top = 1.0 - (y0 / 512.0)
        v_bot = 1.0 - (y1 / 512.0)

        ctr, r_v, u_v, n_v, w, h = spec[:6]
        quad_aspect = w / max(h, 1e-6)
        rect_aspect = pw / max(ph, 1e-6)
        err_pct = abs(quad_aspect - rect_aspect) / rect_aspect * 100.0
        print(f"  [HUD] {key:18s} -> {atlas_key:16s} | quad={w:.4f}x{h:.4f} ({quad_aspect:.2f}:1) "
              f"| rect={int(pw)}x{int(ph)} ({rect_aspect:.2f}:1) | aspect_err={err_pct:.2f}%")
        assert err_pct < 1.5, f"HUD aspect ratio mismatch on {key}: {err_pct:.2f}%"

        hw, hh = w * 0.5, h * 0.5
        p_bl = ctr - r_v * hw - u_v * hh
        p_br = ctr + r_v * hw - u_v * hh
        p_tr = ctr + r_v * hw + u_v * hh
        p_tl = ctr - r_v * hw + u_v * hh
        v_bl = bm.verts.new(p_bl)
        v_br = bm.verts.new(p_br)
        v_tr = bm.verts.new(p_tr)
        v_tl = bm.verts.new(p_tl)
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
# 10. STUDIO 6-PANEL 2400x900 VERIFICATION CONTACT SHEET RENDERER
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

    try:
        scene.eevee.use_raytracing = True
        scene.eevee.taa_render_samples = 48
    except Exception:
        pass
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
        scene.view_settings.exposure = 0.25
    except Exception:
        pass

    # Misty Kalevala / Mandalore overcast-steel daylight sky outside viewport (Ref 4 & Ref 1 mood!)
    w = bpy.data.worlds.new("GauntletStudioWorld")
    scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    w_out = nt.nodes.new("ShaderNodeOutputWorld")
    w_bg = nt.nodes.new("ShaderNodeBackground")
    w_bg.inputs["Strength"].default_value = 1.15
    w_tc = nt.nodes.new("ShaderNodeTexCoord")
    w_sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    w_ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = w_ramp.color_ramp
    cr.elements[0].position = 0.0
    cr.elements[0].color = (0.018, 0.028, 0.042, 1.0)
    e1 = cr.elements.new(0.46)
    e1.color = (0.145, 0.215, 0.275, 1.0)
    e2 = cr.elements.new(0.54)
    e2.color = (0.085, 0.130, 0.175, 1.0)
    cr.elements[-1].position = 0.78
    cr.elements[-1].color = (0.016, 0.026, 0.044, 1.0)
    nt.links.new(w_tc.outputs["Generated"], w_sep.inputs["Vector"])
    nt.links.new(w_sep.outputs["Z"], w_ramp.inputs["Fac"])
    nt.links.new(w_ramp.outputs["Color"], w_bg.inputs["Color"])
    nt.links.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    def add_light(name, ltype, loc, rot_deg, energy, col, size=0.65, spread_deg=None, hide_glass_refl=False):
        ld = bpy.data.lights.new(name=name, type=ltype)
        ld.energy = energy
        ld.color = col
        if ltype == "AREA":
            ld.size = size
            if spread_deg is not None and hasattr(ld, "spread"):
                ld.spread = math.radians(spread_deg)
        lo = bpy.data.objects.new(name, ld)
        lo.location = Vector(loc)
        lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        if hide_glass_refl and hasattr(lo, "visible_glossy"):
            lo.visible_glossy = False
        bpy.context.collection.objects.link(lo)

    # 1. Crisp directional sun streaming through horizontal Mandalorian slit (sharp metallic & ABS speculars!)
    add_light("MandoKeySun", "SUN", (1.6, 2.8, 1.7), (52.0, 12.0, -148.0), 3.4, (0.86, 0.93, 1.0))
    # 2. Specular overhead skylight inside cabin grazing the notched armor brow & molded plastic bezels
    add_light("ConsoleSkylight", "AREA", (0.0, 0.40, 0.32), (44.0, 0.0, 0.0), 28.0, (0.84, 0.92, 1.0), 0.80, 82.0, hide_glass_refl=True)
    # 3. Warm golden-amber bounce from GNT_CENTER_MAIN & orange neon trim pipes
    add_light("AmberNeonBounce", "AREA", (0.0, 0.72, -0.22), (-102.0, 0.0, 0.0), 6.8, (1.0, 0.38, 0.08), 0.48, 115.0, hide_glass_refl=True)
    # 4. Crisp cool fill lighting overhead deck, twin red-trigger sticks & rear ribbed seats
    add_light("BridgeOverheadFill", "AREA", (0.0, -0.18, 0.50), (0.0, 0.0, 0.0), 32.0, (0.88, 0.93, 1.0), 0.92, hide_glass_refl=True)
    add_light("RearCabinFill", "AREA", (0.0, -0.68, 0.22), (-78.0, 0.0, 0.0), 30.0, (0.88, 0.93, 1.0), 0.85, hide_glass_refl=True)
    add_light("MaterialRim", "AREA", (-0.40, 0.44, 0.06), (62.0, 0.0, -48.0), 22.0, (0.94, 0.97, 1.0), 0.52, hide_glass_refl=True)

    cam_d = bpy.data.cameras.new("StudioCam")
    cam_d.clip_start = 0.02
    cam_o = bpy.data.objects.new("StudioCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o

    glass_obj = bpy.data.objects.get("Gauntlet_Canopy_Glass")
    font_lbl = _load_pil_font(14)
    font_sm = _load_pil_font(11)

    views = [
        ("1. PILOT EYE POV (66 DEG) + COMBAT WINDOW", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), 66.0, True, True),
        ("2. MANDALORIAN CONSOLE, NEON TRIM & COMPASS", (0.0, 0.14, -0.05), (0.0, 0.81, -0.25), 50.0, False, False),
        ("3. SIDE RADAR, TWIN RED-TRIGGER STICKS & A-PILLAR", (-0.54, 0.10, -0.06), (0.36, 0.74, -0.14), 58.0, False, False),
        ("4. PBR SPECULAR: BESKAR, DARK ALLOY, ABS & NEON", (0.04, 0.34, -0.14), (0.34, 0.78, -0.26), 34.0, False, False),
        ("5. OVERHEAD AMBER LOUVER LAMP & PANORAMIC BRIDGE", (-0.44, -0.46, 0.04), (0.08, 0.86, 0.24), 66.0, True, False),
        ("6. REAR RIBBED MANDALORIAN SEATS & CABIN INTERIOR", (0.0, 0.28, 0.06), (0.0, -1.28, -0.18), 66.0, False, False),
    ]

    panel_w, panel_h = 800, 450
    imgs = []
    for idx, (title, loc, tgt, fov_v, show_glass, draw_ret) in enumerate(views):
        if glass_obj is not None:
            glass_obj.hide_render = not show_glass
        _point_camera(cam_o, loc, tgt, fov_v)
        tmp_p = os.path.join(TEX_DIR, f"gauntlet_panel_{idx + 1}.png")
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
    print(f"[STUDIO] Saved 6-panel 2400x900 contact sheet -> {OUT_STUDIO}")


# ==============================================================================
# 11. MAIN BUILD, STRICT AUTOMATED AUDIT & PACKED GLB EXPORT
# ==============================================================================

def _proj_66_16x9(pt):
    p = Vector(pt)
    if p.y <= 1e-4:
        return 999.0, 999.0
    tan_v = math.tan(math.radians(33.0))
    tan_h = tan_v * (16.0 / 9.0)
    return (p.x / p.y) / tan_h, (p.z / p.y) / tan_v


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


def _audit_hud_rects():
    keys = list(HUD_RECTS.keys())
    for i in range(len(keys)):
        k1 = keys[i]
        a0, b0, a1, b1 = HUD_RECTS[k1]
        assert 0 <= a0 < a1 <= 512 and 0 <= b0 < b1 <= 512, f"Out-of-bounds rect {k1}"
        for j in range(i + 1, len(keys)):
            k2 = keys[j]
            c0, d0, c1, d1 = HUD_RECTS[k2]
            overlap = not (a1 <= c0 or c1 <= a0 or b1 <= d0 or d1 <= b0)
            assert not overlap, f"HUD_RECTS overlap: {k1} vs {k2}"
    print("[HUD_RECTS] Exact 512x512 non-overlapping pixel dictionary:")
    for k, r in HUD_RECTS.items():
        print(f'    "{k}": {r},  # {r[2]-r[0]}x{r[3]-r[1]} ({(r[2]-r[0])/(r[3]-r[1]):.3f}:1)')


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _audit_hud_rects()

    print("[GAUNTLET v0.25.5] Synthesizing physically-based 2K/1K Beskar, Dark Alloy & ABS textures...")
    mats = _build_all_materials()

    print("[GAUNTLET v0.25.5] Sculpting film-reference Mandalorian Kom'rk Gauntlet cockpit...")
    hull_obj, ovh_hud = _build_hull_structure(mats)
    cons_obj, fwd_hud = _build_flight_console(mats)
    int_obj = _build_cabin_interior(mats)
    nose_obj = _build_nose_lip(mats)
    glass_obj = _build_canopy_glass(mats)

    all_hud = {}
    all_hud.update(fwd_hud)
    all_hud.update(ovh_hud)
    hud_obj = _build_hud_mesh(mats, all_hud)

    export_objs = [hull_obj, cons_obj, int_obj, nose_obj, glass_obj, hud_obj]

    tot_tris = 0
    bb_min = Vector((1e9, 1e9, 1e9))
    bb_max = Vector((-1e9, -1e9, -1e9))
    for obj in export_objs:
        nlow = obj.name.lower()
        if obj.name != "Gauntlet_Canopy_Glass":
            assert not any(k in nlow for k in ("glass", "canopy", "window")), f"Forbidden glass name: {obj.name}"
        if obj.name != "Gauntlet_Console_HUD":
            assert "hud" not in nlow, f"Forbidden hud name: {obj.name}"
        for mat in obj.data.materials:
            mlow = mat.name.lower()
            if mat.name != "Gauntlet_Canopy_Glass":
                assert not any(k in mlow for k in ("glass", "canopy", "window")), f"Forbidden glass mat: {mat.name}"
            if mat.name != "Gauntlet_cockpit-HUD":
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
        print(f"  Mesh {obj.name:24s}: {tris:6d} tris | mats={[m.name for m in obj.data.materials]}")

    neg_y = sum(1 for p in hud_obj.data.polygons if p.normal.y < 0.0)
    print(f"[AUDIT] Total Triangles: {tot_tris} (target 45,000..62,000)")
    print(f"[AUDIT] BBox Blender: min=({bb_min.x:.3f}, {bb_min.y:.3f}, {bb_min.z:.3f}) "
          f"max=({bb_max.x:.3f}, {bb_max.y:.3f}, {bb_max.z:.3f})")
    assert abs(bb_min.x) <= 1.05 and abs(bb_max.x) <= 1.05, f"X bbox exceeds +-1.05m: {bb_min.x}..{bb_max.x}"
    assert bb_min.y >= -1.35 and bb_max.y <= 1.15, f"Y bbox exceeds [-1.35..+1.15]: {bb_min.y}..{bb_max.y}"
    print(f"[AUDIT] HUD faces_toward_pilot={neg_y}/{len(hud_obj.data.polygons)}")
    assert neg_y == len(hud_obj.data.polygons), "HUD face not facing pilot!"

    opaque_objs = [o for o in export_objs if o.name != "Gauntlet_Canopy_Glass"]
    viols = _audit_clear_combat_window(opaque_objs)
    print(f"[AUDIT] Clear Combat Window (+-17H x [-7..+23V]) violations: {len(viols)}")
    for v_info in viols:
        print("  VIOLATION:", v_info)
    assert len(viols) == 0, f"Combat window obstructed! {viols[:6]}"

    # Audit Panoramic Side Sills: max Z <= -0.220m for y > -0.25, |x| > 0.45 on Cabin Interior!
    mw_int = int_obj.matrix_world
    sill_max_z = -999.0
    for v in int_obj.data.vertices:
        p = mw_int @ v.co
        if p.y > -0.25 and abs(p.x) > 0.45:
            sill_max_z = max(sill_max_z, p.z)
    print(f"[AUDIT] Panoramic Side Sill max Z (y>-0.25, |x|>0.45): {sill_max_z:.4f} (limit <= -0.2200)")
    assert sill_max_z <= -0.220, f"Side sill too high! {sill_max_z}"

    # Audit 66 deg 16:9 POV NDC framing of ALL primary HUD displays (zero bottom/side cropping!)
    for skey, spec in all_hud.items():
        ctr, r_v, u_v, _, sw, sh = spec[:6]
        min_u, max_u, min_v, max_v = 1e9, -1e9, 1e9, -1e9
        for sx in (-0.5, 0.5):
            for sz in (-0.5, 0.5):
                uu, vv = _proj_66_16x9(ctr + r_v * (sx * sw) + u_v * (sz * sh))
                min_u, max_u = min(min_u, uu), max(max_u, uu)
                min_v, max_v = min(min_v, vv), max(max_v, vv)
        print(f"[AUDIT] 66deg POV {skey:16s}: u=[{min_u:+.3f}, {max_u:+.3f}], v=[{min_v:+.3f}, {max_v:+.3f}]")
        assert min_v > -0.96, f"{skey} cropped at bottom! min_v={min_v}"
        assert abs(min_u) < 0.96 and abs(max_u) < 0.96, f"{skey} cropped at side! u=[{min_u}, {max_u}]"

    bpy.ops.object.select_all(action="DESELECT")
    for obj in export_objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = hull_obj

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

    _render_studio_contact_sheet()


if __name__ == "__main__":
    main()
