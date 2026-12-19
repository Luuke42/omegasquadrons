import os
import sys
import math
import shutil
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix

# Godot Squadrons v0.4.0 - Blender 5.3.1 AAA Asset, Texture & Pyro VFX Baker.
# Strictly 7-bit ASCII.

ASSETS = r"C:\Users\roese\Documents\godot-squadrons\assets"
VFX_DIR = os.path.join(ASSETS, "vfx")
TMP_DIR = r"C:\Users\roese\.t3\userdata\providers\antigravity\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch\_baker_tmp"
os.makedirs(VFX_DIR, exist_ok=True)
os.makedirs(TMP_DIR, exist_ok=True)

_TMP_COUNTER = 0

def _next_tmp_png(tag):
    global _TMP_COUNTER
    _TMP_COUNTER += 1
    safe = "".join(c if (c.isalnum() or c == "_") else "_" for c in tag)
    return os.path.join(TMP_DIR, f"{safe}_{_TMP_COUNTER}.png")

# ---------------------------------------------------------------------------
# Pure NumPy noise / image helpers (fast, vectorized, zero extra dependencies)
# ---------------------------------------------------------------------------

def _hash2(ix, iy, seed):
    n = (ix.astype(np.int64) * 374761393 + iy.astype(np.int64) * 668265263 + int(seed) * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)).astype(np.float32)) / 4294967295.0

def value_noise2(x, y, seed=0):
    ix = np.floor(x).astype(np.int64)
    iy = np.floor(y).astype(np.int64)
    fx = (x - np.floor(x)).astype(np.float32)
    fy = (y - np.floor(y)).astype(np.float32)
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    n00 = _hash2(ix, iy, seed)
    n10 = _hash2(ix + 1, iy, seed)
    n01 = _hash2(ix, iy + 1, seed)
    n11 = _hash2(ix + 1, iy + 1, seed)
    return (n00 * (1.0 - ux) + n10 * ux) * (1.0 - uy) + (n01 * (1.0 - ux) + n11 * ux) * uy

def fbm2(x, y, octaves=5, seed=1):
    val = np.zeros_like(x, dtype=np.float32)
    amp = 0.5
    freq = 1.0
    norm = 0.0
    for o in range(octaves):
        val += amp * value_noise2(x * freq, y * freq, seed + o * 31)
        norm += amp
        freq *= 2.03
        amp *= 0.5
    return val / max(1e-6, norm)

def smoothstep_np(e0, e1, x):
    t = np.clip((x - e0) / max(1e-6, (e1 - e0)), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)

def upscale_bilinear(arr, tw, th):
    h, w, c = arr.shape
    if h == th and w == tw:
        return arr.copy()
    ys = np.linspace(0.0, h - 1.0, th, dtype=np.float32)
    xs = np.linspace(0.0, w - 1.0, tw, dtype=np.float32)
    y0 = np.floor(ys).astype(np.int32)
    x0 = np.floor(xs).astype(np.int32)
    y1 = np.minimum(y0 + 1, h - 1)
    x1 = np.minimum(x0 + 1, w - 1)
    wy = (ys - y0)[:, None, None]
    wx = (xs - x0)[None, :, None]
    top = arr[y0[:, None], x0[None, :]] * (1.0 - wx) + arr[y0[:, None], x1[None, :]] * wx
    bot = arr[y1[:, None], x0[None, :]] * (1.0 - wx) + arr[y1[:, None], x1[None, :]] * wx
    return (top * (1.0 - wy) + bot * wy).astype(np.float32)

def box_blur_rgb(rgb, radius=1):
    # Separable fast box blur using pad + cumsum
    out = rgb.astype(np.float32)
    k = 2 * radius + 1
    for axis in (0, 1):
        pad_cfg = [(0, 0), (0, 0), (0, 0)]
        pad_cfg[axis] = (radius, radius)
        p = np.pad(out, pad_cfg, mode="edge")
        # Pad 1 zero slice at start for cumsum diff
        zshape = list(p.shape)
        zshape[axis] = 1
        p = np.concatenate([np.zeros(zshape, dtype=np.float32), p], axis=axis)
        cs = np.cumsum(p, axis=axis)
        if axis == 0:
            out = (cs[k:, :, :] - cs[:-k, :, :]) / float(k)
        else:
            out = (cs[:, k:, :] - cs[:, :-k, :]) / float(k)
    return out

def smooth_edges_aa(rgb, strength=0.38):
    # Gentle edge-preserving AA + mild crisp unsharp for upscaled painted markings
    blur1 = box_blur_rgb(rgb, 1)
    diff = np.abs(rgb - blur1).mean(axis=2, keepdims=True)
    # Anti-alias staircased hard boundaries moderately, sharpen soft interiors slightly
    edge_w = smoothstep_np(0.03, 0.22, diff)
    aa = rgb * (1.0 - edge_w * 0.45) + blur1 * (edge_w * 0.45)
    sharp = aa + (aa - box_blur_rgb(aa, 2)) * (strength * 0.35 * (1.0 - edge_w))
    return np.clip(sharp, 0.0, 1.0).astype(np.float32)

def make_panel_detail(w, h, seed=7, grid_n=12):
    # Returns (height_map [0..1], seam_mask [0..1], grime_mask [0..1], rivet_mask [0..1])
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u = xx / float(w)
    v = yy / float(h)

    # Multi-scale sci-fi armor plate grid
    g1x = np.floor(u * grid_n).astype(np.int64)
    g1y = np.floor(v * grid_n).astype(np.int64)
    fx1 = (u * grid_n) - np.floor(u * grid_n)
    fy1 = (v * grid_n) - np.floor(v * grid_n)
    t1 = _hash2(g1x, g1y, seed + 3)

    g2x = np.floor(u * (grid_n * 2)).astype(np.int64)
    g2y = np.floor(v * (grid_n * 2)).astype(np.int64)
    fx2 = (u * (grid_n * 2)) - np.floor(u * (grid_n * 2))
    fy2 = (v * (grid_n * 2)) - np.floor(v * (grid_n * 2))
    t2 = _hash2(g2x, g2y, seed + 17)

    # Crisp dark recessed panel seams
    lw1 = max(0.008, 1.4 / float(w) * grid_n)
    lw2 = max(0.010, 1.1 / float(w) * (grid_n * 2))
    s1 = np.maximum(
        np.maximum(1.0 - smoothstep_np(0.0, lw1, fx1), smoothstep_np(1.0 - lw1, 1.0, fx1)),
        np.maximum(1.0 - smoothstep_np(0.0, lw1, fy1), smoothstep_np(1.0 - lw1, 1.0, fy1)),
    )
    # Only show secondary seams on half the plates for realistic asymmetrical hull plating
    sub_en = (t1 > 0.42).astype(np.float32)
    s2 = np.maximum(
        np.maximum(1.0 - smoothstep_np(0.0, lw2, fx2), smoothstep_np(1.0 - lw2, 1.0, fx2)),
        np.maximum(1.0 - smoothstep_np(0.0, lw2, fy2), smoothstep_np(1.0 - lw2, 1.0, fy2)),
    ) * sub_en * 0.72
    seam = np.clip(np.maximum(s1, s2), 0.0, 1.0)

    # Subtle rivets near corners of primary panels
    cx_r = np.minimum(np.abs(fx1 - 0.06), np.abs(fx1 - 0.94))
    cy_r = np.minimum(np.abs(fy1 - 0.06), np.abs(fy1 - 0.94))
    r_d = np.sqrt(cx_r * cx_r + cy_r * cy_r)
    rivet = (1.0 - smoothstep_np(0.006, 0.016, r_d)) * (t1 > 0.25).astype(np.float32)

    # Plate tonal variation + fBM carbon weathering & directional streaks
    n_lo = fbm2(u * 8.0, v * 8.0, 4, seed + 41)
    n_hi = fbm2(u * 26.0, v * 26.0, 3, seed + 79)
    streak = fbm2(u * 38.0, v * 6.0, 3, seed + 101)
    grime = np.clip(seam * 0.55 + (n_lo - 0.46) * 0.65 + (streak - 0.52) * 0.55, 0.0, 1.0)

    hmap = 0.52 + (t1 - 0.5) * 0.14 + (t2 - 0.5) * 0.07 * sub_en + (n_hi - 0.5) * 0.06 - seam * 0.36 - rivet * 0.12
    hmap = np.clip(hmap, 0.0, 1.0).astype(np.float32)
    return hmap, seam.astype(np.float32), grime.astype(np.float32), rivet.astype(np.float32)

def height_to_normal(hmap, strength=2.6):
    dx = (np.roll(hmap, -1, axis=1) - np.roll(hmap, 1, axis=1)) * 0.5 * strength
    dy = (np.roll(hmap, -1, axis=0) - np.roll(hmap, 1, axis=0)) * 0.5 * strength
    nx = -dx
    ny = dy
    nz = np.ones_like(hmap, dtype=np.float32)
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    rgb = np.stack([nx * inv_l * 0.5 + 0.5, ny * inv_l * 0.5 + 0.5, nz * inv_l * 0.5 + 0.5], axis=2)
    return np.clip(rgb, 0.0, 1.0).astype(np.float32)

def combine_normals(base_rgb, detail_rgb, weight=0.65):
    b = base_rgb * 2.0 - 1.0
    d = detail_rgb * 2.0 - 1.0
    nx = b[:, :, 0] + d[:, :, 0] * weight
    ny = b[:, :, 1] + d[:, :, 1] * weight
    nz = np.maximum(0.05, b[:, :, 2] * (0.6 + 0.4 * d[:, :, 2]))
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    return np.clip(np.stack([nx * inv_l * 0.5 + 0.5, ny * inv_l * 0.5 + 0.5, nz * inv_l * 0.5 + 0.5], axis=2), 0.0, 1.0).astype(np.float32)

def img_to_np(img):
    w, h = img.size
    if w == 0 or h == 0:
        return None
    px = np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))
    return px

def np_to_blender_img(name, rgba, colorspace="sRGB", save_path=None):
    h, w, c = rgba.shape
    if c == 3:
        rgba = np.concatenate([rgba, np.ones((h, w, 1), dtype=np.float32)], axis=2)
    rgba = np.clip(rgba, 0.0, 1.0).astype(np.float32)
    out_path = save_path if save_path else _next_tmp_png(name)
    tmp = bpy.data.images.new(name=name + "_tmp", width=w, height=h, alpha=True, float_buffer=False)
    tmp.pixels.foreach_set(rgba.ravel())
    tmp.filepath_raw = out_path
    tmp.file_format = "PNG"
    tmp.save()
    bpy.data.images.remove(tmp)
    loaded = bpy.data.images.load(out_path, check_existing=False)
    loaded.name = name
    loaded.colorspace_settings.name = colorspace
    loaded.pack()
    return loaded

def save_png_direct(path, rgba):
    h, w, c = rgba.shape
    if c == 3:
        rgba = np.concatenate([rgba, np.ones((h, w, 1), dtype=np.float32)], axis=2)
    rgba = np.clip(rgba, 0.0, 1.0).astype(np.float32)
    im = bpy.data.images.new(name="_vfx_out", width=w, height=h, alpha=True, float_buffer=False)
    im.pixels.foreach_set(rgba.ravel())
    im.filepath_raw = path
    im.file_format = "PNG"
    im.save()
    bpy.data.images.remove(im)

# ---------------------------------------------------------------------------
# Step 1A: Bake AAA Pyro Explosion Flipbook Atlas & Soot Smoke Puff
# ---------------------------------------------------------------------------

def bake_vfx_textures():
    print("BAKE_VFX: explosion_pyro_atlas.png (1024x1024, 4x4)")
    atlas = np.zeros((1024, 1024, 4), dtype=np.float32)
    cell = 256
    yy, xx = np.mgrid[0:cell, 0:cell].astype(np.float32)
    u = (xx / float(cell - 1)) * 2.0 - 1.0
    v = (yy / float(cell - 1)) * 2.0 - 1.0
    r_base = np.sqrt(u * u + v * v)

    for fi in range(16):
        t = float(fi) / 15.0  # 0.0 ignition -> 1.0 dissipated dark soot
        row = 3 - (fi // 4)   # Blender pixel row 0 is bottom, Godot UV.y=0 is top
        col = fi % 4
        seed = 300 + fi * 17

        # Domain-warped fBM pyro turbulence
        wx = fbm2(u * 2.4 + 3.1, v * 2.4 - 1.7, 4, seed)
        wy = fbm2(u * 2.4 - 2.3, v * 2.4 + 4.1, 4, seed + 13)
        du = u + (wx - 0.5) * (0.48 + 0.34 * t)
        dv = v + (wy - 0.5) * (0.48 + 0.34 * t)
        turb = fbm2(du * 3.8 + 1.1, dv * 3.8 - 0.8, 5, seed + 29)
        fine = fbm2(du * 9.5 - 2.2, dv * 9.5 + 3.3, 3, seed + 53)
        billow = turb * 0.72 + fine * 0.28

        # Expanding radius with ragged torn wisps, strictly fading to 0 before border
        target_r = 0.28 + 0.54 * (1.0 - (1.0 - t) ** 1.8)
        r_warp = r_base - (billow - 0.48) * (0.34 + 0.26 * t)
        core_mask = 1.0 - smoothstep_np(target_r * 0.25, target_r * 1.04, r_warp)
        border_guard = 1.0 - smoothstep_np(0.76, 0.96, r_base)
        alpha = np.clip(core_mask * border_guard * (0.98 - 0.62 * t) * (0.55 + billow * 0.75), 0.0, 1.0)

        # Blackbody HDR temperature ramp: hot center -> amber -> crimson -> dark rolling soot edge
        cool = max(0.0, t - 0.06)
        heat = np.clip((1.0 - r_warp / max(0.18, target_r)) * (1.35 - 0.95 * cool) + (billow - 0.45) * 0.68, 0.0, 1.0)
        # Early ignition frames burn blinding white-gold; late frames become ember-rimmed soot
        if t < 0.25:
            heat = np.clip(heat + (0.25 - t) * 2.2, 0.0, 1.0)

        c_soot = np.array([0.05, 0.04, 0.04], dtype=np.float32)
        c_red = np.array([0.78, 0.14, 0.02], dtype=np.float32)
        c_org = np.array([1.00, 0.46, 0.06], dtype=np.float32)
        c_yel = np.array([1.00, 0.90, 0.48], dtype=np.float32)
        c_wht = np.array([1.00, 0.99, 0.92], dtype=np.float32)

        rgb = c_soot[None, None, :] * np.ones((cell, cell, 3), dtype=np.float32)
        w1 = smoothstep_np(0.14, 0.38, heat)[..., None]
        w2 = smoothstep_np(0.36, 0.64, heat)[..., None]
        w3 = smoothstep_np(0.62, 0.84, heat)[..., None]
        w4 = smoothstep_np(0.82, 0.98, heat)[..., None]
        rgb = rgb * (1.0 - w1) + c_red * w1
        rgb = rgb * (1.0 - w2) + c_org * w2
        rgb = rgb * (1.0 - w3) + c_yel * w3
        rgb = rgb * (1.0 - w4) + c_wht * w4

        # Add subtle directional soot volume shading
        lit = np.clip(0.62 + (-u * 0.28 + v * 0.34) + (fine - 0.5) * 0.28, 0.28, 1.15)[..., None]
        rgb = np.clip(rgb * lit, 0.0, 1.0)

        # Fade bright wisps smoothly
        fade_out = 1.0 - smoothstep_np(0.68, 1.0, t) * 0.35
        atlas[row * cell:(row + 1) * cell, col * cell:(col + 1) * cell, :3] = rgb
        atlas[row * cell:(row + 1) * cell, col * cell:(col + 1) * cell, 3] = alpha * fade_out

    save_png_direct(os.path.join(VFX_DIR, "explosion_pyro_atlas.png"), atlas)

    print("BAKE_VFX: explosion_smoke_puff.png (512x512)")
    sz = 512
    sy, sx = np.mgrid[0:sz, 0:sz].astype(np.float32)
    su = (sx / float(sz - 1)) * 2.0 - 1.0
    sv = (sy / float(sz - 1)) * 2.0 - 1.0
    sr = np.sqrt(su * su + sv * sv)
    wx = fbm2(su * 2.1 + 4.4, sv * 2.1 - 3.3, 4, 811)
    wy = fbm2(su * 2.1 - 1.9, sv * 2.1 + 5.7, 4, 829)
    st = fbm2((su + (wx - 0.5) * 0.44) * 3.4, (sv + (wy - 0.5) * 0.44) * 3.4, 5, 853)
    sf = fbm2((su + (wx - 0.5) * 0.44) * 8.2, (sv + (wy - 0.5) * 0.44) * 8.2, 3, 877)
    r_warp = sr - (st * 0.72 + sf * 0.28 - 0.48) * 0.42
    rad_a = (1.0 - smoothstep_np(0.26, 0.90, r_warp)) * (1.0 - smoothstep_np(0.76, 0.97, sr))
    sa = np.clip(rad_a * (0.58 + st * 0.55), 0.0, 1.0)
    # Directional top-left warm grey vs bottom-right deep charcoal soot
    dir_l = np.clip(0.42 + (-su * 0.36 + sv * 0.38) + (st - 0.5) * 0.38 + (sf - 0.5) * 0.16, 0.10, 0.96)
    s_rgb = np.stack([dir_l * 0.88, dir_l * 0.84, dir_l * 0.82], axis=2)
    puff = np.concatenate([np.clip(s_rgb, 0.0, 1.0), sa[..., None]], axis=2)
    save_png_direct(os.path.join(VFX_DIR, "explosion_smoke_puff.png"), puff)

# ---------------------------------------------------------------------------
# Material & Node Graph Helpers
# ---------------------------------------------------------------------------

def get_bsdf(mat):
    if not mat.node_tree:
        return None
    for n in mat.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            return n
    return None

def get_linked_image(bsdf, sock_name):
    nt = bsdf.id_data
    inp = bsdf.inputs.get(sock_name)
    if inp is None or not inp.is_linked:
        return None
    fn = inp.links[0].from_node
    if fn.type == "TEX_IMAGE":
        return fn.image
    if fn.type == "SEPARATE_COLOR" and fn.inputs[0].is_linked:
        src = fn.inputs[0].links[0].from_node
        if src.type == "TEX_IMAGE":
            return src.image
    if fn.type == "NORMAL_MAP" and fn.inputs["Color"].is_linked:
        src = fn.inputs["Color"].links[0].from_node
        if src.type == "TEX_IMAGE":
            return src.image
    return None

def clear_and_wire_pbr(mat, bc_img=None, orm_img=None, nrm_img=None, emi_img=None,
                       bc_val=(0.8, 0.8, 0.8, 1.0), met_val=1.0, rgh_val=1.0,
                       alpha_val=1.0, nrm_strength=1.0, emi_strength=0.0,
                       bf_cull=False, alpha_blend=False):
    mat.use_backface_culling = bf_cull
    if hasattr(mat, "blend_method"):
        mat.blend_method = "BLEND" if alpha_blend else "OPAQUE"
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (500, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (180, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    bsdf.inputs["Base Color"].default_value = bc_val
    bsdf.inputs["Metallic"].default_value = met_val
    bsdf.inputs["Roughness"].default_value = rgh_val
    bsdf.inputs["Alpha"].default_value = alpha_val

    if bc_img is not None:
        tb = nt.nodes.new("ShaderNodeTexImage")
        tb.image = bc_img
        tb.location = (-320, 260)
        nt.links.new(tb.outputs["Color"], bsdf.inputs["Base Color"])

    if orm_img is not None:
        to = nt.nodes.new("ShaderNodeTexImage")
        to.image = orm_img
        to.location = (-420, -20)
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        sep.location = (-120, -20)
        nt.links.new(to.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
        bsdf.inputs["Roughness"].default_value = 1.0
        bsdf.inputs["Metallic"].default_value = 1.0

    if nrm_img is not None:
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = nrm_img
        tn.location = (-420, -320)
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = nrm_strength
        nm.location = (-120, -320)
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    if emi_img is not None:
        te = nt.nodes.new("ShaderNodeTexImage")
        te.image = emi_img
        te.location = (-320, -580)
        nt.links.new(te.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emi_strength if emi_strength > 0.0 else 1.0

    return bsdf

def set_smooth_by_angle(obj, angle_deg=38.0):
    if obj.type != "MESH" or obj.data is None:
        return
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    try:
        bpy.ops.object.shade_smooth()
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(angle_deg), keep_sharp_edges=True)
    except Exception:
        for p in obj.data.polygons:
            p.use_smooth = True

def weld_and_recalc(obj, dist=0.0005, recalc_normals=True):
    if obj.type != "MESH" or obj.data is None:
        return
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=dist)
    if recalc_normals:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()

def upgrade_standard_pbr(mat, tag, target_res=2048, seed=11, grid_n=12,
                         rgh_min=0.52, rgh_max=0.72, met_min=0.16, met_max=0.30,
                         seam_darken=0.22, grime_darken=0.12, nrm_strength=2.6,
                         replace_normal=False, aa_edges=False, color_fn=None,
                         drop_emi=False, emi_strength=1.0):
    bsdf = get_bsdf(mat)
    if bsdf is None:
        return
    bc_orig = get_linked_image(bsdf, "Base Color")
    nrm_orig = get_linked_image(bsdf, "Normal")
    orm_orig = get_linked_image(bsdf, "Roughness")
    emi_orig = None if drop_emi else get_linked_image(bsdf, "Emission Color")

    bc_val = tuple(bsdf.inputs["Base Color"].default_value)
    tw = target_res
    th = target_res

    hmap, seam, grime, rivet = make_panel_detail(tw, th, seed=seed, grid_n=grid_n)
    det_nrm = height_to_normal(hmap, strength=nrm_strength)

    # Albedo
    bc_new = None
    if bc_orig is not None:
        arr = img_to_np(bc_orig)
        if arr is not None:
            rgb = upscale_bilinear(arr[:, :, :3], tw, th)
            if aa_edges:
                rgb = smooth_edges_aa(rgb, strength=0.45)
            if color_fn is not None:
                rgb = color_fn(rgb, seam, grime, rivet)
            # Carve crisp seams & grime into albedo without crushing midtones
            darken = np.clip(1.0 - seam * seam_darken - grime * grime_darken - rivet * 0.14, 0.25, 1.0)[..., None]
            rgb = np.clip(rgb * darken, 0.0, 1.0)
            bc_new = np_to_blender_img(tag + "_BC", rgb, "sRGB")
            bc_val = (1.0, 1.0, 1.0, 1.0)

    # Normal
    if nrm_orig is not None and not replace_normal:
        narr = img_to_np(nrm_orig)
        if narr is not None:
            n_rgb = upscale_bilinear(narr[:, :, :3], tw, th)
            # Only blend if base normal is valid (not flat blank)
            if n_rgb[:, :, :2].std() > 0.005:
                final_n = combine_normals(n_rgb, det_nrm, weight=0.58)
            else:
                final_n = det_nrm
        else:
            final_n = det_nrm
    else:
        final_n = det_nrm
    nrm_new = np_to_blender_img(tag + "_N", final_n, "Non-Color")

    # Calibrated ORM (R=AO, G=Roughness, B=Metallic)
    ao = np.clip(1.0 - seam * 0.42 - grime * 0.18 - rivet * 0.20, 0.35, 1.0)
    rgh = np.clip(rgh_min + (rgh_max - rgh_min) * (0.45 + grime * 0.45 + seam * 0.25 - rivet * 0.15), 0.06, 0.96)
    met = np.clip(met_min + (met_max - met_min) * (1.0 - grime * 0.55) * (1.0 - seam * 0.35), 0.02, 0.98)
    if orm_orig is not None:
        oarr = img_to_np(orm_orig)
        if oarr is not None:
            o_up = upscale_bilinear(oarr[:, :, :3], tw, th)
            # Keep subtle variation if original ORM isn't flat/broken metallic
            if o_up[:, :, 1].std() > 0.015:
                o_r_norm = np.clip((o_up[:, :, 1] - o_up[:, :, 1].min()) / max(1e-4, o_up[:, :, 1].max() - o_up[:, :, 1].min()), 0.0, 1.0)
                rgh = np.clip(rgh_min + (rgh_max - rgh_min) * (0.55 * o_r_norm + 0.45 * grime), 0.06, 0.96)
            if o_up[:, :, 2].mean() < 0.85 and o_up[:, :, 2].std() > 0.02:
                o_m_norm = np.clip(o_up[:, :, 2], 0.0, 1.0)
                met = np.clip(met_min + (met_max - met_min) * o_m_norm, 0.02, 0.98)
    orm_rgb = np.stack([ao, rgh, met], axis=2).astype(np.float32)
    orm_new = np_to_blender_img(tag + "_ORM", orm_rgb, "Non-Color")

    emi_new = None
    if emi_orig is not None:
        earr = img_to_np(emi_orig)
        if earr is not None:
            ergb = upscale_bilinear(earr[:, :, :3], min(tw, 2048), min(th, 2048))
            emi_new = np_to_blender_img(tag + "_EMI", ergb, "sRGB")

    clear_and_wire_pbr(
        mat, bc_img=bc_new, orm_img=orm_new, nrm_img=nrm_new, emi_img=emi_new,
        bc_val=bc_val, met_val=1.0, rgh_val=1.0, alpha_val=1.0,
        nrm_strength=1.0, emi_strength=emi_strength, bf_cull=False
    )

def set_glass_mat(mat, bc=(0.04, 0.07, 0.12, 0.46), met=0.06, rgh=0.06):
    clear_and_wire_pbr(
        mat, bc_img=None, orm_img=None, nrm_img=None, emi_img=None,
        bc_val=bc, met_val=met, rgh_val=rgh, alpha_val=bc[3],
        nrm_strength=1.0, bf_cull=False, alpha_blend=True
    )

def load_glb(rel):
    path = os.path.join(ASSETS, rel)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=path)
    return path

def export_glb(path):
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        export_apply=False,
        export_yup=True,
        export_tangents=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
        export_texcoords=True,
        export_normals=True,
    )
    sz = os.path.getsize(path)
    meshes = [o.name for o in bpy.data.objects if o.type == "MESH"]
    print(f"EXPORTED {os.path.basename(path)} ({sz//1024} KB) meshes={meshes}")

# ---------------------------------------------------------------------------
# Color grading callbacks for specific ships
# ---------------------------------------------------------------------------

def eta2_paint_fn(rgb, seam, grime, rivet):
    # Add crisp edge scratches along seams exposing bare satin steel
    lum = rgb[:, :, 0] * 0.299 + rgb[:, :, 1] * 0.587 + rgb[:, :, 2] * 0.114
    scratch = smoothstep_np(0.72, 0.90, grime) * (seam > 0.25).astype(np.float32) * 0.45
    steel = np.array([0.56, 0.58, 0.62], dtype=np.float32)[None, None, :]
    # Subtle tonal lift on yellow/red painted markings, clean dark slate fuselage
    out = rgb * (1.0 - scratch[..., None]) + steel * scratch[..., None]
    # Reduce blotchy gray variation if any
    out = np.clip(out * 1.04, 0.0, 1.0)
    return out

def vulture_paint_fn(rgb, seam, grime, rivet):
    # Shift bright cartoon white & neon blue stripes to authentic weathered CIS gunmetal slate-blue
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    sat = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)
    lum = r * 0.299 + g * 0.587 + b * 0.114
    # Desaturated bright white -> gunmetal armor grey
    white_m = smoothstep_np(0.55, 0.85, lum) * (1.0 - smoothstep_np(0.10, 0.25, sat))
    gun = np.array([0.36, 0.38, 0.42], dtype=np.float32)
    out = rgb * (1.0 - white_m[..., None] * 0.72) + gun * (white_m[..., None] * 0.72)
    # Bright cyan/blue -> muted CIS slate-blue
    blue_m = smoothstep_np(0.08, 0.24, b - r)
    cis_blue = np.stack([r * 0.42 + 0.10, g * 0.50 + 0.14, b * 0.62 + 0.16], axis=2)
    out = out * (1.0 - blue_m[..., None] * 0.82) + cis_blue * (blue_m[..., None] * 0.82)
    return np.clip(out * 0.86, 0.0, 1.0)

def cloudcar_paint_fn(rgb, seam, grime, rivet):
    # Warm satin burnt-orange Twin-Pod Cloud Car paint with subtle panel contrast
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    out = np.stack([np.clip(r * 1.18, 0.0, 1.0), np.clip(g * 1.06, 0.0, 1.0), np.clip(b * 0.94, 0.0, 1.0)], axis=2)
    return out

# ---------------------------------------------------------------------------
# Per-asset AAA upgrade passes
# ---------------------------------------------------------------------------

def upgrade_eta2(rel, seed, is_cockpit=False):
    path = load_glb(rel)
    for o in bpy.data.objects:
        if o.type == "MESH":
            set_smooth_by_angle(o, 40.0)
            if not is_cockpit and "Wing" in o.name:
                # Slim wing thickness slightly for sleek ROTS silhouette
                o.scale.z *= 0.78 if abs(o.dimensions.z) < abs(o.dimensions.x) else 1.0
    for m in bpy.data.materials:
        ml = m.name.lower()
        if "glass" in ml:
            set_glass_mat(m, bc=(0.04, 0.07, 0.12, 0.48), met=0.06, rgh=0.06)
        elif "body" in ml:
            # Replace broken solid metallic Image_1 (B=1.00) & blank Image_2 normal with crisp 2K calibrated PBR
            upgrade_standard_pbr(
                m, f"{os.path.basename(rel)}_{m.name}", target_res=2048, seed=seed, grid_n=14,
                rgh_min=0.52, rgh_max=0.72, met_min=0.16, met_max=0.26,
                seam_darken=0.26, grime_darken=0.14, nrm_strength=3.0,
                replace_normal=True, aa_edges=True, color_fn=eta2_paint_fn
            )
        elif "wings" in ml:
            upgrade_standard_pbr(
                m, f"{os.path.basename(rel)}_{m.name}", target_res=2048, seed=seed + 5, grid_n=12,
                rgh_min=0.54, rgh_max=0.72, met_min=0.18, met_max=0.28,
                seam_darken=0.24, grime_darken=0.13, nrm_strength=2.8,
                replace_normal=True, aa_edges=True, color_fn=eta2_paint_fn
            )
        elif "interior" in ml:
            upgrade_standard_pbr(
                m, f"{os.path.basename(rel)}_{m.name}", target_res=1024 if is_cockpit else 512, seed=seed + 9, grid_n=10,
                rgh_min=0.58, rgh_max=0.76, met_min=0.18, met_max=0.32,
                seam_darken=0.20, grime_darken=0.10, nrm_strength=2.0, replace_normal=True
            )
        elif "r2" in ml:
            clear_and_wire_pbr(m, bc_val=(0.14, 0.34, 0.72, 1.0), met_val=0.68, rgh_val=0.28, bf_cull=False)
    export_glb(path)

def _add_mesh_to_target(target_obj, bm_new, mat):
    me_tmp = bpy.data.meshes.new("_tmp_add")
    bm_new.to_mesh(me_tmp)
    bm_new.free()
    me_tmp.materials.append(mat)
    # Assign material index 0 on temp mesh
    for p in me_tmp.polygons:
        p.material_index = 0
    obj_tmp = bpy.data.objects.new("_tmp_add", me_tmp)
    bpy.context.scene.collection.objects.link(obj_tmp)
    # Transform into target object local space so vertices stay flush when parent/wing folds
    obj_tmp.matrix_world = Matrix.Identity(4)
    # Join into target_obj
    bpy.ops.object.select_all(action="DESELECT")
    target_obj.select_set(True)
    obj_tmp.select_set(True)
    bpy.context.view_layer.objects.active = target_obj
    bpy.ops.object.join()

def upgrade_xwing():
    path = load_glb(r"fotg\x-wing.glb")
    gun_mat = bpy.data.materials.new("XWingGunmetal")
    clear_and_wire_pbr(gun_mat, bc_val=(0.18, 0.19, 0.22, 1.0), met_val=0.82, rgh_val=0.42, bf_cull=False)

    wing_names = ["WingTopLeft", "WingTopRight", "WingBottomLeft", "WingBottomRight"]
    for o in list(bpy.data.objects):
        if o.type != "MESH":
            continue
        weld_and_recalc(o, dist=0.0005, recalc_normals=True)
        # Subtle chamfer bevel to eliminate razor-sharp boxy S-foil edges
        bev = o.modifiers.new(name="AAABevel", type="BEVEL")
        bev.width = 0.016
        bev.segments = 2
        bev.limit_method = "ANGLE"
        bev.angle_limit = math.radians(32.0)
        bev.use_clamp_overlap = True
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier="AAABevel")
        set_smooth_by_angle(o, 35.0)

        # Add recessed 24-seg dark gunmetal rear engine nozzle shroud directly into each wing object
        if o.name in wing_names:
            vs = np.array([tuple(o.matrix_world @ v.co) for v in o.data.vertices])
            rear = vs[vs[:, 1] > 5.45]
            if len(rear) > 10:
                cx = float((rear[:, 0].min() + rear[:, 0].max()) * 0.5)
                cz = float((rear[:, 2].min() + rear[:, 2].max()) * 0.5)
                cy = float(rear[:, 1].max())
                rad = float(max(rear[:, 0].max() - rear[:, 0].min(), rear[:, 2].max() - rear[:, 2].min()) * 0.48)
                inv_mw = o.matrix_world.inverted()
                bm = bmesh.new()
                # Outer shroud ring + inner recessed nozzle lip (axis along +Y)
                rot_x = Matrix.Rotation(math.radians(90.0), 4, "X")
                xf_outer = inv_mw @ Matrix.Translation((cx, cy - 0.14, cz)) @ rot_x
                bmesh.ops.create_cone(bm, cap_ends=False, segments=24, radius1=rad * 1.03, radius2=rad * 0.94, depth=0.34, matrix=xf_outer)
                xf_inner = inv_mw @ Matrix.Translation((cx, cy - 0.04, cz)) @ rot_x
                bmesh.ops.create_cone(bm, cap_ends=False, segments=24, radius1=rad * 0.78, radius2=rad * 0.88, depth=0.22, matrix=xf_inner)
                _add_mesh_to_target(o, bm, gun_mat)

        # Add subtle recessed 3D rear bulkhead frame ribs on hull
        if o.name == "hull":
            inv_mw = o.matrix_world.inverted()
            bm = bmesh.new()
            for rx in [-0.46, 0.0, 0.46]:
                xf = inv_mw @ Matrix.Translation((rx, 5.18, 0.08)) @ Matrix.Diagonal((0.12, 0.10, 0.88, 1.0))
                bmesh.ops.create_cube(bm, size=1.0, matrix=xf)
            for rz in [-0.26, 0.18, 0.48]:
                xf = inv_mw @ Matrix.Translation((0.0, 5.18, rz)) @ Matrix.Diagonal((1.42, 0.10, 0.10, 1.0))
                bmesh.ops.create_cube(bm, size=1.0, matrix=xf)
            _add_mesh_to_target(o, bm, gun_mat)

    for m in bpy.data.materials:
        if m == gun_mat:
            continue
        ml = m.name.lower()
        if "xwing" in ml:
            upgrade_standard_pbr(
                m, "xwing_hull", target_res=2048, seed=19, grid_n=14,
                rgh_min=0.50, rgh_max=0.68, met_min=0.14, met_max=0.24,
                seam_darken=0.24, grime_darken=0.14, nrm_strength=2.8
            )
        elif "r2" in ml:
            upgrade_standard_pbr(
                m, "xwing_r2", target_res=1024, seed=23, grid_n=8,
                rgh_min=0.34, rgh_max=0.54, met_min=0.28, met_max=0.62,
                seam_darken=0.16, grime_darken=0.08, nrm_strength=2.0
            )
    export_glb(path)

def upgrade_cloud_car():
    path = load_glb(r"fotg\cloud_car.glb")
    for o in bpy.data.objects:
        if o.type != "MESH":
            continue
        weld_and_recalc(o, dist=0.0005, recalc_normals=True)
        # Mark sharp edges > 38 deg as creased so Subsurf rounds pods cleanly without melting cockpit frames
        bm = bmesh.new()
        bm.from_mesh(o.data)
        crease_layer = bm.edges.layers.float.get("crease_edge")
        if crease_layer is None:
            crease_layer = bm.edges.layers.float.new("crease_edge")
        for e in bm.edges:
            if len(e.link_faces) == 2:
                ang = e.calc_face_angle(0.0)
                if ang > math.radians(38.0):
                    e[crease_layer] = 0.85
            else:
                e[crease_layer] = 1.0
        bm.to_mesh(o.data)
        bm.free()
        o.data.update()
        sub = o.modifiers.new(name="AAASubsurf", type="SUBSURF")
        sub.levels = 2
        sub.render_levels = 2
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        bpy.ops.object.modifier_apply(modifier="AAASubsurf")
        set_smooth_by_angle(o, 42.0)

    for m in bpy.data.materials:
        ml = m.name.lower()
        if "glass" in ml or "canopy" in ml:
            set_glass_mat(m, bc=(0.06, 0.11, 0.16, 0.44), met=0.06, rgh=0.06)
        else:
            # Replace stucco orange-peel normal (Image_2) completely with crisp geometric panel seams!
            upgrade_standard_pbr(
                m, "cloud_car_hull", target_res=2048, seed=31, grid_n=10,
                rgh_min=0.42, rgh_max=0.58, met_min=0.14, met_max=0.22,
                seam_darken=0.26, grime_darken=0.10, nrm_strength=2.8,
                replace_normal=True, aa_edges=True, color_fn=cloudcar_paint_fn
            )
    export_glb(path)

def upgrade_naboo_cruiser():
    path = load_glb(r"og\naboo_cruiser.glb")
    for o in list(bpy.data.objects):
        if o.type == "MESH" and "landing_gear" in o.name.lower():
            bpy.data.objects.remove(o, do_unlink=True)
            print("  REMOVED landing_gear")
    for o in bpy.data.objects:
        if o.type == "MESH":
            weld_and_recalc(o, dist=0.0005, recalc_normals=True)
            set_smooth_by_angle(o, 45.0)
    for m in bpy.data.materials:
        ml = m.name.lower()
        if "mat2" in ml:
            # Engine exhaust ring only
            clear_and_wire_pbr(m, bc_val=(0.18, 0.24, 0.30, 1.0), met_val=0.82, rgh_val=0.32, bf_cull=False)
        else:
            # Pure mirror chrome J-type 327 Nubian Royal Starship!
            clear_and_wire_pbr(m, bc_val=(0.88, 0.92, 0.98, 1.0), met_val=0.96, rgh_val=0.07, bf_cull=False)
    export_glb(path)

def upgrade_n1():
    path = load_glb(r"fotg\n-1.glb")
    for o in bpy.data.objects:
        if o.type == "MESH":
            weld_and_recalc(o, dist=0.0005, recalc_normals=True)
            set_smooth_by_angle(o, 44.0)
    for m in bpy.data.materials:
        ml = m.name.lower()
        if ml == "n-1":
            bsdf = get_bsdf(m)
            bc_orig = get_linked_image(bsdf, "Base Color") if bsdf else None
            nrm_orig = get_linked_image(bsdf, "Normal") if bsdf else None
            emi_orig = get_linked_image(bsdf, "Emission Color") if bsdf else None
            tw = th = 2048
            hmap, seam, grime, rivet = make_panel_detail(tw, th, seed=41, grid_n=10)
            det_nrm = height_to_normal(hmap, strength=1.8)
            rgb = upscale_bilinear(img_to_np(bc_orig)[:, :, :3], tw, th) if bc_orig else np.full((th, tw, 3), 0.8, dtype=np.float32)
            rgb = smooth_edges_aa(rgb, 0.35)
            # Detect Naboo glossy yellow vs mirror-chrome silver pixels!
            r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
            yellow_m = smoothstep_np(0.08, 0.22, (r * 0.5 + g * 0.5) - b) * smoothstep_np(0.18, 0.40, r)
            # Brighten chrome slightly and enrich yellow
            chrome_col = np.clip(rgb * 1.18 + 0.08, 0.0, 0.96)
            yel_col = np.stack([np.clip(r * 1.24, 0.0, 1.0), np.clip(g * 1.12, 0.0, 0.92), np.clip(b * 0.65, 0.0, 0.42)], axis=2)
            final_rgb = chrome_col * (1.0 - yellow_m[..., None]) + yel_col * yellow_m[..., None]
            final_rgb = np.clip(final_rgb * (1.0 - seam * 0.14)[..., None], 0.0, 1.0)
            bc_new = np_to_blender_img("n1_BC", final_rgb, "sRGB")

            # Two-tone ORM: mirror chrome (M=0.96, R=0.10) vs glossy yellow enamel (M=0.14, R=0.22)
            ao = np.clip(1.0 - seam * 0.25, 0.65, 1.0)
            rgh = 0.10 * (1.0 - yellow_m) + 0.22 * yellow_m + seam * 0.10
            met = 0.96 * (1.0 - yellow_m) + 0.14 * yellow_m
            orm_new = np_to_blender_img("n1_ORM", np.stack([ao, np.clip(rgh, 0.06, 0.55), np.clip(met, 0.05, 0.98)], axis=2), "Non-Color")

            if nrm_orig is not None:
                n_up = upscale_bilinear(img_to_np(nrm_orig)[:, :, :3], tw, th)
                final_n = combine_normals(n_up, det_nrm, weight=0.35)
            else:
                final_n = det_nrm
            nrm_new = np_to_blender_img("n1_N", final_n, "Non-Color")
            emi_new = np_to_blender_img("n1_EMI", upscale_bilinear(img_to_np(emi_orig)[:, :, :3], tw, th), "sRGB") if emi_orig else None
            clear_and_wire_pbr(m, bc_img=bc_new, orm_img=orm_new, nrm_img=nrm_new, emi_img=emi_new, bc_val=(1,1,1,1), bf_cull=False)
        else:
            upgrade_standard_pbr(m, "n1_r2", target_res=1024, seed=43, grid_n=8, rgh_min=0.30, rgh_max=0.52, met_min=0.25, met_max=0.65, nrm_strength=1.8)
    export_glb(path)

def upgrade_venator():
    path = load_glb(r"fotg\venator.glb")
    hull = None
    for o in bpy.data.objects:
        if o.type == "MESH":
            hull = o
            bm = bmesh.new()
            bm.from_mesh(o.data)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            bm.to_mesh(o.data)
            bm.free()
            o.data.update()
            set_smooth_by_angle(o, 36.0)
    for m in bpy.data.materials:
        upgrade_standard_pbr(
            m, "venator_hull", target_res=2048, seed=53, grid_n=16,
            rgh_min=0.58, rgh_max=0.76, met_min=0.18, met_max=0.32,
            seam_darken=0.20, grime_darken=0.10, nrm_strength=2.4, emi_strength=1.6
        )

    # Add 8 recessed glowing cyan-blue ion engine core discs flush on the wide +Y stern bells
    if hull is not None:
        eng_mat = bpy.data.materials.new("VenatorEngineGlow")
        nt = eng_mat.node_tree
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.inputs["Base Color"].default_value = (0.38, 0.88, 1.0, 1.0)
        bsdf.inputs["Emission Color"].default_value = (0.24, 0.80, 1.0, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 6.5
        bsdf.inputs["Roughness"].default_value = 0.2
        nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        eng_mat.use_backface_culling = False

        # Exact verified +Y stern bell positions (2 huge main + 2 outer secondary + 4 inner)
        bells = [
            (-18.0, 173.05, -27.4, 5.4),
            ( 18.0, 173.05, -27.4, 5.4),
            (-25.6, 172.90, -27.4, 2.3),
            ( 25.6, 172.90, -27.4, 2.3),
            (-10.2, 174.85, -24.2, 2.1),
            ( 10.2, 174.85, -24.2, 2.1),
            ( -3.6, 174.75, -21.2, 1.4),
            (  3.6, 174.75, -21.2, 1.4),
        ]
        bm = bmesh.new()
        rot_x = Matrix.Rotation(math.radians(90.0), 4, "X")
        for (bx, by, bz, br) in bells:
            xf = Matrix.Translation((bx, by, bz)) @ rot_x
            bmesh.ops.create_circle(bm, cap_ends=True, radius=br, segments=20, matrix=xf)
        me = bpy.data.meshes.new("VenatorEngines")
        bm.to_mesh(me)
        bm.free()
        me.materials.append(eng_mat)
        eng_obj = bpy.data.objects.new("VenatorEngines", me)
        bpy.context.scene.collection.objects.link(eng_obj)
        if hull.parent is not None:
            eng_obj.parent = hull.parent
    export_glb(path)

def upgrade_tie(rel, seed, tag):
    path = load_glb(rel)
    for o in bpy.data.objects:
        if o.type == "MESH":
            weld_and_recalc(o, dist=0.0008, recalc_normals=True)
            set_smooth_by_angle(o, 38.0)
    for m in bpy.data.materials:
        upgrade_standard_pbr(
            m, tag, target_res=2048, seed=seed, grid_n=14,
            rgh_min=0.46, rgh_max=0.68, met_min=0.28, met_max=0.52,
            seam_darken=0.22, grime_darken=0.10, nrm_strength=2.5
        )
    export_glb(path)

def upgrade_snowspeeder():
    path = load_glb(r"fotg\snowspeeder.glb")
    for o in bpy.data.objects:
        if o.type == "MESH":
            set_smooth_by_angle(o, 36.0)
    for m in bpy.data.materials:
        if "glass" in m.name.lower() or "canopy" in m.name.lower():
            set_glass_mat(m, bc=(0.06, 0.10, 0.14, 0.44), met=0.06, rgh=0.07)
        else:
            upgrade_standard_pbr(
                m, "snowspeeder_hull", target_res=2048, seed=67, grid_n=12,
                rgh_min=0.54, rgh_max=0.74, met_min=0.16, met_max=0.28,
                seam_darken=0.22, grime_darken=0.12, nrm_strength=2.4
            )
    export_glb(path)

def upgrade_laat():
    path = load_glb(r"fotg\laat.glb")
    for o in bpy.data.objects:
        if o.type == "MESH":
            set_smooth_by_angle(o, 38.0)
    for m in bpy.data.materials:
        if m.name == "material":
            set_glass_mat(m, bc=(0.18, 0.34, 0.44, 0.38), met=0.06, rgh=0.06)
        else:
            upgrade_standard_pbr(
                m, f"laat_{m.name}", target_res=2048, seed=73 + len(m.name), grid_n=12,
                rgh_min=0.50, rgh_max=0.68, met_min=0.16, met_max=0.28,
                seam_darken=0.22, grime_darken=0.12, nrm_strength=2.4
            )
    export_glb(path)

def upgrade_vulture():
    path = load_glb(r"fotg\vulture.glb")
    for o in bpy.data.objects:
        if o.type == "MESH":
            set_smooth_by_angle(o, 38.0)
    for m in bpy.data.materials:
        if "joint" in m.name.lower():
            clear_and_wire_pbr(m, bc_val=(0.14, 0.16, 0.19, 1.0), met_val=0.80, rgh_val=0.40, bf_cull=False)
        else:
            upgrade_standard_pbr(
                m, "vulture_cis", target_res=2048, seed=83, grid_n=14,
                rgh_min=0.46, rgh_max=0.68, met_min=0.28, met_max=0.48,
                seam_darken=0.24, grime_darken=0.14, nrm_strength=2.6,
                color_fn=vulture_paint_fn
            )
    export_glb(path)

def upgrade_capital_or_walker(rel, seed, tag):
    path = load_glb(rel)
    for o in bpy.data.objects:
        if o.type == "MESH":
            bm = bmesh.new()
            bm.from_mesh(o.data)
            bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
            bm.to_mesh(o.data)
            bm.free()
            o.data.update()
            set_smooth_by_angle(o, 36.0)
    for m in bpy.data.materials:
        ml = m.name.lower()
        if "engine" in ml:
            # Keep glowing engines crisp
            bsdf = get_bsdf(m)
            emi = get_linked_image(bsdf, "Emission Color") if bsdf else None
            if emi is not None:
                ea = upscale_bilinear(img_to_np(emi)[:, :, :3], 1024, 1024)
                eimg = np_to_blender_img(tag + "_eng_EMI", ea, "sRGB")
                clear_and_wire_pbr(m, bc_img=eimg, emi_img=eimg, met_val=0.2, rgh_val=0.35, emi_strength=3.5, bf_cull=False)
            continue
        if ml == "material.001":
            clear_and_wire_pbr(m, bc_val=(0.06, 0.07, 0.09, 1.0), met_val=0.35, rgh_val=0.72, bf_cull=False)
            continue
        upgrade_standard_pbr(
            m, f"{tag}_{m.name}", target_res=2048, seed=seed + abs(hash(m.name)) % 50, grid_n=16,
            rgh_min=0.56, rgh_max=0.76, met_min=0.18, met_max=0.34,
            seam_darken=0.20, grime_darken=0.12, nrm_strength=2.5, emi_strength=1.4
        )
    export_glb(path)

def upgrade_cockpit(rel, seed, tag):
    path = load_glb(rel)
    for m in bpy.data.materials:
        ml = m.name.lower()
        if "hud" in ml or "glass" in ml or "canopy" in ml:
            bsdf = get_bsdf(m)
            emi = get_linked_image(bsdf, "Emission Color") if bsdf else None
            e_img = None
            if emi is not None:
                earr = img_to_np(emi)
                if earr is not None and earr[:, :, :3].max() > 0.05:
                    e_img = np_to_blender_img(f"{tag}_{m.name}_EMI", upscale_bilinear(earr[:, :, :3], 1024, 1024), "sRGB")
            clear_and_wire_pbr(
                m, bc_img=None, orm_img=None, nrm_img=None, emi_img=e_img,
                bc_val=(0.06, 0.14, 0.18, 0.10), met_val=0.06, rgh_val=0.06, alpha_val=0.10,
                emi_strength=2.2 if e_img else 0.0, bf_cull=False, alpha_blend=True
            )
        elif "r2" in ml:
            clear_and_wire_pbr(m, bc_val=(0.14, 0.34, 0.72, 1.0), met_val=0.68, rgh_val=0.28, bf_cull=False)
        else:
            rep_n = ("eta2" in ml)
            upgrade_standard_pbr(
                m, f"{tag}_{m.name}", target_res=2048, seed=seed + abs(hash(m.name)) % 40, grid_n=12,
                rgh_min=0.58, rgh_max=0.74, met_min=0.18, met_max=0.38,
                seam_darken=0.18, grime_darken=0.10, nrm_strength=2.2,
                replace_normal=rep_n, aa_edges=("eta2" in ml), emi_strength=2.0
            )
    export_glb(path)

def main():
    print("=== GODOT SQUADRONS v0.4.0 AAA ASSET UPGRADE START ===")
    bake_vfx_textures()

    upgrade_eta2(r"fotg\eta2_anakin.glb", seed=101, is_cockpit=False)
    upgrade_eta2(r"fotg\eta2_obiwan.glb", seed=113, is_cockpit=False)
    upgrade_xwing()
    upgrade_cloud_car()
    upgrade_naboo_cruiser()
    upgrade_n1()
    upgrade_venator()
    upgrade_tie(r"fotg\tie-interceptor.glb", seed=127, tag="tie_int")
    upgrade_tie(r"fotg\tie-fighter.glb", seed=131, tag="tie_ln")
    upgrade_snowspeeder()
    upgrade_laat()
    upgrade_vulture()

    upgrade_capital_or_walker(r"fotg\homeone.glb", seed=149, tag="homeone")
    upgrade_capital_or_walker(r"fotg\lucrehulk.glb", seed=157, tag="lucrehulk")
    upgrade_capital_or_walker(r"fotg\core_ship.glb", seed=163, tag="core_ship")
    upgrade_capital_or_walker(r"fotg\atte.glb", seed=173, tag="atte")

    upgrade_cockpit(r"fotg\cockpits\starfighter.glb", seed=201, tag="ck_xwing")
    upgrade_cockpit(r"fotg\cockpits\tie_interceptor.glb", seed=211, tag="ck_tie_int")
    upgrade_cockpit(r"fotg\cockpits\arc170.glb", seed=223, tag="ck_arc170")
    upgrade_cockpit(r"fotg\cockpits\eta2_anakin.glb", seed=233, tag="ck_eta2_ana")
    upgrade_cockpit(r"fotg\cockpits\eta2_obiwan.glb", seed=241, tag="ck_eta2_obi")

    # Clean up temp PNG folder
    try:
        shutil.rmtree(TMP_DIR, ignore_errors=True)
    except Exception:
        pass
    print("=== GODOT SQUADRONS v0.4.0 AAA ASSET UPGRADE DONE ===")
    sys.stdout.flush()

if __name__ == "__main__":
    main()
    os._exit(0)
