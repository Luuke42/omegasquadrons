#!/usr/bin/env python3
"""
Build Monumental Episode VII Film-Reference AAA Starkiller Base
Superweapon Solar Collector Aperture Pit GLB for Omega Squadrons.

Deliverable:
  C:\\Users\\roese\\Documents\\godot-squadrons\\assets\\env\\starkiller_collector_pit_aaa.glb

Architecture & Scale (Blender Z-up -> glTF 2.0 Y-up):
  - Outer Diameter: ~640m (R = 320.0m outer concrete embankment)
  - Vertical Envelope: Z = -45.0m (base skirt & abyssal core floor) to Z = +80.0m (pylon crowns)
  - Outer Ground Rim: Z = 0.0m (seats seamlessly into carved caldera at (0, -118, -1520))
  - Radial Resolution: 72 segments on all major rings (>= 48), 24 segments on all pipes/pistons/nozzles
  - Geometry Budget: >= 45,000 tris (~70k-95k tris multi-layered beveled hard-surface + sculpted snow)
  - Concentric Multi-Tiered Armored Aperture Ring:
      1. Snow-dusted brutalist concrete outer retaining embankment (R = 320m) + 24 radial buttresses
         + sculpted wind-drifted alpine snow banks & frost cornices
      2. Beveled stepped dark-gunmetal blast rim (R = 265m) + cooling louvers + 12 capacitor substations
         + 6 twin heavy point-defense turbolaser emplacements + 24 angled blast deflectors
      3. Recessed maintenance walkway trench (R = 236m..198m) with 36 structural Warren-truss gantry
         bridges, concentric elevated catwalks, heavy cryo-conduit rings, and crimson power bus
      4. Segmented angled armored iris shutter collar & 24 overlapping spiral iris shutter blades
         ringing the core (R = 195m -> 144m) with twin hydraulic hinge actuators
      5. 12 Colossal Inward-Leaning Magnetic Plasma Focus Pylons (75m tall, Z = +5m -> +80.0m,
         leaning inward toward the solar plasma beam) with layered beveled armor plates, dorsal & flank
         cooling radiator fins, twin rear & inner hydraulic pistons, glowing crimson-orange energy
         conduit channels, arched cryo-plasma feeder conduits, and top incandescent focus emitter tips
      6. Deep Shadowed Abyssal Collector Shaft descending inside the containment throat & terraced
         core with 6 narrowing shadowed terraces, 4 glowing molten plasma collector coil rings,
         24 vertical structural spine columns, 72 heat-exchanger grille bays, and a central
         incandescent energy aperture ring framing the shadowed abyssal core at Z = -45.0m

Verification:
  Re-imports the ACTUAL exported GLB into Blender 5.3 EEVEE and renders:
    - agent06_collector_pit_hero.png
    - agent06_collector_pit_closeup.png

Strictly 7-bit ASCII. Requires Blender 5.3+ (bundled numpy & PIL).
"""

import json
import math
import os
import struct
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector
from PIL import Image


REPO_ROOT = r"C:\Users\roese\Documents\godot-squadrons"
OUT_GLB = os.path.join(REPO_ROOT, "assets", "env", "starkiller_collector_pit_aaa.glb")
VERIFY_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\starkiller_v273"
)
TEX_DIR = os.path.join(VERIFY_DIR, "tex_agent06_collector_pit")

Z_SKIRT = -45.0
Z_TOP = 80.0
R_OUTER = 320.0
RADIAL_SEGS = 72


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ==============================================================================
# 1. VECTORIZED 2K/1K PROCEDURAL PBR TEXTURE ENGINE (NUMPY + PIL)
# ==============================================================================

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


def _fbm_tileable(size, base_period=4, octaves=5, seed=11, persistence=0.5):
    out = np.zeros((size, size), dtype=np.float32)
    amp = 0.5
    tot = 0.0
    p = base_period
    for o in range(octaves):
        out += amp * _tileable_noise(size, p, seed + o * 29)
        tot += amp
        amp *= persistence
        p = min(size // 2, p * 2)
    return np.clip(out / max(1e-6, tot), 0.0, 1.0)


def _ridged_tileable(size, base_period=6, octaves=4, seed=41, persistence=0.52):
    out = np.zeros((size, size), dtype=np.float32)
    amp = 0.5
    tot = 0.0
    p = base_period
    for o in range(octaves):
        n = _tileable_noise(size, p, seed + o * 37)
        r = 1.0 - np.abs(n * 2.0 - 1.0)
        out += amp * (r * r)
        tot += amp
        amp *= persistence
        p = min(size // 2, p * 2)
    return np.clip(out / max(1e-6, tot), 0.0, 1.0)


def _make_vertical_streaks(size, freq_x=24, seed=901):
    s_small = max(64, size // 4)
    n = _fbm_tileable(s_small, freq_x, 4, seed=seed)
    # Stretch vertically by blurring along Y axis via FFT / rolling average
    acc = np.zeros_like(n)
    for dy in range(-10, 11):
        w = math.exp(-(dy * dy) / 28.0)
        acc += np.roll(n, dy, axis=0) * w
    acc /= max(1e-6, sum(math.exp(-(dy * dy) / 28.0) for dy in range(-10, 11)))
    im = Image.fromarray(np.clip(acc * 255.0, 0, 255).astype(np.uint8), mode="L")
    im = im.resize((size, size), Image.BICUBIC)
    return np.asarray(im, dtype=np.float32) / 255.0


def _height_to_normal(height_map, strength=3.6):
    gx = (
        np.roll(height_map, -1, axis=1)
        - np.roll(height_map, 1, axis=1)
        + 0.5
        * (
            np.roll(np.roll(height_map, -1, axis=1), -1, axis=0)
            - np.roll(np.roll(height_map, 1, axis=1), -1, axis=0)
        )
        + 0.5
        * (
            np.roll(np.roll(height_map, -1, axis=1), 1, axis=0)
            - np.roll(np.roll(height_map, 1, axis=1), 1, axis=0)
        )
    ) * 0.5
    gy = (
        np.roll(height_map, -1, axis=0)
        - np.roll(height_map, 1, axis=0)
        + 0.5
        * (
            np.roll(np.roll(height_map, -1, axis=0), -1, axis=1)
            - np.roll(np.roll(height_map, 1, axis=0), -1, axis=1)
        )
        + 0.5
        * (
            np.roll(np.roll(height_map, -1, axis=0), 1, axis=1)
            - np.roll(np.roll(height_map, 1, axis=0), 1, axis=1)
        )
    ) * 0.5
    nx = -gx * strength
    ny = gy * strength
    nz = np.ones_like(height_map)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    rgb = np.stack([nx / ln * 0.5 + 0.5, ny / ln * 0.5 + 0.5, nz / ln * 0.5 + 0.5], axis=-1)
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def _save_jpg(arr_u8, path, quality=88):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(arr_u8, mode="RGB").save(path, format="JPEG", quality=quality, optimize=True)
    return path


def _load_terrain_rgb(filename, size, fallback_rgb):
    p = os.path.join(REPO_ROOT, "assets", "terrain", filename)
    if os.path.isfile(p):
        im = Image.open(p).convert("RGB")
        if im.size != (size, size):
            im = im.resize((size, size), Image.LANCZOS)
        return np.asarray(im, dtype=np.float32) / 255.0
    return np.full((size, size, 3), fallback_rgb, dtype=np.float32)


def _build_panel_grid(S, seed=3101, row_range=(96, 192), col_range=(108, 224), hatch_prob=0.26):
    rng = np.random.default_rng(seed)
    seam = np.zeros((S, S), dtype=np.float32)
    bevel = np.zeros((S, S), dtype=np.float32)
    pvar = np.zeros((S, S), dtype=np.float32)
    pheight = np.zeros((S, S), dtype=np.float32)
    rivet = np.zeros((S, S), dtype=np.float32)
    ledge_dust = np.zeros((S, S), dtype=np.float32)

    y_cuts = [0]
    cy = 0
    while cy < S - row_range[0]:
        cy += int(rng.integers(row_range[0], row_range[1]))
        if cy < S - 48:
            y_cuts.append(cy)
    y_cuts.append(S)

    sw = max(2, S // 340)
    bw = max(2, S // 300)

    for iy in range(len(y_cuts) - 1):
        y0, y1 = y_cuts[iy], y_cuts[iy + 1]
        row_h = y1 - y0
        seam[y0 : min(S, y0 + sw), :] = 1.0
        if y0 + sw + bw < S:
            bevel[y0 + sw : min(S, y0 + sw + bw), :] += 0.58
        if y0 - bw >= 0:
            bevel[y0 - bw : y0, :] -= 0.34
        dband = min(row_h, max(14, S // 38))
        if dband > 3:
            ramp = np.exp(-np.linspace(0.0, 3.8, dband, dtype=np.float32))[:, None]
            ledge_dust[y0 : y0 + dband, :] = np.maximum(ledge_dust[y0 : y0 + dband, :], ramp)

        brng = np.random.default_rng(seed + 1700 + iy * 43)
        x_cuts = [0]
        cx = 0
        while cx < S - col_range[0]:
            cx += int(brng.integers(col_range[0], col_range[1]))
            if cx < S - 48:
                x_cuts.append(cx)
        x_cuts.append(S)

        for ix in range(len(x_cuts) - 1):
            x0, x1 = x_cuts[ix], x_cuts[ix + 1]
            pw = x1 - x0
            v = float(brng.uniform(-0.11, 0.11))
            pvar[y0:y1, x0:x1] = v
            pheight[y0:y1, x0:x1] += v * 2.1
            seam[y0:y1, x0 : min(S, x0 + sw)] = np.maximum(seam[y0:y1, x0 : min(S, x0 + sw)], 0.94)
            if x0 + sw + bw < S:
                bevel[y0:y1, x0 + sw : min(S, x0 + sw + bw)] += 0.44
            if row_h >= 54 and pw >= 60:
                step_r = max(18, row_h // 4)
                step_c = max(22, pw // 4)
                for ry in range(y0 + 10, y1 - 10, step_r):
                    rivet[ry : ry + 3, x0 + 9 : x0 + 12] = 1.0
                    rivet[ry : ry + 3, x1 - 12 : x1 - 9] = 1.0
                for rx in range(x0 + 16, x1 - 14, step_c):
                    rivet[y0 + 9 : y0 + 12, rx : rx + 3] = 1.0
                    rivet[y1 - 12 : y1 - 9, rx : rx + 3] = 1.0
            if brng.random() < hatch_prob and row_h >= 82 and pw >= 88:
                hy0 = y0 + int(row_h * 0.22)
                hy1 = y1 - int(row_h * 0.22)
                hx0 = x0 + int(pw * 0.20)
                hx1 = x1 - int(pw * 0.20)
                pheight[hy0:hy1, hx0:hx1] -= 0.34
                seam[hy0 : hy0 + sw, hx0:hx1] = 1.0
                seam[hy1 - sw : hy1, hx0:hx1] = 1.0
                seam[hy0:hy1, hx0 : hx0 + sw] = 1.0
                seam[hy0:hy1, hx1 - sw : hx1] = 1.0
    return seam, bevel, pvar, pheight, rivet, ledge_dust


def generate_collector_pit_textures(tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}
    snow_ref = _load_terrain_rgb("starkiller_snow.jpg", 1024, [0.826, 0.874, 0.946])
    cliff_ref = _load_terrain_rgb("starkiller_cliff.jpg", 1024, [0.344, 0.382, 0.449])
    snow_tint = np.array([0.84, 0.89, 0.96], dtype=np.float32)

    # 1. 2K Weathered First Order Dark-Gunmetal Titanium Armor
    S = 2048
    seam, bevel, pvar, pheight, rivet, ldust = _build_panel_grid(
        S, seed=6101, row_range=(92, 184), col_range=(100, 212), hatch_prob=0.28
    )
    fbm1 = _fbm_tileable(S, 8, 5, seed=6113)
    fbm2 = _fbm_tileable(S, 56, 3, seed=6127)
    streaks = _make_vertical_streaks(S, freq_x=28, seed=6143)
    # Diagonal micro-grime / blast-scorch wear
    c_dk = np.array([0.135, 0.148, 0.172], dtype=np.float32)
    c_lt = np.array([0.245, 0.268, 0.302], dtype=np.float32)
    m_fo = np.clip(0.5 + pvar * 2.4 + (fbm1 - 0.5) * 0.36, 0.0, 1.0)
    alb = c_dk[None, None, :] * (1.0 - m_fo[..., None]) + c_lt * m_fo[..., None]
    alb *= (1.0 - seam[..., None] * 0.52) * (1.0 - rivet[..., None] * 0.24)
    alb += bevel[..., None] * np.array([0.095, 0.105, 0.122], dtype=np.float32)
    # Wind-driven alpine frost caught in horizontal ledges and panel joints
    frost = np.clip(ldust * 0.34 + seam * 0.22 + np.clip(fbm1 - 0.72, 0.0, 1.0) * 0.85, 0.0, 0.28)
    alb = alb * (1.0 - frost[..., None]) + snow_tint * frost[..., None]
    # Vertical plasma-ash scorch & exhaust soot streaks
    soot = np.clip((streaks * 0.58 + fbm1 * 0.42 - 0.54) * 1.5, 0.0, 0.38)
    alb *= (1.0 - soot[..., None] * 0.36)
    alb *= (0.93 + 0.14 * fbm2[..., None])

    nrm = _height_to_normal(
        pheight * 0.36 - seam * 0.84 - rivet * 0.36 + bevel * 0.32 + (fbm2 - 0.5) * 0.16,
        strength=3.9,
    )
    orm = np.stack([
        np.clip(1.0 - seam * 0.48 - rivet * 0.18 - soot * 0.20, 0.26, 1.0),
        np.clip(0.30 + frost * 0.42 + soot * 0.24 + seam * 0.20 - bevel * 0.12, 0.16, 0.88),
        np.clip(0.80 - frost * 0.62 - soot * 0.22 - seam * 0.18 + bevel * 0.10, 0.12, 0.94),
    ], axis=-1)
    paths["armor_alb"] = _save_jpg(np.clip(alb * 255.0, 10, 236).astype(np.uint8), os.path.join(tex_dir, "sk_pit_armor_alb.jpg"), 88)
    paths["armor_nrm"] = _save_jpg(nrm, os.path.join(tex_dir, "sk_pit_armor_nrm.jpg"), 88)
    paths["armor_orm"] = _save_jpg(np.clip(orm * 255.0, 0, 255).astype(np.uint8), os.path.join(tex_dir, "sk_pit_armor_orm.jpg"), 86)

    # 2. 2K Brutalist Poured Ferro-Concrete Embankment (Board-formed + expansion seams + snow/soot weathering)
    yy_c, xx_c = np.mgrid[0:S, 0:S]
    cf1 = _fbm_tileable(S, 6, 5, seed=6201)
    cf2 = _fbm_tileable(S, 32, 4, seed=6217)
    cf3 = _fbm_tileable(S, 110, 3, seed=6229)
    crid = _ridged_tileable(S, 12, 4, seed=6247)
    cstr = _make_vertical_streaks(S, freq_x=22, seed=6263)

    # Brutalist horizontal shuttering/formwork seams + large cast concrete block joints
    form_y = ((yy_c % 64) < 3).astype(np.float32) * 0.55
    block_y = ((yy_c % 256) < 6).astype(np.float32)
    block_x = (((xx_c + (yy_c // 256) * 192) % 384) < 6).astype(np.float32)
    c_seam = np.clip(form_y * 0.5 + block_y * 0.95 + block_x * 0.85, 0.0, 1.0)
    # Tie-rod dimples on poured concrete bays
    tie_y = ((yy_c % 128) >= 61) & ((yy_c % 128) <= 66)
    tie_x = ((xx_c % 192) >= 93) & ((xx_c % 192) <= 98)
    ties = (tie_y & tie_x).astype(np.float32)
    # Horizontal ledge frost shelf along block joints
    c_ledge = np.exp(-((yy_c % 256).astype(np.float32) / 18.0)) * 0.45

    cliff_2k = np.asarray(
        Image.fromarray(np.clip(cliff_ref * 255.0, 0, 255).astype(np.uint8)).resize((S, S), Image.BICUBIC),
        dtype=np.float32,
    ) / 255.0
    c_base_dk = np.array([0.24, 0.265, 0.305], dtype=np.float32)
    c_base_lt = np.array([0.42, 0.455, 0.505], dtype=np.float32)
    cmix = np.clip(cf1 * 0.65 + cf2 * 0.35, 0.0, 1.0)
    calb = (c_base_dk[None, None, :] * (1.0 - cmix[..., None]) + c_base_lt * cmix[..., None]) * 0.72 + cliff_2k * 0.28
    calb *= (1.0 - c_seam[..., None] * 0.42) * (1.0 - ties[..., None] * 0.48)
    # Meltwater / grime streaks
    csoot = np.clip((cstr * 0.60 + cf1 * 0.40 - 0.52) * 1.45, 0.0, 0.42)
    calb *= (1.0 - csoot[..., None] * 0.34)
    # Windblown snow dust nestled into concrete joints and frost patches
    cfrost = np.clip(c_ledge * 0.52 + np.clip(cf1 - 0.62, 0.0, 1.0) * 0.95, 0.0, 0.36)
    calb = calb * (1.0 - cfrost[..., None]) + snow_tint * cfrost[..., None]
    calb *= (0.90 + 0.20 * cf3[..., None])

    ch = (
        (cf1 - 0.5) * 0.42 + (cf2 - 0.5) * 0.26 + (crid - 0.5) * 0.22 + (cf3 - 0.5) * 0.14
        - c_seam * 0.78 - ties * 0.65
    )
    cnrm = _height_to_normal(ch, strength=4.2)
    corm = np.stack([
        np.clip(0.96 - c_seam * 0.42 - ties * 0.30 - csoot * 0.18, 0.30, 1.0),
        np.clip(0.82 - cfrost * 0.18 + c_seam * 0.10 + (cf2 - 0.5) * 0.14, 0.56, 0.96),
        np.full((S, S), 0.04, dtype=np.float32),
    ], axis=-1)
    paths["conc_alb"] = _save_jpg(np.clip(calb * 255.0, 12, 240).astype(np.uint8), os.path.join(tex_dir, "sk_pit_conc_alb.jpg"), 88)
    paths["conc_nrm"] = _save_jpg(cnrm, os.path.join(tex_dir, "sk_pit_conc_nrm.jpg"), 88)
    paths["conc_orm"] = _save_jpg(np.clip(corm * 255.0, 0, 255).astype(np.uint8), os.path.join(tex_dir, "sk_pit_conc_orm.jpg"), 86)

    # 3. 1K Dark Heavy Machinery, Hydraulic Steel, Heat-Exchanger Grilles & Trusses
    SM = 1024
    yy_m, xx_m = np.mgrid[0:SM, 0:SM]
    ms, mb, mv, mh, mr, _ = _build_panel_grid(SM, seed=6301, row_range=(48, 96), col_range=(56, 112), hatch_prob=0.22)
    mf1 = _fbm_tileable(SM, 12, 4, seed=6319)
    louv_h = ((yy_m % 16) < 4).astype(np.float32) * 0.62
    louv_v = ((xx_m % 128) < 5).astype(np.float32) * 0.45
    mg = np.clip(ms * 0.70 + louv_h * 0.58 + louv_v * 0.32, 0.0, 1.0)
    malb = np.array([0.115, 0.128, 0.148], dtype=np.float32)[None, None, :] * (1.0 + mv[..., None] * 0.72)
    malb *= (1.0 - mg[..., None] * 0.50) * (1.0 - mr[..., None] * 0.25)
    malb += mb[..., None] * np.array([0.075, 0.082, 0.095], dtype=np.float32)
    malb *= (0.92 + 0.16 * mf1[..., None])
    mnrm = _height_to_normal(mh * 0.30 - mg * 0.80 + mb * 0.28 + (mf1 - 0.5) * 0.14, strength=4.0)
    morm = np.stack([
        np.clip(1.0 - mg * 0.50 - mr * 0.16, 0.22, 1.0),
        np.clip(0.32 + mg * 0.26 - mb * 0.12, 0.16, 0.86),
        np.clip(0.86 - mg * 0.20 + mb * 0.08, 0.25, 0.96),
    ], axis=-1)
    paths["mach_alb"] = _save_jpg(np.clip(malb * 255.0, 8, 210).astype(np.uint8), os.path.join(tex_dir, "sk_pit_mach_alb.jpg"), 88)
    paths["mach_nrm"] = _save_jpg(mnrm, os.path.join(tex_dir, "sk_pit_mach_nrm.jpg"), 88)
    paths["mach_orm"] = _save_jpg(np.clip(morm * 255.0, 0, 255).astype(np.uint8), os.path.join(tex_dir, "sk_pit_mach_orm.jpg"), 86)

    # 4. 1K Wind-Drifted Ilum Snow Crust & Glacial Sastrugi
    sf1 = _fbm_tileable(SM, 6, 5, seed=6401)
    sf2 = _fbm_tileable(SM, 28, 4, seed=6419)
    srid = _ridged_tileable(SM, 8, 4, seed=6437)
    # Directional wind-carved sastrugi waves
    yy_s, xx_s = np.mgrid[0:SM, 0:SM].astype(np.float32) / float(SM)
    sastrugi = 0.5 + 0.5 * np.sin((xx_s * 7.0 + yy_s * 3.0 + (sf1 - 0.5) * 1.4) * math.pi * 2.0)
    salb = snow_ref * 0.52 + np.stack([
        np.clip(0.82 + sf1 * 0.12 + sastrugi * 0.05, 0.72, 0.99),
        np.clip(0.87 + sf1 * 0.09 + sastrugi * 0.04, 0.79, 0.99),
        np.clip(0.94 + sf1 * 0.05 + sastrugi * 0.02, 0.87, 1.00),
    ], axis=-1) * 0.48
    # Subtle cold glacial blue tint inside shadow troughs
    trough = np.clip((0.55 - sastrugi) * 1.4, 0.0, 0.35)
    salb = salb * (1.0 - trough[..., None] * 0.16) + np.array([0.62, 0.74, 0.92], dtype=np.float32) * (trough[..., None] * 0.16)
    snrm = _height_to_normal(sastrugi * 0.42 + sf1 * 0.34 + srid * 0.16 + sf2 * 0.08, strength=2.8)
    sorm = np.stack([
        np.clip(0.82 + sastrugi * 0.16, 0.68, 1.0),
        np.clip(0.52 + (sf2 - 0.5) * 0.20 - srid * 0.08, 0.34, 0.76),
        np.full((SM, SM), 0.02, dtype=np.float32),
    ], axis=-1)
    paths["snow_alb"] = _save_jpg(np.clip(salb * 255.0, 0, 255).astype(np.uint8), os.path.join(tex_dir, "sk_pit_snow_alb.jpg"), 88)
    paths["snow_nrm"] = _save_jpg(snrm, os.path.join(tex_dir, "sk_pit_snow_nrm.jpg"), 88)
    paths["snow_orm"] = _save_jpg(np.clip(sorm * 255.0, 0, 255).astype(np.uint8), os.path.join(tex_dir, "sk_pit_snow_orm.jpg"), 86)

    # 5. 1K Fiery Crimson-Orange Plasma Collector Conduit & Coil Emissive
    ty, tx = np.mgrid[0:SM, 0:SM].astype(np.float32) / float(SM)
    pn1 = _fbm_tileable(SM, 10, 5, seed=6501)
    pn2 = _ridged_tileable(SM, 16, 4, seed=6521)
    slats = (np.abs(((ty * 12.0) % 1.0) - 0.5) < 0.37).astype(np.float32)
    ribs = (np.abs(((tx * 8.0) % 1.0) - 0.5) < 0.43).astype(np.float32)
    cage = slats * ribs
    plasma_flow = np.clip((0.30 + 0.70 * cage) * (0.64 + 0.24 * pn1 + 0.22 * pn2), 0.12, 1.0)
    emi_crim = np.stack([
        np.clip(plasma_flow * 1.32, 0.0, 1.0),
        np.clip(np.power(plasma_flow, 1.48) * 0.64, 0.0, 1.0),
        np.clip(np.power(plasma_flow, 2.85) * 0.16, 0.0, 1.0),
    ], axis=-1)
    alb_crim = np.array([0.08, 0.035, 0.025], dtype=np.float32)[None, None, :] * (1.0 - cage[..., None] * 0.70) + emi_crim * 0.85
    paths["crim_alb"] = _save_jpg(np.clip(alb_crim * 255.0, 0, 255).astype(np.uint8), os.path.join(tex_dir, "sk_pit_crim_alb.jpg"), 88)
    paths["crim_emi"] = _save_jpg(np.clip(emi_crim * 255.0, 0, 255).astype(np.uint8), os.path.join(tex_dir, "sk_pit_crim_emi.jpg"), 88)

    # 6. 1K Incandescent White-Gold / Molten-Orange Core Energy Aperture Emissive
    pn3 = _ridged_tileable(SM, 12, 5, seed=6601)
    pn4 = _fbm_tileable(SM, 24, 4, seed=6623)
    bands = 0.5 + 0.5 * np.sin((ty * 10.0 + (pn4 - 0.5) * 1.6) * math.pi * 2.0)
    hot_core = np.clip(0.54 + 0.34 * pn3 + 0.22 * bands, 0.28, 1.0)
    fine_bar = (np.abs(((tx * 16.0) % 1.0) - 0.5) < 0.45).astype(np.float32)
    hot_core = np.clip(hot_core * (0.72 + 0.28 * fine_bar), 0.20, 1.0)
    emi_inc = np.stack([
        np.clip(hot_core * 1.35, 0.0, 1.0),
        np.clip(np.power(hot_core, 1.15) * 0.90, 0.0, 1.0),
        np.clip(np.power(hot_core, 1.85) * 0.52, 0.0, 1.0),
    ], axis=-1)
    alb_inc = np.array([0.22, 0.08, 0.03], dtype=np.float32)[None, None, :] * 0.25 + emi_inc * 0.92
    paths["inc_alb"] = _save_jpg(np.clip(alb_inc * 255.0, 0, 255).astype(np.uint8), os.path.join(tex_dir, "sk_pit_inc_alb.jpg"), 88)
    paths["inc_emi"] = _save_jpg(np.clip(emi_inc * 255.0, 0, 255).astype(np.uint8), os.path.join(tex_dir, "sk_pit_inc_emi.jpg"), 88)

    # 7. 512 Abyssal Shadowed Core Floor (Charred Obsidian Steel with Deep Radial Ember Glow)
    SA = 512
    ay, ax = np.mgrid[0:SA, 0:SA].astype(np.float32) / float(SA) - 0.5
    ar = np.sqrt(ax * ax + ay * ay) * 2.0
    af1 = _fbm_tileable(SA, 8, 4, seed=6701)
    # Concentric shadowed turbine vanes + faint glowing core fissures near center & outer seam
    ang_a = np.arctan2(ay, ax)
    vanes = 0.5 + 0.5 * np.sin(ang_a * 24.0 + ar * 6.0)
    rings_a = 0.5 + 0.5 * np.sin(ar * 18.0 * math.pi)
    ember = np.clip(np.exp(-ar * 2.6) * 0.85 + np.clip(ar - 0.78, 0.0, 1.0) * 2.2 * rings_a * 0.65, 0.0, 1.0)
    ember *= (0.65 + 0.35 * af1)
    ab_alb = np.array([0.035, 0.038, 0.046], dtype=np.float32)[None, None, :] * (0.7 + 0.3 * vanes[..., None])
    ab_emi = np.stack([
        np.clip(ember * 1.15, 0.0, 1.0),
        np.clip(np.power(ember, 1.55) * 0.42, 0.0, 1.0),
        np.clip(np.power(ember, 2.8) * 0.10, 0.0, 1.0),
    ], axis=-1)
    ab_nrm = _height_to_normal(vanes * 0.35 + rings_a * 0.35 + af1 * 0.30, strength=3.4)
    paths["abyss_alb"] = _save_jpg(np.clip((ab_alb + ab_emi * 0.35) * 255.0, 0, 255).astype(np.uint8), os.path.join(tex_dir, "sk_pit_abyss_alb.jpg"), 86)
    paths["abyss_nrm"] = _save_jpg(ab_nrm, os.path.join(tex_dir, "sk_pit_abyss_nrm.jpg"), 86)
    paths["abyss_emi"] = _save_jpg(np.clip(ab_emi * 255.0, 0, 255).astype(np.uint8), os.path.join(tex_dir, "sk_pit_abyss_emi.jpg"), 86)

    return paths


# ==============================================================================
# 2. BLENDER 5.3 PBR + glTF 2.0 ORM MATERIAL BUILDER
# ==============================================================================

def _get_gltf_occlusion_group():
    name = "glTF Material Output"
    grp = bpy.data.node_groups.get(name)
    if grp is None:
        grp = bpy.data.node_groups.new(name, "ShaderNodeTree")
        grp.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    return grp


def make_pbr_mat(
    name,
    alb_path,
    nrm_path=None,
    orm_path=None,
    emi_path=None,
    metallic=0.10,
    roughness=0.65,
    nrm_strength=1.20,
    emi_str=0.0,
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    img_alb = bpy.data.images.load(alb_path, check_existing=True)
    img_alb.pack()
    tex_alb.image = img_alb
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    if orm_path:
        tex_orm = nt.nodes.new("ShaderNodeTexImage")
        img_orm = bpy.data.images.load(orm_path, check_existing=True)
        img_orm.colorspace_settings.name = "Non-Color"
        img_orm.pack()
        tex_orm.image = img_orm
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
        gltf_ao = nt.nodes.new("ShaderNodeGroup")
        gltf_ao.node_tree = _get_gltf_occlusion_group()
        nt.links.new(sep.outputs["Red"], gltf_ao.inputs["Occlusion"])
    else:
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Roughness"].default_value = roughness

    if nrm_path:
        tex_nrm = nt.nodes.new("ShaderNodeTexImage")
        img_nrm = bpy.data.images.load(nrm_path, check_existing=True)
        img_nrm.colorspace_settings.name = "Non-Color"
        img_nrm.pack()
        tex_nrm.image = img_nrm
        nmap = nt.nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = nrm_strength
        nt.links.new(tex_nrm.outputs["Color"], nmap.inputs["Color"])
        nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if emi_path and emi_str > 0.0:
        tex_emi = nt.nodes.new("ShaderNodeTexImage")
        img_emi = bpy.data.images.load(emi_path, check_existing=True)
        img_emi.pack()
        tex_emi.image = img_emi
        nt.links.new(tex_emi.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emi_str

    return mat


# ==============================================================================
# 3. 3D SCALAR NOISE & BMESH HARD-SURFACE / SCULPTED GEOMETRY TOOLKIT
# ==============================================================================

def _vhash3(ix, iy, iz, seed=0):
    n = (ix * 374761393 + iy * 668265263 + iz * 2147483647 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n = n ^ (n >> 16)
    return float(n) / 4294967295.0


def noise3(x, y, z, seed=0):
    ix = math.floor(x)
    iy = math.floor(y)
    iz = math.floor(z)
    fx = x - ix
    fy = y - iy
    fz = z - iz
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    uz = fz * fz * (3.0 - 2.0 * fz)
    c000 = _vhash3(ix, iy, iz, seed)
    c100 = _vhash3(ix + 1, iy, iz, seed)
    c010 = _vhash3(ix, iy + 1, iz, seed)
    c110 = _vhash3(ix + 1, iy + 1, iz, seed)
    c001 = _vhash3(ix, iy, iz + 1, seed)
    c101 = _vhash3(ix + 1, iy, iz + 1, seed)
    c011 = _vhash3(ix, iy + 1, iz + 1, seed)
    c111 = _vhash3(ix + 1, iy + 1, iz + 1, seed)
    x00 = c000 + (c100 - c000) * ux
    x10 = c010 + (c110 - c010) * ux
    x01 = c001 + (c101 - c001) * ux
    x11 = c011 + (c111 - c011) * ux
    y0 = x00 + (x10 - x00) * uy
    y1 = x01 + (x11 - x01) * uy
    return y0 + (y1 - y0) * uz


def fbm3(x, y, z, octaves=3, seed=0):
    val = 0.0
    amp = 0.5
    tot = 0.0
    freq = 1.0
    for o in range(octaves):
        val += amp * (noise3(x * freq, y * freq, z * freq, seed + o * 31) * 2.0 - 1.0)
        tot += amp
        amp *= 0.5
        freq *= 2.03
    return val / max(1e-6, tot)


def ridged3(x, y, z, octaves=3, seed=17):
    val = 0.0
    amp = 0.5
    tot = 0.0
    freq = 1.0
    for o in range(octaves):
        n = noise3(x * freq, y * freq, z * freq, seed + o * 43)
        r = 1.0 - abs(n * 2.0 - 1.0)
        val += amp * (r * r)
        tot += amp
        amp *= 0.5
        freq *= 2.05
    return val / max(1e-6, tot)


def _apply_local_box_uv(faces, uv_layer, inv_xf, uv_scale=0.032):
    rot3 = inv_xf.to_3x3()
    for f in faces:
        f.normal_update()
        ln = rot3 @ f.normal
        ax, ay, az = abs(ln.x), abs(ln.y), abs(ln.z)
        for lp in f.loops:
            p = inv_xf @ lp.vert.co
            if az >= ax and az >= ay:
                lp[uv_layer].uv = (p.x * uv_scale, p.y * uv_scale)
            elif ax >= ay and ax >= az:
                lp[uv_layer].uv = (p.y * uv_scale, p.z * uv_scale)
            else:
                lp[uv_layer].uv = (p.x * uv_scale, p.z * uv_scale)


def add_beveled_box(bm, uv_layer, size_xyz, xform, mat_idx=0, bevel_w=0.35, segs=1, uv_scale=0.032):
    sx, sy, sz = size_xyz
    ret = bmesh.ops.create_cube(bm, size=1.0)
    verts = ret["verts"]
    for v in verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z *= sz
    edges = list({e for v in verts for e in v.link_edges})
    bw = min(bevel_w, min(sx, sy, sz) * 0.28)
    if bw > 1e-4:
        res = bmesh.ops.bevel(
            bm, geom=edges, offset=bw, segments=segs, affect="EDGES", clamp_overlap=True
        )
        all_verts = [v for v in (set(verts) | set(res.get("verts", []))) if v.is_valid]
    else:
        all_verts = verts
    faces = list({f for v in all_verts for f in v.link_faces})
    for v in all_verts:
        v.co = xform @ v.co
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
    _apply_local_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale=uv_scale)
    return faces


def add_tapered_box(
    bm, uv_layer, bot_xy, top_xy, z0, z1, xform, mat_idx=0,
    bevel_w=0.35, segs=1, top_offset_xy=(0.0, 0.0), uv_scale=0.032,
):
    bx, by = bot_xy[0] * 0.5, bot_xy[1] * 0.5
    tx, ty = top_xy[0] * 0.5, top_xy[1] * 0.5
    ox, oy = top_offset_xy
    coords = [
        (-bx, -by, z0), (bx, -by, z0), (bx, by, z0), (-bx, by, z0),
        (-tx + ox, -ty + oy, z1), (tx + ox, -ty + oy, z1),
        (tx + ox, ty + oy, z1), (-tx + ox, ty + oy, z1),
    ]
    verts = [bm.verts.new(c) for c in coords]
    idx_faces = [
        (0, 3, 2, 1), (4, 5, 6, 7),
        (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    ]
    for idxs in idx_faces:
        bm.faces.new([verts[i] for i in idxs])
    edges = list({e for v in verts for e in v.link_edges})
    min_dim = min(bot_xy[0], bot_xy[1], top_xy[0], top_xy[1], abs(z1 - z0))
    bw = min(bevel_w, min_dim * 0.25)
    if bw > 1e-4:
        res = bmesh.ops.bevel(
            bm, geom=edges, offset=bw, segments=segs, affect="EDGES", clamp_overlap=True
        )
        all_verts = [v for v in (set(verts) | set(res.get("verts", []))) if v.is_valid]
    else:
        all_verts = verts
    faces = list({f for v in all_verts for f in v.link_faces})
    for v in all_verts:
        v.co = xform @ v.co
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
    _apply_local_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale=uv_scale)
    return faces


def add_prism_extrude(bm, uv_layer, mat_idx, poly_xy, z0, z1, xform=None, bevel_w=0.25, segs=1, uv_scale=0.032):
    if xform is None:
        xform = Matrix.Identity(4)
    n = len(poly_xy)
    bot_v = [bm.verts.new((px, py, z0)) for px, py in poly_xy]
    top_v = [bm.verts.new((px, py, z1)) for px, py in poly_xy]
    bm.faces.new(list(reversed(bot_v)))
    bm.faces.new(top_v)
    for i in range(n):
        inext = (i + 1) % n
        bm.faces.new((bot_v[i], bot_v[inext], top_v[inext], top_v[i]))
    verts = bot_v + top_v
    edges = list({e for v in verts for e in v.link_edges})
    bw = min(bevel_w, abs(z1 - z0) * 0.26)
    if bw > 1e-4:
        res = bmesh.ops.bevel(
            bm, geom=edges, offset=bw, segments=segs, affect="EDGES", clamp_overlap=True
        )
        all_verts = [v for v in (set(verts) | set(res.get("verts", []))) if v.is_valid]
    else:
        all_verts = verts
    faces = list({f for v in all_verts for f in v.link_faces})
    for v in all_verts:
        v.co = xform @ v.co
    for f in faces:
        f.material_index = mat_idx
        f.smooth = False
    _apply_local_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale=uv_scale)
    return faces


def add_lathe(
    bm, uv_layer, profile_rz, segs=72, mat_idx=0, xform=None,
    cap_bot=False, cap_top=False, u_rep=48.0, v_scale=0.032, smooth=True,
):
    segs = max(24, segs)
    if xform is None:
        xform = Matrix.Identity(4)
    arc_v = [0.0]
    for i in range(1, len(profile_rz)):
        dr = profile_rz[i][0] - profile_rz[i - 1][0]
        dz = profile_rz[i][1] - profile_rz[i - 1][1]
        arc_v.append(arc_v[-1] + math.hypot(dr, dz))

    rings = []
    for r, z in profile_rz:
        ring = []
        for s in range(segs):
            a = (2.0 * math.pi * s) / float(segs)
            co = xform @ Vector((r * math.cos(a), r * math.sin(a), z))
            ring.append(bm.verts.new(co))
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0 = rings[i]
        r1 = rings[i + 1]
        v0 = arc_v[i] * v_scale
        v1 = arc_v[i + 1] * v_scale
        for s in range(segs):
            sn = (s + 1) % segs
            u0 = (s / float(segs)) * u_rep
            u1 = ((s + 1) / float(segs)) * u_rep
            f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            f.material_index = mat_idx
            f.smooth = smooth
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)

    if cap_bot and profile_rz[0][0] > 1e-4:
        c0 = bm.verts.new(xform @ Vector((0.0, 0.0, profile_rz[0][1])))
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((c0, rings[0][sn], rings[0][s]))
            f.material_index = mat_idx
            f.smooth = False
            a0 = (2.0 * math.pi * s) / float(segs)
            a1 = (2.0 * math.pi * sn) / float(segs)
            f.loops[0][uv_layer].uv = (0.5, 0.5)
            f.loops[1][uv_layer].uv = (0.5 + 0.48 * math.cos(a1), 0.5 + 0.48 * math.sin(a1))
            f.loops[2][uv_layer].uv = (0.5 + 0.48 * math.cos(a0), 0.5 + 0.48 * math.sin(a0))

    if cap_top and profile_rz[-1][0] > 1e-4:
        c1 = bm.verts.new(xform @ Vector((0.0, 0.0, profile_rz[-1][1])))
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((c1, rings[-1][s], rings[-1][sn]))
            f.material_index = mat_idx
            f.smooth = False
            a0 = (2.0 * math.pi * s) / float(segs)
            a1 = (2.0 * math.pi * sn) / float(segs)
            f.loops[0][uv_layer].uv = (0.5, 0.5)
            f.loops[1][uv_layer].uv = (0.5 + 0.48 * math.cos(a0), 0.5 + 0.48 * math.sin(a0))
            f.loops[2][uv_layer].uv = (0.5 + 0.48 * math.cos(a1), 0.5 + 0.48 * math.sin(a1))


def add_lathe_closed_band(bm, uv_layer, r_in, r_out, z0, z1, segs=72, mat_idx=0, xform=None, u_rep=48.0, v_scale=0.10):
    """Build a topologically closed, manifold 3D annular ring band."""
    segs = max(24, segs)
    if xform is None:
        xform = Matrix.Identity(4)
    pts_rz = [(r_out, z0), (r_out, z1), (r_in, z1), (r_in, z0)]
    arc_v = [0.0]
    for i in range(1, len(pts_rz) + 1):
        p0 = pts_rz[i - 1]
        p1 = pts_rz[i % len(pts_rz)]
        arc_v.append(arc_v[-1] + math.hypot(p1[0] - p0[0], p1[1] - p0[1]))
    rings = []
    for r, z in pts_rz:
        ring = []
        for s in range(segs):
            a = (2.0 * math.pi * s) / float(segs)
            ring.append(bm.verts.new(xform @ Vector((r * math.cos(a), r * math.sin(a), z))))
        rings.append(ring)
    n_r = len(rings)
    for i in range(n_r):
        r0 = rings[i]
        r1 = rings[(i + 1) % n_r]
        v0 = arc_v[i] * v_scale
        v1 = arc_v[i + 1] * v_scale
        for s in range(segs):
            sn = (s + 1) % segs
            u0 = (s / float(segs)) * u_rep
            u1 = ((s + 1) / float(segs)) * u_rep
            f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)


def add_lathe_multi_mat(bm, uv_layer, profile_rz_mat, segs=72, u_rep=48.0, v_scale=0.032, smooth=True, close_loop=True):
    """Build one unified topologically closed lathed shell with per-segment material indices."""
    segs = max(24, segs)
    n_p = len(profile_rz_mat)
    n_segs_prof = n_p if close_loop else (n_p - 1)
    arc_v = [0.0]
    for i in range(1, n_segs_prof + 1):
        p0 = profile_rz_mat[i - 1]
        p1 = profile_rz_mat[i % n_p]
        arc_v.append(arc_v[-1] + math.hypot(p1[0] - p0[0], p1[1] - p0[1]))

    rings = []
    for r, z, _m in profile_rz_mat:
        ring = []
        for s in range(segs):
            a = (2.0 * math.pi * s) / float(segs)
            ring.append(bm.verts.new((r * math.cos(a), r * math.sin(a), z)))
        rings.append(ring)

    for i in range(n_segs_prof):
        r0 = rings[i]
        r1 = rings[(i + 1) % n_p]
        v0 = arc_v[i] * v_scale
        v1 = arc_v[i + 1] * v_scale
        mat_idx = profile_rz_mat[i][2]
        for s in range(segs):
            sn = (s + 1) % segs
            u0 = (s / float(segs)) * u_rep
            u1 = ((s + 1) / float(segs)) * u_rep
            f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            f.material_index = mat_idx
            f.smooth = smooth
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)
    return rings


def add_torus_ring(bm, uv_layer, major_r, minor_r, z_center, major_segs=72, minor_segs=14, mat_idx=0, u_rep=48.0, v_rep=2.0):
    major_segs = max(48, major_segs)
    minor_segs = max(10, minor_segs)
    rings = []
    for s in range(major_segs):
        a = (2.0 * math.pi * s) / float(major_segs)
        ca, sa = math.cos(a), math.sin(a)
        ring = []
        for m in range(minor_segs):
            b = (2.0 * math.pi * m) / float(minor_segs)
            rr = major_r + minor_r * math.cos(b)
            zz = z_center + minor_r * math.sin(b)
            ring.append(bm.verts.new((rr * ca, rr * sa, zz)))
        rings.append(ring)
    for s in range(major_segs):
        sn = (s + 1) % major_segs
        u0 = (s / float(major_segs)) * u_rep
        u1 = ((s + 1) / float(major_segs)) * u_rep
        for m in range(minor_segs):
            mn = (m + 1) % minor_segs
            v0 = (m / float(minor_segs)) * v_rep
            v1 = ((m + 1) / float(minor_segs)) * v_rep
            f = bm.faces.new((rings[s][m], rings[sn][m], rings[sn][mn], rings[s][mn]))
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)


def add_tube_between(bm, uv_layer, p0, p1, r0, r1, segs=24, mat_idx=0, uv_scale=0.055, cap=True):
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-4:
        return
    q = dv.normalized().to_track_quat("Z", "Y")
    xf = Matrix.Translation(v0) @ q.to_matrix().to_4x4()
    add_lathe(
        bm, uv_layer, [(r0, 0.0), (r1, length)],
        segs=max(24, segs), mat_idx=mat_idx, xform=xf,
        cap_bot=cap, cap_top=cap, u_rep=2.0, v_scale=uv_scale,
    )


def add_curved_pipe(bm, uv_layer, pts, radius, segs=24, mat_idx=0, uv_scale=0.055, cap_start=True, cap_end=True):
    segs = max(24, segs)
    vecs = [Vector(p) for p in pts]
    if len(vecs) < 2:
        return
    arc = [0.0]
    for i in range(1, len(vecs)):
        arc.append(arc[-1] + (vecs[i] - vecs[i - 1]).length)

    rings = []
    prev_n = None
    for i, p in enumerate(vecs):
        if i == 0:
            tang = (vecs[1] - vecs[0]).normalized()
        elif i == len(vecs) - 1:
            tang = (vecs[-1] - vecs[-2]).normalized()
        else:
            t0 = (vecs[i] - vecs[i - 1]).normalized()
            t1 = (vecs[i + 1] - vecs[i]).normalized()
            tang = t0 + t1
            tang = tang.normalized() if tang.length > 1e-5 else t1
        if prev_n is None:
            ref = Vector((0.0, 0.0, 1.0)) if abs(tang.z) < 0.9 else Vector((1.0, 0.0, 0.0))
            nvec = tang.cross(ref).normalized()
        else:
            nvec = prev_n - tang * prev_n.dot(tang)
            if nvec.length < 1e-5:
                ref = Vector((0.0, 0.0, 1.0)) if abs(tang.z) < 0.9 else Vector((1.0, 0.0, 0.0))
                nvec = tang.cross(ref).normalized()
            else:
                nvec.normalize()
        bvec = tang.cross(nvec).normalized()
        prev_n = nvec

        r_cur = radius[i] if isinstance(radius, (list, tuple)) else radius
        ring = []
        for s in range(segs):
            a = (2.0 * math.pi * s) / float(segs)
            co = p + (nvec * math.cos(a) + bvec * math.sin(a)) * r_cur
            ring.append(bm.verts.new(co))
        rings.append(ring)

    for i in range(len(rings) - 1):
        r0 = rings[i]
        r1 = rings[i + 1]
        v0 = arc[i] * uv_scale
        v1 = arc[i + 1] * uv_scale
        for s in range(segs):
            sn = (s + 1) % segs
            u0 = (s / float(segs)) * 2.0
            u1 = ((s + 1) / float(segs)) * 2.0
            f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            f.material_index = mat_idx
            f.smooth = True
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)

    if cap_start:
        c0 = bm.verts.new(vecs[0])
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((c0, rings[0][sn], rings[0][s]))
            f.material_index = mat_idx
            f.smooth = False
            for lp in f.loops:
                lp[uv_layer].uv = (0.5, 0.5)
    if cap_end:
        c1 = bm.verts.new(vecs[-1])
        for s in range(segs):
            sn = (s + 1) % segs
            f = bm.faces.new((c1, rings[-1][s], rings[-1][sn]))
            f.material_index = mat_idx
            f.smooth = False
            for lp in f.loops:
                lp[uv_layer].uv = (0.5, 0.5)


def add_beam_between(bm, uv_layer, p0, p1, width, height, mat_idx=0, bevel_w=0.14, uv_scale=0.05):
    v0 = Vector(p0)
    v1 = Vector(p1)
    dv = v1 - v0
    length = dv.length
    if length < 1e-4:
        return
    mid = (v0 + v1) * 0.5
    q = dv.normalized().to_track_quat("X", "Z")
    xf = Matrix.Translation(mid) @ q.to_matrix().to_4x4()
    add_beveled_box(bm, uv_layer, (length, width, height), xf, mat_idx=mat_idx, bevel_w=bevel_w, segs=1, uv_scale=uv_scale)


def add_sculpted_snow_drift(
    bm, uv_layer, center, rad_xyz, mat_idx, segs_u=18, segs_v=7,
    seed=201, uv_scale=0.028, tilt_deg=(0.0, 0.0, 0.0), z_floor=-44.0, r_max=319.5,
):
    cx, cy, cz = center
    rx, ry, rz = rad_xyz
    rot = Euler((math.radians(tilt_deg[0]), math.radians(tilt_deg[1]), math.radians(tilt_deg[2])), "XYZ").to_matrix().to_4x4()
    c_vec = Vector((cx, cy, cz))

    def eval_pt(ux, uy, uz):
        ang = math.atan2(uy, ux)
        # Sleek wind-drifted crescent / tapered dune contour
        f_lobe = 1.0 + 0.14 * math.cos(ang * 2.0 + seed * 0.5) + 0.08 * math.sin(ang * 3.0 - seed * 0.9)
        lp = Vector((ux * rx * f_lobe, uy * ry * f_lobe, uz * rz))
        wp = c_vec + (rot @ lp)
        d = fbm3(wp.x * 0.045, wp.y * 0.045, wp.z * 0.06, octaves=3, seed=seed) * 1.35
        d += (ridged3(wp.x * 0.075, wp.y * 0.075, wp.z * 0.08, octaves=2, seed=seed + 23) - 0.45) * 0.85
        ndir = (rot @ Vector((ux, uy, uz))).normalized()
        wp += ndir * d
        if wp.z < z_floor:
            wp.z = z_floor
        # Clamp strictly inside R_OUTER so snow never breaks the 640m radial envelope
        rad_xy = math.hypot(wp.x, wp.y)
        if rad_xy > r_max:
            sc = r_max / rad_xy
            wp.x *= sc
            wp.y *= sc
        return wp

    rings = []
    for iv in range(1, segs_v):
        phi = math.pi * (iv / float(segs_v)) - math.pi * 0.5
        cp, sp = math.cos(phi), math.sin(phi)
        row = []
        for iu in range(segs_u):
            th = 2.0 * math.pi * (iu / float(segs_u))
            row.append(bm.verts.new(eval_pt(cp * math.cos(th), cp * math.sin(th), sp)))
        rings.append(row)
    v_bot = bm.verts.new(eval_pt(0.0, 0.0, -1.0))
    v_top = bm.verts.new(eval_pt(0.0, 0.0, 1.0))

    def set_snow_uv(f):
        for lp in f.loops:
            vc = lp.vert.co
            lp[uv_layer].uv = (vc.x * uv_scale, vc.y * uv_scale)

    for iu in range(segs_u):
        inext = (iu + 1) % segs_u
        fb = bm.faces.new((v_bot, rings[0][inext], rings[0][iu]))
        fb.material_index = mat_idx
        fb.smooth = True
        set_snow_uv(fb)
        ft = bm.faces.new((v_top, rings[-1][iu], rings[-1][inext]))
        ft.material_index = mat_idx
        ft.smooth = True
        set_snow_uv(ft)
    for iv in range(len(rings) - 1):
        r0, r1 = rings[iv], rings[iv + 1]
        for iu in range(segs_u):
            inext = (iu + 1) % segs_u
            f = bm.faces.new((r0[iu], r0[inext], r1[inext], r1[iu]))
            f.material_index = mat_idx
            f.smooth = True
            set_snow_uv(f)


# ==============================================================================
# 4. MONUMENTAL EPISODE VII STARKILLER SOLAR COLLECTOR APERTURE PIT BUILDER
# ==============================================================================

def build_collector_pit():
    clear_scene()
    print("=== Generating 2K/1K PBR textures in", TEX_DIR, "===")
    tp = generate_collector_pit_textures(TEX_DIR)

    MAT_ARMOR = 0
    MAT_CONC = 1
    MAT_MACH = 2
    MAT_SNOW = 3
    MAT_CRIMSON = 4
    MAT_INCAND = 5
    MAT_ABYSS = 6

    mats = [
        make_pbr_mat("Mat_SKPit_DarkArmor", tp["armor_alb"], tp["armor_nrm"], tp["armor_orm"], nrm_strength=1.25),
        make_pbr_mat("Mat_SKPit_BrutalistConcrete", tp["conc_alb"], tp["conc_nrm"], tp["conc_orm"], nrm_strength=1.30),
        make_pbr_mat("Mat_SKPit_HeavyMachinery", tp["mach_alb"], tp["mach_nrm"], tp["mach_orm"], nrm_strength=1.25),
        make_pbr_mat("Mat_SKPit_SnowCrust", tp["snow_alb"], tp["snow_nrm"], tp["snow_orm"], nrm_strength=1.10),
        make_pbr_mat("Mat_SKPit_PlasmaCrimson", tp["crim_alb"], emi_path=tp["crim_emi"], metallic=0.14, roughness=0.26, emi_str=6.8),
        make_pbr_mat("Mat_SKPit_PlasmaIncandescent", tp["inc_alb"], emi_path=tp["inc_emi"], metallic=0.08, roughness=0.20, emi_str=11.0),
        make_pbr_mat("Mat_SKPit_AbyssalCore", tp["abyss_alb"], nrm_path=tp["abyss_nrm"], emi_path=tp["abyss_emi"], metallic=0.42, roughness=0.62, nrm_strength=1.25, emi_str=2.6),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # --------------------------------------------------------------------------
    # SYSTEMS 1, 2, 3 & 6 MAIN UNIFIED WATERTIGHT CONCENTRIC RING SHELL (72-SEG)
    # Welded continuously from outer base skirt (R=320m, Z=-45m) -> outer ground
    # rim (Z=0.0m) -> stepped concrete embankment -> beveled blast rim (R=265m)
    # -> recessed walkway trench (R=235.6..198m) -> iris collar (R=195m) ->
    # 6-tier shadowed abyssal collector shaft -> incandescent core aperture ->
    # closed underside seal ring back to (R=320m, Z=-45m)!
    # --------------------------------------------------------------------------
    unified_shell_profile = [
        # System 1: Brutalist concrete outer retaining embankment (R = 320m -> 267.5m)
        (320.0, Z_SKIRT, MAT_CONC),
        (317.5, -32.0, MAT_CONC),
        (313.5, -18.0, MAT_CONC),
        (308.0, -5.0, MAT_CONC),
        (304.0, 0.0, MAT_CONC),      # Outer ground rim right at Z = 0.0m
        (294.0, 1.8, MAT_CONC),      # Wide snow-dusted retaining terrace berm
        (289.5, 6.2, MAT_CONC),
        (282.0, 7.6, MAT_CONC),      # Mid brutalist setback walkway ledge
        (277.5, 12.8, MAT_CONC),
        (267.8, 13.8, MAT_ARMOR),    # Seat under dark-gunmetal blast rim
        # System 2: Beveled stepped dark-gunmetal blast rim (R = 265m -> 235.6m)
        (266.2, 18.2, MAT_ARMOR),
        (265.0, 21.8, MAT_ARMOR),    # Iconic beveled dark-gunmetal blast rim R = 265m
        (262.8, 24.2, MAT_ARMOR),    # Raised outer blast parapet lip
        (259.6, 24.2, MAT_ARMOR),
        (258.5, 23.0, MAT_ARMOR),    # Wide armored rim perimeter patrol deck
        (242.0, 23.0, MAT_ARMOR),
        (240.8, 25.0, MAT_ARMOR),    # Raised inner parapet lip bordering walkway trench
        (237.2, 25.0, MAT_ARMOR),
        (235.6, 23.4, MAT_ARMOR),    # Beveled chamfer dropping into maintenance trench
        (235.6, 9.5, MAT_ARMOR),     # Outer wall of recessed maintenance walkway trench
        # System 3: Recessed maintenance walkway trench (R = 235.6m -> 198m) & Iris Collar (R = 195m)
        (229.0, 9.5, MAT_MACH),
        (228.0, 8.2, MAT_MACH),      # Recessed central cable drainage channel
        (206.0, 8.2, MAT_MACH),
        (205.0, 9.5, MAT_ARMOR),
        (198.0, 9.5, MAT_ARMOR),
        (198.0, 23.6, MAT_ARMOR),    # Inner trench bulkhead climbing to iris collar deck
        (195.0, 24.8, MAT_ARMOR),    # Iris collar outer lip R = 195.0m
        (185.5, 24.8, MAT_ARMOR),    # Armored iris collar housing crown
        (184.0, 22.8, MAT_ARMOR),
        (184.0, 15.0, MAT_ARMOR),    # Inner wall housing shutter actuators
        # System 6: Deep Shadowed Abyssal Collector Shaft descending to Z = -45.0m
        (158.0, 15.0, MAT_ARMOR),
        (156.0, 13.0, MAT_ARMOR),
        (156.0, 4.5, MAT_ARMOR),     # Tier 1 vertical shadowed gallery
        (142.0, 4.5, MAT_ARMOR),     # Terrace ledge 1
        (140.5, 2.8, MAT_ARMOR),
        (140.5, -6.5, MAT_ARMOR),    # Tier 2 shadowed coil gallery
        (124.0, -6.5, MAT_ARMOR),    # Terrace ledge 2
        (122.5, -8.2, MAT_ARMOR),
        (122.5, -17.5, MAT_ARMOR),   # Tier 3 shadowed heat-exchanger gallery
        (106.0, -17.5, MAT_ARMOR),   # Terrace ledge 3
        (104.5, -19.2, MAT_ARMOR),
        (104.5, -28.0, MAT_ARMOR),   # Tier 4 deep coil gallery
        (88.0, -28.0, MAT_ARMOR),    # Terrace ledge 4
        (86.5, -29.6, MAT_ARMOR),
        (86.5, -37.2, MAT_ARMOR),    # Tier 5 superheated lower induction throat
        (68.0, -37.2, MAT_ARMOR),    # Terrace ledge 5
        (66.5, -38.8, MAT_ARMOR),
        (66.5, -43.5, MAT_ARMOR),    # Abyssal energy aperture rim collar
        (58.5, -43.5, MAT_INCAND),   # Central incandescent energy aperture ring
        (56.0, -40.8, MAT_INCAND),
        (47.5, -40.8, MAT_INCAND),
        (44.0, -43.4, MAT_INCAND),
        (40.5, Z_SKIRT, MAT_CONC),   # Closes automatically back to (320.0, Z_SKIRT) underside seal!
    ]
    add_lathe_multi_mat(bm, uv, unified_shell_profile, segs=RADIAL_SEGS, u_rep=48.0, v_scale=0.032, close_loop=True)

    # 24 Massive Radial Brutalist Concrete Retaining Buttresses (every 15 deg)
    for bi in range(24):
        ang = math.radians(bi * 15.0)
        rot_b = Matrix.Rotation(ang, 4, "Z")
        is_pylon_bay = (bi % 2 == 0)

        # Heavy lower counterfort pier anchoring from Z = -45.0m out to R = 319.8m
        w_bot = 21.0 if is_pylon_bay else 15.5
        w_top = 15.5 if is_pylon_bay else 11.2
        add_tapered_box(
            bm, uv, (46.0, w_bot), (30.0, w_top), Z_SKIRT, 14.8,
            rot_b @ Matrix.Translation((295.0, 0.0, 0.0)), mat_idx=MAT_CONC,
            bevel_w=0.65, segs=1, top_offset_xy=(-9.5, 0.0), uv_scale=0.032,
        )
        # Beveled dark-gunmetal armor cap plate crowning each concrete buttress shoulder
        add_tapered_box(
            bm, uv, (28.0, w_top + 0.8), (22.0, w_top - 1.4), 14.5, 17.6,
            rot_b @ Matrix.Translation((283.5, 0.0, 0.0)), mat_idx=MAT_ARMOR,
            bevel_w=0.42, segs=1, top_offset_xy=(-2.5, 0.0), uv_scale=0.032,
        )
        # Recessed thermal exhaust vent louver on outer sloped concrete face
        if not is_pylon_bay:
            add_beveled_box(
                bm, uv, (2.2, 8.8, 3.6),
                rot_b @ Matrix.Translation((301.0, 0.0, 4.8)) @ Matrix.Rotation(math.radians(28.0), 4, "Y"),
                mat_idx=MAT_MACH, bevel_w=0.18, uv_scale=0.06,
            )
            add_beveled_box(
                bm, uv, (1.0, 7.2, 1.5),
                rot_b @ Matrix.Translation((301.8, 0.0, 4.8)) @ Matrix.Rotation(math.radians(28.0), 4, "Y"),
                mat_idx=MAT_CRIMSON, bevel_w=0.06, uv_scale=0.08,
            )

    # Sculpted Wind-Swept Alpine Snow Drift Banks & Cornices hugging concrete embankment & rim
    for si in range(24):
        ang = math.radians(si * 15.0 + 7.5)
        rot_s = Matrix.Rotation(ang, 4, "Z")
        # Outer ground-rim snowbank around R = 299m, Z = 0.0..+3.5m
        p_outer = rot_s @ Vector((298.5, 0.0, 1.4))
        add_sculpted_snow_drift(
            bm, uv, (p_outer.x, p_outer.y, p_outer.z), (11.5, 22.0, 3.4),
            mat_idx=MAT_SNOW, segs_u=16, segs_v=6, seed=7101 + si * 29,
            uv_scale=0.028, tilt_deg=(0.0, 9.0, math.degrees(ang)), z_floor=-2.8, r_max=316.0,
        )
        # Upper embankment leeward snow cornice banked against blast rim wall
        if si % 2 == 0:
            p_mid = rot_s @ Vector((278.5, 2.5, 11.2))
            add_sculpted_snow_drift(
                bm, uv, (p_mid.x, p_mid.y, p_mid.z), (8.6, 17.5, 2.8),
                mat_idx=MAT_SNOW, segs_u=14, segs_v=6, seed=7301 + si * 31,
                uv_scale=0.030, tilt_deg=(0.0, 15.0, math.degrees(ang)), z_floor=7.4, r_max=292.0,
            )
            # Crisp wind-dusted snow drift strip along outer blast-rim deck parapet
            p_rim = rot_s @ Vector((254.0, -3.5, 24.4))
            add_sculpted_snow_drift(
                bm, uv, (p_rim.x, p_rim.y, p_rim.z), (6.2, 13.5, 1.75),
                mat_idx=MAT_SNOW, segs_u=14, segs_v=5, seed=7501 + si * 37,
                uv_scale=0.034, tilt_deg=(0.0, 4.0, math.degrees(ang)), z_floor=23.6, r_max=263.0,
            )

    # --------------------------------------------------------------------------
    # SYSTEM 2 DETAILS: BEVELED BLAST RIM LOUVERS, SUBSTATIONS & TURBOLASERS
    # --------------------------------------------------------------------------
    # Outer Blast Rim Machined Cooling Louver Collar + Glowing Perimeter Containment Band (closed 3D rings)
    add_lathe_closed_band(bm, uv, 265.2, 267.4, 15.4, 20.0, segs=RADIAL_SEGS, mat_idx=MAT_MACH, u_rep=64.0, v_scale=0.06)
    add_lathe_closed_band(bm, uv, 266.8, 267.75, 16.9, 18.4, segs=RADIAL_SEGS, mat_idx=MAT_CRIMSON, u_rep=54.0, v_scale=0.14)
    # Stepped double heat-radiator trim collars along the outer blast rim lip
    for r_tr, z_tr in [(263.5, 23.5), (260.4, 24.5), (239.0, 25.3)]:
        add_lathe_closed_band(bm, uv, r_tr - 0.55, r_tr + 0.55, z_tr - 0.5, z_tr + 0.65, segs=RADIAL_SEGS, mat_idx=MAT_MACH, u_rep=60.0, v_scale=0.08)

    # 12 Mid-Bay Cryo-Capacitor Substations, 24 Blast Deflectors & 6 Twin Heavy Turbolaser Turrets
    for mi in range(12):
        ang = math.radians(mi * 30.0 + 15.0)
        rot_m = Matrix.Rotation(ang, 4, "Z")

        # Substation armored housing block seated on outer blast rim terrace
        add_tapered_box(
            bm, uv, (18.0, 22.0), (13.5, 17.5), 22.8, 31.2,
            rot_m @ Matrix.Translation((251.5, 0.0, 0.0)), mat_idx=MAT_ARMOR,
            bevel_w=0.45, segs=1, uv_scale=0.034,
        )
        # Recessed glowing crimson heat-sink strip on outer substation face
        add_beveled_box(
            bm, uv, (1.1, 12.8, 2.2),
            rot_m @ Matrix.Translation((259.6, 0.0, 26.8)), mat_idx=MAT_CRIMSON,
            bevel_w=0.06, uv_scale=0.10,
        )
        # Twin 24-seg high-voltage cryo-capacitor drums flanking each substation
        for sy in (-13.5, 13.5):
            xf_cd = rot_m @ Matrix.Translation((253.0, sy, 22.5))
            add_lathe(
                bm, uv, [(4.2, 0.0), (4.2, 7.6), (3.5, 8.8), (2.5, 8.8)],
                segs=24, mat_idx=MAT_MACH, xform=xf_cd, cap_bot=False, cap_top=True, u_rep=2.0, v_scale=0.06,
            )
            add_lathe_closed_band(bm, uv, 3.9, 4.38, 4.4, 5.8, segs=24, mat_idx=MAT_CRIMSON, xform=xf_cd, u_rep=2.0, v_scale=0.14)
            # Angled First Order blast deflector vane guarding outer deck
            add_tapered_box(
                bm, uv, (3.2, 10.5), (1.6, 8.8), 23.0, 28.4,
                rot_m @ Matrix.Translation((262.0, sy * 1.12, 0.0)) @ Matrix.Rotation(math.radians(-16.0), 4, "Y"),
                mat_idx=MAT_ARMOR, bevel_w=0.18, uv_scale=0.04,
            )

        # 6 Perimeter First Order Heavy Twin Turbolaser Batteries perched atop alternating substations
        if mi % 2 == 0:
            xf_t = rot_m @ Matrix.Translation((251.5, 0.0, 31.0))
            add_lathe(
                bm, uv, [(6.4, 0.0), (5.8, 2.2), (5.0, 2.8)],
                segs=24, mat_idx=MAT_ARMOR, xform=xf_t, cap_bot=False, cap_top=True, u_rep=3.0, v_scale=0.05,
            )
            add_tapered_box(
                bm, uv, (9.4, 10.4), (6.6, 7.8), 2.6, 8.2, xf_t,
                mat_idx=MAT_ARMOR, bevel_w=0.28, uv_scale=0.04,
            )
            # Twin 24-seg long-barrel heavy turbolaser cannons pointing skyward-outward
            for sy_g in (-1.85, 1.85):
                p0_g = xf_t @ Vector((4.2, sy_g, 5.6))
                p1_g = xf_t @ Vector((18.5, sy_g, 11.4))
                add_tube_between(bm, uv, p0_g, p1_g, 0.85, 0.46, segs=24, mat_idx=MAT_MACH)
                # Recoil cooling shroud collar at barrel base
                p_mid = p0_g.lerp(p1_g, 0.34)
                add_tube_between(bm, uv, p0_g, p_mid, 1.18, 1.05, segs=24, mat_idx=MAT_ARMOR)

    # --------------------------------------------------------------------------
    # SYSTEM 3 DETAILS: RECESSED WALKWAY TRENCH CONDUITS, CATWALK & TRUSSES
    # --------------------------------------------------------------------------
    # 3 Concentric Heavy Industrial Cryo-Plasma Conduit Pipes running along recessed trench (72-seg!)
    add_torus_ring(bm, uv, 231.5, 1.55, 13.5, major_segs=RADIAL_SEGS, minor_segs=12, mat_idx=MAT_MACH, u_rep=56.0, v_rep=2.0)
    add_torus_ring(bm, uv, 225.0, 1.85, 10.6, major_segs=RADIAL_SEGS, minor_segs=12, mat_idx=MAT_MACH, u_rep=56.0, v_rep=2.0)
    add_torus_ring(bm, uv, 203.2, 1.70, 11.0, major_segs=RADIAL_SEGS, minor_segs=12, mat_idx=MAT_MACH, u_rep=52.0, v_rep=2.0)

    # Glowing Crimson-Orange Recessed Power Bus Strips along inner & outer trench bulkheads (closed 3D rings!)
    add_lathe_closed_band(bm, uv, 197.8, 198.6, 13.0, 15.6, segs=RADIAL_SEGS, mat_idx=MAT_CRIMSON, u_rep=48.0, v_scale=0.14)
    add_lathe_closed_band(bm, uv, 234.9, 235.8, 16.5, 18.4, segs=RADIAL_SEGS, mat_idx=MAT_CRIMSON, u_rep=52.0, v_scale=0.14)

    # Concentric Mid-Trench Maintenance Catwalk Deck & Safety Guardrail Rings (72-seg)
    add_lathe_closed_band(bm, uv, 213.5, 219.5, 17.6, 18.4, segs=RADIAL_SEGS, mat_idx=MAT_MACH, u_rep=54.0, v_scale=0.08)
    for r_rail in (213.8, 219.2):
        add_torus_ring(bm, uv, r_rail, 0.24, 19.7, major_segs=RADIAL_SEGS, minor_segs=8, mat_idx=MAT_MACH, u_rep=48.0, v_rep=1.0)

    # 36 Radial Overhead Structural Steel Warren-Truss Gantry Bridges spanning the trench (every 10 deg!)
    for ti in range(36):
        ang = math.radians(ti * 10.0)
        rot_t = Matrix.Rotation(ang, 4, "Z")

        # Skip only direct overlaps inside the massive pylon anchor piers (every 30 deg = ti % 3 == 0),
        # keeping 24 exposed structural trusses (2 per inter-pylon bay) + heavy trench wall ribs!
        if ti % 3 != 0:
            # Upper & lower steel box-girder truss chords (port & starboard truss frames)
            for sy in (-2.2, 2.2):
                p_bot_out = rot_t @ Vector((235.8, sy, 18.0))
                p_bot_in = rot_t @ Vector((197.8, sy, 18.0))
                p_top_out = rot_t @ Vector((235.8, sy, 22.2))
                p_top_in = rot_t @ Vector((197.8, sy, 22.2))
                add_beam_between(bm, uv, p_bot_out, p_bot_in, 0.72, 0.85, mat_idx=MAT_MACH, bevel_w=0.10)
                add_beam_between(bm, uv, p_top_out, p_top_in, 0.72, 0.85, mat_idx=MAT_MACH, bevel_w=0.10)
                # 5 diagonal Warren-truss web struts per side
                n_w = 5
                for wi in range(n_w):
                    f0 = wi / float(n_w)
                    f1 = (wi + 1) / float(n_w)
                    if wi % 2 == 0:
                        a_pt = p_bot_out.lerp(p_bot_in, f0)
                        b_pt = p_top_out.lerp(p_top_in, f1)
                    else:
                        a_pt = p_top_out.lerp(p_top_in, f0)
                        b_pt = p_bot_out.lerp(p_bot_in, f1)
                    add_beam_between(bm, uv, a_pt, b_pt, 0.45, 0.48, mat_idx=MAT_MACH, bevel_w=0.06)
            # Central walkway deck slab suspended inside the gantry truss
            add_beveled_box(
                bm, uv, (38.0, 4.4, 0.65),
                rot_t @ Matrix.Translation((216.8, 0.0, 18.2)), mat_idx=MAT_ARMOR,
                bevel_w=0.08, uv_scale=0.05,
            )
            # Support pier columns down to trench floor under the concentric catwalk
            for sy in (-2.1, 2.1):
                add_beam_between(
                    bm, uv,
                    rot_t @ Vector((216.5, sy, 8.2)),
                    rot_t @ Vector((216.5, sy, 18.0)),
                    0.85, 0.85, mat_idx=MAT_MACH, bevel_w=0.10,
                )

        # Outer & inner trench bulkhead vertical structural stiffener ribs (all 36 stations)
        add_tapered_box(
            bm, uv, (2.8, 2.2), (1.6, 1.6), 9.4, 24.4,
            rot_t @ Matrix.Translation((234.4, 0.0, 0.0)), mat_idx=MAT_MACH, bevel_w=0.14, uv_scale=0.05,
        )
        add_tapered_box(
            bm, uv, (2.6, 2.0), (1.5, 1.5), 9.4, 24.0,
            rot_t @ Matrix.Translation((199.2, 0.0, 0.0)), mat_idx=MAT_MACH, bevel_w=0.14, uv_scale=0.05,
        )

    # --------------------------------------------------------------------------
    # SYSTEM 4: 24 SEGMENTED ANGLED ARMORED IRIS SHUTTER BLADES (R = 195m -> 144m)
    # Overlapping spiral superweapon aperture shutter blades ringing the core!
    # --------------------------------------------------------------------------
    for ii in range(24):
        ang = math.radians(ii * 15.0 + 7.5)
        rot_i = Matrix.Rotation(ang, 4, "Z")

        # Pivot socket & heavy 24-seg cylindrical hinge housing at R = 190m
        xf_hinge = rot_i @ Matrix.Translation((190.0, 0.0, 21.5)) @ Matrix.Rotation(math.radians(90.0), 4, "X")
        add_lathe(
            bm, uv, [(3.6, -9.0), (3.8, -7.2), (3.2, 7.2), (3.6, 9.0)],
            segs=24, mat_idx=MAT_MACH, xform=xf_hinge, cap_bot=True, cap_top=True, u_rep=2.0, v_scale=0.06,
        )

        # Overlapping spiral iris blade orientation: yawed 15 deg tangentially + pitched 10 deg down into pit
        xf_blade = (
            rot_i
            @ Matrix.Translation((171.0, 3.8, 21.6))
            @ Matrix.Rotation(math.radians(15.0), 4, "Z")
            @ Matrix.Rotation(math.radians(10.0), 4, "Y")
        )
        # Primary sculpted trapezoidal beveled armor leaf (protrudes inward to R ~ 144m!)
        blade_poly = [
            (22.0, -16.0),
            (22.0, 15.0),
            (-24.0, 9.5),
            (-28.5, -2.5),
            (-16.0, -14.5),
        ]
        add_prism_extrude(
            bm, uv, MAT_ARMOR, blade_poly, -2.4, 2.2,
            xform=xf_blade, bevel_w=0.45, segs=1, uv_scale=0.032,
        )
        # Upper stepped secondary blast-shield heat plate mounted on blade top
        top_poly = [
            (17.0, -11.5),
            (17.0, 10.5),
            (-19.5, 6.2),
            (-22.5, -1.8),
            (-12.5, -10.5),
        ]
        add_prism_extrude(
            bm, uv, MAT_ARMOR, top_poly, 2.0, 3.8,
            xform=xf_blade, bevel_w=0.30, segs=1, uv_scale=0.034,
        )
        # Twin dorsal dark-steel structural reinforcement spines running along shutter blade
        for sy_sp in (-5.2, 4.4):
            add_beveled_box(
                bm, uv, (38.0, 2.2, 2.1),
                xf_blade @ Matrix.Translation((-2.0, sy_sp, 4.1)), mat_idx=MAT_MACH,
                bevel_w=0.18, uv_scale=0.05,
            )
        # Glowing crimson-orange plasma-sealed inner tip strip along underside leading edge
        add_beveled_box(
            bm, uv, (3.2, 13.0, 1.3),
            xf_blade @ Matrix.Translation((-24.5, 2.5, -1.6)) @ Matrix.Rotation(math.radians(-18.0), 4, "Z"),
            mat_idx=MAT_CRIMSON, bevel_w=0.08, uv_scale=0.10,
        )
        # Twin 24-seg hydraulic shutter actuator cylinders driving blade from iris collar
        for sy_act in (-7.2, 7.2):
            p_a0 = rot_i @ Vector((195.5, sy_act, 24.2))
            p_a1 = xf_blade @ Vector((8.0, sy_act * 0.85, 3.8))
            p_am = p_a0.lerp(p_a1, 0.56)
            add_tube_between(bm, uv, p_a0, p_am, 1.35, 1.25, segs=24, mat_idx=MAT_MACH)
            add_tube_between(bm, uv, p_am, p_a1, 0.82, 0.82, segs=24, mat_idx=MAT_ARMOR)

    # --------------------------------------------------------------------------
    # SYSTEM 5: 12 COLOSSAL INWARD-LEANING MAGNETIC PLASMA FOCUS PYLONS (75m TALL!)
    # Evenly spaced every 30 deg, rising from Z = +5.0m to Z = +80.0m, leaning
    # dramatically inward toward the central solar plasma beam!
    # --------------------------------------------------------------------------
    for pi in range(12):
        ang = math.radians(pi * 30.0)
        rot_p = Matrix.Rotation(ang, 4, "Z")

        # 5a. Monumental Foundation Pier Bridge anchoring pylon across trench & blast rim
        add_tapered_box(
            bm, uv, (64.0, 28.0), (50.0, 22.0), 5.0, 26.5,
            rot_p @ Matrix.Translation((238.0, 0.0, 0.0)), mat_idx=MAT_ARMOR,
            bevel_w=0.65, segs=1, top_offset_xy=(-6.0, 0.0), uv_scale=0.030,
        )
        # Massive outer pier footing linking cleanly into the outer embankment down to Z = -12m
        add_tapered_box(
            bm, uv, (30.0, 24.0), (22.0, 18.0), -12.0, 24.0,
            rot_p @ Matrix.Translation((274.0, 0.0, 0.0)), mat_idx=MAT_ARMOR,
            bevel_w=0.55, segs=1, top_offset_xy=(-5.0, 0.0), uv_scale=0.030,
        )

        # 5b. Sculpted Multi-Tiered Inward-Leaning Pylon Main Spine (Z = +22m -> +77.5m)
        # Lower leaning pylon torso (Z = 22 -> 46, leans inward from R=228 -> R=204)
        add_tapered_box(
            bm, uv, (34.0, 21.0), (27.0, 16.5), 22.0, 46.0,
            rot_p @ Matrix.Translation((228.0, 0.0, 0.0)), mat_idx=MAT_ARMOR,
            bevel_w=0.60, segs=1, top_offset_xy=(-24.0, 0.0), uv_scale=0.030,
        )
        # Upper leaning pylon torso (Z = 44 -> 68, leans inward from R=205 -> R=178)
        add_tapered_box(
            bm, uv, (26.0, 16.2), (20.0, 12.2), 44.0, 68.0,
            rot_p @ Matrix.Translation((205.0, 0.0, 0.0)), mat_idx=MAT_ARMOR,
            bevel_w=0.50, segs=1, top_offset_xy=(-27.0, 0.0), uv_scale=0.030,
        )
        # Crown armored emitter head casing (Z = 65.5 -> 78.2, thrusts inward to R=163)
        add_tapered_box(
            bm, uv, (21.5, 13.4), (16.5, 9.6), 65.5, 78.2,
            rot_p @ Matrix.Translation((178.0, 0.0, 0.0)), mat_idx=MAT_ARMOR,
            bevel_w=0.45, segs=1, top_offset_xy=(-13.0, 0.0), uv_scale=0.032,
        )
        # Crown top armor crest plate & telemetry beacon mast reaching exactly Z = +80.0m!
        add_tapered_box(
            bm, uv, (12.5, 7.6), (8.2, 4.8), 77.6, 80.0,
            rot_p @ Matrix.Translation((166.0, 0.0, 0.0)), mat_idx=MAT_ARMOR,
            bevel_w=0.22, segs=1, top_offset_xy=(-1.8, 0.0), uv_scale=0.04,
        )

        # 5c. Layered Port & Starboard Beveled Cheek Armor Plates (with recessed mechanical reveal & crimson seam!)
        for sy in (-1.0, 1.0):
            # Lower cheek armor slab
            add_tapered_box(
                bm, uv, (26.0, 3.8), (20.0, 3.0), 24.5, 45.5,
                rot_p @ Matrix.Translation((228.5, sy * 10.6, 0.0)), mat_idx=MAT_ARMOR,
                bevel_w=0.35, top_offset_xy=(-21.5, -sy * 1.8), uv_scale=0.032,
            )
            # Upper cheek armor mandible plate
            add_tapered_box(
                bm, uv, (20.5, 3.2), (16.5, 2.4), 46.5, 69.0,
                rot_p @ Matrix.Translation((204.5, sy * 8.4, 0.0)), mat_idx=MAT_ARMOR,
                bevel_w=0.30, top_offset_xy=(-25.0, -sy * 1.6), uv_scale=0.034,
            )
            # Glowing crimson-orange side conduit channel recessed between armor cheeks
            add_beveled_box(
                bm, uv, (2.2, 1.0, 40.0),
                rot_p @ Matrix.Translation((204.0, sy * 8.0, 47.0)) @ Matrix.Rotation(math.radians(-44.0), 4, "Y"),
                mat_idx=MAT_CRIMSON, bevel_w=0.08, uv_scale=0.08,
            )
            # 5 stacked side cooling radiator louver fins along each pylon flank
            for fk in range(5):
                fz = 29.0 + fk * 8.2
                fr = 229.0 - (fz - 22.0) * 1.05
                add_beveled_box(
                    bm, uv, (11.5 - fk * 0.7, 2.6, 1.6),
                    rot_p @ Matrix.Translation((fr + 6.5, sy * (9.2 - fk * 0.55), fz)),
                    mat_idx=MAT_MACH, bevel_w=0.14, uv_scale=0.06,
                )

        # 5d. Dorsal Spine Cooling Radiator Fins (8 monumental stacked heat-sink fins along outer back!)
        for dk in range(8):
            dz = 26.0 + dk * 6.4
            dr = 244.0 - (dz - 22.0) * 1.06
            fw = 13.8 - dk * 0.65
            fl = 8.4 - dk * 0.35
            add_beveled_box(
                bm, uv, (fl, fw, 2.1),
                rot_p @ Matrix.Translation((dr, 0.0, dz)) @ Matrix.Rotation(math.radians(16.0), 4, "Y"),
                mat_idx=MAT_MACH, bevel_w=0.18, uv_scale=0.055,
            )

        # 5e. Twin Colossal Rear Hydraulic Pistons + Twin Lower Inward Stabilizer Pistons (24-seg!)
        for sy_p in (-6.8, 6.8):
            # Rear heavy elevation hydraulic piston bracing pylon dorsal shoulder to outer pier
            p_base = rot_p @ Vector((271.0, sy_p * 1.15, 22.5))
            p_head = rot_p @ Vector((216.0, sy_p * 0.92, 53.0))
            p_mid = p_base.lerp(p_head, 0.54)
            # Anchor clevis blocks
            add_beveled_box(bm, uv, (5.5, 4.2, 4.2), rot_p @ Matrix.Translation((271.0, sy_p * 1.15, 22.5)), mat_idx=MAT_MACH, bevel_w=0.22)
            add_beveled_box(bm, uv, (5.0, 3.8, 4.0), rot_p @ Matrix.Translation((216.0, sy_p * 0.92, 53.0)), mat_idx=MAT_MACH, bevel_w=0.22)
            # Outer heavy hydraulic barrel + flanged collar + inner piston shaft
            add_tube_between(bm, uv, p_base, p_mid, 2.25, 2.15, segs=24, mat_idx=MAT_MACH)
            add_tube_between(bm, uv, p_mid, p_mid.lerp(p_head, 0.10), 2.55, 2.55, segs=24, mat_idx=MAT_ARMOR)
            add_tube_between(bm, uv, p_mid, p_head, 1.35, 1.35, segs=24, mat_idx=MAT_ARMOR)

            # Inner lower hydraulic shock-brace strut gripping iris collar
            q_base = rot_p @ Vector((196.5, sy_p * 0.85, 23.5))
            q_head = rot_p @ Vector((199.5, sy_p * 0.80, 44.5))
            q_mid = q_base.lerp(q_head, 0.55)
            add_tube_between(bm, uv, q_base, q_mid, 1.55, 1.48, segs=24, mat_idx=MAT_MACH)
            add_tube_between(bm, uv, q_mid, q_head, 0.95, 0.95, segs=24, mat_idx=MAT_ARMOR)

        # 5f. Twin Arched Cryo-Plasma Feeder Conduits from Outer Capacitor Drums into Pylon Flanks (24-seg!)
        xf_pcap = rot_p @ Matrix.Translation((285.5, 0.0, 12.0))
        add_lathe(
            bm, uv, [(7.2, 0.0), (7.2, 13.5), (6.0, 15.8), (4.2, 15.8)],
            segs=24, mat_idx=MAT_MACH, xform=xf_pcap, cap_bot=False, cap_top=True, u_rep=3.0, v_scale=0.055,
        )
        add_lathe_closed_band(bm, uv, 6.8, 7.45, 7.6, 10.4, segs=24, mat_idx=MAT_CRIMSON, xform=xf_pcap, u_rep=3.0, v_scale=0.14)
        for sy_c in (-9.6, 9.6):
            pts_feed = [
                rot_p @ Vector((284.0, sy_c * 0.55, 22.0)),
                rot_p @ Vector((274.0, sy_c, 31.0)),
                rot_p @ Vector((252.0, sy_c * 1.05, 38.0)),
                rot_p @ Vector((224.0, sy_c * 0.92, 41.5)),
            ]
            add_curved_pipe(bm, uv, pts_feed, 1.65, segs=24, mat_idx=MAT_MACH, uv_scale=0.055)

        # 5g. Glowing Crimson-Orange Inner Belly Plasma Energy Conduit Channel (Z = 20m -> 69m)
        # Armored recessed channel rails framing the blazing crimson core
        for sy_r in (-3.6, 3.6):
            add_beveled_box(
                bm, uv, (3.2, 1.6, 56.0),
                rot_p @ Matrix.Translation((195.0, sy_r, 45.0)) @ Matrix.Rotation(math.radians(-45.5), 4, "Y"),
                mat_idx=MAT_MACH, bevel_w=0.16, uv_scale=0.05,
            )
        add_beveled_box(
            bm, uv, (2.4, 5.6, 54.0),
            rot_p @ Matrix.Translation((194.2, 0.0, 45.2)) @ Matrix.Rotation(math.radians(-45.5), 4, "Y"),
            mat_idx=MAT_CRIMSON, bevel_w=0.10, uv_scale=0.08,
        )
        # 6 heavy transverse dark-steel containment clamp bridges across the inner glowing conduit
        for ck in range(6):
            ct = (ck + 0.5) / 6.0
            cz = 25.0 + ct * 42.0
            cr = 214.0 - ct * 43.0
            add_beveled_box(
                bm, uv, (3.4, 9.2, 1.9),
                rot_p @ Matrix.Translation((cr, 0.0, cz)) @ Matrix.Rotation(math.radians(-45.5), 4, "Y"),
                mat_idx=MAT_MACH, bevel_w=0.14, uv_scale=0.055,
            )

        # 5h. Top Magnetic Plasma Focus Emitter Tip (projecting inward toward solar beam at Z = +71m!)
        xf_em = (
            rot_p
            @ Matrix.Translation((158.0, 0.0, 71.5))
            @ Matrix.Rotation(math.radians(-102.0), 4, "Y")
        )
        # Multi-stepped 24-seg magnetic choke focusing barrel
        add_lathe(
            bm, uv,
            [
                (5.4, -7.0), (5.4, -3.0), (6.2, -2.5), (6.2, -0.6),
                (5.0, 0.0), (5.0, 3.2), (5.7, 3.7), (5.7, 5.4),
                (4.4, 6.2), (4.4, 9.2), (3.5, 11.2),
            ],
            segs=24, mat_idx=MAT_MACH, xform=xf_em, cap_bot=False, cap_top=True, u_rep=3.0, v_scale=0.06,
        )
        # Incandescent molten plasma emitter core lens blazing inward toward the beam!
        add_lathe(
            bm, uv,
            [(3.3, 9.0), (3.6, 10.6), (2.9, 12.2)],
            segs=24, mat_idx=MAT_INCAND, xform=xf_em, cap_bot=False, cap_top=True, u_rep=2.0, v_scale=0.12,
        )
        # Glowing crimson induction ring wrapped around mid-barrel (closed 3D band!)
        add_lathe_closed_band(bm, uv, 4.8, 5.32, 0.5, 2.8, segs=24, mat_idx=MAT_CRIMSON, xform=xf_em, u_rep=3.0, v_scale=0.14)
        # 4 beveled magnetic field-focusing claw prongs bracketing the emitter nozzle
        for pk in range(4):
            pang = math.radians(pk * 90.0 + 45.0)
            xf_pr = xf_em @ Matrix.Rotation(pang, 4, "Z") @ Matrix.Translation((5.2, 0.0, 7.6))
            add_tapered_box(
                bm, uv, (2.2, 2.0), (1.1, 1.3), -4.5, 6.8,
                xf_pr, mat_idx=MAT_ARMOR, bevel_w=0.14, top_offset_xy=(-1.1, 0.0), uv_scale=0.05,
            )

    # --------------------------------------------------------------------------
    # SYSTEM 6 DETAILS: TERRACED PLASMA COLLECTOR COILS, HEAT-EXCHANGER GRILLES
    # & CENTRAL INCANDESCENT ENERGY APERTURE RING AT Z = -45.0m!
    # --------------------------------------------------------------------------
    # 5 Terraced Glowing Plasma Collector Coil Rings descending into the abyssal shaft (72-seg!)
    # Upper 3 rings burn fierce crimson-orange; lower 2 burn progressively hotter molten gold-orange!
    coil_specs = [
        (148.0, 9.0, 2.35, MAT_CRIMSON),
        (132.5, -1.8, 2.45, MAT_CRIMSON),
        (114.5, -12.6, 2.55, MAT_CRIMSON),
        (96.5, -23.4, 2.65, MAT_INCAND),
        (77.5, -33.2, 2.50, MAT_INCAND),
    ]
    for r_c, z_c, rad_c, mat_c in coil_specs:
        add_torus_ring(
            bm, uv, r_c, rad_c, z_c,
            major_segs=RADIAL_SEGS, minor_segs=12, mat_idx=mat_c, u_rep=42.0, v_rep=2.0,
        )
        # Closed 3D recessed dark-steel radiator grille backing collar behind each glowing coil
        add_lathe_closed_band(
            bm, uv, r_c + rad_c + 2.4, r_c + rad_c + 4.4, z_c - 3.6, z_c + 3.6,
            segs=RADIAL_SEGS, mat_idx=MAT_MACH, u_rep=56.0, v_scale=0.08,
        )

    # 24 Massive Vertical Abyssal Structural Spine Columns & 72 Heat-Exchanger Grille Louver Bays
    for ri in range(24):
        ang = math.radians(ri * 15.0)
        rot_r = Matrix.Rotation(ang, 4, "Z")

        # Stepped vertical structural rib cascading down all 5 terraces from Z=+15m to Z=-43.5m
        rib_tiers = [
            (153.5, 4.0, 15.5, 6.2, 4.6),
            (137.5, -7.0, 5.2, 6.6, 4.4),
            (119.5, -18.0, -5.8, 6.8, 4.2),
            (101.5, -28.5, -16.8, 6.8, 4.0),
            (83.5, -37.8, -27.2, 6.6, 3.8),
        ]
        for rr, rz0, rz1, rx_w, ry_w in rib_tiers:
            add_tapered_box(
                bm, uv, (rx_w, ry_w), (rx_w * 0.85, ry_w * 0.85), rz0, rz1,
                rot_r @ Matrix.Translation((rr, 0.0, 0.0)), mat_idx=MAT_MACH,
                bevel_w=0.22, uv_scale=0.05,
            )

        # Horizontal Heat-Exchanger Grille Fins spanning between ribs on tiers 1, 2, 3
        ang_mid = math.radians(ri * 15.0 + 7.5)
        rot_rm = Matrix.Rotation(ang_mid, 4, "Z")
        for gr, gz, gw in [(152.5, 9.2, 32.0), (136.5, -1.6, 28.5), (118.5, -12.4, 24.5)]:
            for fz_off in (-2.2, 0.0, 2.2):
                add_beveled_box(
                    bm, uv, (3.6, gw, 0.72),
                    rot_rm @ Matrix.Translation((gr, 0.0, gz + fz_off)), mat_idx=MAT_MACH,
                    bevel_w=0.08, uv_scale=0.06,
                )

    # Central Incandescent Energy Aperture Torus Rings & 12 Containment Jaws at Z = -45.0m!
    add_torus_ring(
        bm, uv, 51.8, 2.4, -40.2,
        major_segs=RADIAL_SEGS, minor_segs=14, mat_idx=MAT_INCAND, u_rep=32.0, v_rep=2.0,
    )
    # Secondary inner glowing plasma lens ring (R = 26m..31m)
    add_torus_ring(
        bm, uv, 28.5, 1.35, -43.8,
        major_segs=RADIAL_SEGS, minor_segs=12, mat_idx=MAT_CRIMSON, u_rep=24.0, v_rep=2.0,
    )
    # 12 Heavy Inward-Pointing Aperture Containment Jaws clamping the bottom incandescent ring!
    for ji in range(12):
        ang = math.radians(ji * 30.0)
        rot_j = Matrix.Rotation(ang, 4, "Z")
        add_tapered_box(
            bm, uv, (20.0, 9.5), (14.5, 6.2), -44.6, -36.5,
            rot_j @ Matrix.Translation((61.0, 0.0, 0.0)), mat_idx=MAT_MACH,
            bevel_w=0.35, top_offset_xy=(-4.0, 0.0), uv_scale=0.045,
        )
        add_beveled_box(
            bm, uv, (11.5, 4.4, 3.2),
            rot_j @ Matrix.Translation((47.5, 0.0, -39.2)) @ Matrix.Rotation(math.radians(16.0), 4, "Y"),
            mat_idx=MAT_ARMOR, bevel_w=0.18, uv_scale=0.05,
        )

    # Central Shadowed Abyssal Core Disc (closed 2-sided slab at Z = -45.0m..-44.5m, R = 0..41.2m)
    add_lathe(
        bm, uv, [(41.2, Z_SKIRT), (41.2, Z_SKIRT + 0.45)],
        segs=RADIAL_SEGS, mat_idx=MAT_ABYSS, cap_bot=True, cap_top=True, u_rep=16.0, v_scale=0.08,
    )

    # Finalize mesh object with crisp hard-surface EdgeSplit normals
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new("Starkiller_Collector_Pit_AAA_Mesh")
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = True

    obj = bpy.data.objects.new("Starkiller_Collector_Pit_AAA", me)
    bpy.context.collection.objects.link(obj)

    mod = obj.modifiers.new("EdgeSplit", "EDGE_SPLIT")
    mod.use_edge_angle = True
    mod.split_angle = math.radians(34.0)
    mod.use_edge_sharp = True
    return obj


# ==============================================================================
# 5. GLB EXPORT & BINARY INSPECTION
# ==============================================================================

def export_and_inspect_glb(obj, out_glb):
    os.makedirs(os.path.dirname(out_glb), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    kwargs = dict(
        filepath=out_glb,
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_yup=True,
        export_texcoords=True,
        export_normals=True,
        export_tangents=False,
        export_materials="EXPORT",
        export_image_format="JPEG",
    )
    prop_keys = set(bpy.ops.export_scene.gltf.get_rna_type().properties.keys())
    if "export_image_quality" in prop_keys:
        kwargs["export_image_quality"] = 88
    elif "export_jpeg_quality" in prop_keys:
        kwargs["export_jpeg_quality"] = 88
    bpy.ops.export_scene.gltf(**kwargs)

    size_bytes = os.path.getsize(out_glb)
    with open(out_glb, "rb") as f:
        f.read(12)
        jlen, _ = struct.unpack("<II", f.read(8))
        gltf = json.loads(f.read(jlen).decode("utf-8"))
    accessors = gltf.get("accessors", [])
    meshes = gltf.get("meshes", [])
    images = gltf.get("images", [])
    materials = gltf.get("materials", [])
    total_tris = 0
    gmin = [1e9, 1e9, 1e9]
    gmax = [-1e9, -1e9, -1e9]
    for m in meshes:
        for prim in m.get("primitives", []):
            if "indices" in prim:
                total_tris += accessors[prim["indices"]]["count"] // 3
            else:
                total_tris += accessors[prim["attributes"]["POSITION"]]["count"] // 3
            pa = accessors[prim["attributes"]["POSITION"]]
            for k in range(3):
                gmin[k] = min(gmin[k], pa["min"][k])
                gmax[k] = max(gmax[k], pa["max"][k])

    ext = [gmax[k] - gmin[k] for k in range(3)]
    print(
        f"[GLB] {os.path.basename(out_glb)} | {size_bytes:,} bytes ({size_bytes / 1048576.0:.2f} MB) | "
        f"tris={total_tris:,} | mats={len(materials)} | packed_imgs={len(images)}"
    )
    print(
        f"[GLB BOUNDS Y-UP] min=({gmin[0]:.2f}, {gmin[1]:.2f}, {gmin[2]:.2f}) "
        f"max=({gmax[0]:.2f}, {gmax[1]:.2f}, {gmax[2]:.2f}) "
        f"ext=({ext[0]:.2f} x {ext[1]:.2f} x {ext[2]:.2f} m)"
    )
    return {
        "path": out_glb,
        "size_bytes": size_bytes,
        "tris": total_tris,
        "materials": len(materials),
        "images": len(images),
        "bbox_min": [round(v, 3) for v in gmin],
        "bbox_max": [round(v, 3) for v in gmax],
        "bbox_ext": [round(v, 3) for v in ext],
    }


# ==============================================================================
# 6. BLENDER 5.3 EEVEE VERIFICATION RENDERS (RE-IMPORTS EXPORTED GLB!)
# ==============================================================================

def render_verification_shots(glb_path):
    os.makedirs(VERIFY_DIR, exist_ok=True)
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=glb_path)

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 900
    scene.render.film_transparent = False
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.05

    if hasattr(scene.eevee, "use_raytracing"):
        scene.eevee.use_raytracing = True
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 48

    # Crisp Episode VII Starkiller alpine storm sky
    world = bpy.data.worlds.new("StarkillerSky")
    scene.world = world
    if world.node_tree is None:
        world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out_w = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    sep_xyz = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.14, 0.20, 0.30, 1.0)
    ramp.color_ramp.elements[1].position = 0.55
    ramp.color_ramp.elements[1].color = (0.34, 0.44, 0.60, 1.0)
    nt.links.new(tex_coord.outputs["Generated"], sep_xyz.inputs["Vector"])
    nt.links.new(sep_xyz.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 0.65
    nt.links.new(bg.outputs["Background"], out_w.inputs["Surface"])

    # Oblique arctic sun light casting dramatic long shadows across the 640m megastructure
    sun_d = bpy.data.lights.new("ArcticSun", "SUN")
    sun_d.energy = 3.8
    sun_d.color = (1.0, 0.94, 0.86)
    sun_d.angle = math.radians(1.4)
    sun_d.use_shadow = True
    sun_o = bpy.data.objects.new("ArcticSun", sun_d)
    sun_o.rotation_euler = Euler((math.radians(58.0), math.radians(12.0), math.radians(-38.0)), "XYZ")
    scene.collection.objects.link(sun_o)

    # Cool alpine sky fill bounce from opposite flank (no shadows -> clean shadow budget)
    fill_d = bpy.data.lights.new("AlpineFillSun", "SUN")
    fill_d.energy = 0.85
    fill_d.color = (0.62, 0.78, 1.0)
    fill_d.use_shadow = False
    fill_o = bpy.data.objects.new("AlpineFillSun", fill_d)
    fill_o.rotation_euler = Euler((math.radians(48.0), math.radians(-10.0), math.radians(142.0)), "XYZ")
    scene.collection.objects.link(fill_o)

    # Fiery molten orange-crimson solar plasma bounce light surging up out of the abyssal pit!
    for name, pos, energy, col, rad in [
        ("PitPlasmaCoreBounce", (0.0, 0.0, -16.0), 1.8e8, (1.0, 0.34, 0.08), 42.0),
        ("PitPlasmaUpperGlow", (0.0, 0.0, 48.0), 1.4e8, (1.0, 0.28, 0.07), 56.0),
    ]:
        pl_d = bpy.data.lights.new(name, "POINT")
        pl_d.energy = energy
        pl_d.color = col
        pl_d.shadow_soft_size = rad
        pl_d.use_shadow = False
        pl_o = bpy.data.objects.new(name, pl_d)
        pl_o.location = pos
        scene.collection.objects.link(pl_o)

    cam_d = bpy.data.cameras.new("VerifyCam")
    cam_d.clip_start = 1.0
    cam_d.clip_end = 5000.0
    cam_o = bpy.data.objects.new("VerifyCam", cam_d)
    scene.collection.objects.link(cam_o)
    scene.camera = cam_o

    def snap(filename, loc, target, lens=28.0):
        p0 = Vector(loc)
        p1 = Vector(target)
        cam_o.location = p0
        cam_d.lens = lens
        cam_o.rotation_euler = (p1 - p0).to_track_quat("-Z", "Y").to_euler()
        out_p = os.path.join(VERIFY_DIR, filename)
        scene.render.filepath = out_p
        bpy.ops.render.render(write_still=True)
        print(f"[RENDER] Saved {out_p}")
        return out_p

    # Shot 1: Monumental aerial 3/4 establishing hero shot of full 640m collector pit & 12 pylons
    p_hero = snap("agent06_collector_pit_hero.png", (425.0, -495.0, 315.0), (0.0, 0.0, 2.0), lens=28.0)

    # Shot 2: Dramatic architectural closeup inspecting inward-leaning pylons, cooling fins,
    # hydraulic pistons, crimson conduits, truss walkway trench, iris blades & glowing abyssal coils
    p_close = snap("agent06_collector_pit_closeup.png", (195.0, -242.0, 62.0), (-32.0, -148.0, 18.0), lens=32.0)
    return p_hero, p_close


def main():
    print("=== Building Starkiller Superweapon Solar Collector Aperture Pit AAA ===")
    obj = build_collector_pit()
    stats = export_and_inspect_glb(obj, OUT_GLB)

    if stats["tris"] < 45000:
        raise RuntimeError(f"Triangle count below required >= 45,000 tris: got {stats['tris']}")
    if stats["images"] < 6:
        raise RuntimeError(f"Packed PBR textures missing: only {stats['images']} images in GLB")

    print("=== Rendering Blender 5.3 EEVEE Verification Shots ===")
    p_hero, p_close = render_verification_shots(OUT_GLB)

    stats["hero_png"] = p_hero
    stats["closeup_png"] = p_close
    stats_path = os.path.join(VERIFY_DIR, "agent06_collector_pit_stats.json")
    with open(stats_path, "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=2)
    print(f"[DONE] Stats written to {stats_path}")


if __name__ == "__main__":
    main()
