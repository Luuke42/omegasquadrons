# ==============================================================================
# Omega Squadrons v0.25.4 - Film-Reference XHigh AAA Lambda-class T-4a Cockpit
# Sienar Fleet Systems Lambda-class T-4a Imperial Shuttle Flight Deck
#
# Built for Blender 5.3.1 -> Packed GLB for Godot 4 (assets/fotg/cockpits/lambda.glb)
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

OUT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\cockpits\lambda.glb"
OUT_STUDIO = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0254_lambda_cockpit_studio.png"
)

TEX_DIR = os.path.join(tempfile.gettempdir(), "lambda_cockpit_v0254_tex")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(os.path.dirname(OUT_STUDIO), exist_ok=True)

# Exact 512x512 non-overlapping pixel rect dictionary for Lambda_cockpit-HUD.
# Every 3D HUD quad matches the exact aspect ratio of its pixel rect (<0.5% error).
HUD_RECTS = {
    "L_CENTER_MAIN":    (8,   8,   504, 132),  # 496 x 124 (4.000:1)
    "L_LEFT_MFD":       (8,   142, 248, 266),  # 240 x 124 (1.935:1)
    "L_RIGHT_MFD":      (264, 142, 504, 266),  # 240 x 124 (1.935:1)
    "L_PEDESTAL_STRIP": (8,   276, 248, 324),  # 240 x 48  (5.000:1)
    "L_TOP_STRIPS":     (264, 276, 504, 324),  # 240 x 48  (5.000:1)
    "L_OVERHEAD_HUD":   (8,   334, 504, 414),  # 496 x 80  (6.200:1)
    "L_SIDE_CONSOLES":  (8,   424, 504, 504),  # 496 x 80  (6.200:1)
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


def _gen_sienar_dark_2k():
    # 2048x2048 Dark Sienar Imperial Anodized Gunmetal Alloy
    # Crisp satin-metal roughness 0.24..0.42 (0.62..0.74 inside oil-grime crevices),
    # metallic 0.58..0.72 jumping to 0.94 on chipped panel bevels & recessed hex fasteners.
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=401)
    n2 = _fbm_noise(S, S, 4, seed=409)
    n3 = _fbm_noise(S, S, 4, seed=419)

    rng = np.random.default_rng(421)
    # Smooth directional brushed aerospace alloy grain
    brush_raw = rng.normal(0.0, 1.0, (512, 32)).astype(np.float32)
    brush = np.asarray(
        Image.fromarray(np.clip(brush_raw * 26 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5

    panel_im = Image.new("L", (S, S), 216)
    edge_im = Image.new("L", (S, S), 0)
    bolt_im = Image.new("L", (S, S), 128)
    crev_im = Image.new("L", (S, S), 0)
    pd = ImageDraw.Draw(panel_im)
    ed = ImageDraw.Draw(edge_im)
    bd = ImageDraw.Draw(bolt_im)
    cd = ImageDraw.Draw(crev_im)

    step = 512
    for x in range(0, S, step):
        pd.line([(x, 0), (x, S)], fill=34, width=6)
        cd.line([(x, 0), (x, S)], fill=235, width=10)
        ed.line([(x + 6, 0), (x + 6, S)], fill=210, width=4)
        ed.line([(x - 6, 0), (x - 6, S)], fill=185, width=4)
    for y in range(0, S, step):
        pd.line([(0, y), (S, y)], fill=34, width=6)
        cd.line([(0, y), (S, y)], fill=235, width=10)
        ed.line([(0, y + 6), (S, y + 6)], fill=205, width=4)
        ed.line([(0, y - 6), (S, y - 6)], fill=180, width=4)

    # Secondary crisp Imperial inspection hatches & recessed panel lines
    for gy in range(0, S, 512):
        for gx in range(0, S, 512):
            pd.rectangle([gx + 44, gy + 44, gx + 468, gy + 240], outline=52, width=4)
            cd.rectangle([gx + 44, gy + 44, gx + 468, gy + 240], outline=180, width=6)
            ed.rectangle([gx + 48, gy + 48, gx + 464, gy + 236], outline=175, width=3)
            # Subtle twin slotted vent grooves
            for si in range(3):
                sy = gy + 310 + si * 34
                pd.rectangle([gx + 70, sy, gx + 230, sy + 12], fill=54)
                cd.rectangle([gx + 68, sy - 2, gx + 232, sy + 14], fill=210)
            # Sparse refined countersunk hex fasteners at panel corners (NOT noisy polka-dots!)
            for rx, ry in [
                (gx + 24, gy + 24), (gx + 488, gy + 24),
                (gx + 24, gy + 488), (gx + 488, gy + 488),
                (gx + 256, gy + 24), (gx + 256, gy + 488),
                (gx + 24, gy + 256), (gx + 488, gy + 256),
            ]:
                bd.ellipse([rx - 5, ry - 5, rx + 5, ry + 5], fill=42)
                bd.regular_polygon((rx, ry, 3), n_sides=6, fill=218)
                cd.ellipse([rx - 6, ry - 6, rx + 6, ry + 6], outline=150, width=2)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.5)), dtype=np.float32) / 255.0
    bolt = np.asarray(bolt_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    crev = np.asarray(crev_im.filter(ImageFilter.GaussianBlur(2.4)), dtype=np.float32) / 255.0

    chip = np.clip(edge * (0.28 + 1.45 * np.clip(n2 - 0.38, 0.0, 1.0)), 0.0, 1.0)
    bolt_hi = (bolt > 0.72).astype(np.float32)
    grime_mask = np.clip(crev * 0.85 + np.clip((n1 - 0.60) * 1.4, 0.0, 1.0) * 0.32, 0.0, 1.0)
    scuff = np.clip((n3 - 0.64) * 1.8, 0.0, 1.0)

    # Dark Sienar blue-charcoal anodized gunmetal (Ref 3 & Ref 4!)
    base_r = 40.0 + (n1 - 0.5) * 14.0 + brush * 10.0 - grime_mask * 15.0
    base_g = 45.0 + (n1 - 0.5) * 14.0 + brush * 10.0 - grime_mask * 15.0
    base_b = 54.0 + (n1 - 0.5) * 15.0 + brush * 11.0 - grime_mask * 14.0

    # Bare bright chipped titanium-steel highlights on panel edges & bolts
    metal_hi = np.clip(chip * 0.72 + bolt_hi * 0.58 + scuff * 0.14, 0.0, 1.0)
    r = base_r * (1.0 - metal_hi) + 168.0 * metal_hi
    g = base_g * (1.0 - metal_hi) + 174.0 * metal_hi
    b = base_b * (1.0 - metal_hi) + 186.0 * metal_hi

    seam_ao = 0.28 + 0.72 * panel
    bolt_ao = 0.78 + 0.24 * bolt
    albedo = np.stack([r * seam_ao * bolt_ao, g * seam_ao * bolt_ao, b * seam_ao * bolt_ao], axis=-1)
    albedo_u8 = np.clip(albedo, 0, 255).astype(np.uint8)

    # Satin-metal roughness 0.24..0.40; bare chipped edge 0.18; oil crevices 0.64..0.74
    rough_clean = 0.30 + (n2 - 0.5) * 0.13 + brush * 0.05
    rough = rough_clean * (1.0 - grime_mask * 0.85) + 0.68 * (grime_mask * 0.85)
    rough = rough * (1.0 - metal_hi * 0.65) + 0.18 * (metal_hi * 0.65)
    rough = np.clip(rough, 0.16, 0.75)

    # Metallic: 0.64 baseline (0.58..0.72), 0.94 on chipped edges & fastener bosses
    metal = 0.64 + (n1 - 0.5) * 0.12 - grime_mask * 0.30
    metal = metal * (1.0 - metal_hi) + 0.94 * metal_hi
    metal = np.clip(metal, 0.22, 0.96)

    ao = np.clip(seam_ao * bolt_ao, 0.25, 1.0)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)

    height = panel * 0.62 + bolt * 0.22 + n2 * 0.09 + brush * 0.07
    normal_u8 = _height_to_normal(height, strength=3.2)

    return (
        _save_tex(albedo_u8, "lambda_sienar_dark_col.jpg", quality=88),
        _save_tex(orm, "lambda_sienar_dark_orm.jpg", quality=86),
        _save_tex(normal_u8, "lambda_sienar_dark_nrm.png", is_png=True),
    )


def _gen_brushed_steel_1k():
    # 1024x1024 Machined Brushed Steel / Chrome Hardware (metal=0.92..0.96, rough=0.14..0.26!)
    S = 1024
    rng = np.random.default_rng(503)
    n1 = _fbm_noise(S, S, 4, seed=509)
    streak_raw = rng.normal(0.0, 1.0, (512, 16)).astype(np.float32)
    streak = np.asarray(
        Image.fromarray(np.clip(streak_raw * 38 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BICUBIC),
        dtype=np.float32,
    ) / 255.0 - 0.5

    r = np.clip(174.0 + streak * 26.0 + (n1 - 0.5) * 14.0, 118, 232)
    g = np.clip(180.0 + streak * 26.0 + (n1 - 0.5) * 14.0, 122, 236)
    b = np.clip(190.0 + streak * 28.0 + (n1 - 0.5) * 14.0, 128, 244)
    albedo_u8 = np.stack([r, g, b], axis=-1).astype(np.uint8)

    rough = np.clip(0.19 + streak * 0.08 + (n1 - 0.5) * 0.06, 0.14, 0.26)
    metal = np.clip(0.94 + (n1 - 0.5) * 0.04, 0.92, 0.96)
    ao = np.clip(0.92 + streak * 0.10, 0.78, 1.0)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)

    height = 0.5 + streak * 0.34 + (n1 - 0.5) * 0.10
    normal_u8 = _height_to_normal(height, strength=1.5)

    return (
        _save_tex(albedo_u8, "lambda_brushed_steel_col.jpg", quality=88),
        _save_tex(orm, "lambda_brushed_steel_orm.jpg", quality=86),
        _save_tex(normal_u8, "lambda_brushed_steel_nrm.png", is_png=True),
    )


def _gen_sienar_trim_1k():
    # 1024x1024 Slotted Metallic Imperial Deck Grating (u=0..0.5) + Titanium Louver Ribs (u=0.5..1.0)
    S = 1024
    n1 = _fbm_noise(S, S, 4, seed=607)
    grate_im = Image.new("L", (S, S), 218)
    gd = ImageDraw.Draw(grate_im)
    for row in range(0, S, 64):
        for col in range(0, S // 2, 128):
            gd.rounded_rectangle([col + 14, row + 12, col + 114, row + 50], radius=10, fill=24)
            gd.rounded_rectangle([col + 12, row + 10, col + 116, row + 52], radius=11, outline=248, width=3)
    for row in range(0, S, 24):
        gd.rectangle([S // 2 + 6, row + 6, S - 6, row + 18], fill=50)
        gd.line([(S // 2 + 6, row + 5), (S - 6, row + 5)], fill=236, width=2)

    grate = np.asarray(grate_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    is_bar = (grate > 0.48).astype(np.float32)

    r = np.where(is_bar > 0.5, 94.0 + (n1 - 0.5) * 18.0, 14.0 + n1 * 8.0)
    g = np.where(is_bar > 0.5, 100.0 + (n1 - 0.5) * 18.0, 16.0 + n1 * 8.0)
    b = np.where(is_bar > 0.5, 110.0 + (n1 - 0.5) * 18.0, 20.0 + n1 * 8.0)
    albedo_u8 = np.stack([np.clip(r, 0, 255), np.clip(g, 0, 255), np.clip(b, 0, 255)], axis=-1).astype(np.uint8)

    rough = np.where(is_bar > 0.5, np.clip(0.24 + (n1 - 0.5) * 0.08, 0.16, 0.32), 0.78)
    metal = np.where(is_bar > 0.5, np.clip(0.88 + (n1 - 0.5) * 0.06, 0.82, 0.94), 0.12)
    ao = np.clip(0.22 + 0.78 * grate, 0.18, 1.0)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)

    height = grate * 0.88 + n1 * 0.12
    normal_u8 = _height_to_normal(height, strength=4.0)

    return (
        _save_tex(albedo_u8, "lambda_sienar_trim_col.jpg", quality=88),
        _save_tex(orm, "lambda_sienar_trim_orm.jpg", quality=86),
        _save_tex(normal_u8, "lambda_sienar_trim_nrm.png", is_png=True),
    )


def _gen_imperial_plastic_512():
    # 512x512 Smooth Molded Imperial Satin-Gloss ABS Polymer Plastic
    # TRUE DIELECTRIC: metallic = 0.0 everywhere, crisp molded roughness = 0.18..0.32!
    # Paired with Blender 5.3 Coat Weight = 0.78, Coat Roughness = 0.10, Specular IOR = 0.60
    # for unmistakable crisp white Fresnel highlights!
    S = 512
    n1 = _fbm_noise(S, S, 4, seed=701)
    n2 = _fbm_noise(S, S, 5, seed=709)

    mold_im = Image.new("L", (S, S), 226)
    md = ImageDraw.Draw(mold_im)
    for x in range(0, S, 128):
        md.line([(x, 0), (x, S)], fill=98, width=2)
    for y in range(0, S, 128):
        md.line([(0, y), (S, y)], fill=98, width=2)
    mold = np.asarray(mold_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0

    r = np.clip((20.0 + (n1 - 0.5) * 6.0) * (0.65 + 0.35 * mold), 11, 34)
    g = np.clip((23.0 + (n1 - 0.5) * 6.0) * (0.65 + 0.35 * mold), 13, 38)
    b = np.clip((28.0 + (n1 - 0.5) * 7.0) * (0.65 + 0.35 * mold), 16, 44)
    albedo_u8 = np.stack([r, g, b], axis=-1).astype(np.uint8)

    rough = np.clip(0.23 + (n1 - 0.5) * 0.09 + (1.0 - mold) * 0.12, 0.18, 0.32)
    metal = np.zeros((S, S), dtype=np.float32)
    ao = np.clip(0.68 + 0.32 * mold, 0.52, 1.0)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)

    height = mold * 0.76 + n2 * 0.14 + n1 * 0.10
    normal_u8 = _height_to_normal(height, strength=1.1)

    return (
        _save_tex(albedo_u8, "lambda_imperial_plastic_col.jpg", quality=88),
        _save_tex(orm, "lambda_imperial_plastic_orm.jpg", quality=86),
        _save_tex(normal_u8, "lambda_imperial_plastic_nrm.png", is_png=True),
    )


def _gen_seat_leather_512():
    # 512x512 Matte Pebbled Dark Seat Leather (metallic=0.0, rough=0.56..0.68)
    S = 512
    n1 = _fbm_noise(S, S, 5, seed=809)
    n2 = _fbm_noise(S, S, 6, seed=811)
    stitch_im = Image.new("L", (S, S), 210)
    sd = ImageDraw.Draw(stitch_im)
    for y in range(64, S, 128):
        sd.line([(0, y), (S, y)], fill=65, width=4)
    stitch = np.asarray(stitch_im.filter(ImageFilter.GaussianBlur(1.4)), dtype=np.float32) / 255.0

    r = np.clip((30.0 + (n1 - 0.5) * 10.0) * (0.55 + 0.45 * stitch), 12, 48)
    g = np.clip((28.0 + (n1 - 0.5) * 9.0) * (0.55 + 0.45 * stitch), 11, 45)
    b = np.clip((29.0 + (n1 - 0.5) * 9.0) * (0.55 + 0.45 * stitch), 12, 46)
    albedo_u8 = np.stack([r, g, b], axis=-1).astype(np.uint8)

    rough = np.clip(0.62 + (n2 - 0.5) * 0.12 + (1.0 - stitch) * 0.08, 0.56, 0.68)
    metal = np.zeros((S, S), dtype=np.float32)
    ao = np.clip(0.55 + 0.45 * stitch, 0.45, 1.0)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)

    height = stitch * 0.58 + n2 * 0.32 + n1 * 0.10
    normal_u8 = _height_to_normal(height, strength=2.2)

    return (
        _save_tex(albedo_u8, "lambda_seat_leather_col.jpg", quality=88),
        _save_tex(orm, "lambda_seat_leather_orm.jpg", quality=86),
        _save_tex(normal_u8, "lambda_seat_leather_nrm.png", is_png=True),
    )


def _gen_lambda_hud_preview_512():
    # Crisp 512x512 Jedi: Survivor Imperial Crimson-Red & Ice-White Diegetic HUD Atlas
    S = 512
    im = Image.new("RGB", (S, S), (7, 5, 7))
    dr = ImageDraw.Draw(im)
    f_xs = _load_pil_font(9)
    f_sm = _load_pil_font(11)

    crm = (255, 56, 30)
    crm_hi = (255, 120, 74)
    crm_mid = (188, 32, 18)
    crm_dim = (56, 12, 10)
    wht = (242, 248, 255)
    wht_dim = (144, 160, 178)
    amb = (255, 166, 48)
    blu = (64, 168, 255)
    bg_dark = (12, 5, 6)

    def box(key, bg=bg_dark, border=crm_mid):
        x0, y0, x1, y1 = HUD_RECTS[key]
        dr.rectangle([x0, y0, x1, y1], fill=bg, outline=border, width=2)
        return x0, y0, x1, y1

    # 1. L_CENTER_MAIN: Iconic 3-section Jedi: Survivor Imperial crimson tactical display
    #    with GLOWING WHITE WIREFRAME 3D GLOBE in the center! (Ref 4!)
    x0, y0, x1, y1 = box("L_CENTER_MAIN", (14, 5, 6), crm)
    cx = (x0 + x1) // 2
    cy = (y0 + y1) // 2

    bay_l_x1 = x0 + 178
    bay_r_x0 = x1 - 178
    dr.line([(bay_l_x1, y0 + 6), (bay_l_x1, y1 - 6)], fill=crm_mid, width=2)
    dr.line([(bay_r_x0, y0 + 6), (bay_r_x0, y1 - 6)], fill=crm_mid, width=2)

    # Left bay: circular targeting dial + stepped crimson vertical columns
    lcx, lcy = x0 + 60, cy + 2
    for rr, col, wid in [(36, crm_mid, 2), (24, crm, 2), (12, crm_hi, 2)]:
        dr.ellipse([lcx - rr, lcy - rr, lcx + rr, lcy + rr], outline=col, width=wid)
    dr.pieslice([lcx - 32, lcy - 32, lcx + 32, lcy + 32], 140, 260, fill=crm)
    dr.ellipse([lcx - 16, lcy - 16, lcx + 16, lcy + 16], fill=(16, 5, 6), outline=crm_hi, width=2)
    dr.line([(lcx - 42, lcy), (lcx + 42, lcy)], fill=crm_mid, width=1)
    dr.line([(lcx, lcy - 42), (lcx, lcy + 42)], fill=crm_mid, width=1)
    for bi in range(8):
        by = y0 + 16 + bi * 11
        bw = 26 + ((bi * 19) % 36)
        dr.rectangle([x0 + 112, by, x0 + 112 + bw, by + 7], fill=crm if bi % 3 != 0 else crm_hi)
    dr.text((x0 + 10, y0 + 8), "SIENAR T-4A", fill=crm_hi, font=f_xs)

    # Center bay: BOLD GLOWING ICE-WHITE WIREFRAME 3D GLOBE inside tactical bracket (Ref 4!)
    gr = 42
    dr.ellipse([cx - gr - 8, cy - gr - 8, cx + gr + 8, cy + gr + 8], outline=crm_mid, width=2)
    dr.arc([cx - gr - 12, cy - gr - 12, cx + gr + 12, cy + gr + 12], 200, 340, fill=crm, width=3)
    dr.arc([cx - gr - 12, cy - gr - 12, cx + gr + 12, cy + gr + 12], 20, 160, fill=crm, width=3)
    dr.ellipse([cx - gr, cy - gr, cx + gr, cy + gr], fill=(16, 20, 28), outline=wht, width=3)
    for rx_f in (0.30, 0.64, 0.88):
        rx = int(gr * rx_f)
        dr.ellipse([cx - rx, cy - gr, cx + rx, cy + gr], outline=wht_dim, width=2)
    for dy_f in (-0.54, -0.26, 0.0, 0.26, 0.54):
        ly = cy + int(gr * dy_f)
        hw_l = int(gr * math.sqrt(max(0.0, 1.0 - dy_f * dy_f)))
        dr.arc([cx - hw_l, ly - 8, cx + hw_l, ly + 8], 0, 360, fill=wht if dy_f == 0.0 else wht_dim, width=2)
    dr.line([(cx - gr + 5, cy + 16), (cx + gr - 5, cy - 16)], fill=wht, width=2)
    for gx, gy in [(cx - 12, cy - 10), (cx + 15, cy + 8), (cx + 2, cy - 18)]:
        dr.ellipse([gx - 3, gy - 3, gx + 3, gy + 3], fill=wht)
    # Flanking crimson power wedges bracketing the center globe (Ref 4!)
    for sx in (-1, 1):
        for ri in range(6):
            ry = y0 + 18 + ri * 15
            wx0 = cx + sx * (gr + 15)
            wx1 = cx + sx * (gr + 29 + (ri % 3) * 4)
            dr.rectangle([min(wx0, wx1), ry, max(wx0, wx1), ry + 10], fill=crm if ri < 4 else crm_hi)

    # Right bay: Bold stepped crimson signal block + white/red telemetry tiles (Ref 4!)
    rx0 = bay_r_x0 + 10
    dr.rectangle([rx0, y0 + 12, x1 - 10, y0 + 76], fill=crm_dim, outline=crm, width=2)
    bar_hs = [38, 48, 54, 44, 28, 36, 50, 56, 46, 32, 24]
    bw_r = 12
    for bi, bh in enumerate(bar_hs):
        bx = rx0 + 6 + bi * (bw_r + 2)
        if bx + bw_r < x1 - 12:
            dr.rectangle([bx, y0 + 74 - bh, bx + bw_r, y0 + 74], fill=crm if bi % 4 != 0 else crm_hi)
    for ti in range(4):
        tx = rx0 + ti * 38
        dr.rectangle([tx, y0 + 84, tx + 32, y1 - 12], fill=(28, 8, 8), outline=crm, width=2)
        dr.rectangle([tx + 5, y0 + 90, tx + 26, y1 - 18], fill=wht if ti == 1 else crm_hi)

    # 2. L_LEFT_MFD: Sloped crimson Lambda-class T-4a 3-wing shuttle schematic & shields
    x0, y0, x1, y1 = box("L_LEFT_MFD", (14, 5, 6), crm)
    for gx in range(x0 + 18, x1 - 10, 24):
        dr.line([(gx, y0 + 10), (gx, y1 - 10)], fill=crm_dim, width=1)
    for gy in range(y0 + 16, y1 - 8, 18):
        dr.line([(x0 + 8, gy), (x1 - 8, gy)], fill=crm_dim, width=1)
    scx, scy = (x0 + x1) // 2, (y0 + y1) // 2 + 6
    dr.arc([scx - 56, scy - 46, scx + 56, scy + 46], 200, 340, fill=crm_hi, width=3)
    dr.arc([scx - 56, scy - 46, scx + 56, scy + 46], 20, 160, fill=crm, width=3)
    dr.polygon([(scx, scy - 38), (scx + 8, scy + 22), (scx - 8, scy + 22)], outline=crm_hi, fill=(48, 12, 10))
    dr.line([(scx, scy - 38), (scx, scy + 26)], fill=wht, width=2)
    dr.polygon([(scx - 8, scy - 2), (scx - 48, scy + 28), (scx - 36, scy + 34), (scx - 6, scy + 14)],
               outline=crm_hi, fill=(44, 10, 8))
    dr.polygon([(scx + 8, scy - 2), (scx + 48, scy + 28), (scx + 36, scy + 34), (scx + 6, scy + 14)],
               outline=crm_hi, fill=(44, 10, 8))
    dr.text((x0 + 18, y0 + 10), "SHD 100%  HULL", fill=crm_hi, font=f_sm)
    for bi in range(5):
        dr.rectangle([x0 + 10, y1 - 18 - bi * 11, x0 + 36, y1 - 11 - bi * 11], fill=crm)
        dr.rectangle([x1 - 36, y1 - 18 - bi * 11, x1 - 10, y1 - 11 - bi * 11], fill=crm_hi)

    # 3. L_RIGHT_MFD: Sloped crimson heading radar & 3-ability Imperial display
    x0, y0, x1, y1 = box("L_RIGHT_MFD", (14, 5, 6), crm)
    rcx, rcy = x0 + 82, (y0 + y1) // 2 + 4
    for rr in (46, 32, 18):
        dr.ellipse([rcx - rr, rcy - rr, rcx + rr, rcy + rr], outline=crm_mid, width=2)
    dr.line([(rcx - 48, rcy), (rcx + 48, rcy)], fill=crm_dim, width=1)
    dr.line([(rcx, rcy - 48), (rcx, rcy + 48)], fill=crm_dim, width=1)
    dr.line([(rcx, rcy), (rcx + 32, rcy - 30)], fill=crm_hi, width=2)
    for bx, by, bc in [(rcx - 18, rcy - 20, wht), (rcx + 22, rcy - 12, crm_hi), (rcx - 10, rcy + 24, amb)]:
        dr.ellipse([bx - 4, by - 4, bx + 4, by + 4], fill=bc)
    dr.text((x0 + 10, y0 + 6), "TAC RADAR", fill=crm_hi, font=f_sm)
    for ti, lbl in enumerate(["TUR", "SHD", "BST"]):
        ty0 = y0 + 18 + ti * 32
        dr.rectangle([x1 - 76, ty0, x1 - 10, ty0 + 24], fill=(42, 10, 10), outline=crm_hi, width=2)
        dr.text((x1 - 62, ty0 + 5), lbl, fill=wht if ti == 1 else crm_hi, font=f_sm)

    # 4. L_PEDESTAL_STRIP: Lower center pedestal crimson Aurebesh digital telemetry strip (Ref 4!)
    x0, y0, x1, y1 = box("L_PEDESTAL_STRIP", (14, 4, 4), crm)
    for ci in range(4):
        cx0 = x0 + 10 + ci * 56
        dr.rectangle([cx0, y0 + 9, cx0 + 48, y1 - 9], fill=(38, 8, 8), outline=crm_mid, width=2)
        for seg in range(3):
            sx = cx0 + 6 + seg * 13
            dr.rectangle([sx, y0 + 15, sx + 9, y1 - 15], fill=crm_hi if (ci + seg) % 2 == 0 else crm)

    # 5. L_TOP_STRIPS: Upper thin horizontal left/right annunciator strips (Ref 4!)
    x0, y0, x1, y1 = box("L_TOP_STRIPS", (10, 10, 14), crm_mid)
    cols_strip = [crm, amb, amb, wht, wht, blu, amb, crm, wht, blu, amb, crm]
    for si, sc in enumerate(cols_strip):
        sx = x0 + 8 + si * 19
        dr.rectangle([sx, y0 + 10, sx + 13, y1 - 10], fill=sc, outline=(28, 30, 36), width=1)

    # 6. L_OVERHEAD_HUD: Overhead Imperial avionics switch/status bays (Ref 2!)
    x0, y0, x1, y1 = box("L_OVERHEAD_HUD", (10, 11, 14), (70, 76, 88))
    for bi in range(3):
        bx0 = x0 + 8 + bi * 162
        bx1 = bx0 + 152
        dr.rectangle([bx0, y0 + 6, bx1, y1 - 6], fill=(16, 18, 22), outline=(82, 88, 98), width=2)
        if bi == 1:
            dr.text((bx0 + 14, y0 + 11), "HYPERDRIVE MOTIVATOR", fill=wht, font=f_xs)
            for ri in range(2):
                for ci in range(6):
                    kx = bx0 + 12 + ci * 22
                    ky = y0 + 28 + ri * 20
                    kc = crm_hi if (ri == 0 and ci in (1, 4)) else (blu if ci == 2 else (amb if ci == 5 else wht))
                    dr.rectangle([kx, ky, kx + 15, ky + 13], fill=kc)
        else:
            dr.rectangle([bx0 + 8, y0 + 12, bx0 + 74, y1 - 12], fill=(22, 8, 8), outline=crm, width=2)
            for wi in range(4):
                wy = y0 + 20 + wi * 11
                dr.line([(bx0 + 14, wy), (bx0 + 66, wy + (4 if wi % 2 == 0 else -4))], fill=crm_hi, width=2)
            for ri in range(3):
                for ci in range(3):
                    kx = bx0 + 84 + ci * 20
                    ky = y0 + 14 + ri * 18
                    kc = wht if (ri + ci) % 3 == 0 else (crm if (ri + ci) % 3 == 1 else amb)
                    dr.rectangle([kx, ky, kx + 13, ky + 11], fill=kc)

    # 7. L_SIDE_CONSOLES: Port & starboard side-wall crimson waveform & status screens (Ref 3!)
    x0, y0, x1, y1 = box("L_SIDE_CONSOLES", (14, 5, 6), crm)
    mid_x = (x0 + x1) // 2
    dr.rectangle([x0 + 8, y0 + 8, mid_x - 8, y1 - 8], fill=(18, 5, 5), outline=crm, width=2)
    pts = []
    for px in range(x0 + 14, mid_x - 14, 6):
        t = (px - x0) * 0.14
        py = (y0 + y1) // 2 + int(math.sin(t) * 16.0 + math.sin(t * 2.7) * 8.0)
        pts.append((px, py))
    if len(pts) >= 2:
        dr.line(pts, fill=crm_hi, width=3)
    dr.line([(x0 + 12, (y0 + y1) // 2), (mid_x - 12, (y0 + y1) // 2)], fill=crm_mid, width=1)
    dr.rectangle([mid_x + 8, y0 + 8, x1 - 8, y1 - 8], fill=(18, 5, 5), outline=crm, width=2)
    for gx in range(mid_x + 18, x1 - 12, 22):
        dr.line([(gx, y0 + 10), (gx - 12, y1 - 10)], fill=crm_mid, width=1)
    for gy in range(y0 + 18, y1 - 10, 14):
        dr.line([(mid_x + 12, gy), (x1 - 12, gy)], fill=crm_dim, width=1)
    for bi in range(6):
        bx = mid_x + 20 + bi * 34
        dr.rectangle([bx, y0 + 22 + (bi % 2) * 14, bx + 24, y0 + 44 + (bi % 2) * 10],
                     fill=crm if bi % 3 != 0 else crm_hi)

    return _save_tex(np.asarray(im, dtype=np.uint8), "lambda_hud_preview_512.png", is_png=True)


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
    dark_c, dark_orm, dark_n = _gen_sienar_dark_2k()
    steel_c, steel_orm, steel_n = _gen_brushed_steel_1k()
    trim_c, trim_orm, trim_n = _gen_sienar_trim_1k()
    plas_c, plas_orm, plas_n = _gen_imperial_plastic_512()
    leath_c, leath_orm, leath_n = _gen_seat_leather_512()
    hud_p = _gen_lambda_hud_preview_512()

    mats = {
        # 1. Dark Sienar Imperial Anodized Gunmetal (metal 0.58..0.72 / 0.94 chipped, rough 0.24..0.42)
        "sienar_dark": _make_pbr_mat(
            "Lambda_Sienar_Dark", dark_c, dark_orm, dark_n,
            normal_strength=0.92, spec_ior=0.55, coat_w=0.0
        ),
        # 2. Machined Brushed Steel / Chrome Hardware (metal 0.92..0.96, rough 0.14..0.26)
        "brushed_steel": _make_pbr_mat(
            "Lambda_Brushed_Steel", steel_c, steel_orm, steel_n,
            normal_strength=0.60, spec_ior=0.55, coat_w=0.0
        ),
        # 3. Imperial Slotted Deck Grating & Brushed Titanium Louver Trim
        "sienar_trim": _make_pbr_mat(
            "Lambda_Sienar_Trim", trim_c, trim_orm, trim_n,
            normal_strength=1.00, spec_ior=0.55, coat_w=0.0
        ),
        # 4. Molded Imperial Gloss/Satin Plastic (TRUE dielectric metal=0.0, rough=0.18..0.32, Coat=0.78/0.10!)
        "imperial_plastic": _make_pbr_mat(
            "Lambda_Imperial_Plastic", plas_c, plas_orm, plas_n,
            normal_strength=0.50, spec_ior=0.60, coat_w=0.78, coat_r=0.10
        ),
        # 5. Matte Textured Rubber Grips & Dust Boots (metal=0.0, rough=0.40)
        "rubber_grip": _make_solid_mat(
            "Lambda_Rubber_Grip", (0.030, 0.033, 0.038),
            rough=0.40, metal=0.0, spec_ior=0.48, coat_w=0.08, coat_r=0.35
        ),
        # 6. Matte Pebbled Dark Seat Leather (metal=0.0, rough=0.56..0.68)
        "seat_leather": _make_pbr_mat(
            "Lambda_Seat_Leather", leath_c, leath_orm, leath_n,
            normal_strength=0.82, spec_ior=0.42, coat_w=0.0
        ),
        # 7. Crisp Glowing Imperial White Wall Light-Slit Bars (Ref 3!)
        "bulkhead_light": _make_solid_mat(
            "Lambda_Bulkhead_Light", (0.95, 0.98, 1.0),
            rough=0.06, metal=0.0, spec_ior=0.62, coat_w=1.0, coat_r=0.04,
            emissive=(0.94, 0.97, 1.0), em_str=5.2
        ),
        # 8. Polished Glass/Polycarbonate Indicator Jewels (metal=0.0, rough=0.06, Coat=1.0/0.04!)
        "led_amber": _make_solid_mat(
            "Lambda_LED_Amber", (1.0, 0.50, 0.10),
            rough=0.06, metal=0.0, spec_ior=0.65, coat_w=1.0, coat_r=0.04,
            emissive=(1.0, 0.48, 0.08), em_str=4.2
        ),
        "led_red": _make_solid_mat(
            "Lambda_LED_Red", (1.0, 0.14, 0.08),
            rough=0.06, metal=0.0, spec_ior=0.65, coat_w=1.0, coat_r=0.04,
            emissive=(1.0, 0.12, 0.06), em_str=4.2
        ),
        "led_blue": _make_solid_mat(
            "Lambda_LED_Blue", (0.18, 0.56, 1.0),
            rough=0.06, metal=0.0, spec_ior=0.65, coat_w=1.0, coat_r=0.04,
            emissive=(0.14, 0.52, 1.0), em_str=4.8
        ),
        "led_white": _make_solid_mat(
            "Lambda_LED_White", (0.94, 0.97, 1.0),
            rough=0.06, metal=0.0, spec_ior=0.65, coat_w=1.0, coat_r=0.04,
            emissive=(0.92, 0.96, 1.0), em_str=4.4
        ),
    }

    # 9. Native Backlit Display Material (EXACT naming: Lambda_cockpit-HUD!)
    hud_mat = bpy.data.materials.new(name="Lambda_cockpit-HUD")
    hud_mat.use_nodes = True
    nt = hud_mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex_h = nt.nodes.new("ShaderNodeTexImage")
    tex_h.image = bpy.data.images.load(hud_p, check_existing=True)
    tex_h.image.colorspace_settings.name = "sRGB"
    tex_h.image.pack()
    _set_bsdf_input(bsdf, "Roughness", 0.09)
    _set_bsdf_input(bsdf, "Metallic", 0.0)
    _set_bsdf_input(bsdf, "Specular IOR Level", 0.60)
    _set_bsdf_input(bsdf, "Coat Weight", 0.85)
    _set_bsdf_input(bsdf, "Coat Roughness", 0.06)
    _set_bsdf_input(bsdf, "Emission Strength", 2.4)
    nt.links.new(tex_h.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex_h.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["hud"] = hud_mat

    # 10. Native Panoramic Viewport Glass Material (EXACT naming: Lambda_Canopy_Glass!)
    g_mat = bpy.data.materials.new(name="Lambda_Canopy_Glass")
    g_mat.use_nodes = True
    g_bsdf = g_mat.node_tree.nodes.get("Principled BSDF")
    _set_bsdf_input(g_bsdf, "Base Color", (0.54, 0.74, 0.92, 1.0))
    _set_bsdf_input(g_bsdf, "Roughness", 0.04)
    _set_bsdf_input(g_bsdf, "Metallic", 0.04)
    _set_bsdf_input(g_bsdf, "Specular IOR Level", 0.62)
    _set_bsdf_input(g_bsdf, "Alpha", 0.09)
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


def _apply_box_uv(bm, scale=1.25, u_min=0.0, u_max=1.0, v_min=0.0, v_max=1.0, faces=None):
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
                         bevel_w=0.004, bevel_segs=1, mat_idx=0, uv_rect=None, uv_scale=1.25):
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


def _add_trapezoid_prism(bm, origin, right, up, fwd, w_bot, w_top, depth, height,
                         bevel_w=0.006, bevel_segs=2, mat_idx=0, uv_scale=1.25):
    prev = set(bm.faces)
    hwb, hwt, hd, hh = w_bot * 0.5, w_top * 0.5, depth * 0.5, height * 0.5
    local_pts = [
        (-hwb, -hd, -hh), ( hwb, -hd, -hh), ( hwt, -hd,  hh), (-hwt, -hd,  hh),
        (-hwb,  hd, -hh), ( hwb,  hd, -hh), ( hwt,  hd,  hh), (-hwt,  hd,  hh),
    ]
    vs = [bm.verts.new(origin + right * px + fwd * py + up * pz) for px, py, pz in local_pts]
    quads = [
        (0, 3, 2, 1), (4, 5, 6, 7),
        (0, 1, 5, 4), (2, 3, 7, 6),
        (0, 4, 7, 3), (1, 2, 6, 5),
    ]
    for q in quads:
        bm.faces.new([vs[i] for i in q])
    edges = list({e for v in vs for e in v.link_edges})
    if bevel_w > 0.0:
        bmesh.ops.bevel(bm, geom=edges, offset=bevel_w, segments=bevel_segs,
                        profile=0.5, affect="EDGES", clamp_overlap=True)
    faces = [f for f in bm.faces if f not in prev]
    for f in faces:
        f.material_index = mat_idx
    _apply_box_uv(bm, scale=uv_scale, faces=faces)
    return faces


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


def _add_swept_tube(bm, pts, radius, segs=24, mat_idx=0, cap_ends=True):
    n_pts = len(pts)
    if n_pts < 2:
        return []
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
            n_ax = (prev_n - tan * prev_n.dot(tan))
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
    for i in range(n_pts - 1):
        rA, rB = rings[i], rings[i + 1]
        for k in range(segs):
            nk = (k + 1) % segs
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = mat_idx
            faces.append(f)
    if cap_ends:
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
            n_ax = (prev_n - tan * prev_n.dot(tan))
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
    _apply_box_uv(bm, scale=1.25, faces=faces)
    return faces


def _add_recessed_bezel(bm, origin, right, up, fwd, lc_x, lc_y, lc_z, w, h,
                        frame_t=0.012, depth=0.018, mat_idx=0, bolt_mat_idx=None):
    hw, hh = w * 0.5, h * 0.5
    _add_bevel_box_frame(bm, origin, right, up, fwd, (lc_x, lc_y, lc_z + hh + frame_t * 0.5),
                         (w + frame_t * 2.0, depth, frame_t), 0.0025, 1, mat_idx)
    _add_bevel_box_frame(bm, origin, right, up, fwd, (lc_x, lc_y, lc_z - hh - frame_t * 0.5),
                         (w + frame_t * 2.0, depth, frame_t), 0.0025, 1, mat_idx)
    _add_bevel_box_frame(bm, origin, right, up, fwd, (lc_x - hw - frame_t * 0.5, lc_y, lc_z),
                         (frame_t, depth, h + frame_t * 0.4), 0.0025, 1, mat_idx)
    _add_bevel_box_frame(bm, origin, right, up, fwd, (lc_x + hw + frame_t * 0.5, lc_y, lc_z),
                         (frame_t, depth, h + frame_t * 0.4), 0.0025, 1, mat_idx)
    if bolt_mat_idx is not None:
        for sx in (-1.0, 1.0):
            for sz in (-1.0, 1.0):
                bc = (origin + right * (lc_x + sx * (hw + frame_t * 0.5))
                      + fwd * (lc_y - depth * 0.5)
                      + up * (lc_z + sz * (hh + frame_t * 0.5)))
                # Hexagonal industrial fastener head (6-sided hex bolt, clean 24 tris!)
                _add_cylinder(bm, bc + fwd * 0.002, bc - fwd * 0.004, 0.0038, 0.0034,
                              segs=6, bevel_caps=0.0, mat_idx=bolt_mat_idx)


def _add_wall_light_stack(bm, origin, right, up, fwd, n_bars=4, bar_w=0.088, bar_h=0.012,
                          spacing=0.024, frame_mat=0, plas_mat=2, light_mat=5):
    tot_h = n_bars * spacing + 0.030
    _add_bevel_box_frame(bm, origin, right, up, fwd, (0.0, 0.012, 0.0),
                         (bar_w + 0.030, 0.024, tot_h), 0.004, 1, frame_mat)
    _add_bevel_box_frame(bm, origin, right, up, fwd, (0.0, 0.002, 0.0),
                         (bar_w + 0.014, 0.010, tot_h - 0.014), 0.002, 1, plas_mat)
    z0 = -0.5 * (n_bars - 1) * spacing
    for i in range(n_bars):
        zz = z0 + i * spacing
        _add_bevel_box_frame(bm, origin, right, up, fwd, (0.0, -0.004, zz),
                             (bar_w, 0.006, bar_h), 0.0012, 1, light_mat)


# ==============================================================================
# 4. STRUCTURAL HULL, WIDE PANORAMIC SLIT, SHARP A-PILLARS & OVERHEAD BAY
# ==============================================================================

def _build_hull_structure(mats):
    # Mat indices:
    # 0=sienar_dark, 1=brushed_steel, 2=imperial_plastic, 3=rubber_grip,
    # 4=sienar_trim, 5=bulkhead_light, 6=led_amber, 7=led_red, 8=led_blue, 9=led_white
    obj = _new_mesh_obj("Lambda_Hull_Structure", [
        mats["sienar_dark"], mats["brushed_steel"], mats["imperial_plastic"],
        mats["rubber_grip"], mats["sienar_trim"], mats["bulkhead_light"],
        mats["led_amber"], mats["led_red"], mats["led_blue"], mats["led_white"],
    ])
    bm = bmesh.new()
    ovh_hud = {}

    # ------------------------------------------------------------------
    # 1. WIDE PANORAMIC IMPERIAL HORIZONTAL VIEWPORT SLIT (+-46 deg H!)
    #    Single crisp inward-sloping Sienar A-pillar on each side (Ref 1 & 3!)
    #    Hull tapers cleanly inward going forward (Ref 5 deckplan!)
    # ------------------------------------------------------------------
    for sx in (-1.0, 1.0):
        # Single sharp beveled dark-charcoal Sienar side A-pillar sloping inward:
        # Bottom: (+-0.91, 0.90, -0.24) -> h_deg = +-45.3 deg
        # Top:    (+-0.74, 0.86, +0.47) -> h_deg = +-40.7 deg
        p_bot = Vector((sx * 0.91, 0.90, -0.24))
        p_mid = Vector((sx * 0.83, 0.88,  0.11))
        p_top = Vector((sx * 0.74, 0.86,  0.47))
        _add_swept_chamfer_beam(bm, [p_bot, p_mid, p_top], 0.084, 0.102, mat_idx=0)
        # Inner dark rubber viewport gasket & molded glossy trim strip
        _add_swept_chamfer_beam(bm, [
            p_bot + Vector((-sx * 0.040, 0.024, 0.0)),
            p_mid + Vector((-sx * 0.040, 0.024, 0.0)),
            p_top + Vector((-sx * 0.040, 0.024, 0.0)),
        ], 0.022, 0.024, mat_idx=3)
        # Brushed steel machined reinforcement clamp collars on A-pillar
        for frac in (0.28, 0.78):
            cp = p_bot.lerp(p_top, frac) + Vector((-sx * 0.032, -0.024, 0.0))
            _add_bevel_box_frame(bm, cp, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                                 (0.0, 0.0, 0.0), (0.034, 0.064, 0.022), 0.003, 1, 1)

        # Sweeping nose corner brow rail tapering cleanly inward toward forward windshield nose!
        f_top = Vector((sx * 0.68, 1.24, 0.565))
        f_bot = Vector((sx * 0.80, 1.32, -0.225))
        b_bot = Vector((sx * 0.95, 0.22, -0.24))
        b_top = Vector((sx * 0.78, 0.22,  0.50))
        _add_swept_chamfer_beam(bm, [f_top, p_top, b_top], 0.070, 0.076, mat_idx=0)
        _add_swept_chamfer_beam(bm, [f_bot, p_bot, b_bot], 0.064, 0.070, mat_idx=0)

        # Heavy vertical B-pillar at y = 0.22 framing aft edge of side quarter-window
        _add_swept_chamfer_beam(bm, [
            Vector((sx * 0.96, 0.22, -0.76)), b_bot, b_top, Vector((sx * 0.66, 0.22, 0.66))
        ], 0.090, 0.100, mat_idx=0)

        # Flush-mounted Jedi: Survivor Glowing White Horizontal Light-Slit Stacks on A-pillar & B-pillar! (Ref 3!)
        # Seated 100% flush on the inward-facing beveled face of the A-pillar (zero glass overhang!)
        ap_pt = p_bot.lerp(p_top, 0.36) + Vector((-sx * 0.016, -0.016, 0.0))
        ap_o, ap_r, ap_u, ap_f = _make_panel_frame(ap_pt, yaw_deg=sx * -80.0, pitch_deg=-8.0)
        _add_wall_light_stack(bm, ap_o, ap_r, ap_u, ap_f, n_bars=4, bar_w=0.062, bar_h=0.010,
                              spacing=0.019, frame_mat=0, plas_mat=2, light_mat=5)

        bp_o, bp_r, bp_u, bp_f = _make_panel_frame((sx * 0.87, 0.20, 0.04), yaw_deg=sx * -78.0, pitch_deg=-6.0)
        _add_wall_light_stack(bm, bp_o, bp_r, bp_u, bp_f, n_bars=5, bar_w=0.082, bar_h=0.011,
                              spacing=0.021, frame_mat=0, plas_mat=2, light_mat=5)

    # ------------------------------------------------------------------
    # 2. HEAVY IMPERIAL OVERHEAD SWITCH / AVIONICS OVERHANG (Ref 1 & Ref 2!)
    #    Positioned boldly right above +23.8 deg V so it unmistakably crowns
    #    the wide horizontal viewport slit in Pilot Eye POV!
    #    Check: at y=1.24, tan(24.0 deg) = 0.4452 -> z >= 0.552
    #           at y=0.88, tan(24.0 deg) = 0.4452 -> z >= 0.392
    # ------------------------------------------------------------------
    # Sweeping dark Imperial forward viewport upper brow lintel (y=1.24, underside z=0.555 -> +24.1 deg!)
    brow_o, brow_r, brow_u, brow_f = _make_panel_frame((0.0, 1.24, 0.602), 0.0, 0.0)
    _add_bevel_box_frame(bm, brow_o, brow_r, brow_u, brow_f, (0.0, 0.0, 0.0),
                         (1.48, 0.14, 0.094), bevel_w=0.010, bevel_segs=2, mat_idx=0)
    _add_bevel_box_frame(bm, brow_o, brow_r, brow_u, brow_f, (0.0, 0.045, -0.036),
                         (1.44, 0.036, 0.022), bevel_w=0.004, bevel_segs=1, mat_idx=3)

    # Heavy Stepped Central Imperial Overhead Switch Bay (Mandalorian/ROTJ Ref 2!)
    # Center at (0.0, 0.90, 0.525), pitch_deg = -24 deg -> faces down cleanly toward pilot eye!
    ovc_o, ovc_r, ovc_u, ovc_f = _make_panel_frame((0.0, 0.90, 0.525), yaw_deg=0.0, pitch_deg=-24.0)
    _add_bevel_box_frame(bm, ovc_o, ovc_r, ovc_u, ovc_f, (0.0, 0.06, 0.045),
                         (0.54, 0.28, 0.155), bevel_w=0.011, bevel_segs=2, mat_idx=0)
    # Glossy molded black Imperial plastic switch bay faceplate
    _add_bevel_box_frame(bm, ovc_o, ovc_r, ovc_u, ovc_f, (0.0, -0.072, 0.020),
                         (0.48, 0.024, 0.102), bevel_w=0.004, bevel_segs=1, mat_idx=2)
    _add_recessed_bezel(bm, ovc_o, ovc_r, ovc_u, ovc_f, 0.0, -0.084, 0.022, 0.436, 0.072,
                        frame_t=0.010, depth=0.016, mat_idx=0, bolt_mat_idx=1)
    # Exact 6.200:1 ratio: 0.434m x 0.070m!
    ovh_hud["L_OVERHEAD_HUD_C"] = (
        ovc_o + ovc_f * (-0.086) + ovc_u * 0.022,
        ovc_r, ovc_u, -ovc_f, 0.434, 0.070
    )

    # Twin Stepped Sub-Pods under center overhead bay with glowing jewels & hanging black toggles (Ref 2!)
    for sx in (-1.0, 1.0):
        _add_bevel_box_frame(bm, ovc_o, ovc_r, ovc_u, ovc_f, (sx * 0.135, -0.042, -0.054),
                             (0.185, 0.16, 0.046), bevel_w=0.006, bevel_segs=1, mat_idx=0)
        # Brushed steel overhead switch guard rail
        p_g0 = ovc_o + ovc_r * (sx * 0.055) + ovc_f * (-0.092) + ovc_u * (-0.056)
        p_g1 = ovc_o + ovc_r * (sx * 0.215) + ovc_f * (-0.092) + ovc_u * (-0.056)
        _add_cylinder(bm, p_g0, p_g1, 0.0045, 0.0045, segs=24, mat_idx=1)

        # 4 Iconic Hanging Black Imperial Overhead Toggle Levers per side (8 total, Ref 2!)
        # Lowest tip at (lx, 0.88, 0.396) -> atan2(0.396, 0.88) = +24.23 deg (boldly visible & 100% SAFE!)
        for li in range(4):
            lx = sx * (0.072 + li * 0.040)
            base_pt = Vector((lx, 0.90, 0.456))
            tip_pt = Vector((lx, 0.88, 0.398))
            _add_cylinder(bm, base_pt + Vector((0, 0, 0.008)), base_pt - Vector((0, 0, 0.010)),
                          0.0095, 0.0075, segs=24, mat_idx=1)
            _add_cylinder(bm, base_pt - Vector((0, 0, 0.008)), tip_pt + Vector((0, 0, 0.022)),
                          0.0042, 0.0042, segs=24, mat_idx=1)
            _add_cylinder(bm, tip_pt + Vector((0, 0, 0.024)), tip_pt,
                          0.0068, 0.0056, segs=24, mat_idx=2)

        for ji, jmat in enumerate((7, 6, 9, 8)):
            _add_bevel_box_frame(bm, ovc_o, ovc_r, ovc_u, ovc_f,
                                 (sx * (0.075 + ji * 0.036), -0.122, -0.050),
                                 (0.014, 0.008, 0.010), 0.0012, 1, jmat)

    # Port & Starboard Angled Flanking Overhead Avionics Bays (Ref 2 left & right upper modules!)
    for sx in (-1.0, 1.0):
        ov_o, ov_r, ov_u, ov_f = _make_panel_frame((sx * 0.46, 0.94, 0.542),
                                                   yaw_deg=sx * -14.0, pitch_deg=-23.0)
        _add_bevel_box_frame(bm, ov_o, ov_r, ov_u, ov_f, (0.0, 0.06, 0.038),
                             (0.37, 0.26, 0.148), bevel_w=0.010, bevel_segs=2, mat_idx=0)
        _add_bevel_box_frame(bm, ov_o, ov_r, ov_u, ov_f, (0.0, -0.070, 0.018),
                             (0.32, 0.022, 0.088), bevel_w=0.004, bevel_segs=1, mat_idx=2)
        _add_recessed_bezel(bm, ov_o, ov_r, ov_u, ov_f, 0.0, -0.082, 0.018, 0.281, 0.047,
                            frame_t=0.008, depth=0.014, mat_idx=0, bolt_mat_idx=1)
        ovh_hud[f"L_OVERHEAD_HUD_{'L' if sx < 0 else 'R'}"] = (
            ov_o + ov_f * (-0.084) + ov_u * 0.018,
            ov_r, ov_u, -ov_f, 0.279, 0.045
        )
        _add_bevel_box_frame(bm, ov_o, ov_r, ov_u, ov_f, (0.0, -0.072, -0.036),
                             (0.28, 0.016, 0.024), 0.002, 1, 4, uv_rect=(0.52, 0.98, 0.0, 1.0))
        for si in range(5):
            _add_bevel_box_frame(bm, ov_o, ov_r, ov_u, ov_f,
                                 (-0.10 + si * 0.05, -0.084, -0.036),
                                 (0.012, 0.010, 0.010), 0.0012, 1, 9 if si % 2 == 0 else 6)
        # Watertight upper roof corner haunch plates closing top corners between overhead wing bays & A-pillar!
        _add_bevel_box_frame(bm, Vector((sx * 0.68, 0.96, 0.62)),
                             Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.34, 0.56, 0.14), bevel_w=0.008, bevel_segs=1, mat_idx=0)

    # ------------------------------------------------------------------
    # 3. FULL ENCLOSED OVERHEAD CEILING DECK, TRANSVERSE RIBS & CONDUITS
    # ------------------------------------------------------------------
    ceil_o, ceil_r, ceil_u, ceil_f = _make_panel_frame((0.0, -0.10, 0.69), 0.0, 0.0)
    _add_bevel_box_frame(bm, ceil_o, ceil_r, ceil_u, ceil_f, (0.0, 0.0, 0.03),
                         (1.64, 2.78, 0.08), bevel_w=0.008, bevel_segs=1, mat_idx=0)
    _add_bevel_box_frame(bm, ceil_o, ceil_r, ceil_u, ceil_f, (0.0, -0.22, -0.022),
                         (0.44, 1.98, 0.044), bevel_w=0.008, bevel_segs=1, mat_idx=0)
    for ry in (0.56, 0.12, -0.34, -0.84, -1.34):
        _add_bevel_box_frame(bm, Vector((0.0, ry, 0.64)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (1.52, 0.095, 0.075), bevel_w=0.008, bevel_segs=1, mat_idx=0)
        for sx in (-1.0, 1.0):
            _add_swept_chamfer_beam(bm, [
                Vector((sx * 0.60, ry, 0.66)),
                Vector((sx * 0.80, ry, 0.48)),
            ], 0.082, 0.092, mat_idx=0)
    for ly in (-0.10, -0.59, -1.09):
        _add_bevel_box_frame(bm, Vector((0.0, ly, 0.645)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.34, 0.24, 0.016), 0.003, 1, 2)
        for sx in (-1.0, 1.0):
            _add_bevel_box_frame(bm, Vector((sx * 0.11, ly, 0.636)),
                                 Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                                 (0.0, 0.0, 0.0), (0.045, 0.18, 0.008), 0.001, 1, 5)
    for sx in (-1.0, 1.0):
        for off_x in (0.28, 0.34):
            _add_cylinder(bm, Vector((sx * off_x, 0.76, 0.635)), Vector((sx * off_x, -1.36, 0.635)),
                          0.011, 0.011, segs=24, mat_idx=1)

    _finish_bm(bm, obj, smooth=True)
    return obj, ovh_hud


# ==============================================================================
# 5. JEDI: SURVIVOR MULTI-TIERED DARK SIENAR FLIGHT CONSOLE (Ref 3 & Ref 4!)
# ==============================================================================

def _build_flight_console(mats):
    # Mat indices:
    # 0=sienar_dark, 1=brushed_steel, 2=imperial_plastic, 3=rubber_grip,
    # 4=sienar_trim, 5=led_amber, 6=led_red, 7=led_blue, 8=led_white
    obj = _new_mesh_obj("Lambda_Flight_Console", [
        mats["sienar_dark"], mats["brushed_steel"], mats["imperial_plastic"],
        mats["rubber_grip"], mats["sienar_trim"], mats["led_amber"],
        mats["led_red"], mats["led_blue"], mats["led_white"],
    ])
    bm = bmesh.new()
    hud_specs = {}

    # ------------------------------------------------------------------
    # A. FORWARD ARMORED GLARE-SHIELD BROW (STRICTLY BEHIND y >= 0.96!)
    #    ZERO intersection with L_CENTER_MAIN, 4-jewel columns, or L_TOP_STRIPS!
    # ------------------------------------------------------------------
    # Tapered forward glare-shield apron sitting strictly behind instrument bays (y = 0.97..1.38)
    gs_o, gs_r, gs_u, gs_f = _make_panel_frame((0.0, 1.175, -0.258), 0.0, 3.0)
    _add_trapezoid_prism(bm, gs_o, gs_r, gs_u, gs_f, w_bot=1.84, w_top=1.74, depth=0.41, height=0.076,
                         bevel_w=0.010, bevel_segs=2, mat_idx=0)
    # Forward heavy trapezoidal Imperial nose armor ridge behind the center hood (exact Ref 4 top!)
    nr_o, nr_r, nr_u, nr_f = _make_panel_frame((0.0, 1.24, -0.205), 0.0, 5.0)
    _add_trapezoid_prism(bm, nr_o, nr_r, nr_u, nr_f, w_bot=0.92, w_top=0.72, depth=0.22, height=0.052,
                         bevel_w=0.008, bevel_segs=2, mat_idx=0)
    for rx in (-0.34, -0.24, 0.24, 0.34):
        _add_bevel_box_frame(bm, nr_o, nr_r, nr_u, nr_f, (rx, -0.01, 0.010),
                             (0.036, 0.20, 0.042), bevel_w=0.004, bevel_segs=1, mat_idx=0)
    for ti in range(7):
        tx = -0.18 + ti * 0.060
        _add_bevel_box_frame(bm, nr_o, nr_r, nr_u, nr_f, (tx, -0.06, 0.010),
                             (0.048, 0.08, 0.032), bevel_w=0.003, bevel_segs=1, mat_idx=2)

    # ------------------------------------------------------------------
    # B. CENTRAL RAISED COMMAND HOOD (L_CENTER_MAIN -- 100% UNOBSTRUCTED Ref 4 Hero!)
    #    Screen center: (0.0, 0.880, -0.242), height=0.105 -> z = -0.293..-0.191
    #    Hood roof slopes forward (pitch=+5 deg) cleanly below v_deg <= -8.2 deg everywhere!
    # ------------------------------------------------------------------
    ch_o, ch_r, ch_u, ch_f = _make_panel_frame((0.0, 0.880, -0.242), yaw_deg=0.0, pitch_deg=15.0)
    # Heavy chamfered dark gunmetal canopy hood roof overhanging L_CENTER_MAIN (sloped forward +5 deg)
    ht_o, ht_r, ht_u, ht_f = _make_panel_frame((0.0, 1.020, -0.174), yaw_deg=0.0, pitch_deg=5.0)
    _add_trapezoid_prism(bm, ht_o, ht_r, ht_u, ht_f,
                         w_bot=0.52, w_top=0.46, depth=0.35, height=0.028,
                         bevel_w=0.006, bevel_segs=2, mat_idx=0)
    # Twin stepped raised dorsal armor tracks on top of sloped center hood (Ref 4!)
    for sx in (-1.0, 1.0):
        _add_bevel_box_frame(bm, ht_o, ht_r, ht_u, ht_f, (sx * 0.142, 0.015, 0.016),
                             (0.112, 0.24, 0.011), bevel_w=0.0025, bevel_segs=1, mat_idx=0)
    # Tiny glowing amber/white status pips on top-left corner of hood deck (Ref 4!)
    for pi, pmat in enumerate((5, 8, 5)):
        _add_bevel_box_frame(bm, ht_o, ht_r, ht_u, ht_f, (-0.172 + pi * 0.016, -0.125, 0.016),
                             (0.009, 0.009, 0.004), 0.001, 1, pmat)

    # Heavy beveled left & right sloped cheeks framing L_CENTER_MAIN
    for sx in (-1.0, 1.0):
        _add_bevel_box_frame(bm, ch_o, ch_r, ch_u, ch_f, (sx * 0.238, 0.055, 0.006),
                             (0.044, 0.20, 0.150), bevel_w=0.006, bevel_segs=2, mat_idx=0)
    # Solid dark backplate behind center screen (strictly behind HUD at local_y = +0.036!)
    _add_bevel_box_frame(bm, ch_o, ch_r, ch_u, ch_f, (0.0, 0.036, 0.0),
                         (0.46, 0.048, 0.135), bevel_w=0.004, bevel_segs=1, mat_idx=0)
    # Glossy molded Imperial black plastic recessed bezel framing L_CENTER_MAIN!
    _add_recessed_bezel(bm, ch_o, ch_r, ch_u, ch_f, 0.0, 0.002, 0.0, 0.424, 0.109,
                        frame_t=0.011, depth=0.026, mat_idx=2, bolt_mat_idx=1)
    # Crisp brushed-steel horizontal accent trim strips along top & bottom of screen bay
    for sz in (-1.0, 1.0):
        _add_bevel_box_frame(bm, ch_o, ch_r, ch_u, ch_f, (0.0, -0.012, sz * 0.064),
                             (0.446, 0.007, 0.0045), 0.001, 1, 1)

    # L_CENTER_MAIN HUD quad: exact 4.000:1 aspect ratio (0.420m x 0.105m)!
    hud_specs["L_CENTER_MAIN"] = (
        ch_o + ch_f * (-0.002),
        ch_r, ch_u, -ch_f, 0.420, 0.105
    )

    # ------------------------------------------------------------------
    # C. FLANKING VERTICAL 4-JEWEL INDICATOR COLUMNS & LOUVERED COOLING VENTS (Ref 4!)
    # ------------------------------------------------------------------
    for sx in (-1.0, 1.0):
        # 1. Vertical 4-Jewel Indicator Column outboard of center hood (100% UNOBSTRUCTED!)
        jc_o, jc_r, jc_u, jc_f = _make_panel_frame((sx * 0.295, 0.870, -0.242),
                                                   yaw_deg=sx * -5.0, pitch_deg=14.0)
        _add_bevel_box_frame(bm, jc_o, jc_r, jc_u, jc_f, (0.0, 0.052, 0.0),
                             (0.070, 0.115, 0.148), bevel_w=0.006, bevel_segs=2, mat_idx=0)
        # Glossy black molded plastic vertical faceplate catching crisp Fresnel highlights
        _add_bevel_box_frame(bm, jc_o, jc_r, jc_u, jc_f, (0.0, -0.006, 0.0),
                             (0.048, 0.012, 0.128), bevel_w=0.002, bevel_segs=1, mat_idx=2)
        # Machined brushed-steel outer trim rails flanking the jewel column
        for rx in (-0.026, 0.026):
            _add_bevel_box_frame(bm, jc_o, jc_r, jc_u, jc_f, (rx, -0.009, 0.0),
                                 (0.0045, 0.008, 0.128), 0.001, 1, 1)
        # 4 Glossy Polycarbonate Glowing Imperial Jewels (top->bot: Red, Amber, Cobalt-Blue, Ice-White!)
        jewel_mats = (6, 5, 7, 8)
        for ji, jmat in enumerate(jewel_mats):
            jz = 0.043 - ji * 0.0285
            jc_pt = jc_o + jc_f * (-0.014) + jc_u * jz
            if ji in (0, 2, 3):
                _add_ring_bezel(bm, jc_pt + jc_f * 0.003, -jc_f, 0.0072, 0.0108, 0.008, segs=24, mat_idx=1)
                _add_cylinder(bm, jc_pt + jc_f * 0.003, jc_pt - jc_f * 0.005,
                              0.0070, 0.0056, segs=24, mat_idx=jmat)
            else:
                _add_bevel_box_frame(bm, jc_o, jc_r, jc_u, jc_f, (0.0, -0.012, jz),
                                     (0.020, 0.009, 0.020), 0.002, 1, 1)
                _add_bevel_box_frame(bm, jc_o, jc_r, jc_u, jc_f, (0.0, -0.017, jz),
                                     (0.015, 0.008, 0.015), 0.0015, 1, jmat)

        # 2. Deep Vertical Louvered Cooling Vent Grilles directly below center hood flanks (Ref 4!)
        vg_o, vg_r, vg_u, vg_f = _make_panel_frame((sx * 0.240, 0.775, -0.375),
                                                   yaw_deg=sx * -4.0, pitch_deg=18.0)
        _add_bevel_box_frame(bm, vg_o, vg_r, vg_u, vg_f, (0.0, 0.028, 0.0),
                             (0.072, 0.072, 0.148), bevel_w=0.005, bevel_segs=1, mat_idx=0)
        _add_recessed_bezel(bm, vg_o, vg_r, vg_u, vg_f, 0.0, -0.008, 0.0, 0.048, 0.120,
                            frame_t=0.009, depth=0.016, mat_idx=2)
        for vi in range(6):
            vx = -0.020 + vi * 0.0080
            _add_bevel_box_frame(bm, vg_o, vg_r, vg_u, vg_f, (vx, -0.005, 0.0),
                                 (0.0032, 0.020, 0.116), 0.0006, 1, 1 if vi % 2 == 0 else 0)

    # ------------------------------------------------------------------
    # D. STEPPED MULTI-TIER CENTER CONTROL PEDESTAL (Ref 3 & Ref 4!)
    # ------------------------------------------------------------------
    _add_bevel_box_frame(bm, Vector((0.0, 0.56, -0.57)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (0.34, 0.54, 0.38), bevel_w=0.012, bevel_segs=2, mat_idx=0)
    _add_bevel_box_frame(bm, Vector((0.0, 0.285, -0.60)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (0.24, 0.024, 0.24), bevel_w=0.004, bevel_segs=1, mat_idx=2)
    for bi in range(3):
        _add_bevel_box_frame(bm, Vector((-0.025 + bi * 0.025, 0.270, -0.59)),
                             Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.008, 0.006, 0.008), 0.001, 1, 7)

    # TIER 1: Upper Sloped Control Deck directly beneath L_CENTER_MAIN
    t1_o, t1_r, t1_u, t1_f = _make_panel_frame((0.0, 0.720, -0.326), yaw_deg=0.0, pitch_deg=72.0)
    _add_bevel_box_frame(bm, t1_o, t1_r, t1_u, t1_f, (0.0, 0.032, 0.0),
                         (0.41, 0.068, 0.245), bevel_w=0.009, bevel_segs=2, mat_idx=0)
    _add_bevel_box_frame(bm, t1_o, t1_r, t1_u, t1_f, (0.0, -0.004, 0.005),
                         (0.34, 0.012, 0.195), bevel_w=0.003, bevel_segs=1, mat_idx=2)
    _add_recessed_bezel(bm, t1_o, t1_r, t1_u, t1_f, 0.0, -0.008, 0.005, 0.328, 0.184,
                        frame_t=0.007, depth=0.012, mat_idx=1, bolt_mat_idx=1)

    top_btn_mats = (6, 8, 7, 8, 7, 5, 5)
    for bi, bmat in enumerate(top_btn_mats):
        bx = -0.115 + bi * 0.036
        _add_bevel_box_frame(bm, t1_o, t1_r, t1_u, t1_f, (bx, -0.012, 0.072),
                             (0.019, 0.010, 0.015), 0.0016, 1, bmat)
    for bi, bmat in enumerate((5, 5, 6)):
        _add_bevel_box_frame(bm, t1_o, t1_r, t1_u, t1_f, (-0.055 + bi * 0.022, -0.012, 0.015),
                             (0.012, 0.008, 0.012), 0.0012, 1, bmat)

    for ty in (0.028, -0.026):
        pt0 = t1_o + t1_r * (-0.095) + t1_f * (-0.008) + t1_u * ty
        pt1 = pt0 - t1_f * 0.040
        _add_cylinder(bm, pt0, pt0 - t1_f * 0.012, 0.014, 0.012, segs=24, mat_idx=1)
        _add_cylinder(bm, pt0 - t1_f * 0.010, pt1, 0.0072, 0.0068, segs=24, mat_idx=1)
        _add_cylinder(bm, pt1 + t1_f * 0.012, pt1 - t1_f * 0.004, 0.0102, 0.0092, segs=24, mat_idx=2)

    cl_base = Vector((0.002, 0.655, -0.340))
    cl_top = Vector((0.002, 0.662, -0.236))
    _add_cylinder(bm, cl_base, cl_base + Vector((0, 0, 0.018)), 0.020, 0.014, segs=24, mat_idx=3)
    _add_cylinder(bm, cl_base + Vector((0, 0, 0.014)), cl_top - Vector((0, 0, 0.024)), 0.0064, 0.0054, segs=24, mat_idx=1)
    _add_cylinder(bm, cl_top - Vector((0, 0, 0.026)), cl_top, 0.0102, 0.0084, segs=24, mat_idx=2)

    # HERO DETAIL #1: ARTICULATED BLACK METALLIC BOOM ARM framing left bay (keeping center white 3D globe 100% clear!)
    bm_base = Vector((-0.156, 0.778, -0.305))
    bm_j1 = Vector((-0.150, 0.768, -0.172))  # atan2(-0.172, 0.768) = -12.6 deg (SAFE!)
    bm_j2 = Vector((-0.106, 0.790, -0.196))
    bm_tip = Vector((-0.072, 0.812, -0.214))
    _add_cylinder(bm, bm_base - Vector((0, 0, 0.014)), bm_base + Vector((0, 0, 0.030)), 0.018, 0.014, segs=24, mat_idx=3)
    _add_cylinder(bm, bm_base + Vector((0, 0, 0.026)), bm_base + Vector((0, 0, 0.042)), 0.012, 0.010, segs=24, mat_idx=1)
    _add_cylinder(bm, bm_base + Vector((0, 0, 0.038)), bm_j1, 0.0068, 0.0062, segs=24, mat_idx=0)
    _add_cylinder(bm, bm_j1 + Vector((-0.009, 0.0, 0.0)), bm_j1 + Vector((0.009, 0.0, 0.0)),
                  0.0128, 0.0128, segs=24, mat_idx=2)
    _add_cylinder(bm, bm_j1 + Vector((-0.012, 0.0, 0.0)), bm_j1 + Vector((0.012, 0.0, 0.0)),
                  0.0066, 0.0066, segs=24, mat_idx=1)
    _add_cylinder(bm, bm_j1, bm_j2, 0.0060, 0.0054, segs=24, mat_idx=0)
    _add_cylinder(bm, bm_j2 - (bm_j2 - bm_j1).normalized() * 0.009,
                  bm_j2 + (bm_tip - bm_j2).normalized() * 0.009, 0.0092, 0.0092, segs=24, mat_idx=1)
    _add_cylinder(bm, bm_j2, bm_tip, 0.0050, 0.0044, segs=24, mat_idx=1)
    _add_cylinder(bm, bm_tip - (bm_tip - bm_j2).normalized() * 0.004,
                  bm_tip + (bm_tip - bm_j2).normalized() * 0.015, 0.0082, 0.0058, segs=24, mat_idx=2)

    # HERO DETAIL #2: TALL HEAVY CYLINDRICAL IMPERIAL MASTER THROTTLE / HYPERDRIVE LEVER! (Ref 4!)
    thr_base = Vector((0.092, 0.698, -0.326))
    thr_mid = Vector((0.092, 0.701, -0.264))
    thr_top = Vector((0.092, 0.703, -0.204))  # Proudly heroic while leaving L_CENTER_MAIN readable!
    _add_bevel_box_frame(bm, thr_base, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.006), (0.066, 0.086, 0.018), 0.003, 1, 2)
    for ri in range(3):
        rz = 0.014 + ri * 0.009
        rr = 0.025 - ri * 0.0035
        _add_cylinder(bm, thr_base + Vector((0, 0, rz)), thr_base + Vector((0, 0, rz + 0.008)),
                      rr, rr * 0.88, segs=24, mat_idx=3)
    _add_cylinder(bm, thr_base + Vector((0, 0, 0.036)), thr_mid, 0.0125, 0.0125, segs=24, mat_idx=1)
    _add_cylinder(bm, thr_mid - Vector((0, 0, 0.005)), thr_mid + Vector((0, 0, 0.007)),
                  0.018, 0.021, segs=28, mat_idx=1)
    _add_cylinder(bm, thr_mid + Vector((0, 0, 0.005)), thr_top - Vector((0, 0, 0.011)),
                  0.0215, 0.0215, segs=28, mat_idx=3)
    for rz in (0.018, 0.031, 0.044):
        _add_cylinder(bm, thr_mid + Vector((0, 0, rz)), thr_mid + Vector((0, 0, rz + 0.0045)),
                      0.0228, 0.0228, segs=28, mat_idx=2)
    _add_cylinder(bm, thr_top - Vector((0, 0, 0.012)), thr_top, 0.0218, 0.0196, segs=28, mat_idx=2)
    _add_ring_bezel(bm, thr_top, Vector((0, 0, 1)), 0.011, 0.017, 0.004, segs=24, mat_idx=1)

    # HERO DETAIL #3: TALL RIGHT-FLANK SLIM SENSOR/CATCH STALK (Ref 4 right edge of center hood!)
    rs_bot = Vector((0.188, 0.788, -0.305))
    rs_top = Vector((0.188, 0.802, -0.156))  # atan2(-0.156, 0.802) = -11.0 deg (SAFE!)
    _add_cylinder(bm, rs_bot, rs_bot + Vector((0, 0, 0.026)), 0.013, 0.010, segs=24, mat_idx=2)
    _add_cylinder(bm, rs_bot + Vector((0, 0, 0.024)), rs_top - Vector((0, 0, 0.018)), 0.0046, 0.0042, segs=24, mat_idx=1)
    _add_cylinder(bm, rs_top - Vector((0, 0, 0.022)), rs_top - Vector((0, 0, 0.006)), 0.0082, 0.0072, segs=24, mat_idx=2)
    _add_bevel_box_frame(bm, rs_top, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (-0.005, 0.0, 0.002), (0.020, 0.009, 0.013), 0.0018, 1, 0)

    # TIER 2: Middle Sloped Switch & Master Dome Deck (Ref 4!)
    t2_o, t2_r, t2_u, t2_f = _make_panel_frame((0.0, 0.515, -0.390), yaw_deg=0.0, pitch_deg=66.0)
    _add_trapezoid_prism(bm, t2_o + t2_f * 0.032, t2_r, t2_u, t2_f,
                         w_bot=0.31, w_top=0.41, depth=0.068, height=0.205,
                         bevel_w=0.010, bevel_segs=2, mat_idx=0)
    _add_bevel_box_frame(bm, t2_o, t2_r, t2_u, t2_f, (0.0, -0.004, 0.006),
                         (0.285, 0.012, 0.145), bevel_w=0.003, bevel_segs=1, mat_idx=2)
    md_c = t2_o + t2_f * (-0.012) + t2_u * (-0.004)
    _add_ring_bezel(bm, md_c, -t2_f, 0.015, 0.021, 0.011, segs=24, mat_idx=1)
    _add_cylinder(bm, md_c + t2_f * 0.003, md_c - t2_f * 0.010, 0.0145, 0.0125, segs=24, mat_idx=8)
    for bx, bz, bmat in [(-0.095, -0.044, 5), (-0.062, -0.032, 8), (0.072, 0.022, 7),
                         (0.012, 0.036, 6), (-0.115, -0.016, 6)]:
        _add_bevel_box_frame(bm, t2_o, t2_r, t2_u, t2_f, (bx, -0.011, bz),
                             (0.018, 0.010, 0.014), 0.0016, 1, bmat)
    for rx, rz in [(0.098, -0.036), (0.128, -0.022)]:
        dp0 = t2_o + t2_r * rx + t2_f * (-0.008) + t2_u * rz
        _add_cylinder(bm, dp0, dp0 - t2_f * 0.024, 0.012, 0.010, segs=24, mat_idx=1)
        _add_cylinder(bm, dp0 - t2_f * 0.020, dp0 - t2_f * 0.032, 0.010, 0.0085, segs=24, mat_idx=2)

    # TIER 3: Lower Recessed Crimson Aurebesh Digital Strip (L_PEDESTAL_STRIP -- Ref 4 bottom!)
    t3_o, t3_r, t3_u, t3_f = _make_panel_frame((0.0, 0.370, -0.455), yaw_deg=0.0, pitch_deg=22.0)
    _add_bevel_box_frame(bm, t3_o, t3_r, t3_u, t3_f, (0.0, 0.038, 0.0),
                         (0.225, 0.088, 0.068), bevel_w=0.007, bevel_segs=2, mat_idx=0)
    _add_recessed_bezel(bm, t3_o, t3_r, t3_u, t3_f, 0.0, -0.006, 0.0, 0.158, 0.034,
                        frame_t=0.009, depth=0.016, mat_idx=2, bolt_mat_idx=1)
    hud_specs["L_PEDESTAL_STRIP"] = (
        t3_o + t3_f * (-0.009),
        t3_r, t3_u, -t3_f, 0.155, 0.031
    )
    _add_bevel_box_frame(bm, t3_o, t3_r, t3_u, t3_f, (0.0, 0.012, -0.056),
                         (0.205, 0.072, 0.036), bevel_w=0.005, bevel_segs=1, mat_idx=0)
    for ai in range(3):
        _add_bevel_box_frame(bm, t3_o, t3_r, t3_u, t3_f, (0.032 + ai * 0.016, -0.026, -0.054),
                             (0.009, 0.006, 0.009), 0.001, 1, 5)

    # ------------------------------------------------------------------
    # E. LEFT & RIGHT WING INSTRUMENT BAYS (L_LEFT_MFD, L_RIGHT_MFD, L_TOP_STRIPS -- Ref 3 & 4!)
    # ------------------------------------------------------------------
    for sx in (-1.0, 1.0):
        # 1. Stepped Wing Eyebrow + Upper Thin Horizontal Annunciator Strip (100% UNOBSTRUCTED!)
        ts_o, ts_r, ts_u, ts_f = _make_panel_frame((sx * 0.495, 0.865, -0.214),
                                                   yaw_deg=sx * -6.0, pitch_deg=18.0)
        _add_bevel_box_frame(bm, ts_o, ts_r, ts_u, ts_f, (0.0, 0.056, 0.0),
                             (0.32, 0.125, 0.072), bevel_w=0.007, bevel_segs=2, mat_idx=0)
        _add_recessed_bezel(bm, ts_o, ts_r, ts_u, ts_f, 0.0, -0.008, 0.0, 0.198, 0.042,
                            frame_t=0.008, depth=0.014, mat_idx=2, bolt_mat_idx=1)
        hud_specs[f"L_TOP_STRIPS_{'L' if sx < 0 else 'R'}"] = (
            ts_o + ts_f * (-0.010),
            ts_r, ts_u, -ts_f, 0.195, 0.039
        )
        for bi, bmat in enumerate((7, 5, 6)):
            _add_bevel_box_frame(bm, ts_o, ts_r, ts_u, ts_f,
                                 (sx * (0.118 + bi * 0.016), -0.012, 0.0),
                                 (0.010, 0.008, 0.012), 0.0012, 1, bmat)

        # 2. Deeply Recessed Sloped Wing Crimson Tactical Display (L_LEFT_MFD / L_RIGHT_MFD!)
        wm_o, wm_r, wm_u, wm_f = _make_panel_frame((sx * 0.505, 0.800, -0.326),
                                                   yaw_deg=sx * -8.0, pitch_deg=44.0)
        _add_bevel_box_frame(bm, wm_o, wm_r, wm_u, wm_f, (0.0, 0.048, 0.0),
                             (0.365, 0.105, 0.205), bevel_w=0.010, bevel_segs=2, mat_idx=0)
        _add_recessed_bezel(bm, wm_o, wm_r, wm_u, wm_f, 0.0, -0.006, 0.0, 0.256, 0.134,
                            frame_t=0.014, depth=0.022, mat_idx=2, bolt_mat_idx=1)
        mfd_key = "L_LEFT_MFD" if sx < 0 else "L_RIGHT_MFD"
        hud_specs[mfd_key] = (
            wm_o + wm_f * (-0.008),
            wm_r, wm_u, -wm_f, 0.252, 0.130
        )
        # Outer wing shoulder ledge with glowing cobalt-blue LEDs (Ref 4!)
        _add_bevel_box_frame(bm, Vector((sx * 0.72, 0.84, -0.268)),
                             Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.24, 0.28, 0.068), bevel_w=0.008, bevel_segs=2, mat_idx=0)
        for bi in range(3):
            _add_bevel_box_frame(bm, Vector((sx * (0.64 + bi * 0.026), 0.74, -0.232)),
                                 Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                                 (0.0, 0.0, 0.0), (0.011, 0.011, 0.005), 0.001, 1, 7)

        _add_bevel_box_frame(bm, Vector((sx * 0.74, 0.74, -0.54)),
                             Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.14, 0.34, 0.44), bevel_w=0.008, bevel_segs=1, mat_idx=0)

    # ------------------------------------------------------------------
    # F. DUAL U-SHAPED IMPERIAL FLIGHT CONTROL YOKES & SLOTTED RUDDER PEDALS (Ref 3 & 4!)
    # ------------------------------------------------------------------
    for sx in (-1.0, 1.0):
        yx = sx * 0.48
        _add_bevel_box_frame(bm, Vector((yx, 0.70, -0.735)),
                             Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.115, 0.135, 0.055), bevel_w=0.007, bevel_segs=1, mat_idx=0)
        _add_cylinder(bm, Vector((yx, 0.70, -0.71)), Vector((yx, 0.675, -0.64)), 0.042, 0.030, segs=24, mat_idx=3)
        col_bot = Vector((yx, 0.68, -0.66))
        col_mid = Vector((yx, 0.61, -0.52))
        col_hub = Vector((yx, 0.56, -0.425))
        _add_cylinder(bm, col_bot, col_mid, 0.024, 0.022, segs=24, mat_idx=0)
        _add_cylinder(bm, col_mid - Vector((0, -0.004, 0.008)), col_hub, 0.017, 0.016, segs=24, mat_idx=1)
        hub_f = Vector((0.0, 0.96, 0.28)).normalized()
        _add_cylinder(bm, col_hub + hub_f * 0.055, col_hub - hub_f * 0.032, 0.044, 0.042, segs=28, mat_idx=0)
        _add_ring_bezel(bm, col_hub - hub_f * 0.030, -hub_f, 0.032, 0.043, 0.014, segs=28, mat_idx=1)
        _add_cylinder(bm, col_hub - hub_f * 0.026, col_hub - hub_f * 0.038, 0.031, 0.028, segs=28, mat_idx=2)

        u_pts = [
            col_hub + Vector((-0.118, -0.024,  0.042)),
            col_hub + Vector((-0.122, -0.020, -0.018)),
            col_hub + Vector((-0.106, -0.012, -0.068)),
            col_hub + Vector((-0.058, -0.005, -0.082)),
            col_hub + Vector(( 0.000, -0.002, -0.072)),
            col_hub + Vector(( 0.058, -0.005, -0.082)),
            col_hub + Vector(( 0.106, -0.012, -0.068)),
            col_hub + Vector(( 0.122, -0.020, -0.018)),
            col_hub + Vector(( 0.118, -0.024,  0.042)),
        ]
        _add_swept_tube(bm, u_pts, 0.0155, segs=24, mat_idx=3)
        for gx in (-1.0, 1.0):
            tip = col_hub + Vector((gx * 0.118, -0.024, 0.042))
            _add_cylinder(bm, tip - Vector((0, 0, 0.008)), tip + Vector((0, -0.004, 0.018)),
                          0.0165, 0.0135, segs=24, mat_idx=2)
            _add_cylinder(bm, tip + Vector((0, -0.006, 0.016)), tip + Vector((0, -0.008, 0.024)),
                          0.0062, 0.0052, segs=24, mat_idx=6)
        _add_cylinder(bm, col_hub + Vector((0, -0.002, -0.072)), col_hub, 0.017, 0.019, segs=24, mat_idx=1)

        # Twin Articulated Slotted Metallic Rudder Pedals (Ref 3!)
        for px in (-0.115, 0.115):
            pd_c = Vector((yx + px, 0.78, -0.665))
            pd_o, pd_r, pd_u, pd_f = _make_panel_frame(pd_c, yaw_deg=0.0, pitch_deg=26.0)
            _add_cylinder(bm, Vector((yx + px, 0.85, -0.76)), pd_c + Vector((0, 0.02, 0.0)),
                          0.010, 0.009, segs=24, mat_idx=1)
            _add_bevel_box_frame(bm, pd_o, pd_r, pd_u, pd_f, (0.0, 0.0, 0.0),
                                 (0.088, 0.016, 0.145), 0.003, 1, 1)
            _add_bevel_box_frame(bm, pd_o, pd_r, pd_u, pd_f, (0.0, -0.009, 0.0),
                                 (0.070, 0.008, 0.122), 0.002, 1, 3)
            for ri in range(5):
                _add_bevel_box_frame(bm, pd_o, pd_r, pd_u, pd_f, (0.0, -0.013, -0.044 + ri * 0.022),
                                     (0.062, 0.004, 0.007), 0.001, 1, 1)

    _finish_bm(bm, obj, smooth=True)
    return obj, hud_specs


# ==============================================================================
# 6. FULL ENCLOSED 4-SEAT IMPERIAL BRIDGE INTERIOR (Ref 1, 3, 5!)
# ==============================================================================

def _build_imperial_seat(bm, center_x, pan_y, pan_z, mat_dark=0, mat_steel=1, mat_plas=2, mat_leather=5):
    # Sculpted Jedi: Survivor Imperial Bridge Seat with Iconic T-Shaped Headrest!
    _add_cylinder(bm, Vector((center_x, pan_y - 0.06, -0.76)), Vector((center_x, pan_y - 0.06, -0.725)),
                  0.115, 0.095, segs=24, mat_idx=mat_dark)
    _add_cylinder(bm, Vector((center_x, pan_y - 0.06, -0.728)), Vector((center_x, pan_y - 0.06, pan_z - 0.04)),
                  0.044, 0.038, segs=24, mat_idx=mat_steel)
    _add_bevel_box_frame(bm, Vector((center_x, pan_y - 0.02, -0.66)),
                         Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (0.14, 0.18, 0.16), bevel_w=0.010, bevel_segs=1, mat_idx=mat_dark)

    _add_bevel_box_frame(bm, Vector((center_x, pan_y, pan_z - 0.024)),
                         Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (0.41, 0.42, 0.058), bevel_w=0.014, bevel_segs=2, mat_idx=mat_dark)
    _add_bevel_box_frame(bm, Vector((center_x, pan_y + 0.01, pan_z + 0.016)),
                         Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (0.34, 0.36, 0.046), bevel_w=0.014, bevel_segs=2, mat_idx=mat_leather)
    for ax in (-1.0, 1.0):
        _add_bevel_box_frame(bm, Vector((center_x + ax * 0.195, pan_y - 0.01, pan_z + 0.032)),
                             Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.044, 0.36, 0.072), bevel_w=0.008, bevel_segs=1, mat_idx=mat_plas)

    bk_o, bk_r, bk_u, bk_f = _make_panel_frame((center_x, pan_y - 0.19, pan_z + 0.04),
                                               yaw_deg=0.0, pitch_deg=-13.0)
    _add_trapezoid_prism(bm, bk_o + bk_u * 0.23 + bk_f * (-0.034), bk_r, bk_u, bk_f,
                         w_bot=0.40, w_top=0.30, depth=0.058, height=0.44,
                         bevel_w=0.012, bevel_segs=2, mat_idx=mat_dark)
    _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (0.0, -0.064, 0.25),
                         (0.155, 0.026, 0.39), bevel_w=0.006, bevel_segs=1, mat_idx=mat_plas)
    for sz in (0.12, 0.26, 0.39):
        for rx in (-0.055, 0.055):
            pt = bk_o + bk_r * rx + bk_f * (-0.076) + bk_u * sz
            _add_cylinder(bm, pt + bk_f * 0.004, pt - bk_f * 0.004, 0.005, 0.0045,
                          segs=6, bevel_caps=0.0, mat_idx=mat_steel)
    for pz, ph, pw in [(0.11, 0.15, 0.30), (0.28, 0.15, 0.27), (0.41, 0.08, 0.22)]:
        _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (0.0, 0.004, pz),
                             (pw, 0.036, ph), bevel_w=0.010, bevel_segs=2, mat_idx=mat_leather)

    # ICONIC T-SHAPED IMPERIAL HEADREST on Twin Vertical Armored Risers!
    for rx in (-0.052, 0.052):
        _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (rx, -0.044, 0.49),
                             (0.026, 0.034, 0.135), bevel_w=0.004, bevel_segs=1, mat_idx=mat_steel)
    _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (0.0, -0.034, 0.565),
                         (0.265, 0.058, 0.112), bevel_w=0.010, bevel_segs=2, mat_idx=mat_dark)
    _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (0.0, -0.062, 0.565),
                         (0.220, 0.016, 0.084), bevel_w=0.005, bevel_segs=1, mat_idx=mat_plas)
    _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (0.0, 0.002, 0.565),
                         (0.225, 0.028, 0.088), bevel_w=0.009, bevel_segs=2, mat_idx=mat_leather)

    for ax in (-1.0, 1.0):
        _add_bevel_box_frame(bm, Vector((center_x + ax * 0.215, pan_y - 0.02, pan_z + 0.145)),
                             Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.048, 0.28, 0.042), bevel_w=0.008, bevel_segs=1, mat_idx=mat_plas)
        _add_bevel_box_frame(bm, Vector((center_x + ax * 0.215, pan_y - 0.12, pan_z + 0.075)),
                             Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.034, 0.055, 0.12), bevel_w=0.005, bevel_segs=1, mat_idx=mat_dark)


def _build_bridge_interior(mats):
    # Mat indices:
    # 0=sienar_dark, 1=brushed_steel, 2=imperial_plastic, 3=rubber_grip,
    # 4=sienar_trim, 5=seat_leather, 6=bulkhead_light, 7=led_amber, 8=led_red, 9=led_blue, 10=led_white
    obj = _new_mesh_obj("Lambda_Bridge_Interior", [
        mats["sienar_dark"], mats["brushed_steel"], mats["imperial_plastic"],
        mats["rubber_grip"], mats["sienar_trim"], mats["seat_leather"],
        mats["bulkhead_light"], mats["led_amber"], mats["led_red"],
        mats["led_blue"], mats["led_white"],
    ])
    bm = bmesh.new()
    side_hud = {}

    # 1. RECESSED SLOTTED METALLIC FLOOR DECK GRATING (Ref 1 & 3!)
    _add_bevel_box_frame(bm, Vector((0.0, -0.05, -0.805)),
                         Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (2.10, 2.98, 0.06), bevel_w=0.006, bevel_segs=1, mat_idx=0)
    for sx in (-1.0, 1.0):
        _add_bevel_box_frame(bm, Vector((sx * 0.58, -0.18, -0.768)),
                             Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.76, 2.52, 0.022), bevel_w=0.004, bevel_segs=1, mat_idx=0)
    for gi in range(7):
        gy = -1.20 + gi * 0.28
        _add_bevel_box_frame(bm, Vector((0.0, gy, -0.766)),
                             Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.34, 0.24, 0.018), bevel_w=0.002, bevel_segs=1,
                             mat_idx=4, uv_rect=(0.02, 0.48, 0.0, 1.0), uv_scale=2.6)
        for sx in (-1.0, 1.0):
            _add_bevel_box_frame(bm, Vector((sx * 0.182, gy, -0.760)),
                                 Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                                 (0.0, 0.0, 0.0), (0.018, 0.26, 0.012), 0.002, 1, 1)
    for sx in (-1.0, 1.0):
        _add_bevel_box_frame(bm, Vector((sx * 0.48, 0.54, -0.765)),
                             Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.38, 0.56, 0.020), bevel_w=0.003, bevel_segs=1,
                             mat_idx=4, uv_rect=(0.02, 0.48, 0.0, 1.0), uv_scale=3.2)
        for bi in range(6):
            _add_bevel_box_frame(bm, Vector((sx * 0.48, 0.32 + bi * 0.088, -0.753)),
                                 Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                                 (0.0, 0.0, 0.0), (0.34, 0.016, 0.006), 0.001, 1, 1)

    # 2. ENCLOSED FACETED IMPERIAL SIDE HULL WALLS & SWEEPING SIDE CONSOLES (Ref 1 & 3!)
    for sx in (-1.0, 1.0):
        # Tapered lower forward side hull wall sealing cleanly beneath side windows (y=0.20..1.34)
        _add_bevel_box_frame(bm, Vector((sx * 0.96, 0.76, -0.50)),
                             Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.10, 1.18, 0.58), bevel_w=0.008, bevel_segs=1, mat_idx=0)
        # Main aft enclosed side cabin armor wall (y=-1.46..+0.24, 100% watertight!)
        _add_bevel_box_frame(bm, Vector((sx * 0.98, -0.61, -0.06)),
                             Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.10, 1.76, 1.54), bevel_w=0.008, bevel_segs=1, mat_idx=0)
        _add_swept_chamfer_beam(bm, [
            Vector((sx * 0.84, 0.24, 0.56)),
            Vector((sx * 0.84, -1.44, 0.56)),
        ], 0.24, 0.24, mat_idx=0)
        for ry in (-0.32, -0.88):
            _add_bevel_box_frame(bm, Vector((sx * 0.90, ry, -0.04)),
                                 Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                                 (0.0, 0.0, 0.0), (0.088, 0.092, 1.38), bevel_w=0.008, bevel_segs=1, mat_idx=0)
            wl_o, wl_r, wl_u, wl_f = _make_panel_frame((sx * 0.855, ry, 0.08),
                                                       yaw_deg=sx * -84.0, pitch_deg=0.0)
            _add_wall_light_stack(bm, wl_o, wl_r, wl_u, wl_f, n_bars=4, bar_w=0.074, bar_h=0.011,
                                  spacing=0.022, frame_mat=0, plas_mat=2, light_mat=6)
        ar_o, ar_r, ar_u, ar_f = _make_panel_frame((sx * 0.91, -1.16, -0.02),
                                                   yaw_deg=sx * -84.0, pitch_deg=0.0)
        _add_bevel_box_frame(bm, ar_o, ar_r, ar_u, ar_f, (0.0, 0.014, 0.0),
                             (0.085, 0.026, 0.22), 0.004, 1, 2)
        for ri, rmat in enumerate((8, 7, 7, 10)):
            _add_bevel_box_frame(bm, ar_o, ar_r, ar_u, ar_f, (0.0, -0.004, 0.065 - ri * 0.042),
                                 (0.024, 0.008, 0.016), 0.0012, 1, rmat)

        # Sweeping port & starboard side avionics consoles (y = -1.12..+0.72)
        _add_bevel_box_frame(bm, Vector((sx * 0.84, -0.20, -0.58)),
                             Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.24, 1.84, 0.36), bevel_w=0.010, bevel_segs=1, mat_idx=0)
        sd_o, sd_r, sd_u, sd_f = _make_panel_frame((sx * 0.78, -0.18, -0.34),
                                                   yaw_deg=sx * -86.0, pitch_deg=34.0)
        _add_bevel_box_frame(bm, sd_o, sd_r, sd_u, sd_f, (0.0, 0.055, 0.0),
                             (1.74, 0.14, 0.28), bevel_w=0.012, bevel_segs=2, mat_idx=0)
        for sub_x in (-0.48, 0.02, 0.50):
            _add_bevel_box_frame(bm, sd_o, sd_r, sd_u, sd_f, (sub_x, -0.016, -0.020),
                                 (0.38, 0.014, 0.155), bevel_w=0.003, bevel_segs=1, mat_idx=2)
            for ki in range(6):
                kx = sub_x - 0.14 + ki * 0.054
                kmat = (9, 10, 7, 8, 9, 10)[ki]
                _add_bevel_box_frame(bm, sd_o, sd_r, sd_u, sd_f, (kx, -0.024, -0.048),
                                     (0.022, 0.010, 0.016), 0.0015, 1, kmat)
        bd_c = sd_o + sd_r * (sx * 0.24) + sd_f * (-0.024) + sd_u * 0.022
        _add_ring_bezel(bm, bd_c, -sd_f, 0.020, 0.028, 0.012, segs=24, mat_idx=1)
        _add_ring_bezel(bm, bd_c - sd_f * 0.005, -sd_f, 0.014, 0.020, 0.006, segs=24, mat_idx=9)
        _add_cylinder(bm, bd_c + sd_f * 0.004, bd_c - sd_f * 0.006, 0.013, 0.012, segs=24, mat_idx=2)

        # Forward-angled Side Wall Crimson Waveform & Tactical Grid Screen (L_SIDE_CONSOLES!)
        sh_o, sh_r, sh_u, sh_f = _make_panel_frame((sx * 0.74, 0.14, -0.275),
                                                   yaw_deg=sx * -64.0, pitch_deg=22.0)
        _add_bevel_box_frame(bm, sh_o, sh_r, sh_u, sh_f, (0.0, 0.032, 0.0),
                             (0.465, 0.072, 0.112), bevel_w=0.006, bevel_segs=1, mat_idx=0)
        _add_recessed_bezel(bm, sh_o, sh_r, sh_u, sh_f, 0.0, -0.006, 0.0, 0.412, 0.068,
                            frame_t=0.009, depth=0.014, mat_idx=2, bolt_mat_idx=1)
        _add_bevel_box_frame(bm, sh_o, sh_r, sh_u, sh_f, (0.0, -0.011, 0.0),
                             (0.012, 0.012, 0.072), 0.002, 1, 1)
        side_hud[f"L_SIDE_CONSOLES_{'L' if sx < 0 else 'R'}"] = (
            sh_o + sh_f * (-0.007),
            sh_r, sh_u, -sh_f, 0.4092, 0.0660
        )

    # 3. FOUR SCULPTED IMPERIAL ARMORED BRIDGE SEATS WITH T-HEADRESTS (Ref 1, 3, 5!)
    _build_imperial_seat(bm, -0.46, -0.08, -0.55)
    _build_imperial_seat(bm,  0.46, -0.08, -0.55)
    _build_imperial_seat(bm, -0.48, -0.82, -0.55)
    _build_imperial_seat(bm,  0.48, -0.82, -0.55)

    # 4. WATERTIGHT REAR IMPERIAL BLAST-DOOR BULKHEAD (y = -1.44, Ref 5!)
    bk_o, bk_r, bk_u, bk_f = _make_panel_frame((0.0, -1.44, -0.04), 0.0, 0.0)
    _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (0.0, -0.04, 0.0),
                         (2.04, 0.10, 1.58), bevel_w=0.008, bevel_segs=1, mat_idx=0)
    for sx in (-1.0, 1.0):
        _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (sx * 0.175, 0.015, -0.08),
                             (0.34, 0.048, 1.24), bevel_w=0.008, bevel_segs=2, mat_idx=0)
        for rz in (-0.42, -0.14, 0.14, 0.40):
            _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (sx * 0.175, 0.042, rz),
                                 (0.27, 0.014, 0.12), bevel_w=0.004, bevel_segs=1, mat_idx=2)
        _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (sx * 0.008, 0.042, -0.08),
                             (0.010, 0.016, 1.22), 0.002, 1, 1)
        _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (sx * 0.415, 0.055, -0.08),
                             (0.135, 0.115, 1.32), bevel_w=0.010, bevel_segs=2, mat_idx=0)
        dl_o, dl_r, dl_u, dl_f = _make_panel_frame((sx * 0.66, -1.39, 0.04), yaw_deg=0.0, pitch_deg=0.0)
        _add_wall_light_stack(bm, dl_o, -dl_r, dl_u, -dl_f, n_bars=6, bar_w=0.14, bar_h=0.015,
                              spacing=0.036, frame_mat=0, plas_mat=2, light_mat=6)
    _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (0.0, 0.062, 0.57),
                         (0.98, 0.13, 0.12), bevel_w=0.010, bevel_segs=2, mat_idx=0)
    kp_o, kp_r, kp_u, kp_f = _make_panel_frame((0.415, -1.32, -0.10), yaw_deg=0.0, pitch_deg=0.0)
    _add_bevel_box_frame(bm, kp_o, kp_r, kp_u, kp_f, (0.0, 0.0, 0.0),
                         (0.075, 0.032, 0.135), 0.004, 1, 2)
    for ki, kmat in enumerate((8, 10, 9)):
        _add_bevel_box_frame(bm, kp_o, kp_r, kp_u, kp_f, (-0.018 + ki * 0.018, 0.018, 0.032),
                             (0.011, 0.006, 0.011), 0.001, 1, kmat)

    _finish_bm(bm, obj, smooth=True)
    return obj, side_hud


# ==============================================================================
# 7. EXTERIOR FORWARD LAMBDA SHUTTLE NOSE COWLING (BELOW VIEWPORT EDGE!)
# ==============================================================================

def _build_nose_cowling(mats):
    obj = _new_mesh_obj("Lambda_Nose_Cowling", [mats["sienar_dark"], mats["brushed_steel"]])
    bm = bmesh.new()

    nc_o, nc_r, nc_u, nc_f = _make_panel_frame((0.0, 1.76, -0.44), 0.0, 12.0)
    _add_trapezoid_prism(bm, nc_o, nc_r, nc_u, nc_f, w_bot=1.68, w_top=1.14, depth=0.88, height=0.14,
                         bevel_w=0.018, bevel_segs=2, mat_idx=0)
    _add_bevel_box_frame(bm, nc_o, nc_r, nc_u, nc_f, (0.0, 0.02, 0.068),
                         (0.32, 0.78, 0.036), bevel_w=0.008, bevel_segs=1, mat_idx=0)
    _add_bevel_box_frame(bm, Vector((0.0, 1.24, -0.58)),
                         Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (1.84, 0.48, 0.44), bevel_w=0.014, bevel_segs=1, mat_idx=0)
    for sx in (-1.0, 1.0):
        _add_cylinder(bm, Vector((sx * 0.80, 1.32, -0.28)), Vector((sx * 0.84, 1.60, -0.31)),
                      0.014, 0.007, segs=24, mat_idx=1)

    _finish_bm(bm, obj, smooth=True)
    return obj


# ==============================================================================
# 8. SEAMLESS WIDE PANORAMIC VIEWPORT GLASS (Lambda_Canopy_Glass)
# ==============================================================================

def _build_canopy_glass(mats):
    obj = _new_mesh_obj("Lambda_Canopy_Glass", [mats["glass"]])
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    # Smoothly tapered Imperial Lambda wrap-around panoramic viewport pane!
    # Tapers cleanly inward from B-pillar -> A-pillar -> rounded forward nose (ZERO outward kinks!)
    bot_profile = [
        Vector((-0.94, 0.22, -0.23)),
        Vector((-0.90, 0.90, -0.23)),
        Vector((-0.79, 1.31, -0.22)),
        Vector((-0.42, 1.36, -0.22)),
        Vector(( 0.00, 1.38, -0.22)),
        Vector(( 0.42, 1.36, -0.22)),
        Vector(( 0.79, 1.31, -0.22)),
        Vector(( 0.90, 0.90, -0.23)),
        Vector(( 0.94, 0.22, -0.23)),
    ]
    top_profile = [
        Vector((-0.77, 0.22, 0.50)),
        Vector((-0.73, 0.86, 0.47)),
        Vector((-0.67, 1.23, 0.565)),
        Vector((-0.36, 1.27, 0.58)),
        Vector(( 0.00, 1.28, 0.58)),
        Vector(( 0.36, 1.27, 0.58)),
        Vector(( 0.67, 1.23, 0.565)),
        Vector(( 0.73, 0.86, 0.47)),
        Vector(( 0.77, 0.22, 0.50)),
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
# 9. NATIVE DIEGETIC HUD MESH (Lambda_Console_HUD -> Lambda_cockpit-HUD)
# ==============================================================================

def _atlas_key_for(spec_key):
    if spec_key in HUD_RECTS:
        return spec_key
    for prefix in ("L_TOP_STRIPS", "L_OVERHEAD_HUD", "L_SIDE_CONSOLES"):
        if spec_key.startswith(prefix):
            return prefix
    raise KeyError(f"Unknown HUD atlas key: {spec_key}")


def _build_hud_mesh(mats, hud_specs):
    obj = _new_mesh_obj("Lambda_Console_HUD", [mats["hud"]])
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
        assert err_pct < 3.0, f"HUD aspect ratio mismatch on {key}: {err_pct:.2f}%"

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
# 10. STUDIO 6-PANEL CONTACT SHEET RENDERER (HIGH-CONTRAST PBR REFLECTION PROOF)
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

    # Deep Star Wars orbital space sky with glowing blue planetary atmosphere horizon band (Ref 1!)
    w = bpy.data.worlds.new("LambdaStudioWorld")
    scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    w_out = nt.nodes.new("ShaderNodeOutputWorld")
    w_bg = nt.nodes.new("ShaderNodeBackground")
    w_bg.inputs["Strength"].default_value = 1.10
    w_tc = nt.nodes.new("ShaderNodeTexCoord")
    w_sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    w_ramp = nt.nodes.new("ShaderNodeValToRGB")
    cr = w_ramp.color_ramp
    cr.elements[0].position = 0.0
    cr.elements[0].color = (0.010, 0.020, 0.048, 1.0)
    e1 = cr.elements.new(0.45)
    e1.color = (0.055, 0.160, 0.360, 1.0)
    e2 = cr.elements.new(0.51)
    e2.color = (0.012, 0.028, 0.068, 1.0)
    cr.elements[-1].position = 0.68
    cr.elements[-1].color = (0.004, 0.007, 0.016, 1.0)
    nt.links.new(w_tc.outputs["Generated"], w_sep.inputs["Vector"])
    nt.links.new(w_sep.outputs["Z"], w_ramp.inputs["Fac"])
    nt.links.new(w_ramp.outputs["Color"], w_bg.inputs["Color"])
    nt.links.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    def add_light(name, ltype, loc, rot_deg, energy, col, size=0.65, spread_deg=None):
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
        bpy.context.collection.objects.link(lo)

    # 1. Crisp orbital key sun through panoramic slit (sharp metallic bevel & plastic Fresnel highlights!)
    add_light("OrbitKeySun", "SUN", (1.6, 3.0, 1.8), (54.0, 14.0, -148.0), 3.6, (0.84, 0.92, 1.0))
    # 2. Controlled specular sky panel inside cabin angled down onto forward flight deck (zero glass glare card!)
    add_light("DeckSpecular", "AREA", (0.0, 0.42, 0.40), (42.0, 0.0, 0.0), 28.0, (0.80, 0.92, 1.0), 0.85, 82.0)
    # 3. Soft Imperial crimson HUD bounce light matching L_CENTER_MAIN plane (Jedi: Survivor Ref 3 & 4!)
    add_light("CrimsonBounce", "AREA", (0.0, 0.84, -0.23), (-106.0, 0.0, 0.0), 6.5, (1.0, 0.18, 0.10), 0.42, 110.0)
    # 4. Crisp cool-white overhead bridge fill + rear corridor fill
    add_light("BridgeOverheadFill", "AREA", (0.0, -0.25, 0.56), (0.0, 0.0, 0.0), 30.0, (0.88, 0.93, 1.0), 0.95)
    add_light("RearBulkheadFill", "AREA", (0.0, -0.78, 0.18), (-82.0, 0.0, 0.0), 28.0, (0.90, 0.94, 1.0), 0.85)
    add_light("PedestalRim", "AREA", (-0.42, 0.36, 0.12), (62.0, 0.0, -48.0), 18.0, (0.94, 0.97, 1.0), 0.55)

    cam_d = bpy.data.cameras.new("StudioCam")
    cam_d.clip_start = 0.02
    cam_o = bpy.data.objects.new("StudioCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o

    glass_obj = bpy.data.objects.get("Lambda_Canopy_Glass")
    font_lbl = _load_pil_font(15)
    font_sm = _load_pil_font(11)

    views = [
        ("1. PILOT EYE POV (0,0,0) + COMBAT WINDOW", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), 66.0, True, True),
        ("2. CLOSE-UP: CENTER HOOD, GLOBE, BOOM & THROTTLE", (0.0, 0.08, -0.02), (0.0, 0.82, -0.32), 50.0, False, False),
        ("3. WIDE IMPERIAL BRIDGE (4 SEATS, GRATING, LIGHTS)", (-0.66, -0.82, 0.34), (0.12, 0.56, -0.32), 62.0, True, False),
        ("4. LEFT STATION: WING MFD, U-YOKE & SIDE CONSOLE", (-0.08, 0.06, -0.04), (-0.54, 0.78, -0.34), 52.0, False, False),
        ("5. OVERHEAD IMPERIAL SWITCH BAY & HANGING TOGGLES", (0.0, 0.06, -0.08), (0.0, 0.94, 0.52), 56.0, True, False),
        ("6. REAR IMPERIAL BLAST DOOR, REAR SEATS & SLITS", (0.0, 0.24, 0.04), (0.0, -1.42, -0.14), 66.0, False, False),
    ]

    panel_w, panel_h = 800, 450
    imgs = []
    for idx, (title, loc, tgt, fov_v, show_glass, draw_ret) in enumerate(views):
        if glass_obj is not None:
            glass_obj.hide_render = not show_glass
        _point_camera(cam_o, loc, tgt, fov_v)
        tmp_p = os.path.join(TEX_DIR, f"lambda_panel_{idx + 1}.png")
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
        print(f'    "{k}": {r},  # {r[2]-r[0]}x{r[3]-r[1]} ({(r[2]-r[0])/(r[3]-r[1]):.2f}:1)')


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    _audit_hud_rects()

    print("[LAMBDA v0.25.4] Synthesizing physically-based 2K/1K Sienar metal & plastic textures...")
    mats = _build_all_materials()

    print("[LAMBDA v0.25.4] Sculpting film-reference Lambda-class T-4a Imperial Shuttle cockpit...")
    hull_obj, ovh_hud = _build_hull_structure(mats)
    cons_obj, fwd_hud = _build_flight_console(mats)
    int_obj, side_hud = _build_bridge_interior(mats)
    nose_obj = _build_nose_cowling(mats)
    glass_obj = _build_canopy_glass(mats)

    all_hud = {}
    all_hud.update(fwd_hud)
    all_hud.update(ovh_hud)
    all_hud.update(side_hud)
    hud_obj = _build_hud_mesh(mats, all_hud)

    export_objs = [hull_obj, cons_obj, int_obj, nose_obj, glass_obj, hud_obj]

    tot_tris = 0
    bb_min = Vector((1e9, 1e9, 1e9))
    bb_max = Vector((-1e9, -1e9, -1e9))
    for obj in export_objs:
        nlow = obj.name.lower()
        if obj.name != "Lambda_Canopy_Glass":
            assert not any(k in nlow for k in ("glass", "canopy", "window")), f"Forbidden glass name: {obj.name}"
        if obj.name != "Lambda_Console_HUD":
            assert "hud" not in nlow, f"Forbidden hud name: {obj.name}"
        for mat in obj.data.materials:
            mlow = mat.name.lower()
            if mat.name != "Lambda_Canopy_Glass":
                assert not any(k in mlow for k in ("glass", "canopy", "window")), f"Forbidden glass mat: {mat.name}"
            if mat.name != "Lambda_cockpit-HUD":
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
    print(f"[AUDIT] Total Triangles: {tot_tris}")
    print(f"[AUDIT] BBox Blender: min=({bb_min.x:.3f}, {bb_min.y:.3f}, {bb_min.z:.3f}) "
          f"max=({bb_max.x:.3f}, {bb_max.y:.3f}, {bb_max.z:.3f})")
    print(f"[AUDIT] HUD faces_toward_pilot={neg_y}/{len(hud_obj.data.polygons)}")
    assert neg_y == len(hud_obj.data.polygons), "HUD face not facing pilot!"

    opaque_objs = [o for o in export_objs if o.name != "Lambda_Canopy_Glass"]
    viols = _audit_clear_combat_window(opaque_objs)
    print(f"[AUDIT] Clear Combat Window (+-17H x [-7..+23V]) violations: {len(viols)}")
    for v_info in viols:
        print("  VIOLATION:", v_info)
    assert len(viols) == 0, f"Combat window obstructed! {viols[:6]}"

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
