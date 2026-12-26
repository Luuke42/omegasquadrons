#!/usr/bin/env python3
"""
Build 5 Film-Reference AAA Rogue One Star Destroyer Collision, Severed Bridge,
Deep Multi-Deck Molten Hull Breach, Shrapnel, and Shattered Shield Gate Ring-Arc
Assets in Blender 5.3 (Cinema Overhaul v2).

Exports packed 2K/1K PBR GLB assets (glTF 2.0, Y-up):
  1. assets/env/scarif_isd_severed_bridge_aaa.glb
  2. assets/env/scarif_isd_hull_gash_aaa.glb
  3. assets/env/scarif_isd_hull_slab_aaa.glb
  4. assets/env/scarif_isd_girder_wreck_aaa.glb
  5. assets/env/scarif_isd_gate_arc_aaa.glb

Re-imports all 5 GLBs fresh into Blender 5.3 EEVEE (AgX) and renders a 6-panel (3x2)
studio close-up verification sheet to scratch/scarif_ram_v2/ for visual inspection.
Strictly 7-bit ASCII. Requires Blender 5.3+ (bundled numpy & PIL).
"""

import math
import os
import random
import shutil
import tempfile

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector
from PIL import Image, ImageDraw

REPO_ROOT = r"C:\Users\roese\Documents\godot-squadrons"
ENV_OUT = os.path.join(REPO_ROOT, "assets", "env")
SCRATCH_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\scarif_ram_v2"
)
os.makedirs(ENV_OUT, exist_ok=True)
os.makedirs(SCRATCH_DIR, exist_ok=True)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ===========================================================================
# 1. Procedural Vectorized 2K/1K PBR Texture Synthesis (NumPy + PIL)
# ===========================================================================

def _hash2(ix, iy, seed=0):
    n = (
        ix.astype(np.int64) * 374761393
        + iy.astype(np.int64) * 668265263
        + int(seed) * 1442695041
    ) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n = n ^ (n >> 16)
    return n.astype(np.float32) / 4294967295.0


def _tileable_noise(size, period, seed=0):
    coords = np.linspace(0.0, float(period), size, endpoint=False, dtype=np.float32)
    gy, gx = np.meshgrid(coords, coords, indexing="ij")
    ix = np.floor(gx).astype(np.int64) % period
    iy = np.floor(gy).astype(np.int64) % period
    ix1 = (ix + 1) % period
    iy1 = (iy + 1) % period
    fx = gx - np.floor(gx)
    fy = gy - np.floor(gy)
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    a = _hash2(ix, iy, seed)
    b = _hash2(ix1, iy, seed)
    c = _hash2(ix, iy1, seed)
    d = _hash2(ix1, iy1, seed)
    return (a * (1.0 - ux) + b * ux) * (1.0 - uy) + (c * (1.0 - ux) + d * ux) * uy


def _fbm(size, base_period=4, octaves=5, seed=17, persistence=0.52):
    out = np.zeros((size, size), dtype=np.float32)
    amp = 0.5
    tot = 0.0
    p = base_period
    for o in range(octaves):
        out += amp * _tileable_noise(size, p, seed + o * 37)
        tot += amp
        amp *= persistence
        p = min(size // 2, p * 2)
    return np.clip(out / max(1e-6, tot), 0.0, 1.0)


def _ridged(size, base_period=6, octaves=5, seed=91):
    out = np.zeros((size, size), dtype=np.float32)
    amp = 0.55
    tot = 0.0
    p = base_period
    for o in range(octaves):
        n = _tileable_noise(size, p, seed + o * 47)
        r = 1.0 - np.abs(n * 2.0 - 1.0)
        out += amp * (r * r)
        tot += amp
        amp *= 0.52
        p = min(size // 2, p * 2)
    return np.clip(out / max(1e-6, tot), 0.0, 1.0)


def _height_to_normal(h, strength=4.0):
    gx = (
        np.roll(h, -1, axis=1)
        - np.roll(h, 1, axis=1)
        + 0.5 * (np.roll(np.roll(h, -1, axis=1), -1, axis=0) - np.roll(np.roll(h, 1, axis=1), -1, axis=0))
        + 0.5 * (np.roll(np.roll(h, -1, axis=1), 1, axis=0) - np.roll(np.roll(h, 1, axis=1), 1, axis=0))
    ) * 0.5
    gy = (
        np.roll(h, -1, axis=0)
        - np.roll(h, 1, axis=0)
        + 0.5 * (np.roll(np.roll(h, -1, axis=0), -1, axis=1) - np.roll(np.roll(h, 1, axis=0), -1, axis=1))
        + 0.5 * (np.roll(np.roll(h, -1, axis=0), 1, axis=1) - np.roll(np.roll(h, 1, axis=0), 1, axis=1))
    ) * 0.5
    nx = -gx * strength
    ny = gy * strength
    nz = np.ones_like(h)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    rgb = np.stack([nx / ln * 0.5 + 0.5, ny / ln * 0.5 + 0.5, nz / ln * 0.5 + 0.5], axis=-1)
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def _save_jpg(arr_u8, path, quality=90):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(arr_u8, mode="RGB").save(path, format="JPEG", quality=quality, optimize=True)


def _aztek_panels_kuat(size, seed=2016):
    """High-contrast multi-tier Kuat Drive Yards Imperial Aztek hull paneling."""
    S = size
    rng = np.random.default_rng(seed)
    seam = np.zeros((S, S), dtype=np.float32)
    pvar = np.zeros((S, S), dtype=np.float32)
    ph = np.zeros((S, S), dtype=np.float32)
    rivet = np.zeros((S, S), dtype=np.float32)
    louver = np.zeros((S, S), dtype=np.float32)

    sw = max(2, S // 420)
    sw_fine = max(1, sw // 2)
    y_cuts = [0]
    cy = 0
    while cy < S - S // 18:
        cy += int(rng.integers(S // 20, S // 9))
        if cy < S - S // 24:
            y_cuts.append(cy)
    y_cuts.append(S)

    for iy in range(len(y_cuts) - 1):
        y0, y1 = y_cuts[iy], y_cuts[iy + 1]
        seam[y0 : min(S, y0 + sw), :] = 1.0
        brng = np.random.default_rng(seed + 900 + iy * 31)
        x_cuts = [0]
        cx = 0
        while cx < S - S // 18:
            cx += int(brng.integers(S // 18, S // 8))
            if cx < S - S // 24:
                x_cuts.append(cx)
        x_cuts.append(S)
        for ix in range(len(x_cuts) - 1):
            x0, x1 = x_cuts[ix], x_cuts[ix + 1]
            tone = float(brng.choice([-0.13, -0.06, -0.01, 0.04, 0.095, 0.13]) + brng.uniform(-0.02, 0.02))
            pvar[y0:y1, x0:x1] = tone
            ph[y0:y1, x0:x1] = tone * 2.1
            seam[y0:y1, x0 : min(S, x0 + sw)] = 1.0
            pw, row_h = x1 - x0, y1 - y0

            # Nested Kuat armor sub-panel / service hatch
            if brng.random() < 0.42 and pw >= 44 and row_h >= 36:
                hy0 = y0 + int(row_h * 0.20)
                hy1 = y1 - int(row_h * 0.20)
                hx0 = x0 + int(pw * 0.18)
                hx1 = x1 - int(pw * 0.18)
                dh = -0.38 if brng.random() < 0.58 else 0.30
                ph[hy0:hy1, hx0:hx1] += dh
                pvar[hy0:hy1, hx0:hx1] += dh * 0.16
                seam[hy0 : hy0 + sw, hx0:hx1] = 1.0
                seam[max(0, hy1 - sw) : hy1, hx0:hx1] = 1.0
                seam[hy0:hy1, hx0 : hx0 + sw] = 1.0
                seam[hy0:hy1, max(0, hx1 - sw) : hx1] = 1.0

                # Micro louver vent slits inside recessed armor hatches
                if dh < 0.0 and (hy1 - hy0) >= 24 and (hx1 - hx0) >= 28 and brng.random() < 0.45:
                    step = max(4, (hy1 - hy0) // 6)
                    for ly in range(hy0 + step, hy1 - step, step):
                        louver[ly : min(S, ly + sw_fine + 1), hx0 + 6 : hx1 - 6] = 1.0

            # Mid-panel secondary seam split for crisp architectural density
            if brng.random() < 0.35 and pw >= 80:
                xm = x0 + int(pw * brng.uniform(0.35, 0.65))
                seam[y0:y1, xm : min(S, xm + sw_fine)] = 0.80
                pvar[y0:y1, xm:x1] += float(brng.uniform(-0.04, 0.04))

            # Corner armored bolts / maintenance latches
            pad = max(5, sw * 3)
            if pw >= 48 and row_h >= 40:
                for ry in (y0 + pad, max(y0, y1 - pad - sw)):
                    for rx in (x0 + pad, max(x0, x1 - pad - sw)):
                        rivet[ry : min(S, ry + sw), rx : min(S, rx + sw)] = 1.0
    return seam, pvar, ph, rivet, louver


def generate_pbr_textures(tex_dir):
    paths = {}

    # 1. Imperial Kuat Drive Yards Light-Grey Aztek Hull Armor (2048px crisp!)
    S = 2048
    seam, pvar, ph, rivet, louver = _aztek_panels_kuat(S, seed=2016)
    grain = _fbm(S, 18, 4, seed=101)
    grime = _fbm(S, 6, 4, seed=202)
    streak = _fbm(S, 12, 3, seed=212)
    base_rgb = np.array([0.67, 0.70, 0.74], dtype=np.float32)
    alb = base_rgb[None, None, :] * (1.0 + pvar[:, :, None] * 1.25 + (grain[:, :, None] - 0.5) * 0.09)
    alb *= (1.0 - seam[:, :, None] * 0.60)
    alb *= (1.0 - louver[:, :, None] * 0.68)
    alb *= (1.0 - np.clip(grime - 0.50, 0.0, 1.0)[:, :, None] * 0.38)
    alb *= (1.0 - np.clip(streak - 0.62, 0.0, 1.0)[:, :, None] * 0.22)
    alb += rivet[:, :, None] * 0.08
    alb_u8 = np.clip(alb * 255.0, 0, 255).astype(np.uint8)

    h = 0.5 + ph * 0.26 - seam * 0.48 - louver * 0.52 + rivet * 0.16 + (grain - 0.5) * 0.09
    nrm_u8 = _height_to_normal(h, strength=4.6)
    ao = np.clip(1.0 - seam * 0.64 - louver * 0.58 - np.clip(grime - 0.54, 0.0, 1.0) * 0.30, 0.18, 1.0)
    rgh = np.clip(0.45 + (grain - 0.5) * 0.18 + seam * 0.26 - pvar * 0.38 + grime * 0.16, 0.26, 0.84)
    met = np.clip(0.40 + pvar * 0.46 - seam * 0.22 - grime * 0.14, 0.16, 0.66)
    orm_u8 = np.clip(np.stack([ao, rgh, met], axis=-1) * 255.0, 0, 255).astype(np.uint8)

    paths["hull_alb"] = os.path.join(tex_dir, "isd_hull_alb.jpg")
    paths["hull_nrm"] = os.path.join(tex_dir, "isd_hull_nrm.jpg")
    paths["hull_orm"] = os.path.join(tex_dir, "isd_hull_orm.jpg")
    _save_jpg(alb_u8, paths["hull_alb"], 90)
    _save_jpg(nrm_u8, paths["hull_nrm"], 90)
    _save_jpg(orm_u8, paths["hull_orm"], 90)

    # 2. Heavy Carbon-Blast Scorched & Heat-Blistered Hull Plating (1024px)
    S2 = 1024
    seam2, pvar2, ph2, _riv2, louv2 = _aztek_panels_kuat(S2, seed=4099)
    soot = _fbm(S2, 5, 5, seed=303)
    blast = _fbm(S2, 9, 4, seed=317)
    blist = _ridged(S2, 16, 4, seed=404)
    # Deep carbon-black scorch radiating over gunmetal steel panels
    char_mask = np.clip((0.68 - soot) * 1.45 + (blast - 0.42) * 0.65, 0.0, 1.0)
    steel_rgb = np.array([0.30, 0.31, 0.34], dtype=np.float32)[None, None, :] * (1.0 + pvar2[:, :, None] * 1.1)
    carbon_rgb = np.array([0.045, 0.045, 0.050], dtype=np.float32)[None, None, :]
    sc_alb = steel_rgb * (1.0 - char_mask[:, :, None] * 0.84) + carbon_rgb * (char_mask[:, :, None] * 0.84)
    sc_alb *= (1.0 - seam2[:, :, None] * 0.65 - louv2[:, :, None] * 0.50)
    # Heat-blistered oxide amber & tempered steel blue fringes
    sc_alb[:, :, 0] += np.clip(blist - 0.62, 0.0, 1.0) * 0.14
    sc_alb[:, :, 1] += np.clip(blist - 0.72, 0.0, 1.0) * 0.06
    sc_alb[:, :, 2] += np.clip(0.32 - soot, 0.0, 1.0) * 0.05
    sc_h = 0.5 + ph2 * 0.25 - seam2 * 0.48 - louv2 * 0.42 + blist * 0.32
    sc_ao = np.clip(0.86 - seam2 * 0.54 - char_mask * 0.36, 0.14, 1.0)
    sc_rgh = np.clip(0.52 + char_mask * 0.38 + seam2 * 0.18 - blist * 0.16, 0.32, 0.96)
    sc_met = np.clip(0.54 - char_mask * 0.34 + blist * 0.20, 0.10, 0.74)

    paths["scorch_alb"] = os.path.join(tex_dir, "isd_scorch_alb.jpg")
    paths["scorch_nrm"] = os.path.join(tex_dir, "isd_scorch_nrm.jpg")
    paths["scorch_orm"] = os.path.join(tex_dir, "isd_scorch_orm.jpg")
    _save_jpg(np.clip(sc_alb * 255.0, 0, 255).astype(np.uint8), paths["scorch_alb"], 90)
    _save_jpg(_height_to_normal(sc_h, strength=5.4), paths["scorch_nrm"], 90)
    _save_jpg(np.clip(np.stack([sc_ao, sc_rgh, sc_met], axis=-1) * 255.0, 0, 255).astype(np.uint8), paths["scorch_orm"], 90)

    # 3. Exposed Charred Internal Steel Girders, Bulkheads & Deck Grating (1024px)
    S3 = 1024
    g_n = _fbm(S3, 8, 4, seed=505)
    g_r = _ridged(S3, 14, 4, seed=606)
    yy, xx = np.meshgrid(np.linspace(0, 1, S3), np.linspace(0, 1, S3), indexing="ij")
    rib_x = (np.sin(xx * math.pi * 24.0) > 0.74).astype(np.float32) * 0.36
    rib_y = (np.sin(yy * math.pi * 16.0) > 0.80).astype(np.float32) * 0.28
    grate = ((np.sin((xx + yy) * math.pi * 48.0) > 0.72) & (np.sin((xx - yy) * math.pi * 48.0) > 0.72)).astype(np.float32) * 0.24
    rib = np.clip(rib_x + rib_y + grate, 0.0, 1.0)
    g_alb = np.stack([
        0.11 + g_n * 0.11 + g_r * 0.08 + rib * 0.06,
        0.12 + g_n * 0.11 + g_r * 0.08 + rib * 0.06,
        0.14 + g_n * 0.12 + g_r * 0.09 + rib * 0.07,
    ], axis=-1)
    g_h = 0.5 + rib * 0.50 + g_r * 0.28 - g_n * 0.12
    g_ao = np.clip(0.76 - rib * 0.28 + g_r * 0.16, 0.20, 1.0)
    g_rgh = np.clip(0.38 + g_n * 0.28 - g_r * 0.18, 0.22, 0.78)
    g_met = np.clip(0.80 - g_n * 0.18 + g_r * 0.14, 0.48, 0.94)

    paths["girder_alb"] = os.path.join(tex_dir, "isd_girder_alb.jpg")
    paths["girder_nrm"] = os.path.join(tex_dir, "isd_girder_nrm.jpg")
    paths["girder_orm"] = os.path.join(tex_dir, "isd_girder_orm.jpg")
    _save_jpg(np.clip(g_alb * 255.0, 0, 255).astype(np.uint8), paths["girder_alb"], 88)
    _save_jpg(_height_to_normal(g_h, strength=4.8), paths["girder_nrm"], 88)
    _save_jpg(np.clip(np.stack([g_ao, g_rgh, g_met], axis=-1) * 255.0, 0, 255).astype(np.uint8), paths["girder_orm"], 88)

    # 4. Molten 1800C White-Gold Sheared Steel Slag (1024px, AgX-calibrated, ZERO pink!)
    S4 = 1024
    m_f = _fbm(S4, 7, 5, seed=707)
    m_r = _ridged(S4, 12, 5, seed=808)
    m_crk = _ridged(S4, 24, 4, seed=818)
    temp = np.clip(m_r * 0.64 + m_f * 0.34 + m_crk * 0.28 - 0.18, 0.0, 1.0)
    t_ember = np.clip((temp - 0.14) / 0.22, 0.0, 1.0)
    t_orange = np.clip((temp - 0.28) / 0.26, 0.0, 1.0)
    t_gold = np.clip((temp - 0.46) / 0.24, 0.0, 1.0)
    t_white = np.clip((temp - 0.68) / 0.24, 0.0, 1.0)

    # True white-gold incandescent spine -> golden amber -> orange -> dark iron slag crust
    em_r = np.clip(t_ember * 0.72 + t_orange * 0.28, 0.0, 1.0)
    em_g = np.clip(t_orange * 0.42 + t_gold * 0.42 + t_white * 0.16, 0.0, 1.0)
    em_b = np.clip(t_gold * 0.08 + t_white * 0.76, 0.0, 1.0)
    mol_emi = np.stack([em_r, em_g, em_b], axis=-1)
    crust = np.clip(1.0 - temp * 1.75, 0.0, 1.0)[:, :, None]
    mol_alb = mol_emi * 0.92 + crust * np.array([0.035, 0.024, 0.020], dtype=np.float32)[None, None, :]
    mol_h = 0.5 + (1.0 - m_r) * 0.62 + m_crk * 0.28
    mol_orm = np.stack([
        np.clip(0.45 + m_r * 0.55, 0.22, 1.0),
        np.clip(0.88 - temp * 0.60, 0.18, 0.94),
        np.clip(0.58 - temp * 0.42, 0.08, 0.70),
    ], axis=-1)

    paths["molten_alb"] = os.path.join(tex_dir, "isd_molten_alb.jpg")
    paths["molten_nrm"] = os.path.join(tex_dir, "isd_molten_nrm.jpg")
    paths["molten_orm"] = os.path.join(tex_dir, "isd_molten_orm.jpg")
    paths["molten_emi"] = os.path.join(tex_dir, "isd_molten_emi.jpg")
    _save_jpg(np.clip(mol_alb * 255.0, 0, 255).astype(np.uint8), paths["molten_alb"], 92)
    _save_jpg(_height_to_normal(mol_h, strength=5.6), paths["molten_nrm"], 90)
    _save_jpg(np.clip(mol_orm * 255.0, 0, 255).astype(np.uint8), paths["molten_orm"], 88)
    _save_jpg(np.clip(mol_emi * 255.0, 0, 255).astype(np.uint8), paths["molten_emi"], 95)

    # 5. Shield Gate Electric Cyan-White Energy Conduit & Plasma Fracture (1024px)
    c_r = _ridged(S4, 11, 5, seed=909)
    c_f = _fbm(S4, 7, 4, seed=919)
    ct = np.clip(c_r * 0.74 + c_f * 0.36 - 0.14, 0.0, 1.0)
    c_w = np.clip((ct - 0.66) / 0.28, 0.0, 1.0)
    c_hi = np.clip((ct - 0.20) / 0.48, 0.0, 1.0)
    g_em = np.stack([
        np.clip(c_hi * 0.08 + c_w * 0.88, 0.0, 1.0),
        np.clip(c_hi * 0.78 + c_w * 0.22, 0.0, 1.0),
        np.clip(c_hi * 1.00, 0.0, 1.0),
    ], axis=-1)
    g_al = g_em * 0.88 + np.clip(1.0 - ct * 1.45, 0.0, 1.0)[:, :, None] * np.array([0.05, 0.09, 0.14], dtype=np.float32)[None, None, :]
    paths["gate_burn_alb"] = os.path.join(tex_dir, "gate_burn_alb.jpg")
    paths["gate_burn_emi"] = os.path.join(tex_dir, "gate_burn_emi.jpg")
    _save_jpg(np.clip(g_al * 255.0, 0, 255).astype(np.uint8), paths["gate_burn_alb"], 92)
    _save_jpg(np.clip(g_em * 255.0, 0, 255).astype(np.uint8), paths["gate_burn_emi"], 94)

    # 6. Cracked Imperial Command Bridge Viewport Windows (512px - intact + breached fire!)
    W = 512
    w_alb = np.full((W, W, 3), [0.04, 0.05, 0.07], dtype=np.float32)
    w_emi = np.zeros((W, W, 3), dtype=np.float32)
    rng_w = np.random.default_rng(1977)
    for row in range(8):
        y0 = int(row * (W / 8)) + 7
        y1 = int((row + 1) * (W / 8)) - 7
        for col in range(16):
            x0 = int(col * (W / 16)) + 4
            x1 = int((col + 1) * (W / 16)) - 4
            roll = rng_w.random()
            if roll < 0.26:
                # Blown-out bridge bay glowing with internal fire-orange breach flames!
                c = np.array([1.0, 0.44, 0.06], dtype=np.float32) * float(rng_w.uniform(0.85, 1.0))
                w_emi[y0:y1, x0:x1] = c
                w_alb[y0:y1, x0:x1] = c * 0.72
            elif roll < 0.54:
                # Emergency amber command console light
                c = np.array([1.0, 0.76, 0.28], dtype=np.float32) * float(rng_w.uniform(0.65, 1.0))
                w_emi[y0:y1, x0:x1] = c
                w_alb[y0:y1, x0:x1] = c * 0.65
            elif roll < 0.80:
                # Cool tactical cyan-white Imperial bridge monitor illumination
                c = np.array([0.74, 0.92, 1.0], dtype=np.float32) * float(rng_w.uniform(0.60, 1.0))
                w_emi[y0:y1, x0:x1] = c
                w_alb[y0:y1, x0:x1] = c * 0.60
    paths["win_alb"] = os.path.join(tex_dir, "isd_win_alb.jpg")
    paths["win_emi"] = os.path.join(tex_dir, "isd_win_emi.jpg")
    _save_jpg(np.clip(w_alb * 255.0, 0, 255).astype(np.uint8), paths["win_alb"], 90)
    _save_jpg(np.clip(w_emi * 255.0, 0, 255).astype(np.uint8), paths["win_emi"], 92)

    # 7. Exposed Multi-Deck Interior Corridor & Hangar Deck Lights (512px - amber & cyan!)
    d_alb = np.full((W, W, 3), [0.05, 0.055, 0.065], dtype=np.float32)
    d_emi = np.zeros((W, W, 3), dtype=np.float32)
    rng_d = np.random.default_rng(201612)
    for deck in range(10):
        dy0 = int(deck * (W / 10)) + 11
        dy1 = int((deck + 1) * (W / 10)) - 15
        for bay in range(12):
            bx0 = int(bay * (W / 12)) + 5
            bx1 = int((bay + 1) * (W / 12)) - 5
            r_sel = rng_d.random()
            if r_sel < 0.44:
                # Crisp Imperial cyan-white corridor light strip
                c = np.array([0.62, 0.90, 1.0], dtype=np.float32) * float(rng_d.uniform(0.70, 1.0))
                d_emi[dy0:dy1, bx0:bx1] = c
                d_alb[dy0:dy1, bx0:bx1] = c * 0.55
            elif r_sel < 0.78:
                # Emergency flickering amber-orange deck alert light
                c = np.array([1.0, 0.58, 0.12], dtype=np.float32) * float(rng_d.uniform(0.75, 1.0))
                d_emi[dy0:dy1, bx0:bx1] = c
                d_alb[dy0:dy1, bx0:bx1] = c * 0.62
    paths["deck_alb"] = os.path.join(tex_dir, "isd_deck_lights_alb.jpg")
    paths["deck_emi"] = os.path.join(tex_dir, "isd_deck_lights_emi.jpg")
    _save_jpg(np.clip(d_alb * 255.0, 0, 255).astype(np.uint8), paths["deck_alb"], 90)
    _save_jpg(np.clip(d_emi * 255.0, 0, 255).astype(np.uint8), paths["deck_emi"], 92)
    return paths


def _load_img(path, colorspace="sRGB"):
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = colorspace
    img.pack()
    return img


def make_pbr_mat(name, alb_p, nrm_p=None, orm_p=None, emi_p=None, emi_strength=0.0, normal_str=1.0, rough_fb=0.5, met_fb=0.35):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    t_alb = nt.nodes.new("ShaderNodeTexImage")
    t_alb.image = _load_img(alb_p, "sRGB")
    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    if orm_p:
        t_orm = nt.nodes.new("ShaderNodeTexImage")
        t_orm.image = _load_img(orm_p, "Non-Color")
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    else:
        bsdf.inputs["Roughness"].default_value = rough_fb
        bsdf.inputs["Metallic"].default_value = met_fb

    if nrm_p:
        t_nrm = nt.nodes.new("ShaderNodeTexImage")
        t_nrm.image = _load_img(nrm_p, "Non-Color")
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = normal_str
        nt.links.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if emi_p and emi_strength > 0.0:
        t_emi = nt.nodes.new("ShaderNodeTexImage")
        t_emi.image = _load_img(emi_p, "sRGB")
        nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emi_strength
    return mat


def create_material_suite(tex_paths):
    return {
        "hull": make_pbr_mat(
            "ImperialHullArmor", tex_paths["hull_alb"], tex_paths["hull_nrm"], tex_paths["hull_orm"],
            normal_str=1.22
        ),
        "scorch": make_pbr_mat(
            "ImperialScorchedHull", tex_paths["scorch_alb"], tex_paths["scorch_nrm"], tex_paths["scorch_orm"],
            normal_str=1.35
        ),
        "girder": make_pbr_mat(
            "TornDarkGirders", tex_paths["girder_alb"], tex_paths["girder_nrm"], tex_paths["girder_orm"],
            normal_str=1.28
        ),
        "molten": make_pbr_mat(
            "MoltenShearCut", tex_paths["molten_alb"], tex_paths["molten_nrm"], tex_paths["molten_orm"],
            tex_paths["molten_emi"], emi_strength=8.5, normal_str=1.45
        ),
        "gate_burn": make_pbr_mat(
            "GateCyanPlasmaBurn", tex_paths["gate_burn_alb"], tex_paths["molten_nrm"], tex_paths["molten_orm"],
            tex_paths["gate_burn_emi"], emi_strength=8.2, normal_str=1.35
        ),
        "windows": make_pbr_mat(
            "BridgeViewportGlow", tex_paths["win_alb"], None, None,
            tex_paths["win_emi"], emi_strength=4.2, rough_fb=0.16, met_fb=0.25
        ),
        "deck_lights": make_pbr_mat(
            "DeckInteriorLights", tex_paths["deck_alb"], None, None,
            tex_paths["deck_emi"], emi_strength=4.6, rough_fb=0.24, met_fb=0.20
        ),
    }


# ===========================================================================
# 2. High-Detail Architectural BMesh Helpers (>=24 segs for all round parts!)
# ===========================================================================

def box_project_uvs(bm, uv_scale=0.045):
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            v = lp.vert.co
            if az >= ax and az >= ay:
                u, w = v.x * uv_scale, v.y * uv_scale
            elif ax >= ay and ax >= az:
                u, w = v.y * uv_scale, v.z * uv_scale
            else:
                u, w = v.x * uv_scale, v.z * uv_scale
            lp[uv_layer].uv = (u, w)


def _merge_bmesh(dst, src, mat_idx, smooth=False):
    vmap = {}
    for v in src.verts:
        vmap[v.index] = dst.verts.new(v.co)
    for f in src.faces:
        try:
            nf = dst.faces.new([vmap[v.index] for v in f.verts])
            nf.material_index = mat_idx
            nf.smooth = smooth
        except ValueError:
            pass


def add_beveled_box(bm, mat_idx, size, center=(0, 0, 0), rot_deg=(0, 0, 0), bevel=0.35, segs=2):
    sx, sy, sz = size
    tmp = bmesh.new()
    bmesh.ops.create_cube(tmp, size=1.0)
    bmesh.ops.scale(tmp, vec=(sx, sy, sz), verts=tmp.verts)
    b_amt = min(bevel, min(sx, sy, sz) * 0.28)
    if b_amt > 0.01:
        bmesh.ops.bevel(
            tmp, geom=list(tmp.edges), offset=b_amt, segments=segs,
            affect="EDGES", clamp_overlap=True
        )
    rot_m = Euler([math.radians(a) for a in rot_deg], "XYZ").to_matrix().to_4x4()
    xf = Matrix.Translation(Vector(center)) @ rot_m
    bmesh.ops.transform(tmp, matrix=xf, verts=tmp.verts)
    _merge_bmesh(bm, tmp, mat_idx, smooth=False)
    tmp.free()


def add_cylinder_24(bm, mat_idx, p0, p1, r0, r1=None, segs=24, bevel_ends=False):
    """Smooth >=24-segment circular cylinder/cone aligned between p0 and p1."""
    if r1 is None:
        r1 = r0
    v0 = Vector(p0)
    v1 = Vector(p1)
    d = v1 - v0
    length = d.length
    if length < 0.08:
        return
    z_ax = d.normalized()
    ref = Vector((0, 0, 1)) if abs(z_ax.z) < 0.92 else Vector((1, 0, 0))
    x_ax = ref.cross(z_ax).normalized()
    y_ax = z_ax.cross(x_ax).normalized()
    basis = Matrix((
        (x_ax.x, y_ax.x, z_ax.x, 0),
        (x_ax.y, y_ax.y, z_ax.y, 0),
        (x_ax.z, y_ax.z, z_ax.z, 0),
        (0, 0, 0, 1),
    ))
    mid = (v0 + v1) * 0.5
    xf = Matrix.Translation(mid) @ basis

    tmp = bmesh.new()
    bmesh.ops.create_cone(
        tmp, cap_ends=True, cap_tris=False, segments=max(24, segs),
        radius1=r0, radius2=r1, depth=length
    )
    if bevel_ends:
        b_amt = min(r0, r1, length) * 0.14
        if b_amt > 0.02:
            bmesh.ops.bevel(
                tmp, geom=list(tmp.edges), offset=b_amt, segments=1,
                affect="EDGES", clamp_overlap=True
            )
    bmesh.ops.transform(tmp, matrix=xf, verts=tmp.verts)
    _merge_bmesh(bm, tmp, mat_idx, smooth=True)
    tmp.free()


def add_bent_pipe(bm, mat_idx, points, radius=0.65, segs=24, flange_mat_idx=None):
    """Builds a smooth >=24-segment curved conduit/coolant pipe with optional flange rings."""
    if len(points) < 2:
        return
    segs = max(24, segs)
    tmp = bmesh.new()
    rings = []
    for idx, pt in enumerate(points):
        p = Vector(pt)
        if idx == 0:
            tan = (Vector(points[1]) - p).normalized()
        elif idx == len(points) - 1:
            tan = (p - Vector(points[-2])).normalized()
        else:
            tan = (Vector(points[idx + 1]) - Vector(points[idx - 1])).normalized()
        if tan.length < 1e-4:
            tan = Vector((0, 0, 1))
        ref = Vector((0, 0, 1)) if abs(tan.z) < 0.9 else Vector((1, 0, 0))
        u_ax = ref.cross(tan).normalized()
        v_ax = tan.cross(u_ax).normalized()
        ring = []
        for s in range(segs):
            ang = s * math.tau / segs
            off = u_ax * (math.cos(ang) * radius) + v_ax * (math.sin(ang) * radius)
            ring.append(tmp.verts.new(p + off))
        rings.append(ring)
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(segs):
            sn = (s + 1) % segs
            tmp.faces.new([r0[s], r0[sn], r1[sn], r1[s]])
    tmp.faces.new(list(reversed(rings[0])))
    tmp.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    _merge_bmesh(bm, tmp, mat_idx, smooth=True)
    tmp.free()

    # Optional beveled coupling flanges along interior joints
    if flange_mat_idx is not None and len(points) >= 3:
        for idx in range(1, len(points) - 1):
            p = Vector(points[idx])
            tan = (Vector(points[idx + 1]) - Vector(points[idx - 1])).normalized()
            add_cylinder_24(
                bm, flange_mat_idx,
                p - tan * (radius * 0.55), p + tan * (radius * 0.55),
                radius * 1.38, radius * 1.38, segs=24, bevel_ends=True
            )


def add_ibeam(bm, mat_idx, p0, p1, width=1.6, depth=2.4, flange_t=0.42, web_t=0.36):
    """Builds a real flanged structural H/I-beam between 3D points p0 and p1."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    d = v1 - v0
    length = d.length
    if length < 0.2:
        return
    z_ax = d.normalized()
    ref = Vector((0, 0, 1)) if abs(z_ax.z) < 0.92 else Vector((1, 0, 0))
    x_ax = ref.cross(z_ax).normalized()
    y_ax = z_ax.cross(x_ax).normalized()
    basis = Matrix((
        (x_ax.x, y_ax.x, z_ax.x, 0),
        (x_ax.y, y_ax.y, z_ax.y, 0),
        (x_ax.z, y_ax.z, z_ax.z, 0),
        (0, 0, 0, 1),
    ))
    mid = (v0 + v1) * 0.5
    xf = Matrix.Translation(mid) @ basis

    parts = [
        ((web_t, depth - flange_t, length), (0, 0, 0)),
        ((width, flange_t, length), (0, (depth - flange_t) * 0.5, 0)),
        ((width, flange_t, length), (0, -(depth - flange_t) * 0.5, 0)),
    ]
    for sz, off in parts:
        tmp = bmesh.new()
        bmesh.ops.create_cube(tmp, size=1.0)
        bmesh.ops.scale(tmp, vec=sz, verts=tmp.verts)
        bmesh.ops.bevel(
            tmp, geom=list(tmp.edges), offset=min(sz[0], sz[1]) * 0.18,
            segments=1, affect="EDGES", clamp_overlap=True
        )
        bmesh.ops.transform(tmp, matrix=xf @ Matrix.Translation(Vector(off)), verts=tmp.verts)
        _merge_bmesh(bm, tmp, mat_idx)
        tmp.free()


def add_tapered_prism(bm, mat_idx, bot_pts_2d, top_pts_2d, z0, z1, bevel=0.35):
    """Builds a closed beveled prism connecting 2D polygons at z0 and z1."""
    n = len(bot_pts_2d)
    tmp = bmesh.new()
    bverts = [tmp.verts.new((p[0], p[1], z0)) for p in bot_pts_2d]
    tverts = [tmp.verts.new((p[0], p[1], z1)) for p in top_pts_2d]
    tmp.faces.new(list(reversed(bverts)))
    tmp.faces.new(tverts)
    for i in range(n):
        j = (i + 1) % n
        tmp.faces.new([bverts[i], bverts[j], tverts[j], tverts[i]])
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    if bevel > 0.02:
        bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=bevel, segments=2, affect="EDGES", clamp_overlap=True)
    _merge_bmesh(bm, tmp, mat_idx)
    tmp.free()


def add_jagged_plate(bm, mat_idx, width, length, thick, center, rot_deg, rng, jag_amp=2.6, curl_deg=0.0):
    """Builds a thick beveled armor plate with a violently torn jagged front edge and buckle curl."""
    nx = 8
    ny = 5
    tmp = bmesh.new()
    grid_top = []
    grid_bot = []
    for iy in range(ny):
        v = iy / float(ny - 1)
        row_t = []
        row_b = []
        for ix in range(nx):
            u = ix / float(nx - 1) - 0.5
            px = u * width
            py = (v - 0.5) * length
            if iy == ny - 1:
                py += rng.uniform(-jag_amp, jag_amp * 1.35)
                px += rng.uniform(-jag_amp * 0.32, jag_amp * 0.32)
            elif iy == 0:
                py += rng.uniform(-jag_amp * 0.22, jag_amp * 0.22)
            bend_z = math.sin(v * math.pi * 0.5) * (v * v) * math.radians(curl_deg) * length * 0.36
            pz_top = thick * 0.5 + bend_z + rng.uniform(-0.16, 0.16)
            pz_bot = -thick * 0.5 + bend_z + rng.uniform(-0.16, 0.16)
            row_t.append(tmp.verts.new((px, py, pz_top)))
            row_b.append(tmp.verts.new((px, py, pz_bot)))
        grid_top.append(row_t)
        grid_bot.append(row_b)

    for iy in range(ny - 1):
        for ix in range(nx - 1):
            tmp.faces.new([grid_top[iy][ix], grid_top[iy][ix + 1], grid_top[iy + 1][ix + 1], grid_top[iy + 1][ix]])
            tmp.faces.new([grid_bot[iy][ix], grid_bot[iy + 1][ix], grid_bot[iy + 1][ix + 1], grid_bot[iy][ix + 1]])
    for ix in range(nx - 1):
        tmp.faces.new([grid_bot[0][ix], grid_bot[0][ix + 1], grid_top[0][ix + 1], grid_top[0][ix]])
        tmp.faces.new([grid_top[ny - 1][ix], grid_top[ny - 1][ix + 1], grid_bot[ny - 1][ix + 1], grid_bot[ny - 1][ix]])
    for iy in range(ny - 1):
        tmp.faces.new([grid_top[iy][0], grid_top[iy + 1][0], grid_bot[iy + 1][0], grid_bot[iy][0]])
        tmp.faces.new([grid_bot[iy][nx - 1], grid_bot[iy + 1][nx - 1], grid_top[iy + 1][nx - 1], grid_top[iy][nx - 1]])
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    rot_m = Euler([math.radians(a) for a in rot_deg], "XYZ").to_matrix().to_4x4()
    bmesh.ops.transform(tmp, matrix=Matrix.Translation(Vector(center)) @ rot_m, verts=tmp.verts)
    _merge_bmesh(bm, tmp, mat_idx)
    tmp.free()


def add_molten_slag_ribbon(bm, mat_idx, points, rad_xy=1.6, rad_z=1.2, rng=None):
    """Builds a sharp organic jagged molten-steel cut bead along a 3D polyline."""
    if len(points) < 2:
        return
    if rng is None:
        rng = random.Random(77)
    segs_ring = 8
    tmp = bmesh.new()
    rings = []
    for idx, pt in enumerate(points):
        p = Vector(pt)
        if idx == 0:
            tan = (Vector(points[1]) - p).normalized()
        elif idx == len(points) - 1:
            tan = (p - Vector(points[-2])).normalized()
        else:
            tan = (Vector(points[idx + 1]) - Vector(points[idx - 1])).normalized()
        if tan.length < 1e-4:
            tan = Vector((0, 0, 1))
        ref = Vector((0, 0, 1)) if abs(tan.z) < 0.9 else Vector((1, 0, 0))
        u_ax = ref.cross(tan).normalized()
        v_ax = tan.cross(u_ax).normalized()
        ring = []
        end_tap = 0.42 if (idx == 0 or idx == len(points) - 1) else 1.0
        for s in range(segs_ring):
            ang = s * math.tau / segs_ring
            jitter = rng.uniform(0.65, 1.35) * end_tap
            off = u_ax * (math.cos(ang) * rad_xy * jitter) + v_ax * (math.sin(ang) * rad_z * jitter)
            ring.append(tmp.verts.new(p + off))
        rings.append(ring)
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(segs_ring):
            sn = (s + 1) % segs_ring
            tmp.faces.new([r0[s], r0[sn], r1[sn], r1[s]])
    tmp.faces.new(list(reversed(rings[0])))
    tmp.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(tmp, faces=tmp.faces)
    _merge_bmesh(bm, tmp, mat_idx)
    tmp.free()


def add_turbolaser_mount(bm, hull_idx, scorch_idx, girder_idx, molten_idx, center, yaw_deg=0.0, scale=1.0, damaged=False, rng=None):
    """Builds an Imperial beveled octagonal heavy twin turbolaser battery (24-seg barrels!)."""
    if rng is None:
        rng = random.Random(42)
    cx, cy, cz = center
    rot_m = Matrix.Rotation(math.radians(yaw_deg), 4, "Z")

    def xpt(lx, ly, lz):
        v = rot_m @ Vector((lx * scale, ly * scale, lz * scale))
        return (cx + v.x, cy + v.y, cz + v.z)

    # Octagonal beveled armored barbette base
    tb_b = [(math.cos(i * math.tau / 8) * 3.6 * scale, math.sin(i * math.tau / 8) * 3.6 * scale) for i in range(8)]
    tb_t = [(math.cos(i * math.tau / 8) * 3.0 * scale, math.sin(i * math.tau / 8) * 3.0 * scale) for i in range(8)]
    tmp_p = bmesh.new()
    add_tapered_prism(tmp_p, 0, tb_b, tb_t, 0.0, 2.6 * scale, bevel=0.18 * scale)
    bmesh.ops.transform(tmp_p, matrix=Matrix.Translation((cx, cy, cz)) @ rot_m, verts=tmp_p.verts)
    _merge_bmesh(bm, tmp_p, scorch_idx if damaged else hull_idx)
    tmp_p.free()

    # Armored beveled gunhouse turret head (twisted askew if damaged!)
    gh_rot = (10.0, -16.0, yaw_deg + 24.0) if damaged else (0.0, 0.0, yaw_deg)
    add_beveled_box(
        bm, scorch_idx if damaged else hull_idx,
        (4.6 * scale, 5.4 * scale, 2.4 * scale),
        center=xpt(0.0, 0.3, 3.6), rot_deg=gh_rot, bevel=0.22 * scale, segs=2
    )
    # Armored recoil mantlet & rangefinder blister
    add_beveled_box(
        bm, girder_idx,
        (3.4 * scale, 1.4 * scale, 1.5 * scale),
        center=xpt(0.0, -2.5, 3.6), rot_deg=gh_rot, bevel=0.12 * scale, segs=1
    )

    # Twin 24-segment heavy turbolaser barrels with stepped recoil sleeves & muzzle brakes
    for bi, bx in enumerate((-1.15, 1.15)):
        p_base = Vector(xpt(bx, -2.6, 3.8))
        if damaged and bi == 0:
            # Violently bent upward & twisted barrel!
            p_mid = Vector(xpt(bx - 0.5, -6.2, 4.7))
            p_tip = Vector(xpt(bx - 2.4, -9.8, 7.4))
            add_cylinder_24(bm, hull_idx, p_base, p_mid, 0.52 * scale, 0.44 * scale, segs=24, bevel_ends=True)
            add_cylinder_24(bm, scorch_idx, p_mid, p_tip, 0.42 * scale, 0.34 * scale, segs=24, bevel_ends=True)
        elif damaged and bi == 1:
            # Sheared cleanly off mid-barrel with blazing molten cut tip!
            p_cut = Vector(xpt(bx + 0.6, -6.0, 3.2))
            add_cylinder_24(bm, scorch_idx, p_base, p_cut, 0.52 * scale, 0.42 * scale, segs=24, bevel_ends=True)
            add_molten_slag_ribbon(
                bm, molten_idx,
                [p_base.lerp(p_cut, 0.82), p_cut],
                rad_xy=0.58 * scale, rad_z=0.55 * scale, rng=rng
            )
        else:
            p_mid = Vector(xpt(bx, -6.4, 4.1))
            p_tip = Vector(xpt(bx, -10.8, 4.4))
            add_cylinder_24(bm, hull_idx, p_base, p_mid, 0.52 * scale, 0.44 * scale, segs=24, bevel_ends=True)
            add_cylinder_24(bm, girder_idx, p_mid, p_tip, 0.36 * scale, 0.28 * scale, segs=24, bevel_ends=True)
            add_cylinder_24(bm, hull_idx, p_mid.lerp(p_tip, 0.85), p_tip, 0.40 * scale, 0.38 * scale, segs=24, bevel_ends=True)


def add_geodesic_shield_dome(bm, hull_idx, scorch_idx, girder_idx, molten_idx, cyan_idx, center, radius=9.4, torn=False, rng=None):
    """
    Builds a Rogue One Imperial ISD-72x geodesic deflector shield dome.
    When torn=True, blasts open the port-lower geodesic shell to expose an inner
    skeletal frame, sparking electric cyan-white plasma core, molten rims & torn plates!
    """
    if rng is None:
        rng = random.Random(2016)
    cx, cy, cz = center

    # Outer faceted geodesic dome shell
    tmp = bmesh.new()
    bmesh.ops.create_icosphere(tmp, subdivisions=2, radius=radius)

    if torn:
        # Remove ~38% of port-front-lower geodesic faces to carve an authentic blast breach!
        del_faces = []
        hole_ring = []
        for f in list(tmp.faces):
            fc = f.calc_center_median()
            # Port (-X), slightly forward (-Y), lower-to-mid height
            score = (-fc.x * 0.82 - fc.y * 0.48 - fc.z * 0.25) / max(0.01, radius)
            if score > 0.24:
                del_faces.append(f)
            elif score > 0.08:
                hole_ring.append(Vector((cx + fc.x, cy + fc.y, cz + fc.z)))
        bmesh.ops.delete(tmp, geom=del_faces, context="FACES")

    faces_keep = list(tmp.faces)
    if faces_keep:
        bmesh.ops.inset_individual(tmp, faces=faces_keep, thickness=radius * 0.045, depth=-radius * 0.028)
    bmesh.ops.transform(tmp, matrix=Matrix.Translation((cx, cy, cz)), verts=tmp.verts)
    _merge_bmesh(bm, tmp, scorch_idx if torn else hull_idx)
    tmp.free()

    # Equatorial armored sensor ring (28 segments, beveled!)
    tmp2 = bmesh.new()
    bmesh.ops.create_cone(
        tmp2, cap_ends=True, cap_tris=False, segments=28,
        radius1=radius * 1.07, radius2=radius * 1.03, depth=radius * 0.19
    )
    bmesh.ops.bevel(tmp2, geom=list(tmp2.edges), offset=0.22, segments=1, affect="EDGES", clamp_overlap=True)
    if torn:
        # Tilt the equatorial ring violently askew on the damaged dome
        bmesh.ops.transform(
            tmp2,
            matrix=Matrix.Translation((cx, cy, cz)) @ Euler((math.radians(9), math.radians(-14), 0), "XYZ").to_matrix().to_4x4(),
            verts=tmp2.verts
        )
    else:
        bmesh.ops.transform(tmp2, matrix=Matrix.Translation((cx, cy, cz)), verts=tmp2.verts)
    _merge_bmesh(bm, tmp2, scorch_idx if torn else hull_idx)
    tmp2.free()

    # Top sensor spire cap (24 segs) + 6 armored structural buttresses
    add_cylinder_24(
        bm, scorch_idx if torn else hull_idx,
        (cx, cy, cz + radius * 0.82),
        (cx + (-1.2 if torn else 0.0), cy, cz + radius * 1.18),
        radius * 0.34, radius * 0.14, segs=24, bevel_ends=True
    )

    for k in range(6):
        ang = k * math.tau / 6.0
        bx = cx + math.cos(ang) * radius * 0.80
        by = cy + math.sin(ang) * radius * 0.80
        add_beveled_box(
            bm, (scorch_idx if torn else hull_idx) if (k % 2 == 0) else girder_idx,
            (radius * 0.16, radius * 0.26, radius * 0.86),
            center=(bx, by, cz - radius * 0.72),
            rot_deg=(0, 0, math.degrees(ang) + 90.0), bevel=0.14, segs=1
        )

    if torn:
        # Exposed inner skeletal dark core + sparking electric cyan-white plasma emitter core!
        add_cylinder_24(
            bm, girder_idx,
            (cx, cy, cz - radius * 0.75), (cx - 0.6, cy - 0.4, cz + radius * 0.65),
            radius * 0.36, radius * 0.28, segs=24, bevel_ends=True
        )
        # Exposed overloaded electric blue-white shield plasma coils inside the torn cavity
        add_cylinder_24(
            bm, cyan_idx,
            (cx - 1.4, cy - 1.0, cz - radius * 0.38), (cx - 1.8, cy - 1.2, cz + radius * 0.48),
            radius * 0.24, radius * 0.20, segs=24
        )
        for ci in range(4):
            cz_ring = cz - radius * 0.32 + ci * (radius * 0.22)
            add_cylinder_24(
                bm, cyan_idx if ci % 2 == 0 else girder_idx,
                (cx - 1.2, cy - 0.8, cz_ring - 0.35), (cx - 1.2, cy - 0.8, cz_ring + 0.35),
                radius * 0.56, radius * 0.56, segs=24
            )
        # Jagged peeled armor shards & snapped glowing conduits bursting out of the torn dome!
        for si in range(7):
            a_s = math.radians(130.0 + si * 24.0)
            z_s = cz + rng.uniform(-radius * 0.45, radius * 0.45)
            p_in = Vector((cx + math.cos(a_s) * radius * 0.55, cy + math.sin(a_s) * radius * 0.55, z_s))
            p_out = Vector((cx + math.cos(a_s) * radius * 1.18, cy + math.sin(a_s) * radius * 1.18, z_s + rng.uniform(-2.0, 2.5)))
            add_ibeam(bm, girder_idx, p_in, p_out, width=0.75, depth=1.1)
            if si % 2 == 0:
                add_molten_slag_ribbon(
                    bm, molten_idx if si % 4 == 0 else cyan_idx,
                    [p_in.lerp(p_out, 0.55), p_out], rad_xy=0.72, rad_z=0.62, rng=rng
                )
        for pi in range(5):
            a_p = math.radians(145.0 + pi * 28.0)
            p0 = Vector((cx - 1.5, cy - 1.0, cz + rng.uniform(-3.0, 3.0)))
            p1 = Vector((cx + math.cos(a_p) * radius * 0.95, cy + math.sin(a_p) * radius * 0.95, p0.z + rng.uniform(-1.5, 2.0)))
            p2 = p1 + Vector((math.cos(a_p) * 3.8, math.sin(a_p) * 3.8, rng.uniform(-3.8, -1.2)))
            add_bent_pipe(bm, girder_idx if pi % 2 else cyan_idx, [p0, p1, p2], radius=0.42, segs=24)
        # Glowing molten & cyan rim around the dome breach
        if len(hole_ring) >= 3:
            hole_ring.sort(key=lambda v: math.atan2(v.z - cz, v.y - cy))
            add_molten_slag_ribbon(bm, molten_idx, hole_ring, rad_xy=0.88, rad_z=0.75, rng=rng)


def finalize_and_export(bm, mats_list, obj_name, glb_path, uv_scale=0.045):
    box_project_uvs(bm, uv_scale=uv_scale)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(obj_name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()

    obj = bpy.data.objects.new(obj_name, mesh)
    bpy.context.collection.objects.link(obj)
    for m in mats_list:
        obj.data.materials.append(m)

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    tri_cnt = sum(max(1, len(p.vertices) - 2) for p in mesh.polygons)
    bpy.ops.export_scene.gltf(
        filepath=glb_path,
        export_format="GLB",
        use_selection=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_jpeg_quality=88,
        export_yup=True,
    )
    fsize = os.path.getsize(glb_path)
    print(f"EXPORTED {os.path.basename(glb_path)}: tris={tri_cnt}, size={fsize / 1024.0:.1f} KB")
    return tri_cnt, fsize


# ===========================================================================
# 3. Asset 1: Severed ISD-2 Conning Tower (Rogue One Hero Sheared Bridge!)
#    Blender coords: +Z=Dorsal(glTF +Y), -Y=Bow(glTF +Z), +X=Port(glTF +X)
#    Features:
#      - 1 intact + 1 violently torn/sparking geodesic deflector shield dome
#      - Cracked command bridge windows with bent mullions & molten fire glow
#      - 4 heavy turbolaser mounts (port batteries bent & sheared!)
#      - Multi-layered deep neck shear fracture with 3 exposed interior decks,
#        4 severed 24-seg glowing molten elevator shafts, 14 dangling conduits,
#        and incandescent white-gold molten steel cut edges!
# ===========================================================================

def build_severed_bridge(tex_paths):
    clear_scene()
    mats = create_material_suite(tex_paths)
    mlist = [
        mats["hull"], mats["scorch"], mats["girder"], mats["molten"],
        mats["windows"], mats["deck_lights"], mats["gate_burn"]
    ]
    HULL, SCORCH, GIRDER, MOLTEN, WIN, DECK, CYAN = 0, 1, 2, 3, 4, 5, 6
    rng = random.Random(201601)
    bm = bmesh.new()

    # Main T-shaped Imperial Command Bridge Head (Z = +1.5..+14.8m, X = -46..+46m)
    head_bot = [
        (-45.5, -10.0), (-36.0, -17.5), (36.0, -17.5), (45.5, -10.0),
        (45.5, 11.5), (34.0, 18.0), (-34.0, 18.0), (-45.5, 11.5),
    ]
    head_top = [
        (-42.5, -8.5), (-34.0, -15.5), (34.0, -15.5), (42.5, -8.5),
        (42.5, 10.5), (32.0, 16.5), (-32.0, 16.5), (-42.5, 10.5),
    ]
    add_tapered_prism(bm, HULL, head_bot, head_top, 1.5, 14.5, bevel=0.85)

    # Upper stepped armored crown terrace (Z = +14.2..+18.2m)
    crown_b = [(-37.0, -11.5), (37.0, -11.5), (39.0, 10.5), (-39.0, 10.5)]
    crown_t = [(-34.0, -9.5), (34.0, -9.5), (36.0, 9.0), (-36.0, 9.0)]
    add_tapered_prism(bm, HULL, crown_b, crown_t, 14.2, 18.0, bevel=0.55)

    # Forward armored brow overhang & chin glacis framing the cracked panoramic command viewport (-Y!)
    add_beveled_box(bm, HULL, (46.5, 5.4, 3.0), center=(0.0, -17.8, 12.2), rot_deg=(-8, 0, 0), bevel=0.45)
    add_beveled_box(bm, HULL, (26.0, 4.8, 2.8), center=(9.5, -17.4, 5.0), rot_deg=(10, 0, 0), bevel=0.45)
    # Scorched & blasted port chin glacis below cracked bridge windows
    add_beveled_box(bm, SCORCH, (18.5, 4.8, 2.8), center=(-13.0, -17.4, 4.8), rot_deg=(16, -6, 4), bevel=0.45)
    # Recessed glowing panoramic command viewport strip (-Y = bow-facing!)
    add_beveled_box(bm, WIN, (41.0, 1.4, 5.2), center=(0.0, -16.8, 8.6), bevel=0.08, segs=1)
    # Blazing interior fire breach spilling out of cracked port command bridge windows!
    add_molten_slag_ribbon(
        bm, MOLTEN,
        [(-16.5, -17.0, 6.4), (-11.2, -17.6, 8.2), (-6.4, -17.2, 6.2), (-12.5, -18.2, 5.0)],
        rad_xy=1.05, rad_z=0.90, rng=rng
    )
    # 13 armored vertical viewport mullions (port-center mullions snapped & bent outward!)
    for mi in range(-6, 7):
        mx = mi * 3.25
        if -5 <= mi <= -2:
            # Cracked & violently bent broken bridge window mullions!
            add_beveled_box(
                bm, SCORCH, (0.55, 2.6, 3.2),
                center=(mx + rng.uniform(-0.4, 0.4), -18.2, 10.2),
                rot_deg=(rng.uniform(-34, -18), rng.uniform(-16, 16), rng.uniform(-14, 14)),
                bevel=0.08, segs=1
            )
            add_beveled_box(
                bm, GIRDER, (0.55, 2.4, 2.4),
                center=(mx, -18.0, 6.2),
                rot_deg=(rng.uniform(18, 38), rng.uniform(-12, 12), 0),
                bevel=0.08, segs=1
            )
        else:
            add_beveled_box(bm, GIRDER, (0.55, 2.4, 5.6), center=(mx, -17.4, 8.6), bevel=0.08, segs=1)

    # Flank beveled armored wing-cheek sensor pods & secondary bridge slits
    for side in (-1.0, 1.0):
        add_beveled_box(bm, SCORCH if side < 0 else HULL, (16.0, 18.0, 9.0), center=(side * 37.5, -1.5, 8.0), bevel=0.65)
        add_beveled_box(bm, WIN, (12.0, 1.2, 2.2), center=(side * 33.5, -14.8, 8.8), rot_deg=(0, 0, side * 12.0), bevel=0.05, segs=1)
        add_beveled_box(bm, GIRDER, (4.8, 12.0, 5.2), center=(side * 46.2, 1.5, 8.2), bevel=0.35)
        add_beveled_box(bm, HULL, (8.2, 7.5, 3.8), center=(side * 22.0, -15.0, 2.6), bevel=0.40)

    # 4 Detailed Heavy Turbolaser Mounts on bridge shoulders & upper flank shelves (port mounts bent/sheared!)
    add_turbolaser_mount(bm, HULL, SCORCH, GIRDER, MOLTEN, (-38.0, -9.5, 12.6), yaw_deg=18.0, scale=0.82, damaged=True, rng=rng)
    add_turbolaser_mount(bm, HULL, SCORCH, GIRDER, MOLTEN, (-16.5, -12.0, 17.8), yaw_deg=10.0, scale=0.72, damaged=True, rng=rng)
    add_turbolaser_mount(bm, HULL, SCORCH, GIRDER, MOLTEN, (38.0, -9.5, 12.6), yaw_deg=-14.0, scale=0.82, damaged=False, rng=rng)
    add_turbolaser_mount(bm, HULL, SCORCH, GIRDER, MOLTEN, (16.5, -12.0, 17.8), yaw_deg=-8.0, scale=0.72, damaged=False, rng=rng)

    # Twin Geodesic ISD-72x Deflector Shield Generator Domes + Pylons (Starboard INTACT, Port TORN & SPARKING!)
    for side in (-1.0, 1.0):
        px = side * 25.0
        is_torn = (side < 0.0)
        py_b = [
            (px - 7.4, -6.2), (px + 7.4, -6.2), (px + 8.6, 0.0), (px + 7.4, 6.2),
            (px - 7.4, 6.2), (px - 8.6, 0.0)
        ]
        py_t = [
            (px - 5.2, -4.6), (px + 5.2, -4.6), (px + 6.0, 0.0), (px + 5.2, 4.6),
            (px - 5.2, 4.6), (px - 6.0, 0.0)
        ]
        add_tapered_prism(bm, SCORCH if is_torn else HULL, py_b, py_t, 16.5, 22.6, bevel=0.35)
        for ba in (-1.0, 1.0):
            add_beveled_box(bm, SCORCH if is_torn else HULL, (2.0, 8.6, 5.6), center=(px + ba * 6.4, 0.0, 19.6), bevel=0.20)
        add_geodesic_shield_dome(
            bm, HULL, SCORCH, GIRDER, MOLTEN, CYAN,
            (px, 0.0, 29.2), radius=9.4, torn=is_torn, rng=rng
        )

    # Iconic Tall Imperial I-Class Tractor-Beam Targeting Array Tower (rises cleanly above domes!)
    mast_b = [(-4.8, -4.2), (4.8, -4.2), (5.6, 5.0), (-5.6, 5.0)]
    mast_t = [(-2.0, -2.0), (2.0, -2.0), (2.4, 2.4), (-2.4, 2.4)]
    add_tapered_prism(bm, HULL, mast_b, mast_t, 17.2, 38.8, bevel=0.26)
    add_beveled_box(bm, HULL, (22.5, 2.0, 1.8), center=(0.0, 0.5, 36.4), bevel=0.20)
    add_beveled_box(bm, HULL, (13.8, 1.6, 1.4), center=(0.0, 0.5, 31.8), bevel=0.16)
    add_beveled_box(bm, GIRDER, (8.6, 3.0, 2.2), center=(0.0, 0.2, 39.8), bevel=0.20)
    for sx in (-10.4, -5.8, 5.8, 10.4):
        add_beveled_box(bm, HULL, (0.95, 2.8, 3.8), center=(sx, 0.5, 36.4), bevel=0.10)

    # Dense dorsal & aft Imperial Kuat armor greebles, cooling vents, and hatches
    for gx in (-28, -16, -8, 8, 16, 28):
        add_beveled_box(bm, HULL, (5.2, 6.4, 2.2), center=(gx, 10.5, 17.5), bevel=0.25)
        add_beveled_box(bm, GIRDER, (3.8, 3.2, 4.2), center=(gx * 0.9, 16.5, 9.5), bevel=0.20)
    for gi in range(20):
        gx = rng.uniform(-34.0, 34.0)
        gy = rng.uniform(-11.0, 14.0)
        if abs(abs(gx) - 25.0) < 9.8 or abs(gx) < 7.2:
            continue
        add_beveled_box(
            bm, HULL if gi % 3 else GIRDER,
            (rng.uniform(2.8, 6.2), rng.uniform(3.0, 6.8), rng.uniform(1.4, 3.4)),
            center=(gx, gy, 18.4), bevel=0.18, segs=1
        )
    for ri in range(-4, 5):
        add_beveled_box(bm, GIRDER, (3.4, 4.4, 8.8), center=(ri * 5.2, 17.8, 7.6), bevel=0.18, segs=1)

    # =========================================================================
    # HERO MULTI-LAYERED SEVERED BRIDGE NECK (Z = +2.4 down to -21.0m!)
    # =========================================================================
    neck_top = [(-18.0, -12.8), (18.0, -12.8), (20.0, 14.8), (-20.0, 14.8)]
    neck_mid = [(-16.4, -11.8), (16.4, -11.8), (18.6, 14.0), (-18.6, 14.0)]
    add_tapered_prism(bm, SCORCH, neck_mid, neck_top, -6.2, 2.4, bevel=0.45)

    def shear_z(x, y):
        return -12.2 + x * 0.18 + y * 0.08 + math.sin(x * 0.26 + y * 0.22) * 1.6

    # 3 Stacked Exposed Interior Neck Deck Floors + Lit Corridor Bulkhead Strips!
    for d_idx, dz in enumerate([-5.0, -8.2, -11.4]):
        dw = 29.0 - d_idx * 4.2
        dl = 22.0 - d_idx * 2.8
        add_jagged_plate(
            bm, GIRDER, dw, dl, 1.15,
            center=(0.0, 0.8, dz), rot_deg=(4.5, -9.0, rng.uniform(-5, 5)),
            rng=rng, jag_amp=2.6, curl_deg=0.0
        )
        # Glowing cyan/amber interior corridor walls tucked inside the open severed neck!
        add_beveled_box(
            bm, DECK, (dw * 0.72, 1.2, 2.2),
            center=(0.0, -dl * 0.32, dz + 1.4), rot_deg=(0, 0, rng.uniform(-6, 6)), bevel=0.08, segs=1
        )
        add_beveled_box(
            bm, DECK, (1.2, dl * 0.65, 2.2),
            center=(rng.choice([-5.5, 5.5]), 0.8, dz + 1.4), bevel=0.08, segs=1
        )

    # 4 EXPOSED SEVERED TURBOLIFT / ELEVATOR SHAFTS (24-seg flanged tubes + glowing molten cut rings!)
    lift_xy = [(-6.8, -3.6), (6.8, -3.6), (-5.8, 5.2), (5.8, 5.2)]
    for lx, ly in lift_xy:
        z_end = shear_z(lx, ly) - rng.uniform(2.2, 5.4)
        bend_dx = rng.uniform(1.8, 4.4)
        p_hi = (lx, ly, -2.5)
        p_lo = (lx + bend_dx, ly + rng.uniform(-1.5, 1.5), z_end)
        add_cylinder_24(bm, GIRDER, p_hi, p_lo, 2.45, 2.30, segs=24, bevel_ends=True)
        # Flanged shaft guide collars along the exposed elevator tube
        p_mid = Vector(p_hi).lerp(Vector(p_lo), 0.48)
        add_cylinder_24(bm, SCORCH, p_mid - Vector((0, 0, 0.65)), p_mid + Vector((0, 0, 0.65)), 2.95, 2.95, segs=24, bevel_ends=True)
        # Blazing white-gold molten steel cut ring around the sheared elevator shaft bottom!
        ring_pts = []
        for s in range(10):
            ang = s * math.tau / 9.0
            ring_pts.append((p_lo[0] + math.cos(ang) * 2.35, p_lo[1] + math.sin(ang) * 2.35, p_lo[2] + rng.uniform(-0.4, 0.5)))
        add_molten_slag_ribbon(bm, MOLTEN, ring_pts, rad_xy=0.95, rad_z=0.85, rng=rng)

    # 18 jagged, bent, carbon-scorched armor plates ringing the severed neck!
    n_peel = 18
    shear_ring_pts = []
    for i in range(n_peel):
        ang = i * math.tau / n_peel
        rx = 16.8 * math.cos(ang)
        ry = 13.0 * math.sin(ang) + 1.0
        zc = shear_z(rx, ry)
        shear_ring_pts.append((rx, ry, zc))
        flare = rng.uniform(18.0, 48.0)
        yaw_d = math.degrees(ang) + 90.0
        add_jagged_plate(
            bm, SCORCH if (i % 3 != 0) else HULL,
            width=rng.uniform(7.2, 11.2), length=rng.uniform(7.5, 13.0), thick=1.35,
            center=(rx * 1.06, ry * 1.06, zc + 2.2),
            rot_deg=(90.0 - flare, rng.uniform(-12, 12), yaw_d),
            rng=rng, jag_amp=2.4, curl_deg=rng.uniform(16.0, 38.0)
        )

    # 20 exposed snapped & twisted heavy steel I-beam columns dangling below the shear cut!
    for ci in range(20):
        ang = ci * math.tau / 20.0 + rng.uniform(-0.08, 0.08)
        rad = rng.uniform(0.32, 0.94)
        bx = 14.8 * rad * math.cos(ang)
        by = 11.4 * rad * math.sin(ang) + 1.0
        z_top = -3.8
        z_bot = shear_z(bx, by) - rng.uniform(3.0, 8.6)
        bend_x = rng.uniform(2.8, 8.8)
        bend_y = rng.uniform(-3.2, 3.2)
        add_ibeam(bm, GIRDER, (bx, by, z_top), (bx + bend_x, by + bend_y, z_bot), width=1.4, depth=2.1)
        if ci % 2 == 0:
            add_molten_slag_ribbon(
                bm, MOLTEN,
                [(bx + bend_x * 0.72, by + bend_y * 0.72, z_bot + 1.8),
                 (bx + bend_x * 0.92, by + bend_y * 0.92, z_bot + 0.6),
                 (bx + bend_x, by + bend_y, z_bot)],
                rad_xy=1.15, rad_z=1.05, rng=rng
            )

    # 14 Dangling 24-Segment Curved Conduit & Coolant Pipes spilling from the torn neck!
    for pi in range(14):
        ang = pi * math.tau / 14.0 + rng.uniform(-0.15, 0.15)
        rad = rng.uniform(0.40, 0.88)
        px = 13.5 * rad * math.cos(ang)
        py = 10.5 * rad * math.sin(ang) + 1.0
        zc = shear_z(px, py)
        p0 = (px, py, -4.5)
        p1 = (px + rng.uniform(0.8, 3.2), py + rng.uniform(-1.5, 1.5), zc - 1.2)
        p2 = (p1[0] + rng.uniform(1.6, 5.2), p1[1] + rng.uniform(-2.6, 2.6), zc - rng.uniform(4.2, 8.2))
        p3 = (p2[0] + rng.uniform(-1.5, 3.0), p2[1] + rng.uniform(-2.2, 2.2), p2[2] - rng.uniform(1.8, 4.0))
        add_bent_pipe(
            bm, GIRDER if (pi % 4 != 0) else CYAN,
            [p0, p1, p2, p3], radius=rng.uniform(0.42, 0.72), segs=24, flange_mat_idx=SCORCH
        )

    # Continuous searing incandescent white-gold molten steel cut rim encircling the torn neck!
    closed_ring = shear_ring_pts + [shear_ring_pts[0]]
    sub_ring = []
    for i in range(len(closed_ring) - 1):
        p0 = Vector(closed_ring[i])
        p1 = Vector(closed_ring[i + 1])
        sub_ring.append(p0)
        mid = p0.lerp(p1, 0.5) + Vector((rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0), rng.uniform(-1.2, 1.0)))
        sub_ring.append(mid)
    sub_ring.append(Vector(closed_ring[0]))
    add_molten_slag_ribbon(bm, MOLTEN, sub_ring, rad_xy=1.95, rad_z=1.55, rng=rng)

    # Deep interior furnace glow veins across the sheared deck bulkheads
    for fi in range(5):
        fy = -8.2 + fi * 4.2
        pts = [
            (-12.5, fy, shear_z(-12.5, fy) + 1.4),
            (-4.0, fy + rng.uniform(-1.5, 1.5), shear_z(-4.0, fy) + 2.0),
            (4.5, fy + rng.uniform(-1.5, 1.5), shear_z(4.5, fy) + 1.6),
            (12.5, fy, shear_z(12.5, fy) + 1.2),
        ]
        add_molten_slag_ribbon(bm, MOLTEN, pts, rad_xy=1.45, rad_z=1.20, rng=rng)

    glb_p = os.path.join(ENV_OUT, "scarif_isd_severed_bridge_aaa.glb")
    return finalize_and_export(bm, mlist, "ISD_Severed_Bridge_AAA", glb_p, uv_scale=0.032)


# ===========================================================================
# 4. Asset 2: Deep Cavernous Multi-Deck Torn Hull Breach (ISD-1 & ISD-2!)
#    Built along Blender Y (glTF Z): length ~128m, width ~58m, depth ~32m
#    Features:
#      - 4 stacked exposed multi-deck interior floors & fractured bulkheads
#      - Glowing cyan/amber interior corridor deck lights (instant huge scale!)
#      - 26 bent structural I-beam hull ribs + 16 dangling 24-seg conduit pipes
#      - Heavily carbon-blast scorched torn armor lips + Kuat outer collar
#      - Razor-sharp incandescent white-gold molten steel cut edges!
# ===========================================================================

def build_hull_gash(tex_paths):
    clear_scene()
    mats = create_material_suite(tex_paths)
    mlist = [mats["hull"], mats["scorch"], mats["girder"], mats["molten"], mats["deck_lights"]]
    HULL, SCORCH, GIRDER, MOLTEN, DECK = 0, 1, 2, 3, 4
    rng = random.Random(201602)
    bm = bmesh.new()

    length = 128.0
    n_seg = 16

    # Deep cavernous recessed interior cradle box & 4 stacked exposed interior deck floors!
    add_beveled_box(bm, GIRDER, (24.0, length * 0.90, 3.2), center=(0.0, 0.0, -13.2), bevel=0.35, segs=1)
    deck_zs = [-10.8, -6.2, -1.6, 2.8]
    for di, dz in enumerate(deck_zs):
        w_deck = 14.5 + di * 5.6
        l_deck = length * (0.88 - di * 0.04)
        # Split left & right torn cutaway ledges so the center plunges DEEP down to the keel!
        if di >= 2:
            for side in (-1.0, 1.0):
                add_jagged_plate(
                    bm, GIRDER if di == 2 else SCORCH,
                    width=w_deck * 0.42, length=l_deck, thick=1.35,
                    center=(side * (w_deck * 0.34), 0.0, dz),
                    rot_deg=(0.0, side * rng.uniform(-6, 10), 0.0),
                    rng=rng, jag_amp=2.6, curl_deg=0.0
                )
        else:
            add_jagged_plate(
                bm, GIRDER,
                width=w_deck, length=l_deck, thick=1.45,
                center=(0.0, 0.0, dz), rot_deg=(0.0, 0.0, 0.0),
                rng=rng, jag_amp=2.6, curl_deg=0.0
            )

    # 16 Fractured Interior Transverse Bulkhead Walls + Glowing Cyan/Amber Deck Corridor Lights!
    for bi in range(14):
        u = (bi + 0.5) / 14.0 - 0.5
        py = u * length * 0.84
        taper = math.sin((u + 0.5) * math.pi) ** 0.55
        hw = 5.5 + 14.5 * taper
        # Transverse bulkhead rib dividing interior compartments
        add_beveled_box(
            bm, GIRDER, (hw * 1.45, 1.4, 9.5 * (0.65 + 0.35 * taper)),
            center=(rng.uniform(-1.5, 1.5), py, -5.5 + taper * 1.5),
            rot_deg=(rng.uniform(-6, 6), rng.uniform(-8, 8), rng.uniform(-5, 5)),
            bevel=0.18, segs=1
        )
        # Glowing exposed interior corridor light panels lining BOTH inner canyon walls!
        for side in (-1.0, 1.0):
            add_beveled_box(
                bm, DECK, (1.1, rng.uniform(5.5, 8.2), rng.uniform(2.6, 4.4)),
                center=(side * (hw * 0.72), py, -2.5 + (bi % 2) * 3.2),
                rot_deg=(0.0, side * 12.0, 0.0), bevel=0.08, segs=1
            )

    # Massive curled, jagged, carbon-scorched inner armor lips + crisp Kuat Aztek outer collar!
    lip_pts_l = []
    lip_pts_r = []
    spine_pts = []
    for i in range(n_seg):
        u = i / float(n_seg - 1) - 0.5
        py = u * length
        taper = math.sin((u + 0.5) * math.pi) ** 0.55
        half_w = 6.2 + 16.5 * taper
        lip_z = 4.2 + 11.8 * taper + rng.uniform(-1.6, 2.0)
        spine_pts.append((rng.uniform(-2.0, 2.0), py, -8.5 + taper * 2.8 + rng.uniform(-1.2, 1.4)))
        lip_pts_l.append((-half_w, py, lip_z))
        lip_pts_r.append((half_w, py, lip_z))

        for side in (-1.0, 1.0):
            # Inner violently upturned heavily carbon-blast scorched armor slab
            roll_a = side * rng.uniform(36.0, 66.0)
            pitch_a = rng.uniform(-14.0, 14.0)
            yaw_a = side * rng.uniform(-16.0, 16.0)
            add_jagged_plate(
                bm, SCORCH,
                width=rng.uniform(11.5, 18.5) * (0.55 + 0.55 * taper),
                length=rng.uniform(10.0, 15.5),
                thick=rng.uniform(1.6, 2.5),
                center=(side * (half_w + 3.2 * taper), py, lip_z * 0.72),
                rot_deg=(pitch_a, roll_a, yaw_a),
                rng=rng, jag_amp=3.0, curl_deg=rng.uniform(22.0, 46.0)
            )
            # Mid carbon-to-Kuat transition stepped hull armor plate
            add_beveled_box(
                bm, SCORCH if (i % 2 == 0) else HULL,
                (rng.uniform(9.0, 14.5) * (0.5 + 0.5 * taper), rng.uniform(9.5, 14.5), rng.uniform(2.2, 3.8)),
                center=(side * (half_w + 9.8 * taper), py, rng.uniform(-1.2, 3.2)),
                rot_deg=(rng.uniform(-8, 8), side * rng.uniform(14, 28), rng.uniform(-8, 8)),
                bevel=0.42, segs=1
            )
            # Outer crisp Kuat Drive Yards Aztek hull skirt blending cleanly into the Star Destroyer!
            add_beveled_box(
                bm, HULL,
                (rng.uniform(7.5, 12.0) * (0.45 + 0.55 * taper), rng.uniform(10.0, 14.5), rng.uniform(1.8, 2.8)),
                center=(side * (half_w + 15.5 * taper), py, rng.uniform(-2.6, 0.8)),
                rot_deg=(rng.uniform(-4, 4), side * rng.uniform(6, 16), 0.0),
                bevel=0.35, segs=1
            )

    # 24 exposed arched & snapped heavy steel H/I-beam structural hull ribs spanning the chasm!
    for ri in range(24):
        u = (ri + 0.5) / 24.0 - 0.5
        py = u * length * 0.92
        taper = math.sin((u + 0.5) * math.pi) ** 0.55
        hw = 6.0 + 15.5 * taper
        for side in (-1.0, 1.0):
            p0 = (side * hw * 0.14, py, -10.5)
            p_mid = (side * hw * 0.82, py + rng.uniform(-2.0, 2.0), 2.5 + 5.2 * taper)
            p_tip = (side * (hw * 0.54 + rng.uniform(-3.0, 5.5)), py + rng.uniform(-3.8, 3.8), 10.5 + 7.2 * taper)
            add_ibeam(bm, GIRDER, p0, p_mid, width=1.55, depth=2.35)
            add_ibeam(bm, GIRDER, p_mid, p_tip, width=1.28, depth=1.95)
            if ri % 3 == 0:
                add_molten_slag_ribbon(
                    bm, MOLTEN,
                    [Vector(p_mid).lerp(Vector(p_tip), 0.65), Vector(p_tip)],
                    rad_xy=1.22, rad_z=1.12, rng=rng
                )

    # 16 Dangling 24-Segment Broken Conduit & Coolant Pipe Bundles spilling out of interior decks!
    for pi in range(16):
        u = (pi + 0.5) / 16.0 - 0.5
        py = u * length * 0.80
        taper = math.sin((u + 0.5) * math.pi) ** 0.55
        side = -1.0 if (pi % 2 == 0) else 1.0
        hw = 5.5 + 13.5 * taper
        p0 = (side * hw * 0.88, py, -1.5 + rng.uniform(-3.0, 3.0))
        p1 = (side * hw * 0.52, py + rng.uniform(-2.5, 2.5), p0[2] + rng.uniform(1.0, 3.8))
        p2 = (side * hw * 0.24, py + rng.uniform(-4.0, 4.0), p1[2] - rng.uniform(2.5, 5.5))
        p3 = (side * hw * 0.10 + rng.uniform(-2.0, 2.0), py + rng.uniform(-5.0, 5.0), p2[2] - rng.uniform(2.0, 4.0))
        add_bent_pipe(
            bm, GIRDER, [p0, p1, p2, p3],
            radius=rng.uniform(0.55, 0.92), segs=24, flange_mat_idx=SCORCH
        )

    # Buckled longitudinal keel girders deep inside the torn cavern
    for gx in (-6.0, 0.0, 6.0):
        pts_k = []
        for k in range(8):
            ku = k / 7.0 - 0.5
            pts_k.append((gx + rng.uniform(-1.8, 1.8), ku * length * 0.86, -7.8 + rng.uniform(-2.2, 3.8)))
        for k in range(len(pts_k) - 1):
            add_ibeam(bm, GIRDER, pts_k[k], pts_k[k + 1], width=1.45, depth=2.25)

    # INCANDESCENT WHITE-GOLD MOLTEN SHEAR KEEL SPINE + RAZOR-SHARP TORN MOLTEN LIPS!
    add_molten_slag_ribbon(bm, MOLTEN, spine_pts, rad_xy=3.4, rad_z=2.2, rng=rng)
    add_molten_slag_ribbon(bm, MOLTEN, lip_pts_l, rad_xy=1.55, rad_z=1.28, rng=rng)
    add_molten_slag_ribbon(bm, MOLTEN, lip_pts_r, rad_xy=1.55, rad_z=1.28, rng=rng)

    # Transverse incandescent molten fissures glowing across fractured deck edges
    for bi in range(10):
        u = (bi + 0.5) / 10.0 - 0.5
        py = u * length * 0.82
        taper = math.sin((u + 0.5) * math.pi) ** 0.55
        hw = 4.8 + 11.8 * taper
        add_molten_slag_ribbon(
            bm, MOLTEN,
            [(-hw, py, 3.0 + 4.8 * taper),
             (rng.uniform(-2.2, 2.2), py + rng.uniform(-2.6, 2.6), -4.5 + 2.2 * taper),
             (hw, py, 3.0 + 4.8 * taper)],
            rad_xy=1.18, rad_z=0.95, rng=rng
        )

    glb_p = os.path.join(ENV_OUT, "scarif_isd_hull_gash_aaa.glb")
    return finalize_and_export(bm, mlist, "ISD_Molten_Hull_Gash_AAA", glb_p, uv_scale=0.028)


# ===========================================================================
# 5. Asset 3: Shattered ISD Wedge Hull Armor Slab (High-Detail Shrapnel!)
# ===========================================================================

def build_hull_slab(tex_paths):
    clear_scene()
    mats = create_material_suite(tex_paths)
    mlist = [mats["hull"], mats["scorch"], mats["girder"], mats["molten"], mats["deck_lights"]]
    HULL, SCORCH, GIRDER, MOLTEN, DECK = 0, 1, 2, 3, 4
    rng = random.Random(201603)
    bm = bmesh.new()

    # Tapered triangular beveled Kuat Star Destroyer armor slab (46m x 34m x 9m)
    bot = [(-22.0, -16.0), (24.0, -12.0), (14.0, 18.0), (-16.0, 14.0), (-24.0, 2.0)]
    top = [(-20.0, -14.5), (22.0, -10.5), (12.5, 16.5), (-14.5, 12.5), (-22.0, 1.5)]
    add_tapered_prism(bm, HULL, bot, top, 0.0, 4.2, bevel=0.55)

    # Stepped upper Aztek armor tier & dorsal trench greebles + lit interior corridor slit
    t_bot = [(-14.0, -9.0), (13.0, -7.0), (7.5, 10.5), (-10.5, 8.5)]
    t_top = [(-12.5, -7.8), (11.5, -6.0), (6.5, 9.2), (-9.2, 7.2)]
    add_tapered_prism(bm, HULL, t_bot, t_top, 4.0, 6.8, bevel=0.40)
    add_beveled_box(bm, DECK, (15.0, 1.1, 1.8), center=(-1.0, -14.2, 2.2), bevel=0.06, segs=1)
    for gi in range(12):
        add_beveled_box(
            bm, HULL if gi % 3 else GIRDER,
            (rng.uniform(2.6, 5.8), rng.uniform(2.6, 5.2), rng.uniform(1.2, 2.6)),
            center=(rng.uniform(-11, 10), rng.uniform(-7, 8), 7.2),
            rot_deg=(0, 0, rng.uniform(-15, 15)), bevel=0.18, segs=1
        )

    # Dark charred interior bulkhead backing plate + uneven snapped I-beam ribs & dangling 24-seg pipes underneath
    add_jagged_plate(
        bm, GIRDER, 34.0, 26.0, 1.4,
        center=(-1.5, 0.0, -0.9), rot_deg=(0.0, 0.0, 4.0),
        rng=rng, jag_amp=2.6, curl_deg=0.0
    )
    for ri in range(-2, 3):
        rx = ri * 6.8 + rng.uniform(-1.4, 1.4)
        y_end = rng.uniform(8.0, 20.5)
        add_ibeam(
            bm, GIRDER,
            (rx, rng.uniform(-14.0, -8.0), -2.4),
            (rx + rng.uniform(-2.8, 2.8), y_end, -2.8 + rng.uniform(-1.2, 0.8)),
            width=1.35, depth=2.1
        )
    for ci in (-6.5, 4.2):
        add_ibeam(
            bm, GIRDER,
            (rng.uniform(-18.0, -12.0), ci, -1.8),
            (rng.uniform(11.0, 19.0), ci + rng.uniform(-2.5, 2.5), -2.2),
            width=1.1, depth=1.7
        )
    for pi in range(6):
        px = -12.0 + pi * 5.2
        add_bent_pipe(
            bm, GIRDER,
            [(px, 10.0, -1.8), (px + rng.uniform(-1.5, 1.5), 16.5, -2.4), (px + rng.uniform(-2.5, 2.5), 21.0, -4.8)],
            radius=0.55, segs=24, flange_mat_idx=SCORCH
        )

    # Curled carbon-scorched torn armor edge flaps & tight incandescent white-gold molten fracture seam!
    for fi in range(6):
        fx = -15.0 + fi * 6.4
        add_jagged_plate(
            bm, SCORCH, 8.2, 9.2, 1.4,
            center=(fx, 15.2, 1.5), rot_deg=(rng.uniform(18, 42), rng.uniform(-12, 12), rng.uniform(-12, 12)),
            rng=rng, jag_amp=2.2, curl_deg=26.0
        )
    melt_pts = [
        (-16.5, 13.4, 1.6), (-8.5, 15.0, 1.8), (0.5, 16.2, 1.5),
        (9.5, 16.8, 1.9), (15.5, 11.2, 1.3), (21.5, -2.0, 1.4), (22.5, -11.5, 1.1)
    ]
    add_molten_slag_ribbon(bm, MOLTEN, melt_pts, rad_xy=0.78, rad_z=0.66, rng=rng)

    glb_p = os.path.join(ENV_OUT, "scarif_isd_hull_slab_aaa.glb")
    return finalize_and_export(bm, mlist, "ISD_Hull_Slab_Debris_AAA", glb_p, uv_scale=0.038)


# ===========================================================================
# 6. Asset 4: Ruptured Multi-Deck Superstructure & Bent Turbolaser Wreck
# ===========================================================================

def build_girder_wreck(tex_paths):
    clear_scene()
    mats = create_material_suite(tex_paths)
    mlist = [mats["hull"], mats["scorch"], mats["girder"], mats["molten"], mats["deck_lights"]]
    HULL, SCORCH, GIRDER, MOLTEN, DECK = 0, 1, 2, 3, 4
    rng = random.Random(201604)
    bm = bmesh.new()

    # Shattered 2-deck structural deck framework + glowing interior corridor bulkhead strip
    add_jagged_plate(bm, SCORCH, 32.0, 28.0, 2.0, (0, 0, -4.0), (5, -8, 12), rng, jag_amp=2.8, curl_deg=12.0)
    add_jagged_plate(bm, HULL, 28.0, 24.0, 2.2, (1.5, -1.0, 4.0), (-4, 6, -8), rng, jag_amp=2.5, curl_deg=16.0)
    add_beveled_box(bm, DECK, (16.5, 1.4, 4.4), center=(0.5, -4.5, 0.2), rot_deg=(0, 0, -8), bevel=0.10, segs=1)

    # Buckled structural frame columns, cross trusses & 24-seg dangling conduit pipes
    corners = [(-11, -10), (11, -10), (12, 10), (-11, 9), (0, -11), (0, 10)]
    for cx, cy in corners:
        add_ibeam(
            bm, GIRDER,
            (cx, cy, -9.5 + rng.uniform(-3, 2)),
            (cx + rng.uniform(-3.5, 3.5), cy + rng.uniform(-3.5, 3.5), 9.5 + rng.uniform(-2, 5)),
            width=1.4, depth=2.2
        )
    for k in range(8):
        add_ibeam(
            bm, GIRDER,
            (rng.uniform(-14, 14), rng.uniform(-12, 12), rng.uniform(-6, 5)),
            (rng.uniform(-16, 16), rng.uniform(-14, 14), rng.uniform(-6, 8)),
            width=1.1, depth=1.7
        )
    for pi in range(6):
        px = -9.0 + pi * 3.8
        add_bent_pipe(
            bm, GIRDER,
            [(px, -6.0, -2.5), (px + rng.uniform(-1.5, 1.5), -12.5, -3.5), (px + rng.uniform(-2.2, 2.2), -16.8, -6.5)],
            radius=0.52, segs=24, flange_mat_idx=SCORCH
        )

    # Hero Ruptured Heavy Twin Turbolaser Mount (24-seg bent & molten-sheared barrels!)
    add_turbolaser_mount(bm, HULL, SCORCH, GIRDER, MOLTEN, (0.5, 0.5, 5.0), yaw_deg=14.0, scale=2.15, damaged=True, rng=rng)

    # Tight molten fracture seams hugging the torn deck edges
    add_molten_slag_ribbon(
        bm, MOLTEN,
        [(-12.5, -10.5, -3.4), (-5.0, -12.2, -3.0), (4.5, -11.4, -3.4), (12.0, -9.2, -3.2)],
        rad_xy=1.08, rad_z=0.86, rng=rng
    )
    add_molten_slag_ribbon(
        bm, MOLTEN,
        [(-11.5, 9.6, 4.2), (-2.5, 11.2, 4.0), (7.5, 9.8, 4.3)],
        rad_xy=1.02, rad_z=0.82, rng=rng
    )

    glb_p = os.path.join(ENV_OUT, "scarif_isd_girder_wreck_aaa.glb")
    return finalize_and_export(bm, mlist, "ISD_Girder_Wreck_Debris_AAA", glb_p, uv_scale=0.040)


# ===========================================================================
# 7. Asset 5: Buckled Shattered Scarif Orbital Shield Gate Armored Ring Arc
#    Massive ~52-degree buckled armored orbital ring segment with:
#      - Visible mid-arc structural buckle & scorched multi-tier armor decks
#      - Dual exposed 24-seg glowing blue-white energy conduit pipelines!
#      - 3 sparking inward-facing Shield Deflector Emitter Pylons (24-seg dishes!)
#      - Open-lattice Warren cross-trusses & 24-seg docking spire needles
#      - Molten white-gold + electric blue-white jagged fracture faces!
# ===========================================================================

def build_gate_arc(tex_paths):
    clear_scene()
    mats = create_material_suite(tex_paths)
    mlist = [mats["hull"], mats["scorch"], mats["girder"], mats["gate_burn"], mats["molten"]]
    HULL, SCORCH, GIRDER, GATE_BURN, MOLTEN = 0, 1, 2, 3, 4
    rng = random.Random(201605)
    bm = bmesh.new()

    r_in = 148.0
    r_out = 222.0
    r_mid = 0.5 * (r_in + r_out)
    arc_half = math.radians(26.0)  # 52-degree monumental armored orbital arc!
    n_arc = 16

    def arc_pt(radius, theta, z=0.0):
        # Introduce a dramatic mid-arc structural buckle kink (slight Z heave + inward pinch near ends)
        u_end = abs(theta) / arc_half
        buckle_z = (u_end * u_end) * 9.5 * (1.0 if theta >= 0.0 else -0.75)
        buckle_r = -(u_end * u_end) * 4.5
        rr = radius + buckle_r
        return Vector((math.sin(theta) * rr, math.cos(theta) * rr - r_mid, z + buckle_z))

    # Multi-tiered beveled inner emitter collar rail, scorched upper armor & outer armored ring rim
    for rail_r, rail_w, rail_h, mat_i, z_off in [
        (r_in, 12.5, 17.5, HULL, 0.0),
        (r_in + 8.5, 6.5, 22.5, GIRDER, 0.0),
        (r_out, 16.5, 15.0, HULL, 0.0),
        (r_out - 10.0, 8.5, 19.5, SCORCH, 0.0),
        (r_mid + 12.0, 11.0, 6.5, SCORCH, -6.5),
    ]:
        for i in range(n_arc):
            t0 = -arc_half + (2.0 * arc_half) * (i / float(n_arc))
            t1 = -arc_half + (2.0 * arc_half) * ((i + 1) / float(n_arc))
            tm = 0.5 * (t0 + t1)
            p0 = arc_pt(rail_r, t0, z_off)
            p1 = arc_pt(rail_r, t1, z_off)
            seg_len = (p1 - p0).length * 1.04
            mid = 0.5 * (p0 + p1)
            end_bend = rng.uniform(-10.0, 10.0) if (i == 0 or i == n_arc - 1) else 0.0
            add_beveled_box(
                bm, mat_i,
                (seg_len, rail_w, rail_h),
                center=(mid.x, mid.y, mid.z + end_bend * 0.25),
                rot_deg=(end_bend, rng.uniform(-2.5, 2.5), -math.degrees(tm)),
                bevel=0.65, segs=1
            )

    # DUAL EXPOSED GLOWING BLUE-WHITE ENERGY CONDUIT PIPELINES (24-seg curved plasma trunks!)
    for c_r, c_z, c_rad in [(r_in + 16.0, 2.5, 2.8), (r_mid - 4.0, -1.5, 3.2)]:
        conduit_pts = []
        for i in range(n_arc + 3):
            u = i / float(n_arc + 2)
            th = -arc_half * 1.08 + (2.16 * arc_half) * u
            pt = arc_pt(c_r, th, c_z)
            if i == 0 or i == n_arc + 2:
                # Snapped conduit ends flaring violently outward past the break!
                pt += Vector((rng.uniform(-4, 4), rng.uniform(-4, 4), rng.uniform(3.5, 9.5)))
            conduit_pts.append(pt)
        add_bent_pipe(bm, GATE_BURN, conduit_pts, radius=c_rad, segs=24, flange_mat_idx=GIRDER)

    # 3 SPARKING RADIAL SHIELD DEFLECTOR EMITTER PYLONS projecting inward toward the aperture!
    for p_ang in (-0.58 * arc_half, 0.0, 0.58 * arc_half):
        p_root = arc_pt(r_in - 2.0, p_ang, 0.0)
        p_dish = arc_pt(r_in - 24.0, p_ang, 1.2)
        p_tip = arc_pt(r_in - 31.0, p_ang, 1.5)
        # Beveled armored emitter pylon body & flanking radiator fins
        add_beveled_box(
            bm, HULL, (13.5, 24.0, 11.5),
            center=p_root.lerp(p_dish, 0.45),
            rot_deg=(0, 0, -math.degrees(p_ang)), bevel=0.50, segs=2
        )
        for side_f in (-1.0, 1.0):
            add_beveled_box(
                bm, SCORCH, (3.2, 20.0, 16.5),
                center=arc_pt(r_in - 10.0, p_ang + side_f * 0.038, 0.0),
                rot_deg=(0, 0, -math.degrees(p_ang)), bevel=0.28, segs=1
            )
        # 24-segment circular deflector emitter dish & glowing overloaded blue-white plasma core!
        add_cylinder_24(bm, GIRDER, p_root.lerp(p_dish, 0.65), p_dish, 7.2, 9.4, segs=24, bevel_ends=True)
        add_cylinder_24(bm, GATE_BURN, p_dish, p_tip, 6.2, 2.4, segs=24, bevel_ends=False)
        # Jagged cyan-white plasma overload arcs radiating off the emitter dish rim
        for ar in range(3):
            p_a = p_tip + Vector((rng.uniform(-6, 6), rng.uniform(-6, 6), rng.uniform(-5, 6)))
            add_molten_slag_ribbon(bm, GATE_BURN, [p_dish, p_tip, p_a], rad_xy=1.35, rad_z=1.15, rng=rng)

    # Iconic Scarif Shield Gate radial & diagonal open-lattice Warren cross-trusses!
    n_truss = 12
    for i in range(n_truss + 1):
        t_cur = -arc_half * 0.96 + (1.92 * arc_half) * (i / float(n_truss))
        p_in_u = arc_pt(r_in + 4.0, t_cur, 6.0)
        p_in_d = arc_pt(r_in + 4.0, t_cur, -6.0)
        p_out_u = arc_pt(r_out - 4.0, t_cur, 5.0)
        p_out_d = arc_pt(r_out - 4.0, t_cur, -5.0)
        add_ibeam(bm, GIRDER, p_in_u, p_out_u, width=2.5, depth=3.4)
        add_ibeam(bm, GIRDER, p_in_d, p_out_d, width=2.5, depth=3.4)
        if i < n_truss:
            t_nxt = -arc_half * 0.96 + (1.92 * arc_half) * ((i + 1) / float(n_truss))
            p_nx_out_u = arc_pt(r_out - 4.0, t_nxt, 5.0)
            p_nx_in_d = arc_pt(r_in + 4.0, t_nxt, -6.0)
            add_ibeam(bm, HULL, p_in_u, p_nx_out_u, width=2.2, depth=2.9)
            add_ibeam(bm, GIRDER, p_out_d, p_nx_in_d, width=2.0, depth=2.7)
            if i % 2 == 0:
                tm = 0.5 * (t_cur + t_nxt)
                pm = arc_pt(r_mid, tm, 2.4)
                add_beveled_box(bm, HULL, (18.5, 28.0, 9.0), center=pm, rot_deg=(0, 0, -math.degrees(tm)), bevel=0.55)
                add_beveled_box(bm, GIRDER, (12.5, 17.0, 4.2), center=arc_pt(r_mid, tm, 8.2), rot_deg=(0, 0, -math.degrees(tm)), bevel=0.30)

    # Outer perimeter Shield Gate 24-segment tapered docking spire antennas!
    for s_ang in (-0.56 * arc_half, 0.0, 0.56 * arc_half):
        p_base = arc_pt(r_out + 4.0, s_ang, 1.5)
        p_tip = arc_pt(r_out + 54.0, s_ang, 3.0 + rng.uniform(-4.0, 4.0))
        add_cylinder_24(bm, HULL, p_base, p_tip, 2.4, 0.55, segs=24, bevel_ends=True)
        add_beveled_box(bm, HULL, (10.0, 17.0, 8.0), center=arc_pt(r_out + 8.0, s_ang, 1.5), rot_deg=(0, 0, -math.degrees(s_ang)), bevel=0.42)
        # Antenna cross-ribs along the docking needle
        for k_ring in (0.32, 0.56, 0.78):
            pr = p_base.lerp(p_tip, k_ring)
            add_beveled_box(bm, GIRDER, (7.5 * (1.1 - k_ring), 1.8, 1.8), center=pr, rot_deg=(0, 0, -math.degrees(s_ang)), bevel=0.14, segs=1)

    # Jagged sheared ring break ends with blazing white-gold molten steel + cyan plasma fracture faces!
    for side in (-1.0, 1.0):
        t_end = side * arc_half
        burn_pts = []
        molten_pts = []
        for k in range(7):
            rr = r_in + (r_out - r_in) * (k / 6.0)
            pe = arc_pt(rr, t_end, rng.uniform(-5.5, 5.5))
            burn_pts.append(pe)
            molten_pts.append(pe + Vector((0, 0, rng.uniform(1.8, 4.2))))
            p_stub = arc_pt(
                rr + rng.uniform(-4, 4),
                t_end + side * math.radians(rng.uniform(3.0, 7.5)),
                pe.z + rng.uniform(-5.0, 5.0)
            )
            add_ibeam(bm, GIRDER, pe, p_stub, width=2.2, depth=2.8)
            if k % 2 == 0:
                add_jagged_plate(
                    bm, SCORCH, 13.5, 15.5, 2.0, center=pe,
                    rot_deg=(rng.uniform(-28, 28), rng.uniform(-28, 28), -math.degrees(t_end)),
                    rng=rng, jag_amp=2.8, curl_deg=28.0
                )
        add_molten_slag_ribbon(bm, GATE_BURN, burn_pts, rad_xy=3.8, rad_z=3.0, rng=rng)
        add_molten_slag_ribbon(bm, MOLTEN, molten_pts, rad_xy=2.6, rad_z=2.1, rng=rng)

    glb_p = os.path.join(ENV_OUT, "scarif_isd_gate_arc_aaa.glb")
    return finalize_and_export(bm, mlist, "Scarif_Gate_Ring_Arc_AAA", glb_p, uv_scale=0.024)


# ===========================================================================
# 8. Fresh Re-Import & 6-Panel EEVEE AgX Close-Up Studio Contact Sheet
# ===========================================================================

def render_studio_contact_sheet():
    panels = [
        ("scarif_isd_severed_bridge_aaa.glb", "1. SEVERED BRIDGE (Torn Dome, Cracked Windows, Turrets)", (-1.10, -1.35, 0.44), (0.0, 0.0, 0.06), 38.0),
        ("scarif_isd_severed_bridge_aaa.glb", "2. SEVERED BRIDGE (Molten Elevator Shafts & Decks)", (0.95, -1.10, -0.78), (0.0, 0.0, -0.14), 40.0),
        ("scarif_isd_hull_gash_aaa.glb", "3. DEEP MULTI-DECK HULL BREACH (Lights, Pipes, Molten)", (1.10, -1.05, 0.90), (0.0, 0.0, -0.02), 40.0),
        ("scarif_isd_hull_slab_aaa.glb", "4. SHATTERED ISD HULL SLAB (Bevels, Pipes, Ribcage)", (1.20, -1.15, 0.65), (0.0, 0.0, 0.0), 38.0),
        ("scarif_isd_girder_wreck_aaa.glb", "5. RUPTURED TURBOLASER & MULTI-DECK WRECK", (1.25, -1.15, 0.55), (0.0, 0.0, 0.06), 38.0),
        ("scarif_isd_gate_arc_aaa.glb", "6. BUCKLED SHIELD GATE ARC (Conduits & Emitters)", (1.05, -1.18, 0.88), (0.0, 0.0, 0.0), 42.0),
    ]
    pw, ph = 800, 540
    rendered = []
    for idx, (fname, title, cdir, look_off, fov) in enumerate(panels):
        clear_scene()
        sc = bpy.context.scene
        sc.render.engine = "BLENDER_EEVEE"
        sc.render.resolution_x = pw
        sc.render.resolution_y = ph
        sc.render.image_settings.file_format = "PNG"
        sc.view_settings.view_transform = "AgX"
        sc.view_settings.exposure = 0.18

        world = bpy.data.worlds.new("Studio")
        sc.world = world
        nt = world.node_tree
        bg = nt.nodes.get("Background")
        if bg:
            bg.inputs[0].default_value = (0.015, 0.024, 0.048, 1.0)
            bg.inputs[1].default_value = 0.72

        key = bpy.data.lights.new("Key", "SUN")
        key.energy = 4.4
        key.color = (1.0, 0.96, 0.88)
        ko = bpy.data.objects.new("Key", key)
        bpy.context.collection.objects.link(ko)
        ko.rotation_euler = Euler((math.radians(44), math.radians(-20), math.radians(38)), "XYZ")

        rim = bpy.data.lights.new("Rim", "SUN")
        rim.energy = 2.0
        rim.color = (0.45, 0.78, 1.0)
        ro = bpy.data.objects.new("Rim", rim)
        bpy.context.collection.objects.link(ro)
        ro.rotation_euler = Euler((math.radians(-30), math.radians(15), math.radians(-145)), "XYZ")

        fill = bpy.data.lights.new("Fill", "SUN")
        fill.energy = 1.15
        fill.color = (1.0, 0.76, 0.56)
        fo = bpy.data.objects.new("Fill", fill)
        bpy.context.collection.objects.link(fo)
        fo.rotation_euler = Euler((math.radians(-65), math.radians(12), math.radians(65)), "XYZ")

        glb_p = os.path.join(ENV_OUT, fname)
        bpy.ops.import_scene.gltf(filepath=glb_p)
        bpy.context.view_layer.update()

        pts = []
        for o in bpy.data.objects:
            if o.type == "MESH" and o.data is not None:
                mw = o.matrix_world
                for v in o.data.vertices:
                    pts.append(mw @ v.co)
        vmin = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        vmax = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        ctr = (vmin + vmax) * 0.5
        ext = max(0.1, (vmax - vmin).length)

        cam_d = bpy.data.cameras.new("Cam")
        cam_d.clip_start = 0.5
        cam_d.clip_end = 5000.0
        cam_d.lens_unit = "FOV"
        cam_d.angle = math.radians(fov)
        cam = bpy.data.objects.new("Cam", cam_d)
        bpy.context.collection.objects.link(cam)
        sc.camera = cam

        target = ctr + Vector((look_off[0] * ext, look_off[1] * ext, look_off[2] * ext))
        cam.location = ctr + Vector(cdir).normalized() * (ext * 1.14)
        cam.rotation_euler = (target - cam.location).normalized().to_track_quat("-Z", "Y").to_euler()

        fp = os.path.join(SCRATCH_DIR, f"studio_v2_panel_{idx}.png")
        sc.render.filepath = fp
        bpy.ops.render.render(write_still=True)

        im = Image.open(fp).convert("RGB")
        dr = ImageDraw.Draw(im)
        dr.rectangle([(0, 0), (pw, 30)], fill=(10, 14, 24))
        dr.text((12, 8), title, fill=(245, 224, 156))
        rendered.append(im)

    sheet = Image.new("RGB", (pw * 3, ph * 2))
    for i, im in enumerate(rendered):
        sheet.paste(im, ((i % 3) * pw, (i // 3) * ph))
    out_sheet = os.path.join(SCRATCH_DIR, "scarif_isd_assets_v2_studio_sheet.png")
    sheet.save(out_sheet)
    print("SAVED_STUDIO_SHEET_V2:", out_sheet)


def main():
    tmp_tex = tempfile.mkdtemp(prefix="scarif_isd_tex_v2_")
    try:
        print("=== Generating Procedural 2K/1K PBR Textures (v2) ===")
        tex_paths = generate_pbr_textures(tmp_tex)
        print("=== Sculpting & Exporting 5 AAA Scarif ISD Destruction GLBs (v2) ===")
        build_severed_bridge(tex_paths)
        build_hull_gash(tex_paths)
        build_hull_slab(tex_paths)
        build_girder_wreck(tex_paths)
        build_gate_arc(tex_paths)
        print("=== Rendering 6-Panel Studio Close-Up Verification Sheet (v2) ===")
        render_studio_contact_sheet()
        print("SCARIF_ISD_ASSETS_AAA_V2_DONE")
    finally:
        shutil.rmtree(tmp_tex, ignore_errors=True)


if __name__ == "__main__":
    main()
