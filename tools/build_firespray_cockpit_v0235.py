# ==============================================================================
# Omega Squadrons v0.23.5 - Film-Reference AAA Firespray-31 / Slave I Cockpit
# Jango & Boba Fett - DICE Battlefront Reference Grade
#
# Built for Blender 5.3.1 -> Packed GLB for Godot 4 (cockpits/firespray.glb)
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

OUT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\cockpits\firespray.glb"
OUT_STUDIO = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0235_firespray_cockpit_studio.png"
)

TEX_DIR = os.path.join(tempfile.gettempdir(), "firespray_cockpit_v0235_tex")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(os.path.dirname(OUT_STUDIO), exist_ok=True)

# Exact pilot desktop flatscreen camera eye in Blender coords (+X Right, +Y Fwd, +Z Up)
EYE_POS = Vector((0.0, 0.095, 0.012))

# Semicircular dome faceplate frame (bottom chord center, reclined 22 deg from vertical)
DOME_ORIGIN = Vector((0.0, 0.662, -0.326))
DOME_TILT = math.radians(22.0)
DOME_RIGHT = Vector((1.0, 0.0, 0.0))
DOME_UP = Vector((0.0, math.sin(DOME_TILT), math.cos(DOME_TILT)))
DOME_NORMAL = Vector((0.0, -math.cos(DOME_TILT), math.sin(DOME_TILT)))  # normal.y < 0!
R_FACE = 0.238
R_HOOD_OUT = 0.268

# Single source of truth: 512x512 pixel rects (x0, y0, x1, y1) for Firespray_cockpit-HUD
# Zero overlap, >= 8 px padding between all rects. Upright UVs: u=px/512, v=1-py/512.
HUD_RECTS = {
    "main_radar":           (16,  16, 196, 196),  # Center main circular targeting/radar scope (disc)
    "vitals_scope":         (208, 16, 368, 176),  # Lower-left large circular ship/shield scope (disc)
    "drum_scope":           (376, 16, 504, 144),  # Left cantilevered circular drum scope (disc)
    "left_matrix":          (376, 154, 504, 250), # Outer-left angled rectangular amber screen (quad)
    "top_heat_bar":         (16,  206, 256, 266), # Top-center wide weapon heat/status bar (quad)
    "attitude_dial":        (264, 186, 368, 290), # Upper-left small circular attitude dial (disc)
    "upper_right_dial":     (16,  278, 112, 374), # Upper-right small circular crimson dial (disc)
    "mid_right_gauge":      (122, 278, 218, 374), # Mid-right small circular ribbed crimson gauge (disc)
    "seismic_tile_dome":    (228, 300, 324, 376), # Lower-right amber seismic icon tile in dome (quad)
    "seismic_tile_subdash": (334, 300, 418, 376), # Lower sub-dash amber seismic icon tile (quad)
    "subdash_status":       (428, 264, 504, 376), # Lower sub-dash micro indicator block (quad)
    "led_bar_1":            (16,  392, 224, 438), # Bottom louvered bar far-left micro-LED strip (quad)
    "led_bar_2":            (236, 392, 364, 438), # Bottom louvered bar center-left green strip (quad)
    "led_bar_3":            (376, 392, 496, 438), # Bottom louvered bar center-right red strip (quad)
    "led_bar_4":            (16,  450, 224, 496), # Bottom louvered bar mid-right green strip (quad)
}


def dome_pt(u_norm, v_norm, depth=0.0):
    return (
        DOME_ORIGIN
        + DOME_RIGHT * (u_norm * R_FACE)
        + DOME_UP * (v_norm * R_FACE)
        + DOME_NORMAL * depth
    )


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


def _save_tex(arr_u8, filename, is_png=False, quality=92):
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


def _gen_cast_iron_2k():
    # Weathered matte dark charcoal hammered cast-iron with silver scratches,
    # oil grime, warm desert patina, armor seams & hex bolt heads (Ref 1 & Ref 2!)
    S = 2048
    n_coarse = _fbm_noise(S, S, 5, seed=311)
    n_med = _fbm_noise(S, S, 5, seed=317)
    n_fine = _fbm_noise(S, S, 4, seed=331)

    # Hammered cast-iron micro-pitting
    rng = np.random.default_rng(353)
    pit_raw = rng.random((S // 4, S // 4), dtype=np.float32)
    pit_im = Image.fromarray((pit_raw * 255.0).astype(np.uint8), mode="L").resize((S, S), Image.BILINEAR)
    pits = np.asarray(pit_im, dtype=np.float32) / 255.0

    # Fine silver scratches & seam chipping
    scratch_im = Image.new("L", (S, S), 0)
    sdraw = ImageDraw.Draw(scratch_im)
    for _ in range(420):
        x0 = int(rng.integers(0, S))
        y0 = int(rng.integers(0, S))
        ang = float(rng.uniform(0.0, math.pi * 2.0))
        ln = float(rng.uniform(14.0, 95.0))
        x1 = int(x0 + math.cos(ang) * ln)
        y1 = int(y0 + math.sin(ang) * ln)
        val = int(rng.integers(90, 215))
        sdraw.line([(x0, y0), (x1, y1)], fill=val, width=int(rng.integers(1, 3)))

    panel_im = Image.new("L", (S, S), 185)
    pdraw = ImageDraw.Draw(panel_im)
    edge_im = Image.new("L", (S, S), 0)
    edraw = ImageDraw.Draw(edge_im)
    step = 512
    for x in range(0, S, step):
        pdraw.line([(x, 0), (x, S)], fill=38, width=5)
        edraw.line([(x + 4, 0), (x + 4, S)], fill=185, width=4)
        edraw.line([(x - 4, 0), (x - 4, S)], fill=150, width=3)
    for y in range(0, S, step):
        pdraw.line([(0, y), (S, y)], fill=38, width=5)
        edraw.line([(0, y + 4), (S, y + 4)], fill=180, width=4)
    # Recessed rivets/bolts near seams
    riv_im = Image.new("L", (S, S), 128)
    rdraw = ImageDraw.Draw(riv_im)
    for gy in range(0, S, step):
        for gx in range(0, S, step):
            for k in range(48, step - 32, 96):
                for (rx, ry) in [(gx + k, gy + 22), (gx + k, gy + step - 22),
                                 (gx + 22, gy + k), (gx + step - 22, gy + k)]:
                    if 0 <= rx < S and 0 <= ry < S:
                        rdraw.ellipse([rx - 6, ry - 6, rx + 6, ry + 6], fill=42)
                        rdraw.ellipse([rx - 3, ry - 3, rx + 3, ry + 3], fill=215)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(1.1)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.6)), dtype=np.float32) / 255.0
    rivet = np.asarray(riv_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    scratches = np.asarray(scratch_im.filter(ImageFilter.GaussianBlur(0.6)), dtype=np.float32) / 255.0

    wear = np.clip(edge * (0.28 + 1.15 * np.clip(n_med - 0.44, 0.0, 1.0)) + scratches * 0.42, 0.0, 1.0)
    grime = np.clip((n_coarse - 0.42) * 1.75, 0.0, 1.0)
    warm_dust = np.clip((n_med - 0.56) * 2.0, 0.0, 1.0) * grime

    # Deep matte charcoal cast-iron base with subtle warm desert/soot undertones (Ref 1!)
    base_r = 26.0 + n_coarse * 14.0 + pits * 7.0 - grime * 9.0 + warm_dust * 16.0 + wear * 72.0
    base_g = 27.0 + n_coarse * 13.0 + pits * 7.0 - grime * 10.0 + warm_dust * 10.0 + wear * 73.0
    base_b = 30.0 + n_coarse * 14.0 + pits * 7.0 - grime * 11.0 + warm_dust * 5.0 + wear * 78.0

    seam_dark = np.clip((0.72 - panel) * 2.2, 0.0, 1.0)
    ao_f = np.clip(0.58 + panel * 0.42 - grime * 0.14, 0.25, 1.0)
    ao_bake = 0.72 + 0.28 * ao_f
    base_r = (base_r * (1.0 - seam_dark * 0.58) + seam_dark * 14.0) * ao_bake
    base_g = (base_g * (1.0 - seam_dark * 0.60) + seam_dark * 12.0) * ao_bake
    base_b = (base_b * (1.0 - seam_dark * 0.64) + seam_dark * 10.0) * ao_bake

    albedo = np.stack([
        np.clip(base_r, 8, 185),
        np.clip(base_g, 8, 188),
        np.clip(base_b, 10, 196),
    ], axis=-1).astype(np.uint8)

    # Height for 1024 normal map (crisp hammered cast-iron grain + seams + scratches)
    height = panel * 0.48 + (rivet - 0.5) * 0.36 + pits * 0.18 + n_fine * 0.14 - scratches * 0.12
    h_1k = np.asarray(
        Image.fromarray(np.clip(height * 255.0, 0, 255).astype(np.uint8)).resize((1024, 1024), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    normal = _height_to_normal(h_1k, strength=3.1)

    rough_2k = np.clip(0.60 + grime * 0.18 + pits * 0.08 - wear * 0.34, 0.22, 0.90)
    metal_2k = np.clip(0.38 - grime * 0.16 + wear * 0.52, 0.10, 0.92)
    orm_2k = np.stack([
        np.clip(ao_f * 255.0, 60, 255).astype(np.uint8),
        (rough_2k * 255.0).astype(np.uint8),
        (metal_2k * 255.0).astype(np.uint8),
    ], axis=-1)
    orm_1k = np.asarray(Image.fromarray(orm_2k).resize((1024, 1024), Image.BILINEAR), dtype=np.uint8)

    return {
        "albedo": _save_tex(albedo, "fs_cast_iron_albedo.jpg", quality=90),
        "normal": _save_tex(normal, "fs_cast_iron_normal.png", is_png=True),
        "orm": _save_tex(orm_1k, "fs_cast_iron_orm.jpg", quality=90),
    }


def _gen_bezel_gunmetal_1k():
    # u in [0.00..0.72]: Machined dark brushed gunmetal & alloy for bezels, drum barrel, grab rails, knobs
    # u in [0.72..1.00]: Corrugated black rubber grip & braided cable sheath
    S = 1024
    n1 = _fbm_noise(S, S, 5, seed=401)
    n2 = _fbm_noise(S, S, 4, seed=409)
    rng = np.random.default_rng(419)
    brush_row = rng.normal(0.0, 1.0, (S, 48)).astype(np.float32)
    brush = np.asarray(
        Image.fromarray(np.clip(brush_row * 42 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    split = int(S * 0.72)
    albedo = np.zeros((S, S, 3), dtype=np.float32)
    rough = np.zeros((S, S), dtype=np.float32)
    metal = np.zeros((S, S), dtype=np.float32)
    height = np.zeros((S, S), dtype=np.float32)

    # Machined gunmetal (subtle edge scuffing, catches crisp specular glints!)
    wear = np.clip((n2 - 0.58) * 2.6, 0.0, 1.0)
    gm = 54.0 + n1[:, :split] * 22.0 + brush[:, :split] * 16.0 + wear[:, :split] * 58.0
    albedo[:, :split, 0] = gm * 0.96
    albedo[:, :split, 1] = gm * 0.99
    albedo[:, :split, 2] = gm * 1.05
    rough[:, :split] = np.clip(0.36 + n1[:, :split] * 0.16 - wear[:, :split] * 0.14, 0.18, 0.65)
    metal[:, :split] = np.clip(0.76 + wear[:, :split] * 0.18, 0.55, 0.96)
    height[:, :split] = 0.52 + brush[:, :split] * 0.16 + n2[:, :split] * 0.14

    # Corrugated dark rubber / braided cable zone
    yy = np.linspace(0.0, 1.0, S, dtype=np.float32)[:, None]
    xx = np.linspace(0.0, 1.0, S - split, dtype=np.float32)[None, :]
    rib = 0.5 + 0.5 * np.sin(yy * math.pi * 92.0)
    braid = 0.5 + 0.5 * np.sin((yy * 46.0 + xx * 18.0) * math.pi) * np.sin((yy * 46.0 - xx * 18.0) * math.pi)
    rb = 16.0 + rib * 15.0 + braid * 8.0 + n1[:, split:] * 6.0
    albedo[:, split:, 0] = rb * 0.96
    albedo[:, split:, 1] = rb * 0.98
    albedo[:, split:, 2] = rb * 1.04
    rough[:, split:] = np.clip(0.64 - rib * 0.12 + n1[:, split:] * 0.10, 0.35, 0.88)
    metal[:, split:] = 0.12
    height[:, split:] = 0.22 + rib * 0.55 + braid * 0.18

    normal = _height_to_normal(height, strength=3.0)
    ao = np.clip((0.64 + height * 0.36) * 255.0, 95, 255).astype(np.uint8)
    orm = np.stack([
        ao,
        (np.clip(rough, 0.15, 0.92) * 255.0).astype(np.uint8),
        (np.clip(metal, 0.05, 0.98) * 255.0).astype(np.uint8),
    ], axis=-1)

    return {
        "albedo": _save_tex(np.clip(albedo, 0, 255).astype(np.uint8), "fs_bezel_albedo.jpg", quality=90),
        "normal": _save_tex(normal, "fs_bezel_normal.png", is_png=True),
        "orm": _save_tex(orm, "fs_bezel_orm.jpg", quality=90),
    }


def _gen_speaker_detail_1k():
    # u in [0.00..0.45]: Perforated dark metallic round speaker mesh (Ref 1!)
    # u in [0.45..0.75]: Fine dark vertical louvered slats (bottom dome bar & sub-dash grille)
    # u in [0.75..1.00]: Static glowing micro pin-LEDs & backlit caution switch icons
    #   v in [0.00..0.25]: Bright emerald green LED (Blender v = 1 - py/S -> bottom of image)
    #   v in [0.25..0.50]: Bright crimson red LED
    #   v in [0.50..0.75]: Warm amber-gold LED
    #   v in [0.75..1.00]: Warm white/amber triangle caution key trim
    S = 1024
    u1 = int(S * 0.45)
    u2 = int(S * 0.75)

    alb_im = Image.new("RGB", (S, S), (22, 24, 28))
    h_im = Image.new("L", (S, S), 190)
    emi_im = Image.new("RGB", (S, S), (0, 0, 0))

    ad = ImageDraw.Draw(alb_im)
    hd = ImageDraw.Draw(h_im)
    ed = ImageDraw.Draw(emi_im)

    # Zone 1: Hexagonal perforated speaker grille mesh (razor-sharp high-contrast dark steel!)
    ad.rectangle([0, 0, u1, S], fill=(78, 82, 88))
    hd.rectangle([0, 0, u1, S], fill=225)
    pitch_x = 28
    pitch_y = 24
    rad = 9
    for row_i, py in enumerate(range(12, S, pitch_y)):
        x_off = (pitch_x // 2) if (row_i % 2 == 1) else 0
        for px in range(10 + x_off, u1 - 10, pitch_x):
            # Subtle bright chamfer rim + deep pitch-black recessed speaker perforation hole
            ad.ellipse([px - rad - 2, py - rad - 2, px + rad + 2, py + rad + 2], fill=(104, 108, 116))
            ad.ellipse([px - rad, py - rad, px + rad, py + rad], fill=(3, 4, 5))
            hd.ellipse([px - rad, py - rad, px + rad, py + rad], fill=8)

    # Zone 2: Fine dark vertical louvers for bottom dome bar & sub-dash center grille
    ad.rectangle([u1, 0, u2, S], fill=(24, 26, 30))
    hd.rectangle([u1, 0, u2, S], fill=195)
    for lx in range(u1 + 4, u2 - 2, 10):
        ad.rectangle([lx, 0, lx + 4, S], fill=(8, 9, 11))
        ad.rectangle([lx + 5, 0, lx + 7, S], fill=(38, 40, 46))
        hd.rectangle([lx, 0, lx + 4, S], fill=28)

    # Zone 3: Emissive micro pin-LEDs & caution switch trim (note PIL y=0 is Blender v=1.0!)
    # PIL y in [0..256] -> Blender v in [0.75..1.00]: Warm-amber triangle caution key trim
    ad.rectangle([u2, 0, S, 256], fill=(52, 46, 40))
    ed.rectangle([u2, 0, S, 256], fill=(255, 170, 58))
    # PIL y in [256..512] -> Blender v in [0.50..0.75]: Warm amber-gold pin LED
    ad.rectangle([u2, 256, S, 512], fill=(255, 190, 48))
    ed.rectangle([u2, 256, S, 512], fill=(255, 165, 28))
    # PIL y in [512..768] -> Blender v in [0.25..0.50]: Bright crimson red pin LED
    ad.rectangle([u2, 512, S, 768], fill=(255, 58, 38))
    ed.rectangle([u2, 512, S, 768], fill=(255, 42, 24))
    # PIL y in [768..1024] -> Blender v in [0.00..0.25]: Bright emerald green pin LED
    ad.rectangle([u2, 768, S, S], fill=(58, 255, 96))
    ed.rectangle([u2, 768, S, S], fill=(42, 248, 86))

    h_arr = np.asarray(h_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    normal = _height_to_normal(h_arr, strength=3.5)

    rough = np.full((S, S), 0.44, dtype=np.float32)
    metal = np.full((S, S), 0.65, dtype=np.float32)
    rough[:, :u1] = np.where(h_arr[:, :u1] < 0.35, 0.92, 0.38)
    metal[:, :u1] = np.where(h_arr[:, :u1] < 0.35, 0.08, 0.78)
    rough[:, u1:u2] = 0.56
    metal[:, u1:u2] = 0.35
    rough[:, u2:] = 0.22
    metal[:, u2:] = 0.08

    ao = np.clip((0.28 + h_arr * 0.72) * 255.0, 40, 255).astype(np.uint8)
    orm = np.stack([ao, (rough * 255.0).astype(np.uint8), (metal * 255.0).astype(np.uint8)], axis=-1)

    return {
        "albedo": _save_tex(np.asarray(alb_im, dtype=np.uint8), "fs_detail_albedo.jpg", quality=92),
        "normal": _save_tex(normal, "fs_detail_normal.png", is_png=True),
        "orm": _save_tex(orm, "fs_detail_orm.jpg", quality=90),
        "emissive": _save_tex(np.asarray(emi_im, dtype=np.uint8), "fs_detail_emissive.jpg", quality=92),
    }


def _gen_hull_armor_1k():
    # Kuat Systems Firespray-31 dark weathered olive-charcoal & slate interior/exterior armor
    S = 1024
    n1 = _fbm_noise(S, S, 5, seed=521)
    n2 = _fbm_noise(S, S, 4, seed=541)
    wear = np.clip((n2 - 0.56) * 2.4, 0.0, 1.0)

    r = 44.0 + n1 * 18.0 + wear * 54.0
    g = 48.0 + n1 * 18.0 + wear * 52.0
    b = 46.0 + n1 * 16.0 + wear * 50.0
    alb = np.stack([np.clip(r, 12, 180), np.clip(g, 12, 180), np.clip(b, 12, 180)], axis=-1).astype(np.uint8)

    alb_im = Image.fromarray(alb)
    h_im = Image.new("L", (S, S), 185)
    ad = ImageDraw.Draw(alb_im)
    hd = ImageDraw.Draw(h_im)
    for x in range(0, S, 256):
        ad.line([(x, 0), (x, S)], fill=(18, 20, 22), width=4)
        hd.line([(x, 0), (x, S)], fill=45, width=4)
    for y in range(0, S, 256):
        ad.line([(0, y), (S, y)], fill=(18, 20, 22), width=4)
        hd.line([(0, y), (S, y)], fill=45, width=4)

    h_arr = np.asarray(h_im.filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32) / 255.0 + n1 * 0.14
    normal = _height_to_normal(h_arr, strength=2.6)
    ao = np.clip((0.68 + h_arr * 0.32) * 255.0, 95, 255).astype(np.uint8)
    rough = np.clip((0.56 + n1 * 0.20 - wear * 0.24) * 255.0, 55, 230).astype(np.uint8)
    metal = np.clip((0.36 + wear * 0.52) * 255.0, 40, 235).astype(np.uint8)
    orm = np.stack([ao, rough, metal], axis=-1)

    return {
        "albedo": _save_tex(np.asarray(alb_im, dtype=np.uint8), "fs_hull_albedo.jpg", quality=90),
        "normal": _save_tex(normal, "fs_hull_normal.png", is_png=True),
        "orm": _save_tex(orm, "fs_hull_orm.jpg", quality=90),
    }


def _gen_hud_diagnostic_512():
    # Exact DICE Battlefront Slave I DEEP CRIMSON-RED & FIERY BURNT-ORANGE diagnostic preview!
    # Tuned for AgX Punchy so emissive scopes stay rich crimson-orange over near-black CRT glass.
    S = 512
    im = Image.new("RGB", (S, S), (6, 2, 1))
    d = ImageDraw.Draw(im)
    f12 = _load_pil_font(12)
    f10 = _load_pil_font(10)

    crm = (255, 28, 2)      # DICE deep vivid crimson-orange
    red = (238, 10, 2)      # deep blood-crimson red
    amb = (255, 76, 4)      # fiery burnt amber-orange
    hot = (255, 148, 18)    # hot core highlight (stays rich fiery orange under AgX!)
    dim = (66, 9, 2)        # subtle glowing crimson grid
    bg_c = (7, 1, 0)        # jet-black crimson CRT glass cavity
    grn = (26, 248, 48)     # crisp emerald micro-LED green
    yel = (242, 206, 12)    # warm amber-yellow micro-LED

    # 1. main_radar (16, 16, 196, 196) - Center Main Vertical Targeting Column / Radar Scope (Ref 1!)
    x0, y0, x1, y1 = HUD_RECTS["main_radar"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    r = (x1 - x0) // 2 - 4
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=bg_c, outline=crm, width=3)
    d.ellipse([cx - r + 10, cy - r + 10, cx + r - 10, cy + r - 10], outline=dim, width=2)
    # Subtle dark-crimson CRT horizontal scanlines across scope
    for sy in range(cy - r + 14, cy + r - 14, 6):
        dx_s = int(math.sqrt(max(0, (r - 12) ** 2 - (sy - cy) ** 2)))
        if dx_s > 6:
            d.line([(cx - dx_s, sy), (cx + dx_s, sy)], fill=(28, 5, 2), width=1)
    # Iconic Ref 1 vertical center targeting column with top/bottom crossbars & fine ticks!
    d.rectangle([cx - 34, cy - 58, cx + 34, cy - 45], fill=(42, 7, 2), outline=crm, width=2)
    for tx in range(cx - 28, cx + 30, 6):
        d.line([(tx, cy - 56), (tx, cy - 47)], fill=amb, width=2)
    d.line([(cx - 4, cy - 45), (cx - 4, cy + 44)], fill=crm, width=2)
    d.line([(cx + 4, cy - 45), (cx + 4, cy + 44)], fill=crm, width=2)
    for ty in range(cy - 38, cy + 40, 9):
        d.line([(cx - 10, ty), (cx + 10, ty)], fill=amb, width=1)
    # Bottom tiered base bracket
    d.rectangle([cx - 26, cy + 44, cx + 26, cy + 54], outline=crm, width=2)
    d.rectangle([cx - 40, cy + 54, cx + 40, cy + 63], outline=amb, width=2)
    # Subtle glass glint left of targeting column (Ref 1!)
    d.ellipse([cx - 35, cy - 6, cx - 23, cy + 6], fill=(95, 22, 6))
    d.ellipse([cx - 32, cy - 3, cx - 26, cy + 3], fill=hot)

    # 2. vitals_scope (208, 16, 368, 176) - Lower-Left Crimson Shield Ring & Ship Wireframe (Ref 1!)
    x0, y0, x1, y1 = HUD_RECTS["vitals_scope"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    r = (x1 - x0) // 2 - 4
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(16, 2, 1), outline=red, width=3)
    # Thick glowing deep-crimson outer shield ring (Ref 1 & Ref 2!)
    d.ellipse([cx - r + 7, cy - r + 7, cx + r - 7, cy + r - 7], outline=(196, 14, 6), width=15)
    d.ellipse([cx - r + 15, cy - r + 15, cx + r - 15, cy + r - 15], outline=crm, width=2)
    # Cardinal ring notch ticks
    for a_deg in (0, 90, 180, 270):
        a = math.radians(a_deg)
        d.line([
            (cx + math.cos(a) * (r - 26), cy + math.sin(a) * (r - 26)),
            (cx + math.cos(a) * (r - 3), cy + math.sin(a) * (r - 3)),
        ], fill=bg_c, width=6)
    # Center glowing ship silhouette wireframe with side stabilizer wings!
    d.ellipse([cx - 16, cy - 12, cx + 16, cy + 12], fill=(96, 12, 4), outline=amb, width=2)
    d.polygon([(cx - 40, cy - 10), (cx - 16, cy - 6), (cx - 16, cy + 6), (cx - 40, cy + 10)], fill=crm, outline=hot)
    d.polygon([(cx + 40, cy - 10), (cx + 16, cy - 6), (cx + 16, cy + 6), (cx + 40, cy + 10)], fill=crm, outline=hot)
    d.ellipse([cx - 7, cy - 7, cx + 7, cy + 7], fill=hot)
    d.line([(cx - 46, cy - 14), (cx - 46, cy + 14)], fill=amb, width=2)
    d.line([(cx + 46, cy - 14), (cx + 46, cy + 14)], fill=amb, width=2)

    # 3. drum_scope (376, 16, 504, 144) - Left Cantilevered Drum Targeting Scope (Ref 1 & Ref 2!)
    x0, y0, x1, y1 = HUD_RECTS["drum_scope"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    r = (x1 - x0) // 2 - 4
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(22, 4, 1), outline=amb, width=3)
    # Split left/right tactical targeting arcs + glowing amber crosshairs (exact Ref 1!)
    d.arc([cx - r + 10, cy - r + 10, cx + r - 10, cy + r - 10], start=210, end=150, fill=crm, width=3)
    d.arc([cx - r + 24, cy - r + 24, cx + r - 24, cy + r - 24], start=300, end=60, fill=amb, width=3)
    d.arc([cx - r + 24, cy - r + 24, cx + r - 24, cy + r - 24], start=120, end=240, fill=amb, width=3)
    d.line([(cx - r + 8, cy), (cx + r - 8, cy)], fill=crm, width=2)
    d.line([(cx, cy - r + 8), (cx, cy + r - 8)], fill=crm, width=2)
    for k in range(-3, 4):
        if k != 0:
            d.line([(cx + k * 12, cy - 6), (cx + k * 12, cy + 6)], fill=amb, width=2)
            d.line([(cx - 6, cy + k * 12), (cx + 6, cy + k * 12)], fill=amb, width=2)
    for (qx, qy) in [(-24, -18), (-28, 16), (22, -20), (24, 18), (-14, 30)]:
        d.line([(cx + qx - 4, cy + qy), (cx + qx + 4, cy + qy)], fill=hot, width=1)
        d.line([(cx + qx, cy + qy - 4), (cx + qx, cy + qy + 4)], fill=hot, width=1)
    d.ellipse([cx - 9, cy - 9, cx + 9, cy + 9], fill=amb, outline=hot, width=2)

    # 4. left_matrix (376, 154, 504, 250) - Outer-Left Angled Deep Burnt-Orange Matrix Screen (Ref 1!)
    x0, y0, x1, y1 = HUD_RECTS["left_matrix"]
    d.rectangle([x0, y0, x1, y1], fill=(26, 6, 1), outline=amb, width=3)
    for gy in range(y0 + 18, y1 - 16):
        dist = abs(gy - (y0 + y1) * 0.5) / ((y1 - y0) * 0.5)
        boost = max(0.0, 1.0 - dist * 1.35)
        col_g = (int(26 + boost * 135), int(6 + boost * 40), int(1 + boost * 4))
        d.line([(x0 + 4, gy), (x1 - 4, gy)], fill=col_g, width=1)
    d.rectangle([x0 + 8, y0 + 8, x1 - 8, y0 + 20], fill=(86, 20, 3), outline=amb, width=1)
    for ry in (y0 + 36, y0 + 54, y0 + 72):
        for rx in range(x0 + 14, x1 - 10, 16):
            d.line([(rx - 3, ry), (rx + 3, ry)], fill=hot, width=1)
            d.line([(rx, ry - 3), (rx, ry + 3)], fill=hot, width=1)
    d.rectangle([x0 + 8, y1 - 14, x1 - 8, y1 - 7], fill=crm)

    # 5. top_heat_bar (16, 206, 256, 266) - Top-Center Wide Weapon Heat / Status Bar (Ref 1!)
    x0, y0, x1, y1 = HUD_RECTS["top_heat_bar"]
    d.rectangle([x0, y0, x1, y1], fill=(14, 2, 1), outline=crm, width=2)
    d.line([(x0 + 14, y0 + 16), (x1 - 54, y0 + 16)], fill=crm, width=2)
    d.line([(x1 - 54, y0 + 16), (x1 - 44, y0 + 28)], fill=crm, width=2)
    for seg in range(18):
        sx = x0 + 14 + seg * 9
        col_s = amb if seg < 12 else (crm if seg < 15 else dim)
        d.rectangle([sx, y0 + 30, sx + 6, y1 - 10], fill=col_s)
    for bi in range(3):
        by = y0 + 12 + bi * 14
        d.rectangle([x1 - 36, by, x1 - 12, by + 10], fill=hot if bi == 1 else amb)

    # 6. attitude_dial (264, 186, 368, 290) - Upper-Left Small Circular Attitude Dial (Ref 1!)
    x0, y0, x1, y1 = HUD_RECTS["attitude_dial"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    r = (x1 - x0) // 2 - 4
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=bg_c, outline=crm, width=3)
    for a_deg in range(0, 360, 20):
        a = math.radians(a_deg)
        d.line([
            (cx + math.cos(a) * (r - 11), cy + math.sin(a) * (r - 11)),
            (cx + math.cos(a) * (r - 4), cy + math.sin(a) * (r - 4)),
        ], fill=amb, width=2)
    d.line([(cx - 30, cy - 16), (cx + 30, cy + 16)], fill=hot, width=3)
    d.line([(cx - 16, cy + 24), (cx + 16, cy - 24)], fill=crm, width=2)
    d.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=crm, outline=hot, width=2)

    # 7. upper_right_dial (16, 278, 112, 374) - Upper-Right Small Crimson Ring Dial (Ref 1!)
    x0, y0, x1, y1 = HUD_RECTS["upper_right_dial"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    r = (x1 - x0) // 2 - 4
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(24, 3, 1), outline=red, width=4)
    d.ellipse([cx - r + 10, cy - r + 10, cx + r - 10, cy + r - 10], outline=crm, width=5)
    d.ellipse([cx - 18, cy - 18, cx + 18, cy + 18], fill=(14, 2, 1), outline=amb, width=2)
    d.text((cx - 5, cy - 7), "4", fill=hot, font=f12)

    # 8. mid_right_gauge (122, 278, 218, 374) - Mid-Right Ribbed Crimson Gauge (Ref 1!)
    x0, y0, x1, y1 = HUD_RECTS["mid_right_gauge"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    r = (x1 - x0) // 2 - 4
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(24, 4, 1), outline=crm, width=4)
    d.ellipse([cx - r + 10, cy - r + 10, cx + r - 10, cy + r - 10], fill=(12, 2, 1), outline=amb, width=2)
    for k in range(-4, 5):
        off = k * 7
        d.line([(cx - 24, cy + off - 10), (cx + 24, cy + off + 10)], fill=crm if k % 2 == 0 else amb, width=3)

    # 9 & 10. seismic_tile_dome & seismic_tile_subdash - Amber Seismic Charge Icon Tiles (Ref 1!)
    for key in ("seismic_tile_dome", "seismic_tile_subdash"):
        x0, y0, x1, y1 = HUD_RECTS[key]
        d.rectangle([x0, y0, x1, y1], fill=(22, 5, 1), outline=amb, width=3)
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
        d.line([(x0 + 16, y0 + 16), (x1 - 16, y1 - 16)], fill=amb, width=10)
        d.line([(x0 + 16, y0 + 16), (x1 - 16, y1 - 16)], fill=(40, 10, 2), width=5)
        d.ellipse([x0 + 12, y1 - 28, x0 + 30, y1 - 10], outline=hot, width=2)
        d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=hot)
        for dx_p in (-14, 0, 14):
            d.ellipse([cx + dx_p - 2, cy + dx_p - 2, cx + dx_p + 2, cy + dx_p + 2], fill=hot)

    # 11. subdash_status (428, 264, 504, 376) - Sub-dash dual vertical telemetry pips
    x0, y0, x1, y1 = HUD_RECTS["subdash_status"]
    d.rectangle([x0, y0, x1, y1], fill=(8, 12, 18), outline=(42, 120, 215), width=2)
    for row_i in range(4):
        ry = y0 + 14 + row_i * 24
        d.rectangle([x0 + 12, ry, x0 + 32, ry + 14], fill=(64, 175, 255) if row_i < 3 else amb)
        d.rectangle([x0 + 42, ry, x1 - 12, ry + 14], fill=grn if row_i % 2 == 0 else (46, 130, 220))

    # 12-15. Four Bottom Louvered-Bar Micro-LED Windows (exact Ref 1!)
    def _draw_led_strip(key, n_segs, colors):
        x0, y0, x1, y1 = HUD_RECTS[key]
        d.rectangle([x0, y0, x1, y1], fill=(8, 10, 8), outline=(38, 42, 38), width=2)
        pad = 6
        w_tot = (x1 - x0) - pad * 2
        step_x = w_tot / float(n_segs)
        for i in range(n_segs):
            sx0 = int(x0 + pad + i * step_x + 2)
            sx1 = int(x0 + pad + (i + 1) * step_x - 2)
            col = colors[i] if i < len(colors) else (16, 26, 18)
            d.rectangle([sx0, y0 + 7, sx1, y1 - 7], fill=col)

    _draw_led_strip("led_bar_1", 9, [(18, 42, 18)] * 6 + [(32, 82, 26), yel, (255, 165, 18)])
    _draw_led_strip("led_bar_2", 6, [(20, 52, 22), grn, grn, grn, (34, 96, 36), (18, 38, 20)])
    _draw_led_strip("led_bar_3", 4, [(38, 10, 8), red, (76, 14, 8), (28, 8, 6)])
    _draw_led_strip("led_bar_4", 5, [(18, 44, 20), grn, grn, (36, 102, 38), (18, 36, 20)])

    _ = f10
    path = os.path.join(TEX_DIR, "firespray_hud_diagnostic.png")
    im.save(path, format="PNG")
    return path


# ==============================================================================
# 2. BLENDER 5.3.1 MATERIAL FACTORY (Strict Naming & Packed PBR Textures)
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
    out.location = (520, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (180, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    alb_tex = nt.nodes.new("ShaderNodeTexImage")
    alb_tex.location = (-380, 260)
    alb_tex.image = _load_packed_image(tex_paths["albedo"], "sRGB")
    nt.links.new(alb_tex.outputs["Color"], bsdf.inputs["Base Color"])

    orm_tex = nt.nodes.new("ShaderNodeTexImage")
    orm_tex.location = (-460, -40)
    orm_tex.image = _load_packed_image(tex_paths["orm"], "Non-Color")
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-160, -40)
    nt.links.new(orm_tex.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    if "normal" in tex_paths:
        nrm_tex = nt.nodes.new("ShaderNodeTexImage")
        nrm_tex.location = (-460, -340)
        nrm_tex.image = _load_packed_image(tex_paths["normal"], "Non-Color")
        nrm_map = nt.nodes.new("ShaderNodeNormalMap")
        nrm_map.location = (-120, -340)
        nrm_map.inputs["Strength"].default_value = normal_strength
        nt.links.new(nrm_tex.outputs["Color"], nrm_map.inputs["Color"])
        nt.links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])

    if "emissive" in tex_paths and emissive_strength > 0.0:
        emi_tex = nt.nodes.new("ShaderNodeTexImage")
        emi_tex.location = (-460, -620)
        emi_tex.image = _load_packed_image(tex_paths["emissive"], "sRGB")
        nt.links.new(emi_tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emissive_strength

    if coat_weight > 0.0:
        bsdf.inputs["Coat Weight"].default_value = coat_weight
        bsdf.inputs["Coat Roughness"].default_value = coat_rough

    return mat


def _build_all_materials():
    mats = {}
    mats["cast_iron"] = _make_pbr_mat(
        "Firespray_Cast_Iron", _gen_cast_iron_2k(), normal_strength=0.95
    )
    mats["bezel"] = _make_pbr_mat(
        "Firespray_Bezel_Gunmetal", _gen_bezel_gunmetal_1k(), normal_strength=1.0
    )
    mats["detail"] = _make_pbr_mat(
        "Firespray_Speaker_Detail", _gen_speaker_detail_1k(),
        normal_strength=1.15, emissive_strength=3.4
    )
    mats["hull"] = _make_pbr_mat(
        "Firespray_Hull_Armor", _gen_hull_armor_1k(), normal_strength=0.90
    )

    # ONLY material with "glass" / "canopy" / "window"!
    gmat = bpy.data.materials.new(name="Firespray_Canopy_Glass")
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
    g_bsdf.inputs["Base Color"].default_value = (0.72, 0.84, 0.94, 1.0)
    g_bsdf.inputs["Metallic"].default_value = 0.04
    g_bsdf.inputs["Roughness"].default_value = 0.035
    g_bsdf.inputs["IOR"].default_value = 1.48
    g_bsdf.inputs["Alpha"].default_value = 0.08
    g_bsdf.inputs["Coat Weight"].default_value = 0.92
    g_bsdf.inputs["Coat Roughness"].default_value = 0.03
    nt.links.new(g_bsdf.outputs["BSDF"], g_out.inputs["Surface"])
    mats["glass"] = gmat

    # ONLY material with "hud"! Strictly OPAQUE (zero alpha link, DITHERED/OPAQUE)!
    hmat = bpy.data.materials.new(name="Firespray_cockpit-HUD")
    if hmat.node_tree is None:
        hmat.use_nodes = True
    try:
        hmat.blend_method = "OPAQUE"
    except Exception:
        pass
    try:
        hmat.surface_render_method = "DITHERED"
    except Exception:
        pass
    nt = hmat.node_tree
    nt.nodes.clear()
    h_out = nt.nodes.new("ShaderNodeOutputMaterial")
    h_bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    h_tex = nt.nodes.new("ShaderNodeTexImage")
    h_tex.image = _load_packed_image(_gen_hud_diagnostic_512(), "sRGB")
    nt.links.new(h_tex.outputs["Color"], h_bsdf.inputs["Base Color"])
    nt.links.new(h_tex.outputs["Color"], h_bsdf.inputs["Emission Color"])
    h_bsdf.inputs["Emission Strength"].default_value = 1.90
    h_bsdf.inputs["Roughness"].default_value = 0.30
    h_bsdf.inputs["Metallic"].default_value = 0.02
    if "Specular IOR Level" in h_bsdf.inputs:
        h_bsdf.inputs["Specular IOR Level"].default_value = 0.16
    h_bsdf.inputs["Coat Weight"].default_value = 0.10
    h_bsdf.inputs["Coat Roughness"].default_value = 0.22
    nt.links.new(h_bsdf.outputs["BSDF"], h_out.inputs["Surface"])
    mats["hud"] = hmat

    return mats


# ==============================================================================
# 3. BMESH GEOMETRY HELPERS (High-Res Beveled, Smooth Curves, Clean UVs)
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


def _assign_const_uv(bm, faces, u, v):
    uv_layer = bm.loops.layers.uv.verify()
    for f in faces:
        for lp in f.loops:
            lp[uv_layer].uv = (u, v)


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


def _basis_mat(center, right, up, normal):
    # Columns: right (X), up (Y), normal (Z)
    m = Matrix((
        (right.x, up.x, normal.x, center.x),
        (right.y, up.y, normal.y, center.y),
        (right.z, up.z, normal.z, center.z),
        (0.0, 0.0, 0.0, 1.0),
    ))
    return m


def _add_bevel_box_frame(bm, center, right, up, normal, size_xyz, bevel_w=0.004, bevel_segs=2,
                         mat_idx=0, uv_rect=None, uv_scale=2.0):
    prev_faces = set(bm.faces)
    mat = _basis_mat(Vector(center), right.normalized(), up.normalized(), normal.normalized())
    scale_m = Matrix.Diagonal((size_xyz[0], size_xyz[1], size_xyz[2], 1.0))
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
        _apply_box_uv(bm, scale=uv_scale, faces=faces)
    return faces


def _add_bevel_box(bm, center, size, rot_euler=(0.0, 0.0, 0.0), bevel_w=0.006, bevel_segs=2,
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
        _apply_box_uv(bm, scale=uv_scale, faces=faces)
    return faces


def _add_cylinder(bm, p0, p1, r0, r1=None, segs=24, cap=True, bevel_caps=0.002, mat_idx=0,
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
        bc = min(bevel_caps, r0 * 0.32, r1 * 0.32)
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
        _apply_box_uv(bm, scale=uv_scale, faces=faces)
    return faces


def _add_lathe_ring(bm, center, right, up, normal, profile_rz, segs=36, closed=True,
                    mat_idx=0, uv_rect=(0.0, 0.70, 0.0, 1.0), uv_scale=2.5):
    # Revolve a 2D (radius, z_along_normal) cross-section around normal!
    # Builds deep chamfered bezels, flanged scope barrels, and knurled rings cleanly.
    c = Vector(center)
    rx = right.normalized()
    uy = up.normalized()
    nz = normal.normalized()
    n_p = len(profile_rz)
    rings = []
    for rad, zz in profile_rz:
        rv = []
        for i in range(segs):
            a = 2.0 * math.pi * i / segs
            pt = c + (rx * math.cos(a) + uy * math.sin(a)) * rad + nz * zz
            rv.append(bm.verts.new(pt))
        rings.append(rv)

    faces = []
    count = n_p if closed else (n_p - 1)
    for pi in range(count):
        rA = rings[pi]
        rB = rings[(pi + 1) % n_p]
        for i in range(segs):
            ni = (i + 1) % segs
            f = bm.faces.new((rA[i], rA[ni], rB[ni], rB[i]))
            f.material_index = mat_idx
            faces.append(f)

    _apply_box_uv(bm, scale=uv_scale, u_min=uv_rect[0], u_max=uv_rect[1],
                  v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    return faces


def _add_rect_bezel(bm, center, right, up, normal, w_inner, h_inner, rim_w, depth_front,
                    depth_back=0.008, chamfer=0.003, mat_idx=0, uv_rect=(0.0, 0.70, 0.0, 1.0)):
    # Builds a recessed 4-sided chamfered rectangular bezel frame around (w_inner x h_inner)
    c = Vector(center)
    rx = right.normalized()
    uy = up.normalized()
    nz = normal.normalized()
    hw_i, hh_i = w_inner * 0.5, h_inner * 0.5
    hw_o, hh_o = hw_i + rim_w, hh_i + rim_w
    ch = min(chamfer, rim_w * 0.45, depth_front * 0.45)

    # 4 rings in (half_w, half_h, z) forming a watertight mitered bezel frame
    loop_defs = [
        (hw_o, hh_o, -depth_back),
        (hw_o, hh_o, depth_front - ch),
        (hw_o - ch, hh_o - ch, depth_front),
        (hw_i + ch, hh_i + ch, depth_front),
        (hw_i, hh_i, depth_front - ch),
        (hw_i, hh_i, -depth_back),
    ]
    corners_s = [(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)]
    rings = []
    for hw, hh, zz in loop_defs:
        rv = []
        for sx, sy in corners_s:
            pt = c + rx * (sx * hw) + uy * (sy * hh) + nz * zz
            rv.append(bm.verts.new(pt))
        rings.append(rv)

    faces = []
    n_l = len(rings)
    for li in range(n_l):
        rA = rings[li]
        rB = rings[(li + 1) % n_l]
        for ci in range(4):
            nci = (ci + 1) % 4
            f = bm.faces.new((rA[ci], rA[nci], rB[nci], rB[ci]))
            f.material_index = mat_idx
            faces.append(f)

    _apply_box_uv(bm, scale=3.2, u_min=uv_rect[0], u_max=uv_rect[1],
                  v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    return faces


def _sweep_profile(bm, centers, tangents, ups, profile_2d, closed_profile=True, cap_ends=True,
                   mat_idx=0, uv_u_scale=1.0, uv_v_scale=1.0, u_rect=(0.0, 1.0), v_rect=(0.0, 1.0)):
    n_st = len(centers)
    n_pr = len(profile_2d)
    rings = []
    arc_s = [0.0]
    for i in range(1, n_st):
        arc_s.append(arc_s[-1] + (centers[i] - centers[i - 1]).length)
    tot_s = max(arc_s[-1], 1e-5)

    perim = [0.0]
    for j in range(1, n_pr):
        dx = profile_2d[j][0] - profile_2d[j - 1][0]
        dy = profile_2d[j][1] - profile_2d[j - 1][1]
        perim.append(perim[-1] + math.hypot(dx, dy))
    tot_p = max(perim[-1], 1e-5)

    for i in range(n_st):
        t = tangents[i].normalized()
        u_raw = ups[i]
        u = u_raw - t * u_raw.dot(t)
        if u.length < 1e-6:
            u = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.9 else Vector((1.0, 0.0, 0.0))
            u = u - t * u.dot(t)
        u.normalize()
        b = t.cross(u).normalized()
        rv = []
        for px, py in profile_2d:
            pt = centers[i] + b * px + u * py
            rv.append(bm.verts.new(pt))
        rings.append(rv)

    uv_layer = bm.loops.layers.uv.verify()
    faces = []
    u0, u1 = u_rect
    v0, v1 = v_rect
    du = u1 - u0
    dv = v1 - v0

    j_count = n_pr if closed_profile else (n_pr - 1)
    for i in range(n_st - 1):
        rA, rB = rings[i], rings[i + 1]
        va = v0 + ((arc_s[i] / tot_s * uv_v_scale) % 1.0) * dv
        vb = v0 + ((arc_s[i + 1] / tot_s * uv_v_scale) % 1.0) * dv
        for j in range(j_count):
            nj = (j + 1) % n_pr
            ua = u0 + ((perim[j] / tot_p * uv_u_scale) % 1.0) * du
            ub = u0 + ((perim[nj] / tot_p * uv_u_scale) % 1.0) * du
            f = bm.faces.new((rA[j], rA[nj], rB[nj], rB[j]))
            f.material_index = mat_idx
            f.loops[0][uv_layer].uv = (ua, va)
            f.loops[1][uv_layer].uv = (ub, va)
            f.loops[2][uv_layer].uv = (ub, vb)
            f.loops[3][uv_layer].uv = (ua, vb)
            faces.append(f)

    if cap_ends and closed_profile:
        f_start = bm.faces.new(list(reversed(rings[0])))
        f_start.material_index = mat_idx
        f_end = bm.faces.new(rings[-1])
        f_end.material_index = mat_idx
        faces.extend([f_start, f_end])
        _apply_box_uv(bm, scale=2.0, u_min=u0, u_max=u1, v_min=v0, v_max=v1, faces=[f_start, f_end])

    return faces


def _add_tube_path(bm, pts, radius, segs=24, cap_ends=True, mat_idx=0, u_rect=(0.0, 0.70), v_rect=(0.0, 1.0)):
    pts_v = [Vector(p) for p in pts]
    n = len(pts_v)
    tangs = []
    ups = []
    for i in range(n):
        if i == 0:
            t = pts_v[1] - pts_v[0]
        elif i == n - 1:
            t = pts_v[-1] - pts_v[-2]
        else:
            t = pts_v[i + 1] - pts_v[i - 1]
        t = t.normalized()
        tangs.append(t)
        ref = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.90 else Vector((0.0, 1.0, 0.0))
        ups.append(ref)
    prof = [(radius * math.cos(2.0 * math.pi * k / segs),
             radius * math.sin(2.0 * math.pi * k / segs)) for k in range(segs)]
    return _sweep_profile(
        bm, pts_v, tangs, ups, prof, closed_profile=True, cap_ends=cap_ends,
        mat_idx=mat_idx, uv_u_scale=1.0, uv_v_scale=2.5, u_rect=u_rect, v_rect=v_rect
    )


def _catmull_rom(ctrl_pts, samples_per_seg=8):
    pts = [Vector(p) for p in ctrl_pts]
    n = len(pts)
    if n < 2:
        return pts
    ext = [pts[0] + (pts[0] - pts[1])] + pts + [pts[-1] + (pts[-1] - pts[-2])]
    out = []
    for i in range(n - 1):
        p0, p1, p2, p3 = ext[i], ext[i + 1], ext[i + 2], ext[i + 3]
        steps = samples_per_seg
        for s in range(steps):
            t = s / float(steps)
            t2 = t * t
            t3 = t2 * t
            pt = 0.5 * (
                (2.0 * p1)
                + (-p0 + p2) * t
                + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
                + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
            )
            out.append(pt)
    out.append(pts[-1])
    return out


# ==============================================================================
# 4. SEMICIRCULAR CAST-IRON HOODED DOME BINNACLE & GRAB RAILS (Ref 1 & Ref 2!)
# ==============================================================================

def _build_dome_hood_and_rails(mats):
    # Materials: 0 = cast_iron, 1 = bezel, 2 = detail (for louvers/speaker cavity)
    bm = bmesh.new()
    arch_segs = 48

    # 1. Multi-layered rolled matte-black semicircular hood visor shroud (>= 64 arch segs!)
    # Swept along semicircular arch angle theta in [0 .. pi] (right=0 -> top=pi/2 -> left=pi)
    # Cross-section in (dr_radial, dz_along_dome_normal):
    #   Outer rolled visor lip protrudes +0.044m at apex, tapering to +0.028m at bottom corners,
    #   and curves smoothly forward (-depth = -0.18m) & slightly down into the forward coaming!
    hood_rings = []
    for i in range(arch_segs + 1):
        th = math.pi * i / float(arch_segs)
        ct, st = math.cos(th), math.sin(th)
        # Small top-center alignment notch right at 12:00 (th near pi/2, Ref 1!)
        notch_dip = 0.0
        if abs(th - math.pi * 0.5) < 0.036:
            notch_dip = 0.0075

        overhang = 0.028 + 0.017 * (st ** 0.75) - notch_dip
        # Profile points: (radius_from_dome_origin, depth_along_dome_normal, forward_drop_z)
        # Watertight closed shell loop around the arch thickness
        prof_pts = [
            (R_FACE - 0.002, -0.014, 0.0),                        # inner rear seating against faceplate
            (R_FACE + 0.001, overhang - 0.014, 0.0),              # inner visor tunnel wall
            (R_FACE + 0.007, overhang - 0.003, 0.0),              # inner lip bevel
            (R_FACE + 0.015, overhang + 0.002, 0.0),              # front lip peak
            (R_HOOD_OUT - 0.005, overhang - 0.002, 0.0),          # rolled outer rim top
            (R_HOOD_OUT + 0.002, overhang - 0.014, 0.0),          # rolled outer rim shoulder
            (R_HOOD_OUT + 0.005, -0.015, -0.006 * st),            # mid cowl flank
            (R_HOOD_OUT - 0.006, -0.085, -0.022 * st),            # sloping forward dome cowl back
            (R_HOOD_OUT - 0.036, -0.175, -0.046 * st),            # nose cowl taper (stays below apex!)
            (R_FACE - 0.012, -0.175, -0.046 * st),                # inner cowl back closing
        ]
        rv = []
        for rad, dep, dz_drop in prof_pts:
            pt = (
                DOME_ORIGIN
                + DOME_RIGHT * (ct * rad)
                + DOME_UP * (st * rad)
                + DOME_NORMAL * dep
                + Vector((0.0, 0.0, dz_drop))
            )
            rv.append(bm.verts.new(pt))
        hood_rings.append(rv)

    n_p = len(hood_rings[0])
    hood_faces = []
    for i in range(arch_segs):
        rA, rB = hood_rings[i], hood_rings[i + 1]
        for j in range(n_p):
            nj = (j + 1) % n_p
            f = bm.faces.new((rA[j], rA[nj], rB[nj], rB[j]))
            f.material_index = 0
            hood_faces.append(f)
    # Cap both bottom ends of the arch cleanly
    for end_r, rev in [(hood_rings[0], True), (hood_rings[-1], False)]:
        f = bm.faces.new(list(reversed(end_r)) if rev else end_r)
        f.material_index = 0
        hood_faces.append(f)
    _apply_box_uv(bm, scale=2.2, faces=hood_faces)

    # Secondary inner dark chamfered accent rim step hugging the faceplate (Ref 1!)
    rim_rings = []
    for i in range(arch_segs + 1):
        th = math.pi * i / float(arch_segs)
        ct, st = math.cos(th), math.sin(th)
        sub_prof = [
            (R_FACE - 0.012, 0.000),
            (R_FACE - 0.009, 0.009),
            (R_FACE + 0.002, 0.009),
            (R_FACE + 0.002, -0.006),
        ]
        rv = []
        for rad, dep in sub_prof:
            pt = DOME_ORIGIN + DOME_RIGHT * (ct * rad) + DOME_UP * (st * rad) + DOME_NORMAL * dep
            rv.append(bm.verts.new(pt))
        rim_rings.append(rv)
    rim_faces = []
    for i in range(arch_segs):
        rA, rB = rim_rings[i], rim_rings[i + 1]
        for j in range(4):
            nj = (j + 1) % 4
            f = bm.faces.new((rA[j], rA[nj], rB[nj], rB[j]))
            f.material_index = 1
            rim_faces.append(f)
    _apply_box_uv(bm, scale=3.0, u_min=0.0, u_max=0.70, faces=rim_faces)

    # 2. Recessed Semicircular Armored Faceplate (with solid backing & crisp perimeter)
    # Built as a smooth 64-seg semicircle disc slightly recessed at depth = 0.0
    v_center = bm.verts.new(dome_pt(0.0, 0.04, 0.0))
    v_center_bk = bm.verts.new(dome_pt(0.0, 0.04, -0.035))
    fp_front = []
    fp_back = []
    for i in range(arch_segs + 1):
        th = math.pi * i / float(arch_segs)
        ct, st = math.cos(th), math.sin(th)
        fp_front.append(bm.verts.new(dome_pt(ct * 1.005, st * 1.005, 0.0)))
        fp_back.append(bm.verts.new(dome_pt(ct * 1.005, st * 1.005, -0.035)))
    fp_faces = []
    for i in range(arch_segs):
        f1 = bm.faces.new((v_center, fp_front[i], fp_front[i + 1]))
        f1.material_index = 0
        f2 = bm.faces.new((v_center_bk, fp_back[i + 1], fp_back[i]))
        f2.material_index = 0
        fp_faces.extend([f1, f2])
    # Bottom chord closing strip
    f_bot = bm.faces.new((fp_front[0], fp_back[0], fp_back[-1], fp_front[-1]))
    f_bot.material_index = 0
    fp_faces.append(f_bot)
    _apply_box_uv(bm, scale=2.8, faces=fp_faces)

    # 3. Sculpted Panel Divider Ribs & Stepped Relief Bays on Faceplate (exact Ref 1!)
    # Left & Right vertical angled divider ribs framing the recessed center bay
    for sx in (-1.0, 1.0):
        # Vertical rib from bottom louvered bar up to top arch near u = +-0.31
        rib_u = sx * 0.305
        _add_bevel_box_frame(
            bm, dome_pt(rib_u, 0.50, 0.004), DOME_RIGHT, DOME_UP, DOME_NORMAL,
            (0.006, 0.165, 0.009), bevel_w=0.0018, bevel_segs=2, mat_idx=0, uv_scale=3.0
        )
        # Small upper-outer diagonal seam rib flanking the side zones
        _add_bevel_box_frame(
            bm, dome_pt(sx * 0.54, 0.36, 0.0025), DOME_RIGHT, DOME_UP, DOME_NORMAL,
            (0.0045, 0.095, 0.006), bevel_w=0.0012, bevel_segs=1, mat_idx=0, uv_scale=3.0
        )

    # Horizontal divider ridge separating upper instruments from the bottom louvered micro-LED strip!
    _add_bevel_box_frame(
        bm, dome_pt(0.0, 0.175, 0.0045), DOME_RIGHT, DOME_UP, DOME_NORMAL,
        (0.455, 0.007, 0.009), bevel_w=0.0018, bevel_segs=2, mat_idx=0, uv_scale=2.8
    )
    # Bottom rolled metal base lip along chord of the dome (v = 0.01)
    _add_bevel_box_frame(
        bm, dome_pt(0.0, 0.008, 0.016), DOME_RIGHT, DOME_UP, DOME_NORMAL,
        (0.515, 0.018, 0.036), bevel_w=0.004, bevel_segs=2, mat_idx=0, uv_scale=2.4
    )

    # Dark louvered bottom strip panel (u in [-0.88 .. +0.52], v in [0.025 .. 0.165]) using detail louver UV!
    _add_bevel_box_frame(
        bm, dome_pt(-0.18, 0.096, 0.0025), DOME_RIGHT, DOME_UP, DOME_NORMAL,
        (0.335, 0.031, 0.005), bevel_w=0.0012, bevel_segs=1, mat_idx=2,
        uv_rect=(0.46, 0.74, 0.0, 1.0), uv_scale=3.8
    )
    # Lower-right vertical divider separating louvered bar from seismic tile + triangle switch (Ref 1!)
    _add_bevel_box_frame(
        bm, dome_pt(0.545, 0.096, 0.0055), DOME_RIGHT, DOME_UP, DOME_NORMAL,
        (0.007, 0.036, 0.011), bevel_w=0.0018, bevel_segs=2, mat_idx=0, uv_scale=3.0
    )

    # Exposed machined hex bolts around faceplate perimeter & dome flanges
    bolt_coords = [
        (-0.84, 0.24), (-0.72, 0.52), (-0.42, 0.78),
        (0.42, 0.78), (0.72, 0.52), (0.84, 0.24),
        (-0.27, 0.85), (0.27, 0.85), (-0.86, 0.08), (0.88, 0.08),
    ]
    for (bu, bv) in bolt_coords:
        p0 = dome_pt(bu, bv, 0.000)
        p1 = dome_pt(bu, bv, 0.0048)
        _add_cylinder(bm, p0, p1, 0.0042, 0.0036, segs=6, cap=True, bevel_caps=0.0008,
                      mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0))

    # 4. Heavy Curved Tubular Steel Grab Rails Flanking Outer Dome Coaming Wings (Ref 1 & Ref 2!)
    for sx in (-1.0, 1.0):
        # Sloped cast-iron side coaming wing pad beneath each grab rail (exact Ref 1!)
        wing_c = dome_pt(sx * 1.18, 0.08, -0.028)
        _add_bevel_box_frame(
            bm, wing_c, DOME_RIGHT, DOME_UP, DOME_NORMAL,
            (0.085, 0.120, 0.042), bevel_w=0.008, bevel_segs=1, mat_idx=0, uv_scale=2.2
        )
        # Sleek curved tubular grab handle anchored into the sloped side wing (curves up beside dome!)
        rail_ctrl = [
            dome_pt(sx * 1.24, -0.01, -0.014),
            dome_pt(sx * 1.27,  0.06,  0.012),
            dome_pt(sx * 1.23,  0.20,  0.006),
            dome_pt(sx * 1.13,  0.34, -0.018),
            dome_pt(sx * 1.02,  0.40, -0.044),
        ]
        rail_pts = _catmull_rom(rail_ctrl, samples_per_seg=5)
        _add_tube_path(
            bm, rail_pts, radius=0.0082, segs=24, cap_ends=True,
            mat_idx=1, u_rect=(0.0, 0.68), v_rect=(0.0, 1.0)
        )
        for ep, ep_n in [(rail_pts[0], rail_pts[2]), (rail_pts[-1], rail_pts[-3])]:
            d_v = (ep_n - ep).normalized()
            _add_cylinder(
                bm, ep - d_v * 0.006, ep + d_v * 0.012, 0.0135, 0.0115,
                segs=24, cap=True, bevel_caps=0.0018, mat_idx=0
            )

    return _new_obj("Firespray_Dome_Hood", bm, [mats["cast_iron"], mats["bezel"], mats["detail"]], smooth=True)


# ==============================================================================
# 5. ALL 3D INSTRUMENT BEZELS, DIALS, KNOBS, SPEAKER & SWITCHES INSIDE DOME
# ==============================================================================

def _add_knurled_knob(bm, center, normal, radius=0.011, height=0.013, mat_idx=1):
    # Multi-stepped machined rotary knob with base washer, tapered waist & fluted grip cap!
    n = normal.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    rx = ref.cross(n).normalized()
    uy = n.cross(rx).normalized()

    # Washer collar + body + chamfered top cap (24 segs)
    prof = [
        (radius * 1.24, 0.0),
        (radius * 1.24, 0.0025),
        (radius * 0.92, 0.0032),
        (radius * 0.86, height * 0.52),
        (radius * 1.04, height * 0.62),
        (radius * 1.04, height * 0.92),
        (radius * 0.84, height),
        (radius * 0.35, height),
        (radius * 0.25, height - 0.0018),
    ]
    _add_lathe_ring(bm, center, rx, uy, n, prof, segs=24, closed=False,
                    mat_idx=mat_idx, uv_rect=(0.0, 0.68, 0.0, 1.0))
    # Cap center
    _add_cylinder(bm, center + n * (height - 0.002), center + n * (height - 0.0005),
                  radius * 0.35, radius * 0.30, segs=16, cap=True, bevel_caps=0.0004,
                  mat_idx=mat_idx, uv_rect=(0.0, 0.68, 0.0, 1.0))


def _add_tri_lobe_dial(bm, center, normal, radius=0.013, height=0.009, mat_idx=1):
    # Iconic Star Wars recessed tri-lobe / 3-wing circular dial cap (Ref 1 upper-left column!)
    n = normal.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    rx = ref.cross(n).normalized()
    uy = n.cross(rx).normalized()

    prof = [
        (radius * 1.15, 0.0),
        (radius * 1.15, height * 0.72),
        (radius * 0.96, height),
        (radius * 0.76, height),
        (radius * 0.72, height * 0.55),
    ]
    _add_lathe_ring(bm, center, rx, uy, n, prof, segs=24, closed=False,
                    mat_idx=mat_idx, uv_rect=(0.0, 0.68, 0.0, 1.0))
    # Center boss + 3 radial machined ribs spaced 120 deg apart!
    _add_cylinder(bm, center, center + n * (height * 0.92), radius * 0.32, radius * 0.28,
                  segs=18, cap=True, bevel_caps=0.0008, mat_idx=mat_idx, uv_rect=(0.0, 0.68, 0.0, 1.0))
    for k in range(3):
        a = math.radians(30.0 + k * 120.0)
        d_r = rx * math.cos(a) + uy * math.sin(a)
        d_u = n.cross(d_r).normalized()
        _add_bevel_box_frame(
            bm, center + d_r * (radius * 0.48) + n * (height * 0.76),
            d_r, d_u, n, (radius * 0.62, radius * 0.24, height * 0.45),
            bevel_w=0.0008, bevel_segs=1, mat_idx=mat_idx, uv_rect=(0.0, 0.68, 0.0, 1.0)
        )


def _add_shrouded_toggle(bm, center, right, up, normal, scale=1.0, mat_idx=1):
    # Sculpted curved semi-cylindrical hooded rocker / flip-toggle switch (Ref 1 mid-right row of 3!)
    c = Vector(center)
    r = 0.0095 * scale
    # Recessed mounting ring
    _add_cylinder(bm, c, c + normal * (0.003 * scale), r * 1.18, r * 1.08, segs=24,
                  cap=True, bevel_caps=0.0008, mat_idx=0)
    # Protective curved metal upper shroud/hood around toggle
    hood_segs = 14
    rings = []
    for k in range(hood_segs + 1):
        a = math.radians(-20.0 + 220.0 * k / float(hood_segs))
        ca, sa = math.cos(a), math.sin(a)
        pt_o0 = c + (right * ca + up * sa) * (r * 1.02) + normal * (0.002 * scale)
        pt_o1 = c + (right * ca + up * sa) * (r * 0.96) + normal * (0.013 * scale)
        pt_i1 = c + (right * ca + up * sa) * (r * 0.72) + normal * (0.013 * scale)
        pt_i0 = c + (right * ca + up * sa) * (r * 0.72) + normal * (0.002 * scale)
        rings.append([bm.verts.new(p) for p in (pt_o0, pt_o1, pt_i1, pt_i0)])
    faces = []
    for k in range(hood_segs):
        rA, rB = rings[k], rings[k + 1]
        for j in range(4):
            nj = (j + 1) % 4
            f = bm.faces.new((rA[j], rA[nj], rB[nj], rB[j]))
            f.material_index = mat_idx
            faces.append(f)
    _apply_box_uv(bm, scale=4.0, u_min=0.0, u_max=0.68, faces=faces)
    # Angled cylindrical toggle bat inside the shroud!
    bat_dir = (normal * 0.82 - up * 0.57).normalized()
    _add_cylinder(
        bm, c + normal * (0.002 * scale), c + normal * (0.002 * scale) + bat_dir * (0.015 * scale),
        0.0028 * scale, 0.0042 * scale, segs=16, cap=True, bevel_caps=0.0009,
        mat_idx=mat_idx, uv_rect=(0.0, 0.68, 0.0, 1.0)
    )


def _add_pin_led(bm, center, normal, radius=0.0032, uv_v_mid=0.125, mat_bezel=1, mat_led=2):
    # Tiny chrome collar + glowing pin-LED dome (green v=0.125, red v=0.375, amber v=0.625)
    c = Vector(center)
    n = normal.normalized()
    _add_cylinder(bm, c, c + n * 0.0025, radius * 1.45, radius * 1.25, segs=16, cap=True,
                  bevel_caps=0.0006, mat_idx=mat_bezel, uv_rect=(0.0, 0.68, 0.0, 1.0))
    led_faces = _add_cylinder(bm, c + n * 0.0020, c + n * 0.0045, radius, radius * 0.72,
                              segs=16, cap=True, bevel_caps=0.0009, mat_idx=mat_led)
    _assign_const_uv(bm, led_faces, 0.875, uv_v_mid)


def _add_triangle_key(bm, center, right, up, normal, size=0.018, depth=0.009, mat_body=0, mat_trim=2):
    # Sculpted 3D beveled triangular caution/weapon switch (Ref 1 lower-right dome & sub-dash!)
    c = Vector(center)
    r_b = size * 0.62
    r_t = size * 0.44
    tri_angs = [math.radians(90.0), math.radians(210.0), math.radians(330.0)]
    ring_b = [bm.verts.new(c + (right * math.cos(a) + up * math.sin(a)) * r_b) for a in tri_angs]
    ring_m = [bm.verts.new(c + (right * math.cos(a) + up * math.sin(a)) * (r_b * 0.90) + normal * (depth * 0.65)) for a in tri_angs]
    ring_t = [bm.verts.new(c + (right * math.cos(a) + up * math.sin(a)) * r_t + normal * depth) for a in tri_angs]
    body_faces = []
    for k in range(3):
        nk = (k + 1) % 3
        f1 = bm.faces.new((ring_b[k], ring_b[nk], ring_m[nk], ring_m[k]))
        f2 = bm.faces.new((ring_m[k], ring_m[nk], ring_t[nk], ring_t[k]))
        f1.material_index = mat_body
        f2.material_index = mat_body
        body_faces.extend([f1, f2])
    f_top = bm.faces.new(ring_t)
    f_top.material_index = mat_body
    body_faces.append(f_top)
    _apply_box_uv(bm, scale=4.0, faces=body_faces)

    # Subtle glowing inner triangle pip/trim on the top face (Ref 1!)
    r_glow = size * 0.24
    ring_g0 = [bm.verts.new(c + (right * math.cos(a) + up * math.sin(a)) * r_glow + normal * (depth + 0.0005)) for a in tri_angs]
    ring_g1 = [bm.verts.new(c + (right * math.cos(a) + up * math.sin(a)) * (r_glow * 0.55) + normal * (depth + 0.0008)) for a in tri_angs]
    glow_faces = []
    for k in range(3):
        nk = (k + 1) % 3
        fg = bm.faces.new((ring_g0[k], ring_g0[nk], ring_g1[nk], ring_g1[k]))
        fg.material_index = mat_trim
        glow_faces.append(fg)
    _assign_const_uv(bm, glow_faces, 0.875, 0.875)


def _build_dome_instruments(mats):
    # Materials: 0 = cast_iron, 1 = bezel, 2 = detail (speaker mesh + pin LEDs)
    bm = bmesh.new()
    hud_specs = {}  # Collected exact 3D frames for Firespray_Console_HUD!

    # 1. TOP CENTER RECESSED RECTANGULAR DISPLAY (weapon heat/status bar, Ref 1!)
    top_c = dome_pt(0.0, 0.825, 0.004)
    top_w, top_h = 0.088, 0.023
    _add_rect_bezel(
        bm, top_c, DOME_RIGHT, DOME_UP, DOME_NORMAL,
        top_w, top_h, rim_w=0.0065, depth_front=0.011, depth_back=0.006,
        chamfer=0.0022, mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0)
    )
    hud_specs["top_heat_bar"] = ("quad", top_c + DOME_NORMAL * 0.0018, DOME_RIGHT, DOME_UP, top_w, top_h)

    # 2. CENTER MAIN CIRCULAR RECESSED TARGETING SCOPE (4-bolt octagonal housing, Ref 1!)
    mid_c = dome_pt(0.0, 0.475, 0.002)
    mid_r_scr = 0.0445
    # Heavy cast-metal chamfered octagonal backplate (front face strictly at depth +0.006, BEHIND HUD disc!)
    _add_bevel_box_frame(
        bm, mid_c + DOME_NORMAL * 0.001, DOME_RIGHT, DOME_UP, DOME_NORMAL,
        (0.112, 0.120, 0.010), bevel_w=0.008, bevel_segs=1, mat_idx=0, uv_scale=2.8
    )
    for (bx, by) in [(-0.044, -0.047), (0.044, -0.047), (-0.044, 0.047), (0.044, 0.047)]:
        bp = mid_c + DOME_RIGHT * bx + DOME_UP * by
        _add_cylinder(bm, bp + DOME_NORMAL * 0.0055, bp + DOME_NORMAL * 0.0135,
                      0.0052, 0.0044, segs=6, cap=True, bevel_caps=0.001,
                      mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0))
    # Deep stepped circular bezel collar (36 smooth segs!)
    mid_prof = [
        (mid_r_scr + 0.012, 0.005),
        (mid_r_scr + 0.012, 0.017),
        (mid_r_scr + 0.007, 0.024),
        (mid_r_scr + 0.002, 0.024),
        (mid_r_scr - 0.0005, 0.016),
        (mid_r_scr - 0.001, 0.005),
    ]
    _add_lathe_ring(bm, mid_c, DOME_RIGHT, DOME_UP, DOME_NORMAL, mid_prof,
                    segs=36, closed=True, mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0))
    # HUD disc sits cleanly at +0.0110 (5 mm PROUD of backplate, 13 mm RECESSED inside deep visor collar!)
    hud_specs["main_radar"] = ("disc", mid_c + DOME_NORMAL * 0.0110, DOME_RIGHT, DOME_UP, mid_r_scr + 0.0005, 36)

    # 3. LOWER-LEFT LARGE CIRCULAR RECESSED VITALS SCOPE (cleanly above bottom louvered bar! Ref 1!)
    vit_c = dome_pt(-0.440, 0.342, 0.002)
    vit_r_scr = 0.0345
    vit_prof = [
        (vit_r_scr + 0.0105, -0.002),
        (vit_r_scr + 0.0105, 0.0115),
        (vit_r_scr + 0.0060, 0.0175),
        (vit_r_scr + 0.0018, 0.0175),
        (vit_r_scr - 0.0005, 0.0105),
        (vit_r_scr - 0.001, -0.002),
    ]
    _add_lathe_ring(bm, vit_c, DOME_RIGHT, DOME_UP, DOME_NORMAL, vit_prof,
                    segs=36, closed=True, mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0))
    hud_specs["vitals_scope"] = ("disc", vit_c + DOME_NORMAL * 0.0062, DOME_RIGHT, DOME_UP, vit_r_scr + 0.0005, 36)
    # Small horizontal stud/toggle left of vitals scope (Ref 1!)
    _add_knurled_knob(bm, dome_pt(-0.74, 0.33, 0.001), DOME_NORMAL, radius=0.0068, height=0.009, mat_idx=1)

    # 4. UPPER-LEFT SMALL CIRCULAR ATTITUDE DIAL (Ref 1!)
    att_c = dome_pt(-0.425, 0.612, 0.002)
    att_r_scr = 0.0210
    att_prof = [
        (att_r_scr + 0.0075, -0.002),
        (att_r_scr + 0.0075, 0.0095),
        (att_r_scr + 0.0038, 0.0142),
        (att_r_scr + 0.001, 0.0142),
        (att_r_scr - 0.0005, 0.0085),
        (att_r_scr - 0.001, -0.002),
    ]
    _add_lathe_ring(bm, att_c, DOME_RIGHT, DOME_UP, DOME_NORMAL, att_prof,
                    segs=24, closed=True, mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0))
    hud_specs["attitude_dial"] = ("disc", att_c + DOME_NORMAL * 0.0052, DOME_RIGHT, DOME_UP, att_r_scr + 0.0004, 24)
    # Green pin-LED & machined button stud left of attitude dial
    _add_pin_led(bm, dome_pt(-0.575, 0.60, 0.001), DOME_NORMAL, radius=0.0032, uv_v_mid=0.125)
    _add_knurled_knob(bm, dome_pt(-0.605, 0.52, 0.001), DOME_NORMAL, radius=0.0072, height=0.0085, mat_idx=1)

    # 5. CENTER-LEFT VERTICAL COLUMN OF 2 TRI-LOBE DIALS & 3 KNURLED ROTARY KNOBS (Ref 1!)
    _add_tri_lobe_dial(bm, dome_pt(-0.245, 0.770, 0.001), DOME_NORMAL, radius=0.0115, height=0.0085, mat_idx=1)
    _add_tri_lobe_dial(bm, dome_pt(-0.255, 0.672, 0.001), DOME_NORMAL, radius=0.0110, height=0.0085, mat_idx=1)
    for kv in (0.568, 0.488, 0.408):
        _add_knurled_knob(bm, dome_pt(-0.270, kv, 0.001), DOME_NORMAL, radius=0.0088, height=0.0135, mat_idx=1)
    _add_pin_led(bm, dome_pt(-0.215, 0.59, 0.001), DOME_NORMAL, radius=0.0026, uv_v_mid=0.625)

    # 6. UPPER-RIGHT TWIN SMALL CIRCULAR SCOPES (Ref 1!)
    ur_c = dome_pt(0.375, 0.655, 0.002)
    ur_r_scr = 0.0170
    ur_prof = [
        (ur_r_scr + 0.0068, -0.002),
        (ur_r_scr + 0.0068, 0.009),
        (ur_r_scr + 0.0032, 0.0135),
        (ur_r_scr + 0.001, 0.0135),
        (ur_r_scr - 0.0005, 0.0075),
        (ur_r_scr - 0.001, -0.002),
    ]
    _add_lathe_ring(bm, ur_c, DOME_RIGHT, DOME_UP, DOME_NORMAL, ur_prof,
                    segs=24, closed=True, mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0))
    hud_specs["upper_right_dial"] = ("disc", ur_c + DOME_NORMAL * 0.0048, DOME_RIGHT, DOME_UP, ur_r_scr + 0.0004, 24)

    # Green + Red status pin-LED pair next to upper-right scopes (Ref 1!)
    _add_pin_led(bm, dome_pt(0.478, 0.575, 0.001), DOME_NORMAL, radius=0.0028, uv_v_mid=0.125)
    _add_pin_led(bm, dome_pt(0.512, 0.575, 0.001), DOME_NORMAL, radius=0.0028, uv_v_mid=0.375)

    mr_c = dome_pt(0.400, 0.455, 0.002)
    mr_r_scr = 0.0185
    mr_prof = [
        (mr_r_scr + 0.0072, -0.002),
        (mr_r_scr + 0.0072, 0.0095),
        (mr_r_scr + 0.0035, 0.0140),
        (mr_r_scr + 0.001, 0.0140),
        (mr_r_scr - 0.0005, 0.0080),
        (mr_r_scr - 0.001, -0.002),
    ]
    _add_lathe_ring(bm, mr_c, DOME_RIGHT, DOME_UP, DOME_NORMAL, mr_prof,
                    segs=24, closed=True, mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0))
    hud_specs["mid_right_gauge"] = ("disc", mr_c + DOME_NORMAL * 0.0050, DOME_RIGHT, DOME_UP, mr_r_scr + 0.0004, 24)

    # 7. PERFORATED ROUND SPEAKER GRILLE (Solid closed puck so outward normal is 100% guaranteed! Ref 1!)
    spk_c = dome_pt(0.640, 0.455, 0.002)
    spk_r = 0.0235
    spk_prof = [
        (spk_r + 0.0055, -0.002),
        (spk_r + 0.0055, 0.0075),
        (spk_r + 0.0025, 0.0105),
        (spk_r, 0.0105),
        (spk_r - 0.0005, 0.0055),
        (spk_r - 0.001, -0.002),
    ]
    _add_lathe_ring(bm, spk_c, DOME_RIGHT, DOME_UP, DOME_NORMAL, spk_prof,
                    segs=28, closed=True, mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0))
    # Closed cylindrical speaker puck whose front face is mapped directly to crisp perforated Zone 1!
    uv_layer = bm.loops.layers.uv.verify()
    spk_segs = 28
    vc_front = bm.verts.new(spk_c + DOME_NORMAL * 0.0068)
    vc_back = bm.verts.new(spk_c + DOME_NORMAL * 0.0010)
    ring_f = []
    ring_b = []
    for k in range(spk_segs):
        a = 2.0 * math.pi * k / float(spk_segs)
        off_r = (DOME_RIGHT * math.cos(a) + DOME_UP * math.sin(a)) * spk_r
        ring_f.append(bm.verts.new(spk_c + off_r + DOME_NORMAL * 0.0068))
        ring_b.append(bm.verts.new(spk_c + off_r + DOME_NORMAL * 0.0010))
    for k in range(spk_segs):
        nk = (k + 1) % spk_segs
        a0 = 2.0 * math.pi * k / float(spk_segs)
        a1 = 2.0 * math.pi * nk / float(spk_segs)
        # Front perforated mesh triangle (winding faces DOME_NORMAL!)
        ff = bm.faces.new((vc_front, ring_f[k], ring_f[nk]))
        ff.material_index = 2
        ff.loops[0][uv_layer].uv = (0.225, 0.50)
        ff.loops[1][uv_layer].uv = (0.225 + 0.205 * math.cos(a0), 0.50 + 0.205 * math.sin(a0))
        ff.loops[2][uv_layer].uv = (0.225 + 0.205 * math.cos(a1), 0.50 + 0.205 * math.sin(a1))
        # Back & rim closing faces (watertight solid!)
        fb = bm.faces.new((vc_back, ring_b[nk], ring_b[k]))
        fb.material_index = 0
        fs = bm.faces.new((ring_b[k], ring_b[nk], ring_f[nk], ring_f[k]))
        fs.material_index = 0

    # 8. MID-RIGHT ROW OF 3 SHROUDED TOGGLE SWITCHES + TWIN ROTARY KNOBS (Ref 1!)
    for tu in (0.335, 0.415, 0.495):
        _add_shrouded_toggle(bm, dome_pt(tu, 0.280, 0.001), DOME_RIGHT, DOME_UP, DOME_NORMAL, scale=0.95, mat_idx=1)
    for ku in (0.640, 0.745):
        _add_knurled_knob(bm, dome_pt(ku, 0.285, 0.001), DOME_NORMAL, radius=0.0095, height=0.014, mat_idx=1)

    # 9. LOWER-RIGHT SEISMIC ICON TILE + TRIANGULAR CAUTION SWITCH (Ref 1!)
    seis_c = dome_pt(0.675, 0.105, 0.003)
    seis_w, seis_h = 0.032, 0.023
    _add_rect_bezel(
        bm, seis_c, DOME_RIGHT, DOME_UP, DOME_NORMAL,
        seis_w, seis_h, rim_w=0.0048, depth_front=0.0095, depth_back=0.005,
        chamfer=0.0018, mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0)
    )
    hud_specs["seismic_tile_dome"] = ("quad", seis_c + DOME_NORMAL * 0.0022, DOME_RIGHT, DOME_UP, seis_w, seis_h)

    _add_triangle_key(bm, dome_pt(0.835, 0.102, 0.002), DOME_RIGHT, DOME_UP, DOME_NORMAL,
                      size=0.021, depth=0.011, mat_body=0, mat_trim=2)

    # 10. FOUR RECESSED MICRO-LED WINDOWS ALONG THE BOTTOM LOUVERED BAR (Ref 1!)
    led_bar_defs = [
        ("led_bar_1", -0.665, 0.056, 0.0115),
        ("led_bar_2", -0.145, 0.032, 0.0115),
        ("led_bar_3",  0.145, 0.018, 0.0115),
        ("led_bar_4",  0.355, 0.028, 0.0115),
    ]
    for key, lu, lw, lh in led_bar_defs:
        lc = dome_pt(lu, 0.096, 0.0045)
        _add_rect_bezel(
            bm, lc, DOME_RIGHT, DOME_UP, DOME_NORMAL,
            lw, lh, rim_w=0.0032, depth_front=0.0065, depth_back=0.004,
            chamfer=0.0012, mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0)
        )
        hud_specs[key] = ("quad", lc + DOME_NORMAL * 0.0018, DOME_RIGHT, DOME_UP, lw, lh)

    obj = _new_obj("Firespray_Dome_Instruments", bm, [mats["cast_iron"], mats["bezel"], mats["detail"]], smooth=True)
    return obj, hud_specs


# ==============================================================================
# 6. LOWER SUB-DASH CONTROL BAR & PILOT FLIGHT CONTROLS (Ref 1!)
# ==============================================================================

def _build_subdash_and_controls(mats, hud_specs):
    # Materials: 0 = cast_iron, 1 = bezel, 2 = detail
    bm = bmesh.new()

    # Sub-dash panel sits proudly right beneath the semicircular dome chord (Ref 1!)
    sub_origin = Vector((0.0, 0.602, -0.360))
    sub_tilt = math.radians(15.0)
    sub_r = Vector((1.0, 0.0, 0.0))
    sub_u = Vector((0.0, math.sin(sub_tilt), math.cos(sub_tilt)))
    sub_n = Vector((0.0, -math.cos(sub_tilt), math.sin(sub_tilt)))  # normal.y = -0.966 < 0!

    # Heavy beveled main sub-dash module box (proud of coaming so bottom corners are crisp like Ref 1!)
    _add_bevel_box_frame(
        bm, sub_origin - sub_n * 0.024, sub_r, sub_u, sub_n,
        (0.365, 0.068, 0.056), bevel_w=0.0050, bevel_segs=1, mat_idx=0, uv_scale=2.6
    )
    # Top lip overhanging shadow visor bar
    _add_bevel_box_frame(
        bm, sub_origin + sub_u * 0.032 + sub_n * 0.004, sub_r, sub_u, sub_n,
        (0.372, 0.009, 0.018), bevel_w=0.0020, bevel_segs=1, mat_idx=0, uv_scale=2.6
    )

    # Left section: Twin machined push-buttons separated by vertical metal guard fins (Ref 1!)
    for fx in (-0.168, -0.130, -0.094):
        _add_bevel_box_frame(
            bm, sub_origin + sub_r * fx + sub_n * 0.007, sub_r, sub_u, sub_n,
            (0.005, 0.056, 0.016), bevel_w=0.0012, bevel_segs=1, mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0)
        )
    for bx in (-0.149, -0.112):
        bc = sub_origin + sub_r * bx + sub_n * 0.002
        _add_cylinder(bm, bc, bc + sub_n * 0.011, 0.0115, 0.0095, segs=24, cap=True,
                      bevel_caps=0.0018, mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0))
        _add_cylinder(bm, bc + sub_n * 0.010, bc + sub_n * 0.016, 0.0070, 0.0058, segs=24, cap=True,
                      bevel_caps=0.0014, mat_idx=0)

    # Center-left: Illuminated amber seismic/weapon icon tile (Ref 1!)
    st_c = sub_origin + sub_r * (-0.062) + sub_n * 0.003
    st_w, st_h = 0.028, 0.025
    _add_rect_bezel(
        bm, st_c, sub_r, sub_u, sub_n,
        st_w, st_h, rim_w=0.0042, depth_front=0.0085, depth_back=0.004,
        chamfer=0.0016, mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0)
    )
    hud_specs["seismic_tile_subdash"] = ("quad", st_c + sub_n * 0.0020, sub_r, sub_u, st_w, st_h)

    # Center: Recessed 4-lobe cross-head knob (Ref 1!)
    ck_c = sub_origin + sub_r * (-0.018) + sub_n * 0.002
    _add_cylinder(bm, ck_c, ck_c + sub_n * 0.010, 0.0135, 0.0125, segs=24, cap=True,
                  bevel_caps=0.0018, mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0))
    for ang_d in (45.0, 135.0):
        a = math.radians(ang_d)
        dr = sub_r * math.cos(a) + sub_u * math.sin(a)
        du = sub_n.cross(dr).normalized()
        _add_bevel_box_frame(
            bm, ck_c + sub_n * 0.0105, dr, du, sub_n,
            (0.018, 0.0042, 0.0055), bevel_w=0.0008, bevel_segs=1, mat_idx=0
        )

    # Mid-center dark louvered grille + small telemetry status screen
    _add_bevel_box_frame(
        bm, sub_origin + sub_r * 0.026 + sub_n * 0.0025, sub_r, sub_u, sub_n,
        (0.052, 0.036, 0.006), bevel_w=0.0012, bevel_segs=1, mat_idx=2,
        uv_rect=(0.46, 0.74, 0.0, 1.0), uv_scale=4.0
    )
    sd_c = sub_origin + sub_r * 0.068 + sub_n * 0.003
    sd_w, sd_h = 0.016, 0.024
    _add_rect_bezel(
        bm, sd_c, sub_r, sub_u, sub_n,
        sd_w, sd_h, rim_w=0.0030, depth_front=0.0065, depth_back=0.004,
        chamfer=0.0010, mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0)
    )
    hud_specs["subdash_status"] = ("quad", sd_c + sub_n * 0.0016, sub_r, sub_u, sd_w, sd_h)

    # Right section: 3 sculpted triangular illuminated caution keys + yellow LED above middle key (Ref 1!)
    for tx in (0.105, 0.132, 0.159):
        _add_triangle_key(bm, sub_origin + sub_r * tx + sub_n * 0.002, sub_r, sub_u, sub_n,
                          size=0.019, depth=0.010, mat_body=0, mat_trim=2)
    _add_pin_led(bm, sub_origin + sub_r * 0.132 + sub_u * 0.018 + sub_n * 0.002, sub_n,
                 radius=0.0026, uv_v_mid=0.625)

    # Sculpted Firespray-31 Pilot Flight Control Yoke Column & Dual Ergonomic Grips underneath sub-dash!
    # Stays well below -36 deg V (Z < -0.44), enriching VR / looking down!
    _add_cylinder(bm, (0.0, 0.42, -0.74), (0.0, 0.46, -0.47), 0.030, 0.024, segs=24,
                  cap=True, bevel_caps=0.003, mat_idx=0)
    # Corrugated boot collar at base of yoke column
    _add_cylinder(bm, (0.0, 0.42, -0.75), (0.0, 0.435, -0.66), 0.048, 0.036, segs=24,
                  cap=True, bevel_caps=0.004, mat_idx=1, uv_rect=(0.74, 0.98, 0.0, 1.0))
    # Crossbar & sculpted curved twin control handles
    _add_bevel_box(bm, (0.0, 0.455, -0.465), (0.26, 0.042, 0.040), rot_euler=(math.radians(15), 0.0, 0.0),
                   bevel_w=0.008, bevel_segs=2, mat_idx=0)
    for sx in (-1.0, 1.0):
        grip_pts = _catmull_rom([
            (sx * 0.115, 0.455, -0.465),
            (sx * 0.135, 0.435, -0.440),
            (sx * 0.142, 0.415, -0.395),
            (sx * 0.132, 0.420, -0.365),
        ], samples_per_seg=4)
        _add_tube_path(bm, grip_pts, radius=0.0155, segs=24, cap_ends=True,
                       mat_idx=1, u_rect=(0.74, 0.98), v_rect=(0.0, 1.0))
        # Red trigger button on top of grip
        _add_pin_led(bm, Vector((sx * 0.132, 0.412, -0.365)), Vector((0.0, -0.9, 0.44)).normalized(),
                     radius=0.0048, uv_v_mid=0.375)

    # Left-side thruster / throttle quadrant lever on left console armrest
    _add_bevel_box(bm, (-0.34, 0.34, -0.45), (0.075, 0.18, 0.055), rot_euler=(0.0, 0.0, 0.0),
                   bevel_w=0.007, bevel_segs=2, mat_idx=0)
    _add_cylinder(bm, (-0.34, 0.34, -0.43), (-0.33, 0.38, -0.36), 0.009, 0.008, segs=18,
                  cap=True, bevel_caps=0.002, mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0))
    _add_cylinder(bm, (-0.365, 0.38, -0.355), (-0.295, 0.38, -0.355), 0.016, 0.015, segs=24,
                  cap=True, bevel_caps=0.003, mat_idx=1, uv_rect=(0.74, 0.98, 0.0, 1.0))

    return _new_obj("Firespray_SubDash_Controls", bm, [mats["cast_iron"], mats["bezel"], mats["detail"]], smooth=True)


# ==============================================================================
# 7. LEFT CANTILEVERED TWIN-SCOPE STALK ASSEMBLY (DRUM + ANGLED SCREEN, Ref 1 & 2!)
# ==============================================================================

def _build_left_stalk_pod(mats, hud_specs):
    # Materials: 0 = cast_iron, 1 = bezel
    bm = bmesh.new()

    # 1. CIRCULAR DRUM TARGETING SCOPE (Strictly left of -16.0 deg H! Ref 1 & Ref 2!)
    drum_c = Vector((-0.258, 0.720, -0.068))
    # Angled ~30 deg inward so pilot sees BOTH glowing crimson crosshair AND iconic deep 3/4 metallic barrel side!
    drum_n = Vector((0.48, -0.866, 0.135)).normalized()
    drum_r = drum_n.cross(Vector((0.0, 0.0, 1.0))).normalized()
    if drum_r.x < 0.0:
        drum_r = -drum_r
    drum_u = drum_r.cross(drum_n).normalized()
    if drum_u.z < 0.0:
        drum_u = -drum_u

    r_scr = 0.0445
    r_out = 0.0585
    # Deep flanged cast-metal cylindrical drum barrel (36 smooth segs!) with bold stepped rings (Ref 1 & Ref 2!)
    drum_prof = [
        (r_scr - 0.002,  0.002),  # inner screen seating lip
        (r_scr,          0.016),  # recessed glare visor wall
        (r_scr + 0.004,  0.021),  # inner front chamfer
        (r_out - 0.002,  0.021),  # bright machined front rim face
        (r_out + 0.003,  0.014),  # front flange outer peak
        (r_out + 0.003,  0.002),  # front flange thickness
        (r_out - 0.005, -0.003),  # barrel waist step
        (r_out - 0.005, -0.056),  # deep cylindrical barrel body
        (r_out + 0.003, -0.060),  # rear clamp ring flange
        (r_out + 0.003, -0.072),  # rear ring width
        (r_out - 0.008, -0.078),  # rear tapered canister bevel
        (r_out - 0.018, -0.098),  # rear housing taper
        (0.015,         -0.104),  # rear endcap hub
        (0.001,         -0.104),  # close rear center
    ]
    _add_lathe_ring(bm, drum_c, drum_r, drum_u, drum_n, drum_prof,
                    segs=36, closed=False, mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0), uv_scale=3.0)
    # Dark rear cavity backing behind screen
    _add_cylinder(bm, drum_c - drum_n * 0.012, drum_c - drum_n * 0.001,
                  r_scr + 0.002, r_scr + 0.002, segs=24, cap=True, bevel_caps=0.0, mat_idx=0)
    # Machined side clamping lugs & cooling rib band around drum barrel (Ref 1!)
    for a_deg in (35.0, 145.0, 215.0, 325.0):
        a = math.radians(a_deg)
        rad_d = drum_r * math.cos(a) + drum_u * math.sin(a)
        tan_d = drum_n.cross(rad_d).normalized()
        _add_bevel_box_frame(
            bm, drum_c + rad_d * (r_out - 0.002) - drum_n * 0.026,
            rad_d, tan_d, drum_n, (0.009, 0.012, 0.044),
            bevel_w=0.0016, bevel_segs=1, mat_idx=0
        )

    hud_specs["drum_scope"] = ("disc", drum_c + drum_n * 0.0040, drum_r, drum_u, r_scr + 0.0005, 36)

    # 2. OUTER-LEFT ANGLED RECTANGULAR AMBER-ORANGE SCREEN (Ref 1 & Ref 2!)
    rect_c = Vector((-0.362, 0.684, -0.112))
    rect_n = Vector((0.38, -0.898, 0.220)).normalized()
    rect_r = rect_n.cross(Vector((0.0, 0.0, 1.0))).normalized()
    if rect_r.x < 0.0:
        rect_r = -rect_r
    rect_u = rect_r.cross(rect_n).normalized()
    if rect_u.z < 0.0:
        rect_u = -rect_u

    rw, rh = 0.064, 0.046
    _add_bevel_box_frame(
        bm, rect_c - rect_n * 0.014, rect_r, rect_u, rect_n,
        (rw + 0.014, rh + 0.014, 0.026), bevel_w=0.0036, bevel_segs=1, mat_idx=0, uv_scale=3.2
    )
    _add_rect_bezel(
        bm, rect_c + rect_n * 0.000, rect_r, rect_u, rect_n,
        rw, rh, rim_w=0.0055, depth_front=0.0075, depth_back=0.004,
        chamfer=0.0018, mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0)
    )
    chin_c = rect_c - rect_u * (rh * 0.5 + 0.018) - rect_n * 0.006
    _add_bevel_box_frame(
        bm, chin_c, rect_r, rect_u, rect_n,
        (rw * 0.84, 0.026, 0.022), bevel_w=0.0040, bevel_segs=1, mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0)
    )
    for sx in (-0.013, 0.013):
        bp = chin_c + rect_r * sx + rect_n * 0.010
        _add_cylinder(bm, bp, bp + rect_n * 0.0045, 0.0050, 0.0042, segs=16, cap=True,
                      bevel_caps=0.001, mat_idx=0)

    hud_specs["left_matrix"] = ("quad", rect_c + rect_n * 0.0018, rect_r, rect_u, rw, rh)

    # 3. ARTICULATED CAST-METAL CANTILEVERED STALK, SWIVEL YOKE & BRAIDED CABLE LOOP (Ref 1!)
    arm_p0 = chin_c - rect_u * 0.014
    arm_p1 = Vector((-0.316, 0.692, -0.168))
    arm_p2 = drum_c - drum_u * (r_out + 0.006) - drum_n * 0.026
    _add_bevel_box_frame(
        bm, arm_p2 + drum_u * 0.006, drum_r, drum_u, drum_n,
        (0.036, 0.018, 0.056), bevel_w=0.003, bevel_segs=1, mat_idx=0
    )
    yoke_pts = _catmull_rom([arm_p0, arm_p1, arm_p2], samples_per_seg=4)
    _add_tube_path(bm, yoke_pts, radius=0.0105, segs=24, cap_ends=True,
                   mat_idx=1, u_rect=(0.0, 0.68), v_rect=(0.0, 1.0))
    _add_bevel_box(
        bm, (-0.318, 0.688, -0.162), (0.095, 0.044, 0.011),
        rot_euler=(math.radians(8.0), math.radians(-12.0), math.radians(14.0)),
        bevel_w=0.0025, bevel_segs=1, mat_idx=0
    )
    knuckle = Vector((-0.312, 0.690, -0.178))
    _add_cylinder(bm, knuckle + Vector((-0.022, 0, 0)), knuckle + Vector((0.022, 0, 0)),
                  0.015, 0.015, segs=24, cap=True, bevel_caps=0.0025, mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0))
    stalk_bot = Vector((-0.302, 0.684, -0.340))
    _add_cylinder(bm, stalk_bot, knuckle, 0.016, 0.0125, segs=24, cap=True, bevel_caps=0.002,
                  mat_idx=0)
    _add_cylinder(bm, stalk_bot.lerp(knuckle, 0.62), stalk_bot.lerp(knuckle, 0.72),
                  0.0185, 0.0185, segs=24, cap=True, bevel_caps=0.002, mat_idx=1, uv_rect=(0.0, 0.68, 0.0, 1.0))
    _add_cylinder(bm, stalk_bot - Vector((0, 0, 0.010)), stalk_bot + Vector((0, 0, 0.022)),
                  0.032, 0.024, segs=24, cap=True, bevel_caps=0.003, mat_idx=0)

    cable_pts = _catmull_rom([
        arm_p0 + Vector((0.006, 0.004, -0.006)),
        Vector((-0.346, 0.676, -0.205)),
        Vector((-0.322, 0.665, -0.232)),
        Vector((-0.306, 0.668, -0.275)),
        Vector((-0.298, 0.674, -0.328)),
    ], samples_per_seg=5)
    _add_tube_path(bm, cable_pts, radius=0.0052, segs=24, cap_ends=True,
                   mat_idx=1, u_rect=(0.74, 0.98), v_rect=(0.0, 1.0))

    return _new_obj("Firespray_Left_Stalk_Pod", bm, [mats["cast_iron"], mats["bezel"]], smooth=True)


# ==============================================================================
# 8. SWEEPING CURVED ARMORED SIDE CANOPY PILLARS & COAMING DECK (Ref 2!)
# ==============================================================================

def _build_canopy_pillars_and_coaming(mats):
    # Materials: 0 = cast_iron, 1 = bezel
    bm = bmesh.new()

    # 1. Massive Sweeping Curved Left & Right Armored Side Canopy Pillars (Ref 2!)
    # Sweeps cleanly OUTWARD & UPWARD from bottom-outer edges of POV (zero inward bulge!),
    # staying well beyond +-44 deg H across [-5..+24 deg] V!
    for sx in (-1.0, 1.0):
        ctrl = [
            (sx * 0.430, 0.360, -0.440),  # lower side sill anchor
            (sx * 0.445, 0.540, -0.320),  # lower front corner (frames bottom-outer corner like Ref 2!)
            (sx * 0.565, 0.585, -0.165),  # sleek outward-sweeping lower arch
            (sx * 0.675, 0.525,  0.035),  # wide horizon sweep (> 53 deg H!)
            (sx * 0.625, 0.355,  0.290),  # upper bubble arch
            (sx * 0.375, 0.155,  0.505),  # overhead crown sweep
            (sx * 0.045, 0.030,  0.585),  # overhead center junction
        ]
        spine = _catmull_rom(ctrl, samples_per_seg=5)
        n_s = len(spine)
        tangs = []
        ups = []
        for i in range(n_s):
            t = (spine[min(n_s - 1, i + 1)] - spine[max(0, i - 1)]).normalized()
            tangs.append(t)
            rad_out = (spine[i] - Vector((0.0, 0.15, -0.05))).normalized()
            ups.append(rad_out)

        # Sleek wide chamfered matte-black structural rib (exact Ref 2!)
        prof = [
            (-0.040, -0.026),
            (-0.048, -0.008),
            (-0.042,  0.026),
            (-0.024,  0.042),
            ( 0.024,  0.042),
            ( 0.044,  0.022),
            ( 0.046, -0.010),
            ( 0.032, -0.028),
            ( 0.012, -0.032),
            (-0.016, -0.032),
        ]
        _sweep_profile(
            bm, spine, tangs, ups, prof, closed_profile=True, cap_ends=True,
            mat_idx=0, uv_u_scale=1.5, uv_v_scale=4.0
        )

        # Inner machined gunmetal weather-strip trim rail tucked along the bubble edge
        trim_prof = [
            (-0.010, -0.036),
            ( 0.010, -0.036),
            ( 0.014, -0.028),
            (-0.014, -0.028),
        ]
        _sweep_profile(
            bm, spine, tangs, ups, trim_prof, closed_profile=True, cap_ends=True,
            mat_idx=1, uv_u_scale=1.0, uv_v_scale=4.0, u_rect=(0.0, 0.68)
        )

    # 2. Overhead Central Armored Canopy Spine running from front crown arch back to rear bulkhead!
    ov_ctrl = [
        (0.0, 0.045, 0.585),
        (0.0, -0.180, 0.610),
        (0.0, -0.450, 0.585),
        (0.0, -0.710, 0.520),
    ]
    ov_spine = _catmull_rom(ov_ctrl, samples_per_seg=4)
    ov_tangs = [(ov_spine[min(len(ov_spine) - 1, i + 1)] - ov_spine[max(0, i - 1)]).normalized()
                for i in range(len(ov_spine))]
    ov_ups = [Vector((0.0, 0.0, 1.0)) for _ in ov_spine]
    ov_prof = [
        (-0.080, -0.020), (-0.090, 0.008), (-0.070, 0.036),
        ( 0.070,  0.036), ( 0.090, 0.008), ( 0.080, -0.020),
    ]
    _sweep_profile(bm, ov_spine, ov_tangs, ov_ups, ov_prof, closed_profile=True, cap_ends=True,
                   mat_idx=0, uv_u_scale=1.5, uv_v_scale=3.0)

    # 3. Curved Sloped Armored Forward Dash Coaming Deck (slopes steeply down outboard of grab rails!)
    coam_segs = 28
    coam_rings = []
    for i in range(coam_segs + 1):
        t = -1.0 + 2.0 * i / float(coam_segs)
        ang = t * math.radians(52.0)
        x_base = math.sin(ang) * 0.495
        y_base = 0.545 + math.cos(ang) * 0.145
        z_drop = -0.355 - (t * t) * 0.115
        pts_c = [
            Vector((x_base * 0.96, y_base - 0.045, z_drop - 0.060)),
            Vector((x_base * 0.96, y_base - 0.040, z_drop - 0.008)),
            Vector((x_base * 0.98, y_base - 0.010, z_drop + 0.006)),
            Vector((x_base * 1.02, y_base + 0.095, z_drop - 0.006)),
            Vector((x_base * 1.06, y_base + 0.215, z_drop - 0.058)),
            Vector((x_base * 1.08, y_base + 0.220, z_drop - 0.120)),
            Vector((x_base * 0.98, y_base - 0.045, z_drop - 0.120)),
        ]
        coam_rings.append([bm.verts.new(p) for p in pts_c])

    n_cp = len(coam_rings[0])
    c_faces = []
    for i in range(coam_segs):
        rA, rB = coam_rings[i], coam_rings[i + 1]
        for j in range(n_cp):
            nj = (j + 1) % n_cp
            f = bm.faces.new((rA[j], rA[nj], rB[nj], rB[j]))
            f.material_index = 0
            c_faces.append(f)
    for end_r, rev in [(coam_rings[0], True), (coam_rings[-1], False)]:
        f = bm.faces.new(list(reversed(end_r)) if rev else end_r)
        f.material_index = 0
        c_faces.append(f)
    _apply_box_uv(bm, scale=2.0, faces=c_faces)

    # Armored forward nose fairing tucked cleanly below the lower glass sill (zero shelf poking into POV!)
    _add_bevel_box(
        bm, (0.0, 0.88, -0.52), (0.76, 0.36, 0.22),
        rot_euler=(math.radians(18.0), 0.0, 0.0), bevel_w=0.040, bevel_segs=2, mat_idx=0
    )

    return _new_obj("Firespray_Frame_Pillars", bm, [mats["cast_iron"], mats["bezel"]], smooth=True)


# ==============================================================================
# 9. WATERTIGHT ARMORED COCKPIT TUB, SIDE CONSOLES & REAR BULKHEAD (VR-Ready!)
# ==============================================================================

def _build_interior_tub(mats):
    # Materials: 0 = hull, 1 = cast_iron, 2 = bezel, 3 = detail
    bm = bmesh.new()

    # 1. Watertight Curved Armored Lower Tub & Side Bulkheads back to Y = -0.72!
    # Forward walls stay cleanly BELOW sill height (-0.36) so ZERO side wall peeks outside canopy pillars!
    y_stations = [0.72, 0.50, 0.24, -0.02, -0.26, -0.50, -0.72]
    tub_rings = []
    for y_val in y_stations:
        if y_val > 0.25:
            w_scale = 0.85 + 0.15 * (1.0 - (y_val - 0.25) / 0.47)
        else:
            w_scale = 1.00 - 0.06 * max(0.0, (-y_val - 0.25) / 0.47)
        hw_flr = 0.40 * w_scale
        hw_mid = 0.54 * w_scale
        hw_top = 0.58 * w_scale
        z_flr = -0.78
        if y_val >= 0.0:
            z_sill = -0.45
            z_shld = -0.42
        else:
            t_bk = min(1.0, (-y_val) / 0.72)
            z_sill = -0.45 + 0.28 * t_bk
            z_shld = -0.42 + 0.58 * (t_bk ** 0.85)

        pts_u = [
            (-hw_top, y_val, z_shld),
            (-hw_mid, y_val, z_sill),
            (-hw_flr, y_val, z_flr),
            ( hw_flr, y_val, z_flr),
            ( hw_mid, y_val, z_sill),
            ( hw_top, y_val, z_shld),
            ( hw_top + 0.065, y_val, z_shld + 0.010),
            ( hw_mid + 0.070, y_val, z_sill - 0.020),
            ( hw_flr + 0.065, y_val, z_flr - 0.065),
            (-hw_flr - 0.065, y_val, z_flr - 0.065),
            (-hw_mid - 0.070, y_val, z_sill - 0.020),
            (-hw_top - 0.065, y_val, z_shld + 0.010),
        ]
        tub_rings.append([bm.verts.new(Vector(p)) for p in pts_u])

    n_tp = len(tub_rings[0])
    tub_faces = []
    for i in range(len(tub_rings) - 1):
        rA, rB = tub_rings[i], tub_rings[i + 1]
        for j in range(n_tp):
            nj = (j + 1) % n_tp
            f = bm.faces.new((rA[j], rA[nj], rB[nj], rB[j]))
            f.material_index = 0
            tub_faces.append(f)
    # Close forward bulkhead plate (Y = +0.76)
    f_fwd = bm.faces.new(tub_rings[0][:6])
    f_fwd.material_index = 0
    tub_faces.append(f_fwd)
    _apply_box_uv(bm, scale=1.4, faces=tub_faces)

    # 2. Curved Armored Rear Bulkhead & Overhead Rear Roof Enclosure (Y = +0.02 .. -0.73, seamless with arch!)
    roof_y = [0.02, -0.22, -0.48, -0.73]
    arch_n = 28
    roof_rings = []
    for yi, yv in enumerate(roof_y):
        rad_x = 0.625 - yi * 0.028
        rad_z = 0.535 - yi * 0.024
        z_c = 0.06
        ring = []
        for k in range(arch_n + 1):
            th = math.pi * k / float(arch_n)  # 0 (+X) -> pi (-X)
            px = math.cos(th) * rad_x
            pz = z_c + math.sin(th) * rad_z
            ring.append(bm.verts.new(Vector((px, yv, pz))))
        roof_rings.append(ring)

    roof_faces = []
    for yi in range(len(roof_rings) - 1):
        rA, rB = roof_rings[yi], roof_rings[yi + 1]
        for k in range(arch_n):
            f = bm.faces.new((rA[k], rA[k + 1], rB[k + 1], rB[k]))
            f.material_index = 0
            roof_faces.append(f)
    # Watertight solid curved rear bulkhead wall sealing Y = -0.73 completely!
    rear_rim = [Vector((math.cos(math.pi * k / arch_n) * 0.54, -0.725, 0.06 + math.sin(math.pi * k / arch_n) * 0.46))
                for k in range(arch_n + 1)]
    rear_rim += [Vector((-0.54, -0.725, -0.36)), Vector((-0.42, -0.725, -0.78)),
                 Vector((0.42, -0.725, -0.78)), Vector((0.54, -0.725, -0.36))]
    v_rc = bm.verts.new(Vector((0.0, -0.725, -0.18)))
    v_rr = [bm.verts.new(p) for p in rear_rim]
    for k in range(len(v_rr)):
        nk = (k + 1) % len(v_rr)
        f = bm.faces.new((v_rc, v_rr[k], v_rr[nk]))
        f.material_index = 0
        roof_faces.append(f)
    _apply_box_uv(bm, scale=1.5, faces=roof_faces)

    # Structural curved interior armor ribs inside rear canopy roof for rich VR detail!
    for y_rib in (-0.28, -0.52):
        rib_pts = [Vector((math.cos(math.pi * k / 18.0) * 0.56, y_rib, 0.06 + math.sin(math.pi * k / 18.0) * 0.50))
                   for k in range(19)]
        _add_tube_path(bm, rib_pts, radius=0.022, segs=12, cap_ends=True, mat_idx=1)

    # 3. Sculpted Side Consoles, Armrests, Corrugated Conduit Hoses & Auxiliary Greebles
    for sx in (-1.0, 1.0):
        _add_bevel_box(
            bm, (sx * 0.44, 0.04, -0.47), (0.14, 0.84, 0.22),
            rot_euler=(0.0, math.radians(sx * -12.0), 0.0), bevel_w=0.012, bevel_segs=1, mat_idx=1
        )
        _add_bevel_box(
            bm, (sx * 0.43, -0.10, -0.35), (0.10, 0.44, 0.045),
            rot_euler=(0.0, 0.0, 0.0), bevel_w=0.012, bevel_segs=1, mat_idx=2, uv_rect=(0.74, 0.98, 0.0, 1.0)
        )
        hose_pts = _catmull_rom([
            (sx * 0.41,  0.50, -0.48),
            (sx * 0.47,  0.20, -0.52),
            (sx * 0.48, -0.22, -0.54),
            (sx * 0.45, -0.66, -0.50),
        ], samples_per_seg=4)
        _add_tube_path(bm, hose_pts, radius=0.015, segs=16, cap_ends=True,
                       mat_idx=2, u_rect=(0.74, 0.98), v_rect=(0.0, 1.0))
        for bi in range(4):
            by = 0.24 - bi * 0.055
            _add_pin_led(bm, Vector((sx * 0.41, by, -0.365)), Vector((-sx * 0.22, 0.0, 0.975)).normalized(),
                         radius=0.005, uv_v_mid=0.625 if bi % 2 == 0 else 0.375, mat_bezel=2, mat_led=3)

    # 4. Contoured Armored Mandalorian/Kuat Pilot Seat Backrest & Headrest (behind pilot eye at Y < -0.18!)
    _add_bevel_box(bm, (0.0, -0.20, -0.64), (0.44, 0.44, 0.10), bevel_w=0.022, bevel_segs=1,
                   mat_idx=2, uv_rect=(0.74, 0.98, 0.0, 1.0))
    _add_bevel_box(bm, (0.0, -0.36, -0.30), (0.42, 0.09, 0.56), rot_euler=(math.radians(-14.0), 0.0, 0.0),
                   bevel_w=0.020, bevel_segs=1, mat_idx=1)
    for sx in (-1.0, 1.0):
        _add_bevel_box(bm, (sx * 0.22, -0.30, -0.28), (0.08, 0.15, 0.46),
                       rot_euler=(math.radians(-14.0), 0.0, math.radians(sx * -18.0)),
                       bevel_w=0.016, bevel_segs=1, mat_idx=2, uv_rect=(0.74, 0.98, 0.0, 1.0))
    _add_bevel_box(bm, (0.0, -0.41, 0.05), (0.24, 0.09, 0.18), rot_euler=(math.radians(-8.0), 0.0, 0.0),
                   bevel_w=0.018, bevel_segs=1, mat_idx=2, uv_rect=(0.74, 0.98, 0.0, 1.0))

    # Rear bulkhead diagnostic panel with amber & red status LEDs (VR head-turn delight!)
    _add_bevel_box(bm, (0.0, -0.69, 0.14), (0.36, 0.04, 0.22), bevel_w=0.008, bevel_segs=2, mat_idx=1)
    for lx in (-0.10, -0.04, 0.02, 0.08):
        _add_pin_led(bm, Vector((lx, -0.668, 0.18)), Vector((0.0, 1.0, 0.0)),
                     radius=0.006, uv_v_mid=0.375 if lx < 0 else 0.625, mat_bezel=2, mat_led=3)

    # Ribbed armored floor grating deck
    for fx in (-0.18, -0.06, 0.06, 0.18):
        _add_bevel_box(bm, (fx, 0.22, -0.765), (0.08, 0.92, 0.018), bevel_w=0.004, bevel_segs=1, mat_idx=1)

    return _new_obj("Firespray_Interior_Tub", bm, [mats["hull"], mats["cast_iron"], mats["bezel"], mats["detail"]], smooth=True)


# ==============================================================================
# 10. WIDE SWEEPING BUBBLE CANOPY GLASS SHELL (ONLY "Canopy"/"Glass" MESH!)
# ==============================================================================

def _build_canopy_glass(mats):
    # Firespray-31 iconic wide wraparound ovoid bubble windshield!
    bm = bmesh.new()
    u_segs = 32  # smooth azimuthal sweep
    v_segs = 18  # smooth elevation dome

    grid = []
    for iv in range(v_segs + 1):
        tv = iv / float(v_segs)
        el = math.radians(-22.0 + tv * 96.0)
        cel, sel = math.cos(el), math.sin(el)
        row = []
        for iu in range(u_segs + 1):
            tu = -1.0 + 2.0 * iu / float(u_segs)
            az = tu * math.radians(74.0)
            saz, caz = math.sin(az), math.cos(az)
            # Swept Slave I ovoid bubble coordinates centered around (0.0, 0.08, -0.06)
            rx = 0.695
            ry = 0.865
            rz = 0.655
            px = saz * cel * rx
            py = 0.085 + caz * cel * ry
            pz = -0.055 + sel * rz
            row.append(bm.verts.new(Vector((px, py, pz))))
        grid.append(row)

    uv_layer = bm.loops.layers.uv.verify()
    for iv in range(v_segs):
        for iu in range(u_segs):
            v00 = grid[iv][iu]
            v10 = grid[iv][iu + 1]
            v11 = grid[iv + 1][iu + 1]
            v01 = grid[iv + 1][iu]
            f = bm.faces.new((v00, v10, v11, v01))
            f.material_index = 0
            u0, u1 = iu / float(u_segs), (iu + 1) / float(u_segs)
            v0, v1 = iv / float(v_segs), (iv + 1) / float(v_segs)
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)

    return _new_obj("Firespray_Canopy_Glass", bm, [mats["glass"]], smooth=True, auto_box_uv=False)


# ==============================================================================
# 11. SINGLE OPAQUE DIEGETIC HUD MESH (Firespray_Console_HUD -> Firespray_cockpit-HUD)
# ==============================================================================

def _add_hud_quad(bm, uv_layer, center, right, up, w, h, px0, py0, px1, py1):
    # Upright, non-mirrored UVs: u = px/512, v = 1 - py/512; normal faces pilot (normal.y < 0)!
    u0, u1 = px0 / 512.0, px1 / 512.0
    v_top = 1.0 - (py0 / 512.0)
    v_bot = 1.0 - (py1 / 512.0)
    hw, hh = w * 0.5, h * 0.5

    p_bl = center - right * hw - up * hh
    p_br = center + right * hw - up * hh
    p_tr = center + right * hw + up * hh
    p_tl = center - right * hw + up * hh

    # Check winding so face normal points toward pilot (normal.y < 0)!
    cand_n = (p_br - p_bl).cross(p_tr - p_bl)
    if cand_n.y < 0.0:
        verts = [bm.verts.new(p) for p in (p_bl, p_br, p_tr, p_tl)]
        uvs = [(u0, v_bot), (u1, v_bot), (u1, v_top), (u0, v_top)]
    else:
        verts = [bm.verts.new(p) for p in (p_bl, p_tl, p_tr, p_br)]
        uvs = [(u0, v_bot), (u0, v_top), (u1, v_top), (u1, v_bot)]

    f = bm.faces.new(verts)
    f.material_index = 0
    for lp, uv in zip(f.loops, uvs):
        lp[uv_layer].uv = uv
    return f


def _add_hud_disc(bm, uv_layer, center, right, up, radius, px0, py0, px1, py1, segs=36):
    # Inscribed circular disc inside pixel rect (px0..px1, py0..py1), normal.y < 0!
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
        py = pcy - pr * sa  # +up -> smaller PIL py!
        ring_uv.append((px / 512.0, 1.0 - (py / 512.0)))

    # Verify winding direction against pilot (-Y)
    test_n = (ring_v[0].co - center).cross(ring_v[1].co - center)
    flip = test_n.y >= 0.0

    for k in range(segs):
        nk = (k + 1) % segs
        if not flip:
            f = bm.faces.new((vc, ring_v[k], ring_v[nk]))
            f.loops[0][uv_layer].uv = (u_c, v_c)
            f.loops[1][uv_layer].uv = ring_uv[k]
            f.loops[2][uv_layer].uv = ring_uv[nk]
        else:
            f = bm.faces.new((vc, ring_v[nk], ring_v[k]))
            f.loops[0][uv_layer].uv = (u_c, v_c)
            f.loops[1][uv_layer].uv = ring_uv[nk]
            f.loops[2][uv_layer].uv = ring_uv[k]
        f.material_index = 0


def _build_hud_mesh(mats, hud_specs):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    for key, rect in HUD_RECTS.items():
        assert key in hud_specs, f"Missing 3D HUD frame for {key}!"
        spec = hud_specs[key]
        px0, py0, px1, py1 = rect
        if spec[0] == "quad":
            _, center, right, up, w, h = spec
            _add_hud_quad(bm, uv_layer, center, right, up, w, h, px0, py0, px1, py1)
        elif spec[0] == "disc":
            _, center, right, up, rad, segs = spec
            _add_hud_disc(bm, uv_layer, center, right, up, rad, px0, py0, px1, py1, segs=segs)
        else:
            raise ValueError(f"Unknown HUD primitive type: {spec[0]}")

    mesh = bpy.data.meshes.new("Firespray_Console_HUD")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mats["hud"])
    mesh.polygons.foreach_set("use_smooth", [False] * len(mesh.polygons))
    obj = bpy.data.objects.new("Firespray_Console_HUD", mesh)
    bpy.context.collection.objects.link(obj)
    return obj


# ==============================================================================
# 12. STUDIO 6-PANEL VERIFICATION RENDER & CONTACT SHEET (2400x900 PNG)
# ==============================================================================

def _setup_lighting_and_sky():
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Punchy"
    scene.view_settings.exposure = 0.25

    # Deep orbital space-twilight sky gradient (Ref 2 space blue + subtle warm dusk low horizon!)
    world = bpy.data.worlds.new("Firespray_Studio_World")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    w_out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.90

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = -0.35
    mr.inputs["From Max"].default_value = 0.45
    mr.inputs["To Min"].default_value = 0.0
    mr.inputs["To Max"].default_value = 1.0
    mr.clamp = True

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.015, 0.018, 0.028, 1.0)  # deep orbital shadow below
    e1 = ramp.color_ramp.elements.new(0.42)
    e1.color = (0.055, 0.062, 0.095, 1.0)                           # cool steel-indigo horizon
    e2 = ramp.color_ramp.elements.new(0.62)
    e2.color = (0.028, 0.062, 0.135, 1.0)                           # deep space cobalt blue (Ref 2!)
    ramp.color_ramp.elements[1].position = 1.0
    ramp.color_ramp.elements[1].color = (0.008, 0.018, 0.048, 1.0)  # orbital space zenith

    nt.links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], mr.inputs["Value"])
    nt.links.new(mr.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], w_out.inputs["Surface"])

    # Crisp rim key sun from upper-front-left (carves cast-iron dome lip, drum barrel & bevels!)
    sun_d = bpy.data.lights.new("KeySun", type="SUN")
    sun_d.energy = 4.6
    sun_d.color = (1.0, 0.93, 0.84)
    sun_d.angle = math.radians(2.5)
    sun_o = bpy.data.objects.new("KeySun", sun_d)
    sun_o.rotation_euler = (math.radians(46.0), math.radians(18.0), math.radians(38.0))
    bpy.context.collection.objects.link(sun_o)

    # Cool blue orbital sky bounce fill from upper-right
    fill_d = bpy.data.lights.new("OrbitalFill", type="AREA")
    fill_d.energy = 66.0
    fill_d.color = (0.64, 0.80, 1.0)
    fill_d.size = 2.4
    fill_o = bpy.data.objects.new("OrbitalFill", fill_d)
    fill_o.location = (1.5, 0.9, 1.4)
    fill_o.rotation_euler = (math.radians(50.0), 0.0, math.radians(52.0))
    bpy.context.collection.objects.link(fill_o)

    # Off-axis studio inspection fill (positioned high-right so it highlights bezels WITHOUT glaring off CRTs!)
    in_d = bpy.data.lights.new("CockpitKeyFill", type="POINT")
    in_d.energy = 26.0
    in_d.color = (1.0, 0.94, 0.88)
    in_d.shadow_soft_size = 0.25
    in_o = bpy.data.objects.new("CockpitKeyFill", in_d)
    in_o.location = (0.28, 0.22, 0.24)
    bpy.context.collection.objects.link(in_o)

    # Subtle crimson-amber console bounce light mimicking glowing instruments (Ref 1!)
    crm_d = bpy.data.lights.new("CrimsonConsoleGlow", type="POINT")
    crm_d.energy = 5.5
    crm_d.color = (1.0, 0.22, 0.04)
    crm_d.shadow_soft_size = 0.16
    crm_o = bpy.data.objects.new("CrimsonConsoleGlow", crm_d)
    crm_o.location = (0.0, 0.48, -0.18)
    bpy.context.collection.objects.link(crm_o)

    # Rear cockpit fill for VR interior tub clarity on cutaway views
    bk_d = bpy.data.lights.new("RearTubFill", type="POINT")
    bk_d.energy = 16.0
    bk_d.color = (0.82, 0.88, 1.0)
    bk_d.shadow_soft_size = 0.35
    bk_o = bpy.data.objects.new("RearTubFill", bk_d)
    bk_o.location = (0.0, -0.35, 0.22)
    bpy.context.collection.objects.link(bk_o)


def _point_camera(cam_obj, loc, target, fov_v_deg=50.0):
    cam_obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    rot_q = direction.to_track_quat("-Z", "Y")
    cam_obj.rotation_euler = rot_q.to_euler()
    cam_obj.data.sensor_fit = "VERTICAL"
    cam_obj.data.sensor_height = 24.0
    cam_obj.data.lens = 12.0 / math.tan(math.radians(fov_v_deg * 0.5))
    cam_obj.data.clip_start = 0.02
    cam_obj.data.clip_end = 100.0


def _render_studio_contact_sheet():
    _setup_lighting_and_sky()
    scene = bpy.context.scene
    cam_d = bpy.data.cameras.new("StudioCam")
    cam_o = bpy.data.objects.new("StudioCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o
    scene.render.image_settings.file_format = "PNG"

    glass_obj = bpy.data.objects.get("Firespray_Canopy_Glass")
    panel_w, panel_h = 800, 450  # 3x2 -> 2400x900 PNG
    scene.render.resolution_x = panel_w
    scene.render.resolution_y = panel_h
    scene.render.resolution_percentage = 100

    views = [
        # 1. Exact Godot Flatscreen 66 deg FOV 16:9 Pilot POV (matches Ref 2!)
        ("1. PILOT POV (66 deg FOV, 16:9 + Reticle & +-14x[-5..+24] Clear Window)",
         (0.0, 0.095, 0.012), (0.0, 5.095, 0.012), 66.0, True, True),
        # 2. Ref 1 Battlefront Hero Close-Up (Dome + Left Stalk + Grab Rails + Sub-Dash!)
        ("2. REF 1 HERO ANGLE: Hooded Dome, Left Drum/Screen, Rails & Sub-Dash",
         (0.0, 0.115, -0.020), (-0.01, 0.720, -0.220), 50.0, True, False),
        # 3. Dome Faceplate Macro & HUD UV Verification
        ("3. DOME INSTRUMENTS MACRO (Scopes, Knobs, Speaker, Toggles, Micro-LEDs)",
         (0.0, 0.300, -0.085), (0.0, 0.720, -0.225), 40.0, False, False),
        # 4. Left Cantilevered Twin-Scope Stalk & Cable Assembly Close-Up
        ("4. LEFT CANTILEVERED STALK: Drum Barrel, Amber Screen, Swivel & Cable",
         (-0.140, 0.250, -0.030), (-0.285, 0.700, -0.125), 38.0, False, False),
        # 5. 3/4 Cutaway Overview (Pillars, Dome Cowl, Grab Rails, Pilot Controls & Tub)
        ("5. 3/4 CUTAWAY OVERVIEW (Sweeping Pillars, Dome Cowl & Watertight Tub)",
         (-1.25, 1.38, 0.58), (0.0, 0.15, -0.22), 46.0, False, False),
        # 6. Top-Down Plan View (Symmetry, Watertight Rear Bulkhead Y=-0.72 & Sightlines)
        ("6. TOP-DOWN PLAN (Symmetry, Watertight Tub to Y=-0.72 & Clearance)",
         (0.0, 0.12, 2.55), (0.0, 0.10, -0.25), 48.0, False, False),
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

        dr.rectangle([0, 0, panel_w, 26], fill=(10, 12, 16))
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
# 13. MAIN BUILD, STRICT AUTOMATED AUDIT & PACKED GLB EXPORT
# ==============================================================================

def _audit_sightlines(export_objs):
    # Mathematically audit EVERY vertex of EVERY opaque mesh against Clear Combat Window
    # (+-14 deg H x [-5..+24 deg] V from EYE_POS = (0.0, 0.095, 0.012))!
    violations = []
    dome_max_v = -90.0
    drum_max_h = -90.0
    pillar_min_abs_h_band = 90.0

    for obj in export_objs:
        if obj.name == "Firespray_Canopy_Glass":
            continue
        for v in obj.data.vertices:
            w = obj.matrix_world @ v.co
            rel = w - EYE_POS
            if rel.y <= 0.05:
                continue
            h_deg = math.degrees(math.atan2(rel.x, rel.y))
            v_deg = math.degrees(math.atan2(rel.z, rel.y))

            if abs(h_deg) <= 14.0 and (-5.0 <= v_deg <= 24.0):
                violations.append((obj.name, h_deg, v_deg, tuple(round(c, 3) for c in w)))

            if obj.name == "Firespray_Dome_Hood" and abs(h_deg) <= 14.0:
                dome_max_v = max(dome_max_v, v_deg)
            if obj.name == "Firespray_Left_Stalk_Pod" and v_deg > -20.0:
                drum_max_h = max(drum_max_h, h_deg)
            if obj.name == "Firespray_Frame_Pillars" and (-5.0 <= v_deg <= 24.0):
                pillar_min_abs_h_band = min(pillar_min_abs_h_band, abs(h_deg))

    print(f"[SIGHTLINE] Dome Hood Apex V (within +-14H): {dome_max_v:+.2f} deg (target ~ -6.5 deg, < -5.0)")
    print(f"[SIGHTLINE] Left Stalk Rightmost H (V>-20):   {drum_max_h:+.2f} deg (target < -15.0 deg)")
    print(f"[SIGHTLINE] Canopy Pillars Min |H| [-5..24V]: {pillar_min_abs_h_band:+.2f} deg (target > 38.0 deg)")
    print(f"[SIGHTLINE] Clear Window Violations:          {len(violations)}")
    if violations:
        for sample in violations[:8]:
            print(f"  VIOLATION: {sample}")
    assert len(violations) == 0, f"Found {len(violations)} opaque vertices inside Clear Combat Window!"


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    print("[FIRESPRAY v0.23.5] Synthesizing 2K/1K PBR textures & materials...")
    mats = _build_all_materials()

    print("[FIRESPRAY v0.23.5] Sculpting film-reference Firespray-31 / Slave I cockpit...")
    hood_obj = _build_dome_hood_and_rails(mats)
    inst_obj, hud_specs = _build_dome_instruments(mats)
    sub_obj = _build_subdash_and_controls(mats, hud_specs)
    stalk_obj = _build_left_stalk_pod(mats, hud_specs)
    pil_obj = _build_canopy_pillars_and_coaming(mats)
    tub_obj = _build_interior_tub(mats)
    glass_obj = _build_canopy_glass(mats)
    hud_obj = _build_hud_mesh(mats, hud_specs)

    export_objs = [
        hood_obj, inst_obj, sub_obj, stalk_obj, pil_obj, tub_obj, glass_obj, hud_obj,
    ]

    # --- Strict Automated Audit: Naming, Tri Count, BBox, Sightlines & HUD Contract ---
    tot_tris = 0
    bb_min = Vector((1e9, 1e9, 1e9))
    bb_max = Vector((-1e9, -1e9, -1e9))

    for obj in export_objs:
        nlow = obj.name.lower()
        if obj.name != "Firespray_Canopy_Glass":
            assert not any(k in nlow for k in ("glass", "canopy", "window")), f"Forbidden glass name: {obj.name}"
        if obj.name != "Firespray_Console_HUD":
            assert "hud" not in nlow, f"Forbidden hud name: {obj.name}"
        for mat in obj.data.materials:
            mlow = mat.name.lower()
            if mat.name != "Firespray_Canopy_Glass":
                assert not any(k in mlow for k in ("glass", "canopy", "window")), f"Forbidden glass mat: {mat.name}"
            if mat.name != "Firespray_cockpit-HUD":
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
        print(f"  Mesh {obj.name:28s}: {tris:6d} tris | mats={[m.name for m in obj.data.materials]}")

    # Verify HUD material is strictly opaque, all UVs in [0..1], 100% faces point toward pilot (normal.y < 0)!
    hud_uv = hud_obj.data.uv_layers.active.data
    u_vals = [d.uv.x for d in hud_uv]
    v_vals = [d.uv.y for d in hud_uv]
    neg_y_faces = sum(1 for p in hud_obj.data.polygons if p.normal.y < 0.0)
    assert neg_y_faces == len(hud_obj.data.polygons), "Not all HUD polygons face pilot (normal.y < 0)!"
    assert min(u_vals) >= 0.0 and max(u_vals) <= 1.0, "HUD U out of [0..1]!"
    assert min(v_vals) >= 0.0 and max(v_vals) <= 1.0, "HUD V out of [0..1]!"

    print(f"[AUDIT] Total Triangles: {tot_tris}")
    print(f"[AUDIT] BBox Blender (X,Y,Z): min=({bb_min.x:.3f}, {bb_min.y:.3f}, {bb_min.z:.3f}) "
          f"max=({bb_max.x:.3f}, {bb_max.y:.3f}, {bb_max.z:.3f})")
    print(f"[AUDIT] HUD UVs: u=[{min(u_vals):.4f}..{max(u_vals):.4f}], v=[{min(v_vals):.4f}..{max(v_vals):.4f}], "
          f"faces_toward_pilot={neg_y_faces}/{len(hud_obj.data.polygons)}")

    _audit_sightlines(export_objs)

    # Select ONLY cockpit geometry for clean packed GLB export!
    bpy.ops.object.select_all(action="DESELECT")
    for obj in export_objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = hood_obj

    print(f"[EXPORT] Exporting packed GLB -> {OUT_GLB}")
    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_normals=True,
        export_image_format="AUTO",
        export_image_quality=90,
    )
    glb_mb = os.path.getsize(OUT_GLB) / (1024.0 * 1024.0)
    print(f"[EXPORT] Done! File size: {glb_mb:.2f} MB ({os.path.getsize(OUT_GLB)} bytes)")

    # Print exact 512x512 HUD_RECTS dictionary for coordinator integration
    print("[HUD_RECTS] Exact 512x512 pixel rect mapping:")
    for k, (x0, y0, x1, y1) in HUD_RECTS.items():
        print(f"  {k:22s}: ({x0:3d}, {y0:3d}, {x1:3d}, {y1:3d})  # {x1 - x0}x{y1 - y0}")

    # Render 6-panel EEVEE studio contact sheet
    _render_studio_contact_sheet()


if __name__ == "__main__":
    main()
