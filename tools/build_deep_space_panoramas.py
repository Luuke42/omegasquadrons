import os
import math
import time
import numpy as np
from PIL import Image

# Omega Squadrons - AAA Hybrid Deep-Space Astronomical Panorama Generator (v0.27.2)
# Generates 5 seamless 3072x1536 equirectangular deep-space RGB panoramas + 1024x512
# star-density / dark-dust-occlusion / open-cluster masks for ORBITAL_ATMO_SKY_SHADER.
# Strictly 7-bit ASCII.

OUT_DIR = r"C:\Users\roese\Documents\godot-squadrons\assets\skyboxes"
SCRATCH_DIR = r"C:\Users\roese\.t3\userdata\providers\antigravity\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch\v0272_sky_verify"

RGB_W, RGB_H = 3072, 1536
MASK_W, MASK_H = 1024, 512


def _make_sphere_dirs(w, h):
    # Matches Godot sky shader UV mapping:
    #   u = atan(d.x, -d.z) / TAU + 0.5
    #   v = 0.5 - asin(clamp(d.y, -1.0, 1.0)) / PI
    u = (np.arange(w, dtype=np.float32) + 0.5) / float(w)
    v = (np.arange(h, dtype=np.float32) + 0.5) / float(h)
    lon = (u - 0.5) * (2.0 * math.pi)          # -pi .. +pi
    lat = (0.5 - v) * math.pi                  # +pi/2 .. -pi/2
    cos_lat = np.cos(lat)[:, None]
    sin_lat = np.sin(lat)[:, None]
    sin_lon = np.sin(lon)[None, :]
    cos_lon = np.cos(lon)[None, :]
    dx = (cos_lat * sin_lon).astype(np.float32)
    dy = np.broadcast_to(sin_lat, (h, w)).astype(np.float32)
    dz = (-cos_lat * cos_lon).astype(np.float32)
    return dx, dy, dz


def _noise3_periodic(x, y, z, freq, grid_n, rng):
    # Fast vectorized seamless 3D value noise evaluated on arbitrary 3D coordinates.
    grid = rng.random((grid_n, grid_n, grid_n), dtype=np.float32)
    px = x * freq + 17.31
    py = y * freq + 41.73
    pz = z * freq + 83.19

    ix = np.floor(px).astype(np.int32)
    iy = np.floor(py).astype(np.int32)
    iz = np.floor(pz).astype(np.int32)

    fx = (px - ix).astype(np.float32)
    fy = (py - iy).astype(np.float32)
    fz = (pz - iz).astype(np.float32)
    fx = fx * fx * (3.0 - 2.0 * fx)
    fy = fy * fy * (3.0 - 2.0 * fy)
    fz = fz * fz * (3.0 - 2.0 * fz)

    x0 = ix % grid_n
    y0 = iy % grid_n
    z0 = iz % grid_n
    x1 = (x0 + 1) % grid_n
    y1 = (y0 + 1) % grid_n
    z1 = (z0 + 1) % grid_n

    c000 = grid[x0, y0, z0]
    c100 = grid[x1, y0, z0]
    c010 = grid[x0, y1, z0]
    c110 = grid[x1, y1, z0]
    c001 = grid[x0, y0, z1]
    c101 = grid[x1, y0, z1]
    c011 = grid[x0, y1, z1]
    c111 = grid[x1, y1, z1]

    c00 = c000 + (c100 - c000) * fx
    c10 = c010 + (c110 - c010) * fx
    c01 = c001 + (c101 - c001) * fx
    c11 = c011 + (c111 - c011) * fx
    c0 = c00 + (c10 - c00) * fy
    c1 = c01 + (c11 - c01) * fy
    return c0 + (c1 - c0) * fz


def _fbm3(x, y, z, seed, freqs=(2.2, 4.6, 9.5, 19.2, 38.0), weights=(0.38, 0.27, 0.18, 0.11, 0.06)):
    rng = np.random.default_rng(seed)
    acc = np.zeros_like(x, dtype=np.float32)
    wsum = 0.0
    for f, w in zip(freqs, weights):
        gn = 32 if f < 16.0 else 48
        acc += _noise3_periodic(x, y, z, f, gn, rng) * w
        wsum += w
    return acc / max(1e-6, wsum)


def _ridged_fbm3(x, y, z, seed, freqs=(2.8, 6.2, 13.4, 27.5, 52.0), weights=(0.34, 0.27, 0.19, 0.12, 0.08)):
    rng = np.random.default_rng(seed)
    acc = np.zeros_like(x, dtype=np.float32)
    wsum = 0.0
    for f, w in zip(freqs, weights):
        gn = 32 if f < 16.0 else 48
        n = _noise3_periodic(x, y, z, f, gn, rng)
        r = 1.0 - np.abs(n * 2.0 - 1.0)
        r = r * r
        acc += r * w
        wsum += w
    return acc / max(1e-6, wsum)


def _smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / max(1e-6, edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _norm3(v):
    v = np.array(v, dtype=np.float32)
    return v / max(1e-6, float(np.linalg.norm(v)))


def _make_basis(fwd, up_hint=(0.0, 1.0, 0.0)):
    f = _norm3(fwd)
    u0 = _norm3(up_hint)
    if abs(float(np.dot(f, u0))) > 0.96:
        u0 = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    r = _norm3(np.cross(u0, f))
    u = _norm3(np.cross(f, r))
    return r, u, f


def _add_spiral_galaxy(rgb, mask_b, dx, dy, dz, center_dir, ang_rad, tilt_deg, roll_deg,
                       core_col, arm_col, knot_col, dust_strength=0.62, gain=1.0, seed=901):
    # Photorealistic tilted grand-design barred spiral galaxy (Episode V / Rishi Maze vista!)
    r_ax, u_ax, f_ax = _make_basis(center_dir)
    dot_f = dx * f_ax[0] + dy * f_ax[1] + dz * f_ax[2]
    # Fast bounding mask (only evaluate inside 1.35 * ang_rad cone)
    cos_cut = math.cos(min(1.2, ang_rad * 1.45))
    sel = dot_f > cos_cut
    if not np.any(sel):
        return

    sx = dx[sel]
    sy = dy[sel]
    sz = dz[sel]
    # Tangent-plane local coordinates normalized by ang_rad
    px = (sx * r_ax[0] + sy * r_ax[1] + sz * r_ax[2]) / max(1e-4, ang_rad)
    py = (sx * u_ax[0] + sy * u_ax[1] + sz * u_ax[2]) / max(1e-4, ang_rad)

    # Rotate in sky plane by roll_deg, then foreshorten Y by cos(tilt_deg) for true 3D disc inclination
    cr, sr = math.cos(math.radians(roll_deg)), math.sin(math.radians(roll_deg))
    rx = px * cr - py * sr
    ry = px * sr + py * cr
    incl = max(0.24, math.cos(math.radians(tilt_deg)))
    gy = ry / incl
    gx = rx

    rad = np.sqrt(gx * gx + gy * gy + 1e-6)
    ang = np.arctan2(gy, gx)

    # Fine logarithmic spiral arm noise (evaluated on disc coords)
    rng = np.random.default_rng(seed)
    n_clump = _noise3_periodic(gx, gy, np.zeros_like(gx), 5.8, 32, rng) * 0.55 + \
              _noise3_periodic(gx, gy, np.ones_like(gx) * 0.3, 13.5, 48, rng) * 0.45
    n_fine = _noise3_periodic(gx, gy, np.ones_like(gx) * 0.7, 29.0, 48, rng)

    # Logarithmic 2-arm grand design + subtle secondary 4-arm spurs
    log_r = np.log(rad + 0.085)
    spiral_ph = ang - 3.35 * log_r + (n_clump - 0.5) * 0.75
    arm2 = 0.5 + 0.5 * np.cos(2.0 * spiral_ph)
    arm4 = 0.5 + 0.5 * np.cos(4.0 * spiral_ph + 0.9)
    arm_sharp = np.power(arm2, 2.6) * 0.78 + np.power(arm4, 3.2) * 0.22

    # Inner dark dust lanes hugging concave side of spiral arms!
    dust_ph = ang - 3.35 * log_r + 0.48 + (n_clump - 0.5) * 0.65
    dust_lane = np.power(0.5 + 0.5 * np.cos(2.0 * dust_ph), 4.0) * _smoothstep(0.06, 0.22, rad) * (1.0 - _smoothstep(0.65, 1.05, rad))
    dust_lane *= (0.45 + 0.85 * n_fine)

    # Radial envelope: warm Sersic bulge + extended thin exponential disc + soft outer halo
    bulge_r = np.sqrt((rx * 1.15) ** 2 + (ry * 1.35) ** 2 + 1e-6)
    bulge = np.exp(-np.power(bulge_r / 0.145, 0.88)) * 1.45 + np.exp(-bulge_r / 0.042) * 1.10
    disc_env = np.exp(-rad / 0.42) * (1.0 - _smoothstep(0.82, 1.28, rad))
    halo = np.exp(-rad / 0.58) * (1.0 - _smoothstep(0.95, 1.38, rad)) * 0.14

    # Star-forming HII / OB blue-white knots peppered along arms
    knots = np.power(arm2, 4.0) * _smoothstep(0.58, 0.88, n_fine) * disc_env * _smoothstep(0.12, 0.30, rad)

    disc_light = disc_env * (0.22 + 0.92 * arm_sharp * (0.55 + 0.75 * n_clump))
    disc_light *= (1.0 - np.clip(dust_lane * dust_strength, 0.0, 0.78))

    gal_rgb = (
        bulge[:, None] * np.array(core_col, dtype=np.float32)[None, :]
        + (disc_light + halo)[:, None] * np.array(arm_col, dtype=np.float32)[None, :]
        + knots[:, None] * np.array(knot_col, dtype=np.float32)[None, :]
    ) * gain

    # Soft dusty warm absorption on front edge of inclined disc
    rgb[sel] += gal_rgb
    mask_b[sel] = np.maximum(mask_b[sel], np.clip(knots * 1.6, 0.0, 0.85))


def _add_open_cluster(rgb, mask_b, dx, dy, dz, center_dir, ang_rad, wisp_col, gain=0.22, seed=401):
    # Subtle Pleiades / Hyades open star cluster with delicate blue reflection dust veil!
    r_ax, u_ax, f_ax = _make_basis(center_dir)
    dot_f = dx * f_ax[0] + dy * f_ax[1] + dz * f_ax[2]
    cos_cut = math.cos(min(0.8, ang_rad * 2.2))
    sel = dot_f > cos_cut
    if not np.any(sel):
        return
    sx, sy, sz = dx[sel], dy[sel], dz[sel]
    px = (sx * r_ax[0] + sy * r_ax[1] + sz * r_ax[2]) / max(1e-4, ang_rad)
    py = (sx * u_ax[0] + sy * u_ax[1] + sz * u_ax[2]) / max(1e-4, ang_rad)
    rad = np.sqrt(px * px + py * py + 1e-6)

    rng = np.random.default_rng(seed)
    wisp = _noise3_periodic(px, py, np.zeros_like(px), 2.8, 24, rng) * 0.6 + \
           _noise3_periodic(px, py, np.ones_like(px) * 0.5, 6.4, 32, rng) * 0.4
    env = np.exp(-rad * rad * 1.65) * (1.0 - _smoothstep(1.3, 2.0, rad))
    veil = env * _smoothstep(0.32, 0.85, wisp) * gain
    rgb[sel] += veil[:, None] * np.array(wisp_col, dtype=np.float32)[None, :]
    mask_b[sel] = np.maximum(mask_b[sel], np.clip(env * 0.95, 0.0, 1.0))


def _add_globular_cluster(rgb, mask_b, dx, dy, dz, center_dir, ang_rad, col=(0.95, 0.88, 0.72), gain=0.42):
    r_ax, u_ax, f_ax = _make_basis(center_dir)
    dot_f = dx * f_ax[0] + dy * f_ax[1] + dz * f_ax[2]
    cos_cut = math.cos(min(0.4, ang_rad * 3.0))
    sel = dot_f > cos_cut
    if not np.any(sel):
        return
    sx, sy, sz = dx[sel], dy[sel], dz[sel]
    px = (sx * r_ax[0] + sy * r_ax[1] + sz * r_ax[2]) / max(1e-4, ang_rad)
    py = (sx * u_ax[0] + sy * u_ax[1] + sz * u_ax[2]) / max(1e-4, ang_rad)
    rad = np.sqrt(px * px + py * py + 1e-6)
    core = (np.exp(-rad * 3.2) * 0.85 + np.exp(-rad * 1.15) * 0.28) * (1.0 - _smoothstep(1.8, 2.8, rad))
    rgb[sel] += (core * gain)[:, None] * np.array(col, dtype=np.float32)[None, :]
    mask_b[sel] = np.maximum(mask_b[sel], np.clip(np.exp(-rad * 1.8), 0.0, 1.0))


def _linear_to_srgb_u8(lin_rgb):
    c = np.clip(lin_rgb, 0.0, 1.0)
    s = np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(np.maximum(c, 1e-7), 1.0 / 2.4) - 0.055)
    return np.clip(np.round(s * 255.0), 0, 255).astype(np.uint8)


def generate_sector(name, cfg, dx, dy, dz):
    t0 = time.time()
    seed = cfg["seed"]
    # Galactic plane basis (tilted across sky)
    gal_up = _norm3(cfg["gal_up"])
    gal_core = _norm3(cfg["gal_core"])
    gal_right = _norm3(np.cross(gal_up, gal_core))
    gal_core = _norm3(np.cross(gal_right, gal_up))

    # Coordinates in galactic frame
    glat = dx * gal_up[0] + dy * gal_up[1] + dz * gal_up[2]       # -1..+1
    gcore = dx * gal_core[0] + dy * gal_core[1] + dz * gal_core[2] # +1 towards Galactic Center

    # 2-stage domain warp on unit sphere for authentic organic filamentary gas & dust lanes
    wx = _fbm3(dx, dy, dz, seed + 11, freqs=(2.0, 4.4, 9.2), weights=(0.50, 0.32, 0.18)) - 0.5
    wy = _fbm3(dx + 3.1, dy - 1.7, dz + 2.3, seed + 23, freqs=(2.0, 4.4, 9.2), weights=(0.50, 0.32, 0.18)) - 0.5
    wz = _fbm3(dx - 2.4, dy + 4.2, dz - 1.9, seed + 37, freqs=(2.0, 4.4, 9.2), weights=(0.50, 0.32, 0.18)) - 0.5

    warp_amp = cfg.get("warp_amp", 0.34)
    px = dx + wx * warp_amp
    py = dy + wy * warp_amp
    pz = dz + wz * warp_amp

    # Multi-scale unresolved star cloud & diffuse reflection nebula fields
    cloud_broad = _fbm3(px, py, pz, seed + 51, freqs=(2.4, 5.2, 11.0, 23.0, 44.0), weights=(0.34, 0.26, 0.19, 0.13, 0.08))
    filaments = _ridged_fbm3(px * 1.15, py * 1.15, pz * 1.15, seed + 73, freqs=(3.2, 7.0, 15.0, 31.0), weights=(0.36, 0.28, 0.22, 0.14))

    # Crisp dark absorption dust lanes (Great Rift / Coal Sack / Barnard filaments)
    dust_warp_x = dx + wx * (warp_amp * 1.35)
    dust_warp_y = dy + wy * (warp_amp * 1.35)
    dust_warp_z = dz + wz * (warp_amp * 1.35)
    dust_ridge = _ridged_fbm3(dust_warp_x, dust_warp_y, dust_warp_z, seed + 97,
                              freqs=(3.6, 8.2, 17.5, 36.0), weights=(0.34, 0.28, 0.22, 0.16))
    dust_patch = _fbm3(dust_warp_x + 5.2, dust_warp_y - 3.8, dust_warp_z + 1.4, seed + 113,
                       freqs=(2.6, 5.8, 12.5, 26.0), weights=(0.40, 0.28, 0.20, 0.12))

    # Galactic plane profiles
    bw = cfg["band_width"]
    gal_band = np.exp(-np.power(glat / bw, 2.0))
    gal_halo = np.exp(-np.power(glat / (bw * 2.55), 2.0))
    bulge_lon = np.power(np.clip(gcore * 0.5 + 0.5, 0.0, 1.0), cfg.get("bulge_pow", 2.2))
    bulge_lat = np.exp(-np.power(glat / (bw * 1.35), 2.0))
    bulge = bulge_lon * bulge_lat

    # Dark absorption dust concentrated right through the core of the galactic band (Great Rift!)
    rift_band = np.exp(-np.power((glat + (wx * 0.065)) / (bw * cfg.get("rift_width_k", 0.52)), 2.0))
    extra_dark_clouds = _smoothstep(cfg.get("extra_dust_lo", 0.66), cfg.get("extra_dust_hi", 0.88), dust_patch) * \
                        cfg.get("extra_dust_amt", 0.35) * gal_halo
    dust_raw = _smoothstep(cfg.get("rift_lo", 0.38), cfg.get("rift_hi", 0.76), dust_ridge * 0.68 + dust_patch * 0.32) * rift_band * cfg.get("rift_strength", 0.92)
    dust_occ = np.clip(np.maximum(dust_raw, extra_dark_clouds), 0.0, 0.96)

    # Backlit rim ionization glow hugging edges of dark dust clouds (subtle, cinematic!)
    dust_edge = _smoothstep(0.18, 0.48, dust_occ) * (1.0 - _smoothstep(0.55, 0.86, dust_occ))

    # Compose deep-space linear luminance (calibrated for Godot sRGB->Linear + AgX/ACES!)
    bg_col = np.array(cfg["space_base"], dtype=np.float32)
    c_cloud_a = np.array(cfg["cloud_a"], dtype=np.float32)
    c_cloud_b = np.array(cfg["cloud_b"], dtype=np.float32)
    c_bulge = np.array(cfg["bulge_col"], dtype=np.float32)
    c_rim = np.array(cfg["rim_col"], dtype=np.float32)

    # Unresolved Milky Way star cloud + delicate cosmic dust filaments
    cloud_density = gal_band * (0.34 + 0.88 * _smoothstep(0.24, 0.82, cloud_broad)) + \
                    gal_halo * _smoothstep(0.38, 0.86, filaments) * cfg.get("filament_gain", 0.42)

    mix_t = _smoothstep(0.28, 0.74, cloud_broad * 0.6 + bulge_lon * 0.4)
    cloud_rgb = ((1.0 - mix_t)[:, :, None] * c_cloud_a[None, None, :] +
                 mix_t[:, :, None] * c_cloud_b[None, None, :]) * cloud_density[:, :, None]

    # Warm unresolved galactic core bulge glow
    bulge_rgb = c_bulge[None, None, :] * (bulge * (0.55 + 0.65 * cloud_broad) * cfg.get("bulge_gain", 1.0))[:, :, None]

    # Subtle diffuse off-plane cirrus / reflection veil so polar space isn't 100% flat uniform
    cirrus = _smoothstep(0.52, 0.88, cloud_broad) * _smoothstep(0.45, 0.86, filaments) * cfg.get("cirrus_gain", 0.10)
    cirrus_rgb = c_cloud_a[None, None, :] * cirrus[:, :, None]

    # Apply realistic dark molecular dust absorption (blocks light BEHIND dust lanes!)
    transmit = 1.0 - dust_occ * cfg.get("dust_absorb", 0.90)
    rgb = bg_col[None, None, :] + (cloud_rgb + bulge_rgb + cirrus_rgb) * transmit[:, :, None]

    # Add subtle backlit ionization edge glow along dark dust borders (especially dramatic in dark_sith / ice_nebula)
    rgb += c_rim[None, None, :] * (dust_edge * (0.45 + 0.75 * filaments) * cfg.get("rim_gain", 0.25))[:, :, None]

    # Prepare masks: R = galactic star density boost, G = dark dust occlusion, B = open clusters
    mask_r = np.clip(gal_band * (0.45 + 0.75 * cloud_broad) + bulge * 0.55, 0.0, 1.0)
    mask_g = np.clip(dust_occ, 0.0, 1.0)
    mask_b = np.zeros_like(dx, dtype=np.float32)

    # Add Distant Tilted Spiral Galaxies (Episode V / Rishi Maze + companion galaxies!)
    for gi, gal_spec in enumerate(cfg.get("galaxies", [])):
        _add_spiral_galaxy(
            rgb, mask_b, dx, dy, dz,
            center_dir=gal_spec["dir"],
            ang_rad=math.radians(gal_spec["ang_deg"]),
            tilt_deg=gal_spec["tilt_deg"],
            roll_deg=gal_spec["roll_deg"],
            core_col=gal_spec["core_col"],
            arm_col=gal_spec["arm_col"],
            knot_col=gal_spec["knot_col"],
            dust_strength=gal_spec.get("dust", 0.64),
            gain=gal_spec.get("gain", 0.85),
            seed=seed + 300 + gi * 37,
        )

    # Add Open Star Clusters (Pleiades-style reflection dust halos)
    for ci, cl_spec in enumerate(cfg.get("clusters", [])):
        _add_open_cluster(
            rgb, mask_b, dx, dy, dz,
            center_dir=cl_spec["dir"],
            ang_rad=math.radians(cl_spec["ang_deg"]),
            wisp_col=cl_spec["col"],
            gain=cl_spec.get("gain", 0.14),
            seed=seed + 500 + ci * 29,
        )

    # Add 1 Delicate Globular Cluster (M13 / Omega Centauri style)
    if "globular" in cfg:
        gc = cfg["globular"]
        _add_globular_cluster(
            rgb, mask_b, dx, dy, dz,
            center_dir=gc["dir"],
            ang_rad=math.radians(gc["ang_deg"]),
            col=gc.get("col", (0.95, 0.88, 0.72)),
            gain=gc.get("gain", 0.36),
        )

    # Soft shoulder filmic highlight rolloff so spiral galaxy cores stay luminous without hard clipping
    rgb_out = rgb / (1.0 + rgb * 0.28)
    srgb_u8 = _linear_to_srgb_u8(rgb_out)

    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(SCRATCH_DIR, exist_ok=True)

    rgb_path = os.path.join(OUT_DIR, f"deep_space_{name}.jpg")
    Image.fromarray(srgb_u8, mode="RGB").save(rgb_path, quality=93, subsampling=0)

    # Downsample mask cleanly to 1024x512 RGB JPG (linear values!)
    mask_u8 = np.stack([
        np.clip(np.round(mask_r * 255.0), 0, 255).astype(np.uint8),
        np.clip(np.round(mask_g * 255.0), 0, 255).astype(np.uint8),
        np.clip(np.round(mask_b * 255.0), 0, 255).astype(np.uint8),
    ], axis=-1)
    mask_im = Image.fromarray(mask_u8, mode="RGB").resize((MASK_W, MASK_H), Image.Resampling.BILINEAR)
    mask_path = os.path.join(OUT_DIR, f"deep_space_{name}_mask.jpg")
    mask_im.save(mask_path, quality=90, subsampling=0)

    # Save quick preview in scratch for direct visual inspection
    prev_path = os.path.join(SCRATCH_DIR, f"preview_pano_{name}.jpg")
    Image.fromarray(srgb_u8, mode="RGB").resize((1280, 640), Image.Resampling.LANCZOS).save(prev_path, quality=90)

    kb_rgb = os.path.getsize(rgb_path) / 1024.0
    kb_msk = os.path.getsize(mask_path) / 1024.0
    dt = time.time() - t0
    print(f"[SKY] Generated {name:10s}: rgb={kb_rgb:5.1f} KB, mask={kb_msk:4.1f} KB ({dt:.1f}s)")


SECTORS = {
    # 1. Core Worlds (Coruscant, Fondor, Corellia, Hangars):
    # Dense golden-ivory Galactic Core band, crisp dark Great Rift lanes, high star density
    "core": {
        "seed": 1001,
        "gal_up": (0.34, 0.86, -0.38),
        "gal_core": (0.28, -0.30, 0.91),
        "band_width": 0.23,
        "bulge_pow": 1.85,
        "bulge_gain": 1.25,
        "warp_amp": 0.34,
        "filament_gain": 0.44,
        "cirrus_gain": 0.08,
        "rift_width_k": 0.48,
        "rift_lo": 0.38,
        "rift_hi": 0.74,
        "rift_strength": 0.92,
        "dust_absorb": 0.88,
        "space_base": (0.0012, 0.0018, 0.0036),
        "cloud_a": (0.022, 0.042, 0.078),      # cool deep steel-slate outer arm
        "cloud_b": (0.082, 0.072, 0.056),      # warm unresolved Core starlight
        "bulge_col": (0.145, 0.118, 0.078),    # luminous ivory-gold Galactic Core
        "rim_col": (0.055, 0.082, 0.125),
        "rim_gain": 0.22,
        "galaxies": [
            {
                "dir": (-0.36, 0.28, 0.89),
                "ang_deg": 5.8,
                "tilt_deg": 62.0,
                "roll_deg": -24.0,
                "core_col": (0.72, 0.62, 0.44),
                "arm_col": (0.20, 0.30, 0.48),
                "knot_col": (0.45, 0.64, 0.95),
                "gain": 0.62,
            },
        ],
        "clusters": [
            {"dir": (0.58, 0.34, 0.74), "ang_deg": 3.4, "col": (0.055, 0.095, 0.165), "gain": 0.22},
            {"dir": (-0.64, -0.18, 0.75), "ang_deg": 2.8, "col": (0.065, 0.088, 0.140), "gain": 0.18},
            {"dir": (0.14, 0.62, -0.77), "ang_deg": 2.6, "col": (0.050, 0.082, 0.145), "gain": 0.16},
        ],
        "globular": {"dir": (-0.20, -0.36, 0.91), "ang_deg": 1.35, "col": (0.85, 0.74, 0.56), "gain": 0.42},
    },

    # 2. Outer Rim (Endor, Death Star, Hoth Asteroids, Atollon, Scarif, Tatooine, Jakku, etc.):
    # Iconic Episode V / Rishi Maze tilted spiral galaxy on planet-opposing hemisphere + sleek outer Milky Way!
    "outer_rim": {
        "seed": 2002,
        "gal_up": (-0.42, 0.84, 0.34),
        "gal_core": (0.68, 0.16, 0.72),
        "band_width": 0.18,
        "bulge_pow": 2.4,
        "bulge_gain": 0.92,
        "warp_amp": 0.36,
        "filament_gain": 0.42,
        "cirrus_gain": 0.07,
        "rift_width_k": 0.48,
        "rift_lo": 0.36,
        "rift_hi": 0.72,
        "rift_strength": 0.94,
        "dust_absorb": 0.92,
        "space_base": (0.0010, 0.0016, 0.0032),
        "cloud_a": (0.018, 0.038, 0.076),      # cool silver-sapphire outer rim star cloud
        "cloud_b": (0.058, 0.064, 0.082),      # crisp ivory-blue Milky Way veil
        "bulge_col": (0.105, 0.088, 0.066),    # distant warm galactic core glow
        "rim_col": (0.048, 0.088, 0.148),
        "rim_gain": 0.24,
        "galaxies": [
            # HERO: Iconic Episode V / Rishi Maze tilted grand-design spiral galaxy (~11.5 deg)!
            {
                "dir": (0.18, 0.26, 0.95),
                "ang_deg": 11.2,
                "tilt_deg": 58.0,
                "roll_deg": 28.0,
                "core_col": (0.98, 0.84, 0.60),
                "arm_col": (0.24, 0.40, 0.68),
                "knot_col": (0.58, 0.80, 1.00),
                "dust": 0.68,
                "gain": 0.88,
            },
            # Tiny distant elliptical companion galaxy nearby
            {
                "dir": (0.40, 0.36, 0.84),
                "ang_deg": 2.2,
                "tilt_deg": 48.0,
                "roll_deg": -40.0,
                "core_col": (0.68, 0.60, 0.48),
                "arm_col": (0.18, 0.24, 0.36),
                "knot_col": (0.35, 0.46, 0.68),
                "dust": 0.25,
                "gain": 0.45,
            },
        ],
        "clusters": [
            {"dir": (-0.52, 0.24, 0.82), "ang_deg": 3.5, "col": (0.048, 0.105, 0.195), "gain": 0.26},
            {"dir": (0.72, -0.22, -0.66), "ang_deg": 3.0, "col": (0.042, 0.086, 0.158), "gain": 0.20},
            {"dir": (-0.28, 0.56, -0.78), "ang_deg": 2.7, "col": (0.052, 0.082, 0.140), "gain": 0.18},
        ],
        "globular": {"dir": (-0.34, -0.26, 0.90), "ang_deg": 1.30, "col": (0.88, 0.78, 0.62), "gain": 0.40},
    },

    # 3. Dark / Sith / War Sectors (Exegol, Mustafar, Umbara, Star Forge, Vong Coruscant, Supremacy):
    # Haunting Barnard/Carina dark molecular dust pillars blocking stars + faint backlit crimson/amber/indigo edges!
    "dark_sith": {
        "seed": 3003,
        "gal_up": (0.48, 0.78, 0.40),
        "gal_core": (-0.32, 0.24, 0.92),
        "band_width": 0.26,
        "bulge_pow": 1.9,
        "bulge_gain": 0.78,
        "warp_amp": 0.46,
        "filament_gain": 0.58,
        "cirrus_gain": 0.12,
        "rift_width_k": 0.78,
        "rift_lo": 0.30,
        "rift_hi": 0.68,
        "rift_strength": 0.96,
        "extra_dust_lo": 0.56,
        "extra_dust_hi": 0.82,
        "extra_dust_amt": 0.62,
        "dust_absorb": 0.94,
        "space_base": (0.0014, 0.0012, 0.0024),
        "cloud_a": (0.036, 0.018, 0.048),      # deep desaturated indigo-plum shadow dust
        "cloud_b": (0.072, 0.032, 0.024),      # somber dried-ember crimson/rust nebula
        "bulge_col": (0.095, 0.044, 0.026),    # brooding ember core glow behind dark dust
        "rim_col": (0.145, 0.052, 0.032),      # faint backlit amber-crimson ionization rim
        "rim_gain": 0.56,
        "galaxies": [
            {
                "dir": (0.44, 0.32, 0.84),
                "ang_deg": 5.2,
                "tilt_deg": 66.0,
                "roll_deg": -35.0,
                "core_col": (0.62, 0.46, 0.36),
                "arm_col": (0.18, 0.16, 0.28),
                "knot_col": (0.42, 0.36, 0.58),
                "gain": 0.50,
            },
        ],
        "clusters": [
            {"dir": (-0.54, 0.42, 0.73), "ang_deg": 3.2, "col": (0.068, 0.042, 0.098), "gain": 0.22},
            {"dir": (0.26, -0.44, 0.86), "ang_deg": 2.9, "col": (0.085, 0.038, 0.030), "gain": 0.18},
        ],
        "globular": {"dir": (0.64, -0.18, -0.75), "ang_deg": 1.25, "col": (0.85, 0.64, 0.48), "gain": 0.36},
    },

    # 4. Ice Reflection Nebula (Sinta Glacier Colony):
    # Crisp glacial cyan-sapphire Pleiades/Orion-grade filamentary reflection clouds + dark ice-dust rifts!
    "ice_nebula": {
        "seed": 4004,
        "gal_up": (-0.28, 0.90, -0.34),
        "gal_core": (0.45, 0.18, 0.87),
        "band_width": 0.28,
        "bulge_pow": 1.7,
        "bulge_gain": 1.10,
        "warp_amp": 0.44,
        "filament_gain": 0.72,
        "cirrus_gain": 0.16,
        "rift_width_k": 0.56,
        "rift_lo": 0.36,
        "rift_hi": 0.72,
        "rift_strength": 0.88,
        "extra_dust_lo": 0.62,
        "extra_dust_hi": 0.86,
        "extra_dust_amt": 0.40,
        "dust_absorb": 0.86,
        "space_base": (0.0014, 0.0038, 0.0072),
        "cloud_a": (0.018, 0.072, 0.135),      # deep glacial blue nebula
        "cloud_b": (0.056, 0.165, 0.225),      # luminous cyan-teal reflection filaments
        "bulge_col": (0.088, 0.185, 0.245),    # backlit icy star-forming heart
        "rim_col": (0.082, 0.215, 0.285),      # crisp silver-cyan ionization edges
        "rim_gain": 0.48,
        "galaxies": [
            {
                "dir": (-0.38, 0.34, 0.86),
                "ang_deg": 7.8,
                "tilt_deg": 56.0,
                "roll_deg": 22.0,
                "core_col": (0.78, 0.88, 0.96),
                "arm_col": (0.16, 0.44, 0.68),
                "knot_col": (0.48, 0.88, 1.00),
                "gain": 0.68,
            },
        ],
        "clusters": [
            {"dir": (0.28, 0.22, 0.93), "ang_deg": 4.0, "col": (0.075, 0.195, 0.280), "gain": 0.30},
            {"dir": (-0.64, -0.14, 0.76), "ang_deg": 3.2, "col": (0.060, 0.145, 0.230), "gain": 0.24},
        ],
        "globular": {"dir": (0.52, -0.32, -0.79), "ang_deg": 1.40, "col": (0.78, 0.90, 1.00), "gain": 0.42},
    },

    # 5. Warm Amber / Ochre Dust Nebula (Geonosis Rings, Atollon-variant, Kessel-style):
    # Dusty golden-bronze asteroid-belt star clouds + sharp dark dust channels!
    "amber_dust": {
        "seed": 5005,
        "gal_up": (0.38, 0.82, 0.43),
        "gal_core": (0.32, -0.22, 0.92),
        "band_width": 0.24,
        "bulge_pow": 2.0,
        "bulge_gain": 1.15,
        "warp_amp": 0.40,
        "filament_gain": 0.52,
        "cirrus_gain": 0.11,
        "rift_width_k": 0.54,
        "rift_lo": 0.35,
        "rift_hi": 0.72,
        "rift_strength": 0.92,
        "dust_absorb": 0.90,
        "space_base": (0.0018, 0.0014, 0.0022),
        "cloud_a": (0.052, 0.036, 0.028),      # dusty bronze-umber outer veil
        "cloud_b": (0.105, 0.066, 0.034),      # warm sunlit golden-ochre star cloud
        "bulge_col": (0.152, 0.095, 0.048),    # amber galactic core
        "rim_col": (0.140, 0.088, 0.044),
        "rim_gain": 0.38,
        "galaxies": [
            {
                "dir": (-0.28, 0.34, 0.90),
                "ang_deg": 7.6,
                "tilt_deg": 60.0,
                "roll_deg": -18.0,
                "core_col": (0.94, 0.76, 0.48),
                "arm_col": (0.36, 0.28, 0.22),
                "knot_col": (0.68, 0.62, 0.56),
                "gain": 0.72,
            },
        ],
        "clusters": [
            {"dir": (0.56, 0.28, 0.78), "ang_deg": 3.4, "col": (0.110, 0.075, 0.042), "gain": 0.24},
            {"dir": (-0.58, -0.22, -0.78), "ang_deg": 3.0, "col": (0.055, 0.078, 0.128), "gain": 0.20},
        ],
        "globular": {"dir": (0.18, -0.34, 0.92), "ang_deg": 1.35, "col": (0.95, 0.80, 0.54), "gain": 0.44},
    },
}


def main():
    t_all = time.time()
    print(f"[SKY] Building sphere grid {RGB_W}x{RGB_H}...")
    dx, dy, dz = _make_sphere_dirs(RGB_W, RGB_H)
    for sname, cfg in SECTORS.items():
        generate_sector(sname, cfg, dx, dy, dz)
    print(f"[SKY] ALL 5 DEEP-SPACE PANORAMAS GENERATED in {time.time() - t_all:.1f}s!")


if __name__ == "__main__":
    main()
