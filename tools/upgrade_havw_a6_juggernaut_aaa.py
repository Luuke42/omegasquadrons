import os
import sys
import math
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix, Euler

# Omega Squadrons - HAVw A6 Juggernaut Clone Turbo Tank EXTREME AAA Sculptor & 2K PBR Overhaul
# Runs in Blender 5.3 (--background --python upgrade_havw_a6_juggernaut_aaa.py)
# Outputs:
#   - C:\Users\roese\Documents\godot-squadrons\assets\env\havw_a6_juggernaut_aaa.glb
#   - 3 close-up QA renders in scratch\turbo_tank_aaa\qa_renders\
# Coordinate contract (exported glTF +Y up):
#   Blender -Y = Forward -> glTF/Godot +Z = Forward
#   Blender +Z = Up      -> glTF/Godot +Y = Up
#   Blender +X = Left    -> glTF/Godot +X = Left
#   Wheel bottom exact Z = 0.0 -> glTF/Godot Y = 0.0
#   Total length ~ 52.0 meters, wheel radius = 4.36 meters.
# Strictly 7-bit ASCII.

SRC_GLB = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\sketchfab\havw_a6_juggernaut\havw_a6_juggernaut_glb.glb"
)
OUT_GLB = r"C:\Users\roese\Documents\godot-squadrons\assets\env\havw_a6_juggernaut_aaa.glb"
SCRATCH_DIR = (
    r"C:\Users\roese\.t3\userdata\providers\antigravity"
    r"\ac0a3dfd6dddb20962cecff6ee5fe65e19d3923be20e52c5ab52ff877f7e4c32"
    r"\antigravity-acp\brain\1624bad6-6093-48a3-95bd-f34d4973df33"
    r"\scratch\turbo_tank_aaa"
)
TEX_TMP_DIR = os.path.join(SCRATCH_DIR, "tex_2k")
QA_RENDER_DIR = os.path.join(SCRATCH_DIR, "qa_renders")
os.makedirs(TEX_TMP_DIR, exist_ok=True)
os.makedirs(QA_RENDER_DIR, exist_ok=True)
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)

# Raw Sketchfab dimensions: Y in [-0.755, +0.799] (len 1.554), +Y is Front, Z in [-0.002, +0.990]
SCALE = 33.4  # 1.554 * 33.4 = 51.90 meters total length!
RAW_Y_CENTER = 0.022
RAW_X_CENTER = 0.005
RAW_Z_FLOOR = -0.0015

# Axle raw Y positions (front -> rear in raw +Y-front coordinates)
RAW_AXLE_YS = [0.6685, 0.3695, 0.0875, -0.2085, -0.4955]
WHEEL_RADIUS = 4.36
WHEEL_WIDTH = 5.65
WHEEL_X_OFFSET = 8.95  # Half-track center X (outer tire edge ~ +/- 11.78m -> 23.5m wide stance)


def raw_to_metric(x_raw, y_raw, z_raw):
    # Rotate 180 deg around Z so raw +Y (front) -> Blender -Y (forward -> glTF +Z forward)
    xm = -(x_raw - RAW_X_CENTER) * SCALE
    ym = -(y_raw - RAW_Y_CENTER) * SCALE
    zm = (z_raw - RAW_Z_FLOOR) * SCALE
    return Vector((xm, ym, zm))


# ---------------------------------------------------------------------------
# Fast Vectorized NumPy 2K PBR Texture Synthesis & Film-Reference Grading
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
        val += amp * value_noise2(x * freq, y * freq, seed + o * 37)
        norm += amp
        freq *= 2.03
        amp *= 0.5
    return val / max(1e-6, norm)


def smoothstep_np(e0, e1, x):
    t = np.clip((x - e0) / max(1e-6, (e1 - e0)), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def upscale_bilinear(arr, tw, th):
    h, w, _ = arr.shape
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


def box_blur_2d(arr2d, radius=1):
    out = arr2d.astype(np.float32)
    k = 2 * radius + 1
    for axis in (0, 1):
        pad_cfg = [(0, 0), (0, 0)]
        pad_cfg[axis] = (radius, radius)
        p = np.pad(out, pad_cfg, mode="edge")
        zshape = list(p.shape)
        zshape[axis] = 1
        p = np.concatenate([np.zeros(zshape, dtype=np.float32), p], axis=axis)
        cs = np.cumsum(p, axis=axis)
        if axis == 0:
            out = (cs[k:, :] - cs[:-k, :]) / float(k)
        else:
            out = (cs[:, k:] - cs[:, :-k]) / float(k)
    return out


def height_to_normal(hmap, strength=2.8):
    # OpenGL tangent-space normal map (+X right, +Y up, +Z out)
    dx = np.roll(hmap, -1, axis=1) - np.roll(hmap, 1, axis=1)
    dy = np.roll(hmap, -1, axis=0) - np.roll(hmap, 1, axis=0)
    nx = -dx * strength
    ny = -dy * strength
    nz = np.ones_like(hmap, dtype=np.float32)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz + 1e-8)
    n_rgb = np.stack([nx * inv_len * 0.5 + 0.5, ny * inv_len * 0.5 + 0.5, nz * inv_len * 0.5 + 0.5], axis=2)
    return np.clip(n_rgb, 0.0, 1.0).astype(np.float32)


def img_to_np(img):
    w, h = img.size
    if w == 0 or h == 0:
        return None
    return np.array(img.pixels[:], dtype=np.float32).reshape((h, w, 4))


def np_to_packed_img(name, rgba, colorspace="sRGB"):
    h, w, c = rgba.shape
    if c == 3:
        rgba = np.concatenate([rgba, np.ones((h, w, 1), dtype=np.float32)], axis=2)
    rgba = np.clip(rgba, 0.0, 1.0).astype(np.float32)
    out_path = os.path.join(TEX_TMP_DIR, f"{name}.png")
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


def make_armor_panel_detail(res=2048, seed=19, grid_n=6):
    # Authentic ILM Star Wars irregular armor plating (NO dense graph-paper checkerboards!):
    # Sparse asymmetric panel seams, broad brushed titanium grain, subtle oil streaks & edge chipping.
    yy, xx = np.mgrid[0:res, 0:res].astype(np.float32)
    u = xx / float(res)
    v = yy / float(res)

    # Irregular non-uniform horizontal & vertical armor plate divisions
    u_divs = [0.0, 0.19, 0.44, 0.63, 0.85, 1.0]
    v_divs = [0.0, 0.27, 0.58, 0.81, 1.0]
    seam_u = np.zeros((res, res), dtype=np.float32)
    seam_v = np.zeros((res, res), dtype=np.float32)
    cell_x = np.zeros((res, res), dtype=np.int64)
    cell_y = np.zeros((res, res), dtype=np.int64)
    for i, d in enumerate(u_divs):
        seam_u = np.maximum(seam_u, 1.0 - smoothstep_np(0.0012, 0.0036, np.abs(u - d)))
        cell_x += (u >= d).astype(np.int64)
    for i, d in enumerate(v_divs):
        seam_v = np.maximum(seam_v, 1.0 - smoothstep_np(0.0012, 0.0036, np.abs(v - d)))
        cell_y += (v >= d).astype(np.int64)

    # Staggered vertical sub-seams per row so plates interlock organically like real ship armor!
    row_shift = _hash2(cell_y, np.zeros_like(cell_y), seed + 3) * 0.37
    u_stagger = np.mod(u * 3.0 + row_shift, 1.0)
    seam_sub = (1.0 - smoothstep_np(0.0025, 0.0075, np.minimum(u_stagger, 1.0 - u_stagger))) * 0.65

    panel_var = (_hash2(cell_x, cell_y, seed + 7) - 0.5) * 0.09
    seam = np.clip(np.maximum(np.maximum(seam_u, seam_v), seam_sub), 0.0, 1.0)

    # Organic directional rain/soot grime streaks, broad battle weathering & fine brushed metal
    macro_wear = fbm2(u * 5.2 + 1.3, v * 5.2 - 2.1, 5, seed + 17)
    streaks = fbm2(u * 18.0 + 0.7, v * 3.2 + 3.7, 4, seed + 41)
    brush = fbm2(u * 42.0, v * 12.0, 3, seed + 59)
    micro = fbm2(u * 56.0, v * 56.0, 3, seed + 73)

    # Subtle grime concentrating along seams and streaks (no fake dots or grid lines!)
    rivets = np.zeros((res, res), dtype=np.float32)
    grime = np.clip((macro_wear * 0.52 + streaks * 0.48 - 0.36) * 1.35 + seam * 0.25, 0.0, 1.0)
    hmap = np.clip(0.55 + panel_var - seam * 0.28 + (brush - 0.5) * 0.06 + (micro - 0.5) * 0.05 - grime * 0.04, 0.0, 1.0)
    return hmap, seam, grime, rivets, micro


def wire_pbr_material(mat, bc_img=None, orm_img=None, nrm_img=None, emi_img=None,
                      bc_val=(0.75, 0.76, 0.77, 1.0), met_val=0.25, rgh_val=0.58,
                      nrm_strength=1.0, emi_col=(0.0, 0.0, 0.0, 1.0), emi_strength=0.0):
    mat.use_nodes = True
    mat.use_backface_culling = False
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (540, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (200, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    bsdf.inputs["Base Color"].default_value = bc_val
    bsdf.inputs["Metallic"].default_value = met_val
    bsdf.inputs["Roughness"].default_value = rgh_val
    bsdf.inputs["Emission Color"].default_value = emi_col
    bsdf.inputs["Emission Strength"].default_value = emi_strength

    if bc_img is not None:
        tb = nt.nodes.new("ShaderNodeTexImage")
        tb.image = bc_img
        tb.location = (-360, 260)
        nt.links.new(tb.outputs["Color"], bsdf.inputs["Base Color"])

    if orm_img is not None:
        to = nt.nodes.new("ShaderNodeTexImage")
        to.image = orm_img
        to.location = (-440, -20)
        sep = nt.nodes.new("ShaderNodeSeparateColor")
        sep.location = (-140, -20)
        nt.links.new(to.outputs["Color"], sep.inputs["Color"])
        nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
        bsdf.inputs["Roughness"].default_value = 1.0
        bsdf.inputs["Metallic"].default_value = 1.0

    if nrm_img is not None:
        tn = nt.nodes.new("ShaderNodeTexImage")
        tn.image = nrm_img
        tn.location = (-440, -320)
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = nrm_strength
        nm.location = (-140, -320)
        nt.links.new(tn.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    if emi_img is not None:
        te = nt.nodes.new("ShaderNodeTexImage")
        te.image = emi_img
        te.location = (-360, -580)
        nt.links.new(te.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emi_strength if emi_strength > 0.0 else 1.0

    return mat


def upgrade_existing_hull_material(mat, tag, seed=11, is_underchassis=False):
    # Takes existing Sketchfab diffuse image -> upscales to 2048x2048, film-grades Republic dirty-white
    # & crimson markings, injects sharp panel seams + soot/mud splatter, builds matched 2K Normal & ORM!
    res = 2048
    src_img = None
    if mat.use_nodes and mat.node_tree:
        for n in mat.node_tree.nodes:
            if n.type == "TEX_IMAGE" and n.image is not None:
                src_img = n.image
                break

    hmap, seam, grime, rivets, micro = make_armor_panel_detail(res, seed=seed, grid_n=16 if not is_underchassis else 12)

    if src_img is not None:
        arr = img_to_np(src_img)
        rgb = upscale_bilinear(arr[:, :, :3], res, res)
    else:
        rgb = np.full((res, res, 3), 0.68 if not is_underchassis else 0.34, dtype=np.float32)

    # Crisp edge-preserving unsharp mask on original hand-painted panel lines
    lum = rgb[:, :, 0] * 0.299 + rgb[:, :, 1] * 0.587 + rgb[:, :, 2] * 0.114
    lum_blur = box_blur_2d(lum, 2)
    detail_hi = lum - lum_blur
    rgb = np.clip(rgb + detail_hi[..., None] * 0.62, 0.0, 1.0)

    # Detect Republic crimson red markings (high R vs G/B) and enrich them film-accurately
    red_mask = smoothstep_np(0.08, 0.22, rgb[:, :, 0] - 0.5 * (rgb[:, :, 1] + rgb[:, :, 2]))
    # Grade armor plates toward battle-worn ROTS dirty battleship-white (#BEC2C4) with rich contrast
    if not is_underchassis:
        armor_tint = np.array([0.96, 0.97, 0.98], dtype=np.float32)
        rgb = rgb * armor_tint[None, None, :]
        # Deepen crimson Republic stripes slightly while chipping paint edges
        crimson = np.array([0.46, 0.085, 0.085], dtype=np.float32)
        chip = smoothstep_np(0.58, 0.78, micro) * 0.32
        rgb = rgb * (1.0 - red_mask[..., None] * 0.55) + (
            crimson[None, None, :] * (1.0 - chip[..., None]) + rgb * chip[..., None]
        ) * (red_mask[..., None] * 0.55)
        # Mud/soot battle grime & subtle original panel-seam enhancement (preserve original Sketchfab panel layout!)
        mud_col = np.array([0.16, 0.145, 0.13], dtype=np.float32)
        mud_w = np.clip(grime * 0.18, 0.0, 0.26)[..., None]
        rgb = rgb * (1.0 - mud_w) + mud_col[None, None, :] * mud_w
        seam_dark = np.clip(1.0 - seam * 0.12, 0.72, 1.0)[..., None]
        rgb = np.clip(rgb * seam_dark, 0.0, 1.0)
    else:
        # Dark oily titanium/gunmetal underchassis, suspension struts, & heavy mud splatter
        steel_tint = np.array([0.74, 0.76, 0.79], dtype=np.float32)
        rgb = rgb * steel_tint[None, None, :]
        mud_col = np.array([0.15, 0.13, 0.11], dtype=np.float32)
        mud_w = np.clip(grime * 0.30, 0.0, 0.40)[..., None]
        rgb = rgb * (1.0 - mud_w) + mud_col[None, None, :] * mud_w
        rgb = np.clip(rgb * (1.0 - seam[..., None] * 0.10), 0.0, 1.0)

    # Derive normal map primarily from original crisp panel-line luminance + fine brushed steel grain!
    src_h = np.clip(lum * 0.80 + detail_hi * 1.85, 0.0, 1.0)
    comb_h = np.clip(src_h * 0.84 + hmap * 0.16, 0.0, 1.0)
    nrm_rgb = height_to_normal(comb_h, strength=3.6 if not is_underchassis else 4.2)

    # ORM map: R=AO, G=Roughness, B=Metallic
    ao = np.clip(1.0 - seam * 0.48 - grime * 0.26 - np.clip(-detail_hi * 2.2, 0.0, 0.35), 0.28, 1.0)
    if not is_underchassis:
        edge_wear = smoothstep_np(0.06, 0.18, np.abs(detail_hi) + seam * 0.12) * (0.45 + 0.55 * micro)
        rgh = np.clip(0.56 + grime * 0.26 - edge_wear * 0.22 + (micro - 0.5) * 0.08, 0.30, 0.90)
        met = np.clip(0.18 + edge_wear * 0.48 - grime * 0.12 - red_mask * 0.10, 0.06, 0.76)
    else:
        rgh = np.clip(0.42 + grime * 0.38 + (micro - 0.5) * 0.10, 0.24, 0.88)
        met = np.clip(0.62 - grime * 0.38 + seam * 0.10, 0.14, 0.88)
    orm_rgb = np.stack([ao, rgh, met], axis=2).astype(np.float32)

    bc_img = np_to_packed_img(f"jugg_{tag}_BC", rgb, "sRGB")
    nrm_img = np_to_packed_img(f"jugg_{tag}_NRM", nrm_rgb, "Non-Color")
    orm_img = np_to_packed_img(f"jugg_{tag}_ORM", orm_rgb, "Non-Color")
    wire_pbr_material(mat, bc_img=bc_img, orm_img=orm_img, nrm_img=nrm_img, nrm_strength=1.15)
    print(f"Upgraded hull material {mat.name} -> 2048x2048 PBR ({tag})")


def create_aaa_materials():
    mats = {}
    res = 2048

    # 1. Republic Dirty-White Weathered Armor Plates (for new beveled armor panels, turrets, rocket pods, watchtower)
    hmap, seam, grime, rivets, micro = make_armor_panel_detail(res, seed=101, grid_n=10)
    yy, xx = np.mgrid[0:res, 0:res].astype(np.float32)
    u = xx / float(res)
    v = yy / float(res)
    scorch = fbm2(u * 5.2 + 2.1, v * 5.2 - 1.4, 5, 131)
    base_col = np.array([0.745, 0.760, 0.768], dtype=np.float32)  # #BEC2C4 film dirty-white
    rgb = np.ones((res, res, 3), dtype=np.float32) * base_col[None, None, :]
    # Subtle Republic crimson tactical stripe accents on low V band + weathered soot
    grime_col = np.array([0.22, 0.21, 0.20], dtype=np.float32)
    gw = np.clip(grime * 0.36 + smoothstep_np(0.62, 0.86, scorch) * 0.22, 0.0, 0.56)[..., None]
    rgb = rgb * (1.0 - gw) + grime_col[None, None, :] * gw
    rgb = np.clip(rgb * (1.0 - seam[..., None] * 0.42 - rivets[..., None] * 0.16) + (micro[..., None] - 0.5) * 0.05, 0.0, 1.0)
    nrm = height_to_normal(hmap, strength=3.6)
    ao = np.clip(1.0 - seam * 0.52 - grime * 0.24, 0.30, 1.0)
    rgh = np.clip(0.54 + grime * 0.28 + (micro - 0.5) * 0.10, 0.32, 0.88)
    met = np.clip(0.24 - grime * 0.14 + seam * 0.22, 0.08, 0.62)
    orm = np.stack([ao, rgh, met], axis=2)
    m_armor = bpy.data.materials.new("Jugg_Armor_White_AAA")
    wire_pbr_material(
        m_armor,
        bc_img=np_to_packed_img("jugg_armor_white_BC", rgb, "sRGB"),
        orm_img=np_to_packed_img("jugg_armor_white_ORM", orm, "Non-Color"),
        nrm_img=np_to_packed_img("jugg_armor_white_NRM", nrm, "Non-Color"),
        nrm_strength=1.15,
    )
    mats["armor_white"] = m_armor

    # 2. Republic Crimson Battle-Worn Markings Armor (for chevrons, hull bands, rocket pod trim)
    rgb_c = np.ones((res, res, 3), dtype=np.float32) * np.array([0.46, 0.082, 0.085], dtype=np.float32)[None, None, :]
    chip = smoothstep_np(0.62, 0.78, micro * 0.65 + grime * 0.35)[..., None]
    rgb_c = rgb_c * (1.0 - chip * 0.58) + np.array([0.62, 0.64, 0.66], dtype=np.float32)[None, None, :] * (chip * 0.58)
    rgb_c = np.clip(rgb_c * (1.0 - seam[..., None] * 0.38 - grime[..., None] * 0.20), 0.0, 1.0)
    m_crim = bpy.data.materials.new("Jugg_Armor_Crimson_AAA")
    wire_pbr_material(
        m_crim,
        bc_img=np_to_packed_img("jugg_crimson_BC", rgb_c, "sRGB"),
        orm_img=np_to_packed_img("jugg_crimson_ORM", orm, "Non-Color"),
        nrm_img=np_to_packed_img("jugg_crimson_NRM", nrm, "Non-Color"),
        nrm_strength=1.10,
    )
    mats["armor_crimson"] = m_crim

    # 3. Dark Gunmetal Titanium Wheel Tread & Heavy Suspension Steel (2K PBR with muddy grooves & brushed edges)
    w_noise = fbm2(u * 14.0, v * 14.0, 5, 211)
    w_fine = fbm2(u * 48.0, v * 48.0, 3, 241)
    w_streak = fbm2(u * 4.0, v * 36.0, 4, 277)
    mud_m = smoothstep_np(0.46, 0.78, w_noise * 0.65 + w_streak * 0.35)
    tread_base = np.array([0.135, 0.142, 0.152], dtype=np.float32)
    mud_dust = np.array([0.23, 0.195, 0.165], dtype=np.float32)
    scuff_metal = np.array([0.36, 0.38, 0.41], dtype=np.float32)
    scuff_m = smoothstep_np(0.66, 0.84, w_fine)
    w_rgb = tread_base[None, None, :] * (1.0 - mud_m[..., None] * 0.48) + mud_dust[None, None, :] * (mud_m[..., None] * 0.48)
    w_rgb = w_rgb * (1.0 - scuff_m[..., None] * 0.38) + scuff_metal[None, None, :] * (scuff_m[..., None] * 0.38)
    w_h = np.clip(0.5 + (w_fine - 0.5) * 0.35 + (w_streak - 0.5) * 0.25 - mud_m * 0.12, 0.0, 1.0)
    w_nrm = height_to_normal(w_h, strength=4.2)
    w_ao = np.clip(0.95 - mud_m * 0.35, 0.35, 1.0)
    w_rgh = np.clip(0.46 + mud_m * 0.42 - scuff_m * 0.24, 0.22, 0.92)
    w_met = np.clip(0.64 - mud_m * 0.52 + scuff_m * 0.28, 0.08, 0.92)
    w_orm = np.stack([w_ao, w_rgh, w_met], axis=2)
    m_tire = bpy.data.materials.new("Jugg_Wheel_Titanium_AAA")
    wire_pbr_material(
        m_tire,
        bc_img=np_to_packed_img("jugg_wheel_tire_BC", w_rgb, "sRGB"),
        orm_img=np_to_packed_img("jugg_wheel_tire_ORM", w_orm, "Non-Color"),
        nrm_img=np_to_packed_img("jugg_wheel_tire_NRM", w_nrm, "Non-Color"),
        nrm_strength=1.25,
    )
    mats["wheel_tire"] = m_tire

    # 4. Weathered Alloy Wheel Rim & Hubcap (bright brushed steel-grey rim with oil & mud grime matching uploaded_media_3/4/5)
    rim_base = np.array([0.58, 0.60, 0.62], dtype=np.float32)
    rim_rgb = rim_base[None, None, :] * (1.0 - mud_m[..., None] * 0.42) + np.array([0.22, 0.19, 0.16], dtype=np.float32)[None, None, :] * (mud_m[..., None] * 0.42)
    rim_rgb = np.clip(rim_rgb + (w_fine[..., None] - 0.5) * 0.10, 0.0, 1.0)
    rim_rgh = np.clip(0.38 + mud_m * 0.40, 0.22, 0.86)
    rim_met = np.clip(0.76 - mud_m * 0.44, 0.22, 0.92)
    rim_orm = np.stack([w_ao, rim_rgh, rim_met], axis=2)
    m_rim = bpy.data.materials.new("Jugg_Wheel_Rim_AAA")
    wire_pbr_material(
        m_rim,
        bc_img=np_to_packed_img("jugg_wheel_rim_BC", rim_rgb, "sRGB"),
        orm_img=np_to_packed_img("jugg_wheel_rim_ORM", rim_orm, "Non-Color"),
        nrm_img=np_to_packed_img("jugg_wheel_rim_NRM", w_nrm, "Non-Color"),
        nrm_strength=1.10,
    )
    mats["wheel_rim"] = m_rim

    # 5. Dark Gunmetal Weapon Barrels, Radiator Fins & Structural Steel
    gun_base = np.array([0.20, 0.215, 0.235], dtype=np.float32)
    gun_rgb = np.clip(gun_base[None, None, :] + (w_fine[..., None] - 0.5) * 0.09 - grime[..., None] * 0.06, 0.04, 0.65)
    gun_rgh = np.clip(0.32 + grime * 0.28, 0.18, 0.72)
    gun_met = np.clip(0.84 - grime * 0.24, 0.48, 0.95)
    gun_orm = np.stack([ao, gun_rgh, gun_met], axis=2)
    m_gun = bpy.data.materials.new("Jugg_Gunmetal_AAA")
    wire_pbr_material(
        m_gun,
        bc_img=np_to_packed_img("jugg_gunmetal_BC", gun_rgb, "sRGB"),
        orm_img=np_to_packed_img("jugg_gunmetal_ORM", gun_orm, "Non-Color"),
        nrm_img=np_to_packed_img("jugg_gunmetal_NRM", w_nrm, "Non-Color"),
        nrm_strength=0.95,
    )
    mats["gunmetal"] = m_gun

    # 6. Polished Hydraulic Chrome Piston Steel (gleaming shocks visible between wheel arches!)
    m_chrome = bpy.data.materials.new("Jugg_Hydraulic_Chrome_AAA")
    wire_pbr_material(m_chrome, bc_val=(0.80, 0.83, 0.86, 1.0), met_val=0.94, rgh_val=0.18)
    mats["chrome"] = m_chrome

    # 7. Glowing Blue-White Bridge Tactical Viewport Slits
    m_visor = bpy.data.materials.new("Jugg_Bridge_Viewport_Glow")
    wire_pbr_material(
        m_visor,
        bc_val=(0.35, 0.72, 0.95, 1.0),
        met_val=0.15,
        rgh_val=0.10,
        emi_col=(0.42, 0.84, 1.0, 1.0),
        emi_strength=6.5,
    )
    mats["viewport_glow"] = m_visor

    # 8. Blazing Warm-White Quad LED Floodlight Lenses (piercing Umbara's dark mist!)
    m_flood = bpy.data.materials.new("Jugg_Floodlight_LED_Glow")
    wire_pbr_material(
        m_flood,
        bc_val=(1.0, 0.97, 0.90, 1.0),
        met_val=0.05,
        rgh_val=0.08,
        emi_col=(1.0, 0.94, 0.80, 1.0),
        emi_strength=16.0,
    )
    mats["floodlight_glow"] = m_flood

    # 9. Aviation Beacon / Rear Marker / Rocket Arming Crimson-Red Glow
    m_beacon = bpy.data.materials.new("Jugg_Beacon_Red_Glow")
    wire_pbr_material(
        m_beacon,
        bc_val=(1.0, 0.14, 0.10, 1.0),
        met_val=0.10,
        rgh_val=0.12,
        emi_col=(1.0, 0.18, 0.08, 1.0),
        emi_strength=11.0,
    )
    mats["beacon_red"] = m_beacon

    # 10. Rocket Warhead Tip (crimson painted ordnance tip inside launcher tubes)
    m_warhead = bpy.data.materials.new("Jugg_Rocket_Warhead")
    wire_pbr_material(
        m_warhead,
        bc_val=(0.72, 0.12, 0.08, 1.0),
        met_val=0.45,
        rgh_val=0.35,
        emi_col=(1.0, 0.36, 0.08, 1.0),
        emi_strength=1.4,
    )
    mats["warhead"] = m_warhead

    return mats


# ---------------------------------------------------------------------------
# BMesh High-Detail Hard-Surface Primitives & UV Auto-Box Projection
# ---------------------------------------------------------------------------

def apply_box_uv(bm, scale=0.12):
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                u, v = co.x * scale, co.y * scale
            elif ax >= ay and ax >= az:
                u, v = co.y * scale, co.z * scale
            else:
                u, v = co.x * scale, co.z * scale
            loop[uv_layer].uv = (u, v)


def finalize_mesh_obj(name, bm, mat_list, parent=None, location=(0.0, 0.0, 0.0), smooth_deg=36.0, uv_scale=0.10):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    apply_box_uv(bm, scale=uv_scale)
    me = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(me)
    bm.free()
    for m in mat_list:
        me.materials.append(m)
    obj = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(obj)
    if parent is not None:
        obj.parent = parent
    obj.location = Vector(location)

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    try:
        bpy.ops.object.shade_smooth()
        bpy.ops.object.shade_smooth_by_angle(angle=math.radians(smooth_deg), keep_sharp_edges=True)
    except Exception:
        for p in me.polygons:
            p.use_smooth = True
    return obj


def bm_add_box(bm, size, center=(0, 0, 0), rot=(0, 0, 0), bevel=0.0, mat_idx=0):
    mat = Matrix.Translation(Vector(center)) @ Euler(rot, "XYZ").to_matrix().to_4x4() @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    ret = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    verts = ret["verts"]
    faces = list({f for v in verts for f in v.link_faces})
    for f in faces:
        f.material_index = mat_idx
    if bevel > 0.0:
        edges = list({e for f in faces for e in f.edges})
        b_ret = bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=2, affect="EDGES", clamp_overlap=True)
        for f in b_ret.get("faces", []):
            f.material_index = mat_idx
    return faces


def bm_add_cyl(bm, r1, r2, depth, segs=32, center=(0, 0, 0), rot=(0, 0, 0), mat_idx=0, cap_ends=True):
    mat = Matrix.Translation(Vector(center)) @ Euler(rot, "XYZ").to_matrix().to_4x4()
    ret = bmesh.ops.create_cone(
        bm,
        cap_ends=cap_ends,
        cap_tris=False,
        segments=segs,
        radius1=r1,
        radius2=r2,
        depth=depth,
        matrix=mat,
    )
    verts = ret["verts"]
    faces = list({f for v in verts for f in v.link_faces})
    for f in faces:
        f.material_index = mat_idx
    return faces


def bm_add_revolved_profile(bm, profile_rx, segs=44, mat_indices=None, x_flip=1.0):
    # Revolves profile [(x_along_axle, radius), ...] around the X axis!
    # Cleanly builds deeply ribbed wheels with exact axle-centered origin (0,0,0)!
    rings = []
    for x_pos, rad in profile_rx:
        ring = []
        for si in range(segs):
            ang = (float(si) / float(segs)) * math.tau
            y = math.cos(ang) * rad
            z = math.sin(ang) * rad
            ring.append(bm.verts.new((x_pos * x_flip, y, z)))
        rings.append(ring)

    for ri in range(len(rings) - 1):
        r0 = rings[ri]
        r1 = rings[ri + 1]
        midx = mat_indices[ri] if (mat_indices and ri < len(mat_indices)) else 0
        for si in range(segs):
            sn = (si + 1) % segs
            try:
                if x_flip > 0:
                    f = bm.faces.new((r0[si], r0[sn], r1[sn], r1[si]))
                else:
                    f = bm.faces.new((r0[si], r1[si], r1[sn], r0[sn]))
                f.material_index = midx
            except ValueError:
                pass
    # Close inner/outer center caps if endpoints have r > 0.001
    for end_idx, flip_cap in [(0, True), (len(rings) - 1, False)]:
        x_end, r_end = profile_rx[end_idx]
        if r_end > 0.01:
            cv = bm.verts.new((x_end * x_flip, 0.0, 0.0))
            ring = rings[end_idx]
            midx = mat_indices[min(end_idx, len(mat_indices) - 1)] if mat_indices else 0
            for si in range(segs):
                sn = (si + 1) % segs
                try:
                    if (x_flip > 0) ^ flip_cap:
                        f = bm.faces.new((ring[si], ring[sn], cv))
                    else:
                        f = bm.faces.new((ring[sn], ring[si], cv))
                    f.material_index = midx
                except ValueError:
                    pass


# ---------------------------------------------------------------------------
# Hero AAA Sculptors: 10 Grooved Wheels, Turrets, Sponsons, Rocket Pods, Mast
# ---------------------------------------------------------------------------

def build_colossal_wheel(name, parent, axle_pos, is_left, mats):
    # Film-reference HAVw A6 wheel (uploaded_media_1/2/4/5):
    # - 44 radial segments, 7 deep concentric beveled steel/titanium tread ribs,
    # - 20 machined radial traction cross-cleats across the tire shoulders (unmistakable spin!),
    # - Heavy beveled weathered alloy outer rim ring,
    # - Deeply recessed dark gunmetal brake drum cavity with 16 cooling fins,
    # - Iconic central beveled hubcap with horizontal locking bar & 12 hex lug bolts!
    # Mat indices: 0 = wheel_tire, 1 = wheel_rim, 2 = gunmetal
    bm = bmesh.new()
    hw = WHEEL_WIDTH * 0.5  # 2.825m half-width
    R = WHEEL_RADIUS        # 4.36m exact tire outer radius
    x_flip = 1.0 if is_left else -1.0  # +X is outer face on Left (+X) side, -X is outer face on Right (-X) side

    # Build continuous high-precision revolved cross-section along X (from inner axle -> tread -> outer hub)
    prof = []
    m_ids = []

    def add_pt(x, r, mat_i=0):
        if prof:
            m_ids.append(mat_i)
        prof.append((x, r))

    # Inner axle hub sleeve & inner brake drum
    add_pt(-hw - 0.85, 0.95, 2)
    add_pt(-hw - 0.85, 1.38, 2)
    add_pt(-hw - 0.15, 1.52, 2)
    add_pt(-hw + 0.12, 2.75, 2)
    add_pt(-hw - 0.04, 3.10, 1)
    add_pt(-hw - 0.04, 3.82, 1)
    add_pt(-hw + 0.05, 4.18, 0)

    # 7 Deep Concentric Beveled Titanium Tread Ribs (exact ROTS silhouette from uploaded_media_1/2/5!)
    n_ribs = 7
    tread_x0 = -hw + 0.12
    tread_x1 = hw - 0.12
    rib_pitch = (tread_x1 - tread_x0) / float(n_ribs)
    r_crest = R
    r_shoulder = R - 0.10
    r_trough = R - 0.44  # Deep 44cm shadow grooves between titanium steel rings!

    for ri in range(n_ribs):
        xa = tread_x0 + ri * rib_pitch
        xb = xa + rib_pitch
        w_r = xb - xa
        # Slight crown across tire width (outermost ribs 3cm lower for authentic chamfered barrel profile)
        crown = 0.04 * (1.0 - ((float(ri) / (n_ribs - 1)) * 2.0 - 1.0) ** 2)
        rc = r_crest - 0.04 + crown
        rs = r_shoulder - 0.04 + crown
        rt = r_trough
        if ri > 0:
            add_pt(xa + w_r * 0.06, rt, 0)
        add_pt(xa + w_r * 0.16, rs, 0)
        add_pt(xa + w_r * 0.25, rc, 0)
        add_pt(xa + w_r * 0.75, rc, 0)
        add_pt(xa + w_r * 0.84, rs, 0)
        if ri < n_ribs - 1:
            add_pt(xa + w_r * 0.94, rt, 0)

    # Outer tire shoulder -> Heavy Beveled Alloy Outer Rim Ring -> Recessed Brake Drum -> Hubcap
    add_pt(hw - 0.05, 4.18, 0)
    add_pt(hw + 0.06, 3.96, 1)  # Outer beveled alloy tire guard lip
    add_pt(hw + 0.14, 3.64, 1)  # Broad weathered silver-grey alloy rim ring (uploaded_media_3/4/5)
    add_pt(hw + 0.10, 3.05, 1)
    add_pt(hw - 0.18, 2.86, 1)  # Deep chamfer step into dark brake dish
    add_pt(hw - 0.56, 2.66, 2)  # Dark recessed brake drum wall
    add_pt(hw - 0.56, 1.92, 2)  # Inner brake drum floor
    add_pt(hw - 0.34, 1.80, 1)  # Outer bevel of central armored hubcap
    add_pt(hw - 0.14, 1.62, 1)  # Hubcap bolt ring face
    add_pt(hw - 0.10, 1.18, 1)
    add_pt(hw + 0.02, 1.04, 1)  # Raised central armored hub boss
    add_pt(hw + 0.02, 0.02, 1)

    bm_add_revolved_profile(bm, prof, segs=44, mat_indices=m_ids, x_flip=x_flip)

    # 20 Machined Radial Traction Cross-Cleats recessed slightly below rib crests so 7 steel rings dominate silhouette!
    n_cleats = 20
    for ci in range(n_cleats):
        ang = (float(ci) / float(n_cleats)) * math.tau
        ca = math.cos(ang)
        sa = math.sin(ang)
        r_mid = R - 0.27
        cy = ca * r_mid
        cz = sa * r_mid
        bm_add_box(
            bm,
            size=(WHEEL_WIDTH - 0.44, 0.28, 0.34),
            center=(0.0, cy, cz),
            rot=(ang, 0.0, 0.0),
            bevel=0.03,
            mat_idx=2,
        )

    # 16 Radial Brake Drum Cooling Ribs inside outer recessed wheel dish
    for fi in range(16):
        ang = (float(fi) / 16.0) * math.tau
        rm = 2.34
        bm_add_box(
            bm,
            size=(0.24, 0.72, 0.14),
            center=((hw - 0.46) * x_flip, math.cos(ang) * rm, math.sin(ang) * rm),
            rot=(ang, 0.0, 0.0),
            bevel=0.02,
            mat_idx=2,
        )

    # Iconic Horizontal Recessed Armored Hub Locking Bar (signature visual from uploaded_media_3/4/5!)
    bm_add_box(
        bm,
        size=(0.30, 1.92, 0.48),
        center=((hw - 0.02) * x_flip, 0.0, 0.0),
        rot=(0.0, 0.0, 0.0),
        bevel=0.06,
        mat_idx=1,
    )
    bm_add_box(
        bm,
        size=(0.36, 1.48, 0.22),
        center=((hw + 0.04) * x_flip, 0.0, 0.0),
        rot=(0.0, 0.0, 0.0),
        bevel=0.03,
        mat_idx=2,
    )

    # 12 Heavy Protruding Hex Lug Bolts around the hubcap bolt circle
    for bi in range(12):
        ang = (float(bi) / 12.0) * math.tau
        rb = 1.42
        bm_add_cyl(
            bm,
            0.13,
            0.11,
            0.24,
            segs=6,
            center=((hw - 0.12) * x_flip, math.cos(ang) * rb, math.sin(ang) * rb),
            rot=(0.0, math.pi * 0.5, 0.0),
            mat_idx=2,
        )

    # 8 Outer Rim Reinforcement Gusset Plates around the alloy rim ring
    for gi in range(8):
        ang = (float(gi) / 8.0) * math.tau + math.pi / 8.0
        rg = 3.45
        bm_add_box(
            bm,
            size=(0.14, 0.58, 0.32),
            center=((hw + 0.12) * x_flip, math.cos(ang) * rg, math.sin(ang) * rg),
            rot=(ang, 0.0, 0.0),
            bevel=0.03,
            mat_idx=1,
        )

    obj = finalize_mesh_obj(
        name,
        bm,
        [mats["wheel_tire"], mats["wheel_rim"], mats["gunmetal"]],
        parent=parent,
        location=axle_pos,
        smooth_deg=34.0,
        uv_scale=0.14,
    )
    return obj


def build_front_turret(parent, pivot_pos, mats):
    # Forward Bridge Roof Dome Turret (uploaded_media_3 & 5):
    # Pivoted at dome base so Godot can rotate Turret_Front in yaw!
    # Mat indices: 0 = armor_white, 1 = gunmetal, 2 = armor_crimson, 3 = viewport_glow
    bm = bmesh.new()

    # Armored turret ring collar
    bm_add_cyl(bm, 2.28, 2.18, 0.45, segs=32, center=(0.0, 0.0, 0.22), mat_idx=1)

    # Hemispherical armored cupola dome (layered beveled dome)
    dome_prof = [
        (0.38, 2.12), (0.68, 2.08), (1.08, 1.92), (1.48, 1.64),
        (1.82, 1.24), (2.06, 0.72), (2.18, 0.25), (2.18, 0.01),
    ]
    # Build dome around Z axis
    segs = 32
    rings = []
    for zp, rp in dome_prof:
        ring = [bm.verts.new((math.cos(i * math.tau / segs) * rp, math.sin(i * math.tau / segs) * rp, zp)) for i in range(segs)]
        rings.append(ring)
    for ri in range(len(rings) - 1):
        for i in range(segs):
            inext = (i + 1) % segs
            f = bm.faces.new((rings[ri][i], rings[ri][inext], rings[ri + 1][inext], rings[ri + 1][i]))
            f.material_index = 0
    # Top hatch lid & sensor blisters
    bm_add_cyl(bm, 0.68, 0.62, 0.20, segs=24, center=(0.0, 0.35, 2.15), mat_idx=0)
    bm_add_box(bm, (0.45, 0.85, 0.38), center=(0.0, 0.25, 2.28), bevel=0.06, mat_idx=1)

    # Recessed armored gun slot cheek rails (facing -Y forward!)
    for sx in (-1.0, 1.0):
        bm_add_box(bm, (0.34, 2.25, 1.45), center=(sx * 0.72, -0.55, 1.22), bevel=0.06, mat_idx=0)
        bm_add_box(bm, (0.28, 0.90, 0.28), center=(sx * 1.45, -0.42, 1.15), bevel=0.04, mat_idx=2)

    # Glowing targeting optic slit beside gun mantlet
    bm_add_box(bm, (0.52, 0.28, 0.22), center=(0.0, -1.96, 1.56), bevel=0.02, mat_idx=3)

    # Heavy Armored Mantlet & Rotary Quad-Barrel / Heavy Twin Repeating Blaster Cannon (pointing -Y forward!)
    bm_add_box(bm, (1.15, 1.65, 0.92), center=(0.0, -1.65, 1.18), bevel=0.09, mat_idx=1)
    # Rear ammo feed drum
    bm_add_cyl(bm, 0.56, 0.56, 1.10, segs=24, center=(0.0, 1.55, 1.15), rot=(0.0, math.pi * 0.5, 0.0), mat_idx=1)
    # 4 Rotary heavy blaster barrels clustered around central axis pointing -Y
    barrel_offs = [(-0.22, 0.20), (0.22, 0.20), (-0.22, -0.20), (0.22, -0.20)]
    for bx, bz in barrel_offs:
        bm_add_cyl(bm, 0.125, 0.115, 3.65, segs=16, center=(bx, -3.55, 1.18 + bz), rot=(math.pi * 0.5, 0.0, 0.0), mat_idx=1)
        bm_add_cyl(bm, 0.16, 0.15, 0.42, segs=16, center=(bx, -5.28, 1.18 + bz), rot=(math.pi * 0.5, 0.0, 0.0), mat_idx=1)
    # Barrel clamp collars (3 rings along the rotary cluster)
    for cy_c in (-2.65, -3.65, -4.65):
        bm_add_cyl(bm, 0.46, 0.46, 0.24, segs=24, center=(0.0, cy_c, 1.18), rot=(math.pi * 0.5, 0.0, 0.0), mat_idx=1)
    # Central cooling spine & crimson heat shield
    bm_add_box(bm, (0.62, 1.40, 0.18), center=(0.0, -2.55, 1.62), bevel=0.03, mat_idx=2)

    return finalize_mesh_obj(
        "Turret_Front",
        bm,
        [mats["armor_white"], mats["gunmetal"], mats["armor_crimson"], mats["viewport_glow"]],
        parent=parent,
        location=pivot_pos,
        smooth_deg=36.0,
        uv_scale=0.22,
    )


def build_dorsal_turret(parent, pivot_pos, mats):
    # Iconic Dorsal Heavy Laser Cannon Turret with Conical Ribbed Base & Radar Dish (uploaded_media_3/4/5)
    # Pivoted at exact cupola base so Godot can sweep 360 deg!
    # Mat indices: 0 = armor_white, 1 = gunmetal, 2 = armor_crimson, 3 = viewport_glow
    bm = bmesh.new()

    # Conical armored base pedestal with 12 structural ribs
    bm_add_cyl(bm, 2.65, 1.65, 1.45, segs=32, center=(0.0, 0.0, 0.72), mat_idx=0)
    bm_add_cyl(bm, 2.82, 2.72, 0.32, segs=32, center=(0.0, 0.0, 0.16), mat_idx=1)
    for ri in range(12):
        ang = (float(ri) / 12.0) * math.tau
        bm_add_box(
            bm,
            size=(0.22, 1.25, 1.38),
            center=(math.cos(ang) * 2.02, math.sin(ang) * 2.02, 0.72),
            rot=(0.0, 0.0, ang + math.pi * 0.5),
            bevel=0.03,
            mat_idx=1,
        )

    # Rotating turret neck & armored gunner cradle
    bm_add_cyl(bm, 1.25, 1.15, 0.85, segs=24, center=(0.0, 0.0, 1.75), mat_idx=1)
    bm_add_box(bm, (1.95, 2.45, 1.35), center=(0.0, 0.18, 2.62), bevel=0.14, mat_idx=0)
    # Twin side armored cheek plates with crimson marking
    for sx in (-1.0, 1.0):
        bm_add_box(bm, (0.28, 2.10, 1.15), center=(sx * 1.12, 0.12, 2.62), bevel=0.05, mat_idx=0)
        bm_add_box(bm, (0.12, 1.20, 0.34), center=(sx * 1.26, 0.12, 2.62), bevel=0.02, mat_idx=2)

    # Iconic Circular Targeting Radar Dish mounted on right turret cheek (uploaded_media_3/4/5)
    bm_add_box(bm, (0.55, 0.25, 0.25), center=(-1.42, -0.25, 2.95), bevel=0.03, mat_idx=1)
    bm_add_cyl(bm, 0.92, 0.42, 0.28, segs=24, center=(-1.72, -0.35, 3.05), rot=(math.pi * 0.5, 0.0, 0.12), mat_idx=0)
    bm_add_cyl(bm, 0.14, 0.06, 0.65, segs=12, center=(-1.74, -0.68, 3.05), rot=(math.pi * 0.5, 0.0, 0.12), mat_idx=1)

    # Glowing gunner optic viewport
    bm_add_box(bm, (0.76, 0.32, 0.26), center=(0.0, -1.04, 2.98), bevel=0.02, mat_idx=3)

    # Heavy Long-Barrel Dorsal Laser Cannon (pointing -Y forward!)
    bm_add_cyl(bm, 0.42, 0.36, 1.85, segs=24, center=(0.0, -1.55, 2.58), rot=(math.pi * 0.5, 0.0, 0.0), mat_idx=1)
    bm_add_cyl(bm, 0.26, 0.20, 5.20, segs=20, center=(0.0, -4.60, 2.58), rot=(math.pi * 0.5, 0.0, 0.0), mat_idx=1)
    # Perforated heat sleeve & muzzle flash suppressor
    bm_add_cyl(bm, 0.34, 0.32, 1.65, segs=20, center=(0.0, -3.20, 2.58), rot=(math.pi * 0.5, 0.0, 0.0), mat_idx=0)
    bm_add_cyl(bm, 0.30, 0.26, 0.65, segs=20, center=(0.0, -7.25, 2.58), rot=(math.pi * 0.5, 0.0, 0.0), mat_idx=1)
    # Twin recoil damper pistons flanking the barrel
    for sx in (-0.44, 0.44):
        bm_add_cyl(bm, 0.11, 0.11, 2.15, segs=12, center=(sx, -2.10, 2.58), rot=(math.pi * 0.5, 0.0, 0.0), mat_idx=1)

    return finalize_mesh_obj(
        "Turret_Dorsal",
        bm,
        [mats["armor_white"], mats["gunmetal"], mats["armor_crimson"], mats["viewport_glow"]],
        parent=parent,
        location=pivot_pos,
        smooth_deg=36.0,
        uv_scale=0.22,
    )


def build_side_sponson(name, parent, pivot_pos, is_left, mats):
    # Film-reference Circular Side Sponson Blaster Pod (uploaded_media_3/4/5):
    # Flush circular armored mounting collar + rotating spherical turret drum +
    # iconic vertical twin-fin stabilizer bar + twin rapid-fire laser cannon barrels!
    # Mat indices: 0 = armor_white, 1 = gunmetal, 2 = armor_crimson
    bm = bmesh.new()
    s = 1.0 if is_left else -1.0  # +X outward for Left, -X outward for Right

    # Heavy circular beveled armored collar embedded into side hull wall
    bm_add_cyl(bm, 2.45, 2.18, 0.85, segs=32, center=(s * 0.20, 0.0, 0.0), rot=(0.0, math.pi * 0.5, 0.0), mat_idx=0)
    bm_add_cyl(bm, 1.92, 1.85, 1.15, segs=32, center=(s * 0.45, 0.0, 0.0), rot=(0.0, math.pi * 0.5, 0.0), mat_idx=1)

    # Spherical/beveled ball turret housing
    bm_add_cyl(bm, 1.55, 1.20, 1.35, segs=28, center=(s * 1.15, 0.0, 0.0), rot=(0.0, math.pi * 0.5, 0.0), mat_idx=0)
    bm_add_cyl(bm, 0.92, 0.72, 0.65, segs=24, center=(s * 1.88, 0.0, 0.0), rot=(0.0, math.pi * 0.5, 0.0), mat_idx=1)

    # Iconic Vertical Stabilizer Vane / Bar spanning above & below the circular pod (uploaded_media_3/4/5!)
    bm_add_cyl(bm, 0.24, 0.18, 5.10, segs=16, center=(s * 1.62, 0.0, 0.0), rot=(0.0, 0.0, 0.0), mat_idx=0)
    bm_add_box(bm, (0.36, 0.68, 4.40), center=(s * 1.48, 0.08, 0.0), bevel=0.05, mat_idx=0)
    bm_add_box(bm, (0.44, 0.52, 0.55), center=(s * 1.62, 0.0, 2.45), bevel=0.05, mat_idx=2)
    bm_add_box(bm, (0.44, 0.52, 0.55), center=(s * 1.62, 0.0, -2.45), bevel=0.05, mat_idx=2)

    # Twin Heavy Side Sponson Blaster Cannon Barrels (pointing -Y forward!)
    for bz in (-0.36, 0.36):
        bm_add_cyl(bm, 0.22, 0.18, 1.45, segs=16, center=(s * 1.72, -1.10, bz), rot=(math.pi * 0.5, 0.0, 0.0), mat_idx=1)
        bm_add_cyl(bm, 0.14, 0.12, 3.35, segs=16, center=(s * 1.72, -3.20, bz), rot=(math.pi * 0.5, 0.0, 0.0), mat_idx=1)
        bm_add_cyl(bm, 0.19, 0.17, 0.38, segs=16, center=(s * 1.72, -4.85, bz), rot=(math.pi * 0.5, 0.0, 0.0), mat_idx=1)
    # Rear counterweight / power pack
    bm_add_box(bm, (0.72, 1.35, 0.88), center=(s * 1.62, 1.15, 0.0), bevel=0.08, mat_idx=1)

    return finalize_mesh_obj(
        name,
        bm,
        [mats["armor_white"], mats["gunmetal"], mats["armor_crimson"]],
        parent=parent,
        location=pivot_pos,
        smooth_deg=36.0,
        uv_scale=0.22,
    )


def build_rocket_pod(name, parent, hinge_pos, is_left, mats):
    # Film-reference Dorsal Multi-Tube Armored Rocket Launcher Pod (uploaded_media_4 & 5):
    # Local origin = REAR ELEVATION HINGE so Godot pitches RocketPod_L / RocketPod_R smoothly!
    # Resting angle tilted cleanly upward (~24 deg) pointing forward (-Y) & up (+Z)!
    # 8 deeply recessed circular launch tubes (2 rows x 4 cols) with visible crimson rocket warheads!
    # Mat indices: 0 = armor_white, 1 = gunmetal, 2 = armor_crimson, 3 = warhead, 4 = beacon_red, 5 = chrome
    bm = bmesh.new()

    # Hinge bracket yoke at local origin (0,0,0)
    bm_add_cyl(bm, 0.42, 0.42, 2.55, segs=20, center=(0.0, 0.0, 0.0), rot=(0.0, math.pi * 0.5, 0.0), mat_idx=1)
    for sx in (-1.32, 1.32):
        bm_add_box(bm, (0.28, 0.95, 0.95), center=(sx, 0.0, -0.25), bevel=0.05, mat_idx=1)

    # Armored pod housing (extends from Y=0.35 rear to Y=-4.95 front, pitched upward by +24 deg around X!)
    # Note: In Blender, rotating around +X by -24 deg tilts -Y (forward) UPWARD toward +Z!
    # Wait: check R_x(a) on (0, -1, 0): y' = -cos(a), z' = -sin(a). So a = -24 deg -> z' = +sin(24 deg) > 0 (UP)!
    tilt = math.radians(-24.0)
    pod_mat = Matrix.Translation(Vector((0.0, -2.25, 1.25))) @ Euler((tilt, 0.0, 0.0), "XYZ").to_matrix().to_4x4()

    def add_pod_box(size, loc, bevel=0.06, mat_i=0):
        m = pod_mat @ Matrix.Translation(Vector(loc)) @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
        ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
        faces = list({f for v in ret["verts"] for f in v.link_faces})
        for f in faces:
            f.material_index = mat_i
        if bevel > 0.0:
            edges = list({e for f in faces for e in f.edges})
            bret = bmesh.ops.bevel(bm, geom=edges, offset=bevel, segments=2, affect="EDGES", clamp_overlap=True)
            for f in bret.get("faces", []):
                f.material_index = mat_i

    def add_pod_cyl(r1, r2, depth, segs, loc, rot=(math.pi * 0.5, 0.0, 0.0), mat_i=1):
        m = pod_mat @ Matrix.Translation(Vector(loc)) @ Euler(rot, "XYZ").to_matrix().to_4x4()
        ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=r1, radius2=r2, depth=depth, matrix=m)
        for f in {f for v in ret["verts"] for f in v.link_faces}:
            f.material_index = mat_i

    # Main armored clamshell casing (5.4m long, 2.55m wide, 1.52m tall)
    add_pod_box((2.58, 5.20, 1.50), (0.0, 0.0, 0.0), bevel=0.14, mat_i=0)
    # Beveled top armored rib plate & Republic crimson combat stripe
    add_pod_box((2.15, 4.65, 0.24), (0.0, 0.10, 0.80), bevel=0.06, mat_i=0)
    add_pod_box((2.64, 3.80, 0.24), (0.0, 0.05, 0.26), bevel=0.03, mat_i=2)
    # Dark recessed front launch face plate
    add_pod_box((2.32, 0.22, 1.24), (0.0, -2.54, 0.0), bevel=0.02, mat_i=1)
    # Armored front blast hood overhang & cheek deflectors
    add_pod_box((2.62, 0.65, 0.16), (0.0, -2.72, 0.72), bevel=0.04, mat_i=0)
    # Rear exhaust blast vent louver box
    add_pod_box((2.24, 0.35, 1.16), (0.0, 2.66, 0.0), bevel=0.04, mat_i=1)
    for li in range(5):
        lz = -0.44 + li * 0.22
        add_pod_box((2.10, 0.28, 0.07), (0.0, 2.78, lz), bevel=0.01, mat_i=0)

    # 8 Recessed Circular Launch Tubes (2 rows x 4 columns) with Visible Crimson Rocket Warheads!
    col_xs = [-0.82, -0.275, 0.275, 0.82]
    row_zs = [-0.30, 0.30]
    for cx in col_xs:
        for cz in row_zs:
            # Outer chamfered launch tube collar protruding from blast face
            add_pod_cyl(0.24, 0.22, 0.46, 20, (cx, -2.68, cz), mat_i=1)
            # Dark scorched tube bore rim
            add_pod_cyl(0.18, 0.18, 0.36, 16, (cx, -2.74, cz), mat_i=1)
            # Visible pointed crimson rocket warhead nose seated inside tube ready to launch!
            add_pod_cyl(0.135, 0.025, 0.38, 16, (cx, -2.80, cz), rot=(-math.pi * 0.5, 0.0, 0.0), mat_i=3)

    # Glowing amber-red arming status LEDs along front armored brow
    for lx in (-0.95, 0.0, 0.95):
        add_pod_box((0.26, 0.14, 0.10), (lx, -2.98, 0.72), bevel=0.01, mat_i=4)

    # Twin Chrome Hydraulic Elevation Lift Pistons supporting pod underside
    for sx in (-0.88, 0.88):
        bm_add_cyl(bm, 0.18, 0.18, 1.55, segs=16, center=(sx, -2.10, 0.15), rot=(math.radians(-18.0), 0.0, 0.0), mat_idx=1)
        bm_add_cyl(bm, 0.11, 0.11, 1.85, segs=16, center=(sx, -2.42, 0.95), rot=(math.radians(-18.0), 0.0, 0.0), mat_idx=5)

    return finalize_mesh_obj(
        name,
        bm,
        [mats["armor_white"], mats["gunmetal"], mats["armor_crimson"], mats["warhead"], mats["beacon_red"], mats["chrome"]],
        parent=parent,
        location=hinge_pos,
        smooth_deg=36.0,
        uv_scale=0.22,
    )


def build_watchtower_mast(parent, base_pos, mats):
    # Tall Iconic Rear Crow's Nest Watchtower Mast (uploaded_media_1/2/3/5):
    # Rises ~13.8 meters above rear hull deck (total height ~34.5 meters)!
    # Mat indices: 0 = armor_white, 1 = gunmetal, 2 = viewport_glow, 3 = beacon_red, 4 = armor_crimson
    bm = bmesh.new()

    mast_h = 11.8  # Pole height to observation pod floor

    # Heavy octagonal deck collar & base housing
    bm_add_cyl(bm, 1.42, 1.15, 0.75, segs=8, center=(0.0, 0.0, 0.38), mat_idx=0)
    bm_add_cyl(bm, 0.85, 0.72, 0.85, segs=16, center=(0.0, 0.0, 1.05), mat_idx=1)

    # Main telescoping cylindrical steel mast pole (24 segs)
    bm_add_cyl(bm, 0.38, 0.32, mast_h * 0.55, segs=24, center=(0.0, 0.0, 1.10 + mast_h * 0.275), mat_idx=0)
    bm_add_cyl(bm, 0.30, 0.26, mast_h * 0.50, segs=24, center=(0.0, 0.0, 1.10 + mast_h * 0.75), mat_idx=1)
    # Telescoping collar joint ring
    bm_add_cyl(bm, 0.44, 0.44, 0.48, segs=24, center=(0.0, 0.0, 1.10 + mast_h * 0.52), mat_idx=1)

    # Full 3D Ladder Assembly climbing the rear side (+Y) of the mast (26 rungs + twin side rails!)
    rail_y = 0.58
    for sx in (-0.34, 0.34):
        bm_add_cyl(bm, 0.055, 0.055, mast_h - 0.3, segs=10, center=(sx, rail_y, 1.10 + mast_h * 0.5), mat_idx=1)
    n_rungs = 26
    for ri in range(n_rungs):
        rz = 1.45 + (float(ri) / float(n_rungs - 1)) * (mast_h - 0.85)
        bm_add_cyl(bm, 0.042, 0.042, 0.74, segs=8, center=(0.0, rail_y, rz), rot=(0.0, math.pi * 0.5, 0.0), mat_idx=1)
        if ri % 4 == 0:
            # Mast standoff clamp
            bm_add_box(bm, (0.28, 0.52, 0.14), center=(0.0, 0.32, rz), bevel=0.02, mat_idx=1)

    # Crow's Nest Cylindrical Armored Observation Turret Pod at top (uploaded_media_1/3/5!)
    pod_z = 1.10 + mast_h
    bm_add_cyl(bm, 1.18, 1.38, 0.55, segs=32, center=(0.0, 0.0, pod_z + 0.22), mat_idx=1)
    bm_add_cyl(bm, 1.42, 1.42, 1.05, segs=32, center=(0.0, 0.0, pod_z + 0.98), mat_idx=0)
    # Wrap-around glowing cyan-white armored viewport band
    bm_add_cyl(bm, 1.36, 1.36, 0.44, segs=32, center=(0.0, 0.0, pod_z + 1.66), mat_idx=2)
    # Vertical armored viewport mullions (6 struts around observation slit)
    for mi in range(6):
        ang = (float(mi) / 6.0) * math.tau
        bm_add_box(
            bm,
            size=(0.16, 0.24, 0.56),
            center=(math.cos(ang) * 1.38, math.sin(ang) * 1.38, pod_z + 1.66),
            rot=(0.0, 0.0, ang),
            bevel=0.02,
            mat_idx=1,
        )
    # Upper armored dome cap & Republic crimson band
    bm_add_cyl(bm, 1.44, 1.24, 0.52, segs=32, center=(0.0, 0.0, pod_z + 2.12), mat_idx=0)
    bm_add_cyl(bm, 1.24, 0.65, 0.48, segs=32, center=(0.0, 0.0, pod_z + 2.58), mat_idx=0)
    bm_add_cyl(bm, 1.46, 1.46, 0.18, segs=32, center=(0.0, 0.0, pod_z + 0.85), mat_idx=4)

    # Apex Crimson Aviation Strobe Beacon + Comlink Whip Antenna
    bm_add_cyl(bm, 0.28, 0.24, 0.34, segs=16, center=(0.0, 0.0, pod_z + 2.94), mat_idx=1)
    bm_add_cyl(bm, 0.22, 0.18, 0.36, segs=16, center=(0.0, 0.0, pod_z + 3.24), mat_idx=3)
    bm_add_cyl(bm, 0.04, 0.015, 2.20, segs=8, center=(0.68, 0.35, pod_z + 3.55), mat_idx=1)

    return finalize_mesh_obj(
        "Watchtower_Mast",
        bm,
        [mats["armor_white"], mats["gunmetal"], mats["viewport_glow"], mats["beacon_red"], mats["armor_crimson"]],
        parent=parent,
        location=base_pos,
        smooth_deg=36.0,
        uv_scale=0.25,
    )


def build_hull_aaa_enhancements(parent, mats):
    # Adds film-reference AAA 3D sculpted details onto the cleaned Sketchfab main hull:
    # 1. Front & Rear Glowing Tactical Command Bridge Viewports with armored brows & mullions,
    # 2. Quad 2x2 Blazing Warm-White LED Floodlight Pods (upper brow, cheeks, under-chin) + rear tail markers,
    # 3. Massive Front & Rear Vertical Hydraulic Suspension Yokes between front/rear wheel pairs (uploaded_media_1/2/5),
    # 4. 10 Heavy Diagonal Hydraulic Shock Absorber Struts + Gleaming Chrome Pistons linking chassis to every wheel axle,
    # 5. Sleek Beveled Armored Louvered Side Radiator Pods (replacing ugly raw Sketchfab cubes),
    # 6. Waist Exposed Hydraulic Coupling Linkages (uploaded_media_3/4/5),
    # 7. 3D Beveled Armored Side Relief Plates, Rear Observation Dome, & Heavy Chassis Bumper Greebles!
    # Mat indices: 0=armor_white, 1=gunmetal, 2=armor_crimson, 3=chrome, 4=viewport_glow, 5=floodlight_glow, 6=beacon_red
    bm = bmesh.new()

    def add_quad_floodlight_pod(center, rot=(0.0, 0.0, 0.0), scale=1.0, cols=2, rows=2, stalk=(0.0, 0.0, 0.0)):
        m_base = Matrix.Translation(Vector(center)) @ Euler(rot, "XYZ").to_matrix().to_4x4()
        w = (0.38 * cols + 0.18) * scale
        h = (0.34 * rows + 0.16) * scale
        d = 0.50 * scale
        # Sleek beveled armored floodlight housing (republic white outer shroud + dark gunmetal bezel!)
        m_box = m_base @ Matrix.Diagonal((w, d, h, 1.0))
        ret = bmesh.ops.create_cube(bm, size=1.0, matrix=m_box)
        faces = list({f for v in ret["verts"] for f in v.link_faces})
        for f in faces:
            f.material_index = 0
        edges = list({e for f in faces for e in f.edges})
        bret = bmesh.ops.bevel(bm, geom=edges, offset=0.04 * scale, segments=2, affect="EDGES", clamp_overlap=True)
        for f in bret.get("faces", []):
            f.material_index = 0
        # Dark recessed reflector face bezel
        m_bez = m_base @ Matrix.Translation(Vector((0.0, -d * 0.46, 0.0))) @ Matrix.Diagonal((w * 0.88, 0.08 * scale, h * 0.86, 1.0))
        ret_b = bmesh.ops.create_cube(bm, size=1.0, matrix=m_bez)
        for f in {f for v in ret_b["verts"] for f in v.link_faces}:
            f.material_index = 1
        # Optional structural mounting bracket arm anchoring pod flush to hull (zero floating pods!)
        if Vector(stalk).length > 0.05:
            sv = Vector(stalk)
            m_st = Matrix.Translation(Vector(center) + sv * 0.5) @ Matrix.Diagonal((max(0.28, abs(sv.x)), max(0.28, abs(sv.y)), max(0.28, abs(sv.z)), 1.0))
            ret_s = bmesh.ops.create_cube(bm, size=1.0, matrix=m_st)
            for f in {f for v in ret_s["verts"] for f in v.link_faces}:
                f.material_index = 1
        # Individual blazing LED reflector lenses recessed cleanly in bezel
        for ci in range(cols):
            for ri in range(rows):
                lx = ((float(ci) - (cols - 1) * 0.5) * 0.34) * scale
                lz = ((float(ri) - (rows - 1) * 0.5) * 0.30) * scale
                m_led = m_base @ Matrix.Translation(Vector((lx, -d * 0.52, lz))) @ Euler((math.pi * 0.5, 0.0, 0.0), "XYZ").to_matrix().to_4x4()
                cret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=12, radius1=0.125 * scale, radius2=0.11 * scale, depth=0.10 * scale, matrix=m_led)
                for f in {f for v in cret["verts"] for f in v.link_faces}:
                    f.material_index = 5

    # 1. FRONT COMMAND BRIDGE GLOWING TACTICAL VIEWPORT SLIT (tucked cleanly flush into sloped bridge prow!)
    p_front_vis = raw_to_metric(0.005, 0.728, 0.506)
    bm_add_box(bm, (7.75, 0.42, 0.68), center=(0.0, p_front_vis.y + 0.35, p_front_vis.z), rot=(math.radians(-18.0), 0.0, 0.0), bevel=0.03, mat_idx=1)
    bm_add_box(bm, (7.45, 0.30, 0.40), center=(0.0, p_front_vis.y + 0.18, p_front_vis.z), rot=(math.radians(-18.0), 0.0, 0.0), bevel=0.01, mat_idx=4)
    # Subtle flush armored brow trim & 5 vertical viewport mullions
    bm_add_box(bm, (7.95, 0.65, 0.22), center=(0.0, p_front_vis.y + 0.28, p_front_vis.z + 0.36), rot=(math.radians(-16.0), 0.0, 0.0), bevel=0.04, mat_idx=0)
    for mx in (-2.90, -1.45, 0.0, 1.45, 2.90):
        bm_add_box(bm, (0.16, 0.36, 0.48), center=(mx, p_front_vis.y + 0.14, p_front_vis.z), rot=(math.radians(-18.0), 0.0, 0.0), bevel=0.01, mat_idx=1)
    # Flush side bridge cheek viewport slits (left & right)
    for sx in (-1.0, 1.0):
        p_sv = raw_to_metric(0.005 - sx * 0.132, 0.648, 0.506)
        bm_add_box(bm, (0.28, 4.15, 0.36), center=(sx * 4.52, p_sv.y, p_sv.z), rot=(0.0, 0.0, sx * math.radians(6.0)), bevel=0.01, mat_idx=4)
        bm_add_box(bm, (0.38, 4.35, 0.18), center=(sx * 4.58, p_sv.y, p_sv.z + 0.26), rot=(0.0, 0.0, sx * math.radians(6.0)), bevel=0.02, mat_idx=0)

    # 2. QUAD 2x2 BLAZING WARM-WHITE LED FLOODLIGHT PODS (sleek, bracket-mounted flush per uploaded_media_1 & 2!)
    # Upper front bridge roof brow corners (mounted cleanly on bridge top edge!)
    p_brow = raw_to_metric(0.005, 0.678, 0.556)
    add_quad_floodlight_pod((3.95, p_brow.y, p_brow.z + 0.32), rot=(math.radians(-8.0), 0.0, math.radians(-6.0)), scale=0.92, cols=2, rows=2, stalk=(0.0, 0.25, -0.45))
    add_quad_floodlight_pod((-3.95, p_brow.y, p_brow.z + 0.32), rot=(math.radians(-8.0), 0.0, math.radians(6.0)), scale=0.92, cols=2, rows=2, stalk=(0.0, 0.25, -0.45))
    # Front bridge mid-cheek outer corners (sleek flush pods angled forward-down onto Umbara ground!)
    p_cheek = raw_to_metric(0.005, 0.695, 0.432)
    add_quad_floodlight_pod((4.95, p_cheek.y, p_cheek.z), rot=(math.radians(-14.0), 0.0, math.radians(-10.0)), scale=0.95, cols=2, rows=2, stalk=(-0.55, 0.30, 0.0))
    add_quad_floodlight_pod((-4.95, p_cheek.y, p_cheek.z), rot=(math.radians(-14.0), 0.0, math.radians(10.0)), scale=0.95, cols=2, rows=2, stalk=(0.55, 0.30, 0.0))
    # Front under-chin twin floodlight bars (flush under chin edge!)
    p_chin = raw_to_metric(0.005, 0.742, 0.354)
    add_quad_floodlight_pod((3.05, p_chin.y, p_chin.z - 0.12), rot=(math.radians(-18.0), 0.0, 0.0), scale=0.96, cols=2, rows=1, stalk=(0.0, 0.30, 0.35))
    add_quad_floodlight_pod((-3.05, p_chin.y, p_chin.z - 0.12), rot=(math.radians(-18.0), 0.0, 0.0), scale=0.96, cols=2, rows=1, stalk=(0.0, 0.30, 0.35))
    # High main-hull roof front corners (seated directly on the actual flat main roof crest at Y_raw = 0.08, Z_raw = 0.62!)
    p_msh = raw_to_metric(0.005, 0.095, 0.618)
    add_quad_floodlight_pod((5.35, p_msh.y, p_msh.z + 0.36), rot=(math.radians(-10.0), 0.0, 0.0), scale=0.92, cols=2, rows=2, stalk=(0.0, 0.35, -0.55))
    add_quad_floodlight_pod((-5.35, p_msh.y, p_msh.z + 0.36), rot=(math.radians(-10.0), 0.0, 0.0), scale=0.92, cols=2, rows=2, stalk=(0.0, 0.35, -0.55))

    # 3. REAR COMMAND BRIDGE GLOWING VIEWPORT SLIT + CRIMSON TAIL MARKER LIGHTS
    p_rear_vis = raw_to_metric(0.005, -0.715, 0.452)
    bm_add_box(bm, (7.60, 0.56, 0.76), center=(0.0, p_rear_vis.y + 0.12, p_rear_vis.z), bevel=0.04, mat_idx=1)
    bm_add_box(bm, (7.10, 0.42, 0.42), center=(0.0, p_rear_vis.y + 0.24, p_rear_vis.z), bevel=0.02, mat_idx=4)
    for mx in (-2.40, 0.0, 2.40):
        bm_add_box(bm, (0.20, 0.54, 0.58), center=(mx, p_rear_vis.y + 0.28, p_rear_vis.z), bevel=0.02, mat_idx=1)
    # Rear crimson-red brake/marker light bars
    for sx in (-1.0, 1.0):
        bm_add_box(bm, (1.45, 0.36, 0.34), center=(sx * 4.25, p_rear_vis.y + 0.08, p_rear_vis.z - 2.35), bevel=0.03, mat_idx=6)

    # 4. MASSIVE FRONT & REAR CENTRAL HYDRAULIC SUSPENSION YOKES (signature detail between front wheels in uploaded_media_1/2/5!)
    for y_raw_end, sign_end in [(0.6685, -1.0), (-0.4955, 1.0)]:
        pe = raw_to_metric(0.005, y_raw_end, 0.18)
        # Central ribbed steel hydraulic ram housing
        bm_add_box(bm, (4.45, 3.85, 6.45), center=(0.0, pe.y, 5.45), bevel=0.14, mat_idx=1)
        # 5 Heavy horizontal ribbed armor plates across the front vertical yoke (uploaded_media_1!)
        for ri in range(5):
            rz = 3.10 + ri * 1.12
            bm_add_box(bm, (3.60, 4.35, 0.52), center=(0.0, pe.y + sign_end * 0.22, rz), bevel=0.06, mat_idx=0)
        # Twin flanking heavy vertical cylindrical hydraulic suspension columns with chrome pistons!
        for sx in (-3.65, 3.65):
            bm_add_cyl(bm, 1.28, 1.28, 5.20, segs=24, center=(sx, pe.y, 6.25), mat_idx=1)
            bm_add_cyl(bm, 1.42, 1.42, 0.52, segs=24, center=(sx, pe.y, 8.65), mat_idx=0)
            bm_add_cyl(bm, 1.42, 1.42, 0.52, segs=24, center=(sx, pe.y, 3.85), mat_idx=0)
            bm_add_cyl(bm, 0.72, 0.72, 3.10, segs=20, center=(sx, pe.y, 3.15), mat_idx=3)
            # Crimson mechanical warning collar
            bm_add_cyl(bm, 1.33, 1.33, 0.28, segs=24, center=(sx, pe.y, 7.65), mat_idx=2)
        # Heavy forged steel axle cross-beam connecting left & right wheel hubs
        bm_add_cyl(bm, 0.92, 0.92, WHEEL_X_OFFSET * 2.0 - 2.2, segs=20, center=(0.0, pe.y, WHEEL_RADIUS), rot=(0.0, math.pi * 0.5, 0.0), mat_idx=1)

    # 5. HEAVY DIAGONAL HYDRAULIC SHOCK STRUTS + CHROME PISTONS AT ALL 10 WHEEL STATIONS (uploaded_media_3/4/5!)
    for ai, y_raw_ax in enumerate(RAW_AXLE_YS):
        pax = raw_to_metric(0.005, y_raw_ax, 0.1305)
        # Full-width steel axle beam for inner axles
        if 0 < ai < 4:
            bm_add_cyl(bm, 0.85, 0.85, WHEEL_X_OFFSET * 2.0 - 2.6, segs=18, center=(0.0, pax.y, WHEEL_RADIUS), rot=(0.0, math.pi * 0.5, 0.0), mat_idx=1)
        for sx in (-1.0, 1.0):
            # Upper spherical hydraulic gimbal mount on lower chassis flank
            gimbal_y = pax.y + (2.35 if ai < 3 else -2.35)
            gimbal_z = 9.45
            gimbal_x = sx * 5.65
            bm_add_cyl(bm, 0.95, 0.85, 1.15, segs=20, center=(gimbal_x, gimbal_y, gimbal_z), rot=(0.0, math.pi * 0.5, 0.0), mat_idx=1)
            bm_add_cyl(bm, 0.55, 0.55, 1.38, segs=16, center=(gimbal_x + sx * 0.18, gimbal_y, gimbal_z), rot=(0.0, math.pi * 0.5, 0.0), mat_idx=2)

            # Diagonal strut from upper gimbal down to axle knuckle
            p0 = Vector((gimbal_x + sx * 0.25, gimbal_y, gimbal_z))
            p1 = Vector((sx * (WHEEL_X_OFFSET - 2.95), pax.y, WHEEL_RADIUS + 0.55))
            diff = p1 - p0
            dlen = diff.length
            mid = (p0 + p1) * 0.5
            q = diff.normalized().to_track_quat("Z", "X")
            # Upper thick hydraulic outer barrel
            m_up = Matrix.Translation(p0.lerp(p1, 0.34)) @ q.to_matrix().to_4x4()
            ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16, radius1=0.44, radius2=0.48, depth=dlen * 0.58, matrix=m_up)
            for f in {f for v in ret["verts"] for f in v.link_faces}:
                f.material_index = 1
            # Lower gleaming chrome hydraulic piston rod!
            m_lo = Matrix.Translation(p0.lerp(p1, 0.72)) @ q.to_matrix().to_4x4()
            ret2 = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16, radius1=0.25, radius2=0.25, depth=dlen * 0.54, matrix=m_lo)
            for f in {f for v in ret2["verts"] for f in v.link_faces}:
                f.material_index = 3

    # 6. SLEEK BEVELED ARMORED LOUVERED SIDE RADIATOR PODS (armored Republic white casing + dark recessed front louvers!)
    p_rad = raw_to_metric(0.005, -0.335, 0.542)
    for sx in (-1.0, 1.0):
        # Tapered beveled armored intake cowling mounted cleanly onto upper-rear side wall
        bm_add_box(bm, (1.85, 3.85, 3.65), center=(sx * 7.45, p_rad.y, p_rad.z), bevel=0.16, mat_idx=0)
        # Recessed dark intake throat strictly on the forward face (-Y), NOT protruding out the side!
        bm_add_box(bm, (1.42, 0.42, 3.15), center=(sx * 7.52, p_rad.y - 1.78, p_rad.z), bevel=0.03, mat_idx=1)
        # 9 Crisp armored radiator cooling louvers recessed inside forward intake mouth
        for li in range(9):
            lz = p_rad.z - 1.25 + li * 0.312
            bm_add_box(bm, (1.36, 0.36, 0.10), center=(sx * 7.56, p_rad.y - 1.92, lz), rot=(math.radians(18.0), 0.0, 0.0), bevel=0.015, mat_idx=0)
        # Vertical grille ribs across forward louvers
        for rx_o in (-0.36, 0.0, 0.36):
            bm_add_box(bm, (0.08, 0.28, 3.00), center=(sx * (7.56 + rx_o), p_rad.y - 1.98, p_rad.z), bevel=0.01, mat_idx=1)

    # 7. EXPOSED WAIST HYDRAULIC MECHANICAL LINKAGES (between front bridge & main hull, uploaded_media_3/4/5!)
    p_waist = raw_to_metric(0.005, 0.355, 0.475)
    for sx in (-1.0, 1.0):
        wx = sx * 4.55
        # Twin vertical armored shock cylinders + gleaming chrome pushrods
        for wy_off in (-1.35, 1.35):
            bm_add_cyl(bm, 0.42, 0.42, 3.65, segs=16, center=(wx, p_waist.y + wy_off, p_waist.z - 0.10), mat_idx=1)
            bm_add_cyl(bm, 0.22, 0.22, 4.25, segs=14, center=(wx + sx * 0.25, p_waist.y + wy_off, p_waist.z + 0.20), mat_idx=3)
        # Cross-articulated mechanical rocker linkage & central rotary coupling drum
        bm_add_cyl(bm, 0.88, 0.88, 0.72, segs=20, center=(wx + sx * 0.18, p_waist.y, p_waist.z + 0.85), rot=(0.0, math.pi * 0.5, 0.0), mat_idx=0)
        bm_add_box(bm, (0.36, 3.60, 0.42), center=(wx + sx * 0.28, p_waist.y, p_waist.z + 0.85), bevel=0.04, mat_idx=1)
        bm_add_box(bm, (0.45, 2.40, 1.55), center=(wx + sx * 0.08, p_waist.y, p_waist.z - 0.85), bevel=0.06, mat_idx=0)

    # 8. SLEEK BEVELED ARMOR ACCESS TRIM & CHASSIS GREEBLES (cleanly accenting original hull stripes without overlapping!)
    for sx in (-1.0, 1.0):
        # Upper flank beveled armored bumper rail above wheel arches (gives strong 3D shadow undercut!)
        bm_add_box(bm, (0.52, 26.5, 0.58), center=(sx * 6.95, 3.20, 11.45), bevel=0.08, mat_idx=1)
        # Rear lower flank beveled armor hatch (behind sponson, clean above crimson stripe!)
        bm_add_box(bm, (0.28, 5.20, 2.35), center=(sx * 6.98, 6.20, 15.85), bevel=0.08, mat_idx=0)
        # Front command bridge lower chin bumper guard
        bm_add_box(bm, (0.42, 7.60, 0.42), center=(sx * 5.05, -19.00, 11.90), rot=(0.0, 0.0, sx * math.radians(6.0)), bevel=0.05, mat_idx=1)

    # 9. SECONDARY REAR OBSERVATION/SENSOR DOME + ROOF HATCH GREEBLES (uploaded_media_3!)
    p_rdome = raw_to_metric(0.005, -0.440, 0.618)
    bm_add_cyl(bm, 2.15, 1.72, 0.72, segs=28, center=(0.0, p_rdome.y, p_rdome.z + 0.34), mat_idx=1)
    bm_add_cyl(bm, 1.65, 1.15, 0.85, segs=28, center=(0.0, p_rdome.y, p_rdome.z + 1.02), mat_idx=0)
    bm_add_cyl(bm, 1.15, 0.35, 0.42, segs=24, center=(0.0, p_rdome.y, p_rdome.z + 1.62), mat_idx=0)
    # Rear searchlight dish mounted on rear dome
    bm_add_cyl(bm, 0.58, 0.32, 0.45, segs=18, center=(0.0, p_rdome.y + 1.55, p_rdome.z + 1.15), rot=(math.radians(78.0), 0.0, 0.0), mat_idx=1)
    bm_add_cyl(bm, 0.46, 0.46, 0.10, segs=18, center=(0.0, p_rdome.y + 1.78, p_rdome.z + 1.18), rot=(math.radians(78.0), 0.0, 0.0), mat_idx=5)

    # Roof tactical vents, armored access hatches & communications aerials
    for hx in (-3.60, 3.60):
        bm_add_cyl(bm, 0.95, 0.86, 0.38, segs=20, center=(hx, 6.20, 20.80), mat_idx=0)
        bm_add_cyl(bm, 0.65, 0.65, 0.18, segs=16, center=(hx, 6.20, 21.02), mat_idx=1)
    # Rear twin armored engine exhaust nacelles flanking rear bridge
    for sx in (-1.0, 1.0):
        p_ex = raw_to_metric(0.005 - sx * 0.168, -0.585, 0.395)
        bm_add_cyl(bm, 0.76, 0.52, 2.35, segs=20, center=(sx * 5.75, p_ex.y, p_ex.z), rot=(math.pi * 0.5, 0.0, 0.0), mat_idx=1)
        bm_add_cyl(bm, 0.42, 0.42, 0.45, segs=16, center=(sx * 5.75, p_ex.y + 1.12, p_ex.z), rot=(math.pi * 0.5, 0.0, 0.0), mat_idx=0)

    return finalize_mesh_obj(
        "Hull_AAA_Hardware",
        bm,
        [
            mats["armor_white"],
            mats["gunmetal"],
            mats["armor_crimson"],
            mats["chrome"],
            mats["viewport_glow"],
            mats["floodlight_glow"],
            mats["beacon_red"],
        ],
        parent=parent,
        location=(0.0, 0.0, 0.0),
        smooth_deg=36.0,
        uv_scale=0.14,
    )


# ---------------------------------------------------------------------------
# Main Pipeline: Import, Dedup, Clean, Upgrade, Assemble, Export & QA Render
# ---------------------------------------------------------------------------

def delete_subtree(obj):
    if obj is None:
        return
    for ch in list(obj.children):
        delete_subtree(ch)
    bpy.data.objects.remove(obj, do_unlink=True)


def run_overhaul():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    print(f"Importing Sketchfab HAVw A6 Juggernaut: {SRC_GLB}")
    bpy.ops.import_scene.gltf(filepath=SRC_GLB)

    # 1. Remove duplicate Sketchfab subtree C-skp565_57 (eliminates 50% redundant verts & Z-fighting!)
    dup = bpy.data.objects.get("C-skp565_57")
    if dup is not None:
        delete_subtree(dup)
        print("Removed duplicate subtree C-skp565_57.")

    # 2. Remove old bald donut wheels, clunky side boxes, old low-poly turrets, thin mast, weak rocket covers
    drop_parents = {
        "VIFS33_16",    # Object_36: old bald donut wheels (replaced by 10 sculpted 44-seg grooved wheels!)
        "VIFS07_11",    # Object_26: clunky side box
        "VIFS10_12",    # Object_28: clunky side box
        "VIFS16_13",    # Object_30: clunky side box
        "VIFS17_14",    # Object_32: clunky side box
        "VIFS18_15",    # Object_34: clunky side box
        "DrawCall_0_5", # Object_14: old dorsal turret base
        "DrawCall_1_6", # Object_16: old rear roof blister
        "DrawCall_2_7", # Object_18: old dorsal turret dup
        "DrawCall_3_8", # Object_20: old front roof turret (replaced by pivoted Turret_Front!)
        "DrawCall_9_9", # Object_22: old rear roof blister
        "Object02_10",  # Object_24: old rear dome (replaced by crisp beveled dome!)
        "mesh189_20",   # Object_44: paper-thin mast (replaced by Watchtower_Mast!)
        "mesh205_21",   # Object_46: old rear spotlight
        "mesh288_24",   # Object_52: weak rocket pod cover (replaced by pivoted RocketPod_L!)
        "mesh289_25",   # Object_54: weak rocket pod cover (replaced by pivoted RocketPod_R!)
    }
    for pname in drop_parents:
        pobj = bpy.data.objects.get(pname)
        if pobj is not None:
            delete_subtree(pobj)

    # 3. Clean remaining Sketchfab hull meshes: trim stray sponson sticks (|X|>0.22 & Z>0.36) and old mast/turret tops (Z>0.625)
    #    Transform all vertices into true metric space (-Y forward, Z=0 floor, SCALE=33.4), weld & recalculate normals!
    kept_hull_objs = []
    for obj in list(bpy.data.objects):
        if obj.type != "MESH":
            continue
        mw = obj.matrix_world.copy()
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        to_del = []
        for f in bm.faces:
            pts = [mw @ v.co for v in f.verts]
            cx = sum(p.x for p in pts) / len(pts)
            cy = sum(p.y for p in pts) / len(pts)
            cz = sum(p.z for p in pts) / len(pts)
            if cz > 0.622:
                to_del.append(f)
            elif abs(cx) > 0.218 and cz > 0.365:
                to_del.append(f)
            elif abs(cx) > 0.212 and (-0.42 < cy < -0.24) and cz > 0.45:
                to_del.append(f)
        if to_del:
            bmesh.ops.delete(bm, geom=to_del, context="FACES")

        # Transform every remaining vertex cleanly to metric space
        for v in bm.verts:
            w = mw @ v.co
            v.co = raw_to_metric(w.x, w.y, w.z)

        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.015)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(obj.data)
        bm.free()
        obj.parent = None
        obj.matrix_world = Matrix.Identity(4)
        if len(obj.data.polygons) > 0:
            kept_hull_objs.append(obj)
        else:
            bpy.data.objects.remove(obj, do_unlink=True)

    # Remove leftover empties from Sketchfab import
    for obj in list(bpy.data.objects):
        if obj.type == "EMPTY":
            bpy.data.objects.remove(obj, do_unlink=True)

    # 4. Upgrade all existing Sketchfab hull materials to 2048x2048 Film-Reference PBR (Albedo + Normal + ORM!)
    for m in list(bpy.data.materials):
        if m.users == 0:
            bpy.data.materials.remove(m)
            continue
        if "01_-_Default" in m.name:
            upgrade_existing_hull_material(m, "hull_armor", seed=17, is_underchassis=False)
        elif "02_-_Default" in m.name:
            upgrade_existing_hull_material(m, "chassis_steel", seed=31, is_underchassis=True)
        elif "07_-_Default" in m.name:
            upgrade_existing_hull_material(m, "hull_detail", seed=47, is_underchassis=False)
        elif "08_-_Default" in m.name:
            upgrade_existing_hull_material(m, "hull_trim", seed=61, is_underchassis=True)

    # 5. Create Root Assembly & join kept cleaned hull meshes into single clean Hull_Main
    root = bpy.data.objects.new("HAVw_A6_Juggernaut", None)
    bpy.context.scene.collection.objects.link(root)

    if kept_hull_objs:
        bpy.ops.object.select_all(action="DESELECT")
        for o in kept_hull_objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = kept_hull_objs[0]
        if len(kept_hull_objs) > 1:
            bpy.ops.object.join()
        hull_main = bpy.context.view_layer.objects.active
        hull_main.name = "Hull_Main"
        hull_main.parent = root
        try:
            bpy.ops.object.shade_smooth()
            bpy.ops.object.shade_smooth_by_angle(angle=math.radians(38.0), keep_sharp_edges=True)
        except Exception:
            pass

    # 6. Build 2K AAA Material Library for all newly sculpted components
    mats = create_aaa_materials()

    # 7. Build ALL 10 Colossal Individually-Pivoted Grooved Titanium Wheels (Wheel_L0..L4, Wheel_R0..R4)
    #    Index 0 = Front-most (-Y in Blender -> +Z in Godot), Index 4 = Rear-most!
    for ai, y_raw in enumerate(RAW_AXLE_YS):
        p_ax = raw_to_metric(0.005, y_raw, 0.1305)
        y_m = p_ax.y
        z_m = WHEEL_RADIUS  # Exact 4.36m so bottom tire contact is exact Z = 0.000!
        build_colossal_wheel(f"Wheel_L{ai}", root, (WHEEL_X_OFFSET, y_m, z_m), True, mats)
        build_colossal_wheel(f"Wheel_R{ai}", root, (-WHEEL_X_OFFSET, y_m, z_m), False, mats)

    # 8. Build Hull AAA Enhancements (glowing bridge viewports, quad LED floodlights, suspension yokes,
    #    10 diagonal chrome hydraulic shocks, louvered side radiators, waist couplings, beveled armor panels)
    build_hull_aaa_enhancements(root, mats)

    # 9. Build Individually-Pivoted Weapons & Watchtower!
    # Forward bridge roof dome turret (raw Y=+0.535, Z=0.556)
    p_tf = raw_to_metric(0.005, 0.545, 0.558)
    build_front_turret(root, (0.0, p_tf.y, p_tf.z), mats)

    # Dorsal heavy laser cannon turret (raw Y=-0.015, Z=0.616)
    p_td = raw_to_metric(0.005, -0.015, 0.616)
    build_dorsal_turret(root, (0.0, p_td.y, p_td.z), mats)

    # Circular side sponson blaster pods (raw X=+/-0.205, Y=+0.015, Z=0.518)
    p_sp = raw_to_metric(0.005, 0.015, 0.518)
    build_side_sponson("Sponson_L", root, (6.85, p_sp.y, p_sp.z), True, mats)
    build_side_sponson("Sponson_R", root, (-6.85, p_sp.y, p_sp.z), False, mats)

    # Twin Dorsal Armored 8-Tube Rocket Launcher Pods (hinged flush on sloped front dorsal roof, uploaded_media_4/5!)
    p_rp = raw_to_metric(0.005, 0.115, 0.566)
    build_rocket_pod("RocketPod_L", root, (2.68, p_rp.y, p_rp.z), True, mats)
    build_rocket_pod("RocketPod_R", root, (-2.68, p_rp.y, p_rp.z), False, mats)

    # Tall Rear Crow's Nest Watchtower Mast (raw Y=-0.355, Z=0.612)
    p_wt = raw_to_metric(0.005, -0.355, 0.612)
    build_watchtower_mast(root, (0.0, p_wt.y, p_wt.z), mats)

    # 10. Audit Geometry, Bounds, Pivots & Export GLB!
    tot_v = 0
    tot_t = 0
    bmin = Vector((1e9, 1e9, 1e9))
    bmax = Vector((-1e9, -1e9, -1e9))
    bpy.context.view_layer.update()
    print("=== FINAL AAA HAVw A6 JUGGERNAUT HIERARCHY ===")
    for o in sorted(bpy.data.objects, key=lambda x: x.name):
        if o.type == "MESH":
            me = o.data
            nv = len(me.vertices)
            nt = sum(len(p.vertices) - 2 for p in me.polygons)
            tot_v += nv
            tot_t += nt
            mw = o.matrix_world
            for v in me.vertices:
                w = mw @ v.co
                for i in range(3):
                    bmin[i] = min(bmin[i], w[i])
                    bmax[i] = max(bmax[i], w[i])
            print(f"  {o.name:20s} | verts={nv:6d} tris={nt:6d} | pivot=({o.location.x:6.2f},{o.location.y:6.2f},{o.location.z:6.2f})")
    print(f"TOTAL VERTS={tot_v} TRIS={tot_t}")
    print(f"FINAL METRIC BBOX (Blender): X=[{bmin.x:.2f},{bmax.x:.2f}] (W={bmax.x-bmin.x:.2f}m) Y=[{bmin.y:.2f},{bmax.y:.2f}] (L={bmax.y-bmin.y:.2f}m) Z=[{bmin.z:.2f},{bmax.z:.2f}] (H={bmax.z-bmin.z:.2f}m)")

    # Pack all images & export GLB cleanly
    bpy.ops.file.pack_all()
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.export_scene.gltf(
        filepath=OUT_GLB,
        export_format="GLB",
        export_yup=True,
        export_apply=False,
        export_texcoords=True,
        export_normals=True,
        export_tangents=True,
        export_materials="EXPORT",
        export_image_format="JPEG",
        export_jpeg_quality=88,
        export_lights=False,
        export_cameras=False,
    )
    fsize_mb = os.path.getsize(OUT_GLB) / (1024.0 * 1024.0)
    print(f"EXPORTED AAA GLB: {OUT_GLB} ({fsize_mb:.2f} MB)")

    # 11. Render 3 Film-Reference QA Close-Up Shots in Blender EEVEE!
    render_qa_shots()


def render_qa_shots():
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = 1600
    scene.render.resolution_y = 960
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Punchy"
    except Exception:
        pass

    # Studio overcast-battlefield HDR sky + warm key sun + cool rim light + dusty ground plane
    world = bpy.data.worlds.new("QA_World")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    bg = nt.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.20, 0.24, 0.30, 1.0)
        bg.inputs[1].default_value = 0.85

    # Ground plane at Z = 0.0 to inspect exact wheel ground contact!
    bpy.ops.mesh.primitive_plane_add(size=240.0, location=(0.0, 0.0, 0.0))
    gnd = bpy.context.active_object
    gnd.name = "QA_Ground"
    gm = bpy.data.materials.new("QA_GroundMat")
    wire_pbr_material(gm, bc_val=(0.24, 0.22, 0.20, 1.0), met_val=0.05, rgh_val=0.88)
    gnd.data.materials.append(gm)

    # Key sun + cool sky fill + warm battlefield rim
    sun_d = bpy.data.lights.new("KeySun", "SUN")
    sun_d.energy = 4.2
    sun_d.color = (1.0, 0.94, 0.85)
    sun = bpy.data.objects.new("KeySun", sun_d)
    scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(52), math.radians(12), math.radians(-38))

    fill_d = bpy.data.lights.new("FillSun", "SUN")
    fill_d.energy = 1.4
    fill_d.color = (0.62, 0.78, 1.0)
    fill = bpy.data.objects.new("FillSun", fill_d)
    scene.collection.objects.link(fill)
    fill.rotation_euler = (math.radians(65), math.radians(-10), math.radians(140))

    cam_d = bpy.data.cameras.new("QACam")
    cam_d.lens = 42.0
    cam_d.clip_end = 1000.0
    cam = bpy.data.objects.new("QACam", cam_d)
    scene.collection.objects.link(cam)
    scene.camera = cam

    def look_at(loc, target, lens=42.0):
        cam_d.lens = lens
        cam.location = Vector(loc)
        d = Vector(target) - cam.location
        cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()

    # Shot 1: Hero Low-Angle Front 3/4 matching uploaded_media_1 (full Juggernaut + watchtower!)
    look_at((34.0, -52.0, 10.5), (0.0, -2.0, 14.5), lens=35.0)
    p1 = os.path.join(QA_RENDER_DIR, "qa_01_front_34_hero.png")
    scene.render.filepath = p1
    bpy.ops.render.render(write_still=True)
    print("Rendered QA 1:", p1)

    # Shot 2: Full Side Profile matching uploaded_media_3 (all 10 wheels, shocks, sponsons, turrets, full watchtower!)
    look_at((82.0, 0.0, 17.0), (0.0, 0.0, 17.0), lens=44.0)
    p2 = os.path.join(QA_RENDER_DIR, "qa_02_side_profile.png")
    scene.render.filepath = p2
    bpy.ops.render.render(write_still=True)
    print("Rendered QA 2:", p2)

    # Shot 3: Rear/Wheels & Rocket Pods Closeup (inspect grooved tires, hubs, rocket tubes, turrets!)
    look_at((-26.0, -31.0, 26.5), (0.0, -5.0, 15.0), lens=42.0)
    p3 = os.path.join(QA_RENDER_DIR, "qa_03_rockets_turrets_wheels.png")
    scene.render.filepath = p3
    bpy.ops.render.render(write_still=True)
    print("Rendered QA 3:", p3)


if __name__ == "__main__":
    run_overhaul()
