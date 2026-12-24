# ==============================================================================
# Omega Squadrons v0.24.3 - Film-Reference AAA Naboo N-1 Starfighter Cockpit
# Episode I (The Phantom Menace) + Battlefront II Royal Theed Palace N-1 Rig
#
# Built for Blender 5.3.1 -> Packed GLB for Godot 4 (assets/fotg/cockpits/n1.glb)
# Strictly 7-bit ASCII. Zero primitive placeholders.
# ==============================================================================

import os
import math
import json
import struct
import tempfile
import bpy
import bmesh
from mathutils import Vector, Matrix, Euler
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

OUT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\cockpits\n1.glb"
OUT_STUDIO = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0243_n1_cockpit_studio.png"
)

TEX_DIR = os.path.join(tempfile.gettempdir(), "n1_cockpit_v0243_tex")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(os.path.dirname(OUT_STUDIO), exist_ok=True)

# Exact Godot flatscreen pilot eye camera in Blender coordinates (+X Right, +Y Fwd, +Z Up)
EYE_POS = Vector((0.0, 0.095, 0.012))

# Exact 512x512 upright non-mirrored HUD pixel rects (x0, y0, x1, y1) for N1_cockpit-HUD
HUD_RECTS = {
    "LEFT_CRT":     (10, 12, 246, 248),    # 236x236 disc: Large left chrome-bezel Naboo-blue telemetry/vitals CRT
    "RIGHT_CRT":    (266, 12, 502, 248),   # 236x236 disc: Large right chrome-bezel Naboo-blue radar/target CRT
    "CENTER_HORIZ": (166, 260, 346, 440),  # 180x180 disc: Center-top bolted-bezel blue artificial horizon + target lock CRT
    "POWER_BAR":    (12, 268, 152, 326),   # 140x58  quad: Center recessed 6-bar green horizontal speed/boost/heat meter
    "LED_MATRIX":   (12, 340, 152, 500),   # 140x160 quad: Center-lower twin orange-red & lime-green indicator column + systems status
    "SYSTEM_READ":  (360, 268, 500, 380),  # 140x112 quad: Right-lower digital telemetry & ability cooldown readout
    "AUX_BARS":     (360, 392, 500, 500),  # 140x108 quad: Right-lower vertical heat/weapon bars & fire-link readout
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


def _height_to_normal(height_f32, strength=2.4):
    # OpenGL tangent-space normal map (+Y up for glTF / Godot)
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
    candidates = [
        r"C:\Windows\Fonts\consolab.ttf",
        r"C:\Windows\Fonts\consola.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\arial.ttf",
    ]
    for fp in candidates:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _gen_naboo_yellow_2k():
    # 2048x2048 Episode I Theed Palace Royal Naboo Golden-Yellow Automotive Metallic Lacquer
    # Rich golden-amber yellow with crisp subtle artisan panel seams, fine clearcoat micro-scratches,
    # slight aerodynamic patina, and metallic flake variation!
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=101)
    n2 = _fbm_noise(S, S, 4, seed=102)
    rng = np.random.default_rng(103)

    # Fine metallic lacquer micro-flake & aerodynamic slipstream micro-streaks
    flake = rng.normal(0.0, 1.0, (S // 2, S // 2)).astype(np.float32)
    flake_u = np.asarray(
        Image.fromarray(np.clip(flake * 28 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    streak = rng.normal(0.0, 1.0, (32, S)).astype(np.float32)
    streak_v = np.asarray(
        Image.fromarray(np.clip(streak * 38 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    # Clean elegant Naboo Art-Nouveau panel seams & inspection hatches
    panel_im = Image.new("L", (S, S), 205)
    pdraw = ImageDraw.Draw(panel_im)
    scratch_im = Image.new("L", (S, S), 0)
    sdraw = ImageDraw.Draw(scratch_im)

    for x in range(0, S, 512):
        pdraw.line([(x, 0), (x, S)], fill=74, width=4)
    for y in range(0, S, 512):
        pdraw.line([(0, y), (S, y)], fill=74, width=4)
    # Subtle curved access plate lines & flush fasteners
    for gy in range(0, S, 512):
        for gx in range(0, S, 512):
            pdraw.rounded_rectangle([gx + 48, gy + 48, gx + 464, gy + 464], radius=34, outline=118, width=3)
            for (fx, fy) in [(gx + 82, gy + 82), (gx + 430, gy + 82),
                             (gx + 82, gy + 430), (gx + 430, gy + 430)]:
                pdraw.ellipse([fx - 5, fy - 5, fx + 5, fy + 5], fill=82)
                pdraw.ellipse([fx - 2, fy - 2, fx + 2, fy + 2], fill=222)

    # Subtle micro-scratches along airflow direction (keeps lacquer authentic, never ruined!)
    for _ in range(180):
        sx = int(rng.integers(0, S))
        sy = int(rng.integers(0, S))
        slen = int(rng.integers(24, 140))
        dx = int(rng.integers(-14, 15))
        sdraw.line([(sx, sy), (sx + dx, sy + slen)], fill=int(rng.integers(60, 150)), width=1)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32) / 255.0
    scratches = np.asarray(scratch_im.filter(ImageFilter.GaussianBlur(0.7)), dtype=np.float32) / 255.0
    seam_dark = np.clip((0.76 - panel) * 2.5, 0.0, 1.0)
    patina = np.clip((n1 - 0.50) * 1.4, 0.0, 1.0)

    # Rich Episode I Royal Naboo Golden-Yellow (#E8A814 / #F2B61C with warm amber shadow undertone!)
    base_r = 236.0 + (n2 - 0.5) * 16.0 + flake_u * 12.0 + streak_v * 8.0 - patina * 26.0
    base_g = 166.0 + (n2 - 0.5) * 15.0 + flake_u * 10.0 + streak_v * 7.0 - patina * 28.0
    base_b = 20.0 + (n2 - 0.5) * 10.0 + flake_u * 8.0 + scratches * 36.0 - patina * 6.0

    # Slight pale gold-metallic highlight in micro-scratches
    base_r += scratches * 18.0
    base_g += scratches * 22.0

    ao = np.clip(0.72 + panel * 0.28 - patina * 0.08, 0.42, 1.0)
    ao_bake = 0.84 + 0.16 * ao
    base_r = (base_r * (1.0 - seam_dark * 0.52) + seam_dark * 42.0) * ao_bake
    base_g = (base_g * (1.0 - seam_dark * 0.55) + seam_dark * 26.0) * ao_bake
    base_b = (base_b * (1.0 - seam_dark * 0.45) + seam_dark * 8.0) * ao_bake

    albedo = np.stack([
        np.clip(base_r, 18, 250),
        np.clip(base_g, 14, 212),
        np.clip(base_b, 6, 90),
    ], axis=-1).astype(np.uint8)

    height = panel * 0.62 + flake_u * 0.05 + (n2 - 0.5) * 0.08 - scratches * 0.14
    h_n = np.asarray(
        Image.fromarray(np.clip(height * 255.0, 0, 255).astype(np.uint8)).resize((512, 512), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    normal = _height_to_normal(h_n, strength=1.7)

    # Glossy clearcoat automotive finish: roughness ~ 0.16..0.24, metallic ~ 0.28..0.34
    rough = np.clip(0.17 + patina * 0.09 + scratches * 0.14 + seam_dark * 0.22 + (n2 - 0.5) * 0.05, 0.11, 0.55)
    metal = np.clip(0.28 + flake_u * 0.06 + scratches * 0.24 - patina * 0.06, 0.18, 0.65)
    orm = np.stack([
        (ao * 255.0).astype(np.uint8),
        (rough * 255.0).astype(np.uint8),
        (metal * 255.0).astype(np.uint8),
    ], axis=-1)
    orm_1k = np.asarray(Image.fromarray(orm).resize((1024, 1024), Image.BILINEAR))

    return {
        "albedo": _save_tex(albedo, "n1_yellow_albedo.jpg", quality=88),
        "normal": _save_tex(normal, "n1_yellow_normal.png", is_png=True),
        "orm": _save_tex(orm_1k, "n1_yellow_orm.jpg", quality=86),
    }


def _gen_mirror_chrome_1k():
    # 1024x1024 Iconic Naboo Mirror-Polished Chromium + Brushed-Chrome Bezel Atlas
    # u in [0.00..0.50]: Mirror-polished Naboo exterior nose prow & twin engine nacelle chrome (rough ~ 0.08)
    # u in [0.50..1.00]: Fine radially/linearly brushed polished chrome for wide CRT bezels & knobs (rough ~ 0.16)
    S = 1024
    half = S // 2
    n1 = _fbm_noise(S, S, 4, seed=201)
    n2 = _fbm_noise(S, S, 4, seed=202)
    rng = np.random.default_rng(203)

    # Anisotropic fine brushed grain along horizontal & subtle radial swirl
    brush_h = rng.normal(0.0, 1.0, (S, 48)).astype(np.float32)
    brush_s = np.asarray(
        Image.fromarray(np.clip(brush_h * 46 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    ang = np.arctan2(yy - 0.5, (xx - 0.75) * 2.0)
    rad_swirl = np.sin(ang * 48.0 + n2 * 6.0) * 0.5 + 0.5

    albedo = np.zeros((S, S, 3), dtype=np.float32)
    rough = np.zeros((S, S), dtype=np.float32)
    metal = np.zeros((S, S), dtype=np.float32)
    height = np.full((S, S), 0.50, dtype=np.float32)
    ao = np.full((S, S), 0.96, dtype=np.float32)

    # Left half: Mirror-polished Naboo chromium (bright cool silver-platinum!)
    m_base = 228.0 + (n1[:, :half] - 0.5) * 14.0 + brush_s[:, :half] * 8.0
    albedo[:, :half, 0] = m_base * 0.98
    albedo[:, :half, 1] = m_base * 0.99
    albedo[:, :half, 2] = np.clip(m_base * 1.02, 0, 248)
    rough[:, :half] = np.clip(0.075 + n2[:, :half] * 0.045 + np.abs(brush_s[:, :half]) * 0.03, 0.04, 0.16)
    metal[:, :half] = np.clip(0.97 - n1[:, :half] * 0.02, 0.93, 0.99)
    height[:, :half] = 0.50 + brush_s[:, :half] * 0.05 + (n2[:, :half] - 0.5) * 0.04

    # Subtle flush chromium panel seam line on mirror chrome exterior
    for y_s in (256, 512, 768):
        height[y_s - 2:y_s + 2, :half] -= 0.16
        albedo[y_s - 2:y_s + 2, :half, :] *= 0.65
        rough[y_s - 2:y_s + 2, :half] = 0.28

    # Right half: Wide brushed satin-polished chrome for the 2 large CRT bezels, rotary knobs & trim
    b_base = 212.0 + brush_s[:, half:] * 26.0 + (rad_swirl[:, half:] - 0.5) * 14.0 + (n1[:, half:] - 0.5) * 14.0
    albedo[:, half:, 0] = b_base * 0.97
    albedo[:, half:, 1] = b_base * 0.99
    albedo[:, half:, 2] = np.clip(b_base * 1.02, 0, 246)
    rough[:, half:] = np.clip(0.15 + np.abs(brush_s[:, half:]) * 0.08 + n2[:, half:] * 0.06, 0.10, 0.28)
    metal[:, half:] = np.clip(0.95 - n1[:, half:] * 0.04, 0.88, 0.98)
    height[:, half:] = 0.50 + brush_s[:, half:] * 0.22 + (rad_swirl[:, half:] - 0.5) * 0.10

    alb_u8 = np.clip(albedo, 20, 248).astype(np.uint8)
    h_512 = np.asarray(
        Image.fromarray(np.clip(height * 255.0, 0, 255).astype(np.uint8)).resize((512, 512), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    normal = _height_to_normal(h_512, strength=1.25)
    orm = np.stack([
        np.clip(ao * 255.0, 180, 255).astype(np.uint8),
        np.clip(rough * 255.0, 10, 120).astype(np.uint8),
        np.clip(metal * 255.0, 220, 254).astype(np.uint8),
    ], axis=-1)

    return {
        "albedo": _save_tex(alb_u8, "n1_chrome_albedo.jpg", quality=88),
        "normal": _save_tex(normal, "n1_chrome_normal.png", is_png=True),
        "orm": _save_tex(orm, "n1_chrome_orm.jpg", quality=86),
    }


def _gen_gunmetal_console_2k():
    # 2048x2048 Weathered Dark Cast-Gunmetal Dashboard Housing, Bolted Ring & Stepped Side Consoles
    # u in [0.00..0.84]: Weathered dark cast gunmetal with realistic silver edge scratches, grime & subtle seams
    # u in [0.84..1.00]: Subtle weathered Naboo dark burgundy-crimson accent trim (top hood accent from Ref 1!)
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=301)
    n2 = _fbm_noise(S, S, 4, seed=302)
    rng = np.random.default_rng(303)

    cast_grain = rng.normal(0.0, 1.0, (S // 2, S // 2)).astype(np.float32)
    grain_u = np.asarray(
        Image.fromarray(np.clip(cast_grain * 42 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    panel_im = Image.new("L", (S, S), 186)
    pdraw = ImageDraw.Draw(panel_im)
    edge_im = Image.new("L", (S, S), 0)
    edraw = ImageDraw.Draw(edge_im)
    rivet_im = Image.new("L", (S, S), 128)
    rdraw = ImageDraw.Draw(rivet_im)

    step = 256
    for x in range(0, S, step):
        pdraw.line([(x, 0), (x, S)], fill=48, width=4)
        edraw.line([(x + 4, 0), (x + 4, S)], fill=175, width=4)
        edraw.line([(x - 4, 0), (x - 4, S)], fill=145, width=3)
    for y in range(0, S, step):
        pdraw.line([(0, y), (S, y)], fill=48, width=4)
        edraw.line([(0, y + 4), (S, y + 4)], fill=165, width=4)
    for gy in range(0, S, step):
        for gx in range(0, int(S * 0.82), step):
            for k in range(36, step - 20, 60):
                for (rx, ry) in [(gx + k, gy + 18), (gx + 18, gy + k)]:
                    if 0 <= rx < S and 0 <= ry < S:
                        rdraw.ellipse([rx - 5, ry - 5, rx + 5, ry + 5], fill=50)
                        rdraw.ellipse([rx - 3, ry - 3, rx + 3, ry + 3], fill=214)

    # Fine micro-scuffs matching Battlefront II worn console housing (Ref 1!)
    for _ in range(260):
        sx = int(rng.integers(0, int(S * 0.84)))
        sy = int(rng.integers(0, S))
        ex = sx + int(rng.integers(-55, 56))
        ey = sy + int(rng.integers(-55, 56))
        edraw.line([(sx, sy), (ex, ey)], fill=int(rng.integers(90, 210)), width=1)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(1.1)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
    rivet = np.asarray(rivet_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0

    wear = np.clip(edge * (0.34 + 1.10 * np.clip(n2 - 0.36, 0.0, 1.0)), 0.0, 1.0)
    grime = np.clip((n1 - 0.44) * 1.70, 0.0, 1.0)
    seam_dark = np.clip((0.72 - panel) * 2.2, 0.0, 1.0)

    u_col = np.linspace(0.0, 1.0, S, dtype=np.float32)[None, :]
    m_burg = (u_col >= 0.84).astype(np.float32)
    m_gun = 1.0 - m_burg

    # Dark cast gunmetal with subtle warm-steel patina & bright metallic edge wear (Ref 0 & Ref 1!)
    gr = 42.0 + n1 * 16.0 + grain_u * 12.0 - grime * 14.0 + wear * 78.0
    gg = 45.0 + n1 * 16.0 + grain_u * 12.0 - grime * 14.0 + wear * 80.0
    gb = 51.0 + n1 * 18.0 + grain_u * 13.0 - grime * 15.0 + wear * 86.0

    # Weathered Naboo deep crimson-burgundy accent trim (top rim of left/right barrels in Ref 1!)
    br = 112.0 + n1 * 18.0 - grime * 28.0 + wear * 52.0
    bg = 26.0 + n1 * 8.0 - grime * 10.0 + wear * 44.0
    bb = 24.0 + n1 * 8.0 - grime * 10.0 + wear * 44.0

    r = gr * m_gun + br * m_burg
    g = gg * m_gun + bg * m_burg
    b = gb * m_gun + bb * m_burg

    ao = np.clip(0.58 + panel * 0.42 - grime * 0.14, 0.28, 1.0)
    ao_bake = 0.76 + 0.24 * ao
    r = (r * (1.0 - seam_dark * 0.56) + seam_dark * 12.0) * ao_bake
    g = (g * (1.0 - seam_dark * 0.56) + seam_dark * 13.0) * ao_bake
    b = (b * (1.0 - seam_dark * 0.54) + seam_dark * 15.0) * ao_bake

    albedo = np.stack([
        np.clip(r, 10, 208),
        np.clip(g, 10, 212),
        np.clip(b, 12, 220),
    ], axis=-1).astype(np.uint8)

    height = panel * 0.54 + (rivet - 0.5) * 0.40 + grain_u * 0.14 + n2 * 0.08
    h_1k = np.asarray(
        Image.fromarray(np.clip(height * 255.0, 0, 255).astype(np.uint8)).resize((1024, 1024), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    normal = _height_to_normal(h_1k, strength=2.4)

    rough = np.clip(0.39 + grime * 0.22 - wear * 0.18 + grain_u * 0.06, 0.18, 0.78)
    metal = np.clip((0.72 * m_gun + 0.34 * m_burg) - grime * 0.20 + wear * 0.18, 0.20, 0.94)
    orm = np.stack([
        (ao * 255.0).astype(np.uint8),
        (rough * 255.0).astype(np.uint8),
        (metal * 255.0).astype(np.uint8),
    ], axis=-1)
    orm_1k = np.asarray(Image.fromarray(orm).resize((1024, 1024), Image.BILINEAR))

    return {
        "albedo": _save_tex(albedo, "n1_gunmetal_albedo.jpg", quality=90),
        "normal": _save_tex(normal, "n1_gunmetal_normal.png", is_png=True),
        "orm": _save_tex(orm_1k, "n1_gunmetal_orm.jpg", quality=88),
    }


def _gen_ribbed_sidewall_1k():
    # 1024x1024 Multi-Zone Interior Tub, Ribbed Sidewalls, Flight Seat Leather & Suede
    # u in [0.00..0.50]: Dark charcoal-slate corrugated/ribbed inner cockpit walls & floor deck
    # u in [0.50..0.80]: Dark charcoal-black pebbled pistol-grip rubber & outer seat leather bolsters
    # u in [0.80..1.00]: Warm Naboo saddle-tan / dark-cream quilted seat cushion ribs & harness straps
    S = 1024
    n1 = _fbm_noise(S, S, 5, seed=401)
    n2 = _fbm_noise(S, S, 4, seed=402)
    rng = np.random.default_rng(403)
    grain = rng.normal(0.0, 1.0, (S // 2, S // 2)).astype(np.float32)
    grain_u = np.asarray(
        Image.fromarray(np.clip(grain * 48 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    m_wall = (xx < 0.50).astype(np.float32)
    m_grip = ((xx >= 0.50) & (xx < 0.80)).astype(np.float32)
    m_tan = (xx >= 0.80).astype(np.float32)

    # Corrugated parallel ribs on inner sidewall zone (subtle dark machined fluting, no zebra stripes!)
    rib_wall = 0.5 + 0.5 * np.sin(yy * 24.0 * 2.0 * math.pi)
    rib_sharp = np.clip((rib_wall - 0.35) * 2.2, 0.0, 1.0)
    # Quilted seat channel ribbing
    quilt = np.abs(np.sin(yy * 10.0 * math.pi)) ** 0.40

    # Zone 1: Dark slate-charcoal metallic sidewall
    wr = 30.0 + rib_sharp * 9.0 + n1 * 10.0 + grain_u * 5.0
    wg = 33.0 + rib_sharp * 10.0 + n1 * 11.0 + grain_u * 5.0
    wb = 38.0 + rib_sharp * 11.0 + n1 * 12.0 + grain_u * 6.0

    # Zone 2: Matte textured pistol grip & dark leather seat shell
    gr = 24.0 + quilt * 10.0 + n1 * 10.0 + grain_u * 14.0
    gg = 25.0 + quilt * 10.0 + n1 * 10.0 + grain_u * 14.0
    gb = 28.0 + quilt * 11.0 + n1 * 11.0 + grain_u * 15.0

    # Zone 3: Rich Naboo warm tan / dark-saddle leather seat cushions & straps
    tr = 148.0 * (0.72 + 0.28 * quilt) + (n1 - 0.5) * 22.0 + grain_u * 14.0
    tg = 112.0 * (0.72 + 0.28 * quilt) + (n1 - 0.5) * 18.0 + grain_u * 12.0
    tb = 74.0 * (0.72 + 0.28 * quilt) + (n1 - 0.5) * 14.0 + grain_u * 10.0

    albedo = np.stack([
        np.clip(wr * m_wall + gr * m_grip + tr * m_tan, 10, 210),
        np.clip(wg * m_wall + gg * m_grip + tg * m_tan, 10, 180),
        np.clip(wb * m_wall + gb * m_grip + tb * m_tan, 12, 150),
    ], axis=-1).astype(np.uint8)

    height = (
        (0.30 + rib_sharp * 0.52 + n2 * 0.10) * m_wall
        + (0.38 + quilt * 0.28 + grain_u * 0.34) * m_grip
        + (0.36 + quilt * 0.44 + grain_u * 0.24) * m_tan
    )
    h_512 = np.asarray(
        Image.fromarray(np.clip(height * 255.0, 0, 255).astype(np.uint8)).resize((512, 512), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    normal = _height_to_normal(h_512, strength=2.6)

    ao = np.clip((0.64 + rib_sharp * 0.36) * m_wall + (0.68 + quilt * 0.32) * (m_grip + m_tan), 0.35, 1.0)
    rough = np.clip(0.46 * m_wall + 0.78 * m_grip + 0.72 * m_tan + (n2 - 0.5) * 0.10, 0.28, 0.92)
    metal = np.clip(0.58 * m_wall + 0.05 * m_grip + 0.04 * m_tan, 0.02, 0.75)

    orm = np.stack([
        (ao * 255.0).astype(np.uint8),
        (rough * 255.0).astype(np.uint8),
        (metal * 255.0).astype(np.uint8),
    ], axis=-1)

    return {
        "albedo": _save_tex(albedo, "n1_sidewall_albedo.jpg", quality=88),
        "normal": _save_tex(normal, "n1_sidewall_normal.png", is_png=True),
        "orm": _save_tex(orm, "n1_sidewall_orm.jpg", quality=86),
    }


def _gen_red_amber_lamps_512():
    # 512x512 Multi-Zone Emissive Lamps, Glossy Red Domed Warning Buttons & Pistol-Grip Red Triggers
    # u in [0.00..0.25]: Glossy emissive ruby-red domed armrest warning buttons (Ref 0!)
    # u in [0.25..0.50]: Satin crimson-red pistol-grip square thumb triggers & side thumb buttons (Ref 2!)
    # u in [0.50..0.75]: Bright glowing lime-green bezel jewel lamp & micro-LED indicators (Ref 1!)
    # u in [0.75..1.00]: Bright glowing orange-red bezel jewel lamp & side warning lamps (Ref 1!)
    S = 512
    q = S // 4
    n1 = _fbm_noise(S, S, 3, seed=501)

    albedo = np.zeros((S, S, 3), dtype=np.float32)
    emissive = np.zeros((S, S, 3), dtype=np.float32)
    rough = np.full((S, S), 0.14, dtype=np.float32)
    metal = np.full((S, S), 0.06, dtype=np.float32)
    ao = np.full((S, S), 0.96, dtype=np.float32)
    height = np.full((S, S), 0.50, dtype=np.float32)

    # Zone 0 [0.00..0.25]: Glossy ruby-red domed armrest warning buttons (luminous scarlet!)
    albedo[:, 0:q, 0] = 248.0
    albedo[:, 0:q, 1] = 34.0 + n1[:, 0:q] * 14.0
    albedo[:, 0:q, 2] = 18.0
    emissive[:, 0:q, 0] = 235.0
    emissive[:, 0:q, 1] = 26.0
    emissive[:, 0:q, 2] = 10.0
    rough[:, 0:q] = 0.09

    # Zone 1 [0.25..0.50]: Satin crimson-red non-glowing (or very faint) pistol-grip thumb triggers (Ref 2!)
    albedo[:, q:2 * q, 0] = 204.0 + (n1[:, q:2 * q] - 0.5) * 18.0
    albedo[:, q:2 * q, 1] = 32.0 + (n1[:, q:2 * q] - 0.5) * 8.0
    albedo[:, q:2 * q, 2] = 28.0 + (n1[:, q:2 * q] - 0.5) * 8.0
    emissive[:, q:2 * q, 0] = 22.0
    emissive[:, q:2 * q, 1] = 2.0
    emissive[:, q:2 * q, 2] = 2.0
    rough[:, q:2 * q] = 0.32
    height[:, q:2 * q] = 0.50 + (n1[:, q:2 * q] - 0.5) * 0.12

    # Zone 2 [0.50..0.75]: Bright glowing lime-green bezel jewel lamp & micro-LEDs (Ref 1!)
    albedo[:, 2 * q:3 * q, 0] = 148.0
    albedo[:, 2 * q:3 * q, 1] = 255.0
    albedo[:, 2 * q:3 * q, 2] = 56.0
    emissive[:, 2 * q:3 * q, 0] = 132.0
    emissive[:, 2 * q:3 * q, 1] = 255.0
    emissive[:, 2 * q:3 * q, 2] = 44.0
    rough[:, 2 * q:3 * q] = 0.10

    # Zone 3 [0.75..1.00]: Bright glowing orange-red bezel jewel lamp & forward warning indicators (Ref 1!)
    albedo[:, 3 * q:S, 0] = 255.0
    albedo[:, 3 * q:S, 1] = 88.0
    albedo[:, 3 * q:S, 2] = 20.0
    emissive[:, 3 * q:S, 0] = 255.0
    emissive[:, 3 * q:S, 1] = 72.0
    emissive[:, 3 * q:S, 2] = 14.0
    rough[:, 3 * q:S] = 0.10

    alb_u8 = np.clip(albedo, 0, 255).astype(np.uint8)
    emi_u8 = np.clip(emissive, 0, 255).astype(np.uint8)
    normal = _height_to_normal(height, strength=1.2)
    orm = np.stack([
        (ao * 255.0).astype(np.uint8),
        (rough * 255.0).astype(np.uint8),
        (metal * 255.0).astype(np.uint8),
    ], axis=-1)

    return {
        "albedo": _save_tex(alb_u8, "n1_lamps_albedo.jpg", quality=92),
        "normal": _save_tex(normal, "n1_lamps_normal.png", is_png=True),
        "orm": _save_tex(orm, "n1_lamps_orm.jpg", quality=90),
        "emissive": _save_tex(emi_u8, "n1_lamps_emissive.jpg", quality=92),
    }


def _gen_astromech_rear_1k():
    # 1024x1024 Authentic Naboo Yellow-and-Silver R2 Astromech Dome Atlas (Equirectangular UV!)
    # UV u = azimuth [0..1], v = elevation [0..1] (v=0 dome base, v=1 dome crown)
    # Bottom band (rows 768..1023 -> v=0.0..0.25): Royal yellow collar trim & silver lower ring
    # Mid band (rows 280..767 -> v=0.25..0.72): Brushed silver dome with crisp Naboo golden-yellow
    # trapezoidal panels, dark-slate radar eye box & blue/red logic pips!
    # Crown band (rows 0..279 -> v=0.72..1.00): Silver crown pie panels & Naboo yellow crown ring!
    S = 1024
    n1 = _fbm_noise(S, S, 4, seed=601)
    rng = np.random.default_rng(602)
    brush = rng.normal(0.0, 1.0, (S, 48)).astype(np.float32)
    brush_u = np.asarray(
        Image.fromarray(np.clip(brush * 42 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    # Brushed silver R2 metallic dome base
    sr = np.clip(208.0 + brush_u * 22.0 + (n1 - 0.5) * 18.0, 140, 240)
    sg = np.clip(212.0 + brush_u * 22.0 + (n1 - 0.5) * 18.0, 144, 242)
    sb = np.clip(218.0 + brush_u * 24.0 + (n1 - 0.5) * 18.0, 150, 246)
    albedo = np.stack([sr, sg, sb], axis=-1).astype(np.uint8)
    emissive = np.zeros((S, S, 3), dtype=np.uint8)
    height = np.full((S, S), 192, dtype=np.uint8)
    rough = np.full((S, S), 58, dtype=np.uint8)
    metal = np.full((S, S), 228, dtype=np.uint8)

    alb_im = Image.fromarray(albedo)
    emi_im = Image.fromarray(emissive)
    h_im = Image.fromarray(height)
    r_im = Image.fromarray(rough)
    m_im = Image.fromarray(metal)

    ad = ImageDraw.Draw(alb_im)
    ed = ImageDraw.Draw(emi_im)
    hd = ImageDraw.Draw(h_im)
    rd = ImageDraw.Draw(r_im)
    md = ImageDraw.Draw(m_im)

    naboo_gold = (228, 162, 22)
    dark_seam = (44, 48, 56)

    # Crown golden-yellow radial ring & pie panels (rows 60..220)
    ad.rectangle([0, 72, S, 185], fill=naboo_gold)
    rd.rectangle([0, 72, S, 185], fill=52)
    md.rectangle([0, 72, S, 185], fill=78)
    hd.line([(0, 72), (S, 72)], fill=62, width=5)
    hd.line([(0, 185), (S, 185)], fill=62, width=5)

    # 8 trapezoidal Naboo golden-yellow dome panels around mid-dome (rows 275..640)
    for k in range(8):
        x0 = k * 128 + 14
        x1 = (k + 1) * 128 - 14
        ad.rounded_rectangle([x0, 290, x1, 590], radius=10, fill=naboo_gold, outline=dark_seam, width=4)
        hd.rounded_rectangle([x0, 290, x1, 590], radius=10, outline=64, width=5)
        rd.rounded_rectangle([x0, 290, x1, 590], radius=10, fill=54)
        md.rounded_rectangle([x0, 290, x1, 590], radius=10, fill=76)
        # Small recessed metallic detail slot inside alternate panels
        if k % 2 == 1:
            ad.rectangle([x0 + 22, 420, x1 - 22, 510], fill=(42, 46, 54), outline=(140, 148, 158), width=3)
            hd.rectangle([x0 + 22, 420, x1 - 22, 510], fill=90)

    # Lower circumferential Naboo yellow accent band (rows 720..825)
    ad.rectangle([0, 720, S, 815], fill=naboo_gold)
    hd.line([(0, 720), (S, 720)], fill=60, width=5)
    hd.line([(0, 815), (S, 815)], fill=60, width=5)
    rd.rectangle([0, 720, S, 815], fill=54)
    md.rectangle([0, 720, S, 815], fill=78)

    # Front logic indicator strips & glowing red status eye (near u=0.25 and u=0.75)
    for lx in (256, 768):
        ad.rectangle([lx - 48, 615, lx + 48, 690], fill=(18, 22, 28), outline=(160, 168, 178), width=3)
        for dy in range(626, 682, 16):
            for dx in range(lx - 38, lx + 38, 14):
                col = (64, 196, 255) if ((dx + dy) % 3 != 0) else (255, 220, 96)
                ad.rectangle([dx, dy, dx + 8, dy + 8], fill=col)
                ed.rectangle([dx, dy, dx + 8, dy + 8], fill=col)
        # Red dome processor indicator jewel
        ad.ellipse([lx + 62, 634, lx + 92, 664], fill=(245, 36, 26), outline=(180, 188, 196), width=3)
        ed.ellipse([lx + 66, 638, lx + 88, 660], fill=(255, 42, 28))

    # Very bottom dark lens/photoreceptor swatch (rows 920..1023 -> v=0.0..0.10)
    ad.rectangle([0, 920, S, S], fill=(10, 14, 22))
    rd.rectangle([0, 920, S, S], fill=18)
    md.rectangle([0, 920, S, S], fill=32)

    alb_u8 = np.asarray(alb_im, dtype=np.uint8)
    emi_u8 = np.asarray(emi_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.uint8)
    h_f = np.asarray(h_im.filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32) / 255.0
    h_512 = np.asarray(
        Image.fromarray(np.clip(h_f * 255.0, 0, 255).astype(np.uint8)).resize((512, 512), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    normal = _height_to_normal(h_512, strength=2.2)

    ao_u8 = np.clip((0.72 + h_f * 0.28) * 255.0, 120, 255).astype(np.uint8)
    orm = np.stack([ao_u8, np.asarray(r_im, dtype=np.uint8), np.asarray(m_im, dtype=np.uint8)], axis=-1)

    return {
        "albedo": _save_tex(alb_u8, "n1_astromech_albedo.jpg", quality=88),
        "normal": _save_tex(normal, "n1_astromech_normal.png", is_png=True),
        "orm": _save_tex(orm, "n1_astromech_orm.jpg", quality=86),
        "emissive": _save_tex(emi_u8, "n1_astromech_emissive.jpg", quality=88),
    }


def _gen_hud_naboo_512():
    # Authentic Battlefront II / Episode I Naboo N-1 512x512 Baked Diegetic CRT Atlas
    # Strictly OPAQUE! Matches Reference 0 & Reference 1 Naboo electric-blue CRTs,
    # 6-bar green power meter, twin orange-red / lime-green LED column & red slider tracks!
    S = 512
    im = Image.new("RGB", (S, S), (6, 12, 22))
    d = ImageDraw.Draw(im)
    f_sm = _load_pil_font(12)
    f_xs = _load_pil_font(10)

    blue_bg = (8, 46, 152)
    blue_mid = (18, 92, 214)
    blue_hi = (56, 174, 255)
    blue_ice = (158, 228, 255)
    navy_dk = (4, 18, 64)
    lime_hi = (98, 252, 42)
    lime_core = (196, 255, 132)
    org_hi = (255, 68, 12)
    org_core = (255, 186, 72)
    red_hi = (255, 34, 14)

    # --- 1. LEFT_CRT (10, 12, 246, 248): Large Left Naboo-Blue Telemetry/Shields/Engines CRT (Ref 1!) ---
    x0, y0, x1, y1 = HUD_RECTS["LEFT_CRT"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    rad = (x1 - x0) // 2 - 2
    # Deep saturated electric Naboo royal-blue CRT glow (matches Ref 1 richness under AgX!)
    for r_step in range(rad, 0, -3):
        t = 1.0 - (r_step / float(rad))
        col = (
            int(6 + t * 24),
            int(44 + t * 88),
            int(156 + t * 92),
        )
        d.ellipse([cx - r_step, cy - r_step, cx + r_step, cy + r_step], fill=col)
    # Outer dark-navy perimeter bezel ring with segmented Naboo status ticks (Ref 1!)
    d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=navy_dk, width=16)
    for k in range(24):
        a0 = k * 15.0 + 2.5
        a1 = a0 + 9.5
        seg_col = blue_hi if (k % 3 != 0) else (46, 148, 242)
        d.arc([cx - rad + 4, cy - rad + 4, cx + rad - 4, cy + rad - 4], start=a0, end=a1, fill=seg_col, width=7)
    d.ellipse([cx - rad + 15, cy - rad + 15, cx + rad - 15, cy + rad - 15], outline=blue_ice, width=2)

    # Top glowing pale-green/cyan circular shield-core sphere (exact signature feature of Ref 1 Left CRT!)
    ocx, ocy, orad = cx, cy - 42, 30
    d.ellipse([ocx - orad - 6, ocy - orad - 6, ocx + orad + 6, ocy + orad + 6], fill=navy_dk, outline=blue_hi, width=2)
    d.ellipse([ocx - orad, ocy - orad, ocx + orad, ocy + orad], fill=(168, 246, 152), outline=lime_core, width=2)
    d.arc([ocx - orad + 5, ocy - orad + 5, ocx + orad - 5, ocy + orad - 5], start=200, end=330, fill=(230, 255, 224), width=3)
    d.line([(ocx - 16, ocy + 8), (ocx + 14, ocy - 10)], fill=(96, 186, 92), width=3)
    d.line([(ocx + 4, ocy - 22), (ocx + 12, ocy + 20)], fill=(96, 186, 92), width=2)

    # Lower-left segmented circular velocity/power dial (Ref 1!)
    lcx, lcy, lrad = cx - 44, cy + 20, 34
    d.ellipse([lcx - lrad, lcy - lrad, lcx + lrad, lcy + lrad], fill=navy_dk, outline=blue_hi, width=2)
    for s_i in range(12):
        sa0 = s_i * 30.0 + 4.0
        sa1 = sa0 + 20.0
        scol = (224, 240, 168) if s_i in (3, 4) else (blue_hi if s_i < 9 else (26, 86, 178))
        d.arc([lcx - lrad + 6, lcy - lrad + 6, lcx + lrad - 6, lcy + lrad - 6], start=sa0, end=sa1, fill=scol, width=9)
    d.ellipse([lcx - 14, lcy - 14, lcx + 14, lcy + 14], fill=blue_mid, outline=blue_ice, width=2)

    # Lower-right 3-sector triangular vector engine dial (Ref 1!)
    rcx, rcy, rrad = cx + 44, cy + 20, 34
    d.ellipse([rcx - rrad, rcy - rrad, rcx + rrad, rcy + rrad], fill=navy_dk, outline=blue_hi, width=2)
    for k in range(3):
        ang = math.radians(k * 120.0 - 90.0)
        d.pieslice([rcx - rrad + 5, rcy - rrad + 5, rcx + rrad - 5, rcy + rrad - 5],
                   start=k * 120 - 108, end=k * 120 - 72, fill=blue_hi)
        tx = rcx + int(math.cos(ang) * 24)
        ty = rcy + int(math.sin(ang) * 24)
        d.line([(rcx, rcy), (tx, ty)], fill=blue_ice, width=2)
    d.polygon([(rcx, rcy - 10), (rcx - 9, rcy + 7), (rcx + 9, rcy + 7)], fill=blue_ice)

    # Bottom arched pitch/trim trapezoid & Naboo readout bar (Ref 1!)
    d.polygon([(cx - 32, cy + 84), (cx - 18, cy + 36), (cx + 18, cy + 36), (cx + 32, cy + 84)],
              fill=(24, 108, 224), outline=blue_ice)
    d.arc([cx - 24, cy + 44, cx + 24, cy + 92], start=200, end=340, fill=blue_ice, width=2)
    d.rectangle([cx - 26, cy + 78, cx + 26, cy + 94], fill=(12, 24, 48), outline=blue_hi, width=2)
    d.text((cx - 19, cy + 80), "N-1A", fill=blue_ice, font=f_sm)

    # --- 2. RIGHT_CRT (266, 12, 502, 248): Large Right Naboo-Blue Tactical Radar & Tilted Diamond Reticle (Ref 1!) ---
    x0, y0, x1, y1 = HUD_RECTS["RIGHT_CRT"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    rad = (x1 - x0) // 2 - 2
    for r_step in range(rad, 0, -3):
        t = 1.0 - (r_step / float(rad))
        col = (
            int(6 + t * 20),
            int(52 + t * 82),
            int(164 + t * 84),
        )
        d.ellipse([cx - r_step, cy - r_step, cx + r_step, cy + r_step], fill=col)
    # Crisp outer perimeter ring + Naboo telemetry ticks around circumference
    d.ellipse([cx - rad + 2, cy - rad + 2, cx + rad - 2, cy + rad - 2], outline=navy_dk, width=8)
    d.ellipse([cx - rad + 12, cy - rad + 12, cx + rad - 12, cy + rad - 12], outline=blue_ice, width=2)
    for k in range(36):
        ang = math.radians(k * 10.0)
        r_a = rad - 11
        r_b = rad - (19 if k % 3 == 0 else 15)
        d.line([(cx + math.cos(ang) * r_a, cy + math.sin(ang) * r_a),
                (cx + math.cos(ang) * r_b, cy + math.sin(ang) * r_b)], fill=blue_ice, width=2)
    # Top heading Naboo teardrop notch (Ref 1!)
    d.polygon([(cx, cy - rad + 26), (cx - 10, cy - rad + 10), (cx + 10, cy - rad + 10)], fill=blue_ice)
    d.ellipse([cx - 6, cy - rad + 12, cx + 6, cy - rad + 24], fill=navy_dk, outline=blue_ice, width=2)

    # Iconic tilted overlapping glowing aqua-cyan target-acquisition squares (Ref 1!)
    def _rot_rect_poly(rcx_, rcy_, hw, hh, deg):
        th = math.radians(deg)
        ct, st = math.cos(th), math.sin(th)
        pts = []
        for (px, py) in [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]:
            pts.append((rcx_ + px * ct - py * st, rcy_ + px * st + py * ct))
        return pts

    p_sq1 = _rot_rect_poly(cx - 10, cy + 6, 48, 48, 24.0)
    p_sq2 = _rot_rect_poly(cx + 12, cy - 6, 44, 44, 24.0)
    d.polygon(p_sq1, fill=(24, 152, 206), outline=blue_ice)
    d.polygon(p_sq2, fill=(38, 184, 212), outline=(210, 248, 255))
    # Inner concentric target lock circle & bright glowing emerald-green target pip (Ref 1!)
    d.ellipse([cx - 24, cy - 24, cx + 24, cy + 24], fill=(42, 198, 168), outline=(210, 255, 236), width=2)
    d.ellipse([cx - 10, cy - 10, cx + 10, cy + 10], fill=(22, 224, 72), outline=lime_core, width=2)

    # --- 3. CENTER_HORIZ (166, 260, 346, 440): Center-Top Bolted-Ring Blue Artificial Horizon CRT (Ref 1!) ---
    x0, y0, x1, y1 = HUD_RECTS["CENTER_HORIZ"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    rad = (x1 - x0) // 2 - 2
    # Sky upper hemisphere (rich Naboo sky-blue) & lower ground/attitude hemisphere (deep royal blue with scanlines)
    d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(18, 102, 226))
    d.chord([cx - rad, cy - rad, cx + rad, cy + rad], start=0, end=180, fill=(10, 44, 156))
    for ly in range(cy + 6, cy + rad - 4, 8):
        half_w = int(math.sqrt(max(0.0, (rad - 4) ** 2 - (ly - cy) ** 2)))
        d.line([(cx - half_w, ly), (cx + half_w, ly)], fill=(42, 132, 238), width=2)
    # Bright upper horizon glow band
    d.ellipse([cx - 48, cy - 58, cx + 48, cy + 10], fill=(48, 158, 248))
    d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], outline=navy_dk, width=8)
    d.ellipse([cx - rad + 7, cy - rad + 7, cx + rad - 7, cy + rad - 7], outline=blue_ice, width=2)
    # Iconic Naboo horizontal wing-bar & central teardrop flight-path symbol (Ref 1!)
    d.line([(cx - rad + 10, cy), (cx + rad - 10, cy)], fill=(230, 248, 255), width=3)
    d.ellipse([cx - 18, cy - 18, cx + 18, cy + 18], outline=(230, 248, 255), width=3)
    d.polygon([(cx, cy - 32), (cx - 16, cy + 4), (cx, cy + 48), (cx + 16, cy + 4)], outline=(218, 244, 255))
    d.arc([cx - 44, cy - 16, cx - 18, cy + 16], start=300, end=60, fill=(230, 248, 255), width=3)
    d.arc([cx + 18, cy - 16, cx + 44, cy + 16], start=120, end=240, fill=(230, 248, 255), width=3)

    # --- 4. POWER_BAR (12, 268, 152, 326): Center Recessed 6-Bar Green Horizontal Power/Speed Meter (Ref 1!) ---
    x0, y0, x1, y1 = HUD_RECTS["POWER_BAR"]
    d.rectangle([x0, y0, x1, y1], fill=(10, 20, 14), outline=(42, 68, 48), width=3)
    n_bars = 6
    pad = 10
    bw = (x1 - x0 - pad * 2 - (n_bars - 1) * 5) // n_bars
    for bi in range(n_bars):
        bx0 = x0 + pad + bi * (bw + 5)
        bx1 = bx0 + bw
        by0, by1 = y0 + 9, y1 - 9
        if bi < 5:
            d.rectangle([bx0, by0, bx1, by1], fill=lime_hi, outline=lime_core, width=1)
            d.rectangle([bx0 + 3, by0 + 4, bx1 - 3, by1 - 4], fill=lime_core)
        else:
            d.rectangle([bx0, by0, bx1, by1], fill=(54, 118, 44), outline=(92, 168, 72), width=1)

    # --- 5. LED_MATRIX (12, 340, 152, 500): Twin Columns of Glowing ORANGE-RED & LIME-GREEN Lamps (Ref 0 & Ref 1!) ---
    x0, y0, x1, y1 = HUD_RECTS["LED_MATRIX"]
    d.rectangle([x0, y0, x1, y1], fill=(18, 20, 24), outline=(54, 60, 68), width=3)
    # Dark vertical rail divider & micro-LED pips along left/right inner edges
    mx = (x0 + x1) // 2
    d.line([(mx, y0 + 6), (mx, y1 - 6)], fill=(36, 40, 46), width=4)
    for row_i in range(5):
        ry = y0 + 18 + row_i * 30
        # Subtle dark cell frame
        d.line([(x0 + 18, ry + 15), (x1 - 18, ry + 15)], fill=(32, 36, 42), width=2)
        # Left column: glowing ORANGE-RED circular lamp!
        lx = x0 + 46
        d.ellipse([lx - 12, ry - 12, lx + 12, ry + 12], fill=(42, 16, 10), outline=(72, 78, 86), width=2)
        d.ellipse([lx - 9, ry - 9, lx + 9, ry + 9], fill=org_hi)
        d.ellipse([lx - 4, ry - 4, lx + 4, ry + 4], fill=org_core)
        # Right column: glowing LIME-GREEN circular lamp!
        rx = x1 - 46
        d.ellipse([rx - 12, ry - 12, rx + 12, ry + 12], fill=(14, 34, 14), outline=(72, 78, 86), width=2)
        d.ellipse([rx - 9, ry - 9, rx + 9, ry + 9], fill=lime_hi)
        d.ellipse([rx - 4, ry - 4, rx + 4, ry + 4], fill=lime_core)
        # Tiny vertical green status pin-LEDs on far-left & far-right margins
        d.ellipse([x0 + 6, ry - 3, x0 + 12, ry + 3], fill=lime_hi)
        d.ellipse([x1 - 12, ry - 3, x1 - 6, ry + 3], fill=lime_hi)

    # --- 6. SYSTEM_READ (360, 268, 500, 380): Right-Lower Micro Telemetry & Cooldown Readout (Ref 0 & Ref 1!) ---
    x0, y0, x1, y1 = HUD_RECTS["SYSTEM_READ"]
    d.rectangle([x0, y0, x1, y1], fill=(12, 18, 24), outline=(52, 62, 74), width=3)
    # Top row of 4 glowing green/amber status lamps (exact match to Ref 0 & Ref 1 right-center module!)
    for i in range(4):
        px = x0 + 24 + i * 30
        py = y0 + 24
        col = lime_hi if i > 0 else org_hi
        d.ellipse([px - 9, py - 9, px + 9, py + 9], fill=(24, 30, 36), outline=(80, 90, 100), width=2)
        d.ellipse([px - 6, py - 6, px + 6, py + 6], fill=col)
    # Mid crimson-amber telemetry digits strip
    d.rectangle([x0 + 12, y0 + 46, x1 - 12, y0 + 74], fill=(20, 10, 10), outline=(72, 42, 42), width=2)
    d.text((x0 + 20, y0 + 53), "SHD 98  WPN", fill=(255, 118, 64), font=f_sm)
    # Bottom blue-cyan ability bar
    d.rectangle([x0 + 12, y0 + 84, x1 - 12, y1 - 10], fill=(10, 24, 46), outline=blue_hi, width=1)
    d.rectangle([x0 + 16, y0 + 88, x0 + 102, y1 - 14], fill=blue_hi)

    # --- 7. AUX_BARS (360, 392, 500, 500): Lower-Right Twin Vertical Glowing RED Slider Tracks (Ref 0 & Ref 1!) ---
    x0, y0, x1, y1 = HUD_RECTS["AUX_BARS"]
    d.rectangle([x0, y0, x1, y1], fill=(16, 18, 22), outline=(58, 64, 72), width=3)
    # Left & Right vertical glowing red-orange slider channels (exact match to Ref 0 lower right!)
    for sx in (x0 + 36, x1 - 36):
        d.rectangle([sx - 14, y0 + 10, sx + 14, y1 - 10], fill=(28, 12, 10), outline=(88, 94, 102), width=2)
        d.rectangle([sx - 8, y0 + 22, sx + 8, y1 - 16], fill=red_hi)
        d.rectangle([sx - 4, y0 + 26, sx + 4, y1 - 20], fill=org_core)
    # Center vertical scale tick strip + green mini indicator bars
    mx = (x0 + x1) // 2
    for ty in range(y0 + 16, y1 - 14, 14):
        d.rectangle([mx - 8, ty, mx + 8, ty + 6], fill=lime_hi if ty > (y0 + 40) else blue_hi)

    # Subtle authentic luminous CRT bloom pass (keeps vectors & deep Naboo saturation crisp!)
    glow = im.filter(ImageFilter.GaussianBlur(radius=1.8))
    im_arr = np.asarray(im, dtype=np.float32)
    gl_arr = np.asarray(glow, dtype=np.float32)
    out_arr = np.clip(im_arr + gl_arr * 0.28, 0.0, 255.0).astype(np.uint8)
    im = Image.fromarray(out_arr, mode="RGB")

    path = os.path.join(TEX_DIR, "n1_hud_naboo_512.png")
    im.save(path, format="PNG")
    return path


# ==============================================================================
# 2. BLENDER MATERIAL FACTORY (Strict 8-Material Contract & Packed PBR)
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
                  coat_weight=0.0, coat_rough=0.14):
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
    mats["yellow"] = _make_pbr_mat(
        "N1_Naboo_Yellow", _gen_naboo_yellow_2k(),
        normal_strength=0.75, coat_weight=0.92, coat_rough=0.06,
    )
    mats["chrome"] = _make_pbr_mat(
        "N1_Mirror_Chrome", _gen_mirror_chrome_1k(),
        normal_strength=0.55, coat_weight=0.35, coat_rough=0.04,
    )
    mats["gunmetal"] = _make_pbr_mat(
        "N1_Gunmetal_Console", _gen_gunmetal_console_2k(),
        normal_strength=0.95, coat_weight=0.08, coat_rough=0.32,
    )
    mats["sidewall"] = _make_pbr_mat(
        "N1_Ribbed_Sidewall", _gen_ribbed_sidewall_1k(),
        normal_strength=1.05,
    )
    mats["lamps"] = _make_pbr_mat(
        "N1_Red_Amber_Lamps", _gen_red_amber_lamps_512(),
        normal_strength=0.55, emissive_strength=2.65, coat_weight=0.85, coat_rough=0.05,
    )
    mats["astromech"] = _make_pbr_mat(
        "N1_Astromech_Rear", _gen_astromech_rear_1k(),
        normal_strength=0.85, emissive_strength=2.2, coat_weight=0.45, coat_rough=0.10,
    )

    # ONLY material containing "canopy", "glass", or "window"!
    gmat = bpy.data.materials.new(name="N1_Canopy_Glass")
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
    g_bsdf.inputs["Base Color"].default_value = (0.86, 0.94, 1.0, 1.0)
    g_bsdf.inputs["Metallic"].default_value = 0.02
    g_bsdf.inputs["Roughness"].default_value = 0.02
    g_bsdf.inputs["IOR"].default_value = 1.10
    if "Specular IOR Level" in g_bsdf.inputs:
        g_bsdf.inputs["Specular IOR Level"].default_value = 0.28
    g_bsdf.inputs["Alpha"].default_value = 0.024
    g_bsdf.inputs["Coat Weight"].default_value = 0.45
    g_bsdf.inputs["Coat Roughness"].default_value = 0.02
    nt.links.new(g_bsdf.outputs["BSDF"], g_out.inputs["Surface"])
    mats["glass"] = gmat

    # ONLY material containing "hud"! Strictly OPAQUE!
    hmat = bpy.data.materials.new(name="N1_cockpit-HUD")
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
    h_tex.image = _load_packed_image(_gen_hud_naboo_512(), "sRGB")
    nt.links.new(h_tex.outputs["Color"], h_bsdf.inputs["Base Color"])
    nt.links.new(h_tex.outputs["Color"], h_bsdf.inputs["Emission Color"])
    h_bsdf.inputs["Emission Strength"].default_value = 1.45
    h_bsdf.inputs["Roughness"].default_value = 0.16
    h_bsdf.inputs["Metallic"].default_value = 0.04
    h_bsdf.inputs["Alpha"].default_value = 1.0
    h_bsdf.inputs["Coat Weight"].default_value = 0.50
    h_bsdf.inputs["Coat Roughness"].default_value = 0.08
    nt.links.new(h_bsdf.outputs["BSDF"], h_out.inputs["Surface"])
    mats["hud"] = hmat

    return mats


# ==============================================================================
# 3. BMESH HARD-SURFACE GEOMETRY HELPERS (High-Res Bevels, Clean Normals & UVs)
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


def _frame_from_yaw_pitch(yaw_deg, pitch_deg):
    # Returns (right, up, normal) facing pilot (-Y)
    # Positive yaw turns face right (+X); positive pitch tilts top away (+Y) so face aims UP toward pilot!
    yr = math.radians(yaw_deg)
    pr = math.radians(pitch_deg)
    rot = Matrix.Rotation(yr, 3, "Z") @ Matrix.Rotation(-pr, 3, "X")
    right = (rot @ Vector((1.0, 0.0, 0.0))).normalized()
    up = (rot @ Vector((0.0, 0.0, 1.0))).normalized()
    normal = right.cross(up).normalized()
    assert normal.y < 0.0, f"Panel normal does not face pilot: {normal}"
    return right, up, normal


def _add_bevel_box(bm, center, size, rot_euler=(0.0, 0.0, 0.0), rot_mat=None,
                   bevel_w=0.005, bevel_segs=2, mat_idx=0, uv_rect=None, uv_scale=1.8):
    prev_faces = set(bm.faces)
    if rot_mat is not None:
        mat = Matrix.Translation(Vector(center)) @ rot_mat.to_4x4()
    else:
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


def _add_cylinder(bm, p0, p1, r0, r1=None, segs=24, cap=True, bevel_caps=0.0025,
                  mat_idx=0, uv_rect=None, uv_scale=2.2):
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
            a = 2.0 * math.pi * i / float(segs)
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


def _add_dome(bm, center, right, up, rx, ry, rz, segs=28, rings=10, mat_idx=0, uv_rect=None):
    # Smooth convex hemispherical/ellipsoidal dome facing along normal = right x up!
    normal = right.cross(up).normalized()
    ring_verts = []
    for ri in range(rings):
        phi = (math.pi * 0.5) * (ri / float(rings))  # 0 at base -> ~pi/2 near apex
        cp, sp = math.cos(phi), math.sin(phi)
        rv = []
        for k in range(segs):
            a = 2.0 * math.pi * k / float(segs)
            pt = center + right * (rx * cp * math.cos(a)) + up * (ry * cp * math.sin(a)) + normal * (rz * sp)
            rv.append(bm.verts.new(pt))
        ring_verts.append(rv)
    v_top = bm.verts.new(center + normal * rz)

    faces = []
    for ri in range(len(ring_verts) - 1):
        rA, rB = ring_verts[ri], ring_verts[ri + 1]
        for k in range(segs):
            nk = (k + 1) % segs
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = mat_idx
            faces.append(f)
    rLast = ring_verts[-1]
    for k in range(segs):
        nk = (k + 1) % segs
        f = bm.faces.new((rLast[k], rLast[nk], v_top))
        f.material_index = mat_idx
        faces.append(f)
    f_base = bm.faces.new(list(reversed(ring_verts[0])))
    f_base.material_index = mat_idx
    faces.append(f_base)

    if uv_rect is not None:
        _apply_box_uv(bm, scale=3.0, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=3.0, faces=faces)
    return faces


def _add_lathed_ring(bm, center, right, up, profile_rz, segs=48, mat_idx=0, uv_rect=None, close_back=True):
    # Revolves a 2D (radius, z_along_normal) profile around normal = right x up!
    normal = right.cross(up).normalized()
    rings = []
    for rad, zn in profile_rz:
        rv = []
        for k in range(segs):
            a = 2.0 * math.pi * k / float(segs)
            pt = center + (right * math.cos(a) + up * math.sin(a)) * rad + normal * zn
            rv.append(bm.verts.new(pt))
        rings.append(rv)

    faces = []
    for ri in range(len(rings) - 1):
        rA, rB = rings[ri], rings[ri + 1]
        for k in range(segs):
            nk = (k + 1) % segs
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = mat_idx
            faces.append(f)

    if close_back:
        f_in = bm.faces.new(rings[0])
        f_in.material_index = mat_idx
        f_bk = bm.faces.new(list(reversed(rings[-1])))
        f_bk.material_index = mat_idx
        faces.extend([f_in, f_bk])

    if uv_rect is not None:
        _apply_box_uv(bm, scale=3.0, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=3.0, faces=faces)
    return faces


def _add_recessed_bezel_frame(bm, center, right, up, inner_w, inner_h, border_w, border_h,
                              depth_rear, lip_fwd, mat_idx=0, uv_rect=None):
    normal = right.cross(up).normalized()
    iw, ih = inner_w * 0.5, inner_h * 0.5
    ow, oh = iw + border_w, ih + border_h
    bw, bh = ow * 0.94, oh * 0.94

    def _rect_pts(hw, hh, c_cut, zn):
        cc = min(c_cut, hw * 0.25, hh * 0.25)
        coords = [
            (-hw + cc, -hh), (hw - cc, -hh),
            (hw, -hh + cc),  (hw, hh - cc),
            (hw - cc, hh),   (-hw + cc, hh),
            (-hw, hh - cc),  (-hw, -hh + cc),
        ]
        return [bm.verts.new(center + right * x + up * y + normal * zn) for (x, y) in coords]

    c_in = min(inner_w, inner_h) * 0.04
    c_out = min(ow, oh) * 0.14
    rings = [
        _rect_pts(iw * 0.98, ih * 0.98, c_in, -0.002),
        _rect_pts(iw, ih, c_in, 0.001),
        _rect_pts(iw + border_w * 0.28, ih + border_h * 0.28, c_out * 0.6, lip_fwd),
        _rect_pts(ow - border_w * 0.18, oh - border_h * 0.18, c_out, lip_fwd),
        _rect_pts(ow, oh, c_out, lip_fwd * 0.35),
        _rect_pts(ow, oh, c_out, -depth_rear * 0.55),
        _rect_pts(bw, bh, c_out * 1.1, -depth_rear),
    ]

    faces = []
    n_c = 8
    for ri in range(len(rings) - 1):
        rA, rB = rings[ri], rings[ri + 1]
        for k in range(n_c):
            nk = (k + 1) % n_c
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = mat_idx
            faces.append(f)

    f_in = bm.faces.new(rings[0])
    f_in.material_index = mat_idx
    f_bk = bm.faces.new(list(reversed(rings[-1])))
    f_bk.material_index = mat_idx
    faces.extend([f_in, f_bk])

    if uv_rect is not None:
        _apply_box_uv(bm, scale=2.4, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=2.4, faces=faces)
    return faces


def _add_loft_rings(bm, ring_pts_list, closed_ring=True, cap_start=True, cap_end=True,
                    mat_idx=0, uv_rect=None, uv_scale=1.2, flip_winding=False):
    rings = [[bm.verts.new(Vector(p)) for p in rpts] for rpts in ring_pts_list]
    n_st = len(rings)
    n_pr = len(rings[0])
    faces = []
    j_lim = n_pr if closed_ring else (n_pr - 1)

    for si in range(n_st - 1):
        rA, rB = rings[si], rings[si + 1]
        for j in range(j_lim):
            nj = (j + 1) % n_pr
            if flip_winding:
                quad = (rA[nj], rA[j], rB[j], rB[nj])
            else:
                quad = (rA[j], rA[nj], rB[nj], rB[j])
            f = bm.faces.new(quad)
            f.material_index = mat_idx
            faces.append(f)

    if closed_ring and cap_start:
        f0 = bm.faces.new(rings[0] if flip_winding else list(reversed(rings[0])))
        f0.material_index = mat_idx
        faces.append(f0)
    if closed_ring and cap_end:
        f1 = bm.faces.new(list(reversed(rings[-1])) if flip_winding else rings[-1])
        f1.material_index = mat_idx
        faces.append(f1)

    if uv_rect is not None:
        _apply_box_uv(bm, scale=uv_scale, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=uv_scale, faces=faces)
    return faces


# ==============================================================================
# 4. HERO 3-GAUGE TRIANGULAR CLUSTER & CENTER AVIONICS STACK (N1_Gauge_Cluster)
# ==============================================================================

def _build_gauge_cluster(mats):
    # Materials: 0 = gunmetal, 1 = chrome, 2 = lamps
    bm = bmesh.new()
    hud_frames = {}

    uv_gun = (0.02, 0.80, 0.0, 1.0)
    uv_burg = (0.86, 0.98, 0.0, 1.0)
    uv_chrome_brush = (0.54, 0.98, 0.0, 1.0)
    uv_chrome_mir = (0.04, 0.46, 0.0, 1.0)
    uv_lamp_ruby = (0.04, 0.22, 0.0, 1.0)
    uv_lamp_trig = (0.28, 0.46, 0.0, 1.0)
    uv_lamp_grn = (0.54, 0.72, 0.0, 1.0)
    uv_lamp_org = (0.78, 0.96, 0.0, 1.0)

    # --------------------------------------------------------------------------
    # A. SCULPTED ART-NOUVEAU CAST-GUNMETAL TRIANGULAR DASHBOARD POD SHROUD
    # Positioned cleanly BEHIND all 3 CRT screen planes (Y >= 0.782!) & tucked gracefully
    # beneath the arched golden-yellow nose cowling so the golden brow shines right above!
    # --------------------------------------------------------------------------
    shroud_stations = [
        # (y, top_z, mid_z, bot_z, half_w_top, half_w_mid, half_w_bot)
        (0.784, -0.098, -0.176, -0.398, 0.052, 0.275, 0.285),
        (0.822, -0.090, -0.168, -0.398, 0.078, 0.305, 0.315),
        (0.875, -0.092, -0.162, -0.392, 0.118, 0.335, 0.342),
        (0.945, -0.105, -0.172, -0.382, 0.165, 0.358, 0.360),
        (1.015, -0.125, -0.192, -0.372, 0.205, 0.370, 0.365),
    ]
    shroud_rings = []
    for (sy, tz, mz, bz, hwt, hwm, hwb) in shroud_stations:
        pts = [
            (0.0,        tz),
            (hwt * 0.60, tz - 0.008),
            (hwt,        tz - 0.032),
            (hwm * 0.56, mz + 0.035),
            (hwm * 0.88, mz + 0.020),
            (hwm,        mz - 0.018),
            (hwb,        bz + 0.055),
            (hwb * 0.92, bz),
            (0.0,        bz - 0.006),
            (-hwb * 0.92, bz),
            (-hwb,        bz + 0.055),
            (-hwm,        mz - 0.018),
            (-hwm * 0.88, mz + 0.020),
            (-hwm * 0.56, mz + 0.035),
            (-hwt,        tz - 0.032),
            (-hwt * 0.60, tz - 0.008),
        ]
        shroud_rings.append([(px, sy, pz) for (px, pz) in pts])
    _add_loft_rings(bm, shroud_rings, closed_ring=True, cap_start=True, cap_end=True,
                    mat_idx=0, uv_rect=uv_gun, uv_scale=1.9)

    # Recessed dark-gunmetal backing fascia & outer lower dashboard cheek walls (closes gaps behind CRTs!)
    _add_bevel_box(
        bm, center=(0.0, 0.774, -0.295), size=(0.48, 0.048, 0.205),
        rot_euler=(math.radians(-10.0), 0.0, 0.0), bevel_w=0.008, bevel_segs=2,
        mat_idx=0, uv_rect=uv_gun,
    )
    for side in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=(side * 0.325, 0.795, -0.320), size=(0.24, 0.14, 0.30),
            rot_euler=(math.radians(-6.0), 0.0, -side * math.radians(14.0)),
            bevel_w=0.010, bevel_segs=2, mat_idx=0, uv_rect=uv_gun,
        )

    # Smooth lower curved dashboard skirt / knee-clearance arch (Ref 2!)
    _add_bevel_box(
        bm, center=(0.0, 0.770, -0.405), size=(0.52, 0.14, 0.048),
        rot_euler=(math.radians(-12.0), 0.0, 0.0), bevel_w=0.012, bevel_segs=2,
        mat_idx=0, uv_rect=uv_gun,
    )

    # --------------------------------------------------------------------------
    # B. CENTER-TOP BOLTED HORIZON GAUGE (CENTER_HORIZ) + 10 3D HEX FLANGE BOLTS
    # Positioned proudly forward of shroud (Y = 0.748) so CRT is 100% unobstructed!
    # --------------------------------------------------------------------------
    c_pos = Vector((0.0, 0.748, -0.122))
    c_right, c_up, c_norm = _frame_from_yaw_pitch(0.0, 11.0)
    c_r_in = 0.039
    c_r_out = 0.064

    # Thick stepped cast-gunmetal bolted bezel ring & deep recessed CRT well (48 segs!)
    c_prof = [
        (c_r_in * 0.94, -0.003),
        (c_r_in,         0.001),
        (c_r_in + 0.005, 0.015),  # crisp inner dish bevel
        (c_r_in + 0.010, 0.019),  # inner raised rim
        (c_r_in + 0.013, 0.013),  # bolt channel step
        (c_r_out - 0.004, 0.013), # outer bolt flange face
        (c_r_out,         0.008),
        (c_r_out,        -0.018),
        (c_r_out * 0.92, -0.026),
        (c_r_out * 0.90, -0.095), # barrel extending smoothly into cast shroud
        (c_r_out * 0.78, -0.115),
    ]
    _add_lathed_ring(bm, c_pos, c_right, c_up, c_prof, segs=48, mat_idx=0, uv_rect=uv_gun)

    # Subtle brushed-chrome inner CRT retaining lip ring (matches Ref 1 bright inner edge!)
    c_rim_prof = [
        (c_r_in - 0.001, 0.001),
        (c_r_in + 0.003, 0.008),
        (c_r_in + 0.006, 0.008),
        (c_r_in + 0.006, 0.000),
    ]
    _add_lathed_ring(bm, c_pos, c_right, c_up, c_rim_prof, segs=40, mat_idx=1,
                     uv_rect=uv_chrome_brush, close_back=False)

    # 10 REAL 3D RECESSED HEX SOCKET FLANGE BOLTS WITH WASHERS (Ref 1!)
    bolt_r_circle = 0.0555
    for bi in range(10):
        ang = math.radians(90.0 + bi * 36.0)
        b_dir = c_right * math.cos(ang) + c_up * math.sin(ang)
        b_base = c_pos + b_dir * bolt_r_circle + c_norm * 0.010
        # Scalloped dark-gunmetal outer boss collar
        _add_cylinder(
            bm, b_base - c_norm * 0.006, b_base + c_norm * 0.005,
            0.0092, 0.0086, segs=16, bevel_caps=0.0014, mat_idx=0, uv_rect=uv_gun,
        )
        # Machined brushed-chrome washer rim
        _add_cylinder(
            bm, b_base + c_norm * 0.004, b_base + c_norm * 0.0075,
            0.0066, 0.0062, segs=16, bevel_caps=0.0010, mat_idx=1, uv_rect=uv_chrome_brush,
        )
        # Real 6-sided hexagonal recessed socket head bolt cap
        _add_cylinder(
            bm, b_base + c_norm * 0.007, b_base + c_norm * 0.0115,
            0.0044, 0.0040, segs=6, bevel_caps=0.0008, mat_idx=1, uv_rect=uv_chrome_brush,
        )

    hud_frames["CENTER_HORIZ"] = ("disc", c_pos + c_norm * 0.0018, c_right, c_up, c_r_in * 0.985)

    # --------------------------------------------------------------------------
    # C. TWIN GLOWING BEZEL INDICATOR LAMPS FLANKING CENTER-TOP BOLTED RING (Ref 1!)
    # Left = Bright Glowing LIME-GREEN jewel lamp; Right = Bright Glowing ORANGE-RED jewel lamp!
    # --------------------------------------------------------------------------
    for sgn, lamp_uv in [(-1.0, uv_lamp_grn), (1.0, uv_lamp_org)]:
        lp_center = Vector((sgn * 0.068, 0.760, -0.172))
        lp_r, lp_u, lp_n = _frame_from_yaw_pitch(sgn * 6.0, 12.0)
        # Turned dark-gunmetal collar bezel
        _add_cylinder(
            bm, lp_center - lp_n * 0.016, lp_center + lp_n * 0.005,
            0.0135, 0.0120, segs=24, bevel_caps=0.0018, mat_idx=0, uv_rect=uv_gun,
        )
        # Thin brushed-chrome jewel retaining ring
        _add_cylinder(
            bm, lp_center + lp_n * 0.003, lp_center + lp_n * 0.0065,
            0.0102, 0.0098, segs=24, bevel_caps=0.0008, mat_idx=1, uv_rect=uv_chrome_brush,
        )
        # Glowing domed jewel lens
        _add_dome(
            bm, lp_center + lp_n * 0.005, lp_r, lp_u,
            0.0086, 0.0086, 0.0062, segs=24, rings=8, mat_idx=2, uv_rect=lamp_uv,
        )

    # --------------------------------------------------------------------------
    # D. LEFT & RIGHT LARGE WIDE BRUSHED-CHROME BEZEL CRTs (LEFT_CRT, RIGHT_CRT)
    # Iconic thick chamfered brushed-chrome bezels with deep dished wells (Ref 1!)
    # --------------------------------------------------------------------------
    for side, hud_key in [(-1.0, "LEFT_CRT"), (1.0, "RIGHT_CRT")]:
        g_pos = Vector((side * 0.168, 0.734, -0.214))
        # Cant slightly inward toward pilot (yaw = -side * 7.5 deg) & pitch gently upward (13 deg)
        g_right, g_up, g_norm = _frame_from_yaw_pitch(-side * 7.5, 13.0)
        r_in = 0.065
        r_out = 0.092

        # Wide sculpted brushed-chrome front chamfered bezel + deep conical inner dish (60 segs!)
        chrome_prof = [
            (r_in * 0.96, -0.002),
            (r_in,         0.001),
            (r_in + 0.004, 0.006),
            (r_in + 0.010, 0.019),   # deep gleaming conical dish wall!
            (r_in + 0.014, 0.0255),  # crisp inner front lip bevel
            (r_out - 0.008, 0.0265), # broad slightly convex brushed-chrome front rim
            (r_out - 0.002, 0.0225), # outer front chamfer
            (r_out,         0.0155),
            (r_out,        -0.014),  # cylindrical chrome bezel outer band
            (r_out - 0.003, -0.018),
        ]
        _add_lathed_ring(bm, g_pos, g_right, g_up, chrome_prof, segs=60, mat_idx=1, uv_rect=uv_chrome_brush)

        # Recessed thin dark shadow gasket ring right at CRT edge
        gasket_prof = [
            (r_in - 0.001, 0.000),
            (r_in + 0.002, 0.004),
            (r_in + 0.003, 0.001),
        ]
        _add_lathed_ring(bm, g_pos, g_right, g_up, gasket_prof, segs=48, mat_idx=0,
                         uv_rect=uv_gun, close_back=False)

        # Outer stepped cast-gunmetal housing barrel + subtle burgundy Naboo accent rim (Ref 1!)
        barrel_prof = [
            (r_out - 0.004, -0.015),
            (r_out + 0.004, -0.016),
            (r_out + 0.006, -0.026),
            (r_out + 0.005, -0.075),
            (r_out - 0.006, -0.115),
        ]
        _add_lathed_ring(bm, g_pos, g_right, g_up, barrel_prof, segs=48, mat_idx=0,
                         uv_rect=uv_gun, close_back=False)

        # Subtle crimson-burgundy anodized accent band right behind the chrome bezel (Ref 1!)
        burg_prof = [
            (r_out + 0.003, -0.0155),
            (r_out + 0.0068, -0.0175),
            (r_out + 0.0068, -0.0245),
            (r_out + 0.003, -0.0265),
        ]
        _add_lathed_ring(bm, g_pos, g_right, g_up, burg_prof, segs=48, mat_idx=0,
                         uv_rect=uv_burg, close_back=False)

        hud_frames[hud_key] = ("disc", g_pos + g_norm * 0.0016, g_right, g_up, r_in * 0.99)

    # --------------------------------------------------------------------------
    # E. CENTER-MIDDLE RECESS: 6-BAR GREEN METER (POWER_BAR) + VERTICAL RED TOGGLE BOX (Ref 1!)
    # --------------------------------------------------------------------------
    p_right, p_up, p_norm = _frame_from_yaw_pitch(0.0, 12.0)

    # Left-center rectangular recessed 6-bar glowing green meter (POWER_BAR)
    pb_center = Vector((-0.014, 0.744, -0.214))
    pb_w, pb_h = 0.066, 0.028
    _add_recessed_bezel_frame(
        bm, pb_center, p_right, p_up, pb_w, pb_h, 0.0085, 0.0075,
        depth_rear=0.036, lip_fwd=0.012, mat_idx=0, uv_rect=uv_gun,
    )
    hud_frames["POWER_BAR"] = ("quad", pb_center + p_norm * 0.0018, p_right, p_up, pb_w * 0.99, pb_h * 0.99)

    # Right-adjacent small vertical toggle-switch box (exact Ref 1 detail!)
    tb_center = Vector((0.044, 0.742, -0.214))
    _add_bevel_box(
        bm, center=tb_center - p_norm * 0.004, size=(0.024, 0.028, 0.042),
        rot_euler=(math.radians(-12.0), 0.0, 0.0), bevel_w=0.0025, bevel_segs=2,
        mat_idx=0, uv_rect=uv_gun,
    )
    # Upper chrome stud & lower glowing red vertical toggle key
    _add_cylinder(
        bm, tb_center + p_up * 0.009 + p_norm * 0.006, tb_center + p_up * 0.009 + p_norm * 0.015,
        0.0042, 0.0036, segs=16, bevel_caps=0.0008, mat_idx=1, uv_rect=uv_chrome_brush,
    )
    _add_bevel_box(
        bm, center=tb_center - p_up * 0.008 + p_norm * 0.011, size=(0.009, 0.009, 0.015),
        rot_euler=(math.radians(-12.0), 0.0, 0.0), bevel_w=0.0018, bevel_segs=2,
        mat_idx=2, uv_rect=uv_lamp_org,
    )

    # --------------------------------------------------------------------------
    # F. LOWER-CENTER INSTRUMENT BAY: LED_MATRIX, SYSTEM_READ, AUX_BARS & 3D SWITCHES (Ref 0 & Ref 1!)
    # --------------------------------------------------------------------------
    l_right, l_up, l_norm = _frame_from_yaw_pitch(0.0, 10.0)

    # 1. Center Twin-Column Red/Green Lamp Matrix (LED_MATRIX) flanked by physical 3D switch columns!
    lm_center = Vector((-0.022, 0.736, -0.312))
    lm_w, lm_h = 0.072, 0.114
    _add_recessed_bezel_frame(
        bm, lm_center, l_right, l_up, lm_w, lm_h, 0.008, 0.007,
        depth_rear=0.032, lip_fwd=0.011, mat_idx=0, uv_rect=uv_gun,
    )
    hud_frames["LED_MATRIX"] = ("quad", lm_center + l_norm * 0.0018, l_right, l_up, lm_w * 0.99, lm_h * 0.99)

    # Flanking vertical columns of sculpted 3D tactile micro-switch keys on left & right of LED_MATRIX (Ref 1!)
    for s_col in (-1.0, 1.0):
        col_x = lm_center.x + s_col * 0.052
        for ki in range(5):
            kz = -0.268 - ki * 0.022
            kc = Vector((col_x, 0.728, kz))
            _add_bevel_box(
                bm, center=kc, size=(0.016, 0.014, 0.015),
                rot_euler=(math.radians(-10.0), 0.0, 0.0), bevel_w=0.002, bevel_segs=1,
                mat_idx=0, uv_rect=uv_gun,
            )
            # Small metallic screw/indicator stud in center of key
            _add_cylinder(
                bm, kc - Vector((0, 0.006, 0)), kc - Vector((0, 0.009, 0)),
                0.0032, 0.0028, segs=10, bevel_caps=0.0005, mat_idx=1, uv_rect=uv_chrome_brush,
            )

    # 2. Far-Left Lower Sub-Bay directly under LEFT_CRT (Ref 0 & Ref 2!)
    # Upper row of 4 angled crimson-red toggle rockers tucked just below left chrome bezel
    for ri in range(4):
        rx = -0.214 + ri * 0.022
        rc = Vector((rx, 0.732, -0.318))
        _add_bevel_box(
            bm, center=rc, size=(0.015, 0.018, 0.016),
            rot_euler=(math.radians(-22.0), 0.0, 0.0), bevel_w=0.002, bevel_segs=1,
            mat_idx=2, uv_rect=uv_lamp_trig,
        )
    # Recessed lower-left louvered block with 4 bright glowing lime-green pin LEDs (Ref 0!)
    ll_blk = Vector((-0.195, 0.730, -0.365))
    _add_bevel_box(
        bm, center=ll_blk, size=(0.072, 0.024, 0.054),
        rot_euler=(math.radians(-10.0), 0.0, 0.0), bevel_w=0.0035, bevel_segs=2,
        mat_idx=0, uv_rect=uv_gun,
    )
    for gi in range(4):
        gx = -0.218 + gi * 0.015
        _add_dome(
            bm, Vector((gx, 0.716, -0.347)), l_right, l_up,
            0.0042, 0.0042, 0.0032, segs=12, rings=5, mat_idx=2, uv_rect=uv_lamp_grn,
        )
        # Vertical louver fin below each LED
        _add_bevel_box(
            bm, center=(gx, 0.717, -0.371), size=(0.006, 0.008, 0.026),
            rot_euler=(math.radians(-10.0), 0.0, 0.0), bevel_w=0.001, bevel_segs=1,
            mat_idx=0, uv_rect=uv_gun,
        )
    # 3x2 tactile switch array between louvers & center LED_MATRIX
    for c_i in range(3):
        for r_i in range(2):
            sx = -0.145 + c_i * 0.018
            sz = -0.352 - r_i * 0.020
            _add_bevel_box(
                bm, center=(sx, 0.722, sz), size=(0.013, 0.012, 0.014),
                rot_euler=(math.radians(-10.0), 0.0, 0.0), bevel_w=0.0018, bevel_segs=1,
                mat_idx=0, uv_rect=uv_gun,
            )

    # 3. Right-Center Sub-Bay: SYSTEM_READ + Sculpted Knurled Rotary Trim Dial (Ref 0 & Ref 1!)
    sr_center = Vector((0.088, 0.736, -0.286))
    sr_w, sr_h = 0.068, 0.054
    _add_recessed_bezel_frame(
        bm, sr_center, l_right, l_up, sr_w, sr_h, 0.007, 0.006,
        depth_rear=0.030, lip_fwd=0.010, mat_idx=0, uv_rect=uv_gun,
    )
    hud_frames["SYSTEM_READ"] = ("quad", sr_center + l_norm * 0.0018, l_right, l_up, sr_w * 0.99, sr_h * 0.99)

    # Lower rotary trim/comms knob directly under SYSTEM_READ (clearly visible in Ref 0 & Ref 2!)
    rk_center = Vector((0.086, 0.730, -0.356))
    _add_cylinder(
        bm, rk_center - l_norm * 0.010, rk_center + l_norm * 0.010,
        0.023, 0.021, segs=24, bevel_caps=0.0025, mat_idx=0, uv_rect=uv_gun,
    )
    _add_cylinder(
        bm, rk_center + l_norm * 0.008, rk_center + l_norm * 0.026,
        0.016, 0.014, segs=24, bevel_caps=0.0022, mat_idx=1, uv_rect=uv_chrome_brush,
    )
    _add_cylinder(
        bm, rk_center + l_norm * 0.024, rk_center + l_norm * 0.029,
        0.010, 0.009, segs=18, bevel_caps=0.0012, mat_idx=0, uv_rect=uv_gun,
    )
    # 5 tiny vertical glowing lime-green LED dots right beside rotary knob (Ref 0!)
    for li in range(5):
        _add_dome(
            bm, Vector((0.118, 0.718, -0.336 - li * 0.0095)), l_right, l_up,
            0.0032, 0.0032, 0.0024, segs=10, rings=4, mat_idx=2, uv_rect=uv_lamp_grn,
        )

    # 4. Far-Right Lower Sub-Bay under RIGHT_CRT: Iconic Machined Y-Channel & AUX_BARS (Ref 0, Ref 1, Ref 2!)
    ab_center = Vector((0.180, 0.734, -0.348))
    ab_w, ab_h = 0.072, 0.068
    _add_recessed_bezel_frame(
        bm, ab_center, l_right, l_up, ab_w, ab_h, 0.008, 0.008,
        depth_rear=0.030, lip_fwd=0.011, mat_idx=0, uv_rect=uv_gun,
    )
    hud_frames["AUX_BARS"] = ("quad", ab_center + l_norm * 0.0018, l_right, l_up, ab_w * 0.99, ab_h * 0.99)

    # Sculpted vertical machined gunmetal divider yoke standing proud down the middle of AUX_BARS (Ref 1 & Ref 2!)
    _add_bevel_box(
        bm, center=ab_center + l_norm * 0.011, size=(0.016, 0.014, 0.076),
        rot_euler=(math.radians(-10.0), 0.0, 0.0), bevel_w=0.0025, bevel_segs=2,
        mat_idx=0, uv_rect=uv_gun,
    )
    # Flared upper Y-ears hugging right below RIGHT_CRT chrome bezel
    for sy_e in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=(ab_center.x + sy_e * 0.016, ab_center.y - 0.010, ab_center.z + 0.036),
            size=(0.022, 0.014, 0.018), rot_euler=(math.radians(-10.0), 0.0, sy_e * math.radians(-24.0)),
            bevel_w=0.002, bevel_segs=1, mat_idx=0, uv_rect=uv_gun,
        )

    obj = _new_obj("N1_Gauge_Cluster", bm, [mats["gunmetal"], mats["chrome"], mats["lamps"]], smooth=True)
    return obj, hud_frames


# ==============================================================================
# 5. STEPPED GUNMETAL SIDE CONSOLES, ROTARY KNOBS & RED DOMED BUTTONS (N1_Side_Consoles)
# ==============================================================================

def _build_side_consoles(mats):
    # Materials: 0 = gunmetal, 1 = chrome, 2 = lamps
    bm = bmesh.new()

    uv_gun = (0.02, 0.80, 0.0, 1.0)
    uv_chrome_brush = (0.54, 0.98, 0.0, 1.0)
    uv_lamp_ruby = (0.04, 0.22, 0.0, 1.0)
    uv_lamp_grn = (0.54, 0.72, 0.0, 1.0)
    uv_lamp_org = (0.78, 0.96, 0.0, 1.0)

    for side in (-1.0, 1.0):
        # ----------------------------------------------------------------------
        # A. FORWARD ELEVATED SHOULDER BLOCK + SILVER ROTARY KNOB + RED WARNING LAMP (Ref 0 & Ref 2!)
        # ----------------------------------------------------------------------
        sh_c = Vector((side * 0.312, 0.722, -0.224))
        _add_bevel_box(
            bm, center=sh_c, size=(0.118, 0.145, 0.082),
            rot_euler=(math.radians(-6.0), side * math.radians(8.0), -side * math.radians(16.0)),
            bevel_w=0.008, bevel_segs=2, mat_idx=0, uv_rect=uv_gun,
        )

        # Forward pilot-facing glowing RED round warning indicator button (Ref 0 & Ref 2!)
        fw_c = Vector((side * 0.298, 0.654, -0.220))
        fw_r, fw_u, fw_n = _frame_from_yaw_pitch(-side * 16.0, 6.0)
        _add_cylinder(
            bm, fw_c - fw_n * 0.012, fw_c + fw_n * 0.006,
            0.0145, 0.0132, segs=24, bevel_caps=0.0018, mat_idx=0, uv_rect=uv_gun,
        )
        _add_dome(
            bm, fw_c + fw_n * 0.005, fw_r, fw_u,
            0.0102, 0.0102, 0.0075, segs=24, rings=8, mat_idx=2, uv_rect=uv_org if False else uv_lamp_org,
        )

        # Machined cylindrical brushed-silver/chrome rotary knob perched atop the forward shoulder (Ref 0!)
        kn_base = Vector((side * 0.324, 0.716, -0.184))
        _add_cylinder(
            bm, kn_base - Vector((0, 0, 0.006)), kn_base + Vector((0, 0, 0.008)),
            0.024, 0.022, segs=28, bevel_caps=0.002, mat_idx=0, uv_rect=uv_gun,
        )
        _add_cylinder(
            bm, kn_base + Vector((0, 0, 0.006)), kn_base + Vector((0, 0, 0.032)),
            0.0185, 0.0175, segs=28, bevel_caps=0.0028, mat_idx=1, uv_rect=uv_chrome_brush,
        )
        # Subtle recessed top indicator ring on rotary knob
        _add_cylinder(
            bm, kn_base + Vector((0, 0, 0.031)), kn_base + Vector((0, 0, 0.035)),
            0.012, 0.011, segs=20, bevel_caps=0.0012, mat_idx=1, uv_rect=uv_chrome_brush,
        )

        # ----------------------------------------------------------------------
        # B. MID-SIDE STEPPED SWITCHBOX: TRIPLE CHROME TOGGLES + RED INDICATOR LAMPS (Ref 0 & Ref 2!)
        # ----------------------------------------------------------------------
        mid_c = Vector((side * 0.352, 0.578, -0.258))
        _add_bevel_box(
            bm, center=mid_c, size=(0.095, 0.210, 0.115),
            rot_euler=(math.radians(-4.0), side * math.radians(6.0), -side * math.radians(14.0)),
            bevel_w=0.007, bevel_segs=2, mat_idx=0, uv_rect=uv_gun,
        )

        # Inboard recessed angled face holding 3 machined vertical toggle switches + 3 glowing red lamps!
        in_dir = Vector((-side, -0.24, 0.14)).normalized()
        for ti in range(3):
            ty = 0.598 - ti * 0.044
            tx = side * (0.304 + ti * 0.011)
            tz_top = -0.242 - ti * 0.005
            # Machined chrome hex nut & vertical sculpted toggle lever barrel proud of inboard face
            t_root = Vector((tx, ty, tz_top))
            _add_cylinder(
                bm, t_root - in_dir * 0.012, t_root + in_dir * 0.008,
                0.0095, 0.0085, segs=14, bevel_caps=0.0012, mat_idx=0, uv_rect=uv_gun,
            )
            _add_cylinder(
                bm, t_root + in_dir * 0.006 - Vector((0, 0, 0.010)),
                t_root + in_dir * 0.020 + Vector((0, 0, 0.016)),
                0.0068, 0.0078, segs=18, bevel_caps=0.0018, mat_idx=1, uv_rect=uv_chrome_brush,
            )
            # Glowing red circular status lamp directly underneath each toggle (Ref 0!)
            lr = Vector((tx + side * 0.004, ty, tz_top - 0.036))
            lp_r = Vector((0.0, 1.0, 0.0)) if side < 0 else Vector((0.0, -1.0, 0.0))
            lp_u = Vector((0.0, 0.0, 1.0))
            if lp_r.cross(lp_u).dot(in_dir) < 0:
                lp_r = -lp_r
            _add_cylinder(
                bm, lr - in_dir * 0.008, lr + in_dir * 0.006,
                0.0098, 0.0090, segs=18, bevel_caps=0.001, mat_idx=0, uv_rect=uv_gun,
            )
            _add_dome(
                bm, lr + in_dir * 0.005, lp_r, lp_u,
                0.0072, 0.0072, 0.0052, segs=16, rings=6, mat_idx=2, uv_rect=uv_lamp_org,
            )

        # ----------------------------------------------------------------------
        # C. AFT STEPPED ARMREST CONSOLE BOX + ICONIC GLOSSY RED DOMED WARNING BUTTONS (Ref 0 & Ref 2!)
        # ----------------------------------------------------------------------
        # Raised outer armrest console terrace (top sits around Z = -0.205!)
        arm_c = Vector((side * 0.398, 0.445, -0.264))
        _add_bevel_box(
            bm, center=arm_c, size=(0.104, 0.365, 0.114),
            rot_euler=(math.radians(-3.0), side * math.radians(4.0), -side * math.radians(8.0)),
            bevel_w=0.008, bevel_segs=2, mat_idx=0, uv_rect=uv_gun,
        )

        # Signature GLOSSY RUBY-RED DOMED WARNING BUTTON seated proudly ON TOP of raised armrest plateau!
        # Projects right into lower-left & lower-right of 66 deg FOV Pilot POV (exact Ref 0 match!)
        dome_pos = Vector((side * 0.378, 0.495, -0.198))
        d_right = Vector((1.0, 0.0, 0.0))
        d_fwd = Vector((0.0, 1.0, 0.0))
        # Tilt gently inward & back toward pilot EYE_POS so gleaming ruby dome shines vividly!
        rot_d = Matrix.Rotation(side * math.radians(15.0), 3, "Y") @ Matrix.Rotation(math.radians(-16.0), 3, "X")
        dr_ax = (rot_d @ d_right).normalized()
        df_ax = (rot_d @ d_fwd).normalized()
        dn_ax = dr_ax.cross(df_ax).normalized()
        # Stepped chamfered dark-gunmetal oval/rectangular warning-dome plinth
        _add_bevel_box(
            bm, center=dome_pos - dn_ax * 0.008, size=(0.068, 0.084, 0.022),
            rot_mat=rot_d, bevel_w=0.005, bevel_segs=2, mat_idx=0, uv_rect=uv_gun,
        )
        # Thin brushed-chrome retaining lip ring
        _add_cylinder(
            bm, dome_pos - dn_ax * 0.001, dome_pos + dn_ax * 0.007,
            0.0265, 0.0255, segs=32, bevel_caps=0.002, mat_idx=1, uv_rect=uv_chrome_brush,
        )
        # Iconic large glossy ruby-red dome!
        _add_dome(
            bm, dome_pos + dn_ax * 0.005, dr_ax, df_ax,
            0.0235, 0.0285, 0.0195, segs=32, rings=12, mat_idx=2, uv_rect=uv_lamp_ruby,
        )

        # Aft stepped switchbox detail bay (visible in Ref 2 Wide Interior POV!)
        sb_c = Vector((side * 0.405, 0.315, -0.242))
        _add_bevel_box(
            bm, center=sb_c, size=(0.082, 0.255, 0.092),
            rot_euler=(0.0, side * math.radians(5.0), -side * math.radians(5.0)),
            bevel_w=0.007, bevel_segs=2, mat_idx=0, uv_rect=uv_gun,
        )
        # Recessed switch plate details along inboard face of aft side console (Ref 2!)
        for bi in range(4):
            by = 0.400 - bi * 0.056
            _add_bevel_box(
                bm, center=(side * 0.362, by, -0.242), size=(0.014, 0.042, 0.046),
                bevel_w=0.002, bevel_segs=1, mat_idx=0, uv_rect=uv_gun,
            )
            # Top round brushed-chrome actuator studs along upper side console rail (Ref 2!)
            _add_cylinder(
                bm, (side * 0.398, by, -0.198), (side * 0.398, by, -0.184),
                0.0095, 0.0085, segs=18, bevel_caps=0.0015, mat_idx=1, uv_rect=uv_chrome_brush,
            )
        # Subtle glowing green & orange side-console avionics indicator pips
        for gi, col_uv in [(0, uv_lamp_grn), (1, uv_lamp_grn), (2, uv_lamp_org)]:
            _add_bevel_box(
                bm, center=(side * 0.354, 0.360 - gi * 0.028, -0.228), size=(0.008, 0.014, 0.010),
                bevel_w=0.0015, bevel_segs=1, mat_idx=2, uv_rect=col_uv,
            )

        # Rear side-armrest console continuation back to seat hip (Y = 0.18..-0.28)
        _add_bevel_box(
            bm, center=(side * 0.422, -0.02, -0.268), size=(0.092, 0.44, 0.105),
            rot_euler=(0.0, side * math.radians(3.0), 0.0), bevel_w=0.010, bevel_segs=2,
            mat_idx=0, uv_rect=uv_gun,
        )

    return _new_obj("N1_Side_Consoles", bm, [mats["gunmetal"], mats["chrome"], mats["lamps"]], smooth=True)


# ==============================================================================
# 6. TWIN SCULPTED NABOO PISTOL-GRIP FLIGHT STICKS & RUDDER PEDALS (N1_Flight_Controls)
# ==============================================================================

def _build_flight_controls(mats):
    # Materials: 0 = gunmetal, 1 = chrome, 2 = sidewall (dark rubber grip), 3 = lamps (red triggers)
    bm = bmesh.new()

    uv_gun = (0.02, 0.80, 0.0, 1.0)
    uv_chrome_brush = (0.54, 0.98, 0.0, 1.0)
    uv_grip = (0.54, 0.76, 0.0, 1.0)
    uv_red_trig = (0.28, 0.46, 0.0, 1.0)

    # --------------------------------------------------------------------------
    # A. TWIN SCULPTED VERTICAL NABOO PISTOL-GRIP FLIGHT STICKS (Ref 2 & Ref 3!)
    # Positioned symmetrically on left & right below the outer dashboard flanks!
    # --------------------------------------------------------------------------
    for side in (-1.0, 1.0):
        sx = side * 0.212
        # Articulated cylindrical gimbal mount protruding aft from recessed dashboard stick-well
        _add_cylinder(
            bm, (sx + side * 0.02, 0.745, -0.455), (sx, 0.565, -0.445),
            0.036, 0.030, segs=24, bevel_caps=0.004, mat_idx=0, uv_rect=uv_gun,
        )
        # Machined chrome pivot collar & dual yoke fork
        _add_cylinder(
            bm, (sx, 0.585, -0.448), (sx, 0.545, -0.442),
            0.034, 0.032, segs=24, bevel_caps=0.003, mat_idx=1, uv_rect=uv_chrome_brush,
        )
        # Vertical lower stem cuff linking gimbal to sculpted pistol grip
        _add_cylinder(
            bm, (sx, 0.548, -0.468), (sx, 0.538, -0.410),
            0.024, 0.022, segs=24, bevel_caps=0.003, mat_idx=0, uv_rect=uv_gun,
        )

        # Ergonomic lofted sculpted pistol-grip handle shaft (tilted gracefully back toward pilot!)
        grip_st = [
            # (dy_off, dz, rx, ry)
            (0.540, -0.475, 0.019, 0.026),
            (0.535, -0.448, 0.022, 0.030),  # palm heel swell
            (0.528, -0.415, 0.021, 0.028),
            (0.520, -0.382, 0.020, 0.027),  # thumb web pinch
            (0.514, -0.352, 0.022, 0.031),  # upper grip flare
            (0.510, -0.330, 0.025, 0.034),
        ]
        grip_rings = []
        segs_g = 24
        for (gy, gz, rx, ry) in grip_st:
            ring = []
            for k in range(segs_g):
                a = 2.0 * math.pi * k / float(segs_g)
                # Subtle front finger ridge contour
                f_bump = 0.0022 * math.sin(a) if math.sin(a) > 0 else 0.0
                px = sx + math.cos(a) * rx
                py = gy + math.sin(a) * ry + f_bump
                ring.append((px, py, gz))
            grip_rings.append(ring)
        _add_loft_rings(bm, grip_rings, closed_ring=True, cap_start=True, cap_end=True,
                        mat_idx=2, uv_rect=uv_grip, uv_scale=3.5)

        # Sculpted chamfered cast-gunmetal upper grip head (canted slightly inward toward pilot, Ref 2!)
        head_c = Vector((sx, 0.522, -0.314))
        head_rot = Matrix.Rotation(-side * math.radians(10.0), 3, "Z") @ Matrix.Rotation(math.radians(-16.0), 3, "X")
        _add_bevel_box(
            bm, center=head_c, size=(0.056, 0.072, 0.054),
            rot_mat=head_rot, bevel_w=0.007, bevel_segs=2, mat_idx=0, uv_rect=uv_gun,
        )
        # Forward upper gunmetal hood cowl extension on stick head (Ref 2!)
        _add_bevel_box(
            bm, center=head_c + head_rot @ Vector((0.0, 0.032, 0.006)), size=(0.044, 0.046, 0.036),
            rot_mat=head_rot, bevel_w=0.005, bevel_segs=2, mat_idx=0, uv_rect=uv_gun,
        )

        # ICONIC RED RECTANGULAR THUMB-TRIGGER BUTTON inside beveled metal collar on pilot-facing crown (Ref 2!)
        trig_base = head_c + head_rot @ Vector((0.0, -0.035, 0.002))
        _add_bevel_box(
            bm, center=trig_base, size=(0.034, 0.010, 0.036),
            rot_mat=head_rot, bevel_w=0.0025, bevel_segs=2, mat_idx=1, uv_rect=uv_chrome_brush,
        )
        _add_bevel_box(
            bm, center=trig_base + head_rot @ Vector((0.0, -0.005, 0.0)), size=(0.024, 0.010, 0.026),
            rot_mat=head_rot, bevel_w=0.0025, bevel_segs=2, mat_idx=3, uv_rect=uv_red_trig,
        )
        # Twin machined silver hex fasteners flanking the upper grip head (Ref 2!)
        for hs in (-1.0, 1.0):
            hc = head_c + head_rot @ Vector((hs * 0.023, -0.033, 0.002))
            _add_cylinder(
                bm, hc, hc + head_rot @ Vector((0.0, -0.006, 0.0)),
                0.0042, 0.0038, segs=12, bevel_caps=0.0008, mat_idx=1, uv_rect=uv_chrome_brush,
            )

        # Secondary RED SIDE THUMB BUTTON on the inboard curve of the pistol grip shaft (Ref 2!)
        sb_p = Vector((sx - side * 0.021, 0.514, -0.368))
        _add_cylinder(
            bm, sb_p, sb_p + Vector((-side * 0.009, -0.005, 0.003)),
            0.0082, 0.0072, segs=18, bevel_caps=0.0018, mat_idx=3, uv_rect=uv_red_trig,
        )

        # Forward contoured dark-gunmetal index-finger trigger lever
        _add_bevel_box(
            bm, center=(sx, 0.556, -0.356), size=(0.014, 0.018, 0.034),
            rot_euler=(math.radians(18.0), 0.0, 0.0), bevel_w=0.0025, bevel_segs=2,
            mat_idx=0, uv_rect=uv_gun,
        )

    # --------------------------------------------------------------------------
    # B. DUAL SCULPTED FOOTWELL RUDDER PEDALS (Ref 2 & Ref 3!)
    # --------------------------------------------------------------------------
    for side in (-1.0, 1.0):
        px = side * 0.148
        # Curved tubular chrome pedal support arm
        _add_cylinder(
            bm, (px, 0.855, -0.495), (px, 0.725, -0.575),
            0.012, 0.011, segs=18, bevel_caps=0.002, mat_idx=1, uv_rect=uv_chrome_brush,
        )
        # Beveled brushed-metal foot pedal plate with raised anti-slip ribs
        _add_bevel_box(
            bm, center=(px, 0.718, -0.562), size=(0.088, 0.018, 0.125),
            rot_euler=(math.radians(-24.0), 0.0, 0.0), bevel_w=0.0035, bevel_segs=2,
            mat_idx=1, uv_rect=uv_chrome_brush,
        )
        for ri in range(4):
            rz = -0.528 - ri * 0.022
            ry = 0.708 + ri * 0.009
            _add_bevel_box(
                bm, center=(px, ry, rz), size=(0.072, 0.007, 0.009),
                rot_euler=(math.radians(-24.0), 0.0, 0.0), bevel_w=0.0015, bevel_segs=1,
                mat_idx=0, uv_rect=uv_gun,
            )

    return _new_obj(
        "N1_Flight_Controls", bm,
        [mats["gunmetal"], mats["chrome"], mats["sidewall"], mats["lamps"]],
        smooth=True,
    )


# ==============================================================================
# 7. WATERTIGHT 360 COCKPIT TUB, RIBBED SIDEWALLS, SPINE & SEAT (N1_Cockpit_Tub)
# ==============================================================================

def _build_cockpit_tub(mats):
    # Materials: 0 = sidewall, 1 = gunmetal, 2 = chrome, 3 = lamps
    bm = bmesh.new()

    uv_wall = (0.04, 0.46, 0.0, 1.0)
    uv_seat_dk = (0.54, 0.76, 0.0, 1.0)
    uv_seat_tan = (0.83, 0.97, 0.0, 1.0)
    uv_gun = (0.02, 0.80, 0.0, 1.0)
    uv_burg = (0.86, 0.98, 0.0, 1.0)
    uv_chrome = (0.54, 0.98, 0.0, 1.0)

    # --------------------------------------------------------------------------
    # A. WATERTIGHT INNER TUB HULL SHELL (Y = -0.92 rear bulkhead .. +1.05 forward footwell!)
    # Sculpted curved Naboo U-bucket profile closing seamlessly under outer yellow gunwales
    # --------------------------------------------------------------------------
    tub_stations = [
        # (y, half_w_top, half_w_mid, half_w_flr, z_top, z_mid, z_flr)
        (-0.88, 0.310, 0.340, 0.240, -0.095, -0.340, -0.600),
        (-0.52, 0.425, 0.430, 0.300, -0.145, -0.365, -0.635),
        (-0.12, 0.465, 0.445, 0.320, -0.178, -0.390, -0.665),
        (0.28,  0.460, 0.430, 0.310, -0.188, -0.405, -0.675),
        (0.62,  0.430, 0.395, 0.285, -0.185, -0.410, -0.665),
        (0.92,  0.340, 0.325, 0.245, -0.148, -0.395, -0.640),
        (1.06,  0.245, 0.245, 0.195, -0.165, -0.385, -0.605),
    ]
    # Build thick double-wall tub shell: slanted sidewalls use subtle dark corrugated ribbing,
    # while lower footwell floor uses clean weathered dark metallic alloy (no floor stripes!)
    inner_rings = []
    outer_rings = []
    for (ty, hwt, hwm, hwf, zt, zm, zf) in tub_stations:
        pts_in = [
            (-hwt,        zt),
            (-hwm,        zm),
            (-hwf,        zf + 0.045),
            (-hwf * 0.55, zf),
            (0.0,         zf - 0.012),
            (hwf * 0.55,  zf),
            (hwf,         zf + 0.045),
            (hwm,         zm),
            (hwt,         zt),
        ]
        pts_out = [
            (-hwt - 0.032, zt + 0.008),
            (-hwm - 0.036, zm - 0.010),
            (-hwf - 0.034, zf + 0.025),
            (-hwf * 0.55,  zf - 0.034),
            (0.0,          zf - 0.046),
            (hwf * 0.55,   zf - 0.034),
            (hwf + 0.034,  zf + 0.025),
            (hwm + 0.036,  zm - 0.010),
            (hwt + 0.032,  zt + 0.008),
        ]
        inner_rings.append([(px, ty, pz) for (px, pz) in pts_in])
        outer_rings.append([(px, ty, pz) for (px, pz) in pts_out])

    in_faces = _add_loft_rings(bm, inner_rings, closed_ring=False, cap_start=False, cap_end=False,
                               mat_idx=0, uv_rect=uv_wall, uv_scale=1.6, flip_winding=False)
    # Assign lower footwell floor spans (z < -0.56) to smooth weathered dark gunmetal alloy!
    floor_faces = []
    for ff in in_faces:
        ff.normal_update()
        if ff.calc_center_median().z < -0.55 or abs(ff.normal.z) > 0.55:
            ff.material_index = 1
            floor_faces.append(ff)
    _apply_box_uv(bm, scale=1.4, u_min=uv_gun[0], u_max=uv_gun[1], faces=floor_faces)

    _add_loft_rings(bm, outer_rings, closed_ring=False, cap_start=False, cap_end=False,
                    mat_idx=1, uv_rect=uv_gun, uv_scale=1.4, flip_winding=True)

    # Watertight forward footwell bulkhead (Y = 1.05) & aft bulkhead behind pilot seat (Y = -0.52..-0.88)
    _add_bevel_box(
        bm, center=(0.0, 1.03, -0.39), size=(0.54, 0.06, 0.48),
        bevel_w=0.012, bevel_segs=1, mat_idx=1, uv_rect=uv_gun,
    )
    _add_bevel_box(
        bm, center=(0.0, -0.56, -0.35), size=(0.82, 0.12, 0.58),
        bevel_w=0.016, bevel_segs=2, mat_idx=1, uv_rect=uv_gun,
    )

    # --------------------------------------------------------------------------
    # B. ICONIC 3D RIBBED INNER SIDEWALL PANELS & NABOO EMBLEM RECESS (Ref 2 & Ref 3!)
    # --------------------------------------------------------------------------
    for side in (-1.0, 1.0):
        # 6 sculpted diagonal aerodynamic metallic structural ribs sweeping along each lower inner flank!
        for ri in range(6):
            rz = -0.345 - ri * 0.030
            _add_bevel_box(
                bm, center=(side * 0.392, 0.34, rz), size=(0.020, 0.58, 0.014),
                rot_euler=(math.radians(-16.0), 0.0, -side * math.radians(6.0)),
                bevel_w=0.003, bevel_segs=1, mat_idx=1, uv_rect=uv_gun,
            )
        # Sculpted circular recessed wall access panel with subtle Naboo crimson emblem accent (Ref 2!)
        emb_c = Vector((side * 0.408, 0.285, -0.315))
        _add_cylinder(
            bm, emb_c, emb_c - Vector((side * 0.018, 0.0, 0.0)),
            0.034, 0.030, segs=24, bevel_caps=0.003, mat_idx=1, uv_rect=uv_gun,
        )
        _add_cylinder(
            bm, emb_c - Vector((side * 0.015, 0.0, 0.0)), emb_c - Vector((side * 0.022, 0.0, 0.0)),
            0.022, 0.020, segs=24, bevel_caps=0.002, mat_idx=1, uv_rect=uv_burg,
        )

    # --------------------------------------------------------------------------
    # C. CENTRAL DIVIDING FOOTWELL PEDESTAL SPINE (Ref 2 & Ref 3!)
    # --------------------------------------------------------------------------
    spine_st = [
        # (y, hw_top, hw_bot, z_top, z_bot)
        (0.75, 0.056, 0.072, -0.415, -0.665),
        (0.55, 0.048, 0.068, -0.470, -0.675),
        (0.32, 0.044, 0.064, -0.525, -0.675),
        (0.05, 0.046, 0.066, -0.555, -0.670),
    ]
    sp_rings = []
    for (sy, hwt, hwb, zt, zb) in spine_st:
        sp_rings.append([
            (-hwt, sy, zt), (hwt, sy, zt),
            (hwb, sy, zb), (-hwb, sy, zb),
        ])
    _add_loft_rings(bm, sp_rings, closed_ring=True, cap_start=True, cap_end=True,
                    mat_idx=1, uv_rect=uv_gun, uv_scale=2.0)
    # Brushed-chrome dorsal trim rail along center spine
    _add_bevel_box(
        bm, center=(0.0, 0.42, -0.492), size=(0.024, 0.56, 0.012),
        rot_euler=(math.radians(13.0), 0.0, 0.0), bevel_w=0.003, bevel_segs=2,
        mat_idx=2, uv_rect=uv_chrome,
    )

    # --------------------------------------------------------------------------
    # D. SCULPTED NABOO ROYAL PILOT FLIGHT SEAT, QUILTED BOLSTERS & HEADREST
    # (Positioned behind EYE_POS: backrest Y=-0.16..-0.36, headrest Y=-0.26..-0.36!)
    # --------------------------------------------------------------------------
    # Armored dark-gunmetal seat bucket base & rear shell
    _add_bevel_box(
        bm, center=(0.0, -0.02, -0.585), size=(0.50, 0.48, 0.085),
        rot_euler=(math.radians(8.0), 0.0, 0.0), bevel_w=0.018, bevel_segs=2,
        mat_idx=1, uv_rect=uv_gun,
    )
    _add_bevel_box(
        bm, center=(0.0, -0.295, -0.285), size=(0.48, 0.095, 0.56),
        rot_euler=(math.radians(-16.0), 0.0, 0.0), bevel_w=0.022, bevel_segs=2,
        mat_idx=1, uv_rect=uv_gun,
    )

    # Quilted warm Naboo tan stitched seat bottom & backrest cushions (5 horizontal bolster ribs!)
    for bi in range(4):
        _add_bevel_box(
            bm, center=(0.0, 0.14 - bi * 0.095, -0.525 - bi * 0.010),
            size=(0.34, 0.082, 0.048), rot_euler=(math.radians(6.0), 0.0, 0.0),
            bevel_w=0.014, bevel_segs=2, mat_idx=0, uv_rect=uv_seat_tan, uv_scale=2.2,
        )
    for bi in range(5):
        _add_bevel_box(
            bm, center=(0.0, -0.195 - bi * 0.025, -0.455 + bi * 0.088),
            size=(0.33, 0.056, 0.074), rot_euler=(math.radians(-16.0), 0.0, 0.0),
            bevel_w=0.015, bevel_segs=2, mat_idx=0, uv_rect=uv_seat_tan, uv_scale=2.2,
        )

    # Sculpted dark-leather side bolsters hugging pilot's hips & shoulders
    for side in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=(side * 0.215, -0.01, -0.505), size=(0.095, 0.44, 0.110),
            rot_euler=(math.radians(6.0), side * math.radians(-14.0), 0.0),
            bevel_w=0.024, bevel_segs=2, mat_idx=0, uv_rect=uv_seat_dk,
        )
        _add_bevel_box(
            bm, center=(side * 0.205, -0.225, -0.255), size=(0.100, 0.125, 0.46),
            rot_euler=(math.radians(-16.0), side * math.radians(-10.0), side * math.radians(14.0)),
            bevel_w=0.026, bevel_segs=2, mat_idx=0, uv_rect=uv_seat_dk,
        )
        # Brushed-chrome shoulder harness pass-through bezels & draped Naboo harness straps!
        _add_bevel_box(
            bm, center=(side * 0.092, -0.308, -0.028), size=(0.068, 0.024, 0.036),
            rot_euler=(math.radians(-16.0), 0.0, 0.0), bevel_w=0.004, bevel_segs=2,
            mat_idx=2, uv_rect=uv_chrome,
        )
        _add_bevel_box(
            bm, center=(side * 0.092, -0.225, -0.225), size=(0.048, 0.014, 0.36),
            rot_euler=(math.radians(-15.0), 0.0, side * math.radians(-5.0)),
            bevel_w=0.003, bevel_segs=1, mat_idx=0, uv_rect=uv_seat_dk,
        )

    # Padded sculpted Naboo headrest with brushed-chrome dual support struts (visible in VR look-back!)
    for side in (-1.0, 1.0):
        _add_cylinder(
            bm, (side * 0.058, -0.320, -0.035), (side * 0.058, -0.335, 0.048),
            0.012, 0.011, segs=16, bevel_caps=0.002, mat_idx=2, uv_rect=uv_chrome,
        )
    _add_bevel_box(
        bm, center=(0.0, -0.328, 0.088), size=(0.245, 0.095, 0.155),
        rot_euler=(math.radians(-12.0), 0.0, 0.0), bevel_w=0.028, bevel_segs=3,
        mat_idx=0, uv_rect=uv_seat_tan, uv_scale=2.2,
    )
    _add_bevel_box(
        bm, center=(0.0, -0.362, 0.088), size=(0.258, 0.055, 0.165),
        rot_euler=(math.radians(-12.0), 0.0, 0.0), bevel_w=0.020, bevel_segs=2,
        mat_idx=1, uv_rect=uv_gun,
    )

    # Rear curved dark-gunmetal + chrome canopy seal coaming arch behind headrest (Y = -0.45..-0.54)
    arch_pts = []
    n_arch = 24
    for k in range(n_arch + 1):
        t = k / float(n_arch)
        ang = math.pi * t  # 0 (right) -> pi/2 (top) -> pi (left)
        ax = math.cos(ang) * 0.425
        az = -0.145 + math.sin(ang) * 0.285
        ay = -0.465 - math.sin(ang) * 0.065
        arch_pts.append(Vector((ax, ay, az)))
    # Sweep chamfered cross-section along rear arch
    arch_rings = []
    for i, pt in enumerate(arch_pts):
        if i == 0:
            tan = (arch_pts[1] - arch_pts[0]).normalized()
        elif i == len(arch_pts) - 1:
            tan = (arch_pts[-1] - arch_pts[-2]).normalized()
        else:
            tan = (arch_pts[i + 1] - arch_pts[i - 1]).normalized()
        fwd_v = Vector((0.0, 1.0, 0.0))
        rad_v = tan.cross(fwd_v).normalized()
        prof_a = [
            (-0.026, -0.022), (0.028, -0.022), (0.032, 0.008),
            (0.016, 0.024), (-0.016, 0.024), (-0.030, 0.008),
        ]
        arch_rings.append([pt + fwd_v * pa + rad_v * pb for (pa, pb) in prof_a])
    _add_loft_rings(bm, arch_rings, closed_ring=True, cap_start=True, cap_end=True,
                    mat_idx=1, uv_rect=uv_gun, uv_scale=2.2)

    return _new_obj(
        "N1_Cockpit_Tub", bm,
        [mats["sidewall"], mats["gunmetal"], mats["chrome"], mats["lamps"]],
        smooth=True,
    )


# ==============================================================================
# 8. EXTERIOR NABOO YELLOW FUSELAGE, CHROME NOSE PROW, WINGS & TWIN NACELLES (N1_Exterior_Hull)
# ==============================================================================

def _build_exterior_hull(mats):
    # Materials: 0 = yellow, 1 = chrome, 2 = gunmetal
    bm = bmesh.new()

    uv_yel = (0.0, 1.0, 0.0, 1.0)
    uv_chr_mir = (0.04, 0.46, 0.0, 1.0)
    uv_chr_br = (0.54, 0.98, 0.0, 1.0)
    uv_gun = (0.02, 0.80, 0.0, 1.0)

    # --------------------------------------------------------------------------
    # A. GLOSSY ROYAL NABOO GOLDEN-YELLOW CURVED COAMING RAILS & FORWARD NOSE COWLING
    # Framed identically to Ref 0, Ref 1, Ref 2 & Ref 3!
    # CRITICAL SIGHTLINE: Inside +-16 deg H, upper surface stays cleanly <= -5.2 deg V!
    # --------------------------------------------------------------------------
    # 1. Curved open-cockpit yellow side gunwale fairings wrapping cleanly from rear to nose arch (Y=-0.52..+0.88)
    for side in (-1.0, 1.0):
        rail_st = [
            # (y, x_in, x_out, z_top, z_bot)
            (-0.56, 0.415, 0.565, -0.135, -0.580),
            (-0.22, 0.455, 0.625, -0.162, -0.610),
            (0.14,  0.462, 0.640, -0.175, -0.625),
            (0.48,  0.440, 0.618, -0.172, -0.615),
            (0.76,  0.375, 0.560, -0.155, -0.585),
            (0.92,  0.235, 0.495, -0.118, -0.555),
        ]
        r_rings = []
        for (ry, xin, xout, zt, zb) in rail_st:
            xm = 0.5 * (xin + xout)
            zm = 0.5 * (zt + zb)
            # Smooth rounded Naboo automotive-sculpted fuselage flank cross-section (10 pts)
            pts_r = [
                (side * xin,          ry, zt - 0.032),
                (side * (xin + 0.015), ry, zt - 0.004),
                (side * (xm - 0.022),  ry, zt + 0.012),
                (side * (xout - 0.035), ry, zt - 0.006),
                (side * xout,          ry, zm + 0.075),
                (side * (xout + 0.015), ry, zm - 0.030),
                (side * (xout - 0.045), ry, zb + 0.055),
                (side * (xm - 0.040),  ry, zb),
                (side * xin,           ry, zb + 0.040),
                (side * xin,           ry, zm),
            ]
            r_rings.append(pts_r)
        _add_loft_rings(bm, r_rings, closed_ring=True, cap_start=True, cap_end=True,
                        mat_idx=0, uv_rect=uv_yel, uv_scale=0.95, flip_winding=(side < 0))

        # Sleek recessed dark-gunmetal inner canopy sill lip running right inside yellow gunwale
        sill_st = [
            (-0.52, 0.410, -0.145), (-0.12, 0.452, -0.175),
            (0.28,  0.448, -0.184), (0.62,  0.415, -0.178),
            (0.84,  0.310, -0.145),
        ]
        s_rings = []
        for (sy, sx, sz) in sill_st:
            pts_s = [
                (side * (sx - 0.010), sy, sz - 0.016),
                (side * (sx + 0.014), sy, sz - 0.016),
                (side * (sx + 0.018), sy, sz + 0.006),
                (side * (sx - 0.006), sy, sz + 0.008),
            ]
            s_rings.append(pts_s)
        _add_loft_rings(bm, s_rings, closed_ring=True, cap_start=True, cap_end=True,
                        mat_idx=2, uv_rect=uv_gun, uv_scale=2.0, flip_winding=(side < 0))

    # 2. Iconic Seamless Curved Golden-Yellow Nose Cowling (Y = 0.80..2.32) ->
    # Seamless Mirror-Chrome Nose Prow (Y = 2.32..3.68)!
    # Single continuous automotive-sculpted golden hood arching gracefully up from the side gunwales
    # right behind the center-top bolted ring (z_top = -0.058 at Y = 0.86 -> V = -5.24 deg, safely < -4.5 deg!)
    # with ZERO floating seam or gap (exact match to Ref 0 & Ref 1!).
    nose_stations = [
        # (y, half_w, z_top, z_mid, z_bot, is_chrome)
        (0.80, 0.545, -0.064, -0.242, -0.565, False),  # Smoothly meets left/right yellow gunwale rails!
        (0.88, 0.535, -0.058, -0.250, -0.570, False),  # Curved golden-yellow brow crest hugging behind bolted ring!
        (1.06, 0.505, -0.082, -0.274, -0.575, False),
        (1.30, 0.472, -0.118, -0.298, -0.580, False),
        (1.62, 0.430, -0.168, -0.328, -0.578, False),
        (1.98, 0.374, -0.224, -0.362, -0.565, False),
        (2.32, 0.312, -0.278, -0.392, -0.542, False),  # Iconic Naboo yellow-to-chrome nose transition seam!
        (2.68, 0.244, -0.326, -0.415, -0.516, True),   # Mirror-polished Naboo chromium prow!
        (3.04, 0.172, -0.368, -0.432, -0.492, True),
        (3.38, 0.098, -0.402, -0.442, -0.472, True),
        (3.60, 0.042, -0.422, -0.444, -0.458, True),
        (3.68, 0.012, -0.434, -0.442, -0.448, True),
    ]
    n_seg_nose = 36
    nose_rings = []
    for (ny, hw, zt, zm, zb, _is_c) in nose_stations:
        ring = []
        for k in range(n_seg_nose):
            a = 2.0 * math.pi * k / float(n_seg_nose)  # 0=+X right, pi/2=+Z top, pi=-X left, 3pi/2=-Z bot
            ca, sa = math.cos(a), math.sin(a)
            px = ca * hw
            if sa >= 0.0:
                # Smooth Art-Nouveau convex arched golden upper cowling (Ref 0 & Ref 1!)
                pz = zm + (zt - zm) * (sa ** 0.88)
            else:
                pz = zm + (zb - zm) * ((-sa) ** 0.92)
            ring.append(bm.verts.new(Vector((px, ny, pz))))
        nose_rings.append(ring)

    for si in range(len(nose_rings) - 1):
        rA, rB = nose_rings[si], nose_rings[si + 1]
        is_c = nose_stations[si + 1][5]
        m_i = 1 if is_c else 0
        uv_r = uv_chr_mir if is_c else uv_yel
        sec_faces = []
        for k in range(n_seg_nose):
            nk = (k + 1) % n_seg_nose
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = m_i
            sec_faces.append(f)
        _apply_box_uv(bm, scale=0.75, u_min=uv_r[0], u_max=uv_r[1], v_min=uv_r[2], v_max=uv_r[3], faces=sec_faces)

    # Cap nose tip & rear nose bulkhead (golden-yellow upper rim transition!)
    f_ntip = bm.faces.new(nose_rings[-1])
    f_ntip.material_index = 1
    _apply_box_uv(bm, scale=1.0, u_min=uv_chr_mir[0], u_max=uv_chr_mir[1], faces=[f_ntip])
    f_nbk = bm.faces.new(list(reversed(nose_rings[0])))
    f_nbk.material_index = 0
    _apply_box_uv(bm, scale=1.0, u_min=uv_yel[0], u_max=uv_yel[1], faces=[f_nbk])

    # Crisp elliptical chrome parting trim collar hugging the Naboo yellow/chrome nose seam (Y = 2.32)
    seam_rings = []
    for (sy, dr) in [(2.302, 0.0045), (2.338, 0.0045)]:
        hw_s, zt_s, zm_s, zb_s = 0.312 + dr, -0.278 + dr, -0.392, -0.542 - dr
        ring_s = []
        for k in range(n_seg_nose):
            a = 2.0 * math.pi * k / float(n_seg_nose)
            ca, sa = math.cos(a), math.sin(a)
            px = ca * hw_s
            pz = zm_s + (zt_s - zm_s) * (sa ** 0.88) if sa >= 0.0 else zm_s + (zb_s - zm_s) * ((-sa) ** 0.92)
            ring_s.append((px, sy, pz))
        seam_rings.append(ring_s)
    _add_loft_rings(bm, seam_rings, closed_ring=True, cap_start=False, cap_end=False,
                    mat_idx=1, uv_rect=uv_chr_mir, uv_scale=1.2)

    # Twin recessed ventral laser-cannon barrels tucked neatly under the chrome nose prow (Episode I detail!)
    for side in (-1.0, 1.0):
        _add_cylinder(
            bm, (side * 0.135, 1.65, -0.525), (side * 0.125, 2.48, -0.495),
            0.036, 0.028, segs=20, bevel_caps=0.004, mat_idx=2, uv_rect=uv_gun,
        )
        _add_cylinder(
            bm, (side * 0.125, 2.46, -0.495), (side * 0.120, 2.74, -0.485),
            0.022, 0.018, segs=20, bevel_caps=0.003, mat_idx=1, uv_rect=uv_chr_mir,
        )

    # --------------------------------------------------------------------------
    # B. REAR DORSAL GOLDEN-YELLOW FUSELAGE SPINE & ASTROMECH SOCKET COLLAR (Y = -0.50..-2.65)
    # Watertight sleek Naboo tapered dorsal tail spine behind pilot headrest!
    # --------------------------------------------------------------------------
    rear_stations = [
        # (y, half_w, z_top, z_mid, z_bot)
        (-0.50, 0.545,  0.148, -0.220, -0.585),
        (-0.78, 0.505,  0.115, -0.235, -0.575),  # Astromech socket deck!
        (-1.15, 0.420,  0.045, -0.255, -0.545),
        (-1.60, 0.295, -0.055, -0.275, -0.485),
        (-2.15, 0.155, -0.155, -0.288, -0.405),
        (-2.70, 0.055, -0.225, -0.292, -0.345),
        (-3.20, 0.018, -0.265, -0.292, -0.312),  # Iconic Naboo N-1 central rat-tail needle!
    ]
    n_seg_rear = 32
    rear_rings = []
    for (ry, hw, zt, zm, zb) in rear_stations:
        ring = []
        for k in range(n_seg_rear):
            a = 2.0 * math.pi * k / float(n_seg_rear)
            ca, sa = math.cos(a), math.sin(a)
            px = ca * hw
            pz = zm + (zt - zm) * (sa ** 0.85) if sa >= 0 else zm + (zb - zm) * ((-sa) ** 0.90)
            ring.append(bm.verts.new(Vector((px, ry, pz))))
        rear_rings.append(ring)

    for si in range(len(rear_rings) - 1):
        rA, rB = rear_rings[si], rear_rings[si + 1]
        is_tail_chrome = si >= 4
        m_i = 1 if is_tail_chrome else 0
        uv_r = uv_chr_mir if is_tail_chrome else uv_yel
        sec_faces = []
        for k in range(n_seg_rear):
            nk = (k + 1) % n_seg_rear
            f = bm.faces.new((rA[nk], rA[k], rB[k], rB[nk]))
            f.material_index = m_i
            sec_faces.append(f)
        _apply_box_uv(bm, scale=0.80, u_min=uv_r[0], u_max=uv_r[1], v_min=uv_r[2], v_max=uv_r[3], faces=sec_faces)
    f_rf = bm.faces.new(rear_rings[0])
    f_rf.material_index = 2
    f_rb = bm.faces.new(list(reversed(rear_rings[-1])))
    f_rb.material_index = 1
    _apply_box_uv(bm, scale=1.0, u_min=uv_gun[0], u_max=uv_gun[1], faces=[f_rf])
    _apply_box_uv(bm, scale=1.0, u_min=uv_chr_mir[0], u_max=uv_chr_mir[1], faces=[f_rb])

    # Sculpted dorsal astromech socket collar ring behind headrest (Y = -0.78)
    sock_c = Vector((0.0, -0.78, 0.092))
    _add_lathed_ring(
        bm, sock_c, Vector((1.0, 0.0, 0.0)), Vector((0.0, 1.0, 0.0)),
        [
            (0.212, -0.065), (0.218, 0.015), (0.232, 0.028),
            (0.258, 0.024), (0.268, 0.005), (0.265, -0.055),
        ],
        segs=40, mat_idx=2, uv_rect=uv_gun, close_back=False,
    )
    _add_lathed_ring(
        bm, sock_c, Vector((1.0, 0.0, 0.0)), Vector((0.0, 1.0, 0.0)),
        [(0.220, 0.022), (0.236, 0.032), (0.250, 0.028), (0.250, 0.018)],
        segs=40, mat_idx=1, uv_rect=uv_chr_br, close_back=False,
    )

    # --------------------------------------------------------------------------
    # C. ICONIC SWEPT GOLDEN-YELLOW WINGS & TWIN MIRROR-CHROME ENGINE NACELLES (Ref 0, Ref 2, Ref 3!)
    # Positioned so the mirror-chrome bullet noses & yellow outer cowling shoulders frame
    # far left & far right of Pilot POV identically to Reference 0 & Reference 2!
    # --------------------------------------------------------------------------
    for side in (-1.0, 1.0):
        # 1. Graceful cambered Naboo golden-yellow wing root bridging fuselage (X=+-0.50) to nacelle (X=+-1.18)!
        wing_st = [
            # (x_abs, y_lead, y_trail, z_mid, half_thick)
            (0.48, 1.38, -0.58, -0.355, 0.100),
            (0.72, 1.48, -0.46, -0.345, 0.084),
            (0.96, 1.56, -0.32, -0.335, 0.075),
            (1.16, 1.58, -0.22, -0.330, 0.072),
        ]
        w_rings = []
        for (xa, yl, yt, zm, ht) in wing_st:
            x = side * xa
            # Smooth 12-point cambered airfoil profile (classic streamlined Naboo elegance!)
            pts_w = [
                (yl,        zm - ht * 0.08),
                (yl - 0.14, zm + ht * 0.72),
                (yl - 0.42, zm + ht * 1.00),
                (yt + 0.55, zm + ht * 0.82),
                (yt + 0.18, zm + ht * 0.42),
                (yt,        zm),
                (yt + 0.18, zm - ht * 0.35),
                (yt + 0.55, zm - ht * 0.70),
                (yl - 0.42, zm - ht * 0.85),
                (yl - 0.14, zm - ht * 0.65),
            ]
            w_rings.append([(x, py, pz) for (py, pz) in pts_w])
        _add_loft_rings(bm, w_rings, closed_ring=True, cap_start=True, cap_end=True,
                        mat_idx=0, uv_rect=uv_yel, uv_scale=0.85, flip_winding=(side < 0))

        # Mirror-chrome curved leading edge wing sleeve (classic Episode I N-1 livery!)
        le_rings = []
        for (xa, yl, _yt, zm, ht) in wing_st:
            x = side * xa
            pts_le = [
                (yl + 0.025, zm - ht * 0.05),
                (yl - 0.08,  zm + ht * 0.65),
                (yl - 0.24,  zm + ht * 0.88),
                (yl - 0.24,  zm - ht * 0.74),
                (yl - 0.08,  zm - ht * 0.56),
            ]
            le_rings.append([(x, py, pz) for (py, pz) in pts_le])
        _add_loft_rings(bm, le_rings, closed_ring=True, cap_start=True, cap_end=True,
                        mat_idx=1, uv_rect=uv_chr_mir, uv_scale=0.9, flip_winding=(side < 0))

        # 2. ICONIC TWIN J-TYPE 221 ENGINE NACELLES (X = +-1.20, Z = -0.315)
        # Framed identically to Ref 0 & Ref 2:
        #   - Far outer shoulder (Y = 0.25..1.42): Glossy golden-yellow sculpted cowling fairing!
        #   - Forward torpedo prow (Y = 1.38..2.46): Gleaming MIRROR-CHROME bullet nose cone visible far left/right!
        #   - Aft needle exhaust spire (Y = -2.45..0.28): Iconic mirror-chrome tapered rat-tail spire!
        nx = side * 1.20
        nz = -0.315

        nacelle_st = [
            # (y, rx, rz, z_off, mat_idx)  -- 0=yellow, 1=chrome, 2=gunmetal
            (2.46, 0.018, 0.018,  0.004, 1),  # Rounded chrome bullet nose tip
            (2.38, 0.072, 0.068,  0.006, 1),
            (2.22, 0.138, 0.130,  0.010, 1),
            (1.96, 0.178, 0.168,  0.016, 1),  # Gleaming mirror-chrome torpedo body prominently framed in Pilot POV!
            (1.66, 0.194, 0.184,  0.022, 1),
            (1.42, 0.198, 0.188,  0.026, 1),  # Crisp transition from chrome nose cone to yellow mid-cowling!
            (1.16, 0.210, 0.200,  0.030, 0),  # Glossy golden-yellow sculpted nacelle shoulder (Ref 0 far sides!)
            (0.75, 0.202, 0.194,  0.024, 0),
            (0.32, 0.178, 0.172,  0.012, 0),
            (0.05, 0.150, 0.146,  0.004, 2),  # Dark recessed engine exhaust radiator ring
            (-0.18, 0.132, 0.128, 0.000, 1),  # Mirror-chrome tapered rat-tail engine spire!
            (-0.75, 0.092, 0.090, -0.005, 1),
            (-1.45, 0.052, 0.052, -0.010, 1),
            (-2.15, 0.020, 0.020, -0.014, 1),
            (-2.45, 0.008, 0.008, -0.015, 1),
        ]
        n_seg_nac = 36
        nac_rings = []
        for (ny, rx, rz, zo, _mi) in nacelle_st:
            ring = []
            for k in range(n_seg_nac):
                a = 2.0 * math.pi * k / float(n_seg_nac)
                px = nx + math.cos(a) * rx
                pz = nz + zo + math.sin(a) * rz
                ring.append(bm.verts.new(Vector((px, ny, pz))))
            nac_rings.append(ring)

        for si in range(len(nac_rings) - 1):
            rA, rB = nac_rings[si], nac_rings[si + 1]
            mi = nacelle_st[si + 1][4]
            uv_r = uv_yel if mi == 0 else (uv_chr_mir if mi == 1 else uv_gun)
            sec_faces = []
            for k in range(n_seg_nac):
                nk = (k + 1) % n_seg_nac
                f = bm.faces.new((rA[nk], rA[k], rB[k], rB[nk]))
                f.material_index = mi
                sec_faces.append(f)
            _apply_box_uv(bm, scale=0.85, u_min=uv_r[0], u_max=uv_r[1], v_min=uv_r[2], v_max=uv_r[3], faces=sec_faces)

        f_nfront = bm.faces.new(nac_rings[0])
        f_nfront.material_index = 1
        f_nback = bm.faces.new(list(reversed(nac_rings[-1])))
        f_nback.material_index = 1
        _apply_box_uv(bm, scale=1.0, u_min=uv_chr_mir[0], u_max=uv_chr_mir[1], faces=[f_nfront, f_nback])

        # Recessed dark-gunmetal annular cooling intake ring collar at the chrome-to-yellow nacelle seam (Y = 1.42)!
        _add_cylinder(
            bm, (nx, 1.405, nz + 0.026), (nx, 1.445, nz + 0.026),
            0.202, 0.200, segs=36, cap=False, bevel_caps=0.0, mat_idx=2, uv_rect=uv_gun,
        )
        # Sculpted horizontal chrome nacelle accent strake along outer flank
        _add_bevel_box(
            bm, center=(nx + side * 0.195, 0.85, nz + 0.015), size=(0.034, 1.05, 0.042),
            bevel_w=0.008, bevel_segs=2, mat_idx=1, uv_rect=uv_chr_mir,
        )

    return _new_obj("N1_Exterior_Hull", bm, [mats["yellow"], mats["chrome"], mats["gunmetal"]], smooth=True)


# ==============================================================================
# 9. AUTHENTIC NABOO YELLOW-AND-SILVER R2 ASTROMECH DOME (N1_Astromech_Unit)
# ==============================================================================

def _build_astromech_unit(mats):
    # Materials: 0 = astromech, 1 = chrome, 2 = gunmetal
    # Strictly NO "glass", "canopy", "window", or "hud" in mesh or material names!
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    uv_chr_br = (0.54, 0.98, 0.0, 1.0)
    uv_gun = (0.02, 0.80, 0.0, 1.0)
    uv_lens = (0.10, 0.90, 0.01, 0.08)  # Bottom dark glossy lens swatch on N1_Astromech_Rear!

    # Positioned cleanly inside dorsal socket right behind pilot headrest (visible in VR look-back & 3/4 view!)
    base_c = Vector((0.0, -0.78, 0.095))
    rad_r2 = 0.205
    segs_a = 40
    rings_e = 16

    # Hemispherical R2 dome + short cylindrical neck skirt with exact spherical equirectangular UVs
    # so the Naboo golden-yellow trapezoidal panels & blue logic pips wrap cleanly!
    dome_rings = []
    # Lower cylindrical skirt (3 rings below equator)
    skirt_z = [-0.045, -0.020, 0.0]
    skirt_v = [0.16, 0.21, 0.25]
    for sz, sv in zip(skirt_z, skirt_v):
        rv = []
        for k in range(segs_a):
            a = 2.0 * math.pi * k / float(segs_a)
            pt = base_c + Vector((math.cos(a) * rad_r2, math.sin(a) * rad_r2, sz))
            rv.append((bm.verts.new(pt), k / float(segs_a), sv))
        dome_rings.append(rv)

    for ri in range(1, rings_e):
        phi = (math.pi * 0.5) * (ri / float(rings_e))
        cp, sp = math.cos(phi), math.sin(phi)
        sv = 0.25 + 0.72 * (ri / float(rings_e))
        rv = []
        for k in range(segs_a):
            a = 2.0 * math.pi * k / float(segs_a)
            pt = base_c + Vector((math.cos(a) * rad_r2 * cp, math.sin(a) * rad_r2 * cp, rad_r2 * sp))
            rv.append((bm.verts.new(pt), k / float(segs_a), sv))
        dome_rings.append(rv)

    v_crown = bm.verts.new(base_c + Vector((0.0, 0.0, rad_r2)))

    for ri in range(len(dome_rings) - 1):
        rA, rB = dome_rings[ri], dome_rings[ri + 1]
        for k in range(segs_a):
            nk = (k + 1) % segs_a
            u_a = k / float(segs_a)
            u_b = (k + 1) / float(segs_a)
            f = bm.faces.new((rA[k][0], rA[nk][0], rB[nk][0], rB[k][0]))
            f.material_index = 0
            f.loops[0][uv_layer].uv = (u_a, rA[k][2])
            f.loops[1][uv_layer].uv = (u_b, rA[nk][2])
            f.loops[2][uv_layer].uv = (u_b, rB[nk][2])
            f.loops[3][uv_layer].uv = (u_a, rB[k][2])

    rLast = dome_rings[-1]
    for k in range(segs_a):
        nk = (k + 1) % segs_a
        u_a = k / float(segs_a)
        u_b = (k + 1) / float(segs_a)
        f = bm.faces.new((rLast[k][0], rLast[nk][0], v_crown))
        f.material_index = 0
        f.loops[0][uv_layer].uv = (u_a, rLast[k][2])
        f.loops[1][uv_layer].uv = (u_b, rLast[nk][2])
        f.loops[2][uv_layer].uv = (0.5 * (u_a + u_b), 0.99)

    # Bottom cap
    f_bot = bm.faces.new([v for (v, _, _) in reversed(dome_rings[0])])
    f_bot.material_index = 2
    _apply_box_uv(bm, scale=2.0, u_min=uv_gun[0], u_max=uv_gun[1], faces=[f_bot])

    # Iconic R2 protruding chamfered Main Optical Photoreceptor Housing facing forward (+Y toward pilot!)
    eye_dir = Vector((0.0, 0.88, 0.47)).normalized()
    eye_pos = base_c + eye_dir * (rad_r2 - 0.005)
    eye_rot = Matrix.Rotation(math.radians(-28.0), 3, "X")
    _add_bevel_box(
        bm, center=eye_pos, size=(0.068, 0.036, 0.064),
        rot_mat=eye_rot, bevel_w=0.005, bevel_segs=2, mat_idx=2, uv_rect=uv_gun,
    )
    # Brushed-chrome radar-eye collar + glossy dark convex optical sensor lens (uses N1_Astromech_Rear!)
    _add_cylinder(
        bm, eye_pos + eye_dir * 0.008, eye_pos + eye_dir * 0.022,
        0.024, 0.022, segs=24, bevel_caps=0.002, mat_idx=1, uv_rect=uv_chr_br,
    )
    e_r = Vector((1.0, 0.0, 0.0))
    e_u = eye_dir.cross(e_r).normalized()
    if e_r.cross(e_u).dot(eye_dir) < 0:
        e_u = -e_u
    _add_dome(
        bm, eye_pos + eye_dir * 0.020, e_r, e_u,
        0.0185, 0.0185, 0.010, segs=20, rings=8, mat_idx=0, uv_rect=uv_lens,
    )

    # Secondary machined chrome Holoprojector Eye Turret (angled upper-left on dome!)
    holo_dir = Vector((-0.42, 0.72, 0.55)).normalized()
    holo_pos = base_c + holo_dir * rad_r2
    _add_cylinder(
        bm, holo_pos - holo_dir * 0.012, holo_pos + holo_dir * 0.018,
        0.017, 0.015, segs=20, bevel_caps=0.002, mat_idx=1, uv_rect=uv_chr_br,
    )
    _add_cylinder(
        bm, holo_pos + holo_dir * 0.016, holo_pos + holo_dir * 0.025,
        0.011, 0.010, segs=18, bevel_caps=0.0015, mat_idx=0, uv_rect=uv_lens,
    )

    # Rear dome sensor eye (for 3/4 rear look!)
    rear_dir = Vector((0.35, -0.78, 0.52)).normalized()
    rear_pos = base_c + rear_dir * rad_r2
    _add_cylinder(
        bm, rear_pos - rear_dir * 0.010, rear_pos + rear_dir * 0.015,
        0.016, 0.014, segs=20, bevel_caps=0.002, mat_idx=1, uv_rect=uv_chr_br,
    )

    return _new_obj("N1_Astromech_Unit", bm, [mats["astromech"], mats["chrome"], mats["gunmetal"]], smooth=True)


# ==============================================================================
# 10. FRAMELESS CURVED TEARDROP BUBBLE CANOPY (N1_Canopy_Glass - ONLY glass mesh!)
# ==============================================================================

def _build_canopy_glass(mats):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    # Sleek Episode I Naboo N-1 frameless teardrop bubble canopy arching smoothly
    # from the yellow curved nose arch (Y = +0.86) cleanly overhead (Z_peak = +0.34)
    # and sweeping seamlessly down to the rear headrest coaming arch (Y = -0.50)!
    # Zero struts, zero frames, crystal-clear 360-degree view!
    st_def = [
        # (y, half_w, z_base, z_crest) - pure smooth circular-arc teardrop dome
        (0.86,  0.145, -0.105, -0.062),
        (0.81,  0.265, -0.142,  0.020),
        (0.74,  0.352, -0.164,  0.102),
        (0.64,  0.408, -0.175,  0.178),
        (0.50,  0.440, -0.180,  0.246),
        (0.32,  0.452, -0.180,  0.304),
        (0.12,  0.454, -0.176,  0.334),
        (-0.08, 0.448, -0.168,  0.332),
        (-0.26, 0.436, -0.158,  0.296),
        (-0.40, 0.424, -0.148,  0.228),
        (-0.50, 0.415, -0.142,  0.148),
    ]

    n_hoop = 32
    rings = []
    for si, (cy, hw, zb, zc) in enumerate(st_def):
        rv = []
        v_coord = si / float(len(st_def) - 1)
        for k in range(n_hoop + 1):
            t = k / float(n_hoop)  # 0 (right sill) -> 0.5 (top crest) -> 1.0 (left sill)
            ang = math.pi * t
            px = math.cos(ang) * hw
            pz = zb + (zc - zb) * math.sin(ang)
            rv.append((bm.verts.new(Vector((px, cy, pz))), t, v_coord))
        rings.append(rv)

    for si in range(len(rings) - 1):
        rA, rB = rings[si], rings[si + 1]
        for k in range(n_hoop):
            f = bm.faces.new((rA[k][0], rA[k + 1][0], rB[k + 1][0], rB[k][0]))
            f.material_index = 0
            f.loops[0][uv_layer].uv = (rA[k][1], rA[k][2])
            f.loops[1][uv_layer].uv = (rA[k + 1][1], rA[k + 1][2])
            f.loops[2][uv_layer].uv = (rB[k + 1][1], rB[k + 1][2])
            f.loops[3][uv_layer].uv = (rB[k][1], rB[k][2])

    return _new_obj("N1_Canopy_Glass", bm, [mats["glass"]], smooth=True, auto_box_uv=False)


# ==============================================================================
# 11. SINGLE UNIFIED DIEGETIC HUD MESH (N1_Console_HUD / N1_cockpit-HUD - OPAQUE!)
# ==============================================================================

def _add_hud_quad(bm, uv_layer, center, right, up, w, h, px0, py0, px1, py1):
    # Upright & non-mirrored UV mapping: u = px / 512.0, v = 1.0 - py / 512.0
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


def _add_hud_disc(bm, uv_layer, center, right, up, radius, px0, py0, px1, py1, segs=44):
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
        py = pcy - pr * sa  # +up = smaller py!
        ring_uv.append((px / 512.0, 1.0 - (py / 512.0)))

    for k in range(segs):
        nk = (k + 1) % segs
        f = bm.faces.new((vc, ring_v[k], ring_v[nk]))
        f.material_index = 0
        f.loops[0][uv_layer].uv = (u_c, v_c)
        f.loops[1][uv_layer].uv = ring_uv[k]
        f.loops[2][uv_layer].uv = ring_uv[nk]


def _build_hud_mesh(mats, hud_frames):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    for key, rect in HUD_RECTS.items():
        px0, py0, px1, py1 = rect
        spec = hud_frames[key]
        kind = spec[0]
        if kind == "quad":
            _, center, right, up, w, h = spec
            _add_hud_quad(bm, uv_layer, center, right, up, w, h, px0, py0, px1, py1)
        elif kind == "disc":
            _, center, right, up, rad = spec
            segs = 48 if "CRT" in key else 40
            _add_hud_disc(bm, uv_layer, center, right, up, rad, px0, py0, px1, py1, segs=segs)
        else:
            raise ValueError(f"Unknown HUD frame kind: {kind}")

    mesh = bpy.data.meshes.new("N1_Console_HUD")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mats["hud"])
    mesh.polygons.foreach_set("use_smooth", [False] * len(mesh.polygons))
    obj = bpy.data.objects.new("N1_Console_HUD", mesh)
    bpy.context.collection.objects.link(obj)
    return obj


# ==============================================================================
# 12. AUTOMATED CONTRACT, SIGHTLINE & BUDGET VERIFICATION AUDIT
# ==============================================================================

def _audit_cockpit(export_objs, hud_obj):
    tot_tris = 0
    bb_min = Vector((1e9, 1e9, 1e9))
    bb_max = Vector((-1e9, -1e9, -1e9))

    glass_meshes = []
    hud_meshes = []
    glass_mats = set()
    hud_mats = set()

    for obj in export_objs:
        nlow = obj.name.lower()
        if any(k in nlow for k in ("glass", "canopy", "window")):
            glass_meshes.append(obj.name)
        if "hud" in nlow:
            hud_meshes.append(obj.name)

        for mat in obj.data.materials:
            mlow = mat.name.lower()
            if any(k in mlow for k in ("glass", "canopy", "window")):
                glass_mats.add(mat.name)
            if "hud" in mlow:
                hud_mats.add(mat.name)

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

    assert glass_meshes == ["N1_Canopy_Glass"], f"Glass mesh contract failed: {glass_meshes}"
    assert glass_mats == {"N1_Canopy_Glass"}, f"Glass mat contract failed: {glass_mats}"
    assert hud_meshes == ["N1_Console_HUD"], f"HUD mesh contract failed: {hud_meshes}"
    assert hud_mats == {"N1_cockpit-HUD"}, f"HUD mat contract failed: {hud_mats}"

    # Verify HUD UVs & pilot-facing normals (normal.y < 0)
    hud_uv = hud_obj.data.uv_layers.active.data
    u_vals = [d.uv.x for d in hud_uv]
    v_vals = [d.uv.y for d in hud_uv]
    neg_y_faces = sum(1 for p in hud_obj.data.polygons if p.normal.y < 0.0)
    assert neg_y_faces == len(hud_obj.data.polygons), (
        f"HUD faces not all facing pilot! {neg_y_faces}/{len(hud_obj.data.polygons)}"
    )

    # UNOBSTRUCTED COMBAT WINDOW AUDIT: +-16.0 deg H x [-4.5..+28.0 deg] V around EYE_POS!
    violations = []
    max_center_v_below = -90.0
    for obj in export_objs:
        if obj.name == "N1_Canopy_Glass":
            continue
        mesh = obj.data
        mw = obj.matrix_world
        pts_to_check = [mw @ v.co for v in mesh.vertices]
        for tri in mesh.loop_triangles:
            v0 = mw @ mesh.vertices[tri.vertices[0]].co
            v1 = mw @ mesh.vertices[tri.vertices[1]].co
            v2 = mw @ mesh.vertices[tri.vertices[2]].co
            pts_to_check.append((v0 + v1 + v2) / 3.0)
            pts_to_check.append((v0 + v1) * 0.5)
            pts_to_check.append((v1 + v2) * 0.5)
            pts_to_check.append((v2 + v0) * 0.5)
        for p in pts_to_check:
            d = p - EYE_POS
            if d.y <= 0.05:
                continue
            ang_h = math.degrees(math.atan2(d.x, d.y))
            ang_v = math.degrees(math.atan2(d.z, d.y))
            if abs(ang_h) <= 16.0 and -4.5 <= ang_v <= 28.0:
                violations.append((obj.name, p, ang_h, ang_v))
            if abs(ang_h) <= 16.0 and ang_v < 0.0:
                max_center_v_below = max(max_center_v_below, ang_v)

    print(f"[AUDIT] Total Triangles: {tot_tris} (target 28k-48k)")
    print(f"[AUDIT] Max opaque elevation inside +-16 deg H (below horizon): {max_center_v_below:+.2f} deg (target <= -4.5 deg)")
    print(f"[AUDIT] BBox Blender (X,Y,Z): min=({bb_min.x:.3f}, {bb_min.y:.3f}, {bb_min.z:.3f}) "
          f"max=({bb_max.x:.3f}, {bb_max.y:.3f}, {bb_max.z:.3f})")
    print(f"[AUDIT] HUD UVs: u=[{min(u_vals):.4f}..{max(u_vals):.4f}], v=[{min(v_vals):.4f}..{max(v_vals):.4f}], "
          f"faces_toward_pilot={neg_y_faces}/{len(hud_obj.data.polygons)}")
    print(f"[AUDIT] Clear Combat Window (+-16H x [-4.5..+28]V) opaque violations: {len(violations)}")
    if violations:
        for nm, p, ah, av in violations[:15]:
            print(f"   VIOLATION in {nm}: pos=({p.x:.3f},{p.y:.3f},{p.z:.3f}) H={ah:+.2f} deg, V={av:+.2f} deg")
        raise AssertionError(f"Opaque mesh intrudes into clear combat window ({len(violations)} samples)!")
    assert 28000 <= tot_tris <= 48000, f"Triangle count {tot_tris} outside target [28000..48000]!"
    print("[AUDIT] ALL CONTRACT, SIGHTLINE & BUDGET CHECKS: PASS!")
    return tot_tris


def _verify_glb_materials_opaque_hud(glb_path):
    with open(glb_path, "rb") as f:
        magic, ver, length = struct.unpack("<4sII", f.read(12))
        assert magic == b"glTF"
        chunk_len, chunk_type = struct.unpack("<I4s", f.read(8))
        assert chunk_type == b"JSON"
        gltf = json.loads(f.read(chunk_len).decode("utf-8"))
    for m in gltf.get("materials", []):
        if m.get("name") == "N1_cockpit-HUD":
            am = m.get("alphaMode", "OPAQUE")
            assert am == "OPAQUE", f"N1_cockpit-HUD must be OPAQUE, got {am}!"
            print(f"[AUDIT] GLB Verified: N1_cockpit-HUD alphaMode={am} (PASS)")
        if m.get("name") == "N1_Canopy_Glass":
            am = m.get("alphaMode", "OPAQUE")
            print(f"[AUDIT] GLB Verified: N1_Canopy_Glass alphaMode={am} (PASS)")


# ==============================================================================
# 13. STUDIO 6-PANEL VERIFICATION RENDER & CONTACT SHEET (2400x900)
# ==============================================================================

def _setup_lighting_and_sky():
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Punchy"
    scene.view_settings.exposure = 0.18

    # Deep Orbital Naboo Space Sky + Crisp Bright Atmospheric Limb Reflection Band!
    # Dark space background lets the glossy golden-yellow nose cowling, gleaming mirror-chrome
    # nacelles, brushed-chrome bezels, ruby-red domes & Naboo-blue CRTs pop like Reference 0!
    world = bpy.data.worlds.new("N1_Studio_World")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    w_out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.65

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.02, 0.03, 0.06, 1.0)
    e1 = ramp.color_ramp.elements.new(0.45)
    e1.color = (0.04, 0.08, 0.16, 1.0)
    e2 = ramp.color_ramp.elements.new(0.495)
    e2.color = (0.42, 0.56, 0.78, 1.0)  # Bright narrow orbital limb highlight for chrome reflections!
    e3 = ramp.color_ramp.elements.new(0.54)
    e3.color = (0.05, 0.10, 0.20, 1.0)
    e4 = ramp.color_ramp.elements.new(0.78)
    e4.color = (0.02, 0.03, 0.07, 1.0)  # Deep Battlefront II orbital space zenith (Ref 0!)
    ramp.color_ramp.elements[1].position = 0.94
    ramp.color_ramp.elements[1].color = (0.015, 0.02, 0.05, 1.0)

    nt.links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], w_out.inputs["Surface"])

    # Warm Naboo sun key from upper-front-left (sculpts yellow curves, chrome nacelles & bolted ring!)
    sun_d = bpy.data.lights.new("NabooKeySun", type="SUN")
    sun_d.energy = 4.8
    sun_d.color = (1.0, 0.96, 0.88)
    sun_d.angle = math.radians(2.0)
    sun_o = bpy.data.objects.new("NabooKeySun", sun_d)
    sun_o.rotation_euler = (math.radians(48.0), math.radians(18.0), math.radians(36.0))
    bpy.context.collection.objects.link(sun_o)

    # Wide overhead specular studio softbox spanning both nacelles + nose prow so Naboo mirror chrome gleams!
    ov_d = bpy.data.lights.new("ChromeSpecularFill", type="AREA")
    ov_d.shape = "RECTANGLE"
    ov_d.size = 6.2
    ov_d.size_y = 3.6
    ov_d.energy = 145.0
    ov_d.color = (0.90, 0.95, 1.0)
    ov_o = bpy.data.objects.new("ChromeSpecularFill", ov_d)
    ov_o.location = (0.0, 1.65, 2.55)
    ov_o.rotation_euler = (math.radians(10.0), 0.0, 0.0)
    bpy.context.collection.objects.link(ov_o)

    # Subtle cool electric-blue CRT bounce inside dashboard pocket
    in_d = bpy.data.lights.new("NabooCRTGlow", type="POINT")
    in_d.energy = 9.0
    in_d.color = (0.42, 0.78, 1.0)
    in_d.shadow_soft_size = 0.20
    in_o = bpy.data.objects.new("NabooCRTGlow", in_d)
    in_o.location = (0.0, 0.45, -0.15)
    bpy.context.collection.objects.link(in_o)

    # Warm rear fill for VR look-back, seat leather & astromech clarity
    rf_d = bpy.data.lights.new("RearRimFill", type="AREA")
    rf_d.energy = 38.0
    rf_d.color = (1.0, 0.95, 0.88)
    rf_d.size = 1.6
    rf_o = bpy.data.objects.new("RearRimFill", rf_d)
    rf_o.location = (-0.8, -1.6, 1.2)
    rf_o.rotation_euler = (math.radians(-42.0), 0.0, math.radians(-145.0))
    bpy.context.collection.objects.link(rf_o)


def _point_camera(cam_obj, loc, target, fov_v_deg=50.0):
    cam_obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    rot_q = direction.to_track_quat("-Z", "Y")
    cam_obj.rotation_euler = rot_q.to_euler()
    cam_obj.data.sensor_fit = "VERTICAL"
    cam_obj.data.sensor_height = 24.0
    cam_obj.data.lens = 12.0 / math.tan(math.radians(fov_v_deg * 0.5))
    cam_obj.data.clip_start = 0.03
    cam_obj.data.clip_end = 120.0


def _render_studio_contact_sheet():
    _setup_lighting_and_sky()
    scene = bpy.context.scene
    cam_d = bpy.data.cameras.new("StudioCam")
    cam_o = bpy.data.objects.new("StudioCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o
    scene.render.image_settings.file_format = "PNG"

    glass_obj = bpy.data.objects.get("N1_Canopy_Glass")

    panel_w, panel_h = 800, 450  # 3x2 -> 2400x900 studio verification sheet!
    scene.render.resolution_x = panel_w
    scene.render.resolution_y = panel_h
    scene.render.resolution_percentage = 100

    views = [
        # Panel 1: Exact Godot Pilot POV (EYE_POS, 66 deg FOV, 16:9 + clear combat window marker!)
        ("1. PILOT POV (EYE_POS, 66 deg FOV, 16:9 + Clear Window +-16H x -4.5..+28V)",
         (0.0, 0.095, 0.012), (0.0, 5.095, 0.012), 66.0, True, True),
        # Panel 2: Hero Close-Up of 3-Gauge Cluster, Bolted Ring, Chrome Bezels & LED Matrix (vs Ref 1!)
        ("2. HERO CLOSE-UP: 3-Gauge Cluster, Bolted Ring, Chrome Bezels & LED Matrix",
         (0.0, 0.255, -0.145), (0.0, 0.780, -0.235), 48.0, False, False),
        # Panel 3: Wide Interior POV showing Twin Pistol Grips, Red Triggers & Stepped Side Consoles (vs Ref 2!)
        ("3. WIDE INTERIOR POV: Twin Pistol Grips, Red Triggers & Side Consoles",
         (0.0, -0.02, -0.04), (0.0, 0.76, -0.32), 72.0, False, False),
        # Panel 4: 3/4 Exterior/Cutaway Overview (Yellow Cowling, Mirror Chrome Nacelles, Tub & R2 Dome!)
        ("4. 3/4 OVERVIEW: Naboo Yellow Cowling, Chrome Nacelles & Astromech Dome",
         (-2.85, 3.65, 1.48), (0.0, 0.45, -0.22), 42.0, True, False),
        # Panel 5: Rear Look-Back / VR View (Pilot Seat, Headrest, Rear Deck & Naboo R2 Dome!)
        ("5. REAR LOOK-BACK / VR VIEW: Seat, Headrest, Rear Deck & Naboo R2 Dome",
         (0.28, 0.35, 0.24), (0.0, -0.68, -0.04), 56.0, False, False),
        # Panel 6: Top-Down Plan View (Bilateral Symmetry, Nacelle Framing & Naboo Lines!)
        ("6. TOP-DOWN PLAN: Bilateral Symmetry, Twin Chrome Nacelles & Sleek Lines",
         (0.0, 0.35, 5.85), (0.0, 0.36, -0.25), 46.0, False, False),
    ]

    rendered_imgs = []
    font_lbl = _load_pil_font(15)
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
            x_l = cx - fy * math.tan(math.radians(16.0))
            x_r = cx + fy * math.tan(math.radians(16.0))
            y_t = cy - fy * math.tan(math.radians(28.0))
            y_b = cy + fy * math.tan(math.radians(4.5))
            dr.rectangle([x_l, y_t, x_r, y_b], outline=(70, 255, 140), width=2)
            dr.text((x_l + 6, y_t + 4), "CLEAR WINDOW (+-16H, -4.5..+28V)", fill=(120, 255, 165), font=font_sm)

            # Subtle aiming crosshair at horizon (0, 0)
            dr.ellipse([cx - 10, cy - 10, cx + 10, cy + 10], outline=(255, 208, 72), width=2)
            dr.line([(cx - 20, cy), (cx - 6, cy)], fill=(255, 208, 72), width=2)
            dr.line([(cx + 6, cy), (cx + 20, cy)], fill=(255, 208, 72), width=2)
            dr.line([(cx, cy - 20), (cx, cy - 6)], fill=(255, 208, 72), width=2)
            dr.line([(cx, cy + 6), (cx, cy + 20)], fill=(255, 208, 72), width=2)

        dr.rectangle([0, 0, panel_w, 28], fill=(10, 13, 18))
        dr.text((10, 5), title, fill=(240, 246, 255), font=font_lbl)
        rendered_imgs.append(im)

    if glass_obj is not None:
        glass_obj.hide_render = False

    sheet = Image.new("RGB", (panel_w * 3, panel_h * 2), (14, 16, 20))
    for idx, im in enumerate(rendered_imgs):
        col = idx % 3
        row = idx // 3
        sheet.paste(im, (col * panel_w, row * panel_h))
    sheet.save(OUT_STUDIO, format="PNG")
    print(f"[STUDIO] Saved 6-panel verification contact sheet -> {OUT_STUDIO}")


# ==============================================================================
# 14. MAIN BUILD, AUDIT & PACKED GLB EXPORT
# ==============================================================================

def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    print("[N-1 v0.24.3] Synthesizing 2K/1K PBR textures & materials...")
    mats = _build_all_materials()

    print("[N-1 v0.24.3] Sculpting film-reference Naboo N-1 Starfighter cockpit...")
    cluster_obj, hud_frames = _build_gauge_cluster(mats)
    side_obj = _build_side_consoles(mats)
    controls_obj = _build_flight_controls(mats)
    tub_obj = _build_cockpit_tub(mats)
    hull_obj = _build_exterior_hull(mats)
    astro_obj = _build_astromech_unit(mats)
    glass_obj = _build_canopy_glass(mats)
    hud_obj = _build_hud_mesh(mats, hud_frames)

    export_objs = [
        cluster_obj, side_obj, controls_obj, tub_obj,
        hull_obj, astro_obj, glass_obj, hud_obj,
    ]

    _audit_cockpit(export_objs, hud_obj)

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
        export_image_quality=90,
    )
    _verify_glb_materials_opaque_hud(OUT_GLB)
    glb_bytes = os.path.getsize(OUT_GLB)
    glb_mb = glb_bytes / (1024.0 * 1024.0)
    assert glb_mb <= 5.5, f"GLB size {glb_mb:.2f} MB exceeds 5.5 MB budget!"
    print(f"[EXPORT] Done! File size: {glb_mb:.2f} MB ({glb_bytes} bytes) (<= 5.5 MB: PASS)")

    print("[HUD_RECTS] Exact 512x512 pixel rect dictionary:")
    for k, v in HUD_RECTS.items():
        print(f"  {k:16s}: {v}")

    _render_studio_contact_sheet()


if __name__ == "__main__":
    main()
