# ==============================================================================
# Omega Squadrons v0.23.5 - Film-Reference AAA ARC-170 Republic Starfighter Cockpit
# Episode III (Revenge of the Sith) + Battlefront II Wide 3-Panel Cyan Console Rig
#
# Built for Blender 5.3.1 -> Packed GLB for Godot 4 (cockpits/arc170.glb)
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

OUT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\cockpits\arc170.glb"
OUT_STUDIO = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0235_arc170_cockpit_studio.png"
)

TEX_DIR = os.path.join(tempfile.gettempdir(), "arc170_cockpit_v0235_tex")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(os.path.dirname(OUT_STUDIO), exist_ok=True)

# Exact Godot flatscreen eye camera position in Blender coordinates (+X Right, +Y Fwd, +Z Up)
EYE_POS = Vector((0.0, 0.095, 0.012))

# Exact 512x512 pixel rects (x0, y0, x1, y1) for Arc170_cockpit-HUD (upright, non-mirrored)
# Exported for Godot cockpit_diegetic_hud.gd -> _draw_arc170_native()
HUD_RECTS = {
    "LEFT_MONITOR":   (8, 8, 248, 158),     # 240x150 (1.60:1) Wide left cyan oscilloscope + vitals
    "RIGHT_MONITOR":  (264, 8, 504, 158),   # 240x150 (1.60:1) Wide right cyan vector + systems
    "TOP_ARCH_SCOPE": (8, 170, 248, 250),   # 240x80  (3.00:1) Top arched hood teal radar + amber blocks
    "LOWER_GRID":     (264, 170, 504, 250), # 240x80  (3.00:1) Lower wide sloping cyan tactical grid
    "CENTER_RADAR":   (8, 264, 168, 424),   # 160x160 (1.00:1) Center recessed blue-cyan grid radar
    "GAUGE_LEFT":     (182, 264, 294, 376), # 112x112 (disc)   Left pop-up circular stalk gauge
    "GAUGE_RIGHT":    (308, 264, 420, 376), # 112x112 (disc)   Right pop-up circular stalk gauge
    "LED_STRIP":      (434, 264, 504, 376), # 70x112  (0.62:1) Far-right vertical amber LED column
    "DIAL_SPEED":     (182, 392, 286, 496), # 104x104 (disc)   Upper-left center circular cyan dial (Speed)
    "DIAL_SHIELD":    (302, 392, 406, 496), # 104x104 (disc)   Lower-left center circular cyan dial (Shield)
    "MICRO_LEFT":     (8, 436, 82, 504),    # 74x68   (quad)   Left angled inner micro-status display
    "MICRO_RIGHT":    (98, 436, 166, 504),  # 68x68   (disc)   Right angled inner micro-status gauge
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


def _height_to_normal(height_f32, strength=2.5):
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


def _gen_gunmetal_2k():
    # 2048x2048 weathered dark matte-charcoal gunmetal for ARC-170 angular struts, bezels & stalks
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=111)
    n2 = _fbm_noise(S, S, 4, seed=212)
    rng = np.random.default_rng(113)
    brush_row = rng.normal(0.0, 1.0, (S, 64)).astype(np.float32)
    brush = np.asarray(
        Image.fromarray(np.clip(brush_row * 40 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    panel_im = Image.new("L", (S, S), 182)
    draw = ImageDraw.Draw(panel_im)
    edge_im = Image.new("L", (S, S), 0)
    edraw = ImageDraw.Draw(edge_im)
    rivet_im = Image.new("L", (S, S), 128)
    rdraw = ImageDraw.Draw(rivet_im)

    step = 256
    for x in range(0, S, step):
        draw.line([(x, 0), (x, S)], fill=42, width=5)
        edraw.line([(x + 4, 0), (x + 4, S)], fill=175, width=4)
        edraw.line([(x - 4, 0), (x - 4, S)], fill=140, width=3)
    for y in range(0, S, step):
        draw.line([(0, y), (S, y)], fill=42, width=5)
        edraw.line([(0, y + 4), (S, y + 4)], fill=165, width=4)
    for y in range(128, S, 512):
        for x in range(0, S, 512):
            draw.line([(x + 14, y), (x + 242, y)], fill=68, width=3)
    # Recessed hex fasteners along panel edges
    for gy in range(0, S, step):
        for gx in range(0, S, step):
            for k in range(30, step - 18, 48):
                for (rx, ry) in [(gx + k, gy + 16), (gx + k, gy + step - 16),
                                 (gx + 16, gy + k), (gx + step - 16, gy + k)]:
                    if 0 <= rx < S and 0 <= ry < S:
                        rdraw.ellipse([rx - 5, ry - 5, rx + 5, ry + 5], fill=46)
                        rdraw.ellipse([rx - 3, ry - 3, rx + 3, ry + 3], fill=215)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(1.1)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.7)), dtype=np.float32) / 255.0
    rivet = np.asarray(rivet_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0

    # Subtle bright metallic micro-wear along panel edges
    wear = np.clip(edge * (0.28 + 1.15 * np.clip(n2 - 0.42, 0.0, 1.0)), 0.0, 1.0)
    grime = np.clip((n1 - 0.44) * 1.75, 0.0, 1.0)

    # Dark matte-charcoal gunmetal with cool steel undertone (matches Ref 8 dark struts!)
    base_r = 28.0 + n1 * 12.0 + brush * 9.0 - grime * 10.0 + wear * 54.0
    base_g = 31.0 + n1 * 13.0 + brush * 10.0 - grime * 11.0 + wear * 58.0
    base_b = 36.0 + n1 * 14.0 + brush * 11.0 - grime * 11.0 + wear * 64.0

    seam_dark = np.clip((0.72 - panel) * 2.3, 0.0, 1.0)
    ao = np.clip(0.56 + panel * 0.44 - grime * 0.14, 0.25, 1.0)
    ao_bake = 0.74 + 0.26 * ao
    base_r = (base_r * (1.0 - seam_dark * 0.56) + seam_dark * 10.0) * ao_bake
    base_g = (base_g * (1.0 - seam_dark * 0.56) + seam_dark * 12.0) * ao_bake
    base_b = (base_b * (1.0 - seam_dark * 0.54) + seam_dark * 15.0) * ao_bake

    albedo = np.stack([
        np.clip(base_r, 8, 178),
        np.clip(base_g, 9, 184),
        np.clip(base_b, 11, 194),
    ], axis=-1).astype(np.uint8)

    height = panel * 0.55 + (rivet - 0.5) * 0.44 + brush * 0.06 + n2 * 0.10
    h_1k = np.asarray(
        Image.fromarray(np.clip(height * 255.0, 0, 255).astype(np.uint8)).resize((1024, 1024), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    normal = _height_to_normal(h_1k, strength=2.6)

    rough = np.clip(0.48 + grime * 0.22 - wear * 0.18 + brush * 0.05, 0.26, 0.84)
    metal = np.clip(0.74 - grime * 0.26 + wear * 0.16, 0.28, 0.94)
    orm = np.stack([
        (ao * 255.0).astype(np.uint8),
        (rough * 255.0).astype(np.uint8),
        (metal * 255.0).astype(np.uint8),
    ], axis=-1)
    orm_1k = np.asarray(Image.fromarray(orm).resize((1024, 1024), Image.BILINEAR))

    return {
        "albedo": _save_tex(albedo, "arc170_gunmetal_albedo.jpg", quality=90),
        "normal": _save_tex(normal, "arc170_gunmetal_normal.png", is_png=True),
        "orm": _save_tex(orm_1k, "arc170_gunmetal_orm.jpg", quality=88),
    }


def _gen_composite_dark_1k():
    # 1024x1024 satin matte-black composite monitor housings + top-band backlit Republic switch atlas
    # UV v in [0.0..0.68] -> satin powder-coated composite housing & bolt strips
    # UV v in [0.72..1.0] (py = 0..286) -> crisp backlit cyan/amber/red/white rocker switches!
    S = 1024
    n1 = _fbm_noise(S, S, 5, seed=311)
    rng = np.random.default_rng(312)
    pebble = rng.normal(0.0, 1.0, (S, S)).astype(np.float32) * 0.035

    base = 24.0 + n1 * 13.0 + pebble * 46.0
    albedo = np.stack([
        np.clip(base * 0.94, 10, 82),
        np.clip(base * 0.99, 10, 86),
        np.clip(base * 1.09, 12, 96),
    ], axis=-1).astype(np.uint8)
    emissive = np.zeros((S, S, 3), dtype=np.uint8)
    height = 0.54 + n1 * 0.14 + pebble * 0.42

    alb_im = Image.fromarray(albedo)
    emi_im = Image.fromarray(emissive)
    h_im = Image.fromarray(np.clip(height * 255.0, 0, 255).astype(np.uint8))
    ad = ImageDraw.Draw(alb_im)
    ed = ImageDraw.Draw(emi_im)
    hd = ImageDraw.Draw(h_im)

    # Lower 72% (py = 290..1024): fine avionics housing seam lines & dark anodized plate finish
    for y in range(340, S, 128):
        ad.line([(0, y), (S, y)], fill=(14, 16, 20), width=3)
        hd.line([(0, y), (S, y)], fill=42, width=3)
    for x in range(0, S, 128):
        ad.line([(x, 290), (x, S)], fill=(14, 16, 20), width=3)
        hd.line([(x, 290), (x, S)], fill=42, width=3)

    # Machined titanium fastener strip (py = 292..334)
    ad.rectangle([0, 292, S, 334], fill=(78, 84, 92))
    hd.rectangle([0, 292, S, 334], fill=212)
    for x in range(20, S, 42):
        ad.ellipse([x - 6, 307, x + 6, 319], fill=(34, 38, 44), outline=(130, 138, 148))
        hd.ellipse([x - 6, 307, x + 6, 319], fill=72)

    # Top 28% (py = 0..286 -> Blender UV v = 0.72..1.0): glowing Republic tactical rocker switches!
    ad.rectangle([0, 0, S, 286], fill=(16, 18, 22))
    hd.rectangle([0, 0, S, 286], fill=112)
    palette = [
        (72, 224, 255),   # ARC-170 ice-cyan
        (255, 164, 48),   # Republic amber
        (255, 62, 46),    # Alert crimson
        (80, 240, 160),   # Teal-green nominal
        (235, 248, 255),  # Ice-white telemetry
    ]
    rows = 5
    cols = 16
    for r in range(rows):
        for c in range(cols):
            x0 = 14 + c * 62
            y0 = 16 + r * 54
            x1 = x0 + 44
            y1 = y0 + 34
            ad.rectangle([x0 - 3, y0 - 3, x1 + 3, y1 + 3], fill=(10, 12, 16), outline=(58, 64, 72))
            hd.rectangle([x0, y0, x1, y1], fill=222)
            idx = (r * 5 + c * 3) % 8
            if idx < 5:
                col = palette[idx]
                ad.rectangle([x0 + 3, y0 + 3, x1 - 3, y1 - 3], fill=col)
                ed.rectangle([x0 + 3, y0 + 3, x1 - 3, y1 - 3], fill=col)
            else:
                ad.rectangle([x0 + 3, y0 + 3, x1 - 3, y1 - 3], fill=(34, 38, 46))

    alb_arr = np.asarray(alb_im, dtype=np.uint8)
    emi_arr = np.asarray(emi_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.uint8)
    h_arr = np.asarray(h_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    normal = _height_to_normal(h_arr, strength=2.3)

    ao = np.full((S, S), 224, dtype=np.uint8)
    rough = np.clip((0.50 + n1 * 0.16) * 255.0, 68, 210).astype(np.uint8)
    rough[:288, :] = 58
    metal = np.full((S, S), 72, dtype=np.uint8)
    metal[290:336, :] = 205
    metal[:288, :] = 24
    orm = np.stack([ao, rough, metal], axis=-1)

    return {
        "albedo": _save_tex(alb_arr, "arc170_composite_albedo.jpg", quality=90),
        "normal": _save_tex(normal, "arc170_composite_normal.png", is_png=True),
        "orm": _save_tex(orm, "arc170_composite_orm.jpg", quality=88),
        "emissive": _save_tex(emi_arr, "arc170_composite_emissive.jpg", quality=88),
    }


def _gen_seat_leather_512():
    # 512x512 matte dark-charcoal padded pilot seat & stick pleated boot
    S = 512
    n1 = _fbm_noise(S, S, 4, seed=511)
    rng = np.random.default_rng(512)
    grain = rng.normal(0.0, 1.0, (S, S)).astype(np.float32) * 0.055
    yy = np.linspace(0, 1, S, dtype=np.float32)[:, None]
    rib = np.broadcast_to(np.abs(np.sin(yy * math.pi * 8.0)) ** 0.45, (S, S))

    base = 22.0 + n1 * 13.0 + rib * 8.0 + grain * 32.0
    albedo = np.stack([
        np.clip(base * 0.96, 10, 64),
        np.clip(base * 1.00, 10, 66),
        np.clip(base * 1.06, 12, 72),
    ], axis=-1).astype(np.uint8)

    h = rib * 0.45 + n1 * 0.25 + grain * 0.5
    normal = _height_to_normal(h, strength=2.6)
    ao = np.clip((0.62 + rib * 0.38) * 255.0, 100, 255).astype(np.uint8)
    rough = np.clip((0.80 + n1 * 0.14) * 255.0, 165, 245).astype(np.uint8)
    metal = np.full((S, S), 10, dtype=np.uint8)
    orm = np.stack([ao, rough, metal], axis=-1)

    return {
        "albedo": _save_tex(albedo, "arc170_seat_albedo.jpg", quality=88),
        "normal": _save_tex(normal, "arc170_seat_normal.png", is_png=True),
        "orm": _save_tex(orm, "arc170_seat_orm.jpg", quality=86),
    }


def _gen_braided_cable_512():
    # 512x512 dark braided wire harness & hydraulic hose weave for stalk cable loops & tub conduits
    S = 512
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    n1 = _fbm_noise(S, S, 4, seed=611)
    weave1 = np.sin((xx * 24.0 + yy * 24.0) * 2.0 * math.pi)
    weave2 = np.sin((xx * 24.0 - yy * 24.0) * 2.0 * math.pi)
    braid = np.clip(0.5 + 0.26 * weave1 + 0.26 * weave2, 0.0, 1.0)
    ribs = 0.5 + 0.5 * np.sin(yy * 40.0 * 2.0 * math.pi)

    base = 18.0 + braid * 22.0 + ribs * 8.0 + n1 * 10.0
    albedo = np.stack([
        np.clip(base * 0.96, 8, 76),
        np.clip(base * 1.00, 8, 80),
        np.clip(base * 1.08, 10, 88),
    ], axis=-1).astype(np.uint8)

    h = braid * 0.55 + ribs * 0.30 + n1 * 0.15
    normal = _height_to_normal(h, strength=3.0)
    ao = np.clip((0.55 + braid * 0.45) * 255.0, 90, 255).astype(np.uint8)
    rough = np.clip((0.64 - braid * 0.16 + n1 * 0.12) * 255.0, 85, 220).astype(np.uint8)
    metal = np.clip((0.28 + braid * 0.32) * 255.0, 30, 180).astype(np.uint8)
    orm = np.stack([ao, rough, metal], axis=-1)

    return {
        "albedo": _save_tex(albedo, "arc170_cable_albedo.jpg", quality=88),
        "normal": _save_tex(normal, "arc170_cable_normal.png", is_png=True),
        "orm": _save_tex(orm, "arc170_cable_orm.jpg", quality=86),
    }


def _gen_hull_republic_2k():
    # 2048x2048 Episode III ARC-170 weathered Republic hull texture atlas:
    #   u in [0.00..0.52]: Weathered Republic off-white / warm light-grey hull plating + panel seams & scorch
    #   u in [0.54..0.82]: Iconic deep Republic crimson-maroon livery paint (chipped edges + blast weathering!)
    #   u in [0.84..1.00]: Dark weathered charcoal-grey intake / wing-root structural alloy
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=711)
    n2 = _fbm_noise(S, S, 4, seed=712)
    rng = np.random.default_rng(713)
    streaks = np.asarray(
        Image.fromarray(np.clip(rng.normal(128, 38, (64, S)), 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    # Panel grooves & fasteners
    panel_im = Image.new("L", (S, S), 192)
    draw = ImageDraw.Draw(panel_im)
    rivet_im = Image.new("L", (S, S), 128)
    rdraw = ImageDraw.Draw(rivet_im)
    step = 256
    for x in range(0, S, step):
        draw.line([(x, 0), (x, S)], fill=48, width=5)
    for y in range(0, S, step):
        draw.line([(0, y), (S, y)], fill=48, width=5)
    for y in range(128, S, 512):
        draw.line([(0, y), (S, y)], fill=84, width=3)
    for gy in range(0, S, step):
        for gx in range(0, S, step):
            for k in range(32, step - 20, 56):
                for (rx, ry) in [(gx + k, gy + 18), (gx + 18, gy + k)]:
                    if 0 <= rx < S and 0 <= ry < S:
                        rdraw.ellipse([rx - 4, ry - 4, rx + 4, ry + 4], fill=54)
                        rdraw.ellipse([rx - 2, ry - 2, rx + 2, ry + 2], fill=208)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
    rivet = np.asarray(rivet_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    seam_dark = np.clip((0.72 - panel) * 2.4, 0.0, 1.0)
    grime = np.clip((n1 - 0.45) * 1.9 + np.abs(streaks) * 0.55, 0.0, 1.0)
    chip = np.clip((n2 - 0.66) * 3.2, 0.0, 1.0)

    # Zone masks by U coordinate (x column)
    u_col = np.linspace(0.0, 1.0, S, dtype=np.float32)[None, :]
    m_white = (u_col < 0.53).astype(np.float32)
    m_crimson = ((u_col >= 0.53) & (u_col < 0.83)).astype(np.float32)
    m_dark = (u_col >= 0.83).astype(np.float32)

    # Off-white Republic ceramic-alloy hull (warm Episode III battle-worn tone)
    wr = 178.0 + n1 * 22.0 - grime * 48.0 + streaks * 18.0
    wg = 175.0 + n1 * 21.0 - grime * 46.0 + streaks * 17.0
    wb = 169.0 + n1 * 20.0 - grime * 42.0 + streaks * 16.0

    # Deep Republic crimson-maroon livery (with realistic paint chipping revealing grey primer underneath!)
    cr = 128.0 + n1 * 18.0 - grime * 34.0 + chip * 38.0
    cg = 30.0 + n1 * 10.0 - grime * 14.0 + chip * 82.0
    cb = 30.0 + n1 * 10.0 - grime * 14.0 + chip * 80.0

    # Dark structural charcoal-grey (intake rims, wing bays, cannon housings)
    dr = 54.0 + n1 * 16.0 - grime * 16.0 + chip * 44.0
    dg = 58.0 + n1 * 17.0 - grime * 16.0 + chip * 46.0
    db = 64.0 + n1 * 18.0 - grime * 16.0 + chip * 50.0

    r = wr * m_white + cr * m_crimson + dr * m_dark
    g = wg * m_white + cg * m_crimson + dg * m_dark
    b = wb * m_white + cb * m_crimson + db * m_dark

    ao = np.clip(0.58 + panel * 0.42 - grime * 0.14, 0.30, 1.0)
    ao_bake = 0.78 + 0.22 * ao
    r = (r * (1.0 - seam_dark * 0.52) + seam_dark * 18.0) * ao_bake
    g = (g * (1.0 - seam_dark * 0.52) + seam_dark * 18.0) * ao_bake
    b = (b * (1.0 - seam_dark * 0.50) + seam_dark * 20.0) * ao_bake

    albedo = np.stack([
        np.clip(r, 12, 232),
        np.clip(g, 12, 230),
        np.clip(b, 12, 226),
    ], axis=-1).astype(np.uint8)

    height = panel * 0.56 + (rivet - 0.5) * 0.40 + n2 * 0.12 - chip * 0.08
    h_1k = np.asarray(
        Image.fromarray(np.clip(height * 255.0, 0, 255).astype(np.uint8)).resize((1024, 1024), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    normal = _height_to_normal(h_1k, strength=2.4)

    rough = np.clip(0.46 + grime * 0.26 - chip * 0.14 + m_dark * 0.06, 0.26, 0.88)
    metal = np.clip(0.24 + m_dark * 0.48 + chip * 0.36 - grime * 0.12, 0.10, 0.88)
    orm = np.stack([
        (ao * 255.0).astype(np.uint8),
        (rough * 255.0).astype(np.uint8),
        (metal * 255.0).astype(np.uint8),
    ], axis=-1)
    orm_1k = np.asarray(Image.fromarray(orm).resize((1024, 1024), Image.BILINEAR))

    return {
        "albedo": _save_tex(albedo, "arc170_hull_albedo.jpg", quality=90),
        "normal": _save_tex(normal, "arc170_hull_normal.png", is_png=True),
        "orm": _save_tex(orm_1k, "arc170_hull_orm.jpg", quality=88),
    }


def _gen_hud_diagnostic_512():
    # 512x512 crisp Battlefront II ARC-170 ice-cyan / teal / amber diagnostic HUD preview!
    # Matches Ref 8 pixel-for-pixel across all 12 mapped regions in HUD_RECTS.
    im = Image.new("RGB", (512, 512), (4, 10, 14))
    d = ImageDraw.Draw(im)
    f12 = _load_pil_font(12)
    f10 = _load_pil_font(10)
    f9 = _load_pil_font(9)

    # Battlefront II ARC-170 exact cyan/teal/amber palette
    bg_cyn = (6, 22, 32)
    bg_teal = (7, 26, 28)
    grid_dim = (18, 74, 96)
    grid_mid = (36, 132, 168)
    cyn = (74, 218, 252)
    cyn_hi = (178, 248, 255)
    wht = (238, 252, 255)
    teal = (54, 198, 178)
    amb = (255, 184, 62)
    amb_hi = (255, 228, 148)
    red = (255, 62, 52)

    # 1. LEFT_MONITOR: (8, 8, 248, 158) - Wide cyan oscilloscope waveform + circular reticle + left vitals col
    x0, y0, x1, y1 = HUD_RECTS["LEFT_MONITOR"]
    d.rectangle([x0, y0, x1, y1], fill=bg_cyn, outline=grid_mid, width=2)
    # Subtle scanlines & inner vignette gradient
    for sy in range(y0 + 3, y1 - 2, 4):
        d.line([(x0 + 2, sy), (x1 - 2, sy)], fill=(9, 30, 42), width=1)
    # Left vitals column (ship shield/hull bar module like Ref 8!)
    d.rectangle([x0 + 14, y0 + 14, x0 + 54, y1 - 14], fill=(4, 16, 24), outline=grid_mid, width=1)
    d.ellipse([x0 + 20, y0 + 20, x0 + 48, y0 + 48], fill=(12, 52, 68), outline=cyn_hi, width=2)
    d.ellipse([x0 + 27, y0 + 27, x0 + 41, y0 + 41], fill=cyn_hi)
    for bi in range(8):
        by = y0 + 58 + bi * 10
        col = cyn if bi < 6 else (14, 48, 62)
        d.rectangle([x0 + 20, by, x0 + 48, by + 6], fill=col)
    # Right oscilloscope circular reticle & crisp radial grid
    ocx, ocy = x0 + 148, (y0 + y1) // 2
    for rr in (58, 42, 26):
        d.ellipse([ocx - rr, ocy - rr, ocx + rr, ocy + rr], outline=grid_mid, width=1)
    for gx in range(x0 + 66, x1 - 10, 14):
        d.line([(gx, y0 + 12), (gx, y1 - 12)], fill=grid_dim, width=1)
    for gy in range(y0 + 16, y1 - 12, 14):
        d.line([(x0 + 66, gy), (x1 - 10, gy)], fill=grid_dim, width=1)
    # Iconic glowing ice-cyan/white horizontal audio-style oscilloscope waveform!
    wave_amps = [
        4, 6, 10, 8, 18, 12, 24, 34, 18, 42, 28, 52, 22, 36, 46, 26,
        38, 16, 48, 30, 20, 40, 14, 24, 12, 18, 8, 10, 5, 4
    ]
    n_w = len(wave_amps)
    d.line([(x0 + 62, ocy), (x1 - 10, ocy)], fill=cyn, width=2)
    for wi, amp in enumerate(wave_amps):
        wx = int(x0 + 68 + wi * (158.0 / (n_w - 1)))
        d.line([(wx, ocy - amp), (wx, ocy + amp)], fill=cyn, width=3)
        d.line([(wx, ocy - int(amp * 0.58)), (wx, ocy + int(amp * 0.58))], fill=wht, width=2)
    d.line([(x0 + 66, ocy), (x1 - 12, ocy)], fill=wht, width=2)
    d.text((x0 + 14, y0 + 2), "SHD 98%", fill=cyn_hi, font=f9)
    d.text((x1 - 62, y0 + 2), "OSC-01", fill=cyn, font=f9)

    # 2. RIGHT_MONITOR: (264, 8, 504, 158) - Wide cyan vector wing-sweep schematic + right systems col
    x0, y0, x1, y1 = HUD_RECTS["RIGHT_MONITOR"]
    d.rectangle([x0, y0, x1, y1], fill=bg_cyn, outline=grid_mid, width=2)
    for sy in range(y0 + 3, y1 - 2, 4):
        d.line([(x0 + 2, sy), (x1 - 2, sy)], fill=(9, 30, 42), width=1)
    # Left column status module (matches Ref 8 right monitor!)
    d.rectangle([x0 + 14, y0 + 14, x0 + 52, y1 - 14], fill=(4, 16, 24), outline=grid_mid, width=1)
    d.ellipse([x0 + 20, y0 + 20, x0 + 46, y0 + 46], fill=(14, 56, 72), outline=cyn_hi, width=2)
    for bi in range(8):
        by = y0 + 56 + bi * 10
        col = cyn_hi if bi < 5 else (16, 52, 66)
        d.rectangle([x0 + 20, by, x0 + 46, by + 6], fill=col)
    # Right concentric reticle & iconic twin-chevron S-foil vector diagram (Ref 8!)
    ocx, ocy = x0 + 146, (y0 + y1) // 2
    for rr in (58, 42, 26):
        d.ellipse([ocx - rr, ocy - rr, ocx + rr, ocy + rr], outline=grid_mid, width=1)
    for gx in range(x0 + 64, x1 - 10, 14):
        d.line([(gx, y0 + 12), (gx, y1 - 12)], fill=grid_dim, width=1)
    for gy in range(y0 + 16, y1 - 12, 14):
        d.line([(x0 + 64, gy), (x1 - 10, gy)], fill=grid_dim, width=1)
    # Horizontal luminous spine + twin angular chevron vector sweeps
    d.line([(x0 + 64, ocy), (x1 - 12, ocy)], fill=cyn, width=5)
    d.line([(x0 + 64, ocy), (x1 - 12, ocy)], fill=wht, width=2)
    chev_pts_1 = [(ocx + 14, y0 + 18), (ocx - 16, ocy - 4), (ocx - 16, ocy + 4), (ocx + 14, y1 - 18)]
    chev_pts_2 = [(ocx + 30, y0 + 22), (ocx + 4, ocy - 4), (ocx + 4, ocy + 4), (ocx + 30, y1 - 22)]
    d.line(chev_pts_1, fill=cyn_hi, width=4)
    d.line(chev_pts_1, fill=wht, width=2)
    d.line(chev_pts_2, fill=cyn, width=3)
    d.text((x0 + 14, y0 + 2), "WPN RDY", fill=cyn_hi, font=f9)
    d.text((x1 - 62, y0 + 2), "S-FOIL", fill=cyn, font=f9)

    # 3. TOP_ARCH_SCOPE: (8, 170, 248, 250) - Central teal-green horizon radar flanked by amber/white blocks (Ref 8!)
    x0, y0, x1, y1 = HUD_RECTS["TOP_ARCH_SCOPE"]
    d.rectangle([x0, y0, x1, y1], fill=bg_teal, outline=(28, 108, 96), width=2)
    tcx, tcy = (x0 + x1) // 2, (y0 + y1) // 2 + 2
    # Central teal circular horizon dome
    d.ellipse([tcx - 36, tcy - 34, tcx + 36, tcy + 34], fill=(14, 58, 52), outline=teal, width=2)
    d.ellipse([tcx - 24, tcy - 22, tcx + 24, tcy + 22], outline=(34, 132, 118), width=1)
    d.ellipse([tcx - 12, tcy - 11, tcx + 12, tcy + 11], outline=(34, 132, 118), width=1)
    d.line([(tcx - 36, tcy), (tcx + 36, tcy)], fill=teal, width=1)
    d.line([(tcx, tcy - 34), (tcx, tcy + 34)], fill=teal, width=1)
    d.line([(tcx, tcy), (tcx + 22, tcy - 22)], fill=cyn_hi, width=2)
    # Left amber-gold & bright white status blocks (exact match to Ref 8!)
    d.rectangle([x0 + 14, y0 + 18, x0 + 68, y0 + 38], fill=amb_hi, outline=amb, width=2)
    d.rectangle([x0 + 20, y0 + 44, x0 + 64, y0 + 54], fill=amb)
    d.rectangle([x0 + 14, y0 + 60, x0 + 50, y0 + 68], fill=cyn)
    d.rectangle([x0 + 56, y0 + 60, x0 + 74, y0 + 68], fill=teal)
    # Right amber-gold & bright white status blocks (exact match to Ref 8!)
    d.rectangle([x1 - 68, y0 + 16, x1 - 14, y0 + 34], fill=amb_hi, outline=amb, width=2)
    d.rectangle([x1 - 64, y0 + 40, x1 - 20, y0 + 52], fill=amb)
    d.rectangle([x1 - 54, y0 + 60, x1 - 14, y0 + 68], fill=cyn)
    d.rectangle([x1 - 74, y0 + 60, x1 - 58, y0 + 68], fill=teal)

    # 4. LOWER_GRID: (264, 170, 504, 250) - Wide sloping cyan tactical grid panel (Ref 8!)
    x0, y0, x1, y1 = HUD_RECTS["LOWER_GRID"]
    d.rectangle([x0, y0, x1, y1], fill=(5, 24, 34), outline=cyn, width=2)
    for gx in range(x0 + 12, x1 - 6, 12):
        d.line([(gx, y0 + 4), (gx, y1 - 4)], fill=(48, 174, 206), width=1)
    for gy in range(y0 + 10, y1 - 4, 10):
        d.line([(x0 + 4, gy), (x1 - 4, gy)], fill=(48, 174, 206), width=1)
    # Subtle glowing tactical vector accent lines across lower grid
    lcx, lcy = (x0 + x1) // 2, (y0 + y1) // 2
    d.line([(x0 + 16, lcy), (x1 - 16, lcy)], fill=cyn_hi, width=2)
    d.line([(lcx, y0 + 10), (lcx, y1 - 10)], fill=cyn_hi, width=2)
    d.rectangle([lcx - 28, lcy - 14, lcx + 28, lcy + 14], outline=wht, width=1)

    # 5. CENTER_RADAR: (8, 264, 168, 424) - Square blue-cyan fine tactical grid + amber top header (Ref 8!)
    x0, y0, x1, y1 = HUD_RECTS["CENTER_RADAR"]
    d.rectangle([x0, y0, x1, y1], fill=(8, 30, 48), outline=cyn, width=2)
    # Warm amber telemetry header band right along top of square radar (Ref 8 signature detail!)
    d.rectangle([x0 + 3, y0 + 3, x1 - 3, y0 + 20], fill=(42, 28, 10))
    d.text((x0 + 8, y0 + 5), "TRK 04  ARC-170", fill=amb_hi, font=f10)
    # Crisp 10x10 ice-cyan/cobalt tactical grid
    gx0, gy0, gx1, gy1 = x0 + 8, y0 + 24, x1 - 8, y1 - 8
    d.rectangle([gx0, gy0, gx1, gy1], fill=(12, 48, 72), outline=cyn, width=2)
    step_x = (gx1 - gx0) / 10.0
    step_y = (gy1 - gy0) / 10.0
    for i in range(1, 10):
        xx = int(gx0 + i * step_x)
        yy = int(gy0 + i * step_y)
        d.line([(xx, gy0), (xx, gy1)], fill=(68, 188, 224), width=1)
        d.line([(gx0, yy), (gx1, yy)], fill=(68, 188, 224), width=1)
    # Target crosshair box + radar contacts
    rcx, rcy = (gx0 + gx1) // 2, (gy0 + gy1) // 2
    d.rectangle([rcx - 16, rcy - 16, rcx + 16, rcy + 16], outline=wht, width=2)
    d.ellipse([rcx + 20, rcy - 30, rcx + 28, rcy - 22], fill=red)
    d.ellipse([rcx - 32, rcy - 18, rcx - 24, rcy - 10], fill=amb)
    d.ellipse([rcx + 8, rcy + 22, rcx + 14, rcy + 28], fill=cyn_hi)

    # 6 & 7. GAUGE_LEFT & GAUGE_RIGHT - Signature Circular Pop-Up Stalk Gauges (Ref 8!)
    for key, is_left in [("GAUGE_LEFT", True), ("GAUGE_RIGHT", False)]:
        x0, y0, x1, y1 = HUD_RECTS[key]
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
        rad = (x1 - x0) // 2 - 2
        d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(8, 30, 36), outline=cyn, width=4)
        d.ellipse([cx - rad + 9, cy - rad + 9, cx + rad - 9, cy + rad - 9], outline=teal, width=2)
        # Radial compass/pitch tick marks
        for k in range(24):
            ang = math.radians(k * 15.0)
            r_in = rad - (14 if k % 3 == 0 else 9)
            r_out = rad - 3
            d.line([
                (cx + math.cos(ang) * r_in, cy + math.sin(ang) * r_in),
                (cx + math.cos(ang) * r_out, cy + math.sin(ang) * r_out),
            ], fill=cyn_hi if k % 3 == 0 else grid_mid, width=2)
        # Bright horizontal white-cyan telemetry waveform / horizon bar across center!
        d.line([(cx - rad + 12, cy), (cx + rad - 12, cy)], fill=cyn, width=4)
        d.line([(cx - rad + 14, cy), (cx + rad - 14, cy)], fill=wht, width=2)
        for dx_off, h_off in [(-24, 7), (-16, 11), (-8, 6), (0, 14), (8, 8), (16, 12), (24, 6)]:
            d.line([(cx + dx_off, cy - h_off), (cx + dx_off, cy + h_off)], fill=cyn_hi, width=2)
        # Iconic crimson-red status/warning accent pip (right rim on left gauge, left rim on right gauge, Ref 8!)
        if is_left:
            d.rectangle([cx + rad - 24, cy - 10, cx + rad - 8, cy + 4], fill=red)
            d.text((cx - 26, cy + 16), "THR 78", fill=cyn_hi, font=f10)
        else:
            d.rectangle([cx - rad + 8, cy - 8, cx - rad + 26, cy + 6], fill=red)
            d.rectangle([cx - rad + 8, cy - 14, cx - rad + 26, cy - 8], fill=wht)
            d.text((cx - 24, cy + 16), "LOCK", fill=cyn_hi, font=f10)

    # 8. LED_STRIP: (434, 264, 504, 376) - Vertical glowing amber/gold status LED blocks (Ref 8!)
    x0, y0, x1, y1 = HUD_RECTS["LED_STRIP"]
    d.rectangle([x0, y0, x1, y1], fill=(10, 12, 14), outline=(46, 52, 58), width=2)
    led_cols = [amb_hi, amb, amb_hi, amb, (255, 118, 36), (62, 42, 16)]
    for r in range(6):
        ly0 = y0 + 10 + r * 16
        for c in range(2):
            lx0 = x0 + 10 + c * 28
            col = led_cols[r] if (r < 4 or c == 0) else (48, 34, 14)
            d.rectangle([lx0, ly0, lx0 + 22, ly0 + 11], fill=col, outline=(20, 16, 10))

    # 9 & 10. DIAL_SPEED & DIAL_SHIELD - Twin Stacked Circular Cyan Analog Dials (Ref 8!)
    for key, lbl, val, frac in [
        ("DIAL_SPEED", "SPD", "78%", 0.78),
        ("DIAL_SHIELD", "SHD", "96%", 0.94),
    ]:
        x0, y0, x1, y1 = HUD_RECTS[key]
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
        rad = (x1 - x0) // 2 - 2
        d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(8, 34, 48), outline=cyn, width=4)
        d.ellipse([cx - rad + 10, cy - rad + 10, cx + rad - 10, cy + rad - 10], outline=grid_mid, width=2)
        for k in range(15):
            ang = math.radians(135.0 + k * (270.0 / 14.0))
            tc = cyn_hi if (k / 14.0) <= frac else (20, 62, 82)
            d.line([
                (cx + math.cos(ang) * (rad - 16), cy + math.sin(ang) * (rad - 16)),
                (cx + math.cos(ang) * (rad - 4), cy + math.sin(ang) * (rad - 4)),
            ], fill=tc, width=3)
        nang = math.radians(135.0 + frac * 270.0)
        d.line([(cx, cy), (cx + math.cos(nang) * (rad - 14), cy + math.sin(nang) * (rad - 14))], fill=wht, width=3)
        d.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=cyn_hi)
        d.text((cx - 13, cy - 22), lbl, fill=cyn_hi, font=f10)
        d.text((cx - 13, cy + 12), val, fill=wht, font=f10)

    # 11. MICRO_LEFT: (8, 436, 82, 504) - Small angled inner left micro-status screen (Ref 8!)
    x0, y0, x1, y1 = HUD_RECTS["MICRO_LEFT"]
    d.rectangle([x0, y0, x1, y1], fill=(10, 18, 28), outline=cyn, width=2)
    mcx, mcy = (x0 + x1) // 2, (y0 + y1) // 2
    d.ellipse([mcx - 20, mcy - 20, mcx + 20, mcy + 20], outline=grid_mid, width=2)
    d.line([(x0 + 8, mcy), (x1 - 8, mcy)], fill=cyn, width=1)
    d.line([(mcx, y0 + 8), (mcx, y1 - 8)], fill=cyn, width=1)
    d.ellipse([mcx - 5, mcy - 5, mcx + 5, mcy + 5], fill=red)
    d.rectangle([x0 + 8, y1 - 12, x0 + 36, y1 - 6], fill=cyn_hi)

    # 12. MICRO_RIGHT: (98, 436, 166, 504) - Small angled inner right circular micro-gauge (Ref 8!)
    x0, y0, x1, y1 = HUD_RECTS["MICRO_RIGHT"]
    mcx, mcy = (x0 + x1) // 2, (y0 + y1) // 2
    rad = (x1 - x0) // 2 - 2
    d.ellipse([mcx - rad, mcy - rad, mcx + rad, mcy + rad], fill=(12, 24, 38), outline=cyn, width=3)
    d.pieslice([mcx - rad + 5, mcy - rad + 5, mcx + rad - 5, mcy + rad - 5], start=180, end=270, fill=(38, 128, 188))
    d.pieslice([mcx - rad + 5, mcy - rad + 5, mcx + rad - 5, mcy + rad - 5], start=0, end=90, fill=(196, 48, 44))
    d.line([(mcx - rad + 4, mcy), (mcx + rad - 4, mcy)], fill=wht, width=2)
    d.line([(mcx, mcy - rad + 4), (mcx, mcy + rad - 4)], fill=wht, width=2)

    # Subtle Battlefront II luminous ice-cyan screen bloom pass (keeps text & grid razor crisp!)
    glow = im.filter(ImageFilter.GaussianBlur(radius=2.2))
    im_arr = np.asarray(im, dtype=np.float32)
    gl_arr = np.asarray(glow, dtype=np.float32)
    out_arr = np.clip(im_arr + gl_arr * 0.42, 0.0, 255.0).astype(np.uint8)
    im = Image.fromarray(out_arr, mode="RGB")

    path = os.path.join(TEX_DIR, "arc170_hud_diagnostic.png")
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
    mats["gunmetal"] = _make_pbr_mat("Arc170_Gunmetal", _gen_gunmetal_2k(), normal_strength=0.95)
    mats["composite"] = _make_pbr_mat(
        "Arc170_Composite_Dark", _gen_composite_dark_1k(), normal_strength=0.85, emissive_strength=2.2
    )
    mats["seat"] = _make_pbr_mat("Arc170_Seat_Leather", _gen_seat_leather_512(), normal_strength=1.05)
    mats["cable"] = _make_pbr_mat("Arc170_Braided_Cable", _gen_braided_cable_512(), normal_strength=1.10)
    mats["hull"] = _make_pbr_mat(
        "Arc170_Hull_Republic", _gen_hull_republic_2k(), normal_strength=0.90, coat_weight=0.14, coat_rough=0.35
    )

    # ONLY material containing "canopy", "glass", or "window"!
    gmat = bpy.data.materials.new(name="Arc170_Canopy_Glass")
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
    g_bsdf.inputs["Base Color"].default_value = (0.72, 0.88, 0.96, 1.0)
    g_bsdf.inputs["Metallic"].default_value = 0.04
    g_bsdf.inputs["Roughness"].default_value = 0.035
    g_bsdf.inputs["IOR"].default_value = 1.48
    g_bsdf.inputs["Alpha"].default_value = 0.075
    g_bsdf.inputs["Coat Weight"].default_value = 0.92
    g_bsdf.inputs["Coat Roughness"].default_value = 0.025
    nt.links.new(g_bsdf.outputs["BSDF"], g_out.inputs["Surface"])
    mats["glass"] = gmat

    # ONLY material containing "hud"! Strictly OPAQUE!
    hmat = bpy.data.materials.new(name="Arc170_cockpit-HUD")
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
    h_bsdf.inputs["Emission Strength"].default_value = 2.20
    h_bsdf.inputs["Roughness"].default_value = 0.20
    h_bsdf.inputs["Metallic"].default_value = 0.05
    h_bsdf.inputs["Alpha"].default_value = 1.0
    h_bsdf.inputs["Coat Weight"].default_value = 0.35
    h_bsdf.inputs["Coat Roughness"].default_value = 0.12
    nt.links.new(h_bsdf.outputs["BSDF"], h_out.inputs["Surface"])
    mats["hud"] = hmat

    return mats


# ==============================================================================
# 3. BMESH GEOMETRY HELPERS (High-Res Beveled, Smooth Normals, Clean UVs)
# ==============================================================================

def _new_obj(name, bm, materials, smooth=True, auto_box_uv=True, uv_scale=1.6):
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
            u_w = u_min + (uu % 1.0) * du
            v_w = v_min + (vv % 1.0) * dv
            loop[uv_layer].uv = (u_w, v_w)


def _add_bevel_box(bm, center, size, rot_euler=(0.0, 0.0, 0.0), rot_mat=None,
                   bevel_w=0.006, bevel_segs=2, mat_idx=0, uv_rect=None, uv_scale=1.8):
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
        _apply_box_uv(bm, scale=uv_scale, u_min=0.0, u_max=1.0,
                      v_min=0.0, v_max=1.0, faces=faces)
    return faces


def _add_cylinder(bm, p0, p1, r0, r1=None, segs=24, cap=True, bevel_caps=0.003, mat_idx=0,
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

    if uv_rect is not None:
        _apply_box_uv(bm, scale=uv_scale, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=uv_scale, u_min=0.0, u_max=1.0,
                      v_min=0.0, v_max=1.0, faces=faces)
    return faces


def _add_beveled_ring_housing(bm, center, right, up, r_in, r_out, depth_rear, lip_fwd,
                              segs=36, mat_idx=0, uv_rect=None):
    # Creates a deep museum-grade recessed circular bezel drum + chamfered front rim + rear housing!
    # normal points toward pilot: normal = right x up (normal.y < 0)
    normal = right.cross(up).normalized()
    # Closed 2D profile in (radius, z_along_normal):
    # Starts at inner back wall -> inner front bevel -> outer front lip -> outer rear step -> rear cap
    prof = [
        (r_in * 0.94, -0.002),
        (r_in,        0.001),
        (r_in + (r_out - r_in) * 0.25, lip_fwd),
        (r_out - (r_out - r_in) * 0.22, lip_fwd),
        (r_out,       lip_fwd * 0.45),
        (r_out,       -depth_rear * 0.28),
        (r_out * 0.93, -depth_rear * 0.36),
        (r_out * 0.92, -depth_rear * 0.88),
        (r_out * 0.78, -depth_rear),
    ]
    rings = []
    for rad, zn in prof:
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

    # Back cap & inner backing plate behind HUD disc
    f_back = bm.faces.new(list(reversed(rings[-1])))
    f_back.material_index = mat_idx
    f_inner = bm.faces.new(rings[0])
    f_inner.material_index = mat_idx
    faces.extend([f_back, f_inner])

    if uv_rect is not None:
        _apply_box_uv(bm, scale=3.2, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=3.2, faces=faces)
    return faces


def _add_recessed_bezel_frame(bm, center, right, up, inner_w, inner_h, border_w, border_h,
                              depth_rear, lip_fwd, mat_idx=0, uv_rect=None):
    # Creates a solid chamfered 4-sided monitor/panel housing with deep recessed screen well!
    normal = right.cross(up).normalized()
    iw, ih = inner_w * 0.5, inner_h * 0.5
    ow, oh = iw + border_w, ih + border_h
    bw, bh = ow * 0.94, oh * 0.94

    # 8-point chamfered octagon corners around rectangle (cuts crisp 45 deg corner chamfers)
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
        _rect_pts(iw * 0.98, ih * 0.98, c_in, -0.002),           # 0: behind screen
        _rect_pts(iw, ih, c_in, 0.002),                           # 1: inner screen edge
        _rect_pts(iw + border_w * 0.28, ih + border_h * 0.28, c_out * 0.6, lip_fwd), # 2: inner chamfer lip
        _rect_pts(ow - border_w * 0.18, oh - border_h * 0.18, c_out, lip_fwd),       # 3: outer front face
        _rect_pts(ow, oh, c_out, lip_fwd * 0.35),                 # 4: outer side front chamfer
        _rect_pts(ow, oh, c_out, -depth_rear * 0.55),             # 5: outer side mid
        _rect_pts(bw, bh, c_out * 1.1, -depth_rear),              # 6: tapered rear housing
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
        _apply_box_uv(bm, scale=2.2, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=2.2, faces=faces)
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
            ub = u0 + (((perim[nj] if nj > j else tot_p) / tot_p * uv_u_scale) % 1.0) * du
            f = bm.faces.new((rA[j], rA[nj], rB[nj], rB[j]))
            f.material_index = mat_idx
            uvs = [(ua, va), (ub, va), (ub, vb), (ua, vb)]
            for lp, uv in zip(f.loops, uvs):
                lp[uv_layer].uv = uv
            faces.append(f)

    if cap_ends and closed_profile:
        f0 = bm.faces.new(list(reversed(rings[0])))
        f0.material_index = mat_idx
        f1 = bm.faces.new(rings[-1])
        f1.material_index = mat_idx
        faces.extend([f0, f1])
    return faces


def _eval_cubic_bezier(p0, p1, p2, p3, t):
    u = 1.0 - t
    return (u ** 3) * p0 + 3.0 * (u ** 2) * t * p1 + 3.0 * u * (t ** 2) * p2 + (t ** 3) * p3


def _eval_cubic_bezier_tan(p0, p1, p2, p3, t):
    u = 1.0 - t
    return 3.0 * (u ** 2) * (p1 - p0) + 6.0 * u * t * (p2 - p1) + 3.0 * (t ** 2) * (p3 - p2)


def _add_bezier_tube(bm, p0, p1, p2, p3, r_start, r_end=None, steps=30, segs=24,
                     rib_amp=0.0, ribs=18, mat_idx=0, cap_ends=True):
    if r_end is None:
        r_end = r_start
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
        n_vec = n_vec - t * n_vec.dot(t)
        if n_vec.length < 1e-6:
            n_vec = Vector((1.0, 0.0, 0.0))
        n_vec.normalize()
        b_vec = t.cross(n_vec).normalized()

        end_fade = min(1.0, min(s * 12.0, (1.0 - s) * 12.0))
        rad = r_start * (1.0 - s) + r_end * s + rib_amp * end_fade * math.sin(2.0 * math.pi * ribs * s)
        rv = []
        for k in range(segs):
            a = 2.0 * math.pi * k / float(segs)
            pt = c + (n_vec * math.cos(a) + b_vec * math.sin(a)) * rad
            rv.append(bm.verts.new(pt))
        rings.append(rv)

    faces = []
    for si in range(steps):
        rA, rB = rings[si], rings[si + 1]
        va = (si / float(steps)) * 2.5
        vb = ((si + 1) / float(steps)) * 2.5
        for k in range(segs):
            nk = (k + 1) % segs
            ua = k / float(segs)
            ub = (k + 1) / float(segs)
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = mat_idx
            for lp, uv in zip(f.loops, [(ua, va), (ub, va), (ub, vb), (ua, vb)]):
                lp[uv_layer].uv = uv
            faces.append(f)

    if cap_ends:
        f0 = bm.faces.new(list(reversed(rings[0])))
        f0.material_index = mat_idx
        f1 = bm.faces.new(rings[-1])
        f1.material_index = mat_idx
        faces.extend([f0, f1])
    return faces


def _frame_from_yaw_pitch(yaw_deg, pitch_deg):
    # Returns (right, up, normal) for a cockpit panel facing the pilot (-Y)
    # Positive yaw turns face right (+X); positive pitch tilts top away (+Y) so face aims UP toward pilot!
    # Check: right x up = normal, with normal.y < 0!
    yr = math.radians(yaw_deg)
    pr = math.radians(pitch_deg)
    # Start with right=(1,0,0), up=(0,0,1), normal=(0,-1,0)
    # Rotate around X by -pr (so up tilts toward +Y: (0, sin(pr), cos(pr)), normal tilts toward +Z: (0, -cos(pr), sin(pr)))
    # Then rotate around Z by yr
    rot = Matrix.Rotation(yr, 3, "Z") @ Matrix.Rotation(-pr, 3, "X")
    right = (rot @ Vector((1.0, 0.0, 0.0))).normalized()
    up = (rot @ Vector((0.0, 0.0, 1.0))).normalized()
    normal = right.cross(up).normalized()
    assert normal.y < 0.0, f"Panel normal does not face pilot: {normal}"
    return right, up, normal


# ==============================================================================
# 4. ANGULAR DARK MATTE-GUNMETAL REPUBLIC CANOPY FRAME (Arc170_Cockpit_Frame)
# ==============================================================================

def _build_cockpit_frame(mats):
    # Heavy beveled dark-gunmetal A-pillar struts framing far left & right edges (beyond +-28 deg H!),
    # forward lower windshield sill bow, upper header bow (above +35 deg V), overhead spine rail,
    # mid-rear structural ribs, and armored lower side sill rails.
    bm = bmesh.new()

    # Chamfered hexagonal/flanged beam cross-section with inner structural channel (12-point profile)
    a_pillar_prof = [
        (-0.028, -0.020), (-0.012, -0.026), (0.012, -0.026), (0.028, -0.020),
        (0.032, -0.004),  (0.024, 0.014),   (0.014, 0.022),  (0.008, 0.015),
        (-0.008, 0.015),  (-0.014, 0.022),  (-0.024, 0.014), (-0.032, -0.004),
    ]
    rib_prof = [
        (-0.022, -0.016), (0.022, -0.016), (0.026, 0.002),
        (0.018, 0.018),   (-0.018, 0.018), (-0.026, 0.002),
    ]
    sill_prof = [
        (-0.036, -0.024), (0.036, -0.024), (0.042, 0.008),
        (0.028, 0.026),   (-0.028, 0.026), (-0.042, 0.008),
    ]

    # 1. Iconic Left & Right Diagonal Angular A-Pillar Struts (matches Ref 8 dramatic dark framing!)
    # Every point stays cleanly beyond +-28 deg H (min ~30.5 deg at forward dash corner, ~50 deg at top edge!)
    for side in (-1.0, 1.0):
        # Main lower-to-upper diagonal A-pillar sweep from forward dash corner back/up to canopy shoulder
        p0 = Vector((side * 0.56, 1.04, -0.22))
        p1 = Vector((side * 0.58, 0.78, -0.04))
        p2 = Vector((side * 0.54, 0.50, 0.21))
        p3 = Vector((side * 0.41, 0.22, 0.42))
        pts, tans, ups = [], [], []
        n_st = 16
        for i in range(n_st):
            t = i / float(n_st - 1)
            c = _eval_cubic_bezier(p0, p1, p2, p3, t)
            tg = _eval_cubic_bezier_tan(p0, p1, p2, p3, t).normalized()
            inward = Vector((-side * 0.72, 0.15, -0.68)).normalized()
            pts.append(c)
            tans.append(tg)
            ups.append(inward)
        _sweep_profile(bm, pts, tans, ups, a_pillar_prof, mat_idx=0, uv_u_scale=1.0, uv_v_scale=3.0)

        # Secondary inner slim bevel trim flange flanking A-pillar (Ref 8 double-stepped strut edge!)
        trim_prof = [(-0.011, -0.010), (0.011, -0.010), (0.013, 0.008), (-0.013, 0.008)]
        pts_in = [c + Vector((-side * 0.024, 0.016, -0.008)) for c in pts]
        _sweep_profile(bm, pts_in, tans, ups, trim_prof, mat_idx=0, uv_u_scale=0.6, uv_v_scale=3.0)

        # Corner structural gusset brackets & bolted clamps along A-pillar base & shoulder
        _add_bevel_box(
            bm, center=(side * 0.55, 0.96, -0.18), size=(0.082, 0.095, 0.068),
            rot_euler=(math.radians(24.0), math.radians(-side * 12.0), math.radians(-side * 14.0)),
            bevel_w=0.007, bevel_segs=2, mat_idx=0,
        )
        _add_bevel_box(
            bm, center=(side * 0.43, 0.24, 0.41), size=(0.075, 0.088, 0.058),
            rot_euler=(math.radians(-28.0), math.radians(side * 22.0), 0.0),
            bevel_w=0.007, bevel_segs=2, mat_idx=0,
        )

        # Upper shoulder-to-rear canopy longitudinal side rail (Y = +0.22 -> -0.70, Z = +0.42 -> +0.43)
        q0 = Vector((side * 0.41, 0.22, 0.42))
        q1 = Vector((side * 0.43, -0.10, 0.44))
        q2 = Vector((side * 0.42, -0.44, 0.43))
        q3 = Vector((side * 0.39, -0.70, 0.40))
        q_pts, q_tans, q_ups = [], [], []
        for i in range(12):
            t = i / 11.0
            q_pts.append(_eval_cubic_bezier(q0, q1, q2, q3, t))
            q_tans.append(_eval_cubic_bezier_tan(q0, q1, q2, q3, t).normalized())
            q_ups.append(Vector((-side * 0.55, 0.0, -0.84)).normalized())
        _sweep_profile(bm, q_pts, q_tans, q_ups, rib_prof, mat_idx=0, uv_u_scale=1.0, uv_v_scale=2.2)

        # Heavy lower armored side sill rail from forward nose corner back to rear bulkhead (Y = +1.04 -> -0.72)
        s0 = Vector((side * 0.56, 1.04, -0.23))
        s1 = Vector((side * 0.59, 0.52, -0.20))
        s2 = Vector((side * 0.60, -0.10, -0.16))
        s3 = Vector((side * 0.58, -0.72, -0.14))
        s_pts, s_tans, s_ups = [], [], []
        for i in range(14):
            t = i / 13.0
            s_pts.append(_eval_cubic_bezier(s0, s1, s2, s3, t))
            s_tans.append(_eval_cubic_bezier_tan(s0, s1, s2, s3, t).normalized())
            s_ups.append(Vector((0.0, 0.0, 1.0)))
        _sweep_profile(bm, s_pts, s_tans, s_ups, sill_prof, mat_idx=0, uv_u_scale=1.0, uv_v_scale=3.5)

        # Mid & Rear Vertical Side Canopy Ribs (behind pilot's eye, great for VR head-turn!)
        for y_rib, x_top, z_top, x_bot, z_bot in [
            (-0.18, side * 0.43, 0.44, side * 0.60, -0.16),
            (-0.68, side * 0.39, 0.40, side * 0.58, -0.14),
        ]:
            r_pts, r_tans, r_ups = [], [], []
            rb0 = Vector((x_bot, y_rib, z_bot))
            rb1 = Vector((x_bot * 1.01, y_rib, z_bot + 0.24))
            rb2 = Vector((x_top * 1.15, y_rib, z_top - 0.08))
            rb3 = Vector((x_top, y_rib, z_top))
            for i in range(10):
                t = i / 9.0
                r_pts.append(_eval_cubic_bezier(rb0, rb1, rb2, rb3, t))
                r_tans.append(_eval_cubic_bezier_tan(rb0, rb1, rb2, rb3, t).normalized())
                r_ups.append(Vector((0.0, 1.0, 0.0)))
            _sweep_profile(bm, r_pts, r_tans, r_ups, rib_prof, mat_idx=0, uv_u_scale=0.8, uv_v_scale=1.6)

    # 2. Forward Lower Windshield Sill Bow (strictly BELOW -8.5 deg V across entire width!)
    fw0 = Vector((-0.56, 1.04, -0.22))
    fw1 = Vector((-0.24, 1.17, -0.175))
    fw2 = Vector((0.24, 1.17, -0.175))
    fw3 = Vector((0.56, 1.04, -0.22))
    f_pts, f_tans, f_ups = [], [], []
    for i in range(16):
        t = i / 15.0
        f_pts.append(_eval_cubic_bezier(fw0, fw1, fw2, fw3, t))
        f_tans.append(_eval_cubic_bezier_tan(fw0, fw1, fw2, fw3, t).normalized())
        f_ups.append(Vector((0.0, -0.35, 0.94)).normalized())
    _sweep_profile(bm, f_pts, f_tans, f_ups, sill_prof, mat_idx=0, uv_u_scale=1.0, uv_v_scale=2.5)

    # 3. Upper Overhead Transverse Canopy Bows (strictly ABOVE +37 deg V so top FOV stays wide open like Ref 8!)
    for y_bow, x_end, z_end, z_crown, y_crown_off in [
        (0.22, 0.41, 0.42, 0.515, 0.24),   # Forward upper header arch (Y=0.46 at center, Z=0.515 -> +54 deg V!)
        (-0.18, 0.43, 0.44, 0.525, 0.04),  # Mid overhead rib arch
        (-0.68, 0.39, 0.40, 0.495, 0.0),   # Rear canopy bulkhead arch
    ]:
        b0 = Vector((-x_end, y_bow, z_end))
        b1 = Vector((-x_end * 0.48, y_bow + y_crown_off, z_crown))
        b2 = Vector((x_end * 0.48, y_bow + y_crown_off, z_crown))
        b3 = Vector((x_end, y_bow, z_end))
        b_pts, b_tans, b_ups = [], [], []
        for i in range(14):
            t = i / 13.0
            b_pts.append(_eval_cubic_bezier(b0, b1, b2, b3, t))
            b_tans.append(_eval_cubic_bezier_tan(b0, b1, b2, b3, t).normalized())
            b_ups.append(Vector((0.0, 0.0, -1.0)))
        _sweep_profile(bm, b_pts, b_tans, b_ups, rib_prof, mat_idx=0, uv_u_scale=1.0, uv_v_scale=2.0)

    # 4. Overhead Longitudinal Center Spine Rail (Y = +0.42 -> -0.70, Z = +0.50 -> +0.52)
    sp0 = Vector((0.0, 0.41, 0.495))
    sp1 = Vector((0.0, 0.08, 0.525))
    sp2 = Vector((0.0, -0.32, 0.520))
    sp3 = Vector((0.0, -0.70, 0.495))
    sp_pts, sp_tans, sp_ups = [], [], []
    for i in range(12):
        t = i / 11.0
        sp_pts.append(_eval_cubic_bezier(sp0, sp1, sp2, sp3, t))
        sp_tans.append(_eval_cubic_bezier_tan(sp0, sp1, sp2, sp3, t).normalized())
        sp_ups.append(Vector((0.0, 0.0, -1.0)))
    _sweep_profile(bm, sp_pts, sp_tans, sp_ups, rib_prof, mat_idx=0, uv_u_scale=0.8, uv_v_scale=2.4)

    return _new_obj("Arc170_Cockpit_Frame", bm, [mats["gunmetal"]], smooth=True, auto_box_uv=False)


# ==============================================================================
# 5. MULTI-PANE REPUBLIC FIGHTER BUBBLE CANOPY GLASS (Arc170_Canopy_Glass)
# ==============================================================================

def _build_canopy_glass(mats):
    # Sleek tapered Republic fighter canopy shell enclosing the cockpit frame from Y=+1.16 back to Y=-0.70
    # ONLY mesh/material with "canopy" or "glass"!
    bm = bmesh.new()
    # Longitudinal stations (y, half_width_sill, z_sill, half_width_shoulder, z_shoulder, z_crown)
    stations = [
        (1.16, 0.46, -0.19, 0.34, -0.10, -0.06),
        (1.04, 0.56, -0.22, 0.46, -0.05, 0.06),
        (0.84, 0.58, -0.21, 0.52,  0.07, 0.24),
        (0.62, 0.59, -0.20, 0.51,  0.22, 0.40),
        (0.38, 0.60, -0.19, 0.45,  0.37, 0.495),
        (0.10, 0.60, -0.17, 0.43,  0.43, 0.525),
        (-0.20, 0.60, -0.16, 0.43, 0.44, 0.525),
        (-0.48, 0.59, -0.15, 0.41, 0.42, 0.510),
        (-0.70, 0.58, -0.14, 0.39, 0.40, 0.495),
    ]
    n_u = 28  # smooth curved multi-pane arch cross-section
    grid = []
    for (y, hw_s, z_s, hw_sh, z_sh, z_c) in stations:
        row = []
        # Cross-section curve from left sill -> left shoulder -> top crown -> right shoulder -> right sill
        for ui in range(n_u):
            t = ui / float(n_u - 1)  # 0..1 left-to-right
            ang = (t - 0.5) * math.pi  # -pi/2 .. +pi/2
            sa = math.sin(ang)
            ca = math.cos(ang)
            # Blend faceted fighter side wall & curved crown dome
            x = sa * (hw_s * (1.0 - ca ** 1.6) + hw_sh * (ca ** 1.6) * 1.18)
            z = z_s + (z_c - z_s) * (max(0.0, ca) ** 0.68)
            # Slight extra push outward at shoulders for authentic ARC-170 greenhouse bevel
            if 0.25 < abs(sa) < 0.85:
                z = max(z, z_s + (z_sh - z_s) * (1.0 - abs(abs(sa) - 0.58)))
            row.append(bm.verts.new(Vector((x, y, z))))
        grid.append(row)

    uv_l = bm.loops.layers.uv.verify()
    for si in range(len(grid) - 1):
        rA, rB = grid[si], grid[si + 1]
        va = si / float(len(grid) - 1)
        vb = (si + 1) / float(len(grid) - 1)
        for ui in range(n_u - 1):
            ua = ui / float(n_u - 1)
            ub = (ui + 1) / float(n_u - 1)
            f = bm.faces.new((rA[ui], rA[ui + 1], rB[ui + 1], rB[ui]))
            f.material_index = 0
            for lp, uv in zip(f.loops, [(ua, va), (ub, va), (ub, vb), (ua, vb)]):
                lp[uv_l].uv = uv

    return _new_obj("Arc170_Canopy_Glass", bm, [mats["glass"]], smooth=True, auto_box_uv=False)


# ==============================================================================
# 6. WIDE 3-PANEL SYMMETRICAL CYAN CONSOLE & TWIN STALK GAUGES (Arc170_Console_Body)
# ==============================================================================

def _build_console_and_gauges(mats):
    # Builds ALL museum-grade console housings, recessed bays, arched top visor hood,
    # twin gooseneck stalk circular pop-up gauges + braided wiring harness loops,
    # and inner angled micro-display housings.
    # Returns (console_obj, hud_frames_dict) for pixel-perfect Arc170_Console_HUD construction!
    bm = bmesh.new()
    # Materials on Arc170_Console_Body:
    #   0: Arc170_Gunmetal (frames, stalks, circular gauge drums, brackets, fasteners)
    #   1: Arc170_Composite_Dark (matte-black wide monitor bezels & illuminated rocker panels)
    #   2: Arc170_Braided_Cable (curved braided wiring loops arching into stalk gauges!)

    hud_frames = {}

    # --- A. Main Structural Armored Dash Core & Sloped Glare Coaming (STRICTLY BEHIND ALL CONSOLE PANELS!) ---
    # Central forward dash structural firewall backing (Y = +0.92 .. +1.08, cleanly behind mid_c @ Y=0.808!)
    _add_bevel_box(
        bm, center=(0.0, 0.99, -0.27), size=(0.94, 0.16, 0.22),
        rot_euler=(math.radians(-6.0), 0.0, 0.0), bevel_w=0.012, bevel_segs=1,
        mat_idx=0,
    )
    # Sloped upper forward dash apron running out under windshield sill (Y = +0.93 .. +1.15, matte glare shield)
    _add_bevel_box(
        bm, center=(0.0, 1.04, -0.195), size=(0.92, 0.22, 0.046),
        rot_euler=(math.radians(-8.0), 0.0, 0.0), bevel_w=0.008, bevel_segs=1,
        mat_idx=1, uv_rect=(0.0, 1.0, 0.0, 0.65),
    )
    # Armored side dash wing shelves cleanly BEHIND & BELOW left & right wide monitors (Y = +0.86 .. +1.02)
    for side in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=(side * 0.40, 0.94, -0.27), size=(0.28, 0.16, 0.16),
            rot_euler=(math.radians(-4.0), 0.0, math.radians(-side * 16.0)),
            bevel_w=0.010, bevel_segs=1, mat_idx=0,
        )
        # Heavy angled structural knee brace tucked cleanly UNDER each wide monitor (Z = -0.38)
        _add_bevel_box(
            bm, center=(side * 0.34, 0.85, -0.375), size=(0.22, 0.18, 0.065),
            rot_euler=(math.radians(14.0), math.radians(side * 8.0), math.radians(-side * 20.0)),
            bevel_w=0.007, bevel_segs=1, mat_idx=1, uv_rect=(0.0, 1.0, 0.0, 0.65),
        )
    # Central pedestal spine connecting middle recessed console down into lower grid & floor (Y = +0.82 .. +0.96)
    _add_bevel_box(
        bm, center=(0.0, 0.88, -0.39), size=(0.30, 0.16, 0.22),
        bevel_w=0.010, bevel_segs=1, mat_idx=0,
    )

    # --- B. TIER 1: TOP ARCHED HOOD SCOPE (Center Dash Crest, Ref 8!) ---
    # Strictly below -7.3 deg V at outer crest so forward ARC-170 nose peeks cleanly above it!
    top_c = Vector((0.0, 0.865, -0.128))
    top_r, top_u, top_n = _frame_from_yaw_pitch(0.0, 8.0)
    top_w, top_h = 0.174, 0.058  # exact 3:1 aspect matching 240x80 UV rect!
    hud_frames["TOP_ARCH_SCOPE"] = ("quad", top_c + top_n * 0.002, top_r, top_u, top_w, top_h)

    # Compact matte-black inner screen bezel tucked 100% INSIDE the curved arched hood (zero square ears!)
    _add_recessed_bezel_frame(
        bm, top_c, top_r, top_u, top_w, top_h,
        border_w=0.008, border_h=0.005, depth_rear=0.058, lip_fwd=0.006,
        mat_idx=1, uv_rect=(0.0, 1.0, 0.0, 0.65),
    )

    # Iconic Sleek Curved Arched Visor Cowling Hood seamlessly wrapping the top scope (ZERO square corner ears!)
    n_arch = 18
    arch_pts, arch_tans, arch_ups = [], [], []
    for i in range(n_arch):
        s = -1.0 + 2.0 * i / float(n_arch - 1)  # -1..+1
        ax = s * 0.118
        # Smooth arch crest peaking at Z = -0.091 (-7.6 deg V) wrapping cleanly over & outside both corners!
        az = -0.158 + 0.067 * (math.cos(s * math.pi * 0.5) ** 0.38)
        ay = 0.866 + 0.014 * (1.0 - s * s)
        arch_pts.append(Vector((ax, ay, az)))
    for i in range(n_arch):
        i0 = max(0, i - 1)
        i1 = min(n_arch - 1, i + 1)
        arch_tans.append((arch_pts[i1] - arch_pts[i0]).normalized())
        arch_ups.append(Vector((0.0, 0.0, 1.0)))
    # Deep sculpted dark-gunmetal visor hood shell overhanging the recessed screen
    hood_prof = [
        (-0.058, -0.006), (0.050, -0.006), (0.056, 0.004),
        (0.044, 0.014),   (-0.044, 0.014), (-0.060, 0.002),
    ]
    _sweep_profile(bm, arch_pts, arch_tans, arch_ups, hood_prof, mat_idx=0, uv_u_scale=1.0, uv_v_scale=1.8)

    # Sleek underside divider shelf between top arched scope & middle recessed console
    _add_bevel_box(
        bm, center=(0.0, 0.858, -0.161), size=(0.242, 0.058, 0.012),
        rot_euler=(math.radians(-6.0), 0.0, 0.0), bevel_w=0.003, bevel_segs=1, mat_idx=0,
    )

    # --- C. TIER 2: MIDDLE RECESSED MAIN CONSOLE STACK (Ref 8!) ---
    # 100% UNOBSTRUCTED: twin circular cyan dials (left) + recessed square blue-cyan grid radar (center-right)
    # + narrow vertical amber LED bar (far right) inside a crisp stepped gunmetal instrument bay!
    mid_c = Vector((0.0, 0.808, -0.218))
    mid_r, mid_u, mid_n = _frame_from_yaw_pitch(0.0, 14.0)

    # Heavy outer stepped instrument bay surround housing
    _add_recessed_bezel_frame(
        bm, mid_c, mid_r, mid_u, 0.258, 0.106,
        border_w=0.020, border_h=0.015, depth_rear=0.095, lip_fwd=0.015,
        mat_idx=0,
    )
    # Recessed matte-black faceplate backing inside the middle instrument bay
    mid_rot = Matrix((mid_r, -mid_n, mid_u)).transposed()
    _add_bevel_box(
        bm, center=mid_c - mid_n * 0.006, size=(0.260, 0.010, 0.108),
        rot_mat=mid_rot, bevel_w=0.002, bevel_segs=1,
        mat_idx=1, uv_rect=(0.0, 1.0, 0.0, 0.65),
    )

    # C1. Twin Stacked Circular Beveled Cyan Analog Dials (left side of middle console, Ref 8!)
    dial_x = -0.092
    for key, dz_off in [("DIAL_SPEED", 0.026), ("DIAL_SHIELD", -0.026)]:
        dc = mid_c + mid_r * dial_x + mid_u * dz_off + mid_n * 0.004
        _add_beveled_ring_housing(
            bm, dc, mid_r, mid_u, r_in=0.021, r_out=0.0258,
            depth_rear=0.018, lip_fwd=0.009, segs=36, mat_idx=0,
        )
        hud_frames[key] = ("disc", dc + mid_n * 0.002, mid_r, mid_u, 0.0212)

    # C2. Square Recessed Blue-Cyan Tactical Grid Radar (center-right of middle console, Ref 8!)
    rad_c = mid_c + mid_r * 0.004 + mid_u * 0.000 + mid_n * 0.001
    _add_recessed_bezel_frame(
        bm, rad_c, mid_r, mid_u, 0.094, 0.094,
        border_w=0.009, border_h=0.007, depth_rear=0.022, lip_fwd=0.011,
        mat_idx=1, uv_rect=(0.0, 1.0, 0.0, 0.65),
    )
    hud_frames["CENTER_RADAR"] = ("quad", rad_c + mid_n * 0.002, mid_r, mid_u, 0.094, 0.094)

    # C3. Narrow Vertical Amber LED Bar (far-right of middle console, Ref 8!)
    led_c = mid_c + mid_r * 0.092 + mid_u * 0.000 + mid_n * 0.002
    _add_recessed_bezel_frame(
        bm, led_c, mid_r, mid_u, 0.036, 0.072,
        border_w=0.008, border_h=0.009, depth_rear=0.018, lip_fwd=0.008,
        mat_idx=0,
    )
    hud_frames["LED_STRIP"] = ("quad", led_c + mid_n * 0.002, mid_r, mid_u, 0.036, 0.072)

    # Tiny machined hex bolts around the middle console frame corners
    for sx_b in (-0.138, 0.138):
        for sz_b in (-0.056, 0.056):
            bp = mid_c + mid_r * sx_b + mid_u * sz_b + mid_n * 0.014
            _add_cylinder(bm, bp - mid_n * 0.003, bp + mid_n * 0.004, 0.0042, 0.0038, segs=6, bevel_caps=0.001, mat_idx=0)

    # --- D. TIER 3: LOWER WIDE ANGLED CYAN TACTICAL GRID PANEL (Ref 8!) ---
    low_c = Vector((0.0, 0.728, -0.320))
    low_r, low_u, low_n = _frame_from_yaw_pitch(0.0, 42.0)
    low_w, low_h = 0.234, 0.078  # exact 3:1 aspect matching 240x80 UV rect!
    _add_recessed_bezel_frame(
        bm, low_c, low_r, low_u, low_w, low_h,
        border_w=0.020, border_h=0.016, depth_rear=0.072, lip_fwd=0.012,
        mat_idx=0,
    )
    hud_frames["LOWER_GRID"] = ("quad", low_c + low_n * 0.002, low_r, low_u, low_w, low_h)

    # Flush lower console side-skirt bolsters with subtle recessed backlit indicators
    for side in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=(side * 0.155, 0.768, -0.335), size=(0.032, 0.095, 0.048),
            rot_euler=(math.radians(-42.0), 0.0, 0.0),
            bevel_w=0.005, bevel_segs=1, mat_idx=0,
        )

    # --- E. LEFT & RIGHT WIDE ANGLED CYAN MONITORS (Ref 8!) ---
    for key, side in [("LEFT_MONITOR", -1.0), ("RIGHT_MONITOR", 1.0)]:
        # Canted symmetrically inward toward pilot (+20 deg left, -20 deg right) & pitched +12 deg up!
        mc = Vector((side * 0.326, 0.718, -0.214))
        mr, mu, mn = _frame_from_yaw_pitch(-side * 20.0, 12.0)
        mw, mh = 0.232, 0.145  # exact 1.60:1 aspect matching 240x150 UV rect!

        # Heavy chamfered matte-black composite monitor housing with deep recessed lip
        _add_recessed_bezel_frame(
            bm, mc, mr, mu, mw, mh,
            border_w=0.022, border_h=0.020, depth_rear=0.062, lip_fwd=0.015,
            mat_idx=1, uv_rect=(0.0, 1.0, 0.0, 0.65),
        )
        # Machined gunmetal outer protective bumper rails along top & bottom edges of monitor
        m_rot = Matrix((mr, -mn, mu)).transposed()
        for ez in (-1.0, 1.0):
            bar_c = mc + mu * (ez * (mh * 0.5 + 0.022)) - mn * 0.014
            _add_bevel_box(
                bm, center=bar_c, size=(mw + 0.034, 0.040, 0.011),
                rot_mat=m_rot, bevel_w=0.003, bevel_segs=2, mat_idx=0,
            )
        # Rear articulated pedestal arm connecting monitor back to dash wing structure
        arm_p0 = mc - mn * 0.056 - mu * 0.018
        arm_p1 = Vector((side * 0.38, 0.90, -0.255))
        _add_cylinder(bm, arm_p0, arm_p1, 0.024, 0.030, segs=24, bevel_caps=0.004, mat_idx=0)
        # 4 corner bezel hex fasteners
        for sx_f in (-1.0, 1.0):
            for sz_f in (-1.0, 1.0):
                fp = mc + mr * (sx_f * (mw * 0.5 + 0.013)) + mu * (sz_f * (mh * 0.5 + 0.012)) + mn * 0.014
                _add_cylinder(bm, fp - mn * 0.003, fp + mn * 0.004, 0.0038, 0.0034, segs=6, bevel_caps=0.001, mat_idx=0)

        hud_frames[key] = ("quad", mc + mn * 0.002, mr, mu, mw, mh)

    # --- F. TWIN SIGNATURE STALK-MOUNTED CIRCULAR POP-UP CYAN GAUGES (Ref 8 HERO FEATURE!) ---
    # Cleanly OUTSIDE +-18 deg H (inner rim ~25.5 deg H, center ~30.5 deg H, outer rim ~35.5 deg H!)
    for key, side in [("GAUGE_LEFT", -1.0), ("GAUGE_RIGHT", 1.0)]:
        gc = Vector((side * 0.398, 0.778, -0.020))
        gr, gu, gn = _frame_from_yaw_pitch(-side * 18.0, 4.0)
        g_rad_in = 0.051
        g_rad_out = 0.063

        # Deep 36-segment chamfered circular bezel rim + cylindrical rear housing drum
        _add_beveled_ring_housing(
            bm, gc, gr, gu, r_in=g_rad_in, r_out=g_rad_out,
            depth_rear=0.066, lip_fwd=0.015, segs=36, mat_idx=0,
        )
        # Rear stepped connector end-cap (compact tri budget, high visual detail!)
        drum_p0 = gc - gn * 0.056
        drum_p1 = gc - gn * 0.078
        _add_cylinder(bm, drum_p0, drum_p1, 0.044, 0.036, segs=24, bevel_caps=0.004, mat_idx=1,
                      uv_rect=(0.0, 1.0, 0.0, 0.65))

        # Articulated S-curved matte-gunmetal gooseneck stalk rising directly from top of wide monitor!
        st_base = Vector((side * 0.368, 0.735, -0.120))
        st_c1 = Vector((side * 0.382, 0.764, -0.102))
        st_c2 = Vector((side * 0.404, 0.804, -0.094))
        st_top = gc - gu * 0.054 - gn * 0.020
        _add_bezier_tube(bm, st_base, st_c1, st_c2, st_top, r_start=0.014, r_end=0.011,
                         steps=10, segs=24, mat_idx=0)
        # Bolted base flange on top edge of monitor + articulated spherical knuckle collar mid-stalk
        _add_cylinder(bm, st_base - Vector((0, 0, 0.010)), st_base + Vector((0, 0, 0.010)),
                      0.025, 0.020, segs=24, bevel_caps=0.003, mat_idx=0)
        knuckle_pt = _eval_cubic_bezier(st_base, st_c1, st_c2, st_top, 0.52)
        _add_cylinder(bm, knuckle_pt - Vector((0.017, 0, 0)), knuckle_pt + Vector((0.017, 0, 0)),
                      0.015, 0.015, segs=24, bevel_caps=0.003, mat_idx=0)
        # Top gauge mounting yoke lug
        _add_bevel_box(
            bm, center=st_top + Vector((0, 0.005, 0.006)), size=(0.034, 0.034, 0.022),
            rot_euler=(0.0, 0.0, math.radians(-side * 18.0)), bevel_w=0.004, bevel_segs=1, mat_idx=0,
        )

        # Signature Curved Braided Wiring Harness Loop arching from monitor top into rear of circular gauge (Ref 8!)
        # Kept strictly outside +-20 deg H!
        w0 = Vector((side * 0.285, 0.758, -0.122))
        w1 = Vector((side * 0.278, 0.778, -0.052))
        w2 = Vector((side * 0.318, 0.798, -0.022))
        w3 = gc - gr * (side * 0.044) - gn * 0.036
        _add_bezier_tube(bm, w0, w1, w2, w3, r_start=0.0075, r_end=0.0068,
                         steps=12, segs=24, rib_amp=0.0, mat_idx=2)
        # Cable strain-relief rubber grommet at monitor base
        _add_cylinder(bm, w0 - Vector((0, 0, 0.006)), w0 + Vector((0, 0, 0.012)),
                      0.012, 0.009, segs=24, bevel_caps=0.002, mat_idx=0)

        hud_frames[key] = ("disc", gc + gn * 0.002, gr, gu, g_rad_in + 0.001)

    # --- G. TWIN SMALL ANGLED INNER MICRO-STATUS DISPLAYS (Flanking Center Stack, Ref 8!) ---
    # Strictly below -8.5 deg V so they stay 100% clear of the [-5..+24 deg] combat window!
    # Left Inner Micro-Display: rounded chamfered dark square bezel
    ml_c = Vector((-0.184, 0.822, -0.148))
    ml_r, ml_u, ml_n = _frame_from_yaw_pitch(16.0, 10.0)
    _add_recessed_bezel_frame(
        bm, ml_c, ml_r, ml_u, 0.042, 0.038,
        border_w=0.008, border_h=0.008, depth_rear=0.032, lip_fwd=0.008,
        mat_idx=1, uv_rect=(0.0, 1.0, 0.0, 0.65),
    )
    _add_cylinder(bm, ml_c - ml_n * 0.028, Vector((-0.145, 0.855, -0.175)),
                  0.010, 0.012, segs=24, bevel_caps=0.002, mat_idx=0)
    hud_frames["MICRO_LEFT"] = ("quad", ml_c + ml_n * 0.002, ml_r, ml_u, 0.042, 0.038)

    # Right Inner Micro-Gauge: circular beveled dark sensor drum (matches Ref 8 right circular micro-display!)
    mr_c = Vector((0.186, 0.822, -0.142))
    mr_r, mr_u, mr_n = _frame_from_yaw_pitch(-16.0, 10.0)
    _add_beveled_ring_housing(
        bm, mr_c, mr_r, mr_u, r_in=0.023, r_out=0.029,
        depth_rear=0.034, lip_fwd=0.009, segs=32, mat_idx=0,
    )
    _add_cylinder(bm, mr_c - mr_n * 0.030, Vector((0.148, 0.855, -0.175)),
                  0.010, 0.012, segs=24, bevel_caps=0.002, mat_idx=0)
    hud_frames["MICRO_RIGHT"] = ("disc", mr_c + mr_n * 0.002, mr_r, mr_u, 0.0235)

    console_obj = _new_obj(
        "Arc170_Console_Body", bm,
        [mats["gunmetal"], mats["composite"], mats["cable"]],
        smooth=True, auto_box_uv=False,
    )
    return console_obj, hud_frames


# ==============================================================================
# 7. FLIGHT CONTROLS, THROTTLE, SIDE ROCKER BANKS & HOSES (Arc170_Flight_Controls)
# ==============================================================================

def _build_flight_controls(mats):
    bm = bmesh.new()
    # Materials: 0=gunmetal, 1=composite (with backlit switch atlas!), 2=seat (grip/boot), 3=cable

    # 1. Center Lower Republic Flight Stick Grip (cleanly below lower tactical grid!)
    stick_base = Vector((0.0, 0.50, -0.54))
    # Gimbal collar plate & pleated rubber dust boot
    _add_cylinder(bm, stick_base, stick_base + Vector((0, 0, 0.024)), 0.068, 0.056, segs=24, bevel_caps=0.004, mat_idx=0)
    _add_bezier_tube(
        bm, stick_base + Vector((0, 0, 0.022)), stick_base + Vector((0, 0.01, 0.062)),
        stick_base + Vector((0, 0.015, 0.092)), stick_base + Vector((0, 0.010, 0.118)),
        r_start=0.048, r_end=0.022, steps=12, segs=24, rib_amp=0.0045, ribs=5, mat_idx=2,
    )
    # Ergonomic curved Republic fighter control column & ribbed leather-wrapped grip
    g0 = Vector((0.0, 0.510, -0.422))
    g1 = Vector((0.0, 0.525, -0.375))
    g2 = Vector((0.0, 0.505, -0.338))
    g3 = Vector((0.0, 0.488, -0.304))
    _add_bezier_tube(bm, g0, g1, g2, g3, r_start=0.019, r_end=0.021, steps=12, segs=24,
                     rib_amp=0.0, mat_idx=2)
    # Stick top weapons head pod (dual thumb hat switches, forward cannon trigger, master fire cap)
    _add_bevel_box(
        bm, center=(0.0, 0.494, -0.296), size=(0.048, 0.056, 0.036),
        rot_euler=(math.radians(16.0), 0.0, 0.0), bevel_w=0.007, bevel_segs=2, mat_idx=0,
    )
    # Illuminated red/amber fire button & twin thumb castle hats
    _add_cylinder(bm, (0.0, 0.486, -0.278), (0.0, 0.483, -0.268), 0.011, 0.009, segs=24,
                  bevel_caps=0.002, mat_idx=1, uv_rect=(0.12, 0.20, 0.78, 0.90))
    for sx_h in (-0.016, 0.016):
        _add_cylinder(bm, (sx_h, 0.498, -0.278), (sx_h, 0.496, -0.270), 0.007, 0.006, segs=24,
                      bevel_caps=0.0015, mat_idx=0)
    # Forward curved trigger guard & trigger
    _add_bevel_box(
        bm, center=(0.0, 0.526, -0.324), size=(0.012, 0.022, 0.034),
        rot_euler=(math.radians(-18.0), 0.0, 0.0), bevel_w=0.002, bevel_segs=2, mat_idx=0,
    )

    # 2. Left Side Throttle Quadrant Assembly (X = -0.45, Y = 0.25..0.55, Z = -0.35)
    # Sloped throttle rail housing
    _add_bevel_box(
        bm, center=(-0.47, 0.40, -0.37), size=(0.13, 0.34, 0.095),
        rot_euler=(math.radians(-4.0), math.radians(-10.0), 0.0), bevel_w=0.009, bevel_segs=1, mat_idx=0,
    )
    # Recessed twin detent tracks
    _add_bevel_box(
        bm, center=(-0.455, 0.41, -0.318), size=(0.048, 0.24, 0.014),
        rot_euler=(math.radians(-4.0), math.radians(-10.0), 0.0), bevel_w=0.003, bevel_segs=1,
        mat_idx=1, uv_rect=(0.0, 0.5, 0.74, 0.96), uv_scale=3.0,
    )
    # Heavy twin-lever Republic fighter throttle arm & ergonomic T-bar handle
    for ox in (-0.435, -0.475):
        _add_cylinder(bm, (ox, 0.43, -0.325), (ox, 0.46, -0.252), 0.011, 0.009, segs=24, bevel_caps=0.002, mat_idx=0)
    _add_cylinder(bm, (-0.502, 0.464, -0.248), (-0.408, 0.464, -0.254), 0.022, 0.022, segs=24, bevel_caps=0.005, mat_idx=2)
    _add_cylinder(bm, (-0.512, 0.464, -0.247), (-0.496, 0.464, -0.248), 0.026, 0.024, segs=24, bevel_caps=0.004, mat_idx=0)

    # 3. Left & Right Illuminated Side Rocker Console Banks (extending back along both tub walls!)
    for side in (-1.0, 1.0):
        # Main angled side avionics console shelf
        _add_bevel_box(
            bm, center=(side * 0.49, 0.06, -0.34), size=(0.15, 0.62, 0.11),
            rot_euler=(0.0, math.radians(side * 16.0), 0.0), bevel_w=0.009, bevel_segs=1,
            mat_idx=1, uv_rect=(0.0, 1.0, 0.0, 0.65),
        )
        # Glowing Republic backlit rocker switch plates mapped cleanly to top switch atlas (v = 0.74..0.98!)
        for y_bank in (0.24, 0.04, -0.16):
            _add_bevel_box(
                bm, center=(side * 0.475, y_bank, -0.282), size=(0.095, 0.145, 0.014),
                rot_euler=(0.0, math.radians(side * 16.0), 0.0), bevel_w=0.003, bevel_segs=1,
                mat_idx=1, uv_rect=(0.04, 0.96, 0.74, 0.98), uv_scale=4.5,
            )
            # Physical raised toggle guard rails flanking each switch bank
            for gy_off in (-0.078, 0.078):
                _add_bevel_box(
                    bm, center=(side * 0.475, y_bank + gy_off, -0.274), size=(0.105, 0.010, 0.014),
                    rot_euler=(0.0, math.radians(side * 16.0), 0.0), bevel_w=0.002, bevel_segs=1, mat_idx=0,
                )

        # Right side rotary selector dials & master arm guarded toggle
        if side > 0:
            for dy_k in (0.36, 0.44, 0.51):
                _add_cylinder(
                    bm, (0.455, dy_k, -0.305), (0.448, dy_k, -0.282),
                    0.017, 0.014, segs=24, bevel_caps=0.003, mat_idx=0,
                )

        # Braided Hydraulic / Avionics Conduits running along both inner side walls below sills
        h0 = Vector((side * 0.535, 0.88, -0.265))
        h1 = Vector((side * 0.555, 0.46, -0.245))
        h2 = Vector((side * 0.560, -0.12, -0.215))
        h3 = Vector((side * 0.540, -0.66, -0.195))
        _add_bezier_tube(bm, h0, h1, h2, h3, r_start=0.014, r_end=0.014,
                         steps=10, segs=24, rib_amp=0.0, mat_idx=3)
        # Secondary thinner braided cable underneath
        _add_bezier_tube(
            bm, h0 - Vector((0, 0, 0.032)), h1 - Vector((0, 0, 0.032)),
            h2 - Vector((0, 0, 0.032)), h3 - Vector((0, 0, 0.032)),
            r_start=0.009, r_end=0.009, steps=10, segs=24, rib_amp=0.0, mat_idx=3,
        )

    return _new_obj(
        "Arc170_Flight_Controls", bm,
        [mats["gunmetal"], mats["composite"], mats["seat"], mats["cable"]],
        smooth=True, auto_box_uv=False,
    )


# ==============================================================================
# 8. WATERTIGHT REPUBLIC COCKPIT TUB, SEAT & REAR BULKHEAD (Arc170_Cockpit_Tub)
# ==============================================================================

def _build_cockpit_tub(mats):
    # Solid watertight dark Republic cockpit tub extending cleanly back to Y = -0.72 for VR head-turn,
    # complete with contoured footwell, armored side bulkheads, structural cockpit ribs,
    # padded dark-charcoal Clone Pilot seat backrest & headrest, and armored rear bulkhead!
    bm = bmesh.new()
    # Materials: 0=gunmetal, 1=composite, 2=seat

    # 1. Contoured Watertight Floor Pan & Forward Footwell Bulkhead (Y = -0.72 .. +1.08)
    _add_bevel_box(
        bm, center=(0.0, 0.16, -0.58), size=(1.14, 1.84, 0.075),
        bevel_w=0.014, bevel_segs=1, mat_idx=0,
    )
    # Forward watertight footwell firewall closing gap beneath dash (Y = +1.06)
    _add_bevel_box(
        bm, center=(0.0, 1.04, -0.39), size=(1.12, 0.08, 0.42),
        bevel_w=0.012, bevel_segs=1, mat_idx=0,
    )
    # Twin sloped foot rudder pedal boxes in deep footwell
    for side in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=(side * 0.19, 0.86, -0.49), size=(0.11, 0.03, 0.13),
            rot_euler=(math.radians(-24.0), 0.0, 0.0), bevel_w=0.005, bevel_segs=1, mat_idx=0,
        )

    # 2. Watertight Left & Right Armored Side Tub Walls (sealing sill rail down to floor pan!)
    for side in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=(side * 0.585, 0.16, -0.37), size=(0.075, 1.84, 0.48),
            rot_euler=(0.0, math.radians(side * 4.0), 0.0), bevel_w=0.012, bevel_segs=1, mat_idx=0,
        )
        # Interior acoustic/armored ribbed side liner panels
        for y_rib in (0.62, 0.24, -0.14, -0.50):
            _add_bevel_box(
                bm, center=(side * 0.542, y_rib, -0.36), size=(0.032, 0.055, 0.36),
                bevel_w=0.006, bevel_segs=1, mat_idx=1, uv_rect=(0.0, 1.0, 0.0, 0.65),
            )

    # 3. Contoured Watertight Rear Cockpit Bulkhead & Aerodynamic Rear Canopy Turtledeck (Y = -0.69 .. -1.16)
    # Lower watertight tub bulkhead sealing floor to sill line
    _add_bevel_box(
        bm, center=(0.0, -0.72, -0.36), size=(1.16, 0.09, 0.48),
        bevel_w=0.014, bevel_segs=1, mat_idx=0,
    )
    # Contoured arched upper rear canopy seal & streamlined dorsal turtledeck fairing (matches canopy curve!)
    bk_stations = [
        (-0.68, 0.57, -0.15, 0.39, 0.40, 0.495),
        (-0.82, 0.58, -0.16, 0.37, 0.37, 0.460),
        (-1.02, 0.56, -0.18, 0.32, 0.28, 0.360),
        (-1.22, 0.52, -0.22, 0.24, 0.14, 0.200),
    ]
    bk_rings = []
    for (yb, hws, zs, hwsh, zsh, zc) in bk_stations:
        pts_bk = [
            (-hws, zs), (-hwsh * 1.15, (zs + zsh) * 0.55), (-hwsh, zsh),
            (-hwsh * 0.45, zc * 0.96), (0.0, zc), (hwsh * 0.45, zc * 0.96),
            (hwsh, zsh), (hwsh * 1.15, (zs + zsh) * 0.55), (hws, zs),
            (hws * 0.92, -0.56), (-hws * 0.92, -0.56),
        ]
        bk_rings.append([bm.verts.new(Vector((px, yb, pz))) for (px, pz) in pts_bk])
    n_bk = len(bk_rings[0])
    bk_faces = []
    for si in range(len(bk_rings) - 1):
        rA, rB = bk_rings[si], bk_rings[si + 1]
        for j in range(n_bk):
            nj = (j + 1) % n_bk
            f = bm.faces.new((rA[j], rA[nj], rB[nj], rB[j]))
            f.material_index = 0
            bk_faces.append(f)
    f_bk_front = bm.faces.new(list(reversed(bk_rings[0])))
    f_bk_front.material_index = 0
    f_bk_tail = bm.faces.new(bk_rings[-1])
    f_bk_tail.material_index = 0
    bk_faces.extend([f_bk_front, f_bk_tail])
    _apply_box_uv(bm, scale=1.4, faces=bk_faces)

    # Recessed interior armored bulkhead avionics bay & illuminated circuit strips (visible in VR look-back!)
    _add_bevel_box(
        bm, center=(0.0, -0.655, 0.06), size=(0.68, 0.045, 0.44),
        bevel_w=0.010, bevel_segs=1, mat_idx=1, uv_rect=(0.0, 1.0, 0.0, 0.65),
    )
    for side in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=(side * 0.31, -0.645, 0.09), size=(0.06, 0.055, 0.40),
            rot_euler=(0.0, math.radians(-side * 12.0), 0.0), bevel_w=0.007, bevel_segs=1, mat_idx=0,
        )
        _add_bevel_box(
            bm, center=(side * 0.22, -0.630, 0.18), size=(0.11, 0.016, 0.042),
            bevel_w=0.003, bevel_segs=1, mat_idx=1, uv_rect=(0.05, 0.95, 0.75, 0.98), uv_scale=3.0,
        )

    # 4. Contoured Armored Republic Pilot Ejection Seat & Headrest (behind eye camera at Y = -0.26..-0.58)
    # Seat cushion pan
    _add_bevel_box(
        bm, center=(0.0, -0.04, -0.49), size=(0.50, 0.48, 0.11),
        rot_euler=(math.radians(6.0), 0.0, 0.0), bevel_w=0.022, bevel_segs=2, mat_idx=2,
    )
    # Armored gunmetal seat shell backplate
    _add_bevel_box(
        bm, center=(0.0, -0.35, -0.14), size=(0.50, 0.075, 0.66),
        rot_euler=(math.radians(-14.0), 0.0, 0.0), bevel_w=0.014, bevel_segs=1, mat_idx=0,
    )
    # Padded ribbed backrest cushion bolsters
    for idx_b, (bz, by) in enumerate([(-0.34, -0.27), (-0.18, -0.31), (-0.02, -0.35)]):
        _add_bevel_box(
            bm, center=(0.0, by, bz), size=(0.40, 0.068, 0.145),
            rot_euler=(math.radians(-14.0), 0.0, 0.0), bevel_w=0.018, bevel_segs=2, mat_idx=2,
        )
    # Side torso containment bolsters
    for side in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=(side * 0.23, -0.27, -0.16), size=(0.075, 0.14, 0.46),
            rot_euler=(math.radians(-14.0), 0.0, math.radians(-side * 16.0)),
            bevel_w=0.016, bevel_segs=2, mat_idx=2,
        )
    # Contoured Armored Headrest & Ejection Rails (at Y = -0.39, Z = +0.18, cleanly behind eye!)
    _add_bevel_box(
        bm, center=(0.0, -0.43, 0.18), size=(0.30, 0.085, 0.19),
        rot_euler=(math.radians(-10.0), 0.0, 0.0), bevel_w=0.016, bevel_segs=2, mat_idx=0,
    )
    _add_bevel_box(
        bm, center=(0.0, -0.385, 0.18), size=(0.24, 0.062, 0.155),
        rot_euler=(math.radians(-10.0), 0.0, 0.0), bevel_w=0.018, bevel_segs=2, mat_idx=2,
    )
    for side in (-1.0, 1.0):
        _add_cylinder(
            bm, (side * 0.14, -0.47, -0.48), (side * 0.14, -0.50, 0.34),
            0.020, 0.018, segs=24, bevel_caps=0.004, mat_idx=0,
        )

    return _new_obj(
        "Arc170_Cockpit_Tub", bm,
        [mats["gunmetal"], mats["composite"], mats["seat"]],
        smooth=True, auto_box_uv=False,
    )


# ==============================================================================
# 9. EXTERIOR FORWARD ARC-170 REPUBLIC NOSE, INTAKES & WING ROOTS (Arc170_Exterior_Hull)
# ==============================================================================

def _build_exterior_hull(mats):
    # Iconic Episode III / Battlefront II ARC-170 Starfighter exterior visible ahead through glass:
    # 1. Long tapered weathered Republic off-white/grey & crimson-maroon forward nose (Y = +0.96 .. +4.35)
    #    with raised central dorsal sensor ridge - STRICTLY BELOW -6.1 deg V across center window!
    # 2. Twin muscular cylindrical jet-turbine engine intake cowlings (X = +-0.96, Y = +0.15 .. +1.90)
    # 3. Swept heavy S-foil wing roots & outer heavy laser cannon cowlings framing outer peripheral view!
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.verify()

    # --- 1. Long Tapered ARC-170 Forward Republic Snout (Lofted Beveled Hexagonal/Chined Fuselage) ---
    # Boldly visible ahead through windshield right above arched hood, STRICTLY below -6.1 deg V!
    #   z_lim(y) at -6.0 deg = 0.012 - (y - 0.095) * 0.1051
    #   Y=1.00: -0.083 | Y=1.50: -0.136 | Y=2.30: -0.220 | Y=3.20: -0.314 | Y=4.25: -0.425
    nose_stations = [
        # (y, half_w_top, half_w_mid, half_w_bot, z_top, z_chine, z_bot)
        (0.96, 0.46, 0.63, 0.50, -0.142, -0.248, -0.58),
        (1.35, 0.41, 0.57, 0.45, -0.152, -0.258, -0.57),
        (1.85, 0.36, 0.50, 0.39, -0.194, -0.288, -0.56),
        (2.45, 0.29, 0.42, 0.32, -0.254, -0.338, -0.56),
        (3.15, 0.22, 0.33, 0.24, -0.328, -0.398, -0.56),
        (3.80, 0.15, 0.22, 0.16, -0.398, -0.456, -0.57),
        (4.28, 0.09, 0.13, 0.09, -0.450, -0.498, -0.58),
        (4.46, 0.04, 0.06, 0.04, -0.482, -0.516, -0.57),
    ]
    # Cross-section profile (14 points around perimeter for crisp beveled top deck, angled chines & belly!)
    nose_rings = []
    for (y, hwt, hwm, hwb, zt, zc, zb) in nose_stations:
        # Subtle crown on top deck
        zcrown = zt + 0.012
        pts_2d = [
            (0.0, zcrown),
            (hwt * 0.45, zt + 0.008),
            (hwt, zt),
            (hwt + (hwm - hwt) * 0.55, zt * 0.55 + zc * 0.45),
            (hwm, zc),
            (hwm * 0.94, zc * 0.55 + zb * 0.45),
            (hwb, zb),
            (0.0, zb - 0.018),
            (-hwb, zb),
            (-hwm * 0.94, zc * 0.55 + zb * 0.45),
            (-hwm, zc),
            (-(hwt + (hwm - hwt) * 0.55), zt * 0.55 + zc * 0.45),
            (-hwt, zt),
            (-hwt * 0.45, zt + 0.008),
        ]
        nose_rings.append([bm.verts.new(Vector((px, y, pz))) for (px, pz) in pts_2d])

    n_p = len(nose_rings[0])
    for si in range(len(nose_rings) - 1):
        rA, rB = nose_rings[si], nose_rings[si + 1]
        va = si / float(len(nose_rings) - 1) * 2.2
        vb = (si + 1) / float(len(nose_rings) - 1) * 2.2
        for j in range(n_p):
            nj = (j + 1) % n_p
            f = bm.faces.new((rA[j], rA[nj], rB[nj], rB[j]))
            f.material_index = 0
            # Map iconic Republic crimson-maroon livery stripes onto outer top deck bands & nose tip!
            # j = 1, 12 are outer top deck stripes; si >= 5 adds classic crimson nose tip chevron!
            is_crimson = (j in (1, 12)) or (si == 5 and j in (0, 2, 11, 13))
            is_dark = (j in (4, 5, 8, 9))
            if is_crimson:
                u0, u1 = 0.56, 0.80
            elif is_dark:
                u0, u1 = 0.86, 0.98
            else:
                u0, u1 = 0.04, 0.50
            for lp, uv in zip(f.loops, [(u0, va), (u1, va), (u1, vb), (u0, vb)]):
                lp[uv_l].uv = uv

    # Cap blunt nose sensor tip cleanly
    f_tip = bm.faces.new(nose_rings[-1])
    f_tip.material_index = 0
    _apply_box_uv(bm, scale=2.0, u_min=0.86, u_max=0.98, faces=[f_tip])

    # Raised central dorsal sensor ridge along ARC-170 nose spine (Y = +1.15 .. +3.90, strictly <= -5.95 deg V!)
    ridge_st = [
        (1.16, 0.074, -0.144, -0.130),
        (1.75, 0.070, -0.186, -0.172),
        (2.45, 0.062, -0.256, -0.242),
        (3.25, 0.050, -0.340, -0.326),
        (3.90, 0.034, -0.412, -0.400),
    ]
    r_rings = []
    for (y, hw, zb, zt) in ridge_st:
        pts_r = [
            (-hw, zb), (hw, zb), (hw * 0.72, zt), (0.0, zt + 0.008), (-hw * 0.72, zt)
        ]
        r_rings.append([bm.verts.new(Vector((px, y, pz))) for (px, pz) in pts_r])
    for si in range(len(r_rings) - 1):
        rA, rB = r_rings[si], r_rings[si + 1]
        for j in range(5):
            nj = (j + 1) % 5
            f = bm.faces.new((rA[j], rA[nj], rB[nj], rB[j]))
            f.material_index = 0
            u0, u1 = (0.56, 0.80) if j in (2, 3) else (0.05, 0.48)
            _apply_box_uv(bm, scale=1.5, u_min=u0, u_max=u1, faces=[f])
    f_rf = bm.faces.new(r_rings[-1])
    f_rb = bm.faces.new(list(reversed(r_rings[0])))
    for ff in (f_rf, f_rb):
        ff.material_index = 0
        _apply_box_uv(bm, scale=2.0, u_min=0.86, u_max=0.98, faces=[ff])

    # Forward nose sensor probe barrels & lateral cheek vent gills
    for side in (-1.0, 1.0):
        # Nose cheek recessed dark armor strip & vent louvers
        _add_bevel_box(
            bm, center=(side * 0.42, 2.05, -0.34), size=(0.045, 0.92, 0.075),
            rot_euler=(math.radians(-6.0), math.radians(-side * 16.0), math.radians(-side * 9.0)),
            bevel_w=0.006, bevel_segs=1, mat_idx=0, uv_rect=(0.86, 0.98, 0.0, 1.0),
        )
        # Forward twin chin sensor probes near nose tip
        _add_cylinder(
            bm, (side * 0.14, 3.85, -0.49), (side * 0.11, 4.58, -0.54),
            0.024, 0.014, segs=24, bevel_caps=0.003, mat_idx=0, uv_rect=(0.86, 0.98, 0.0, 1.0),
        )
        # Exterior armored cockpit fuselage cowling flanks outside the tub sills (Y = -0.75 .. +1.05)
        _add_bevel_box(
            bm, center=(side * 0.67, 0.14, -0.36), size=(0.12, 1.88, 0.46),
            rot_euler=(0.0, math.radians(-side * 8.0), 0.0), bevel_w=0.016, bevel_segs=1,
            mat_idx=0, uv_rect=(0.04, 0.50, 0.0, 1.0),
        )
        # Crimson Republic fuselage flank accent stripe
        _add_bevel_box(
            bm, center=(side * 0.72, 0.36, -0.26), size=(0.03, 1.38, 0.09),
            rot_euler=(0.0, math.radians(-side * 8.0), 0.0), bevel_w=0.006, bevel_segs=1,
            mat_idx=0, uv_rect=(0.56, 0.80, 0.0, 1.0),
        )

    # --- 2. TWIN ICONIC ARC-170 JET-TURBINE ENGINE INTAKE COWLINGS (Outside +-20 deg H!) ---
    for side in (-1.0, 1.0):
        eng_x = side * 0.98
        eng_z = -0.33
        # Outer cylindrical Republic off-white turbine nacelle barrel (Y = -0.85 .. +1.72)
        _add_cylinder(
            bm, (eng_x, -0.85, eng_z), (eng_x, 1.62, eng_z),
            0.275, 0.255, segs=32, cap=True, bevel_caps=0.016,
            mat_idx=0, uv_rect=(0.04, 0.50, 0.0, 1.0), uv_scale=1.2,
        )
        # Crimson Republic nacelle racing band
        _add_cylinder(
            bm, (eng_x, 0.95, eng_z), (eng_x, 1.38, eng_z),
            0.268, 0.263, segs=32, cap=False, bevel_caps=0.0,
            mat_idx=0, uv_rect=(0.56, 0.80, 0.0, 1.0), uv_scale=1.2,
        )
        # Thick beveled dark-gunmetal forward jet intake lip ring facing +Y FORWARD!
        # right=(-1,0,0), up=(0,0,1) -> normal = (-1,0,0) x (0,0,1) = (0, +1, 0) (+Y forward!)
        _add_beveled_ring_housing(
            bm, Vector((eng_x, 1.66, eng_z)),
            Vector((-1.0, 0.0, 0.0)), Vector((0.0, 0.0, 1.0)),
            r_in=0.202, r_out=0.264, depth_rear=0.24, lip_fwd=0.09,
            segs=32, mat_idx=0, uv_rect=(0.86, 0.98, 0.0, 1.0),
        )
        # Central turbine intake spinner cone & radial stator blades inside hollow jet mouth
        _add_cylinder(
            bm, (eng_x, 1.48, eng_z), (eng_x, 1.76, eng_z),
            0.088, 0.016, segs=24, cap=True, bevel_caps=0.008,
            mat_idx=0, uv_rect=(0.86, 0.98, 0.0, 1.0),
        )
        for bi in range(8):
            ang_b = bi * (2.0 * math.pi / 8.0)
            bx = eng_x + math.cos(ang_b) * 0.135
            bz = eng_z + math.sin(ang_b) * 0.135
            _add_bevel_box(
                bm, center=(bx, 1.60, bz), size=(0.12, 0.045, 0.016),
                rot_euler=(math.radians(26.0), ang_b, 0.0), bevel_w=0.002, bevel_segs=1,
                mat_idx=0, uv_rect=(0.86, 0.98, 0.0, 1.0),
            )
        # Structural bridge fairing linking engine nacelle cleanly into cockpit flank
        _add_bevel_box(
            bm, center=(side * 0.78, 0.35, -0.34), size=(0.30, 1.65, 0.24),
            bevel_w=0.016, bevel_segs=1, mat_idx=0, uv_rect=(0.04, 0.50, 0.0, 1.0),
        )

        # --- 3. SWEPT HEAVY ARC-170 S-FOIL WING ROOTS & WINGTIP BLASTER CANNON COWLINGS ---
        # Primary tapered wing blade (X = +-1.18 .. +-3.35, angled cleanly for Episode III ARC-170 planform!)
        wing_st = [
            # (x_abs, y_lead, y_trail, z_mid, half_thick)
            (1.18, 1.25, -0.78, -0.32, 0.085),
            (1.95, 1.15, -0.62, -0.30, 0.068),
            (2.75, 1.04, -0.42, -0.28, 0.054),
            (3.45, 0.92, -0.20, -0.26, 0.042),
        ]
        w_rings = []
        for (xa, yl, yt, zm, ht) in wing_st:
            x = side * xa
            # Airfoil-like chamfered 6-point Republic wing cross-section
            pts_w = [
                (yl, zm),
                (yl - 0.16, zm + ht),
                (yt + 0.18, zm + ht * 0.85),
                (yt, zm + ht * 0.20),
                (yt, zm - ht * 0.20),
                (yt + 0.18, zm - ht * 0.85),
                (yl - 0.16, zm - ht),
            ]
            w_rings.append([bm.verts.new(Vector((x, py, pz))) for (py, pz) in pts_w])
        n_w = len(w_rings[0])
        for si in range(len(w_rings) - 1):
            rA, rB = w_rings[si], w_rings[si + 1]
            for j in range(n_w):
                nj = (j + 1) % n_w
                if side > 0:
                    f = bm.faces.new((rA[j], rA[nj], rB[nj], rB[j]))
                else:
                    f = bm.faces.new((rA[nj], rA[j], rB[j], rB[nj]))
                f.material_index = 0
                # Iconic Republic crimson outer wing stripe on mid-outer section (si == 1)!
                u0, u1 = (0.56, 0.80) if si == 1 else (0.04, 0.50)
                _apply_box_uv(bm, scale=0.8, u_min=u0, u_max=u1, faces=[f])
        f_wtip = bm.faces.new(w_rings[-1] if side > 0 else list(reversed(w_rings[-1])))
        f_wtip.material_index = 0
        _apply_box_uv(bm, scale=1.5, u_min=0.86, u_max=0.98, faces=[f_wtip])

        # Iconic ARC-170 Tapered Trapezoidal Upper & Lower S-Foil Auxiliary Stabilizer Blades (slightly deployed!)
        for sz_foil in (-1.0, 1.0):
            sf_st = [
                (1.24, 0.42, -0.74, -0.32 + sz_foil * 0.095, 0.020),
                (2.55, 0.24, -0.44, -0.29 + sz_foil * 0.245, 0.015),
            ]
            sf_rings = []
            for (xa, yl, yt, zm, ht) in sf_st:
                x = side * xa
                pts_sf = [
                    (yl, zm), (yl - 0.08, zm + ht), (yt + 0.08, zm + ht * 0.8),
                    (yt, zm), (yt + 0.08, zm - ht * 0.8), (yl - 0.08, zm - ht),
                ]
                sf_rings.append([bm.verts.new(Vector((x, py, pz))) for (py, pz) in pts_sf])
            rA, rB = sf_rings[0], sf_rings[1]
            sf_faces = []
            for j in range(6):
                nj = (j + 1) % 6
                if side > 0:
                    f = bm.faces.new((rA[j], rA[nj], rB[nj], rB[j]))
                else:
                    f = bm.faces.new((rA[nj], rA[j], rB[j], rB[nj]))
                f.material_index = 0
                sf_faces.append(f)
            f_sft = bm.faces.new(rB if side > 0 else list(reversed(rB)))
            f_sfr = bm.faces.new(list(reversed(rA)) if side > 0 else rA)
            for ff in (f_sft, f_sfr):
                ff.material_index = 0
                sf_faces.append(ff)
            _apply_box_uv(bm, scale=0.9, u_min=0.04, u_max=0.50, faces=sf_faces)

        # Heavy Wingtip Twin-Stage Medium Laser Cannon Pod & Long Barrel (visible far outer-lower POV!)
        c_x = side * 3.48
        c_z = -0.25
        _add_cylinder(
            bm, (c_x, -0.22, c_z), (c_x, 1.25, c_z),
            0.095, 0.082, segs=24, bevel_caps=0.010,
            mat_idx=0, uv_rect=(0.04, 0.50, 0.0, 1.0),
        )
        # Dark gunmetal heavy cooling jacket & long forward cannon barrel (extending to Y = +2.95)
        _add_cylinder(
            bm, (c_x, 1.20, c_z), (c_x, 2.25, c_z),
            0.056, 0.044, segs=24, bevel_caps=0.006,
            mat_idx=0, uv_rect=(0.86, 0.98, 0.0, 1.0),
        )
        _add_cylinder(
            bm, (c_x, 2.20, c_z), (c_x, 2.95, c_z),
            0.034, 0.028, segs=24, bevel_caps=0.005,
            mat_idx=0, uv_rect=(0.86, 0.98, 0.0, 1.0),
        )
        # Flared muzzle flash suppressor tip
        _add_cylinder(
            bm, (c_x, 2.88, c_z), (c_x, 3.06, c_z),
            0.044, 0.036, segs=24, bevel_caps=0.005,
            mat_idx=0, uv_rect=(0.86, 0.98, 0.0, 1.0),
        )

    return _new_obj("Arc170_Exterior_Hull", bm, [mats["hull"]], smooth=True, auto_box_uv=False)


# ==============================================================================
# 10. SINGLE UNIFIED DIEGETIC HUD SCREEN MESH (Arc170_Console_HUD / Arc170_cockpit-HUD)
# ==============================================================================

def _add_hud_quad(bm, uv_layer, center, right, up, w, h, px0, py0, px1, py1):
    # Maps exact Godot 512x512 pixel rect (px0..px1, py0..py1) upright & non-mirrored!
    # u = px / 512.0, v = 1.0 - py / 512.0 (smaller py = top = larger v!)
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
    uvs = [(u0, v_bot), (u1, v_bot), (u1, v_top), (u0, v_top)]
    for lp, uv in zip(f.loops, uvs):
        lp[uv_layer].uv = uv
    return f


def _add_hud_disc(bm, uv_layer, center, right, up, radius, px0, py0, px1, py1, segs=36):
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
            segs = 36 if "GAUGE" in key else 32
            _add_hud_disc(bm, uv_layer, center, right, up, rad, px0, py0, px1, py1, segs=segs)
        else:
            raise ValueError(f"Unknown HUD frame kind: {kind}")

    mesh = bpy.data.meshes.new("Arc170_Console_HUD")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mats["hud"])
    mesh.polygons.foreach_set("use_smooth", [False] * len(mesh.polygons))
    obj = bpy.data.objects.new("Arc170_Console_HUD", mesh)
    bpy.context.collection.objects.link(obj)
    return obj


# ==============================================================================
# 11. AUTOMATED SIGHTLINE & CONTRACT VERIFICATION AUDIT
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
        print(f"  Mesh {obj.name:24s}: {tris:6d} tris | mats={[m.name for m in obj.data.materials]}")

    assert glass_meshes == ["Arc170_Canopy_Glass"], f"Glass mesh contract failed: {glass_meshes}"
    assert glass_mats == {"Arc170_Canopy_Glass"}, f"Glass mat contract failed: {glass_mats}"
    assert hud_meshes == ["Arc170_Console_HUD"], f"HUD mesh contract failed: {hud_meshes}"
    assert hud_mats == {"Arc170_cockpit-HUD"}, f"HUD mat contract failed: {hud_mats}"

    # Verify HUD UVs & pilot-facing normals (normal.y < 0)
    hud_uv = hud_obj.data.uv_layers.active.data
    u_vals = [d.uv.x for d in hud_uv]
    v_vals = [d.uv.y for d in hud_uv]
    neg_y_faces = sum(1 for p in hud_obj.data.polygons if p.normal.y < 0.0)
    assert neg_y_faces == len(hud_obj.data.polygons), (
        f"HUD faces not all facing pilot! {neg_y_faces}/{len(hud_obj.data.polygons)}"
    )

    # Verify UNOBSTRUCTED COMBAT WINDOW: +-14 deg H x [-5.0..+24.0 deg] V around EYE_POS!
    # Also report max vertical angle inside +-14 deg H (confirming < -5.8 deg for hood & forward nose!)
    violations = []
    max_center_v_below = -90.0
    for obj in export_objs:
        if obj.name == "Arc170_Canopy_Glass":
            continue
        mesh = obj.data
        mw = obj.matrix_world
        pts_to_check = [mw @ v.co for v in mesh.vertices]
        for tri in mesh.loop_triangles:
            v0 = mw @ mesh.vertices[tri.vertices[0]].co
            v1 = mw @ mesh.vertices[tri.vertices[1]].co
            v2 = mw @ mesh.vertices[tri.vertices[2]].co
            pts_to_check.append((v0 + v1 + v2) / 3.0)
        for p in pts_to_check:
            d = p - EYE_POS
            if d.y <= 0.05:
                continue
            ang_h = math.degrees(math.atan2(d.x, d.y))
            ang_v = math.degrees(math.atan2(d.z, d.y))
            if abs(ang_h) <= 14.0 and -5.0 <= ang_v <= 24.0:
                violations.append((obj.name, p, ang_h, ang_v))
            if abs(ang_h) <= 14.0 and ang_v < 0.0:
                max_center_v_below = max(max_center_v_below, ang_v)

    assert 18000 <= tot_tris <= 32000, f"Triangle count {tot_tris} outside target [18000..32000]!"
    assert max_center_v_below <= -5.80, f"Center nose/hood above -5.8 deg: {max_center_v_below:.2f} deg"
    print(f"[AUDIT] Total Triangles: {tot_tris} (target 18k-32k: PASS)")
    print(f"[AUDIT] Max opaque elevation inside +-14 deg H (below horizon): {max_center_v_below:+.2f} deg (target <= -5.8 deg: PASS)")
    print(f"[AUDIT] BBox Blender (X,Y,Z): min=({bb_min.x:.3f}, {bb_min.y:.3f}, {bb_min.z:.3f}) "
          f"max=({bb_max.x:.3f}, {bb_max.y:.3f}, {bb_max.z:.3f})")
    print(f"[AUDIT] HUD UVs: u=[{min(u_vals):.4f}..{max(u_vals):.4f}], v=[{min(v_vals):.4f}..{max(v_vals):.4f}], "
          f"faces_toward_pilot={neg_y_faces}/{len(hud_obj.data.polygons)}")
    print(f"[AUDIT] Clear Combat Window (+-14H x [-5..+24]V) opaque violations: {len(violations)}")
    if violations:
        for nm, p, ah, av in violations[:12]:
            print(f"   VIOLATION in {nm}: pos=({p.x:.3f},{p.y:.3f},{p.z:.3f}) H={ah:+.2f} deg, V={av:+.2f} deg")
        raise AssertionError(f"Opaque mesh intrudes into clear combat window ({len(violations)} samples)!")
    return tot_tris


def _verify_glb_materials_opaque_hud(glb_path):
    # Parse GLB JSON chunk to verify Arc170_cockpit-HUD is strictly OPAQUE & naming contract holds!
    with open(glb_path, "rb") as f:
        magic, ver, length = struct.unpack("<4sII", f.read(12))
        assert magic == b"glTF"
        chunk_len, chunk_type = struct.unpack("<I4s", f.read(8))
        assert chunk_type == b"JSON"
        gltf = json.loads(f.read(chunk_len).decode("utf-8"))
    for m in gltf.get("materials", []):
        if m.get("name") == "Arc170_cockpit-HUD":
            am = m.get("alphaMode", "OPAQUE")
            assert am == "OPAQUE", f"Arc170_cockpit-HUD must be OPAQUE, got {am}!"
            print(f"[AUDIT] GLB Verified: Arc170_cockpit-HUD alphaMode={am}")
        if m.get("name") == "Arc170_Canopy_Glass":
            am = m.get("alphaMode", "OPAQUE")
            print(f"[AUDIT] GLB Verified: Arc170_Canopy_Glass alphaMode={am}")


# ==============================================================================
# 12. STUDIO 6-PANEL VERIFICATION RENDER & CONTACT SHEET (2400x900)
# ==============================================================================

def _setup_lighting_and_sky():
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Punchy"
    scene.view_settings.exposure = 0.25

    # Episode III High-Orbit Coruscant / Space-Horizon backdrop:
    # Dark deep space zenith transitioning to glowing atmospheric planet-limb horizon
    # so dark gunmetal canopy struts, cyan consoles, AND Republic white/crimson nose all pop vividly!
    world = bpy.data.worlds.new("Arc170_Studio_World")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    w_out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.20

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.04, 0.06, 0.11, 1.0)
    e1 = ramp.color_ramp.elements.new(0.45)
    e1.color = (0.18, 0.34, 0.56, 1.0)  # glowing planetary horizon rim
    e2 = ramp.color_ramp.elements.new(0.56)
    e2.color = (0.30, 0.50, 0.72, 1.0)  # bright atmospheric limb right along cockpit horizon
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = (0.04, 0.08, 0.16, 1.0)  # deep orbital zenith

    nt.links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], w_out.inputs["Surface"])

    # Strong directional starlight key sun from upper-front-right (sculpts nose, intakes, bevels!)
    sun_d = bpy.data.lights.new("KeySun", type="SUN")
    sun_d.energy = 4.6
    sun_d.color = (1.0, 0.96, 0.90)
    sun_d.angle = math.radians(2.2)
    sun_o = bpy.data.objects.new("KeySun", sun_d)
    sun_o.rotation_euler = (math.radians(52.0), math.radians(-16.0), math.radians(-38.0))
    bpy.context.collection.objects.link(sun_o)

    # Cool blue-cyan sky fill from upper-left to model dark gunmetal struts & composite bezels
    fill_d = bpy.data.lights.new("OrbitalFill", type="AREA")
    fill_d.energy = 42.0
    fill_d.color = (0.72, 0.88, 1.0)
    fill_d.size = 2.8
    fill_o = bpy.data.objects.new("OrbitalFill", fill_d)
    fill_o.location = (-1.8, 0.9, 1.7)
    fill_o.rotation_euler = (math.radians(54.0), 0.0, math.radians(-56.0))
    bpy.context.collection.objects.link(fill_o)

    # Subtle cool-cyan cockpit instrument bounce light (matches Battlefront II cyan console glow!)
    in_d = bpy.data.lights.new("ConsoleCyanGlow", type="POINT")
    in_d.energy = 11.0
    in_d.color = (0.58, 0.88, 1.0)
    in_d.shadow_soft_size = 0.24
    in_o = bpy.data.objects.new("ConsoleCyanGlow", in_d)
    in_o.location = (0.0, 0.44, -0.05)
    bpy.context.collection.objects.link(in_o)

    # Gentle rear warm rim fill for tub/seat/throttle clarity in cutaway views
    rim_d = bpy.data.lights.new("CockpitRimFill", type="POINT")
    rim_d.energy = 10.0
    rim_d.color = (0.94, 0.96, 1.0)
    rim_d.shadow_soft_size = 0.30
    rim_o = bpy.data.objects.new("CockpitRimFill", rim_d)
    rim_o.location = (0.35, -0.18, 0.28)
    bpy.context.collection.objects.link(rim_o)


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

    glass_obj = bpy.data.objects.get("Arc170_Canopy_Glass")

    panel_w, panel_h = 800, 450  # 3x2 -> 2400x900 studio verification sheet!
    scene.render.resolution_x = panel_w
    scene.render.resolution_y = panel_h
    scene.render.resolution_percentage = 100

    views = [
        # 1. Exact Godot Flatscreen 66 deg FOV 16:9 Pilot POV!
        ("1. PILOT POV (66 deg FOV, 16:9 + Combat Window & 18/28 deg Markers)",
         (0.0, 0.095, 0.012), (0.0, 5.095, 0.012), 66.0, True, True),
        # 2. Close-Up: Center Multi-Tiered Stack + Top Arched Hood + Dials + Blue Grid + Lower Grid
        ("2. HERO CLOSE-UP: 3-Panel Cyan Console, Arched Scope & Center Stack",
         (0.0, 0.24, -0.02), (0.0, 0.84, -0.21), 54.0, True, False),
        # 3. Macro Craftsmanship Close-Up: Left Wide Monitor, Gooseneck Stalk, Braided Loop & Pop-Up Gauge
        ("3. MACRO DETAIL: Left Wide Monitor, Gooseneck Stalk, Cable Loop & Gauge",
         (-0.08, 0.22, -0.03), (-0.36, 0.77, -0.11), 46.0, True, False),
        # 4. 3/4 Exterior/Cutaway Overview (Republic Nose, Crimson Stripes, Intakes & S-Foils!)
        ("4. 3/4 OVERVIEW: ARC-170 Republic Nose, Intakes, S-Foils & Cockpit",
         (-3.65, 4.45, 1.55), (0.0, 1.25, -0.22), 42.0, False, False),
        # 5. Side Elevation Cutaway (Watertight Tub, Seat, Controls & Sloped Nose Sightline)
        ("5. SIDE ELEVATION: Watertight Tub (Y=-0.72), Seat, Dash & Nose Profile",
         (-4.35, 1.40, 0.12), (0.0, 1.40, -0.22), 38.0, False, False),
        # 6. Top-Down Plan View (Symmetry, Wide 3-Panel Console, Intakes & Swept Wings)
        ("6. TOP-DOWN PLAN: Bilateral Symmetry, Tub & ARC-170 Wing Planform",
         (0.0, 1.15, 6.20), (0.0, 1.16, -0.25), 48.0, False, False),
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
            dr.rectangle([x_l, y_t, x_r, y_b], outline=(70, 255, 140), width=2)
            dr.text((x_l + 6, y_t + 4), "CLEAR WINDOW (+-14H, -5..+24V)", fill=(120, 255, 165), font=font_sm)

            # Subtle +-18 deg (gauge clearance) and +-28 deg (strut clearance) edge tick markers
            for deg_m, col_m, lbl_m in [(18.0, (90, 220, 255), "18"), (28.0, (255, 180, 80), "28")]:
                dx_m = fy * math.tan(math.radians(deg_m))
                for sgn in (-1.0, 1.0):
                    xm = cx + sgn * dx_m
                    dr.line([(xm, 32), (xm, 46)], fill=col_m, width=2)
                    dr.text((xm - 7, 48), lbl_m, fill=col_m, font=font_sm)

            # Center aiming crosshair reticle at (0, 0)
            dr.ellipse([cx - 11, cy - 11, cx + 11, cy + 11], outline=(255, 200, 68), width=2)
            dr.line([(cx - 21, cy), (cx - 6, cy)], fill=(255, 200, 68), width=2)
            dr.line([(cx + 6, cy), (cx + 21, cy)], fill=(255, 200, 68), width=2)
            dr.line([(cx, cy - 21), (cx, cy - 6)], fill=(255, 200, 68), width=2)
            dr.line([(cx, cy + 6), (cx, cy + 21)], fill=(255, 200, 68), width=2)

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
# 13. MAIN BUILD, AUDIT & PACKED GLB EXPORT
# ==============================================================================

def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)

    print("[ARC-170 v0.23.5] Synthesizing 2K/1K PBR textures & materials...")
    mats = _build_all_materials()

    print("[ARC-170 v0.23.5] Sculpting film-reference ARC-170 Republic Starfighter cockpit...")
    frame_obj = _build_cockpit_frame(mats)
    console_obj, hud_frames = _build_console_and_gauges(mats)
    controls_obj = _build_flight_controls(mats)
    tub_obj = _build_cockpit_tub(mats)
    hull_obj = _build_exterior_hull(mats)
    glass_obj = _build_canopy_glass(mats)
    hud_obj = _build_hud_mesh(mats, hud_frames)

    export_objs = [
        frame_obj, console_obj, controls_obj, tub_obj,
        hull_obj, glass_obj, hud_obj,
    ]

    _audit_cockpit(export_objs, hud_obj)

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
        export_image_quality=90,
    )
    _verify_glb_materials_opaque_hud(OUT_GLB)
    glb_bytes = os.path.getsize(OUT_GLB)
    glb_mb = glb_bytes / (1024.0 * 1024.0)
    print(f"[EXPORT] Done! File size: {glb_mb:.2f} MB ({glb_bytes} bytes)")

    print("[HUD_RECTS] Exact 512x512 pixel rect dictionary:")
    for k, v in HUD_RECTS.items():
        print(f"  {k:16s}: {v}")

    _render_studio_contact_sheet()


if __name__ == "__main__":
    main()
