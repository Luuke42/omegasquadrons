#!/usr/bin/env python3
"""
BF2 Frostbite Next-Gen VFX Atlas Generator for Omega Squadrons.

Generates two physically inspired RGBA atlases:
  1. assets/vfx/bf2_pyro_8x8.png (2048x2048 = 8x8 = 64 frames, 256x256/cell)
     - Frames  0- 7: Blinding asymmetric turbulent plasma burst + wispy radial shock flames
     - Frames  8-30: High-detail multi-lobe curl-advected cauliflower fireball + roaring fissures
     - Frames 31-63: Expanding sculptural dark charcoal soot + glowing ember veins -> wispy breakup
     Channel packing (linear data):
       R = intense core temperature / plasma heart / molten ember fissures
       G = mid flame / roaring turbulent orange fire detail
       B = dense sculptural charcoal soot density + billowing relief
       A = frothy wispy billowing alpha silhouette with organic holes & zero hard edges

  2. assets/vfx/bf2_smoke_lit_4x4.png (1024x1024 = 4x4 = 16 puffs, 256x256/cell)
     Channel packing (linear data):
       R = billboard-space normal X (0..1, +X right)
       G = billboard-space normal Y (0..1, +Y up in Godot QuadMesh UV space)
       B = internal optical thickness / cavity AO (0..1)
       A = ultra-soft frothy volumetric smoke silhouette alpha (0..1)
"""

import os
import time
import math
import numpy as np
from PIL import Image


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
OUT_DIR = os.path.join(REPO_ROOT, "assets", "vfx")
PYRO_OUT = os.path.join(OUT_DIR, "bf2_pyro_8x8.png")
SMOKE_OUT = os.path.join(OUT_DIR, "bf2_smoke_lit_4x4.png")


def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / np.maximum(edge1 - edge0, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def smootherstep(edge0, edge1, x):
    t = np.clip((x - edge0) / np.maximum(edge1 - edge0, 1e-6), 0.0, 1.0)
    return t * t * t * (t * (t * 6.0 - 15.0) + 10.0)


class PeriodicNoise3D:
    """Fast vectorized 3D periodic value noise + curl + 3D Worley cauliflower fields."""

    def __init__(self, seed=1337, grid_size=64, worley_size=12):
        rng = np.random.default_rng(seed)
        self.gsize = int(grid_size)
        self.val_grid = rng.random((self.gsize, self.gsize, self.gsize), dtype=np.float32)

        # Jittered 3D Voronoi/Worley feature points inside [0.14, 0.86] per cell
        self.wsize = int(worley_size)
        self.wpts = (0.14 + 0.72 * rng.random((self.wsize, self.wsize, self.wsize, 3), dtype=np.float32)).astype(np.float32)

    def sample(self, x, y, z):
        gs = self.gsize
        xi = np.floor(x).astype(np.int32)
        yi = np.floor(y).astype(np.int32)
        zi = np.floor(z).astype(np.int32)

        fx = (x - xi).astype(np.float32)
        fy = (y - yi).astype(np.float32)
        fz = (z - zi).astype(np.float32)

        ux = fx * fx * fx * (fx * (fx * 6.0 - 15.0) + 10.0)
        uy = fy * fy * fy * (fy * (fy * 6.0 - 15.0) + 10.0)
        uz = fz * fz * fz * (fz * (fz * 6.0 - 15.0) + 10.0)

        x0 = xi % gs
        y0 = yi % gs
        z0 = zi % gs
        x1 = (x0 + 1) % gs
        y1 = (y0 + 1) % gs
        z1 = (z0 + 1) % gs

        g = self.val_grid
        c000 = g[x0, y0, z0]
        c100 = g[x1, y0, z0]
        c010 = g[x0, y1, z0]
        c110 = g[x1, y1, z0]
        c001 = g[x0, y0, z1]
        c101 = g[x1, y0, z1]
        c011 = g[x0, y1, z1]
        c111 = g[x1, y1, z1]

        c00 = c000 + (c100 - c000) * ux
        c10 = c010 + (c110 - c010) * ux
        c01 = c001 + (c101 - c001) * ux
        c11 = c011 + (c111 - c011) * ux

        c0 = c00 + (c10 - c00) * uy
        c1 = c01 + (c11 - c01) * uy
        return c0 + (c1 - c0) * uz

    def fbm(self, x, y, z, octaves=5, lacunarity=2.04, gain=0.53):
        val = np.zeros_like(x, dtype=np.float32)
        amp = np.float32(0.5)
        norm = np.float32(0.0)
        cx, cy, cz = x.astype(np.float32, copy=False), y.astype(np.float32, copy=False), z
        # Golden-angle 2D rotation per octave eliminates all grid-axis squareness!
        c_rot = np.float32(0.80)
        s_rot = np.float32(0.60)
        lac = np.float32(lacunarity)
        for o in range(octaves):
            ox = np.float32(o * 7.13)
            oy = np.float32(o * -5.47)
            oz = np.float32(o * 3.89)
            val += amp * self.sample(cx + ox, cy + oy, cz + oz)
            norm += amp
            nx = (cx * c_rot - cy * s_rot) * lac
            ny = (cx * s_rot + cy * c_rot) * lac
            cx, cy = nx, ny
            cz = cz * lac
            amp *= np.float32(gain)
        return val / max(float(norm), 1e-6)

    def billow_fbm(self, x, y, z, octaves=5, lacunarity=2.05, gain=0.52):
        """Turbulent puffy smoke FBM with per-octave rotation (zero axis bias)."""
        val = np.zeros_like(x, dtype=np.float32)
        amp = np.float32(0.5)
        norm = np.float32(0.0)
        cx, cy, cz = x.astype(np.float32, copy=False), y.astype(np.float32, copy=False), z
        c_rot = np.float32(0.76)
        s_rot = np.float32(-0.65)
        lac = np.float32(lacunarity)
        for o in range(octaves):
            ox = np.float32(o * 11.7 + 3.2)
            oy = np.float32(o * -8.3 - 1.9)
            oz = np.float32(o * 4.7 + 2.1)
            n = self.sample(cx + ox, cy + oy, cz + oz)
            b = 1.0 - np.abs(n * 2.0 - 1.0)
            val += amp * b
            norm += amp
            nx = (cx * c_rot - cy * s_rot) * lac
            ny = (cx * s_rot + cy * c_rot) * lac
            cx, cy = nx, ny
            cz = cz * lac
            amp *= np.float32(gain)
        return val / max(float(norm), 1e-6)

    def ridged_fbm(self, x, y, z, octaves=4):
        val = np.zeros_like(x, dtype=np.float32)
        amp = np.float32(0.52)
        norm = np.float32(0.0)
        cx, cy, cz = x.astype(np.float32, copy=False), y.astype(np.float32, copy=False), z
        c_rot = np.float32(0.82)
        s_rot = np.float32(0.57)
        lac = np.float32(2.06)
        for o in range(octaves):
            ox = np.float32(o * 9.31 + 11.2)
            oy = np.float32(o * -6.17 + 4.5)
            oz = np.float32(o * 5.23)
            n = self.sample(cx + ox, cy + oy, cz + oz)
            r = 1.0 - np.abs(n * 2.0 - 1.0)
            r = r * r
            val += amp * r
            norm += amp
            nx = (cx * c_rot - cy * s_rot) * lac
            ny = (cx * s_rot + cy * c_rot) * lac
            cx, cy = nx, ny
            cz = cz * lac
            amp *= np.float32(0.50)
        return val / max(float(norm), 1e-6)

    def curl_2d(self, x, y, z, eps=0.055):
        """Divergence-free 2D curl velocity from 2-octave 3D scalar potential."""
        e = np.float32(eps)
        p_yp = self.fbm(x, y + e, z, octaves=2)
        p_ym = self.fbm(x, y - e, z, octaves=2)
        p_xp = self.fbm(x + e, y, z, octaves=2)
        p_xm = self.fbm(x - e, y, z, octaves=2)
        inv_2e = np.float32(0.5 / eps)
        ux = (p_yp - p_ym) * inv_2e
        uy = -(p_xp - p_xm) * inv_2e
        return ux, uy

    def worley_cauliflower(self, x, y, z):
        """
        3D periodic Worley/Voronoi cellular field returning:
          dome  = bulbous cauliflower lobe height (1 at lobe centers, 0 at seams)
          crack = sharp volcanic fissure seam (1 along deep crevices between lobes)
        """
        ws = self.wsize
        xi = np.floor(x).astype(np.int32)
        yi = np.floor(y).astype(np.int32)
        zi = np.floor(z).astype(np.int32)
        fx = (x - xi).astype(np.float32)
        fy = (y - yi).astype(np.float32)
        fz = (z - zi).astype(np.float32)

        d1 = np.full_like(x, 10.0, dtype=np.float32)
        d2 = np.full_like(x, 10.0, dtype=np.float32)
        wpts = self.wpts

        for oz in (-1, 0, 1):
            cz = (zi + oz) % ws
            for oy in (-1, 0, 1):
                cy = (yi + oy) % ws
                for ox in (-1, 0, 1):
                    cx = (xi + ox) % ws
                    pt = wpts[cx, cy, cz]
                    dx = (ox + pt[..., 0]) - fx
                    dy = (oy + pt[..., 1]) - fy
                    dz = (oz + pt[..., 2]) - fz
                    dist2 = dx * dx + dy * dy + dz * dz

                    closer1 = dist2 < d1
                    d2 = np.where(closer1, d1, np.minimum(d2, dist2))
                    d1 = np.where(closer1, dist2, d1)

        f1 = np.sqrt(np.maximum(d1, 0.0))
        f2 = np.sqrt(np.maximum(d2, 0.0))
        dome = np.clip(1.0 - f1 * 1.12, 0.0, 1.0)
        dome = dome * dome * (3.0 - 2.0 * dome)
        edge = np.maximum(f2 - f1, 0.0)
        crack = np.exp(-edge * 7.2)
        return dome, crack


def gaussian_blur_2d(arr, passes=2):
    """Fast separable 3x3 binomial blur passes in pure NumPy."""
    out = arr.astype(np.float32, copy=True)
    for _ in range(passes):
        p = np.pad(out, ((1, 1), (0, 0)), mode="edge")
        out = 0.25 * p[:-2, :] + 0.50 * p[1:-1, :] + 0.25 * p[2:, :]
        p = np.pad(out, ((0, 0), (1, 1)), mode="edge")
        out = 0.25 * p[:, :-2] + 0.50 * p[:, 1:-1] + 0.25 * p[:, 2:]
    return out


def dilate_normals_rgb(r_ch, g_ch, alpha_ch, iters=10):
    """Dilate valid normals into transparent border pixels to avoid mip dark halos."""
    r = r_ch.copy()
    g = g_ch.copy()
    mask = alpha_ch > 0.012
    for _ in range(iters):
        if np.all(mask):
            break
        m_pad = np.pad(mask.astype(np.float32), 1, mode="edge")
        r_pad = np.pad(r * mask, 1, mode="edge")
        g_pad = np.pad(g * mask, 1, mode="edge")
        w_sum = m_pad[:-2, 1:-1] + m_pad[2:, 1:-1] + m_pad[1:-1, :-2] + m_pad[1:-1, 2:]
        r_sum = r_pad[:-2, 1:-1] + r_pad[2:, 1:-1] + r_pad[1:-1, :-2] + r_pad[1:-1, 2:]
        g_sum = g_pad[:-2, 1:-1] + g_pad[2:, 1:-1] + g_pad[1:-1, :-2] + g_pad[1:-1, 2:]
        fill = (~mask) & (w_sum > 0.5)
        if not np.any(fill):
            break
        r[fill] = r_sum[fill] / w_sum[fill]
        g[fill] = g_sum[fill] / w_sum[fill]
        mask[fill] = True
    r[~mask] = 0.5
    g[~mask] = 0.5
    return r, g


def build_pyro_atlas_8x8(out_path):
    """
    Generate 2048x2048 (8x8 = 64 frames, 256x256/cell) Frostbite fluid pyro atlas.
    Fills ~76-88% of cell at maturity with multi-octave frothy cauliflower turbulence,
    organic asymmetric plasma flash (frames 0-7), roaring fissure fireball (frames 8-30),
    and cooling sculptural charcoal soot with molten ember cracks & wispy breakup (31-63).
    """
    t0 = time.time()
    grid = 8
    cell = 256
    atlas = np.zeros((grid * cell, grid * cell, 4), dtype=np.uint8)

    noise = PeriodicNoise3D(seed=42017, grid_size=64, worley_size=12)

    lin = np.linspace(-1.0, 1.0, cell, dtype=np.float32)
    xx, yy = np.meshgrid(lin, lin)
    rr = np.sqrt(xx * xx + yy * yy)

    # Smooth cell border safety guard (strictly 0 before cell edge, generous usable interior!)
    box_d = np.maximum(np.abs(xx), np.abs(yy))
    border_guard = (1.0 - smootherstep(0.80, 0.965, box_d)) * (1.0 - smootherstep(0.84, 0.99, rr))

    # 8 rich asymmetric ballistic fuel lobes filling the 256x256 cell cleanly (~84% maturity diameter!)
    # Tuple: (dir_x, dir_y_img, max_travel, r0, r1, speed_k, hot_bias, buoyancy, delay)
    lobes = [
        (-0.06, -0.18, 0.14, 0.18, 0.56, 4.8, 1.00, 0.12, 0.00),  # Hero dominant central/rising head
        ( 0.80, -0.46, 0.34, 0.13, 0.44, 5.5, 0.96, 0.11, 0.00),  # Upper-right blowout jet
        (-0.82,  0.34, 0.33, 0.14, 0.46, 5.0, 0.90, 0.06, 0.01),  # Lower-left heavy billowing fuel plume
        (-0.56, -0.74, 0.35, 0.12, 0.40, 5.2, 0.88, 0.13, 0.01),  # Upper-left mushroom roll
        ( 0.66,  0.58, 0.30, 0.13, 0.42, 4.6, 0.84, 0.03, 0.02),  # Lower-right thick soot pocket
        ( 0.22, -0.92, 0.39, 0.10, 0.34, 6.4, 1.00, 0.14, 0.00),  # Fast upper plasma blowout
        (-0.16,  0.86, 0.28, 0.11, 0.36, 4.8, 0.82, 0.01, 0.02),  # Lower belly swirl
        ( 0.92,  0.08, 0.36, 0.09, 0.32, 6.0, 0.94, 0.06, 0.01),  # Right turbulent flame tongue
    ]

    # 5 irregular asymmetric flame-jet streaks for violent ignition frames 0-8 (ZERO uniform daisy spokes!)
    # Tuple: (dir_x, dir_y_img, length_mul, half_width, power)
    ignition_jets = [
        ( 0.86, -0.51, 1.08, 0.16, 1.00),
        (-0.78, -0.62, 0.94, 0.17, 0.94),
        (-0.91,  0.41, 1.02, 0.18, 0.96),
        ( 0.28, -0.96, 0.92, 0.14, 0.92),
        ( 0.64,  0.76, 0.86, 0.19, 0.88),
    ]

    total_frames = grid * grid  # 64
    for f in range(total_frames):
        t = np.float32(f / float(total_frames - 1))  # 0.0 .. 1.0
        tf = float(t)

        # Sedov-Taylor rapid initial blast punch + smooth decelerating expansion
        blast_grow = float((1.0 - math.exp(-tf * 5.2)) / (1.0 - math.exp(-5.2)))
        z_time = np.float32(tf * 2.40)

        # Expanding + buoyant fluid coordinates
        inv_scale = np.float32(1.0 / (0.44 + 0.56 * blast_grow))
        buoy_y = np.float32(0.09 * tf * tf)
        base_x = xx * inv_scale
        base_y = (yy + buoy_y) * inv_scale

        # Two-stage divergence-free curl advection for swirling baroclinic cauliflower turbulence
        curl_amp = np.float32(0.10 + 0.26 * math.pow(tf, 0.78))
        ux1, uy1 = noise.curl_2d(base_x * 1.35 + 3.1, base_y * 1.35 - 2.4, z_time * 0.80, eps=0.06)
        mid_x = base_x - ux1 * (curl_amp * 0.52)
        mid_y = base_y - uy1 * (curl_amp * 0.52)
        ux2, uy2 = noise.curl_2d(mid_x * 2.45 - 4.7, mid_y * 2.45 + 5.2, z_time * 1.15 + 1.4, eps=0.05)

        # Subtle outward-curling mushroom vorticity at rim
        swirl_s = np.float32(0.11 * tf * (1.0 - 0.30 * tf))
        tang_x = -yy / np.maximum(rr, 0.08)
        tang_y = xx / np.maximum(rr, 0.08)
        rim_vort = smoothstep(0.20, 0.72, rr) * (1.0 - smoothstep(0.76, 0.98, rr))
        adv_x = base_x - (ux1 * 0.64 + ux2 * 0.36) * curl_amp + tang_x * rim_vort * swirl_s
        adv_y = base_y - (uy1 * 0.64 + uy2 * 0.36) * curl_amp + tang_y * rim_vort * swirl_s

        # High-craft 6-octave frothy pyro turbulence (macro billows + crisp fine smoke micro-curls!)
        fbm_macro = noise.fbm(adv_x * 1.65 + 1.2, adv_y * 1.65 - 0.8, z_time * 0.85, octaves=4)
        billow_hi = noise.billow_fbm(adv_x * 3.10 - 2.8, adv_y * 3.10 + 3.4, z_time * 1.25 + 2.5, octaves=5)
        micro_wisps = noise.fbm(adv_x * 6.80 + 5.1, adv_y * 6.80 - 6.3, z_time * 1.55 + 7.0, octaves=4)
        ridged = noise.ridged_fbm(adv_x * 2.65 + 6.4, adv_y * 2.65 - 4.1, z_time * 1.05 + 2.1, octaves=4)

        # Two-scale domain-warped 3D Worley cauliflower domes & volcanic ember crevices
        wx_w = adv_x + (fbm_macro - 0.5) * 0.55 + (micro_wisps - 0.5) * 0.22
        wy_w = adv_y + (billow_hi - 0.5) * 0.55 - (micro_wisps - 0.5) * 0.22
        dome_lo, crack_lo = noise.worley_cauliflower(wx_w * 2.15 + 2.3, wy_w * 2.15 + 1.7, z_time * 0.72)
        dome_hi, crack_hi = noise.worley_cauliflower(wx_w * 4.45 - 1.9, wy_w * 4.45 + 4.2, z_time * 1.08 + 3.3)

        cauli_dome = np.clip(dome_lo * 0.56 + dome_hi * 0.26 + billow_hi * 0.32, 0.0, 1.0)
        cauli_crack = np.clip(crack_lo * 0.62 + crack_hi * 0.42, 0.0, 1.0)
        fissures = np.clip(cauli_crack * 0.64 + ridged * 0.48, 0.0, 1.0)

        # Asymmetric 8-lobe volumetric cloud mass with frothy billowing perimeter
        lobe_density = np.zeros_like(rr, dtype=np.float32)
        lobe_heat = np.zeros_like(rr, dtype=np.float32)
        for (dx_l, dy_l, max_tr, r0, r1, spd_k, h_bias, buoy_l, delay_l) in lobes:
            lt = max(0.0, (tf - delay_l) / max(1.0 - delay_l, 1e-4))
            if lt <= 0.0 and delay_l > 0.0:
                continue
            prog = (1.0 - math.exp(-lt * spd_k)) / (1.0 - math.exp(-spd_k))
            cx_l = dx_l * max_tr * prog
            cy_l = dy_l * max_tr * prog - buoy_l * (lt ** 1.30)
            rad_l = r0 + (r1 - r0) * (prog ** 0.72)
            # Curl-displace distance query for churning fluid lobes
            px_l = (xx - cx_l) - (ux1 * 0.075 + ux2 * 0.040) * (0.45 + 0.80 * lt)
            py_l = (yy - cy_l) - (uy1 * 0.075 + uy2 * 0.040) * (0.45 + 0.80 * lt)
            d_l = np.sqrt(px_l * px_l + py_l * py_l) / max(rad_l, 0.05)
            # Multi-octave frothy edge displacement (breaks up every circle into rich billowing plumes!)
            edge_turb = (cauli_dome * 0.28 + billow_hi * 0.24 + micro_wisps * 0.24 - 0.36)
            vol_l = np.clip(1.0 - (d_l - edge_turb), 0.0, 1.0)
            vol_l = smootherstep(0.0, 0.92, vol_l)
            lobe_density = np.maximum(lobe_density, vol_l) + 0.20 * np.minimum(lobe_density, vol_l)
            lobe_heat = np.maximum(lobe_heat, vol_l * h_bias)

        lobe_density = np.clip(lobe_density, 0.0, 1.28)

        # ---- PHASE 1 (Frames 0-8): Violent Asymmetric Turbulent Plasma Burst & Wispy Flame Tongues ----
        # NO symmetric sun-spokes or floating circle dots: real turbulent plasma jets!
        flash_env = float(1.0 - smootherstep(0.02, 0.145, tf))
        flash_shape = np.zeros_like(rr, dtype=np.float32)
        if flash_env > 0.001:
            jet_reach = 0.22 + 0.56 * (min(tf / 0.13, 1.0) ** 0.58)
            # Asymmetric jagged plasma core (warped strongly by ridged + micro turbulence!)
            core_warp = 0.62 + 0.76 * (ridged * 0.55 + micro_wisps * 0.45)
            core_r = (0.16 + 0.28 * (min(tf / 0.12, 1.0) ** 0.65)) * core_warp
            flash_core = 1.0 - smootherstep(core_r * 0.22, core_r * 1.12, rr)
            # 5 irregular turbulent flame tongues shooting out into shock wisps
            jets_field = np.zeros_like(rr, dtype=np.float32)
            for (jx, jy, jlen, jwid, jpow) in ignition_jets:
                # Project pixel onto jet ray with turbulent curl bend
                q_x = xx - (ux1 * 0.06 + (micro_wisps - 0.5) * 0.09)
                q_y = yy - (uy1 * 0.06 + (billow_hi - 0.5) * 0.09)
                along = q_x * jx + q_y * jy
                perp = np.abs(-q_x * jy + q_y * jx)
                reach = jet_reach * jlen * (0.76 + 0.48 * ridged)
                taper = np.clip(1.0 - along / np.maximum(reach, 0.05), 0.0, 1.0)
                w_eff = jwid * (0.35 + 0.75 * taper) * (0.65 + 0.65 * micro_wisps)
                jet_v = np.exp(-((perp / np.maximum(w_eff, 0.02)) ** 2))
                jet_v *= smoothstep(-0.04, 0.08, along) * smoothstep(0.0, 0.35, taper)
                jet_v *= (0.55 + 0.75 * ridged) * jpow
                jets_field = np.maximum(jets_field, jet_v)
            flash_shape = np.clip(np.maximum(flash_core, jets_field * 0.88) * flash_env, 0.0, 1.0)

        # ---- FROTHY VOLUMETRIC ALPHA SILHOUETTE (Zero waxy edges! Organic breakup in frames 40-63!) ----
        froth = np.clip(billow_hi * 0.44 + micro_wisps * 0.36 + cauli_dome * 0.34, 0.0, 1.15)
        cloud_mass = np.clip(lobe_density * (0.48 + 0.74 * froth), 0.0, 1.38)

        # Progressive late-stage breakup: internal pockets tear open & outer wisps drift apart smoothly
        erode_prog = float(smoothstep(0.42, 0.99, tf))
        erode_field = fbm_macro * 0.44 + billow_hi * 0.30 + micro_wisps * 0.34
        hole_cut = float(smoothstep(0.52, 0.96, tf)) * (1.0 - fbm_macro) * 0.38
        erode_lo = 0.04 + erode_prog * 0.78
        erode_hi = erode_lo + 0.30
        erode_mask = smootherstep(erode_lo, erode_hi, cloud_mass * 0.56 + erode_field * 0.60 - hole_cut)

        # Wide feathery volumetric falloff (real smoke has soft frothy edges, dense core!)
        dense_body = smootherstep(0.14, 0.76, cloud_mass)
        feathery_rim = smootherstep(0.04, 0.48, cloud_mass) * smoothstep(0.30, 0.80, micro_wisps * 0.65 + billow_hi * 0.35) * 0.46
        base_alpha = np.clip(dense_body * 0.94 + feathery_rim, 0.0, 0.98) * erode_mask

        # Smooth fade right down to frame 63 (keeps rich delicate smoke wisps through frame 61!)
        end_fade = float(1.0 - smootherstep(0.80, 1.00, tf))
        alpha = np.maximum(base_alpha * end_fade, flash_shape * (0.98 if f <= 5 else 0.78))
        if f >= 61:
            alpha *= float((63 - f) / 3.0)
        alpha = np.clip(alpha * border_guard, 0.0, 1.0)

        # ---- CHANNEL R: Core Heat / Plasma Heart & Molten Volcanic Ember Veins ----
        core_dist = np.sqrt((xx * 0.92) ** 2 + ((yy + 0.03 * tf) * 0.92) ** 2)
        heart_rad = 0.34 + 0.46 * blast_grow * (1.0 - 0.32 * tf)
        heart_mask = 1.0 - smootherstep(heart_rad * 0.14, heart_rad * 1.08, core_dist)

        heat_decay = float(math.pow(max(0.0, 1.0 - tf * 1.06), 1.42))
        # Outer cauliflower dome tips cool into dark charcoal soot FIRST while deep crevices blaze!
        crust_cool = float(smoothstep(0.08, 0.46, tf)) * (0.46 * cauli_dome + 0.30 * smoothstep(0.28, 0.82, core_dist))

        active_core = (heart_mask * 0.74 + lobe_heat * 0.40) * (0.44 + 0.86 * fissures) * (0.36 + 1.08 * heat_decay)
        active_core = np.clip(active_core - crust_cool * 0.80, 0.0, 1.0)

        # Glowing molten orange-red ember veins cracking through dark soot crust (frames 28-57!)
        ember_env = float(smoothstep(0.22, 0.42, tf) * (1.0 - smootherstep(0.70, 0.94, tf)))
        ember_veins = np.power(np.clip(fissures, 0.0, 1.0), 2.15) * smoothstep(0.22, 0.76, cloud_mass)
        ember_veins *= (0.42 + 0.82 * heart_mask) * ember_env * 1.20

        ch_r = np.maximum(np.maximum(active_core, ember_veins), flash_shape * (1.00 if f <= 6 else 0.78))
        ch_r = np.clip(ch_r * smoothstep(0.015, 0.16, alpha), 0.0, 1.0)

        # ---- CHANNEL G: Mid Flame / Roaring Turbulent Fire Detail ----
        flame_decay = float(math.pow(max(0.0, 1.0 - tf * 1.00), 1.18))
        flame_turb = np.clip(fissures * 0.52 + billow_hi * 0.34 + micro_wisps * 0.24 + (1.0 - cauli_dome) * 0.18, 0.0, 1.18)
        flame_body = lobe_heat * flame_turb * (0.30 + 1.08 * flame_decay)
        flame_cool = float(smoothstep(0.14, 0.60, tf)) * (0.50 * cauli_dome + 0.34 * smoothstep(0.34, 0.88, core_dist))
        flame_body = np.clip(flame_body - flame_cool * 0.86, 0.0, 1.0)
        ch_g = np.maximum(flame_body, ember_veins * 0.60)
        ch_g = np.maximum(ch_g, flash_shape * (0.94 if f <= 6 else 0.68))
        ch_g = np.clip(ch_g * smoothstep(0.015, 0.16, alpha), 0.0, 1.0)

        # ---- CHANNEL B: Dense Sculptural Soot Density + Billowing Relief ----
        soot_grow = float(smoothstep(0.05, 0.34, tf))
        soot_late = float(1.0 - smootherstep(0.86, 1.00, tf))
        top_light_hint = np.clip(0.52 - yy * 0.24 - xx * 0.14, 0.18, 0.88)
        billow_relief = np.clip(cauli_dome * 0.54 + billow_hi * 0.30 + top_light_hint * 0.26, 0.0, 1.0)
        soot_density = smoothstep(0.08, 0.70, cloud_mass) * (0.36 + 0.64 * billow_relief) * soot_grow * soot_late
        soot_density *= (1.0 - flash_shape * 0.82)
        ch_b = np.clip(soot_density * smoothstep(0.015, 0.14, alpha), 0.0, 1.0)

        row = f // grid
        col = f % grid
        y0 = row * cell
        x0 = col * cell
        atlas[y0:y0 + cell, x0:x0 + cell, 0] = np.clip(ch_r * 255.0 + 0.5, 0, 255).astype(np.uint8)
        atlas[y0:y0 + cell, x0:x0 + cell, 1] = np.clip(ch_g * 255.0 + 0.5, 0, 255).astype(np.uint8)
        atlas[y0:y0 + cell, x0:x0 + cell, 2] = np.clip(ch_b * 255.0 + 0.5, 0, 255).astype(np.uint8)
        atlas[y0:y0 + cell, x0:x0 + cell, 3] = np.clip(alpha * 255.0 + 0.5, 0, 255).astype(np.uint8)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    Image.fromarray(atlas, mode="RGBA").save(out_path, optimize=True)
    print("WROTE %s (%dx%d, %.2fs)" % (out_path, atlas.shape[1], atlas.shape[0], time.time() - t0))


def build_smoke_lit_atlas_4x4(out_path):
    """
    Generate 1024x1024 (4x4 = 16 distinct organic billowing smoke clouds, 256x256/cell)
    with directional normals (R=nx, G=ny), internal optical thickness/AO (B),
    and ultra-soft frothy cumulus silhouette alpha (A) filling ~80-86% of each cell!
    """
    t0 = time.time()
    grid = 4
    cell = 256
    atlas = np.zeros((grid * cell, grid * cell, 4), dtype=np.uint8)

    noise = PeriodicNoise3D(seed=91827, grid_size=64, worley_size=12)
    rng = np.random.default_rng(77123)

    lin = np.linspace(-1.0, 1.0, cell, dtype=np.float32)
    xx, yy = np.meshgrid(lin, lin)
    rr = np.sqrt(xx * xx + yy * yy)

    box_d = np.maximum(np.abs(xx), np.abs(yy))
    border_guard = (1.0 - smootherstep(0.76, 0.96, box_d)) * (1.0 - smootherstep(0.80, 0.985, rr))

    for idx in range(grid * grid):
        row = idx // grid
        col = idx % grid

        z_slice = np.float32(idx * 2.37 + 0.75)
        ox_n = np.float32(rng.uniform(-12.0, 12.0))
        oy_n = np.float32(rng.uniform(-12.0, 12.0))

        # Slight wind shear on row 2 for rising diagonal plumes
        if row == 2:
            shear = float(rng.choice([-1.0, 1.0])) * float(rng.uniform(0.16, 0.26))
            sx_q = xx - yy * shear
            sy_q = yy * 0.92
        else:
            sx_q = xx
            sy_q = yy

        # Curl advection for soft swirling cumulus silhouettes
        ux, uy = noise.curl_2d(sx_q * 1.40 + ox_n, sy_q * 1.40 + oy_n, z_slice, eps=0.06)
        curl_k = np.float32(0.14 if row == 0 else (0.18 if row == 1 else (0.20 if row == 2 else 0.25)))
        wx = sx_q - ux * curl_k
        wy = sy_q - uy * curl_k

        # Lush overlapping billowing cumulus sub-lobes filling ~80-86% of each 256x256 cell!
        if idx == 0:
            # Hero default puff (used by breach smoke, walker wreck smoke, & explosions)
            preset_lobes = [
                (-0.03, -0.02, 0.60, 0.58, 1.00),
                ( 0.30, -0.24, 0.44, 0.42, 0.88),
                (-0.32, -0.20, 0.43, 0.44, 0.86),
                ( 0.28,  0.24, 0.42, 0.40, 0.80),
                (-0.28,  0.26, 0.40, 0.38, 0.78),
                ( 0.02, -0.38, 0.38, 0.36, 0.84),
                (-0.38,  0.04, 0.35, 0.36, 0.74),
                ( 0.38,  0.02, 0.34, 0.34, 0.72),
            ]
        else:
            lobe_cnt = 8 if row < 3 else 7
            preset_lobes = []
            preset_lobes.append((
                float(rng.uniform(-0.09, 0.09)),
                float(rng.uniform(-0.09, 0.09)),
                float(rng.uniform(0.52, 0.62)),
                float(rng.uniform(0.50, 0.60)),
                1.00,
            ))
            base_ang = float(rng.uniform(0.0, math.tau))
            for li in range(lobe_cnt - 1):
                ang = base_ang + (li * math.tau / float(lobe_cnt - 1)) + float(rng.uniform(-0.34, 0.34))
                dist = float(rng.uniform(0.26, 0.46))
                lx = math.cos(ang) * dist
                ly = math.sin(ang) * dist
                rx = float(rng.uniform(0.32, 0.46))
                ry = rx * float(rng.uniform(0.84, 1.18))
                wt = float(rng.uniform(0.70, 0.92))
                preset_lobes.append((lx, ly, rx, ry, wt))

        # Smooth polynomial soft-max union of 3D spherical domes
        sum_pow = np.zeros_like(rr, dtype=np.float32)
        for (lx, ly, rx, ry, wt) in preset_lobes:
            dx = (wx - lx) / rx
            dy = (wy - ly) / ry
            d2 = dx * dx + dy * dy
            z_dome = np.sqrt(np.maximum(0.0, 1.0 - d2)) * wt
            sum_pow += np.power(z_dome, 2.5)
        h_macro = np.power(np.maximum(sum_pow, 0.0), 1.0 / 2.5)
        h_macro = np.clip(h_macro / max(float(np.max(h_macro)), 1e-4), 0.0, 1.0)

        # 5-octave frothy cumulus turbulence + Worley cauliflower bumps (crisp micro-detail!)
        dome_lo, crack_lo = noise.worley_cauliflower(wx * 2.20 + ox_n, wy * 2.20 + oy_n, z_slice)
        dome_hi, _ = noise.worley_cauliflower(wx * 4.50 - ox_n * 0.7, wy * 4.50 + oy_n * 0.7, z_slice + 3.1)
        billow_hi = noise.billow_fbm(wx * 2.60 + ox_n + 4.1, wy * 2.60 + oy_n - 2.7, z_slice + 1.5, octaves=5)
        micro_wisp = noise.fbm(wx * 6.20 - ox_n, wy * 6.20 + oy_n, z_slice + 5.2, octaves=4)

        cauli_bump = np.clip(dome_lo * 0.54 + dome_hi * 0.24 + billow_hi * 0.34, 0.0, 1.0)
        frothy_turb = np.clip(billow_hi * 0.56 + micro_wisp * 0.44, 0.0, 1.0)

        # Ultra-soft frothy volumetric alpha (ZERO hard cutouts! Seamless overlap in plumes!)
        if row == 3:
            dens = h_macro * (0.44 + 0.72 * frothy_turb + 0.24 * cauli_bump) - 0.12 * (1.0 - frothy_turb)
            alpha = smootherstep(0.10, 0.82, dens) * 0.84
        else:
            dens = h_macro * (0.50 + 0.44 * cauli_bump + 0.42 * frothy_turb)
            body_a = smootherstep(0.08, 0.74, dens) * (0.94 if row == 0 else 0.90)
            wisp_fringe = smootherstep(0.02, 0.44, h_macro) * smoothstep(0.28, 0.80, frothy_turb) * 0.40
            alpha = np.clip(np.maximum(body_a, wisp_fringe), 0.0, 0.96)

        alpha = np.clip(alpha * border_guard, 0.0, 1.0)

        # Physically grounded 3D billowing heightfield for soft puffy cumulus directional lighting:
        # 72% smooth broad cumulus domes + 28% soft-blurred cauliflower billows (zero clay-carved harshness!)
        h_broad = gaussian_blur_2d(h_macro * border_guard, passes=7)
        h_detail = gaussian_blur_2d((cauli_bump * 0.72 + billow_hi * 0.28) * smoothstep(0.02, 0.40, alpha), passes=3)
        h_total = h_broad * 0.72 + h_detail * 0.28

        # Godot QuadMesh UV.y=0 is TOP (+Y world up):
        #   nx = -dH/dx_img  (+X right)
        #   ny = +dH/dy_img  (+Y up!)
        dy_img, dx_img = np.gradient(h_total)
        slope_gain = np.float32(25.0)
        nx = -dx_img * slope_gain
        ny = +dy_img * slope_gain
        nz = np.ones_like(nx, dtype=np.float32) * np.float32(0.92)
        nlen = np.sqrt(nx * nx + ny * ny + nz * nz)
        nx /= np.maximum(nlen, 1e-5)
        ny /= np.maximum(nlen, 1e-5)

        ch_r = np.clip(nx * 0.5 + 0.5, 0.0, 1.0)
        ch_g = np.clip(ny * 0.5 + 0.5, 0.0, 1.0)
        ch_r, ch_g = dilate_normals_rgb(ch_r, ch_g, alpha, iters=10)

        # Channel B: Internal optical thickness / cavity AO (0..1)
        cavity = np.clip(h_macro * 0.70 + crack_lo * 0.24 * h_macro + (1.0 - cauli_bump) * 0.16 * h_macro, 0.0, 1.0)
        ch_b = np.clip(smootherstep(0.03, 0.88, cavity) * smoothstep(0.01, 0.22, alpha), 0.0, 1.0)

        y0 = row * cell
        x0 = col * cell
        atlas[y0:y0 + cell, x0:x0 + cell, 0] = np.clip(ch_r * 255.0 + 0.5, 0, 255).astype(np.uint8)
        atlas[y0:y0 + cell, x0:x0 + cell, 1] = np.clip(ch_g * 255.0 + 0.5, 0, 255).astype(np.uint8)
        atlas[y0:y0 + cell, x0:x0 + cell, 2] = np.clip(ch_b * 255.0 + 0.5, 0, 255).astype(np.uint8)
        atlas[y0:y0 + cell, x0:x0 + cell, 3] = np.clip(alpha * 255.0 + 0.5, 0, 255).astype(np.uint8)

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    Image.fromarray(atlas, mode="RGBA").save(out_path, optimize=True)
    print("WROTE %s (%dx%d, %.2fs)" % (out_path, atlas.shape[1], atlas.shape[0], time.time() - t0))


def main():
    build_pyro_atlas_8x8(PYRO_OUT)
    build_smoke_lit_atlas_4x4(SMOKE_OUT)
    print("BF2_PYRO_ATLAS_BUILD_COMPLETE")


if __name__ == "__main__":
    main()
