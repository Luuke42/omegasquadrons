#!/usr/bin/env python3
"""
Pre-bake seamless periodic 3D & 2D cloud noise textures ported from
felixpy/tailfin (src/atmosphere/clouds/cloud-noise.ts) for Omega Squadrons.

Outputs (lossless RGBA8 PNG, unpacked into ImageTexture3D at runtime):
  assets/vfx/cloud_shape_64.png    (512x512 = 8x8 slices of 64x64x64 Perlin-Worley)
  assets/vfx/cloud_detail_32.png   (256x128 = 8x4 slices of 32x32x32 curl-warped Worley)
  assets/vfx/cloud_weather_256.png (256x256 seamless domain-warped 2D weather map)

Strictly 7-bit ASCII. Uses only numpy + Python stdlib (zlib, struct).
"""

import os
import struct
import zlib
import numpy as np


def write_rgba_png(path: str, rgba: np.ndarray) -> None:
    """Write an (H, W, 4) uint8 array as a valid RGBA8 PNG using stdlib only."""
    h, w, c = rgba.shape
    assert c == 4 and rgba.dtype == np.uint8
    raw = np.concatenate([np.zeros((h, 1), dtype=np.uint8), rgba.reshape(h, w * 4)], axis=1)
    compressed = zlib.compress(raw.tobytes(), level=6)

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", compressed) + chunk(b"IEND", b"")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)


def mulberry32(seed: int, count: int) -> np.ndarray:
    """Deterministic Mulberry32 PRNG matching Tailfin cloud-noise.ts."""
    out = np.empty(count, dtype=np.float32)
    a = seed & 0xFFFFFFFF
    for i in range(count):
        a = (a + 0x6D2B79F5) & 0xFFFFFFFF
        t = ((a ^ (a >> 15)) * (1 | a)) & 0xFFFFFFFF
        t = (((t + (((t ^ (t >> 7)) * (61 | t)) & 0xFFFFFFFF)) & 0xFFFFFFFF) ^ t) & 0xFFFFFFFF
        val = (t ^ (t >> 14)) & 0xFFFFFFFF
        out[i] = np.float32(val / 4294967296.0)
    return out


def periodic_worley_3d(size: int, period: int, seed: int) -> np.ndarray:
    """Vectorized periodic 3D Worley billow field: (size, size, size) float32 in [0, 1]."""
    pts = mulberry32(seed, period * period * period * 3).reshape(period, period, period, 3)
    lin = (np.arange(size, dtype=np.float32) / float(size)) * float(period)
    c = np.floor(lin).astype(np.int32)
    l = lin - c.astype(np.float32)

    # Broadcast axes (Z, Y, X)
    cz, cy, cx = np.meshgrid(c, c, c, indexing="ij")
    lz, ly, lx = np.meshgrid(l, l, l, indexing="ij")

    min_d2 = np.full((size, size, size), 10.0, dtype=np.float32)
    for dz in (-1, 0, 1):
        nz = (cz + dz) % period
        for dy in (-1, 0, 1):
            ny = (cy + dy) % period
            for dx in (-1, 0, 1):
                nx = (cx + dx) % period
                cell = pts[nz, ny, nx]
                ox = (dx + cell[..., 0]) - lx
                oy = (dy + cell[..., 1]) - ly
                oz = (dz + cell[..., 2]) - lz
                d2 = ox * ox + oy * oy + oz * oz
                np.minimum(min_d2, d2, out=min_d2)

    dist = np.sqrt(min_d2)
    inv = np.clip(1.0 - dist * 1.04, 0.0, 1.0)
    return inv * inv * (3.0 - 2.0 * inv)


def periodic_value_3d(size: int, period: int, seed: int, ox: float = 0.0, oy: float = 0.0, oz: float = 0.0) -> np.ndarray:
    """Vectorized periodic 3D smoothstep value noise."""
    grid = mulberry32(seed, period * period * period).reshape(period, period, period)
    u = ((np.arange(size, dtype=np.float32) / float(size)) + ox) % 1.0 * float(period)
    v = ((np.arange(size, dtype=np.float32) / float(size)) + oy) % 1.0 * float(period)
    w = ((np.arange(size, dtype=np.float32) / float(size)) + oz) % 1.0 * float(period)

    z0 = np.floor(w).astype(np.int32) % period
    y0 = np.floor(v).astype(np.int32) % period
    x0 = np.floor(u).astype(np.int32) % period
    z1 = (z0 + 1) % period
    y1 = (y0 + 1) % period
    x1 = (x0 + 1) % period

    tx = u - np.floor(u)
    ty = v - np.floor(v)
    tz = w - np.floor(w)
    sx = (tx * tx * (3.0 - 2.0 * tx))[None, None, :]
    sy = (ty * ty * (3.0 - 2.0 * ty))[None, :, None]
    sz = (tz * tz * (3.0 - 2.0 * tz))[:, None, None]

    c000 = grid[z0[:, None, None], y0[None, :, None], x0[None, None, :]]
    c100 = grid[z0[:, None, None], y0[None, :, None], x1[None, None, :]]
    c010 = grid[z0[:, None, None], y1[None, :, None], x0[None, None, :]]
    c110 = grid[z0[:, None, None], y1[None, :, None], x1[None, None, :]]
    c001 = grid[z1[:, None, None], y0[None, :, None], x0[None, None, :]]
    c101 = grid[z1[:, None, None], y0[None, :, None], x1[None, None, :]]
    c011 = grid[z1[:, None, None], y1[None, :, None], x0[None, None, :]]
    c111 = grid[z1[:, None, None], y1[None, :, None], x1[None, None, :]]

    c00 = c000 + (c100 - c000) * sx
    c10 = c010 + (c110 - c010) * sx
    c01 = c001 + (c101 - c001) * sx
    c11 = c011 + (c111 - c011) * sx
    c0 = c00 + (c10 - c00) * sy
    c1 = c01 + (c11 - c01) * sy
    return (c0 + (c1 - c0) * sz).astype(np.float32)


def trilinear_sample_3d(field: np.ndarray, u: np.ndarray, v: np.ndarray, w: np.ndarray) -> np.ndarray:
    """Periodic trilinear sampling of a cubic (N, N, N) float32 grid."""
    n = field.shape[0]
    fx = (u % 1.0) * float(n)
    fy = (v % 1.0) * float(n)
    fz = (w % 1.0) * float(n)
    x0 = np.floor(fx).astype(np.int32) % n
    y0 = np.floor(fy).astype(np.int32) % n
    z0 = np.floor(fz).astype(np.int32) % n
    x1 = (x0 + 1) % n
    y1 = (y0 + 1) % n
    z1 = (z0 + 1) % n
    tx = fx - np.floor(fx)
    ty = fy - np.floor(fy)
    tz = fz - np.floor(fz)

    c000 = field[z0, y0, x0]
    c100 = field[z0, y0, x1]
    c010 = field[z0, y1, x0]
    c110 = field[z0, y1, x1]
    c001 = field[z1, y0, x0]
    c101 = field[z1, y0, x1]
    c011 = field[z1, y1, x0]
    c111 = field[z1, y1, x1]

    c00 = c000 + (c100 - c000) * tx
    c10 = c010 + (c110 - c010) * tx
    c01 = c001 + (c101 - c001) * tx
    c11 = c011 + (c111 - c011) * tx
    c0 = c00 + (c10 - c00) * ty
    c1 = c01 + (c11 - c01) * ty
    return c0 + (c1 - c0) * tz


def periodic_value_2d(u: np.ndarray, v: np.ndarray, period: int, grid: np.ndarray) -> np.ndarray:
    fx = (u % 1.0) * float(period)
    fy = (v % 1.0) * float(period)
    x0 = np.floor(fx).astype(np.int32) % period
    y0 = np.floor(fy).astype(np.int32) % period
    x1 = (x0 + 1) % period
    y1 = (y0 + 1) % period
    tx = fx - np.floor(fx)
    ty = fy - np.floor(fy)
    sx = tx * tx * (3.0 - 2.0 * tx)
    sy = ty * ty * (3.0 - 2.0 * ty)
    c00 = grid[y0, x0]
    c10 = grid[y0, x1]
    c01 = grid[y1, x0]
    c11 = grid[y1, x1]
    c0 = c00 + (c10 - c00) * sx
    c1 = c01 + (c11 - c01) * sx
    return c0 + (c1 - c0) * sy


def pack_3d_slices_to_atlas(vol_rgba: np.ndarray, cols: int, rows: int) -> np.ndarray:
    """Pack (N, N, N, 4) uint8 (Z, Y, X, C) into (rows*N, cols*N, 4)."""
    n = vol_rgba.shape[0]
    assert cols * rows == n
    atlas = np.zeros((rows * n, cols * n, 4), dtype=np.uint8)
    for z in range(n):
        gx = z % cols
        gy = z // cols
        atlas[gy * n:(gy + 1) * n, gx * n:(gx + 1) * n, :] = vol_rgba[z]
    return atlas


def bake_shape_64(out_path: str) -> None:
    print("Baking cloud_shape_64.png (64x64x64 Perlin-Worley)...")
    n = 64
    low_g = 32
    hi_g = 48

    w4_lo = periodic_worley_3d(low_g, 4, 1337)
    w6_lo = periodic_worley_3d(low_g, 6, 4219)
    w11_hi = periodic_worley_3d(hi_g, 11, 7919)
    w18_hi = periodic_worley_3d(hi_g, 18, 15485)

    lin = np.arange(n, dtype=np.float32) / float(n)
    wz, wy, wx = np.meshgrid(lin, lin, lin, indexing="ij")

    w4 = trilinear_sample_3d(w4_lo, wx, wy, wz)
    w6 = trilinear_sample_3d(w6_lo, wx, wy, wz)
    w11 = trilinear_sample_3d(w11_hi, wx, wy, wz)
    w18 = trilinear_sample_3d(w18_hi, wx, wy, wz)

    p_fbm = (
        periodic_value_3d(n, 4, 99173, 0.0, 0.0, 0.0) * 0.54
        + periodic_value_3d(n, 8, 99233, 0.37, 0.19, 0.61) * 0.30
        + periodic_value_3d(n, 16, 99317, 0.71, 0.43, 0.29) * 0.16
    )

    worley_macro = w4 * 0.60 + w6 * 0.40
    low_bound = (1.0 - worley_macro) * 0.72
    perlin_worley = np.clip((p_fbm - low_bound) / (1.0 - low_bound + 1e-4), 0.0, 1.0)
    base_shape = np.clip(perlin_worley * 0.62 + worley_macro * 0.38, 0.0, 1.0)

    vol = np.stack([
        np.round(base_shape * 255.0).astype(np.uint8),
        np.round(np.clip(w6, 0.0, 1.0) * 255.0).astype(np.uint8),
        np.round(np.clip(w11, 0.0, 1.0) * 255.0).astype(np.uint8),
        np.round(np.clip(w18, 0.0, 1.0) * 255.0).astype(np.uint8),
    ], axis=-1)
    atlas = pack_3d_slices_to_atlas(vol, 8, 8)
    write_rgba_png(out_path, atlas)
    print(f"  wrote {out_path} ({atlas.shape[1]}x{atlas.shape[0]}, {os.path.getsize(out_path)} bytes)")


def bake_detail_32(out_path: str) -> None:
    print("Baking cloud_detail_32.png (32x32x32 curl-warped Worley)...")
    n = 32
    d5 = periodic_worley_3d(n, 5, 21013)
    d10 = periodic_worley_3d(n, 10, 37199)
    d18 = periodic_worley_3d(n, 18, 54881)
    wisp = (
        periodic_value_3d(n, 8, 61333, 0.0, 0.0, 0.0) * 0.56
        + periodic_value_3d(n, 16, 61403, 0.23, 0.41, 0.17) * 0.44
    )
    potential = wisp.astype(np.float32)
    billows = np.clip(d5 * 0.61 + d10 * 0.32 + d18 * 0.21 + (wisp - 0.5) * 0.38, 0.0, 1.0).astype(np.float32)

    # Periodic finite-difference divergence-free curl matching Tailfin cloud-noise.ts
    def at_shift(dz: int, dy: int, dx: int) -> np.ndarray:
        return np.roll(potential, shift=(-dz, -dy, -dx), axis=(0, 1, 2))

    curl_x = at_shift(0, 1, 0) - at_shift(0, -1, 0) - at_shift(8, 31, 15) + at_shift(6, 31, 15)
    curl_y = at_shift(26, 9, 34) - at_shift(24, 9, 34) - at_shift(0, 0, 1) + at_shift(0, 0, -1)
    curl_z = at_shift(7, 31, 16) - at_shift(7, 31, 14) - at_shift(25, 10, 34) + at_shift(25, 8, 34)

    lin = np.arange(n, dtype=np.float32)
    zz, yy, xx = np.meshgrid(lin, lin, lin, indexing="ij")
    inv_n = 1.0 / float(n)
    warped = trilinear_sample_3d(
        billows,
        (xx + 4.8 * curl_x) * inv_n,
        (yy + 4.8 * curl_y) * inv_n,
        (zz + 4.8 * curl_z) * inv_n,
    )

    vol = np.stack([
        np.round(np.clip(warped, 0.0, 1.0) * 255.0).astype(np.uint8),
        np.round(np.clip(0.5 + curl_x * 1.65, 0.0, 1.0) * 255.0).astype(np.uint8),
        np.round(np.clip(0.5 + curl_y * 1.65, 0.0, 1.0) * 255.0).astype(np.uint8),
        np.round(np.clip(0.5 + curl_z * 1.65, 0.0, 1.0) * 255.0).astype(np.uint8),
    ], axis=-1)
    atlas = pack_3d_slices_to_atlas(vol, 8, 4)
    write_rgba_png(out_path, atlas)
    print(f"  wrote {out_path} ({atlas.shape[1]}x{atlas.shape[0]}, {os.path.getsize(out_path)} bytes)")


def bake_weather_256(out_path: str) -> None:
    print("Baking cloud_weather_256.png (256x256 seamless weather map)...")
    s = 256

    def grid2d(period: int, seed: int) -> np.ndarray:
        return mulberry32(seed, period * period).reshape(period, period)

    g2 = grid2d(2, 1777)
    g3 = grid2d(3, 2411)
    g4 = grid2d(4, 3011)
    g8 = grid2d(8, 5023)
    g16 = grid2d(16, 8017)
    g32 = grid2d(32, 12041)
    g_tower = grid2d(5, 20021)
    g_top = grid2d(7, 31019)

    lin = np.arange(s, dtype=np.float32) / float(s)
    v, u = np.meshgrid(lin, lin, indexing="ij")

    warp_u = (periodic_value_2d(u, v, 2, g2) - 0.5) * 0.15 + (periodic_value_2d(u + 0.13, v + 0.41, 4, g4) - 0.5) * 0.095
    warp_v = (periodic_value_2d(u + 0.37, v + 0.19, 2, g2) - 0.5) * 0.15 + (periodic_value_2d(u + 0.59, v + 0.07, 4, g4) - 0.5) * 0.095
    wu = u + warp_u
    wv = v + warp_v

    n2 = periodic_value_2d(wu, wv, 2, g2)
    n3 = periodic_value_2d(wu + 0.23, wv + 0.61, 3, g3)
    n4 = periodic_value_2d(wu + 0.41, wv + 0.17, 4, g4)
    n8 = periodic_value_2d(wu + 0.67, wv + 0.53, 8, g8)
    n16 = periodic_value_2d(wu + 0.19, wv + 0.83, 16, g16)
    n32 = periodic_value_2d(wu + 0.73, wv + 0.37, 32, g32)

    def ss(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
        t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
        return t * t * (3.0 - 2.0 * t)

    synoptic = n2 * 0.52 + n3 * 0.48
    dry_break = ss(0.26, 0.64, synoptic)
    cluster = n4 * 0.50 + n8 * 0.34 + n16 * 0.16
    raw_cov = cluster * (0.38 + 0.62 * dry_break) + synoptic * 0.25
    cov = np.clip((raw_cov - 0.17) / 0.54, 0.0, 1.0)

    tower_noise = periodic_value_2d(wu, wv, 5, g_tower) * 0.56 + periodic_value_2d(wu + 0.19, wv + 0.31, 16, g16) * 0.28 + dry_break * 0.16
    tower = np.clip((tower_noise - 0.28) / 0.48, 0.0, 1.0)

    top_raw = periodic_value_2d(wu, wv, 7, g_top) * 0.42 + tower * 0.42 + dry_break * 0.16
    top_h = 0.24 + 0.76 * np.power(np.clip(top_raw, 0.0, 1.0), 1.28)

    fine_mod = 0.5 + 0.5 * (n8 * 0.32 + n16 * 0.42 + n32 * 0.26)

    rgba = np.stack([
        np.round(cov * 255.0).astype(np.uint8),
        np.round(tower * 255.0).astype(np.uint8),
        np.round(np.clip(top_h, 0.0, 1.0) * 255.0).astype(np.uint8),
        np.round(np.clip(fine_mod, 0.0, 1.0) * 255.0).astype(np.uint8),
    ], axis=-1)
    write_rgba_png(out_path, rgba)
    print(f"  wrote {out_path} ({s}x{s}, {os.path.getsize(out_path)} bytes)")


def main() -> None:
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    vfx_dir = os.path.join(repo_root, "assets", "vfx")
    bake_shape_64(os.path.join(vfx_dir, "cloud_shape_64.png"))
    bake_detail_32(os.path.join(vfx_dir, "cloud_detail_32.png"))
    bake_weather_256(os.path.join(vfx_dir, "cloud_weather_256.png"))
    print("TAILFIN_CLOUD_BAKE_DONE")


if __name__ == "__main__":
    main()
