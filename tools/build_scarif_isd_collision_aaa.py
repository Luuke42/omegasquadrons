#!/usr/bin/env python3
"""
Build 5 Film-Reference AAA Rogue One Star Destroyer Collision, Severed Bridge,
Molten Hull Gash, and Shattered Shield Gate Ring-Arc Assets in Blender 5.3.

Exports packed 2K/1K PBR GLB assets (glTF 2.0, Y-up):
  1. assets/env/scarif_isd_severed_bridge_aaa.glb
  2. assets/env/scarif_isd_hull_gash_aaa.glb
  3. assets/env/scarif_isd_hull_slab_aaa.glb
  4. assets/env/scarif_isd_girder_wreck_aaa.glb
  5. assets/env/scarif_isd_gate_arc_aaa.glb

Re-imports all 5 GLBs fresh into Blender 5.3 EEVEE (AgX) and renders a 6-panel (3x2)
studio close-up verification sheet for visual inspection.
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
    r"\scratch\scarif_hammerhead_aaa"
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


def _height_to_normal(h, strength=3.5):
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


def _save_jpg(arr_u8, path, quality=88):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(arr_u8, mode="RGB").save(path, format="JPEG", quality=quality, optimize=True)


def _aztek_panels(size, seed=2016):
    S = size
    rng = np.random.default_rng(seed)
    seam = np.zeros((S, S), dtype=np.float32)
    pvar = np.zeros((S, S), dtype=np.float32)
    ph = np.zeros((S, S), dtype=np.float32)
    rivet = np.zeros((S, S), dtype=np.float32)

    sw = max(2, S // 384)
    y_cuts = [0]
    cy = 0
    while cy < S - S // 16:
        cy += int(rng.integers(S // 18, S // 8))
        if cy < S - S // 24:
            y_cuts.append(cy)
    y_cuts.append(S)

    for iy in range(len(y_cuts) - 1):
        y0, y1 = y_cuts[iy], y_cuts[iy + 1]
        seam[y0 : min(S, y0 + sw), :] = 1.0
        brng = np.random.default_rng(seed + 900 + iy * 31)
        x_cuts = [0]
        cx = 0
        while cx < S - S // 16:
            cx += int(brng.integers(S // 16, S // 7))
            if cx < S - S // 24:
                x_cuts.append(cx)
        x_cuts.append(S)
        for ix in range(len(x_cuts) - 1):
            x0, x1 = x_cuts[ix], x_cuts[ix + 1]
            tone = float(brng.choice([-0.09, -0.04, 0.0, 0.045, 0.085]) + brng.uniform(-0.02, 0.02))
            pvar[y0:y1, x0:x1] = tone
            ph[y0:y1, x0:x1] = tone * 1.8
            seam[y0:y1, x0 : min(S, x0 + sw)] = 1.0
            pw, row_h = x1 - x0, y1 - y0
            if brng.random() < 0.32 and pw >= 44 and row_h >= 36:
                hy0 = y0 + int(row_h * 0.22)
                hy1 = y1 - int(row_h * 0.22)
                hx0 = x0 + int(pw * 0.20)
                hx1 = x1 - int(pw * 0.20)
                dh = -0.32 if brng.random() < 0.6 else 0.24
                ph[hy0:hy1, hx0:hx1] += dh
                pvar[hy0:hy1, hx0:hx1] += dh * 0.14
                seam[hy0 : hy0 + sw, hx0:hx1] = 1.0
                seam[max(0, hy1 - sw) : hy1, hx0:hx1] = 1.0
                seam[hy0:hy1, hx0 : hx0 + sw] = 1.0
                seam[hy0:hy1, max(0, hx1 - sw) : hx1] = 1.0
            pad = max(4, sw * 3)
            if pw >= 48 and row_h >= 40:
                for ry in (y0 + pad, max(y0, y1 - pad - sw)):
                    for rx in (x0 + pad, max(x0, x1 - pad - sw)):
                        rivet[ry : min(S, ry + sw), rx : min(S, rx + sw)] = 1.0
    return seam, pvar, ph, rivet


def generate_pbr_textures(tex_dir):
    paths = {}

    # 1. Imperial Star Destroyer Light-Grey Aztek Hull Armor (1024px crisp, compact GLB)
    S = 1024
    seam, pvar, ph, rivet = _aztek_panels(S, seed=2016)
    grain = _fbm(S, 16, 4, seed=101)
    grime = _fbm(S, 6, 4, seed=202)
    base_rgb = np.array([0.67, 0.70, 0.74], dtype=np.float32)
    alb = base_rgb[None, None, :] * (1.0 + pvar[:, :, None] * 1.15 + (grain[:, :, None] - 0.5) * 0.08)
    alb *= (1.0 - seam[:, :, None] * 0.52)
    alb *= (1.0 - np.clip(grime - 0.52, 0.0, 1.0)[:, :, None] * 0.34)
    alb += rivet[:, :, None] * 0.07
    alb_u8 = np.clip(alb * 255.0, 0, 255).astype(np.uint8)

    h = 0.5 + ph * 0.22 - seam * 0.42 + rivet * 0.14 + (grain - 0.5) * 0.09
    nrm_u8 = _height_to_normal(h, strength=4.0)
    ao = np.clip(1.0 - seam * 0.58 - np.clip(grime - 0.55, 0.0, 1.0) * 0.28, 0.22, 1.0)
    rgh = np.clip(0.46 + (grain - 0.5) * 0.16 + seam * 0.24 - pvar * 0.35 + grime * 0.14, 0.28, 0.82)
    met = np.clip(0.38 + pvar * 0.45 - seam * 0.20 - grime * 0.12, 0.16, 0.62)
    orm_u8 = np.clip(np.stack([ao, rgh, met], axis=-1) * 255.0, 0, 255).astype(np.uint8)

    paths["hull_alb"] = os.path.join(tex_dir, "isd_hull_alb.jpg")
    paths["hull_nrm"] = os.path.join(tex_dir, "isd_hull_nrm.jpg")
    paths["hull_orm"] = os.path.join(tex_dir, "isd_hull_orm.jpg")
    _save_jpg(alb_u8, paths["hull_alb"], 90)
    _save_jpg(nrm_u8, paths["hull_nrm"], 90)
    _save_jpg(orm_u8, paths["hull_orm"], 90)

    # 2. Scorched & Heat-Blistered Hull Transition Plating (1024px)
    S2 = 1024
    seam2, pvar2, ph2, rivet2 = _aztek_panels(S2, seed=4099)
    soot = _fbm(S2, 5, 5, seed=303)
    blist = _ridged(S2, 14, 4, seed=404)
    sc_base = np.array([0.24, 0.25, 0.27], dtype=np.float32)
    sc_alb = sc_base[None, None, :] * (0.72 + 0.55 * soot[:, :, None] + pvar2[:, :, None] * 0.8)
    sc_alb *= (1.0 - seam2[:, :, None] * 0.60)
    # Faint heat-blued & soot-brown thermal oxidation tints
    sc_alb[:, :, 0] += np.clip(blist - 0.58, 0.0, 1.0) * 0.10
    sc_alb[:, :, 2] += np.clip(0.38 - soot, 0.0, 1.0) * 0.06
    sc_h = 0.5 + ph2 * 0.24 - seam2 * 0.46 + blist * 0.24
    sc_ao = np.clip(0.88 - seam2 * 0.52 - (1.0 - soot) * 0.25, 0.18, 1.0)
    sc_rgh = np.clip(0.58 + (1.0 - soot) * 0.26 + seam2 * 0.18 - blist * 0.14, 0.34, 0.92)
    sc_met = np.clip(0.46 - (1.0 - soot) * 0.22 + blist * 0.18, 0.15, 0.72)

    paths["scorch_alb"] = os.path.join(tex_dir, "isd_scorch_alb.jpg")
    paths["scorch_nrm"] = os.path.join(tex_dir, "isd_scorch_nrm.jpg")
    paths["scorch_orm"] = os.path.join(tex_dir, "isd_scorch_orm.jpg")
    _save_jpg(np.clip(sc_alb * 255.0, 0, 255).astype(np.uint8), paths["scorch_alb"], 88)
    _save_jpg(_height_to_normal(sc_h, strength=4.8), paths["scorch_nrm"], 88)
    _save_jpg(np.clip(np.stack([sc_ao, sc_rgh, sc_met], axis=-1) * 255.0, 0, 255).astype(np.uint8), paths["scorch_orm"], 88)

    # 3. Exposed Charred Internal Steel Girders / Deck Skeleton (512px)
    S3 = 512
    g_n = _fbm(S3, 8, 4, seed=505)
    g_r = _ridged(S3, 12, 4, seed=606)
    yy, xx = np.meshgrid(np.linspace(0, 1, S3), np.linspace(0, 1, S3), indexing="ij")
    rib = (np.sin(xx * math.pi * 16.0) > 0.72).astype(np.float32) * 0.35
    rib += (np.sin(yy * math.pi * 12.0) > 0.78).astype(np.float32) * 0.25
    g_alb = np.stack([
        0.13 + g_n * 0.12 + g_r * 0.08 + rib * 0.05,
        0.14 + g_n * 0.12 + g_r * 0.07 + rib * 0.05,
        0.16 + g_n * 0.13 + g_r * 0.08 + rib * 0.06,
    ], axis=-1)
    g_h = 0.5 + rib * 0.45 + g_r * 0.25 - g_n * 0.12
    g_ao = np.clip(0.78 - rib * 0.25 + g_r * 0.15, 0.25, 1.0)
    g_rgh = np.clip(0.42 + g_n * 0.28 - g_r * 0.16, 0.24, 0.78)
    g_met = np.clip(0.76 - g_n * 0.18 + g_r * 0.12, 0.45, 0.92)

    paths["girder_alb"] = os.path.join(tex_dir, "isd_girder_alb.jpg")
    paths["girder_nrm"] = os.path.join(tex_dir, "isd_girder_nrm.jpg")
    paths["girder_orm"] = os.path.join(tex_dir, "isd_girder_orm.jpg")
    _save_jpg(np.clip(g_alb * 255.0, 0, 255).astype(np.uint8), paths["girder_alb"], 88)
    _save_jpg(_height_to_normal(g_h, strength=4.2), paths["girder_nrm"], 88)
    _save_jpg(np.clip(np.stack([g_ao, g_rgh, g_met], axis=-1) * 255.0, 0, 255).astype(np.uint8), paths["girder_orm"], 88)

    # 4. Molten Incandescent Sheared Steel Slag (512px Albedo + Normal + ORM + Emissive)
    # True 1600C blackbody palette tuned for AgX tonemapping (ZERO salmon-pink shift!):
    # Dark cooled slag crust -> deep ember red -> blazing fiery amber-orange -> bright gold -> narrow white-yellow core
    S4 = 512
    m_f = _fbm(S4, 7, 5, seed=707)
    m_r = _ridged(S4, 12, 5, seed=808)
    m_crk = _ridged(S4, 24, 3, seed=818)
    temp = np.clip(m_r * 0.68 + m_f * 0.34 + m_crk * 0.22 - 0.22, 0.0, 1.0)
    t_ember = np.clip((temp - 0.14) / 0.30, 0.0, 1.0)
    t_orange = np.clip((temp - 0.34) / 0.34, 0.0, 1.0)
    t_gold = np.clip((temp - 0.56) / 0.28, 0.0, 1.0)
    t_white = np.clip((temp - 0.82) / 0.18, 0.0, 1.0)

    em_r = np.clip(t_ember * 0.85 + t_orange * 0.25, 0.0, 1.0)
    em_g = np.clip(t_orange * 0.38 + t_gold * 0.50 + t_white * 0.12, 0.0, 1.0)
    em_b = np.clip(t_gold * 0.04 + t_white * 0.58, 0.0, 1.0)
    mol_emi = np.stack([em_r, em_g, em_b], axis=-1)
    # Dark charred slag crust veins framing the glowing fissures
    crust = np.clip(1.0 - temp * 1.65, 0.0, 1.0)[:, :, None]
    mol_alb = mol_emi * 0.90 + crust * np.array([0.05, 0.03, 0.025], dtype=np.float32)[None, None, :]
    mol_h = 0.5 + (1.0 - m_r) * 0.58 + m_crk * 0.24
    mol_orm = np.stack([
        np.clip(0.50 + m_r * 0.50, 0.25, 1.0),
        np.clip(0.86 - temp * 0.56, 0.20, 0.92),
        np.clip(0.55 - temp * 0.40, 0.08, 0.68),
    ], axis=-1)

    paths["molten_alb"] = os.path.join(tex_dir, "isd_molten_alb.jpg")
    paths["molten_nrm"] = os.path.join(tex_dir, "isd_molten_nrm.jpg")
    paths["molten_orm"] = os.path.join(tex_dir, "isd_molten_orm.jpg")
    paths["molten_emi"] = os.path.join(tex_dir, "isd_molten_emi.jpg")
    _save_jpg(np.clip(mol_alb * 255.0, 0, 255).astype(np.uint8), paths["molten_alb"], 90)
    _save_jpg(_height_to_normal(mol_h, strength=5.4), paths["molten_nrm"], 90)
    _save_jpg(np.clip(mol_orm * 255.0, 0, 255).astype(np.uint8), paths["molten_orm"], 88)
    _save_jpg(np.clip(mol_emi * 255.0, 0, 255).astype(np.uint8), paths["molten_emi"], 94)

    # 5. Shield Gate Cyan-Plasma Fracture Burn (512px, pure electric cyan -> blinding ice-white core)
    c_r = _ridged(S4, 11, 5, seed=909)
    c_f = _fbm(S4, 7, 4, seed=919)
    ct = np.clip(c_r * 0.78 + c_f * 0.34 - 0.18, 0.0, 1.0)
    c_w = np.clip((ct - 0.74) / 0.26, 0.0, 1.0)
    c_hi = np.clip((ct - 0.24) / 0.52, 0.0, 1.0)
    g_em = np.stack([
        np.clip(c_hi * 0.08 + c_w * 0.82, 0.0, 1.0),
        np.clip(c_hi * 0.76 + c_w * 0.24, 0.0, 1.0),
        np.clip(c_hi * 1.00, 0.0, 1.0),
    ], axis=-1)
    g_al = g_em * 0.85 + np.clip(1.0 - ct * 1.4, 0.0, 1.0)[:, :, None] * np.array([0.07, 0.10, 0.14], dtype=np.float32)[None, None, :]
    paths["gate_burn_alb"] = os.path.join(tex_dir, "gate_burn_alb.jpg")
    paths["gate_burn_emi"] = os.path.join(tex_dir, "gate_burn_emi.jpg")
    _save_jpg(np.clip(g_al * 255.0, 0, 255).astype(np.uint8), paths["gate_burn_alb"], 90)
    _save_jpg(np.clip(g_em * 255.0, 0, 255).astype(np.uint8), paths["gate_burn_emi"], 92)

    # 6. Imperial Command Bridge Viewport Windows (512px)
    W = 512
    w_alb = np.full((W, W, 3), [0.05, 0.06, 0.08], dtype=np.float32)
    w_emi = np.zeros((W, W, 3), dtype=np.float32)
    rng_w = np.random.default_rng(1977)
    for row in range(8):
        y0 = int(row * (W / 8)) + 8
        y1 = int((row + 1) * (W / 8)) - 8
        for col in range(16):
            x0 = int(col * (W / 16)) + 5
            x1 = int((col + 1) * (W / 16)) - 5
            lit = rng_w.random()
            if lit < 0.72:
                # Mix of warm-white tactical bridge lights & faint amber alert panels
                if rng_w.random() < 0.35:
                    c = np.array([1.0, 0.72, 0.32], dtype=np.float32) * float(rng_w.uniform(0.65, 1.0))
                else:
                    c = np.array([0.86, 0.94, 1.0], dtype=np.float32) * float(rng_w.uniform(0.55, 1.0))
                w_emi[y0:y1, x0:x1] = c
                w_alb[y0:y1, x0:x1] = c * 0.65
    paths["win_alb"] = os.path.join(tex_dir, "isd_win_alb.jpg")
    paths["win_emi"] = os.path.join(tex_dir, "isd_win_emi.jpg")
    _save_jpg(np.clip(w_alb * 255.0, 0, 255).astype(np.uint8), paths["win_alb"], 90)
    _save_jpg(np.clip(w_emi * 255.0, 0, 255).astype(np.uint8), paths["win_emi"], 92)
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
            normal_str=1.15
        ),
        "scorch": make_pbr_mat(
            "ImperialScorchedHull", tex_paths["scorch_alb"], tex_paths["scorch_nrm"], tex_paths["scorch_orm"],
            normal_str=1.30
        ),
        "girder": make_pbr_mat(
            "TornDarkGirders", tex_paths["girder_alb"], tex_paths["girder_nrm"], tex_paths["girder_orm"],
            normal_str=1.25
        ),
        "molten": make_pbr_mat(
            "MoltenShearCut", tex_paths["molten_alb"], tex_paths["molten_nrm"], tex_paths["molten_orm"],
            tex_paths["molten_emi"], emi_strength=6.8, normal_str=1.50
        ),
        "gate_burn": make_pbr_mat(
            "GateCyanPlasmaBurn", tex_paths["gate_burn_alb"], tex_paths["molten_nrm"], tex_paths["molten_orm"],
            tex_paths["gate_burn_emi"], emi_strength=6.5, normal_str=1.35
        ),
        "windows": make_pbr_mat(
            "BridgeViewportGlow", tex_paths["win_alb"], None, None,
            tex_paths["win_emi"], emi_strength=3.4, rough_fb=0.18, met_fb=0.25
        ),
    }


# ===========================================================================
# 2. High-Detail Architectural BMesh Helpers (Bevels, I-Beams, Box UVs)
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
    _merge_bmesh(bm, tmp, mat_idx)
    tmp.free()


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

    # 3 beveled parts forming a crisp I-beam cross section: web + 2 flanges
    parts = [
        ((web_t, depth - flange_t, length), (0, 0, 0)),
        ((width, flange_t, length), (0, (depth - flange_t) * 0.5, 0)),
        ((width, flange_t, length), (0, -(depth - flange_t) * 0.5, 0)),
    ]
    for sz, off in parts:
        tmp = bmesh.new()
        bmesh.ops.create_cube(tmp, size=1.0)
        bmesh.ops.scale(tmp, vec=sz, verts=tmp.verts)
        bmesh.ops.bevel(tmp, geom=list(tmp.edges), offset=min(sz[0], sz[1]) * 0.18, segments=1, affect="EDGES", clamp_overlap=True)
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
    """Builds a thick beveled armor plate with a violently torn jagged front edge and bend."""
    nx = 7
    ny = 4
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
                py += rng.uniform(-jag_amp, jag_amp * 1.25)
                px += rng.uniform(-jag_amp * 0.35, jag_amp * 0.35)
            elif iy == 0:
                py += rng.uniform(-jag_amp * 0.25, jag_amp * 0.25)
            # Curl / buckle bend along length
            bend_z = math.sin(v * math.pi * 0.5) * (v * v) * math.radians(curl_deg) * length * 0.35
            pz_top = thick * 0.5 + bend_z + rng.uniform(-0.18, 0.18)
            pz_bot = -thick * 0.5 + bend_z + rng.uniform(-0.18, 0.18)
            row_t.append(tmp.verts.new((px, py, pz_top)))
            row_b.append(tmp.verts.new((px, py, pz_bot)))
        grid_top.append(row_t)
        grid_bot.append(row_b)

    for iy in range(ny - 1):
        for ix in range(nx - 1):
            tmp.faces.new([grid_top[iy][ix], grid_top[iy][ix + 1], grid_top[iy + 1][ix + 1], grid_top[iy + 1][ix]])
            tmp.faces.new([grid_bot[iy][ix], grid_bot[iy + 1][ix], grid_bot[iy + 1][ix + 1], grid_bot[iy][ix + 1]])
    # Perimeter edges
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


def add_molten_slag_ribbon(bm, mat_idx, points, rad_xy=1.8, rad_z=1.3, rng=None):
    """Builds an organic displaced jagged molten-steel bead ribbon along a 3D polyline."""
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
        ref = Vector((0, 0, 1)) if abs(tan.z) < 0.9 else Vector((1, 0, 0))
        u_ax = ref.cross(tan).normalized()
        v_ax = tan.cross(u_ax).normalized()
        ring = []
        end_tap = 0.45 if (idx == 0 or idx == len(points) - 1) else 1.0
        for s in range(segs_ring):
            ang = s * math.tau / segs_ring
            jitter = rng.uniform(0.68, 1.38) * end_tap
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


def add_geodesic_shield_dome(bm, hull_idx, girder_idx, center, radius=10.5):
    """Builds a Rogue One Imperial ISD-72x geodesic deflector shield dome with equatorial collar & struts."""
    cx, cy, cz = center
    # Faceted geodesic dome (icosphere subdiv=2 -> crisp authentic hexagonal/triangular geodesic facets!)
    tmp = bmesh.new()
    bmesh.ops.create_icosphere(tmp, subdivisions=2, radius=radius)
    # Inset & slightly extrude geodesic facets for real miniature armor-plate seam relief!
    faces_orig = list(tmp.faces)
    res_in = bmesh.ops.inset_individual(tmp, faces=faces_orig, thickness=radius * 0.045, depth=-radius * 0.025)
    bmesh.ops.transform(tmp, matrix=Matrix.Translation((cx, cy, cz)), verts=tmp.verts)
    _merge_bmesh(bm, tmp, hull_idx)
    tmp.free()

    # Equatorial armored sensor ring (28 segments, beveled, hull-matched Imperial grey!)
    tmp2 = bmesh.new()
    bmesh.ops.create_cone(
        tmp2, cap_ends=True, cap_tris=False, segments=28,
        radius1=radius * 1.06, radius2=radius * 1.03, depth=radius * 0.18
    )
    bmesh.ops.bevel(tmp2, geom=list(tmp2.edges), offset=0.22, segments=1, affect="EDGES", clamp_overlap=True)
    bmesh.ops.transform(tmp2, matrix=Matrix.Translation((cx, cy, cz)), verts=tmp2.verts)
    _merge_bmesh(bm, tmp2, hull_idx)
    tmp2.free()

    # Top sensor spire cap + 6 armored structural rib buttresses
    tmp3 = bmesh.new()
    bmesh.ops.create_cone(
        tmp3, cap_ends=True, cap_tris=False, segments=24,
        radius1=radius * 0.32, radius2=radius * 0.14, depth=radius * 0.34
    )
    bmesh.ops.transform(tmp3, matrix=Matrix.Translation((cx, cy, cz + radius * 0.96)), verts=tmp3.verts)
    _merge_bmesh(bm, tmp3, hull_idx)
    tmp3.free()

    for k in range(6):
        ang = k * math.tau / 6.0
        bx = cx + math.cos(ang) * radius * 0.80
        by = cy + math.sin(ang) * radius * 0.80
        add_beveled_box(
            bm, hull_idx if (k % 2 == 0) else girder_idx, (radius * 0.16, radius * 0.26, radius * 0.84),
            center=(bx, by, cz - radius * 0.72),
            rot_deg=(0, 0, math.degrees(ang) + 90.0), bevel=0.14, segs=1
        )


def _merge_bmesh(dst, src, mat_idx):
    vmap = {}
    for v in src.verts:
        vmap[v.index] = dst.verts.new(v.co)
    for f in src.faces:
        try:
            nf = dst.faces.new([vmap[v.index] for v in f.verts])
            nf.material_index = mat_idx
            nf.smooth = False
        except ValueError:
            pass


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

    # Select and export GLB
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
# 3. Asset 1: Severed ISD Command Bridge Tower (Rogue One Hero Sheared Bridge!)
#    Blender coords: +Z=Dorsal(glTF +Y), -Y=Bow(glTF +Z), +X=Port(glTF +X)
#    Exact 1:1 match to isd.glb Sub_Bridge (width ~92m, domes at X=+-22.5m)
# ===========================================================================

def build_severed_bridge(tex_paths):
    clear_scene()
    mats = create_material_suite(tex_paths)
    mlist = [mats["hull"], mats["scorch"], mats["girder"], mats["molten"], mats["windows"]]
    HULL, SCORCH, GIRDER, MOLTEN, WIN = 0, 1, 2, 3, 4
    rng = random.Random(201601)
    bm = bmesh.new()

    # Main T-shaped Imperial Command Bridge Head (Z = +2 .. +17m, X = -46 .. +46m, Y = -18 .. +18m)
    # Tapered chamfered octagonal command head matching Imperial I-class silhouette
    head_bot = [
        (-45.5, -10.0), (-36.0, -17.5), (36.0, -17.5), (45.5, -10.0),
        (45.5, 11.5), (34.0, 18.0), (-34.0, 18.0), (-45.5, 11.5),
    ]
    head_top = [
        (-42.5, -8.5), (-34.0, -15.5), (34.0, -15.5), (42.5, -8.5),
        (42.5, 10.5), (32.0, 16.5), (-32.0, 16.5), (-42.5, 10.5),
    ]
    add_tapered_prism(bm, HULL, head_bot, head_top, 1.5, 14.5, bevel=0.85)

    # Upper stepped armored crown terrace (Z = +14.5 .. +18.2m)
    crown_b = [(-37.0, -11.5), (37.0, -11.5), (39.0, 10.5), (-39.0, 10.5)]
    crown_t = [(-34.0, -9.5), (34.0, -9.5), (36.0, 9.0), (-36.0, 9.0)]
    add_tapered_prism(bm, HULL, crown_b, crown_t, 14.2, 18.0, bevel=0.55)

    # Forward armored brow overhang & chin glacis framing the panoramic command bridge viewport (-Y face!)
    add_beveled_box(bm, HULL, (46.0, 5.2, 3.0), center=(0.0, -17.8, 12.2), rot_deg=(-8, 0, 0), bevel=0.45)
    add_beveled_box(bm, HULL, (44.0, 4.8, 2.8), center=(0.0, -17.4, 5.0), rot_deg=(10, 0, 0), bevel=0.45)
    # Recessed glowing panoramic command viewport strip (-Y = bow-facing!)
    add_beveled_box(bm, WIN, (41.0, 1.4, 5.2), center=(0.0, -16.8, 8.6), bevel=0.08, segs=1)
    # 13 armored vertical viewport mullions dividing the panoramic bridge glass
    for mi in range(-6, 7):
        mx = mi * 3.25
        add_beveled_box(bm, GIRDER, (0.55, 2.4, 5.6), center=(mx, -17.4, 8.6), bevel=0.08, segs=1)

    # Flank beveled armored wing-cheek sensor pods & secondary bridge slits
    for side in (-1.0, 1.0):
        add_beveled_box(bm, HULL, (16.0, 18.0, 9.0), center=(side * 37.5, -1.5, 8.0), bevel=0.65)
        add_beveled_box(bm, WIN, (12.0, 1.2, 2.2), center=(side * 33.5, -14.8, 8.8), rot_deg=(0, 0, side * 12.0), bevel=0.05, segs=1)
        add_beveled_box(bm, GIRDER, (4.8, 12.0, 5.2), center=(side * 46.2, 1.5, 8.2), bevel=0.35)
        # Forward chin turbolaser / sensor blisters
        add_beveled_box(bm, HULL, (8.2, 7.5, 3.8), center=(side * 22.0, -15.0, 2.6), bevel=0.40)

    # Twin Geodesic ISD-72x Deflector Shield Generator Domes + Pylons (X = +-25.0m, Z = +28.5m)
    for side in (-1.0, 1.0):
        px = side * 25.0
        # Heavy beveled octagonal armored pylon pedestal
        py_b = [
            (px - 7.4, -6.2), (px + 7.4, -6.2), (px + 8.6, 0.0), (px + 7.4, 6.2),
            (px - 7.4, 6.2), (px - 8.6, 0.0)
        ]
        py_t = [
            (px - 5.2, -4.6), (px + 5.2, -4.6), (px + 6.0, 0.0), (px + 5.2, 4.6),
            (px - 5.2, 4.6), (px - 6.0, 0.0)
        ]
        add_tapered_prism(bm, HULL, py_b, py_t, 16.5, 22.6, bevel=0.35)
        for ba in (-1.0, 1.0):
            add_beveled_box(bm, HULL, (2.0, 8.6, 5.6), center=(px + ba * 6.4, 0.0, 19.6), bevel=0.20)
        add_geodesic_shield_dome(bm, HULL, GIRDER, (px, 0.0, 29.2), radius=9.4)

    # Iconic Tall Imperial I-Class Tractor-Beam Targeting Array Tower (rises cleanly ABOVE the twin domes!)
    mast_b = [(-4.8, -4.2), (4.8, -4.2), (5.6, 5.0), (-5.6, 5.0)]
    mast_t = [(-2.0, -2.0), (2.0, -2.0), (2.4, 2.4), (-2.4, 2.4)]
    add_tapered_prism(bm, HULL, mast_b, mast_t, 17.2, 38.5, bevel=0.26)
    # Wide horizontal X-bar sensor array high above the domes (clear silhouette!)
    add_beveled_box(bm, HULL, (22.0, 2.0, 1.8), center=(0.0, 0.5, 36.2), bevel=0.20)
    add_beveled_box(bm, HULL, (13.5, 1.6, 1.4), center=(0.0, 0.5, 31.8), bevel=0.16)
    add_beveled_box(bm, GIRDER, (8.5, 3.0, 2.2), center=(0.0, 0.2, 39.6), bevel=0.20)
    for sx in (-10.2, -5.8, 5.8, 10.2):
        add_beveled_box(bm, HULL, (0.95, 2.8, 3.6), center=(sx, 0.5, 36.2), bevel=0.10)

    # Dense dorsal & aft Imperial machinery greebles (armor hatches, cooling vents, conduits)
    for gx in (-28, -16, -8, 8, 16, 28):
        add_beveled_box(bm, HULL, (5.2, 6.4, 2.2), center=(gx, 10.5, 17.5), bevel=0.25)
        add_beveled_box(bm, GIRDER, (3.8, 3.2, 4.2), center=(gx * 0.9, 16.5, 9.5), bevel=0.20)
    for gi in range(18):
        gx = rng.uniform(-34.0, 34.0)
        gy = rng.uniform(-11.0, 14.0)
        if abs(abs(gx) - 22.5) < 9.5 or abs(gx) < 7.0:
            continue
        add_beveled_box(
            bm, HULL if gi % 3 else GIRDER,
            (rng.uniform(2.8, 6.2), rng.uniform(3.0, 6.8), rng.uniform(1.4, 3.4)),
            center=(gx, gy, 18.4), bevel=0.18, segs=1
        )
    # Aft armored dorsal reactor cooling bank
    for ri in range(-4, 5):
        add_beveled_box(bm, GIRDER, (3.4, 4.4, 8.8), center=(ri * 5.2, 17.8, 7.6), bevel=0.18, segs=1)

    # =========================================================================
    # HERO SEVERED BRIDGE NECK (Z = +2.0 down to -16.5m, sloped diagonal shear!)
    # =========================================================================
    # Upper scorched intact neck collar transitioning down into the shear wound
    neck_top = [(-17.5, -12.5), (17.5, -12.5), (19.5, 14.5), (-19.5, 14.5)]
    neck_mid = [(-16.0, -11.5), (16.0, -11.5), (18.2, 13.8), (-18.2, 13.8)]
    add_tapered_prism(bm, SCORCH, neck_mid, neck_top, -6.5, 2.4, bevel=0.45)

    # Diagonal shear plane height z_cut(x, y): higher on port (+X), deeper on starboard (-X)
    def shear_z(x, y):
        return -10.5 + x * 0.16 + y * 0.08 + math.sin(x * 0.25 + y * 0.22) * 1.4

    # Exposed recessed dark interior cavity core + 2 ruptured interior deck slabs
    add_beveled_box(bm, GIRDER, (26.0, 20.0, 6.0), center=(0.0, 0.8, -7.8), bevel=0.25, segs=1)
    for d_idx, dz in enumerate([-5.2, -8.8]):
        add_jagged_plate(
            bm, GIRDER, 28.0 - d_idx * 4.0, 21.0 - d_idx * 3.0, 1.1,
            center=(0.0, 0.8, dz), rot_deg=(4.0, -8.0, rng.uniform(-6, 6)),
            rng=rng, jag_amp=2.4, curl_deg=0.0
        )

    # 16 jagged, bent, peeled-outward beveled hull armor plates ringing the severed neck!
    n_peel = 16
    shear_ring_pts = []
    for i in range(n_peel):
        ang = i * math.tau / n_peel
        rx = 16.5 * math.cos(ang)
        ry = 12.8 * math.sin(ang) + 1.0
        zc = shear_z(rx, ry)
        shear_ring_pts.append((rx, ry, zc))
        flare = rng.uniform(16.0, 44.0)
        # Normal points radially outward; plate hangs down from collar and curls outward
        yaw_d = math.degrees(ang) + 90.0
        add_jagged_plate(
            bm, SCORCH if i % 3 else HULL,
            width=rng.uniform(7.5, 11.5), length=rng.uniform(7.0, 12.5), thick=1.35,
            center=(rx * 1.06, ry * 1.06, zc + 1.8),
            rot_deg=(90.0 - flare, rng.uniform(-12, 12), yaw_d),
            rng=rng, jag_amp=2.2, curl_deg=rng.uniform(14.0, 36.0)
        )

    # 18 exposed snapped & twisted heavy steel I-beam structural columns dangling below the shear cut!
    for ci in range(18):
        ang = ci * math.tau / 18.0 + rng.uniform(-0.1, 0.1)
        rad = rng.uniform(0.35, 0.92)
        bx = 14.5 * rad * math.cos(ang)
        by = 11.2 * rad * math.sin(ang) + 1.0
        z_top = -3.5
        z_bot = shear_z(bx, by) - rng.uniform(2.5, 7.8)
        # Bent violently in +X direction (direction of ISD1's slicing prow!)
        bend_x = rng.uniform(2.5, 8.2)
        bend_y = rng.uniform(-3.0, 3.0)
        add_ibeam(bm, GIRDER, (bx, by, z_top), (bx + bend_x, by + bend_y, z_bot), width=1.4, depth=2.1)
        # Glowing molten white-orange tip on every second sheared I-beam!
        if ci % 2 == 0:
            add_molten_slag_ribbon(
                bm, MOLTEN,
                [(bx + bend_x * 0.72, by + bend_y * 0.72, z_bot + 1.8),
                 (bx + bend_x * 0.92, by + bend_y * 0.92, z_bot + 0.6),
                 (bx + bend_x, by + bend_y, z_bot)],
                rad_xy=1.25, rad_z=1.15, rng=rng
            )

    # Diagonal cross-bracing snapped girders inside the open severed neck
    for ki in range(8):
        ax0 = rng.uniform(-11.0, 11.0)
        ay0 = rng.uniform(-8.0, 9.0)
        add_ibeam(
            bm, GIRDER,
            (ax0, ay0, -4.5),
            (ax0 + rng.uniform(-7.0, 9.0), ay0 + rng.uniform(-6.0, 6.0), shear_z(ax0, ay0) - 2.0),
            width=1.1, depth=1.6
        )

    # Continuous blazing white-orange molten shear cut rim encircling the ENTIRE torn neck base!
    closed_ring = shear_ring_pts + [shear_ring_pts[0]]
    sub_ring = []
    for i in range(len(closed_ring) - 1):
        p0 = Vector(closed_ring[i])
        p1 = Vector(closed_ring[i + 1])
        sub_ring.append(p0)
        mid = p0.lerp(p1, 0.5) + Vector((rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0), rng.uniform(-1.2, 1.0)))
        sub_ring.append(mid)
    sub_ring.append(Vector(closed_ring[0]))
    add_molten_slag_ribbon(bm, MOLTEN, sub_ring, rad_xy=2.2, rad_z=1.75, rng=rng)

    # Interior glowing furnace core slag ribbons crisscrossing the open severed wound
    for fi in range(5):
        fy = -8.0 + fi * 4.2
        pts = [
            (-12.5, fy, shear_z(-12.5, fy) + 1.2),
            (-4.0, fy + rng.uniform(-1.5, 1.5), shear_z(-4.0, fy) + 1.8),
            (4.5, fy + rng.uniform(-1.5, 1.5), shear_z(4.5, fy) + 1.5),
            (12.5, fy, shear_z(12.5, fy) + 1.1),
        ]
        add_molten_slag_ribbon(bm, MOLTEN, pts, rad_xy=1.6, rad_z=1.35, rng=rng)

    glb_p = os.path.join(ENV_OUT, "scarif_isd_severed_bridge_aaa.glb")
    return finalize_and_export(bm, mlist, "ISD_Severed_Bridge_AAA", glb_p, uv_scale=0.032)


# ===========================================================================
# 4. Asset 2: Colossal Molten Hull Gash & Crumpled Armor Ribs
#    Built along Blender Y (glTF Z): length ~124m, width ~52m, height ~32m
# ===========================================================================

def build_hull_gash(tex_paths):
    clear_scene()
    mats = create_material_suite(tex_paths)
    mlist = [mats["hull"], mats["scorch"], mats["girder"], mats["molten"]]
    HULL, SCORCH, GIRDER, MOLTEN = 0, 1, 2, 3
    rng = random.Random(201602)
    bm = bmesh.new()

    length = 122.0
    n_seg = 14

    # Scorched recessed armor base cradle & inner ruptured 3-deck hull cavity
    for di, dz in enumerate([-7.5, -2.2, 3.2]):
        w_deck = 14.0 + di * 6.5
        add_jagged_plate(
            bm, GIRDER if di < 2 else SCORCH,
            width=w_deck, length=length * (0.94 - di * 0.06), thick=1.6,
            center=(0.0, 0.0, dz), rot_deg=(0.0, 0.0, 0.0),
            rng=rng, jag_amp=2.6, curl_deg=0.0
        )

    # Massive curled, ripped, beveled Imperial hull armor flaps peeling up BOTH sides (+X and -X)!
    lip_pts_l = []
    lip_pts_r = []
    spine_pts = []
    for i in range(n_seg):
        u = i / float(n_seg - 1) - 0.5  # -0.5 .. +0.5
        py = u * length
        taper = math.sin((u + 0.5) * math.pi) ** 0.55  # widest in middle, pinches at tips
        half_w = 5.5 + 14.5 * taper
        lip_z = 3.5 + 10.5 * taper + rng.uniform(-1.6, 1.8)
        spine_pts.append((rng.uniform(-1.8, 1.8), py, -3.8 + taper * 3.2 + rng.uniform(-1.0, 1.2)))
        lip_pts_l.append((-half_w, py, lip_z))
        lip_pts_r.append((half_w, py, lip_z))

        for side in (-1.0, 1.0):
            # Inner violently upturned jagged scorched slab
            roll_a = side * rng.uniform(32.0, 62.0)
            pitch_a = rng.uniform(-14.0, 14.0)
            yaw_a = side * rng.uniform(-16.0, 16.0)
            add_jagged_plate(
                bm, SCORCH if (i % 2 == 0) else HULL,
                width=rng.uniform(11.0, 18.0) * (0.55 + 0.55 * taper),
                length=rng.uniform(10.5, 16.0),
                thick=rng.uniform(1.6, 2.4),
                center=(side * (half_w + 3.5 * taper), py, lip_z * 0.72),
                rot_deg=(pitch_a, roll_a, yaw_a),
                rng=rng, jag_amp=2.8, curl_deg=rng.uniform(18.0, 42.0)
            )
            # Outer stepped Aztek armor collar plate blending into surrounding ISD hull
            add_beveled_box(
                bm, HULL if (i % 3) else SCORCH,
                (rng.uniform(8.5, 14.0) * (0.5 + 0.5 * taper), rng.uniform(10.0, 15.0), rng.uniform(2.2, 3.8)),
                center=(side * (half_w + 9.5 * taper), py, rng.uniform(-1.5, 2.8)),
                rot_deg=(rng.uniform(-8, 8), side * rng.uniform(12, 28), rng.uniform(-8, 8)),
                bevel=0.42, segs=1
            )

    # 20 exposed arched & snapped heavy steel I-beam structural hull ribs spanning the trench!
    for ri in range(20):
        u = (ri + 0.5) / 20.0 - 0.5
        py = u * length * 0.92
        taper = math.sin((u + 0.5) * math.pi) ** 0.55
        hw = 5.5 + 14.0 * taper
        for side in (-1.0, 1.0):
            # Each rib rises from the deep trench floor and snaps jaggedly upward/outward
            p0 = (side * hw * 0.15, py, -5.8)
            p_mid = (side * hw * 0.78, py + rng.uniform(-2.0, 2.0), 2.8 + 4.5 * taper)
            p_tip = (side * (hw * 0.52 + rng.uniform(-3.0, 5.0)), py + rng.uniform(-3.5, 3.5), 9.5 + 6.5 * taper)
            add_ibeam(bm, GIRDER, p0, p_mid, width=1.5, depth=2.3)
            add_ibeam(bm, GIRDER, p_mid, p_tip, width=1.25, depth=1.9)
            if ri % 3 == 0:
                add_molten_slag_ribbon(
                    bm, MOLTEN,
                    [Vector(p_mid).lerp(Vector(p_tip), 0.65), Vector(p_tip)],
                    rad_xy=1.3, rad_z=1.2, rng=rng
                )

    # Buckled longitudinal keel girders & tangled broken deck trusses along the open wound
    for gx in (-5.5, 0.0, 5.5):
        pts_k = []
        for k in range(7):
            ku = k / 6.0 - 0.5
            pts_k.append((gx + rng.uniform(-1.6, 1.6), ku * length * 0.86, -3.0 + rng.uniform(-1.8, 3.6)))
        for k in range(len(pts_k) - 1):
            add_ibeam(bm, GIRDER, pts_k[k], pts_k[k + 1], width=1.4, depth=2.2)

    # BLAZING MOLTEN SHEAR SPINE + TIGHT SHARP TORN MOLTEN ARMOR LIPS
    add_molten_slag_ribbon(bm, MOLTEN, spine_pts, rad_xy=3.8, rad_z=2.4, rng=rng)
    add_molten_slag_ribbon(bm, MOLTEN, lip_pts_l, rad_xy=1.65, rad_z=1.35, rng=rng)
    add_molten_slag_ribbon(bm, MOLTEN, lip_pts_r, rad_xy=1.65, rad_z=1.35, rng=rng)

    # Transverse molten slag bridges glowing across the torn deck ribs
    for bi in range(9):
        u = (bi + 0.5) / 9.0 - 0.5
        py = u * length * 0.80
        taper = math.sin((u + 0.5) * math.pi) ** 0.55
        hw = 4.5 + 11.0 * taper
        add_molten_slag_ribbon(
            bm, MOLTEN,
            [(-hw, py, 2.8 + 4.8 * taper),
             (rng.uniform(-2.0, 2.0), py + rng.uniform(-2.5, 2.5), -1.2 + 1.8 * taper),
             (hw, py, 2.8 + 4.8 * taper)],
            rad_xy=1.25, rad_z=1.0, rng=rng
        )

    glb_p = os.path.join(ENV_OUT, "scarif_isd_hull_gash_aaa.glb")
    return finalize_and_export(bm, mlist, "ISD_Molten_Hull_Gash_AAA", glb_p, uv_scale=0.030)


# ===========================================================================
# 5. Asset 3: Shattered ISD Wedge Hull Armor Slab (High-Detail Debris!)
# ===========================================================================

def build_hull_slab(tex_paths):
    clear_scene()
    mats = create_material_suite(tex_paths)
    mlist = [mats["hull"], mats["scorch"], mats["girder"], mats["molten"]]
    HULL, SCORCH, GIRDER, MOLTEN = 0, 1, 2, 3
    rng = random.Random(201603)
    bm = bmesh.new()

    # Tapered triangular beveled Star Destroyer armor slab (46m x 34m x 9m)
    bot = [(-22.0, -16.0), (24.0, -12.0), (14.0, 18.0), (-16.0, 14.0), (-24.0, 2.0)]
    top = [(-20.0, -14.5), (22.0, -10.5), (12.5, 16.5), (-14.5, 12.5), (-22.0, 1.5)]
    add_tapered_prism(bm, HULL, bot, top, 0.0, 4.2, bevel=0.55)

    # Stepped upper Aztek armor tier & dorsal trench greebles
    t_bot = [(-14.0, -9.0), (13.0, -7.0), (7.5, 10.5), (-10.5, 8.5)]
    t_top = [(-12.5, -7.8), (11.5, -6.0), (6.5, 9.2), (-9.2, 7.2)]
    add_tapered_prism(bm, HULL, t_bot, t_top, 4.0, 6.8, bevel=0.40)
    for gi in range(10):
        add_beveled_box(
            bm, HULL if gi % 3 else GIRDER,
            (rng.uniform(2.6, 5.8), rng.uniform(2.6, 5.2), rng.uniform(1.2, 2.6)),
            center=(rng.uniform(-11, 10), rng.uniform(-7, 8), 7.2),
            rot_deg=(0, 0, rng.uniform(-15, 15)), bevel=0.18, segs=1
        )

    # Exposed lower-deck I-beam ribcage & snapped bulkhead trusses underneath
    for ri in range(-3, 4):
        rx = ri * 5.6
        add_ibeam(bm, GIRDER, (rx, -13.0, -2.8), (rx + rng.uniform(-1.5, 1.5), 14.0 + rng.uniform(1.0, 5.5), -3.2), width=1.3, depth=2.1)
    for ci in range(-2, 3):
        cy = ci * 6.2
        add_ibeam(bm, GIRDER, (-21.0, cy, -1.6), (20.0 + rng.uniform(1.0, 5.0), cy + rng.uniform(-1.5, 1.5), -2.2), width=1.1, depth=1.8)

    # Curled torn scorched armor edge flaps & blazing molten fracture seam along the +Y / +X break!
    for fi in range(5):
        fx = -14.0 + fi * 7.2
        add_jagged_plate(
            bm, SCORCH, 8.5, 9.0, 1.4,
            center=(fx, 15.5, 1.5), rot_deg=(rng.uniform(16, 40), rng.uniform(-12, 12), rng.uniform(-12, 12)),
            rng=rng, jag_amp=2.2, curl_deg=24.0
        )
    melt_pts = [
        (-16.5, 13.5, 1.5), (-8.5, 15.2, 1.8), (0.5, 16.5, 1.4),
        (9.5, 17.2, 1.9), (15.5, 11.5, 1.2), (21.5, -2.0, 1.3), (22.5, -11.5, 1.0)
    ]
    add_molten_slag_ribbon(bm, MOLTEN, melt_pts, rad_xy=1.15, rad_z=0.95, rng=rng)

    glb_p = os.path.join(ENV_OUT, "scarif_isd_hull_slab_aaa.glb")
    return finalize_and_export(bm, mlist, "ISD_Hull_Slab_Debris_AAA", glb_p, uv_scale=0.040)


# ===========================================================================
# 6. Asset 4: Ruptured Superstructure Girder & Turbolaser Casemate Wreck
# ===========================================================================

def build_girder_wreck(tex_paths):
    clear_scene()
    mats = create_material_suite(tex_paths)
    mlist = [mats["hull"], mats["scorch"], mats["girder"], mats["molten"]]
    HULL, SCORCH, GIRDER, MOLTEN = 0, 1, 2, 3
    rng = random.Random(201604)
    bm = bmesh.new()

    # Shattered 2-deck structural deck framework
    add_jagged_plate(bm, SCORCH, 32.0, 28.0, 2.0, (0, 0, -4.0), (5, -8, 12), rng, jag_amp=2.8, curl_deg=12.0)
    add_jagged_plate(bm, HULL, 28.0, 24.0, 2.2, (1.5, -1.0, 4.0), (-4, 6, -8), rng, jag_amp=2.5, curl_deg=16.0)

    # Buckled structural frame columns & cross trusses
    corners = [(-11, -10), (11, -10), (12, 10), (-11, 9), (0, -11), (0, 10)]
    for cx, cy in corners:
        add_ibeam(
            bm, GIRDER,
            (cx, cy, -9.0 + rng.uniform(-3, 2)),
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

    # Ruptured beveled octagonal Imperial heavy turbolaser turret barbette + twin bent barrels
    tb_b = [(math.cos(i * math.tau / 8) * 7.8, math.sin(i * math.tau / 8) * 7.8) for i in range(8)]
    tb_t = [(math.cos(i * math.tau / 8) * 6.4, math.sin(i * math.tau / 8) * 6.4) for i in range(8)]
    add_tapered_prism(bm, HULL, tb_b, tb_t, 5.2, 11.4, bevel=0.35)
    add_beveled_box(bm, SCORCH, (9.5, 11.5, 4.8), center=(0.5, 0.5, 13.0), rot_deg=(8, -14, 22), bevel=0.45)
    for bx in (-2.2, 2.2):
        add_ibeam(bm, GIRDER, (bx, -3.5, 13.4), (bx * 1.3 + 1.5, -18.5, 15.8 + bx * 0.4), width=1.1, depth=1.1)
        add_beveled_box(bm, HULL, (2.0, 4.2, 2.0), center=(bx * 1.15 + 0.5, -9.2, 14.3), rot_deg=(-8, 0, -6), bevel=0.18, segs=1)

    # Tight jagged molten fracture seams hugging the torn deck edges (zero loose blobs!)
    add_molten_slag_ribbon(
        bm, MOLTEN,
        [(-12.5, -9.5, -3.2), (-5.0, -11.2, -2.4), (4.5, -10.4, -3.0), (12.0, -8.0, -2.8)],
        rad_xy=1.15, rad_z=0.90, rng=rng
    )
    add_molten_slag_ribbon(
        bm, MOLTEN,
        [(-11.5, 8.8, 4.2), (-2.5, 10.6, 3.8), (7.5, 9.2, 4.4)],
        rad_xy=1.05, rad_z=0.85, rng=rng
    )

    glb_p = os.path.join(ENV_OUT, "scarif_isd_girder_wreck_aaa.glb")
    return finalize_and_export(bm, mlist, "ISD_Girder_Wreck_Debris_AAA", glb_p, uv_scale=0.042)


# ===========================================================================
# 7. Asset 5: Shattered Scarif Shield Gate Ring-Truss Arc Segment
#    Authentic ~44-degree curved orbital ring section with cross-trusses,
#    docking antennas, torn ends & cyan-plasma/molten fracture burns!
# ===========================================================================

def build_gate_arc(tex_paths):
    clear_scene()
    mats = create_material_suite(tex_paths)
    mlist = [mats["hull"], mats["scorch"], mats["girder"], mats["gate_burn"], mats["molten"]]
    HULL, SCORCH, GIRDER, GATE_BURN, MOLTEN = 0, 1, 2, 3, 4
    rng = random.Random(201605)
    bm = bmesh.new()

    r_in = 148.0
    r_out = 218.0
    r_mid = 0.5 * (r_in + r_out)
    arc_half = math.radians(22.0)  # 44-degree total arc segment
    n_arc = 14

    def arc_pt(radius, theta, z=0.0):
        # Center the arc around origin (subtract r_mid along Y)
        return Vector((math.sin(theta) * radius, math.cos(theta) * radius - r_mid, z))

    # Build curved beveled inner shield-emitter collar rail & outer armored ring rim
    for rail_r, rail_w, rail_h, mat_i in [
        (r_in, 11.5, 16.0, HULL),
        (r_in + 8.0, 6.0, 21.0, GIRDER),
        (r_out, 15.0, 13.5, HULL),
        (r_out - 9.0, 7.0, 17.5, SCORCH),
    ]:
        for i in range(n_arc):
            t0 = -arc_half + (2.0 * arc_half) * (i / float(n_arc))
            t1 = -arc_half + (2.0 * arc_half) * ((i + 1) / float(n_arc))
            tm = 0.5 * (t0 + t1)
            p0 = arc_pt(rail_r, t0, 0.0)
            p1 = arc_pt(rail_r, t1, 0.0)
            seg_len = (p1 - p0).length * 1.04
            mid = 0.5 * (p0 + p1)
            # Slightly buckle the very ends of the broken ring!
            end_bend = 0.0
            if i == 0 or i == n_arc - 1:
                end_bend = rng.uniform(-7.0, 7.0)
            add_beveled_box(
                bm, mat_i,
                (seg_len, rail_w, rail_h),
                center=(mid.x, mid.y, mid.z + end_bend * 0.25),
                rot_deg=(end_bend, rng.uniform(-2, 2), -math.degrees(tm)),
                bevel=0.65, segs=1
            )

    # Iconic Scarif Shield Gate radial & diagonal open-lattice structural cross-trusses!
    n_truss = 10
    for i in range(n_truss + 1):
        t_cur = -arc_half * 0.96 + (1.92 * arc_half) * (i / float(n_truss))
        p_in_u = arc_pt(r_in + 4.0, t_cur, 5.5)
        p_in_d = arc_pt(r_in + 4.0, t_cur, -5.5)
        p_out_u = arc_pt(r_out - 4.0, t_cur, 4.5)
        p_out_d = arc_pt(r_out - 4.0, t_cur, -4.5)
        # Upper & lower radial girders
        add_ibeam(bm, GIRDER, p_in_u, p_out_u, width=2.4, depth=3.2)
        add_ibeam(bm, GIRDER, p_in_d, p_out_d, width=2.4, depth=3.2)
        # Diagonal Warren-truss cross-bracing between adjacent bays
        if i < n_truss:
            t_nxt = -arc_half * 0.96 + (1.92 * arc_half) * ((i + 1) / float(n_truss))
            p_nx_out_u = arc_pt(r_out - 4.0, t_nxt, 4.5)
            p_nx_in_d = arc_pt(r_in + 4.0, t_nxt, -5.5)
            add_ibeam(bm, HULL, p_in_u, p_nx_out_u, width=2.2, depth=2.8)
            add_ibeam(bm, GIRDER, p_out_d, p_nx_in_d, width=2.0, depth=2.6)
            # Mid-span armored equipment deck bridge on alternating bays
            if i % 2 == 0:
                tm = 0.5 * (t_cur + t_nxt)
                pm = arc_pt(r_mid, tm, 2.0)
                add_beveled_box(bm, HULL, (18.0, 26.0, 8.5), center=pm, rot_deg=(0, 0, -math.degrees(tm)), bevel=0.55)
                add_beveled_box(bm, GIRDER, (12.0, 16.0, 4.0), center=arc_pt(r_mid, tm, 7.6), rot_deg=(0, 0, -math.degrees(tm)), bevel=0.30)

    # Outer perimeter Shield Gate docking spire antennas (iconic projecting radial needles!)
    for s_ang in (-0.55 * arc_half, 0.0, 0.55 * arc_half):
        p_base = arc_pt(r_out + 4.0, s_ang, 1.5)
        p_tip = arc_pt(r_out + 48.0, s_ang, 3.0 + rng.uniform(-4.0, 4.0))
        add_ibeam(bm, HULL, p_base, p_tip, width=2.6, depth=2.6)
        add_beveled_box(bm, HULL, (9.0, 16.0, 7.5), center=arc_pt(r_out + 8.0, s_ang, 1.5), rot_deg=(0, 0, -math.degrees(s_ang)), bevel=0.40)

    # Jagged sheared ring break ends with blazing cyan-plasma + orange thermal burns!
    for side in (-1.0, 1.0):
        t_end = side * arc_half
        burn_pts = []
        for k in range(6):
            rr = r_in + (r_out - r_in) * (k / 5.0)
            pe = arc_pt(rr, t_end, rng.uniform(-5.5, 5.5))
            burn_pts.append(pe)
            # Snapped jutting truss stubs sticking past the break plane
            p_stub = arc_pt(rr + rng.uniform(-4, 4), t_end + side * math.radians(rng.uniform(2.5, 6.2)), pe.z + rng.uniform(-4, 4))
            add_ibeam(bm, GIRDER, pe, p_stub, width=2.0, depth=2.6)
            if k % 2 == 0:
                add_jagged_plate(
                    bm, SCORCH, 12.0, 14.0, 1.8, center=pe,
                    rot_deg=(rng.uniform(-25, 25), rng.uniform(-25, 25), -math.degrees(t_end)),
                    rng=rng, jag_amp=2.6, curl_deg=26.0
                )
        add_molten_slag_ribbon(bm, GATE_BURN, burn_pts, rad_xy=3.4, rad_z=2.8, rng=rng)
        add_molten_slag_ribbon(bm, MOLTEN, [p + Vector((0, 0, 2.2)) for p in burn_pts[::2]], rad_xy=2.0, rad_z=1.6, rng=rng)

    glb_p = os.path.join(ENV_OUT, "scarif_isd_gate_arc_aaa.glb")
    return finalize_and_export(bm, mlist, "Scarif_Gate_Ring_Arc_AAA", glb_p, uv_scale=0.024)


# ===========================================================================
# 8. Fresh Re-Import & 6-Panel EEVEE AgX Close-Up Studio Contact Sheet
# ===========================================================================

def render_studio_contact_sheet():
    panels = [
        ("scarif_isd_severed_bridge_aaa.glb", "1. SEVERED BRIDGE (Front-3/4 View)", (1.15, -1.35, 0.42), (0.0, 0.0, 0.08), 38.0),
        ("scarif_isd_severed_bridge_aaa.glb", "2. SEVERED BRIDGE (Molten Shear Underside)", (0.95, -1.10, -0.78), (0.0, 0.0, -0.14), 40.0),
        ("scarif_isd_hull_gash_aaa.glb", "3. MOLTEN HULL GASH (Dorsal Trench & Ribs)", (1.15, -1.10, 0.85), (0.0, 0.0, 0.0), 40.0),
        ("scarif_isd_hull_slab_aaa.glb", "4. SHATTERED ISD HULL SLAB (Bevels & Ribcage)", (1.20, -1.15, 0.65), (0.0, 0.0, 0.0), 38.0),
        ("scarif_isd_girder_wreck_aaa.glb", "5. SUPERSTRUCTURE GIRDER & TURRET WRECK", (1.25, -1.15, 0.55), (0.0, 0.0, 0.06), 38.0),
        ("scarif_isd_gate_arc_aaa.glb", "6. SHATTERED SHIELD GATE RING-TRUSS ARC", (1.05, -1.18, 0.92), (0.0, 0.0, 0.0), 42.0),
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
        sc.view_settings.exposure = 0.20

        world = bpy.data.worlds.new("Studio")
        sc.world = world
        nt = world.node_tree
        bg = nt.nodes.get("Background")
        if bg:
            bg.inputs[0].default_value = (0.018, 0.028, 0.052, 1.0)
            bg.inputs[1].default_value = 0.75

        key = bpy.data.lights.new("Key", "SUN")
        key.energy = 4.2
        key.color = (1.0, 0.96, 0.88)
        ko = bpy.data.objects.new("Key", key)
        bpy.context.collection.objects.link(ko)
        ko.rotation_euler = Euler((math.radians(44), math.radians(-20), math.radians(38)), "XYZ")

        rim = bpy.data.lights.new("Rim", "SUN")
        rim.energy = 1.8
        rim.color = (0.48, 0.78, 1.0)
        ro = bpy.data.objects.new("Rim", rim)
        bpy.context.collection.objects.link(ro)
        ro.rotation_euler = Euler((math.radians(-30), math.radians(15), math.radians(-145)), "XYZ")

        fill = bpy.data.lights.new("Fill", "SUN")
        fill.energy = 1.1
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
        cam.location = ctr + Vector(cdir).normalized() * (ext * 1.18)
        cam.rotation_euler = (target - cam.location).normalized().to_track_quat("-Z", "Y").to_euler()

        fp = os.path.join(SCRATCH_DIR, f"studio_panel_{idx}.png")
        sc.render.filepath = fp
        bpy.ops.render.render(write_still=True)

        im = Image.open(fp).convert("RGB")
        dr = ImageDraw.Draw(im)
        dr.rectangle([(0, 0), (pw, 30)], fill=(10, 14, 24))
        dr.text((12, 8), title, fill=(245, 220, 150))
        rendered.append(im)

    sheet = Image.new("RGB", (pw * 3, ph * 2))
    for i, im in enumerate(rendered):
        sheet.paste(im, ((i % 3) * pw, (i // 3) * ph))
    out_sheet = os.path.join(SCRATCH_DIR, "scarif_isd_assets_studio_sheet.png")
    sheet.save(out_sheet)
    print("SAVED_STUDIO_SHEET:", out_sheet)


def main():
    tmp_tex = tempfile.mkdtemp(prefix="scarif_isd_tex_")
    try:
        print("=== Generating Procedural 2K/1K PBR Textures ===")
        tex_paths = generate_pbr_textures(tmp_tex)
        print("=== Sculpting & Exporting 5 AAA Scarif ISD Destruction GLBs ===")
        build_severed_bridge(tex_paths)
        build_hull_gash(tex_paths)
        build_hull_slab(tex_paths)
        build_girder_wreck(tex_paths)
        build_gate_arc(tex_paths)
        print("=== Rendering 6-Panel Studio Close-Up Verification Sheet ===")
        render_studio_contact_sheet()
        print("SCARIF_ISD_ASSETS_AAA_DONE")
    finally:
        shutil.rmtree(tmp_tex, ignore_errors=True)


if __name__ == "__main__":
    main()
