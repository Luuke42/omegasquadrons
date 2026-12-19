import os
import sys
import math
import shutil
import bpy
import bmesh
import numpy as np
from mathutils import Matrix

# Godot Squadrons v0.5.0 - Blender 5.3.1 AAA upgrade for Mandalore & Bomber GLBs:
# og/gauntlet.glb, fotg/firespray.glb, fotg/tie-bomber.glb.
# Strictly 7-bit ASCII.

ASSETS = r"C:\Users\roese\Documents\godot-squadrons\assets"
TMP_DIR = r"C:\Users\roese\.t3\userdata\providers\antigravity\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33\scratch\_mando_tmp"
os.makedirs(TMP_DIR, exist_ok=True)
_CTR = 0

def _tmp_png(tag):
    global _CTR
    _CTR += 1
    safe = "".join(c if (c.isalnum() or c == "_") else "_" for c in tag)
    return os.path.join(TMP_DIR, f"{safe}_{_CTR}.png")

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

def fbm2(x, y, octaves=4, seed=1):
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

def make_panel_detail(w, h, seed=7, grid_n=12):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u = xx / float(w)
    v = yy / float(h)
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
    lw1 = max(0.008, 1.4 / float(w) * grid_n)
    lw2 = max(0.010, 1.1 / float(w) * (grid_n * 2))
    s1 = np.maximum(
        np.maximum(1.0 - smoothstep_np(0.0, lw1, fx1), smoothstep_np(1.0 - lw1, 1.0, fx1)),
        np.maximum(1.0 - smoothstep_np(0.0, lw1, fy1), smoothstep_np(1.0 - lw1, 1.0, fy1)),
    )
    sub_en = (t1 > 0.42).astype(np.float32)
    s2 = np.maximum(
        np.maximum(1.0 - smoothstep_np(0.0, lw2, fx2), smoothstep_np(1.0 - lw2, 1.0, fx2)),
        np.maximum(1.0 - smoothstep_np(0.0, lw2, fy2), smoothstep_np(1.0 - lw2, 1.0, fy2)),
    ) * sub_en * 0.72
    seam = np.clip(np.maximum(s1, s2), 0.0, 1.0)
    cx_r = np.minimum(np.abs(fx1 - 0.06), np.abs(fx1 - 0.94))
    cy_r = np.minimum(np.abs(fy1 - 0.06), np.abs(fy1 - 0.94))
    rivet = (1.0 - smoothstep_np(0.006, 0.016, np.sqrt(cx_r * cx_r + cy_r * cy_r))) * (t1 > 0.25).astype(np.float32)
    n_lo = fbm2(u * 8.0, v * 8.0, 4, seed + 41)
    n_hi = fbm2(u * 26.0, v * 26.0, 3, seed + 79)
    streak = fbm2(u * 38.0, v * 6.0, 3, seed + 101)
    grime = np.clip(seam * 0.55 + (n_lo - 0.46) * 0.65 + (streak - 0.52) * 0.55, 0.0, 1.0)
    hmap = np.clip(0.52 + (t1 - 0.5) * 0.14 + (t2 - 0.5) * 0.07 * sub_en + (n_hi - 0.5) * 0.06 - seam * 0.36 - rivet * 0.12, 0.0, 1.0).astype(np.float32)
    return hmap, seam.astype(np.float32), grime.astype(np.float32), rivet.astype(np.float32)

def height_to_normal(hmap, strength=2.6):
    dx = (np.roll(hmap, -1, axis=1) - np.roll(hmap, 1, axis=1)) * 0.5 * strength
    dy = (np.roll(hmap, -1, axis=0) - np.roll(hmap, 1, axis=0)) * 0.5 * strength
    nx = -dx
    ny = dy
    nz = np.ones_like(hmap, dtype=np.float32)
    inv_l = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    return np.clip(np.stack([nx * inv_l * 0.5 + 0.5, ny * inv_l * 0.5 + 0.5, nz * inv_l * 0.5 + 0.5], axis=2), 0.0, 1.0).astype(np.float32)

def combine_normals(base_rgb, detail_rgb, weight=0.6):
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
    return np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))

def np_to_img(name, rgba, colorspace="sRGB"):
    h, w, c = rgba.shape
    if c == 3:
        rgba = np.concatenate([rgba, np.ones((h, w, 1), dtype=np.float32)], axis=2)
    rgba = np.clip(rgba, 0.0, 1.0).astype(np.float32)
    p = _tmp_png(name)
    tmp = bpy.data.images.new(name=name + "_tmp", width=w, height=h, alpha=True, float_buffer=False)
    tmp.pixels.foreach_set(rgba.ravel())
    tmp.filepath_raw = p
    tmp.file_format = "PNG"
    tmp.save()
    bpy.data.images.remove(tmp)
    loaded = bpy.data.images.load(p, check_existing=False)
    loaded.name = name
    loaded.colorspace_settings.name = colorspace
    loaded.pack()
    return loaded

def get_bsdf(mat):
    if not mat.node_tree:
        return None
    for n in mat.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED":
            return n
    return None

def get_linked_img(bsdf, sock):
    inp = bsdf.inputs.get(sock)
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

def wire_pbr(mat, bc_img=None, orm_img=None, nrm_img=None, emi_img=None, bc_val=(0.8, 0.8, 0.8, 1.0), emi_str=1.2):
    mat.use_backface_culling = False
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    bsdf.inputs["Base Color"].default_value = bc_val
    bsdf.inputs["Metallic"].default_value = 1.0
    bsdf.inputs["Roughness"].default_value = 1.0
    if bc_img is not None:
        tb = nt.nodes.new("ShaderNodeTexImage")
        tb.image = bc_img
        nt.links.new(tb.outputs["Color"], bsdf.inputs["Base Color"])
    if orm_img is not None:
        to = nt.nodes.new("ShaderNodeTexImage")
        to.image = orm_img
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        nt.links.new(to.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    if nrm_img is not None:
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = nrm_img
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    if emi_img is not None:
        te = nt.nodes.new("ShaderNodeTexImage")
        te.image = emi_img
        nt.links.new(te.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emi_str

def upgrade_mat(mat, tag, seed, rgh_min, rgh_max, met_min, met_max, color_fn=None):
    bsdf = get_bsdf(mat)
    if bsdf is None:
        return
    bc_o = get_linked_img(bsdf, "Base Color")
    orm_o = get_linked_img(bsdf, "Roughness")
    nrm_o = get_linked_img(bsdf, "Normal")
    emi_o = get_linked_img(bsdf, "Emission Color")
    tw = th = 2048
    hmap, seam, grime, rivet = make_panel_detail(tw, th, seed=seed, grid_n=14)
    det_n = height_to_normal(hmap, strength=2.6)
    bc_n = None
    if bc_o is not None:
        rgb = upscale_bilinear(img_to_np(bc_o)[:, :, :3], tw, th)
        if color_fn is not None:
            rgb = color_fn(rgb, seam, grime)
        darken = np.clip(1.0 - seam * 0.22 - grime * 0.12 - rivet * 0.12, 0.25, 1.0)[..., None]
        bc_n = np_to_img(tag + "_BC", np.clip(rgb * darken, 0.0, 1.0), "sRGB")
    if nrm_o is not None:
        nr = upscale_bilinear(img_to_np(nrm_o)[:, :, :3], tw, th)
        n_fin = combine_normals(nr, det_n, weight=0.58) if nr[:, :, :2].std() > 0.005 else det_n
    else:
        n_fin = det_n
    nrm_n = np_to_img(tag + "_N", n_fin, "Non-Color")
    ao = np.clip(1.0 - seam * 0.40 - grime * 0.18 - rivet * 0.18, 0.35, 1.0)
    rgh = np.clip(rgh_min + (rgh_max - rgh_min) * (0.45 + grime * 0.45 + seam * 0.20), 0.08, 0.94)
    met = np.clip(met_min + (met_max - met_min) * (1.0 - grime * 0.45) * (1.0 - seam * 0.30), 0.04, 0.96)
    if orm_o is not None:
        ou = upscale_bilinear(img_to_np(orm_o)[:, :, :3], tw, th)
        if ou[:, :, 1].std() > 0.015:
            rn = np.clip((ou[:, :, 1] - ou[:, :, 1].min()) / max(1e-4, ou[:, :, 1].max() - ou[:, :, 1].min()), 0.0, 1.0)
            rgh = np.clip(rgh_min + (rgh_max - rgh_min) * (0.55 * rn + 0.45 * grime), 0.08, 0.94)
        if ou[:, :, 2].mean() < 0.85 and ou[:, :, 2].std() > 0.02:
            met = np.clip(met_min + (met_max - met_min) * np.clip(ou[:, :, 2], 0.0, 1.0), 0.04, 0.96)
    orm_n = np_to_img(tag + "_ORM", np.stack([ao, rgh, met], axis=2), "Non-Color")
    emi_n = np_to_img(tag + "_EMI", upscale_bilinear(img_to_np(emi_o)[:, :, :3], tw, th), "sRGB") if emi_o else None
    wire_pbr(mat, bc_img=bc_n, orm_img=orm_n, nrm_img=nrm_n, emi_img=emi_n, bc_val=(1, 1, 1, 1), emi_str=1.5)

def weld_smooth(angle_deg=38.0):
    for o in bpy.data.objects:
        if o.type != "MESH":
            continue
        bm = bmesh.new()
        bm.from_mesh(o.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0006)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(o.data)
        bm.free()
        o.data.update()
        bpy.ops.object.select_all(action="DESELECT")
        o.select_set(True)
        bpy.context.view_layer.objects.active = o
        try:
            bpy.ops.object.shade_smooth()
            bpy.ops.object.shade_smooth_by_angle(angle=math.radians(angle_deg), keep_sharp_edges=True)
        except Exception:
            for p in o.data.polygons:
                p.use_smooth = True

def export_glb(path):
    bpy.ops.export_scene.gltf(
        filepath=path, export_format="GLB", export_apply=False, export_yup=True,
        export_tangents=True, export_materials="EXPORT", export_image_format="AUTO",
        export_texcoords=True, export_normals=True
    )
    print(f"EXPORTED {os.path.basename(path)} ({os.path.getsize(path)//1024} KB) meshes={[o.name for o in bpy.data.objects if o.type == 'MESH']}")

def mando_tint(rgb, seam, grime):
    # Rich Mandalorian beskar-gunmetal & cobalt blue sheen
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]
    blue_w = smoothstep_np(0.04, 0.16, b - r)
    out = np.stack([
        r * (1.0 - blue_w * 0.25) + 0.08 * blue_w,
        g * (1.0 - blue_w * 0.10) + 0.18 * blue_w,
        np.clip(b * 1.12 + 0.08 * blue_w, 0.0, 1.0),
    ], axis=2)
    return np.clip(out, 0.0, 1.0)

def main():
    print("=== MANDALORE v0.5.0 SHIP UPGRADE START ===")
    # 1. Gauntlet (Kom'rk-class)
    p = os.path.join(ASSETS, r"og\gauntlet.glb")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=p)
    for o in list(bpy.data.objects):
        if o.type == "MESH" and o.name.lower() == "plane" and len(o.data.polygons) <= 4:
            bpy.data.objects.remove(o, do_unlink=True)
            print("  REMOVED stray Plane from gauntlet.glb")
    weld_smooth(40.0)
    for m in bpy.data.materials:
        if "light" in m.name.lower():
            m.use_backface_culling = False
            bsdf = get_bsdf(m)
            if bsdf:
                bsdf.inputs["Base Color"].default_value = (0.36, 0.88, 1.0, 1.0)
                bsdf.inputs["Emission Color"].default_value = (0.24, 0.82, 1.0, 1.0)
                bsdf.inputs["Emission Strength"].default_value = 5.5
        else:
            upgrade_mat(m, f"gauntlet_{m.name}", 301, 0.46, 0.68, 0.22, 0.48, color_fn=mando_tint)
    export_glb(p)

    # 2. Firespray
    p = os.path.join(ASSETS, r"fotg\firespray.glb")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=p)
    weld_smooth(38.0)
    for m in bpy.data.materials:
        upgrade_mat(m, "firespray_hull", 313, 0.50, 0.72, 0.18, 0.38)
    export_glb(p)

    # 3. TIE/sa Bomber
    p = os.path.join(ASSETS, r"fotg\tie-bomber.glb")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=p)
    weld_smooth(38.0)
    for m in bpy.data.materials:
        upgrade_mat(m, "tie_bomber_hull", 331, 0.46, 0.68, 0.28, 0.52)
    export_glb(p)

    try:
        shutil.rmtree(TMP_DIR, ignore_errors=True)
    except Exception:
        pass
    print("=== MANDALORE v0.5.0 SHIP UPGRADE DONE ===")
    sys.stdout.flush()

if __name__ == "__main__":
    main()
    os._exit(0)
