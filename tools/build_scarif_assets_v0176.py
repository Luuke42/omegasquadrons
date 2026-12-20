#!/usr/bin/env python3
"""
Build film-reference AAA Scarif & AT-ACT GLB assets for Omega Squadrons v0.17.6.

Generates 7 PBR GLB assets:
  1. assets/fotg/atact.glb                 (14-bone GPU-skinned AT-ACT with Rogue One orange cargo bays)
  2. assets/env/scarif_citadel_podium.glb  (8-pronged Imperial Citadel fortress base & floodlit docks)
  3. assets/env/scarif_landing_pad.glb     (Dark-slate SW-0608 landing pad with white markings, mast, crates)
  4. assets/env/scarif_transit_bunker.glb  (Low sloped armored beach bunker connecting pad to causeway)
  5. assets/env/scarif_shore_turret.glb    (Compact armored coastal bunker turret with twin heavy barrels)
  6. assets/env/scarif_coastal_spire.glb   (Asymmetrical tapered Scarif comms/archive spire)
  7. assets/env/scarif_causeway_seg.glb    (Modular 60m elevated lagoon transit causeway / monorail track)

Usage:
  blender --background --python tools/build_scarif_assets_v0176.py -- [--out-root <repo>] [--preview-dir <dir>]

Strictly 7-bit ASCII. Requires Blender 5.x (with numpy & PIL).
"""

import io
import json
import math
import os
import struct
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Matrix, Vector
from PIL import Image, ImageDraw, ImageFilter


def parse_args():
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    preview_dir = ""
    i = 0
    while i < len(argv):
        if argv[i] == "--out-root" and i + 1 < len(argv):
            repo_root = os.path.abspath(argv[i + 1])
            i += 2
        elif argv[i] == "--preview-dir" and i + 1 < len(argv):
            preview_dir = os.path.abspath(argv[i + 1])
            i += 2
        else:
            i += 1
    return repo_root, preview_dir


# ---------------------------------------------------------------------------
# Procedural Tileable Noise & PBR Texture Generators (NumPy + PIL)
# ---------------------------------------------------------------------------

def _hash2(ix, iy, seed=0):
    n = (ix.astype(np.int64) * 374761393 + iy.astype(np.int64) * 668265263 + int(seed) * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n = n ^ (n >> 16)
    return (n.astype(np.float32)) / 4294967295.0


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


def _fbm_tileable(size, base_period=4, octaves=4, seed=11):
    out = np.zeros((size, size), dtype=np.float32)
    amp = 0.5
    tot = 0.0
    p = base_period
    for o in range(octaves):
        out += amp * _tileable_noise(size, p, seed + o * 17)
        tot += amp
        amp *= 0.5
        p = min(size // 2, p * 2)
    return np.clip(out / max(1e-6, tot), 0.0, 1.0)


def _height_to_normal(height_map, strength=2.6):
    # height_map in [0, 1], periodic wrap
    gx = np.roll(height_map, -1, axis=1) - np.roll(height_map, 1, axis=1)
    gy = np.roll(height_map, -1, axis=0) - np.roll(height_map, 1, axis=0)
    nx = -gx * strength
    ny = gy * strength
    nz = np.ones_like(height_map)
    ln = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    rgb = np.stack([nx / ln * 0.5 + 0.5, ny / ln * 0.5 + 0.5, nz / ln * 0.5 + 0.5], axis=-1)
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def _save_png(arr_u8, path):
    Image.fromarray(arr_u8).save(path, format="PNG", optimize=True)


def _save_jpg(arr_u8, path, quality=90):
    Image.fromarray(arr_u8).convert("RGB").save(path, format="JPEG", quality=quality, optimize=True)


def _to_jpg_bytes(arr_u8, quality=90):
    buf = io.BytesIO()
    Image.fromarray(arr_u8).convert("RGB").save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def generate_pbr_textures(tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    S = 1024
    paths = {}

    # 1. Scarif Brutalist Imperial Ferrocrete (concrete panels, rain streaks, rivet bolts, subtle coastal salt wear)
    n_macro = _fbm_tileable(S, 4, 4, 101)
    n_micro = _fbm_tileable(S, 32, 3, 202)
    n_streak = _tileable_noise(S, 32, 303)
    streak = np.repeat(np.mean(n_streak, axis=0, keepdims=True), S, axis=0)
    streak = (streak * 0.55 + _fbm_tileable(S, 8, 3, 309) * 0.45)

    # Panel grid 4x8 architectural concrete slabs
    yy, xx = np.mgrid[0:S, 0:S]
    px = (xx % (S // 4)).astype(np.float32) / float(S // 4)
    py = (yy % (S // 8)).astype(np.float32) / float(S // 8)
    edge_x = np.minimum(px, 1.0 - px)
    edge_y = np.minimum(py, 1.0 - py)
    seam = np.clip(1.0 - np.minimum(edge_x * 42.0, edge_y * 22.0), 0.0, 1.0)
    # Subtle per-panel tone variation
    cell_x = (xx // (S // 4)).astype(np.int64)
    cell_y = (yy // (S // 8)).astype(np.int64)
    panel_var = (_hash2(cell_x, cell_y, 77) - 0.5) * 0.09
    # Subtle vertical rain grime below horizontal seams
    drip = np.exp(-py * 5.2) * (0.45 + 0.55 * streak) * 0.14
    # Corner recessed rivets
    riv_x = np.minimum(np.abs(px - 0.045), np.abs(px - 0.955))
    riv_y = np.minimum(np.abs(py - 0.09), np.abs(py - 0.91))
    rivet = (riv_x < 0.008) & (riv_y < 0.015)

    base_l = 0.54 + panel_var + (n_macro - 0.5) * 0.14 + (n_micro - 0.5) * 0.07 - drip - seam * 0.24
    base_l = np.where(rivet, base_l - 0.12, base_l)
    base_l = np.clip(base_l, 0.14, 0.88)
    # Cool neutral Imperial ferrocrete with faint warm coastal limestone shift
    alb_conc = np.stack([
        base_l * 0.99,
        base_l * 1.01,
        base_l * 1.03,
    ], axis=-1)
    h_conc = np.clip(0.65 - seam * 0.42 + (n_micro - 0.5) * 0.18 + panel_var * 0.4, 0.0, 1.0)
    h_conc = np.where(rivet, h_conc - 0.18, h_conc)
    ao_conc = np.clip(1.0 - seam * 0.36 - drip * 0.8, 0.35, 1.0)
    rough_conc = np.clip(0.66 + (n_macro - 0.5) * 0.18 + drip * 0.9 + seam * 0.16, 0.38, 0.94)
    metal_conc = np.clip(0.18 - drip * 0.10 - seam * 0.08, 0.04, 0.32)
    orm_conc = np.stack([ao_conc, rough_conc, metal_conc], axis=-1)

    paths["conc_alb"] = os.path.join(tex_dir, "scarif_ferrocrete_alb.jpg")
    paths["conc_nrm"] = os.path.join(tex_dir, "scarif_ferrocrete_nrm.jpg")
    paths["conc_orm"] = os.path.join(tex_dir, "scarif_ferrocrete_orm.jpg")
    _save_jpg((alb_conc * 255).astype(np.uint8), paths["conc_alb"], 90)
    _save_jpg(_height_to_normal(h_conc, 3.2), paths["conc_nrm"], 90)
    _save_jpg((orm_conc * 255).astype(np.uint8), paths["conc_orm"], 90)

    # 2. Dark Durasteel Armored Trim & Louvers
    n_d1 = _fbm_tileable(S, 8, 4, 404)
    n_d2 = _fbm_tileable(S, 64, 2, 505)
    px2 = (xx % (S // 6)).astype(np.float32) / float(S // 6)
    py2 = (yy % (S // 6)).astype(np.float32) / float(S // 6)
    seam2 = np.clip(1.0 - np.minimum(np.minimum(px2, 1.0 - px2), np.minimum(py2, 1.0 - py2)) * 34.0, 0.0, 1.0)
    c2x = (xx // (S // 6)).astype(np.int64)
    c2y = (yy // (S // 6)).astype(np.int64)
    pvar2 = (_hash2(c2x, c2y, 88) - 0.5) * 0.07
    dl = np.clip(0.24 + pvar2 + (n_d1 - 0.5) * 0.10 + (n_d2 - 0.5) * 0.05 - seam2 * 0.14, 0.06, 0.52)
    alb_ds = np.stack([dl * 0.94, dl * 1.00, dl * 1.10], axis=-1)
    h_ds = np.clip(0.60 - seam2 * 0.35 + (n_d2 - 0.5) * 0.16, 0.0, 1.0)
    edge_wear = np.clip((seam2 < 0.35) & (seam2 > 0.06), 0.0, 1.0) * n_d1
    rough_ds = np.clip(0.46 + (n_d1 - 0.5) * 0.16 - edge_wear * 0.18 + seam2 * 0.25, 0.22, 0.85)
    metal_ds = np.clip(0.64 + edge_wear * 0.18 - seam2 * 0.20, 0.25, 0.92)
    ao_ds = np.clip(1.0 - seam2 * 0.45, 0.30, 1.0)
    orm_ds = np.stack([ao_ds, rough_ds, metal_ds], axis=-1)

    paths["ds_alb"] = os.path.join(tex_dir, "scarif_durasteel_alb.jpg")
    paths["ds_nrm"] = os.path.join(tex_dir, "scarif_durasteel_nrm.jpg")
    paths["ds_orm"] = os.path.join(tex_dir, "scarif_durasteel_orm.jpg")
    _save_jpg((alb_ds * 255).astype(np.uint8), paths["ds_alb"], 90)
    _save_jpg(_height_to_normal(h_ds, 3.0), paths["ds_nrm"], 90)
    _save_jpg((orm_ds * 255).astype(np.uint8), paths["ds_orm"], 90)

    # 3. Landing Pad SW-0608 Dark-Slate Tarmac with Crisp White Rogue One Markings
    pad_n = _fbm_tileable(S, 8, 4, 606)
    pad_f = _fbm_tileable(S, 48, 2, 707)
    sl_px = (xx % (S // 8)).astype(np.float32) / float(S // 8)
    sl_py = (yy % (S // 8)).astype(np.float32) / float(S // 8)
    sl_seam = np.clip(1.0 - np.minimum(np.minimum(sl_px, 1.0 - sl_px), np.minimum(sl_py, 1.0 - sl_py)) * 38.0, 0.0, 1.0)
    # Dark blue-slate landing pad surface matching attached Scarif concept art
    base_p = np.stack([
        0.16 + (pad_n - 0.5) * 0.08 + (pad_f - 0.5) * 0.04 - sl_seam * 0.06,
        0.21 + (pad_n - 0.5) * 0.09 + (pad_f - 0.5) * 0.04 - sl_seam * 0.06,
        0.28 + (pad_n - 0.5) * 0.10 + (pad_f - 0.5) * 0.05 - sl_seam * 0.07,
    ], axis=-1)
    # Subtle thruster scorch ring in center of both bays
    yn = yy.astype(np.float32) / float(S)
    xn = xx.astype(np.float32) / float(S)
    scorch1 = np.exp(-(((xn - 0.30) / 0.14) ** 2 + ((yn - 0.50) / 0.18) ** 2)) * 0.32
    scorch2 = np.exp(-(((xn - 0.72) / 0.14) ** 2 + ((yn - 0.50) / 0.18) ** 2)) * 0.28
    base_p *= (1.0 - np.clip(scorch1 + scorch2, 0.0, 0.42))[..., None]
    # Windblown white coral sand drifting across edges
    edge_sand = np.clip(1.0 - np.minimum(np.minimum(xn, 1.0 - xn), np.minimum(yn, 1.0 - yn)) * 12.0, 0.0, 1.0)
    sand_drift = np.clip(edge_sand * (0.35 + 0.85 * pad_n) - 0.22, 0.0, 0.78)
    sand_rgb = np.array([0.84, 0.81, 0.70], dtype=np.float32)
    base_p = base_p * (1.0 - sand_drift[..., None]) + sand_rgb * sand_drift[..., None]

    # Draw crisp white geometric Rogue One landing pad bay lines
    mark_img = Image.new("L", (S, S), 0)
    dr = ImageDraw.Draw(mark_img)
    # Outer perimeter chamfered frame
    dr.rectangle([48, 52, S - 48, S - 52], outline=240, width=10)
    # Left cargo landing bay box
    dr.rectangle([92, 128, 456, S - 128], outline=245, width=9)
    dr.rectangle([140, 210, 408, S - 210], outline=200, width=5)
    # Right shuttle landing bay box
    dr.rectangle([558, 128, S - 92, S - 128], outline=245, width=9)
    dr.rectangle([606, 210, S - 140, S - 210], outline=200, width=5)
    # Center causeway entry guide lane (north-south)
    dr.line([(486, 52), (486, S - 52)], fill=245, width=10)
    dr.line([(530, 52), (530, S - 52)], fill=245, width=10)
    for dy in range(110, S - 110, 68):
        dr.rectangle([498, dy, 518, dy + 32], fill=215)
    # Corner diagonal chamfer chevrons
    for (cx0, cy0, cx1, cy1) in [
        (48, 148, 148, 52), (S - 148, 52, S - 48, 148),
        (48, S - 148, 148, S - 52), (S - 148, S - 52, S - 48, S - 148),
    ]:
        dr.line([(cx0, cy0), (cx1, cy1)], fill=235, width=9)
    # Edge docking hazard notches
    for dx in range(180, S - 180, 96):
        dr.line([(dx, 52), (dx, 92)], fill=225, width=6)
        dr.line([(dx, S - 92), (dx, S - 52)], fill=225, width=6)
    mark_arr = np.asarray(mark_img, dtype=np.float32) / 255.0
    # Weather/chip the white paint subtly with noise + sand drift
    paint_chip = np.clip(pad_n * 1.15 + 0.12 - (scorch1 + scorch2) * 0.85, 0.0, 1.0)
    paint_m = np.clip(mark_arr * (0.55 + 0.45 * paint_chip) * (1.0 - sand_drift * 0.65), 0.0, 1.0)
    paint_rgb = np.array([0.88, 0.90, 0.92], dtype=np.float32)
    alb_pad = np.clip(base_p * (1.0 - paint_m[..., None]) + paint_rgb * paint_m[..., None], 0.0, 1.0)
    h_pad = np.clip(0.58 - sl_seam * 0.36 + (pad_f - 0.5) * 0.16 + paint_m * 0.06, 0.0, 1.0)
    rough_pad = np.clip(0.72 + (pad_n - 0.5) * 0.18 + sand_drift * 0.18 - paint_m * 0.12, 0.42, 0.96)
    metal_pad = np.clip(0.14 - sand_drift * 0.12 - paint_m * 0.08, 0.02, 0.24)
    ao_pad = np.clip(1.0 - sl_seam * 0.34, 0.42, 1.0)
    orm_pad = np.stack([ao_pad, rough_pad, metal_pad], axis=-1)

    paths["pad_alb"] = os.path.join(tex_dir, "scarif_pad_tarmac_alb.jpg")
    paths["pad_nrm"] = os.path.join(tex_dir, "scarif_pad_tarmac_nrm.jpg")
    paths["pad_orm"] = os.path.join(tex_dir, "scarif_pad_tarmac_orm.jpg")
    _save_jpg((alb_pad * 255).astype(np.uint8), paths["pad_alb"], 92)
    _save_jpg(_height_to_normal(h_pad, 2.8), paths["pad_nrm"], 90)
    _save_jpg((orm_pad * 255).astype(np.uint8), paths["pad_orm"], 90)

    # 4. Rogue One AT-ACT Safety-Orange Cargo Bay PBR Textures
    o_mac = _fbm_tileable(S, 4, 4, 808)
    o_mic = _fbm_tileable(S, 32, 3, 909)
    # 3 vertical bay seams + 1 horizontal center tie seam + corrugated micro ribs
    vx = np.minimum(np.minimum(np.abs(xn - 0.25), np.abs(xn - 0.50)), np.abs(xn - 0.75))
    hx = np.abs(yn - 0.50)
    border_d = np.minimum(np.minimum(xn, 1.0 - xn), np.minimum(yn, 1.0 - yn))
    groove_o = np.clip(1.0 - vx * 64.0, 0.0, 1.0) * 0.78
    groove_o = np.maximum(groove_o, np.clip(1.0 - hx * 72.0, 0.0, 1.0) * 0.65)
    frame_o = np.clip(1.0 - border_d * 28.0, 0.0, 1.0)
    corr = np.sin(xn * math.pi * 48.0) * 0.06
    salt_drip = np.exp(-((yn * 4.0) % 1.0) * 4.5) * (0.4 + 0.6 * o_mac) * 0.20
    chip_m = np.clip((o_mic - 0.70) * 3.8 * (frame_o * 0.75 + groove_o * 0.65 + 0.14), 0.0, 0.85)
    orange_base = np.array([0.88, 0.31, 0.045], dtype=np.float32)
    steel_chip = np.array([0.24, 0.26, 0.29], dtype=np.float32)
    shade_o = np.clip(0.84 + (o_mac - 0.5) * 0.22 + (o_mic - 0.5) * 0.10 + corr - groove_o * 0.42 - salt_drip, 0.30, 1.18)
    alb_o = orange_base[None, None, :] * shade_o[..., None]
    alb_o = alb_o * (1.0 - chip_m[..., None]) + steel_chip[None, None, :] * chip_m[..., None]
    # Darken outer recess frame border slightly for depth contrast
    alb_o = alb_o * (1.0 - frame_o[..., None] * 0.35)
    alb_o = np.clip(alb_o, 0.0, 1.0)
    h_o = np.clip(0.62 + corr * 1.4 - groove_o * 0.44 - frame_o * 0.14 + (o_mic - 0.5) * 0.14, 0.0, 1.0)
    ao_o = np.clip(1.0 - groove_o * 0.48 - salt_drip * 0.75, 0.35, 1.0)
    rough_o = np.clip(0.48 + (o_mac - 0.5) * 0.20 + salt_drip * 0.65 - chip_m * 0.18, 0.28, 0.88)
    metal_o = np.clip(0.22 + chip_m * 0.52 - salt_drip * 0.10, 0.12, 0.82)
    orm_o = np.stack([ao_o, rough_o, metal_o], axis=-1)

    paths["atact_o_alb"] = os.path.join(tex_dir, "atact_cargo_orange_alb.jpg")
    paths["atact_o_nrm"] = os.path.join(tex_dir, "atact_cargo_orange_nrm.jpg")
    paths["atact_o_orm"] = os.path.join(tex_dir, "atact_cargo_orange_orm.jpg")
    _save_jpg((alb_o * 255).astype(np.uint8), paths["atact_o_alb"], 92)
    _save_jpg(_height_to_normal(h_o, 3.4), paths["atact_o_nrm"], 90)
    _save_jpg((orm_o * 255).astype(np.uint8), paths["atact_o_orm"], 90)

    return paths


# ---------------------------------------------------------------------------
# Blender Helpers (Principled BSDF PBR, Beveled Geometry, Box UVs, Export)
# ---------------------------------------------------------------------------

def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def make_pbr_mat(name, alb_path, nrm_path, orm_path, tint=(1.0, 1.0, 1.0), metallic_mul=1.0, rough_add=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    # Albedo
    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.image = bpy.data.images.load(alb_path, check_existing=True)
    if tint != (1.0, 1.0, 1.0):
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        mix.inputs[7].default_value = (tint[0], tint[1], tint[2], 1.0)
        nt.links.new(tex_alb.outputs["Color"], mix.inputs[6])
        nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    else:
        nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    # ORM (R=AO, G=Roughness, B=Metallic)
    tex_orm = nt.nodes.new("ShaderNodeTexImage")
    tex_orm.image = bpy.data.images.load(orm_path, check_existing=True)
    tex_orm.image.colorspace_settings.name = "Non-Color"
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
    if abs(rough_add) > 1e-4:
        ma = nt.nodes.new("ShaderNodeMath")
        ma.operation = "ADD"
        ma.use_clamp = True
        ma.inputs[1].default_value = rough_add
        nt.links.new(sep.outputs["Green"], ma.inputs[0])
        nt.links.new(ma.outputs["Value"], bsdf.inputs["Roughness"])
    else:
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    if abs(metallic_mul - 1.0) > 1e-4:
        mm = nt.nodes.new("ShaderNodeMath")
        mm.operation = "MULTIPLY"
        mm.use_clamp = True
        mm.inputs[1].default_value = metallic_mul
        nt.links.new(sep.outputs["Blue"], mm.inputs[0])
        nt.links.new(mm.outputs["Value"], bsdf.inputs["Metallic"])
    else:
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    # Normal
    tex_nrm = nt.nodes.new("ShaderNodeTexImage")
    tex_nrm.image = bpy.data.images.load(nrm_path, check_existing=True)
    tex_nrm.image.colorspace_settings.name = "Non-Color"
    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 0.85
    nt.links.new(tex_nrm.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


def make_emissive_mat(name, color_rgb, strength=3.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (color_rgb[0], color_rgb[1], color_rgb[2], 1.0)
    bsdf.inputs["Roughness"].default_value = 0.22
    bsdf.inputs["Emission Color"].default_value = (color_rgb[0], color_rgb[1], color_rgb[2], 1.0)
    bsdf.inputs["Emission Strength"].default_value = strength
    return mat


def apply_box_uv(obj, scale=0.05):
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        n = face.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in face.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                loop[uv_layer].uv = (co.x * scale, co.y * scale)
            elif ax >= ay:
                loop[uv_layer].uv = (co.y * scale, co.z * scale)
            else:
                loop[uv_layer].uv = (co.x * scale, co.z * scale)
    bm.to_mesh(me)
    bm.free()


def add_beveled_box(name, size_xyz, loc_xyz, mat, rot_xyz=(0.0, 0.0, 0.0), bevel_w=0.22, segs=2, uv_scale=0.05):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size_xyz), verts=bm.verts)
    if bevel_w > 0.0:
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=bevel_w,
            segments=segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(loc_xyz)
    obj.rotation_euler = rot_xyz
    obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    apply_box_uv(obj, uv_scale)
    return obj


def add_extruded_profile_y(name, pts_xz, depth_y, mat, loc_xyz=(0.0, 0.0, 0.0), bevel_w=0.4, uv_scale=0.025):
    """Extrude a 2D polygon in Blender (X, Z) symmetrically along Blender Y."""
    bm = bmesh.new()
    verts_f = [bm.verts.new((px, -depth_y * 0.5, pz)) for (px, pz) in pts_xz]
    face_f = bm.faces.new(verts_f)
    res = bmesh.ops.extrude_face_region(bm, geom=[face_f])
    ext_verts = [g for g in res["geom"] if isinstance(g, bmesh.types.BMVert)]
    bmesh.ops.translate(bm, vec=Vector((0.0, depth_y, 0.0)), verts=ext_verts)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if bevel_w > 0.0:
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=bevel_w,
            segments=2,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(loc_xyz)
    obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    apply_box_uv(obj, uv_scale)
    return obj


def add_cylinder(name, r_top, r_bot, height, segs, loc_xyz, mat, rot_xyz=(0.0, 0.0, 0.0), bevel_w=0.0, uv_scale=0.04, smooth=True):
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=r_bot,
        radius2=r_top,
        depth=height,
    )
    if bevel_w > 0.0:
        cap_edges = [e for e in bm.edges if len(e.link_faces) == 2 and abs(e.link_faces[0].normal.dot(e.link_faces[1].normal)) < 0.7]
        if cap_edges:
            bmesh.ops.bevel(bm, geom=cap_edges, offset=bevel_w, segments=2, profile=0.5, affect="EDGES", clamp_overlap=True)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(loc_xyz)
    obj.rotation_euler = rot_xyz
    obj.data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    if smooth:
        for p in mesh.polygons:
            p.use_smooth = True
    apply_box_uv(obj, uv_scale)
    return obj


def finalize_and_export(out_glb, root_name):
    # Join all mesh objects in scene cleanly into one multi-material asset for low draw calls
    objs = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    joined = bpy.context.view_layer.objects.active
    joined.name = root_name
    joined.data.name = root_name + "Mesh"
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    tris = sum(max(0, len(p.vertices) - 2) for p in joined.data.polygons)
    os.makedirs(os.path.dirname(out_glb), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=out_glb,
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_jpeg_quality=88,
    )
    size_kb = os.path.getsize(out_glb) / 1024.0
    print(f"EXPORTED {os.path.basename(out_glb)}: tris={tris}, size={size_kb:.1f} KB")
    return joined


def _render_asset_preview(out_png, cam_pos, target, ortho_scale=0.0):
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 960
    scene.render.resolution_y = 640
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"

    world = bpy.data.worlds.new("PrevWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.45, 0.72, 0.88, 1.0)
        bg.inputs["Strength"].default_value = 0.85

    sun_data = bpy.data.lights.new("Sun", type="SUN")
    sun_data.energy = 3.2
    sun_data.color = (1.0, 0.96, 0.88)
    sun = bpy.data.objects.new("Sun", sun_data)
    sun.rotation_euler = (math.radians(48), math.radians(15), math.radians(-35))
    bpy.context.collection.objects.link(sun)

    cam_data = bpy.data.cameras.new("Cam")
    cam_data.clip_start = 0.2
    cam_data.clip_end = 5000.0
    if ortho_scale > 0.0:
        cam_data.type = "ORTHO"
        cam_data.ortho_scale = ortho_scale
    cam = bpy.data.objects.new("Cam", cam_data)
    cam.location = Vector(cam_pos)
    direction = Vector(target) - cam.location
    cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(cam)
    scene.camera = cam

    os.makedirs(os.path.dirname(out_png), exist_ok=True)
    scene.render.filepath = out_png
    bpy.ops.render.render(write_still=True)


# ---------------------------------------------------------------------------
# 1. Scarif Citadel Podium (8-Pronged Fortress Base + 3 Floodlit Dock Portals)
# ---------------------------------------------------------------------------

def build_citadel_podium(tex, out_glb, preview_dir=""):
    clear_scene()
    m_main = make_pbr_mat("ScarifConcMain", tex["conc_alb"], tex["conc_nrm"], tex["conc_orm"], (0.90, 0.92, 0.93))
    m_dark = make_pbr_mat("ScarifConcDark", tex["conc_alb"], tex["conc_nrm"], tex["conc_orm"], (0.64, 0.67, 0.69), rough_add=0.05)
    m_light = make_pbr_mat("ScarifConcLight", tex["conc_alb"], tex["conc_nrm"], tex["conc_orm"], (1.04, 1.04, 1.02))
    m_steel = make_pbr_mat("ScarifDurasteel", tex["ds_alb"], tex["ds_nrm"], tex["ds_orm"])
    m_glow = make_emissive_mat("ScarifFloodWarm", (1.0, 0.94, 0.78), 3.6)

    # Outer armored seawall podium (24-sided beveled octagon-plus feel, skirt down to z=-12 in Blender Z-up)
    add_cylinder("SeawallBase", 132.0, 148.0, 18.0, 24, (0, 0, -3.0), m_dark, bevel_w=0.6, uv_scale=0.015)
    add_cylinder("FortressDeck", 118.0, 129.0, 4.0, 24, (0, 0, 7.6), m_main, bevel_w=0.5, uv_scale=0.018)
    add_cylinder("RotundaSub", 72.0, 82.0, 12.0, 32, (0, 0, 13.0), m_dark, bevel_w=0.5, uv_scale=0.022)
    add_cylinder("RotundaMain", 56.0, 68.0, 18.0, 32, (0, 0, 24.0), m_light, bevel_w=0.5, uv_scale=0.022)
    add_cylinder("RotundaCrown", 50.0, 56.0, 4.5, 32, (0, 0, 34.5), m_main, bevel_w=0.35, uv_scale=0.025)

    # 8 radial sloped trapezoidal bastion wings around perimeter (matching Rogue One aerial silhouette)
    for w in range(8):
        ang = (w * math.pi / 4.0) + (math.pi * 0.125)
        ca, sa = math.cos(ang), math.sin(ang)
        rot_z = ang - math.pi * 0.5
        # Connecting spine
        sx, sy = ca * 116.0, sa * 116.0
        add_beveled_box(f"WingSpine_{w}", (22.0, 58.0, 14.0), (sx, sy, 4.0), m_main, (0, 0, rot_z), 0.45, 2, 0.025)
        # Outer sloped glacis bunker
        gx, gy = ca * 144.0, sa * 144.0
        add_cylinder(
            f"WingGlacis_{w}", 12.5, 27.0, 20.0, 4, (gx, gy, 3.0),
            m_light if (w % 2 == 0) else m_dark, (0, 0, rot_z + math.pi * 0.25), 0.55, 0.025, smooth=False
        )
        # Upper roof casemate + blast vent
        add_beveled_box(f"WingCase_{w}", (15.0, 19.0, 6.2), (gx * 0.98, gy * 0.98, 15.2), m_steel, (0, 0, rot_z), 0.35, 2, 0.04)
        # Outer recessed blast portal
        dx, dy = ca * 161.5, sa * 161.5
        add_beveled_box(f"WingDoorFrame_{w}", (11.5, 3.8, 9.5), (dx, dy, 4.5), m_steel, (0, 0, rot_z), 0.25, 1, 0.05)

    # 3 Warm-lit front docking bays facing +Z in glTF (Blender -Y), nested cleanly into RotundaMain
    for b in range(3):
        bx = -15.0 + b * 15.0
        add_beveled_box(f"DockFrame_{b}", (9.2, 10.5, 11.0), (bx, -61.5, 20.2), m_steel, (0, 0, 0), 0.3, 1, 0.05)
        add_beveled_box(f"DockGlow_{b}", (6.2, 2.2, 8.2), (bx, -65.8, 20.2), m_glow, (0, 0, 0), 0.0, 1, 0.1)

    finalize_and_export(out_glb, "ScarifCitadelPodium")
    if preview_dir:
        _render_asset_preview(os.path.join(preview_dir, "asset_citadel_podium.png"), (220.0, -250.0, 120.0), (0.0, 0.0, 18.0))


# ---------------------------------------------------------------------------
# 2. Scarif Landing Pad SW-0608 (Dark-Slate Pad + White Markings + Mast + Crates)
# ---------------------------------------------------------------------------

def build_landing_pad(tex, out_glb, preview_dir=""):
    clear_scene()
    m_pad = make_pbr_mat("ScarifPadTarmac", tex["pad_alb"], tex["pad_nrm"], tex["pad_orm"])
    m_conc = make_pbr_mat("ScarifPadConcrete", tex["conc_alb"], tex["conc_nrm"], tex["conc_orm"], (0.85, 0.88, 0.90))
    m_steel = make_pbr_mat("ScarifPadSteel", tex["ds_alb"], tex["ds_nrm"], tex["ds_orm"])
    m_orange = make_pbr_mat("ScarifCargoOrange", tex["atact_o_alb"], tex["atact_o_nrm"], tex["atact_o_orm"])
    m_cyan = make_emissive_mat("ScarifPadBeaconCyan", (0.28, 0.88, 1.0), 3.4)

    # Retaining concrete skirt buried into sand down to z=-8.0
    add_beveled_box("PadSkirt", (92.0, 78.0, 10.2), (0.0, 0.0, -2.9), m_conc, (0, 0, 0), 0.55, 2, 0.025)
    # Dark-slate painted landing surface mapped 0..1 across top UV!
    bm = bmesh.new()
    hw, hd = 42.0, 35.0
    zt = 2.38
    zb = 1.90
    v0 = bm.verts.new((-hw, -hd, zt))
    v1 = bm.verts.new((hw, -hd, zt))
    v2 = bm.verts.new((hw, hd, zt))
    v3 = bm.verts.new((-hw, hd, zt))
    b0 = bm.verts.new((-hw, -hd, zb))
    b1 = bm.verts.new((hw, -hd, zb))
    b2 = bm.verts.new((hw, hd, zb))
    b3 = bm.verts.new((-hw, hd, zb))
    ft = bm.faces.new((v0, v1, v2, v3))
    bm.faces.new((b0, b1, v1, v0))
    bm.faces.new((b1, b2, v2, v1))
    bm.faces.new((b2, b3, v3, v2))
    bm.faces.new((b3, b0, v0, v3))
    uv_l = bm.loops.layers.uv.verify()
    uvs_top = [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
    for f in bm.faces:
        if f == ft:
            for i, lp in enumerate(f.loops):
                lp[uv_l].uv = uvs_top[i]
        else:
            for lp in f.loops:
                lp[uv_l].uv = (lp.vert.co.x * 0.015, lp.vert.co.z * 0.05)
    me = bpy.data.meshes.new("PadTopDeck")
    bm.to_mesh(me)
    bm.free()
    top_obj = bpy.data.objects.new("PadTopDeck", me)
    top_obj.data.materials.append(m_pad)
    bpy.context.collection.objects.link(top_obj)

    # Low chamfered edge blast curbs & corner bumper pylons
    for side in (-1, 1):
        add_beveled_box(f"CurbEW_{side}", (3.2, 76.0, 1.4), (side * 44.6, 0.0, 2.7), m_steel, (0, 0, 0), 0.25, 2, 0.04)
    for sx in (-1, 1):
        for sy in (-1, 1):
            add_beveled_box(f"CornerBollard_{sx}_{sy}", (4.4, 4.4, 2.8), (sx * 43.5, sy * 36.5, 3.2), m_steel, (0, 0, 0), 0.28, 2, 0.06)
            add_beveled_box(f"CornerLamp_{sx}_{sy}", (1.4, 1.4, 0.55), (sx * 43.5, sy * 36.5, 4.75), m_cyan, (0, 0, 0), 0.0, 1, 0.2)

    # Grounded concrete service apron supporting refueling kiosk, comms mast & terminal (zero floating!)
    add_beveled_box("ServiceApron", (28.0, 14.0, 10.2), (-29.0, 42.5, -2.9), m_conc, (0, 0, 0), 0.45, 2, 0.03)
    # Refueling/comms kiosk & tall antenna mast on the north-west corner (matches reference photo!)
    add_cylinder("FuelKioskBase", 3.2, 4.2, 5.2, 24, (-34.0, 41.5, 4.2), m_conc, bevel_w=0.25, uv_scale=0.08)
    add_cylinder("FuelKioskCap", 4.6, 4.2, 1.3, 24, (-34.0, 41.5, 7.1), m_steel, bevel_w=0.18, uv_scale=0.08)
    add_cylinder("CommsMast", 0.22, 0.65, 22.0, 16, (-25.5, 41.5, 12.2), m_steel, uv_scale=0.08)
    add_cylinder("CommsDishCollar", 1.15, 1.15, 0.9, 24, (-25.5, 41.5, 16.5), m_conc, uv_scale=0.12)
    add_beveled_box("CommsTerminal", (3.8, 2.8, 3.0), (-21.0, 41.5, 3.4), m_steel, (0, 0, 0.15), 0.18, 2, 0.1)

    # Beveled Rogue One orange cargo crates clustered on bay edges
    for ci, (cx, cy, rot_z, sx, sy, sz) in enumerate([
        (-31.5, -18.0, 0.08, 4.8, 8.6, 3.8),
        (-31.5, -7.2, -0.05, 4.8, 7.8, 3.8),
        (-25.8, -14.0, 0.12, 4.2, 6.4, 3.2),
        (33.0, 16.5, -0.09, 4.6, 8.2, 3.6),
    ]):
        add_beveled_box(f"CargoCrate_{ci}", (sx, sy, sz), (cx, cy, 2.38 + sz * 0.5), m_orange, (0, 0, rot_z), 0.20, 2, 0.14)
        add_beveled_box(f"CrateFrame_{ci}", (sx * 1.04, 0.85, sz * 1.04), (cx, cy, 2.38 + sz * 0.5), m_steel, (0, 0, rot_z), 0.08, 1, 0.16)

    finalize_and_export(out_glb, "ScarifLandingPad")
    if preview_dir:
        _render_asset_preview(os.path.join(preview_dir, "asset_landing_pad.png"), (-70.0, -78.0, 48.0), (0.0, 6.0, 2.0))


# ---------------------------------------------------------------------------
# 3. Scarif Beach Transit Bunker (Low Trapezoidal Armored Bunker -> Causeway)
# ---------------------------------------------------------------------------

def build_transit_bunker(tex, out_glb, preview_dir=""):
    clear_scene()
    m_main = make_pbr_mat("BunkerConcMain", tex["conc_alb"], tex["conc_nrm"], tex["conc_orm"], (0.86, 0.88, 0.90))
    m_dark = make_pbr_mat("BunkerConcDark", tex["conc_alb"], tex["conc_nrm"], tex["conc_orm"], (0.60, 0.64, 0.68))
    m_steel = make_pbr_mat("BunkerDurasteel", tex["ds_alb"], tex["ds_nrm"], tex["ds_orm"])
    m_glow = make_emissive_mat("BunkerPortalWarm", (1.0, 0.90, 0.72), 2.4)

    # Sloped trapezoidal armored hull extruded along Blender Y (glTF -Z toward Citadel causeway!)
    hull_pts = [(-18.5, -6.0), (18.5, -6.0), (18.5, 2.0), (12.8, 12.2), (-12.8, 12.2), (-18.5, 2.0)]
    add_extruded_profile_y("BunkerHull", hull_pts, 52.0, m_main, (0, 0, 0), bevel_w=0.55, uv_scale=0.032)

    # Stepped segmented roof armor ribs along its length
    for ri in range(5):
        ry = -18.0 + ri * 9.0
        rib_pts = [(-19.2, -5.5), (19.2, -5.5), (19.2, 2.2), (13.4, 13.0), (-13.4, 13.0), (-19.2, 2.2)]
        add_extruded_profile_y(f"RoofRib_{ri}", rib_pts, 2.4, m_dark, (0, ry, 0), bevel_w=0.22, uv_scale=0.04)

    # Front recessed armored vault doorway facing landing pad (-Y in Blender = +Z in glTF)
    add_beveled_box("VaultFrame", (16.5, 5.2, 8.2), (0.0, -25.8, 4.1), m_steel, (0, 0, 0), 0.3, 2, 0.05)
    add_beveled_box("VaultRecess", (12.2, 4.2, 6.2), (0.0, -26.8, 3.2), m_dark, (0, 0, 0), 0.1, 1, 0.08)
    add_beveled_box("VaultGateSlabL", (5.4, 1.2, 5.6), (-3.1, -26.6, 3.2), m_steel, (0, 0, 0), 0.12, 1, 0.08)
    add_beveled_box("VaultGateSlabR", (5.4, 1.2, 5.6), (3.1, -26.6, 3.2), m_steel, (0, 0, 0), 0.12, 1, 0.08)
    add_beveled_box("VaultLightStrip", (10.5, 0.6, 0.6), (0.0, -27.5, 6.55), m_glow, (0, 0, 0), 0.0, 1, 0.2)

    # Dorsal observation hood & intake louvers
    add_beveled_box("RoofDeck", (14.5, 36.0, 2.0), (0.0, 2.0, 12.6), m_steel, (0, 0, 0), 0.3, 2, 0.04)
    for li in range(4):
        add_beveled_box(f"IntakeLouver_{li}", (10.8, 1.8, 1.0), (0.0, -8.0 + li * 6.5, 13.7), m_dark, (0.28, 0, 0), 0.08, 1, 0.08)

    # Side armored blast doors + cooling pipes
    for side in (-1, 1):
        add_beveled_box(f"SideHatch_{side}", (3.2, 7.5, 5.6), (side * 16.5, -6.0, 3.4), m_steel, (0, 0, 0), 0.2, 1, 0.06)
        add_beveled_box(f"SideFlankPod_{side}", (3.6, 22.0, 4.2), (side * 15.8, 9.5, 5.0), m_dark, (0, 0, 0), 0.25, 2, 0.05)

    finalize_and_export(out_glb, "ScarifTransitBunker")
    if preview_dir:
        _render_asset_preview(os.path.join(preview_dir, "asset_transit_bunker.png"), (-38.0, -56.0, 24.0), (0.0, 0.0, 5.0))


# ---------------------------------------------------------------------------
# 4. Scarif Armored Shore Turret Bunker (Beach & Lagoon Islet Gun Emplacement)
# ---------------------------------------------------------------------------

def build_shore_turret(tex, out_glb, preview_dir=""):
    clear_scene()
    m_main = make_pbr_mat("TurretConcMain", tex["conc_alb"], tex["conc_nrm"], tex["conc_orm"], (0.86, 0.89, 0.90))
    m_dark = make_pbr_mat("TurretConcDark", tex["conc_alb"], tex["conc_nrm"], tex["conc_orm"], (0.58, 0.61, 0.64))
    m_steel = make_pbr_mat("TurretDurasteel", tex["ds_alb"], tex["ds_nrm"], tex["ds_orm"])
    m_red = make_emissive_mat("TurretOpticRed", (0.95, 0.08, 0.04), 1.8)

    # Heavy sloped armored casemate with deep lagoon foundation skirt to z=-8.0
    add_cylinder("FoundationSkirt", 11.2, 12.6, 10.0, 4, (0, 0, -3.0), m_dark, (0, 0, math.pi * 0.25), 0.45, 0.04, smooth=False)
    add_cylinder("CasemateLower", 8.8, 11.2, 10.5, 4, (0, 0, 7.0), m_main, (0, 0, math.pi * 0.25), 0.42, 0.04, smooth=False)
    # Recessed dark horizontal observation slit
    add_beveled_box("VisorRecess", (11.6, 2.2, 2.4), (0.0, -6.2, 9.6), m_steel, (0, 0, 0), 0.12, 1, 0.08)
    add_beveled_box("VisorBrow", (13.4, 3.6, 1.8), (0.0, -6.6, 11.2), m_main, (0.08, 0, 0), 0.25, 2, 0.05)
    # Rotating roof gun turret + twin heavy barrels pointing +Z glTF (Blender -Y)
    add_cylinder("TurretRing", 5.8, 6.2, 1.8, 24, (0, 0, 12.8), m_steel, bevel_w=0.18, uv_scale=0.06)
    add_beveled_box("TurretHead", (8.8, 10.2, 4.6), (0.0, 0.5, 15.6), m_main, (0, 0, 0), 0.45, 2, 0.05)
    add_beveled_box("TurretOpticBezel", (3.2, 1.0, 1.25), (0.0, -4.45, 16.35), m_steel, (0, 0, 0), 0.1, 1, 0.15)
    add_beveled_box("TurretOptic", (2.4, 0.4, 0.62), (0.0, -4.85, 16.35), m_red, (0, 0, 0), 0.0, 1, 0.2)
    for sx in (-1, 1):
        add_cylinder(
            f"BarrelBase_{sx}", 0.72, 0.88, 3.2, 24, (sx * 2.1, -6.0, 15.6),
            m_steel, (math.pi * 0.5, 0, 0), bevel_w=0.08, uv_scale=0.08
        )
        add_cylinder(
            f"BarrelTube_{sx}", 0.42, 0.56, 10.5, 24, (sx * 2.1, -11.4, 15.6),
            m_steel, (math.pi * 0.5, 0, 0), bevel_w=0.05, uv_scale=0.08
        )
    # Rear blast hatch & ladder rib
    add_beveled_box("RearHatch", (4.8, 1.8, 5.2), (0.0, 7.6, 5.2), m_steel, (0, 0, 0), 0.18, 1, 0.08)

    finalize_and_export(out_glb, "ScarifShoreTurret")
    if preview_dir:
        _render_asset_preview(os.path.join(preview_dir, "asset_shore_turret.png"), (-24.0, -32.0, 20.0), (0.0, -1.0, 8.0))


# ---------------------------------------------------------------------------
# 5. Scarif Coastal Comms / Archive Spire (Tall Asymmetrical Horizon Silhouette)
# ---------------------------------------------------------------------------

def build_coastal_spire(tex, out_glb, preview_dir=""):
    clear_scene()
    m_main = make_pbr_mat("SpireConcMain", tex["conc_alb"], tex["conc_nrm"], tex["conc_orm"], (0.94, 0.96, 0.96))
    m_dark = make_pbr_mat("SpireConcDark", tex["conc_alb"], tex["conc_nrm"], tex["conc_orm"], (0.64, 0.68, 0.70))
    m_steel = make_pbr_mat("SpireDurasteel", tex["ds_alb"], tex["ds_nrm"], tex["ds_orm"])
    m_beacon = make_emissive_mat("SpireBeaconRed", (1.0, 0.20, 0.14), 3.6)

    # Flared armored island foundation plinth down to z=-10
    add_cylinder("SpirePlinthBase", 22.0, 32.0, 18.0, 24, (0, 0, -1.0), m_dark, bevel_w=0.5, uv_scale=0.018)
    add_cylinder("SpirePlinthDeck", 16.5, 22.0, 8.0, 24, (0, 0, 11.5), m_main, bevel_w=0.4, uv_scale=0.02)

    # Asymmetrical sweeping brutalist concrete blade shaft (total height ~135m unscaled, scaled 1.0..2.1x)
    main_pts = [(-11.5, 10.0), (13.0, 10.0), (7.5, 76.0), (2.2, 114.0), (-2.0, 114.0), (-5.5, 68.0)]
    add_extruded_profile_y("SpireMainBlade", main_pts, 12.5, m_main, (0, 0, 0), bevel_w=0.55, uv_scale=0.022)
    # Recessed dark vertical core flute tucked cleanly inside tapering blade shaft
    add_beveled_box("SpireFlute", (2.4, 13.6, 66.0), (0.8, 0.0, 44.0), m_steel, (0, -0.04, 0), 0.18, 1, 0.04)
    # Sweeping side wing buttress (iconic Rogue One asymmetrical curve!)
    wing_pts = [(10.0, 10.0), (28.0, 10.0), (24.0, 22.0), (6.5, 72.0), (4.0, 72.0)]
    add_extruded_profile_y("SpireWingButtress", wing_pts, 8.2, m_dark, (0, 0, 0), bevel_w=0.4, uv_scale=0.025)
    # Upper collar & comms antenna needle
    add_beveled_box("SpireUpperCollar", (10.8, 14.8, 3.6), (0.4, 0.0, 82.0), m_steel, (0, 0, 0), 0.25, 2, 0.05)
    add_cylinder("SpireAntennaBase", 1.1, 2.2, 8.0, 24, (0.2, 0.0, 117.5), m_steel, uv_scale=0.06)
    add_cylinder("SpireAntennaNeedle", 0.16, 0.72, 22.0, 24, (0.2, 0.0, 132.0), m_steel, uv_scale=0.08)
    add_cylinder("SpireBeacon", 0.65, 0.65, 1.2, 16, (0.2, 0.0, 143.5), m_beacon, uv_scale=0.2)

    finalize_and_export(out_glb, "ScarifCoastalSpire")
    if preview_dir:
        _render_asset_preview(os.path.join(preview_dir, "asset_coastal_spire.png"), (-115.0, -140.0, 92.0), (2.0, 0.0, 62.0))


# ---------------------------------------------------------------------------
# 6. Scarif Modular Elevated Lagoon Causeway / Monorail Segment (60m span)
# ---------------------------------------------------------------------------

def build_causeway_seg(tex, out_glb, preview_dir=""):
    clear_scene()
    m_main = make_pbr_mat("CausewayConcMain", tex["conc_alb"], tex["conc_nrm"], tex["conc_orm"], (0.85, 0.88, 0.90))
    m_dark = make_pbr_mat("CausewayConcDark", tex["conc_alb"], tex["conc_nrm"], tex["conc_orm"], (0.58, 0.62, 0.66))
    m_steel = make_pbr_mat("CausewayDurasteel", tex["ds_alb"], tex["ds_nrm"], tex["ds_orm"])

    # 60m span along Blender Y (glTF Z) so segments tile seamlessly end-to-end
    add_beveled_box("DeckSlab", (15.6, 60.0, 2.4), (0.0, 0.0, 4.6), m_main, (0, 0, 0), 0.25, 2, 0.03)
    # Recessed twin-rail central transit channel
    add_beveled_box("TrackChannel", (4.8, 60.0, 0.65), (0.0, 0.0, 5.65), m_steel, (0, 0, 0), 0.08, 1, 0.06)
    for sx in (-1, 1):
        add_beveled_box(f"Rail_{sx}", (0.65, 60.0, 0.65), (sx * 1.45, 0.0, 6.0), m_dark, (0, 0, 0), 0.06, 1, 0.08)
        # Sloped armored side blast parapets
        add_beveled_box(f"Parapet_{sx}", (2.2, 60.0, 1.9), (sx * 6.8, 0.0, 6.35), m_main, (0, 0, 0), 0.20, 2, 0.04)
        # Expansion joint ribs every 15m
        for yi in (-22.5, -7.5, 7.5, 22.5):
            add_beveled_box(f"JointRib_{sx}_{yi}", (2.6, 1.1, 2.2), (sx * 6.8, yi, 6.2), m_steel, (0, 0, 0), 0.08, 1, 0.08)
    # Twin heavy tapered ferrocrete lagoon support piers reaching z=-12m below water
    for py in (-15.0, 15.0):
        add_beveled_box(f"PierCap_{py}", (13.4, 5.8, 2.2), (0.0, py, 2.4), m_dark, (0, 0, 0), 0.22, 2, 0.04)
        add_beveled_box(f"PierStem_{py}", (10.2, 4.6, 14.0), (0.0, py, -5.0), m_dark, (0, 0, 0), 0.30, 2, 0.035)

    finalize_and_export(out_glb, "ScarifCausewaySeg")
    if preview_dir:
        _render_asset_preview(os.path.join(preview_dir, "asset_causeway_seg.png"), (-38.0, -48.0, 24.0), (0.0, 0.0, 3.0))


# ---------------------------------------------------------------------------
# 7. AT-ACT Cargo Walker (14-Bone Identity-Basis GPU-Skinned GLB from atat.glb)
# ---------------------------------------------------------------------------

def _smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / max(1e-6, edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _pad4(b):
    r = len(b) % 4
    return b if r == 0 else b + b"\x00" * (4 - r)


def _box_mesh_arrays(cx, cy, cz, sx, sy, sz, uv_scale=0.11):
    """Create a closed 24-vertex beveled-feel box directly in Y-up glTF coords with outward normals & clean UVs."""
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    # 6 faces: (normal, 4 corners CCW outward)
    faces = [
        ((1, 0, 0), [(hx, -hy, hz), (hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz)]),
        ((-1, 0, 0), [(-hx, -hy, -hz), (-hx, -hy, hz), (-hx, hy, hz), (-hx, hy, -hz)]),
        ((0, 1, 0), [(-hx, hy, hz), (hx, hy, hz), (hx, hy, -hz), (-hx, hy, -hz)]),
        ((0, -1, 0), [(-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz), (-hx, -hy, hz)]),
        ((0, 0, 1), [(-hx, -hy, hz), (hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz)]),
        ((0, 0, -1), [(hx, -hy, -hz), (-hx, -hy, -hz), (-hx, hy, -hz), (hx, hy, -hz)]),
    ]
    pos, nrm, uv, idx = [], [], [], []
    for fi, (fn, corners) in enumerate(faces):
        base = fi * 4
        for (px, py, pz) in corners:
            pos.append((cx + px, cy + py, cz + pz))
            nrm.append(fn)
            if abs(fn[0]) > 0.5:
                uv.append(((pz + hz) * uv_scale, (py + hy) * uv_scale))
            elif abs(fn[1]) > 0.5:
                uv.append(((px + hx) * uv_scale, (pz + hz) * uv_scale))
            else:
                uv.append(((px + hx) * uv_scale, (py + hy) * uv_scale))
        idx.extend([base, base + 1, base + 2, base, base + 2, base + 3])
    return (
        np.array(pos, dtype=np.float32),
        np.array(nrm, dtype=np.float32),
        np.array(uv, dtype=np.float32),
        np.array(idx, dtype=np.uint32),
    )


def _merge_parts(parts):
    p_all, n_all, u_all, i_all = [], [], [], []
    voff = 0
    for (p, n, u, i) in parts:
        p_all.append(p)
        n_all.append(n)
        u_all.append(u)
        i_all.append(i + voff)
        voff += len(p)
    return np.concatenate(p_all), np.concatenate(n_all), np.concatenate(u_all), np.concatenate(i_all)


def _cargo_bay_panel_face(side_x, y0, y1, z0, z1, thick):
    """Create the main orange modular cargo bay wall mapped UV [0..1] along Z & Y."""
    # Single slightly inset slab with exact 0..1 flank UV
    cx = side_x + (thick * 0.5 if side_x > 0 else -thick * 0.5)
    hx = thick * 0.5
    p, n, u, i = _box_mesh_arrays(cx, (y0 + y1) * 0.5, (z0 + z1) * 0.5, hx * 2.0, y1 - y0, z1 - z0, 0.1)
    # Remap outer face (fi=0 for +X, fi=1 for -X) to exact 0..1 so texture bay seams align crisply!
    outer_fi = 0 if side_x > 0 else 1
    b = outer_fi * 4
    u[b + 0] = (0.0, 0.0)
    u[b + 1] = (1.0, 0.0)
    u[b + 2] = (1.0, 1.0)
    u[b + 3] = (0.0, 1.0)
    return (p, n, u, i)


def build_atact_skinned_glb(src_atat_glb, tex, out_glb):
    with open(src_atat_glb, "rb") as f:
        magic, ver, _length = struct.unpack("<III", f.read(12))
        assert magic == 0x46546C67 and ver == 2, "Invalid source atat.glb"
        jlen, jtype = struct.unpack("<II", f.read(8))
        gltf = json.loads(f.read(jlen).decode("utf-8"))
        blen, btype = struct.unpack("<II", f.read(8))
        blob = bytearray(f.read(blen))

    prim0 = gltf["meshes"][0]["primitives"][0]
    pa = gltf["accessors"][prim0["attributes"]["POSITION"]]
    bv = gltf["bufferViews"][pa["bufferView"]]
    pts = np.frombuffer(blob, dtype="<f4", count=pa["count"] * 3, offset=bv.get("byteOffset", 0) + pa.get("byteOffset", 0)).reshape(-1, 3).copy()

    # Audit torso flank profile inside cargo bay region so new pods hug hull cleanly without z-fighting
    bay_mask = (np.abs(pts[:, 0]) > 4.0) & (pts[:, 1] > -3.2) & (pts[:, 1] < 6.8) & (pts[:, 2] > -4.6) & (pts[:, 2] < 6.0)
    max_flank_x = float(np.abs(pts[bay_mask, 0]).max()) if bay_mask.any() else 6.23
    print(f"AT-ACT source hull max |x| inside cargo zone = {max_flank_x:.3f}, verts={len(pts)}")

    # 1. Compute exact order42 vehicleRig.ts:357-398 smoothstep bone weights for prim0 (hull)
    x = pts[:, 0]
    y = pts[:, 1]
    z = pts[:, 2]
    vcount = len(pts)
    joints = np.zeros((vcount, 4), dtype=np.uint16)
    weights = np.zeros((vcount, 4), dtype=np.float32)
    weights[:, 0] = 1.0

    # Legs (y < -8.2): FL(0): x>=0,z>=0  FR(1): x<0,z>=0  RL(2): x>=0,z<0  RR(3): x<0,z<0
    m_leg = y < -8.2
    if m_leg.any():
        quad = np.where(z[m_leg] >= 0.0, 0, 2) + np.where(x[m_leg] >= 0.0, 0, 1)
        b_up = (2 + quad * 3).astype(np.uint16)
        b_lo = b_up + 1
        b_ft = b_up + 2
        leg_w = _smoothstep(-8.2, -10.2, y[m_leg])
        low_w = _smoothstep(-18.3, -20.7, y[m_leg])
        ft_w = _smoothstep(-28.6, -30.6, y[m_leg])
        w0 = 1.0 - leg_w
        w1 = leg_w * (1.0 - low_w)
        w2 = leg_w * low_w * (1.0 - ft_w)
        w3 = leg_w * low_w * ft_w
        s = np.maximum(1e-6, w0 + w1 + w2 + w3)
        joints[m_leg, 0] = 0
        joints[m_leg, 1] = b_up
        joints[m_leg, 2] = b_lo
        joints[m_leg, 3] = b_ft
        weights[m_leg, 0] = w0 / s
        weights[m_leg, 1] = w1 / s
        weights[m_leg, 2] = w2 / s
        weights[m_leg, 3] = w3 / s

    # Neck/Head (z > 14.9 & y > -5.5)
    m_head = (~m_leg) & (z > 14.9) & (y > -5.5)
    if m_head.any():
        hw = _smoothstep(14.9, 17.0, z[m_head])
        joints[m_head, 0] = 0
        joints[m_head, 1] = 1
        weights[m_head, 0] = 1.0 - hw
        weights[m_head, 1] = hw

    # 2. Build sculpted multi-layered Rogue One safety-orange cargo bays & dark durasteel frames on BOTH flanks
    # Anchored inside |x| = 5.40, protruding cleanly past max_flank_x (~6.23) out to |x| = 6.72..6.95
    orange_parts = []
    steel_parts = []
    inner_x = 5.38
    outer_panel_x = max(6.28, max_flank_x + 0.08)
    z0, z1 = -4.25, 5.85
    y0, y1 = -2.90, 6.45
    bay_len = z1 - z0
    bay_h = y1 - y0
    zc = (z0 + z1) * 0.5
    yc = (y0 + y1) * 0.5

    for side in (-1.0, 1.0):
        # Solid inner durasteel housing block bridging seamlessly into hull armor (zero gaps)
        bx_in = side * ((inner_x + outer_panel_x) * 0.5)
        bw_in = outer_panel_x - inner_x
        steel_parts.append(_box_mesh_arrays(bx_in, yc, zc, bw_in, bay_h + 0.55, bay_len + 0.55, 0.12))

        # Safety-orange ribbed modular cargo container panel sitting proudly outside frame
        orange_parts.append(_cargo_bay_panel_face(side * outer_panel_x, y0 + 0.18, y1 - 0.18, z0 + 0.22, z1 - 0.22, 0.34))

        # Perimeter heavy chamfered durasteel rails framing the cargo bay
        rail_x = side * (outer_panel_x + 0.26)
        steel_parts.append(_box_mesh_arrays(rail_x, y1 + 0.18, zc, 0.62, 0.58, bay_len + 0.72, 0.16))
        steel_parts.append(_box_mesh_arrays(rail_x, y0 - 0.18, zc, 0.62, 0.58, bay_len + 0.72, 0.16))
        steel_parts.append(_box_mesh_arrays(rail_x, yc, z0 - 0.10, 0.62, bay_h + 0.55, 0.62, 0.16))
        steel_parts.append(_box_mesh_arrays(rail_x, yc, z1 + 0.10, 0.62, bay_h + 0.55, 0.62, 0.16))

        # 3 physical vertical cargo-bay reinforcement ribs + 1 horizontal center tie bar
        for rz in (-1.55, 0.80, 3.15):
            steel_parts.append(_box_mesh_arrays(side * (outer_panel_x + 0.34), yc, rz, 0.28, bay_h - 0.1, 0.32, 0.22))
        steel_parts.append(_box_mesh_arrays(side * (outer_panel_x + 0.32), 1.78, zc, 0.24, 0.28, bay_len - 0.2, 0.22))

        # 4 corner industrial tie-down clamps
        for cz_l in (z0 + 0.55, z1 - 0.55):
            for cy_l in (y0 + 0.62, y1 - 0.62):
                steel_parts.append(_box_mesh_arrays(side * (outer_panel_x + 0.44), cy_l, cz_l, 0.30, 0.64, 0.64, 0.25))

        # Dorsal & ventral collar latches flanking the orange container bay
        steel_parts.append(_box_mesh_arrays(side * (outer_panel_x - 0.22), y1 + 0.56, zc, 0.90, 0.40, bay_len * 0.78, 0.16))
        steel_parts.append(_box_mesh_arrays(side * (outer_panel_x - 0.20), y0 - 0.56, zc, 0.88, 0.40, bay_len * 0.78, 0.16))

    # 3. Helper to append binary chunks & glTF bufferViews/accessors
    def append_bytes(raw_bytes, target=None):
        pad = (4 - (len(blob) % 4)) % 4
        if pad:
            blob.extend(b"\x00" * pad)
        off = len(blob)
        blob.extend(raw_bytes)
        bv_d = {"buffer": 0, "byteOffset": off, "byteLength": len(raw_bytes)}
        if target is not None:
            bv_d["target"] = target
        gltf["bufferViews"].append(bv_d)
        return len(gltf["bufferViews"]) - 1

    def add_accessor(bv_idx, comp_type, acc_type, count, mn=None, mx=None):
        acc = {"bufferView": bv_idx, "componentType": comp_type, "type": acc_type, "count": int(count)}
        if mn is not None:
            acc["min"] = [float(v) for v in mn]
        if mx is not None:
            acc["max"] = [float(v) for v in mx]
        gltf["accessors"].append(acc)
        return len(gltf["accessors"]) - 1

    # Add JOINTS_0 & WEIGHTS_0 for prim0
    j0_bv = append_bytes(joints.tobytes(), 34962)
    w0_bv = append_bytes(weights.tobytes(), 34962)
    prim0["attributes"]["JOINTS_0"] = add_accessor(j0_bv, 5123, "VEC4", vcount)
    prim0["attributes"]["WEIGHTS_0"] = add_accessor(w0_bv, 5126, "VEC4", vcount)

    # Embed cargo orange & durasteel PBR textures + materials
    def embed_tex_jpg(jpg_path):
        with open(jpg_path, "rb") as tf:
            raw = tf.read()
        ibv = append_bytes(raw)
        gltf.setdefault("images", []).append({"bufferView": ibv, "mimeType": "image/jpeg", "name": os.path.splitext(os.path.basename(jpg_path))[0]})
        img_idx = len(gltf["images"]) - 1
        gltf.setdefault("textures", []).append({"source": img_idx})
        return len(gltf["textures"]) - 1

    o_alb_t = embed_tex_jpg(tex["atact_o_alb"])
    o_nrm_t = embed_tex_jpg(tex["atact_o_nrm"])
    o_orm_t = embed_tex_jpg(tex["atact_o_orm"])
    s_alb_t = embed_tex_jpg(tex["ds_alb"])
    s_nrm_t = embed_tex_jpg(tex["ds_nrm"])
    s_orm_t = embed_tex_jpg(tex["ds_orm"])

    gltf["materials"].append({
        "name": "AtActCargoOrange",
        "pbrMetallicRoughness": {
            "baseColorTexture": {"index": o_alb_t},
            "metallicRoughnessTexture": {"index": o_orm_t},
            "metallicFactor": 1.0,
            "roughnessFactor": 1.0,
        },
        "normalTexture": {"index": o_nrm_t, "scale": 0.9},
        "occlusionTexture": {"index": o_orm_t},
    })
    mat_orange_idx = len(gltf["materials"]) - 1

    gltf["materials"].append({
        "name": "AtActCargoSteel",
        "pbrMetallicRoughness": {
            "baseColorTexture": {"index": s_alb_t},
            "metallicRoughnessTexture": {"index": s_orm_t},
            "metallicFactor": 1.0,
            "roughnessFactor": 1.0,
        },
        "normalTexture": {"index": s_nrm_t, "scale": 0.85},
        "occlusionTexture": {"index": s_orm_t},
    })
    mat_steel_idx = len(gltf["materials"]) - 1

    def build_skinned_prim(parts_list, mat_idx):
        p_arr, n_arr, u_arr, i_arr = _merge_parts(parts_list)
        vc = len(p_arr)
        j_arr = np.zeros((vc, 4), dtype=np.uint16)
        w_arr = np.zeros((vc, 4), dtype=np.float32)
        w_arr[:, 0] = 1.0
        p_bv = append_bytes(p_arr.tobytes(), 34962)
        n_bv = append_bytes(n_arr.tobytes(), 34962)
        u_bv = append_bytes(u_arr.tobytes(), 34962)
        i_bv = append_bytes(i_arr.astype(np.uint32).tobytes(), 34963)
        jbv = append_bytes(j_arr.tobytes(), 34962)
        wbv = append_bytes(w_arr.tobytes(), 34962)
        return {
            "attributes": {
                "POSITION": add_accessor(p_bv, 5126, "VEC3", vc, p_arr.min(axis=0), p_arr.max(axis=0)),
                "NORMAL": add_accessor(n_bv, 5126, "VEC3", vc),
                "TEXCOORD_0": add_accessor(u_bv, 5126, "VEC2", vc),
                "JOINTS_0": add_accessor(jbv, 5123, "VEC4", vc),
                "WEIGHTS_0": add_accessor(wbv, 5126, "VEC4", vc),
            },
            "indices": add_accessor(i_bv, 5125, "SCALAR", len(i_arr), [int(i_arr.min())], [int(i_arr.max())]),
            "material": mat_idx,
        }

    gltf["meshes"][0]["primitives"].append(build_skinned_prim(orange_parts, mat_orange_idx))
    gltf["meshes"][0]["primitives"].append(build_skinned_prim(steel_parts, mat_steel_idx))

    # 4. Inject 14 identity-basis bones matching order42 vehicleRig.ts:317-348 EXACTLY!
    #    Parent node 0 = AtActHullHolder at [0, 32.79, -4.793333] so feet rest at local Y = 0.0!
    leg_specs = [
        ("fl", 4.12, 9.35, -0.17),
        ("fr", -4.12, 9.35, 1.80),
        ("rl", 4.12, -9.35, -1.77),
        ("rr", -4.12, -9.35, 0.22),
    ]
    new_nodes = []
    # Node 0: AtActHullHolder (container carrying holder offset so feet at y=-32.79 sit cleanly at Y=0.0)
    # Node 1: atat root (points to node 0)
    # Node 2: atat_skinned_hull (mesh=0, skin=0, identity)
    # Nodes 3..16: 14 bones (bone 0 = atat_body is child of node 0!)
    bone_nodes_start = 3
    bone_world_pos = []

    body_rel = (0.0, -2.0, 0.0)
    head_rel = (0.0, 1.2, 15.6)
    body_children = [bone_nodes_start + 1]
    bone_world_pos.append(body_rel)
    bone_world_pos.append((body_rel[0] + head_rel[0], body_rel[1] + head_rel[1], body_rel[2] + head_rel[2]))

    leg_bone_defs = []
    for li, (lname, hx, hz, kdz) in enumerate(leg_specs):
        bi_u = bone_nodes_start + 2 + li * 3
        bi_l = bi_u + 1
        bi_f = bi_u + 2
        body_children.append(bi_u)
        up_rel = (hx, -7.8, hz)
        lo_rel = (0.0, -9.7, kdz)
        ft_rel = (0.0, -10.3, 0.0)
        up_w = (body_rel[0] + up_rel[0], body_rel[1] + up_rel[1], body_rel[2] + up_rel[2])
        lo_w = (up_w[0] + lo_rel[0], up_w[1] + lo_rel[1], up_w[2] + lo_rel[2])
        ft_w = (lo_w[0] + ft_rel[0], lo_w[1] + ft_rel[1], lo_w[2] + ft_rel[2])
        bone_world_pos.extend([up_w, lo_w, ft_w])
        leg_bone_defs.append((lname, up_rel, lo_rel, ft_rel, bi_l, bi_f))

    # Build node array
    new_nodes.append({
        "name": "AtActHullHolder",
        "translation": [0.0, 32.79, -4.7933328385557195],
        "children": [2, bone_nodes_start],
    })
    new_nodes.append({
        "name": "atact",
        "children": [0],
    })
    new_nodes.append({
        "name": "atat_skinned_hull",
        "mesh": 0,
        "skin": 0,
    })
    new_nodes.append({
        "name": "atat_body",
        "translation": list(body_rel),
        "rotation": [0.0, 0.0, 0.0, 1.0],
        "children": body_children,
    })
    new_nodes.append({
        "name": "atat_neckHead",
        "translation": list(head_rel),
        "rotation": [0.0, 0.0, 0.0, 1.0],
    })
    for (lname, up_rel, lo_rel, ft_rel, bi_l, bi_f) in leg_bone_defs:
        new_nodes.append({
            "name": f"atat_{lname}_upper",
            "translation": list(up_rel),
            "rotation": [0.0, 0.0, 0.0, 1.0],
            "children": [bi_l],
        })
        new_nodes.append({
            "name": f"atat_{lname}_lower",
            "translation": list(lo_rel),
            "rotation": [0.0, 0.0, 0.0, 1.0],
            "children": [bi_f],
        })
        new_nodes.append({
            "name": f"atat_{lname}_foot",
            "translation": list(ft_rel),
            "rotation": [0.0, 0.0, 0.0, 1.0],
        })

    # Compute column-major inverseBindMatrices (pure inverse translations since all rest rotations are identity!)
    ibms = np.zeros((14, 16), dtype=np.float32)
    for bi, (bx, by, bz) in enumerate(bone_world_pos):
        ibms[bi, 0] = 1.0
        ibms[bi, 5] = 1.0
        ibms[bi, 10] = 1.0
        ibms[bi, 12] = -bx
        ibms[bi, 13] = -by
        ibms[bi, 14] = -bz
        ibms[bi, 15] = 1.0
    ibm_bv = append_bytes(ibms.tobytes())
    ibm_acc = add_accessor(ibm_bv, 5126, "MAT4", 14)

    gltf["nodes"] = new_nodes
    gltf["scenes"] = [{"nodes": [1]}]
    gltf["scene"] = 0
    gltf["skins"] = [{
        "name": "AtActSkeleton",
        "inverseBindMatrices": ibm_acc,
        "skeleton": bone_nodes_start,
        "joints": list(range(bone_nodes_start, bone_nodes_start + 14)),
    }]

    # Finalize GLB with strict 4-byte chunk alignment
    blob_aligned = _pad4(bytes(blob))
    gltf["buffers"][0]["byteLength"] = len(blob_aligned)
    jbytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    jpad = (4 - (len(jbytes) % 4)) % 4
    if jpad:
        jbytes += b" " * jpad

    total_len = 12 + 8 + len(jbytes) + 8 + len(blob_aligned)
    os.makedirs(os.path.dirname(out_glb), exist_ok=True)
    with open(out_glb, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total_len))
        f.write(struct.pack("<II", len(jbytes), 0x4E4F534A))
        f.write(jbytes)
        f.write(struct.pack("<II", len(blob_aligned), 0x004E4942))
        f.write(blob_aligned)

    print(f"EXPORTED atact.glb: bones=14, prims=3, size={total_len / 1024.0:.1f} KB")


def main():
    repo_root, preview_dir = parse_args()
    tex_dir = os.path.join(repo_root, "_tmp_scarif_tex")
    if preview_dir:
        os.makedirs(preview_dir, exist_ok=True)
    print("Generating 1024px Scarif & AT-ACT PBR textures...")
    tex = generate_pbr_textures(tex_dir)

    build_citadel_podium(tex, os.path.join(repo_root, "assets", "env", "scarif_citadel_podium.glb"), preview_dir)
    build_landing_pad(tex, os.path.join(repo_root, "assets", "env", "scarif_landing_pad.glb"), preview_dir)
    build_transit_bunker(tex, os.path.join(repo_root, "assets", "env", "scarif_transit_bunker.glb"), preview_dir)
    build_shore_turret(tex, os.path.join(repo_root, "assets", "env", "scarif_shore_turret.glb"), preview_dir)
    build_coastal_spire(tex, os.path.join(repo_root, "assets", "env", "scarif_coastal_spire.glb"), preview_dir)
    build_causeway_seg(tex, os.path.join(repo_root, "assets", "env", "scarif_causeway_seg.glb"), preview_dir)
    build_atact_skinned_glb(
        os.path.join(repo_root, "assets", "fotg", "atat.glb"),
        tex,
        os.path.join(repo_root, "assets", "fotg", "atact.glb"),
    )

    if preview_dir:
        # Render close-up preview of the newly generated atact.glb via clean Blender import
        clear_scene()
        bpy.ops.import_scene.gltf(filepath=os.path.join(repo_root, "assets", "fotg", "atact.glb"))
        _render_asset_preview(os.path.join(preview_dir, "asset_atact_closeup.png"), (42.0, -44.0, 32.0), (0.0, -4.0, 26.0))

    # Clean up temporary raw texture dir
    import shutil
    if os.path.isdir(tex_dir):
        shutil.rmtree(tex_dir, ignore_errors=True)
    print("SCARIF_ASSETS_V0176_OK")


if __name__ == "__main__":
    main()
