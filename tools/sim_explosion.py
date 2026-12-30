#!/usr/bin/env python3
"""Simulate and bake 6-direction lit volumetric fireballs, looping smoke plumes and ground fire.

Usage:
    python tools/sim_explosion.py --sims fireball,plume,groundfire [--grid 128] [--max-seconds 10200]
    blender --background --factory-startup --python-exit-code 1 --python tools/sim_explosion.py -- \
        --sims fireball,plume,groundfire --grid 128

Outputs per simulation in assets/vfx/:
    sim_<name>_a_8x8.png     2048x2048 RGBA: R=+X (right), G=+Y (top), B=-Z (back/rim), A=opacity
    sim_<name>_b_8x8.png     2048x2048 RGBA: R=-X (left), G=-Y (bottom), B=+Z (front/cam), A=heat
    sim_<name>_flow_8x8.png  1024x1024 RGBA: R=flow_x*0.5+0.5, G=flow_y*0.5+0.5, B=0.5, A=255
    + Godot .import sidecars (without uid/path/dest_files)

Saves atomic solver & frame checkpoints in OMEGA_SCRATCH/sim_explosion every 8 steps so
interrupted or time-capped runs resume cleanly at the exact next step.
Writes relit preview strips to OMEGA_OUT/sim_<name>_preview.png.
Strictly 7-bit ASCII.
"""
import argparse
import json
import math
import os
import shutil
import struct
import sys
import time
import zlib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
VFX_DIR = ROOT / "assets" / "vfx"
SCRATCH = Path(os.environ.get("OMEGA_SCRATCH", os.environ.get("TEMP", "/tmp"))) / "sim_explosion"
OUT_DIR = Path(os.environ.get("OMEGA_OUT", str(SCRATCH / "out")))

FRAMES = 64
TILE = 256
FLOW_TILE = 128
MAX_FILE_BYTES = 39 * 1024 * 1024  # Stay strictly under 40 MB repo limit
MIN_FREE_BYTES = 2 * 1024 * 1024 * 1024  # Require >= 2 GB free disk space
CKPT_INTERVAL = 8

IMPORT_TEMPLATE = """[remap]

importer="texture"
type="CompressedTexture2D"
metadata={{
"imported_formats": ["s3tc_bptc", "etc2_astc"],
"vram_texture": true
}}

[deps]

source_file="res://assets/vfx/{filename}"

[params]

compress/mode=2
compress/high_quality={hq}
compress/high_quality_mode=0
compress/lossy_quality=0.75
compress/uastc_level=0
compress/rdo_quality_loss=0.0
compress/hdr_compression=1
compress/normal_map=0
compress/channel_pack=0
mipmaps/generate=true
mipmaps/limit=-1
mipmaps/preserve_alpha_test_coverage=false
mipmaps/alpha_test_threshold=0.5
roughness/mode=0
roughness/src_normal=""
process/channel_remap/red=0
process/channel_remap/green=1
process/channel_remap/blue=2
process/channel_remap/alpha=3
process/fix_alpha_border=true
process/premult_alpha=false
process/normal_map_invert_y=false
process/hdr_as_srgb=false
process/hdr_clamp_exposure=false
process/size_limit=0
detect_3d/compress_to=1
"""


def fail(msg):
    print("ERROR [sim_explosion]: " + msg, file=sys.stderr, flush=True)
    raise SystemExit(1)


def check_disk_space(path):
    path.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(str(path)).free
    if free < MIN_FREE_BYTES:
        fail("Insufficient free disk space at %s: %.2f GB free (need >= 2.0 GB)" % (path.name, free / 1073741824.0))


def atomic_savez(path, **arrays):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp.npz")
    np.savez_compressed(str(tmp), **arrays)
    os.replace(str(tmp), str(path))


def write_png_rgba(path, arr):
    path.parent.mkdir(parents=True, exist_ok=True)
    if arr.ndim != 3 or arr.shape[2] != 4 or arr.dtype != np.uint8:
        fail("Invalid RGBA array shape/dtype for %s: %s %s" % (path.name, arr.shape, arr.dtype))
    h, w, _ = arr.shape

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    raw = np.concatenate([np.zeros((h, 1), dtype=np.uint8), arr.reshape(h, w * 4)], axis=1).tobytes()
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, level=6)) + chunk(b"IEND", b"")
    if len(png) > MAX_FILE_BYTES:
        fail("PNG %s exceeded 39 MB limit (%.2f MB)" % (path.name, len(png) / 1048576.0))
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(png)
    os.replace(str(tmp), str(path))


def bilinear_resize_2d(img, out_h, out_w):
    in_h, in_w = img.shape[0], img.shape[1]
    if in_h == out_h and in_w == out_w:
        return img.copy()
    y = (np.arange(out_h, dtype=np.float32) + 0.5) * (in_h / float(out_h)) - 0.5
    x = (np.arange(out_w, dtype=np.float32) + 0.5) * (in_w / float(out_w)) - 0.5
    y0 = np.clip(np.floor(y).astype(np.int32), 0, in_h - 1)
    x0 = np.clip(np.floor(x).astype(np.int32), 0, in_w - 1)
    y1 = np.clip(y0 + 1, 0, in_h - 1)
    x1 = np.clip(x0 + 1, 0, in_w - 1)
    wy = (y - y0)[:, None]
    wx = (x - x0)[None, :]
    if img.ndim == 3:
        wy = wy[:, :, None]
        wx = wx[:, :, None]
    top = img[y0[:, None], x0[None, :]] * (1.0 - wx) + img[y0[:, None], x1[None, :]] * wx
    bot = img[y1[:, None], x0[None, :]] * (1.0 - wx) + img[y1[:, None], x1[None, :]] * wx
    return (top * (1.0 - wy) + bot * wy).astype(np.float32)


def smooth_2d(a, passes=2):
    out = a.astype(np.float32, copy=True)
    for _ in range(passes):
        out = (
            out * 0.50
            + (np.roll(out, 1, 0) + np.roll(out, -1, 0) + np.roll(out, 1, 1) + np.roll(out, -1, 1)) * 0.125
        )
    return out


def warp_2d(img, vx, vy):
    h, w = img.shape
    yy, xx = np.meshgrid(np.arange(h, dtype=np.float32), np.arange(w, dtype=np.float32), indexing="ij")
    px = np.clip(xx + vx, 0.0, w - 1.001)
    py = np.clip(yy + vy, 0.0, h - 1.001)
    x0 = np.floor(px).astype(np.int32)
    y0 = np.floor(py).astype(np.int32)
    x1 = np.minimum(x0 + 1, w - 1)
    y1 = np.minimum(y0 + 1, h - 1)
    wx = px - x0
    wy = py - y0
    top = img[y0, x0] * (1.0 - wx) + img[y0, x1] * wx
    bot = img[y1, x0] * (1.0 - wx) + img[y1, x1] * wx
    return (top * (1.0 - wy) + bot * wy).astype(np.float32)


def lk_pass(a, b, win_passes=5, max_step=4.0):
    ix = 0.25 * ((np.roll(a, -1, 1) - np.roll(a, 1, 1)) + (np.roll(b, -1, 1) - np.roll(b, 1, 1)))
    iy = 0.25 * ((np.roll(a, -1, 0) - np.roll(a, 1, 0)) + (np.roll(b, -1, 0) - np.roll(b, 1, 0)))
    it = b - a
    sxx = smooth_2d(ix * ix, win_passes) + 1.5e-4
    syy = smooth_2d(iy * iy, win_passes) + 1.5e-4
    sxy = smooth_2d(ix * iy, win_passes)
    sxt = smooth_2d(ix * it, win_passes)
    syt = smooth_2d(iy * it, win_passes)
    det = sxx * syy - sxy * sxy + 2.0e-5
    vx = np.clip(-(syy * sxt - sxy * syt) / det, -max_step, max_step)
    vy = np.clip(-(sxx * syt - sxy * sxt) / det, -max_step, max_step)
    return vx.astype(np.float32), vy.astype(np.float32)


def compute_optical_flow(img0, img1, max_disp=9.0):
    """2-level coarse-to-fine pyramidal Lucas-Kanade optical flow between two (H, W) float32 frames."""
    h, w = img0.shape
    # Coarse pass at half resolution captures fast fireball expansion cleanly
    c0 = smooth_2d(bilinear_resize_2d(img0, h // 2, w // 2), 2)
    c1 = smooth_2d(bilinear_resize_2d(img1, h // 2, w // 2), 2)
    cvx, cvy = lk_pass(c0, c1, win_passes=4, max_step=max_disp * 0.5)
    vx0 = smooth_2d(bilinear_resize_2d(cvx, h, w) * 2.0, 2)
    vy0 = smooth_2d(bilinear_resize_2d(cvy, h, w) * 2.0, 2)

    # Fine refinement pass on warped frame
    f0 = smooth_2d(img0, 1)
    f1_warped = warp_2d(smooth_2d(img1, 1), vx0, vy0)
    dvx, dvy = lk_pass(f0, f1_warped, win_passes=4, max_step=3.0)
    vx = vx0 + dvx
    vy = vy0 + dvy

    # Suppress flow in empty background & normalize to [-1, 1]
    mask = np.clip((img0 + img1) * 2.4, 0.0, 1.0)
    vx = smooth_2d(np.clip(vx * mask, -max_disp, max_disp), 2) / max_disp
    vy = smooth_2d(np.clip(vy * mask, -max_disp, max_disp), 2) / max_disp
    return vx, vy


# ---------------------------------------------------------------------------
# Pure-NumPy 3D Eulerian Fluid Solver (FFT pressure projection, vorticity
# confinement, thermal buoyancy, advected cauliflower turbulence, 6-axis light)
# ---------------------------------------------------------------------------

class Fluid3D:
    def __init__(self, n, seed=101):
        self.n = n
        self.rng = np.random.default_rng(seed)
        self.dens = np.zeros((n, n, n), dtype=np.float32)
        self.temp = np.zeros((n, n, n), dtype=np.float32)
        self.fuel = np.zeros((n, n, n), dtype=np.float32)
        self.vx = np.zeros((n, n, n), dtype=np.float32)
        self.vy = np.zeros((n, n, n), dtype=np.float32)
        self.vz = np.zeros((n, n, n), dtype=np.float32)

        freq = np.fft.fftfreq(n) * (2.0 * math.pi)
        rfreq = np.fft.rfftfreq(n) * (2.0 * math.pi)
        self.kx = freq[:, None, None].astype(np.float32)
        self.ky = freq[None, :, None].astype(np.float32)
        self.kz = rfreq[None, None, :].astype(np.float32)
        k2 = self.kx * self.kx + self.ky * self.ky + self.kz * self.kz
        self.inv_k2 = np.where(k2 > 1e-10, 1.0 / np.maximum(k2, 1e-10), 0.0).astype(np.float32)

        # Advected 3D cauliflower turbulence scalar (rolls WITH the fluid, zero static texture swim!)
        self.detail_seed = self._make_3d_noise(n, seed + 7)
        self.turb = self.detail_seed.copy()

        g = np.linspace(0.0, 1.0, n, dtype=np.float32)
        self.gx, self.gy, self.gz = np.meshgrid(g, g, g, indexing="ij")
        self.idx = np.arange(n, dtype=np.float32)

    def save_state(self, path, step_i):
        atomic_savez(
            path,
            step_i=np.int32(step_i),
            dens=self.dens,
            temp=self.temp,
            fuel=self.fuel,
            vx=self.vx,
            vy=self.vy,
            vz=self.vz,
            turb=self.turb,
        )

    def load_state(self, path):
        d = np.load(str(path))
        self.dens = d["dens"].astype(np.float32)
        self.temp = d["temp"].astype(np.float32)
        self.fuel = d["fuel"].astype(np.float32)
        self.vx = d["vx"].astype(np.float32)
        self.vy = d["vy"].astype(np.float32)
        self.vz = d["vz"].astype(np.float32)
        self.turb = d["turb"].astype(np.float32)
        return int(d["step_i"])

    def _make_3d_noise(self, n, seed):
        rng = np.random.default_rng(seed)
        white = rng.standard_normal((n, n, n)).astype(np.float32)
        fk = np.fft.rfftn(white)
        k = np.sqrt(self.kx * self.kx + self.ky * self.ky + self.kz * self.kz)
        band = np.exp(-((k - 0.55) ** 2) / 0.16) + 0.58 * np.exp(-((k - 1.30) ** 2) / 0.42)
        band[0, 0, 0] = 0.0
        n3 = np.fft.irfftn(fk * band, s=(n, n, n), axes=(0, 1, 2)).astype(np.float32)
        n3 = (n3 - n3.mean()) / max(float(n3.std()), 1e-5)
        return n3

    def _advect_field(self, field, vx, vy, vz, dt, clamp_edge=True):
        n = self.n
        px = self.idx[:, None, None] - vx * dt
        py = self.idx[None, :, None] - vy * dt
        pz = self.idx[None, None, :] - vz * dt
        if clamp_edge:
            px = np.clip(px, 0.0, n - 1.001)
            py = np.clip(py, 0.0, n - 1.001)
            pz = np.clip(pz, 0.0, n - 1.001)
        else:
            px = np.mod(px, n)
            py = np.mod(py, n)
            pz = np.mod(pz, n)

        x0 = np.floor(px).astype(np.int32)
        y0 = np.floor(py).astype(np.int32)
        z0 = np.floor(pz).astype(np.int32)
        if clamp_edge:
            x0 = np.clip(x0, 0, n - 1)
            y0 = np.clip(y0, 0, n - 1)
            z0 = np.clip(z0, 0, n - 1)
            x1 = np.minimum(x0 + 1, n - 1)
            y1 = np.minimum(y0 + 1, n - 1)
            z1 = np.minimum(z0 + 1, n - 1)
        else:
            x0 = x0 % n
            y0 = y0 % n
            z0 = z0 % n
            x1 = (x0 + 1) % n
            y1 = (y0 + 1) % n
            z1 = (z0 + 1) % n
        wx = px - x0
        wy = py - y0
        wz = pz - z0
        omx = 1.0 - wx
        omy = 1.0 - wy
        omz = 1.0 - wz

        c00 = field[x0, y0, z0] * omx + field[x1, y0, z0] * wx
        c10 = field[x0, y1, z0] * omx + field[x1, y1, z0] * wx
        c01 = field[x0, y0, z1] * omx + field[x1, y0, z1] * wx
        c11 = field[x0, y1, z1] * omx + field[x1, y1, z1] * wx
        c0 = c00 * omy + c10 * wy
        c1 = c01 * omy + c11 * wy
        return (c0 * omz + c1 * wz).astype(np.float32)

    def _project(self):
        fx = np.fft.rfftn(self.vx)
        fy = np.fft.rfftn(self.vy)
        fz = np.fft.rfftn(self.vz)
        dot = (self.kx * fx + self.ky * fy + self.kz * fz) * self.inv_k2
        self.vx = np.fft.irfftn(fx - self.kx * dot, s=(self.n, self.n, self.n), axes=(0, 1, 2)).astype(np.float32)
        self.vy = np.fft.irfftn(fy - self.ky * dot, s=(self.n, self.n, self.n), axes=(0, 1, 2)).astype(np.float32)
        self.vz = np.fft.irfftn(fz - self.kz * dot, s=(self.n, self.n, self.n), axes=(0, 1, 2)).astype(np.float32)

    def _add_vorticity(self, eps, dt):
        wx = 0.5 * ((np.roll(self.vz, -1, 1) - np.roll(self.vz, 1, 1)) - (np.roll(self.vy, -1, 2) - np.roll(self.vy, 1, 2)))
        wy = 0.5 * ((np.roll(self.vx, -1, 2) - np.roll(self.vx, 1, 2)) - (np.roll(self.vz, -1, 0) - np.roll(self.vz, 1, 0)))
        wz = 0.5 * ((np.roll(self.vy, -1, 0) - np.roll(self.vy, 1, 0)) - (np.roll(self.vx, -1, 1) - np.roll(self.vx, 1, 1)))
        mag = np.sqrt(wx * wx + wy * wy + wz * wz + 1e-8)
        nx = 0.5 * (np.roll(mag, -1, 0) - np.roll(mag, 1, 0))
        ny = 0.5 * (np.roll(mag, -1, 1) - np.roll(mag, 1, 1))
        nz = 0.5 * (np.roll(mag, -1, 2) - np.roll(mag, 1, 2))
        nlen = np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
        self.vx += (ny * wz - nz * wy) / nlen * (eps * dt)
        self.vy += (nz * wx - nx * wz) / nlen * (eps * dt)
        self.vz += (nx * wy - ny * wx) / nlen * (eps * dt)

    def check_finite(self, label):
        for name, arr in (("dens", self.dens), ("temp", self.temp), ("vx", self.vx), ("vy", self.vy)):
            if not np.all(np.isfinite(arr)):
                fail("Numerical instability (NaN/Inf) detected in %s at %s" % (name, label))

    def step(self, dt, buoyancy=1.6, vort=2.0, cool=0.14, diss=0.015, drag=0.985, wind_x=0.0):
        self.vy += (self.temp * buoyancy - self.dens * 0.08) * dt
        if abs(wind_x) > 1e-4:
            self.vx += (wind_x - self.vx) * (0.045 * dt)

        self._add_vorticity(vort, dt)
        self._project()

        vx0, vy0, vz0 = self.vx, self.vy, self.vz
        self.vx = self._advect_field(vx0, vx0, vy0, vz0, dt) * drag
        self.vy = self._advect_field(vy0, vx0, vy0, vz0, dt) * drag
        self.vz = self._advect_field(vz0, vx0, vy0, vz0, dt) * drag
        self._project()

        self.dens = np.maximum(0.0, self._advect_field(self.dens, self.vx, self.vy, self.vz, dt) * (1.0 - diss * dt))
        self.temp = np.maximum(0.0, self._advect_field(self.temp, self.vx, self.vy, self.vz, dt) * (1.0 - cool * dt))
        self.fuel = np.maximum(0.0, self._advect_field(self.fuel, self.vx, self.vy, self.vz, dt) * (1.0 - 0.45 * dt))

        # Advect turbulence field WITH the velocity & gently relax toward high-frequency detail seed
        adv_turb = self._advect_field(self.turb, self.vx, self.vy, self.vz, dt, clamp_edge=False)
        self.turb = (adv_turb * 0.94 + self.detail_seed * 0.06).astype(np.float32)

        burn = self.fuel * min(1.0, 1.3 * dt)
        self.temp += burn * 2.2
        self.dens += burn * 0.55
        self.fuel -= burn

        # Smooth perimeter sponge keeps tiles 100% free of hard rectangular box edges
        edge = np.minimum(np.minimum(self.gx, 1.0 - self.gx), np.minimum(self.gz, 1.0 - self.gz))
        vert = np.minimum(self.gy, 1.0 - self.gy)
        sponge = np.clip(np.minimum(edge, vert) / 0.09, 0.0, 1.0)
        self.dens *= sponge
        self.temp *= sponge

    def render_6dir(self, sigma_ext=12.5, sigma_light=8.0, heat_scale=1.0):
        """Render orthographic 6-direction self-shadowed scattering + heat + alpha."""
        n = self.n
        ds = 1.0 / float(n)
        # Carve rolling cauliflower lobes using the advected turbulence field
        cauli = np.clip(0.84 + 0.36 * self.turb, 0.12, 1.42)
        d = np.clip(self.dens * cauli, 0.0, 6.0)
        t = np.clip(self.temp * np.clip(0.88 + 0.28 * self.turb, 0.25, 1.40), 0.0, 5.0)

        k_l = sigma_light * ds
        tau_px = np.cumsum(d[::-1, :, :], axis=0)[::-1, :, :] * k_l  # +X (right)
        tau_nx = np.cumsum(d, axis=0) * k_l                          # -X (left)
        tau_py = np.cumsum(d[:, ::-1, :], axis=1)[:, ::-1, :] * k_l  # +Y (top)
        tau_ny = np.cumsum(d, axis=1) * k_l                          # -Y (bottom)
        tau_pz = np.cumsum(d[:, :, ::-1], axis=2)[:, :, ::-1] * k_l  # +Z (front / camera)
        tau_nz = np.cumsum(d, axis=2) * k_l                          # -Z (back / rim)

        def scatter(tau):
            return 0.72 * np.exp(-tau) + 0.28 * np.exp(-0.25 * tau)

        l_px, l_nx = scatter(tau_px), scatter(tau_nx)
        l_py, l_ny = scatter(tau_py), scatter(tau_ny)
        l_pz, l_nz = scatter(tau_pz), scatter(tau_nz)

        d_f2b = d[:, :, ::-1]
        t_f2b = t[:, :, ::-1]
        alpha_step = 1.0 - np.exp(-d_f2b * sigma_ext * ds)
        trans_before = np.exp(-np.cumsum(d_f2b * sigma_ext * ds, axis=2) + d_f2b * sigma_ext * ds)
        w = trans_before * alpha_step

        def integrate(vol):
            return np.sum(w * vol[:, :, ::-1], axis=2)

        alpha = np.clip(1.0 - np.exp(-np.sum(d * sigma_ext * ds, axis=2)), 0.0, 1.0)
        safe_a = np.maximum(alpha, 1e-4)

        r_a = np.clip(integrate(l_px) / safe_a, 0.0, 1.0)
        g_a = np.clip(integrate(l_py) / safe_a, 0.0, 1.0)
        b_a = np.clip(integrate(l_nz) / safe_a, 0.0, 1.0)

        r_b = np.clip(integrate(l_nx) / safe_a, 0.0, 1.0)
        g_b = np.clip(integrate(l_ny) / safe_a, 0.0, 1.0)
        b_b = np.clip(integrate(l_pz) / safe_a, 0.0, 1.0)

        heat_raw = np.sum(trans_before * np.power(np.clip(t_f2b * heat_scale, 0.0, 3.0), 1.45) * ds * 6.5, axis=2)
        heat = np.clip(1.0 - np.exp(-heat_raw), 0.0, 1.0)

        def to_img(ch):
            return ch[:, ::-1].T

        img_a = np.stack([to_img(r_a), to_img(g_a), to_img(b_a), to_img(alpha)], axis=-1)
        img_b = np.stack([to_img(r_b), to_img(g_b), to_img(b_b), to_img(heat)], axis=-1)
        return bilinear_resize_2d(img_a, TILE, TILE), bilinear_resize_2d(img_b, TILE, TILE)


def inject_sphere(sim, cx, cy, cz, rad, dens_v, temp_v, fuel_v, vel_rad=0.0, vel_up=0.0):
    dx = sim.gx - cx
    dy = sim.gy - cy
    dz = sim.gz - cz
    r = np.sqrt(dx * dx + dy * dy + dz * dz)
    mask = np.clip(1.0 - r / rad, 0.0, 1.0) ** 1.6
    n_mod = np.clip(0.76 + 0.52 * sim.detail_seed, 0.2, 1.6)
    m = mask * n_mod
    sim.dens += m * dens_v
    sim.temp += m * temp_v
    sim.fuel += m * fuel_v
    if abs(vel_rad) > 1e-4:
        inv_r = 1.0 / np.maximum(r, 1e-3)
        sim.vx += dx * inv_r * mask * vel_rad
        sim.vy += dy * inv_r * mask * vel_rad
        sim.vz += dz * inv_r * mask * vel_rad
    if abs(vel_up) > 1e-4:
        sim.vy += mask * vel_up


def load_cached_frames(ckpt_dir):
    frames_a, frames_b = [], []
    for fi in range(FRAMES):
        p = ckpt_dir / ("f%02d.npz" % fi)
        if not p.is_file():
            fail("Missing cached frame %s during reload" % p.name)
        d = np.load(str(p))
        frames_a.append(d["a"])
        frames_b.append(d["b"])
    return frames_a, frames_b


def run_numpy_sim(sim_name, grid_n, start_wall, max_seconds, force=False):
    ckpt_dir = SCRATCH / ("%s_g%d" % (sim_name, grid_n))
    ckpt_dir.mkdir(parents=True, exist_ok=True)
    if not force and all((ckpt_dir / ("f%02d.npz" % i)).is_file() for i in range(FRAMES)):
        print("Reusing 64 completed frames for %s (grid=%d)" % (sim_name, grid_n), flush=True)
        return load_cached_frames(ckpt_dir)

    state_path = ckpt_dir / "solver_state.npz"
    print("Running 3D FFT Eulerian fluid sim (%d^3): %s" % (grid_n, sim_name), flush=True)
    t0 = time.time()

    if sim_name == "fireball":
        sim = Fluid3D(grid_n, seed=701)
        start_step = 0
        if not force and state_path.is_file():
            start_step = sim.load_state(state_path) + 1
            print("  Resuming fireball from frame %d/64" % start_step, flush=True)
        else:
            inject_sphere(sim, 0.50, 0.34, 0.50, 0.14, 1.65, 2.85, 2.25, vel_rad=26.0, vel_up=10.5)
            inject_sphere(sim, 0.43, 0.30, 0.47, 0.10, 1.25, 2.40, 1.80, vel_rad=18.5, vel_up=6.5)
            inject_sphere(sim, 0.57, 0.32, 0.53, 0.10, 1.25, 2.20, 1.65, vel_rad=18.5, vel_up=8.0)

        for fi in range(start_step, FRAMES):
            if time.time() - start_wall > max_seconds:
                sim.save_state(state_path, fi - 1)
                print("TIME_BUDGET_PAUSE: checkpoint saved for %s at frame %d/64. Re-run to resume." % (sim_name, fi), flush=True)
                raise SystemExit(0)
            if fi < 8:
                k = 1.0 - fi / 8.0
                inject_sphere(sim, 0.50, 0.34 + fi * 0.008, 0.50, 0.11, 0.55 * k, 1.45 * k, 0.72 * k, vel_rad=8.0 * k, vel_up=5.0 * k)
            sim.step(dt=0.38, buoyancy=1.75, vort=2.7, cool=0.145, diss=0.012, drag=0.972)
            sim.check_finite("%s frame %d" % (sim_name, fi))
            a_t, b_t = sim.render_6dir(sigma_ext=13.5, sigma_light=8.5, heat_scale=1.15)
            if fi >= 54:
                fade = (63 - fi) / 10.0
                a_t[:, :, 3] *= max(0.0, fade)
                b_t[:, :, 3] *= max(0.0, fade)
            atomic_savez(ckpt_dir / ("f%02d.npz" % fi), a=a_t, b=b_t)
            if (fi + 1) % CKPT_INTERVAL == 0 or fi == FRAMES - 1:
                sim.save_state(state_path, fi)
                print("  %s frame %d/64 (%.1fs)" % (sim_name, fi + 1, time.time() - t0), flush=True)

    elif sim_name in ("plume", "groundfire"):
        is_fire = (sim_name == "groundfire")
        sim = Fluid3D(grid_n, seed=907 if is_fire else 809)
        warmup = 42
        overlap = 16
        total_cap = FRAMES + overlap
        total_steps = warmup + total_cap
        start_step = 0
        if not force and state_path.is_file():
            start_step = sim.load_state(state_path) + 1
            print("  Resuming %s from step %d/%d" % (sim_name, start_step, total_steps), flush=True)

        for step_i in range(start_step, total_steps):
            if time.time() - start_wall > max_seconds:
                sim.save_state(state_path, step_i - 1)
                print("TIME_BUDGET_PAUSE: checkpoint saved for %s at step %d/%d. Re-run to resume." % (sim_name, step_i, total_steps), flush=True)
                raise SystemExit(0)
            ph = step_i * 0.24
            cx = 0.50 + 0.022 * math.sin(ph)
            cz = 0.50 + 0.022 * math.cos(ph * 1.3)
            if is_fire:
                inject_sphere(sim, cx, 0.12, cz, 0.11, 1.15, 2.40, 1.35, vel_rad=2.5, vel_up=15.0)
                inject_sphere(sim, 0.50 - 0.05 * math.cos(ph), 0.11, 0.50 + 0.04 * math.sin(ph), 0.08, 0.78, 1.95, 0.92, vel_up=12.5)
                sim.step(dt=0.34, buoyancy=2.1, vort=2.8, cool=0.22, diss=0.024, drag=0.980, wind_x=1.6)
            else:
                # Narrow dense base, billowing wider upward with natural wind lean (Plan I4)
                inject_sphere(sim, cx, 0.12, cz, 0.085, 1.65, 1.15, 0.20, vel_rad=1.2, vel_up=14.8)
                sim.step(dt=0.36, buoyancy=1.70, vort=2.6, cool=0.25, diss=0.015, drag=0.985, wind_x=3.0)
            sim.check_finite("%s step %d" % (sim_name, step_i))

            if step_i >= warmup:
                ci = step_i - warmup
                a_t, b_t = sim.render_6dir(
                    sigma_ext=13.5 if not is_fire else 11.5,
                    sigma_light=8.2,
                    heat_scale=1.15 if is_fire else 0.78,
                )
                atomic_savez(ckpt_dir / ("raw_%03d.npz" % ci), a=a_t, b=b_t)
            if (step_i + 1) % CKPT_INTERVAL == 0 or step_i == total_steps - 1:
                sim.save_state(state_path, step_i)
                print("  %s step %d/%d (%.1fs)" % (sim_name, step_i + 1, total_steps, time.time() - t0), flush=True)

        # Seamless loop cross-fade over overlap window
        raw_a, raw_b = [], []
        for ci in range(total_cap):
            p = ckpt_dir / ("raw_%03d.npz" % ci)
            if not p.is_file():
                fail("Missing raw capture frame %s for loop blend" % p.name)
            d = np.load(str(p))
            raw_a.append(d["a"])
            raw_b.append(d["b"])

        for fi in range(FRAMES):
            a_t, b_t = raw_a[fi].copy(), raw_b[fi].copy()
            if fi < overlap:
                w_end = (overlap - fi) / float(overlap)
                w_end = 0.5 - 0.5 * math.cos(math.pi * w_end)
                a_t = a_t * (1.0 - w_end) + raw_a[FRAMES + fi] * w_end
                b_t = b_t * (1.0 - w_end) + raw_b[FRAMES + fi] * w_end
            atomic_savez(ckpt_dir / ("f%02d.npz" % fi), a=a_t, b=b_t)

    return load_cached_frames(ckpt_dir)


def pack_and_save(sim_name, frames_a, frames_b, loop=False):
    # Sanity-check frame content before packing so empty/broken sims fail loudly
    peak_alpha = max(float(fa[:, :, 3].max()) for fa in frames_a)
    peak_heat = max(float(fb[:, :, 3].max()) for fb in frames_b)
    if peak_alpha < 0.25:
        fail("Sanity check failed for %s: peak alpha %.3f is too low (< 0.25)" % (sim_name, peak_alpha))
    if sim_name in ("fireball", "groundfire") and peak_heat < 0.25:
        fail("Sanity check failed for %s: peak heat %.3f is too low (< 0.25)" % (sim_name, peak_heat))

    atlas_a = np.empty((8 * TILE, 8 * TILE, 4), dtype=np.uint8)
    atlas_b = np.empty((8 * TILE, 8 * TILE, 4), dtype=np.uint8)
    atlas_flow = np.empty((8 * FLOW_TILE, 8 * FLOW_TILE, 4), dtype=np.uint8)

    gray_small = [
        bilinear_resize_2d(fa[:, :, 3] * 0.70 + fa[:, :, 1] * fa[:, :, 3] * 0.30, FLOW_TILE, FLOW_TILE)
        for fa in frames_a
    ]

    for fi in range(FRAMES):
        r, c = divmod(fi, 8)
        atlas_a[r * TILE:(r + 1) * TILE, c * TILE:(c + 1) * TILE] = np.rint(np.clip(frames_a[fi], 0.0, 1.0) * 255.0).astype(np.uint8)
        atlas_b[r * TILE:(r + 1) * TILE, c * TILE:(c + 1) * TILE] = np.rint(np.clip(frames_b[fi], 0.0, 1.0) * 255.0).astype(np.uint8)

        nxt = (fi + 1) % FRAMES if loop else min(FRAMES - 1, fi + 1)
        vx, vy = compute_optical_flow(gray_small[fi], gray_small[nxt])
        flow_tile = np.stack([
            np.rint(np.clip(vx * 0.5 + 0.5, 0.0, 1.0) * 255.0).astype(np.uint8),
            np.rint(np.clip(vy * 0.5 + 0.5, 0.0, 1.0) * 255.0).astype(np.uint8),
            np.full((FLOW_TILE, FLOW_TILE), 128, dtype=np.uint8),
            np.full((FLOW_TILE, FLOW_TILE), 255, dtype=np.uint8),
        ], axis=-1)
        atlas_flow[r * FLOW_TILE:(r + 1) * FLOW_TILE, c * FLOW_TILE:(c + 1) * FLOW_TILE] = flow_tile

    VFX_DIR.mkdir(parents=True, exist_ok=True)
    name_a = "sim_%s_a_8x8.png" % sim_name
    name_b = "sim_%s_b_8x8.png" % sim_name
    name_f = "sim_%s_flow_8x8.png" % sim_name

    write_png_rgba(VFX_DIR / name_a, atlas_a)
    write_png_rgba(VFX_DIR / name_b, atlas_b)
    write_png_rgba(VFX_DIR / name_f, atlas_flow)

    (VFX_DIR / (name_a + ".import")).write_text(IMPORT_TEMPLATE.format(filename=name_a, hq="true"), encoding="ascii")
    (VFX_DIR / (name_b + ".import")).write_text(IMPORT_TEMPLATE.format(filename=name_b, hq="true"), encoding="ascii")
    (VFX_DIR / (name_f + ".import")).write_text(IMPORT_TEMPLATE.format(filename=name_f, hq="false"), encoding="ascii")

    # Relit contact sheet (8 frames x 2 sun angles: front-top-left daylight & backlit rim night/dusk)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    picks = [2, 8, 16, 24, 34, 44, 52, 60]
    pw = 160
    strip = np.zeros((2 * pw, len(picks) * pw, 4), dtype=np.uint8)
    suns = [
        np.array([-0.65, 0.65, 0.38], dtype=np.float32),
        np.array([0.40, 0.45, -0.80], dtype=np.float32),
    ]
    for row_i, sdir in enumerate(suns):
        sdir = sdir / np.linalg.norm(sdir)
        wp = np.maximum(sdir, 0.0)
        wn = np.maximum(-sdir, 0.0)
        for col_i, fi in enumerate(picks):
            fa = bilinear_resize_2d(frames_a[fi], pw, pw)
            fb = bilinear_resize_2d(frames_b[fi], pw, pw)
            # Energy-conserving squared-axis 6-direction lighting matching shader verbatim!
            lit = (
                (wp[0] ** 2) * fa[:, :, 0] + (wn[0] ** 2) * fb[:, :, 0]
                + (wp[1] ** 2) * fa[:, :, 1] + (wn[1] ** 2) * fb[:, :, 1]
                + (wp[2] ** 2) * fb[:, :, 2] + (wn[2] ** 2) * fa[:, :, 2]
            )
            alpha = fa[:, :, 3]
            heat = fb[:, :, 3]
            smoke_r = 0.06 + 0.56 * lit
            smoke_g = 0.06 + 0.54 * lit
            smoke_b = 0.07 + 0.50 * lit
            fire_r = np.clip(heat * 2.8, 0.0, 2.2)
            fire_g = np.clip(np.power(heat, 1.8) * 1.9, 0.0, 1.6)
            fire_b = np.clip(np.power(heat, 3.2) * 1.1, 0.0, 1.0)
            fw = np.clip((heat - 0.10) * 1.4, 0.0, 1.0)
            fg_r = smoke_r * (1.0 - fw) + fire_r * fw
            fg_g = smoke_g * (1.0 - fw) + fire_g * fw
            fg_b = smoke_b * (1.0 - fw) + fire_b * fw
            bg = (0.48, 0.44, 0.39) if row_i == 0 else (0.14, 0.17, 0.22)
            out_r = fg_r * alpha + bg[0] * (1.0 - alpha)
            out_g = fg_g * alpha + bg[1] * (1.0 - alpha)
            out_b = fg_b * alpha + bg[2] * (1.0 - alpha)
            rgb = np.stack([out_r, out_g, out_b], axis=-1)
            rgb = rgb / (1.0 + rgb * 0.55)
            rgb = np.power(np.clip(rgb, 0.0, 1.0), 1.0 / 2.2)
            rgba = np.concatenate([rgb, np.ones((pw, pw, 1), dtype=np.float32)], axis=-1)
            strip[row_i * pw:(row_i + 1) * pw, col_i * pw:(col_i + 1) * pw] = np.rint(rgba * 255.0).astype(np.uint8)
    write_png_rgba(OUT_DIR / ("sim_%s_preview.png" % sim_name), strip)

    mb = sum((VFX_DIR / n).stat().st_size for n in (name_a, name_b, name_f)) / 1048576.0
    print("  SAVED %s (A+B+flow = %.2f MB, peak_alpha=%.2f, peak_heat=%.2f)" % (sim_name, mb, peak_alpha, peak_heat), flush=True)
    return {"name": sim_name, "mb": round(mb, 2), "peak_alpha": round(peak_alpha, 3), "peak_heat": round(peak_heat, 3)}


def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sims", default="fireball,plume,groundfire", help="Comma-separated: fireball,plume,groundfire")
    p.add_argument("--engine", default="numpy", choices=["numpy", "auto"], help="Simulation backend")
    p.add_argument("--grid", type=int, default=128, help="3D simulation grid resolution (default 128)")
    p.add_argument("--max-seconds", type=int, default=10200, help="Graceful checkpoint wall-clock cap (default 2h50m)")
    p.add_argument("--force", action="store_true", help="Ignore cached frames and re-simulate from step 0")
    args = p.parse_args(argv)

    if args.grid < 32 or args.grid > 256:
        fail("--grid must be between 32 and 256, got %d" % args.grid)

    check_disk_space(SCRATCH)
    check_disk_space(VFX_DIR)
    start_wall = time.time()
    summary = []

    for sim_name in [x.strip() for x in args.sims.split(",") if x.strip()]:
        if sim_name not in ("fireball", "plume", "groundfire"):
            fail("Unknown simulation '%s' (expected fireball, plume, or groundfire)" % sim_name)
        fa, fb = run_numpy_sim(sim_name, args.grid, start_wall, args.max_seconds, force=args.force)
        summary.append(pack_and_save(sim_name, fa, fb, loop=(sim_name != "fireball")))

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "sim_manifest.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="ascii")
    print("ALL SIMS DONE in %.1fs" % (time.time() - start_wall), flush=True)


if __name__ == "__main__":
    main()
