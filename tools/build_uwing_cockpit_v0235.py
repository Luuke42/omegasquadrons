# ==============================================================================
# Omega Squadrons v0.23.5 - Film-Reference AAA UT-60D U-Wing Cockpit
# Rogue One / Star Wars: Squadrons Industrial Incom Dropship-Gunship Rig
#
# Built for Blender 5.3.1 -> Packed GLB for Godot 4 (cockpits/uwing.glb)
# Strictly 7-bit ASCII. Zero primitive placeholders.
# ==============================================================================

import os
import math
import tempfile
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

OUT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\cockpits\uwing.glb"
OUT_STUDIO = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0235_uwing_cockpit_studio.png"
)

TEX_DIR = os.path.join(tempfile.gettempdir(), "uwing_cockpit_v0235_tex")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(os.path.dirname(OUT_STUDIO), exist_ok=True)

# Exact 512x512 pixel rect dictionary for Uwing_cockpit-HUD
# Exported identically to Godot _draw_uwing_native() in cockpit_diegetic_hud.gd
HUD_RECTS = {
    "S_MAIN_MFD":        (8,   8,   304, 200),
    "S_RADAR":           (316, 8,   504, 196),
    "S_RED_LED_BAR":     (8,   212, 304, 248),
    "S_ABILITIES":       (8,   260, 304, 326),
    "S_SPEED_BAR":       (316, 208, 384, 388),
    "S_RIGHT_GAUGE":     (396, 208, 504, 316),
    "S_LEFT_LEDS":       (8,   338, 84,  504),
    "S_RIGHT_LEDS":      (94,  338, 170, 504),
    "S_RIGHT_TOP":       (182, 338, 304, 392),
    "S_RIGHT_MAIN":      (182, 402, 384, 504),
    "S_RIGHT_RED_STRIP": (396, 328, 504, 356),
    "S_SILL_PAD":        (396, 368, 504, 504),
}


# ==============================================================================
# 1. PROCEDURAL 2K / 1K PBR TEXTURE SYNTHESIS (NumPy + PIL)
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
    rgb = np.stack([
        np.clip((nx * 0.5 + 0.5) * 255.0, 0, 255),
        np.clip((ny * 0.5 + 0.5) * 255.0, 0, 255),
        np.clip((nz * 0.5 + 0.5) * 255.0, 0, 255),
    ], axis=-1).astype(np.uint8)
    return rgb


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


def _gen_incom_grey_2k():
    # 2048x2048 weathered light olive-grey Incom painted aluminum/steel
    # Signature Rogue One / Squadrons A-pillars, side sill, structural framing!
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=111)
    n2 = _fbm_noise(S, S, 5, seed=117)
    n3 = _fbm_noise(S, S, 4, seed=123)

    # Fine vertical/horizontal industrial brush grain
    rng = np.random.default_rng(131)
    streak_raw = rng.normal(0.0, 1.0, (S, 96)).astype(np.float32)
    streak = np.asarray(
        Image.fromarray(np.clip(streak_raw * 40 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    panel_im = Image.new("L", (S, S), 192)
    edge_im = Image.new("L", (S, S), 0)
    rivet_im = Image.new("L", (S, S), 128)
    pd = ImageDraw.Draw(panel_im)
    ed = ImageDraw.Draw(edge_im)
    rd = ImageDraw.Draw(rivet_im)

    step = 256
    for x in range(0, S, step):
        pd.line([(x, 0), (x, S)], fill=42, width=5)
        ed.line([(x + 5, 0), (x + 5, S)], fill=200, width=5)
        ed.line([(x - 5, 0), (x - 5, S)], fill=170, width=4)
    for y in range(0, S, step):
        pd.line([(0, y), (S, y)], fill=42, width=5)
        ed.line([(0, y + 5), (S, y + 5)], fill=190, width=5)
        ed.line([(0, y - 5), (S, y - 5)], fill=160, width=4)

    # Secondary access hatches & recessed stencil panel seams
    for gy in range(0, S, 512):
        for gx in range(0, S, 512):
            pd.rectangle([gx + 34, gy + 34, gx + 222, gy + 222], outline=64, width=3)
            ed.rectangle([gx + 38, gy + 38, gx + 218, gy + 218], outline=160, width=3)

    # Countersunk rivets along all panel boundaries
    for gy in range(0, S, step):
        for gx in range(0, S, step):
            for k in range(28, step - 16, 40):
                for (rx, ry) in [(gx + k, gy + 16), (gx + k, gy + step - 16),
                                 (gx + 16, gy + k), (gx + step - 16, gy + k)]:
                    if 0 <= rx < S and 0 <= ry < S:
                        rd.ellipse([rx - 5, ry - 5, rx + 5, ry + 5], fill=40)
                        rd.ellipse([rx - 3, ry - 3, rx + 3, ry + 3], fill=222)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(1.1)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.8)), dtype=np.float32) / 255.0
    rivet = np.asarray(rivet_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0

    # Rebel military paint chipping & oil-grime streaking
    chip = np.clip(edge * (0.28 + 1.35 * np.clip(n2 - 0.42, 0.0, 1.0)), 0.0, 1.0)
    grime = np.clip((n1 - 0.40) * 1.9, 0.0, 1.0)
    scuff = np.clip((n3 - 0.56) * 2.4, 0.0, 1.0)

    # Cool pale Rebel olive-grey base paint (Ref 6 & Ref 7 A-pillar & left sill!)
    r = 138.0 + n1 * 18.0 + streak * 12.0 - grime * 34.0 - scuff * 18.0 + chip * 44.0
    g = 144.0 + n1 * 18.0 + streak * 12.0 - grime * 35.0 - scuff * 18.0 + chip * 42.0
    b = 140.0 + n1 * 17.0 + streak * 11.0 - grime * 38.0 - scuff * 16.0 + chip * 44.0

    seam_dark = np.clip((0.72 - panel) * 2.2, 0.0, 1.0)
    ao = np.clip(0.56 + panel * 0.44 - grime * 0.14, 0.28, 1.0)
    ao_bake = 0.74 + 0.26 * ao

    r = (r * (1.0 - seam_dark * 0.62) + seam_dark * 22.0) * ao_bake
    g = (g * (1.0 - seam_dark * 0.64) + seam_dark * 21.0) * ao_bake
    b = (b * (1.0 - seam_dark * 0.66) + seam_dark * 18.0) * ao_bake

    albedo = np.stack([
        np.clip(r, 18, 224),
        np.clip(g, 20, 228),
        np.clip(b, 18, 226),
    ], axis=-1).astype(np.uint8)

    height = panel * 0.55 + (rivet - 0.5) * 0.44 + streak * 0.05 + n2 * 0.10 - chip * 0.12
    h_1k = np.asarray(
        Image.fromarray(np.clip(height * 255.0, 0, 255).astype(np.uint8)).resize((1024, 1024), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    normal = _height_to_normal(h_1k, strength=2.8)

    rough = np.clip(0.56 + grime * 0.24 - chip * 0.26 + n2 * 0.12, 0.22, 0.90)
    metal = np.clip(0.22 + chip * 0.64 + (rivet - 0.5) * 0.22, 0.08, 0.92)
    orm_2k = np.stack([
        (ao * 255.0).astype(np.uint8),
        (rough * 255.0).astype(np.uint8),
        (metal * 255.0).astype(np.uint8),
    ], axis=-1)
    orm_1k = np.asarray(Image.fromarray(orm_2k).resize((1024, 1024), Image.BILINEAR))

    return {
        "albedo": _save_tex(albedo, "uwing_incom_grey_albedo.jpg", quality=88),
        "normal": _save_tex(normal, "uwing_incom_grey_normal.png", is_png=True),
        "orm": _save_tex(orm_1k, "uwing_incom_grey_orm.jpg", quality=88),
    }


def _gen_console_gunmetal_2k():
    # 2048x2048 dark weathered olive-gunmetal cast steel for center boxy console,
    # radar bezel, right multi-tier console, switch housings, and brackets!
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=211)
    n2 = _fbm_noise(S, S, 5, seed=223)
    rng = np.random.default_rng(229)
    brush_row = rng.normal(0.0, 1.0, (S, 64)).astype(np.float32)
    brush = np.asarray(
        Image.fromarray(np.clip(brush_row * 44 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    panel_im = Image.new("L", (S, S), 184)
    edge_im = Image.new("L", (S, S), 0)
    rivet_im = Image.new("L", (S, S), 128)
    pd = ImageDraw.Draw(panel_im)
    ed = ImageDraw.Draw(edge_im)
    rd = ImageDraw.Draw(rivet_im)

    step = 256
    for x in range(0, S, step):
        pd.line([(x, 0), (x, S)], fill=36, width=5)
        ed.line([(x + 4, 0), (x + 4, S)], fill=215, width=4)
        ed.line([(x - 4, 0), (x - 4, S)], fill=185, width=4)
    for y in range(0, S, step):
        pd.line([(0, y), (S, y)], fill=36, width=5)
        ed.line([(0, y + 4), (S, y + 4)], fill=205, width=4)
    # Recessed hex bolts at corners
    for gy in range(0, S, step):
        for gx in range(0, S, step):
            for (rx, ry) in [(gx + 22, gy + 22), (gx + step - 22, gy + 22),
                             (gx + 22, gy + step - 22), (gx + step - 22, gy + step - 22),
                             (gx + step // 2, gy + 18), (gx + step // 2, gy + step - 18)]:
                if 0 <= rx < S and 0 <= ry < S:
                    rd.ellipse([rx - 7, ry - 7, rx + 7, ry + 7], fill=34)
                    rd.ellipse([rx - 4, ry - 4, rx + 4, ry + 4], fill=224)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(1.1)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.7)), dtype=np.float32) / 255.0
    rivet = np.asarray(rivet_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0

    wear = np.clip(edge * (0.30 + 1.45 * np.clip(n2 - 0.38, 0.0, 1.0)), 0.0, 1.0)
    grime = np.clip((n1 - 0.42) * 1.85, 0.0, 1.0)

    # Dark military olive-charcoal gunmetal (Ref 6 & Ref 7 console casing!)
    r = 44.0 + n1 * 16.0 + brush * 10.0 - grime * 14.0 + wear * 72.0
    g = 47.0 + n1 * 16.0 + brush * 10.0 - grime * 14.0 + wear * 74.0
    b = 46.0 + n1 * 15.0 + brush * 10.0 - grime * 15.0 + wear * 70.0

    seam_dark = np.clip((0.72 - panel) * 2.3, 0.0, 1.0)
    ao = np.clip(0.55 + panel * 0.45 - grime * 0.14, 0.25, 1.0)
    ao_bake = 0.72 + 0.28 * ao
    r = (r * (1.0 - seam_dark * 0.60) + seam_dark * 12.0) * ao_bake
    g = (g * (1.0 - seam_dark * 0.60) + seam_dark * 12.0) * ao_bake
    b = (b * (1.0 - seam_dark * 0.62) + seam_dark * 11.0) * ao_bake

    albedo = np.stack([
        np.clip(r, 12, 198),
        np.clip(g, 13, 202),
        np.clip(b, 13, 198),
    ], axis=-1).astype(np.uint8)

    height = panel * 0.54 + (rivet - 0.5) * 0.44 + brush * 0.06 + n2 * 0.10
    h_1k = np.asarray(
        Image.fromarray(np.clip(height * 255.0, 0, 255).astype(np.uint8)).resize((1024, 1024), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    normal = _height_to_normal(h_1k, strength=2.9)

    rough = np.clip(0.46 + grime * 0.24 - wear * 0.24 + n2 * 0.10, 0.18, 0.86)
    metal = np.clip(0.48 + wear * 0.44 + (rivet - 0.5) * 0.20, 0.18, 0.96)
    orm_2k = np.stack([
        (ao * 255.0).astype(np.uint8),
        (rough * 255.0).astype(np.uint8),
        (metal * 255.0).astype(np.uint8),
    ], axis=-1)
    orm_1k = np.asarray(Image.fromarray(orm_2k).resize((1024, 1024), Image.BILINEAR))

    return {
        "albedo": _save_tex(albedo, "uwing_console_gunmetal_albedo.jpg", quality=88),
        "normal": _save_tex(normal, "uwing_console_gunmetal_normal.png", is_png=True),
        "orm": _save_tex(orm_1k, "uwing_console_gunmetal_orm.jpg", quality=88),
    }


def _gen_hull_exterior_1k():
    # UT-60D U-Wing weathered Rebel off-white hull (u < 0.56) +
    # weathered Rebel rust-orange/red center nose stripe (u >= 0.56), matching Ref 7!
    S = 1024
    n1 = _fbm_noise(S, S, 5, seed=307)
    n2 = _fbm_noise(S, S, 5, seed=313)
    wear = np.clip((n2 - 0.56) * 2.8, 0.0, 1.0)
    scorch = np.clip((n1 - 0.54) * 2.1, 0.0, 1.0)
    split = int(S * 0.56)

    albedo = np.zeros((S, S, 3), dtype=np.float32)
    # Weathered Rebel off-white hull plating
    albedo[:, :split, 0] = 212.0 - n1[:, :split] * 26.0 - wear[:, :split] * 44.0 - scorch[:, :split] * 22.0
    albedo[:, :split, 1] = 208.0 - n1[:, :split] * 26.0 - wear[:, :split] * 44.0 - scorch[:, :split] * 24.0
    albedo[:, :split, 2] = 198.0 - n1[:, :split] * 28.0 - wear[:, :split] * 42.0 - scorch[:, :split] * 26.0

    # Weathered Rebel rust-red / orange-terracotta racing stripe (Ref 7 nose!)
    albedo[:, split:, 0] = 166.0 - n1[:, split:] * 28.0 + wear[:, split:] * 26.0 - scorch[:, split:] * 24.0
    albedo[:, split:, 1] = 56.0  - n1[:, split:] * 14.0 + wear[:, split:] * 66.0 - scorch[:, split:] * 12.0
    albedo[:, split:, 2] = 34.0  - n1[:, split:] * 12.0 + wear[:, split:] * 68.0 - scorch[:, split:] * 10.0

    alb_im = Image.fromarray(np.clip(albedo, 0, 255).astype(np.uint8))
    h_im = Image.new("L", (S, S), 188)
    ad = ImageDraw.Draw(alb_im)
    hd = ImageDraw.Draw(h_im)
    for x in range(0, S, 128):
        ad.line([(x, 0), (x, S)], fill=(54, 52, 48), width=4)
        hd.line([(x, 0), (x, S)], fill=48, width=4)
    for y in range(0, S, 128):
        ad.line([(0, y), (S, y)], fill=(54, 52, 48), width=4)
        hd.line([(0, y), (S, y)], fill=48, width=4)

    # Subtle grime streaks along longitudinal panel lines
    for x in range(128, S, 256):
        ad.line([(x + 4, 0), (x + 4, S)], fill=(120, 114, 106), width=2)

    h_arr = np.asarray(h_im.filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32) / 255.0 + n1 * 0.12
    normal = _height_to_normal(h_arr, strength=2.8)
    ao = np.clip((0.72 + h_arr * 0.28) * 255.0, 105, 255).astype(np.uint8)
    rough = np.clip((0.48 + n1 * 0.24 - wear * 0.18) * 255.0, 65, 228).astype(np.uint8)
    metal = np.clip((0.18 + wear * 0.58) * 255.0, 24, 220).astype(np.uint8)
    orm = np.stack([ao, rough, metal], axis=-1)

    return {
        "albedo": _save_tex(np.asarray(alb_im, dtype=np.uint8), "uwing_hull_albedo.jpg", quality=88),
        "normal": _save_tex(normal, "uwing_hull_normal.png", is_png=True),
        "orm": _save_tex(orm, "uwing_hull_orm.jpg", quality=88),
    }


def _gen_conduit_and_machined_1k():
    # u in [0.0..0.60]: Dark charcoal ribbed braided conduit rubber & grip rubber
    # u in [0.60..1.0]: Brushed machined light-grey aluminum/steel (right stick grip,
    #                   holo-emitter cone, rotary switches, toggle levers, hose collars!)
    S = 1024
    n1 = _fbm_noise(S, S, 4, seed=401)
    n2 = _fbm_noise(S, S, 4, seed=409)
    yy = np.linspace(0, 1, S, dtype=np.float32)[:, None]
    xx = np.linspace(0, 1, S, dtype=np.float32)[None, :]

    rib = 0.5 + 0.5 * np.sin(yy * math.pi * 84.0)
    braid = 0.5 + 0.5 * np.sin((xx * 28.0 + yy * 42.0) * math.pi) * np.sin((xx * 28.0 - yy * 42.0) * math.pi)

    albedo = np.zeros((S, S, 3), dtype=np.float32)
    rough = np.zeros((S, S), dtype=np.float32)
    metal = np.zeros((S, S), dtype=np.float32)
    height = np.zeros((S, S), dtype=np.float32)

    split = int(S * 0.60)
    # Dark braided ribbed conduit & rubber dust boot
    base_c = 20.0 + rib * 18.0 + braid[:, :split] * 8.0 + n1[:, :split] * 8.0
    albedo[:, :split, 0] = base_c * 0.96
    albedo[:, :split, 1] = base_c * 1.00
    albedo[:, :split, 2] = base_c * 1.04
    rough[:, :split] = 0.62 - rib * 0.14 + n1[:, :split] * 0.12
    metal[:, :split] = 0.14
    height[:, :split] = 0.16 + rib * 0.64 + braid[:, :split] * 0.16

    # Brushed machined aluminum / titanium grip & emitter metal
    groove = 0.5 + 0.5 * np.sin(yy * math.pi * 46.0)
    base_m = 148.0 + groove * 22.0 + n1[:, split:] * 18.0 - n2[:, split:] * 16.0
    albedo[:, split:, 0] = base_m * 0.98
    albedo[:, split:, 1] = base_m * 1.00
    albedo[:, split:, 2] = base_m * 1.03
    rough[:, split:] = 0.30 + n1[:, split:] * 0.14
    metal[:, split:] = 0.86
    height[:, split:] = 0.35 + groove * 0.42 + n2[:, split:] * 0.08

    normal = _height_to_normal(height, strength=3.4)
    ao = np.clip((0.55 + height * 0.45) * 255.0, 92, 255).astype(np.uint8)
    orm = np.stack([
        ao,
        (np.clip(rough, 0.16, 0.92) * 255.0).astype(np.uint8),
        (np.clip(metal, 0.04, 0.96) * 255.0).astype(np.uint8),
    ], axis=-1)

    return {
        "albedo": _save_tex(np.clip(albedo, 0, 255).astype(np.uint8), "uwing_conduit_albedo.jpg", quality=88),
        "normal": _save_tex(normal, "uwing_conduit_normal.png", is_png=True),
        "orm": _save_tex(orm, "uwing_conduit_orm.jpg", quality=88),
    }


def _gen_seat_fabric_1k():
    # Dark olive-charcoal Rebel pilot flight-seat ribbed canvas/leather + tan harness straps (u >= 0.72)
    S = 1024
    n1 = _fbm_noise(S, S, 5, seed=503)
    n2 = _fbm_noise(S, S, 4, seed=509)
    yy = np.linspace(0, 1, S, dtype=np.float32)[:, None]
    rib = 0.5 + 0.5 * np.sin(yy * math.pi * 24.0)
    split = int(S * 0.72)

    albedo = np.zeros((S, S, 3), dtype=np.float32)
    rough = np.zeros((S, S), dtype=np.float32)
    metal = np.zeros((S, S), dtype=np.float32)
    height = np.zeros((S, S), dtype=np.float32)

    # Charcoal-olive padded flight seat
    albedo[:, :split, 0] = 36.0 + rib * 12.0 + n1[:, :split] * 14.0
    albedo[:, :split, 1] = 39.0 + rib * 13.0 + n1[:, :split] * 14.0
    albedo[:, :split, 2] = 37.0 + rib * 11.0 + n1[:, :split] * 12.0
    rough[:, :split] = 0.76 + n2[:, :split] * 0.14
    metal[:, :split] = 0.04
    height[:, :split] = 0.28 + rib * 0.54 + n2[:, :split] * 0.12

    # Rebel military webbing harness straps
    weave = 0.5 + 0.5 * np.sin(yy * math.pi * 120.0)
    albedo[:, split:, 0] = 98.0 + weave * 14.0 - n1[:, split:] * 18.0
    albedo[:, split:, 1] = 92.0 + weave * 13.0 - n1[:, split:] * 18.0
    albedo[:, split:, 2] = 78.0 + weave * 11.0 - n1[:, split:] * 16.0
    rough[:, split:] = 0.86 + n2[:, split:] * 0.08
    metal[:, split:] = 0.02
    height[:, split:] = 0.42 + weave * 0.34

    normal = _height_to_normal(height, strength=2.6)
    ao = np.clip((0.64 + height * 0.36) * 255.0, 105, 255).astype(np.uint8)
    orm = np.stack([
        ao,
        (np.clip(rough, 0.45, 0.96) * 255.0).astype(np.uint8),
        (metal * 255.0).astype(np.uint8),
    ], axis=-1)

    return {
        "albedo": _save_tex(np.clip(albedo, 0, 255).astype(np.uint8), "uwing_seat_albedo.jpg", quality=86),
        "normal": _save_tex(normal, "uwing_seat_normal.png", is_png=True),
        "orm": _save_tex(orm, "uwing_seat_orm.jpg", quality=86),
    }


def _gen_indicator_accents_512():
    # 512x512 4-band indicator material (Base Color + Emissive) for physical 3D domes & buttons:
    # u in [0.00..0.25]: Bright glowing emerald-green push-button (right gauge mid button!)
    # u in [0.25..0.50]: Glossy deep ruby-red dome indicator (center top-right, right gauge bottom, left sill!)
    # u in [0.50..0.75]: Dark olive-green unlit/dim translucent dome button (right gauge top button)
    # u in [0.75..1.00]: Warm amber-gold status jewel indicator
    S = 512
    alb = np.zeros((S, S, 3), dtype=np.uint8)
    emi = np.zeros((S, S, 3), dtype=np.uint8)
    orm = np.zeros((S, S, 3), dtype=np.uint8)

    q = S // 4
    # Band 0: Bright glowing emerald-green button
    alb[:, 0:q] = (64, 245, 118)
    emi[:, 0:q] = (46, 255, 104)
    orm[:, 0:q] = (255, 48, 12)

    # Band 1: Glossy ruby-red dome button (subtle warm glow inside)
    alb[:, q:2 * q] = (176, 22, 18)
    emi[:, q:2 * q] = (145, 16, 12)
    orm[:, q:2 * q] = (255, 36, 18)

    # Band 2: Dark olive-green status button
    alb[:, 2 * q:3 * q] = (34, 72, 42)
    emi[:, 2 * q:3 * q] = (10, 32, 14)
    orm[:, 2 * q:3 * q] = (255, 52, 18)

    # Band 3: Warm amber-gold backlit jewel
    alb[:, 3 * q:S] = (242, 164, 42)
    emi[:, 3 * q:S] = (248, 152, 28)
    orm[:, 3 * q:S] = (255, 44, 15)

    return {
        "albedo": _save_tex(alb, "uwing_accents_albedo.jpg", quality=92),
        "emissive": _save_tex(emi, "uwing_accents_emissive.jpg", quality=92),
        "orm": _save_tex(orm, "uwing_accents_orm.jpg", quality=90),
    }


def _gen_hud_diagnostic_512():
    # Crisp 512x512 diagnostic Star Wars: Squadrons UT-60D U-Wing HUD preview!
    # Matches Ref 6 & Ref 7 emerald-green dual-ring MFD, red 10-LED bar,
    # 3 ability icon/counter tiles, left radar+speed bar, right circular green gauge,
    # twin multicolor vertical LED columns, and right multi-tier tactical grids!
    S = 512
    im = Image.new("RGB", (S, S), (5, 7, 6))
    d = ImageDraw.Draw(im)

    f28 = _load_pil_font(28)
    f20 = _load_pil_font(20)
    f18 = _load_pil_font(18)
    f15 = _load_pil_font(15)
    f13 = _load_pil_font(13)
    f11 = _load_pil_font(11)

    em_bg = (22, 118, 42)
    em_hi = (52, 224, 92)
    em_br = (134, 255, 162)
    lime = (210, 255, 140)
    wht = (242, 255, 246)
    red = (255, 48, 36)
    amb = (232, 198, 86)
    cyn = (68, 228, 255)
    dark_g = (12, 34, 18)

    # ------------------------------------------------------------------
    # 1. S_MAIN_MFD (8, 8, 304, 200) - Iconic Emerald-Green Dual-Ring MFD
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["S_MAIN_MFD"]
    d.rectangle([x0, y0, x1, y1], fill=(10, 68, 22), outline=em_hi, width=3)
    # Deep luminous emerald-green central screen field matching Ref 7!
    d.rectangle([x0 + 8, y0 + 8, x1 - 8, y1 - 8], fill=(14, 108, 34), outline=em_hi, width=2)
    # Subtle horizontal CRT scanlines across emerald field
    for sy in range(y0 + 12, y1 - 10, 4):
        d.line([(x0 + 10, sy), (x1 - 10, sy)], fill=(20, 126, 42), width=1)
    # Top telemetry bar recessed cleanly below top bezel chamfer
    d.rectangle([x0 + 34, y0 + 16, x1 - 34, y0 + 29], fill=(8, 26, 12), outline=em_hi, width=1)
    d.text((x0 + 42, y0 + 16), "UT-60D U-WING  SYS NOM", fill=em_br, font=f11)

    # Left Dual-Ring: Shield Ring + Horizontal Top-Down U-Wing Silhouette (Ref 7!)
    lcx, lcy, lr = x0 + 86, y0 + 104, 54
    d.ellipse([lcx - lr - 5, lcy - lr - 5, lcx + lr + 5, lcy + lr + 5], outline=em_hi, width=2)
    d.ellipse([lcx - lr, lcy - lr, lcx + lr, lcy + lr], fill=(18, 122, 40), outline=lime, width=5)
    # Crisp white UT-60D U-Wing silhouette pointing left (matching Ref 7!)
    uwing_poly = [
        (lcx - 40, lcy - 7),   # upper forward mandible tip
        (lcx - 10, lcy - 14),  # upper nose shoulder
        (lcx + 12, lcy - 25),  # upper swept wing root
        (lcx + 33, lcy - 23),  # upper engine nacelle
        (lcx + 31, lcy - 11),
        (lcx + 25, lcy - 8),
        (lcx + 25, lcy + 8),
        (lcx + 31, lcy + 11),
        (lcx + 33, lcy + 23),  # lower engine nacelle
        (lcx + 12, lcy + 25),  # lower swept wing root
        (lcx - 10, lcy + 14),  # lower nose shoulder
        (lcx - 40, lcy + 7),   # lower forward mandible tip
        (lcx - 17, lcy + 3),   # split mandible inner notch
        (lcx - 17, lcy - 3),
    ]
    d.polygon(uwing_poly, fill=wht, outline=lime)
    d.rectangle([lcx - 8, lcy - 5, lcx + 6, lcy + 5], fill=(14, 108, 34))

    # Right Dual-Ring: Hull Integrity Circle + "100" Readout (Ref 7!)
    rcx, rcy, rr = x0 + 210, y0 + 104, 54
    d.ellipse([rcx - rr - 5, rcy - rr - 5, rcx + rr + 5, rcy + rr + 5], outline=em_hi, width=2)
    d.ellipse([rcx - rr, rcy - rr, rcx + rr, rcy + rr], fill=(18, 122, 40), outline=wht, width=5)
    d.line([(rcx - rr - 10, rcy), (rcx - rr + 8, rcy)], fill=em_br, width=2)
    d.line([(rcx + rr - 8, rcy), (rcx + rr + 10, rcy)], fill=em_br, width=2)
    d.text((rcx - 27, rcy - 17), "100", fill=wht, font=f28)
    d.rectangle([rcx - 10, rcy + 16, rcx + 10, rcy + 28], outline=wht, width=2)
    d.ellipse([rcx - 3, rcy + 19, rcx + 3, rcy + 25], fill=em_br)

    # Bottom numeric readout "2194" & telemetry dashes (Ref 7!)
    d.line([(x0 + 28, y1 - 22), (x0 + 96, y1 - 22)], fill=em_br, width=2)
    d.text((x0 + 120, y1 - 29), "2194", fill=wht, font=f20)
    d.line([(x1 - 96, y1 - 22), (x1 - 28, y1 - 22)], fill=em_br, width=2)

    # ------------------------------------------------------------------
    # 2. S_RADAR (316, 8, 504, 196) - Upper-Left Circular Radar Scope
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["S_RADAR"]
    d.rectangle([x0, y0, x1, y1], fill=(12, 16, 11), outline=(92, 108, 62), width=3)
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    for rr_i, col_i in [(76, (158, 166, 94)), (48, (118, 128, 72)), (22, (164, 174, 102))]:
        d.ellipse([cx - rr_i, cy - rr_i, cx + rr_i, cy + rr_i], outline=col_i, width=2)
    # Cardinal and diagonal reticle spokes (exact Squadrons radar!)
    for deg in (0, 45, 90, 135, 180, 225, 270, 315):
        a = math.radians(deg)
        r_in = 22 if deg % 90 == 0 else 48
        r_out = 84
        d.line([
            (cx + math.cos(a) * r_in, cy + math.sin(a) * r_in),
            (cx + math.cos(a) * r_out, cy + math.sin(a) * r_out),
        ], fill=(132, 142, 78), width=2 if deg % 90 == 0 else 1)
    # Locked target white bracket + red enemy blips + friendly pips (Ref 7!)
    tx, ty = cx - 26, cy - 30
    d.rectangle([tx - 11, ty - 11, tx + 11, ty + 11], outline=wht, width=2)
    for (bx, by, bc, br) in [
        (tx, ty, red, 4),
        (tx + 14, ty + 10, red, 3),
        (cx - 38, cy + 4, red, 3),
        (cx + 34, cy - 16, cyn, 3),
        (cx + 16, cy + 36, em_hi, 3),
    ]:
        d.ellipse([bx - br, by - br, bx + br, by + br], fill=bc)

    # ------------------------------------------------------------------
    # 3. S_RED_LED_BAR (8, 212, 304, 248) - Glowing Red 10-Segment Strip
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["S_RED_LED_BAR"]
    d.rectangle([x0, y0, x1, y1], fill=(24, 4, 3), outline=(92, 16, 12), width=2)
    seg_w = 22
    gap = 6
    start_x = x0 + 12
    for i in range(10):
        sx0 = start_x + i * (seg_w + gap)
        sx1 = sx0 + seg_w
        # Vivid ruby-red LED segments with bright hot core (Ref 6 & Ref 7!)
        d.rectangle([sx0 - 1, y0 + 3, sx1 + 1, y1 - 3], fill=(240, 22, 14))
        d.rectangle([sx0 + 2, y0 + 6, sx1 - 2, y1 - 6], fill=(255, 92, 64))
        d.rectangle([sx0 + 5, y0 + 9, sx1 - 5, y1 - 9], fill=(255, 228, 208))

    # ------------------------------------------------------------------
    # 4. S_ABILITIES (8, 260, 304, 326) - 3 Backlit Ability/Counter Tiles
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["S_ABILITIES"]
    d.rectangle([x0, y0, x1, y1], fill=(24, 25, 18), outline=(74, 76, 56), width=2)
    tile_w = 90
    tile_data = [("SHD", "9"), ("SUP", "3"), ("ION", "6")]
    for idx, (tag, cnt) in enumerate(tile_data):
        tx0 = x0 + 8 + idx * (tile_w + 6)
        tx1 = tx0 + tile_w
        # Recessed dark frame + glowing pale-amber icon square + counter digit
        d.rectangle([tx0, y0 + 6, tx1, y1 - 6], fill=(32, 34, 24), outline=(92, 96, 68), width=2)
        d.rectangle([tx0 + 6, y0 + 12, tx0 + 44, y1 - 12], fill=(224, 222, 178), outline=wht, width=2)
        # Distinct iconic glyph inside each square (Ref 7!)
        icx, icy = tx0 + 25, (y0 + y1) // 2
        if idx == 0:
            # Tactical shield/resupply hexagon glyph
            d.polygon([(icx, icy - 12), (icx + 12, icy - 4), (icx + 9, icy + 11),
                       (icx - 9, icy + 11), (icx - 12, icy - 4)], outline=(30, 32, 24), width=3)
            d.ellipse([icx - 4, icy - 4, icx + 4, icy + 4], fill=(30, 32, 24))
        elif idx == 1:
            # 4-dot tactical cluster beacon glyph
            for dx, dy in [(0, -9), (-8, 2), (8, 2), (0, 9), (-4, -3), (4, -3)]:
                d.rectangle([icx + dx - 2, icy + dy - 2, icx + dx + 2, icy + dy + 2], fill=(28, 30, 22))
        else:
            # Vertical missile / ion torpedo glyph
            d.polygon([(icx, icy - 13), (icx + 5, icy - 4), (icx + 5, icy + 10),
                       (icx - 5, icy + 10), (icx - 5, icy - 4)], fill=(28, 30, 22))
            d.line([(icx - 10, icy - 8), (icx - 10, icy + 8)], fill=(28, 30, 22), width=2)
        # Crisp glowing counter digit on right half of tile
        d.text((tx0 + 54, y0 + 20), cnt, fill=(238, 236, 198), font=f20)

    # ------------------------------------------------------------------
    # 5. S_SPEED_BAR (316, 208, 384, 388) - Vertical Cyan/Amber Throttle Bar
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["S_SPEED_BAR"]
    d.rectangle([x0, y0, x1, y1], fill=(10, 14, 12), outline=(92, 108, 72), width=3)
    # Left amber scale ticks
    for k in range(11):
        ty_k = y0 + 14 + k * 12
        d.line([(x0 + 8, ty_k), (x0 + 18, ty_k)], fill=amb if k > 3 else (96, 86, 48), width=2)
    # Central vertical bar track (cyan/white glowing fill like Ref 6 & Ref 7!)
    bx0, bx1 = x0 + 22, x1 - 12
    by0, by1 = y0 + 12, y1 - 36
    d.rectangle([bx0, by0, bx1, by1], fill=(18, 26, 28), outline=(140, 150, 108), width=2)
    # Filled throttle bar (lower 68% glowing cyan + bright white sweet-spot middle band!)
    d.rectangle([bx0 + 3, by0 + 40, bx1 - 3, by1 - 3], fill=(56, 206, 228))
    d.rectangle([bx0 + 3, by0 + 48, bx1 - 3, by0 + 96], fill=(224, 248, 236))
    # Horizontal throttle pointer line
    d.line([(x0 + 6, by0 + 42), (x1 - 6, by0 + 42)], fill=wht, width=3)
    # Crisp numeric speed digits at bottom ("129")
    d.text((x0 + 14, y1 - 28), "129", fill=em_br, font=f18)

    # ------------------------------------------------------------------
    # 6. S_RIGHT_GAUGE (396, 208, 504, 316) - Round Green Ring + U-Wing Icon
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["S_RIGHT_GAUGE"]
    gcx, gcy = (x0 + x1) // 2, (y0 + y1) // 2
    gr = 48
    d.rectangle([x0, y0, x1, y1], fill=(8, 16, 10))
    d.ellipse([gcx - gr, gcy - gr, gcx + gr, gcy + gr], fill=(10, 26, 14), outline=em_hi, width=6)
    d.ellipse([gcx - 36, gcy - 36, gcx + 36, gcy + 36], outline=lime, width=3)
    # 4 cardinal tick notches
    for deg in (0, 90, 180, 270):
        a = math.radians(deg)
        d.line([
            (gcx + math.cos(a) * 35, gcy + math.sin(a) * 35),
            (gcx + math.cos(a) * 46, gcy + math.sin(a) * 46),
        ], fill=wht, width=3)
    # Vertical top-down U-Wing silhouette inside circular gauge (exact match Ref 6 & Ref 7!)
    vg_poly = [
        (gcx - 5, gcy - 22), (gcx - 2, gcy - 8), (gcx + 2, gcy - 8), (gcx + 5, gcy - 22),
        (gcx + 11, gcy - 6), (gcx + 14, gcy + 14), (gcx + 7, gcy + 18),
        (gcx + 5, gcy + 12), (gcx - 5, gcy + 12), (gcx - 7, gcy + 18),
        (gcx - 14, gcy + 14), (gcx - 11, gcy - 6),
    ]
    d.polygon(vg_poly, fill=wht, outline=em_br)

    # ------------------------------------------------------------------
    # 7. S_LEFT_LEDS (8, 338, 84, 504) - Twin Multicolor LED Column (Left)
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["S_LEFT_LEDS"]
    d.rectangle([x0, y0, x1, y1], fill=(10, 12, 13), outline=(48, 54, 52), width=2)
    left_col_c = [cyn, cyn, cyn, cyn, cyn, red, cyn, em_hi]
    right_col_c = [(64, 56, 24), (24, 148, 56), amb, (42, 46, 40), (34, 168, 66), red, em_hi, (48, 192, 82)]
    for ri in range(8):
        py = y0 + 14 + ri * 19
        for ci, col_list in enumerate((left_col_c, right_col_c)):
            px = x0 + 22 + ci * 32
            cc = col_list[ri]
            d.ellipse([px - 7, py - 6, px + 7, py + 6], fill=cc, outline=(22, 26, 24))
            d.ellipse([px - 3, py - 3, px + 3, py + 3], fill=(
                min(255, cc[0] + 90), min(255, cc[1] + 90), min(255, cc[2] + 90)
            ))

    # ------------------------------------------------------------------
    # 8. S_RIGHT_LEDS (94, 338, 170, 504) - Twin Multicolor LED Column (Right)
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["S_RIGHT_LEDS"]
    d.rectangle([x0, y0, x1, y1], fill=(10, 12, 13), outline=(48, 54, 52), width=2)
    r_left_c = [cyn, cyn, cyn, (62, 168, 224), amb, cyn, em_hi, em_hi]
    r_right_c = [(46, 52, 46), em_hi, (186, 148, 42), red, (38, 152, 68), amb, em_hi, cyn]
    for ri in range(8):
        py = y0 + 14 + ri * 19
        for ci, col_list in enumerate((r_left_c, r_right_c)):
            px = x0 + 22 + ci * 32
            cc = col_list[ri]
            d.ellipse([px - 7, py - 6, px + 7, py + 6], fill=cc, outline=(22, 26, 24))
            d.ellipse([px - 3, py - 3, px + 3, py + 3], fill=(
                min(255, cc[0] + 85), min(255, cc[1] + 85), min(255, cc[2] + 85)
            ))

    # ------------------------------------------------------------------
    # 9. S_RIGHT_TOP (182, 338, 304, 392) - Upper Right Green Telemetry
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["S_RIGHT_TOP"]
    d.rectangle([x0, y0, x1, y1], fill=(10, 28, 14), outline=em_hi, width=2)
    d.text((x0 + 8, y0 + 6), "PWR BAL  +12", fill=em_br, font=f13)
    for k in range(8):
        bx = x0 + 10 + k * 13
        bh = 10 + ((k * 7) % 16)
        d.rectangle([bx, y1 - 8 - bh, bx + 9, y1 - 8], fill=em_hi if k < 6 else amb)

    # ------------------------------------------------------------------
    # 10. S_RIGHT_MAIN (182, 402, 384, 504) - Right Angled Tactical Grid
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["S_RIGHT_MAIN"]
    d.rectangle([x0, y0, x1, y1], fill=(12, 14, 10), outline=(108, 114, 66), width=2)
    # Horizontal amber/olive tactical sweep grid lines (Ref 6 & Ref 7!)
    for gy in range(y0 + 14, y1 - 18, 10):
        d.line([(x0 + 8, gy), (x1 - 8, gy)], fill=(78, 82, 44), width=1)
    for gx in range(x0 + 24, x1 - 12, 26):
        d.line([(gx, y0 + 8), (gx, y1 - 18)], fill=(54, 58, 32), width=1)
    # Right tactical targeting arc & amber crosshairs
    tcx, tcy = x0 + 132, y0 + 46
    d.ellipse([tcx - 30, tcy - 30, tcx + 30, tcy + 30], outline=amb, width=2)
    d.ellipse([tcx - 14, tcy - 14, tcx + 14, tcy + 14], outline=(168, 174, 92), width=1)
    d.line([(tcx - 42, tcy), (tcx + 42, tcy)], fill=amb, width=1)
    d.line([(tcx, tcy - 34), (tcx, tcy + 34)], fill=amb, width=1)
    # Bottom bright cyan telemetry strip (visible at bottom of right console in Ref 6!)
    d.rectangle([x0 + 8, y1 - 18, x1 - 8, y1 - 5], fill=(12, 38, 48), outline=cyn, width=1)
    d.text((x0 + 14, y1 - 17), "NAV 048  COMMS OK", fill=cyn, font=f11)

    # ------------------------------------------------------------------
    # 11. S_RIGHT_RED_STRIP (396, 328, 504, 356) - 6-Seg Red/Amber Strip
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["S_RIGHT_RED_STRIP"]
    d.rectangle([x0, y0, x1, y1], fill=(18, 6, 5), outline=(66, 20, 16), width=2)
    for i in range(6):
        sx = x0 + 8 + i * 16
        d.rectangle([sx, y0 + 6, sx + 11, y1 - 6], fill=red if i < 5 else (110, 22, 16))

    # ------------------------------------------------------------------
    # 12. S_SILL_PAD (396, 368, 504, 504) - Lower-Left Sill Backlit Pad
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["S_SILL_PAD"]
    d.rectangle([x0, y0, x1, y1], fill=(12, 18, 20), outline=(58, 128, 134), width=2)
    pad_cols = [cyn, em_hi, em_hi, cyn, amb, red]
    for pi in range(6):
        px_b = x0 + 12 + (pi % 2) * 44
        py_b = y0 + 14 + (pi // 2) * 38
        d.rectangle([px_b, py_b, px_b + 36, py_b + 26], fill=pad_cols[pi], outline=wht, width=2)

    path = os.path.join(TEX_DIR, "uwing_hud_diagnostic.png")
    im.save(path, format="PNG")
    return path


# ==============================================================================
# 2. BLENDER MATERIAL FACTORY (Strict Naming & Packed PBR Textures)
# ==============================================================================

def _load_packed_image(filepath, colorspace="sRGB"):
    img = bpy.data.images.load(filepath, check_existing=False)
    try:
        img.colorspace_settings.name = colorspace
    except Exception:
        pass
    img.pack()
    return img


def _make_pbr_mat(name, tex_paths, normal_strength=1.0, emissive_strength=0.0,
                  coat_weight=0.0, coat_rough=0.18):
    mat = bpy.data.materials.new(name=name)
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (500, 0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (180, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    alb_tex = nt.nodes.new("ShaderNodeTexImage")
    alb_tex.location = (-360, 260)
    alb_tex.image = _load_packed_image(tex_paths["albedo"], "sRGB")
    nt.links.new(alb_tex.outputs["Color"], bsdf.inputs["Base Color"])

    orm_tex = nt.nodes.new("ShaderNodeTexImage")
    orm_tex.location = (-450, -40)
    orm_tex.image = _load_packed_image(tex_paths["orm"], "Non-Color")

    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-160, -40)
    nt.links.new(orm_tex.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    if "normal" in tex_paths:
        nrm_tex = nt.nodes.new("ShaderNodeTexImage")
        nrm_tex.location = (-450, -340)
        nrm_tex.image = _load_packed_image(tex_paths["normal"], "Non-Color")
        nrm_map = nt.nodes.new("ShaderNodeNormalMap")
        nrm_map.location = (-120, -340)
        nrm_map.inputs["Strength"].default_value = normal_strength
        nt.links.new(nrm_tex.outputs["Color"], nrm_map.inputs["Color"])
        nt.links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])

    if "emissive" in tex_paths and emissive_strength > 0.0:
        emi_tex = nt.nodes.new("ShaderNodeTexImage")
        emi_tex.location = (-450, -620)
        emi_tex.image = _load_packed_image(tex_paths["emissive"], "sRGB")
        nt.links.new(emi_tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emissive_strength

    if coat_weight > 0.0:
        bsdf.inputs["Coat Weight"].default_value = coat_weight
        bsdf.inputs["Coat Roughness"].default_value = coat_rough

    return mat


def _build_all_materials():
    mats = {}
    mats["incom"] = _make_pbr_mat("Uwing_Incom_Grey", _gen_incom_grey_2k(), normal_strength=0.95)
    mats["gunmetal"] = _make_pbr_mat("Uwing_Console_Gunmetal", _gen_console_gunmetal_2k(), normal_strength=1.0)
    mats["hull"] = _make_pbr_mat("Uwing_Hull_Exterior", _gen_hull_exterior_1k(), normal_strength=0.90)
    mats["conduit"] = _make_pbr_mat("Uwing_Conduit_Rubber", _gen_conduit_and_machined_1k(), normal_strength=1.15)
    mats["seat"] = _make_pbr_mat("Uwing_Seat_Fabric", _gen_seat_fabric_1k(), normal_strength=1.0)
    mats["accents"] = _make_pbr_mat(
        "Uwing_Indicator_Accents", _gen_indicator_accents_512(),
        emissive_strength=2.6, coat_weight=0.65, coat_rough=0.10,
    )

    # Solid opaque glowing cyan holo-emitter lens material (strictly NO glass/canopy/window/hud!)
    holo_mat = bpy.data.materials.new(name="Uwing_Holo_Glow")
    if holo_mat.node_tree is None:
        holo_mat.use_nodes = True
    nt = holo_mat.node_tree
    nt.nodes.clear()
    h_out = nt.nodes.new("ShaderNodeOutputMaterial")
    h_bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    h_bsdf.inputs["Base Color"].default_value = (0.04, 0.88, 1.0, 1.0)
    h_bsdf.inputs["Emission Color"].default_value = (0.02, 0.82, 1.0, 1.0)
    h_bsdf.inputs["Emission Strength"].default_value = 7.5
    h_bsdf.inputs["Roughness"].default_value = 0.12
    h_bsdf.inputs["Metallic"].default_value = 0.04
    h_bsdf.inputs["Coat Weight"].default_value = 0.85
    h_bsdf.inputs["Coat Roughness"].default_value = 0.05
    nt.links.new(h_bsdf.outputs["BSDF"], h_out.inputs["Surface"])
    mats["holo"] = holo_mat

    # Multi-faceted angular armored canopy glass (ONLY material with glass/canopy/window!)
    gmat = bpy.data.materials.new(name="Uwing_Canopy_Glass")
    if gmat.node_tree is None:
        gmat.use_nodes = True
    try:
        gmat.surface_render_method = "BLENDED"
    except Exception:
        pass
    nt = gmat.node_tree
    nt.nodes.clear()
    g_out = nt.nodes.new("ShaderNodeOutputMaterial")
    g_bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    g_bsdf.inputs["Base Color"].default_value = (0.76, 0.89, 0.96, 1.0)
    g_bsdf.inputs["Metallic"].default_value = 0.05
    g_bsdf.inputs["Roughness"].default_value = 0.04
    g_bsdf.inputs["IOR"].default_value = 1.49
    g_bsdf.inputs["Alpha"].default_value = 0.08
    g_bsdf.inputs["Coat Weight"].default_value = 0.92
    g_bsdf.inputs["Coat Roughness"].default_value = 0.03
    nt.links.new(g_bsdf.outputs["BSDF"], g_out.inputs["Surface"])
    mats["glass"] = gmat

    # Strictly OPAQUE Diegetic HUD material (ONLY material with "hud"!)
    hud_mat = bpy.data.materials.new(name="Uwing_cockpit-HUD")
    if hud_mat.node_tree is None:
        hud_mat.use_nodes = True
    try:
        hud_mat.blend_method = "OPAQUE"
    except Exception:
        pass
    nt = hud_mat.node_tree
    nt.nodes.clear()
    d_out = nt.nodes.new("ShaderNodeOutputMaterial")
    d_bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    d_tex = nt.nodes.new("ShaderNodeTexImage")
    d_tex.image = _load_packed_image(_gen_hud_diagnostic_512(), "sRGB")
    nt.links.new(d_tex.outputs["Color"], d_bsdf.inputs["Base Color"])
    nt.links.new(d_tex.outputs["Color"], d_bsdf.inputs["Emission Color"])
    d_bsdf.inputs["Emission Strength"].default_value = 1.85
    d_bsdf.inputs["Roughness"].default_value = 0.22
    d_bsdf.inputs["Metallic"].default_value = 0.04
    d_bsdf.inputs["Coat Weight"].default_value = 0.35
    d_bsdf.inputs["Coat Roughness"].default_value = 0.12
    nt.links.new(d_bsdf.outputs["BSDF"], d_out.inputs["Surface"])
    mats["hud"] = hud_mat

    return mats


# ==============================================================================
# 3. BMESH GEOMETRY HELPERS (High-Res Beveled, >=24 Segs Curves, Clean UVs)
# ==============================================================================

def _apply_box_uv(bm, scale=1.6, u_min=0.0, u_max=1.0, v_min=0.0, v_max=1.0, faces=None):
    uv_layer = bm.loops.layers.uv.verify()
    du = u_max - u_min
    dv = v_max - v_min
    target_faces = faces if faces is not None else bm.faces
    for f in target_faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                uu, vv = co.x * scale, co.y * scale
            elif ax >= ay and ax >= az:
                uu, vv = co.y * scale, co.z * scale
            else:
                uu, vv = co.x * scale, co.z * scale
            u_w = u_min + (uu % 1.0) * du
            v_w = v_min + (vv % 1.0) * dv
            loop[uv_layer].uv = (u_w, v_w)


def _new_obj(name, bm, materials, smooth=True, auto_box_uv=False, uv_scale=1.6):
    if auto_box_uv:
        _apply_box_uv(bm, scale=uv_scale)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()

    for m in materials:
        mesh.materials.append(m)

    if smooth:
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def _add_bevel_box(bm, center, size, rot_euler=(0.0, 0.0, 0.0), bevel_w=0.007, bevel_segs=2,
                   mat_idx=0, uv_rect=None, uv_scale=1.8):
    prev_faces = set(bm.faces)
    mat = Matrix.Translation(Vector(center)) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    scale_m = Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=mat @ scale_m)
    verts = res["verts"]
    edges = list({e for v in verts for e in v.link_edges})
    if bevel_w > 0.0:
        bmesh.ops.bevel(
            bm, geom=edges, offset=bevel_w, segments=bevel_segs,
            profile=0.5, affect="EDGES", clamp_overlap=True,
        )
    faces = [f for f in bm.faces if f not in prev_faces]
    for f in faces:
        f.material_index = mat_idx
    if uv_rect is not None:
        _apply_box_uv(bm, scale=uv_scale, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=uv_scale, u_min=0.0, u_max=1.0,
                      v_min=0.0, v_max=1.0, faces=faces)
    return faces


def _add_bevel_box_frame(bm, origin, right, up, fwd, local_center, size,
                         bevel_w=0.005, bevel_segs=2, mat_idx=0, uv_rect=None, uv_scale=2.2):
    # Create a beveled box defined cleanly in a local orthonormal frame (right, fwd, up)
    # where local X=right, local Y=fwd (away from pilot), local Z=up.
    prev_faces = set(bm.faces)
    c_world = origin + right * local_center[0] + fwd * local_center[1] + up * local_center[2]
    rot_m = Matrix((
        (right.x, fwd.x, up.x, c_world.x),
        (right.y, fwd.y, up.y, c_world.y),
        (right.z, fwd.z, up.z, c_world.z),
        (0.0,     0.0,   0.0,  1.0),
    ))
    scale_m = Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=rot_m @ scale_m)
    verts = res["verts"]
    edges = list({e for v in verts for e in v.link_edges})
    if bevel_w > 0.0:
        bmesh.ops.bevel(
            bm, geom=edges, offset=bevel_w, segments=bevel_segs,
            profile=0.5, affect="EDGES", clamp_overlap=True,
        )
    faces = [f for f in bm.faces if f not in prev_faces]
    for f in faces:
        f.material_index = mat_idx
    if uv_rect is not None:
        _apply_box_uv(bm, scale=uv_scale, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=uv_scale, u_min=0.0, u_max=1.0,
                      v_min=0.0, v_max=1.0, faces=faces)
    return faces


def _add_cylinder(bm, p0, p1, r0, r1=None, segs=24, cap=True, bevel_caps=0.0025, mat_idx=0,
                  uv_rect=None, uv_scale=2.2):
    if r1 is None:
        r1 = r0
    v0 = Vector(p0)
    v1 = Vector(p1)
    axis = v1 - v0
    length = axis.length
    if length < 1e-6:
        return []
    z_ax = axis.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_ax.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    x_ax = ref.cross(z_ax).normalized()
    y_ax = z_ax.cross(x_ax).normalized()

    if cap and bevel_caps > 0.0 and length > bevel_caps * 3.0:
        bc = min(bevel_caps, r0 * 0.35, r1 * 0.35)
        rings_def = [
            (0.0, max(1e-4, r0 - bc)),
            (bc / length, r0),
            (1.0 - bc / length, r1),
            (1.0, max(1e-4, r1 - bc)),
        ]
    else:
        rings_def = [(0.0, r0), (1.0, r1)]

    ring_verts = []
    for t, rad in rings_def:
        c = v0.lerp(v1, t)
        rv = []
        for i in range(segs):
            a = 2.0 * math.pi * i / segs
            pt = c + (x_ax * math.cos(a) + y_ax * math.sin(a)) * rad
            rv.append(bm.verts.new(pt))
        ring_verts.append(rv)

    faces = []
    for ri in range(len(ring_verts) - 1):
        rA, rB = ring_verts[ri], ring_verts[ri + 1]
        for i in range(segs):
            ni = (i + 1) % segs
            f = bm.faces.new((rA[i], rA[ni], rB[ni], rB[i]))
            f.material_index = mat_idx
            faces.append(f)

    if cap:
        f0 = bm.faces.new(list(reversed(ring_verts[0])))
        f0.material_index = mat_idx
        f1 = bm.faces.new(ring_verts[-1])
        f1.material_index = mat_idx
        faces.extend([f0, f1])

    if uv_rect is not None:
        _apply_box_uv(bm, scale=uv_scale, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=uv_scale, u_min=0.0, u_max=1.0,
                      v_min=0.0, v_max=1.0, faces=faces)
    return faces


def _add_ring_bezel(bm, center, normal, r_in, r_out, depth, segs=32, mat_idx=0, uv_rect=None):
    # Precision machined hollow cylindrical bezel ring with beveled front lip!
    c = Vector(center)
    n = Vector(normal).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = ref.cross(n).normalized()
    v = n.cross(u).normalized()

    b = min(depth * 0.25, (r_out - r_in) * 0.26)
    # 2D closed profile (radius, axial_offset along normal)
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
        rad_dir = u * math.cos(a) + v * math.sin(a)
        rv = []
        for rr, ax in prof:
            rv.append(bm.verts.new(c + rad_dir * rr + n * ax))
        rings.append(rv)

    faces = []
    np_len = len(prof)
    for k in range(segs):
        nk = (k + 1) % segs
        for j in range(np_len):
            nj = (j + 1) % np_len
            f = bm.faces.new((rings[k][j], rings[nk][j], rings[nk][nj], rings[k][nj]))
            f.material_index = mat_idx
            faces.append(f)

    if uv_rect is not None:
        _apply_box_uv(bm, scale=3.2, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=3.2, faces=faces)
    return faces


def _add_dome(bm, center, normal, radius, height, segs=24, rings_n=6, mat_idx=0, uv_rect=None):
    # Smooth hemispherical indicator dome / lens cap (>=24 segs)
    c = Vector(center)
    n = Vector(normal).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = ref.cross(n).normalized()
    v = n.cross(u).normalized()

    ring_verts = []
    for ri in range(rings_n):
        phi = (math.pi * 0.48) * (ri / float(rings_n))
        rr = radius * math.cos(phi)
        hh = height * math.sin(phi)
        rv = []
        for k in range(segs):
            a = 2.0 * math.pi * k / segs
            rv.append(bm.verts.new(c + (u * math.cos(a) + v * math.sin(a)) * rr + n * hh))
        ring_verts.append(rv)
    apex = bm.verts.new(c + n * height)

    faces = []
    for ri in range(rings_n - 1):
        rA, rB = ring_verts[ri], ring_verts[ri + 1]
        for k in range(segs):
            nk = (k + 1) % segs
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = mat_idx
            faces.append(f)
    top_r = ring_verts[-1]
    for k in range(segs):
        nk = (k + 1) % segs
        f = bm.faces.new((top_r[k], top_r[nk], apex))
        f.material_index = mat_idx
        faces.append(f)

    if uv_rect is not None:
        _apply_box_uv(bm, scale=3.0, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=3.0, faces=faces)
    return faces


def _add_beam_trapezoid(bm, p0, p1, w_in, w_out, depth, up_hint, mat_idx=0, uv_scale=1.6):
    # Heavy industrial Incom structural beam with chamfered trapezoidal cross-section
    # and recessed central fastener channel along its inward face!
    v0, v1 = Vector(p0), Vector(p1)
    t = (v1 - v0).normalized()
    u = Vector(up_hint)
    u = (u - t * u.dot(t))
    if u.length < 1e-5:
        u = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.9 else Vector((1.0, 0.0, 0.0))
        u = (u - t * u.dot(t))
    u.normalize()
    b = t.cross(u).normalized()

    # Chamfered industrial channel profile (12 points):
    # local b = across width, local u = depth (inward toward cockpit is -u, outward is +u)
    hi = w_in * 0.5
    ho = w_out * 0.5
    hd = depth * 0.5
    ch = min(w_in, depth) * 0.14
    groov_w = hi * 0.42
    groov_d = depth * 0.12

    prof = [
        (-hi + ch, -hd),
        (-groov_w, -hd),
        (-groov_w * 0.85, -hd + groov_d),
        (groov_w * 0.85, -hd + groov_d),
        (groov_w, -hd),
        (hi - ch, -hd),
        (hi, -hd + ch),
        (ho, hd - ch),
        (ho - ch, hd),
        (-ho + ch, hd),
        (-ho, hd - ch),
        (-hi, -hd + ch),
    ]

    r0 = [bm.verts.new(v0 + b * px + u * py) for px, py in prof]
    r1 = [bm.verts.new(v1 + b * px + u * py) for px, py in prof]
    faces = []
    n_p = len(prof)
    for j in range(n_p):
        nj = (j + 1) % n_p
        f = bm.faces.new((r0[j], r0[nj], r1[nj], r1[j]))
        f.material_index = mat_idx
        faces.append(f)
    f_a = bm.faces.new(list(reversed(r0)))
    f_b = bm.faces.new(r1)
    f_a.material_index = mat_idx
    f_b.material_index = mat_idx
    faces.extend([f_a, f_b])

    _apply_box_uv(bm, scale=uv_scale, faces=faces)
    return faces


def _eval_cubic_bezier(p0, p1, p2, p3, t):
    u = 1.0 - t
    return (u ** 3) * p0 + 3.0 * (u ** 2) * t * p1 + 3.0 * u * (t ** 2) * p2 + (t ** 3) * p3


def _eval_cubic_bezier_tan(p0, p1, p2, p3, t):
    u = 1.0 - t
    return 3.0 * (u ** 2) * (p1 - p0) + 6.0 * u * t * (p2 - p1) + 3.0 * (t ** 2) * (p3 - p2)


def _add_corrugated_hose(bm, p0, p1, p2, p3, r_base=0.011, r_amp=0.0020, ribs=22,
                         steps=54, segs=24, mat_idx=0, u_rect=(0.02, 0.56)):
    v0, v1, v2, v3 = Vector(p0), Vector(p1), Vector(p2), Vector(p3)
    rings = []
    uv_layer = bm.loops.layers.uv.verify()

    t0 = _eval_cubic_bezier_tan(v0, v1, v2, v3, 0.0).normalized()
    ref = Vector((0.0, 1.0, 0.0)) if abs(t0.y) < 0.9 else Vector((1.0, 0.0, 0.0))
    n_vec = (ref - t0 * ref.dot(t0)).normalized()

    for si in range(steps + 1):
        s = si / float(steps)
        c = _eval_cubic_bezier(v0, v1, v2, v3, s)
        t = _eval_cubic_bezier_tan(v0, v1, v2, v3, s).normalized()
        n_vec = (n_vec - t * n_vec.dot(t))
        if n_vec.length < 1e-6:
            n_vec = Vector((1.0, 0.0, 0.0))
        n_vec.normalize()
        b_vec = t.cross(n_vec).normalized()

        end_fade = min(1.0, min(s * 12.0, (1.0 - s) * 12.0))
        rad = r_base + r_amp * end_fade * math.sin(2.0 * math.pi * ribs * s)
        rv = []
        for k in range(segs):
            a = 2.0 * math.pi * k / segs
            pt = c + (n_vec * math.cos(a) + b_vec * math.sin(a)) * rad
            rv.append(bm.verts.new(pt))
        rings.append(rv)

    u0, u1 = u_rect
    du = u1 - u0
    faces = []
    for si in range(steps):
        rA, rB = rings[si], rings[si + 1]
        va = (si / float(steps)) * 2.5
        vb = ((si + 1) / float(steps)) * 2.5
        for k in range(segs):
            nk = (k + 1) % segs
            ua = u0 + (k / float(segs)) * du
            ub = u0 + ((k + 1) / float(segs)) * du
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = mat_idx
            for lp, uv in zip(f.loops, [(ua, va), (ub, va), (ub, vb), (ua, vb)]):
                lp[uv_layer].uv = uv
            faces.append(f)

    f_start = bm.faces.new(list(reversed(rings[0])))
    f_end = bm.faces.new(rings[-1])
    f_start.material_index = mat_idx
    f_end.material_index = mat_idx
    faces.extend([f_start, f_end])

    # Add machined metallic coupler collars at both ends!
    for end_pt, end_tan in [(v0, _eval_cubic_bezier_tan(v0, v1, v2, v3, 0.0).normalized()),
                            (v3, -_eval_cubic_bezier_tan(v0, v1, v2, v3, 1.0).normalized())]:
        _add_cylinder(
            bm, end_pt - end_tan * 0.004, end_pt + end_tan * 0.016,
            r_base * 1.32, r_base * 1.24, segs=24, bevel_caps=0.002,
            mat_idx=mat_idx, uv_rect=(0.64, 0.96, 0.0, 1.0),
        )
    return faces


def _make_panel_frame(center, yaw_deg=0.0, pitch_deg=0.0):
    # Returns orthonormal (origin, right, up, fwd) where:
    # -fwd points toward pilot (-Y when yaw=0, pitch=0)
    # pitch_deg > 0 tilts top of console BACK (+Y) so screen faces slightly UP toward pilot eyes!
    # yaw_deg > 0 turns left console inward so screen faces slightly RIGHT (+X) toward pilot!
    # yaw_deg < 0 turns right console inward so screen faces slightly LEFT (-X) toward pilot!
    r_yaw = Matrix.Rotation(math.radians(-yaw_deg), 3, "Z")
    right = (r_yaw @ Vector((1.0, 0.0, 0.0))).normalized()
    fwd0 = (r_yaw @ Vector((0.0, 1.0, 0.0))).normalized()
    r_pitch = Matrix.Rotation(math.radians(-pitch_deg), 3, right)
    fwd = (r_pitch @ fwd0).normalized()
    up = right.cross(fwd).normalized()
    # Ensure up.z > 0 and right x up = -fwd (toward pilot!)
    if up.z < 0:
        up = -up
    return Vector(center), right, up, fwd


def _add_bolted_recessed_bezel(bm, origin, right, up, fwd, lc_x, lc_y, lc_z, w, h,
                               frame_t=0.014, depth=0.018, mat_idx=0, bolt_mat_idx=None,
                               chamfer_corners=False):
    # Builds a 4-sided recessed beveled bezel frame around a screen aperture
    # with optional 45-degree clipped corner gussets (Ref 6/7 center MFD!) and hex bolts!
    hw, hh = w * 0.5, h * 0.5
    # Top & bottom horizontal bars
    _add_bevel_box_frame(
        bm, origin, right, up, fwd,
        (lc_x, lc_y, lc_z + hh + frame_t * 0.5), (w + frame_t * 2.0, depth, frame_t),
        bevel_w=0.0028, bevel_segs=1, mat_idx=mat_idx,
    )
    _add_bevel_box_frame(
        bm, origin, right, up, fwd,
        (lc_x, lc_y, lc_z - hh - frame_t * 0.5), (w + frame_t * 2.0, depth, frame_t),
        bevel_w=0.0028, bevel_segs=1, mat_idx=mat_idx,
    )
    # Left & right vertical bars
    _add_bevel_box_frame(
        bm, origin, right, up, fwd,
        (lc_x - hw - frame_t * 0.5, lc_y, lc_z), (frame_t, depth, h + frame_t * 0.4),
        bevel_w=0.0028, bevel_segs=1, mat_idx=mat_idx,
    )
    _add_bevel_box_frame(
        bm, origin, right, up, fwd,
        (lc_x + hw + frame_t * 0.5, lc_y, lc_z), (frame_t, depth, h + frame_t * 0.4),
        bevel_w=0.0028, bevel_segs=1, mat_idx=mat_idx,
    )

    if chamfer_corners:
        # 45-degree clipped industrial corner gussets inside the MFD aperture (Ref 6 & Ref 7!)
        cw = min(w, h) * 0.135
        for sx in (-1.0, 1.0):
            for sz in (-1.0, 1.0):
                cc = origin + right * (lc_x + sx * (hw - cw * 0.28)) + fwd * (lc_y - depth * 0.12) + up * (lc_z + sz * (hh - cw * 0.28))
                ang = math.radians(45.0 * sx * sz)
                r_diag = (right * math.cos(ang) + up * math.sin(ang)).normalized()
                u_diag = (-right * math.sin(ang) + up * math.cos(ang)).normalized()
                _add_bevel_box_frame(
                    bm, cc, r_diag, u_diag, fwd,
                    (0.0, 0.0, 0.0), (cw * 1.15, depth * 0.85, cw * 0.52),
                    bevel_w=0.0025, bevel_segs=1, mat_idx=mat_idx,
                )

    if bolt_mat_idx is not None:
        # 4 prominent recessed hex bolts at outer corners
        for sx in (-1.0, 1.0):
            for sz in (-1.0, 1.0):
                bp = (origin + right * (lc_x + sx * (hw + frame_t * 0.52))
                      + fwd * (lc_y - depth * 0.50)
                      + up * (lc_z + sz * (hh + frame_t * 0.52)))
                _add_cylinder(
                    bm, bp, bp - fwd * 0.0045, 0.0042, 0.0036, segs=24, bevel_caps=0.0,
                    mat_idx=bolt_mat_idx, uv_rect=(0.64, 0.96, 0.0, 1.0),
                )


# ==============================================================================
# 4. HEAVY ANGULAR INCOM CANOPY FRAMING (Uwing_Frame_Structure)
# ==============================================================================

def _build_frame_structure(mats):
    bm = bmesh.new()
    # Materials: [0]=incom (light weathered olive-grey), [1]=gunmetal (dark steel gussets/brackets),
    #            [2]=conduit (machined bolt heads u>0.64)

    # Key structural 3D vertices of the wide twin-seat UT-60D U-Wing frame
    # Pilot sits at X=0.0, Y=0.095, Z=0.012 (left-seat pilot position!)
    # Every vertex stays STRICTLY outside the +-14 deg H x [-5..+24 deg] V clear window!
    p_fl_bot = Vector((-0.44, 1.50, -0.172))  # front-left lower windshield corner (aligned flush with nose & sill!)
    p_fl_top = Vector((-0.45, 0.44,  0.425))  # upper-left roof header corner (H=-52.5, V=+50.1)

    # Single clean starboard A-pillar matching Ref 7's wide open starboard combat sky!
    p_fr_bot = Vector(( 0.64, 1.50, -0.172))  # front-right lower windshield corner (H=+24.5, V=-7.5)
    p_fr_top = Vector(( 0.84, 0.44,  0.425))  # upper-right roof header corner

    p_rl_bot = Vector((-0.54, -0.76, -0.195)) # rear-left window sill termination (open port window!)
    p_rl_top = Vector((-0.52, -0.76,  0.435)) # rear-left roof rail termination
    p_rr_bot = Vector(( 0.84, -0.76, -0.175)) # rear-right window sill termination
    p_rr_top = Vector(( 0.84, -0.76,  0.435)) # rear-right roof rail termination

    # 1. HEAVY LEFT DIAGONAL A-PILLAR BEAM (iconic thick weathered grey strut in Ref 6 & Ref 7!)
    _add_beam_trapezoid(
        bm, p_fl_bot, p_fl_top, w_in=0.096, w_out=0.128, depth=0.112,
        up_hint=Vector((-0.65, 0.25, 0.72)), mat_idx=0, uv_scale=1.5,
    )
    # Dark inner rubber seal flange & recessed rib trim along the left A-pillar inner edge
    _add_beam_trapezoid(
        bm, p_fl_bot + Vector((0.038, -0.02, -0.008)), p_fl_top + Vector((0.038, 0.01, -0.018)),
        w_in=0.022, w_out=0.026, depth=0.034,
        up_hint=Vector((-0.65, 0.25, 0.72)), mat_idx=1, uv_scale=2.2,
    )
    # Structural riveted bolt-plate gussets & bracket bosses spaced along the left A-pillar (Ref 7!)
    for t_g in (0.18, 0.44, 0.68, 0.88):
        gp = p_fl_bot.lerp(p_fl_top, t_g)
        _add_bevel_box(
            bm, center=gp + Vector((0.028, -0.015, -0.020)), size=(0.068, 0.072, 0.026),
            rot_euler=(math.radians(-28.0), math.radians(-14.0), 0.0),
            bevel_w=0.004, bevel_segs=1, mat_idx=1,
        )
        for dy_b in (-0.018, 0.018):
            bp = gp + Vector((0.046, -0.018 + dy_b, -0.028))
            _add_cylinder(
                bm, bp, bp + Vector((0.010, -0.005, -0.004)), 0.0052, 0.0046,
                segs=24, bevel_caps=0.0, mat_idx=2, uv_rect=(0.64, 0.96, 0.0, 1.0),
            )

    # 2. CLEAN SINGLE STARBOARD DIAGONAL A-PILLAR & LOW SILL RAIL (exact Ref 7 right side!)
    _add_beam_trapezoid(
        bm, p_fr_bot, p_fr_top, w_in=0.092, w_out=0.122, depth=0.106,
        up_hint=Vector((0.68, 0.22, 0.70)), mat_idx=0, uv_scale=1.5,
    )
    _add_beam_trapezoid(
        bm, p_fr_bot + Vector((-0.036, -0.018, -0.008)), p_fr_top + Vector((-0.036, 0.01, -0.018)),
        w_in=0.022, w_out=0.026, depth=0.032,
        up_hint=Vector((0.68, 0.22, 0.70)), mat_idx=1, uv_scale=2.2,
    )
    # Starboard lower side sill rail sweeping cleanly from front-right corner back along right side!
    p_sr_mid = Vector((0.83, 0.36, -0.175))
    _add_beam_trapezoid(
        bm, p_fr_bot, p_sr_mid, w_in=0.068, w_out=0.088, depth=0.072,
        up_hint=Vector((0.85, 0.0, 0.52)), mat_idx=0, uv_scale=1.5,
    )
    _add_beam_trapezoid(
        bm, p_sr_mid, p_rr_bot, w_in=0.068, w_out=0.088, depth=0.072,
        up_hint=Vector((0.90, 0.0, 0.42)), mat_idx=0, uv_scale=1.5,
    )

    # 3. OVERHEAD HEADER RAIL & LONGITUDINAL ROOF RAILS
    _add_beam_trapezoid(
        bm, p_fl_top, p_fr_top, w_in=0.094, w_out=0.120, depth=0.092,
        up_hint=Vector((0.0, 0.32, 0.94)), mat_idx=0, uv_scale=1.5,
    )
    for c_pt, sx in [(p_fl_top, -1.0), (p_fr_top, 1.0)]:
        _add_bevel_box(
            bm, center=c_pt + Vector((-sx * 0.055, 0.02, -0.032)), size=(0.11, 0.10, 0.065),
            rot_euler=(0.0, math.radians(sx * 18.0), 0.0), bevel_w=0.008, bevel_segs=1, mat_idx=1,
        )
    _add_beam_trapezoid(
        bm, p_fl_top, p_rl_top, w_in=0.088, w_out=0.108, depth=0.086,
        up_hint=Vector((-0.55, 0.0, 0.84)), mat_idx=0, uv_scale=1.6,
    )
    _add_beam_trapezoid(
        bm, p_fr_top, p_rr_top, w_in=0.088, w_out=0.108, depth=0.086,
        up_hint=Vector((0.55, 0.0, 0.84)), mat_idx=0, uv_scale=1.6,
    )
    _add_beam_trapezoid(
        bm, Vector((0.18, 0.44, 0.445)), Vector((0.18, -0.76, 0.455)),
        w_in=0.11, w_out=0.14, depth=0.072, up_hint=Vector((0.0, 0.0, 1.0)), mat_idx=1, uv_scale=1.8,
    )
    for y_rib in (0.12, -0.22, -0.56):
        _add_beam_trapezoid(
            bm, Vector((-0.50, y_rib, 0.435)), Vector((0.83, y_rib, 0.435)),
            w_in=0.062, w_out=0.076, depth=0.058, up_hint=Vector((0.0, 0.0, 1.0)), mat_idx=0, uv_scale=1.8,
        )

    # 4. PORT LOWER SILL RAIL + REAR SIDE B-PILLARS (flush with sloped left sill so port window opens cleanly!)
    p_pl_mid = Vector((-0.51, 0.36, -0.195))
    _add_beam_trapezoid(
        bm, p_fl_bot, p_pl_mid, w_in=0.064, w_out=0.084, depth=0.068,
        up_hint=Vector((-0.85, 0.0, 0.52)), mat_idx=0, uv_scale=1.5,
    )
    _add_beam_trapezoid(
        bm, p_pl_mid, p_rl_bot, w_in=0.064, w_out=0.084, depth=0.068,
        up_hint=Vector((-0.90, 0.0, 0.42)), mat_idx=0, uv_scale=1.5,
    )
    _add_beam_trapezoid(
        bm, Vector((-0.52, -0.18, -0.195)), Vector((-0.49, -0.18, 0.430)),
        w_in=0.082, w_out=0.104, depth=0.090, up_hint=Vector((-1.0, 0.0, 0.0)), mat_idx=0, uv_scale=1.6,
    )
    _add_beam_trapezoid(
        bm, Vector((0.83, -0.18, -0.175)), Vector((0.83, -0.18, 0.430)),
        w_in=0.082, w_out=0.104, depth=0.090, up_hint=Vector((1.0, 0.0, 0.0)), mat_idx=0, uv_scale=1.6,
    )

    # 5. LOWER FRONT CROSSBAR & VENTRAL CHIN-VIEWPORT STRUCTURAL FRAMING (Ref 6!)
    _add_beam_trapezoid(
        bm, p_fl_bot + Vector((0.0, 0.0, -0.024)), p_fr_bot + Vector((0.0, 0.0, -0.024)),
        w_in=0.072, w_out=0.094, depth=0.082, up_hint=Vector((0.0, 0.65, -0.75)), mat_idx=1, uv_scale=1.8,
    )
    for sx in (-1.0, 1.0):
        kx = -0.06 if sx < 0 else 0.06
        _add_beam_trapezoid(
            bm, Vector((sx * 0.26, 0.46, -0.46)), Vector((sx * 0.24, 1.46, -0.48)),
            w_in=0.056, w_out=0.072, depth=0.064, up_hint=Vector((0.0, 0.0, -1.0)), mat_idx=0, uv_scale=1.8,
        )
        _add_beam_trapezoid(
            bm, Vector((kx, 0.48, -0.49)), Vector((kx, 1.44, -0.49)),
            w_in=0.032, w_out=0.044, depth=0.046, up_hint=Vector((0.0, 0.0, -1.0)), mat_idx=1, uv_scale=2.2,
        )
        _add_beam_trapezoid(
            bm, Vector((sx * 0.24, 1.46, -0.48)), Vector((sx * 0.38 if sx < 0 else 0.56, 1.50, -0.17)),
            w_in=0.054, w_out=0.070, depth=0.058, up_hint=Vector((sx * 0.5, 0.7, 0.3)), mat_idx=0, uv_scale=1.8,
        )
    for y_cb in (0.50, 0.96, 1.44):
        _add_beam_trapezoid(
            bm, Vector((-0.34, y_cb, -0.49)), Vector((0.36, y_cb, -0.49)),
            w_in=0.046, w_out=0.058, depth=0.052, up_hint=Vector((0.0, 0.0, -1.0)), mat_idx=1, uv_scale=2.0,
        )

    return _new_obj(
        "Uwing_Frame_Structure", bm,
        [mats["incom"], mats["gunmetal"], mats["conduit"]],
        smooth=True, auto_box_uv=False,
    )


# ==============================================================================
# 5. CENTER BOXY INDUSTRIAL CONSOLE STACK (Uwing_Center_Console)
# ==============================================================================

def _build_center_console(mats):
    bm = bmesh.new()
    # Materials: [0]=gunmetal, [1]=incom (light grey flange plates/accents),
    #            [2]=conduit (machined silver knobs/bolts u>0.64), [3]=accents (green/red/amber domes)
    hud_specs = {}

    # Center console frame: X=0.0, Y=0.72, Z=-0.226, pitched 10 deg back so face aims straight at pilot!
    # Top edge of visor sits at Z ~ -0.086 -> V = -8.8 deg (shows exterior white/red U-Wing nose cleanly above!)
    org, rt, up, fw = _make_panel_frame((0.0, 0.72, -0.226), yaw_deg=0.0, pitch_deg=10.0)

    # 1. MAIN HEAVY BEVELED GUNMETAL CHASSIS BLOCK
    _add_bevel_box_frame(
        bm, org, rt, up, fw, (0.0, 0.072, 0.0), (0.312, 0.148, 0.256),
        bevel_w=0.008, bevel_segs=1, mat_idx=0,
    )
    # Stepped front faceplate armor surround (front surface at local y = 0.006 - 0.010 = -0.004!)
    _add_bevel_box_frame(
        bm, org, rt, up, fw, (0.0, 0.006, -0.006), (0.304, 0.020, 0.244),
        bevel_w=0.005, bevel_segs=1, mat_idx=0,
    )
    # Side bolted flange armor plates on left & right cheeks of main console
    for sx in (-1.0, 1.0):
        _add_bevel_box_frame(
            bm, org, rt, up, fw, (sx * 0.158, 0.056, -0.005), (0.014, 0.126, 0.228),
            bevel_w=0.004, bevel_segs=1, mat_idx=1,
        )

    # 2. OVERHANGING STEPPED SUN-VISOR BROW & UPPER RED LED BAR HOUSING (Ref 6 & Ref 7!)
    _add_bevel_box_frame(
        bm, org, rt, up, fw, (0.0, 0.010, 0.132), (0.336, 0.168, 0.018),
        bevel_w=0.004, bevel_segs=1, mat_idx=0,
    )
    _add_bevel_box_frame(
        bm, org, rt, up, fw, (0.0, -0.018, 0.122), (0.326, 0.072, 0.012),
        bevel_w=0.003, bevel_segs=1, mat_idx=0,
    )
    _add_bevel_box_frame(
        bm, org, rt, up, fw, (0.0, 0.010, 0.104), (0.300, 0.024, 0.028),
        bevel_w=0.003, bevel_segs=1, mat_idx=0,
    )
    _add_bevel_box_frame(
        bm, org, rt, up, fw, (0.0, -0.010, 0.088), (0.314, 0.024, 0.011),
        bevel_w=0.0025, bevel_segs=1, mat_idx=0,
    )
    _add_bolted_recessed_bezel(
        bm, org, rt, up, fw, lc_x=-0.010, lc_y=-0.009, lc_z=0.104,
        w=0.132, h=0.017, frame_t=0.005, depth=0.010, mat_idx=0,
    )
    # Cleanly in front of trough backing (-0.002) and recessed inside bezel lip (-0.014)!
    hud_specs["S_RED_LED_BAR"] = (
        org + rt * (-0.010) + fw * (-0.010) + up * 0.104, rt, up, 0.130, 0.016
    )

    # Physical glossy dark ruby-red indicator dome on RIGHT side of upper red LED trough (Ref 7!)
    dome_pos = org + rt * 0.108 + fw * (-0.008) + up * 0.104
    _add_ring_bezel(bm, dome_pos, -fw, 0.0065, 0.0105, 0.007, segs=24, mat_idx=0)
    _add_dome(bm, dome_pos - fw * 0.001, -fw, 0.0064, 0.0055, segs=24, rings_n=4,
              mat_idx=3, uv_rect=(0.28, 0.48, 0.1, 0.9))
    for lx_s in (-0.116, -0.094):
        sp = org + rt * lx_s + fw * (-0.008) + up * 0.104
        _add_cylinder(bm, sp, sp - fw * 0.004, 0.0045, 0.0038, segs=24, bevel_caps=0.0,
                      mat_idx=2, uv_rect=(0.64, 0.96, 0.0, 1.0))

    # 3. 3 BACKLIT ABILITY / ORDNANCE ICON + COUNTER TILES STRIP (Ref 6 & Ref 7!)
    _add_bolted_recessed_bezel(
        bm, org, rt, up, fw, lc_x=0.0, lc_y=-0.009, lc_z=0.062,
        w=0.228, h=0.036, frame_t=0.007, depth=0.012, mat_idx=0, bolt_mat_idx=2,
    )
    for div_x in (-0.038, 0.038):
        _add_bevel_box_frame(
            bm, org, rt, up, fw, (div_x, -0.011, 0.062), (0.005, 0.009, 0.038),
            bevel_w=0.0012, bevel_segs=1, mat_idx=0,
        )
    hud_specs["S_ABILITIES"] = (
        org + fw * (-0.0095) + up * 0.062, rt, up, 0.224, 0.034
    )

    # 4. LARGE RECESSED EMERALD-GREEN DUAL-RING TACTICAL MFD (Ref 6 & Ref 7!)
    # Bezel sits at lc_y = -0.015 (front lip at -0.026, back at -0.004);
    # MFD screen quad sits cleanly at lc_y = -0.011 (7mm IN FRONT of faceplate -0.004, 15mm recessed inside lip!)
    _add_bolted_recessed_bezel(
        bm, org, rt, up, fw, lc_x=0.0, lc_y=-0.015, lc_z=-0.034,
        w=0.232, h=0.146, frame_t=0.016, depth=0.022, mat_idx=0, bolt_mat_idx=2,
        chamfer_corners=True,
    )
    for sx in (-1.0, 1.0):
        _add_bevel_box_frame(
            bm, org, rt, up, fw, (sx * 0.132, -0.017, -0.034), (0.014, 0.016, 0.124),
            bevel_w=0.0025, bevel_segs=1, mat_idx=1,
        )
    hud_specs["S_MAIN_MFD"] = (
        org + fw * (-0.011) + up * (-0.034), rt, up, 0.230, 0.144
    )

    # 5. LOWER STEPPED RIBBED MOUNTING CHIN & YOKE PEDESTAL BRACKET (Ref 6!)
    _add_bevel_box_frame(
        bm, org, rt, up, fw, (0.0, -0.004, -0.128), (0.316, 0.044, 0.020),
        bevel_w=0.004, bevel_segs=1, mat_idx=0,
    )
    _add_bevel_box_frame(
        bm, org, rt, up, fw, (0.0, 0.024, -0.150), (0.286, 0.072, 0.024),
        bevel_w=0.005, bevel_segs=1, mat_idx=1,
    )
    for sx in (-1.0, 1.0):
        p_top_s = org + rt * (sx * 0.105) + fw * 0.04 + up * (-0.155)
        p_bot_s = Vector((sx * 0.125, 0.84, -0.485))
        _add_beam_trapezoid(
            bm, p_top_s, p_bot_s, w_in=0.032, w_out=0.042, depth=0.038,
            up_hint=Vector((0.0, -1.0, 0.0)), mat_idx=0, uv_scale=2.2,
        )
    _add_bevel_box(
        bm, center=(0.0, 0.78, -0.44), size=(0.145, 0.145, 0.135),
        rot_euler=(math.radians(8.0), 0.0, 0.0), bevel_w=0.008, bevel_segs=1, mat_idx=0,
    )

    # 6. ATTACHED LEFT-SIDE VERTICAL MULTICOLOR LED COLUMN MODULE (Ref 6 & Ref 7!)
    l_org, l_rt, l_up, l_fw = _make_panel_frame(
        org + rt * (-0.180) + fw * (-0.012) + up * (-0.046),
        yaw_deg=6.0, pitch_deg=10.0,
    )
    _add_bevel_box_frame(
        bm, l_org, l_rt, l_up, l_fw, (0.0, 0.020, 0.0), (0.046, 0.040, 0.154),
        bevel_w=0.004, bevel_segs=1, mat_idx=1,
    )
    _add_bolted_recessed_bezel(
        bm, l_org, l_rt, l_up, l_fw, lc_x=0.0, lc_y=-0.004, lc_z=0.016,
        w=0.034, h=0.104, frame_t=0.005, depth=0.009, mat_idx=0,
    )
    hud_specs["S_LEFT_LEDS"] = (
        l_org + l_fw * (-0.005) + l_up * 0.016, l_rt, l_up, 0.033, 0.102
    )
    for rx_d in (-0.013, 0.0, 0.013):
        dp = l_org + l_rt * rx_d + l_fw * (-0.004) + l_up * (-0.056)
        _add_cylinder(
            bm, dp + l_fw * 0.002, dp - l_fw * 0.007, 0.0052, 0.0044,
            segs=24, bevel_caps=0.0, mat_idx=2, uv_rect=(0.64, 0.96, 0.0, 1.0),
        )
        _add_cylinder(
            bm, dp - l_fw * 0.006, dp - l_fw * 0.0085, 0.0026, 0.0022,
            segs=24, bevel_caps=0.0, mat_idx=0,
        )

    # 7. ATTACHED RIGHT-SIDE CIRCULAR GREEN STATUS GAUGE + 3 PUSH-BUTTONS MODULE (Ref 6 & Ref 7!)
    r_org, r_rt, r_up, r_fw = _make_panel_frame(
        org + rt * (0.206) + fw * (-0.002) + up * (0.022),
        yaw_deg=-7.0, pitch_deg=10.0,
    )
    _add_bevel_box_frame(
        bm, r_org, r_rt, r_up, r_fw, (0.0, 0.024, 0.0), (0.114, 0.048, 0.098),
        bevel_w=0.0045, bevel_segs=1, mat_idx=0,
    )
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            bp = r_org + r_rt * (sx * 0.049) + r_fw * (-0.002) + r_up * (sz * 0.041)
            _add_cylinder(
                bm, bp, bp - r_fw * 0.004, 0.0036, 0.0030, segs=24, bevel_caps=0.0,
                mat_idx=2, uv_rect=(0.64, 0.96, 0.0, 1.0),
            )
    g_center = r_org + r_rt * (-0.014) + r_fw * (-0.003) + r_up * 0.0
    _add_ring_bezel(bm, g_center - r_fw * 0.005, -r_fw, 0.0345, 0.0435, 0.014, segs=32, mat_idx=0)
    _add_ring_bezel(bm, g_center - r_fw * 0.009, -r_fw, 0.0335, 0.0375, 0.006, segs=32, mat_idx=1)
    hud_specs["S_RIGHT_GAUGE"] = (
        g_center - r_fw * 0.004, r_rt, r_up, 0.0345, None
    )

    btn_defs = [
        ( 0.028, (0.54, 0.72, 0.1, 0.9), 0.0082, 0.0060),
        ( 0.000, (0.04, 0.22, 0.1, 0.9), 0.0088, 0.0072),
        (-0.028, (0.28, 0.48, 0.1, 0.9), 0.0082, 0.0068),
    ]
    for bz, b_uv, br, bh in btn_defs:
        bp = r_org + r_rt * 0.040 + r_fw * (-0.003) + r_up * bz
        _add_ring_bezel(bm, bp - r_fw * 0.003, -r_fw, br * 0.92, br * 1.38, 0.008, segs=24, mat_idx=0)
        _add_dome(bm, bp - r_fw * 0.004, -r_fw, br, bh, segs=24, rings_n=4, mat_idx=3, uv_rect=b_uv)

    obj = _new_obj(
        "Uwing_Center_Console", bm,
        [mats["gunmetal"], mats["incom"], mats["conduit"], mats["accents"]],
        smooth=True, auto_box_uv=False,
    )
    return obj, hud_specs


# ==============================================================================
# 6. UPPER-LEFT CANTILEVERED RADAR & SPEED MONITOR (Uwing_Radar_Unit)
# ==============================================================================

def _build_radar_unit(mats):
    bm = bmesh.new()
    # Materials: [0]=gunmetal, [1]=incom, [2]=conduit
    hud_specs = {}

    # Positioned strictly outside -14 deg H (right bezel edge at H ~ -16.2 deg!)
    # Matches Ref 6 & Ref 7 cantilevered radar + vertical speed bar above the left sill!
    org, rt, up, fw = _make_panel_frame((-0.305, 0.76, -0.048), yaw_deg=15.0, pitch_deg=6.0)

    # Main boxy weathered gunmetal Incom housing
    _add_bevel_box_frame(
        bm, org, rt, up, fw, (0.0, 0.032, 0.0), (0.214, 0.056, 0.142),
        bevel_w=0.0055, bevel_segs=1, mat_idx=0,
    )
    # Front riveted perimeter bezel faceplate
    _add_bevel_box_frame(
        bm, org, rt, up, fw, (0.0, 0.002, 0.0), (0.208, 0.012, 0.136),
        bevel_w=0.0035, bevel_segs=1, mat_idx=1,
    )
    # Heavy overhanging top sun-visor clamp & stepped bracket rail across top edge (Ref 6 & Ref 7!)
    _add_bevel_box_frame(
        bm, org, rt, up, fw, (0.0, 0.012, 0.077), (0.226, 0.092, 0.016),
        bevel_w=0.004, bevel_segs=1, mat_idx=0,
    )
    _add_bevel_box_frame(
        bm, org, rt, up, fw, (-0.015, -0.008, 0.088), (0.168, 0.042, 0.012),
        bevel_w=0.003, bevel_segs=1, mat_idx=0,
    )
    # Prominent 4 corner bolt-bosses on front bezel (classic Squadrons detail!)
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            bp = org + rt * (sx * 0.096) + fw * (-0.005) + up * (sz * 0.059)
            _add_cylinder(
                bm, bp, bp - fw * 0.005, 0.0048, 0.0040, segs=24, bevel_caps=0.0,
                mat_idx=2, uv_rect=(0.64, 0.96, 0.0, 1.0),
            )

    # Left vertical speed/throttle bar recessed aperture (S_SPEED_BAR)
    _add_bolted_recessed_bezel(
        bm, org, rt, up, fw, lc_x=-0.068, lc_y=-0.007, lc_z=-0.002,
        w=0.042, h=0.106, frame_t=0.007, depth=0.012, mat_idx=0,
    )
    hud_specs["S_SPEED_BAR"] = (
        org + rt * (-0.068) + fw * (-0.0065) + up * (-0.002), rt, up, 0.041, 0.104
    )

    # Right square circular tactical radar crosshair scope recessed aperture (S_RADAR)
    _add_bolted_recessed_bezel(
        bm, org, rt, up, fw, lc_x=0.032, lc_y=-0.007, lc_z=-0.002,
        w=0.114, h=0.108, frame_t=0.008, depth=0.014, mat_idx=0,
    )
    hud_specs["S_RADAR"] = (
        org + rt * 0.032 + fw * (-0.0065) + up * (-0.002), rt, up, 0.112, 0.106
    )

    # Sturdy articulated swivel mounting pedestal arm down into the left sill!
    p_arm_top = org + rt * (-0.035) + fw * 0.040 + up * (-0.066)
    p_arm_mid = Vector((-0.365, 0.80, -0.155))
    p_arm_bot = Vector((-0.415, 0.78, -0.220))
    _add_cylinder(bm, p_arm_top, p_arm_mid, 0.020, 0.018, segs=24, bevel_caps=0.002, mat_idx=0)
    _add_cylinder(bm, p_arm_mid, p_arm_bot, 0.022, 0.026, segs=24, bevel_caps=0.002, mat_idx=0)
    _add_cylinder(
        bm, p_arm_mid + Vector((-0.026, 0.0, 0.0)), p_arm_mid + Vector((0.026, 0.0, 0.0)),
        0.022, 0.022, segs=24, bevel_caps=0.002, mat_idx=2, uv_rect=(0.64, 0.96, 0.0, 1.0),
    )
    _add_corrugated_hose(
        bm,
        org + rt * (-0.072) + fw * 0.038 + up * (-0.066),
        Vector((-0.41, 0.80, -0.145)),
        Vector((-0.43, 0.76, -0.195)),
        Vector((-0.42, 0.72, -0.225)),
        r_base=0.0095, r_amp=0.0018, ribs=10, steps=16, segs=24, mat_idx=2,
    )

    obj = _new_obj(
        "Uwing_Radar_Unit", bm,
        [mats["gunmetal"], mats["incom"], mats["conduit"]],
        smooth=True, auto_box_uv=False,
    )
    return obj, hud_specs


# ==============================================================================
# 7. RIGHT MULTI-TIERED TACTICAL CONSOLE & BRAIDED CONDUIT HOSES (Uwing_Right_Console)
# ==============================================================================

def _build_right_console(mats):
    bm = bmesh.new()
    # Materials: [0]=gunmetal, [1]=incom, [2]=conduit
    hud_specs = {}

    # Positioned outside +18 deg H (starts cleanly at X ~ +0.34, angled 28 deg toward pilot!)
    # Matches Ref 6 & Ref 7 two-tier right tactical console + braided hose bundle!

    # 1. REAR/UPPER ELEVATED TELEMETRY MONITOR TIER (S_RIGHT_TOP)
    u_org, u_rt, u_up, u_fw = _make_panel_frame((0.465, 0.74, -0.055), yaw_deg=-26.0, pitch_deg=6.0)
    _add_bevel_box_frame(
        bm, u_org, u_rt, u_up, u_fw, (0.0, 0.038, 0.0), (0.168, 0.076, 0.106),
        bevel_w=0.005, bevel_segs=2, mat_idx=0,
    )
    # Overhanging visor brow on upper tier
    _add_bevel_box_frame(
        bm, u_org, u_rt, u_up, u_fw, (0.0, 0.008, 0.058), (0.180, 0.098, 0.015),
        bevel_w=0.0035, bevel_segs=2, mat_idx=0,
    )
    _add_bolted_recessed_bezel(
        bm, u_org, u_rt, u_up, u_fw, lc_x=0.0, lc_y=-0.004, lc_z=0.004,
        w=0.132, h=0.058, frame_t=0.008, depth=0.012, mat_idx=1, bolt_mat_idx=2,
    )
    hud_specs["S_RIGHT_TOP"] = (
        u_org + u_fw * (-0.004) + u_up * 0.004, u_rt, u_up, 0.130, 0.056
    )

    # 2. FRONT LOWER MAIN ANGLED TACTICAL GRID CONSOLE (S_RIGHT_MAIN + S_RIGHT_RED_STRIP + S_RIGHT_LEDS)
    # Main box front face sits at lc_y = 0.060 - 0.060 = 0.000 -> S_RIGHT_MAIN sits cleanly at -0.008!
    m_org, m_rt, m_up, m_fw = _make_panel_frame((0.455, 0.635, -0.222), yaw_deg=-28.0, pitch_deg=9.0)
    _add_bevel_box_frame(
        bm, m_org, m_rt, m_up, m_fw, (0.0, 0.060, 0.0), (0.242, 0.120, 0.214),
        bevel_w=0.007, bevel_segs=1, mat_idx=0,
    )
    # Heavy overhanging visor shelf with recessed 6-segment red indicator strip (Ref 7!)
    _add_bevel_box_frame(
        bm, m_org, m_rt, m_up, m_fw, (0.0, 0.008, 0.112), (0.258, 0.146, 0.018),
        bevel_w=0.004, bevel_segs=1, mat_idx=0,
    )
    _add_bolted_recessed_bezel(
        bm, m_org, m_rt, m_up, m_fw, lc_x=0.022, lc_y=-0.008, lc_z=0.088,
        w=0.094, h=0.016, frame_t=0.005, depth=0.010, mat_idx=0,
    )
    hud_specs["S_RIGHT_RED_STRIP"] = (
        m_org + m_rt * 0.022 + m_fw * (-0.009) + m_up * 0.088, m_rt, m_up, 0.092, 0.015
    )

    # Main angled amber/olive tactical grid monitor screen (cleanly in front of y=0.000, recessed inside bezel!)
    _add_bolted_recessed_bezel(
        bm, m_org, m_rt, m_up, m_fw, lc_x=0.024, lc_y=-0.011, lc_z=-0.016,
        w=0.166, h=0.118, frame_t=0.012, depth=0.018, mat_idx=0, bolt_mat_idx=2,
        chamfer_corners=True,
    )
    hud_specs["S_RIGHT_MAIN"] = (
        m_org + m_rt * 0.024 + m_fw * (-0.008) + m_up * (-0.016), m_rt, m_up, 0.164, 0.116
    )

    # Attached vertical multicolor LED column module on LEFT flank of right console (Ref 6 & Ref 7!)
    rl_org = m_org + m_rt * (-0.116) + m_fw * (-0.014) + m_up * (-0.018)
    _add_bevel_box_frame(
        bm, rl_org, m_rt, m_up, m_fw, (0.0, 0.019, 0.0), (0.044, 0.036, 0.144),
        bevel_w=0.004, bevel_segs=1, mat_idx=1,
    )
    _add_bolted_recessed_bezel(
        bm, rl_org, m_rt, m_up, m_fw, lc_x=0.0, lc_y=-0.004, lc_z=0.008,
        w=0.032, h=0.104, frame_t=0.005, depth=0.008, mat_idx=0,
    )
    hud_specs["S_RIGHT_LEDS"] = (
        rl_org + m_fw * (-0.005) + m_up * 0.008, m_rt, m_up, 0.031, 0.102
    )

    # Heavy industrial mounting pedestal & cantilevered cross-brace anchoring right console to starboard wall
    _add_beam_trapezoid(
        bm, Vector((0.46, 0.68, -0.32)), Vector((0.76, 0.56, -0.34)),
        w_in=0.068, w_out=0.082, depth=0.056, up_hint=Vector((0.0, 0.0, 1.0)), mat_idx=0, uv_scale=1.8,
    )
    _add_beam_trapezoid(
        bm, Vector((0.44, 0.66, -0.31)), Vector((0.46, 0.72, -0.48)),
        w_in=0.054, w_out=0.068, depth=0.052, up_hint=Vector((0.0, -1.0, 0.0)), mat_idx=1, uv_scale=1.8,
    )

    # 3. 5 THICK RIBBED BLACK BRAIDED CONDUIT HOSES LOOPING BETWEEN CENTER & RIGHT CONSOLES (Ref 6 & Ref 7!)
    hose_paths = [
        ((0.155, 0.78, -0.125), (0.245, 0.80, -0.088), (0.315, 0.77, -0.095), (0.375, 0.72, -0.132), 0.0125),
        ((0.160, 0.80, -0.150), (0.250, 0.83, -0.112), (0.320, 0.79, -0.122), (0.382, 0.74, -0.168), 0.0105),
        ((0.158, 0.76, -0.185), (0.255, 0.78, -0.172), (0.315, 0.74, -0.190), (0.370, 0.69, -0.215), 0.0115),
        ((0.152, 0.77, -0.255), (0.240, 0.74, -0.290), (0.305, 0.71, -0.280), (0.365, 0.67, -0.270), 0.0120),
        ((0.145, 0.79, -0.300), (0.235, 0.76, -0.345), (0.315, 0.73, -0.335), (0.390, 0.69, -0.310), 0.0100),
    ]
    for p0, p1, p2, p3, r_h in hose_paths:
        _add_corrugated_hose(
            bm, p0, p1, p2, p3, r_base=r_h, r_amp=r_h * 0.18,
            ribs=10, steps=16, segs=24, mat_idx=2, u_rect=(0.02, 0.56),
        )

    # Structural steel hose-clamp bridge bracket behind the gap
    _add_bevel_box(
        bm, center=(0.275, 0.835, -0.195), size=(0.185, 0.042, 0.056),
        rot_euler=(0.0, math.radians(-10.0), math.radians(-14.0)),
        bevel_w=0.005, bevel_segs=2, mat_idx=0,
    )

    obj = _new_obj(
        "Uwing_Right_Console", bm,
        [mats["gunmetal"], mats["incom"], mats["conduit"]],
        smooth=True, auto_box_uv=False,
    )
    return obj, hud_specs


# ==============================================================================
# 8. LEFT ARMORED SILL CONSOLE & CONICAL CYAN HOLO-EMITTER (Uwing_Left_Sill_Holo)
# ==============================================================================

def _build_left_sill_and_holo(mats):
    bm = bmesh.new()
    # Materials: [0]=incom (weathered light olive-grey sill!), [1]=gunmetal (recessed switch plates),
    #            [2]=conduit (machined emitter cone & toggle shafts u>0.64),
    #            [3]=accents (glossy red dome button), [4]=holo (Uwing_Holo_Glow solid cyan lens!)
    hud_specs = {}

    # 1. SLOPED WEATHERED LIGHT-GREY INCOM LEFT ARMORED SILL (Ref 6 & Ref 7!)
    _add_bevel_box(
        bm, center=(-0.445, 0.36, -0.262), size=(0.210, 2.16, 0.105),
        rot_euler=(0.0, math.radians(18.0), 0.0), bevel_w=0.010, bevel_segs=1, mat_idx=0, uv_scale=1.4,
    )
    _add_bevel_box(
        bm, center=(-0.375, 0.36, -0.360), size=(0.105, 2.12, 0.195),
        rot_euler=(0.0, math.radians(-16.0), 0.0), bevel_w=0.008, bevel_segs=1, mat_idx=0, uv_scale=1.5,
    )
    for y_rib in (-0.30, 0.16, 0.78, 1.12):
        _add_bevel_box(
            bm, center=(-0.425, y_rib, -0.212), size=(0.186, 0.018, 0.014),
            rot_euler=(0.0, math.radians(18.0), 0.0), bevel_w=0.003, bevel_segs=1, mat_idx=0, uv_scale=2.0,
        )
    _add_bevel_box(
        bm, center=(-0.505, 0.40, -0.196), size=(0.042, 2.08, 0.026),
        rot_euler=(0.0, math.radians(12.0), 0.0), bevel_w=0.004, bevel_segs=1, mat_idx=1, uv_scale=2.0,
    )

    # 2. ICONIC CONICAL MACHINED CYAN HOLO-EMITTER ON LEFT SILL (Ref 7!)
    h_base = Vector((-0.428, 0.61, -0.205))
    h_nrm = Vector((0.28, -0.05, 0.96)).normalized()
    _add_cylinder(
        bm, h_base - h_nrm * 0.008, h_base + h_nrm * 0.007, 0.032, 0.029,
        segs=28, bevel_caps=0.002, mat_idx=1,
    )
    _add_cylinder(
        bm, h_base + h_nrm * 0.006, h_base + h_nrm * 0.015, 0.026, 0.023,
        segs=28, bevel_caps=0.0015, mat_idx=2, uv_rect=(0.64, 0.96, 0.0, 1.0),
    )
    _add_cylinder(
        bm, h_base + h_nrm * 0.014, h_base + h_nrm * 0.021, 0.020, 0.019,
        segs=28, bevel_caps=0.0, mat_idx=1,
    )
    _add_cylinder(
        bm, h_base + h_nrm * 0.020, h_base + h_nrm * 0.034, 0.021, 0.0135,
        segs=32, bevel_caps=0.0015, mat_idx=2, uv_rect=(0.64, 0.96, 0.0, 1.0),
    )
    _add_ring_bezel(
        bm, h_base + h_nrm * 0.034, h_nrm, 0.0105, 0.0148, 0.005,
        segs=24, mat_idx=1,
    )
    _add_dome(
        bm, h_base + h_nrm * 0.033, h_nrm, 0.0112, 0.0085,
        segs=24, rings_n=4, mat_idx=4,
    )
    _add_ring_bezel(
        bm, h_base + h_nrm * 0.025, h_nrm, 0.0158, 0.0178, 0.003,
        segs=24, mat_idx=4,
    )
    ref_h = Vector((0.0, 1.0, 0.0))
    u_h = ref_h.cross(h_nrm).normalized()
    v_h = h_nrm.cross(u_h).normalized()
    for bi in range(4):
        ang = math.radians(45.0 + bi * 90.0)
        bp = h_base + (u_h * math.cos(ang) + v_h * math.sin(ang)) * 0.026 + h_nrm * 0.006
        _add_cylinder(
            bm, bp, bp + h_nrm * 0.004, 0.0028, 0.0024, segs=24, bevel_caps=0.0,
            mat_idx=2, uv_rect=(0.64, 0.96, 0.0, 1.0),
        )

    # 3. GLOSSY RED DOME PUSH-BUTTON ON SILL DECK INBOARD/FORWARD OF HOLO-EMITTER (Ref 7!)
    rd_pos = Vector((-0.376, 0.71, -0.221))
    _add_cylinder(
        bm, rd_pos - h_nrm * 0.004, rd_pos + h_nrm * 0.008, 0.0165, 0.0150,
        segs=24, bevel_caps=0.0015, mat_idx=1,
    )
    _add_dome(
        bm, rd_pos + h_nrm * 0.007, h_nrm, 0.0128, 0.0082,
        segs=24, rings_n=4, mat_idx=3, uv_rect=(0.28, 0.48, 0.1, 0.9),
    )

    # 4. RECESSED VERTICAL TWIN-TOGGLE SWITCH BOX ON INWARD SILL FACE (Ref 7 foreground bottom-left!)
    # Seated cleanly flush on the inward sloped apron behind the holo-emitter & clear of the throttle!
    sw_org, sw_rt, sw_up, sw_fw = _make_panel_frame((-0.358, 0.45, -0.268), yaw_deg=66.0, pitch_deg=-14.0)
    _add_bevel_box_frame(
        bm, sw_org, sw_rt, sw_up, sw_fw, (0.0, 0.010, 0.0), (0.072, 0.022, 0.096),
        bevel_w=0.0035, bevel_segs=1, mat_idx=1,
    )
    _add_bolted_recessed_bezel(
        bm, sw_org, sw_rt, sw_up, sw_fw, lc_x=0.0, lc_y=-0.003, lc_z=0.0,
        w=0.048, h=0.072, frame_t=0.009, depth=0.010, mat_idx=0, bolt_mat_idx=2,
    )
    for tz in (0.017, -0.017):
        tp = sw_org + sw_fw * (-0.002) + sw_up * tz
        _add_cylinder(
            bm, tp, tp - sw_fw * 0.006, 0.0075, 0.0068, segs=24, bevel_caps=0.0,
            mat_idx=2, uv_rect=(0.64, 0.96, 0.0, 1.0),
        )
        lever_dir = (-sw_fw * 0.85 + sw_up * (0.48 if tz > 0 else -0.45)).normalized()
        _add_cylinder(
            bm, tp - sw_fw * 0.004, tp + lever_dir * 0.022, 0.0028, 0.0042,
            segs=24, bevel_caps=0.0, mat_idx=2, uv_rect=(0.64, 0.96, 0.0, 1.0),
        )
        for gx in (-0.014, 0.014):
            _add_bevel_box_frame(
                bm, sw_org, sw_rt, sw_up, sw_fw, (gx, -0.009, tz), (0.0035, 0.014, 0.022),
                bevel_w=0.0008, bevel_segs=1, mat_idx=1,
            )

    # 5. REARWARD ILLUMINATED SILL KEYPAD MODULE (S_SILL_PAD, Ref 6 bottom-left!)
    kp_org, kp_rt, kp_up, kp_fw = _make_panel_frame((-0.362, 0.30, -0.272), yaw_deg=66.0, pitch_deg=-14.0)
    _add_bevel_box_frame(
        bm, kp_org, kp_rt, kp_up, kp_fw, (0.0, 0.010, 0.0), (0.074, 0.020, 0.088),
        bevel_w=0.0035, bevel_segs=1, mat_idx=1,
    )
    _add_bolted_recessed_bezel(
        bm, kp_org, kp_rt, kp_up, kp_fw, lc_x=0.0, lc_y=-0.003, lc_z=0.0,
        w=0.052, h=0.066, frame_t=0.008, depth=0.009, mat_idx=1, bolt_mat_idx=2,
    )
    hud_specs["S_SILL_PAD"] = (
        kp_org + kp_fw * (-0.004) + kp_up * 0.0, kp_rt, kp_up, 0.050, 0.064
    )

    obj = _new_obj(
        "Uwing_Left_Sill_Holo", bm,
        [mats["incom"], mats["gunmetal"], mats["conduit"], mats["accents"], mats["holo"]],
        smooth=True, auto_box_uv=False,
    )
    return obj, hud_specs


# ==============================================================================
# 9. DUAL INDUSTRIAL CONTROL GRIPS / YOKE (Uwing_Control_Grips, Ref 6!)
# ==============================================================================

def _build_control_grips(mats):
    bm = bmesh.new()
    # Materials: [0]=gunmetal, [1]=conduit (dark rubber boot u<0.56, machined grip u>0.64),
    #            [2]=accents (red trigger/safety cap)

    # 1. LEFT THROTTLE / PORT YOKE HANDLE (Ref 6 lower-left!)
    # Positioned so the upper grip peeks crisply into lower-left of 66 deg POV
    lt_base = Vector((-0.245, 0.55, -0.355))
    # Bolted throttle quadrant drum housing
    _add_bevel_box(
        bm, center=(-0.255, 0.565, -0.355), size=(0.072, 0.118, 0.086),
        rot_euler=(0.0, math.radians(10.0), math.radians(8.0)), bevel_w=0.007, bevel_segs=2, mat_idx=0,
    )
    _add_cylinder(
        bm, (-0.295, 0.565, -0.320), (-0.215, 0.565, -0.320), 0.036, 0.036,
        segs=24, bevel_caps=0.004, mat_idx=0,
    )
    # Brushed steel dual throttle lever arms sweeping up to horizontal ergonomic throttle grip
    p_l_grip_l = Vector((-0.264, 0.510, -0.214))
    p_l_grip_r = Vector((-0.170, 0.520, -0.208))
    _add_cylinder(
        bm, (-0.260, 0.560, -0.320), p_l_grip_l + Vector((0.012, 0.0, -0.005)),
        0.011, 0.0095, segs=24, bevel_caps=0.0, mat_idx=1, uv_rect=(0.64, 0.96, 0.0, 1.0),
    )
    _add_cylinder(
        bm, (-0.216, 0.560, -0.320), p_l_grip_r + Vector((-0.012, 0.0, -0.005)),
        0.011, 0.0095, segs=24, bevel_caps=0.0, mat_idx=1, uv_rect=(0.64, 0.96, 0.0, 1.0),
    )
    # Thick contoured dark ribbed rubber throttle grip bar (32 segs!)
    _add_cylinder(
        bm, p_l_grip_l, p_l_grip_r, 0.022, 0.023, segs=32, bevel_caps=0.0035,
        mat_idx=1, uv_rect=(0.02, 0.56, 0.0, 1.0),
    )
    _add_cylinder(
        bm, p_l_grip_l - Vector((0.006, 0.0, 0.0)), p_l_grip_l + Vector((0.008, 0.0, 0.0)),
        0.026, 0.026, segs=24, bevel_caps=0.002, mat_idx=0,
    )
    _add_cylinder(
        bm, p_l_grip_r - Vector((0.008, 0.0, 0.0)), p_l_grip_r + Vector((0.006, 0.0, 0.0)),
        0.026, 0.026, segs=24, bevel_caps=0.002, mat_idx=0,
    )
    _add_dome(
        bm, p_l_grip_r + Vector((0.006, 0.0, 0.0)), Vector((1.0, 0.0, 0.0)),
        0.009, 0.0055, segs=24, rings_n=4, mat_idx=2, uv_rect=(0.28, 0.48, 0.1, 0.9),
    )

    # 2. RIGHT MACHINED CYLINDRICAL FLIGHT CONTROL STICK GRIP (Ref 6 lower-right!)
    rs_base = Vector((0.232, 0.560, -0.385))
    rs_boot_top = Vector((0.228, 0.545, -0.305))
    rs_grip_bot = Vector((0.214, 0.525, -0.276))
    rs_grip_top = Vector((0.184, 0.498, -0.186))
    stick_ax = (rs_grip_top - rs_grip_bot).normalized()

    # Gimbal mounting collar & pleated rubber dust boot (5 stepped bellows rings, 28 segs!)
    _add_cylinder(
        bm, rs_base - Vector((0.0, 0.0, 0.020)), rs_base + Vector((0.0, 0.0, 0.010)),
        0.056, 0.052, segs=28, bevel_caps=0.003, mat_idx=0,
    )
    for bi in range(4):
        t0 = bi / 4.0
        t1 = (bi + 0.5) / 4.0
        t2 = (bi + 1.0) / 4.0
        r_wide = 0.044 - bi * 0.005
        r_narrow = 0.032 - bi * 0.004
        _add_cylinder(
            bm, rs_base.lerp(rs_boot_top, t0), rs_base.lerp(rs_boot_top, t1),
            r_wide, r_narrow, segs=24, cap=False, mat_idx=1, uv_rect=(0.02, 0.56, 0.0, 1.0),
        )
        _add_cylinder(
            bm, rs_base.lerp(rs_boot_top, t1), rs_base.lerp(rs_boot_top, t2),
            r_narrow, r_wide * 0.92, segs=24, cap=False, mat_idx=1, uv_rect=(0.02, 0.56, 0.0, 1.0),
        )

    # Dark steel lower stem & machined guard collar
    _add_cylinder(bm, rs_boot_top, rs_grip_bot, 0.015, 0.017, segs=24, bevel_caps=0.002, mat_idx=0)
    _add_cylinder(
        bm, rs_grip_bot - stick_ax * 0.005, rs_grip_bot + stick_ax * 0.010,
        0.025, 0.024, segs=28, bevel_caps=0.002, mat_idx=0,
    )

    # Iconic thick cylindrical machined light-grey aluminum grip sleeve (Ref 6!)
    _add_cylinder(
        bm, rs_grip_bot + stick_ax * 0.008, rs_grip_top, 0.0215, 0.0225,
        segs=32, bevel_caps=0.003, mat_idx=1, uv_rect=(0.64, 0.96, 0.0, 1.0),
    )
    # Machined top chamfered cap bezel + recessed circular firing/hat button on apex (Ref 6!)
    _add_ring_bezel(bm, rs_grip_top, stick_ax, 0.014, 0.0225, 0.008, segs=32, mat_idx=0)
    _add_cylinder(
        bm, rs_grip_top, rs_grip_top + stick_ax * 0.011, 0.0125, 0.0110,
        segs=24, bevel_caps=0.002, mat_idx=1, uv_rect=(0.64, 0.96, 0.0, 1.0),
    )
    _add_dome(
        bm, rs_grip_top + stick_ax * 0.010, stick_ax, 0.0082, 0.0045,
        segs=24, rings_n=5, mat_idx=2, uv_rect=(0.28, 0.48, 0.1, 0.9),
    )
    # Forward curved firing trigger & trigger guard
    trig_pos = rs_grip_bot.lerp(rs_grip_top, 0.72) + Vector((0.0, 0.024, 0.0))
    _add_bevel_box(
        bm, center=trig_pos, size=(0.009, 0.018, 0.028),
        rot_euler=(math.radians(16.0), 0.0, 0.0), bevel_w=0.002, bevel_segs=2, mat_idx=0,
    )

    # Angled twin yoke structural mounting bridge underneath both sticks
    _add_beam_trapezoid(
        bm, Vector((-0.27, 0.56, -0.40)), Vector((0.26, 0.56, -0.40)),
        w_in=0.056, w_out=0.068, depth=0.052, up_hint=Vector((0.0, 0.0, 1.0)), mat_idx=0, uv_scale=2.0,
    )

    return _new_obj(
        "Uwing_Control_Grips", bm,
        [mats["gunmetal"], mats["conduit"], mats["accents"]],
        smooth=True, auto_box_uv=False,
    )


# ==============================================================================
# 10. WATERTIGHT REBEL COCKPIT TUB & PILOT SEAT (Uwing_Cockpit_Tub)
# ==============================================================================

def _build_cockpit_tub(mats):
    bm = bmesh.new()
    # Materials: [0]=incom (weathered light grey interior armor), [1]=gunmetal (dark structural ribs/consoles),
    #            [2]=seat (charcoal-olive seat upholstery & harness straps), [3]=conduit (pipes & buckles)

    # 1. WATERTIGHT FLOOR DECK (Y = -0.78 to Y = 0.48; ahead of Y=0.48 is ventral chin-window framing!)
    _add_bevel_box(
        bm, center=(0.15, -0.15, -0.525), size=(1.42, 1.28, 0.068),
        bevel_w=0.010, bevel_segs=2, mat_idx=1, uv_scale=1.2,
    )
    # Side floor decks flanking the central ventral chin-viewport (Y = 0.46 to 1.48)
    _add_bevel_box(
        bm, center=(-0.41, 0.98, -0.515), size=(0.28, 1.04, 0.062),
        bevel_w=0.008, bevel_segs=2, mat_idx=1, uv_scale=1.3,
    )
    _add_bevel_box(
        bm, center=(0.56, 0.98, -0.515), size=(0.58, 1.04, 0.062),
        bevel_w=0.008, bevel_segs=2, mat_idx=1, uv_scale=1.3,
    )
    # Tread-plate floor ribs
    for yf in (-0.56, -0.28, 0.00, 0.28):
        _add_bevel_box(
            bm, center=(0.14, yf, -0.488), size=(1.22, 0.036, 0.012),
            bevel_w=0.003, bevel_segs=1, mat_idx=0, uv_scale=1.8,
        )

    # 2. WATERTIGHT PORT & STARBOARD LOWER INTERIOR BULKHEAD WALLS
    # Tops sit cleanly FLUSH beneath the port/starboard sill rails (Z <= -0.21) so side windows are WIDE OPEN!
    _add_bevel_box(
        bm, center=(-0.545, 0.35, -0.392), size=(0.068, 2.28, 0.330),
        rot_euler=(0.0, math.radians(-5.0), 0.0), bevel_w=0.010, bevel_segs=1, mat_idx=0, uv_scale=1.2,
    )
    _add_bevel_box(
        bm, center=(-0.545, -0.48, 0.145), size=(0.068, 0.64, 0.625),
        bevel_w=0.010, bevel_segs=1, mat_idx=0, uv_scale=1.3,
    )
    _add_bevel_box(
        bm, center=(0.865, 0.35, -0.385), size=(0.068, 2.28, 0.345),
        rot_euler=(0.0, math.radians(5.0), 0.0), bevel_w=0.010, bevel_segs=1, mat_idx=0, uv_scale=1.2,
    )
    _add_bevel_box(
        bm, center=(0.860, -0.48, 0.155), size=(0.068, 0.64, 0.615),
        bevel_w=0.010, bevel_segs=1, mat_idx=0, uv_scale=1.3,
    )
    _add_bevel_box(
        bm, center=(0.765, 0.25, -0.245), size=(0.185, 1.98, 0.115),
        rot_euler=(0.0, math.radians(-16.0), 0.0), bevel_w=0.009, bevel_segs=1, mat_idx=0, uv_scale=1.4,
    )
    for y_av in (-0.32, 0.06, 0.42):
        _add_bevel_box(
            bm, center=(0.725, y_av, -0.175), size=(0.115, 0.265, 0.038),
            rot_euler=(0.0, math.radians(-18.0), 0.0), bevel_w=0.005, bevel_segs=1, mat_idx=1, uv_scale=2.0,
        )

    # 3. WATERTIGHT ARMORED OVERHEAD CEILING ROOF (Y = -0.78 to Y = 0.46)
    _add_bevel_box(
        bm, center=(0.16, -0.16, 0.465), size=(1.42, 1.28, 0.056),
        bevel_w=0.010, bevel_segs=1, mat_idx=0, uv_scale=1.2,
    )
    # Exterior dorsal roof armor spine & sensor fairing (for museum-grade 3/4 & top-down views!)
    _add_bevel_box(
        bm, center=(0.16, -0.18, 0.502), size=(0.46, 1.12, 0.032),
        bevel_w=0.008, bevel_segs=1, mat_idx=1, uv_scale=1.6,
    )
    _add_bevel_box(
        bm, center=(0.16, -0.02, 0.422), size=(0.245, 0.62, 0.044),
        bevel_w=0.006, bevel_segs=1, mat_idx=1, uv_scale=2.0,
    )

    # 4. WATERTIGHT ARMORED REAR COCKPIT BULKHEAD AT Y = -0.76 (clean VR look-back!)
    _add_bevel_box(
        bm, center=(0.15, -0.765, -0.03), size=(1.42, 0.072, 1.04),
        bevel_w=0.012, bevel_segs=2, mat_idx=0, uv_scale=1.1,
    )
    # Recessed troop-bay blast bulkhead doorway frame & ribbed ventilation louvres behind cockpit
    _add_bevel_box(
        bm, center=(0.28, -0.720, -0.04), size=(0.56, 0.036, 0.84),
        bevel_w=0.008, bevel_segs=2, mat_idx=1, uv_scale=1.5,
    )
    # Horizontal ribbed bulkhead padding & hydraulic conduit rails on rear wall
    for z_v in (-0.30, -0.10, 0.10, 0.28):
        _add_bevel_box(
            bm, center=(-0.26, -0.722, z_v), size=(0.44, 0.032, 0.115),
            bevel_w=0.006, bevel_segs=2, mat_idx=1, uv_scale=1.8,
        )
    for x_p in (-0.42, 0.68):
        _add_cylinder(
            bm, (x_p, -0.70, -0.46), (x_p, -0.70, 0.42), 0.022, 0.022,
            segs=24, bevel_caps=0.003, mat_idx=3, uv_rect=(0.64, 0.96, 0.0, 1.0),
        )

    # 5. REBEL PILOT FLIGHT SEAT BEHIND CAMERA (Y = -0.18 .. -0.48, completely behind eye Y=0.095!)
    # Sculpted armored seat shell + ribbed cushions + headrest + shoulder harness straps
    # Seat pedestal & seat pan
    _add_bevel_box(
        bm, center=(0.0, -0.12, -0.445), size=(0.38, 0.42, 0.12),
        bevel_w=0.012, bevel_segs=2, mat_idx=1,
    )
    _add_bevel_box(
        bm, center=(0.0, -0.08, -0.370), size=(0.41, 0.44, 0.075),
        rot_euler=(math.radians(6.0), 0.0, 0.0), bevel_w=0.016, bevel_segs=2, mat_idx=2,
        uv_rect=(0.02, 0.68, 0.0, 1.0),
    )
    # Armored outer backrest bucket shell (tilted 14 deg back, safely behind Y=-0.24)
    _add_bevel_box(
        bm, center=(0.0, -0.365, -0.125), size=(0.43, 0.075, 0.56),
        rot_euler=(math.radians(-14.0), 0.0, 0.0), bevel_w=0.014, bevel_segs=2, mat_idx=1,
    )
    # Ribbed seat backrest cushion & side lumbar bolsters
    _add_bevel_box(
        bm, center=(0.0, -0.325, -0.120), size=(0.36, 0.056, 0.50),
        rot_euler=(math.radians(-14.0), 0.0, 0.0), bevel_w=0.016, bevel_segs=2, mat_idx=2,
        uv_rect=(0.02, 0.68, 0.0, 1.0),
    )
    for sx in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=(sx * 0.205, -0.285, -0.145), size=(0.078, 0.135, 0.44),
            rot_euler=(math.radians(-14.0), 0.0, math.radians(-sx * 16.0)),
            bevel_w=0.014, bevel_segs=2, mat_idx=2, uv_rect=(0.02, 0.68, 0.0, 1.0),
        )
        # Rebel tan webbing shoulder harness straps
        _add_bevel_box(
            bm, center=(sx * 0.105, -0.292, -0.065), size=(0.048, 0.018, 0.36),
            rot_euler=(math.radians(-14.0), 0.0, math.radians(sx * 4.0)),
            bevel_w=0.004, bevel_segs=2, mat_idx=2, uv_rect=(0.74, 0.98, 0.0, 1.0),
        )
    # Padded armored headrest assembly
    _add_bevel_box(
        bm, center=(0.0, -0.415, 0.185), size=(0.24, 0.085, 0.165),
        rot_euler=(math.radians(-10.0), 0.0, 0.0), bevel_w=0.016, bevel_segs=2, mat_idx=2,
        uv_rect=(0.02, 0.68, 0.0, 1.0),
    )
    # Co-pilot right seat outline tucked on far starboard side (X=+0.48, Y=-0.26) for authentic UT-60D twin-seat VR!
    _add_bevel_box(
        bm, center=(0.48, -0.345, -0.145), size=(0.38, 0.070, 0.52),
        rot_euler=(math.radians(-14.0), 0.0, 0.0), bevel_w=0.014, bevel_segs=2, mat_idx=1,
    )
    _add_bevel_box(
        bm, center=(0.48, -0.308, -0.140), size=(0.32, 0.052, 0.46),
        rot_euler=(math.radians(-14.0), 0.0, 0.0), bevel_w=0.014, bevel_segs=2, mat_idx=2,
        uv_rect=(0.02, 0.68, 0.0, 1.0),
    )

    return _new_obj(
        "Uwing_Cockpit_Tub", bm,
        [mats["incom"], mats["gunmetal"], mats["seat"], mats["conduit"]],
        smooth=True, auto_box_uv=False,
    )


# ==============================================================================
# 11. EXTERIOR FORWARD UT-60D U-WING NOSE COWLING (Uwing_Exterior_Nose, Ref 7!)
# ==============================================================================

def _build_exterior_nose(mats):
    bm = bmesh.new()
    # Materials: [0]=hull (weathered off-white u<0.54, Rebel rust-red/orange stripe u>0.58),
    #            [1]=gunmetal (dark recessed nose seam & chin sensor)

    # Iconic Rogue One / Squadrons UT-60D U-Wing forward weathered white/red nose strip
    # Visible straight ahead right above the center console through the windshield (Ref 7!):
    # Dorsal deck starts at Y=1.44, Z=-0.168 (V=-7.6 deg) and gently extends to Y=2.66, Z=-0.228 (V=-5.3 deg),
    # creating a crisp 2.3-degree top-surface view of the weathered white nose + Rebel rust-red racing stripe
    # while staying STRICTLY below the -5.0 deg Clear Combat Window!
    n_y = 14
    n_x = 20
    uv_layer = bm.loops.layers.uv.verify()

    x_mid = 0.04
    grid = []
    for yi in range(n_y):
        ty = yi / float(n_y - 1)
        y = 1.44 + ty * 1.22
        half_w = 0.56 * (1.0 - 0.30 * (ty ** 1.15))
        z_top = -0.168 - 0.060 * (ty ** 1.05)
        z_bot = -0.500 + 0.045 * ty
        row = []
        for xi in range(n_x):
            tx = -1.0 + 2.0 * xi / float(n_x - 1)
            atx = abs(tx)
            x = x_mid + tx * half_w
            if atx <= 0.64:
                z = z_top - 0.012 * ((atx / 0.64) ** 2)
            elif atx <= 0.84:
                f_ch = (atx - 0.64) / 0.20
                z = (z_top - 0.012) - f_ch * 0.110
            else:
                f_lo = (atx - 0.84) / 0.16
                z = (z_top - 0.122) - f_lo * ((z_top - 0.122) - z_bot)
            row.append(bm.verts.new(Vector((x, y, z))))
        grid.append(row)

    for yi in range(n_y - 1):
        for xi in range(n_x - 1):
            rA, rB = grid[yi], grid[yi + 1]
            f = bm.faces.new((rA[xi], rA[xi + 1], rB[xi + 1], rB[xi]))
            f.material_index = 0
            tx_c = -1.0 + 2.0 * (xi + 0.5) / float(n_x - 1)
            if -0.18 < tx_c < 0.18:
                u0, u1 = 0.60, 0.94  # Bold Rebel rust-orange/red center stripe (clearly visible in Ref 7!)
            else:
                u0, u1 = 0.04, 0.50  # Weathered Rebel off-white armor
            va = yi / float(n_y - 1) * 1.4
            vb = (yi + 1) / float(n_y - 1) * 1.4
            for lp, uv in zip(f.loops, [(u0, va), (u1, va), (u1, vb), (u0, vb)]):
                lp[uv_layer].uv = uv

    front_r = grid[-1]
    f_front = bm.faces.new(list(front_r))
    f_front.material_index = 1
    _apply_box_uv(bm, scale=1.6, faces=[f_front])
    for yi in range(n_y - 1):
        f_bot = bm.faces.new((grid[yi][-1], grid[yi][0], grid[yi + 1][0], grid[yi + 1][-1]))
        f_bot.material_index = 1
        _apply_box_uv(bm, scale=1.4, faces=[f_bot])

    for sx in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=(x_mid + sx * 0.44, 2.28, -0.345), size=(0.155, 1.42, 0.145),
            rot_euler=(math.radians(-4.0), math.radians(-sx * 8.0), math.radians(-sx * 6.5)),
            bevel_w=0.014, bevel_segs=1, mat_idx=0, uv_rect=(0.04, 0.50, 0.0, 1.0),
        )
        _add_bevel_box(
            bm, center=(x_mid + sx * 0.515, 2.24, -0.335), size=(0.024, 1.18, 0.056),
            rot_euler=(math.radians(-4.0), math.radians(-sx * 8.0), math.radians(-sx * 6.5)),
            bevel_w=0.005, bevel_segs=1, mat_idx=0, uv_rect=(0.60, 0.94, 0.0, 1.0),
        )
    _add_bevel_box(
        bm, center=(x_mid - 0.18, 1.98, -0.194), size=(0.020, 1.04, 0.012),
        rot_euler=(math.radians(-2.8), 0.0, 0.0), bevel_w=0.003, bevel_segs=1, mat_idx=1,
    )
    # Exterior armored hull side skirts tucked cleanly BELOW the port/starboard sill rails!
    _add_bevel_box(
        bm, center=(-0.60, 0.42, -0.415), size=(0.075, 2.38, 0.32),
        rot_euler=(0.0, math.radians(-8.0), 0.0), bevel_w=0.014, bevel_segs=1,
        mat_idx=0, uv_rect=(0.04, 0.50, 0.0, 1.0),
    )
    _add_bevel_box(
        bm, center=(0.92, 0.42, -0.405), size=(0.075, 2.38, 0.34),
        rot_euler=(0.0, math.radians(8.0), 0.0), bevel_w=0.014, bevel_segs=1,
        mat_idx=0, uv_rect=(0.04, 0.50, 0.0, 1.0),
    )

    return _new_obj(
        "Uwing_Exterior_Nose", bm,
        [mats["hull"], mats["gunmetal"]],
        smooth=True, auto_box_uv=False,
    )


# ==============================================================================
# 12. MULTI-FACETED ANGULAR ARMORED CANOPY GLASS (Uwing_Canopy_Glass - ONLY ONE!)
# ==============================================================================

def _build_canopy_glass(mats):
    bm = bmesh.new()
    # Matches exact frame vertices in _build_frame_structure!
    p_fl_bot = Vector((-0.44, 1.50, -0.172))
    p_fl_top = Vector((-0.45, 0.44,  0.425))
    p_fr_bot = Vector(( 0.64, 1.50, -0.172))
    p_fr_top = Vector(( 0.84, 0.44,  0.425))
    p_pl_mid = Vector((-0.51, 0.36, -0.195))
    p_sr_mid = Vector(( 0.83, 0.36, -0.175))
    p_pb_bot = Vector((-0.52, -0.18, -0.195))
    p_pb_top = Vector((-0.49, -0.18,  0.430))
    p_sb_bot = Vector(( 0.83, -0.18, -0.175))
    p_sb_top = Vector(( 0.83, -0.18,  0.430))

    def _add_pane(pts):
        vs = [bm.verts.new(Vector(p)) for p in pts]
        f = bm.faces.new(vs)
        f.material_index = 0
        return f

    # 1. Main wide sloped front armored windshield pane
    _add_pane([p_fl_bot, p_fr_bot, p_fr_top, p_fl_top])
    # 2. Port angular triangular forward side pane + port rectangular mid side pane
    _add_pane([p_pl_mid, p_fl_bot, p_fl_top])
    _add_pane([p_pb_bot, p_pl_mid, p_fl_top, p_pb_top])
    # 3. Starboard angular triangular forward side pane + starboard rectangular mid side pane
    _add_pane([p_fr_bot, p_sr_mid, p_fr_top])
    _add_pane([p_sr_mid, p_sb_bot, p_sb_top, p_fr_top])
    # 4. Lower ventral chin-viewport armored glass pane sealing footwell underside cleanly!
    _add_pane([
        Vector((-0.26, 0.48, -0.49)),
        Vector(( 0.26, 0.48, -0.49)),
        Vector(( 0.24, 1.46, -0.49)),
        Vector((-0.24, 1.46, -0.49)),
    ])
    # 5. Lower forward chin angled pane connecting chin floor up to front crossbar
    _add_pane([
        Vector((-0.24, 1.46, -0.49)),
        Vector(( 0.24, 1.46, -0.49)),
        Vector(( 0.56, 1.50, -0.17)),
        Vector((-0.38, 1.50, -0.17)),
    ])

    _apply_box_uv(bm, scale=1.0)
    return _new_obj("Uwing_Canopy_Glass", bm, [mats["glass"]], smooth=False, auto_box_uv=False)


# ==============================================================================
# 13. SINGLE UNIFIED DIEGETIC HUD MESH (Uwing_Console_HUD / Uwing_cockpit-HUD)
# ==============================================================================

def _add_hud_quad(bm, uv_layer, center, right, up, w, h, px0, py0, px1, py1):
    # Upright, non-mirrored UV mapping into 512x512 Godot SubViewport atlas:
    # u = px / 512.0, v = 1.0 - py / 512.0.
    # Winding (bl, br, tr, tl) ensures face normal = right x up = -fwd (points toward pilot!).
    u0, u1 = px0 / 512.0, px1 / 512.0
    v_top = 1.0 - (py0 / 512.0)
    v_bot = 1.0 - (py1 / 512.0)
    hw, hh = w * 0.5, h * 0.5

    p_bl = center - right * hw - up * hh
    p_br = center + right * hw - up * hh
    p_tr = center + right * hw + up * hh
    p_tl = center - right * hw + up * hh

    verts = [bm.verts.new(p) for p in (p_bl, p_br, p_tr, p_tl)]
    f = bm.faces.new(verts)
    f.material_index = 0
    for lp, uv in zip(f.loops, [(u0, v_bot), (u1, v_bot), (u1, v_top), (u0, v_top)]):
        lp[uv_layer].uv = uv
    return f


def _add_hud_disc(bm, uv_layer, center, right, up, radius, px0, py0, px1, py1, segs=32):
    # Circular HUD disc inscribed inside (px0, py0, px1, py1) with upright non-mirrored UVs!
    pcx = 0.5 * (px0 + px1)
    pcy = 0.5 * (py0 + py1)
    pr = 0.5 * min(px1 - px0, py1 - py0)

    vc = bm.verts.new(center)
    u_c = pcx / 512.0
    v_c = 1.0 - (pcy / 512.0)

    ring_v = []
    ring_uv = []
    for k in range(segs):
        a = 2.0 * math.pi * k / float(segs)
        ca, sa = math.cos(a), math.sin(a)
        pt = center + right * (radius * ca) + up * (radius * sa)
        ring_v.append(bm.verts.new(pt))
        px = pcx + pr * ca
        py = pcy - pr * sa  # +up = smaller py
        ring_uv.append((px / 512.0, 1.0 - (py / 512.0)))

    for k in range(segs):
        nk = (k + 1) % segs
        f = bm.faces.new((vc, ring_v[k], ring_v[nk]))
        f.material_index = 0
        f.loops[0][uv_layer].uv = (u_c, v_c)
        f.loops[1][uv_layer].uv = ring_uv[k]
        f.loops[2][uv_layer].uv = ring_uv[nk]


def _build_hud_mesh(mats, all_hud_specs):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    for key, rect in HUD_RECTS.items():
        assert key in all_hud_specs, f"Missing HUD placement spec for {key}"
        center, right, up, dim_a, dim_b = all_hud_specs[key]
        px0, py0, px1, py1 = rect
        if dim_b is None:
            _add_hud_disc(bm, uv_layer, center, right, up, dim_a, px0, py0, px1, py1, segs=32)
        else:
            _add_hud_quad(bm, uv_layer, center, right, up, dim_a, dim_b, px0, py0, px1, py1)

    mesh = bpy.data.meshes.new("Uwing_Console_HUD")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mats["hud"])
    mesh.polygons.foreach_set("use_smooth", [False] * len(mesh.polygons))
    obj = bpy.data.objects.new("Uwing_Console_HUD", mesh)
    bpy.context.collection.objects.link(obj)
    return obj


# ==============================================================================
# 14. STUDIO 6-PANEL VERIFICATION RENDER & CONTACT SHEET
# ==============================================================================

def _setup_lighting_and_sky():
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Punchy"
    scene.view_settings.exposure = 0.25

    # Atmospheric Star Wars: Squadrons deep space-nebula backdrop (deep teal/slate blue)
    # so weathered Incom grey beams, white/red nose, emerald MFD, red LEDs & cyan holo POP!
    world = bpy.data.worlds.new("Uwing_Studio_World")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    w_out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.15

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.08, 0.22, 0.30, 1.0)
    e1 = ramp.color_ramp.elements.new(0.45)
    e1.color = (0.12, 0.36, 0.44, 1.0)
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = (0.04, 0.12, 0.20, 1.0)

    nt.links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], w_out.inputs["Surface"])

    # Key starlight sun raking across A-pillars, console bevels & white/red exterior nose
    sun_d = bpy.data.lights.new("KeySun", type="SUN")
    sun_d.energy = 3.8
    sun_d.color = (1.0, 0.96, 0.90)
    sun_d.angle = math.radians(3.0)
    sun_o = bpy.data.objects.new("KeySun", sun_d)
    sun_o.rotation_euler = (math.radians(44.0), math.radians(-22.0), math.radians(-38.0))
    bpy.context.collection.objects.link(sun_o)

    # Cool nebula fill from upper-left illuminating the left A-pillar & weathered grey sill (Ref 7!)
    fill_d = bpy.data.lights.new("NebulaFill", type="AREA")
    fill_d.energy = 42.0
    fill_d.color = (0.64, 0.88, 1.0)
    fill_d.size = 2.4
    fill_o = bpy.data.objects.new("NebulaFill", fill_d)
    fill_o.location = (-1.65, 0.85, 1.25)
    fill_o.rotation_euler = (math.radians(52.0), 0.0, math.radians(-62.0))
    bpy.context.collection.objects.link(fill_o)

    # Soft interior cockpit fill light so dark gunmetal bolts, switches & braided cables read clearly
    in_d = bpy.data.lights.new("CockpitFill", type="POINT")
    in_d.energy = 16.0
    in_d.color = (0.94, 0.96, 1.0)
    in_d.shadow_soft_size = 0.35
    in_o = bpy.data.objects.new("CockpitFill", in_d)
    in_o.location = (0.05, 0.28, 0.16)
    bpy.context.collection.objects.link(in_o)

    # Vivid cyan holo-emitter local bounce glow splashing onto the weathered grey left sill (Ref 7!)
    holo_l = bpy.data.lights.new("HoloBounce", type="POINT")
    holo_l.energy = 5.2
    holo_l.color = (0.04, 0.86, 1.0)
    holo_l.shadow_soft_size = 0.04
    holo_o = bpy.data.objects.new("HoloBounce", holo_l)
    holo_o.location = (-0.415, 0.605, -0.125)
    bpy.context.collection.objects.link(holo_o)

    # Subtle emerald MFD screen bounce light on center bezel & control grips
    mfd_l = bpy.data.lights.new("MfdBounce", type="POINT")
    mfd_l.energy = 1.6
    mfd_l.color = (0.28, 1.0, 0.42)
    mfd_l.shadow_soft_size = 0.14
    mfd_o = bpy.data.objects.new("MfdBounce", mfd_l)
    mfd_o.location = (0.0, 0.56, -0.22)
    bpy.context.collection.objects.link(mfd_o)


def _point_camera(cam_obj, loc, target, fov_v_deg=50.0):
    cam_obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    rot_q = direction.to_track_quat("-Z", "Y")
    cam_obj.rotation_euler = rot_q.to_euler()
    cam_obj.data.sensor_fit = "VERTICAL"
    cam_obj.data.sensor_height = 24.0
    cam_obj.data.lens = 12.0 / math.tan(math.radians(fov_v_deg * 0.5))
    cam_obj.data.clip_start = 0.03
    cam_obj.data.clip_end = 100.0


def _render_studio_contact_sheet():
    _setup_lighting_and_sky()
    scene = bpy.context.scene
    cam_d = bpy.data.cameras.new("StudioCam")
    cam_o = bpy.data.objects.new("StudioCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o
    scene.render.image_settings.file_format = "PNG"

    glass_obj = bpy.data.objects.get("Uwing_Canopy_Glass")
    panel_w, panel_h = 800, 450
    scene.render.resolution_x = panel_w
    scene.render.resolution_y = panel_h
    scene.render.resolution_percentage = 100

    views = [
        # 1. Exact Godot 66 deg FOV 16:9 Pilot POV with Clear Combat Window Overlay!
        ("1. PILOT POV (66 deg FOV, 16:9 + Reticle & +-14H x [-5..+24V] Window)",
         (0.0, 0.095, 0.012), (0.0, 5.095, 0.012), 66.0, True, True),
        # 2. Hero Close-Up: Center Emerald Dual-Ring MFD, Red LED Bar, Ability Tiles, Left LEDs & Right Round Gauge
        ("2. CENTER CONSOLE HERO (Emerald MFD, Red LEDs, Abilities, Round Gauge)",
         (0.02, 0.25, -0.12), (0.02, 0.74, -0.205), 42.0, True, False),
        # 3. Port Close-Up: Cantilevered Radar/Speed Box, Light-Grey Sill, Toggle Box & Cyan Holo-Emitter
        ("3. PORT CLOSE-UP (Radar+Speed Box, Light-Grey Sill, Toggles & Cyan Holo)",
         (-0.04, 0.22, -0.04), (-0.36, 0.72, -0.14), 48.0, True, False),
        # 4. Starboard Close-Up: Right Multi-Tier Console, Braided Conduit Hoses & Machined Control Stick
        ("4. STARBOARD CLOSE-UP (Right Multi-Tier Console, Braided Hoses & Stick)",
         (0.02, 0.20, -0.08), (0.38, 0.68, -0.20), 48.0, True, False),
        # 5. 3/4 Cutaway Overview (Glass Off): Angular Frame, Exterior White/Red Nose, Chin Framing & Seat
        ("5. 3/4 OVERVIEW (Angular Frame, White/Red Nose, Chin Frame & VR Tub)",
         (-1.65, 2.25, 0.85), (0.14, 0.78, -0.16), 44.0, False, False),
        # 6. Top-Down Plan View (Glass Off): Wide U-Wing Layout, Exterior Nose Stripe & Watertight Tub
        ("6. TOP-DOWN PLAN (Wide UT-60D Tub, Nose Stripe & Sightline Geometry)",
         (0.14, 0.68, 3.20), (0.14, 0.70, -0.20), 50.0, False, False),
    ]

    rendered_imgs = []
    font_lbl = _load_pil_font(16)
    font_sm = _load_pil_font(12)

    for idx, (title, loc, tgt, fov_v, show_glass, draw_reticle) in enumerate(views):
        if glass_obj is not None:
            glass_obj.hide_render = not show_glass
        _point_camera(cam_o, loc, tgt, fov_v_deg=fov_v)
        tmp_p = os.path.join(TEX_DIR, f"studio_panel_{idx + 1}.png")
        scene.render.filepath = tmp_p
        bpy.ops.render.render(write_still=True)

        im = Image.open(tmp_p).convert("RGB")
        dr = ImageDraw.Draw(im)

        if draw_reticle:
            cx, cy = panel_w * 0.5, panel_h * 0.5
            fy = (panel_h * 0.5) / math.tan(math.radians(fov_v * 0.5))
            x_l = cx - fy * math.tan(math.radians(14.0))
            x_r = cx + fy * math.tan(math.radians(14.0))
            y_t = cy - fy * math.tan(math.radians(24.0))
            y_b = cy + fy * math.tan(math.radians(5.0))
            dr.rectangle([x_l, y_t, x_r, y_b], outline=(70, 255, 130), width=2)
            dr.text((x_l + 6, y_t + 4), "CLEAR COMBAT WINDOW (+-14H, -5..+24V)", fill=(120, 255, 160), font=font_sm)
            dr.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], outline=(255, 196, 60), width=2)
            dr.line([(cx - 22, cy), (cx - 7, cy)], fill=(255, 196, 60), width=2)
            dr.line([(cx + 7, cy), (cx + 22, cy)], fill=(255, 196, 60), width=2)
            dr.line([(cx, cy - 22), (cx, cy - 7)], fill=(255, 196, 60), width=2)
            dr.line([(cx, cy + 7), (cx, cy + 22)], fill=(255, 196, 60), width=2)

        dr.rectangle([0, 0, panel_w, 28], fill=(10, 12, 16))
        dr.text((10, 5), title, fill=(242, 246, 252), font=font_lbl)
        rendered_imgs.append(im)

    if glass_obj is not None:
        glass_obj.hide_render = False

    sheet = Image.new("RGB", (panel_w * 3, panel_h * 2), (14, 16, 20))
    for idx, im in enumerate(rendered_imgs):
        sheet.paste(im, ((idx % 3) * panel_w, (idx // 3) * panel_h))
    sheet.save(OUT_STUDIO, format="PNG")
    print(f"[STUDIO] Saved 6-panel verification contact sheet -> {OUT_STUDIO}")


# ==============================================================================
# 15. MAIN BUILD, STRICT AUTOMATED AUDIT & PACKED GLB EXPORT
# ==============================================================================

def _audit_clear_combat_window(opaque_objs):
    # Mathematically verify ZERO opaque vertices/face centers enter +-14 deg H x [-5..+24 deg] V
    # from pilot camera (0.0, 0.095, 0.012)!
    cam = Vector((0.0, 0.095, 0.012))
    violations = []
    for obj in opaque_objs:
        mw = obj.matrix_world
        for poly in obj.data.polygons:
            pts = [mw @ obj.data.vertices[vi].co for vi in poly.vertices]
            pts.append(mw @ poly.center)
            for p in pts:
                dy = p.y - cam.y
                if dy <= 0.08:
                    continue
                h_deg = math.degrees(math.atan2(p.x - cam.x, dy))
                v_deg = math.degrees(math.atan2(p.z - cam.z, dy))
                if abs(h_deg) < 14.0 and (-5.0 < v_deg < 24.0):
                    violations.append((obj.name, h_deg, v_deg, p.x, p.y, p.z))
                    break
            if len(violations) >= 12:
                break
    return violations


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    print("[UWING v0.23.5] Synthesizing 2K/1K PBR textures & materials...")
    mats = _build_all_materials()

    print("[UWING v0.23.5] Sculpting film-reference UT-60D U-Wing cockpit geometry...")
    frame_obj = _build_frame_structure(mats)
    center_obj, hud_center = _build_center_console(mats)
    radar_obj, hud_radar = _build_radar_unit(mats)
    right_obj, hud_right = _build_right_console(mats)
    sill_obj, hud_sill = _build_left_sill_and_holo(mats)
    grips_obj = _build_control_grips(mats)
    tub_obj = _build_cockpit_tub(mats)
    nose_obj = _build_exterior_nose(mats)
    glass_obj = _build_canopy_glass(mats)

    all_hud_specs = {}
    all_hud_specs.update(hud_center)
    all_hud_specs.update(hud_radar)
    all_hud_specs.update(hud_right)
    all_hud_specs.update(hud_sill)
    hud_obj = _build_hud_mesh(mats, all_hud_specs)

    export_objs = [
        frame_obj, center_obj, radar_obj, right_obj, sill_obj,
        grips_obj, tub_obj, nose_obj, glass_obj, hud_obj,
    ]

    # --- Strict Automated Audit: Naming, Tri Count, Bounding Box, HUD UVs, Clear Window ---
    tot_tris = 0
    bb_min = Vector((1e9, 1e9, 1e9))
    bb_max = Vector((-1e9, -1e9, -1e9))

    for obj in export_objs:
        nlow = obj.name.lower()
        if obj.name != "Uwing_Canopy_Glass":
            assert not any(k in nlow for k in ("glass", "canopy", "window")), f"Forbidden glass name: {obj.name}"
        if obj.name != "Uwing_Console_HUD":
            assert "hud" not in nlow, f"Forbidden hud name: {obj.name}"
        for mat in obj.data.materials:
            mlow = mat.name.lower()
            if mat.name != "Uwing_Canopy_Glass":
                assert not any(k in mlow for k in ("glass", "canopy", "window")), f"Forbidden glass mat: {mat.name}"
            if mat.name != "Uwing_cockpit-HUD":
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

    hud_uv = hud_obj.data.uv_layers.active.data
    u_vals = [d.uv.x for d in hud_uv]
    v_vals = [d.uv.y for d in hud_uv]
    neg_y_faces = sum(1 for p in hud_obj.data.polygons if p.normal.y < 0.0)
    print(f"[AUDIT] Total Triangles: {tot_tris}")
    print(f"[AUDIT] BBox Blender (X,Y,Z): min=({bb_min.x:.3f}, {bb_min.y:.3f}, {bb_min.z:.3f}) "
          f"max=({bb_max.x:.3f}, {bb_max.y:.3f}, {bb_max.z:.3f})")
    print(f"[AUDIT] HUD UVs: u=[{min(u_vals):.4f}..{max(u_vals):.4f}], v=[{min(v_vals):.4f}..{max(v_vals):.4f}], "
          f"faces_toward_pilot={neg_y_faces}/{len(hud_obj.data.polygons)}")
    assert neg_y_faces == len(hud_obj.data.polygons), "Some HUD faces do not face pilot (normal.y < 0)!"

    opaque_objs = [o for o in export_objs if o.name != "Uwing_Canopy_Glass"]
    violations = _audit_clear_combat_window(opaque_objs)
    print(f"[AUDIT] Clear Combat Window (+-14H x [-5..+24V]) opaque violations: {len(violations)}")
    for v_info in violations[:8]:
        print("   VIOLATION:", v_info)

    # Select ONLY cockpit geometry for clean GLB export
    bpy.ops.object.select_all(action="DESELECT")
    for obj in export_objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = frame_obj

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

    print("[HUD_RECTS] Exact 512x512 pixel rect dictionary:")
    for k, rect in HUD_RECTS.items():
        print(f"  {k:18s}: {rect}")

    _render_studio_contact_sheet()


if __name__ == "__main__":
    main()
