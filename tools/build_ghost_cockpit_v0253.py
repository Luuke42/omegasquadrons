# ==============================================================================
# Omega Squadrons v0.25.3 - Film-Reference AAA VCX-100 Ghost Cockpit
# Star Wars Rebels Corellian Engineering Corporation VCX-100 Light Freighter
#
# Built for Blender 5.3.1 -> Packed GLB for Godot 4 (cockpits/ghost.glb)
# Strictly 7-bit ASCII. Zero primitive placeholders.
# ==============================================================================

import os
import math
import tempfile
import bpy
import bmesh
from mathutils import Vector, Matrix
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

OUT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\fotg\cockpits\ghost.glb"
OUT_STUDIO = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\v0253_ghost_cockpit_studio.png"
)

TEX_DIR = os.path.join(tempfile.gettempdir(), "ghost_cockpit_v0253_tex")
os.makedirs(TEX_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(os.path.dirname(OUT_STUDIO), exist_ok=True)

# Exact 512x512 pixel rect dictionary for Ghost_cockpit-HUD
# Identical to _draw_ghost_native() in scripts/flight/cockpit_diegetic_hud.gd
HUD_RECTS = {
    "G_PILOT_MAIN":       (8,   8,   236, 176),
    "G_PILOT_RADAR":      (8,   184, 152, 328),
    "G_PILOT_SPEED_DIAL": (160, 184, 248, 272),
    "G_PILOT_AUX_DIALS":  (160, 280, 248, 412),
    "G_PILOT_KEYS":       (8,   420, 248, 504),
    "G_COPILOT_GRID":     (260, 8,   380, 176),
    "G_COPILOT_SCHEM":    (388, 8,   504, 176),
    "G_COPILOT_SHD_DIAL": (260, 184, 404, 328),
    "G_COPILOT_WPN_DIAL": (412, 184, 504, 276),
    "G_COPILOT_KEYS":     (260, 336, 504, 412),
    "G_SIDE_STATUS":      (260, 420, 504, 504),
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


def _gen_corellian_grey_2k():
    # 2048x2048 weathered Corellian steel-slate arch ribs, overhead ceiling & bulkheads
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=211)
    n2 = _fbm_noise(S, S, 5, seed=223)
    n3 = _fbm_noise(S, S, 4, seed=229)

    rng = np.random.default_rng(233)
    streak_raw = rng.normal(0.0, 1.0, (S, 96)).astype(np.float32)
    streak = np.asarray(
        Image.fromarray(np.clip(streak_raw * 38 + 128, 0, 255).astype(np.uint8)).resize((S, S), Image.BILINEAR),
        dtype=np.float32,
    ) / 255.0 - 0.5

    panel_im = Image.new("L", (S, S), 194)
    edge_im = Image.new("L", (S, S), 0)
    rivet_im = Image.new("L", (S, S), 128)
    pd = ImageDraw.Draw(panel_im)
    ed = ImageDraw.Draw(edge_im)
    rd = ImageDraw.Draw(rivet_im)

    step = 256
    for x in range(0, S, step):
        pd.line([(x, 0), (x, S)], fill=40, width=5)
        ed.line([(x + 5, 0), (x + 5, S)], fill=205, width=5)
        ed.line([(x - 5, 0), (x - 5, S)], fill=175, width=4)
    for y in range(0, S, step):
        pd.line([(0, y), (S, y)], fill=40, width=5)
        ed.line([(0, y + 5), (S, y + 5)], fill=195, width=5)
        ed.line([(0, y - 5), (S, y - 5)], fill=165, width=4)

    # Secondary recessed Corellian maintenance plates
    for gy in range(0, S, 512):
        for gx in range(0, S, 512):
            pd.rectangle([gx + 32, gy + 32, gx + 224, gy + 224], outline=62, width=3)
            ed.rectangle([gx + 36, gy + 36, gx + 220, gy + 220], outline=162, width=3)

    # Countersunk rivets & hex fastener bosses along seams
    for gy in range(0, S, step):
        for gx in range(0, S, step):
            for k in range(28, step - 16, 42):
                for (rx, ry) in [(gx + k, gy + 16), (gx + k, gy + step - 16),
                                 (gx + 16, gy + k), (gx + step - 16, gy + k)]:
                    if 0 <= rx < S and 0 <= ry < S:
                        rd.ellipse([rx - 5, ry - 5, rx + 5, ry + 5], fill=36)
                        rd.ellipse([rx - 3, ry - 3, rx + 3, ry + 3], fill=224)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(1.1)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.8)), dtype=np.float32) / 255.0
    rivet = np.asarray(rivet_im.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0

    chip = np.clip(edge * (0.30 + 1.40 * np.clip(n2 - 0.40, 0.0, 1.0)), 0.0, 1.0)
    grime = np.clip((n1 - 0.38) * 1.9, 0.0, 1.0)
    scuff = np.clip((n3 - 0.56) * 2.2, 0.0, 1.0)

    # Corellian VCX-100 warm slate-olive steel tone (faithful to Rebels cockpit ribs)
    base_r = 96.0 + (n1 - 0.5) * 20.0 + streak * 10.0 - grime * 24.0
    base_g = 101.0 + (n1 - 0.5) * 20.0 + streak * 10.0 - grime * 22.0
    base_b = 104.0 + (n1 - 0.5) * 18.0 + streak * 10.0 - grime * 20.0

    # Bare chipped aluminum highlights along panel edges
    r = base_r * (1.0 - chip * 0.55) + 162.0 * (chip * 0.55) + scuff * 14.0
    g = base_g * (1.0 - chip * 0.55) + 166.0 * (chip * 0.55) + scuff * 14.0
    b = base_b * (1.0 - chip * 0.55) + 170.0 * (chip * 0.55) + scuff * 14.0

    seam_ao = 0.35 + 0.65 * panel
    riv_ao = 0.80 + 0.25 * rivet
    albedo = np.stack([r * seam_ao * riv_ao, g * seam_ao * riv_ao, b * seam_ao * riv_ao], axis=-1)
    albedo_u8 = np.clip(albedo, 0, 255).astype(np.uint8)

    rough = np.clip(0.58 + grime * 0.22 - chip * 0.30 + (n2 - 0.5) * 0.14, 0.22, 0.88)
    metal = np.clip(0.32 + chip * 0.52 + (rivet > 0.65).astype(np.float32) * 0.36, 0.18, 0.92)
    ao = np.clip(seam_ao * riv_ao, 0.28, 1.0)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)

    height = panel * 0.55 + rivet * 0.25 + n2 * 0.12 + streak * 0.08
    normal_u8 = _height_to_normal(height, strength=3.0)

    return (
        _save_tex(albedo_u8, "ghost_corellian_grey_col.jpg", quality=90),
        _save_tex(orm, "ghost_corellian_grey_orm.jpg", quality=88),
        _save_tex(normal_u8, "ghost_corellian_grey_nrm.png", is_png=True),
    )


def _gen_console_slate_2k():
    # 2048x2048 dark Corellian blue-slate console chassis with micro-grain & worn ridges
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=311)
    n2 = _fbm_noise(S, S, 5, seed=317)
    n3 = _fbm_noise(S, S, 4, seed=331)

    panel_im = Image.new("L", (S, S), 198)
    edge_im = Image.new("L", (S, S), 0)
    pd = ImageDraw.Draw(panel_im)
    ed = ImageDraw.Draw(edge_im)
    step = 256
    for x in range(0, S, step):
        pd.line([(x, 0), (x, S)], fill=34, width=4)
        ed.line([(x + 4, 0), (x + 4, S)], fill=180, width=4)
    for y in range(0, S, step):
        pd.line([(0, y), (S, y)], fill=34, width=4)
        ed.line([(0, y + 4), (S, y + 4)], fill=180, width=4)

    panel = np.asarray(panel_im.filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32) / 255.0
    edge = np.asarray(edge_im.filter(ImageFilter.GaussianBlur(1.5)), dtype=np.float32) / 255.0
    wear = np.clip(edge * (0.25 + 1.15 * np.clip(n2 - 0.45, 0.0, 1.0)), 0.0, 1.0)
    grime = np.clip((n1 - 0.42) * 1.8, 0.0, 1.0)

    r = (48.0 + (n1 - 0.5) * 12.0 - grime * 10.0) * (1.0 - wear * 0.48) + 118.0 * (wear * 0.48)
    g = (54.0 + (n1 - 0.5) * 12.0 - grime * 10.0) * (1.0 - wear * 0.48) + 124.0 * (wear * 0.48)
    b = (62.0 + (n1 - 0.5) * 14.0 - grime * 10.0) * (1.0 - wear * 0.48) + 132.0 * (wear * 0.48)

    ao = 0.42 + 0.58 * panel
    albedo_u8 = np.clip(np.stack([r * ao, g * ao, b * ao], axis=-1), 0, 255).astype(np.uint8)
    rough = np.clip(0.50 + grime * 0.24 - wear * 0.26 + (n3 - 0.5) * 0.12, 0.24, 0.84)
    metal = np.clip(0.28 + wear * 0.50, 0.16, 0.85)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)
    height = panel * 0.62 + n2 * 0.24 + n3 * 0.14
    normal_u8 = _height_to_normal(height, strength=2.4)

    return (
        _save_tex(albedo_u8, "ghost_console_slate_col.jpg", quality=90),
        _save_tex(orm, "ghost_console_slate_orm.jpg", quality=88),
        _save_tex(normal_u8, "ghost_console_slate_nrm.png", is_png=True),
    )


def _gen_blast_door_2k():
    # 2048x2048 iconic Rebels VCX-100 rear sliding cockpit blast doors!
    # Matches Ref 6: steel-blue-grey double doors with bold yellow-gold geometric chevrons & recessed trapezoids
    S = 2048
    n1 = _fbm_noise(S, S, 5, seed=401)
    n2 = _fbm_noise(S, S, 4, seed=409)

    col_im = Image.new("RGB", (S, S), (74, 84, 92))
    h_im = Image.new("L", (S, S), 148)
    cd = ImageDraw.Draw(col_im)
    hd = ImageDraw.Draw(h_im)

    # Outer heavy metallic door leaf frames & center split seam
    cd.rectangle([0, 0, S - 1, S - 1], outline=(38, 44, 50), width=28)
    cd.line([(S // 2, 0), (S // 2, S)], fill=(22, 26, 30), width=18)
    hd.line([(S // 2, 0), (S // 2, S)], fill=28, width=22)

    # Recessed diagonal Corellian beveled pockets on left & right door leaves (Ref 6!)
    # Upper large trapezoid panel per door leaf
    for side in (-1, 1):
        cx = S // 2
        # Upper trapezoid inset
        p_up = [
            (cx + side * 60, 290),
            (cx + side * 780, 290),
            (cx + side * 780, 620),
            (cx + side * 60, 1080),
        ]
        cd.polygon(p_up, fill=(64, 72, 80), outline=(188, 152, 46))
        # Thick golden-ochre Corellian pinstripe border around upper trapezoid
        for w_off in range(-9, 10, 3):
            cd.line([p_up[0], p_up[1], p_up[2], p_up[3], p_up[0]], fill=(184, 146, 44), width=14)
        hd.polygon(p_up, fill=104, outline=48)

        # Lower triangular/chevron inset
        p_lo = [
            (cx + side * 60, 1180),
            (cx + side * 780, 740),
            (cx + side * 780, 1740),
            (cx + side * 60, 1740),
        ]
        cd.polygon(p_lo, fill=(62, 70, 78))
        cd.line([p_lo[0], p_lo[1], p_lo[2], p_lo[3], p_lo[0]], fill=(184, 146, 44), width=14)
        hd.polygon(p_lo, fill=104, outline=48)

        # Mid diagonal steel locking rib between upper & lower pockets
        cd.line([(cx + side * 36, 1130), (cx + side * 820, 680)], fill=(50, 56, 64), width=42)
        hd.line([(cx + side * 36, 1130), (cx + side * 820, 680)], fill=198, width=42)

        # Inner yellow chevron accent right beside center door seam
        p_mid = [
            (cx + side * 90, 1160),
            (cx + side * 320, 1160),
            (cx + side * 90, 1340),
        ]
        cd.line([p_mid[0], p_mid[1], p_mid[2], p_mid[0]], fill=(184, 146, 44), width=10)

        # Subtle rivets along vertical door edges
        for ry in range(120, S - 100, 110):
            for rx in (cx + side * 32, cx + side * 880):
                cd.ellipse([rx - 8, ry - 8, rx + 8, ry + 8], fill=(42, 48, 54))
                hd.ellipse([rx - 8, ry - 8, rx + 8, ry + 8], fill=210)

    col_arr = np.asarray(col_im, dtype=np.float32)
    grime = (n1 - 0.5) * 26.0 + (n2 - 0.5) * 14.0
    col_arr = np.clip(col_arr + grime[..., None], 0, 255).astype(np.uint8)

    h_arr = np.asarray(h_im.filter(ImageFilter.GaussianBlur(1.5)), dtype=np.float32) / 255.0
    h_arr = np.clip(h_arr * 0.85 + n2 * 0.15, 0.0, 1.0)
    normal_u8 = _height_to_normal(h_arr, strength=3.2)

    rough = np.clip(0.54 + (n1 - 0.5) * 0.18, 0.30, 0.82)
    metal = np.clip(0.36 + (n2 - 0.5) * 0.12, 0.20, 0.65)
    ao = np.clip(0.65 + 0.35 * h_arr, 0.35, 1.0)
    orm = np.stack([ao * 255.0, rough * 255.0, metal * 255.0], axis=-1).astype(np.uint8)

    return (
        _save_tex(col_arr, "ghost_blast_door_col.jpg", quality=90),
        _save_tex(orm, "ghost_blast_door_orm.jpg", quality=88),
        _save_tex(normal_u8, "ghost_blast_door_nrm.png", is_png=True),
    )


def _gen_detail_trim_1k():
    # 1024x1024 atlas:
    # u=0.00..0.33: weathered olive-tan Corellian seat canvas/armor
    # u=0.33..0.66: safety yellow-ochre grab-ladder & hazard trim
    # u=0.66..1.00: brushed steel / machined aluminum dial bezels & hydraulic rods
    S = 1024
    n1 = _fbm_noise(S, S, 4, seed=501)
    n2 = _fbm_noise(S, S, 4, seed=509)

    col = np.zeros((S, S, 3), dtype=np.float32)
    rough = np.full((S, S), 0.55, dtype=np.float32)
    metal = np.full((S, S), 0.25, dtype=np.float32)
    h = n1 * 0.22 + 0.5

    u1, u2 = S // 3, (2 * S) // 3
    # Zone 0: Olive-tan weathered Corellian seat fabric/bolster (Ref 1 & 4)
    col[:, :u1, 0] = 86.0 + (n1[:, :u1] - 0.5) * 24.0
    col[:, :u1, 1] = 88.0 + (n1[:, :u1] - 0.5) * 22.0
    col[:, :u1, 2] = 74.0 + (n1[:, :u1] - 0.5) * 18.0
    rough[:, :u1] = 0.78 + (n2[:, :u1] - 0.5) * 0.14
    metal[:, :u1] = 0.06

    # Zone 1: Safety yellow-ochre grab ladder & Ghost ochre exterior hull stripe (Ref 6!)
    col[:, u1:u2, 0] = 196.0 + (n1[:, u1:u2] - 0.5) * 28.0
    col[:, u1:u2, 1] = 148.0 + (n1[:, u1:u2] - 0.5) * 24.0
    col[:, u1:u2, 2] = 44.0 + (n1[:, u1:u2] - 0.5) * 16.0
    rough[:, u1:u2] = 0.46 + (n2[:, u1:u2] - 0.5) * 0.16
    metal[:, u1:u2] = 0.24

    # Zone 2: Machined brushed steel / dark titanium hardware, knobs & hydraulic rods
    col[:, u2:, 0] = 148.0 + (n2[:, u2:] - 0.5) * 26.0
    col[:, u2:, 1] = 152.0 + (n2[:, u2:] - 0.5) * 26.0
    col[:, u2:, 2] = 158.0 + (n2[:, u2:] - 0.5) * 26.0
    rough[:, u2:] = 0.28 + (n1[:, u2:] - 0.5) * 0.14
    metal[:, u2:] = 0.84

    col_u8 = np.clip(col, 0, 255).astype(np.uint8)
    orm = np.stack([np.full((S, S), 235, dtype=np.uint8),
                    np.clip(rough * 255.0, 0, 255).astype(np.uint8),
                    np.clip(metal * 255.0, 0, 255).astype(np.uint8)], axis=-1)
    nrm_u8 = _height_to_normal(h, strength=1.8)

    return (
        _save_tex(col_u8, "ghost_detail_trim_col.jpg", quality=90),
        _save_tex(orm, "ghost_detail_trim_orm.jpg", quality=88),
        _save_tex(nrm_u8, "ghost_detail_trim_nrm.png", is_png=True),
    )


def _gen_ghost_hud_preview_512():
    # Static 512x512 studio preview matching Godot _draw_ghost_native() live HUD atlas!
    S = 512
    im = Image.new("RGB", (S, S), (10, 14, 18))
    dr = ImageDraw.Draw(im)
    f_lg = _load_pil_font(15)
    f_sm = _load_pil_font(10)

    # Subtle scanlines
    for y in range(0, S, 3):
        dr.line([(0, y), (S, y)], fill=(6, 10, 13), width=1)

    amb = (232, 152, 46)
    amb_hi = (255, 212, 128)
    amb_dim = (118, 70, 20)
    em = (96, 198, 126)
    blu = (76, 148, 224)
    crm = (238, 232, 212)
    red = (224, 66, 44)
    bg_p = (14, 20, 24)

    def box(k, border=amb_dim, corner=amb):
        x0, y0, x1, y1 = HUD_RECTS[k]
        dr.rectangle([x0, y0, x1, y1], fill=bg_p, outline=border, width=2)
        for (cx, cy, sx, sy) in [(x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)]:
            dr.line([(cx, cy), (cx + sx * 10, cy)], fill=corner, width=2)
            dr.line([(cx, cy), (cx, cy + sy * 10)], fill=corner, width=2)
        return x0, y0, x1, y1

    # 1. G_PILOT_MAIN: Left Hera Flight Computer (Shield/Hull + VCX-100 Wireframe + Telemetry)
    x0, y0, x1, y1 = box("G_PILOT_MAIN", (44, 88, 66), em)
    cx, cy = (x0 + x1) // 2 - 42, (y0 + y1) // 2 - 4
    dr.ellipse([cx - 50, cy - 50, cx + 50, cy + 50], fill=(8, 18, 14), outline=em, width=4)
    # Diamond-wing VCX-100 silhouette
    dr.polygon([(cx, cy - 32), (cx + 28, cy + 2), (cx + 18, cy + 28), (cx - 18, cy + 28), (cx - 28, cy + 2)],
               outline=amb_hi, fill=(22, 48, 36))
    dr.text((x0 + 132, y0 + 22), "VCX-100", fill=amb_hi, font=f_lg)
    dr.text((x0 + 132, y0 + 48), "SHD 100%", fill=em, font=f_sm)
    dr.text((x0 + 132, y0 + 66), "HUL 100%", fill=crm, font=f_sm)
    for bi in range(8):
        dr.rectangle([x0 + 132 + bi * 11, y0 + 88, x0 + 140 + bi * 11, y0 + 104], fill=em if bi < 6 else amb_dim)
    dr.text((x0 + 132, y0 + 124), "LINK QUAD", fill=amb, font=f_sm)
    dr.text((x0 + 18, y1 - 22), "SPECTRE-2 | ATOLLON ORBIT", fill=crm, font=f_sm)

    # 2. G_PILOT_RADAR: Large Inner Round Gauge (Heading Radar Scope)
    x0, y0, x1, y1 = HUD_RECTS["G_PILOT_RADAR"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    r = (x1 - x0) // 2 - 4
    dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(22, 18, 12), outline=amb, width=3)
    dr.ellipse([cx - r * 0.65, cy - r * 0.65, cx + r * 0.65, cy + r * 0.65], outline=amb_dim, width=2)
    dr.ellipse([cx - r * 0.30, cy - r * 0.30, cx + r * 0.30, cy + r * 0.30], outline=amb_dim, width=1)
    dr.line([(cx - r, cy), (cx + r, cy)], fill=amb_dim, width=1)
    dr.line([(cx, cy - r), (cx, cy + r)], fill=amb_dim, width=1)
    dr.line([(cx, cy), (cx + 34, cy - 42)], fill=amb_hi, width=2)
    for (bx, by, c) in [(cx + 22, cy - 26, red), (cx - 28, cy - 14, red), (cx + 12, cy + 28, em)]:
        dr.ellipse([bx - 4, by - 4, bx + 4, by + 4], fill=c)

    # 3. G_PILOT_SPEED_DIAL: Lower Inner Round Speed Gauge
    x0, y0, x1, y1 = HUD_RECTS["G_PILOT_SPEED_DIAL"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    r = (x1 - x0) // 2 - 4
    dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(26, 22, 16), outline=crm, width=3)
    dr.arc([cx - r + 6, cy - r + 6, cx + r - 6, cy + r - 6], 130, 340, fill=amb, width=5)
    dr.text((cx - 16, cy - 6), "64%", fill=crm, font=f_lg)

    # 4. G_PILOT_KEYS: Illuminated Cream & Amber Mechanical Desk Buttons (Ref 2 & 4!)
    x0, y0, x1, y1 = box("G_PILOT_KEYS", (60, 66, 72), crm)
    for row in range(3):
        for col_i in range(9):
            kx = x0 + 10 + col_i * 25
            ky = y0 + 10 + row * 20
            kc = crm if (row + col_i) % 3 == 0 else (amb if (row * 3 + col_i) % 5 == 0 else (58, 66, 74))
            dr.rectangle([kx, ky, kx + 18, ky + 13], fill=kc, outline=(22, 26, 30), width=1)

    # 5. G_PILOT_AUX_DIALS: Portrait-aspect stacked twin round sub-dials + WPN heat bar (160..248, 280..412)
    x0, y0, x1, y1 = box("G_PILOT_AUX_DIALS", amb_dim, amb)
    dcx = (x0 + x1) // 2
    for dcy in (y0 + 30, y0 + 78):
        dr.ellipse([dcx - 20, dcy - 20, dcx + 20, dcy + 20], fill=(24, 20, 14), outline=crm, width=2)
        dr.arc([dcx - 15, dcy - 15, dcx + 15, dcy + 15], 135, 330, fill=amb, width=3)
    for bi in range(5):
        dr.rectangle([x0 + 10 + bi * 14, y1 - 24, x0 + 21 + bi * 14, y1 - 10], fill=em if bi < 3 else amb)

    # 6. G_COPILOT_GRID: Iconic Rebels Blue/Amber/White Block Matrix (Ref 2, 3, 4 RIGHT POD!)
    x0, y0, x1, y1 = box("G_COPILOT_GRID", amb_dim, amb)
    # Top classic 3x2 Rebels color block cluster (orange, white, blue!)
    colors_grid = [
        [(238, 124, 34), crm, (46, 98, 210)],
        [amb, (46, 98, 210), crm],
    ]
    for r_i in range(2):
        for c_i in range(3):
            gx = x0 + 12 + c_i * 32
            gy = y0 + 18 + r_i * 26
            dr.rectangle([gx, gy, gx + 28, gy + 22], fill=colors_grid[r_i][c_i], outline=(24, 16, 10), width=2)
    # Lower horizontal amber status bars
    for bi in range(5):
        by = y0 + 82 + bi * 16
        dr.rectangle([x0 + 12, by, x1 - 14, by + 10], fill=amb if bi != 2 else em)

    # 7. G_COPILOT_SCHEM: Iconic Glowing Amber-Orange VCX-100 Ghost Schematic (Ref 2, 3, 4 RIGHT POD!)
    x0, y0, x1, y1 = box("G_COPILOT_SCHEM", (150, 68, 20), (255, 142, 42))
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2 + 4
    dr.rectangle([x0 + 6, y0 + 6, x1 - 6, y1 - 6], fill=(38, 14, 6), outline=(218, 96, 26), width=2)
    # Amber wireframe VCX-100 diamond hull + crosshairs
    dr.line([(x0 + 12, cy), (x1 - 12, cy)], fill=(156, 62, 18), width=1)
    dr.line([(cx, y0 + 12), (cx, y1 - 12)], fill=(156, 62, 18), width=1)
    dr.polygon([(cx, cy - 52), (cx + 42, cy + 4), (cx + 26, cy + 46), (cx - 26, cy + 46), (cx - 42, cy + 4)],
               outline=(255, 162, 54), fill=(72, 26, 10))
    dr.ellipse([cx - 18, cy - 18, cx + 18, cy + 18], outline=(255, 198, 92), width=2)
    dr.text((x0 + 14, y0 + 12), "VCX-100", fill=amb_hi, font=f_sm)

    # 8. G_COPILOT_SHD_DIAL: Right Inner Upper Round Shield/Boost Gauge
    x0, y0, x1, y1 = HUD_RECTS["G_COPILOT_SHD_DIAL"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    r = (x1 - x0) // 2 - 4
    dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(24, 20, 14), outline=crm, width=3)
    dr.arc([cx - r + 8, cy - r + 8, cx + r - 8, cy + r - 8], 0, 359, fill=em, width=6)
    dr.text((cx - 22, cy - 8), "SHD", fill=crm, font=f_lg)

    # 9. G_COPILOT_WPN_DIAL: Right Inner Lower Round Weapon/Turret Gauge
    x0, y0, x1, y1 = HUD_RECTS["G_COPILOT_WPN_DIAL"]
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    r = (x1 - x0) // 2 - 4
    dr.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(24, 20, 14), outline=crm, width=3)
    dr.arc([cx - r + 6, cy - r + 6, cx + r - 6, cy + r - 6], 150, 340, fill=amb, width=5)
    dr.text((cx - 16, cy - 6), "TUR", fill=amb_hi, font=f_sm)

    # 10. G_COPILOT_KEYS: Right Desk Backlit Switches + 3 Ability Cooldown Tiles
    x0, y0, x1, y1 = box("G_COPILOT_KEYS", amb_dim, amb)
    for ti, lbl in enumerate(["TUR", "SHD", "BST"]):
        tx0 = x0 + 8 + ti * 78
        dr.rectangle([tx0, y0 + 8, tx0 + 70, y0 + 42], fill=(24, 34, 26), outline=em, width=2)
        dr.text((tx0 + 16, y0 + 18), lbl, fill=amb_hi, font=f_lg)
    for col_i in range(10):
        kx = x0 + 10 + col_i * 22
        kc = crm if col_i % 2 == 0 else amb
        dr.rectangle([kx, y0 + 50, kx + 16, y1 - 8], fill=kc)

    # 11. G_SIDE_STATUS: Side Bulkhead Corellian Diagnostic Panels (Ref 5 & 6)
    x0, y0, x1, y1 = box("G_SIDE_STATUS", amb_dim, blu)
    dr.rectangle([x0 + 10, y0 + 10, x0 + 114, y1 - 10], fill=(12, 22, 34), outline=blu, width=2)
    for gi in range(5):
        dr.line([(x0 + 16, y0 + 20 + gi * 12), (x0 + 108, y0 + 20 + gi * 12)], fill=blu, width=1)
    dr.rectangle([x0 + 124, y0 + 10, x1 - 10, y1 - 10], fill=(32, 16, 10), outline=amb, width=2)
    for ri in range(4):
        for ci in range(4):
            dr.rectangle([x0 + 132 + ci * 24, y0 + 18 + ri * 14, x0 + 148 + ci * 24, y0 + 28 + ri * 14],
                         fill=amb if (ri + ci) % 2 == 0 else crm)

    return _save_tex(np.asarray(im, dtype=np.uint8), "ghost_hud_preview_512.png", is_png=True)


# ==============================================================================
# 2. BLENDER PBR MATERIAL BUILDER
# ==============================================================================

def _make_pbr_mat(name, col_p, orm_p, nrm_p, normal_strength=0.85):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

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


def _make_solid_mat(name, base_col, rough=0.45, metal=0.25, emissive=None, em_str=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*base_col, 1.0)
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Metallic"].default_value = metal
    if emissive is not None and em_str > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emissive, 1.0)
        bsdf.inputs["Emission Strength"].default_value = em_str
    return mat


def _build_all_materials():
    grey_c, grey_orm, grey_n = _gen_corellian_grey_2k()
    con_c, con_orm, con_n = _gen_console_slate_2k()
    door_c, door_orm, door_n = _gen_blast_door_2k()
    trim_c, trim_orm, trim_n = _gen_detail_trim_1k()
    hud_p = _gen_ghost_hud_preview_512()

    mats = {
        "corellian_grey": _make_pbr_mat("Ghost_Corellian_Grey", grey_c, grey_orm, grey_n, 0.90),
        "console_slate":  _make_pbr_mat("Ghost_Console_Slate", con_c, con_orm, con_n, 0.85),
        "blast_door":     _make_pbr_mat("Ghost_Blast_Door", door_c, door_orm, door_n, 1.05),
        "detail_trim":    _make_pbr_mat("Ghost_Detail_Trim", trim_c, trim_orm, trim_n, 0.72),
        "rubber_vent":    _make_solid_mat("Ghost_Rubber_Vent", (0.045, 0.050, 0.056), rough=0.74, metal=0.14),
        "dark_leather":   _make_solid_mat("Ghost_Seat_Leather", (0.095, 0.090, 0.082), rough=0.72, metal=0.05),
        "amber_dome":     _make_solid_mat("Ghost_Amber_Glow", (0.95, 0.48, 0.14), rough=0.15, metal=0.10,
                                          emissive=(1.0, 0.45, 0.12), em_str=2.2),
        "cream_led":      _make_solid_mat("Ghost_Cream_LED", (0.94, 0.90, 0.78), rough=0.22, metal=0.05,
                                          emissive=(0.98, 0.92, 0.78), em_str=1.6),
    }

    # Native Backlit Display Material (exact naming required for Godot CockpitDiegeticHUD!)
    hud_mat = bpy.data.materials.new(name="Ghost_cockpit-HUD")
    hud_mat.use_nodes = True
    nt = hud_mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tex_h = nt.nodes.new("ShaderNodeTexImage")
    tex_h.image = bpy.data.images.load(hud_p, check_existing=True)
    tex_h.image.colorspace_settings.name = "sRGB"
    tex_h.image.pack()
    bsdf.inputs["Roughness"].default_value = 0.14
    bsdf.inputs["Metallic"].default_value = 0.08
    bsdf.inputs["Emission Strength"].default_value = 1.45
    nt.links.new(tex_h.outputs["Color"], bsdf.inputs["Base Color"])
    nt.links.new(tex_h.outputs["Color"], bsdf.inputs["Emission Color"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["hud"] = hud_mat

    # Native Glass Material (exact naming required for Godot cockpit_interior_glass.gdshader!)
    g_mat = bpy.data.materials.new(name="Ghost_Canopy_Glass")
    g_mat.use_nodes = True
    g_bsdf = g_mat.node_tree.nodes.get("Principled BSDF")
    g_bsdf.inputs["Base Color"].default_value = (0.64, 0.80, 0.92, 1.0)
    g_bsdf.inputs["Roughness"].default_value = 0.05
    g_bsdf.inputs["Metallic"].default_value = 0.05
    g_bsdf.inputs["Alpha"].default_value = 0.14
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


def _apply_box_uv(bm, scale=2.2, u_min=0.0, u_max=1.0, v_min=0.0, v_max=1.0, faces=None):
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
    if up.z < 0:
        up = -up
    return Vector(center), right, up, fwd


def _add_bevel_box_frame(bm, origin, right, up, fwd, local_center, size,
                         bevel_w=0.004, bevel_segs=2, mat_idx=0, uv_rect=None, uv_scale=2.2):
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


def _add_cylinder(bm, p0, p1, r0, r1=None, segs=24, cap=True, bevel_caps=0.002,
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
        bc = min(bevel_caps, r0 * 0.32, r1 * 0.32)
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


def _add_ring_bezel(bm, center, normal, r_in, r_out, depth, segs=32, mat_idx=0, uv_rect=None):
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
        _apply_box_uv(bm, scale=3.0, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=3.0, faces=faces)
    return faces


def _add_swept_chamfer_beam(bm, pts, w_radial, d_axial, mat_idx=0, cap_ends=True, uv_rect=None):
    # Sweeps an 8-sided chamfered rectangular structural beam smoothly along a 3D curve (pts)
    n_pts = len(pts)
    if n_pts < 2:
        return []
    hw, hd = w_radial * 0.5, d_axial * 0.5
    ch = min(hw, hd) * 0.28
    # 8-vertex chamfered cross section (x_local = radial/side, y_local = axial/depth)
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
    if uv_rect is not None:
        _apply_box_uv(bm, scale=2.2, u_min=uv_rect[0], u_max=uv_rect[1],
                      v_min=uv_rect[2], v_max=uv_rect[3], faces=faces)
    else:
        _apply_box_uv(bm, scale=2.2, faces=faces)
    return faces


def _add_octagonal_hood(bm, origin, right, up, fwd, w, h, depth, chamfer=0.055,
                        wall_t=0.016, mat_idx=0):
    # Builds the iconic Star Wars Rebels beveled octagonal co-pilot instrument pod shroud!
    hw, hh = w * 0.5, h * 0.5
    c = min(chamfer, hw * 0.45, hh * 0.45)
    # 8-vertex CCW contour in (right, up) plane
    outer = [
        (-hw, -hh), (hw, -hh),
        (hw, hh - c), (hw - c, hh),
        (-hw + c, hh), (-hw, hh - c),
    ]
    inner = [
        (-hw + wall_t, -hh + wall_t), (hw - wall_t, -hh + wall_t),
        (hw - wall_t, hh - c - wall_t * 0.4), (hw - c - wall_t * 0.4, hh - wall_t),
        (-hw + c + wall_t * 0.4, hh - wall_t), (-hw + wall_t, hh - c - wall_t * 0.4),
    ]
    # Backplate + front beveled lip ring + recessed interior cavity
    n_p = len(outer)
    v_back = [bm.verts.new(origin + right * px + up * pz + fwd * (depth * 0.5)) for px, pz in outer]
    v_fr_o = [bm.verts.new(origin + right * px + up * pz + fwd * (-depth * 0.5)) for px, pz in outer]
    v_fr_i = [bm.verts.new(origin + right * px + up * pz + fwd * (-depth * 0.5 + 0.004)) for px, pz in inner]
    v_in_b = [bm.verts.new(origin + right * px + up * pz + fwd * (depth * 0.14)) for px, pz in inner]

    faces = []
    # Back cap
    fb = bm.faces.new(v_back)
    fb.material_index = mat_idx
    faces.append(fb)
    # Inner screen backing plate
    fi_b = bm.faces.new(list(reversed(v_in_b)))
    fi_b.material_index = mat_idx
    faces.append(fi_b)
    for i in range(n_p):
        ni = (i + 1) % n_p
        # Outer shell side
        f1 = bm.faces.new((v_back[i], v_back[ni], v_fr_o[ni], v_fr_o[i]))
        # Front bezel lip
        f2 = bm.faces.new((v_fr_o[i], v_fr_o[ni], v_fr_i[ni], v_fr_i[i]))
        # Inner recess side wall
        f3 = bm.faces.new((v_fr_i[i], v_fr_i[ni], v_in_b[ni], v_in_b[i]))
        for f in (f1, f2, f3):
            f.material_index = mat_idx
            faces.append(f)
    _apply_box_uv(bm, scale=2.4, faces=faces)
    return faces


def _add_recessed_bezel(bm, origin, right, up, fwd, lc_x, lc_y, lc_z, w, h,
                        frame_t=0.012, depth=0.016, mat_idx=0, bolt_mat_idx=None):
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
                bc = origin + right * (lc_x + sx * (hw + frame_t * 0.5)) + fwd * (lc_y - depth * 0.5) + up * (lc_z + sz * (hh + frame_t * 0.5))
                _add_cylinder(bm, bc + fwd * 0.002, bc - fwd * 0.004, 0.0042, 0.0036,
                              segs=6, bevel_caps=0.0008, mat_idx=bolt_mat_idx, uv_rect=(0.68, 0.96, 0.0, 1.0))


# ==============================================================================
# 4. STRUCTURAL ARCH, OVERHEAD CEILING PANEL & PANORAMIC DOME FRAME
# ==============================================================================

def _build_canopy_structure(mats):
    # Mat indices: 0=corellian_grey, 1=console_slate, 2=rubber_vent, 3=detail_trim
    obj = _new_mesh_obj("Ghost_Structural_Frame", [
        mats["corellian_grey"], mats["console_slate"], mats["rubber_vent"], mats["detail_trim"]
    ])
    bm = bmesh.new()

    # Main panoramic dome center (clears full +-17H x [-7..+23V] rectangular box even at circular corners!)
    arch_y = 1.08
    arch_r = 0.635
    arch_cz = -0.030

    # 1. GRAND SEMICIRCULAR FORWARD ARCH HOOP (Signature Ghost Rebels silhouette!)
    # Apex at y=1.04, z=0.51 -> inner underside z=0.486 -> v_deg=+25.0 deg (safely above +23 deg window, visible in 66 FOV!)
    n_arch = 48
    arch_pts = []
    for i in range(n_arch + 1):
        ang = math.radians(-26.0 + (232.0 * i / float(n_arch)))
        arch_pts.append(Vector((math.cos(ang) * arch_r, arch_y, arch_cz + math.sin(ang) * arch_r)))
    _add_swept_chamfer_beam(bm, arch_pts, 0.048, 0.056, mat_idx=0)
    # Inner dark recessed structural gasket lip along the arch
    arch_in_pts = []
    for i in range(n_arch + 1):
        ang = math.radians(-26.0 + (232.0 * i / float(n_arch)))
        arch_in_pts.append(Vector((math.cos(ang) * (arch_r - 0.022), arch_y - 0.012, arch_cz + math.sin(ang) * (arch_r - 0.022))))
    _add_swept_chamfer_beam(bm, arch_in_pts, 0.016, 0.024, mat_idx=2)

    # 2. SECOND (REAR) CABIN RING ARCH framing the skylight windows & rear side glass!
    rear_y = 0.16
    rear_r = 0.72
    rear_cz = -0.02
    rear_pts = []
    for i in range(n_arch + 1):
        ang = math.radians(-30.0 + (240.0 * i / float(n_arch)))
        rear_pts.append(Vector((math.cos(ang) * rear_r, rear_y, rear_cz + math.sin(ang) * rear_r)))
    _add_swept_chamfer_beam(bm, rear_pts, 0.062, 0.072, mat_idx=0)

    # 3. THIRD (AFT) BULKHEAD ARCH behind crew seats
    aft_y = -0.58
    aft_r = 0.78
    aft_pts = []
    for i in range(36 + 1):
        ang = math.radians(-32.0 + (244.0 * i / 36.0))
        aft_pts.append(Vector((math.cos(ang) * aft_r, aft_y, rear_cz + math.sin(ang) * aft_r)))
    _add_swept_chamfer_beam(bm, aft_pts, 0.068, 0.074, mat_idx=0)

    # 4. WIDE CENTRAL OVERHEAD CEILING PANEL + TWIN PARALLEL HYDRAULIC CONDUIT RODS (Ref 2!)
    # Connects top of main forward arch (y=1.08, z=0.605) back to rear ring (y=0.16, z=0.70)
    ceil_o, ceil_r, ceil_u, ceil_f = _make_panel_frame((0.0, 0.62, 0.652), yaw_deg=0.0, pitch_deg=-6.0)
    _add_bevel_box_frame(bm, ceil_o, ceil_r, ceil_u, ceil_f, (0.0, 0.0, 0.018),
                         (0.34, 0.96, 0.056), bevel_w=0.008, bevel_segs=2, mat_idx=0)
    # Recessed riveted center access panel & subtle vent louvers on underside of ceiling beam
    _add_bevel_box_frame(bm, ceil_o, ceil_r, ceil_u, ceil_f, (0.0, 0.04, -0.014),
                         (0.22, 0.62, 0.014), bevel_w=0.004, bevel_segs=1, mat_idx=1)
    for li in range(6):
        _add_bevel_box_frame(bm, ceil_o, ceil_r, ceil_u, ceil_f, (0.0, -0.18 + li * 0.085, -0.022),
                             (0.16, 0.020, 0.008), bevel_w=0.002, bevel_segs=1, mat_idx=2)
    # Twin parallel metallic hydraulic conduit rods running along left & right edges of ceiling beam (Ref 2!)
    for sx in (-1.0, 1.0):
        p_fr = ceil_o + ceil_r * (sx * 0.145) + ceil_f * 0.42 + ceil_u * (-0.016)
        p_rr = ceil_o + ceil_r * (sx * 0.145) + ceil_f * (-0.42) + ceil_u * (-0.016)
        _add_cylinder(bm, p_fr, p_rr, 0.010, 0.010, segs=24, mat_idx=3, uv_rect=(0.68, 0.96, 0.0, 1.0))
        for frac in (0.14, 0.50, 0.86):
            cp = p_fr.lerp(p_rr, frac)
            _add_cylinder(bm, cp - ceil_f * 0.014, cp + ceil_f * 0.014, 0.0155, 0.0155,
                          segs=24, mat_idx=1)

    # 5. RADIAL MULLION STRUTS connecting forward arch to rear ring (clean Rebels Ref 1/2/4 layout!)
    # Upper-side skylight pillar at 44 deg + lower hull sill rail at -16 deg (leaving wide open panoramic side glass!)
    for side in (-1.0, 1.0):
        for ang_deg, bw, bd in [(44.0, 0.046, 0.052), (-16.0, 0.052, 0.060)]:
            ang = math.radians(ang_deg if side > 0 else (180.0 - ang_deg))
            p_f = Vector((math.cos(ang) * arch_r, arch_y, arch_cz + math.sin(ang) * arch_r))
            p_r = Vector((math.cos(ang) * rear_r, rear_y, rear_cz + math.sin(ang) * rear_r))
            p_mid = p_f.lerp(p_r, 0.5) + Vector((math.cos(ang) * 0.025, 0.0, math.sin(ang) * 0.025))
            s_pts = [p_f.lerp(p_mid, t * 2.0) if t < 0.5 else p_mid.lerp(p_r, (t - 0.5) * 2.0)
                     for t in [k / 10.0 for k in range(11)]]
            _add_swept_chamfer_beam(bm, s_pts, bw, bd, mat_idx=0)

        # Black louvered defogger/air-vent pods tucked right on the 44-deg upper-side A-pillar joints (Ref 4!)
        v_ang = math.radians(44.0 if side > 0 else 136.0)
        vp = Vector((math.cos(v_ang) * (arch_r - 0.02), arch_y - 0.10, arch_cz + math.sin(v_ang) * (arch_r - 0.02)))
        vo, vr, vu, vf = _make_panel_frame(vp, yaw_deg=side * -34.0, pitch_deg=-26.0)
        _add_bevel_box_frame(bm, vo, vr, vu, vf, (0.0, 0.0, 0.0), (0.098, 0.044, 0.048),
                             bevel_w=0.005, bevel_segs=1, mat_idx=1)
        for sl in range(4):
            _add_bevel_box_frame(bm, vo, vr, vu, vf, (0.0, -0.020, -0.012 + sl * 0.008),
                                 (0.076, 0.008, 0.0035), bevel_w=0.0008, bevel_segs=1, mat_idx=2)

    # 6. LOWER FORWARD CURVED PANORAMIC CHIN SILL (below center aisle window, framing nose turret!)
    chin_pts = []
    for i in range(28 + 1):
        ang = math.radians(-154.0 + 128.0 * (i / 28.0))
        chin_pts.append(Vector((math.cos(ang) * (arch_r * 0.96), arch_y + 0.08,
                                arch_cz + math.sin(ang) * (arch_r * 0.52) - 0.06)))
    _add_swept_chamfer_beam(bm, chin_pts, 0.044, 0.048, mat_idx=0)

    # Lower nose turret U-shaped suspension cradle hanging directly below center aisle (Ref 1 & 4!)
    cr_o, cr_r, cr_u, cr_f = _make_panel_frame((0.0, 1.12, -0.34), yaw_deg=0.0, pitch_deg=0.0)
    # Horizontal top cross-beam & two vertical turret yoke arms + center gun optics pod
    _add_bevel_box_frame(bm, cr_o, cr_r, cr_u, cr_f, (0.0, 0.0, 0.055), (0.19, 0.065, 0.028), 0.004, 1, 1)
    for sx in (-1.0, 1.0):
        _add_bevel_box_frame(bm, cr_o, cr_r, cr_u, cr_f, (sx * 0.082, 0.01, -0.015), (0.024, 0.055, 0.13), 0.004, 1, 1)
    _add_bevel_box_frame(bm, cr_o, cr_r, cr_u, cr_f, (0.0, 0.01, -0.072), (0.18, 0.045, 0.018), 0.003, 1, 1)
    _add_cylinder(bm, cr_o + Vector((0.0, -0.01, 0.04)), cr_o + Vector((0.0, -0.01, -0.045)),
                  0.032, 0.024, segs=24, mat_idx=0)
    # Subtle nose turret twin laser barrel tips extending forward under the chin glass
    for sx in (-1.0, 1.0):
        _add_cylinder(bm, cr_o + Vector((sx * 0.052, 0.04, -0.025)),
                      cr_o + Vector((sx * 0.052, 0.34, -0.032)), 0.012, 0.0085, segs=24, mat_idx=3,
                      uv_rect=(0.68, 0.96, 0.0, 1.0))

    # Structural gusset brackets & hydraulic lock clamps along the grand forward arch
    for g_deg in (15.0, 42.0, 72.0, 108.0, 138.0, 165.0):
        ga = math.radians(g_deg)
        gp = Vector((math.cos(ga) * arch_r, arch_y, arch_cz + math.sin(ga) * arch_r))
        g_rad = Vector((math.cos(ga), 0.0, math.sin(ga)))
        g_tan = Vector((-math.sin(ga), 0.0, math.cos(ga)))
        g_fwd = Vector((0.0, 1.0, 0.0))
        _add_bevel_box_frame(bm, gp, g_tan, g_rad, g_fwd, (0.0, -0.008, -0.004),
                             (0.036, 0.064, 0.062), bevel_w=0.004, bevel_segs=1, mat_idx=1)
        for bs in (-1.0, 1.0):
            bp = gp - g_rad * 0.026 + g_fwd * (bs * 0.018)
            _add_cylinder(bm, bp + g_rad * 0.004, bp - g_rad * 0.008, 0.0045, 0.0040,
                          segs=6, bevel_caps=0.001, mat_idx=3, uv_rect=(0.68, 0.96, 0.0, 1.0))

    _finish_bm(bm, obj, smooth=True)
    return obj


# ==============================================================================
# 5. TWIN FORWARD CORELLIAN CONSOLES (PILOT LEFT & CO-PILOT RIGHT + ROUND GAUGES)
# ==============================================================================

def _build_forward_consoles(mats):
    # Mat indices: 0=console_slate, 1=corellian_grey, 2=rubber_vent, 3=detail_trim, 4=amber_dome, 5=cream_led
    obj = _new_mesh_obj("Ghost_Forward_Consoles", [
        mats["console_slate"], mats["corellian_grey"], mats["rubber_vent"],
        mats["detail_trim"], mats["amber_dome"], mats["cream_led"],
    ])
    bm = bmesh.new()
    hud_specs = {}

    # ------------------------------------------------------------------
    # A. LEFT PILOT STATION (HERA'S CORELLIAN FLIGHT COMPUTER)
    # ------------------------------------------------------------------
    # 1. Left Main Upper Boxy Flight Computer Pod (Ref 2 & 4 left)
    pl_o, pl_r, pl_u, pl_f = _make_panel_frame((-0.375, 0.72, -0.198), yaw_deg=14.0, pitch_deg=14.0)
    _add_bevel_box_frame(bm, pl_o, pl_r, pl_u, pl_f, (0.0, 0.045, 0.0), (0.295, 0.140, 0.175),
                         bevel_w=0.008, bevel_segs=2, mat_idx=0)
    # Top glare brow & vertical heat-sink / toggle-switch crest along top ridge (Ref 4 left!)
    _add_bevel_box_frame(bm, pl_o, pl_r, pl_u, pl_f, (0.0, 0.025, 0.094), (0.285, 0.125, 0.018),
                         bevel_w=0.004, bevel_segs=1, mat_idx=1)
    for ti in range(6):
        tx = -0.095 + ti * 0.036
        _add_cylinder(bm, pl_o + pl_r * tx + pl_f * 0.03 + pl_u * 0.102,
                      pl_o + pl_r * tx + pl_f * 0.03 + pl_u * 0.122,
                      0.0055, 0.0042, segs=16, mat_idx=3, uv_rect=(0.68, 0.96, 0.0, 1.0))

    # Recessed primary tactical monitor aperture (G_PILOT_MAIN) on right half of Hera's upper pod
    _add_recessed_bezel(bm, pl_o, pl_r, pl_u, pl_f, 0.042, -0.024, 0.006, 0.158, 0.122,
                        frame_t=0.011, depth=0.016, mat_idx=1, bolt_mat_idx=3)
    hud_specs["G_PILOT_MAIN"] = (pl_o + pl_r * 0.042 + pl_f * (-0.026) + pl_u * 0.006,
                                 pl_r, pl_u, -pl_f, 0.154, 0.118)

    # Left auxiliary sub-panel (G_PILOT_AUX_DIALS) with twin physical circular bezels & heat strip
    _add_recessed_bezel(bm, pl_o, pl_r, pl_u, pl_f, -0.088, -0.024, 0.006, 0.088, 0.122,
                        frame_t=0.009, depth=0.015, mat_idx=1)
    hud_specs["G_PILOT_AUX_DIALS"] = (pl_o + pl_r * (-0.088) + pl_f * (-0.026) + pl_u * 0.006,
                                      pl_r, pl_u, -pl_f, 0.084, 0.118)

    # 2. Left Inner Sloped Shoulder Housing + TWIN ICONIC ROUND DIAL BEZELS (Ref 1, 2, 3, 4!)
    ls_o, ls_r, ls_u, ls_f = _make_panel_frame((-0.174, 0.695, -0.208), yaw_deg=18.0, pitch_deg=18.0)
    _add_bevel_box_frame(bm, ls_o, ls_r, ls_u, ls_f, (0.0, 0.045, -0.012), (0.122, 0.135, 0.165),
                         bevel_w=0.012, bevel_segs=2, mat_idx=0)
    # Upper large round bezel gauge (G_PILOT_RADAR)
    lr1_c = ls_o + ls_r * 0.004 + ls_f * (-0.022) + ls_u * 0.036
    _add_ring_bezel(bm, lr1_c, -ls_f, 0.033, 0.044, 0.026, segs=32, mat_idx=1)
    _add_ring_bezel(bm, lr1_c - ls_f * 0.010, -ls_f, 0.031, 0.036, 0.008, segs=32, mat_idx=3,
                    uv_rect=(0.68, 0.96, 0.0, 1.0))
    hud_specs["G_PILOT_RADAR"] = (lr1_c - ls_f * 0.004, ls_r, ls_u, -ls_f, 0.062, 0.062, True)

    # Lower medium round bezel gauge (G_PILOT_SPEED_DIAL)
    lr2_c = ls_o + ls_r * 0.006 + ls_f * (-0.022) + ls_u * (-0.040)
    _add_ring_bezel(bm, lr2_c, -ls_f, 0.021, 0.030, 0.022, segs=28, mat_idx=1)
    _add_ring_bezel(bm, lr2_c - ls_f * 0.008, -ls_f, 0.0195, 0.023, 0.007, segs=28, mat_idx=3,
                    uv_rect=(0.68, 0.96, 0.0, 1.0))
    hud_specs["G_PILOT_SPEED_DIAL"] = (lr2_c - ls_f * 0.003, ls_r, ls_u, -ls_f, 0.039, 0.039, True)

    # 3. Left Lower Sloped Keyboard Desk & Pedestal Leg (Ref 2 & 4!)
    ld_o, ld_r, ld_u, ld_f = _make_panel_frame((-0.31, 0.57, -0.30), yaw_deg=12.0, pitch_deg=58.0)
    _add_bevel_box_frame(bm, ld_o, ld_r, ld_u, ld_f, (0.0, 0.032, 0.0), (0.415, 0.075, 0.175),
                         bevel_w=0.009, bevel_segs=2, mat_idx=0)
    # Recessed illuminated desk keyboard plate (G_PILOT_KEYS)
    _add_recessed_bezel(bm, ld_o, ld_r, ld_u, ld_f, 0.015, -0.006, 0.005, 0.255, 0.088,
                        frame_t=0.008, depth=0.012, mat_idx=1)
    hud_specs["G_PILOT_KEYS"] = (ld_o + ld_r * 0.015 + ld_f * (-0.008) + ld_u * 0.005,
                                 ld_r, ld_u, -ld_f, 0.250, 0.084)
    # Physical raised Corellian cream & dark mechanical switches on left desk wing
    for ki in range(4):
        _add_bevel_box_frame(bm, ld_o, ld_r, ld_u, ld_f, (-0.155 + ki * 0.024, -0.010, 0.012),
                             (0.016, 0.014, 0.018), 0.002, 1, 5 if ki % 2 == 0 else 2)
    # Structural floor pedestal & cross-brace under left console (Ref 4!)
    _add_bevel_box_frame(bm, Vector((-0.34, 0.62, -0.54)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (0.065, 0.16, 0.44), 0.006, 1, 1)
    _add_bevel_box_frame(bm, Vector((-0.24, 0.62, -0.62)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (0.24, 0.045, 0.036), 0.004, 1, 1)

    # ------------------------------------------------------------------
    # B. RIGHT CO-PILOT STATION (ICONIC REBELS OCTAGONAL ORANGE POD!)
    # ------------------------------------------------------------------
    # 1. Right Inner Sloped Shoulder Housing + TWIN ICONIC ROUND DIAL BEZELS (Ref 1, 2, 3, 4!)
    rs_o, rs_r, rs_u, rs_f = _make_panel_frame((0.174, 0.695, -0.208), yaw_deg=-18.0, pitch_deg=18.0)
    _add_bevel_box_frame(bm, rs_o, rs_r, rs_u, rs_f, (0.0, 0.045, -0.012), (0.122, 0.135, 0.165),
                         bevel_w=0.012, bevel_segs=2, mat_idx=0)
    # Upper large round bezel gauge (G_COPILOT_SHD_DIAL)
    rr1_c = rs_o + rs_r * (-0.004) + rs_f * (-0.022) + rs_u * 0.036
    _add_ring_bezel(bm, rr1_c, -rs_f, 0.033, 0.044, 0.026, segs=32, mat_idx=1)
    _add_ring_bezel(bm, rr1_c - rs_f * 0.010, -rs_f, 0.031, 0.036, 0.008, segs=32, mat_idx=3,
                    uv_rect=(0.68, 0.96, 0.0, 1.0))
    hud_specs["G_COPILOT_SHD_DIAL"] = (rr1_c - rs_f * 0.004, rs_r, rs_u, -rs_f, 0.062, 0.062, True)

    # Lower medium round bezel gauge (G_COPILOT_WPN_DIAL)
    rr2_c = rs_o + rs_r * (-0.006) + rs_f * (-0.022) + rs_u * (-0.040)
    _add_ring_bezel(bm, rr2_c, -rs_f, 0.021, 0.030, 0.022, segs=28, mat_idx=1)
    _add_ring_bezel(bm, rr2_c - rs_f * 0.008, -rs_f, 0.0195, 0.023, 0.007, segs=28, mat_idx=3,
                    uv_rect=(0.68, 0.96, 0.0, 1.0))
    hud_specs["G_COPILOT_WPN_DIAL"] = (rr2_c - rs_f * 0.003, rs_r, rs_u, -rs_f, 0.039, 0.039, True)

    # 2. Iconic Beveled Octagonal Co-Pilot Upper Shroud (Ref 2, 3, 4 right!)
    pr_o, pr_r, pr_u, pr_f = _make_panel_frame((0.365, 0.72, -0.195), yaw_deg=-15.0, pitch_deg=14.0)
    _add_octagonal_hood(bm, pr_o + pr_f * 0.038, pr_r, pr_u, pr_f, w=0.285, h=0.195,
                        depth=0.132, chamfer=0.052, wall_t=0.016, mat_idx=0)
    # Center vertical divider rib separating the blue/amber grid (left) and orange VCX-100 schematic (right)
    _add_bevel_box_frame(bm, pr_o, pr_r, pr_u, pr_f, (0.0, -0.012, 0.002), (0.014, 0.024, 0.162),
                         bevel_w=0.003, bevel_segs=1, mat_idx=1)
    # Left display bay: G_COPILOT_GRID (iconic Rebels orange/white/blue matrix)
    hud_specs["G_COPILOT_GRID"] = (pr_o + pr_r * (-0.064) + pr_f * (-0.018) + pr_u * 0.004,
                                   pr_r, pr_u, -pr_f, 0.104, 0.146)
    # Right display bay: G_COPILOT_SCHEM (iconic glowing amber-orange Ghost schematic!)
    hud_specs["G_COPILOT_SCHEM"] = (pr_o + pr_r * 0.064 + pr_f * (-0.018) + pr_u * 0.004,
                                    pr_r, pr_u, -pr_f, 0.104, 0.146)
    # Glowing circular amber Corellian control trackball dome below center divider (Ref 4!)
    tb_c = pr_o + pr_r * (-0.002) + pr_f * (-0.026) + pr_u * (-0.066)
    _add_ring_bezel(bm, tb_c, -pr_f, 0.016, 0.022, 0.014, segs=24, mat_idx=1)
    _add_cylinder(bm, tb_c + pr_f * 0.004, tb_c - pr_f * 0.008, 0.015, 0.011, segs=24, mat_idx=4)

    # 3. Right Lower Sloped Keyboard Desk & Pedestal Leg
    rd_o, rd_r, rd_u, rd_f = _make_panel_frame((0.31, 0.57, -0.30), yaw_deg=-12.0, pitch_deg=58.0)
    _add_bevel_box_frame(bm, rd_o, rd_r, rd_u, rd_f, (0.0, 0.032, 0.0), (0.415, 0.075, 0.175),
                         bevel_w=0.009, bevel_segs=2, mat_idx=0)
    _add_recessed_bezel(bm, rd_o, rd_r, rd_u, rd_f, -0.015, -0.006, 0.005, 0.255, 0.088,
                        frame_t=0.008, depth=0.012, mat_idx=1)
    hud_specs["G_COPILOT_KEYS"] = (rd_o + rd_r * (-0.015) + rd_f * (-0.008) + rd_u * 0.005,
                                   rd_r, rd_u, -rd_f, 0.250, 0.084)
    for ki in range(4):
        _add_bevel_box_frame(bm, rd_o, rd_r, rd_u, rd_f, (0.125 + ki * 0.024, -0.010, 0.012),
                             (0.016, 0.014, 0.018), 0.002, 1, 5 if ki % 2 == 0 else 2)
    _add_bevel_box_frame(bm, Vector((0.34, 0.62, -0.54)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (0.065, 0.16, 0.44), 0.006, 1, 1)
    _add_bevel_box_frame(bm, Vector((0.24, 0.62, -0.62)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                         (0.0, 0.0, 0.0), (0.24, 0.045, 0.036), 0.004, 1, 1)

    # ------------------------------------------------------------------
    # C. DUAL CORELLIAN FLIGHT CONTROL YOKES (Ref 6 Foreground!)
    # ------------------------------------------------------------------
    for side_x in (-0.31, 0.31):
        # Twin angled control column & ergonomic dual U-yoke grips
        col_bot = Vector((side_x, 0.49, -0.45))
        col_top = Vector((side_x, 0.44, -0.31))
        _add_cylinder(bm, col_bot, col_top, 0.018, 0.015, segs=24, mat_idx=3, uv_rect=(0.68, 0.96, 0.0, 1.0))
        _add_cylinder(bm, col_top + Vector((-0.078, 0.0, 0.0)), col_top + Vector((0.078, 0.0, 0.0)),
                      0.013, 0.013, segs=24, mat_idx=2)
        for gx in (-1.0, 1.0):
            gp0 = col_top + Vector((gx * 0.076, 0.0, -0.006))
            gp1 = col_top + Vector((gx * 0.088, -0.018, 0.068))
            _add_cylinder(bm, gp0, gp1, 0.014, 0.012, segs=24, mat_idx=2)
            # Red thumb fire-trigger button on top of each grip
            _add_cylinder(bm, gp1, gp1 + Vector((0.0, -0.006, 0.012)), 0.006, 0.005, segs=16, mat_idx=4)

    _finish_bm(bm, obj, smooth=True)
    return obj, hud_specs


# ==============================================================================
# 6. FULL ENCLOSED CABIN, SIDE CONSOLES, CREW SEATS, LADDER & REAR BLAST DOORS
# ==============================================================================

def _build_cabin_interior(mats):
    # Mat indices: 0=corellian_grey, 1=console_slate, 2=blast_door, 3=detail_trim, 4=dark_leather, 5=rubber_vent
    obj = _new_mesh_obj("Ghost_Cabin_Interior", [
        mats["corellian_grey"], mats["console_slate"], mats["blast_door"],
        mats["detail_trim"], mats["dark_leather"], mats["rubber_vent"],
    ])
    bm = bmesh.new()
    side_hud = {}

    # 1. FLOOR DECKING & RECESSED CENTER WALKWAY GRATING (Ref 1 & 6!)
    fl_o, fl_r, fl_u, fl_f = _make_panel_frame((0.0, -0.05, -0.78), 0.0, 0.0)
    _add_bevel_box_frame(bm, fl_o, fl_r, fl_u, fl_f, (0.0, 0.0, -0.03), (1.62, 1.92, 0.06), 0.008, 1, 0)
    # Recessed metallic aisle runner plates down center walkway
    for gi in range(6):
        _add_bevel_box_frame(bm, fl_o, fl_r, fl_u, fl_f, (0.0, -0.72 + gi * 0.24, 0.004),
                             (0.32, 0.20, 0.008), 0.002, 1, 1)

    # 2. CURVED CABIN SHELL WALLS (behind rear arch y=0.16..y=-0.96, 100% enclosed!)
    n_arc = 28
    y_stations = [0.18, -0.22, -0.60, -0.96]
    r_stations = [0.74, 0.78, 0.80, 0.78]
    shell_rings = []
    for y_s, r_s in zip(y_stations, r_stations):
        rv = []
        for i in range(n_arc + 1):
            ang = math.radians(-42.0 + 264.0 * (i / float(n_arc)))
            rv.append(bm.verts.new(Vector((math.cos(ang) * r_s, y_s, -0.02 + math.sin(ang) * r_s))))
        shell_rings.append(rv)
    sh_faces = []
    for si in range(len(shell_rings) - 1):
        rA, rB = shell_rings[si], shell_rings[si + 1]
        for i in range(n_arc):
            f = bm.faces.new((rA[i], rB[i], rB[i + 1], rA[i + 1]))
            f.material_index = 0
            sh_faces.append(f)
    _apply_box_uv(bm, scale=1.4, faces=sh_faces)

    # Lower forward cabin side skirts closing under forward consoles
    for side in (-1.0, 1.0):
        sk_o, sk_r, sk_u, sk_f = _make_panel_frame((side * 0.64, 0.56, -0.46), yaw_deg=side * 16.0, pitch_deg=0.0)
        _add_bevel_box_frame(bm, sk_o, sk_r, sk_u, sk_f, (0.0, 0.0, 0.0), (0.08, 0.88, 0.64), 0.008, 1, 0)

    # 3. ICONIC REAR BULKHEAD & TWIN YELLOW-TRIMMED SLIDING BLAST DOORS (Ref 6!)
    bk_o, bk_r, bk_u, bk_f = _make_panel_frame((0.0, -0.94, -0.04), 0.0, 0.0)
    # Full rear bulkhead wall seal behind door
    _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (0.0, -0.05, 0.0), (1.58, 0.08, 1.56), 0.006, 1, 0)
    # Center twin sliding blast door quad with exact 0..1 UVs mapped to Ghost_Blast_Door 2K texture!
    dw, dh = 0.68, 1.18
    dv0 = bm.verts.new(Vector((-dw * 0.5, -0.90, -0.74)))
    dv1 = bm.verts.new(Vector(( dw * 0.5, -0.90, -0.74)))
    dv2 = bm.verts.new(Vector(( dw * 0.5, -0.90, -0.74 + dh)))
    dv3 = bm.verts.new(Vector((-dw * 0.5, -0.90, -0.74 + dh)))
    df = bm.faces.new((dv0, dv1, dv2, dv3))
    df.material_index = 2
    uv_l = bm.loops.layers.uv.verify()
    for lp, uv in zip(df.loops, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
        lp[uv_l].uv = uv
    # Heavy chamfered Corellian door surround frame
    _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (-dw * 0.5 - 0.045, 0.03, -0.10), (0.085, 0.09, 1.24), 0.008, 1, 1)
    _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, ( dw * 0.5 + 0.045, 0.03, -0.10), (0.085, 0.09, 1.24), 0.008, 1, 1)
    _add_bevel_box_frame(bm, bk_o, bk_r, bk_u, bk_f, (0.0, 0.03, 0.52), (0.86, 0.10, 0.09), 0.008, 1, 1)

    # 4. SAFETY-YELLOW REAR-PORT GRAB LADDER (Exact Rebels Ref 6 left!)
    lad_x = -0.62
    for ly in (-0.82, -0.64):
        _add_cylinder(bm, Vector((lad_x, ly, -0.72)), Vector((lad_x, ly, 0.24)),
                      0.012, 0.012, segs=24, mat_idx=3, uv_rect=(0.35, 0.64, 0.0, 1.0))
    for rz in (-0.56, -0.36, -0.16, 0.04, 0.20):
        _add_cylinder(bm, Vector((lad_x, -0.82, rz)), Vector((lad_x, -0.64, rz)),
                      0.011, 0.011, segs=24, mat_idx=3, uv_rect=(0.35, 0.64, 0.0, 1.0))

    # 5. PORT & STARBOARD SIDE AVIONICS RACKS + LIVE SIDE HUD DISPLAYS (Ref 5 & 6!)
    for side in (-1.0, 1.0):
        sc_o, sc_r, sc_u, sc_f = _make_panel_frame((side * 0.64, -0.18, -0.22),
                                                   yaw_deg=side * -82.0, pitch_deg=12.0)
        _add_bevel_box_frame(bm, sc_o, sc_r, sc_u, sc_f, (0.0, 0.04, 0.0), (0.52, 0.12, 0.34),
                             bevel_w=0.008, bevel_segs=2, mat_idx=1)
        _add_recessed_bezel(bm, sc_o, sc_r, sc_u, sc_f, 0.0, -0.022, 0.03, 0.26, 0.14,
                            frame_t=0.010, depth=0.014, mat_idx=0)
        # Note: side HUD quad faces slightly toward pilot (-Y component guaranteed via yaw_deg +-76 deg!)
        # Keep yaw slightly forward-facing (-74 deg / +74 deg) so normal.y < 0 passes HUD facing audit!
        h_o, h_r, h_u, h_f = _make_panel_frame((side * 0.61, 0.05, -0.19),
                                               yaw_deg=side * -68.0, pitch_deg=12.0)
        side_hud[f"G_SIDE_STATUS_{'L' if side < 0 else 'R'}"] = (
            h_o + h_f * (-0.012), h_r, h_u, -h_f, 0.22, 0.11
        )

    # 6. TWIN SCULPTED CORELLIAN PILOT & CO-PILOT CHAIRS (Ref 1 & 4 — tapered olive-tan shell + dark X-pad!)
    for side_x in (-0.34, 0.34):
        ch_o, ch_r, ch_u, ch_f = _make_panel_frame((side_x, -0.24, -0.52), yaw_deg=0.0, pitch_deg=-10.0)
        # Hydraulic swivel pedestal base
        _add_cylinder(bm, Vector((side_x, -0.20, -0.78)), Vector((side_x, -0.20, -0.56)),
                      0.055, 0.042, segs=24, mat_idx=1)
        # Contoured seat cushion pan
        _add_bevel_box_frame(bm, Vector((side_x, -0.12, -0.52)), Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                             (0.0, 0.0, 0.0), (0.34, 0.36, 0.075), 0.016, 2, 4)
        # Armored olive-tan Corellian seatback shell + dark recessed cushion
        _add_bevel_box_frame(bm, ch_o, ch_r, ch_u, ch_f, (0.0, -0.05, 0.26), (0.34, 0.068, 0.48),
                             0.014, 2, 3, uv_rect=(0.02, 0.30, 0.0, 1.0))
        _add_bevel_box_frame(bm, ch_o, ch_r, ch_u, ch_f, (0.0, -0.01, 0.26), (0.26, 0.042, 0.40),
                             0.012, 2, 4)
        # Tapered headrest crown
        _add_bevel_box_frame(bm, ch_o, ch_r, ch_u, ch_f, (0.0, -0.04, 0.54), (0.20, 0.060, 0.11),
                             0.014, 2, 3, uv_rect=(0.02, 0.30, 0.0, 1.0))
        # Armrest bolsters
        for ax in (-1.0, 1.0):
            _add_bevel_box_frame(bm, Vector((side_x + ax * 0.18, -0.10, -0.36)),
                                 Vector((1, 0, 0)), Vector((0, 0, 1)), Vector((0, 1, 0)),
                                 (0.0, 0.0, 0.0), (0.046, 0.28, 0.046), 0.010, 2, 4)

    _finish_bm(bm, obj, smooth=True)
    return obj, side_hud


# ==============================================================================
# 7. EXTERIOR FORWARD NOSE BROW & MANDIBLES VISIBLE THROUGH LOWER GLASS
# ==============================================================================

def _build_exterior_nose_brow(mats):
    # Subtle Corellian forward armor hull cowling far below lower chin glass (never blocks combat window!)
    obj = _new_mesh_obj("Ghost_Exterior_Hull", [mats["corellian_grey"], mats["detail_trim"]])
    bm = bmesh.new()
    # Weathered light-grey / ochre nose hull deck dipping down below the lower nose gun turret
    nb_o, nb_r, nb_u, nb_f = _make_panel_frame((0.0, 1.48, -0.58), 0.0, 8.0)
    _add_bevel_box_frame(bm, nb_o, nb_r, nb_u, nb_f, (0.0, 0.0, 0.0), (1.15, 0.85, 0.12),
                         bevel_w=0.025, bevel_segs=2, mat_idx=0)
    # Iconic Ghost ochre-yellow hull paint stripes on port & starboard outer nose cheeks
    for sx in (-1.0, 1.0):
        _add_bevel_box_frame(bm, nb_o, nb_r, nb_u, nb_f, (sx * 0.44, 0.02, 0.062),
                             (0.14, 0.72, 0.012), bevel_w=0.003, bevel_segs=1, mat_idx=1,
                             uv_rect=(0.35, 0.64, 0.0, 1.0))
    _finish_bm(bm, obj, smooth=True)
    return obj


# ==============================================================================
# 8. PANORAMIC CURVED CANOPY GLASS DOME (Ghost_Canopy_Glass)
# ==============================================================================

def _build_canopy_glass(mats):
    obj = _new_mesh_obj("Ghost_Canopy_Glass", [mats["glass"]])
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    # Smooth 100% seamless closed curved panoramic dome spanning forward hemisphere & upper skylight arc
    arch_y = 1.08
    arch_r = 0.630
    arch_cz = -0.030

    # Part A: Forward panoramic domed glass cap (y = 1.04..1.28), closed cleanly at pole with ZERO hole or seam!
    n_az = 40
    n_ring = 14
    rings_f = []
    for ri in range(n_ring):
        phi = (math.pi * 0.46) * (ri / float(n_ring))
        rr = arch_r * math.cos(phi)
        yy = arch_y + 0.24 * math.sin(phi)
        row = []
        for ai in range(n_az):
            ang = 2.0 * math.pi * (ai / float(n_az))
            row.append(bm.verts.new(Vector((math.cos(ang) * rr, yy, arch_cz + math.sin(ang) * rr))))
        rings_f.append(row)
    v_pole = bm.verts.new(Vector((0.0, arch_y + 0.245, arch_cz)))

    for ri in range(n_ring - 1):
        for ai in range(n_az):
            ni = (ai + 1) % n_az
            f = bm.faces.new((rings_f[ri][ai], rings_f[ri][ni], rings_f[ri + 1][ni], rings_f[ri + 1][ai]))
            f.material_index = 0
            u0, u1 = ai / float(n_az), (ai + 1) / float(n_az)
            va, vb = ri / float(n_ring), (ri + 1) / float(n_ring)
            for lp, uv in zip(f.loops, [(u0, va), (u1, va), (u1, vb), (u0, vb)]):
                lp[uv_layer].uv = uv
    # Close apex cleanly to v_pole
    top_r = rings_f[-1]
    for ai in range(n_az):
        ni = (ai + 1) % n_az
        f = bm.faces.new((top_r[ai], top_r[ni], v_pole))
        f.material_index = 0
        u0, u1 = ai / float(n_az), (ai + 1) / float(n_az)
        for lp, uv in zip(f.loops, [(u0, 0.94), (u1, 0.94), ((u0 + u1) * 0.5, 1.0)]):
            lp[uv_layer].uv = uv

    # Part B: Swept upper skylight & side curved glass barrel between main arch (y=1.04) & rear ring (y=0.16)
    n_y = 8
    n_sa = 36
    grid_s = []
    for yi in range(n_y + 1):
        t = yi / float(n_y)
        yy = arch_y + (0.16 - arch_y) * t
        rr = arch_r + (0.715 - arch_r) * t
        cz = arch_cz + (-0.02 - arch_cz) * t
        row = []
        for ai in range(n_sa + 1):
            ang = math.radians(-22.0 + 224.0 * (ai / float(n_sa)))
            row.append(bm.verts.new(Vector((math.cos(ang) * rr, yy, cz + math.sin(ang) * rr))))
        grid_s.append(row)

    for yi in range(n_y):
        for ai in range(n_sa):
            v00 = grid_s[yi][ai]
            v10 = grid_s[yi][ai + 1]
            v11 = grid_s[yi + 1][ai + 1]
            v01 = grid_s[yi + 1][ai]
            f = bm.faces.new((v00, v01, v11, v10))
            f.material_index = 0
            u0, u1 = ai / float(n_sa), (ai + 1) / float(n_sa)
            va, vb = yi / float(n_y), (yi + 1) / float(n_y)
            for lp, uv in zip(f.loops, [(u0, va), (u0, vb), (u1, vb), (u1, va)]):
                lp[uv_layer].uv = uv

    _finish_bm(bm, obj, smooth=True)
    return obj


# ==============================================================================
# 9. NATIVE DIEGETIC HUD MESH (Ghost_Console_HUD -> Ghost_cockpit-HUD)
# ==============================================================================

def _build_hud_mesh(mats, hud_specs):
    obj = _new_mesh_obj("Ghost_Console_HUD", [mats["hud"]])
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    for key, spec in hud_specs.items():
        atlas_key = "G_SIDE_STATUS" if key.startswith("G_SIDE_STATUS") else key
        x0, y0, x1, y1 = HUD_RECTS[atlas_key]
        # Convert PIL top-down pixel rect to Blender/glTF bottom-up UV rect
        u0, u1 = x0 / 512.0, x1 / 512.0
        v_top = 1.0 - (y0 / 512.0)
        v_bot = 1.0 - (y1 / 512.0)

        ctr, r_v, u_v, n_v, w, h = spec[:6]
        is_disc = (len(spec) > 6 and bool(spec[6]))

        if is_disc:
            # 24-segment circular dial disc so round bezel gauges fit flush with zero square corners!
            segs = 24
            rx, ry = w * 0.5, h * 0.5
            uc, vc = (u0 + u1) * 0.5, (v_bot + v_top) * 0.5
            ur, vr = (u1 - u0) * 0.5, (v_top - v_bot) * 0.5
            vc_vert = bm.verts.new(ctr)
            ring = []
            for i in range(segs):
                a = 2.0 * math.pi * i / segs
                ring.append(bm.verts.new(ctr + r_v * (math.cos(a) * rx) + u_v * (math.sin(a) * ry)))
            for i in range(segs):
                ni = (i + 1) % segs
                a0 = 2.0 * math.pi * i / segs
                a1 = 2.0 * math.pi * ni / segs
                f = bm.faces.new((vc_vert, ring[i], ring[ni]))
                if f.normal.dot(n_v) < 0.0:
                    f.normal_flip()
                f.material_index = 0
                uvs = [
                    (uc, vc),
                    (uc + math.cos(a0) * ur, vc + math.sin(a0) * vr),
                    (uc + math.cos(a1) * ur, vc + math.sin(a1) * vr),
                ]
                for lp, uv in zip(f.loops, uvs):
                    lp[uv_layer].uv = uv
        else:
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
# 10. STUDIO 6-PANEL CONTACT SHEET RENDERER (EEVEE / CYCLES VERIFICATION)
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

    # Subtle Lothal sunset world sky outside glass (matching Rebels Ref 1!)
    w = bpy.data.worlds.new("GhostStudioWorld")
    scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.16, 0.14, 0.18, 1.0)
        bg.inputs["Strength"].default_value = 0.85

    # Studio lights: warm Lothal key sun + soft interior fill + amber console bounce
    def add_light(name, ltype, loc, rot_deg, energy, col, size=0.8):
        ld = bpy.data.lights.new(name=name, type=ltype)
        ld.energy = energy
        ld.color = col
        if ltype == "AREA":
            ld.size = size
        lo = bpy.data.objects.new(name, ld)
        lo.location = Vector(loc)
        lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
        bpy.context.collection.objects.link(lo)

    add_light("KeySun", "SUN", (2.0, 3.0, 2.5), (42.0, 12.0, -140.0), 3.4, (1.0, 0.88, 0.72))
    add_light("CabinFill", "AREA", (0.0, -0.20, 0.42), (180.0, 0.0, 0.0), 26.0, (0.76, 0.86, 1.0), 1.0)
    add_light("RearDoorLight", "AREA", (0.0, -0.35, 0.15), (90.0, 0.0, 0.0), 18.0, (0.92, 0.90, 0.84), 0.7)
    add_light("DashBounce", "POINT", (0.0, 0.56, -0.10), (0.0, 0.0, 0.0), 8.0, (1.0, 0.68, 0.34))

    cam_d = bpy.data.cameras.new("StudioCam")
    cam_d.clip_start = 0.02
    cam_o = bpy.data.objects.new("StudioCam", cam_d)
    bpy.context.collection.objects.link(cam_o)
    scene.camera = cam_o

    glass_obj = bpy.data.objects.get("Ghost_Canopy_Glass")
    font_lbl = _load_pil_font(15)
    font_sm = _load_pil_font(11)

    views = [
        ("1. PILOT EYE POV (0,0,0) + COMBAT WINDOW", (0.0, 0.0, 0.0), (0.0, 1.0, 0.0), 66.0, True, True),
        ("2. WIDE CABIN VIEW (ARCH + TWIN CONSOLES)", (0.0, -0.45, 0.06), (0.0, 0.82, -0.06), 64.0, True, False),
        ("3. CLOSE-UP: CO-PILOT OCTAGONAL POD & GAUGES", (0.08, 0.18, -0.05), (0.31, 0.72, -0.18), 46.0, False, False),
        ("4. CLOSE-UP: HERA PILOT COMPUTER & YOKES", (-0.06, 0.16, -0.06), (-0.31, 0.72, -0.20), 46.0, False, False),
        ("5. REAR BULKHEAD, YELLOW BLAST DOORS & LADDER", (0.0, 0.32, -0.05), (0.0, -0.92, -0.12), 68.0, False, False),
        ("6. OVERHEAD CEILING CONDUITS & CHIN TURRET", (0.0, -0.18, -0.24), (0.0, 0.86, 0.32), 66.0, True, False),
    ]

    panel_w, panel_h = 800, 450
    imgs = []
    for idx, (title, loc, tgt, fov_v, show_glass, draw_ret) in enumerate(views):
        if glass_obj is not None:
            glass_obj.hide_render = not show_glass
        _point_camera(cam_o, loc, tgt, fov_v)
        tmp_p = os.path.join(TEX_DIR, f"ghost_panel_{idx + 1}.png")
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
# 11. MAIN BUILD, AUTOMATED AUDIT & PACKED GLB EXPORT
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


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    print("[GHOST v0.25.3] Synthesizing 2K/1K PBR Corellian textures & materials...")
    mats = _build_all_materials()

    print("[GHOST v0.25.3] Sculpting film-reference VCX-100 Ghost cockpit geometry...")
    frame_obj = _build_canopy_structure(mats)
    cons_obj, fwd_hud = _build_forward_consoles(mats)
    cabin_obj, side_hud = _build_cabin_interior(mats)
    nose_obj = _build_exterior_nose_brow(mats)
    glass_obj = _build_canopy_glass(mats)

    all_hud = {}
    all_hud.update(fwd_hud)
    all_hud.update(side_hud)
    hud_obj = _build_hud_mesh(mats, all_hud)

    export_objs = [frame_obj, cons_obj, cabin_obj, nose_obj, glass_obj, hud_obj]

    tot_tris = 0
    bb_min = Vector((1e9, 1e9, 1e9))
    bb_max = Vector((-1e9, -1e9, -1e9))
    for obj in export_objs:
        nlow = obj.name.lower()
        if obj.name != "Ghost_Canopy_Glass":
            assert not any(k in nlow for k in ("glass", "canopy", "window")), f"Forbidden glass name: {obj.name}"
        if obj.name != "Ghost_Console_HUD":
            assert "hud" not in nlow, f"Forbidden hud name: {obj.name}"
        for mat in obj.data.materials:
            mlow = mat.name.lower()
            if mat.name != "Ghost_Canopy_Glass":
                assert not any(k in mlow for k in ("glass", "canopy", "window")), f"Forbidden glass mat: {mat.name}"
            if mat.name != "Ghost_cockpit-HUD":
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

    opaque_objs = [o for o in export_objs if o.name != "Ghost_Canopy_Glass"]
    viols = _audit_clear_combat_window(opaque_objs)
    print(f"[AUDIT] Clear Combat Window (+-17H x [-7..+23V]) violations: {len(viols)}")
    for v_info in viols:
        print("  VIOLATION:", v_info)
    assert len(viols) == 0, f"Combat window obstructed! {viols[:4]}"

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
