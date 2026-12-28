import os
import math
import bpy
import numpy as np
from atact_v6_common import TEX_V6_DIR


# ---------------------------------------------------------------------------
# ILM 2K Photorealistic PBR Material, Weathering & Cargo Stencil Generator
# for Omega Squadrons Rogue One AT-ACT v6 (AAA Film-Reference Rebuild).
# Strictly 7-bit ASCII.
# ---------------------------------------------------------------------------


def _fbm_2d(res, seed, octaves=(4, 8, 16, 32, 64, 128), weights=(0.38, 0.26, 0.16, 0.10, 0.06, 0.04)):
    rng = np.random.default_rng(seed)
    acc = np.zeros((res, res), dtype=np.float32)
    w_sum = 0.0
    for freq, w in zip(octaves, weights):
        grid = rng.random((freq, freq), dtype=np.float32)
        ys = np.linspace(0.0, float(freq), res, endpoint=False, dtype=np.float32)
        xs = np.linspace(0.0, float(freq), res, endpoint=False, dtype=np.float32)
        y0 = np.floor(ys).astype(np.int32) % freq
        x0 = np.floor(xs).astype(np.int32) % freq
        y1 = (y0 + 1) % freq
        x1 = (x0 + 1) % freq
        fy = ys - np.floor(ys)
        fx = xs - np.floor(xs)
        fy = fy * fy * (3.0 - 2.0 * fy)
        fx = fx * fx * (3.0 - 2.0 * fx)
        g00 = grid[np.ix_(y0, x0)]
        g01 = grid[np.ix_(y0, x1)]
        g10 = grid[np.ix_(y1, x0)]
        g11 = grid[np.ix_(y1, x1)]
        val = (g00 * (1.0 - fx)[None, :] + g01 * fx[None, :]) * (1.0 - fy)[:, None] + \
              (g10 * (1.0 - fx)[None, :] + g11 * fx[None, :]) * fy[:, None]
        acc += val * w
        w_sum += w
    return acc / max(1e-6, w_sum)


def _streak_noise(res, seed, x_freq=64, y_freq=6):
    rng = np.random.default_rng(seed)
    grid = rng.random((y_freq, x_freq), dtype=np.float32)
    ys = np.linspace(0.0, float(y_freq), res, endpoint=False, dtype=np.float32)
    xs = np.linspace(0.0, float(x_freq), res, endpoint=False, dtype=np.float32)
    y0 = np.floor(ys).astype(np.int32) % y_freq
    x0 = np.floor(xs).astype(np.int32) % x_freq
    y1 = (y0 + 1) % y_freq
    x1 = (x0 + 1) % x_freq
    fy = ys - np.floor(ys)
    fx = xs - np.floor(xs)
    fy = fy * fy * (3.0 - 2.0 * fy)
    fx = fx * fx * (3.0 - 2.0 * fx)
    g00 = grid[np.ix_(y0, x0)]
    g01 = grid[np.ix_(y0, x1)]
    g10 = grid[np.ix_(y1, x0)]
    g11 = grid[np.ix_(y1, x1)]
    return (g00 * (1.0 - fx)[None, :] + g01 * fx[None, :]) * (1.0 - fy)[:, None] + \
           (g10 * (1.0 - fx)[None, :] + g11 * fx[None, :]) * fy[:, None]


def _smoothstep(edge0, edge1, x):
    d = edge1 - edge0
    if abs(d) < 1e-6:
        return (x >= edge0).astype(np.float32)
    t = np.clip((x - edge0) / d, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _add_scratches(res, seed, count=160, len_px=(20, 120), width_px=(1.0, 2.6),
                   angle_deg_range=(-75.0, 75.0), wrap=True, v_range=(0.0, 1.0),
                   breakup_noise=None, clusters=0):
    rng = np.random.default_rng(seed)
    out = np.zeros((res, res), dtype=np.float32)

    cluster_centers = []
    if clusters > 0:
        for _ in range(clusters):
            cluster_centers.append((
                rng.uniform(0.0, float(res)),
                rng.uniform(v_range[0] * res, v_range[1] * res),
                rng.uniform(angle_deg_range[0], angle_deg_range[1]),
            ))

    for i in range(count):
        if cluster_centers and (i % 3 != 0):
            ccx, ccy, cang = cluster_centers[i % len(cluster_centers)]
            cx = ccx + rng.normal(0.0, 55.0 * (res / 2048.0))
            cy = ccy + rng.normal(0.0, 55.0 * (res / 2048.0))
            ang = math.radians(cang + rng.normal(0.0, 14.0))
        else:
            cx = rng.uniform(0.0, float(res))
            cy = rng.uniform(v_range[0] * res, v_range[1] * res)
            ang = math.radians(rng.uniform(angle_deg_range[0], angle_deg_range[1]))

        length = rng.uniform(len_px[0], len_px[1]) * (res / 2048.0)
        width = rng.uniform(width_px[0], width_px[1]) * (res / 2048.0)
        dx = math.cos(ang) * length * 0.5
        dy = math.sin(ang) * length * 0.5
        x0, y0 = cx - dx, cy - dy
        x1, y1 = cx + dx, cy + dy
        inten = rng.uniform(0.42, 1.0)

        pad = int(math.ceil(width * 2.5)) + 2
        ix0 = int(math.floor(min(x0, x1))) - pad
        ix1 = int(math.ceil(max(x0, x1))) + pad
        iy0 = int(math.floor(min(y0, y1))) - pad
        iy1 = int(math.ceil(max(y0, y1))) + pad

        if not wrap:
            ix0 = max(0, ix0)
            ix1 = min(res - 1, ix1)
            iy0 = max(0, iy0)
            iy1 = min(res - 1, iy1)
            if ix1 <= ix0 or iy1 <= iy0:
                continue

        xs = np.arange(ix0, ix1 + 1, dtype=np.float32)
        ys = np.arange(iy0, iy1 + 1, dtype=np.float32)
        gx, gy = np.meshgrid(xs, ys)

        vx = x1 - x0
        vy = y1 - y0
        l2 = vx * vx + vy * vy + 1e-6
        t = np.clip(((gx - x0) * vx + (gy - y0) * vy) / l2, 0.0, 1.0)
        px = x0 + t * vx
        py = y0 + t * vy
        # Subtle organic wobble along scratch path so gouges look jagged, not razor-straight
        wobble = np.sin(t * math.pi * rng.uniform(2.0, 5.5) + rng.uniform(0.0, 6.28)) * width * 0.42
        nx = -vy / math.sqrt(l2)
        ny = vx / math.sqrt(l2)
        dist = np.sqrt((gx - (px + nx * wobble)) ** 2 + (gy - (py + ny * wobble)) ** 2)
        taper = np.sin(t * math.pi)
        w_eff = np.maximum(0.55, width * (0.30 + 0.70 * taper))
        val = np.clip(1.0 - dist / w_eff, 0.0, 1.0) * (0.35 + 0.65 * taper) * inten

        if wrap:
            mx = xs.astype(np.int32) % res
            my = ys.astype(np.int32) % res
            out[np.ix_(my, mx)] = np.maximum(out[np.ix_(my, mx)], val)
        else:
            out[iy0:iy1 + 1, ix0:ix1 + 1] = np.maximum(out[iy0:iy1 + 1, ix0:ix1 + 1], val)

    if breakup_noise is not None:
        out = out * _smoothstep(0.28, 0.68, breakup_noise)
    return out


def _stamp_rivets(res, centers_uv, radius_px=4.6, wrap=True, add_weeps=False, streak_noise=None):
    # Returns (recess_ring, dome_center, ao_mask, weep_mask)
    ring_out = np.zeros((res, res), dtype=np.float32)
    dome_out = np.zeros((res, res), dtype=np.float32)
    ao_out = np.zeros((res, res), dtype=np.float32)
    weep_out = np.zeros((res, res), dtype=np.float32)
    r_px = radius_px * (res / 2048.0)
    pad = int(math.ceil(r_px * 2.6)) + 2

    for idx, (cu, cv) in enumerate(centers_uv):
        cx = cu * res
        cy = cv * res
        ix0 = int(math.floor(cx)) - pad
        ix1 = int(math.ceil(cx)) + pad
        iy0 = int(math.floor(cy)) - pad
        iy1 = int(math.ceil(cy)) + pad
        if not wrap:
            ix0 = max(0, ix0)
            ix1 = min(res - 1, ix1)
            iy0 = max(0, iy0)
            iy1 = min(res - 1, iy1)
            if ix1 <= ix0 or iy1 <= iy0:
                continue

        xs = np.arange(ix0, ix1 + 1, dtype=np.float32)
        ys = np.arange(iy0, iy1 + 1, dtype=np.float32)
        gx, gy = np.meshgrid(xs, ys)
        rr = np.sqrt((gx - cx) ** 2 + (gy - cy) ** 2) / max(1e-4, r_px)

        ring = np.exp(-((rr - 0.85) / 0.24) ** 2)
        dome = np.clip(1.0 - (rr / 0.62) ** 2, 0.0, 1.0)
        ao = np.exp(-((rr - 0.78) / 0.42) ** 2) * 0.84 + np.clip(1.0 - rr / 1.85, 0.0, 1.0) * 0.28

        if wrap:
            mx = xs.astype(np.int32) % res
            my = ys.astype(np.int32) % res
            ring_out[np.ix_(my, mx)] = np.maximum(ring_out[np.ix_(my, mx)], ring)
            dome_out[np.ix_(my, mx)] = np.maximum(dome_out[np.ix_(my, mx)], dome)
            ao_out[np.ix_(my, mx)] = np.maximum(ao_out[np.ix_(my, mx)], ao)
        else:
            ring_out[iy0:iy1 + 1, ix0:ix1 + 1] = np.maximum(ring_out[iy0:iy1 + 1, ix0:ix1 + 1], ring)
            dome_out[iy0:iy1 + 1, ix0:ix1 + 1] = np.maximum(dome_out[iy0:iy1 + 1, ix0:ix1 + 1], dome)
            ao_out[iy0:iy1 + 1, ix0:ix1 + 1] = np.maximum(ao_out[iy0:iy1 + 1, ix0:ix1 + 1], ao)

        # Occasional subtle dark downward oil/rain weep below selected fasteners
        if add_weeps and (idx % 3 == 0):
            drop_px = int((34 + (idx * 17) % 48) * (res / 2048.0))
            wx_pad = int(math.ceil(r_px * 1.9)) + 2
            wx0 = int(math.floor(cx)) - wx_pad
            wx1 = int(math.ceil(cx)) + wx_pad
            wy0 = int(math.floor(cy)) - drop_px
            wy1 = int(math.ceil(cy)) + 2
            if not wrap:
                wx0, wx1 = max(0, wx0), min(res - 1, wx1)
                wy0, wy1 = max(0, wy0), min(res - 1, wy1)
                if wx1 <= wx0 or wy1 <= wy0:
                    continue
            wxs = np.arange(wx0, wx1 + 1, dtype=np.float32)
            wys = np.arange(wy0, wy1 + 1, dtype=np.float32)
            wgx, wgy = np.meshgrid(wxs, wys)
            below = np.maximum(0.0, cy - wgy)
            top_fade = _smoothstep(cy + r_px * 0.5, cy - r_px * 0.6, wgy)
            w_rad = r_px * (0.75 + 0.95 * (below / max(1.0, float(drop_px))))
            w_val = top_fade * np.exp(-((wgx - cx) / w_rad) ** 2 * 1.6) * np.exp(-below / max(8.0, drop_px * 0.42)) * 0.65
            if wrap:
                wmx = wxs.astype(np.int32) % res
                wmy = wys.astype(np.int32) % res
                weep_out[np.ix_(wmy, wmx)] = np.maximum(weep_out[np.ix_(wmy, wmx)], w_val)
            else:
                weep_out[wy0:wy1 + 1, wx0:wx1 + 1] = np.maximum(weep_out[wy0:wy1 + 1, wx0:wx1 + 1], w_val)

    if streak_noise is not None and add_weeps:
        weep_out = weep_out * (0.55 + 0.45 * streak_noise)
    return ring_out, dome_out, np.clip(ao_out, 0.0, 1.0), np.clip(weep_out, 0.0, 1.0)


def _height_to_normal(height, strength=3.0, wrap=True):
    # Sobel 3x3 gradient for clean, artifact-free OpenGL tangent-space normal maps.
    if wrap:
        p = np.pad(height, 1, mode="wrap")
    else:
        p = np.pad(height, 1, mode="edge")

    tl = p[:-2, :-2]
    tc = p[:-2, 1:-1]
    tr = p[:-2, 2:]
    ml = p[1:-1, :-2]
    mr = p[1:-1, 2:]
    bl = p[2:, :-2]
    bc = p[2:, 1:-1]
    br = p[2:, 2:]

    dhdx = ((tr + 2.0 * mr + br) - (tl + 2.0 * ml + bl)) * (0.125 * strength)
    dhdy = ((bl + 2.0 * bc + br) - (tl + 2.0 * tc + tr)) * (0.125 * strength)

    nx = -dhdx
    ny = -dhdy
    nz = np.ones_like(height, dtype=np.float32)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    rgb = np.stack([
        nx * inv_len * 0.5 + 0.5,
        ny * inv_len * 0.5 + 0.5,
        nz * inv_len * 0.5 + 0.5,
    ], axis=-1)
    return np.clip(rgb, 0.0, 1.0)


def _save_and_load_image(name, rgb_arr, colorspace="sRGB"):
    # Note: For 8-bit float_buffer=False images in Blender 5.3, pixels.foreach_set()
    # writes directly to the file's colorspace (sRGB for sRGB PNGs, linear for Non-Color).
    # Do NOT pre-linearize sRGB arrays or Blender will double-darken the PNG on disk.
    os.makedirs(TEX_V6_DIR, exist_ok=True)
    h, w, _ = rgb_arr.shape
    rgba = np.ones((h, w, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(rgb_arr, 0.0, 1.0)

    tmp_img = bpy.data.images.new(name + "_tmp", width=w, height=h, alpha=False, float_buffer=False)
    tmp_img.colorspace_settings.name = colorspace
    tmp_img.pixels.foreach_set(rgba.ravel())
    fpath = os.path.join(TEX_V6_DIR, f"{name}.png")
    tmp_img.filepath_raw = fpath
    tmp_img.file_format = "PNG"
    tmp_img.save()
    bpy.data.images.remove(tmp_img)

    img = bpy.data.images.load(fpath, check_existing=False)
    img.name = name
    img.colorspace_settings.name = colorspace
    img.pack()
    return img


def _build_armor_and_foot_textures(res=2048):
    # Authentic ILM Rogue One weathered military durasteel:
    #   MAT_ARMOR      base sRGB ~ (0.42, 0.43, 0.44) cool battleship-slate grey
    #   MAT_ARMOR_DARK base sRGB ~ (0.29, 0.30, 0.32) dark gunmetal-slate accent
    #   MAT_FOOT       darker wet gunmetal + coastal salt-spray + sand/mud splash + gouges
    u = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)
    U, V = np.meshgrid(u, v)

    n_macro = _fbm_2d(res, seed=601, octaves=(4, 8, 16), weights=(0.45, 0.33, 0.22))
    n_mid = _fbm_2d(res, seed=607, octaves=(16, 32, 64), weights=(0.38, 0.34, 0.28))
    n_grain = _fbm_2d(res, seed=613, octaves=(32, 64, 128, 256), weights=(0.22, 0.28, 0.28, 0.22))
    n_chip = _fbm_2d(res, seed=619, octaves=(32, 64, 128, 256), weights=(0.25, 0.30, 0.27, 0.18))
    n_brush = _streak_noise(res, seed=623, x_freq=16, y_freq=256) * 0.65 + \
              _streak_noise(res, seed=629, x_freq=32, y_freq=128) * 0.35
    n_streaks = _streak_noise(res, seed=631, x_freq=96, y_freq=6) * 0.48 + \
                _streak_noise(res, seed=637, x_freq=192, y_freq=11) * 0.34 + \
                _streak_noise(res, seed=641, x_freq=320, y_freq=18) * 0.18

    # Staggered 4-row multi-panel Imperial hull plating
    h_seams = (0.03, 0.29, 0.56, 0.81)
    v_seams_by_row = [
        (0.07, 0.35, 0.64, 0.89),
        (0.18, 0.49, 0.76, 0.96),
        (0.04, 0.28, 0.58, 0.84),
        (0.14, 0.43, 0.71, 0.93),
    ]
    tone_table = [
        ( 0.055, -0.046,  0.026, -0.038,  0.018),
        (-0.042,  0.052, -0.055,  0.034, -0.024),
        ( 0.038, -0.032,  0.055, -0.048,  0.022),
        (-0.050,  0.036, -0.028,  0.048, -0.038),
    ]

    row_id = np.full((res, res), 3, dtype=np.int32)
    row_id[(V >= h_seams[0]) & (V < h_seams[1])] = 0
    row_id[(V >= h_seams[1]) & (V < h_seams[2])] = 1
    row_id[(V >= h_seams[2]) & (V < h_seams[3])] = 2

    seam_core = np.zeros((res, res), dtype=np.float32)
    seam_ao_bleed = np.zeros((res, res), dtype=np.float32)
    edge_band = np.zeros((res, res), dtype=np.float32)
    seam_drip = np.zeros((res, res), dtype=np.float32)
    panel_tone = np.zeros((res, res), dtype=np.float32)
    rivet_centers = []

    # Horizontal recessed hairline seams (~3-5 px core + soft AO bleed + heavy tropical rain leaks)
    for pos in h_seams:
        dv = np.minimum(np.abs(V - pos), 1.0 - np.abs(V - pos))
        seam_core = np.maximum(seam_core, 1.0 - _smoothstep(0.00055, 0.00145, dv))
        seam_ao_bleed = np.maximum(seam_ao_bleed, np.exp(-dv / 0.0078) * 0.82)
        edge_band = np.maximum(edge_band, np.exp(-((dv - 0.0034) / 0.0028) ** 2))

        below = np.mod(pos - V, 1.0)
        leak_mask = (below > 0.0012) & (below < 0.25)
        leak_env = np.exp(-below / 0.072) * np.clip((n_streaks - 0.28) * 2.15, 0.0, 1.0)
        thick_leak = np.exp(-below / 0.140) * np.clip((n_streaks - 0.54) * 2.90, 0.0, 1.0) * 0.90
        seam_drip = np.maximum(seam_drip, np.where(leak_mask, np.maximum(leak_env, thick_leak), 0.0))

    # Vertical seams per row + corner/edge fastener bolt grids
    for r_idx, vs_list in enumerate(v_seams_by_row):
        rmask = (row_id == r_idx)
        col_idx = np.zeros((res, res), dtype=np.int32)
        h_bot = h_seams[r_idx]
        h_top = h_seams[(r_idx + 1) % len(h_seams)]
        for vpos in vs_list:
            col_idx += (U >= vpos).astype(np.int32)
            du = np.minimum(np.abs(U - vpos), 1.0 - np.abs(U - vpos))
            v_core = 1.0 - _smoothstep(0.00055, 0.00145, du)
            v_bleed = np.exp(-du / 0.0070) * 0.74
            v_edge = np.exp(-((du - 0.0034) / 0.0028) ** 2) * 0.92
            seam_core = np.where(rmask, np.maximum(seam_core, v_core), seam_core)
            seam_ao_bleed = np.where(rmask, np.maximum(seam_ao_bleed, v_bleed), seam_ao_bleed)
            edge_band = np.where(rmask, np.maximum(edge_band, v_edge), edge_band)

            for sgn_u in (-1.0, 1.0):
                ru = (vpos + sgn_u * 0.014) % 1.0
                for off_v in (0.015, 0.036):
                    rivet_centers.append((ru, (h_bot + off_v) % 1.0))
                    rivet_centers.append((ru, (h_top - off_v) % 1.0))
                mid_v = (h_bot + 0.5 * ((h_top - h_bot) % 1.0)) % 1.0
                rivet_centers.append((ru, mid_v))

        for ci in range(len(vs_list) + 1):
            panel_tone = np.where(rmask & (col_idx == ci), tone_table[r_idx][ci], panel_tone)

    # Secondary recessed access hatches with exact mitered rectangle SDF (zero corner overshoot)
    sub_hatches = [
        (0.41, 0.55, 0.09, 0.21, -0.026),
        (0.24, 0.39, 0.36, 0.48,  0.024),
        (0.66, 0.79, 0.62, 0.74, -0.024),
        (0.49, 0.63, 0.85, 0.96,  0.022),
    ]
    for u0, u1, v0, v1, h_tone in sub_hatches:
        uc, vc = 0.5 * (u0 + u1), 0.5 * (v0 + v1)
        hu, hv = 0.5 * (u1 - u0), 0.5 * (v1 - v0)
        sd_rect = np.maximum(np.abs(U - uc) - hu, np.abs(V - vc) - hv)
        d_box = np.abs(sd_rect)
        seam_core = np.maximum(seam_core, (1.0 - _smoothstep(0.00045, 0.00125, d_box)) * 0.90)
        seam_ao_bleed = np.maximum(seam_ao_bleed, np.exp(-d_box / 0.0052) * 0.58)
        edge_band = np.maximum(edge_band, np.exp(-((d_box - 0.0028) / 0.0022) ** 2) * 0.78)
        panel_tone = np.where(sd_rect < 0.0, panel_tone + h_tone, panel_tone)
        for cu in (u0 + 0.011, u1 - 0.011):
            for cv in (v0 + 0.011, v1 - 0.011):
                rivet_centers.append((cu % 1.0, cv % 1.0))

    rivet_ring, rivet_dome, rivet_ao, rivet_weep = _stamp_rivets(
        res, rivet_centers, radius_px=4.4, wrap=True, add_weeps=True, streak_noise=n_streaks
    )

    # Organic combat & abrasion scratches across armor plates
    armor_scratches = _add_scratches(
        res, seed=653, count=155, len_px=(18, 105), width_px=(0.9, 2.2),
        angle_deg_range=(-82.0, 82.0), wrap=True, breakup_noise=n_chip, clusters=18
    )

    # Crisp bare-steel metallic edge chipping right next to panel borders
    chip_noise = n_chip * 0.66 + n_grain * 0.34
    edge_chips = edge_band * _smoothstep(0.45, 0.67, chip_noise) * (1.0 - seam_core * 0.92)
    chip_spots = _smoothstep(0.77, 0.89, n_chip) * _smoothstep(0.54, 0.76, n_mid) * 0.42
    bare_steel = np.clip(edge_chips * 1.18 + armor_scratches * 0.78 + chip_spots, 0.0, 1.0)

    # Heavy vertical tropical rain streaks & oily soot leaks
    rain_streaks = np.clip((n_streaks - 0.40) * 1.95, 0.0, 1.0) * (0.45 + 0.55 * n_macro)
    oil_grime = np.clip(
        seam_core * 0.74 +
        seam_ao_bleed * 0.36 +
        seam_drip * 0.58 +
        rivet_ao * 0.38 +
        rivet_weep * 0.42 +
        rain_streaks * 0.25,
        0.0, 0.88
    )

    surf_var = (n_macro - 0.5) * 0.072 + (n_mid - 0.5) * 0.052 + (n_grain - 0.5) * 0.044 + \
               (n_brush - 0.5) * 0.024 + panel_tone

    # --- MAT_ARMOR: Medium-dark cool ILM battleship-slate durasteel (mean sRGB ~0.42, 0.43, 0.44) ---
    paint_r = 0.460 + surf_var
    paint_g = 0.470 + surf_var
    paint_b = 0.482 + surf_var

    soot_r, soot_g, soot_b = 0.165, 0.162, 0.158
    steel_r = 0.66 + (n_grain - 0.5) * 0.08
    steel_g = 0.68 + (n_grain - 0.5) * 0.08
    steel_b = 0.71 + (n_grain - 0.5) * 0.08

    g_mix = np.clip(oil_grime * 0.70, 0.0, 0.80)
    r = paint_r * (1.0 - g_mix) + soot_r * g_mix
    g = paint_g * (1.0 - g_mix) + soot_g * g_mix
    b = paint_b * (1.0 - g_mix) + soot_b * g_mix

    c_mix = np.clip(bare_steel * 0.84, 0.0, 0.88)
    r = r * (1.0 - c_mix) + steel_r * c_mix
    g = g * (1.0 - c_mix) + steel_g * c_mix
    b = b * (1.0 - c_mix) + steel_b * c_mix
    albedo_armor = np.clip(np.stack([r, g, b], axis=-1), 0.0, 1.0)

    # --- MAT_ARMOR_DARK: Darker cool military gunmetal-slate (mean sRGB ~0.29, 0.30, 0.32) ---
    dark_var = (n_macro - 0.5) * 0.056 + (n_mid - 0.5) * 0.042 + (n_grain - 0.5) * 0.036 + \
               (n_brush - 0.5) * 0.020 + panel_tone * 0.80
    dg_mix = np.clip(oil_grime * 0.74, 0.0, 0.82)
    dr = (0.325 + dark_var) * (1.0 - dg_mix) + 0.112 * dg_mix
    dg = (0.336 + dark_var) * (1.0 - dg_mix) + 0.116 * dg_mix
    db = (0.358 + dark_var) * (1.0 - dg_mix) + 0.125 * dg_mix

    dc_mix = np.clip(bare_steel * 0.85, 0.0, 0.88)
    dr = dr * (1.0 - dc_mix) + (steel_r * 0.86) * dc_mix
    dg = dg * (1.0 - dc_mix) + (steel_g * 0.87) * dc_mix
    db = db * (1.0 - dc_mix) + (steel_b * 0.89) * dc_mix
    albedo_dark = np.clip(np.stack([dr, dg, db], axis=-1), 0.0, 1.0)

    # --- Armor Normal & ORM (shared cleanly by MAT_ARMOR and MAT_ARMOR_DARK) ---
    height_armor = (
        n_grain * 0.12 +
        n_brush * 0.07 +
        panel_tone * 0.85 +
        rivet_dome * 0.24 -
        seam_core * 0.88 -
        rivet_ring * 0.56 -
        bare_steel * 0.14 -
        armor_scratches * 0.24
    )
    normal_armor = _height_to_normal(height_armor, strength=3.4, wrap=True)

    ao_armor = np.clip(
        1.0 - seam_core * 0.62 - seam_ao_bleed * 0.25 - rivet_ao * 0.36 - seam_drip * 0.24 -
        rivet_weep * 0.16 - np.clip(0.50 - n_macro, 0.0, 0.50) * 0.16,
        0.32, 1.0
    )
    # Painted durasteel roughness ~0.46..0.78; bare chipped steel drops to ~0.28..0.36; grime rises to ~0.82
    rough_armor = 0.58 + (n_macro - 0.5) * 0.15 + (n_mid - 0.5) * 0.12 + (n_grain - 0.5) * 0.09 + oil_grime * 0.20
    rough_armor = rough_armor * (1.0 - bare_steel * 0.66) + 0.29 * (bare_steel * 0.66)
    rough_armor = np.clip(rough_armor, 0.26, 0.88)

    # Painted steel metallic ~0.22..0.48; chipped bare edges spike up to ~0.80!
    metal_armor = 0.34 + (n_mid - 0.5) * 0.14 + (n_grain - 0.5) * 0.08 - oil_grime * 0.20
    metal_armor = metal_armor * (1.0 - bare_steel * 0.86) + 0.80 * (bare_steel * 0.86)
    metal_armor = np.clip(metal_armor, 0.08, 0.84)
    orm_armor = np.stack([ao_armor, rough_armor, metal_armor], axis=-1)

    # --- MAT_FOOT (2048x2048): Darker wet gunmetal + coastal salt-spray + mud/sand splash + gouges ---
    n_foot_m = _fbm_2d(res, seed=673, octaves=(4, 8, 16, 32), weights=(0.38, 0.30, 0.20, 0.12))
    n_foot_f = _fbm_2d(res, seed=677, octaves=(32, 64, 128, 256), weights=(0.24, 0.28, 0.26, 0.22))
    n_splash = _fbm_2d(res, seed=683, octaves=(12, 24, 48, 96), weights=(0.32, 0.30, 0.22, 0.16))
    n_water = _streak_noise(res, seed=691, x_freq=88, y_freq=5) * 0.58 + \
              _streak_noise(res, seed=697, x_freq=180, y_freq=10) * 0.42

    # Clustered, noise-broken steep coastal impact scrapes & abrasion scuffs (no sterile pick-up sticks!)
    foot_gouges = _add_scratches(
        res, seed=701, count=195, len_px=(24, 155), width_px=(1.6, 4.6),
        angle_deg_range=(58.0, 122.0), wrap=True, breakup_noise=n_foot_f, clusters=24
    )
    foot_scuffs = _add_scratches(
        res, seed=709, count=110, len_px=(16, 85), width_px=(1.4, 3.8),
        angle_deg_range=(-35.0, 35.0), wrap=True, breakup_noise=n_chip, clusters=16
    )
    foot_wear_marks = np.clip(foot_gouges * 0.95 + foot_scuffs * 0.72, 0.0, 1.0)

    # Coastal mud & Scarif beach sand splash concentrated near lower foot edges (wrapped V=0..0.28 / 0.92..1.0)
    v_dist_low = np.minimum(V, 1.0 - V)
    low_band = np.exp(-((v_dist_low / 0.23) ** 1.45))
    mud_mask = np.clip(
        low_band * _smoothstep(0.30, 0.62, n_splash * 0.70 + n_foot_m * 0.30) * 1.15 +
        _smoothstep(0.68, 0.86, n_splash) * (0.26 + 0.58 * low_band),
        0.0, 0.92
    )
    sand_mask = mud_mask * _smoothstep(0.42, 0.70, n_foot_f * 0.62 + n_foot_m * 0.38)

    # Whitish-grey coastal salt-spray mottling & dried mineral runoff across mid/upper gunmetal
    salt_rings = _smoothstep(0.50, 0.76, n_foot_m * 0.56 + n_water * 0.44)
    salt_mask = np.clip(salt_rings * (1.0 - mud_mask * 0.60) * 0.64, 0.0, 0.65)
    wet_mask = np.clip(_smoothstep(0.44, 0.74, n_water * 0.56 + (1.0 - n_foot_m) * 0.44) * (1.0 - mud_mask * 0.78), 0.0, 0.76)

    foot_base_var = (n_foot_m - 0.5) * 0.072 + (n_foot_f - 0.5) * 0.048 + panel_tone * 0.55
    fr = 0.310 + foot_base_var - wet_mask * 0.072 - oil_grime * 0.115
    fg = 0.318 + foot_base_var - wet_mask * 0.072 - oil_grime * 0.115
    fb = 0.332 + foot_base_var - wet_mask * 0.068 - oil_grime * 0.105

    # Chalky coastal sea-salt patina
    fr = fr * (1.0 - salt_mask * 0.58) + 0.58 * (salt_mask * 0.58)
    fg = fg * (1.0 - salt_mask * 0.58) + 0.58 * (salt_mask * 0.58)
    fb = fb * (1.0 - salt_mask * 0.58) + 0.56 * (salt_mask * 0.58)

    # Wet coastal dark silt & subtle dried Scarif grey-sand dust (authentic ILM 33813/33817 tone)
    mud_r, mud_g, mud_b = 0.33, 0.32, 0.30
    snd_r, snd_g, snd_b = 0.50, 0.47, 0.43
    dirt_r = mud_r * (1.0 - sand_mask) + snd_r * sand_mask
    dirt_g = mud_g * (1.0 - sand_mask) + snd_g * sand_mask
    dirt_b = mud_b * (1.0 - sand_mask) + snd_b * sand_mask

    m_blend = np.clip(mud_mask * 0.46, 0.0, 0.50)
    fr = fr * (1.0 - m_blend) + dirt_r * m_blend
    fg = fg * (1.0 - m_blend) + dirt_g * m_blend
    fb = fb * (1.0 - m_blend) + dirt_b * m_blend

    # Heavy gouged bare-steel wear scratches & chipped edges cutting cleanly through paint & mud
    foot_steel = np.clip(foot_wear_marks * 0.92 + edge_chips * 0.82, 0.0, 1.0)
    fr = fr * (1.0 - foot_steel * 0.84) + (steel_r * 0.92) * (foot_steel * 0.84)
    fg = fg * (1.0 - foot_steel * 0.84) + (steel_g * 0.93) * (foot_steel * 0.84)
    fb = fb * (1.0 - foot_steel * 0.84) + (steel_b * 0.95) * (foot_steel * 0.84)
    albedo_foot = np.clip(np.stack([fr, fg, fb], axis=-1), 0.0, 1.0)

    height_foot = (
        n_foot_f * 0.16 +
        n_brush * 0.06 +
        mud_mask * (0.14 + 0.18 * n_foot_f) -
        seam_core * 0.74 -
        rivet_ring * 0.44 -
        foot_wear_marks * 0.50
    )
    normal_foot = _height_to_normal(height_foot, strength=3.6, wrap=True)

    ao_foot = np.clip(1.0 - seam_core * 0.58 - rivet_ao * 0.30 - mud_mask * 0.22 - foot_wear_marks * 0.24, 0.30, 1.0)
    rough_foot = 0.55 + (n_foot_m - 0.5) * 0.14 - wet_mask * 0.20 + salt_mask * 0.28
    rough_foot = rough_foot * (1.0 - m_blend) + (0.85 + 0.08 * sand_mask) * m_blend
    rough_foot = rough_foot * (1.0 - foot_steel * 0.72) + 0.28 * (foot_steel * 0.72)
    rough_foot = np.clip(rough_foot, 0.24, 0.95)

    metal_foot = 0.44 + wet_mask * 0.12 - salt_mask * 0.26
    metal_foot = metal_foot * (1.0 - m_blend) + 0.04 * m_blend
    metal_foot = metal_foot * (1.0 - foot_steel * 0.86) + 0.82 * (foot_steel * 0.86)
    metal_foot = np.clip(metal_foot, 0.03, 0.86)
    orm_foot = np.stack([ao_foot, rough_foot, metal_foot], axis=-1)

    return (
        _save_and_load_image("ATACT_Armor_Albedo", albedo_armor, "sRGB"),
        _save_and_load_image("ATACT_Armor_Dark_Albedo", albedo_dark, "sRGB"),
        _save_and_load_image("ATACT_Armor_Normal", normal_armor, "Non-Color"),
        _save_and_load_image("ATACT_Armor_ORM", orm_armor, "Non-Color"),
        _save_and_load_image("ATACT_Foot_Albedo", albedo_foot, "sRGB"),
        _save_and_load_image("ATACT_Foot_Normal", normal_foot, "Non-Color"),
        _save_and_load_image("ATACT_Foot_ORM", orm_foot, "Non-Color"),
    )


def _build_imperial_cargo_stencil(U, V, n_flake, n_fine, n_scratch):
    # Iconic Rogue One AT-ACT distressed off-white Imperial half-circle & cog-block cargo stencil
    # Mapped in planar cargo UV space (U=0..1 length 13.00m, V=0..1 height 6.35m -> 2.05:1 aspect).
    # Aspect-corrected radius so the arch renders circular in 3D world space around (U=0.50, V=0.66)
    # cleanly bracketing the upper-center port (0.500, 0.741) between the outer capsule ports (0.291, 0.709).
    aspect_u = 1.96
    dx = (U - 0.50) * aspect_u
    dy = V - 0.66
    r = np.sqrt(dx * dx + dy * dy)

    # 1. Bold continuous outer semicircular industrial arch (r ~ 0.146..0.228, symmetric 208-deg upper sweep)
    # Use angle measured from +V top crown (0 deg = top, -90 = left, +90 = right) to avoid +/-180 branch wrap.
    ang_top = np.degrees(np.arctan2(dx, dy))
    outer_ring = _smoothstep(0.140, 0.147, r) * (1.0 - _smoothstep(0.224, 0.232, r))
    arch_sweep = 1.0 - _smoothstep(99.0, 105.0, np.abs(ang_top))
    # Subtle fine radial Imperial cog-ring notch detail along outer rim (keeps arch bold & continuous!)
    cog_notch1 = (1.0 - _smoothstep(2.0, 3.2, np.abs(ang_top - 48.0))) * _smoothstep(0.198, 0.206, r)
    cog_notch2 = (1.0 - _smoothstep(2.0, 3.2, np.abs(ang_top + 48.0))) * _smoothstep(0.198, 0.206, r)
    outer_arc = outer_ring * arch_sweep * (1.0 - 0.80 * cog_notch1) * (1.0 - 0.80 * cog_notch2)

    # 2. Inner partial Imperial cog-hub & geometric block mark inside the arch (matching ILM 33813.webp!)
    inner_ring = _smoothstep(0.058, 0.064, r) * (1.0 - _smoothstep(0.106, 0.112, r))
    inner_sweep = 1.0 - _smoothstep(86.0, 92.0, np.abs(ang_top))
    vert_bar = (1.0 - _smoothstep(0.017, 0.022, np.abs(dx - 0.014))) * \
               _smoothstep(-0.072, -0.065, dy) * (1.0 - _smoothstep(0.088, 0.095, dy))
    horiz_lug = (1.0 - _smoothstep(0.015, 0.020, np.abs(dy - 0.014))) * \
                _smoothstep(-0.088, -0.082, dx) * (1.0 - _smoothstep(0.030, 0.036, dx))
    inner_cut = 1.0 - _smoothstep(0.026, 0.032, np.sqrt((dx + 0.036) ** 2 + (dy - 0.024) ** 2))
    inner_glyph = np.clip(
        np.maximum(inner_ring * inner_sweep, np.maximum(vert_bar, horiz_lug)) * (1.0 - inner_cut * 0.90),
        0.0, 1.0
    )

    # 3. Secondary lower distressed cargo badge mark (around U=0.50, V=0.37)
    bx = (U - 0.505) * aspect_u
    by = V - 0.375
    badge_outer = (1.0 - _smoothstep(0.088, 0.095, np.abs(bx))) * (1.0 - _smoothstep(0.040, 0.046, np.abs(by)))
    badge_hole = (1.0 - _smoothstep(0.030, 0.036, np.abs(bx - 0.010))) * (1.0 - _smoothstep(0.017, 0.023, np.abs(by)))
    badge_stripe = (1.0 - _smoothstep(0.112, 0.119, np.abs(bx))) * (1.0 - _smoothstep(0.009, 0.013, np.abs(by + 0.056)))
    lower_mark = np.clip(np.maximum(badge_outer * (1.0 - badge_hole * 0.88), badge_stripe) * 0.68, 0.0, 1.0)

    # 4. Distressed industrial ID tick-bars near upper-left corner (above left louvers)
    tick_marks = np.zeros_like(U)
    for ti, tv in enumerate((0.835, 0.805, 0.775, 0.745)):
        tw = 0.015 if ti != 2 else 0.010
        t_u = 1.0 - _smoothstep(tw, tw + 0.0025, np.abs(U - 0.128))
        t_v = 1.0 - _smoothstep(0.0055, 0.0075, np.abs(V - tv))
        tick_marks = np.maximum(tick_marks, t_u * t_v * 0.76)

    raw_stencil = np.clip(np.maximum(np.maximum(outer_arc, inner_glyph), np.maximum(lower_mark, tick_marks)), 0.0, 1.0)

    # Distressed paint-flaking & wear mask (~36-42% flaked/scratched away to burnt-ochre beneath!)
    flake_field = n_flake * 0.64 + n_fine * 0.36
    keep_paint = _smoothstep(0.39, 0.50, flake_field)
    lower_fade = 0.66 + 0.34 * _smoothstep(0.28, 0.66, V)
    scratch_cut = np.clip(n_scratch * 1.15, 0.0, 0.90)
    worn_alpha = raw_stencil * keep_paint * lower_fade * (1.0 - scratch_cut * 0.85)
    worn_alpha = np.clip(worn_alpha * (0.72 + 0.28 * n_fine), 0.0, 0.92)
    return worn_alpha


def _build_cargo_and_cradle_textures(res=2048):
    # Iconic Rogue One burnt-ochre cargo bay + faded white Imperial half-circle stencil:
    #   MAT_CARGO  base sRGB ~ (0.68, 0.44, 0.25) with warm sun-bleached center-top & #58331B grime borders
    #   MAT_CRADLE base sRGB ~ (0.56, 0.35, 0.19) darker oiled & soot-streaked lower belly cradle
    u = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)
    U, V = np.meshgrid(u, v)

    n_macro = _fbm_2d(res, seed=811, octaves=(4, 8, 16, 32), weights=(0.38, 0.30, 0.20, 0.12))
    n_mid = _fbm_2d(res, seed=821, octaves=(16, 32, 64, 128), weights=(0.30, 0.30, 0.24, 0.16))
    n_fine = _fbm_2d(res, seed=827, octaves=(64, 128, 256), weights=(0.36, 0.36, 0.28))
    n_flake = _fbm_2d(res, seed=839, octaves=(12, 24, 48, 96), weights=(0.34, 0.30, 0.22, 0.14))
    n_streaks = _streak_noise(res, seed=853, x_freq=80, y_freq=5) * 0.45 + \
                _streak_noise(res, seed=857, x_freq=180, y_freq=10) * 0.35 + \
                _streak_noise(res, seed=859, x_freq=340, y_freq=18) * 0.20

    cargo_scratches = _add_scratches(
        res, seed=863, count=190, len_px=(20, 145), width_px=(1.0, 2.8),
        angle_deg_range=(-78.0, 78.0), wrap=False, breakup_noise=n_fine, clusters=20
    )

    # 1. Burnt-ochre base with warm dusty sun-bleaching in center-top
    sun_bleach = np.exp(-(((U - 0.50) / 0.44) ** 2 + ((V - 0.64) / 0.40) ** 2))
    mottle = (n_macro - 0.5) * 0.105 + (n_mid - 0.5) * 0.068 + (n_fine - 0.5) * 0.032

    base_r = 0.688 + 0.095 * sun_bleach + mottle
    base_g = 0.515 + 0.112 * sun_bleach + mottle * 0.84
    base_b = 0.362 + 0.120 * sun_bleach + mottle * 0.70

    # 2. Recessed panel seam grooves & perimeter border fasteners
    seam_mask = np.zeros((res, res), dtype=np.float32)
    seam_ao = np.zeros((res, res), dtype=np.float32)
    for hpos in (0.065, 0.935):
        dv = np.abs(V - hpos)
        seam_mask = np.maximum(seam_mask, 1.0 - _smoothstep(0.0006, 0.0017, dv))
        seam_ao = np.maximum(seam_ao, np.exp(-dv / 0.0085) * 0.62)
    for vpos in (0.050, 0.225, 0.775, 0.950):
        du = np.abs(U - vpos)
        in_inner = (V >= 0.064) & (V <= 0.936)
        w_s = 1.0 if vpos in (0.050, 0.950) else 0.72
        seam_mask = np.maximum(seam_mask, np.where(in_inner, (1.0 - _smoothstep(0.0005, 0.0015, du)) * w_s, 0.0))
        seam_ao = np.maximum(seam_ao, np.where(in_inner, np.exp(-du / 0.0070) * 0.46 * w_s, 0.0))

    cargo_rivets = []
    for ru in np.linspace(0.08, 0.92, 13):
        cargo_rivets.append((float(ru), 0.042))
        cargo_rivets.append((float(ru), 0.958))
    for rv in np.linspace(0.14, 0.86, 6):
        cargo_rivets.append((0.030, float(rv)))
        cargo_rivets.append((0.970, float(rv)))
    c_riv_ring, c_riv_dome, c_riv_ao, c_riv_weep = _stamp_rivets(
        res, cargo_rivets, radius_px=4.2, wrap=False, add_weeps=True, streak_noise=n_streaks
    )

    # 3. Apply iconic distressed faded-white Imperial half-circle cargo stencil ONTO burnt-ochre paint
    stencil_alpha = _build_imperial_cargo_stencil(U, V, n_flake, n_fine, cargo_scratches)
    st_r = 0.855 + (n_fine - 0.5) * 0.065
    st_g = 0.822 + (n_fine - 0.5) * 0.060
    st_b = 0.752 + (n_fine - 0.5) * 0.055

    r = base_r * (1.0 - stencil_alpha) + st_r * stencil_alpha
    g = base_g * (1.0 - stencil_alpha) + st_g * stencil_alpha
    b = base_b * (1.0 - stencil_alpha) + st_b * stencil_alpha

    # 4. Heavy dark hydraulic oil & tropical rain streaks from the carved winch ports + upper overhang
    # Aligned 1:1 to v6 carved cargo winch ports (upper capsules 0.291/0.709, upper-center 0.500,
    # lower round ports 0.380/0.620) plus soft upper rain runoff near 0.38/0.62.
    oil_streaks = np.zeros((res, res), dtype=np.float32)
    port_ao = np.zeros((res, res), dtype=np.float32)
    winch_ports = [
        (0.291, 0.650, 0.024, 0.58, 0.92),
        (0.709, 0.650, 0.024, 0.58, 0.90),
        (0.380, 0.328, 0.021, 0.36, 0.88),
        (0.620, 0.328, 0.021, 0.36, 0.86),
        (0.500, 0.724, 0.017, 0.40, 0.72),
        # Soft tropical rain runoff washes along mid-upper stencil flanks
        (0.380, 0.680, 0.018, 0.44, 0.46),
        (0.620, 0.680, 0.018, 0.44, 0.44),
    ]
    for idx_p, (su, sv, width_u, drop_v, inten) in enumerate(winch_ports):
        below = np.maximum(0.0, sv - V)
        top_feather = _smoothstep(sv + 0.016, sv - 0.026, V)
        w_fan = width_u * (1.0 + below * 1.65)
        # Organic asymmetric oil meander & chaotic multi-streak breakup (no synthetic tri-fork lines!)
        meander = (n_mid - 0.5) * 0.018 * np.sqrt(below + 0.01) + \
                  np.sin(below * (14.0 + idx_p * 3.1) + idx_p * 1.7) * 0.0045 * below
        u_shift = U - su + meander
        core_drip = np.exp(-((u_shift / (w_fan * 0.72)) ** 2) * 2.1) * np.exp(-below / max(0.05, drop_v * 0.50))
        off_s = (0.58 if (idx_p % 2 == 0) else -0.54) * width_u
        side_drip = np.exp(-(((u_shift - off_s) / (w_fan * 0.45)) ** 2) * 2.8) * np.exp(-below / max(0.04, drop_v * 0.36)) * 0.72
        wash = np.exp(-((u_shift / (w_fan * 1.65)) ** 2) * 1.2) * np.exp(-below / max(0.06, drop_v * 0.72)) * 0.52
        filament = 0.25 + 1.05 * np.clip((n_streaks - 0.22) * 1.55, 0.0, 1.0)
        streak = top_feather * np.maximum(np.maximum(core_drip, side_drip), wash) * inten * filament
        oil_streaks = np.maximum(oil_streaks, streak)

        dr = np.sqrt(((U - su) / (width_u * 1.15)) ** 2 + ((V - sv) / (width_u * 2.05)) ** 2)
        port_ao = np.maximum(port_ao, np.exp(-dr * dr * 1.7) * (0.56 if inten > 0.7 else 0.32))

    # Top overhang shadow grime, dark #58331B rust-brown lower/side borders & tropical rain runoff
    top_grime = np.exp(-((1.0 - V) / 0.088)) * (0.50 + 0.50 * n_mid)
    bot_grime = np.exp(-(V / 0.135)) * (0.54 + 0.46 * n_macro)
    side_grime = (np.exp(-(U / 0.075)) + np.exp(-((1.0 - U) / 0.075))) * (0.44 + 0.56 * n_mid)
    top_rain = np.exp(-((1.0 - V) / 0.25)) * np.clip((n_streaks - 0.36) * 2.1, 0.0, 1.0) * 0.52
    louver_grime = (np.exp(-((U - 0.115) / 0.055) ** 2) + np.exp(-((U - 0.885) / 0.055) ** 2)) * \
                   _smoothstep(0.12, 0.20, V) * (1.0 - _smoothstep(0.76, 0.84, V)) * (0.28 + 0.36 * n_streaks)

    # Blend darker rust-brown #58331B (0.345, 0.200, 0.106) along borders & grime wash
    border_grime = np.clip(
        top_grime * 0.62 + bot_grime * 0.72 + side_grime * 0.48 + top_rain * 0.52 + louver_grime * 0.48 + seam_ao * 0.45,
        0.0, 0.86
    )
    rust_r, rust_g, rust_b = 0.345, 0.200, 0.106
    r = r * (1.0 - border_grime * 0.68) + rust_r * (border_grime * 0.68)
    g = g * (1.0 - border_grime * 0.70) + rust_g * (border_grime * 0.70)
    b = b * (1.0 - border_grime * 0.72) + rust_b * (border_grime * 0.72)

    # Blend heavy dark hydraulic oil & soot streaks ON TOP (dark oily umber-black #24170E)
    oil_mix = np.clip(oil_streaks * 0.84 + seam_mask * 0.64 + c_riv_ao * 0.35 + c_riv_weep * 0.35, 0.0, 0.88)
    r = r * (1.0 - oil_mix) + 0.155 * oil_mix
    g = g * (1.0 - oil_mix) + 0.110 * oil_mix
    b = b * (1.0 - oil_mix) + 0.078 * oil_mix

    # 5. Chipped bare-durasteel edge wear strictly around outer perimeter (U<0.05, U>0.95, V<0.06, V>0.94) & seams
    u_edge = np.minimum(U, 1.0 - U)
    v_edge = np.minimum(V, 1.0 - V)
    perim_u = 1.0 - _smoothstep(0.010, 0.052, u_edge)
    perim_v = 1.0 - _smoothstep(0.012, 0.062, v_edge)
    perim_zone = np.maximum(perim_u, perim_v)
    chip_pattern = _smoothstep(0.42, 0.66, n_flake * 0.55 + n_fine * 0.45)
    seam_chip = np.exp(-((seam_ao - 0.34) / 0.16) ** 2) * _smoothstep(0.56, 0.76, n_fine) * 0.52
    lower_scrapes = cargo_scratches * (0.35 + 0.65 * (1.0 - _smoothstep(0.06, 0.52, V)))
    cargo_chip = np.clip(perim_zone * chip_pattern * 1.18 + seam_chip + lower_scrapes * 0.62, 0.0, 0.92)

    steel_r = 0.45 + (n_fine - 0.5) * 0.08
    steel_g = 0.46 + (n_fine - 0.5) * 0.08
    steel_b = 0.48 + (n_fine - 0.5) * 0.08
    r = r * (1.0 - cargo_chip * 0.86) + steel_r * (cargo_chip * 0.86)
    g = g * (1.0 - cargo_chip * 0.86) + steel_g * (cargo_chip * 0.86)
    b = b * (1.0 - cargo_chip * 0.86) + steel_b * (cargo_chip * 0.86)
    albedo_cargo = np.clip(np.stack([r, g, b], axis=-1), 0.0, 1.0)

    # Cargo Normal & ORM
    height_cargo = (
        n_mid * 0.14 +
        n_fine * 0.12 +
        stencil_alpha * 0.055 +
        c_riv_dome * 0.22 -
        seam_mask * 0.82 -
        c_riv_ring * 0.48 -
        cargo_chip * 0.28 -
        lower_scrapes * 0.18
    )
    normal_cargo = _height_to_normal(height_cargo, strength=2.9, wrap=False)

    ao_cargo = np.clip(
        1.0 - top_grime * 0.48 - bot_grime * 0.42 - side_grime * 0.26 -
        port_ao * 0.54 - seam_mask * 0.52 - seam_ao * 0.22 - c_riv_ao * 0.30,
        0.30, 1.0
    )
    rough_cargo = 0.72 + (n_macro - 0.5) * 0.13 + (n_fine - 0.5) * 0.08 + border_grime * 0.14 + stencil_alpha * 0.08
    rough_cargo = rough_cargo * (1.0 - oil_streaks * 0.44) + 0.44 * (oil_streaks * 0.44)
    rough_cargo = rough_cargo * (1.0 - cargo_chip * 0.72) + 0.34 * (cargo_chip * 0.72)
    rough_cargo = np.clip(rough_cargo, 0.28, 0.95)

    metal_cargo = 0.06 - border_grime * 0.03 - stencil_alpha * 0.03
    metal_cargo = metal_cargo * (1.0 - cargo_chip * 0.88) + 0.76 * (cargo_chip * 0.88)
    metal_cargo = np.clip(metal_cargo, 0.02, 0.82)
    orm_cargo = np.stack([ao_cargo, rough_cargo, metal_cargo], axis=-1)

    # --- MAT_CRADLE (2048x2048 Albedo + 1024x1024 Dedicated Normal & ORM) ---
    # Darker, heavily oiled & soot-streaked rust-ochre (~0.56, 0.35, 0.19) for stepped lower belly cradle
    n_c_streaks = _streak_noise(res, seed=877, x_freq=92, y_freq=5) * 0.52 + \
                  _streak_noise(res, seed=881, x_freq=210, y_freq=10) * 0.48
    cradle_scratches = _add_scratches(
        res, seed=887, count=160, len_px=(18, 130), width_px=(1.1, 3.0),
        angle_deg_range=(-82.0, 82.0), wrap=False, breakup_noise=n_fine, clusters=16
    )

    c_mottle = (n_macro - 0.5) * 0.095 + (n_mid - 0.5) * 0.065 + (n_fine - 0.5) * 0.030
    cr = 0.610 + c_mottle
    cg = 0.390 + c_mottle * 0.80
    cb = 0.218 + c_mottle * 0.64

    # Heavy vertical hydraulic oil & exhaust soot drips pouring down from under the cargo lock rail
    # Aligned cleanly with the 3 carved vertical cradle vent slots (global U ~ 0.372, 0.500, 0.628)
    cradle_oil = np.exp(-((1.0 - V) / 0.34)) * np.clip((n_c_streaks - 0.26) * 2.05, 0.0, 1.0) * 0.74
    for idx_c, (su, w_c, inten_c) in enumerate(((0.372, 0.032, 0.78), (0.500, 0.030, 0.82), (0.628, 0.032, 0.76), (0.260, 0.024, 0.48), (0.740, 0.024, 0.46))):
        c_meander = (n_mid - 0.5) * 0.016 + np.sin((1.0 - V) * (10.0 + idx_c * 2.7)) * 0.004
        du = np.abs(U - su + c_meander) / (w_c * (1.0 + (1.0 - V) * 0.65))
        slot_oil = np.exp(-(du * du) * 1.9) * _smoothstep(0.99, 0.80, V) * (0.28 + 0.95 * np.clip((n_c_streaks - 0.22) * 1.5, 0.0, 1.0)) * inten_c
        cradle_oil = np.maximum(cradle_oil, slot_oil)

    c_top_shadow = np.exp(-((1.0 - V) / 0.13)) * (0.58 + 0.42 * n_mid)
    c_bot_grime = np.exp(-(V / 0.15)) * (0.56 + 0.44 * n_macro)
    c_side_grime = (np.exp(-(U / 0.075)) + np.exp(-((1.0 - U) / 0.075))) * (0.44 + 0.56 * n_mid)

    # Recessed horizontal step seam across the stepped cradle apron
    c_seam = 1.0 - _smoothstep(0.0008, 0.0022, np.abs(V - 0.68))
    c_seam_ao = np.exp(-np.abs(V - 0.68) / 0.015) * 0.62

    c_rust = np.clip(c_top_shadow * 0.62 + c_bot_grime * 0.66 + c_side_grime * 0.44 + c_seam_ao * 0.40, 0.0, 0.88)
    cr = cr * (1.0 - c_rust * 0.64) + 0.295 * (c_rust * 0.64)
    cg = cg * (1.0 - c_rust * 0.66) + 0.168 * (c_rust * 0.66)
    cb = cb * (1.0 - c_rust * 0.68) + 0.090 * (c_rust * 0.68)

    c_oil_mix = np.clip(cradle_oil * 0.80 + c_seam * 0.60, 0.0, 0.86)
    cr = cr * (1.0 - c_oil_mix) + 0.130 * c_oil_mix
    cg = cg * (1.0 - c_oil_mix) + 0.092 * c_oil_mix
    cb = cb * (1.0 - c_oil_mix) + 0.065 * c_oil_mix

    # Chipped bare-steel edge wear strictly along cradle perimeter & lower lip
    c_perim = np.maximum(1.0 - _smoothstep(0.010, 0.055, u_edge), 1.0 - _smoothstep(0.014, 0.095, V))
    c_seam_chip = np.exp(-((np.abs(V - 0.68) - 0.004) / 0.004) ** 2) * _smoothstep(0.54, 0.74, n_fine) * 0.65
    c_chip = np.clip(c_perim * chip_pattern * 1.18 + c_seam_chip + cradle_scratches * 0.65, 0.0, 0.90)
    cr = cr * (1.0 - c_chip * 0.85) + (steel_r * 0.90) * (c_chip * 0.85)
    cg = cg * (1.0 - c_chip * 0.85) + (steel_g * 0.90) * (c_chip * 0.85)
    cb = cb * (1.0 - c_chip * 0.85) + (steel_b * 0.92) * (c_chip * 0.85)
    albedo_cradle = np.clip(np.stack([cr, cg, cb], axis=-1), 0.0, 1.0)

    # Dedicated 1024x1024 Cradle Normal & ORM (zero cargo stencil/winch bleed!)
    h_crd = (n_mid * 0.14 + n_fine * 0.12 - c_seam * 0.78 - c_chip * 0.26 - cradle_scratches * 0.18)[::2, ::2]
    normal_cradle = _height_to_normal(h_crd, strength=2.6, wrap=False)

    ao_crd = np.clip(1.0 - c_top_shadow * 0.52 - c_bot_grime * 0.44 - c_seam_ao * 0.40 - cradle_oil * 0.28, 0.28, 1.0)[::2, ::2]
    rough_crd = 0.74 + (n_macro - 0.5) * 0.13 + c_rust * 0.12
    rough_crd = rough_crd * (1.0 - cradle_oil * 0.48) + 0.42 * (cradle_oil * 0.48)
    rough_crd = rough_crd * (1.0 - c_chip * 0.72) + 0.34 * (c_chip * 0.72)
    rough_crd = np.clip(rough_crd, 0.28, 0.95)[::2, ::2]

    metal_crd = (0.06 - c_rust * 0.03) * (1.0 - c_chip * 0.88) + 0.74 * (c_chip * 0.88)
    metal_crd = np.clip(metal_crd, 0.02, 0.80)[::2, ::2]
    orm_cradle = np.stack([ao_crd, rough_crd, metal_crd], axis=-1)

    return (
        _save_and_load_image("ATACT_Cargo_Albedo", albedo_cargo, "sRGB"),
        _save_and_load_image("ATACT_Cargo_Normal", normal_cargo, "Non-Color"),
        _save_and_load_image("ATACT_Cargo_ORM", orm_cargo, "Non-Color"),
        _save_and_load_image("ATACT_Cradle_Albedo", albedo_cradle, "sRGB"),
        _save_and_load_image("ATACT_Cradle_Normal", normal_cradle, "Non-Color"),
        _save_and_load_image("ATACT_Cradle_ORM", orm_cradle, "Non-Color"),
    )


def _build_mech_textures(res=1024):
    # Heavy cast-iron / oily CNC-machined gunmetal steel:
    #   base sRGB ~ (0.18, 0.19, 0.21), roughness ~0.34..0.62, metallic ~0.68..0.86
    u = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, 1.0, res, endpoint=False, dtype=np.float32)
    U, V = np.meshgrid(u, v)

    n_macro = _fbm_2d(res, seed=911, octaves=(4, 8, 16, 32), weights=(0.38, 0.30, 0.20, 0.12))
    n_micro = _fbm_2d(res, seed=919, octaves=(32, 64, 128), weights=(0.34, 0.36, 0.30))
    n_groove = _streak_noise(res, seed=929, x_freq=18, y_freq=220) * 0.65 + \
               _streak_noise(res, seed=937, x_freq=180, y_freq=24) * 0.35
    n_oil = _fbm_2d(res, seed=941, octaves=(6, 12, 24), weights=(0.44, 0.34, 0.22))

    # Subtle machined structural grooves & flange seams
    groove_mask = np.zeros((res, res), dtype=np.float32)
    groove_ao = np.zeros((res, res), dtype=np.float32)
    for gpos in (0.12, 0.38, 0.62, 0.88):
        dv = np.minimum(np.abs(V - gpos), 1.0 - np.abs(V - gpos))
        groove_mask = np.maximum(groove_mask, 1.0 - _smoothstep(0.0012, 0.0032, dv))
        groove_ao = np.maximum(groove_ao, np.exp(-dv / 0.015) * 0.72)
    for upos in (0.25, 0.75):
        du = np.minimum(np.abs(U - upos), 1.0 - np.abs(U - upos))
        groove_mask = np.maximum(groove_mask, (1.0 - _smoothstep(0.0010, 0.0026, du)) * 0.75)
        groove_ao = np.maximum(groove_ao, np.exp(-du / 0.012) * 0.55)

    mech_scratches = _add_scratches(
        res, seed=947, count=110, len_px=(16, 82), width_px=(1.0, 2.2),
        angle_deg_range=(-85.0, 85.0), wrap=True, breakup_noise=n_micro, clusters=14
    )

    crevice = np.clip(groove_mask * 0.75 + groove_ao * 0.45 + np.clip(0.46 - n_macro, 0.0, 0.46) * 0.65, 0.0, 0.88)
    edge_polish = np.clip(mech_scratches * 0.70 + np.clip((n_groove - 0.65) * 2.2, 0.0, 1.0) * 0.35, 0.0, 1.0)

    var = (n_macro - 0.5) * 0.055 + (n_micro - 0.5) * 0.036 + (n_groove - 0.5) * 0.032
    r = (0.188 + var) * (1.0 - crevice * 0.56) + 0.072 * (crevice * 0.56) + edge_polish * 0.105
    g = (0.198 + var) * (1.0 - crevice * 0.56) + 0.076 * (crevice * 0.56) + edge_polish * 0.110
    b = (0.218 + var) * (1.0 - crevice * 0.56) + 0.085 * (crevice * 0.56) + edge_polish * 0.118
    albedo = np.clip(np.stack([r, g, b], axis=-1), 0.0, 1.0)

    height = n_micro * 0.18 + n_groove * 0.18 - groove_mask * 0.75 - mech_scratches * 0.22
    normal = _height_to_normal(height, strength=3.0, wrap=True)

    # Baked crevice AO, oily sheen roughness ~0.34..0.62, high steel metallic ~0.68..0.86
    ao = np.clip(1.0 - groove_mask * 0.55 - groove_ao * 0.30 - np.clip(0.48 - n_macro, 0.0, 0.48) * 0.30, 0.42, 1.0)
    oil_slick = _smoothstep(0.42, 0.72, n_oil)
    rough = 0.49 + (n_macro - 0.5) * 0.14 + (n_micro - 0.5) * 0.08 + crevice * 0.12 - oil_slick * 0.12 - edge_polish * 0.11
    rough = np.clip(rough, 0.32, 0.64)

    metal = 0.78 + (n_micro - 0.5) * 0.08 + edge_polish * 0.08 - crevice * 0.12
    metal = np.clip(metal, 0.66, 0.88)
    orm = np.stack([ao, rough, metal], axis=-1)

    return (
        _save_and_load_image("ATACT_Mech_Albedo", albedo, "sRGB"),
        _save_and_load_image("ATACT_Mech_Normal", normal, "Non-Color"),
        _save_and_load_image("ATACT_Mech_ORM", orm, "Non-Color"),
    )


def _make_pbr_material(name, img_albedo, img_normal, img_orm, normal_str=0.84):
    mat = bpy.data.materials.new(name)
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (520, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (180, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_alb = nt.nodes.new("ShaderNodeTexImage")
    tex_alb.image = img_albedo
    tex_alb.location = (-380, 260)
    nt.links.new(tex_alb.outputs["Color"], bsdf.inputs["Base Color"])

    # Single packed ORM Non-Color sampler -> SeparateColor (R=AO, G=Roughness, B=Metallic)
    tex_orm = nt.nodes.new("ShaderNodeTexImage")
    tex_orm.image = img_orm
    tex_orm.location = (-380, -20)
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    sep.mode = "RGB"
    sep.location = (-80, -20)
    nt.links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    gltf_grp_name = "glTF Material Output"
    if gltf_grp_name not in bpy.data.node_groups:
        ng = bpy.data.node_groups.new(gltf_grp_name, "ShaderNodeTree")
        ng.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    ao_node = nt.nodes.new("ShaderNodeGroup")
    ao_node.node_tree = bpy.data.node_groups[gltf_grp_name]
    ao_node.location = (180, -340)
    nt.links.new(sep.outputs["Red"], ao_node.inputs["Occlusion"])

    tex_nrm = nt.nodes.new("ShaderNodeTexImage")
    tex_nrm.image = img_normal
    tex_nrm.location = (-380, -320)
    nrm_map = nt.nodes.new("ShaderNodeNormalMap")
    nrm_map.inputs["Strength"].default_value = normal_str
    nrm_map.location = (-80, -320)
    nt.links.new(tex_nrm.outputs["Color"], nrm_map.inputs["Color"])
    nt.links.new(nrm_map.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def _make_visor_material():
    mat = bpy.data.materials.new("ATACT_Visor_Red")
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.14, 0.004, 0.004, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.10
    bsdf.inputs["Roughness"].default_value = 0.08
    bsdf.inputs["Emission Color"].default_value = (1.0, 0.020, 0.012, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 4.5
    return mat


def _make_deep_cavity_material():
    mat = bpy.data.materials.new("ATACT_Deep_Cavity")
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    bsdf.inputs["Base Color"].default_value = (0.014, 0.015, 0.018, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.05
    bsdf.inputs["Roughness"].default_value = 0.94
    return mat


def build_all_v6_materials():
    arm_alb, arm_d_alb, arm_nrm, arm_orm, ft_alb, ft_nrm, ft_orm = _build_armor_and_foot_textures(2048)
    crg_alb, crg_nrm, crg_orm, crd_alb, crd_nrm, crd_orm = _build_cargo_and_cradle_textures(2048)
    mch_alb, mch_nrm, mch_orm = _build_mech_textures(1024)

    return [
        _make_pbr_material("ATACT_Hull_Armor", arm_alb, arm_nrm, arm_orm, normal_str=0.86),
        _make_pbr_material("ATACT_Cargo_Ochre", crg_alb, crg_nrm, crg_orm, normal_str=0.84),
        _make_pbr_material("ATACT_Cargo_Cradle", crd_alb, crd_nrm, crd_orm, normal_str=0.84),
        _make_pbr_material("ATACT_Dark_Mechanical", mch_alb, mch_nrm, mch_orm, normal_str=0.82),
        _make_visor_material(),
        _make_pbr_material("ATACT_Armor_Accent", arm_d_alb, arm_nrm, arm_orm, normal_str=0.84),
        _make_deep_cavity_material(),
        _make_pbr_material("ATACT_Foot_Weathered", ft_alb, ft_nrm, ft_orm, normal_str=0.90),
    ]
