import os
import math
import shutil
from collections import defaultdict, deque

import bpy
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from mathutils import Vector

REPO = r"C:\Users\roese\Documents\godot-squadrons"
FOTG_DIR = os.path.join(REPO, "assets", "fotg")
SRC_GLB = os.path.join(FOTG_DIR, "firespray.glb")
CLEAN_ALB_SRC = os.path.join(FOTG_DIR, "firespray_0.jpg")
CLEAN_NRM_SRC = os.path.join(FOTG_DIR, "firespray_1.jpg")
CLEAN_ORM_SRC = os.path.join(FOTG_DIR, "firespray_2.jpg")
CLEAN_EMI_SRC = os.path.join(FOTG_DIR, "firespray_3.jpg")

OUT_JANGO_GLB = os.path.join(FOTG_DIR, "firespray.glb")
OUT_BOBA_GLB = os.path.join(FOTG_DIR, "firespray_boba.glb")

SCRATCH = r"C:\Users\roese\.t3\userdata\providers\antigravity\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch"
TMP_DIR = os.path.join(REPO, "tools", "_tmp_firespray_v0234")
SIZE = 2048


def _fbm_2d(h, w, octaves=5, base_freq=8, seed=42):
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w), dtype=np.float32)
    amp = 0.55
    tot = 0.0
    for oi in range(octaves):
        f = max(2, int(base_freq * (2 ** oi)))
        grid = rng.random((f, f), dtype=np.float32)
        im = Image.fromarray((grid * 255.0).astype(np.uint8), mode="L")
        up = np.asarray(im.resize((w, h), Image.BICUBIC), dtype=np.float32) / 255.0
        out += up * amp
        tot += amp
        amp *= 0.52
    return out / max(1e-6, tot)


def _dilate_mask(mask_f, radius_px=5):
    im = Image.fromarray(np.clip(mask_f * 255.0, 0, 255).astype(np.uint8), mode="L")
    for _ in range(max(1, radius_px // 2)):
        im = im.filter(ImageFilter.MaxFilter(5))
    return np.asarray(im, dtype=np.float32) / 255.0


def _soft_mask(mask_f, blur_r=1.2):
    im = Image.fromarray(np.clip(mask_f * 255.0, 0, 255).astype(np.uint8), mode="L")
    if blur_r > 0.01:
        im = im.filter(ImageFilter.GaussianBlur(radius=blur_r))
    return np.asarray(im, dtype=np.float32) / 255.0


def _load_clean_sources():
    alb_src = Image.open(CLEAN_ALB_SRC).convert("RGB").resize((SIZE, SIZE), Image.LANCZOS)
    nrm_src = Image.open(CLEAN_NRM_SRC).convert("RGB").resize((SIZE, SIZE), Image.LANCZOS)
    orm_src = Image.open(CLEAN_ORM_SRC).convert("RGB").resize((SIZE, SIZE), Image.LANCZOS)
    emi_src = Image.open(CLEAN_EMI_SRC).convert("RGB").resize((SIZE, SIZE), Image.LANCZOS)

    alb = np.asarray(alb_src, dtype=np.float32) / 255.0
    nrm = np.asarray(nrm_src, dtype=np.float32) / 255.0
    orm = np.asarray(orm_src, dtype=np.float32) / 255.0
    emi = np.asarray(emi_src, dtype=np.float32) / 255.0
    return alb, nrm, orm, emi


def _extract_uv_region_masks(obj):
    """
    Classify every polygon of firespray.glb by exact connected UV island + 3D bounds & normal.
    Returns crisp 2048x2048 float32 masks + 3D position maps in UV space!
    """
    me = obj.data
    uv_layer = me.uv_layers.active.data
    wm = obj.matrix_world
    wm3 = wm.to_3x3()

    def qv(uv):
        return (round(uv.x * 2048), round(uv.y * 2048))

    edge_to_polys = defaultdict(list)
    poly_uvs = []
    for pi, p in enumerate(me.polygons):
        qpts = [qv(uv_layer[li].uv) for li in p.loop_indices]
        poly_uvs.append(qpts)
        n = len(qpts)
        for k in range(n):
            a, b = qpts[k], qpts[(k + 1) % n]
            key = (a, b) if a <= b else (b, a)
            edge_to_polys[key].append(pi)

    visited = [False] * len(me.polygons)
    islands = []
    for pi in range(len(me.polygons)):
        if visited[pi]:
            continue
        q = deque([pi])
        visited[pi] = True
        comp = []
        while q:
            cur = q.popleft()
            comp.append(cur)
            qpts = poly_uvs[cur]
            n = len(qpts)
            for k in range(n):
                a, b = qpts[k], qpts[(k + 1) % n]
                key = (a, b) if a <= b else (b, a)
                for nb in edge_to_polys[key]:
                    if not visited[nb]:
                        visited[nb] = True
                        q.append(nb)
        islands.append(comp)

    # Sort islands identically to diagnostic order (by UV area descending)
    isl_data = []
    for comp in islands:
        pts3 = []
        us, vs = [], []
        uv_area = 0.0
        nrm_sum = Vector((0, 0, 0))
        for pi in comp:
            p = me.polygons[pi]
            nrm_sum += (wm3 @ p.normal) * p.area
            puv = [uv_layer[li].uv for li in p.loop_indices]
            for li in p.loop_indices:
                uv = uv_layer[li].uv
                us.append(uv.x)
                vs.append(1.0 - uv.y)
                pts3.append(wm @ me.vertices[me.loops[li].vertex_index].co)
            for k in range(1, len(puv) - 1):
                ax, ay = puv[k].x - puv[0].x, puv[k].y - puv[0].y
                bx, by = puv[k + 1].x - puv[0].x, puv[k + 1].y - puv[0].y
                uv_area += 0.5 * abs(ax * by - ay * bx)
        if not pts3:
            continue
        xs = [p.x for p in pts3]
        ys = [p.y for p in pts3]
        zs = [p.z for p in pts3]
        nn = nrm_sum.normalized() if nrm_sum.length > 1e-6 else Vector((0, 0, 0))
        isl_data.append({
            "comp": comp,
            "area": uv_area,
            "u0": min(us), "u1": max(us),
            "v0": min(vs), "v1": max(vs),
            "x0": min(xs), "x1": max(xs),
            "y0": min(ys), "y1": max(ys),
            "z0": min(zs), "z1": max(zs),
            "nx": nn.x, "ny": nn.y, "nz": nn.z,
        })
    isl_data.sort(key=lambda d: d["area"], reverse=True)

    # Create mask canvases
    zone_names = [
        "skirt",          # Curved elliptical baseplate/skirt (front face + top crown + outer lip)
        "spine",          # Main forward fuselage spine, nose & lower tail
        "collar",         # Cockpit collar ring & dorsal crown step
        "wing_blade",     # Horizontal stabilizer wing panels
        "wing_cuff",      # Curved wing leading-edge cuffs & root fairings
        "wing_hub",       # Circular wing gimbal hub drum sockets
        "rear_mech",      # Dark rear engine bay, mechanical belly & thrusters
        "canopy_glass",   # Glossy smoked cockpit canopy glass
        "cannons_greeb",  # Lower twin blaster cannons, sensor masts & mechanical greebles
    ]
    canvases = {z: Image.new("L", (SIZE, SIZE), 0) for z in zone_names}
    draws = {z: ImageDraw.Draw(canvases[z]) for z in zone_names}

    # Also rasterize EXACT per-pixel barycentric 3D world coords (|X|, Y, Z) in float32!
    # (Eliminates triangle sawtooth edges on every racing stripe, wing band & collar chevron!)
    pos_x = np.zeros((SIZE, SIZE), dtype=np.float32)
    pos_y = np.zeros((SIZE, SIZE), dtype=np.float32)
    pos_z = np.zeros((SIZE, SIZE), dtype=np.float32)
    pos_valid = np.zeros((SIZE, SIZE), dtype=np.uint8)

    def _raster_tri_3d(u0, v0, p0, u1, v1, p1, u2, v2, p2):
        x0 = u0 * (SIZE - 1)
        y0 = (1.0 - v0) * (SIZE - 1)
        x1 = u1 * (SIZE - 1)
        y1 = (1.0 - v1) * (SIZE - 1)
        x2 = u2 * (SIZE - 1)
        y2 = (1.0 - v2) * (SIZE - 1)
        minx = max(0, int(math.floor(min(x0, x1, x2))))
        maxx = min(SIZE - 1, int(math.ceil(max(x0, x1, x2))))
        miny = max(0, int(math.floor(min(y0, y1, y2))))
        maxy = min(SIZE - 1, int(math.ceil(max(y0, y1, y2))))
        if maxx < minx or maxy < miny:
            return
        denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(denom) < 1e-8:
            return
        inv_d = 1.0 / denom
        xs_g = np.arange(minx, maxx + 1, dtype=np.float32)[None, :]
        ys_g = np.arange(miny, maxy + 1, dtype=np.float32)[:, None]
        w0 = ((y1 - y2) * (xs_g - x2) + (x2 - x1) * (ys_g - y2)) * inv_d
        w1 = ((y2 - y0) * (xs_g - x2) + (x0 - x2) * (ys_g - y2)) * inv_d
        w2 = 1.0 - w0 - w1
        inside = (w0 >= -0.002) & (w1 >= -0.002) & (w2 >= -0.002)
        if not np.any(inside):
            return
        px_v = w0 * p0.x + w1 * p1.x + w2 * p2.x
        py_v = w0 * p0.y + w1 * p1.y + w2 * p2.y
        pz_v = w0 * p0.z + w1 * p1.z + w2 * p2.z
        sx = pos_x[miny:maxy + 1, minx:maxx + 1]
        sy = pos_y[miny:maxy + 1, minx:maxx + 1]
        sz = pos_z[miny:maxy + 1, minx:maxx + 1]
        sv = pos_valid[miny:maxy + 1, minx:maxx + 1]
        sx[inside] = np.abs(px_v[inside])
        sy[inside] = py_v[inside]
        sz[inside] = pz_v[inside]
        sv[inside] = 1

    for idx, d in enumerate(isl_data):
        # Determine semantic zone for this UV island
        max_abs_x = max(abs(d["x0"]), abs(d["x1"]))
        uc = 0.5 * (d["u0"] + d["u1"])
        vc = 0.5 * (d["v0"] + d["v1"])

        # Exact verified hero island assignments from 3D/UV diagnostic:
        if idx in (0, 3, 17):
            zone = "skirt"
        elif idx in (1, 5):
            zone = "spine"
        elif idx in (6, 8):
            zone = "collar"
        elif idx in (9,):
            zone = "wing_hub"
        elif idx in (16, 27):
            zone = "wing_cuff"
        elif idx in (7, 13, 15, 18, 21, 23):
            zone = "wing_blade"
        elif idx in (2, 4, 10, 11, 12, 14, 19, 20, 22, 24, 25, 26):
            zone = "rear_mech"
        elif 0.91 <= uc <= 0.98 and 0.35 <= vc <= 0.41:
            zone = "canopy_glass"
        else:
            # Automatic 3D classification for small detail/greeble islands (idx >= 28)
            if max_abs_x > 3.75 and 1.6 <= d["z0"] and d["z1"] <= 3.7:
                zone = "wing_blade"
            elif d["y0"] > 1.25 and d["ny"] > 0.35:
                zone = "rear_mech"
            elif d["z1"] < -5.8 and max_abs_x < 1.3 and d["y1"] < -0.5:
                zone = "cannons_greeb"
            elif d["y0"] > 0.35 and max_abs_x > 2.2 and d["ny"] < -0.35:
                zone = "skirt"
            elif d["ny"] < -0.25 and max_abs_x <= 2.3 and d["z0"] > -7.5 and d["z1"] < 5.5:
                zone = "spine"
            else:
                zone = "cannons_greeb"

        dr = draws[zone]
        for pi in d["comp"]:
            p = me.polygons[pi]
            uvs = []
            uvf = []
            pts_w = []
            for li in p.loop_indices:
                uv = uv_layer[li].uv
                px = int(max(0, min(SIZE - 1, round(uv.x * (SIZE - 1)))))
                py = int(max(0, min(SIZE - 1, round((1.0 - uv.y) * (SIZE - 1)))))
                uvs.append((px, py))
                uvf.append((uv.x, uv.y))
                pts_w.append(wm @ me.vertices[me.loops[li].vertex_index].co)
            if len(uvs) >= 3:
                dr.polygon(uvs, fill=255)
                for k in range(1, len(uvs) - 1):
                    _raster_tri_3d(
                        uvf[0][0], uvf[0][1], pts_w[0],
                        uvf[k][0], uvf[k][1], pts_w[k],
                        uvf[k + 1][0], uvf[k + 1][1], pts_w[k + 1],
                    )

    # Dilate masks gently so mipmaps & UV seams NEVER bleed background grey!
    masks = {}
    for z in zone_names:
        raw = np.asarray(canvases[z], dtype=np.float32) / 255.0
        masks[z] = raw

    # Smoothly pad pos_arr 6px past UV island borders so dilated stripes never drop to 0
    pos_arr = np.stack([
        np.clip(pos_x / 7.4, 0.0, 1.0),
        np.clip((pos_y + 3.6) / 7.2, 0.0, 1.0),
        np.clip((pos_z + 8.1) / 16.2, 0.0, 1.0),
    ], axis=-1)
    valid_m = (pos_valid > 0)
    for _ in range(6):
        inv = ~valid_m
        if not np.any(inv):
            break
        acc = np.zeros_like(pos_arr)
        cnt = np.zeros((SIZE, SIZE), dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            sh_v = np.roll(np.roll(valid_m, dy, axis=0), dx, axis=1)
            sh_p = np.roll(np.roll(pos_arr, dy, axis=0), dx, axis=1)
            acc += sh_p * sh_v[..., None]
            cnt += sh_v.astype(np.float32)
        fill_now = inv & (cnt > 0.5)
        pos_arr[fill_now] = acc[fill_now] / cnt[fill_now, None]
        valid_m |= fill_now

    return masks, pos_arr


def _paint_liveries(alb_src, nrm_src, orm_src, emi_src, masks, pos_arr):
    """
    Paint two film-accurate 2048x2048 AAA PBR liveries on top of the clean source panel shading:
      1) Jango Fett's Slave I (Episode II: Attack of the Clones)
      2) Boba Fett's Slave I  (Episode V: ESB / The Mandalorian / Book of Boba Fett)
    """
    H, W = SIZE, SIZE
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u = xx / float(W)
    v = yy / float(H)

    # Extract clean source luminance/detail shading from firespray_0.jpg (ZERO grid lines!)
    src_luma = alb_src[..., 0] * 0.299 + alb_src[..., 1] * 0.587 + alb_src[..., 2] * 0.114
    # Detect existing crisp dark panel lines & recesses from normal map gradient + albedo contrast
    nrm_dx = np.abs(nrm_src[..., 0] - 0.5) * 2.0
    nrm_dy = np.abs(nrm_src[..., 1] - 0.5) * 2.0
    seam_edge = np.clip(np.sqrt(nrm_dx * nrm_dx + nrm_dy * nrm_dy) * 3.8, 0.0, 1.0)
    seam_blur = _soft_mask(seam_edge, blur_r=2.4)

    # Extract local shading detail (normalize each region around its mean so panel lines & AO transfer cleanly!)
    alb_blur = np.asarray(
        Image.fromarray(np.clip(src_luma * 255.0, 0, 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(radius=38)),
        dtype=np.float32
    ) / 255.0
    detail_ratio = np.clip(src_luma / np.maximum(0.18, alb_blur), 0.58, 1.32)
    # Blend broad AO from clean ORM red channel + subtle source luminance contrast
    ao_clean = np.clip(orm_src[..., 0], 0.35, 1.0)
    panel_shading = np.clip(detail_ratio * (0.76 + 0.24 * ao_clean), 0.48, 1.24)

    # Detect exact canopy glass mask (bright magenta low-roughness box in firespray_2.jpg + canopy island)
    orm_r = orm_src[..., 0]
    orm_g = orm_src[..., 1]
    orm_b = orm_src[..., 2]
    glass_from_orm = ((orm_g < 0.22) & (orm_b > 0.45) & (u > 0.90) & (v > 0.34) & (v < 0.42)).astype(np.float32)
    m_glass = np.clip(np.maximum(masks["canopy_glass"], glass_from_orm), 0.0, 1.0)
    m_glass_d = _dilate_mask(m_glass, 6)

    # Detect exact original yellow tactical markings in firespray_0.jpg (wingtips & upper trim)
    orig_yellow = ((alb_src[..., 0] > 0.62) & (alb_src[..., 1] > 0.50) & (alb_src[..., 2] < 0.32)).astype(np.float32)
    orig_yellow_d = _dilate_mask(orig_yellow, 3)

    # Dilated non-overlapping priority masks (so zero grey bleed along any UV edge!)
    m_skirt = _dilate_mask(masks["skirt"], 6)
    m_spine = _dilate_mask(masks["spine"], 6)
    m_collar = _dilate_mask(masks["collar"], 6)
    m_wblade = _dilate_mask(masks["wing_blade"], 6)
    m_wcuff = _dilate_mask(masks["wing_cuff"], 6)
    m_whub = _dilate_mask(masks["wing_hub"], 6)
    m_rear = _dilate_mask(masks["rear_mech"], 6)
    m_greeb = _dilate_mask(masks["cannons_greeb"], 6)

    # 3D coordinates reconstructed per UV pixel:
    abs_x = pos_arr[..., 0] * 7.4            # 0..7.4m from centerline
    world_y = pos_arr[..., 1] * 7.2 - 3.6    # -3.6 front .. +3.6 rear
    world_z = pos_arr[..., 2] * 16.2 - 8.1   # -8.1 bottom nose .. +8.1 top skirt crest

    # Multi-scale organic weathering, streaks & CRISP high-frequency paint chipping (ZERO soft cloud blobs!)
    n_macro = _fbm_2d(H, W, octaves=4, base_freq=7, seed=101)
    n_med = _fbm_2d(H, W, octaves=5, base_freq=26, seed=202)
    n_fine = _fbm_2d(H, W, octaves=4, base_freq=84, seed=303)
    n_chip_hi = _fbm_2d(H, W, octaves=5, base_freq=92, seed=404)
    n_chip_micro = _fbm_2d(H, W, octaves=3, base_freq=188, seed=606)
    seam_tight = _soft_mask(seam_edge, blur_r=0.95)
    # Directional vertical/reentry grime streaks
    n_streak_raw = _fbm_2d(H // 5, W, octaves=4, base_freq=34, seed=505)
    n_streak = np.asarray(
        Image.fromarray((n_streak_raw * 255.0).astype(np.uint8), mode="L").resize((W, H), Image.BICUBIC),
        dtype=np.float32
    ) / 255.0

    # Shared clean 2K Normal Map (zero grid lines, subtly sharpened from clean firespray_1.jpg)
    nrm_out = nrm_src.copy()
    # Add ultra-subtle surface micro-grain to normal map (outside glass)
    micro_gx = (np.roll(n_fine, -1, axis=1) - np.roll(n_fine, 1, axis=1)) * 0.14 * (1.0 - m_glass_d)
    micro_gy = (np.roll(n_fine, -1, axis=0) - np.roll(n_fine, 1, axis=0)) * 0.14 * (1.0 - m_glass_d)
    nrm_out[..., 0] = np.clip(nrm_out[..., 0] + micro_gx, 0.0, 1.0)
    nrm_out[..., 1] = np.clip(nrm_out[..., 1] + micro_gy, 0.0, 1.0)

    # Shared clean Engine Emissive Map (electric Slave I ice-blue ion plasma with cobalt halo + white-cyan core!)
    emi_luma = np.max(emi_src, axis=-1)
    emi_outer = np.clip((emi_luma - 0.10) / 0.90, 0.0, 1.0)
    emi_blur = _soft_mask(emi_outer, blur_r=14.0)
    # Hot center where blurred mask stays near 1.0; rich electric blue rim near nozzle edges
    emi_hot = np.clip((emi_blur - 0.52) / 0.42, 0.0, 1.0) * emi_outer
    jango_emi = np.zeros((H, W, 3), dtype=np.float32)
    jango_emi[..., 0] = emi_outer * (0.10 + 0.46 * emi_hot)
    jango_emi[..., 1] = emi_outer * (0.50 + 0.42 * emi_hot)
    jango_emi[..., 2] = emi_outer * 1.00

    boba_emi = np.zeros((H, W, 3), dtype=np.float32)
    boba_emi[..., 0] = emi_outer * (0.14 + 0.48 * emi_hot)
    boba_emi[..., 1] = emi_outer * (0.54 + 0.40 * emi_hot)
    boba_emi[..., 2] = emi_outer * 1.00

    # =========================================================================
    # LIVERY 1: JANGO FETT'S SLAVE I (Episode II: Attack of the Clones)
    #   - Sleek Kamino Royal Cobalt-Blue elliptical skirt & crown (clean satin enamel, ZERO blotches!)
    #   - Bright Brushed Titanium Silver-White main spine, collar & wings
    #   - Laser-clean Royal Cobalt-Blue center nose stripe, cheek panels & wing stripes
    #   - Crisp Golden-Yellow tactical bars on nose flanks, collar & wingtips
    # =========================================================================
    j_silver = np.array([0.78, 0.81, 0.86], dtype=np.float32)
    j_silver_dk = np.array([0.56, 0.61, 0.68], dtype=np.float32)
    j_blue = np.array([0.11, 0.25, 0.52], dtype=np.float32)
    j_blue_lt = np.array([0.17, 0.35, 0.65], dtype=np.float32)
    j_blue_dk = np.array([0.07, 0.16, 0.34], dtype=np.float32)
    j_gold = np.array([0.88, 0.66, 0.12], dtype=np.float32)
    j_gunmetal = np.array([0.21, 0.24, 0.29], dtype=np.float32)
    j_bare = np.array([0.80, 0.84, 0.89], dtype=np.float32)
    j_glass = np.array([0.032, 0.042, 0.062], dtype=np.float32)

    # Base fallback: dark slate mechanical alloy
    j_col = np.broadcast_to(j_gunmetal, (H, W, 3)).copy()
    j_rough = np.full((H, W), 0.50, dtype=np.float32)
    j_metal = np.full((H, W), 0.48, dtype=np.float32)

    # 1. Rear mechanical engine bay & dark steel greebles
    rear_w = np.clip(np.maximum(m_rear, m_greeb), 0.0, 1.0)
    rear_tone = j_gunmetal[None, None, :] * (0.80 + 0.38 * n_med[..., None])
    j_col = j_col * (1.0 - rear_w[..., None]) + rear_tone * rear_w[..., None]
    j_rough = j_rough * (1.0 - rear_w) + (0.46 + 0.22 * n_fine) * rear_w
    j_metal = j_metal * (1.0 - rear_w) + (0.64 - 0.14 * n_med) * rear_w

    # 2. Elliptical Skirt & Crown -> Rich Royal Cobalt-Blue with sleek metallic satin luster
    skirt_var = np.clip(0.35 + 0.55 * n_macro + (n_med - 0.5) * 0.18, 0.0, 1.0)
    j_skirt_c = j_blue[None, None, :] * (1.0 - skirt_var[..., None] * 0.42) + j_blue_lt[None, None, :] * (skirt_var[..., None] * 0.42)
    # Subtle outer darker cobalt-titanium rim lip around elliptical perimeter
    skirt_outer_band = ((abs_x > 3.28) | (world_z > 7.48)) & (m_skirt > 0.5)
    j_skirt_c = np.where(skirt_outer_band[..., None], j_blue_dk[None, None, :] * 0.86 + j_silver_dk[None, None, :] * 0.14, j_skirt_c)
    # Crisp rectangular gold accent blocks on upper cobalt crown flanks
    j_skirt_gold = _soft_mask(((m_skirt > 0.5) & (abs_x > 2.32) & (abs_x < 2.86) & (world_z > 4.48) & (world_z < 5.26)).astype(np.float32), 0.7)
    j_skirt_c = j_skirt_c * (1.0 - j_skirt_gold[..., None]) + j_gold[None, None, :] * j_skirt_gold[..., None]
    j_col = j_col * (1.0 - m_skirt[..., None]) + j_skirt_c * m_skirt[..., None]
    j_rough = j_rough * (1.0 - m_skirt) + (0.34 + 0.14 * n_fine) * m_skirt
    j_metal = j_metal * (1.0 - m_skirt) + (0.46 + 0.10 * n_med) * m_skirt

    # 3. Main Forward Fuselage Spine & Cockpit Collar -> Sleek Brushed Silver-White + Razor-Clean Cobalt Stripes
    spine_m = np.clip(np.maximum(m_spine, m_collar), 0.0, 1.0)
    j_sp_c = j_silver[None, None, :] * (0.93 + 0.12 * n_macro[..., None])
    j_nose_blue = (m_spine > 0.5) & (abs_x < 0.56) & (world_z > -7.6) & (world_z < -1.85) & (world_y < 0.05)
    j_cheek_blue = (m_spine > 0.5) & (abs_x > 1.06) & (abs_x < 1.66) & (world_z > -3.35) & (world_z < 0.75) & (world_y < 0.25)
    j_collar_blue = (m_collar > 0.5) & (world_z > 3.75) & (world_z < 5.25) & (abs_x < 1.60)
    j_blue_acc = _soft_mask((j_nose_blue | j_cheek_blue | j_collar_blue).astype(np.float32), 0.75)
    j_nose_gold = (m_spine > 0.5) & (abs_x >= 0.62) & (abs_x <= 0.98) & (world_z > -6.35) & (world_z < -4.25) & (world_y < 0.05)
    j_cheek_gold = (m_collar > 0.5) & (abs_x > 1.72) & (abs_x < 2.26) & (world_z > 2.25) & (world_z < 3.55)
    j_gold_acc = _soft_mask((j_nose_gold | j_cheek_gold).astype(np.float32), 0.75)

    j_sp_c = j_sp_c * (1.0 - j_blue_acc[..., None]) + j_blue_lt[None, None, :] * j_blue_acc[..., None]
    j_sp_c = j_sp_c * (1.0 - j_gold_acc[..., None]) + j_gold[None, None, :] * j_gold_acc[..., None]
    j_chin_dk = _soft_mask(((m_spine > 0.5) & (world_z < -7.35)).astype(np.float32), 0.7)
    j_sp_c = j_sp_c * (1.0 - j_chin_dk[..., None]) + j_gunmetal[None, None, :] * j_chin_dk[..., None]

    j_col = j_col * (1.0 - spine_m[..., None]) + j_sp_c * spine_m[..., None]
    j_rough = j_rough * (1.0 - spine_m) + (0.31 + 0.13 * n_fine) * spine_m
    j_metal = j_metal * (1.0 - spine_m) + (0.60 - 0.14 * j_gold_acc) * spine_m

    # 4. Wing Gimbal Hubs -> Dark Cobalt-Slate Steel
    j_hub_c = j_blue_dk[None, None, :] * 0.70 + j_gunmetal[None, None, :] * 0.30
    j_col = j_col * (1.0 - m_whub[..., None]) + j_hub_c * m_whub[..., None]
    j_rough = j_rough * (1.0 - m_whub) + 0.42 * m_whub
    j_metal = j_metal * (1.0 - m_whub) + 0.68 * m_whub

    # 5. Stabilizer Wings -> Crisp Brushed Silver-White blades + Straight Cobalt-Blue band + Gold wingtips
    j_wb_c = j_silver[None, None, :] * (0.95 + 0.08 * n_med[..., None])
    j_w_stripe = _soft_mask(((m_wblade > 0.5) & (abs_x > 5.55) & (abs_x < 6.42)).astype(np.float32), 0.8)
    j_wb_c = j_wb_c * (1.0 - j_w_stripe[..., None]) + j_blue_lt[None, None, :] * j_w_stripe[..., None]
    j_col = j_col * (1.0 - m_wblade[..., None]) + j_wb_c * m_wblade[..., None]
    j_rough = j_rough * (1.0 - m_wblade) + 0.33 * m_wblade
    j_metal = j_metal * (1.0 - m_wblade) + 0.58 * m_wblade

    j_col = j_col * (1.0 - m_wcuff[..., None]) + j_blue[None, None, :] * m_wcuff[..., None]
    j_rough = j_rough * (1.0 - m_wcuff) + 0.36 * m_wcuff
    j_metal = j_metal * (1.0 - m_wcuff) + 0.50 * m_wcuff

    j_col = j_col * (1.0 - orig_yellow_d[..., None]) + j_gold[None, None, :] * orig_yellow_d[..., None]

    # Ultra-crisp fine silver micro-scratches ONLY tightly along panel bevels (ZERO fuzzy clouds!)
    j_edge_raw = seam_tight * (0.65 * n_chip_hi + 0.35 * n_chip_micro)
    j_chip_mask = np.clip((j_edge_raw - 0.34) * 9.0, 0.0, 0.42) * np.maximum(m_skirt, m_wcuff)
    j_col = j_col * (1.0 - j_chip_mask[..., None]) + j_bare[None, None, :] * j_chip_mask[..., None]
    j_metal = np.clip(j_metal + j_chip_mask * 0.35, 0.0, 0.92)
    j_rough = np.clip(j_rough - j_chip_mask * 0.12, 0.06, 0.95)

    # Apply authentic clean source panel lines, rivets & subtle Kamino metallic sheen
    j_grime = np.clip((n_streak - 0.58) * 0.24 * (0.35 + 0.65 * seam_tight), 0.0, 0.16) * (1.0 - m_glass_d)
    j_col = j_col * panel_shading[..., None] * (1.0 - j_grime[..., None])
    j_col *= (1.0 - seam_edge[..., None] * 0.22)

    # Glossy smoked obsidian cockpit canopy glass
    j_col = j_col * (1.0 - m_glass_d[..., None]) + j_glass[None, None, :] * m_glass_d[..., None]
    j_rough = j_rough * (1.0 - m_glass_d) + 0.06 * m_glass_d
    j_metal = j_metal * (1.0 - m_glass_d) + 0.14 * m_glass_d

    j_orm = np.stack([ao_clean, np.clip(j_rough, 0.05, 0.96), np.clip(j_metal, 0.02, 0.94)], axis=-1)

    # =========================================================================
    # LIVERY 2: BOBA FETT'S SLAVE I (Episode V: ESB / The Mandalorian / BoBF)
    #   - Deep Weathered Brick-Crimson / Rust-Maroon elliptical skirt & crown
    #   - Iconic Weathered Military Sage Olive-Green main fuselage spine & collar
    #   - Weathered Ochre-Mustard Yellow flank markings, collar chevrons & wingtips
    #   - Weathered Olive-Slate wings with Deep Crimson-Maroon outer stripes & cuffs
    #   - Razor-sharp ILM studio-miniature chipped paint flakes along seams (ZERO soft fog clouds!)
    # =========================================================================
    b_olive = np.array([0.32, 0.39, 0.29], dtype=np.float32)
    b_olive_lt = np.array([0.42, 0.48, 0.37], dtype=np.float32)
    b_olive_dk = np.array([0.21, 0.27, 0.20], dtype=np.float32)
    b_maroon = np.array([0.39, 0.11, 0.09], dtype=np.float32)
    b_maroon_lt = np.array([0.50, 0.16, 0.11], dtype=np.float32)
    b_maroon_dk = np.array([0.24, 0.07, 0.06], dtype=np.float32)
    b_ochre = np.array([0.79, 0.56, 0.13], dtype=np.float32)
    b_slate = np.array([0.36, 0.39, 0.37], dtype=np.float32)
    b_gunmetal = np.array([0.18, 0.19, 0.20], dtype=np.float32)
    b_bare = np.array([0.66, 0.68, 0.71], dtype=np.float32)
    b_soot = np.array([0.08, 0.075, 0.07], dtype=np.float32)
    b_glass = np.array([0.030, 0.036, 0.044], dtype=np.float32)

    b_col = np.broadcast_to(b_gunmetal, (H, W, 3)).copy()
    b_rough = np.full((H, W), 0.62, dtype=np.float32)
    b_metal = np.full((H, W), 0.36, dtype=np.float32)

    # 1. Rear mechanical engine bay -> Heavily scorched dark gunmetal & tarnished steel
    b_rear_tone = b_gunmetal[None, None, :] * (0.74 + 0.46 * n_med[..., None])
    b_col = b_col * (1.0 - rear_w[..., None]) + b_rear_tone * rear_w[..., None]
    b_rough = b_rough * (1.0 - rear_w) + (0.58 + 0.24 * n_fine) * rear_w
    b_metal = b_metal * (1.0 - rear_w) + (0.60 - 0.16 * n_med) * rear_w

    # 2. Elliptical Skirt & Crown -> Iconic Boba Fett Deep Weathered Brick-Crimson / Rust-Maroon!
    b_sk_var = np.clip(0.28 + 0.62 * n_macro + (n_med - 0.5) * 0.26, 0.0, 1.0)
    b_skirt_c = b_maroon[None, None, :] * (1.0 - b_sk_var[..., None] * 0.44) + b_maroon_lt[None, None, :] * (b_sk_var[..., None] * 0.44)
    b_skirt_c = np.where(skirt_outer_band[..., None], b_maroon_dk[None, None, :] * 0.85 + b_gunmetal[None, None, :] * 0.15, b_skirt_c)
    b_sk_ochre = _soft_mask(((m_skirt > 0.5) & (abs_x > 2.32) & (abs_x < 2.86) & (world_z > 4.42) & (world_z < 5.26)).astype(np.float32), 0.7)
    b_skirt_c = b_skirt_c * (1.0 - b_sk_ochre[..., None]) + b_ochre[None, None, :] * b_sk_ochre[..., None]
    b_col = b_col * (1.0 - m_skirt[..., None]) + b_skirt_c * m_skirt[..., None]
    b_rough = b_rough * (1.0 - m_skirt) + (0.62 + 0.20 * n_fine) * m_skirt
    b_metal = b_metal * (1.0 - m_skirt) + (0.18 + 0.08 * n_med) * m_skirt

    # 3. Main Forward Fuselage Spine & Collar -> Iconic Boba Fett Sage Olive-Green + Slate & Ochre!
    b_sp_var = np.clip(0.30 + 0.62 * n_macro + (n_med - 0.5) * 0.24, 0.0, 1.0)
    b_sp_c = b_olive[None, None, :] * (1.0 - b_sp_var[..., None] * 0.40) + b_olive_lt[None, None, :] * (b_sp_var[..., None] * 0.40)
    b_nose_grey = _soft_mask(((m_spine > 0.5) & (world_z < -2.65) & (abs_x < 0.70) & (world_y < 0.10)).astype(np.float32), 0.85)
    b_sp_c = b_sp_c * (1.0 - b_nose_grey[..., None] * 0.68) + b_slate[None, None, :] * (b_nose_grey[..., None] * 0.68)
    b_nose_ochre = (m_spine > 0.5) & (abs_x >= 0.74) & (abs_x <= 1.24) & (world_z > -5.85) & (world_z < -3.85) & (world_y < 0.05)
    b_collar_ochre = (m_collar > 0.5) & (abs_x > 1.68) & (abs_x < 2.26) & (world_z > 2.25) & (world_z < 3.55)
    b_ochre_m = _soft_mask((b_nose_ochre | b_collar_ochre).astype(np.float32), 0.75)
    b_sp_c = b_sp_c * (1.0 - b_ochre_m[..., None]) + b_ochre[None, None, :] * b_ochre_m[..., None]
    b_crimson_band = _soft_mask(((m_collar > 0.5) & (world_z > 4.28) & (world_z < 5.05) & (abs_x < 1.52)).astype(np.float32), 0.8)
    b_sp_c = b_sp_c * (1.0 - b_crimson_band[..., None]) + b_maroon_lt[None, None, :] * b_crimson_band[..., None]
    b_chin_dk = _soft_mask(((m_spine > 0.5) & (world_z < -7.35)).astype(np.float32), 0.7)
    b_sp_c = b_sp_c * (1.0 - b_chin_dk[..., None]) + b_gunmetal[None, None, :] * b_chin_dk[..., None]

    b_col = b_col * (1.0 - spine_m[..., None]) + b_sp_c * spine_m[..., None]
    b_rough = b_rough * (1.0 - spine_m) + (0.60 + 0.20 * n_fine) * spine_m
    b_metal = b_metal * (1.0 - spine_m) + (0.20 + 0.08 * n_med) * spine_m

    # 4. Wing Gimbal Hubs -> Dark Olive-Gunmetal with rust grime
    b_hub_c = b_olive_dk[None, None, :] * 0.52 + b_gunmetal[None, None, :] * 0.48
    b_col = b_col * (1.0 - m_whub[..., None]) + b_hub_c * m_whub[..., None]
    b_rough = b_rough * (1.0 - m_whub) + 0.54 * m_whub
    b_metal = b_metal * (1.0 - m_whub) + 0.56 * m_whub

    # 5. Stabilizer Wings -> Weathered Olive-Slate blades + Straight Crimson-Maroon band + Ochre wingtips!
    b_wb_c = b_slate[None, None, :] * 0.62 + b_olive_lt[None, None, :] * 0.38
    b_w_red = _soft_mask(((m_wblade > 0.5) & (abs_x > 5.55) & (abs_x < 6.42)).astype(np.float32), 0.8)
    b_wb_c = b_wb_c * (1.0 - b_w_red[..., None]) + b_maroon_lt[None, None, :] * b_w_red[..., None]
    b_col = b_col * (1.0 - m_wblade[..., None]) + b_wb_c * m_wblade[..., None]
    b_rough = b_rough * (1.0 - m_wblade) + 0.58 * m_wblade
    b_metal = b_metal * (1.0 - m_wblade) + 0.34 * m_wblade

    b_col = b_col * (1.0 - m_wcuff[..., None]) + b_maroon[None, None, :] * m_wcuff[..., None]
    b_rough = b_rough * (1.0 - m_wcuff) + 0.60 * m_wcuff
    b_metal = b_metal * (1.0 - m_wcuff) + 0.24 * m_wcuff

    b_col = b_col * (1.0 - orig_yellow_d[..., None]) + b_ochre[None, None, :] * orig_yellow_d[..., None]

    # ICONIC BOBA FETT RAZOR-SHARP ILM STUDIO PAINT FLAKING (hard-edged bare durasteel chips along seams & scuffs!)
    paint_hull = np.clip(m_skirt + spine_m + m_wblade + m_wcuff, 0.0, 1.0) * (1.0 - m_glass_d)
    chip_field = 0.58 * n_chip_hi + 0.42 * n_chip_micro
    # Sharp hard-edged chips hugging panel seams & bevel edges
    edge_chips = np.clip((seam_tight * 1.15 * chip_field - 0.24) * 14.0, 0.0, 1.0)
    # Scattered crisp small impact/scuff flakes (hard threshold, NO soft fog blobs!)
    scuff_flakes = np.clip((chip_field * (0.72 + 0.36 * n_med) - 0.69) * 18.0, 0.0, 1.0)
    b_chip_mask = np.clip(np.maximum(edge_chips, scuff_flakes), 0.0, 0.90) * paint_hull
    b_col = b_col * (1.0 - b_chip_mask[..., None]) + b_bare[None, None, :] * b_chip_mask[..., None]
    # Exposed bare durasteel chips catch bright specular glints while weathered paint stays matte!
    b_metal = np.clip(b_metal * (1.0 - b_chip_mask) + 0.84 * b_chip_mask, 0.05, 0.92)
    b_rough = np.clip(b_rough * (1.0 - b_chip_mask) + 0.26 * b_chip_mask, 0.06, 0.96)

    # Authentic blaster carbon burns, reentry soot & directional oil streaks on Boba's hull
    b_grime = np.clip((n_streak - 0.48) * 0.52 * (0.40 + 0.60 * seam_tight) + np.clip(n_macro - 0.62, 0.0, 1.0) * 0.34, 0.0, 0.38) * (1.0 - m_glass_d)
    b_col = b_col * (1.0 - b_grime[..., None]) + b_soot[None, None, :] * b_grime[..., None]
    b_rough = np.clip(b_rough + b_grime * 0.22, 0.06, 0.96)

    # Apply crisp clean source panel lines, rivets & AO shading
    b_col = b_col * panel_shading[..., None]
    b_col *= (1.0 - seam_edge[..., None] * 0.26)

    # Glossy smoked obsidian cockpit canopy glass
    b_col = b_col * (1.0 - m_glass_d[..., None]) + b_glass[None, None, :] * m_glass_d[..., None]
    b_rough = b_rough * (1.0 - m_glass_d) + 0.06 * m_glass_d
    b_metal = b_metal * (1.0 - m_glass_d) + 0.14 * m_glass_d

    b_orm = np.stack([ao_clean, np.clip(b_rough, 0.05, 0.96), np.clip(b_metal, 0.02, 0.94)], axis=-1)

    return (
        np.clip(j_col, 0.0, 1.0), np.clip(j_orm, 0.0, 1.0), np.clip(nrm_out, 0.0, 1.0), np.clip(jango_emi, 0.0, 1.0),
        np.clip(b_col, 0.0, 1.0), np.clip(b_orm, 0.0, 1.0), np.clip(nrm_out, 0.0, 1.0), np.clip(boba_emi, 0.0, 1.0),
    )


def _save_jpg(arr_f32, path, quality=93):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(np.clip(arr_f32 * 255.0, 0, 255).astype(np.uint8), mode="RGB").save(path, format="JPEG", quality=quality, optimize=True)


def _wire_pbr_mat(mat, prefix, alb_p, orm_p, nrm_p, emi_p):
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Emission Strength"].default_value = 3.2
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    def load_tex(filepath, name, colorspace):
        img = bpy.data.images.load(filepath, check_existing=False)
        img.name = name
        img.colorspace_settings.name = colorspace
        img.pack()
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        return tex

    t_alb = load_tex(alb_p, f"{prefix}_alb", "sRGB")
    t_orm = load_tex(orm_p, f"{prefix}_orm", "Non-Color")
    t_nrm = load_tex(nrm_p, f"{prefix}_nrm", "Non-Color")
    t_emi = load_tex(emi_p, f"{prefix}_emi", "sRGB")

    nt.links.new(t_alb.outputs["Color"], bsdf.inputs["Base Color"])

    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(t_orm.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    # Wire glTF Occlusion group so exporter packs R=AO, G=Roughness, B=Metallic cleanly
    ng_name = "glTF Material Output"
    if ng_name not in bpy.data.node_groups:
        ng = bpy.data.node_groups.new(ng_name, "ShaderNodeTree")
        ng.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
    gltf_out = nt.nodes.new("ShaderNodeGroup")
    gltf_out.node_tree = bpy.data.node_groups[ng_name]
    nt.links.new(sep.outputs["Red"], gltf_out.inputs["Occlusion"])

    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 1.05
    nt.links.new(t_nrm.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    nt.links.new(t_emi.outputs["Color"], bsdf.inputs["Emission Color"])


def _export_variant(src_glb, glb_out, prefix, alb_p, orm_p, nrm_p, emi_p):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src_glb)
    obj = [o for o in bpy.data.objects if o.type == "MESH"][0]
    mat = obj.data.materials[0]
    mat.name = prefix
    _wire_pbr_mat(mat, prefix, alb_p, orm_p, nrm_p, emi_p)

    # Drop unused images before export
    used_imgs = set()
    for n in mat.node_tree.nodes:
        if n.type == "TEX_IMAGE" and n.image is not None:
            used_imgs.add(n.image)
    for img in list(bpy.data.images):
        if img not in used_imgs:
            bpy.data.images.remove(img)

    bpy.ops.export_scene.gltf(
        filepath=glb_out,
        export_format="GLB",
        export_image_format="JPEG",
        export_jpeg_quality=92,
        export_texcoords=True,
        export_normals=True,
        export_tangents=True,
        export_materials="EXPORT",
        export_yup=True,
    )
    sz_kb = os.path.getsize(glb_out) / 1024.0
    print(f"EXPORTED {os.path.basename(glb_out)}: {sz_kb:.1f} KB")


def _render_4view(glb_path, tag):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb_path)
    obj = [o for o in bpy.data.objects if o.type == "MESH"][0]
    pts = [obj.matrix_world @ v.co for v in obj.data.vertices]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    ctr = (mn + mx) * 0.5
    rad = max(mx.x - mn.x, mx.y - mn.y, mx.z - mn.z)

    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 640
    scene.render.resolution_y = 480
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.25

    w = bpy.data.worlds.new("W")
    scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs[0].default_value = (0.045, 0.055, 0.075, 1.0)
    bg.inputs[1].default_value = 0.90

    def add_sun(name, rot_deg, energy, col):
        ld = bpy.data.lights.new(name, "SUN")
        ld.energy = energy
        ld.color = col
        lo = bpy.data.objects.new(name, ld)
        lo.rotation_euler = [math.radians(a) for a in rot_deg]
        scene.collection.objects.link(lo)

    add_sun("Key", (45, 15, -35), 3.8, (1.0, 0.97, 0.92))
    add_sun("Fill", (55, -20, 140), 1.5, (0.72, 0.84, 1.0))
    add_sun("Rim", (-30, 0, 180), 1.9, (0.85, 0.92, 1.0))

    cd = bpy.data.cameras.new("Cam")
    cd.lens = 50.0
    co = bpy.data.objects.new("Cam", cd)
    scene.collection.objects.link(co)
    scene.camera = co

    views = [
        ("front34", ctr + Vector((rad * 0.92, -rad * 1.12, rad * 0.42))),
        ("rear34",  ctr + Vector((-rad * 0.92, rad * 1.12, rad * 0.42))),
        ("side",    ctr + Vector((rad * 1.42, -rad * 0.15, rad * 0.12))),
        ("top",     ctr + Vector((0.0, -rad * 0.42, rad * 1.42))),
    ]
    tiles = []
    for vname, cpos in views:
        co.location = cpos
        co.rotation_euler = (ctr - cpos).to_track_quat("-Z", "Y").to_euler()
        outp = os.path.join(TMP_DIR, f"r_{tag}_{vname}.png")
        scene.render.filepath = outp
        bpy.ops.render.render(write_still=True)
        tiles.append(Image.open(outp).convert("RGB"))
    return tiles


def main():
    if os.path.exists(TMP_DIR):
        shutil.rmtree(TMP_DIR)
    os.makedirs(TMP_DIR, exist_ok=True)

    # Backup original firespray.glb to temp so both variants read identical clean source mesh
    src_copy = os.path.join(TMP_DIR, "firespray_src.glb")
    shutil.copy2(SRC_GLB, src_copy)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=src_copy)
    obj = [o for o in bpy.data.objects if o.type == "MESH"][0]

    print("[1/4] Extracting exact 3D-to-UV anatomical masks...")
    masks, pos_arr = _extract_uv_region_masks(obj)
    alb_src, nrm_src, orm_src, emi_src = _load_clean_sources()

    print("[2/4] Painting 2K AAA Jango Fett & Boba Fett Slave I PBR texture sets (zero grid!)...")
    j_alb, j_orm, j_nrm, j_emi, b_alb, b_orm, b_nrm, b_emi = _paint_liveries(
        alb_src, nrm_src, orm_src, emi_src, masks, pos_arr
    )

    j_alb_p = os.path.join(TMP_DIR, "firespray_jango_alb.jpg")
    j_orm_p = os.path.join(TMP_DIR, "firespray_jango_orm.jpg")
    j_nrm_p = os.path.join(TMP_DIR, "firespray_jango_nrm.jpg")
    j_emi_p = os.path.join(TMP_DIR, "firespray_jango_emi.jpg")
    _save_jpg(j_alb, j_alb_p)
    _save_jpg(j_orm, j_orm_p)
    _save_jpg(j_nrm, j_nrm_p)
    _save_jpg(j_emi, j_emi_p)

    b_alb_p = os.path.join(TMP_DIR, "firespray_boba_alb.jpg")
    b_orm_p = os.path.join(TMP_DIR, "firespray_boba_orm.jpg")
    b_nrm_p = os.path.join(TMP_DIR, "firespray_boba_nrm.jpg")
    b_emi_p = os.path.join(TMP_DIR, "firespray_boba_emi.jpg")
    _save_jpg(b_alb, b_alb_p)
    _save_jpg(b_orm, b_orm_p)
    _save_jpg(b_nrm, b_nrm_p)
    _save_jpg(b_emi, b_emi_p)

    # Also save crisp standalone livery albedo previews to scratch for inspection
    _save_jpg(j_alb, os.path.join(SCRATCH, "v0234_firespray_jango_albedo.jpg"))
    _save_jpg(b_alb, os.path.join(SCRATCH, "v0234_firespray_boba_albedo.jpg"))

    print("[3/4] Exporting self-contained 2K PBR GLBs (firespray.glb & firespray_boba.glb)...")
    _export_variant(src_copy, OUT_JANGO_GLB, "firespray_jango", j_alb_p, j_orm_p, j_nrm_p, j_emi_p)
    _export_variant(src_copy, OUT_BOBA_GLB, "firespray_boba", b_alb_p, b_orm_p, b_nrm_p, b_emi_p)

    print("[4/4] Rendering 2x4 EEVEE studio comparison contact sheet...")
    j_tiles = _render_4view(OUT_JANGO_GLB, "jango")
    b_tiles = _render_4view(OUT_BOBA_GLB, "boba")

    sheet = Image.new("RGB", (2560, 1020), (14, 16, 20))
    dr = ImageDraw.Draw(sheet)
    dr.rectangle([0, 0, 2560, 30], fill=(24, 34, 52))
    dr.text((16, 8), "TOP ROW: JANGO FETT'S SLAVE I (firespray.glb - Episode II Cobalt-Blue / Brushed Silver-White / Gold-Yellow)   |   BOTTOM ROW: BOBA FETT'S SLAVE I (firespray_boba.glb - ESB/Mandalorian Olive-Green / Crimson-Maroon / Ochre-Yellow)", fill=(235, 242, 255))
    for i in range(4):
        sheet.paste(j_tiles[i], (i * 640, 30))
        sheet.paste(b_tiles[i], (i * 640, 525))
    dr.rectangle([0, 510, 2560, 525], fill=(28, 22, 22))
    out_sheet = os.path.join(SCRATCH, "v0234_firespray_liveries_studio.png")
    sheet.save(out_sheet)
    print(f"STUDIO_SHEET: {out_sheet}")

    shutil.rmtree(TMP_DIR, ignore_errors=True)
    print("FIRESPRAY_LIVERIES_OK")


if __name__ == "__main__":
    main()
