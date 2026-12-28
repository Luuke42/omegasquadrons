# -*- coding: ascii -*-
r"""
build_sk_rally_garrison_aaa.py
Omega Squadrons - Starkiller Base Complete AAA Overhaul (Specialist Agent 12 of 18)

Builds and exports a single-draw-call-efficient AAA First Order Rally Platform
Parade Garrison & Deck Props Kit seated cleanly at Z = 0.0 (matching Agent 3's
Rally Platform X in [-90..+90], Y in [-38..+52] in Blender / Godot Z in [-52..+38]).

Deliverables:
  - Export GLB: C:\Users\roese\Documents\godot-squadrons\assets\env\sk_rally_garrison_aaa.glb
  - 1K PBR textures (saved before packing):
      ...\scratch\starkiller_v273\tex_agent12\
  - Blender 5.3 EEVEE re-import verification renders:
      ...\scratch\starkiller_v273\agent12_rally_garrison_hero.png
      ...\scratch\starkiller_v273\agent12_rally_garrison_closeup.png

Contents (~27,000 - 33,000 tris total, 1 merged mesh, 1 packed PBR material):
  - 6 disciplined First Order Stormtrooper parade formation blocks (5x4 troopers
    + crimson/orange-pauldron squad captain each) + 6 beveled officer dais/podiums
    with First Order command officers and glowing tactical holo-consoles
  - 8 towering crimson First Order ceremonial banner pylons with rippled
    double-sided First Order insignia banners and 24-segment red top beacons
  - 4 armored First Order Snowspeeder (LIUV) squadrons (8 vehicles total with
    24-segment twin thruster nozzles) + heavy ordnance crate & 24-segment
    pressurized canister logistics pallets on the outer deck aprons
  - 10 tall angled brutalist floodlight stanchions framing the perimeter with
    24-segment gimbal pivot drums, rear heat-sink fins, and 3-bank cool-white
    structured floodlight emitter arrays
"""

import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
EXPORT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\env\sk_rally_garrison_aaa.glb"
SCRATCH_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\starkiller_v273"
)
TEX_DIR = os.path.join(SCRATCH_DIR, "tex_agent12")
HERO_RENDER = os.path.join(SCRATCH_DIR, "agent12_rally_garrison_hero.png")
CLOSEUP_RENDER = os.path.join(SCRATCH_DIR, "agent12_rally_garrison_closeup.png")

TEX_SIZE = 1024

# ---------------------------------------------------------------------------
# UV Atlas Regions (u0, v0, u1, v1) with safe bleed margins
# ---------------------------------------------------------------------------
UV_BANNER = (0.012, 0.512, 0.488, 0.988)
UV_STEEL_DARK = (0.512, 0.762, 0.738, 0.988)
UV_STEEL_LIGHT = (0.762, 0.762, 0.988, 0.988)
UV_CRATE_TECH = (0.512, 0.512, 0.738, 0.738)
UV_RUBBER_CHASSIS = (0.762, 0.512, 0.988, 0.738)

UV_PLASTOID_WHITE = (0.012, 0.262, 0.238, 0.488)
UV_HELMET_VISOR = (0.262, 0.262, 0.488, 0.488)
UV_UNDERSUIT = (0.012, 0.012, 0.238, 0.118)
UV_BLASTER = (0.012, 0.132, 0.238, 0.238)

UV_OFFICER_TUNIC = (0.262, 0.012, 0.368, 0.238)
UV_PAULDRON_RED = (0.382, 0.132, 0.488, 0.238)
UV_PAULDRON_ORANGE = (0.382, 0.012, 0.488, 0.118)

UV_EMIT_FLOOD = (0.512, 0.262, 0.738, 0.488)
UV_EMIT_RED = (0.762, 0.262, 0.988, 0.488)
UV_EMIT_CONSOLE = (0.512, 0.012, 0.738, 0.238)
UV_DECK_PLINTH = (0.762, 0.012, 0.988, 0.238)


# ---------------------------------------------------------------------------
# Procedural 1K PBR Texture Atlas Generator (NumPy, Zero External Deps)
# ---------------------------------------------------------------------------
def _bilinear_upsample(grid, out_h, out_w):
    gh, gw = grid.shape
    ys = np.linspace(0.0, gh - 1.0001, out_h)
    xs = np.linspace(0.0, gw - 1.0001, out_w)
    y0 = np.floor(ys).astype(np.int32)
    x0 = np.floor(xs).astype(np.int32)
    y1 = np.minimum(y0 + 1, gh - 1)
    x1 = np.minimum(x0 + 1, gw - 1)
    wy = (ys - y0)[:, None]
    wx = (xs - x0)[None, :]
    top = grid[y0[:, None], x0[None, :]] * (1.0 - wx) + grid[y0[:, None], x1[None, :]] * wx
    bot = grid[y1[:, None], x0[None, :]] * (1.0 - wx) + grid[y1[:, None], x1[None, :]] * wx
    return top * (1.0 - wy) + bot * wy


def _fbm(h, w, octaves=(8, 16, 32, 64, 128), weights=(0.38, 0.26, 0.18, 0.11, 0.07), seed=42):
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    wsum = 0.0
    for oct_sz, wt in zip(octaves, weights):
        g = rng.random((oct_sz, oct_sz), dtype=np.float32)
        acc += wt * _bilinear_upsample(g, h, w)
        wsum += wt
    return acc / max(wsum, 1e-6)


def _smoothstep(edge0, edge1, x):
    if edge0 < edge1:
        t = np.clip((x - edge0) / max(edge1 - edge0, 1e-6), 0.0, 1.0)
    else:
        t = np.clip((edge0 - x) / max(edge0 - edge1, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def generate_pbr_atlas(tex_dir):
    os.makedirs(tex_dir, exist_ok=True)
    S = TEX_SIZE
    albedo = np.zeros((S, S, 3), dtype=np.float32)
    rough = np.full((S, S), 0.5, dtype=np.float32)
    metal = np.zeros((S, S), dtype=np.float32)
    ao = np.ones((S, S), dtype=np.float32)
    emit = np.zeros((S, S, 3), dtype=np.float32)
    height = np.full((S, S), 0.5, dtype=np.float32)

    noise_a = _fbm(S, S, seed=101)
    noise_b = _fbm(S, S, octaves=(16, 32, 64, 128, 256), seed=202)

    # Helper to get local (u, v) meshgrid for pixel slice [y0:y1, x0:x1]
    def region_uv(x0, y0, x1, y1):
        w = x1 - x0
        h = y1 - y0
        u = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
        v = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
        return np.broadcast_to(u, (h, w)), np.broadcast_to(v, (h, w))

    # -----------------------------------------------------------------------
    # 1. ZONE A: Crimson First Order Ceremonial Banner [0..512, 512..1024]
    # -----------------------------------------------------------------------
    u, v = region_uv(0, 512, 512, 1024)
    na = noise_a[512:1024, 0:512]
    nb = noise_b[512:1024, 0:512]

    # Woven fabric micro-grain + subtle vertical pleats
    weave = 0.5 + 0.25 * np.sin(u * 240.0 * math.pi) * np.sin(v * 320.0 * math.pi)
    pleats = 0.5 + 0.5 * np.sin(u * 6.0 * math.pi)

    # Rich First Order crimson base
    col = np.zeros((512, 512, 3), dtype=np.float32)
    col[:, :, 0] = 0.66 + 0.08 * pleats + 0.05 * (na - 0.5)
    col[:, :, 1] = 0.05 + 0.015 * pleats + 0.015 * na
    col[:, :, 2] = 0.07 + 0.018 * pleats + 0.015 * na

    # Darker crimson outer border bands + crisp white/silver trim stripes
    outer_band = (u < 0.095) | (u > 0.905)
    col[outer_band] *= np.array([0.62, 0.58, 0.58], dtype=np.float32)
    trim_stripe = ((u > 0.095) & (u < 0.118)) | ((u > 0.882) & (u < 0.905))
    col[trim_stripe] = np.array([0.82, 0.84, 0.86], dtype=np.float32)
    inner_black_pin = ((u > 0.118) & (u < 0.132)) | ((u > 0.868) & (u < 0.882))
    col[inner_black_pin] = np.array([0.08, 0.08, 0.09], dtype=np.float32)

    # Top and bottom header/hem bars
    hem_dark = (v < 0.045) | (v > 0.955)
    col[hem_dark] = np.array([0.11, 0.11, 0.12], dtype=np.float32)
    hem_trim = ((v >= 0.045) & (v < 0.062)) | ((v > 0.938) & (v <= 0.955))
    col[hem_trim] = np.array([0.80, 0.82, 0.84], dtype=np.float32)

    # First Order 16-Ray Hexagonal Sunburst Emblem centered at (0.50, 0.58)
    # Banner mesh is 3.3m wide x 10.1m tall (3.06x aspect), so scale dv by 3.06
    du = (u - 0.50) * 1.0
    dv = (v - 0.58) * 3.06
    rad = np.sqrt(du * du + dv * dv)
    ang = np.arctan2(dv, du)

    # Outer black medallion disc + sharp crimson-white ring
    in_outer = rad < 0.325
    in_ring_white = (rad >= 0.292) & (rad < 0.314)
    in_inner_disc = rad < 0.274
    # 16 sharp alternating rays + hexagonal core
    ray_wave = np.cos(ang * 16.0)
    ray_mask = in_inner_disc & (rad > 0.082) & (ray_wave > 0.10)
    # 6-sided angular hexagon core cutout (First Order signature)
    hex_ang = np.mod(ang + math.pi / 6.0, math.pi / 3.0) - math.pi / 6.0
    hex_r = rad * np.cos(hex_ang)
    in_hex_ring = (hex_r >= 0.072) & (hex_r < 0.108)
    in_hex_core = hex_r < 0.072

    # Crisp geometric First Order heraldry accent bars above & below emblem
    center_pillar = (np.abs(u - 0.50) < 0.065) & ((v > 0.12) & (v < 0.43) | (v > 0.74) & (v < 0.89))
    center_pillar_trim = (np.abs(u - 0.50) >= 0.065) & (np.abs(u - 0.50) < 0.082) & ((v > 0.12) & (v < 0.43) | (v > 0.74) & (v < 0.89))
    col[center_pillar] = np.array([0.07, 0.07, 0.08], dtype=np.float32)
    col[center_pillar_trim] = np.array([0.84, 0.86, 0.88], dtype=np.float32)

    col[in_outer] = np.array([0.07, 0.07, 0.08], dtype=np.float32)
    col[in_ring_white] = np.array([0.88, 0.89, 0.91], dtype=np.float32)
    col[ray_mask] = np.array([0.84, 0.10, 0.12], dtype=np.float32)
    # Crisp white highlight spokes on alternating cardinal/diagonal rays
    cardinal_rays = in_inner_disc & (rad > 0.108) & (rad < 0.264) & (np.cos(ang * 8.0) > 0.78)
    col[cardinal_rays] = np.array([0.90, 0.91, 0.93], dtype=np.float32)
    col[in_hex_ring] = np.array([0.90, 0.91, 0.93], dtype=np.float32)
    col[in_hex_core] = np.array([0.06, 0.06, 0.07], dtype=np.float32)

    # Subtle arctic frost ONLY along bottom hem of hanging banner
    frost = _smoothstep(0.14, 0.02, v) * _smoothstep(0.42, 0.78, nb) * 0.42
    col = col * (1.0 - frost[:, :, None]) + np.array([0.86, 0.90, 0.95], dtype=np.float32) * frost[:, :, None]

    albedo[512:1024, 0:512] = np.clip(col, 0.0, 1.0)
    rough[512:1024, 0:512] = np.clip(0.76 + 0.10 * nb - 0.08 * trim_stripe.astype(np.float32), 0.35, 0.95)
    metal[512:1024, 0:512] = np.where(trim_stripe | hem_trim, 0.28, 0.0)
    ao[512:1024, 0:512] = np.clip(0.84 + 0.16 * pleats, 0.65, 1.0)
    height[512:1024, 0:512] = 0.5 + 0.16 * pleats + 0.035 * weave + 0.04 * trim_stripe.astype(np.float32)

    # -----------------------------------------------------------------------
    # 2. ZONE B1: Dark First Order Durasteel [512..768, 768..1024]
    # -----------------------------------------------------------------------
    u, v = region_uv(512, 768, 768, 1024)
    na = noise_a[768:1024, 512:768]
    nb = noise_b[768:1024, 512:768]

    # Interlocking steel armor panels (4x4 grid + chamfer seams + bolts)
    gu = np.abs(np.mod(u * 4.0, 1.0) - 0.5)
    gv = np.abs(np.mod(v * 4.0, 1.0) - 0.5)
    seam = (gu > 0.472) | (gv > 0.472)
    bevel = ((gu > 0.445) & (gu <= 0.472)) | ((gv > 0.445) & (gv <= 0.472))

    # Recessed rivet dots near panel corners
    ru = np.abs(np.mod(u * 4.0, 1.0) - 0.5) - 0.38
    rv = np.abs(np.mod(v * 4.0, 1.0) - 0.5) - 0.38
    rivet = (ru * ru + rv * rv) < (0.022 * 0.022)

    # Brushed metal grain
    brush = 0.5 + 0.5 * np.sin(u * 180.0 + nb * 5.0)
    base_d = 0.145 + 0.035 * na + 0.015 * brush
    col = np.stack([base_d * 0.90, base_d * 0.98, base_d * 1.12], axis=-1)
    col[bevel] *= 1.18
    col[seam] *= 0.38
    col[rivet] *= 0.62

    # Subtle snow frost in crevices
    frost_d = _smoothstep(0.62, 0.86, na) * 0.24
    col = col * (1.0 - frost_d[:, :, None]) + np.array([0.78, 0.84, 0.90], dtype=np.float32) * frost_d[:, :, None]

    albedo[768:1024, 512:768] = np.clip(col, 0.0, 1.0)
    rough[768:1024, 512:768] = np.clip(0.36 + 0.16 * nb + 0.25 * seam.astype(np.float32) + 0.22 * frost_d, 0.18, 0.92)
    metal[768:1024, 512:768] = np.clip(0.84 - 0.35 * seam.astype(np.float32) - 0.55 * frost_d, 0.10, 0.92)
    ao[768:1024, 512:768] = np.where(seam, 0.38, np.where(rivet, 0.65, 0.95))
    h_b1 = 0.58 - 0.32 * seam.astype(np.float32) - 0.08 * bevel.astype(np.float32) - 0.12 * rivet.astype(np.float32) + 0.02 * nb
    height[768:1024, 512:768] = h_b1

    # -----------------------------------------------------------------------
    # 3. ZONE B2: Light Armored Hull Plating [768..1024, 768..1024]
    # -----------------------------------------------------------------------
    u, v = region_uv(768, 768, 1024, 1024)
    na = noise_a[768:1024, 768:1024]
    nb = noise_b[768:1024, 768:1024]

    gu = np.abs(np.mod(u * 3.0, 1.0) - 0.5)
    gv = np.abs(np.mod(v * 3.0, 1.0) - 0.5)
    seam = (gu > 0.486) | (gv > 0.486)
    hatch = (u > 0.18) & (u < 0.48) & (v > 0.55) & (v < 0.85)
    hatch_edge = hatch & ((u < 0.194) | (u > 0.466) | (v < 0.564) | (v > 0.836))

    base_l = 0.56 + 0.07 * (na - 0.5) + 0.03 * (nb - 0.5)
    col = np.stack([base_l * 0.95, base_l * 0.99, base_l * 1.05], axis=-1)
    # Sleek First Order dark tactical identification stripe
    dark_stripe = (v > 0.14) & (v < 0.21)
    red_pin = (v >= 0.21) & (v < 0.235)
    col[dark_stripe] = np.array([0.14, 0.16, 0.19], dtype=np.float32)
    col[red_pin] = np.array([0.74, 0.10, 0.12], dtype=np.float32)
    col[seam | hatch_edge] *= 0.42

    albedo[768:1024, 768:1024] = np.clip(col, 0.0, 1.0)
    rough[768:1024, 768:1024] = np.clip(0.38 + 0.16 * nb + 0.22 * seam.astype(np.float32), 0.20, 0.88)
    metal[768:1024, 768:1024] = np.clip(0.56 - 0.25 * seam.astype(np.float32) - 0.25 * red_pin.astype(np.float32), 0.12, 0.78)
    ao[768:1024, 768:1024] = np.where(seam | hatch_edge, 0.42, 0.96)
    height[768:1024, 768:1024] = 0.58 - 0.30 * (seam | hatch_edge).astype(np.float32) + 0.03 * nb

    # -----------------------------------------------------------------------
    # 4. ZONE B3: Heavy Ordnance Crate / Louver Tech [512..768, 512..768]
    # -----------------------------------------------------------------------
    u, v = region_uv(512, 512, 768, 768)
    na = noise_a[512:768, 512:768]
    nb = noise_b[512:768, 512:768]

    # Heavy horizontal reinforcing armor ribs
    ribs = np.sin(v * 14.0 * math.pi) > 0.35
    # Recessed radiator louver bank in upper-left quadrant
    louver_box = (u > 0.12) & (u < 0.56) & (v > 0.56) & (v < 0.88)
    louver_slat = louver_box & (np.sin(v * 52.0 * math.pi) > 0.0)
    # Cargo stencil stripes + crimson/amber hazard marks in lower-right
    hazard = (u > 0.58) & (u < 0.90) & (v > 0.12) & (v < 0.22)
    diag = np.mod((u * 16.0 + v * 16.0), 1.0) > 0.5

    base_c = 0.23 + 0.04 * na + 0.03 * ribs.astype(np.float32)
    col = np.stack([base_c * 0.92, base_c * 0.98, base_c * 1.08], axis=-1)
    col[louver_box] = np.array([0.07, 0.08, 0.10], dtype=np.float32)
    col[louver_slat] = np.array([0.22, 0.25, 0.29], dtype=np.float32)
    col[hazard & diag] = np.array([0.82, 0.52, 0.10], dtype=np.float32)
    col[hazard & (~diag)] = np.array([0.10, 0.11, 0.13], dtype=np.float32)
    # Crisp white imperial cargo ID bars
    id_bar = (u > 0.12) & (u < 0.42) & (v > 0.24) & (v < 0.30) & (np.mod(u * 26.0, 1.0) > 0.28)
    col[id_bar] = np.array([0.84, 0.87, 0.90], dtype=np.float32)
    # Border groove
    frame = (u < 0.05) | (u > 0.95) | (v < 0.05) | (v > 0.95)
    col[frame] *= 0.65

    albedo[512:768, 512:768] = np.clip(col, 0.0, 1.0)
    rough[512:768, 512:768] = np.clip(0.46 + 0.15 * nb, 0.25, 0.85)
    metal[512:768, 512:768] = np.where(hazard | id_bar, 0.18, 0.64)
    ao[512:768, 512:768] = np.where(louver_box & (~louver_slat), 0.32, 0.92)
    h_b3 = 0.52 + 0.14 * ribs.astype(np.float32) - 0.26 * (louver_box & (~louver_slat)).astype(np.float32) + 0.08 * frame.astype(np.float32)
    height[512:768, 512:768] = h_b3

    # -----------------------------------------------------------------------
    # 5. ZONE B4: Dark Chassis / Rubber / Gunmetal [768..1024, 512..768]
    # -----------------------------------------------------------------------
    u, v = region_uv(768, 512, 1024, 768)
    nb = noise_b[512:768, 768:1024]
    knurl = 0.5 + 0.5 * np.sin((u + v) * 80.0 * math.pi) * np.sin((u - v) * 80.0 * math.pi)
    base_r = 0.085 + 0.025 * nb + 0.015 * knurl
    col = np.stack([base_r * 0.94, base_r * 0.98, base_r * 1.08], axis=-1)
    albedo[512:768, 768:1024] = np.clip(col, 0.0, 1.0)
    rough[512:768, 768:1024] = np.clip(0.60 + 0.14 * nb, 0.42, 0.88)
    metal[512:768, 768:1024] = 0.34
    ao[512:768, 768:1024] = 0.85 + 0.15 * knurl
    height[512:768, 768:1024] = 0.46 + 0.10 * knurl + 0.02 * nb

    # -----------------------------------------------------------------------
    # 6. ZONE C1: Glossy First Order White Plastoid Armor [0..256, 256..512]
    # -----------------------------------------------------------------------
    u, v = region_uv(0, 256, 256, 512)
    na = noise_a[256:512, 0:256]
    nb = noise_b[256:512, 0:256]

    # Subtle sculpted plastoid armor contour lines (crisp bright white, faint recessed seam)
    p_seam = (np.abs(v - 0.50) < 0.008) | (np.abs(u - 0.50) < 0.006)
    chest_plate = (v > 0.56) & (v < 0.88) & (np.abs(u - 0.50) < 0.32)
    base_w = 0.94 + 0.025 * (na - 0.5)
    col = np.stack([base_w * 0.965, base_w * 0.985, base_w * 1.0], axis=-1)
    col[p_seam] = np.array([0.62, 0.65, 0.70], dtype=np.float32)

    albedo[256:512, 0:256] = np.clip(col, 0.0, 1.0)
    rough[256:512, 0:256] = np.clip(0.15 + 0.04 * nb + 0.25 * p_seam.astype(np.float32), 0.10, 0.55)
    metal[256:512, 0:256] = 0.06
    ao[256:512, 0:256] = np.where(p_seam, 0.82, 0.99)
    height[256:512, 0:256] = 0.58 - 0.12 * p_seam.astype(np.float32) + 0.04 * chest_plate.astype(np.float32)

    # -----------------------------------------------------------------------
    # 7. ZONE C2: First Order Stormtrooper Helmet Faceplate [256..512, 256..512]
    # -----------------------------------------------------------------------
    u, v = region_uv(256, 256, 512, 512)
    nb = noise_b[256:512, 256:512]

    # Pure glossy white helmet shell
    col = np.full((256, 256, 3), np.array([0.92, 0.94, 0.96], dtype=np.float32), dtype=np.float32)

    # Sleek First Order wrap-around black T-visor & frown-vent cheek cutouts
    # Eye visor horizontal curve (dips slightly at center nose bridge)
    brow_y = 0.59 - 0.035 * np.exp(-((u - 0.50) / 0.14) ** 2)
    visor_h = 0.115 - 0.025 * np.abs(u - 0.50)
    in_eye_visor = (np.abs(u - 0.50) < 0.44) & (v < brow_y) & (v > brow_y - visor_h)

    # Vertical center nose drop connecting visor to frown/vocoder mouth
    in_nose_drop = (np.abs(u - 0.50) < 0.048) & (v <= brow_y - visor_h + 0.02) & (v > 0.24)

    # Flared cheek frown ducts sweeping outward from nose drop to lower jaw
    cheek_y = 0.27 - 0.12 * np.abs(u - 0.50)
    in_frown = (np.abs(u - 0.50) < 0.36) & (np.abs(v - cheek_y) < 0.048)

    # Chin vocoder dark trapezoid at bottom center
    in_chin = (np.abs(u - 0.50) < 0.14) & (v > 0.06) & (v < 0.18)

    # Fine white center septum split inside mouth grille
    septum = (np.abs(u - 0.50) < 0.018) & (v > 0.22) & (v < 0.34)

    visor_all = (in_eye_visor | in_nose_drop | in_frown | in_chin) & (~septum)
    col[visor_all] = np.array([0.025, 0.028, 0.036], dtype=np.float32)
    # Subtle side ear-comm cap dark dots
    ear_cap = ((np.abs(u - 0.06) < 0.035) | (np.abs(u - 0.94) < 0.035)) & (v > 0.32) & (v < 0.52)
    col[ear_cap] = np.array([0.12, 0.13, 0.15], dtype=np.float32)

    albedo[256:512, 256:512] = col
    rough[256:512, 256:512] = np.where(in_eye_visor, 0.05, np.where(visor_all, 0.22, 0.15 + 0.03 * nb))
    metal[256:512, 256:512] = np.where(in_eye_visor, 0.18, 0.06)
    ao[256:512, 256:512] = np.where(visor_all, 0.70, 0.98)
    height[256:512, 256:512] = 0.62 - 0.22 * visor_all.astype(np.float32)

    # -----------------------------------------------------------------------
    # 8. ZONE C3: Undersuit (bottom) & F-11D Blaster (top) [0..256, 0..256]
    # -----------------------------------------------------------------------
    u, v = region_uv(0, 0, 256, 256)
    nb = noise_b[0:256, 0:256]

    # Bottom half: matte ribbed black tactical body-glove
    rib_gasket = 0.5 + 0.5 * np.sin(v * 70.0 * math.pi)
    col = np.zeros((256, 256, 3), dtype=np.float32)
    g = 0.065 + 0.025 * rib_gasket + 0.015 * nb
    col[:, :, 0] = g
    col[:, :, 1] = g * 1.02
    col[:, :, 2] = g * 1.08

    # Upper half (v >= 0.50): Iconic white-and-black First Order F-11D Blaster
    blaster_white_shroud = (v > 0.64) & (v < 0.88) & (u > 0.08) & (u < 0.86)
    col[blaster_white_shroud] = np.array([0.90, 0.92, 0.95], dtype=np.float32)
    blaster_vent = blaster_white_shroud & (v > 0.72) & (v < 0.80) & (np.mod(u * 18.0, 1.0) > 0.55)
    col[blaster_vent] = np.array([0.08, 0.09, 0.11], dtype=np.float32)

    albedo[0:256, 0:256] = col
    rough[0:256, 0:256] = np.where(blaster_white_shroud, 0.20, 0.68)
    metal[0:256, 0:256] = np.where(v >= 0.50, np.where(blaster_white_shroud, 0.12, 0.58), 0.08)
    ao[0:256, 0:256] = 0.86 + 0.14 * rib_gasket
    height[0:256, 0:256] = 0.48 + 0.10 * rib_gasket + 0.12 * blaster_white_shroud.astype(np.float32)

    # -----------------------------------------------------------------------
    # 9. ZONE C4: Officer Tunic (left) & Command Pauldrons (right) [256..512, 0..256]
    # -----------------------------------------------------------------------
    u, v = region_uv(256, 0, 512, 256)
    nb = noise_b[0:256, 256:512]

    # Left half: First Order Officer dark charcoal-olive tunic + silver belt buckle
    col = np.zeros((256, 256, 3), dtype=np.float32)
    col[:, :, 0] = 0.11 + 0.025 * nb
    col[:, :, 1] = 0.125 + 0.025 * nb
    col[:, :, 2] = 0.145 + 0.025 * nb
    # Belt & silver buckle across mid-tunic
    belt = (u < 0.48) & (v > 0.42) & (v < 0.52)
    buckle = (u > 0.18) & (u < 0.30) & (v > 0.43) & (v < 0.51)
    rank_bar = (u > 0.10) & (u < 0.22) & (v > 0.72) & (v < 0.80)
    col[belt] = np.array([0.05, 0.05, 0.06], dtype=np.float32)
    col[buckle] = np.array([0.78, 0.82, 0.86], dtype=np.float32)
    col[rank_bar] = np.array([0.82, 0.14, 0.16], dtype=np.float32)

    # Right-top: Crimson Commander Pauldron (u >= 0.50, v >= 0.50)
    stitch = 0.5 + 0.5 * np.sin(u * 64.0 * math.pi)
    p_red = (u >= 0.50) & (v >= 0.50)
    col[p_red] = np.array([0.78, 0.07, 0.09], dtype=np.float32)
    # Right-bottom: Tactical Orange Captain Pauldron (u >= 0.50, v < 0.50)
    p_org = (u >= 0.50) & (v < 0.50)
    col[p_org] = np.array([0.88, 0.38, 0.06], dtype=np.float32)
    # Black trim border on pauldrons
    p_trim = (u >= 0.50) & ((v < 0.06) | ((v > 0.44) & (v < 0.56)) | (v > 0.94))
    col[p_trim] = np.array([0.06, 0.06, 0.07], dtype=np.float32)

    albedo[0:256, 256:512] = col
    rough[0:256, 256:512] = np.where(buckle, 0.18, np.where(p_red | p_org, 0.24, 0.68))
    metal[0:256, 256:512] = np.where(buckle, 0.90, np.where(p_red | p_org, 0.10, 0.08))
    height[0:256, 256:512] = 0.50 + 0.08 * (p_red | p_org).astype(np.float32) * stitch + 0.12 * buckle.astype(np.float32)

    # -----------------------------------------------------------------------
    # 10. ZONE D1: Cool-White Floodlight LED Bank Emitter [512..768, 256..512]
    # -----------------------------------------------------------------------
    u, v = region_uv(512, 256, 768, 512)
    # 4x3 structured reflector lens cells inside dark steel baffle grid
    cu = np.mod(u * 4.0, 1.0) - 0.5
    cv = np.mod(v * 3.0, 1.0) - 0.5
    baffle = (np.abs(cu) > 0.40) | (np.abs(cv) > 0.38) | (u < 0.04) | (u > 0.96) | (v < 0.05) | (v > 0.95)
    cell_r = np.sqrt((cu * 2.2) ** 2 + (cv * 2.3) ** 2)
    glow = np.clip(1.08 - 0.62 * cell_r, 0.25, 1.0) * (~baffle).astype(np.float32)

    col = np.zeros((256, 256, 3), dtype=np.float32)
    col[:, :, 0] = 0.09 + 0.84 * glow
    col[:, :, 1] = 0.11 + 0.86 * glow
    col[:, :, 2] = 0.13 + 0.87 * glow

    em = np.zeros((256, 256, 3), dtype=np.float32)
    em[:, :, 0] = 0.82 * glow
    em[:, :, 1] = 0.93 * glow
    em[:, :, 2] = 1.00 * glow

    albedo[256:512, 512:768] = np.clip(col, 0.0, 1.0)
    emit[256:512, 512:768] = np.clip(em, 0.0, 1.0)
    rough[256:512, 512:768] = np.where(baffle, 0.42, 0.08)
    metal[256:512, 512:768] = np.where(baffle, 0.78, 0.05)
    height[256:512, 512:768] = np.where(baffle, 0.72, 0.36 + 0.18 * glow)

    # -----------------------------------------------------------------------
    # 11. ZONE D2: Crimson Fresnel Red Beacon Emitter [768..1024, 256..512]
    # -----------------------------------------------------------------------
    u, v = region_uv(768, 256, 1024, 512)
    fresnel = 0.5 + 0.5 * np.sin(v * 18.0 * math.pi)
    cage_ring = (np.abs(v - 0.10) < 0.035) | (np.abs(v - 0.90) < 0.035)
    glow_r = np.clip(0.58 + 0.42 * fresnel, 0.0, 1.0) * (~cage_ring).astype(np.float32)

    col = np.zeros((256, 256, 3), dtype=np.float32)
    col[:, :, 0] = 0.10 + 0.90 * glow_r
    col[:, :, 1] = 0.04 + 0.12 * glow_r
    col[:, :, 2] = 0.05 + 0.10 * glow_r

    em = np.zeros((256, 256, 3), dtype=np.float32)
    em[:, :, 0] = 1.00 * glow_r
    em[:, :, 1] = 0.08 * glow_r
    em[:, :, 2] = 0.09 * glow_r

    albedo[256:512, 768:1024] = np.clip(col, 0.0, 1.0)
    emit[256:512, 768:1024] = np.clip(em, 0.0, 1.0)
    rough[256:512, 768:1024] = np.where(cage_ring, 0.45, 0.10)
    metal[256:512, 768:1024] = np.where(cage_ring, 0.80, 0.05)
    height[256:512, 768:1024] = np.where(cage_ring, 0.78, 0.45 + 0.22 * fresnel)

    # -----------------------------------------------------------------------
    # 12. ZONE D3: Tactical Command Holo-Console [512..768, 0..256]
    # -----------------------------------------------------------------------
    u, v = region_uv(512, 0, 768, 256)
    col = np.full((256, 256, 3), np.array([0.04, 0.05, 0.07], dtype=np.float32), dtype=np.float32)
    em = np.zeros((256, 256, 3), dtype=np.float32)

    # Concentric cyan tactical radar on left half
    ru = u - 0.34
    rv = v - 0.58
    rr = np.sqrt(ru * ru + rv * rv)
    rings = ((np.abs(rr - 0.10) < 0.012) | (np.abs(rr - 0.19) < 0.012) | (np.abs(rr - 0.27) < 0.010)) & (rr < 0.285)
    cross = ((np.abs(ru) < 0.008) | (np.abs(rv) < 0.008)) & (rr < 0.275)
    cyan_ui = rings | cross

    # Status bars on right half (amber & red)
    bars_x = (u > 0.68) & (u < 0.90)
    bar_rows = np.mod(v * 14.0, 1.0) > 0.42
    red_bars = bars_x & bar_rows & (v > 0.64) & (v < 0.88)
    amb_bars = bars_x & bar_rows & (v > 0.36) & (v < 0.60)
    # Bottom backlit keypad grid
    key_u = np.mod(u * 12.0, 1.0) > 0.32
    key_v = np.mod(v * 12.0, 1.0) > 0.35
    keypad = (v > 0.08) & (v < 0.24) & (u > 0.10) & (u < 0.90) & key_u & key_v

    col[cyan_ui] = np.array([0.22, 0.82, 1.00], dtype=np.float32)
    em[cyan_ui] = np.array([0.18, 0.78, 1.00], dtype=np.float32)
    col[red_bars] = np.array([1.00, 0.18, 0.20], dtype=np.float32)
    em[red_bars] = np.array([0.95, 0.14, 0.16], dtype=np.float32)
    col[amb_bars] = np.array([1.00, 0.65, 0.15], dtype=np.float32)
    em[amb_bars] = np.array([0.92, 0.56, 0.12], dtype=np.float32)
    col[keypad] = np.array([0.38, 0.78, 0.95], dtype=np.float32)
    em[keypad] = np.array([0.25, 0.55, 0.72], dtype=np.float32)

    bezel = (u < 0.05) | (u > 0.95) | (v < 0.05) | (v > 0.95)
    col[bezel] = np.array([0.16, 0.19, 0.23], dtype=np.float32)
    em[bezel] = 0.0

    albedo[0:256, 512:768] = col
    emit[0:256, 512:768] = em
    rough[0:256, 512:768] = np.where(bezel, 0.42, 0.10)
    metal[0:256, 512:768] = np.where(bezel, 0.75, 0.05)
    height[0:256, 512:768] = np.where(bezel, 0.72, 0.44)

    # -----------------------------------------------------------------------
    # 13. ZONE D4: Heavy Industrial Deck Plinth + Frost [768..1024, 0..256]
    # -----------------------------------------------------------------------
    u, v = region_uv(768, 0, 1024, 256)
    na = noise_a[0:256, 768:1024]
    nb = noise_b[0:256, 768:1024]

    # Raised industrial diamond-plate studs
    d1 = np.abs(np.mod((u + v) * 20.0, 1.0) - 0.5)
    d2 = np.abs(np.mod((u - v) * 20.0, 1.0) - 0.5)
    stud = (d1 < 0.14) & (d2 < 0.28)
    border = (u < 0.07) | (u > 0.93) | (v < 0.07) | (v > 0.93)

    base_p = 0.19 + 0.04 * na + 0.05 * stud.astype(np.float32)
    col = np.stack([base_p * 0.92, base_p * 0.98, base_p * 1.08], axis=-1)
    # Arctic snow-frost accumulation along plinth edges
    edge_dist = np.minimum(np.minimum(u, 1.0 - u), np.minimum(v, 1.0 - v))
    snow_mask = _smoothstep(0.24, 0.02, edge_dist) * _smoothstep(0.35, 0.72, na) * 0.72
    col = col * (1.0 - snow_mask[:, :, None]) + np.array([0.84, 0.89, 0.94], dtype=np.float32) * snow_mask[:, :, None]

    albedo[0:256, 768:1024] = np.clip(col, 0.0, 1.0)
    rough[0:256, 768:1024] = np.clip(0.46 + 0.14 * nb + 0.34 * snow_mask, 0.24, 0.92)
    metal[0:256, 768:1024] = np.clip(0.70 - 0.62 * snow_mask, 0.04, 0.85)
    ao[0:256, 768:1024] = np.where(border, 0.72, 0.88 + 0.12 * stud.astype(np.float32))
    height[0:256, 768:1024] = 0.48 + 0.18 * stud.astype(np.float32) + 0.08 * border.astype(np.float32) + 0.04 * snow_mask

    # Bake subtle cavity AO into albedo so details pop even without AO shader support
    albedo = np.clip(albedo * (0.72 + 0.28 * ao[:, :, None]), 0.0, 1.0)

    # -----------------------------------------------------------------------
    # Compute Tangent-Space Normal Map (OpenGL +Y up) from Heightfield
    # -----------------------------------------------------------------------
    # Central differences with edge clamping
    hp_x = np.roll(height, -1, axis=1)
    hm_x = np.roll(height, 1, axis=1)
    hp_y = np.roll(height, -1, axis=0)
    hm_y = np.roll(height, 1, axis=0)
    strength = 4.2
    dx = (hp_x - hm_x) * strength
    dy = (hp_y - hm_y) * strength
    nx = -dx
    ny = -dy
    nz = np.ones_like(height)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    normal = np.stack(
        [
            0.5 + 0.5 * nx * inv_len,
            0.5 + 0.5 * ny * inv_len,
            0.5 + 0.5 * nz * inv_len,
        ],
        axis=-1,
    )
    normal = np.clip(normal, 0.0, 1.0)

    # ORM map: R = AO, G = Roughness, B = Metallic
    orm = np.stack([np.clip(ao, 0.0, 1.0), np.clip(rough, 0.0, 1.0), np.clip(metal, 0.0, 1.0)], axis=-1)

    def save_and_pack(name, filename, rgb_arr, colorspace):
        rgba = np.ones((S, S, 4), dtype=np.float32)
        rgba[:, :, :3] = rgb_arr
        img = bpy.data.images.new(name=name, width=S, height=S, alpha=False, float_buffer=False)
        img.colorspace_settings.name = colorspace
        img.pixels.foreach_set(rgba.ravel())
        out_path = os.path.join(tex_dir, filename)
        img.filepath_raw = out_path
        img.file_format = "PNG"
        img.save()
        img.pack()
        return img, out_path

    img_albedo, p_alb = save_and_pack("SK_Garrison_Albedo", "albedo.png", albedo, "sRGB")
    img_normal, p_nrm = save_and_pack("SK_Garrison_Normal", "normal.png", normal, "Non-Color")
    img_orm, p_orm = save_and_pack("SK_Garrison_ORM", "orm.png", orm, "Non-Color")
    img_emit, p_emi = save_and_pack("SK_Garrison_Emissive", "emissive.png", emit, "sRGB")

    print("[Agent 12] Saved 1K PBR textures to:", tex_dir)
    print("  -", p_alb)
    print("  -", p_nrm)
    print("  -", p_orm)
    print("  -", p_emi)
    return img_albedo, img_normal, img_orm, img_emit


def create_garrison_material(img_albedo, img_normal, img_orm, img_emit):
    mat = bpy.data.materials.new(name="MAT_SK_Rally_Garrison_AAA")
    if mat.node_tree is None and hasattr(mat, "use_nodes"):
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (620, 0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (260, 0)
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.52
    bsdf.inputs["Emission Strength"].default_value = 4.6
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.location = (-360, 320)
    tex_alb.image = img_albedo
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    tex_orm = nt.nodes.new("ShaderNodeTexImage")
    tex_orm.location = (-360, 40)
    tex_orm.image = img_orm
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.location = (-60, 40)
    sep.mode = "RGB"
    nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    tex_nrm = nt.nodes.new("ShaderNodeTexImage")
    tex_nrm.location = (-360, -240)
    tex_nrm.image = img_normal
    nrm_node = nt.nodes.new("ShaderNodeNormalMap")
    nrm_node.location = (-60, -240)
    nrm_node.inputs["Strength"].default_value = 1.0
    nt.links.new(tex_nrm.outputs["Color"], nrm_node.inputs["Color"])
    nt.links.new(nrm_node.outputs["Normal"], bsdf.inputs["Normal"])

    tex_emi = nt.nodes.new("ShaderNodeTexImage")
    tex_emi.location = (-360, -520)
    tex_emi.image = img_emit
    nt.links.new(tex_emi.outputs["Color"], bsdf.inputs["Emission Color"])

    return mat


# ---------------------------------------------------------------------------
# Clean BMesh Geometry Primitives (Outward CCW Winding + Exact Atlas UVs)
# ---------------------------------------------------------------------------
def _xform_mat(origin, yaw=0.0):
    m = Matrix.Translation(Vector(origin))
    if abs(yaw) > 1e-6:
        m = m @ Matrix.Rotation(yaw, 4, "Z")
    return m


def _set_quad_uv(face, uv_layer, uv_box, u_a=0.0, v_a=0.0, u_b=1.0, v_b=1.0):
    u0, v0, u1, v1 = uv_box
    du = u1 - u0
    dv = v1 - v0
    coords = (
        (u0 + du * u_a, v0 + dv * v_a),
        (u0 + du * u_b, v0 + dv * v_a),
        (u0 + du * u_b, v0 + dv * v_b),
        (u0 + du * u_a, v0 + dv * v_b),
    )
    for lp, uv in zip(face.loops, coords):
        lp[uv_layer].uv = uv


def _set_poly_planar_uv(face, uv_layer, uv_box):
    u0, v0, u1, v1 = uv_box
    n = len(face.loops)
    for i, lp in enumerate(face.loops):
        ang = (2.0 * math.pi * i) / max(n, 1)
        uu = u0 + (u1 - u0) * (0.5 + 0.45 * math.cos(ang))
        vv = v0 + (v1 - v0) * (0.5 + 0.45 * math.sin(ang))
        lp[uv_layer].uv = (uu, vv)


def add_loft(
    bm,
    uv_layer,
    rings_pts,
    xform,
    uv_box,
    smooth=False,
    cap_start=True,
    cap_end=True,
    strip_uv_boxes=None,
    cap_start_uv=None,
    cap_end_uv=None,
    side_uv_override=None,
):
    """
    Loft a closed-loop cross section through a list of rings.
    Each ring is a list of N Vector((x,y,z)) ordered CCW around progression axis.
    """
    bm_rings = []
    for ring in rings_pts:
        bm_rings.append([bm.verts.new(xform @ Vector(p)) for p in ring])

    num_rings = len(bm_rings)
    n = len(bm_rings[0])
    num_strips = max(num_rings - 1, 1)

    for k in range(num_rings - 1):
        r0 = bm_rings[k]
        r1 = bm_rings[k + 1]
        va = k / float(num_strips)
        vb = (k + 1) / float(num_strips)
        base_uv = strip_uv_boxes[k] if strip_uv_boxes is not None else uv_box
        for i in range(n):
            j = (i + 1) % n
            try:
                f = bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
            except ValueError:
                continue
            f.smooth = smooth
            if side_uv_override is not None and i in side_uv_override:
                s_box, su_a, su_b = side_uv_override[i]
                _set_quad_uv(f, uv_layer, s_box, su_a, va, su_b, vb)
            else:
                ua = i / float(n)
                ub = (i + 1) / float(n)
                _set_quad_uv(f, uv_layer, base_uv, ua, va, ub, vb)

    if cap_start and n >= 3:
        try:
            f = bm.faces.new(list(reversed(bm_rings[0])))
            f.smooth = False
            _set_poly_planar_uv(f, uv_layer, cap_start_uv or uv_box)
        except ValueError:
            pass

    if cap_end and n >= 3:
        try:
            f = bm.faces.new(bm_rings[-1])
            f.smooth = False
            _set_poly_planar_uv(f, uv_layer, cap_end_uv or uv_box)
        except ValueError:
            pass


def make_rect_ring(cx, cy, z, hx, hy, chamfer=0.0):
    if chamfer <= 1e-5:
        return [
            (cx - hx, cy - hy, z),
            (cx + hx, cy - hy, z),
            (cx + hx, cy + hy, z),
            (cx - hx, cy + hy, z),
        ]
    c = min(chamfer, hx * 0.45, hy * 0.45)
    return [
        (cx - hx + c, cy - hy, z),
        (cx + hx - c, cy - hy, z),
        (cx + hx, cy - hy + c, z),
        (cx + hx, cy + hy - c, z),
        (cx + hx - c, cy + hy, z),
        (cx - hx + c, cy + hy, z),
        (cx - hx, cy + hy - c, z),
        (cx - hx, cy - hy + c, z),
    ]


def make_ellipse_ring(cx, cy, z, rx, ry, segs=8, phase=0.0):
    pts = []
    for i in range(segs):
        a = phase + (2.0 * math.pi * i) / segs
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a), z))
    return pts


def add_chamfer_box(bm, uv_layer, xform, cx, cy, z0, z1, hx, hy, chamfer=0.0, top_taper=1.0, uv_box=UV_STEEL_DARK, top_uv=None, cap_start=True, cap_end=True):
    r0 = make_rect_ring(cx, cy, z0, hx, hy, chamfer)
    r1 = make_rect_ring(cx, cy, z1, hx * top_taper, hy * top_taper, chamfer * top_taper)
    add_loft(bm, uv_layer, [r0, r1], xform, uv_box, smooth=False, cap_start=cap_start, cap_end=cap_end, cap_end_uv=top_uv or uv_box)


def add_oriented_tube(bm, uv_layer, xform, p0, p1, r0, r1, segs=24, uv_box=UV_STEEL_DARK, smooth=True, cap_start=True, cap_end=True, end_uv=None):
    """Add a smooth or faceted cylinder/cone between 3D points p0 and p1."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    axis = v1 - v0
    length = axis.length
    if length < 1e-6:
        return
    t = axis / length
    ref = Vector((0.0, 0.0, 1.0)) if abs(t.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    u_vec = ref.cross(t).normalized()
    v_vec = t.cross(u_vec).normalized()  # u_vec x v_vec = +t

    ring0 = []
    ring1 = []
    for i in range(segs):
        a = (2.0 * math.pi * i) / segs
        ca = math.cos(a)
        sa = math.sin(a)
        ring0.append(v0 + (u_vec * ca + v_vec * sa) * r0)
        ring1.append(v1 + (u_vec * ca + v_vec * sa) * r1)

    add_loft(
        bm,
        uv_layer,
        [ring0, ring1],
        xform,
        uv_box,
        smooth=smooth,
        cap_start=cap_start,
        cap_end=cap_end,
        cap_end_uv=end_uv or uv_box,
    )


def add_oriented_box(bm, uv_layer, xform, p0, p1, half_u, half_v, uv_box=UV_STEEL_DARK, up_hint=(0.0, 0.0, 1.0), taper=1.0, cap_start=True, cap_end=True, front_uv=None):
    """Add an oriented rectangular beam/strut from p0 to p1."""
    v0 = Vector(p0)
    v1 = Vector(p1)
    axis = v1 - v0
    if axis.length < 1e-6:
        return
    t = axis.normalized()
    hint = Vector(up_hint)
    if abs(t.dot(hint)) > 0.96:
        hint = Vector((1.0, 0.0, 0.0))
    u_vec = hint.cross(t).normalized()
    v_vec = t.cross(u_vec).normalized()

    corners = ((-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0))
    ring0 = [v0 + u_vec * (cu * half_u) + v_vec * (cv * half_v) for cu, cv in corners]
    ring1 = [v1 + u_vec * (cu * half_u * taper) + v_vec * (cv * half_v * taper) for cu, cv in corners]
    add_loft(
        bm,
        uv_layer,
        [ring0, ring1],
        xform,
        uv_box,
        smooth=False,
        cap_start=cap_start,
        cap_end=cap_end,
        cap_end_uv=front_uv or uv_box,
    )


# ---------------------------------------------------------------------------
# PILLAR 1: Articulated First Order Stormtroopers, Captains, Officers & Dais
# ---------------------------------------------------------------------------
def add_stormtrooper(bm, uv_layer, origin, yaw=0.0, pauldron_uv=None):
    """
    Articulated First Order Stormtrooper (height ~2.08m, seated cleanly at Z=0.0).
    Faces local +Y.
    """
    xf = _xform_mat(origin, yaw)

    # 1. Two articulated legs (boots with forward toe -> knees -> thighs)
    for sx in (-0.17, 0.17):
        r_boot = [
            (sx - 0.085, -0.082, 0.0),
            (sx + 0.085, -0.082, 0.0),
            (sx + 0.080, 0.160, 0.0),
            (sx - 0.080, 0.160, 0.0),
        ]
        r_knee = [
            (sx - 0.078, -0.078, 0.56),
            (sx + 0.078, -0.078, 0.56),
            (sx + 0.078, 0.098, 0.56),
            (sx - 0.078, 0.098, 0.56),
        ]
        r_hip = [
            (sx - 0.105, -0.098, 1.02),
            (sx + 0.105, -0.098, 1.02),
            (sx + 0.105, 0.105, 1.02),
            (sx - 0.105, 0.105, 1.02),
        ]
        add_loft(bm, uv_layer, [r_boot, r_knee, r_hip], xf, UV_PLASTOID_WHITE, smooth=False, cap_start=False, cap_end=False)

    # 2. Sculpted 6-sided athletic torso with black utility belt + white cuirass
    r_pelvis = make_ellipse_ring(0.0, 0.0, 0.96, 0.235, 0.148, segs=6, phase=math.pi / 6.0)
    r_waist = make_ellipse_ring(0.0, 0.0, 1.13, 0.215, 0.138, segs=6, phase=math.pi / 6.0)
    r_chest = make_ellipse_ring(0.0, 0.015, 1.60, 0.305, 0.185, segs=6, phase=math.pi / 6.0)
    add_loft(
        bm,
        uv_layer,
        [r_pelvis, r_waist, r_chest],
        xf,
        UV_PLASTOID_WHITE,
        smooth=False,
        cap_start=False,
        cap_end=True,
        strip_uv_boxes=[UV_UNDERSUIT, UV_PLASTOID_WHITE],
        cap_end_uv=UV_PLASTOID_WHITE,
    )

    # 3. Articulated bent arms holding F-11D Blaster across chest
    # Left arm
    add_oriented_tube(bm, uv_layer, xf, (-0.30, 0.0, 1.52), (-0.34, 0.10, 1.22), 0.076, 0.062, segs=3, uv_box=UV_PLASTOID_WHITE, smooth=True, cap_start=False, cap_end=False)
    add_oriented_tube(bm, uv_layer, xf, (-0.34, 0.10, 1.22), (-0.12, 0.27, 1.29), 0.060, 0.048, segs=3, uv_box=UV_PLASTOID_WHITE, smooth=True, cap_start=False, cap_end=True)
    # Right arm
    add_oriented_tube(bm, uv_layer, xf, (0.30, 0.0, 1.52), (0.34, 0.10, 1.23), 0.076, 0.062, segs=3, uv_box=UV_PLASTOID_WHITE, smooth=True, cap_start=False, cap_end=False)
    add_oriented_tube(bm, uv_layer, xf, (0.34, 0.10, 1.23), (0.15, 0.26, 1.34), 0.060, 0.048, segs=3, uv_box=UV_PLASTOID_WHITE, smooth=True, cap_start=False, cap_end=True)

    # Optional Commander/Captain Pauldron draped over right shoulder
    if pauldron_uv is not None:
        r_p0 = make_ellipse_ring(0.26, 0.01, 1.51, 0.185, 0.195, segs=6, phase=0.0)
        r_p1 = make_ellipse_ring(0.15, 0.01, 1.65, 0.160, 0.170, segs=6, phase=0.0)
        add_loft(bm, uv_layer, [r_p0, r_p1], xf, pauldron_uv, smooth=True, cap_start=False, cap_end=True)

    # 4. Sculpted 8-sided First Order Stormtrooper Helmet with wrapped black T-visor
    # Phase = pi/8 (22.5 deg) puts panels 0 (22.5..67.5), 1 (67.5..112.5, dead-center +Y),
    # and 2 (112.5..157.5) symmetrically across the front faceplate!
    phase_h = math.pi / 8.0
    r_chin = make_ellipse_ring(0.0, 0.032, 1.65, 0.152, 0.178, segs=8, phase=phase_h)
    r_brow = make_ellipse_ring(0.0, 0.022, 1.88, 0.185, 0.210, segs=8, phase=phase_h)
    r_crown = make_ellipse_ring(0.0, 0.005, 2.10, 0.130, 0.148, segs=8, phase=phase_h)
    visor_override = {
        0: (UV_HELMET_VISOR, 0.00, 0.33),
        1: (UV_HELMET_VISOR, 0.33, 0.67),
        2: (UV_HELMET_VISOR, 0.67, 1.00),
    }
    add_loft(
        bm,
        uv_layer,
        [r_chin, r_brow, r_crown],
        xf,
        UV_PLASTOID_WHITE,
        smooth=True,
        cap_start=False,
        cap_end=True,
        side_uv_override=visor_override,
    )

    # 5. F-11D Blaster Rifle (white shroud + black receiver across chest)
    add_oriented_box(
        bm,
        uv_layer,
        xf,
        (-0.28, 0.27, 1.20),
        (0.38, 0.30, 1.50),
        0.036,
        0.056,
        uv_box=UV_BLASTER,
        taper=0.78,
    )


def add_officer(bm, uv_layer, origin, yaw=0.0):
    """First Order Command Officer in dark greatcoat & peaked kepi cap."""
    xf = _xform_mat(origin, yaw)

    # High glossy black officer boots / lower legs
    for sx in (-0.13, 0.13):
        add_oriented_tube(bm, uv_layer, xf, (sx, 0.02, 0.0), (sx, 0.0, 0.72), 0.068, 0.072, segs=4, uv_box=UV_UNDERSUIT, smooth=False, cap_start=False, cap_end=False)

    # Flared dark First Order greatcoat skirt -> waist -> broad officer tunic
    r_hem = make_ellipse_ring(0.0, 0.0, 0.66, 0.245, 0.175, segs=6, phase=math.pi / 6.0)
    r_waist = make_ellipse_ring(0.0, 0.0, 1.08, 0.185, 0.125, segs=6, phase=math.pi / 6.0)
    r_shld = make_ellipse_ring(0.0, 0.01, 1.56, 0.265, 0.155, segs=6, phase=math.pi / 6.0)
    add_loft(bm, uv_layer, [r_hem, r_waist, r_shld], xf, UV_OFFICER_TUNIC, smooth=False, cap_start=True, cap_end=True)

    # Arms clasped crisply behind back (classic parade-inspection posture)
    for sx in (-1.0, 1.0):
        add_oriented_tube(bm, uv_layer, xf, (sx * 0.26, 0.0, 1.48), (sx * 0.24, -0.09, 1.14), 0.060, 0.048, segs=4, uv_box=UV_OFFICER_TUNIC, smooth=True, cap_start=False, cap_end=False)
        add_oriented_tube(bm, uv_layer, xf, (sx * 0.24, -0.09, 1.14), (sx * 0.04, -0.17, 1.08), 0.046, 0.040, segs=4, uv_box=UV_OFFICER_TUNIC, smooth=True, cap_start=False, cap_end=True)

    # Head + First Order Peaked Officer Kepi Cap
    r_neck = make_ellipse_ring(0.0, 0.01, 1.60, 0.115, 0.130, segs=6, phase=0.0)
    r_head = make_ellipse_ring(0.0, 0.01, 1.84, 0.130, 0.148, segs=6, phase=0.0)
    add_loft(bm, uv_layer, [r_neck, r_head], xf, UV_STEEL_LIGHT, smooth=True, cap_start=False, cap_end=False)

    # Kepi cap crown + sharp forward visor bill
    r_cap0 = make_ellipse_ring(0.0, 0.01, 1.84, 0.145, 0.165, segs=6, phase=0.0)
    r_cap1 = make_ellipse_ring(0.0, 0.02, 2.02, 0.138, 0.155, segs=6, phase=0.0)
    add_loft(bm, uv_layer, [r_cap0, r_cap1], xf, UV_OFFICER_TUNIC, smooth=False, cap_start=False, cap_end=True)
    add_oriented_box(bm, uv_layer, xf, (0.0, 0.12, 1.86), (0.0, 0.26, 1.84), 0.12, 0.018, uv_box=UV_UNDERSUIT, taper=0.72)


def add_officer_dais(bm, uv_layer, origin, yaw=0.0):
    """
    Multi-tiered beveled First Order Command Dais / Podium seated at Z=0.0,
    with side access steps, angled wing parapets, glowing crimson trim strips,
    and cantilevered tactical holo-lectern.
    """
    xf = _xform_mat(origin, yaw)

    # Tier 1 lower beveled armored plinth (Z = 0.0..0.40)
    add_chamfer_box(bm, uv_layer, xf, 0.0, 0.0, 0.0, 0.40, 2.85, 1.75, chamfer=0.42, top_taper=0.95, uv_box=UV_DECK_PLINTH, top_uv=UV_DECK_PLINTH, cap_start=False)
    # Tier 2 upper command platform (Z = 0.40..0.80)
    add_chamfer_box(bm, uv_layer, xf, 0.0, 0.05, 0.40, 0.80, 2.25, 1.35, chamfer=0.34, top_taper=0.96, uv_box=UV_STEEL_DARK, top_uv=UV_DECK_PLINTH, cap_start=False)

    # Rear access stair treads (+Y side)
    add_chamfer_box(bm, uv_layer, xf, 0.0, 1.58, 0.0, 0.26, 0.90, 0.34, chamfer=0.06, uv_box=UV_DECK_PLINTH, cap_start=False)
    add_chamfer_box(bm, uv_layer, xf, 0.0, 1.32, 0.26, 0.54, 0.86, 0.28, chamfer=0.06, uv_box=UV_DECK_PLINTH, cap_start=False)

    # Flanking angular armored wing parapets (-Y front corners)
    for sx in (-1.0, 1.0):
        add_chamfer_box(bm, uv_layer, xf, sx * 1.65, -0.78, 0.80, 1.56, 0.52, 0.24, chamfer=0.08, top_taper=0.84, uv_box=UV_STEEL_DARK, cap_start=False)
        # Glowing crimson tactical status strip inlaid along front parapet face
        add_chamfer_box(bm, uv_layer, xf, sx * 1.65, -1.03, 1.08, 1.24, 0.38, 0.03, chamfer=0.0, uv_box=UV_EMIT_RED)
        # Outer diagonal reinforcement rib
        add_oriented_box(bm, uv_layer, xf, (sx * 2.22, -0.78, 0.40), (sx * 1.98, -0.78, 1.48), 0.14, 0.12, uv_box=UV_STEEL_LIGHT, taper=0.75)

    # Central cantilevered Tactical Command Lectern (-Y front edge, officer stands behind at y=+0.15)
    add_chamfer_box(bm, uv_layer, xf, 0.0, -0.82, 0.80, 1.72, 0.46, 0.30, chamfer=0.08, top_taper=0.82, uv_box=UV_STEEL_DARK, cap_start=False)
    # Angled upper lectern console hood
    add_oriented_box(bm, uv_layer, xf, (0.0, -0.96, 1.64), (0.0, -0.58, 1.96), 0.56, 0.14, uv_box=UV_STEEL_LIGHT, taper=0.92)
    # Glowing cyan/amber tactical holo-console screen facing the officer (+Y, tilted up)
    add_oriented_box(bm, uv_layer, xf, (0.0, -0.74, 1.76), (0.0, -0.55, 1.92), 0.46, 0.03, uv_box=UV_EMIT_CONSOLE)
    # Front crimson emblem accent plate facing troops (-Y)
    add_chamfer_box(bm, uv_layer, xf, 0.0, -1.12, 1.05, 1.52, 0.28, 0.03, chamfer=0.0, uv_box=UV_EMIT_RED)


def add_formation_corner_bollard(bm, uv_layer, origin):
    """Low beveled armored parade deck alignment bollard seated at Z=0.0."""
    xf = _xform_mat(origin, 0.0)
    add_chamfer_box(bm, uv_layer, xf, 0.0, 0.0, 0.0, 0.42, 0.34, 0.34, chamfer=0.0, top_taper=0.72, uv_box=UV_STEEL_DARK, cap_start=False)
    add_chamfer_box(bm, uv_layer, xf, 0.0, 0.0, 0.42, 0.50, 0.20, 0.20, chamfer=0.0, uv_box=UV_EMIT_RED, cap_start=False)


# ---------------------------------------------------------------------------
# PILLAR 2: 8 Towering Crimson First Order Ceremonial Banner Pylons
# ---------------------------------------------------------------------------
def add_banner_pylon(bm, uv_layer, origin, side_sign=1.0, phase_seed=0.0):
    """
    Monumental 17.4m tall First Order Ceremonial Banner Pylon seated at Z=0.0.
    side_sign: -1.0 for left avenue line, +1.0 for right avenue line.
    Banner hangs broadside to the Y-axis so it reads boldly down the parade deck!
    """
    xf = _xform_mat(origin, 0.0)

    # 1. Heavy 2-tiered beveled foundation plinth (Z = 0.0..1.55)
    add_chamfer_box(bm, uv_layer, xf, 0.0, 0.0, 0.0, 0.72, 1.85, 1.45, chamfer=0.36, top_taper=0.92, uv_box=UV_DECK_PLINTH, cap_start=False)
    add_chamfer_box(bm, uv_layer, xf, 0.0, 0.0, 0.72, 1.55, 1.35, 1.05, chamfer=0.26, top_taper=0.86, uv_box=UV_STEEL_DARK, cap_start=False)

    # 4 Diagonal brutalist armored buttress gussets bolting mast to plinth (seated cleanly above Z=0.0)
    for bx, by in ((-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)):
        add_oriented_box(
            bm,
            uv_layer,
            xf,
            (bx * 1.44, by * 1.08, 0.22),
            (bx * 0.56, by * 0.46, 3.10),
            0.22,
            0.20,
            uv_box=UV_STEEL_DARK,
            taper=0.68,
            cap_start=False,
        )

    # 2. Monumental tapered 8-sided chamfered dark-steel central mast (Z = 1.45..15.2)
    r_m0 = make_rect_ring(0.0, 0.0, 1.45, 0.68, 0.56, chamfer=0.16)
    r_m1 = make_rect_ring(0.0, 0.0, 8.20, 0.54, 0.46, chamfer=0.13)
    r_m2 = make_rect_ring(0.0, 0.0, 15.20, 0.42, 0.38, chamfer=0.10)
    add_loft(bm, uv_layer, [r_m0, r_m1, r_m2], xf, UV_STEEL_DARK, smooth=False, cap_start=False, cap_end=True)

    # 3 Heavy horizontal structural collar flanges + crimson side accent strips
    for cz, s in ((4.4, 1.0), (9.0, 0.88), (13.2, 0.78)):
        add_chamfer_box(bm, uv_layer, xf, 0.0, 0.0, cz - 0.24, cz + 0.24, 0.78 * s, 0.66 * s, chamfer=0.0, uv_box=UV_STEEL_LIGHT)

    # Vertical armored side conduit spine on outer face of pylon
    add_chamfer_box(bm, uv_layer, xf, side_sign * 0.62, 0.0, 1.55, 14.0, 0.14, 0.20, chamfer=0.0, top_taper=0.78, uv_box=UV_STEEL_LIGHT, cap_start=False)

    # 3. Cantilevered Banner Crossbar Boom extending completely clear inward over the avenue!
    # Mast spans x in [-0.68..+0.68]; banner hangs cleanly at inward*[0.92..4.22] with zero clipping!
    inward = -side_sign
    bx_center = inward * 2.58
    bar_outer = -inward * 0.72
    bar_inner = inward * 4.48
    bar_x0 = min(bar_outer, bar_inner)
    bar_x1 = max(bar_outer, bar_inner)
    add_oriented_box(bm, uv_layer, xf, (bar_x0, 0.0, 14.25), (bar_x1, 0.0, 14.25), 0.28, 0.24, uv_box=UV_STEEL_DARK, up_hint=(0.0, 0.0, 1.0))
    # Angled Imperial/FO wingtip endcaps on crossbar
    add_oriented_box(bm, uv_layer, xf, (bar_inner, 0.0, 14.25), (bar_inner + inward * 0.56, 0.0, 14.52), 0.24, 0.18, uv_box=UV_STEEL_LIGHT, taper=0.42)
    add_oriented_box(bm, uv_layer, xf, (bar_outer, 0.0, 14.25), (bar_outer - inward * 0.42, 0.0, 14.44), 0.22, 0.16, uv_box=UV_STEEL_LIGHT, taper=0.50)
    # Upper tension tie-rod above crossbar + short inner knee-gusset (100% clear of banner cloth!)
    add_oriented_box(bm, uv_layer, xf, (inward * 0.36, 0.0, 15.32), (inward * 4.05, 0.0, 14.36), 0.10, 0.10, uv_box=UV_STEEL_LIGHT, taper=0.80)
    add_oriented_box(bm, uv_layer, xf, (inward * 0.44, 0.0, 12.60), (inward * 0.84, 0.0, 14.12), 0.16, 0.16, uv_box=UV_STEEL_DARK, taper=0.82)

    # 4. Double-Sided Rippled Crimson Ceremonial Banner (Z = 3.9..14.0, W = 3.3m, H = 10.1m)
    cols = 4
    rows = 5
    bw = 3.30
    z_bot = 3.90
    z_top = 14.00
    half_thick = 0.025

    def banner_grid(y_sign):
        verts = []
        for r in range(rows + 1):
            vt = r / float(rows)
            z = z_bot + (z_top - z_bot) * vt
            # Pin top tightly to crossbar, gentle arctic wind billow along middle/bottom
            pin = math.sin(vt * math.pi)
            row_v = []
            for c in range(cols + 1):
                ut = c / float(cols)
                x = bx_center + (ut - 0.5) * bw
                wave = 0.24 * pin * math.sin(vt * 4.2 + ut * 2.4 + phase_seed) + 0.07 * math.sin(ut * 3.0 * math.pi)
                y = wave + y_sign * half_thick
                row_v.append(bm.verts.new(xf @ Vector((x, y, z))))
            verts.append(row_v)

        u0, v0, u1, v1 = UV_BANNER
        du = u1 - u0
        dv = v1 - v0
        for r in range(rows):
            va = v0 + dv * (r / float(rows))
            vb = v0 + dv * ((r + 1) / float(rows))
            for c in range(cols):
                ua = u0 + du * (c / float(cols))
                ub = u0 + du * ((c + 1) / float(cols))
                p00 = verts[r][c]
                p10 = verts[r][c + 1]
                p11 = verts[r + 1][c + 1]
                p01 = verts[r + 1][c]
                if y_sign < 0.0:
                    # Front (-Y) face: outward normal -Y
                    f = bm.faces.new((p00, p10, p11, p01))
                    uvs = ((ua, va), (ub, va), (ub, vb), (ua, vb))
                else:
                    # Back (+Y) face: outward normal +Y (mirrored U so emblem reads upright)
                    f = bm.faces.new((p10, p00, p01, p11))
                    uvs = ((ua, va), (ub, va), (ub, vb), (ua, vb))
                f.smooth = True
                for lp, uv in zip(f.loops, uvs):
                    lp[uv_layer].uv = uv

    banner_grid(-1.0)
    banner_grid(+1.0)

    # Weighted dark-steel bottom tension hem bar
    add_oriented_box(bm, uv_layer, xf, (bx_center - bw * 0.53, 0.0, z_bot - 0.08), (bx_center + bw * 0.53, 0.0, z_bot - 0.08), 0.10, 0.10, uv_box=UV_STEEL_DARK)

    # 5. Crowning 24-Segment Smooth Red Fresnel Beacon Lantern + Protective Cage + Spire
    add_chamfer_box(bm, uv_layer, xf, 0.0, 0.0, 15.20, 15.56, 0.50, 0.46, chamfer=0.12, uv_box=UV_STEEL_LIGHT)
    add_oriented_tube(bm, uv_layer, xf, (0.0, 0.0, 15.56), (0.0, 0.0, 16.42), 0.36, 0.34, segs=24, uv_box=UV_EMIT_RED, smooth=True, cap_start=False, cap_end=True, end_uv=UV_STEEL_DARK)
    # 4 vertical protective steel cage bars around beacon
    for a_deg in (45, 135, 225, 315):
        ar = math.radians(a_deg)
        cx = 0.41 * math.cos(ar)
        cy = 0.41 * math.sin(ar)
        add_oriented_box(bm, uv_layer, xf, (cx, cy, 15.52), (cx * 0.94, cy * 0.94, 16.52), 0.045, 0.045, uv_box=UV_STEEL_DARK)
    # Beveled armored cap dome & comm spire
    add_chamfer_box(bm, uv_layer, xf, 0.0, 0.0, 16.42, 16.72, 0.42, 0.42, chamfer=0.12, top_taper=0.58, uv_box=UV_STEEL_DARK)
    add_oriented_tube(bm, uv_layer, xf, (0.0, 0.0, 16.72), (0.0, 0.0, 17.45), 0.075, 0.022, segs=8, uv_box=UV_STEEL_LIGHT, smooth=True, cap_start=False, cap_end=True)


# ---------------------------------------------------------------------------
# PILLAR 3: 4 Armored First Order Snowspeeder Squadrons & Heavy Ordnance Crates
# ---------------------------------------------------------------------------
def add_snowspeeder(bm, uv_layer, origin, yaw=0.0):
    """
    Armored First Order Snowspeeder (LIUV) (~6.6m long x 2.9m wide x 2.15m tall).
    Seated cleanly on armored repulsor landing skids at Z=0.0. Faces local +Y.
    """
    xf = _xform_mat(origin, yaw)

    # 1. Four armored repulsor landing skids grounded cleanly at Z=0.0 + dark belly hull
    for sx in (-0.92, 0.92):
        for sy in (-1.85, 1.45):
            add_chamfer_box(bm, uv_layer, xf, sx, sy, 0.0, 0.24, 0.26, 0.56, chamfer=0.0, top_taper=0.86, uv_box=UV_RUBBER_CHASSIS, cap_start=False, cap_end=False)
    add_chamfer_box(bm, uv_layer, xf, 0.0, -0.10, 0.22, 0.54, 1.08, 2.75, chamfer=0.22, top_taper=1.04, uv_box=UV_RUBBER_CHASSIS)

    # 2. Sculpted Angular Wedge Forward Glacis & Prow Armor (Y = +0.75..+3.35)
    # Build from firewall (+0.85) to nose (+3.35) so progression T = +Y.
    # Around +Y, right-hand CCW: (-X,-Z) -> (-X,+Z) -> (+X,+Z) -> (+X,-Z)
    def prow_ring(y_bot, y_top, hx_bot, hx_top, z_bot, z_top):
        return [
            (-hx_bot, y_bot, z_bot),
            (-hx_top, y_top, z_top),
            (hx_top, y_top, z_top),
            (hx_bot, y_bot, z_bot),
        ]

    r_fire = prow_ring(0.85, 0.85, 1.18, 1.02, 0.44, 1.24)
    r_mid = prow_ring(2.05, 2.05, 1.12, 0.92, 0.40, 1.06)
    r_nose = prow_ring(3.35, 3.12, 0.68, 0.56, 0.38, 0.72)
    add_loft(bm, uv_layer, [r_fire, r_mid, r_nose], xf, UV_STEEL_LIGHT, smooth=False, cap_start=True, cap_end=True, cap_end_uv=UV_STEEL_DARK)

    # Armored front ram bumper & twin recessed cool-white headlights
    add_chamfer_box(bm, uv_layer, xf, 0.0, 3.38, 0.30, 0.54, 0.78, 0.14, chamfer=0.0, uv_box=UV_STEEL_DARK)
    for sx in (-0.54, 0.54):
        add_chamfer_box(bm, uv_layer, xf, sx, 3.22, 0.54, 0.70, 0.16, 0.06, chamfer=0.0, uv_box=UV_EMIT_FLOOD)

    # 3. Side Armored Repulsor Sponsons & Swept Stabilizer Wings
    for sx in (-1.0, 1.0):
        # Main side armor cheek wall running along cockpit & engine bay
        add_chamfer_box(bm, uv_layer, xf, sx * 1.14, -0.55, 0.48, 1.28, 0.24, 1.85, chamfer=0.0, top_taper=0.88, uv_box=UV_STEEL_LIGHT, cap_start=False)
        # Outer swept repulsor stabilizer fin
        add_oriented_box(bm, uv_layer, xf, (sx * 1.24, 0.35, 0.56), (sx * 1.48, -1.95, 0.62), 0.18, 0.10, uv_box=UV_STEEL_DARK, taper=0.72)
        # Side intake louver pod
        add_chamfer_box(bm, uv_layer, xf, sx * 1.32, 0.88, 0.52, 0.96, 0.16, 0.54, chamfer=0.0, uv_box=UV_CRATE_TECH)

    # 4. Open Armored Twin-Seat Cockpit Tub, Seats & Glowing Cyan HUD Dashboard
    add_chamfer_box(bm, uv_layer, xf, 0.0, -0.15, 0.50, 0.68, 0.88, 0.98, chamfer=0.0, uv_box=UV_RUBBER_CHASSIS, cap_start=False)
    for sx in (-0.42, 0.42):
        # Sculpted armored crew seat backrest
        add_oriented_box(bm, uv_layer, xf, (sx, -0.82, 0.68), (sx, -0.94, 1.42), 0.28, 0.10, uv_box=UV_RUBBER_CHASSIS, taper=0.86, cap_start=False)
    # Forward slanted cockpit HUD console
    add_oriented_box(bm, uv_layer, xf, (0.0, 0.76, 1.02), (0.0, 0.58, 1.22), 0.68, 0.05, uv_box=UV_EMIT_CONSOLE)

    # 5. Forward Pintle-Mounted FWMB-10 Heavy Repeating Blaster & Armored Gun Shield
    add_oriented_box(bm, uv_layer, xf, (0.0, 1.38, 1.12), (0.0, 1.38, 1.62), 0.08, 0.08, uv_box=UV_STEEL_DARK, cap_start=False)
    # Sloped V-armored gun shield wings
    for sx in (-1.0, 1.0):
        add_oriented_box(bm, uv_layer, xf, (0.0, 1.50, 1.48), (sx * 0.44, 1.30, 1.56), 0.05, 0.24, uv_box=UV_STEEL_DARK)
    # Extended heavy blaster barrel pointing forward (+Y)
    add_oriented_tube(bm, uv_layer, xf, (0.0, 1.05, 1.60), (0.0, 2.72, 1.62), 0.075, 0.042, segs=6, uv_box=UV_RUBBER_CHASSIS, smooth=False)

    # 6. Rear Armored Turbine Engine Block, Roll-Bar Arch & Twin 24-Segment Exhaust Nozzles
    add_chamfer_box(bm, uv_layer, xf, 0.0, -2.18, 0.48, 1.64, 1.12, 1.05, chamfer=0.18, top_taper=0.86, uv_box=UV_STEEL_LIGHT, cap_start=False)
    # Top engine cooling louver deck
    add_chamfer_box(bm, uv_layer, xf, 0.0, -2.18, 1.64, 1.80, 0.84, 0.78, chamfer=0.0, uv_box=UV_CRATE_TECH, cap_start=False)
    # Armored roll-bar arch behind cockpit seats
    for sx in (-1.0, 1.0):
        add_oriented_box(bm, uv_layer, xf, (sx * 0.96, -1.16, 1.24), (sx * 0.76, -1.28, 2.08), 0.11, 0.11, uv_box=UV_STEEL_DARK, cap_start=False)
    add_oriented_box(bm, uv_layer, xf, (-0.80, -1.28, 2.06), (0.80, -1.28, 2.06), 0.11, 0.11, uv_box=UV_STEEL_DARK)
    # Twin 24-segment smooth cylindrical repulsor thruster exhaust nozzles
    for sx in (-0.54, 0.54):
        add_oriented_tube(bm, uv_layer, xf, (sx, -3.12, 1.04), (sx, -3.48, 1.04), 0.30, 0.26, segs=24, uv_box=UV_STEEL_DARK, smooth=True, cap_start=False, cap_end=True, end_uv=UV_EMIT_RED)


def add_ordnance_cluster(bm, uv_layer, origin, yaw=0.0):
    """
    Armored First Order Heavy Ordnance & Pressurized Fuel Canister Logistics Bay
    seated solidly on an industrial steel pallet at Z=0.0.
    """
    xf = _xform_mat(origin, yaw)

    # 1. Heavy beveled industrial logistics deck pallet (Z = 0.0..0.22)
    add_chamfer_box(bm, uv_layer, xf, 0.0, 0.0, 0.0, 0.22, 2.85, 1.85, chamfer=0.22, top_taper=0.97, uv_box=UV_DECK_PLINTH, cap_start=False)

    # 2. Large Heavy Armored Munitions Container (left-rear of pallet) + stacked crate
    def add_heavy_crate(cx, cy, z0, hx, hy, hz, crate_yaw=0.0):
        cxf = xf @ _xform_mat((cx, cy, z0), crate_yaw)
        add_chamfer_box(bm, uv_layer, cxf, 0.0, 0.0, 0.0, hz, hx, hy, chamfer=0.12, uv_box=UV_CRATE_TECH, top_uv=UV_STEEL_LIGHT, cap_start=False)
        # 2 raised dark-steel structural reinforcing band ribs
        for rx in (-hx * 0.52, hx * 0.52):
            add_chamfer_box(bm, uv_layer, cxf, rx, 0.0, 0.02, hz + 0.05, 0.12, hy + 0.06, chamfer=0.0, uv_box=UV_STEEL_DARK, cap_start=False)
        # Small glowing red ordnance status beacon pip on front end
        add_chamfer_box(bm, uv_layer, cxf, 0.0, -hy - 0.02, hz * 0.68, hz * 0.84, 0.16, 0.03, chamfer=0.0, uv_box=UV_EMIT_RED)

    add_heavy_crate(-1.25, 0.55, 0.22, 1.18, 0.64, 1.06, crate_yaw=0.03)
    add_heavy_crate(-1.30, -0.82, 0.22, 1.05, 0.56, 0.88, crate_yaw=-0.05)
    # Stacked upper ordnance case on rear container
    add_heavy_crate(-1.18, 0.52, 1.28, 0.72, 0.44, 0.58, crate_yaw=0.14)

    # 3. Pressurized Tibanna/Ordnance 24-Segment Canister Cradle Rack (right side of pallet)
    # Armored cradle frame feet
    for ry in (-0.98, 0.98):
        add_chamfer_box(bm, uv_layer, xf, 1.22, ry, 0.22, 0.96, 1.18, 0.14, chamfer=0.0, uv_box=UV_STEEL_DARK, cap_start=False)
    # 3 Horizontal 24-segment smooth cylindrical pressure canisters (2 bottom + 1 top)
    # Mapped to UV_STEEL_LIGHT which carries the dark-gunmetal + crimson tactical stripe
    canister_offsets = ((0.64, 0.62), (1.76, 0.62), (1.20, 1.16))
    for cx, cz in canister_offsets:
        add_oriented_tube(bm, uv_layer, xf, (cx, -1.16, cz), (cx, 1.16, cz), 0.29, 0.29, segs=24, uv_box=UV_STEEL_LIGHT, smooth=True, cap_start=True, cap_end=True, end_uv=UV_STEEL_DARK)


# ---------------------------------------------------------------------------
# PILLAR 4: 10 Tall Angled Brutalist Floodlight Stanchions
# ---------------------------------------------------------------------------
def add_floodlight_stanchion(bm, uv_layer, origin, yaw=0.0):
    """
    Tall 14.5m angled First Order perimeter floodlight stanchion seated at Z=0.0.
    Local +Y is the direction the triple-bank floodlights aim!
    """
    xf = _xform_mat(origin, yaw)

    # 1. Heavy beveled deck anchor foundation pad (Z = 0.0..0.95)
    add_chamfer_box(bm, uv_layer, xf, 0.0, 0.0, 0.0, 0.55, 1.45, 1.28, chamfer=0.28, top_taper=0.92, uv_box=UV_DECK_PLINTH, cap_start=False)
    add_chamfer_box(bm, uv_layer, xf, 0.0, -0.05, 0.55, 1.05, 1.02, 0.92, chamfer=0.20, top_taper=0.86, uv_box=UV_STEEL_DARK, cap_start=False)

    # Armored electrical transformer junction box on rear side (-Y) with red indicator
    add_chamfer_box(bm, uv_layer, xf, 0.0, -1.08, 0.55, 1.72, 0.54, 0.38, chamfer=0.0, uv_box=UV_CRATE_TECH, cap_start=False)
    add_chamfer_box(bm, uv_layer, xf, 0.0, -1.47, 1.32, 1.48, 0.30, 0.03, chamfer=0.0, uv_box=UV_EMIT_RED)

    # 2 heavy diagonal front/rear gusset anchor ribs (seated cleanly inside plinth above Z=0.0)
    add_oriented_box(bm, uv_layer, xf, (0.0, 1.10, 0.22), (0.0, 0.32, 2.65), 0.24, 0.20, uv_box=UV_STEEL_DARK, taper=0.72, cap_start=False)
    add_oriented_box(bm, uv_layer, xf, (0.0, -1.02, 0.62), (0.0, -0.58, 3.15), 0.24, 0.20, uv_box=UV_STEEL_DARK, taper=0.72, cap_start=False)

    # 2. Cranked First Order Brutalist Main Girder Mast (sweeps slightly back, then cants forward over deck!)
    p_base = (0.0, 0.0, 0.95)
    p_knee = (0.0, -0.95, 6.20)
    p_top = (0.0, 1.25, 12.85)
    add_oriented_box(bm, uv_layer, xf, p_base, p_knee, 0.44, 0.48, uv_box=UV_STEEL_DARK, taper=0.84, cap_start=False)
    add_oriented_box(bm, uv_layer, xf, p_knee, p_top, 0.38, 0.40, uv_box=UV_STEEL_DARK, taper=0.78)

    # Secondary parallel rear tension spine strut + 2 cross-collar brackets
    add_oriented_box(bm, uv_layer, xf, (0.0, -0.62, 1.05), (0.0, -1.52, 6.20), 0.16, 0.16, uv_box=UV_STEEL_LIGHT, taper=0.85, cap_start=False)
    add_oriented_box(bm, uv_layer, xf, (0.0, -1.52, 6.20), (0.0, 0.56, 12.55), 0.14, 0.14, uv_box=UV_STEEL_LIGHT, taper=0.85)
    # Knee reinforcement collar box
    add_chamfer_box(bm, uv_layer, xf, 0.0, -1.15, 5.85, 6.55, 0.58, 0.72, chamfer=0.0, uv_box=UV_STEEL_LIGHT)
    # Upper collar bracket
    add_chamfer_box(bm, uv_layer, xf, 0.0, 0.25, 9.65, 10.12, 0.50, 0.58, chamfer=0.0, uv_box=UV_STEEL_LIGHT)

    # 3. 24-Segment Smooth Cylindrical Swivel Gimbal Drum & Yoke Arms at top
    add_oriented_tube(bm, uv_layer, xf, (-1.65, 1.25, 13.05), (1.65, 1.25, 13.05), 0.34, 0.34, segs=24, uv_box=UV_STEEL_DARK, smooth=True, cap_start=True, cap_end=True, end_uv=UV_STEEL_LIGHT)
    for sx in (-1.35, 1.35):
        add_oriented_box(bm, uv_layer, xf, (sx * 0.42, 1.15, 12.15), (sx, 1.25, 13.05), 0.14, 0.18, uv_box=UV_STEEL_LIGHT)

    # 4. Triple-Bank Hooded Floodlight Array Head (tilted 28 deg down toward parade deck +Y)
    head_xf = xf @ Matrix.Translation(Vector((0.0, 1.55, 13.35))) @ Matrix.Rotation(math.radians(-28.0), 4, "X")
    # Main heavy armored light-head chassis
    add_chamfer_box(bm, uv_layer, head_xf, 0.0, 0.0, -0.78, 0.78, 2.38, 0.46, chamfer=0.14, uv_box=UV_STEEL_DARK)
    # Protective upper snow/glare overhang visor hood
    add_oriented_box(bm, uv_layer, head_xf, (0.0, 0.28, 0.78), (0.0, 1.12, 0.62), 2.36, 0.09, uv_box=UV_STEEL_LIGHT, up_hint=(0.0, 0.0, 1.0))
    # 3 Rear cooling heat-sink fin plates behind housing (-Y side)
    for fx in (-1.45, 0.0, 1.45):
        add_chamfer_box(bm, uv_layer, head_xf, fx, -0.68, -0.58, 0.58, 0.14, 0.28, chamfer=0.0, uv_box=UV_STEEL_LIGHT)
    # 3 Distinct Recessed High-Intensity Cool-White Floodlight Emitter Banks (+Y face)
    for lx in (-1.48, 0.0, 1.48):
        add_chamfer_box(bm, uv_layer, head_xf, lx, 0.47, -0.58, 0.58, 0.62, 0.04, chamfer=0.0, uv_box=UV_EMIT_FLOOD)
    # Crowning red aircraft-warning beacon on top of stanchion head
    add_chamfer_box(bm, uv_layer, head_xf, 0.0, 0.0, 0.80, 1.10, 0.24, 0.24, chamfer=0.0, top_taper=0.72, uv_box=UV_EMIT_RED, cap_start=False)


# ---------------------------------------------------------------------------
# Full Scene Assembly, Split-Sharp-Normals, Export & EEVEE Re-Import Check
# ---------------------------------------------------------------------------
def build_garrison_mesh(mat):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.verify()

    def count_tris():
        return sum(max(len(f.verts) - 2, 1) for f in bm.faces)

    # -----------------------------------------------------------------------
    # 1. Six Disciplined First Order Stormtrooper Formation Blocks + Officer Dais
    # -----------------------------------------------------------------------
    block_xs = (-33.0, 33.0)
    block_y_starts = (-26.0, -4.0, 18.0)
    t0 = count_tris()
    for b_col, bx in enumerate(block_xs):
        for b_row, by0 in enumerate(block_y_starts):
            # 5 columns x 4 rows = 20 tightly-ranked Stormtroopers facing +Y (Command Citadel)
            for r in range(4):
                ty = by0 + r * 2.10
                for c in range(5):
                    tx = bx + (c - 2.0) * 2.05
                    add_stormtrooper(bm, uv_layer, (tx, ty, 0.0), yaw=0.0, pauldron_uv=None)

            # Squad Captain standing front-center of each formation block
            capt_pauldron = UV_PAULDRON_RED if (b_row == 2) else UV_PAULDRON_ORANGE
            add_stormtrooper(bm, uv_layer, (bx, by0 + 8.6, 0.0), yaw=0.0, pauldron_uv=capt_pauldron)

            # Multi-tiered Officer Dais + First Order Command Officer inspecting block (facing -Y)
            dais_y = by0 + 11.8
            add_officer_dais(bm, uv_layer, (bx, dais_y, 0.0), yaw=0.0)
            add_officer(bm, uv_layer, (bx, dais_y + 0.15, 0.80), yaw=math.pi)

            # 4 Low armored parade deck corner alignment bollards framing each tight troop block
            for cx_off in (-5.6, 5.6):
                for cy_off in (-1.4, 7.8):
                    add_formation_corner_bollard(bm, uv_layer, (bx + cx_off, by0 + cy_off, 0.0))

    tris_p1 = count_tris() - t0
    print("[Agent 12] Pillar 1 (6 Troop Blocks + 6 Dais + 132 Figures): %d tris" % tris_p1)

    # -----------------------------------------------------------------------
    # 2. Eight Towering Crimson Ceremonial Banner Pylons lining the Parade Avenue
    # -----------------------------------------------------------------------
    t0 = count_tris()
    pylon_ys = (-25.0, -5.0, 15.0, 35.0)
    for idx_y, py in enumerate(pylon_ys):
        add_banner_pylon(bm, uv_layer, (-18.0, py, 0.0), side_sign=-1.0, phase_seed=idx_y * 1.1)
        add_banner_pylon(bm, uv_layer, (18.0, py, 0.0), side_sign=+1.0, phase_seed=idx_y * 1.1 + 0.7)
    tris_p2 = count_tris() - t0
    print("[Agent 12] Pillar 2 (8 Towering Crimson Banner Pylons): %d tris" % tris_p2)

    # -----------------------------------------------------------------------
    # 3. Four Armored Snowspeeder Squadrons & Heavy Ordnance Crates (Outer Aprons)
    # -----------------------------------------------------------------------
    t0 = count_tris()
    squadrons = (
        (-63.0, -16.0, -1.0),
        (-63.0, 18.0, -1.0),
        (63.0, -16.0, +1.0),
        (63.0, 18.0, +1.0),
    )
    for sx, sy, sgn in squadrons:
        # 2 First Order Snowspeeders parked in crisp tactical echelon facing slightly inward
        inward_yaw = -sgn * math.radians(16.0)
        add_snowspeeder(bm, uv_layer, (sx - sgn * 3.8, sy + 2.8, 0.0), yaw=inward_yaw)
        add_snowspeeder(bm, uv_layer, (sx + sgn * 3.2, sy + 1.6, 0.0), yaw=inward_yaw)
        # Heavy ordnance crate & 24-segment pressurized canister pallet bay right behind speeders
        add_ordnance_cluster(bm, uv_layer, (sx, sy - 5.4, 0.0), yaw=0.0 if sgn < 0 else math.pi)
    tris_p3 = count_tris() - t0
    print("[Agent 12] Pillar 3 (4 Snowspeeder & Heavy Ordnance Squadrons): %d tris" % tris_p3)

    # -----------------------------------------------------------------------
    # 4. Ten Tall Angled Brutalist Floodlight Stanchions framing Perimeter
    # -----------------------------------------------------------------------
    t0 = count_tris()
    # 4 along Left Perimeter (aimed +X -> yaw = -90 deg)
    for fy in (-26.0, -3.0, 20.0, 42.0):
        add_floodlight_stanchion(bm, uv_layer, (-82.0, fy, 0.0), yaw=-math.pi / 2.0)
    # 4 along Right Perimeter (aimed -X -> yaw = +90 deg)
    for fy in (-26.0, -3.0, 20.0, 42.0):
        add_floodlight_stanchion(bm, uv_layer, (82.0, fy, 0.0), yaw=math.pi / 2.0)
    # 2 flanking Front Apron Approach (aimed inward/+Y toward parade deck, clear of troop blocks)
    add_floodlight_stanchion(bm, uv_layer, (-52.0, -33.5, 0.0), yaw=math.radians(-22.0))
    add_floodlight_stanchion(bm, uv_layer, (52.0, -33.5, 0.0), yaw=math.radians(22.0))
    tris_p4 = count_tris() - t0
    print("[Agent 12] Pillar 4 (10 Tall Angled Floodlight Stanchions): %d tris" % tris_p4)

    # Clamp tiny floating-point Z noise near 0.0 cleanly to Z >= 0.0
    for v in bm.verts:
        if v.co.z < 0.0 and v.co.z > -0.02:
            v.co.z = 0.0

    # Bake crisp hard/smooth shading cleanly into mesh edges (Blender 5.3 safe, no use_auto_smooth)
    bm.normal_update()
    sharp_edges = []
    angle_thresh = math.radians(42.0)
    for e in bm.edges:
        if len(e.link_faces) == 2:
            f0, f1 = e.link_faces[0], e.link_faces[1]
            if (not f0.smooth) or (not f1.smooth):
                sharp_edges.append(e)
            else:
                n0, n1 = f0.normal, f1.normal
                if n0.length > 1e-6 and n1.length > 1e-6:
                    dot = max(-1.0, min(1.0, n0.dot(n1)))
                    if math.acos(dot) > angle_thresh:
                        sharp_edges.append(e)
    if sharp_edges:
        bmesh.ops.split_edges(bm, edges=sharp_edges)

    # Triangulate cleanly for deterministic glTF/Godot triangle count & shading
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    total_tris = len(bm.faces)

    # Compute exact bounding box
    xs = [v.co.x for v in bm.verts]
    ys = [v.co.y for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    print(
        "[Agent 12] Merged Garrison Mesh: %d tris | Bounds X=[%.2f..%.2f], Y=[%.2f..%.2f], Z=[%.4f..%.2f]"
        % (total_tris, min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))
    )

    mesh = bpy.data.meshes.new("SK_Rally_Garrison_AAA_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    mesh.update()

    obj = bpy.data.objects.new("SK_Rally_Garrison_AAA", mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj, total_tris


def export_glb(obj, export_path):
    os.makedirs(os.path.dirname(export_path), exist_ok=True)
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

    # Dynamically filter supported glTF kwargs for Blender 5.3 compatibility
    valid_props = set(bpy.ops.export_scene.gltf.get_rna_type().properties.keys())
    desired = {
        "filepath": export_path,
        "export_format": "GLB",
        "use_selection": True,
        "export_yup": True,
        "export_apply": True,
        "export_normals": True,
        "export_tangents": True,
        "export_materials": "EXPORT",
        "export_image_format": "AUTO",
    }
    kwargs = {k: v for k, v in desired.items() if k in valid_props}
    bpy.ops.export_scene.gltf(**kwargs)
    size_kb = os.path.getsize(export_path) / 1024.0
    print("[Agent 12] Exported GLB: %s (%.1f KB)" % (export_path, size_kb))


def verify_and_render_reimport(glb_path, hero_png, closeup_png):
    """
    Reset Blender to an empty scene, re-import the exported GLB, verify bounds &
    draw-call/triangle metrics, add a temporary snowy durasteel mock deck slab
    matching Agent 3's Rally Platform, and render EEVEE hero & closeup views.
    """
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene

    bpy.ops.import_scene.gltf(filepath=glb_path)

    imported_meshes = [o for o in scene.objects if o.type == "MESH"]
    total_tris = 0
    total_mats = set()
    min_b = Vector((1e9, 1e9, 1e9))
    max_b = Vector((-1e9, -1e9, -1e9))
    for o in imported_meshes:
        deps = bpy.context.evaluated_depsgraph_get()
        eval_o = o.evaluated_get(deps)
        me = eval_o.to_mesh()
        me.calc_loop_triangles()
        total_tris += len(me.loop_triangles)
        for m in me.materials:
            if m is not None:
                total_mats.add(m.name)
        for v in me.vertices:
            wp = o.matrix_world @ v.co
            min_b.x = min(min_b.x, wp.x)
            min_b.y = min(min_b.y, wp.y)
            min_b.z = min(min_b.z, wp.z)
            max_b.x = max(max_b.x, wp.x)
            max_b.y = max(max_b.y, wp.y)
            max_b.z = max(max_b.z, wp.z)
        eval_o.to_mesh_clear()

    print(
        "[Agent 12] RE-IMPORT VERIFY: %d mesh(es), %d material(s), %d tris | Bounds X=[%.2f..%.2f], Y=[%.2f..%.2f], Z=[%.4f..%.2f]"
        % (
            len(imported_meshes),
            len(total_mats),
            total_tris,
            min_b.x,
            max_b.x,
            min_b.y,
            max_b.y,
            min_b.z,
            max_b.z,
        )
    )

    if min_b.x < -90.0 or max_b.x > 90.0 or min_b.y < -38.0 or max_b.y > 52.0:
        raise RuntimeError("Garrison exceeds Agent 3 Rally Platform footprint!")
    if min_b.z < -0.01:
        raise RuntimeError("Garrison dips below Z=0.0! min_z=%.4f" % min_b.z)

    # Add temporary mock Rally Platform deck slab (NOT exported) for presentation render
    bm_deck = bmesh.new()
    bmesh.ops.create_cube(bm_deck, size=1.0)
    for v in bm_deck.verts:
        v.co.x = v.co.x * 180.0
        v.co.y = v.co.y * 90.0 + 7.0  # Y in [-38..+52]
        v.co.z = (v.co.z - 0.5) * 4.0 - 0.01  # Top surface at Z = -0.01
    deck_me = bpy.data.meshes.new("Mock_Rally_Deck")
    bm_deck.to_mesh(deck_me)
    bm_deck.free()
    deck_mat = bpy.data.materials.new("Mock_Deck_Mat")
    if deck_mat.node_tree is None and hasattr(deck_mat, "use_nodes"):
        deck_mat.use_nodes = True
    nt = deck_mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = (0.34, 0.38, 0.43, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.62
        bsdf.inputs["Metallic"].default_value = 0.25
    deck_me.materials.append(deck_mat)
    deck_obj = bpy.data.objects.new("Mock_Rally_Deck", deck_me)
    scene.collection.objects.link(deck_obj)

    # Configure Blender 5.3 EEVEE Render Engine safely
    for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT", "CYCLES"):
        try:
            scene.render.engine = eng
            break
        except Exception:
            pass
    print("[Agent 12] Active render engine:", scene.render.engine)

    if hasattr(scene, "eevee"):
        if hasattr(scene.eevee, "taa_render_samples"):
            scene.eevee.taa_render_samples = 32
        if hasattr(scene.eevee, "use_bloom"):
            scene.eevee.use_bloom = True

    scene.render.image_settings.file_format = "PNG"
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        try:
            scene.view_settings.view_transform = "Filmic"
        except Exception:
            pass
    scene.view_settings.exposure = 0.15

    # Starkiller Base Arctic Overcast Sky World
    world = bpy.data.worlds.new("Starkiller_World")
    scene.world = world
    if world.node_tree is None and hasattr(world, "use_nodes"):
        world.use_nodes = True
    wnt = world.node_tree
    wnt.nodes.clear()
    w_out = wnt.nodes.new("ShaderNodeOutputWorld")
    w_bg = wnt.nodes.new("ShaderNodeBackground")
    w_bg.inputs["Color"].default_value = (0.14, 0.20, 0.30, 1.0)
    w_bg.inputs["Strength"].default_value = 1.15
    wnt.links.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    # Dramatic Low-Angle Arctic Sun + Cool Rim Fill
    sun_data = bpy.data.lights.new(name="Arctic_Sun", type="SUN")
    sun_data.energy = 3.8
    sun_data.color = (0.94, 0.97, 1.0)
    sun_data.angle = math.radians(1.5)
    sun_obj = bpy.data.objects.new("Arctic_Sun", sun_data)
    sun_obj.rotation_euler = Euler((math.radians(62.0), math.radians(14.0), math.radians(-38.0)), "XYZ")
    scene.collection.objects.link(sun_obj)

    fill_data = bpy.data.lights.new(name="Glacial_Rim", type="SUN")
    fill_data.energy = 1.1
    fill_data.color = (0.62, 0.78, 1.0)
    fill_obj = bpy.data.objects.new("Glacial_Rim", fill_data)
    fill_obj.rotation_euler = Euler((math.radians(48.0), math.radians(-10.0), math.radians(140.0)), "XYZ")
    scene.collection.objects.link(fill_obj)

    # Helper to aim camera cleanly
    def render_shot(cam_pos, target_pos, lens_mm, width, height, out_png):
        cam_data = bpy.data.cameras.new("Cam")
        cam_data.lens = lens_mm
        cam_data.clip_start = 0.2
        cam_data.clip_end = 1000.0
        cam_obj = bpy.data.objects.new("Cam", cam_data)
        scene.collection.objects.link(cam_obj)
        cam_obj.location = Vector(cam_pos)
        direction = Vector(target_pos) - Vector(cam_pos)
        cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        scene.camera = cam_obj
        scene.render.resolution_x = width
        scene.render.resolution_y = height
        scene.render.resolution_percentage = 100
        scene.render.filepath = out_png
        os.makedirs(os.path.dirname(out_png), exist_ok=True)
        bpy.ops.render.render(write_still=True)
        print("[Agent 12] Rendered:", out_png)

    # 1. Hero 3/4 Wide Establishing Shot (matches Starkiller Rally reference angle, shows entire 180m deck!)
    render_shot(
        cam_pos=(-98.0, -86.0, 46.0),
        target_pos=(0.0, 6.0, 3.5),
        lens_mm=28.0,
        width=1600,
        height=900,
        out_png=hero_png,
    )

    # 2. Low-Altitude Close-Up Inspection Shot (dense troopers, captain, officer dais, crimson banner, snowspeeder, crates & floodlight)
    render_shot(
        cam_pos=(-49.0, -2.0, 5.8),
        target_pos=(-42.0, -20.0, 2.4),
        lens_mm=24.0,
        width=1280,
        height=720,
        out_png=closeup_png,
    )


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    img_alb, img_nrm, img_orm, img_emi = generate_pbr_atlas(TEX_DIR)
    mat = create_garrison_material(img_alb, img_nrm, img_orm, img_emi)
    obj, total_tris = build_garrison_mesh(mat)
    if total_tris < 18000 or total_tris > 36000:
        print("[Agent 12] WARNING: Triangle count %d outside ideal 20k-35k window!" % total_tris)
    export_glb(obj, EXPORT_GLB)
    verify_and_render_reimport(EXPORT_GLB, HERO_RENDER, CLOSEUP_RENDER)
    print("[Agent 12] ALL DONE SUCCESSFULLY!")


if __name__ == "__main__":
    main()
