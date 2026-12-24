# ==============================================================================
# Omega Squadrons v0.24.3 - Film-Reference AAA T-47 Snowspeeder Tandem Cockpit
# DICE Star Wars Battlefront Hoth Front POV + Rear Harpoon Gunner Station
#
# Built for Blender 5.3.1 -> Packed GLB for Godot 4 (cockpits/snowspeeder.glb)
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

OUT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\cockpits\snowspeeder.glb"
OUT_STUDIO = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0243_snowspeeder_cockpit_studio.png"
)

TEX_DIR = os.path.join(tempfile.gettempdir(), "snowspeeder_cockpit_v0243_tex")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(os.path.dirname(OUT_STUDIO), exist_ok=True)

# Exact Godot flatscreen eye camera position in Blender coordinates (+X Right, +Y Fwd, +Z Up)
EYE_POS = Vector((0.0, 0.095, 0.012))
# Rear Harpoon Gunner camera looking backward (-Y) toward rear station
REAR_EYE_POS = Vector((0.0, -0.45, 0.04))

# Exact 512x512 pixel rects (x0, y0, x1, y1) for Snowspeeder_cockpit-HUD (upright, non-mirrored)
HUD_RECTS = {
    "LEFT_RADAR":       (8, 8, 224, 176),     # 216x168 quad: Front-left angled crimson grid tactical radar
    "CENTER_BARS_TOP":  (236, 8, 504, 86),    # 268x78  quad: Front-center upper raised crimson segmented bars
    "CENTER_SCOPE":     (236, 98, 412, 274),  # 176x176 disc: Front-center lower recessed crimson circular scope
    "RIGHT_SYSTEMS":    (8, 188, 224, 344),   # 216x156 quad: Front-right recessed crimson wireframe telemetry
    "CENTER_SUB_STRIP": (422, 98, 504, 274),  # 82x176  quad: Front-center right vertical crimson status strip
    "REAR_HARPOON_CRT": (8, 356, 256, 504),   # 248x148 quad: Rear gunner AT-AT glowing red/blue harpoon monitor
    "REAR_BLUE_POD":    (268, 356, 376, 504), # 108x148 quad: Rear gunner lower electric-blue tow-cable pod
    "REAR_SILL_GAUGE":  (388, 356, 504, 504), # 116x148 quad: Rear gunner right-sill bright red bar-gauge
}


# ==============================================================================
# 1. PROCEDURAL 2K / 1K / 512 PBR TEXTURE SYNTHESIS (Hoth Cold-Weather Wear)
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


def _gen_frame_slate_1k():
    # Heavy weathered dark slate-grey faceted canopy struts, louvers, visor & right grab-bar
    # Heavy Hoth cold-weather frost scuffs, chipped metallic bevels, panel seams & rivets!
    S = 1024
    n1 = _fbm_noise(S, S, 5, seed=101)
    n2 = _fbm_noise(S, S, 4, seed=102)
    rng = np.random.default_rng(103)
    scratch = np.asarray(
        Image.fromarray(np.clip(rng.normal(128, 42, (S, 64)), 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    panel_im = Image.new("L", (S, S), 186)
    draw = ImageDraw.Draw(panel_im)
    edge_im = Image.new("L", (S, S), 0)
    edraw = ImageDraw.Draw(edge_im)
    rivet_im = Image.new("L", (S, S), 128)
    rdraw = ImageDraw.Draw(rivet_im)

    step = 256
    for x in range(0, S, step):
        draw.line([(x, 0), (x, S)], fill=40, width=4)
        edraw.line([(x + 4, 0), (x + 4, S)], fill=195, width=4)
        edraw.line([(x - 4, 0), (x - 4, S)], fill=160, width=3)
    for y in range(0, S, step):
        draw.line([(0, y), (S, y)], fill=40, width=4)
        edraw.line([(0, y + 4), (S, y + 4)], fill=185, width=4)
    for gy in range(0, S, step):
        for gx in range(0, S, step):
            for k in range(28, step - 16, 48):
                for (rx, ry) in [(gx + k, gy + 14), (gx + 14, gy + k)]:
                    if 0 <= rx < S and 0 <= ry < S:
                        rdraw.ellipse([rx - 4, ry - 4, rx + 4, ry + 4], fill=44)
                        rdraw.ellipse([rx - 2, ry - 2, rx + 2, ry + 2], fill=216)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.5)), dtype=np.float32) / 255.0
    rivet = np.asarray(rivet_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0

    wear = np.clip(edge * (0.35 + 1.35 * np.clip(n2 - 0.36, 0.0, 1.0)), 0.0, 1.0)
    frost = np.clip((n2 - 0.68) * 2.4, 0.0, 1.0) * 0.45
    grime = np.clip((n1 - 0.44) * 1.65, 0.0, 1.0)

    # Cool dark industrial Hoth slate-blue-gunmetal (matches Ref 7 A-pillars & Ref 8 rear pillars!)
    base_r = 46.0 + n1 * 18.0 + scratch * 12.0 - grime * 14.0 + wear * 72.0 + frost * 64.0
    base_g = 52.0 + n1 * 20.0 + scratch * 13.0 - grime * 15.0 + wear * 76.0 + frost * 72.0
    base_b = 62.0 + n1 * 22.0 + scratch * 14.0 - grime * 14.0 + wear * 82.0 + frost * 84.0

    seam_dark = np.clip((0.70 - panel) * 2.3, 0.0, 1.0)
    ao = np.clip(0.58 + panel * 0.42 - grime * 0.14, 0.28, 1.0)
    ao_bake = 0.78 + 0.22 * ao
    base_r = (base_r * (1.0 - seam_dark * 0.56) + seam_dark * 14.0) * ao_bake
    base_g = (base_g * (1.0 - seam_dark * 0.56) + seam_dark * 16.0) * ao_bake
    base_b = (base_b * (1.0 - seam_dark * 0.54) + seam_dark * 20.0) * ao_bake

    albedo = np.stack([
        np.clip(base_r, 12, 210),
        np.clip(base_g, 14, 216),
        np.clip(base_b, 18, 226),
    ], axis=-1).astype(np.uint8)

    height = panel * 0.54 + (rivet - 0.5) * 0.42 + scratch * 0.08 + n2 * 0.12
    h_512 = np.asarray(
        Image.fromarray(np.clip(height * 255.0, 0, 255).astype(np.uint8)).resize((512, 512), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    normal = _height_to_normal(h_512, strength=2.6)

    rough = np.clip(0.44 + grime * 0.22 + frost * 0.25 - wear * 0.20, 0.22, 0.86)
    metal = np.clip(0.68 - grime * 0.24 - frost * 0.35 + wear * 0.22, 0.18, 0.94)
    orm = np.stack([
        (ao * 255.0).astype(np.uint8),
        (rough * 255.0).astype(np.uint8),
        (metal * 255.0).astype(np.uint8),
    ], axis=-1)
    orm_512 = np.asarray(Image.fromarray(orm).resize((512, 512), Image.BILINEAR))

    return {
        "albedo": _save_tex(albedo, "snowspeeder_frame_slate_albedo.jpg", quality=88),
        "normal": _save_tex(normal, "snowspeeder_frame_slate_normal.png", is_png=True),
        "orm": _save_tex(orm_512, "snowspeeder_frame_slate_orm.jpg", quality=86),
    }


def _gen_dash_steel_1k():
    # Rugged weathered industrial gunmetal & brushed silver-grey console housings,
    # sill rails, monitor bezels & rear switchboard backing!
    # UV v in [0.00..0.52]: Medium-dark weathered console gunmetal (Ref 7 front console & bolsters!)
    # UV v in [0.54..0.82]: Lighter weathered brushed silver-grey steel (Ref 5 sill rails & Ref 8 CRT bezel!)
    # UV v in [0.84..1.00]: Dark recessed vent louvers + crisp weathered stenciled instrument strips!
    S = 1024
    n1 = _fbm_noise(S, S, 5, seed=201)
    n2 = _fbm_noise(S, S, 4, seed=202)
    rng = np.random.default_rng(203)
    brush = np.asarray(
        Image.fromarray(np.clip(rng.normal(128, 36, (64, S)), 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    # Note: image row y=0 corresponds to Blender UV v=1.0; y=S corresponds to v=0.0!
    v_row = np.linspace(1.0, 0.0, S, dtype=np.float32)[:, None]
    m_dark = (v_row < 0.53).astype(np.float32)
    m_silver = ((v_row >= 0.53) & (v_row < 0.83)).astype(np.float32)
    m_louver = (v_row >= 0.83).astype(np.float32)

    grime = np.clip((n1 - 0.42) * 1.8, 0.0, 1.0)
    chip = np.clip((n2 - 0.64) * 3.0, 0.0, 1.0)

    # Medium-dark industrial steel (Ref 7 front dashboard steel!)
    dr = 74.0 + n1 * 22.0 + brush * 14.0 - grime * 22.0 + chip * 56.0
    dg = 79.0 + n1 * 23.0 + brush * 15.0 - grime * 23.0 + chip * 58.0
    db = 87.0 + n1 * 24.0 + brush * 16.0 - grime * 22.0 + chip * 62.0

    # Weathered brushed silver-grey aluminum (Ref 5 sill rails & Ref 8 rear CRT/switchboard!)
    sr = 148.0 + n1 * 24.0 + brush * 18.0 - grime * 38.0 + chip * 32.0
    sg = 152.0 + n1 * 24.0 + brush * 18.0 - grime * 38.0 + chip * 32.0
    sb = 158.0 + n1 * 25.0 + brush * 19.0 - grime * 36.0 + chip * 34.0

    # Dark anodized slotted vent / switch surround (Ref 8 switchboard wells)
    lr = 28.0 + n1 * 12.0 + chip * 36.0
    lg = 31.0 + n1 * 12.0 + chip * 38.0
    lb = 36.0 + n1 * 14.0 + chip * 40.0

    r = dr * m_dark + sr * m_silver + lr * m_louver
    g = dg * m_dark + sg * m_silver + lg * m_louver
    b = db * m_dark + sb * m_silver + lb * m_louver

    albedo = np.stack([
        np.clip(r, 12, 224),
        np.clip(g, 14, 226),
        np.clip(b, 16, 232),
    ], axis=-1).astype(np.uint8)

    alb_im = Image.fromarray(albedo)
    h_im = Image.new("L", (S, S), 148)
    ad = ImageDraw.Draw(alb_im)
    hd = ImageDraw.Draw(h_im)

    # Panel grooves & fasteners across steel zones
    for x in range(0, S, 128):
        ad.line([(x, 0), (x, S)], fill=(22, 25, 30), width=3)
        hd.line([(x, 0), (x, S)], fill=48, width=3)
    for y in range(180, S, 128):
        ad.line([(0, y), (S, y)], fill=(22, 25, 30), width=3)
        hd.line([(0, y), (S, y)], fill=48, width=3)
    for gy in range(200, S, 128):
        for gx in range(0, S, 128):
            for (rx, ry) in [(gx + 14, gy + 14), (gx + 114, gy + 14), (gx + 14, gy + 114), (gx + 114, gy + 114)]:
                if 0 <= rx < S and 0 <= ry < S:
                    ad.ellipse([rx - 4, ry - 4, rx + 4, ry + 4], fill=(42, 46, 52), outline=(145, 152, 160))
                    hd.ellipse([rx - 4, ry - 4, rx + 4, ry + 4], fill=68)

    # Top louver / ribbed dark strip (py = 0..172)
    for ly in range(12, 166, 16):
        ad.rectangle([8, ly, S - 8, ly + 8], fill=(16, 18, 22), outline=(66, 72, 80))
        hd.rectangle([8, ly, S - 8, ly + 8], fill=54)

    # Crisp crimson/white weathered technical stencil ticks along mid-dark zone
    for sx in range(24, S - 40, 128):
        ad.rectangle([sx, 510, sx + 42, 518], fill=(162, 42, 40))
        ad.rectangle([sx + 50, 510, sx + 74, 518], fill=(195, 198, 202))

    alb_arr = np.asarray(alb_im, dtype=np.uint8)
    h_arr = np.asarray(h_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    h_arr = h_arr * 0.65 + n2 * 0.25 + brush * 0.10
    h_512 = np.asarray(
        Image.fromarray(np.clip(h_arr * 255.0, 0, 255).astype(np.uint8)).resize((512, 512), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    normal = _height_to_normal(h_512, strength=2.4)

    ao = np.clip((0.72 + (h_arr - 0.5) * 0.45) * 255.0, 110, 255).astype(np.uint8)
    rough = np.clip((0.46 + grime * 0.22 - m_silver * 0.08 - chip * 0.16) * 255.0, 56, 224).astype(np.uint8)
    metal = np.clip((0.62 + m_silver * 0.18 - grime * 0.22 + chip * 0.20) * 255.0, 48, 240).astype(np.uint8)
    orm = np.stack([ao, rough, metal], axis=-1)
    orm_512 = np.asarray(Image.fromarray(orm).resize((512, 512), Image.BILINEAR))

    return {
        "albedo": _save_tex(alb_arr, "snowspeeder_dash_steel_albedo.jpg", quality=88),
        "normal": _save_tex(normal, "snowspeeder_dash_steel_normal.png", is_png=True),
        "orm": _save_tex(orm_512, "snowspeeder_dash_steel_orm.jpg", quality=86),
    }


def _gen_exterior_hull_2k():
    # 2048x2048 iconic weathered Rebel T-47 Snowspeeder exterior hull atlas (Ref 4 & Ref 7!):
    #   u in [0.00..0.54]: Weathered Rebel off-white / cold pale-grey hull armor plates + panel lines & carbon grime
    #   u in [0.56..0.78]: Iconic Rogue Squadron faded orange-grey / slate wing livery stripes & warning markings!
    #   u in [0.80..1.00]: Dark weathered gunmetal cannon barrels, ribbed collars, nose hatch & radiator fins!
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=301)
    n2 = _fbm_noise(S, S, 4, seed=302)
    rng = np.random.default_rng(303)
    streaks = np.asarray(
        Image.fromarray(np.clip(rng.normal(128, 40, (64, S)), 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    panel_im = Image.new("L", (S, S), 192)
    draw = ImageDraw.Draw(panel_im)
    rivet_im = Image.new("L", (S, S), 128)
    rdraw = ImageDraw.Draw(rivet_im)
    step = 256
    for x in range(0, S, step):
        draw.line([(x, 0), (x, S)], fill=44, width=5)
    for y in range(0, S, step):
        draw.line([(0, y), (S, y)], fill=44, width=5)
    for y in range(128, S, 512):
        draw.line([(0, y), (S, y)], fill=82, width=3)
    for gy in range(0, S, step):
        for gx in range(0, S, step):
            for k in range(32, step - 20, 56):
                for (rx, ry) in [(gx + k, gy + 18), (gx + 18, gy + k)]:
                    if 0 <= rx < S and 0 <= ry < S:
                        rdraw.ellipse([rx - 4, ry - 4, rx + 4, ry + 4], fill=54)
                        rdraw.ellipse([rx - 2, ry - 2, rx + 2, ry + 2], fill=210)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
    rivet = np.asarray(rivet_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    seam_dark = np.clip((0.72 - panel) * 2.4, 0.0, 1.0)
    grime = np.clip((n1 - 0.44) * 1.9 + np.abs(streaks) * 0.55, 0.0, 1.0)
    chip = np.clip((n2 - 0.65) * 3.2, 0.0, 1.0)

    u_col = np.linspace(0.0, 1.0, S, dtype=np.float32)[None, :]
    m_white = (u_col < 0.55).astype(np.float32)
    m_livery = ((u_col >= 0.55) & (u_col < 0.79)).astype(np.float32)
    m_dark = (u_col >= 0.79).astype(np.float32)

    # Cold Hoth Rebel off-white / light putty-grey hull armor (matches Ref 4 miniature!)
    wr = 188.0 + n1 * 22.0 - grime * 52.0 + streaks * 18.0
    wg = 188.0 + n1 * 21.0 - grime * 50.0 + streaks * 18.0
    wb = 186.0 + n1 * 20.0 - grime * 46.0 + streaks * 17.0

    # Weathered Rogue Squadron faded orange-ochre / gunmetal grey livery (with chipped primer!)
    lr = 162.0 + n1 * 18.0 - grime * 40.0 + chip * 32.0
    lg = 84.0 + n1 * 14.0 - grime * 26.0 + chip * 82.0
    lb = 56.0 + n1 * 12.0 - grime * 20.0 + chip * 96.0

    # Heavy weathered dark-gunmetal cannon barrels, ribbed collars & radiator fins
    dr = 62.0 + n1 * 18.0 - grime * 18.0 + chip * 54.0
    dg = 66.0 + n1 * 19.0 - grime * 18.0 + chip * 56.0
    db = 72.0 + n1 * 20.0 - grime * 18.0 + chip * 60.0

    r = wr * m_white + lr * m_livery + dr * m_dark
    g = wg * m_white + lg * m_livery + dg * m_dark
    b = wb * m_white + lb * m_livery + db * m_dark

    ao = np.clip(0.58 + panel * 0.42 - grime * 0.14, 0.28, 1.0)
    ao_bake = 0.78 + 0.22 * ao
    r = (r * (1.0 - seam_dark * 0.54) + seam_dark * 18.0) * ao_bake
    g = (g * (1.0 - seam_dark * 0.54) + seam_dark * 18.0) * ao_bake
    b = (b * (1.0 - seam_dark * 0.52) + seam_dark * 20.0) * ao_bake

    albedo = np.stack([
        np.clip(r, 14, 232),
        np.clip(g, 14, 232),
        np.clip(b, 16, 232),
    ], axis=-1).astype(np.uint8)

    height = panel * 0.56 + (rivet - 0.5) * 0.40 + n2 * 0.12 - chip * 0.08
    h_1k = np.asarray(
        Image.fromarray(np.clip(height * 255.0, 0, 255).astype(np.uint8)).resize((1024, 1024), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    normal = _height_to_normal(h_1k, strength=2.4)

    rough = np.clip(0.50 + grime * 0.26 - chip * 0.16 - m_dark * 0.04, 0.26, 0.88)
    metal = np.clip(0.24 + m_dark * 0.52 + chip * 0.36 - grime * 0.12, 0.10, 0.90)
    orm = np.stack([
        (ao * 255.0).astype(np.uint8),
        (rough * 255.0).astype(np.uint8),
        (metal * 255.0).astype(np.uint8),
    ], axis=-1)
    orm_512 = np.asarray(Image.fromarray(orm).resize((512, 512), Image.BILINEAR))

    return {
        "albedo": _save_tex(albedo, "snowspeeder_hull_albedo.jpg", quality=88),
        "normal": _save_tex(normal, "snowspeeder_hull_normal.png", is_png=True),
        "orm": _save_tex(orm_512, "snowspeeder_hull_orm.jpg", quality=86),
    }


def _gen_seat_fabric_512():
    # 512x512 multi-zone Rebel flight seat & harness atlas (matches Ref 5 hero close-up!):
    #   u in [0.00..0.46]: Weathered ribbed slate-grey Rebel padded seat cushion & backrest
    #   u in [0.48..0.74]: Weathered pale metallic blue-grey boxy headrest shell (Ref 5!)
    #   u in [0.76..1.00]: Heavy woven nylon Y-harness shoulder straps + black textured grip rubber (v<0.5 vs v>=0.5)
    S = 512
    n1 = _fbm_noise(S, S, 4, seed=401)
    rng = np.random.default_rng(402)
    grain = rng.normal(0.0, 1.0, (S, S)).astype(np.float32) * 0.055
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    rib = np.abs(np.sin(yy * math.pi * 10.0)) ** 0.42
    weave = 0.5 + 0.25 * np.sin((xx * 64.0 + yy * 64.0) * math.pi) + 0.25 * np.sin((xx * 64.0 - yy * 64.0) * math.pi)

    u_col = xx
    v_row = 1.0 - yy
    m_seat = (u_col < 0.47).astype(np.float32)
    m_head = ((u_col >= 0.47) & (u_col < 0.75)).astype(np.float32)
    m_strap = ((u_col >= 0.75) & (v_row >= 0.45)).astype(np.float32)
    m_grip = ((u_col >= 0.75) & (v_row < 0.45)).astype(np.float32)

    grime = np.clip((n1 - 0.48) * 1.9, 0.0, 1.0)

    # Ribbed weathered slate-grey flight cushion (Ref 5!)
    sr = 78.0 + n1 * 18.0 + rib * 18.0 - grime * 24.0 + grain * 26.0
    sg = 86.0 + n1 * 18.0 + rib * 19.0 - grime * 24.0 + grain * 26.0
    sb = 92.0 + n1 * 19.0 + rib * 20.0 - grime * 22.0 + grain * 28.0

    # Weathered pale blue-grey headrest (Ref 5 iconic blue-grey box headrest!)
    hr = 114.0 + n1 * 20.0 - grime * 34.0 + grain * 24.0
    hg = 136.0 + n1 * 22.0 - grime * 36.0 + grain * 26.0
    hb = 148.0 + n1 * 22.0 - grime * 32.0 + grain * 28.0

    # Heavy woven grey-taupe nylon Y-harness webbing straps (Ref 5!)
    tr = 118.0 + weave * 28.0 + n1 * 16.0 - grime * 28.0
    tg = 116.0 + weave * 27.0 + n1 * 16.0 - grime * 28.0
    tb = 112.0 + weave * 26.0 + n1 * 16.0 - grime * 26.0

    # Knurled dark black-rubber yoke handles & stick grip (Ref 8 twin black harpoon grips!)
    gr = 24.0 + weave * 14.0 + n1 * 10.0 + grain * 20.0
    gg = 26.0 + weave * 14.0 + n1 * 10.0 + grain * 20.0
    gb = 30.0 + weave * 15.0 + n1 * 11.0 + grain * 22.0

    r = sr * m_seat + hr * m_head + tr * m_strap + gr * m_grip
    g = sg * m_seat + hg * m_head + tg * m_strap + gg * m_grip
    b = sb * m_seat + hb * m_head + tb * m_strap + gb * m_grip

    albedo = np.stack([
        np.clip(r, 12, 210),
        np.clip(g, 14, 214),
        np.clip(b, 16, 220),
    ], axis=-1).astype(np.uint8)

    h = (rib * 0.45) * m_seat + (0.52 + n1 * 0.25) * m_head + (weave * 0.55) * (m_strap + m_grip) + grain * 0.4
    normal = _height_to_normal(h, strength=2.6)

    ao = np.clip((0.64 + (rib * m_seat + weave * (m_strap + m_grip) + 0.5 * m_head) * 0.34) * 255.0, 96, 255).astype(np.uint8)
    rough = np.clip((0.82 * m_seat + 0.52 * m_head + 0.86 * m_strap + 0.68 * m_grip + n1 * 0.10) * 255.0, 90, 245).astype(np.uint8)
    metal = np.clip((0.06 * m_seat + 0.42 * m_head + 0.05 * m_strap + 0.14 * m_grip) * 255.0, 8, 160).astype(np.uint8)
    orm = np.stack([ao, rough, metal], axis=-1)

    return {
        "albedo": _save_tex(albedo, "snowspeeder_seat_albedo.jpg", quality=88),
        "normal": _save_tex(normal, "snowspeeder_seat_normal.png", is_png=True),
        "orm": _save_tex(orm, "snowspeeder_seat_orm.jpg", quality=86),
    }


def _gen_brass_valves_512():
    # 512x512 metallic trim atlas for the 3 brass-tipped hydraulic valves per sidewall (Ref 5!),
    # machined silver release latch on right A-pillar (Ref 7!), chrome toggle stems & center buckle!
    #   u in [0.00..0.42]: Polished anodized warm brass/gold hydraulic cartridge valve tips!
    #   u in [0.44..0.76]: Brushed machined chrome/silver-steel collars, latch & center belt buckle!
    #   u in [0.78..1.00]: Dark black-anodized turned valve sleeve & ribbed shock piston tubes!
    S = 512
    n1 = _fbm_noise(S, S, 4, seed=501)
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32) / float(S)
    turn_lines = 0.5 + 0.5 * np.sin(yy * 72.0 * math.pi)

    m_brass = (xx < 0.43).astype(np.float32)
    m_chrome = ((xx >= 0.43) & (xx < 0.77)).astype(np.float32)
    m_black = (xx >= 0.77).astype(np.float32)

    # Rich warm anodized brass/gold (Ref 5 distinctive brass valve tips!)
    br = 216.0 + n1 * 22.0 + turn_lines * 14.0
    bg = 162.0 + n1 * 18.0 + turn_lines * 10.0
    bb = 54.0 + n1 * 12.0 + turn_lines * 6.0

    # Brushed chrome/machined steel
    cr = 186.0 + n1 * 22.0 + turn_lines * 14.0
    cg = 190.0 + n1 * 22.0 + turn_lines * 14.0
    cb = 198.0 + n1 * 22.0 + turn_lines * 14.0

    # Dark anodized machined barrel
    kr = 32.0 + n1 * 12.0 + turn_lines * 8.0
    kg = 34.0 + n1 * 12.0 + turn_lines * 8.0
    kb = 39.0 + n1 * 13.0 + turn_lines * 9.0

    r = br * m_brass + cr * m_chrome + kr * m_black
    g = bg * m_brass + cg * m_chrome + kg * m_black
    b = bb * m_brass + cb * m_chrome + kb * m_black

    albedo = np.stack([
        np.clip(r, 12, 244),
        np.clip(g, 12, 240),
        np.clip(b, 14, 238),
    ], axis=-1).astype(np.uint8)

    h = 0.50 + turn_lines * 0.28 + n1 * 0.18
    normal = _height_to_normal(h, strength=1.8)
    ao = np.full((S, S), 232, dtype=np.uint8)
    rough = np.clip((0.22 * m_brass + 0.26 * m_chrome + 0.38 * m_black + n1 * 0.12) * 255.0, 38, 165).astype(np.uint8)
    metal = np.clip((0.94 * m_brass + 0.92 * m_chrome + 0.78 * m_black) * 255.0, 165, 250).astype(np.uint8)
    orm = np.stack([ao, rough, metal], axis=-1)

    return {
        "albedo": _save_tex(albedo, "snowspeeder_brass_albedo.jpg", quality=88),
        "normal": _save_tex(normal, "snowspeeder_brass_normal.png", is_png=True),
        "orm": _save_tex(orm, "snowspeeder_brass_orm.jpg", quality=86),
    }


def _gen_red_accents_1k():
    # 1024x1024 glossy crimson hardware accents + glowing LED / rear rocker switch atlas!
    # Note: py=0 is UV v=1.0; py=S is UV v=0.0!
    #   v in [0.00..0.44] (py = 574..1024): Glossy weathered crimson-red paint (twin emergency knobs & right A-pillar red clamps!)
    #   v in [0.46..0.72] (py = 286..552): Sill rail glowing red/amber/blue/white micro-LED strip atlas (Ref 5!)
    #   v in [0.74..1.00] (py = 0..266): Rear gunner illuminated red/amber/white rocker switches & vertical CRT LED column (Ref 8!)
    S = 1024
    n1 = _fbm_noise(S, S, 4, seed=601)
    n2 = _fbm_noise(S, S, 4, seed=602)
    chip = np.clip((n2 - 0.68) * 3.0, 0.0, 1.0)

    albedo = np.zeros((S, S, 3), dtype=np.uint8)
    emissive = np.zeros((S, S, 3), dtype=np.uint8)
    height = np.full((S, S), 0.55, dtype=np.float32)

    # Lower band (py = 560..1024 -> v = 0.00..0.45): deep weathered industrial crimson hardware paint (NON-emissive!)
    albedo[560:, :, 0] = np.clip(164.0 + n1[560:, :] * 26.0 - chip[560:, :] * 24.0, 60, 216).astype(np.uint8)
    albedo[560:, :, 1] = np.clip(26.0 + n1[560:, :] * 12.0 + chip[560:, :] * 76.0, 12, 148).astype(np.uint8)
    albedo[560:, :, 2] = np.clip(24.0 + n1[560:, :] * 12.0 + chip[560:, :] * 78.0, 12, 148).astype(np.uint8)
    height[560:, :] = 0.55 + n1[560:, :] * 0.14 - chip[560:, :] * 0.18

    alb_im = Image.fromarray(albedo)
    emi_im = Image.fromarray(emissive)
    h_im = Image.fromarray(np.clip(height * 255.0, 0, 255).astype(np.uint8))
    ad = ImageDraw.Draw(alb_im)
    ed = ImageDraw.Draw(emi_im)
    hd = ImageDraw.Draw(h_im)

    # Middle band (py = 280..556 -> v = 0.46..0.73): Ref 5 sill rail recessed LED strip panels!
    ad.rectangle([0, 280, S, 556], fill=(122, 126, 132))
    hd.rectangle([0, 280, S, 556], fill=148)
    sill_cols = [
        (255, 42, 34),    # crisp red LED
        (255, 168, 38),   # amber LED
        (255, 58, 42),    # bright crimson LED
        (248, 250, 255),  # crisp white LED
        (46, 172, 255),   # electric blue indicator
        (255, 192, 54),   # warm gold LED
    ]
    for row in range(3):
        ry0 = 304 + row * 84
        ad.rectangle([16, ry0 - 8, S - 16, ry0 + 54], fill=(42, 46, 52), outline=(168, 174, 182), width=3)
        hd.rectangle([16, ry0 - 8, S - 16, ry0 + 54], fill=92)
        for ci in range(18):
            cx = 44 + ci * 53
            cy = ry0 + 23
            if (ci + row) % 3 == 0:
                col = sill_cols[(ci + row * 2) % len(sill_cols)]
                ad.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], fill=col, outline=(28, 30, 34), width=2)
                ed.ellipse([cx - 10, cy - 10, cx + 10, cy + 10], fill=col)
                hd.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], fill=224)
            elif (ci + row) % 3 == 1:
                col = sill_cols[(ci * 2 + row) % len(sill_cols)]
                ad.rectangle([cx - 14, cy - 9, cx + 14, cy + 9], fill=col, outline=(22, 24, 28), width=2)
                ed.rectangle([cx - 12, cy - 7, cx + 12, cy + 7], fill=col)
                hd.rectangle([cx - 14, cy - 9, cx + 14, cy + 9], fill=210)
            else:
                ad.rectangle([cx - 12, cy - 8, cx + 12, cy + 8], fill=(66, 70, 76), outline=(112, 118, 126), width=2)
                hd.rectangle([cx - 12, cy - 8, cx + 12, cy + 8], fill=180)

    # Top band (py = 0..274 -> v = 0.73..1.00): Ref 8 rear gunner illuminated rockers & vertical red/white CRT LED strip!
    ad.rectangle([0, 0, S, 274], fill=(22, 26, 32))
    hd.rectangle([0, 0, S, 274], fill=104)
    # Left half (px = 0..512 -> u = 0.0..0.5): Illuminated red/amber/white rectangular rocker switches (Ref 8!)
    rocker_cols = [
        (255, 52, 38),
        (255, 148, 42),
        (246, 250, 255),
        (255, 38, 32),
        (56, 178, 255),
    ]
    for r in range(3):
        for c in range(6):
            x0 = 18 + c * 80
            y0 = 18 + r * 84
            x1 = x0 + 62
            y1 = y0 + 62
            ad.rectangle([x0 - 4, y0 - 4, x1 + 4, y1 + 4], fill=(12, 14, 18), outline=(92, 98, 108), width=2)
            hd.rectangle([x0, y0, x1, y1], fill=226)
            col = rocker_cols[(r * 3 + c) % len(rocker_cols)]
            ad.rectangle([x0 + 6, y0 + 6, x1 - 6, y1 - 6], fill=col)
            ed.rectangle([x0 + 8, y0 + 8, x1 - 8, y1 - 8], fill=col)

    # Right half (px = 524..1024 -> u = 0.51..1.0): Bright crimson/white/blue vertical status bar LEDs (Ref 8 CRT side strip!)
    ad.rectangle([524, 0, S, 274], fill=(16, 18, 22))
    for col_i in range(4):
        bx0 = 548 + col_i * 116
        for seg_i in range(6):
            by0 = 14 + seg_i * 42
            if col_i < 2:
                col = (255, 38, 34) if seg_i != 2 else (255, 245, 240)
            elif col_i == 2:
                col = (64, 188, 255) if seg_i % 2 == 0 else (238, 250, 255)
            else:
                col = (255, 168, 44) if seg_i < 4 else (255, 42, 36)
            ad.rectangle([bx0, by0, bx0 + 88, by0 + 30], fill=col, outline=(36, 40, 48), width=2)
            ed.rectangle([bx0 + 4, by0 + 4, bx0 + 84, by0 + 26], fill=col)
            hd.rectangle([bx0, by0, bx0 + 88, by0 + 30], fill=228)

    alb_arr = np.asarray(alb_im, dtype=np.uint8)
    emi_arr = np.asarray(emi_im.filter(ImageFilter.GaussianBlur(1.2)), dtype=np.uint8)
    h_arr = np.asarray(h_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    h_512 = np.asarray(
        Image.fromarray(np.clip(h_arr * 255.0, 0, 255).astype(np.uint8)).resize((512, 512), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    normal = _height_to_normal(h_512, strength=2.2)

    ao = np.full((S, S), 226, dtype=np.uint8)
    rough = np.clip((0.28 + n1 * 0.16) * 255.0, 44, 180).astype(np.uint8)
    rough[:556, :] = 62
    metal = np.full((S, S), 48, dtype=np.uint8)
    metal[280:556, :] = 148
    orm = np.stack([ao, rough, metal], axis=-1)
    orm_512 = np.asarray(Image.fromarray(orm).resize((512, 512), Image.BILINEAR))
    emi_512 = np.asarray(Image.fromarray(emi_arr).resize((512, 512), Image.BILINEAR))

    return {
        "albedo": _save_tex(alb_arr, "snowspeeder_red_accents_albedo.jpg", quality=88),
        "normal": _save_tex(normal, "snowspeeder_red_accents_normal.png", is_png=True),
        "orm": _save_tex(orm_512, "snowspeeder_red_accents_orm.jpg", quality=86),
        "emissive": _save_tex(emi_512, "snowspeeder_red_accents_emissive.jpg", quality=86),
    }


def _gen_hud_diagnostic_512():
    # 512x512 crisp Battlefront Hoth Crimson Front Console + Rear Harpoon Red/Blue Targeting CRT!
    # Matches ALL 8 mapped regions in HUD_RECTS pixel-for-pixel.
    im = Image.new("RGB", (512, 512), (8, 4, 6))
    d = ImageDraw.Draw(im)
    f12 = _load_pil_font(12)
    f10 = _load_pil_font(10)
    f9 = _load_pil_font(9)

    # Authentic DICE Battlefront T-47 Crimson Palette + Rear Harpoon Electric-Blue/Crimson Palette
    bg_red = (16, 4, 6)
    bg_blue = (6, 16, 36)
    crim_dim = (92, 16, 22)
    crim = (232, 34, 42)
    crim_hi = (255, 94, 88)
    wht = (255, 240, 236)
    amb = (255, 164, 46)
    blu_dim = (22, 68, 132)
    blu = (58, 168, 255)
    blu_hi = (164, 232, 255)

    # 1. LEFT_RADAR: (8, 8, 224, 176) - 216x168 Front-left crimson grid tactical radar (Ref 7!)
    x0, y0, x1, y1 = HUD_RECTS["LEFT_RADAR"]
    d.rectangle([x0, y0, x1, y1], fill=bg_red, outline=crim_dim, width=2)
    rcx, rcy = (x0 + x1) // 2, (y0 + y1) // 2
    rad = min(x1 - x0, y1 - y0) // 2 - 8
    d.ellipse([rcx - rad, rcy - rad, rcx + rad, rcy + rad], fill=(24, 5, 8), outline=crim, width=3)
    # Crisp crimson tactical grid clipped roughly inside circular radar scope (Ref 7 signature!)
    step = 14
    for gx in range(rcx - rad + 8, rcx + rad, step):
        dx = gx - rcx
        if abs(dx) < rad - 2:
            dy = int(math.sqrt(max(0.0, (rad - 2) ** 2 - dx * dx)))
            d.line([(gx, rcy - dy), (gx, rcy + dy)], fill=crim, width=2)
    for gy in range(rcy - rad + 8, rcy + rad, step):
        dy = gy - rcy
        if abs(dy) < rad - 2:
            dx = int(math.sqrt(max(0.0, (rad - 2) ** 2 - dy * dy)))
            d.line([(rcx - dx, gy), (rcx + dx, gy)], fill=crim, width=2)
    d.ellipse([rcx - rad, rcy - rad, rcx + rad, rcy + rad], outline=crim_hi, width=3)
    # Blips & directional wedge
    d.ellipse([rcx - 28, rcy + 26, rcx - 18, rcy + 36], fill=crim_hi)
    d.ellipse([rcx + 22, rcy - 24, rcx + 30, rcy - 16], fill=wht)
    d.polygon([(x0 + 8, y1 - 14), (x0 + 18, y1 - 8), (x0 + 8, y1 - 4)], fill=crim)
    d.polygon([(x1 - 8, y1 - 14), (x1 - 18, y1 - 8), (x1 - 8, y1 - 4)], fill=crim)
    d.text((x0 + 8, y0 + 4), "RDR HOTH", fill=crim_hi, font=f9)

    # 2. CENTER_BARS_TOP: (236, 8, 504, 86) - 268x78 Front-center upper raised crimson segmented bars (Ref 7!)
    x0, y0, x1, y1 = HUD_RECTS["CENTER_BARS_TOP"]
    d.rectangle([x0, y0, x1, y1], fill=bg_red, outline=crim_dim, width=2)
    # 3 crisp glowing horizontal crimson status bar rows (matching Ref 7 center console bars!)
    bar_rows = [
        (y0 + 12, 0.88, "THR"),
        (y0 + 34, 0.72, "LSR"),
        (y0 + 56, 0.94, "BST"),
    ]
    for by, frac, lbl in bar_rows:
        d.text((x0 + 8, by), lbl, fill=crim_hi, font=f10)
        bx0, bx1 = x0 + 38, x1 - 12
        d.rectangle([bx0, by, bx1, by + 13], fill=(32, 6, 9), outline=crim_dim, width=1)
        n_seg = 16
        seg_w = (bx1 - bx0 - 6) / float(n_seg)
        for si in range(n_seg):
            sx0 = int(bx0 + 3 + si * seg_w)
            sx1 = int(sx0 + seg_w - 3)
            if (si + 1) / float(n_seg) <= frac:
                col = crim_hi if si >= n_seg - 3 else crim
                d.rectangle([sx0, by + 2, sx1, by + 11], fill=col)
            else:
                d.rectangle([sx0, by + 2, sx1, by + 11], fill=(54, 10, 14))

    # 3. CENTER_SCOPE: (236, 98, 412, 274) - 176x176 Front-center crimson circular target scope (Ref 7!)
    x0, y0, x1, y1 = HUD_RECTS["CENTER_SCOPE"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    rad = (x1 - x0) // 2 - 4
    d.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(18, 4, 7), outline=crim, width=4)
    # Iconic bold outer glowing crimson ring with top-right & bottom-left bracket accents (Ref 7!)
    d.ellipse([cx - rad + 12, cy - rad + 12, cx + rad - 12, cy + rad - 12], outline=crim_hi, width=5)
    d.ellipse([cx - rad + 28, cy - rad + 28, cx + rad - 28, cy + rad - 28], outline=crim_dim, width=2)
    # Crosshair ticks
    for ang_deg in range(0, 360, 30):
        ar = math.radians(ang_deg)
        r_in = rad - 24 if ang_deg % 90 == 0 else rad - 18
        d.line([
            (cx + math.cos(ar) * r_in, cy + math.sin(ar) * r_in),
            (cx + math.cos(ar) * (rad - 6), cy + math.sin(ar) * (rad - 6)),
        ], fill=crim_hi if ang_deg % 90 == 0 else crim, width=2)
    # Center AT-AT targeting horizon cross & pip
    d.line([(cx - 26, cy), (cx - 8, cy)], fill=crim_hi, width=2)
    d.line([(cx + 8, cy), (cx + 26, cy)], fill=crim_hi, width=2)
    d.line([(cx, cy - 22), (cx, cy - 8)], fill=crim_hi, width=2)
    d.line([(cx, cy + 8), (cx, cy + 22)], fill=crim_hi, width=2)
    d.ellipse([cx - 4, cy - 4, cx + 4, cy + 4], fill=wht)
    d.text((cx - 26, cy + 30), "T-47 TRK", fill=crim_hi, font=f10)

    # 4. RIGHT_SYSTEMS: (8, 188, 224, 344) - 216x156 Front-right recessed crimson wireframe systems panel (Ref 7!)
    x0, y0, x1, y1 = HUD_RECTS["RIGHT_SYSTEMS"]
    d.rectangle([x0, y0, x1, y1], fill=bg_red, outline=crim, width=2)
    # Left status column + right glowing vertical bar + T-47 wedge wireframe schematic (Ref 7!)
    d.rectangle([x0 + 10, y0 + 12, x1 - 44, y0 + 96], fill=(22, 5, 8), outline=crim, width=2)
    # Stylized T-47 Snowspeeder top-down wedge wireframe inside top bay!
    wcx, wcy = (x0 + 10 + x1 - 44) // 2, y0 + 54
    wedge = [(wcx, wcy - 30), (wcx + 46, wcy + 22), (wcx + 16, wcy + 28),
             (wcx - 16, wcy + 28), (wcx - 46, wcy + 22)]
    d.polygon(wedge, outline=crim_hi, fill=(46, 10, 14))
    d.line([(wcx - 22, wcy - 32), (wcx - 22, wcy + 18)], fill=crim_hi, width=2)
    d.line([(wcx + 22, wcy - 32), (wcx + 22, wcy + 18)], fill=crim_hi, width=2)
    d.rectangle([wcx - 9, wcy - 8, wcx + 9, wcy + 16], outline=wht, width=1)
    # Lower horizontal readout box (Ref 7 bottom square!)
    d.rectangle([x0 + 10, y0 + 104, x1 - 44, y1 - 10], fill=(24, 5, 8), outline=crim, width=2)
    d.text((x0 + 18, y0 + 112), "HULL 100%", fill=crim_hi, font=f10)
    d.text((x0 + 18, y0 + 128), "TOW READY", fill=wht, font=f10)
    # Iconic right vertical glowing crimson/white power strip (Ref 7!)
    d.rectangle([x1 - 34, y0 + 12, x1 - 12, y1 - 10], fill=(32, 6, 10), outline=crim, width=2)
    for bi in range(9):
        by = y1 - 24 - bi * 13
        col = crim_hi if bi < 7 else crim_dim
        d.rectangle([x1 - 30, by, x1 - 16, by + 8], fill=col)

    # 5. CENTER_SUB_STRIP: (422, 98, 504, 274) - 82x176 Front-center right vertical crimson status strip
    x0, y0, x1, y1 = HUD_RECTS["CENTER_SUB_STRIP"]
    d.rectangle([x0, y0, x1, y1], fill=bg_red, outline=crim, width=2)
    d.text((x0 + 10, y0 + 6), "WPN", fill=crim_hi, font=f10)
    for bi in range(8):
        by = y0 + 26 + bi * 17
        col = crim_hi if bi < 6 else (amb if bi == 6 else crim_dim)
        d.rectangle([x0 + 10, by, x1 - 10, by + 11], fill=col, outline=(42, 8, 12))

    # 6. REAR_HARPOON_CRT: (8, 356, 256, 504) - 248x148 REAR GUNNER AT-AT glowing red/blue monitor (Ref 8!)
    x0, y0, x1, y1 = HUD_RECTS["REAR_HARPOON_CRT"]
    d.rectangle([x0, y0, x1, y1], fill=(10, 12, 22), outline=blu, width=3)
    # Scanlines
    for sy in range(y0 + 4, y1 - 4, 4):
        d.line([(x0 + 4, sy), (x1 - 4, sy)], fill=(14, 18, 32), width=1)
    # Top glowing blue telemetry bar & status (matches Ref 8 top-center blue glow on rear CRT!)
    d.rectangle([x0 + 10, y0 + 10, x1 - 10, y0 + 34], fill=(12, 34, 68), outline=blu, width=1)
    d.rectangle([x0 + 92, y0 + 15, x0 + 156, y0 + 28], fill=blu_hi)
    d.text((x0 + 16, y0 + 16), "AT-AT TRK", fill=blu_hi, font=f10)
    d.text((x1 - 68, y0 + 16), "TOW RDY", fill=wht, font=f10)
    # Glowing crimson corner target pips (Ref 8!)
    for (px, py) in [(x0 + 34, y0 + 54), (x1 - 42, y0 + 54), (x0 + 34, y1 - 36), (x1 - 42, y1 - 36)]:
        d.rectangle([px - 8, py - 6, px + 8, py + 6], fill=crim_hi)
    # Crisp bright white/red AT-AT Walker silhouette centered in crosshairs (Ref 8 center icon!)
    acx, acy = (x0 + x1) // 2, (y0 + y1) // 2 + 10
    d.rectangle([acx - 28, acy - 26, acx + 28, acy + 28], outline=crim, width=2)
    d.line([(x0 + 20, acy), (acx - 32, acy)], fill=crim_dim, width=2)
    d.line([(acx + 32, acy), (x1 - 20, acy)], fill=crim_dim, width=2)
    # AT-AT body, head & 4 legs in bright luminous white!
    d.rectangle([acx - 12, acy - 14, acx + 12, acy + 2], fill=wht)
    d.rectangle([acx + 12, acy - 10, acx + 22, acy - 2], fill=wht)
    for lx in (-10, -4, 4, 10):
        d.line([(acx + lx, acy + 2), (acx + lx + (2 if lx > 0 else -2), acy + 22)], fill=wht, width=3)
    d.text((x0 + 16, y1 - 20), "HARPOON LOCK 01", fill=crim_hi, font=f10)

    # 7. REAR_BLUE_POD: (268, 356, 376, 504) - 108x148 REAR GUNNER lower electric-blue pod (Ref 8!)
    x0, y0, x1, y1 = HUD_RECTS["REAR_BLUE_POD"]
    d.rectangle([x0, y0, x1, y1], fill=bg_blue, outline=blu, width=3)
    d.text((x0 + 16, y0 + 8), "CABLE", fill=blu_hi, font=f12)
    # Iconic Ref 8 glowing cluster of electric-blue & ice-white LED dots + tension bars!
    for (bx, by, rr) in [
        (x0 + 28, y0 + 46, 9), (x0 + 54, y0 + 42, 7), (x0 + 80, y0 + 50, 9),
        (x0 + 36, y0 + 82, 8), (x0 + 72, y0 + 82, 8),
    ]:
        d.ellipse([bx - rr - 3, by - rr - 3, bx + rr + 3, by + rr + 3], fill=blu)
        d.ellipse([bx - rr + 2, by - rr + 2, bx + rr - 2, by + rr - 2], fill=wht)
    for ti in range(4):
        ty = y0 + 104 + ti * 10
        d.rectangle([x0 + 14, ty, x1 - 14, ty + 6], fill=blu_hi if ti < 3 else blu_dim)

    # 8. REAR_SILL_GAUGE: (388, 356, 504, 504) - 116x148 REAR GUNNER right-sill bright red bar-gauge (Ref 8!)
    x0, y0, x1, y1 = HUD_RECTS["REAR_SILL_GAUGE"]
    d.rectangle([x0, y0, x1, y1], fill=(28, 6, 8), outline=(186, 192, 200), width=4)
    # Bright glowing vertical red illuminated segmented bar strip (Ref 8 bottom-right hero!)
    d.rectangle([x0 + 14, y0 + 12, x1 - 14, y1 - 12], fill=(42, 8, 10), outline=crim, width=2)
    # Top blue cap pip + 7 bright glowing red-white glowing bars
    d.rectangle([x0 + 28, y0 + 18, x1 - 28, y0 + 28], fill=blu_hi)
    for bi in range(7):
        by = y0 + 34 + bi * 14
        d.rectangle([x0 + 22, by, x1 - 22, by + 10], fill=crim)
        d.rectangle([x0 + 32, by + 2, x1 - 32, by + 8], fill=(255, 198, 182))

    # Crisp subtle CRT glow bloom pass
    glow = im.filter(ImageFilter.GaussianBlur(radius=2.2))
    im_arr = np.asarray(im, dtype=np.float32)
    gl_arr = np.asarray(glow, dtype=np.float32)
    out_arr = np.clip(im_arr + gl_arr * 0.45, 0.0, 255.0).astype(np.uint8)
    im = Image.fromarray(out_arr, mode="RGB")

    path = os.path.join(TEX_DIR, "snowspeeder_hud_diagnostic.png")
    im.save(path, format="PNG")
    return path


# ==============================================================================
# 2. BLENDER MATERIAL FACTORY (Strict 8-Material Naming Contract)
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
                  coat_weight=0.0, coat_rough=0.22):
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
    mats["frame_slate"] = _make_pbr_mat(
        "Snowspeeder_Frame_Slate", _gen_frame_slate_1k(), normal_strength=0.95
    )
    mats["dash_steel"] = _make_pbr_mat(
        "Snowspeeder_Dash_Steel", _gen_dash_steel_1k(), normal_strength=0.92
    )
    mats["exterior_hull"] = _make_pbr_mat(
        "Snowspeeder_Exterior_Hull", _gen_exterior_hull_2k(), normal_strength=0.90,
        coat_weight=0.10, coat_rough=0.40
    )
    mats["seat_fabric"] = _make_pbr_mat(
        "Snowspeeder_Seat_Fabric", _gen_seat_fabric_512(), normal_strength=1.05
    )
    mats["brass_valves"] = _make_pbr_mat(
        "Snowspeeder_Brass_Valves", _gen_brass_valves_512(), normal_strength=0.80,
        coat_weight=0.25, coat_rough=0.16
    )
    mats["red_accents"] = _make_pbr_mat(
        "Snowspeeder_Red_Accents", _gen_red_accents_1k(), normal_strength=0.85,
        emissive_strength=2.8, coat_weight=0.30, coat_rough=0.18
    )

    # ONLY material containing "canopy", "glass", or "window"!
    gmat = bpy.data.materials.new(name="Snowspeeder_Canopy_Glass")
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
    g_bsdf.inputs["Roughness"].default_value = 0.035
    g_bsdf.inputs["IOR"].default_value = 1.48
    g_bsdf.inputs["Alpha"].default_value = 0.065
    g_bsdf.inputs["Coat Weight"].default_value = 0.90
    g_bsdf.inputs["Coat Roughness"].default_value = 0.025
    nt.links.new(g_bsdf.outputs["BSDF"], g_out.inputs["Surface"])
    mats["glass"] = gmat

    # ONLY material containing "hud"! Strictly OPAQUE!
    hmat = bpy.data.materials.new(name="Snowspeeder_cockpit-HUD")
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
    h_bsdf.inputs["Emission Strength"].default_value = 2.40
    h_bsdf.inputs["Roughness"].default_value = 0.20
    h_bsdf.inputs["Metallic"].default_value = 0.05
    h_bsdf.inputs["Alpha"].default_value = 1.0
    h_bsdf.inputs["Coat Weight"].default_value = 0.35
    h_bsdf.inputs["Coat Roughness"].default_value = 0.12
    nt.links.new(h_bsdf.outputs["BSDF"], h_out.inputs["Surface"])
    mats["hud"] = hmat

    return mats


# ==============================================================================
# 3. BMESH HARD-SURFACE HELPERS (Beveled, Smooth Normals, Clean Atlas UVs)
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
        _apply_box_uv(bm, scale=uv_scale, faces=faces)
    return faces


def _add_beveled_ring_housing(bm, center, right, up, r_in, r_out, depth_rear, lip_fwd,
                              segs=36, mat_idx=0, uv_rect=None):
    normal = right.cross(up).normalized()
    prof = [
        (r_in * 0.94, -0.002),
        (r_in,        0.001),
        (r_in + (r_out - r_in) * 0.25, lip_fwd),
        (r_out - (r_out - r_in) * 0.22, lip_fwd),
        (r_out,       lip_fwd * 0.45),
        (r_out,       -depth_rear * 0.30),
        (r_out * 0.93, -depth_rear * 0.38),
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

    f_back = bm.faces.new(list(reversed(rings[-1])))
    f_back.material_index = mat_idx
    f_inner = bm.faces.new(rings[0])
    f_inner.material_index = mat_idx
    faces.extend([f_back, f_inner])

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
        cc = min(c_cut, hw * 0.24, hh * 0.24)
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
        _rect_pts(iw, ih, c_in, 0.002),
        _rect_pts(iw + border_w * 0.28, ih + border_h * 0.28, c_out * 0.6, lip_fwd),
        _rect_pts(ow - border_w * 0.18, oh - border_h * 0.18, c_out, lip_fwd),
        _rect_pts(ow, oh, c_out, lip_fwd * 0.35),
        _rect_pts(ow, oh, c_out, -depth_rear * 0.55),
        _rect_pts(bw, bh, c_out * 1.1, -depth_rear),
    ]

    faces = []
    for ri in range(len(rings) - 1):
        rA, rB = rings[ri], rings[ri + 1]
        for k in range(8):
            nk = (k + 1) % 8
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


def _eval_cubic_bezier(p0, p1, p2, p3, t):
    u = 1.0 - t
    return (u ** 3) * p0 + 3.0 * (u ** 2) * t * p1 + 3.0 * u * (t ** 2) * p2 + (t ** 3) * p3


def _eval_cubic_bezier_tan(p0, p1, p2, p3, t):
    u = 1.0 - t
    return 3.0 * (u ** 2) * (p1 - p0) + 6.0 * u * t * (p2 - p1) + 3.0 * (t ** 2) * (p3 - p2)


def _add_bezier_tube(bm, p0, p1, p2, p3, r_start, r_end=None, steps=20, segs=24,
                     rib_amp=0.0, ribs=14, mat_idx=0, cap_ends=True, u_rect=(0.0, 1.0), v_rect=(0.0, 1.0)):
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

        end_fade = min(1.0, min(s * 10.0, (1.0 - s) * 10.0))
        rad = r_start * (1.0 - s) + r_end * s + rib_amp * end_fade * math.sin(2.0 * math.pi * ribs * s)
        rv = []
        for k in range(segs):
            a = 2.0 * math.pi * k / float(segs)
            pt = c + (n_vec * math.cos(a) + b_vec * math.sin(a)) * rad
            rv.append(bm.verts.new(pt))
        rings.append(rv)

    u0, u1 = u_rect
    vv0, vv1 = v_rect
    du = u1 - u0
    dv = vv1 - vv0
    faces = []
    for si in range(steps):
        rA, rB = rings[si], rings[si + 1]
        va = vv0 + ((si / float(steps)) % 1.0) * dv
        vb = vv0 + (((si + 1) / float(steps)) % 1.0) * dv
        for k in range(segs):
            nk = (k + 1) % segs
            ua = u0 + (k / float(segs)) * du
            ub = u0 + ((k + 1) / float(segs)) * du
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


def _add_beam(bm, p0, p1, prof_2d, up_hint, mat_idx=0, uv_v_scale=2.0, u_rect=(0.0, 1.0), v_rect=(0.0, 1.0)):
    v0, v1 = Vector(p0), Vector(p1)
    tan = (v1 - v0).normalized()
    pts = [v0, v0.lerp(v1, 0.5), v1]
    tans = [tan, tan, tan]
    ups = [Vector(up_hint), Vector(up_hint), Vector(up_hint)]
    return _sweep_profile(bm, pts, tans, ups, prof_2d, mat_idx=mat_idx,
                          uv_u_scale=1.0, uv_v_scale=uv_v_scale, u_rect=u_rect, v_rect=v_rect)


def _frame_front_from_yaw_pitch(yaw_deg, pitch_deg):
    # Returns (right, up, normal) for a FRONT cockpit panel facing the pilot (-Y)
    # Check: right x up = normal, normal.y < 0!
    yr = math.radians(yaw_deg)
    pr = math.radians(pitch_deg)
    rot = Matrix.Rotation(yr, 3, "Z") @ Matrix.Rotation(-pr, 3, "X")
    right = (rot @ Vector((1.0, 0.0, 0.0))).normalized()
    up = (rot @ Vector((0.0, 0.0, 1.0))).normalized()
    normal = right.cross(up).normalized()
    assert normal.y < 0.0, f"Front panel normal does not face pilot (-Y): {normal}"
    return right, up, normal


def _frame_rear_from_yaw_pitch(yaw_deg, pitch_deg):
    # Returns (right, up, normal) for a REAR GUNNER panel facing FORWARD (+Y) toward look-back viewer!
    # Viewer looks along -Y with +Z up -> viewer's RIGHT is (-1, 0, 0), UP is (0, 0, 1), NORMAL is (0, +1, 0)!
    # Positive pitch tilts top away (-Y) so face aims UP (+Z) toward rear gunner's eyes!
    # Positive yaw turns face toward viewer's right (-X) (rotating CCW around +Z? wait: rotZ(+yr) on (0,1,0) -> (-sin, cos, 0)!)
    yr = math.radians(yaw_deg)
    pr = math.radians(pitch_deg)
    rot = Matrix.Rotation(yr, 3, "Z") @ Matrix.Rotation(pr, 3, "X")
    right = (rot @ Vector((-1.0, 0.0, 0.0))).normalized()
    up = (rot @ Vector((0.0, 0.0, 1.0))).normalized()
    normal = right.cross(up).normalized()
    assert normal.y > 0.0, f"Rear panel normal does not face rear gunner (+Y): {normal}"
    return right, up, normal


# ==============================================================================
# 4. ARMORED FACETED TRAPEZOIDAL COCKPIT FRAME & RIGHT GRAB-BAR (Snowspeeder_Cockpit_Frame)
# ==============================================================================

def _build_cockpit_frame(mats):
    # Matches Ref 7 Battlefront angular inverted-trapezoid front windshield, heavy upper header
    # with central recessed dark sun-visor + red top clamp, iconic curved right A-pillar steel
    # grab-bar conduit with lower-right red clamp collar & silver release latch,
    # tandem longitudinal rails, rear gunner angled canopy struts & rear louvered side armor vents!
    bm = bmesh.new()
    # Materials: 0=frame_slate, 1=red_accents, 2=brass_valves, 3=dash_steel

    # Heavy faceted armored A-pillar cross-section (10-point chamfered girder!)
    apillar_prof = [
        (-0.042, -0.026), (-0.018, -0.036), (0.018, -0.036), (0.042, -0.026),
        (0.046,  0.004),  (0.032,  0.026),  (0.014,  0.032), (-0.014, 0.032),
        (-0.032, 0.026),  (-0.046, 0.004),
    ]
    header_prof = [
        (-0.036, -0.026), (0.036, -0.026), (0.042, 0.000),
        (0.030,  0.028),  (-0.030, 0.028), (-0.042, 0.000),
    ]
    rail_prof = [
        (-0.026, -0.022), (0.026, -0.022), (0.032, 0.002),
        (0.022,  0.024),  (-0.022, 0.024), (-0.032, 0.002),
    ]
    sill_prof = [
        (-0.036, -0.024), (0.036, -0.024), (0.042, 0.006),
        (0.028,  0.024),  (-0.028, 0.024), (-0.042, 0.006),
    ]

    # Key tandem greenhouse vertices:
    # Front windshield leans forward: top closer to eye (Y=0.56, X=+-0.35, Z=+0.268),
    # bottom further forward (Y=0.96, X=+-0.47, Z=-0.150) -> naturally forms Battlefront's
    # iconic inverted-trapezoid POV while tapering narrower toward roof in 3D!
    for side in (-1.0, 1.0):
        ft_top = Vector((side * 0.355, 0.560, 0.268))
        ft_bot = Vector((side * 0.470, 0.960, -0.150))
        md_top = Vector((side * 0.345, -0.280, 0.285))
        md_bot = Vector((side * 0.525, -0.280, -0.165))
        rr_top = Vector((side * 0.310, -1.240, 0.275))
        rr_bot = Vector((side * 0.475, -1.560, -0.155))

        # 1. SOLID SEAMLESS FACETED ARMORED A-PILLAR WEDGE (Ref 7! ZERO sky slit between inner & outer edges!)
        # Lofted multi-station chamfered armor girder flaring cleanly outward to the sharp side-window notch!
        ap_stations = [
            # (t, inner_pt, outer_pt, thick_fwd, thick_aft)
            (0.00, Vector((side * 0.438, 0.952, -0.155)), Vector((side * 0.558, 0.870, -0.168)), 0.036, 0.030),
            (0.26, Vector((side * 0.415, 0.848, -0.048)), Vector((side * 0.552, 0.720, -0.052)), 0.036, 0.032),
            (0.62, Vector((side * 0.380, 0.706,  0.105)), Vector((side * 0.482, 0.618,  0.102)), 0.032, 0.028),
            (1.00, Vector((side * 0.335, 0.560,  0.268)), Vector((side * 0.422, 0.510,  0.262)), 0.030, 0.026),
        ]
        ap_rings = []
        for (_, p_in, p_out, tf, ta) in ap_stations:
            mid = p_in.lerp(p_out, 0.5)
            span = (p_out - p_in)
            w_dir = span.normalized()
            # Outward-forward normal roughly perpendicular to the A-pillar front face
            f_dir = Vector((side * 0.22, 0.86, 0.46)).normalized()
            # 8-point chamfered solid armored wedge cross-section (flat inner face, wide beveled front & back!)
            pts_ap = [
                p_in + f_dir * (tf * 0.55),
                p_in + span * 0.14 + f_dir * tf,
                p_out - span * 0.14 + f_dir * (tf * 0.92),
                p_out + f_dir * (tf * 0.42),
                p_out - f_dir * (ta * 0.48),
                p_out - span * 0.14 - f_dir * ta,
                p_in + span * 0.14 - f_dir * ta,
                p_in - f_dir * (ta * 0.55),
            ]
            ap_rings.append([bm.verts.new(pt) for pt in pts_ap])
        ap_faces = []
        for si in range(len(ap_rings) - 1):
            rA, rB = ap_rings[si], ap_rings[si + 1]
            for j in range(8):
                nj = (j + 1) % 8
                if side > 0:
                    f = bm.faces.new((rA[j], rA[nj], rB[nj], rB[j]))
                else:
                    f = bm.faces.new((rA[nj], rA[j], rB[j], rB[nj]))
                f.material_index = 0
                ap_faces.append(f)
        f_ap0 = bm.faces.new(list(reversed(ap_rings[0])) if side > 0 else ap_rings[0])
        f_ap1 = bm.faces.new(ap_rings[-1] if side > 0 else list(reversed(ap_rings[-1])))
        for ff in (f_ap0, f_ap1):
            ff.material_index = 0
            ap_faces.append(ff)
        _apply_box_uv(bm, scale=2.2, faces=ap_faces)

        # Heavy lower A-pillar sill buttress fairing seamlessly joining A-pillar base to side sill
        _add_bevel_box(
            bm, center=(side * 0.500, 0.820, -0.142), size=(0.110, 0.220, 0.082),
            rot_euler=(math.radians(-12.0), math.radians(-side * 12.0), math.radians(-side * 16.0)),
            bevel_w=0.008, bevel_segs=2, mat_idx=0,
        )
        # Upper A-pillar shoulder gusset bracket
        _add_bevel_box(
            bm, center=(side * 0.372, 0.552, 0.264), size=(0.086, 0.088, 0.064),
            rot_euler=(math.radians(16.0), math.radians(side * 14.0), 0.0),
            bevel_w=0.007, bevel_segs=2, mat_idx=0,
        )

        # 2. Longitudinal Upper Tandem Roof Side Rails (front -> mid -> rear)
        _add_beam(bm, ft_top, md_top, rail_prof, Vector((-side * 0.40, 0.0, -0.90)).normalized(), mat_idx=0, uv_v_scale=2.2)
        _add_beam(bm, md_top, rr_top, rail_prof, Vector((-side * 0.40, 0.0, -0.90)).normalized(), mat_idx=0, uv_v_scale=2.4)

        # 3. Mid Tandem B-Pillar Strut (between pilot and rear gunner)
        _add_beam(bm, md_bot, md_top, rail_prof, Vector((0.0, 1.0, 0.0)), mat_idx=0, uv_v_scale=1.8)

        # 4. Rear Angled Gunner Canopy Pillars (sloping backward down to rear bulkhead, Ref 8!)
        _add_beam(bm, rr_bot, rr_top, apillar_prof, Vector((-side * 0.55, -0.45, -0.70)).normalized(),
                  mat_idx=0, uv_v_scale=2.0)

        # Secondary inner angled rear framing strut fully anchored from sill to roof (zero floating tip!)
        _add_beam(bm, Vector((side * 0.455, -1.525, -0.155)), Vector((side * 0.320, -1.245, 0.268)),
                  [(-0.018, -0.016), (0.018, -0.016), (0.020, 0.016), (-0.020, 0.016)],
                  Vector((-side * 0.5, -0.5, -0.7)).normalized(), mat_idx=0, uv_v_scale=1.6)

        # 5. Lower Armored Side Canopy Sill Beam (front A-pillar back to rear bulkhead)
        _add_beam(bm, ft_bot, Vector((side * 0.530, 0.450, -0.165)), sill_prof, Vector((0, 0, 1)), mat_idx=0, uv_v_scale=1.4)
        _add_beam(bm, Vector((side * 0.530, 0.450, -0.165)), md_bot, sill_prof, Vector((0, 0, 1)), mat_idx=0, uv_v_scale=2.0)
        _add_beam(bm, md_bot, Vector((side * 0.510, -1.180, -0.160)), sill_prof, Vector((0, 0, 1)), mat_idx=0, uv_v_scale=2.2)
        _add_beam(bm, Vector((side * 0.510, -1.180, -0.160)), rr_bot, sill_prof, Vector((0, 0, 1)), mat_idx=0, uv_v_scale=1.2)

        # 6. ANGLED REAR EXTERIOR OPEN-SLATTED LOUVERED SIDE ARMOR VENTS (Ref 8 left & right outside rear windows!)
        # Hollow open perimeter rail (top + bottom + end bars) so bright Hoth sky shines cleanly between slats!
        l_prof = [(-0.010, -0.010), (0.010, -0.010), (0.012, 0.010), (-0.012, 0.010)]
        lv_f_top = Vector((side * 0.525, -1.140,  0.095))
        lv_b_top = Vector((side * 0.465, -1.485,  0.068))
        lv_f_bot = Vector((side * 0.548, -1.140, -0.125))
        lv_b_bot = Vector((side * 0.490, -1.485, -0.145))
        _add_beam(bm, lv_f_top, lv_b_top, l_prof, Vector((0, 0, 1)), mat_idx=0)
        _add_beam(bm, lv_f_bot, lv_b_bot, l_prof, Vector((0, 0, 1)), mat_idx=0)
        _add_beam(bm, lv_f_bot, lv_f_top, l_prof, Vector((0, 1, 0)), mat_idx=0)
        _add_beam(bm, lv_b_bot, lv_b_top, l_prof, Vector((0, 1, 0)), mat_idx=0)
        # 9 crisp spaced parallel angled louver blades with bright daylight gaps between them (Ref 8!)
        for li in range(9):
            t_l = (li + 0.5) / 9.0
            p_top = lv_f_top.lerp(lv_b_top, t_l)
            p_bot = lv_f_bot.lerp(lv_b_bot, t_l)
            mid_l = p_top.lerp(p_bot, 0.5)
            h_l = (p_top - p_bot).length
            _add_bevel_box(
                bm, center=mid_l, size=(0.044, 0.008, h_l * 0.96),
                rot_euler=(math.radians(-12.0), math.radians(-side * 8.0), math.radians(side * 24.0)),
                bevel_w=0.0015, bevel_segs=1, mat_idx=0,
            )

    # 7. Front Upper Armored Header Beam & Central Recessed Dark Sun-Visor Box (Ref 7!)
    # Header bottom at Z=+0.244 (+27.5 deg V), Visor bottom at Z=+0.222 (+25.2 deg V) -> > +20 deg clear window!
    _add_beam(bm, Vector((-0.365, 0.560, 0.268)), Vector((0.365, 0.560, 0.268)),
              header_prof, Vector((0.0, 0.22, -0.97)).normalized(), mat_idx=0, uv_v_scale=2.2)

    # Central Recessed Dark Armored Sun-Visor Housing (Ref 7 top-center!)
    _add_bevel_box(
        bm, center=(0.0, 0.535, 0.248), size=(0.290, 0.068, 0.048),
        rot_euler=(math.radians(8.0), 0.0, 0.0), bevel_w=0.006, bevel_segs=2, mat_idx=3,
        uv_rect=(0.0, 1.0, 0.0, 0.48),
    )
    # Recessed dark inner visor core & lower bevel rim
    _add_bevel_box(
        bm, center=(0.0, 0.512, 0.244), size=(0.256, 0.028, 0.032),
        rot_euler=(math.radians(8.0), 0.0, 0.0), bevel_w=0.003, bevel_segs=1, mat_idx=0,
    )
    # Subtle left circular sensor puck beside sun-visor (Ref 7 upper-left of header!)
    _add_cylinder(
        bm, (-0.188, 0.542, 0.246), (-0.188, 0.514, 0.242),
        0.020, 0.017, segs=24, bevel_caps=0.003, mat_idx=0,
    )
    # Tiny glowing red/amber overhead visor indicator pip
    _add_bevel_box(
        bm, center=(-0.154, 0.506, 0.248), size=(0.012, 0.006, 0.008),
        bevel_w=0.001, bevel_segs=1, mat_idx=1, uv_rect=(0.05, 0.20, 0.78, 0.94),
    )

    # 8. ICONIC RIGHT A-PILLAR CURVED GRAB-BAR CONDUIT, RED CLAMPS & LOWER-RIGHT RELEASE LATCH (Ref 7!)
    # Upper weathered crimson-red horizontal clamp block right next to sun-visor (Ref 7 top-right!)
    _add_bevel_box(
        bm, center=(0.206, 0.518, 0.250), size=(0.118, 0.038, 0.034),
        rot_euler=(math.radians(8.0), 0.0, 0.0), bevel_w=0.005, bevel_segs=2, mat_idx=1,
        uv_rect=(0.05, 0.95, 0.02, 0.42),
    )
    # Silver circular fastener pin right in center of upper red clamp (Ref 7!)
    _add_cylinder(
        bm, (0.202, 0.512, 0.249), (0.202, 0.494, 0.247),
        0.009, 0.007, segs=24, bevel_caps=0.002, mat_idx=2, uv_rect=(0.46, 0.74, 0.0, 1.0),
    )

    # Curved dark-steel grab-bar conduit sweeping smoothly in ONE continuous C1 bend out of upper red clamp,
    # rounding the top-right corner, and sweeping cleanly down along the right A-pillar (Ref 7!)
    # Quarter-arc elbow at top-right corner + tangent straight diagonal leg down to lower-right clamp!
    _add_bezier_tube(
        bm,
        p0=(0.258, 0.518, 0.250),
        p1=(0.318, 0.520, 0.250),
        p2=(0.340, 0.538, 0.224),
        p3=(0.354, 0.592, 0.168),
        r_start=0.0142, r_end=0.0142, steps=14, segs=24, mat_idx=0, cap_ends=False,
    )
    # Match exact outgoing tangent from elbow at p3 -> straight C1 run down A-pillar!
    _add_bezier_tube(
        bm,
        p0=(0.354, 0.592, 0.168),
        p1=(0.376, 0.678, 0.080),
        p2=(0.400, 0.768, -0.010),
        p3=(0.424, 0.858, -0.100),
        r_start=0.0142, r_end=0.0138, steps=14, segs=24, mat_idx=0, cap_ends=True,
    )
    # Iconic Lower-Right Crimson-Red Split Clamp Collar gripping the conduit mid-lower A-pillar (Ref 7!)
    _add_cylinder(
        bm, (0.402, 0.778, -0.020), (0.420, 0.844, -0.086),
        0.0195, 0.0195, segs=24, bevel_caps=0.003, mat_idx=1, uv_rect=(0.05, 0.95, 0.02, 0.42),
    )
    # Folded Dark-Steel Mechanical Release-Handle Latch Bracket at lower-right A-pillar (Ref 7!)
    _add_bevel_box(
        bm, center=(0.432, 0.868, -0.106), size=(0.062, 0.056, 0.044),
        rot_euler=(math.radians(-18.0), math.radians(-14.0), math.radians(-22.0)),
        bevel_w=0.004, bevel_segs=2, mat_idx=3, uv_rect=(0.0, 1.0, 0.0, 0.50),
    )
    # Protruding angled release lever paddle & hinge pin (Ref 7 lower-right detail!)
    _add_bevel_box(
        bm, center=(0.400, 0.842, -0.122), size=(0.058, 0.016, 0.024),
        rot_euler=(math.radians(16.0), math.radians(24.0), math.radians(22.0)),
        bevel_w=0.003, bevel_segs=1, mat_idx=3, uv_rect=(0.0, 1.0, 0.55, 0.80),
    )
    _add_cylinder(
        bm, (0.414, 0.848, -0.098), (0.414, 0.830, -0.098),
        0.007, 0.007, segs=20, bevel_caps=0.0015, mat_idx=2, uv_rect=(0.46, 0.74, 0.0, 1.0),
    )

    # 9. Forward Lower Windshield Sill Bow (strictly below -10 deg V!)
    _add_beam(bm, Vector((-0.475, 0.960, -0.155)), Vector((0.475, 0.960, -0.155)),
              sill_prof, Vector((0.0, -0.30, 0.95)).normalized(), mat_idx=0, uv_v_scale=2.2)

    # 10. Overhead Tandem Transverse Roof Ribs & Twin Skylight Longitudinal Spine Rails
    _add_beam(bm, Vector((-0.345, -0.280, 0.285)), Vector((0.345, -0.280, 0.285)),
              rail_prof, Vector((0, 0, -1)), mat_idx=0, uv_v_scale=1.8)
    _add_beam(bm, Vector((-0.310, -1.240, 0.275)), Vector((0.310, -1.240, 0.275)),
              header_prof, Vector((0.0, -0.25, -0.96)).normalized(), mat_idx=0, uv_v_scale=1.8)
    for sx_sp in (-0.115, 0.115):
        _add_beam(bm, Vector((sx_sp, 0.560, 0.280)), Vector((sx_sp, -1.240, 0.282)),
                  [(-0.016, -0.014), (0.016, -0.014), (0.018, 0.014), (-0.018, 0.014)],
                  Vector((0, 0, -1)), mat_idx=0, uv_v_scale=3.2)

    # Rear Window Lower Armored Sill Crossbeam (Y = -1.46, Z = +0.135, frames bottom of rear window in Ref 8!)
    _add_beam(bm, Vector((-0.375, -1.425, 0.145)), Vector((0.375, -1.425, 0.145)),
              [(-0.022, -0.018), (0.022, -0.018), (0.024, 0.018), (-0.024, 0.018)],
              Vector((0, 1, 0)), mat_idx=0, uv_v_scale=1.8)

    # Overhead Rear Window Header Red/Silver Indicator Strip + 3 Round Silver Lenses (top center of Ref 8!)
    _add_bevel_box(
        bm, center=(0.0, -1.215, 0.264), size=(0.240, 0.056, 0.022),
        rot_euler=(math.radians(-14.0), 0.0, 0.0), bevel_w=0.003, bevel_segs=1, mat_idx=1,
        uv_rect=(0.04, 0.45, 0.76, 0.96),
    )
    for sx_l in (-0.042, 0.0, 0.042):
        _add_cylinder(
            bm, (sx_l, -1.210, 0.252), (sx_l, -1.202, 0.238),
            0.011, 0.009, segs=24, bevel_caps=0.002, mat_idx=2, uv_rect=(0.46, 0.74, 0.0, 1.0),
        )

    return _new_obj(
        "Snowspeeder_Cockpit_Frame", bm,
        [mats["frame_slate"], mats["red_accents"], mats["brass_valves"], mats["dash_steel"]],
        smooth=True, auto_box_uv=False,
    )


# ==============================================================================
# 5. BATTLEFRONT FRONT CRIMSON CONSOLE & TWIN RED KNOBS (Snowspeeder_Front_Console)
# ==============================================================================

def _build_front_console(mats):
    # Matches Ref 7 (DICE Battlefront Hoth Front POV) & Ref 6!
    # Builds stepped glare-shield coaming, left crimson grid radar hood, raised center dashboard
    # with upper segmented bars + recessed circular scope + vertical status strip + left rotary knobs,
    # right crimson systems display, twin oversized red-capped emergency knobs on outer bolsters,
    # and forward side console switch panels.
    bm = bmesh.new()
    # Materials: 0=dash_steel, 1=frame_slate, 2=red_accents, 3=brass_valves

    hud_frames = {}

    # --- A. Stepped Armored Dashboard Core & Glare-Shield Coaming (strictly BEHIND tilted bezels & below -7.4 deg V!) ---
    # Center raised boxy gunmetal dashboard core (front face at Y = +0.842, cleanly behind tilted ctr_c @ Y=0.802!)
    _add_bevel_box(
        bm, center=(0.0, 0.912, -0.198), size=(0.355, 0.140, 0.200),
        bevel_w=0.012, bevel_segs=2, mat_idx=0, uv_rect=(0.0, 1.0, 0.0, 0.50),
    )
    # Iconic upper-rear dark stepped visor block crowning center dashboard (Ref 7 signature silhouette!)
    _add_bevel_box(
        bm, center=(0.0, 0.928, -0.089), size=(0.314, 0.092, 0.025),
        bevel_w=0.006, bevel_segs=2, mat_idx=1,
    )
    # Lower forward dashboard firewall apron under windshield sill
    _add_bevel_box(
        bm, center=(0.0, 0.955, -0.252), size=(0.920, 0.110, 0.190),
        bevel_w=0.010, bevel_segs=1, mat_idx=1,
    )
    # Left & right lower stepped dashboard wing housings (cleanly BEHIND tilted left/right monitors!)
    for side in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=(side * 0.288, 0.884, -0.224), size=(0.220, 0.120, 0.150),
            rot_euler=(math.radians(-6.0), 0.0, math.radians(-side * 9.0)),
            bevel_w=0.010, bevel_segs=2, mat_idx=0, uv_rect=(0.0, 1.0, 0.0, 0.50),
        )
        # Stepped dark glare top cap on outer wing (starts behind screen lip so ZERO top-edge clipping!)
        _add_bevel_box(
            bm, center=(side * 0.288, 0.888, -0.145), size=(0.215, 0.118, 0.018),
            rot_euler=(math.radians(-4.0), 0.0, math.radians(-side * 9.0)),
            bevel_w=0.005, bevel_segs=1, mat_idx=1,
        )
    # Lower dashboard chin pedestal bridging down to cockpit floor
    _add_bevel_box(
        bm, center=(0.0, 0.848, -0.342), size=(0.440, 0.130, 0.140),
        rot_euler=(math.radians(18.0), 0.0, 0.0), bevel_w=0.010, bevel_segs=1, mat_idx=1,
    )

    # --- B. CENTER RAISED DASHBOARD FACEPLATE & 3 RECESSED CRIMSON DISPLAYS (Ref 7!) ---
    # Main front center bezel plane facing pilot (-Y), pitched +13 deg upward
    ctr_c = Vector((0.0, 0.802, -0.192))
    ctr_r, ctr_u, ctr_n = _frame_front_from_yaw_pitch(0.0, 13.0)

    # Heavy chamfered outer steel instrument frame around entire raised center bay
    _add_recessed_bezel_frame(
        bm, ctr_c, ctr_r, ctr_u, 0.308, 0.168,
        border_w=0.022, border_h=0.016, depth_rear=0.068, lip_fwd=0.014,
        mat_idx=0, uv_rect=(0.0, 1.0, 0.0, 0.50),
    )
    # Matte recessed faceplate backing inside center bezel
    ctr_rot = Matrix((ctr_r, -ctr_n, ctr_u)).transposed()
    _add_bevel_box(
        bm, center=ctr_c - ctr_n * 0.005, size=(0.310, 0.010, 0.170),
        rot_mat=ctr_rot, bevel_w=0.002, bevel_segs=1, mat_idx=1,
    )

    # B1. CENTER_BARS_TOP: (236, 8, 504, 86) -> 268x78 (3.436:1) upper horizontal crimson bars!
    cb_c = ctr_c + ctr_u * 0.050 + ctr_n * 0.003
    cb_w, cb_h = 0.220, 0.064  # exact 3.438:1 aspect!
    _add_recessed_bezel_frame(
        bm, cb_c, ctr_r, ctr_u, cb_w, cb_h,
        border_w=0.008, border_h=0.006, depth_rear=0.022, lip_fwd=0.006,
        mat_idx=0, uv_rect=(0.0, 1.0, 0.54, 0.80),
    )
    hud_frames["CENTER_BARS_TOP"] = ("quad", cb_c + ctr_n * 0.003, ctr_r, ctr_u, cb_w, cb_h)

    # Horizontal machined divider rib separating upper bars from lower scope
    _add_bevel_box(
        bm, center=ctr_c + ctr_u * 0.008 + ctr_n * 0.006, size=(0.296, 0.014, 0.010),
        rot_mat=ctr_rot, bevel_w=0.002, bevel_segs=1, mat_idx=0, uv_rect=(0.0, 1.0, 0.54, 0.80),
    )

    # B2. CENTER_SCOPE: (236, 98, 412, 274) -> 176x176 circular crimson target scope (Ref 7!)
    sc_c = ctr_c + ctr_r * 0.006 - ctr_u * 0.042 + ctr_n * 0.003
    sc_rad = 0.036
    # Outer square beveled scope housing frame (matches Ref 7's square frame around the crimson ring!)
    _add_recessed_bezel_frame(
        bm, sc_c, ctr_r, ctr_u, 0.078, 0.078,
        border_w=0.009, border_h=0.007, depth_rear=0.026, lip_fwd=0.011,
        mat_idx=0, uv_rect=(0.0, 1.0, 0.54, 0.80),
    )
    # Inner 36-segment circular recessed scope bezel drum
    _add_beveled_ring_housing(
        bm, sc_c + ctr_n * 0.001, ctr_r, ctr_u, r_in=sc_rad, r_out=sc_rad + 0.0055,
        depth_rear=0.020, lip_fwd=0.009, segs=36, mat_idx=1,
    )
    hud_frames["CENTER_SCOPE"] = ("disc", sc_c + ctr_n * 0.003, ctr_r, ctr_u, sc_rad + 0.0008)

    # B3. CENTER_SUB_STRIP: (422, 98, 504, 274) -> 82x176 (0.466:1) vertical crimson status strip right of scope!
    ss_c = ctr_c + ctr_r * 0.098 - ctr_u * 0.042 + ctr_n * 0.002
    ss_w, ss_h = 0.037, 0.079  # exact 0.468:1 aspect!
    _add_recessed_bezel_frame(
        bm, ss_c, ctr_r, ctr_u, ss_w, ss_h,
        border_w=0.008, border_h=0.007, depth_rear=0.022, lip_fwd=0.009,
        mat_idx=0, uv_rect=(0.0, 1.0, 0.0, 0.50),
    )
    hud_frames["CENTER_SUB_STRIP"] = ("quad", ss_c + ctr_n * 0.002, ctr_r, ctr_u, ss_w, ss_h)

    # B4. Left-side industrial rotary knobs, vertical slider & recessed crimson lamp beside scope (Ref 7!)
    knob_x = -0.095
    for kz_off, kr in [(-0.018, 0.013), (-0.056, 0.011)]:
        kp = ctr_c + ctr_r * knob_x + ctr_u * kz_off + ctr_n * 0.003
        _add_cylinder(bm, kp - ctr_n * 0.004, kp + ctr_n * 0.012, kr, kr * 0.86,
                      segs=24, bevel_caps=0.0025, mat_idx=0, uv_rect=(0.0, 1.0, 0.54, 0.80))
        _add_cylinder(bm, kp + ctr_n * 0.011, kp + ctr_n * 0.017, kr * 0.55, kr * 0.45,
                      segs=24, bevel_caps=0.0015, mat_idx=3, uv_rect=(0.46, 0.74, 0.0, 1.0))
    # Vertical machined slider groove & red indicator pip
    sl_c = ctr_c + ctr_r * (-0.128) - ctr_u * 0.038 + ctr_n * 0.004
    _add_bevel_box(
        bm, center=sl_c, size=(0.014, 0.012, 0.064),
        rot_mat=ctr_rot, bevel_w=0.002, bevel_segs=1, mat_idx=1,
    )
    _add_bevel_box(
        bm, center=sl_c + ctr_n * 0.008 + ctr_u * 0.010, size=(0.012, 0.008, 0.014),
        rot_mat=ctr_rot, bevel_w=0.002, bevel_segs=1, mat_idx=2, uv_rect=(0.05, 0.95, 0.02, 0.42),
    )
    # 4 corner hex mounting bolts on center bezel frame
    for sx_b in (-0.162, 0.162):
        for sz_b in (-0.088, 0.088):
            bp = ctr_c + ctr_r * sx_b + ctr_u * sz_b + ctr_n * 0.014
            _add_cylinder(bm, bp - ctr_n * 0.003, bp + ctr_n * 0.004, 0.0045, 0.0040,
                          segs=6, bevel_caps=0.001, mat_idx=3, uv_rect=(0.46, 0.74, 0.0, 1.0))

    # --- C. LEFT CONSOLE: ANGLED CRIMSON GRID RADAR + WARNING LAMP POD (Ref 7!) ---
    lr_c = Vector((-0.268, 0.785, -0.214))
    lr_r, lr_u, lr_n = _frame_front_from_yaw_pitch(9.0, 12.0)
    lr_w, lr_h = 0.118, 0.092  # exact 1.283:1 aspect matching 216x168!
    _add_recessed_bezel_frame(
        bm, lr_c, lr_r, lr_u, lr_w, lr_h,
        border_w=0.016, border_h=0.015, depth_rear=0.054, lip_fwd=0.015,
        mat_idx=0, uv_rect=(0.0, 1.0, 0.0, 0.50),
    )
    hud_frames["LEFT_RADAR"] = ("quad", lr_c + lr_n * 0.002, lr_r, lr_u, lr_w, lr_h)

    # Recessed outer-left mini indicator lamp column (twin glowing red/white pips left of radar, Ref 7!)
    lp_c = lr_c - lr_r * 0.088 - lr_u * 0.004 + lr_n * 0.005
    lr_rot = Matrix((lr_r, -lr_n, lr_u)).transposed()
    _add_bevel_box(
        bm, center=lp_c, size=(0.032, 0.022, 0.084),
        rot_mat=lr_rot, bevel_w=0.004, bevel_segs=1, mat_idx=1,
    )
    for pi_z, uv_led in [(0.016, (0.05, 0.18, 0.78, 0.94)), (0.002, (0.36, 0.48, 0.78, 0.94))]:
        _add_bevel_box(
            bm, center=lp_c + lr_u * pi_z + lr_n * 0.012, size=(0.012, 0.006, 0.009),
            rot_mat=lr_rot, bevel_w=0.001, bevel_segs=1, mat_idx=2, uv_rect=uv_led,
        )

    # --- D. RIGHT CONSOLE: RECESSED CRIMSON WIREFRAME / SYSTEMS DISPLAY (Ref 7!) ---
    rr_c = Vector((0.268, 0.785, -0.214))
    rr_r, rr_u, rr_n = _frame_front_from_yaw_pitch(-9.0, 12.0)
    rr_w, rr_h = 0.119, 0.086  # exact 1.384:1 aspect matching 216x156!
    _add_recessed_bezel_frame(
        bm, rr_c, rr_r, rr_u, rr_w, rr_h,
        border_w=0.016, border_h=0.016, depth_rear=0.054, lip_fwd=0.015,
        mat_idx=0, uv_rect=(0.0, 1.0, 0.0, 0.50),
    )
    hud_frames["RIGHT_SYSTEMS"] = ("quad", rr_c + rr_n * 0.002, rr_r, rr_u, rr_w, rr_h)

    # --- E. OUTER STEPPED BOLSTERS & TWIN ICONIC LARGE ROUND RED-CAPPED EMERGENCY KNOBS (Ref 6 & Ref 7!) ---
    for side in (-1.0, 1.0):
        bol_c = Vector((side * 0.422, 0.752, -0.205))
        # Heavy stepped dark-slate outer bolster housing block
        _add_bevel_box(
            bm, center=bol_c, size=(0.095, 0.135, 0.112),
            rot_euler=(math.radians(-6.0), 0.0, math.radians(-side * 16.0)),
            bevel_w=0.009, bevel_segs=2, mat_idx=1,
        )
        # Angled mounting plate facing inward toward pilot
        kr, ku, kn = _frame_front_from_yaw_pitch(-side * 24.0, 10.0)
        kc = bol_c + kn * 0.052 + ku * 0.012 - kr * (side * 0.008)

        # Stage 1: Heavy fluted dark-gunmetal outer knob drum housing (32 segs!)
        _add_cylinder(bm, kc - kn * 0.024, kc + kn * 0.012, 0.040, 0.037,
                      segs=32, bevel_caps=0.004, mat_idx=1)
        # 8 physical raised radial grip splines around outer collar (authentic machined detail!)
        for gi in range(8):
            ang = gi * (2.0 * math.pi / 8.0)
            gp = kc + (kr * math.cos(ang) + ku * math.sin(ang)) * 0.038 - kn * 0.005
            _add_cylinder(bm, gp - kn * 0.014, gp + kn * 0.012, 0.0045, 0.0040,
                          segs=12, bevel_caps=0.001, mat_idx=0, uv_rect=(0.0, 1.0, 0.54, 0.80))
        # Stage 2: Iconic glossy crimson-red recessed collar ring (Ref 7 signature double-red ring!)
        _add_cylinder(bm, kc + kn * 0.008, kc + kn * 0.024, 0.034, 0.032,
                      segs=32, bevel_caps=0.003, mat_idx=2, uv_rect=(0.05, 0.95, 0.02, 0.42))
        # Stage 3: Dark gunmetal inner bezel collar lip
        _add_cylinder(bm, kc + kn * 0.021, kc + kn * 0.032, 0.030, 0.027,
                      segs=32, bevel_caps=0.003, mat_idx=1)
        # Stage 4: Large glossy domed crimson-red push-button cap (Ref 7 hero knob!)
        _add_cylinder(bm, kc + kn * 0.029, kc + kn * 0.042, 0.024, 0.021,
                      segs=32, bevel_caps=0.004, mat_idx=2, uv_rect=(0.05, 0.95, 0.02, 0.42))
        _add_cylinder(bm, kc + kn * 0.040, kc + kn * 0.046, 0.020, 0.012,
                      segs=32, bevel_caps=0.003, mat_idx=2, uv_rect=(0.05, 0.95, 0.02, 0.42))

        # --- F. Lower Forward Side Console Sill Wings (visible far bottom-left & bottom-right of Ref 7!) ---
        _add_bevel_box(
            bm, center=(side * 0.445, 0.545, -0.255), size=(0.135, 0.340, 0.075),
            rot_euler=(math.radians(4.0), math.radians(-side * 12.0), 0.0),
            bevel_w=0.008, bevel_segs=2, mat_idx=0, uv_rect=(0.0, 1.0, 0.0, 0.50),
        )
        # Recessed switch plate with illuminated white/amber/red micro-buttons
        _add_bevel_box(
            bm, center=(side * 0.432, 0.575, -0.214), size=(0.078, 0.195, 0.012),
            rot_euler=(math.radians(4.0), math.radians(-side * 12.0), 0.0),
            bevel_w=0.002, bevel_segs=1, mat_idx=1,
        )
        for bi, by_off in enumerate([0.635, 0.595, 0.555, 0.515]):
            m_btn = 2 if bi in (0, 2) else 3
            uv_btn = (0.06, 0.44, 0.78, 0.94) if m_btn == 2 else (0.46, 0.74, 0.0, 1.0)
            _add_cylinder(
                bm, (side * 0.425, by_off, -0.212), (side * 0.420, by_off, -0.198),
                0.009, 0.007, segs=20, bevel_caps=0.002, mat_idx=m_btn, uv_rect=uv_btn,
            )

    obj = _new_obj(
        "Snowspeeder_Front_Console", bm,
        [mats["dash_steel"], mats["frame_slate"], mats["red_accents"], mats["brass_valves"]],
        smooth=True, auto_box_uv=False,
    )
    return obj, hud_frames


# ==============================================================================
# 6. HERO REAR HARPOON GUNNER STATION (Snowspeeder_Rear_Gunner_Station - Ref 8!)
# ==============================================================================

def _build_rear_gunner_station(mats, hud_frames):
    # Mounted at Y = -0.88..-1.56 facing FORWARD (+Y) toward rear gunner & look-back camera!
    # Remember: looking toward -Y -> viewer's LEFT is +X, viewer's RIGHT is -X, UP is +Z!
    # Captures EVERY hero detail of Ref 8:
    #   - Central gimballed steel CRT monitor with REAR_HARPOON_CRT + right vertical red/white LED column
    #   - Lower electric-blue telemetry pod (REAR_BLUE_POD)
    #   - Twin vertical ribbed black harpoon yoke grips + twin heavy outer vertical recoil tubes
    #   - Upper dual-bank illuminated switchboard with twin silver top brackets & glowing rockers
    #   - Overhead articulated hanging skeletal gun-sight frames (left & right of rear window!)
    #   - Viewer's left (+X) angled avionics switch/knob box
    #   - Viewer's right (-X) sloped sill console with bright red bar-gauge (REAR_SILL_GAUGE)!
    bm = bmesh.new()
    # Materials: 0=dash_steel, 1=frame_slate, 2=red_accents, 3=brass_valves, 4=seat_fabric

    # --- A. Rear Gimbal Backing Disc & Bulkhead Console Pedestal (Ref 8 behind CRT!) ---
    _add_cylinder(
        bm, (0.0, -1.395, -0.145), (0.0, -1.345, -0.145),
        0.168, 0.160, segs=36, bevel_caps=0.008, mat_idx=1,
    )
    _add_cylinder(
        bm, (0.0, -1.348, -0.145), (0.0, -1.318, -0.145),
        0.125, 0.118, segs=32, bevel_caps=0.005, mat_idx=0, uv_rect=(0.0, 1.0, 0.0, 0.50),
    )

    # --- B. CENTRAL REAR HARPOON TARGETING CRT MONITOR (Ref 8 HERO!) ---
    crt_c = Vector((0.006, -1.215, -0.132))
    crt_r, crt_u, crt_n = _frame_rear_from_yaw_pitch(0.0, 8.0)
    crt_rot = Matrix((crt_r, crt_n, crt_u)).transposed()

    # Heavy chunky chamfered brushed-silver/steel outer monitor housing (Ref 8!)
    _add_bevel_box(
        bm, center=crt_c - crt_n * 0.042, size=(0.242, 0.088, 0.146),
        rot_mat=crt_rot, bevel_w=0.011, bevel_segs=2, mat_idx=0, uv_rect=(0.0, 1.0, 0.54, 0.80),
    )
    # Recessed screen well shifted slightly viewer-left (+X, i.e. -crt_r) to make room for right red LED strip!
    scr_c = crt_c - crt_r * 0.022 + crt_n * 0.003
    scr_w, scr_h = 0.148, 0.088  # exact 1.682:1 aspect matching 248x148!
    _add_recessed_bezel_frame(
        bm, scr_c, crt_r, crt_u, scr_w, scr_h,
        border_w=0.013, border_h=0.013, depth_rear=0.032, lip_fwd=0.013,
        mat_idx=0, uv_rect=(0.0, 1.0, 0.54, 0.80),
    )
    hud_frames["REAR_HARPOON_CRT"] = ("quad", scr_c + crt_n * 0.003, crt_r, crt_u, scr_w, scr_h)

    # Iconic Vertical Glowing Red & White LED Indicator Strip right beside CRT (viewer's right = +crt_r, Ref 8!)
    led_col_c = crt_c + crt_r * 0.088 + crt_n * 0.005
    _add_bevel_box(
        bm, center=led_col_c - crt_n * 0.004, size=(0.038, 0.014, 0.110),
        rot_mat=crt_rot, bevel_w=0.003, bevel_segs=1, mat_idx=1,
    )
    for li in range(5):
        lz = 0.038 - li * 0.019
        # Dual column: bright red + ice-white LED bars (Ref 8 signature!)
        _add_bevel_box(
            bm, center=led_col_c - crt_r * 0.008 + crt_u * lz + crt_n * 0.005,
            size=(0.011, 0.006, 0.011), rot_mat=crt_rot, bevel_w=0.001, bevel_segs=1,
            mat_idx=2, uv_rect=(0.54, 0.72, 0.76, 0.96),
        )
        _add_bevel_box(
            bm, center=led_col_c + crt_r * 0.008 + crt_u * lz + crt_n * 0.005,
            size=(0.011, 0.006, 0.011), rot_mat=crt_rot, bevel_w=0.001, bevel_segs=1,
            mat_idx=2, uv_rect=(0.76, 0.92, 0.76, 0.96),
        )

    # Lower stepped metallic chin block directly below CRT with 3 recessed dark louver slots (Ref 8!)
    chin_c = crt_c - crt_u * 0.086 - crt_n * 0.014
    _add_bevel_box(
        bm, center=chin_c, size=(0.145, 0.056, 0.038),
        rot_mat=crt_rot, bevel_w=0.006, bevel_segs=2, mat_idx=0, uv_rect=(0.0, 1.0, 0.54, 0.80),
    )
    for vx in (-0.040, 0.0, 0.040):
        _add_bevel_box(
            bm, center=chin_c + crt_r * vx + crt_n * 0.025, size=(0.028, 0.012, 0.022),
            rot_mat=crt_rot, bevel_w=0.002, bevel_segs=1, mat_idx=1,
        )

    # --- C. LOWER ELECTRIC-BLUE TOW-CABLE TELEMETRY POD (REAR_BLUE_POD, Ref 8!) ---
    bp_c = Vector((0.006, -1.198, -0.278))
    bp_r, bp_u, bp_n = _frame_rear_from_yaw_pitch(0.0, 14.0)
    bp_w, bp_h = 0.064, 0.088  # exact 0.727:1 aspect matching 108x148!
    _add_recessed_bezel_frame(
        bm, bp_c, bp_r, bp_u, bp_w, bp_h,
        border_w=0.013, border_h=0.013, depth_rear=0.072, lip_fwd=0.011,
        mat_idx=0, uv_rect=(0.0, 1.0, 0.0, 0.50),
    )
    hud_frames["REAR_BLUE_POD"] = ("quad", bp_c + bp_n * 0.003, bp_r, bp_u, bp_w, bp_h)
    # Mounting stalk connecting blue pod up into CRT chin
    _add_cylinder(bm, (0.006, -1.235, -0.228), (0.006, -1.235, -0.195),
                  0.018, 0.020, segs=24, bevel_caps=0.003, mat_idx=1)

    # --- D. TWIN VERTICAL BLACK HARPOON YOKE GRIPS & HEAVY OUTER RECOIL TUBES (Ref 8!) ---
    for side in (-1.0, 1.0):
        # Inner contoured textured black harpoon trigger grip (X = +-0.148, Y = -1.145)
        gx = side * 0.148
        # Ergonomic ribbed black rubber grip shaft (24 segs!)
        _add_bezier_tube(
            bm,
            p0=(gx, -1.158, -0.245),
            p1=(gx, -1.142, -0.185),
            p2=(gx, -1.140, -0.125),
            p3=(gx, -1.152, -0.072),
            r_start=0.017, r_end=0.019, steps=14, segs=24,
            rib_amp=0.0022, ribs=9, mat_idx=4, u_rect=(0.76, 0.99), v_rect=(0.02, 0.42),
        )
        # Sculpted top trigger pommel cap with thumb rest & crimson fire button!
        _add_cylinder(bm, (gx, -1.154, -0.074), (gx, -1.158, -0.050),
                      0.023, 0.019, segs=24, bevel_caps=0.004, mat_idx=1)
        _add_cylinder(bm, (gx, -1.145, -0.056), (gx, -1.128, -0.054),
                      0.009, 0.008, segs=20, bevel_caps=0.002, mat_idx=2, uv_rect=(0.05, 0.95, 0.02, 0.42))
        # Lower pommel guard cap
        _add_cylinder(bm, (gx, -1.158, -0.262), (gx, -1.158, -0.242),
                      0.022, 0.018, segs=24, bevel_caps=0.003, mat_idx=1)
        # Horizontal articulated steel yoke crossbar linking monitor housing -> grip -> outer recoil damper tube!
        _add_cylinder(
            bm, (side * 0.112, -1.195, -0.135), (side * 0.220, -1.185, -0.135),
            0.015, 0.015, segs=24, bevel_caps=0.002, mat_idx=0, uv_rect=(0.0, 1.0, 0.54, 0.80),
        )
        _add_cylinder(
            bm, (gx, -1.185, -0.135), (gx, -1.145, -0.135),
            0.016, 0.016, segs=24, bevel_caps=0.002, mat_idx=1,
        )

        # Iconic Twin Heavy Outer Vertical Silver-Banded Black Recoil / Damper Cylinders (Ref 8!)
        rx = side * 0.218
        ry = -1.188
        # Lower dark barrel
        _add_cylinder(bm, (rx, ry, -0.290), (rx, ry, -0.178),
                      0.024, 0.025, segs=28, bevel_caps=0.003, mat_idx=3, uv_rect=(0.79, 0.99, 0.0, 1.0))
        # Mid bright brushed-silver machined sleeve band (Ref 8 unmistakable bright silver mid-bands!)
        _add_cylinder(bm, (rx, ry, -0.178), (rx, ry, -0.095),
                      0.027, 0.027, segs=28, bevel_caps=0.003, mat_idx=3, uv_rect=(0.46, 0.74, 0.0, 1.0))
        # Upper dark fluted piston barrel + stepped ribbed dome cap!
        _add_cylinder(bm, (rx, ry, -0.095), (rx, ry, 0.008),
                      0.026, 0.024, segs=28, bevel_caps=0.003, mat_idx=3, uv_rect=(0.79, 0.99, 0.0, 1.0))
        for rz_r in (-0.012, 0.002, 0.014):
            _add_cylinder(bm, (rx, ry, rz_r), (rx, ry, rz_r + 0.007),
                          0.0275, 0.0265, segs=28, bevel_caps=0.0015, mat_idx=0, uv_rect=(0.0, 1.0, 0.54, 0.80))
        # Top cap dome
        _add_cylinder(bm, (rx, ry, 0.020), (rx, ry, 0.032),
                      0.022, 0.015, segs=24, bevel_caps=0.003, mat_idx=1)

    # --- E. UPPER DUAL-BANK ILLUMINATED SWITCHBOARD (Ref 8 DIRECTLY ABOVE MONITOR!) ---
    sw_c = Vector((0.0, -1.298, 0.068))
    sw_r, sw_u, sw_n = _frame_rear_from_yaw_pitch(0.0, 24.0)
    sw_rot = Matrix((sw_r, sw_n, sw_u)).transposed()

    # Main brushed-silver sloped dual-bank switchboard housing
    _add_bevel_box(
        bm, center=sw_c - sw_n * 0.032, size=(0.315, 0.072, 0.098),
        rot_mat=sw_rot, bevel_w=0.008, bevel_segs=2, mat_idx=0, uv_rect=(0.0, 1.0, 0.54, 0.80),
    )
    # Dark outer recessed rim framing the switch face
    _add_bevel_box(
        bm, center=sw_c - sw_n * 0.048, size=(0.332, 0.032, 0.114),
        rot_mat=sw_rot, bevel_w=0.006, bevel_segs=1, mat_idx=1,
    )
    # Twin brushed silver-white rectangular top mounting blocks right along rear window sill (Ref 8!)
    for bx in (-0.074, 0.074):
        blk_c = sw_c + sw_r * bx + sw_u * 0.062 - sw_n * 0.022
        _add_bevel_box(
            bm, center=blk_c, size=(0.092, 0.038, 0.026),
            rot_mat=sw_rot, bevel_w=0.004, bevel_segs=2, mat_idx=0, uv_rect=(0.0, 1.0, 0.54, 0.80),
        )
        for sx_dot in (-0.028, 0.0, 0.028):
            dp = blk_c + sw_r * sx_dot + sw_n * 0.019
            _add_cylinder(bm, dp - sw_n * 0.003, dp + sw_n * 0.003, 0.004, 0.0035, segs=12, mat_idx=1)

    # Left & Right Banks of 3 Deeply Recessed Rocker Switches with Glowing Red/Amber/White Pips (Ref 8!)
    for bank_sgn in (-1.0, 1.0):
        bank_x = bank_sgn * 0.082
        # Dark switch bay recess plate
        _add_bevel_box(
            bm, center=sw_c + sw_r * bank_x + sw_u * 0.008 + sw_n * 0.002,
            size=(0.118, 0.012, 0.062), rot_mat=sw_rot, bevel_w=0.002, bevel_segs=1, mat_idx=1,
        )
        for ri in range(3):
            rx_off = bank_x + (ri - 1) * 0.036
            rk_c = sw_c + sw_r * rx_off + sw_u * 0.008 + sw_n * 0.011
            # Chunky angled rocker switch paddle
            _add_bevel_box(
                bm, center=rk_c, size=(0.024, 0.014, 0.048),
                rot_mat=sw_rot, bevel_w=0.003, bevel_segs=1, mat_idx=1,
            )
            # Glowing red / amber / white rocker indicator face strip!
            uv_rk = (0.04, 0.18, 0.76, 0.96) if (ri % 2 == 0) else (0.20, 0.34, 0.76, 0.96)
            _add_bevel_box(
                bm, center=rk_c + sw_u * 0.012 + sw_n * 0.007, size=(0.015, 0.005, 0.015),
                rot_mat=sw_rot, bevel_w=0.001, bevel_segs=1, mat_idx=2, uv_rect=uv_rk,
            )
        # Lower edge glowing white/blue micro-LED pips along switchboard bottom lip (Ref 8!)
        for pi in (-0.038, 0.0, 0.038):
            pp = sw_c + sw_r * (bank_x + pi) - sw_u * 0.034 + sw_n * 0.006
            _add_bevel_box(
                bm, center=pp, size=(0.014, 0.008, 0.008),
                rot_mat=sw_rot, bevel_w=0.001, bevel_segs=1, mat_idx=2,
                uv_rect=(0.76, 0.94, 0.76, 0.96),
            )

    # --- F. OVERHEAD ARTICULATED HANGING GUN-SIGHT FRAMES (Ref 8 TOP-LEFT & TOP-RIGHT!) ---
    # F1. Viewer's TOP-LEFT (+X side): Skeletal diagonal truss gun-sight frame + telescoping chrome pushrod!
    tr_prof = [(-0.009, -0.009), (0.009, -0.009), (0.011, 0.009), (-0.011, 0.009)]
    # Outer open triangular truss hanging down-right from upper-left (+X) canopy rail
    p_tl0 = Vector((0.305, -1.110, 0.255))
    p_tl1 = Vector((0.345, -1.125, 0.165))
    p_tl2 = Vector((0.205, -1.165, 0.125))
    p_tl3 = Vector((0.185, -1.150, 0.220))
    _add_beam(bm, p_tl0, p_tl1, tr_prof, Vector((0, 1, 0)), mat_idx=1)
    _add_beam(bm, p_tl1, p_tl2, tr_prof, Vector((0, 1, 0)), mat_idx=1)
    _add_beam(bm, p_tl2, p_tl3, tr_prof, Vector((0, 1, 0)), mat_idx=1)
    _add_beam(bm, p_tl3, p_tl0, tr_prof, Vector((0, 1, 0)), mat_idx=1)
    # Cross brace inside skeletal frame
    _add_beam(bm, p_tl0.lerp(p_tl1, 0.5), p_tl2.lerp(p_tl3, 0.5),
              [(-0.006, -0.006), (0.006, -0.006), (0.006, 0.006), (-0.006, 0.006)],
              Vector((0, 1, 0)), mat_idx=1)
    # Angled dark optical target ring & telescoping chrome pushrod strut sweeping down to switchboard!
    _add_beveled_ring_housing(
        bm, Vector((0.188, -1.148, 0.185)),
        Vector((-0.85, -0.52, 0.0)).normalized(), Vector((-0.25, 0.40, 0.88)).normalized(),
        r_in=0.036, r_out=0.048, depth_rear=0.020, lip_fwd=0.010, segs=28, mat_idx=1,
    )
    _add_cylinder(
        bm, (0.195, -1.148, 0.180), (0.078, -1.245, 0.105),
        0.009, 0.007, segs=20, bevel_caps=0.002, mat_idx=3, uv_rect=(0.46, 0.74, 0.0, 1.0),
    )

    # F2. Viewer's TOP-RIGHT (-X side): Hanging articulated optical sight housing with glowing crimson side slit!
    p_tr0 = Vector((-0.275, -1.115, 0.255))
    p_tr1 = Vector((-0.295, -1.135, 0.165))
    p_tr2 = Vector((-0.185, -1.175, 0.105))
    p_tr3 = Vector((-0.165, -1.135, 0.245))
    _add_beam(bm, p_tr0, p_tr1, tr_prof, Vector((0, 1, 0)), mat_idx=1)
    _add_beam(bm, p_tr1, p_tr2, tr_prof, Vector((0, 1, 0)), mat_idx=1)
    _add_beam(bm, p_tr2, p_tr3, tr_prof, Vector((0, 1, 0)), mat_idx=1)
    # Chunky angled vertical dark-slate sight lens housing + glowing crimson slit bar (Ref 8 top-right!)
    _add_bevel_box(
        bm, center=(-0.192, -1.132, 0.178), size=(0.042, 0.064, 0.118),
        rot_euler=(math.radians(-14.0), math.radians(-18.0), math.radians(14.0)),
        bevel_w=0.006, bevel_segs=2, mat_idx=1,
    )
    _add_bevel_box(
        bm, center=(-0.182, -1.102, 0.175), size=(0.012, 0.010, 0.092),
        rot_euler=(math.radians(-14.0), math.radians(-18.0), math.radians(14.0)),
        bevel_w=0.002, bevel_segs=1, mat_idx=2, uv_rect=(0.54, 0.72, 0.76, 0.96),
    )

    # --- G. VIEWER'S LEFT (+X) ANGLED AVIONICS SWITCH & ROTARY KNOB BOX (Ref 8 left wall!) ---
    lx_c = Vector((0.355, -1.125, -0.055))
    lx_r, lx_u, lx_n = _frame_rear_from_yaw_pitch(-38.0, 14.0)
    lx_rot = Matrix((lx_r, lx_n, lx_u)).transposed()
    # Heavy bolted dark-slate electronics box
    _add_bevel_box(
        bm, center=lx_c - lx_n * 0.036, size=(0.185, 0.072, 0.155),
        rot_mat=lx_rot, bevel_w=0.008, bevel_segs=2, mat_idx=1,
    )
    # Brushed steel top & bottom trim rails
    _add_bevel_box(
        bm, center=lx_c + lx_u * 0.068 + lx_n * 0.002, size=(0.175, 0.018, 0.022),
        rot_mat=lx_rot, bevel_w=0.003, bevel_segs=1, mat_idx=0, uv_rect=(0.0, 1.0, 0.54, 0.80),
    )
    # Chunky silver rotary selector dial & 6 metallic toggle switch stems (Ref 8!)
    dial_p = lx_c - lx_r * 0.056 + lx_u * 0.022 + lx_n * 0.004
    _add_cylinder(bm, dial_p - lx_n * 0.004, dial_p + lx_n * 0.018, 0.018, 0.015,
                  segs=24, bevel_caps=0.003, mat_idx=3, uv_rect=(0.46, 0.74, 0.0, 1.0))
    for ti in range(4):
        tp = lx_c + lx_r * (-0.048 + ti * 0.034) - lx_u * 0.036 + lx_n * 0.004
        _add_cylinder(bm, tp, tp + lx_n * 0.018, 0.0055, 0.0035, segs=16,
                      bevel_caps=0.001, mat_idx=3, uv_rect=(0.46, 0.74, 0.0, 1.0))
    # Secondary lower left-sill brushed-silver meter module (Ref 8 far-left foreground!)
    _add_bevel_box(
        bm, center=(0.415, -0.960, -0.175), size=(0.105, 0.195, 0.115),
        rot_euler=(0.0, math.radians(-16.0), math.radians(-12.0)),
        bevel_w=0.007, bevel_segs=2, mat_idx=0, uv_rect=(0.0, 1.0, 0.54, 0.80),
    )

    # --- H. VIEWER'S RIGHT (-X) SLOPED SILL CONSOLE WITH BRIGHT RED BAR-GAUGE (REAR_SILL_GAUGE, Ref 8!) ---
    # Seated solidly on top of the right sill bolster facing upward & back toward REAR_EYE_POS (0, -0.45, 0.04)!
    rg_c = Vector((-0.365, -0.965, -0.155))
    rg_r, rg_u, rg_n = _frame_rear_from_yaw_pitch(22.0, 44.0)
    rg_rot = Matrix((rg_r, rg_n, rg_u)).transposed()

    # Heavy sloped metallic sill console bolster housing cleanly grounded on right sill
    _add_bevel_box(
        bm, center=rg_c - rg_n * 0.044, size=(0.148, 0.088, 0.195),
        rot_mat=rg_rot, bevel_w=0.009, bevel_segs=2, mat_idx=1,
    )
    # Machined silver-white recessed slot frame around bright red vertical bar-gauge (Ref 8 bottom-right hero!)
    rg_w, rg_h = 0.090, 0.115  # exact 0.783:1 aspect matching 116x148!
    _add_recessed_bezel_frame(
        bm, rg_c, rg_r, rg_u, rg_w, rg_h,
        border_w=0.015, border_h=0.015, depth_rear=0.034, lip_fwd=0.011,
        mat_idx=0, uv_rect=(0.0, 1.0, 0.54, 0.80),
    )
    hud_frames["REAR_SILL_GAUGE"] = ("quad", rg_c + rg_n * 0.003, rg_r, rg_u, rg_w, rg_h)

    # Dark protruding mechanical slider handle / latch right along outer edge of red bar-gauge (Ref 8!)
    _add_bevel_box(
        bm, center=rg_c + rg_r * 0.034 + rg_u * 0.016 + rg_n * 0.022,
        size=(0.024, 0.026, 0.034), rot_mat=rg_rot, bevel_w=0.004, bevel_segs=2, mat_idx=1,
    )
    # Brushed silver mechanical hinge/bracket clamp above the sill gauge (Ref 8!)
    _add_bevel_box(
        bm, center=rg_c + rg_u * 0.094 + rg_n * 0.010, size=(0.104, 0.024, 0.030),
        rot_mat=rg_rot, bevel_w=0.004, bevel_segs=2, mat_idx=3, uv_rect=(0.46, 0.74, 0.0, 1.0),
    )
    # Stepped dark lower bezel trim right beneath the red bar-gauge (Ref 8 bottom-right corner!)
    _add_bevel_box(
        bm, center=rg_c - rg_u * 0.118 - rg_n * 0.006, size=(0.125, 0.042, 0.056),
        rot_mat=rg_rot, bevel_w=0.005, bevel_segs=1, mat_idx=0, uv_rect=(0.0, 1.0, 0.54, 0.80),
    )

    obj = _new_obj(
        "Snowspeeder_Rear_Gunner_Station", bm,
        [mats["dash_steel"], mats["frame_slate"], mats["red_accents"], mats["brass_valves"], mats["seat_fabric"]],
        smooth=True, auto_box_uv=False,
    )
    return obj


# ==============================================================================
# 7. TANDEM INTERIOR TUB, RIBBED SEATS, Y-HARNESS, LED SILLS & 3 BRASS VALVES (Ref 5!)
# ==============================================================================

def _build_interior_tub(mats):
    # Matches Ref 5 hero tub close-up AND Ref 4 back-to-back tandem layout:
    #   - Watertight tandem tub floor, walls, front & rear firewalls (Y = +1.04 .. -1.56)
    #   - Weathered silver-grey metallic side sill rails with glowing red/amber/blue LED strips & red buttons
    #   - 3 distinctive brass/gold-tipped cylindrical hydraulic cartridge valves per sidewall!
    #   - Ribbed slate-grey Rebel pilot seat + pale blue-grey boxy headrest (compact Z <= -0.048 for look-back!)
    #   - Detailed Y-harness shoulder straps with red shoulder latches & circular brushed metal center buckle!
    #   - Back-to-back rear gunner ribbed seat facing -Y + rear straps!
    #   - Center low-profile flight stick + twin side mini-control sticks (Ref 5!) + foot rudder pedals!
    bm = bmesh.new()
    # Materials: 0=dash_steel, 1=frame_slate, 2=seat_fabric, 3=brass_valves, 4=red_accents

    # --- A. Watertight Armored Tandem Cockpit Tub Shell (Y = +1.04 .. -1.56) ---
    # Main floor pan
    _add_bevel_box(
        bm, center=(0.0, -0.26, -0.575), size=(1.02, 2.66, 0.065),
        bevel_w=0.012, bevel_segs=1, mat_idx=1,
    )
    # Front watertight firewall below front console (Y = +1.03)
    _add_bevel_box(
        bm, center=(0.0, 1.03, -0.37), size=(1.00, 0.07, 0.44),
        bevel_w=0.010, bevel_segs=1, mat_idx=1,
    )
    # Rear watertight dark armored firewall completely sealing behind rear harpoon station (ZERO exterior leak!)
    _add_bevel_box(
        bm, center=(0.0, -1.435, -0.220), size=(0.98, 0.07, 0.74),
        bevel_w=0.008, bevel_segs=1, mat_idx=1,
    )
    _add_bevel_box(
        bm, center=(0.0, -1.520, -0.220), size=(0.98, 0.08, 0.74),
        rot_euler=(math.radians(-16.0), 0.0, 0.0), bevel_w=0.010, bevel_segs=1, mat_idx=1,
    )
    # Left & Right watertight armored inner sidewalls + structural vertical stiffener ribs
    for side in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=(side * 0.505, -0.26, -0.375), size=(0.065, 2.66, 0.44),
            rot_euler=(0.0, math.radians(side * 4.0), 0.0), bevel_w=0.010, bevel_segs=1, mat_idx=1,
        )
        for y_rib in (0.65, 0.25, -0.25, -0.75, -1.20):
            _add_bevel_box(
                bm, center=(side * 0.468, y_rib, -0.375), size=(0.026, 0.044, 0.36),
                bevel_w=0.005, bevel_segs=1, mat_idx=0, uv_rect=(0.0, 1.0, 0.0, 0.50),
            )

        # --- B. WEATHERED SILVER-GREY METALLIC SIDE SILL RAILS + GLOWING LED STRIPS & RED BUTTONS (Ref 5!) ---
        # Upper metallic sill rail running cleanly along entire cockpit edge (Y = +0.74 .. -1.36)
        _add_bevel_box(
            bm, center=(side * 0.448, -0.30, -0.188), size=(0.086, 2.12, 0.046),
            rot_euler=(0.0, math.radians(-side * 8.0), 0.0), bevel_w=0.006, bevel_segs=2,
            mat_idx=0, uv_rect=(0.0, 1.0, 0.54, 0.80),
        )
        # 6 modular recessed sill rail LED & instrument panels per side (matches Ref 5 sill craftsmanship!)
        uv_l_tub = bm.loops.layers.uv.verify()
        for pi, py in enumerate([0.52, 0.20, -0.10, -0.42, -0.76, -1.10]):
            # Recessed glowing red/amber/blue/white multi-LED strip panel mapped cleanly across the full LED row!
            led_faces = _add_bevel_box(
                bm, center=(side * 0.436, py, -0.163), size=(0.046, 0.232, 0.010),
                rot_euler=(0.0, math.radians(-side * 8.0), 0.0), bevel_w=0.002, bevel_segs=1,
                mat_idx=4, uv_rect=(0.02, 0.98, 0.46, 0.56), uv_scale=1.0,
            )
            # Exact non-wrapped UV projection onto top face so an entire crisp row of tiny colored LEDs shines!
            row_v0 = 0.472 + (pi % 3) * 0.082
            row_v1 = row_v0 + 0.068
            for lf in led_faces:
                if lf.normal.z > 0.65:
                    for lp in lf.loops:
                        co = lp.vert.co
                        tu = max(0.0, min(1.0, (co.y - (py - 0.114)) / 0.228))
                        tv = max(0.0, min(1.0, (co.x - (side * 0.436 - 0.022)) / 0.044))
                        lp[uv_l_tub].uv = (0.02 + tu * 0.96, row_v0 + tv * (row_v1 - row_v0))
            # Raised silver divider rib between panels
            _add_bevel_box(
                bm, center=(side * 0.442, py + 0.145, -0.162), size=(0.068, 0.018, 0.016),
                rot_euler=(0.0, math.radians(-side * 8.0), 0.0), bevel_w=0.002, bevel_segs=1,
                mat_idx=0, uv_rect=(0.0, 1.0, 0.54, 0.80),
            )
            # Signature recessed round crimson-red pushbutton along sill rail (Ref 5!)
            if pi in (0, 2, 4):
                bx = side * 0.442
                by = py + 0.145
                _add_cylinder(
                    bm, (bx, by, -0.166), (bx, by, -0.150),
                    0.013, 0.012, segs=24, bevel_caps=0.002, mat_idx=0, uv_rect=(0.0, 1.0, 0.54, 0.80),
                )
                _add_cylinder(
                    bm, (bx, by, -0.154), (bx, by, -0.145),
                    0.009, 0.008, segs=24, bevel_caps=0.002, mat_idx=4, uv_rect=(0.05, 0.95, 0.02, 0.42),
                )

        # Lower stepped dark panel strip directly beneath the silver sill rail (Ref 5!)
        _add_bevel_box(
            bm, center=(side * 0.432, -0.15, -0.224), size=(0.046, 1.55, 0.036),
            bevel_w=0.004, bevel_segs=1, mat_idx=1,
        )

        # --- C. 3 DISTINCTIVE BRASS/GOLD-TIPPED CYLINDRICAL HYDRAULIC CARTRIDGE VALVES PER SIDEWALL (Ref 5 HERO!) ---
        # Mounted prominently along BOTH inner sidewalls right beside the pilot seat (Y = +0.065, -0.035, -0.135)
        for vy in (0.065, -0.035, -0.135):
            # Angled inward & slightly upward out from the lower sidewall directly into view!
            p_wall = Vector((side * 0.455, vy, -0.295))
            p_tip = Vector((side * 0.340, vy + 0.015, -0.242))
            ax = (p_tip - p_wall).normalized()
            # 1. Dark gunmetal flanged mounting base block on sidewall
            _add_cylinder(bm, p_wall - ax * 0.010, p_wall + ax * 0.022, 0.022, 0.020,
                          segs=24, bevel_caps=0.0, mat_idx=1)
            # 2. Ribbed black-anodized hydraulic cartridge sleeve
            _add_cylinder(bm, p_wall + ax * 0.020, p_wall + ax * 0.064, 0.0175, 0.0175,
                          segs=24, bevel_caps=0.0, mat_idx=3, uv_rect=(0.79, 0.99, 0.0, 1.0))
            # 3. Twin machined brushed-chrome compression collar rings (Ref 5 crisp bright chrome bands!)
            _add_cylinder(bm, p_wall + ax * 0.042, p_wall + ax * 0.056, 0.0205, 0.0205,
                          segs=24, bevel_caps=0.002, mat_idx=3, uv_rect=(0.46, 0.74, 0.0, 1.0))
            _add_cylinder(bm, p_wall + ax * 0.066, p_wall + ax * 0.082, 0.0195, 0.0190,
                          segs=24, bevel_caps=0.002, mat_idx=3, uv_rect=(0.46, 0.74, 0.0, 1.0))
            # 4. SIGNATURE POLISHED ANODIZED BRASS/GOLD TAPERED VALVE NOZZLE TIP + COLLAR (Ref 5!)
            _add_cylinder(bm, p_wall + ax * 0.082, p_wall + ax * 0.104, 0.0170, 0.0145,
                          segs=24, bevel_caps=0.0, mat_idx=3, uv_rect=(0.04, 0.40, 0.0, 1.0))
            _add_cylinder(bm, p_wall + ax * 0.102, p_wall + ax * 0.122, 0.0140, 0.0075,
                          segs=24, bevel_caps=0.0030, mat_idx=3, uv_rect=(0.04, 0.40, 0.0, 1.0))

        # --- D. Forward Side Mini-Joysticks / Throttle Alcoves & Footwell Rudder Pedals (Ref 5!) ---
        # Twin side mini-sticks tucked forward on left & right walls beside seat pan
        _add_bevel_box(
            bm, center=(side * 0.375, 0.425, -0.345), size=(0.082, 0.125, 0.042),
            bevel_w=0.005, bevel_segs=1, mat_idx=1,
        )
        _add_cylinder(
            bm, (side * 0.375, 0.435, -0.328), (side * 0.370, 0.445, -0.278),
            0.014, 0.016, segs=24, bevel_caps=0.003, mat_idx=2, uv_rect=(0.76, 0.99, 0.02, 0.42),
        )
        _add_cylinder(
            bm, (side * 0.370, 0.445, -0.280), (side * 0.370, 0.445, -0.268),
            0.012, 0.010, segs=20, bevel_caps=0.002, mat_idx=4, uv_rect=(0.05, 0.95, 0.02, 0.42),
        )
        # Front pilot rudder pedals (Y = +0.76)
        _add_bevel_box(
            bm, center=(side * 0.165, 0.765, -0.465), size=(0.095, 0.026, 0.125),
            rot_euler=(math.radians(-24.0), 0.0, 0.0), bevel_w=0.004, bevel_segs=1,
            mat_idx=0, uv_rect=(0.0, 1.0, 0.0, 0.50),
        )
        # Rear gunner foot rest pedals (Y = -1.16)
        _add_bevel_box(
            bm, center=(side * 0.165, -1.165, -0.465), size=(0.095, 0.026, 0.115),
            rot_euler=(math.radians(24.0), 0.0, 0.0), bevel_w=0.004, bevel_segs=1,
            mat_idx=0, uv_rect=(0.0, 1.0, 0.0, 0.50),
        )

    # --- E. FRONT PILOT RIBBED FLIGHT SEAT, BLUE-GREY HEADREST & Y-HARNESS STRAPS (Ref 5 HERO!) ---
    # NOTE: Euler rot_x(+16 deg) tilts +Z BACKWARD toward -Y (reclining properly parallel to cushions & headrest!)
    _add_bevel_box(
        bm, center=(0.0, 0.06, -0.515), size=(0.48, 0.44, 0.055),
        rot_euler=(math.radians(5.0), 0.0, 0.0), bevel_w=0.012, bevel_segs=2,
        mat_idx=0, uv_rect=(0.0, 1.0, 0.0, 0.50),
    )
    # Reclined gunmetal seat backrest pan positioned cleanly BEHIND all 7 ribbed cushions!
    _add_bevel_box(
        bm, center=(0.0, -0.242, -0.300), size=(0.46, 0.058, 0.40),
        rot_euler=(math.radians(16.0), 0.0, 0.0), bevel_w=0.012, bevel_segs=2,
        mat_idx=0, uv_rect=(0.0, 1.0, 0.0, 0.50),
    )
    # 6 Horizontal Beveled Ribbed Seat-Pan Cushions (Ref 5 exact horizontal cushion ribs!)
    for ri in range(6):
        ry = 0.24 - ri * 0.064
        rz = -0.468 - ri * 0.005
        _add_bevel_box(
            bm, center=(0.0, ry, rz), size=(0.41, 0.054, 0.044),
            rot_euler=(math.radians(5.0), 0.0, 0.0), bevel_w=0.013, bevel_segs=1,
            mat_idx=2, uv_rect=(0.02, 0.44, 0.0, 1.0),
        )
    # 7 Horizontal Beveled Ribbed Backrest Cushions (reclining cleanly along +16 deg in FRONT of shell, Ref 5!)
    for ri in range(7):
        t_r = ri / 6.0
        rz = -0.440 + t_r * 0.305
        ry = -0.155 - t_r * 0.088
        _add_bevel_box(
            bm, center=(0.0, ry, rz), size=(0.39, 0.048, 0.045),
            rot_euler=(math.radians(16.0), 0.0, 0.0), bevel_w=0.013, bevel_segs=1,
            mat_idx=2, uv_rect=(0.02, 0.44, 0.0, 1.0),
        )
    # Contoured Side Seat Shell Rails flanking the ribbed cushions (matching +16 deg recline!)
    for side in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=(side * 0.222, -0.215, -0.295), size=(0.044, 0.105, 0.39),
            rot_euler=(math.radians(16.0), 0.0, math.radians(-side * 10.0)),
            bevel_w=0.010, bevel_segs=1, mat_idx=0, uv_rect=(0.0, 1.0, 0.0, 0.50),
        )

    # ICONIC WEATHERED PALE BLUE-GREY BOXY HEADREST (Ref 5!)
    # Compact Z_top = -0.046 so looking backward from EYE_POS (Z = +0.012) clears cleanly over top!
    _add_bevel_box(
        bm, center=(0.0, -0.278, -0.092), size=(0.245, 0.082, 0.088),
        rot_euler=(math.radians(12.0), 0.0, 0.0), bevel_w=0.014, bevel_segs=2,
        mat_idx=2, uv_rect=(0.49, 0.73, 0.0, 1.0),
    )
    # Twin crimson-red round shoulder harness anchor buttons flanking headrest base (Ref 5!)
    for side in (-1.0, 1.0):
        _add_cylinder(
            bm, (side * 0.148, -0.272, -0.114), (side * 0.148, -0.252, -0.105),
            0.013, 0.011, segs=20, bevel_caps=0.002, mat_idx=4, uv_rect=(0.05, 0.95, 0.02, 0.42),
        )

    # DETAILED Y-HARNESS SHOULDER STRAPS & CENTRAL MACHINED METAL BUCKLE (Ref 5 HERO - 100% CLEAR OF SEATBACK!)
    strap_prof = [(-0.022, -0.004), (0.022, -0.004), (0.022, 0.004), (-0.022, 0.004)]
    buckle_c = Vector((0.0, 0.012, -0.412))
    for side in (-1.0, 1.0):
        # Shoulder strap sweeping cleanly IN FRONT OF all 7 ribbed cushions down from headrest shoulders to buckle!
        sp0 = Vector((side * 0.148, -0.248, -0.105))
        sp1 = Vector((side * 0.142, -0.165, -0.185))
        sp2 = Vector((side * 0.090, -0.095, -0.315))
        sp3 = buckle_c + Vector((side * 0.018, -0.015, 0.012))
        s_pts, s_tans, s_ups = [], [], []
        for i in range(14):
            t = i / 13.0
            s_pts.append(_eval_cubic_bezier(sp0, sp1, sp2, sp3, t))
            s_tans.append(_eval_cubic_bezier_tan(sp0, sp1, sp2, sp3, t).normalized())
            s_ups.append(Vector((0.0, 0.78, 0.62)).normalized())
        _sweep_profile(bm, s_pts, s_tans, s_ups, strap_prof, mat_idx=2,
                       uv_u_scale=1.0, uv_v_scale=3.0, u_rect=(0.76, 0.99), v_rect=(0.48, 0.98))
        # Metal harness slide adjuster buckle mid-strap (Ref 5!)
        mid_st = _eval_cubic_bezier(sp0, sp1, sp2, sp3, 0.62)
        _add_bevel_box(
            bm, center=mid_st, size=(0.052, 0.016, 0.024),
            rot_euler=(math.radians(38.0), math.radians(-side * 16.0), 0.0),
            bevel_w=0.003, bevel_segs=1, mat_idx=3, uv_rect=(0.46, 0.74, 0.0, 1.0),
        )
        # Rear continuation of shoulder strap looping back over headrest toward rear gunner backrest (Ref 5!)
        rp0 = Vector((side * 0.148, -0.248, -0.105))
        rp1 = Vector((side * 0.150, -0.320, -0.090))
        rp2 = Vector((side * 0.140, -0.375, -0.145))
        rp3 = Vector((side * 0.115, -0.415, -0.250))
        r_pts, r_tans, r_ups = [], [], []
        for i in range(10):
            t = i / 9.0
            r_pts.append(_eval_cubic_bezier(rp0, rp1, rp2, rp3, t))
            r_tans.append(_eval_cubic_bezier_tan(rp0, rp1, rp2, rp3, t).normalized())
            r_ups.append(Vector((0.0, -0.60, 0.80)).normalized())
        _sweep_profile(bm, r_pts, r_tans, r_ups, strap_prof, mat_idx=2,
                       uv_u_scale=1.0, uv_v_scale=2.2, u_rect=(0.76, 0.99), v_rect=(0.48, 0.98))

    # Central Machined Circular Metal Y-Harness Release Buckle (Ref 5 centerpiece!)
    _add_cylinder(
        bm, buckle_c - Vector((0, 0.005, 0.008)), buckle_c + Vector((0, 0.008, 0.014)),
        0.030, 0.028, segs=28, bevel_caps=0.004, mat_idx=3, uv_rect=(0.46, 0.74, 0.0, 1.0),
    )
    _add_cylinder(
        bm, buckle_c + Vector((0, 0.006, 0.012)), buckle_c + Vector((0, 0.010, 0.018)),
        0.018, 0.016, segs=24, bevel_caps=0.002, mat_idx=1,
    )
    # Lower lap strap extending forward across the ribbed seat cushion (Ref 5!)
    lp0 = buckle_c + Vector((0.0, 0.018, -0.005))
    lp1 = Vector((0.0, 0.105, -0.435))
    lp2 = Vector((0.0, 0.210, -0.440))
    lp3 = Vector((0.0, 0.295, -0.450))
    l_pts, l_tans, l_ups = [], [], []
    for i in range(10):
        t = i / 9.0
        l_pts.append(_eval_cubic_bezier(lp0, lp1, lp2, lp3, t))
        l_tans.append(_eval_cubic_bezier_tan(lp0, lp1, lp2, lp3, t).normalized())
        l_ups.append(Vector((0.0, 0.0, 1.0)))
    _sweep_profile(bm, l_pts, l_tans, l_ups, strap_prof, mat_idx=2,
                   uv_u_scale=1.0, uv_v_scale=2.0, u_rect=(0.76, 0.99), v_rect=(0.48, 0.98))

    # --- F. BACK-TO-BACK REAR HARPOON GUNNER SEAT (Facing BACKWARD -Y, Ref 4 & Ref 5!) ---
    # Shared structural central back-to-back bulkhead spine between front & rear seats (Y = -0.29..-0.35)
    _add_bevel_box(
        bm, center=(0.0, -0.32, -0.31), size=(0.46, 0.095, 0.42),
        bevel_w=0.010, bevel_segs=1, mat_idx=1,
    )
    # Rear gunner ribbed seat pan (Y = -0.44..-0.80, facing -Y!)
    _add_bevel_box(
        bm, center=(0.0, -0.62, -0.515), size=(0.46, 0.40, 0.055),
        rot_euler=(math.radians(-5.0), 0.0, 0.0), bevel_w=0.010, bevel_segs=1,
        mat_idx=0, uv_rect=(0.0, 1.0, 0.0, 0.50),
    )
    for ri in range(6):
        ry = -0.46 - ri * 0.062
        rz = -0.470 - ri * 0.004
        _add_bevel_box(
            bm, center=(0.0, ry, rz), size=(0.39, 0.052, 0.042),
            rot_euler=(math.radians(-5.0), 0.0, 0.0), bevel_w=0.012, bevel_segs=1,
            mat_idx=2, uv_rect=(0.02, 0.44, 0.0, 1.0),
        )
    # Rear gunner reclined backrest ribbed cushions facing -Y (Y = -0.37..-0.45, tilted -14 deg toward +Y!)
    for ri in range(6):
        t_r = ri / 5.0
        rz = -0.435 + t_r * 0.275
        ry = -0.435 + t_r * 0.070
        _add_bevel_box(
            bm, center=(0.0, ry, rz), size=(0.38, 0.046, 0.044),
            rot_euler=(math.radians(-14.0), 0.0, 0.0), bevel_w=0.012, bevel_segs=1,
            mat_idx=2, uv_rect=(0.02, 0.44, 0.0, 1.0),
        )

    # --- G. FRONT PILOT CENTER FLIGHT CONTROL STICK (Compact below dash, Z <= -0.32!) ---
    st_b = Vector((0.0, 0.49, -0.54))
    _add_cylinder(bm, st_b, st_b + Vector((0, 0, 0.025)), 0.060, 0.048, segs=24, bevel_caps=0.004, mat_idx=1)
    _add_bezier_tube(
        bm, st_b + Vector((0, 0, 0.022)), st_b + Vector((0, 0.01, 0.065)),
        st_b + Vector((0, 0.012, 0.105)), st_b + Vector((0, 0.006, 0.145)),
        r_start=0.040, r_end=0.018, steps=10, segs=24, rib_amp=0.0035, ribs=5,
        mat_idx=2, u_rect=(0.76, 0.99), v_rect=(0.02, 0.42),
    )
    _add_bezier_tube(
        bm, (0.0, 0.496, -0.395), (0.0, 0.506, -0.365),
        (0.0, 0.494, -0.340), (0.0, 0.484, -0.315),
        r_start=0.018, r_end=0.019, steps=10, segs=24, mat_idx=2,
        u_rect=(0.76, 0.99), v_rect=(0.02, 0.42),
    )
    _add_bevel_box(
        bm, center=(0.0, 0.488, -0.310), size=(0.046, 0.048, 0.032),
        rot_euler=(math.radians(14.0), 0.0, 0.0), bevel_w=0.006, bevel_segs=2, mat_idx=1,
    )
    _add_cylinder(bm, (0.0, 0.482, -0.296), (0.0, 0.478, -0.286), 0.010, 0.008,
                  segs=20, bevel_caps=0.002, mat_idx=4, uv_rect=(0.05, 0.95, 0.02, 0.42))

    return _new_obj(
        "Snowspeeder_Interior_Tub", bm,
        [mats["dash_steel"], mats["frame_slate"], mats["seat_fabric"], mats["brass_valves"], mats["red_accents"]],
        smooth=True, auto_box_uv=False,
    )


# ==============================================================================
# 8. ICONIC T-47 WEDGE HULL, TWIN RIBBED LASER CANNONS & RADIATOR FINS (Ref 4 & Ref 7!)
# ==============================================================================

def _build_exterior_hull(mats):
    # Builds the unmistakable T-47 Snowspeeder wedge fuselage (Ref 4):
    #   - Beveled Rebel off-white/pale-grey faceted wedge wings & forked forward nose (all strictly <= -10 deg V!)
    #   - Twin heavy ribbed laser cannons flanking cockpit (root collars peek outside lower windshield corners in Ref 7!)
    #   - Louvered intake scoops behind cannon drums
    #   - 13 heavy dark-slate vertical rear radiator cooling fins + twin rear airbrake/cooling cowlings!
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.verify()

    # --- A. Forward Center Nose Wedge Deck & Dark Nose Access Panel (Y = +0.96 .. +2.05) ---
    # Strictly below -10.5 deg V so forward sightline is wide open while nose peeks cleanly below windshield sill!
    nose_st = [
        # (y, half_w_top, half_w_chine, half_w_bot, z_top, z_chine, z_bot)
        (0.96, 0.50, 0.72, 0.56, -0.175, -0.285, -0.58),
        (1.38, 0.46, 0.66, 0.50, -0.245, -0.340, -0.57),
        (1.78, 0.42, 0.58, 0.44, -0.318, -0.395, -0.56),
        (2.04, 0.34, 0.44, 0.34, -0.375, -0.435, -0.55),
    ]
    n_rings = []
    for (y, hwt, hwc, hwb, zt, zc, zb) in nose_st:
        pts_2d = [
            (0.0, zt + 0.008), (hwt, zt), (hwc, zc), (hwb, zb),
            (0.0, zb - 0.015), (-hwb, zb), (-hwc, zc), (-hwt, zt),
        ]
        n_rings.append([bm.verts.new(Vector((px, y, pz))) for (px, pz) in pts_2d])
    for si in range(len(n_rings) - 1):
        rA, rB = n_rings[si], n_rings[si + 1]
        va = si / 3.0 * 1.6
        vb = (si + 1) / 3.0 * 1.6
        for j in range(8):
            nj = (j + 1) % 8
            f = bm.faces.new((rA[j], rA[nj], rB[nj], rB[j]))
            f.material_index = 0
            u0, u1 = (0.04, 0.52)
            for lp, uv in zip(f.loops, [(u0, va), (u1, va), (u1, vb), (u0, vb)]):
                lp[uv_l].uv = uv
    f_ntip = bm.faces.new(n_rings[-1])
    f_ntip.material_index = 0
    _apply_box_uv(bm, scale=1.5, u_min=0.82, u_max=0.98, faces=[f_ntip])

    # Iconic dark recessed rectangular center nose maintenance hatch (Ref 4!)
    _add_bevel_box(
        bm, center=(0.0, 1.62, -0.285), size=(0.24, 0.46, 0.024),
        rot_euler=(math.radians(-10.0), 0.0, 0.0), bevel_w=0.005, bevel_segs=1,
        mat_idx=0, uv_rect=(0.82, 0.98, 0.0, 1.0),
    )

    # --- B. Left & Right Faceted T-47 Wedge Fuselage Wings & Forward Prongs (Ref 4!) ---
    for side in (-1.0, 1.0):
        # Tapered faceted wedge wing profile spanning from cockpit flank (X=+-0.52) out to wingtip (X=+-2.18)!
        wing_st = [
            # (x_abs, y_lead, y_trail, z_top, z_bot)
            (0.52,  2.04, -1.78, -0.178, -0.58),
            (0.86,  2.30, -1.76, -0.235, -0.56),   # Iconic forked forward nose prong tip (Ref 4!)
            (1.38,  1.05, -1.72, -0.285, -0.53),
            (1.92, -0.45, -1.66, -0.325, -0.49),
            (2.18, -1.18, -1.56, -0.355, -0.45),   # Sharp beveled T-47 outer wingtip!
        ]
        w_rings = []
        for (xa, yl, yt, zt, zb) in wing_st:
            x = side * xa
            # Beveled forward-sloping nose deck dropping smoothly toward leading edge!
            zt_lead = zt - 0.145 if xa < 1.1 else zt - 0.065
            zm_lead = 0.5 * (zt_lead + zb)
            pts_w = [
                (yl, zm_lead),
                (yl - 0.14, zt_lead),
                (0.45 * yl + 0.55 * yt, zt),
                (yt + 0.12, zt - 0.02),
                (yt, 0.5 * (zt + zb)),
                (yt + 0.10, zb),
                (yl - 0.12, zb + 0.02),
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
                # Rogue Squadron weathered livery panel on outer-mid wing deck (si == 2)!
                u0, u1 = (0.58, 0.77) if (si == 2 and j in (1, 2)) else (0.04, 0.52)
                _apply_box_uv(bm, scale=0.65, u_min=u0, u_max=u1, faces=[f])
        f_wt = bm.faces.new(w_rings[-1] if side > 0 else list(reversed(w_rings[-1])))
        f_wt.material_index = 0
        _apply_box_uv(bm, scale=1.4, u_min=0.82, u_max=0.98, faces=[f_wt])

        # Raised sloped cockpit outer sill armor cheek plates (Ref 5 exterior edge + Ref 4!)
        _add_bevel_box(
            bm, center=(side * 0.58, -0.25, -0.25), size=(0.11, 2.52, 0.18),
            rot_euler=(0.0, math.radians(-side * 12.0), 0.0), bevel_w=0.012, bevel_segs=1,
            mat_idx=0, uv_rect=(0.04, 0.52, 0.0, 1.0),
        )
        # Iconic small forward angled trapezoidal access hood on cockpit cheek (Ref 5 top-left!)
        _add_bevel_box(
            bm, center=(side * 0.61, 0.72, -0.195), size=(0.14, 0.30, 0.068),
            rot_euler=(math.radians(-14.0), math.radians(-side * 10.0), 0.0),
            bevel_w=0.008, bevel_segs=1, mat_idx=0, uv_rect=(0.04, 0.52, 0.0, 1.0),
        )

        # --- C. TWIN HEAVY RIBBED T-47 LASER CANNONS (Ref 4 & Ref 7!) ---
        # Positioned along the wedge flanks so dark ribbed root collars peek just outside bottom-left
        # and bottom-right windshield corners (Ref 7!), while barrels slope gently down & stay cleanly
        # outside +-14 deg H and below -5.5 deg V all the way to the slotted muzzle tips!
        cx_rear = side * 0.94
        cx_mid = side * 0.80
        cx_tip = side * 0.86
        cz = -0.225

        # 1. Rear stepped cylindrical cannon generator drum tucked into intake cowling (Y = -0.82..-0.12)
        _add_cylinder(
            bm, (cx_rear, -0.82, cz + 0.01), (cx_rear * 0.96, -0.18, cz + 0.01),
            0.195, 0.172, segs=24, bevel_caps=0.010, mat_idx=0, uv_rect=(0.04, 0.52, 0.0, 1.0),
        )
        # 2. Iconic multi-ribbed stepped cooling collar section (Y = -0.18..+0.68, Ref 4 & Ref 5!)
        _add_cylinder(
            bm, (cx_rear * 0.96, -0.18, cz), (cx_mid * 1.04, 0.66, cz),
            0.160, 0.118, segs=24, bevel_caps=0.0, mat_idx=0, uv_rect=(0.04, 0.52, 0.0, 1.0),
        )
        # 5 heavy protruding circumferential gunmetal cooling rib rings along collar!
        for ri in range(5):
            t_c = ri / 4.0
            ry_c = -0.08 + t_c * 0.66
            rx_c = (cx_rear * 0.96) * (1.0 - t_c) + (cx_mid * 1.04) * t_c
            rr_c = 0.168 - t_c * 0.042
            _add_cylinder(
                bm, (rx_c, ry_c - 0.022, cz), (rx_c, ry_c + 0.022, cz),
                rr_c, rr_c, segs=24, bevel_caps=0.004, mat_idx=0, uv_rect=(0.82, 0.98, 0.0, 1.0),
            )
        # 3. Bundled parallel dark coolant conduit tubes bridging collar to mid-barrel pylon (Ref 4!)
        for ki in range(6):
            ang = ki * (2.0 * math.pi / 6.0)
            off_x = math.cos(ang) * 0.078
            off_z = math.sin(ang) * 0.078
            _add_cylinder(
                bm, (cx_mid * 1.04 + off_x, 0.64, cz + off_z),
                (cx_mid + off_x * 0.85, 1.08, cz + off_z * 0.85),
                0.017, 0.015, segs=12, bevel_caps=0.0, mat_idx=0, uv_rect=(0.82, 0.98, 0.0, 1.0),
            )
        # 4. Heavy rectangular armored mid-cannon mounting pylon bridge & circular turret cap (Ref 4!)
        _add_bevel_box(
            bm, center=(side * 0.86, 1.04, cz + 0.005), size=(0.50, 0.24, 0.140),
            rot_euler=(0.0, math.radians(-side * 8.0), math.radians(-side * 10.0)),
            bevel_w=0.010, bevel_segs=1, mat_idx=0, uv_rect=(0.04, 0.52, 0.0, 1.0),
        )
        _add_cylinder(
            bm, (cx_mid, 1.04, cz + 0.055), (cx_mid, 1.04, cz + 0.105),
            0.095, 0.088, segs=24, bevel_caps=0.005, mat_idx=0, uv_rect=(0.04, 0.52, 0.0, 1.0),
        )
        # 5. Dark gunmetal ribbed barrel root collar peeking boldly into bottom-left/right corners of Ref 7 windshield!
        _add_cylinder(
            bm, (side * 0.620, 1.10, -0.178), (side * 0.715, 1.44, -0.212),
            0.108, 0.090, segs=24, bevel_caps=0.0, mat_idx=0, uv_rect=(0.82, 0.98, 0.0, 1.0),
        )
        for ri in range(3):
            t_b = ri / 2.0
            yr_b = 1.15 + t_b * 0.21
            xr_b = side * (0.635 + t_b * 0.062)
            zr_b = -0.182 - t_b * 0.022
            _add_cylinder(
                bm, (xr_b, yr_b - 0.016, zr_b), (xr_b, yr_b + 0.016, zr_b),
                0.116 - ri * 0.006, 0.116 - ri * 0.006, segs=24, bevel_caps=0.003,
                mat_idx=0, uv_rect=(0.82, 0.98, 0.0, 1.0),
            )
        # 6. Long tapered forward laser cannon barrel extending cleanly out past the nose (Y = +1.42 .. +2.92, Ref 4!)
        _add_cylinder(
            bm, (side * 0.720, 1.42, -0.225), (cx_tip, 2.62, -0.355),
            0.068, 0.048, segs=24, bevel_caps=0.006, mat_idx=0, uv_rect=(0.04, 0.52, 0.0, 1.0),
        )
        # Heavy slotted muzzle-brake shroud & emitter tip (Ref 4!)
        _add_cylinder(
            bm, (cx_tip, 2.60, -0.355), (cx_tip, 2.90, -0.382),
            0.066, 0.060, segs=24, bevel_caps=0.008, mat_idx=0, uv_rect=(0.82, 0.98, 0.0, 1.0),
        )
        _add_cylinder(
            bm, (cx_tip, 2.88, -0.382), (cx_tip, 3.00, -0.390),
            0.042, 0.034, segs=24, bevel_caps=0.004, mat_idx=0, uv_rect=(0.04, 0.52, 0.0, 1.0),
        )

        # --- D. LOUVERED FORWARD ENGINE INTAKE SCOOP & REAR AIRBRAKE FLAP COWLING (Ref 4!) ---
        # Forward intake hood right behind rear cannon drum (Y = -0.82 .. -1.35)
        _add_bevel_box(
            bm, center=(side * 0.98, -0.96, -0.145), size=(0.68, 0.44, 0.24),
            rot_euler=(math.radians(8.0), math.radians(-side * 10.0), math.radians(side * 6.0)),
            bevel_w=0.012, bevel_segs=2, mat_idx=0, uv_rect=(0.04, 0.52, 0.0, 1.0),
        )
        # Intake dark grill fins inside forward scoop face
        for fi in range(7):
            fx = side * (0.72 + fi * 0.085)
            _add_bevel_box(
                bm, center=(fx, -0.76, -0.18), size=(0.016, 0.14, 0.16),
                bevel_w=0.002, bevel_segs=1, mat_idx=0, uv_rect=(0.82, 0.98, 0.0, 1.0),
            )
        # Iconic Rear Deployed Cooling Flap / Airbrake Housing flanking rear spine (Ref 4!)
        _add_bevel_box(
            bm, center=(side * 1.15, -1.48, -0.13), size=(0.56, 0.52, 0.12),
            rot_euler=(math.radians(-16.0), math.radians(-side * 18.0), 0.0),
            bevel_w=0.010, bevel_segs=2, mat_idx=0, uv_rect=(0.04, 0.52, 0.0, 1.0),
        )
        # Dark recessed mechanical radiator core beneath airbrake flap
        _add_bevel_box(
            bm, center=(side * 1.12, -1.46, -0.24), size=(0.48, 0.46, 0.16),
            bevel_w=0.008, bevel_segs=1, mat_idx=0, uv_rect=(0.82, 0.98, 0.0, 1.0),
        )

    # --- E. REAR SPINE DECK, CIRCULAR HUB & 13 HEAVY VERTICAL RADIATOR COOLING FINS (Ref 4!) ---
    # Armored aft spine deck behind rear gunner bulkhead (Y = -1.52 .. -1.86)
    _add_bevel_box(
        bm, center=(0.0, -1.68, -0.22), size=(1.04, 0.40, 0.36),
        bevel_w=0.014, bevel_segs=2, mat_idx=0, uv_rect=(0.04, 0.52, 0.0, 1.0),
    )
    # Iconic dorsal circular sensor/vent hub on rear deck (Ref 4!)
    _add_cylinder(
        bm, (0.0, -1.66, -0.05), (0.0, -1.66, -0.015),
        0.135, 0.115, segs=28, bevel_caps=0.005, mat_idx=0, uv_rect=(0.04, 0.52, 0.0, 1.0),
    )
    _add_cylinder(
        bm, (0.0, -1.66, -0.02), (0.0, -1.66, 0.002),
        0.068, 0.058, segs=24, bevel_caps=0.004, mat_idx=0, uv_rect=(0.82, 0.98, 0.0, 1.0),
    )
    # Rear harpoon launcher barrel & gimbal base poking cleanly aft below rear window!
    _add_cylinder(
        bm, (0.0, -1.62, -0.18), (0.0, -2.18, -0.18),
        0.052, 0.036, segs=24, bevel_caps=0.005, mat_idx=0, uv_rect=(0.82, 0.98, 0.0, 1.0),
    )
    # 13 Heavy Dark-Gunmetal Vertical Rear Radiator Cooling Fins spanning aft tail (Ref 4!)
    for fi in range(13):
        fx = -0.45 + fi * (0.90 / 12.0)
        h_fin = 0.30 - abs(fx) * 0.16
        _add_bevel_box(
            bm, center=(fx, -2.02, -0.18 + h_fin * 0.12), size=(0.028, 0.42, h_fin),
            rot_euler=(math.radians(-12.0), 0.0, 0.0), bevel_w=0.004, bevel_segs=1,
            mat_idx=0, uv_rect=(0.82, 0.98, 0.0, 1.0),
        )

    return _new_obj("Snowspeeder_Exterior_Hull", bm, [mats["exterior_hull"]], smooth=True, auto_box_uv=False)


# ==============================================================================
# 9. FACETED ARMORED TRAPEZOIDAL CANOPY GLASS (Snowspeeder_Canopy_Glass)
# ==============================================================================

def _build_canopy_glass(mats):
    # ONLY mesh & material containing "canopy", "glass", or "window"!
    # Crisp flat/faceted T-47 armored panes tucked cleanly into the greenhouse frame grooves!
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.verify()

    def _add_pane(p0, p1, p2, p3):
        vs = [bm.verts.new(Vector(p)) for p in (p0, p1, p2, p3)]
        f = bm.faces.new(vs)
        f.material_index = 0
        for lp, uv in zip(f.loops, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
            lp[uv_l].uv = uv
        return f

    # 1. Wide Trapezoidal Front Windshield Pane (Ref 7!)
    _add_pane(
        (-0.460, 0.950, -0.148), (0.460, 0.950, -0.148),
        (0.350, 0.562, 0.264), (-0.350, 0.562, 0.264),
    )
    # 2. Left & Right Forward Side Window Panes (matching Ref 7 sharp A-pillar notch!)
    for side in (-1.0, 1.0):
        pts_fwd_side = [
            (side * 0.520, 0.450, -0.160),
            (side * 0.540, 0.720, -0.045),
            (side * 0.395, 0.525, 0.248),
            (side * 0.345, -0.280, 0.280),
        ]
        # Split cleanly into front triangular-trapezoidal side glass + mid side glass
        if side > 0:
            _add_pane((0.540, 0.715, -0.050), (0.522, -0.280, -0.162), (0.345, -0.280, 0.280), (0.395, 0.525, 0.248))
            _add_pane((0.522, -0.280, -0.162), (0.505, -1.180, -0.158), (0.310, -1.240, 0.270), (0.345, -0.280, 0.280))
        else:
            _add_pane((-0.522, -0.280, -0.162), (-0.540, 0.715, -0.050), (-0.395, 0.525, 0.248), (-0.345, -0.280, 0.280))
            _add_pane((-0.505, -1.180, -0.158), (-0.522, -0.280, -0.162), (-0.345, -0.280, 0.280), (-0.310, -1.240, 0.270))

    # 3. Overhead Tandem Skylight Roof Panes (front & rear bays)
    _add_pane((-0.350, 0.560, 0.268), (0.350, 0.560, 0.268), (0.342, -0.280, 0.285), (-0.342, -0.280, 0.285))
    _add_pane((-0.342, -0.280, 0.285), (0.342, -0.280, 0.285), (0.308, -1.240, 0.275), (-0.308, -1.240, 0.275))

    # 4. Rear Angled Trapezoidal Gunner Window Pane (Ref 8!)
    _add_pane(
        (0.370, -1.425, 0.145), (-0.370, -1.425, 0.145),
        (-0.305, -1.240, 0.272), (0.305, -1.240, 0.272),
    )

    return _new_obj("Snowspeeder_Canopy_Glass", bm, [mats["glass"]], smooth=False, auto_box_uv=False)


# ==============================================================================
# 10. SINGLE UNIFIED DIEGETIC HUD SCREEN MESH (Snowspeeder_Console_HUD)
# ==============================================================================

def _add_hud_quad(bm, uv_layer, center, right, up, w, h, px0, py0, px1, py1):
    # Maps exact Godot 512x512 pixel rect (px0..px1, py0..py1) upright & non-mirrored!
    # u = px / 512.0, v = 1.0 - py / 512.0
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
        py = pcy - pr * sa
        ring_uv.append((px / 512.0, 1.0 - (py / 512.0)))

    faces = []
    for k in range(segs):
        nk = (k + 1) % segs
        f = bm.faces.new((vc, ring_v[k], ring_v[nk]))
        f.material_index = 0
        f.loops[0][uv_layer].uv = (u_c, v_c)
        f.loops[1][uv_layer].uv = ring_uv[k]
        f.loops[2][uv_layer].uv = ring_uv[nk]
        faces.append(f)
    return faces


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
            _add_hud_disc(bm, uv_layer, center, right, up, rad, px0, py0, px1, py1, segs=36)
        else:
            raise ValueError(f"Unknown HUD frame kind: {kind}")

    mesh = bpy.data.meshes.new("Snowspeeder_Console_HUD")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mats["hud"])
    mesh.polygons.foreach_set("use_smooth", [False] * len(mesh.polygons))
    obj = bpy.data.objects.new("Snowspeeder_Console_HUD", mesh)
    bpy.context.collection.objects.link(obj)
    return obj


# ==============================================================================
# 11. AUTOMATED SIGHTLINE, ORIENTATION & CONTRACT AUDIT
# ==============================================================================

def _audit_cockpit(export_objs, hud_obj, hud_frames):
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
        print(f"  Mesh {obj.name:30s}: {tris:6d} tris | mats={[m.name for m in obj.data.materials]}")

    assert glass_meshes == ["Snowspeeder_Canopy_Glass"], f"Glass mesh contract failed: {glass_meshes}"
    assert glass_mats == {"Snowspeeder_Canopy_Glass"}, f"Glass mat contract failed: {glass_mats}"
    assert hud_meshes == ["Snowspeeder_Console_HUD"], f"HUD mesh contract failed: {hud_meshes}"
    assert hud_mats == {"Snowspeeder_cockpit-HUD"}, f"HUD mat contract failed: {hud_mats}"

    # Verify HUD UVs & exact viewer-facing normals (front 5 screens face EYE_POS, rear 3 screens face REAR_EYE_POS!)
    hud_uv = hud_obj.data.uv_layers.active.data
    u_vals = [d.uv.x for d in hud_uv]
    v_vals = [d.uv.y for d in hud_uv]
    for key, spec in hud_frames.items():
        center = spec[1]
        right = spec[2]
        up = spec[3]
        normal = right.cross(up).normalized()
        viewer = REAR_EYE_POS if key.startswith("REAR_") else EYE_POS
        to_viewer = (viewer - center).normalized()
        dot_v = normal.dot(to_viewer)
        assert dot_v > 0.30, f"HUD screen {key} not facing viewer cleanly! dot={dot_v:.3f}, normal={normal}"
        if key.startswith("REAR_"):
            assert right.x < 0.0, f"Rear HUD screen {key} right vector should point toward -X (viewer right), got {right}"
            assert normal.y > 0.0, f"Rear HUD screen {key} normal should face +Y, got {normal}"
        else:
            assert right.x > 0.0, f"Front HUD screen {key} right vector should point toward +X, got {right}"
            assert normal.y < 0.0, f"Front HUD screen {key} normal should face -Y, got {normal}"
    print(f"[AUDIT] HUD UVs: u=[{min(u_vals):.4f}..{max(u_vals):.4f}], v=[{min(v_vals):.4f}..{max(v_vals):.4f}] | "
          f"All 8 front+rear screens upright & viewer-facing: PASS")

    # Verify UNOBSTRUCTED COMBAT WINDOW: +-14 deg H x [-5.0..+20.0 deg] V around EYE_POS!
    violations = []
    max_center_v_below = -90.0
    min_center_v_above = 90.0
    for obj in export_objs:
        if obj.name == "Snowspeeder_Canopy_Glass":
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
            if d.y <= 0.08:
                continue
            ang_h = math.degrees(math.atan2(d.x, d.y))
            ang_v = math.degrees(math.atan2(d.z, d.y))
            if abs(ang_h) <= 14.0 and -5.0 <= ang_v <= 20.0:
                violations.append((obj.name, p, ang_h, ang_v))
            if abs(ang_h) <= 14.0 and ang_v < 0.0:
                max_center_v_below = max(max_center_v_below, ang_v)
            if abs(ang_h) <= 14.0 and ang_v > 0.0:
                min_center_v_above = min(min_center_v_above, ang_v)

    assert 32000 <= tot_tris <= 54000, f"Triangle count {tot_tris} outside target [32000..54000]!"
    assert max_center_v_below <= -5.0, f"Center lower bound intrudes above -5.0 deg: {max_center_v_below:+.2f} deg"
    assert min_center_v_above >= 20.0, f"Center upper bound intrudes below +20.0 deg: {min_center_v_above:+.2f} deg"
    print(f"[AUDIT] Total Triangles: {tot_tris} (target 32k-54k: PASS)")
    print(f"[AUDIT] Forward Center Elevation Bounds (+-14H): lower={max_center_v_below:+.2f} deg (<= -5.0: PASS), "
          f"upper={min_center_v_above:+.2f} deg (>= +20.0: PASS)")
    print(f"[AUDIT] BBox Blender (X,Y,Z): min=({bb_min.x:.3f}, {bb_min.y:.3f}, {bb_min.z:.3f}) "
          f"max=({bb_max.x:.3f}, {bb_max.y:.3f}, {bb_max.z:.3f})")
    print(f"[AUDIT] Clear Combat Window (+-14H x [-5..+20]V) opaque violations: {len(violations)}")
    if violations:
        for nm, p, ah, av in violations[:12]:
            print(f"   VIOLATION in {nm}: pos=({p.x:.3f},{p.y:.3f},{p.z:.3f}) H={ah:+.2f} deg, V={av:+.2f} deg")
        raise AssertionError(f"Opaque mesh intrudes into clear combat window ({len(violations)} samples)!")
    return tot_tris


def _verify_glb_materials_opaque_hud(glb_path):
    with open(glb_path, "rb") as f:
        magic, ver, length = struct.unpack("<4sII", f.read(12))
        assert magic == b"glTF"
        chunk_len, chunk_type = struct.unpack("<I4s", f.read(8))
        assert chunk_type == b"JSON"
        gltf = json.loads(f.read(chunk_len).decode("utf-8"))
    for m in gltf.get("materials", []):
        if m.get("name") == "Snowspeeder_cockpit-HUD":
            am = m.get("alphaMode", "OPAQUE")
            assert am == "OPAQUE", f"Snowspeeder_cockpit-HUD must be OPAQUE, got {am}!"
            print(f"[AUDIT] GLB Verified: Snowspeeder_cockpit-HUD alphaMode={am} (PASS)")
        if m.get("name") == "Snowspeeder_Canopy_Glass":
            am = m.get("alphaMode", "OPAQUE")
            print(f"[AUDIT] GLB Verified: Snowspeeder_Canopy_Glass alphaMode={am} (PASS)")


# ==============================================================================
# 12. STUDIO 6-PANEL HOTH VERIFICATION RENDER & CONTACT SHEET (2400x900)
# ==============================================================================

def _setup_lighting_and_sky():
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Punchy"
    scene.view_settings.exposure = 0.20

    # Hoth Bright Icy Daylight Atmosphere Backdrop (matches Ref 7 cold blue-white Hoth horizon!)
    world = bpy.data.worlds.new("Snowspeeder_Hoth_World")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    w_out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.25

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.34, 0.44, 0.56, 1.0)    # Hoth snowy ground bounce
    e1 = ramp.color_ramp.elements.new(0.46)
    e1.color = (0.64, 0.78, 0.90, 1.0)                              # bright icy glacier horizon
    e2 = ramp.color_ramp.elements.new(0.58)
    e2.color = (0.44, 0.64, 0.84, 1.0)                              # crisp polar blue sky
    ramp.color_ramp.elements[1].position = 0.88
    ramp.color_ramp.elements[1].color = (0.18, 0.34, 0.58, 1.0)     # upper Hoth sky
    nt.links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], w_out.inputs["Surface"])

    # Crisp Hoth low-angle polar sunlight (upper-front-left like Ref 7!)
    sun_d = bpy.data.lights.new("HothSun", type="SUN")
    sun_d.energy = 4.2
    sun_d.color = (1.0, 0.98, 0.95)
    sun_d.angle = math.radians(2.8)
    sun_o = bpy.data.objects.new("HothSun", sun_d)
    sun_o.rotation_euler = (math.radians(56.0), math.radians(18.0), math.radians(32.0))
    bpy.context.collection.objects.link(sun_o)

    # Cool glacier bounce area fill from right-overhead
    fill_d = bpy.data.lights.new("HothSkyFill", type="AREA")
    fill_d.energy = 46.0
    fill_d.color = (0.76, 0.90, 1.0)
    fill_d.size = 3.2
    fill_o = bpy.data.objects.new("HothSkyFill", fill_d)
    fill_o.location = (1.8, -0.4, 2.0)
    fill_o.rotation_euler = (math.radians(48.0), 0.0, math.radians(60.0))
    bpy.context.collection.objects.link(fill_o)

    # Front console warm-crimson instrument bounce light (subtle Ref 7 red glow on steel!)
    in_f = bpy.data.lights.new("FrontConsoleGlow", type="POINT")
    in_f.energy = 8.5
    in_f.color = (1.0, 0.42, 0.40)
    in_f.shadow_soft_size = 0.22
    in_fo = bpy.data.objects.new("FrontConsoleGlow", in_f)
    in_fo.location = (0.0, 0.50, -0.04)
    bpy.context.collection.objects.link(in_fo)

    # Mid-tub clean neutral fill so brass valves, seat ribs & Y-harness read clearly!
    in_m = bpy.data.lights.new("TubFill", type="POINT")
    in_m.energy = 14.0
    in_m.color = (0.90, 0.95, 1.0)
    in_m.shadow_soft_size = 0.30
    in_mo = bpy.data.objects.new("TubFill", in_m)
    in_mo.location = (0.0, -0.10, 0.20)
    bpy.context.collection.objects.link(in_mo)

    # Rear gunner cool icy-blue + steel fill so Ref 8 harpoon station pops crisply!
    in_r = bpy.data.lights.new("RearStationFill", type="POINT")
    in_r.energy = 16.0
    in_r.color = (0.74, 0.88, 1.0)
    in_r.shadow_soft_size = 0.26
    in_ro = bpy.data.objects.new("RearStationFill", in_r)
    in_ro.location = (0.0, -0.82, 0.14)
    bpy.context.collection.objects.link(in_ro)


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

    glass_obj = bpy.data.objects.get("Snowspeeder_Canopy_Glass")
    frame_obj = bpy.data.objects.get("Snowspeeder_Cockpit_Frame")

    panel_w, panel_h = 800, 450  # 3x2 -> 2400x900 studio verification sheet!
    scene.render.resolution_x = panel_w
    scene.render.resolution_y = panel_h
    scene.render.resolution_percentage = 100

    views = [
        # 1. Exact Godot Front Pilot POV (EYE_POS, 66 deg FOV, 16:9 - compare vs Ref 7 Battlefront!)
        ("1. FRONT PILOT POV (66 deg FOV, 16:9 + Clear Window) [vs Ref 7]",
         (0.0, 0.095, 0.012), (0.0, 5.095, 0.012), 66.0, True, True, True),
        # 2. HERO REAR HARPOON GUNNER POV looking backward (-Y) [vs Ref 8!]
        ("2. REAR HARPOON GUNNER POV (-Y Look-Back, 66 deg FOV) [vs Ref 8]",
         (0.0, -0.45, 0.04), (0.0, -2.50, -0.02), 66.0, True, True, False),
        # 3. Hero Close-Up: Front Crimson Console, Circular Scope, Twin Red Knobs & Right Grab-Bar
        ("3. HERO FRONT CONSOLE: Crimson Displays, Red Knobs & Right A-Pillar Tube",
         (0.02, 0.25, -0.02), (0.04, 0.85, -0.17), 56.0, True, True, False),
        # 4. Hero Interior Tub Close-Up: Ribbed Seat, Y-Harness, Sill LED Rails & 3 Brass Valves [vs Ref 5!]
        ("4. INTERIOR TUB CLOSE-UP: Ribbed Seat, Y-Harness, LED Sills & Brass Valves [vs Ref 5]",
         (-0.18, 0.56, 0.24), (0.06, -0.14, -0.34), 48.0, False, False, False),
        # 5. 3/4 Exterior/Cutaway Overview: T-47 Wedge, Twin Ribbed Cannons, Tandem Cockpit & Fins [vs Ref 4!]
        ("5. 3/4 OVERVIEW: T-47 Wedge Hull, Twin Ribbed Cannons & Rear Radiator Fins [vs Ref 4]",
         (-3.25, 3.65, 2.15), (0.0, 0.15, -0.22), 42.0, False, True, False),
        # 6. Top-Down Tandem Cutaway Plan View (Back-to-Back Seats, Consoles & Cannons [vs Ref 4!])
        ("6. TOP-DOWN TANDEM CUTAWAY: Front Pilot + Rear Harpoon Gunner & Cannons",
         (0.0, 0.05, 5.10), (0.0, 0.06, -0.25), 48.0, False, False, False),
    ]

    rendered_imgs = []
    font_lbl = _load_pil_font(15)
    font_sm = _load_pil_font(12)

    for idx, (title, loc, tgt, fov_v, show_glass, show_frame, draw_reticle) in enumerate(views):
        if glass_obj is not None:
            glass_obj.hide_render = not show_glass
        if frame_obj is not None:
            frame_obj.hide_render = not show_frame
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
            y_t = cy - fy * math.tan(math.radians(20.0))
            y_b = cy + fy * math.tan(math.radians(5.0))
            dr.rectangle([x_l, y_t, x_r, y_b], outline=(60, 255, 130), width=2)
            dr.text((x_l + 6, y_t + 4), "CLEAR WINDOW (+-14H, -5..+20V)", fill=(100, 255, 160), font=font_sm)
            # Center aiming reticle
            dr.ellipse([cx - 10, cy - 10, cx + 10, cy + 10], outline=(255, 200, 68), width=2)
            dr.line([(cx - 18, cy), (cx - 5, cy)], fill=(255, 200, 68), width=2)
            dr.line([(cx + 5, cy), (cx + 18, cy)], fill=(255, 200, 68), width=2)
            dr.line([(cx, cy - 18), (cx, cy - 5)], fill=(255, 200, 68), width=2)
            dr.line([(cx, cy + 5), (cx, cy + 18)], fill=(255, 200, 68), width=2)

        dr.rectangle([0, 0, panel_w, 28], fill=(10, 14, 20))
        dr.text((10, 5), title, fill=(242, 246, 255), font=font_lbl)
        rendered_imgs.append(im)

    if glass_obj is not None:
        glass_obj.hide_render = False
    if frame_obj is not None:
        frame_obj.hide_render = False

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

    print("[SNOWSPEEDER v0.24.3] Synthesizing procedural Hoth PBR textures & materials...")
    mats = _build_all_materials()

    print("[SNOWSPEEDER v0.24.3] Sculpting film-reference T-47 Tandem Cockpit + Rear Harpoon Station...")
    frame_obj = _build_cockpit_frame(mats)
    front_console_obj, hud_frames = _build_front_console(mats)
    rear_station_obj = _build_rear_gunner_station(mats, hud_frames)
    tub_obj = _build_interior_tub(mats)
    hull_obj = _build_exterior_hull(mats)
    glass_obj = _build_canopy_glass(mats)
    hud_obj = _build_hud_mesh(mats, hud_frames)

    export_objs = [
        frame_obj, front_console_obj, rear_station_obj,
        tub_obj, hull_obj, glass_obj, hud_obj,
    ]

    _audit_cockpit(export_objs, hud_obj, hud_frames)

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
    _verify_glb_materials_opaque_hud(OUT_GLB)
    glb_bytes = os.path.getsize(OUT_GLB)
    glb_mb = glb_bytes / (1024.0 * 1024.0)
    print(f"[EXPORT] Done! File size: {glb_mb:.2f} MB ({glb_bytes} bytes)")
    assert glb_mb <= 6.0, f"GLB size {glb_mb:.2f} MB exceeds 6.0 MB budget!"

    print("[HUD_RECTS] Exact 512x512 pixel rect dictionary:")
    for k, v in HUD_RECTS.items():
        print(f"  {k:18s}: {v}")

    _render_studio_contact_sheet()


if __name__ == "__main__":
    main()
