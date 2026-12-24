# ==============================================================================
# Omega Squadrons v0.24.8 - Film-Believable Star Wars AAA Storm IV Twin-Pod
# Cloud Car Cockpit (1980 Kenner Interior Heritage -> ESB Bespin Hardware)
#
# Built for Blender 5.3.1 -> Packed GLB for Godot 4 (cockpits/cloud_car.glb)
# Strictly 7-bit ASCII. Zero primitive placeholders. Cockpit-only geometry.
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

OUT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\cockpits\cloud_car.glb"
OUT_STUDIO = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0248_cloud_car_cockpit_studio.png"
)

TEX_DIR = os.path.join(tempfile.gettempdir(), "cloud_car_cockpit_v0248_tex")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(os.path.dirname(OUT_STUDIO), exist_ok=True)

# Exact Godot Pilot-Eye-At-Origin Space (rot_y: 0.0, eye: Vector3(0.0, 0.0, 0.0))
# Blender Z-up (+X Right / Starboard Pod, +Y Forward / Nose, +Z Up) -> export_yup=True
EYE_POS = Vector((0.0, 0.0, 0.0))

# Twin-Pod lateral spacing (Port Pod center at X=0.0, Starboard Gunner Pod at X=+3.30)
STARBOARD_X = 3.30
NACELLE_X = STARBOARD_X * 0.5  # +1.65 m

# Exact 512x512 pixel rects (x0, y0, x1, y1) for CloudCar_cockpit-HUD
# Upright, non-mirrored UV mapping: u = x / 512.0, v = 1.0 - y / 512.0
HUD_RECTS = {
    "LEFT_RADAR":        (12, 12, 152, 188),
    "CENTER_SCOPE":      (162, 12, 350, 188),
    "RIGHT_WEAPONS":     (360, 12, 500, 188),
    "UPPER_ANNUNCIATOR": (12, 200, 500, 260),
    "LEFT_SWITCH_TILES": (12, 272, 248, 496),
    "RIGHT_ATMO_GAUGE":  (264, 272, 500, 496),
}


# ==============================================================================
# 1. PROCEDURAL 2K / 1K / 512 PBR TEXTURE SYNTHESIS (ESB Bespin Weathering)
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


def _save_tex(arr_u8, filename, is_png=False, quality=88):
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
        r"C:\Windows\Fonts\lucon.ttf",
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


def _gen_hull_orange_2k():
    # 2048x2048 Weathered ESB Bespin Storm IV Burnt-Orange Copper Lacquer Atlas
    #   u in [0.00..0.64]: Weathered burnt-orange terracotta copper hull, coaming & canopy struts
    #   u in [0.64..0.82]: Dark espresso-bronze canopy collar band & nose cap
    #   u in [0.82..1.00]: Nose blaster recess burnt-orange with carbon blast-scorch gradient along v
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=101)
    n2 = _fbm_noise(S, S, 4, seed=102)
    n3 = _fbm_noise(S, S, 5, seed=103)
    rng = np.random.default_rng(104)

    # Fine aerodynamic slipstream streaks along V
    streak_raw = rng.normal(128, 38, (48, S)).astype(np.float32)
    streaks = np.asarray(
        Image.fromarray(np.clip(streak_raw, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    # Panel seams, rivet rows & edge paint chipping
    panel_im = Image.new("L", (S, S), 196)
    pdraw = ImageDraw.Draw(panel_im)
    chip_im = Image.new("L", (S, S), 0)
    cdraw = ImageDraw.Draw(chip_im)
    rivet_im = Image.new("L", (S, S), 128)
    rdraw = ImageDraw.Draw(rivet_im)

    step = 256
    for x in range(0, S, step):
        pdraw.line([(x, 0), (x, S)], fill=42, width=5)
        cdraw.line([(x + 5, 0), (x + 5, S)], fill=178, width=4)
        cdraw.line([(x - 5, 0), (x - 5, S)], fill=152, width=3)
    for y in range(0, S, step):
        pdraw.line([(0, y), (S, y)], fill=42, width=5)
        cdraw.line([(0, y + 5), (S, y + 5)], fill=168, width=4)
    # Secondary horizontal access panel seams
    for y in range(128, S, 512):
        pdraw.line([(0, y), (int(S * 0.82), y)], fill=86, width=3)

    # Rivets along panel perimeters (matching Battlefront hero Storm IV plating)
    for gy in range(0, S, step):
        for gx in range(0, int(S * 0.82), step):
            for k in range(28, step - 18, 44):
                for (rx, ry) in [(gx + k, gy + 16), (gx + 16, gy + k)]:
                    if 0 <= rx < S and 0 <= ry < S:
                        rdraw.ellipse([rx - 4, ry - 4, rx + 4, ry + 4], fill=48)
                        rdraw.ellipse([rx - 2, ry - 2, rx + 2, ry + 2], fill=216)

    # Fine combat / atmospheric micro-scratches exposing metallic primer
    for _ in range(340):
        sx = int(rng.integers(0, int(S * 0.82)))
        sy = int(rng.integers(0, S))
        slen = int(rng.integers(18, 120))
        dx = int(rng.integers(-18, 19))
        cdraw.line([(sx, sy), (sx + dx, sy + slen)], fill=int(rng.integers(85, 205)), width=2)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(1.1)), dtype=np.float32) / 255.0
    chip_mask = np.asarray(chip_im.filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
    rivet = np.asarray(rivet_im.filter(ImageFilter.GaussianBlur(0.7)), dtype=np.float32) / 255.0

    seam_dark = np.clip((0.73 - panel) * 2.4, 0.0, 1.0)
    grime = np.clip((n1 - 0.42) * 1.75 + np.abs(streaks) * 0.45, 0.0, 1.0)
    wear = np.clip(chip_mask * (0.28 + 1.25 * np.clip(n2 - 0.36, 0.0, 1.0)), 0.0, 1.0)
    blotch = (n3 - 0.5) * 24.0

    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    v_coord = 1.0 - yy  # Blender UV v=1 at top row y=0

    m_orange = (xx < 0.64).astype(np.float32)
    m_bronze = ((xx >= 0.64) & (xx < 0.82)).astype(np.float32)
    m_scorch = (xx >= 0.82).astype(np.float32)

    # Zone 1: Weathered ESB Bespin Burnt-Orange Copper Lacquer (warm metallic terracotta!)
    o_r = 196.0 + blotch + streaks * 18.0 - grime * 48.0 + wear * 34.0
    o_g = 96.0 + blotch * 0.58 + streaks * 11.0 - grime * 34.0 + wear * 86.0
    o_b = 52.0 + blotch * 0.36 + streaks * 8.0 - grime * 22.0 + wear * 110.0

    # Zone 2: Dark Espresso-Bronze Canopy Collar & Nose Tip Cap (matches Ref 5!)
    b_r = 92.0 + blotch * 0.55 + streaks * 10.0 - grime * 26.0 + wear * 72.0
    b_g = 68.0 + blotch * 0.44 + streaks * 8.0 - grime * 22.0 + wear * 78.0
    b_b = 58.0 + blotch * 0.38 + streaks * 7.0 - grime * 18.0 + wear * 84.0

    # Zone 3: Laser-Scorched Burnt Orange for recessed outer nose blaster fairing
    # Scorch trail darkens near u-center of strip (xx ~ 0.91) and fades from v=0.65 backward to v=0.10
    du_s = (xx - 0.91) / 0.075
    dv_s = np.clip((0.72 - v_coord) / 0.62, 0.0, 1.0)
    soot_core = np.exp(-du_s * du_s * 2.2) * (np.maximum(0.0, np.sin(dv_s * math.pi)) ** 0.75)
    soot = np.clip(soot_core * (0.72 + 0.55 * n2), 0.0, 0.94)
    s_r = o_r * (1.0 - soot) + 18.0 * soot
    s_g = o_g * (1.0 - soot) + 16.0 * soot
    s_b = o_b * (1.0 - soot) + 16.0 * soot

    r = o_r * m_orange + b_r * m_bronze + s_r * m_scorch
    g = o_g * m_orange + b_g * m_bronze + s_g * m_scorch
    b = o_b * m_orange + b_b * m_bronze + s_b * m_scorch

    ao = np.clip(0.58 + panel * 0.42 - grime * 0.14, 0.28, 1.0)
    ao_bake = 0.78 + 0.22 * ao
    r = (r * (1.0 - seam_dark * 0.58) + seam_dark * 24.0) * ao_bake
    g = (g * (1.0 - seam_dark * 0.58) + seam_dark * 15.0) * ao_bake
    b = (b * (1.0 - seam_dark * 0.54) + seam_dark * 12.0) * ao_bake

    albedo = np.stack([
        np.clip(r, 12, 236),
        np.clip(g, 10, 196),
        np.clip(b, 10, 184),
    ], axis=-1).astype(np.uint8)

    height = panel * 0.56 + (rivet - 0.5) * 0.42 + n2 * 0.10 - wear * 0.12
    h_1k = np.asarray(
        Image.fromarray(np.clip(height * 255.0, 0, 255).astype(np.uint8)).resize((1024, 1024), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    normal = _height_to_normal(h_1k, strength=2.4)

    # Metallic copper-lacquer sheen with matte grime & raw bright metal chips
    rough = np.clip(
        0.34 + grime * 0.28 + m_bronze * 0.08 + soot * m_scorch * 0.45 - wear * 0.18 + seam_dark * 0.22,
        0.18, 0.90,
    )
    metal = np.clip(
        0.36 + m_bronze * 0.16 + wear * 0.48 - grime * 0.16 - soot * m_scorch * 0.30,
        0.08, 0.94,
    )
    orm = np.stack([
        (ao * 255.0).astype(np.uint8),
        (rough * 255.0).astype(np.uint8),
        (metal * 255.0).astype(np.uint8),
    ], axis=-1)
    orm_1k = np.asarray(Image.fromarray(orm).resize((1024, 1024), Image.BILINEAR))

    return {
        "albedo": _save_tex(albedo, "cloud_car_hull_orange_albedo.jpg", quality=88),
        "normal": _save_tex(normal, "cloud_car_hull_orange_normal.png", is_png=True),
        "orm": _save_tex(orm_1k, "cloud_car_hull_orange_orm.jpg", quality=86),
    }


def _gen_interior_gunmetal_2k():
    # 2048x2048 Weathered Ubrikkian Cockpit Gunmetal, Brushed Aluminum & Engine Hardware Atlas
    #   u in [0.00..0.52]: Dark cast charcoal-gunmetal cockpit tub, dash housing & CRT hoods
    #   u in [0.52..0.80]: Weathered brushed aluminum throttle plate, yoke stalk, ribbed floor & trims
    #   u in [0.80..1.00]: Heavy dark charred engine louvers, cooling radiator fins & blaster barrels
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=201)
    n2 = _fbm_noise(S, S, 4, seed=202)
    rng = np.random.default_rng(203)

    brush_raw = rng.normal(128, 38, (64, S)).astype(np.float32)
    brush = np.asarray(
        Image.fromarray(np.clip(brush_raw, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    panel_im = Image.new("L", (S, S), 188)
    pdraw = ImageDraw.Draw(panel_im)
    edge_im = Image.new("L", (S, S), 0)
    edraw = ImageDraw.Draw(edge_im)
    rivet_im = Image.new("L", (S, S), 128)
    rdraw = ImageDraw.Draw(rivet_im)

    step = 256
    for x in range(0, S, step):
        pdraw.line([(x, 0), (x, S)], fill=44, width=4)
        edraw.line([(x + 4, 0), (x + 4, S)], fill=185, width=4)
        edraw.line([(x - 4, 0), (x - 4, S)], fill=150, width=3)
    for y in range(0, S, step):
        pdraw.line([(0, y), (S, y)], fill=44, width=4)
        edraw.line([(0, y + 4), (S, y + 4)], fill=175, width=4)

    for gy in range(0, S, step):
        for gx in range(0, int(S * 0.80), step):
            for k in range(32, step - 20, 52):
                for (rx, ry) in [(gx + k, gy + 16), (gx + 16, gy + k)]:
                    if 0 <= rx < S and 0 <= ry < S:
                        rdraw.ellipse([rx - 4, ry - 4, rx + 4, ry + 4], fill=46)
                        rdraw.ellipse([rx - 2, ry - 2, rx + 2, ry + 2], fill=218)

    for _ in range(280):
        sx = int(rng.integers(0, S))
        sy = int(rng.integers(0, S))
        ex = sx + int(rng.integers(-64, 65))
        ey = sy + int(rng.integers(-64, 65))
        edraw.line([(sx, sy), (ex, ey)], fill=int(rng.integers(80, 195)), width=1)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
    rivet = np.asarray(rivet_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0

    seam_dark = np.clip((0.72 - panel) * 2.3, 0.0, 1.0)
    grime = np.clip((n1 - 0.44) * 1.75, 0.0, 1.0)
    wear = np.clip(edge * (0.34 + 1.15 * np.clip(n2 - 0.36, 0.0, 1.0)), 0.0, 1.0)

    u_col = np.linspace(0.0, 1.0, S, dtype=np.float32)[None, :]
    m_dark = (u_col < 0.52).astype(np.float32)
    m_alum = ((u_col >= 0.52) & (u_col < 0.80)).astype(np.float32)
    m_eng = (u_col >= 0.80).astype(np.float32)

    # Zone 1: Weathered warm charcoal-gunmetal cockpit housing (ESB industrial!)
    dr = 52.0 + n1 * 18.0 + brush * 12.0 - grime * 16.0 + wear * 76.0
    dg = 54.0 + n1 * 18.0 + brush * 12.0 - grime * 16.0 + wear * 78.0
    db = 58.0 + n1 * 19.0 + brush * 13.0 - grime * 16.0 + wear * 82.0

    # Zone 2: Brushed satin aluminum / steel (throttle quadrant, floor ribs, knobs, hoses)
    ar = 148.0 + n1 * 22.0 + brush * 22.0 - grime * 34.0 + wear * 34.0
    ag = 150.0 + n1 * 22.0 + brush * 22.0 - grime * 34.0 + wear * 34.0
    ab = 154.0 + n1 * 22.0 + brush * 22.0 - grime * 32.0 + wear * 36.0

    # Zone 3: Heavy dark heat-patinated engine nacelle louvers & blaster barrels
    er = 36.0 + n1 * 14.0 + brush * 10.0 - grime * 12.0 + wear * 64.0
    eg = 38.0 + n1 * 14.0 + brush * 10.0 - grime * 12.0 + wear * 66.0
    eb = 42.0 + n1 * 16.0 + brush * 11.0 - grime * 12.0 + wear * 70.0

    r = dr * m_dark + ar * m_alum + er * m_eng
    g = dg * m_dark + ag * m_alum + eg * m_eng
    b = db * m_dark + ab * m_alum + eb * m_eng

    ao = np.clip(0.58 + panel * 0.42 - grime * 0.14, 0.28, 1.0)
    ao_bake = 0.78 + 0.22 * ao
    r = (r * (1.0 - seam_dark * 0.55) + seam_dark * 14.0) * ao_bake
    g = (g * (1.0 - seam_dark * 0.55) + seam_dark * 15.0) * ao_bake
    b = (b * (1.0 - seam_dark * 0.54) + seam_dark * 17.0) * ao_bake

    albedo = np.stack([
        np.clip(r, 12, 226),
        np.clip(g, 12, 228),
        np.clip(b, 14, 232),
    ], axis=-1).astype(np.uint8)

    height = panel * 0.55 + (rivet - 0.5) * 0.40 + brush * 0.14 + n2 * 0.10
    h_1k = np.asarray(
        Image.fromarray(np.clip(height * 255.0, 0, 255).astype(np.uint8)).resize((1024, 1024), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    normal = _height_to_normal(h_1k, strength=2.5)

    rough = np.clip(0.42 + grime * 0.22 - m_alum * 0.12 - wear * 0.16, 0.18, 0.84)
    metal = np.clip(0.68 + m_alum * 0.20 + m_eng * 0.12 - grime * 0.20 + wear * 0.18, 0.24, 0.96)
    orm = np.stack([
        (ao * 255.0).astype(np.uint8),
        (rough * 255.0).astype(np.uint8),
        (metal * 255.0).astype(np.uint8),
    ], axis=-1)
    orm_1k = np.asarray(Image.fromarray(orm).resize((1024, 1024), Image.BILINEAR))

    return {
        "albedo": _save_tex(albedo, "cloud_car_gunmetal_albedo.jpg", quality=88),
        "normal": _save_tex(normal, "cloud_car_gunmetal_normal.png", is_png=True),
        "orm": _save_tex(orm_1k, "cloud_car_gunmetal_orm.jpg", quality=86),
    }


def _gen_seat_leather_1k():
    # 1024x1024 Seat Leather, Rubber Grips, Harness Webbing & Wing Guard Gunner Atlas
    #   u in [0.00..0.44]: Weathered charcoal-slate flight leather & waffle-cell cushion grain
    #   u in [0.44..0.68]: Matte knurled black rubber yoke grips, bellows boot & canopy seals
    #   u in [0.68..0.84]: Heavy woven grey-taupe nylon 4-point flight harness webbing
    #   u in [0.84..1.00]: Bespin Wing Guard Gunner uniform (v<0.45 navy blue, 0.45..0.72 warm visor/skin, >=0.72 bronze helmet)
    S = 1024
    n1 = _fbm_noise(S, S, 5, seed=301)
    n2 = _fbm_noise(S, S, 4, seed=302)
    rng = np.random.default_rng(303)
    grain_raw = rng.normal(128, 44, (S // 2, S // 2)).astype(np.float32)
    grain = np.asarray(
        Image.fromarray(np.clip(grain_raw, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    v_row = 1.0 - yy

    m_leath = (xx < 0.44).astype(np.float32)
    m_rubb = ((xx >= 0.44) & (xx < 0.68)).astype(np.float32)
    m_strap = ((xx >= 0.68) & (xx < 0.84)).astype(np.float32)
    m_guard_navy = ((xx >= 0.84) & (v_row < 0.45)).astype(np.float32)
    m_guard_face = ((xx >= 0.84) & (v_row >= 0.45) & (v_row < 0.72)).astype(np.float32)
    m_guard_helm = ((xx >= 0.84) & (v_row >= 0.72)).astype(np.float32)

    quilt = np.abs(np.sin(yy * 12.0 * math.pi)) ** 0.42
    knurl = 0.5 + 0.25 * np.sin((xx * 90.0 + yy * 90.0) * math.pi) + 0.25 * np.sin((xx * 90.0 - yy * 90.0) * math.pi)
    weave = 0.5 + 0.5 * np.sin((xx * 72.0 + yy * 36.0) * math.pi)
    grime = np.clip((n1 - 0.48) * 1.8, 0.0, 1.0)

    # Zone 1: Weathered charcoal-slate flight seat leather (Kenner dark grey elevated to real leather!)
    lr = 62.0 + quilt * 16.0 + n1 * 14.0 - grime * 18.0 + grain * 20.0
    lg = 65.0 + quilt * 16.0 + n1 * 14.0 - grime * 18.0 + grain * 20.0
    lb = 70.0 + quilt * 17.0 + n1 * 15.0 - grime * 17.0 + grain * 22.0

    # Zone 2: Knurled matte black rubber yoke grips & dust boot
    rr = 22.0 + knurl * 12.0 + n1 * 8.0 + grain * 14.0
    rg = 23.0 + knurl * 12.0 + n1 * 8.0 + grain * 14.0
    rb = 26.0 + knurl * 13.0 + n1 * 9.0 + grain * 15.0

    # Zone 3: Woven grey-taupe nylon harness straps
    sr = 124.0 + weave * 22.0 + n1 * 14.0 - grime * 26.0
    sg = 120.0 + weave * 21.0 + n1 * 14.0 - grime * 26.0
    sb = 114.0 + weave * 20.0 + n1 * 13.0 - grime * 24.0

    # Zone 4: Bespin Wing Guard navy jacket, visor/face & gold-trimmed cobalt helmet
    nr = 28.0 + weave * 10.0 + n1 * 10.0
    ng = 42.0 + weave * 12.0 + n1 * 12.0
    nb = 74.0 + weave * 18.0 + n1 * 16.0

    fr = 148.0 + n1 * 16.0
    fg = 114.0 + n1 * 14.0
    fb = 92.0 + n1 * 12.0

    hr = 46.0 + n1 * 14.0
    hg = 64.0 + n1 * 16.0
    hb = 104.0 + n1 * 18.0

    r = lr * m_leath + rr * m_rubb + sr * m_strap + nr * m_guard_navy + fr * m_guard_face + hr * m_guard_helm
    g = lg * m_leath + rg * m_rubb + sg * m_strap + ng * m_guard_navy + fg * m_guard_face + hg * m_guard_helm
    b = lb * m_leath + rb * m_rubb + sb * m_strap + nb * m_guard_navy + fb * m_guard_face + hb * m_guard_helm

    albedo = np.stack([
        np.clip(r, 10, 210),
        np.clip(g, 10, 210),
        np.clip(b, 12, 215),
    ], axis=-1).astype(np.uint8)

    height = (
        (0.36 + quilt * 0.38 + grain * 0.24) * m_leath
        + (0.34 + knurl * 0.44 + grain * 0.16) * m_rubb
        + (0.42 + weave * 0.36 + n2 * 0.14) * m_strap
        + (0.48 + n2 * 0.16) * (m_guard_navy + m_guard_face + m_guard_helm)
    )
    h_512 = np.asarray(
        Image.fromarray(np.clip(height * 255.0, 0, 255).astype(np.uint8)).resize((512, 512), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    normal = _height_to_normal(h_512, strength=2.6)

    ao = np.clip(0.68 + (height - 0.45) * 0.45, 0.35, 1.0)
    rough = np.clip(
        0.58 * m_leath + 0.72 * m_rubb + 0.80 * m_strap + 0.76 * m_guard_navy + 0.62 * m_guard_face + 0.34 * m_guard_helm,
        0.24, 0.92,
    )
    metal = np.clip(0.04 + m_guard_helm * 0.24, 0.02, 0.35)
    orm = np.stack([
        (ao * 255.0).astype(np.uint8),
        (rough * 255.0).astype(np.uint8),
        (metal * 255.0).astype(np.uint8),
    ], axis=-1)
    orm_512 = np.asarray(Image.fromarray(orm).resize((512, 512), Image.BILINEAR))

    return {
        "albedo": _save_tex(albedo, "cloud_car_seat_leather_albedo.jpg", quality=88),
        "normal": _save_tex(normal, "cloud_car_seat_leather_normal.png", is_png=True),
        "orm": _save_tex(orm_512, "cloud_car_seat_leather_orm.jpg", quality=86),
    }


def _gen_emissive_accents_512():
    # 512x512 Multi-Zone Emissive Switch Caps, Triggers, Status Lamps & Ion Engine Glow
    #   u in [0.00..0.25]: Crimson fire triggers, switch guards & alert lamps
    #   u in [0.25..0.50]: Warm Bespin amber-gold backlit push-buttons & thumb hats
    #   u in [0.50..0.75]: Bespin emerald/teal status LEDs
    #   u in [0.75..1.00]: Cool Bespin cyan-blue central ion engine exhaust glow
    S = 512
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    m_red = (xx < 0.25).astype(np.float32)
    m_amb = ((xx >= 0.25) & (xx < 0.50)).astype(np.float32)
    m_tel = ((xx >= 0.50) & (xx < 0.75)).astype(np.float32)
    m_ion = (xx >= 0.75).astype(np.float32)

    # Soft central hot glow per zone
    u_local = (xx % 0.25) / 0.25
    rad = np.sqrt((u_local - 0.5) ** 2 + (yy - 0.5) ** 2) * 2.0
    core = np.clip(1.0 - rad * 0.55, 0.35, 1.0)

    alb_r = 215.0 * m_red + 245.0 * m_amb + 52.0 * m_tel + 80.0 * m_ion
    alb_g = 34.0 * m_red + 168.0 * m_amb + 225.0 * m_tel + 210.0 * m_ion
    alb_b = 26.0 * m_red + 36.0 * m_amb + 190.0 * m_tel + 255.0 * m_ion

    emi_r = (230.0 * core) * m_red + (255.0 * core) * m_amb + (42.0 * core) * m_tel + (115.0 * core) * m_ion
    emi_g = (32.0 * core) * m_red + (165.0 * core) * m_amb + (235.0 * core) * m_tel + (225.0 * core) * m_ion
    emi_b = (22.0 * core) * m_red + (28.0 * core) * m_amb + (195.0 * core) * m_tel + (255.0 * core) * m_ion

    albedo = np.stack([
        np.clip(alb_r, 0, 255),
        np.clip(alb_g, 0, 255),
        np.clip(alb_b, 0, 255),
    ], axis=-1).astype(np.uint8)
    emissive = np.stack([
        np.clip(emi_r, 0, 255),
        np.clip(emi_g, 0, 255),
        np.clip(emi_b, 0, 255),
    ], axis=-1).astype(np.uint8)

    ao = np.full((S, S), 245, dtype=np.uint8)
    rough = np.full((S, S), 48, dtype=np.uint8)
    metal = np.full((S, S), 24, dtype=np.uint8)
    orm = np.stack([ao, rough, metal], axis=-1)

    return {
        "albedo": _save_tex(albedo, "cloud_car_accents_albedo.jpg", quality=90),
        "emissive": _save_tex(emissive, "cloud_car_accents_emissive.jpg", quality=90),
        "orm": _save_tex(orm, "cloud_car_accents_orm.jpg", quality=86),
    }


def _gen_hud_bespin_512():
    # Crisp 512x512 Bespin Amber / Teal / Crimson / Ivory Native HUD Atlas
    # Elevates 1980 Kenner Cloud Car blue/yellow/green/red instrument DNA into ESB AAA avionics!
    S = 512
    im = Image.new("RGB", (S, S), (7, 10, 14))
    d = ImageDraw.Draw(im)

    f_lg = _load_pil_font(16)
    f_md = _load_pil_font(13)
    f_sm = _load_pil_font(11)
    f_xs = _load_pil_font(9)

    amber = (255, 178, 48)
    amber_hi = (255, 226, 132)
    amber_dk = (92, 52, 12)
    teal = (46, 208, 224)
    teal_hi = (158, 244, 252)
    teal_dk = (12, 56, 72)
    green = (78, 236, 118)
    green_hi = (176, 255, 194)
    crimson = (248, 58, 44)
    crimson_hi = (255, 152, 128)
    ivory = (244, 236, 212)
    bg_crt = (8, 16, 22)

    # --- 1. LEFT_RADAR (12, 12, 152, 188): Tactical Radar + Twin-Pod Schematic (Kenner Left Column!) ---
    x0, y0, x1, y1 = HUD_RECTS["LEFT_RADAR"]
    d.rectangle([x0, y0, x1, y1], fill=(7, 18, 26), outline=teal, width=2)
    # Kenner-heritage top blue/yellow/green segmented header bar
    d.rectangle([x0 + 4, y0 + 4, x0 + 46, y0 + 20], fill=(28, 122, 218), outline=teal_hi)
    d.rectangle([x0 + 50, y0 + 4, x0 + 92, y0 + 20], fill=amber, outline=amber_hi)
    d.rectangle([x0 + 96, y0 + 4, x1 - 4, y0 + 20], fill=(42, 186, 86), outline=green_hi)
    d.text((x0 + 11, y0 + 6), "RAD", fill=(8, 14, 20), font=f_xs)
    d.text((x0 + 57, y0 + 6), "SHD", fill=(8, 14, 20), font=f_xs)
    d.text((x0 + 102, y0 + 6), "OK", fill=(8, 14, 20), font=f_xs)

    # Circular Tactical Radar Scope
    rcx, rcy, rrad = (x0 + x1) // 2, y0 + 74, 44
    d.ellipse([rcx - rrad, rcy - rrad, rcx + rrad, rcy + rrad], fill=(6, 24, 34), outline=teal, width=2)
    d.ellipse([rcx - 28, rcy - 28, rcx + 28, rcy + 28], outline=teal_dk, width=1)
    d.ellipse([rcx - 14, rcy - 14, rcx + 14, rcy + 14], outline=teal_dk, width=1)
    d.line([(rcx - rrad, rcy), (rcx + rrad, rcy)], fill=teal_dk, width=1)
    d.line([(rcx, rcy - rrad), (rcx, rcy + rrad)], fill=teal_dk, width=1)
    d.line([(rcx, rcy), (rcx + 28, rcy - 30)], fill=teal_hi, width=2)
    # Radar contacts (hostile red TIEs & friendly amber wingman)
    for (bx, by, bcol) in [(-18, -22, crimson), (22, -16, crimson), (12, 18, amber_hi), (-24, 10, green)]:
        d.ellipse([rcx + bx - 3, rcy + by - 3, rcx + bx + 3, rcy + by + 3], fill=bcol)

    # Twin-Pod Shield & Hull Schematic below radar
    sy = y0 + 134
    d.rounded_rectangle([x0 + 16, sy - 6, x0 + 44, sy + 24], radius=7, fill=(14, 48, 64), outline=teal_hi, width=2)
    d.rounded_rectangle([x1 - 44, sy - 6, x1 - 16, sy + 24], radius=7, fill=(14, 48, 64), outline=teal_hi, width=2)
    d.rectangle([x0 + 44, sy + 5, x1 - 44, sy + 14], fill=amber, outline=amber_hi)
    d.text((x0 + 18, y1 - 16), "HULL 100  SHD 96", fill=teal_hi, font=f_xs)

    # --- 2. CENTER_SCOPE (162, 12, 350, 188): Bespin Amber/Ivory Horizon & Targeting Scope (Kenner Center!) ---
    x0, y0, x1, y1 = HUD_RECTS["CENTER_SCOPE"]
    d.rectangle([x0, y0, x1, y1], fill=(16, 12, 8), outline=amber, width=3)
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2 + 4
    # Top telemetry header strip
    d.rectangle([x0 + 4, y0 + 4, x1 - 4, y0 + 22], fill=(42, 26, 10), outline=amber_dk)
    d.text((x0 + 10, y0 + 7), "HDG 248", fill=amber_hi, font=f_sm)
    d.text((x1 - 74, y0 + 7), "BESPIN-4", fill=ivory, font=f_sm)

    # Artificial horizon sky/cloud divide & pitch ladder
    d.rectangle([x0 + 34, y0 + 28, x1 - 34, cy], fill=(24, 34, 44))
    d.rectangle([x0 + 34, cy, x1 - 34, y1 - 24], fill=(46, 26, 14))
    d.line([(x0 + 34, cy), (x1 - 34, cy)], fill=amber_hi, width=2)
    for dy_p in (-28, -14, 14, 28):
        hw = 22 if abs(dy_p) == 14 else 14
        d.line([(cx - hw, cy + dy_p), (cx + hw, cy + dy_p)], fill=amber, width=1)
    # Central targeting diamond & gull-wing flight reticle
    d.polygon([(cx, cy - 22), (cx + 22, cy), (cx, cy + 22), (cx - 22, cy)], outline=ivory)
    d.line([(cx - 32, cy), (cx - 10, cy)], fill=amber_hi, width=3)
    d.line([(cx + 10, cy), (cx + 32, cy)], fill=amber_hi, width=3)
    d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=crimson, outline=ivory)

    # Left Speed Tape & Right Altitude Tape
    d.rectangle([x0 + 5, y0 + 28, x0 + 30, y1 - 24], fill=(12, 16, 20), outline=amber_dk)
    d.rectangle([x1 - 30, y0 + 28, x1 - 5, y1 - 24], fill=(12, 16, 20), outline=amber_dk)
    for ty in range(y0 + 34, y1 - 28, 12):
        d.line([(x0 + 20, ty), (x0 + 29, ty)], fill=amber, width=2)
        d.line([(x1 - 29, ty), (x1 - 20, ty)], fill=teal, width=2)
    d.rectangle([x0 + 7, cy - 8, x0 + 29, cy + 8], fill=amber)
    d.text((x0 + 9, cy - 5), "122", fill=(10, 10, 10), font=f_xs)
    d.rectangle([x1 - 29, cy - 8, x1 - 7, cy + 8], fill=teal)
    d.text((x1 - 27, cy - 5), "59K", fill=(10, 10, 10), font=f_xs)
    d.text((x0 + 18, y1 - 18), "SPD 122 M/S   LOCK RDY", fill=amber_hi, font=f_xs)

    # --- 3. RIGHT_WEAPONS (360, 12, 500, 188): Weapons Heat, Boost & Cooldown Grid (Kenner Right Block Grid!) ---
    x0, y0, x1, y1 = HUD_RECTS["RIGHT_WEAPONS"]
    d.rectangle([x0, y0, x1, y1], fill=(14, 14, 18), outline=amber, width=2)
    d.text((x0 + 10, y0 + 6), "WPN / LINK: DUAL", fill=amber_hi, font=f_sm)

    # Kenner-heritage multi-color segmented weapons & power block grid
    grid_colors = [
        (crimson, amber, green, teal),
        (crimson, amber, green, teal),
        (amber, amber, green, teal),
    ]
    for row_i in range(3):
        ry = y0 + 26 + row_i * 22
        for col_i in range(4):
            bx0 = x0 + 8 + col_i * 31
            bx1 = bx0 + 27
            col = grid_colors[row_i][col_i]
            d.rectangle([bx0, ry, bx1, ry + 16], fill=col, outline=ivory, width=1)

    # Live Weapon Heat / Boost / Jammer horizontal meters
    bars = [
        ("HEAT", 0.38, crimson),
        ("BOST", 0.86, teal),
        ("JAMR", 0.94, green),
        ("RFIR", 0.72, amber),
    ]
    for bi, (lbl, frac, col) in enumerate(bars):
        by = y0 + 98 + bi * 21
        d.text((x0 + 8, by + 2), lbl, fill=ivory, font=f_xs)
        bx_s, bx_e = x0 + 42, x1 - 8
        d.rectangle([bx_s, by + 1, bx_e, by + 14], fill=(22, 26, 32), outline=(64, 72, 82))
        fill_x = int(bx_s + 2 + (bx_e - bx_s - 4) * frac)
        d.rectangle([bx_s + 2, by + 3, fill_x, by + 12], fill=col)

    # --- 4. UPPER_ANNUNCIATOR (12, 200, 500, 260): Sleek Warning/Status Annunciator Strip ---
    x0, y0, x1, y1 = HUD_RECTS["UPPER_ANNUNCIATOR"]
    d.rectangle([x0, y0, x1, y1], fill=(10, 12, 16), outline=(74, 82, 92), width=2)
    ann_items = [
        ("MSTR CAUT", (90, 28, 18), amber_hi),
        ("TGT LOCK",  (18, 72, 86), teal_hi),
        ("SHD NOM",   (18, 78, 40), green_hi),
        ("HEAT OK",   (96, 58, 14), amber_hi),
        ("WING GUARD 04", (22, 46, 84), ivory),
    ]
    slot_w = (x1 - x0 - 24) // len(ann_items)
    for ai, (txt, fill_c, txt_c) in enumerate(ann_items):
        ax0 = x0 + 6 + ai * (slot_w + 3)
        ax1 = ax0 + slot_w
        d.rounded_rectangle([ax0, y0 + 8, ax1, y1 - 8], radius=5, fill=fill_c, outline=txt_c, width=2)
        d.text((ax0 + 8, y0 + 23), txt, fill=txt_c, font=f_sm)

    # --- 5. LEFT_SWITCH_TILES (12, 272, 248, 496): 1980 Star Wars Backlit Square Status Tiles ---
    x0, y0, x1, y1 = HUD_RECTS["LEFT_SWITCH_TILES"]
    d.rectangle([x0, y0, x1, y1], fill=(12, 14, 18), outline=(76, 84, 94), width=3)
    d.text((x0 + 12, y0 + 8), "UBRIKKIAN SYS MATRIX", fill=amber_hi, font=f_md)
    tile_spec = [
        ("REPULSR", amber, (18, 14, 10)),
        ("ION DRV", teal, (8, 16, 20)),
        ("STAB-A",  green, (8, 18, 12)),
        ("DEFLECT", (36, 132, 232), ivory),
        ("L-BLSTR", crimson, ivory),
        ("R-BLSTR", crimson, ivory),
        ("JAMMER",  amber, (18, 14, 10)),
        ("ATMO-TX", teal, (8, 16, 20)),
        ("O2 FLOW", green, (8, 18, 12)),
        ("AUX PWR", (58, 66, 76), ivory),
        ("COM-1",   amber, (18, 14, 10)),
        ("GUN-LNK", (42, 178, 106), (8, 18, 12)),
    ]
    cols, rows = 3, 4
    pad_x, pad_y = 10, 32
    tw = (x1 - x0 - pad_x * 2 - (cols - 1) * 8) // cols
    th = (y1 - y0 - pad_y - 12 - (rows - 1) * 8) // rows
    for idx, (lbl, bgc, fgc) in enumerate(tile_spec):
        ci = idx % cols
        ri = idx // cols
        tx0 = x0 + pad_x + ci * (tw + 8)
        ty0 = y0 + pad_y + ri * (th + 8)
        d.rounded_rectangle([tx0, ty0, tx0 + tw, ty0 + th], radius=5, fill=bgc, outline=ivory, width=2)
        d.rectangle([tx0 + 4, ty0 + 4, tx0 + tw - 4, ty0 + 10], fill=(255, 255, 255))
        d.text((tx0 + 7, ty0 + 18), lbl, fill=fgc, font=f_xs)

    # --- 6. RIGHT_ATMO_GAUGE (264, 272, 500, 496): Bespin Cloud City Altimeter, Tibanna & Gunner Comm ---
    x0, y0, x1, y1 = HUD_RECTS["RIGHT_ATMO_GAUGE"]
    d.rectangle([x0, y0, x1, y1], fill=(10, 14, 20), outline=teal, width=3)
    d.text((x0 + 12, y0 + 8), "BESPIN ATMO / GUNNER", fill=teal_hi, font=f_md)

    # Circular Atmospheric Altimeter Dial
    acx, acy, arad = x0 + 66, y0 + 96, 50
    d.ellipse([acx - arad, acy - arad, acx + arad, acy + arad], fill=(8, 22, 32), outline=amber, width=3)
    for k in range(16):
        ang = math.radians(k * 22.5 - 90.0)
        r_i = arad - (12 if k % 4 == 0 else 7)
        d.line([
            (acx + math.cos(ang) * r_i, acy + math.sin(ang) * r_i),
            (acx + math.cos(ang) * (arad - 3), acy + math.sin(ang) * (arad - 3)),
        ], fill=amber_hi, width=2)
    # Altimeter needle
    d.line([(acx, acy), (acx + 28, acy - 22)], fill=crimson_hi, width=3)
    d.ellipse([acx - 5, acy - 5, acx + 5, acy + 5], fill=ivory)
    d.text((acx - 24, acy + 18), "59.0 KM", fill=amber_hi, font=f_xs)

    # Right Tibanna Gas Pressure & Repulsor Balance Column
    px0, px1 = x0 + 132, x1 - 12
    d.rectangle([px0, y0 + 36, px1, y0 + 150], fill=(14, 20, 28), outline=amber_dk, width=2)
    d.text((px0 + 8, y0 + 42), "TIBANNA", fill=amber_hi, font=f_xs)
    d.text((px0 + 8, y0 + 55), "104 KPA", fill=green_hi, font=f_sm)
    for seg_i in range(7):
        sy = y0 + 76 + seg_i * 10
        scol = green if seg_i > 1 else amber
        d.rectangle([px0 + 10, sy, px1 - 10, sy + 6], fill=scol)

    # Bottom Starboard Gunner Pod Intercom Link Bar
    d.rounded_rectangle([x0 + 12, y0 + 162, x1 - 12, y1 - 12], radius=6, fill=(16, 36, 48), outline=teal_hi, width=2)
    d.ellipse([x0 + 22, y0 + 178, x0 + 38, y0 + 194], fill=green, outline=green_hi, width=2)
    d.text((x0 + 46, y0 + 172), "STBD GUNNER: ACTIVE", fill=ivory, font=f_sm)
    d.text((x0 + 46, y0 + 190), "COMM CH-07  SYNC OK", fill=teal_hi, font=f_xs)

    # Subtle authentic CRT scanlines & luminous bloom pass
    arr = np.asarray(im, dtype=np.float32)
    arr[::2, :, :] *= 0.90
    glow = Image.fromarray(arr.astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=1.6))
    out_arr = np.clip(arr + np.asarray(glow, dtype=np.float32) * 0.28, 0.0, 255.0).astype(np.uint8)
    out_im = Image.fromarray(out_arr, mode="RGB")

    path = os.path.join(TEX_DIR, "cloud_car_hud_bespin_512.png")
    out_im.save(path, format="PNG")
    return path


# ==============================================================================
# 2. BLENDER 5.3.1 MATERIAL FACTORY (Strict 6-Material Contract & Packed PBR)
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
    mats["orange"] = _make_pbr_mat(
        "CloudCar_Hull_Orange", _gen_hull_orange_2k(),
        normal_strength=0.95, coat_weight=0.42, coat_rough=0.22,
    )
    mats["gunmetal"] = _make_pbr_mat(
        "CloudCar_Interior_Gunmetal", _gen_interior_gunmetal_2k(),
        normal_strength=0.95, coat_weight=0.10, coat_rough=0.34,
    )
    mats["leather"] = _make_pbr_mat(
        "CloudCar_Seat_Leather", _gen_seat_leather_1k(),
        normal_strength=1.05,
    )
    mats["accents"] = _make_pbr_mat(
        "CloudCar_Emissive_Accents", _gen_emissive_accents_512(),
        emissive_strength=2.40, coat_weight=0.75, coat_rough=0.06,
    )

    # ONLY material containing "glass", "canopy", or "window"!
    gmat = bpy.data.materials.new(name="CloudCar_CanopyGlass")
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
    g_bsdf.inputs["Base Color"].default_value = (0.78, 0.88, 0.96, 1.0)
    g_bsdf.inputs["Metallic"].default_value = 0.04
    g_bsdf.inputs["Roughness"].default_value = 0.06
    g_bsdf.inputs["IOR"].default_value = 1.15
    if "Specular IOR Level" in g_bsdf.inputs:
        g_bsdf.inputs["Specular IOR Level"].default_value = 0.40
    g_bsdf.inputs["Alpha"].default_value = 0.14
    g_bsdf.inputs["Coat Weight"].default_value = 0.55
    g_bsdf.inputs["Coat Roughness"].default_value = 0.04
    nt.links.new(g_bsdf.outputs["BSDF"], g_out.inputs["Surface"])
    mats["glass"] = gmat

    # ONLY material containing "hud"! Strictly OPAQUE!
    hmat = bpy.data.materials.new(name="CloudCar_cockpit-HUD")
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
    h_tex.image = _load_packed_image(_gen_hud_bespin_512(), "sRGB")
    nt.links.new(h_tex.outputs["Color"], h_bsdf.inputs["Base Color"])
    nt.links.new(h_tex.outputs["Color"], h_bsdf.inputs["Emission Color"])
    h_bsdf.inputs["Emission Strength"].default_value = 1.65
    h_bsdf.inputs["Roughness"].default_value = 0.16
    h_bsdf.inputs["Metallic"].default_value = 0.05
    h_bsdf.inputs["Alpha"].default_value = 1.0
    h_bsdf.inputs["Coat Weight"].default_value = 0.50
    h_bsdf.inputs["Coat Roughness"].default_value = 0.07
    nt.links.new(h_bsdf.outputs["BSDF"], h_out.inputs["Surface"])
    mats["hud"] = hmat

    return mats


# ==============================================================================
# 3. BMESH HARD-SURFACE GEOMETRY PRIMITIVES (Bevels, Struts, Pipes & Panels)
# ==============================================================================

# UV Zone Shortcuts for our multi-zone 2K/1K PBR atlases
UV_ORANGE = (0.02, 0.62, 0.02, 0.98)
UV_BRONZE = (0.66, 0.80, 0.04, 0.96)
UV_SCORCH = (0.83, 0.99, 0.02, 0.98)

UV_GUNMETAL = (0.02, 0.50, 0.02, 0.98)
UV_ALUMINUM = (0.54, 0.78, 0.02, 0.98)
UV_ENGINE   = (0.82, 0.98, 0.02, 0.98)

UV_LEATHER  = (0.02, 0.42, 0.02, 0.98)
UV_RUBBER   = (0.46, 0.66, 0.02, 0.98)
UV_STRAP    = (0.70, 0.82, 0.02, 0.98)
UV_WG_NAVY  = (0.86, 0.98, 0.04, 0.42)
UV_WG_FACE  = (0.86, 0.98, 0.48, 0.70)
UV_WG_HELM  = (0.86, 0.98, 0.75, 0.96)

UV_ACC_RED   = (0.04, 0.21, 0.08, 0.92)
UV_ACC_AMBER = (0.29, 0.46, 0.08, 0.92)
UV_ACC_TEAL  = (0.54, 0.71, 0.08, 0.92)
UV_ACC_ION   = (0.79, 0.96, 0.08, 0.92)


def _apply_box_uv(bm, scale=1.5, u_min=0.0, u_max=1.0, v_min=0.0, v_max=1.0, faces=None):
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
            loop[uv_layer].uv = (u_min + (uu % 1.0) * du, v_min + (vv % 1.0) * dv)


def _new_obj(name, bm, materials, smooth=True, auto_box_uv=False, uv_scale=1.5):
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
    # Positive yaw turns left-side panel inward toward pilot; positive pitch tilts top away (+Y) so normal aims UP!
    yr = math.radians(yaw_deg)
    pr = math.radians(pitch_deg)
    rot = Matrix.Rotation(yr, 3, "Z") @ Matrix.Rotation(-pr, 3, "X")
    right = (rot @ Vector((1.0, 0.0, 0.0))).normalized()
    up = (rot @ Vector((0.0, 0.0, 1.0))).normalized()
    normal = right.cross(up).normalized()
    assert normal.y < 0.0, f"Panel normal must face pilot (-Y): {normal}"
    return right, up, normal


def _frame_rot_mat(right, up, normal):
    # Columns: X=right, Y=-normal (depth into console), Z=up
    # det([right, -normal, up]) = +1 (right-handed rotation matrix!)
    return Matrix((
        (right.x, -normal.x, up.x),
        (right.y, -normal.y, up.y),
        (right.z, -normal.z, up.z),
    ))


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
                  mat_idx=0, uv_rect=None, uv_scale=2.0):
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
        f1 = bm.faces.new(list(ring_verts[-1]))
        f0.material_index = mat_idx
        f1.material_index = mat_idx
        faces.extend([f0, f1])

    if uv_rect is not None:
        _apply_box_uv(bm, scale=uv_scale, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=uv_scale, faces=faces)
    return faces


def _add_tube_along_points(bm, pts, radius, segs=16, cap=True, mat_idx=0, uv_rect=None, uv_scale=2.2):
    if len(pts) < 2:
        return []
    vec_pts = [Vector(p) for p in pts]
    rings = []
    prev_n = None
    for i, p in enumerate(vec_pts):
        if i == 0:
            tang = (vec_pts[1] - vec_pts[0]).normalized()
        elif i == len(vec_pts) - 1:
            tang = (vec_pts[-1] - vec_pts[-2]).normalized()
        else:
            tang = (vec_pts[i + 1] - vec_pts[i - 1]).normalized()
        if prev_n is None:
            ref = Vector((0.0, 0.0, 1.0)) if abs(tang.z) < 0.9 else Vector((1.0, 0.0, 0.0))
            n_ax = ref.cross(tang).normalized()
        else:
            n_ax = (prev_n - tang * prev_n.dot(tang))
            if n_ax.length < 1e-5:
                ref = Vector((0.0, 0.0, 1.0)) if abs(tang.z) < 0.9 else Vector((1.0, 0.0, 0.0))
                n_ax = ref.cross(tang).normalized()
            else:
                n_ax.normalize()
        b_ax = tang.cross(n_ax).normalized()
        prev_n = n_ax

        rv = []
        for k in range(segs):
            a = 2.0 * math.pi * k / float(segs)
            pt = p + (n_ax * math.cos(a) + b_ax * math.sin(a)) * radius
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

    if cap:
        f0 = bm.faces.new(list(reversed(rings[0])))
        f1 = bm.faces.new(list(rings[-1]))
        f0.material_index = mat_idx
        f1.material_index = mat_idx
        faces.extend([f0, f1])

    if uv_rect is not None:
        _apply_box_uv(bm, scale=uv_scale, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=uv_scale, faces=faces)
    return faces


def _add_chamfer_strut(bm, p0, p1, half_w, half_d, up_hint=None, mat_idx=0, uv_rect=None, uv_scale=1.6):
    # Sleek 8-sided chamfered aerospace canopy strut (zero chunky rectangular boxes!)
    v0, v1 = Vector(p0), Vector(p1)
    axis = v1 - v0
    if axis.length < 1e-5:
        return []
    z_ax = axis.normalized()
    if up_hint is None:
        ref = Vector((0.0, 0.0, 1.0)) if abs(z_ax.z) < 0.9 else Vector((0.0, 1.0, 0.0))
    else:
        ref = Vector(up_hint).normalized()
    x_ax = ref.cross(z_ax)
    if x_ax.length < 1e-5:
        x_ax = Vector((1.0, 0.0, 0.0)).cross(z_ax)
    x_ax.normalize()
    y_ax = z_ax.cross(x_ax).normalized()

    cw = half_w * 0.34
    cd = half_d * 0.34
    prof = [
        ( half_w - cw, -half_d),
        ( half_w,      -half_d + cd),
        ( half_w,       half_d - cd),
        ( half_w - cw,  half_d),
        (-half_w + cw,  half_d),
        (-half_w,       half_d - cd),
        (-half_w,      -half_d + cd),
        (-half_w + cw, -half_d),
    ]
    r0 = [bm.verts.new(v0 + x_ax * px + y_ax * py) for (px, py) in prof]
    r1 = [bm.verts.new(v1 + x_ax * px + y_ax * py) for (px, py) in prof]
    faces = []
    n = len(prof)
    for i in range(n):
        ni = (i + 1) % n
        f = bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
        f.material_index = mat_idx
        faces.append(f)
    f0 = bm.faces.new(list(reversed(r0)))
    f1 = bm.faces.new(list(r1))
    f0.material_index = mat_idx
    f1.material_index = mat_idx
    faces.extend([f0, f1])
    if uv_rect is not None:
        _apply_box_uv(bm, scale=uv_scale, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    return faces


def _add_crt_bezel_hood(bm, center, right, up, normal, scr_w, scr_h,
                        frame_t=0.015, hood_d=0.044, back_d=0.055,
                        mat_frame=0, mat_accent=1, uv_frame=UV_GUNMETAL, uv_bolt=UV_ALUMINUM):
    # Multi-layered beveled aerospace CRT housing with glare hood, backing box & corner bolts
    rmat = _frame_rot_mat(right, up, normal)
    # Recessed dark backing housing behind screen
    _add_bevel_box(
        bm, center - normal * (back_d * 0.5 + 0.004),
        (scr_w + frame_t * 2.1, back_d, scr_h + frame_t * 2.1),
        rot_mat=rmat, bevel_w=0.006, bevel_segs=1, mat_idx=mat_frame, uv_rect=uv_frame,
    )
    # Top overhanging glare hood lip (deepest on top to shade CRT from Bespin sun!)
    _add_bevel_box(
        bm, center + up * (scr_h * 0.5 + frame_t * 0.55) + normal * (hood_d * 0.42),
        (scr_w + frame_t * 2.25, hood_d, frame_t * 1.15),
        rot_mat=rmat, bevel_w=0.0035, bevel_segs=1, mat_idx=mat_frame, uv_rect=uv_frame,
    )
    # Bottom beveled bezel sill
    _add_bevel_box(
        bm, center - up * (scr_h * 0.5 + frame_t * 0.52) + normal * (hood_d * 0.16),
        (scr_w + frame_t * 2.20, hood_d * 0.48, frame_t * 1.08),
        rot_mat=rmat, bevel_w=0.0035, bevel_segs=1, mat_idx=mat_frame, uv_rect=uv_frame,
    )
    # Left & Right tapered bezel cheeks
    for sx in (-1.0, 1.0):
        _add_bevel_box(
            bm, center + right * (sx * (scr_w * 0.5 + frame_t * 0.52)) + normal * (hood_d * 0.28),
            (frame_t * 1.08, hood_d * 0.72, scr_h + frame_t * 0.25),
            rot_mat=rmat, bevel_w=0.0035, bevel_segs=1, mat_idx=mat_frame, uv_rect=uv_frame,
        )
    # 4 machined corner hex fastener bolts on bezel corners
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            bp = (
                center
                + right * (sx * (scr_w * 0.5 + frame_t * 0.55))
                + up * (sz * (scr_h * 0.5 + frame_t * 0.55))
                + normal * (hood_d * 0.34 if sz > 0 else hood_d * 0.26)
            )
            _add_cylinder(
                bm, bp - normal * 0.003, bp + normal * 0.004,
                0.0042, 0.0036, segs=6, bevel_caps=0.0, mat_idx=mat_accent, uv_rect=uv_bolt,
            )


def _add_rotary_knob(bm, base_pos, axis_dir, rad=0.011, height=0.014,
                     mat_metal=0, mat_rubb=1, uv_metal=UV_ALUMINUM, uv_rubb=UV_RUBBER):
    ax = Vector(axis_dir).normalized()
    p0 = Vector(base_pos)
    # Machined flange washer
    _add_cylinder(bm, p0, p0 + ax * 0.003, rad * 1.24, rad * 1.18, segs=24, bevel_caps=0.0008,
                  mat_idx=mat_metal, uv_rect=uv_metal)
    # Knurled main knob drum
    _add_cylinder(bm, p0 + ax * 0.002, p0 + ax * height, rad, rad * 0.92, segs=24, bevel_caps=0.0018,
                  mat_idx=mat_rubb, uv_rect=uv_rubb)
    # Brushed metallic cap disc
    _add_cylinder(bm, p0 + ax * (height - 0.001), p0 + ax * (height + 0.002),
                  rad * 0.68, rad * 0.62, segs=20, bevel_caps=0.0006, mat_idx=mat_metal, uv_rect=uv_metal)


def _add_toggle_switch(bm, base_pos, right, up, normal, guarded=False,
                       mat_metal=0, mat_acc=2, uv_metal=UV_ALUMINUM, uv_guard=UV_ACC_RED):
    p0 = Vector(base_pos)
    rmat = _frame_rot_mat(right, up, normal)
    # Hex mounting nut
    _add_cylinder(bm, p0, p0 + normal * 0.004, 0.0055, 0.0050, segs=6, bevel_caps=0.0,
                  mat_idx=mat_metal, uv_rect=uv_metal)
    # Angled metallic bat lever
    tip = p0 + normal * 0.018 + up * 0.005
    _add_cylinder(bm, p0 + normal * 0.003, tip, 0.0020, 0.0032, segs=10, bevel_caps=0.0,
                  mat_idx=mat_metal, uv_rect=uv_metal)
    if guarded:
        # Flip-up crimson aerospace safety switch guard cowl
        _add_bevel_box(
            bm, p0 + normal * 0.013 + up * 0.006, (0.013, 0.018, 0.014),
            rot_mat=rmat, bevel_w=0.002, bevel_segs=1, mat_idx=mat_acc, uv_rect=uv_guard,
        )


# ==============================================================================
# 4. CURVED TEARDROP COCKPIT TUB, COAMING RIM & KENNER RIBBED FLOOR
# ==============================================================================

def _teardrop_sill_xy(ang):
    # Iconic Kenner / ESB curved teardrop cockpit opening in XY around pilot eye (0,0,0)
    # ang=0 -> straight forward (+Y = +0.74), ang=pi -> aft behind seat (Y = -0.66)
    ca = math.cos(ang)
    sa = math.sin(ang)
    # Narrower curved bow at front (+Y), slightly fuller amidships, smooth curved stern
    if ca >= 0.0:
        y = 0.06 + 0.68 * ca
        hw = 0.475 * (1.0 - 0.16 * (ca ** 2.2))
    else:
        y = 0.06 + 0.72 * ca
        hw = 0.475 * (1.0 - 0.18 * ((-ca) ** 2.0))
    x = sa * hw
    z_sill = -0.175 + 0.022 * max(0.0, ca) + 0.048 * max(0.0, -ca) ** 1.4
    return x, y, z_sill


def _build_cockpit_tub(mats):
    bm = bmesh.new()
    # Materials: 0=orange, 1=gunmetal, 2=leather, 3=accents

    n_seg = 48
    # 1) Curved burnt-orange teardrop outer coaming lip (honoring Kenner Images 0 & 1!)
    # Sculpted 6-ring rolled lip profile around full 360-deg cockpit opening
    coam_prof = [
        # (radial_scale, z_off, mat_idx, uv_rect)
        (0.965, -0.028, 1, UV_GUNMETAL),  # Inner charcoal lip undercut
        (0.985, -0.004, 0, UV_ORANGE),    # Inner rolled orange coaming edge
        (1.018,  0.012, 0, UV_ORANGE),    # Upper rounded orange crest
        (1.068,  0.008, 0, UV_ORANGE),    # Outer upper orange deck rim
        (1.115, -0.018, 0, UV_ORANGE),    # Outer bevel shoulder
        (1.155, -0.062, 0, UV_BRONZE),    # Transition into dark espresso-bronze collar!
    ]
    rings = []
    for (r_sc, z_off, _, _) in coam_prof:
        rv = []
        for k in range(n_seg):
            ang = 2.0 * math.pi * k / float(n_seg)
            sx, sy, sz = _teardrop_sill_xy(ang)
            # Scale radially around tub center (0, 0.04)
            cx_c, cy_c = 0.0, 0.04
            px = cx_c + (sx - cx_c) * r_sc
            py = cy_c + (sy - cy_c) * r_sc
            pz = sz + z_off
            rv.append(bm.verts.new(Vector((px, py, pz))))
        rings.append(rv)

    for ri in range(len(rings) - 1):
        rA, rB = rings[ri], rings[ri + 1]
        m_i = coam_prof[ri + 1][2]
        uv_r = coam_prof[ri + 1][3]
        band_faces = []
        for k in range(n_seg):
            nk = (k + 1) % n_seg
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = m_i
            band_faces.append(f)
        _apply_box_uv(bm, scale=1.4, u_min=uv_r[0], u_max=uv_r[1], v_min=uv_r[2], v_max=uv_r[3], faces=band_faces)

    # 2) Inner Charcoal-Gunmetal Armored Cockpit Tub Wall descending to floor (Z = -0.74)
    wall_prof = [
        (0.965, -0.028),
        (0.945, -0.140),
        (0.895, -0.320),
        (0.790, -0.520),
        (0.680, -0.575),
    ]
    w_rings = []
    for (r_sc, z_rel) in wall_prof:
        rv = []
        for k in range(n_seg):
            ang = 2.0 * math.pi * k / float(n_seg)
            sx, sy, sz = _teardrop_sill_xy(ang)
            cx_c, cy_c = 0.0, 0.04
            px = cx_c + (sx - cx_c) * r_sc
            py = cy_c + (sy - cy_c) * r_sc
            pz = max(-0.74, sz + z_rel)
            rv.append(bm.verts.new(Vector((px, py, pz))))
        w_rings.append(rv)

    wall_faces = []
    for ri in range(len(w_rings) - 1):
        rA, rB = w_rings[ri], w_rings[ri + 1]
        for k in range(n_seg):
            nk = (k + 1) % n_seg
            f = bm.faces.new((rA[nk], rA[k], rB[k], rB[nk]))
            f.material_index = 1
            wall_faces.append(f)
    _apply_box_uv(bm, scale=1.6, u_min=UV_GUNMETAL[0], u_max=UV_GUNMETAL[1],
                  v_min=UV_GUNMETAL[2], v_max=UV_GUNMETAL[3], faces=wall_faces)

    # Close interior floor pan solidly
    f_floor = bm.faces.new(list(w_rings[-1]))
    f_floor.material_index = 1
    _apply_box_uv(bm, scale=1.8, u_min=UV_GUNMETAL[0], u_max=UV_GUNMETAL[1],
                  v_min=UV_GUNMETAL[2], v_max=UV_GUNMETAL[3], faces=[f_floor])

    # 3) Structural Curved Interior Bulkhead Ribs & Padded Side Acoustic Bolsters
    for y_rib in (-0.42, -0.18, 0.08, 0.34, 0.56):
        for sx in (-1.0, 1.0):
            # Curved rib hugging inner sidewall
            pts = [
                (sx * 0.34, y_rib, -0.71),
                (sx * 0.40, y_rib, -0.52),
                (sx * 0.435, y_rib, -0.34),
                (sx * 0.445, y_rib, -0.20),
            ]
            _add_tube_along_points(bm, pts, 0.011, segs=12, mat_idx=1, uv_rect=UV_GUNMETAL)

    # Padded charcoal-leather lower sidewall bolsters tucked flush below curved orange coaming sill
    for sx in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=(sx * 0.426, -0.14, -0.285), size=(0.024, 0.42, 0.044),
            rot_euler=(0.0, sx * math.radians(12.0), 0.0),
            bevel_w=0.008, bevel_segs=2, mat_idx=2, uv_rect=UV_LEATHER,
        )

    # Rear curved insulated acoustic bulkhead behind seat (tucked cleanly inside orange coaming rim!)
    _add_bevel_box(
        bm, center=(0.0, -0.585, -0.455), size=(0.60, 0.055, 0.52),
        bevel_w=0.012, bevel_segs=2, mat_idx=1, uv_rect=UV_GUNMETAL,
    )
    # Recessed quilted acoustic pad panels on rear bulkhead
    for sx in (-0.15, 0.15):
        _add_bevel_box(
            bm, center=(sx, -0.556, -0.355), size=(0.23, 0.020, 0.28),
            bevel_w=0.006, bevel_segs=2, mat_idx=2, uv_rect=UV_LEATHER,
        )

    # 4) Kenner-Heritage Ribbed Metal Anti-Slip Floor Tread Plates (Upgrading Images 0 & 1!)
    _add_bevel_box(
        bm, center=(0.0, 0.18, -0.728), size=(0.56, 1.08, 0.022),
        bevel_w=0.004, bevel_segs=2, mat_idx=1, uv_rect=UV_GUNMETAL,
    )
    # 11 crisp longitudinal brushed-aluminum anti-slip floor ribs + central raised floor spine
    for rx in np.linspace(-0.22, 0.22, 11):
        if abs(rx) < 0.03:
            continue
        _add_bevel_box(
            bm, center=(float(rx), 0.24, -0.713), size=(0.012, 0.88, 0.010),
            bevel_w=0.0025, bevel_segs=2, mat_idx=1, uv_rect=UV_ALUMINUM,
        )
    # Central floor control tunnel housing (honoring Image 1's center floor control ridge!)
    _add_bevel_box(
        bm, center=(0.0, 0.26, -0.692), size=(0.118, 0.78, 0.056),
        bevel_w=0.010, bevel_segs=2, mat_idx=1, uv_rect=UV_GUNMETAL,
    )

    # 5) Dual Articulated Rudder / Yaw Foot Pedals tucked cleanly in forward toe-box
    for sx in (-1.0, 1.0):
        # Steel pedal arm
        _add_cylinder(
            bm, (sx * 0.155, 0.76, -0.54), (sx * 0.155, 0.69, -0.65),
            0.011, 0.010, segs=16, mat_idx=1, uv_rect=UV_ALUMINUM,
        )
        # Ribbed anodized foot pedal pad
        _add_bevel_box(
            bm, center=(sx * 0.155, 0.675, -0.648), size=(0.088, 0.022, 0.125),
            rot_euler=(math.radians(22.0), 0.0, 0.0),
            bevel_w=0.004, bevel_segs=2, mat_idx=1, uv_rect=UV_ALUMINUM,
        )
        # Toe-strap lip
        _add_bevel_box(
            bm, center=(sx * 0.155, 0.655, -0.695), size=(0.088, 0.036, 0.016),
            bevel_w=0.003, bevel_segs=2, mat_idx=2, uv_rect=UV_RUBBER,
        )

    # 6) Braided Hydraulic & Oxygen Hoses snaking along inner tub walls
    for sx in (-1.0, 1.0):
        hose_a = [
            (sx * 0.35, -0.44, -0.46),
            (sx * 0.38, -0.18, -0.48),
            (sx * 0.37,  0.14, -0.52),
            (sx * 0.31,  0.46, -0.50),
            (sx * 0.24,  0.64, -0.44),
        ]
        _add_tube_along_points(bm, hose_a, 0.012, segs=14, mat_idx=1, uv_rect=UV_ALUMINUM)
        hose_b = [
            (sx * 0.36, -0.42, -0.42),
            (sx * 0.39, -0.14, -0.44),
            (sx * 0.38,  0.16, -0.47),
            (sx * 0.32,  0.48, -0.46),
        ]
        _add_tube_along_points(bm, hose_b, 0.008, segs=12, mat_idx=2, uv_rect=UV_RUBBER)
        # Clamping brackets along hoses
        for cy_b in (-0.30, 0.02, 0.32):
            _add_bevel_box(
                bm, center=(sx * 0.382, cy_b, -0.465), size=(0.024, 0.022, 0.056),
                bevel_w=0.003, bevel_segs=2, mat_idx=1, uv_rect=UV_GUNMETAL,
            )

    return _new_obj(
        "CloudCar_CockpitTub", bm,
        [mats["orange"], mats["gunmetal"], mats["leather"], mats["accents"]],
        smooth=True,
    )


# ==============================================================================
# 5. KENNER-HERITAGE STEPPED HORIZONTAL AVIONICS DASHBOARD (4 Front HUD Surfaces)
# ==============================================================================

def _build_avionics_dash(mats):
    bm = bmesh.new()
    # Materials: 0=gunmetal, 1=orange, 2=leather, 3=accents
    hud_frames = {}

    # 1) Continuous Sculpted Arched Glare-Shield Hood sweeping smoothly into left/right coaming shoulders!
    gs_pts = [
        (-0.345, 0.595, -0.184),
        (-0.268, 0.648, -0.156),
        (-0.150, 0.674, -0.142),
        ( 0.000, 0.684, -0.138),
        ( 0.150, 0.674, -0.142),
        ( 0.268, 0.648, -0.156),
        ( 0.345, 0.595, -0.184),
    ]
    # Sculpted curved visor slab spanning gs_pts from front windshield sill back to pilot overhang lip
    gs_rings = []
    # Cross-section offsets in (dY_back, dZ_up)
    gs_prof = [
        ( 0.055, -0.026),  # Forward tucked under windshield sill
        ( 0.055,  0.004),  # Forward top edge
        (-0.035,  0.012),  # Upper glare-shield crown
        (-0.092,  0.002),  # Overhanging eyebrow lip toward pilot
        (-0.092, -0.016),  # Eyebrow bevel bottom
        (-0.030, -0.026),  # Underside ceiling above annunciator
    ]
    for si, (gx, gy, gz) in enumerate(gs_pts):
        # Taper overhang smoothly at the two outer endpoints so it blends seamlessly into tub wall
        end_t = 0.55 if si in (0, len(gs_pts) - 1) else 1.0
        rv = []
        for (dy_o, dz_o) in gs_prof:
            dy_s = dy_o * end_t if dy_o < 0.0 else dy_o
            rv.append(bm.verts.new(Vector((gx, gy + dy_s, gz + dz_o))))
        gs_rings.append(rv)
    gs_faces = []
    n_gp = len(gs_prof)
    for si in range(len(gs_rings) - 1):
        rA, rB = gs_rings[si], gs_rings[si + 1]
        for k in range(n_gp):
            nk = (k + 1) % n_gp
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = 0
            gs_faces.append(f)
    for end_r, rev in ((gs_rings[0], True), (gs_rings[-1], False)):
        f_e = bm.faces.new(list(reversed(end_r)) if rev else list(end_r))
        f_e.material_index = 0
        gs_faces.append(f_e)
    _apply_box_uv(bm, scale=1.5, u_min=UV_GUNMETAL[0], u_max=UV_GUNMETAL[1],
                  v_min=UV_GUNMETAL[2], v_max=UV_GUNMETAL[3], faces=gs_faces)

    # Sleek weathered burnt-orange Bespin accent inlay strip hugging top forward glare-shield ridge
    orange_brow_pts = [(gx, gy + 0.022, gz + 0.012) for (gx, gy, gz) in gs_pts[1:-1]]
    _add_tube_along_points(bm, orange_brow_pts, 0.011, segs=16, mat_idx=1, uv_rect=UV_ORANGE)

    # Structural dashboard backing bulkhead tucked CLEANLY BEHIND all CRT housings (Y = +0.71, front at +0.67!)
    _add_bevel_box(
        bm, center=(0.0, 0.715, -0.355), size=(0.68, 0.088, 0.340),
        bevel_w=0.010, bevel_segs=1, mat_idx=0, uv_rect=UV_GUNMETAL,
    )
    # Recessed lower center knee-well avionics rack + ventilation louver slats (well below CRTs!)
    _add_bevel_box(
        bm, center=(0.0, 0.635, -0.455), size=(0.30, 0.065, 0.095),
        rot_euler=(math.radians(14.0), 0.0, 0.0),
        bevel_w=0.006, bevel_segs=1, mat_idx=0, uv_rect=UV_ENGINE,
    )
    for vz in np.linspace(-0.482, -0.428, 5):
        _add_bevel_box(
            bm, center=(0.0, 0.602, float(vz)), size=(0.24, 0.014, 0.006),
            rot_euler=(math.radians(22.0), 0.0, 0.0),
            bevel_w=0.0015, bevel_segs=1, mat_idx=0, uv_rect=UV_ALUMINUM,
        )

    # 2) UPPER_ANNUNCIATOR Strip (mounted cleanly right beneath curved glare-shield eyebrow!)
    r_ann, u_ann, n_ann = _frame_from_yaw_pitch(0.0, 14.0)
    c_ann = Vector((0.0, 0.618, -0.175))
    w_ann, h_ann = 0.344, 0.042
    _add_crt_bezel_hood(
        bm, c_ann, r_ann, u_ann, n_ann, w_ann, h_ann,
        frame_t=0.010, hood_d=0.028, back_d=0.048,
        mat_frame=0, mat_accent=0, uv_frame=UV_GUNMETAL, uv_bolt=UV_ALUMINUM,
    )
    hud_frames["UPPER_ANNUNCIATOR"] = ("quad", c_ann + n_ann * 0.003, r_ann, u_ann, w_ann, h_ann)

    # 3) CENTER_SCOPE Primary Hooded Bespin Horizon & Targeting CRT (100% Unobstructed!)
    r_cs, u_cs, n_cs = _frame_from_yaw_pitch(0.0, 20.0)
    c_cs = Vector((0.0, 0.600, -0.282))
    w_cs, h_cs = 0.154, 0.144
    _add_crt_bezel_hood(
        bm, c_cs, r_cs, u_cs, n_cs, w_cs, h_cs,
        frame_t=0.015, hood_d=0.046, back_d=0.062,
        mat_frame=0, mat_accent=0, uv_frame=UV_GUNMETAL, uv_bolt=UV_ALUMINUM,
    )
    # Distinctive burnt-orange Ubrikkian accent trim bar along bottom of Center Scope hood
    rmat_cs = _frame_rot_mat(r_cs, u_cs, n_cs)
    _add_bevel_box(
        bm, c_cs - u_cs * (h_cs * 0.5 + 0.021) + n_cs * 0.010,
        (w_cs + 0.018, 0.018, 0.008), rot_mat=rmat_cs,
        bevel_w=0.002, bevel_segs=1, mat_idx=1, uv_rect=UV_ORANGE,
    )
    hud_frames["CENTER_SCOPE"] = ("quad", c_cs + n_cs * 0.003, r_cs, u_cs, w_cs, h_cs)

    # 4) LEFT_RADAR Angled CRT Hood (Kenner Left Blue/Yellow/Green Column - 100% Unobstructed!)
    r_lr, u_lr, n_lr = _frame_from_yaw_pitch(16.0, 20.0)
    c_lr = Vector((-0.190, 0.576, -0.280))
    w_lr, h_lr = 0.116, 0.146
    _add_crt_bezel_hood(
        bm, c_lr, r_lr, u_lr, n_lr, w_lr, h_lr,
        frame_t=0.014, hood_d=0.042, back_d=0.058,
        mat_frame=0, mat_accent=0, uv_frame=UV_GUNMETAL, uv_bolt=UV_ALUMINUM,
    )
    hud_frames["LEFT_RADAR"] = ("quad", c_lr + n_lr * 0.003, r_lr, u_lr, w_lr, h_lr)

    # 5) RIGHT_WEAPONS Angled CRT Hood (Kenner Right Multi-Color Block Grid - 100% Unobstructed!)
    r_rw, u_rw, n_rw = _frame_from_yaw_pitch(-16.0, 20.0)
    c_rw = Vector((0.190, 0.576, -0.280))
    w_rw, h_rw = 0.116, 0.146
    _add_crt_bezel_hood(
        bm, c_rw, r_rw, u_rw, n_rw, w_rw, h_rw,
        frame_t=0.014, hood_d=0.042, back_d=0.058,
        mat_frame=0, mat_accent=0, uv_frame=UV_GUNMETAL, uv_bolt=UV_ALUMINUM,
    )
    hud_frames["RIGHT_WEAPONS"] = ("quad", c_rw + n_rw * 0.003, r_rw, u_rw, w_rw, h_rw)

    # 6) Physical Tactile Dash Sub-Panels below Left/Center/Right CRTs (Knobs, Toggles, Lamps!)
    # Left sub-strip: 3 rotary sensor range/gain dials
    for ki, off_x in enumerate((-0.038, 0.0, 0.038)):
        kp = c_lr + r_lr * off_x - u_lr * (h_lr * 0.5 + 0.034) + n_lr * 0.008
        _add_rotary_knob(bm, kp, n_lr, rad=0.0095, height=0.013, mat_metal=0, mat_rubb=2)
    # Right sub-strip: 3 physical toggle switches (1 crimson-guarded master arm!)
    for ti, off_x in enumerate((-0.036, 0.0, 0.036)):
        tp = c_rw + r_rw * off_x - u_rw * (h_rw * 0.5 + 0.034) + n_rw * 0.008
        _add_toggle_switch(bm, tp, r_rw, u_rw, n_rw, guarded=(ti == 0), mat_metal=0, mat_acc=3)

    # Center sub-strip: 5 tactile backlit square Bespin push-buttons below Center Scope
    btn_uvs = [UV_ACC_RED, UV_ACC_AMBER, UV_ACC_TEAL, UV_ACC_AMBER, UV_ACC_TEAL]
    for bi, uv_b in enumerate(btn_uvs):
        bx = (bi - 2) * 0.030
        bp = c_cs + r_cs * bx - u_cs * (h_cs * 0.5 + 0.040) + n_cs * 0.010
        _add_bevel_box(
            bm, bp, (0.020, 0.012, 0.015), rot_mat=rmat_cs,
            bevel_w=0.002, bevel_segs=1, mat_idx=3, uv_rect=uv_b,
        )

    # Outer corner circular Master Warning / Shield Alert jewel lamps flanking Upper Annunciator
    for sx, uv_j in ((-1.0, UV_ACC_AMBER), (1.0, UV_ACC_RED)):
        jp = c_ann + r_ann * (sx * (w_ann * 0.5 + 0.034)) + n_ann * 0.008
        _add_cylinder(bm, jp - n_ann * 0.004, jp + n_ann * 0.005, 0.012, 0.011, segs=20,
                      mat_idx=0, uv_rect=UV_ALUMINUM)
        _add_cylinder(bm, jp + n_ann * 0.004, jp + n_ann * 0.011, 0.0085, 0.007, segs=20,
                      mat_idx=3, uv_rect=uv_j)

    obj = _new_obj(
        "CloudCar_AvionicsDash", bm,
        [mats["gunmetal"], mats["orange"], mats["leather"], mats["accents"]],
        smooth=True,
    )
    return obj, hud_frames


# ==============================================================================
# 6. SIDE CONSOLES, BESPIN THROTTLE QUADRANT & COMMS ARMREST (2 Side HUDs!)
# ==============================================================================

def _build_side_consoles(mats, hud_frames):
    bm = bmesh.new()
    # Materials: 0=gunmetal, 1=orange, 2=leather, 3=accents

    # Stepped angled structural side console housings tucked CLEANLY BELOW side HUD screens!
    for sx in (-1.0, 1.0):
        # Main sloped side console chassis (sits cleanly beneath side displays at Z <= -0.42!)
        _add_bevel_box(
            bm, center=(sx * 0.375, 0.14, -0.505), size=(0.145, 0.76, 0.175),
            rot_euler=(0.0, sx * math.radians(-14.0), 0.0),
            bevel_w=0.010, bevel_segs=2, mat_idx=0, uv_rect=UV_GUNMETAL,
        )
        # Forward flared lower console plinth supporting the angled side HUD pod from below!
        _add_bevel_box(
            bm, center=(sx * 0.365, 0.415, -0.495), size=(0.140, 0.28, 0.155),
            rot_euler=(math.radians(8.0), sx * math.radians(-14.0), -sx * math.radians(16.0)),
            bevel_w=0.010, bevel_segs=2, mat_idx=0, uv_rect=UV_GUNMETAL,
        )
        # Burnt-orange outer trim accent strip running along side console outer shoulder
        _add_bevel_box(
            bm, center=(sx * 0.426, 0.10, -0.352), size=(0.018, 0.66, 0.020),
            bevel_w=0.004, bevel_segs=1, mat_idx=1, uv_rect=UV_ORANGE,
        )
        # Aft padded weathered charcoal-leather armrest cushion
        _add_bevel_box(
            bm, center=(sx * 0.368, -0.14, -0.388), size=(0.118, 0.24, 0.042),
            rot_euler=(0.0, sx * math.radians(-14.0), 0.0),
            bevel_w=0.012, bevel_segs=2, mat_idx=2, uv_rect=UV_LEATHER,
        )

    # 1) LEFT_SWITCH_TILES (Forward-Left angled inner sub-console: 100% Unobstructed backlit status tiles!)
    r_lt, u_lt, n_lt = _frame_from_yaw_pitch(48.0, 38.0)
    c_lt = Vector((-0.318, 0.352, -0.348))
    w_lt, h_lt = 0.134, 0.127
    _add_crt_bezel_hood(
        bm, c_lt, r_lt, u_lt, n_lt, w_lt, h_lt,
        frame_t=0.011, hood_d=0.018, back_d=0.042,
        mat_frame=0, mat_accent=0, uv_frame=UV_GUNMETAL, uv_bolt=UV_ALUMINUM,
    )
    hud_frames["LEFT_SWITCH_TILES"] = ("quad", c_lt + n_lt * 0.003, r_lt, u_lt, w_lt, h_lt)

    # 2) RIGHT_ATMO_GAUGE (Forward-Right angled inner sub-console: 100% Unobstructed Bespin Altimeter & Gunner Comm!)
    r_ra, u_ra, n_ra = _frame_from_yaw_pitch(-48.0, 38.0)
    c_ra = Vector((0.318, 0.352, -0.348))
    w_ra, h_ra = 0.134, 0.127
    _add_crt_bezel_hood(
        bm, c_ra, r_ra, u_ra, n_ra, w_ra, h_ra,
        frame_t=0.011, hood_d=0.018, back_d=0.042,
        mat_frame=0, mat_accent=0, uv_frame=UV_GUNMETAL, uv_bolt=UV_ALUMINUM,
    )
    hud_frames["RIGHT_ATMO_GAUGE"] = ("quad", c_ra + n_ra * 0.003, r_ra, u_ra, w_ra, h_ra)

    # 3) LEFT SIDE BESPIN REPULSOR & ION THROTTLE QUADRANT (Clearly visible in Dash Close-Up & Cutaway!)
    q_c = Vector((-0.365, 0.155, -0.375))
    q_rot = Euler((0.0, math.radians(14.0), 0.0), "XYZ").to_matrix()
    # Slotted brushed-aluminum quadrant base box
    _add_bevel_box(
        bm, center=q_c, size=(0.115, 0.215, 0.056), rot_mat=q_rot,
        bevel_w=0.006, bevel_segs=2, mat_idx=0, uv_rect=UV_ALUMINUM,
    )
    # Recessed dark dual throttle track slots
    for tx_off in (-0.022, 0.022):
        _add_bevel_box(
            bm, center=q_c + q_rot @ Vector((tx_off, 0.0, 0.024)),
            size=(0.014, 0.175, 0.016), rot_mat=q_rot,
            bevel_w=0.002, bevel_segs=1, mat_idx=0, uv_rect=UV_ENGINE,
        )
    # Calibrated side detent ridge plates
    for sx_d in (-0.048, 0.048):
        _add_bevel_box(
            bm, center=q_c + q_rot @ Vector((sx_d, 0.0, 0.032)),
            size=(0.012, 0.185, 0.018), rot_mat=q_rot,
            bevel_w=0.002, bevel_segs=2, mat_idx=0, uv_rect=UV_GUNMETAL,
        )
    # Dual anodized throttle lever stalks (pitched forward ~18 deg into cruise thrust!)
    top_l = q_c + q_rot @ Vector((-0.022, 0.048, 0.118))
    top_r = q_c + q_rot @ Vector(( 0.022, 0.048, 0.118))
    bot_l = q_c + q_rot @ Vector((-0.022, 0.010, 0.020))
    bot_r = q_c + q_rot @ Vector(( 0.022, 0.010, 0.020))
    _add_cylinder(bm, bot_l, top_l, 0.0075, 0.0065, segs=18, mat_idx=0, uv_rect=UV_ALUMINUM)
    _add_cylinder(bm, bot_r, top_r, 0.0075, 0.0065, segs=18, mat_idx=0, uv_rect=UV_ALUMINUM)
    # Ergonomic knurled rubber T-handle spanning both stalks
    grip_a = q_c + q_rot @ Vector((-0.062, 0.052, 0.122))
    grip_b = q_c + q_rot @ Vector(( 0.062, 0.052, 0.122))
    _add_cylinder(bm, grip_a, grip_b, 0.019, 0.019, segs=24, bevel_caps=0.005,
                  mat_idx=2, uv_rect=UV_RUBBER)
    # Anodized end-caps + crimson Boost-Override thumb button on inner throttle face
    _add_cylinder(bm, grip_a - q_rot @ Vector((0.004, 0, 0)), grip_a + q_rot @ Vector((0.004, 0, 0)),
                  0.016, 0.016, segs=20, mat_idx=0, uv_rect=UV_ALUMINUM)
    _add_cylinder(bm, grip_b - q_rot @ Vector((0.004, 0, 0)), grip_b + q_rot @ Vector((0.008, 0, 0)),
                  0.012, 0.010, segs=20, mat_idx=3, uv_rect=UV_ACC_RED)
    # Friction lock star-wheel on inboard side of throttle quadrant
    fw_p = q_c + q_rot @ Vector((0.058, -0.025, 0.006))
    _add_rotary_knob(bm, fw_p, q_rot @ Vector((1.0, 0.0, 0.0)), rad=0.022, height=0.014,
                     mat_metal=0, mat_rubb=2, uv_metal=UV_ALUMINUM, uv_rubb=UV_RUBBER)

    # 4) RIGHT SIDE WEAPONS & COMMUNICATIONS ARMREST PANEL (Aft of RIGHT_ATMO_GAUGE)
    rc_c = Vector((0.362, 0.145, -0.382))
    r_rc, u_rc, n_rc = _frame_from_yaw_pitch(-74.0, 56.0)
    rmat_rc = _frame_rot_mat(r_rc, u_rc, n_rc)
    # Beveled angled weapon/comms plate
    _add_bevel_box(
        bm, center=rc_c, size=(0.195, 0.024, 0.118), rot_mat=rmat_rc,
        bevel_w=0.005, bevel_segs=2, mat_idx=0, uv_rect=UV_GUNMETAL,
    )
    # Row of 3 crimson-guarded toggle switches (Weapon Link / Shield / Jammer)
    for ti, tx in enumerate((-0.056, -0.016, 0.024)):
        tp = rc_c + r_rc * tx + u_rc * 0.024 + n_rc * 0.012
        _add_toggle_switch(bm, tp, r_rc, u_rc, n_rc, guarded=(ti < 2), mat_metal=0, mat_acc=3)
    # Row of 3 knurled comms rotary gain knobs
    for ki, kx in enumerate((-0.056, -0.012, 0.032)):
        kp = rc_c + r_rc * kx - u_rc * 0.024 + n_rc * 0.012
        _add_rotary_knob(bm, kp, n_rc, rad=0.011, height=0.015, mat_metal=0, mat_rubb=2)
    # Illuminated status push-buttons along aft edge
    for bi, (bz, uvb) in enumerate(((0.022, UV_ACC_AMBER), (-0.002, UV_ACC_TEAL), (-0.026, UV_ACC_RED))):
        bp = rc_c + r_rc * 0.068 + u_rc * bz + n_rc * 0.013
        _add_bevel_box(
            bm, bp, (0.018, 0.010, 0.014), rot_mat=rmat_rc,
            bevel_w=0.002, bevel_segs=2, mat_idx=3, uv_rect=uvb,
        )
    # Machined headset intercom jack + coiled black rubber Wing Guard comm cord!
    jack_p = Vector((0.352, -0.005, -0.355))
    _add_cylinder(bm, jack_p, jack_p + Vector((-0.026, 0.0, 0.010)), 0.009, 0.007, segs=16,
                  mat_idx=0, uv_rect=UV_ALUMINUM)
    coil_pts = []
    for ci in range(28):
        t = ci / 27.0
        ang = t * 6.5 * 2.0 * math.pi
        cy = -0.015 - t * 0.22
        cx = 0.315 + math.cos(ang) * 0.011 + t * 0.035
        cz = -0.375 - math.sin(t * math.pi) * 0.055 + math.sin(ang) * 0.011
        coil_pts.append((cx, cy, cz))
    _add_tube_along_points(bm, coil_pts, 0.0038, segs=10, mat_idx=2, uv_rect=UV_RUBBER)

    return _new_obj(
        "CloudCar_SideConsoles", bm,
        [mats["gunmetal"], mats["orange"], mats["leather"], mats["accents"]],
        smooth=True,
    )


# ==============================================================================
# 7. CENTRAL FLOOR-MOUNTED DUAL-GRIP REPULSOR CONTROL YOKE (Kenner Floor Slot!)
# ==============================================================================

def _build_control_yoke(mats):
    bm = bmesh.new()
    # Materials: 0=gunmetal, 1=orange, 2=leather, 3=accents

    # 1) Bolted Armored Pedestal Base & Ribbed Rubber Bellows Dust Boot on floor tunnel
    base_c = Vector((0.0, 0.455, -0.665))
    _add_cylinder(bm, base_c - Vector((0, 0, 0.015)), base_c + Vector((0, 0, 0.016)),
                  0.072, 0.066, segs=28, bevel_caps=0.004, mat_idx=0, uv_rect=UV_GUNMETAL)
    # 6 hex floor mounting bolts around base flange
    for k in range(6):
        a = k * math.pi / 3.0
        bp = base_c + Vector((math.cos(a) * 0.058, math.sin(a) * 0.058, 0.015))
        _add_cylinder(bm, bp, bp + Vector((0, 0, 0.008)), 0.005, 0.0045, segs=12,
                      mat_idx=0, uv_rect=UV_ALUMINUM)

    # 5-accordion pleated matte black rubber dust boot
    boot_rings = 11
    for bi in range(boot_rings - 1):
        t0 = bi / float(boot_rings - 1)
        t1 = (bi + 1) / float(boot_rings - 1)
        r0 = (0.054 - t0 * 0.022) * (1.14 if bi % 2 == 1 else 0.88)
        r1 = (0.054 - t1 * 0.022) * (1.14 if (bi + 1) % 2 == 1 else 0.88)
        p0 = Vector((0.0, 0.455 - t0 * 0.018, -0.650 + t0 * 0.115))
        p1 = Vector((0.0, 0.455 - t1 * 0.018, -0.650 + t1 * 0.115))
        _add_cylinder(bm, p0, p1, r0, r1, segs=24, cap=(bi == boot_rings - 2),
                      bevel_caps=0.0, mat_idx=2, uv_rect=UV_RUBBER)

    # 2) Articulated Machined Steel Control Column sweeping smoothly up to yoke hub
    col_pts = [
        (0.0, 0.437, -0.538),
        (0.0, 0.432, -0.455),
        (0.0, 0.418, -0.375),
        (0.0, 0.398, -0.338),
    ]
    _add_tube_along_points(bm, col_pts, 0.021, segs=24, mat_idx=0, uv_rect=UV_ALUMINUM)
    # Machined clamp collar & pitch gimbal knuckle halfway up column
    _add_cylinder(bm, (0.0, 0.430, -0.468), (0.0, 0.427, -0.432), 0.029, 0.028, segs=24,
                  bevel_caps=0.003, mat_idx=0, uv_rect=UV_GUNMETAL)

    # 3) Sculpted Center Yoke Hub & Twin Swept Horizontal Crossbar Arms
    hub_c = Vector((0.0, 0.395, -0.335))
    _add_bevel_box(
        bm, center=hub_c, size=(0.088, 0.062, 0.064),
        rot_euler=(math.radians(16.0), 0.0, 0.0),
        bevel_w=0.010, bevel_segs=3, mat_idx=0, uv_rect=UV_GUNMETAL,
    )
    # Circular burnt-orange Bespin Wing Guard medallion on hub face toward pilot
    _add_cylinder(bm, hub_c + Vector((0, -0.026, 0.005)), hub_c + Vector((0, -0.036, 0.008)),
                  0.022, 0.020, segs=24, bevel_caps=0.002, mat_idx=1, uv_rect=UV_ORANGE)
    _add_cylinder(bm, hub_c + Vector((0, -0.035, 0.008)), hub_c + Vector((0, -0.039, 0.009)),
                  0.011, 0.010, segs=20, bevel_caps=0.001, mat_idx=0, uv_rect=UV_ALUMINUM)

    # Twin symmetrical swept yoke arms & sculpted ergonomic hand grips (X = +-0.145)
    # Positioned so twin grip crowns peek cleanly into lower Pilot POV at Z=-0.242 without touching CRTs!
    for sx in (-1.0, 1.0):
        arm_pts = [
            (sx * 0.036, 0.396, -0.336),
            (sx * 0.095, 0.392, -0.342),
            (sx * 0.138, 0.386, -0.336),
            (sx * 0.146, 0.380, -0.320),
        ]
        _add_tube_along_points(bm, arm_pts, 0.0155, segs=20, mat_idx=0, uv_rect=UV_GUNMETAL)

        # Lower flanged grip collar
        g_bot = Vector((sx * 0.146, 0.380, -0.322))
        g_mid = Vector((sx * 0.144, 0.386, -0.278))
        g_top = Vector((sx * 0.136, 0.394, -0.242))
        _add_cylinder(bm, g_bot - Vector((0, 0, 0.010)), g_bot + Vector((0, 0, 0.010)),
                      0.022, 0.021, segs=24, bevel_caps=0.003, mat_idx=0, uv_rect=UV_ALUMINUM)

        # Ergonomic contoured knurled black rubber flight grip (multi-segment swell!)
        grip_rings = [
            (g_bot + Vector((0, 0, 0.008)), 0.0175),
            (g_bot.lerp(g_mid, 0.45),       0.0210),
            (g_mid,                         0.0195),
            (g_mid.lerp(g_top, 0.65),       0.0225),
            (g_top,                         0.0190),
        ]
        for gi in range(len(grip_rings) - 1):
            pA, rA = grip_rings[gi]
            pB, rB = grip_rings[gi + 1]
            _add_cylinder(bm, pA, pB, rA, rB, segs=24, cap=(gi == len(grip_rings) - 2),
                          bevel_caps=0.003 if gi == len(grip_rings) - 2 else 0.0,
                          mat_idx=2, uv_rect=UV_RUBBER)

        # Sculpted top thumb-rest crown housing
        _add_bevel_box(
            bm, center=g_top + Vector((-sx * 0.008, 0.002, 0.004)),
            size=(0.044, 0.042, 0.028),
            rot_euler=(math.radians(14.0), -sx * math.radians(14.0), 0.0),
            bevel_w=0.006, bevel_segs=2, mat_idx=0, uv_rect=UV_GUNMETAL,
        )
        # Glowing Amber 4-way Trim / Target Hat Switch on grip top
        hat_p = g_top + Vector((-sx * 0.014, -0.008, 0.018))
        _add_cylinder(bm, hat_p - Vector((0, 0, 0.006)), hat_p + Vector((0, 0, 0.006)),
                      0.007, 0.0095, segs=20, bevel_caps=0.002, mat_idx=3, uv_rect=UV_ACC_AMBER)
        # Secondary teal thumb button next to hat switch
        tb_p = g_top + Vector((sx * 0.008, -0.014, 0.014))
        _add_cylinder(bm, tb_p, tb_p + Vector((0, -0.008, 0.003)),
                      0.0055, 0.0048, segs=16, mat_idx=3, uv_rect=UV_ACC_TEAL)

        # Crimson curved front Fire Trigger on forward (+Y) face of each grip!
        _add_bevel_box(
            bm, center=g_mid + Vector((0.0, 0.024, 0.010)),
            size=(0.011, 0.018, 0.032),
            rot_euler=(math.radians(-18.0), 0.0, 0.0),
            bevel_w=0.003, bevel_segs=2, mat_idx=3, uv_rect=UV_ACC_RED,
        )

        # Braided umbilical wiring cable looping from underside of yoke arm into dashboard column
        wire_pts = [
            (sx * 0.075, 0.396, -0.352),
            (sx * 0.088, 0.445, -0.415),
            (sx * 0.068, 0.515, -0.455),
            (sx * 0.042, 0.585, -0.430),
        ]
        _add_tube_along_points(bm, wire_pts, 0.0055, segs=12, mat_idx=2, uv_rect=UV_RUBBER)

    return _new_obj(
        "CloudCar_ControlYoke", bm,
        [mats["gunmetal"], mats["orange"], mats["leather"], mats["accents"]],
        smooth=True,
    )


# ==============================================================================
# 8. ICONIC KENNER-HERITAGE WAFFLE-BACK PILOT SEAT & 4-POINT HARNESS
# ==============================================================================

def _build_waffle_seat(mats):
    bm = bmesh.new()
    # Materials: 0=gunmetal, 1=leather, 2=orange

    # 1) Armored Lower Seat Pedestal & Hydraulic Adjustment Rails on Floor
    for sx in (-0.175, 0.175):
        _add_bevel_box(
            bm, center=(sx, -0.22, -0.650), size=(0.046, 0.48, 0.135),
            bevel_w=0.006, bevel_segs=2, mat_idx=0, uv_rect=UV_GUNMETAL,
        )
        _add_cylinder(bm, (sx, -0.40, -0.60), (sx, -0.02, -0.60), 0.012, 0.012, segs=16,
                      mat_idx=0, uv_rect=UV_ALUMINUM)

    # 2) Sculpted Seat Pan Shell + 4-Segment Horizontal Ribbed Seat Cushion (Kenner Image 1!)
    _add_bevel_box(
        bm, center=(0.0, -0.19, -0.562), size=(0.50, 0.52, 0.048),
        rot_euler=(math.radians(5.0), 0.0, 0.0),
        bevel_w=0.012, bevel_segs=2, mat_idx=0, uv_rect=UV_GUNMETAL,
    )
    for ri in range(4):
        ry = -0.36 + ri * 0.115
        rz = -0.526 + ri * 0.009
        _add_bevel_box(
            bm, center=(0.0, ry, rz), size=(0.41, 0.102, 0.048),
            rot_euler=(math.radians(5.0), 0.0, 0.0),
            bevel_w=0.014, bevel_segs=3, mat_idx=1, uv_rect=UV_LEATHER,
        )
    # Raised thigh side bolsters flanking seat pan
    for sx in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=(sx * 0.232, -0.17, -0.492), size=(0.068, 0.49, 0.095),
            rot_euler=(math.radians(5.0), sx * math.radians(-14.0), 0.0),
            bevel_w=0.018, bevel_segs=3, mat_idx=1, uv_rect=UV_LEATHER,
        )

    # 3) ICONIC 3D SCULPTED WAFFLE-GRID MOLDED BACKREST (Honoring Kenner Image 1!)
    # Reclined 14 degrees aft behind pilot eye (Y ~ -0.44..-0.54, zero camera clipping!)
    recline = math.radians(-14.0)
    b_rot = Matrix.Rotation(recline, 3, "X")
    # Forward-facing normal of backrest points along +Y and slightly +Z
    b_center = Vector((0.0, -0.455, -0.225))
    b_w, b_h = 0.435, 0.520

    # Armored outer charcoal-gunmetal backrest structural shell
    _add_bevel_box(
        bm, center=b_center + b_rot @ Vector((0.0, -0.024, 0.0)),
        size=(b_w + 0.050, 0.046, b_h + 0.036), rot_mat=b_rot,
        bevel_w=0.012, bevel_segs=2, mat_idx=0, uv_rect=UV_GUNMETAL,
    )
    # Recessed charcoal-leather padded backing board behind the waffle lattice
    _add_bevel_box(
        bm, center=b_center + b_rot @ Vector((0.0, 0.002, 0.0)),
        size=(b_w - 0.012, 0.016, b_h - 0.012), rot_mat=b_rot,
        bevel_w=0.004, bevel_segs=2, mat_idx=1, uv_rect=UV_LEATHER,
    )
    # Outer raised waffle perimeter border frame
    for sx in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=b_center + b_rot @ Vector((sx * (b_w * 0.5 - 0.012), 0.014, 0.0)),
            size=(0.026, 0.024, b_h), rot_mat=b_rot,
            bevel_w=0.005, bevel_segs=2, mat_idx=0, uv_rect=UV_GUNMETAL,
        )
    for sz in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=b_center + b_rot @ Vector((0.0, 0.014, sz * (b_h * 0.5 - 0.012))),
            size=(b_w, 0.024, 0.026), rot_mat=b_rot,
            bevel_w=0.005, bevel_segs=2, mat_idx=0, uv_rect=UV_GUNMETAL,
        )

    # 3D Waffle-Grid Molded Lattice: 4 interior vertical ribs + 5 interior horizontal ribs -> 5x6 waffle cells!
    n_cols, n_rows = 5, 6
    for ci in range(1, n_cols):
        wx = -b_w * 0.5 + ci * (b_w / float(n_cols))
        _add_bevel_box(
            bm, center=b_center + b_rot @ Vector((wx, 0.015, 0.0)),
            size=(0.013, 0.020, b_h - 0.024), rot_mat=b_rot,
            bevel_w=0.003, bevel_segs=1, mat_idx=0, uv_rect=UV_GUNMETAL,
        )
    for ri in range(1, n_rows):
        wz = -b_h * 0.5 + ri * (b_h / float(n_rows))
        _add_bevel_box(
            bm, center=b_center + b_rot @ Vector((0.0, 0.015, wz)),
            size=(b_w - 0.024, 0.020, 0.013), rot_mat=b_rot,
            bevel_w=0.003, bevel_segs=1, mat_idx=0, uv_rect=UV_GUNMETAL,
        )
    # Subtle domed charcoal-leather ergonomic pads nestled inside each of the 30 waffle cells!
    cell_w = (b_w / float(n_cols)) - 0.020
    cell_h = (b_h / float(n_rows)) - 0.020
    for ci in range(n_cols):
        for ri in range(n_rows):
            cx = -b_w * 0.5 + (ci + 0.5) * (b_w / float(n_cols))
            cz = -b_h * 0.5 + (ri + 0.5) * (b_h / float(n_rows))
            _add_bevel_box(
                bm, center=b_center + b_rot @ Vector((cx, 0.011, cz)),
                size=(cell_w, 0.014, cell_h), rot_mat=b_rot,
                bevel_w=0.004, bevel_segs=1, mat_idx=1, uv_rect=UV_LEATHER,
            )

    # Weathered leather sculpted torso side bolsters hugging the waffle backrest
    for sx in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=b_center + b_rot @ Vector((sx * (b_w * 0.5 + 0.032), 0.028, -0.02)),
            size=(0.068, 0.092, b_h * 0.88),
            rot_mat=b_rot @ Matrix.Rotation(sx * math.radians(-20.0), 3, "Z"),
            bevel_w=0.016, bevel_segs=3, mat_idx=1, uv_rect=UV_LEATHER,
        )

    # 4) Contoured Trapezoidal Padded Headrest (matches Ref 5 headrest visible inside canopy!)
    hr_c = b_center + b_rot @ Vector((0.0, 0.008, b_h * 0.5 + 0.095))
    # Dual machined steel headrest support posts
    for sx in (-0.075, 0.075):
        p0 = b_center + b_rot @ Vector((sx, -0.008, b_h * 0.5 - 0.01))
        p1 = hr_c + b_rot @ Vector((sx, -0.008, -0.055))
        _add_cylinder(bm, p0, p1, 0.011, 0.010, segs=16, mat_idx=0, uv_rect=UV_ALUMINUM)
    # Armored headrest shell + plush leather front cushion
    _add_bevel_box(
        bm, center=hr_c + b_rot @ Vector((0.0, -0.014, 0.0)),
        size=(0.255, 0.048, 0.165), rot_mat=b_rot,
        bevel_w=0.014, bevel_segs=3, mat_idx=0, uv_rect=UV_GUNMETAL,
    )
    _add_bevel_box(
        bm, center=hr_c + b_rot @ Vector((0.0, 0.018, 0.0)),
        size=(0.228, 0.044, 0.142), rot_mat=b_rot,
        bevel_w=0.016, bevel_segs=3, mat_idx=1, uv_rect=UV_LEATHER,
    )
    # Subtle burnt-orange Ubrikkian badge bar on upper back of headrest
    _add_bevel_box(
        bm, center=hr_c + b_rot @ Vector((0.0, -0.038, 0.035)),
        size=(0.145, 0.010, 0.022), rot_mat=b_rot,
        bevel_w=0.003, bevel_segs=2, mat_idx=2, uv_rect=UV_ORANGE,
    )

    # 5) Woven Grey-Taupe Nylon 4-Point Flight Harness & Machined Steel Chest Buckle
    for sx in (-1.0, 1.0):
        # Shoulder pass-through bracket
        _add_bevel_box(
            bm, center=b_center + b_rot @ Vector((sx * 0.118, 0.018, b_h * 0.5 + 0.005)),
            size=(0.068, 0.026, 0.020), rot_mat=b_rot,
            bevel_w=0.004, bevel_segs=2, mat_idx=0, uv_rect=UV_ALUMINUM,
        )
        # Shoulder strap draping cleanly down across waffle grid toward lap buckle
        _add_bevel_box(
            bm, center=b_center + b_rot @ Vector((sx * 0.105, 0.030, 0.015)),
            size=(0.046, 0.009, 0.445),
            rot_mat=b_rot @ Matrix.Rotation(sx * math.radians(-8.0), 3, "Y"),
            bevel_w=0.0025, bevel_segs=2, mat_idx=1, uv_rect=UV_STRAP,
        )
        # Lower lap belt webbing coming from side bolster to central buckle
        _add_bevel_box(
            bm, center=(sx * 0.115, -0.345, -0.455),
            size=(0.185, 0.046, 0.010),
            rot_euler=(math.radians(16.0), sx * math.radians(14.0), sx * math.radians(-16.0)),
            bevel_w=0.0025, bevel_segs=2, mat_idx=1, uv_rect=UV_STRAP,
        )
    # Machined brushed-steel quick-release circular flight buckle resting on cushion
    bkl_p = Vector((0.0, -0.325, -0.458))
    _add_cylinder(bm, bkl_p - Vector((0, 0, 0.008)), bkl_p + Vector((0, 0, 0.010)),
                  0.036, 0.034, segs=24, bevel_caps=0.003, mat_idx=0, uv_rect=UV_ALUMINUM)
    _add_cylinder(bm, bkl_p + Vector((0, 0, 0.009)), bkl_p + Vector((0, 0, 0.014)),
                  0.018, 0.017, segs=20, bevel_caps=0.002, mat_idx=2, uv_rect=UV_ORANGE)

    return _new_obj(
        "CloudCar_WaffleSeat", bm,
        [mats["gunmetal"], mats["leather"], mats["orange"]],
        smooth=True,
    )


# ==============================================================================
# 9. FACETED 5-PANE TRAPEZOIDAL GREENHOUSE FRAME & DORSAL 4-SLOT VENT SCOOP
# ==============================================================================

def _get_greenhouse_corners(x_offset=0.0):
    # Exact Storm IV 5-Pane Faceted Trapezoidal Greenhouse seated flush on teardrop coaming rim!
    dx = x_offset
    return {
        "FL_bot": Vector((dx - 0.315,  0.705, -0.150)),
        "FR_bot": Vector((dx + 0.315,  0.705, -0.150)),
        "FL_top": Vector((dx - 0.222,  0.435,  0.246)),
        "FR_top": Vector((dx + 0.222,  0.435,  0.246)),
        "ML_bot": Vector((dx - 0.468,  0.140, -0.166)),  # Seated directly atop curved teardrop coaming rim!
        "MR_bot": Vector((dx + 0.468,  0.140, -0.166)),
        "RL_bot": Vector((dx - 0.435, -0.340, -0.152)),
        "RR_bot": Vector((dx + 0.435, -0.340, -0.152)),
        "RL_top": Vector((dx - 0.242, -0.255,  0.272)),
        "RR_top": Vector((dx + 0.242, -0.255,  0.272)),
        "BL_bot": Vector((dx - 0.285, -0.560, -0.126)),  # Rear corner pillar base
        "BR_bot": Vector((dx + 0.285, -0.560, -0.126)),
        "BL_top": Vector((dx - 0.185, -0.455,  0.252)),  # Rear roof corner
        "BR_top": Vector((dx + 0.185, -0.455,  0.252)),
    }


def _add_greenhouse_assembly(bm, x_offset=0.0, is_port=True, mat_orange=0, mat_gun=1, mat_rubb=2):
    c = _get_greenhouse_corners(x_offset)
    hw, hd = 0.015, 0.018  # Slender chamfered aerospace struts (generous forward/side visibility!)

    # Primary orange structural canopy struts
    # Curved lower sill struts hug the teardrop coaming rim flush with zero daylight sliver!
    struts = [
        # Front windshield trapezoid frame
        (c["FL_bot"], c["FR_bot"], 0.014, 0.016),
        (c["FL_bot"], c["FL_top"], hw, hd),
        (c["FR_bot"], c["FR_top"], hw, hd),
        (c["FL_top"], c["FR_top"], 0.016, 0.018),
        # Overhead skylight roof side rails & rear roof crossbeam
        (c["FL_top"], c["RL_top"], 0.016, 0.018),
        (c["FR_top"], c["RR_top"], 0.016, 0.018),
        (c["RL_top"], c["RR_top"], 0.018, 0.020),
        # Rear main B-pillars
        (c["RL_bot"], c["RL_top"], 0.017, 0.020),
        (c["RR_bot"], c["RR_top"], 0.017, 0.020),
        # Rear quarter-pane framing connecting to aft bulkhead
        (c["RL_bot"], c["BL_bot"], 0.015, 0.016),
        (c["RR_bot"], c["BR_bot"], 0.015, 0.016),
        (c["RL_top"], c["BL_top"], 0.016, 0.018),
        (c["RR_top"], c["BR_top"], 0.016, 0.018),
        (c["BL_bot"], c["BL_top"], 0.018, 0.020),
        (c["BR_bot"], c["BR_top"], 0.018, 0.020),
        (c["BL_top"], c["BR_top"], 0.018, 0.020),
        (c["BL_bot"], c["BR_bot"], 0.018, 0.020),
    ]
    # Add smooth 5-segment curved sill rails hugging the teardrop coaming rim on left & right
    for side_sign in (-1.0, 1.0):
        sill_pts = []
        for k in range(6):
            # Sweep smoothly along teardrop arc from front corner to rear B-pillar
            ang = side_sign * (0.58 + (2.14 - 0.58) * (k / 5.0))
            sx, sy, sz = _teardrop_sill_xy(ang)
            sill_pts.append(Vector((x_offset + sx * 1.02, sy, sz + 0.006)))
        sill_pts[0] = c["FL_bot"] if side_sign < 0 else c["FR_bot"]
        sill_pts[-1] = c["RL_bot"] if side_sign < 0 else c["RR_bot"]
        for k in range(len(sill_pts) - 1):
            struts.append((sill_pts[k], sill_pts[k + 1], 0.014, 0.015))
    for p0, p1, sw, sd in struts:
        _add_chamfer_strut(bm, p0, p1, sw, sd, mat_idx=mat_orange, uv_rect=UV_ORANGE)
        # Inner dark rubber weather-stripping & gunmetal backing seal on interior face
        if is_port:
            ctr = Vector((x_offset, 0.08, -0.02))
            d0 = (ctr - p0).normalized() * 0.011
            d1 = (ctr - p1).normalized() * 0.011
            _add_chamfer_strut(bm, p0 + d0, p1 + d1, sw * 0.52, sd * 0.45, mat_idx=mat_rubb, uv_rect=UV_RUBBER)

    # Solid curved rear canopy bulkhead fairing between BL/BR pillars (matching Ref 5!)
    _add_bevel_box(
        bm, center=(x_offset, -0.505, 0.058), size=(0.45, 0.042, 0.395),
        rot_euler=(math.radians(-14.0), 0.0, 0.0),
        bevel_w=0.012, bevel_segs=2, mat_idx=mat_orange, uv_rect=UV_ORANGE,
    )

    # ICONIC 4-SLOT DORSAL ROOF INTAKE SCOOP atop aft canopy roof (matching Ref 5 & Ref 3!)
    sc_y0, sc_y1 = -0.22, -0.46
    sc_z0 = 0.275
    # Arched burnt-orange scoop outer fairing
    n_arc = 18
    arc_r_f, arc_r_b = 0.145, 0.115
    f_ring, b_ring = [], []
    for k in range(n_arc + 1):
        a = math.pi * k / float(n_arc)
        # Front lip arched over 4 intake slots
        pf = Vector((x_offset + math.cos(a) * arc_r_f, sc_y0, sc_z0 + math.sin(a) * 0.072))
        pb = Vector((x_offset + math.cos(a) * arc_r_b, sc_y1, sc_z0 - 0.018 + math.sin(a) * 0.048))
        f_ring.append(bm.verts.new(pf))
        b_ring.append(bm.verts.new(pb))
    scoop_faces = []
    for k in range(n_arc):
        f = bm.faces.new((f_ring[k], f_ring[k + 1], b_ring[k + 1], b_ring[k]))
        f.material_index = mat_orange
        scoop_faces.append(f)
    # Close rear & underside of scoop
    f_sb = bm.faces.new(list(reversed(b_ring)))
    f_sb.material_index = mat_orange
    scoop_faces.append(f_sb)
    _apply_box_uv(bm, scale=2.0, u_min=UV_ORANGE[0], u_max=UV_ORANGE[1],
                  v_min=UV_ORANGE[2], v_max=UV_ORANGE[3], faces=scoop_faces)

    # Recessed dark intake plenum + 4 vertical dark-gunmetal splitter fins (4 slots!)
    _add_bevel_box(
        bm, center=(x_offset, sc_y0 - 0.032, sc_z0 + 0.026), size=(0.245, 0.064, 0.052),
        bevel_w=0.004, bevel_segs=2, mat_idx=mat_gun, uv_rect=UV_ENGINE,
    )
    for fi in range(5):
        fx = x_offset - 0.096 + fi * 0.048
        _add_bevel_box(
            bm, center=(fx, sc_y0 - 0.008, sc_z0 + 0.028), size=(0.010, 0.042, 0.052),
            bevel_w=0.002, bevel_segs=1, mat_idx=mat_gun, uv_rect=UV_ALUMINUM,
        )

    # Port-only interior overhead details (grab handles, overhead roof vent grille & micro lamps)
    if is_port:
        # Slim interior gunmetal overhead header beam under front brow (stays cleanly above +28 deg!)
        _add_bevel_box(
            bm, center=(0.0, 0.422, 0.236), size=(0.415, 0.030, 0.022),
            bevel_w=0.004, bevel_segs=2, mat_idx=mat_gun, uv_rect=UV_GUNMETAL,
        )
        # Left & Right overhead interior steel grab handles along roof side rails
        for sx in (-1.0, 1.0):
            gh_pts = [
                (sx * 0.218,  0.22, 0.248),
                (sx * 0.206,  0.19, 0.228),
                (sx * 0.214, -0.04, 0.234),
                (sx * 0.226, -0.07, 0.256),
            ]
            _add_tube_along_points(bm, gh_pts, 0.0075, segs=14, mat_idx=mat_gun, uv_rect=UV_ALUMINUM)
        # Overhead interior climate vent duct housing under rear roof crossbeam
        _add_bevel_box(
            bm, center=(0.0, -0.250, 0.252), size=(0.34, 0.072, 0.028),
            bevel_w=0.005, bevel_segs=2, mat_idx=mat_gun, uv_rect=UV_GUNMETAL,
        )


def _build_greenhouse_struts(mats):
    bm = bmesh.new()
    # Materials: 0=orange, 1=gunmetal, 2=leather
    _add_greenhouse_assembly(bm, x_offset=0.0, is_port=True, mat_orange=0, mat_gun=1, mat_rubb=2)
    return _new_obj(
        "CloudCar_GreenhouseStruts", bm,
        [mats["orange"], mats["gunmetal"], mats["leather"]],
        smooth=True,
    )


# ==============================================================================
# 10. GLASS-VISIBLE EXTERIOR: PORT NOSE, ENGINE NACELLE & STARBOARD GUNNER POD
# ==============================================================================

def _add_upper_pod_cowling(bm, x_offset=0.0, laser_side=-1.0, full_aft_top=False,
                           mat_orange=0, mat_gun=1):
    # Strictly glass-visible UPPER half of a Storm IV Cloud Car Pod (zero unseen underside/gear!)
    # Sculpted multi-station loft matching Ref 5 & Ref 3 iconic tapered teardrop nose
    # with true parametric aerodynamic UVs so panel seams follow nose curvature!
    uv_layer = bm.loops.layers.uv.verify()
    dx = x_offset
    if full_aft_top:
        stations = [
            (-0.98, 0.46, -0.68, -0.26),
            (-0.75, 0.74, -0.72, -0.19),
            (-0.35, 0.89, -0.75, -0.17),
            ( 0.20, 0.92, -0.76, -0.175),
            ( 0.72, 0.88, -0.75, -0.168),
            ( 1.25, 0.80, -0.72, -0.196),
            ( 1.80, 0.67, -0.69, -0.238),
            ( 2.35, 0.52, -0.65, -0.288),
            ( 2.85, 0.35, -0.60, -0.340),
            ( 3.20, 0.19, -0.55, -0.382),
            ( 3.44, 0.04, -0.49, -0.422),
        ]
    else:
        # Port Pod: proudly visible weathered burnt-orange forward nose prow (-6.5..-12.5 deg below horizon!)
        stations = [
            (-0.86, 0.68, -0.72, -0.20),
            (-0.35, 0.88, -0.74, -0.17),
            ( 0.20, 0.91, -0.75, -0.175),
            ( 0.72, 0.87, -0.74, -0.168),
            ( 1.25, 0.79, -0.71, -0.196),
            ( 1.80, 0.66, -0.68, -0.238),
            ( 2.35, 0.51, -0.64, -0.288),
            ( 2.85, 0.34, -0.59, -0.340),
            ( 3.20, 0.19, -0.54, -0.382),
            ( 3.44, 0.04, -0.48, -0.422),
        ]

    n_arc = 28
    rings = []
    for si, (sy, hw, zb, zc) in enumerate(stations):
        rv = []
        v_len = (sy + 1.0) / 4.5
        for k in range(n_arc + 1):
            t = k / float(n_arc)  # 0 (right beltline) -> 0.5 (top crest) -> 1.0 (left beltline)
            ang = math.pi * t
            px = dx + math.cos(ang) * hw
            sa = math.sin(ang)
            pz = zb + (zc - zb) * (sa ** 0.76)
            if not full_aft_top and (-0.70 <= sy <= 0.72):
                if abs(px - dx) < 0.50 and sy < 0.70:
                    pz = min(pz, -0.36 - (sa ** 2.0) * 0.08)
            rv.append((bm.verts.new(Vector((px, sy, pz))), t, v_len))
        rings.append(rv)

    for si in range(len(rings) - 1):
        rA, rB = rings[si], rings[si + 1]
        y_mid = 0.5 * (stations[si][0] + stations[si + 1][0])
        is_nose_cap = (y_mid > 2.95)
        u0, u1, v0, v1 = UV_BRONZE if is_nose_cap else UV_ORANGE
        for k in range(n_arc):
            if not full_aft_top:
                cx_m = 0.25 * (rA[k][0].co.x + rA[k + 1][0].co.x + rB[k][0].co.x + rB[k + 1][0].co.x)
                cy_m = 0.25 * (rA[k][0].co.y + rA[k + 1][0].co.y + rB[k][0].co.y + rB[k + 1][0].co.y)
                if -0.66 < cy_m < 0.68 and abs(cx_m - dx) < 0.50:
                    continue
            f = bm.faces.new((rA[k][0], rA[k + 1][0], rB[k + 1][0], rB[k][0]))
            f.material_index = mat_orange
            for lp, (tv, vv) in zip(
                f.loops,
                [(rA[k][1], rA[k][2]), (rA[k + 1][1], rA[k + 1][2]),
                 (rB[k + 1][1], rB[k + 1][2]), (rB[k][1], rB[k][2])],
            ):
                lp[uv_layer].uv = (u0 + tv * (u1 - u0), v0 + (vv % 1.0) * (v1 - v0))

    # Close front rounded bronze nose cap tip cleanly
    v_tip = bm.verts.new(Vector((dx, 3.49, -0.448)))
    tip_faces = []
    for k in range(n_arc):
        f = bm.faces.new((rings[-1][k][0], rings[-1][k + 1][0], v_tip))
        f.material_index = mat_orange
        tip_faces.append(f)
    _apply_box_uv(bm, scale=1.2, u_min=UV_BRONZE[0], u_max=UV_BRONZE[1],
                  v_min=UV_BRONZE[2], v_max=UV_BRONZE[3], faces=tip_faces)

    # Watertight Sculpted Two-Tone Dark Espresso-Bronze Canopy Base Collar (Ref 5!)
    col_segs = 36
    c_top, c_bot = [], []
    for k in range(col_segs):
        ang = 2.0 * math.pi * k / float(col_segs)
        sx, sy, sz = _teardrop_sill_xy(ang)
        ca = math.cos(ang)
        p_t = Vector((dx + sx * 1.11, 0.04 + (sy - 0.04) * 1.11, sz - 0.042))
        y_b = 0.06 + (sy - 0.04) * (1.48 if ca > 0 else 1.24)
        x_b = dx + sx * (1.38 if ca > 0 else 1.36)
        z_b = sz - (0.165 if ca > 0 else 0.285)  # Sweeps cleanly deep into rear/side pod hull with zero gap!
        p_b = Vector((x_b, y_b, z_b))
        c_top.append(bm.verts.new(p_t))
        c_bot.append(bm.verts.new(p_b))
    col_faces = []
    for k in range(col_segs):
        nk = (k + 1) % col_segs
        f = bm.faces.new((c_top[k], c_top[nk], c_bot[nk], c_bot[k]))
        f.material_index = mat_orange
        col_faces.append(f)
    _apply_box_uv(bm, scale=1.0, u_min=UV_BRONZE[0], u_max=UV_BRONZE[1],
                  v_min=UV_BRONZE[2], v_max=UV_BRONZE[3], faces=col_faces)

    # Raised bronze-trimmed rub-rail along outer nose beltline
    for sx_r in (-1.0, 1.0):
        rail_pts = [
            (dx + sx_r * hw * 0.99, sy, zb + 0.025)
            for (sy, hw, zb, _) in stations if sy >= -0.35
        ]
        _add_tube_along_points(bm, rail_pts, 0.017, segs=12, mat_idx=mat_orange, uv_rect=UV_BRONZE)

    # Subtle flush center hood spine seam & 3 iconic dorsal nose fasteners (Ref 3 & Ref 5!)
    spine_pts = [(dx, sy, zc + 0.005) for (sy, _, _, zc) in stations if sy >= 0.90]
    _add_tube_along_points(bm, spine_pts, 0.006, segs=10, mat_idx=mat_orange, uv_rect=UV_BRONZE)
    for px_s in (-0.17, 0.0, 0.17):
        _add_cylinder(
            bm, (dx + px_s, 1.32, -0.225), (dx + px_s, 1.32, -0.198),
            0.024, 0.018, segs=20, bevel_caps=0.003, mat_idx=mat_orange, uv_rect=UV_BRONZE,
        )

    # FLUSH RECESSED OUTER NOSE LASER BLASTER & CARBON BLAST-SCORCH (Ref 5!)
    # Hugs the curved upper-outer shoulder cleanly instead of protruding like a box!
    lx = dx + laser_side * 0.445
    ly_base = 1.98
    lz_base = -0.352
    # Curved aerodynamic blister/scorch fairing flush with outer hull slope
    _add_bevel_box(
        bm, center=(lx, ly_base - 0.12, lz_base + 0.002),
        size=(0.175, 0.64, 0.032),
        rot_euler=(math.radians(-6.5), laser_side * math.radians(31.0), -laser_side * math.radians(15.0)),
        bevel_w=0.012, bevel_segs=2, mat_idx=mat_orange, uv_rect=UV_SCORCH, uv_scale=1.5,
    )
    # Recessed dark gun-trough pocket nestled flush into blister
    _add_bevel_box(
        bm, center=(lx + laser_side * 0.008, ly_base + 0.03, lz_base + 0.010),
        size=(0.088, 0.30, 0.042),
        rot_euler=(math.radians(-6.5), laser_side * math.radians(30.0), -laser_side * math.radians(14.0)),
        bevel_w=0.008, bevel_segs=2, mat_idx=mat_gun, uv_rect=UV_ENGINE,
    )
    # Multi-ring machined dark-gunmetal blaster cannon barrel tucked into recess!
    b_p0 = Vector((lx + laser_side * 0.012, ly_base - 0.05, lz_base + 0.018))
    b_p1 = Vector((lx + laser_side * 0.018, ly_base + 0.24, lz_base - 0.012))
    b_p2 = Vector((lx + laser_side * 0.020, ly_base + 0.36, lz_base - 0.025))
    _add_cylinder(bm, b_p0, b_p1, 0.028, 0.022, segs=24, bevel_caps=0.003, mat_idx=mat_gun, uv_rect=UV_ENGINE)
    _add_cylinder(bm, b_p1, b_p2, 0.017, 0.015, segs=24, bevel_caps=0.002, mat_idx=mat_gun, uv_rect=UV_ALUMINUM)
    for t_c in (0.30, 0.62):
        pc0 = b_p0.lerp(b_p1, t_c)
        pc1 = b_p0.lerp(b_p1, t_c + 0.07)
        _add_cylinder(bm, pc0, pc1, 0.032, 0.032, segs=20, bevel_caps=0.002, mat_idx=mat_gun, uv_rect=UV_GUNMETAL)


def _add_central_engine_nacelle(bm, mat_orange=0, mat_gun=1, mat_acc=3):
    # Connecting Cross-Spar + Sleek Low-Slung Ribbed Central Ion Engine Nacelle (Ref 5 & Ref 3!)
    # Positioned slightly forward & lower so BOTH twin curved intake louvers AND cooling ribs shine in Panel 2!
    nx = NACELLE_X  # +1.65 m

    # 1) Tapered Aerodynamic Burnt-Orange Connecting Cross-Spar (Port Pod -> Nacelle -> Starboard Pod)
    for (x0, x1) in ((0.76, nx - 0.34), (nx + 0.34, STARBOARD_X - 0.76)):
        cx = 0.5 * (x0 + x1)
        w = x1 - x0
        _add_bevel_box(
            bm, center=(cx, 0.28, -0.52), size=(w + 0.16, 0.72, 0.145),
            bevel_w=0.022, bevel_segs=2, mat_idx=mat_orange, uv_rect=UV_ORANGE,
        )
        # Bronze leading-edge trim strip & aft structural conduit pipes
        _add_bevel_box(
            bm, center=(cx, 0.63, -0.525), size=(w + 0.10, 0.068, 0.105),
            bevel_w=0.016, bevel_segs=2, mat_idx=mat_orange, uv_rect=UV_BRONZE,
        )
        for cz_p in (-0.47, -0.55):
            _add_cylinder(
                bm, (x0 - 0.04, -0.10, cz_p), (x1 + 0.04, -0.10, cz_p),
                0.020, 0.020, segs=16, mat_idx=mat_gun, uv_rect=UV_ENGINE,
            )

    # 2) Sleek Central Ion Engine Nacelle Core Housing (Y = -0.34..+1.06, Z = -0.68..-0.28)
    _add_bevel_box(
        bm, center=(nx, 0.36, -0.475), size=(0.74, 1.18, 0.38),
        bevel_w=0.032, bevel_segs=2, mat_idx=mat_orange, uv_rect=UV_ORANGE,
    )
    # Raised weathered burnt-orange dorsal center spine ridge running down top of nacelle
    _add_bevel_box(
        bm, center=(nx, 0.26, -0.275), size=(0.22, 1.12, 0.068),
        bevel_w=0.015, bevel_segs=2, mat_idx=mat_orange, uv_rect=UV_ORANGE,
    )

    # 3) Iconic Forward Twin Intake Scoops with Convex Curved Horizontal Gunmetal Louvers (Ref 5!)
    for sx in (-1.0, 1.0):
        ix = nx + sx * 0.190
        # Chamfered burnt-orange outer intake cowling lip
        _add_bevel_box(
            bm, center=(ix, 0.94, -0.475), size=(0.35, 0.22, 0.37),
            bevel_w=0.026, bevel_segs=2, mat_idx=mat_orange, uv_rect=UV_ORANGE,
        )
        # Deep dark intake throat cavity
        _add_bevel_box(
            bm, center=(ix, 1.02, -0.475), size=(0.27, 0.11, 0.28),
            bevel_w=0.012, bevel_segs=1, mat_idx=mat_gun, uv_rect=UV_ENGINE,
        )
        # 6 crisp 3D slightly-convex curved horizontal metallic intake louvers catching Bespin light!
        for li in range(6):
            lz = -0.585 + li * 0.044
            curve_pts = [
                (ix - 0.132, 1.032, lz),
                (ix - 0.068, 1.064, lz + 0.004),
                (ix,         1.074, lz + 0.005),
                (ix + 0.068, 1.064, lz + 0.004),
                (ix + 0.132, 1.032, lz),
            ]
            _add_tube_along_points(bm, curve_pts, 0.0085, segs=10, mat_idx=mat_gun, uv_rect=UV_ALUMINUM)
        # Vertical intake splitter rib
        _add_bevel_box(
            bm, center=(ix, 1.062, -0.475), size=(0.015, 0.056, 0.27),
            bevel_w=0.003, bevel_segs=1, mat_idx=mat_gun, uv_rect=UV_GUNMETAL,
        )

    # 4) Aft Finned Dark-Gunmetal Cooling Radiator Ribs straddling dorsal spine (Ref 5!)
    for fi in range(7):
        fy = -0.18 + fi * 0.092
        for sx in (-1.0, 1.0):
            _add_bevel_box(
                bm, center=(nx + sx * 0.255, fy, -0.445), size=(0.27, 0.040, 0.385),
                bevel_w=0.009, bevel_segs=1, mat_idx=mat_gun, uv_rect=UV_ENGINE,
            )
            _add_bevel_box(
                bm, center=(nx + sx * 0.390, fy, -0.445), size=(0.016, 0.030, 0.34),
                bevel_w=0.004, bevel_segs=1, mat_idx=mat_gun, uv_rect=UV_ALUMINUM,
            )

    # 5) Rear Ion Engine Thruster Nozzle Lip & Cool Bespin Cyan-Blue Glow Bars
    _add_bevel_box(
        bm, center=(nx, -0.28, -0.475), size=(0.58, 0.14, 0.27),
        bevel_w=0.016, bevel_segs=2, mat_idx=mat_gun, uv_rect=UV_ENGINE,
    )
    for gz in (-0.43, -0.52):
        _add_bevel_box(
            bm, center=(nx, -0.345, gz), size=(0.46, 0.030, 0.056),
            bevel_w=0.005, bevel_segs=1, mat_idx=mat_acc, uv_rect=UV_ACC_ION,
        )


def _add_starboard_gunner_pod(bm, mat_orange=0, mat_gun=1, mat_leath=2, mat_acc=3):
    # Glass-visible UPPER half of Starboard (Gunner) Pod + Faceted 5-Pane Canopy + Wing Guard Gunner!
    gx = STARBOARD_X  # +3.30 m

    # 1) Starboard Upper Pod Cowling, Nose Cap, Collar & Outer-Right Recessed Blaster
    _add_upper_pod_cowling(
        bm, x_offset=gx, laser_side=1.0, full_aft_top=True,
        mat_orange=mat_orange, mat_gun=mat_gun,
    )

    # 2) Starboard Curved Orange Coaming Rim & Dark Interior Gunner Tub
    _add_cylinder(
        bm, (gx, 0.05, -0.22), (gx, 0.05, -0.155), 0.48, 0.45, segs=28,
        bevel_caps=0.015, mat_idx=mat_orange, uv_rect=UV_ORANGE,
    )
    _add_bevel_box(
        bm, center=(gx, 0.05, -0.26), size=(0.72, 1.10, 0.22),
        bevel_w=0.020, bevel_segs=2, mat_idx=mat_gun, uv_rect=UV_GUNMETAL,
    )

    # 3) Matching Faceted 5-Pane Starboard Canopy Struts + 4-Slot Dorsal Roof Scoop
    _add_greenhouse_assembly(
        bm, x_offset=gx, is_port=False, mat_orange=mat_orange, mat_gun=mat_gun, mat_rubb=mat_leath,
    )

    # 4) Starboard Gunner Seat Headrest, Targeting Console & Bespin Wing Guard Gunner Silhouette!
    # Gunner seat headrest behind gunner
    _add_bevel_box(
        bm, center=(gx, -0.44, 0.02), size=(0.28, 0.075, 0.36),
        rot_euler=(math.radians(-14.0), 0.0, 0.0),
        bevel_w=0.016, bevel_segs=2, mat_idx=mat_leath, uv_rect=UV_LEATHER,
    )
    # Gunner forward targeting dash & glowing amber scope facing gunner
    _add_bevel_box(
        bm, center=(gx, 0.56, -0.18), size=(0.54, 0.22, 0.16),
        bevel_w=0.012, bevel_segs=2, mat_idx=mat_gun, uv_rect=UV_GUNMETAL,
    )
    _add_bevel_box(
        bm, center=(gx, 0.44, -0.14), size=(0.24, 0.024, 0.085),
        rot_euler=(math.radians(-18.0), 0.0, 0.0),
        bevel_w=0.004, bevel_segs=2, mat_idx=mat_acc, uv_rect=UV_ACC_AMBER,
    )

    # Canonical ESB Bespin Cloud Car Pilot Gunner (burnt-orange flight suit, armored chest box,
    # and iconic double-lobed white/silver-grey ESB Cloud Car Pilot helmet with dark dual-eye goggles!)
    # Torso & broad shoulders in weathered orange Cloud Car Pilot flight suit
    _add_bevel_box(
        bm, center=(gx, -0.06, -0.18), size=(0.39, 0.21, 0.30),
        rot_euler=(math.radians(8.0), 0.0, 0.0),
        bevel_w=0.044, bevel_segs=3, mat_idx=mat_orange, uv_rect=UV_ORANGE,
    )
    # Padded charcoal chest life-support box & dual shoulder harness straps
    _add_bevel_box(
        bm, center=(gx, 0.042, -0.155), size=(0.175, 0.045, 0.145),
        rot_euler=(math.radians(8.0), 0.0, 0.0),
        bevel_w=0.008, bevel_segs=2, mat_idx=mat_gun, uv_rect=UV_GUNMETAL,
    )
    for sx in (-0.11, 0.11):
        _add_bevel_box(
            bm, center=(gx + sx, -0.02, -0.065), size=(0.048, 0.18, 0.032),
            rot_euler=(math.radians(10.0), 0.0, 0.0),
            bevel_w=0.006, bevel_segs=2, mat_idx=mat_leath, uv_rect=UV_LEATHER,
        )
    # Armored orange-flight-suit arms & dark gauntlets reaching forward to gunner yoke
    for sx in (-1.0, 1.0):
        arm_pts = [
            (gx + sx * 0.185, -0.05, -0.095),
            (gx + sx * 0.195,  0.14, -0.165),
            (gx + sx * 0.130,  0.34, -0.155),
        ]
        _add_tube_along_points(bm, arm_pts, 0.044, segs=16, mat_idx=mat_orange, uv_rect=UV_ORANGE)
        _add_cylinder(bm, (gx + sx * 0.145, 0.28, -0.158), (gx + sx * 0.125, 0.36, -0.152),
                      0.038, 0.034, segs=16, mat_idx=mat_leath, uv_rect=UV_LEATHER)

    # Neck collar & ESB Cloud Car Pilot Dual-Lobe Helmet (turned ~12 deg left toward pilot pod!)
    head_c = Vector((gx, -0.02, 0.048))
    h_rot = Euler((math.radians(-4.0), 0.0, math.radians(12.0)), "XYZ").to_matrix()
    # Dark ribbed neck seal
    _add_cylinder(bm, (gx, -0.04, -0.055), (gx, -0.02, 0.008), 0.058, 0.052, segs=18,
                  mat_idx=mat_leath, uv_rect=UV_RUBBER)
    # Recessed lower face/jaw + dark respirator chin guard
    _add_bevel_box(
        bm, center=head_c + h_rot @ Vector((0.0, 0.015, -0.018)),
        size=(0.128, 0.150, 0.125), rot_mat=h_rot,
        bevel_w=0.028, bevel_segs=2, mat_idx=mat_leath, uv_rect=UV_WG_FACE,
    )
    _add_bevel_box(
        bm, center=head_c + h_rot @ Vector((0.0, 0.072, -0.048)),
        size=(0.088, 0.048, 0.056), rot_mat=h_rot,
        bevel_w=0.010, bevel_segs=2, mat_idx=mat_gun, uv_rect=UV_GUNMETAL,
    )
    # Iconic ESB Faceted White/Silver-Grey Cloud Car Pilot Helmet Main Crown & Forehead Ridge
    _add_bevel_box(
        bm, center=head_c + h_rot @ Vector((0.0, -0.012, 0.042)),
        size=(0.172, 0.212, 0.148), rot_mat=h_rot,
        bevel_w=0.034, bevel_segs=2, mat_idx=mat_gun, uv_rect=UV_ALUMINUM,
    )
    # Raised central dorsal helmet spine crest (distinct ESB twin-pod pilot profile!)
    _add_bevel_box(
        bm, center=head_c + h_rot @ Vector((0.0, -0.010, 0.112)),
        size=(0.044, 0.190, 0.032), rot_mat=h_rot,
        bevel_w=0.008, bevel_segs=2, mat_idx=mat_gun, uv_rect=UV_ALUMINUM,
    )
    # Iconic ESB Twin Side Ear-Lobe Communications Pods flanking the helmet
    for sx in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=head_c + h_rot @ Vector((sx * 0.098, -0.012, 0.016)),
            size=(0.044, 0.135, 0.138), rot_mat=h_rot,
            bevel_w=0.016, bevel_segs=2, mat_idx=mat_gun, uv_rect=UV_ALUMINUM,
        )
        # Recessed dark circular acoustic disc on each ear lobe
        ep0 = head_c + h_rot @ Vector((sx * 0.114, -0.010, 0.012))
        ep1 = head_c + h_rot @ Vector((sx * 0.125, -0.010, 0.012))
        _add_cylinder(bm, ep0, ep1, 0.036, 0.032, segs=18, mat_idx=mat_gun, uv_rect=UV_ENGINE)
        # Ribbed black oxygen hose sweeping from chin respirator down to chest box
        hose_pts = [
            head_c + h_rot @ Vector((sx * 0.038, 0.072, -0.058)),
            Vector((gx + sx * 0.068, 0.078, -0.088)),
            Vector((gx + sx * 0.058, 0.056, -0.145)),
        ]
        _add_tube_along_points(bm, hose_pts, 0.011, segs=10, mat_idx=mat_leath, uv_rect=UV_RUBBER)
    # Sharp Recessed Dark Smoked Dual-Lens Flight Visor Goggles & Brow Hood
    _add_bevel_box(
        bm, center=head_c + h_rot @ Vector((0.0, 0.078, 0.046)),
        size=(0.156, 0.052, 0.022), rot_mat=h_rot,
        bevel_w=0.005, bevel_segs=2, mat_idx=mat_gun, uv_rect=UV_ALUMINUM,
    )
    _add_bevel_box(
        bm, center=head_c + h_rot @ Vector((0.0, 0.076, 0.016)),
        size=(0.146, 0.040, 0.052), rot_mat=h_rot,
        bevel_w=0.009, bevel_segs=2, mat_idx=mat_gun, uv_rect=UV_ENGINE,
    )


def _build_visible_exterior(mats):
    bm = bmesh.new()
    # Materials: 0=orange, 1=gunmetal, 2=leather, 3=accents
    # 1. Glass-visible Port Pod forward nose & outer-left laser blaster
    _add_upper_pod_cowling(bm, x_offset=0.0, laser_side=-1.0, full_aft_top=False, mat_orange=0, mat_gun=1)
    # 2. Tapered Cross-Spar & Ribbed Central Ion Engine Nacelle
    _add_central_engine_nacelle(bm, mat_orange=0, mat_gun=1, mat_acc=3)
    # 3. Upper Half of Starboard Gunner Pod + Canopy Frame + Wing Guard Gunner Silhouette
    _add_starboard_gunner_pod(bm, mat_orange=0, mat_gun=1, mat_leath=2, mat_acc=3)

    return _new_obj(
        "CloudCar_VisibleExterior", bm,
        [mats["orange"], mats["gunmetal"], mats["leather"], mats["accents"]],
        smooth=True,
    )


# ==============================================================================
# 11. LIGHTLY-TINTED CURVED 5-PANE CANOPY GLASS (CloudCar_CanopyGlass ONLY!)
# ==============================================================================

def _add_curved_pane(bm, uv_layer, p_bl, p_br, p_tr, p_tl, bulge_dir, bulge_amt=0.014, nu=6, nv=6):
    # Subdivided gently-crowned aerospace glass pane so reflections sweep naturally across the glass!
    grid = []
    for iv in range(nv + 1):
        v = iv / float(nv)
        row = []
        for iu in range(nu + 1):
            u = iu / float(nu)
            p_b = p_bl.lerp(p_br, u)
            p_t = p_tl.lerp(p_tr, u)
            pt = p_b.lerp(p_t, v)
            crown = math.sin(u * math.pi) * math.sin(v * math.pi) * bulge_amt
            pt = pt + bulge_dir * crown
            row.append((bm.verts.new(pt), u, v))
        grid.append(row)
    for iv in range(nv):
        for iu in range(nu):
            v00 = grid[iv][iu]
            v10 = grid[iv][iu + 1]
            v11 = grid[iv + 1][iu + 1]
            v01 = grid[iv + 1][iu]
            f = bm.faces.new((v00[0], v10[0], v11[0], v01[0]))
            f.material_index = 0
            f.loops[0][uv_layer].uv = (v00[1], v00[2])
            f.loops[1][uv_layer].uv = (v10[1], v10[2])
            f.loops[2][uv_layer].uv = (v11[1], v11[2])
            f.loops[3][uv_layer].uv = (v01[1], v01[2])


def _build_canopy_glass(mats):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    for dx in (0.0, STARBOARD_X):
        c = _get_greenhouse_corners(dx)
        # Pane 1: Sloped Trapezoidal Front Windshield
        _add_curved_pane(
            bm, uv_layer, c["FL_bot"], c["FR_bot"], c["FR_top"], c["FL_top"],
            Vector((0.0, 0.72, 0.69)).normalized(), bulge_amt=0.014, nu=6, nv=6,
        )
        # Pane 2: Left Main Trapezoidal Side Window (2 smooth segments matching curved sill)
        lm_top = c["FL_top"].lerp(c["RL_top"], 0.45)
        _add_curved_pane(
            bm, uv_layer, c["ML_bot"], c["FL_bot"], c["FL_top"], lm_top,
            Vector((-0.94, 0.14, 0.30)).normalized(), bulge_amt=0.012, nu=4, nv=5,
        )
        _add_curved_pane(
            bm, uv_layer, c["RL_bot"], c["ML_bot"], lm_top, c["RL_top"],
            Vector((-0.94, -0.06, 0.30)).normalized(), bulge_amt=0.012, nu=4, nv=5,
        )
        # Pane 3: Right Main Trapezoidal Side Window
        rm_top = c["FR_top"].lerp(c["RR_top"], 0.45)
        _add_curved_pane(
            bm, uv_layer, c["FR_bot"], c["MR_bot"], rm_top, c["FR_top"],
            Vector((0.94, 0.14, 0.30)).normalized(), bulge_amt=0.012, nu=4, nv=5,
        )
        _add_curved_pane(
            bm, uv_layer, c["MR_bot"], c["RR_bot"], c["RR_top"], rm_top,
            Vector((0.94, -0.06, 0.30)).normalized(), bulge_amt=0.012, nu=4, nv=5,
        )
        # Pane 4: Overhead Trapezoidal Roof Skylight Window
        _add_curved_pane(
            bm, uv_layer, c["FL_top"], c["FR_top"], c["RR_top"], c["RL_top"],
            Vector((0.0, 0.0, 1.0)), bulge_amt=0.012, nu=5, nv=5,
        )
        # Pane 5a & 5b: Narrow Rear Quarter Panes flanking aft bulkhead
        _add_curved_pane(
            bm, uv_layer, c["BL_bot"], c["RL_bot"], c["RL_top"], c["BL_top"],
            Vector((-0.85, -0.45, 0.25)).normalized(), bulge_amt=0.008, nu=3, nv=4,
        )
        _add_curved_pane(
            bm, uv_layer, c["RR_bot"], c["BR_bot"], c["BR_top"], c["RR_top"],
            Vector((0.85, -0.45, 0.25)).normalized(), bulge_amt=0.008, nu=3, nv=4,
        )

    return _new_obj("CloudCar_CanopyGlass", bm, [mats["glass"]], smooth=True, auto_box_uv=False)


# ==============================================================================
# 12. UNIFIED OPAQUE NATIVE DIEGETIC HUD MESH (CloudCar_Console_HUD)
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


def _build_hud_mesh(mats, hud_frames):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    for key, rect in HUD_RECTS.items():
        px0, py0, px1, py1 = rect
        kind, center, right, up, w, h = hud_frames[key]
        assert kind == "quad", f"Expected quad HUD surface for {key}"
        _add_hud_quad(bm, uv_layer, center, right, up, w, h, px0, py0, px1, py1)

    mesh = bpy.data.meshes.new("CloudCar_Console_HUD")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mats["hud"])
    mesh.polygons.foreach_set("use_smooth", [False] * len(mesh.polygons))
    obj = bpy.data.objects.new("CloudCar_Console_HUD", mesh)
    bpy.context.collection.objects.link(obj)
    return obj


# ==============================================================================
# 13. AUTOMATED CONTRACT, SIGHTLINE, UV & BUDGET VERIFICATION AUDIT
# ==============================================================================

def _audit_cockpit(export_objs, hud_obj):
    tot_tris = 0
    bb_min = Vector((1e9, 1e9, 1e9))
    bb_max = Vector((-1e9, -1e9, -1e9))

    glass_meshes = []
    hud_meshes = []
    glass_mats = set()
    hud_mats = set()

    print("[AUDIT] Mesh Breakdown:")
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
        print(f"  {obj.name:28s}: {tris:6d} tris | mats={[m.name for m in obj.data.materials]}")

    assert glass_meshes == ["CloudCar_CanopyGlass"], f"Glass mesh contract failed: {glass_meshes}"
    assert glass_mats == {"CloudCar_CanopyGlass"}, f"Glass mat contract failed: {glass_mats}"
    assert hud_meshes == ["CloudCar_Console_HUD"], f"HUD mesh contract failed: {hud_meshes}"
    assert hud_mats == {"CloudCar_cockpit-HUD"}, f"HUD mat contract failed: {hud_mats}"

    # Verify HUD UVs & pilot-facing normals (normal.y < 0 and aimed at EYE_POS)
    hud_mesh = hud_obj.data
    hud_uv = hud_mesh.uv_layers.active.data
    u_vals = [d.uv.x for d in hud_uv]
    v_vals = [d.uv.y for d in hud_uv]
    facing_ok = 0
    for poly in hud_mesh.polygons:
        to_eye = (EYE_POS - poly.center).normalized()
        if poly.normal.y < 0.0 and poly.normal.dot(to_eye) > 0.65:
            facing_ok += 1
        # Verify upright non-mirrored UV orientation on every quad:
        # loops = [BL, BR, TR, TL]: u_BR > u_BL and v_TL > v_BL
        l_idx = poly.loop_indices
        uv0 = hud_uv[l_idx[0]].uv
        uv1 = hud_uv[l_idx[1]].uv
        uv2 = hud_uv[l_idx[2]].uv
        uv3 = hud_uv[l_idx[3]].uv
        assert uv1.x > uv0.x and uv2.x > uv3.x, f"HUD quad mirrored horizontally: {uv0}->{uv1}"
        assert uv3.y > uv0.y and uv2.y > uv1.y, f"HUD quad inverted vertically: {uv0}->{uv3}"
    assert facing_ok == len(hud_mesh.polygons), f"HUD faces not aiming at pilot: {facing_ok}/{len(hud_mesh.polygons)}"

    # Clear Forward Combat Window Audit: +-18 deg H x [-6.0..+24.0 deg] V around EYE_POS=(0,0,0)!
    violations = []
    max_center_v_below = -90.0
    for obj in export_objs:
        if obj.name == "CloudCar_CanopyGlass":
            continue
        mesh = obj.data
        mw = obj.matrix_world
        pts = [mw @ v.co for v in mesh.vertices]
        for tri in mesh.loop_triangles:
            v0 = mw @ mesh.vertices[tri.vertices[0]].co
            v1 = mw @ mesh.vertices[tri.vertices[1]].co
            v2 = mw @ mesh.vertices[tri.vertices[2]].co
            pts.append((v0 + v1 + v2) / 3.0)
        for p in pts:
            d = p - EYE_POS
            if d.y <= 0.08:
                continue
            ang_h = math.degrees(math.atan2(d.x, d.y))
            ang_v = math.degrees(math.atan2(d.z, d.y))
            if abs(ang_h) <= 18.0 and -6.0 <= ang_v <= 24.0:
                violations.append((obj.name, p, ang_h, ang_v))
            if abs(ang_h) <= 18.0 and ang_v < 0.0:
                max_center_v_below = max(max_center_v_below, ang_v)

    print(f"[AUDIT] Total Triangles: {tot_tris} (target 25000..48000)")
    print(f"[AUDIT] Max opaque elevation inside +-18 deg H below horizon: {max_center_v_below:+.2f} deg (target <= -6.0 deg)")
    print(f"[AUDIT] BBox Blender: min=({bb_min.x:.3f}, {bb_min.y:.3f}, {bb_min.z:.3f}) "
          f"max=({bb_max.x:.3f}, {bb_max.y:.3f}, {bb_max.z:.3f})")
    print(f"[AUDIT] HUD UVs: u=[{min(u_vals):.4f}..{max(u_vals):.4f}], v=[{min(v_vals):.4f}..{max(v_vals):.4f}], "
          f"upright_non_mirrored=PASS, pilot_facing={facing_ok}/{len(hud_mesh.polygons)}")
    if violations:
        for nm, p, ah, av in violations[:12]:
            print(f"   VIOLATION in {nm}: pos=({p.x:.3f},{p.y:.3f},{p.z:.3f}) H={ah:+.2f} deg, V={av:+.2f} deg")
        raise AssertionError(f"Opaque geometry intrudes into clear combat sightline ({len(violations)} hits)!")
    assert 25000 <= tot_tris <= 48000, f"Triangle count {tot_tris} outside target [25000..48000]!"
    print("[AUDIT] ALL CONTRACT, SIGHTLINE, UV & BUDGET CHECKS: PASS!")
    return tot_tris


def _verify_glb_materials(glb_path):
    with open(glb_path, "rb") as f:
        magic, ver, length = struct.unpack("<4sII", f.read(12))
        assert magic == b"glTF"
        chunk_len, chunk_type = struct.unpack("<I4s", f.read(8))
        assert chunk_type == b"JSON"
        gltf = json.loads(f.read(chunk_len).decode("utf-8"))
    mat_list = []
    for m in gltf.get("materials", []):
        nm = m.get("name", "")
        am = m.get("alphaMode", "OPAQUE")
        mat_list.append((nm, am))
        if nm == "CloudCar_cockpit-HUD":
            assert am == "OPAQUE", f"CloudCar_cockpit-HUD must be OPAQUE, got {am}!"
    print(f"[AUDIT] GLB Materials: {mat_list}")
    return mat_list


# ==============================================================================
# 14. STUDIO 4-PANEL VERIFICATION RENDER SHEET (1600x900, Bespin Sunset Sky)
# ==============================================================================

def _setup_bespin_studio_lighting():
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Punchy"
    scene.view_settings.exposure = 0.22

    # Iconic ESB Bespin Cloud City High-Altitude Sunset Sky Backdrop!
    # Rich glowing peach-gold horizon cloud band transitioning up into deep Bespin cobalt-cerulean sky!
    world = bpy.data.worlds.new("Bespin_Studio_World")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    w_out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.55

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    mrange = nt.nodes.new("ShaderNodeMapRange")
    mrange.clamp = True
    mrange.inputs["From Min"].default_value = -0.18
    mrange.inputs["From Max"].default_value = 0.44
    mrange.inputs["To Min"].default_value = 0.0
    mrange.inputs["To Max"].default_value = 1.0

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.34, 0.12, 0.06, 1.0)  # Deep Bespin terracotta cloud floor
    e1 = ramp.color_ramp.elements.new(0.24)
    e1.color = (0.94, 0.46, 0.20, 1.0)  # Glowing golden-apricot cloud sea
    e2 = ramp.color_ramp.elements.new(0.35)
    e2.color = (1.00, 0.68, 0.36, 1.0)  # Radiant ESB Bespin sunset horizon band!
    e3 = ramp.color_ramp.elements.new(0.54)
    e3.color = (0.36, 0.34, 0.56, 1.0)  # Twilight violet-lavender upper atmosphere
    ramp.color_ramp.elements[1].position = 0.88
    ramp.color_ramp.elements[1].color = (0.04, 0.14, 0.38, 1.0)  # Deep Bespin cerulean-cobalt zenith!

    # Subtle horizontally stretched cloud-deck luminance variation near horizon
    map_n = nt.nodes.new("ShaderNodeMapping")
    map_n.inputs["Scale"].default_value = (1.2, 1.2, 7.5)
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 4.2
    noise.inputs["Detail"].default_value = 5.0
    mix_c = nt.nodes.new("ShaderNodeMix")
    mix_c.data_type = "RGBA"
    mix_c.blend_type = "OVERLAY"
    mix_c.inputs["Factor"].default_value = 0.24

    nt.links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(tex_coord.outputs["Generated"], map_n.inputs["Vector"])
    nt.links.new(map_n.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], mrange.inputs["Value"])
    nt.links.new(mrange.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], mix_c.inputs[6])
    nt.links.new(noise.outputs["Color"], mix_c.inputs[7])
    nt.links.new(mix_c.outputs[2], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], w_out.inputs["Surface"])

    # Warm golden Bespin sunset key sun from upper-front-left
    sun_d = bpy.data.lights.new("BespinSunsetSun", type="SUN")
    sun_d.energy = 4.8
    sun_d.color = (1.0, 0.91, 0.78)
    sun_d.angle = math.radians(2.0)
    sun_o = bpy.data.objects.new("BespinSunsetSun", sun_d)
    sun_o.rotation_euler = (math.radians(48.0), math.radians(18.0), math.radians(36.0))
    bpy.context.collection.objects.link(sun_o)

    # Soft cool sky fill high overhead (keeps glass clear of specular disc artifacts!)
    ov_d = bpy.data.lights.new("BespinZenithFill", type="AREA")
    ov_d.shape = "RECTANGLE"
    ov_d.size = 7.0
    ov_d.size_y = 5.0
    ov_d.energy = 110.0
    ov_d.color = (0.80, 0.90, 1.0)
    ov_o = bpy.data.objects.new("BespinZenithFill", ov_d)
    ov_o.location = (1.5, -0.4, 4.2)
    ov_o.visible_camera = False
    ov_o.visible_glossy = False
    bpy.context.collection.objects.link(ov_o)

    # Subtle warm Bespin amber cockpit instrument bounce inside dashboard pocket (no glossy sphere reflection!)
    in_d = bpy.data.lights.new("DashAmberGlow", type="POINT")
    in_d.energy = 6.5
    in_d.color = (1.0, 0.76, 0.44)
    in_d.shadow_soft_size = 0.08
    in_o = bpy.data.objects.new("DashAmberGlow", in_d)
    in_o.location = (0.0, 0.22, -0.28)
    in_o.visible_glossy = False
    bpy.context.collection.objects.link(in_o)

    # Interior fill for cutaway seat & starboard gunner clarity
    rf_d = bpy.data.lights.new("InteriorRimFill", type="AREA")
    rf_d.energy = 52.0
    rf_d.color = (1.0, 0.95, 0.88)
    rf_d.size = 2.2
    rf_o = bpy.data.objects.new("InteriorRimFill", rf_d)
    rf_o.location = (-1.1, 1.2, 2.2)
    rf_o.rotation_euler = (math.radians(32.0), math.radians(-24.0), math.radians(-30.0))
    rf_o.visible_glossy = False
    bpy.context.collection.objects.link(rf_o)


def _point_camera(cam_obj, loc, target, fov_v_deg=70.0):
    cam_obj.location = Vector(loc)
    direction = Vector(target) - Vector(loc)
    rot_q = direction.to_track_quat("-Z", "Y")
    cam_obj.rotation_euler = rot_q.to_euler()
    cam_obj.data.sensor_fit = "VERTICAL"
    cam_obj.data.sensor_height = 24.0
    cam_obj.data.lens = 12.0 / math.tan(math.radians(fov_v_deg * 0.5))
    cam_obj.data.clip_start = 0.025
    cam_obj.data.clip_end = 150.0


def _render_studio_4panel():
    _setup_bespin_studio_lighting()
    scene = bpy.context.scene
    cam_d = bpy.data.cameras.new("StudioCam")
    cam_o = bpy.data.objects.new("StudioCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o
    scene.render.image_settings.file_format = "PNG"

    glass_obj = bpy.data.objects.get("CloudCar_CanopyGlass")
    panel_w, panel_h = 800, 450  # 2x2 -> 1600x900!
    scene.render.resolution_x = panel_w
    scene.render.resolution_y = panel_h
    scene.render.resolution_percentage = 100

    # Right-side look target at yaw = -55 deg right from (0, 0, 0)
    yaw_r = math.radians(55.0)
    right_tgt = (math.sin(yaw_r) * 5.0, math.cos(yaw_r) * 5.0, -0.58)

    views = [
        # 1. Exact Flatscreen Pilot POV (0,0,0 looking +Y, FOV 70 deg)
        ("1. FLATSCREEN PILOT POV (EYE=(0,0,0), +Y, 70 deg FOV)",
         (0.0, 0.0, 0.0), (0.0, 5.0, 0.0), 70.0, True, True),
        # 2. Pilot Right-Side Look POV (yaw -55 deg right: console, spar, nacelle & starboard pod!)
        ("2. PILOT RIGHT-LOOK (-55 deg YAW: Console, Engine Nacelle & Starboard Gunner Pod)",
         (0.0, 0.0, 0.0), right_tgt, 70.0, True, False),
        # 3. Instrument Dash, Dual-Grip Yoke & Left Throttle Close-Up
        ("3. DASH, DUAL-GRIP YOKE & THROTTLE CLOSE-UP (Upright Non-Mirrored HUDs)",
         (-0.04, -0.02, -0.04), (0.0, 0.56, -0.31), 66.0, False, False),
        # 4. Top-3/4 Cutaway View (Curved Teardrop Tub, 3D Waffle-Back Seat, Consoles & Full Twin-Pod Rig)
        ("4. TOP 3/4 CUTAWAY (Teardrop Tub, Waffle-Back Seat, Consoles & Twin-Pod Rig)",
         (-1.25, 1.62, 2.02), (0.85, 0.12, -0.32), 50.0, False, False),
    ]

    rendered = []
    font_lbl = _load_pil_font(15)

    for idx, (title, loc, tgt, fov_v, show_glass, draw_reticle) in enumerate(views):
        if glass_obj is not None:
            glass_obj.hide_render = not show_glass
        _point_camera(cam_o, loc, tgt, fov_v_deg=fov_v)
        tmp_p = os.path.join(TEX_DIR, f"cloud_car_panel_{idx + 1}.png")
        scene.render.filepath = tmp_p
        bpy.ops.render.render(write_still=True)

        im = Image.open(tmp_p).convert("RGB")
        dr = ImageDraw.Draw(im)

        if draw_reticle:
            cx, cy = panel_w * 0.5, panel_h * 0.5
            dr.ellipse([cx - 10, cy - 10, cx + 10, cy + 10], outline=(255, 206, 84), width=2)
            dr.line([(cx - 20, cy), (cx - 6, cy)], fill=(255, 206, 84), width=2)
            dr.line([(cx + 6, cy), (cx + 20, cy)], fill=(255, 206, 84), width=2)
            dr.line([(cx, cy - 20), (cx, cy - 6)], fill=(255, 206, 84), width=2)
            dr.line([(cx, cy + 6), (cx, cy + 20)], fill=(255, 206, 84), width=2)

        dr.rectangle([0, 0, panel_w, 28], fill=(12, 14, 18))
        dr.text((10, 5), title, fill=(246, 236, 216), font=font_lbl)
        rendered.append(im)

    if glass_obj is not None:
        glass_obj.hide_render = False

    sheet = Image.new("RGB", (panel_w * 2, panel_h * 2), (14, 16, 20))
    for idx, im in enumerate(rendered):
        col = idx % 2
        row = idx // 2
        sheet.paste(im, (col * panel_w, row * panel_h))
    sheet.save(OUT_STUDIO, format="PNG")
    print(f"[STUDIO] Saved 4-panel verification sheet -> {OUT_STUDIO}")


# ==============================================================================
# 15. MAIN BUILD, AUDIT & PACKED GLB EXPORT
# ==============================================================================

def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    print("[CloudCar v0.24.8] Synthesizing 2K/1K/512 ESB Bespin PBR textures & materials...")
    mats = _build_all_materials()

    print("[CloudCar v0.24.8] Building Storm IV Twin-Pod Cloud Car Cockpit...")
    tub_obj = _build_cockpit_tub(mats)
    dash_obj, hud_frames = _build_avionics_dash(mats)
    side_obj = _build_side_consoles(mats, hud_frames)
    yoke_obj = _build_control_yoke(mats)
    seat_obj = _build_waffle_seat(mats)
    struts_obj = _build_greenhouse_struts(mats)
    ext_obj = _build_visible_exterior(mats)
    glass_obj = _build_canopy_glass(mats)
    hud_obj = _build_hud_mesh(mats, hud_frames)

    export_objs = [
        tub_obj, dash_obj, side_obj, yoke_obj, seat_obj,
        struts_obj, ext_obj, glass_obj, hud_obj,
    ]

    tot_tris = _audit_cockpit(export_objs, hud_obj)

    bpy.ops.object.select_all(action="DESELECT")
    for obj in export_objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = tub_obj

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
    _verify_glb_materials(OUT_GLB)
    glb_bytes = os.path.getsize(OUT_GLB)
    glb_mb = glb_bytes / (1024.0 * 1024.0)
    assert glb_mb <= 5.5, f"GLB size {glb_mb:.2f} MB exceeds 5.5 MB budget!"
    print(f"[EXPORT] Done! Tris={tot_tris} | File size: {glb_mb:.2f} MB ({glb_bytes} bytes) (<= 5.5 MB: PASS)")

    print("[HUD_RECTS] Exact 512x512 pixel rect dictionary:")
    for k, v in HUD_RECTS.items():
        print(f"  {k:18s}: {v}")

    _render_studio_4panel()


if __name__ == "__main__":
    main()
