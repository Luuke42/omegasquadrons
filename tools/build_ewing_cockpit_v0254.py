# ==============================================================================
# Omega Squadrons v0.25.4 - XHigh Film-Reference AAA New Republic E-Wing Cockpit
# Star Wars: Ahsoka / New Republic FreiTek E-Wing Escort Starfighter
#
# Built for Blender 5.3.1 -> Packed GLB for Godot 4 (cockpits/ewing.glb)
# Strictly 7-bit ASCII. Zero primitive placeholders. Target: 35,000-50,000 tris.
# ==============================================================================

import os
import math
import tempfile
import bpy
import bmesh
from mathutils import Vector, Matrix
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

OUT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\cockpits\ewing.glb"
OUT_STUDIO = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0254_ewing_cockpit_studio.png"
)

TEX_DIR = os.path.join(tempfile.gettempdir(), "ewing_cockpit_v0254_tex")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(os.path.dirname(OUT_STUDIO), exist_ok=True)

# Exact 512x512 pixel rect dictionary for Ewing_cockpit-HUD
# Identical to _draw_ewing_native() in scripts/flight/cockpit_diegetic_hud.gd
HUD_RECTS = {
    "E_MAIN_SQUARE":  (212, 168, 500, 456),  # 288x288 (1:1) huge center-right tactical computer display
    "E_BLUE_SCHEM":   (8,   296, 196, 456),  # 188x160 lower-left vivid cobalt-blue E-Wing wireframe schematic
    "E_GYRO_ROUND":   (8,   112, 176, 280),  # 168x168 (1:1) mid-left protruding steel round gyro/radar dial
    "E_TOP_GLARE":    (8,   8,   292, 96),   # 284x88 top-left glare pod (4 horizontal orange LED bars + glyphs)
    "E_TOP_BARS":     (304, 8,   504, 108),  # 200x100 top-right dual green-amber-red segmented power/heat bars
    "E_MID_COL":      (180, 112, 208, 288),  # 28x176 vertical column: 3 glowing violet arrow buttons + 3 ability status pips!
    "E_SIDE_STRIPS":  (8,   464, 504, 504),  # 496x40 port & starboard lower cockpit side-rail tactical LED strips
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
    return np.stack([
        np.clip((nx * 0.5 + 0.5) * 255.0, 0, 255),
        np.clip((ny * 0.5 + 0.5) * 255.0, 0, 255),
        np.clip((nz * 0.5 + 0.5) * 255.0, 0, 255),
    ], axis=-1).astype(np.uint8)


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


def _gen_black_anodized_2k():
    # 2048x2048 anodized black aerospace aluminum with directional brushed grain,
    # metallic edge chipping & micro-scratches (exact Ref 3 & Ref 4 physical response!)
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=601)
    n2 = _fbm_noise(S, S, 5, seed=607)
    n3 = _fbm_noise(S, S, 4, seed=613)

    # Fine directional brushed-aluminum micro-grain
    rng_b = np.random.default_rng(619)
    br = rng_b.normal(0.0, 1.0, (S, 96)).astype(np.float32)
    brush = np.asarray(
        Image.fromarray(np.clip(br * 44 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    rng = np.random.default_rng(617)
    sc_im = Image.new("L", (S, S), 0)
    sd = ImageDraw.Draw(sc_im)
    for _ in range(1500):
        x0 = int(rng.integers(0, S))
        y0 = int(rng.integers(0, S))
        ang = float(rng.uniform(0.0, math.pi * 2.0))
        ln = float(rng.uniform(10.0, 78.0))
        x1 = int(x0 + math.cos(ang) * ln)
        y1 = int(y0 + math.sin(ang) * ln)
        sd.line([(x0, y0), (x1, y1)], fill=int(rng.integers(95, 235)), width=1)

    panel_im = Image.new("L", (S, S), 210)
    edge_im = Image.new("L", (S, S), 0)
    pd = ImageDraw.Draw(panel_im)
    ed = ImageDraw.Draw(edge_im)
    step = 256
    for x in range(0, S, step):
        pd.line([(x, 0), (x, S)], fill=22, width=4)
        ed.line([(x + 4, 0), (x + 4, S)], fill=210, width=4)
    for y in range(0, S, step):
        pd.line([(0, y), (S, y)], fill=22, width=4)
        ed.line([(0, y + 4), (S, y + 4)], fill=210, width=4)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(0.9)), dtype=np.float32) / 255.0
    seam = np.clip((0.75 - panel) * 1.8, 0.0, 1.0)
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.3)), dtype=np.float32) / 255.0
    scratches = np.asarray(sc_im.filter(ImageFilter.GaussianBlur(0.4)), dtype=np.float32) / 255.0

    wear = np.clip(edge * (0.34 + 1.35 * np.clip(n2 - 0.40, 0.0, 1.0)) + scratches * 0.54, 0.0, 1.0)
    base_v = 24.0 + (n1 - 0.5) * 12.0 + brush * 10.0 + (n3 - 0.5) * 6.0
    r = base_v * (1.0 - wear * 0.72) + 178.0 * (wear * 0.72)
    g = (base_v + 1.5) * (1.0 - wear * 0.72) + 182.0 * (wear * 0.72)
    b = (base_v + 4.0) * (1.0 - wear * 0.72) + 190.0 * (wear * 0.72)

    ao = 0.44 + 0.56 * panel
    albedo_u8 = np.clip(np.stack([r * ao, g * ao, b * ao], axis=-1), 0, 255).astype(np.uint8)
    # Satin anodized flats 0.26..0.44, exposed bare metal scratches ~0.18, dusty panel seams ~0.65
    rough = np.clip(0.34 + (n1 - 0.5) * 0.16 + brush * 0.08 - wear * 0.16 + seam * 0.30, 0.16, 0.68)
    # Anodized flats metallic 0.52..0.64, chipped edges/scratches spiking to 0.92, dusty seams lower
    metal = np.clip(0.58 + (n3 - 0.5) * 0.12 + wear * 0.36 - seam * 0.34, 0.22, 0.94)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    height = panel * 0.54 + n2 * 0.20 + brush * 0.18 + n3 * 0.10 - scratches * 0.16
    normal_u8 = _height_to_normal(height, strength=3.1)

    return (
        _save_tex(albedo_u8, "ewing_black_metal_col.jpg", quality=92),
        _save_tex(orm, "ewing_black_metal_orm.jpg", quality=90),
        _save_tex(normal_u8, "ewing_black_metal_nrm.png", is_png=True),
    )


def _gen_nr_hull_white_2k():
    # 2048x2048 New Republic painted white-grey hull plating + cobalt-blue accent band (Ref 1!)
    # Dielectric paint (metallic=0.12) with chipped bare-metal edge wear (metallic=0.86)
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=701)
    n2 = _fbm_noise(S, S, 4, seed=709)

    panel_im = Image.new("L", (S, S), 208)
    edge_im = Image.new("L", (S, S), 0)
    pd = ImageDraw.Draw(panel_im)
    ed = ImageDraw.Draw(edge_im)
    for k in range(0, S, 256):
        pd.line([(k, 0), (k, S)], fill=40, width=4)
        pd.line([(0, k), (S, k)], fill=40, width=4)
        ed.line([(k + 4, 0), (k + 4, S)], fill=200, width=4)
        ed.line([(0, k + 4), (S, k + 4)], fill=200, width=4)
    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.4)), dtype=np.float32) / 255.0
    chip = np.clip(edge * np.clip((n1 - 0.48) * 3.0, 0.0, 1.0), 0.0, 1.0)

    col = np.zeros((S, S, 3), dtype=np.float32)
    split = int(S * 0.72)
    grime = np.clip((n1 - 0.44) * 1.8, 0.0, 1.0)
    col[:, :split, 0] = 208.0 - grime[:, :split] * 42.0 + (n2[:, :split] - 0.5) * 14.0
    col[:, :split, 1] = 210.0 - grime[:, :split] * 42.0 + (n2[:, :split] - 0.5) * 14.0
    col[:, :split, 2] = 214.0 - grime[:, :split] * 38.0 + (n2[:, :split] - 0.5) * 14.0
    col[:, split:, 0] = 24.0 + (n2[:, split:] - 0.5) * 14.0 - grime[:, split:] * 10.0
    col[:, split:, 1] = 88.0 + (n2[:, split:] - 0.5) * 18.0 - grime[:, split:] * 18.0
    col[:, split:, 2] = 192.0 + (n2[:, split:] - 0.5) * 20.0 - grime[:, split:] * 22.0

    # Expose bare machined alloy on chipped edges
    col = col * (1.0 - chip[..., None] * 0.75) + np.array([156.0, 160.0, 168.0], dtype=np.float32) * (chip[..., None] * 0.75)

    ao = 0.50 + 0.50 * panel
    albedo_u8 = np.clip(col * ao[..., None], 0, 255).astype(np.uint8)
    rough = np.clip(0.32 + grime * 0.14 + (n2 - 0.5) * 0.08 - chip * 0.12, 0.20, 0.52)
    metal = np.clip(0.12 + chip * 0.76, 0.10, 0.88)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    normal_u8 = _height_to_normal(panel * 0.62 + n2 * 0.30 - chip * 0.16, strength=2.6)

    return (
        _save_tex(albedo_u8, "ewing_nr_hull_col.jpg", quality=92),
        _save_tex(orm, "ewing_nr_hull_orm.jpg", quality=90),
        _save_tex(normal_u8, "ewing_nr_hull_nrm.png", is_png=True),
    )


def _gen_brushed_steel_1k():
    # 1024x1024 machined brushed titanium/steel (metallic=0.92, crisp brushed roughness 0.15..0.28!)
    S = 1024
    n1 = _fbm_noise(S, S, 4, seed=801)
    rng = np.random.default_rng(809)
    st = rng.normal(0.0, 1.0, (S, 48)).astype(np.float32)
    streak = np.asarray(
        Image.fromarray(np.clip(st * 48 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5
    st2 = rng.normal(0.0, 1.0, (S, 128)).astype(np.float32)
    fine_s = np.asarray(
        Image.fromarray(np.clip(st2 * 44 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    v = np.clip(182.0 + streak * 36.0 + fine_s * 18.0 + (n1 - 0.5) * 18.0, 108, 244)
    col_u8 = np.stack([v * 0.98, v, v * 1.03], axis=-1).clip(0, 255).astype(np.uint8)
    rough = np.clip(0.21 + streak * 0.08 + fine_s * 0.05 + (n1 - 0.5) * 0.06, 0.14, 0.29)
    metal = np.clip(0.92 + streak * 0.03, 0.88, 0.96)
    orm = np.stack([np.full((S, S), 244, dtype=np.uint8),
                    (rough * 255.0).astype(np.uint8),
                    (metal * 255.0).astype(np.uint8)], axis=-1)
    nrm_u8 = _height_to_normal(0.5 + streak * 0.42 + fine_s * 0.24 + n1 * 0.14, strength=2.6)

    return (
        _save_tex(col_u8, "ewing_steel_col.jpg", quality=92),
        _save_tex(orm, "ewing_steel_orm.jpg", quality=90),
        _save_tex(nrm_u8, "ewing_steel_nrm.png", is_png=True),
    )


def _gen_ewing_hud_preview_512():
    # Static 512x512 studio preview matching Godot _draw_ewing_native() & Ahsoka Ref 3/4!
    S = 512
    im = Image.new("RGB", (S, S), (8, 10, 14))
    dr = ImageDraw.Draw(im)
    f_md = _load_pil_font(13)
    f_sm = _load_pil_font(10)

    amb = (255, 192, 118)
    ora = (242, 116, 46)
    crm = (248, 240, 224)
    blu = (32, 96, 232)
    cyn = (124, 212, 255)
    grn = (76, 232, 118)
    red = (236, 62, 42)
    vio = (146, 118, 255)

    # 1. E_TOP_GLARE
    x0, y0, x1, y1 = HUD_RECTS["E_TOP_GLARE"]
    dr.rectangle([x0, y0, x1, y1], fill=(10, 8, 8), outline=(54, 42, 34), width=2)
    for ri in range(4):
        ry = y0 + 14 + ri * 18
        for ci in range(12):
            rx = x0 + 48 + ci * 15
            c = ora if ci < 9 else (255, 178, 72)
            dr.rectangle([rx, ry, rx + 11, ry + 10], fill=c)
    dr.text((x0 + 10, y0 + 20), "E7", fill=cyn, font=f_md)
    dr.text((x0 + 10, y0 + 46), "NR", fill=blu, font=f_md)
    dr.text((x1 - 44, y0 + 22), "OK", fill=grn, font=f_md)
    dr.text((x1 - 44, y0 + 48), "98", fill=grn, font=f_md)

    # 2. E_TOP_BARS
    x0, y0, x1, y1 = HUD_RECTS["E_TOP_BARS"]
    dr.rectangle([x0, y0, x1, y1], fill=(12, 14, 16), outline=(72, 78, 86), width=2)
    for bi, frac in enumerate([0.82, 0.36]):
        by = y0 + 12 + bi * 46
        dr.rectangle([x0 + 8, by, x1 - 8, by + 32], fill=(16, 18, 20), outline=(92, 98, 106), width=2)
        for si in range(14):
            sx = x0 + 14 + si * 12
            if si < 3:
                sc = red
            elif si < 6:
                sc = (242, 168, 42)
            else:
                sc = grn
            if (13 - si) / 14.0 > frac and bi == 1:
                sc = (28, 34, 30)
            dr.rectangle([sx, by + 6, sx + 9, by + 26], fill=sc)

    # 3. E_GYRO_ROUND
    x0, y0, x1, y1 = HUD_RECTS["E_GYRO_ROUND"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    r = (x1 - x0) // 2 - 4
    dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(14, 18, 22), outline=crm, width=5)
    dr.arc([cx - r + 12, cy - r + 12, cx + r - 12, cy + r - 12], 30, 315, fill=crm, width=7)
    dr.arc([cx - r + 26, cy - r + 26, cx + r - 26, cy + r - 26], 180, 360, fill=grn, width=4)
    dr.line([(cx, cy - 38), (cx, cy + 28)], fill=crm, width=4)
    dr.line([(cx - 32, cy + 8), (cx + 32, cy + 8)], fill=crm, width=3)
    dr.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=cyn)

    # 4. E_BLUE_SCHEM
    x0, y0, x1, y1 = HUD_RECTS["E_BLUE_SCHEM"]
    dr.rectangle([x0, y0, x1, y1], fill=(18, 62, 198), outline=(92, 152, 255), width=3)
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2 + 6
    pts_ew = [
        (cx, cy - 38), (cx + 14, cy - 12), (cx + 72, cy + 16), (cx + 66, cy + 32),
        (cx + 22, cy + 14), (cx - 22, cy + 14), (cx - 66, cy + 32), (cx - 72, cy + 16),
        (cx - 14, cy - 12), (cx, cy - 38),
    ]
    dr.line(pts_ew, fill=(142, 255, 168), width=4)
    dr.line([(cx, cy - 34), (cx + 10, cy - 10), (cx + 64, cy + 18), (cx - 64, cy + 18), (cx - 10, cy - 10), (cx, cy - 34)],
            fill=crm, width=2)
    dr.ellipse([cx - 66, cy + 14, cx - 50, cy + 30], outline=crm, width=2)
    dr.ellipse([cx + 50, cy + 14, cx + 66, cy + 30], outline=crm, width=2)
    dr.text((x0 + 10, y0 + 10), "E-WING MK-II", fill=crm, font=f_sm)
    dr.text((x0 + 10, y1 - 20), "SHD 100%  HUL 100%", fill=(172, 255, 194), font=f_sm)

    # 5. E_MAIN_SQUARE
    x0, y0, x1, y1 = HUD_RECTS["E_MAIN_SQUARE"]
    dr.rectangle([x0, y0, x1, y1], fill=(16, 11, 9), outline=(146, 152, 158), width=4)
    dr.rectangle([x1 - 22, y0 + 18, x1 - 10, y1 - 18], fill=(32, 26, 22), outline=amb, width=1)
    for ti in range(18):
        dr.line([(x1 - 20, y0 + 24 + ti * 13), (x1 - 12, y0 + 24 + ti * 13)], fill=crm, width=2)
    dr.polygon([(x0 + 96, y0 + 22), (x0 + 146, y0 + 22), (x0 + 158, y0 + 50), (x0 + 84, y0 + 50)], fill=crm)
    dr.rectangle([x0 + 62, y0 + 64, x0 + 180, y0 + 104], fill=amb)
    dr.ellipse([x0 + 44, y0 + 124, x0 + 92, y0 + 210], fill=ora, outline=crm, width=2)
    dr.ellipse([x0 + 102, y0 + 124, x0 + 150, y0 + 210], fill=amb, outline=crm, width=2)
    for ri in range(3):
        for ci in range(3):
            bx = x0 + 166 + ci * 28
            by = y0 + 126 + ri * 34
            dr.rectangle([bx, by, bx + 20, by + 24], fill=crm if (ri + ci) % 2 == 0 else amb)
    dr.text((x0 + 20, y1 - 28), "NR-E7 | LINK TRIPLE | TGT 06", fill=amb, font=f_sm)

    # 6. E_MID_COL
    x0, y0, x1, y1 = HUD_RECTS["E_MID_COL"]
    dr.rectangle([x0, y0, x1, y1], fill=(12, 12, 18), outline=(64, 68, 86), width=2)
    for vi, sym in enumerate(["^", "O", "v"]):
        vy = y0 + 6 + vi * 30
        dr.rectangle([x0 + 3, vy, x1 - 3, vy + 24], fill=vio, outline=crm, width=2)
        dr.text((x0 + 9, vy + 6), sym, fill=crm, font=f_sm)
    for ai in range(3):
        ay = y0 + 100 + ai * 24
        dr.rectangle([x0 + 3, ay, x1 - 3, ay + 18], fill=(42, 48, 56), outline=amb, width=2)

    # 7. E_SIDE_STRIPS
    x0, y0, x1, y1 = HUD_RECTS["E_SIDE_STRIPS"]
    dr.rectangle([x0, y0, x1, y1], fill=(10, 10, 12))
    strip_cols = [red, ora, (255, 224, 92), grn, grn, cyn, blu, vio, crm, ora, grn, red]
    for si in range(24):
        sx = x0 + 6 + si * 20
        sc = strip_cols[si % len(strip_cols)]
        dr.rectangle([sx, y0 + 6, sx + 15, y1 - 6], fill=sc)

    return _save_tex(np.asarray(im, dtype=np.uint8), "ewing_hud_preview_512.png", is_png=True)


# ==============================================================================
# 2. BLENDER PBR MATERIAL BUILDER
# ==============================================================================

def _set_bsdf_input(bsdf, name, val):
    inp = bsdf.inputs.get(name)
    if inp is not None:
        inp.default_value = val


def _make_pbr_mat(name, col_p, orm_p, nrm_p, normal_strength=0.90,
                  coat_weight=0.0, coat_rough=0.15, spec_ior=0.50):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    _set_bsdf_input(bsdf, "Coat Weight", coat_weight)
    _set_bsdf_input(bsdf, "Coat Roughness", coat_rough)
    _set_bsdf_input(bsdf, "Specular IOR Level", spec_ior)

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


def _make_solid_mat(name, base_col, rough=0.45, metal=0.20, emissive=None, em_str=0.0,
                    coat_weight=0.0, coat_rough=0.12, spec_ior=0.50):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_col, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    _set_bsdf_input(bsdf, "Coat Weight", coat_weight)
    _set_bsdf_input(bsdf, "Coat Roughness", coat_rough)
    _set_bsdf_input(bsdf, "Specular IOR Level", spec_ior)
    if emissive is not None and em_str > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emissive, 1.0)
        bsdf.inputs["Emission Strength"].default_value = em_str
    return mat


def _build_all_materials():
    blk_c, blk_orm, blk_n = _gen_black_anodized_2k()
    hul_c, hul_orm, hul_n = _gen_nr_hull_white_2k()
    stl_c, stl_orm, stl_n = _gen_brushed_steel_1k()
    hud_p = _gen_ewing_hud_preview_512()

    mats = {
        # 1. Anodized Black Aerospace Aluminum (metallic 0.52..0.64 flats, 0.92 chipped wear, satin 0.26..0.44)
        "black_metal":    _make_pbr_mat("Ewing_Black_Metal", blk_c, blk_orm, blk_n,
                                        normal_strength=1.08, coat_weight=0.0, coat_rough=0.20, spec_ior=0.55),
        # 2. Painted New Republic Hull (dielectric paint 0.12 -> chipped 0.86, clearcoat 0.45/0.16)
        "nr_hull":        _make_pbr_mat("Ewing_NR_Hull", hul_c, hul_orm, hul_n,
                                        normal_strength=0.92, coat_weight=0.45, coat_rough=0.16, spec_ior=0.54),
        # 3. Brushed Machined Titanium / Steel (metallic 0.92, crisp brushed roughness 0.15..0.28!)
        "steel":          _make_pbr_mat("Ewing_Brushed_Steel", stl_c, stl_orm, stl_n,
                                        normal_strength=0.96, coat_weight=0.0, coat_rough=0.14, spec_ior=0.60),
        # 4. Satin-Gloss Molded Aerospace ABS Plastic (keycaps, switch guards, dial caps, glare trim!)
        "molded_plastic": _make_solid_mat("Ewing_Molded_Plastic", (0.022, 0.024, 0.029),
                                          rough=0.20, metal=0.0, coat_weight=0.80, coat_rough=0.08, spec_ior=0.60),
        # 5. Corrugated Synthetic Rubber Hose (dielectric satin sheen rubber catching bright rim highlights)
        "hose_rubber":    _make_solid_mat("Ewing_Hose_Rubber", (0.026, 0.028, 0.032),
                                          rough=0.34, metal=0.0, coat_weight=0.28, coat_rough=0.20, spec_ior=0.55),
        # 6. Matte Vinyl/Fabric Seat Headrest Pad
        "seat_pad":       _make_solid_mat("Ewing_Seat_Pad", (0.28, 0.38, 0.42),
                                          rough=0.72, metal=0.0, coat_weight=0.08, coat_rough=0.35, spec_ior=0.44),
        # 7. Polished Dark Optical Lens & Painted Metallic R7 Droid Alloy
        "r7_optic":       _make_solid_mat("Ewing_R7_Optic", (0.010, 0.012, 0.016),
                                          rough=0.05, metal=0.0, coat_weight=1.0, coat_rough=0.03, spec_ior=0.68),
        "r7_teal":        _make_solid_mat("Ewing_R7_Teal", (0.13, 0.42, 0.44),
                                          rough=0.26, metal=0.52, coat_weight=0.55, coat_rough=0.14, spec_ior=0.56),
        # 8. Glossy Polycarbonate / Glass Flood Lamps & Emerald Scope Optic (rich Ahsoka lime-green!)
        "green_lamp":     _make_solid_mat("Ewing_Green_Lamp", (0.72, 1.0, 0.24),
                                          rough=0.06, metal=0.0, emissive=(0.64, 1.0, 0.18), em_str=3.1,
                                          coat_weight=1.0, coat_rough=0.04, spec_ior=0.66),
        "scope_lens":     _make_solid_mat("Ewing_Scope_Lens", (0.10, 0.94, 0.48),
                                          rough=0.06, metal=0.0, emissive=(0.16, 0.98, 0.52), em_str=2.6,
                                          coat_weight=1.0, coat_rough=0.04, spec_ior=0.66),
        # 9. Glossy Molded PVC Jumper Wires (TRUE dielectric metallic=0.0 + crisp white Fresnel Coat!)
        "wire_blue":      _make_solid_mat("Ewing_Wire_Blue", (0.08, 0.24, 0.88),
                                          rough=0.22, metal=0.0, coat_weight=0.74, coat_rough=0.09, spec_ior=0.58),
        "wire_red":       _make_solid_mat("Ewing_Wire_Red", (0.86, 0.12, 0.09),
                                          rough=0.22, metal=0.0, coat_weight=0.74, coat_rough=0.09, spec_ior=0.58),
        "wire_green":     _make_solid_mat("Ewing_Wire_Green", (0.14, 0.88, 0.18),
                                          rough=0.22, metal=0.0, coat_weight=0.74, coat_rough=0.09, spec_ior=0.58),
        # 10. Polished Glass/Polycarbonate Indicator Jewels (metallic=0.0, rough=0.06, Coat=1.0/0.04)
        "led_red":        _make_solid_mat("Ewing_LED_Red", (1.0, 0.16, 0.12),
                                          rough=0.06, metal=0.0, emissive=(1.0, 0.18, 0.14), em_str=2.8,
                                          coat_weight=1.0, coat_rough=0.04, spec_ior=0.65),
        "led_green":      _make_solid_mat("Ewing_LED_Green", (0.18, 1.0, 0.34),
                                          rough=0.06, metal=0.0, emissive=(0.20, 1.0, 0.36), em_str=2.8,
                                          coat_weight=1.0, coat_rough=0.04, spec_ior=0.65),
        "led_blue":       _make_solid_mat("Ewing_LED_Blue", (0.18, 0.56, 1.0),
                                          rough=0.06, metal=0.0, emissive=(0.20, 0.58, 1.0), em_str=2.8,
                                          coat_weight=1.0, coat_rough=0.04, spec_ior=0.65),
        "led_amber":      _make_solid_mat("Ewing_LED_Amber", (1.0, 0.76, 0.24),
                                          rough=0.06, metal=0.0, emissive=(1.0, 0.78, 0.28), em_str=2.8,
                                          coat_weight=1.0, coat_rough=0.04, spec_ior=0.65),
    }

    hud_mat = bpy.data.materials.new(name="Ewing_cockpit-HUD")
    hud_mat.use_nodes = True
    nt = hud_mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex_h = nt.nodes.new("ShaderNodeTexImage")
    tex_h.image = bpy.data.images.load(hud_p, check_existing=True)
    tex_h.image.colorspace_settings.name = "sRGB"
    tex_h.image.pack()
    bsdf.inputs["Roughness"].default_value = 0.08
    bsdf.inputs["Metallic"].default_value = 0.0
    _set_bsdf_input(bsdf, "Coat Weight", 0.90)
    _set_bsdf_input(bsdf, "Coat Roughness", 0.04)
    _set_bsdf_input(bsdf, "Specular IOR Level", 0.62)
    bsdf.inputs["Emission Strength"].default_value = 1.60
    nt.links.new(tex_h.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex_h.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["hud"] = hud_mat

    g_mat = bpy.data.materials.new(name="Ewing_Canopy_Glass")
    g_mat.use_nodes = True
    g_bsdf = g_mat.node_tree.nodes.get("Principled BSDF")
    g_bsdf.inputs["Base Color"].default_value = (0.64, 0.80, 0.94, 1.0)
    g_bsdf.inputs["Roughness"].default_value = 0.03
    g_bsdf.inputs["Metallic"].default_value = 0.0
    _set_bsdf_input(g_bsdf, "Coat Weight", 1.0)
    _set_bsdf_input(g_bsdf, "Coat Roughness", 0.02)
    _set_bsdf_input(g_bsdf, "Specular IOR Level", 0.70)
    g_bsdf.inputs["Alpha"].default_value = 0.13
    g_mat.blend_method = "BLEND"
    mats["glass"] = g_mat
    return mats


# ==============================================================================
# 3. XHIGH BMESH SCULPTING HELPERS (>=24 SEGS, BEVELED, KNURLED, GUARDED)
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


def _apply_box_uv(bm, scale=2.4, u_min=0.0, u_max=1.0, v_min=0.0, v_max=1.0, faces=None):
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
            lp[uv_layer].uv = (u_min + (u % 1.0) * du, v_min + (v % 1.0) * dv)


def _make_panel_frame(center, yaw_deg=0.0, pitch_deg=0.0):
    r_yaw = Matrix.Rotation(math.radians(-yaw_deg), 3, "Z")
    right = (r_yaw @ Vector((1.0, 0.0, 0.0))).normalized()
    fwd0 = (r_yaw @ Vector((0.0, 1.0, 0.0))).normalized()
    r_pitch = Matrix.Rotation(math.radians(-pitch_deg), 3, right)
    fwd = (r_pitch @ fwd0).normalized()
    up = right.cross(fwd).normalized()
    if up.z < 0:
        up = -up
    return Vector(center), right, up, fwd


def _add_bevel_box_frame(bm, origin, right, up, fwd, local_center, size,
                         bevel_w=0.004, bevel_segs=2, mat_idx=0, uv_rect=None, uv_scale=2.4):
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


def _add_trapezoid_panel(bm, origin, right, up, fwd, local_center,
                         w_bot, w_top, depth, height, top_shift_x=0.0,
                         bevel_w=0.0045, bevel_segs=2, mat_idx=0, uv_rect=None, uv_scale=2.4):
    prev = set(bm.faces)
    c_w = origin + right * local_center[0] + fwd * local_center[1] + up * local_center[2]
    hb_w = w_bot * 0.5
    ht_w = w_top * 0.5
    hd = depth * 0.5
    hh = height * 0.5

    def _pt(lx, ly, lz):
        return c_w + right * lx + fwd * ly + up * lz

    # 8 corners of trapezoidal prism
    v0 = bm.verts.new(_pt(-hb_w, -hd, -hh))
    v1 = bm.verts.new(_pt( hb_w, -hd, -hh))
    v2 = bm.verts.new(_pt( ht_w + top_shift_x, -hd,  hh))
    v3 = bm.verts.new(_pt(-ht_w + top_shift_x, -hd,  hh))
    v4 = bm.verts.new(_pt(-hb_w,  hd, -hh))
    v5 = bm.verts.new(_pt( hb_w,  hd, -hh))
    v6 = bm.verts.new(_pt( ht_w + top_shift_x,  hd,  hh))
    v7 = bm.verts.new(_pt(-ht_w + top_shift_x,  hd,  hh))

    quads = [
        (v0, v1, v2, v3),  # front (-fwd)
        (v5, v4, v7, v6),  # back (+fwd)
        (v4, v0, v3, v7),  # left
        (v1, v5, v6, v2),  # right
        (v3, v2, v6, v7),  # top
        (v4, v5, v1, v0),  # bottom
    ]
    new_f = [bm.faces.new(q) for q in quads]
    bmesh.ops.recalc_face_normals(bm, faces=new_f)
    edges = list({e for v in (v0, v1, v2, v3, v4, v5, v6, v7) for e in v.link_edges})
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


def _add_cylinder(bm, p0, p1, r0, r1=None, segs=24, cap=True, bevel_caps=0.002,
                  mat_idx=0, uv_rect=None, uv_scale=2.4):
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
        bc = min(bevel_caps, r0 * 0.32, r1 * 0.32)
        rings_def = [(0.0, max(1e-4, r0 - bc)), (bc / length, r0),
                     (1.0 - bc / length, r1), (1.0, max(1e-4, r1 - bc))]
    else:
        rings_def = [(0.0, r0), (1.0, r1)]

    rverts = []
    for t, rad in rings_def:
        c = v0.lerp(v1, t)
        rverts.append([bm.verts.new(c + (x_ax * math.cos(2.0 * math.pi * i / segs) +
                                         y_ax * math.sin(2.0 * math.pi * i / segs)) * rad)
                       for i in range(segs)])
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


def _add_ring_bezel(bm, center, normal, r_in, r_out, depth, segs=32, mat_idx=0, uv_rect=None):
    c = Vector(center)
    n = Vector(normal).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = ref.cross(n).normalized()
    v = n.cross(u).normalized()
    b = min(depth * 0.26, (r_out - r_in) * 0.28)
    prof = [
        (r_in, -depth * 0.5), (r_out, -depth * 0.5),
        (r_out, depth * 0.5 - b), (r_out - b, depth * 0.5),
        (r_in + b * 0.7, depth * 0.5), (r_in, depth * 0.5 - b * 0.7),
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
        _apply_box_uv(bm, scale=3.0, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=3.0, faces=faces)
    return faces


def _add_hex_screw(bm, pos, normal, r=0.0034, h=0.0024, mat_idx=1, mat_dark=0):
    c = Vector(pos)
    n = Vector(normal).normalized()
    # Clean low-overhead washer flange + crisp hexagonal socket head (~48 tris/screw!)
    _add_cylinder(bm, c - n * 0.0010, c + n * 0.0006, r * 1.26, r * 1.16,
                  segs=8, bevel_caps=0.0, mat_idx=mat_idx)
    _add_cylinder(bm, c + n * 0.0005, c + n * h, r, r * 0.88,
                  segs=6, bevel_caps=0.0, mat_idx=mat_idx)


def _add_knurled_dial(bm, center, normal, r=0.0125, h=0.018, flutes=16, mat_metal=1, mat_cap=0):
    c = Vector(center)
    n = Vector(normal).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(n.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u = ref.cross(n).normalized()
    v = n.cross(u).normalized()

    # Smooth machined base collar skirt
    base_segs = 24 if r >= 0.010 else 16
    _add_cylinder(bm, c - n * 0.002, c + n * (h * 0.25), r * 1.16, r * 1.06,
                  segs=base_segs, bevel_caps=0.0, mat_idx=mat_metal)

    # Fluted/knurled cylindrical grip body
    n_pts = flutes * 2
    r_lo = r * 0.88
    r_hi = r
    z0 = h * 0.22
    z1 = h * 0.86
    ring0 = []
    ring1 = []
    for k in range(n_pts):
        a = 2.0 * math.pi * k / n_pts
        rr = r_hi if (k % 2 == 0) else r_lo
        rdir = u * math.cos(a) + v * math.sin(a)
        ring0.append(bm.verts.new(c + rdir * rr + n * z0))
        ring1.append(bm.verts.new(c + rdir * rr + n * z1))
    faces = []
    for k in range(n_pts):
        nk = (k + 1) % n_pts
        f = bm.faces.new((ring0[k], ring0[nk], ring1[nk], ring1[k]))
        f.material_index = mat_metal
        faces.append(f)
    f_bot = bm.faces.new(list(reversed(ring0)))
    f_top = bm.faces.new(ring1)
    f_bot.material_index = mat_metal
    f_top.material_index = mat_metal
    faces.extend([f_bot, f_top])
    _apply_box_uv(bm, scale=5.0, faces=faces)

    # Chamfered satin-plastic top cap + raised brushed-steel index pointer bar
    _add_cylinder(bm, c + n * (h * 0.84), c + n * h, r * 0.86, r * 0.72,
                  segs=base_segs, bevel_caps=0.0, mat_idx=mat_cap)
    _add_bevel_box_frame(bm, c + n * (h + 0.0008), u, v, n,
                         (r * 0.22, 0.0, 0.0), (r * 0.62, 0.0022, r * 0.24),
                         bevel_w=0.0, bevel_segs=1, mat_idx=mat_metal)


def _add_guarded_toggle(bm, origin, right, up, fwd, lx, ly, lz,
                        tilt_up=True, mat_metal=1, mat_guard=0):
    tc = origin + right * lx + fwd * ly + up * lz
    n_out = -fwd
    # Threaded collar & hex locknut
    _add_cylinder(bm, tc - n_out * 0.0025, tc + n_out * 0.003, 0.0056, 0.0050,
                  segs=6, bevel_caps=0.0, mat_idx=mat_metal)
    # Angled metallic toggle bat lever
    sgn = 1.0 if tilt_up else -1.0
    tip = tc + n_out * 0.0155 + up * (sgn * 0.0048)
    _add_cylinder(bm, tc + n_out * 0.0025, tip, 0.0018, 0.0028,
                  segs=10, bevel_caps=0.0005, mat_idx=mat_metal)
    # Dual side protective switch guard shields (molded aerospace plastic!)
    for sx in (-1.0, 1.0):
        _add_bevel_box_frame(bm, origin, right, up, fwd,
                             (lx + sx * 0.0068, ly - 0.0072, lz),
                             (0.0020, 0.0145, 0.0140), bevel_w=0.0, bevel_segs=1, mat_idx=mat_guard)


def _eval_bezier(p0, p1, p2, p3, t):
    u = 1.0 - t
    return (u ** 3) * p0 + 3.0 * (u ** 2) * t * p1 + 3.0 * u * (t ** 2) * p2 + (t ** 3) * p3


def _eval_bezier_tan(p0, p1, p2, p3, t):
    u = 1.0 - t
    return 3.0 * (u ** 2) * (p1 - p0) + 6.0 * u * t * (p2 - p1) + 3.0 * (t ** 2) * (p3 - p2)


def _add_tube_curve(bm, p0, p1, p2, p3, r_base=0.003, r_amp=0.0, ribs=0,
                    steps=28, segs=12, mat_idx=0):
    v0, v1, v2, v3 = Vector(p0), Vector(p1), Vector(p2), Vector(p3)
    t0 = _eval_bezier_tan(v0, v1, v2, v3, 0.0).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(t0.z) < 0.88 else Vector((1.0, 0.0, 0.0))
    n_v = (ref - t0 * ref.dot(t0)).normalized()
    rings = []
    for si in range(steps + 1):
        s = si / float(steps)
        c = _eval_bezier(v0, v1, v2, v3, s)
        t = _eval_bezier_tan(v0, v1, v2, v3, s).normalized()
        n_v = n_v - t * n_v.dot(t)
        if n_v.length < 1e-6:
            n_v = Vector((1.0, 0.0, 0.0))
        n_v.normalize()
        b_v = t.cross(n_v).normalized()
        ef = min(1.0, min(s * 10.0, (1.0 - s) * 10.0))
        rad = r_base + (r_amp * ef * math.sin(2.0 * math.pi * ribs * s) if ribs > 0 else 0.0)
        rings.append([bm.verts.new(c + (n_v * math.cos(2.0 * math.pi * k / segs) +
                                        b_v * math.sin(2.0 * math.pi * k / segs)) * rad)
                      for k in range(segs)])
    faces = []
    for si in range(steps):
        rA, rB = rings[si], rings[si + 1]
        for k in range(segs):
            nk = (k + 1) % segs
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = mat_idx
            faces.append(f)
    f0 = bm.faces.new(list(reversed(rings[0])))
    f1 = bm.faces.new(rings[-1])
    f0.material_index = mat_idx
    f1.material_index = mat_idx
    faces.extend([f0, f1])
    _apply_box_uv(bm, scale=4.0, faces=faces)
    return faces


def _add_recessed_bezel(bm, origin, right, up, fwd, lc_x, lc_y, lc_z, w, h,
                        frame_t=0.011, depth=0.016, mat_idx=0, bolt_mat_idx=1,
                        mid_bolts=False, mat_dark=0):
    hw, hh = w * 0.5, h * 0.5
    _add_bevel_box_frame(bm, origin, right, up, fwd, (lc_x, lc_y, lc_z + hh + frame_t * 0.5),
                         (w + frame_t * 2.0, depth, frame_t), 0.0020, 1, mat_idx)
    _add_bevel_box_frame(bm, origin, right, up, fwd, (lc_x, lc_y, lc_z - hh - frame_t * 0.5),
                         (w + frame_t * 2.0, depth, frame_t), 0.0020, 1, mat_idx)
    _add_bevel_box_frame(bm, origin, right, up, fwd, (lc_x - hw - frame_t * 0.5, lc_y, lc_z),
                         (frame_t, depth, h + frame_t * 0.4), 0.0020, 1, mat_idx)
    _add_bevel_box_frame(bm, origin, right, up, fwd, (lc_x + hw + frame_t * 0.5, lc_y, lc_z),
                         (frame_t, depth, h + frame_t * 0.4), 0.0020, 1, mat_idx)
    if bolt_mat_idx is not None:
        bolt_pts = []
        for sx in (-1.0, 1.0):
            for sz in (-1.0, 1.0):
                bolt_pts.append((lc_x + sx * (hw + frame_t * 0.5), lc_z + sz * (hh + frame_t * 0.5)))
        if mid_bolts:
            bolt_pts.extend([
                (lc_x, lc_z + hh + frame_t * 0.5),
                (lc_x, lc_z - hh - frame_t * 0.5),
                (lc_x - hw - frame_t * 0.5, lc_z),
                (lc_x + hw + frame_t * 0.5, lc_z),
            ])
        for bx, bz in bolt_pts:
            bc = origin + right * bx + fwd * (lc_y - depth * 0.5) + up * bz
            _add_hex_screw(bm, bc, -fwd, r=0.0031, h=0.0022, mat_idx=bolt_mat_idx, mat_dark=mat_dark)


def _add_swept_beam(bm, p0, p1, w, d, mat_idx=0, uv_rect=None, bevel_segs=2):
    v0, v1 = Vector(p0), Vector(p1)
    mid = v0.lerp(v1, 0.5)
    axis = v1 - v0
    ln = axis.length
    if ln < 1e-5:
        return []
    fwd = axis.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(fwd.z) < 0.90 else Vector((1.0, 0.0, 0.0))
    right = fwd.cross(ref).normalized()
    up = right.cross(fwd).normalized()
    return _add_bevel_box_frame(bm, mid, right, up, fwd, (0.0, 0.0, 0.0), (w, ln, d),
                                bevel_w=min(w, d) * 0.16, bevel_segs=bevel_segs, mat_idx=mat_idx, uv_rect=uv_rect)


def _add_lofted_shell(bm, stations_pts, closed_ring=True, cap_ends=True,
                      mat_idx=0, uv_rect=None, uv_scale=2.2):
    rings = [[bm.verts.new(Vector(pt)) for pt in st] for st in stations_pts]
    n_pts = len(rings[0])
    faces = []
    for si in range(len(rings) - 1):
        rA, rB = rings[si], rings[si + 1]
        k_lim = n_pts if closed_ring else (n_pts - 1)
        for k in range(k_lim):
            nk = (k + 1) % n_pts
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = mat_idx
            faces.append(f)
    if cap_ends and closed_ring:
        f0 = bm.faces.new(list(reversed(rings[0])))
        f1 = bm.faces.new(rings[-1])
        f0.material_index = mat_idx
        f1.material_index = mat_idx
        faces.extend([f0, f1])
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    if uv_rect is not None:
        _apply_box_uv(bm, scale=uv_scale, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=uv_scale, faces=faces)
    return faces


def _add_truss_a_pillar(bm, p0, p1, side, w_beam=0.040, d_beam=0.048,
                        n_bays=5, mat_dark=0, mat_steel=1, add_conduit=True):
    # Builds an aerospace I-beam / C-channel A-pillar with crisp inner Warren-truss gussets
    # and structural webbing cutouts (visible in clay Reference 2 33011.jpg!)
    v0, v1 = Vector(p0), Vector(p1)
    axis = v1 - v0
    ln = axis.length
    if ln < 1e-5:
        return
    fwd = axis.normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(fwd.z) < 0.90 else Vector((1.0, 0.0, 0.0))
    right = fwd.cross(ref).normalized()
    up = right.cross(fwd).normalized()
    # Ensure inward_dir points toward cockpit centerline (x=0)
    inward = -right if (right.x * side > 0.0) else right
    outward = -inward
    mid = v0.lerp(v1, 0.5)

    # 1. Outer solid armor spine backing (away from pilot)
    _add_bevel_box_frame(bm, mid, outward, up, fwd,
                         (w_beam * 0.24, 0.0, 0.0), (w_beam * 0.46, ln, d_beam),
                         bevel_w=0.0035, bevel_segs=1, mat_idx=mat_dark)
    # 2. Inner upper & lower structural C-channel flange rails (creating open web pocket)
    flange_h = d_beam * 0.24
    for sz in (-1.0, 1.0):
        _add_bevel_box_frame(bm, mid, inward, up, fwd,
                             (w_beam * 0.22, 0.0, sz * (d_beam * 0.5 - flange_h * 0.5)),
                             (w_beam * 0.54, ln, flange_h),
                             bevel_w=0.0020, bevel_segs=1, mat_idx=mat_dark)
    # 3. Recessed Warren-truss diagonal gusset struts & vertical stiffener ribs inside inner face!
    half_web_h = d_beam * 0.34
    web_in_off = w_beam * 0.14
    for bi in range(n_bays):
        t0 = (bi + 0.04) / float(n_bays)
        t1 = (bi + 0.96) / float(n_bays)
        p_a0 = v0.lerp(v1, t0) + inward * web_in_off - up * half_web_h
        p_a1 = v0.lerp(v1, t0) + inward * web_in_off + up * half_web_h
        p_b0 = v0.lerp(v1, t1) + inward * web_in_off - up * half_web_h
        p_b1 = v0.lerp(v1, t1) + inward * web_in_off + up * half_web_h
        # Vertical bulkhead rib at bay start
        _add_swept_beam(bm, p_a0, p_a1, 0.0065, 0.0095, mat_idx=mat_dark, bevel_segs=1)
        # Alternating crisp Warren diagonal gusset strut + thin brushed-steel cross-brace
        if bi % 2 == 0:
            _add_swept_beam(bm, p_a0, p_b1, 0.0062, 0.0092, mat_idx=mat_dark, bevel_segs=1)
            _add_swept_beam(bm, p_a1, p_b0, 0.0038, 0.0055, mat_idx=mat_steel, bevel_segs=1)
        else:
            _add_swept_beam(bm, p_a1, p_b0, 0.0062, 0.0092, mat_idx=mat_dark, bevel_segs=1)
            _add_swept_beam(bm, p_a0, p_b1, 0.0038, 0.0055, mat_idx=mat_steel, bevel_segs=1)
        # Machined hex fastener on upper inner flange per bay
        bolt_p = v0.lerp(v1, (t0 + t1) * 0.5) + inward * (w_beam * 0.49) + up * (d_beam * 0.38)
        _add_hex_screw(bm, bolt_p, inward, r=0.0026, h=0.0018, mat_idx=mat_steel, mat_dark=mat_dark)

    # 4. Exposed dual hydraulic/avionics conduit pipes + saddle clamps along inner lower rail
    if add_conduit:
        c_off1 = inward * (w_beam * 0.34) - up * (d_beam * 0.32)
        c_off2 = inward * (w_beam * 0.42) - up * (d_beam * 0.14)
        _add_cylinder(bm, v0 + c_off1, v1 + c_off1, 0.0038, 0.0038, segs=10, bevel_caps=0.0, mat_idx=mat_steel)
        _add_cylinder(bm, v0 + c_off2, v1 + c_off2, 0.0026, 0.0026, segs=10, bevel_caps=0.0, mat_idx=mat_dark)
        for ci in range(1, n_bays):
            tc = ci / float(n_bays)
            cp = v0.lerp(v1, tc) + c_off1
            _add_cylinder(bm, cp - fwd * 0.006, cp + fwd * 0.006, 0.0056, 0.0056,
                          segs=10, bevel_caps=0.0, mat_idx=mat_dark)


# ==============================================================================
# 4. TRAPEZOIDAL CANOPY FRAME, TRUSS A-PILLARS, DUAL GREEN LAMPS & DORSAL PROBE
# ==============================================================================

def _build_structural_frame(mats):
    # Mat indices: 0=black_metal, 1=steel, 2=nr_hull, 3=green_lamp, 4=scope_lens
    obj = _new_mesh_obj("Ewing_Structural_Frame", [
        mats["black_metal"], mats["steel"], mats["nr_hull"], mats["green_lamp"], mats["scope_lens"]
    ])
    bm = bmesh.new()

    lamp_centers = []

    # 1. ICONIC SLOPED TRAPEZOIDAL TRUSS A-PILLARS (Ref 2 & Ref 4!)
    for side in (-1.0, 1.0):
        p_rear_top = Vector((side * 0.485, -0.02,  0.390))
        p_mid_top  = Vector((side * 0.345,  0.440, 0.168))
        p_fwd_nose = Vector((side * 0.270,  0.805, -0.132))

        _add_truss_a_pillar(bm, p_rear_top, p_mid_top, side, w_beam=0.042, d_beam=0.050,
                            n_bays=4, mat_dark=0, mat_steel=1, add_conduit=True)
        _add_truss_a_pillar(bm, p_mid_top, p_fwd_nose, side, w_beam=0.036, d_beam=0.044,
                            n_bays=4, mat_dark=0, mat_steel=1, add_conduit=True)

        # Gusset elbow plate at p_mid_top joint
        _add_bevel_box_frame(bm, p_mid_top, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.046, 0.056, 0.054), 0.004, 1, 0)

        # Sleek low side canopy sill rails (top z <= -0.228 along window bay for 100% open side windows!)
        p_rear_sill = Vector((side * 0.515, -0.36, -0.232))
        p_mid_sill  = Vector((side * 0.458,  0.22, -0.240))
        p_fwd_sill  = Vector((side * 0.368,  0.69, -0.246))
        _add_swept_beam(bm, p_rear_sill, p_mid_sill, 0.036, 0.026, mat_idx=0, bevel_segs=1)
        _add_swept_beam(bm, p_mid_sill, p_fwd_sill, 0.032, 0.024, mat_idx=0, bevel_segs=1)
        # Inner steel canopy seal rail trim along lower sill
        _add_cylinder(bm, p_rear_sill + Vector((-side * 0.015, 0.0, 0.008)),
                      p_fwd_sill + Vector((-side * 0.014, 0.0, 0.007)), 0.0034, 0.0034, segs=10, mat_idx=1)

        # Forward cheek-edge slanted canopy corner pillar tucked cleanly behind cheek wing outer edge!
        _add_swept_beam(bm, p_fwd_sill, p_fwd_nose, 0.026, 0.026, mat_idx=0, bevel_segs=1)

        # Rear B-pillar structural roll-hoop posts (strictly behind pilot y <= -0.02)
        _add_swept_beam(bm, p_rear_top, p_rear_sill, 0.052, 0.060, mat_idx=0, bevel_segs=1)
        _add_swept_beam(bm, p_rear_top + Vector((side * 0.038, -0.03, 0.005)),
                        p_rear_sill + Vector((side * 0.042, -0.03, 0.0)), 0.036, 0.064,
                        mat_idx=2, uv_rect=(0.02, 0.68, 0.0, 1.0), bevel_segs=1)

        # 2. HERO DUAL CIRCULAR LIME-GREEN FLOOD LAMPS (positioned 100% inside 66 deg POV like Ref 4!)
        lamp_pos = Vector((side * 0.314, 0.445, 0.138))
        lamp_centers.append(lamp_pos)
        l_dir = Vector((-side * 0.40, -0.88, -0.25)).normalized()
        ref = Vector((0.0, 0.0, 1.0))
        l_u = ref.cross(l_dir).normalized()
        l_v = l_dir.cross(l_u).normalized()

        # Multi-stepped machined outer barrel shroud + chamfered inner hood
        _add_ring_bezel(bm, lamp_pos, l_dir, 0.036, 0.047, 0.032, segs=32, mat_idx=0)
        _add_ring_bezel(bm, lamp_pos + l_dir * 0.014, l_dir, 0.037, 0.044, 0.008, segs=32, mat_idx=1)
        # Rear drum housing + 6 radial aluminum cooling fins
        _add_cylinder(bm, lamp_pos - l_dir * 0.028, lamp_pos - l_dir * 0.006, 0.036, 0.042,
                      segs=28, bevel_caps=0.002, mat_idx=0)
        for fi in range(6):
            fa = math.pi * fi / 6.0
            f_dir = l_u * math.cos(fa) + l_v * math.sin(fa)
            f_nrm = l_dir.cross(f_dir).normalized()
            _add_bevel_box_frame(bm, lamp_pos - l_dir * 0.020, f_dir, l_dir, f_nrm,
                                 (0.0, 0.0, 0.0), (0.082, 0.0032, 0.018), 0.0, 1, 1)
        # Glowing lime-green Fresnel diffuser lens disc
        _add_cylinder(bm, lamp_pos - l_dir * 0.006, lamp_pos + l_dir * 0.010, 0.0375, 0.0355,
                      segs=32, bevel_caps=0.0025, mat_idx=3)
        # 4 radial steel lens retention clips with micro hex screws
        for ci in range(4):
            ca = math.radians(45.0 + ci * 90.0)
            c_dir = l_u * math.cos(ca) + l_v * math.sin(ca)
            clip_p = lamp_pos + c_dir * 0.0405 + l_dir * 0.016
            _add_bevel_box_frame(bm, clip_p, c_dir, l_dir.cross(c_dir).normalized(), l_dir,
                                 (0.0, 0.0, 0.0), (0.011, 0.0055, 0.0065), 0.0, 1, 0)
            _add_hex_screw(bm, clip_p + l_dir * 0.0025, l_dir, r=0.0022, h=0.0016, mat_idx=1, mat_dark=0)
        # Cast yoke mounting clamp straddling the A-pillar cleanly + braided power pigtail
        _add_swept_beam(bm, lamp_pos + Vector((side * 0.018, -0.004, 0.020)),
                        p_mid_top + Vector((0.0, 0.005, -0.004)), 0.034, 0.026, mat_idx=0, bevel_segs=1)
        _add_tube_curve(
            bm,
            lamp_pos - l_dir * 0.024,
            lamp_pos - l_dir * 0.036 + Vector((side * 0.024, 0.015, 0.020)),
            p_mid_top + Vector((side * 0.005, -0.035, 0.002)),
            p_mid_top + Vector((-side * 0.006, -0.085, 0.025)),
            r_base=0.0032, steps=12, segs=8, mat_idx=1,
        )

    # Overhead rear canopy roll-arch crossbar + grab handles
    _add_swept_beam(bm, Vector((-0.495, -0.02, 0.390)), Vector((0.495, -0.02, 0.390)), 0.048, 0.056, mat_idx=0, bevel_segs=1)
    for gx in (-0.28, 0.28):
        _add_cylinder(bm, Vector((gx - 0.06, 0.012, 0.365)), Vector((gx + 0.06, 0.012, 0.365)),
                      0.0065, 0.0065, segs=14, mat_idx=1)
        for ex in (-0.055, 0.055):
            _add_cylinder(bm, Vector((gx + ex, 0.012, 0.365)), Vector((gx + ex, -0.012, 0.386)),
                          0.0055, 0.0060, segs=10, mat_idx=0)

    # Forward dash-nose crossbar + defogger vent louvers (at y=0.805, behind glare pod & scope, <= -7.8 deg V!)
    _add_swept_beam(bm, Vector((-0.274, 0.805, -0.140)), Vector((0.274, 0.805, -0.140)), 0.032, 0.030, mat_idx=0, bevel_segs=1)
    for li in range(7):
        lx = -0.15 + li * 0.05
        _add_bevel_box_frame(bm, Vector((lx, 0.805, -0.126)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.028, 0.018, 0.005), 0.0, 1, 1)

    # 3. HERO TOP-CENTER WHITE DORSAL CANNON BARREL / CANOPY SPINE PROBE (Ref 2 & Ref 4!)
    # Kept strictly >= +23.5 deg V so Clear Combat Window has ZERO violations
    _add_cylinder(bm, Vector((0.0, -0.02, 0.404)), Vector((0.0, 0.70, 0.365)),
                  0.0125, 0.0080, segs=28, mat_idx=2, uv_rect=(0.02, 0.68, 0.0, 1.0))
    # Stepped flash-suppressor muzzle tip
    _add_cylinder(bm, Vector((0.0, 0.685, 0.366)), Vector((0.0, 0.785, 0.361)),
                  0.0105, 0.0128, segs=28, bevel_caps=0.0018, mat_idx=1)
    _add_ring_bezel(bm, Vector((0.0, 0.785, 0.361)), Vector((0.0, 1.0, -0.05)).normalized(),
                    0.0075, 0.0126, 0.008, segs=24, mat_idx=0)
    # Dual machined mounting collar clamps along barrel
    for cy_p, cz_p in [(0.24, 0.390), (0.50, 0.376)]:
        _add_cylinder(bm, Vector((0.0, cy_p - 0.018, cz_p + 0.001)), Vector((0.0, cy_p + 0.018, cz_p - 0.001)),
                      0.0155, 0.0155, segs=24, bevel_caps=0.0015, mat_idx=0)
        _add_cylinder(bm, Vector((0.0, cy_p - 0.006, cz_p)), Vector((0.0, cy_p + 0.006, cz_p)),
                      0.0168, 0.0168, segs=24, bevel_caps=0.0010, mat_idx=1)

    # 4. EXTERIOR FORWARD NOSE COWLING & NEW REPUBLIC COBALT BLUE STRIPES (far below dash!)
    ns_o, ns_r, ns_u, ns_f = _make_panel_frame((0.0, 1.46, -0.36), 0.0, 7.5)
    _add_bevel_box_frame(bm, ns_o, ns_r, ns_u, ns_f, (0.0, 0.0, 0.0), (0.60, 1.18, 0.16),
                         bevel_w=0.028, bevel_segs=2, mat_idx=2, uv_rect=(0.02, 0.68, 0.0, 1.0))
    _add_bevel_box_frame(bm, ns_o, ns_r, ns_u, ns_f, (0.0, 0.10, 0.082), (0.28, 0.86, 0.022),
                         bevel_w=0.006, bevel_segs=1, mat_idx=2, uv_rect=(0.02, 0.68, 0.0, 1.0))
    for sx in (-1.0, 1.0):
        _add_bevel_box_frame(bm, ns_o, ns_r, ns_u, ns_f, (sx * 0.24, 0.04, 0.082),
                             (0.088, 1.02, 0.014), bevel_w=0.003, bevel_segs=1, mat_idx=2,
                             uv_rect=(0.75, 0.98, 0.0, 1.0))
        # Forward sensor blisters on nose flanks
        _add_cylinder(bm, ns_o + ns_r * (sx * 0.29) + ns_f * (-0.28) + ns_u * 0.04,
                      ns_o + ns_r * (sx * 0.29) + ns_f * 0.28 + ns_u * 0.04,
                      0.024, 0.016, segs=24, mat_idx=1)

    _finish_bm(bm, obj, smooth=True)
    return obj, lamp_centers


# ==============================================================================
# 5. SCULPTED BLACK TRAPEZOIDAL MAIN CONSOLE, CHEEKS, WIRES, HOSE & OPTIC SCOPE
# ==============================================================================

def _build_main_console(mats):
    # Mat indices: 0=black_metal, 1=steel, 2=hose_rubber, 3=scope_lens,
    #              4=wire_blue, 5=wire_red, 6=wire_green,
    #              7=led_red, 8=led_green, 9=led_blue, 10=led_amber, 11=molded_plastic
    obj = _new_mesh_obj("Ewing_Main_Console", [
        mats["black_metal"], mats["steel"], mats["hose_rubber"], mats["scope_lens"],
        mats["wire_blue"], mats["wire_red"], mats["wire_green"],
        mats["led_red"], mats["led_green"], mats["led_blue"], mats["led_amber"],
        mats["molded_plastic"],
    ])
    bm = bmesh.new()
    hud_specs = {}

    # Main central trapezoidal front console at y=0.705, z=-0.256 (pitch=14 deg):
    # -> ENTIRE E_BLUE_SCHEM, corrugated hose flange, AND E_MAIN_SQUARE 100% visible in 66 deg POV!
    # -> Top-left glare pod (E_TOP_GLARE) & top-right optic scope sit PROUDLY ON TOP of the dash deck
    #    while remaining strictly <= -7.4 deg V (ZERO Clear Combat Window violations!)
    co, cr, cu, cf = _make_panel_frame((0.0, 0.705, -0.256), yaw_deg=0.0, pitch_deg=14.0)

    # 1. MAIN CENTRAL CHASSIS BODY + MULTI-TIERED ARMORED TOP COWLING
    _add_bevel_box_frame(bm, co, cr, cu, cf, (0.0, 0.084, 0.0), (0.440, 0.168, 0.260),
                         bevel_w=0.0065, bevel_segs=2, mat_idx=0)
    # Recessed lower face plate backing for crisp panel separation
    _add_bevel_box_frame(bm, co, cr, cu, cf, (0.0, -0.001, 0.0), (0.422, 0.008, 0.244),
                         bevel_w=0.0022, bevel_segs=1, mat_idx=0)
    # Top glare-shield deck plate (sits cleanly beneath glare pod & scope pedestal!)
    _add_bevel_box_frame(bm, co, cr, cu, cf, (0.0, 0.115, 0.132), (0.452, 0.180, 0.014),
                         bevel_w=0.0035, bevel_segs=1, mat_idx=0)
    # Perimeter hex fasteners around main console faceplate
    for fx in (-0.205, -0.070, 0.065, 0.205):
        for fz in (-0.118, 0.118):
            _add_hex_screw(bm, co + cr * fx + cf * (-0.005) + cu * fz, -cf, r=0.0030, h=0.0020, mat_idx=1, mat_dark=0)

    # 2. TOP-LEFT CHAMFERED GLARE-SHIELD LED POD (E_TOP_GLARE - PROUD ON TOP OF DASH, Ref 2, 3, 4!)
    # Top edge z=-0.100 at y=0.746 -> v_deg = -7.63 deg < -7.0 deg (ZERO violations!)
    gp_o, gp_r, gp_u, gp_f = _make_panel_frame((-0.082, 0.746, -0.114), yaw_deg=0.0, pitch_deg=10.0)
    _add_trapezoid_panel(bm, gp_o, gp_r, gp_u, gp_f, (0.0, 0.032, 0.0),
                         w_bot=0.166, w_top=0.134, depth=0.062, height=0.028, top_shift_x=0.0,
                         bevel_w=0.0040, bevel_segs=2, mat_idx=0)
    _add_recessed_bezel(bm, gp_o, gp_r, gp_u, gp_f, 0.0, -0.001, 0.0, 0.140, 0.023,
                        frame_t=0.0042, depth=0.008, mat_idx=11, bolt_mat_idx=1)
    # Cooling louver slots atop glare pod
    for li in range(5):
        _add_bevel_box_frame(bm, gp_o, gp_r, gp_u, gp_f, (-0.040 + li * 0.020, 0.032, 0.0145),
                             (0.012, 0.032, 0.0026), 0.0, 1, 1)
    hud_specs["E_TOP_GLARE"] = (gp_o + gp_f * (-0.0028), gp_r, gp_u, -gp_f, 0.138, 0.022)

    # 3. HERO TOP-RIGHT TUBULAR CYLINDRICAL TARGETING SCOPE / OPTIC HOOD (PROUD ON TOP OF DASH, Ref 2, 3, 4!)
    sc_base = Vector((0.164, 0.760, -0.121))
    sc_dir = Vector((-0.12, -0.992, 0.03)).normalized()
    # Rear body + stepped main barrel + knurled focus ring + molded sun hood + emerald optic lens
    _add_cylinder(bm, sc_base - sc_dir * 0.040, sc_base + sc_dir * 0.018, 0.0170, 0.0185, segs=28, mat_idx=0)
    _add_knurled_dial(bm, sc_base - sc_dir * 0.006, sc_dir, r=0.0195, h=0.014, flutes=16, mat_metal=1, mat_cap=11)
    _add_ring_bezel(bm, sc_base + sc_dir * 0.032, sc_dir, 0.0135, 0.0192, 0.016, segs=28, mat_idx=11)
    _add_ring_bezel(bm, sc_base + sc_dir * 0.040, sc_dir, 0.0140, 0.0188, 0.006, segs=28, mat_idx=1)
    _add_cylinder(bm, sc_base + sc_dir * 0.018, sc_base + sc_dir * 0.028, 0.0138, 0.0135,
                  segs=28, bevel_caps=0.002, mat_idx=3)
    # Dual machined scope mounting saddle rings & pedestal anchored onto dash top
    for s_off in (-0.020, 0.010):
        _add_ring_bezel(bm, sc_base + sc_dir * s_off, sc_dir, 0.0178, 0.0208, 0.006, segs=24, mat_idx=1)
    _add_bevel_box_frame(bm, sc_base, Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, -0.020), (0.024, 0.040, 0.022), 0.0025, 1, 0)

    # 4. HERO HUGE RECESSED CENTER-RIGHT SQUARE TACTICAL MONITOR (E_MAIN_SQUARE - Ref 2, 3, 4!)
    sq_x, sq_z, sq_w, sq_h = 0.090, -0.028, 0.154, 0.154
    # Outer brushed-steel heavy bezel + 8 hex fasteners
    _add_recessed_bezel(bm, co, cr, cu, cf, sq_x, -0.006, sq_z, sq_w, sq_h,
                        frame_t=0.011, depth=0.016, mat_idx=1, bolt_mat_idx=1, mid_bolts=True)
    # Inner satin-gloss molded plastic stepped screen trim lip
    _add_recessed_bezel(bm, co, cr, cu, cf, sq_x, -0.009, sq_z, sq_w - 0.004, sq_h - 0.004,
                        frame_t=0.0038, depth=0.008, mat_idx=11, bolt_mat_idx=None)
    # Iconic 3 small circular molded-plastic buttons inside upper-right monitor bezel (Ref 2 & Ref 4!)
    for bi in range(3):
        bp = co + cr * (sq_x + 0.044 + bi * 0.011) + cf * (-0.013) + cu * (sq_z + sq_h * 0.5 + 0.0055)
        _add_cylinder(bm, bp + cf * 0.003, bp - cf * 0.004, 0.0034, 0.0030, segs=16, mat_idx=11)
    # Iconic graduated right-edge scale rail + left-edge latch block + bottom inline wire connector block (Ref 2!)
    _add_bevel_box_frame(bm, co, cr, cu, cf, (sq_x + sq_w * 0.5 - 0.003, -0.012, sq_z),
                         (0.007, 0.005, sq_h * 0.86), 0.0008, 1, 1)
    _add_bevel_box_frame(bm, co, cr, cu, cf, (sq_x - sq_w * 0.5 - 0.003, -0.014, sq_z + 0.016),
                         (0.009, 0.008, 0.026), 0.0014, 1, 1)
    _add_bevel_box_frame(bm, co, cr, cu, cf, (sq_x - 0.036, -0.015, sq_z - sq_h * 0.5 - 0.004),
                         (0.026, 0.008, 0.010), 0.0014, 1, 11)
    hud_specs["E_MAIN_SQUARE"] = (co + cr * sq_x + cf * (-0.0075) + cu * sq_z,
                                  cr, cu, -cf, sq_w - 0.004, sq_h - 0.004)

    # 5. LOWER-LEFT VIVID COBALT-BLUE E-WING SCHEMATIC SCREEN (E_BLUE_SCHEM - Ref 3, 4!)
    bl_x, bl_z = -0.132, -0.072
    _add_recessed_bezel(bm, co, cr, cu, cf, bl_x, -0.005, bl_z, 0.098, 0.080,
                        frame_t=0.0075, depth=0.012, mat_idx=11, bolt_mat_idx=1)
    hud_specs["E_BLUE_SCHEM"] = (co + cr * bl_x + cf * (-0.0068) + cu * bl_z,
                                 cr, cu, -cf, 0.094, 0.076)

    # Twin small stacked circular louvered vent/speaker grilles right next to E_BLUE_SCHEM (Ref 2 & Ref 4!)
    for vi in range(2):
        vc = co + cr * (-0.071) + cf * (-0.007) + cu * (-0.056 - vi * 0.028)
        _add_ring_bezel(bm, vc, -cf, 0.0095, 0.0128, 0.008, segs=24, mat_idx=1)
        _add_cylinder(bm, vc + cf * 0.002, vc - cf * 0.002, 0.0095, 0.0095, segs=20, mat_idx=11)
        for sl in (-0.004, 0.0, 0.004):
            _add_bevel_box_frame(bm, vc, cr, cu, cf, (0.0, -0.0025, sl),
                                 (0.015, 0.0025, 0.0018), 0.0003, 1, 1)

    # 6. HERO MID-LEFT PROTRUDING MACHINED STEEL ROUND GYRO/RADAR BEZEL (E_GYRO_ROUND - Ref 2, 3, 4!)
    gyro_c = co + cr * (-0.120) + cf * (-0.015) + cu * 0.022
    _add_ring_bezel(bm, gyro_c, -cf, 0.030, 0.043, 0.028, segs=32, mat_idx=1)
    _add_ring_bezel(bm, gyro_c - cf * 0.011, -cf, 0.029, 0.035, 0.008, segs=32, mat_idx=11)
    # 4 cardinal mounting lugs with hex bolts + iconic 4-o'clock calibration thumb knob (Ref 2 & 3!)
    for ci in range(4):
        ang = math.radians(45.0 + ci * 90.0)
        lug_p = gyro_c + cr * (math.cos(ang) * 0.042) + cu * (math.sin(ang) * 0.042) + cf * 0.004
        _add_cylinder(bm, lug_p + cf * 0.008, lug_p - cf * 0.005, 0.0062, 0.0056, segs=12, bevel_caps=0.0, mat_idx=1)
        _add_hex_screw(bm, lug_p - cf * 0.005, -cf, r=0.0028, h=0.0020, mat_idx=1, mat_dark=0)
    knob_g = gyro_c + cr * 0.036 + cu * (-0.022) - cf * 0.008
    _add_knurled_dial(bm, knob_g, -cf, r=0.0068, h=0.012, flutes=10, mat_metal=1, mat_cap=11)
    hud_specs["E_GYRO_ROUND"] = (gyro_c - cf * 0.0025, cr, cu, -cf, 0.058, 0.058, True)

    # Left-of-gyro vertical micro-switch & rocker strip (Ref 2 & 4!)
    for mi in range(3):
        _add_guarded_toggle(bm, co, cr, cu, cf, -0.184, -0.005, 0.044 - mi * 0.020,
                            tilt_up=(mi % 2 == 0), mat_metal=1, mat_guard=11)
    _add_bevel_box_frame(bm, co, cr, cu, cf, (-0.182, -0.007, -0.018), (0.024, 0.010, 0.014), 0.0015, 1, 7)

    # 7. TOP-RIGHT DUAL HORIZONTAL GREEN-TO-RED SEGMENTED BAR METERS (E_TOP_BARS - Ref 3, 4!)
    _add_recessed_bezel(bm, co, cr, cu, cf, 0.148, -0.005, 0.094, 0.096, 0.044,
                        frame_t=0.0065, depth=0.012, mat_idx=1, bolt_mat_idx=1)
    hud_specs["E_TOP_BARS"] = (co + cr * 0.148 + cf * (-0.0072) + cu * 0.094,
                               cr, cu, -cf, 0.092, 0.040)

    # 8. VERTICAL CENTER DIVIDER COLUMN: 3 GLOWING VIOLET KEYS + 3 ABILITY TILES (E_MID_COL) + 5 SOFT KEYCAPS
    _add_recessed_bezel(bm, co, cr, cu, cf, -0.052, -0.005, -0.012, 0.026, 0.136,
                        frame_t=0.005, depth=0.010, mat_idx=11, bolt_mat_idx=1)
    hud_specs["E_MID_COL"] = (co + cr * (-0.052) + cf * (-0.0072) + cu * (-0.012),
                              cr, cu, -cf, 0.024, 0.132)
    for bi in range(5):
        _add_bevel_box_frame(bm, co, cr, cu, cf, (-0.018, -0.009, 0.036 - bi * 0.022),
                             (0.026, 0.011, 0.015), 0.0018, 1, 1)
        _add_bevel_box_frame(bm, co, cr, cu, cf, (-0.018, -0.014, 0.036 - bi * 0.022),
                             (0.021, 0.004, 0.010), 0.0, 1, 11)

    # 9. UPPER-LEFT GUARDED TOGGLE BANK (2x3) + TWIN RECESSED MINI-DIALS + UPPER-CENTER 3 FADER SLOTS + PATCH BAY!
    for ti in range(6):
        tx = -0.190 + (ti % 3) * 0.023
        tz = 0.105 - (ti // 3) * 0.022
        _add_guarded_toggle(bm, co, cr, cu, cf, tx, -0.005, tz, tilt_up=(ti % 2 == 0), mat_metal=1, mat_guard=11)
    # Twin backlit rocker strips + twin small circular mini-gauges (Ref 2, 3, 4!)
    for ri in range(2):
        _add_bevel_box_frame(bm, co, cr, cu, cf, (-0.118, -0.008, 0.105 - ri * 0.020),
                             (0.022, 0.008, 0.010), 0.0012, 1, 9)
    for di in range(2):
        dc = co + cr * (-0.074 + di * 0.032) + cf * (-0.008) + cu * 0.098
        _add_ring_bezel(bm, dc, -cf, 0.010, 0.0138, 0.012, segs=24, mat_idx=1)
        _add_cylinder(bm, dc + cf * 0.003, dc - cf * 0.002, 0.0098, 0.0098, segs=24, mat_idx=11)
        _add_cylinder(bm, dc - cf * 0.002, dc - cf * 0.005, 0.0045, 0.0045, segs=16, mat_idx=9 if di == 1 else 10)
    # 3 vertical fader channels with blue/red/green glowing indicator strips + molded plastic slider thumbs (Ref 3 & 4!)
    for fi, fm in enumerate([9, 7, 8]):
        fx = -0.012 + fi * 0.022
        _add_bevel_box_frame(bm, co, cr, cu, cf, (fx, -0.008, 0.098), (0.017, 0.013, 0.034), 0.002, 1, 1)
        _add_bevel_box_frame(bm, co, cr, cu, cf, (fx, -0.014, 0.098), (0.0055, 0.005, 0.026), 0.001, 1, fm)
        _add_bevel_box_frame(bm, co, cr, cu, cf, (fx, -0.017, 0.098 + (fi - 1) * 0.006),
                             (0.011, 0.006, 0.006), 0.001, 1, 11)
    # Machined steel patch-bay terminal block + 2x3 matrix of glowing jewel domes (Ref 3 & 4!)
    _add_bevel_box_frame(bm, co, cr, cu, cf, (0.068, -0.010, 0.116), (0.044, 0.014, 0.014), 0.002, 1, 1)
    for ji in range(6):
        jx = 0.052 + (ji % 3) * 0.016
        jz = 0.096 - (ji // 3) * 0.016
        jc = co + cr * jx + cf * (-0.007) + cu * jz
        _add_ring_bezel(bm, jc, -cf, 0.0042, 0.0062, 0.006, segs=16, mat_idx=1)
        _add_cylinder(bm, jc + cf * 0.001, jc - cf * 0.004, 0.0042, 0.0032, segs=16, mat_idx=10 if ji % 2 == 0 else 8)

    # 10. HERO EXPOSED COLORED PATCH-BAY JUMPER WIRES + MACHINED END FERRULES (BLUE, RED & GREEN - Ref 3 & 4!)
    wire_defs = [
        (4, [
            co + cr * 0.046 + cf * (-0.012) + cu * 0.114,
            co + cr * 0.028 + cf * (-0.028) + cu * 0.068,
            co + cr * (-0.004) + cf * (-0.024) + cu * 0.020,
            co + cr * (-0.010) + cf * (-0.010) + cu * (-0.098),
        ]),
        (5, [
            co + cr * 0.084 + cf * (-0.012) + cu * 0.114,
            co + cr * 0.098 + cf * (-0.032) + cu * 0.068,
            co + cr * 0.020 + cf * (-0.028) + cu * 0.048,
            co + cr * 0.006 + cf * (-0.012) + cu * (-0.110),
        ]),
        (6, [
            co + cr * 0.068 + cf * (-0.012) + cu * 0.116,
            co + cr * 0.118 + cf * (-0.034) + cu * 0.124,
            co + cr * 0.108 + cf * (-0.028) + cu * 0.084,
            co + cr * 0.092 + cf * (-0.012) + cu * 0.080,
        ]),
        (6, [
            co + cr * 0.172 + cf * (-0.012) + cu * (-0.016),
            co + cr * 0.180 + cf * (-0.028) + cu * (-0.062),
            co + cr * 0.152 + cf * (-0.026) + cu * (-0.114),
            co + cr * 0.056 + cf * (-0.012) + cu * (-0.114),
        ]),
    ]
    for w_mat, (p0, p1, p2, p3) in wire_defs:
        _add_tube_curve(bm, p0, p1, p2, p3, r_base=0.0026, steps=22, segs=10, mat_idx=w_mat)
        # Steel connector ferrules at both ends of each jumper cable
        for ep in (p0, p3):
            _add_cylinder(bm, ep + cf * 0.004, ep - cf * 0.005, 0.0044, 0.0038, segs=10, bevel_caps=0.0, mat_idx=1)

    # 11. HERO THICK CORRUGATED BLACK FLEXIBLE HOSE + 6-BOLT FLANGE (Ref 2, 3, 4!)
    # IMPORTANT: steps = 4 * ribs (96 = 4 * 24) so sin(2*pi*ribs*s) hits EVERY +1 peak & -1 valley sharply!
    h_start = co + cr * (-0.046) + cf * (-0.012) + cu * (-0.092)
    _add_ring_bezel(bm, h_start, -cf, 0.0165, 0.0265, 0.018, segs=28, mat_idx=1)
    _add_ring_bezel(bm, h_start - cf * 0.008, -cf, 0.0170, 0.0215, 0.010, segs=28, mat_idx=11)
    for bi in range(6):
        ba = 2.0 * math.pi * bi / 6.0
        bp = h_start + cr * (math.cos(ba) * 0.0225) + cu * (math.sin(ba) * 0.0225) - cf * 0.009
        _add_hex_screw(bm, bp, -cf, r=0.0022, h=0.0018, mat_idx=1, mat_dark=0)
    _add_tube_curve(
        bm,
        h_start - cf * 0.005,
        h_start + Vector((-0.028, -0.15, -0.055)),
        h_start + Vector((-0.072, -0.30, -0.175)),
        h_start + Vector((-0.105, -0.46, -0.300)),
        r_base=0.0180, r_amp=0.0044, ribs=22, steps=88, segs=18, mat_idx=2,
    )

    # 12. FLUSH SCULPTED TRAPEZOIDAL SIDE CHEEK WINGS (ZERO GAP, TAPERED SILHOUETTE - Ref 2 & Ref 4!)
    # Left cheek wing: inner seam flush with main console left edge (-0.220)
    p_seam_l = co + cr * (-0.220)
    _, lc_r0, lc_u0, lc_f0 = _make_panel_frame(p_seam_l, yaw_deg=-32.0, pitch_deg=14.0)
    lc_o = p_seam_l - lc_r0 * 0.074 + lc_u0 * (-0.008)
    lc_o, lc_r, lc_u, lc_f = _make_panel_frame(lc_o, yaw_deg=-32.0, pitch_deg=14.0)

    _add_trapezoid_panel(bm, lc_o, lc_r, lc_u, lc_f, (0.0, 0.050, 0.0),
                         w_bot=0.160, w_top=0.068, depth=0.102, height=0.236, top_shift_x=0.046,
                         bevel_w=0.006, bevel_segs=2, mat_idx=0)
    _add_trapezoid_panel(bm, lc_o, lc_r, lc_u, lc_f, (0.004, -0.004, -0.004),
                         w_bot=0.132, w_top=0.050, depth=0.010, height=0.200, top_shift_x=0.040,
                         bevel_w=0.0022, bevel_segs=1, mat_idx=0)
    # Clean flush outer steel edge bead along left sloped cheek edge (circular rod -> zero twist!)
    _add_cylinder(bm, lc_o + lc_r * (-0.076) + lc_f * (-0.004) + lc_u * (-0.114),
                  lc_o + lc_r * 0.012 + lc_f * (-0.004) + lc_u * 0.114, 0.0052, 0.0052, segs=12, mat_idx=1)
    # 5 glowing jewel indicator lamps in machined steel bezels along sloped left cheek (Ref 4!)
    for ji, jm in enumerate([10, 8, 7, 9, 8]):
        frac = ji / 4.0
        jx = 0.022 - frac * 0.036
        jz = 0.064 - frac * 0.118
        jp = lc_o + lc_r * jx + lc_f * (-0.010) + lc_u * jz
        _add_ring_bezel(bm, jp, -lc_f, 0.0056, 0.0088, 0.007, segs=16, mat_idx=1)
        _add_cylinder(bm, jp + lc_f * 0.002, jp - lc_f * 0.006, 0.0056, 0.0042, segs=16, bevel_caps=0.001, mat_idx=jm)
    # Twin lower recessed toggle/indicator pods + guarded toggles on left cheek
    for ti in range(2):
        _add_guarded_toggle(bm, lc_o, lc_r, lc_u, lc_f, 0.042, -0.008, -0.062 - ti * 0.026,
                            tilt_up=(ti == 0), mat_metal=1, mat_guard=11)
    for bx, bz in [(0.056, 0.088), (0.056, -0.092), (-0.052, -0.092)]:
        _add_hex_screw(bm, lc_o + lc_r * bx + lc_f * (-0.009) + lc_u * bz, -lc_f, r=0.0028, h=0.0020, mat_idx=1, mat_dark=0)

    # Right cheek wing: inner seam flush with main console right edge (+0.220)
    p_seam_r = co + cr * 0.220
    _, rc_r0, rc_u0, rc_f0 = _make_panel_frame(p_seam_r, yaw_deg=32.0, pitch_deg=14.0)
    rc_o = p_seam_r + rc_r0 * 0.074 + rc_u0 * (-0.008)
    rc_o, rc_r, rc_u, rc_f = _make_panel_frame(rc_o, yaw_deg=32.0, pitch_deg=14.0)

    _add_trapezoid_panel(bm, rc_o, rc_r, rc_u, rc_f, (0.0, 0.050, 0.0),
                         w_bot=0.160, w_top=0.068, depth=0.102, height=0.236, top_shift_x=-0.046,
                         bevel_w=0.006, bevel_segs=2, mat_idx=0)
    _add_trapezoid_panel(bm, rc_o, rc_r, rc_u, rc_f, (-0.004, -0.004, -0.004),
                         w_bot=0.132, w_top=0.050, depth=0.010, height=0.200, top_shift_x=-0.040,
                         bevel_w=0.0022, bevel_segs=1, mat_idx=0)
    _add_cylinder(bm, rc_o + rc_r * 0.076 + rc_f * (-0.004) + rc_u * (-0.114),
                  rc_o + rc_r * (-0.012) + rc_f * (-0.004) + rc_u * 0.114, 0.0052, 0.0052, segs=12, mat_idx=1)

    # HERO RIBBED THROTTLE / POWER SLIDER TRACK + KNURLED ROTARY CAP on right cheek (Ref 2, 3, 4!)
    # Recessed metallic slider channel + 18 fine machined detent ribs along track!
    _add_bevel_box_frame(bm, rc_o, rc_r, rc_u, rc_f, (-0.022, -0.009, 0.004), (0.024, 0.010, 0.142), 0.0018, 1, 1)
    _add_bevel_box_frame(bm, rc_o, rc_r, rc_u, rc_f, (-0.022, -0.012, 0.004), (0.006, 0.008, 0.128), 0.0, 1, 11)
    for ri in range(18):
        rz = -0.056 + ri * 0.0070
        for rx_side in (-0.0085, 0.0085):
            _add_bevel_box_frame(bm, rc_o, rc_r, rc_u, rc_f, (-0.022 + rx_side, -0.0145, rz),
                                 (0.0052, 0.0032, 0.0022), 0.0, 1, 11)
    # Knurled machined rotary dial/throttle knob riding in upper track!
    kn_p = rc_o + rc_r * (-0.022) + rc_f * (-0.013) + rc_u * 0.040
    _add_knurled_dial(bm, kn_p, -rc_f, r=0.0122, h=0.021, flutes=16, mat_metal=1, mat_cap=11)

    # Right cheek 2x3 cluster of guarded mini dials & glowing jewel indicators (Ref 2, 3, 4!)
    for ki in range(6):
        kx = 0.012 + (ki % 2) * 0.024
        kz = 0.012 - (ki // 2) * 0.022
        kp = rc_o + rc_r * kx + rc_f * (-0.010) + rc_u * kz
        if ki < 4:
            _add_knurled_dial(bm, kp, -rc_f, r=0.0062, h=0.010, flutes=8, mat_metal=1, mat_cap=11)
        else:
            _add_ring_bezel(bm, kp, -rc_f, 0.0045, 0.0072, 0.006, segs=16, mat_idx=1)
            _add_cylinder(bm, kp + rc_f * 0.001, kp - rc_f * 0.005, 0.0045, 0.0036, segs=16, bevel_caps=0.0008, mat_idx=10 if ki == 4 else 8)
    for ti, tm in enumerate([7, 10]):
        tp = rc_o + rc_r * (-0.046) + rc_f * (-0.010) + rc_u * (-0.064 - ti * 0.022)
        _add_ring_bezel(bm, tp, -rc_f, 0.0042, 0.0068, 0.006, segs=14, mat_idx=1)
        _add_cylinder(bm, tp + rc_f * 0.001, tp - rc_f * 0.005, 0.0042, 0.0034, segs=14, bevel_caps=0.0008, mat_idx=tm)
    for bx, bz in [(-0.056, 0.088), (-0.056, -0.092), (0.052, -0.092)]:
        _add_hex_screw(bm, rc_o + rc_r * bx + rc_f * (-0.009) + rc_u * bz, -rc_f, r=0.0028, h=0.0020, mat_idx=1, mat_dark=0)

    # 13. PORT & STARBOARD LOWER SIDE CONSOLES WITH ILLUMINATED LED STRIPS & RIBBED ARMREST SWITCHES (Ref 2 & 4!)
    # Kept strictly below z <= -0.235 so side windows stay 100% open!
    for side in (-1.0, 1.0):
        sr_o, sr_r, sr_u, sr_f = _make_panel_frame((side * 0.402, 0.44, -0.304),
                                                   yaw_deg=side * 66.0, pitch_deg=22.0)
        # Main lower angled side-console housing
        _add_bevel_box_frame(bm, sr_o, sr_r, sr_u, sr_f, (0.0, 0.048, 0.0), (0.50, 0.10, 0.125),
                             bevel_w=0.007, bevel_segs=1, mat_idx=0)
        # Protective dual machined rails framing the glowing LED strip recess
        for gz in (-0.016, 0.012):
            _add_bevel_box_frame(bm, sr_o, sr_r, sr_u, sr_f, (0.0, -0.008, gz), (0.43, 0.010, 0.007), 0.0012, 1, 1)
        # Sculpted molded-plastic armrest switch pod with 3 recessed tactile push-buttons + fine grip ribs (Ref 2 & 4!)
        arm_x = -side * 0.045
        _add_bevel_box_frame(bm, sr_o, sr_r, sr_u, sr_f, (arm_x, -0.010, 0.032),
                             (0.115, 0.024, 0.042), 0.004, 1, 11)
        # 3 tactile armrest switches
        for si in range(3):
            sx = arm_x + (-0.024 + si * 0.024)
            sp = sr_o + sr_r * sx + sr_f * (-0.022) + sr_u * 0.032
            _add_ring_bezel(bm, sp, -sr_f, 0.0044, 0.0068, 0.006, segs=14, mat_idx=1)
            _add_cylinder(bm, sp + sr_f * 0.002, sp - sr_f * 0.005, 0.0044, 0.0038, segs=14, bevel_caps=0.0, mat_idx=11)
        # Fine ribbed wrist-grip strips flanking armrest
        for ri in range(6):
            rx = arm_x + side * (0.072 + ri * 0.011)
            _add_bevel_box_frame(bm, sr_o, sr_r, sr_u, sr_f, (rx, -0.008, 0.028),
                                 (0.0045, 0.010, 0.024), 0.0, 1, 1)
        # Corner hex fasteners on armrest pod
        for ax in (-0.048, 0.048):
            _add_hex_screw(bm, sr_o + sr_r * (arm_x + ax) + sr_f * (-0.022) + sr_u * 0.044,
                           -sr_f, r=0.0024, h=0.0018, mat_idx=1, mat_dark=0)

        hud_specs[f"E_SIDE_STRIPS_{'L' if side < 0 else 'R'}"] = (
            sr_o + sr_f * (-0.010) + sr_u * (-0.002), sr_r, sr_u, -sr_f, 0.42, 0.020
        )

    _finish_bm(bm, obj, smooth=True)
    return obj, hud_specs


# ==============================================================================
# 6. ENCLOSED COCKPIT TUB, SLEEK LOW SIDEWALLS, SEAT, BULKHEAD & R7 ASTROMECH
# ==============================================================================

def _add_r7_astromech_dome(bm, center, r=0.175, mat_dark=0, mat_hull=1, mat_steel=2,
                           mat_optic=5, mat_teal=6):
    # Sculpted New Republic R7 Astromech Dome + Recessed Armored Socket Collar (exact match to Ref 1!)
    c = Vector(center)

    # 1. Recessed circular armored socket collar embedded in dorsal deck
    _add_ring_bezel(bm, c + Vector((0.0, 0.0, -0.018)), Vector((0.0, 0.0, 1.0)),
                    r + 0.008, r + 0.056, 0.046, segs=30, mat_idx=mat_hull, uv_rect=(0.02, 0.68, 0.0, 1.0))
    _add_ring_bezel(bm, c + Vector((0.0, 0.0, 0.004)), Vector((0.0, 0.0, 1.0)),
                    r + 0.004, r + 0.022, 0.018, segs=30, mat_idx=mat_steel)
    # 8 recessed hex mounting bolts around collar rim
    for bi in range(8):
        ba = 2.0 * math.pi * bi / 8.0
        bp = c + Vector((math.cos(ba) * (r + 0.036), math.sin(ba) * (r + 0.036), 0.006))
        _add_hex_screw(bm, bp, Vector((0.0, 0.0, 1.0)), r=0.0048, h=0.0032, mat_idx=mat_steel, mat_dark=mat_dark)

    # 2. Smooth hemispherical R7 dome body with cylindrical lower skirt (segs=32, 7 latitude rings!)
    segs = 32
    n_lat = 7
    rings = []
    # Base cylindrical skirt below hemisphere equator
    for z_off in (-0.038, 0.0):
        rings.append([bm.verts.new(c + Vector((math.cos(2.0 * math.pi * k / segs) * r,
                                               math.sin(2.0 * math.pi * k / segs) * r,
                                               z_off))) for k in range(segs)])
    for li in range(1, n_lat):
        phi = (math.pi * 0.5) * (li / float(n_lat))
        rr = r * math.cos(phi)
        zz = r * math.sin(phi)
        rings.append([bm.verts.new(c + Vector((math.cos(2.0 * math.pi * k / segs) * rr,
                                               math.sin(2.0 * math.pi * k / segs) * rr,
                                               zz))) for k in range(segs)])
    top_v = bm.verts.new(c + Vector((0.0, 0.0, r)))
    dome_faces = []
    for ri in range(len(rings) - 1):
        rA, rB = rings[ri], rings[ri + 1]
        for k in range(segs):
            nk = (k + 1) % segs
            f = bm.faces.new((rA[k], rA[nk], rB[nk], rB[k]))
            f.material_index = mat_steel
            dome_faces.append(f)
    r_last = rings[-1]
    for k in range(segs):
        nk = (k + 1) % segs
        f = bm.faces.new((r_last[k], r_last[nk], top_v))
        f.material_index = mat_steel
        dome_faces.append(f)
    _apply_box_uv(bm, scale=3.0, faces=dome_faces)

    # 3. Raised New Republic Teal/Slate Radial Trapezoidal Dome Armor Panels (Ref 1!)
    for pi in range(8):
        ang = math.radians(pi * 45.0 + 22.5)
        rdir = Vector((math.cos(ang), math.sin(ang), 0.0))
        tdir = Vector((-math.sin(ang), math.cos(ang), 0.0))
        # Lower skirt panel band
        p_lo = c + rdir * (r + 0.0025) + Vector((0.0, 0.0, 0.022))
        _add_bevel_box_frame(bm, p_lo, tdir, Vector((0.0, 0.0, 1.0)), rdir,
                             (0.0, 0.0, 0.0), (0.068, 0.006, 0.036), 0.0012, 1, mat_teal)
        # Upper sloped dome pie panel
        el = math.radians(46.0)
        n_hi = (rdir * math.cos(el) + Vector((0.0, 0.0, math.sin(el)))).normalized()
        u_hi = tdir.cross(n_hi).normalized()
        p_hi = c + n_hi * (r + 0.002)
        _add_trapezoid_panel(bm, p_hi, tdir, u_hi, n_hi, (0.0, 0.0, 0.0),
                             w_bot=0.064, w_top=0.036, depth=0.0055, height=0.064,
                             bevel_w=0.0, bevel_segs=1, mat_idx=mat_teal)

    # Crown ring cap + center radar dish pip
    _add_ring_bezel(bm, c + Vector((0.0, 0.0, r - 0.004)), Vector((0.0, 0.0, 1.0)),
                    0.026, 0.056, 0.010, segs=24, mat_idx=mat_teal)
    _add_cylinder(bm, c + Vector((0.0, 0.0, r - 0.006)), c + Vector((0.0, 0.0, r + 0.006)),
                  0.024, 0.020, segs=24, bevel_caps=0.002, mat_idx=mat_dark)

    # 4. Iconic Protruding Forward Photoreceptor Radar-Eye Housing & Glossy Black Optical Lens (Ref 1!)
    eye_dir = Vector((0.18, 0.94, 0.28)).normalized()
    eye_r = Vector((0.0, 0.0, 1.0)).cross(eye_dir).normalized()
    eye_u = eye_dir.cross(eye_r).normalized()
    eye_pos = c + eye_dir * (r + 0.005)
    _add_trapezoid_panel(bm, eye_pos, eye_r, eye_u, eye_dir, (0.0, 0.008, 0.0),
                         w_bot=0.064, w_top=0.048, depth=0.026, height=0.052,
                         bevel_w=0.0032, bevel_segs=1, mat_idx=mat_teal)
    _add_ring_bezel(bm, eye_pos + eye_dir * 0.020, eye_dir, 0.016, 0.021, 0.010, segs=24, mat_idx=mat_dark)
    _add_cylinder(bm, eye_pos + eye_dir * 0.014, eye_pos + eye_dir * 0.026, 0.016, 0.013,
                  segs=24, bevel_caps=0.003, mat_idx=mat_optic)

    # 5. Side Holo-Projector Turret + Logic Display Slots (Ref 1!)
    hp_dir = Vector((-0.56, 0.72, 0.40)).normalized()
    hp_pos = c + hp_dir * (r + 0.004)
    _add_ring_bezel(bm, hp_pos, hp_dir, 0.012, 0.019, 0.016, segs=24, mat_idx=mat_steel)
    _add_cylinder(bm, hp_pos, hp_pos + hp_dir * 0.014, 0.012, 0.009, segs=24, bevel_caps=0.003, mat_idx=mat_optic)

    # Rear-side utility sensor nub
    sb_dir = Vector((0.68, 0.56, 0.46)).normalized()
    sb_pos = c + sb_dir * (r + 0.004)
    _add_cylinder(bm, sb_pos - sb_dir * 0.004, sb_pos + sb_dir * 0.018, 0.014, 0.011, segs=20, mat_idx=mat_dark)
    _add_cylinder(bm, sb_pos + sb_dir * 0.015, sb_pos + sb_dir * 0.022, 0.008, 0.006, segs=18, mat_idx=mat_optic)


def _build_cockpit_tub(mats):
    # Mat indices: 0=black_metal, 1=nr_hull, 2=steel, 3=seat_pad, 4=hose_rubber,
    #              5=r7_optic, 6=r7_teal, 7=molded_plastic
    obj = _new_mesh_obj("Ewing_Cockpit_Tub", [
        mats["black_metal"], mats["nr_hull"], mats["steel"], mats["seat_pad"],
        mats["hose_rubber"], mats["r7_optic"], mats["r7_teal"], mats["molded_plastic"],
    ])
    bm = bmesh.new()

    # 1. Floor pan & forward footwell bulkhead (100% enclosed watertight tub)
    fl_o, fl_r, fl_u, fl_f = _make_panel_frame((0.0, 0.16, -0.58), 0.0, 0.0)
    _add_bevel_box_frame(bm, fl_o, fl_r, fl_u, fl_f, (0.0, 0.0, -0.03), (0.98, 1.56, 0.06), 0.008, 1, 0)
    # Forward nose footwell closeout plate under main console (y=0.80, z=-0.58..-0.24)
    _add_bevel_box_frame(bm, Vector((0.0, 0.80, -0.41)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (0.76, 0.06, 0.34), 0.008, 1, 0)

    # 2. FIX 1: STRICTLY LOW INNER TUB SIDEWALLS + SLEEK CONTOURED WHITE/BLUE EXTERIOR FUSELAGE SHOULDERS!
    # Every vertex along the cockpit window bay (y > -0.35) has top z <= -0.242 < -0.23 -> 100% OPEN SIDE WINDOWS!
    for side in (-1.0, 1.0):
        # Contoured inner dark tub sidewall loft (tapers inward cleanly from rear y=-0.44 to nose y=0.78)
        inner_stations = []
        for yy, x_in, z_top in [
            (-0.44, 0.505, -0.242),
            ( 0.16, 0.455, -0.246),
            ( 0.66, 0.362, -0.250),
            ( 0.80, 0.340, -0.256),
        ]:
            pts = [
                (side * x_in,          yy, z_top),
                (side * (x_in + 0.045), yy, z_top - 0.004),
                (side * (x_in + 0.045), yy, -0.585),
                (side * (x_in - 0.025), yy, -0.585),
            ]
            if side < 0.0:
                pts = list(reversed(pts))
            inner_stations.append(pts)
        _add_lofted_shell(bm, inner_stations, closed_ring=True, cap_ends=True, mat_idx=0)

        # Structural inner vertical frame ribs & 3 recessed machined round dial/vent ports (Ref 1!)
        for ri in range(4):
            ry = -0.30 + ri * 0.22
            frac = (ry + 0.44) / 1.10
            rx = side * (0.500 - frac * 0.135)
            _add_bevel_box_frame(bm, Vector((rx, ry, -0.41)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                                 (0.0, 0.0, 0.0), (0.018, 0.022, 0.31), 0.003, 1, 0)
        for pi in range(3):
            py = -0.06 + pi * 0.115
            px = side * (0.466 - pi * 0.012)
            pc = Vector((px, py, -0.315))
            _add_ring_bezel(bm, pc, Vector((-side, 0.0, 0.0)), 0.016, 0.024, 0.015, segs=28, mat_idx=2)
            _add_cylinder(bm, pc + Vector((side * 0.004, 0.0, 0.0)), pc - Vector((side * 0.006, 0.0, 0.0)),
                          0.0065, 0.0055, segs=16, mat_idx=7)

        # SLEEK ANGLED EXTERIOR WHITE & NEW REPUBLIC BLUE FUSELAGE SHOULDER (top z <= -0.244!)
        # Angles sharply outward & downward like an X-Wing / E-Wing fuselage flank!
        outer_white_stations = []
        outer_blue_stations = []
        for yy, x0, z_top in [
            (-1.12, 0.540, -0.242),
            (-0.44, 0.525, -0.244),
            ( 0.16, 0.478, -0.248),
            ( 0.66, 0.388, -0.254),
            ( 0.96, 0.335, -0.278),
        ]:
            # Upper weathered white angled fuselage shoulder deck (slopes down from z_top to z_top - 0.115)
            w_pts = [
                (side * x0,           yy, z_top),
                (side * (x0 + 0.052), yy, z_top - 0.022),
                (side * (x0 + 0.138), yy, z_top - 0.092),
                (side * (x0 + 0.148), yy, z_top - 0.145),
                (side * (x0 + 0.015), yy, z_top - 0.145),
            ]
            # Lower New Republic cobalt-blue squadron stripe band + angled lower fuselage belly
            b_pts = [
                (side * (x0 + 0.148), yy, z_top - 0.145),
                (side * (x0 + 0.156), yy, z_top - 0.250),
                (side * (x0 + 0.085), yy, -0.595),
                (side * (x0 + 0.015), yy, -0.595),
                (side * (x0 + 0.015), yy, z_top - 0.145),
            ]
            if side < 0.0:
                w_pts = list(reversed(w_pts))
                b_pts = list(reversed(b_pts))
            outer_white_stations.append(w_pts)
            outer_blue_stations.append(b_pts)

        _add_lofted_shell(bm, outer_white_stations, closed_ring=True, cap_ends=True,
                          mat_idx=1, uv_rect=(0.02, 0.68, 0.0, 1.0))
        _add_lofted_shell(bm, outer_blue_stations, closed_ring=True, cap_ends=True,
                          mat_idx=1, uv_rect=(0.76, 0.98, 0.0, 1.0))

    # 3. DETAILED REAR VERTICAL BULKHEAD & ARMORED CANOPY COLLAR (strictly behind y <= -0.38 - Ref 1!)
    bk_o, bk_r, bk_u, bk_f = _make_panel_frame((0.0, -0.44, -0.06), 0.0, 0.0)
    _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (0.0, -0.045, 0.0), (0.98, 0.09, 0.96), 0.010, 1, 0)
    # Recessed brushed-steel upper electronics bay + cooling louver fins & bolt strips (Ref 1!)
    _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (0.0, 0.014, 0.23), (0.68, 0.036, 0.24), 0.006, 1, 2)
    for fi in range(7):
        _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (-0.18 + fi * 0.06, 0.034, 0.25),
                             (0.036, 0.012, 0.14), 0.002, 1, 0)
    # Twin side rear avionics modules + conduit pipes + 3-dot status blocks (exact match to Ref 1!)
    for gx in (-0.26, 0.26):
        _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (gx, 0.028, 0.01), (0.16, 0.052, 0.26), 0.005, 1, 0)
        for ri in range(4):
            _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (gx, 0.056, 0.075 - ri * 0.034),
                                 (0.11, 0.012, 0.016), 0.002, 1, 2)
        for di in range(3):
            dp = bk_o + bk_r * (gx - 0.035 + di * 0.035) + bk_f * 0.056 + bk_u * 0.112
            _add_hex_screw(bm, dp, bk_f, r=0.0042, h=0.0030, mat_idx=2, mat_dark=0)
        # Vertical avionics conduit pipe
        _add_cylinder(bm, bk_o + bk_r * (gx * 0.62) + bk_f * 0.024 + bk_u * (-0.18),
                      bk_o + bk_r * (gx * 0.62) + bk_f * 0.024 + bk_u * 0.14, 0.009, 0.009, segs=16, mat_idx=2)

    # White Armored Rear Canopy Surround & Astromech Spine Deck strictly behind y = -0.38 (Ref 1!)
    _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (0.0, -0.36, 0.40), (0.94, 0.78, 0.13),
                         0.016, 1, 1, uv_rect=(0.02, 0.68, 0.0, 1.0))
    # Rear white side cheek armor fairings behind B-pillar (strictly y <= -0.38)
    for side in (-1.0, 1.0):
        _add_bevel_box_frame(bm, Vector((side * 0.50, -0.78, 0.06)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.14, 0.76, 0.64), 0.014, 1, 1, uv_rect=(0.02, 0.68, 0.0, 1.0))
        # Twin exterior thruster/vent ports on rear side armor (visible in Ref 1!)
        for vi in range(2):
            vc = Vector((side * 0.575, -0.68 - vi * 0.11, 0.08))
            _add_ring_bezel(bm, vc, Vector((side, 0.0, 0.0)), 0.018, 0.028, 0.020, segs=20, mat_idx=0)
    # Recessed dorsal hull greeble plates aft of R7 socket
    for dx in (-0.28, 0.28):
        _add_bevel_box_frame(bm, Vector((dx, -0.96, 0.41)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.16, 0.24, 0.028), 0.004, 1, 2)

    # 4. HERO SCULPTED R7 ASTROMECH DOME + RECESSED SOCKET COLLAR BEHIND BULKHEAD (Ref 1!)
    _add_r7_astromech_dome(bm, Vector((0.0, -0.78, 0.425)), r=0.172,
                           mat_dark=0, mat_hull=1, mat_steel=2, mat_optic=5, mat_teal=6)

    # 5. SCULPTED FREITEK EJECTION SEAT WITH BOLSTERS, QUILTED PADS & HEADREST (Ref 1!)
    st_o, st_r, st_u, st_f = _make_panel_frame((0.0, -0.24, -0.32), 0.0, -12.0)
    _add_bevel_box_frame(bm, st_o, st_r, st_u, st_f, (0.0, -0.045, 0.14), (0.39, 0.075, 0.55), 0.014, 1, 0)
    # Side shoulder & hip armor bolsters
    for sx in (-1.0, 1.0):
        _add_bevel_box_frame(bm, st_o, st_r, st_u, st_f, (sx * 0.205, 0.015, 0.10),
                             (0.055, 0.13, 0.46), 0.012, 1, 0)
    # Quilted horizontal backrest cushion pads + iconic blue-grey padded headrest (Ref 1!)
    for qi in range(4):
        _add_bevel_box_frame(bm, st_o, st_r, st_u, st_f, (0.0, 0.008, -0.06 + qi * 0.088),
                             (0.32, 0.048, 0.074), 0.012, 1, 4)
    _add_bevel_box_frame(bm, st_o, st_r, st_u, st_f, (0.0, 0.014, 0.345), (0.245, 0.068, 0.155), 0.016, 2, 3)
    # Twin metallic harness buckle loops on seat shoulders
    for sx in (-0.11, 0.11):
        _add_bevel_box_frame(bm, st_o, st_r, st_u, st_f, (sx, 0.025, 0.24), (0.036, 0.018, 0.048), 0.004, 1, 2)
    # Seat pan cushion + twin yellow/steel ejection pull-loop handles
    _add_bevel_box_frame(bm, Vector((0.0, -0.06, -0.50)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (0.38, 0.36, 0.08), 0.014, 1, 4)
    _add_ring_bezel(bm, Vector((0.0, 0.135, -0.505)), Vector((0.0, 0.85, 0.52)).normalized(),
                    0.022, 0.030, 0.010, segs=24, mat_idx=2)

    # 6. HERO CENTER FREITEK FLIGHT CONTROL STICK + RUDDER PEDALS (Ref 1!)
    # Corrugated base boot (steps = 4 * ribs = 24!) + curved brushed-steel shaft + sculpted grip + hat-switch
    _add_tube_curve(bm, Vector((0.0, 0.28, -0.56)), Vector((0.0, 0.27, -0.50)),
                    Vector((0.0, 0.26, -0.45)), Vector((0.0, 0.25, -0.40)),
                    r_base=0.028, r_amp=0.0045, ribs=6, steps=24, segs=20, mat_idx=4)
    _add_cylinder(bm, Vector((0.0, 0.25, -0.41)), Vector((0.0, 0.22, -0.34)), 0.014, 0.012, segs=24, mat_idx=2)
    _add_cylinder(bm, Vector((0.0, 0.22, -0.34)), Vector((0.0, 0.19, -0.255)), 0.018, 0.0165, segs=24, mat_idx=4)
    # Ergonomic top weapon-head + thumb hat-switch + trigger guard (molded aerospace plastic!)
    _add_bevel_box_frame(bm, Vector((0.0, 0.188, -0.248)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (0.044, 0.034, 0.032), 0.006, 2, 7)
    _add_knurled_dial(bm, Vector((0.0, 0.170, -0.246)), Vector((0.0, -1.0, 0.25)).normalized(),
                      r=0.0085, h=0.010, flutes=10, mat_metal=2, mat_cap=7)
    # Twin ribbed rudder pedals in forward footwell
    for sx in (-0.16, 0.16):
        _add_cylinder(bm, Vector((sx, 0.62, -0.56)), Vector((sx, 0.56, -0.45)), 0.010, 0.010, segs=16, mat_idx=2)
        _add_bevel_box_frame(bm, Vector((sx, 0.55, -0.46)), Vector((1, 0, 0)), Vector((0, 0.25, 0.97)).normalized(),
                             Vector((0, 0.97, -0.25)).normalized(), (0.0, 0.0, 0.0), (0.085, 0.018, 0.115), 0.003, 1, 2)

    _finish_bm(bm, obj, smooth=True)
    return obj


# ==============================================================================
# 7. TRAPEZOIDAL CANOPY GLASS (Ewing_Canopy_Glass)
# ==============================================================================

def _build_canopy_glass(mats):
    obj = _new_mesh_obj("Ewing_Canopy_Glass", [mats["glass"]])
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    # Smooth faceted-trapezoid canopy dome tucked strictly inside updated truss A-pillars & low side sills
    stations = [
        (-0.02, 0.480,  0.386, 0.505, -0.230),
        ( 0.22, 0.415,  0.278, 0.456, -0.236),
        ( 0.44, 0.342,  0.164, 0.406, -0.240),
        ( 0.69, 0.292, -0.042, 0.364, -0.244),
        ( 0.805, 0.264, -0.132, 0.272, -0.140),
    ]
    n_top = 18
    n_side = 8
    rings = []
    for (yy, tx, tz, sx, sz) in stations:
        row = []
        for i in range(n_side):
            f = i / float(n_side)
            row.append(bm.verts.new(Vector((-sx + (-tx + sx) * f, yy, sz + (tz - sz) * f))))
        for i in range(n_top + 1):
            f = i / float(n_top)
            px = -tx + (2.0 * tx) * f
            arch = math.sin(f * math.pi) * 0.026
            row.append(bm.verts.new(Vector((px, yy, tz + arch))))
        for i in range(1, n_side + 1):
            f = i / float(n_side)
            row.append(bm.verts.new(Vector((tx + (sx - tx) * f, yy, tz + (sz - tz) * f))))
        rings.append(row)

    n_cols = len(rings[0]) - 1
    for si in range(len(rings) - 1):
        rA, rB = rings[si], rings[si + 1]
        v0, v1 = si / float(len(rings) - 1), (si + 1) / float(len(rings) - 1)
        for ci in range(n_cols):
            f = bm.faces.new((rA[ci], rB[ci], rB[ci + 1], rA[ci + 1]))
            f.material_index = 0
            u0, u1 = ci / float(n_cols), (ci + 1) / float(n_cols)
            for lp, uv in zip(f.loops, [(u0, v0), (u0, v1), (u1, v1), (u1, v0)]):
                lp[uv_layer].uv = uv

    r_end = rings[-1]
    c_end = bm.verts.new(Vector((0.0, 0.810, -0.136)))
    for ci in range(n_cols):
        f = bm.faces.new((r_end[ci], c_end, r_end[ci + 1]))
        f.material_index = 0
        for lp in f.loops:
            lp[uv_layer].uv = (0.5, 0.98)

    _finish_bm(bm, obj, smooth=True)
    return obj


# ==============================================================================
# 8. NATIVE DIEGETIC HUD MESH (Ewing_Console_HUD -> Ewing_cockpit-HUD)
# ==============================================================================

def _build_hud_mesh(mats, hud_specs):
    obj = _new_mesh_obj("Ewing_Console_HUD", [mats["hud"]])
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    for key, spec in hud_specs.items():
        atlas_key = "E_SIDE_STRIPS" if key.startswith("E_SIDE_STRIPS") else key
        x0, y0, x1, y1 = HUD_RECTS[atlas_key]
        u0, u1 = x0 / 512.0, x1 / 512.0
        v_top = 1.0 - (y0 / 512.0)
        v_bot = 1.0 - (y1 / 512.0)

        ctr, r_v, u_v, n_v, w, h = spec[:6]
        is_disc = (len(spec) > 6 and bool(spec[6]))
        if is_disc:
            segs = 32
            rx, ry = w * 0.5, h * 0.5
            uc, vc = (u0 + u1) * 0.5, (v_bot + v_top) * 0.5
            ur, vr = (u1 - u0) * 0.5, (v_top - v_bot) * 0.5
            vc_v = bm.verts.new(ctr)
            ring = [bm.verts.new(ctr + r_v * (math.cos(2.0 * math.pi * i / segs) * rx) +
                                 u_v * (math.sin(2.0 * math.pi * i / segs) * ry))
                    for i in range(segs)]
            for i in range(segs):
                ni = (i + 1) % segs
                a0 = 2.0 * math.pi * i / segs
                a1 = 2.0 * math.pi * ni / segs
                f = bm.faces.new((vc_v, ring[i], ring[ni]))
                if f.normal.dot(n_v) < 0.0:
                    f.normal_flip()
                f.material_index = 0
                for lp, uv in zip(f.loops, [(uc, vc),
                                            (uc + math.cos(a0) * ur, vc + math.sin(a0) * vr),
                                            (uc + math.cos(a1) * ur, vc + math.sin(a1) * vr)]):
                    lp[uv_layer].uv = uv
        else:
            hw, hh = w * 0.5, h * 0.5
            v_bl = bm.verts.new(ctr - r_v * hw - u_v * hh)
            v_br = bm.verts.new(ctr + r_v * hw - u_v * hh)
            v_tr = bm.verts.new(ctr + r_v * hw + u_v * hh)
            v_tl = bm.verts.new(ctr - r_v * hw + u_v * hh)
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
# 9. STUDIO 6-PANEL CONTACT SHEET RENDERER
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

    w = bpy.data.worlds.new("EwingStudioWorld")
    scene.world = w
    w.use_nodes = True
    w_nt = w.node_tree
    w_nt.nodes.clear()
    w_out = w_nt.nodes.new("ShaderNodeOutputWorld")
    bg = w_nt.nodes.new("ShaderNodeBackground")
    tex_coord = w_nt.nodes.new("ShaderNodeTexCoord")
    sep_xyz = w_nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = w_nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.14, 0.20, 0.30, 1.0)
    ramp.color_ramp.elements[1].position = 0.55
    ramp.color_ramp.elements[1].color = (0.78, 0.88, 0.98, 1.0)
    e_top = ramp.color_ramp.elements.new(0.92)
    e_top.color = (0.28, 0.48, 0.78, 1.0)
    map_r = w_nt.nodes.new("ShaderNodeMapRange")
    map_r.inputs["From Min"].default_value = -0.3
    map_r.inputs["From Max"].default_value = 0.8
    bg.inputs["Strength"].default_value = 1.15
    w_nt.links.new(tex_coord.outputs["Generated"], sep_xyz.inputs["Vector"])
    w_nt.links.new(sep_xyz.outputs["Z"], map_r.inputs["Value"])
    w_nt.links.new(map_r.outputs["Result"], ramp.inputs["Fac"])
    w_nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    w_nt.links.new(bg.outputs["Background"], w_out.inputs["Surface"])

    def add_light(name, ltype, loc, rot_deg, energy, col, size=0.6):
        ld = bpy.data.lights.new(name=name, type=ltype)
        ld.energy = energy
        ld.color = col
        if ltype == "AREA":
            ld.size = size
        lo = bpy.data.objects.new(name, ld)
        lo.location = Vector(loc)
        lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lo)

    add_light("KeySun", "SUN", (2.0, 3.0, 2.5), (38.0, 18.0, -135.0), 4.2, (1.0, 0.96, 0.90))
    add_light("SpecRimStripL", "AREA", (-0.65, 0.45, 0.52), (54.0, 0.0, -68.0), 28.0, (0.95, 0.98, 1.0), 0.45)
    add_light("SpecRimStripR", "AREA", ( 0.65, 0.45, 0.52), (54.0, 0.0,  68.0), 26.0, (1.0, 0.95, 0.90), 0.45)
    add_light("GreenLampBounceL", "POINT", (-0.28, 0.42, 0.13), (0, 0, 0), 7.5, (0.72, 1.0, 0.36))
    add_light("GreenLampBounceR", "POINT", ( 0.28, 0.42, 0.13), (0, 0, 0), 7.5, (0.72, 1.0, 0.36))
    add_light("DashFill", "AREA", (0.0, 0.22, 0.14), (116.0, 0.0, 0.0), 14.0, (0.86, 0.93, 1.0), 0.55)
    add_light("RearFill", "AREA", (0.4, -0.3, 0.85), (30.0, 20.0, 0.0), 24.0, (0.94, 0.96, 1.0), 0.85)

    cam_d = bpy.data.cameras.new("StudioCam")
    cam_d.clip_start = 0.02
    cam_o = bpy.data.objects.new("StudioCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o

    glass_obj = bpy.data.objects.get("Ewing_Canopy_Glass")
    font_lbl = _load_pil_font(15)
    font_sm = _load_pil_font(11)

    views = [
        ("1. PILOT EYE POV (0,0,0) 66 FOV + COMBAT WINDOW", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), 66.0, True, True),
        ("2. CONSOLE CLOSE-UP (AHSOKA REF 3 ANGLE)", (-0.28, 0.18, -0.04), (0.04, 0.70, -0.23), 50.0, False, False),
        ("3. CENTER DASH: SQUARE MFD, WIRES & CORRUGATED HOSE", (0.0, 0.18, -0.13), (0.0, 0.70, -0.23), 48.0, False, False),
        ("4. RIGHT CHEEK THROTTLE, KNURLED DIAL & OPTIC SCOPE", (0.02, 0.18, -0.08), (0.23, 0.68, -0.22), 46.0, False, False),
        ("5. REAR TUB, BULKHEAD, SEAT & R7 ASTROMECH (REF 1)", (0.86, 0.46, 0.82), (-0.02, -0.56, 0.12), 50.0, False, False),
        ("6. A-PILLAR TRUSS WEBBING, LAMPS & DORSAL PROBE", (0.0, -0.04, -0.08), (0.0, 0.70, 0.24), 64.0, True, False),
    ]

    panel_w, panel_h = 800, 450
    imgs = []
    for idx, (title, loc, tgt, fov_v, show_glass, draw_ret) in enumerate(views):
        if glass_obj is not None:
            glass_obj.hide_render = not show_glass
        _point_camera(cam_o, loc, tgt, fov_v)
        tmp_p = os.path.join(TEX_DIR, f"ewing_panel_{idx + 1}.png")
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
# 10. MAIN BUILD, STRICT AUTOMATED AUDIT & PACKED GLB EXPORT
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
            if len(violations) >= 12:
                break
    return violations


def _proj_66_16x9(p):
    # Returns (u_ndc, v_ndc) in [-1, 1] for 66 deg vertical FOV, 16:9 aspect, eye at (0,0,0) looking +Y
    tan_v = math.tan(math.radians(33.0))
    tan_h = tan_v * (16.0 / 9.0)
    return (p.x / p.y) / tan_h, (p.z / p.y) / tan_v


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    print("[EWING v0.25.4 XHigh] Synthesizing 2K/1K PBR FreiTek textures & materials...")
    mats = _build_all_materials()

    print("[EWING v0.25.4 XHigh] Sculpting film-reference Ahsoka New Republic E-Wing cockpit...")
    frame_obj, lamp_centers = _build_structural_frame(mats)
    cons_obj, hud_specs = _build_main_console(mats)
    tub_obj = _build_cockpit_tub(mats)
    glass_obj = _build_canopy_glass(mats)
    hud_obj = _build_hud_mesh(mats, hud_specs)

    export_objs = [frame_obj, cons_obj, tub_obj, glass_obj, hud_obj]

    tot_tris = 0
    bb_min = Vector((1e9, 1e9, 1e9))
    bb_max = Vector((-1e9, -1e9, -1e9))
    for obj in export_objs:
        nlow = obj.name.lower()
        if obj.name != "Ewing_Canopy_Glass":
            assert not any(k in nlow for k in ("glass", "canopy", "window")), f"Forbidden glass name: {obj.name}"
        if obj.name != "Ewing_Console_HUD":
            assert "hud" not in nlow, f"Forbidden hud name: {obj.name}"
        for mat in obj.data.materials:
            mlow = mat.name.lower()
            if mat.name != "Ewing_Canopy_Glass":
                assert not any(k in mlow for k in ("glass", "canopy", "window")), f"Forbidden glass mat: {mat.name}"
            if mat.name != "Ewing_cockpit-HUD":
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

    opaque_objs = [o for o in export_objs if o.name != "Ewing_Canopy_Glass"]
    viols = _audit_clear_combat_window(opaque_objs)
    print(f"[AUDIT] Clear Combat Window (+-17H x [-7..+23V]) violations: {len(viols)}")
    for v_info in viols:
        print("  VIOLATION:", v_info)
    assert len(viols) == 0, f"Combat window obstructed! {viols[:4]}"

    # Audit Fix 1: Sidewall max Z along cockpit window bay (y > -0.35, |x| > 0.30) must be <= -0.23
    mw_tub = tub_obj.matrix_world
    sidewall_max_z = -999.0
    for v in tub_obj.data.vertices:
        p = mw_tub @ v.co
        if p.y > -0.35 and abs(p.x) > 0.30:
            sidewall_max_z = max(sidewall_max_z, p.z)
    print(f"[AUDIT] Fix 1 Sidewall max Z in window bay (y>-0.35, |x|>0.30): {sidewall_max_z:.4f} (limit <= -0.2300)")
    assert sidewall_max_z <= -0.230, f"Sidewall too high! {sidewall_max_z}"

    # Audit Fix 2: Both circular green flood lamps inside 66 deg 16:9 Pilot POV
    for li, lp in enumerate(lamp_centers):
        lu, lv = _proj_66_16x9(lp)
        print(f"[AUDIT] Fix 2 Green Lamp {li} NDC (66 deg 16:9): u={lu:+.3f}, v={lv:+.3f}")
        assert abs(lu) < 0.85 and abs(lv) < 0.85, f"Green lamp {li} too close to edge!"

    # Audit Fix 3: Front console screens 100% uncropped inside 66 deg 16:9 Pilot POV
    for skey in ("E_MAIN_SQUARE", "E_BLUE_SCHEM", "E_GYRO_ROUND", "E_TOP_GLARE", "E_TOP_BARS", "E_MID_COL"):
        ctr, r_v, u_v, _, sw, sh = hud_specs[skey][:6]
        min_v, max_v = 1e9, -1e9
        for sx in (-0.5, 0.5):
            for sz in (-0.5, 0.5):
                _, vv = _proj_66_16x9(ctr + r_v * (sx * sw) + u_v * (sz * sh))
                min_v = min(min_v, vv)
                max_v = max(max_v, vv)
        print(f"[AUDIT] Fix 3 HUD {skey:14s} v_ndc=[{min_v:+.3f}, {max_v:+.3f}]")
        assert min_v > -0.96, f"{skey} cropped at bottom! min_v={min_v}"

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

    _render_studio_contact_sheet()


if __name__ == "__main__":
    main()
