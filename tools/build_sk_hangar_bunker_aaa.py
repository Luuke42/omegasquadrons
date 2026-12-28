#!/usr/bin/env python3
"""
Build Film-Reference AAA First Order Cliffside TIE Fighter Launch Hangar Bunker Complex
for Omega Squadrons (Star Wars: The Force Awakens - Starkiller Base Overhaul).

Exports:
  - C:\\Users\\roese\\Documents\\godot-squadrons\\assets\\env\\sk_hangar_bunker_aaa.glb
    (Y-up glTF 2.0, ~190m wide x ~125m deep x ~75m tall + 35m subterranean foundation skirt,
     >= 22,000 tris, real 2K/1K PBR textures saved to disk and packed into GLB).

Verification Renders (re-imports actual exported GLB in Blender 5.3 EEVEE):
  - agent08_hangar_bunker_hero.png
  - agent08_hangar_bunker_closeup.png

Coordinate Convention:
  - Blender Z-up: X = width (-95..+95m), Y = depth (-72m front apron .. +53m rear cliff),
    Z = elevation (-35m subterranean foundation skirt .. 0.0m deck .. +75m comms fin tip).
  - Forward launch direction: -Y in Blender -> +Z in glTF (export_yup=True).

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
from mathutils import Matrix, Vector
from PIL import Image


REPO_ROOT = r"C:\Users\roese\Documents\godot-squadrons"
OUT_GLB = os.path.join(REPO_ROOT, "assets", "env", "sk_hangar_bunker_aaa.glb")
SCRATCH_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\starkiller_v273"
)
TEX_DIR = os.path.join(SCRATCH_DIR, "tex_cache_agent08")


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


# ===========================================================================
# 1. Procedural 2K / 1K PBR Texture Suite (NumPy + PIL, saved to disk)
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


def _fbm_tileable(size, base_period=4, octaves=5, seed=11, persistence=0.5):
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


def _height_to_normal(height_map, strength=3.0):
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


def _save_jpg(arr_u8, path, quality=91):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(arr_u8, mode="RGB").save(path, format="JPEG", quality=quality, optimize=True)


def _save_png_rgba(arr_u8, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(arr_u8, mode="RGBA").save(path, format="PNG", optimize=True)


def _make_vertical_streaks(size, freq_x=36, seed=901):
    s_small = size // 4
    n = _fbm_tileable(s_small, freq_x, 4, seed=seed)
    v_blur = (
        np.roll(n, -3, axis=0)
        + np.roll(n, -2, axis=0)
        + np.roll(n, -1, axis=0)
        + n
        + np.roll(n, 1, axis=0)
        + np.roll(n, 2, axis=0)
        + np.roll(n, 3, axis=0)
    ) / 7.0
    col_mean = np.mean(v_blur, axis=0, keepdims=True)
    mix = 0.62 * col_mean + 0.38 * v_blur
    im = Image.fromarray(np.clip(mix * 255.0, 0, 255).astype(np.uint8), mode="L")
    return np.asarray(im.resize((size, size), Image.BILINEAR), dtype=np.float32) / 255.0


def _build_panel_grid(size, seed=7101, row_range=(96, 192), col_range=(112, 240), hatch_prob=0.18):
    S = size
    rng = np.random.default_rng(seed)
    seam = np.zeros((S, S), dtype=np.float32)
    bevel = np.zeros((S, S), dtype=np.float32)
    pvar = np.zeros((S, S), dtype=np.float32)
    pheight = np.zeros((S, S), dtype=np.float32)
    rivet = np.zeros((S, S), dtype=np.float32)
    drip_mask = np.zeros((S, S), dtype=np.float32)

    y_cuts = [0]
    cy = 0
    while cy < S - row_range[0]:
        cy += int(rng.integers(row_range[0], row_range[1]))
        if cy < S - 40:
            y_cuts.append(cy)
    y_cuts.append(S)

    sw = 4 if S >= 2048 else 2
    for iy in range(len(y_cuts) - 1):
        y0, y1 = y_cuts[iy], y_cuts[iy + 1]
        row_h = y1 - y0
        seam[y0 : min(S, y0 + sw), :] = 1.0
        if y0 + sw * 2 < S:
            bevel[y0 + sw : min(S, y0 + sw * 2), :] += 0.55
        if y0 - sw >= 0:
            bevel[y0 - sw : y0, :] -= 0.32

        drip_len = min(row_h, max(24, int(row_h * 0.52)))
        dy = np.linspace(0.0, 1.0, drip_len, dtype=np.float32)[:, None]
        drip_mask[y0 : y0 + drip_len, :] = np.maximum(
            drip_mask[y0 : y0 + drip_len, :], np.exp(-dy * 3.0)
        )

        x_cuts = [0]
        cx = int(rng.integers(0, max(16, col_range[0] // 2)))
        if cx > 36:
            x_cuts.append(cx)
        while cx < S - col_range[0]:
            cx += int(rng.integers(col_range[0], col_range[1]))
            if cx < S - 40:
                x_cuts.append(cx)
        x_cuts.append(S)

        for ix in range(len(x_cuts) - 1):
            x0, x1 = x_cuts[ix], x_cuts[ix + 1]
            seam[y0:y1, x0 : min(S, x0 + sw)] = 1.0
            if x0 + sw * 2 < S:
                bevel[y0:y1, x0 + sw : min(S, x0 + sw * 2)] += 0.48
            pvar[y0:y1, x0:x1] = float(rng.uniform(-0.12, 0.12))
            pheight[y0:y1, x0:x1] = float(rng.uniform(-0.22, 0.28))

            # Concrete tie-rod dimples / panel bolts
            if (x1 - x0) > 64 and (y1 - y0) > 56:
                off = 18 if S >= 2048 else 10
                r = 3 if S >= 2048 else 2
                for ry in (y0 + off, y1 - off):
                    for rx in (x0 + off, x1 - off):
                        if 0 <= ry - r and ry + r < S and 0 <= rx - r and rx + r < S:
                            rivet[ry - r : ry + r, rx - r : rx + r] = 1.0

            if rng.random() < hatch_prob and (x1 - x0) > 84 and (y1 - y0) > 74:
                m = 20 if S >= 2048 else 11
                hx0, hx1 = x0 + m, x1 - m
                hy0, hy1 = y0 + m, y1 - m
                if hx1 - hx0 > 24 and hy1 - hy0 > 24:
                    seam[hy0 : hy0 + 2, hx0:hx1] = 0.78
                    seam[hy1 - 2 : hy1, hx0:hx1] = 0.78
                    seam[hy0:hy1, hx0 : hx0 + 2] = 0.78
                    seam[hy0:hy1, hx1 - 2 : hx1] = 0.78
                    pheight[hy0:hy1, hx0:hx1] -= 0.16

    return seam, bevel, pvar, pheight, rivet, drip_mask


def generate_sk_bunker_textures(tex_dir):
    """
    Generate bespoke 2K/1K PBR texture suite for TFA Starkiller Base Hangar Bunker:
      1. concrete    (2K): Weathered alpine brutalist poured ferrocrete slabs with frost & melt streaks.
      2. armor       (2K): First Order charcoal-gunmetal durasteel armor cladding.
      3. apron       (2K): Reinforced concrete/steel flight apron with thruster scorch & packed snow patches.
      4. snow        (1K): Wind-sculpted Ilum/Starkiller alpine snowbanks with sastrugi ripple normals.
      5. mach        (1K): Deep charcoal louvered vents, gantry beams, exhaust shrouds & mechanical trusses.
      6. interior    (1K): Illuminated First Order hangar bay structural titanium wall paneling.
      7. banner      (1K): Iconic TFA First Order crimson vertical banner with geometric emblem & frost hem.
      8. cmd_win     (1K): Glowing First Order crimson-red & amber tactical command bridge windows.
      9. runway      (1K): Glowing amber-orange & crimson-red TIE launch runway guide strips.
     10. bay_light   (512): Bright cool-white & warm-neutral hangar linear interior lighting strips.
     11. shield      (1K RGBA PNG + Emissive JPG): Translucent blue-white atmospheric shield shimmer.
    """
    os.makedirs(tex_dir, exist_ok=True)
    paths = {}
    snow_tint = np.array([0.84, 0.89, 0.96], dtype=np.float32)

    # -----------------------------------------------------------------------
    # 1. 2K BRUTALIST ALPINE FERROCRETE CONCRETE (TFA Starkiller Bunker)
    # -----------------------------------------------------------------------
    S2 = 2048
    seam, bevel, pvar, pheight, rivet, drip = _build_panel_grid(
        S2, seed=8101, row_range=(110, 210), col_range=(140, 280), hatch_prob=0.14
    )
    fb1 = _fbm_tileable(S2, 8, 5, seed=8111)
    fb2 = _fbm_tileable(S2, 48, 4, seed=8123)
    fb3 = _fbm_tileable(S2, 128, 3, seed=8137)
    streaks = _make_vertical_streaks(S2, freq_x=44, seed=8149)

    # Authentic Starkiller cool-gray poured concrete (calibrated to reference image!)
    c_dk = np.array([0.34, 0.365, 0.405], dtype=np.float32)
    c_lt = np.array([0.50, 0.525, 0.565], dtype=np.float32)
    mix_c = np.clip(0.48 + pvar * 2.2 + (fb1 - 0.5) * 0.42 + (fb2 - 0.5) * 0.22, 0.0, 1.0)
    alb_c = c_dk[None, None, :] * (1.0 - mix_c[..., None]) + c_lt * mix_c[..., None]

    # Formwork joints, tie-rod dimples, subtle meltwater runoff staining
    melt_stain = np.clip((drip * 0.65 + streaks * 0.45 - 0.38) * 1.35, 0.0, 0.55)
    alb_c *= (1.0 - seam[..., None] * 0.42) * (1.0 - rivet[..., None] * 0.28)
    alb_c *= (1.0 - melt_stain[..., None] * 0.26)
    alb_c += bevel[..., None] * np.array([0.06, 0.064, 0.072], dtype=np.float32)

    # Cold alpine frost dusting along horizontal seams & windward ledges
    frost_c = np.clip(seam * 0.26 + np.clip(fb1 - 0.64, 0.0, 1.0) * 0.95, 0.0, 0.34)
    alb_c = alb_c * (1.0 - frost_c[..., None]) + snow_tint * frost_c[..., None]

    nrm_c = _height_to_normal(
        pheight * 0.28 - seam * 0.80 - rivet * 0.46 + bevel * 0.26
        + (fb2 - 0.5) * 0.24 + (fb3 - 0.5) * 0.16,
        strength=3.6,
    )
    orm_c = np.stack([
        np.clip(1.0 - seam * 0.46 - rivet * 0.20 - melt_stain * 0.22, 0.34, 1.0),
        np.clip(0.76 - melt_stain * 0.18 + frost_c * 0.10 + (fb2 - 0.5) * 0.12, 0.48, 0.96),
        np.full((S2, S2), 0.03, dtype=np.float32),
    ], axis=-1)

    paths["conc_alb"] = os.path.join(tex_dir, "sk_bunker_concrete_alb.jpg")
    paths["conc_nrm"] = os.path.join(tex_dir, "sk_bunker_concrete_nrm.jpg")
    paths["conc_orm"] = os.path.join(tex_dir, "sk_bunker_concrete_orm.jpg")
    _save_jpg(np.clip(alb_c * 255.0, 14, 242).astype(np.uint8), paths["conc_alb"], 91)
    _save_jpg(nrm_c, paths["conc_nrm"], 91)
    _save_jpg(np.clip(orm_c * 255.0, 0, 255).astype(np.uint8), paths["conc_orm"], 89)

    # -----------------------------------------------------------------------
    # 2. 2K FIRST ORDER CHARCOAL-TITANIUM ARMOR CLADDING
    # -----------------------------------------------------------------------
    sa, ba, va, ha, ra, da = _build_panel_grid(
        S2, seed=8201, row_range=(88, 176), col_range=(96, 200), hatch_prob=0.22
    )
    fba1 = _fbm_tileable(S2, 10, 5, seed=8213)
    fba2 = _fbm_tileable(S2, 56, 3, seed=8227)
    str_a = _make_vertical_streaks(S2, freq_x=32, seed=8239)

    a_dk = np.array([0.145, 0.158, 0.180], dtype=np.float32)
    a_lt = np.array([0.245, 0.262, 0.292], dtype=np.float32)
    mix_a = np.clip(0.50 + va * 2.8 + (fba1 - 0.5) * 0.34, 0.0, 1.0)
    alb_a = a_dk[None, None, :] * (1.0 - mix_a[..., None]) + a_lt * mix_a[..., None]
    alb_a *= (1.0 - sa[..., None] * 0.52) * (1.0 - ra[..., None] * 0.24)
    alb_a += ba[..., None] * np.array([0.085, 0.092, 0.106], dtype=np.float32)
    frost_a = np.clip(sa * 0.30 + np.clip(fba1 - 0.70, 0.0, 1.0) * 0.78, 0.0, 0.26)
    alb_a = alb_a * (1.0 - frost_a[..., None]) + snow_tint * frost_a[..., None]
    soot_a = np.clip((str_a * 0.5 + da * 0.5 - 0.50) * 1.4, 0.0, 0.36)
    alb_a *= (1.0 - soot_a[..., None] * 0.34)

    nrm_a = _height_to_normal(
        ha * 0.34 - sa * 0.82 - ra * 0.36 + ba * 0.32 + (fba2 - 0.5) * 0.14,
        strength=3.8,
    )
    orm_a = np.stack([
        np.clip(1.0 - sa * 0.48 - ra * 0.18 - soot_a * 0.20, 0.28, 1.0),
        np.clip(0.32 + frost_a * 0.38 + soot_a * 0.22 + sa * 0.18 - ba * 0.10, 0.18, 0.88),
        np.clip(0.80 - frost_a * 0.58 - soot_a * 0.22 - sa * 0.18 + ba * 0.08, 0.12, 0.94),
    ], axis=-1)

    paths["armor_alb"] = os.path.join(tex_dir, "sk_bunker_armor_alb.jpg")
    paths["armor_nrm"] = os.path.join(tex_dir, "sk_bunker_armor_nrm.jpg")
    paths["armor_orm"] = os.path.join(tex_dir, "sk_bunker_armor_orm.jpg")
    _save_jpg(np.clip(alb_a * 255.0, 10, 236).astype(np.uint8), paths["armor_alb"], 91)
    _save_jpg(nrm_a, paths["armor_nrm"], 91)
    _save_jpg(np.clip(orm_a * 255.0, 0, 255).astype(np.uint8), paths["armor_orm"], 89)

    # -----------------------------------------------------------------------
    # 3. 2K REINFORCED LANDING APRON FLIGHT DECK (Concrete + Scorch + Snow)
    # -----------------------------------------------------------------------
    sp, bp, vp, hp, rp, _ = _build_panel_grid(
        S2, seed=8301, row_range=(128, 224), col_range=(128, 224), hatch_prob=0.16
    )
    fbp1 = _fbm_tileable(S2, 6, 5, seed=8311)
    fbp2 = _fbm_tileable(S2, 36, 4, seed=8323)
    p_dk = np.array([0.28, 0.30, 0.335], dtype=np.float32)
    p_lt = np.array([0.42, 0.445, 0.485], dtype=np.float32)
    mix_p = np.clip(0.50 + vp * 2.0 + (fbp1 - 0.5) * 0.38, 0.0, 1.0)
    alb_p = p_dk[None, None, :] * (1.0 - mix_p[..., None]) + p_lt * mix_p[..., None]
    alb_p *= (1.0 - sp[..., None] * 0.48)
    # Blown snow dusting patches across the apron slabs
    apron_snow = np.clip((fbp1 - 0.52) * 2.2 + sp * 0.28, 0.0, 0.62)
    alb_p = alb_p * (1.0 - apron_snow[..., None]) + snow_tint * apron_snow[..., None]
    # Subtle TIE ion exhaust scorch & dark tire/skid tracks
    scorch = np.clip((0.46 - fbp1) * 1.4, 0.0, 0.28)
    alb_p *= (1.0 - scorch[..., None] * 0.38)

    nrm_p = _height_to_normal(
        hp * 0.22 - sp * 0.72 + apron_snow * 0.25 + (fbp2 - 0.5) * 0.20,
        strength=3.2,
    )
    orm_p = np.stack([
        np.clip(1.0 - sp * 0.44 - scorch * 0.18, 0.36, 1.0),
        np.clip(0.68 - scorch * 0.20 + apron_snow * 0.14 + (fbp2 - 0.5) * 0.14, 0.38, 0.94),
        np.clip(0.14 * (1.0 - apron_snow) + 0.02 * apron_snow, 0.02, 0.24),
    ], axis=-1)

    paths["apron_alb"] = os.path.join(tex_dir, "sk_bunker_apron_alb.jpg")
    paths["apron_nrm"] = os.path.join(tex_dir, "sk_bunker_apron_nrm.jpg")
    paths["apron_orm"] = os.path.join(tex_dir, "sk_bunker_apron_orm.jpg")
    _save_jpg(np.clip(alb_p * 255.0, 14, 245).astype(np.uint8), paths["apron_alb"], 91)
    _save_jpg(nrm_p, paths["apron_nrm"], 91)
    _save_jpg(np.clip(orm_p * 255.0, 0, 255).astype(np.uint8), paths["apron_orm"], 89)

    # -----------------------------------------------------------------------
    # 4. 1K WIND-SCULPTED ALPINE SNOWBANKS & SASTRUGI RIPPLES
    # -----------------------------------------------------------------------
    S1 = 1024
    ys, xs = np.mgrid[0:S1, 0:S1].astype(np.float32) / float(S1)
    fbs1 = _fbm_tileable(S1, 6, 5, seed=8401)
    fbs2 = _fbm_tileable(S1, 28, 4, seed=8417)
    # Wind-carved directional sastrugi snow ripples
    sastrugi = np.sin((xs * 6.0 + ys * 2.5 + fbs1 * 1.4) * math.pi * 2.0) * 0.5 + 0.5
    snow_h = fbs1 * 0.55 + sastrugi * 0.28 + fbs2 * 0.17

    alb_s = np.stack([
        np.clip(0.79 + snow_h * 0.17 + (fbs2 - 0.5) * 0.04, 0.72, 0.98),
        np.clip(0.85 + snow_h * 0.13 + (fbs2 - 0.5) * 0.03, 0.78, 0.99),
        np.clip(0.92 + snow_h * 0.07 + (fbs2 - 0.5) * 0.02, 0.85, 1.00),
    ], axis=-1)
    nrm_s = _height_to_normal(snow_h, strength=2.8)
    orm_s = np.stack([
        np.clip(0.84 + snow_h * 0.16, 0.72, 1.0),
        np.clip(0.56 + (fbs2 - 0.5) * 0.22 - sastrugi * 0.08, 0.36, 0.84),
        np.full((S1, S1), 0.01, dtype=np.float32),
    ], axis=-1)

    paths["snow_alb"] = os.path.join(tex_dir, "sk_bunker_snow_alb.jpg")
    paths["snow_nrm"] = os.path.join(tex_dir, "sk_bunker_snow_nrm.jpg")
    paths["snow_orm"] = os.path.join(tex_dir, "sk_bunker_snow_orm.jpg")
    _save_jpg(np.clip(alb_s * 255.0, 0, 255).astype(np.uint8), paths["snow_alb"], 91)
    _save_jpg(nrm_s, paths["snow_nrm"], 91)
    _save_jpg(np.clip(orm_s * 255.0, 0, 255).astype(np.uint8), paths["snow_orm"], 89)

    # -----------------------------------------------------------------------
    # 5. 1K DEEP CHARCOAL INDUSTRIAL MACHINERY / LOUVERS / EXHAUST SHROUDS
    # -----------------------------------------------------------------------
    yy_m, _ = np.mgrid[0:S1, 0:S1].astype(np.float32)
    sm, bm_g, vm, hm, rm, _ = _build_panel_grid(
        S1, seed=8501, row_range=(56, 112), col_range=(64, 128), hatch_prob=0.22
    )
    fbm_m = _fbm_tileable(S1, 10, 4, seed=8519)
    louv = ((yy_m.astype(np.int64) % 18) < 4).astype(np.float32) * 0.58
    mg = np.clip(sm * 0.72 + louv * 0.55, 0.0, 1.0)
    alb_m = np.array([0.095, 0.105, 0.122], dtype=np.float32)[None, None, :] * (1.0 + vm[..., None] * 0.72)
    alb_m *= (1.0 - mg[..., None] * 0.48)
    alb_m += bm_g[..., None] * 0.055
    nrm_m = _height_to_normal(hm * 0.28 - mg * 0.78 + bm_g * 0.24 + (fbm_m - 0.5) * 0.14, strength=3.8)
    orm_m = np.stack([
        np.clip(1.0 - mg * 0.48, 0.24, 1.0),
        np.clip(0.36 + mg * 0.26 - bm_g * 0.10, 0.20, 0.88),
        np.clip(0.84 - mg * 0.20 + bm_g * 0.06, 0.24, 0.95),
    ], axis=-1)

    paths["mach_alb"] = os.path.join(tex_dir, "sk_bunker_mach_alb.jpg")
    paths["mach_nrm"] = os.path.join(tex_dir, "sk_bunker_mach_nrm.jpg")
    paths["mach_orm"] = os.path.join(tex_dir, "sk_bunker_mach_orm.jpg")
    _save_jpg(np.clip(alb_m * 255.0, 8, 200).astype(np.uint8), paths["mach_alb"], 90)
    _save_jpg(nrm_m, paths["mach_nrm"], 90)
    _save_jpg(np.clip(orm_m * 255.0, 0, 255).astype(np.uint8), paths["mach_orm"], 88)

    # -----------------------------------------------------------------------
    # 6. 1K HANGAR INTERIOR MODULAR TITANIUM WALL PANELING
    # -----------------------------------------------------------------------
    si, bi, vi, hi, ri, _ = _build_panel_grid(
        S1, seed=8601, row_range=(64, 128), col_range=(80, 148), hatch_prob=0.20
    )
    fbi = _fbm_tileable(S1, 12, 4, seed=8617)
    alb_i = np.array([0.26, 0.285, 0.32], dtype=np.float32)[None, None, :] * (1.0 + vi[..., None] * 0.65)
    alb_i *= (1.0 - si[..., None] * 0.46) * (1.0 - ri[..., None] * 0.20)
    alb_i += bi[..., None] * np.array([0.07, 0.075, 0.085], dtype=np.float32)
    nrm_i = _height_to_normal(hi * 0.30 - si * 0.72 + bi * 0.26 + (fbi - 0.5) * 0.10, strength=3.2)
    orm_i = np.stack([
        np.clip(1.0 - si * 0.42, 0.35, 1.0),
        np.clip(0.38 + si * 0.20 + (fbi - 0.5) * 0.12, 0.22, 0.78),
        np.clip(0.68 - si * 0.18, 0.22, 0.86),
    ], axis=-1)

    paths["int_alb"] = os.path.join(tex_dir, "sk_bunker_interior_alb.jpg")
    paths["int_nrm"] = os.path.join(tex_dir, "sk_bunker_interior_nrm.jpg")
    paths["int_orm"] = os.path.join(tex_dir, "sk_bunker_interior_orm.jpg")
    _save_jpg(np.clip(alb_i * 255.0, 14, 232).astype(np.uint8), paths["int_alb"], 90)
    _save_jpg(nrm_i, paths["int_nrm"], 90)
    _save_jpg(np.clip(orm_i * 255.0, 0, 255).astype(np.uint8), paths["int_orm"], 88)

    # -----------------------------------------------------------------------
    # 7. 1K ICONIC FIRST ORDER CRIMSON VERTICAL BANNER (TFA Starkiller)
    #    UV layout: U in [0,1] left-to-right, V in [0,1] bottom-to-top
    #    Note: PIL row 0 is top (V=1), row S1-1 is bottom (V=0)
    # -----------------------------------------------------------------------
    yv, xu = np.mgrid[0:S1, 0:S1].astype(np.float32) / float(S1)
    # yv=0 is top of banner, yv=1 is bottom of banner
    fb_b1 = _fbm_tileable(S1, 8, 4, seed=8701)
    fb_b2 = _fbm_tileable(S1, 48, 3, seed=8717)
    # Subtle vertical armored banner ribbing + woven matte fabric grain
    weave_v = np.sin(xu * 96.0 * math.pi * 2.0) * 0.5 + 0.5
    weave_h = np.sin(yv * 140.0 * math.pi * 2.0) * 0.5 + 0.5
    banner_fold = np.sin(xu * 5.0 * math.pi * 2.0) * 0.12 + np.sin(yv * 3.0 * math.pi * 2.0) * 0.08

    # Bold authoritative First Order crimson (vivid against snow & concrete!)
    crimson = np.array([0.74, 0.055, 0.072], dtype=np.float32)
    dark_trim = np.array([0.075, 0.078, 0.088], dtype=np.float32)
    silver_trim = np.array([0.62, 0.65, 0.70], dtype=np.float32)

    alb_b = crimson[None, None, :] * (0.90 + 0.16 * fb_b1[..., None] + 0.05 * banner_fold[..., None])

    # Crisp black/charcoal outer border stripes & horizontal geometric header/footer bars
    side_bar = ((xu < 0.075) | (xu > 0.925)).astype(np.float32)
    inner_pin = (((xu >= 0.105) & (xu < 0.128)) | ((xu > 0.872) & (xu <= 0.895))).astype(np.float32)
    top_bot_bar = ((yv < 0.055) | (yv > 0.935)).astype(np.float32)
    trim_mask = np.clip(np.maximum(side_bar, top_bot_bar), 0.0, 1.0)
    alb_b = alb_b * (1.0 - trim_mask[..., None]) + dark_trim * trim_mask[..., None]
    alb_b = alb_b * (1.0 - inner_pin[..., None] * 0.75) + dark_trim * (inner_pin[..., None] * 0.75)

    # Stylized First Order geometric 16-ray spiked hexagon/circle emblem centered at upper-mid (0.5, 0.38)
    ex = (xu - 0.50) * 1.0
    ey = (yv - 0.36) * 1.95  # compensate tall vertical banner aspect (~1:2)
    er = np.sqrt(ex * ex + ey * ey)
    eang = np.arctan2(ey, ex)
    # 16 sharp geometric sunburst spikes inside dark outer ring
    spike_wave = np.abs(((eang / (2.0 * math.pi)) * 16.0) % 1.0 - 0.5) * 2.0
    outer_ring = ((er >= 0.255) & (er <= 0.315)).astype(np.float32)
    inner_hex_ring = ((er >= 0.115) & (er <= 0.148)).astype(np.float32)
    spokes = ((er >= 0.135) & (er <= 0.265) & (spike_wave < 0.34)).astype(np.float32)
    emblem_dark = np.clip(np.maximum(np.maximum(outer_ring, inner_hex_ring), spokes), 0.0, 1.0)
    emblem_inner_disc = (er < 0.115).astype(np.float32)
    # Subtle crisp silver-white micro-outline inside outer ring
    ring_hl = ((er >= 0.242) & (er < 0.255)).astype(np.float32)

    alb_b = alb_b * (1.0 - emblem_dark[..., None]) + dark_trim * emblem_dark[..., None]
    alb_b = alb_b * (1.0 - emblem_inner_disc[..., None] * 0.28) + np.array([0.82, 0.08, 0.10]) * (emblem_inner_disc[..., None] * 0.28)
    alb_b = alb_b * (1.0 - ring_hl[..., None] * 0.60) + silver_trim * (ring_hl[..., None] * 0.60)

    # Lower chevron military stripe band (yv ~ 0.72..0.82)
    chev_y = yv - np.abs(xu - 0.5) * 0.22
    chev1 = ((chev_y >= 0.68) & (chev_y <= 0.715) & (xu > 0.14) & (xu < 0.86)).astype(np.float32)
    chev2 = ((chev_y >= 0.74) & (chev_y <= 0.768) & (xu > 0.14) & (xu < 0.86)).astype(np.float32)
    chevs = np.maximum(chev1, chev2)
    alb_b = alb_b * (1.0 - chevs[..., None] * 0.88) + dark_trim * (chevs[..., None] * 0.88)

    # Subtle alpine frost weathering near bottom hem of banner
    hem_frost = np.clip(((yv - 0.82) * 3.8 + (fb_b1 - 0.5) * 0.7) * 0.65, 0.0, 0.42)
    alb_b = alb_b * (1.0 - hem_frost[..., None]) + snow_tint * hem_frost[..., None]

    # Subtle emissive grazing glow on crimson field so banners stay rich in alpine shadow
    emi_b = np.stack([
        np.clip((1.0 - trim_mask) * (1.0 - emblem_dark * 0.85) * (1.0 - hem_frost) * 0.42, 0.0, 1.0),
        np.clip((1.0 - trim_mask) * (1.0 - emblem_dark * 0.85) * (1.0 - hem_frost) * 0.025, 0.0, 1.0),
        np.clip((1.0 - trim_mask) * (1.0 - emblem_dark * 0.85) * (1.0 - hem_frost) * 0.032, 0.0, 1.0),
    ], axis=-1)

    nrm_b = _height_to_normal(
        banner_fold * 0.65 + (weave_v * 0.5 + weave_h * 0.5) * 0.14 - emblem_dark * 0.18 + (fb_b2 - 0.5) * 0.12,
        strength=2.6,
    )
    orm_b = np.stack([
        np.clip(0.92 - trim_mask * 0.18 - emblem_dark * 0.12, 0.55, 1.0),
        np.clip(0.68 + hem_frost * 0.14 - emblem_dark * 0.16, 0.35, 0.90),
        np.clip(0.05 + trim_mask * 0.25 + ring_hl * 0.45, 0.02, 0.60),
    ], axis=-1)

    paths["banner_alb"] = os.path.join(tex_dir, "sk_bunker_banner_alb.jpg")
    paths["banner_nrm"] = os.path.join(tex_dir, "sk_bunker_banner_nrm.jpg")
    paths["banner_orm"] = os.path.join(tex_dir, "sk_bunker_banner_orm.jpg")
    paths["banner_emi"] = os.path.join(tex_dir, "sk_bunker_banner_emi.jpg")
    _save_jpg(np.clip(alb_b * 255.0, 0, 255).astype(np.uint8), paths["banner_alb"], 92)
    _save_jpg(nrm_b, paths["banner_nrm"], 90)
    _save_jpg(np.clip(orm_b * 255.0, 0, 255).astype(np.uint8), paths["banner_orm"], 88)
    _save_jpg(np.clip(emi_b * 255.0, 0, 255).astype(np.uint8), paths["banner_emi"], 88)

    # -----------------------------------------------------------------------
    # 8. 1K GLOWING RED FIRST ORDER TACTICAL COMMAND WINDOWS
    # -----------------------------------------------------------------------
    yw, xw = np.mgrid[0:S1, 0:S1].astype(np.float32) / float(S1)
    mull_x = (((xw * 12.0) % 1.0 < 0.11) | ((xw * 12.0) % 1.0 > 0.89)).astype(np.float32)
    mull_y = (((yw * 3.0) % 1.0 < 0.14) | ((yw * 3.0) % 1.0 > 0.86)).astype(np.float32)
    mull = np.maximum(mull_x, mull_y)
    cell_rnd = _hash2(np.floor(xw * 12.0).astype(np.int64), np.floor(yw * 3.0).astype(np.int64), seed=8801)
    scan_w = 0.78 + 0.22 * np.sin(yw * 90.0 * math.pi * 2.0)
    # Bright glowing tactical console band in lower half of each window pane
    band_w = 0.55 + 0.45 * np.exp(-((yw * 3.0 % 1.0 - 0.58) ** 2) / 0.045)
    lit_r = np.clip((0.45 + 0.55 * cell_rnd) * band_w * scan_w, 0.18, 1.0) * (1.0 - mull)

    cw_alb = np.stack([
        0.06 + lit_r * 0.88,
        0.02 + lit_r * 0.16,
        0.02 + lit_r * 0.09,
    ], axis=-1)
    cw_emi = np.stack([
        np.clip(lit_r * 1.15, 0.0, 1.0),
        np.clip(np.power(lit_r, 1.6) * 0.22, 0.0, 1.0),
        np.clip(np.power(lit_r, 2.2) * 0.08, 0.0, 1.0),
    ], axis=-1)
    cw_orm = np.stack([
        np.clip(1.0 - mull * 0.40, 0.45, 1.0),
        np.clip(0.12 + mull * 0.48, 0.10, 0.72),
        np.clip(0.25 + mull * 0.58, 0.20, 0.88),
    ], axis=-1)

    paths["cmd_alb"] = os.path.join(tex_dir, "sk_bunker_cmdwin_alb.jpg")
    paths["cmd_emi"] = os.path.join(tex_dir, "sk_bunker_cmdwin_emi.jpg")
    paths["cmd_orm"] = os.path.join(tex_dir, "sk_bunker_cmdwin_orm.jpg")
    _save_jpg(np.clip(cw_alb * 255.0, 0, 255).astype(np.uint8), paths["cmd_alb"], 90)
    _save_jpg(np.clip(cw_emi * 255.0, 0, 255).astype(np.uint8), paths["cmd_emi"], 90)
    _save_jpg(np.clip(cw_orm * 255.0, 0, 255).astype(np.uint8), paths["cmd_orm"], 88)

    # -----------------------------------------------------------------------
    # 9. 1K GLOWING AMBER & RED TIE LAUNCH RUNWAY GUIDE STRIPS
    # -----------------------------------------------------------------------
    yr, xr = np.mgrid[0:S1, 0:S1].astype(np.float32) / float(S1)
    # Segmented launch light bars with steel cage dividers & red edge runners
    seg_bar = (np.abs(((yr * 10.0) % 1.0) - 0.5) < 0.34).astype(np.float32)
    center_amber = ((xr > 0.22) & (xr < 0.78)).astype(np.float32) * seg_bar
    edge_red = (((xr >= 0.06) & (xr <= 0.16)) | ((xr >= 0.84) & (xr <= 0.94))).astype(np.float32) * seg_bar
    core_hot = np.exp(-((xr - 0.5) ** 2) / 0.035) * center_amber

    rw_alb = np.stack([
        0.08 + center_amber * 0.88 + edge_red * 0.82,
        0.06 + center_amber * 0.48 + core_hot * 0.32 + edge_red * 0.07,
        0.05 + center_amber * 0.08 + core_hot * 0.16 + edge_red * 0.05,
    ], axis=-1)
    rw_emi = np.stack([
        np.clip(center_amber * 1.00 + edge_red * 0.95, 0.0, 1.0),
        np.clip(center_amber * 0.52 + core_hot * 0.38 + edge_red * 0.05, 0.0, 1.0),
        np.clip(center_amber * 0.06 + core_hot * 0.16 + edge_red * 0.04, 0.0, 1.0),
    ], axis=-1)
    rw_orm = np.stack([
        np.full((S1, S1), 0.90, dtype=np.float32),
        np.clip(0.45 - (center_amber + edge_red) * 0.28, 0.14, 0.65),
        np.clip(0.70 - (center_amber + edge_red) * 0.55, 0.10, 0.82),
    ], axis=-1)

    paths["rw_alb"] = os.path.join(tex_dir, "sk_bunker_runway_alb.jpg")
    paths["rw_emi"] = os.path.join(tex_dir, "sk_bunker_runway_emi.jpg")
    paths["rw_orm"] = os.path.join(tex_dir, "sk_bunker_runway_orm.jpg")
    _save_jpg(np.clip(rw_alb * 255.0, 0, 255).astype(np.uint8), paths["rw_alb"], 90)
    _save_jpg(np.clip(rw_emi * 255.0, 0, 255).astype(np.uint8), paths["rw_emi"], 90)
    _save_jpg(np.clip(rw_orm * 255.0, 0, 255).astype(np.uint8), paths["rw_orm"], 88)

    # -----------------------------------------------------------------------
    # 10. 512x512 HANGAR BAY LINEAR ILLUMINATION STRIPS (Cool Ice-White)
    # -----------------------------------------------------------------------
    S5 = 512
    yl, xl = np.mgrid[0:S5, 0:S5].astype(np.float32) / float(S5)
    cage = (((xl * 16.0) % 1.0 < 0.08) | (yl < 0.10) | (yl > 0.90)).astype(np.float32)
    tube = (1.0 - cage) * (0.72 + 0.28 * np.exp(-((yl - 0.5) ** 2) / 0.08))
    il_alb = np.stack([0.08 + tube * 0.84, 0.10 + tube * 0.88, 0.12 + tube * 0.92], axis=-1)
    il_emi = np.stack([tube * 0.88, tube * 0.94, tube * 1.00], axis=-1)

    paths["intlight_alb"] = os.path.join(tex_dir, "sk_bunker_intlight_alb.jpg")
    paths["intlight_emi"] = os.path.join(tex_dir, "sk_bunker_intlight_emi.jpg")
    _save_jpg(np.clip(il_alb * 255.0, 0, 255).astype(np.uint8), paths["intlight_alb"], 90)
    _save_jpg(np.clip(il_emi * 255.0, 0, 255).astype(np.uint8), paths["intlight_emi"], 90)

    # -----------------------------------------------------------------------
    # 11. 1K BLUE-WHITE ATMOSPHERIC SHIELD SHIMMER (RGBA PNG + Emissive JPG)
    # -----------------------------------------------------------------------
    ysh, xsh = np.mgrid[0:S1, 0:S1].astype(np.float32) / float(S1)
    fb_sh = _fbm_tileable(S1, 10, 4, seed=8901)
    # Distance from trapezoidal perimeter border (UV 0..1 edges)
    edge_d = np.minimum(np.minimum(xsh, 1.0 - xsh), np.minimum(ysh, 1.0 - ysh))
    rim_plasma = np.exp(-edge_d * 18.0) * 0.95 + np.exp(-edge_d * 5.2) * 0.38

    # Subtle shimmering horizontal mag-con scanlines + delicate hex grid
    scan_h = 0.5 + 0.5 * np.sin((ysh * 68.0 + fb_sh * 0.65) * math.pi * 2.0)
    scan_fine = 0.5 + 0.5 * np.sin((ysh * 210.0) * math.pi * 2.0)
    diag1 = np.abs(np.sin((xsh * 22.0 + ysh * 12.7) * math.pi))
    diag2 = np.abs(np.sin((xsh * 22.0 - ysh * 12.7) * math.pi))
    hex_web = np.clip(1.0 - np.minimum(diag1, diag2) * 9.0, 0.0, 1.0) * 0.35

    # Semi-transparent center so illuminated hangar bays, gantry & runway shine clearly through!
    sh_energy = np.clip(
        rim_plasma * 0.92 + 0.16 + scan_h * 0.14 + scan_fine * 0.05 + hex_web * 0.24 + (fb_sh - 0.5) * 0.14,
        0.10,
        1.0,
    )
    sh_alpha = np.clip(
        0.13 + rim_plasma * 0.68 + scan_h * 0.08 + hex_web * 0.18 + (fb_sh - 0.5) * 0.06,
        0.12,
        0.86,
    )

    sh_rgb = np.stack([
        np.clip(0.32 + sh_energy * 0.64, 0.0, 1.0),
        np.clip(0.72 + sh_energy * 0.28, 0.0, 1.0),
        np.clip(0.95 + sh_energy * 0.05, 0.0, 1.0),
    ], axis=-1)
    sh_rgba = np.concatenate([sh_rgb, sh_alpha[..., None]], axis=-1)
    sh_emi = np.stack([
        np.clip(sh_energy * 0.58 + rim_plasma * 0.42, 0.0, 1.0),
        np.clip(sh_energy * 0.88 + rim_plasma * 0.12, 0.0, 1.0),
        np.clip(sh_energy * 1.00, 0.0, 1.0),
    ], axis=-1)

    paths["shield_rgba"] = os.path.join(tex_dir, "sk_bunker_shield_rgba.png")
    paths["shield_emi"] = os.path.join(tex_dir, "sk_bunker_shield_emi.jpg")
    _save_png_rgba(np.clip(sh_rgba * 255.0, 0, 255).astype(np.uint8), paths["shield_rgba"])
    _save_jpg(np.clip(sh_emi * 255.0, 0, 255).astype(np.uint8), paths["shield_emi"], 92)

    return paths


# ===========================================================================
# 2. Blender 5.3 Principled BSDF + glTF 2.0 ORM Material Builder
# ===========================================================================

def _get_gltf_occlusion_group():
    name = "glTF Material Output"
    grp = bpy.data.node_groups.get(name)
    if grp is None:
        grp = bpy.data.node_groups.new(name, "ShaderNodeTree")
        grp.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    return grp


def make_pbr_mat(
    name,
    alb_path=None,
    nrm_path=None,
    orm_path=None,
    emi_path=None,
    base_color=(0.35, 0.37, 0.40),
    metallic=0.20,
    roughness=0.55,
    nrm_strength=1.15,
    emi_color=None,
    emi_str=0.0,
    use_alpha=False,
    alpha_val=1.0,
    double_sided=False,
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    mat.use_backface_culling = not double_sided
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    if alb_path:
        tex_alb = nt.nodes.new("ShaderNodeTexImage")
        img_alb = bpy.data.images.load(alb_path, check_existing=True)
        img_alb.pack()
        tex_alb.image = img_alb
        nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])
        if use_alpha:
            nt.links.new(tex_alb.outputs["Alpha"], bsdf.inputs["Alpha"])
    else:
        bsdf.inputs["Base Color"].default_value = (base_color[0], base_color[1], base_color[2], 1.0)
        if use_alpha:
            bsdf.inputs["Alpha"].default_value = alpha_val

    if use_alpha:
        if hasattr(mat, "surface_render_method"):
            mat.surface_render_method = "BLENDED"
        elif hasattr(mat, "blend_method"):
            mat.blend_method = "BLEND"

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
    elif emi_color is not None and emi_str > 0.0:
        bsdf.inputs["Emission Color"].default_value = (emi_color[0], emi_color[1], emi_color[2], 1.0)
        bsdf.inputs["Emission Strength"].default_value = emi_str

    return mat


# ===========================================================================
# 3. Hard-Surface Architectural & Organic Snow BMesh Primitives
# ===========================================================================

def _apply_box_uv(faces, uv_layer, inv_xform=None, uv_scale=0.045):
    for f in faces:
        if not f.is_valid:
            continue
        f.normal_update()
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for lp in f.loops:
            p = inv_xform @ lp.vert.co if inv_xform is not None else lp.vert.co
            if az >= ax and az >= ay:
                lp[uv_layer].uv = (p.x * uv_scale, p.y * uv_scale)
            elif ax >= ay:
                lp[uv_layer].uv = (p.y * uv_scale, p.z * uv_scale)
            else:
                lp[uv_layer].uv = (p.x * uv_scale, p.z * uv_scale)


def add_beveled_box(bm, uv_layer, size_xyz, xform, mat_idx=0, bevel_w=0.22, segs=2, uv_scale=0.045, smooth=False):
    sx, sy, sz = size_xyz
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    local_pts = [
        (-hx, -hy, -hz), (hx, -hy, -hz), (hx, hy, -hz), (-hx, hy, -hz),
        (-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz),
    ]
    verts = [bm.verts.new(xform @ Vector(p)) for p in local_pts]
    idx_faces = [
        (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
        (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    ]
    faces = []
    for fi in idx_faces:
        f = bm.faces.new([verts[k] for k in fi])
        f.material_index = mat_idx
        f.smooth = smooth
        faces.append(f)
    if bevel_w > 0.0:
        b_eff = min(bevel_w, min(sx, sy, sz) * 0.30)
        if b_eff > 0.008:
            edges = list({e for f in faces for e in f.edges})
            res = bmesh.ops.bevel(
                bm,
                geom=edges,
                offset=b_eff,
                offset_type="OFFSET",
                segments=segs,
                profile=0.5,
                affect="EDGES",
                clamp_overlap=True,
            )
            for nf in res.get("faces", []):
                nf.material_index = mat_idx
                nf.smooth = smooth
                faces.append(nf)
    _apply_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale)
    return faces


def add_tapered_prism(
    bm, uv_layer, bot_xy, top_xy, z0, z1, xform,
    mat_idx=0, bevel_w=0.26, segs=2, uv_scale=0.045,
    y_shift_top=0.0, x_shift_top=0.0, smooth=False
):
    bx, by = bot_xy[0] * 0.5, bot_xy[1] * 0.5
    tx, ty = top_xy[0] * 0.5, top_xy[1] * 0.5
    pts = [
        (-bx, -by, z0), (bx, -by, z0), (bx, by, z0), (-bx, by, z0),
        (-tx + x_shift_top, -ty + y_shift_top, z1),
        (tx + x_shift_top, -ty + y_shift_top, z1),
        (tx + x_shift_top, ty + y_shift_top, z1),
        (-tx + x_shift_top, ty + y_shift_top, z1),
    ]
    verts = [bm.verts.new(xform @ Vector(p)) for p in pts]
    idx_faces = [
        (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
        (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    ]
    faces = []
    for fi in idx_faces:
        f = bm.faces.new([verts[k] for k in fi])
        f.material_index = mat_idx
        f.smooth = smooth
        faces.append(f)
    if bevel_w > 0.0:
        edges = list({e for f in faces for e in f.edges})
        res = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bevel_w,
            offset_type="OFFSET",
            segments=segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        for nf in res.get("faces", []):
            nf.material_index = mat_idx
            nf.smooth = smooth
            faces.append(nf)
    _apply_box_uv(faces, uv_layer, xform.inverted_safe(), uv_scale)
    return faces


def add_extruded_poly_y(
    bm, uv_layer, xz_poly, y0, y1, mat_idx=0, bevel_w=0.22, segs=1,
    uv_scale=0.045, xform=None, smooth=False
):
    """
    Extrude a 2D (x, z) CCW polygon (when viewed from -Y looking toward +Y)
    from y0 (front) to y1 (back), optionally beveling all perimeter edges.
    """
    n = len(xz_poly)
    xf = xform if xform is not None else Matrix.Identity(4)
    v_front = [bm.verts.new(xf @ Vector((px, y0, pz))) for (px, pz) in xz_poly]
    v_back = [bm.verts.new(xf @ Vector((px, y1, pz))) for (px, pz) in xz_poly]
    faces = []
    # Front face (-Y normal)
    f0 = bm.faces.new(list(reversed(v_front)))
    f0.material_index = mat_idx
    f0.smooth = smooth
    faces.append(f0)
    # Back face (+Y normal)
    f1 = bm.faces.new(v_back)
    f1.material_index = mat_idx
    f1.smooth = smooth
    faces.append(f1)
    # Side walls
    for i in range(n):
        j = (i + 1) % n
        fs = bm.faces.new((v_front[i], v_front[j], v_back[j], v_back[i]))
        fs.material_index = mat_idx
        fs.smooth = smooth
        faces.append(fs)
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    if bevel_w > 0.0:
        edges = list({e for f in faces for e in f.edges})
        res = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bevel_w,
            offset_type="OFFSET",
            segments=segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        for nf in res.get("faces", []):
            nf.material_index = mat_idx
            nf.smooth = smooth
            faces.append(nf)
    _apply_box_uv(faces, uv_layer, xf.inverted_safe(), uv_scale)
    return faces


def add_extruded_poly_z(
    bm, uv_layer, xy_poly, z0, z1, mat_idx=0, bevel_w=0.20, segs=1,
    uv_scale=0.045, xform=None, smooth=False
):
    """Extrude a 2D (x, y) polygon along Z from z0 to z1 with crisp bevels."""
    n = len(xy_poly)
    xf = xform if xform is not None else Matrix.Identity(4)
    v_bot = [bm.verts.new(xf @ Vector((px, py, z0))) for (px, py) in xy_poly]
    v_top = [bm.verts.new(xf @ Vector((px, py, z1))) for (px, py) in xy_poly]
    faces = []
    f0 = bm.faces.new(list(reversed(v_bot)))
    f0.material_index = mat_idx
    f0.smooth = smooth
    faces.append(f0)
    f1 = bm.faces.new(v_top)
    f1.material_index = mat_idx
    f1.smooth = smooth
    faces.append(f1)
    for i in range(n):
        j = (i + 1) % n
        fs = bm.faces.new((v_bot[i], v_bot[j], v_top[j], v_top[i]))
        fs.material_index = mat_idx
        fs.smooth = smooth
        faces.append(fs)
    bmesh.ops.recalc_face_normals(bm, faces=faces)
    if bevel_w > 0.0:
        edges = list({e for f in faces for e in f.edges})
        res = bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bevel_w,
            offset_type="OFFSET",
            segments=segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
        for nf in res.get("faces", []):
            nf.material_index = mat_idx
            nf.smooth = smooth
            faces.append(nf)
    _apply_box_uv(faces, uv_layer, xf.inverted_safe(), uv_scale)
    return faces


def add_quad_uv(bm, uv_layer, p0, p1, p2, p3, mat_idx=0, uvs=None, desired_normal=None, smooth=False):
    pts = [Vector(p0), Vector(p1), Vector(p2), Vector(p3)]
    verts = [bm.verts.new(p) for p in pts]
    uv_list = list(uvs) if uvs is not None else [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    if desired_normal is not None:
        dn = Vector(desired_normal).normalized()
        n = (pts[1] - pts[0]).cross(pts[2] - pts[0])
        if n.dot(dn) < 0.0:
            verts.reverse()
            uv_list.reverse()
    f = bm.faces.new(verts)
    f.material_index = mat_idx
    f.smooth = smooth
    f.normal_update()
    for lp, uv_c in zip(f.loops, uv_list):
        lp[uv_layer].uv = uv_c
    return f


def add_revolved_profile(
    bm, uv_layer, profile_rz, segs=24, mat_idx=0, xform=None,
    cap_bot=True, cap_top=True, u_tiles=4.0, v_scale=0.06, smooth=True
):
    xf = xform if xform is not None else Matrix.Identity(4)
    rings = []
    for r, z in profile_rz:
        ring = []
        for s in range(segs):
            a = 2.0 * math.pi * float(s) / float(segs)
            ring.append(bm.verts.new(xf @ Vector((r * math.cos(a), r * math.sin(a), z))))
        rings.append(ring)

    faces = []
    v_acc = 0.0
    for ri in range(len(rings) - 1):
        r0, z0 = profile_rz[ri]
        r1, z1 = profile_rz[ri + 1]
        seg_len = math.hypot(r1 - r0, z1 - z0)
        v_next = v_acc + seg_len * v_scale
        for s in range(segs):
            s1 = (s + 1) % segs
            u0 = float(s) / float(segs) * u_tiles
            u1 = float(s + 1) / float(segs) * u_tiles
            f = bm.faces.new((rings[ri][s], rings[ri][s1], rings[ri + 1][s1], rings[ri + 1][s]))
            f.material_index = mat_idx
            f.smooth = smooth
            f.loops[0][uv_layer].uv = (u0, v_acc)
            f.loops[1][uv_layer].uv = (u1, v_acc)
            f.loops[2][uv_layer].uv = (u1, v_next)
            f.loops[3][uv_layer].uv = (u0, v_next)
            faces.append(f)
        v_acc = v_next

    if cap_bot and profile_rz[0][0] > 0.02:
        fb = bm.faces.new(list(reversed(rings[0])))
        fb.material_index = mat_idx
        fb.smooth = False
        _apply_box_uv([fb], uv_layer, xf.inverted_safe(), v_scale)
        faces.append(fb)
    if cap_top and profile_rz[-1][0] > 0.02:
        ft = bm.faces.new(rings[-1])
        ft.material_index = mat_idx
        ft.smooth = False
        _apply_box_uv([ft], uv_layer, xf.inverted_safe(), v_scale)
        faces.append(ft)
    return faces


def add_cylinder_between(bm, uv_layer, p0, p1, r0, r1, segs=24, mat_idx=0, cap=True, smooth=True):
    v0 = Vector(p0)
    v1 = Vector(p1)
    diff = v1 - v0
    length = diff.length
    if length < 1e-4:
        return []
    rot = Vector((0.0, 0.0, 1.0)).rotation_difference(diff.normalized()).to_matrix().to_4x4()
    xf = Matrix.Translation(v0) @ rot
    return add_revolved_profile(
        bm, uv_layer, [(r0, 0.0), (r1, length)], segs=segs, mat_idx=mat_idx,
        xform=xf, cap_bot=cap, cap_top=cap, u_tiles=2.0, v_scale=0.10, smooth=smooth
    )


def add_beam_between(bm, uv_layer, p0, p1, width, depth, mat_idx=0, bevel_w=0.06, segs=1, uv_scale=0.06):
    v0 = Vector(p0)
    v1 = Vector(p1)
    diff = v1 - v0
    length = diff.length
    if length < 1e-4:
        return []
    mid = (v0 + v1) * 0.5
    rot = Vector((0.0, 0.0, 1.0)).rotation_difference(diff.normalized()).to_matrix().to_4x4()
    xf = Matrix.Translation(mid) @ rot
    return add_beveled_box(bm, uv_layer, (width, depth, length), xf, mat_idx=mat_idx, bevel_w=bevel_w, segs=segs, uv_scale=uv_scale)


def add_trapezoid_frame_ring(
    bm, uv_layer, cx, y0, y1,
    in_wb, in_wt, in_z0, in_z1,
    out_wb, out_wt, out_z0, out_z1,
    mat_idx=0, uv_scale=0.045, include_bottom=False
):
    """
    Build a watertight 3D trapezoidal arch/portal surround ring along Y=[y0..y1]
    connecting inner trapezoidal opening to outer trapezoidal perimeter.
    """
    ihb, iht = in_wb * 0.5, in_wt * 0.5
    ohb, oht = out_wb * 0.5, out_wt * 0.5

    # 4 inner & 4 outer profile points: BL, TL, TR, BR
    in_pts = [
        (cx - ihb, in_z0),
        (cx - iht, in_z1),
        (cx + iht, in_z1),
        (cx + ihb, in_z0),
    ]
    out_pts = [
        (cx - ohb, out_z0),
        (cx - oht, out_z1),
        (cx + oht, out_z1),
        (cx + ohb, out_z0),
    ]

    seg_pairs = [(0, 1), (1, 2), (2, 3)]
    if include_bottom:
        seg_pairs.append((3, 0))

    all_faces = []
    for i0, i1 in seg_pairs:
        poly = [in_pts[i0], out_pts[i0], out_pts[i1], in_pts[i1]]
        all_faces.extend(
            add_extruded_poly_y(bm, uv_layer, poly, y0, y1, mat_idx=mat_idx, bevel_w=0.14, segs=1, uv_scale=uv_scale)
        )
    return all_faces


def add_snow_drift_pillow(
    bm, uv_layer, x0, x1, y0, y1, z_base, max_height,
    nx=18, ny=12, mat_idx=0, seed=101,
    slope_bias_x=0.0, slope_bias_y=0.0, skirt_drop=0.9, uv_scale=0.042
):
    """
    Create a smooth, organically sculpted wind-drifted alpine snowbank pillow
    that hugs bunker roofs, parapets, overhangs, and mountainside slopes.
    """
    grid_top = []
    grid_bot = []
    for iy in range(ny + 1):
        v = float(iy) / float(ny)
        py = y0 + (y1 - y0) * v
        row_t = []
        row_b = []
        for ix in range(nx + 1):
            u = float(ix) / float(nx)
            px = x0 + (x1 - x0) * u
            # Smooth elliptical pillow falloff to zero at perimeter
            ex = math.sin(u * math.pi)
            ey = math.sin(v * math.pi)
            env = (ex * ey) ** 0.72

            # Directional drift crest bias (wind piles snow deeper against walls)
            bias = 1.0 + slope_bias_x * (u - 0.5) * 1.15 + slope_bias_y * (v - 0.5) * 1.15
            bias = max(0.25, bias)

            # Multi-frequency wind-carved organic sastrugi undulations
            w1 = math.sin(px * 0.14 + py * 0.09 + seed * 1.7) * 0.22
            w2 = math.cos(px * 0.29 - py * 0.21 + seed * 3.1) * 0.12
            w3 = math.sin((px + py) * 0.45 + seed * 0.9) * 0.06
            h_var = max(0.18, 1.0 + w1 + w2 + w3)

            pz_top = z_base + max_height * env * bias * h_var
            # Embed edges slightly below z_base so there are zero floating gaps!
            pz_bot = z_base - skirt_drop
            if ix == 0 or ix == nx or iy == 0 or iy == ny:
                pz_top = z_base - 0.18

            vt = bm.verts.new(Vector((px, py, pz_top)))
            vb = bm.verts.new(Vector((px, py, pz_bot)))
            row_t.append(vt)
            row_b.append(vb)
        grid_top.append(row_t)
        grid_bot.append(row_b)

    faces = []
    for iy in range(ny):
        for ix in range(nx):
            f = bm.faces.new((
                grid_top[iy][ix],
                grid_top[iy][ix + 1],
                grid_top[iy + 1][ix + 1],
                grid_top[iy + 1][ix],
            ))
            f.material_index = mat_idx
            f.smooth = True
            for lp in f.loops:
                co = lp.vert.co
                lp[uv_layer].uv = (co.x * uv_scale, co.y * uv_scale)
            faces.append(f)

    # Close perimeter skirt subtly so snowbank is watertight solid
    for ix in range(nx):
        for (r_a, r_b, rev) in [(grid_top[0], grid_bot[0], True), (grid_top[ny], grid_bot[ny], False)]:
            vs = (r_a[ix], r_a[ix + 1], r_b[ix + 1], r_b[ix])
            f = bm.faces.new(list(reversed(vs)) if rev else vs)
            f.material_index = mat_idx
            f.smooth = True
            _apply_box_uv([f], uv_layer, None, uv_scale)
            faces.append(f)
    for iy in range(ny):
        for (c_idx, rev) in [(0, False), (nx, True)]:
            vs = (grid_top[iy][c_idx], grid_top[iy + 1][c_idx], grid_bot[iy + 1][c_idx], grid_bot[iy][c_idx])
            f = bm.faces.new(list(reversed(vs)) if rev else vs)
            f.material_index = mat_idx
            f.smooth = True
            _apply_box_uv([f], uv_layer, None, uv_scale)
            faces.append(f)

    return faces


def add_curved_pipe(bm, uv_layer, pts, radius, segs=24, mat_idx=0, uv_scale=0.08):
    """Sweep a smooth 24-segment circular industrial conduit/pipe along 3D waypoints."""
    vecs = [Vector(p) for p in pts]
    if len(vecs) < 2:
        return []
    rings = []
    for idx, p in enumerate(vecs):
        if idx == 0:
            t = (vecs[1] - vecs[0]).normalized()
        elif idx == len(vecs) - 1:
            t = (vecs[-1] - vecs[-2]).normalized()
        else:
            t = ((vecs[idx] - vecs[idx - 1]).normalized() + (vecs[idx + 1] - vecs[idx]).normalized())
            t = t.normalized() if t.length > 1e-4 else (vecs[idx + 1] - vecs[idx]).normalized()
        ref = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.92 else Vector((1.0, 0.0, 0.0))
        u_ax = t.cross(ref).normalized()
        v_ax = t.cross(u_ax).normalized()
        ring = []
        for s in range(segs):
            a = 2.0 * math.pi * float(s) / float(segs)
            pt = p + (u_ax * math.cos(a) + v_ax * math.sin(a)) * radius
            ring.append(bm.verts.new(pt))
        rings.append(ring)

    faces = []
    v_acc = 0.0
    for ri in range(len(rings) - 1):
        seg_len = (vecs[ri + 1] - vecs[ri]).length
        v_next = v_acc + seg_len * uv_scale
        for s in range(segs):
            s1 = (s + 1) % segs
            f = bm.faces.new((rings[ri][s], rings[ri][s1], rings[ri + 1][s1], rings[ri + 1][s]))
            f.material_index = mat_idx
            f.smooth = True
            u0 = float(s) / float(segs) * 2.0
            u1 = float(s + 1) / float(segs) * 2.0
            f.loops[0][uv_layer].uv = (u0, v_acc)
            f.loops[1][uv_layer].uv = (u1, v_acc)
            f.loops[2][uv_layer].uv = (u1, v_next)
            f.loops[3][uv_layer].uv = (u0, v_next)
            faces.append(f)
        v_acc = v_next
    return faces


# ===========================================================================
# 4. Hangar Bay Complex Builder (190m x 125m x 75m + 35m Foundation Skirt)
# ===========================================================================

def build_hangar_bay_unit(
    bm, uv, cx, y_front, y_back, w_bot, w_top, h_bay,
    is_center, mats_idx
):
    """
    Build one complete deeply recessed trapezoidal TIE Fighter Launch Hangar Bay:
      - Watertight interior sloped tunnel walls, floor, ceiling & structural portal ribs
      - Illuminated interior linear ceiling/wall light coves & service catwalks
      - Dual overhead TIE launch gantry rails, rolling crane bridges & wing-clamp racks
      - Recessed glowing amber/red TIE launch runway strip extending into bay & onto apron
      - Massive rear interlocking First Order chevron blast bulkhead doors + hydraulics
      - Blue-white atmospheric containment shield emitter bezel + translucent shimmer membrane
      - Heavy cantilevered angled armored blast overhang brow + underside floodlight bars
    """
    M_CONC, M_ARMOR, M_APRON, M_SNOW, M_MACH, M_INT, M_BANNER, M_CMD, M_RUNWAY, M_LIGHT, M_SHIELD, M_BEACON = mats_idx

    hb = w_bot * 0.5
    ht = w_top * 0.5
    bay_len = y_back - y_front

    # 1. Outer trapezoidal surround collar & interior concrete/titanium tunnel lining
    #    Wall thickness = 2.6m (cleanly integrates into flanking concrete monoliths)
    wt_wall = 2.6
    add_trapezoid_frame_ring(
        bm, uv, cx, y_front, y_back,
        in_wb=w_bot, in_wt=w_top, in_z0=0.0, in_z1=h_bay,
        out_wb=w_bot + wt_wall * 2.0, out_wt=w_top + wt_wall * 2.0,
        out_z0=0.0, out_z1=h_bay + 2.4,
        mat_idx=M_INT, uv_scale=0.055, include_bottom=False
    )

    # Heavy dark-titanium armored outer portal bezel frame at bay mouth
    add_trapezoid_frame_ring(
        bm, uv, cx, y_front - 1.6, y_front + 0.6,
        in_wb=w_bot - 0.2, in_wt=w_top - 0.2, in_z0=0.0, in_z1=h_bay,
        out_wb=w_bot + 4.4, out_wt=w_top + 4.6,
        out_z0=0.0, out_z1=h_bay + 3.2,
        mat_idx=M_ARMOR, uv_scale=0.06, include_bottom=False
    )

    # Interior floor slab (sits cleanly at Z=0.0 top surface)
    add_beveled_box(
        bm, uv, (w_bot + 2.0, bay_len + 1.5, 1.4),
        Matrix.Translation((cx, (y_front + y_back) * 0.5, -0.7)),
        mat_idx=M_APRON, bevel_w=0.08, segs=1, uv_scale=0.04
    )

    # 2. Repeated interior structural portal arches / ribs down full bay depth
    n_ribs = 7 if is_center else 6
    for i in range(n_ribs):
        t = (float(i) + 0.55) / float(n_ribs)
        ry = y_front + 3.8 + t * (bay_len - 6.8)
        add_trapezoid_frame_ring(
            bm, uv, cx, ry - 0.72, ry + 0.72,
            in_wb=w_bot - 2.2, in_wt=w_top - 2.0, in_z0=0.0, in_z1=h_bay - 1.25,
            out_wb=w_bot + 0.3, out_wt=w_top + 0.3, out_z0=0.0, out_z1=h_bay + 0.2,
            mat_idx=M_ARMOR, uv_scale=0.065, include_bottom=False
        )
        # Overhead fluorescent-cool bay light strip mounted in every rib bay!
        add_beveled_box(
            bm, uv, (w_top * 0.62, 1.05, 0.32),
            Matrix.Translation((cx, ry + 2.6, h_bay - 0.24)),
            mat_idx=M_LIGHT, bevel_w=0.04, segs=1, uv_scale=0.14
        )

    # 3. Continuous glowing sidewall illumination coves (visible from far exterior!)
    #    Compute exact sloped sidewall X at Z_light heights
    for sgn in (-1.0, 1.0):
        for z_lit, h_lit, m_lit in [
            (h_bay - 3.2, 0.72, M_LIGHT),
            (8.6, 0.55, M_LIGHT),
            (1.35, 0.42, M_RUNWAY),
        ]:
            t_z = z_lit / h_bay
            x_wall = cx + sgn * (hb * (1.0 - t_z) + ht * t_z - 0.28)
            add_beveled_box(
                bm, uv, (0.45, bay_len - 5.5, h_lit),
                Matrix.Translation((x_wall, (y_front + y_back) * 0.5 + 0.8, z_lit)),
                mat_idx=m_lit, bevel_w=0.04, segs=1, uv_scale=0.12
            )

        # Interior armored maintenance catwalk gallery along each lower sidewall (Z=5.8m)
        t_cat = 5.8 / h_bay
        x_cat_wall = cx + sgn * (hb * (1.0 - t_cat) + ht * t_cat)
        cat_w = 2.3
        x_cat = x_cat_wall - sgn * (cat_w * 0.5 + 0.15)
        add_beveled_box(
            bm, uv, (cat_w, bay_len - 6.0, 0.38),
            Matrix.Translation((x_cat, (y_front + y_back) * 0.5 + 1.0, 5.8)),
            mat_idx=M_MACH, bevel_w=0.05, segs=1, uv_scale=0.09
        )
        # Catwalk top safety handrail & stanchion posts
        x_rail = x_cat - sgn * (cat_w * 0.46)
        add_beveled_box(
            bm, uv, (0.14, bay_len - 6.0, 0.14),
            Matrix.Translation((x_rail, (y_front + y_back) * 0.5 + 1.0, 6.95)),
            mat_idx=M_ARMOR, bevel_w=0.02, segs=1, uv_scale=0.14
        )
        for p_i in range(6):
            py_post = y_front + 5.5 + p_i * ((bay_len - 10.0) / 5.0)
            add_beveled_box(
                bm, uv, (0.16, 0.16, 1.15),
                Matrix.Translation((x_rail, py_post, 6.40)),
                mat_idx=M_ARMOR, bevel_w=0.02, segs=1
            )
            # Angled knee brace supporting catwalk
            add_beam_between(
                bm, uv,
                (x_cat_wall + sgn * 0.1, py_post, 3.6),
                (x_rail, py_post, 5.68),
                0.22, 0.22, mat_idx=M_MACH, bevel_w=0.03
            )

    # 4. Dual Overhead TIE Fighter Launch Gantry Rails & Suspended Launch Clamps
    rail_z = h_bay - 2.35
    rail_dx = 4.4 if is_center else 3.7
    for sgn in (-1.0, 1.0):
        # Main longitudinal heavy I-beam gantry track
        add_beveled_box(
            bm, uv, (0.95, bay_len - 3.5, 1.15),
            Matrix.Translation((cx + sgn * rail_dx, (y_front + y_back) * 0.5 + 0.5, rail_z)),
            mat_idx=M_MACH, bevel_w=0.08, segs=1, uv_scale=0.08
        )
        # Upper & lower flange plates on I-beam
        for fz in (-0.58, 0.58):
            add_beveled_box(
                bm, uv, (1.42, bay_len - 3.5, 0.22),
                Matrix.Translation((cx + sgn * rail_dx, (y_front + y_back) * 0.5 + 0.5, rail_z + fz)),
                mat_idx=M_ARMOR, bevel_w=0.04, segs=1, uv_scale=0.08
            )
        # Ceiling suspension hangers tying rail to hangar roof
        for h_i in range(5):
            hy = y_front + 5.5 + h_i * ((bay_len - 10.0) / 4.0)
            add_beveled_box(
                bm, uv, (0.55, 0.65, 2.2),
                Matrix.Translation((cx + sgn * rail_dx, hy, h_bay - 1.1)),
                mat_idx=M_ARMOR, bevel_w=0.05, segs=1
            )

    # Transverse Rolling Gantry Crane Bridges + Hanging TIE Fighter Wing-Clamp Racks
    n_cranes = 4 if is_center else 3
    for c_i in range(n_cranes):
        cy = y_front + 7.2 + c_i * ((bay_len - 13.5) / max(1, n_cranes - 1))
        # Cross bridge girder spanning between both rails
        add_beveled_box(
            bm, uv, (rail_dx * 2.0 + 2.4, 1.35, 0.88),
            Matrix.Translation((cx, cy, rail_z - 0.85)),
            mat_idx=M_ARMOR, bevel_w=0.08, segs=1, uv_scale=0.08
        )
        # Central TIE launch trolley carriage + twin articulated wing-grapple clamp arms
        add_beveled_box(
            bm, uv, (3.2, 2.1, 1.25),
            Matrix.Translation((cx, cy, rail_z - 1.65)),
            mat_idx=M_MACH, bevel_w=0.10, segs=1, uv_scale=0.09
        )
        # Small glowing amber lock-status beacon under each launch trolley
        add_beveled_box(
            bm, uv, (1.1, 0.35, 0.22),
            Matrix.Translation((cx, cy - 0.98, rail_z - 1.85)),
            mat_idx=M_RUNWAY, bevel_w=0.03, segs=1
        )
        for sgn in (-1.0, 1.0):
            # Vertical telescoping grapple arm hanging from trolley
            add_beveled_box(
                bm, uv, (0.48, 0.85, 2.55),
                Matrix.Translation((cx + sgn * 1.45, cy, rail_z - 3.2)),
                mat_idx=M_ARMOR, bevel_w=0.06, segs=1
            )
            # Inward clamping claw pad for TIE fighter upper hull pylon
            add_beveled_box(
                bm, uv, (0.78, 1.15, 0.45),
                Matrix.Translation((cx + sgn * 1.18, cy, rail_z - 4.35)),
                mat_idx=M_MACH, bevel_w=0.05, segs=1
            )

    # 5. Recessed Launch Track & Glowing Amber/Red Runway Guide Strip (interior floor)
    track_w = 8.4 if is_center else 7.2
    # Steel guide rails bordering central launch channel
    for sgn in (-1.0, 1.0):
        add_beveled_box(
            bm, uv, (0.85, bay_len - 2.0, 0.24),
            Matrix.Translation((cx + sgn * (track_w * 0.5), (y_front + y_back) * 0.5, 0.12)),
            mat_idx=M_MACH, bevel_w=0.04, segs=1, uv_scale=0.08
        )
    # Glowing amber/red centerline launch runway strip inside bay
    add_quad_uv(
        bm, uv,
        (cx - 1.65, y_front - 0.5, 0.08),
        (cx + 1.65, y_front - 0.5, 0.08),
        (cx + 1.65, y_back - 2.2, 0.08),
        (cx - 1.65, y_back - 2.2, 0.08),
        mat_idx=M_RUNWAY,
        uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, bay_len * 0.14), (0.0, bay_len * 0.14)],
        desired_normal=(0.0, 0.0, 1.0),
    )

    # 6. Rear Armored First Order Interlocking Blast Bulkhead Doors (at y_back)
    add_beveled_box(
        bm, uv, (w_bot + 3.0, 3.2, h_bay + 2.0),
        Matrix.Translation((cx, y_back + 1.5, h_bay * 0.5)),
        mat_idx=M_CONC, bevel_w=0.18, segs=1, uv_scale=0.045
    )
    door_w = w_top * 0.88
    door_h = h_bay * 0.64
    for sgn in (-1.0, 1.0):
        # Twin heavy beveled interlocking blast door leaves
        add_beveled_box(
            bm, uv, (door_w * 0.48, 1.25, door_h),
            Matrix.Translation((cx + sgn * (door_w * 0.255), y_back - 0.4, door_h * 0.5 + 0.1)),
            mat_idx=M_ARMOR, bevel_w=0.16, segs=2, uv_scale=0.055
        )
        # Diagonal First Order chevron armor brace plate on each leaf
        add_beveled_box(
            bm, uv, (door_w * 0.34, 0.45, 2.2),
            Matrix.Translation((cx + sgn * (door_w * 0.25), y_back - 1.12, door_h * 0.48))
            @ Matrix.Rotation(math.radians(sgn * 14.0), 4, "Y"),
            mat_idx=M_MACH, bevel_w=0.08, segs=1
        )
        # Twin heavy hydraulic blast-door locking rams (24-segment cylinders)
        for hz in (door_h * 0.26, door_h * 0.72):
            add_cylinder_between(
                bm, uv,
                (cx + sgn * (door_w * 0.52), y_back - 1.1, hz),
                (cx + sgn * (door_w * 0.16), y_back - 1.1, hz),
                0.38, 0.28, segs=24, mat_idx=M_MACH
            )
    # Rear door glowing amber/red warning light header + upper interior control gallery window
    add_beveled_box(
        bm, uv, (door_w * 0.86, 0.45, 0.65),
        Matrix.Translation((cx, y_back - 0.95, door_h + 0.85)),
        mat_idx=M_RUNWAY, bevel_w=0.05, segs=1
    )
    obs_z = door_h + 3.4
    if obs_z + 2.2 < h_bay:
        add_beveled_box(
            bm, uv, (door_w * 0.62, 1.6, 3.0),
            Matrix.Translation((cx, y_back - 0.7, obs_z)),
            mat_idx=M_ARMOR, bevel_w=0.14, segs=1
        )
        add_quad_uv(
            bm, uv,
            (cx - door_w * 0.28, y_back - 1.54, obs_z - 0.95),
            (cx + door_w * 0.28, y_back - 1.54, obs_z - 0.95),
            (cx + door_w * 0.28, y_back - 1.54, obs_z + 0.95),
            (cx - door_w * 0.28, y_back - 1.54, obs_z + 0.95),
            mat_idx=M_CMD,
            uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
            desired_normal=(0.0, -1.0, 0.0),
        )

    # 7. Blue-White Atmospheric Containment Shield Shimmer Frame & Membrane
    y_sh = y_front + 2.1
    # Armored mag-con shield emitter bezel ring lining the trapezoidal perimeter
    add_trapezoid_frame_ring(
        bm, uv, cx, y_sh - 0.65, y_sh + 0.65,
        in_wb=w_bot - 1.35, in_wt=w_top - 1.35, in_z0=0.0, in_z1=h_bay - 0.75,
        out_wb=w_bot + 0.25, out_wt=w_top + 0.25, out_z0=0.0, out_z1=h_bay + 0.15,
        mat_idx=M_MACH, uv_scale=0.08, include_bottom=False
    )
    # Glowing emitter projector pods along both sloped jambs & upper header
    for sgn in (-1.0, 1.0):
        for k in range(4):
            tz = (float(k) + 0.5) / 4.0
            pz = tz * (h_bay - 1.5) + 0.75
            px = cx + sgn * ((hb - 0.68) * (1.0 - tz) + (ht - 0.68) * tz)
            add_beveled_box(
                bm, uv, (0.55, 1.55, 1.15),
                Matrix.Translation((px, y_sh, pz)),
                mat_idx=M_ARMOR, bevel_w=0.06, segs=1
            )
            add_beveled_box(
                bm, uv, (0.28, 0.85, 0.72),
                Matrix.Translation((px - sgn * 0.24, y_sh, pz)),
                mat_idx=M_LIGHT, bevel_w=0.03, segs=1
            )
    for k in range(3):
        tx = (float(k) - 1.0) * (w_top * 0.28)
        add_beveled_box(
            bm, uv, (1.45, 1.50, 0.55),
            Matrix.Translation((cx + tx, y_sh, h_bay - 0.85)),
            mat_idx=M_ARMOR, bevel_w=0.06, segs=1
        )
        add_beveled_box(
            bm, uv, (0.95, 0.80, 0.26),
            Matrix.Translation((cx + tx, y_sh, h_bay - 1.14)),
            mat_idx=M_LIGHT, bevel_w=0.03, segs=1
        )

    # Translucent Blue-White Atmospheric Shield Shimmer Membrane (exact trapezoidal aperture!)
    sh_hb = (w_bot - 1.32) * 0.5
    sh_ht = (w_top - 1.32) * 0.5
    sh_h = h_bay - 0.74
    add_quad_uv(
        bm, uv,
        (cx - sh_hb, y_sh, 0.05),
        (cx + sh_hb, y_sh, 0.05),
        (cx + sh_ht, y_sh, sh_h),
        (cx - sh_ht, y_sh, sh_h),
        mat_idx=M_SHIELD,
        uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
        desired_normal=(0.0, -1.0, 0.0),
    )

    # 8. Heavy Angled Armored Blast Overhang / Brow Visor projecting forward
    oh_depth = 8.8 if is_center else 7.4
    oh_w_bot = w_top + 9.2
    oh_w_top = w_top + 4.8
    oh_z0 = h_bay + 0.15
    oh_z1 = h_bay + (6.4 if is_center else 5.2)

    # Main cantilevered sloped concrete + armor blast brow block
    add_tapered_prism(
        bm, uv,
        bot_xy=(oh_w_bot, oh_depth + 2.2),
        top_xy=(oh_w_top, oh_depth - 1.6),
        z0=oh_z0, z1=oh_z1,
        xform=Matrix.Translation((cx, y_front - oh_depth * 0.5 + 0.8, 0.0)),
        mat_idx=M_CONC, bevel_w=0.32, segs=2, uv_scale=0.045,
        y_shift_top=1.5
    )
    # Dark charcoal-titanium armored lower blast lip plate lining front brow edge
    add_tapered_prism(
        bm, uv,
        bot_xy=(oh_w_bot + 0.6, 2.8),
        top_xy=(oh_w_top + 1.2, 2.2),
        z0=oh_z0 - 0.45, z1=oh_z0 + 2.45,
        xform=Matrix.Translation((cx, y_front - oh_depth + 0.8, 0.0)),
        mat_idx=M_ARMOR, bevel_w=0.18, segs=2, uv_scale=0.06,
        y_shift_top=0.95
    )
    # Heavy radial structural ribs & recessed bay-mouth floodlights under blast overhang
    n_oh_ribs = 7 if is_center else 5
    for r_i in range(n_oh_ribs):
        u_r = (float(r_i) / float(n_oh_ribs - 1) - 0.5) * (w_top + 2.0)
        add_beveled_box(
            bm, uv, (0.72, oh_depth - 0.6, 1.35),
            Matrix.Translation((cx + u_r, y_front - oh_depth * 0.46, oh_z0 - 0.25))
            @ Matrix.Rotation(math.radians(-9.0), 4, "X"),
            mat_idx=M_MACH, bevel_w=0.08, segs=1, uv_scale=0.08
        )
        if r_i < n_oh_ribs - 1:
            u_mid = u_r + (w_top + 2.0) / float(n_oh_ribs - 1) * 0.5
            add_beveled_box(
                bm, uv, (2.1, 0.85, 0.28),
                Matrix.Translation((cx + u_mid, y_front - oh_depth * 0.64, oh_z0 - 0.35)),
                mat_idx=M_LIGHT, bevel_w=0.04, segs=1
            )
    # Snow cornice pillow resting on top of the angled blast overhang!
    add_snow_drift_pillow(
        bm, uv,
        x0=cx - oh_w_top * 0.48, x1=cx + oh_w_top * 0.48,
        y0=y_front - oh_depth * 0.72, y1=y_front + 0.2,
        z_base=oh_z1 - 0.05, max_height=1.65,
        nx=14, ny=6, mat_idx=M_SNOW, seed=int(abs(cx) + 41),
        slope_bias_y=0.45, skirt_drop=0.45
    )


def build_banner_recess_monolith(bm, uv, cx, y_front, width, z0, z1, mats_idx, seed_id=1):
    """
    Build a deeply recessed vertical First Order crimson banner pocket set into a
    monumental concrete fortress monolith tower, complete with stepped storm hood,
    chamfered dark-steel framing pilasters, glowing red grazing accent strips, and
    the high-resolution First Order crimson banner slab.
    """
    M_CONC, M_ARMOR, M_APRON, M_SNOW, M_MACH, M_INT, M_BANNER, M_CMD, M_RUNWAY, M_LIGHT, M_SHIELD, M_BEACON = mats_idx

    bh = z1 - z0
    zc = (z0 + z1) * 0.5
    recess_d = 1.85

    # Flanking vertical dark-titanium armored frame pilasters bordering the banner recess
    for sgn in (-1.0, 1.0):
        add_beveled_box(
            bm, uv, (1.45, recess_d + 0.9, bh + 1.8),
            Matrix.Translation((cx + sgn * (width * 0.5 + 0.72), y_front + recess_d * 0.35, zc)),
            mat_idx=M_ARMOR, bevel_w=0.14, segs=2, uv_scale=0.06
        )
        # Subtle recessed vertical crimson uplight accent reveal slit inside frame
        add_beveled_box(
            bm, uv, (0.24, 0.30, bh - 1.2),
            Matrix.Translation((cx + sgn * (width * 0.5 - 0.06), y_front + recess_d - 0.45, zc)),
            mat_idx=M_BEACON, bevel_w=0.03, segs=1
        )

    # Heavy cantilevered upper concrete/steel storm hood crowning the banner recess
    add_tapered_prism(
        bm, uv,
        bot_xy=(width + 4.4, recess_d + 2.8),
        top_xy=(width + 3.2, recess_d + 1.4),
        z0=z1 + 0.2, z1=z1 + 3.2,
        xform=Matrix.Translation((cx, y_front + 0.2, 0.0)),
        mat_idx=M_ARMOR, bevel_w=0.18, segs=2, uv_scale=0.06,
        y_shift_top=0.55
    )
    # Armored lower sill plinth beneath banner
    add_beveled_box(
        bm, uv, (width + 3.8, recess_d + 1.8, 1.8),
        Matrix.Translation((cx, y_front + 0.4, z0 - 0.8)),
        mat_idx=M_ARMOR, bevel_w=0.15, segs=1, uv_scale=0.06
    )
    # Recessed backer panel behind banner
    add_beveled_box(
        bm, uv, (width + 0.4, 0.55, bh + 0.4),
        Matrix.Translation((cx, y_front + recess_d + 0.25, zc)),
        mat_idx=M_MACH, bevel_w=0.05, segs=1
    )

    # Subtle 3D multi-segment curved banner face inside the recess (0..1 UV mapped!)
    n_seg_z = 8
    n_seg_x = 4
    grid = []
    for iz in range(n_seg_z + 1):
        v = float(iz) / float(n_seg_z)
        pz = z0 + bh * v
        row = []
        for ix in range(n_seg_x + 1):
            u = float(ix) / float(n_seg_x)
            px = cx - width * 0.5 + width * u
            # Very subtle taut architectural wave/bow so banner catches raking alpine sunlight!
            wave = math.sin(v * math.pi) * math.sin(u * math.pi) * 0.24
            py = y_front + recess_d - 0.22 - wave
            row.append(bm.verts.new(Vector((px, py, pz))))
        grid.append(row)

    for iz in range(n_seg_z):
        v0 = float(iz) / float(n_seg_z)
        v1 = float(iz + 1) / float(n_seg_z)
        for ix in range(n_seg_x):
            u0 = float(ix) / float(n_seg_x)
            u1 = float(ix + 1) / float(n_seg_x)
            # Note: UV V=1 is top (z1), V=0 is bottom (z0) matching PIL texture orientation
            f = bm.faces.new((grid[iz][ix], grid[iz][ix + 1], grid[iz + 1][ix + 1], grid[iz + 1][ix]))
            f.material_index = M_BANNER
            f.smooth = True
            f.loops[0][uv].uv = (u0, v0)
            f.loops[1][uv].uv = (u1, v0)
            f.loops[2][uv].uv = (u1, v1)
            f.loops[3][uv].uv = (u0, v1)

    # Top horizontal heavy steel banner mounting bar & clamping brackets
    add_cylinder_between(
        bm, uv,
        (cx - width * 0.52, y_front + recess_d - 0.36, z1 - 0.35),
        (cx + width * 0.52, y_front + recess_d - 0.36, z1 - 0.35),
        0.26, 0.26, segs=24, mat_idx=M_MACH
    )
    add_cylinder_between(
        bm, uv,
        (cx - width * 0.52, y_front + recess_d - 0.36, z0 + 0.35),
        (cx + width * 0.52, y_front + recess_d - 0.36, z0 + 0.35),
        0.24, 0.24, segs=24, mat_idx=M_MACH
    )


def build_exhaust_stack(bm, uv, cx, cy, z_base, height, radius, mats_idx):
    """
    Build a heavy First Order rooftop thermal exhaust stack:
      - Stepped octagonal/beveled concrete pedestal base
      - Chamfered dark armor shroud with horizontal radiator louver slats
      - 24-segment circular inner thermal exhaust flue pipe & flared blast cowl
      - Subtle deep amber thermal heat core recessed deep inside flue
      - Maintenance collar ring & heavy insulated side feed pipe (24-seg)
    """
    M_CONC, M_ARMOR, M_APRON, M_SNOW, M_MACH, M_INT, M_BANNER, M_CMD, M_RUNWAY, M_LIGHT, M_SHIELD, M_BEACON = mats_idx

    # Concrete plinth base
    add_tapered_prism(
        bm, uv,
        bot_xy=(radius * 2.8, radius * 2.8),
        top_xy=(radius * 2.3, radius * 2.3),
        z0=z_base - 1.5, z1=z_base + height * 0.24,
        xform=Matrix.Translation((cx, cy, 0.0)),
        mat_idx=M_CONC, bevel_w=0.28, segs=2, uv_scale=0.05
    )

    # Armored 4-corner structural fin shroud around exhaust shaft
    z_sh0 = z_base + height * 0.20
    z_sh1 = z_base + height * 0.88
    for ang_deg in (45.0, 135.0, 225.0, 315.0):
        rot = Matrix.Rotation(math.radians(ang_deg), 4, "Z")
        add_beveled_box(
            bm, uv, (radius * 0.62, radius * 0.85, z_sh1 - z_sh0),
            Matrix.Translation((cx, cy, (z_sh0 + z_sh1) * 0.5)) @ rot @ Matrix.Translation((radius * 0.92, 0.0, 0.0)),
            mat_idx=M_ARMOR, bevel_w=0.14, segs=1, uv_scale=0.06
        )

    # 24-segment revolved cylindrical exhaust flue + stepped blast deflector cowl
    flue_prof = [
        (radius * 0.96, z_base + height * 0.18),
        (radius * 0.88, z_base + height * 0.56),
        (radius * 1.06, z_base + height * 0.59),
        (radius * 1.06, z_base + height * 0.63),
        (radius * 0.84, z_base + height * 0.66),
        (radius * 0.78, z_base + height * 0.88),
        (radius * 1.04, z_base + height * 0.94),
        (radius * 0.98, z_base + height),
        (radius * 0.68, z_base + height),
        (radius * 0.64, z_base + height * 0.78),
    ]
    add_revolved_profile(
        bm, uv, flue_prof, segs=24, mat_idx=M_MACH,
        xform=Matrix.Translation((cx, cy, 0.0)),
        cap_bot=False, cap_top=True, u_tiles=4.0, v_scale=0.08, smooth=True
    )

    # Recessed thermal heat vent glow disc inside exhaust throat
    add_revolved_profile(
        bm, uv, [(0.05, z_base + height * 0.80), (radius * 0.60, z_base + height * 0.80)],
        segs=24, mat_idx=M_RUNWAY, xform=Matrix.Translation((cx, cy, 0.0)),
        cap_bot=False, cap_top=False, smooth=False
    )

    # Stacked horizontal radiator cooling collar fins
    for fi in range(4):
        fz = z_base + height * (0.34 + fi * 0.12)
        add_revolved_profile(
            bm, uv,
            [(radius * 0.88, fz - 0.25), (radius * 1.18, fz - 0.14), (radius * 1.18, fz + 0.14), (radius * 0.88, fz + 0.25)],
            segs=24, mat_idx=M_ARMOR, xform=Matrix.Translation((cx, cy, 0.0)),
            cap_bot=False, cap_top=False, smooth=True
        )

    # Insulated side intake/bypass pipe elbow descending to roof deck (24-seg)
    sgn_x = -1.0 if cx > 0.0 else 1.0
    add_curved_pipe(
        bm, uv,
        [
            (cx + sgn_x * radius * 0.85, cy, z_base + height * 0.48),
            (cx + sgn_x * (radius * 1.75), cy, z_base + height * 0.45),
            (cx + sgn_x * (radius * 1.90), cy, z_base + height * 0.26),
            (cx + sgn_x * (radius * 1.90), cy, z_base - 0.6),
        ],
        radius=0.62, segs=24, mat_idx=M_ARMOR
    )


def build_radar_dish_assembly(bm, uv, cx, cy, z_base, mats_idx):
    """
    Build a high-detail First Order rooftop tactical parabolic comms/sensor dish (32 segs)
    on an armored azimuth pedestal with tripod feed horn & structural ribs.
    """
    M_CONC, M_ARMOR, M_APRON, M_SNOW, M_MACH, M_INT, M_BANNER, M_CMD, M_RUNWAY, M_LIGHT, M_SHIELD, M_BEACON = mats_idx

    # Pedestal & azimuth turret collar
    add_revolved_profile(
        bm, uv,
        [(3.2, z_base - 0.6), (2.7, z_base + 2.2), (2.2, z_base + 2.6), (2.2, z_base + 4.4), (1.7, z_base + 4.8)],
        segs=24, mat_idx=M_ARMOR, xform=Matrix.Translation((cx, cy, 0.0)),
        cap_bot=False, cap_top=True, smooth=True
    )
    # Twin trunnion cradle arms
    for sgn in (-1.0, 1.0):
        add_beveled_box(
            bm, uv, (0.75, 1.65, 3.8),
            Matrix.Translation((cx + sgn * 1.85, cy, z_base + 5.8)),
            mat_idx=M_MACH, bevel_w=0.08, segs=1
        )
    # 32-segment angled parabolic dish aimed forward-upward (-Y, +Z)
    dish_xf = (
        Matrix.Translation((cx, cy - 0.5, z_base + 7.6))
        @ Matrix.Rotation(math.radians(-18.0), 4, "Z")
        @ Matrix.Rotation(math.radians(62.0), 4, "X")
    )
    r_max = 5.4
    prof = []
    for k in range(7):
        t = float(k) / 6.0
        rr = 0.25 + (r_max - 0.25) * t
        zz = 1.65 * (t * t)
        prof.append((rr, zz))
    prof.append((r_max + 0.28, 1.85))
    prof.append((r_max + 0.15, 1.25))
    prof.append((r_max * 0.55, 0.15))
    prof.append((1.4, -0.55))
    add_revolved_profile(
        bm, uv, prof, segs=32, mat_idx=M_ARMOR, xform=dish_xf,
        cap_bot=True, cap_top=False, u_tiles=6.0, v_scale=0.08, smooth=True
    )
    # Central feed-horn mast & tripod support struts
    add_revolved_profile(
        bm, uv, [(0.42, 0.0), (0.28, 3.2), (0.62, 3.45), (0.55, 4.15), (0.14, 4.4)],
        segs=24, mat_idx=M_MACH, xform=dish_xf, cap_bot=False, cap_top=True, smooth=True
    )
    tip_pt = dish_xf @ Vector((0.0, 0.0, 3.6))
    for k in range(3):
        a = math.radians(k * 120.0 + 30.0)
        rim_pt = dish_xf @ Vector((r_max * 0.82 * math.cos(a), r_max * 0.82 * math.sin(a), 1.15))
        add_cylinder_between(bm, uv, rim_pt, tip_pt, 0.14, 0.10, segs=16, mat_idx=M_ARMOR)


def build_sk_hangar_bunker_aaa():
    clear_scene()
    os.makedirs(SCRATCH_DIR, exist_ok=True)
    os.makedirs(TEX_DIR, exist_ok=True)

    print("=== [Agent 08] Generating 2K/1K Starkiller Hangar Bunker PBR textures ===")
    tex = generate_sk_bunker_textures(TEX_DIR)

    # Material index table
    M_CONC = 0
    M_ARMOR = 1
    M_APRON = 2
    M_SNOW = 3
    M_MACH = 4
    M_INT = 5
    M_BANNER = 6
    M_CMD = 7
    M_RUNWAY = 8
    M_LIGHT = 9
    M_SHIELD = 10
    M_BEACON = 11
    mats_idx = (M_CONC, M_ARMOR, M_APRON, M_SNOW, M_MACH, M_INT, M_BANNER, M_CMD, M_RUNWAY, M_LIGHT, M_SHIELD, M_BEACON)

    mats = [
        make_pbr_mat(
            "SK_Concrete_2K",
            alb_path=tex["conc_alb"], nrm_path=tex["conc_nrm"], orm_path=tex["conc_orm"],
            nrm_strength=1.22,
        ),
        make_pbr_mat(
            "SK_DarkArmor_2K",
            alb_path=tex["armor_alb"], nrm_path=tex["armor_nrm"], orm_path=tex["armor_orm"],
            nrm_strength=1.18,
        ),
        make_pbr_mat(
            "SK_ApronDeck_2K",
            alb_path=tex["apron_alb"], nrm_path=tex["apron_nrm"], orm_path=tex["apron_orm"],
            nrm_strength=1.15,
        ),
        make_pbr_mat(
            "SK_SnowDrift_1K",
            alb_path=tex["snow_alb"], nrm_path=tex["snow_nrm"], orm_path=tex["snow_orm"],
            nrm_strength=1.08,
        ),
        make_pbr_mat(
            "SK_DarkMachinery_1K",
            alb_path=tex["mach_alb"], nrm_path=tex["mach_nrm"], orm_path=tex["mach_orm"],
            nrm_strength=1.20,
        ),
        make_pbr_mat(
            "SK_HangarInterior_1K",
            alb_path=tex["int_alb"], nrm_path=tex["int_nrm"], orm_path=tex["int_orm"],
            nrm_strength=1.10,
        ),
        make_pbr_mat(
            "SK_FOBanner_1K",
            alb_path=tex["banner_alb"], nrm_path=tex["banner_nrm"], orm_path=tex["banner_orm"],
            emi_path=tex["banner_emi"], emi_str=0.42, nrm_strength=1.05,
        ),
        make_pbr_mat(
            "SK_CommandWindowRed_1K",
            alb_path=tex["cmd_alb"], orm_path=tex["cmd_orm"], emi_path=tex["cmd_emi"],
            emi_str=4.4,
        ),
        make_pbr_mat(
            "SK_RunwayAmberRed_1K",
            alb_path=tex["rw_alb"], orm_path=tex["rw_orm"], emi_path=tex["rw_emi"],
            emi_str=4.8,
        ),
        make_pbr_mat(
            "SK_InteriorGlowWhite_1K",
            alb_path=tex["intlight_alb"], emi_path=tex["intlight_emi"],
            metallic=0.10, roughness=0.22, emi_str=4.5,
        ),
        make_pbr_mat(
            "SK_ShieldShimmer_1K",
            alb_path=tex["shield_rgba"], emi_path=tex["shield_emi"],
            metallic=0.05, roughness=0.14, emi_str=3.4,
            use_alpha=True, double_sided=True,
        ),
        make_pbr_mat(
            "SK_BeaconRed",
            base_color=(0.88, 0.08, 0.08), metallic=0.15, roughness=0.25,
            emi_color=(1.0, 0.10, 0.08), emi_str=6.2,
        ),
    ]

    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # =======================================================================
    # ZONE 1: 35m SUBTERRANEAN CLIFFSIDE FOUNDATION SKIRT & CANTILEVER PIERS
    #         Z = -35.0m .. 0.0m (embeds cleanly into steep snowy hillsides!)
    # =======================================================================
    # Massive battered rear/core subterranean foundation monolith (X=-95..+95, Y=-18..+53)
    add_tapered_prism(
        bm, uv,
        bot_xy=(190.0, 72.0),
        top_xy=(184.0, 68.0),
        z0=-35.0, z1=0.0,
        xform=Matrix.Translation((0.0, 17.0, 0.0)),
        mat_idx=M_CONC, bevel_w=0.45, segs=2, uv_scale=0.038,
        y_shift_top=1.0
    )

    # Massive stepped forward subterranean cliff retaining wall under the apron root
    add_tapered_prism(
        bm, uv,
        bot_xy=(168.0, 32.0),
        top_xy=(164.0, 28.0),
        z0=-35.0, z1=-1.0,
        xform=Matrix.Translation((0.0, -32.0, 0.0)),
        mat_idx=M_CONC, bevel_w=0.42, segs=2, uv_scale=0.04,
        y_shift_top=0.8
    )

    # 5 Colossal Cantilevered Under-Apron Cliff Buttress Piers (inspired directly by reference image!)
    pier_specs = [
        (-74.0, -56.0, 11.5, 28.0, -35.0),
        (-36.0, -64.5, 13.5, 34.0, -35.0),
        (0.0,   -68.0, 16.5, 38.0, -35.0),
        (36.0,  -64.5, 13.5, 34.0, -35.0),
        (74.0,  -56.0, 11.5, 28.0, -35.0),
    ]
    for px, py_tip, pw, pd, pz0 in pier_specs:
        # Main battered brutalist cliff pier descending to Z=-35m
        add_tapered_prism(
            bm, uv,
            bot_xy=(pw + 3.2, pd + 2.5),
            top_xy=(pw, pd),
            z0=pz0, z1=-1.2,
            xform=Matrix.Translation((px, py_tip + pd * 0.5, 0.0)),
            mat_idx=M_CONC, bevel_w=0.38, segs=2, uv_scale=0.042,
            y_shift_top=-1.4
        )
        # Angled forward-cantilevered corbel haunch fanning beneath the protruding prow
        add_tapered_prism(
            bm, uv,
            bot_xy=(pw * 0.82, 4.5),
            top_xy=(pw * 1.18, 12.0),
            z0=-14.0, z1=-1.2,
            xform=Matrix.Translation((px, py_tip + 3.2, 0.0)),
            mat_idx=M_ARMOR, bevel_w=0.25, segs=2, uv_scale=0.055,
            y_shift_top=-3.6
        )
        # Vertical dark steel recessed drainage/expansion rib down front nose of each cliff pier
        add_beveled_box(
            bm, uv, (2.2, 1.8, 30.0),
            Matrix.Translation((px, py_tip - 0.2, -18.5))
            @ Matrix.Rotation(math.radians(-4.5), 4, "X"),
            mat_idx=M_MACH, bevel_w=0.14, segs=1, uv_scale=0.06
        )
        # Horizontal structural tie-collar ledges on cliff piers
        for z_col in (-10.0, -21.0):
            add_beveled_box(
                bm, uv, (pw + 3.4, pd * 0.72, 1.8),
                Matrix.Translation((px, py_tip + pd * 0.42, z_col)),
                mat_idx=M_ARMOR, bevel_w=0.16, segs=1, uv_scale=0.055
            )

    # Heavy under-apron horizontal steel cross-girders & diagonal X-bracing between piers
    for x_a, x_b, y_span in [(-74.0, -36.0, -49.0), (-36.0, 0.0, -55.0), (0.0, 36.0, -55.0), (36.0, 74.0, -49.0)]:
        xm = (x_a + x_b) * 0.5
        span_w = abs(x_b - x_a) - 7.0
        for z_g in (-3.2, -10.5):
            add_beveled_box(
                bm, uv, (span_w, 2.2, 1.85),
                Matrix.Translation((xm, y_span, z_g)),
                mat_idx=M_MACH, bevel_w=0.14, segs=1, uv_scale=0.06
            )
        add_beam_between(bm, uv, (x_a + 5.0, y_span, -3.2), (x_b - 5.0, y_span, -10.5), 1.0, 1.2, mat_idx=M_ARMOR, bevel_w=0.08)
        add_beam_between(bm, uv, (x_a + 5.0, y_span, -10.5), (x_b - 5.0, y_span, -3.2), 1.0, 1.2, mat_idx=M_ARMOR, bevel_w=0.08)

    # =======================================================================
    # ZONE 2: PROTRUDING BRUTALIST CONCRETE LANDING APRON DECK (Y = -72..-16)
    #         Directly echoing the stepped cantilevered TFA reference deck!
    # =======================================================================
    # Main wide concrete flight deck slab (top surface strictly at Z = 0.0m!)
    apron_xy = [
        (-86.0, -16.0),
        (-84.0, -57.0),
        (-71.0, -64.0),
        (-65.5, -64.0),
        (-63.5, -69.5),  # Port launch prow nose
        (-40.5, -69.5),
        (-38.5, -63.0),
        (-21.0, -63.0),
        (-18.5, -72.0),  # Center hero launch prow nose (reaches exact Y = -72.0m!)
        (18.5,  -72.0),
        (21.0,  -63.0),
        (38.5,  -63.0),
        (40.5,  -69.5),  # Starboard launch prow nose
        (63.5,  -69.5),
        (65.5,  -64.0),
        (71.0,  -64.0),
        (84.0,  -57.0),
        (86.0,  -16.0),
    ]
    add_extruded_poly_z(bm, uv, apron_xy, z0=-2.6, z1=0.0, mat_idx=M_APRON, bevel_w=0.28, segs=2, uv_scale=0.032)

    # Stepped reinforced dark-steel armored belly skirt beneath apron lip (Z=-4.4..-2.4)
    apron_belly_xy = [(px * 0.96, py + 1.8 if py < -50.0 else py) for (px, py) in apron_xy]
    add_extruded_poly_z(bm, uv, apron_belly_xy, z0=-4.4, z1=-2.3, mat_idx=M_ARMOR, bevel_w=0.18, segs=1, uv_scale=0.05)

    # Perimeter Armored Blast-Lip Curbs, Cantilevered Steel Edge Girders & Guidance Beacons
    for i in range(len(apron_xy) - 1):
        p0 = apron_xy[i]
        p1 = apron_xy[i + 1]
        # Skip rear edge (connects to bunker)
        if p0[1] > -17.0 and p1[1] > -17.0:
            continue
        v0 = Vector((p0[0], p0[1], 0.48))
        v1 = Vector((p1[0], p1[1], 0.48))
        edge_len = (v1 - v0).length
        if edge_len < 1.0:
            continue
        # Armored perimeter steel curb girder along apron rim
        add_beam_between(bm, uv, v0, v1, 1.35, 1.05, mat_idx=M_ARMOR, bevel_w=0.12, segs=1, uv_scale=0.06)
        # Stepped low safety handrail / antenna curb lip
        add_beam_between(
            bm, uv,
            Vector((p0[0], p0[1], 1.28)),
            Vector((p1[0], p1[1], 1.28)),
            0.26, 0.24, mat_idx=M_MACH, bevel_w=0.04
        )
        # Edge bollard stanchions & amber/red perimeter deck beacons along outer prow
        n_bol = max(2, int(edge_len / 7.5))
        for b_i in range(n_bol):
            bt = (float(b_i) + 0.5) / float(n_bol)
            bp = v0.lerp(v1, bt)
            add_beveled_box(
                bm, uv, (0.68, 0.68, 1.35),
                Matrix.Translation((bp.x, bp.y, 0.72)),
                mat_idx=M_MACH, bevel_w=0.06, segs=1
            )
            if bp.y < -52.0:
                add_revolved_profile(
                    bm, uv, [(0.24, 1.38), (0.28, 1.56), (0.14, 1.72)],
                    segs=16, mat_idx=M_BEACON if (b_i % 2 == 0) else M_RUNWAY,
                    xform=Matrix.Translation((bp.x, bp.y, 0.0)),
                    cap_bot=False, cap_top=True, smooth=True
                )

    # 3 Illuminated Exterior TIE Fighter Launch Runways extending from bay mouths to prow tips!
    for r_cx, y_bay_m, y_prow, rw_w in [
        (-52.0, -18.0, -68.2, 7.6),
        (0.0,   -22.0, -70.6, 9.2),
        (52.0,  -18.0, -68.2, 7.6),
    ]:
        r_len = y_bay_m - y_prow
        # Recessed armored runway border guide rails
        for sgn in (-1.0, 1.0):
            add_beveled_box(
                bm, uv, (1.15, r_len, 0.34),
                Matrix.Translation((r_cx + sgn * (rw_w * 0.52), (y_bay_m + y_prow) * 0.5, 0.17)),
                mat_idx=M_ARMOR, bevel_w=0.06, segs=1, uv_scale=0.06
            )
            # Glowing side runway edge guide light strips
            add_beveled_box(
                bm, uv, (0.36, r_len - 1.5, 0.18),
                Matrix.Translation((r_cx + sgn * (rw_w * 0.52 - 0.68), (y_bay_m + y_prow) * 0.5, 0.10)),
                mat_idx=M_RUNWAY, bevel_w=0.02, segs=1, uv_scale=0.14
            )
        # Main glowing amber/red centerline launch runway strip across the concrete apron!
        add_quad_uv(
            bm, uv,
            (r_cx - 1.75, y_prow + 0.8, 0.07),
            (r_cx + 1.75, y_prow + 0.8, 0.07),
            (r_cx + 1.75, y_bay_m + 0.2, 0.07),
            (r_cx - 1.75, y_bay_m + 0.2, 0.07),
            mat_idx=M_RUNWAY,
            uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, r_len * 0.14), (0.0, r_len * 0.14)],
            desired_normal=(0.0, 0.0, 1.0),
        )
        # Transverse threshold launch-bar lights at prow nose & bay entrance
        for y_bar in (y_prow + 1.6, y_prow + 5.2, y_bay_m - 3.2):
            add_beveled_box(
                bm, uv, (rw_w * 0.92, 0.95, 0.22),
                Matrix.Translation((r_cx, y_bar, 0.11)),
                mat_idx=M_RUNWAY, bevel_w=0.04, segs=1, uv_scale=0.16
            )
        # Cantilevered armored prow blast-deflector nose fin on each side of prow tip
        for sgn in (-1.0, 1.0):
            add_tapered_prism(
                bm, uv,
                bot_xy=(3.2, 7.2),
                top_xy=(1.8, 4.8),
                z0=-1.8, z1=1.85,
                xform=Matrix.Translation((r_cx + sgn * (rw_w * 0.95), y_prow + 3.2, 0.0)),
                mat_idx=M_CONC, bevel_w=0.16, segs=1, uv_scale=0.05,
                y_shift_top=1.0
            )

    # Tactical ground support equipment / armored TIE power umbilical kiosks on apron shoulders
    for kx, ky in [(-27.0, -42.0), (27.0, -42.0), (-74.0, -34.0), (74.0, -34.0), (-29.5, -55.0), (29.5, -55.0)]:
        add_tapered_prism(
            bm, uv,
            bot_xy=(4.6, 6.2),
            top_xy=(3.4, 4.8),
            z0=0.0, z1=3.2,
            xform=Matrix.Translation((kx, ky, 0.0)),
            mat_idx=M_ARMOR, bevel_w=0.16, segs=1, uv_scale=0.07
        )
        add_beveled_box(
            bm, uv, (2.2, 0.35, 0.65),
            Matrix.Translation((kx, ky - 2.65, 2.15)),
            mat_idx=M_RUNWAY, bevel_w=0.03, segs=1
        )
        add_cylinder_between(bm, uv, (kx + 1.2, ky, 3.0), (kx + 1.2, ky, 6.8), 0.18, 0.09, segs=16, mat_idx=M_MACH)

    # =======================================================================
    # ZONE 3: MASSIVE SLOPED BRUTALIST CONCRETE MOUNTAINSIDE FORTRESS BUNKER
    #         + 3 DEEPLY RECESSED TRAPEZOIDAL TIE FIGHTER LAUNCH HANGAR BAYS
    # =======================================================================
    # Build all 3 complete recessed trapezoidal hangar bays FIRST so exact coordinates are locked!
    # Bay 1 (Port):      cx=-52.0, y=-18..+26 (44m deep), w_bot=28, w_top=19, h=20.5
    # Bay 2 (Center):    cx=  0.0, y=-22..+30 (52m deep), w_bot=32, w_top=22, h=24.0
    # Bay 3 (Starboard): cx=+52.0, y=-18..+26 (44m deep), w_bot=28, w_top=19, h=20.5
    build_hangar_bay_unit(bm, uv, cx=-52.0, y_front=-18.0, y_back=26.0, w_bot=28.0, w_top=19.0, h_bay=20.5, is_center=False, mats_idx=mats_idx)
    build_hangar_bay_unit(bm, uv, cx=0.0,   y_front=-22.0, y_back=30.0, w_bot=32.0, w_top=22.0, h_bay=24.0, is_center=True,  mats_idx=mats_idx)
    build_hangar_bay_unit(bm, uv, cx=52.0,  y_front=-18.0, y_back=26.0, w_bot=28.0, w_top=19.0, h_bay=20.5, is_center=False, mats_idx=mats_idx)

    # --- Solid Rear Mountainside Bunker Massif (behind all 3 bays: Y=+30.5..+53.0) ---
    add_tapered_prism(
        bm, uv,
        bot_xy=(188.0, 23.0),
        top_xy=(164.0, 21.0),
        z0=0.0, z1=39.0,
        xform=Matrix.Translation((0.0, 41.5, 0.0)),
        mat_idx=M_CONC, bevel_w=0.45, segs=2, uv_scale=0.036,
        y_shift_top=1.0
    )
    # Central rear citadel extension rising to Z=54.0m
    add_tapered_prism(
        bm, uv,
        bot_xy=(66.0, 25.0),
        top_xy=(56.0, 21.0),
        z0=36.0, z1=54.0,
        xform=Matrix.Translation((0.0, 36.5, 0.0)),
        mat_idx=M_CONC, bevel_w=0.40, segs=2, uv_scale=0.038,
        y_shift_top=1.5
    )

    # --- Twin Inner Dividing Fortress Monolith Pylons (between Bay 1/2 and Bay 2/3) ---
    # Exact trapezoidal cross-section matching Bay 1/3 inner slope (-38..-42.5) and Bay 2 slope (-16..-21)!
    for sgn in (-1.0, 1.0):
        # Lower solid concrete dividing wall (Z=0..24.5m, Y=-22.5..+31.0m) - ZERO bay intrusion!
        pts_lo = [
            (sgn * 16.0, 0.0),
            (sgn * 38.0, 0.0),
            (sgn * 42.5, 20.5),
            (sgn * 42.5, 24.5),
            (sgn * 21.0, 24.5),
        ]
        if sgn < 0.0:
            pts_lo.reverse()
        add_extruded_poly_y(bm, uv, pts_lo, y0=-22.5, y1=31.0, mat_idx=M_CONC, bevel_w=0.32, segs=2, uv_scale=0.04)

        # Monumental Forward-Stepped First Order Vertical Banner Tower Monolith (X=+-27.2, Z=0..46.5m)
        # Narrowed cleanly at base so it sits safely inside [17.5..36.5] without touching bays!
        add_tapered_prism(
            bm, uv,
            bot_xy=(16.8, 18.0),
            top_xy=(14.4, 15.0),
            z0=0.0, z1=46.5,
            xform=Matrix.Translation((sgn * 27.2, -16.2, 0.0)),
            mat_idx=M_CONC, bevel_w=0.38, segs=2, uv_scale=0.04,
            y_shift_top=1.2
        )
        # Crown armored parapet cap on each inner banner tower
        add_tapered_prism(
            bm, uv,
            bot_xy=(15.6, 16.2),
            top_xy=(13.6, 13.8),
            z0=46.2, z1=49.2,
            xform=Matrix.Translation((sgn * 27.2, -15.0, 0.0)),
            mat_idx=M_ARMOR, bevel_w=0.22, segs=2, uv_scale=0.055
        )
        # Vertical armored side buttress ribs on the inner monoliths
        for rz in (11.0, 24.0, 36.0):
            add_beveled_box(
                bm, uv, (17.2 - rz * 0.04, 1.8, 1.3),
                Matrix.Translation((sgn * 27.2, -24.4 + rz * 0.03, rz)),
                mat_idx=M_ARMOR, bevel_w=0.14, segs=1, uv_scale=0.06
            )

        # TWIN HERO FIRST ORDER CRIMSON VERTICAL BANNER RECESSES (X = +-27.2, Z = 4.2..40.8m!)
        build_banner_recess_monolith(
            bm, uv, cx=sgn * 27.2, y_front=-24.9, width=8.6, z0=4.2, z1=40.8,
            mats_idx=mats_idx, seed_id=(1 if sgn < 0 else 2)
        )

    # --- Twin Outer Sloped Glacis Cliff-Anchor Bastion Wings (X = -95..-66 and +66..+95) ---
    for sgn in (-1.0, 1.0):
        # Exact trapezoidal solid outer bunker bastion wall hugging outer slope of Bay 1 / Bay 3!
        pts_wing = [
            (sgn * 66.0, 0.0),
            (sgn * 95.0, 0.0),
            (sgn * 93.5, 11.5),
            (sgn * 83.0, 38.5),
            (sgn * 61.5, 38.5),
            (sgn * 61.5, 20.5),
        ]
        if sgn < 0.0:
            pts_wing.reverse()
        add_extruded_poly_y(bm, uv, pts_wing, y0=-18.5, y1=49.0, mat_idx=M_CONC, bevel_w=0.40, segs=2, uv_scale=0.038)

        # Heavy forward-cantilevered brutalist armored glacis buttress fins along outer slope
        for by_f in (-12.0, 2.0, 16.0, 30.0):
            pts_fin = [
                (sgn * 86.0, 0.0),
                (sgn * 95.0, 0.0),
                (sgn * 94.0, 8.5),
                (sgn * 82.0, 34.0),
                (sgn * 79.0, 34.0),
            ]
            if sgn < 0.0:
                pts_fin.reverse()
            add_extruded_poly_y(bm, uv, pts_fin, y0=by_f - 2.4, y1=by_f + 2.4, mat_idx=M_ARMOR, bevel_w=0.22, segs=1, uv_scale=0.05)

        # Flanking Outer Vertical Crimson Banner Monolith Towers (X = +-76.5, echoing TFA reference!)
        add_tapered_prism(
            bm, uv,
            bot_xy=(13.6, 16.5),
            top_xy=(11.6, 13.5),
            z0=0.0, z1=36.5,
            xform=Matrix.Translation((sgn * 76.5, -13.5, 0.0)),
            mat_idx=M_CONC, bevel_w=0.35, segs=2, uv_scale=0.04,
            y_shift_top=1.0
        )
        add_tapered_prism(
            bm, uv,
            bot_xy=(12.6, 14.5),
            top_xy=(10.8, 12.2),
            z0=36.2, z1=39.2,
            xform=Matrix.Translation((sgn * 76.5, -12.5, 0.0)),
            mat_idx=M_ARMOR, bevel_w=0.20, segs=2, uv_scale=0.055
        )
        build_banner_recess_monolith(
            bm, uv, cx=sgn * 76.5, y_front=-21.4, width=6.0, z0=4.5, z1=31.8,
            mats_idx=mats_idx, seed_id=(3 if sgn < 0 else 4)
        )

    # --- Flanking Wing Roof Decks Above Bays 1 & 3 (Z = +20.8 .. +38.8m) ---
    for sgn in (-1.0, 1.0):
        # Upper concrete bunker volume directly above flanking hangar bay ceiling
        add_tapered_prism(
            bm, uv,
            bot_xy=(44.0, 56.0),
            top_xy=(40.0, 50.0),
            z0=21.2, z1=38.8,
            xform=Matrix.Translation((sgn * 52.0, 10.0, 0.0)),
            mat_idx=M_CONC, bevel_w=0.40, segs=2, uv_scale=0.038,
            y_shift_top=2.2
        )
        # Sloped armored brow louver wall facing forward above flanking bay overhang
        add_tapered_prism(
            bm, uv,
            bot_xy=(34.0, 5.2),
            top_xy=(31.0, 3.6),
            z0=26.2, z1=37.5,
            xform=Matrix.Translation((sgn * 52.0, -18.2, 0.0)),
            mat_idx=M_ARMOR, bevel_w=0.24, segs=2, uv_scale=0.055,
            y_shift_top=1.4
        )
        # Flanking tactical recessed crimson observation slit above each outer bay
        add_beveled_box(
            bm, uv, (20.5, 2.2, 2.6),
            Matrix.Translation((sgn * 52.0, -19.8, 32.8)),
            mat_idx=M_MACH, bevel_w=0.14, segs=1
        )
        add_quad_uv(
            bm, uv,
            (sgn * 52.0 - 9.4, -20.95, 31.95),
            (sgn * 52.0 + 9.4, -20.95, 31.95),
            (sgn * 52.0 + 9.4, -20.95, 33.65),
            (sgn * 52.0 - 9.4, -20.95, 33.65),
            mat_idx=M_CMD,
            uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
            desired_normal=(0.0, -1.0, 0.0),
        )
        # Vertical mullions across flanking bay observation slits
        for m_i in range(7):
            mx = sgn * 52.0 - 8.4 + m_i * 2.8
            add_beveled_box(
                bm, uv, (0.34, 0.65, 2.15),
                Matrix.Translation((mx, -21.05, 32.8)),
                mat_idx=M_ARMOR, bevel_w=0.04, segs=1
            )
        # Heavy concrete rooftop parapet walls along front & outer edges of wing roof
        add_beveled_box(
            bm, uv, (42.0, 2.6, 2.4),
            Matrix.Translation((sgn * 52.0, -14.2, 39.8)),
            mat_idx=M_CONC, bevel_w=0.18, segs=1, uv_scale=0.045
        )
        add_beveled_box(
            bm, uv, (2.8, 52.0, 2.6),
            Matrix.Translation((sgn * 74.0, 12.0, 39.8)),
            mat_idx=M_CONC, bevel_w=0.18, segs=1, uv_scale=0.045
        )

    # =======================================================================
    # ZONE 4: CENTRAL CITADEL COMMAND SUPERSTRUCTURE & GLOWING RED WINDOWS
    #         (Directly above Center Bay: X=-28..+28, Z=+24.5..+54.0m)
    # =======================================================================
    # Lower command plinth rising cleanly above Center Bay ceiling (Z=24.8..36.5m)
    add_tapered_prism(
        bm, uv,
        bot_xy=(56.0, 56.0),
        top_xy=(50.0, 50.0),
        z0=24.8, z1=36.5,
        xform=Matrix.Translation((0.0, 4.5, 0.0)),
        mat_idx=M_CONC, bevel_w=0.40, segs=2, uv_scale=0.038,
        y_shift_top=1.5
    )

    # Recessed Tactical Command Bridge Gallery Core (Z=36.2..45.6m)
    add_tapered_prism(
        bm, uv,
        bot_xy=(48.0, 46.0),
        top_xy=(44.0, 42.0),
        z0=36.2, z1=45.6,
        xform=Matrix.Translation((0.0, 7.5, 0.0)),
        mat_idx=M_ARMOR, bevel_w=0.32, segs=2, uv_scale=0.05,
        y_shift_top=1.0
    )

    # Hero Cantilevered Brutalist Concrete Command Citadel Brow Crown (Z=45.2..54.0m)
    add_tapered_prism(
        bm, uv,
        bot_xy=(52.0, 50.0),
        top_xy=(44.0, 42.0),
        z0=45.2, z1=54.0,
        xform=Matrix.Translation((0.0, 4.5, 0.0)),
        mat_idx=M_CONC, bevel_w=0.42, segs=2, uv_scale=0.038,
        y_shift_top=2.2
    )
    # Armored lower sill ledge & angled forward blast overhang framing the glowing red bridge windows
    add_tapered_prism(
        bm, uv,
        bot_xy=(48.0, 7.5),
        top_xy=(46.0, 6.2),
        z0=35.4, z1=38.6,
        xform=Matrix.Translation((0.0, -18.5, 0.0)),
        mat_idx=M_ARMOR, bevel_w=0.22, segs=2, uv_scale=0.055,
        y_shift_top=-0.8
    )
    add_tapered_prism(
        bm, uv,
        bot_xy=(50.5, 9.5),
        top_xy=(45.5, 6.8),
        z0=44.6, z1=48.8,
        xform=Matrix.Translation((0.0, -18.8, 0.0)),
        mat_idx=M_ARMOR, bevel_w=0.24, segs=2, uv_scale=0.055,
        y_shift_top=1.5
    )

    # HERO GLOWING RED TACTICAL COMMAND BRIDGE PANORAMIC WINDOWS (Z=38.8..44.4m)
    # Faceted 3-panel trapezoidal panoramic wrap: main center bay + twin angled cheek panes!
    win_y = -17.8
    # Main wide forward tactical command window
    add_quad_uv(
        bm, uv,
        (-16.5, win_y, 38.8),
        (16.5,  win_y, 38.8),
        (15.8,  win_y - 0.55, 44.4),
        (-15.8, win_y - 0.55, 44.4),
        mat_idx=M_CMD,
        uvs=[(0.0, 0.0), (2.2, 0.0), (2.2, 1.0), (0.0, 1.0)],
        desired_normal=(0.0, -1.0, 0.0),
    )
    # Twin angled flanking cheek bridge windows
    for sgn in (-1.0, 1.0):
        add_quad_uv(
            bm, uv,
            (sgn * 16.5, win_y, 38.8),
            (sgn * 22.8, win_y + 4.2, 38.8),
            (sgn * 22.0, win_y + 3.8, 44.4),
            (sgn * 15.8, win_y - 0.55, 44.4),
            mat_idx=M_CMD,
            uvs=[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)],
            desired_normal=(sgn * 0.55, -0.82, 0.0),
        )
    # 13 Heavy Canted Black-Titanium Armored Mullions dividing the command bridge visor
    for m_i in range(13):
        mx = -16.2 + m_i * (32.4 / 12.0)
        mw = 0.72 if (m_i in (0, 4, 8, 12)) else 0.42
        add_beveled_box(
            bm, uv, (mw, 1.35, 6.0),
            Matrix.Translation((mx, win_y - 0.45, 41.6))
            @ Matrix.Rotation(math.radians(-6.0), 4, "X"),
            mat_idx=M_ARMOR, bevel_w=0.06, segs=1, uv_scale=0.08
        )
    # Upper secondary glowing red tactical command slit at Z=49.5..51.4m
    add_beveled_box(
        bm, uv, (28.0, 2.4, 2.6),
        Matrix.Translation((0.0, -16.4, 50.2)),
        mat_idx=M_MACH, bevel_w=0.14, segs=1
    )
    add_quad_uv(
        bm, uv,
        (-12.6, -17.65, 49.45),
        (12.6,  -17.65, 49.45),
        (12.6,  -17.65, 51.05),
        (-12.6, -17.65, 51.05),
        mat_idx=M_CMD,
        uvs=[(0.0, 0.0), (1.6, 0.0), (1.6, 1.0), (0.0, 1.0)],
        desired_normal=(0.0, -1.0, 0.0),
    )
    for m_i in range(9):
        mx = -11.2 + m_i * 2.8
        add_beveled_box(
            bm, uv, (0.34, 0.55, 1.9),
            Matrix.Translation((mx, -17.72, 50.25)),
            mat_idx=M_ARMOR, bevel_w=0.04, segs=1
        )
    # Heavy vertical structural cheek gussets flanking the central command citadel
    for sgn in (-1.0, 1.0):
        for gy in (-12.0, -2.0, 8.0, 18.0):
            add_beveled_box(
                bm, uv, (2.6, 2.2, 18.5),
                Matrix.Translation((sgn * 25.4, gy, 44.5)),
                mat_idx=M_ARMOR, bevel_w=0.16, segs=1, uv_scale=0.055
            )

    # Central Citadel Roof Parapet & Armored Mechanical Equipment Wells (Z=53.5..56.5m)
    add_beveled_box(bm, uv, (44.0, 2.4, 2.2), Matrix.Translation((0.0, -13.6, 54.8)), mat_idx=M_CONC, bevel_w=0.18, segs=1)
    add_beveled_box(bm, uv, (44.0, 2.4, 2.2), Matrix.Translation((0.0, 26.2, 54.8)), mat_idx=M_CONC, bevel_w=0.18, segs=1)
    for sgn in (-1.0, 1.0):
        add_beveled_box(bm, uv, (2.4, 41.0, 2.2), Matrix.Translation((sgn * 21.0, 6.4, 54.8)), mat_idx=M_CONC, bevel_w=0.18, segs=1)

    # =======================================================================
    # ZONE 5: ROOFTOP EXHAUST STACKS, ICONIC ARMORED COMMS FIN (Z=75.0m),
    #         RADAR DISH, CONDUITS & THICK DRIFTED ALPINE SNOWBANKS!
    # =======================================================================
    # 4 Primary Heavy Rooftop Thermal Exhaust Stacks (2 per flanking roof terrace!)
    build_exhaust_stack(bm, uv, cx=-45.5, cy=14.0, z_base=38.8, height=19.5, radius=3.5, mats_idx=mats_idx)
    build_exhaust_stack(bm, uv, cx=-60.5, cy=25.0, z_base=38.8, height=16.5, radius=3.0, mats_idx=mats_idx)
    build_exhaust_stack(bm, uv, cx=45.5,  cy=14.0, z_base=38.8, height=19.5, radius=3.5, mats_idx=mats_idx)
    build_exhaust_stack(bm, uv, cx=60.5,  cy=25.0, z_base=38.8, height=16.5, radius=3.0, mats_idx=mats_idx)

    # Rooftop armored radiator louver housings & coolant manifolds connecting stacks to central core
    for sgn in (-1.0, 1.0):
        # Armored rooftop cooling plant bunker box on each wing roof
        add_tapered_prism(
            bm, uv,
            bot_xy=(16.0, 14.0),
            top_xy=(13.5, 11.8),
            z0=38.6, z1=44.2,
            xform=Matrix.Translation((sgn * 48.0, -2.5, 0.0)),
            mat_idx=M_ARMOR, bevel_w=0.22, segs=2, uv_scale=0.055
        )
        # Louvered side radiator vents on cooling plant
        for lv_i in range(4):
            add_beveled_box(
                bm, uv, (10.5, 0.55, 0.65),
                Matrix.Translation((sgn * 48.0, -9.2 + lv_i * 0.12, 40.2 + lv_i * 0.95)),
                mat_idx=M_MACH, bevel_w=0.05, segs=1
            )
        # Twin heavy insulated 24-segment coolant conduits running across roof from exhaust stacks to citadel core
        for py_pipe in (10.5, 17.5):
            add_curved_pipe(
                bm, uv,
                [
                    (sgn * 22.0, py_pipe, 42.5),
                    (sgn * 34.0, py_pipe, 41.2),
                    (sgn * 44.0, py_pipe, 41.2),
                ],
                radius=0.85, segs=24, mat_idx=M_ARMOR
            )

    # Rooftop Tactical Parabolic Radar Dish on port forward citadel terrace
    build_radar_dish_assembly(bm, uv, cx=-13.8, cy=-4.2, z_base=54.0, mats_idx=mats_idx)

    # --- HERO SWEPT-BACK FIRST ORDER ARMORED COMMS FIN (Peaks at exact Z = +75.0m!) ---
    # Heavy stepped octagonal/trapezoidal armor pedestal base on central citadel roof
    add_tapered_prism(
        bm, uv,
        bot_xy=(14.5, 32.0),
        top_xy=(10.2, 26.5),
        z0=53.5, z1=58.2,
        xform=Matrix.Translation((0.0, 12.5, 0.0)),
        mat_idx=M_CONC, bevel_w=0.32, segs=2, uv_scale=0.045,
        y_shift_top=1.5
    )
    # Main Swept Dorsal Armored Comms Blade (YZ profile extruded across X!)
    # Sweeps boldly backward (+Y) and skyward to Z = 74.2m like a Resurgent-class dorsal bridge fin!
    fin_yz = [
        (-1.5, 57.5),
        (25.5, 57.5),
        (28.5, 73.6),
        (16.0, 74.4),
        (7.5,  67.5),
    ]
    # Build fin as multi-layered stepped armor blade (core + side cladding plates + dorsal spine!)
    # Transform YZ polygon into XY extrusion rotated around Z/Y cleanly using X-extrusion helper:
    def add_extruded_poly_x(yz_poly, x0, x1, mat_idx, bevel_w=0.18, segs=2, uv_scale=0.055):
        n_p = len(yz_poly)
        vl = [bm.verts.new(Vector((x0, py, pz))) for (py, pz) in yz_poly]
        vr = [bm.verts.new(Vector((x1, py, pz))) for (py, pz) in yz_poly]
        fs = []
        f0 = bm.faces.new(list(reversed(vl)))
        f0.material_index = mat_idx
        fs.append(f0)
        f1 = bm.faces.new(vr)
        f1.material_index = mat_idx
        fs.append(f1)
        for ii in range(n_p):
            jj = (ii + 1) % n_p
            f_s = bm.faces.new((vl[ii], vl[jj], vr[jj], vr[ii]))
            f_s.material_index = mat_idx
            fs.append(f_s)
        bmesh.ops.recalc_face_normals(bm, faces=fs)
        if bevel_w > 0.0:
            eds = list({e for f in fs for e in f.edges})
            res = bmesh.ops.bevel(
                bm, geom=eds, offset=bevel_w, offset_type="OFFSET",
                segments=segs, profile=0.5, affect="EDGES", clamp_overlap=True
            )
            for nf in res.get("faces", []):
                nf.material_index = mat_idx
                fs.append(nf)
        _apply_box_uv(fs, uv, None, uv_scale)
        return fs

    # Primary armored comms fin core
    add_extruded_poly_x(fin_yz, -2.4, 2.4, mat_idx=M_ARMOR, bevel_w=0.26, segs=2, uv_scale=0.05)
    # Layered mid-elevation heavy armor cladding cheek plates on both sides of fin
    fin_cheek_yz = [
        (3.0,  58.2),
        (23.8, 58.2),
        (25.8, 69.5),
        (16.8, 70.0),
        (10.5, 64.5),
    ]
    add_extruded_poly_x(fin_cheek_yz, -3.55, -2.25, mat_idx=M_CONC, bevel_w=0.18, segs=1, uv_scale=0.045)
    add_extruded_poly_x(fin_cheek_yz, 2.25, 3.55, mat_idx=M_CONC, bevel_w=0.18, segs=1, uv_scale=0.045)

    # Structural dorsal comms fin ribs & glowing crimson telemetry array slits on both cheeks
    for sgn in (-1.0, 1.0):
        for r_k in range(3):
            ry = 11.5 + r_k * 4.8
            add_beveled_box(
                bm, uv, (0.55, 1.15, 9.2),
                Matrix.Translation((sgn * 3.65, ry, 63.5))
                @ Matrix.Rotation(math.radians(-10.0), 4, "X"),
                mat_idx=M_MACH, bevel_w=0.06, segs=1
            )
        # Recessed crimson telemetry emitter bars along fin flank
        add_beveled_box(
            bm, uv, (0.32, 9.5, 0.55),
            Matrix.Translation((sgn * 3.58, 17.5, 66.2)),
            mat_idx=M_CMD, bevel_w=0.04, segs=1
        )

    # Forward-raked armored sensor blade crest & summit aviation obstruction beacon at exact Z = +75.0m!
    add_beveled_box(
        bm, uv, (1.45, 11.5, 1.1),
        Matrix.Translation((0.0, 21.8, 74.0)),
        mat_idx=M_MACH, bevel_w=0.12, segs=1
    )
    # Twin summit crimson aviation obstruction beacons (exact top Z = 75.0m!)
    for by_b in (16.8, 27.6):
        add_revolved_profile(
            bm, uv, [(0.42, 73.8), (0.52, 74.45), (0.38, 74.82), (0.06, 75.0)],
            segs=24, mat_idx=M_BEACON, xform=Matrix.Translation((0.0, by_b, 0.0)),
            cap_bot=False, cap_top=False, smooth=True
        )

    # Twin flanking armored telemetry antenna masts on starboard & port citadel roof corners
    for mx, my, m_top in [(15.2, 16.5, 69.5), (-15.2, 20.5, 66.5), (15.2, -5.5, 63.2)]:
        add_revolved_profile(
            bm, uv,
            [(1.45, 53.6), (1.15, 57.5), (0.78, 58.2), (0.52, m_top - 4.0), (0.28, m_top - 0.6)],
            segs=24, mat_idx=M_ARMOR, xform=Matrix.Translation((mx, my, 0.0)),
            cap_bot=False, cap_top=True, smooth=True
        )
        add_revolved_profile(
            bm, uv, [(0.26, m_top - 0.6), (0.38, m_top - 0.25), (0.06, m_top)],
            segs=24, mat_idx=M_BEACON, xform=Matrix.Translation((mx, my, 0.0)),
            cap_bot=False, cap_top=False, smooth=True
        )
        # Cross dipole tactical array bars
        for z_bar, span_b, ang_b in [(m_top - 5.5, 5.2, 25.0), (m_top - 3.0, 3.6, 115.0)]:
            add_beveled_box(
                bm, uv, (span_b, 0.28, 0.28),
                Matrix.Translation((mx, my, z_bar)) @ Matrix.Rotation(math.radians(ang_b), 4, "Z"),
                mat_idx=M_MACH, bevel_w=0.04, segs=1
            )

    # =======================================================================
    # THICK WIND-DRIFTED ALPINE SNOWBANKS ACROSS BUNKER ROOFS, FLANKS & APRON
    # =======================================================================
    # 1. Thick snowdrifts blanketing both flanking bunker roof terraces (Z=38.8m)
    for sgn, sd in [(-1.0, 201), (1.0, 307)]:
        # Broad rear wing roof drift piling deep toward rear mountainside & exhaust stacks
        x_lo, x_hi = (sgn * 74.5, sgn * 25.5) if sgn < 0 else (25.5, 74.5)
        add_snow_drift_pillow(
            bm, uv, x0=x_lo, x1=x_hi, y0=12.0, y1=50.5,
            z_base=38.7, max_height=5.6, nx=24, ny=16,
            mat_idx=M_SNOW, seed=sd, slope_bias_x=-sgn * 0.35, slope_bias_y=0.55, skirt_drop=1.4
        )
        # Front wing roof drift pillow banked against front parapet & cooling plant
        x_f0, x_f1 = (sgn * 72.5, sgn * 32.0) if sgn < 0 else (32.0, 72.5)
        add_snow_drift_pillow(
            bm, uv, x0=x_f0, x1=x_f1, y0=-15.5, y1=14.0,
            z_base=38.7, max_height=3.4, nx=18, ny=12,
            mat_idx=M_SNOW, seed=sd + 19, slope_bias_x=sgn * 0.28, slope_bias_y=-0.30, skirt_drop=1.2
        )
        # Snow pillow banked high on outer sloped glacis shoulder blending into alpine hillside
        x_g0, x_g1 = (-94.5, -75.0) if sgn < 0 else (75.0, 94.5)
        add_snow_drift_pillow(
            bm, uv, x0=x_g0, x1=x_g1, y0=-16.0, y1=48.0,
            z_base=10.5, max_height=7.2, nx=14, ny=18,
            mat_idx=M_SNOW, seed=sd + 41, slope_bias_x=-sgn * 0.65, slope_bias_y=0.35, skirt_drop=9.5
        )
        # Snow drifts tucked into the leeward corners of the concrete landing apron edges!
        x_a0, x_a1 = (-84.5, -67.5) if sgn < 0 else (67.5, 84.5)
        add_snow_drift_pillow(
            bm, uv, x0=x_a0, x1=x_a1, y0=-56.0, y1=-17.0,
            z_base=0.05, max_height=2.85, nx=14, ny=16,
            mat_idx=M_SNOW, seed=sd + 67, slope_bias_x=sgn * 0.55, slope_bias_y=0.45, skirt_drop=0.6
        )
        # Snow banks drifted at the base of the inner banner tower monoliths on the apron!
        x_m0, x_m1 = (-36.5, -18.5) if sgn < 0 else (18.5, 36.5)
        add_snow_drift_pillow(
            bm, uv, x0=x_m0, x1=x_m1, y0=-36.0, y1=-23.5,
            z_base=0.04, max_height=2.15, nx=12, ny=8,
            mat_idx=M_SNOW, seed=sd + 89, slope_bias_y=0.65, skirt_drop=0.5
        )
        # Snow cornice atop each inner & outer banner monolith cap
        x_c0, x_c1 = (sgn * 33.8, sgn * 20.6) if sgn < 0 else (20.6, 33.8)
        add_snow_drift_pillow(
            bm, uv, x0=x_c0, x1=x_c1, y0=-21.5, y1=-8.5,
            z_base=49.1, max_height=1.75, nx=10, ny=8,
            mat_idx=M_SNOW, seed=sd + 111, slope_bias_y=0.35, skirt_drop=0.5
        )

    # 2. Thick Snowbanks across the Central Citadel Roof Terrace (Z=54.0m) flanking the comms fin
    add_snow_drift_pillow(
        bm, uv, x0=-21.5, x1=-4.2, y0=-13.0, y1=26.0,
        z_base=53.9, max_height=3.6, nx=14, ny=18,
        mat_idx=M_SNOW, seed=511, slope_bias_x=-0.35, slope_bias_y=0.45, skirt_drop=1.0
    )
    add_snow_drift_pillow(
        bm, uv, x0=4.2, x1=21.5, y0=-13.0, y1=26.0,
        z_base=53.9, max_height=3.9, nx=14, ny=18,
        mat_idx=M_SNOW, seed=523, slope_bias_x=0.35, slope_bias_y=0.45, skirt_drop=1.0
    )
    # Rear massive alpine snow blanket crowning the back bunker slope (Y=+26..+52.5m)
    add_snow_drift_pillow(
        bm, uv, x0=-29.0, x1=29.0, y0=26.0, y1=51.5,
        z_base=53.5, max_height=5.2, nx=20, ny=12,
        mat_idx=M_SNOW, seed=547, slope_bias_y=0.40, skirt_drop=2.5
    )

    # =======================================================================
    # FINALIZE MESH, EDGE-SPLIT NORMALS, TRIANGULATE & EXPORT GLB
    # =======================================================================
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("SKHangarBunkerAAAMesh")
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new("SKHangarBunkerAAA", mesh)
    for m in mats:
        obj.data.materials.append(m)
    bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)

    # Crisp edge-split normals (preserves smooth snowbanks & 24/32-seg cylinders while sharpening concrete bevels)
    mod_es = obj.modifiers.new(name="EdgeSplit", type="EDGE_SPLIT")
    mod_es.use_edge_angle = True
    mod_es.split_angle = math.radians(38.0)
    mod_es.use_edge_sharp = False
    bpy.ops.object.modifier_apply(modifier="EdgeSplit")

    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Calculate Blender stats
    obj.data.calc_loop_triangles()
    tri_count = len(obj.data.loop_triangles)
    verts_co = np.array([v.co[:] for v in obj.data.vertices], dtype=np.float32)
    bmin = verts_co.min(axis=0).tolist()
    bmax = verts_co.max(axis=0).tolist()
    bsize = (verts_co.max(axis=0) - verts_co.min(axis=0)).tolist()

    os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_image_quality=90,
    )

    # Inspect actual exported GLB binary
    glb_stats = inspect_glb(OUT_GLB)
    stats = {
        "glb": OUT_GLB,
        "blender_tris": int(tri_count),
        "blender_verts": int(len(obj.data.vertices)),
        "blender_bbox_min": [round(x, 2) for x in bmin],
        "blender_bbox_max": [round(x, 2) for x in bmax],
        "blender_bbox_size": [round(x, 2) for x in bsize],
        **glb_stats,
    }
    print("SK_HANGAR_BUNKER_AAA_STATS=" + json.dumps(stats))
    with open(os.path.join(SCRATCH_DIR, "agent08_hangar_bunker_stats.json"), "w", encoding="ascii") as f:
        json.dump(stats, f, indent=2)
    return OUT_GLB, stats


def inspect_glb(glb_path):
    size_bytes = os.path.getsize(glb_path)
    with open(glb_path, "rb") as f:
        magic, version, length = struct.unpack("<4sII", f.read(12))
        chunk_len, chunk_type = struct.unpack("<II", f.read(8))
        gltf = json.loads(f.read(chunk_len).decode("utf-8"))

    imgs = gltf.get("images", [])
    texs = gltf.get("textures", [])
    mats = gltf.get("materials", [])
    mimes = {}
    for im in imgs:
        mt = im.get("mimeType", "?")
        mimes[mt] = mimes.get(mt, 0) + 1

    blend_mats = [m.get("name", "?") for m in mats if m.get("alphaMode") == "BLEND"]
    mins = [1e9, 1e9, 1e9]
    maxs = [-1e9, -1e9, -1e9]
    tris = 0
    accessors = gltf.get("accessors", [])
    for m in gltf.get("meshes", []):
        for p in m.get("primitives", []):
            acc = accessors[p["attributes"]["POSITION"]]
            for k in range(3):
                mins[k] = min(mins[k], acc["min"][k])
                maxs[k] = max(maxs[k], acc["max"][k])
            if "indices" in p:
                tris += accessors[p["indices"]]["count"] // 3

    size_gltf = [round(maxs[k] - mins[k], 2) for k in range(3)]
    print(
        f"[GLB] {os.path.basename(glb_path)}: {size_bytes:,} bytes ({size_bytes / 1048576.0:.2f} MB) | "
        f"tris={tris} | mats={len(mats)} texs={len(texs)} imgs={len(imgs)} mimes={mimes} | "
        f"blend_mats={blend_mats} | "
        f"glTF AABB min=({mins[0]:.2f}, {mins[1]:.2f}, {mins[2]:.2f}) "
        f"max=({maxs[0]:.2f}, {maxs[1]:.2f}, {maxs[2]:.2f}) "
        f"size=({size_gltf[0]:.2f}, {size_gltf[1]:.2f}, {size_gltf[2]:.2f})"
    )
    return {
        "size_bytes": int(size_bytes),
        "size_mb": round(size_bytes / 1048576.0, 2),
        "gltf_tris": int(tris),
        "materials": len(mats),
        "textures": len(texs),
        "images": len(imgs),
        "mimes": mimes,
        "blend_mats": blend_mats,
        "gltf_bbox_min": [round(x, 2) for x in mins],
        "gltf_bbox_max": [round(x, 2) for x in maxs],
        "gltf_bbox_size": size_gltf,
    }


# ===========================================================================
# 5. Blender 5.3 EEVEE Visual Verification (Re-imports Actual Exported GLB!)
# ===========================================================================

def _build_studio_alpine_cliff_backdrop():
    """
    Build a temporary snowy craggy Starkiller alpine hillside backdrop for the
    EEVEE verification renders ONLY (never exported to the GLB).
    Leaves the front cliff piers visible down to Z=-28m while embedding the rear
    and outer flanking slopes cleanly into drifted alpine snow & dark granite crags.
    """
    bm = bmesh.new()
    nx, ny = 64, 52
    x0, x1 = -340.0, 340.0
    y0, y1 = -240.0, 260.0
    grid = []
    for iy in range(ny + 1):
        v = float(iy) / float(ny)
        py = y0 + (y1 - y0) * v
        row = []
        for ix in range(nx + 1):
            u = float(ix) / float(nx)
            px = x0 + (x1 - x0) * u

            # Rising alpine mountain behind the bunker (Y > 15m) & flanking ridges (|X| > 90m)
            rear_rise = max(0.0, (py - 28.0) * 0.52)
            flank_rise = max(0.0, (abs(px) - 86.0) * 0.34) * max(0.0, min(1.0, (py + 70.0) / 110.0))
            # Steep snowy cliff valley dropping away in front of the cantilevered apron (Y < -52m)
            front_drop = -24.0 if py < -40.0 else (-24.0 * max(0.0, (-py + 12.0) / 52.0))
            crag = (
                math.sin(px * 0.038 + py * 0.025) * 6.5
                + math.cos(px * 0.085 - py * 0.062) * 3.2
                + math.sin(px * 0.16 + py * 0.14) * 1.4
            )
            pz = front_drop + rear_rise + flank_rise + crag

            # Keep front bay & apron zone strictly below Z=-24m so cliff piers read clearly!
            if abs(px) < 88.0 and py < -20.0:
                pz = min(pz, -24.5 + crag * 0.35)
            # Keep interior bay footprint below Z=-6m so ground never pokes into hangars
            if abs(px) < 88.0 and -22.0 <= py <= 34.0:
                pz = min(pz, -8.0)

            row.append(bm.verts.new(Vector((px, py, pz))))
        grid.append(row)

    for iy in range(ny):
        for ix in range(nx):
            f = bm.faces.new((grid[iy][ix], grid[iy][ix + 1], grid[iy + 1][ix + 1], grid[iy + 1][ix]))
            f.smooth = True

    mesh = bpy.data.meshes.new("AlpineBackdropMesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("AlpineBackdrop", mesh)
    mat = bpy.data.materials.new("AlpineSnowRock")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    # Blend crisp alpine snow & dark granite crags using slope (Normal Z)
    geom = nt.nodes.new("ShaderNodeNewGeometry")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.56
    ramp.color_ramp.elements[0].color = (0.09, 0.105, 0.13, 1.0)  # Dark Starkiller granite crags
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = (0.80, 0.86, 0.94, 1.0)  # Crisp alpine snow
    nt.links.new(geom.outputs["Normal"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.72
    bsdf.inputs["Metallic"].default_value = 0.02
    obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    return obj


def render_verification_shots(glb_path, scratch_dir):
    clear_scene()
    bpy.ops.import_scene.gltf(filepath=glb_path)

    # Ensure translucent shield material renders with clean alpha blending in EEVEE preview
    for mat in bpy.data.materials:
        if "ShieldShimmer" in mat.name:
            if hasattr(mat, "surface_render_method"):
                mat.surface_render_method = "BLENDED"
            elif hasattr(mat, "blend_method"):
                mat.blend_method = "BLEND"

    _build_studio_alpine_cliff_backdrop()

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1440
    scene.render.resolution_y = 900
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = 0.05

    if hasattr(scene.eevee, "use_raytracing"):
        scene.eevee.use_raytracing = True
    if hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = 64

    # Cold crisp Starkiller Base overcast-alpine sky environment
    world = bpy.data.worlds.new("StarkillerAlpineWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out_w = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    if hasattr(sky, "sun_disc"):
        sky.sun_disc = True
    sky.sun_elevation = math.radians(22.0)
    sky.sun_rotation = math.radians(142.0)
    if hasattr(sky, "air_density"):
        sky.air_density = 1.45
    if hasattr(sky, "dust_density"):
        sky.dust_density = 1.15
    bg.inputs["Strength"].default_value = 0.42
    nt.links.new(sky.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out_w.inputs["Surface"])

    # Crisp cold winter sun raking across the brutalist concrete, snowdrifts & bay overhangs
    sun_d = bpy.data.lights.new("AlpineSun", type="SUN")
    sun_d.energy = 2.85
    sun_d.color = (0.94, 0.97, 1.0)
    sun_d.angle = math.radians(1.6)
    sun = bpy.data.objects.new("AlpineSun", sun_d)
    sun.rotation_euler = (math.radians(58.0), math.radians(12.0), math.radians(-136.0))
    bpy.context.collection.objects.link(sun)

    # Cool alpine snow-bounce fill light from lower front-right
    fill_d = bpy.data.lights.new("SnowBounceFill", type="SUN")
    fill_d.energy = 0.65
    fill_d.color = (0.64, 0.78, 0.96)
    fill = bpy.data.objects.new("SnowBounceFill", fill_d)
    fill.rotation_euler = (math.radians(102.0), 0.0, math.radians(48.0))
    bpy.context.collection.objects.link(fill)

    # Interior hangar bay practical fill lights (simulating emissive interior GI in real-time EEVEE)
    for b_name, bx, by, bz, e_val, col in [
        ("BayCenterGlow", 0.0,   4.0, 12.0, 260000.0, (0.78, 0.89, 1.0)),
        ("BayCenterWarm", 0.0,  -6.0,  4.0,  95000.0, (1.0,  0.54, 0.22)),
        ("BayPortGlow",  -52.0,  4.0, 10.5, 190000.0, (0.78, 0.89, 1.0)),
        ("BayStbdGlow",   52.0,  4.0, 10.5, 190000.0, (0.78, 0.89, 1.0)),
    ]:
        ld = bpy.data.lights.new(b_name, type="POINT")
        ld.energy = e_val
        ld.color = col
        ld.shadow_soft_size = 4.5
        ld.use_shadow = False
        lo = bpy.data.objects.new(b_name, ld)
        lo.location = Vector((bx, by, bz))
        bpy.context.collection.objects.link(lo)

    cam_d = bpy.data.cameras.new("InspectCam")
    cam_d.clip_start = 0.5
    cam_d.clip_end = 4000.0
    cam = bpy.data.objects.new("InspectCam", cam_d)
    bpy.context.collection.objects.link(cam)
    scene.camera = cam

    shots = [
        # 1. Hero 3/4 wide establishing shot matching TFA reference angle & framing full 190m bunker + apron + cliffs
        ("agent08_hangar_bunker_hero.png", (-132.0, -182.0, 56.0), (2.0, -4.0, 17.0), 34.0),
        # 2. Architectural close-up peering into Center & Port bays, shield shimmer, banners, command bridge & snowbanks
        ("agent08_hangar_bunker_closeup.png", (-42.0, -86.0, 22.0), (-2.0, -4.0, 20.0), 34.0),
    ]
    os.makedirs(scratch_dir, exist_ok=True)
    rendered = []
    for fname, cpos, ctgt, lens_mm in shots:
        cam_d.lens = lens_mm
        cam.location = Vector(cpos)
        direction = Vector(ctgt) - cam.location
        cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        out_png = os.path.join(scratch_dir, fname)
        scene.render.filepath = out_png
        bpy.ops.render.render(write_still=True)
        print("RENDERED_EEVEE=" + out_png)
        rendered.append(out_png)
    return rendered


def main():
    glb_path, stats = build_sk_hangar_bunker_aaa()
    render_verification_shots(glb_path, SCRATCH_DIR)
    print("BUILD_SK_HANGAR_BUNKER_AAA=DONE")


if __name__ == "__main__":
    main()
