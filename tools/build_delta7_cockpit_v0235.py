# ==============================================================================
# Omega Squadrons v0.23.5 - Film-Reference AAA Delta-7 / Delta-7B Aethersprite
# Jedi Starfighter Cockpit (Episode II: Attack of the Clones + Obi-Wan R4-P17)
#
# Built for Blender 5.3.1 -> Packed GLB for Godot 4 (cockpits/delta7.glb)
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

OUT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\cockpits\delta7.glb"
OUT_STUDIO = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0235_delta7_cockpit_studio.png"
)

TEX_DIR = os.path.join(tempfile.gettempdir(), "delta7_cockpit_v0235_tex")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(os.path.dirname(OUT_STUDIO), exist_ok=True)

# Exact Godot 512x512 HUD atlas pixel rectangles (x0, y0, x1, y1), top-left origin.
# Guaranteed >= 12 px padding between all screens.
HUD_RECTS = {
    "S_ARCH_MAIN":  (8,   8,   252, 384),  # 244x376 - Iconic Episode II arched holo-display
    "S_LEFT_BAY":   (264, 8,   504, 128),  # 240x120 - Upper-left curved blue instrument bay
    "S_RIGHT_BAY":  (264, 140, 504, 260),  # 240x120 - Upper-right curved blue instrument bay
    "S_LEFT_DIAL":  (264, 272, 376, 384),  # 112x112 - Left circular glowing red-ring dial
    "S_RIGHT_DIAL": (392, 272, 504, 384),  # 112x112 - Right circular glowing red-ring dial
    "S_LEFT_SUB":   (8,   396, 164, 504),  # 156x108 - Lower-left recessed blue sub-display
    "S_RIGHT_SUB":  (176, 396, 332, 504),  # 156x108 - Lower-right recessed blue sub-display
    "S_RIGHT_MFD":  (344, 396, 504, 504),  # 160x108 - Starboard orange-bezel swing-arm MFD
}

PILOT_EYE = Vector((0.0, 0.095, 0.012))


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


def _height_to_normal(height_f32, strength=2.4):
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


def _gen_kuat_grey_2k():
    # 2048x2048 Kuat Systems Engineering smooth satin gunmetal-grey painted alloy
    # Fine recessed seams, micro-pebble satin coat, subtle edge wear & crevice AO.
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=701)
    n2 = _fbm_noise(S, S, 4, seed=702)
    rng = np.random.default_rng(703)
    grain = rng.normal(0.0, 1.0, (S // 2, S // 2)).astype(np.float32)
    grain_u = np.asarray(
        Image.fromarray(np.clip(grain * 32 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    panel_im = Image.new("L", (S, S), 192)
    draw = ImageDraw.Draw(panel_im)
    edge_im = Image.new("L", (S, S), 0)
    edraw = ImageDraw.Draw(edge_im)
    rivet_im = Image.new("L", (S, S), 128)
    rdraw = ImageDraw.Draw(rivet_im)

    step = 256
    for x in range(0, S, step):
        draw.line([(x, 0), (x, S)], fill=48, width=4)
        edraw.line([(x + 4, 0), (x + 4, S)], fill=150, width=3)
        edraw.line([(x - 4, 0), (x - 4, S)], fill=135, width=3)
    for y in range(0, S, step):
        draw.line([(0, y), (S, y)], fill=48, width=4)
        edraw.line([(0, y + 4), (S, y + 4)], fill=145, width=3)
    # Recessed precision Kuat hatch sub-panels
    for gy in range(0, S, 512):
        for gx in range(0, S, 512):
            draw.rounded_rectangle([gx + 28, gy + 28, gx + 228, gy + 228], radius=14, outline=72, width=3)
            for (rx, ry) in [(gx + 44, gy + 44), (gx + 212, gy + 44),
                             (gx + 44, gy + 212), (gx + 212, gy + 212)]:
                rdraw.ellipse([rx - 4, ry - 4, rx + 4, ry + 4], fill=55)
                rdraw.ellipse([rx - 2, ry - 2, rx + 2, ry + 2], fill=200)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(1.1)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.6)), dtype=np.float32) / 255.0
    rivet = np.asarray(rivet_im.filter(ImageFilter.GaussianBlur(0.7)), dtype=np.float32) / 255.0

    wear = np.clip(edge * (0.28 + 1.05 * np.clip(n2 - 0.45, 0.0, 1.0)), 0.0, 1.0)
    grime = np.clip((n1 - 0.48) * 1.45, 0.0, 1.0)
    seam_dark = np.clip((0.75 - panel) * 2.1, 0.0, 1.0)

    # Cool satin Kuat battleship/slate gunmetal matching Ref 1/2/3
    base_r = 66.0 + n1 * 16.0 + grain_u * 8.0 - grime * 14.0 + wear * 58.0
    base_g = 71.0 + n1 * 17.0 + grain_u * 8.0 - grime * 15.0 + wear * 60.0
    base_b = 79.0 + n1 * 18.0 + grain_u * 9.0 - grime * 16.0 + wear * 64.0

    ao = np.clip(0.62 + panel * 0.38 - grime * 0.10, 0.32, 1.0)
    ao_bake = 0.78 + 0.22 * ao
    base_r = (base_r * (1.0 - seam_dark * 0.52) + seam_dark * 16.0) * ao_bake
    base_g = (base_g * (1.0 - seam_dark * 0.52) + seam_dark * 17.0) * ao_bake
    base_b = (base_b * (1.0 - seam_dark * 0.50) + seam_dark * 20.0) * ao_bake

    albedo = np.stack([
        np.clip(base_r, 14, 215),
        np.clip(base_g, 16, 220),
        np.clip(base_b, 18, 228),
    ], axis=-1).astype(np.uint8)

    height = panel * 0.55 + (rivet - 0.5) * 0.38 + grain_u * 0.05 + n2 * 0.08
    h_1k = np.asarray(
        Image.fromarray(np.clip(height * 255.0, 0, 255).astype(np.uint8)).resize((1024, 1024), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    normal = _height_to_normal(h_1k, strength=2.1)

    ao_1k = np.asarray(
        Image.fromarray(np.clip(ao * 255.0, 0, 255).astype(np.uint8)).resize((1024, 1024), Image.BILINEAR)
    )
    rough_f = np.clip(0.46 - wear * 0.18 + grime * 0.16 + n2 * 0.08, 0.20, 0.78)
    metal_f = np.clip(0.32 + wear * 0.52 - grime * 0.14, 0.12, 0.90)
    rough_1k = np.asarray(
        Image.fromarray((rough_f * 255.0).astype(np.uint8)).resize((1024, 1024), Image.BILINEAR)
    )
    metal_1k = np.asarray(
        Image.fromarray((metal_f * 255.0).astype(np.uint8)).resize((1024, 1024), Image.BILINEAR)
    )
    orm = np.stack([ao_1k, rough_1k, metal_1k], axis=-1)

    return {
        "albedo": _save_tex(albedo, "delta7_kuat_grey_albedo.jpg", quality=88),
        "normal": _save_tex(normal, "delta7_kuat_grey_normal.png", is_png=True),
        "orm": _save_tex(orm, "delta7_kuat_grey_orm.jpg", quality=88),
    }


def _gen_brushed_alum_1k():
    # 1024x1024 brushed satin machined aluminum for the iconic center holo arch & joints (Ref 2)
    S = 1024
    n1 = _fbm_noise(S, S, 4, seed=711)
    rng = np.random.default_rng(712)
    streak_raw = rng.normal(0.0, 1.0, (S, 32)).astype(np.float32)
    streaks = np.asarray(
        Image.fromarray(np.clip(streak_raw * 48 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    # Subtle machined chamfers and micro-scuffs
    r = np.clip(192.0 + streaks * 28.0 + (n1 - 0.5) * 24.0, 128, 240)
    g = np.clip(196.0 + streaks * 28.0 + (n1 - 0.5) * 24.0, 132, 244)
    b = np.clip(204.0 + streaks * 30.0 + (n1 - 0.5) * 26.0, 138, 250)
    albedo = np.stack([r, g, b], axis=-1).astype(np.uint8)

    height = 0.5 + streaks * 0.24 + (n1 - 0.5) * 0.14
    normal = _height_to_normal(height, strength=1.55)

    ao = np.clip((0.88 + streaks * 0.08) * 255.0, 180, 255).astype(np.uint8)
    rough = np.clip((0.26 - streaks * 0.06 + (n1 - 0.5) * 0.10) * 255.0, 38, 128).astype(np.uint8)
    metal = np.clip((0.91 + (n1 - 0.5) * 0.06) * 255.0, 210, 252).astype(np.uint8)
    orm = np.stack([ao, rough, metal], axis=-1)

    return {
        "albedo": _save_tex(albedo, "delta7_alum_albedo.jpg", quality=90),
        "normal": _save_tex(normal, "delta7_alum_normal.png", is_png=True),
        "orm": _save_tex(orm, "delta7_alum_orm.jpg", quality=90),
    }


def _gen_console_dark_1k():
    # 1024x1024 multi-zone console, rubberized grip/seat leather & backlit emissive atlas!
    # Blender V=0 is image bottom (row S-1), V=1 is image top (row 0).
    # Top half (rows 0..511 -> v: 0.50..1.00):
    #   Left  (cols 0..511   -> u: 0.00..0.50): Zone A - Anodized dark charcoal console metal
    #   Right (cols 512..1023-> u: 0.50..1.00): Zone B - Textured matte black grip & dark leather
    # Bottom half (rows 512..1023 -> v: 0.00..0.50):
    #   cols 0..255    (u: 0.00..0.25): Zone C - Glowing amber-orange emissive (canister rings/keys)
    #   cols 256..511  (u: 0.25..0.50): Zone D - Glowing crimson-red emissive (caution/LEDs/fire)
    #   cols 512..767  (u: 0.50..0.75): Zone E - Satin safety-orange alloy (Ref 1 right MFD bezel)
    #   cols 768..1023 (u: 0.75..1.00): Zone F - Glowing cyan-blue emissive (R4 logic / side aux)
    S = 1024
    half = S // 2
    q = S // 4
    n1 = _fbm_noise(S, S, 5, seed=721)
    n2 = _fbm_noise(S, S, 4, seed=722)

    albedo = np.zeros((S, S, 3), dtype=np.float32)
    emissive = np.zeros((S, S, 3), dtype=np.float32)
    height = np.full((S, S), 0.5, dtype=np.float32)
    rough = np.full((S, S), 0.50, dtype=np.float32)
    metal = np.full((S, S), 0.35, dtype=np.float32)
    ao = np.full((S, S), 0.90, dtype=np.float32)

    # Zone A: Anodized dark charcoal metal (rows 0..511, cols 0..511)
    albedo[:half, :half, 0] = 28.0 + n1[:half, :half] * 14.0
    albedo[:half, :half, 1] = 30.0 + n1[:half, :half] * 15.0
    albedo[:half, :half, 2] = 35.0 + n1[:half, :half] * 16.0
    rough[:half, :half] = 0.42 + n2[:half, :half] * 0.16
    metal[:half, :half] = 0.48 + n1[:half, :half] * 0.18
    height[:half, :half] = 0.50 + (n2[:half, :half] - 0.5) * 0.14

    # Zone B: Textured dark grip rubber & Jedi seat leather (rows 0..511, cols 512..1023)
    rng = np.random.default_rng(723)
    pebble = rng.normal(0.0, 1.0, (half // 2, half // 2)).astype(np.float32)
    pebble_u = np.asarray(
        Image.fromarray(np.clip(pebble * 52 + 128, 0, 255).astype(np.uint8)).resize((half, half), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5
    albedo[:half, half:, 0] = 34.0 + n1[:half, half:] * 14.0 + pebble_u * 8.0
    albedo[:half, half:, 1] = 35.0 + n1[:half, half:] * 14.0 + pebble_u * 8.0
    albedo[:half, half:, 2] = 39.0 + n1[:half, half:] * 15.0 + pebble_u * 8.0
    rough[:half, half:] = 0.72 + n2[:half, half:] * 0.16
    metal[:half, half:] = 0.04
    height[:half, half:] = 0.50 + pebble_u * 0.45 + (n1[:half, half:] - 0.5) * 0.12

    # Subtle stitched cushion ribbing on Zone B
    for rx in range(half + 64, S, 64):
        height[:half, rx - 2:rx + 2] -= 0.18
        albedo[:half, rx - 2:rx + 2, :] *= 0.68

    # Zone C: Glowing amber-orange (rows 512..1023, cols 0..255)
    albedo[half:, 0:q, 0] = 255.0
    albedo[half:, 0:q, 1] = 162.0
    albedo[half:, 0:q, 2] = 36.0
    emissive[half:, 0:q, 0] = 255.0
    emissive[half:, 0:q, 1] = 148.0
    emissive[half:, 0:q, 2] = 28.0
    rough[half:, 0:q] = 0.20
    metal[half:, 0:q] = 0.05

    # Zone D: Glowing crimson-red (rows 512..1023, cols 256..511)
    albedo[half:, q:2 * q, 0] = 248.0
    albedo[half:, q:2 * q, 1] = 34.0
    albedo[half:, q:2 * q, 2] = 26.0
    emissive[half:, q:2 * q, 0] = 255.0
    emissive[half:, q:2 * q, 1] = 28.0
    emissive[half:, q:2 * q, 2] = 22.0
    rough[half:, q:2 * q] = 0.18
    metal[half:, q:2 * q] = 0.05

    # Zone E: Satin safety-orange painted metal (Ref 1 orange MFD bezel, cols 512..767)
    albedo[half:, 2 * q:3 * q, 0] = 216.0 + (n1[half:, 2 * q:3 * q] - 0.5) * 26.0
    albedo[half:, 2 * q:3 * q, 1] = 114.0 + (n1[half:, 2 * q:3 * q] - 0.5) * 20.0
    albedo[half:, 2 * q:3 * q, 2] = 28.0 + (n1[half:, 2 * q:3 * q] - 0.5) * 14.0
    emissive[half:, 2 * q:3 * q, :] = 0.0
    rough[half:, 2 * q:3 * q] = 0.38 + n2[half:, 2 * q:3 * q] * 0.14
    metal[half:, 2 * q:3 * q] = 0.22

    # Zone F: Glowing electric cyan-blue (cols 768..1023) - segmented logic / aux light bar
    albedo[half:, 3 * q:S, 0] = 44.0
    albedo[half:, 3 * q:S, 1] = 198.0
    albedo[half:, 3 * q:S, 2] = 255.0
    emissive[half:, 3 * q:S, 0] = 38.0
    emissive[half:, 3 * q:S, 1] = 186.0
    emissive[half:, 3 * q:S, 2] = 255.0
    # Crisp dark micro-matrix dots inside Zone F so R4 logic & sidewall aux look hi-tech!
    for gy in range(half + 24, S - 16, 42):
        emissive[gy:gy + 6, 3 * q:S, :] *= 0.18
        albedo[gy:gy + 6, 3 * q:S, :] *= 0.25
    for gx in range(3 * q + 18, S - 10, 32):
        emissive[half:, gx:gx + 5, :] *= 0.22
        albedo[half:, gx:gx + 5, :] *= 0.30
    rough[half:, 3 * q:S] = 0.18
    metal[half:, 3 * q:S] = 0.06

    alb_u8 = np.clip(albedo, 0, 255).astype(np.uint8)
    emi_u8 = np.clip(emissive, 0, 255).astype(np.uint8)
    normal = _height_to_normal(height, strength=2.2)
    orm = np.stack([
        np.clip(ao * 255.0, 0, 255).astype(np.uint8),
        np.clip(rough * 255.0, 0, 255).astype(np.uint8),
        np.clip(metal * 255.0, 0, 255).astype(np.uint8),
    ], axis=-1)

    return {
        "albedo": _save_tex(alb_u8, "delta7_console_albedo.jpg", quality=90),
        "normal": _save_tex(normal, "delta7_console_normal.png", is_png=True),
        "orm": _save_tex(orm, "delta7_console_orm.jpg", quality=90),
        "emissive": _save_tex(emi_u8, "delta7_console_emissive.jpg", quality=90),
    }


def _gen_hull_exterior_2k():
    # 2048x2048 Delta-7 Aethersprite Exterior Hull PBR Atlas:
    #   u: 0.00..0.50 -> Weathered Kuat warm off-white / cream armor plating
    #   u: 0.50..1.00, v: 0.50..1.00 (rows 0..1023) -> Weathered Republic crimson-red paint
    #   u: 0.50..1.00, v: 0.00..0.50 (rows 1024..2047) -> Galactic Republic 8-spoked roundel on crimson!
    S = 2048
    half = S // 2
    n1 = _fbm_noise(S, S, 5, seed=731)
    n2 = _fbm_noise(S, S, 4, seed=732)
    # Aerodynamic longitudinal streaks along V (rows)
    rng = np.random.default_rng(733)
    streak = rng.normal(0.0, 1.0, (32, S)).astype(np.float32)
    streak_v = np.asarray(
        Image.fromarray(np.clip(streak * 44 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    wear = np.clip((n2 - 0.56) * 2.8, 0.0, 1.0)
    grime = np.clip((n1 - 0.45) * 1.9, 0.0, 1.0)

    albedo = np.zeros((S, S, 3), dtype=np.float32)
    # Left half: Weathered Kuat cream/off-white (Ref 1 & Ref 3!)
    albedo[:, :half, 0] = 194.0 - grime[:, :half] * 48.0 + streak_v[:, :half] * 18.0 - wear[:, :half] * 46.0
    albedo[:, :half, 1] = 186.0 - grime[:, :half] * 49.0 + streak_v[:, :half] * 18.0 - wear[:, :half] * 44.0
    albedo[:, :half, 2] = 169.0 - grime[:, :half] * 50.0 + streak_v[:, :half] * 16.0 - wear[:, :half] * 38.0

    # Right half: Weathered Republic deep crimson-maroon (Ref 1 & Ref 3!)
    albedo[:, half:, 0] = 128.0 - grime[:, half:] * 34.0 + streak_v[:, half:] * 16.0 - wear[:, half:] * 18.0
    albedo[:, half:, 1] = 43.0 - grime[:, half:] * 16.0 + streak_v[:, half:] * 10.0 + wear[:, half:] * 38.0
    albedo[:, half:, 2] = 39.0 - grime[:, half:] * 14.0 + streak_v[:, half:] * 10.0 + wear[:, half:] * 42.0

    alb_im = Image.fromarray(np.clip(albedo, 0, 255).astype(np.uint8))
    h_im = Image.new("L", (S, S), 190)
    ad = ImageDraw.Draw(alb_im)
    hd = ImageDraw.Draw(h_im)

    # Soft, authentic ILM-scale hull armor seams & diagonal inspection plates (no harsh black grid!)
    for x in range(0, S, 256):
        ad.line([(x, 0), (x, S)], fill=(72, 66, 62), width=3)
        hd.line([(x, 0), (x, S)], fill=92, width=3)
    for y in range(0, S, 512):
        ad.line([(0, y), (S, y)], fill=(72, 66, 62), width=3)
        hd.line([(0, y), (S, y)], fill=92, width=3)
    # Diagonal weathered Kuat armor inspection panels & metallic edge chips
    for y in range(128, S, 512):
        ad.line([(20, y), (half - 20, y + 110)], fill=(86, 78, 72), width=3)
        hd.line([(20, y), (half - 20, y + 110)], fill=104, width=3)
        ad.rectangle([half + 48, y + 24, S - 48, y + 144], outline=(62, 32, 30), width=3)
        hd.rectangle([half + 48, y + 24, S - 48, y + 144], outline=96, width=3)

    # Bottom-Right Quadrant (rows 1024..2047, cols 1024..2047 -> u: 0.5..1.0, v: 0.0..0.5):
    # Crisp Galactic Republic 8-Spoked Open Circle Roundel (Ref 1!)
    rcx, rcy = 1536, 1536
    ad.ellipse([rcx - 360, rcy - 360, rcx + 360, rcy + 360], fill=(22, 22, 26), outline=(210, 204, 192), width=18)
    ad.ellipse([rcx - 315, rcy - 315, rcx + 315, rcy + 315], outline=(218, 212, 200), width=14)
    # 8 tapered spokes connecting outer ring to inner hub
    for k in range(8):
        a0 = math.radians(k * 45.0 - 11.0)
        a1 = math.radians(k * 45.0 + 11.0)
        a2 = math.radians(k * 45.0 + 6.5)
        a3 = math.radians(k * 45.0 - 6.5)
        r_out, r_in = 304.0, 128.0
        poly = [
            (rcx + math.cos(a0) * r_out, rcy + math.sin(a0) * r_out),
            (rcx + math.cos(a1) * r_out, rcy + math.sin(a1) * r_out),
            (rcx + math.cos(a2) * r_in, rcy + math.sin(a2) * r_in),
            (rcx + math.cos(a3) * r_in, rcy + math.sin(a3) * r_in),
        ]
        ad.polygon(poly, fill=(214, 208, 196))
        # Dark outer notch recess
        an0 = math.radians(k * 45.0 - 3.6)
        an1 = math.radians(k * 45.0 + 3.6)
        npoly = [
            (rcx + math.cos(an0) * 314, rcy + math.sin(an0) * 314),
            (rcx + math.cos(an1) * 314, rcy + math.sin(an1) * 314),
            (rcx + math.cos(an1) * 238, rcy + math.sin(an1) * 238),
            (rcx + math.cos(an0) * 238, rcy + math.sin(an0) * 238),
        ]
        ad.polygon(npoly, fill=(24, 24, 28))
    ad.ellipse([rcx - 134, rcy - 134, rcx + 134, rcy + 134], fill=(24, 24, 28), outline=(214, 208, 196), width=16)
    hd.ellipse([rcx - 360, rcy - 360, rcx + 360, rcy + 360], outline=65, width=10)

    # Blend subtle weathering over roundel so it looks genuinely painted onto hull
    alb_arr = np.asarray(alb_im, dtype=np.float32)
    alb_arr = alb_arr * (0.86 + 0.14 * (1.0 - grime[:, :, None]))
    alb_u8 = np.clip(alb_arr, 12, 238).astype(np.uint8)

    h_arr = np.asarray(h_im.filter(ImageFilter.GaussianBlur(1.1)), dtype=np.float32) / 255.0 + n1 * 0.10
    h_1k = np.asarray(
        Image.fromarray(np.clip(h_arr * 255.0, 0, 255).astype(np.uint8)).resize((1024, 1024), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    normal = _height_to_normal(h_1k, strength=2.4)

    ao_1k = np.asarray(
        Image.fromarray(np.clip((0.70 + h_arr * 0.30) * 255.0, 110, 255).astype(np.uint8)).resize((1024, 1024), Image.BILINEAR)
    )
    rough_f = np.clip(0.48 + grime * 0.20 - wear * 0.16, 0.24, 0.84)
    metal_f = np.clip(0.18 + wear * 0.56, 0.08, 0.84)
    rough_1k = np.asarray(
        Image.fromarray((rough_f * 255.0).astype(np.uint8)).resize((1024, 1024), Image.BILINEAR)
    )
    metal_1k = np.asarray(
        Image.fromarray((metal_f * 255.0).astype(np.uint8)).resize((1024, 1024), Image.BILINEAR)
    )
    orm = np.stack([ao_1k, rough_1k, metal_1k], axis=-1)

    return {
        "albedo": _save_tex(alb_u8, "delta7_hull_albedo.jpg", quality=88),
        "normal": _save_tex(normal, "delta7_hull_normal.png", is_png=True),
        "orm": _save_tex(orm, "delta7_hull_orm.jpg", quality=88),
    }


def _gen_r4p17_dome_1k():
    # 1024x1024 Obi-Wan's weathered crimson-red & silver R4-P17 astromech dome!
    # Cylindrical UV: u = azimuth [0..1], v = height [0=bottom skirt .. 1=crown apex]
    # Note PIL row 0 = v=1.0 (top crown), row S-1 = v=0.0 (bottom collar)
    S = 1024
    n1 = _fbm_noise(S, S, 5, seed=741)
    n2 = _fbm_noise(S, S, 5, seed=742)
    n3 = _fbm_noise(S, S, 6, seed=745)
    mottle = np.clip((n2 - 0.48) * 3.2, 0.0, 1.0)
    speckle = np.clip((n3 - 0.58) * 4.5, 0.0, 1.0)
    scuff = np.clip((n1 - 0.56) * 2.8, 0.0, 1.0)

    albedo = np.zeros((S, S, 3), dtype=np.float32)
    rough = np.full((S, S), 0.44, dtype=np.float32)
    metal = np.full((S, S), 0.44, dtype=np.float32)
    emissive = np.zeros((S, S, 3), dtype=np.float32)

    # Base crimson-red heavily battle-weathered Obi-Wan R4-P17 paint (Ref 1 & Ref 3!)
    albedo[:, :, 0] = 134.0 - mottle * 64.0 - speckle * 52.0 + scuff * 44.0
    albedo[:, :, 1] = 44.0 - mottle * 22.0 - speckle * 20.0 + scuff * 56.0
    albedo[:, :, 2] = 40.0 - mottle * 18.0 - speckle * 18.0 + scuff * 60.0
    rough[:, :] = np.clip(0.42 + mottle * 0.24 + speckle * 0.22 - scuff * 0.16, 0.22, 0.88)
    metal[:, :] = np.clip(0.36 + scuff * 0.48 - speckle * 0.22, 0.12, 0.88)

    # Top crown cap (rows 0..275 -> v: 0.73..1.00): weathered brushed silver/off-white crown panels!
    albedo[:275, :, 0] = 178.0 - mottle[:275, :] * 54.0 + (n1[:275, :] - 0.5) * 22.0
    albedo[:275, :, 1] = 176.0 - mottle[:275, :] * 56.0 + (n1[:275, :] - 0.5) * 22.0
    albedo[:275, :, 2] = 172.0 - mottle[:275, :] * 58.0 + (n1[:275, :] - 0.5) * 24.0
    metal[:275, :] = 0.68
    rough[:275, :] = 0.34 + mottle[:275, :] * 0.24

    # Lower metallic perimeter skirt band (rows 760..920 -> v: 0.10..0.26): weathered silver alloy!
    albedo[760:920, :, 0] = 148.0 - mottle[760:920, :] * 48.0
    albedo[760:920, :, 1] = 148.0 - mottle[760:920, :] * 48.0
    albedo[760:920, :, 2] = 152.0 - mottle[760:920, :] * 46.0
    metal[760:920, :] = 0.72
    rough[760:920, :] = 0.36 + mottle[760:920, :] * 0.20

    # Bottom recessed socket collar (rows 920..1024): deep weathered crimson/shadow
    albedo[920:, :, 0] = 74.0 - mottle[920:, :] * 26.0
    albedo[920:, :, 1] = 28.0 - mottle[920:, :] * 12.0
    albedo[920:, :, 2] = 26.0 - mottle[920:, :] * 12.0

    alb_im = Image.fromarray(np.clip(albedo, 12, 232).astype(np.uint8))
    h_im = Image.new("L", (S, S), 186)
    emi_im = Image.new("RGB", (S, S), (0, 0, 0))
    ad = ImageDraw.Draw(alb_im)
    hd = ImageDraw.Draw(h_im)
    ed = ImageDraw.Draw(emi_im)

    # Crisp horizontal dome seam rings
    for y in (274, 480, 758, 918):
        ad.line([(0, y), (S, y)], fill=(30, 24, 24), width=6)
        hd.line([(0, y), (S, y)], fill=40, width=6)

    # Radial crown panel seams & trapezoidal metallic armor plates around mid-dome (8 bays)
    for k in range(8):
        cx = int(k * (S / 8.0))
        ad.line([(cx, 0), (cx, 274)], fill=(38, 34, 34), width=5)
        hd.line([(cx, 0), (cx, 274)], fill=48, width=5)
        # Silver-framed recessed astromech panel bay on lower mid-dome
        bx0 = cx + 22
        bx1 = cx + 106
        if k % 2 == 0:
            ad.rectangle([bx0, 520, bx1, 725], fill=(138, 138, 144), outline=(36, 32, 32), width=5)
            hd.rectangle([bx0, 520, bx1, 725], outline=45, width=5)
            ad.rectangle([bx0 + 12, 540, bx1 - 12, 608], fill=(96, 36, 34), outline=(44, 38, 38), width=3)
        else:
            ad.rectangle([bx0, 535, bx1, 718], fill=(112, 38, 34), outline=(32, 26, 26), width=4)
            hd.rectangle([bx0, 535, bx1, 718], outline=48, width=4)
            # Small silver telemetry trim bar
            ad.rectangle([bx0 + 14, 650, bx1 - 14, 692], fill=(154, 154, 160), outline=(40, 38, 38), width=3)

    # Subtle glowing crimson/pink status lens on lower skirt (Ref 1!)
    ad.ellipse([610, 808, 656, 854], fill=(240, 128, 138), outline=(48, 44, 44), width=4)
    ed.ellipse([616, 814, 650, 848], fill=(220, 72, 86))

    # Crisp crimson ring border separating crown segments (Ref 1 & Ref 3)
    ad.rectangle([0, 264, S, 282], fill=(104, 34, 30))

    alb_u8 = np.asarray(alb_im, dtype=np.uint8)
    emi_u8 = np.asarray(emi_im, dtype=np.uint8)
    h_arr = np.asarray(h_im.filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32) / 255.0 + n1 * 0.10
    normal = _height_to_normal(h_arr, strength=2.4)
    ao = np.clip((0.72 + h_arr * 0.28 - mottle * 0.14) * 255.0, 95, 255).astype(np.uint8)
    orm = np.stack([
        ao,
        np.clip(rough * 255.0, 48, 225).astype(np.uint8),
        np.clip(metal * 255.0, 35, 225).astype(np.uint8),
    ], axis=-1)

    return {
        "albedo": _save_tex(alb_u8, "delta7_r4_albedo.jpg", quality=90),
        "normal": _save_tex(normal, "delta7_r4_normal.png", is_png=True),
        "orm": _save_tex(orm, "delta7_r4_orm.jpg", quality=90),
        "emissive": _save_tex(emi_u8, "delta7_r4_emissive.jpg", quality=90),
    }


def _gen_hud_diagnostic_512():
    # Exact 512x512 diagnostic preview matching Episode II Ref 1, Ref 2 & Ref 3!
    # Verifies upright, non-mirrored UV orientation on EVERY screen.
    S = 512
    im = Image.new("RGB", (S, S), (4, 8, 14))
    d = ImageDraw.Draw(im)
    f15 = _load_pil_font(15)
    f13 = _load_pil_font(13)
    f11 = _load_pil_font(11)
    f9 = _load_pil_font(9)

    cyn = (24, 206, 255)
    cyn_hi = (118, 240, 255)
    blu_dk = (4, 12, 34)
    blu_mid = (14, 72, 168)
    mag = (255, 22, 92)
    red = (255, 38, 34)
    amb = (255, 162, 36)
    grn = (48, 245, 178)
    wht = (224, 244, 255)

    # ------------------------------------------------------------------
    # 1. S_ARCH_MAIN (8, 8, 252, 384) -> 244 x 376 (Iconic Episode II Arched Holo!)
    # ------------------------------------------------------------------
    ax0, ay0, ax1, ay1 = HUD_RECTS["S_ARCH_MAIN"]
    d.rectangle([ax0, ay0, ax1, ay1], fill=(3, 10, 26), outline=cyn, width=3)
    # Subtle holographic horizontal scanlines
    for sy in range(ay0 + 4, ay1 - 4, 5):
        d.line([(ax0 + 3, sy), (ax1 - 3, sy)], fill=(6, 20, 46), width=1)

    # Upper arched targeting azimuth ring (Ref 2 & Ref 3!)
    acx, acy = 130, 118
    d.ellipse([acx - 94, acy - 94, acx + 94, acy + 94], outline=blu_mid, width=6)
    d.ellipse([acx - 84, acy - 84, acx + 84, acy + 84], outline=cyn, width=3)
    d.ellipse([acx - 62, acy - 62, acx + 62, acy + 62], outline=(36, 138, 215), width=2)
    # Segmented radial ticks & compass notches on azimuth ring
    for k in range(24):
        ang = math.radians(k * 15.0)
        r_in = 74 if (k % 3 == 0) else 80
        r_out = 96 if (k % 3 == 0) else 91
        d.line([
            (acx + math.cos(ang) * r_in, acy + math.sin(ang) * r_in),
            (acx + math.cos(ang) * r_out, acy + math.sin(ang) * r_out),
        ], fill=cyn_hi if (k % 3 == 0) else cyn, width=2)
    # Aiming radial pointer needle (Ref 2!)
    d.line([(acx, acy + 52), (acx - 24, acy + 8)], fill=cyn_hi, width=3)
    d.line([(acx + 28, acy - 92), (acx + 14, acy - 54)], fill=cyn_hi, width=2)
    d.text((acx - 42, acy - 34), "DELTA-7B", fill=cyn_hi, font=f13)
    d.text((acx - 36, acy - 14), "TGT LOCK", fill=red, font=f11)

    # Mid Aurebesh/HUD status headers (red & cyan just like Ref 2!)
    d.rectangle([ax0 + 16, 214, ax0 + 28, 226], outline=red, width=2)
    d.rectangle([ax0 + 32, 214, ax0 + 44, 226], outline=red, width=2)
    d.text((ax0 + 16, 230), "SLAVE-I TGT", fill=red, font=f11)
    d.text((ax0 + 148, 230), "SHD 96%", fill=cyn_hi, font=f11)
    d.line([(ax0 + 14, 246), (ax1 - 14, 246)], fill=blu_mid, width=2)

    # Dual circular scopes: LEFT red/magenta threat ring, RIGHT cyan Delta-7 schematic (Ref 2!)
    lcx, lcy = 68, 294
    d.ellipse([lcx - 42, lcy - 42, lcx + 42, lcy + 42], fill=(42, 8, 26), outline=mag, width=5)
    d.ellipse([lcx - 31, lcy - 31, lcx + 31, lcy + 31], outline=red, width=2)
    # Target wireframe inside red ring
    d.polygon([(lcx - 20, lcy + 8), (lcx + 18, lcy - 14), (lcx + 8, lcy + 14)], outline=(255, 148, 180), fill=(118, 18, 54))

    rcx, rcy = 192, 294
    d.ellipse([rcx - 42, rcy - 42, rcx + 42, rcy + 42], fill=(8, 34, 58), outline=cyn, width=4)
    d.ellipse([rcx - 31, rcy - 31, rcx + 31, rcy + 31], outline=cyn_hi, width=2)
    # Delta-7 wedge fighter wireframe inside cyan ring (Ref 2 & Ref 3!)
    d7_poly = [
        (rcx, rcy - 24), (rcx + 20, rcy + 18), (rcx + 6, rcy + 14),
        (rcx, rcy + 20), (rcx - 6, rcy + 14), (rcx - 20, rcy + 18),
    ]
    d.polygon(d7_poly, outline=cyn_hi, fill=(22, 118, 178))
    d.line([(rcx, rcy - 24), (rcx, rcy + 18)], fill=wht, width=2)

    # Center vertical equalizer waveform between the two rings (Ref 2 & Ref 3!)
    for bi in range(7):
        bx = 114 + bi * 5
        bh = 10 + ((bi * 13) % 24)
        d.rectangle([bx, 294 - bh, bx + 3, 294 + bh], fill=cyn_hi if bi % 2 == 0 else grn)

    # Bottom notched 22-bar glowing cyan energy/throttle strip (Ref 2 & Ref 3!)
    d.rectangle([ax0 + 22, 346, ax1 - 22, 378], fill=(10, 34, 68), outline=cyn_hi, width=2)
    for si in range(20):
        sx = ax0 + 28 + si * 9
        col = cyn_hi if si < 15 else (26, 68, 112)
        d.rectangle([sx, 352, sx + 6, 372], fill=col)

    # ------------------------------------------------------------------
    # 2. S_LEFT_BAY (264, 8, 504, 128) -> Upper-Left Curved Blue Bay (Ref 2 & Ref 3!)
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["S_LEFT_BAY"]
    d.rectangle([x0, y0, x1, y1], fill=(6, 18, 56), outline=cyn, width=3)
    d.rectangle([x0 + 6, y0 + 6, x1 - 6, y0 + 30], fill=(12, 42, 112))
    d.text((x0 + 14, y0 + 11), "WEAPONS / ABILITIES", fill=cyn_hi, font=f13)
    rows_l = [("LASER", 0.72, cyn_hi), ("BOOST", 0.90, grn), ("REPAIR", 0.65, amb)]
    for ri, (lbl, frac, col) in enumerate(rows_l):
        ry = y0 + 40 + ri * 26
        d.rectangle([x0 + 12, ry + 3, x0 + 26, ry + 15], fill=red)
        d.text((x0 + 34, ry + 1), lbl, fill=wht, font=f11)
        for seg in range(10):
            sx = x0 + 96 + seg * 13
            d.rectangle([sx, ry + 3, sx + 9, ry + 16], fill=col if seg < int(frac * 10) else (16, 40, 88))

    # ------------------------------------------------------------------
    # 3. S_RIGHT_BAY (264, 140, 504, 260) -> Upper-Right Curved Blue Bay (Ref 2!)
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["S_RIGHT_BAY"]
    d.rectangle([x0, y0, x1, y1], fill=(6, 18, 56), outline=cyn, width=3)
    d.rectangle([x0 + 6, y0 + 6, x1 - 6, y0 + 30], fill=(12, 42, 112))
    d.text((x0 + 14, y0 + 11), "JEDI NAV / VITALS", fill=cyn_hi, font=f13)
    rows_r = [("SHIELD", 0.96, cyn_hi), ("HULL", 0.88, grn), ("SPEED", 0.68, amb)]
    for ri, (lbl, frac, col) in enumerate(rows_r):
        ry = y0 + 40 + ri * 26
        d.rectangle([x0 + 12, ry + 3, x0 + 26, ry + 15], fill=red)
        d.text((x0 + 34, ry + 1), lbl, fill=wht, font=f11)
        for seg in range(10):
            sx = x0 + 96 + seg * 13
            d.rectangle([sx, ry + 3, sx + 9, ry + 16], fill=col if seg < int(frac * 10) else (16, 40, 88))

    # ------------------------------------------------------------------
    # 4 & 5. S_LEFT_DIAL & S_RIGHT_DIAL (Circular Blue-Halo + Crimson-Ring Pods, Ref 2!)
    # ------------------------------------------------------------------
    for key, lbl, val in [("S_LEFT_DIAL", "THR", "68%"), ("S_RIGHT_DIAL", "SHD", "96%")]:
        x0, y0, x1, y1 = HUD_RECTS[key]
        dcx, dcy = (x0 + x1) // 2, (y0 + y1) // 2
        d.ellipse([dcx - 52, dcy - 52, dcx + 52, dcy + 52], fill=(6, 16, 42), outline=cyn, width=5)
        d.ellipse([dcx - 40, dcy - 40, dcx + 40, dcy + 40], fill=(22, 6, 10), outline=red, width=5)
        d.ellipse([dcx - 28, dcy - 28, dcx + 28, dcy + 28], outline=amb, width=2)
        d.line([(dcx - 38, dcy), (dcx - 16, dcy)], fill=red, width=3)
        d.line([(dcx + 16, dcy), (dcx + 38, dcy)], fill=red, width=3)
        d.text((dcx - 14, dcy - 18), lbl, fill=amb, font=f11)
        d.text((dcx - 15, dcy + 4), val, fill=wht, font=f11)

    # ------------------------------------------------------------------
    # 6. S_LEFT_SUB (8, 396, 164, 504) -> Lower-Left Blue Sub-Display (Ref 3!)
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["S_LEFT_SUB"]
    d.rectangle([x0, y0, x1, y1], fill=(6, 16, 48), outline=cyn, width=3)
    d.text((x0 + 12, y0 + 10), "PWR BAL", fill=cyn_hi, font=f13)
    for si, (nm, col, v) in enumerate([("ENG", amb, 0.8), ("LAS", red, 0.6), ("SHD", cyn, 0.9)]):
        sy = y0 + 34 + si * 22
        d.text((x0 + 12, sy), nm, fill=wht, font=f11)
        d.rectangle([x0 + 48, sy + 2, x0 + 48 + int(96 * v), sy + 14], fill=col)

    # ------------------------------------------------------------------
    # 7. S_RIGHT_SUB (176, 396, 332, 504) -> Lower-Right Blue Sub-Display (Ref 3!)
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["S_RIGHT_SUB"]
    d.rectangle([x0, y0, x1, y1], fill=(6, 16, 48), outline=cyn, width=3)
    d.text((x0 + 12, y0 + 10), "R4-P17 LINK", fill=cyn_hi, font=f13)
    # Mini Delta-7 top-down icon
    mcx, mcy = x0 + 46, y0 + 66
    d.polygon([(mcx, mcy - 22), (mcx + 22, mcy + 18), (mcx - 22, mcy + 18)], outline=cyn_hi, fill=(14, 72, 138))
    d.text((x0 + 82, y0 + 42), "ASTROM", fill=grn, font=f11)
    d.text((x0 + 82, y0 + 60), "ONLINE", fill=cyn_hi, font=f11)
    d.text((x0 + 82, y0 + 78), "HYPER: OK", fill=amb, font=f9)

    # ------------------------------------------------------------------
    # 8. S_RIGHT_MFD (344, 396, 504, 504) -> Starboard Orange-Bezel Tactical MFD (Ref 1!)
    # ------------------------------------------------------------------
    x0, y0, x1, y1 = HUD_RECTS["S_RIGHT_MFD"]
    d.rectangle([x0, y0, x1, y1], fill=(6, 26, 32), outline=grn, width=3)
    d.rectangle([x0 + 4, y0 + 4, x1 - 4, y0 + 24], fill=(14, 68, 74))
    d.text((x0 + 14, y0 + 8), "TACTICAL GRID", fill=amb, font=f13)
    # Crisp cyan/teal matrix grid matching Ref 1 orange pod screen!
    for row in range(3):
        for col_i in range(4):
            gx = x0 + 12 + col_i * 35
            gy = y0 + 32 + row * 22
            fill_c = grn if (row == 0 and col_i < 3) else ((24, 128, 136) if (row + col_i) % 2 == 0 else (12, 62, 68))
            d.rectangle([gx, gy, gx + 29, gy + 16], fill=fill_c, outline=cyn_hi, width=1)

    path = os.path.join(TEX_DIR, "delta7_hud_diagnostic.png")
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
    alb_tex.location = (-380, 260)
    alb_tex.image = _load_packed_image(tex_paths["albedo"], "sRGB")
    nt.links.new(alb_tex.outputs["Color"], bsdf.inputs["Base Color"])

    orm_tex = nt.nodes.new("ShaderNodeTexImage")
    orm_tex.location = (-440, -40)
    orm_tex.image = _load_packed_image(tex_paths["orm"], "Non-Color")
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-160, -40)
    nt.links.new(orm_tex.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    if "normal" in tex_paths:
        nrm_tex = nt.nodes.new("ShaderNodeTexImage")
        nrm_tex.location = (-440, -340)
        nrm_tex.image = _load_packed_image(tex_paths["normal"], "Non-Color")
        nrm_map = nt.nodes.new("ShaderNodeNormalMap")
        nrm_map.location = (-120, -340)
        nrm_map.inputs["Strength"].default_value = normal_strength
        nt.links.new(nrm_tex.outputs["Color"], nrm_map.inputs["Color"])
        nt.links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])

    if "emissive" in tex_paths and emissive_strength > 0.0:
        emi_tex = nt.nodes.new("ShaderNodeTexImage")
        emi_tex.location = (-440, -620)
        emi_tex.image = _load_packed_image(tex_paths["emissive"], "sRGB")
        nt.links.new(emi_tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emissive_strength

    if coat_weight > 0.0:
        bsdf.inputs["Coat Weight"].default_value = coat_weight
        bsdf.inputs["Coat Roughness"].default_value = coat_rough

    return mat


def _build_all_materials():
    mats = {}
    mats["kuat_grey"] = _make_pbr_mat(
        "Delta7_Kuat_Grey", _gen_kuat_grey_2k(), normal_strength=0.85, coat_weight=0.14, coat_rough=0.36
    )
    mats["alum"] = _make_pbr_mat(
        "Delta7_Brushed_Alum", _gen_brushed_alum_1k(), normal_strength=0.65, coat_weight=0.22, coat_rough=0.20
    )
    mats["console"] = _make_pbr_mat(
        "Delta7_Console_Dark", _gen_console_dark_1k(), normal_strength=0.90, emissive_strength=3.2
    )
    mats["hull"] = _make_pbr_mat(
        "Delta7_Hull_Exterior", _gen_hull_exterior_2k(), normal_strength=0.85, coat_weight=0.10, coat_rough=0.40
    )
    mats["r4_dome"] = _make_pbr_mat(
        "Delta7_R4P17_Dome", _gen_r4p17_dome_1k(), normal_strength=0.90, emissive_strength=2.2,
        coat_weight=0.26, coat_rough=0.30
    )

    # ONLY material allowed to contain "canopy", "glass", or "window"!
    gmat = bpy.data.materials.new(name="Delta7_Canopy_Glass")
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
    g_bsdf.inputs["Base Color"].default_value = (0.72, 0.88, 0.98, 1.0)
    g_bsdf.inputs["Metallic"].default_value = 0.03
    g_bsdf.inputs["Roughness"].default_value = 0.025
    g_bsdf.inputs["IOR"].default_value = 1.48
    g_bsdf.inputs["Alpha"].default_value = 0.048
    g_bsdf.inputs["Coat Weight"].default_value = 0.48
    g_bsdf.inputs["Coat Roughness"].default_value = 0.025
    if "Specular IOR Level" in g_bsdf.inputs:
        g_bsdf.inputs["Specular IOR Level"].default_value = 0.35
    nt.links.new(g_bsdf.outputs["BSDF"], g_out.inputs["Surface"])
    mats["glass"] = gmat

    # ONLY material allowed to contain "hud"! Strictly OPAQUE for Godot SubViewport swap!
    hmat = bpy.data.materials.new(name="Delta7_cockpit-HUD")
    if hmat.node_tree is None:
        hmat.use_nodes = True
    try:
        hmat.surface_render_method = "OPAQUE"
    except Exception:
        pass
    try:
        hmat.blend_method = "OPAQUE"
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
    h_bsdf.inputs["Emission Strength"].default_value = 2.05
    h_bsdf.inputs["Roughness"].default_value = 0.18
    h_bsdf.inputs["Metallic"].default_value = 0.04
    h_bsdf.inputs["Alpha"].default_value = 1.0
    h_bsdf.inputs["Coat Weight"].default_value = 0.42
    h_bsdf.inputs["Coat Roughness"].default_value = 0.10
    nt.links.new(h_bsdf.outputs["BSDF"], h_out.inputs["Surface"])
    mats["hud"] = hmat

    return mats


# ==============================================================================
# 3. BMESH GEOMETRY HELPERS (High-Res Beveled, Smooth Normals, Clean UVs)
# ==============================================================================

# UV rects into Delta7_Console_Dark atlas (u_min, u_max, v_min, v_max)
UV_CON_DARK   = (0.04, 0.46, 0.54, 0.96)
UV_CON_GRIP   = (0.54, 0.96, 0.54, 0.96)
UV_CON_AMBER  = (0.04, 0.21, 0.04, 0.46)
UV_CON_RED    = (0.29, 0.46, 0.04, 0.46)
UV_CON_ORANGE = (0.54, 0.71, 0.04, 0.46)
UV_CON_CYAN   = (0.78, 0.97, 0.04, 0.46)

# UV rects into Delta7_Hull_Exterior atlas
UV_HULL_CREAM   = (0.04, 0.46, 0.04, 0.96)
UV_HULL_CRIMSON = (0.54, 0.96, 0.54, 0.96)
UV_HULL_ROUNDEL = (0.56, 0.94, 0.06, 0.44)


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
    ur = uv_rect if uv_rect is not None else (0.0, 1.0, 0.0, 1.0)
    _apply_box_uv(bm, scale=uv_scale, u_min=ur[0], u_max=ur[1], v_min=ur[2], v_max=ur[3], faces=faces)
    return faces


def _add_bevel_box_frame(bm, center, right, up, normal, size, bevel_w=0.005, bevel_segs=2,
                         mat_idx=0, uv_rect=None, uv_scale=1.8):
    # Oriented beveled box in explicit orthonormal (right, normal, up) local frame
    r = right.normalized()
    u = up.normalized()
    n = normal.normalized()
    rot_m = Matrix((
        (r.x, n.x, u.x, center.x),
        (r.y, n.y, u.y, center.y),
        (r.z, n.z, u.z, center.z),
        (0.0, 0.0, 0.0, 1.0),
    ))
    prev_faces = set(bm.faces)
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
    ur = uv_rect if uv_rect is not None else (0.0, 1.0, 0.0, 1.0)
    _apply_box_uv(bm, scale=uv_scale, u_min=ur[0], u_max=ur[1], v_min=ur[2], v_max=ur[3], faces=faces)
    return faces


def _add_cylinder(bm, p0, p1, r0, r1=None, segs=28, cap=True, bevel_caps=0.003, mat_idx=0,
                  uv_rect=None, uv_scale=2.0):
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

    ur = uv_rect if uv_rect is not None else (0.0, 1.0, 0.0, 1.0)
    _apply_box_uv(bm, scale=uv_scale, u_min=ur[0], u_max=ur[1], v_min=ur[2], v_max=ur[3], faces=faces)
    return faces


def _add_ring_bezel(bm, center, normal, r_in, r_out, depth, segs=32, mat_idx=0, uv_rect=None):
    # Machined chamfered annular ring bezel oriented along normal
    n = normal.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    u = ref.cross(n).normalized()
    v = n.cross(u).normalized()

    hd = depth * 0.5
    ch = min((r_out - r_in) * 0.25, depth * 0.28)
    # 6-point chamfered rectangular cross-section in (r, axial)
    prof = [
        (r_in, -hd),
        (r_out, -hd),
        (r_out, hd - ch),
        (r_out - ch, hd),
        (r_in + ch, hd),
        (r_in, hd - ch),
    ]
    rings = []
    for k in range(segs):
        a = 2.0 * math.pi * k / float(segs)
        rad_dir = u * math.cos(a) + v * math.sin(a)
        rv = [bm.verts.new(center + rad_dir * pr + n * pz) for (pr, pz) in prof]
        rings.append(rv)

    faces = []
    np_len = len(prof)
    for k in range(segs):
        nk = (k + 1) % segs
        rA, rB = rings[k], rings[nk]
        for j in range(np_len):
            nj = (j + 1) % np_len
            f = bm.faces.new((rA[j], rB[j], rB[nj], rA[nj]))
            f.material_index = mat_idx
            faces.append(f)

    ur = uv_rect if uv_rect is not None else (0.0, 1.0, 0.0, 1.0)
    _apply_box_uv(bm, scale=2.5, u_min=ur[0], u_max=ur[1], v_min=ur[2], v_max=ur[3], faces=faces)
    return faces


def _sweep_profile(bm, centers, tangents, ups, profile_2d, closed_profile=True, cap_ends=True,
                   mat_idx=0, uv_rect=None, uv_u_scale=1.0, uv_v_scale=1.0):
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
        rv = [bm.verts.new(centers[i] + b * px + u * py) for (px, py) in profile_2d]
        rings.append(rv)

    uv_layer = bm.loops.layers.uv.verify()
    u0, u1, v0, v1 = uv_rect if uv_rect is not None else (0.0, 1.0, 0.0, 1.0)
    du, dv = u1 - u0, v1 - v0
    faces = []
    j_count = n_pr if closed_profile else (n_pr - 1)
    for i in range(n_st - 1):
        rA, rB = rings[i], rings[i + 1]
        va = v0 + ((arc_s[i] / tot_s * uv_v_scale) % 1.0) * dv
        vb = v0 + ((arc_s[i + 1] / tot_s * uv_v_scale) % 1.0) * dv
        for j in range(j_count):
            nj = (j + 1) % n_pr
            ua = u0 + ((perim[j] / tot_p * uv_u_scale) % 1.0) * du
            ub = u0 + (((perim[nj] if nj > j else tot_p) / tot_p * uv_u_scale) % 1.0) * du
            f = bm.faces.new((rA[j], rA[nj], rB[nj], rB[j]))
            f.material_index = mat_idx
            for lp, uv in zip(f.loops, [(ua, va), (ub, va), (ub, vb), (ua, vb)]):
                lp[uv_layer].uv = uv
            faces.append(f)

    if cap_ends and closed_profile:
        f0 = bm.faces.new(list(reversed(rings[0])))
        f0.material_index = mat_idx
        f1 = bm.faces.new(rings[-1])
        f1.material_index = mat_idx
        faces.extend([f0, f1])
    return faces


def _add_trapezoid_bezel(bm, center, right, up, normal, w_top, w_bot, h, rim_w, depth,
                         mat_idx=0, uv_rect=None, top_shift_x=0.0):
    # Beveled swept-trapezoid picture-frame bezel around curved/angled instrument displays!
    # 4 outer corners & 4 inner corners extruded front-to-back with chamfered front lip.
    r = right.normalized()
    u = up.normalized()
    n = normal.normalized()  # points toward pilot

    hh = h * 0.5
    ht_out, hb_out = w_top * 0.5 + rim_w, w_bot * 0.5 + rim_w
    ht_in, hb_in = w_top * 0.5, w_bot * 0.5
    hh_out = hh + rim_w

    outer_2d = [
        (-hb_out, -hh_out),
        (hb_out, -hh_out),
        (ht_out + top_shift_x, hh_out),
        (-ht_out + top_shift_x, hh_out),
    ]
    inner_2d = [
        (-hb_in, -hh),
        (hb_in, -hh),
        (ht_in + top_shift_x, hh),
        (-ht_in + top_shift_x, hh),
    ]
    mid_2d = [
        (0.5 * (outer_2d[i][0] + inner_2d[i][0]), 0.5 * (outer_2d[i][1] + inner_2d[i][1]))
        for i in range(4)
    ]

    def pt(xy, d_n):
        return center + r * xy[0] + u * xy[1] + n * d_n

    # Loops: back outer, front outer bevel, front lip mid, front inner, recessed inner back
    l_bo = [bm.verts.new(pt(xy, -depth * 0.65)) for xy in outer_2d]
    l_fo = [bm.verts.new(pt(xy, depth * 0.25)) for xy in outer_2d]
    l_fm = [bm.verts.new(pt(xy, depth * 0.50)) for xy in mid_2d]
    l_fi = [bm.verts.new(pt(xy, depth * 0.34)) for xy in inner_2d]
    l_bi = [bm.verts.new(pt(xy, -depth * 0.25)) for xy in inner_2d]

    rings = [l_bo, l_fo, l_fm, l_fi, l_bi]
    faces = []
    for ri in range(len(rings) - 1):
        rA, rB = rings[ri], rings[ri + 1]
        for i in range(4):
            ni = (i + 1) % 4
            f = bm.faces.new((rA[i], rA[ni], rB[ni], rB[i]))
            f.material_index = mat_idx
            faces.append(f)
    # Recessed dark backing plate behind display
    fb = bm.faces.new([l_bi[0], l_bi[1], l_bi[2], l_bi[3]])
    fb.material_index = mat_idx
    faces.append(fb)

    ur = uv_rect if uv_rect is not None else (0.0, 1.0, 0.0, 1.0)
    _apply_box_uv(bm, scale=2.2, u_min=ur[0], u_max=ur[1], v_min=ur[2], v_max=ur[3], faces=faces)
    return faces


# ==============================================================================
# 4. ICONIC EPISODE II ARCHED CENTER HOLO-DISPLAY & VENT HOUSING (Ref 2 & Ref 3)
# ==============================================================================

def _build_center_arch_assembly(mats):
    # Materials: [0]=alum, [1]=console (dark/amber/red), [2]=kuat_grey
    bm = bmesh.new()

    # Exact Pilot POV sightline placement:
    # EYE = (0.0, 0.095, 0.012). Clear combat window lower edge = -5.0 deg.
    # Arch tilted 14 deg back so its face looks slightly UP directly at pilot's eyes!
    tilt = math.radians(14.0)
    arch_right = Vector((1.0, 0.0, 0.0))
    arch_up = Vector((0.0, math.sin(tilt), math.cos(tilt)))       # tilted forward at top
    arch_fwd_to_pilot = Vector((0.0, -math.cos(tilt), math.sin(tilt)))  # normal pointing to pilot (-Y, +Z)

    # Center of the arched screen box:
    # Top apex of outer brushed aluminum frame hits Z = -0.058 at Y = 0.746 -> -6.1 deg below eye!
    # Bottom of arched display sits at Z = -0.296 at Y = 0.686 -> -27.5 deg (completely in 66 deg POV!).
    arch_c = Vector((0.0, 0.716, -0.178))
    arch_w = 0.150          # inner screen width
    arch_h = 0.228          # inner screen height (aspect 1.52:1)
    arch_r = arch_w * 0.5   # 0.075 m semicircular top radius
    # Local 2D frame of arch: lx in [-arch_r..+arch_r], lz in [-arch_h*0.5 .. +arch_h*0.5]
    # Top semicircle center is at lz_semi = arch_h*0.5 - arch_r = +0.039
    lz_semi = arch_h * 0.5 - arch_r
    lz_bot = -arch_h * 0.5

    def arch_pt(lx, lz, dn=0.0):
        return arch_c + arch_right * lx + arch_up * lz + arch_fwd_to_pilot * dn

    # 1. Outer Brushed-Aluminum Sculpted U-Arch Frame (swept beveled C-channel profile!)
    # Spine runs up left leg, around 32-segment semicircular arch crown, and down right leg!
    n_leg = 8
    n_arc = 32
    spine_2d = []
    # Left leg (bottom to tangent)
    for i in range(n_leg):
        t = i / float(n_leg)
        lx = -arch_r - 0.008 + t * 0.003  # very slight iconic upward taper!
        lz = lz_bot - 0.004 + t * (lz_semi - (lz_bot - 0.004))
        spine_2d.append((lx, lz))
    # Semicircular top arch (180 deg -> 0 deg)
    r_mid = arch_r + 0.005
    for i in range(n_arc + 1):
        ang = math.pi - math.pi * (i / float(n_arc))
        lx = math.cos(ang) * r_mid
        lz = lz_semi + math.sin(ang) * r_mid
        spine_2d.append((lx, lz))
    # Right leg (tangent to bottom)
    for i in range(1, n_leg + 1):
        t = i / float(n_leg)
        lx = arch_r + 0.005 + t * 0.003
        lz = lz_semi - t * (lz_semi - (lz_bot - 0.004))
        spine_2d.append((lx, lz))

    centers = [arch_pt(lx, lz, 0.0) for (lx, lz) in spine_2d]
    tangents = []
    ups = []
    for i in range(len(centers)):
        if i == 0:
            tan = centers[1] - centers[0]
        elif i == len(centers) - 1:
            tan = centers[-1] - centers[-2]
        else:
            tan = centers[i + 1] - centers[i - 1]
        tangents.append(tan.normalized())
        # Keep profile up aligned with pilot-facing normal so bevel width stays uniform!
        ups.append(arch_fwd_to_pilot)

    # Rich 8-point chamfered machined brushed-aluminum cross-section (Ref 2!)
    # px = radial (inward/outward), py = axial (toward/away from pilot)
    frame_prof = [
        (-0.0075, -0.015),
        (0.0075, -0.015),
        (0.0095, -0.008),
        (0.0095, 0.007),
        (0.0055, 0.012),
        (-0.0040, 0.012),
        (-0.0075, 0.007),
        (-0.0075, -0.008),
    ]
    _sweep_profile(bm, centers, tangents, ups, frame_prof, closed_profile=True, cap_ends=True,
                   mat_idx=0, uv_u_scale=1.5, uv_v_scale=4.0)

    # 2. Inner Stepped Dark Gunmetal Trim Channel & Recessed Backing Plate behind HUD screen
    inner_centers = []
    for (lx, lz) in spine_2d:
        # Offset slightly inward toward center of arch
        v_in = Vector((-lx, -(lz - lz_semi * 0.3)))
        if v_in.length > 1e-5:
            v_in.normalize()
        inner_centers.append(arch_pt(lx + v_in.x * 0.007, lz + v_in.y * 0.004, -0.003))
    inner_prof = [
        (-0.004, -0.009), (0.004, -0.009), (0.004, 0.005), (-0.004, 0.005)
    ]
    _sweep_profile(bm, inner_centers, tangents, ups, inner_prof, closed_profile=True, cap_ends=True,
                   mat_idx=1, uv_rect=UV_CON_DARK, uv_u_scale=1.0, uv_v_scale=3.0)

    # Solid dark curved backing shell behind the arched screen (eliminates any hollow gap!)
    back_rim = []
    for i in range(n_arc + 1):
        ang = math.pi - math.pi * (i / float(n_arc))
        back_rim.append((math.cos(ang) * (arch_r + 0.002), lz_semi + math.sin(ang) * (arch_r + 0.002)))
    back_rim.append((arch_r + 0.004, lz_bot - 0.002))
    back_rim.append((-arch_r - 0.004, lz_bot - 0.002))

    vf_ring = [bm.verts.new(arch_pt(lx, lz, -0.0045)) for (lx, lz) in back_rim]
    vb_ring = [bm.verts.new(arch_pt(lx * 0.94, lz, -0.020)) for (lx, lz) in back_rim]
    fc_f = bm.faces.new(vf_ring)
    fc_f.material_index = 1
    fc_b = bm.faces.new(list(reversed(vb_ring)))
    fc_b.material_index = 2
    back_faces = [fc_f, fc_b]
    for i in range(len(vf_ring)):
        ni = (i + 1) % len(vf_ring)
        fs = bm.faces.new((vf_ring[i], vb_ring[i], vb_ring[ni], vf_ring[ni]))
        fs.material_index = 2
        back_faces.append(fs)
    _apply_box_uv(bm, scale=2.2, u_min=UV_CON_DARK[0], u_max=UV_CON_DARK[1],
                  v_min=UV_CON_DARK[2], v_max=UV_CON_DARK[3], faces=[fc_f])
    _apply_box_uv(bm, scale=1.8, faces=back_faces[1:])

    # 3. Iconic Secondary Concentric Brushed-Aluminum Rear Arch Hoop (Episode II Ref 2!)
    # Clearly visible proud brushed-aluminum twin-arch flanking left & right behind the main arch!
    hoop_pts = []
    hoop_r = arch_r + 0.026
    hoop_pts.append(arch_pt(-hoop_r, lz_bot - 0.015, -0.024))
    hoop_pts.append(arch_pt(-hoop_r, lz_semi - 0.048, -0.024))
    for i in range(29):
        ang = math.radians(180.0 - 180.0 * (i / 28.0))
        lx = math.cos(ang) * hoop_r
        lz = lz_semi - 0.042 + math.sin(ang) * (hoop_r * 0.90)
        hoop_pts.append(arch_pt(lx, lz, -0.024))
    hoop_pts.append(arch_pt(hoop_r, lz_semi - 0.048, -0.024))
    hoop_pts.append(arch_pt(hoop_r, lz_bot - 0.015, -0.024))
    hoop_tans = []
    for i in range(len(hoop_pts)):
        t = (hoop_pts[min(i + 1, len(hoop_pts) - 1)] - hoop_pts[max(i - 1, 0)]).normalized()
        hoop_tans.append(t)
    hoop_ups = [arch_fwd_to_pilot for _ in hoop_pts]
    hoop_prof = [
        (-0.006, -0.009), (0.006, -0.009), (0.0075, 0.007), (-0.0075, 0.007)
    ]
    _sweep_profile(bm, hoop_pts, hoop_tans, hoop_ups, hoop_prof, closed_profile=True, cap_ends=True,
                   mat_idx=0, uv_u_scale=1.5, uv_v_scale=4.0)

    # 4. Side Pivot Brackets, Hinge Knuckles & Notched Lower Bezel Lip (Ref 2 & Ref 3!)
    for side in (-1.0, 1.0):
        # Vertical machined clamp rail hugging lower side of arch
        _add_bevel_box_frame(
            bm, arch_pt(side * (arch_r + 0.014), lz_bot + 0.014, -0.003),
            arch_right, arch_up, arch_fwd_to_pilot,
            (0.012, 0.024, 0.056), bevel_w=0.0022, bevel_segs=2, mat_idx=0,
        )
        # Cylindrical pivot axle bolt protruding horizontally
        p_in = arch_pt(side * (arch_r + 0.008), lz_bot + 0.002, -0.004)
        p_out = arch_pt(side * (arch_r + 0.025), lz_bot + 0.002, -0.004)
        _add_cylinder(bm, p_in, p_out, 0.010, 0.0085, segs=24, bevel_caps=0.002, mat_idx=1, uv_rect=UV_CON_DARK)
        _add_cylinder(bm, p_out, p_out + arch_right * (side * 0.004), 0.006, 0.0055, segs=24,
                      bevel_caps=0.001, mat_idx=0)
        # Machined corner step block framing the notched bottom footer tab
        _add_bevel_box_frame(
            bm, arch_pt(side * (arch_r - 0.008), lz_bot + 0.008, 0.003),
            arch_right, arch_up, arch_fwd_to_pilot,
            (0.022, 0.014, 0.022), bevel_w=0.002, bevel_segs=2, mat_idx=0,
        )

    # Lower brushed-aluminum footer bar cradle directly under the notched 20-bar cyan strip
    _add_bevel_box_frame(
        bm, arch_pt(0.0, lz_bot - 0.006, 0.002),
        arch_right, arch_up, arch_fwd_to_pilot,
        (arch_w + 0.016, 0.024, 0.014), bevel_w=0.0025, bevel_segs=2, mat_idx=0,
    )

    # 5. Lower Rectangular Vent Housing + 4 Glowing Amber Keys + Red Caution Triangle (Ref 3!)
    vh_c = arch_pt(0.0, lz_bot - 0.044, 0.008)
    _add_bevel_box_frame(
        bm, vh_c, arch_right, arch_up, arch_fwd_to_pilot,
        (0.158, 0.046, 0.056), bevel_w=0.006, bevel_segs=2, mat_idx=2,
    )
    # Recessed dark bezel surround on front face of vent housing
    _add_bevel_box_frame(
        bm, vh_c + arch_fwd_to_pilot * 0.020, arch_right, arch_up, arch_fwd_to_pilot,
        (0.140, 0.012, 0.044), bevel_w=0.003, bevel_segs=2, mat_idx=1, uv_rect=UV_CON_DARK,
    )
    # 4 Individual Glowing Amber-Orange Keys across the upper lip (exact match to Ref 3!)
    for ki in range(4):
        kx = (-1.5 + ki) * 0.0175
        kc = vh_c + arch_right * kx + arch_up * 0.0135 + arch_fwd_to_pilot * 0.025
        _add_bevel_box_frame(
            bm, kc, arch_right, arch_up, arch_fwd_to_pilot,
            (0.0125, 0.007, 0.0095), bevel_w=0.0014, bevel_segs=2, mat_idx=1, uv_rect=UV_CON_AMBER,
        )
    # Flanking tiny dark grey keys beside the 4 amber keys
    for side in (-1.0, 1.0):
        kc = vh_c + arch_right * (side * 0.046) + arch_up * 0.0135 + arch_fwd_to_pilot * 0.024
        _add_bevel_box_frame(
            bm, kc, arch_right, arch_up, arch_fwd_to_pilot,
            (0.014, 0.006, 0.009), bevel_w=0.0012, bevel_segs=2, mat_idx=0,
        )
    # Twin Left & Right Recessed Louvered Vents (4 physical angled slats per side!)
    for side in (-1.0, 1.0):
        vc_base = vh_c + arch_right * (side * 0.042) - arch_up * 0.008 + arch_fwd_to_pilot * 0.024
        for li in range(4):
            lz_off = -0.010 + li * 0.0068
            _add_bevel_box_frame(
                bm, vc_base + arch_up * lz_off, arch_right, arch_up, arch_fwd_to_pilot,
                (0.046, 0.007, 0.0032), bevel_w=0.0006, bevel_segs=1, mat_idx=0,
            )
    # Centered Glowing Crimson-Red Caution Triangle Button (Ref 3!)
    tc = vh_c - arch_up * 0.009 + arch_fwd_to_pilot * 0.026
    tri_r = 0.0115
    tri_pts_2d = [(0.0, tri_r), (-tri_r * 0.92, -tri_r * 0.68), (tri_r * 0.92, -tri_r * 0.68)]
    tf_v = [bm.verts.new(tc + arch_right * tx + arch_up * tz + arch_fwd_to_pilot * 0.004) for (tx, tz) in tri_pts_2d]
    tb_v = [bm.verts.new(tc + arch_right * (tx * 1.15) + arch_up * (tz * 1.15) - arch_fwd_to_pilot * 0.002) for (tx, tz) in tri_pts_2d]
    f_tri = bm.faces.new(tf_v)
    f_tri.material_index = 1
    tri_faces = [f_tri]
    for i in range(3):
        ni = (i + 1) % 3
        fs = bm.faces.new((tb_v[i], tb_v[ni], tf_v[ni], tf_v[i]))
        fs.material_index = 1
        tri_faces.append(fs)
    _apply_box_uv(bm, scale=4.0, u_min=UV_CON_RED[0], u_max=UV_CON_RED[1],
                  v_min=UV_CON_RED[2], v_max=UV_CON_RED[3], faces=tri_faces)

    obj = _new_obj("Delta7_Center_Arch_Frame", bm, [mats["alum"], mats["console"], mats["kuat_grey"]], smooth=True)

    # Return exact screen definition for Delta7_Console_HUD (recessed 1.5 mm inside brushed frame!)
    arch_hud_def = {
        "center": arch_c + arch_fwd_to_pilot * 0.001,
        "right": arch_right,
        "up": arch_up,
        "w": arch_w,
        "h": arch_h,
        "r": arch_r,
    }
    return obj, arch_hud_def


# ==============================================================================
# 5. SCULPTED KUAT CURVED DASH, FLANKING BLUE BAYS & KNEE CANISTERS (Ref 2 & 3)
# ==============================================================================

def _build_dash_cowling_and_canisters(mats):
    # Materials: [0]=kuat_grey, [1]=alum, [2]=console
    bm = bmesh.new()

    # 1. Sculpted Smooth Curved Kuat Main Dash Cowling & Integrated Bulkhead (strictly INSIDE coaming!)
    n_u = 36
    dash_rings = []
    for i in range(n_u + 1):
        t = -1.0 + 2.0 * i / float(n_u)  # -1 = port wall, 0 = center, +1 = stbd wall
        ang = t * math.pi * 0.48
        # Matches tapered cockpit interior strictly inside the cream fuselage coaming (ZERO poke-through!)
        cx = math.sin(ang) * 0.338
        cy = 0.460 + math.cos(ang) * 0.345  # center at Y=0.805, behind arch (0.716) & rear hoop (0.740)
        rx = math.sin(ang)
        ry = math.cos(ang)
        center_dip = math.exp(-((t / 0.25) ** 2))
        z_crest = -0.104 - 0.008 * center_dip - 0.030 * (t * t)
        prof = [
            (-0.026, z_crest - 0.270),
            (-0.016, z_crest - 0.145),
            (-0.024, z_crest - 0.028),
            (-0.010, z_crest - 0.004),
            (0.008,  z_crest + 0.004),
            (0.014,  z_crest - 0.018),
            (0.014,  z_crest - 0.270),
        ]
        rv = [bm.verts.new(Vector((cx + rx * dr, cy + ry * dr, pz))) for (dr, pz) in prof]
        dash_rings.append(rv)

    dash_faces = []
    np_d = len(dash_rings[0])
    for i in range(n_u):
        rA, rB = dash_rings[i], dash_rings[i + 1]
        for j in range(np_d):
            nj = (j + 1) % np_d
            f = bm.faces.new((rA[j], rA[nj], rB[nj], rB[j]))
            f.material_index = 0
            dash_faces.append(f)
    dash_faces.append(bm.faces.new(list(reversed(dash_rings[0]))))
    dash_faces[-1].material_index = 0
    dash_faces.append(bm.faces.new(dash_rings[-1]))
    dash_faces[-1].material_index = 0
    _apply_box_uv(bm, scale=1.4, faces=dash_faces)

    # 2. Angled Shoulder Cheek Plates flush-mounted onto the curved dash flanking center arch (Ref 2 & 3!)
    for side in (-1.0, 1.0):
        sy_c = -side * math.radians(18.0)  # turns INWARD toward pilot centerline!
        tilt_c = math.radians(15.0)
        n_dir = Vector((math.sin(sy_c) * math.cos(tilt_c), -math.cos(sy_c) * math.cos(tilt_c), math.sin(tilt_c))).normalized()
        r_dir = Vector((math.cos(sy_c), math.sin(sy_c), 0.0)).normalized()
        u_dir = n_dir.cross(r_dir).normalized()

        cheek_c = Vector((side * 0.128, 0.706, -0.158))
        # Continuous angled bridge backing sealing cheek cleanly into the curved bulkhead
        _add_bevel_box_frame(
            bm, cheek_c - n_dir * 0.016, r_dir, u_dir, n_dir,
            (0.072, 0.048, 0.104), bevel_w=0.006, bevel_segs=2, mat_idx=0,
        )
        # Machined brushed-aluminum vertical stadium bezel on cheek plate (Ref 3!)
        _add_bevel_box_frame(
            bm, cheek_c + n_dir * 0.009, r_dir, u_dir, n_dir,
            (0.025, 0.008, 0.056), bevel_w=0.0025, bevel_segs=2, mat_idx=1,
        )
        _add_bevel_box_frame(
            bm, cheek_c + n_dir * 0.012, r_dir, u_dir, n_dir,
            (0.018, 0.006, 0.046), bevel_w=0.0018, bevel_segs=2, mat_idx=2, uv_rect=UV_CON_DARK,
        )
        # Pair of glowing crimson LED jewel dots inside each shoulder bezel (Ref 2 & Ref 3!)
        for dz in (-0.011, 0.011):
            lc = cheek_c + u_dir * dz + n_dir * 0.015
            _add_cylinder(
                bm, lc - n_dir * 0.002, lc + n_dir * 0.003, 0.0044, 0.0034, segs=24,
                bevel_caps=0.001, mat_idx=2, uv_rect=UV_CON_RED,
            )

    # 3. Left & Right Flush-Integrated Swept Curved Blue Instrument Bays + Red-Ring Dials (Ref 2 & 3!)
    hud_frames = {}
    for side, tag in [(-1.0, "LEFT"), (1.0, "RIGHT")]:
        # CRITICAL: sy = -side * 24 deg turns BOTH left & right bays INWARD toward pilot's eyes!
        sy = -side * math.radians(24.0)
        tilt = math.radians(18.0)
        n_bay = Vector((math.sin(sy) * math.cos(tilt), -math.cos(sy) * math.cos(tilt), math.sin(tilt))).normalized()
        r_bay = Vector((math.cos(sy), math.sin(sy), 0.0)).normalized()
        u_bay = n_bay.cross(r_bay).normalized()

        # Sculpted contoured Kuat dash wing housing seamlessly fused inside cockpit tub (ZERO exterior poke!)
        pod_c = Vector((side * 0.236, 0.620, -0.220))
        _add_bevel_box_frame(
            bm, pod_c - n_bay * 0.014, r_bay, u_bay, n_bay,
            (0.244, 0.042, 0.108), bevel_w=0.010, bevel_segs=2, mat_idx=0,
        )
        # Sleek overhanging sculpted Kuat eyebrow visor hood sweeping across top of bay (Ref 2 & Ref 3!)
        _add_bevel_box_frame(
            bm, pod_c + u_bay * 0.050 + n_bay * 0.002, r_bay, u_bay, n_bay,
            (0.246, 0.034, 0.017), bevel_w=0.005, bevel_segs=2, mat_idx=0,
        )

        # Inboard Circular Red-Ring Dial Pod (closer to center arch: -side * r_bay!)
        dial_c = pod_c - r_bay * (side * 0.076) + u_bay * 0.002 + n_bay * 0.008
        dial_r = 0.0245
        _add_ring_bezel(bm, dial_c, n_bay, dial_r - 0.001, dial_r + 0.0075, 0.012, segs=28, mat_idx=1)
        _add_ring_bezel(bm, dial_c - n_bay * 0.003, n_bay, dial_r + 0.006, dial_r + 0.013, 0.010, segs=28, mat_idx=0)
        hud_frames[f"S_{tag}_DIAL"] = {
            "center": dial_c + n_bay * 0.0030,
            "right": r_bay,
            "up": u_bay,
            "radius": dial_r,
        }

        # Outboard Wide Swept-Trapezoid Curved Blue Display Bay (Ref 2 & Ref 3!)
        scr_c = pod_c + r_bay * (side * 0.036) + u_bay * 0.002 + n_bay * 0.007
        scr_w_top = 0.106
        scr_w_bot = 0.144
        scr_h = 0.058
        top_shift = -side * 0.016  # outer upper corner sweeps down organically like Ref 3!
        _add_trapezoid_bezel(
            bm, scr_c, r_bay, u_bay, n_bay,
            scr_w_top, scr_w_bot, scr_h, rim_w=0.0075, depth=0.014,
            mat_idx=2, uv_rect=UV_CON_DARK, top_shift_x=top_shift,
        )
        hud_frames[f"S_{tag}_BAY"] = {
            "center": scr_c + n_bay * 0.0030,
            "right": r_bay,
            "up": u_bay,
            "w_top": scr_w_top,
            "w_bot": scr_w_bot,
            "h": scr_h,
            "top_shift": top_shift,
        }

        # Continuous Angled Lower Dash Sill Shelf directly beneath each upper bay (Ref 3! ZERO floating gaps!)
        sub_c = pod_c - r_bay * (side * 0.014) - u_bay * 0.076 + n_bay * 0.012
        _add_bevel_box_frame(
            bm, sub_c - n_bay * 0.014, r_bay, u_bay, n_bay,
            (0.236, 0.042, 0.052), bevel_w=0.006, bevel_segs=2, mat_idx=0,
        )
        # Inboard connecting cheek block anchoring the shelf solidly into center vent housing & pedestal!
        inb_c = sub_c - r_bay * (side * 0.112) - n_bay * 0.010
        _add_bevel_box_frame(
            bm, inb_c, r_bay, u_bay, n_bay,
            (0.054, 0.040, 0.066), bevel_w=0.005, bevel_segs=2, mat_idx=0,
        )
        # Twin vertical red/amber push switches flush-mounted ON that solid inboard cheek block (Ref 3!)
        for bi, b_uv in enumerate([UV_CON_RED, UV_CON_AMBER]):
            bc = inb_c + u_bay * (0.008 - bi * 0.017) + n_bay * 0.020
            _add_bevel_box_frame(
                bm, bc, r_bay, u_bay, n_bay,
                (0.012, 0.009, 0.011), bevel_w=0.0014, bevel_segs=1, mat_idx=2, uv_rect=b_uv,
            )

        # Lower Recessed Blue Sub-Display flush in the lower sill shelf
        sub_w, sub_h = 0.084, 0.032
        _add_trapezoid_bezel(
            bm, sub_c - r_bay * (side * 0.024) + n_bay * 0.007, r_bay, u_bay, n_bay,
            sub_w, sub_w * 0.92, sub_h, rim_w=0.005, depth=0.010,
            mat_idx=2, uv_rect=UV_CON_DARK, top_shift_x=0.0,
        )
        hud_frames[f"S_{tag}_SUB"] = {
            "center": sub_c - r_bay * (side * 0.024) + n_bay * 0.010,
            "right": r_bay,
            "up": u_bay,
            "w_top": sub_w,
            "w_bot": sub_w * 0.92,
            "h": sub_h,
            "top_shift": 0.0,
        }

        # Tactile Illuminated Orange/Red Square Sill Switches flush along the lower ledge (Ref 3!)
        sw_colors = [UV_CON_AMBER, UV_CON_AMBER, UV_CON_RED, UV_CON_DARK, UV_CON_AMBER]
        for si, uv_col in enumerate(sw_colors):
            sx_off = side * (0.038 + si * 0.0155)
            swc = sub_c + r_bay * sx_off - u_bay * 0.002 + n_bay * 0.011
            _add_bevel_box_frame(
                bm, swc, r_bay, u_bay, n_bay,
                (0.011, 0.008, 0.011), bevel_w=0.0014, bevel_segs=1, mat_idx=2, uv_rect=uv_col,
            )

    # 4. Dark Armored Center Pedestal (Ref 3!)
    _add_bevel_box(
        bm, (0.0, 0.650, -0.445), (0.148, 0.125, 0.195),
        rot_euler=(math.radians(-10.0), 0.0, 0.0), bevel_w=0.009, bevel_segs=2,
        mat_idx=2, uv_rect=UV_CON_DARK,
    )
    # Sculpted brushed-metal armored side flanges & recessed front vertical inspection panel
    _add_bevel_box(
        bm, (0.0, 0.588, -0.440), (0.104, 0.018, 0.142),
        rot_euler=(math.radians(-10.0), 0.0, 0.0), bevel_w=0.004, bevel_segs=2,
        mat_idx=0,
    )
    for side in (-1.0, 1.0):
        _add_bevel_box(
            bm, (side * 0.074, 0.618, -0.438), (0.014, 0.088, 0.168),
            rot_euler=(math.radians(-10.0), 0.0, 0.0), bevel_w=0.003, bevel_segs=2,
            mat_idx=1,
        )

    # 5. Twin Iconic Amber-Banded Black Knee Canisters (Ref 3 Signature Hero Feature!)
    for side in (-1.0, 1.0):
        cx, cy = side * 0.132, 0.576
        z_bot_c, z_top_c = -0.482, -0.370
        # Main matte-black turned hydraulic cylinder barrel (32 segs!)
        _add_cylinder(
            bm, (cx, cy, z_bot_c), (cx, cy, z_top_c), 0.0435, 0.0435,
            segs=32, bevel_caps=0.004, mat_idx=2, uv_rect=UV_CON_DARK,
        )
        # Machined brushed-metal top & bottom cap collars
        _add_cylinder(
            bm, (cx, cy, z_top_c - 0.004), (cx, cy, z_top_c + 0.010), 0.039, 0.033,
            segs=28, bevel_caps=0.003, mat_idx=0,
        )
        _add_cylinder(
            bm, (cx, cy, z_bot_c - 0.010), (cx, cy, z_bot_c + 0.004), 0.035, 0.041,
            segs=28, bevel_caps=0.003, mat_idx=0,
        )
        # TWO proud beveled bright glowing amber-orange rings per canister!
        for rz in (-0.398, -0.454):
            _add_cylinder(
                bm, (cx, cy, rz - 0.0085), (cx, cy, rz + 0.0085), 0.0468, 0.0468,
                segs=32, bevel_caps=0.0022, mat_idx=2, uv_rect=UV_CON_AMBER,
            )
            # Crisp thin dark clamping grooves bordering each amber band
            for gz in (-0.010, 0.010):
                _add_cylinder(
                    bm, (cx, cy, rz + gz - 0.0018), (cx, cy, rz + gz + 0.0018), 0.0445, 0.0445,
                    segs=24, cap=False, bevel_caps=0.0, mat_idx=1,
                )
        # Heavy mounting yoke bolting canister cleanly to center pedestal
        _add_bevel_box(
            bm, (side * 0.095, cy + 0.018, -0.426), (0.044, 0.038, 0.088),
            bevel_w=0.004, bevel_segs=2, mat_idx=2, uv_rect=UV_CON_DARK,
        )

    obj = _new_obj("Delta7_Dash_Cowling", bm, [mats["kuat_grey"], mats["alum"], mats["console"]], smooth=True)
    return obj, hud_frames


# ==============================================================================
# 6. FLIGHT STICK (Ref 3) + LEFT THROTTLE POD & RIGHT ORANGE MFD POD (Ref 1)
# ==============================================================================

def _build_flight_controls(mats):
    # Materials: [0]=kuat_grey, [1]=alum, [2]=console
    bm = bmesh.new()

    # ------------------------------------------------------------------
    # A. Sculpted Right-Hand Ergonomic Flight Stick (Ref 3!)
    # ------------------------------------------------------------------
    stk_x, stk_y, stk_z0 = 0.142, 0.430, -0.525
    # Heavy beveled floor plinth & mounting plate
    _add_bevel_box(
        bm, (stk_x, stk_y, stk_z0 + 0.022), (0.082, 0.132, 0.044),
        bevel_w=0.008, bevel_segs=2, mat_idx=0,
    )
    _add_bevel_box(
        bm, (stk_x, stk_y + 0.006, stk_z0 + 0.048), (0.062, 0.086, 0.014),
        bevel_w=0.004, bevel_segs=2, mat_idx=1,
    )
    # Ribbed rubberized gimbal dust boot (5 stacked toroidal bellows!)
    for bi in range(4):
        bz = stk_z0 + 0.058 + bi * 0.012
        rb = 0.026 - bi * 0.0022
        _add_cylinder(
            bm, (stk_x, stk_y, bz - 0.0055), (stk_x, stk_y, bz + 0.0055), rb, rb * 0.88,
            segs=28, bevel_caps=0.002, mat_idx=2, uv_rect=UV_CON_GRIP,
        )
    # Contoured ergonomic pistol grip rising with gentle rearward sweep & finger swell
    grip_stations = [
        (0.0,   0.000, -0.422, 0.017, 0.022),
        (0.0,  -0.004, -0.394, 0.019, 0.025),
        (0.0,  -0.009, -0.362, 0.021, 0.027),
        (0.0,  -0.013, -0.330, 0.019, 0.024),
        (0.0,  -0.010, -0.302, 0.021, 0.028),
        (0.0,  -0.002, -0.278, 0.023, 0.036),
    ]
    g_rings = []
    segs_g = 28
    for (gx, gy, gz, rx, ry) in grip_stations:
        rv = []
        for k in range(segs_g):
            a = 2.0 * math.pi * k / float(segs_g)
            rv.append(bm.verts.new(Vector((stk_x + gx + math.cos(a) * rx, stk_y + gy + math.sin(a) * ry, gz))))
        g_rings.append(rv)
    g_faces = []
    for ri in range(len(g_rings) - 1):
        rA, rB = g_rings[ri], g_rings[ri + 1]
        for k in range(segs_g):
            nk = (k + 1) % segs_g
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = 2
            g_faces.append(f)
    f_cap = bm.faces.new(g_rings[-1])
    f_cap.material_index = 2
    g_faces.append(f_cap)
    _apply_box_uv(bm, scale=3.5, u_min=UV_CON_GRIP[0], u_max=UV_CON_GRIP[1],
                  v_min=UV_CON_GRIP[2], v_max=UV_CON_GRIP[3], faces=g_faces)

    # Angled metallic head crown + 2 glossy red fire buttons + glowing amber front trigger (Ref 3!)
    _add_bevel_box(
        bm, (stk_x, stk_y - 0.002, -0.272), (0.044, 0.072, 0.022),
        rot_euler=(math.radians(16.0), 0.0, 0.0), bevel_w=0.0045, bevel_segs=2,
        mat_idx=0,
    )
    # Two glossy crimson-red fire buttons on top head
    for dy_b, dz_b in [(-0.014, -0.262), (0.012, -0.256)]:
        _add_cylinder(
            bm, (stk_x, stk_y + dy_b, dz_b - 0.004), (stk_x, stk_y + dy_b, dz_b + 0.004),
            0.0085, 0.0072, segs=24, bevel_caps=0.0018, mat_idx=2, uv_rect=UV_CON_RED,
        )
    # Glowing amber-orange front trigger / indicator insert on forward neck of flight stick (Ref 3!)
    _add_bevel_box(
        bm, (stk_x, stk_y + 0.028, -0.296), (0.015, 0.014, 0.026),
        rot_euler=(math.radians(-12.0), 0.0, 0.0), bevel_w=0.0022, bevel_segs=2,
        mat_idx=2, uv_rect=UV_CON_AMBER,
    )

    # ------------------------------------------------------------------
    # B. Articulated Left-Hand Throttle & Switch Pod on Swing-Arm (Ref 1!)
    # ------------------------------------------------------------------
    # Twin machined struts from forward floor to heavy rotary elbow knuckle
    _add_cylinder(bm, (-0.12, 0.56, -0.52), (-0.19, 0.42, -0.35), 0.017, 0.017, segs=24, mat_idx=0)
    _add_cylinder(bm, (-0.18, 0.56, -0.52), (-0.24, 0.42, -0.35), 0.014, 0.014, segs=24, mat_idx=1)
    # Oversized machined cylindrical rotary elbow knuckle (Ref 1 iconic feature!)
    _add_cylinder(bm, (-0.175, 0.415, -0.345), (-0.258, 0.415, -0.345), 0.044, 0.044,
                  segs=32, bevel_caps=0.005, mat_idx=0)
    _add_cylinder(bm, (-0.205, 0.415, -0.345), (-0.230, 0.415, -0.345), 0.048, 0.048,
                  segs=32, bevel_caps=0.003, mat_idx=1)
    # Horizontal boom extending left to throttle pod
    _add_cylinder(bm, (-0.245, 0.415, -0.345), (-0.348, 0.405, -0.295), 0.022, 0.020, segs=24, mat_idx=0)

    # Left Throttle / Switch Pod housing angled ergonomically toward pilot
    lpod_c = Vector((-0.346, 0.405, -0.248))
    lyaw = math.radians(34.0)   # turns face inward (+X) toward pilot
    ltilt = math.radians(38.0)  # tilts upward so easy to inspect in overhead/VR/POV
    ln_dir = Vector((math.sin(lyaw) * math.cos(ltilt), -math.cos(lyaw) * math.cos(ltilt), math.sin(ltilt))).normalized()
    lr_dir = Vector((math.cos(lyaw), math.sin(lyaw), 0.0)).normalized()
    lu_dir = ln_dir.cross(lr_dir).normalized()

    # Main chamfered armored housing
    _add_bevel_box_frame(
        bm, lpod_c, lr_dir, lu_dir, ln_dir,
        (0.118, 0.056, 0.148), bevel_w=0.009, bevel_segs=2, mat_idx=2, uv_rect=UV_CON_DARK,
    )
    # Upper brushed-aluminum instrument faceplate
    _add_bevel_box_frame(
        bm, lpod_c + lu_dir * 0.026 + ln_dir * 0.026, lr_dir, lu_dir, ln_dir,
        (0.096, 0.010, 0.078), bevel_w=0.003, bevel_segs=2, mat_idx=1,
    )
    # Upper-left rotary dial with crimson collar (Ref 1!)
    rd_c = lpod_c - lr_dir * 0.026 + lu_dir * 0.044 + ln_dir * 0.032
    _add_cylinder(bm, rd_c - ln_dir * 0.003, rd_c + ln_dir * 0.006, 0.015, 0.013, segs=24,
                  bevel_caps=0.002, mat_idx=2, uv_rect=UV_CON_RED)
    _add_cylinder(bm, rd_c + ln_dir * 0.004, rd_c + ln_dir * 0.013, 0.0105, 0.009, segs=24,
                  bevel_caps=0.002, mat_idx=2, uv_rect=UV_CON_DARK)
    # Column of 3 crimson rocker switches on right side of upper plate
    for ri in range(3):
        rc = lpod_c + lr_dir * 0.032 + lu_dir * (0.048 - ri * 0.018) + ln_dir * 0.032
        _add_bevel_box_frame(
            bm, rc, lr_dir, lu_dir, ln_dir,
            (0.012, 0.007, 0.012), bevel_w=0.0015, bevel_segs=2, mat_idx=2, uv_rect=UV_CON_RED,
        )
    # Small glowing amber power indicator strip + linear throttle slider bar
    _add_bevel_box_frame(
        bm, lpod_c + lr_dir * 0.004 + lu_dir * 0.004 + ln_dir * 0.032, lr_dir, lu_dir, ln_dir,
        (0.034, 0.005, 0.012), bevel_w=0.001, bevel_segs=1, mat_idx=2, uv_rect=UV_CON_AMBER,
    )
    _add_bevel_box_frame(
        bm, lpod_c - lr_dir * 0.006 + lu_dir * 0.022 + ln_dir * 0.033, lr_dir, lu_dir, ln_dir,
        (0.044, 0.006, 0.006), bevel_w=0.001, bevel_segs=1, mat_idx=2, uv_rect=UV_CON_DARK,
    )
    # Lower recessed switch tray with 4 physical toggle levers & U-guards (Ref 1!)
    _add_bevel_box_frame(
        bm, lpod_c - lu_dir * 0.042 + ln_dir * 0.025, lr_dir, lu_dir, ln_dir,
        (0.092, 0.012, 0.042), bevel_w=0.003, bevel_segs=2, mat_idx=1,
    )
    for ti in range(4):
        tx = (-1.5 + ti) * 0.020
        tc = lpod_c + lr_dir * tx - lu_dir * 0.042 + ln_dir * 0.033
        _add_cylinder(bm, tc - ln_dir * 0.003, tc + ln_dir * 0.012 + lu_dir * 0.004,
                      0.0032, 0.0026, segs=16, bevel_caps=0.0008, mat_idx=2, uv_rect=UV_CON_DARK)
        # Protective divider fins
        _add_bevel_box_frame(
            bm, tc + lr_dir * 0.010, lr_dir, lu_dir, ln_dir,
            (0.0028, 0.012, 0.024), bevel_w=0.0006, bevel_segs=1, mat_idx=0,
        )

    # ------------------------------------------------------------------
    # C. Articulated Right-Hand Orange-Bezel Tactical MFD on Swing-Arm (Ref 1!)
    # Clean outboard clearance from sculpted right flight stick!
    # ------------------------------------------------------------------
    _add_cylinder(bm, (0.21, 0.54, -0.52), (0.27, 0.40, -0.355), 0.016, 0.016, segs=24, mat_idx=0)
    # Matching machined cylindrical rotary elbow knuckle on starboard arm
    _add_cylinder(bm, (0.242, 0.395, -0.350), (0.315, 0.395, -0.350), 0.038, 0.038,
                  segs=28, bevel_caps=0.004, mat_idx=0)
    _add_cylinder(bm, (0.266, 0.395, -0.350), (0.292, 0.395, -0.350), 0.042, 0.042,
                  segs=28, bevel_caps=0.003, mat_idx=1)
    _add_cylinder(bm, (0.302, 0.395, -0.350), (0.362, 0.395, -0.285), 0.019, 0.017, segs=24, mat_idx=0)

    rpod_c = Vector((0.360, 0.398, -0.240))
    ryaw = math.radians(-36.0)  # faces inward (-X) toward pilot!
    rtilt = math.radians(34.0)
    rn_dir = Vector((math.sin(ryaw) * math.cos(rtilt), -math.cos(ryaw) * math.cos(rtilt), math.sin(rtilt))).normalized()
    rr_dir = Vector((math.cos(ryaw), math.sin(ryaw), 0.0)).normalized()
    ru_dir = rn_dir.cross(rr_dir).normalized()

    # Dark armored rear chassis
    _add_bevel_box_frame(
        bm, rpod_c - rn_dir * 0.012, rr_dir, ru_dir, rn_dir,
        (0.140, 0.026, 0.124), bevel_w=0.006, bevel_segs=2, mat_idx=2, uv_rect=UV_CON_DARK,
    )
    # Iconic bright safety-orange beveled outer armored frame (Ref 1!)
    mfd_w, mfd_h = 0.114, 0.082
    _add_trapezoid_bezel(
        bm, rpod_c + ru_dir * 0.008 + rn_dir * 0.006, rr_dir, ru_dir, rn_dir,
        mfd_w, mfd_w, mfd_h, rim_w=0.012, depth=0.018,
        mat_idx=2, uv_rect=UV_CON_ORANGE, top_shift_x=0.0,
    )
    # 4 brushed-aluminum corner mounting clamp lugs on orange bezel
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            lc = rpod_c + rr_dir * (sx * 0.066) + ru_dir * (0.008 + sz * 0.049) + rn_dir * 0.012
            _add_bevel_box_frame(
                bm, lc, rr_dir, ru_dir, rn_dir,
                (0.014, 0.010, 0.014), bevel_w=0.002, bevel_segs=1, mat_idx=1,
            )
    # Row of 7 crisp physical softkeys along bottom edge of orange MFD (Ref 1!)
    for ki in range(7):
        kx = (-3.0 + ki) * 0.016
        kc = rpod_c + rr_dir * kx - ru_dir * 0.048 + rn_dir * 0.013
        k_uv = UV_CON_AMBER if ki in (0, 6) else UV_CON_DARK
        _add_bevel_box_frame(
            bm, kc, rr_dir, ru_dir, rn_dir,
            (0.012, 0.008, 0.009), bevel_w=0.0014, bevel_segs=1, mat_idx=2 if ki in (0, 6) else 1,
            uv_rect=k_uv if ki in (0, 6) else None,
        )

    right_mfd_hud = {
        "center": rpod_c + ru_dir * 0.008 + rn_dir * 0.0115,
        "right": rr_dir,
        "up": ru_dir,
        "w_top": mfd_w,
        "w_bot": mfd_w,
        "h": mfd_h,
        "top_shift": 0.0,
    }

    obj = _new_obj("Delta7_Flight_Controls", bm, [mats["kuat_grey"], mats["alum"], mats["console"]], smooth=True)
    return obj, right_mfd_hud


# ==============================================================================
# 7. WATERTIGHT COCKPIT TUB, SIDEWALL PANELS, JEDI SEAT & REAR LIFT HOOP
# ==============================================================================

def _build_cockpit_tub_and_seat(mats):
    # Materials: [0]=kuat_grey, [1]=hull (cream coaming rim!), [2]=console, [3]=alum
    bm = bmesh.new()

    # 1. Continuous Watertight Sculpted Cockpit Tub (Y = -0.68 .. +0.86)
    # Lofted U-shaped cross-section stations ensuring ZERO gaps in VR 360-deg head turn!
    y_stations = [
        (-0.68, 0.30, -0.53, -0.05),
        (-0.52, 0.38, -0.54, -0.06),
        (-0.30, 0.44, -0.54, -0.08),
        (-0.05, 0.46, -0.54, -0.10),
        (0.22,  0.46, -0.54, -0.12),
        (0.46,  0.43, -0.53, -0.11),
        (0.68,  0.34, -0.50, -0.09),
        (0.84,  0.20, -0.45, -0.082),
    ]
    n_x_prof = 22
    tub_rings = []
    for (y, hw, z_flr, z_rim) in y_stations:
        row = []
        # Walk from port upper outer sill -> port inner sill -> down wall -> floor -> stbd wall -> stbd outer sill
        for xi in range(n_x_prof):
            s = -1.0 + 2.0 * xi / float(n_x_prof - 1)  # -1..+1
            ang = s * math.pi * 0.5
            x = math.sin(ang) * hw
            # Rounded ergonomic tub wall + flat central floor well
            c_ang = max(0.0, math.cos(ang))
            z = z_rim - (z_rim - z_flr) * (c_ang ** 0.52)
            row.append(bm.verts.new(Vector((x, y, z))))
        tub_rings.append(row)

    tub_faces = []
    for yi in range(len(tub_rings) - 1):
        rA, rB = tub_rings[yi], tub_rings[yi + 1]
        for xi in range(n_x_prof - 1):
            f = bm.faces.new((rA[xi], rA[xi + 1], rB[xi + 1], rB[xi]))
            f.material_index = 0
            tub_faces.append(f)

    # Watertight Rear Bulkhead Wall at Y = -0.68 & Forward Footwell Bulkhead at Y = +0.84
    rear_top = [bm.verts.new(Vector((v.co.x, -0.68, 0.14 - 0.16 * (v.co.x / 0.32) ** 2))) for v in tub_rings[0]]
    for xi in range(n_x_prof - 1):
        f = bm.faces.new((tub_rings[0][xi], rear_top[xi], rear_top[xi + 1], tub_rings[0][xi + 1]))
        f.material_index = 0
        tub_faces.append(f)
    # Forward footwell bulkhead closure
    f_fwd = bm.faces.new(tub_rings[-1])
    f_fwd.material_index = 0
    tub_faces.append(f_fwd)
    _apply_box_uv(bm, scale=1.4, faces=tub_faces)

    # 2. Sleek Low-Profile Beveled Kuat Coaming Rim + Aerodynamic Fuselage Side Fairing Skirt (Ref 1 & Ref 3!)
    coam_pts = []
    for k in range(48):
        ang = 2.0 * math.pi * k / 48.0
        ca, sa = math.cos(ang), math.sin(ang)
        if ca >= 0.0:
            y = 0.08 + ca * 0.83
            hw = 0.460 * ((1.0 - ca * 0.62) ** 0.52)
            z = -0.114 + ca * 0.014
        else:
            y = 0.08 + ca * 0.78
            hw = 0.460 * ((1.0 + ca * 0.35) ** 0.55)
            z = -0.114 - ca * 0.060
        x = sa * hw
        coam_pts.append(Vector((x, y, z)))
    coam_pts.append(coam_pts[0].copy())
    coam_tans = []
    for i in range(len(coam_pts)):
        im = (i - 1) % (len(coam_pts) - 1)
        ip = (i + 1) % (len(coam_pts) - 1)
        coam_tans.append((coam_pts[ip] - coam_pts[im]).normalized())
    coam_ups = [Vector((0.0, 0.0, 1.0)) for _ in coam_pts]
    # Note: loop is CW from above, so binormal b = t x u points INWARD (+px = inward, -px = OUTWARD onto wings!)
    coam_prof = [
        ( 0.022, -0.026),   # inner tub lip bottom
        ( 0.024,  0.002),   # inner coaming rim bevel
        ( 0.008,  0.013),   # crisp narrow architectural top edge
        (-0.016,  0.011),   # outer upper bevel shoulder
        (-0.040, -0.012),   # upper fairing shoulder
        (-0.145, -0.148),   # sleek sloped aerodynamic fairing blending OUTWARD cleanly onto delta wing!
        (-0.138, -0.178),   # submerged flange inside wing hull (watertight!)
        ( 0.016, -0.044),   # inner hidden return
    ]
    # Use clean non-wrapping UV inside UV_HULL_CREAM avoiding seam jump!
    _sweep_profile(bm, coam_pts, coam_tans, coam_ups, coam_prof, closed_profile=True, cap_ends=False,
                   mat_idx=1, uv_rect=(0.06, 0.22, 0.08, 0.42), uv_u_scale=0.95, uv_v_scale=0.98)

    # 3. Floor Anti-Slip Tread Ribs & Rudder Foot Pedals
    for rx in (-0.16, -0.08, 0.0, 0.08, 0.16):
        _add_bevel_box(
            bm, (rx, 0.20, -0.530), (0.024, 0.62, 0.012),
            bevel_w=0.0025, bevel_segs=1, mat_idx=2, uv_rect=UV_CON_DARK,
        )
    for side in (-1.0, 1.0):
        _add_bevel_box(
            bm, (side * 0.165, 0.64, -0.495), (0.072, 0.018, 0.085),
            rot_euler=(math.radians(24.0), 0.0, 0.0), bevel_w=0.004, bevel_segs=2, mat_idx=3,
        )

    # 4. Starboard & Port Sculpted Sidewall Auxiliary Consoles (Ref 3!)
    # Starboard wall aux panel with glowing blue telemetry strip, 2 pairs red LEDs, & 2x4 amber grid!
    _add_bevel_box(
        bm, (0.415, 0.22, -0.325), (0.032, 0.34, 0.185),
        rot_euler=(0.0, math.radians(-14.0), 0.0), bevel_w=0.006, bevel_segs=2,
        mat_idx=2, uv_rect=UV_CON_DARK,
    )
    # Recessed glowing cyan auxiliary status strip on starboard wall (Ref 3!)
    _add_bevel_box(
        bm, (0.396, 0.24, -0.282), (0.008, 0.150, 0.048),
        rot_euler=(0.0, math.radians(-14.0), 0.0), bevel_w=0.002, bevel_segs=1,
        mat_idx=2, uv_rect=UV_CON_CYAN,
    )
    # Two vertical pairs of crimson LEDs forward of the blue aux panel
    for dy_l in (0.335, 0.360):
        for dz_l in (-0.268, -0.292):
            _add_cylinder(
                bm, (0.402, dy_l, dz_l), (0.390, dy_l, dz_l), 0.0052, 0.0042,
                segs=20, bevel_caps=0.001, mat_idx=2, uv_rect=UV_CON_RED,
            )
    # Lower 2x4 illuminated amber/red switch block on starboard wall (Ref 3 bottom-right!)
    for row_i in range(4):
        for col_i in range(2):
            sy = 0.085 + row_i * 0.016
            sz = -0.360 - col_i * 0.016
            sw_uv = UV_CON_AMBER if (row_i + col_i) % 3 != 0 else UV_CON_RED
            _add_bevel_box(
                bm, (0.396, sy, sz), (0.010, 0.012, 0.012),
                rot_euler=(0.0, math.radians(-14.0), 0.0), bevel_w=0.0014, bevel_segs=1,
                mat_idx=2, uv_rect=sw_uv,
            )

    # Port sidewall matching multi-layered Kuat structural panel, machined ribs, conduit & glowing switches
    _add_bevel_box(
        bm, (-0.415, 0.22, -0.325), (0.032, 0.34, 0.185),
        rot_euler=(0.0, math.radians(14.0), 0.0), bevel_w=0.006, bevel_segs=2,
        mat_idx=0,
    )
    _add_bevel_box(
        bm, (-0.398, 0.22, -0.335), (0.012, 0.28, 0.125),
        rot_euler=(0.0, math.radians(14.0), 0.0), bevel_w=0.004, bevel_segs=2,
        mat_idx=2, uv_rect=UV_CON_DARK,
    )
    for ry_rib in (0.12, 0.22, 0.32):
        _add_bevel_box(
            bm, (-0.392, ry_rib, -0.335), (0.012, 0.014, 0.135),
            rot_euler=(0.0, math.radians(14.0), 0.0), bevel_w=0.002, bevel_segs=1, mat_idx=3,
        )
    _add_cylinder(bm, (-0.398, -0.05, -0.235), (-0.382, 0.45, -0.245), 0.011, 0.011, segs=24, mat_idx=3)
    for bi in range(4):
        _add_bevel_box(
            bm, (-0.394, 0.26 + bi * 0.026, -0.262), (0.012, 0.015, 0.013),
            rot_euler=(0.0, math.radians(14.0), 0.0), bevel_w=0.0015, bevel_segs=1,
            mat_idx=2, uv_rect=UV_CON_AMBER if bi < 3 else UV_CON_RED,
        )

    # 5. Cushioned Ergonomic Jedi Pilot Seat & Contoured Headrest (Y = -0.10 .. -0.58)
    # Seat pan cushion
    _add_bevel_box(
        bm, (0.0, -0.06, -0.475), (0.42, 0.42, 0.078),
        rot_euler=(math.radians(-6.0), 0.0, 0.0), bevel_w=0.022, bevel_segs=3,
        mat_idx=2, uv_rect=UV_CON_GRIP,
    )
    # Armored gunmetal seat back shell
    _add_bevel_box(
        bm, (0.0, -0.36, -0.215), (0.43, 0.078, 0.48),
        rot_euler=(math.radians(16.0), 0.0, 0.0), bevel_w=0.018, bevel_segs=3,
        mat_idx=0,
    )
    # Segmented dark leather backrest cushions (3 horizontal ribbed bolsters!)
    for bi in range(3):
        bz = -0.35 + bi * 0.125
        by = -0.28 - bi * 0.036
        _add_bevel_box(
            bm, (0.0, by, bz), (0.34, 0.062, 0.106),
            rot_euler=(math.radians(16.0), 0.0, 0.0), bevel_w=0.018, bevel_segs=3,
            mat_idx=2, uv_rect=UV_CON_GRIP,
        )
    # Sculpted side lumbar bolsters & brushed-aluminum shoulder harness trim
    for side in (-1.0, 1.0):
        _add_bevel_box(
            bm, (side * 0.20, -0.29, -0.22), (0.072, 0.14, 0.40),
            rot_euler=(math.radians(16.0), 0.0, side * math.radians(-14.0)),
            bevel_w=0.018, bevel_segs=3, mat_idx=2, uv_rect=UV_CON_GRIP,
        )
        _add_bevel_box(
            bm, (side * 0.115, -0.37, 0.005), (0.072, 0.032, 0.036),
            rot_euler=(math.radians(16.0), 0.0, 0.0), bevel_w=0.004, bevel_segs=2, mat_idx=3,
        )
    # Contoured Jedi pilot headrest (positioned cleanly behind eye at Y = -0.39, Z = +0.06)
    _add_bevel_box(
        bm, (0.0, -0.405, 0.068), (0.24, 0.088, 0.145),
        rot_euler=(math.radians(12.0), 0.0, 0.0), bevel_w=0.024, bevel_segs=3,
        mat_idx=2, uv_rect=UV_CON_GRIP,
    )

    # 6. Rear Structural Arch Hoop & Articulated Lift Arms (Ref 3 right side, strictly behind pilot!)
    hoop_c = []
    for k in range(29):
        ang = math.pi * (k / 28.0)  # 0 (port sill) -> pi/2 (top) -> pi (stbd sill)
        x = -math.cos(ang) * 0.385
        z = -0.05 + math.sin(ang) * 0.345
        y = -0.48 - math.sin(ang) * 0.10
        hoop_c.append(Vector((x, y, z)))
    hoop_t = [(hoop_c[min(i + 1, 28)] - hoop_c[max(i - 1, 0)]).normalized() for i in range(29)]
    hoop_u = [Vector((0.0, 1.0, 0.0)) for _ in hoop_c]
    hoop_pr = [(-0.018, -0.024), (0.018, -0.024), (0.022, 0.016), (-0.022, 0.016)]
    _sweep_profile(bm, hoop_c, hoop_t, hoop_u, hoop_pr, closed_profile=True, cap_ends=True,
                   mat_idx=0, uv_u_scale=1.5, uv_v_scale=4.0)
    # Twin articulated rear lift arms solidly joining rear sidewall hinge to rear structural arch hoop!
    for side in (-1.0, 1.0):
        _add_cylinder(bm, (side * 0.36, -0.49, -0.06), (side * 0.36, -0.34, 0.04), 0.018, 0.016, segs=24, mat_idx=2, uv_rect=UV_CON_DARK)
        _add_cylinder(bm, (side * 0.36, -0.34, 0.04), (side * 0.29, -0.53, 0.175), 0.014, 0.013, segs=24, mat_idx=3)
        # Machined hinge clevis knuckle at elbow joint
        _add_cylinder(bm, (side * 0.34, -0.34, 0.04), (side * 0.38, -0.34, 0.04), 0.022, 0.022, segs=24, mat_idx=3)

    obj = _new_obj("Delta7_Cockpit_Tub_Seat", bm, [mats["kuat_grey"], mats["hull"], mats["console"], mats["alum"]], smooth=True)
    return obj


# ==============================================================================
# 8. EXTERIOR WEDGE NOSE, CRIMSON/CREAM LIVERY & STARBOARD ROUNDEL (Ref 1 & 3)
# ==============================================================================

def _build_exterior_wedge_nose(mats):
    # Materials: [0]=hull, [1]=kuat_grey, [2]=console
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    # 1. Iconic Tapered Delta-7 Aethersprite Wedge Nose & Forward Wings (Y = -0.70 .. +3.55)
    # Strictly below -6.0 deg from PILOT_EYE = (0.0, 0.095, 0.012)!
    # Cross-section stations along Y: (y, half_wing_w, z_spine_top, z_wing_edge, z_belly)
    nose_stations = [
        (-0.70, 1.62, -0.14, -0.32, -0.60),
        (-0.10, 1.48, -0.13, -0.30, -0.60),
        (0.55,  1.26, -0.11, -0.27, -0.58),
        (0.92,  1.12, -0.092, -0.255, -0.55),
        (1.38,  0.94, -0.145, -0.250, -0.51),
        (1.95,  0.71, -0.205, -0.265, -0.47),
        (2.55,  0.47, -0.268, -0.295, -0.43),
        (3.15,  0.23, -0.328, -0.335, -0.40),
        (3.58,  0.055, -0.368, -0.372, -0.395),
    ]

    # Build symmetrical upper wedge deck + chamfered wing leading edges + underside belly
    # Avoid overlapping cockpit opening for Y < 0.88 by splitting port & starboard flanks!
    n_s = len(nose_stations)
    # Upper deck grid across X: 15 columns (-1.0 .. +1.0)
    # Columns 0..4 = port outer wing, 5..9 = center nose (only active for Y >= 0.90), 10..14 = stbd outer wing
    xs_frac = [-1.0, -0.82, -0.62, -0.44, -0.34, -0.22, -0.11, 0.0, 0.11, 0.22, 0.34, 0.44, 0.62, 0.82, 1.0]
    n_x = len(xs_frac)

    top_grid = []
    bot_grid = []
    for yi, (y, hw, z_sp, z_ed, z_bl) in enumerate(nose_stations):
        t_row = []
        b_row = []
        for fx in xs_frac:
            ax = abs(fx)
            x = fx * hw
            # Smooth raised nose spine near centerline, sloping out to sleek wedge wings!
            spine_lift = math.exp(-((ax / 0.22) ** 2))
            z_top = z_ed + (z_sp - z_ed) * (0.28 * (1.0 - ax) + 0.72 * spine_lift)
            # Slightly recess the cockpit cutout edges so flanks join cleanly under coaming sill
            if y < 0.86 and ax < 0.36:
                z_top = min(z_top, -0.19)
            z_bot = z_ed - 0.03 + (z_bl - (z_ed - 0.03)) * (1.0 - ax * ax)
            t_row.append(bm.verts.new(Vector((x, y, z_top))))
            b_row.append(bm.verts.new(Vector((x, y, z_bot))))
        top_grid.append(t_row)
        bot_grid.append(b_row)

    def _assign_livery_uv(face, ax_mid, va, vb):
        # Authentic Episode II Obi-Wan Delta-7 livery (Ref 1 & Ref 3!):
        # Center spine = weathered cream, flanked by tapered cream V-stripes & rich Republic crimson panels!
        if ax_mid < 0.16 or (0.34 < ax_mid < 0.49) or ax_mid > 0.88:
            u0, u1 = UV_HULL_CREAM[0], UV_HULL_CREAM[1]
            v0, v1 = UV_HULL_CREAM[2], UV_HULL_CREAM[3]
        else:
            u0, u1 = UV_HULL_CRIMSON[0], UV_HULL_CRIMSON[1]
            v0, v1 = UV_HULL_CRIMSON[2], UV_HULL_CRIMSON[3]
        v_a = v0 + va * (v1 - v0)
        v_b = v0 + vb * (v1 - v0)
        for lp, uv in zip(face.loops, [(u0, v_a), (u1, v_a), (u1, v_b), (u0, v_b)]):
            lp[uv_layer].uv = uv

    for yi in range(n_s - 1):
        va = yi / float(n_s - 1)
        vb = (yi + 1) / float(n_s - 1)
        y_mid = 0.5 * (nose_stations[yi][0] + nose_stations[yi + 1][0])
        for xi in range(n_x - 1):
            ax_mid = abs(0.5 * (xs_frac[xi] + xs_frac[xi + 1]))
            # Skip interior cockpit hole on top surface for Y < 0.88!
            if y_mid < 0.88 and ax_mid < 0.34:
                continue
            rA, rB = top_grid[yi], top_grid[yi + 1]
            f_top = bm.faces.new((rA[xi], rA[xi + 1], rB[xi + 1], rB[xi]))
            f_top.material_index = 0
            _assign_livery_uv(f_top, ax_mid, va, vb)

        # Complete underside belly shell
        for xi in range(n_x - 1):
            rA, rB = bot_grid[yi], bot_grid[yi + 1]
            f_bot = bm.faces.new((rA[xi + 1], rA[xi], rB[xi], rB[xi + 1]))
            f_bot.material_index = 0
            _assign_livery_uv(f_bot, 0.08, va, vb)

        # Port & starboard chamfered wing leading edges
        for edge_idx, rev in [(0, False), (n_x - 1, True)]:
            v0, v1 = top_grid[yi][edge_idx], top_grid[yi + 1][edge_idx]
            v2, v3 = bot_grid[yi + 1][edge_idx], bot_grid[yi][edge_idx]
            f_ed = bm.faces.new((v0, v1, v2, v3) if not rev else (v1, v0, v3, v2))
            f_ed.material_index = 0
            _assign_livery_uv(f_ed, 0.92, va, vb)

    # Cap sharp nose tip
    for xi in range(n_x - 1):
        ft = bm.faces.new((top_grid[-1][xi], top_grid[-1][xi + 1], bot_grid[-1][xi + 1], bot_grid[-1][xi]))
        ft.material_index = 0
        _assign_livery_uv(ft, 0.08, 0.9, 1.0)

    # 2. Sculpted Raised Beveled Centerline Nose Spine Ridge (Ref 3 iconic sleek fuselage ridge!)
    spine_pts = [
        Vector((0.0, 0.90, -0.094)),
        Vector((0.0, 1.45, -0.142)),
        Vector((0.0, 2.15, -0.212)),
        Vector((0.0, 2.95, -0.296)),
        Vector((0.0, 3.54, -0.360)),
    ]
    sp_rings = []
    sp_widths = [0.165, 0.145, 0.112, 0.072, 0.028]
    sp_heights = [0.022, 0.020, 0.017, 0.013, 0.007]
    for pt, sw, sh in zip(spine_pts, sp_widths, sp_heights):
        row = [
            bm.verts.new(Vector((-sw, pt.y, pt.z - sh * 0.9))),
            bm.verts.new(Vector((-sw * 0.65, pt.y, pt.z + sh * 0.4))),
            bm.verts.new(Vector((0.0, pt.y, pt.z + sh * 0.85))),
            bm.verts.new(Vector((sw * 0.65, pt.y, pt.z + sh * 0.4))),
            bm.verts.new(Vector((sw, pt.y, pt.z - sh * 0.9))),
        ]
        sp_rings.append(row)
    sp_faces = []
    for i in range(len(sp_rings) - 1):
        rA, rB = sp_rings[i], sp_rings[i + 1]
        for j in range(4):
            f = bm.faces.new((rA[j], rA[j + 1], rB[j + 1], rB[j]))
            f.material_index = 0
            sp_faces.append(f)
    _apply_box_uv(bm, scale=0.8, u_min=UV_HULL_CREAM[0], u_max=UV_HULL_CREAM[1],
                  v_min=UV_HULL_CREAM[2], v_max=UV_HULL_CREAM[3], faces=sp_faces)

    # 3. Sleek Flush-Integrated Armored Wing Cooling Grilles & Twin Heat-Sink Strakes (Ref 1!)
    for side in (-1.0, 1.0):
        # Sleek low-profile recessed cooling bezel conforming smoothly to wing surface camber
        _add_bevel_box(
            bm, (side * 0.86, 0.88, -0.242), (0.145, 0.42, 0.018),
            rot_euler=(math.radians(-1.5), math.radians(side * 4.5), math.radians(-side * 20.0)),
            bevel_w=0.005, bevel_segs=2, mat_idx=1,
        )
        # Dark recessed radiator louver inset inside cooling frame
        _add_bevel_box(
            bm, (side * 0.86, 0.88, -0.233), (0.105, 0.34, 0.006),
            rot_euler=(math.radians(-1.5), math.radians(side * 4.5), math.radians(-side * 20.0)),
            bevel_w=0.0015, bevel_segs=1, mat_idx=2, uv_rect=UV_CON_DARK,
        )
        # Wing surface twin crimson heat-sink strakes (exact Ref 1 detail!)
        for fi in range(2):
            _add_bevel_box(
                bm, (side * (0.98 + fi * 0.036), 0.64, -0.246), (0.018, 0.14, 0.020),
                rot_euler=(0.0, math.radians(side * 4.0), math.radians(-side * 22.0)),
                bevel_w=0.003, bevel_segs=1, mat_idx=0, uv_rect=UV_HULL_CRIMSON,
            )

    # 4. Starboard Wing Galactic Republic 8-Spoked Roundel Inlay Disc (Ref 1!)
    # Seated flush on starboard forward wing at X = +0.58, Y = +1.36!
    rd_c = Vector((0.58, 1.36, -0.194))
    rd_n = Vector((0.11, 0.09, 0.99)).normalized()
    rd_r = Vector((1.0, 0.0, -0.11)).normalized()
    rd_u = rd_n.cross(rd_r).normalized()
    rd_rad = 0.155
    vc = bm.verts.new(rd_c)
    segs_rd = 36
    ring_rd = []
    for k in range(segs_rd):
        a = 2.0 * math.pi * k / float(segs_rd)
        ring_rd.append(bm.verts.new(rd_c + (rd_r * math.cos(a) + rd_u * math.sin(a)) * rd_rad))
    uc = 0.5 * (UV_HULL_ROUNDEL[0] + UV_HULL_ROUNDEL[1])
    vc_uv = 0.5 * (UV_HULL_ROUNDEL[2] + UV_HULL_ROUNDEL[3])
    ur_uv = 0.5 * (UV_HULL_ROUNDEL[1] - UV_HULL_ROUNDEL[0])
    vr_uv = 0.5 * (UV_HULL_ROUNDEL[3] - UV_HULL_ROUNDEL[2])
    for k in range(segs_rd):
        nk = (k + 1) % segs_rd
        f = bm.faces.new((vc, ring_rd[k], ring_rd[nk]))
        f.material_index = 0
        a0 = 2.0 * math.pi * k / float(segs_rd)
        a1 = 2.0 * math.pi * nk / float(segs_rd)
        f.loops[0][uv_layer].uv = (uc, vc_uv)
        f.loops[1][uv_layer].uv = (uc + math.cos(a0) * ur_uv, vc_uv + math.sin(a0) * vr_uv)
        f.loops[2][uv_layer].uv = (uc + math.cos(a1) * ur_uv, vc_uv + math.sin(a1) * vr_uv)

    # 5. Port Wing Recessed Machined Astromech Socket Collar (around R4-P17 at -0.62, 1.18!)
    sock_c = Vector((-0.62, 1.18, -0.215))
    _add_ring_bezel(bm, sock_c, Vector((0.0, 0.0, 1.0)), 0.212, 0.252, 0.036, segs=36, mat_idx=1)
    # Dark interior well floor beneath R4 dome
    _add_cylinder(bm, (-0.62, 1.18, -0.27), (-0.62, 1.18, -0.22), 0.225, 0.225, segs=36,
                  bevel_caps=0.002, mat_idx=2, uv_rect=UV_CON_DARK)

    obj = _new_obj("Delta7_Exterior_Nose_Wings", bm, [mats["hull"], mats["kuat_grey"], mats["console"]], smooth=True)
    return obj


# ==============================================================================
# 9. OBI-WAN'S PORT R4-P17 ASTROMECH DOME (Ref 1 & Ref 3!)
# ==============================================================================

def _build_r4p17_dome(mats):
    # Materials: [0]=r4_dome, [1]=alum, [2]=console
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    # Exact prompt coordinate: X = -0.62, Y = +1.18, Z = -0.14 (visible in left-forward POV!)
    base_c = Vector((-0.62, 1.18, -0.14))

    # High-res 40-segment iconic Obi-Wan R4-P17 lathe dome profile (Ref 1 & Ref 3!)
    # (dz relative to base_c.z, radius, v_coord in texture [0=bottom..1=crown])
    lathe_prof = [
        (-0.088, 0.218, 0.02),   # submerged lower crimson socket collar
        (-0.056, 0.218, 0.09),   # collar top
        (-0.048, 0.211, 0.11),   # recessed shadow seam groove
        (-0.042, 0.216, 0.13),   # lower metallic skirt bottom
        (-0.005, 0.214, 0.25),   # metallic skirt top
        (0.002,  0.209, 0.27),   # mid-ring seam groove
        (0.010,  0.212, 0.30),   # main crimson dome base
        (0.052,  0.202, 0.44),   # tapered mid-dome
        (0.094,  0.184, 0.58),   # upper crimson dome
        (0.128,  0.158, 0.70),   # shoulder transition to silver crown
        (0.156,  0.124, 0.80),   # curved silver crown lower
        (0.176,  0.084, 0.89),   # curved silver crown upper
        (0.188,  0.042, 0.96),   # flat-domed crown center cap
        (0.192,  0.004, 0.995),  # apex
    ]
    segs = 40
    rings = []
    for (dz, rad, v_uv) in lathe_prof:
        rv = []
        for k in range(segs):
            a = 2.0 * math.pi * k / float(segs)
            pt = Vector((base_c.x + math.cos(a) * rad, base_c.y + math.sin(a) * rad, base_c.z + dz))
            rv.append(bm.verts.new(pt))
        rings.append((rv, v_uv))

    for ri in range(len(rings) - 1):
        (rA, vA), (rB, vB) = rings[ri], rings[ri + 1]
        for k in range(segs):
            nk = (k + 1) % segs
            u0 = k / float(segs)
            u1 = (k + 1) / float(segs)
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = 0
            for lp, uv in zip(f.loops, [(u0, vA), (u1, vA), (u1, vB), (u0, vB)]):
                lp[uv_layer].uv = uv

    # 3D Machined Astromech Greebles mounted flush on the dome curvature!
    # Angle conventions around base_c:
    #   +X (ang=0) points directly inboard toward cockpit centerline!
    #   -Y (ang=-90 deg) points directly rearward toward the pilot!
    #   So ang = -35 deg .. -65 deg faces DIRECTLY toward the Pilot POV & Ref 3 camera!

    def dome_surface(ang_deg, dz, rad_offset=0.0):
        # Interpolate dome radius at dz
        r_interp = 0.205
        for i in range(len(lathe_prof) - 1):
            z0, r0, _ = lathe_prof[i]
            z1, r1, _ = lathe_prof[i + 1]
            if z0 <= dz <= z1:
                t = (dz - z0) / max(z1 - z0, 1e-5)
                r_interp = r0 + t * (r1 - r0)
                break
        a = math.radians(ang_deg)
        rad_dir = Vector((math.cos(a), math.sin(a), 0.0))
        tan_dir = Vector((-math.sin(a), math.cos(a), 0.0))
        # Outward surface normal tilts upward slightly along conical dome
        n_out = (rad_dir * 0.92 + Vector((0.0, 0.0, 0.39))).normalized()
        up_surf = tan_dir.cross(n_out).normalized()
        pt = Vector((base_c.x, base_c.y, base_c.z + dz)) + rad_dir * (r_interp + rad_offset)
        return pt, tan_dir, up_surf, n_out

    # 1. Primary Photoreceptor Eye Housing & Machined Optical Lens Barrel (Ref 1 & Ref 3!)
    # Positioned at ang = -66 deg (facing rear-inboard toward pilot & 3/4 camera!)
    eye_pt, eye_r, eye_u, eye_n = dome_surface(-66.0, 0.032, rad_offset=0.002)
    # Beveled brushed-aluminum trapezoidal eye surround housing
    _add_bevel_box_frame(
        bm, eye_pt + eye_n * 0.008, eye_r, eye_u, eye_n,
        (0.068, 0.022, 0.056), bevel_w=0.004, bevel_segs=2, mat_idx=1,
    )
    # Cylindrical machined aluminum photoreceptor bezel barrel (28 segs!)
    _add_cylinder(
        bm, eye_pt + eye_n * 0.010, eye_pt + eye_n * 0.036, 0.024, 0.021,
        segs=28, bevel_caps=0.003, mat_idx=1,
    )
    # Recessed glossy dark optical eye lens
    _add_cylinder(
        bm, eye_pt + eye_n * 0.032, eye_pt + eye_n * 0.039, 0.0155, 0.013,
        segs=28, bevel_caps=0.002, mat_idx=2, uv_rect=UV_CON_DARK,
    )

    # 2. Recessed Glowing Electric-Blue Logic Display Strip (Ref 3 iconic glowing blue bar!)
    # Positioned right next to the eye facing inboard-rearward toward Pilot POV & Ref 3!
    log_pt, log_r, log_u, log_n = dome_surface(-26.0, 0.036, rad_offset=0.002)
    _add_bevel_box_frame(
        bm, log_pt + log_n * 0.006, log_r, log_u, log_n,
        (0.088, 0.016, 0.032), bevel_w=0.003, bevel_segs=2, mat_idx=1,
    )
    _add_bevel_box_frame(
        bm, log_pt + log_n * 0.012, log_r, log_u, log_n,
        (0.074, 0.008, 0.020), bevel_w=0.0015, bevel_segs=1, mat_idx=2, uv_rect=UV_CON_CYAN,
    )

    # 3. Secondary Forward-Inboard Photoreceptor / Holoprojector Ball Turret (Ref 1 & Ref 3!)
    holo_pt, holo_r, holo_u, holo_n = dome_surface(18.0, 0.118, rad_offset=0.004)
    _add_cylinder(bm, holo_pt - holo_n * 0.008, holo_pt + holo_n * 0.020, 0.022, 0.017,
                  segs=24, bevel_caps=0.003, mat_idx=1)
    _add_cylinder(bm, holo_pt + holo_n * 0.016, holo_pt + holo_n * 0.028, 0.011, 0.009,
                  segs=24, bevel_caps=0.002, mat_idx=2, uv_rect=UV_CON_DARK)

    # 4. Upper Rear-Outboard Sensor Periscope & Crimson/Silver Trim Nubs (Ref 1!)
    peri_pt, peri_r, peri_u, peri_n = dome_surface(-128.0, 0.145, rad_offset=0.003)
    _add_cylinder(bm, peri_pt - peri_n * 0.008, peri_pt + peri_n * 0.028, 0.016, 0.013,
                  segs=24, bevel_caps=0.002, mat_idx=1)
    # Glowing red/amber diagnostic indicator dot below photoreceptor eye
    ind_pt, ind_r, ind_u, ind_n = dome_surface(-96.0, -0.022, rad_offset=0.002)
    _add_cylinder(bm, ind_pt - ind_n * 0.004, ind_pt + ind_n * 0.008, 0.012, 0.010,
                  segs=24, bevel_caps=0.002, mat_idx=2, uv_rect=UV_CON_RED)

    obj = _new_obj("Delta7_R4P17_Dome", bm, [mats["r4_dome"], mats["alum"], mats["console"]], smooth=True)
    return obj


# ==============================================================================
# 10. SLEEK STREAMLINED BUBBLE CANOPY SHELL (ONLY mesh with canopy/glass!)
# ==============================================================================

def _build_canopy_glass(mats):
    # ONLY mesh/material allowed to contain "canopy", "glass", or "window"!
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    # Silky-smooth 20-station aerodynamic teardrop bubble canopy matching coaming perimeter cleanly!
    n_st = 20
    n_arc = 32
    grid = []
    for yi in range(n_st):
        t = yi / float(n_st - 1)  # 0 (rear Y=-0.70) .. 1 (front brow Y=+0.90)
        y = -0.70 + t * 1.60
        # Smooth analytical teardrop width & height envelope matching coaming sill
        s_env = math.sin(math.pi * (0.06 + 0.88 * t))
        hw = 0.455 * (s_env ** 0.62)
        z_sill = -0.105 + 0.055 * ((1.0 - t) ** 2) - 0.010 * (t ** 2)
        # Smooth dome crown peaking above pilot head (Y ~ 0.0) and meeting front coaming cleanly at Y=+0.90!
        z_peak = z_sill + 0.460 * (math.sin(math.pi * (t ** 0.92)) ** 0.72)
        row = []
        for k in range(n_arc + 1):
            ang = math.pi * (k / float(n_arc))  # 0 (stbd) .. pi/2 (top) .. pi (port)
            x = math.cos(ang) * hw
            z = z_sill + (z_peak - z_sill) * (math.sin(ang) ** 0.80)
            row.append(bm.verts.new(Vector((x, y, z))))
        grid.append(row)

    for yi in range(n_st - 1):
        va = yi / float(n_st - 1)
        vb = (yi + 1) / float(n_st - 1)
        rA, rB = grid[yi], grid[yi + 1]
        for k in range(n_arc):
            ua = k / float(n_arc)
            ub = (k + 1) / float(n_arc)
            f = bm.faces.new((rA[k], rB[k], rB[k + 1], rA[k + 1]))
            f.material_index = 0
            for lp, uv in zip(f.loops, [(ua, va), (ua, vb), (ub, vb), (ub, va)]):
                lp[uv_layer].uv = uv

    obj = _new_obj("Delta7_Canopy_Glass", bm, [mats["glass"]], smooth=True)
    return obj


# ==============================================================================
# 11. SINGLE UNIFIED DIEGETIC HUD MESH (Delta7_Console_HUD / Delta7_cockpit-HUD)
# ==============================================================================

def _px_to_uv(px, py):
    # Upright, non-mirrored Godot 512x512 top-left pixel -> Blender UV
    return (px / 512.0, 1.0 - (py / 512.0))


def _add_hud_arch_screen(bm, uv_layer, arch_def, rect):
    # Builds exact Episode II tall semicircular arch + straight sides + notched footer tab!
    # Every vertex maps linearly into HUD_RECTS["S_ARCH_MAIN"] = (px0, py0, px1, py1).
    px0, py0, px1, py1 = rect
    c = arch_def["center"]
    r_v = arch_def["right"]
    u_v = arch_def["up"]
    w = arch_def["w"]
    h = arch_def["h"]
    rad = arch_def["r"]

    hw = w * 0.5
    hh = h * 0.5
    lz_semi = hh - rad
    lz_bot = -hh
    lz_notch = lz_bot + 0.022  # notched lower cyan bar tab height!
    hw_notch = hw * 0.78

    # Construct boundary loop CCW when viewed from pilot (+right = X, +up = Z -> normal = r x u = -Y!)
    # Start at bottom-left of notched footer, go right, step up-out, go up right edge,
    # go around semicircular top arch (0 -> 180 deg), go down left edge, step in-down!
    boundary_2d = [
        (-hw_notch, lz_bot),
        (hw_notch,  lz_bot),
        (hw_notch,  lz_notch),
        (hw,        lz_notch),
    ]
    n_arc = 32
    for i in range(n_arc + 1):
        ang = math.pi * (i / float(n_arc))  # 0 (right) -> pi/2 (top) -> pi (left)
        boundary_2d.append((math.cos(ang) * rad, lz_semi + math.sin(ang) * rad))
    boundary_2d.extend([
        (-hw,       lz_notch),
        (-hw_notch, lz_notch),
    ])

    # Fan cleanly from center point (0, 0) so every triangle is convex & guaranteed upright!
    vc = bm.verts.new(c)
    uv_c = _px_to_uv(0.5 * (px0 + px1), 0.5 * (py0 + py1))

    b_verts = []
    b_uvs = []
    for (lx, lz) in boundary_2d:
        pt = c + r_v * lx + u_v * lz
        b_verts.append(bm.verts.new(pt))
        nx = (lx + hw) / max(w, 1e-6)         # 0 (left) .. 1 (right)
        nz = (hh - lz) / max(h, 1e-6)         # 0 (top)  .. 1 (bottom) -> Godot py!
        px = px0 + nx * (px1 - px0)
        py = py0 + nz * (py1 - py0)
        b_uvs.append(_px_to_uv(px, py))

    nb = len(b_verts)
    for i in range(nb):
        ni = (i + 1) % nb
        f = bm.faces.new((vc, b_verts[i], b_verts[ni]))
        f.material_index = 0
        f.loops[0][uv_layer].uv = uv_c
        f.loops[1][uv_layer].uv = b_uvs[i]
        f.loops[2][uv_layer].uv = b_uvs[ni]


def _add_hud_trapezoid_quad(bm, uv_layer, frame_def, rect):
    px0, py0, px1, py1 = rect
    c = frame_def["center"]
    r_v = frame_def["right"]
    u_v = frame_def["up"]
    ht = frame_def["w_top"] * 0.5
    hb = frame_def["w_bot"] * 0.5
    hh = frame_def["h"] * 0.5
    sh = frame_def["top_shift"]

    p_bl = c - r_v * hb - u_v * hh
    p_br = c + r_v * hb - u_v * hh
    p_tr = c + r_v * (ht + sh) + u_v * hh
    p_tl = c + r_v * (-ht + sh) + u_v * hh

    verts = [bm.verts.new(p) for p in (p_bl, p_br, p_tr, p_tl)]
    f = bm.faces.new(verts)
    f.material_index = 0
    u0, v_top = _px_to_uv(px0, py0)
    u1, v_bot = _px_to_uv(px1, py1)
    for lp, uv in zip(f.loops, [(u0, v_bot), (u1, v_bot), (u1, v_top), (u0, v_top)]):
        lp[uv_layer].uv = uv
    return f


def _add_hud_disc(bm, uv_layer, dial_def, rect, segs=32):
    px0, py0, px1, py1 = rect
    c = dial_def["center"]
    r_v = dial_def["right"]
    u_v = dial_def["up"]
    rad = dial_def["radius"]

    pcx = 0.5 * (px0 + px1)
    pcy = 0.5 * (py0 + py1)
    pr = 0.5 * min(px1 - px0, py1 - py0)

    vc = bm.verts.new(c)
    uv_c = _px_to_uv(pcx, pcy)
    ring_v = []
    ring_uv = []
    for k in range(segs):
        a = 2.0 * math.pi * k / float(segs)
        ca, sa = math.cos(a), math.sin(a)
        ring_v.append(bm.verts.new(c + r_v * (rad * ca) + u_v * (rad * sa)))
        ring_uv.append(_px_to_uv(pcx + pr * ca, pcy - pr * sa))

    for k in range(segs):
        nk = (k + 1) % segs
        f = bm.faces.new((vc, ring_v[k], ring_v[nk]))
        f.material_index = 0
        f.loops[0][uv_layer].uv = uv_c
        f.loops[1][uv_layer].uv = ring_uv[k]
        f.loops[2][uv_layer].uv = ring_uv[nk]


def _build_hud_mesh(mats, arch_hud_def, dash_hud_frames, right_mfd_hud):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    # 1. Iconic Center Arched Holo-Display
    _add_hud_arch_screen(bm, uv_layer, arch_hud_def, HUD_RECTS["S_ARCH_MAIN"])
    # 2-3. Left & Right Swept Blue Instrument Bays
    _add_hud_trapezoid_quad(bm, uv_layer, dash_hud_frames["S_LEFT_BAY"], HUD_RECTS["S_LEFT_BAY"])
    _add_hud_trapezoid_quad(bm, uv_layer, dash_hud_frames["S_RIGHT_BAY"], HUD_RECTS["S_RIGHT_BAY"])
    # 4-5. Left & Right Circular Glowing Red-Ring Dials
    _add_hud_disc(bm, uv_layer, dash_hud_frames["S_LEFT_DIAL"], HUD_RECTS["S_LEFT_DIAL"], segs=32)
    _add_hud_disc(bm, uv_layer, dash_hud_frames["S_RIGHT_DIAL"], HUD_RECTS["S_RIGHT_DIAL"], segs=32)
    # 6-7. Lower Left & Right Recessed Blue Sub-Displays
    _add_hud_trapezoid_quad(bm, uv_layer, dash_hud_frames["S_LEFT_SUB"], HUD_RECTS["S_LEFT_SUB"])
    _add_hud_trapezoid_quad(bm, uv_layer, dash_hud_frames["S_RIGHT_SUB"], HUD_RECTS["S_RIGHT_SUB"])
    # 8. Starboard Orange-Bezel Tactical MFD Pod (Ref 1!)
    _add_hud_trapezoid_quad(bm, uv_layer, right_mfd_hud, HUD_RECTS["S_RIGHT_MFD"])

    mesh = bpy.data.meshes.new("Delta7_Console_HUD")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mats["hud"])
    mesh.polygons.foreach_set("use_smooth", [False] * len(mesh.polygons))
    obj = bpy.data.objects.new("Delta7_Console_HUD", mesh)
    bpy.context.collection.objects.link(obj)
    return obj


# ==============================================================================
# 12. STUDIO 6-PANEL EEVEE VERIFICATION RENDER & CONTACT SHEET (2400x900)
# ==============================================================================

def _setup_lighting_and_sky():
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Punchy"
    scene.view_settings.exposure = 0.20

    # Cinematic orbital/high-altitude studio sky gradient (properly mapped across ray Z [-0.4..+0.65])
    world = bpy.data.worlds.new("Delta7_Studio_World")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    w_out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.95

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    mrange = nt.nodes.new("ShaderNodeMapRange")
    mrange.inputs["From Min"].default_value = -0.35
    mrange.inputs["From Max"].default_value = 0.65
    mrange.inputs["To Min"].default_value = 0.0
    mrange.inputs["To Max"].default_value = 1.0

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.04, 0.06, 0.10, 1.0)  # deep dark slate studio nadir
    e1 = ramp.color_ramp.elements.new(0.36)
    e1.color = (0.14, 0.22, 0.36, 1.0)  # crisp atmospheric horizon blue
    e2 = ramp.color_ramp.elements.new(0.62)
    e2.color = (0.08, 0.16, 0.32, 1.0)  # orbital sky mid
    ramp.color_ramp.elements[1].position = 1.0
    ramp.color_ramp.elements[1].color = (0.02, 0.05, 0.14, 1.0)  # deep space zenith

    nt.links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], mrange.inputs["Value"])
    nt.links.new(mrange.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], w_out.inputs["Surface"])

    # Warm key sun glinting off brushed-aluminum arch bevels, crimson wedge & R4-P17 dome!
    sun_d = bpy.data.lights.new("KeySun", type="SUN")
    sun_d.energy = 4.0
    sun_d.color = (1.0, 0.94, 0.85)
    sun_d.angle = math.radians(2.8)
    sun_o = bpy.data.objects.new("KeySun", sun_d)
    sun_o.rotation_euler = (math.radians(46.0), math.radians(-16.0), math.radians(-38.0))
    bpy.context.collection.objects.link(sun_o)

    # Cool blue-white studio rim fill from upper-left (highlights R4 dome & Kuat grey contours)
    fill_d = bpy.data.lights.new("SkyFill", type="AREA")
    fill_d.energy = 42.0
    fill_d.color = (0.76, 0.88, 1.0)
    fill_d.size = 2.4
    fill_o = bpy.data.objects.new("SkyFill", fill_d)
    fill_o.location = (-1.6, 0.75, 1.55)
    fill_o.rotation_euler = (math.radians(52.0), 0.0, math.radians(-58.0))
    bpy.context.collection.objects.link(fill_o)

    # Warm subtle interior cockpit bounce (shows twin amber knee canisters & stick cleanly)
    in_d = bpy.data.lights.new("CockpitFill", type="POINT")
    in_d.energy = 16.0
    in_d.color = (0.94, 0.92, 1.0)
    in_d.shadow_soft_size = 0.26
    in_o = bpy.data.objects.new("CockpitFill", in_d)
    in_o.location = (0.0, 0.28, 0.05)
    bpy.context.collection.objects.link(in_o)

    # Soft cyan instrument bounce light right behind the arched holo display
    holo_d = bpy.data.lights.new("HoloBounce", type="POINT")
    holo_d.energy = 5.5
    holo_d.color = (0.38, 0.78, 1.0)
    holo_d.shadow_soft_size = 0.16
    holo_o = bpy.data.objects.new("HoloBounce", holo_d)
    holo_o.location = (0.0, 0.56, -0.18)
    bpy.context.collection.objects.link(holo_o)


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

    glass_obj = bpy.data.objects.get("Delta7_Canopy_Glass")

    panel_w, panel_h = 800, 450  # 3x2 grid -> crisp 2400x900 PNG
    scene.render.resolution_x = panel_w
    scene.render.resolution_y = panel_h
    scene.render.resolution_percentage = 100

    views = [
        # 1. Exact Godot Flatscreen 66 deg FOV 16:9 Pilot POV!
        ("1. PILOT POV (66 deg FOV 16:9, Clear +-14x[-5..+24], R4-P17 & Arch)",
         (0.0, 0.095, 0.012), (0.0, 5.095, 0.012), 66.0, True, True),
        # 2. Episode II Ref 2 Angle Close-Up: Brushed Arch, Inner Hoop, Dials & Blue Bays (UV Audit)
        ("2. REF 2 CLOSE-UP: Arched Holo, Inner Hoop, Red-Ring Dial & Blue Bays",
         (-0.07, 0.22, -0.09), (0.04, 0.70, -0.21), 48.0, True, False),
        # 3. Ref 3 Hero 3/4 Cutaway: Arch, Knee Canisters, Stick, Side Pods, R4-P17 & Nose!
        ("3. REF 3 HERO 3/4: Arch, Amber Canisters, Stick, Pods & R4-P17 Dome",
         (0.46, -0.34, 0.32), (-0.04, 0.68, -0.26), 48.0, False, False),
        # 4. Port R4-P17 Astromech Dome & Left Throttle Swing-Arm Close-Up
        ("4. R4-P17 ASTROMECH DOME & PORT WING DETAIL (PBR & Greeble Audit)",
         (-0.14, 0.42, 0.14), (-0.60, 1.16, -0.10), 40.0, False, False),
        # 5. Ref 1 Overhead / Rear-Above Plan View (Roundel, R4, Symmetry, Pods, Tub)
        ("5. REF 1 OVERHEAD PLAN: Roundel, R4-P17, Left Pod & Right Orange MFD",
         (0.0, -0.42, 1.38), (0.0, 0.78, -0.26), 54.0, False, False),
        # 6. Side Elevation Profile (Wedge Nose, R4 Dome, Bubble Canopy, Tub & Seat)
        ("6. SIDE ELEVATION: Wedge Profile, Bubble Canopy, Arch Tilt & Seat",
         (-2.55, 0.95, 0.04), (0.0, 0.95, -0.18), 38.0, True, False),
    ]

    rendered_imgs = []
    font_lbl = _load_pil_font(16)
    font_sm = _load_pil_font(13)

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

        dr.rectangle([0, 0, panel_w, 28], fill=(10, 12, 18))
        dr.text((10, 5), title, fill=(242, 246, 252), font=font_lbl)
        rendered_imgs.append(im)

    if glass_obj is not None:
        glass_obj.hide_render = False

    sheet = Image.new("RGB", (panel_w * 3, panel_h * 2), (14, 16, 22))
    for idx, im in enumerate(rendered_imgs):
        col = idx % 3
        row = idx // 3
        sheet.paste(im, (col * panel_w, row * panel_h))
    sheet.save(OUT_STUDIO, format="PNG")
    print(f"[STUDIO] Saved 6-panel verification contact sheet -> {OUT_STUDIO}")


# ==============================================================================
# 13. MAIN BUILD, STRICT AUTOMATED AUDIT & PACKED GLB EXPORT
# ==============================================================================

def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    print("[DELTA-7 v0.23.5] Synthesizing 2K/1K PBR textures & materials...")
    mats = _build_all_materials()

    print("[DELTA-7 v0.23.5] Sculpting film-reference Delta-7 Aethersprite cockpit geometry...")
    arch_obj, arch_hud_def = _build_center_arch_assembly(mats)
    dash_obj, dash_hud_frames = _build_dash_cowling_and_canisters(mats)
    ctrl_obj, right_mfd_hud = _build_flight_controls(mats)
    tub_obj = _build_cockpit_tub_and_seat(mats)
    ext_obj = _build_exterior_wedge_nose(mats)
    r4_obj = _build_r4p17_dome(mats)
    glass_obj = _build_canopy_glass(mats)
    hud_obj = _build_hud_mesh(mats, arch_hud_def, dash_hud_frames, right_mfd_hud)

    export_objs = [
        arch_obj, dash_obj, ctrl_obj, tub_obj, ext_obj, r4_obj, glass_obj, hud_obj
    ]

    # --- Strict Automated Audit: Naming, Tri Count, Combat Window Clearance, HUD Normals ---
    tot_tris = 0
    bb_min = Vector((1e9, 1e9, 1e9))
    bb_max = Vector((-1e9, -1e9, -1e9))
    combat_window_violations = []

    for obj in export_objs:
        nlow = obj.name.lower()
        if obj.name != "Delta7_Canopy_Glass":
            assert not any(k in nlow for k in ("glass", "canopy", "window")), f"Forbidden glass name: {obj.name}"
        if obj.name != "Delta7_Console_HUD":
            assert "hud" not in nlow, f"Forbidden hud name: {obj.name}"
        for mat in obj.data.materials:
            mlow = mat.name.lower()
            if mat.name != "Delta7_Canopy_Glass":
                assert not any(k in mlow for k in ("glass", "canopy", "window")), f"Forbidden glass mat: {mat.name}"
            if mat.name != "Delta7_cockpit-HUD":
                assert "hud" not in mlow, f"Forbidden hud mat: {mat.name}"

        obj.data.calc_loop_triangles()
        tris = len(obj.data.loop_triangles)
        tot_tris += tris

        is_opaque = (obj.name != "Delta7_Canopy_Glass")
        for v in obj.data.vertices:
            wco = obj.matrix_world @ v.co
            bb_min.x = min(bb_min.x, wco.x)
            bb_min.y = min(bb_min.y, wco.y)
            bb_min.z = min(bb_min.z, wco.z)
            bb_max.x = max(bb_max.x, wco.x)
            bb_max.y = max(bb_max.y, wco.y)
            bb_max.z = max(bb_max.z, wco.z)

            if is_opaque and wco.y > PILOT_EYE.y + 0.08:
                dx = wco.x - PILOT_EYE.x
                dy = wco.y - PILOT_EYE.y
                dz = wco.z - PILOT_EYE.z
                h_deg = math.degrees(math.atan2(dx, dy))
                v_deg = math.degrees(math.atan2(dz, dy))
                if abs(h_deg) <= 14.0 and (-5.0 <= v_deg <= 24.0):
                    combat_window_violations.append((obj.name, round(h_deg, 2), round(v_deg, 2), tuple(round(c, 3) for c in wco)))

        print(f"  Mesh {obj.name:26s}: {tris:6d} tris | mats={[m.name for m in obj.data.materials]}")

    # Verify HUD UV bounds & normals strictly facing pilot (normal.y < 0)
    hud_uv = hud_obj.data.uv_layers.active.data
    u_vals = [d.uv.x for d in hud_uv]
    v_vals = [d.uv.y for d in hud_uv]
    neg_y_faces = sum(1 for p in hud_obj.data.polygons if p.normal.y < 0.0)
    max_ny = max(p.normal.y for p in hud_obj.data.polygons)

    print(f"[AUDIT] Total Triangles: {tot_tris}")
    print(f"[AUDIT] BBox Blender (X,Y,Z): min=({bb_min.x:.3f}, {bb_min.y:.3f}, {bb_min.z:.3f}) "
          f"max=({bb_max.x:.3f}, {bb_max.y:.3f}, {bb_max.z:.3f})")
    print(f"[AUDIT] HUD UVs: u=[{min(u_vals):.4f}..{max(u_vals):.4f}], v=[{min(v_vals):.4f}..{max(v_vals):.4f}], "
          f"faces_toward_pilot={neg_y_faces}/{len(hud_obj.data.polygons)}, max_ny={max_ny:.4f}")
    print(f"[AUDIT] Combat Window (+-14H x [-5..+24V]) Opaque Violations: {len(combat_window_violations)}")
    if combat_window_violations:
        for vv in combat_window_violations[:10]:
            print("   VIOLATION:", vv)
    assert len(combat_window_violations) == 0, f"Combat window blocked by {len(combat_window_violations)} opaque verts!"
    assert neg_y_faces == len(hud_obj.data.polygons), "Not all HUD polygons face the pilot (normal.y < 0)!"

    # Select ONLY cockpit geometry for clean GLB export (before studio camera/lights)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in export_objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = arch_obj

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

    # Print HUD_RECTS summary for easy copy into Godot
    print("[HUD_RECTS] Exact 512x512 pixel rects (x0, y0, x1, y1):")
    for k, r in HUD_RECTS.items():
        print(f"  {k:14s}: {r}")

    # Render 6-panel studio verification contact sheet
    _render_studio_contact_sheet()


if __name__ == "__main__":
    main()
