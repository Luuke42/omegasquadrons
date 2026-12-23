# ==============================================================================
# Omega Squadrons v0.23.2 - Film-Reference AAA LAAT/i Republic Gunship Cockpit
# Episode II (Attack of the Clones) + Battlefront II Tandem Bubble-Canopy Rig
#
# Built for Blender 5.3.1 -> Packed GLB for Godot 4 (cockpits/laat.glb)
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

OUT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\cockpits\laat.glb"
OUT_STUDIO = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0232_laat_cockpit_studio.png"
)

TEX_DIR = os.path.join(tempfile.gettempdir(), "laat_cockpit_v0232_tex")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(os.path.dirname(OUT_STUDIO), exist_ok=True)


# ==============================================================================
# 1. PROCEDURAL 2K / 1K PBR TEXTURE SYNTHESIS (NumPy + PIL)
# ==============================================================================

def _fbm_noise(h, w, octaves=5, seed=42, tileable=True):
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
    # Sobel-like tangent-space normal map (OpenGL +Y up convention for glTF/Godot)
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


def _save_tex(arr_u8, filename, is_png=False):
    path = os.path.join(TEX_DIR, filename)
    im = Image.fromarray(arr_u8)
    if is_png:
        im.save(path, format="PNG", optimize=True)
    else:
        im.save(path, format="JPEG", quality=92, subsampling=0)
    return path


def _gen_gunmetal_2k():
    # 2048x2048 weathered dark brushed gunmetal steel with armor seams, rivets & edge wear
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=101)
    n2 = _fbm_noise(S, S, 4, seed=202)
    # Directional fine brushed metal streaks
    rng = np.random.default_rng(103)
    brush_row = rng.normal(0.0, 1.0, (S, 64)).astype(np.float32)
    brush = np.asarray(
        Image.fromarray(np.clip(brush_row * 45 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    # Panel seams & rivets mask
    panel_im = Image.new("L", (S, S), 180)
    draw = ImageDraw.Draw(panel_im)
    edge_im = Image.new("L", (S, S), 0)
    edraw = ImageDraw.Draw(edge_im)
    rivet_im = Image.new("L", (S, S), 128)
    rdraw = ImageDraw.Draw(rivet_im)

    step = 256
    for x in range(0, S, step):
        draw.line([(x, 0), (x, S)], fill=40, width=5)
        edraw.line([(x + 4, 0), (x + 4, S)], fill=180, width=4)
        edraw.line([(x - 4, 0), (x - 4, S)], fill=150, width=3)
    for y in range(0, S, step):
        draw.line([(0, y), (S, y)], fill=40, width=5)
        edraw.line([(0, y + 4), (S, y + 4)], fill=170, width=4)
    # Cross sub-seams
    for y in range(128, S, 512):
        for x in range(0, S, 512):
            draw.line([(x + 12, y), (x + 244, y)], fill=70, width=3)
    # Countersunk rivets along seams
    for gy in range(0, S, step):
        for gx in range(0, S, step):
            for k in range(28, step - 16, 44):
                for (rx, ry) in [(gx + k, gy + 16), (gx + k, gy + step - 16),
                                 (gx + 16, gy + k), (gx + step - 16, gy + k)]:
                    if 0 <= rx < S and 0 <= ry < S:
                        rdraw.ellipse([rx - 5, ry - 5, rx + 5, ry + 5], fill=48)
                        rdraw.ellipse([rx - 3, ry - 3, rx + 3, ry + 3], fill=210)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.8)), dtype=np.float32) / 255.0
    rivet = np.asarray(rivet_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0

    # Edge wear highlights where noise intersects seam edges (subtle dark gunmetal cinema finish!)
    wear = np.clip(edge * (0.25 + 1.10 * np.clip(n2 - 0.44, 0.0, 1.0)), 0.0, 1.0)
    grime = np.clip((n1 - 0.42) * 1.8, 0.0, 1.0)

    base_r = 34.0 + n1 * 14.0 + brush * 10.0 - grime * 11.0 + wear * 52.0
    base_g = 36.0 + n1 * 14.0 + brush * 10.0 - grime * 12.0 + wear * 54.0
    base_b = 40.0 + n1 * 15.0 + brush * 11.0 - grime * 13.0 + wear * 58.0
    # Warm Geonosis dust & AO darkening baked directly into crevices
    seam_dark = np.clip((0.72 - panel) * 2.2, 0.0, 1.0)
    ao = np.clip(0.58 + panel * 0.42 - grime * 0.14, 0.28, 1.0)
    ao_bake = 0.72 + 0.28 * ao
    base_r = (base_r * (1.0 - seam_dark * 0.55) + seam_dark * 18.0) * ao_bake
    base_g = (base_g * (1.0 - seam_dark * 0.58) + seam_dark * 15.0) * ao_bake
    base_b = (base_b * (1.0 - seam_dark * 0.62) + seam_dark * 12.0) * ao_bake

    albedo = np.stack([
        np.clip(base_r, 10, 185),
        np.clip(base_g, 10, 188),
        np.clip(base_b, 12, 196),
    ], axis=-1).astype(np.uint8)

    # Height for normal map (resize to 1024 for compact lossless PNG normal)
    height = panel * 0.55 + (rivet - 0.5) * 0.42 + brush * 0.06 + n2 * 0.10
    h_1k = np.asarray(
        Image.fromarray(np.clip(height * 255.0, 0, 255).astype(np.uint8)).resize((1024, 1024), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    normal = _height_to_normal(h_1k, strength=2.6)

    rough = np.clip(0.46 + grime * 0.22 - wear * 0.16 + brush * 0.05, 0.28, 0.84)
    metal = np.clip(0.76 - grime * 0.28 + wear * 0.14, 0.28, 0.94)
    orm = np.stack([
        (ao * 255.0).astype(np.uint8),
        (rough * 255.0).astype(np.uint8),
        (metal * 255.0).astype(np.uint8),
    ], axis=-1)
    orm_1k = np.asarray(Image.fromarray(orm).resize((1024, 1024), Image.BILINEAR))

    return {
        "albedo": _save_tex(albedo, "laat_gunmetal_albedo.jpg"),
        "normal": _save_tex(normal, "laat_gunmetal_normal.png", is_png=True),
        "orm": _save_tex(orm_1k, "laat_gunmetal_orm.jpg"),
    }


def _gen_console_dark_1k():
    # 1024x1024 dark slate powder-coat console + backlit switch atlas in top band (v_bl = 0.72..1.0 -> py = 0..286)
    S = 1024
    n1 = _fbm_noise(S, S, 5, seed=301)
    rng = np.random.default_rng(302)
    pebble = rng.normal(0.0, 1.0, (S, S)).astype(np.float32) * 0.04

    base = 30.0 + n1 * 16.0 + pebble * 55.0
    albedo = np.stack([
        np.clip(base * 0.96, 12, 95),
        np.clip(base * 1.00, 12, 98),
        np.clip(base * 1.08, 14, 108),
    ], axis=-1).astype(np.uint8)
    emissive = np.zeros((S, S, 3), dtype=np.uint8)
    height = 0.55 + n1 * 0.15 + pebble * 0.4

    alb_im = Image.fromarray(albedo)
    emi_im = Image.fromarray(emissive)
    h_im = Image.fromarray(np.clip(height * 255.0, 0, 255).astype(np.uint8))
    ad = ImageDraw.Draw(alb_im)
    ed = ImageDraw.Draw(emi_im)
    hd = ImageDraw.Draw(h_im)

    # Lower 72% (py = 290..1024): recessed dark avionics panels & bolt strips
    for y in range(320, S, 128):
        ad.line([(0, y), (S, y)], fill=(18, 20, 24), width=3)
        hd.line([(0, y), (S, y)], fill=40, width=3)
    for x in range(0, S, 128):
        ad.line([(x, 290), (x, S)], fill=(18, 20, 24), width=3)
        hd.line([(x, 290), (x, S)], fill=40, width=3)
    # Brushed steel fastener strip band (py = 292..340)
    ad.rectangle([0, 292, S, 336], fill=(92, 96, 102))
    hd.rectangle([0, 292, S, 336], fill=215)
    for x in range(20, S, 42):
        ad.ellipse([x - 7, 307, x + 7, 321], fill=(44, 48, 52), outline=(145, 150, 158))
        hd.ellipse([x - 7, 307, x + 7, 321], fill=75)

    # Top 28% (py = 0..286 -> Blender UV v = 0.72..1.0): glowing tactical switch & indicator rows!
    ad.rectangle([0, 0, S, 286], fill=(22, 24, 28))
    hd.rectangle([0, 0, S, 286], fill=115)
    palette = [
        (255, 150, 35),   # Republic amber
        (255, 58, 36),    # Tactical crimson
        (60, 238, 110),   # Status green
        (72, 214, 255),   # Cyan telemetry
        (255, 224, 140),  # Warm white-gold
    ]
    rows = 5
    cols = 16
    for r in range(rows):
        for c in range(cols):
            x0 = 14 + c * 62
            y0 = 16 + r * 54
            x1 = x0 + 44
            y1 = y0 + 34
            ad.rectangle([x0 - 3, y0 - 3, x1 + 3, y1 + 3], fill=(14, 16, 20), outline=(66, 70, 78))
            hd.rectangle([x0, y0, x1, y1], fill=220)
            idx = (r * 7 + c * 3) % 9
            if idx < 5:
                col = palette[idx]
                ad.rectangle([x0 + 3, y0 + 3, x1 - 3, y1 - 3], fill=col)
                ed.rectangle([x0 + 3, y0 + 3, x1 - 3, y1 - 3], fill=col)
            else:
                ad.rectangle([x0 + 3, y0 + 3, x1 - 3, y1 - 3], fill=(42, 46, 52))

    alb_arr = np.asarray(alb_im, dtype=np.uint8)
    emi_arr = np.asarray(emi_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.uint8)
    h_arr = np.asarray(h_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    normal = _height_to_normal(h_arr, strength=2.4)

    ao = np.full((S, S), 220, dtype=np.uint8)
    rough = np.clip((0.56 + n1 * 0.16) * 255.0, 75, 220).astype(np.uint8)
    rough[:288, :] = 62  # glossy backlit switch caps
    metal = np.full((S, S), 86, dtype=np.uint8)
    metal[290:338, :] = 210  # brushed steel strip
    metal[:288, :] = 25
    orm = np.stack([ao, rough, metal], axis=-1)

    return {
        "albedo": _save_tex(alb_arr, "laat_console_albedo.jpg"),
        "normal": _save_tex(normal, "laat_console_normal.png", is_png=True),
        "orm": _save_tex(orm, "laat_console_orm.jpg"),
        "emissive": _save_tex(emi_arr, "laat_console_emissive.jpg"),
    }


def _gen_coaming_burgundy_1k():
    # Episode II deep weathered dark Republic oxblood-burgundy/maroon-brown forward bubble rim (Ref 2!)
    S = 1024
    n1 = _fbm_noise(S, S, 5, seed=401)
    n2 = _fbm_noise(S, S, 4, seed=402)
    wear = np.clip((n2 - 0.62) * 2.4, 0.0, 1.0)
    scuff = np.clip((n1 - 0.40) * 1.5, 0.0, 1.0)

    r = 66.0 + n1 * 18.0 - scuff * 18.0 + wear * 36.0
    g = 24.0 + n1 * 10.0 - scuff * 10.0 + wear * 28.0
    b = 22.0 + n1 * 9.0 - scuff * 9.0 + wear * 26.0
    albedo = np.stack([np.clip(r, 16, 150), np.clip(g, 10, 115), np.clip(b, 10, 110)], axis=-1).astype(np.uint8)

    h = 0.55 + n1 * 0.20 - wear * 0.15
    normal = _height_to_normal(h, strength=2.0)

    ao = np.clip((0.76 + n1 * 0.24) * 255.0, 120, 255).astype(np.uint8)
    rough = np.clip((0.54 + scuff * 0.22 - wear * 0.16) * 255.0, 65, 230).astype(np.uint8)
    metal = np.clip((0.20 + wear * 0.52) * 255.0, 20, 210).astype(np.uint8)
    orm = np.stack([ao, rough, metal], axis=-1)

    return {
        "albedo": _save_tex(albedo, "laat_burgundy_albedo.jpg"),
        "normal": _save_tex(normal, "laat_burgundy_normal.png", is_png=True),
        "orm": _save_tex(orm, "laat_burgundy_orm.jpg"),
    }


def _gen_seat_leather_1k():
    # Matte dark charcoal padded armored co-pilot seat (Ref 1!)
    S = 1024
    n1 = _fbm_noise(S, S, 5, seed=501)
    rng = np.random.default_rng(502)
    grain = rng.normal(0.0, 1.0, (S, S)).astype(np.float32) * 0.06
    yy = np.linspace(0, 1, S, dtype=np.float32)[:, None]
    # Subtle padded horizontal channel bolsters
    rib = np.broadcast_to(np.abs(np.sin(yy * math.pi * 8.0)) ** 0.45, (S, S))

    base = 24.0 + n1 * 14.0 + rib * 8.0 + grain * 35.0
    albedo = np.stack([
        np.clip(base * 0.98, 12, 68),
        np.clip(base * 1.00, 12, 70),
        np.clip(base * 1.05, 14, 74),
    ], axis=-1).astype(np.uint8)

    h = rib * 0.45 + n1 * 0.25 + grain * 0.5
    normal = _height_to_normal(h, strength=2.8)
    ao = np.clip((0.60 + rib * 0.40) * 255.0, 100, 255).astype(np.uint8)
    rough = np.clip((0.78 + n1 * 0.14) * 255.0, 165, 245).astype(np.uint8)
    metal = np.full((S, S), 10, dtype=np.uint8)
    orm = np.stack([ao, rough, metal], axis=-1)

    return {
        "albedo": _save_tex(albedo, "laat_seat_albedo.jpg"),
        "normal": _save_tex(normal, "laat_seat_normal.png", is_png=True),
        "orm": _save_tex(orm, "laat_seat_orm.jpg"),
    }


def _draw_republic_cog(draw, cx, cy, rx, ry, col, bg_col):
    # Authentic Galactic Republic 8-spoked Open Circle / Cog emblem with spherical aspect compensation (rx, ry)!
    w_out = max(4, int(ry * 0.13))
    draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], outline=col, width=w_out)
    # 8 radial wedge spokes
    for k in range(8):
        ang = k * (2.0 * math.pi / 8.0)
        a1 = ang - 0.17
        a2 = ang + 0.17
        p0 = (cx + math.cos(a1) * rx * 0.34, cy + math.sin(a1) * ry * 0.34)
        p1 = (cx + math.cos(a1) * rx * 0.80, cy + math.sin(a1) * ry * 0.80)
        p2 = (cx + math.cos(a2) * rx * 0.80, cy + math.sin(a2) * ry * 0.80)
        p3 = (cx + math.cos(a2) * rx * 0.34, cy + math.sin(a2) * ry * 0.34)
        draw.polygon([p0, p1, p2, p3], fill=col)
    # Inner dark hub ring + open circle center
    draw.ellipse([cx - rx * 0.38, cy - ry * 0.38, cx + rx * 0.38, cy + ry * 0.38], fill=col)
    draw.ellipse([cx - rx * 0.22, cy - ry * 0.22, cx + rx * 0.22, cy + ry * 0.22], fill=bg_col)
    # Outer cog rim notches
    for k in range(8):
        ang = (k + 0.5) * (2.0 * math.pi / 8.0)
        x0 = cx + math.cos(ang) * rx * 0.82
        y0 = cy + math.sin(ang) * ry * 0.82
        x1 = cx + math.cos(ang) * rx * 1.06
        y1 = cy + math.sin(ang) * ry * 1.06
        draw.line([(x0, y0), (x1, y1)], fill=bg_col, width=max(4, int(ry * 0.11)))


def _gen_clone_helmet_2k():
    # 2048x2048 Custom Spherical-Projected Phase I Clone Gunship Pilot Helmet Texture
    # Combines Episode II (Ref 2: bold weathered yellow crest stripe, dark-grey cheek/temple dome panels,
    # crisp Republic 8-spoked Open Circle cog emblem) + Battlefront II (Ref 1: weathered blue-teal & olive-yellow
    # rear crown streaks above recessed rear breather manifold)!
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=601)
    n2 = _fbm_noise(S, S, 4, seed=602)
    rng = np.random.default_rng(603)
    vstreak = rng.normal(0.0, 1.0, (48, S)).astype(np.float32)
    vstreak = np.asarray(
        Image.fromarray(np.clip(vstreak * 65 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0

    # Base weathered Republic off-white plastoid
    albedo = np.zeros((S, S, 3), dtype=np.float32)
    albedo[:, :, 0] = 214.0 - n1 * 20.0 - (1.0 - n2) * 14.0
    albedo[:, :, 1] = 211.0 - n1 * 21.0 - (1.0 - n2) * 14.0
    albedo[:, :, 2] = 203.0 - n1 * 22.0 - (1.0 - n2) * 12.0

    u = np.linspace(0.0, 1.0, S, dtype=np.float32)[None, :]
    py_n = np.linspace(0.0, 1.0, S, dtype=np.float32)[:, None]

    theta = py_n * math.pi * 0.92
    phi = (u - 0.5) * 2.0 * math.pi  # 0 = front (+Y), +-pi = back (-Y), -pi/2 = right (+X), +pi/2 = left (-X)
    lat_x = np.abs(np.sin(theta) * np.sin(phi))
    fwd_y = np.sin(theta) * np.cos(phi)
    up_z = np.cos(theta)

    # Smooth feather helper for realistic painted transitions instead of sharp digital blocks!
    def _smoothstep(e0, e1, val):
        t = np.clip((val - e0) / (e1 - e0 + 1e-6), 0.0, 1.0)
        return t * t * (3.0 - 2.0 * t)

    wear_chips = np.clip((n2 * 0.55 + vstreak * 0.45 - 0.54) * 3.4, 0.0, 1.0)

    # 1. Iconic Bold Weathered YELLOW Dorsal Crest Stripe (Ref 2 + Ref 1!)
    y_lat = 1.0 - _smoothstep(0.17, 0.24, lat_x)
    y_up = _smoothstep(0.24, 0.34, up_z)
    y_back = _smoothstep(-0.88, -0.74, fwd_y)
    y_alpha = y_lat * y_up * y_back * (0.94 - wear_chips * 0.42)

    # 2. Weathered Pale Blue-Teal / Slate-Grey Rear Crown Flanks (harmonizing Ref 1 Battlefront II rear dome!)
    rt_lat = _smoothstep(0.16, 0.26, lat_x) * (1.0 - _smoothstep(0.54, 0.64, lat_x))
    rt_back = _smoothstep(-0.15, -0.42, fwd_y)
    rt_up = _smoothstep(0.32, 0.46, up_z)
    rt_alpha = rt_lat * rt_back * rt_up * (0.76 - wear_chips * 0.44)

    # 3. Dark-Grey Sculpted Rear-Temple Dome Panels (Episode II Ref 2!)
    tg_lat = _smoothstep(0.42, 0.52, lat_x)
    tg_fwd = (1.0 - _smoothstep(0.05, 0.16, fwd_y)) * _smoothstep(-0.80, -0.64, fwd_y)
    tg_up = _smoothstep(0.20, 0.30, up_z) * (1.0 - _smoothstep(0.76, 0.86, up_z))
    tg_alpha = tg_lat * tg_fwd * tg_up * (0.86 - wear_chips * 0.28)

    # Apply yellow crest (authentic weathered Episode II ochre-yellow)
    albedo[:, :, 0] = albedo[:, :, 0] * (1.0 - y_alpha) + (202.0 - n1 * 28.0 - vstreak * 22.0) * y_alpha
    albedo[:, :, 1] = albedo[:, :, 1] * (1.0 - y_alpha) + (170.0 - n1 * 28.0 - vstreak * 22.0) * y_alpha
    albedo[:, :, 2] = albedo[:, :, 2] * (1.0 - y_alpha) + (48.0 - n1 * 16.0) * y_alpha

    # Apply pale weathered blue-teal rear crown accents (Ref 1 signature!)
    albedo[:, :, 0] = albedo[:, :, 0] * (1.0 - rt_alpha) + (112.0 - n1 * 22.0 + vstreak * 18.0) * rt_alpha
    albedo[:, :, 1] = albedo[:, :, 1] * (1.0 - rt_alpha) + (146.0 - n1 * 20.0 + vstreak * 18.0) * rt_alpha
    albedo[:, :, 2] = albedo[:, :, 2] * (1.0 - rt_alpha) + (162.0 - n1 * 18.0 + vstreak * 18.0) * rt_alpha

    # Apply dark-grey temple side dome panels (Ref 2!)
    albedo[:, :, 0] = albedo[:, :, 0] * (1.0 - tg_alpha) + (66.0 - n1 * 14.0) * tg_alpha
    albedo[:, :, 1] = albedo[:, :, 1] * (1.0 - tg_alpha) + (68.0 - n1 * 14.0) * tg_alpha
    albedo[:, :, 2] = albedo[:, :, 2] * (1.0 - tg_alpha) + (72.0 - n1 * 14.0) * tg_alpha

    # 4. Dark Recessed Rear Breather Pocket Background Shading
    rear_pocket = (fwd_y < -0.76) & (lat_x < 0.56) & (up_z > -0.26) & (up_z < 0.28)
    rp_alpha = rear_pocket.astype(np.float32) * 0.88
    albedo[:, :, 0] = albedo[:, :, 0] * (1.0 - rp_alpha) + 34.0 * rp_alpha
    albedo[:, :, 1] = albedo[:, :, 1] * (1.0 - rp_alpha) + 36.0 * rp_alpha
    albedo[:, :, 2] = albedo[:, :, 2] * (1.0 - rp_alpha) + 40.0 * rp_alpha

    # 5. Crisp Jet-Black T-Visor Face Region (front u ~ 0.5)
    visor_h = (fwd_y > 0.68) & (lat_x < 0.48) & (up_z > 0.03) & (up_z < 0.21)
    visor_v = (fwd_y > 0.74) & (lat_x < 0.095) & (up_z > -0.36) & (up_z < 0.16)
    visor_mask = visor_h | visor_v
    albedo[visor_mask] = np.array([10.0, 12.0, 16.0], dtype=np.float32)

    # 6. Warm Geonosis Dust & Crevice Weathering along lower neck skirt
    skirt_dust = np.clip((py_n - 0.74) * 3.8, 0.0, 1.0) * n1 * 0.46
    albedo[:, :, 0] = albedo[:, :, 0] * (1.0 - skirt_dust) + 144.0 * skirt_dust
    albedo[:, :, 1] = albedo[:, :, 1] * (1.0 - skirt_dust) + 110.0 * skirt_dust
    albedo[:, :, 2] = albedo[:, :, 2] * (1.0 - skirt_dust) + 86.0 * skirt_dust

    alb_im = Image.fromarray(np.clip(albedo, 0, 255).astype(np.uint8))
    draw = ImageDraw.Draw(alb_im)

    # Paint BOLD, spherical-aspect-compensated Galactic Republic 8-Spoked Open Circle Cog Emblems on BOTH temples (Ref 2!)
    cog_py = int(S * 0.30)
    cog_ry = 124
    cog_rx = 66
    for cog_u in (0.34, 0.66):
        cx = int(S * cog_u)
        draw.ellipse([cx - cog_rx - 14, cog_py - cog_ry - 22, cx + cog_rx + 14, cog_py + cog_ry + 22], fill=(202, 198, 188))
        _draw_republic_cog(draw, cx, cog_py, cog_rx, cog_ry, col=(42, 38, 30), bg_col=(200, 196, 186))

    # Crisp dark cheek/brow panel seam trim lines (Ref 2!)
    brow_y = int(S * 0.41)
    draw.line([(int(S * 0.20), brow_y), (int(S * 0.80), brow_y)], fill=(34, 36, 40), width=7)
    for cx_u in (0.28, 0.72):
        cx = int(S * cx_u)
        draw.line([(cx, int(S * 0.42)), (cx, int(S * 0.78))], fill=(38, 40, 44), width=8)
    draw.line([(0, int(S * 0.74)), (int(S * 0.24), int(S * 0.74))], fill=(52, 54, 60), width=6)
    draw.line([(int(S * 0.76), int(S * 0.74)), (S, int(S * 0.74))], fill=(52, 54, 60), width=6)

    alb_u8 = np.asarray(alb_im, dtype=np.uint8)
    scuff_ov = np.clip((n2 - 0.68) * 1.8, 0.0, 0.24)[:, :, None]
    alb_u8 = np.clip(alb_u8.astype(np.float32) * (1.0 - scuff_ov) + 170.0 * scuff_ov, 0, 255).astype(np.uint8)

    h = 0.55 + n1 * 0.08 - (visor_mask.astype(np.float32) * 0.32) - (rear_pocket.astype(np.float32) * 0.28)
    h_1k = np.asarray(
        Image.fromarray(np.clip(h * 255.0, 0, 255).astype(np.uint8)).resize((1024, 1024), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    normal = _height_to_normal(h_1k, strength=2.4)

    ao = np.clip(0.84 + n1 * 0.16 - rear_pocket.astype(np.float32) * 0.35, 0.35, 1.0)
    rough = np.clip(0.34 + n1 * 0.14 + wear_chips * 0.16 + skirt_dust * 0.28, 0.18, 0.78)
    rough[visor_mask] = 0.06
    metal = np.full((S, S), 0.05, dtype=np.float32)
    metal[visor_mask] = 0.18
    metal[rear_pocket] = 0.38
    orm = np.stack([
        (ao * 255.0).astype(np.uint8),
        (rough * 255.0).astype(np.uint8),
        (metal * 255.0).astype(np.uint8),
    ], axis=-1)
    orm_1k = np.asarray(Image.fromarray(orm).resize((1024, 1024), Image.BILINEAR))

    return {
        "albedo": _save_tex(alb_u8, "laat_helmet_albedo.jpg"),
        "normal": _save_tex(normal, "laat_helmet_normal.png", is_png=True),
        "orm": _save_tex(orm_1k, "laat_helmet_orm.jpg"),
    }


def _gen_clone_armor_1k():
    # Two clean horizontal halves:
    # u in [0.0..0.5]: Weathered white Republic plastoid armor (shoulders, arms, torso)
    # u in [0.5..1.0]: Matte black ribbed body-glove undersuit fabric
    S = 1024
    n1 = _fbm_noise(S, S, 5, seed=701)
    n2 = _fbm_noise(S, S, 4, seed=702)
    yy = np.linspace(0, 1, S, dtype=np.float32)[:, None]

    albedo = np.zeros((S, S, 3), dtype=np.float32)
    rough = np.zeros((S, S), dtype=np.float32)
    metal = np.zeros((S, S), dtype=np.float32)
    height = np.full((S, S), 0.55, dtype=np.float32)

    # Left half: White weathered plastoid
    half = S // 2
    scuff = np.clip((n2 - 0.58) * 2.2, 0.0, 1.0)
    albedo[:, :half, 0] = 216.0 - n1[:, :half] * 20.0 - scuff[:, :half] * 42.0
    albedo[:, :half, 1] = 214.0 - n1[:, :half] * 21.0 - scuff[:, :half] * 44.0
    albedo[:, :half, 2] = 208.0 - n1[:, :half] * 22.0 - scuff[:, :half] * 48.0
    rough[:, :half] = 0.34 + n1[:, :half] * 0.14 + scuff[:, :half] * 0.24
    metal[:, :half] = 0.05
    height[:, :half] = 0.60 + n1[:, :half] * 0.10

    # Right half: Matte black ribbed undersuit
    rib = 0.5 + 0.5 * np.sin(yy * math.pi * 64.0)
    albedo[:, half:, 0] = 20.0 + rib * 12.0 + n1[:, half:] * 8.0
    albedo[:, half:, 1] = 21.0 + rib * 12.0 + n1[:, half:] * 8.0
    albedo[:, half:, 2] = 24.0 + rib * 13.0 + n1[:, half:] * 8.0
    rough[:, half:] = 0.84 + n1[:, half:] * 0.10
    metal[:, half:] = 0.03
    height[:, half:] = 0.35 + rib * 0.45

    alb_im = Image.fromarray(np.clip(albedo, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(alb_im)
    # Subtle armor seam lines on white half
    for y in (256, 512, 768):
        d.line([(0, y), (half - 2, y)], fill=(120, 118, 114), width=3)
    alb_u8 = np.asarray(alb_im, dtype=np.uint8)
    normal = _height_to_normal(height, strength=3.0)
    ao = np.clip((0.78 + height * 0.22) * 255.0, 120, 255).astype(np.uint8)
    orm = np.stack([ao, (np.clip(rough, 0.1, 0.96) * 255.0).astype(np.uint8), (metal * 255.0).astype(np.uint8)], axis=-1)

    return {
        "albedo": _save_tex(alb_u8, "laat_armor_albedo.jpg"),
        "normal": _save_tex(normal, "laat_armor_normal.png", is_png=True),
        "orm": _save_tex(orm, "laat_armor_orm.jpg"),
    }


def _gen_clone_hoses_1k():
    # u in [0.0..0.75]: Corrugated dark charcoal-black ribbed rubber oxygen hoses (Ref 1 + Ref 2!)
    # u in [0.75..1.0]: Brushed steel/gunmetal ribbed hose sockets & breather canister
    S = 1024
    n1 = _fbm_noise(S, S, 4, seed=801)
    yy = np.linspace(0, 1, S, dtype=np.float32)[:, None]
    rib = 0.5 + 0.5 * np.sin(yy * math.pi * 88.0)

    albedo = np.zeros((S, S, 3), dtype=np.float32)
    rough = np.zeros((S, S), dtype=np.float32)
    metal = np.zeros((S, S), dtype=np.float32)
    height = np.zeros((S, S), dtype=np.float32)

    split = int(S * 0.75)
    # Deep matte-sheen BLACK corrugated rubberized oxygen hose (Episode II Ref 2 + Battlefront II Ref 1!)
    base_h = 18.0 + rib * 18.0 + n1[:, :split] * 7.0
    albedo[:, :split, 0] = base_h * 0.96
    albedo[:, :split, 1] = base_h * 1.00
    albedo[:, :split, 2] = base_h * 1.06
    rough[:, :split] = 0.56 - rib * 0.14 + n1[:, :split] * 0.10
    metal[:, :split] = 0.12
    height[:, :split] = 0.18 + rib * 0.72

    # Machined gunmetal coupler / canister zone
    rib_m = 0.5 + 0.5 * np.sin(yy * math.pi * 32.0)
    base_m = 104.0 + rib_m * 30.0 + n1[:, split:] * 18.0
    albedo[:, split:, 0] = base_m * 0.98
    albedo[:, split:, 1] = base_m * 1.00
    albedo[:, split:, 2] = base_m * 1.04
    rough[:, split:] = 0.34 + n1[:, split:] * 0.12
    metal[:, split:] = 0.84
    height[:, split:] = 0.30 + rib_m * 0.50

    normal = _height_to_normal(height, strength=3.8)
    ao = np.clip((0.52 + height * 0.48) * 255.0, 90, 255).astype(np.uint8)
    orm = np.stack([ao, (np.clip(rough, 0.15, 0.90) * 255.0).astype(np.uint8), (metal * 255.0).astype(np.uint8)], axis=-1)

    return {
        "albedo": _save_tex(np.clip(albedo, 0, 255).astype(np.uint8), "laat_hoses_albedo.jpg"),
        "normal": _save_tex(normal, "laat_hoses_normal.png", is_png=True),
        "orm": _save_tex(orm, "laat_hoses_orm.jpg"),
    }


def _gen_hull_exterior_1k():
    # Republic LAAT/i cream off-white exterior nose armor (u < 0.55) + Republic crimson livery stripe (u >= 0.55)
    S = 1024
    n1 = _fbm_noise(S, S, 5, seed=901)
    n2 = _fbm_noise(S, S, 4, seed=902)
    wear = np.clip((n2 - 0.58) * 2.5, 0.0, 1.0)
    split = int(S * 0.55)

    albedo = np.zeros((S, S, 3), dtype=np.float32)
    # Republic cream-white hull
    albedo[:, :split, 0] = 212.0 - n1[:, :split] * 24.0 - wear[:, :split] * 36.0
    albedo[:, :split, 1] = 204.0 - n1[:, :split] * 26.0 - wear[:, :split] * 38.0
    albedo[:, :split, 2] = 188.0 - n1[:, :split] * 28.0 - wear[:, :split] * 40.0
    # Republic crimson nose stripe
    albedo[:, split:, 0] = 142.0 - n1[:, split:] * 24.0 + wear[:, split:] * 36.0
    albedo[:, split:, 1] = 36.0 - n1[:, split:] * 10.0 + wear[:, split:] * 55.0
    albedo[:, split:, 2] = 32.0 - n1[:, split:] * 10.0 + wear[:, split:] * 50.0

    alb_im = Image.fromarray(np.clip(albedo, 0, 255).astype(np.uint8))
    h_im = Image.new("L", (S, S), 185)
    ad = ImageDraw.Draw(alb_im)
    hd = ImageDraw.Draw(h_im)
    for x in range(0, S, 128):
        ad.line([(x, 0), (x, S)], fill=(58, 54, 50), width=4)
        hd.line([(x, 0), (x, S)], fill=55, width=4)
    for y in range(0, S, 128):
        ad.line([(0, y), (S, y)], fill=(58, 54, 50), width=4)
        hd.line([(0, y), (S, y)], fill=55, width=4)

    h_arr = np.asarray(h_im.filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32) / 255.0 + n1 * 0.12
    normal = _height_to_normal(h_arr, strength=2.8)
    ao = np.clip((0.72 + h_arr * 0.28) * 255.0, 110, 255).astype(np.uint8)
    rough = np.clip((0.46 + n1 * 0.22 - wear * 0.16) * 255.0, 65, 225).astype(np.uint8)
    metal = np.clip((0.18 + wear * 0.55) * 255.0, 25, 215).astype(np.uint8)
    orm = np.stack([ao, rough, metal], axis=-1)

    return {
        "albedo": _save_tex(np.asarray(alb_im, dtype=np.uint8), "laat_hull_albedo.jpg"),
        "normal": _save_tex(normal, "laat_hull_normal.png", is_png=True),
        "orm": _save_tex(orm, "laat_hull_orm.jpg"),
    }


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


def _gen_hud_diagnostic_512():
    # Exact 512x512 diagnostic preview matching cockpit_diegetic_hud.gd _draw_laat_native()!
    # Verifies upright, non-mirrored UV orientation across all 8 screens!
    S = 512
    im = Image.new("RGB", (S, S), (6, 5, 5))
    d = ImageDraw.Draw(im)
    f18 = _load_pil_font(18)
    f14 = _load_pil_font(14)
    f12 = _load_pil_font(12)
    f11 = _load_pil_font(11)

    amb = (255, 162, 54)
    red = (255, 62, 42)
    grn = (72, 245, 118)
    cyn = (76, 224, 255)
    wht = (238, 246, 255)

    # 1. S_ABILITIES (px: 8..248, py: 8..244)
    d.rectangle([8, 8, 248, 244], fill=(10, 8, 7), outline=amb, width=3)
    d.rectangle([10, 10, 246, 36], fill=(42, 22, 10))
    d.text((18, 15), "REPUBLIC SYSTEMS", fill=amb, font=f14)
    d.text((196, 15), "DUAL", fill=grn, font=f14)
    ab_names = [("REPAIR", grn, 0.92), ("BOOST", cyn, 0.78), ("TORPEDO", amb, 0.65)]
    for i, (nm, col, frac) in enumerate(ab_names):
        y0 = 46 + i * 44
        d.rectangle([18, y0, 238, y0 + 36], fill=(18, 16, 14), outline=col, width=2)
        d.text((26, y0 + 5), nm, fill=wht, font=f14)
        d.text((178, y0 + 5), "RDY", fill=col, font=f14)
        for seg in range(10):
            sx = 26 + seg * 20
            sc = col if (seg / 10.0) < frac else (32, 24, 18)
            d.rectangle([sx, y0 + 24, sx + 15, y0 + 32], fill=sc)
    d.text((18, 186), "LASER HEAT", fill=amb, font=f12)
    d.text((194, 186), "34%", fill=grn, font=f12)
    for seg in range(12):
        sx = 18 + seg * 18
        sc = amb if seg < 5 else (34, 18, 12)
        d.rectangle([sx, 206, sx + 14, 228], fill=sc)

    # 2. S_VITALS (px: 260..504, py: 8..244)
    d.rectangle([260, 8, 504, 244], fill=(7, 12, 16), outline=cyn, width=3)
    d.rectangle([262, 10, 502, 36], fill=(12, 34, 48))
    d.text((270, 15), "LAAT/i GUNSHIP", fill=amb, font=f14)
    d.text((426, 15), "SHD 96%", fill=cyn, font=f12)
    # Shield ring + LAAT/i top-down wireframe silhouette
    cx, cy = 382, 112
    d.ellipse([cx - 58, cy - 54, cx + 58, cy + 54], outline=cyn, width=4)
    # LAAT wireframe wings & fuselage
    laat_poly = [
        (cx, cy - 42), (cx + 12, cy - 18), (cx + 48, cy + 8), (cx + 44, cy + 18),
        (cx + 14, cy + 12), (cx + 12, cy + 36), (cx - 12, cy + 36), (cx - 14, cy + 12),
        (cx - 44, cy + 18), (cx - 48, cy + 8), (cx - 12, cy - 18),
    ]
    d.polygon(laat_poly, outline=grn, fill=(14, 44, 26))
    d.line([(cx, cy - 42), (cx, cy + 36)], fill=amb, width=2)
    d.text((270, 174), "SHIELD", fill=cyn, font=f12)
    for seg in range(10):
        d.rectangle([328 + seg * 16, 174, 340 + seg * 16, 188], fill=cyn if seg < 9 else (20, 42, 52))
    d.text((270, 196), "HULL", fill=grn, font=f12)
    for seg in range(10):
        d.rectangle([328 + seg * 16, 196, 340 + seg * 16, 210], fill=grn if seg < 10 else (20, 42, 26))
    d.text((284, 220), "HUL 100% | SPD 68%", fill=wht, font=f12)

    # 3. S_RADAR (px: 8..200, py: 260..448)
    d.rectangle([8, 260, 200, 448], fill=(6, 14, 12), outline=grn, width=3)
    rcx, rcy = 104, 344
    for rr in (64, 42, 20):
        d.ellipse([rcx - rr, rcy - rr, rcx + rr, rcy + rr], outline=(32, 138, 72), width=2)
    d.line([(rcx - 66, rcy), (rcx + 66, rcy)], fill=(28, 110, 60), width=1)
    d.line([(rcx, rcy - 66), (rcx, rcy + 66)], fill=(28, 110, 60), width=1)
    d.line([(rcx, rcy), (rcx + 42, rcy - 44)], fill=grn, width=2)
    for (bx, by, bc) in [(rcx - 24, rcy - 28, red), (rcx + 30, rcy - 18, red), (rcx + 14, rcy + 26, cyn)]:
        d.ellipse([bx - 4, by - 4, bx + 4, by + 4], fill=bc)
    d.text((16, 424), "TGT: 04", fill=red, font=f14)
    d.text((112, 424), "GEONOSIS", fill=amb, font=f12)

    # 4-6. Forward Coaming 3 Crimson/Amber Analog Round Dials (exact match to Ref 1!)
    dials = [
        (259, 305, "THR", "68%", red, amb, 0.68),
        (359, 305, "WPN", "34%", amb, red, 0.34),
        (459, 305, "SHD", "96%", red, amb, 0.96),
    ]
    for (dcx, dcy, lbl, val, ring_c, needle_c, frac) in dials:
        r = 42
        d.ellipse([dcx - r, dcy - r, dcx + r, dcy + r], fill=(22, 6, 5), outline=ring_c, width=3)
        d.ellipse([dcx - 32, dcy - 32, dcx + 32, dcy + 32], outline=(140, 34, 24), width=2)
        for k in range(13):
            ang = math.radians(135.0 + k * 22.5)
            x0 = dcx + math.cos(ang) * 28
            y0 = dcy + math.sin(ang) * 28
            x1 = dcx + math.cos(ang) * 38
            y1 = dcy + math.sin(ang) * 38
            tc = ring_c if k < int(frac * 13) else (88, 24, 18)
            d.line([(x0, y0), (x1, y1)], fill=tc, width=3)
        nang = math.radians(135.0 + frac * 270.0)
        d.line([(dcx, dcy), (dcx + math.cos(nang) * 30, dcy + math.sin(nang) * 30)], fill=wht, width=3)
        d.ellipse([dcx - 4, dcy - 4, dcx + 4, dcy + 4], fill=needle_c)
        d.text((dcx - 14, dcy - 22), lbl, fill=amb, font=f11)
        d.text((dcx - 14, dcy + 12), val, fill=wht, font=f11)

    # 7. S_POD_MFD (px: 214..382, py: 364..500) - Cantilevered Green/Amber Status Pod (Ref 1!)
    d.rectangle([214, 364, 382, 500], fill=(8, 16, 9), outline=grn, width=3)
    d.text((224, 372), "THR 68%", fill=amb, font=f14)
    d.text((332, 372), "NOM", fill=grn, font=f14)
    for row_i, (col, cnt) in enumerate([(grn, 6), (amb, 7), (grn, 8)]):
        ry = 394 + row_i * 20
        for seg in range(8):
            sx = 224 + seg * 18
            d.rectangle([sx, ry, sx + 14, ry + 13], fill=col if seg < cnt else (18, 34, 20))
    d.text((244, 456), "ALL SYS GO", fill=grn, font=f14)
    for li in range(5):
        lc = grn if li < 3 else (amb if li == 3 else red)
        d.rectangle([232 + li * 28, 480, 250 + li * 28, 491], fill=lc)

    # 8. S_SILL_PAD (px: 396..504, py: 364..500) - Lower-left sill illuminated keypad (Ref 1!)
    d.rectangle([396, 364, 504, 500], fill=(12, 14, 18), outline=cyn, width=3)
    pad_cols = [cyn, grn, amb, grn, cyn, red]
    for pi in range(6):
        px_b = 408 + (pi % 2) * 44
        py_b = 378 + (pi // 2) * 38
        d.rectangle([px_b, py_b, px_b + 38, py_b + 28], fill=pad_cols[pi], outline=wht, width=2)

    path = os.path.join(TEX_DIR, "laat_hud_diagnostic.png")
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


def _make_pbr_mat(name, tex_paths, base_tint=(1.0, 1.0, 1.0, 1.0), normal_strength=1.0,
                  emissive_strength=0.0, coat_weight=0.0, coat_rough=0.15):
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

    # Albedo direct link -> ZERO glTF multi-image warning & cleanest Godot import!
    alb_tex = nt.nodes.new("ShaderNodeTexImage")
    alb_tex.location = (-360, 260)
    alb_tex.image = _load_packed_image(tex_paths["albedo"], "sRGB")
    nt.links.new(alb_tex.outputs["Color"], bsdf.inputs["Base Color"])

    # ORM (R=AO, G=Roughness, B=Metallic)
    orm_tex = nt.nodes.new("ShaderNodeTexImage")
    orm_tex.location = (-450, -40)
    orm_tex.image = _load_packed_image(tex_paths["orm"], "Non-Color")

    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-160, -40)
    nt.links.new(orm_tex.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    # Normal Map
    if "normal" in tex_paths:
        nrm_tex = nt.nodes.new("ShaderNodeTexImage")
        nrm_tex.location = (-450, -340)
        nrm_tex.image = _load_packed_image(tex_paths["normal"], "Non-Color")
        nrm_map = nt.nodes.new("ShaderNodeNormalMap")
        nrm_map.location = (-120, -340)
        nrm_map.inputs["Strength"].default_value = normal_strength
        nt.links.new(nrm_tex.outputs["Color"], nrm_map.inputs["Color"])
        nt.links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])

    # Emissive Map (console backlit switches)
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
    mats["gunmetal"] = _make_pbr_mat("LAAT_Gunmetal", _gen_gunmetal_2k(), normal_strength=0.95)
    mats["console"] = _make_pbr_mat(
        "LAAT_Console_Dark", _gen_console_dark_1k(), normal_strength=0.85, emissive_strength=2.2
    )
    mats["burgundy"] = _make_pbr_mat(
        "LAAT_Coaming_Burgundy", _gen_coaming_burgundy_1k(), normal_strength=0.80, coat_weight=0.14, coat_rough=0.38
    )
    mats["seat"] = _make_pbr_mat("LAAT_Seat_Leather", _gen_seat_leather_1k(), normal_strength=1.05)
    mats["helmet"] = _make_pbr_mat(
        "LAAT_Clone_Helmet", _gen_clone_helmet_2k(), normal_strength=0.75, coat_weight=0.35, coat_rough=0.22
    )
    mats["armor"] = _make_pbr_mat(
        "LAAT_Clone_Armor", _gen_clone_armor_1k(), normal_strength=0.90, coat_weight=0.24, coat_rough=0.28
    )
    mats["hoses"] = _make_pbr_mat("LAAT_Clone_Hoses", _gen_clone_hoses_1k(), normal_strength=1.15)
    mats["hull"] = _make_pbr_mat("LAAT_Hull_Exterior", _gen_hull_exterior_1k(), normal_strength=0.85)

    # Panoramic bubble canopy glass (ONLY material with "canopy" or "glass"!)
    gmat = bpy.data.materials.new(name="LAAT_Canopy_Glass")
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
    g_bsdf.inputs["Base Color"].default_value = (0.76, 0.88, 0.96, 1.0)
    g_bsdf.inputs["Metallic"].default_value = 0.05
    g_bsdf.inputs["Roughness"].default_value = 0.04
    g_bsdf.inputs["IOR"].default_value = 1.48
    g_bsdf.inputs["Alpha"].default_value = 0.09
    g_bsdf.inputs["Coat Weight"].default_value = 0.90
    g_bsdf.inputs["Coat Roughness"].default_value = 0.03
    nt.links.new(g_bsdf.outputs["BSDF"], g_out.inputs["Surface"])
    mats["glass"] = gmat

    # Diegetic HUD screen material (ONLY material with "hud"!)
    hmat = bpy.data.materials.new(name="LAAT_cockpit-HUD")
    if hmat.node_tree is None:
        hmat.use_nodes = True
    nt = hmat.node_tree
    nt.nodes.clear()
    h_out = nt.nodes.new("ShaderNodeOutputMaterial")
    h_bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    h_tex = nt.nodes.new("ShaderNodeTexImage")
    h_tex.image = _load_packed_image(_gen_hud_diagnostic_512(), "sRGB")
    nt.links.new(h_tex.outputs["Color"], h_bsdf.inputs["Base Color"])
    nt.links.new(h_tex.outputs["Color"], h_bsdf.inputs["Emission Color"])
    h_bsdf.inputs["Emission Strength"].default_value = 1.55
    h_bsdf.inputs["Roughness"].default_value = 0.24
    h_bsdf.inputs["Metallic"].default_value = 0.06
    h_bsdf.inputs["Coat Weight"].default_value = 0.35
    h_bsdf.inputs["Coat Roughness"].default_value = 0.14
    nt.links.new(h_bsdf.outputs["BSDF"], h_out.inputs["Surface"])
    mats["hud"] = hmat

    return mats


# ==============================================================================
# 3. BMESH GEOMETRY HELPERS (High-Res Beveled, Smooth Weighted Normals, Clean UVs)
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


def _add_bevel_box(bm, center, size, rot_euler=(0.0, 0.0, 0.0), bevel_w=0.008, bevel_segs=2,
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

    # Create rings (add chamfer rings near ends if bevel_caps > 0)
    rings_def = []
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


def _sweep_profile(bm, centers, tangents, ups, profile_2d, closed_profile=True, cap_ends=True,
                   mat_idx=0, uv_u_scale=1.0, uv_v_scale=1.0, u_rect=(0.0, 1.0), v_rect=(0.0, 1.0)):
    # Sweep an arbitrary 2D cross-section [(local_x, local_y), ...] along a 3D spine
    # local_x along binormal (right = tangent x up), local_y along up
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
        u = (u_raw - t * u_raw.dot(t))
        if u.length < 1e-6:
            u = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.9 else Vector((1.0, 0.0, 0.0))
            u = (u - t * u.dot(t))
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


def _add_corrugated_hose(bm, p0, p1, p2, p3, r_base=0.0135, r_amp=0.0024, ribs=24,
                         steps=72, segs=24, mat_idx=0, u_rect=(0.0, 0.72)):
    v0, v1, v2, v3 = Vector(p0), Vector(p1), Vector(p2), Vector(p3)
    rings = []
    uv_layer = bm.loops.layers.uv.verify()

    # Parallel transport frame along Bezier curve to prevent twist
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

        # Smooth fade corrugation amplitude at the very ends for coupler seating
        end_fade = min(1.0, min(s * 14.0, (1.0 - s) * 14.0))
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
        va = (si / float(steps)) * 2.0
        vb = ((si + 1) / float(steps)) * 2.0
        for k in range(segs):
            nk = (k + 1) % segs
            ua = u0 + (k / float(segs)) * du
            ub = u0 + ((k + 1) / float(segs)) * du
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = mat_idx
            for lp, uv in zip(f.loops, [(ua, va), (ub, va), (ub, vb), (ua, vb)]):
                lp[uv_layer].uv = uv
            faces.append(f)
    return faces


# ==============================================================================
# 4. MAIN CURVED U-ARCH CANOPY FRAME & PANORAMIC BUBBLE GLASS (Ref 1!)
# ==============================================================================

def _arch_curve_point(s):
    # Parametric horseshoe U-arch s in [-1.0 .. +1.0]:
    # -1 = left sill foot (-0.69, 1.24, -0.34), 0 = top crown (0.0, 1.31, +0.620), +1 = right sill foot
    # Smooth tapered horseshoe curve matching Battlefront II Ref 1!
    ang = s * math.pi * 0.5  # -pi/2 .. +pi/2
    sin_a = math.sin(ang)
    cos_a = math.cos(ang)
    # Tapered horseshoe width: wider at base (+-0.69), gracefully curving into rounded semicircular top
    x = sin_a * (0.585 + 0.105 * (abs(s) ** 1.65))
    # Smooth arch rise from Z = -0.34 at foot up to Z = +0.620 at crown
    if cos_a >= 0.0:
        z = -0.34 + 0.960 * (cos_a ** 0.72)
    else:
        z = -0.34
    # Subtle forward aerodynamic sweep at the top crown
    y = 1.245 + 0.068 * (cos_a ** 1.15)
    return Vector((x, y, z))


def _build_main_u_arch(mats):
    bm = bmesh.new()
    n_st = 64
    centers = []
    for i in range(n_st):
        s = -1.0 + 2.0 * i / float(n_st - 1)
        centers.append(_arch_curve_point(s))

    tangents = []
    ups = []
    for i in range(n_st):
        if i == 0:
            t = (centers[1] - centers[0]).normalized()
        elif i == n_st - 1:
            t = (centers[-1] - centers[-2]).normalized()
        else:
            t = (centers[i + 1] - centers[i - 1]).normalized()
        tangents.append(t)
        # Radial outward direction in XZ plane pointing outward from arch center (0, 1.26, -0.05)
        rad = Vector((centers[i].x, 0.0, centers[i].z + 0.05))
        if rad.length < 1e-4:
            rad = Vector((0.0, 0.0, 1.0))
        rad.normalize()
        ups.append(rad)

    # Rich 16-point multi-stepped beveled steel arch cross-section!
    # local_x = along Y (forward/aft depth, +local_x is aft toward pilot or forward depending on cross)
    # local_y = radial outward from arch center (positive = outer arch rim, negative = inner glass lip)
    # Width radially: -0.048m (inner lip -> Z_inner = 0.572m -> +25.3 deg) to +0.050m (outer cap -> Z_outer = 0.670m -> +29.1 deg)
    # Depth along Y: +-0.062m (~12.4 cm heavy structural gunship arch!)
    profile = [
        (-0.048, -0.046),   # inner-front gasket lip
        (-0.056, -0.036),   # front glass channel step
        (-0.062, -0.014),   # front chamfer lower
        (-0.058,  0.024),   # front chamfer upper
        (-0.040,  0.046),   # outer-front bevel shoulder
        (-0.018,  0.052),   # outer spine front
        ( 0.018,  0.052),   # outer spine aft
        ( 0.042,  0.045),   # outer-aft bevel shoulder
        ( 0.062,  0.022),   # aft armor cheek upper
        ( 0.064, -0.010),   # aft armor cheek lower
        ( 0.052, -0.028),   # inner-aft recessed step flange (catches specular highlight like Ref 1!)
        ( 0.038, -0.034),   # inner flange flat
        ( 0.028, -0.046),   # inner-aft bevel rim
        ( 0.008, -0.050),   # innermost dark gasket crown
        (-0.016, -0.050),   # inner gasket flat
        (-0.036, -0.048),   # inner bevel transition
    ]
    _sweep_profile(bm, centers, tangents, ups, profile, closed_profile=True, cap_ends=True,
                   mat_idx=0, uv_u_scale=0.65, uv_v_scale=3.2, u_rect=(0.08, 0.92), v_rect=(0.0, 1.0))

    # Flush riveted structural fastener bolts recessed along inner-aft bevel channel (outer silhouette stays silky-smooth like Ref 1!)
    for s in (-0.84, -0.64, -0.44, -0.24, 0.24, 0.44, 0.64, 0.84):
        c = _arch_curve_point(s)
        c2 = _arch_curve_point(min(1.0, s + 0.02))
        t = (c2 - c).normalized()
        rad = Vector((c.x, 0.0, c.z + 0.05)).normalized()
        for dz in (-0.018, 0.018):
            bp = c + t * dz - rad * 0.032 + Vector((0.0, -0.054, 0.0))
            _add_cylinder(bm, bp, bp + Vector((0.0, -0.008, 0.0)), 0.0055, 0.0048, segs=12, mat_idx=0)

    # Overhead twin recessed canopy release handles tucked wide at s = +-0.26 (outside combat window!)
    for sign in (-1.0, 1.0):
        pA = _arch_curve_point(sign * 0.22) + Vector((0.0, -0.056, -0.036))
        pB = _arch_curve_point(sign * 0.31) + Vector((0.0, -0.056, -0.036))
        _add_cylinder(bm, pA, pB, 0.0065, 0.0065, segs=16, mat_idx=0)
        for p_end in (pA, pB):
            _add_cylinder(bm, p_end, p_end + Vector((0.0, 0.024, 0.016)), 0.0075, 0.0075, segs=16, mat_idx=0)

    return _new_obj("LAAT_Arch_Frame", bm, [mats["gunmetal"]], smooth=True, auto_box_uv=False)


def _build_secondary_frame_and_burgundy_rim(mats):
    # 1. Rear pilot roll-hoop arch (Y = -0.36), longitudinal side canopy rails, and low forward nose bow
    bm = bmesh.new()

    # Rear roll-hoop arch behind rear pilot head (Y = -0.38m)
    rear_pts = []
    rear_tans = []
    rear_ups = []
    n_r = 40
    for i in range(n_r):
        s = -1.0 + 2.0 * i / float(n_r - 1)
        ang = s * math.pi * 0.5
        x = math.sin(ang) * 0.67
        z = -0.34 + 0.90 * (max(0.0, math.cos(ang)) ** 0.78)
        y = -0.38 - 0.04 * math.cos(ang)
        rear_pts.append(Vector((x, y, z)))
    for i in range(n_r):
        t = (rear_pts[min(n_r - 1, i + 1)] - rear_pts[max(0, i - 1)]).normalized()
        rear_tans.append(t)
        rad = Vector((rear_pts[i].x, 0.0, rear_pts[i].z + 0.05)).normalized()
        rear_ups.append(rad)

    rear_prof = [
        (-0.045, -0.036), (-0.050, 0.030), (-0.028, 0.048),
        ( 0.028,  0.048), ( 0.050, 0.030), ( 0.045, -0.036), (0.0, -0.042),
    ]
    _sweep_profile(bm, rear_pts, rear_tans, rear_ups, rear_prof, closed_profile=True, cap_ends=True,
                   mat_idx=0, uv_v_scale=3.5)

    # Left & right continuous side canopy sill rails from rear arch (Y=-0.40) through main arch to forward nose (Y=+1.96)
    rail_prof = [
        (-0.038, -0.032), ( 0.038, -0.032), ( 0.044, 0.018),
        ( 0.024,  0.036), (-0.024,  0.036), (-0.044, 0.018),
    ]
    for side in (-1.0, 1.0):
        pts = [
            Vector((side * 0.68, -0.42, -0.32)),
            Vector((side * 0.68,  0.30, -0.31)),
            Vector((side * 0.68,  1.24, -0.31)),
            Vector((side * 0.64,  1.62, -0.32)),
            Vector((side * 0.50,  1.90, -0.36)),
            Vector((side * 0.24,  2.02, -0.40)),
        ]
        # Subdivide smoothly
        smooth_pts = []
        for idx in range(len(pts) - 1):
            for k in range(6):
                smooth_pts.append(pts[idx].lerp(pts[idx + 1], k / 6.0))
        smooth_pts.append(pts[-1])
        tans = [(smooth_pts[min(len(smooth_pts) - 1, i + 1)] - smooth_pts[max(0, i - 1)]).normalized()
                for i in range(len(smooth_pts))]
        ups = [Vector((0.0, 0.0, 1.0)) for _ in smooth_pts]
        _sweep_profile(bm, smooth_pts, tans, ups, rail_prof, closed_profile=True, cap_ends=True,
                       mat_idx=0, uv_v_scale=4.0)

    # Low forward nose bubble bow connecting left & right rails across nose at Y = +2.02, Z = -0.40 (strictly below horizon!)
    nose_pts = []
    for i in range(25):
        s = -1.0 + 2.0 * i / 24.0
        ang = s * math.pi * 0.5
        x = math.sin(ang) * 0.60
        y = 1.66 + math.cos(ang) * 0.39
        z = -0.32 - 0.08 * math.cos(ang)
        nose_pts.append(Vector((x, y, z)))
    nose_tans = [(nose_pts[min(24, i + 1)] - nose_pts[max(0, i - 1)]).normalized() for i in range(25)]
    nose_ups = [Vector((0.0, 0.0, 1.0)) for _ in range(25)]
    _sweep_profile(bm, nose_pts, nose_tans, nose_ups, rail_prof, closed_profile=True, cap_ends=True,
                   mat_idx=0, uv_v_scale=3.0)

    # Upper rear-to-main overhead subtle twin tensioner spine ribs? NO - keep overhead 100% open bubble glass!
    # Instead add structural corner gusset knees where the main U-arch meets the left/right side rails
    for side in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=(side * 0.65, 1.22, -0.31), size=(0.11, 0.22, 0.10),
            bevel_w=0.010, bevel_segs=2, mat_idx=0,
        )

    sec_obj = _new_obj("LAAT_Frame_Secondary", bm, [mats["gunmetal"]], smooth=True, auto_box_uv=True, uv_scale=1.5)

    # 2. Official Episode II Weathered Dark Republic Burgundy/Maroon-Brown Forward Bubble Coaming Rim (Ref 2!)
    # Seated FLUSH atop the forward steel canopy sill & nose bow (ZERO floating air gap!) curving below pilot chin/shoulders!
    bm_r = bmesh.new()
    rim_pts = []
    n_rim = 52
    for i in range(n_rim):
        s = -1.0 + 2.0 * i / float(n_rim - 1)
        if abs(s) <= 0.62:
            # Flush curved U-bow seated cleanly atop the forward steel nose bow (ZERO seam clip!)
            u_a = (s / 0.62) * math.pi * 0.5
            x = math.sin(u_a) * 0.612
            y = 1.62 + math.cos(u_a) * 0.382
            z = -0.292 - 0.068 * (math.cos(u_a) ** 1.15)
        else:
            # Sweeps flush back along left/right side canopy sills beside Clone Pilot & rear bay
            sgn = 1.0 if s > 0 else -1.0
            f = (abs(s) - 0.62) / 0.38
            x = sgn * (0.612 + 0.044 * f)
            y = 1.62 - 0.96 * f
            z = -0.292 + 0.008 * f
        rim_pts.append(Vector((x, y, z)))

    rim_tans = [(rim_pts[min(n_rim - 1, i + 1)] - rim_pts[max(0, i - 1)]).normalized() for i in range(n_rim)]
    rim_ups = [Vector((0.0, 0.0, 1.0)) for _ in range(n_rim)]
    # Sculpted flush beveled armored coaming sill lip (seated directly into steel rail below!)
    rim_prof = [
        (-0.036, -0.024),
        ( 0.036, -0.024),
        ( 0.040,  0.006),
        ( 0.026,  0.024),
        ( 0.008,  0.030),
        (-0.014,  0.030),
        (-0.030,  0.020),
        (-0.038,  0.002),
    ]
    _sweep_profile(bm_r, rim_pts, rim_tans, rim_ups, rim_prof, closed_profile=True, cap_ends=True,
                   mat_idx=0, uv_u_scale=1.0, uv_v_scale=5.0)
    rim_obj = _new_obj("LAAT_Coaming_Rim", bm_r, [mats["burgundy"]], smooth=True, auto_box_uv=False)

    return sec_obj, rim_obj


def _build_canopy_glass(mats):
    # Panoramic smooth double-curved LAAT/i bubble dome (ONLY mesh with "canopy"/"glass" in name!)
    bm = bmesh.new()
    n_long = 36
    n_arc = 32
    y_stations = np.linspace(-0.38, 2.03, n_long)
    rings = []

    for yi, y in enumerate(y_stations):
        # Compute arch profile width & crown height smoothly along Y:
        # Rear bay (-0.38..+1.28): generous bulbous gunship bubble peaking around Z=+0.63
        # Forward bay (+1.28..+2.03): smoothly curves downward over the forward co-pilot into nose bow (Z=-0.38)
        if y <= 1.28:
            t_mid = (y + 0.38) / (1.28 + 0.38)
            bulge = math.sin(t_mid * math.pi)
            rx_base = 0.67 + 0.03 * bulge
            z_base = -0.32
            z_top = 0.55 + 0.075 * t_mid + 0.045 * bulge
        else:
            t_fwd = min(1.0, (y - 1.28) / (2.03 - 1.28))
            # Smooth elliptical dome closure toward forward nose bow
            ell = math.sqrt(max(0.0, 1.0 - (t_fwd ** 1.85)))
            rx_base = 0.67 * (0.28 + 0.72 * ell)
            z_base = -0.32 - 0.08 * t_fwd
            z_top = z_base + (0.625 - (-0.32)) * ell

        rv = []
        for ai in range(n_arc):
            s = -1.0 + 2.0 * ai / float(n_arc - 1)
            ang = s * math.pi * 0.5
            x = math.sin(ang) * rx_base * (0.90 + 0.10 * (abs(s) ** 1.4))
            z = z_base + (z_top - z_base) * (max(0.0, math.cos(ang)) ** 0.74)
            rv.append(bm.verts.new(Vector((x, y, z))))
        rings.append(rv)

    uv_layer = bm.loops.layers.uv.verify()
    for yi in range(n_long - 1):
        rA, rB = rings[yi], rings[yi + 1]
        va = yi / float(n_long - 1)
        vb = (yi + 1) / float(n_long - 1)
        for ai in range(n_arc - 1):
            ua = ai / float(n_arc - 1)
            ub = (ai + 1) / float(n_arc - 1)
            # Face inward + outward cleanly (Godot uses CULL_DISABLED on interior glass)
            f = bm.faces.new((rA[ai], rB[ai], rB[ai + 1], rA[ai + 1]))
            f.material_index = 0
            for lp, uv in zip(f.loops, [(ua, va), (ua, vb), (ub, vb), (ub, va)]):
                lp[uv_layer].uv = uv

    return _new_obj("LAAT_Canopy_Glass", bm, [mats["glass"]], smooth=True, auto_box_uv=False)


# ==============================================================================
# 5. HERO PHASE I CLONE GUNSHIP PILOT (Episode II + Battlefront II Exact Sculpt!)
# ==============================================================================

def _build_clone_pilot(mats):
    # Materials indices:
    # 0 = LAAT_Clone_Helmet, 1 = LAAT_Clone_Armor, 2 = LAAT_Clone_Hoses, 3 = LAAT_Gunmetal, 4 = LAAT_Console_Dark
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    # Co-pilot position: right-of-center & stepped down so helmet crown top is Z = -0.090m (-5.3 deg -> CLEAR!)
    pilot_x = 0.255
    pilot_y = 1.195
    head_c = Vector((pilot_x, pilot_y, -0.199))
    # Subtle natural combat head angle: pitched -4 deg forward, yawed -8 deg right so pilot POV sees
    # BOTH the iconic rear breather manifold + hoses AND the left temple Republic cog emblem & yellow crest!
    head_rot = Euler((math.radians(-4.0), math.radians(1.5), math.radians(-8.0)), "XYZ").to_matrix()

    def _to_head(pt_local):
        return head_c + head_rot @ Vector(pt_local)

    # --- A. Sculpted Phase I Gunship Pilot Helmet Shell (56 x 34 parametric cranium + smooth dome crest + flared neck skirt!) ---
    n_phi = 56
    n_th = 34
    shell_rings = []

    for ti in range(n_th):
        v_frac = ti / float(n_th - 1)  # 0 = near top pole, 1 = lower neck skirt rim
        theta = 0.04 + v_frac * (math.pi * 0.88)
        sin_t = math.sin(theta)
        cos_t = math.cos(theta)
        rv = []
        for pi in range(n_phi):
            u_frac = pi / float(n_phi)  # 0 = back (-Y), 0.25 = right (+X), 0.5 = front (+Y), 0.75 = left (-X)
            phi = (u_frac - 0.5) * 2.0 * math.pi  # 0 at front (+Y), +-pi at back (-Y)
            dx = -math.sin(phi)
            dy = math.cos(phi)  # +1 front, -1 back

            # Base Phase I ovoid proportions
            rx = 0.098
            ry = 0.116 if dy >= 0.0 else 0.105
            rz = 0.109

            x = dx * sin_t * rx
            y = dy * sin_t * ry
            z = cos_t * rz

            # 1) Smooth, rounded Phase I Pilot Dorsal Crest Ridge (ZERO pointy pinch at pole!)
            lat_abs = abs(dx * sin_t)
            if cos_t > 0.24 and dy > -0.82:
                ridge_env = math.exp(-((lat_abs / 0.26) ** 2))
                # Taper smoothly to 0 right at the pole (sin_t -> 0) AND at brow/rear so crown apex stays silky-round!
                crest = ridge_env * 0.0042 * max(0.0, (cos_t - 0.24) / 0.76) * min(1.0, sin_t * 3.5)
                z += crest * cos_t
                y += crest * dy * sin_t * 0.7

            # 2) Subtle brow visor overhang at upper front forehead
            if dy > 0.45 and 0.18 < cos_t < 0.42:
                brow = math.sin((cos_t - 0.18) / 0.24 * math.pi) * max(0.0, (dy - 0.45) / 0.55)
                y += brow * 0.0085

            # 3) Recessed front T-visor & sculpted cheek hollows
            if dy > 0.55 and -0.35 < cos_t < 0.19:
                in_vh = (0.04 < cos_t < 0.19) and (lat_abs < 0.44)
                in_vv = (-0.32 < cos_t < 0.14) and (lat_abs < 0.085)
                if in_vh or in_vv:
                    y -= 0.0065
                elif lat_abs > 0.16 and cos_t < 0.06:
                    x *= 0.94

            # 4) Forward angled Phase I chin / mandible guard
            if dy > 0.35 and cos_t < -0.35:
                chin = max(0.0, (-0.35 - cos_t) / 0.60) * max(0.0, (dy - 0.35) / 0.65)
                y += chin * 0.024
                z -= chin * 0.010

            # 5) Deep recessed rear breather pocket (Ref 1 iconic feature!)
            if dy < -0.72 and lat_abs < 0.55 and -0.24 < cos_t < 0.26:
                pocket = math.sin((cos_t + 0.24) / 0.50 * math.pi) * max(0.0, (-0.72 - dy) / 0.28)
                pocket *= math.cos(min(1.0, lat_abs / 0.55) * math.pi * 0.5)
                y += pocket * 0.017

            # 6) Signature Flared White Rear Occipital Neck-Skirt Rim (Ref 1 + Ref 2!)
            if cos_t < -0.34:
                sk = max(0.0, (-0.34 - cos_t) / 0.62)
                rear_w = 0.48 + 0.52 * max(0.0, -dy)
                flare = (sk ** 1.30) * 0.026 * rear_w
                x += dx * flare
                y += dy * flare * 1.18
                z = max(z, -0.105)

            rv.append(bm.verts.new(_to_head((x, y, z))))
        shell_rings.append(rv)

    # Smooth flush top pole vertex (exact match to rz = 0.109 -> ZERO pole bump!)
    v_pole = bm.verts.new(_to_head((0.0, 0.0, 0.1092)))
    for pi in range(n_phi):
        np_i = (pi + 1) % n_phi
        u0 = pi / float(n_phi)
        u1 = (pi + 1) / float(n_phi)
        f = bm.faces.new((v_pole, shell_rings[0][np_i], shell_rings[0][pi]))
        f.material_index = 0
        for lp, uv in zip(f.loops, [(0.5 * (u0 + u1), 1.0), (u1, 0.97), (u0, 0.97)]):
            lp[uv_layer].uv = uv

    for ti in range(n_th - 1):
        rA, rB = shell_rings[ti], shell_rings[ti + 1]
        vA = 1.0 - (ti / float(n_th - 1))
        vB = 1.0 - ((ti + 1) / float(n_th - 1))
        for pi in range(n_phi):
            np_i = (pi + 1) % n_phi
            uA = pi / float(n_phi)
            uB = (pi + 1) / float(n_phi)
            f = bm.faces.new((rA[pi], rA[np_i], rB[np_i], rB[pi]))
            f.material_index = 0
            for lp, uv in zip(f.loops, [(uA, vA), (uB, vA), (uB, vB), (uA, vB)]):
                lp[uv_layer].uv = uv

    # Thick rolled inner edge along the bottom neck-skirt so looking up under helmet shows realistic thick armor wall!
    inner_rim = []
    for v_out in shell_rings[-1]:
        loc = head_rot.transposed() @ (v_out.co - head_c)
        loc_in = Vector((loc.x * 0.84, loc.y * 0.84, loc.z + 0.012))
        inner_rim.append(bm.verts.new(_to_head(loc_in)))
    for pi in range(n_phi):
        np_i = (pi + 1) % n_phi
        f = bm.faces.new((shell_rings[-1][pi], shell_rings[-1][np_i], inner_rim[np_i], inner_rim[pi]))
        f.material_index = 1
        for lp in f.loops:
            lp[uv_layer].uv = (0.75, 0.5)  # dark inner undersuit shadow

    # --- B. Iconic Rear Helmet Breather Manifold (EXACT Ref 1 centerpiece!) ---
    # 1) Recessed dark horizontal backing baffle plate inside the rear pocket
    res = bmesh.ops.create_cube(bm, size=1.0)
    baffle_m = Matrix.Translation(_to_head((0.0, -0.092, -0.002))) @ head_rot.to_4x4() @ Matrix.Diagonal((0.118, 0.016, 0.044, 1.0))
    for v in res["verts"]:
        v.co = baffle_m @ v.co
    bfaces = list({f for v in res["verts"] for f in v.link_faces})
    for f in bfaces:
        f.material_index = 3  # dark gunmetal pocket liner
    _apply_box_uv(bm, scale=4.0, faces=bfaces)

    # 2) Prominent Central White/Silver Hemispherical Breather Valve Boss (32 segs!)
    res_s = bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=14, radius=0.021)
    dome_m = Matrix.Translation(_to_head((0.0, -0.097, 0.001))) @ head_rot.to_4x4() @ Matrix.Diagonal((1.0, 0.82, 1.0, 1.0))
    for v in res_s["verts"]:
        v.co = dome_m @ v.co
    sfaces = list({f for v in res_s["verts"] for f in v.link_faces})
    for f in sfaces:
        f.material_index = 1  # weathered white plastoid/silver boss
    _apply_box_uv(bm, scale=3.0, u_min=0.05, u_max=0.42, faces=sfaces)
    # Dark gunmetal collar ring encircling central breather dome
    _add_cylinder(bm, _to_head((0.0, -0.090, 0.001)), _to_head((0.0, -0.104, 0.001)),
                  0.0235, 0.0225, segs=28, cap=False, mat_idx=3, uv_rect=(0.0, 1.0, 0.0, 1.0))

    # 3) Twin Symmetrical Ribbed Gunmetal Upper Breather Hose Sockets (Ref 1 left & right of central dome!)
    for side in (-1.0, 1.0):
        p_top = _to_head((side * 0.036, -0.098, 0.020))
        p_bot = _to_head((side * 0.039, -0.107, -0.024))
        _add_cylinder(bm, p_top, p_bot, 0.0155, 0.0148, segs=24, cap=True, bevel_caps=0.002,
                      mat_idx=2, uv_rect=(0.76, 0.98, 0.0, 1.0))
        # 4 machined circumferential knurl rings along each breather socket
        for ki in range(4):
            kt = 0.16 + ki * 0.22
            q0 = p_top.lerp(p_bot, kt)
            q1 = p_top.lerp(p_bot, kt + 0.09)
            _add_cylinder(bm, q0, q1, 0.0172, 0.0172, segs=24, cap=True, bevel_caps=0.001,
                          mat_idx=2, uv_rect=(0.76, 0.98, 0.0, 1.0))

    # 4) Sculpted Twin Side Ear-Cap Housings (Episode II Ref 2!)
    for side in (-1.0, 1.0):
        e_in = _to_head((side * 0.088, -0.014, -0.018))
        e_out = _to_head((side * 0.102, -0.014, -0.018))
        _add_cylinder(bm, e_in, e_out, 0.024, 0.020, segs=24, cap=True, bevel_caps=0.003,
                      mat_idx=3, uv_rect=(0.0, 1.0, 0.0, 1.0))
        # Recessed lower ear-pod teardrop extension
        e2_in = _to_head((side * 0.087, -0.018, -0.044))
        e2_out = _to_head((side * 0.099, -0.018, -0.044))
        _add_cylinder(bm, e2_in, e2_out, 0.015, 0.012, segs=20, cap=True, bevel_caps=0.002,
                      mat_idx=3, uv_rect=(0.0, 1.0, 0.0, 1.0))

    # 5) Front Chin Aerator / Vocoder Pods (so front/side views are 100% film-accurate!)
    for side in (-1.0, 1.0):
        _add_cylinder(bm, _to_head((side * 0.026, 0.098, -0.082)),
                      _to_head((side * 0.030, 0.116, -0.086)), 0.010, 0.0085, segs=18, mat_idx=3)

    # --- C. Twin Heavy Corrugated Ribbed Dark-Charcoal/Black Oxygen Breather Hoses (Ref 1 + Ref 2!) ---
    for side in (-1.0, 1.0):
        # Main Rear Twin Breather Hoses (EXACT Ref 1 curves emerging from rear sockets down past neck skirt!)
        hp0 = _to_head((side * 0.039, -0.106, -0.022))
        hp1 = _to_head((side * 0.052, -0.122, -0.085))
        hp2 = Vector((pilot_x + side * 0.068, pilot_y - 0.118, -0.345))
        hp3 = Vector((pilot_x + side * 0.048, pilot_y - 0.094, -0.415))
        _add_corrugated_hose(bm, hp0, hp1, hp2, hp3, r_base=0.0138, r_amp=0.0025, ribs=24,
                             steps=72, segs=24, mat_idx=2, u_rect=(0.0, 0.72))
        # Machined steel lower hose coupler fitting into rear breather canister
        _add_cylinder(bm, hp3 + Vector((0.0, 0.0, 0.014)), hp3 - Vector((0.0, 0.0, 0.014)),
                      0.0165, 0.0165, segs=24, mat_idx=2, uv_rect=(0.76, 0.98, 0.0, 1.0))

        # Secondary Forward Side/Chest Corrugated Breather Loop Hoses (EXACT Episode II Ref 2 detail!)
        fp0 = _to_head((side * 0.068, -0.068, -0.072))
        fp1 = Vector((pilot_x + side * 0.094, pilot_y - 0.020, -0.315))
        fp2 = Vector((pilot_x + side * 0.076, pilot_y + 0.072, -0.355))
        fp3 = Vector((pilot_x + side * 0.038, pilot_y + 0.108, -0.395))
        _add_corrugated_hose(bm, fp0, fp1, fp2, fp3, r_base=0.0095, r_amp=0.0018, ribs=22,
                             steps=56, segs=20, mat_idx=2, u_rect=(0.0, 0.72))

    # --- D. Black Ribbed Undersuit Neck & Sculpted Phase I Plastoid Torso, Backplate, Pauldrons & Arms ---
    # Neck column (matte black ribbed undersuit, u in 0.52..0.98)
    _add_cylinder(bm, Vector((pilot_x, pilot_y + 0.005, -0.335)), _to_head((0.0, -0.004, -0.065)),
                  0.056, 0.050, segs=28, mat_idx=1, uv_rect=(0.55, 0.96, 0.0, 1.0))

    # Sculpted White Plastoid Chest & Back Torso Cuirass (smooth contoured parametric torso!)
    torso_rings = [
        (-0.330, 0.155, 0.098, 0.005),  # collar/clavicle
        (-0.375, 0.188, 0.122, 0.012),  # broad upper chest
        (-0.445, 0.168, 0.114, 0.008),  # mid ribcage
        (-0.525, 0.146, 0.102, 0.000),  # waist/abdomen
        (-0.595, 0.156, 0.108, -0.005), # belt/pelvis
    ]
    t_segs = 32
    t_ring_v = []
    for tz, trx, try_, ty_off in torso_rings:
        rv = []
        for k in range(t_segs):
            a = 2.0 * math.pi * k / t_segs
            # Slight hexagonal armor flattening on chest & back plates
            ca, sa = math.cos(a), math.sin(a)
            px = pilot_x + ca * trx
            py = pilot_y + ty_off + sa * try_
            rv.append(bm.verts.new(Vector((px, py, tz))))
        t_ring_v.append(rv)
    t_faces = []
    for ri in range(len(t_ring_v) - 1):
        rA, rB = t_ring_v[ri], t_ring_v[ri + 1]
        for k in range(t_segs):
            nk = (k + 1) % t_segs
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = 1
            t_faces.append(f)
    # Cap top & bottom of torso
    f_top = bm.faces.new(t_ring_v[0])
    f_top.material_index = 1
    f_bot = bm.faces.new(list(reversed(t_ring_v[-1])))
    f_bot.material_index = 1
    t_faces.extend([f_top, f_bot])
    _apply_box_uv(bm, scale=2.2, u_min=0.04, u_max=0.45, faces=t_faces)

    # Dual Cylindrical Brushed-Gunmetal Rear Breather Canister on Upper Backplate (receives twin hoses!)
    for side in (-1.0, 1.0):
        _add_cylinder(
            bm,
            Vector((pilot_x + side * 0.046, pilot_y - 0.105, -0.475)),
            Vector((pilot_x + side * 0.046, pilot_y - 0.105, -0.398)),
            0.025, 0.025, segs=24, cap=True, bevel_caps=0.004, mat_idx=2, uv_rect=(0.76, 0.98, 0.0, 1.0),
        )
    _add_bevel_box(
        bm, center=(pilot_x, pilot_y - 0.102, -0.436), size=(0.135, 0.036, 0.072),
        bevel_w=0.006, bevel_segs=2, mat_idx=3,
    )

    # Front Chest Life-Support Control Box (Phase I Pilot signature!)
    _add_bevel_box(
        bm, center=(pilot_x, pilot_y + 0.126, -0.405), size=(0.112, 0.042, 0.104),
        rot_euler=(math.radians(-10.0), 0.0, 0.0), bevel_w=0.007, bevel_segs=2,
        mat_idx=1, uv_rect=(0.05, 0.44, 0.0, 1.0),
    )

    # Sculpted Left & Right Rounded White Plastoid Shoulder Pauldrons, Bicep Armor, Black Elbow & Forearms!
    # Left shoulder & arm are prominently visible beside the seat rail in POV (EXACT Ref 1 match!)
    for side in (-1.0, 1.0):
        sh_c = Vector((pilot_x + side * 0.178, pilot_y + 0.015, -0.348))
        elb_c = Vector((pilot_x + side * 0.198, pilot_y + 0.135, -0.478))
        wri_c = Vector((pilot_x + side * 0.125, pilot_y + 0.305, -0.460))

        # Black undersuit shoulder sphere + elbow joint
        res_sh = bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=0.058)
        for v in res_sh["verts"]:
            v.co += sh_c
        sh_f = list({f for v in res_sh["verts"] for f in v.link_faces})
        for f in sh_f:
            f.material_index = 1
        _apply_box_uv(bm, scale=3.0, u_min=0.55, u_max=0.95, faces=sh_f)

        # Sculpted Phase I Clone Trooper Shoulder Bell Pauldron (faceted armored cup + beveled trim lip, NOT an egg!)
        p_rings = [
            ( 0.056, 0.036, 0.042, 0.000),  # upper shoulder cap crown
            ( 0.036, 0.064, 0.072, 0.008),  # upper armored ridge shoulder
            ( 0.002, 0.072, 0.078, 0.012),  # mid flared bell plate
            (-0.042, 0.068, 0.074, 0.010),  # lower armored edge
            (-0.052, 0.060, 0.064, 0.006),  # recessed beveled lower rim lip
        ]
        p_rot = Euler((math.radians(14.0), math.radians(-side * 22.0), math.radians(side * 6.0)), "XYZ").to_matrix()
        p_orig = sh_c + Vector((side * 0.018, 0.010, 0.014))
        p_segs = 28
        p_rv = []
        for dz, rx_p, ry_p, dx_off in p_rings:
            rv = []
            for k in range(p_segs):
                a = 2.0 * math.pi * k / p_segs
                # Flatten top/outer plane slightly like real Phase I Clone Trooper pauldron armor!
                ca, sa = math.cos(a), math.sin(a)
                sq = 0.92 + 0.08 * math.cos(4.0 * a)
                loc = Vector((side * dx_off + ca * rx_p * sq, sa * ry_p * sq, dz))
                rv.append(bm.verts.new(p_orig + p_rot @ loc))
            p_rv.append(rv)
        pf = []
        for ri in range(len(p_rv) - 1):
            rA, rB = p_rv[ri], p_rv[ri + 1]
            for k in range(p_segs):
                nk = (k + 1) % p_segs
                f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
                f.material_index = 1
                pf.append(f)
        f_pcap = bm.faces.new(p_rv[0])
        f_pcap.material_index = 1
        pf.append(f_pcap)
        _apply_box_uv(bm, scale=2.6, u_min=0.04, u_max=0.44, faces=pf)
        # Subtle dark armor seam trim band wrapping lower pauldron lip
        _add_cylinder(
            bm,
            p_orig + p_rot @ Vector((side * 0.006, 0.0, -0.048)),
            p_orig + p_rot @ Vector((side * 0.006, 0.0, -0.058)),
            0.062, 0.056, segs=24, cap=False, mat_idx=3,
        )

        # White Plastoid Bicep Armor Tube
        _add_cylinder(bm, sh_c + Vector((side * 0.008, 0.025, -0.028)),
                      elb_c + Vector((0.0, -0.022, 0.024)), 0.056, 0.048, segs=24,
                      bevel_caps=0.006, mat_idx=1, uv_rect=(0.04, 0.45, 0.0, 1.0))

        # Black Ribbed Elbow Joint
        res_e = bmesh.ops.create_uvsphere(bm, u_segments=20, v_segments=10, radius=0.044)
        for v in res_e["verts"]:
            v.co += elb_c
        ef = list({f for v in res_e["verts"] for f in v.link_faces})
        for f in ef:
            f.material_index = 1
        _apply_box_uv(bm, scale=3.0, u_min=0.55, u_max=0.95, faces=ef)

        # White Plastoid Forearm Vambrace + Gloved Hand reaching forward toward controls
        _add_cylinder(bm, elb_c + Vector((-side * 0.008, 0.024, 0.004)),
                      wri_c, 0.047, 0.036, segs=24, bevel_caps=0.005,
                      mat_idx=1, uv_rect=(0.04, 0.45, 0.0, 1.0))
        res_h = bmesh.ops.create_uvsphere(bm, u_segments=18, v_segments=10, radius=0.036)
        for v in res_h["verts"]:
            v.co += wri_c + Vector((-side * 0.010, 0.028, 0.004))
        hf = list({f for v in res_h["verts"] for f in v.link_faces})
        for f in hf:
            f.material_index = 1
        _apply_box_uv(bm, scale=3.0, u_min=0.55, u_max=0.95, faces=hf)

    # Subtle forward co-pilot glowing circular yoke/radar control ring tucked in front of chest (Ref 2 nod!)
    yoke_c = Vector((pilot_x, pilot_y + 0.31, -0.455))
    yoke_pts = []
    for k in range(33):
        a = 2.0 * math.pi * k / 32.0
        yoke_pts.append(yoke_c + Vector((math.cos(a) * 0.115, math.sin(a) * 0.045, math.sin(a) * 0.095)))
    ytans = [(yoke_pts[(i + 1) % 32] - yoke_pts[i - 1]).normalized() for i in range(33)]
    yups = [Vector((0.0, -0.9, 0.42)).normalized() for _ in range(33)]
    yprof = [(math.cos(2 * math.pi * j / 12) * 0.012, math.sin(2 * math.pi * j / 12) * 0.012) for j in range(12)]
    _sweep_profile(bm, yoke_pts, ytans, yups, yprof, closed_profile=True, cap_ends=False, mat_idx=3)
    # Glowing green inner yoke telemetry disc (maps onto LAAT_Console_Dark emissive green strip!)
    _add_cylinder(bm, yoke_c + Vector((0.0, 0.01, -0.005)), yoke_c + Vector((0.0, -0.005, 0.004)),
                  0.078, 0.078, segs=28, mat_idx=4, uv_rect=(0.14, 0.24, 0.80, 0.90))

    return _new_obj(
        "LAAT_Clone_Pilot", bm,
        [mats["helmet"], mats["armor"], mats["hoses"], mats["gunmetal"], mats["console"]],
        smooth=True, auto_box_uv=False,
    )


# ==============================================================================
# 6. FORWARD TANDEM ARMORED CO-PILOT SEAT + HEADREST ROLL-BAR + REF 2 OPTICAL MOUNT
# ==============================================================================

def _add_hollow_collar(bm, center, axis_dir, r_out, r_in, length, segs=32, mat_idx=1):
    # True hollow open-bore machined metallic circular shroud ring (Episode II Ref 2 optical mount collars!)
    c = Vector(center)
    z_ax = Vector(axis_dir).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_ax.z) < 0.9 else Vector((1.0, 0.0, 0.0))
    x_ax = ref.cross(z_ax).normalized()
    y_ax = z_ax.cross(x_ax).normalized()
    hl = length * 0.5
    ch = min(0.0028, (r_out - r_in) * 0.35)
    prof = [
        (r_in,         -hl),
        (r_out,        -hl),
        (r_out,         hl - ch),
        (r_out - ch,    hl),
        (r_in + ch,     hl),
        (r_in,          hl - ch),
    ]
    rings = []
    for k in range(segs):
        a = 2.0 * math.pi * k / segs
        rv = x_ax * math.cos(a) + y_ax * math.sin(a)
        rings.append([bm.verts.new(c + rv * pr + z_ax * pz) for (pr, pz) in prof])
    faces = []
    np_p = len(prof)
    for k in range(segs):
        nk = (k + 1) % segs
        for j in range(np_p):
            nj = (j + 1) % np_p
            f = bm.faces.new((rings[k][j], rings[nk][j], rings[nk][nj], rings[k][nj]))
            f.material_index = mat_idx
            faces.append(f)
    _apply_box_uv(bm, scale=4.0, faces=faces)
    return faces


def _build_copilot_seat(mats):
    # mat 0 = LAAT_Seat_Leather, mat 1 = LAAT_Gunmetal
    bm = bmesh.new()
    sx = 0.255
    sy = 1.068
    tilt = math.radians(-10.0)  # tilted 10 deg back

    # Main high-backed matte charcoal armored seat backrest (multi-layer chamfered slabs!)
    # Lowered slightly so headrest roll-bar wraps right across helmet neck-skirt exposing full rear breather manifold (Ref 1!)
    _add_bevel_box(
        bm, center=(sx, sy, -0.478), size=(0.335, 0.072, 0.375),
        rot_euler=(tilt, 0.0, 0.0), bevel_w=0.014, bevel_segs=3, mat_idx=0,
    )
    _add_bevel_box(
        bm, center=(sx, sy - 0.036, -0.478), size=(0.255, 0.022, 0.305),
        rot_euler=(tilt, 0.0, 0.0), bevel_w=0.008, bevel_segs=2, mat_idx=0,
    )
    _add_bevel_box(
        bm, center=(sx, sy - 0.044, -0.482), size=(0.096, 0.020, 0.275),
        rot_euler=(tilt, 0.0, 0.0), bevel_w=0.006, bevel_segs=2, mat_idx=1,
    )
    _add_bevel_box(
        bm, center=(sx, sy - 0.042, -0.468), size=(0.340, 0.024, 0.032),
        rot_euler=(tilt, 0.0, 0.0), bevel_w=0.005, bevel_segs=2, mat_idx=1,
    )

    # Vertical Structural Gunmetal Side Rails flanking backrest (Ref 1 signature!)
    for side in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=(sx + side * 0.180, sy + 0.004, -0.472), size=(0.034, 0.088, 0.405),
            rot_euler=(tilt, 0.0, 0.0), bevel_w=0.006, bevel_segs=2, mat_idx=1,
        )
        _add_bevel_box(
            bm, center=(sx + side * 0.172, sy + 0.056, -0.485), size=(0.036, 0.074, 0.315),
            rot_euler=(tilt, 0.0, side * math.radians(-14.0)), bevel_w=0.010, bevel_segs=2, mat_idx=0,
        )
        # Stepped corner mounting bracket cap atop vertical rail (Ref 1 upper-left rail detail!)
        _add_bevel_box(
            bm, center=(sx + side * 0.178, sy - 0.026, -0.274), size=(0.046, 0.064, 0.032),
            rot_euler=(tilt, 0.0, 0.0), bevel_w=0.004, bevel_segs=2, mat_idx=1,
        )

    # Upper horizontal warm weathered-burgundy/tan metallic headrest bolster bar right beneath tubular roll-bar (Ref 1!)
    _add_bevel_box(
        bm, center=(sx, sy - 0.018, -0.288), size=(0.342, 0.054, 0.034),
        rot_euler=(tilt, 0.0, 0.0), bevel_w=0.008, bevel_segs=2, mat_idx=2,
    )

    # Signature Horizontal Tubular Metallic Headrest Roll-Bar (EXACT Ref 1 position!)
    # Top horizontal bar sits cleanly at Z = -0.228m across helmet neck-skirt, leaving FULL breather bay & sockets clear!
    rb_pts = []
    y_rb = sy - 0.016
    for i in range(6):
        t = i / 5.0
        rb_pts.append(Vector((sx - 0.148, y_rb, -0.296 + t * 0.044)))
    for i in range(1, 9):
        a = math.pi - (i / 8.0) * (math.pi * 0.5)
        rb_pts.append(Vector((sx - 0.122 + math.cos(a) * 0.026, y_rb - 0.003, -0.252 + math.sin(a) * 0.026)))
    for i in range(1, 12):
        t = i / 11.0
        rb_pts.append(Vector((sx - 0.122 + t * 0.244, y_rb - 0.004, -0.226)))
    for i in range(1, 9):
        a = (math.pi * 0.5) - (i / 8.0) * (math.pi * 0.5)
        rb_pts.append(Vector((sx + 0.122 + math.cos(a) * 0.026, y_rb - 0.003, -0.252 + math.sin(a) * 0.026)))
    for i in range(1, 6):
        t = i / 5.0
        rb_pts.append(Vector((sx + 0.148, y_rb, -0.252 - t * 0.044)))

    rb_tans = [(rb_pts[min(len(rb_pts) - 1, i + 1)] - rb_pts[max(0, i - 1)]).normalized() for i in range(len(rb_pts))]
    rb_ups = [Vector((0.0, -1.0, 0.0)) for _ in rb_pts]
    rb_prof = [(math.cos(2.0 * math.pi * k / 24) * 0.010, math.sin(2.0 * math.pi * k / 24) * 0.010) for k in range(24)]
    _sweep_profile(bm, rb_pts, rb_tans, rb_ups, rb_prof, closed_profile=True, cap_ends=True, mat_idx=1)

    # Seat Cushion Pan & Pedestal Bolted to Cockpit Floor
    _add_bevel_box(
        bm, center=(sx, sy + 0.195, -0.625), size=(0.355, 0.365, 0.072),
        bevel_w=0.016, bevel_segs=2, mat_idx=0,
    )
    _add_bevel_box(
        bm, center=(sx, sy + 0.150, -0.705), size=(0.240, 0.260, 0.110),
        bevel_w=0.008, bevel_segs=2, mat_idx=1,
    )

    # --- Official Episode II (Ref 2) Heavy Dark Metallic Dual-Collar Optical / Bulkhead Mount Fixture ---
    # Sleek tapered housing + vertical flanged damper canister + TRUE HOLLOW OPEN-BORE machined collars!
    mx = sx + 0.196
    my = sy - 0.012
    # 1) Vertical Flanged Cylindrical Hydraulic Damper Canister right behind pilot's right neck/headrest (Ref 2!)
    _add_cylinder(bm, (mx - 0.032, my + 0.022, -0.290), (mx - 0.032, my + 0.022, -0.168),
                  0.025, 0.025, segs=28, cap=True, bevel_caps=0.003, mat_idx=1)
    for fz in (-0.284, -0.173):
        _add_cylinder(bm, (mx - 0.032, my + 0.022, fz - 0.006), (mx - 0.032, my + 0.022, fz + 0.006),
                      0.031, 0.031, segs=28, cap=True, bevel_caps=0.002, mat_idx=1)

    # 2) Tapered Chamfered Angled Optical Housing Pillar
    _add_bevel_box(
        bm, center=(mx + 0.024, my - 0.014, -0.212), size=(0.056, 0.082, 0.165),
        rot_euler=(math.radians(-10.0), math.radians(10.0), math.radians(-14.0)),
        bevel_w=0.010, bevel_segs=3, mat_idx=1,
    )
    # 3) Upper TRUE HOLLOW Open-Bore Machined Optical Shroud Collar (32 segs!)
    u_c = Vector((mx + 0.010, my + 0.016, -0.164))
    u_dir = Vector((-0.66, 0.74, 0.06)).normalized()
    _add_hollow_collar(bm, u_c + u_dir * 0.012, u_dir, r_out=0.030, r_in=0.021, length=0.038, segs=32, mat_idx=1)
    _add_cylinder(bm, u_c - u_dir * 0.010, u_c - u_dir * 0.002, 0.024, 0.024, segs=28, mat_idx=0)
    # 4) Lower TRUE HOLLOW Concentric Machined Collar + Recessed Flange + Hex Hub Bolt (EXACT Ref 2!)
    l_c = Vector((mx + 0.012, my + 0.010, -0.232))
    _add_hollow_collar(bm, l_c + u_dir * 0.008, u_dir, r_out=0.034, r_in=0.020, length=0.030, segs=32, mat_idx=1)
    _add_cylinder(bm, l_c - u_dir * 0.006, l_c + u_dir * 0.020, 0.015, 0.013, segs=24, cap=True, bevel_caps=0.002, mat_idx=1)
    _add_cylinder(bm, l_c + u_dir * 0.018, l_c + u_dir * 0.034, 0.009, 0.009, segs=6, cap=True, bevel_caps=0.001, mat_idx=1)

    return _new_obj(
        "LAAT_Copilot_Seat", bm,
        [mats["seat"], mats["gunmetal"], mats["burgundy"]],
        smooth=True, auto_box_uv=True, uv_scale=1.8,
    )


# ==============================================================================
# 7. SLOPED FORWARD INSTRUMENT COAMING, DIAL BEZELS, CANTILEVERED POD, OPTICAL POST
# ==============================================================================

def _build_forward_coaming(mats):
    # mat 0 = LAAT_Console_Dark, mat 1 = LAAT_Gunmetal
    bm = bmesh.new()

    # Main Steeply Sloped Armored Forward Coaming Hood (EXACT Ref 1 silhouette: rising cleanly from lower-left
    # up to upper-right right beside seat rail, framing ALL 3 round glowing dials INSIDE its sloped dark face!)
    coaming_verts = [
        # Rear face (facing pilot, tilted gently back so upper edge sits cleanly above dials!)
        Vector((-0.385, 1.375, -0.640)),  # 0 BL-rear
        Vector(( 0.095, 1.395, -0.640)),  # 1 BR-rear
        Vector(( 0.095, 1.445, -0.158)),  # 2 TR-rear (upper-right peak, -7.1 deg -> CLEAR!)
        Vector((-0.360, 1.402, -0.355)),  # 3 TL-rear (sloped ramp lower-left, cleanly ABOVE Dial 1!)
        # Front face (toward nose glass)
        Vector((-0.410, 1.760, -0.640)),  # 4 BL-front
        Vector(( 0.110, 1.840, -0.640)),  # 5 BR-front
        Vector(( 0.095, 1.800, -0.185)),  # 6 TR-front
        Vector((-0.370, 1.720, -0.370)),  # 7 TL-front
    ]
    bv = [bm.verts.new(p) for p in coaming_verts]
    cfaces_idx = [
        (0, 1, 2, 3),  # rear instrument face
        (5, 4, 7, 6),  # front nose face
        (3, 2, 6, 7),  # sloped top armored hood
        (1, 5, 6, 2),  # right side face (next to seat rail)
        (4, 0, 3, 7),  # left side face
        (4, 5, 1, 0),  # bottom
    ]
    cfaces = []
    for idxs in cfaces_idx:
        f = bm.faces.new([bv[i] for i in idxs])
        f.material_index = 0
        cfaces.append(f)
    cedges = list({e for f in cfaces for e in f.edges})
    bmesh.ops.bevel(bm, geom=cedges, offset=0.015, segments=3, profile=0.5, affect="EDGES", clamp_overlap=True)
    _apply_box_uv(bm, scale=1.6, v_min=0.0, v_max=0.66, faces=list(bm.faces))

    # --- 3 Machined Circular Recessed Analog Dial Bezels (Nestled cleanly INSIDE sloped coaming face!) ---
    # Normal matching rear face tilt pointing cleanly back toward rear pilot eye
    dial_n = Vector((0.06, -0.985, 0.16)).normalized()
    dial_specs = [
        # (center_3d, outer_r, inner_r) - all strictly below coaming upper ramp & above -20.3 deg foreground sill!
        (Vector((-0.218, 1.404, -0.338)), 0.039, 0.0330),  # S_DIAL_SPD (lower-left)
        (Vector((-0.112, 1.416, -0.278)), 0.039, 0.0330),  # S_DIAL_PWR (mid-center)
        (Vector((-0.012, 1.428, -0.232)), 0.039, 0.0330),  # S_DIAL_ALT (upper-right)
    ]
    dial_hud_frames = []
    for dc, r_out, r_in in dial_specs:
        z_ax = dial_n
        x_ax = Vector((1.0, 0.0, 0.0))
        x_ax = (x_ax - z_ax * x_ax.dot(z_ax)).normalized()
        y_ax = z_ax.cross(x_ax).normalized()
        if y_ax.z < 0:
            y_ax = -y_ax

        b_segs = 32
        ring_prof = [
            (r_in,  -0.010), (r_out, -0.010),
            (r_out,  0.008), (r_out - 0.0035, 0.012),
            (r_in + 0.002, 0.012), (r_in, 0.007),
        ]
        bezel_rings = []
        for k in range(b_segs):
            a = 2.0 * math.pi * k / b_segs
            rad_v = x_ax * math.cos(a) + y_ax * math.sin(a)
            rv = [bm.verts.new(dc + rad_v * pr + z_ax * pz) for (pr, pz) in ring_prof]
            bezel_rings.append(rv)
        bf = []
        n_rp = len(ring_prof)
        for k in range(b_segs):
            nk = (k + 1) % b_segs
            for j in range(n_rp):
                nj = (j + 1) % n_rp
                f = bm.faces.new((bezel_rings[k][j], bezel_rings[nk][j], bezel_rings[nk][nj], bezel_rings[k][nj]))
                f.material_index = 1
                bf.append(f)
        _apply_box_uv(bm, scale=4.0, faces=bf)
        _add_cylinder(bm, dc - z_ax * 0.010, dc + z_ax * 0.003, r_in + 0.002, r_in + 0.002,
                      segs=32, cap=True, bevel_caps=0.0, mat_idx=0, uv_rect=(0.0, 0.5, 0.0, 0.5))
        dial_hud_frames.append((dc + z_ax * 0.0052, x_ax, y_ax, r_in - 0.0005))

    # --- Cantilevered Tilted Rectangular Mini-MFD Pod (EXACT Ref 1 Signature!) ---
    # Silhouetted off upper-left diagonal slope at (-0.258, 1.408, -0.180) -> vert -8.3 deg (strictly below -5 deg!)
    pod_c = Vector((-0.258, 1.408, -0.180))
    # Tilted slightly UP (-8 deg X) & INWARD (+10 deg Z) toward pilot eye, rolled -28 deg Y matching coaming ramp!
    pod_rot = Euler((math.radians(-8.0), math.radians(-28.0), math.radians(10.0)), "XYZ").to_matrix()
    pod_right = (pod_rot @ Vector((1.0, 0.0, 0.0))).normalized()
    pod_up = (pod_rot @ Vector((0.0, 0.0, 1.0))).normalized()
    pod_n = (pod_rot @ Vector((0.0, -1.0, 0.0))).normalized()  # points up & back toward pilot!
    if pod_right.cross(pod_up).dot(pod_n) < 0:
        pod_right = -pod_right

    # Sturdy bolted cantilever bracket arm connecting pod cleanly onto upper-left coaming ramp (clear of Dial 1!)
    arm_p0 = pod_c - pod_up * 0.036 + pod_right * 0.018 - pod_n * 0.010
    arm_p1 = Vector((-0.235, 1.430, -0.292))
    _add_cylinder(bm, arm_p0, arm_p1, 0.011, 0.014, segs=18, mat_idx=1)
    _add_bevel_box(bm, center=arm_p0.lerp(arm_p1, 0.85), size=(0.038, 0.038, 0.028),
                   rot_euler=(0.0, math.radians(-24.0), 0.0), bevel_w=0.004, bevel_segs=2, mat_idx=1)

    pod_w, pod_h = 0.090, 0.072  # screen face (aspect 1.25 matching 168/136 = 1.235!)
    bez_t = 0.010
    pod_d = 0.030
    _add_bevel_box(
        bm, center=pod_c - pod_n * (pod_d * 0.5),
        size=(pod_w + bez_t * 2.0, pod_d, pod_h + bez_t * 2.0),
        rot_euler=pod_rot.to_euler("XYZ"), bevel_w=0.005, bevel_segs=2, mat_idx=1,
    )
    for (ox, oz, bw, bh) in [
        (0.0,  (pod_h + bez_t) * 0.5, pod_w + bez_t * 2.0, bez_t),
        (0.0, -(pod_h + bez_t) * 0.5, pod_w + bez_t * 2.0, bez_t),
        (-(pod_w + bez_t) * 0.5, 0.0, bez_t, pod_h),
        ( (pod_w + bez_t) * 0.5, 0.0, bez_t, pod_h),
    ]:
        bc = pod_c + pod_right * ox + pod_up * oz + pod_n * 0.005
        _add_bevel_box(
            bm, center=bc, size=(bw, 0.011, bh),
            rot_euler=pod_rot.to_euler("XYZ"), bevel_w=0.0022, bevel_segs=2, mat_idx=1,
        )
    pod_hud_frame = (pod_c + pod_n * 0.0022, pod_right, pod_up, pod_w, pod_h)

    # --- Vertical Optical Sight / Sensor Post atop Upper-Right Peak of Coaming (EXACT Ref 1!) ---
    # Base at (+0.068, 1.442, -0.165), top strictly at Z = -0.106m (-5.04 deg -> 100% CLEAR of combat window!)
    op_x, op_y = 0.068, 1.442
    _add_bevel_box(bm, center=(op_x, op_y, -0.160), size=(0.034, 0.042, 0.020), bevel_w=0.004, mat_idx=1)
    _add_bevel_box(bm, center=(op_x, op_y, -0.132), size=(0.015, 0.022, 0.052), bevel_w=0.003, mat_idx=1)
    _add_bevel_box(bm, center=(op_x - 0.013, op_y - 0.002, -0.114), size=(0.026, 0.018, 0.014), bevel_w=0.0025, mat_idx=1)
    _add_cylinder(bm, (op_x - 0.026, op_y - 0.002, -0.114), (op_x - 0.030, op_y - 0.002, -0.114),
                  0.0048, 0.0048, segs=16, mat_idx=0, uv_rect=(0.08, 0.14, 0.80, 0.86))

    # --- Forward-Left Multi-Lever Throttle Quadrant & Illuminated Lower-Left Avionics Slope (Ref 1 mid-left!) ---
    _add_bevel_box(
        bm, center=(-0.450, 1.260, -0.405), size=(0.155, 0.340, 0.165),
        rot_euler=(math.radians(-14.0), math.radians(-18.0), math.radians(8.0)),
        bevel_w=0.010, bevel_segs=2, mat_idx=0, uv_rect=(0.0, 0.9, 0.0, 0.65),
    )
    for idx, lx in enumerate((-0.445, -0.405)):
        p_base = Vector((lx, 1.245, -0.355))
        p_tip = Vector((lx, 1.210 + idx * 0.035, -0.252 - idx * 0.014))
        _add_cylinder(bm, p_base, p_tip, 0.0085, 0.0075, segs=16, mat_idx=1)
        _add_cylinder(bm, p_tip + Vector((-0.024, 0.0, 0.0)), p_tip + Vector((0.024, 0.0, 0.0)),
                      0.013, 0.013, segs=20, bevel_caps=0.003, mat_idx=1)
    # Crisp 2-row illuminated forward-left tactical indicator pips (exact match to glowing pips on lower-left of Ref 1!)
    for ri in range(3):
        for ci in range(2):
            px_p = -0.400 + ci * 0.022
            py_p = 1.320 + ri * 0.024
            pz_p = -0.340 - ri * 0.024
            u_lo = 0.05 + ((ri * 2 + ci) % 4) * 0.16
            _add_bevel_box(
                bm, center=(px_p, py_p, pz_p), size=(0.011, 0.007, 0.009),
                rot_euler=(math.radians(-20.0), math.radians(-16.0), math.radians(14.0)),
                bevel_w=0.001, bevel_segs=1, mat_idx=0,
                uv_rect=(u_lo, u_lo + 0.04, 0.84, 0.90),
            )

    obj = _new_obj("LAAT_Forward_Coaming", bm, [mats["console"], mats["gunmetal"]], smooth=True, auto_box_uv=False)
    return obj, dial_hud_frames, pod_hud_frame


# ==============================================================================
# 8. FOREGROUND REAR-PILOT CONSOLE SILL, 3 RECESSED MFDS, SILL PAD, SIDE CONSOLES & STICK
# ==============================================================================

def _add_recessed_mfd_bay(bm, center, rot_euler, scr_w, scr_h, bez_w=0.014, depth=0.013,
                          mat_bezel=0, mat_dark=1):
    # Builds a zero-floating chamfered dark-gunmetal MFD bezel housing recessed cleanly into the console!
    # NOTE: negative rot_x pitches normal UPWARD toward pilot eyes (+Z, -Y)!
    # Positive rot_z yaws normal INWARD (+X) for left-side screens; negative rot_z yaws INWARD (-X) for right-side screens!
    c = Vector(center)
    rot_m = Euler(rot_euler, "XYZ").to_matrix()
    right = (rot_m @ Vector((1.0, 0.0, 0.0))).normalized()
    up = (rot_m @ Vector((0.0, 0.0, 1.0))).normalized()
    normal = (rot_m @ Vector((0.0, -1.0, 0.0))).normalized()  # faces pilot!
    if right.cross(up).dot(normal) < 0:
        right = -right

    # Solid dark recessed housing body strictly BEHIND screen (center - normal * 0.024)
    _add_bevel_box(
        bm, center=c - normal * 0.024,
        size=(scr_w + bez_w * 2.2, 0.044, scr_h + bez_w * 2.2),
        rot_euler=rot_euler, bevel_w=0.006, bevel_segs=2, mat_idx=mat_bezel,
    )
    # 4 chamfered outer bezel frame walls creating crisp 10mm physical recess around screen!
    for (ox, oz, bw, bh) in [
        (0.0,  (scr_h + bez_w) * 0.5, scr_w + bez_w * 2.0, bez_w),
        (0.0, -(scr_h + bez_w) * 0.5, scr_w + bez_w * 2.0, bez_w),
        (-(scr_w + bez_w) * 0.5, 0.0, bez_w, scr_h),
        ( (scr_w + bez_w) * 0.5, 0.0, bez_w, scr_h),
    ]:
        bc = c + right * ox + up * oz + normal * (depth * 0.45)
        _add_bevel_box(
            bm, center=bc, size=(bw, depth, bh),
            rot_euler=rot_euler, bevel_w=0.0028, bevel_segs=2, mat_idx=mat_bezel,
        )

    # 5 micro backlit tactile push-buttons along bottom bezel lip
    for bi in range(5):
        bx = (-0.36 + bi * 0.18) * scr_w
        bp = c + right * bx - up * (scr_h * 0.5 + bez_w * 0.50) + normal * (depth * 0.92)
        _add_bevel_box(
            bm, center=bp, size=(0.012, 0.005, 0.0065),
            rot_euler=rot_euler, bevel_w=0.001, bevel_segs=1,
            mat_idx=mat_dark, uv_rect=(0.04 + bi * 0.16, 0.14 + bi * 0.16, 0.78, 0.94),
        )
    # 4 corner micro hex rivets on bezel
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            rp = c + right * (sx * (scr_w * 0.5 + bez_w * 0.55)) + up * (sz * (scr_h * 0.5 + bez_w * 0.55)) + normal * (depth * 0.85)
            _add_cylinder(bm, rp, rp + normal * 0.003, 0.0030, 0.0026, segs=10, mat_idx=mat_bezel)

    # Screen quad lies 2mm proud of dark backing, ~8mm recessed inside bezel rim -> ZERO floating, ZERO z-fight!
    return (c + normal * 0.0020, right, up, scr_w, scr_h)


def _build_rear_console_and_controls(mats):
    # mat 0 = LAAT_Gunmetal, mat 1 = LAAT_Console_Dark
    bm = bmesh.new()

    # --- A. Stepped Armored Rear-Pilot Console Sill & 3-Bay Deck (Ref 1 foreground!) ---
    # Chassis sits cleanly BEHIND the tilted MFD planes (Y >= 0.75m, rot_x = -26 deg, wrapped INWARD around pilot!)
    # Top sill brow stays strictly at Z <= -0.214m (-20.3 deg) -> ALL 3 forward dials & Clone Pilot shoulder 100% clear!
    # Center console core behind S_VITALS (compact sculpted height -> clean underside!)
    _add_bevel_box(
        bm, center=(-0.014, 0.778, -0.305), size=(0.310, 0.165, 0.188),
        rot_euler=(math.radians(-26.0), 0.0, 0.0), bevel_w=0.012, bevel_segs=3, mat_idx=0,
    )
    # Angled left console wing behind S_ABILITIES + S_SILL_PAD (yaw +14 deg inward!)
    _add_bevel_box(
        bm, center=(-0.338, 0.742, -0.308), size=(0.365, 0.165, 0.182),
        rot_euler=(math.radians(-26.0), 0.0, math.radians(14.0)), bevel_w=0.012, bevel_segs=3, mat_idx=0,
    )
    # Angled right console wing behind S_RADAR + right auxiliary switches (yaw -14 deg inward!)
    _add_bevel_box(
        bm, center=(0.318, 0.742, -0.308), size=(0.365, 0.165, 0.182),
        rot_euler=(math.radians(-26.0), 0.0, math.radians(-14.0)), bevel_w=0.012, bevel_segs=3, mat_idx=0,
    )
    # Lower console pedestal knee shroud closing cleanly down to cockpit floor below MFDs
    _add_bevel_box(
        bm, center=(0.0, 0.785, -0.545), size=(1.02, 0.250, 0.360),
        bevel_w=0.012, bevel_segs=2, mat_idx=0,
    )

    # Sleek Chamfered Armored Upper Sill Glare-Shield Brow Cap seated cleanly flush atop MFDs (ZERO shadow over screen text!)
    _add_bevel_box(
        bm, center=(-0.014, 0.768, -0.208), size=(0.560, 0.120, 0.018),
        rot_euler=(math.radians(-6.0), 0.0, 0.0), bevel_w=0.005, bevel_segs=2, mat_idx=0,
    )
    for side in (-1.0, 1.0):
        _add_bevel_box(
            bm, center=(side * 0.422, 0.720, -0.214), size=(0.320, 0.120, 0.018),
            rot_euler=(math.radians(-8.0), 0.0, math.radians(-side * 15.0)), bevel_w=0.005, bevel_segs=2, mat_idx=0,
        )

    # Signature Exposed Brushed-Steel Vertical Structural Gusset / Fastener Strips BETWEEN MFD Bays (Ref 1!)
    for (rx, ry, ryaw) in [
        (-0.338, 0.648,  14.0),
        (-0.132, 0.674,   5.0),
        ( 0.104, 0.674,  -5.0),
        ( 0.312, 0.648, -14.0),
    ]:
        _add_bevel_box(
            bm, center=(rx, ry, -0.280), size=(0.022, 0.024, 0.150),
            rot_euler=(math.radians(-26.0), 0.0, math.radians(ryaw)), bevel_w=0.0035, bevel_segs=2,
            mat_idx=1, uv_rect=(0.0, 1.0, 0.67, 0.715),
        )
        # Exposed hex bolt heads along each vertical brushed-steel strip
        rot_g = Euler((math.radians(-26.0), 0.0, math.radians(ryaw)), "XYZ").to_matrix()
        g_up = rot_g @ Vector((0.0, 0.0, 1.0))
        g_n = rot_g @ Vector((0.0, -1.0, 0.0))
        for off_z in (-0.052, -0.018, 0.018, 0.052):
            bp = Vector((rx, ry, -0.280)) + g_up * off_z + g_n * 0.012
            _add_cylinder(bm, bp, bp + g_n * 0.004, 0.0036, 0.0032, segs=10, mat_idx=0)

    # --- B. 3 Crisp Recessed Rear-Pilot Republic Tactical MFDs + Lower-Left Sill Keypad ---
    # Rotated -26 deg X (tilted UPWARD straight into pilot eyes!) and wrapped INWARD (+-11 deg Z)!
    # Bottom bezel sits at -32.8 deg (ZERO clipping on 66 deg FOV 16:9!)
    mfd_abilities = _add_recessed_mfd_bay(
        bm, center=(-0.236, 0.662, -0.278),
        rot_euler=(math.radians(-26.0), 0.0, math.radians(11.0)),
        scr_w=0.126, scr_h=0.118, bez_w=0.012, depth=0.012, mat_bezel=0, mat_dark=1,
    )
    mfd_vitals = _add_recessed_mfd_bay(
        bm, center=(-0.014, 0.678, -0.275),
        rot_euler=(math.radians(-26.0), 0.0, 0.0),
        scr_w=0.132, scr_h=0.120, bez_w=0.012, depth=0.012, mat_bezel=0, mat_dark=1,
    )
    mfd_radar = _add_recessed_mfd_bay(
        bm, center=(0.208, 0.662, -0.278),
        rot_euler=(math.radians(-26.0), 0.0, math.radians(-11.0)),
        scr_w=0.124, scr_h=0.116, bez_w=0.012, depth=0.012, mat_bezel=0, mat_dark=1,
    )
    # Flush Lower-Left Foreground Sill Illuminated Switch Keypad (EXACT match to bottom-left of Ref 1!)
    sill_pad = _add_recessed_mfd_bay(
        bm, center=(-0.398, 0.630, -0.266),
        rot_euler=(math.radians(-38.0), 0.0, math.radians(18.0)),
        scr_w=0.062, scr_h=0.076, bez_w=0.0085, depth=0.0085, mat_bezel=0, mat_dark=1,
    )
    # Symmetrical Right-Wing Tactile Weapons & Avionics Switch Cluster (6 physical illuminated keys + 2 rotary knobs!)
    rw_c = Vector((0.376, 0.630, -0.266))
    rw_eul = (math.radians(-38.0), 0.0, math.radians(-18.0))
    rw_rot = Euler(rw_eul, "XYZ").to_matrix()
    rw_r = (rw_rot @ Vector((1.0, 0.0, 0.0))).normalized()
    rw_u = (rw_rot @ Vector((0.0, 0.0, 1.0))).normalized()
    rw_n = (rw_rot @ Vector((0.0, -1.0, 0.0))).normalized()
    # Chamfered recessed switch bezel housing mirroring left sill pad
    _add_bevel_box(bm, center=rw_c - rw_n * 0.012, size=(0.080, 0.026, 0.094),
                   rot_euler=rw_eul, bevel_w=0.005, bevel_segs=2, mat_idx=0)
    # 6 physical glowing Republic push-buttons (2 cols x 3 rows) with exact per-button emissive UV centers!
    # Palette in LAAT_Console_Dark top band (py=16..270 -> v_bl=0.73..0.98):
    # row 0..4, col 0..15 -> solid illuminated centers at u=(14 + c*62 + 22)/1024, v=1 - (16 + r*54 + 17)/1024
    btn_uvs = [
        (0.034, 0.966),  # amber
        (0.215, 0.966),  # green
        (0.276, 0.966),  # cyan
        (0.095, 0.914),  # crimson
        (0.155, 0.914),  # green
        (0.034, 0.861),  # amber
    ]
    for bi in range(6):
        col_i = bi % 2
        row_i = bi // 2
        ox = (-0.017 if col_i == 0 else 0.017)
        oz = (0.026 - row_i * 0.020)
        bp = rw_c + rw_r * ox + rw_u * oz + rw_n * 0.003
        bu, bv = btn_uvs[bi]
        _add_bevel_box(
            bm, center=bp, size=(0.024, 0.008, 0.014), rot_euler=rw_eul,
            bevel_w=0.0018, bevel_segs=1, mat_idx=1,
            uv_rect=(bu - 0.004, bu + 0.004, bv - 0.004, bv + 0.004),
        )
    # Twin machined metallic rotary selector knobs below the 6 switches
    for kx in (-0.018, 0.018):
        kp = rw_c + rw_r * kx - rw_u * 0.032 + rw_n * 0.001
        _add_cylinder(bm, kp, kp + rw_n * 0.012, 0.0095, 0.0082, segs=18, mat_idx=0)

    # --- C. Detailed Left Throttle & Avionics Side Console + Right Avionics Side Console ---
    for side in (-1.0, 1.0):
        # Main sloped side console chassis running beside rear pilot seat
        _add_bevel_box(
            bm, center=(side * 0.565, 0.245, -0.445), size=(0.220, 0.880, 0.340),
            rot_euler=(0.0, math.radians(-side * 16.0), 0.0), bevel_w=0.014, bevel_segs=2, mat_idx=0,
        )
        # Backlit switch & indicator panel inlays recessed along top of left & right side consoles
        for yi, py in enumerate((-0.02, 0.20, 0.42)):
            _add_bevel_box(
                bm, center=(side * 0.535, py, -0.268), size=(0.125, 0.175, 0.016),
                rot_euler=(0.0, math.radians(-side * 16.0), 0.0), bevel_w=0.003, bevel_segs=1,
                mat_idx=1, uv_rect=(0.02 + yi * 0.28, 0.30 + yi * 0.28, 0.74, 0.98),
            )
            # Physical raised toggle guard bars & rotary knobs on side panels
            for ki in range(3):
                kx = side * (0.492 + ki * 0.036)
                _add_cylinder(
                    bm, (kx, py - 0.055 + ki * 0.045, -0.262),
                    (kx - side * 0.006, py - 0.055 + ki * 0.045, -0.242),
                    0.009, 0.008, segs=16, mat_idx=0,
                )

    # Rear-Pilot Main Left Sliding Throttle Quadrant & Ergonomic Ribbed Throttle Lever
    _add_bevel_box(
        bm, center=(-0.475, 0.365, -0.258), size=(0.088, 0.215, 0.052),
        rot_euler=(0.0, math.radians(14.0), 0.0), bevel_w=0.006, bevel_segs=2, mat_idx=0,
    )
    _add_cylinder(bm, (-0.470, 0.385, -0.242), (-0.445, 0.425, -0.175), 0.010, 0.009, segs=16, mat_idx=0)
    _add_cylinder(bm, (-0.492, 0.425, -0.175), (-0.398, 0.425, -0.175), 0.017, 0.017, segs=24, bevel_caps=0.004, mat_idx=1,
                  uv_rect=(0.0, 0.5, 0.0, 0.5))

    # --- D. Sculpted Center-Low Flight Control Stick / Gunship Yoke (X=0, Y=+0.45, Z=-0.62..-0.35) ---
    stick_base = Vector((0.0, 0.455, -0.625))
    # Corrugated rubber floor bellows boot (24 segs, 6 pleats!)
    boot_rings = []
    for bi in range(13):
        t = bi / 12.0
        rad = (0.068 - 0.038 * t) + 0.007 * math.sin(bi * math.pi)
        bz = stick_base.z + t * 0.095
        rv = [bm.verts.new(Vector((math.cos(2 * math.pi * k / 24) * rad,
                                   stick_base.y + math.sin(2 * math.pi * k / 24) * rad, bz)))
              for k in range(24)]
        boot_rings.append(rv)
    bf = []
    for bi in range(12):
        rA, rB = boot_rings[bi], boot_rings[bi + 1]
        for k in range(24):
            nk = (k + 1) % 24
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = 1
            bf.append(f)
    _apply_box_uv(bm, scale=4.0, v_min=0.0, v_max=0.5, faces=bf)

    # Metallic control column shaft + ergonomic angled fighter-gunship control grip
    _add_cylinder(bm, (0.0, 0.455, -0.535), (0.0, 0.435, -0.435), 0.016, 0.015, segs=24, mat_idx=0)
    _add_cylinder(bm, (0.0, 0.435, -0.435), (0.0, 0.415, -0.345), 0.022, 0.026, segs=24, bevel_caps=0.005, mat_idx=1,
                  uv_rect=(0.0, 0.4, 0.0, 0.4))
    # Sculpted grip top head + thumb hat switch + glowing red fire trigger button
    _add_bevel_box(bm, center=(0.0, 0.415, -0.342), size=(0.056, 0.048, 0.034),
                   rot_euler=(math.radians(-14.0), 0.0, 0.0), bevel_w=0.008, bevel_segs=2, mat_idx=0)
    _add_cylinder(bm, (-0.012, 0.398, -0.335), (-0.012, 0.386, -0.328), 0.008, 0.011, segs=16, mat_idx=0)
    _add_cylinder(bm, (0.014, 0.396, -0.338), (0.014, 0.385, -0.334), 0.0065, 0.0065, segs=16,
                  mat_idx=1, uv_rect=(0.08, 0.14, 0.78, 0.86))  # red ordnance button!

    obj = _new_obj("LAAT_Rear_Console", bm, [mats["gunmetal"], mats["console"]], smooth=True, auto_box_uv=False)
    return obj, (mfd_abilities, mfd_vitals, mfd_radar, sill_pad)


# ==============================================================================
# 9. WATERTIGHT ENCLOSED COCKPIT TUB & EXTERIOR REPUBLIC NOSE ARMOR BROW
# ==============================================================================

def _build_cockpit_tub_and_exterior(mats):
    # 1. Watertight Cockpit Tub (floor, side armor walls, rear pilot seat + full rear bulkhead, nose bulkhead)
    bm = bmesh.new()

    # Main cockpit floor pan (from rear bulkhead Y=-0.46 all the way forward to nose Y=+2.04)
    _add_bevel_box(bm, center=(0.0, 0.78, -0.745), size=(1.36, 2.52, 0.065), bevel_w=0.008, mat_idx=0)
    # Raised floor anti-slip tread ribs
    for ry in np.linspace(-0.20, 1.70, 14):
        _add_bevel_box(bm, center=(0.0, float(ry), -0.708), size=(0.82, 0.022, 0.012), bevel_w=0.003, mat_idx=0)

    # Dual rudder pedal assemblies tucked below foreground console
    for side in (-1.0, 1.0):
        _add_bevel_box(bm, center=(side * 0.165, 0.620, -0.605), size=(0.088, 0.022, 0.135),
                       rot_euler=(math.radians(-22.0), 0.0, 0.0), bevel_w=0.004, mat_idx=0)

    # Thick Armored Left & Right Interior Side Walls (watertight from floor Z=-0.74 up to canopy sill Z=-0.30!)
    for side in (-1.0, 1.0):
        # Main vertical-sloped hull sidewall from Y=-0.46 to Y=+1.62
        _add_bevel_box(
            bm, center=(side * 0.695, 0.58, -0.525), size=(0.068, 2.12, 0.445),
            rot_euler=(0.0, math.radians(side * 6.0), 0.0), bevel_w=0.010, bevel_segs=2, mat_idx=0,
        )
        # Tapered forward nose sidewall closing Y=+1.55 to Y=+2.04
        _add_bevel_box(
            bm, center=(side * 0.475, 1.80, -0.545), size=(0.068, 0.54, 0.410),
            rot_euler=(0.0, math.radians(side * 8.0), math.radians(-side * 34.0)), bevel_w=0.010, mat_idx=0,
        )
        # Interior vertical structural armor ribs along side walls
        for ry in (-0.15, 0.35, 0.85, 1.24):
            _add_bevel_box(bm, center=(side * 0.652, ry, -0.495), size=(0.032, 0.048, 0.380), bevel_w=0.005, mat_idx=0)

    # Watertight Forward Nose Bulkhead beneath forward coaming & bubble bow (Y=+2.02, Z=-0.76..-0.34)
    _add_bevel_box(bm, center=(0.0, 2.01, -0.555), size=(1.08, 0.085, 0.420), bevel_w=0.012, mat_idx=0)

    # Watertight Full Rear Cabin Bulkhead behind rear pilot (Y=-0.44, full arch height up to Z=+0.56!)
    # Sculpted arched bulkhead matching rear canopy roll-hoop so looking behind in VR is 100% enclosed!
    bh_pts = []
    n_bh = 28
    for i in range(n_bh):
        s = -1.0 + 2.0 * i / float(n_bh - 1)
        ang = s * math.pi * 0.5
        bx = math.sin(ang) * 0.68
        bz = -0.34 + 0.88 * (max(0.0, math.cos(ang)) ** 0.78)
        bh_pts.append(Vector((bx, -0.43, bz)))
    # Add bottom floor corners to close full watertight bulkhead slab
    bh_poly = [Vector((0.68, -0.43, -0.75)), Vector((-0.68, -0.43, -0.75))] + bh_pts
    front_v = [bm.verts.new(p) for p in bh_poly]
    back_v = [bm.verts.new(p + Vector((0.0, -0.07, 0.0))) for p in bh_poly]
    f_fr = bm.faces.new(front_v)
    f_bk = bm.faces.new(list(reversed(back_v)))
    f_fr.material_index = 0
    f_bk.material_index = 0
    for i in range(len(front_v)):
        ni = (i + 1) % len(front_v)
        fs = bm.faces.new((front_v[i], back_v[i], back_v[ni], front_v[ni]))
        fs.material_index = 0

    # Rear pilot armored headrest & seat backrest tucked cleanly behind camera (Y=-0.30..-0.24, out of POV!)
    _add_bevel_box(bm, center=(0.0, -0.28, -0.34), size=(0.44, 0.09, 0.62), bevel_w=0.014, mat_idx=0)
    _add_bevel_box(bm, center=(0.0, -0.25,  0.04), size=(0.24, 0.07, 0.16), bevel_w=0.016, mat_idx=0)
    # Rear bulkhead structural ribbing & hatch framing
    for side in (-1.0, 1.0):
        _add_bevel_box(bm, center=(side * 0.42, -0.395, 0.02), size=(0.06, 0.04, 0.78), bevel_w=0.006, mat_idx=0)
    _add_bevel_box(bm, center=(0.0, -0.395, 0.24), size=(0.84, 0.04, 0.06), bevel_w=0.006, mat_idx=0)

    tub_obj = _new_obj("LAAT_Cockpit_Tub", bm, [mats["gunmetal"]], smooth=True, auto_box_uv=True, uv_scale=1.2)

    # 2. Exterior Republic Cream-White + Crimson LAAT/i Nose Armor Brow (strictly below forward glass horizon!)
    bm_e = bmesh.new()
    # Sculpted curved LAAT/i nose cowling extending forward from Y=+1.65 to Y=+2.82, dipping from Z=-0.34 to Z=-0.68
    n_y = 14
    n_x = 24
    nose_grid = []
    for yi in range(n_y):
        ty = yi / float(n_y - 1)
        y = 1.65 + ty * 1.18
        half_w = 0.74 * (1.0 - 0.56 * (ty ** 1.35))
        z_top = -0.345 - 0.26 * (ty ** 1.25)
        z_bot = -0.78 + 0.08 * ty
        row = []
        for xi in range(n_x):
            tx = -1.0 + 2.0 * xi / float(n_x - 1)
            ang = tx * math.pi * 0.5
            x = math.sin(ang) * half_w
            # Rounded upper-deck brow curving down along nose flanks
            z = z_bot + (z_top - z_bot) * (max(0.0, math.cos(ang)) ** 0.55)
            row.append(bm_e.verts.new(Vector((x, y, z))))
        nose_grid.append(row)

    uv_e = bm_e.loops.layers.uv.verify()
    for yi in range(n_y - 1):
        for xi in range(n_x - 1):
            rA, rB = nose_grid[yi], nose_grid[yi + 1]
            f = bm_e.faces.new((rA[xi], rA[xi + 1], rB[xi + 1], rB[xi]))
            f.material_index = 0
            # Map central nose livery band (|tx| < 0.28) onto Republic crimson stripe (u in 0.58..0.95)!
            tx_mid = abs(-1.0 + 2.0 * (xi + 0.5) / float(n_x - 1))
            if tx_mid < 0.24 or (0.64 < tx_mid < 0.78):
                u0, u1 = 0.60, 0.94
            else:
                u0, u1 = 0.04, 0.50
            va = yi / float(n_y - 1)
            vb = (yi + 1) / float(n_y - 1)
            for lp, uv in zip(f.loops, [(u0, va), (u1, va), (u1, vb), (u0, vb)]):
                lp[uv_e].uv = uv

    # Exterior armored side hull cowling skirts outside the cockpit sills (so VR side-look sees real Republic hull!)
    for side in (-1.0, 1.0):
        _add_bevel_box(
            bm_e, center=(side * 0.76, 0.72, -0.54), size=(0.08, 2.38, 0.46),
            rot_euler=(0.0, math.radians(-side * 12.0), 0.0), bevel_w=0.014, bevel_segs=2,
            mat_idx=0, uv_rect=(0.04, 0.50, 0.0, 1.0),
        )
        # Signature LAAT/i Republic crimson outer flank stripe trim
        _add_bevel_box(
            bm_e, center=(side * 0.79, 1.15, -0.44), size=(0.03, 1.40, 0.11),
            rot_euler=(0.0, math.radians(-side * 12.0), 0.0), bevel_w=0.006, bevel_segs=2,
            mat_idx=0, uv_rect=(0.60, 0.94, 0.0, 1.0),
        )
        # Subtle exterior lower chin-turret root blisters on far outer lower nose
        _add_cylinder(
            bm_e, (side * 0.54, 2.15, -0.58), (side * 0.64, 2.48, -0.62),
            0.105, 0.068, segs=24, bevel_caps=0.012, mat_idx=0, uv_rect=(0.04, 0.50, 0.0, 1.0),
        )

    ext_obj = _new_obj("LAAT_Exterior_Nose", bm_e, [mats["hull"]], smooth=True, auto_box_uv=False)
    return tub_obj, ext_obj


# ==============================================================================
# 10. SINGLE UNIFIED DIEGETIC HUD SCREEN MESH (LAAT_Console_HUD / LAAT_cockpit-HUD)
# ==============================================================================

def _add_hud_quad(bm, uv_layer, center, right, up, w, h, px0, py0, px1, py1):
    # Maps exact Godot 512x512 pixel rect (px0..px1, py0..py1) upright & non-mirrored!
    # Blender v = 1.0 - py / 512.0 (smaller py = top = larger v!)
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


def _add_hud_disc(bm, uv_layer, center, right, up, radius, px0, py0, px1, py1, segs=32):
    # Inscribed circular disc inside 90x90 Godot pixel box (px0..px1, py0..py1)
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


def _build_hud_mesh(mats, rear_frames, dial_frames, pod_frame):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    mfd_abilities, mfd_vitals, mfd_radar, sill_pad = rear_frames

    # 1. S_ABILITIES (px: 8..248, py: 8..244)
    _add_hud_quad(bm, uv_layer, *mfd_abilities, 8, 8, 248, 244)
    # 2. S_VITALS (px: 260..504, py: 8..244)
    _add_hud_quad(bm, uv_layer, *mfd_vitals, 260, 8, 504, 244)
    # 3. S_RADAR (px: 8..200, py: 260..448)
    _add_hud_quad(bm, uv_layer, *mfd_radar, 8, 260, 200, 448)
    # 4-6. Forward Coaming 3 Round Analog Dials (exact inscribed 90x90 boxes!)
    _add_hud_disc(bm, uv_layer, *dial_frames[0], 214, 260, 304, 350, segs=32)
    _add_hud_disc(bm, uv_layer, *dial_frames[1], 314, 260, 404, 350, segs=32)
    _add_hud_disc(bm, uv_layer, *dial_frames[2], 414, 260, 504, 350, segs=32)
    # 7. S_POD_MFD (px: 214..382, py: 364..500)
    _add_hud_quad(bm, uv_layer, *pod_frame, 214, 364, 382, 500)
    # 8. S_SILL_PAD (px: 396..504, py: 364..500)
    _add_hud_quad(bm, uv_layer, *sill_pad, 396, 364, 504, 500)

    # Do NOT recalculate face normals blindly if it could flip isolated single-sided quads; verify winding!
    mesh = bpy.data.meshes.new("LAAT_Console_HUD")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mats["hud"])
    mesh.polygons.foreach_set("use_smooth", [False] * len(mesh.polygons))
    obj = bpy.data.objects.new("LAAT_Console_HUD", mesh)
    bpy.context.collection.objects.link(obj)
    return obj


# ==============================================================================
# 11. STUDIO 6-PANEL VERIFICATION RENDER & CONTACT SHEET
# ==============================================================================

def _setup_lighting_and_sky():
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Punchy"
    scene.view_settings.exposure = 0.15

    # Bright Episode II / Battlefront II daylight sky background (clear bright sky outside canopy!)
    world = bpy.data.worlds.new("LAAT_Studio_World")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    w_out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.45

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.58, 0.68, 0.80, 1.0)  # misty warm horizon
    e1 = ramp.color_ramp.elements.new(0.18)
    e1.color = (0.42, 0.66, 0.90, 1.0)  # bright sky lower
    ramp.color_ramp.elements[1].position = 0.72
    ramp.color_ramp.elements[1].color = (0.20, 0.44, 0.78, 1.0)  # deep zenith blue

    nt.links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], w_out.inputs["Surface"])

    # Warm bright sunlight from upper-front-right (glints off helmet crest & arch bevels just like Ref 1!)
    sun_d = bpy.data.lights.new("KeySun", type="SUN")
    sun_d.energy = 4.2
    sun_d.color = (1.0, 0.95, 0.86)
    sun_d.angle = math.radians(2.5)
    sun_o = bpy.data.objects.new("KeySun", sun_d)
    sun_o.rotation_euler = (math.radians(48.0), math.radians(-18.0), math.radians(-42.0))
    bpy.context.collection.objects.link(sun_o)

    # Cool sky bounce fill from upper-left
    fill_d = bpy.data.lights.new("SkyFill", type="AREA")
    fill_d.energy = 38.0
    fill_d.color = (0.76, 0.88, 1.0)
    fill_d.size = 2.6
    fill_o = bpy.data.objects.new("SkyFill", fill_d)
    fill_o.location = (-1.6, 0.8, 1.6)
    fill_o.rotation_euler = (math.radians(52.0), 0.0, math.radians(-58.0))
    bpy.context.collection.objects.link(fill_o)

    # Subtle warm interior cockpit bounce light (mimicking ship_catalog.gd cockpit OmniLight!)
    in_d = bpy.data.lights.new("CockpitBounce", type="POINT")
    in_d.energy = 14.0
    in_d.color = (1.0, 0.86, 0.72)
    in_d.shadow_soft_size = 0.25
    in_o = bpy.data.objects.new("CockpitBounce", in_d)
    in_o.location = (0.0, 0.35, 0.14)
    bpy.context.collection.objects.link(in_o)

    # Forward bay rim light to bring out Clone Pilot breather hoses & dark seat details cleanly
    rim_d = bpy.data.lights.new("ForwardBayFill", type="POINT")
    rim_d.energy = 12.0
    rim_d.color = (0.88, 0.92, 1.0)
    rim_d.shadow_soft_size = 0.28
    rim_o = bpy.data.objects.new("ForwardBayFill", rim_d)
    rim_o.location = (-0.30, 0.88, 0.22)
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
    cam_obj.data.clip_end = 100.0


def _render_studio_contact_sheet(all_objs):
    _setup_lighting_and_sky()
    scene = bpy.context.scene
    cam_d = bpy.data.cameras.new("StudioCam")
    cam_o = bpy.data.objects.new("StudioCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o
    scene.render.image_settings.file_format = "PNG"

    # Hide glass temporarily on cutaway/side/top exterior angles ONLY? Keep glass visible on POV & close-up!
    glass_obj = bpy.data.objects.get("LAAT_Canopy_Glass")

    panel_w, panel_h = 800, 450  # 16:9 panels -> crisp 2400x900 3x2 contact sheet!
    scene.render.resolution_x = panel_w
    scene.render.resolution_y = panel_h
    scene.render.resolution_percentage = 100

    views = [
        # 1. Exact Godot Flatscreen 66 deg FOV 16:9 Pilot POV!
        ("1. PILOT POV (66 deg FOV, 16:9 + Reticle & +-14x[-5..+24] Window)",
         (0.0, 0.095, 0.012), (0.0, 5.095, 0.012), 66.0, True, True),
        # 2. Reference-Angle Close-Up: Clone Pilot Helmet/Hoses + Seat Roll-Bar + Coaming Dials + Pod + Optical Mount
        ("2. HERO CLOSE-UP: Clone Pilot, Breather Hoses, Dials, Pod & Ref2 Mount",
         (-0.08, 0.42, -0.04), (0.14, 1.24, -0.22), 44.0, True, False),
        # 3. Foreground Rear-Pilot Console & 3 MFDs + Lower-Left Sill Keypad Close-Up
        ("3. REAR CONSOLE & 3 RECESSED MFDs + SILL PAD (UV Verification)",
         (-0.02, 0.14, 0.04), (-0.03, 0.67, -0.285), 54.0, True, False),
        # 4. 3/4 Overall Cutaway (Episode II Helmet Profile, Cog Emblem, Maroon Coaming & Exterior Nose!)
        ("4. 3/4 OVERVIEW (Episode II Helmet Profile, Cog Emblem & Maroon Coaming)",
         (-1.45, 2.15, 0.62), (0.12, 1.05, -0.22), 40.0, False, False),
        # 5. Side Elevation (Left Side View showing stepped tandem layout & Episode II helmet crest/cog!)
        ("5. SIDE ELEVATION (Tandem Step, Maroon Rim & Clone Pilot Side Profile)",
         (-2.45, 0.95, 0.02), (0.05, 0.95, -0.18), 42.0, False, False),
        # 6. Top-Down Plan View
        ("6. TOP-DOWN PLAN (Symmetry, Watertight Tub & Sightline Clearance)",
         (0.0, 0.85, 2.95), (0.0, 0.86, -0.25), 48.0, False, False),
    ]

    rendered_imgs = []
    font_lbl = _load_pil_font(17)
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
            # Draw exact mathematical center crosshair AND +-14 deg H x [-5..+24 deg] V clear combat window box!
            cx, cy = panel_w * 0.5, panel_h * 0.5
            fy = (panel_h * 0.5) / math.tan(math.radians(fov_v * 0.5))
            x_l = cx - fy * math.tan(math.radians(14.0))
            x_r = cx + fy * math.tan(math.radians(14.0))
            y_t = cy - fy * math.tan(math.radians(24.0))
            y_b = cy + fy * math.tan(math.radians(5.0))
            # Subtle dashed green combat window indicator
            dr.rectangle([x_l, y_t, x_r, y_b], outline=(70, 255, 130), width=2)
            dr.text((x_l + 6, y_t + 4), "CLEAR COMBAT WINDOW (+-14H, -5..+24V)", fill=(120, 255, 160), font=font_sm)
            # Center aiming crosshair reticle at (0, 0)
            dr.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], outline=(255, 196, 60), width=2)
            dr.line([(cx - 22, cy), (cx - 7, cy)], fill=(255, 196, 60), width=2)
            dr.line([(cx + 7, cy), (cx + 22, cy)], fill=(255, 196, 60), width=2)
            dr.line([(cx, cy - 22), (cx, cy - 7)], fill=(255, 196, 60), width=2)
            dr.line([(cx, cy + 7), (cx, cy + 22)], fill=(255, 196, 60), width=2)

        # Crisp dark caption bar at top of each panel
        dr.rectangle([0, 0, panel_w, 28], fill=(10, 12, 16))
        dr.text((10, 5), title, fill=(242, 246, 252), font=font_lbl)
        rendered_imgs.append(im)

    if glass_obj is not None:
        glass_obj.hide_render = False

    # Assemble 3x2 contact sheet (2400x900)
    sheet = Image.new("RGB", (panel_w * 3, panel_h * 2), (16, 18, 22))
    for idx, im in enumerate(rendered_imgs):
        col = idx % 3
        row = idx // 3
        sheet.paste(im, (col * panel_w, row * panel_h))
    sheet.save(OUT_STUDIO, format="PNG")
    print(f"[STUDIO] Saved 6-panel verification contact sheet -> {OUT_STUDIO}")


# ==============================================================================
# 12. MAIN BUILD, VALIDATION & PACKED GLB EXPORT
# ==============================================================================

def main():
    # Reset scene cleanly
    bpy.ops.wm.read_factory_settings(use_empty=True)

    print("[LAAT v0.23.2] Synthesizing 2K/1K PBR textures & materials...")
    mats = _build_all_materials()

    print("[LAAT v0.23.2] Sculpting film-reference LAAT/i tandem cockpit geometry...")
    arch_obj = _build_main_u_arch(mats)
    sec_obj, rim_obj = _build_secondary_frame_and_burgundy_rim(mats)
    glass_obj = _build_canopy_glass(mats)
    pilot_obj = _build_clone_pilot(mats)
    seat_obj = _build_copilot_seat(mats)
    coam_obj, dial_frames, pod_frame = _build_forward_coaming(mats)
    rear_obj, rear_frames = _build_rear_console_and_controls(mats)
    tub_obj, ext_obj = _build_cockpit_tub_and_exterior(mats)
    hud_obj = _build_hud_mesh(mats, rear_frames, dial_frames, pod_frame)

    export_objs = [
        arch_obj, sec_obj, rim_obj, glass_obj, pilot_obj,
        seat_obj, coam_obj, rear_obj, tub_obj, ext_obj, hud_obj,
    ]

    # --- Strict Automated Audit: Naming, Tri Count, Bounding Box, UV Integrity ---
    tot_tris = 0
    bb_min = Vector((1e9, 1e9, 1e9))
    bb_max = Vector((-1e9, -1e9, -1e9))

    for obj in export_objs:
        nlow = obj.name.lower()
        if obj.name != "LAAT_Canopy_Glass":
            assert not any(k in nlow for k in ("glass", "canopy", "window")), f"Forbidden glass name: {obj.name}"
        if obj.name != "LAAT_Console_HUD":
            assert "hud" not in nlow, f"Forbidden hud name: {obj.name}"
        for mat in obj.data.materials:
            mlow = mat.name.lower()
            if mat.name != "LAAT_Canopy_Glass":
                assert not any(k in mlow for k in ("glass", "canopy", "window")), f"Forbidden glass mat: {mat.name}"
            if mat.name != "LAAT_cockpit-HUD":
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

    # Verify HUD UV bounds & normals pointing toward pilot (-Y)
    hud_uv = hud_obj.data.uv_layers.active.data
    u_vals = [d.uv.x for d in hud_uv]
    v_vals = [d.uv.y for d in hud_uv]
    neg_y_faces = sum(1 for p in hud_obj.data.polygons if p.normal.y < 0.0)
    print(f"[AUDIT] Total Triangles: {tot_tris}")
    print(f"[AUDIT] BBox Blender (X,Y,Z): min=({bb_min.x:.3f}, {bb_min.y:.3f}, {bb_min.z:.3f}) "
          f"max=({bb_max.x:.3f}, {bb_max.y:.3f}, {bb_max.z:.3f})")
    print(f"[AUDIT] HUD UVs: u=[{min(u_vals):.4f}..{max(u_vals):.4f}], v=[{min(v_vals):.4f}..{max(v_vals):.4f}], "
          f"faces_toward_pilot={neg_y_faces}/{len(hud_obj.data.polygons)}")

    # Select ONLY cockpit geometry for clean GLB export (before adding studio camera/lights!)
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
        export_image_quality=90,
    )
    glb_mb = os.path.getsize(OUT_GLB) / (1024.0 * 1024.0)
    print(f"[EXPORT] Done! File size: {glb_mb:.2f} MB ({os.path.getsize(OUT_GLB)} bytes)")

    # Render 6-panel studio verification contact sheet
    _render_studio_contact_sheet(export_objs)


if __name__ == "__main__":
    main()
