# Build high-detail Empire Strikes Back Bespin Cloud City & flanking Tibanna platform in Blender 5.3.1
# Exports:
#   assets/env/cloud_city.glb
#   assets/env/bespin_platform.glb
#   assets/env/cloud_city_tex/*.png (packed inside GLBs and saved externally for inspection)
# Strictly 7-bit ASCII.

import os
import math
import random
import bpy
import bmesh
from mathutils import Vector, Matrix

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ENV_DIR = os.path.join(ROOT_DIR, "assets", "env")
TEX_DIR = os.path.join(ENV_DIR, "cloud_city_tex")
os.makedirs(TEX_DIR, exist_ok=True)


def clamp01(v):
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def write_png_rgba(path, width, height, pixels):
    """Pure-Python RGBA PNG writer using zlib+struct (zero external deps inside Blender)."""
    import struct
    import zlib

    def chunk(ctype, data):
        c = ctype + data
        return struct.pack(">I", len(data)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    raw = bytearray()
    row_bytes = width * 4
    for y in range(height):
        raw.append(0)
        start = y * row_bytes
        raw.extend(pixels[start:start + row_bytes])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw), 6)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n")
        f.write(chunk(b"IHDR", ihdr))
        f.write(chunk(b"IDAT", idat))
        f.write(chunk(b"IEND", b""))


def generate_textures():
    """Generate crisp 1024px Art-Deco Cloud City PBR texture maps."""
    w = 1024
    h = 1024
    rng = random.Random(1980)

    # 1. Ivory-Pearl Architectural Stucco/Enamel Panel Albedo + Roughness
    alb_path = os.path.join(TEX_DIR, "cloud_city_ivory_albedo.png")
    rgh_path = os.path.join(TEX_DIR, "cloud_city_ivory_rough.png")
    nrm_path = os.path.join(TEX_DIR, "cloud_city_ivory_normal.png")

    alb = bytearray(w * h * 4)
    rgh = bytearray(w * h * 4)
    nrm = bytearray(w * h * 4)
    height_buf = [0.5] * (w * h)

    # Precompute panel grid variations
    px_cells = 16
    py_cells = 16
    cell_tint = {}
    for cy in range(py_cells):
        for cx in range(px_cells):
            cell_tint[(cx, cy)] = (rng.uniform(-0.045, 0.045), rng.uniform(-0.06, 0.08))

    for y in range(h):
        v = y / float(h)
        cy = int(v * py_cells) % py_cells
        fy = (v * py_cells) % 1.0
        band_seam_y = 1.0 if (fy < 0.032 or fy > 0.968) else 0.0
        micro_y = math.sin(v * 64.0 * math.pi) * 0.5 + 0.5
        # Subtle warm horizontal Art-Deco architectural pinstripe
        trim_band = 1.0 if (0.46 < fy < 0.50) else 0.0
        for x in range(w):
            u = x / float(w)
            cx = int(u * px_cells) % px_cells
            fx = (u * px_cells) % 1.0
            seam_x = 1.0 if (fx < 0.025 or fx > 0.975) else 0.0
            seam = 1.0 if (seam_x > 0.5 or band_seam_y > 0.5) else 0.0
            dt, dr = cell_tint[(cx, cy)]
            grain = math.sin(u * 190.0 + v * 41.0) * 0.008 + math.cos(v * 170.0 - u * 55.0) * 0.008
            # Sunlit pearl-ivory enamel with delicate sandstone-gold bevel weathering
            r = 0.96 + dt + grain
            g = 0.93 + dt * 0.92 + grain
            b = 0.88 + dt * 0.82 + grain
            rough = 0.42 + dr + micro_y * 0.04
            ht = 0.58 + dt * 0.4 + grain * 1.5
            if trim_band > 0.5:
                r *= 0.90
                g *= 0.85
                b *= 0.78
                rough = 0.34
                ht = 0.72
            if seam > 0.5:
                r *= 0.78
                g *= 0.76
                b *= 0.73
                rough = 0.56
                ht = 0.25
            idx = (y * w + x)
            height_buf[idx] = clamp01(ht)
            p = idx * 4
            alb[p] = int(clamp01(r) * 255)
            alb[p + 1] = int(clamp01(g) * 255)
            alb[p + 2] = int(clamp01(b) * 255)
            alb[p + 3] = 255
            rv = int(clamp01(rough) * 255)
            rgh[p] = rv
            rgh[p + 1] = rv
            rgh[p + 2] = rv
            rgh[p + 3] = 255

    for y in range(h):
        ym = (y - 1) % h
        yp = (y + 1) % h
        for x in range(w):
            xm = (x - 1) % w
            xp = (x + 1) % w
            dx = (height_buf[y * w + xp] - height_buf[y * w + xm]) * 3.8
            dy = (height_buf[yp * w + x] - height_buf[ym * w + x]) * 3.8
            nx = -dx
            ny = -dy
            nz = 1.0
            inv = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
            p = (y * w + x) * 4
            nrm[p] = int(clamp01(nx * inv * 0.5 + 0.5) * 255)
            nrm[p + 1] = int(clamp01(ny * inv * 0.5 + 0.5) * 255)
            nrm[p + 2] = int(clamp01(nz * inv * 0.5 + 0.5) * 255)
            nrm[p + 3] = 255

    write_png_rgba(alb_path, w, h, alb)
    write_png_rgba(rgh_path, w, h, rgh)
    write_png_rgba(nrm_path, w, h, nrm)

    # 2. Architectural Window Gallery Strip (Albedo + Emissive mullions - NOT solid neon!)
    win_alb_path = os.path.join(TEX_DIR, "cloud_city_windows_albedo.png")
    win_emi_path = os.path.join(TEX_DIR, "cloud_city_windows_emit.png")
    ww, wh = 1024, 256
    walb = bytearray(ww * wh * 4)
    wemi = bytearray(ww * wh * 4)
    for y in range(wh):
        v = y / float(wh)
        row_band = 1.0 if (0.14 < v < 0.42 or 0.58 < v < 0.86) else 0.0
        for x in range(ww):
            u = x / float(ww)
            col_slot = (u * 96.0) % 1.0
            col_id = int(u * 96.0)
            row_id = 0 if v < 0.5 else 1
            mullion = 1.0 if (col_slot < 0.18 or col_slot > 0.82) else 0.0
            arch_fade = 1.0
            if row_band > 0.5 and mullion < 0.5:
                seed_h = ((col_id * 73 + row_id * 197 + 17) * 2654435761) & 0xFFFF
                lit_p = seed_h / 65535.0
                if lit_p > 0.24:
                    # Warm golden incandescent Cloud City interior glass
                    er = 0.96
                    eg = 0.72 + (lit_p - 0.5) * 0.20
                    eb = 0.36 + (lit_p - 0.5) * 0.18
                    gain = 0.55 + (lit_p * 0.45)
                    ar, ag, ab = 0.26, 0.22, 0.18
                else:
                    # Dark tinted unlit glass bay
                    er, eg, eb, gain = 0.0, 0.0, 0.0, 0.0
                    ar, ag, ab = 0.10, 0.12, 0.16
            else:
                er, eg, eb, gain = 0.0, 0.0, 0.0, 0.0
                ar, ag, ab = 0.74, 0.69, 0.62
            p = (y * ww + x) * 4
            walb[p] = int(clamp01(ar * arch_fade) * 255)
            walb[p + 1] = int(clamp01(ag * arch_fade) * 255)
            walb[p + 2] = int(clamp01(ab * arch_fade) * 255)
            walb[p + 3] = 255
            wemi[p] = int(clamp01(er * gain) * 255)
            wemi[p + 1] = int(clamp01(eg * gain) * 255)
            wemi[p + 2] = int(clamp01(eb * gain) * 255)
            wemi[p + 3] = 255

    write_png_rgba(win_alb_path, ww, wh, walb)
    write_png_rgba(win_emi_path, ww, wh, wemi)

    return {
        "ivory_alb": alb_path,
        "ivory_rgh": rgh_path,
        "ivory_nrm": nrm_path,
        "win_alb": win_alb_path,
        "win_emi": win_emi_path,
    }


def make_pbr_mat(name, base_col, metallic=0.18, roughness=0.42, alb_img=None, rgh_img=None, nrm_img=None, emi_img=None, emi_col=None, emi_str=0.0):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    bsdf.inputs["Base Color"].default_value = (*base_col, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness

    if alb_img is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = alb_img
        if base_col != (1.0, 1.0, 1.0):
            mix = nt.nodes.new("ShaderNodeMix")
            mix.data_type = "RGBA"
            mix.blend_type = "MULTIPLY"
            mix.inputs["Factor"].default_value = 1.0
            mix.inputs[7].default_value = (*base_col, 1.0)
            nt.links.new(tex.outputs["Color"], mix.inputs[6])
            nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
        else:
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])

    if rgh_img is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = rgh_img
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Roughness"])

    if nrm_img is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = nrm_img
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = 0.85
        nt.links.new(tex.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])

    if emi_img is not None:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = emi_img
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = emi_str
    elif emi_col is not None and emi_str > 0.0:
        bsdf.inputs["Emission Color"].default_value = (*emi_col, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emi_str

    return mat


def add_lathe(bm, profile_rz, segs, mat_idx=0, uv_layer=None, u_tile=4.0, v_tile=1.0, cap_top=False, cap_bot=False):
    rings = []
    n_p = len(profile_rz)
    for ri, (r, z) in enumerate(profile_rz):
        ring = []
        for si in range(segs):
            a = (si / float(segs)) * math.tau
            v = bm.verts.new((math.cos(a) * r, math.sin(a) * r, z))
            ring.append(v)
        rings.append(ring)

    for ri in range(n_p - 1):
        v0 = (ri / float(max(1, n_p - 1))) * v_tile
        v1 = ((ri + 1) / float(max(1, n_p - 1))) * v_tile
        for si in range(segs):
            sn = (si + 1) % segs
            u0 = (si / float(segs)) * u_tile
            u1 = ((si + 1) / float(segs)) * u_tile
            verts = (rings[ri][si], rings[ri][sn], rings[ri + 1][sn], rings[ri + 1][si])
            try:
                f = bm.faces.new(verts)
                f.material_index = mat_idx
                f.smooth = True
                if uv_layer is not None:
                    f.loops[0][uv_layer].uv = (u0, v0)
                    f.loops[1][uv_layer].uv = (u1, v0)
                    f.loops[2][uv_layer].uv = (u1, v1)
                    f.loops[3][uv_layer].uv = (u0, v1)
            except ValueError:
                pass

    if cap_bot and profile_rz[0][0] > 0.0005:
        c = bm.verts.new((0.0, 0.0, profile_rz[0][1]))
        for si in range(segs):
            sn = (si + 1) % segs
            try:
                f = bm.faces.new((rings[0][sn], rings[0][si], c))
                f.material_index = mat_idx
                if uv_layer is not None:
                    for lp in f.loops:
                        lp[uv_layer].uv = (lp.vert.co.x * 2.0 + 0.5, lp.vert.co.y * 2.0 + 0.5)
            except ValueError:
                pass
    if cap_top and profile_rz[-1][0] > 0.0005:
        c = bm.verts.new((0.0, 0.0, profile_rz[-1][1]))
        for si in range(segs):
            sn = (si + 1) % segs
            try:
                f = bm.faces.new((rings[-1][si], rings[-1][sn], c))
                f.material_index = mat_idx
                if uv_layer is not None:
                    for lp in f.loops:
                        lp[uv_layer].uv = (lp.vert.co.x * 2.0 + 0.5, lp.vert.co.y * 2.0 + 0.5)
            except ValueError:
                pass


def add_box(bm, center, size, rot_z=0.0, rot_y=0.0, mat_idx=0, uv_layer=None, uv_scale=2.0):
    m = Matrix.Translation(Vector(center)) @ Matrix.Rotation(rot_z, 4, "Z") @ Matrix.Rotation(rot_y, 4, "Y") @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=m)
    verts = set(res["verts"])
    for f in bm.faces:
        if f.verts[0] in verts and all(v in verts for v in f.verts):
            f.material_index = mat_idx
            f.smooth = False
            if uv_layer is not None:
                n = f.normal
                for lp in f.loops:
                    p = lp.vert.co
                    if abs(n.z) > 0.7:
                        lp[uv_layer].uv = (p.x * uv_scale, p.y * uv_scale)
                    elif abs(n.x) > 0.7:
                        lp[uv_layer].uv = (p.y * uv_scale, p.z * uv_scale)
                    else:
                        lp[uv_layer].uv = (p.x * uv_scale, p.z * uv_scale)


def add_cyl(bm, center, r_bot, r_top, height, segs=16, rot_mat=None, mat_idx=0, uv_layer=None, u_tile=2.0):
    xform = Matrix.Translation(Vector(center))
    if rot_mat is not None:
        xform = xform @ rot_mat
    res = bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segs,
        radius1=r_bot,
        radius2=r_top,
        depth=height,
        matrix=xform,
    )
    verts = set(res["verts"])
    for f in bm.faces:
        if f.verts[0] in verts and all(v in verts for v in f.verts):
            f.material_index = mat_idx
            f.smooth = abs(f.normal.z) < 0.82
            if uv_layer is not None:
                for lp in f.loops:
                    p = lp.vert.co - Vector(center)
                    ang = math.atan2(p.y, p.x) / math.tau + 0.5
                    lp[uv_layer].uv = (ang * u_tile, (p.z / max(0.001, height)) + 0.5)


def add_dome(bm, center, radius, z_scale=0.65, segs=18, rings=8, mat_idx=0, uv_layer=None):
    prof = []
    for ri in range(rings + 1):
        el = (ri / float(rings)) * (math.pi * 0.5)
        r = max(0.0005, math.cos(el) * radius)
        z = center[2] + math.sin(el) * radius * z_scale
        prof.append((r, z))
    sub = []
    for ri, (r, z) in enumerate(prof):
        ring = []
        for si in range(segs):
            a = (si / float(segs)) * math.tau
            ring.append(bm.verts.new((center[0] + math.cos(a) * r, center[1] + math.sin(a) * r, z)))
        sub.append(ring)
    for ri in range(len(prof) - 1):
        for si in range(segs):
            sn = (si + 1) % segs
            try:
                f = bm.faces.new((sub[ri][si], sub[ri][sn], sub[ri + 1][sn], sub[ri + 1][si]))
                f.material_index = mat_idx
                f.smooth = True
                if uv_layer is not None:
                    for lp in f.loops:
                        lp[uv_layer].uv = (si / float(segs) * 2.0, ri / float(rings))
            except ValueError:
                pass


def build_materials(tex_paths):
    img_alb = bpy.data.images.load(tex_paths["ivory_alb"])
    img_rgh = bpy.data.images.load(tex_paths["ivory_rgh"])
    img_rgh.colorspace_settings.name = "Non-Color"
    img_nrm = bpy.data.images.load(tex_paths["ivory_nrm"])
    img_nrm.colorspace_settings.name = "Non-Color"
    img_walb = bpy.data.images.load(tex_paths["win_alb"])
    img_wemi = bpy.data.images.load(tex_paths["win_emi"])

    # 0: Sunlit pearl-ivory Art-Deco stucco/enamel hull
    m_ivory = make_pbr_mat("BespinIvory", (1.0, 0.98, 0.94), 0.04, 0.44, img_alb, img_rgh, img_nrm)
    # 1: Champagne pearl-silver metallic trim & underhull ribs
    m_trim = make_pbr_mat("BespinTrim", (0.86, 0.82, 0.76), 0.24, 0.36, img_alb, img_rgh, img_nrm)
    # 2: Industrial slate underside reactor core & hangars
    m_dark = make_pbr_mat("BespinUnderhull", (0.48, 0.49, 0.52), 0.32, 0.48, None, img_rgh, img_nrm)
    # 3: Rhythmic mullioned amber window gallery bands
    m_win = make_pbr_mat("BespinWindows", (1.0, 1.0, 1.0), 0.22, 0.18, img_walb, None, None, img_wemi, None, 2.6)
    # 4: Glowing cyan Tibanna gas collector vents & landing pad runway rings
    m_cyan = make_pbr_mat("BespinTibannaGlow", (0.28, 0.86, 1.0), 0.1, 0.2, None, None, None, None, (0.26, 0.86, 1.0), 4.2)
    # 5: Soft warm landing pad apron markings & hangar interior bounce
    m_amber = make_pbr_mat("BespinAmberBeacon", (1.0, 0.76, 0.38), 0.1, 0.2, None, None, None, None, (1.0, 0.72, 0.30), 3.4)
    return [m_ivory, m_trim, m_dark, m_win, m_cyan, m_amber]


def build_cloud_city(mats):
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    # 1. Smooth parabolic inverted-bell lower hull (main disc radius = 0.50)
    # Blender Z-up -> Godot Y-up automatically during glTF export.
    under_profile = [
        (0.055, -0.260),
        (0.088, -0.225),
        (0.145, -0.182),
        (0.220, -0.135),
        (0.305, -0.095),
        (0.385, -0.062),
        (0.452, -0.036),
        (0.492, -0.018),
        (0.500, -0.004),
        (0.500, 0.018),
        (0.488, 0.025),
        (0.456, 0.026),
    ]
    add_lathe(bm, under_profile, 64, mat_idx=0, uv_layer=uv, u_tile=8.0, v_tile=2.0, cap_bot=True)

    # 2. Recessed outer perimeter window gallery band (broken with mullions!)
    add_lathe(bm, [(0.502, -0.001), (0.502, 0.014)], 64, mat_idx=3, uv_layer=uv, u_tile=10.0, v_tile=1.0)
    # Ivory cantilevered cornice cap above the perimeter gallery
    add_lathe(bm, [(0.458, 0.018), (0.508, 0.018), (0.512, 0.026), (0.496, 0.032), (0.432, 0.032)], 64, mat_idx=0, uv_layer=uv, u_tile=8.0, v_tile=1.5)

    # 3. 24 radial structural keel ribs sweeping under the parabolic hull
    for i in range(24):
        a = (i / 24.0) * math.tau
        for seg in range(3):
            t0 = 0.22 + seg * 0.26
            r = 0.14 + t0 * 0.34
            z = -0.18 + t0 * 0.165
            pitch = -0.44 + seg * 0.08
            cx = math.cos(a) * r
            cy = math.sin(a) * r
            add_box(bm, (cx, cy, z), (0.11, 0.014, 0.018), rot_z=a, rot_y=pitch, mat_idx=2, uv_layer=uv, uv_scale=4.0)

    # 6 recessed hangar bays around the mid-lower rim
    for i in range(6):
        a = (i / 6.0) * math.tau + 0.26
        hx = math.cos(a) * 0.455
        hy = math.sin(a) * 0.455
        add_box(bm, (hx, hy, -0.024), (0.048, 0.088, 0.024), rot_z=a, mat_idx=2, uv_layer=uv)
        add_box(bm, (hx * 0.99, hy * 0.99, -0.022), (0.012, 0.068, 0.012), rot_z=a, mat_idx=5, uv_layer=uv)

    # 4. 3 terraced concentric ivory-pearl city promenade rings
    tiers = [
        (0.455, 0.032, 0.056, 0.415, 0.060, 0.064),
        (0.392, 0.060, 0.088, 0.345, 0.092, 0.096),
        (0.285, 0.092, 0.122, 0.232, 0.128, 0.132),
    ]
    for r_out, z0, z1, r_in, z_cap, _ in tiers:
        add_lathe(bm, [(r_out, z0), (r_out, z1), (r_in, z_cap)], 56, mat_idx=0, uv_layer=uv, u_tile=7.0, v_tile=1.5, cap_top=True)
        # Rhythmic recessed window band on each terrace drum
        add_lathe(bm, [(r_out + 0.002, z0 + 0.006), (r_out + 0.002, z1 - 0.006)], 56, mat_idx=3, uv_layer=uv, u_tile=8.0, v_tile=1.0)
        # Champagne trim lip
        add_lathe(bm, [(r_out + 0.007, z1 - 0.002), (r_out + 0.007, z1 + 0.004), (r_out - 0.010, z1 + 0.005)], 56, mat_idx=1, uv_layer=uv, u_tile=7.0, v_tile=0.5)

    # 5. 4 cantilevered outer Landing Platforms (Platform 327 style) + sweeping skybridges
    for pi in range(4):
        a = pi * (math.pi * 0.5) + 0.42
        dx = math.cos(a)
        dy = math.sin(a)
        # Curved support skybridge arm
        add_box(bm, (dx * 0.545, dy * 0.545, 0.012), (0.135, 0.032, 0.014), rot_z=a, mat_idx=0, uv_layer=uv)
        add_box(bm, (dx * 0.545, dy * 0.545, 0.000), (0.125, 0.018, 0.016), rot_z=a, mat_idx=1, uv_layer=uv)
        # Cantilevered circular landing pad
        px = dx * 0.635
        py = dy * 0.635
        add_cyl(bm, (px, py, 0.010), 0.056, 0.072, 0.020, segs=24, mat_idx=0, uv_layer=uv)
        add_cyl(bm, (px, py, -0.012), 0.022, 0.056, 0.028, segs=20, mat_idx=1, uv_layer=uv)
        add_cyl(bm, (px, py, 0.021), 0.058, 0.058, 0.003, segs=24, mat_idx=2, uv_layer=uv)
        # Subtle cyan glowing runway beacon ring & amber guide stripes
        for bi in range(8):
            ba = bi * (math.tau / 8.0)
            bx = px + math.cos(ba) * 0.064
            by = py + math.sin(ba) * 0.064
            add_box(bm, (bx, by, 0.023), (0.010, 0.006, 0.005), rot_z=ba, mat_idx=4 if bi % 2 == 0 else 5, uv_layer=uv)

    # 6. Iconic Bespin Art-Deco Skyline: domed halls, fluted towers, twin spires & central core
    rng = random.Random(198005)
    # Central Administration Core Twin-Spire complex
    add_cyl(bm, (0.0, 0.0, 0.165), 0.105, 0.068, 0.085, segs=32, mat_idx=0, uv_layer=uv, u_tile=4.0)
    add_cyl(bm, (0.0, 0.0, 0.172), 0.095, 0.095, 0.016, segs=32, mat_idx=3, uv_layer=uv, u_tile=5.0)
    add_dome(bm, (0.0, 0.0, 0.206), 0.068, z_scale=0.58, segs=24, rings=8, mat_idx=0, uv_layer=uv)
    # Tall central spire tower
    add_cyl(bm, (0.0, 0.0, 0.295), 0.026, 0.013, 0.165, segs=20, mat_idx=0, uv_layer=uv)
    add_cyl(bm, (0.0, 0.0, 0.345), 0.032, 0.022, 0.024, segs=20, mat_idx=1, uv_layer=uv)
    add_cyl(bm, (0.0, 0.0, 0.352), 0.030, 0.030, 0.008, segs=20, mat_idx=3, uv_layer=uv, u_tile=3.0)
    add_cyl(bm, (0.0, 0.0, 0.415), 0.008, 0.002, 0.110, segs=12, mat_idx=1, uv_layer=uv)
    # Twin flanking curved spires beside central core
    for sgn in (-1.0, 1.0):
        tx = sgn * 0.115
        ty = sgn * 0.032
        add_cyl(bm, (tx, ty, 0.195), 0.032, 0.018, 0.155, segs=16, mat_idx=0, uv_layer=uv)
        add_dome(bm, (tx, ty, 0.270), 0.022, z_scale=0.85, segs=16, rings=6, mat_idx=1, uv_layer=uv)
        add_cyl(bm, (tx, ty, 0.312), 0.005, 0.0015, 0.068, segs=8, mat_idx=1, uv_layer=uv)
        add_cyl(bm, (tx, ty, 0.215), 0.026, 0.026, 0.012, segs=16, mat_idx=3, uv_layer=uv, u_tile=2.0)

    # 30 varied Art-Deco fluted towers, domed halls & needle spires across the 3 terraces
    for ti in range(30):
        ang = ti * 2.39996 + 0.18
        rad = rng.uniform(0.145, 0.405)
        tx = math.cos(ang) * rad
        ty = math.sin(ang) * rad
        base_z = 0.095 if rad < 0.29 else 0.065
        h_tw = rng.uniform(0.055, 0.185) * (1.25 - rad * 1.15)
        r_tw = rng.uniform(0.014, 0.034)
        add_cyl(bm, (tx, ty, base_z + h_tw * 0.5), r_tw, r_tw * 0.72, h_tw, segs=14, mat_idx=0, uv_layer=uv, u_tile=2.0)
        if ti % 3 == 0:
            add_dome(bm, (tx, ty, base_z + h_tw), r_tw * 0.80, z_scale=0.72, segs=14, rings=6, mat_idx=1, uv_layer=uv)
        elif ti % 3 == 1:
            add_cyl(bm, (tx, ty, base_z + h_tw + 0.022), r_tw * 0.25, 0.002, 0.048, segs=8, mat_idx=1, uv_layer=uv)
        else:
            add_cyl(bm, (tx, ty, base_z + h_tw + 0.008), r_tw * 0.90, r_tw * 0.55, 0.018, segs=14, mat_idx=1, uv_layer=uv)
        if ti % 2 == 0:
            add_cyl(bm, (tx, ty, base_z + h_tw * 0.62), r_tw * 0.86, r_tw * 0.86, 0.010, segs=14, mat_idx=3, uv_layer=uv, u_tile=2.0)

    # 8 sweeping arched colonnade wings connecting outer terrace rings
    for ci in range(8):
        a = (ci / 8.0) * math.tau + 0.20
        rx = math.cos(a) * 0.345
        ry = math.sin(a) * 0.345
        add_box(bm, (rx, ry, 0.072), (0.095, 0.024, 0.028), rot_z=a, mat_idx=0, uv_layer=uv)
        add_box(bm, (rx, ry, 0.078), (0.088, 0.026, 0.008), rot_z=a, mat_idx=3, uv_layer=uv)

    # 7. Deep lower Tibanna Gas Mining Reactor Stalk with collector turbines & cyan plasma vents
    stalk_profile = [
        (0.018, -1.18),
        (0.024, -0.96),
        (0.028, -0.78),
        (0.036, -0.58),
        (0.046, -0.38),
        (0.058, -0.255),
    ]
    add_lathe(bm, stalk_profile, 24, mat_idx=2, uv_layer=uv, u_tile=3.0, v_tile=3.0, cap_bot=True)
    for ring_z, ring_r, ring_h in [(-0.40, 0.115, 0.032), (-0.64, 0.088, 0.028), (-0.88, 0.068, 0.024)]:
        add_cyl(bm, (0.0, 0.0, ring_z), ring_r * 0.82, ring_r, ring_h, segs=24, mat_idx=1, uv_layer=uv)
        add_cyl(bm, (0.0, 0.0, ring_z - ring_h * 0.18), ring_r * 0.94, ring_r * 0.94, ring_h * 0.28, segs=24, mat_idx=4, uv_layer=uv)
        for si in range(6):
            sa = (si / 6.0) * math.tau
            sx = math.cos(sa) * ring_r * 0.56
            sy = math.sin(sa) * ring_r * 0.56
            add_box(bm, (sx, sy, ring_z + 0.026), (ring_r * 0.65, 0.010, 0.018), rot_z=sa, rot_y=0.35, mat_idx=2, uv_layer=uv)

    mesh = bpy.data.meshes.new("BespinCloudCityMesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("BespinCloudCity", mesh)
    for m in mats:
        obj.data.materials.append(m)
    bpy.context.collection.objects.link(obj)
    return obj


def build_platform_rig(mats):
    """Detailed flanking Tibanna mining satellite rig / landing outpost."""
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")

    prof = [
        (0.06, -0.32),
        (0.18, -0.22),
        (0.36, -0.11),
        (0.49, -0.02),
        (0.50, 0.04),
        (0.46, 0.08),
        (0.32, 0.14),
    ]
    add_lathe(bm, prof, 36, mat_idx=0, uv_layer=uv, u_tile=5.0, v_tile=1.5, cap_top=True, cap_bot=True)
    add_lathe(bm, [(0.503, 0.005), (0.503, 0.032)], 36, mat_idx=3, uv_layer=uv, u_tile=5.0, v_tile=1.0)
    add_dome(bm, (0.0, 0.0, 0.135), 0.22, z_scale=0.62, segs=20, rings=8, mat_idx=0, uv_layer=uv)
    add_cyl(bm, (0.0, 0.0, 0.29), 0.032, 0.012, 0.22, segs=14, mat_idx=0, uv_layer=uv)
    add_cyl(bm, (0.0, 0.0, 0.42), 0.010, 0.003, 0.12, segs=8, mat_idx=1, uv_layer=uv)

    for si in range(2):
        a = si * math.pi + 0.35
        dx = math.cos(a)
        dy = math.sin(a)
        add_box(bm, (dx * 0.56, dy * 0.56, 0.03), (0.24, 0.055, 0.025), rot_z=a, mat_idx=0, uv_layer=uv)
        px = dx * 0.72
        py = dy * 0.72
        add_cyl(bm, (px, py, 0.02), 0.11, 0.15, 0.04, segs=20, mat_idx=0, uv_layer=uv)
        add_cyl(bm, (px, py, 0.042), 0.12, 0.12, 0.005, segs=20, mat_idx=2, uv_layer=uv)
        add_cyl(bm, (px, py, 0.046), 0.135, 0.135, 0.004, segs=20, mat_idx=4, uv_layer=uv)

    add_cyl(bm, (0.0, 0.0, -0.78), 0.045, 0.085, 0.96, segs=18, mat_idx=2, uv_layer=uv)
    for rz, rr in [(-0.52, 0.16), (-0.82, 0.12)]:
        add_cyl(bm, (0.0, 0.0, rz), rr, rr * 1.05, 0.04, segs=18, mat_idx=1, uv_layer=uv)
        add_cyl(bm, (0.0, 0.0, rz - 0.02), rr * 0.92, rr * 0.92, 0.014, segs=18, mat_idx=4, uv_layer=uv)

    mesh = bpy.data.meshes.new("BespinPlatformMesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("BespinPlatform", mesh)
    for m in mats:
        obj.data.materials.append(m)
    bpy.context.collection.objects.link(obj)
    return obj


def export_obj_glb(obj, path):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.gltf(
        filepath=path,
        use_selection=True,
        export_format="GLB",
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="AUTO",
    )
    tris = sum(max(0, len(p.vertices) - 2) for p in obj.data.polygons)
    print(f"EXPORTED: {path} (tris={tris})")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    tex_paths = generate_textures()
    mats = build_materials(tex_paths)

    city = build_cloud_city(mats)
    export_obj_glb(city, os.path.join(ENV_DIR, "cloud_city.glb"))

    bpy.data.objects.remove(city, do_unlink=True)
    plat = build_platform_rig(mats)
    export_obj_glb(plat, os.path.join(ENV_DIR, "bespin_platform.glb"))


if __name__ == "__main__":
    main()
